"""블렌더로 가구를 빚는 공용 도구. 치수 m, 앞면 = -Y, 바닥 = z 0 (GLB로 내보내면 앞면이 +z가 됨).
모양: rlat(둥근 상자) · sweep(다리·관) · loft(도기) · cushion(천 시뮬레이션) / 재질: wood cloth paint ceramic metal mirror
bake(): 색·거칠기·금속·고른 색 자리·요철·틈새 그늘을 그림 한 벌로 구워 GLB + PNG로"""
import json, math, os, random, sys, time
import bpy, bmesh
import numpy as np
from mathutils import Matrix, Vector

T0 = time.time(); HARD, SOFT = [], []
def say(*a): print('[kit]', round(time.time() - T0, 1), *a, flush=True)


def start(threads=6):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene; s.render.engine = 'CYCLES'; s.cycles.device = 'CPU'; s.render.threads_mode = 'FIXED'; s.render.threads = threads
    s.world = bpy.data.worlds.new('w'); return s


# ───────── 모양 ─────────
def mesh(name, verts, faces, mat=None, grain='x', seed=None, uv=None):
    me = bpy.data.meshes.new(name); me.from_pydata([tuple(v) for v in verts], [], faces); me.update()
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    me.shade_smooth()
    if mat: me.materials.append(mat)
    stamp(o, grain, seed); return o


def stamp(o, grain='x', seed=None):
    """무늬 자리: 결이 x로 가게 돌리고 조각마다 다른 곳을 쓰게 밀어 꼭짓점에 적어 둠"""
    me = o.data; n = len(me.vertices); co = np.empty(n * 3, np.float32); me.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
    co = co[:, {'x': [0, 1, 2], 'y': [1, 0, 2], 'z': [2, 0, 1]}[grain]]
    r = random.Random(seed if seed is not None else o.name); co = co + np.array([r.uniform(-9, 9) for _ in range(3)], np.float32)
    a = me.attributes.get('gp') or me.attributes.new('gp', 'FLOAT_VECTOR', 'POINT'); a.data.foreach_set('vector', co.ravel().astype(np.float32))


def axis(L, r, seg, cuts):
    """한 축의 눈금: 양 끝은 둥근 모서리용으로 촘촘히, 가운데는 cuts칸"""
    h = L / 2; o = [r * (1 - math.tan(math.radians(45 * i / seg))) for i in range(seg, -1, -1)] if r > 0 else [0]
    a = [-h + v for v in o]; b = [h - v for v in reversed(o)]
    return a + (sorted(cuts) if isinstance(cuts, (list, tuple)) else [a[-1] + (b[0] - a[-1]) * i / cuts for i in range(1, cuts)]) + b   # cuts가 목록이면 그 자리에 눈금 (앱에서 늘릴 때 끝과 가운데가 갈리는 자리)


def lattice(ax, ay, az):
    """겉면만 있는 격자 상자 → 꼭짓점 번호표 {(i,j,k): 번호}, 면"""
    n = (len(ax) - 1, len(ay) - 1, len(az) - 1); ids = {}; faces = []
    def v(i, j, k): return ids.setdefault((i, j, k), len(ids))
    for k in (0, n[2]):
        for i in range(n[0]):
            for j in range(n[1]):
                q = [v(i, j, k), v(i + 1, j, k), v(i + 1, j + 1, k), v(i, j + 1, k)]; faces.append(q if k else q[::-1])
    for j in (0, n[1]):
        for i in range(n[0]):
            for k in range(n[2]):
                q = [v(i, j, k), v(i + 1, j, k), v(i + 1, j, k + 1), v(i, j, k + 1)]; faces.append(q[::-1] if j else q)
    for i in (0, n[0]):
        for j in range(n[1]):
            for k in range(n[2]):
                q = [v(i, j, k), v(i, j + 1, k), v(i, j + 1, k + 1), v(i, j, k + 1)]; faces.append(q if i else q[::-1])
    P = np.array([(ax[i], ay[j], az[k]) for i, j, k in ids], float); return ids, P, faces


def rounded(P, size, r):
    h = np.array(size) / 2; r = np.minimum(r, h - 1e-5); C = np.clip(P, -(h - r), h - r); D = P - C; L = np.linalg.norm(D / r, axis=1, keepdims=True); return np.where(L > 1e-9, C + D / np.maximum(L, 1e-9), P)


def rlat(name, size, at=(0, 0, 0), r=0.01, seg=2, cuts=(1, 1, 1), mat=None, grain='x', fn=None, rot=None, hard=True):
    """둥근 상자. at = 가운데. fn(점들) → 점들: 휘기·좁히기"""
    r = min(r, min(size) / 2 - 1e-4); A = [axis(L, r, seg, c) for L, c in zip(size, cuts)]; ids, P, F = lattice(*A); P = rounded(P, size, r)
    o = mesh(name, P, F, mat, grain); face_uv(o, ids, [len(a) - 1 for a in A], P, A)
    if fn: P = np.array(fn(P), float)
    if rot is not None: P = P @ np.array(rot.to_3x3()).T
    P = P + np.array(at); o.data.vertices.foreach_set('co', P.ravel().astype(np.float32)); o.data.update()
    if hard: HARD.append(o)
    return o


def rot(ax, deg): return Matrix.Rotation(math.radians(deg), 4, ax)


def smooth_path(pts, n):
    """점들을 지나는 매끈한 선 (마지막 값까지 같이 이어 줌)"""
    P = np.array(pts, float)
    if len(P) == 2: return np.array([P[0] + (P[1] - P[0]) * i / n for i in range(n + 1)])
    Q = np.vstack([2 * P[0] - P[1], P, 2 * P[-1] - P[-2]]); out = []; m = len(P) - 1
    for i in range(n + 1):
        t = i / n * m; k = min(int(t), m - 1); t -= k; a, b, c, d = Q[k:k + 4]
        out.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
    return np.array(out)


def sweep(name, pts, n=10, sides=14, mat=None, flat=None, cap=0.35, grain='z', hard=True, power=2.0):
    """길을 따라 굵기가 바뀌는 막대. pts: [x, y, z, 가로 반지름, 세로 반지름]. flat: 가로 방향 벡터"""
    Q = smooth_path(pts, n); V, F = [], []; up = Vector(flat or (1, 0, 0))
    def ring(c, t, a, b):
        t = Vector(t).normalized(); x = (up - t * up.dot(t)).normalized(); y = t.cross(x)
        for i in range(sides):
            q = 2 * math.pi * i / sides; cs, sn = math.cos(q), math.sin(q); e = 2 / power
            V.append(Vector(c) + x * a * math.copysign(abs(cs) ** e, cs) + y * b * math.copysign(abs(sn) ** e, sn))
    m = len(Q); T = [Q[min(i + 1, m - 1), :3] - Q[max(i - 1, 0), :3] for i in range(m)]
    e0, e1 = Vector(T[0]).normalized(), Vector(T[-1]).normalized(); r0, r1 = min(Q[0, 3:]) * cap, min(Q[-1, 3:]) * cap
    ring(Vector(Q[0, :3]), T[0], *(Q[0, 3:] - r0))
    ring(Vector(Q[0, :3]) + e0 * r0, T[0], *Q[0, 3:])
    for i in range(1, m - 1): ring(Q[i, :3], T[i], *Q[i, 3:])
    ring(Vector(Q[-1, :3]) - e1 * r1, T[-1], *Q[-1, 3:]); ring(Vector(Q[-1, :3]), T[-1], *(Q[-1, 3:] - r1))
    R = m + 2
    for k in range(R - 1):
        for i in range(sides): a, b = k * sides + i, k * sides + (i + 1) % sides; F.append([a, b, b + sides, a + sides])
    F.append(list(range(sides))[::-1]); F.append([(R - 1) * sides + i for i in range(sides)])
    o = mesh(name, V, F, mat, grain); uv = o.data.uv_layers.new(name='UVMap').data; W = np.array(V, float); ln = np.r_[0, np.cumsum([np.linalg.norm(W[(k + 1) * sides:(k + 2) * sides].mean(0) - W[k * sides:(k + 1) * sides].mean(0)) for k in range(R - 1)])]; cir = 2 * math.pi * float(np.mean(Q[:, 3:]))
    for f in o.data.polygons:
        k, i = divmod(f.index, sides)
        if k < R - 1:
            for li, (a, b) in zip(f.loop_indices, ((i, k), (i + 1, k), (i + 1, k + 1), (i, k + 1))): uv[li].uv = (a / sides * cir, ln[b])
        else:
            rr = float(min(Q[0, 3:])) * .5
            for q, li in enumerate(f.loop_indices): uv[li].uv = (3 + f.index % 2 + rr * math.cos(2 * math.pi * q / sides), rr * math.sin(2 * math.pi * q / sides))
    if hard: HARD.append(o)
    return o


def lathe(name, prof, at=(0, 0, 0), sides=24, mat=None, turn=None, grain='z'):
    """돌려 깎기. prof: [반지름, 높이]"""
    V, F = [], []
    for r, z in prof:
        for i in range(sides): q = 2 * math.pi * i / sides; V.append(Vector((max(r, 1e-5) * math.cos(q), max(r, 1e-5) * math.sin(q), z)))
    for k in range(len(prof) - 1):
        for i in range(sides): a, b = k * sides + i, k * sides + (i + 1) % sides; F.append([a, b, b + sides, a + sides])
    if prof[0][0] > 1e-4: F.append(list(range(sides))[::-1])
    if prof[-1][0] > 1e-4: F.append([(len(prof) - 1) * sides + i for i in range(sides)])
    if turn is not None: V = [turn.to_3x3() @ v for v in V]
    o = mesh(name, [v + Vector(at) for v in V], F, mat, grain)
    b = bmesh.new(); b.from_mesh(o.data); bmesh.ops.remove_doubles(b, verts=b.verts, dist=2e-5); b.to_mesh(o.data); b.free(); stamp(o, grain); HARD.append(o); return o


def loft(name, rings, mat=None, close=True, grain='z'):
    """같은 수의 점으로 된 테들을 이어 붙임"""
    n = len(rings[0]); V = [p for r in rings for p in r]; F = []
    for k in range(len(rings) - 1):
        for i in range(n): a, b = k * n + i, k * n + (i + 1) % n; F.append([a, b, b + n, a + n])
    if close:
        for k, flip in ((0, True), (len(rings) - 1, False)):
            c = len(V); V.append(np.mean(rings[k], axis=0))
            for i in range(n): a, b = k * n + i, k * n + (i + 1) % n; F.append([b, a, c] if flip else [a, b, c])
    o = mesh(name, V, F, mat, grain); HARD.append(o); return o


def egg(a, front, back, z, n=48, pf=2.0, pb=2.6, x0=0.0):
    """앞은 둥글고 뒤는 조금 네모난 테. a: 반폭, front·back: 앞뒤 끝 y"""
    out = []; m = a * 1.02; yc = min(max(front + m, front + (back - front) * 0.35), back - 1e-3)
    for i in range(n):
        q = 2 * math.pi * i / n; c, s = math.cos(q), math.sin(q); p = pf if s < 0 else pb; e = 2 / p
        out.append((x0 + a * math.copysign(abs(c) ** e, c), yc + (yc - front if s < 0 else back - yc) * math.copysign(abs(s) ** e, s), z))
    return np.array(out)


def rsquare(w, d, r, z, n=48, y=0.0):
    out = []; r = min(r, w / 2 - 1e-4, d / 2 - 1e-4); m = n // 4
    for q in range(4):
        cx, cy = [(1, 1), (-1, 1), (-1, -1), (1, -1)][q]
        for i in range(m): t = (q + i / (m - 1)) * math.pi / 2; out.append((cx * (w / 2 - r) + r * math.cos(t), y + cy * (d / 2 - r) + r * math.sin(t), z))
    return np.array(out)


# ───────── 천 ─────────
def cloth_run(objs, frames, gravity=0.0):
    s = bpy.context.scene; s.gravity = (0, 0, -9.81); s.frame_start, s.frame_end = 1, frames
    for f in range(1, frames + 1): s.frame_set(f)
    dg = bpy.context.evaluated_depsgraph_get(); out = []
    for o in objs:
        me = o.evaluated_get(dg).data; co = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get('co', co); out.append(co.reshape(-1, 3).astype(float))
    return out


def soft(name, size, cell=0.016, K=4, r=0.03, fn=None, press=6.0, grow=0.03, pin=None, frames=40, gravity=0.0, mat=None, thick=None, bend=0.3, stiff=12, collide=None, self_hit=False, post=None, open_bottom=False, cage=0.012, mass=0.25, quality=6, seam=None, lowmat=None):
    """천으로 싼 속: 촘촘한 격자 상자를 천으로 놓고 안에서 부풀림 → 촘촘한 것(hi)과 K칸마다 하나씩 뽑은 가벼운 것(low)을 짝지어 둠.
    fn: 처음 모양 바꾸기, pin(점들) → 붙드는 세기 0~1, post: 다 된 뒤 자리 잡기, seam: 봉제선(파이핑) 굵기"""
    N = [max(K, K * round(L / cell / K)) for L in size]
    if thick: N[2] = thick
    ax = [[-L / 2 + L * i / n for i in range(n + 1)] for L, n in zip(size, N)]; ids, P, F = lattice(*ax); base = P.copy(); P = rounded(P, size, r)
    if fn: P = np.array(fn(P), float)
    o = mesh(name + '_hi', P, F, mat); w = pin(base) if pin else np.zeros(len(P))
    vg = o.vertex_groups.new(name='pin')
    for i, a in enumerate(w):
        if a > 0.001: vg.add([i], float(a), 'REPLACE')
    c = o.modifiers.new('c', 'CLOTH'); q = c.settings; q.quality = quality; q.mass = mass; q.tension_stiffness = q.compression_stiffness = stiff; q.shear_stiffness = stiff * 0.4; q.bending_stiffness = bend; q.air_damping = 2
    q.tension_damping = q.compression_damping = q.shear_damping = 5; q.effector_weights.gravity = gravity; q.shrink_min = q.shrink_max = -grow
    if press: q.use_pressure = True; q.uniform_pressure_force = press; q.use_pressure_volume = False
    if w.any(): q.vertex_group_mass = 'pin'; q.pin_stiffness = 1
    c.collision_settings.use_collision = bool(collide); c.collision_settings.use_self_collision = self_hit; c.collision_settings.distance_min = 0.006; c.collision_settings.self_distance_min = 0.006; c.collision_settings.collision_quality = 3
    c.point_cache.frame_end = frames
    for x in collide or []:
        if not x.modifiers.get('hit'): x.modifiers.new('hit', 'COLLISION'); x.collision.thickness_outer = 0.006; x.collision.cloth_friction = 12
    P = cloth_run([o], frames)[0]
    for x in collide or []: x.modifiers.remove(x.modifiers['hit'])
    o.modifiers.remove(c)
    if post: P = np.array(post(P, (base[:, 2] / size[2]) + .5) if post.__code__.co_argcount > 1 else post(P), float)
    o.data.vertices.foreach_set('co', P.ravel().astype(np.float32)); o.data.update()
    if seam: piping(name, o, ids, N, P, seam, mat)
    # 가벼운 것: 격자를 K칸마다 하나씩
    pick = [list(range(0, n + 1, K if n % K == 0 and n >= K else n)) for n in N]
    if thick: pick[2] = [0, N[2] // 2, N[2]] if N[2] >= 2 else [0, N[2]]
    li, _, LF = lattice(*[[0.0] * len(p) for p in pick]); LP = [P[ids[(pick[0][i], pick[1][j], pick[2][k])]] for i, j, k in li]
    low = mesh(name, LP, LF, lowmat or mat)
    face_uv(low, li, [len(p) - 1 for p in pick], LP)
    if open_bottom:
        at = {v: q for q, v in li.items()}; bm = bmesh.new(); bm.from_mesh(low.data); bm.faces.ensure_lookup_table(); bmesh.ops.delete(bm, geom=[f for f in bm.faces if all(at[v.index][2] == 0 for v in f.verts)], context='FACES'); bm.to_mesh(low.data); bm.free()
    sm = o.modifiers.new('s', 'SUBSURF'); sm.levels = sm.render_levels = 1
    low['cage'] = cage; SOFT.append((low, [o] + ([bpy.data.objects[name + '_pipe']] if seam else []))); say(name, '천', len(P), '→', len(LP)); return low, o, ids, N, P


def face_uv(o, ids, n, P, A=None):
    """격자 상자의 여섯 면을 그대로 펼친 자리 (천은 이음선이 상자 모서리라 깔끔함)"""
    at = {v: k for k, v in ids.items()}; uv = o.data.uv_layers.new(name='UVMap'); P = np.array(P)
    size = P.max(0) - P.min(0)
    for f in o.data.polygons:
        q = [at[v] for v in f.vertices]; a = next(d for d in range(3) if all(x[d] == 0 for x in q) or all(x[d] == n[d] for x in q)); hi = q[0][a] == n[a]; u, v = [d for d in range(3) if d != a]
        for li, x in zip(f.loop_indices, q): uv.data[li].uv = ((A[u][x[u]] if A else (x[u] / n[u]) * size[u]) + 10 * a + (5 if hi else 0), A[v][x[v]] if A else (x[v] / n[v]) * size[v])


def piping(name, o, ids, N, P, rad, mat):
    """윗면·아랫면 둘레 봉제선에 가는 끈"""
    bm = bmesh.new()
    for k in (0, N[2]):
        loop = [(i, 0) for i in range(N[0])] + [(N[0], j) for j in range(N[1])] + [(i, N[1]) for i in range(N[0], 0, -1)] + [(0, j) for j in range(N[1], 0, -1)]
        Q = np.array([P[ids[(i, j, k)]] for i, j in loop]); Q = (np.roll(Q, 1, 0) + Q * 2 + np.roll(Q, -1, 0)) / 4; C = P.mean(0); n = len(Q); S = 6; rows = []
        for i in range(n):
            t = Vector(Q[(i + 1) % n] - Q[i - 1]).normalized(); x = Vector(Q[i] - C); x = (x - t * x.dot(t)).normalized(); y = t.cross(x)
            rows.append([bm.verts.new(Vector(Q[i]) + (x * math.cos(a) + y * math.sin(a)) * rad) for a in [2 * math.pi * s / S for s in range(S)]])
        for i in range(n):
            for s in range(S): bm.faces.new([rows[i][s], rows[i][(s + 1) % S], rows[(i + 1) % n][(s + 1) % S], rows[(i + 1) % n][s]])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces); me = bpy.data.meshes.new(name + '_pipe'); bm.to_mesh(me); bm.free(); me.shade_smooth(); me.materials.append(mat)
    x = bpy.data.objects.new(name + '_pipe', me); bpy.context.scene.collection.objects.link(x); stamp(x); return x


def ridges(P, scale, seed=0.0):
    """접힌 자국 같은 골: 0~1"""
    from mathutils import noise
    S = np.array(scale); Q = P * S + seed; a = np.array([noise.noise(Vector(q)) for q in Q]); b = np.array([noise.noise(Vector(q * 2.1 + 7)) for q in Q]); return np.clip(1 - np.abs(a) * 2.6, 0, 1) ** 2 * .7 + np.clip(1 - np.abs(b) * 2.6, 0, 1) ** 2 * .3


def sheet(name, G, K, mat, cage=0.02):
    """격자로 놓인 천 한 겹 G[i, j] → 촘촘한 것과 K칸마다 뽑은 것"""
    def grid(H, nm):
        a, b = H.shape[:2]; o = mesh(nm, H.reshape(-1, 3), [[i * b + j, (i + 1) * b + j, (i + 1) * b + j + 1, i * b + j + 1] for i in range(a - 1) for j in range(b - 1)], mat); return o
    pi = sorted(set(list(range(0, G.shape[0], K)) + [G.shape[0] - 1])); pj = sorted(set(list(range(0, G.shape[1], K)) + [1, G.shape[1] - 2, G.shape[1] - 1])); L = G[np.ix_(pi, pj)]
    hi, low = grid(G, name + '_hi'), grid(L, name); uv = low.data.uv_layers.new(name='UVMap').data; b = len(pj); du = np.r_[0, np.cumsum(np.linalg.norm(np.diff(L[:, b // 2], axis=0), axis=1))]; dv = np.r_[0, np.cumsum(np.linalg.norm(np.diff(L[len(pi) // 2], axis=0), axis=1))]
    for f in low.data.polygons:
        for li, v in zip(f.loop_indices, f.vertices): uv[li].uv = (du[v // b], dv[v % b])
    low['cage'] = cage; SOFT.append((low, [hi])); return low, hi


# ───────── 재질: 색·거칠기·금속·가림막을 이름 붙은 값으로 두어 굽기 좋게 ─────────
def rgb(h):
    v = [int(h.lstrip('#')[i:i + 2], 16) / 255 for i in (0, 2, 4)]; return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in v) + (1,)


class Mat:
    def __init__(s, name, rough, metal=0.0, tint=0.0):
        s.m = bpy.data.materials.new(name); s.m.use_nodes = True; s.t = s.m.node_tree; s.t.nodes.clear(); s.N = s.t.nodes; s.b = s.N.new('ShaderNodeBsdfPrincipled'); s.o = s.N.new('ShaderNodeOutputMaterial'); s.t.links.new(s.b.outputs[0], s.o.inputs[0])
        s.gp = s.N.new('ShaderNodeAttribute'); s.gp.attribute_name = 'gp'; s.b.inputs['Metallic'].default_value = metal; s.b.inputs['Roughness'].default_value = rough
        s.pack = s.N.new('ShaderNodeCombineColor'); s.pack.name = 'PACK'; s.pack.inputs[0].default_value = tint; s.pack.inputs[1].default_value = rough; s.pack.inputs[2].default_value = metal; s.col = s.N.new('ShaderNodeEmission'); s.col.name = 'COL'
    def noise(s, scale, detail=3, rough=0.55, warp=0.0):
        m = s.N.new('ShaderNodeMapping'); m.inputs['Scale'].default_value = scale if isinstance(scale, tuple) else (scale,) * 3; s.t.links.new(s.gp.outputs['Vector'], m.inputs[0])
        n = s.N.new('ShaderNodeTexNoise'); n.inputs['Scale'].default_value = 1; n.inputs['Detail'].default_value = detail; n.inputs['Roughness'].default_value = rough; n.inputs['Distortion'].default_value = warp; s.t.links.new(m.outputs[0], n.inputs['Vector']); return n.outputs[0]
    def math(s, op, a, b=0.0, c=None):
        n = s.N.new('ShaderNodeMath'); n.operation = op
        for i, v in enumerate([a, b] + ([c] if c is not None else [])):
            if isinstance(v, (int, float)): n.inputs[i].default_value = v
            else: s.t.links.new(v, n.inputs[i])
        return n.outputs[0]
    def ramp(s, f, stops):
        n = s.N.new('ShaderNodeValToRGB'); e = n.color_ramp.elements
        while len(e) < len(stops): e.new(0.5)
        for x, (p, c) in zip(e, stops): x.position = p; x.color = c if isinstance(c, tuple) else rgb(c)
        s.t.links.new(f, n.inputs[0]); return n.outputs[0]
    def mix(s, f, a, b, mode='MIX'):
        n = s.N.new('ShaderNodeMix'); n.data_type = 'RGBA'; n.blend_type = mode; I = n.inputs
        for sock, v in ((I[0], f), (I[6], a), (I[7], b)):
            if isinstance(v, (int, float, tuple)): sock.default_value = v
            else: s.t.links.new(v, sock)
        return n.outputs[2]
    def color(s, c):
        for sock in (s.b.inputs['Base Color'], s.col.inputs[0]):
            if isinstance(c, tuple): sock.default_value = c
            else: s.t.links.new(c, sock)
    def rough(s, f): s.t.links.new(f, s.b.inputs['Roughness']); s.t.links.new(f, s.pack.inputs[1])
    def bump(s, f, h, strength=1.0):
        n = s.N.new('ShaderNodeBump'); n.inputs['Strength'].default_value = strength; n.inputs['Distance'].default_value = h; s.t.links.new(f, n.inputs['Height']); s.t.links.new(n.outputs[0], s.b.inputs['Normal'])


def wood(name='wood', light='#cfa373', dark='#9f7046', rough=0.5, tint=0.0, k=1.0):
    m = Mat(name, rough, 0, tint); warp = m.noise((0.6, 8, 8), 2, 0.5, 0.3)
    ring = m.math('MULTIPLY_ADD', m.math('SINE', m.math('MULTIPLY', warp, 60.0)), 0.5, 0.5); fib = m.noise((5, 260, 260), 4, 0.7); wide = m.noise((0.8, 14, 14), 3, 0.6); pore = m.noise((14, 520, 520), 2, 0.6)
    f = m.math('ADD', m.math('MULTIPLY', ring, 0.16 * k), m.math('ADD', m.math('MULTIPLY', fib, 0.62 * k), m.math('MULTIPLY', wide, 0.38)))
    c = m.ramp(f, [(0.28, light), (0.55, tuple((a + b) / 2 for a, b in zip(rgb(light), rgb(dark)))), (0.86, dark)])
    m.color(m.mix(m.ramp(pore, [(0.60, (0, 0, 0, 1)), (0.72, (0.4 * k,) * 3 + (1,))]), c, tuple(v * 0.45 for v in rgb(dark)[:3]) + (1,)))
    m.rough(m.math('MULTIPLY_ADD', fib, 0.22, rough - 0.11)); m.bump(fib, 0.0004, 0.5); return m.m


def cloth(name='cloth', c='#b9b9b9', rough=0.92, tint=1.0, mottle=0.2, grain=0.0013):
    m = Mat(name, rough, 0, tint); a = m.noise(300, 2, 0.7); b = m.noise(90, 3, 0.6); d = m.noise(6, 2, 0.5); base = rgb(c)
    f = m.math('ADD', m.math('MULTIPLY', a, 0.6), m.math('ADD', m.math('MULTIPLY', b, 0.25), m.math('MULTIPLY', d, 0.15)))
    lo, hi = tuple(v * (1 - mottle * 1.6) for v in base[:3]) + (1,), tuple(min(1, v * (1 + mottle * 1.6)) for v in base[:3]) + (1,)
    m.color(m.ramp(f, [(0.36, lo), (0.64, hi)])); m.bump(m.math('ADD', a, m.math('MULTIPLY', b, 0.8)), grain, 0.7); return m.m


def paint(name='paint', c='#d9d9d9', rough=0.42, tint=1.0, grain=0.05):
    """도장한 나무: 아주 옅은 결"""
    m = Mat(name, rough, 0, tint); fib = m.noise((4, 200, 200), 4, 0.7); ring = m.math('MULTIPLY_ADD', m.math('SINE', m.math('MULTIPLY', m.noise((0.5, 5, 5), 2, 0.5, 0.4), 40.0)), 0.5, 0.5); base = rgb(c)
    f = m.math('ADD', m.math('MULTIPLY', fib, 0.7), m.math('MULTIPLY', ring, 0.3))
    m.color(m.ramp(f, [(0.25, tuple(v * (1 - grain) for v in base[:3]) + (1,)), (0.75, tuple(min(1, v * (1 + grain)) for v in base[:3]) + (1,))])); m.rough(m.math('MULTIPLY_ADD', fib, 0.12, rough - 0.06)); m.bump(f, 0.0003, 0.35); return m.m


def plain(name, c, rough, metal=0.0, tint=0.0):
    m = Mat(name, rough, metal, tint); m.color(rgb(c)); return m.m


def glass():
    """거울: 앱에는 진짜 반사가 없어 은빛 바탕에 비스듬한 빛띠를 옅게 그려 둠"""
    m = Mat('거울', .06, .45); p = m.N.new('ShaderNodeNewGeometry'); d = m.N.new('ShaderNodeVectorMath'); d.operation = 'DOT_PRODUCT'; d.inputs[1].default_value = (1.0, 0, .75); m.t.links.new(p.outputs['Position'], d.inputs[0])
    w = m.math('MULTIPLY_ADD', m.math('SINE', m.math('MULTIPLY', d.outputs['Value'], 9.0)), .5, .5); m.color(m.ramp(w, [(0.0, '#cdd9df'), (0.62, '#d9e3e8'), (0.70, '#e9f0f3'), (1.0, '#f1f6f8')])); return m.m


# ───────── 굽기 ─────────
def only(*o):
    for x in bpy.context.selected_objects: x.select_set(False)
    for x in o: x.hide_set(False); x.select_set(True)
    bpy.context.view_layer.objects.active = o[0]


def join(objs, name):
    only(*objs)
    if len(objs) > 1: bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active; o.name = name; return o


def weighted(o):
    only(o); m = o.modifiers.new('wn', 'WEIGHTED_NORMAL'); m.keep_sharp = True; m.weight = 60; bpy.ops.object.modifier_apply(modifier='wn')


def shrink_hidden(objs, down=0.3):
    """바닥을 보는 면은 그림 자리를 작게"""
    for o in objs:
        bm = bmesh.new(); bm.from_mesh(o.data); uv = bm.loops.layers.uv.active; seen = set(); bm.faces.ensure_lookup_table()
        for f0 in bm.faces:
            if f0 in seen: continue
            isl, st = [], [f0]; seen.add(f0)
            while st:
                f = st.pop(); isl.append(f)
                for l in f.loops:
                    for l2 in l.edge.link_loops:
                        g = l2.face
                        if g in seen: continue
                        a = (l[uv].uv, l.link_loop_next[uv].uv); b = (l2.link_loop_next[uv].uv, l2[uv].uv)
                        if all((x - y).length < 1e-5 for x, y in zip(a, b)): seen.add(g); st.append(g)
            A = sum(f.calc_area() for f in isl) or 1; z = sum(f.normal.z * f.calc_area() for f in isl) / A
            if z < -0.75:
                for f in isl:
                    for l in f.loops: l[uv].uv *= down
        bm.to_mesh(o.data); bm.free()


def bake(out, side=2048, ao=0.22, margin=0.004, samples=48, keep=True):
    if os.environ.get('DRAFT'): side, samples = 1024, 12
    s = bpy.context.scene; lows = [a for a, _ in SOFT]; his = [h for _, hs in SOFT for h in hs]
    for o in [a for a in HARD + lows if not a.data.uv_layers]:
        only(o); bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.0, scale_to_bounds=False, correct_aspect=False); bpy.ops.object.mode_set(mode='OBJECT')
    allo = HARD + lows
    only(*allo); bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.uv.select_all(action='SELECT'); bpy.ops.uv.average_islands_scale(); bpy.ops.object.mode_set(mode='OBJECT')
    say('조각'); shrink_hidden(allo); say('바닥 줄임')
    only(*allo); bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.uv.select_all(action='SELECT'); bpy.ops.uv.pack_islands(margin_method='FRACTION', margin=margin, rotate=True, shape_method='CONVEX' if not os.environ.get('DRAFT') else 'AABB'); bpy.ops.object.mode_set(mode='OBJECT')
    hard = join(HARD, 'hard') if HARD else None; groups = ([(hard, None)] if hard else []) + SOFT
    for o, _ in groups: weighted(o)
    say('펼침', sum(len(o.data.loop_triangles) or 0 for o, _ in groups))
    img = {}
    for k, cs in (('c', 'sRGB'), ('m', 'Non-Color'), ('n', 'Non-Color'), ('ao', 'Non-Color')):
        im = img[k] = bpy.data.images.new(k, side // 2 if k == 'ao' else side, side // 2 if k == 'ao' else side, alpha=False); im.colorspace_settings.name = cs
        im.generated_color = {'c': (0.5, 0.5, 0.5, 1), 'm': (0, 0.8, 0, 1), 'n': (0.5, 0.5, 1, 1), 'ao': (1, 1, 1, 1)}[k]
    mats = [m for m in bpy.data.materials if m.use_nodes and m.node_tree.nodes.get('PACK')]
    def target(im):
        for m in mats:
            N = m.node_tree.nodes; n = N.get('TARGET') or N.new('ShaderNodeTexImage'); n.name = 'TARGET'; n.image = im; N.active = n
    def show(mode):
        for m in mats:
            t = m.node_tree; out_ = next(n for n in t.nodes if n.type == 'OUTPUT_MATERIAL')
            if mode == 'm': e = t.nodes.get('PE') or t.nodes.new('ShaderNodeEmission'); e.name = 'PE'; t.links.new(t.nodes['PACK'].outputs[0], e.inputs[0]); t.links.new(e.outputs[0], out_.inputs[0])
            elif mode == 'c': t.links.new(t.nodes['COL'].outputs[0], out_.inputs[0])
            else: t.links.new(next(n for n in t.nodes if n.type == 'BSDF_PRINCIPLED').outputs[0], out_.inputs[0])
    b = s.render.bake; b.margin = 12; b.use_clear = False; b.normal_space = 'TANGENT'; b.cage_extrusion = 0.012; b.max_ray_distance = 0.05
    everything = [o for o, _ in groups] + his
    for k, typ, sp in (('c', 'EMIT', 4), ('m', 'EMIT', 2), ('n', 'NORMAL', 4)):
        target(img[k]); show(k); s.cycles.samples = sp
        for o, hs in groups:
            for x in everything: x.hide_render = not (x is o or (hs and x in hs))
            only(o, *(hs or [])); b.use_selected_to_active = bool(hs); b.cage_extrusion = o.get('cage', .012); b.max_ray_distance = b.cage_extrusion * 3 + .02; bpy.ops.object.bake(type=typ)
        say('구움', k)
    for x in his: x.hide_render = True
    for o, _ in groups: o.hide_render = False
    one = join([o for o, _ in groups], 'model')
    bpy.ops.mesh.primitive_plane_add(size=8, location=(0, 0, -0.002)); fl = bpy.context.object; only(one); s.world.light_settings.distance = ao; s.cycles.samples = samples; target(img['ao']); show('n'); b.use_selected_to_active = False; bpy.ops.object.bake(type='AO'); say('구움 ao')
    bpy.data.objects.remove(fl)
    for k, im in img.items(): im.file_format = 'PNG'; im.save(filepath=f'{out}_{k}.png')
    one.data.materials.clear(); one.data.materials.append(bpy.data.materials.new('m'));
    for a in [a.name for a in one.data.attributes if a.name == 'gp']: one.data.attributes.remove(one.data.attributes[a])
    for f in one.data.polygons: f.material_index = 0
    co = np.empty(len(one.data.vertices) * 3, np.float32); one.data.vertices.foreach_get('co', co); co = co.reshape(-1, 3); size = np.ptp(co, axis=0)
    one.data.calc_loop_triangles(); tri = len(one.data.loop_triangles); only(one)
    bpy.ops.export_scene.gltf(filepath=out + '.glb', use_selection=True, export_materials='NONE', export_animations=False)
    if keep: bpy.ops.wm.save_as_mainfile(filepath=out + '.blend', compress=True)
    json.dump(dict(size=[round(float(v), 4) for v in size], tri=tri, kb=os.path.getsize(out + '.glb') // 1024, sec=round(time.time() - T0)), open(out + '.json', 'w')); say('끝', size, tri, '면')
