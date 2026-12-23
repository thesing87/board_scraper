"""정식 '거실 그랑프리'용으로 묶기 → app/static/minicar/. 모양은 m-이름.json, 색은 이름.webp
사용법: pack4.py [이름...]  (이름이 없으면 모두. 특별한 이름: flat title card)   차 그림(i-이름.webp)은 icons4.py가 따로"""
import base64, glob, json, os, sys
import numpy as np
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__)); ARGS = sys.argv[1:]; sys.argv = [sys.argv[0], os.devnull, '']
src = open(HERE + '/../art_submarine/pack.py', encoding='utf-8').read().split('b64 = lambda')[0]; exec(compile(src.replace("HERE = os.path.dirname(os.path.abspath(__file__));", f"HERE = {HERE!r};"), 'pack', 'exec'))      # read, turn, YAW, C
OUT = os.path.abspath(HERE + '/../../app/static/minicar'); os.makedirs(OUT, exist_ok=True)
WHEEL = json.load(open(HERE + '/wheel.json')); CARS = 'red blue yellow green police ice fire gold'.split()
THINGS = 'cat teddy duck mug milk lemon pot engine wagon dino rocket soap bottle basket'.split(); SIDE = dict(cat=768, engine=768, wagon=512, dino=512, basket=768, pot=512, milk=256, lemon=256, soap=256, duck=384, mug=384, bottle=256)
b64 = lambda a: base64.b64encode(a.tobytes()).decode(); kb = lambda *n: sum(os.path.getsize(f'{OUT}/{x}') for x in n) // 1024
want = ARGS or [*CARS, *THINGS, 'flat', 'title', 'card']
for k in [x for x in want if x in CARS + THINGS]:
    src, me = f'{HERE}/web/r_{k}.glb', 'r_' + k
    if not os.path.exists(src): print('아직', k); continue
    p, n, u, i, color, bump = read(src)
    if me in YAW: p, n = (p @ np.array(YAW[me]), n @ np.array(YAW[me])) if isinstance(YAW[me][0], list) else (turn(p, *YAW[me]), turn(n, *YAW[me]))
    lo, hi = p.min(0), p.max(0); size = hi - lo; big = size[2] if k in CARS else size.max(); p = (p - [(lo[0] + hi[0]) / 2, lo[1], (lo[2] + hi[2]) / 2]) / big      # 차는 길이가 1
    assert np.abs(p).max() <= 1.02, (k, np.abs(p).max())
    ao = src[:-4] + '_ao.png'
    if os.path.exists(ao):
        a = np.clip(np.asarray(Image.open(ao).convert('L').resize(color.size), 'f4') / 255 * 1.15, 0, 1); a = (.78 + .22 * a) * 1.28 if k in CARS else .5 + .5 * a
        color = Image.fromarray((np.asarray(color.convert('RGB'), 'f4') * a[..., None]).clip(0, 255).astype('u1'))
    side = 1024 if k in CARS else SIDE.get(k, 512); color.convert('RGB').resize((side, side), Image.LANCZOS).save(f'{OUT}/{k}.webp', quality=84, method=6)
    o = dict(size=[round(float(x / big), 4) for x in size], p=b64((p * 32000).round().clip(-32767, 32767).astype('<i2')), n=b64((n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-6) * 127).round().astype('i1')), u=b64((u.clip(0, 1) * 65535).round().astype('<u2')), i=b64(i.astype('<u2')))
    if me in WHEEL: o['wheel'] = WHEEL[me]
    json.dump(o, open(f'{OUT}/m-{k}.json', 'w'), separators=(',', ':')); print(k, len(p), '점', len(i) // 3, '면', o['size'], kb(f'm-{k}.json', f'{k}.webp'), 'KB')
if 'flat' in want:                                                         # 책 표지, 블록 여섯 면, 로봇청소기 윗면, 바퀴, 도마, 놀이 매트, 욕실 매트
    M = HERE + '/../../mockups/games-minicar'
    for a, b in (('cover_0', 'cover-0'), ('cover_1', 'cover-1'), ('blocks', 'blocks'), ('vac', 'vac'), ('r/wheel', 'wheel')): open(f'{OUT}/{b}.webp', 'wb').write(open(f'{M}/{a}.webp', 'rb').read())
    for k, size in (('board', (384, 512)), ('playmat', (1024, 690)), ('bathmat', (512, 384))):
        im = Image.open(f'{HERE}/pic/{k}.png').convert('RGB'); w, h = im.size; t = size[0] / size[1]; c = (w, w / t) if w / h < t else (h * t, h); m = .985
        im.crop([int(v) for v in ((w - c[0] * m) / 2, (h - c[1] * m) / 2, (w + c[0] * m) / 2, (h + c[1] * m) / 2)]).resize(size, Image.LANCZOS).save(f'{OUT}/{k}.webp', quality=82, method=6)
    print('그림', kb('cover-0.webp', 'cover-1.webp', 'blocks.webp', 'vac.webp', 'wheel.webp', 'board.webp', 'playmat.webp', 'bathmat.webp'), 'KB')
if 'title' in want:                                                        # 제목과 숫자 글꼴: 게임에 나오는 글자만 (Noto Sans KR, OFL)
    from fontTools import subset
    from fontTools.varLib.instancer import instantiateVariableFont
    text = ''.join(open(f, encoding='utf-8').read() for f in glob.glob(OUT + '/../minicar*.*') if f.endswith(('.js', '.html'))); use = sorted({c for c in text if ord(c) > 31} | set('0123456789+,.%'))
    o = subset.Options(); o.flavor = 'woff2'; o.layout_features = ['kern', 'palt', 'tnum']
    f = subset.load_font(r'C:\Windows\Fonts\NotoSansKR-VF.ttf', o); s = subset.Subsetter(o); s.populate(text=''.join(use)); s.subset(f); f = instantiateVariableFont(f, {'wght': 900}); subset.save_font(f, f'{OUT}/title.woff2', o); print('글자', len(use), kb('title.woff2'), 'KB')
if 'card' in want:
    im = Image.open(f'{HERE}/pic/card.png').convert('RGB')      # 1536×768: 카드는 글자가 아래에 오므로 차들이 위쪽에 오게, 아이콘은 빨간 차만
    im.crop((330, 330, 1162, 768)).resize((960, 505), Image.LANCZOS).save(f'{OUT}/card.webp', quality=84, method=6); im.crop((398, 262, 904, 768)).resize((192, 192), Image.LANCZOS).save(f'{OUT}/icon.webp', quality=88, method=6)
print('모두', sum(os.path.getsize(f) for f in glob.glob(OUT + '/*')) // 1024, 'KB')
