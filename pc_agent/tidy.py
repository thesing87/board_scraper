"""3D 모델 다듬기: agent.py가 Blender를 화면 없이 불러 실행 (blender -b --factory-startup --python-exit-code 3 -P tidy.py -- <폴더> <설정 JSON>)

폴더의 raw.glb(Pixal3D가 만든 약 70만 면)를 바로 세우고(upright), 면을 faces개쯤으로 줄이고, 색·금속·요철을 side 크기의 그림으로 다시 구움.
같은 폴더에 model.glb · model.blend · model.stl(줄이기 전 모양, 가장 긴 쪽 print_mm) · view_0~3.png(앞·왼쪽·뒤·오른쪽) · result.json을 남김.

바로 세우기: 모델을 감싼 볼록한 겉면에서 아래쪽 35도 안의 가장 넓은 평평한 면을 바닥으로 봄 (내려다본 사진이면 모델이 앞으로 기울어 나옴).
그런 면이 뚜렷하지 않으면(공, 나는 새) 그대로 둠.
설정에 paint가 있으면 다듬는 대신, 이미 다듬은 model.blend의 색과 금속·거칠기를 새로 칠한 color.jpg·metal.jpg로 바꿔 model.glb·model.blend·네 방향 그림을 다시 남김.
설정에 part가 있으면 나눠 만드는 부품 하나: 네 방향 그림 대신 뼈대를 만들 때 쓸 mesh.npz를 남김. print_faces가 있으면 STL도 그만큼으로 줄임. thin_faces가 있으면 벽이 얇은 것은 faces 대신 그만큼 남김. 조립은 assemble.py가 이 파일의 함수를 빌려서 함."""
import json
import math
import os
import sys
import time

import bmesh
import bpy
import numpy as np
from mathutils import Vector

FOLDER, OPTIONS = sys.argv[sys.argv.index('--') + 1], json.loads(sys.argv[sys.argv.index('--') + 2])
STARTED = time.time()
FLOOR_SHARE = 0.12            # 바닥으로 볼 면이 위에서 본 크기의 이만큼은 되어야 세움
FLOOR_BEND = 5                # 바닥이 살짝 둥글어도(신발 밑창) 이 각도 안은 한 면으로 봄
THIN_WALL, THIN_SHARE = 0.01, 0.3      # 겉면의 이만큼이 크기의 1%보다 얇은 벽이면 얇은 것으로 봄 (속이 빈 배낭 0.6, 속이 찬 배낭 0.1)
FLOOR_CUT = 0.006             # 세운 뒤 바닥을 평평하게 자르는 높이 (키의 비율)
result = {}


def path(name):
    return os.path.join(FOLDER, name)


def say(text):
    print(f'tidy {time.time() - STARTED:.0f}s {text}', flush=True)


def points(mesh):
    out = np.empty(len(mesh.vertices) * 3, 'f4')
    mesh.vertices.foreach_get('co', out)
    return out.reshape(-1, 3)


def triangles(mesh):
    mesh.calc_loop_triangles()
    out = np.empty(len(mesh.loop_triangles) * 3, 'i4')
    mesh.loop_triangles.foreach_get('vertices', out)
    return out.reshape(-1, 3)


def edit(mesh, work):
    b = bmesh.new()
    b.from_mesh(mesh)
    work(b)
    b.to_mesh(mesh)
    b.free()
    mesh.update()


def only(obj):
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def shader(material, kind='BSDF_PRINCIPLED'):
    return next(n for n in material.node_tree.nodes if n.type == kind)


def nodes(owner):
    if not owner.node_tree:
        owner.use_nodes = True
    return owner.node_tree


def load():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=path('raw.glb'))
    scene = bpy.context.scene
    obj = next(o for o in scene.objects if o.type == 'MESH')
    world = obj.matrix_world.copy()
    obj.parent, obj.matrix_world = None, world
    for other in list(scene.objects):
        if other is not obj:
            bpy.data.objects.remove(other)
    only(obj)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    edit(obj.data, lambda b: bmesh.ops.remove_doubles(b, verts=b.verts, dist=1e-6))
    return scene, obj


def floor_side(mesh):
    """서 있을 바닥 면이 보는 쪽과, 그 면의 크기를 위에서 본 크기로 나눈 값. 없으면 (None, 0)"""
    b = bmesh.new()
    for p in points(mesh):
        b.verts.new(p)
    hull = bmesh.ops.convex_hull(b, input=b.verts, use_existing_faces=False)['geom']
    b.normal_update()
    middle = sum((v.co for v in hull if isinstance(v, bmesh.types.BMVert)), Vector()) / sum(isinstance(v, bmesh.types.BMVert) for v in hull)
    sides = []
    for f in b.faces:
        out = f.normal if f.normal.dot(f.calc_center_median() - middle) > 0 else -f.normal
        sides.append((f.calc_area(), out.copy()))
    b.free()
    below = sum(a * -n.z for a, n in sides if n.z < 0)
    down = [(a, n) for a, n in sides if n.z < -math.cos(math.radians(35))]
    if not down or not below:
        return None, 0
    close = math.cos(math.radians(FLOOR_BEND))
    best = max(down, key=lambda s: sum(a for a, n in down if n.dot(s[1]) > close))[1]
    same = [(a, n) for a, n in down if n.dot(best) > close]
    return sum((n * a for a, n in same), Vector()).normalized(), sum(a for a, _ in same) / below


def stand(obj):
    """바로 세우고 바닥을 평평하게 자름"""
    side, share = floor_side(obj.data)
    down = Vector((0, 0, -1))
    result['floor'] = round(share, 3)
    if side is None or share < FLOOR_SHARE:
        say(f'no clear floor ({share:.2f}): left as it is')
        return
    result['tilt'] = round(math.degrees(side.angle(down)), 1)
    obj.matrix_world = side.rotation_difference(down).to_matrix().to_4x4()
    bpy.ops.object.transform_apply(rotation=True)
    z = points(obj.data)[:, 2]
    at = float(z.min() + FLOOR_CUT * np.ptp(z))

    def cut(b):
        bmesh.ops.bisect_plane(b, geom=b.verts[:] + b.edges[:] + b.faces[:], plane_co=(0, 0, at), plane_no=(0, 0, 1), clear_inner=True)
        made = bmesh.ops.holes_fill(b, edges=[e for e in b.edges if len(e.link_faces) == 1], sides=0)
        bmesh.ops.triangulate(b, faces=made['faces'])
    edit(obj.data, cut)


def to_origin(obj):
    co = points(obj.data)
    low, high = co.min(0), co.max(0)
    obj.location = (-(low[0] + high[0]) / 2, -(low[1] + high[1]) / 2, -low[2])
    bpy.ops.object.transform_apply(location=True)
    return Vector(high - low)


def thin_share(obj):
    """벽이 얇은 겉면의 비율: 겉면의 점 4000개에서 안쪽으로 곧장 갔을 때 크기의 THIN_WALL 안에서 반대쪽 벽에 닿는 것"""
    co, tri = points(obj.data), triangles(obj.data)
    corner = co[tri]
    normal = np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0]).astype(float)
    area = np.linalg.norm(normal, axis=1)
    picked = np.random.default_rng(1).choice(len(tri), 4000, p=area / area.sum())
    size = float(np.ptp(co, axis=0).max())
    bpy.context.view_layer.update()
    into = -normal[picked] / area[picked, None]
    start = corner[picked].mean(1) + into * size * 1e-4
    return sum(obj.ray_cast(a, b, distance=size * THIN_WALL)[0] for a, b in zip(start.tolist(), into.tolist())) / len(picked)


def use_gpu(scene):
    cards = bpy.context.preferences.addons['cycles'].preferences
    for kind in ('OPTIX', 'CUDA'):
        try:
            cards.compute_device_type = kind
            cards.get_devices()
        except Exception:
            continue
        mine = [d for d in cards.devices if d.type == kind]
        if mine:
            for d in cards.devices:
                d.use = d in mine
            scene.cycles.device = 'GPU'
            return
    say('no graphics card: using the processor')


def on_any_device(scene, work):
    """그래픽 메모리가 모자라는 등으로 실패하면 CPU로 한 번 더"""
    try:
        work()
    except RuntimeError as e:
        if scene.cycles.device != 'GPU':
            raise
        say(f'graphics card failed, using the processor: {e}')
        scene.cycles.device = 'CPU'
        work()


def lighter(scene, high, tall):
    """면을 줄이고 새로 펼친 뒤, 원래 모델에서 색·금속·요철을 구움"""
    obj = high.copy()
    obj.data = high.data.copy()
    obj.name = obj.data.name = 'AI 모델'
    scene.collection.objects.link(obj)
    only(obj)
    if len(obj.data.polygons) > OPTIONS['faces']:
        less = obj.modifiers.new('less', 'DECIMATE')
        less.ratio = OPTIONS['faces'] / len(obj.data.polygons)
        bpy.ops.object.modifier_apply(modifier=less.name)
    mesh = obj.data
    mesh.shade_smooth()
    mesh.validate()
    while mesh.uv_layers:
        mesh.uv_layers.remove(mesh.uv_layers[0])
    mesh.uv_layers.new(name='UV')
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(70), island_margin=0.0008)
    bpy.ops.object.mode_set(mode='OBJECT')
    say(f'{len(mesh.polygons)} faces')

    source = high.data.materials[0]
    tree, base = source.node_tree, shader(source)
    end = shader(source, 'OUTPUT_MATERIAL').inputs['Surface']
    whole = end.links[0].from_socket
    link = tree.links.new

    def value(name):                                       # 그 칸에 이어진 그림, 없으면 적힌 값
        slot = base.inputs[name]
        if slot.links:
            return slot.links[0].from_socket
        plain = tree.nodes.new('ShaderNodeRGB' if name == 'Base Color' else 'ShaderNodeValue')
        plain.outputs[0].default_value = slot.default_value
        return plain.outputs[0]
    glow, pack = tree.nodes.new('ShaderNodeEmission'), tree.nodes.new('ShaderNodeCombineColor')
    pack.inputs['Red'].default_value = 1
    link(value('Roughness'), pack.inputs['Green'])
    link(value('Metallic'), pack.inputs['Blue'])
    color = value('Base Color')

    material = bpy.data.materials.new('AI 모델')
    new = nodes(material)
    skin = shader(material)
    mesh.materials.clear()
    mesh.materials.append(material)
    scene.cycles.samples = 4
    bake = scene.render.bake
    bake.use_selected_to_active, bake.cage_extrusion, bake.max_ray_distance, bake.margin = True, 0.0047 * tall, 0.012 * tall, 6
    high.select_set(True)
    for name, title in (('color', '색'), ('metal', '금속과 거칠기'), ('bumps', '요철')):
        picture = bpy.data.images.new(name, OPTIONS['side'], OPTIONS['side'])
        if name != 'color':
            picture.colorspace_settings.name = 'Non-Color'
        node = new.nodes.new('ShaderNodeTexImage')
        node.image = picture
        new.nodes.active = node
        if name == 'bumps':
            link(whole, end)
            on_any_device(scene, lambda: bpy.ops.object.bake(type='NORMAL'))
        else:
            link(color if name == 'color' else pack.outputs[0], glow.inputs['Color'])
            link(glow.outputs[0], end)
            on_any_device(scene, lambda: bpy.ops.object.bake(type='EMIT'))
        # JPEG로 바꿔 넣음: .blend가 38MB에서 10MB쯤으로 줄고, GLB에도 그대로 들어감
        picture.file_format = 'JPEG'
        picture.save(filepath=path(name + '.jpg'), quality=93)
        node.image = bpy.data.images.load(path(name + '.jpg'))
        node.image.name = title
        node.image.colorspace_settings.name = 'sRGB' if name == 'color' else 'Non-Color'
        node.image.pack()
        bpy.data.images.remove(picture)
        if name == 'color':
            new.links.new(node.outputs['Color'], skin.inputs['Base Color'])
        elif name == 'metal':
            split = new.nodes.new('ShaderNodeSeparateColor')
            new.links.new(node.outputs['Color'], split.inputs[0])
            new.links.new(split.outputs['Green'], skin.inputs['Roughness'])
            new.links.new(split.outputs['Blue'], skin.inputs['Metallic'])
        else:
            relief = new.nodes.new('ShaderNodeNormalMap')
            new.links.new(node.outputs['Color'], relief.inputs['Color'])
            new.links.new(relief.outputs['Normal'], skin.inputs['Normal'])
        say(f'baked {name}')
    bpy.data.objects.remove(high)
    bpy.data.orphans_purge(do_recursive=True)
    return obj


def studio(scene, size):
    """조명과 카메라. 네 방향 그림을 그리고, .blend에도 남겨 바로 렌더링할 수 있게"""
    world = bpy.data.worlds.new('빛')
    scene.world = world
    tree = nodes(world)
    sky = shader(world, 'BACKGROUND')
    where, split = tree.nodes.new('ShaderNodeTexCoord'), tree.nodes.new('ShaderNodeSeparateXYZ')
    height, tone = tree.nodes.new('ShaderNodeMapRange'), tree.nodes.new('ShaderNodeValToRGB')
    height.inputs['From Min'].default_value = -1
    steps = tone.color_ramp.elements
    steps[0].position, steps[0].color = 0.3, (0.3, 0.3, 0.3, 1)
    steps[1].position, steps[1].color = 0.85, (1, 1, 1, 1)
    tree.links.new(where.outputs['Generated'], split.inputs[0])
    tree.links.new(split.outputs['Z'], height.inputs['Value'])
    tree.links.new(height.outputs[0], tone.inputs[0])
    tree.links.new(tone.outputs[0], sky.inputs['Color'])
    sky.inputs['Strength'].default_value = 0.9
    lens = bpy.data.cameras.new('카메라')
    camera = bpy.data.objects.new('카메라', lens)
    scene.collection.objects.link(camera)
    scene.camera = camera
    lamps = []
    for name, turn, power in (('주 조명', (50, 0, -35), 2.6), ('보조 조명', (60, 0, 60), 1.0)):
        lamp = bpy.data.objects.new(name, bpy.data.lights.new(name, 'SUN'))
        lamp.data.energy, lamp.data.angle = power, math.radians(20)
        lamp.rotation_euler = [math.radians(a) for a in turn]
        scene.collection.objects.link(lamp)
        lamps.append(lamp)

    span = max(size) * 1.12
    far = span * 4
    lens.lens, lens.clip_start, lens.clip_end = lens.sensor_width * far / span, far / 100, far * 10
    middle = Vector((0, 0, size.z / 2))
    render = scene.render
    render.resolution_x = render.resolution_y = 640
    render.film_transparent = True
    render.image_settings.file_format, render.image_settings.color_mode = 'PNG', 'RGBA'
    scene.view_settings.view_transform = 'Standard'
    scene.cycles.samples, scene.cycles.use_denoising = 32, True

    def look(turn):                                        # 조명도 카메라를 따라 돌려 뒷면이 어둡지 않게
        a = math.radians(turn)
        camera.location = middle + Vector((math.sin(a), -math.cos(a), 0)) * far
        camera.rotation_euler = (middle - camera.location).to_track_quat('-Z', 'Y').to_euler()
        for lamp, z in zip(lamps, (-35, 60)):
            lamp.rotation_euler.z = math.radians(z + turn)
    for i, turn in enumerate((0, 90, 180, 270)):
        look(turn)
        render.filepath = path(f'view_{i}.png')
        on_any_device(scene, lambda: bpy.ops.render.render(write_still=True))
    look(0)


def finish(obj):
    """.blend와 result.json을 남김"""
    for screen in bpy.data.screens:                        # 열자마자 색이 보이게
        for area in screen.areas:
            for space in area.spaces:
                if space.type == 'VIEW_3D':
                    space.shading.type = 'MATERIAL'
    only(obj)
    bpy.ops.wm.save_as_mainfile(filepath=path('model.blend'), compress=True)
    result['seconds'] = round(time.time() - STARTED)
    with open(path('result.json'), 'w', encoding='utf-8') as f:
        json.dump(result, f)
    say(f'done {result}')


def paint():
    """새로 칠한 색과 금속·거칠기로 갈아 끼움. 모양과 요철, STL은 그대로"""
    with open(path('result.json'), encoding='utf-8') as f:
        result.update(json.load(f))
    bpy.ops.wm.open_mainfile(filepath=path('model.blend'))
    scene = bpy.context.scene
    obj = next(o for o in scene.objects if o.type == 'MESH')
    for file, title in (('color', '색'), ('metal', '금속과 거칠기')):
        node = next(n for n in obj.data.materials[0].node_tree.nodes if n.type == 'TEX_IMAGE' and n.image.name == title)
        old = node.image
        space = old.colorspace_settings.name
        bpy.data.images.remove(old)
        node.image = bpy.data.images.load(path(file + '.jpg'))
        node.image.name = title
        node.image.colorspace_settings.name = space
        node.image.pack()
    if OPTIONS.get('soft'):                                # 천·털·가죽: 금속이 아닌 곳의 반사를 0.3배로 (금속의 반사는 그대로)
        shader(obj.data.materials[0]).inputs['Specular IOR Level'].default_value = 0.15
    only(obj)
    bpy.ops.export_scene.gltf(filepath=path('model.glb'), use_selection=True, export_image_format='AUTO')
    say('painted glb saved')
    if not OPTIONS.get('part'):
        for other in list(scene.objects):                  # 조명과 카메라는 studio가 새로 놓음
            if other is not obj:
                bpy.data.objects.remove(other)
        bpy.data.worlds.remove(scene.world)
        bpy.data.orphans_purge(do_recursive=True)
        use_gpu(scene)
        co = points(obj.data)
        studio(scene, Vector((co.max(0) - co.min(0)).tolist()))
    finish(obj)


def main():
    if OPTIONS.get('paint'):
        paint()
        return
    scene, high = load()
    result['from'] = len(high.data.polygons)
    say(f"{result['from']} faces read")
    if OPTIONS['upright']:
        stand(high)
    size = to_origin(high)
    high.data.shade_smooth()
    if OPTIONS.get('thin_faces'):
        result['thin'] = round(thin_share(high), 2)
        if result['thin'] > THIN_SHARE:
            OPTIONS['faces'] = OPTIONS['thin_faces']
        say(f"thin walls {result['thin']}: {OPTIONS['faces']} faces")
    count, most = len(triangles(high.data)), OPTIONS.get('print_faces')
    if most and count > most:                              # 작은 부품은 프린트용도 줄임 (조립한 STL이 100MB를 넘지 않게)
        high.modifiers.new('print', 'DECIMATE').ratio = most / count
    bpy.ops.wm.stl_export(filepath=path('model.stl'), global_scale=OPTIONS['print_mm'] / max(size), export_selected_objects=True, apply_modifiers=True)
    high.modifiers.clear()
    result['print_scale'] = OPTIONS['print_mm'] / max(size)
    say('stl saved')
    scene.render.engine = 'CYCLES'
    use_gpu(scene)
    obj = lighter(scene, high, size.z)
    result['faces'] = len(obj.data.polygons)
    only(obj)
    bpy.ops.export_scene.gltf(filepath=path('model.glb'), use_selection=True, export_image_format='AUTO')
    say('glb saved')
    if OPTIONS.get('part'):
        np.savez(path('mesh.npz'), vertices=points(obj.data), faces=triangles(obj.data))
    else:
        studio(scene, size)
    finish(obj)


if __name__ == '__main__':
    main()
