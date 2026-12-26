"""모양은 좋은데 색만 틀리게 나온 것의 겉면 그림을 바로잡음 (다시 만들지 않음). mend.py 뒤, pack.mjs 앞에 한 번 (다시 돌려도 처음 것에서 다시 함)
output/art_tool/venv/Scripts/python.exe -X utf8 tint.py [이름…]     output/art_hole_ai/fix/<이름>/<이름>.glb 를 고침. 처음 것은 옆에 .was로 남김. 바꿀 색은 아래 RULE, 앞면의 한 군데만 새로 그릴 것은 SPOT (바로 세운 각도를 쓰므로 turn.py 뒤에)"""
import io, json, os, shutil, struct, sys
import numpy as np
from PIL import Image
W = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'output', 'art_hole_ai')
# 이름: (바꿀 색의 각도 처음, 끝, 가장 옅은 진하기, 새 각도, 각도를 모으는 정도, 진하기 배, 밝기 = v ** 이 값)
RULE = {'dog': (36, 66, .22, 29, .85, 1.12, .80), 'duck': (28, 58, .45, 49, .75, .92, .55)}

# 이름: 정면에서 본 상자(왼쪽 아래 0,0 ~ 오른쪽 위 1,1)의 타원 (가운데 x, y, 반지름 x, y) 안에 뒤에서부터 겹쳐 그릴 타원들 (가운데 x, y, 반지름 x, y, 색). 첫째 것이 칠할 곳
SPOT = {'kennel': [(.507, .364, .175, .168, '#3d251c'), (.507, .40, .13, .11, '#2e1a14'), (.49, .27, .135, .075, '#f6e7cf'), (.49, .275, .108, .055, '#86bdee')]}


def spot(im, name, j, d):
    """정면을 보는 겉면 가운데 타원 안에 드는 칸을 그림에서 찾아 새로 칠함"""
    def get(i): a = j['accessors'][i]; v = j['bufferViews'][a['bufferView']]; w = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3}[a['type']]; return np.frombuffer(d, {5123: 'u2', 5125: 'u4', 5126: 'f4'}[a['componentType']], a['count'] * w, v.get('byteOffset', 0) + a.get('byteOffset', 0)).reshape(-1, w)
    q = j['meshes'][0]['primitives'][0]; P = get(q['attributes']['POSITION']).astype(float) @ np.array(json.load(open(W + '/turn.json'))[name]['R']).T; U, F = get(q['attributes']['TEXCOORD_0']).astype(float), get(q['indices']).reshape(-1, 3).astype(int)
    P = (P - P.min(0)) / np.ptp(P, axis=0); px = np.asarray(im.convert('RGB'), float).copy(); H, B = px.shape[:2]; T = P[F]; N = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-12
    x, y, a, b, _ = SPOT[name][0]; near = (N[:, 2] > .3) & (T[..., 2].mean(1) > .5) & ((((T[..., 0] - x) / a) ** 2 + ((T[..., 1] - y) / b) ** 2).min(1) < 1.6); n = 0
    for f in F[near]:
        uv = U[f] * [B, H]; lo, hi = np.floor(uv.min(0) - 2).astype(int), np.ceil(uv.max(0) + 2).astype(int); gx, gy = np.meshgrid(np.arange(lo[0], hi[0]) + .5, np.arange(lo[1], hi[1]) + .5); e1, e2 = uv[1] - uv[0], uv[2] - uv[0]; det = e1[0] * e2[1] - e1[1] * e2[0]
        if abs(det) < 1e-9: continue
        s = ((gx - uv[0, 0]) * e2[1] - (gy - uv[0, 1]) * e2[0]) / det; t = ((gy - uv[0, 1]) * e1[0] - (gx - uv[0, 0]) * e1[1]) / det; pad = 1.5 / max(1, abs(det) ** .5); on = (s > -pad) & (t > -pad) & (s + t < 1 + pad); at = P[f[0]][:2] + s[..., None] * (P[f[1]] - P[f[0]])[:2] + t[..., None] * (P[f[2]] - P[f[0]])[:2]
        row, col = gy.astype(int) % H, gx.astype(int) % B; first = None
        for X, Y, A, C, color in SPOT[name]:
            w = np.clip((1 - np.hypot((at[..., 0] - X) / A, (at[..., 1] - Y) / C)) * 12 + .5, 0, 1) * on; first = w if first is None else first; w = np.minimum(w, first)[..., None]; px[row, col] = px[row, col] * (1 - w) + np.array([int(color[i:i + 2], 16) for i in (1, 3, 5)]) * w
        n += int((first > .5).sum())
    return Image.fromarray(px.round().astype('u1')), n / (H * B)


def smooth(a, b, v): t = np.clip((v - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)


def turn(im, a, b, thin, to, pull, deep, lift):
    h, s, v = np.moveaxis(np.asarray(im.convert('RGB').convert('HSV'), float), -1, 0); h, s, v = h * 360 / 255, s / 255, v / 255
    w = smooth(a - 6, a + 2, h) * (1 - smooth(b - 2, b + 6, h)) * smooth(thin * .7, thin * 1.3, s); h2 = h + (to - h) * pull; s2, v2 = np.clip(s * deep, 0, 1), v ** lift
    def rgb(h, s, v): return np.asarray(Image.fromarray(np.stack([h % 360 * 255 / 360, s * 255, v * 255], -1).round().astype('u1'), 'HSV').convert('RGB'), float)
    return Image.fromarray((np.asarray(im.convert('RGB'), float) * (1 - w[..., None]) + rgb(h2, s2, v2) * w[..., None]).round().astype('u1')), float((w > .5).mean())


def fix(name):
    path = f'{W}/fix/{name}/{name}.glb'; b = open(path, 'rb').read(); n = struct.unpack_from('<I', b, 12)[0]
    if 'tint' not in json.loads(b[20:20 + n])['asset'].get('extras', {}): shutil.copy(path, path + '.was')
    b = open(path + '.was', 'rb').read(); n = struct.unpack_from('<I', b, 12)[0]; j, d = json.loads(b[20:20 + n]), b[28 + n:]; m = j['materials'][j['meshes'][0]['primitives'][0]['material']]; tex = j['textures'][m['pbrMetallicRoughness']['baseColorTexture']['index']]; img = j['images'][tex.get('source', tex.get('extensions', {}).get('EXT_texture_webp', {}).get('source'))]
    parts = [bytearray(d[v.get('byteOffset', 0):v.get('byteOffset', 0) + v['byteLength']]) for v in j['bufferViews']]; im = Image.open(io.BytesIO(parts[img['bufferView']])); im, part = spot(im, name, j, d) if name in SPOT else turn(im, *RULE[name]); f = io.BytesIO(); im.save(f, 'PNG'); parts[img['bufferView']] = f.getvalue()
    if img['mimeType'] == 'image/webp': f = io.BytesIO(); im.save(f, 'WEBP', quality=92); parts[img['bufferView']] = f.getvalue()
    else: img['mimeType'] = 'image/png'
    out = b''
    for v, p in zip(j['bufferViews'], parts): v['byteOffset'] = len(out); v['byteLength'] = len(p); out += bytes(p) + b'\0' * (-len(p) % 4)
    j['buffers'][0]['byteLength'] = len(out); j['asset'].setdefault('extras', {})['tint'] = 1; t = json.dumps(j, separators=(',', ':')).encode(); t += b' ' * (-len(t) % 4)
    with open(path, 'wb') as f: f.write(struct.pack('<4sII', b'glTF', 2, 28 + len(t) + len(out)) + struct.pack('<I', len(t)) + b'JSON' + t + struct.pack('<I', len(out)) + b'BIN\0' + out)
    print(name, f'바꾼 넓이 {part:.0%}', len(out) >> 10, 'KB')


for k in sys.argv[1:] or [*RULE, *SPOT]: fix(k)
