"""좌우 대칭면을 찾아 바로 세움: sym.py 이름 [앞쪽 x,z 짐작] [flat|up]. 결과를 yaw.json에 3x3으로 적음 (pack3.py가 씀)
flat: 가장 납작한 쪽이 위 (가오리), up: 지금 위쪽을 그대로 두고 기울기만 폄"""
import json, sys
import numpy as np
from scipy.spatial import cKDTree
src = open('pack.py', encoding='utf-8').read().split('b64 = lambda')[0]; argv, sys.argv = sys.argv, ['', 'x']; __file__ = __import__('os').path.abspath('pack.py'); exec(src); sys.argv = argv
name, front, how = argv[1], np.array([float(v) for v in argv[2].split(',')]), argv[3]
p, n, u, i, color, bump = read(f'web/{name}.glb')
tri = p[i.reshape(-1, 3)]; area = np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1); r = np.random.default_rng(1); pick = r.choice(len(tri), 3000, p=area / area.sum()); w = r.dirichlet([1, 1, 1], 3000); q = (tri[pick] * w[..., None]).sum(1)     # 겉에 고르게 뿌린 점
mid = (p.max(0) + p.min(0)) / 2; q = q - mid; tree = cKDTree(q)
def cost(v, o): m = q - 2 * ((q @ v) - o)[:, None] * v; return np.minimum(tree.query(m)[0], .08).mean()
f = np.array([front[0], 0, front[1]]); f /= np.linalg.norm(f); side = np.cross([0, 1, 0], f); best = (9,)
for a in np.radians(np.arange(-40, 41, 8)):
    for b in np.radians(np.arange(-40, 41, 8)):
        v = side * np.cos(a) * np.cos(b) + f * np.sin(a) * np.cos(b) + np.array([0, 1, 0]) * np.sin(b); o = np.median(q @ v); c = cost(v, o)
        if c < best[0]: best = (c, v, o)
step = .1
while step > .002:
    c, v, o = best; ok = False
    for _ in range(24):
        w = v + r.normal(size=3) * step; w /= np.linalg.norm(w); oo = o + r.normal() * step * .3; k = cost(w, oo)
        if k < best[0]: best, ok = (k, w, oo), True
    if not ok: step *= .6
c, v, o = best
if v @ side < 0: v = -v
g = q - np.outer(q @ v, v)                                                 # 대칭면 안에서 앞뒤와 위아래
if how == 'flat': e, vec = np.linalg.eigh(g.T @ g); up = vec[:, 1]          # 가장 작은 것은 v 자신(0), 그다음이 납작한 쪽
else: up = np.array([0, 1, 0.]) - v[1] * v; up /= np.linalg.norm(up)
if up[1] < 0: up = -up
fwd = np.cross(v, up); 
if fwd @ f < 0: v, fwd = -v, -fwd
M = np.stack([np.cross(up, fwd), up, fwd]).T; print(name, '어긋남', round(float(c), 4), '좌우', v.round(2), '위', up.round(2), '앞', fwd.round(2), 'det', round(float(np.linalg.det(M)), 2))
y = json.load(open('yaw.json')); y[name] = M.round(5).tolist(); json.dump(y, open('yaw.json', 'w'))
