"""소파·침대: 방석·이불·베개는 천 시뮬레이션. blender -b --factory-startup --python-exit-code 3 -P soft.py -- <이름> <나올 자리>"""
import math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import numpy as np
from mathutils import Vector
import kit as K
from kit import rlat, sweep, rot, rsquare, soft


def turn(m, at): return lambda P: P @ np.array(m.to_3x3()).T + np.array(at)
def edge_pin(size, corner=.9, seam=.35, w=.02):
    """상자 모서리(봉제선)를 붙들어 반듯함을 지킴. 귀퉁이일수록 세게"""
    h = np.array(size) / 2
    def f(P):
        d = h - np.abs(P); s = (d[:, 2] < w * .6) & (np.minimum(d[:, 0], d[:, 1]) < w * .6); c = np.hypot(d[:, 0], d[:, 1]) < .05; return np.where(s, np.where(c, corner, seam), 0)
    return f
def pipe(name, pts, r, mat, sides=5):
    """닫힌 봉제 끈"""
    P = np.array(pts); P = P[np.linalg.norm(P - np.roll(P, 1, 0), axis=1) > 1e-4]; n = len(P); C = Vector(P.mean(0)); V, F = [], []
    for i in range(n):
        t = Vector(P[(i + 1) % n] - P[i - 1]).normalized(); x = Vector(P[i]) - C; x = (x - t * x.dot(t)).normalized(); y = t.cross(x); V += [Vector(P[i]) + (x * math.cos(a) + y * math.sin(a)) * r for a in [2 * math.pi * s / sides for s in range(sides)]]
    for i in range(n):
        for s in range(sides): F.append([i * sides + s, i * sides + (s + 1) % sides, ((i + 1) % n) * sides + (s + 1) % sides, ((i + 1) % n) * sides + s])
    o = K.mesh(name, V, F, mat); K.HARD.append(o); return o


def sofa():
    c = K.cloth(c='#a6a6a6', mottle=.2); c2 = K.cloth('cloth2', c='#b0b0b0', mottle=.2); w = K.wood(light='#8a5f3e', dark='#573621', rough=.4)
    W, D = 2.0, .88; aw = .145; yf = -D / 2
    for sx in (-1, 1):
        for y, dy in ((yf + .10, -.016), (D / 2 - .10, .016)): sweep(f'다리{sx}{y}', [(sx * .905, y + dy, 0, .0135, .0135), (sx * .895, y, .135, .0235, .0235)], 3, 14, w, cap=.25)
    rlat('밑틀', (W - 2 * aw + .02, D - .06, .15), (0, .008, .205), .018, 2, (1, 1, 1), c)
    # 팔걸이: 위가 살짝 볼록하고 앞이 둥근 판, 앞면 둘레에 봉제 끈
    def arm(P):
        x, y, z = P.T; v = np.clip((z + .24) / .48, 0, 1); return np.stack([x * (1 + .05 * np.sin(v * math.pi)), y, z + .008 * (1 - (x / (aw / 2)) ** 2) * (v > .9) - .02 * np.clip(y / .42, 0, 1) * v * 0], 1)
    for s in (-1, 1):
        rlat(f'팔{s}', (aw, D - .012, .48), (s * (W / 2 - aw / 2 - .003), 0, .125 + .24), .034, 3, (2, 4, 4), c, fn=arm)
        for y in (yf + .006 + .010,): pipe(f'팔끈{s}', [(s * (W / 2 - aw / 2 - .003) + a * 1.0, y, .365 + b) for a, b, _ in rsquare(aw - .024, .48 - .024, .024, 0, 40)], .0042, c)
    rlat('등틀', (W - 2 * aw + .02, .15, .60), (0, D / 2 - .083, .13 + .30), .04, 3, (1, 1, 1), c)
    cw = (W - 2 * aw) / 3; R = np.random.default_rng(4)
    for i in range(3):
        x = (i - 1) * cw; S = (cw - .006, .665, .165)
        def crown(P): X, Y = P[:, 0] / (S[0] / 2), P[:, 1] / (S[1] / 2); return P + np.c_[P[:, 0] * 0, P[:, 0] * 0, np.where(P[:, 2] > 0, .016 * (1 - X ** 4) * (1 - Y ** 4), 0)]
        soft(f'방석{i}', S, .0165, 4, .032, crown, press=2.6 + .3 * i, grow=.022, pin=edge_pin(S, .55, .5), frames=34, mat=c2, seam=.0042, bend=.6, stiff=16, post=turn(rot('X', 1.2), (x, yf + .012 + S[1] / 2, .282 + S[2] / 2)))
        T = (cw - .004, .385, .165)   # 눕혀서 부풀린 뒤 세움
        def plump(P): X, Y = P[:, 0] / (T[0] / 2), P[:, 1] / (T[1] / 2); return P + np.c_[P[:, 0] * 0, P[:, 0] * 0, np.sign(P[:, 2]) * .014 * (1 - X ** 4) * (1 - Y ** 4)]
        m = rot('Z', float(R.uniform(-1.2, 1.2))) @ rot('X', 90 - 13); soft(f'등{i}', T, .0165, 4, .04, plump, press=3.4, grow=.035, pin=edge_pin(T, .3, .25), frames=34, mat=c2, seam=.0042, bend=.4, stiff=12, post=turn(m, (x, .178, .432 + T[1] / 2 - .014)))
    return dict(ao=.2)


def bed():
    c = K.cloth(c='#9c9c9c', mottle=.2); dv = K.cloth('duvet', c='#b8b8b8', mottle=.12, grain=.0010); wh = K.cloth('sheet', c='#f0efec', tint=0, mottle=.03, grain=.0004); w = K.wood(light='#8a5f3e', dark='#573621', rough=.4)
    W, D, H = 1.5, 2.0, .95
    for sx in (-1, 1):
        for y in (-D / 2 + .09, D / 2 - .12): sweep(f'다리{sx}{y}', [(sx * .672, y - .008, 0, .016, .016), (sx * .662, y, .115, .026, .026)], 3, 14, w, cap=.25)
    rlat('틀', (W - .09, D - .10, .20), (0, -.045, .21), .03, 3, (1, 1, 1), c); pipe('틀끈', [(x, y - .045, .302) for x, y, _ in rsquare(W - .106, D - .116, .03, 0, 48)], .0045, c)
    # 머리판: 세로로 누빈 여섯 골
    n = 7; hw = W - .010
    def ch(P):
        x, y, z = P.T; u = ((x / hw + .5) * n) % 1; puff = .030 * np.abs(np.sin(u * math.pi)) ** .55; e = np.clip((.40 - np.abs(z)) / .035, 0, 1) ** .5; ee = np.clip((hw / 2 - np.abs(x)) / .02, 0, 1) ** .5
        return np.stack([x, np.where(y < 0, y - puff * e * ee + .014, y), z + np.where(z > .36, .010 * np.abs(np.sin(u * math.pi)) ** .55, 0)], 1)
    ax = [K.axis(hw, .02, 2, 1)]; g = [((i + f) / n - .5) * hw for i in range(n) for f in (0, .06, .18, .5, .82, .94)] ; ax = sorted(set([round(v, 5) for v in [-hw / 2, -hw / 2 + .008] + g[1:] + [hw / 2 - .008, hw / 2]]))
    _, P, F = K.lattice(ax, K.axis(.10, .024, 2, 1), K.axis(.80, .024, 2, 2)); P = K.rounded(P, (hw, .10, .80), .024); o = K.mesh('머리판', ch(P) + np.array([0, D / 2 - .052, .545]), F, c); K.HARD.append(o)
    mt = rlat('매트', (1.34, 1.875, .20), (0, -.055, .405), .05, 3, (2, 3, 1), wh); pipe('매트끈', [(x, y - .055, .492) for x, y, _ in rsquare(1.316, 1.851, .05, 0, 48)], .004, wh)
    floor = rlat('막이', (1.40, 1.90, .28), (0, -.049, .165), .03, 2, (1, 1, 1), None, hard=False)
    # 이불: 도톰한 자루를 매트 위에 떨어뜨림. 양옆만 늘어지게 (발치 귀퉁이가 뭉치지 않음)
    S = (1.74, 1.40, .046); yc = -.265
    def wave(P): return P + np.c_[P[:, 0] * 0, P[:, 0] * 0, .010 * np.sin(P[:, 0] * 7 + P[:, 1] * 3) + .008 * np.sin(P[:, 1] * 11 - P[:, 0] * 4)] + np.array([.012, yc, .56])
    def folds(P, t):   # 도톰하게 부풀리고(윗겹일수록 많이) 눕힌 자국과 늘어진 쪽의 세로 주름을 넣음
        # 접힌 자국: 비스듬히 길게 뻗은 골 (방향을 돌려 길쭉한 무늬로), 잔주름은 옅게
        def long(deg, a, b, sd): c, q = math.cos(math.radians(deg)), math.sin(math.radians(deg)); return K.ridges(np.c_[P[:, 0] * c + P[:, 1] * q, -P[:, 0] * q + P[:, 1] * c, P[:, 2]], (a, b, .6), sd)
        puff = 1 - np.clip(np.abs(P[:, 1] - yc) / (S[1] / 2), 0, 1) ** 10; d = .024 + .006 * puff + long(24, .55, 2.6, 3.1) * .020 + long(-31, .7, 3.4, 11.7) * .013 + long(12, 1.6, 9, 5.3) * .0045 - .008; d = np.maximum(d, .012) * t; dn = np.clip((.475 - P[:, 2]) / .10, 0, 1); side = np.sign(P[:, 0]); wv = .007 * (1 + np.sin(P[:, 1] * 17 + 2.5 * np.sin(P[:, 1] * 4))) * dn
        round_ = np.clip((np.abs(P[:, 0]) - .60) / .10, 0, 1) * (1 - dn); return P + np.c_[side * (wv * (.4 + .6 * t) + d * np.maximum(dn * .7, round_ * .6)), P[:, 0] * 0, d * (1 - dn)]
    lo, hi, ids, N, P = soft('이불', S, .0185, 4, .022, wave, press=1.1, grow=.03, frames=40, gravity=1.0, mat=dv, thick=2, bend=.25, stiff=9, collide=[mt, floor], mass=.35, quality=5, open_bottom=True, post=folds, cage=.03)
    # 접어 넘긴 하얀 안감: 이불 윗면을 따라 도톰하게 덧댐
    js = list(range(N[1] - 17, N[1] + 1)); G = np.array([[P[ids[(i, j, N[2])]] for j in js] for i in range(N[0] + 1)]); G = np.concatenate([G, G[:, -1:] + np.array([0, .018, -.012]), G[:, -1:] + np.array([0, .016, -.045])], 1); nrm = np.cross(np.gradient(G, axis=0), np.gradient(G, axis=1)); nrm /= np.linalg.norm(nrm, axis=2, keepdims=True) + 1e-9
    a, b = G.shape[:2]; t = np.linspace(0, 1, b)[None, :]; e = np.linspace(0, 1, a)[:, None]; lift = .030 * np.clip(1 - np.abs(2 * t - 1) ** 5, 0, 1) ** .5 * np.clip(1 - np.abs(2 * e - 1) ** 40, 0, 1) ** .5 + .002; lift = lift + (K.ridges(G.reshape(-1, 3), (4, 9, 4), 5.5).reshape(a, b) - .3) * .010 * (lift > .012); G = G + nrm * lift[..., None]; G[:, 0] -= nrm[:, 0] * .006
    K.sheet('접은단', G, 4, wh, .022)
    # 베개: 납작한 자루에 바람을 넣으면 귀퉁이가 뾰족하고 가장자리에 주름이 짐
    for i, (x, y, z, rx, rz, q) in enumerate([(-.335, .79, .690, 64, 3, 1), (.335, .79, .690, 64, -2, 1), (-.325, .585, .590, 17, -5, .93), (.33, .59, .590, 17, 4, .93)]):
        Q = (.66 * q, .45 * q, .03); m = rot('Z', rz) @ rot('X', rx)
        def bag(P): X, Y = P[:, 0] / Q[0] * 2, P[:, 1] / Q[1] * 2; return np.c_[P[:, 0] * np.sqrt(1 - .13 * (X * Y) ** 2), P[:, 1] * np.sqrt(1 - .13 * (X * Y) ** 2), P[:, 2] + np.sign(P[:, 2]) * .012 * np.cos(X * math.pi / 2) * np.cos(Y * math.pi / 2)]
        def crease(P): d = (K.ridges(P, (3.2, 6.5, 6), 2.2 * i) - .3) * .008 * np.clip(np.abs(P[:, 2]) / .04, 0, 1); return turn(m, (x, y, z))(P + np.c_[P[:, 0] * 0, P[:, 0] * 0, d * np.sign(P[:, 2])])
        soft(f'베개{i}', Q, .017, 4, .012, bag, press=3.6 + i * .3, grow=.02, frames=40, mat=wh, thick=2, bend=.2, stiff=10, post=crease, quality=5, cage=.025)
    bpy.data.objects.remove(floor)
    return dict(ao=.2)


if __name__ == '__main__':
    name, out = sys.argv[sys.argv.index('--') + 1:][:2]; K.start(); K.bake(out, **globals()[name]())
