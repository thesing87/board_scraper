"""바퀴를 처음부터: blender -b --factory-startup --python-exit-code 3 -P mend/wheel.py → mend/w-sport.json, w-classic.json, 확인용 glb
축이 x(바깥쪽 +x), 반지름 1, 폭 1(-.5~.5). 묶음 셋: 0 고무, 1 휠(차마다 다른 색), 2 번쩍이는 쇠"""
import base64, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); sys.argv = ['x', '--']
import numpy as np
from mend import *
pi = math.pi
def slots(o):
    """합쳐도 묶음이 남게 재질 셋을 끼워 둠"""
    o.data.materials.clear(); [o.data.materials.append(bpy.data.materials.get(n) or bpy.data.materials.new(n)) for n in ('고무', '휠', '쇠')]
def spin(prof, n, mat, notch=None):
    """옆모습 [(x, 반지름)]을 x축으로 돌림. notch(칸, 점 번호) → 반지름에 곱할 값"""
    b = bmesh.new(); V = [[b.verts.new((x, C(2 * pi * j / n) * r * (notch(j, i) if notch else 1), S(2 * pi * j / n) * r * (notch(j, i) if notch else 1))) for j in range(n)] if r > 1e-6 else [b.verts.new((x, 0, 0))] for i, (x, r) in enumerate(prof)]
    for A, B in zip(V, V[1:]):
        for j in range(n): q = list(dict.fromkeys([A[j % len(A)], A[(j + 1) % len(A)], B[(j + 1) % len(B)], B[j % len(B)]])); len(q) > 2 and b.faces.new(q)
    bmesh.ops.recalc_face_normals(b, faces=b.faces); me = bpy.data.meshes.new('g'); b.to_mesh(me); b.free(); o = bpy.data.objects.new('g', me); bpy.context.scene.collection.objects.link(o); slots(o); [setattr(f, 'material_index', mat) for f in me.polygons]; return o
def paint(o, mat): slots(o); [setattr(f, 'material_index', mat) for f in o.data.polygons]; return o
def tyre():
    """고무: 둥근 어깨, 가운데 홈 둘, 어깨의 가로 홈"""
    prof = [(-.36, .70), (-.48, .78), (-.50, .87), (-.45, .965), (-.36, .995), (-.17, 1.), (-.15, .955), (-.09, .955), (-.07, 1.), (.07, 1.), (.09, .955), (.15, .955), (.17, 1.), (.36, .995), (.45, .965), (.50, .87), (.48, .78), (.36, .70)]
    return spin(prof, 44, 0, lambda j, i: .975 if i in (3, 14) and j % 2 else 1)
def sport():
    fresh(); out = [tyre()]; out.append(spin([(.36, .70), (.44, .745), (.455, .725), (.44, .69), (.30, .655), (.02, .63)], 40, 1)); out.append(spin([(.03, .66), (.02, 0)], 20, 0)); out.append(spin([(-.36, .71), (-.34, 0)], 20, 0))
    for i in range(5):                                                 # 가운데가 오목한 살 다섯
        a = 2 * pi * i / 5; b = bmesh.new(); rows = []
        for r, w, x, t in ((.12, .115, .325, .10), (.30, .088, .335, .085), (.50, .098, .365, .075), (.68, .135, .405, .07)):
            u, v = Vector((0, C(a), S(a))), Vector((0, -S(a), C(a))); X = Vector((1, 0, 0)); c = u * r; rows.append([b.verts.new(c + v * y + X * z) for y, z in ((-w, x - t), (-w, x - .018), (-w * .72, x), (-w * .34, x), (-w * .22, x - .03), (w * .22, x - .03), (w * .34, x), (w * .72, x), (w, x - .018), (w, x - t))])
        for A, B in zip(rows, rows[1:]): [b.faces.new((A[j], A[j + 1], B[j + 1], B[j])) for j in range(9)]
        bmesh.ops.recalc_face_normals(b, faces=b.faces); me = bpy.data.meshes.new('살'); b.to_mesh(me); b.free(); o = bpy.data.objects.new('살', me); bpy.context.scene.collection.objects.link(o); paint(o, 1); p, f = arr(o)
        if (np.cross(p[f[:, 1]] - p[f[:, 0]], p[f[:, 2]] - p[f[:, 0]])[:, 0]).sum() < 0: bm(o, lambda b: bmesh.ops.reverse_faces(b, faces=b.faces))
        out.append(o); a += pi / 5; out.append(paint(cyl(.026, .05, 6, (.345, C(a) * .165, S(a) * .165), (0, pi / 2, 0)), 2))
    out.append(spin([(.20, .235), (.325, .225), (.345, .20), (.345, .125), (.365, .115), (.385, .085), (.39, 0)], 20, 1)); return finish(out, 'w-sport')
def classic():
    fresh(); out = [tyre()]; out.append(spin([(.36, .70), (.43, .74), (.445, .715), (.42, .68), (.33, .65), (.27, .60), (.26, .52), (.31, .45), (.34, .42)], 40, 1)); out.append(spin([(-.36, .71), (-.34, 0)], 20, 0))
    out.append(spin([(.31, .455), (.355, .44), (.375, .40), (.385, .33), (.42, .25), (.445, .13), (.45, 0)], 32, 2))      # 볼록한 휠캡
    for i in range(10): a = 2 * pi * i / 10; q = cyl(.042, .012, 10, (.268, C(a) * .56, S(a) * .56), (0, pi / 2, 0)); out.append(paint(q, 0))      # 숨구멍
    return finish(out, 'w-classic')
def finish(out, name):
    [crisp(o, 38) for o in out]; o = join(out); mats = [('고무', (.02, .02, .022)), ('휠', (.75, .77, .8)), ('쇠', (.9, .9, .92))]
    for n, c in mats: m = bpy.data.materials[n]; m.use_nodes = True; m.diffuse_color = (*c, 1); m.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (*c, 1)
    only(o); bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.mesh.quads_convert_to_tris(); bpy.ops.object.mode_set(mode='OBJECT'); me = o.data; me.calc_loop_triangles(); T = me.loop_triangles; cn = np.empty(len(me.loops) * 3, 'f4'); me.corner_normals.foreach_get('vector', cn); cn = cn.reshape(-1, 3); vi = np.array([l.vertex_index for l in me.loops]); co = np.array([v.co for v in me.vertices]); mi = np.array([t.material_index for t in T]); L = np.array([t.loops for t in T]); order = np.argsort(mi, kind='stable'); L = L[order]; key = np.concatenate([co[vi[L.ravel()]].round(5), cn[L.ravel()].round(3)], 1); u, inv = np.unique(key, axis=0, return_inverse=True); inv = inv.ravel(); p, n = u[:, :3], u[:, 3:]; g = lambda v: np.stack([v[:, 0], v[:, 2], -v[:, 1]], 1); n = n / np.linalg.norm(n, axis=1, keepdims=True); b64 = lambda a: base64.b64encode(a.tobytes()).decode(); k = np.bincount(mi, minlength=3) * 3
    json.dump(dict(groups=k.tolist(), p=b64((g(p) * 32000).round().astype('<i2')), n=b64((g(n) * 127).round().astype('i1')), i=b64(inv.astype('<u2'))), open(f'{HERE}/{name}.json', 'w'), separators=(',', ':')); bpy.ops.export_scene.gltf(filepath=f'{HERE}/{name}.glb', use_selection=True); print('wheel', name, len(L), '면', k.tolist(), np.abs(p).max(0).round(3), os.path.getsize(f'{HERE}/{name}.json') // 1024, 'KB', flush=True)
sport(); classic()
import bpy as _b; _b.ops.wm.read_factory_settings(use_empty=True); s = _b.context.scene; s.render.engine = 'BLENDER_WORKBENCH'; s.display.shading.color_type = 'MATERIAL'; s.display.shading.light = 'STUDIO'; s.display.shading.show_cavity = True; w9 = _b.data.worlds.new('w'); s.world = w9; s.display.shading.background_type = 'VIEWPORT'; s.display.shading.background_color = (.62, .68, .78); s.view_settings.view_transform = 'Standard'; s.render.resolution_x, s.render.resolution_y = 1400, 700
for i, n in enumerate(('w-sport', 'w-classic')):
    before = set(s.objects); _b.ops.import_scene.gltf(filepath=f'{HERE}/{n}.glb')
    for m in _b.data.materials: m.diffuse_color = {'고': (.05, .05, .055, 1), '휠': (.55, .57, .6, 1), '쇠': (.85, .85, .88, 1)}.get(m.name[0], (1, 0, 0, 1))
    for o in set(s.objects) - before: o.matrix_world = Matrix.Translation((i * 2.6 - 1.3, 0, 0)) @ Matrix.Rotation(math.radians(-62), 4, 'Z') @ o.matrix_world
cam = _b.data.objects.new('c', _b.data.cameras.new('c')); cam.data.type = 'ORTHO'; cam.data.ortho_scale = 5.4; s.collection.objects.link(cam); s.camera = cam; cam.location = (.3, -20, 0); cam.rotation_euler = (pi / 2, 0, 0); s.render.filepath = HERE + '/wheels.png'; _b.ops.render.render(write_still=True)
