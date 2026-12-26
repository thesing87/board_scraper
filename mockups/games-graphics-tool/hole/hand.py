"""hand.mjs가 적은 모양에 로컬 AI 그림을 입혀 게임용 모델 하나로 구움 (물건 하나에 그림 석 장). 다른 물건과 같은 도구를 쓰도록, 로컬 AI가 만든 것처럼 그림을 찍은 방향으로 비스듬히 놓음
blender -b --factory-startup --python-exit-code 3 -t 8 -P hand.py -- plate,pool      → output/art_hole_ai/fix/<이름>/<이름>.glb 와 glb/<이름>.glb. 입힐 그림은 hand/의 webp (로컬 AI가 그림)"""
import json, math, os, re, sys
import bpy, numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); W = os.path.abspath(HERE + '/../../../output/art_hole_ai'); sys.path.insert(0, HERE); import order
NAMES = sys.argv[sys.argv.index('--') + 1].split(','); SIDE, WIDE = 1024, {'tv': 2.0, 'plate': 1.5, 'pool': 1.3}


def spin(yaw, pitch):
    c, s = math.cos, math.sin; return np.array([[c(yaw), 0, s(yaw)], [0, 1, 0], [-s(yaw), 0, c(yaw)]]) @ np.array([[1, 0, 0], [0, c(pitch), -s(pitch)], [0, s(pitch), c(pitch)]])


def mesh(name, P, N, I, C=None, S=None, Q=None):
    m = bpy.data.meshes.new(name); m.from_pydata(P.tolist(), [], I.reshape(-1, 3).tolist()); m.validate(); m.normals_split_custom_set_from_vertices(N.tolist())
    for k, v in (('C', C), ('S', S), ('Q', Q)):
        if v is not None: a = m.attributes.new(k, 'FLOAT_COLOR', 'POINT'); a.data.foreach_set('color', np.c_[v, np.ones(len(v))].astype('f4').ravel())
    o = bpy.data.objects.new(name, m); bpy.context.scene.collection.objects.link(o); return o


def paint(name):
    """자세한 모양의 재질. S = 거칠기, 쇠붙이, 그림을 입힐 곳(7 화면, 8 물, 9 접시). Q = 위에서 본 그림 자리"""
    M = bpy.data.materials.new(name); M.use_nodes = True; T = M.node_tree; N, L = T.nodes, T.links; N.clear(); out = N.new('ShaderNodeOutputMaterial'); em = N.new('ShaderNodeEmission'); bs = N.new('ShaderNodeBsdfPrincipled')
    def att(k): a = N.new('ShaderNodeAttribute'); a.attribute_name = k; return a.outputs['Color']
    sp = N.new('ShaderNodeSeparateColor'); L.new(att('S'), sp.inputs[0]); col, nor = att('C'), None; f = {'plate': 'plate_top', 'pool': 'water', 'tv': 'tv_screen'}[name]; im = N.new('ShaderNodeTexImage'); im.image = bpy.data.images.load(f'{HERE}/hand/{f}.webp'); im.extension = 'MIRROR' if name == 'pool' else 'EXTEND'; L.new(att('Q'), im.inputs['Vector'])
    mx = N.new('ShaderNodeMix'); mx.data_type = 'RGBA'; L.new(sp.outputs[2], mx.inputs['Factor']); L.new(col, mx.inputs['A']); L.new(im.outputs['Color'], mx.inputs['B']); mul = N.new('ShaderNodeMix'); mul.data_type = 'RGBA'; mul.blend_type = 'MULTIPLY'; mul.inputs['Factor'].default_value = 0; L.new(mx.outputs['Result'], mul.inputs['A']); col = mul.outputs['Result']
    if name == 'pool':
        bw = N.new('ShaderNodeRGBToBW'); L.new(im.outputs['Color'], bw.inputs[0]); h = N.new('ShaderNodeMath'); h.operation = 'MULTIPLY'; L.new(bw.outputs[0], h.inputs[0]); L.new(sp.outputs[2], h.inputs[1]); b = N.new('ShaderNodeBump'); b.inputs['Distance'].default_value = .012; b.inputs['Strength'].default_value = .6; L.new(h.outputs[0], b.inputs['Height']); L.new(b.outputs[0], bs.inputs['Normal'])
    cm = N.new('ShaderNodeCombineColor'); cm.inputs[0].default_value = 1; L.new(sp.outputs[0], cm.inputs[1]); L.new(sp.outputs[1], cm.inputs[2])
    def use(k): L.new(em.outputs[0] if k != 'n' else bs.outputs[0], out.inputs[0]); k != 'n' and L.new(col if k == 'c' else cm.outputs[0], em.inputs[0])
    return M, use


for name in NAMES:
    bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene; sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = 16; sc.render.bake.margin = 12
    d = json.load(open(f'{W}/hand/{name}.json')); A = {k: np.array(d[k], float) for k in 'PNCS'}; P, N, C, S = A['P'].reshape(-1, 3), A['N'].reshape(-1, 3), A['C'].reshape(-1, 3), A['S'].reshape(-1, 4)
    v = order.view(name); R = spin(*v).T; flip = lambda a: np.c_[a[:, 0], -a[:, 2], a[:, 1]]; put = lambda a: flip(a @ R.T)      # 바로 선 것 → 그림을 찍은 자세 → 블렌더(z가 위)
    kind = S[:, 2]; mark = np.where(kind == 8, .85, 0.)
    if name == 'plate':                                    # 맨 위 접시의 윗면만: 가장자리가 그림 속 접시의 가장자리에 오게
        on = kind == 9; mark = np.where(on & (N[:, 1] > .15), 1., 0.); px = np.array(bpy.data.images.load(f'{HERE}/hand/plate_top.webp').pixels[:], 'f4').reshape(1024, 1024, 4)[::1, :, :3]; ink = px.min(-1) < .86; ys, xs = np.where(ink); box = [np.percentile(xs, .05), np.percentile(xs, 99.95), np.percentile(ys, .05), np.percentile(ys, 99.95)]; print('그림 속 접시', [round(float(b)) for b in box], flush=True)
        mid = (P[on].min(0) + P[on].max(0)) / 2; r = np.ptp(P[on][:, [0, 2]], 0) / 2 * 1.0; Q = np.c_[((box[0] + box[1]) / 2 + (P[:, 0] - mid[0]) / r[0] * (box[1] - box[0]) / 2 * .985) / 1024, ((box[2] + box[3]) / 2 - (P[:, 2] - mid[2]) / r[1] * (box[3] - box[2]) / 2 * .985) / 1024, P[:, 1] * 0]
    elif name == 'tv':
        on = kind == 7; mark = np.where(on, 1., 0.); im = bpy.data.images.load(f'{HERE}/hand/tv_screen.webp'); lo, hi = P[on].min(0), P[on].max(0); w = hi[0] - lo[0]; Q = np.c_[(P[:, 0] - lo[0]) / w, .5 + (P[:, 1] - (lo[1] + hi[1]) / 2) / w * im.size[0] / im.size[1], P[:, 1] * 0]
    else: Q = np.c_[P[:, 0] * .62 + .5, -P[:, 2] * .62 + .5, P[:, 1] * 0]
    I = np.array(d['L']); use, back = np.unique(I, return_inverse=True); low = mesh(name, put(P[use]), put(N[use]), back, C[use], np.c_[S[:, 0], S[:, 1], mark][use], Q[use])      # 남긴 꼭짓점은 자세한 모양의 것 그대로라 옮겨 굽지 않고 제자리에서 구움 (옮기면 얇은 테두리에 검은 점이 생김)
    M, wear = paint(name); low.data.materials.append(M); bpy.ops.object.select_all(action='DESELECT'); low.select_set(True); bpy.context.view_layer.objects.active = low
    bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.uv.smart_project(angle_limit=math.radians(62), island_margin=.003, area_weight=.3); bpy.ops.object.mode_set(mode='OBJECT'); uv, tag = low.data.uv_layers.active.data, low.data.attributes['S'].data      # 그림이 들어가는 면에는 자리를 더 넓게
    for f in low.data.polygons:
        if all(tag[v].color[2] > .5 for v in f.vertices):
            for l in f.loop_indices: uv[l].uv *= WIDE.get(name, 1)
    bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.uv.select_all(action='SELECT'); bpy.ops.uv.pack_islands(margin=.003); bpy.ops.object.mode_set(mode='OBJECT')
    F = bpy.data.materials.new(name); F.use_nodes = True; T = F.node_tree; bs = T.nodes['Principled BSDF']; pics = {}
    for k in 'cmn':
        im = bpy.data.images.new(f'{name}_{k}', SIDE, SIDE, float_buffer=False); im.colorspace_settings.name = 'sRGB' if k == 'c' else 'Non-Color'; t = T.nodes.new('ShaderNodeTexImage'); t.image = im; pics[k] = t; o = M.node_tree.nodes.new('ShaderNodeTexImage'); o.image = im; M.node_tree.nodes.active = o; wear(k)
        bpy.ops.object.bake(type='NORMAL' if k == 'n' else 'EMIT', margin=12); im.pack()
    T.links.new(pics['c'].outputs[0], bs.inputs['Base Color']); s = T.nodes.new('ShaderNodeSeparateColor'); T.links.new(pics['m'].outputs[0], s.inputs[0]); T.links.new(s.outputs[1], bs.inputs['Roughness']); T.links.new(s.outputs[2], bs.inputs['Metallic']); nm = T.nodes.new('ShaderNodeNormalMap'); T.links.new(pics['n'].outputs[0], nm.inputs['Color']); T.links.new(nm.outputs[0], bs.inputs['Normal'])
    low.data.materials[0] = F; os.makedirs(f'{W}/fix/{name}', exist_ok=True)
    for f in (f'{W}/fix/{name}/{name}.glb', f'{W}/glb/{name}.glb'): bpy.ops.export_scene.gltf(filepath=f, use_selection=True, export_animations=False, export_vertex_color='NONE')
    print('만듦', name, len(low.data.polygons), '면', os.path.getsize(f) >> 10, 'KB', flush=True)
