"""Pixal3D가 만든 큰 모델(약 70만 면)을 웹에서 가볍게 쓸 GLB로: 바로 세우고, 정면을 +z로 맞추고, 면을 줄이고, 색·거칠기·요철을 다시 구워 WebP로.
blender -b --factory-startup --python-exit-code 3 -P web.py -- <일 폴더> {"src":..., "out":..., "faces":8000, "side":1024, "turn":true}"""
import json
import math
import os
import shutil
import sys

sys.path.insert(0, r'E:\git\board_scraper\pc_agent'); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import numpy as np
import tidy
from mathutils import Matrix

O, D = tidy.OPTIONS, tidy.FOLDER
os.makedirs(D, exist_ok=True)
shutil.copyfile(O['src'], tidy.path('raw.glb'))
scene, high = tidy.load()
if O.get('upright', True):
    tidy.stand(high)


def spin(p, a):
    c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
    return p @ np.array([[c, s], [-s, c]])


if O.get('turn', True):
    # 위에서 본 바닥 모양을 가장 꽉 감싸는 네모가 반듯해지도록 돌림 (그림이 왼쪽 앞에서 본 것이라 60도 안에서 가장 작은 네모)
    p = tidy.points(high.data)[:, :2]
    p = p[np.random.default_rng(1).choice(len(p), min(len(p), 40000), replace=False)]
    lo, hi = O.get('range', [-60, 30])
    found = sorted((float(np.ptp(q[:, 0]) * np.ptp(q[:, 1])), float(a)) for a in np.arange(lo, hi + .5, .5) for q in [spin(p, a)])
    tidy.result['turn'] = found[0][1]
    tidy.say(f'turn {found[:3]}')
    high.matrix_world = Matrix.Rotation(math.radians(found[0][1]), 4, 'Z')
    bpy.ops.object.transform_apply(rotation=True)
size = tidy.to_origin(high)
tidy.result['size'] = [round(v, 4) for v in size]
high.data.shade_smooth()
scene.render.engine = 'CYCLES'
tidy.use_gpu(scene)
import inspect
import bmesh
m = bmesh.new(); m.from_mesh(high.data); before = len(m.verts)                    # 그림 펼친 선마다 끊어진 점을 이어 붙임 (안 이으면 줄일 때 갈라짐)
bmesh.ops.remove_doubles(m, verts=m.verts, dist=max(size) * 1e-5); edge = sum(e.is_boundary for e in m.edges)
tidy.say(f'weld {before} -> {len(m.verts)}, open edges {edge}'); m.to_mesh(high.data); m.free()
if O.get('ball'):                                             # 바위: 공을 겉에 씌움 (늘 빈틈없음)
    code = inspect.getsource(tidy.lighter)
    i, j = code.index("    if len(obj.data.polygons) > OPTIONS['faces']:"), code.index("    mesh = obj.data")
    exec(code[:i] + """    import wrap_ball
    wrap_ball.wrap(obj, high, OPTIONS['ball'])
""" + code[j:], tidy.__dict__)
if O.get('voxel'):                                            # 구멍 많고 얇은 것(굴뚝, 갈비뼈): 작은 네모로 다시 짜서 틈을 메운 뒤 줄임
    code = inspect.getsource(tidy.lighter)
    i = code.index("    if len(obj.data.polygons) > OPTIONS['faces']:")
    exec(code[:i] + """    r = obj.modifiers.new('thick', 'SOLIDIFY'); r.thickness = max(obj.dimensions) * OPTIONS['voxel'] * 2.2; r.offset = 0; bpy.context.view_layer.objects.active = obj; bpy.ops.object.modifier_apply(modifier='thick')
    r = obj.modifiers.new('voxel', 'REMESH'); r.mode = 'VOXEL'; r.voxel_size = max(obj.dimensions) * OPTIONS['voxel']; bpy.context.view_layer.objects.active = obj; bpy.ops.object.modifier_apply(modifier='voxel')
""" + code[i:], tidy.__dict__)
obj = tidy.lighter(scene, high, max(size) * O.get('cage', 2.5))
tidy.result['faces'] = len(obj.data.polygons)
tidy.only(obj)
# 틈새 그늘(쿠션 사이, 다리 안쪽): 줄인 모델에서 구워 색에 곱함 (finish.py가 함)
shade = bpy.data.images.new('ao', 512, 512)
node = obj.data.materials[0].node_tree.nodes.new('ShaderNodeTexImage')
node.image = shade
obj.data.materials[0].node_tree.nodes.active = node
scene.cycles.samples = 48
scene.render.bake.use_selected_to_active = False
if not scene.world:
    scene.world = bpy.data.worlds.new('ao')
scene.world.light_settings.distance = max(size) * O.get('ao', .22)
bpy.ops.mesh.primitive_plane_add(size=max(size) * 4, location=(0, 0, -.002))
floor = bpy.context.object
tidy.only(obj)
tidy.on_any_device(scene, lambda: bpy.ops.object.bake(type='AO'))
shade.file_format = 'PNG'
shade.save(filepath=O['out'][:-4] + '_ao.png')
obj.data.materials[0].node_tree.nodes.remove(node)
bpy.data.objects.remove(floor)
tidy.only(obj)
tidy.say('baked ao')
bpy.ops.export_scene.gltf(filepath=O['out'], use_selection=True, export_image_format='WEBP', export_image_quality=O.get('q', 82))
if O.get('views'):
    tidy.studio(scene, size)
    for i in (0, 1):
        shutil.copyfile(tidy.path(f'view_{i}.png'), f"{O['views']}_{i}.png")
tidy.result['kb'] = os.path.getsize(O['out']) // 1024
with open(O['out'][:-4] + '.json', 'w') as f:
    json.dump(tidy.result, f)
tidy.say(f'done {tidy.result}')
