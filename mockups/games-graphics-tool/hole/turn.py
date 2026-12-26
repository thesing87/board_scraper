"""로컬 AI가 만든 모델은 그림을 찍은 방향대로 비스듬히 나옴: 밑그림 모델과 겹쳐 보며 정면(+Z)·바로 선 자세를 찾음 → output/art_hole_ai/turn.json (pack.mjs가 씀)
output/art_tool/venv/Scripts/python.exe -X utf8 turn.py [이름…]     모양은 고치지 않고 돌릴 각도만 셈"""
import glob, json, math, os, struct, sys
import numpy as np
from scipy.optimize import minimize
from scipy.spatial import cKDTree
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); import order
W = os.path.join(HERE, '..', '..', '..', 'output', 'art_hole_ai')


def mesh(path):
    b = open(path, 'rb').read(); n = struct.unpack_from('<I', b, 12)[0]; j, d = json.loads(b[20:20 + n]), b[28 + n:]
    p = j['meshes'][0]['primitives'][0]
    def get(i, t):
        a = j['accessors'][i]; v = j['bufferViews'][a['bufferView']]; w = {'SCALAR': 1, 'VEC3': 3}[a['type']]
        return np.frombuffer(d, t, a['count'] * w, v.get('byteOffset', 0) + a.get('byteOffset', 0)).reshape(-1, w)
    a = j['accessors'][p['indices']]['componentType']; return get(p['attributes']['POSITION'], 'f4').astype(float), get(p['indices'], {5123: 'u2', 5125: 'u4'}[a]).reshape(-1, 3).astype(int)


def dots(v, f, n, seed=1):
    r = np.random.default_rng(seed); a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]; s = np.linalg.norm(np.cross(b - a, c - a), axis=1); k = r.choice(len(f), n, p=s / s.sum()); x, y = r.random((2, n)); o = x + y > 1; x[o], y[o] = 1 - x[o], 1 - y[o]
    return a[k] + (b[k] - a[k]) * x[:, None] + (c[k] - a[k]) * y[:, None]


def spin(yaw, pitch, roll):
    c, s = math.cos, math.sin
    Y = np.array([[c(yaw), 0, s(yaw)], [0, 1, 0], [-s(yaw), 0, c(yaw)]]); X = np.array([[1, 0, 0], [0, c(pitch), -s(pitch)], [0, s(pitch), c(pitch)]]); Z = np.array([[c(roll), -s(roll), 0], [s(roll), c(roll), 0], [0, 0, 1]]); return Y @ X @ Z


def fit(name, path, start):
    """start: (도는 각, 숙인 각). 그 둘레만 찾음: 둥근 것이 엉뚱하게 돌지 않게 멀어질수록 조금씩 불리하게"""
    want = np.fromfile(f'{W}/points/{name}.f32', 'f4').reshape(-1, 3); tree, size = cKDTree(want), np.array(order.size(name)); v, f = mesh(path); p = dots(v, f, 4000)
    def put(a):
        q = p @ spin(*a).T; lo, hi = np.percentile(q, .2, axis=0), np.percentile(q, 99.8, axis=0); return (q - [(lo[0] + hi[0]) / 2, lo[1], (lo[2] + hi[2]) / 2]) * size / (hi - lo), hi - lo
    def cost(a):
        q, box = put(a); r = box / size; there = np.minimum(tree.query(q)[0], .15); back = np.minimum(cKDTree(q).query(want[:2500])[0], .15)
        return there.mean() + back.mean() + .02 * abs(math.log(r.max() / r.min())) + .006 * sum(((x - y) / .35) ** 2 for x, y in zip(a, (*start, 0)))
    best = min((minimize(cost, (start[0] + y, start[1] + x, 0), method='Nelder-Mead', options=dict(xatol=.004, fatol=2e-5, maxiter=130, initial_simplex=[(start[0] + y + i, start[1] + x + j, k) for i, j, k in ((0, 0, 0), (.14, 0, 0), (0, .12, 0), (0, 0, .06))])) for y in (-.25, .1) for x in (0, .15)), key=lambda r: r.fun)
    box = put(best.x)[1]; r = box / size
    return dict(turn=[round(math.degrees(x), 1) for x in best.x], R=np.round(spin(*best.x), 5).tolist(), miss=round(best.fun, 4), stretch=round(float(r.max() / r.min()), 3))


if __name__ == '__main__':
    out = f'{W}/turn.json'; old = json.load(open(out)) if os.path.exists(out) else {}
    for n in sys.argv[1:] or [os.path.basename(p)[:-4] for p in glob.glob(f'{W}/glb/*.glb')]:
        k = n.split('_')[0]; old[n] = fit(k, f'{W}/glb/{n}.glb', order.view(n)); print(n, old[n]['turn'], '어긋남', old[n]['miss'], '늘림', old[n]['stretch'], flush=True)
        json.dump(old, open(out, 'w'), indent=1)
