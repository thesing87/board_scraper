"""게임 모델의 구멍 찾기: 이어진 곳이 없는 모서리(가장자리)를 고리로 묶어 세고, 밖에서 보이는 뒤집힌 면의 넓이도 셈"""
import base64, glob, json, os, sys
import numpy as np
from collections import defaultdict
def load(f): o = json.load(open(f)); g = lambda k, t: np.frombuffer(base64.b64decode(o[k]), t); return o, g('p', '<i2').reshape(-1, 3) / 32000., g('u', '<u2').reshape(-1, 2) / 65535., g('i', '<u2').reshape(-1, 3).astype('i8')
def loops(p, F, tol=2e-4):
    _, first, W = np.unique((p / tol).round().astype('i8'), axis=0, return_index=True, return_inverse=True); W = W.ravel(); G = W[F]; G = G[(G[:, 0] != G[:, 1]) & (G[:, 1] != G[:, 2]) & (G[:, 0] != G[:, 2])]; E = np.concatenate([G[:, [0, 1]], G[:, [1, 2]], G[:, [2, 0]]]); have = set(map(tuple, E.tolist())); nxt = defaultdict(list)
    for a, b in E.tolist():
        if (b, a) not in have: nxt[b].append(a)      # 구멍을 메울 방향
    out = []
    while nxt:
        a = next(iter(nxt)); path = [a]; at = {a: 0}
        while True:
            b = nxt[path[-1]].pop() if nxt.get(path[-1]) else None
            if path[-1] in nxt and not nxt[path[-1]]: del nxt[path[-1]]
            if b is None: break
            if b in at: out.append(path[at[b]:]); break
            at[b] = len(path); path.append(b)
    return out, W, first
if __name__ == '__main__':
    for f in sorted(glob.glob('../../app/static/submarine/*.json') + glob.glob('../../app/static/minicar/m-*.json')):
        o, p, u, F = load(f); L, W, first = loops(p, F); q = p[first]; area = lambda l: np.linalg.norm(sum(np.cross(q[l[i]] - q[l[0]], q[l[i + 1]] - q[l[0]]) for i in range(1, len(l) - 1))) / 2 if len(l) > 2 else 0
        A = sorted((area(l) for l in L), reverse=True); T = p[F]; al = np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1).sum() / 2; print(f"{os.path.basename(f):16s} 면 {len(F):5d} 구멍 {len(L):4d} 큰 것 {[round(x / al * 100, 2) for x in A[:4]]}% 합 {sum(A) / al * 100:.1f}%")
