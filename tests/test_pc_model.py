"""PC 관리 프로그램이 3D 결과를 다듬는 부분 (pc_agent/agent.py): GLB 줄이기, 프린트용 STL, 네 방향 그림, 대화에서 부르기.
Blender가 깔려 있으면 진짜로 바로 세워 보기까지 함(20초쯤).
Pillow·numpy가 필요해, 없는 파이썬이면 로컬 AI에 깔린 파이썬(Open WebUI)으로 다시 실행함. AI는 켜지 않음"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import io, json, math, struct, subprocess, tempfile
try:
    import numpy as np
    from PIL import Image, ImageDraw
except ImportError:
    other = os.path.expanduser(r'~\LocalAI\open-webui\venv\Scripts\python.exe')
    if os.path.isfile(other) and os.path.abspath(sys.executable).lower() != os.path.abspath(other).lower():
        sys.exit(subprocess.run([other, '-X', 'utf8', os.path.abspath(__file__)]).returncode)
    print('건너뜀: Pillow·numpy가 있는 파이썬이 없음')
    sys.exit(0)
import fake_pc
from fake_pc import agent, box_glb

ready = io.BytesIO()
Image.new('RGB', (8, 8), (120, 90, 60)).save(ready, 'PNG')
fake_pc.PNG = PNG = ready.getvalue()

# ---- GLB 줄이기: 무늬만 JPEG로, 모양은 그대로
glb = box_glb()
slim = agent.slim_glb(glb)
assert struct.unpack_from('<4sII', slim) == (b'glTF', 2, len(slim)) and len(slim) % 4 == 0
(before, old), (after, new) = agent.read_glb(glb), agent.read_glb(slim)
part = lambda info, body, i: body[info['bufferViews'][i]['byteOffset']:][:info['bufferViews'][i]['byteLength']]
assert all(part(before, old, i) == part(after, new, i) for i in range(4)) and part(before, old, 4) == PNG
assert after['images'][0]['mimeType'] == 'image/jpeg' and Image.open(io.BytesIO(part(after, new, 4))).size == (8, 8)
assert after['buffers'][0]['byteLength'] == len(new)
tiny = agent.read_glb(agent.slim_glb(slim, 4))             # 화면용: JPEG도 정한 크기로 줄임. 이미 작으면 크기는 그대로
assert Image.open(io.BytesIO(part(*tiny, 4))).size == (4, 4) and all(part(before, old, i) == part(*tiny, i) for i in range(4))
assert Image.open(io.BytesIO(part(*agent.read_glb(agent.slim_glb(slim, 99)), 4))).size == (8, 8)

# ---- STL: 가장 긴 쪽(높이)이 100mm, 위가 Z, 바닥이 0, 면은 바깥을 봄
stl = agent.glb_to_stl(glb)
assert struct.unpack_from('<I', stl, 80)[0] == 12 and len(stl) == 84 + 12 * 50 and not stl.startswith(b'solid')
rows = np.frombuffer(stl, [('normal', '<f4', 3), ('corners', '<f4', (3, 3)), ('extra', '<u2')], offset=84)
low, high = rows['corners'].min((0, 1)), rows['corners'].max((0, 1))
assert np.allclose(low, [-25, -12.5, 0]) and np.allclose(high, [25, 12.5, 100]), (low, high)
assert ((rows['corners'].mean(1) - [0, 0, 50]) * rows['normal']).sum(1).min() > 0
volume = np.einsum('ij,ij->i', rows['corners'][:, 0], np.cross(rows['corners'][:, 1], rows['corners'][:, 2])).sum() / 6
assert abs(volume - 50 * 25 * 100) < 1, volume

# ---- 네 방향 그림: 모델이 있는 자리만 넷 다 같은 크기로. 아무것도 없는 그림도 됨
def view(box=None):
    picture, out = Image.new('RGB', (1000, 1000), agent.VIEW_BACK), io.BytesIO()
    if box:
        ImageDraw.Draw(picture).rectangle(box, fill=(200, 30, 30))
    picture.save(out, 'PNG')
    return out.getvalue()


sheet = agent.views_sheet([view((400, 100, 599, 899)), view((450, 100, 549, 899))] * 2)
assert sheet.size == ((200 + 80) * 2 + 6, (800 + 80) * 2 + 6), sheet.size
assert sheet.getpixel((140, 400))[0] == 200 and sheet.getpixel((286 + 140, 886 + 400))[0] == 200
assert agent.views_sheet([view()] * 4).size == (2006, 2006)
clear = io.BytesIO()                                       # Blender가 그린 투명한 바탕도 같은 색으로
Image.new('RGBA', (1000, 1000), (0, 0, 0, 0)).save(clear, 'PNG')
assert agent.views_sheet([clear.getvalue()] * 4).getpixel((5, 5)) == agent.VIEW_BACK

# ---- Blender로 다듬기 (깔려 있을 때만): 12도 숙인 상자를 바로 세우고, 받을 파일 셋과 네 방향 그림을 만듦
class Quiet:
    def need(self, name, job): pass
    def touch(self): pass


agent.WORK, agent.WORKFLOWS = tempfile.mkdtemp(), tempfile.mkdtemp()
blender, agent.make_room, agent.TIDY_SIDES = agent.find_blender(), lambda job: None, {'fine': 256, 'fast': 256}
if blender:
    info, body = agent.read_glb(glb)
    count, a = 24, math.radians(12)
    turn = np.array([[1, 0, 0], [0, math.cos(a), math.sin(a)], [0, -math.sin(a), math.cos(a)]], '<f4')
    leaning = np.frombuffer(body, '<f4', count * 6).reshape(-1, 3) @ turn
    leaning = glb.replace(body[:count * 24], leaning.astype('<f4').tobytes())
    for upright in (True, False):
        job = agent.Job({'id': f'real{upright}'})
        files, views, about = agent.refine_model(job, Quiet(), blender, leaning, 'fast', upright)
        assert list(files) == ['model.glb', 'model.blend', 'model.stl'] and len(views) == 4 and not os.path.exists(os.path.join(job.dir, 'tidy'))
        rows = np.frombuffer(files['model.stl'], [('normal', '<f4', 3), ('corners', '<f4', (3, 3)), ('extra', '<u2')], offset=84)
        size = np.ptp(rows['corners'].reshape(-1, 3), axis=0)
        assert abs(size.max() - 100) < .1 and abs(rows['corners'].min((0, 1))[2]) < .01, size
        if upright:
            assert abs(about['tilt'] - 12) < .2 and np.allclose(size, [50, 25, 100], atol=.7), (about, size)
        else:
            assert 'tilt' not in about and size[1] > 40, (about, size)
        assert Image.open(io.BytesIO(views[0])).size == (640, 640) and agent.read_glb(files['model.glb'])[0]['images'][0]['mimeType'] == 'image/jpeg'
        assert files['model.blend'][:4] == b'\x28\xb5\x2f\xfd' or files['model.blend'][:7] == b'BLENDER'
    # 색 다시 칠하기: 칠한 그림(가짜)이 GLB·.blend·네 방향 그림에 들어가고 모양과 기울기 기록은 그대로. 올린 모델은 지움. 실패하면 원래 색
    with open(os.path.join(agent.WORKFLOWS, 'repaint.json'), 'w') as f:
        json.dump({'file': {'class_type': 'Load3DAdvanced', 'inputs': {'model_file': 'x'}}, 'p': {'class_type': 'LoadImage', 'inputs': {'image': 'x'}}, 'b': {'class_type': 'BakeTextureFromViews', 'inputs': {'resolution': 1}},
                   **{k: {'class_type': 'x', 'inputs': {}} for k in ('color_views', 'metal_views', 'shape')}, 'color': {'class_type': 'SaveImage', 'inputs': {'filename_prefix': 'x'}}}, f)
    real, agent.COMFY_INPUT, sent = (agent.run_workflow, agent.upload, agent.upload_picture), tempfile.mkdtemp(), []
    flat = lambda c: (lambda out: (Image.new('RGB', (256, 256), c).save(out, 'PNG'), out.getvalue())[1])(io.BytesIO())

    def upload(data, name, folder=''):
        os.makedirs(os.path.join(agent.COMFY_INPUT, folder), exist_ok=True)
        open(os.path.join(agent.COMFY_INPUT, folder, name), 'wb').close()
        return folder + '/' + name

    def painter(job, engines, flow, label):
        sent.append((flow, os.listdir(os.path.join(agent.COMFY_INPUT, '3d'))))
        if job.id == 'dull':
            raise agent.Refused('x')
        return [('color', flat((10, 200, 30)), '.png'), ('metal', flat((255, 230, 240)), '.png')]

    def judged(job, engines, made, color, metal):          # 금속 가리기: 파란 칸(금속)을 지운 그림을 돌려줌 (진짜는 test_pc_metal.py)
        assert (len(made), color.getpixel((0, 0)), metal.getpixel((0, 0))) == (2, (10, 200, 30), (255, 230, 240))
        return Image.new('RGB', metal.size, (255, 230, 0)), True
    real_judge, agent.true_metal = agent.true_metal, judged
    agent.run_workflow, agent.upload, agent.upload_picture = painter, upload, lambda data, job, i: 'photo.png'
    pictures = {}
    agent.log.disabled = True
    for name in ('bright', 'dull'):
        files, views, about = agent.refine_model(agent.Job({'id': name}), Quiet(), blender, leaning, 'fast', True, PNG)
        info, body = agent.read_glb(files['model.glb'])
        skin = info['materials'][0]['pbrMetallicRoughness']
        pictures[name] = [Image.open(io.BytesIO(part(info, body, info['images'][info['textures'][skin[k]['index']]['source']]['bufferView']))).convert('RGB').getpixel((128, 128)) for k in ('baseColorTexture', 'metallicRoughnessTexture')]
        middle = Image.open(io.BytesIO(views[0])).convert('RGB').getpixel((320, 320))
        assert (about['repaint'], abs(about['tilt'] - 12) < .2, len(views), 'normalTexture' in info['materials'][0]) == (name == 'bright', True, 4, True), about
        assert (middle[1] > 2 * middle[0]) == (name == 'bright') and not os.listdir(os.path.join(agent.COMFY_INPUT, '3d')), middle
        assert len(files['model.blend']) > 1000
        # 천의 금속을 지웠으면 반사를 0.3배로. 화면에서 돌려 보는 가벼운 것에도 남아야 함
        for packed in (files['model.glb'], agent.slim_glb(files['model.glb'], 64)):
            head, _ = agent.read_glb(packed)
            less = head['materials'][0].get('extensions', {}).get('KHR_materials_specular', {}).get('specularFactor')
            assert (less is not None and abs(less - .3) < .01 and 'KHR_materials_specular' in head['extensionsUsed']) if name == 'bright' else less is None, head['materials'][0]
    assert np.abs(np.array(pictures['bright']) - [(10, 200, 30), (255, 230, 0)]).max() < 6 and pictures['dull'][0][1] < 120, pictures
    assert (sent[0][0]['file']['inputs']['model_file'], sent[0][0]['p']['inputs']['image'], sent[0][0]['b']['inputs']['resolution'], sent[0][1]) == ('3d/yeye-bright.glb', 'photo.png', 256, ['yeye-bright.glb'])
    assert [sent[0][0][k]['inputs'] for k in ('color_look', 'metal_look', 'shape_look', 'shape_mask')] == [{'images': [v, 0], 'filename_prefix': 'yeye/repaint'} for v in ('color_views', 'metal_views', 'shape_mask')] + [{'mask': ['shape', 1]}]
    agent.true_metal = lambda *a: 1 / 0                    # 가리지 못해도 새로 칠한 색은 씀
    kept = agent.refine_model(agent.Job({'id': 'blind'}), Quiet(), blender, leaning, 'fast', True, PNG)
    info, body = agent.read_glb(kept[0]['model.glb'])
    image = info['images'][info['textures'][info['materials'][0]['pbrMetallicRoughness']['metallicRoughnessTexture']['index']]['source']]
    assert kept[2]['repaint'] is True and Image.open(io.BytesIO(part(info, body, image['bufferView']))).convert('RGB').getpixel((128, 128))[2] > 230
    agent.true_metal = real_judge
    agent.run_workflow, agent.upload, agent.upload_picture = real
    assert agent.refine_model(agent.Job({'id': 'bad'}), Quiet(), blender, b'not a model', 'fast', True) is None
    stopped = agent.Job({'id': 'stop'})
    stopped.cancelled = True
    try:
        agent.refine_model(stopped, Quiet(), blender, leaning, 'fast', True)
        raise SystemExit('취소했는데 계속함')
    except agent.Stop:
        assert not os.path.exists(os.path.join(stopped.dir, 'tidy'))
    agent.log.disabled = False
else:
    print('Blender가 없어 바로 세우기는 건너뜀')


# ---- 만들기: 사진이 있으면 그림을 그리지 않고, 없으면 그린 뒤에. 세밀함이 그대로 가고, 다듬기에 실패해도 모델은 남음
agent.find_blender = lambda: None
with open(os.path.join(agent.WORKFLOWS, 'model.json'), 'w') as f:
    json.dump({'1': {'class_type': 'LoadImage', 'inputs': {'image': 'x'}}, '2': {'class_type': 'Trellis2UpsampleStage', 'inputs': {'target_resolution': 1, 'image': ['1', 0]}},
               **{n: {'class_type': 'SaveGLB', 'inputs': {}} for n in ('model', 'light', 'views')}}, f)
with open(os.path.join(agent.WORKFLOWS, 'klein_t2i.json'), 'w') as f:
    json.dump({'4': {'class_type': 'CLIPTextEncode', 'inputs': {'text': ''}}}, f)
flows = []


def workflow(job, engines, flow, label):
    flows.append(flow)
    made = [('light', glb, '.glb'), *(('views', view((400, 100, 599, 899)), '.png'),) * 4, ('model', glb, '.glb')]
    return [('9', PNG, '.png')] if '4' in flow else [m for m in made if m[0] in flow]


agent.run_workflow, agent.upload_picture = workflow, lambda data, job, i: 'up.png'


def make(number, *args):
    job = agent.Job({'id': number})
    flows.clear()
    agent.make_model(job, Quiet(), *args)
    return job


job = make('a', 'a turtle.', 'fast', [])
assert [f['name'] for f in job.files] == ['light.glb', 'model.glb', 'model.stl', 'source.jpg', 'views.jpg', 'small.jpg'], job.files
assert job.made == {'kind': 'model', 'prompt': 'a turtle.', 'detail': 'fast', 'upright': True, 'faces': 12, 'sizes': {'glb': len(slim), 'stl': len(stl)}}, job.made
assert flows[0]['4']['inputs']['text'].startswith('a turtle. Show one single subject') and flows[1]['2']['inputs']['target_resolution'] == 1024 and flows[1]['1']['inputs']['image'] == 'up.png'
job = make('b', '', None, [PNG])
assert len(flows) == 1 and flows[0]['2']['inputs']['target_resolution'] == 1536 and job.made['detail'] == 'fine'
# Blender가 있으면: 모델만 맡기고 다듬은 것을 보냄. 다듬지 못하면 받은 모델은 두고 가벼운 것과 그림만 더 맡김
agent.find_blender = lambda: 'blender.exe'
better, asked = ({'model.glb': slim, 'model.blend': b'BLENDER', 'model.stl': stl}, [view((400, 100, 599, 899))] * 4, {'faces': 60000, 'tilt': 11.4}), []
agent.refine_model = lambda job, engines, blender, data, detail, upright, picture=None: asked.append((data, detail, upright, picture)) or better
job = make('e', '', 'fast', [PNG], False)
assert [f['name'] for f in job.files] == ['light.glb', 'model.glb', 'model.blend', 'model.stl', 'source.jpg', 'views.jpg', 'small.jpg'] and asked == [(glb, 'fast', False, None)]
assert (job.made['upright'], job.made['tilt'], job.made['faces'], job.made['sizes']['blend']) == (False, 11.4, 60000, 7) and 'repaint' not in job.made and [set(f) & {'model', 'light', 'views'} for f in flows] == [{'model'}]
better[2]['repaint'] = True
assert make('h', '', 'fast', [PNG], True, True).made['repaint'] is True and asked[-1][3] == PNG
better[2]['repaint'] = False
assert make('i', '', 'fast', [PNG], True, True).made['repaint'] is False
better = None
assert make('j', '', 'fast', [PNG], True, True).made['repaint'] is False
job = make('f', '', 'fast', [PNG])
assert [f['name'] for f in job.files] == ['light.glb', 'model.glb', 'model.stl', 'source.jpg', 'views.jpg', 'small.jpg'] and asked[-1][2] is True and 'tilt' not in job.made
assert [set(f) & {'model', 'light', 'views'} for f in flows] == [{'model'}, {'light', 'views'}]


def broken(job, engines, flow, label):
    if 'model' not in flow:
        raise agent.Refused('x')
    return workflow(job, engines, flow, label)


agent.run_workflow, agent.log.disabled = broken, True
assert [f['name'] for f in make('g', '', 'fast', [PNG]).files] == ['light.glb', 'model.glb', 'model.stl', 'source.jpg']
agent.find_blender, agent.run_workflow = lambda: None, workflow
agent.slim_glb = agent.glb_to_stl = agent.views_sheet = lambda *a: 1 / 0
agent.log.disabled = True
assert [f['name'] for f in make('c', '', 'fine', [PNG]).files] == ['light.glb', 'model.glb', 'source.jpg']

# ---- 대화에서: 붙인 사진이나 마지막 그림을 3D로, 아니면 새로
called, answer = [], {}
agent.make_model = lambda job, engines, prompt, detail, pictures, upright=True, repaint=False: called.append((prompt, pictures))
agent.stream_chat = lambda job, engines, body: answer
import base64
photo = base64.b64encode(PNG).decode()


def talk(arguments, images=(), last=None):
    answer.update(name='make_3d_model', arguments={'prompt': 'a fox', **arguments})
    job = agent.Job({'id': 'd', 'messages': [{'role': 'user', 'content': '3D로', **({'images': list(images)} if images else {})}], 'last_image': last})
    agent.chat(job, Quiet())
    return called.pop()


assert talk({}) == ('a fox', []) and talk({}, last=photo) == ('a fox', []) and talk({}, [photo]) == ('a fox', [PNG])
assert talk({'from_picture': True}, last=photo) == ('a fox', [PNG]) and talk({'from_picture': 'true'}, last=photo)[1] == [PNG]
assert talk({'from_picture': False}, [photo]) == ('a fox', []) and talk({'from_picture': True}) == ('a fox', [])
print('PC의 3D 다듬기: GLB·STL·네 방향 그림·대화에서 부르기 모두 통과')
