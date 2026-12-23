"""cut/의 그림을 게임 크기로 줄여 한 장(sheet.webp)과 따로 쓰는 그림으로 묶음 -> next/kkachi/, next/kkachi-atlas.js"""
import hashlib, os, shutil
from PIL import Image
R = [15, 20, 26, 32, 38, 45.5, 53.5, 62, 72, 83, 96]; os.makedirs('next/kkachi', exist_ok=True)
load = lambda k: Image.open(f'cut/{k}.png').convert('RGBA')
def small(im, w, h=None): h = h or round(im.height * w / im.width); return im.convert('RGBa').resize((w, h), Image.LANCZOS).convert('RGBA')
items = {}
for i, r in enumerate(R): w = round(max(210 * r / 100 * 2.6, 150)); items[f'f{i}'] = small(load(f'f{i}'), w, round(w * 255 / 210))
birds = [load(f'bird-{i}') for i in range(15)]; bw = 344
for i, b in enumerate(birds): items[f'b{i}'] = small(b, bw)
items['jar'] = small(load('jar-front'), 896, 1152); items['back'] = small(load('jar-back'), 896, 1152).crop((0, 0, 896, 80)); items['lid'] = small(load('lid'), 520)
for k in ('petal', 'blossom', 'petal2', 'maple', 'maple2', 'ginkgo', 'flake', 'fly'): items[k] = small(load(k), 72 if k != 'fly' else 110)
# 높은 것부터 줄에 채움
W = 2048; pos = {}; x = y = row = 0
for k in sorted(items, key=lambda k: -items[k].height):
    im = items[k]
    if x + im.width > W: x, y, row = 0, y + row + 3, 0
    pos[k] = (x, y); x += im.width + 3; row = max(row, im.height)
S = Image.new('RGBA', (W, y + row))
for k, p in pos.items(): S.paste(items[k], p)
S.save('next/kkachi/sheet.webp', quality=86, alpha_quality=92, method=6)
for k, w in (('logo1', 750), ('logo2', 485), ('shelf', 675), ('button', 320)): small(load(k), w).save(f'next/kkachi/{k}.webp', quality=88, method=6)
for k in ('paper', 'paper-night'): load(k).convert('RGB').save(f'next/kkachi/{k}.webp', quality=72, method=6)
for s in ('spring', 'summer', 'autumn', 'winter'):
    for w in ('', '-w'):
        for n in ('', '-night'): shutil.copyfile(f'cut/{s}{w}{n}.webp', f'next/kkachi/{s}{w}{n}.webp')
v = hashlib.md5(b''.join(open('next/kkachi/' + f, 'rb').read() for f in sorted(os.listdir('next/kkachi')))).hexdigest()[:8]
at = lambda k: '[' + ', '.join(map(str, (*pos[k], *items[k].size))) + ']'; many = lambda ks: '[' + ', '.join(map(at, ks)) + ']'
open('next/kkachi-atlas.js', 'w', encoding='utf-8', newline='\n').write(f"""// 까치네 과일청: 그림 자리표. 묶는 도구(mockups/games-graphics-tool/kkachi/pack.py)가 새로 씀
'use strict';

const ART_V = '{v}';     // 그림이 바뀌면 달라지는 판 번호 (오래 보관한 옛 그림을 쓰지 않게)
/* kkachi/sheet.webp 안의 자리 [x, y, 너비, 높이] */
const SKINS = {many([f'f{i}' for i in range(11)])};     // 과일. 반지름 100일 때 (-105, -150)에서 (105, 105)까지
const BIRDS = {many([f'b{i}' for i in range(15)])};     // 까치. 날개(위·가운데·아래)마다 표정 다섯(보통·깜빡·기쁨·노래·놀람)
const BIRD_FOOT = {round((462 + 20) / 724, 3)}, BIRD_TALL = {round(birds[0].height / birds[0].width, 3)}, BIRD_DROP = {round((628 - 26) / 724, 3)};     // 너비에 견준 발의 가로 자리, 높이, 발끝까지의 높이
const JAR = {at('jar')}, JAR_BACK = {at('back')}, LID = {at('lid')};     // 유리병의 빛 (-24, -30)에서 (424, 546)까지, 그 테두리의 뒤쪽 (높이 40), 천 뚜껑
const BITS = {{ spring: {many(['petal', 'petal2', 'petal', 'blossom'])}, autumn: {many(['maple', 'maple2', 'maple', 'ginkgo'])}, winter: {at('flake')}, summer: {at('fly')} }};     // 바람에 떠다니는 것
""")
print(S.size, v, {f: os.path.getsize('next/kkachi/' + f) // 1024 for f in os.listdir('next/kkachi')})
