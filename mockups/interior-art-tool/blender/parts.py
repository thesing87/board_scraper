"""서랍장 부품: 서랍 앞판(테두리 폭은 그대로 두고 가운데만 늘리게 눈금을 넣음)·손잡이·다리·발굽. 틈새 그늘은 꼭짓점 색으로 구움.
blender -b --factory-startup --python-exit-code 3 -P parts.py -- <나올 glb>   (앱에서는 interior-art.js의 parts()가 읽음)"""
import math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import numpy as np
import kit as K
from kit import rlat, lathe, sweep, rot

W, H, B = .40, .22, .034   # 본디 앞판 크기와 테두리 폭. 앱의 cap(0.07)보다 안쪽에 모든 눈금이 있어야 함
out = sys.argv[sys.argv.index('--') + 1]; s = K.start(8); m = K.plain('m', '#ffffff', .6)


def grid(size, at):
    """테두리 안쪽 판: 가장자리 가까이에 눈금을 촘촘히 두어 그늘이 부드럽게 번지게"""
    iw, ih = size; e = [0, .003, .010, .033]; ax = [-iw / 2 + v for v in e] + [iw / 2 - v for v in e[::-1]]; az = [-ih / 2 + v for v in e] + [ih / 2 - v for v in e[::-1]]
    V = [(x + at[0], at[1], z + at[2]) for z in az for x in ax]; n = len(ax); F = [[j * n + i, j * n + i + 1, (j + 1) * n + i + 1, (j + 1) * n + i] for j in range(len(az) - 1) for i in range(n - 1)]
    o = K.mesh('판', V, F, m); K.HARD.append(o); return o


# 앞판: 앞면 y = 0 이 가장 튀어나온 곳, 뒤로 0.02
grid((W - 2 * B + .002, H - 2 * B + .002), (0, .0075, 0))
for x in (-1, 1): rlat(f'세로테{x}', (B, .020, H), (x * (W / 2 - B / 2), .010, 0), .0026, 1, (1, 1, [-.036, .036]), m, 'z')
for z in (-1, 1): rlat(f'가로테{z}', (W - 2 * B, .020, B), (0, .010, z * (H / 2 - B / 2)), .0026, 1, ([-.160, -.126, .126, .160], 1, 1), m, 'x')
front = K.join(K.HARD[:], 'front'); K.HARD.clear()
# 보이지 않는 뒷면은 버림
import bmesh
b = bmesh.new(); b.from_mesh(front.data); bmesh.ops.delete(b, geom=[f for f in b.faces if f.normal.y > .9 or (abs(f.normal.x) > .9 and abs(abs(f.calc_center_median().x) - (W / 2 - B)) < 1e-4 and abs(f.calc_center_median().z) > H / 2 - B)], context='FACES'); b.to_mesh(front.data); b.free()
knob = lathe('knob', [(0, .030), (.0088, .0292), (.0132, .0245), (.0122, .0185), (.0062, .0135), (.0056, .005), (.0098, .001), (.0098, 0)][::-1], (0, 0, 0), 16, m, rot('X', 90)); K.HARD.clear()
# 다리: 위(붙는 곳)가 원점, 오른쪽 앞으로 벌어짐. 높이 0.13
leg = sweep('leg', [(.022, -.018, -.112, .0125, .0125), (.008, -.007, -.05, .0175, .0175), (0, 0, .004, .021, .021)], 4, 12, m); foot = sweep('foot', [(.0262, -.0213, -.1272, .0115, .0115), (.0215, -.0175, -.109, .0132, .0132)], 1, 12, m, cap=.12)
P = [front, knob, leg, foot]
for o in P: K.weighted(o)
# 그늘 굽기: 위아래 서랍·옆판·속을 세워 두고 앞판만 꼭짓점 색으로
rlat('위', (W, .020, H), (0, .010, H + .005), .003, 1, (1, 1, 1), m); rlat('아래', (W, .020, H), (0, .010, -H - .005), .003, 1, (1, 1, 1), m); rlat('속', (W + .1, .02, 3 * H), (0, .036, 0), .002, 1, (1, 1, 1), m)
for x in (-1, 1): rlat(f'옆{x}', (.022, .06, 3 * H), (x * (W / 2 + .015), .028, 0), .003, 1, (1, 1, 1), m)
for o in P: a = o.data.color_attributes.new('ao', 'BYTE_COLOR', 'CORNER'); a.data.foreach_set('color', np.ones(len(o.data.loops) * 4, np.float32)); o.data.color_attributes.active_color = a
for o in P[1:]: o.hide_render = True
s.world.light_settings.distance = .12; s.cycles.samples = 256; s.render.bake.target = 'VERTEX_COLORS'; s.render.bake.use_selected_to_active = False; K.only(front); bpy.ops.object.bake(type='AO')
a = front.data.color_attributes['ao']; v = np.empty(len(a.data) * 4, np.float32); a.data.foreach_get('color', v); v = v.reshape(-1, 4); print('[kit] 그늘', v[:, 0].min(), v[:, 0].mean(), v[:, 0].max())
# 모서리마다 따로 구운 값을 꼭짓점·법선별로 고르게 (얼룩 방지) 하고, 너무 검지 않게
vi = np.empty(len(front.data.loops), np.int32); front.data.loops.foreach_get('vertex_index', vi); no = np.empty(len(front.data.loops) * 3, np.float32); front.data.loops.foreach_get('normal', no) if False else None
avg = np.zeros(len(front.data.vertices)); cnt = np.zeros(len(front.data.vertices)); np.add.at(avg, vi, v[:, 0]); np.add.at(cnt, vi, 1); avg /= np.maximum(cnt, 1); co = np.array([p.co for p in front.data.vertices])
for i, (x, y, z) in enumerate(co):   # 가로테가 세로테에 맞닿은 끝은 가려져 0으로 구워짐 → 바로 옆 눈금의 8할로 (이음매가 가늘게 보임)
    if abs(z) > H / 2 - B - 1e-4 and W / 2 - B - .003 < abs(x) < W / 2 - B + 1e-5:
        k = np.argmin(np.linalg.norm((co - (np.sign(x) * .160, y, z)) * (1, 1, 1), axis=1)); avg[i] = avg[k] * .8
v[:, :3] = (.10 + .90 * np.clip((avg[vi] / np.percentile(avg, 97)), 0, 1) ** 1.15)[:, None]; v[:, 3] = 1; a.data.foreach_set('color', v.ravel())
for o in P:
    o.data.materials.clear(); o.hide_render = False
    for n in [x.name for x in o.data.attributes if x.name == 'gp']: o.data.attributes.remove(o.data.attributes[n])
    while o.data.uv_layers: o.data.uv_layers.remove(o.data.uv_layers[0])
for x in (leg, foot, knob): x.data.color_attributes.remove(x.data.color_attributes['ao'])
K.only(*P); bpy.ops.export_scene.gltf(filepath=out, use_selection=True, export_materials='NONE', export_animations=False, export_texcoords=False, export_vertex_color='ACTIVE', export_active_vertex_color_when_no_material=True, export_all_vertex_colors=False)
bpy.ops.wm.save_as_mainfile(filepath=out[:-4] + '.blend', compress=True)
for o in P: o.data.calc_loop_triangles(); print('[kit]', o.name, len(o.data.loop_triangles), '면', [round(d, 4) for d in o.dimensions])
print('[kit] 끝', os.path.getsize(out) // 1024, 'KB')
