"""웹용으로 묶기: web/<그림체>_<이름>.glb → site/m_<그림체>.json(모양, 가장 긴 쪽 1) + site/<그림체>/<이름>.webp(그늘을 곱한 색) · 요철은 큰 것만
사용법: pack.py <나올 폴더> [그림체...]"""
import base64, io, json, os, struct, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
sys.path.insert(0, r'E:\git\board_scraper\mockups\games-graphics-tool')
import cut as C
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = sys.argv[1]
KINDS = 'subf clown tang puffer shark rock spire coral1 coral2 chest vase mask wreck boat'.split()
MIDDLE = {'subf', 'clown', 'tang', 'puffer', 'shark', 'jelly', 'mask'}     # 가운데를 0으로 (나머지는 바닥이 0)
BUMPS = {'subf', 'wreck', 'rock', 'spire'}
SIZE = dict(subf=1024, wreck=1024)
YAW = json.load(open(HERE + '/yaw.json')) if os.path.exists(HERE + '/yaw.json') else {}   # 손으로 바로잡은 각도 {이름: [위아래축, 앞뒤 숙임, 옆 기울기] 도}


def read(path):
    d = open(path, 'rb').read(); n = struct.unpack_from('<I', d, 12)[0]
    j = json.loads(d[20:20 + n]); b = d[28 + n:]
    def acc(i):
        a = j['accessors'][i]; v = j['bufferViews'][a['bufferView']]
        t = {5121: 'u1', 5123: '<u2', 5125: '<u4', 5126: '<f4'}[a['componentType']]; w = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}[a['type']]
        return np.frombuffer(b, t, a['count'] * w, v.get('byteOffset', 0) + a.get('byteOffset', 0)).reshape(-1, w)
    def pic(i):
        t = j['textures'][i]; s = t.get('source', t.get('extensions', {}).get('EXT_texture_webp', {}).get('source'))
        v = j['bufferViews'][j['images'][s]['bufferView']]; o = v.get('byteOffset', 0)
        return Image.open(io.BytesIO(b[o:o + v['byteLength']])).convert('RGB')
    p = j['meshes'][0]['primitives'][0]; m = j['materials'][p['material']]
    return acc(p['attributes']['POSITION']), acc(p['attributes']['NORMAL']), acc(p['attributes']['TEXCOORD_0']), acc(p['indices']).ravel(), pic(m['pbrMetallicRoughness']['baseColorTexture']['index']), pic(m['normalTexture']['index']) if 'normalTexture' in m else None


def turn(v, yaw, pitch, roll=0):
    """그림에서 본 모습 → 숙임을 펴고(pitch), 기울기(roll), 정면을 +z로(yaw)"""
    a, b, c = np.radians(yaw), np.radians(pitch), np.radians(roll)
    v = v @ np.array([[1, 0, 0], [0, np.cos(b), np.sin(b)], [0, -np.sin(b), np.cos(b)]])
    v = v @ np.array([[np.cos(c), np.sin(c), 0], [-np.sin(c), np.cos(c), 0], [0, 0, 1]])
    return v @ np.array([[np.cos(a), 0, -np.sin(a)], [0, 1, 0], [np.sin(a), 0, np.cos(a)]])


b64 = lambda a: base64.b64encode(a.tobytes()).decode()
for s in sys.argv[2:] or 'rst':
    os.makedirs(f'{OUT}/{s}', exist_ok=True); pack = {}
    for k in KINDS:
        src = f'{HERE}/web/{s}_{k}.glb'
        if not os.path.exists(src):
            print('없음', s, k)
            if not os.environ.get('FILL'): continue
            src = next(f for f in (f'{HERE}/web/{x}_{k2}.glb' for k2 in (k, 'rock', 'subf') for x in s + 'rst') if os.path.exists(f))   # 시험용: 아직 없는 것은 있는 것으로
        p, n, u, i, color, bump = read(src); me = os.path.basename(src)[:-4]
        if me in YAW: p, n = turn(p, *YAW[me]), turn(n, *YAW[me])
        w = {'r_spire': .95, 's_spire': .66, 't_spire': .84}.get(me, 1); p = p * [w, 1, w]                          # 기둥 굵기를 부딪히는 자리에 맞춤
        lo, hi = p.min(0), p.max(0); size = hi - lo; big = size.max()
        p = p - (lo + hi) / 2 if k in MIDDLE else p - [(lo[0] + hi[0]) / 2, lo[1], (lo[2] + hi[2]) / 2]
        p = p / big
        ao = src[:-4] + '_ao.png'
        if os.path.exists(ao) and k not in {'clown', 'tang', 'puffer', 'shark', 'jelly', 'mask', 'vase'}:    # 떠 있는 것은 바닥 그늘이 없음
            a = np.asarray(Image.open(ao).convert('L').resize(color.size), 'f4') / 255; a = .45 + .55 * np.clip(a * 1.15, 0, 1)
            color = Image.fromarray((np.asarray(color, 'f4') * a[..., None]).clip(0, 255).astype('u1'))
        side = SIZE.get(k, 512)
        color.resize((side, side), Image.LANCZOS).save(f'{OUT}/{s}/{k}.webp', quality=84, method=6)
        if bump and k in BUMPS and s == 'r': bump.resize((side,) * 2, Image.LANCZOS).save(f'{OUT}/{s}/{k}_n.webp', quality=82, method=6)
        assert len(p) < 65536
        pack[k] = dict(size=[round(float(x / big), 4) for x in size], p=b64((p * 32000).round().astype('<i2')), n=b64((n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-6) * 127).round().astype('i1')), u=b64((u.clip(0, 1) * 65535).round().astype('<u2')), i=b64(i.astype('<u2')))
    json.dump(pack, open(f'{OUT}/m_{s}.json', 'w'), separators=(',', ':'))
    # 이어 붙는 바닥·절벽: 가장자리 1/6을 반대쪽과 섞음
    for k in ('sand', 'cliff'):
        a = np.asarray(Image.open(f'{HERE}/pic/{s}_{k}.png').convert('RGB'), 'f4'); m = a.shape[0] // 6
        for _ in range(2):
            h = a.shape[0]; w = np.linspace(0, 1, m)[:, None, None]
            a = np.concatenate([a[:m] * w + a[h - m:] * (1 - w), a[m:h - m]]); a = a.transpose(1, 0, 2)
        low = np.asarray(Image.fromarray(a.clip(0, 255).astype('u1')).resize((6, 6), Image.BOX).resize((a.shape[1], a.shape[0]), Image.BICUBIC), 'f4')
        a = a - (low - low.mean((0, 1))) * .8
        Image.fromarray(a.clip(0, 255).astype('u1')).resize((768, 768) if k == 'sand' else (512, 512), Image.LANCZOS).save(f'{OUT}/{s}/{k}.webp', quality=80, method=6)
    im = C.trim(C.cut(Image.open(f'{HERE}/pic/{s}_kelp.png'), shadow=False)); im = im.resize((192, 768), Image.LANCZOS); im.save(f'{OUT}/{s}/kelp.webp', quality=86, method=6)
    raw = Image.open(f'{HERE}/pic/{s}_jelly.png').convert('RGB'); im = C.cut(raw, shadow=False); pad = Image.new('L', (im.width + 2, im.height + 2)); pad.paste(im.getchannel('A').point(lambda v: 255 if v > 90 else 0), (1, 1))
    ImageDraw.floodfill(pad, (0, 0), 128); hole = np.asarray(pad)[1:-1, 1:-1] == 0; hole[int(im.height * .45):] = False                     # 갓의 하얀 반사가 바탕으로 잘려 나간 구멍은 본디 그림으로 메움
    im.paste(raw.convert('RGBA'), (0, 0), Image.fromarray(hole.astype('u1') * 255).filter(ImageFilter.MaxFilter(21))); im = C.trim(im); im.thumbnail((512, 512), Image.LANCZOS); im.save(f'{OUT}/{s}/jelly.webp', quality=86, method=6)
    for k in ('clown', 'tang', 'puffer', 'vase', 'chest', 'mask', 'subf', 'shark'):
        im = C.trim(C.cut(Image.open(f'{HERE}/pic/{s}_{k}.png'), shadow=False)); side = max(im.size); sq = Image.new('RGBA', (side, side)); sq.paste(im, ((side - im.width) // 2, (side - im.height) // 2)); sq.resize((144, 144), Image.LANCZOS).save(f'{OUT}/{s}/i_{k}.webp', quality=86, method=6)
    print(s, sum(os.path.getsize(f'{OUT}/{s}/{f}') for f in os.listdir(f'{OUT}/{s}')) // 1024, 'KB 그림 ·', os.path.getsize(f'{OUT}/m_{s}.json') // 1024, 'KB 모양')
