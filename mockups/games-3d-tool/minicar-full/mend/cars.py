"""자동차 다듬기 1단계: blender -b --factory-startup --python-exit-code 3 -P mend/cars.py -- r_red ... → mend/clean/r_red.npz (게임 자세: 앞이 -y, 위가 z)
AI 원본은 면이 안팎으로 뒤집히고 조각이 끊겨 있음 → 이어 붙이고, 밖에서 안 보이는 안쪽 면을 지우고, 보이는 쪽이 앞이 되게 면을 뒤집음"""
import json, os, sys, time
HERE_ = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE_); LIST = sys.argv[sys.argv.index('--') + 1:]; sys.argv = ['x', '--']
import numpy as np
from mend import *
from mathutils.bvhtree import BVHTree
os.makedirs(HERE + '/clean', exist_ok=True)
def sphere(n): i = np.arange(n) + .5; t = np.pi * (1 + 5 ** .5) * i; z = 1 - 2 * i / n; r = np.sqrt(1 - z * z); return np.stack([np.cos(t) * r, np.sin(t) * r, z], 1)
for full in LIST:
    t0 = time.time(); k = full[2:]; fresh(); z = np.load(f'{HERE}/high/r_{k}.npz'); p, f = z['p'].astype('f8'), z['f']; p = np.stack([-p[:, 1], p[:, 0], p[:, 2]], 1) if False else p
    g = np.stack([p[:, 0], p[:, 2], -p[:, 1]], 1); a = np.pi / 2; g = g @ np.array([[np.cos(a), 0, -np.sin(a)], [0, 1, 0], [np.sin(a), 0, np.cos(a)]]); p = np.stack([g[:, 0], -g[:, 2], g[:, 1]], 1); p -= (p.min(0) + p.max(0)) / 2
    o = obj(k, p, f); bm(o, lambda b: bmesh.ops.remove_doubles(b, verts=b.verts, dist=6e-5)); n = islands(o, .0006); p, f = arr(o); T = p[f]; c = T.mean(1); nor = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); nor /= np.maximum(np.linalg.norm(nor, axis=1, keepdims=True), 1e-20)
    tree = BVHTree.FromPolygons(p.tolist(), f.tolist()); D = sphere(48); front, back = np.zeros(len(f), 'i2'), np.zeros(len(f), 'i2'); E = 4e-4      # 면마다 여러 쪽으로 빛을 쏘아, 밖으로 빠져나가는 쪽이 겉
    for d in D:
        s = nor @ d; v = Vector(d.tolist())
        for i in np.nonzero(np.abs(s) > .15)[0]:
            sg = 1 if s[i] > 0 else -1
            if tree.ray_cast(Vector((c[i] + nor[i] * sg * E).tolist()), v)[0] is None:
                if sg > 0: front[i] += 1
                else: back[i] += 1
    seen = np.maximum(front, back) > 0; flip = back > front; print('clean', k, '조각', n, '면', len(f), '안 보임', int((~seen).sum()), '뒤집힘', int((flip & seen).sum()), '양쪽 다 보임', int(((front > 2) & (back > 2)).sum()), round(time.time() - t0), '초', flush=True)
    f2 = f.copy(); f2[flip] = f2[flip][:, ::-1]; np.savez_compressed(f'{HERE}/clean/r_{k}.npz', p=p, f=f2, seen=seen, front=front, back=back)
