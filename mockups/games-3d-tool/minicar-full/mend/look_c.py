"""모델을 회색으로 네 방향에서: blender -b --factory-startup -P mend/look.py -- <나올.png> [--color] <glb>... (한 줄에 하나, 앞-비스듬/옆/뒤/위)"""
import bpy, sys, math, os
from mathutils import Matrix, Vector
out, *L = sys.argv[sys.argv.index('--') + 1:]; color = '--color' in L; wire = '--wire' in L; L = [x for x in L if not x.startswith('--')]
bpy.ops.wm.read_factory_settings(use_empty=True); s = bpy.context.scene; S = int(os.environ.get('S9', 260)); tmp = out + '_t%d.png'
s.render.engine = 'BLENDER_WORKBENCH'; s.display.shading.light = 'STUDIO'; s.display.shading.show_cavity = True; s.display.shading.color_type = 'TEXTURE' if color else 'SINGLE'; s.display.shading.single_color = (.75, .72, .68); s.render.film_transparent = False
w = bpy.data.worlds.new('w'); s.world = w; s.display.shading.background_type = 'VIEWPORT'; s.display.shading.background_color = (.62, .68, .78); s.view_settings.view_transform = 'Standard'
V = [(-32, 14), (-90, 5), (160, 18), (0, 89.9)] if os.environ.get('GAME8') else [(-35, 14), (-90, 5), (145, 14), (-20, 65)];      # GAME9=1: 게임에 넣는 자세로 돌려서, 뒷모습을 더 봄
s.render.resolution_x = S * 4; s.render.resolution_y = S * len(L)
cam = bpy.data.objects.new('c', bpy.data.cameras.new('c')); cam.data.type = 'ORTHO'; s.collection.objects.link(cam); s.camera = cam; cam.location = (0, -100, 0); cam.rotation_euler = (math.pi / 2, 0, 0); cam.data.clip_end = 1000; cam.data.ortho_scale = max(4, len(L)) * 1.0; cam.data.sensor_fit = 'HORIZONTAL' if len(L) <= 4 else 'VERTICAL'
for r, p in enumerate(L):
    before = set(s.objects)
    if p.endswith('.npz'):
        import numpy as np
        z = np.load(p); me = bpy.data.meshes.new('n'); me.from_pydata(z['p'].tolist(), [], z['f'].tolist()); me.shade_smooth(); o9 = bpy.data.objects.new('n', me); s.collection.objects.link(o9)
    else: bpy.ops.import_scene.gltf(filepath=os.path.abspath(p))
    obs = [o for o in s.objects if o not in before and o.type == 'MESH']
    if os.environ.get('GAME9'):
        import json, numpy as np; HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + '/../art_submarine'; src = open(HERE + '/pack.py', encoding='utf-8').read(); i = src.index('def turn'); sp = dict(np=np); exec(src[i:src.index('b64 = ', i)], sp); yaw = {**json.load(open(HERE + '/yaw.json')), **json.load(open(HERE + '/../art_minicar/yaw.json'))}; k9 = os.path.basename(p).split('.')[0]
        for o in obs:
            o.data.transform(o.matrix_world); o.parent = None; o.matrix_world = Matrix.Identity(4); me = o.data; q = np.empty(len(me.vertices) * 3, 'f4'); me.vertices.foreach_get('co', q); q = q.reshape(-1, 3); g = np.stack([q[:, 0], q[:, 2], -q[:, 1]], 1)
            if k9 in yaw and not os.environ.get('POSED9'): g = g @ np.array(yaw[k9]) if isinstance(yaw[k9][0], list) else sp['turn'](g, *yaw[k9])
            me.vertices.foreach_set('co', np.stack([g[:, 0], -g[:, 2], g[:, 1]], 1).astype('f4').ravel()); me.update()
    bpy.context.view_layer.update()
    co = [o.matrix_world @ Vector(c) for o in obs for c in o.bound_box]; lo = Vector(min(c[i] for c in co) for i in range(3)); hi = Vector(max(c[i] for c in co) for i in range(3)); mid = (lo + hi) / 2; k = .84 / (hi - lo).length * 1.12; tris = sum(len(o.data.polygons) for o in obs); print('look', os.path.basename(p), tris, '면', [round(x, 3) for x in hi - lo], flush=True)
    from mathutils import Matrix
    for c, (yaw, pitch) in enumerate(V):
        M = Matrix.Translation(((c - 1.5), 0, (len(L) - 1) / 2 - r)) @ Matrix.Rotation(math.radians(pitch), 4, 'X') @ Matrix.Rotation(math.radians(yaw), 4, 'Z') @ Matrix.Scale(k, 4) @ Matrix.Translation(-mid)
        for o in obs:
            q = o.copy(); s.collection.objects.link(q); q.parent = None; q.matrix_world = M @ o.matrix_world
            for f in ([] if tris < 100000 else []): pass
    for o in obs: o.hide_render = True
s.render.filepath = os.path.abspath(out); bpy.ops.render.render(write_still=True)
