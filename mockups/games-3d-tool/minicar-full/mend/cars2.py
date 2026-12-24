"""자동차 다듬기 3단계: blender -b --factory-startup --python-exit-code 3 -P mend/cars2.py -- r_red ... → mend/web/r_red.glb, mend/high9/r_red.npz (앞 -y, 위 z)
field.py가 잰 거리에서 매끈한 겉면을 뜨고(고해상도 = 요철을 구울 원본), 안 보이는 안쪽을 지우고 줄임"""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); LIST = sys.argv[sys.argv.index('--') + 1:]; sys.argv = ['x', '--']
import numpy as np, openvdb
from mend import *
from mathutils.bvhtree import BVHTree
FACES = dict(red=8500, blue=9000, yellow=9500, green=9500, police=9500, ice=11000, fire=14000, gold=9000)
def sphere(n): i = np.arange(n) + .5; t = np.pi * (1 + 5 ** .5) * i; z = 1 - 2 * i / n; r = np.sqrt(1 - z * z); return np.stack([np.cos(t) * r, np.sin(t) * r, z], 1)
def raw_mesh(name, p, f): me = bpy.data.meshes.new(name); n, m = len(p), len(f); me.vertices.add(n); me.vertices.foreach_set('co', p.astype('f4').ravel()); me.loops.add(m * 3); me.loops.foreach_set('vertex_index', f.astype('i4').ravel()); me.polygons.add(m); me.polygons.foreach_set('loop_start', np.arange(m, dtype='i4') * 3); me.update(calc_edges=True); o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o); only(o); return o
for full in LIST:
    t0 = time.time(); k = full[2:]; fresh(); z = np.load(f'{HERE}/field/r_{k}.npz'); d, lo, v, d0 = z['d'], z['lo'], float(z['v']), float(z['d0']); g = openvdb.FloatGrid(float(d.max())); g.copyFromArray(d); p, tri, q = g.convertToPolygons(isovalue=0.); q = np.r_[q.astype('i8').reshape(-1, 4), tri.astype('i8').reshape(-1, 3)[:, [0, 1, 2, 2]]] if len(tri) else q.astype('i8'); G = np.stack(np.gradient(d), -1); i = p.round().astype(int).clip(0, np.array(d.shape) - 1); n = G[tuple(i.T)]; n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
    e = np.r_[q[:, [0, 1]], q[:, [1, 2]], q[:, [2, 3]], q[:, [3, 0]]]; e = np.r_[e, e[:, ::-1]]; deg = np.maximum(np.bincount(e[:, 0], minlength=len(p)), 1)[:, None]; avg = lambda x: np.stack([np.bincount(e[:, 0], x[e[:, 1], c], len(p)) for c in range(3)], 1) / deg
    for _ in range(3): n = n * .4 + avg(n) * .6
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9); P = p * v + lo - n * d0
    for _ in range(4): P = P + .5 * (avg(P) - P); P = P - .52 * (avg(P) - P)      # 쪼그라들지 않게 고름
    f = np.r_[q[:, [0, 1, 2]], q[:, [0, 2, 3]]]; T = P[f[:4000]]; s = (np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]) * n[f[:4000, 0]]).sum(1); f = f[:, ::-1] if np.median(s) < 0 else f; high = (P.astype('f4'), f.astype('i4')); t1 = time.time(); o = raw_mesh(k, P, f)
    mod(o, 'DECIMATE', ratio=min(1, 80000 / len(f))); p, f = arr(o); T = p[f]; c = T.mean(1); nor = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); nor /= np.maximum(np.linalg.norm(nor, axis=1, keepdims=True), 1e-20); tree = BVHTree.FromPolygons(p.tolist(), f.tolist()); seen = np.zeros(len(f), bool)
    for w in sphere(44):
        if w[2] < -.3: continue                                        # 바로 아래에서는 볼 일이 없음
        for i in np.nonzero((nor @ w > .1) & ~seen)[0]:
            if tree.ray_cast(Vector((c[i] + nor[i] * 4e-4).tolist()), Vector(w.tolist()))[0] is None: seen[i] = True
    near = np.zeros(len(p), bool); near[f[seen]] = True; ok = near[f].any(1); b = f[ok]; use = np.unique(b); back = np.zeros(len(p), 'i4'); back[use] = np.arange(len(use)); bpy.data.objects.remove(o); o = raw_mesh(k, p[use], back[b]); n = islands(o, .003); m9 = len(o.data.polygons)
    mod(o, 'DECIMATE', ratio=FACES[k] / m9); o.data.shade_smooth(); o.data.set_sharp_from_angle(angle=math.radians(52)); 
    p, f, roof = z['p'].astype('f8'), z['f'], float(z['roof']); q, g9 = arr(o); tree = BVHTree.FromPolygons(q.tolist(), g9.tolist()); T = p[f]; c = T.mean(1); half = (c[:, 0] > -.002) | (c[:, 2] > roof); f, T, c = f[half], T[half], c[half]; nor = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); keep = np.zeros(len(f), bool)      # 요철은 선이 또렷한 원본에서: 다듬은 겉면 가까이 있는 면만, 같은 쪽을 보게 뒤집어
    for i in range(len(f)):
        _, m, _, dist = tree.find_nearest(Vector(c[i].tolist()), .012)
        if m is not None: keep[i] = True; f[i] = f[i][::-1] if np.dot(nor[i], m) < 0 else f[i]
    f, c = f[keep], c[keep]; body = c[:, 2] <= roof; f2 = f[body][:, ::-1] + len(p); high = (np.r_[p, p * [-1, 1, 1]].astype('f4'), np.r_[f, f2].astype('i4')); save(o, k, high); print('cars2', k, '뜬 면', len(high[1]), round(t1 - t0), '초, 보이는 면', m9, '조각', n, '원본 면', len(high[1]), '크기', np.ptp(q, 0).round(4), '모두', round(time.time() - t0), '초', flush=True)
