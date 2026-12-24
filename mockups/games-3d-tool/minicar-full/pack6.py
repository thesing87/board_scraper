"""다시 펼친 형태(form/)와 붙인 2D 그림(skin/)을 게임 형식으로 묶음: pack6.py <minicar|submarine>/<이름>... [--game] → 시험은 form/game/<게임>/, --game이면 app/static/<게임>/ 에 바로
모양의 자리·크기·바퀴 자리는 pack4.py, pack3.py와 똑같음"""
import base64, json, os, sys
import numpy as np
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); argv = sys.argv; sys.argv = ['bake6']; import bake6, soft9; sys.argv = argv
TINT = {'sub2': (1.10, 1.20, 1.50)}      # 새 그림에서 검어진 남색을 예전 색으로
LIFT = {'gulper': 34}      # 너무 까매서 심해에서 안 보이는 것은 살짝 밝힘
KEEP = {'r_rock'} | {'r_' + k for k in 'subf sub2 sub3 sub4 wreck rock spire gate statue whale levi skull'.split()}      # 원본과 자세가 다르거나, 요철 그림이 옛 음영에 맞춰진 것은 그대로
def pull(path, a, b): s = open(path, encoding='utf-8').read(); i = s.index(a); return s[i:s.index(b, i)]
SUB = HERE + '/../art_submarine'; space = dict(np=np, json=json, HERE=SUB); exec(pull(SUB + '/pack.py', 'def turn', 'b64 = '), space); turn = space['turn']; exec(pull(SUB + '/pack3.py', 'FLOAT = ', 'b64 = '), space)
FLOAT, BUMP, SHADE, WIDE = (space[k] for k in ('FLOAT', 'BUMP', 'SHADE', 'WIDE')); CARS = 'red blue yellow green police ice fire gold'.split(); WHEEL = json.load(open(HERE + '/wheel.json')); b64 = lambda a: base64.b64encode(a.tobytes()).decode()
sys.path.insert(0, HERE + '/../../mockups/games-graphics-tool'); import cut as CUT, cv2
lab = lambda a, k=cv2.COLOR_RGB2LAB: cv2.cvtColor(a.astype('f4'), k)
def tone(c, pic, car):
    """새로 그린 색은 빛을 걷어 낸 것이라 원래 그림보다 밝고 쨍함 → 색이 짙은 곳의 밝기·짙기·빛깔을 원래 그림에 맞춤 (흰색과 검정은 그대로)"""
    a = np.asarray(CUT.cut(Image.open(pic), shadow=False)); ref = lab(a[a[..., 3] > 200][None, :, :3] / 255)[0]; L = lab(c / 255); now = L[::5, ::5].reshape(-1, 3)
    def sums(x): k = np.hypot(x[:, 1], x[:, 2]); m = k > 12; return (None if m.mean() < .08 else (np.average(x[m, 0], weights=k[m]), k[m].mean(), np.arctan2(x[m, 2].mean(), x[m, 1].mean()), np.hypot(x[m, 1].mean(), x[m, 2].mean()) / k[m].mean()))
    A, B = sums(ref), sums(now)
    if not A or not B: return c, None
    fl, fc = np.clip((A[0] / B[0]) ** .8, .8, .9 if car else 1.), np.clip((A[1] / B[1]) ** .8, 1. if car else .76, 1.05); dh = np.clip((A[2] - B[2] + np.pi) % (2 * np.pi) - np.pi, -.07, .07) if min(A[3], B[3]) > .8 else 0.
    k = np.hypot(L[..., 1], L[..., 2]); m = np.clip(k / 28, 0, 1); cs, sn = np.cos(dh * m), np.sin(dh * m); g = 1 + (fc - 1) * m; L = np.stack([L[..., 0] * (1 + (fl - 1) * m), (L[..., 1] * cs - L[..., 2] * sn) * g, (L[..., 1] * sn + L[..., 2] * cs) * g], -1)
    return lab(L, cv2.COLOR_LAB2RGB).clip(0, 1) * 255, [round(float(v), 2) for v in (fl, fc, np.degrees(dh))]
SIDE = json.load(open(HERE + '/side6.json')) if os.path.exists(HERE + '/side6.json') else {}
for full in [a for a in argv[1:] if '/' in a]:
    game, k = full.split('/'); me = 'r_' + k; mini = game == 'minicar'; yaw = json.load(open((HERE if mini else SUB) + '/yaw.json')); new9 = os.path.exists(f'{HERE}/form9/{me}.glb') and '--old' not in argv; FM, SK = ('form9', 'skin9') if new9 else ('form', 'skin'); p, n, u, i = bake6.read(f'{HERE}/{FM}/{me}.glb'); p, n, u, i, said = soft9.soften(me, p, n, u, i) if me not in KEEP else (p, n, u, i, '음영 그대로')
    if me in yaw: p, n = (p @ np.array(yaw[me]), n @ np.array(yaw[me])) if isinstance(yaw[me][0], list) else (turn(p, *yaw[me]), turn(n, *yaw[me]))
    w = 1 if mini else WIDE.get(k, 1); p = p * [w, 1, w]; lo, hi = p.min(0), p.max(0); size = hi - lo; big = size[2] if k in CARS else size.max(); p = (p - ((lo + hi) / 2 if not mini and k in FLOAT else [(lo[0] + hi[0]) / 2, lo[1], (lo[2] + hi[2]) / 2])) / big
    out = f'{HERE}/../../app/static/{game}' if '--game' in argv else f'{HERE}/form/game/{game}'; os.makedirs(out, exist_ok=True)
    old = Image.open(f'{HERE}/../../app/static/{game}/{k}.webp').size[0]; side = SIDE.get(k, max(384, old)); c = np.asarray(Image.open(f'{HERE}/{SK}/{me}.png').convert('RGB'), 'f4'); ao = f'{HERE}/{FM}/{me}_ao.png'; c, how = tone(c, f"{HERE if mini else SUB}/pic/{me}.png", k in CARS)
    c = c + (1 - c / 255) * LIFT.get(k, 0)
    if k in TINT: m = np.clip((c[..., 2:] + 14 - c[..., :1]) / 14, 0, 1); c = c * (1 + (np.array(TINT[k]) - 1) * m)      # 붉은 줄은 빼고 바탕색만
    if os.path.exists(ao) and (mini or k in SHADE):
        a = np.asarray(Image.open(ao).convert('L').resize((2048, 2048), Image.BICUBIC), 'f4') / 255; a = np.clip(a * 1.15, 0, 1); a = .72 + .28 * a if k in CARS else .5 + .5 * a if mini else .45 + .55 * a; c = c * a[..., None]
    Image.fromarray(c.clip(0, 255).astype('u1')).resize((side, side), Image.LANCZOS).save(f'{out}/{k}.webp', quality=84, method=6); files = [f'{out}/{k}.webp']
    if not mini and k in BUMP: b = f'{HERE}/{FM}/{me}_n.png'; Image.open(b).convert('RGB').resize((min(side, 768),) * 2, Image.LANCZOS).save(f'{out}/{k}-n.webp', quality=78, method=6); files.append(f'{out}/{k}-n.webp')
    o = dict(size=[round(float(x / big), 4) for x in size], p=b64((p * 32000).round().clip(-32767, 32767).astype('<i2')), n=b64((n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-6) * 127).round().astype('i1')), u=b64((u.clip(0, 1) * 65535).round().astype('<u2')), i=b64(i.astype('<u2')))
    if mini and me in WHEEL: o['wheel'] = WHEEL[me]
    j = f"{out}/{'m-' if mini else ''}{k}.json"; json.dump(o, open(j, 'w'), separators=(',', ':')); was = f"{HERE}/../../app/static/{game}/"; print(k, said, how, len(p), '점', len(i) // 3, '면', o['size'], side, '칸', [os.path.getsize(f) // 1024 for f in [j, *files]], 'KB / 지금', [os.path.getsize(was + os.path.basename(f)) // 1024 for f in [j, *files]], '크기 차이', np.abs(np.array(json.load(open(was + os.path.basename(j)))['size']) - o['size']).max().round(4), flush=True)
