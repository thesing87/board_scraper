"""고래호를 처음부터: blender -b --factory-startup --python-exit-code 3 -P mend/whale.py → mend/web/r_sub3.glb. 앞이 -y, 위가 z, 길이 1 안팎"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); sys.argv = ['x', '--']
import numpy as np
from mend import *
fresh(); out = []; pi = math.pi
def hull_r(t):
    """몸통의 옆 폭, 위아래 폭, 가운데 높이. t는 코끝 0 → 뒤 1"""
    s = max(0., 1 - (2 * min(t, .5) / 1 - 1) ** 2) ** .5 if t < .5 else max(0., 1 - ((t - .5) / .5) ** 3.2) ** .62; return .315 * s, .285 * s, .02 * max(0, t - .5)
Y0, LEN = -.44, .82
def on(a, t):
    """몸통 겉의 한 점과 밖으로 향한 방향. a는 위에서부터 돌린 각"""
    def p(a, t): rx, rz, cz = hull_r(t); return Vector((S(a) * rx, Y0 + LEN * t, cz + C(a) * rz))
    e = 1e-3; q = p(a, t); n = (p(a + e, t) - p(a - e, t)).cross(p(a, min(t + e, 1)) - p(a, max(t - e, 0))).normalized(); return q, n if n.dot(q - Vector((0, Y0 + LEN * .5, 0))) > 0 else -n
def grid(rows, close=True, caps=(True, True)):
    b = bmesh.new(); V = [[b.verts.new(p) for p in r] for r in rows]; n = len(rows[0])
    for A, B in zip(V, V[1:]): [b.faces.new((A[j], A[(j + 1) % n], B[(j + 1) % n], B[j])) for j in range(n if close else n - 1)]
    if caps[0]: b.faces.new(V[0][::-1])
    if caps[1]: b.faces.new(V[-1])
    bmesh.ops.recalc_face_normals(b, faces=b.faces); me = bpy.data.meshes.new('g'); b.to_mesh(me); b.free(); o = bpy.data.objects.new('g', me); bpy.context.scene.collection.objects.link(o); return o
def rod(a, b, r, n=8, r2=None, bev=0):
    a, b = Vector(a), Vector(b); d = b - a; bpy.ops.mesh.primitive_cone_add(vertices=n, radius1=r, radius2=r if r2 is None else r2, depth=d.length, location=(a + b) / 2, rotation=d.to_track_quat('Z', 'Y').to_euler()); o = bpy.context.object
    if bev: mod(o, 'BEVEL', width=bev, segments=2, limit_method='ANGLE', angle_limit=math.radians(50))
    return o
def disc(q, n, prof, seg):
    """겉면에 붙는 둥근 것: prof = [(반지름, 높이)]"""
    o = lathe(prof, seg); o.data.transform(Matrix.Translation(q) @ n.to_track_quat('Z', 'Y').to_matrix().to_4x4()); return o
ts = [.5 - .5 * C(pi * i / 17) for i in range(18)] ; ts[0], ts[-1] = .0015, .9985
ts = [.0015, .012, .035, .07, .12, .18, .25, .33, .42, .51, .60, .69, .77, .84, .895, .935, .965, .985, .998]
out.append(grid([[on(2 * pi * j / 40, t)[0] for j in range(40)] for t in ts]))
band = []                                                                     # 파랑과 흰색이 만나는 둘레의 얇은 띠
A0 = pi / 2 + .10
for sgn in (1, -1):
    rows = []
    for t in np.linspace(.03, .955, 30):
        q, n = on(sgn * A0, float(t)); up = Vector((0, 0, 1)); rows.append([q + n * e + up * h for e, h in ((-.004, -.011), (.006, -.009), (.009, 0), (.006, .009), (-.004, .011))])
    band.append(grid(rows))
out += band
q, n = on(0, .10); q, n = Vector((0, Y0 + .035, .075)), Vector((0, -.94, .34)).normalized()      # 앞의 둥근 창
rx = .118; out.append(disc(q, n, [(rx - .012, -.05), (rx + .016, -.05), (rx + .018, .018), (rx + .010, .030), (rx - .004, .030), (rx - .012, .018), (rx * .86, .030), (rx * .6, .043), (rx * .3, .050), (0, .052)], 32))
for i in range(12): a = 2 * pi * i / 12; m = n.to_track_quat('Z', 'Y').to_matrix(); p = q + m @ Vector((C(a) * (rx + .004), S(a) * (rx + .004), .029)); bpy.ops.mesh.primitive_uv_sphere_add(segments=6, ring_count=4, radius=.0065, location=p); out.append(bpy.context.object)
for s in (-1, 1):                                                             # 전조등
    p, m = on(s * 1.12, .135); d = (m + Vector((0, -1.6, 0))).normalized(); out.append(rod(p - m * .01, p + m * .018 + d * .006, .016, 8)); out.append(disc(p + m * .026, d, [(.014, -.030), (.027, -.022), (.033, .0), (.034, .018), (.028, .024), (.024, .018), (.014, .025), (0, .027)], 14))
top, tn = on(0, .40); out.append(disc(top - tn * .012, tn, [(.128, -.01), (.128, .020), (.120, .032), (.106, .032), (.102, .016), (.0, .016)], 28))      # 위의 승강구
bpy.ops.mesh.primitive_cube_add(size=1, location=top + tn * .034); c = bpy.context.object; c.scale = (.135, .15, .055); bpy.ops.object.transform_apply(); mod(c, 'BEVEL', width=.024, segments=3); out.append(c)
for x, y, h in ((-.045, -.045, .030), (.045, -.045, .030), (-.045, .045, .022), (.045, .045, .042)): p = top + Vector((x, y, .055)); out.append(rod(p, p + Vector((0, 0, h)), .006, 6)); out.append(rod(p + Vector((0, 0, h)), p + Vector((0, 0, h + .012)), .012, 8, bev=.003))
for i in range(6): p, m = on(0, .60 + i * .026); bpy.ops.mesh.primitive_cube_add(size=1, location=p + m * .002, rotation=(m.to_track_quat('Z', 'Y').to_euler())); c = bpy.context.object; c.scale = (.15 - i * .006, .0105, .016); bpy.ops.object.transform_apply(location=False, rotation=False, scale=True); out.append(c)      # 등의 바람구멍
def leaf(root, span, up, back, chord, thick, k=11, m=12, sweep=.5, tip=.10, curl=0.):
    """지느러미: 뿌리에서 끝으로 가며 뒤로 젖혀지는 납작한 잎"""
    span, up, back = Vector(span), Vector(up).normalized(), Vector(back).normalized(); rows = []
    for i in range(k):
        s = i / (k - 1); c = chord * (max(0, 1 - ((s - .28) / .74) ** 2) ** .55 if s > .28 else .72 + .28 * S(s / .28 * pi / 2)); c = max(c, chord * tip * .4) ; h = thick * (1 - s * .72); o = Vector(root) + span * s + back * (sweep * span.length * s ** 1.7) + up * curl * s * s; rows.append([o + back * (c * .5 * C(2 * pi * j / m)) + up * (h * S(2 * pi * j / m) * (1 - .35 * C(2 * pi * j / m))) for j in range(m)])
    return grid(rows)
for s in (-1, 1):                                                             # 가슴지느러미
    p, m = on(s * 2.08, .40); out.append(leaf(p - m * .03, (s * .185, .05, -.085), (s * .42, 0, .9), (0, 1, -.1), .125, .020, sweep=.45, curl=-.02))
stock = [((0, .20, .175), .115, .10), ((0, .27, .215), .088, .078), ((0, .325, .253), .062, .056), ((0, .365, .283), .046, .038), ((0, .395, .300), .042, .024)]; rows = []      # 위로 솟은 꼬리자루와 꼬리지느러미 둘
for i, (c, w, h) in enumerate(stock): d = (Vector(stock[min(i + 1, 4)][0]) - Vector(stock[max(i - 1, 0)][0])).normalized(); u = Vector((1, 0, 0)); v = u.cross(d); rows.append([Vector(c) + u * w * C(2 * pi * j / 16) + v * h * S(2 * pi * j / 16) for j in range(16)])
out.append(grid(rows))
for s in (-1, 1): out.append(leaf((s * .008, .375, .298), (s * .205, .012, .055), (-s * .25, -.35, 1), (0, 1, .32), .125, .017, sweep=.28, curl=.02))
for s in (-1, 1):                                                             # 옆구리의 짐통
    x, z, r, y0, y1 = s * .425, -.025, .078, -.20, .17; o = lathe([(0, 0), (r * .62, 0), (r * .88, .012), (r, .040), (r, .330), (r * .88, .358), (r * .62, .370), (0, .370)], 24); o.data.transform(Matrix.Translation((x, y0, z)) @ Matrix.Rotation(-pi / 2, 4, 'X')); out.append(o)
    for y in (-.13, -.015, .10): t = torus(r + .001, .0062, (x, y, z), (pi / 2, 0, 0), 24, 6); out.append(t)
    out.append(rod((x, y1 - .004, z), (x, y1 + .03, z), .030, 12, .024, .004)); t = torus(.030, .0055, (x, y0 - .020, z), (pi / 2, 0, 0), 14, 6); out.append(t); out.append(rod((x, y0 + .003, z), (x, y0 - .022, z), .008, 6)); out.append(rod((x - .03, y0 - .02, z), (x + .03, y0 - .02, z), .004, 5)); out.append(rod((x, y0 - .02, z - .03), (x, y0 - .02, z + .03), .004, 5))
    for y in (-.10, .08): out.append(rod((s * .27, y, z + .02), (s * .375, y, z + .006), .017, 8)); out.append(rod((s * .27, y, z - .035), (s * .375, y, z - .02), .012, 6))
p, m = Vector((0, Y0 + LEN - .030, .010)), Vector((0, 1, 0)); out.append(disc(p, m, [(.190, -.055), (.196, .012), (.184, .030), (.160, .030), (.150, .014), (.075, .020), (.066, .036), (0, .040)], 32))      # 뒤: 프로펠러가 붙는 둥근 뚜껑
for i in range(10): a = 2 * pi * (i + .5) / 10; bpy.ops.mesh.primitive_uv_sphere_add(segments=6, ring_count=4, radius=.0085, location=p + Vector((C(a) * .172, .030, S(a) * .172))); out.append(bpy.context.object)
[crisp(o, 42) for o in out]; low = join(out); extra = []      # 요철로만 구울 이음매와 대갈못은 고해상도에만
for t in (.235, .50, .745):
    extra.append(grid([[on(2 * pi * j / 96, t + d)[0] + on(2 * pi * j / 96, t)[1] * e for j in range(96)] for d, e in ((-.0085, -.004), (-.0075, .0028), (.0075, .0028), (.0085, -.004))], caps=(False, False)))
    for d in (-.022, .022):
        for j in range(44): q, n = on(2 * pi * (j + .5) / 44, t + d); bpy.ops.mesh.primitive_uv_sphere_add(segments=8, ring_count=6, radius=.0046, location=q + n * .0005); extra.append(bpy.context.object)
for a in (.62, -.62, 2.35, -2.35):
    for d in (-.012, .012):
        for t in np.linspace(.27, .72, 26): q, n = on(a + d * 2.2, float(t)); bpy.ops.mesh.primitive_uv_sphere_add(segments=8, ring_count=6, radius=.0038, location=q + n * .0005); extra.append(bpy.context.object)
    extra.append(grid([[on(a + d, float(t))[0] + on(a, float(t))[1] * e for d, e in ((-.010, -.004), (-.008, .0022), (.008, .0022), (.010, -.004))] for t in np.linspace(.24, .745, 40)], close=False, caps=(False, False)))
whole = low.copy(); whole.data = low.data.copy(); bpy.context.scene.collection.objects.link(whole); hi = join([whole, *extra]); high = arr(hi); bpy.data.objects.remove(hi); save(low, 'sub3', high)
