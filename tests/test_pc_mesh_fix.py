"""3D 고치기 맡기기 (pc_agent/agent.py의 fix_model): 다른 PC에서 받은 GLB를 상자 안의 진짜 Blender로 고침.
도구 자체의 시험은 test_mesh_fix.py. Blender나 그림 라이브러리(Open WebUI의 파이썬)가 없는 PC면 건너뜀 (1분쯤)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import shutil, tempfile, time
from concurrent.futures import ThreadPoolExecutor
if os.name != 'nt':
    print('건너뜀: Windows가 아님')
    sys.exit(0)
from fake_pc import agent, box_glb, boxed_work as work

agent.IMAGING_PYTHON = os.path.expanduser(r'~\LocalAI\open-webui\venv\Scripts\python.exe')
if not agent.find_blender() or not os.path.isfile(agent.IMAGING_PYTHON):
    print('건너뜀: Blender나 그림 라이브러리가 없음')
    sys.exit(0)
agent.WORK = os.path.join(tempfile.mkdtemp(), 'work')
agent.gpu_memory = lambda: {'used': 0, 'total': 16303}
began, given = time.time(), tempfile.mkdtemp()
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
with ThreadPoolExecutor(2) as pool:
    broken, rough, bones, check, picture = (f.result() for f in [
        pool.submit(work, None, None, [(at('broken.glb'), '공')], fix={}), pool.submit(work, None, None, [(at('rough.glb'), '공'), (at('big.glb'), '큰 공')], fix={'faces': 1200}),
        pool.submit(work, None, None, [(at('bones.glb'), '사람')], fix={}), pool.submit(work, None, None, [(at('broken.glb'), '공')], fix={'check': True}),
        pool.submit(work, 'pass', None, [(at('box.glb'), '무늬')])])
size = lambda job, name: os.path.getsize(os.path.join(job.dir, name))
job, why = broken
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
