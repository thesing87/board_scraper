"""잠수정 다듬기: blender -b --factory-startup --python-exit-code 3 -P mend/subs.py -- r_subf|r_sub2|r_sub4 → mend/web/, mend/high9/ (둘 다 게임에 넣는 자세: 앞이 -y, 위가 z). 원본에서 면을 넉넉히 남겨 다시 줄임"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); LIST = sys.argv[sys.argv.index('--') + 1:]; sys.argv = ['x', '--']
import numpy as np
from mend import *
POSE = {'subf': [0, -7], 'sub2': [[0.76883, 0.03308, -0.63859], [-0.22052, 0.95111, -0.21622], [0.60022, 0.30706, 0.73854]], 'sub4': [[0.76427, 0.17258, -0.62137], [-0.22027, 0.97544, 0.0], [0.60611, 0.13687, 0.78351]]}      # 예전에 손으로 맞춘 자세
FACES = dict(subf=int(os.environ.get('N9', 14000)), sub2=8000, sub4=12000); LIFT = {'subf': 18}      # 앞이 들려 있던 각도
def turn_(v, yaw, pitch):
    a, b = np.radians(yaw), np.radians(pitch); v = v @ np.array([[1, 0, 0], [0, np.cos(b), np.sin(b)], [0, -np.sin(b), np.cos(b)]]); return v @ np.array([[np.cos(a), 0, -np.sin(a)], [0, 1, 0], [np.sin(a), 0, np.cos(a)]])
def unbend(g):
    """옆으로 휜 꼬리 펴기: 몸통 한가운데 선 x = 2.8 * (z0 - z)^2.5 을 곧게"""
    z0, K, N = .0, 2.8, 2.5; t = np.linspace(0, .75, 1500); cx = K * t ** N; arc = np.r_[0, np.cumsum(np.hypot(np.diff(t), np.diff(cx)))]; out = g.copy(); m = np.nonzero(g[:, 2] < z0 + .15)[0]; q = np.stack([g[m, 0], z0 - g[m, 2]], 1); dx = K * N * t ** (N - 1); L = np.hypot(1, dx); tx, tz = dx / L, 1 / L
    for i in range(0, len(m), 4000):
        a = q[i:i + 4000]; along = (a[:, None, 0] - cx) * tx + (a[:, None, 1] - t) * tz; j = np.abs(along).argmin(1) * 1; ahead = a[:, 1] <= 0; dist = np.hypot(a[:, None, 0] - cx, a[:, None, 1] - t); ok = np.abs(along) < 1.2e-3 * 1.5; d2 = np.where(ok, dist, 9.); j = np.where(ok.any(1), d2.argmin(1), j); side = (a[:, 0] - cx[j]) * tz[j] - (a[:, 1] - t[j]) * tx[j]; rest = (a[:, 0] - cx[j]) * tx[j] + (a[:, 1] - t[j]) * tz[j]; s = m[i:i + 4000]
        out[s, 0] = np.where(ahead, a[:, 0], side); out[s, 2] = np.where(ahead, g[s, 2], z0 - arc[j] - rest)
    return out
for full in LIST:
    k = full[2:]; fresh(); z = np.load(f'{HERE}/high/r_{k}.npz'); p, f = z['p'].astype('f8'), z['f']; g = np.stack([p[:, 0], p[:, 2], -p[:, 1]], 1); g = g @ np.array(POSE[k]) if isinstance(POSE[k][0], list) else turn_(g, *POSE[k]); g = (g - (g.min(0) + g.max(0)) / 2) / np.ptp(g, 0).max()
    if k in LIFT: g = turn_(g, 0, LIFT[k])
    if k == 'sub4': g = unbend(g)
    g -= (g.min(0) + g.max(0)) / 2; o = obj(k, np.stack([g[:, 0], -g[:, 2], g[:, 1]], 1), f); bm(o, lambda b: bmesh.ops.remove_doubles(b, verts=b.verts, dist=2e-5)); n = islands(o, .0004); high = arr(o); print('subs', k, n, len(high[1]), flush=True)
    o.data.shade_smooth(); mod(o, 'DECIMATE', ratio=FACES[k] / len(high[1])); o.data.shade_smooth(); o.data.set_sharp_from_angle(angle=math.radians(48)); save(o, k, high)
