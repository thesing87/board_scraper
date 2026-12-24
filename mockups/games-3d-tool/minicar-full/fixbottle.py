import bpy, sys, os, bmesh, numpy as np
src, out, *kill = sys.argv[sys.argv.index('--') + 1:]; bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=os.path.abspath(src)); o = next(x for x in bpy.context.scene.objects if x.type == 'MESH'); m = bmesh.new(); m.from_mesh(o.data); m.faces.ensure_lookup_table()
key = lambda v: tuple(round(c * 3000) for c in v.co); near = {}
for f in m.faces:
    for v in f.verts: near.setdefault(key(v), []).append(f)
seen = set(); parts = []
for f in m.faces:
    if f in seen: continue
    seen.add(f); todo = [f]; g = [f]
    while todo:
        for v in todo.pop().verts:
            for q in near[key(v)]:
                if q not in seen: seen.add(q); todo.append(q); g.append(q)
    parts.append(g)
parts.sort(key=lambda g: -sum(f.calc_area() for f in g)); tot = sum(f.calc_area() for f in m.faces); dead = []
for i, g in enumerate(parts[:12]):
    p = np.array([v.co for f in g for v in f.verts]); print('part', i, len(g), '면', round(sum(f.calc_area() for f in g) / tot * 100, 1), '%', p.min(0).round(2), p.max(0).round(2))
    if str(i) in kill: dead += g
if dead:
    bmesh.ops.delete(m, geom=dead, context='FACES'); m.to_mesh(o.data); o.select_set(True); bpy.context.view_layer.objects.active = o; bpy.ops.export_scene.gltf(filepath=os.path.abspath(out), use_selection=True, export_image_format='AUTO'); print('part 지움', len(dead))
