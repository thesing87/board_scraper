"""자동차 겉면까지의 거리를 칸마다 잼 (output/art_tool/venv): field.py r_red ... → mend/field/r_red.npz (d: 칸마다 거리 - 두께, 0보다 작으면 속)
원본의 면이 뒤집히거나 조금 찢어져 있어도 거리는 그대로라 상관없음. 여기서 좌우를 똑같이 하고, 바닥을 막아 안 보이는 속을 채우고, 바퀴 자리를 파냄"""
import json, os, sys, time
import numpy as np
from scipy import ndimage as nd
from scipy.optimize import minimize
from scipy.spatial import cKDTree
HERE = os.path.dirname(os.path.abspath(__file__)); os.makedirs(HERE + '/field', exist_ok=True); W = json.load(open(HERE + '/../wheel.json')); V = float(os.environ.get('VOX', .0018)); D0 = 1.05 * V; PAD = 8
for full in sys.argv[1:]:
    t0 = time.time(); k = full[2:]; z = np.load(f'{HERE}/clean/r_{k}.npz'); p, f = z['p'].astype('f8'), z['f']; lo, hi = p.min(0), p.max(0); L = hi[1] - lo[1]; w = W['r_' + k]; r = w['r'] * L; zc = lo[2] + r * (1 - w['up']); X = (hi[0] - lo[0]) / 2; wx = X * w['x']; roof = hi[2] - (hi[2] - lo[2]) * .455 if k == 'ice' else 9.
    def turn(q, v):                                                    # 돌림(z축), 기울기(y축), 옆으로
        a, b = np.radians(v[:2]); q = q @ np.array([[np.cos(a), np.sin(a), 0], [-np.sin(a), np.cos(a), 0], [0, 0, 1]]); return q @ np.array([[np.cos(b), 0, -np.sin(b)], [0, 1, 0], [np.sin(b), 0, np.cos(b)]]) - [v[2] / 100, 0, 0]
    use = p[p[:, 2] < roof]; use = use[np.random.default_rng(1).choice(len(use), 9000)]; cost = lambda v: (lambda h: np.minimum(cKDTree(h).query(h * [-1, 1, 1])[0], .02).mean())(turn(use, v)); fit = minimize(cost, [0, 0, 0], method='Nelder-Mead', options=dict(initial_simplex=[[0, 0, 0], [2, 0, 0], [0, 2, 0], [0, 0, .8]], xatol=.02, fatol=1e-6, maxiter=90)); print('tilt', k, fit.x.round(2), round(cost([0, 0, 0]) * 1000, 2), '→', round(fit.fun * 1000, 2), flush=True); p = turn(p, fit.x)      # 좌우로 접었을 때 가장 잘 겹치는 자세
    if k == 'ice': m = p[:, 2] > roof; c = p[m & (p[:, 2] > roof + .03)]; p[m, 0] -= (c[:, 0].min() + c[:, 0].max()) / 2      # 아이스크림은 가운데로
    T = p[f]; e1, e2 = T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]; area = np.linalg.norm(np.cross(e1, e2), axis=1) / 2; side = np.maximum(np.maximum(np.linalg.norm(e1, axis=1), np.linalg.norm(e2, axis=1)), np.linalg.norm(e1 - e2, axis=1)); h = V * .45; n = np.maximum(1, np.ceil(side / h).astype(int)); pts = [p]
    for q in np.unique(n):                                              # 삼각형을 촘촘한 점으로
        i, j = np.meshgrid(np.arange(q + 1), np.arange(q + 1), indexing='ij'); s = i + j <= q; u, v = i[s] / q, j[s] / q; g = np.nonzero(n == q)[0]
        for a in range(0, len(g), max(1, 4000000 // len(u))): h_ = g[a:a + max(1, 4000000 // len(u))]; x = (T[h_, 0][:, None] + e1[h_][:, None] * u[None, :, None] + e2[h_][:, None] * v[None, :, None]).reshape(-1, 3); pts.append(np.unique((x / (V * .3)).round().astype('i4'), axis=0) * (V * .3))
    pts = np.unique((np.concatenate(pts) / (V * .3)).round().astype('i4'), axis=0) * (V * .3)
    if k != 'ice': pts = pts[pts[:, 0] >= -V]; pts = np.concatenate([pts, pts * [-1, 1, 1]])      # 그림에 보이던 쪽(+x)을 반대쪽에도
    else: up = pts[:, 2] > roof; a = pts[~up & (pts[:, 0] >= -V)]; pts = np.concatenate([a, a * [-1, 1, 1], pts[up]])
    lo2 = np.array([-X - .01, p[:, 1].min(), p[:, 2].min()]) - PAD * V; N = np.ceil((np.array([X + .01, p[:, 1].max(), p[:, 2].max()]) + PAD * V - lo2) / V).astype(int); lo2[0] = -(N[0] - 1) * V / 2; hit = np.zeros(N, bool); hit[tuple(((pts - lo2) / V).round().astype(int).clip(0, N - 1).T)] = True; band = nd.binary_dilation(hit, iterations=4); at = np.argwhere(band); t1 = time.time()
    d, _ = cKDTree(pts).query(at * V + lo2, distance_upper_bound=6 * V, workers=6); D = np.full(N, 5 * V, 'f4'); D[tuple(at.T)] = np.minimum(d, 5 * V); D -= D0; x, y, zz = (np.arange(N[i]) * V + lo2[i] for i in range(3)); Xg, Yg, Zg = x[:, None, None], y[None, :, None], zz[None, None, :]
    reach = lambda ax, way: nd.maximum_filter(np.where(hit.any(ax), (N[ax] - 1 - np.argmax(np.flip(hit, ax), ax)) if way > 0 else -np.argmax(hit, ax), -9999), 7)      # 앞·옆·위에서 본 차체의 끝
    I = np.ogrid[:N[0], :N[1], :N[2]]; inside = np.maximum.reduce([I[2] - reach(2, 1)[:, :, None], I[0] - reach(0, 1)[None], -I[0] - reach(0, -1)[None], I[1] - reach(1, 1)[:, None, :], -I[1] - reach(1, -1)[:, None, :]]).astype('f4') * V + .007
    solid = np.full(N, 9., 'f4'); bottom = lo[2] + dict(yellow=.046).get(k, 0.)      # 노란 차는 붙어 있던 가짜 바퀴만큼 위가 바닥
    # 바닥판과 바퀴 집의 안벽
    for c in (-w['f'] * L, -w['b'] * L): R = r * 1.10 + .008; tube = np.maximum(np.hypot(Yg - c, Zg - zc) - R, np.maximum(np.abs(np.abs(Xg) - (wx - .065 * L - .014 + X - .034) / 2) - (X - .034 - (wx - .065 * L - .014)) / 2, bottom + .030 - Zg)); solid = np.minimum(solid, tube)
    ends = np.array([p[p[:, 2] < bottom + .05][:, 1].min() + .03, p[p[:, 2] < bottom + .05][:, 1].max() - .03]); inner = np.maximum(np.maximum(np.abs(Xg) - (X - .045), np.abs(Yg - ends.mean()) - (ends[1] - ends[0]) / 2), np.abs(Zg - (bottom + .036)) - .005); solid = np.maximum(np.minimum(solid, inner), inside); D = np.minimum(D, solid)
    out = nd.label(D > 0)[0]; hollow = (D > 0) & (out != out[0, 0, 0]); D[hollow] = -np.abs(D[hollow]) - V * .5      # 밖과 이어지지 않은 속은 채움
    for c in (-w['f'] * L, -w['b'] * L): D = np.maximum(D, -np.maximum(np.hypot(Yg - c, Zg - zc) - r * 1.10, (wx - .065 * L - .008) - np.abs(Xg)))      # 바퀴 자리 파기
    if k == 'yellow': D = np.maximum(D, bottom - .004 - Zg)
    lab, cnt = nd.label(D < 0); size = np.bincount(lab.ravel()); small = [i for i in range(1, cnt + 1) if size[i] < size[1:].max() * .002]; D[np.isin(lab, small)] = V
    np.savez(f'{HERE}/field/r_{k}.npz', d=D.astype('f4'), lo=lo2, v=V, d0=D0, p=p, f=f, roof=roof); print('field', k, '칸', N.tolist(), '점', len(pts), '잰 칸', len(at), '채운 속', int(hollow.sum()), '버린 조각', len(small), '남은 조각', cnt - len(small), '재기까지', round(t1 - t0), '모두', round(time.time() - t0), '초', flush=True)
