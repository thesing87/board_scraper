"""모델 겉에서 부딪히는 공을 뽑기: balls.py 이름 칸크기 반지름 [바닥에서 뺄 높이]"""
import base64, json, sys
import numpy as np
k, cell, rad = sys.argv[1], float(sys.argv[2]), float(sys.argv[3]); low = float(sys.argv[4]) if len(sys.argv) > 4 else .08
j = json.load(open(f'../../app/static/submarine/{k}.json')); by = lambda t, d: np.frombuffer(base64.b64decode(t), d)
p = by(j['p'], 'i2').reshape(-1, 3 if len(by(j['p'], 'i2')) % 4 else 3) / 32767; i = by(j['i'], 'u2').reshape(-1, 3); t = p[i]
area = np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1); r = np.random.default_rng(2); q = t[r.choice(len(t), 60000, p=area / area.sum())]; q = (q * r.dirichlet([1, 1, 1], 60000)[..., None]).sum(1)
print(k, 'min', q.min(0).round(2), 'max', q.max(0).round(2)); q = q[q[:, 1] > q[:, 1].min() + low]
c = np.floor(q / cell).astype(int); key, inv, n = np.unique(c, axis=0, return_inverse=True, return_counts=True); inv = inv.ravel(); out = []
for a in np.argsort(-n):
    if n[a] < 60: break
    m = q[inv == a].mean(0)
    if all(np.linalg.norm(m - b) > rad * 1.25 for b in out): out.append(m)
print(len(out)); print(json.dumps([[round(float(v), 2) for v in b] for b in out]).replace(' ', '').replace('0.', '.'))
