"""어색한 형태를 Blender로 다듬음: blender -b --factory-startup --python-exit-code 3 -P mend/mend.py -- r_이름...
원본 고해상도(mend/high/*.npz, 지금 모델과 같은 자세) → 엉뚱한 부분을 잘라 내고, 바로 세우고, 매끈하게 한 뒤 면을 다시 줄임. 수레와 관벌레는 처음부터 만듦
→ mend/web/r_이름.glb (형태), mend/high9/r_이름.npz (다듬은 고해상도: 음영을 여기서 가져옴)"""
import bmesh, bpy, math, os, random, sys
import numpy as np
from mathutils import Matrix, Vector
HERE = os.path.dirname(os.path.abspath(__file__)); C, S = math.cos, math.sin
for d in ('web', 'high9'): os.makedirs(f'{HERE}/{d}', exist_ok=True)
FACES = dict(engine=6000, cat=3000, lemon=900, mug=1300, pot=2600, bottle=1100, nautilus=2200, octo=2800, coral1=2000, coral2=2000, clam=3000, geode=2400, heart=3600, crown=5200, column=2400, isopod=3600, dumbo=2200, gulper=1800, bell=6000, chest=2400, duck=1600, soap=500, block=2200)
VOXEL = dict(heart=.0055, cat=.006, column=.006, geode=.007, clam=.006)      # 작은 네모로 다시 짜서 갈라진 틈과 얇은 조각을 메움
UP = {'column'}; HIDE = {'isopod'}; LEVEL = {'isopod'}; TAIL = {'heart': .3, 'clam': .3}; SMOOTH = dict(cat=3, bell=2, column=1, geode=2, clam=2, heart=1, coral2=1, dumbo=2, gulper=1, lemon=4)
def fresh(): bpy.ops.wm.read_factory_settings(use_empty=True)
def obj(name, p, f): me = bpy.data.meshes.new(name); me.from_pydata([tuple(map(float, v)) for v in p], [], [tuple(map(int, t)) for t in f]); me.update(); o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o); only(o); return o
def only(o): bpy.ops.object.select_all(action='DESELECT'); o.select_set(True); bpy.context.view_layer.objects.active = o
def arr(o): me = o.data; me.calc_loop_triangles(); p = np.empty(len(me.vertices) * 3, 'f4'); me.vertices.foreach_get('co', p); t = np.empty(len(me.loop_triangles) * 3, 'i4'); me.loop_triangles.foreach_get('vertices', t); return p.reshape(-1, 3), t.reshape(-1, 3)
def mod(o, kind, **k): only(o); m = o.modifiers.new('m', kind); [setattr(m, a, b) for a, b in k.items()]; bpy.ops.object.modifier_apply(modifier='m')
def bm(o, work): b = bmesh.new(); b.from_mesh(o.data); r = work(b); b.to_mesh(o.data); b.free(); o.data.update(); return r
def islands(o, least=.004):
    """넓이가 아주 작은 떨어진 조각을 지움"""
    def go(b):
        left = set(b.faces); parts = []
        while left:
            s = left.pop(); g = [s]; todo = [s]
            while todo:
                for e in todo.pop().edges:
                    for q in e.link_faces:
                        if q in left: left.remove(q); g.append(q); todo.append(q)
            parts.append((sum(f.calc_area() for f in g), g))
        tot = sum(a for a, _ in parts); dead = [f for a, g in parts if a < tot * least for f in g]; bmesh.ops.delete(b, geom=dead, context='FACES'); return len(parts), len(dead)
    return bm(o, go)
def cut(o, co, no):
    """평면의 바깥(no 쪽)을 잘라 내고 뚜껑을 덮음"""
    def go(b):
        r = bmesh.ops.bisect_plane(b, geom=b.verts[:] + b.edges[:] + b.faces[:], plane_co=co, plane_no=no, clear_outer=True); ed = [e for e in b.edges if len(e.link_faces) == 1 and all(abs((v.co - Vector(co)).dot(Vector(no))) < 1e-4 for v in e.verts)]; m = bmesh.ops.holes_fill(b, edges=ed, sides=0); bmesh.ops.triangulate(b, faces=m['faces'])
    bm(o, go)
def turn(o, R): o.data.transform(R.to_4x4() if hasattr(R, 'to_4x4') else R); o.data.update()
def save(o, k, high=None):
    if high is not None: p, f = high; np.savez_compressed(f'{HERE}/high9/r_{k}.npz', p=p, f=f)
    elif os.path.exists(f'{HERE}/high9/r_{k}.npz'): os.remove(f'{HERE}/high9/r_{k}.npz')
    o.data.materials.clear(); m = bpy.data.materials.new('형태'); m.use_nodes = True; o.data.materials.append(m); only(o); bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.mesh.quads_convert_to_tris(); k in HIDE or bpy.ops.mesh.normals_make_consistent(inside=False); bpy.ops.object.mode_set(mode='OBJECT')
    p, f = arr(o); bpy.ops.export_scene.gltf(filepath=f'{HERE}/web/r_{k}.glb', use_selection=True); print('mend', k, len(f), '면', np.ptp(p, 0).round(3), flush=True)
def raw(k):
    fresh(); z = np.load(f'{HERE}/high/r_{k}.npz'); p, f = z['p'], z['f']; o = obj(k, p, f); big = float(np.ptp(p, 0).max())
    bm(o, lambda b: bmesh.ops.remove_doubles(b, verts=b.verts, dist=big * 2e-5)); n = islands(o); note = [f'조각 {n[0]}, 지운 면 {n[1]}']
    if k == 'bottle':      # 옆에 떨어져 있던 엉뚱한 조각
        islands(o, .3)
    if k in TAIL:      # 뒤에 달린 꼬리: 꼬리가 없는 자리로 뒤쪽의 둥근 모양을 맞추고, 그 밖으로 나온 것을 그 면까지 눌러 없앰
        p, _ = arr(o); lo, hi = np.percentile(p, .5, 0), np.percentile(p, 99.5, 0); c = (lo + hi) / 2; half = (hi - lo) / 2; dx, dz = (p[:, 0] - c[0]) / half[0], (p[:, 2] - c[2]) / half[2]; r2 = np.clip(dx ** 2 + dz ** 2, 0, .995); dome = (1 - r2) ** .5; y = np.linspace(p[:, 1].min(), p[:, 1].max(), 60); wide = np.array([np.ptp(p[abs(p[:, 1] - q) < big * .015][:, 0]) if (abs(p[:, 1] - q) < big * .015).sum() > 5 else 0 for q in y]); belly = float(y[int(wide.argmax())])
        side = (np.abs(dx) > TAIL[k]) & (r2 < .8) & (p[:, 1] > belly); cell = (np.digitize(dx, np.linspace(-1, 1, 17)) * 100 + np.digitize(dz, np.linspace(-1, 1, 17))); top = [m[p[m, 1].argmax()] for m in (np.nonzero(side & (cell == q))[0] for q in np.unique(cell[side])) if len(m) > 3]; b = float(np.median((p[top, 1] - belly) / dome[top])); lid = belly + b * 1.02 * dome; over = p[:, 1] > lid; over &= p[:, 1] > belly + b * .15; q = p.copy(); q[over, 1] = lid[over]; o.data.vertices.foreach_set('co', q.astype('f4').ravel()); o.data.update(); note.append(f'뒤로 {100 * (p[:, 1].max() - belly - b) / big:.0f}% 나온 것 누름 ({over.sum()}점)')
    if k in VOXEL: mod(o, 'REMESH', mode='VOXEL', voxel_size=big * VOXEL[k]); islands(o, .01)
    if k in SMOOTH: mod(o, 'SMOOTH', factor=.5, iterations=SMOOTH[k])
    if k in UP or k in LEVEL:
        p, f = arr(o); T = p[f]; a = np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1); c = T.mean(1); mid = np.average(c, 0, weights=a); w, v = np.linalg.eigh(np.cov((c - mid).T, aweights=a))
        if k in UP: i = 2 if k == 'column' else int(np.argmax([abs(w[0] - (w[1] + w[2]) / 2), 0, abs(w[2] - (w[0] + w[1]) / 2)])); ax = Vector(v[:, i]); ax = ax if ax.z > 0 else -ax; turn(o, ax.rotation_difference(Vector((0, 0, 1))).to_matrix()); note.append(f'{math.degrees(ax.angle(Vector((0, 0, 1)))):.0f}도 바로 세움')
        else:
            long = Vector(v[:, 2]); flat = Vector((long.x, long.y, 0)).normalized(); long = long if long.dot(flat) > 0 else -long; turn(o, long.rotation_difference(flat).to_matrix()); note.append(f'{math.degrees(long.angle(flat)):.0f}도 눕힘')
    p, f = arr(o); lo, hi = p.min(0), p.max(0); o.data.transform(Matrix.Translation((-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2]))); high = arr(o); print('mend', k, note, len(high[1]), '면에서', flush=True)
    if k in HIDE:      # 위와 옆에서 안 보이는 안쪽 면을 지워, 남은 면을 겉에 씀
        from mathutils.bvhtree import BVHTree
        P, F = high; tree = BVHTree.FromPolygons(P.tolist(), F.tolist()); T = P[F]; n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-20); c = T.mean(1); see = np.zeros(len(F), bool)
        for e in (-20, 0, 25, 50, 85):
            for a in range(0, 360, 30 if e < 80 else 120):
                d = np.array([C(math.radians(a)) * C(math.radians(e)), S(math.radians(a)) * C(math.radians(e)), S(math.radians(e))]); todo = np.nonzero(~see & (n @ d > .05))[0]
                for i in todo: see[i] = tree.ray_cast(Vector((c[i] + n[i] * big * 1e-3).tolist()), Vector(d.tolist()))[0] is None
        def drop(b): b.faces.ensure_lookup_table(); bmesh.ops.delete(b, geom=[b.faces[i] for i in np.nonzero(~see)[0]], context='FACES')
        bm(o, drop); islands(o, .002); note = len(o.data.polygons); print('mend', k, '보이는 면', note, flush=True); o.data.shade_smooth(); mod(o, 'DECIMATE', ratio=FACES[k] / note); save(o, k, high); return
    o.data.shade_smooth(); mod(o, 'DECIMATE', ratio=FACES[k] / len(high[1])); save(o, k, high)
# --- 처음부터 만드는 것
def join(L): bpy.ops.object.select_all(action='DESELECT'); [o.select_set(True) for o in L]; bpy.context.view_layer.objects.active = L[0]; bpy.ops.object.join(); return bpy.context.object
def cyl(r, h, n, at, rot=(0, 0, 0), bevel=0, seg=2):
    bpy.ops.mesh.primitive_cylinder_add(vertices=n, radius=r, depth=h, location=at, rotation=rot); o = bpy.context.object
    if bevel: mod(o, 'BEVEL', width=bevel, segments=seg, limit_method='ANGLE', angle_limit=math.radians(60))
    return o
def crisp(o, deg=35): only(o); bpy.ops.object.transform_apply(); o.data.shade_smooth(); o.data.set_sharp_from_angle(angle=math.radians(deg))
def size(k): p = np.load(f'{HERE}/high/r_{k}.npz')['p']; return p.min(0), p.max(0)
def wagon():
    """나무 수레: 위가 벌어진 상자(두께 있는 벽), 공, 바퀴 넷과 굴대. 앞뒤가 x"""
    fresh(); lo, hi = size('wagon'); L, W, H = hi - lo; R = H * .245; w2 = W * .5; t = W * .075; zb, zt = R * .95, H * .93; bw = w2 - t * 1.25; out = []
    bot, top = (L * .425, bw * .93), (L * .49, bw); b = bmesh.new()
    def ring(x, y, z): return [b.verts.new((sx * x, sy * y, z)) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    A, B_, C_, D_ = ring(*bot, zb), ring(*top, zt), ring(top[0] - t, top[1] - t, zt), ring(bot[0] + (top[0] - bot[0]) * .55 - t, bot[1] + (top[1] - bot[1]) * .55 - t, zb + (zt - zb) * .55); b.faces.new(A[::-1]); b.faces.new(D_)
    for P, Q in ((A, B_), (B_, C_), (C_, D_)): [b.faces.new((P[i], P[(i + 1) % 4], Q[(i + 1) % 4], Q[i])) for i in range(4)]
    me = bpy.data.meshes.new('상자'); b.to_mesh(me); b.free(); o = bpy.data.objects.new('상자', me); bpy.context.scene.collection.objects.link(o); mod(o, 'BEVEL', width=t * .3, segments=2, limit_method='ANGLE', angle_limit=math.radians(40)); out.append(o)
    rnd = random.Random(4); r = W * .1; nx, ny = 5, 3
    for i in range(nx):
        for j in range(ny):
            bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=r, location=((i - (nx - 1) / 2) * r * 2.02 + rnd.uniform(-.15, .15) * r, (j - (ny - 1) / 2) * r * 1.95 + rnd.uniform(-.1, .1) * r, zt - r * (.7 + rnd.random() * .4)), rotation=(rnd.random() * 3, rnd.random() * 3, 0)); out.append(bpy.context.object)
    for i in range(4): bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=r, location=((i - 1.5) * r * 2.1, (-1) ** i * r * .8, zt + r * .25)); out.append(bpy.context.object)
    for sx in (-1, 1):
        out.append(cyl(R * .16, W * .94, 8, (sx * L * .31, 0, R), (math.pi / 2, 0, 0)))
        for sy in (-1, 1): out.append(cyl(R, t * 1.05, 24, (sx * L * .31, sy * (w2 - t * .53), R), (math.pi / 2, 0, 0), t * .28)); out.append(cyl(R * .24, t * .3, 12, (sx * L * .31, sy * (w2 + t * .02), R), (math.pi / 2, 0, 0), t * .08, 1))
    [crisp(q) for q in out]; save(join(out), 'wagon')
def tube():
    """관벌레: 휘어진 흰 대롱 끝에 붉은 깃털, 울퉁불퉁한 돌 바닥"""
    fresh(); lo, hi = size('tube'); X, Y, H = hi - lo; rnd = random.Random(7); out = []; b = bmesh.new()
    def sweep(path, radii, n, cap=True):
        rows = []
        for i, (c, r) in enumerate(zip(path, radii)):
            d = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).normalized(); u = d.orthogonal().normalized(); v = d.cross(u); a0 = rnd.random() if i == 0 else a0
            rows.append([b.verts.new(c + (u * C(a0 + 2 * math.pi * j / n) + v * S(a0 + 2 * math.pi * j / n)) * r) for j in range(n)])
        for P, Q in zip(rows, rows[1:]): [b.faces.new((P[j], P[(j + 1) % n], Q[(j + 1) % n], Q[j])) for j in range(n)]
        if cap: b.faces.new(rows[-1])
        return rows
    spots = []
    for ring, count in ((0, 1), (.42, 6), (.74, 10), (1., 12)):
        for i in range(count): a = 2 * math.pi * (i + rnd.uniform(-.25, .25)) / count + ring * 2; spots.append((ring + (rnd.uniform(-.05, .05) if ring else 0), a))
    for ring, a in spots:
        r0 = ring * .33; lean = .2 * ring + rnd.uniform(-.02, .05); h = H * (1 - .46 * ring ** 2 + rnd.uniform(-.14, 0)) * .93; x, y = C(a) * r0 * X, S(a) * r0 * Y; th = X * rnd.uniform(.027, .035); path = []; bend = rnd.uniform(-.03, .03)
        for s in (0, .4, .75): path.append(Vector((x + C(a) * lean * X * s ** 1.5 + bend * X * s * (1 - s) * 3, y + S(a) * lean * Y * s ** 1.5, H * .04 + h * .92 * s)))
        d = (path[2] - path[1]).normalized(); sweep(path, [th * 1.15, th, th * 1.02], 7, False); P = path[2]; L = h * rnd.uniform(.32, .42); out_ = Vector((C(a), S(a), 0)) * L * rnd.uniform(.05, .22); side = Vector((-S(a), C(a), 0)) * L * rnd.uniform(-.1, .1)
        lip = sweep([P - d * th * .6, P + d * th * .05, P + d * th * .05 - d * th * .8], [th * 1.02, th * 1.2, th * .7], 7, False)      # 대롱 끝의 도톰한 테두리
        T = (-.04, .1, .24, .39, .54, .69, .83, .94, 1.); W = (.55, 1.05, 1.5, 1.72, 1.75, 1.6, 1.25, .75, .12); rows = []; u = d.orthogonal().normalized(); v = d.cross(u); a0 = rnd.random() * 6
        for i, (t, w) in enumerate(zip(T, W)): c = P + d * L * t + (out_ + side) * t * t; rows.append([b.verts.new(c + (u * C(a0 + math.pi * j / 4) + v * S(a0 + math.pi * j / 4)) * th * w * (1. if j % 2 == i % 2 else .58) + d * L * (.045 if j % 2 == i % 2 else -.02)) for j in range(8)])      # 솔처럼 삐죽한 깃털
        for A, B in zip(rows, rows[1:]): [b.faces.new((A[j], A[(j + 1) % 8], B[(j + 1) % 8], B[j])) for j in range(8)]
        b.faces.new(rows[-1])
    me = bpy.data.meshes.new('대롱'); b.to_mesh(me); b.free(); o = bpy.data.objects.new('대롱', me); bpy.context.scene.collection.objects.link(o); out.append(o)
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=1); q = bpy.context.object
    for v in q.data.vertices: n = v.co.copy(); k = 1 + .05 * S(n.x * 7 + 1) * C(n.y * 6) + .03 * S(n.y * 13 + n.x * 9); v.co = Vector((n.x * X * .45 * k, n.y * Y * .45 * k, max(n.z, 0) ** .6 * H * .11 * (1 + .35 * S(n.x * 11) * C(n.y * 12)) if n.z > 0 else n.z * H * .001))
    out.append(q); [crisp(t, 60) for t in out]; o = join(out); p, _ = arr(o); k = [float(a / c) for a, c in zip((X, Y, H), np.ptp(p, 0))]; o.data.transform(Matrix.Diagonal((*k, 1))); p, _ = arr(o); o.data.transform(Matrix.Translation((0, 0, -float(p[:, 2].min())))); save(o, 'tube')
def lathe(prof, n, at=(0, 0, 0)):
    """옆모습(반지름, 높이)을 돌려 만듦. 반지름 0은 한 점"""
    b = bmesh.new(); rows = [[b.verts.new((at[0], at[1], at[2] + z))] if r < 1e-6 else [b.verts.new((at[0] + r * C(2 * math.pi * j / n), at[1] + r * S(2 * math.pi * j / n), at[2] + z)) for j in range(n)] for r, z in prof]
    for P, Q in zip(rows, rows[1:]):
        for j in range(n):
            q = [P[j % len(P)], P[(j + 1) % len(P)], Q[(j + 1) % len(Q)], Q[j % len(Q)]]; q = list(dict.fromkeys(q)); len(q) > 2 and b.faces.new(q)
    me = bpy.data.meshes.new('돌림'); b.to_mesh(me); b.free(); o = bpy.data.objects.new('돌림', me); bpy.context.scene.collection.objects.link(o); return o
def torus(R, r, at, rot=(0, 0, 0), n=36, m=8, scale=(1, 1, 1)): bpy.ops.mesh.primitive_torus_add(major_radius=R, minor_radius=r, major_segments=n, minor_segments=m, location=at, rotation=rot); o = bpy.context.object; o.scale = scale; return o
def arc(c, r, a0, a1, k): return [(c[0] + r * C(math.radians(a0 + (a1 - a0) * i / k)), c[1] + r * S(math.radians(a0 + (a1 - a0) * i / k))) for i in range(k + 1)]
def mug():
    """머그컵: 돌려 만든 몸통(두께, 둥근 입술) + 귀 모양 손잡이. 손잡이가 +x"""
    fresh(); lo, hi = size('mug'); X, Y, H = hi - lo; H = float(H); R = float(Y) / 2; t = R * .085; cx = -float(X) / 2 + R
    body = lathe([(0, 0), (R * .8, 0), *arc((R * .9, R * .1), R * .1, -90, 0, 4), (R, H * .35), (R, H * .7), *[(R - t / 2 + t / 2 * C(a), H - t / 2 + t / 2 * S(a)) for a in np.radians([0, 45, 90, 135, 180])], (R - t, H * .6), (R - t, H * .3), *arc((R * .78, t + R * .13), R * .13, 0, -90, 3), (0, t)], 36, (cx, 0, 0)); crisp(body, 60)
    b = bmesh.new(); out = float(X) / 2 - (cx + R); path = [Vector((cx + R - t * .6, 0, H * .84)), Vector((cx + R + out * .45, 0, H * .865)), Vector((cx + R + out * .83, 0, H * .78)), Vector((cx + R + out * .93, 0, H * .58)), Vector((cx + R + out * .87, 0, H * .38)), Vector((cx + R + out * .55, 0, H * .23)), Vector((cx + R - t * .6, 0, H * .185))]
    from mathutils.geometry import interpolate_bezier
    pts = []
    for i in range(len(path) - 1): q = [path[max(i - 1, 0)], path[i], path[i + 1], path[min(i + 2, len(path) - 1)]]; pts += interpolate_bezier(q[1], q[1] + (q[2] - q[0]) / 6, q[2] - (q[3] - q[1]) / 6, q[2], 4)[:-1 if i < len(path) - 2 else None]
    rows = []
    for i, c in enumerate(pts):
        d = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized(); u = Vector((0, 1, 0)); v = d.cross(u); fat = 1 + .35 * max(0, abs(i / (len(pts) - 1) - .5) * 2 - .75) * 4; rows.append([b.verts.new(c + u * C(a) * R * .125 * fat + v * S(a) * out * .1 * fat) for a in np.linspace(0, 2 * math.pi, 10, endpoint=False)])
    for P, Q in zip(rows, rows[1:]): [b.faces.new((P[j], P[(j + 1) % 10], Q[(j + 1) % 10], Q[j])) for j in range(10)]
    me = bpy.data.meshes.new('손잡이'); b.to_mesh(me); b.free(); h = bpy.data.objects.new('손잡이', me); bpy.context.scene.collection.objects.link(h); crisp(h, 80); save(join([body, h]), 'mug')
def bell():
    """잠수종: 돌려 만든 둥근 지붕과 띠, 둘레의 둥근 창 열두 개, 아래 테두리와 죔쇠, 맨 위 고리"""
    fresh(); out = [lathe([(0, .05), (.30, .05), (.31, .0), (.37, .0), (.385, .02), (.40, .05), (.415, .10), (.415, .115), (.40, .12), (.395, .20), (.39, .235), (.402, .24), (.402, .26), (.385, .265), (.372, .33), (.345, .42), (.335, .445), (.345, .45), (.343, .47), (.322, .475), (.285, .53), (.23, .58), (.225, .595), (.17, .605), (.09, .625), (.075, .65), (0, .655)], 40)]
    ring = torus(.445, .03, (0, 0, .075), n=40, m=8); ring.scale = (1, 1, 1.25); out.append(ring); out.append(torus(.17, .009, (0, 0, .655), n=28, m=5)); out.append(torus(.055, .019, (0, 0, .715), (math.pi / 2, 0, 0), 18, 8))
    for i in range(12):
        a = 2 * math.pi * (i + .5) / 12; tilt = math.atan2(.372 - .345, .42 - .33); r, z = .362, .357; at = Vector((C(a) * r, S(a) * r, z)); q = Vector((C(a) * C(tilt), S(a) * C(tilt), S(tilt))).to_track_quat('Z', 'Y').to_euler(); out.append(torus(.056, .014, at, q, 16, 6)); g = lathe([(.056, .002), (.035, .012), (0, .016)], 12); g.location = at; g.rotation_euler = q; out.append(g)
    for i in range(6):
        a = 2 * math.pi * i / 6; bpy.ops.mesh.primitive_cube_add(size=1, location=(C(a) * .447, S(a) * .447, .078), rotation=(0, 0, a)); c = bpy.context.object; c.scale = (.078, .06, .1); bpy.ops.object.transform_apply(); mod(c, 'BEVEL', width=.01, segments=1); out.append(c)
    for i in range(4): a = 2 * math.pi * (i + .5) / 4; out.append(cyl(.009, .06, 6, (C(a) * .17, S(a) * .17, .625)))
    [crisp(q, 40) for q in out]; save(join(out), 'bell')
MADE = dict(wagon=wagon, tube=tube, mug=mug, bell=bell)
for n in sys.argv[sys.argv.index('--') + 1:]: k = n[2:]; MADE[k]() if k in MADE else raw(k)
