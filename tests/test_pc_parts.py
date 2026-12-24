"""PC 관리 프로그램의 3D 부품 나누기 (pc_agent/parts.py, agent.py의 plan_parts·make_split): 찾은 답 바로잡기, 그리게 하는 글, 다시 그리기, 만드는 차례.
Blender가 깔려 있으면 상자 몸에 뼈대와 부품을 진짜로 조립해 봄(20초쯤).
Pillow·numpy가 필요해, 없는 파이썬이면 로컬 AI에 깔린 파이썬(Open WebUI)으로 다시 실행함. AI는 켜지 않음"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import base64, io, json, struct, subprocess, tempfile, zipfile
try:
    import numpy as np
    from PIL import Image
except ImportError:
    other = os.path.expanduser(r'~\LocalAI\open-webui\venv\Scripts\python.exe')
    if os.path.isfile(other) and os.path.abspath(sys.executable).lower() != os.path.abspath(other).lower():
        sys.exit(subprocess.run([other, '-X', 'utf8', os.path.abspath(__file__)]).returncode)
    print('건너뜀: Pillow·numpy가 있는 파이썬이 없음')
    sys.exit(0)
import fake_pc
from fake_pc import agent, box_glb
import bones
import parts


def picture(color, side=64):
    out = io.BytesIO()
    Image.new('RGB', (side, side), color).save(out, 'PNG')
    return out.getvalue()


fake_pc.PNG = picture((120, 90, 60), 8)
BAG = {'name': '배낭', 'thing': 'backpack', 'look': 'brown leather', 'place': 'back', 'hold': 'none', 'box': [100, 300, 500, 700]}
SWORD = {'name': '검', 'thing': 'sword', 'look': 'steel blade', 'place': 'right_hand', 'hold': 'handle_end', 'box': [300, 50, 700, 250]}
LAMP = {'name': '등불', 'thing': 'lantern', 'look': 'small brass', 'place': 'waist_left', 'hold': 'none', 'box': [550, 580, 700, 680]}
WHO = [20, 200, 980, 800]

# ---- 뼈대에 물건을 쥘 손가락이 있는지 (없으면 skeleton.py가 다시 만듦)
def skeleton(left, right, legs=2):
    joints, parents = [[0, 0, .5]], [-1]

    def add(parent, *at):
        joints.append(at)
        parents.append(parent)
        return len(joints) - 1
    for sign in (1, -1)[:legs]:
        add(add(0, sign * .1, 0, .45), sign * .1, 0, .25)
    chest = add(0, 0, 0, .7)
    add(chest, 0, 0, .9)
    for sign, count in ((1, left), (-1, right)):
        arm = chest
        for x in (.05, .1, .17, .24):
            arm = add(arm, sign * x, 0, .72)
        for i in range(count):
            add(add(arm, sign * (.26 + .01 * (i > 0)), .02 * i, .72), sign * .3, .02 * i, .72)
    return np.array(joints, float), np.array(parents)


assert bones.finger_count(*skeleton(5, 5)) == (5, 5) and bones.finger_count(*skeleton(4, 5)) == (4, 5) and bones.finger_count(*skeleton(0, 0)) == (0, 0)
assert bones.finger_count(*skeleton(5, 5, legs=1)) is None
order = [bones.grade(*skeleton(*s)) for s in ((5, 5, 1), (0, 0), (0, 5), (4, 4), (5, 5))]
assert order == sorted(order) and len(set(order)) == 5 and [bones.good(g) for g in order] == [False, False, False, True, True], order

# ---- 대화 모델의 답 바로잡기: 뒤집힌 자리, 모르는 값, 같은 이름, 너무 많은 것
assert parts.tidy_box([900, 700, 100, -5]) == [100, 0, 900, 700] and parts.tidy_box([1, 1, 2, 900]) is None and parts.tidy_box([1, 2, 3]) is None and parts.tidy_box('x') is None
assert parts.tidy_part(BAG) == BAG and parts.tidy_part({**BAG, 'place': 'moon'}) is None and parts.tidy_part({**BAG, 'look': ' '}) is None and parts.tidy_part('x') is None
assert parts.tidy_part({**BAG, 'hold': 'middle'})['hold'] == 'none' and parts.tidy_part({**SWORD, 'hold': 'none'})['hold'] == 'handle_end'
assert parts.tidy_part({**BAG, 'name': ''})['name'] == 'backpack' and len(parts.tidy_part({**BAG, 'look': 'x' * 999})['look']) == parts.LOOK_CHARS
body, found = parts.tidy_found({'body': [0, 0], 'parts': [BAG, {**BAG, 'box': None}, BAG, SWORD]})
assert body == [20, 100, 980, 900] and [p['name'] for p in found] == ['배낭', '배낭 2']
assert parts.tidy_found({'body': WHO, 'parts': None}) == (WHO, [])
text = parts.body_text([BAG, SWORD], [LAMP])
assert 'remove the backpack (brown leather) and the sword (steel blade) completely' in text and 'Keep the lantern exactly' in text and 'Keep' not in parts.body_text([BAG], [])
assert 'handle at the bottom' in parts.part_text(SWORD)[0] and 'only the lantern' in parts.part_text(LAMP)[0] and 'small brass' in parts.part_text(LAMP)[0] and parts.part_text(LAMP)[1]
assert 'brown leather' in parts.part_text(BAG)[0] and not parts.part_text(BAG)[1]      # 등에 멘 것은 가린 외투까지 그리지 않게 원래 그림 없이
whole = {'1': {'class_type': 'LoadImage', 'inputs': {'image': 'x'}}, '2': {'class_type': 'ImageCropToMask', 'inputs': {'image': ['1', 0]}}, '3': {'class_type': 'Big', 'inputs': {'image': ['2', 0]}}}
assert set(parts.cut_workflow(whole)) == {'1', '2', 'cut'} and parts.cut_workflow(whole)['cut']['inputs']['images'] == ['2', 0]


# ---- 가짜 AI로: 무엇을 어떤 차례로 맡기는지
class Quiet:
    def __init__(self): self.needs = []
    def need(self, name, job): self.needs.append(name)
    def touch(self): pass


agent.WORK, agent.WORKFLOWS = tempfile.mkdtemp(), tempfile.mkdtemp()
blender, agent.make_room, agent.TIDY_SIDES = agent.find_blender(), lambda job, need=0: None, {'fine': 256, 'fast': 256}
model = {**whole, '3': {'class_type': 'Up', 'inputs': {'image': ['2', 0], 'target_resolution': 1}}, **{n: {'class_type': 'SaveGLB', 'inputs': {}} for n in ('model', 'light', 'views')}}
flat = {'4': {'class_type': 'CLIPTextEncode', 'inputs': {'text': ''}}, '5': {'class_type': 'LoadImage', 'inputs': {'image': 'x'}}}
for name, flow in (('model', model), ('klein_edit', flat), ('klein_t2i', {'4': flat['4']})):
    with open(os.path.join(agent.WORKFLOWS, name + '.json'), 'w') as f:
        json.dump(flow, f)
ran, asked, answer = [], [], {}


def workflow(job, engines, flow, label):
    ran.append((label, flow))
    return [('model', b'GLB', '.glb')] if 'model' in flow else [('cut' if 'cut' in flow else '9', picture((10 * len(ran), 80, 80)), '.png')]


def call(url, body=None, timeout=0):
    asked.append(body)
    return {'message': {'content': json.dumps(answer)}}


agent.run_workflow, agent.upload_picture, agent.call = workflow, lambda data, job, i: f'up{i}.png', call
agent.in_english = lambda job, engines, prompt: 'a dwarf'
agent.find_blender = lambda: 'blender.exe'


def run(pictures=(), number=[0], **spec):
    number[0] += 1
    job = agent.Job({'id': f'job{number[0]}', **spec})
    ran.clear(), asked.clear()
    agent.split_model(job, Quiet(), spec.get('prompt', ''), list(pictures))
    return job, [f['name'] for f in job.files]


def read(job, name):
    with open(os.path.join(job.dir, name), 'rb') as f:
        return f.read()


answer.update(body=WHO, parts=[BAG, LAMP])
job, names = run(kind='parts', prompt='드워프', detail='fast')
assert names == ['source.jpg', 'cut.png', 'part1.jpg', 'part2.jpg', 'small.jpg'] and [label.split(':')[0] for label, _ in ran] == ['먼저 그림을 그리는 중', '배경을 지우는 중', '부품을 그리는 중', '부품을 그리는 중']
assert job.made == {'kind': 'parts', 'prompt': '드워프', 'detail': 'fast', 'upright': True, 'body': WHO, 'parts': [BAG, LAMP]}, job.made
assert '5' not in ran[2][1] and ran[3][1]['5']['inputs']['image'] == 'up1.png'
assert ran[2][0] == '부품을 그리는 중: 배낭 (2개 중 1번째)' and asked[0]['options']['num_ctx'] == agent.CONTEXT and asked[0]['messages'][1]['images'] and Image.open(io.BytesIO(read(job, 'small.jpg'))).width > 256
job, names = run([picture((1, 2, 3))], kind='parts', upright=False)
assert [label for label, _ in ran][:1] == ['배경을 지우는 중'] and len(ran) == 3 and job.made['upright'] is False and job.made['detail'] == 'fine'
# 다시 그리기: 고친 부품만 새로 그리고 나머지는 그린 그림을 그대로. 빈 말이면 모두 새로
cut, old = picture((9, 9, 9)), [b'', b'']
old = [agent.jpeg(Image.new('RGB', (32, 32), c), 32, 95) for c in ((250, 0, 0), (0, 250, 0))]
answer.update(body=[0, 0, 999, 999], parts=[{**BAG, 'look': 'red cloth'}, LAMP])
job, names = run([cut, *old], kind='parts', parts=[BAG, LAMP], body=WHO, said='배낭은 빨간 천으로')
assert len(ran) == 1 and '배낭' in ran[0][0] and read(job, 'part2.jpg') == old[1] and read(job, 'part1.jpg') != old[0] and read(job, 'cut.png') == cut and job.made['body'] == WHO
assert '배낭은 빨간 천으로' in asked[0]['messages'][1]['content'] and '배낭' in asked[0]['messages'][1]['content']
job, names = run([cut, *old], kind='parts', parts=[BAG, LAMP], body=WHO, said='')
assert len(ran) == 2 and not asked and job.made['parts'] == [BAG, LAMP] and 'source.jpg' in names
answer.update(parts=[LAMP])                                # 하나도 없던 목록에 말로 넣기
job, names = run([cut], kind='parts', parts=[], body=WHO, said='등불')
assert len(ran) == 1 and job.made['parts'] == [LAMP]
answer.update(parts=[])
job, names = run([cut], kind='parts')
assert job.made['parts'] == [] and names == ['source.jpg', 'cut.png']


def refused(part, *args, **spec):
    try:
        run(*args, **spec)
    except agent.Refused as e:
        assert part in str(e), e
    else:
        raise AssertionError(part)


refused('맞지 않아요', [cut], kind='model', parts=[BAG], body=WHO)
refused('맞지 않아요', [cut, old[0]], kind='model', parts=[BAG])
agent.log.disabled = True
agent.call = lambda *a, **k: {'message': {'content': 'nonsense'}}
refused('찾지 못했어요', [cut], kind='parts')
agent.log.disabled = False
agent.call = call

# ---- 만들기: 몸(고른 세밀함), 부품(1024), 뼈대, 조립 차례로. 결과 파일과 이름
pixel = io.BytesIO()
Image.new('RGBA', (640, 640), (200, 0, 0, 255)).save(pixel, 'PNG')
steps, glb = [], box_glb()


def pretend(job, engines, tool, script, folder, options):
    steps.append((os.path.basename(script), os.path.basename(folder), options))
    for name, data in (('model.glb', glb), ('model.blend', b'BLENDER'), ('model.stl', b'stl'), ('result.json', json.dumps({'faces': 60000, 'bones': 52, 'tilt': 3.2}).encode()),
                       *((f'view_{i}.png', pixel.getvalue()) for i in range(4))):
        with open(os.path.join(folder, name), 'wb') as f:
            f.write(data)


real_blender, real_skeleton = agent.run_blender, agent.add_skeleton
agent.run_blender, agent.add_skeleton = pretend, lambda job, engines, folder: steps.append(('skeleton.py', os.path.basename(folder), None))
slash = {**LAMP, 'name': '등불/작은:것'}
job, names = run([cut, *old], kind='model', prompt='드워프', detail='fine', parts=[BAG, slash], kept=[SWORD], body=WHO, upright=False)
assert names == ['light.glb', 'model.glb', 'model.blend', 'model.stl', 'parts.zip', 'source.jpg', 'part0.jpg', 'part1.jpg', 'part2.jpg', 'views.jpg', 'small.jpg'], names
assert [s[:2] for s in steps] == [('tidy.py', 'body'), ('tidy.py', 'part1'), ('tidy.py', 'part2'), ('skeleton.py', 'body'), ('assemble.py', 'pieces')], steps
assert (steps[0][2]['upright'], steps[0][2]['faces'], steps[1][2]['upright'], steps[1][2]['faces'], steps[0][2]['part']) == (False, 42000, False, agent.PART_FACES, True)
assert 'thin_faces' not in steps[0][2] and steps[1][2]['thin_faces'] == agent.THIN_FACES > agent.PART_FACES
assert 'print_faces' not in steps[0][2] and steps[1][2]['print_faces'] == agent.PART_PRINT_FACES
assert steps[-1][2]['who'] == WHO and [p['folder'] for p in steps[-1][2]['parts']] == ['part1', 'part2'] and steps[-1][2]['parts'][0]['box'] == BAG['box']
assert [label for label, _ in ran] == ['몸만 따로 그리는 중', '3D로 만드는 중: 몸 (3개 중 1번째)', '3D로 만드는 중: 배낭 (3개 중 2번째)', '3D로 만드는 중: 등불/작은:것 (3개 중 3번째)']
assert [flow['3']['inputs']['target_resolution'] for _, flow in ran[1:]] == [1536, 1024, 1024] and not any('light' in flow for _, flow in ran)
said = ran[0][1]['4']['inputs']['text']
assert 'remove the backpack' in said and 'Keep the sword exactly' in said
with zipfile.ZipFile(io.BytesIO(read(job, 'parts.zip'))) as z:
    assert z.namelist() == ['1_몸.glb', '2_배낭.glb', '3_등불작은것.glb'] and z.read('2_배낭.glb') == glb
assert job.made == {'kind': 'model', 'prompt': '드워프', 'detail': 'fine', 'upright': False, 'faces': 60000, 'bones': 52, 'pieces': ['배낭', '등불/작은:것'], 'tilt': 3.2,
                    'sizes': {'glb': len(glb), 'blend': 7, 'stl': 3, 'zip': len(read(job, 'parts.zip'))}}, job.made
assert not os.path.exists(os.path.join(job.dir, 'pieces'))
# 색 다시 칠하기: 몸과 부품을 저마다 제 그림으로 칠한 뒤에 뼈대와 조립. 하나라도 못 칠하면 그렇다고 남김
real_paint, painted, results = agent.paint_model, [], [True, True]
agent.paint_model = lambda job, engines, blender, picture, folder, side, label: steps.append(('paint', os.path.basename(folder), side)) or painted.append((picture, label)) or results[len(painted) - 1]
steps.clear()
job, names = run([cut, old[0]], kind='model', parts=[BAG], body=WHO, repaint=True)
assert [s[:2] for s in steps] == [('tidy.py', 'body'), ('paint', 'body'), ('tidy.py', 'part1'), ('paint', 'part1'), ('skeleton.py', 'body'), ('assemble.py', 'pieces')] and job.made['repaint'] is True, steps
assert painted[1] == (old[0], '색을 다시 칠하는 중: 배낭 (2개 중 2번째)') and painted[0][0] == picture((10, 80, 80)) and (steps[1][2], steps[3][2]) == (256, 128)
painted.clear()
results[:] = [True, False]
assert run([cut, old[0]], kind='model', parts=[BAG], body=WHO, repaint=True)[0].made['repaint'] is False
agent.paint_model = real_paint
answer.update(body=WHO, parts=[BAG])
assert run(kind='parts', prompt='드워프', repaint=True)[0].made['repaint'] is True
# 다듬다가 한 번 실패하면 다시 만들어 보고, 두 번이면 까닭을 알림. 만들던 것은 치움
agent.log.disabled, fails = True, [1]


def flaky(job, engines, tool, script, folder, options):
    if fails and os.path.basename(folder) == 'part1':
        fails.pop()
        raise RuntimeError('x')
    pretend(job, engines, tool, script, folder, options)


agent.run_blender = flaky
assert run([cut, old[0]], kind='model', parts=[BAG], body=WHO)[0].made['pieces'] == ['배낭'] and len(ran) == 4
fails[:] = [1, 1]
refused('다듬지 못했어요', [cut, old[0]], kind='model', parts=[BAG], body=WHO)
agent.find_blender = lambda: None
refused('Blender', [cut, old[0]], kind='model', parts=[BAG], body=WHO)
refused('Blender', [cut], kind='parts')
agent.log.disabled = False

# ---- Blender로 조립: 상자 셋. 뼈대가 있으면 매달고, 없으면 그대로 놓음. 배낭은 등 뒤, 검은 오른손(-X), 등불은 왼쪽 허리(+X)
if blender:
    agent.log.disabled = True
    agent.run_blender, folder = real_blender, tempfile.mkdtemp()
    from concurrent.futures import ThreadPoolExecutor

    def shape(name):
        os.makedirs(os.path.join(folder, name))
        with open(os.path.join(folder, name, 'raw.glb'), 'wb') as f:
            f.write(glb)
        agent.run_blender(agent.Job({'id': 'real' + name}), Quiet(), blender, agent.TIDY, os.path.join(folder, name), {'part': True, 'upright': False, 'faces': 9000, 'side': 256, 'print_mm': 100})
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(shape, ('body', 'part1', 'part2', 'part3')))
    # 벽이 얇은지: 상자는 아니고, 두께가 크기의 0.5%인 판은 얇아서 thin_faces를 받음
    info, body = agent.read_glb(glb)
    plate = np.frombuffer(body, '<f4', 24 * 6).reshape(-1, 3).copy()
    plate[:24, 2] *= .02
    for name, data, thin in (('solid', glb, 0), ('plate', glb.replace(body[:24 * 24], plate.tobytes()), 1)):
        os.makedirs(os.path.join(folder, name))
        with open(os.path.join(folder, name, 'raw.glb'), 'wb') as f:
            f.write(data)
        agent.run_blender(agent.Job({'id': 'real' + name}), Quiet(), blender, agent.TIDY, os.path.join(folder, name), {'part': True, 'upright': False, 'faces': 9000, 'thin_faces': 18000, 'side': 64, 'print_mm': 100})
        with open(os.path.join(folder, name, 'result.json')) as f:
            assert abs(json.load(f)['thin'] - thin) < .1, name
        with open(os.path.join(folder, name, 'log.txt'), encoding='utf-8', errors='replace') as f:
            assert f'{18000 if thin else 9000} faces' in f.read(), name
    spots = np.load(os.path.join(folder, 'body', 'mesh.npz'))['vertices']
    tall = spots[:, 2].max()
    # 엉덩이 하나, 다리 둘, 가슴, 머리, 팔 둘(쇄골·위팔·아래팔·손)
    joints = [[0, 0, .5], [.1, 0, .45], [.1, 0, .25], [-.1, 0, .45], [-.1, 0, .25], [0, 0, .7], [0, 0, .9]]
    parents = [-1, 0, 1, 0, 3, 0, 5]
    for sign in (1, -1):
        for k, x in enumerate((.05, .1, .17, .24)):
            joints.append([sign * x, 0, .75 - .05 * k])
            parents.append(5 if k == 0 else len(joints) - 2)
    joints = np.array(joints) * tall
    near = np.linalg.norm(spots[:, None] - joints[None], axis=2)
    np.savez(os.path.join(folder, 'body', 'rig.npz'), joints=joints, parents=np.array(parents), skin=np.exp(-near / tall * 12))
    options = {'print_mm': 100, 'who': WHO, 'parts': [{**p, 'folder': f'part{i}'} for i, p in enumerate((BAG, SWORD, LAMP), 1)]}
    for rigged in (True, False):
        if not rigged:
            os.remove(os.path.join(folder, 'body', 'rig.npz'))
        agent.run_blender(agent.Job({'id': f'whole{rigged}'}), Quiet(), blender, agent.ASSEMBLE, folder, options)
        with open(os.path.join(folder, 'result.json'), encoding='utf-8') as f:
            about = json.load(f)
        at = about['spots']
        assert about['bones'] == (15 if rigged else 0) and about['named'] == rigged, about
        assert (at['배낭'][1] + at['배낭'][4]) / 2 > .05 and at['검'][0] < 0 and at['등불'][3] > .1, at
        with open(os.path.join(folder, 'model.glb'), 'rb') as f:
            info, _ = agent.read_glb(f.read())
        hung = {n['name']: [info['nodes'][c]['name'] for c in n.get('children', [])] for n in info['nodes']}
        assert len(info['meshes']) == 4 and len(info.get('skins', [])) == rigged, info['nodes']
        assert not rigged or ('배낭' in hung['chest'] and '검' in hung['hand.R'] and '등불' in hung['hips']), hung
        rows = np.fromfile(os.path.join(folder, 'model.stl'), 'u1')[84:]
        rows = np.frombuffer(rows.tobytes(), [('normal', '<f4', 3), ('corners', '<f4', (3, 3)), ('extra', '<u2')])['corners'].reshape(-1, 3)
        assert abs(np.ptp(rows, axis=0).max() - 100) < .1 and abs(rows[:, 2].min()) < .01
        assert all(Image.open(os.path.join(folder, f'view_{i}.png')).size == (640, 640) for i in range(4))
else:
    print('Blender가 없어 조립은 건너뜀')
print('PC의 3D 부품 나누기: 찾은 답·그리게 하는 글·다시 그리기·만드는 차례·조립 모두 통과')
