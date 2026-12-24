"""의자·서랍장·변기·화장대. blender -b --factory-startup --python-exit-code 3 -P hard.py -- <이름> <나올 자리>"""
import math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from mathutils import Vector
import kit as K
from kit import rlat, sweep, lathe, loft, egg, rsquare, rot


def chair():
    w = K.wood(rough=0.42); c = K.cloth(c='#a9a9a9')
    for s in (-1, 1):
        # 앞다리: 위는 도톰하고 아래로 가늘어지며 살짝 벌어짐
        sweep(f'앞다리{s}', [(s * .205, -.222, 0, .0105, .0105), (s * .197, -.212, .22, .0155, .0155), (s * .19, -.203, .40, .019, .019), (s * .189, -.201, .445, .017, .017)], 8, 12, w)
        # 뒷다리: 바닥에서 등받이까지 한 줄로 휘어 올라감
        sweep(f'뒷다리{s}', [(s * .185, .243, 0, .0105, .012), (s * .178, .205, .22, .0145, .018), (s * .172, .185, .42, .017, .021), (s * .168, .188, .56, .0155, .019), (s * .163, .212, .72, .013, .015), (s * .16, .228, .80, .010, .011)], 14, 12, w)
        # 옆 가로대
        sweep(f'옆대{s}', [(s * .188, -.195, .413, .010, .026), (s * .182, 0, .409, .010, .021), (s * .174, .18, .413, .010, .026)], 6, 10, w, flat=(1, 0, 0), grain='y', power=3.2, cap=.1)
        sweep(f'아래대{s}', [(s * .194, -.207, .245, .008, .008), (s * .186, 0, .245, .0105, .0105), (s * .177, .2, .245, .008, .008)], 6, 10, w, grain='y')
    for y, x in ((-.202, .182), (.183, .165)):
        sweep(f'앞뒤대{y}', [(-x, y, .413, .026, .010), (0, y, .419, .020, .010), (x, y, .413, .026, .010)], 6, 10, w, flat=(0, 0, 1), grain='x', power=3.2, cap=.1)
    # 등받이: 몸을 감싸게 휜 나무판. 가운데가 넓고 끝이 둥긂
    def back(P):
        x, y, z = P.T; u = np.abs(x) / .2165; z2 = z * np.sqrt(np.clip(1 - u ** 3.4, .02, 1)); return np.stack([x, y + .219 - .056 * (x / .2165) ** 2 + z2 * .16, z2 + .757 + .006 * (1 - u ** 2)], 1)
    rlat('등판', (.43, .017, .165), r=.0082, seg=2, cuts=(24, 1, 5), mat=w, fn=back)
    # 방석: 앞이 넓은 둥근 사다리꼴, 가운데가 봉긋
    def seat(P):
        x, y, z = P.T; k = 1 - .075 * (y / .21) - .0; e = np.clip(1 - (np.abs(x) / .225) ** 3.5, 0, 1) * np.clip(1 - (np.abs(y) / .215) ** 3.5, 0, 1); up = np.where(z > 0, .017 * e ** .6 - .010 * np.exp(-(x ** 2 + (y - .02) ** 2) / .012), 0)
        X, Y = x / .2175, y / .2125; return np.stack([x * k * np.sqrt(1 - .30 * Y ** 2 * X ** 2), y * np.sqrt(1 - .30 * X ** 2 * Y ** 2), z + up], 1)
    rlat('방석', (.435, .425, .044), (0, -.012, .458), r=.02, seg=3, cuts=(9, 9, 1), mat=c, fn=seat)
    ring = seat(np.array([(x, y, -.0115) for x, y, _ in rsquare(.4295, .4195, .03, 0, 64)])); ring = ring[np.linalg.norm(ring - np.roll(ring, 1, 0), axis=1) > 1e-4]; rows = []
    for i in range(len(ring)):
        t = Vector(ring[(i + 1) % len(ring)] - ring[i - 1]).normalized(); n = Vector((t.y, -t.x, 0)); rows.append([Vector(ring[i]) + n * .0036 * math.cos(a) + Vector((0, 0, .0036 * math.sin(a))) for a in [2 * math.pi * s / 5 for s in range(5)]])
    loft_ring = [[rows[i][s] for i in range(len(rows))] for s in range(5)] ; n = len(rows); V = [p + Vector((0, -.012, .458)) for r in loft_ring for p in r]; F = [[s * n + i, s * n + (i + 1) % n, ((s + 1) % 5) * n + (i + 1) % n, ((s + 1) % 5) * n + i] for s in range(5) for i in range(n)]
    K.HARD.append(K.mesh('봉제선', V, F, c))
    return dict(ao=.16)


def dresser():
    p = K.paint(c='#cfcfcf', rough=.4, grain=.045); w = K.wood(rough=.45); br = K.plain('brass', '#c39a5b', .28, 1.0); dark = K.plain('gap', '#3a342d', .9)
    W, D, H = .8, .45, 1.0; lg = .13; t = .022; y0, y1 = -D / 2 + .012, D / 2
    dep = y1 - y0; cy = (y0 + y1) / 2
    for s in (-1, 1): rlat(f'옆판{s}', (t, dep - .004, H - lg - .026), (s * (W / 2 - .008 - t / 2), cy, lg + (H - lg - .026) / 2), .003, 2, (1, 1, 1), p, 'z')
    rlat('윗판', (W, D, .026), (0, 0, H - .013), .008, 3, (1, 1, 1), p, 'x'); rlat('아랫판', (W - .06, dep - .01, .022), (0, cy, lg + .011), .003, 2, (1, 1, 1), p, 'x')
    rlat('뒤판', (W - .06, .01, H - lg - .05), (0, y1 - .012, lg + (H - lg) / 2), .002, 1, (1, 1, 1), p, 'x'); rlat('속', (W - .058, dep - .06, H - lg - .05), (0, cy + .012, lg + (H - lg - .026) / 2), .002, 1, (1, 1, 1), dark)
    # 서랍: 위는 낮고 아래로 갈수록 깊음. 테두리를 두른 판(셰이커 스타일)
    iw = W - .016 - 2 * t - .006; z = H - .026 - .004
    for i, h in enumerate((.165, .195, .225, .235)):
        gap = .005; fh = h - gap; cz = z - gap / 2 - fh / 2; z -= h; fy = y0 + .010; b = .034
        rlat(f'서랍판{i}', (iw - 2 * b + .012, .010, fh - 2 * b + .012), (0, fy + .004, cz), .002, 1, ([-.128, .128], 1, 1), p, 'x')
        for s in (-1, 1):
            rlat(f'세로테{i}{s}', (b, .020, fh), (s * (iw / 2 - b / 2), fy, cz), .0028, 1, (1, 1, 1), p, 'z'); rlat(f'가로테{i}{s}', (iw - 2 * b, .020, b), (0, fy, cz + s * (fh / 2 - b / 2)), .0028, 1, ([-.128, .128], 1, 1), p, 'x')
            lathe(f'손잡이{i}{s}', [(.0, .030), (.0085, .0295), (.0125, .0262), (.0135, .022), (.0115, .0175), (.0062, .0135), (.0055, .006), (.0095, .0025), (.0098, 0)][::-1], (s * iw * .27, fy - .0055 + .001, cz), 12, br, rot('X', 90))
    # 다리: 굴대에 꽂힌 듯 비스듬히 벌어진 나무다리 + 황동 발굽
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = sx * (W / 2 - .075), cy + sy * (dep / 2 - .06); sweep(f'다리{sx}{sy}', [(x + sx * .022, y + sy * .018, .018, .0125, .0125), (x + sx * .008, y + sy * .007, .08, .0175, .0175), (x, y, lg + .004, .021, .021)], 5, 14, w); sweep(f'발굽{sx}{sy}', [(x + sx * .0262, y + sy * .0213, 0, .0115, .0115), (x + sx * .0215, y + sy * .0175, .021, .0132, .0132)], 1, 14, br, cap=.12)
    rlat('받침틀', (W - .1, .03, .028), (0, y0 + .055, lg - .012), .004, 2, (1, 1, 1), w, 'x'); rlat('받침틀2', (W - .1, .03, .028), (0, y1 - .055, lg - .012), .004, 2, (1, 1, 1), w, 'x')
    return dict(ao=.12)


def wc():
    c = K.plain('도기', '#eeeeec', .09, 0, 1.0); seat = K.plain('시트', '#f1f1ef', .22, 0, 1.0); cr = K.plain('크롬', '#d9dde0', .12, 1.0); n = 56
    # 몸통: 바닥에서 부드럽게 좁아졌다가 앞으로 벌어지는 한 덩어리(옆면이 매끈한 치마형)
    prof = [(.0, .118, -.205, .325), (.006, .122, -.212, .33), (.030, .121, -.211, .33), (.045, .1165, -.206, .33), (.10, .113, -.205, .33), (.17, .117, -.216, .33), (.235, .131, -.244, .33), (.295, .153, -.285, .325), (.345, .171, -.318, .315), (.375, .1785, -.332, .30), (.392, .180, -.335, .295), (.400, .177, -.331, .291), (.403, .170, -.323, .283)]
    loft('몸통', [egg(a, f, b, z, n, 2.05, 3.6) for z, a, f, b in prof], c)
    # 시트와 뚜껑: 얇은 틈을 두고 겹침
    def slab(name, z, h, a, f, b, r, dome, m):
        R = [egg(a - r, f + r, b - r, z, n, 2.05, 3.0)] + [egg(a - r + r * math.sin(t), f + r - r * math.sin(t), b - r + r * math.sin(t), z + r - r * math.cos(t), n, 2.05, 3.0) for t in (math.radians(35), math.radians(90))] + [egg(a - r + r * math.cos(t), f + r - r * math.cos(t), b - r + r * math.cos(t), z + h - r + r * math.sin(t), n, 2.05, 3.0) for t in (0, math.radians(35), math.radians(65), math.radians(90))]
        for k in (.82, .55, .25): R.append(egg((a - r) * k, (f + r) * k + (f + b) / 2 * (1 - k), (b - r) * k + (f + b) / 2 * (1 - k), z + h + dome * (1 - k * k), n, 2.05, 3.0))
        loft(name, R, m)
    slab('시트', .4065, .017, .183, -.340, .135, .007, 0, seat); slab('뚜껑', .4265, .017, .185, -.343, .137, .008, .006, seat)
    for s in (-1, 1): sweep(f'경첩{s}', [(s * .075 - .024, .136, .4215, .0115, .0115), (s * .075 + .024, .136, .4215, .0115, .0115)], 1, 14, seat, flat=(0, 0, 1), cap=.3)
    # 물통: 위로 살짝 넓어지는 둥근 상자 + 뚜껑
    T = [(.400, .345, .150, .034), (.408, .352, .156, .036), (.47, .356, .160, .036), (.62, .364, .165, .036), (.738, .370, .168, .036)]
    loft('물통', [rsquare(a, d, r, z, n, .35 - .003 - .168 / 2 + (.168 - d) / 2) for z, a, d, r in T], c)
    L = [(.7405, .366, .164, .034), (.7405, .384, .180, .040), (.744, .390, .186, .042), (.762, .391, .187, .042), (.771, .387, .183, .041), (.7765, .378, .174, .038), (.779, .362, .158, .032)]
    loft('물통뚜껑', [rsquare(a, d, r, z, n, .35 - .187 / 2) for z, a, d, r in L], c)
    by = .35 - .187 / 2; lathe('단추테', [(.0335, 0), (.0335, .0035), (.031, .006), (.0275, .006), (.0265, .004)], (0, by, .7785), 32, cr)
    for s in (-1, 1):
        V = [(s * .0012, -.0255), *[(s * .0256 * math.sin(t), -.0256 * math.cos(t)) for t in np.linspace(.06, math.pi - .06, 12)], (s * .0012, .0255)]; R = [[(x, by + y, z) for x, y in V] for z in (.780, .7855)] + [[(x * .93 + s * .0008, by + y * .93, .7868) for x, y in V]]
        if s < 0: R = [r[::-1] for r in R]
        loft(f'단추{s}', R, cr)
    return dict(ao=.1, samples=96)


def vanity():
    p = K.paint(c='#cfcfcf', rough=.38, grain=.04); w = K.wood(rough=.45); br = K.plain('brass', '#c39a5b', .26, 1.0); gl = K.glass(); dark = K.plain('gap', '#3a342d', .9)
    W, D, top = 1.0, .45, .75; cy = .006
    rlat('윗판', (W, D, .024), (0, 0, top - .012), .009, 3, (1, 1, 1), p, 'x')
    bw, bd, bh = W - .05, D - .04, .125; bz = top - .024 - bh / 2
    for s in (-1, 1): rlat(f'옆판{s}', (.02, bd, bh), (s * (bw / 2 - .01), cy, bz), .004, 2, (1, 1, 1), p, 'y')
    rlat('뒤판', (bw - .036, .016, bh), (0, cy + bd / 2 - .009, bz), .003, 1, (1, 1, 1), p, 'x'); rlat('밑판', (bw - .036, bd - .03, .012), (0, cy, bz - bh / 2 + .008), .002, 1, (1, 1, 1), p, 'x'); rlat('속', (bw - .038, bd - .06, bh - .02), (0, cy + .006, bz), .002, 1, (1, 1, 1), dark)
    iw = (bw - .04 - .012) / 2; fy = cy - bd / 2 + .010
    for s in (-1, 1):
        x = s * (iw / 2 + .0015); rlat(f'서랍{s}', (iw + .001, .018, bh - .010), (x, fy, bz), .005, 3, ([s * .1 - x], 1, 1), p, 'x')
        lathe(f'손잡이{s}', [(.0098, 0), (.0095, .0025), (.0055, .006), (.0062, .0135), (.0115, .0175), (.0135, .022), (.0125, .0262), (.0085, .0295), (0, .030)], (s * .25, fy - .008, bz), 18, br, rot('X', 90))
        for t in (-1, 1):
            x, y = s * (bw / 2 - .032), cy + t * (bd / 2 - .034); z = bz - bh / 2
            sweep(f'다리{s}{t}', [(x + s * .030, y + t * .020, .016, .0115, .0115), (x + s * .014, y + t * .010, .30, .0165, .0165), (x, y, z + .002, .0225, .0225)], 7, 14, w); sweep(f'발굽{s}{t}', [(x + s * .0312, y + t * .0208, 0, .0108, .0108), (x + s * .0302, y + t * .0202, .020, .0122, .0122)], 1, 14, br, cap=.12)
    # 거울: 모서리가 둥근 얇은 테 + 두 기둥, 뒤로 조금 기욺
    mw, mh, r = .60, .595, .11; my, mz = .145, top + .045 + mh / 2; tilt = rot('X', -5)
    def ring(a, b, rr, y): return [Vector(tilt.to_3x3() @ Vector((x, y, z))) + Vector((0, my, mz)) for x, z, _ in rsquare(a, b, rr, 0, 64)]
    e = [(0, -.013), (.0025, -.016), (.0095, -.016), (.012, -.013), (.012, .010), (.009, .013)]   # 테 단면 [밖으로, 앞뒤]
    loft('거울테', [ring(mw + 2 * a, mh + 2 * a, r + a, y) for a, y in e][::-1], br, close=False); loft('거울뒤', [ring(mw + .018, mh + .018, r + .009, .013), ring(mw + .010, mh + .010, r + .005, .014)][::-1], p)
    loft('거울면', [ring(mw + .002, mh + .002, r, -.0070), ring(mw + .001, mh + .001, r, -.0074)], gl)
    for s in (-1, 1): sweep(f'기둥{s}', [(s * .22, my + .030, top - .004, .008, .008), (s * .22, my + .024, top + .06, .008, .008), (s * .22, my + .006, top + .20, .007, .007)], 4, 12, br)
    rlat('받침', (.52, .075, .014), (0, my + .02, top + .006), .006, 2, (1, 1, 1), p, 'x')
    return dict(ao=.14)


if __name__ == '__main__':
    name, out = sys.argv[sys.argv.index('--') + 1:][:2]; K.start(); K.bake(out, **globals()[name]())
