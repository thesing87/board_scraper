"""난파선을 판자로 짜 맞춤: blender -b --factory-startup --python-exit-code 3 -P mend/wreck.py → mend/web/r_wreck.glb. 길이가 x(뱃머리 -x), 위가 z. 겹쳐 댄 판자, 안쪽 늑골, 뚫린 옆구리, 갑판, 부러진 돛대"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); sys.argv = ['x', '--']
import numpy as np
from mend import *
fresh(); out = []; pi = math.pi; R = random.Random(11); L = 1.
def lerp(a, b, t): return a + (b - a) * t
def beam(t): return .205 * (1 - (1 - min(1, t / .42)) ** 2.3) ** .62 if t < .42 else .205 * (1 - .34 * ((t - .42) / .58) ** 2.2)      # 반폭: 뾰족한 머리 → 넓은 가운데 → 조금 좁은 뒤
def sheer(t): return .285 + .20 * max(0, (.36 - t) / .36) ** 1.9 + .085 * max(0, (t - .55) / .45) ** 1.6      # 뱃전 높이
def keel(t): return .03 * max(0, (.2 - t) / .2) ** 2 + .012 * t
def at(t, v, s, off=0.):
    """배 겉면의 점: t 앞뒤(0~1), v 아래(0)에서 뱃전(1), s 옆(±1), off 바깥으로"""
    p = lerp(.42, 1.35, min(1, abs(t - .12) / .3)) if t < .42 else 1.35; rake = -.075 * (1 - t / .3) * (v - .2) if t < .3 else 0; b = beam(t); y = b * (1 - (1 - v) ** (1.4 + .9 * min(1, t / .35))) ** .72 ; y *= 1 + .05 * S(pi * v) - (.10 * max(0, v - .72) / .28 if t > .4 else 0); z = lerp(keel(t), sheer(t), v)
    q = Vector((t * L - .5 + rake, s * y, z))
    if off: e = .004; a, c = at(min(1, t + e), v, s) - at(max(0, t - e), v, s), at(t, min(1, v + e), s) - at(t, max(0, v - e), s); n = a.cross(c).normalized(); n = n if n.y * s > 0 or abs(n.y) < .02 and n.z < 0 else -n; q = q + n * off
    return q
def mesh(b, name): bmesh.ops.recalc_face_normals(b, faces=b.faces); me = bpy.data.meshes.new(name); b.to_mesh(me); b.free(); o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o); out.append(o); return o
def strip(b, rows):
    """네 귀 단면을 이은 막대"""
    V = [[b.verts.new(p) for p in r] for r in rows]
    for A, B in zip(V, V[1:]): [b.faces.new((A[j], A[(j + 1) % 4], B[(j + 1) % 4], B[j])) for j in range(4)]
    b.faces.new(V[0][::-1]); b.faces.new(V[-1])
def bar(b, p, q, w, h, up=(0, 0, 1), k=2, jag=0., sag=0.):
    """곧은 각목. jag이면 끝이 뾰족하게 부러짐"""
    p, q = Vector(p), Vector(q); d = (q - p).normalized(); u = Vector(up); a = d.cross(u); a = (a if a.length > 1e-3 else d.cross(Vector((1, 0, 0)))).normalized(); c = a.cross(d); rows = []
    for i in range(k):
        s = i / (k - 1); m = p.lerp(q, s) - c * sag * 4 * s * (1 - s); r = [m + a * w / 2 + c * h / 2, m - a * w / 2 + c * h / 2, m - a * w / 2 - c * h / 2, m + a * w / 2 - c * h / 2]
        if jag and i == k - 1: r = [x + d * R.uniform(-1, 1) * jag for x in r]
        rows.append(r)
    strip(b, rows)
# 옆구리 판자: 아래 판자의 위 끝을 위 판자가 덮음. 구멍과 빠진 판자
N, M = 11, 30; holes = [(-1, .30, .60, .085, .24), (1, .66, .52, .10, .20), (1, .27, .86, .06, .2), (-1, .74, .93, .11, .13), (-1, .55, .22, .05, .08), (1, .86, .30, .045, .10), (-1, .16, .70, .035, .07), (1, .45, .97, .07, .12)]      # 옆, t, v, 반지름 둘
def gone(s, t, v): return any(s == hs and ((t - ht) / rt) ** 2 + ((v - hv) / rv) ** 2 < 1 for hs, ht, hv, rt, rv in holes)
b = bmesh.new()
for s in (-1, 1):
    for i in range(N):
        v0, v1 = (i / N) ** .92, ((i + 1) / N) ** .92; v0 = max(0, v0 - .014); t = .012 + R.uniform(0, .006); end = .985
        while t < end - .02:                                                  # 한 줄이 두세 장의 판자
            stop = min(end, t + R.uniform(.26, .46)); stop = end if end - stop < .1 else stop; run = [lerp(t, stop, j / max(2, round((stop - t) * M))) for j in range(max(2, round((stop - t) * M)) + 1)]; keep, part = [], []
            for x in run:
                if gone(s, x, (v0 + v1) / 2): part and keep.append(part); part = []
                else: part.append(x)
            part and keep.append(part)
            for part in keep:
                if len(part) < 2: continue
                part = part[:]; broke = (part[0] != run[0], part[-1] != run[-1]); warp = R.choice((0, 0, 0, .001, .002, .004, .007)); rows = []
                for j, x in enumerate(part):
                    d0, d1 = (R.uniform(-.016, .016) if (j == 0 and broke[0]) or (j == len(part) - 1 and broke[1]) else 0 for _ in range(2)); lift = warp + (.012 * R.random() if (j == 0 and broke[0]) or (j == len(part) - 1 and broke[1]) else 0); a, c = min(.99, max(.008, x + d0)), min(.99, max(.008, x + d1)); rows.append([at(a, v0, s, .0125 + lift), at(c, v1, s, .0065 + lift), at(c, v1, s, -.003 + lift), at(a, v0, s, .003 + lift)])
                strip(b, rows)
            t = stop + .0025
mesh(b, '판자')
b = bmesh.new()                                                               # 늑골: 뱃전 위로 들쭉날쭉 솟음
for t in np.linspace(.09, .95, 15):
    for s in (-1, 1):
        t = float(t); top = 1 + R.choice((0, .06, .14, .22, .1)) * (0 if gone(s, t, .95) else 1); rows = []
        for v in [0, .08, .2, .34, .5, .66, .82, 1.] + ([top] if top > 1 else []):
            q, n = at(t, min(v, 1), s, -.004), at(t, min(v, 1), s, -.026); up = Vector((0, 0, (v - 1) * sheer(t) if v > 1 else 0)); w = Vector((.0085, 0, 0)); rows.append([q - w + up, q + w + up, n + w + up, n - w + up])
        rows[-1] = [x + Vector((0, 0, R.uniform(-.012, .012))) for x in rows[-1]]; strip(b, rows)
mesh(b, '늑골')
b = bmesh.new(); rows = []                                                    # 용골과 뱃머리 기둥, 배꼬리 기둥
for x, z in ((.47, -.004), (.2, -.010), (-.1, -.012), (-.34, -.006), (-.43, .022), (-.475, .10), (-.505, .22), (-.535, .36), (-.568, .505), (-.585, .565)): rows.append((x, z))
P = []
for i, (x, z) in enumerate(rows): a, c = rows[max(0, i - 1)], rows[min(len(rows) - 1, i + 1)]; d = Vector((c[0] - a[0], 0, c[1] - a[1])).normalized(); n = Vector((d.z, 0, -d.x)); n = -n if i < 4 and n.z > 0 else n; w = .0125; m = Vector((x, 0, z)); o_ = -n if n.x > 0 and i > 3 else n; P.append([m + Vector((0, w, 0)) + o_ * .018, m - Vector((0, w, 0)) + o_ * .018, m - Vector((0, w, 0)) - o_ * .020, m + Vector((0, w, 0)) - o_ * .020])
strip(b, P); bar(b, (.482, 0, -.004), (.515, 0, .40), .026, .032, (1, 0, 0), 3, .012)
mesh(b, '용골')
b = bmesh.new()                                                               # 배꼬리 널: 가로 판자, 창 둘 자리는 비움
for i in range(8):
    v0, v1 = i / 8 + .003, (i + 1) / 8 - .003; x0 = .487 + .022 * v0
    A, B_ = at(.985, v0, 1), at(.985, v1, 1)
    for y0, y1 in (((-1, 1),) if i not in (5, 6) else ((-1, -.68), (-.24, .22), (.66, 1))) if i < 7 else ((-1, -.2), (.35, 1)):
        j = R.uniform(-.02, .02); c = lambda q, y, x: Vector((x, q.y * y, q.z)); strip(b, [[c(A, y0, x0 + .008), c(B_, y0, x0 + .010), c(B_, y0, x0 - .002), c(A, y0, x0 - .002)], [c(A, y1 + (j if i == 7 else 0), x0 + .008), c(B_, y1, x0 + .010), c(B_, y1, x0 - .002), c(A, y1 + (j if i == 7 else 0), x0 - .002)]])
for y in (-.46, .44): bar(b, (.503, y * at(.985, .64, 1).y, sheer(.985) * .62), (.505, y * at(.985, .85, 1).y, sheer(.985) * .875), .008, .008, (1, 0, 0))
mesh(b, '배꼬리')
DECK = lambda t: sheer(t) - .062 if t > .30 else sheer(t) - .055
def inner(t, s=1): return at(t, max(.1, 1 - .065 / sheer(t) - .02), s, -.010).y
b = bmesh.new()                                                               # 갑판: 앞 짧은 갑판과 뒤 긴 갑판, 가운데는 무너져 들보가 보임
for t in np.linspace(.12, .93, 13): t = float(t); y = inner(t); z = DECK(t) - .012; .42 < t < .52 and R.random() < .5 or bar(b, (t - .5, -y, z), (t - .5, y, z), .014, .018, k=4, sag=-.006)
W = 13
for i in range(W):
    f = (i + .5) / W * 2 - 1
    for lo, hi in ((.10, .335), (.50, .965)):
        a, c = lo + R.uniform(0, .015), hi - R.uniform(0, .015)
        if lo > .3: a += abs(f) ** 2 * -.07 + R.choice((0, 0, .03, .07, .12)); 
        else: c += abs(f) ** 2 * .05 - R.choice((0, .02, .05))
        ts = []; x = a
        while x < c - .02:
            e = min(c, x + R.uniform(.14, .30)); e = c if c - e < .05 else e
            if R.random() > .07: ts.append((x, e))
            x = e + .003
        for x, e in ts:
            rows = []; tilt = R.uniform(-.002, .003); k = max(2, round((e - x) / .07) + 1)
            for j in range(k):
                t = lerp(x, e, j / (k - 1)); w = inner(t) / W * .93; y = f * inner(t); z = DECK(t) + tilt * j; jag = [R.uniform(-.012, .012) if (j == 0 and abs(x - a) < 1e-6 and lo > .3) or (j == k - 1 and abs(e - c) < 1e-6 and lo < .3) else 0 for _ in range(2)]; rows.append([Vector((t - .5 + jag[0], y - w, z + .004)), Vector((t - .5 + jag[1], y + w, z + .004)), Vector((t - .5 + jag[1], y + w, z - .005)), Vector((t - .5 + jag[0], y - w, z - .005))])
            strip(b, rows)
mesh(b, '갑판')
b = bmesh.new()                                                               # 뱃전 덮개와 난간 기둥, 안에 떨어진 널과 들보, 갑판 구멍의 테두리
for s in (-1, 1):
    x = .02
    while x < .97:
        e = min(.98, x + R.uniform(.10, .24)); mid = (x + e) / 2
        if not gone(s, mid, .97) and R.random() > .1: k = max(3, round((e - x) / .035)); strip(b, [[at(t, 1, s, .016) + Vector((0, 0, .010)), at(t, 1, s, -.016) + Vector((0, 0, .010)), at(t, 1, s, -.016) - Vector((0, 0, .004)), at(t, 1, s, .016) - Vector((0, 0, .004))] for t in (lerp(x, e, j / k) for j in range(k + 1))])
        x = e + .004
    for t in np.linspace(.56, .96, 8):
        t = float(t)
        if not gone(s, t, .97) and R.random() > .18: q = at(t, 1, s); bar(b, q, q + Vector((R.uniform(-.008, .008), s * R.uniform(-.006, .010), R.uniform(.035, .085))), .012, .012, (1, 0, 0), 2, .008)
for p, q, w in (((-.10, -.11, .235), (.06, .05, .055), .022), ((-.13, .10, .07), (.03, -.03, .225), .018), ((-.19, -.05, .06), (-.02, -.13, .20), .016), ((.02, .13, .06), (-.09, .02, .24), .016), ((-.2, .08, .10), (-.06, .12, .06), .02)): bar(b, p, q, w, w * .55, k=3, jag=.014)
hx, hy, hz = .245, 0, DECK(.745)
for a, c in (((-.055, -.05), (.055, -.05)), ((.055, -.05), (.055, .05)), ((.055, .05), (-.055, .05)), ((-.055, .05), (-.055, -.05))): bar(b, (hx + a[0], a[1], hz + .013), (hx + c[0], c[1], hz + .013), .012, .026)
for i in range(3): bar(b, (hx - .045 + i * .045, -.05, hz + .018), (hx - .045 + i * .045, .05, hz + .018), .008, .008)
mesh(b, '난간')
def pole(p, q, r0, r1, n=10, k=5, jag=.02):
    """둥근 돛대. 끝은 뾰족뾰족 부러짐"""
    p, q = Vector(p), Vector(q); d = (q - p).normalized(); u = d.orthogonal().normalized(); w = d.cross(u); b = bmesh.new(); V = []
    for i in range(k): s = i / (k - 1); V.append([b.verts.new(p.lerp(q, s) + (u * C(2 * pi * j / n) + w * S(2 * pi * j / n)) * lerp(r0, r1, s) + d * (R.uniform(-.3, 1.4) * jag if i == k - 1 and j % 2 else 0)) for j in range(n)])
    for A, B in zip(V, V[1:]): [b.faces.new((A[j], A[(j + 1) % n], B[(j + 1) % n], B[j])) for j in range(n)]
    b.faces.new(V[0][::-1]); c = b.verts.new(q - d * jag * .8); [b.faces.new((V[-1][j], V[-1][(j + 1) % n], c)) for j in range(n)]; mesh(b, '돛대')
pole((.075, 0, .02), (.098, .010, .545), .021, .0175, jag=.03); pole((.13, -.045, .305), (.275, .232, .322), .0165, .0115, jag=.022); pole((-.215, 0, .06), (-.235, -.006, .50), .017, .014, jag=.024)      # 서 있는 그루터기 둘, 뱃전에 걸친 부러진 것
for z in (.33, .345): out.append(torus(.0225, .004, (.0885, .006, z), (0, .04, 0), 12, 5))
for (x, y, z), rot in (((.30, .085, .0), (pi / 2, 0, .5)), ((.17, -.10, .0), (0, 0, 0)), ((-.03, .03, .035), (pi / 2, 0, 1.2))):      # 나무통
    r = .030; o = lathe([(0, -.040), (r * .82, -.040), (r * .95, -.022), (r, 0), (r * .95, .022), (r * .82, .040), (r * .72, .040), (r * .70, .034), (0, .034)], 12); base = DECK(x + .5) + .006 if z < .01 else z; o.data.transform(Matrix.Translation((x, y, base + (r if rot[0] else .040))) @ Matrix.Rotation(rot[2], 4, 'Z') @ Matrix.Rotation(rot[0], 4, 'X')); out.append(o)
    for h in (-.024, .024): t = torus(r * .955, .0022, (0, 0, h), n=12, m=4); only(t); bpy.ops.object.transform_apply(); t.data.transform(Matrix.Translation((x, y, base + (r if rot[0] else .040))) @ Matrix.Rotation(rot[2], 4, 'Z') @ Matrix.Rotation(rot[0], 4, 'X')); out.append(t)
[crisp(o, 32) for o in out]; o = join(out); o.data.transform(Matrix.Rotation(math.radians(-9), 4, 'X') @ Matrix.Rotation(math.radians(2.5), 4, 'Y')); p, _ = arr(o); o.data.transform(Matrix.Translation((0, 0, -float(np.percentile(p[:, 2], .5))))); save(o, 'wreck')      # 옆으로 조금 기움
