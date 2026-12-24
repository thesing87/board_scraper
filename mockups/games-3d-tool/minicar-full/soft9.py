"""음영 다듬기: 매끈한 고해상도(mend/high9 또는 mend/high)의 표면 방향을 줄인 모델로 옮김. 둥근 곳은 매끈하게, 모서리는 또렷하게(꼭짓점을 나눔)
soften(이름, p, n, u, i) → 새 p, n, u, i, 말. 좌표는 GLB 것(위가 y)"""
import os
import numpy as np
from scipy.spatial import cKDTree
HERE = os.path.dirname(os.path.abspath(__file__)); unit = lambda v: v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)
MADE = {'r_wagon', 'r_tube', 'r_mug', 'r_bell'}                            # 처음부터 만든 것은 이미 맞음
WOOL = {'r_teddy': .03, 'r_coral2': .02, 'r_anem': .008, 'r_block': .01}      # 털이나 잔 요철이 있는 것은 넓게 평균
def soften(name, p, n, u, i, limit=32.):
    limit = 70. if name in ('r_teddy', 'r_coral2') else limit
    new = f'{HERE}/mend/high9/{name}.npz'; old = f'{HERE}/mend/high/{name}.npz'; path = new if os.path.exists(new) and os.path.exists(f'{HERE}/form9/{name}.glb') else old
    if name in MADE and os.path.exists(f'{HERE}/form9/{name}.glb') or not os.path.exists(path): return p, n, u, i, '음영 그대로'
    z = np.load(path); P = z['p'].astype('f8')[:, [0, 2, 1]] * [1, 1, -1]; T = P[z['f']]; cr = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); ar = np.linalg.norm(cr, axis=1) / 2; ok = ar > 0; T, cr, ar = T[ok], unit(cr[ok]), ar[ok]; tree = cKDTree(T.mean(1)); big = np.ptp(p, 0).max()
    F = i.reshape(-1, 3); Q = p[F]; fn = np.cross(Q[:, 1] - Q[:, 0], Q[:, 2] - Q[:, 0]); fa = np.linalg.norm(fn, axis=1) / 2; fn = unit(fn); mid = Q.mean(1); m = len(F)
    # 면의 세 모서리마다, 그 면 안쪽 점 넷 둘레의 고해상도 방향을 넓이로 평균
    spots = np.stack([Q * a + mid[:, None] * (1 - a) for a in (.95, .8, .6)] + [(Q * .8 + np.roll(Q, 1, 1) * .1 + np.roll(Q, 2, 1) * .1)], 2).reshape(-1, 3); K = 60 if name in WOOL else 12; dist, who = tree.query(spots, K); owner = np.repeat(np.arange(m), 12); near = np.maximum(np.sqrt(fa)[owner] * .35, big * WOOL.get(name, .004))
    w = ar[who] * np.exp(-(dist / near[:, None]) ** 2) * np.clip((cr[who] * fn[owner][:, None]).sum(-1) - .15, 0, None); got = (cr[who] * w[..., None]).sum(1).reshape(m, 3, 4, 3).sum(2); have = np.linalg.norm(got, axis=-1) > 1e-14; cn = np.where(have[..., None], unit(got), unit(n[F]))
    far = np.percentile(dist[:, 0], 90) / big * 100
    _, W = np.unique((p / big * 2e4).round().astype('i8'), axis=0, return_inverse=True); W = W.ravel()[F].ravel(); cn = cn.reshape(-1, 3); wt = np.repeat(np.maximum(fa, 1e-14), 3); order = np.argsort(W, kind='stable'); cut = np.r_[0, np.nonzero(np.diff(W[order]))[0] + 1, len(order)]; out = cn.copy(); cos = np.cos(np.radians(limit)); tag = np.zeros(len(cn), 'i4')
    for a, b in zip(cut[:-1], cut[1:]):                                     # 한 자리에 모인 모서리끼리: 방향이 비슷하면 하나로
        c = order[a:b]; left = list(c[np.argsort(-wt[c])]); g = 0
        while left:
            s = left[0]; same = [q for q in left if q == s or cn[q] @ cn[s] > cos]; v = unit((cn[same] * wt[same, None]).sum(0)); out[same] = v; tag[same] = g; g += 1; left = [q for q in left if q not in set(same)]
    key = np.c_[F.ravel(), tag]; _, first, back = np.unique(key, axis=0, return_index=True, return_inverse=True); src = F.ravel()[first]
    return p[src], out[first], u[src], back.ravel().astype(i.dtype), f'음영 {len(p)}→{len(src)}점, 원본과 {far:.1f}%'
