"""고해상도 원본을 지금 모델(web/)과 같은 자세로 맞춰 점과 면만 뽑음: blender -b --factory-startup -P mend/high.py -- <폴더/이름>... → mend/high/이름.npz"""
import os, sys, json, math
L = sys.argv[sys.argv.index('--') + 1:]; HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, 'E:/git/board_scraper/pc_agent'); T = os.environ['TEMP'] + f'/tidy{os.getpid()}'; os.makedirs(T, exist_ok=True); sys.argv = ['x', '--', T, '{}']
import bmesh, bpy, numpy as np, tidy
from mathutils import Matrix
from mathutils.bvhtree import BVHTree
tidy.say = lambda *a: None
def arr(me):
    me.calc_loop_triangles(); p = np.empty(len(me.vertices) * 3, 'f4'); me.vertices.foreach_get('co', p); t = np.empty(len(me.loop_triangles) * 3, 'i4'); me.loop_triangles.foreach_get('vertices', t); return p.reshape(-1, 3), t.reshape(-1, 3)
for full in L:
    f, k = full.split('/'); out = f'{HERE}/mend/high/{k}.npz'
    bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=f'{HERE}/../{f}/web/{k}.glb'); w = next(o for o in bpy.context.scene.objects if o.type == 'MESH'); bpy.context.view_layer.objects.active = w; w.select_set(True); bpy.ops.object.parent_clear(type='CLEAR_KEEP_TRANSFORM'); bpy.ops.object.transform_apply(); W, _ = arr(w.data); big = np.ptp(W, 0).max()
    info = json.load(open(f'{HERE}/../{f}/web/{k}.json')) if os.path.exists(f'{HERE}/../{f}/web/{k}.json') else {}; best = None
    for up in ([False] if k == 'r_isopod' else [True, False] if 'tilt' in info or 'floor' in info else [False]):
        for ang in dict.fromkeys([info.get('turn', 0), 0]):
            bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=f'{HERE}/../{f}/glb/{k}.glb'); h = next(o for o in bpy.context.scene.objects if o.type == 'MESH'); bpy.context.view_layer.objects.active = h; h.select_set(True); bpy.ops.object.parent_clear(type='CLEAR_KEEP_TRANSFORM'); bpy.ops.object.transform_apply()
            b = bmesh.new(); b.from_mesh(h.data); bmesh.ops.remove_doubles(b, verts=b.verts, dist=max(h.dimensions) * 1e-5); b.to_mesh(h.data); b.free()      # 이음매를 먼저 붙여야 바닥을 자를 때 뚜껑이 겹치지 않음
            if up: tidy.stand(h)
            h.matrix_world = Matrix.Rotation(math.radians(ang), 4, 'Z'); bpy.ops.object.transform_apply(rotation=True); tidy.to_origin(h); P, F = arr(h.data); tree = BVHTree.FromPolygons(P.tolist(), F.tolist()); s = W[::max(1, len(W) // 400)]; e = np.array([tree.find_nearest(v.tolist())[3] for v in s]) / big; err = float(np.percentile(e, 90)) * 100
            if best is None or err < best[0]: best = (err, P, F, up, ang)
            if err < .6: break
        if best[0] < .6: break
    np.savez_compressed(out, p=best[1], f=best[2]); print('high', k, '어긋남', round(best[0], 2), '% 세움', best[3], '돌림', best[4], len(best[2]), '면', flush=True)
