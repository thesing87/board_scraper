"""여섯 방향에서 그린 2D 그림(paint/이름_v0~5.png)을 3D 형태(form/이름.glb)의 겉면에 붙임 → skin/이름.png (2048).
bake6.py 이름... [--dir paint] [--seed 1]. 보이는 면은 가장 똑바로 본 그림에서, 어디서도 안 보이는 안쪽은 가장 가까운 겉면의 색으로"""
import io, json, os, struct, sys, time
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.spatial import cKDTree
HERE = os.path.dirname(os.path.abspath(__file__)); arg = lambda k, d: sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d
DIR, SEED, S = arg('--dir', 'paint'), arg('--seed', '1'), 2048; FORM, SKIN = arg('--form', 'form'), arg('--skin', 'skin'); os.makedirs(HERE + '/skin', exist_ok=True); FOV = np.radians(17.5)
def read(path):
    d = open(path, 'rb').read(); n = struct.unpack_from('<I', d, 12)[0]; j = json.loads(d[20:20 + n]); b = d[28 + n:]
    def acc(i):
        a = j['accessors'][i]; v = j['bufferViews'][a['bufferView']]; t = {5121: 'u1', 5123: '<u2', 5125: '<u4', 5126: '<f4'}[a['componentType']]; w = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}[a['type']]
        return np.frombuffer(b, t, a['count'] * w, v.get('byteOffset', 0) + a.get('byteOffset', 0)).reshape(-1, w)
    p = j['meshes'][0]['primitives'][0]; return acc(p['attributes']['POSITION']).astype('f8'), acc(p['attributes']['NORMAL']).astype('f8'), acc(p['attributes']['TEXCOORD_0']).astype('f8'), acc(p['indices']).ravel().astype('i8')
def raster(tri, H, W, z=None, grow=0.):
    """tri (면, 3, 2) 그림 자리 → 칸마다 (면 번호, 무게 셋). z가 있으면 작은 것이 앞"""
    who = np.full((H, W), -1, 'i4'); bar = np.zeros((H, W, 3), 'f4'); near = np.full((H, W), np.inf)
    for f, (A, B, C) in enumerate(tri):
        lo, hi = np.floor(np.minimum(np.minimum(A, B), C) - 1).astype(int), np.ceil(np.maximum(np.maximum(A, B), C) + 1).astype(int); x0, y0 = max(lo[0], 0), max(lo[1], 0); x1, y1 = min(hi[0] + 1, W), min(hi[1] + 1, H)
        den = (B[1] - C[1]) * (A[0] - C[0]) + (C[0] - B[0]) * (A[1] - C[1])
        if x1 <= x0 or y1 <= y0 or abs(den) < 1e-9: continue
        X, Y = np.meshgrid(np.arange(x0, x1) + .5, np.arange(y0, y1) + .5); u = ((B[1] - C[1]) * (X - C[0]) + (C[0] - B[0]) * (Y - C[1])) / den; v = ((C[1] - A[1]) * (X - C[0]) + (A[0] - C[0]) * (Y - C[1])) / den; w = 1 - u - v; m = (u >= -1e-6 - grow) & (v >= -1e-6 - grow) & (w >= -1e-6 - grow)
        if z is not None: q = u * z[f, 0] + v * z[f, 1] + w * z[f, 2]; m &= q < near[y0:y1, x0:x1]; near[y0:y1, x0:x1][m] = q[m]
        who[y0:y1, x0:x1][m] = f; bar[y0:y1, x0:x1][m] = np.stack([u, v, w], -1)[m]
    return who, bar, near
unit = lambda v: v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)
def views(P):
    c = (P.min(0) + P.max(0)) / 2; rad = np.linalg.norm(P - c, axis=1).max(); dist = rad / np.sin(FOV); out = []
    for a in (0, 90, 180, 270): t = np.radians(a); out.append((np.array([np.sin(t), 0, np.cos(t)]), np.array([0., 1, 0])))
    out += [(np.array([0., 1, 0]), np.array([0., 0, -1])), (np.array([0., -1, 0]), np.array([0., 0, -1]))]
    return [(c + d * dist, -d, np.cross(-d, u), u) for d, u in out], rad
def look(Q, cam, n=1024):
    eye, f, r, u = cam; v = Q - eye; z = v @ f; k = n / 2 / np.tan(FOV); return np.stack([n / 2 + v @ r / z * k, n / 2 - v @ u / z * k], -1), z
if __name__ == "__main__":
  for name in [a for a in sys.argv[1:] if a.startswith('r_')]:
      t0 = time.time(); P, N, U, I = read(f'{HERE}/{FORM}/{name}.glb'); F = I.reshape(-1, 3); cams, rad = views(P)
      who, bar, _ = raster(U[F] * S, S, S, grow=.0); m = who >= 0; f = F[who[m]]; w = bar[m].astype('f8'); pos = (P[f] * w[..., None]).sum(1); nor = unit((N[f] * w[..., None]).sum(1)); T = P[F]; flat = unit(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]))[who[m]]
      total = np.zeros((len(pos), 3)); weight = np.zeros(len(pos)); fit = []
      for i, cam in enumerate(cams):
          im = np.asarray(Image.open(f'{HERE}/{DIR}/{name}_{SEED}_v{i}.png').convert('RGB'), 'f4') / 255; xy, z = look(P, cam); wid, _, depth = raster(xy[F], 1024, 1024, z[F]); inside = wid >= 0
          fit.append(round(float((im.min(-1)[~nd.binary_dilation(inside, iterations=12)] < .3).mean()), 2))
          jump = nd.maximum_filter(np.where(inside, depth, 1e3), 3) - np.where(inside, depth, 1e3) > rad * .035; edge = nd.distance_transform_edt(~(jump | ~inside))      # 윤곽에서 떨어진 거리: 바탕이나 뒤엣것의 색이 묻지 않게
          q, zz = look(pos, cam); d = unit(cam[0] - pos); face = np.minimum((nor * d).sum(1), (flat * d).sum(1) + .15); at = [q[:, 1] - .5, q[:, 0] - .5]; seen = nd.map_coordinates(np.where(inside, depth, 1e3), at, order=0, mode='nearest') > zz - rad * .012
          e = nd.map_coordinates(edge, at, order=1, mode='nearest'); k = np.where(seen & (face > .08), np.clip(face, 0, 1) ** 6 * np.clip((e - .8) / 3, 0, 1) ** 2, 0.); k = np.where(k > 0, k + 1e-9, 0)
          col = np.stack([nd.map_coordinates(im[..., c], at, order=3, mode='nearest') for c in range(3)], -1).clip(0, 1); total += col * k[:, None]; weight += k
      ok = weight > 1e-5; col = np.zeros_like(total); col[ok] = total[ok] / weight[ok, None]
      pick = np.nonzero(ok)[0]; pick = pick[::max(1, len(pick) // 400000)]; tree = cKDTree(np.hstack([pos[pick] / rad, nor[pick] * .06])); _, j = tree.query(np.hstack([pos[~ok] / rad, nor[~ok] * .06]), k=4, workers=8); col[~ok] = col[pick[j]].mean(1)
      img = np.zeros((S, S, 3)); img[m] = col; iy, ix = nd.distance_transform_edt(~m, return_distances=False, return_indices=True); img = img[iy, ix]
      Image.fromarray((img * 255 + .5).clip(0, 255).astype('u1')).save(f'{HERE}/{SKIN}/{name}.png'); print(name, len(F), '면, 그림이 닿은 겉면', round(float(ok.mean()) * 100), '%, 바탕 맞음', fit, round(time.time() - t0, 1), '초', flush=True)
