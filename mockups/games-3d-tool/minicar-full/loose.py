"""형태마다 떨어져 있는 조각 찾기: 넓이 0.6% 이상인 조각과 가장 큰 조각에서 떨어진 거리(크기에 대한 %)"""
import glob, os, sys
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree
sys.argv = ['x']; import bake6
for f in sorted(glob.glob('form/r_*.glb')):
    P, N, U, I = bake6.read(f); big = np.ptp(P, 0).max(); _, W = np.unique((P / big * 5e3).round().astype('i8'), axis=0, return_inverse=True); W = W.ravel(); F = I.reshape(-1, 3); G = W[F]; n = W.max() + 1
    _, c = connected_components(coo_matrix((np.ones(len(G) * 2), (np.r_[G[:, 0], G[:, 1]], np.r_[G[:, 1], G[:, 2]])), (n, n)), directed=False); T = P[F]; ar = np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1) / 2; fc = c[G[:, 0]]; tot = np.bincount(fc, ar); order = np.argsort(-tot); main = cKDTree(P[F[fc == order[0]].ravel()]); out = []
    for k in order[1:]:
        if tot[k] / tot.sum() < .003: break
        gap = main.query(P[np.unique(F[fc == k])])[0].min() / big * 100
        if gap > 1.2: out.append((round(tot[k] / tot.sum() * 100, 1), round(gap, 1)))
    if out: print(os.path.basename(f)[2:-4], '떨어진 조각 (넓이%, 거리%)', out[:6])
