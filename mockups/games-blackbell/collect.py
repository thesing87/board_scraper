"""검은 종의 자료를 app/static/blackbell/에 모음: 모형·그림·소리(이름의 _를 -로), 첫 화면·목록·공유 그림, 화면에 나오는 글자만 담은 글꼴
  output/art_tool/venv/Scripts/python.exe -X utf8 mockups/games-blackbell/collect.py [글꼴만: font]
- 원본: mockups/games-crypt/a·s (만드는 도구는 output/art_crypt), 첫 화면·목록 그림은 output/art_crypt/pic, 여정 그림은 output/dark_mock/pic
- 글꼴은 Noto Serif KR 굵게 (OFL). 화면 글을 고치면 'font'로 다시 돌릴 것. 그림을 바꾸면 blackbell-view.js의 VER를 올릴 것"""
import glob, hashlib, os, re, shutil, sys
from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer
from PIL import Image, ImageDraw, ImageFilter, ImageFont
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
S, OUT, SRC = f'{ROOT}/app/static', f'{ROOT}/app/static/blackbell', f'{ROOT}/mockups/games-crypt'
PIC, MOCK = f'{ROOT}/output/art_crypt/pic', f'{ROOT}/output/dark_mock/pic'
BOLD = f'{ROOT}/output/art_crypt/serif-800.ttf'
if not os.path.exists(BOLD):
    f = TTFont('C:/Windows/Fonts/NotoSerifKR-VF.ttf')
    instancer.instantiateVariableFont(f, {'wght': 800}, inplace=True)
    f.save(BOLD)

text = ''.join(open(f, encoding='utf-8').read() for f in glob.glob(f'{S}/blackbell*') if os.path.isfile(f))
use = ''.join(sorted({c for c in text if ord(c) > 31} | set('0123456789가나다라마바사아자차카타파하')))
o = subset.Options()
o.flavor, o.layout_features, o.hinting = 'woff2', ['kern', 'liga'], False
f = subset.load_font(BOLD, o)
s = subset.Subsetter(o)
s.populate(text=use)
s.subset(f)
subset.save_font(f, f'{OUT}/serif.woff2', o)
open(f'{OUT}/serif.txt', 'w', encoding='utf-8').write(use)      # 시험이 빠진 글자를 찾는 데 씀
css = f'{S}/blackbell.css'
if os.path.exists(css):
    t = open(css, encoding='utf-8', newline='').read()
    t, n = re.subn(r'serif\.woff2\?v=\w+"', f'serif.woff2?v={hashlib.md5(use.encode()).hexdigest()[:8]}"', t)
    assert n == 1, n
    open(css, 'w', encoding='utf-8', newline='').write(t)
print('글꼴', len(use), '자', os.path.getsize(f'{OUT}/serif.woff2') // 1024, 'KB')
if sys.argv[1:] == ['font']:
    sys.exit()

SKIP = {'c_drown_e.webp', 'c_fknight_e.webp', 'c_farch_e.webp', 'title0.webp', 'c_smith_e.webp', 'c_trader_e.webp', 'c_skel_e.webp', 'c_ghoul_e.webp', 'c_knight_e.webp', 'title2.webp', 'k_ember.webp'}
for f in os.listdir(f'{SRC}/a'):
    if f not in SKIP:
        shutil.copyfile(f'{SRC}/a/{f}', f"{OUT}/{f.replace('_', '-')}")
shutil.copyfile(f'{SRC}/a/k_ember.webp', f'{OUT}/k-cinder.webp')
for f in os.listdir(f'{SRC}/s'):
    shutil.copyfile(f'{SRC}/s/{f}', f'{OUT}/{f}')


def fit(im, w, h, x=.5, y=.5):
    """w×h 비율로 잘라 맞춤. x, y: 남는 쪽에서 볼 자리"""
    k = max(w / im.width, h / im.height)
    im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
    a, b = round((im.width - w) * x), round((im.height - h) * y)
    return im.crop((a, b, a + w, b + h))


pic = lambda p: Image.open(p).convert('RGB')
fit(pic(f'{PIC}/title2.png'), 720, 1500).save(f'{OUT}/title.webp', quality=80, method=6)
fit(pic(f'{PIC}/card1.png'), 1600, 914).save(f'{OUT}/title-w.webp', quality=78, method=6)
fit(pic(f'{PIC}/card1.png'), 1120, 546, y=.4).save(f'{OUT}/card.webp', quality=82, method=6)
i = pic(f'{PIC}/icon0.png')
i.crop((38, 38, 474, 474)).resize((240, 240), Image.LANCZOS).save(f'{OUT}/icon.webp', quality=86, method=6)
for n, k, y in (('crypt', 'a_play', .42), ('water', 'f_water', .5), ('ice', 'f_ice', .5), ('forge', 'f_fire', .5), ('abyss', 'r_abyss_a2', .5)):
    fit(pic(f'{MOCK}/{k}.png'), 360, 360, y=y).save(f'{OUT}/r-{n}.webp', quality=80, method=6)
fit(pic(f'{PIC}/dawn2.png'), 1008, 567, y=.5).save(f'{OUT}/dawn.webp', quality=80, method=6)
im = fit(pic(f'{PIC}/card1.png'), 1200, 630, y=.4)
F = ImageFont.truetype(BOLD, 150)
g = Image.new('L', im.size, 0)
ImageDraw.Draw(g).text((1130, 560), '검은 종', font=F, fill=255, anchor='rs')
im.paste((6, 5, 8), mask=g.filter(ImageFilter.GaussianBlur(16)).point(lambda v: min(255, v * 2)))
ImageDraw.Draw(im).text((1130, 560), '검은 종', font=F, fill='#f3dcae', anchor='rs')
im.save(f'{OUT}/share.jpg', quality=86)
ofl = open(f'{S}/hole/OFL.txt', encoding='utf-8').read()
open(f'{OUT}/OFL.txt', 'w', encoding='utf-8', newline='\n').write('Copyright 2017-2023 Adobe (http://www.adobe.com/), Noto Serif KR\n' + ofl[ofl.index('\n'):])
L = sorted(((os.path.getsize(f'{OUT}/{f}'), f) for f in os.listdir(OUT)), reverse=True)
print(len(L), '개', sum(a for a, _ in L) // 1024, 'KB', [(f, a // 1024) for a, f in L[:14]])
