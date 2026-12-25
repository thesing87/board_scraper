"""3D 수정 도구에서 블렌더 안에서 도는 부분. fix.py가 부름 (직접 부르지 않음)
blender -b --factory-startup --python-exit-code 3 -P mesh_blender.py -- <설정 JSON 파일>
설정의 job이 mend면 진단하고 고친 것 몇 가지를 만들고, shoot이면 그림을 입혀 GLB로 묶고 사진을 찍음"""
import json
import math
import os
import sys
import time

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

# 상자(box.py) 안에서는 '나만 쓰기'(0o700)로 만든 임시 폴더에 들어가지 못해 무늬가 든 GLB를 저장하다 멈춤: 보통 폴더로 만듦
_mkdir = os.mkdir
os.mkdir = lambda path, mode=0o777, **more: _mkdir(path, **more)

with open(sys.argv[-1], encoding='utf-8') as f:
    O = json.load(f)
OUT, T0 = O['out'], time.time()
MIDDLE = 60000      # 진단과 고치기는 이만큼 줄인 것에서 함 (원본 70만 면은 광선을 쏘기에 느림)
BAKE = 1024


def say(*a):
    print('[b]', round(time.time() - T0, 1), *a, flush=True)


def only(*objs):
    for o in bpy.context.scene.objects:
        o.select_set(False)
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]


def modify(obj, kind, **values):
    only(obj)
    m = obj.modifiers.new('m', kind)
    for k, v in values.items():
        setattr(m, k, v)
    bpy.ops.object.modifier_apply(modifier='m')


def twin(obj):
    new = obj.copy()
    new.data = obj.data.copy()
    bpy.context.scene.collection.objects.link(new)
    return new


def bring(path):
    """GLB를 불러 한 덩어리로 (자세와 크기는 파일 그대로)"""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    new = [o for o in bpy.data.objects if o not in before]
    parts = [o for o in new if o.type == 'MESH' and len(o.data.polygons) and o.name in bpy.context.scene.objects]
    if not parts:
        raise SystemExit('이 파일에는 고칠 모양이 없음')
    only(*parts)
    bpy.ops.object.make_single_user(object=True, obdata=True)
    bpy.ops.object.parent_clear(type='CLEAR_KEEP_TRANSFORM')
    bpy.ops.object.transform_apply()
    if len(parts) > 1:
        bpy.ops.object.join()
    obj = bpy.context.view_layer.objects.active
    for o in new:
        if o not in parts:
            bpy.data.objects.remove(o)
    return obj


# ---- 재질: 색·거칠기와 금속·보통 모습·안팎·방향을 바꿔 가며 내보냄 ----

def dress(obj, maps):
    """모양과 그림이 따로인 것(인테리어: 이름_c·_m·_n.webp)에 재질을 입힘. n은 앱의 셈법(y가 거꾸로)"""
    m = bpy.data.materials.new('skin')
    m.use_nodes = True
    t, skin = m.node_tree, next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')

    def pic(path, data=True):
        node = t.nodes.new('ShaderNodeTexImage')
        node.image = bpy.data.images.load(path)
        node.image.colorspace_settings.name = 'Non-Color' if data else 'sRGB'
        return node.outputs['Color']
    t.links.new(pic(maps['c'], False), skin.inputs['Base Color'])
    if maps.get('m'):
        split = t.nodes.new('ShaderNodeSeparateColor')
        t.links.new(pic(maps['m']), split.inputs[0])
        t.links.new(split.outputs['Green'], skin.inputs['Roughness'])
        t.links.new(split.outputs['Blue'], skin.inputs['Metallic'])
        split.name = 'split'
    if maps.get('n'):
        relief, color = t.nodes.new('ShaderNodeNormalMap'), pic(maps['n'])
        if maps.get('down'):
            curve = t.nodes.new('ShaderNodeSeparateColor')
            pack = t.nodes.new('ShaderNodeCombineColor')
            flip = t.nodes.new('ShaderNodeMath')
            flip.operation = 'SUBTRACT'
            flip.inputs[0].default_value = 1
            t.links.new(color, curve.inputs[0])
            t.links.new(curve.outputs[0], pack.inputs[0])
            t.links.new(curve.outputs[1], flip.inputs[1])
            t.links.new(flip.outputs[0], pack.inputs[1])
            t.links.new(curve.outputs[2], pack.inputs[2])
            color = pack.outputs[0]
        t.links.new(color, relief.inputs['Color'])
        t.links.new(relief.outputs['Normal'], skin.inputs['Normal'])
    m.use_backface_culling = True
    obj.data.materials.clear()
    obj.data.materials.append(m)
    obj.data.polygons.foreach_set('material_index', np.zeros(len(obj.data.polygons), 'i4'))


def switches(obj):
    """재질마다 내보낼 것을 바꾸는 스위치. 돌려준 함수에 color·orm·tint·normal·side·whole을 넣음"""
    if not obj.data.materials or not any(obj.data.materials):
        obj.data.materials.clear()
        obj.data.materials.append(bpy.data.materials.new('plain'))
    made = []
    for m in {m for m in obj.data.materials if m}:
        m.use_nodes = True
        t = m.node_tree
        end = next((n for n in t.nodes if n.type == 'OUTPUT_MATERIAL'), None) or t.nodes.new('ShaderNodeOutputMaterial')
        skin = next((n for n in t.nodes if n.type == 'BSDF_PRINCIPLED'), None)
        whole = end.inputs['Surface'].links[0].from_socket if end.inputs['Surface'].links else None
        if skin is None:
            skin = t.nodes.new('ShaderNodeBsdfPrincipled')
            image = next((n for n in t.nodes if n.type == 'TEX_IMAGE' and n.image), None)
            if image:
                t.links.new(image.outputs['Color'], skin.inputs['Base Color'])
            whole = whole or skin.outputs[0]

        def value(name, skin=skin, t=t):
            slot = skin.inputs[name]
            if slot.links:
                return slot.links[0].from_socket
            n = t.nodes.new('ShaderNodeRGB' if name == 'Base Color' else 'ShaderNodeValue')
            n.outputs[0].default_value = slot.default_value
            return n.outputs[0]
        pack, glow, geo = t.nodes.new('ShaderNodeCombineColor'), t.nodes.new('ShaderNodeEmission'), t.nodes.new('ShaderNodeNewGeometry')
        pack.inputs[0].default_value = 1
        t.links.new(value('Roughness'), pack.inputs[1])
        t.links.new(value('Metallic'), pack.inputs[2])
        half = t.nodes.new('ShaderNodeVectorMath')
        half.operation = 'MULTIPLY_ADD'
        half.inputs[1].default_value = half.inputs[2].default_value = (.5, .5, .5)
        t.links.new(skin.inputs['Normal'].links[0].from_socket if skin.inputs['Normal'].links else geo.outputs['Normal'], half.inputs[0])
        split = t.nodes.get('split')
        made.append((t, end, glow, whole, dict(color=value('Base Color'), orm=pack.outputs[0], normal=half.outputs[0], side=geo.outputs['Backfacing'],
                                               tint=split.outputs['Red'] if split else pack.outputs[0]), m, m.use_backface_culling))

    def turn(what):
        for t, end, glow, whole, sockets, m, cull in made:
            m.use_backface_culling = cull and what != 'side'
            if what == 'whole':
                t.links.new(whole, end.inputs['Surface'])
            else:
                t.links.new(sockets[what], glow.inputs['Color'])
                t.links.new(glow.outputs[0], end.inputs['Surface'])
    return turn


# ---- 재는 것 ----

class Shape:
    """면의 가운데·방향·넓이와 광선 쏘기"""

    def __init__(self, bm):
        bm.normal_update()
        bm.faces.ensure_lookup_table()
        bm.faces.index_update()
        bm.verts.ensure_lookup_table()
        bm.verts.index_update()
        self.bm, self.tree = bm, BVHTree.FromBMesh(bm)
        self.center = np.array([f.calc_center_median()[:] for f in bm.faces])
        self.normal = np.array([f.normal[:] for f in bm.faces])
        self.area = np.array([f.calc_area() for f in bm.faces])

    def pairs(self):
        return np.array([[f.index for f in e.link_faces] for e in self.bm.edges if len(e.link_faces) == 2]).reshape(-1, 2)

    def seen(self, size, rays=64):
        """점마다 바깥에서 얼마나 보이나 (0: 전혀, 1: 훤히)"""
        k = np.arange(rays) + .5
        up, turn = np.arccos(1 - 2 * k / rays), math.pi * (1 + 5 ** .5) * k
        around = [Vector(v) for v in np.c_[np.cos(turn) * np.sin(up), np.sin(turn) * np.sin(up), np.cos(up)]]
        out, cast = np.zeros(len(self.bm.verts)), self.tree.ray_cast
        for v in self.bm.verts:
            n, p = v.normal, v.co + v.normal * (.0012 * size)
            free = every = 0.
            for d in around:
                c = n.dot(d)
                if c > .08:
                    every += c
                    if cast(p, d)[0] is None:
                        free += c
            out[v.index] = free / every if every else 0
        for _ in range(3):
            out = np.array([.5 * out[v.index] + .5 * np.mean([out[e.other_vert(v).index] for e in v.link_edges] or [0]) for v in self.bm.verts])
        return np.array([np.mean([out[v.index] for v in f.verts]) for f in self.bm.faces])

    def walls(self, size):
        """면마다 벽의 두께(없으면 무한대)와, 고리·다리처럼 가는 막대인지"""
        thick, wire, cast = np.full(len(self.center), np.inf), np.zeros(len(self.center), bool), self.tree.ray_cast
        for i, (c, n) in enumerate(zip(self.center, self.normal)):
            c, n = Vector(c), Vector(n)
            t = cast(c - n * (1e-4 * size), -n, .05 * size)[3]
            if t is None:
                continue
            thick[i] = t
            if t < .025 * size:
                q, a = c - n * (t / 2), n.orthogonal().normalized()
                b, far, short = n.cross(a), 2 * t, 0
                for d in (a, (a + b) / 2 ** .5, b, (a - b) / 2 ** .5):
                    short += cast(q, d, far)[0] is not None and cast(q, -d, far)[0] is not None
                wire[i] = t > .0015 * size and short >= 3  # 축 쪽 말고는 어디로 가나 금방 벽
        return thick, wire


def islands(count, i, j):
    """이웃(i, j)끼리 이어진 것에 같은 번호"""
    r = np.arange(count)
    while True:
        q = r.copy()
        np.minimum.at(q, i, r[j])
        np.minimum.at(q, j, r[i])
        q = q[q]
        if (q == r).all():
            return r
        r = q


def layers(shape, seen, pairs, size):
    """겉(참)과 안쪽 겹(거짓): 훤히 보이는 곳과 전혀 안 보이는 곳에서 시작해, 꺾인 모서리를 넘지 않게 퍼뜨림.
    밑단 안쪽처럼 훤히 보여도 매끈하게 이어진 쪽을 따라감. 이웃과의 이어짐이 이기도록 시작 값은 약하게 둠 (켤레 기울기로 풂)"""
    n, count = shape.normal, len(shape.center)
    w = np.exp(-(1 - (n[pairs[:, 0]] * n[pairs[:, 1]]).sum(1)) / .08) + 1e-4
    i, j, w = np.r_[pairs[:, 0], pairs[:, 1]], np.r_[pairs[:, 1], pairs[:, 0]], np.r_[w, w]
    data, goal = np.where(seen > .62, .01, np.where(seen < .05, .01, 1e-5)), (seen > .3) * 1.
    for i_ in np.flatnonzero((seen >= .05) & (seen < .25)):  # 앞에 맞은편 벽이 있으면 안쪽일 것 (바짝 붙은 것은 소매와 몸통 사이라 모름)
        c, d = Vector(shape.center[i_]), Vector(n[i_])
        _, m, _, far = shape.tree.ray_cast(c + d * (1e-3 * size), d, .45 * size)
        if m is not None and far > .04 * size and m.dot(d) < -.3:
            data[i_], goal[i_] = .002, 0
    every = np.bincount(i, w, count) + data
    x = goal.copy()
    r = data * goal - (every * x - np.bincount(i, w * x[j], count))
    z = r / every
    p, rz = z.copy(), r @ z
    for _ in range(400):
        q = every * p - np.bincount(i, w * p[j], count)
        k = rz / (p @ q)
        x, r = x + k * p, r - k * q
        if np.abs(r).max() < 1e-7:
            break
        z = r / every
        rz, last = r @ z, rz
        p = z + rz / last * p
    out = x > .5
    same = out[pairs[:, 0]] == out[pairs[:, 1]]
    r = islands(count, pairs[same, 0], pairs[same, 1])
    return np.where(np.bincount(r, shape.area, count)[r] < .002 * shape.area.sum(), ~out, out)


def loops(edges):
    """모서리들을 이어진 고리끼리"""
    left, out = set(edges), []
    while left:
        stack, comp = [left.pop()], []
        while stack:
            e = stack.pop()
            comp.append(e)
            for v in e.verts:
                for g in v.link_edges:
                    if g in left:
                        left.remove(g)
                        stack.append(g)
        out.append(comp)
    return out


# ---- 원본을 고칠 것의 자세로 ----

def settle(high, mid, target, size):
    """원본을 고칠 것에 겹침: 도는 각도를 훑은 뒤 가까운 점끼리 맞춰 감. 어긋남(크기에 대한 비율)을 돌려줌"""
    bm = bmesh.new()
    bm.from_mesh(target.data)
    tree = BVHTree.FromBMesh(bm)
    goal = np.array([v.co[:] for v in bm.verts])
    bm.free()
    p = np.empty(len(mid.data.vertices) * 3, 'f4')
    mid.data.vertices.foreach_get('co', p)
    p = p.reshape(-1, 3).astype(float)
    p = p[np.random.default_rng(1).choice(len(p), min(len(p), 2500), False)]
    lo, hi = goal.min(0), goal.max(0)

    def near(q):
        got = [tree.find_nearest(Vector(v)) for v in q]
        return np.array([g[0][:] for g in got]), np.array([g[3] for g in got])

    def start(r):
        q = p @ r.T
        a, b = q.min(0), q.max(0)
        s = float(np.max(hi - lo) / np.max(b - a))
        return s, (lo + hi) / 2 - s * (a + b) / 2

    def turn(a, base):
        return np.array(Matrix.Rotation(math.radians(a), 3, 'Z')) @ base
    quarter = [np.array((Matrix.Rotation(math.radians(x), 3, 'X') @ Matrix.Rotation(math.radians(y), 3, 'Y'))) for x in (0, 90, 180, 270) for y in (0, 90, 270)]
    def follow(s, r, t, points, steps):
        """가까운 점끼리 맞추기를 되풀이"""
        for _ in range(steps):
            to, d = near(s * points @ r.T + t)
            ok = d <= np.quantile(d, .8)
            a, b = points[ok], to[ok]
            ca, cb = a.mean(0), b.mean(0)
            u, z, v = np.linalg.svd((b - cb).T @ (a - ca))
            flip = np.diag([1, 1, np.sign(np.linalg.det(u @ v))])
            r = u @ flip @ v
            s = float((z * np.diag(flip)).sum() / ((a - ca) ** 2).sum())
            t = cb - s * r @ ca
        return s, r, t, float(np.sqrt((near(s * points @ r.T + t)[1] ** 2).mean())) / size
    # 바로 선 자세부터, 안 맞으면 눕거나 뒤집힌 자세까지. 자세마다 좋은 각도 셋에서 출발해 끝까지 맞춰 보고 고름
    best = (0, 0, 0, 9)
    for bases in ([np.eye(3)], quarter):
        for base in bases:
            tried = []
            for a in range(0, 360, 10):
                r = turn(a, base)
                s, t = start(r)
                tried.append((float(np.sqrt((near(s * p[:200] @ r.T + t)[1] ** 2).mean())), a, s, r, t))
            picked = []
            for e, a, s, r, t in sorted(tried, key=lambda q: q[0]):
                if len(picked) < 3 and all(min(abs(a - q), 360 - abs(a - q)) > 25 for q in picked):
                    picked.append(a)
                    best = min(best, follow(s, r, t, p[:400], 14), key=lambda q: q[3])
        if best[3] < .006:
            break
    s, r, t, _ = follow(*best[:3], p, 20)
    m = Matrix.Identity(4)
    for i in range(3):
        for j in range(3):
            m[i][j] = s * r[i, j]
        m[i][3] = t[i]
    for o in (high, mid):
        o.data.transform(m)
        o.data.update()
    return float(np.sqrt((near(s * p @ r.T + t)[1] ** 2).mean())) / size


# ---- 고치기 1: 살짝 (면과 펼침을 그대로 두고 흠만) ----

def patch_uv(bm, faces):
    """새로 메운 면의 그림 자리: 이웃한 면의 자리를 씀. 서로 먼 자리면 한 점의 색만"""
    fresh = set(faces)
    for layer in bm.loops.layers.uv:
        for f in faces:
            spots = []
            for l in f.loops:
                other = next((k for k in l.vert.link_loops if k.face not in fresh), None)
                spots.append(other[layer].uv.copy() if other else None)
                if other:
                    f.material_index = other.face.material_index
            known = [s for s in spots if s is not None] or [Vector((0, 0))]
            wide = max((a - b).length for a in known for b in known)
            for l, s in zip(f.loops, spots):
                l[layer].uv = known[0] if wide > .06 or s is None else s


def plug(bm, loop):
    """열린 고리를 메우고 새 면들을 돌려줌 (못 메우면 빈 목록). 둘레의 면들이 보는 쪽을 보게 함"""
    old, around = set(bm.faces), {f for e in loop for f in e.link_faces}
    fresh = lambda: [f for f in bm.faces if f not in old]
    is_open = lambda: any(e.is_valid and e.is_boundary for e in loop)
    bmesh.ops.holes_fill(bm, edges=loop, sides=0)
    if is_open():                                          # 둘레가 서로 닿는 구멍은 다른 방법으로
        bmesh.ops.delete(bm, geom=fresh(), context='FACES_ONLY')
        bmesh.ops.triangle_fill(bm, edges=[e for e in loop if e.is_valid], use_beauty=True)
    if is_open():
        bmesh.ops.delete(bm, geom=fresh(), context='FACES_ONLY')
        return []
    got = bmesh.ops.triangulate(bm, faces=fresh(), ngon_method='BEAUTY')['faces']
    bm.normal_update()
    side = sum((f.normal for f in around if f.is_valid), Vector())
    bmesh.ops.reverse_faces(bm, faces=[f for f in got if f.normal.dot(side) < 0])
    return got


def light(obj, size, name):
    """점 잇기 → 떠다니는 조각 지우기 → 뒤집힌 덩어리 바로잡기 → 작은 구멍 메우기"""
    new, did = twin(obj), dict(floating=0, flipped=0, holes=0)
    bm = bmesh.new()
    bm.from_mesh(new.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=2e-5 * size)
    shape = Shape(bm)
    a, b = np.array([[e.link_faces[0].index, f.index] for e in bm.edges for f in e.link_faces[1:]]).reshape(-1, 2).T
    part = islands(len(bm.faces), a, b)
    area = np.bincount(part, shape.area, len(part))
    main, rng, drop = int(area.argmax()), np.random.default_rng(1), []
    rest = [f for f in bm.faces if area[part[f.index]] > .01 * area.sum()]
    body = BVHTree.FromPolygons([v.co[:] for v in bm.verts], [[v.index for v in f.verts] for f in rest]) if rest else None
    for k in np.unique(part):
        mine = np.flatnonzero(part == k)
        if k != main and area[k] < .0008 * area.sum() and body:
            gap = min(body.find_nearest(Vector(shape.center[i]))[3] or 0 for i in mine[:40])
            if gap > .008 * size:
                drop += [bm.faces[i] for i in mine]
                did['floating'] += 1
                continue
        out = back = 0
        for i in rng.choice(mine, min(len(mine), 60), False):
            c, n = Vector(shape.center[i]), Vector(shape.normal[i])
            out += shape.tree.ray_cast(c + n * (1e-3 * size), n)[0] is None
            back += shape.tree.ray_cast(c - n * (1e-3 * size), -n)[0] is None
        if back > 2 * out + 3:
            bmesh.ops.reverse_faces(bm, faces=[bm.faces[i] for i in mine])
            did['flipped'] += 1
    bmesh.ops.delete(bm, geom=drop, context='FACES')
    for loop in loops([e for e in bm.edges if e.is_boundary]):
        verts = [v for e in loop for v in e.verts]
        around = sum(e.calc_length() for e in loop)
        if len(loop) < 3 or around > .5 * size:            # 큰 것은 컵이나 꽃병의 아가리일 수 있어 그대로 둠
            did['left'] = did.get('left', 0) + (len(loop) > 2)
            continue
        got = plug(bm, loop)
        if got:
            patch_uv(bm, got)
            did['holes'] += 1
    bm.to_mesh(new.data)
    bm.free()
    changed = did['floating'] + did['flipped'] + did['holes'] > 0
    if changed:
        if did['flipped']:
            new.data.shade_smooth()
            new.data.set_sharp_from_angle(angle=math.radians(40))
        else:                                              # 원래의 매끈한 음영을 그대로 옮김
            modify(new, 'DATA_TRANSFER', object=obj, use_loop_data=True, data_types_loops={'CUSTOM_NORMAL'}, loop_mapping='POLYINTERP_NEAREST')
    save(new, name, not O.get('maps'))
    say('살짝', did, len(new.data.polygons))
    return dict(kind='light', faces=len(new.data.polygons), did=did, changed=changed)


def save(obj, name, materials):
    only(obj)
    bpy.ops.export_scene.gltf(filepath=f'{OUT}/{name}.glb', use_selection=True, export_animations=False, export_vertex_color='NONE',
                              export_materials='EXPORT' if materials else 'NONE', export_image_format=O.get('pictures', 'AUTO'))


# ---- 고치기 2: 다시 줄이기 (원본에서 새로 줄이고 그림을 다시 구움) ----

def survey(mid, size):
    """줄인 원본을 살펴 겉·안쪽 겹·가는 막대를 표시. 얇은 겹(옷)인지 속이 찬 것인지도 정함"""
    bm = bmesh.new()
    bm.from_mesh(mid.data)
    shape, seen = Shape(bm), None
    seen, pairs = shape.seen(size), shape.pairs()
    thick, wire = shape.walls(size)
    outer = layers(shape, seen, pairs, size)
    whole = shape.area.sum()
    inner = shape.area[~outer].sum() / whole
    peek = shape.area[~outer & (seen > .06)].sum() / whole
    thin = shape.area[thick < .035 * size].sum() / whole
    kind = O.get('kind') or ('cloth' if thin > .5 and inner > .2 and peek > .01 else 'solid')
    say('살핌', f'안쪽 {inner:.2f} 엿보임 {peek:.3f} 얇음 {thin:.2f} (두께 {np.median(thick) / size:.3f}) 막대 {wire.mean():.3f} → {kind}')
    return bm, shape, seen, outer, wire, dict(kind=kind, inner=round(float(inner), 3), thin=round(float(thin), 3))


def ready(mid, size, push):
    """다시 줄일 바탕: 안 보이는 속은 지우고, 옷이면 안감을 안으로 들여 겉으로 비쳐 나오지 않게 함"""
    bm, shape, seen, outer, wire, facts = survey(mid, size)
    mark = bm.faces.layers.int.new('mark')                 # 0 안쪽 겹, 1 겉, 2 가는 막대
    for f in bm.faces:
        f[mark] = 2 if wire[f.index] and outer[f.index] else int(outer[f.index])
    if facts['kind'] == 'solid':
        hidden = [f for f in bm.faces if not outer[f.index] and seen[f.index] < .002]
        share = sum(f.calc_area() for f in hidden) / shape.area.sum()
        facts['hidden'] = round(share, 3)
        if share > .01:
            bmesh.ops.delete(bm, geom=hidden, context='FACES')
        for f in bm.faces:
            f[mark] = max(1, f[mark])
    else:
        rim = [e for e in bm.edges if len(e.link_faces) == 2 and outer[e.link_faces[0].index] != outer[e.link_faces[1].index]]
        cut = [e for loop in loops(rim) if len(loop) <= 14 for e in loop]     # 겉과 안을 잇는 작은 굴
        kd = KDTree(max(1, 2 * len(cut)))
        for k, v in enumerate(v for e in cut for v in e.verts):
            kd.insert(v.co, k)
        kd.balance()
        move = {}
        for v in bm.verts:
            if v.link_faces and not any(f[mark] for f in v.link_faces):
                hit = shape.tree.ray_cast(v.co + v.normal * (.001 * size), v.normal)[3]
                gap = .06 * size if hit is None else hit
                if gap > .03 * size:                       # 앞이 바로 막힌 자리(여밈이 겹친 곳)는 그대로
                    move[v] = v.normal * min(push * size, .3 * gap)
        near = [f for f in bm.faces if cut and f[mark] and kd.find(f.calc_center_median())[2] < .008 * size]
        bmesh.ops.split_edges(bm, edges=cut)
        for v, d in move.items():
            if v.is_valid:
                v.co += d
        bmesh.ops.delete(bm, geom=near, context='FACES')
        old = set(bm.faces)
        bmesh.ops.holes_fill(bm, edges=[e for e in bm.edges if e.is_boundary and e.link_faces[0][mark]], sides=0)
        fill = [f for f in bm.faces if f not in old]
        for f in bmesh.ops.triangulate(bm, faces=fill, ngon_method='BEAUTY')['faces']:
            f[mark] = 1
        facts['tunnels'] = len(fill)
    new = twin(mid)
    bm.to_mesh(new.data)
    bm.free()
    return new, facts


def marks(mesh):
    out = np.empty(len(mesh.polygons), 'i4')
    mesh.attributes['mark'].data.foreach_get('value', out)
    return out


def thin_out(obj, which, goal):
    """표시가 which인 면만 goal개쯤으로 줄임"""
    d, on = obj.data, np.isin(marks(obj.data), which)
    if on.sum() <= goal:
        return
    d.vertices.foreach_set('select', np.zeros(len(d.vertices), bool))
    d.edges.foreach_set('select', np.zeros(len(d.edges), bool))
    d.polygons.foreach_set('select', on)
    only(obj)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.decimate(ratio=float(goal / on.sum()))
    bpy.ops.object.mode_set(mode='OBJECT')


def unpoke(obj, size):
    """겉으로 비쳐 나온 안쪽 면을 찾아 겉의 반대쪽으로 밀고, 줄이다 생긴 작은 구멍을 메움"""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    mark, count = bm.faces.layers.int['mark'], []
    for step in range(9):
        shape, bad = Shape(bm), {}
        for f in bm.faces:
            if not f[mark]:
                continue
            for w in ((.34, .33, .33), (.8, .1, .1), (.1, .8, .1), (.1, .1, .8)):
                p = sum((v.co * k for v, k in zip(f.verts, w)), Vector())
                hit = shape.tree.ray_cast(p + f.normal * (.012 * size), -f.normal, .0119 * size)[2]
                if hit is not None and not bm.faces[hit][mark] and bm.faces[hit].normal.dot(f.normal) < .3:
                    bad.setdefault(hit, f.normal.copy())
        count.append(len(bad))
        if not bad or step == 8:
            break
        for v, n in {v: n for i, n in bad.items() for v in bm.faces[i].verts}.items():
            if not any(f[mark] for f in v.link_faces):
                v.co -= n * (.004 * size)
    closed = 0
    for loop in loops([e for e in bm.edges if e.is_boundary]):
        if 2 < len(loop) and sum(e.calc_length() for e in loop) < .5 * size:
            tag = max(e.link_faces[0][mark] > 0 for e in loop)
            got = plug(bm, loop)
            closed += bool(got)
            for f in got:
                f[mark] = int(tag)
    bm.to_mesh(obj.data)
    bm.free()
    say('비쳐 나온 안쪽 면', count, '메운 구멍', closed)


def halves(high, mid):
    """원본을 겉과 안쪽 겹 둘로 나눠 보이게 (구울 때 안쪽 색이 겉에 묻지 않게)"""
    bm = bmesh.new()
    bm.from_mesh(mid.data)
    tag, tree = marks(mid.data) > 0, BVHTree.FromBMesh(bm)
    bm.free()
    at = np.empty(len(high.data.vertices) * 3, 'f4')
    high.data.vertices.foreach_get('co', at)
    side = np.array([tag[tree.find_nearest(p)[2]] for p in at.reshape(-1, 3).tolist()])
    out = []
    for on, name in ((True, 'outer'), (False, 'inner')):
        o = high if on else high.copy()
        if not on:
            bpy.context.scene.collection.objects.link(o)
        group = o.vertex_groups.get('겉') or o.vertex_groups.new(name='겉')
        if on:
            group.add(np.flatnonzero(side).tolist(), 1, 'REPLACE')
        m = o.modifiers.new('mask', 'MASK')
        m.vertex_group, m.invert_vertex_group = '겉', not on
        out.append(o)
    return out


def rebuild(base, sources, facts, size, faces, name):
    """줄이고, 펼치고, 원본에서 색·거칠기·요철과 그늘을 구움"""
    scene, low = bpy.context.scene, twin(base)
    scene.tool_settings.mesh_select_mode = (False, False, True)
    tags = marks(low.data)
    inner, wires = (tags == 0).any(), (tags == 2).sum()
    if inner:
        thin_out(low, [0], int(faces * .45))
    if wires:
        thin_out(low, [2], int(min(wires, max(faces * .12, min(faces * .25, wires * .1)))))
    kept = (marks(low.data) == 2).sum()
    thin_out(low, [0, 1], faces - kept)
    modify(low, 'TRIANGULATE')
    if inner:
        unpoke(low, size)
    low.data.shade_smooth()
    for u in list(low.data.uv_layers):
        low.data.uv_layers.remove(u)
    low.data.uv_layers.new(name='UVMap')
    only(low)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=.003)
    bpy.ops.uv.average_islands_scale()
    bpy.ops.uv.pack_islands(margin_method='FRACTION', margin=.003, rotate=True, shape_method='AABB')
    bpy.ops.object.mode_set(mode='OBJECT')
    if facts['kind'] == 'solid':                           # 줄이기 전의 표면 방향 (문짝 선, 얼굴이 살아남)
        modify(low, 'DATA_TRANSFER', object=sources[0][0], use_loop_data=True, data_types_loops={'CUSTOM_NORMAL'}, loop_mapping='POLYINTERP_NEAREST')
    tags = marks(low.data)
    bm = bmesh.new()
    bm.from_mesh(low.data)
    seen = Shape(bm).seen(size)
    bm.free()
    color = low.data.color_attributes.new('tag', 'FLOAT_COLOR', 'CORNER')      # 안쪽 겹, 가는 막대, 훤히 보이는 정도
    color.data.foreach_set('color', np.repeat(np.c_[tags == 0, tags == 2, seen, tags * 0 + 1].astype('f4'), 3, 0).ravel())

    m = bpy.data.materials.new('low')
    m.use_nodes = True
    low.data.materials.clear()
    low.data.materials.append(m)
    low.data.polygons.foreach_set('material_index', np.zeros(len(low.data.polygons), 'i4'))
    t = m.node_tree
    skin, end = next(n for n in t.nodes if n.type == 'BSDF_PRINCIPLED'), next(n for n in t.nodes if n.type == 'OUTPUT_MATERIAL')
    node, tag, glow = t.nodes.new('ShaderNodeTexImage'), t.nodes.new('ShaderNodeVertexColor'), t.nodes.new('ShaderNodeEmission')
    tag.layer_name = 'tag'
    t.links.new(tag.outputs[0], glow.inputs[0])
    t.nodes.active = node
    scene.render.engine, scene.cycles.device = 'CYCLES', 'CPU'
    scene.world = scene.world or bpy.data.worlds.new('w')
    scene.world.light_settings.distance = .16 * size
    b, got = scene.render.bake, {}
    b.margin, b.cage_extrusion, b.max_ray_distance = 10, .009 * size, .03 * size

    def bake(key, kind, source=None, samples=4):
        im = bpy.data.images.new(key, BAKE, BAKE, alpha=False)
        im.colorspace_settings.name = 'sRGB' if key.startswith('color') else 'Non-Color'
        node.image, scene.cycles.samples, b.use_selected_to_active = im, samples, source is not None
        for o in scene.objects:
            o.hide_render = o not in (low, source)
        only(low, *([source] if source else []))
        bpy.ops.object.bake(type=kind)
        a = np.empty(BAKE * BAKE * 4, 'f4')
        im.pixels.foreach_get(a)
        got[key] = a.reshape(BAKE, BAKE, 4)[::-1, :, :3].copy()
        bpy.data.images.remove(im)
    for k, (source, turn) in enumerate(sources):
        if k and not inner:
            break
        turn('color')
        bake(f'color{k}', 'EMIT', source)
        if k == 0:
            turn('orm')
            bake('orm', 'EMIT', source)
            turn('whole')
            bake('normal', 'NORMAL', source)
    if O.get('maps'):                                      # 고른 색을 입힐 자리는 지금 모델에만 있음
        now, turn = O['_now']
        turn('tint')
        bake('tint', 'EMIT', now)
        turn('whole')
    bake('shade', 'AO', None, 40)
    t.links.new(glow.outputs[0], end.inputs['Surface'])
    bake('tag', 'EMIT', None, 1)
    np.savez(f'{OUT}/{name}.npz', **got)
    low.data.materials.clear()
    save(low, name, False)
    say('다시 줄임', name, len(low.data.polygons), '면')
    return dict(kind='rebuild', faces=len(low.data.polygons), changed=True, **{k: facts[k] for k in ('hidden', 'tunnels') if k in facts})


def mend():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    now = bring(O['model'])
    if O.get('maps'):
        dress(now, O['maps'])
    size = float(max(now.dimensions))
    facts = dict(size=[round(v, 4) for v in now.dimensions], faces=len(now.data.polygons), made={})
    bm = bmesh.new()
    bm.from_mesh(now.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=2e-5 * size)
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    facts['open'], facts['crowded'] = sum(e.is_boundary for e in bm.edges), sum(len(e.link_faces) > 2 for e in bm.edges)
    bm.free()
    say('불러옴', facts)
    if not O.get('check'):
        facts['made']['살짝'] = light(now, size, '살짝')
    if (O.get('src') or O.get('faces')) and not O.get('check'):
        high = bring(O['src']) if O.get('src') else twin(now)
        mid = twin(high)
        only(mid)
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_all(action='SELECT')
        bpy.ops.mesh.remove_doubles(threshold=1e-5 * float(max(high.dimensions)))
        bpy.ops.object.mode_set(mode='OBJECT')
        if len(mid.data.polygons) > MIDDLE:
            modify(mid, 'DECIMATE', ratio=MIDDLE / len(mid.data.polygons))
        modify(mid, 'TRIANGULATE')
        say('줄인 원본', len(high.data.polygons), '→', len(mid.data.polygons))
        if O.get('src'):
            facts['apart'] = round(settle(high, mid, now, size), 4)
            say('원본을 겹침', facts['apart'])
        if facts.get('apart', 0) > .02:
            facts['stranger'] = True                       # 다른 모델로 보임
        else:
            base, more = ready(mid, size, .010)
            facts.update(more)
            turns = switches(high)
            both = halves(high, base) if (marks(base.data) == 0).any() else [high]
            O['_now'] = (now, switches(now))
            goal = O.get('faces') or int(facts['faces'] * 1.2)
            for name, many in (('다시 가', goal), ('다시 나', int(goal * 1.35))):
                facts['made'][name] = rebuild(base, [(o, turns) for o in both], more, size, many, name)
            turns('whole')
            save(mid, '원본', True)                        # 견줄 것: 줄인 원본이면 넉넉함
    with open(f'{OUT}/facts.json', 'w', encoding='utf-8') as f:
        json.dump(facts, f, ensure_ascii=False)
    say('끝')


# ---- 묶고 찍기 ----

VIEWS = {'앞': (0, 8), '뒤': (180, 8), '왼쪽': (90, 8), '오른쪽': (-90, 8), '비스듬히': (35, 28), '뒤 비스듬히': (215, 28), '아래': (30, -38), '위': (200, 62)}
SHOWN = {'비스듬히': 1, '뒤 비스듬히': 1, '뒤': 1.7, '아래': 1.2}     # 사람과 로컬 AI가 볼 것과 당겨 찍는 정도


def shoot():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    slow = O.get('engine') == 'CYCLES'                     # 상자 안이나 로그인 화면이 없는 곳에서는 그래픽카드 없이
    scene.render.engine = 'CYCLES' if slow else 'BLENDER_EEVEE'
    if slow:
        scene.cycles.device, scene.cycles.use_adaptive_sampling, scene.cycles.max_bounces = 'CPU', False, 2
        scene.render.use_persistent_data = True
    else:
        scene.eevee.taa_render_samples = 16
    scene.view_settings.view_transform = 'Standard'
    scene.world = world = bpy.data.worlds.new('w')
    world.use_nodes = True
    back = next(n for n in world.node_tree.nodes if n.type == 'BACKGROUND')
    back.inputs[0].default_value, back.inputs[1].default_value = (.86, .87, .9, 1), .62
    cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam'))
    sun = bpy.data.objects.new('sun', bpy.data.lights.new('sun', 'SUN'))
    sun.data.energy, sun.data.angle = 2.6, .12
    scene.collection.objects.link(cam)
    scene.collection.objects.link(sun)
    scene.camera, cam.data.angle = cam, math.radians(26)
    image = scene.render.image_settings
    frame = None
    for name, one in O['models'].items():
        obj = bring(one['glb'])
        if one.get('maps'):
            dress(obj, one['maps'])
        if one.get('bind'):                                # 그림을 넣어 하나의 GLB로 묶음
            only(obj)
            bpy.ops.export_scene.gltf(filepath=one['bind'], use_selection=True, export_animations=False, export_vertex_color='NONE',
                                      export_image_format=O.get('pictures', 'JPEG'), export_image_quality=90)
        if frame is None:                                  # 모두 같은 자리에서 찍음
            p = np.array([v.co[:] for v in obj.data.vertices])
            frame = (p.min(0) + p.max(0)) / 2, float(np.linalg.norm(p - (p.min(0) + p.max(0)) / 2, axis=1).max())
        middle, r = frame
        turn = switches(obj)
        for view, (yaw, up) in VIEWS.items():
            a, e = math.radians(yaw), math.radians(up)
            d = Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
            q = d.to_track_quat('Z', 'Y')
            cam.rotation_mode = sun.rotation_mode = 'QUATERNION'
            cam.rotation_quaternion, cam.location = q, Vector(middle) + d * (r / math.sin(math.radians(13)) * 1.02)
            cam.data.clip_end, cam.data.clip_start = r * 40, r * .01
            s = Vector((math.sin(a - .7) * .8, -math.cos(a - .7) * .8, .55 if up > -20 else -.2))
            sun.rotation_quaternion = s.to_track_quat('Z', 'Y')
            scene.render.film_transparent = True
            image.file_format, image.color_mode = 'PNG', 'RGBA'
            image.compression = 10
            scene.render.resolution_x = scene.render.resolution_y = 420
            scene.cycles.samples, scene.cycles.use_denoising = 8, False
            for what in ('color', 'side', 'normal'):
                turn(what)
                scene.view_settings.view_transform = 'Standard' if what == 'color' else 'Raw'
                scene.render.filepath = f"{OUT}/pic/{name}_{view}_{what}.png"
                bpy.ops.render.render(write_still=True)
            if view in SHOWN and one.get('show', True):
                turn('whole')
                scene.cycles.samples, scene.cycles.use_denoising = 24, True
                scene.view_settings.view_transform = 'Standard'
                scene.render.film_transparent = False
                image.file_format, image.color_mode, image.quality = 'JPEG', 'RGB', 93
                scene.render.resolution_x = scene.render.resolution_y = 760
                cam.location = Vector(middle) + d * (r / math.sin(math.radians(13)) * 1.02 / SHOWN[view])
                scene.render.filepath = f"{OUT}/pic/{name}_{view}.jpg"
                bpy.ops.render.render(write_still=True)
        bpy.data.objects.remove(obj)
    say('찍음', len(O['models']))


mend() if O['job'] == 'mend' else shoot()
