"""정식 게임용으로 묶기 → app/static/submarine/. 모양은 이름.json, 색은 이름.webp, 요철은 이름-n.webp, 도감 그림은 i-이름.webp
사용법: pack3.py [이름...]  (이름이 없으면 모두. 특별한 이름: ground icons plants title card)   FILL=1이면 아직 없는 모델은 바위로 채움(시험용)"""
import base64, glob, json, os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
HERE = os.path.dirname(os.path.abspath(__file__)); sys.argv, ARGS = [sys.argv[0], os.devnull, ''], sys.argv[1:]
src = open(HERE + '/pack.py', encoding='utf-8').read().split('b64 = lambda')[0]; exec(compile(src, 'pack.py', 'exec'))      # read, turn, C
OUT = os.path.abspath(HERE + '/../../app/static/submarine'); os.makedirs(OUT, exist_ok=True)
FLOAT = set('subf sub2 sub3 sub4 clown tang puffer shark turtle octo mola whale hammer seahorse firefly nautilus angler gsquid dumbo gulper levi mask crown heart star bell'.split())     # 가운데가 0 (나머지는 바닥이 0)
STAND = set('rock spire coral1 coral2 chest vase wreck boat column gate statue block bust vent crystal tube geode isopod anem clam ribs skull'.split())
BUMP = set('subf sub2 sub3 sub4 wreck rock spire gate statue whale levi skull'.split())
SIDE = dict(subf=1024, sub2=1024, sub3=1024, sub4=1024, wreck=1024, gate=1024, whale=1024, levi=1024, gsquid=1024, statue=1024, ribs=512, bell=1024)
SHADE = STAND - {'vase', 'coral1', 'coral2', 'anem', 'crystal'} | {'bell'}
WIDE = {'spire': .95}
b64 = lambda a: base64.b64encode(a.tobytes()).decode()
kb = lambda *n: sum(os.path.getsize(f'{OUT}/{x}') for x in n if os.path.exists(f'{OUT}/{x}')) // 1024
want = ARGS or [*sorted(FLOAT | STAND), 'ground', 'icons', 'plants', 'title', 'card']

for k in [x for x in want if x in FLOAT | STAND]:
    src = f'{HERE}/web/r_{k}.glb'; me = 'r_' + k
    if not os.path.exists(src):
        if not os.environ.get('FILL') or os.path.exists(f'{OUT}/{k}.json'): print('아직', k); continue
        src, me = f'{HERE}/web/r_{"subf" if k.startswith("sub") else "rock"}.glb', 'r_subf' if k.startswith('sub') else 'r_rock'
    p, n, u, i, color, bump = read(src)
    if me in YAW: p, n = (p @ np.array(YAW[me]), n @ np.array(YAW[me])) if isinstance(YAW[me][0], list) else (turn(p, *YAW[me]), turn(n, *YAW[me]))      # 각도 또는 3x3 (sym.py)
    w = WIDE.get(k, 1); p = p * [w, 1, w]
    lo, hi = p.min(0), p.max(0); size = hi - lo; big = size.max()
    p = (p - ((lo + hi) / 2 if k in FLOAT else [(lo[0] + hi[0]) / 2, lo[1], (lo[2] + hi[2]) / 2])) / big
    ao = src[:-4] + '_ao.png'
    if os.path.exists(ao) and k in SHADE:
        a = np.asarray(Image.open(ao).convert('L').resize(color.size), 'f4') / 255; a = .45 + .55 * np.clip(a * 1.15, 0, 1)
        color = Image.fromarray((np.asarray(color, 'f4') * a[..., None]).clip(0, 255).astype('u1'))
    side = SIDE.get(k, 512); color.resize((side, side), Image.LANCZOS).save(f'{OUT}/{k}.webp', quality=82, method=6)
    if k in BUMP: (bump or Image.new('RGB', (64, 64), (128, 128, 255))).resize((min(side, 768),) * 2, Image.LANCZOS).save(f'{OUT}/{k}-n.webp', quality=78, method=6)
    assert len(p) < 65536, k
    json.dump(dict(size=[round(float(x / big), 4) for x in size], p=b64((p * 32000).round().astype('<i2')), n=b64((n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-6) * 127).round().astype('i1')),
                   u=b64((u.clip(0, 1) * 65535).round().astype('<u2')), i=b64(i.astype('<u2'))), open(f'{OUT}/{k}.json', 'w'), separators=(',', ':'))
    print(k, len(p), '점', len(i) // 3, '면', [round(float(x / big), 2) for x in size], kb(k + '.json', k + '.webp', k + '-n.webp'), 'KB', '' if me[2:] == k else '(채움)')

if 'ground' in want:                                                       # 이어 붙는 바닥과 벽: 가장자리 1/6을 반대쪽과 섞고 밝기를 고르게
    for k in ('sand', 'cliff'):
        for no in ('', '2', '3', '4'):
            a = np.asarray(Image.open(f'{HERE}/pic/r_{k}{no}.png').convert('RGB'), 'f4'); m = a.shape[0] // 6
            for _ in range(2):
                h = a.shape[0]; w = np.linspace(0, 1, m)[:, None, None]
                a = np.concatenate([a[:m] * w + a[h - m:] * (1 - w), a[m:h - m]]); a = a.transpose(1, 0, 2)
            low = np.asarray(Image.fromarray(a.clip(0, 255).astype('u1')).resize((6, 6), Image.BOX).resize((a.shape[1], a.shape[0]), Image.BICUBIC), 'f4'); a = a - (low - low.mean((0, 1))) * .8
            Image.fromarray(a.clip(0, 255).astype('u1')).resize((768, 768) if k == 'sand' else (512, 512), Image.LANCZOS).save(f'{OUT}/{k}{no}.webp', quality=80, method=6); print(k + no, kb(f'{k}{no}.webp'), 'KB', a.mean((0, 1)).round())

def square(im, side, path, q=86):
    im = C.trim(im); s = max(im.size); sq = Image.new('RGBA', (s, s)); sq.paste(im, ((s - im.width) // 2, (s - im.height) // 2)); sq.resize((side, side), Image.LANCZOS).save(path, quality=q, method=6)
if 'plants' in want:                                                       # 해초와 해파리는 그림 한 장 그대로
    im = C.trim(C.cut(Image.open(f'{HERE}/pic/r_kelp.png'), shadow=False)); im.resize((192, 768), Image.LANCZOS).save(f'{OUT}/kelp.webp', quality=86, method=6)
    raw = Image.open(f'{HERE}/pic/r_jelly.png').convert('RGB'); im = C.cut(raw, shadow=False); pad = Image.new('L', (im.width + 2, im.height + 2)); pad.paste(im.getchannel('A').point(lambda v: 255 if v > 90 else 0), (1, 1))
    ImageDraw.floodfill(pad, (0, 0), 128); hole = np.asarray(pad)[1:-1, 1:-1] == 0; hole[int(im.height * .45):] = False                     # 갓의 하얀 반사가 잘려 나간 구멍은 본디 그림으로 메움
    im.paste(raw.convert('RGBA'), (0, 0), Image.fromarray(hole.astype('u1') * 255).filter(ImageFilter.MaxFilter(21))); im = C.trim(im); im.thumbnail((512, 512), Image.LANCZOS); im.save(f'{OUT}/jelly.webp', quality=86, method=6)
if 'icons' in want:
    for k in 'clown tang puffer vase chest mask turtle seahorse octo mola bust crown whale firefly nautilus angler geode heart gsquid isopod dumbo gulper clam star levi subf sub2 sub3 sub4'.split():
        if os.path.exists(f'{HERE}/pic/r_{k}.png'): square(C.cut(Image.open(f'{HERE}/pic/r_{k}.png'), shadow=False), 192, f'{OUT}/i-{k}.webp')
        else: print('그림 없음', k)
if 'title' in want:                                                        # 제목과 숫자 글꼴: 게임에 나오는 글자만 (Noto Sans KR, OFL)
    from fontTools import subset
    from fontTools.ttLib import TTFont
    from fontTools.varLib.instancer import instantiateVariableFont
    text = ''.join(open(f, encoding='utf-8').read() for f in glob.glob(OUT + '/../submarine*.*') if f.endswith(('.js', '.html'))); use = sorted({c for c in text if ord(c) > 31} | set('0123456789+,.%'))
    o = subset.Options(); o.flavor = 'woff2'; o.layout_features = ['kern', 'palt', 'tnum']
    f = subset.load_font(r'C:\Windows\Fonts\NotoSansKR-VF.ttf', o); s = subset.Subsetter(o); s.populate(text=''.join(use)); s.subset(f); f = instantiateVariableFont(f, {'wght': 900}); subset.save_font(f, f'{OUT}/title.woff2', o); print('글자', len(use), kb('title.woff2'), 'KB')
if 'card' in want and os.path.exists(f'{HERE}/pic/card.png'):
    Image.open(f'{HERE}/pic/card.png').convert('RGB').resize((640, 640), Image.LANCZOS).save(f'{OUT}/card.webp', quality=84, method=6)
    im = Image.open(f'{HERE}/pic/card.png').convert('RGB'); w = im.width; im.crop([int(w * v) for v in (.24, .30, .74, .80)]).resize((192, 192), Image.LANCZOS).save(f'{OUT}/icon.webp', quality=86, method=6)      # 잠수정만 가까이
print('모두', sum(os.path.getsize(f) for f in glob.glob(OUT + '/*')) // 1024, 'KB')
