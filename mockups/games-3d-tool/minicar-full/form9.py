"""(form6.py에서 갈라 나옴: 다듬은 형태는 그늘을 그 자리에서 새로 구움) 3D 형태는 그대로 두고 겉면만 다시 펼침: 여섯 방향(앞뒤·좌우·위아래)에서 본 큰 조각으로. 2D 그림이 조각나지 않고 붙음.
blender -b --factory-startup --python-exit-code 3 -P form6.py -- <web/이름.glb> <나올 이름(확장자 없이)> [칸 수]
→ 이름.glb (새로 펼친 형태 + 지금 색), 이름_ao.png(틈새 그늘), 이름_n.png(요철, 있으면)"""
import os, sys
import bpy, numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
SRC, OUT, *more = sys.argv[sys.argv.index('--') + 1:]; SIDE = int(more[0]) if more else 2048; SRC, OUT = os.path.abspath(SRC), os.path.abspath(OUT)
bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=SRC)
old = next(o for o in bpy.context.scene.objects if o.type == 'MESH'); scene = bpy.context.scene
bpy.context.view_layer.objects.active = old; old.select_set(True); bpy.ops.object.parent_clear(type='CLEAR_KEEP_TRANSFORM'); bpy.ops.object.transform_apply()
new = old.copy(); new.data = old.data.copy(); scene.collection.objects.link(new); me = new.data
nl = len(me.loops); F = np.empty(nl, 'i4'); me.loops.foreach_get('vertex_index', F); F = F.reshape(-1, 3); P = np.empty(len(me.vertices) * 3, 'f4'); me.vertices.foreach_get('co', P); P = P.reshape(-1, 3)
big = np.ptp(P, 0).max(); _, W = np.unique((P / big * 2e4).round().astype('i8'), axis=0, return_inverse=True); W = W.ravel(); G = W[F]      # 끊긴 자리를 이어 이웃을 찾음
T = P[F]; cr = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); area = np.linalg.norm(cr, axis=1) / 2; nor = cr / np.maximum(area * 2, 1e-20)[:, None]; n = len(F)
edges = {}
for f in range(n):
    for a, b in ((0, 1), (1, 2), (2, 0)): edges.setdefault((min(G[f, a], G[f, b]), max(G[f, a], G[f, b])), []).append((f, np.linalg.norm(T[f, a] - T[f, b])))
near = [[] for _ in range(n)]
for e in edges.values():
    for i in range(len(e)):
        for j in range(len(e)):
            if i != j: near[e[i][0]].append((e[j][0], e[i][1]))
D = np.array([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]], 'f4'); face = nor @ D.T      # 면이 그 방향을 보는 정도
tree = BVHTree.FromPolygons(P.tolist(), F.tolist()); see = np.zeros((n, 6), 'f4'); spots = np.array([[1, 1, 1], [4, 1, 1], [1, 4, 1], [1, 1, 4]], 'f4'); spots /= spots.sum(1, keepdims=True)
for f in range(n):
    q = spots @ T[f]
    for d in range(6):
        if face[f, d] > .1: see[f, d] = sum(tree.ray_cast(Vector((s + D[d] * big * 2e-3 + nor[f] * big * 5e-4).tolist()), Vector(D[d].tolist()))[0] is None for s in q) / 4
score = np.where(face > .12, face * (.25 + .75 * see), -1.) - (D[None, :, 2] < -.5) * .08      # 바닥에서 본 것은 조금 덜 고름
pick = score.argmax(1); size = np.sqrt(area)
for _ in range(14):                                                        # 이웃과 같은 방향을 고르게 다듬음
    moved = 0
    for f in range(n):
        gain = score[f] * 1.0
        for g, l in near[f]: gain[pick[g]] += .55 * l / max(size[f], 1e-9) / 1.5
        gain[face[f] < .12] = -9; k = gain.argmax()
        if k != pick[f]: pick[f] = k; moved += 1
    if not moved: break
def pieces(faces, key):
    left = set(faces); out = []
    while left:
        s = left.pop(); g = [s]; todo = [s]
        while todo:
            for q, _ in near[todo.pop()]:
                if q in left and key[q] == key[s]: left.remove(q); g.append(q); todo.append(q)
        out.append(g)
    return out
AX = {0: (1, 2, 1, 1), 1: (1, 2, -1, 1), 2: (0, 2, -1, 1), 3: (0, 2, 1, 1), 4: (0, 1, 1, 1), 5: (0, 1, -1, 1)}
uv = np.zeros((n, 3, 2), 'f4'); chart = np.zeros(n, 'i4'); count = 0; R = 700 / big; todo = pieces(range(n), pick); lo = P.min(0)
while todo:                                                                # 한 조각 안에서 앞뒤로 겹치면 뒤의 것을 떼어 냄
    g = todo.pop(); d = pick[g[0]]; a, b, sx, sy = AX[d]; q = T[g][:, :, [a, b]] * [sx, sy]; z = T[g] @ D[d]
    if len(g) > 1:
        o = ((q - q.reshape(-1, 2).min(0)) * R); w, h = np.ceil(o.reshape(-1, 2).max(0)).astype(int) + 2; depth = np.full((h, w), -1e9, 'f4'); cells = []
        for t in range(len(g)):
            x0, y0 = np.floor(o[t].min(0)).astype(int); x1, y1 = np.ceil(o[t].max(0)).astype(int) + 1; X, Y = np.meshgrid(np.arange(x0, x1) + .5, np.arange(y0, y1) + .5); A, B, C = o[t]
            den = (B[1] - C[1]) * (A[0] - C[0]) + (C[0] - B[0]) * (A[1] - C[1])
            if abs(den) < 1e-6: cells.append(None); continue
            u = ((B[1] - C[1]) * (X - C[0]) + (C[0] - B[0]) * (Y - C[1])) / den; v = ((C[1] - A[1]) * (X - C[0]) + (A[0] - C[0]) * (Y - C[1])) / den; m = (u > .02) & (v > .02) & (u + v < .98)
            yy, xx = np.nonzero(m); yy += y0; xx += x0; zz = u[m] * z[t, 0] + v[m] * z[t, 1] + (1 - u[m] - v[m]) * z[t, 2]; cells.append((yy, xx, zz)); np.maximum.at(depth, (yy, xx), zz)
        back = [g[t] for t, c in enumerate(cells) if c is not None and len(c[0]) and (depth[c[0], c[1]] > c[2] + big * .004).mean() > .12]
        if back and len(back) < len(g):
            hid = set(back); keep = [f for f in g if f not in hid]; key = {f: 0 for f in range(n)} if False else np.zeros(n, 'i4'); todo += pieces(back, key); parts = pieces(keep, key)
            if len(parts) > 1: todo += parts; continue
            g = keep; q = T[g][:, :, [a, b]] * [sx, sy]
    seen = np.average(see[g].max(1), weights=area[g] + 1e-12); k = 1. if seen > .3 else .4      # 어디서도 안 보이는 안쪽은 작게
    uv[g] = (q - q.reshape(-1, 2).min(0)) / big * k + [count % 97 * 2.5, count // 97 * 2.5]; chart[g] = count; count += 1
if not me.uv_layers: me.uv_layers.new(name='UV')
me.uv_layers[0].data.foreach_set('uv', uv.reshape(-1).astype('f4'))
old.select_set(False); new.select_set(True); bpy.context.view_layer.objects.active = new
bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.uv.select_all(action='SELECT')
bpy.ops.uv.pack_islands(rotate=True, scale=True, margin_method='FRACTION', margin=.0016, shape_method='CONCAVE'); bpy.ops.object.mode_set(mode='OBJECT')
U = np.empty(nl * 2, 'f4'); me.uv_layers[0].data.foreach_get('uv', U); U = U.reshape(-1, 3, 2); use = np.abs(np.cross(U[:, 1] - U[:, 0], U[:, 2] - U[:, 0])).sum() / 2; print('form', os.path.basename(OUT), n, '면', count, '조각, 채운 자리', round(float(use) * 100), '%', flush=True)
# 지금의 색·그늘·요철을 새로 펼친 자리로 옮김
scene.render.engine = 'CYCLES'; scene.cycles.samples = 4; scene.cycles.device = 'CPU'; b = scene.render.bake; b.use_selected_to_active = True; b.cage_extrusion = big * .002; b.max_ray_distance = big * .005; b.margin = 10; b.use_clear = True
mo = old.data.materials[0]; tr = mo.node_tree; bsdf = next(x for x in tr.nodes if x.type == 'BSDF_PRINCIPLED'); end = next(x for x in tr.nodes if x.type == 'OUTPUT_MATERIAL').inputs['Surface']; whole = end.links[0].from_socket
mn = bpy.data.materials.new('새 겉면'); mn.use_nodes = True; new.data.materials.clear(); new.data.materials.append(mn); tn = mn.node_tree; glow = tr.nodes.new('ShaderNodeEmission'); link = tr.links.new
def bake(kind, title, source=None):
    im = bpy.data.images.new(title, SIDE if kind == 'color' else 1024, SIDE if kind == 'color' else 1024); im.colorspace_settings.name = 'sRGB' if kind == 'color' else 'Non-Color'; nd = tn.nodes.new('ShaderNodeTexImage'); nd.image = im; tn.nodes.active = nd
    if source is not None: link(source, glow.inputs['Color']); link(glow.outputs[0], end)
    else: link(whole, end)
    old.select_set(True); new.select_set(True); bpy.context.view_layer.objects.active = new; bpy.ops.object.bake(type='NORMAL' if source is None else 'EMIT'); return im, nd
import time; t0 = time.time(); print('form 시간: 펼치기까지', round(time.process_time(), 1), flush=True); scene.cycles.samples = 1; BUMP = set('subf sub2 sub3 sub4 wreck rock spire gate statue whale levi skull'.split())      # 요철 그림을 쓰는 것
FLOAT = set('nautilus octo heart crown dumbo gulper bell clam'.split())      # 떠 있거나 뒤집히는 것은 바닥 그늘 없이
im = bpy.data.images.new('ao', 1024, 1024); im.colorspace_settings.name = 'Non-Color'; nd = tn.nodes.new('ShaderNodeTexImage'); nd.image = im; tn.nodes.active = nd; b.use_selected_to_active = False; scene.cycles.samples = 40; scene.world = bpy.data.worlds.new('ao'); scene.world.light_settings.distance = big * .22
if os.path.basename(OUT)[2:] not in FLOAT: bpy.ops.mesh.primitive_plane_add(size=big * 4, location=(0, 0, float(P[:, 2].min()) - big * .002)); floor = bpy.context.object
old.hide_render = True; bpy.ops.object.select_all(action='DESELECT'); new.select_set(True); bpy.context.view_layer.objects.active = new; bpy.ops.object.bake(type='AO'); im.file_format = 'PNG'; im.save(filepath=OUT + '_ao.png')
if 'floor' in globals(): bpy.data.objects.remove(floor)
if bsdf.inputs['Normal'].links and os.path.basename(OUT)[2:] in BUMP: i3, _ = bake('bump', 'bump'); i3.file_format = 'PNG'; i3.save(filepath=OUT + '_n.png')
bpy.data.objects.remove(old); new.select_set(True); bpy.context.view_layer.objects.active = new; bpy.ops.export_scene.gltf(filepath=OUT + '.glb', use_selection=True, export_image_format='JPEG'); print('form 끝', round(time.time() - t0, 1), '초', flush=True)
