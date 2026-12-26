"""로컬 AI가 만든 모델을 집 PC의 3D 수정 도구(연결 도구 repair_3d_model, tools/mesh_fix)에 맡김: 흠 고치기 + 게임에 맞게 가볍게 다시 굽기 → output/art_hole_ai/fix/<이름>/
mend.py [이름…] [--again] [--watch 분] [--both n]     이름이 없으면 만들어진 것 가운데 아직인 것 모두. --watch: make.py가 만드는 동안 기다리며 나오는 대로. 적어 두는 곳은 mend.json
--here: 이 PC에 블렌더가 있으면 연결을 거치지 않고 같은 도구를 바로 돌림 (하나에 1분이 안 걸리고 대시보드에 대화가 쌓이지 않음). 둘까지만 나란히. 적어 두는 곳은 local/<이름>/done.json이라 이름을 나눠 여러 번 띄워도 됨"""
import json, os, shutil, subprocess, sys, threading, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); import make, order
W, BOOK = make.W, make.W + '/mend.json'; done = json.load(open(BOOK, encoding='utf-8')) if os.path.exists(BOOK) else {}; lock = threading.Lock()
PY = os.path.join(HERE, '..', '..', '..', 'output', 'art_tool', 'venv', 'Scripts', 'python.exe')      # numpy·scipy·Pillow가 든 파이썬
STEPS = {'plant': (1.6, 2.4), 'scooter': (1.7, 2.6)}                         # 처음부터 더 줄 것: 면 수의 배


def local(name):
    f = f'{W}/local/{name}/done.json'; return json.load(open(f)) if os.path.exists(f) else {}


def here(name, job):
    t = time.time(); faces = 9000 if order.long(name) >= .4 else 5000; out, to = f'{W}/local/{name}', f'{W}/fix/{name}'; os.makedirs(out, exist_ok=True); os.makedirs(to, exist_ok=True); made = f'{out}/{name}.glb'
    for more in STEPS.get(name, (1, 1.8)):
        if os.path.exists(made): os.remove(made)
        said = subprocess.run([PY, '-X', 'utf8', os.path.join(HERE, '..', '..', '..', 'tools', 'mesh_fix', 'fix.py'), f'{W}/glb/{name}.glb', '--faces', str(round(faces * more)), '--kind', 'solid', '--no-ai', '--out', out], capture_output=True, encoding='utf-8', creationflags=0x4000)      # 낮은 우선순위
        if said.returncode: raise RuntimeError(said.stderr[-300:] or said.stdout[-300:])
        if os.path.exists(made): break
    pick = [f for f in (made, f'{out}/다시 나_묶음.glb', f'{out}/다시 나.glb', f'{W}/glb/{name}.glb') if os.path.exists(f)][0]      # 원본이 낫다고 하면(잎이 촘촘한 것) 그래도 가벼운 '다시 나'를 쓰고 눈으로 확인: 6만 면은 휴대폰에 무거움
    shutil.copy(pick, f'{to}/{name}.glb'); shutil.copy(f'{out}/look.jpg', f'{to}/look.jpg'); open(f'{to}/said.txt', 'w', encoding='utf-8').write(said.stdout)
    [os.remove(os.path.join(out, f)) for f in os.listdir(out) if f.endswith(('.npz', '.glb'))]      # 하나에 200MB쯤 되는 중간 파일
    json.dump({'from': job, 'seconds': round(time.time() - t)}, open(f'{out}/done.json', 'w')); print(name, f'{time.time() - t:.0f}초', os.path.getsize(f'{to}/{name}.glb') >> 10, 'KB', '' if pick == made else f'({os.path.basename(pick)}을 씀: 눈으로 볼 것)', flush=True)


def one(name, job):
    t = time.time(); faces = 9000 if order.long(name) >= .4 else 5000; os.makedirs(f'{W}/fix/{name}', exist_ok=True)
    for more in STEPS.get(name, (1, 1.8)):                 # 잎이나 알갱이가 촘촘하면 적은 면으로는 뭉개져 도구가 원본을 그대로 남김: 면을 더 주고 다시
        mended, got = make.ask('repair_3d_model', job_id=job, faces=round(faces * more), kind='solid', title=f'꿀꺽 구멍 {name} 다듬기')
        if '지금 것이 가장 나음' not in got[0]: break
    if got[1]: open(f'{W}/fix/{name}/look.jpg', 'wb').write(got[1][0])
    make.fetch(mended, 'model.glb', f'{W}/fix/{name}/{name}.glb'); open(f'{W}/fix/{name}/said.txt', 'w', encoding='utf-8').write(got[0].split('http')[0])
    with lock:
        done[name] = {'from': job, 'job': mended, 'seconds': round(time.time() - t)}
        with open(BOOK, 'w', encoding='utf-8') as f: json.dump(done, f, indent=1)
    print(name, f'{time.time() - t:.0f}초', os.path.getsize(f'{W}/fix/{name}/{name}.glb') >> 10, 'KB', flush=True)


if __name__ == '__main__':
    a = sys.argv[1:]; opt = lambda k, d: type(d)(a.pop(a.index(k) + 1)) if k in a else d
    end, both = time.time() + 60 * opt('--watch', 0.0), opt('--both', 1); names, again, busy, bad = [n for n in a if n[0] != '-'], '--again' in a, set(), {}; run = here if '--here' in a else one

    def todo():
        skip = open(f'{W}/redo.txt', encoding='utf-8').read().split() if os.path.exists(f'{W}/redo.txt') else []      # 다시 만들 것은 새로 나온 뒤에
        book = json.load(open(make.BOOK, encoding='utf-8')); return [(n, b['glb']) for n, b in book.items() if 'glb' in b and n not in skip and (not names or n in names) and n not in busy and bad.get(n, 0) < 2 and n not in order.HAND and (again or b['glb'] not in (done.get(n, {}).get('from'), local(n).get('from')))]

    def work():
        while True:
            with lock:
                q = todo()
                if q: busy.add(q[0][0])
            if not q:
                if time.time() > end or len(done) >= len(order.MORE): return
                time.sleep(10); continue
            n, j = q[0]
            try: run(n, j)
            except Exception as e: bad[n] = bad.get(n, 0) + 1; print('실패', n, type(e).__name__, str(e)[:300], flush=True)
            if not (again and n not in bad): busy.discard(n)
    T = [threading.Thread(target=work) for _ in range(both)]; [x.start() for x in T]; [x.join() for x in T]; print('끝', len(done), '개, 실패', list(bad), flush=True)
