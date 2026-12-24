"""수레의 공마다 한 가지 색으로: 떨어진 조각 가운데 공 모양만 골라, 겉면 그림의 그 자리를 장난감 색으로 채움 → skin9/r_wagon.png"""
import sys
import numpy as np
from PIL import Image, ImageDraw
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
sys.argv = ['bake6']; import bake6
P, N, U, I = bake6.read('form9/r_wagon.glb'); big = np.ptp(P, 0).max(); _, W = np.unique((P / big * 5e3).round().astype('i8'), axis=0, return_inverse=True); W = W.ravel(); F = I.reshape(-1, 3); G = W[F]; n = W.max() + 1
_, c = connected_components(coo_matrix((np.ones(len(G) * 2), (np.r_[G[:, 0], G[:, 1]], np.r_[G[:, 1], G[:, 2]])), (n, n)), directed=False); fc = c[G[:, 0]]
im = Image.open('skin9/r_wagon.png').convert('RGB'); a = np.asarray(im).copy(); S = a.shape[0]; TOY = np.array([[196, 42, 38], [38, 74, 160], [58, 140, 62], [238, 190, 40], [228, 122, 40]], 'f4'); done = 0; balls = []
for k in np.unique(fc):
    f = np.nonzero(fc == k)[0]; q = P[np.unique(F[f])]; e = np.ptp(q, 0)
    if e.max() < big * .25 and e.min() > e.max() * .9 and len(f) > 60: balls.append((q.mean(0), f))
used = []
for at, f in balls:
    m = Image.new('L', (S, S)); d = ImageDraw.Draw(m)
    for t in U[F[f]] * S: d.polygon([tuple(v) for v in t], fill=255, outline=255)
    m = np.asarray(m.resize((S, S))) > 0; near = [i for p, i in used if np.linalg.norm(p - at) < big * .17]; mean = np.median(a[m], 0); score = np.linalg.norm(TOY - mean, axis=1) + np.bincount(near, minlength=5) * 90 + np.bincount([i for _, i in used], minlength=5) * 12; i = int(score.argmin()); used.append((at, i))
    from scipy import ndimage as nd
    m = nd.binary_dilation(m, iterations=6); L = a[m].astype('f4').mean(1, keepdims=True); a[m] = (TOY[i] * (1 + np.clip((L / max(L.mean(), 1) - 1) * .12, -.1, .1))).clip(0, 255); done += 1
Image.fromarray(a).save('skin9/r_wagon.png'); print('공', done, '개', np.bincount([i for _, i in used], minlength=5))
