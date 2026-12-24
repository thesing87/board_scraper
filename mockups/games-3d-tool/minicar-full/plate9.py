"""무너진 신전의 기단에 뚫린 틈 막기: 위에서 본 기단 모양을 채워 이끼 낀 돌판을 안쪽에 한 장 덧댐 → app/static/submarine/gate.json (before9의 것에서 시작하므로 여러 번 돌려도 같음)"""
import base64, json, numpy as np
from scipy import ndimage as nd
import sys; sys.argv = ['x']; from bake6 import raster
o = json.load(open('before9/submarine/gate.json')); g = lambda k, t: np.frombuffer(base64.b64decode(o[k]), t); b64 = lambda a: base64.b64encode(a.tobytes()).decode()
p, n, u, F = g('p', '<i2').reshape(-1, 3), g('n', 'i1').reshape(-1, 3), g('u', '<u2').reshape(-1, 2), g('i', '<u2').reshape(-1, 3).astype('i8'); q = p / 32000.; low = F[q[F][..., 1].max(1) < .16]; H = 400; who, _, _ = raster((q[low][..., [0, 2]] + .5) * H, H, H)
m = who >= 0; full = nd.binary_fill_holes(nd.binary_closing(np.pad(m, 20), iterations=9))[20:-20, 20:-20]; print('기단', m.mean().round(3), '틈', round(float((full & ~m).sum() / full.sum()) * 100, 1), '%'); full = nd.binary_erosion(full, iterations=16); R = 5; V, T = [], []; at = lambda x: x / H - .5
for r in range(0, H, R):
    rows = full[r:r + R].all(0); lab, k = nd.label(rows)
    for i in range(1, k + 1): x = np.nonzero(lab == i)[0]; a, b = x[0], x[-1] + 1; s = len(V); V += [(at(a), at(r)), (at(b), at(r)), (at(b), at(r + R)), (at(a), at(r + R))]; T += [(s, s + 2, s + 1), (s, s + 3, s + 2)]
V = np.array(V); y = np.full(len(V), .045); P = np.c_[V[:, 0], y, V[:, 1]]; tri = P[np.array(T)]; up = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])[:, 1]; assert (up > 0).all(), up[:4]
UV = np.c_[.335 + (V[:, 0] + .5) * .062, .602 + (V[:, 1] + .5) * .05]; k = len(p); o['p'] = b64(np.r_[p, (P * 32000).round().astype('<i2')].astype('<i2')); o['n'] = b64(np.r_[n, np.tile([[0, 127, 0]], (len(P), 1))].astype('i1')); o['u'] = b64(np.r_[u, (UV * 65535).round()].astype('<u2')); o['i'] = b64(np.r_[F, np.array(T) + k].astype('<u2')); assert k + len(P) < 65536
json.dump(o, open('../../app/static/submarine/gate.json', 'w'), separators=(',', ':')); print('더한 면', len(T), '모두', len(F) + len(T))
