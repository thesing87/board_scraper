"""만들어지는 대로 하나씩 가볍게: webs.py. 선 모델은 바로 세우고, 옆모습 그림에서 나온 것(물고기 등)은 그대로 둠"""
import json, os, shutil, subprocess, sys, time
H = os.path.dirname(os.path.abspath(__file__)).replace('\\', '/')
B = r'C:\Program Files\Blender Foundation\Blender 5.3\blender.exe'
FACES = dict(turtle=2600, bell=4000, seahorse=1000, octo=1800, mola=900, whale=4500, hammer=2000, column=1400, gate=6500, statue=5000, block=1800, bust=1600, crown=3500, angler=1500, nautilus=1100, firefly=900, gsquid=4500, vent=3600, crystal=1300, tube=3000, geode=1300, heart=2200, dumbo=1500, gulper=1300, isopod=1500, levi=6000, ribs=7000, skull=3000, anem=2400, clam=2200, star=2600, sub2=6000, sub3=6000, sub4=7000) or dict(subf=6000, clown=800, tang=700, puffer=900, shark=2000, jelly=1600, rock=900, spire=1300, coral1=1400, coral2=1300, chest=1800, vase=900, mask=4500, wreck=5000, boat=3000)
FLAT = {'turtle', 'seahorse', 'octo', 'mola', 'whale', 'hammer', 'bust', 'crown', 'angler', 'nautilus', 'firefly', 'gsquid', 'heart', 'dumbo', 'gulper', 'levi', 'star', 'column', 'statue', 'geode', 'clam', 'clown', 'tang', 'puffer', 'shark', 'jelly', 'vase', 'mask'}          # 옆·앞에서 똑바로 본 그림
NOTURN = {'block', 'vent', 'crystal', 'tube', 'anem', 'isopod', 'bell', 'rock', 'spire', 'coral1', 'coral2'}
HAND = {'r_sub2', 'r_sub4', 's_subf', 't_subf'}                                              # 바닥이 둥글어 저절로 못 세움: yaw.json에 각도를 적음
BALL = dict(rock=4, isopod=4)
SIDE = dict(sub2=1024, sub3=1024, sub4=1024, gate=1024, statue=1024, whale=1024, levi=1024, subf=1024, wreck=1024, boat=512)
names = sys.argv[1:]
left = names[:]
start = time.time()
while left and time.time() - start < 7200:
    ready = [n for n in left if os.path.exists(f'{H}/glb/{n}.glb') and time.time() - os.path.getmtime(f'{H}/glb/{n}.glb') > -1]
    if not ready:
        time.sleep(2); continue
    n = ready[0]; k = n[2:]; time.sleep(1); left.remove(n)
    work = f'{H}/web/_{n}'
    o = dict(src=f'{H}/glb/{n}.glb', out=f'{H}/web/{n}.glb', faces=FACES[k], side=SIDE.get(k, 512), upright=k not in FLAT and n not in HAND, turn=k not in FLAT and n not in HAND and k not in NOTURN, views=f'{H}/web/{n}', q=88, ball=BALL.get(k, 0), cage=9 if k in BALL else 2.5, voxel={'vent': .012, 'crystal': .012}.get(k, 0))
    try:
        p = subprocess.run([B, '-b', '--factory-startup', '--python-exit-code', '3', '-P', H + '/web.py', '--', work, json.dumps(o)], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=400)
        line = [x for x in p.stdout.splitlines() if x.startswith('tidy') and 'done' in x]
        print(n, line[-1] if line else '실패 ' + p.stdout[-600:] + p.stderr[-400:], flush=True)
    except subprocess.TimeoutExpired:
        print(n, '시간 넘김', flush=True)
    shutil.rmtree(work, ignore_errors=True)
print('끝', left)
