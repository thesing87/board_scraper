"""Claude 연결(claude_link.py)로 주고받는 파일.

- 받기: 만든 것의 원본 목록 (listing). 주소를 만들고 확인하는 일은 claude_link.py가 함
- 보내기: 다른 기기의 사진과 문서, 3D 파일을 모아 두는 상자. Claude가 상자를 열면(open_box) 10분 동안 그 주소로 파일을 받고(add),
  화면에서 '보내기'를 누르거나 Claude가 그 파일을 쓰면 닫힘. 닫힌 뒤에는 더 받지 않지만 안의 것은 하루 동안 여러 번 쓸 수 있음

상자는 output/localai/up-send-{번호}/ (box.json과 사진들, 3D 파일들). 문서는 대시보드에서 붙일 때와 같은 자리(localai.stage)에 두고 번호만 적음.
'up-'으로 시작하므로 하루가 지나면 localai.clean_staged가 함께 지움
"""
import json
import os
import re
import secrets
import threading
import time

import localai
from localai import LocalAIError

SEND_SECONDS = 600
MAX_BOXES = 80                             # 하루 안에 열어 둘 수 있는 상자
MAX_PHOTO_BYTES = 10 * 1024 * 1024
MAX_PHOTOS_BYTES = 12 * 1024 * 1024        # 사진을 모두 더한 크기: PC로 보낼 때 base64와 JSON으로 다섯 배쯤 메모리를 쓰는데 웹서버 한도가 384MB (docker-compose.yml)
MAX_FILE_BYTES = localai.MAX_DOC_BYTES
MAX_MODEL_BYTES = 90 * 1024 * 1024         # 3D 파일: 줄이기 전의 원본은 50MB쯤. 파일에 바로 적으므로 메모리를 쓰지 않음 (PC가 받는 MAX_INBOX와 앞단의 100MB 안쪽)
PHOTO_EXTS = ('jpg', 'jpeg', 'png', 'webp', 'gif', 'heic', 'heif', 'avif', 'bmp', 'tif', 'tiff')
MODEL_EXTS = ('blend', 'glb', 'fbx', 'obj', 'stl')      # 블렌더로 고칠 3D 파일 (pc_agent/agent.py의 BLEND_IN과 같게)
MAX_MODELS = 3
KINDS = {'photo': ('사진은 {}장', localai.MAX_PICTURES), 'doc': ('문서는 {}개', localai.MAX_DOCS), 'model': ('3D 파일은 {}개', MAX_MODELS)}
BOX_ID = re.compile(r'[0-9a-f]{12}')
INNER = re.compile(r'(?:small|preview|source|raw\d)\.jpg|light\.glb|cut\.png')      # 화면이 쓰는 작은 그림과 다시 만들 때 쓰는 재료

_lock = threading.RLock()                  # 상자(box.json)를 읽고 쓰는 동안. 고치는 일은 읽기부터 쓰기까지 함께 잡음


# ==========================================
# 받기
# ==========================================
def listing(user_id, message_id):
    """만든 것의 파일들 [(이름, 설명, 바이트)]. 설명은 Claude가 읽는 영어"""
    m = localai.message(user_id, message_id)
    made = m['made'] or {}
    if made.get('kind') == 'blender':
        order = ['model.blend', 'model.glb', 'model.stl', 'hero.jpg']
        m['files'] = sorted((n for n in m['files']), key=lambda n: order.index(n) if n in order else len(order))
    names = [n for n in m['files'] if not INNER.fullmatch(n) and not (made.get('kind') == 'model' and re.fullmatch(r'part\d\.jpg', n))]
    out = []
    for name in names or [n for n in m['files'] if n == 'preview.jpg']:
        found = localai.file_path(user_id, message_id, name)
        if found:
            out.append((name, _about(name, made), os.path.getsize(found[0])))
    return out


def _about(name, made):
    if made.get('kind') == 'blender':
        return {'model.blend': 'the whole scene for Blender, with textures inside', 'model.glb': '3D model with colours', 'model.stl': 'shape only, in millimetres at real size, for 3D printing',
                'hero.jpg': 'picture from the front corner', **({'out1-before-after.jpg': 'before (top) and after (bottom) from four sides'} if made.get('fix') else {})}.get(name, 'saved by the script')
    dot = re.fullmatch(r'dot(\d)_(\d+)\.png', name)
    if dot:
        return f'version {dot[1]}, {dot[2]}x{dot[2]} pixels, transparent'
    walk = re.fullmatch(r'walk-([a-z-]+)\.(png|gif)', name)
    if walk:
        return f'walking {walk[1]}, ' + ('8 frames of 64x64 pixels in one row, transparent' if walk[2] == 'png' else 'animation')
    if name == 'sheet.png':
        return f"sprite sheet, 64x64 pixels per cell, 8 frames per row, {made.get('ms', 120)} ms per frame, rows from the top: {', '.join(made.get('views', []))}"
    part = re.fullmatch(r'part(\d)\.jpg', name)
    if part:
        return f'drawing of part {part[1]}'
    return {'model.glb': '3D model with colours', 'model.blend': '3D model for Blender', 'model.stl': 'shape only, for 3D printing', 'parts.zip': 'every piece as its own model',
            'views.jpg': 'the model from four sides'}.get(name) or {'image': 'picture', 'video': 'video', 'sound': 'sound', 'preview': 'picture'}.get(name.split('.')[0], 'file')


# ==========================================
# 보내기
# ==========================================
def _folder(box_id):
    return os.path.join(localai.FILES_DIR, 'up-send-' + box_id)


def _read(box_id):
    try:
        with _lock, open(os.path.join(_folder(box_id), 'box.json'), encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _write(box_id, box):
    path = os.path.join(_folder(box_id), 'box.json')
    with _lock:
        with open(path + '.new', 'w', encoding='utf-8') as f:
            json.dump(box, f, ensure_ascii=False)
        os.replace(path + '.new', path)


def open_box(user_id):
    """새 상자의 번호"""
    localai.clean_staged()
    os.makedirs(localai.FILES_DIR, exist_ok=True)
    with _lock:
        if sum(n.startswith('up-send-') for n in os.listdir(localai.FILES_DIR)) >= MAX_BOXES:
            raise LocalAIError('파일 보내기 주소를 너무 많이 만들었어요. 내일 다시 해 주세요.')
        box_id = secrets.token_hex(6)
        os.makedirs(_folder(box_id))
        _write(box_id, {'user_id': user_id, 'until': int(time.time()) + SEND_SECONDS, 'closed': False, 'photos': [], 'docs': [], 'models': []})
    return box_id


def state(box_id):
    """보내기 화면이 볼 것: {state: open | sent | late, left: 남은 초, files: [{kind, name, size}]}"""
    box = _read(box_id)
    left = max(0, box['until'] - int(time.time())) if box else 0
    return {'state': 'late' if not box else 'sent' if box['closed'] else 'open' if left else 'late', 'left': left, 'files': _files(box) if box else []}


def _files(box):
    return [{'kind': kind, 'name': f['name'], 'size': f['size']} for kind in KINDS for f in box.get(kind + 's', ())]


def _still_open(box_id):
    box = _read(box_id)
    if not box or box['closed'] or box['until'] <= time.time():
        raise LocalAIError('이미 보낸 주소예요.' if box and box['closed'] else '시간이 지난 주소예요.')
    return box


def _room(box, kind, size):
    """더 받을 자리가 없으면 거절"""
    words, most = KINDS[kind]
    if len(box.get(kind + 's', ())) >= most:
        raise LocalAIError(f'{words.format(most)}까지 보낼 수 있어요.')
    if kind == 'photo' and size + sum(p['size'] for p in box['photos']) > MAX_PHOTOS_BYTES:
        raise LocalAIError(f'사진은 모두 더해 {MAX_PHOTOS_BYTES // 1024 // 1024}MB까지 보낼 수 있어요.')


def _photo_ext(path):
    """사진이면 그 확장자, 아니면 None (이름이 아니라 내용으로 앎)"""
    with open(path, 'rb') as f:
        head = f.read(12)
    return '.jpg' if head.startswith(b'\xff\xd8\xff') else '.png' if head.startswith(b'\x89PNG\r\n\x1a\n') else '.webp' if head[:4] == b'RIFF' and head[8:12] == b'WEBP' else None


def _is_model(path, ext):
    """이름만 3D 파일인 것을 거름. 자세한 것은 PC의 Blender가 열어 봄"""
    with open(path, 'rb') as f:
        head = f.read(4096)
    if ext == 'blend':
        return head.startswith((b'BLENDER', b'\x28\xb5\x2f\xfd', b'\x1f\x8b'))
    if ext == 'glb':
        return head.startswith(b'glTF')
    return head.startswith(b'Kaydara FBX Binary') if ext == 'fbx' else bool(head.strip())


def add(box_id, name, size, save):
    """파일 하나를 상자에 넣음. save(path)가 본문을 파일로 적음. → {kind, name, size}"""
    box = _still_open(box_id)
    name, ext = localai.clean_name(name)
    most = MAX_MODEL_BYTES if ext in MODEL_EXTS else MAX_FILE_BYTES
    if not 0 < size <= most:
        raise LocalAIError(f'파일은 한 개에 {most // 1024 // 1024}MB까지 보낼 수 있어요.' if size else '빈 파일이에요.')
    if all(len(box.get(kind + 's', ())) >= most for kind, (_, most) in KINDS.items()):
        raise LocalAIError('더 보낼 수 없어요.')
    came = os.path.join(_folder(box_id), 'in-' + secrets.token_hex(8))
    doc = None
    try:
        save(came)
        kind = _photo_ext(came)
        if kind:
            if size > MAX_PHOTO_BYTES:
                raise LocalAIError(f'사진은 한 장에 {MAX_PHOTO_BYTES // 1024 // 1024}MB까지 보낼 수 있어요.')
            _room(box, 'photo', size)
        elif ext in PHOTO_EXTS:
            raise LocalAIError('사진은 JPG·PNG·WEBP만 보낼 수 있어요.')
        elif ext in MODEL_EXTS:
            _room(box, 'model', size)
            if not _is_model(came, ext):
                raise LocalAIError('FBX는 바이너리로 저장한 것만 보낼 수 있어요.' if ext == 'fbx' else f'{ext.upper()} 파일이 아니에요. 깨졌거나 이름만 바꾼 파일일 수 있어요.')
        else:
            _room(box, 'doc', size)
            got = localai.stage(box['user_id'], name, size, lambda path: os.replace(came, path))
            doc = {k: got[k] for k in ('id', 'name', 'size', 'unit', 'count', 'cut', 'read')}
        with _lock:                        # 여러 개를 한꺼번에 보내도 자리를 넘지 않게 다시 보고 넣음
            box = _still_open(box_id)
            what = 'photo' if kind else 'doc' if doc else 'model'
            _room(box, what, size)
            if what == 'model':
                file = f"model-{len(box.get('models', ())) + 1}.{ext}"
                os.replace(came, os.path.join(_folder(box_id), file))
                box['models'] = [*box.get('models', ()), {'name': name, 'size': size, 'file': file}]
            elif kind:
                file = f"photo-{len(box['photos']) + 1}{kind}"
                os.replace(came, os.path.join(_folder(box_id), file))
                box['photos'].append({'name': name or file, 'size': size, 'file': file})
            else:
                box['docs'].append(doc)
            _write(box_id, box)
            doc = None
    finally:
        if os.path.exists(came):
            os.remove(came)
        if doc:                            # 글자는 꺼냈는데 상자에 넣지 못함
            localai.unstage(doc['id'])
    return _files({what + 's': box[what + 's'][-1:]})[0]


def close(box_id):
    """화면에서 다 보냄. 받은 것이 없으면 거절. → 받은 파일 수"""
    with _lock:
        box = _still_open(box_id)
        if not _files(box):
            raise LocalAIError('보낸 파일이 없어요.')
        _write(box_id, {**box, 'closed': True})
    return len(_files(box))


def _mine(user_id, box_id):
    box = _read(box_id) if BOX_ID.fullmatch(box_id) else None
    if not box or box['user_id'] != user_id:
        raise LocalAIError('받은 파일을 찾지 못했어요. 파일 보내기 주소를 새로 만들어 주세요.')
    return box


def look(user_id, box_id):
    """Claude가 받은 것을 봄: 상자 내용과 사진들의 경로 (닫지 않음)"""
    box = _mine(user_id, box_id)
    return {**state(box_id), 'photos': box['photos'], 'docs': box['docs'], 'models': box.get('models', []), 'paths': [os.path.join(_folder(box_id), p['file']) for p in box['photos']]}


def _use(user_id, box_id):
    """Claude가 그 파일로 일을 맡김: 이제 더 받지 않음 (보고 고른 것이 바뀌지 않게)"""
    with _lock:
        box = _mine(user_id, box_id)
        if not _files(box):
            raise LocalAIError('아직 받은 파일이 없어요. 다 보냈는지 확인해 주세요.')
        if not box['closed']:
            _write(box_id, {**box, 'closed': True})
    return box


def photos(user_id, box_id, number=None):
    """받은 사진들의 바이트. number: 그 번째 것만"""
    box = _use(user_id, box_id)
    if not box['photos']:
        raise LocalAIError('받은 파일에 사진이 없어요. 문서는 chat에서만, 3D 파일은 run_in_blender에서만 쓸 수 있어요.')
    if number is not None and not 1 <= number <= len(box['photos']):
        raise LocalAIError(f"받은 사진은 {len(box['photos'])}장이에요. 번호를 다시 골라 주세요.")
    out = []
    for p in box['photos'] if number is None else [box['photos'][number - 1]]:
        with open(os.path.join(_folder(box_id), p['file']), 'rb') as f:
            out.append(f.read())
    return out


def for_chat(user_id, box_id):
    """대화에 붙일 (사진들, 문서 번호들). 문서는 보내면 그 말의 폴더로 옮겨 가므로, 다시 물을 수 있게 베껴서 줌"""
    box = _use(user_id, box_id)
    if not box['photos'] and not box['docs']:
        raise LocalAIError('받은 파일에 사진이나 문서가 없어요. 3D 파일은 run_in_blender에서만 쓸 수 있어요.')
    return photos(user_id, box_id) if box['photos'] else [], [localai.copy_staged(user_id, d['id']) for d in box['docs']]


def models(user_id, box_id):
    """블렌더로 열 3D 파일들 [{name, ext, path}]"""
    box = _use(user_id, box_id)
    if not box.get('models'):
        raise LocalAIError('받은 파일에 3D 파일이 없어요. .blend, .glb, .fbx, .obj, .stl을 보내 주세요.')
    return [{'name': os.path.splitext(f['name'])[0][:60] or f['file'], 'ext': os.path.splitext(f['file'])[1], 'path': os.path.join(_folder(box_id), f['file'])} for f in box['models']]
