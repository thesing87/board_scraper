"""3D 고치기 맡기기 (pc_agent/agent.py의 fix_model): 다른 PC에서 받은 GLB를 상자 안의 진짜 Blender로 고침.
도구 자체의 시험은 test_mesh_fix.py. Blender나 그림 라이브러리(Open WebUI의 파이썬)가 없는 PC면 건너뜀 (1분쯤)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import json, shutil, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from concurrent.futures import ThreadPoolExecutor
if os.name != 'nt':
    print('건너뜀: Windows가 아님')
    sys.exit(0)
from fake_pc import FakeEngines, agent, box_glb, boxed_work as work

agent.IMAGING_PYTHON = os.path.expanduser(r'~\LocalAI\open-webui\venv\Scripts\python.exe')
if not agent.find_blender() or not os.path.isfile(agent.IMAGING_PYTHON):
    print('건너뜀: Blender나 그림 라이브러리가 없음')
    sys.exit(0)
agent.WORK = os.path.join(tempfile.mkdtemp(), 'work')
agent.box.sweep = lambda: None      # 관리 프로그램이 지금 쓰는 상자까지 지우지 않게
agent.gpu_memory = lambda: {'used': 0, 'total': 16303}
began, given = time.time(), tempfile.mkdtemp()


class FakeAI(BaseHTTPRequestHandler):
    """가짜 대화 모델: 첫 그림에는 흠 하나, 둘째에는 읽을 수 없는 답, 나머지는 흠 없음"""
    asked, let_go = [], []

    def do_GET(self):
        self.answer({'models': []} if self.path == '/api/ps' else {'version': '1'})

    def do_POST(self):
        q = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        if self.path == '/api/generate':
            self.let_go.append(q)
            return self.answer({})
        self.asked.append(q)
        n = len(self.asked) % 100
        self.answer({'message': {'content': '{"defects": [{"what": "dark\\n stain", "where": "left side"}]}' if n == 1 else '{"defects": [' if n == 2 else '{"defects": []}'}})

    def answer(self, data):
        body = json.dumps(data).encode()
        self.send_response(200)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


server = ThreadingHTTPServer(('127.0.0.1', 0), FakeAI)
threading.Thread(target=server.serve_forever, daemon=True).start()
agent.OLLAMA, agent.COMFY = f'http://127.0.0.1:{server.server_port}', 'http://127.0.0.1:9'      # 이 PC에 진짜 켜져 있는 것은 건드리지 않음
# 망가뜨린 공은 numpy가 있는 파이썬으로 만듦
MAKE = r'''
import os, sys
sys.path.insert(0, sys.argv[1])
import numpy as np, test_mesh_fix as t
at = lambda n: os.path.join(sys.argv[2], n)
p, f = t.ball(48)
m = p[f].mean(1)
hole = (np.abs(m[:, 0]) < .09) & (np.abs(m[:, 1]) < .09) & (m[:, 2] > 0)
bit, bf = t.ball(8, .02, (1.9, .2, 0))
lump, lf = t.ball(14, .5, (0, -1.6, 0))
t.glb(at('broken.glb'), [(p, f[~hole]), (bit, bf), (lump, lf[:, ::-1])])
t.glb(at('bones.glb'), [(p, f)], skins=[dict(joints=[0])])
t.glb(at('big.glb'), [t.ball(110)])
t.glb(at('rough.glb'), [t.ball(9)])
'''
import subprocess
subprocess.run([agent.IMAGING_PYTHON, '-X', 'utf8', '-c', MAKE, os.path.dirname(os.path.abspath(__file__)), given], check=True)
at = lambda name: os.path.join(given, name)
open(at('box.glb'), 'wb').write(box_glb())
# 로컬 AI가 본 것: 먼저 하나만 (가짜 AI가 물은 순서대로 답함)
job, why = work(None, None, [(at('broken.glb'), '공')], fix={'check': True})
assert not why and job.made['fix']['eye'] is True and '지금 1곳' in job.text and 'dark stain @ left side' in job.text and '답을 읽지 못함' in job.text, (why, job.text, job.made)
assert len(FakeAI.asked) == 4 and len(FakeAI.let_go) == 1 and FakeAI.let_go[0]['keep_alive'] == 0 and FakeAI.asked[0]['messages'][0]['images'], (len(FakeAI.asked), FakeAI.let_go)
# AI가 켜지지 않거나, 메모리가 모자라거나, 답하다 꺼져도 고치기는 함
real, FakeEngines.need = FakeEngines.need, lambda self, name, job: (_ for _ in ()).throw(agent.Refused('켜지지 않음'))
assert agent.eye_ready(agent.Job({'id': 'a' * 32}), FakeEngines()) is False
FakeEngines.need, agent.gpu_memory = real, lambda: {'used': 12000, 'total': 16303}
assert agent.eye_ready(agent.Job({'id': 'a' * 32}), FakeEngines()) is False
agent.gpu_memory = lambda: {'used': 0, 'total': 16303}
assert agent.eye_ready(agent.Job({'id': 'a' * 32}), FakeEngines()) is True
with ThreadPoolExecutor(2) as pool:
    broken, rough, bones, check, picture = (f.result() for f in [
        pool.submit(work, None, None, [(at('broken.glb'), '공')], fix={}), pool.submit(work, None, None, [(at('rough.glb'), '공'), (at('big.glb'), '큰 공')], fix={'faces': 1200}),
        pool.submit(work, None, None, [(at('bones.glb'), '사람')], fix={}), pool.submit(work, None, None, [(at('broken.glb'), '공')], fix={'check': True}),
        pool.submit(work, 'pass', None, [(at('box.glb'), '무늬')])])
size = lambda job, name: os.path.getsize(os.path.join(job.dir, name))
job, why = broken
assert '→ 고친 것' in job.text and job.made['fix']['eye'] is True, job.text
assert not why and job.made['fix']['changed'] and job.made['fix']['after'] < job.made['fix']['before'] and job.made['fix']['source'] == 'none' and "'holes': 1" in job.text, (why, job.text, job.made)
assert sorted(f['name'] for f in job.files) == sorted(['model.blend', 'model.glb', 'model.stl', 'light.glb', 'hero.jpg', 'small.jpg', 'out1-before-after.jpg'])
assert all(f['size'] == size(job, f['name']) for f in job.files) and size(job, 'small.jpg') < 400_000 and given not in job.text and 'Users' not in job.text, job.text
shutil.copy(os.path.join(job.dir, 'small.jpg'), common.shot_dir('pc_mesh_fix'))
job, why = rough
assert not why and job.made['fix']['changed'] and job.made['fix']['source'] == 'used' and job.made['faces'] < 1500, (why, job.text, job.made)
assert '뼈대' in bones[1] and not bones[0].files, bones[1]
assert not check[1] and not check[0].made['fix']['changed'] and size(check[0], 'model.glb') == os.path.getsize(at('broken.glb')), (check[1], check[0].made)
assert not picture[1] and any(f['name'] == 'model.glb' for f in picture[0].files), (picture[1], picture[0].text)      # 무늬가 든 GLB도 상자 안에서 저장됨
assert work(None, None, [(at('box.glb'), 'x')], fix={'faces': 'x'})[1] == '잘못된 요청이에요.'
print(f'3D 고치기 맡기기: 고치기·원본에서 다시·재기만·뼈대 거절 모두 통과 ({time.time() - began:.0f}초)')
