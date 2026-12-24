"""고른 그림을 배경 지워 app/static/skyisle/에 넣고, 그림 목록(PICS)과 길·자리(ROADS)를 skyisle-roads.js로 씀. output/art_tool에서
venv/Scripts/python.exe ../../mockups/games-graphics-tool/skyisle/pack.py [roads: 길만 다시 | 이름 앞글자…: 그 그림만 다시]"""
import hashlib, json, os, sys
from concurrent.futures import ProcessPoolExecutor
H = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [H, os.getcwd()]
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from scipy import ndimage as nd
from roads import EYES, GATES, GOAL, GOALS, ICE, MAPS, PADS, RODS, START, smooth
OUT = os.path.join(H, '..', '..', '..', 'app', 'static', 'skyisle'); JS = os.path.join(H, '..', '..', '..', 'app', 'static', 'skyisle-roads.js'); os.makedirs(OUT, exist_ok=True)
S, N = 'out/sky/', 'out/defense/n_w_'
# 게임의 이름: (그림, 배경색 m 자홍 · g 초록, 키)
CUTS = dict(sun1=(N+'sun1_2', 'm', 300), sun2=(N+'sun2_2', 'm', 320), sun3=(N+'sun3_2', 'm', 400), sun4=(S+'sun4_2', 'm', 400),
 rain1=(N+'rain_2', 'm', 320), rain2=(S+'rain2_2', 'm', 340), rain3=(S+'rain3_2', 'm', 400), rain4=(S+'rain4_1', 'm', 400),
 bolt1=(N+'bolt_2', 'm', 320), bolt2=(S+'bolt2_6', 'm', 340), bolt3=(S+'bolt3_2', 'm', 400), bolt4=(S+'bolt4_5', 'm', 400),
 snow1=(N+'snow_2', 'm', 300), snow2=(S+'snow2_6', 'm', 340), snow3=(S+'snow3_2', 'm', 400), snow4=(S+'snow4_3', 'm', 400),
 wind1=(N+'wind_2', 'm', 320), wind2=(S+'wind2_6', 'm', 340), wind3=(S+'wind3_2', 'm', 400), wind4=(S+'wind4_2', 'm', 400),
 cloud=(N+'e1_1', 'g', 240), fog=(N+'e2_1', 'g', 260), hail=(N+'e3_2', 'g', 260), whale=(N+'boss_1', 'g', 460), spark=(S+'spark_1', 'g', 220), frog=(S+'frog_1', 'g', 240), parasol=(S+'parasol_3', 'm', 280), stack=(S+'stack_1', 'm', 320), turtle=(S+'turtle_1', 'm', 460),
 quill1=(S+'quill1_2', 'm', 300), quill2=(S+'quill2_5', 'm', 340), quill3=(S+'quill3_5', 'm', 400), quill4=(S+'quill4_6', 'm', 400),
 duck1=(S+'duck1_2', 'm', 300), duck2=(S+'duck2_5', 'm', 340), duck3=(S+'duck3_1', 'm', 400), duck4=(S+'duck4_3', 'm', 400),
 fly1=(S+'fly1_2', 'm', 300), fly2=(S+'fly2_1', 'm', 340), fly3=(S+'fly3_2', 'm', 400), fly4=(S+'fly4_1', 'm', 400),
 hare1=(S+'hare1_2', 'm', 300), hare2=(S+'hare2_5', 'm', 340), hare3=(S+'hare3_2', 'm', 400), hare4=(S+'hare4_2', 'm', 400),
 glide1=(S+'glide1_1', 'm', 300), glide2=(S+'glide2_5', 'm', 340), glide3=(S+'glide3_4', 'm', 400), glide4=(S+'glide4_6', 'm', 400),
 beetle=(S+'beetle_1', 'g', 240), bat=(S+'bat_2', 'm', 220), boar=(S+'boar_2', 'g', 460), ball=(S+'ball_2', 'm', 240), jelly=(S+'jelly_3', 'm', 260), mammoth=(S+'mammoth_5', 'm', 460),
 mimic=(S+'mimic_4', 'g', 240), twist=(S+'twist_1', 'm', 260), king=(S+'king_1', 'g', 480), king2=(S+'king2_4', 'g', 420),
 uru=(S+'uru_2', 'g', 360), uru2=(S+'uru2_1', 'g', 380), sobok=(S+'sobok_2', 'm', 360), sobok2=(S+'sobok2_2', 'm', 380), rod=(S+'rod_1', 'g', 160), snowman=(S+'snowman_3', 'm', 260),
 kid=(N+'kid_1', 'g', 360), kid2=(S+'kid2_3', 'g', 420), vine=(S+'vine_2', 'm', 220), drop=(S+'drop_1', 'm', 128), shard=(S+'shard_1', 'g', 160), star=(S+'star_1', 'g', 128),
 **{f'k-{k}': (f'{S}k_{k}_{i}', 'g' if k == 'sun' else 'm', 128) for k, i in dict(sun=2, rain=2, bolt=1, snow=2, wind=2).items()},
 **{f'h-{k}': (f'{S}h_{k}_{i}', 'g' if k in ('jar', 'kite') else 'm', 240) for k, i in dict(spring=1, jar=1, kite=1, bell=2, nest=1).items()})
FLAT = {'m-m1': (S+'m1_1', (768, 1664), 84), 'm-m2': (S+'m2_3', (768, 1664), 84), 'm-m3': (S+'m3_2', (768, 1664), 84), 'm-m4': (S+'m4_7', (768, 1664), 84), 'm-m5': (S+'m5_1', (768, 1664), 82), 'm-m6': (S+'m6_4', (768, 1664), 82), 'm-m7': (S+'m7_4', (768, 1664), 82), 'm-m8': (S+'m8_2', (768, 1664), 82), 'm-m9': (S+'m9_4', (768, 1664), 82), 'm-m10': (S+'m10_6', (768, 1664), 82), 'home-p': (S+'home_2', (832, 1472), 82), 'home-l': (S+'wide_4', (1472, 832), 82)}
def tidy(im, bg):
    """cut.py가 배경을 지운 뒤 남은 찌꺼기와 가장자리에 물든 색 지우기"""
    a = np.asarray(im).astype(np.float32).copy(); r, g, b, al = (a[..., i] for i in range(4)); h = a.shape[0]
    x = (np.minimum(r, b) - g) if bg == 'm' else (g - np.maximum(r, b))
    out = al < 40; low = np.arange(h)[:, None] > h * .6; tint = (x > 40) & (al > 10) & (low | (x > 90)); lb, n = nd.label(tint | out)
    e = np.unique(lb[nd.binary_dilation(out, iterations=2) & (lb > 0)]); kill = np.isin(lb, e[e > 0]) & tint; a[..., 3] = np.where(nd.binary_dilation(kill) & (x > 12), 0, al)
    m = nd.binary_dilation(a[..., 3] < 40, iterations=3) & (x > 8)
    if bg == 'm': a[..., 0] = np.where(m, r - x * .8, r); a[..., 2] = np.where(m, b - x * .8, b)
    else: a[..., 1] = np.where(m, np.maximum(r, b) + 4, g)
    s = a[..., 3] > 60; lb, n = nd.label(s); z = nd.sum(s, lb, np.arange(n + 1)); z[0] = 0; a[..., 3] *= nd.binary_dilation(np.isin(lb, np.where(z > z.max() * .002)[0]))
    im = Image.fromarray(a.clip(0, 255).astype(np.uint8), 'RGBA'); return im.crop(im.getchannel('A').point(lambda v: 255 if v > 24 else 0).getbbox())
def one(a):
    from cut import cut, trim
    k, (src, bg, h) = a; im = tidy(trim(cut(Image.open(src + '.png')), 2), bg); im = im.resize((round(im.width * h / im.height), h), Image.LANCZOS); im.save(f'{OUT}/{k}.webp', quality=88, method=6); return k
def sprite(k, h, flip=False):
    im = Image.open(f'{OUT}/{k}.webp').convert('RGBA'); im = im.resize((round(im.width * h / im.height), h), Image.LANCZOS); return im.transpose(0) if flip else im
def stamp(g, k, x, y, h, flip=False):      # x 가운데, y 발밑
    i = sprite(k, h, flip); s = Image.new('RGBA', g.size); d = ImageDraw.Draw(s); d.ellipse((x - i.width * .36, y - h * .07, x + i.width * .36, y + h * .05), fill=(20, 50, 90, 90)); g.alpha_composite(s.filter(ImageFilter.GaussianBlur(5))); s = Image.new('RGBA', g.size); s.paste(i, (round(x - i.width / 2), y - h)); g.alpha_composite(s)
def cover(im, w, h, ax=.5, ay=.5): z = max(w / im.width, h / im.height); im = im.resize((round(im.width * z), round(im.height * z)), Image.LANCZOS); x, y = round((im.width - w) * ax), round((im.height - h) * ay); return im.crop((x, y, x + w, y + h))
def logo():
    F = lambda s: ImageFont.truetype('font_jua/Jua-Regular.ttf', s); im = Image.new('RGBA', (1200, 560)); W = [('구름섬', 250, 160, ('#ffffff', '#d3efff')), ('날씨지기', 270, 400, ('#fff6b8', '#ffb52e'))]
    for w, c in ((34, '#24446f'), (18, '#ffffff'), (0, None)):
        for t, s, y, (a, b) in W:
            if c: ImageDraw.Draw(im).text((600, y), t, font=F(s), fill=c, stroke_width=w, stroke_fill=c, anchor='mm')
            else:
                m = Image.new('L', im.size); ImageDraw.Draw(m).text((600, y), t, font=F(s), fill=255, anchor='mm'); ln = Image.new('RGBA', im.size); ImageDraw.Draw(ln).text((600, y), t, font=F(s), fill='#24446f', stroke_width=7, stroke_fill='#24446f', anchor='mm'); im.alpha_composite(ln)
                g = Image.linear_gradient('L').resize((1200, s)); q = Image.new('L', im.size); q.paste(g, (0, y - s // 2)); im.paste(Image.composite(Image.new('RGBA', im.size, b), Image.new('RGBA', im.size, a), q), (0, 0), m)
    im = im.crop(im.getbbox()); im.thumbnail((760, 400), Image.LANCZOS); im.save(f'{OUT}/logo.webp', quality=92, method=6)
def cards():
    B = Image.open(S + 'wide_4.png').convert('RGBA')
    def scene(w, h):
        g = cover(B, w, h, .3, .55); u = h / 546
        for k, x, y, s, f in (('whale', .82, .52, 290, 0), ('cloud', .66, .73, 88, 0), ('spark', .75, .82, 70, 0), ('hail', .87, .86, 100, 0), ('sun3', .13, .74, 270, 0), ('snow1', .30, .66, 150, 0), ('kid', .42, .93, 330, 1), ('rain1', .27, .97, 170, 0), ('bolt1', .07, .97, 165, 0), ('wind1', .555, .97, 165, 0)): stamp(g, k, round(w * x), round(h * y), round(s * u), bool(f))
        return g
    scene(1120, 546).convert('RGB').save(f'{OUT}/card.webp', quality=84, method=6)
    g = scene(1200, 630); L = Image.open(f'{OUT}/logo.webp'); L = L.resize((420, round(L.height * 420 / L.width)), Image.LANCZOS); g.alpha_composite(L, (390, 14)); g.convert('RGB').save(f'{OUT}/share.jpg', quality=86)
    g = cover(B, 360, 360, .1, .6); stamp(g, 'sun3', 180, 348, 330); m = Image.new('L', (720, 720)); ImageDraw.Draw(m).rounded_rectangle((0, 0, 719, 719), 96, fill=255); g.putalpha(m.resize((360, 360), Image.LANCZOS)); g.resize((240, 240), Image.LANCZOS).save(f'{OUT}/icon.webp', quality=88)
def end():      # 마지막 판을 이긴 뒤의 장면: 마음이 풀린 대왕과 모두
    g = Image.open(S + 'end_3.png').convert('RGBA').crop((0, 60, 1024, 960)).resize((960, 844), Image.LANCZOS)
    for k, x, y, h, f in (('king2', 480, 640, 360, 0), ('snow3', 130, 610, 190, 0), ('bolt3', 806, 620, 190, 1), ('glide4', 690, 640, 130, 0), ('hare3', 268, 650, 150, 0), ('sun3', 160, 756, 210, 0), ('rain3', 852, 764, 190, 1), ('uru', 330, 760, 180, 0), ('kid', 480, 790, 200, 1), ('sobok', 622, 762, 180, 0), ('quill4', 734, 800, 140, 0), ('wind2', 250, 812, 126, 0), ('duck2', 386, 826, 104, 0), ('fly2', 582, 822, 104, 0)): stamp(g, k, x, y, h, bool(f))
    g.convert('RGB').save(f'{OUT}/end.webp', quality=84, method=6)
def thumbs():      # 끝없는 하늘의 칸에 보이는 작은 지도
    for k in MAPS: Image.open(f'{OUT}/m-{k}.webp').convert('RGB').resize((276, 598), Image.LANCZOS).crop((0, 70, 276, 505)).save(f'{OUT}/t-{k}.webp', quality=80, method=6)
def write():
    J = {}
    for k, m in MAPS.items():
        ways = []
        for w in m['ways']:
            P = []
            for r in w: Q = smooth(m['roads'][r], 4); P += Q[1:] if P and P[-1] == Q[0] else Q
            y0 = START.get(k, 0) * 2
            while len(P) > 2 and P[1][1] < y0: P.pop(0)      # 나무 뒤에 가린 곳은 빼고, 보이는 데서 시작
            ways.append([round(v / 2, 1) for p in P for v in p])
        L = PADS[k]; mark = [i for i, _ in sorted(((i, p[2]) for i, p in enumerate(L) if len(p) > 2), key=lambda q: q[1])]
        J[k] = dict(ways=ways, pads=[list(p[:2]) for p in L], vines=[] if k in RODS else mark, rods=mark if k in RODS else [], ice=[list(c) for c in ICE.get(k, [])], gates=[list(c) for c in GATES.get(k, [])], eyes=[list(c) for c in EYES.get(k, [])], goal=[v / 2 for v in GOALS.get(k, GOAL)])
    P = {f.rsplit('.', 1)[0]: [hashlib.md5(open(f'{OUT}/{f}', 'rb').read()).hexdigest()[:8]] + ([] if f.endswith('.webp') else [f.rsplit('.', 1)[1]]) for f in sorted(os.listdir(OUT)) if f.endswith('.webp')}
    dump = lambda o: json.dumps(o, separators=(', ', ': '))
    with open(JS, 'w', encoding='utf-8', newline='\n') as f:
        f.write("// 구름섬 날씨지기: 길·자리와 그림 목록. mockups/games-graphics-tool/skyisle/pack.py가 씀 (손으로 고치지 않음)\n// ways: 길마다 점 [x, y, x, y, …] (지도 그림의 두 점이 한 칸), pads: 친구가 설 자리, vines: 덩굴이 덮는 차례, rods: 번개 바위가 서는 차례, ice: 길이 미끄러운 동그라미 [x, y, 반지름], gates: 회오리로 건너뛰는 곳 [x, y, X, Y], eyes: 폭풍의 눈이 옮겨 다니는 자리, PICS: 그림의 판 번호\n'use strict';\n\nconst ROADS = {\n" + ''.join(f"    {k}: {{ goal: {dump(o['goal'])}, vines: {dump(o['vines'])},{''.join(f' {n}: {dump(o[n])},' for n in ('rods', 'ice', 'gates', 'eyes') if o[n])} pads: {dump(o['pads'])},\n        ways: {dump(o['ways'])} }},\n" for k, o in J.items()) + '};\nconst PICS = ' + dump(P) + ';\n')
    import re      # 화면 글에 바로 적힌 그림의 판 번호도 함께 바꿈
    for f in ('skyisle.html', 'games.html', 'dashboard.js'):
        p = os.path.join(H, '..', '..', '..', 'app', 'static', f); s = open(p, encoding='utf-8', newline='').read(); t = re.sub(r'/skyisle/([a-z0-9-]+)\.webp\?v=\w+', lambda m: f'/skyisle/{m[1]}.webp?v={P[m[1]][0]}', s)
        if s != t: open(p, 'w', encoding='utf-8', newline='').write(t)
if __name__ == '__main__':
    if 'roads' not in sys.argv:
        some = tuple(sys.argv[1:]) or ('',)      # 그대로인 그림까지 다시 쓰지 않게
        with ProcessPoolExecutor(8) as ex: print(len(list(ex.map(one, [q for q in CUTS.items() if q[0].startswith(some)]))), '장')
        for k, (src, size, q) in FLAT.items():
            if k.startswith(some) and os.path.exists(src + '.png'): Image.open(src + '.png').convert('RGB').resize(size, Image.LANCZOS).save(f'{OUT}/{k}.webp', quality=q, method=6)
        if some == ('',): logo(); cards()
        if some == ('',) or 'end' in some: end()
        if some == ('',) or 't-' in some: thumbs()
        L = list(CUTS); W = Image.new('RGB', (12 * 150, (len(L) + 11) // 12 * 150), '#7d8896')
        for i, k in enumerate(L): im = Image.open(f'{OUT}/{k}.webp').convert('RGBA'); im.thumbnail((142, 142)); W.paste(im, (i % 12 * 150 + 4, i // 12 * 150 + 4), im)
        W.save('see_skypack.jpg', quality=90)
    write(); print(sum(os.path.getsize(f'{OUT}/{f}') for f in os.listdir(OUT)) // 1024, 'KB')
