"""사건과 유물 그림 묶기: 배경을 지운 그림(output/art_tool/out/upcut/relic, 로컬 AI가 그림. 주문서는 같은 도구의 relic1.py·relic2.py)
→ app/static/seogo/sheet3.webp 한 장과 자리표 app/static/seogo-art3.js
돌리기: output/art_tool/venv/Scripts/python.exe mockups/games-graphics-tool/unlock/pack_event.py"""
import hashlib, os
from PIL import Image
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
RAW, APP = os.path.join(ROOT, 'output', 'art_tool', 'out', 'upcut', 'relic'), os.path.join(ROOT, 'app', 'static')
# 이름: (원본, 게임 안의 높이, 1칸을 몇 점으로, 발밑 그림자, 맞았을 때 하얘지는 만큼)
PICS = {
    'pillar': ('pillar', 66, 3.6, 1, 0), 'lost': ('lost', 58, 3.6, 0, 0), 'goldworm': ('goldworm', 62, 3.6, 1, .86), 'baby': ('baby', 48, 3.6, 0, 0), 'lantern': ('stone', 104, 3.6, 1, 0),
    'cursed': ('cursed', 70, 3.6, 0, 0), 'merchant': ('merchant', 96, 4.2, 1, 0), 'flame': ('flame', 36, 4, 0, 0), 'star': ('star', 30, 4, 0, 0),
    'rHeart': ('r_heart', 50, 3.4, 0, 0), 'rMoon': ('r_moon', 50, 3.4, 0, 0), 'rFox': ('r_fox_5', 52, 3.4, 0, 0), 'rStar': ('r_star', 54, 3.4, 0, 0),
    'rMirror': ('r_mirror_7', 42, 3.4, 0, 0), 'rThorn': ('r_thorn', 54, 3.4, 0, 0), 'rSand': ('r_sand', 54, 3.4, 0, 0), 'rLedger': ('r_ledger', 50, 3.4, 0, 0),
}
art, ims = {}, []
for k, (raw, h, dense, foot, hot) in PICS.items():
    im = Image.open(os.path.join(RAW, raw + '.png')).convert('RGBA')
    im = im.crop(im.getbbox())
    w = round(im.width * h / im.height, 1)
    e = art[k] = dict(w=w, h=float(h), at=None, more=2)
    if foot:
        e['foot'], e['wide'] = round(h / 2 - w * .05, 1), round(w * .9, 1)
    if hot:
        e['hot'] = hot
    ims.append((k, im.resize((round(w * dense), round(h * dense)), Image.LANCZOS)))
W, x, y, row, spots = 1024, 0, 0, 0, []
for k, im in sorted(ims, key=lambda s: -s[1].height):
    if x + im.width > W:
        x, y, row = 0, y + row + 3, 0
    spots.append((k, im, x, y))
    art[k]['at'] = [[x, y, im.width, im.height]]
    x, row = x + im.width + 3, max(row, im.height)
big = Image.new('RGBA', (W, y + row))
for k, im, x, y in spots:
    big.paste(im, (x, y))
to = os.path.join(APP, 'seogo', 'sheet3.webp')
big.save(to, quality=88, method=6, alpha_quality=94)
ver = hashlib.md5(open(to, 'rb').read()).hexdigest()[:8]
rows = '\n'.join('    ' + k + ': {' + ', '.join(f'{n}: {v}' for n, v in e.items()) + '},' for k, e in art.items())
open(os.path.join(APP, 'seogo-art3.js'), 'w', encoding='utf-8', newline='\n').write(f"""// 서고의 밤: 판 안의 사건과 유물의 그림 자리표. 그림은 seogo/sheet3.webp 한 장에 모여 있음 (칸의 뜻은 seogo-art.js와 같음)
// 그림을 바꾸면 묶는 도구(mockups/games-graphics-tool/unlock/pack_event.py)가 이 파일을 새로 씀
'use strict';

const ART3_V = '{ver}';     // 그림이 바뀌면 달라지는 판 번호
/* more: 2 셋째 묶음에 있음. star 별 항아리에서 튀는 별, flame 여우불이 남긴 불길, r로 시작하는 것은 유물 */
Object.assign(ART, {{
{rows}
}});
""")
print(big.size, os.path.getsize(to) // 1024, 'KB', ver)
