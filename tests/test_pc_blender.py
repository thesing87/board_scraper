"""블렌더 맡기기 (pc_agent/agent.py의 make_blender, blend.py): 맡긴 코드를 상자 안의 진짜 Blender로 돌려 봄.
만들기·이어 고치기·받은 파일 넣기·그림 뽑기·틀린 코드. 상자가 정말 가두는지는 test_pc_blender_box.py.
Blender가 없는 PC면 건너뜀. 서로 기다리지 않아도 되는 것은 네 개씩 함께 돌림"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import shutil, struct, tempfile, time
from concurrent.futures import ThreadPoolExecutor
if os.name != 'nt':
    print('건너뜀: Windows가 아님')
    sys.exit(0)
import fake_pc
from fake_pc import agent, box_glb, boxed_work as work

if not agent.find_blender():
    print('건너뜀: Blender가 없음')
    sys.exit(0)
SHOTS = common.shot_dir('pc_blender')
agent.WORK = os.path.join(tempfile.mkdtemp(), 'work')
agent.gpu_memory = lambda: {'used': 0, 'total': 16303}


names = lambda job: sorted(f['name'] for f in job.files)
path_of = lambda job, name: os.path.join(job.dir, name)
start = lambda job, name, n=16: open(path_of(job, name), 'rb').read(n)

CHAIR = '''
def box(name, size, at):
    bpy.ops.mesh.primitive_cube_add(size=1, location=at)
    o = bpy.context.object
    o.name, o.scale = name, size
    return o
wood = bpy.data.materials.new('wood')
wood.use_nodes = True
tree = wood.node_tree
ramp, noise = tree.nodes.new('ShaderNodeValToRGB'), tree.nodes.new('ShaderNodeTexNoise')
ramp.color_ramp.elements[0].color, ramp.color_ramp.elements[1].color = (.4, .1, 0, 1), (.6, .3, 0, 1)
tree.links.new(noise.outputs[0], ramp.inputs[0])
tree.links.new(ramp.outputs[0], tree.nodes['Principled BSDF'].inputs['Base Color'])
parts = [box('seat', (.44, .42, .04), (0, 0, .44)), box('back', (.44, .03, .4), (0, .195, .66))]
parts += [box(f'leg{i}', (.04, .04, .42), (x, y, .21)) for i, (x, y) in enumerate(((-.2, -.19), (.2, -.19), (-.2, .19), (.2, .19)))]
for o in parts:
    o.data.materials.append(wood)
box('floor', (9, 9, .01), (0, 0, -.005))
print('다리', len(parts) - 2, '개')
open(OUT + '/나무 Notes.OBJ', 'w').write('v 0 0 0')
open(OUT + '/run.exe', 'w').write('x')
'''
began = time.time()
with ThreadPoolExecutor(4) as pool:
    chair, wrong, typo, empty = (f.result() for f in [pool.submit(work, s) for s in (
        CHAIR, 'bpy.ops.mesh.primitive_cube_add()\nprint("앞")\nsize = widht * 2', 'for x in range(3)\n    pass', 'print("nothing")')])

# ---- 만들기: 파일, 크기, 물체, print한 말, 코드가 남긴 파일(정한 종류만, 이름은 새로)
job, why = chair
assert not why, (why, job.text)
assert names(job) == sorted(['model.blend', 'model.glb', 'model.stl', 'light.glb', 'hero.jpg', 'small.jpg', 'out1-notes.obj']), names(job)
assert job.text == '다리 4 개' and job.made['kind'] == 'blender' and job.made['prompt'] == '의자' and job.made['count'] == 7 and job.made['faces'] == 42, (job.text, job.made)
assert {o['name']: o['size'] for o in job.made['objects']}['seat'] == [.44, .42, .04] and set(job.made['sizes']) == {'blend', 'glb', 'stl'}
assert start(job, 'hero.jpg', 3) == start(job, 'small.jpg', 3) == b'\xff\xd8\xff' and os.path.getsize(path_of(job, 'small.jpg')) <= 140_000
assert start(job, 'model.glb', 4) == b'glTF' and start(job, 'model.blend', 4) in (b'\x28\xb5\x2f\xfd', b'BLEN')
info, _ = agent.read_glb(open(path_of(job, 'model.glb'), 'rb').read())
color = next(m for m in info['materials'] if m['name'] == 'wood')['pbrMetallicRoughness']['baseColorFactor']
assert abs(color[0] - .5) < .01 and abs(color[1] - .2) < .01, color          # 마디로 만든 색은 평균으로
stl = open(path_of(job, 'model.stl'), 'rb').read()
points = [struct.unpack_from('<9f', stl, 84 + 50 * i + 12) for i in range(struct.unpack_from('<I', stl, 80)[0])]
assert 850 < max(p[2] for p in points) < 870, max(p[2] for p in points)       # 실제 크기(mm)
for name in ('hero.jpg', 'small.jpg'):
    shutil.copy(path_of(job, name), SHOTS)

# ---- 틀린 코드: 몇째 줄인지 알려 주고, 파일은 남기지 않음
assert '코드에 오류' in wrong[1] and 'NameError' in wrong[1] and 'line 3: size = widht * 2' in wrong[0].text and wrong[0].text.startswith('앞') and not wrong[0].files, (wrong[1], wrong[0].text)
assert 'SyntaxError' in typo[1] and 'line 1:' in typo[0].text and '보이는 물체가 없어요' in empty[1] and 'nothing' in empty[0].text

# ---- 이어 고치기 + 받은 파일, 그림 뽑기
base = path_of(chair[0], 'model.blend')
given = tempfile.mkdtemp()
GLB, OBJ = os.path.join(given, 'a.glb'), os.path.join(given, 'b.obj')
open(GLB, 'wb').write(box_glb())
open(OBJ, 'w').write('o tri\nv 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n')
MORE = '''
assert [f.rsplit('.')[-1] for f in FILES] == ['glb', 'obj', 'stl', 'blend'][:len(FILES)]
print(sorted(c.name for c in bpy.data.collections), 'seat' in bpy.data.objects)
bpy.data.objects['back'].location.z += .1
cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam'))
bpy.context.scene.collection.objects.link(cam)
cam.location, cam.rotation_euler = (0, -4, .5), (math.pi / 2, 0, 0)
bpy.context.scene.camera = cam
'''
look = {'camera': 'angle', 'light': 'studio', 'turn': 0, 'up': 20, 'zoom': 100, 'focus': '', 'shape': 'square', 'quality': 'fast', 'transparent': False}
with ThreadPoolExecutor(4) as pool:
    more, others, front, wide, lost, broken = (f.result() for f in (
        pool.submit(work, MORE, base, [(GLB, 'lamp'), (OBJ, 'tri')]), pool.submit(work, 'print(len(bpy.data.objects))', None, [(path_of(chair[0], 'model.stl'), 's'), (base, 'old')]),
        pool.submit(work, None, base, view=look), pool.submit(work, None, base, view={**look, 'turn': 40, 'focus': 'SEAT', 'shape': 'landscape', 'transparent': True}),
        pool.submit(work, None, base, view={**look, 'focus': 'lamp'}), pool.submit(work, 'print(1)', GLB)))
assert not more[1] and "['lamp', 'tri'] True" in more[0].text and more[0].made['count'] == 9, (more[1], more[0].text, more[0].made)
assert abs({o['name']: o['at'] for o in more[0].made['objects']}['back'][2] - .76) < .002
assert not others[1] and int(others[0].text) >= 8, (others[1], others[0].text)
assert not front[1] and names(front[0]) == ['image.png', 'preview.jpg', 'small.jpg'] and front[0].made == {'kind': 'image', 'prompt': '의자'}, (front[1], front[0].text)
assert struct.unpack('>II', start(front[0], 'image.png', 24)[16:]) == (1024, 1024) and struct.unpack('>II', start(wide[0], 'image.png', 24)[16:]) == (1024, 576)
assert '찾지 못했어요' in lost[1] and 'seat' in lost[0].text and '열지 못했어요' in broken[1]
shutil.copy(path_of(front[0], 'image.png'), os.path.join(SHOTS, 'front.png'))
shutil.copy(path_of(wide[0], 'image.png'), os.path.join(SHOTS, 'wide.png'))

print(f'블렌더 맡기기: 만들기·고치기·받은 파일·그림·틀린 코드 모두 통과 ({time.time() - began:.0f}초)', SHOTS)
