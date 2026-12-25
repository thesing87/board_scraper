"""맡긴 블렌더 일: agent.py가 상자(box.py) 안의 Blender로 실행 (blender -b --factory-startup -P blend.py -- <폴더>)

폴더의 plan.json {base: 이어 고칠 장면이 있는지, files: [받은 3D 파일], view: 그림으로 뽑을 때만}을 읽고
- 만들기: 장면(base.blend 또는 빈 장면)을 열고 받은 파일을 넣은 뒤 script.py를 돌림. 끝나면 model.blend·model.glb·model.stl·light.glb(화면용),
  비스듬히 본 모습(hero.jpg)과 그것에 네 방향을 더한 것(small.jpg, Claude에게)을 만듦
- 그림 뽑기(view): 장면을 바꾸지 않고 한 장 그림 (image.png, preview.jpg, small.jpg)
결과는 result.json에. 코드가 틀렸으면 {error: 까닭}만 적고 아무것도 남기지 않음. ran 파일은 '코드는 끝나고 마무리하는 중'이라는 표시.

이 프로그램도 맡긴 코드와 같은 상자, 같은 Blender 안에서 돌므로 여기서 만든 것은 agent.py가 다시 확인함"""
import json
import math
import os
import sys
import traceback
import warnings

import bpy
import mathutils
import numpy as np
from mathutils import Vector

# 상자(box.py) 안에서는 '나만 쓰기'(0o700)로 만든 임시 폴더에 들어가지 못해 무늬가 든 GLB를 저장하다 멈춤: 보통 폴더로 만듦
_mkdir = os.mkdir
os.mkdir = lambda path, mode=0o777, **more: _mkdir(path, **more)

HERE = sys.argv[sys.argv.index('--') + 1]
at = lambda name: os.path.join(HERE, name)
SHAPES = {'square': (1, 1), 'landscape': (16, 9), 'portrait': (9, 16)}
QUALITY = {'fast': (1024, 64), 'fine': (1920, 256)}      # 긴 쪽의 점 수, 표본 수
BACK = '#ECEEF2'                                         # 화면(ai.css)의 3D 바탕과 같은 색
FLOORS = ('floor', 'ground', 'backdrop', 'background', '바닥', '배경')      # 이런 이름의 물체는 그리되, 크기를 맞출 때는 셈하지 않음
MANY_FACES = 3_000_000                                   # 넘으면 GLB·STL은 만들지 않음
SAID = 6000


class Said:
    """맡긴 코드가 print한 것 (끝의 SAID자)"""

    def __init__(self):
        self.text = ''

    def write(self, text):
        self.text = (self.text + str(text))[-SAID:]
        return len(text)

    def flush(self):
        pass


def bring(path, name):
    """받은 3D 파일을 그 이름의 모음(collection)에 넣음"""
    before, ext = set(bpy.data.objects), os.path.splitext(path)[1]
    if ext == '.blend':
        with bpy.data.libraries.load(path) as (inside, wanted):
            wanted.objects = inside.objects
        for o in wanted.objects:
            if o:
                bpy.context.scene.collection.objects.link(o)
    elif ext == '.glb':
        bpy.ops.import_scene.gltf(filepath=path)
    else:
        {'.fbx': bpy.ops.wm.fbx_import, '.obj': bpy.ops.wm.obj_import, '.stl': bpy.ops.wm.stl_import}[ext](filepath=path)
    box = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(box)
    for o in set(bpy.data.objects) - before:
        for old in list(o.users_collection):
            old.objects.unlink(o)
        box.objects.link(o)


def open_scene(plan):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if plan['base']:
        bpy.ops.wm.open_mainfile(filepath=at('base.blend'), load_ui=False, use_scripts=False)
    scene = bpy.context.scene
    if not plan['base']:
        scene.unit_settings.system, scene.unit_settings.length_unit = 'METRIC', 'METERS'
    bpy.context.preferences.filepaths.file_preview_type = 'NONE'
    return scene


def seen():
    """그려지는 것들 [(이름, 세계의 모서리 여덟 점, 면 수)]. 복제해 놓은 것(instance)까지"""
    graph, out = bpy.context.evaluated_depsgraph_get(), []
    for i in graph.object_instances:
        o = i.object
        if o.type not in ('MESH', 'CURVE', 'CURVES', 'SURFACE', 'FONT', 'META', 'POINTCLOUD', 'VOLUME') or not (i.show_self or i.is_instance) or o.original.hide_render:
            continue
        faces = len(o.data.polygons) if o.type == 'MESH' else 0
        if o.type == 'MESH' and not len(o.data.vertices):
            continue
        world = i.matrix_world.copy()
        out.append((o.original.name, [world @ Vector(c) for c in o.bound_box], faces))
    return out


def span(points):
    return [(min(p[i] for p in points), max(p[i] for p in points)) for i in range(3)]


def describe(things):
    """이름마다 크기와 자리 (Claude가 이어서 고칠 때 봄)"""
    named = {}
    for name, corners, faces in things:
        one = named.setdefault(name, [[], 0, 0])
        one[0] += corners
        one[1] += faces
        one[2] += 1
    out = []
    for name, (corners, faces, count) in list(named.items())[:40]:
        box = span(corners)
        out.append({'name': name, 'size': [round(b - a, 3) for a, b in box], 'at': [round((a + b) / 2, 3) for a, b in box], 'count': count})
    return out, len(named)


# ---- 그리기
def use_gpu(scene):
    cards = bpy.context.preferences.addons['cycles'].preferences
    for kind in ('OPTIX', 'CUDA'):
        try:
            cards.compute_device_type = kind
            cards.refresh_devices()
        except TypeError:
            continue
        for d in cards.devices:
            d.use = d.type == kind
        if any(d.use for d in cards.devices):
            scene.cycles.device = 'GPU'
            return


def draw(scene, path, size, samples, seconds):
    scene.render.engine = 'CYCLES'
    scene.render.resolution_x, scene.render.resolution_y = size
    scene.render.resolution_percentage = 100
    scene.render.use_border = scene.render.use_crop_to_border = False
    scene.cycles.samples, scene.cycles.use_denoising, scene.cycles.time_limit = samples, True, seconds
    scene.render.use_compositing = scene.render.use_sequencer = False
    if hasattr(scene.render.image_settings, 'media_type'):
        scene.render.image_settings.media_type = 'IMAGE'
    scene.render.image_settings.file_format, scene.render.image_settings.color_mode = 'PNG', 'RGBA'
    scene.render.filepath = path
    try:
        bpy.ops.render.render(write_still=True)
    except RuntimeError:                                 # 그래픽 메모리가 모자람: 느려도 프로세서로
        if scene.cycles.device != 'GPU':
            raise
        scene.cycles.device, scene.cycles.samples = 'CPU', min(samples, 32)
        bpy.ops.render.render(write_still=True)


def studio(scene, color=True):
    """장면의 빛 대신 고른 빛. 색은 물체의 색 그대로 보이게"""
    for o in scene.objects:
        if o.type == 'LIGHT':
            o.hide_render = True
    world = scene.world = bpy.data.worlds.new('yeye')
    world.use_nodes = True
    back = next((n for n in world.node_tree.nodes if n.type == 'BACKGROUND'), None)
    if back:
        back.inputs[0].default_value, back.inputs[1].default_value = (1, 1, 1, 1), .6
    for turn, strength in (((50, 0, -35), 2.2), ((60, 0, 65), .7), ((60, 0, 190), 1.0)):
        light = bpy.data.lights.new('yeye', 'SUN')
        light.energy, light.angle = strength, math.radians(12)
        o = bpy.data.objects.new('yeye', light)
        o.rotation_euler = [math.radians(a) for a in turn]
        scene.collection.objects.link(o)
    scene.view_settings.view_transform, scene.view_settings.look = 'Standard', 'None'
    scene.view_settings.exposure, scene.view_settings.gamma = 0, 1


def aim(scene, points, turn, up, size, zoom=1.0):
    """turn: 0 앞(-Y 쪽), 90 오른쪽(+X 쪽). up: 위에서 내려다보는 각도. points가 화면에 꽉 차는 거리에 카메라를 둠"""
    lens = bpy.data.cameras.new('yeye')
    camera = bpy.data.objects.new('yeye', lens)
    scene.collection.objects.link(camera)
    scene.camera = camera
    turn, up = math.radians(turn), math.radians(up)
    away = Vector((math.sin(turn) * math.cos(up), -math.cos(turn) * math.cos(up), math.sin(up)))
    look = (-away).to_track_quat('-Z', 'Y')
    middle = Vector([(a + b) / 2 for a, b in span(points)])
    lens.sensor_fit, lens.angle = ('HORIZONTAL' if size[0] >= size[1] else 'VERTICAL'), math.radians(28)
    long, wide = math.tan(math.radians(14)), size[0] / size[1]
    tx, ty = (long, long / wide) if wide >= 1 else (long * wide, long)
    back = look.inverted()
    near = [back @ (p - middle) for p in points]
    far = max(max(abs(p.x) / tx, abs(p.y) / ty) + p.z for p in near) * 1.08 / zoom
    reach = max((p.length for p in near), default=1)
    far = max(far, reach * 1e-3, 1e-4)
    camera.location, camera.rotation_mode, camera.rotation_quaternion = middle + away * far, 'QUATERNION', look
    lens.clip_start, lens.clip_end = max(far / 1000, 1e-5), (far + reach) * 20 + 100


def pixels(path):
    """그림을 [세로][가로][RGBA] 0~1로 (아래 줄부터)"""
    image = bpy.data.images.load(path)
    image.colorspace_settings.name = 'Non-Color'
    w, h = image.size
    out = np.empty(w * h * 4, 'float32')
    image.pixels.foreach_get(out)
    bpy.data.images.remove(image)
    return out.reshape(h, w, 4)


def flat(picture):
    """투명한 바탕을 화면의 바탕색으로"""
    back = np.array([int(BACK[i:i + 2], 16) / 255 for i in (1, 3, 5)], 'float32')
    out = np.ones_like(picture)
    out[..., :3] = picture[..., :3] * picture[..., 3:] + back * (1 - picture[..., 3:])
    return out


def shrink(picture, side):
    """긴 쪽이 side를 넘지 않게 (넓이 평균)"""
    h, w = picture.shape[:2]
    scale = min(1, side / max(w, h))
    if scale == 1:
        return picture
    for axis, (old, new) in enumerate(((h, max(1, round(h * scale))), (w, max(1, round(w * scale))))):
        edges = np.linspace(0, old, new + 1)
        total = np.concatenate([np.zeros_like(picture.take([0], axis)), picture.cumsum(axis, 'float64')], axis)
        low = np.floor(edges).astype(int)
        part = (edges - low).reshape([-1 if i == axis else 1 for i in range(3)])
        value = total.take(low, axis) * (1 - part) + total.take(np.minimum(low + 1, old), axis) * part
        picture = (np.diff(value, axis=axis) * (new / old)).astype('float32')
    return picture


def save_jpeg(picture, path, side, quality, most=None):
    """most: 이 바이트 안에 들도록 줄여 가며"""
    for side, quality in ((side, quality),) if not most else ((side, quality), (side, quality - 15), (side * 4 // 5, quality - 20), (side * 3 // 5, quality - 25)):
        small = np.clip(shrink(picture, side), 0, 1)
        h, w = small.shape[:2]
        image = bpy.data.images.new('yeye', w, h, alpha=False)
        image.colorspace_settings.name = 'Non-Color'
        image.pixels.foreach_set(small.astype('float32').ravel())
        image.filepath_raw, image.file_format = path, 'JPEG'
        image.save(quality=quality)
        bpy.data.images.remove(image)
        if not most or os.path.getsize(path) <= most:
            return


# ---- 내보내기
def plain_colors():
    """마디로 만든 색(나뭇결 같은 것)은 GLB에 담기지 않아 하얗게 나옴: 이어진 색들의 평균을 그 재질의 색으로 적어 둠"""
    def colors(node, seen_nodes):
        if node in seen_nodes:
            return []
        seen_nodes.add(node)
        if node.type == 'TEX_IMAGE':
            return None
        if node.type == 'VALTORGB':
            return [tuple(e.color)[:3] for e in node.color_ramp.elements]
        if node.type == 'RGB':
            return [tuple(node.outputs[0].default_value)[:3]]
        out = []
        for socket in node.inputs:
            if socket.type != 'RGBA' or not socket.enabled:
                continue
            got = colors(socket.links[0].from_node, seen_nodes) if socket.is_linked else [tuple(socket.default_value)[:3]]
            if got is None:
                return None
            out += got
        return out
    for m in bpy.data.materials:
        tree = m.node_tree
        for node in tree.nodes if tree else ():
            socket = node.inputs.get('Base Color') if node.type == 'BSDF_PRINCIPLED' else None
            if socket and socket.is_linked:
                got = colors(socket.links[0].from_node, set())
                if got:
                    tree.links.remove(socket.links[0])
                    socket.default_value = (*(sum(c[i] for c in got) / len(got) for i in range(3)), 1)


def attempt(what, work):
    try:
        return work()
    except Exception:
        print(f'{what} failed', flush=True)
        traceback.print_exc()


def export(faces):
    if faces > MANY_FACES:
        return
    glb = dict(export_format='GLB', export_apply=True, use_renderable=True, export_cameras=False, export_lights=False)
    attempt('stl', lambda: bpy.ops.wm.stl_export(filepath=at('model.stl'), global_scale=1000, apply_modifiers=True))      # 1m가 1000mm: 실제 크기
    plain_colors()
    attempt('glb', lambda: bpy.ops.export_scene.gltf(filepath=at('model.glb'), **glb))
    if os.path.isfile(at('model.glb')) and os.path.getsize(at('model.glb')) > 8_000_000:      # 화면용: 무늬를 줄임
        for image in bpy.data.images:
            if max(image.size) > 1024:
                scale = 1024 / max(image.size)
                attempt('shrink', lambda: image.scale(max(1, int(image.size[0] * scale)), max(1, int(image.size[1] * scale))))
        attempt('light', lambda: bpy.ops.export_scene.gltf(filepath=at('light.glb'), **glb, export_animations=False, export_image_format='JPEG', export_image_quality=80))
    elif os.path.isfile(at('model.glb')):
        with open(at('model.glb'), 'rb') as a, open(at('light.glb'), 'wb') as b:
            b.write(a.read())


def previews(scene, things):
    """비스듬히 본 큰 것 하나와 앞·왼쪽·뒤·오른쪽"""
    main = [c for name, corners, _ in things if not name.lower().startswith(FLOORS) for c in corners] or [c for _, corners, _ in things for c in corners]
    studio(scene)
    use_gpu(scene)
    scene.render.film_transparent = True
    shots = []
    for i, (turn, up, side, samples) in enumerate(((32, 20, 960, 48), (0, 8, 320, 24), (-90, 8, 320, 24), (180, 8, 320, 24), (90, 8, 320, 24))):
        aim(scene, main, turn, up, (side, side))
        draw(scene, at(f'tmp/shot{i}.png'), (side, side), samples, 25 if i == 0 else 8)
        shots.append(flat(pixels(at(f'tmp/shot{i}.png'))))
    save_jpeg(shots[0], at('hero.jpg'), 960, 88)
    sheet = np.ones((640, 1288, 4), 'float32') * .85
    sheet[:, :640] = shrink(shots[0], 640)
    for i, shot in enumerate(shots[1:]):                 # 윗줄 앞·왼쪽, 아랫줄 뒤·오른쪽 (아래 줄부터 담으므로 뒤집어)
        x, y = 648 + i % 2 * 320, 320 - i // 2 * 320
        sheet[y:y + 320, x:x + 320] = shot
    save_jpeg(sheet, at('small.jpg'), 1288, 80, 140_000)


def make(plan):
    scene = open_scene(plan)
    for i, f in enumerate(plan['files']):
        bring(at(f['file']), f['name'])
    with open(at('script.py'), encoding='utf-8') as f:
        source = f.read()
    said, usual = Said(), (sys.stdout, sys.stderr)
    room = {'__name__': '__main__', 'bpy': bpy, 'mathutils': mathutils, 'Vector': Vector, 'math': math, 'np': np, 'OUT': at('out'),
            'FILES': [at(f['file']) for f in plan['files']]}
    try:
        sys.stdout = sys.stderr = said
        warnings.simplefilter('ignore')                  # '다음 판에서 없어질 기능' 같은 말은 Claude에게 방해만 됨
        exec(compile(source, 'script.py', 'exec'), room)
    except BaseException as e:
        if not isinstance(e, SystemExit) or e.code not in (None, 0):
            rows = traceback.extract_tb(e.__traceback__)
            lines = source.split('\n')
            where = [f"  line {r.lineno}: {lines[r.lineno - 1].strip()[:160]}" for r in rows if r.filename == 'script.py' and 0 < r.lineno <= len(lines)]
            if isinstance(e, SyntaxError) and e.lineno:
                where = [f'  line {e.lineno}: {(e.text or "").strip()[:160]}']
            return {'error': type(e).__name__, 'said': said.text, 'why': '\n'.join([*where[-6:], f'{type(e).__name__}: {str(e)[:1500]}'])}
    finally:
        sys.stdout, sys.stderr = usual
    open(at('ran'), 'w').close()
    scene = bpy.context.scene
    if bpy.context.mode != 'OBJECT':
        attempt('mode', lambda: bpy.ops.object.mode_set(mode='OBJECT'))
    bpy.context.view_layer.update()
    things = seen()
    if not things:
        return {'error': 'Empty', 'said': said.text, 'why': 'The scene has no visible geometry.'}
    objects, count = describe(things)
    faces = sum(f for _, _, f in things)
    box = span([c for _, corners, _ in things for c in corners])
    for image in bpy.data.images:                        # 그림을 장면 안에 담아, 다음 일과 다른 PC에서도 보이게
        if image.source in ('FILE', 'GENERATED') and not image.packed_file and image.type not in ('RENDER_RESULT', 'COMPOSITING'):
            attempt('pack', image.pack)
    bpy.context.preferences.filepaths.file_preview_type = 'NONE'
    bpy.ops.wm.save_as_mainfile(filepath=at('model.blend'), compress=True, copy=True)
    attempt('previews', lambda: previews(scene, things))
    export(faces)                                        # 재질의 색을 바꾸므로 맨 끝에
    return {'said': said.text, 'objects': objects, 'count': count, 'faces': faces, 'size': [round(b - a, 3) for a, b in box]}


def picture(plan):
    """장면을 한 장으로. camera·light가 scene이면 장면에 있는 것을 씀 (없으면 고른 빛과 각도로)"""
    view, scene = plan['view'], open_scene(plan)
    open(at('ran'), 'w').close()
    things = seen()
    if view['focus']:
        word = view['focus'].lower()
        close = [t for t in things if word in t[0].lower()]
        if not close:
            return {'error': 'Focus', 'said': '', 'why': f"No visible object has '{view['focus']}' in its name. Visible: " + ', '.join(sorted({t[0] for t in things})[:40])}
    else:
        close = [t for t in things if not t[0].lower().startswith(FLOORS)] or things
    if not close:
        return {'error': 'Empty', 'said': '', 'why': 'The scene has no visible geometry.'}
    a, b = SHAPES[view['shape']]
    long, samples = QUALITY[view['quality']]
    size = tuple(round(long * n / max(a, b)) // 2 * 2 for n in (a, b))
    own = view['light'] == 'scene' and (any(o.type == 'LIGHT' and not o.hide_render for o in scene.objects) or scene.world)
    if not own:
        studio(scene)
    if view['camera'] != 'scene' or not scene.camera:
        aim(scene, [c for _, corners, _ in close for c in corners], view['turn'], view['up'], size, view['zoom'] / 100)
    use_gpu(scene)
    scene.render.film_transparent = view['transparent'] or not own
    draw(scene, at('image.png'), size, samples, 240 if view['quality'] == 'fine' else 60)
    shot = pixels(at('image.png'))
    if not view['transparent'] and not own:              # 고른 빛의 바탕은 화면과 같은 밝은 색
        shot = flat(shot)
        image = bpy.data.images.new('yeye', *size, alpha=False)
        image.colorspace_settings.name = 'Non-Color'
        image.pixels.foreach_set(shot.ravel())
        image.filepath_raw, image.file_format = at('image.png'), 'PNG'
        image.save()
    save_jpeg(flat(shot), at('preview.jpg'), 1024, 86)
    save_jpeg(flat(shot), at('small.jpg'), 768, 80, 90_000)
    return {'said': '', 'size': list(size)}


if __name__ == '__main__':
    with open(at('plan.json'), encoding='utf-8') as f:
        plan = json.load(f)
    try:
        got = picture(plan) if plan.get('view') else make(plan)
    except Exception as e:
        traceback.print_exc()
        got = {'error': 'Files' if not os.path.exists(at('ran')) else 'Finish', 'said': '', 'why': f'{type(e).__name__}: {str(e)[:1000]}'}
    with open(at('result.json'), 'w', encoding='utf-8') as f:
        json.dump(got, f, ensure_ascii=False)
