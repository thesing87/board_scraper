"""블렌더 맡기기: 다른 PC의 Claude(claude_link.py)가 보낸 코드를 집 PC의 Blender로 돌려 3D 장면을 만들고, 고치고, 그림으로 뽑아요.

- 스위치(localai.set_blender)는 대시보드에만 있고 처음에는 꺼져 있어요. 끄면 하던 일도 멈춰요. Claude가 스스로 켤 수는 없어요
- PC는 코드를 상자에 가두고 돌려요: 개인 파일과 인터넷에 닿지 못함 (pc_agent/box.py)
- 이어 고치기: 앞 결과의 model.blend를 PC에 먼저 보내고 그 위에서 코드를 돌려요. 이어진 것끼리 한 작품(work)이고, 화면은 한 카드에 모아 보여요
- 보낸 코드는 결과 폴더의 script.txt에 남겨, 실패해도 화면에서 볼 수 있어요
"""
import json
import os
import re

import localai
from localai import LocalAIError
from storage import _db

MAX_SCRIPT = 60_000           # 코드의 글자 수 (pc_agent/agent.py의 BLEND_SCRIPT와 같게)
MAX_TITLE, MAX_FOCUS = 60, 60
SCRIPT = 'script.txt'
# 그림으로 뽑을 때 보는 쪽: (앞에서 오른쪽으로 돈 각도, 위에서 내려다보는 각도). camera는 장면에 있는 카메라
VIEWS = {'corner': (32, 20), 'front': (0, 5), 'right': (90, 5), 'back': (180, 5), 'left': (-90, 5), 'top': (0, 89), 'camera': None}
LIGHTS, QUALITIES = ('studio', 'scene'), ('fast', 'fine')


def _ready():
    if not localai.config():
        raise LocalAIError('아직 PC와 연결하지 않았어요.')
    if not localai.blender_on():
        raise LocalAIError('블렌더 맡기기가 꺼져 있어요. 대시보드의 로컬 AI 화면에서 켜 주세요. (Blender jobs are switched off. Only the user can turn them on, on the dashboard.)')


def _title(text, most):
    return ' '.join(re.sub(r'[\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]', ' ', str(text or '')).split())[:most].strip()


def _scene(user_id, message_id):
    """이어 할 장면 → (그 답, 장면이 든 답의 번호). 실패한 일이면 그 일이 시작한 장면으로 (처음부터 만들다 실패했으면 None)"""
    m = localai.message(user_id, message_id)
    made, start = m['made'] or {}, message_id
    if m['state'] == 'waiting':
        raise LocalAIError('그 작업이 아직 끝나지 않았어요. 끝난 뒤에 다시 해 주세요.')
    if m['mode'] == 'blender' and made.get('kind') == 'image':          # 뽑은 그림 → 그 장면
        return _scene(user_id, made['from'])
    if m['mode'] == 'blender' and m['state'] != 'done':
        start = made.get('from')
        if start is None:
            return m, None
    if not localai.file_path(user_id, start, 'model.blend'):
        raise LocalAIError('이 job_id에는 블렌더로 열 수 있는 장면이 없어요.')
    return m, start


def _enter(user_id, title, planned, script=None):
    """맡긴 말과 기다리는 답을 적음 (Claude의 대화에). → {thread_id, message_id}"""
    job = os.urandom(16).hex()
    with _db() as conn, conn:
        thread_id, _, answer = localai._add_messages(conn, user_id, 'blender', title, job, source='claude')
        conn.execute("UPDATE localai_messages SET made_json = ? WHERE id = ?", (json.dumps(planned, ensure_ascii=False), answer))
        if script is not None:
            os.makedirs(localai._folder(answer), exist_ok=True)
            with open(os.path.join(localai._folder(answer), SCRIPT), 'w', encoding='utf-8', newline='') as f:
                f.write(script)
    return job, {'thread_id': thread_id, 'message_id': answer}


def make(user_id, script, title, from_id=None, files=()):
    """코드로 새 장면을 만들거나(from_id 없음) 앞의 장면을 고침. files: 받은 3D 파일 [{name, ext, path}]"""
    _ready()
    script, title = str(script or '').replace('\r\n', '\n').replace('\0', ''), _title(title, MAX_TITLE)
    if not script.strip() or len(script) > MAX_SCRIPT:
        raise LocalAIError(f'코드를 {MAX_SCRIPT:,}자까지 적어 주세요.')
    if not title:
        raise LocalAIError('무엇을 만드는지 title에 적어 주세요.')
    before, start = _scene(user_id, from_id) if from_id is not None else (None, None)
    old = (before['made'] or {}) if before and before['mode'] == 'blender' else {}
    # work: 이 작품의 첫 답 (0이면 이것이 처음), name: 작품의 이름
    planned = {'kind': 'blender', 'prompt': title, 'from': start, 'work': (old.get('work') or before['id']) if old else 0, 'name': old.get('name') or title}
    job, out = _enter(user_id, title, planned, script)
    spec = {'id': job, 'kind': 'blender', 'label': planned['name'], 'script': script, 'base': start is not None, 'files': [{'name': f['name'], 'ext': f['ext']} for f in files]}
    localai._watch(out['message_id'], job, spec, _sending(start, files))
    return out


def _sending(start, files=()):
    """PC에 먼저 보낼 파일 {번호: 경로}: 0은 이어 고칠 장면 (pc_agent/agent.py의 inbox)"""
    return {**({0: os.path.join(localai._folder(start), 'model.blend')} if start is not None else {}), **{i: f['path'] for i, f in enumerate(files, 1)}}


def picture(user_id, from_id, side='corner', turn=None, up=None, zoom=100, focus='', light='studio', shape='square', quality='fast', transparent=False):
    """장면을 그림 한 장으로 (장면은 바뀌지 않음)"""
    _ready()
    if side not in VIEWS or light not in LIGHTS or quality not in QUALITIES or shape not in localai.SHAPES:
        raise LocalAIError('보는 쪽이나 빛, 모양을 다시 골라 주세요.')
    if turn is not None and not -360 <= turn <= 360 or up is not None and not -89 <= up <= 89 or not 20 <= zoom <= 2000:
        raise LocalAIError('각도나 크기가 범위를 벗어났어요. (turn -360..360, up -89..89, zoom 20..2000)')
    before, start = _scene(user_id, from_id)
    if start is None:
        raise LocalAIError('이 job_id에는 블렌더로 열 수 있는 장면이 없어요.')
    old = before['made'] or {}
    name = old.get('name') or _title(old.get('prompt'), MAX_TITLE) or '3D 모델'
    own = side == 'camera' and turn is None and up is None
    usual = VIEWS[side] or VIEWS['corner']
    look = {'camera': 'scene' if own else 'angle', 'light': light, 'turn': usual[0] if turn is None else turn, 'up': usual[1] if up is None else up, 'zoom': zoom,
            'focus': _title(focus, MAX_FOCUS), 'shape': shape, 'quality': quality, 'transparent': bool(transparent)}
    label = f'{name} 그림 뽑기'
    job, out = _enter(user_id, label, {'kind': 'image', 'prompt': label, 'from': start})
    localai._watch(out['message_id'], job, {'id': job, 'kind': 'blender', 'label': label, 'base': True, 'view': look}, _sending(start))
    return out


def script_of(user_id, message_id):
    """화면의 '실행한 코드'"""
    m = localai.message(user_id, message_id)
    try:
        with open(os.path.join(localai._folder(m['id']), SCRIPT), encoding='utf-8', newline='') as f:
            return f.read()
    except OSError:
        raise LocalAIError('남아 있는 코드가 없어요.') from None
