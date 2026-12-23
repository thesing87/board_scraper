"""공의 점을 바깥에서 안쪽으로 쏘아 바위 겉에 붙임. 빗나간 점은 이웃의 평균 거리"""
import bmesh
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def wrap(obj, high, steps):
    h = bmesh.new(); h.from_mesh(high.data); tree = BVHTree.FromBMesh(h); h.free()
    pts = [Vector(c) for c in high.bound_box]; mid = sum(pts, Vector()) / 8; far = max((c - mid).length for c in pts) * 1.3
    ball = bmesh.new(); bmesh.ops.create_icosphere(ball, subdivisions=steps, radius=1); ball.verts.ensure_lookup_table()
    dirs = [v.co.normalized() for v in ball.verts]; r = []
    for d in dirs:
        hit = tree.ray_cast(mid + d * far, -d)
        r.append((hit[0] - mid).length if hit[0] else None)
    near = [[e.other_vert(v).index for e in v.link_edges] for v in ball.verts]
    for _ in range(3):                                          # 틈으로 들어가 버린 점(이웃보다 훨씬 안쪽)과 빗나간 점 메우기
        for i, n in enumerate(near):
            q = sorted(r[k] for k in n if r[k]); m = q[len(q) // 2] if q else far / 2
            if not r[i] or r[i] < m * .82: r[i] = m
    for v, d, x in zip(ball.verts, dirs, r): v.co = mid + d * x
    ball.to_mesh(obj.data); ball.free()
