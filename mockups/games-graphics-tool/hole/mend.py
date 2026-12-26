"""로컬 AI가 만든 모델을 집 PC의 3D 수정 도구(연결 도구 repair_3d_model, tools/mesh_fix)에 맡김: 흠 고치기 + 게임에 맞게 가볍게 다시 굽기 → output/art_hole_ai/fix/<이름>/
mend.py [이름…] [--again] [--watch 분] [--both n]     이름이 없으면 만들어진 것 가운데 아직인 것 모두. --watch: make.py가 만드는 동안 기다리며 나오는 대로. 적어 두는 곳은 mend.json"""
import json, os, sys, threading, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); import make, order
W, BOOK = make.W, make.W + '/mend.json'; done = json.load(open(BOOK, encoding='utf-8')) if os.path.exists(BOOK) else {}; lock = threading.Lock()
STEPS = {'plant': (1.6, 2.4), 'scooter': (1.7, 2.6)}                         # 처음부터 더 줄 것: 면 수의 배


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
    end, both = time.time() + 60 * opt('--watch', 0.0), opt('--both', 1); names, again, busy, bad = [n for n in a if n[0] != '-'], '--again' in a, set(), {}

    def todo():
        skip = open(f'{W}/redo.txt', encoding='utf-8').read().split() if os.path.exists(f'{W}/redo.txt') else []      # 다시 만들 것은 새로 나온 뒤에
        book = json.load(open(make.BOOK, encoding='utf-8')); return [(n, b['glb']) for n, b in book.items() if 'glb' in b and n not in skip and (not names or n in names) and n not in busy and bad.get(n, 0) < 2 and (again or done.get(n, {}).get('from') != b['glb'])]

    def work():
        while True:
            with lock:
                q = todo()
                if q: busy.add(q[0][0])
            if not q:
                if time.time() > end or len(done) >= len(order.MORE): return
                time.sleep(10); continue
            n, j = q[0]
            try: one(n, j)
            except Exception as e: bad[n] = bad.get(n, 0) + 1; print('실패', n, type(e).__name__, str(e)[:300], flush=True)
            if not (again and n not in bad): busy.discard(n)
    T = [threading.Thread(target=work) for _ in range(both)]; [x.start() for x in T]; [x.join() for x in T]; print('끝', len(done), '개, 실패', list(bad), flush=True)
