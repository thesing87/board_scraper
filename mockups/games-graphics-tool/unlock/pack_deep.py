"""깊은 밤 그림 묶기: 보스의 둘째 모습, 밤참 가방, 갈아입을 옷, 새 공격. 배경을 지운 그림(output/art_tool/out/upcut/deep·coat, 로컬 AI가 그림. 주문서는 같은 도구의 deep1~3.py·coat3.py·coat4.py)
→ app/static/seogo/sheet4.webp 한 장과 자리표 app/static/seogo-art4.js
돌리기: output/art_tool/venv/Scripts/python.exe mockups/games-graphics-tool/unlock/pack_deep.py"""
import hashlib, os
from PIL import Image
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
RAW, APP = os.path.join(ROOT, 'output', 'art_tool', 'out', 'upcut'), os.path.join(ROOT, 'app', 'static')
# 이름: (원본, 게임 안의 높이, 1칸을 몇 점으로, 발밑 그림자, 맞았을 때 하얘지는 만큼)
PICS = {
    'queen2': ('deep/queen', 178, 2.3, 1, .5), 'candle2': ('deep/candle', 214, 2.3, 1, .5), 'boss2': ('deep/boss', 208, 2.3, 1, .5),
    'snowman2': ('deep/snowman', 216, 2.3, 1, .5), 'presser2': ('deep/presser', 210, 2.3, 1, .5), 'fox2': ('deep/fox', 204, 2.3, 1, .5),
    'arm': ('deep/arm_2', 96, 2.6, 0, 0), 'iceUp': ('deep/ice_2', 62, 3, 0, 0),
    'kRice': ('deep/bag_rice', 48, 3.6, 0, 0), 'kLuck': ('deep/bag_luck', 48, 3.6, 0, 0), 'kBook': ('deep/bag_book', 50, 3.6, 0, 0), 'kRelic': ('deep/bag_relic', 46, 3.6, 0, 0),
    'deepMoon': ('deep/deep', 50, 3.6, 0, 0), 'endless': ('deep/endless', 50, 3.6, 0, 0),
}
# 옷: (원래 캐릭터의 그림, 그 그림의 높이, 발 자리, 그림자 너비). 원본은 원래 그림을 높이 640으로 키운 판(768)에서 가운데를 맞춰 자른 것
COATS = {
    'cHan': ('han', 80, 37.8, 43.2), 'cSnow': ('snow', 80, 37.8, 43.2), 'cStar': ('star', 80, 37.8, 43.2), 'cRain': ('rain', 74, 34.3, 38.9),
    'cGat': ('gat', 74, 34.2, 40.3), 'cSuit': ('suit', 74, 34, 43.2), 'cTiger': ('tiger', 74, 33.9, 44.2), 'cRainbow': ('rainbow', 90, 42.1, 42),
}
art, ims = {}, []
for k, (raw, h, dense, foot, hot) in PICS.items():
    im = Image.open(os.path.join(RAW, raw + '.png')).convert('RGBA')
    im = im.crop(im.getbbox())
    w = round(im.width * h / im.height, 1)
    e = art[k] = dict(w=w, h=float(h), at=[None], more=3)
    if foot:
        e['foot'], e['wide'] = round(h / 2 - w * .05, 1), round(w * .8, 1)
    if hot:
        e['hot'] = hot
    ims.append((k, 0, im.resize((round(w * dense), round(h * dense)), Image.LANCZOS)))
for k, (raw, tall, foot, wide) in COATS.items():
    for f in range(3):
        im = Image.open(os.path.join(RAW, 'coat', f'{raw}_{f}.png')).convert('RGBA')
        w, h = (round(n * tall / 640, 1) for n in im.size)
        art.setdefault(k, dict(w=w, h=h, at=[None] * 3, more=3, foot=foot, wide=wide, hot=.86))
        ims.append((k, f, im.resize((round(w * 3.2), round(h * 3.2)), Image.LANCZOS)))
W, x, y, row, spots = 2048, 0, 0, 0, []
for k, f, im in sorted(ims, key=lambda s: -s[2].height):
    if x + im.width > W:
        x, y, row = 0, y + row + 3, 0
    spots.append((im, x, y))
    art[k]['at'][f] = [x, y, im.width, im.height]
    x, row = x + im.width + 3, max(row, im.height)
big = Image.new('RGBA', (W, y + row))
for im, x, y in spots:
    big.paste(im, (x, y))
to = os.path.join(APP, 'seogo', 'sheet4.webp')
big.save(to, quality=86, method=6, alpha_quality=92)
ver = hashlib.md5(open(to, 'rb').read()).hexdigest()[:8]
rows = '\n'.join('    ' + k + ': {' + ', '.join(f'{n}: {v}' for n, v in e.items()) + '},' for k, e in art.items())
open(os.path.join(APP, 'seogo-art4.js'), 'w', encoding='utf-8', newline='\n').write(f"""// 서고의 밤: 깊은 밤의 그림 자리표. 그림은 seogo/sheet4.webp 한 장에 모여 있음 (칸의 뜻은 seogo-art.js와 같음)
// 그림을 바꾸면 묶는 도구(mockups/games-graphics-tool/unlock/pack_deep.py)가 이 파일을 새로 씀
'use strict';

const ART4_V = '{ver}';     // 그림이 바뀌면 달라지는 판 번호
/* more: 3 넷째 묶음에 있음. 2로 끝나는 것은 보스의 둘째 모습, k로 시작하는 것은 밤참 가방, c로 시작하는 것은 갈아입은 옷 (장면 셋은 원래 캐릭터와 같음) */
Object.assign(ART, {{
{rows}
}});
""")
print(big.size, os.path.getsize(to) // 1024, 'KB', ver)
