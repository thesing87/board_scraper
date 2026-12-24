"""배낭 기사 올리기(2026-12)에 더한 그림을 묶어 app/static/bagknight에 더하고, 자리표(bagknight-art.js)에 그 줄만 보탬. 먼저 있던 묶음은 건드리지 않음
원본: output/art_tool/out/bagup/cut/*.png (로컬 AI로 뽑아 cut.py로 배경을 지운 것. 주문은 output/bagknight_up/tool/order*.py)
output/art_tool에서  venv/Scripts/python.exe -X utf8 ../../mockups/games-graphics-tool/bagknight/more.py"""
import glob, hashlib, json, os, re, sys, tempfile
import numpy as np
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
SRC, OUT, JS = (os.path.join(ROOT, *p) for p in (('output', 'art_tool', 'out', 'bagup', 'cut'), ('app', 'static', 'bagknight'), ('app', 'static', 'bagknight-art.js')))
sys.path.insert(0, HERE)
os.chdir(tempfile.mkdtemp())      # pack.py가 켜질 때 next/ 폴더를 만듦
from pack import shrink

# 자세: 이름 → (원본, 배율(원본 한 점이 화면 몇 칸), 몸 가운데(허리띠) x, 바닥 y, 무기를 쥔 주먹 x, y, 무기의 각도)
POSE = {
    'boy': dict(go1=('boy-r1', .079, 320, 618, 547, 328, .6), go2=('boy-low', .0793, 270, 600, 488, 358, .55), go3=('boy-p1', .0848, 300, 600, 440, 304, .4), go4=('boy-up', .087, 275, 617, 445, 235, .35),
                coil=('boy-cut0', .083, 330, 600, 325, 75, -.8), lunge=('boy-c3', .0793, 300, 585, 418, 485, 1.7)),
    'helm': dict(go1=('nhelm-r1a', .0895, 290, 618, 445, 340, .6), go2=('nhelm-lowb', .0865, 225, 600, 350, 345, .5), go3=('nhelm-pb', .0895, 218, 608, 310, 330, .45), go4=('nhelm-upa', .0955, 225, 628, 335, 285, .4),
                 lunge=('nhelm-c3a', .085, 240, 615, 575, 380, 1.7), cast=('nhelm-castb', .094, 215, 596, 300, 35, -.2)),
    'girl': dict(go1=('ngirl-r1a', .0845, 340, 620, 515, 318, .6), go2=('ngirl-lowb', .0885, 240, 598, 415, 307, .5), go3=('ngirl-pb', .0893, 265, 613, 345, 305, .45), go4=('ngirl-upa', .0905, 330, 668, 470, 235, .4),
                 coil=('ngirl-cut0b', .09, 300, 610, 225, 35, -.8), lunge=('ngirl-c3b', .0865, 275, 610, 530, 335, 1.7), cast=('ngirl-casta', .089, 320, 648, 398, 35, -.2)),
}
# 쓰러진 괴물: 이름 → (원본, 배율, 발 x, 발 y). 발 자리가 없으면 아래 가운데
FELL = dict(slimed=('slimed', .0535, 350, 492), goblind=('goblind', .08, 330, 500), batd=('nbatda', .084), beetled=('nbeetleda', .073), shroomd=('nshroomdb', .072), impd=('nimpda', .088), bonesd=('nbonesda', .086), kingd=('nkingda', .16))
# 물건 그림: 이름 → (원본, 가로 칸, 세로 칸). 한 칸은 128점
ITEM = dict(whirl=('sk-boy', 1, 1), quake=('sk-helm', 1, 1), rain=('sk-girl', 1, 1))
if os.path.exists(os.path.join(HERE, 'more_items.json')):
    ITEM.update({k: tuple(v) for k, v in json.load(open(os.path.join(HERE, 'more_items.json'), encoding='utf-8')).items()})


def raw(k):
    """원본. 머리카락 사이 같은 틈에 남은 자홍 배경 점을 지움(사람 그림만)"""
    im = Image.open(os.path.join(SRC, k + '.png')).convert('RGBA')
    if k.startswith(('nhelm', 'ngirl')):
        a = np.array(im).astype(int)
        r, g, b = a[..., 0], a[..., 1], a[..., 2]
        a[(np.minimum(r, b) - g > 40) & (b > r * .72), 3] = 0
        if k in ('nhelm-r1a', 'nhelm-lowb', 'nhelm-upa', 'nhelm-c3a'):      # 깃털이 자줏빛으로 어둡게 나온 것을 다른 자세처럼 붉게(달릴 때 깜빡이지 않게)
            p = a[:135]
            m = (p[..., 0] > p[..., 1] * 1.7) & (p[..., 0] > p[..., 2] * 1.15) & (p[..., 0] > 45) & (p[..., 1] < 90)
            p[m] = np.clip(p[m] * [1.45, 1.05, .72, 1], 0, 255)
        im = Image.fromarray(a.astype('uint8'))
    if k in ('nflash', 'hammer', 'forge'):      # 자홍 배경이 비쳐 분홍이 된 빛을 노란빛(모루의 칼은 주황빛)으로
        a = np.array(im).astype(int)
        r, g, b = a[..., 0], a[..., 1], a[..., 2]
        m = (r - g > 40) & (b - g > 15) & (r > 150)
        a[m] = np.stack([r[m], (r[m] * (.5 if k == 'forge' else .84)).astype(int), (r[m] * (.12 if k == 'forge' else .35)).astype(int), a[..., 3][m]], 1)
        im = Image.fromarray(a.astype('uint8'))
    if k == 'nshroomdb':      # 갓 옆에 붙어 나온 보라 혹
        a = np.array(im).astype(int)
        a[:140, 460:][(a[:140, 460:, 2] > a[:140, 460:, 0] * .8) & (a[:140, 460:, 2] > a[:140, 460:, 1])] = 0
        im = Image.fromarray(a.astype('uint8'))
    return im


bb = lambda im: im.getchannel('A').point(lambda v: 255 if v > 40 else 0).getbbox()


def save(im, name, q=86):
    f = os.path.join(OUT, name + '.webp')
    im.save(f, quality=q, method=6)
    print(name, im.size, os.path.getsize(f) // 1024, 'KB')


def piece(k, css, px, fx=None, fy=None):
    """→ (그림, 화면에서의 크기, 발 x, 발 y)"""
    im = raw(k)
    b = bb(im)
    c = shrink(im.crop(b), css * px)
    return c, round(1 / px, 4), round(((im.width / 2 if fx is None else fx) - b[0]) * css * px, 1), round(((b[3] - 4 if fy is None else fy) - b[1]) * css * px, 1)


def sheet(name, spr, W, art):
    x = y = h = 0
    pos = {}
    for k in sorted(spr, key=lambda k: -spr[k][0].height):
        im = spr[k][0]
        if x + im.width + 2 > W:
            x, y, h = 0, y + h + 2, 0
        pos[k] = (x, y)
        x, h = x + im.width + 2, max(h, im.height)
    A = Image.new('RGBA', (W, y + h))
    for k, (x, y) in pos.items():
        im, z, fx, fy = spr[k]
        A.paste(im, (x, y))
        art['spr'][k] = [name, x, y, im.width, im.height, fx, fy, z]
    save(A.crop((0, 0, A.getchannel('A').getbbox()[2], A.height)), name)
    art['sheet'][name] = name


text = open(JS, encoding='utf-8').read()
head = text[:text.index('const ART = ')]
art = json.loads(re.search(r'const ART = (\{.*\});', text, re.S).group(1))
for w, l in POSE.items():
    sheet(w + '2', {f'{w}-{p}': piece(k, css, 4.6, ax, gy) for p, (k, css, ax, gy, *_) in l.items()}, 900, art)
    for p, (_, css, ax, gy, fx, fy, an) in l.items():
        art['hand'][w][p] = [round((fx - ax) * css, 1), round((fy - gy) * css, 1), an]
# 투구 기사의 팔 치켜든 자세는 먼저 있던 그림이 더 나아서 그대로 씀(새로 뽑은 것은 팔이 셋)
art['spr']['helm-coil'], art['hand']['helm']['coil'] = art['spr']['helm-wind'], art['hand']['helm']['wind']
sheet('fell', {k: piece(v[0], v[1], 3 if k == 'kingd' else 4.4, *v[2:]) for k, v in FELL.items()}, 1000, art)
for k, (src, w, h) in ITEM.items():
    im = raw(src)
    im = im.crop(bb(im))
    save(shrink(im, min(w * 128 / im.width, h * 128 / im.height, 1)), 'i-' + k, 88)
    if k not in art['item']:
        art['item'].append(k)
h = hashlib.sha1()
for f in sorted(glob.glob(OUT + '/*')):
    if f.endswith('.webp'):
        h.update(os.path.basename(f).encode() + open(f, 'rb').read())
art['v'] = h.hexdigest()[:10]
body = json.dumps(art, ensure_ascii=False, separators=(',', ':')).replace('],"', '],\n"').replace('},"', '},\n"')
open(JS, 'w', encoding='utf-8', newline='\n').write(head + 'const ART = ' + body + ';\n')
print(len(art['spr']), '자리,', art['v'])
