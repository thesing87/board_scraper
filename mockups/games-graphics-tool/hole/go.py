"""멈춘 데부터 이어 하기: 안 만든 것 만들기 → redo.txt에 적힌 것 다시 만들기 → 아직인 것 다듬기. 끊겨도 다시 돌리면 남은 것만 함
python -X utf8 -u go.py [--list 하지 않고 남은 일만 보여 줌] [--save 다른 PC로 옮길 기록을 state/에 적음] [--bring state/의 기록으로 결과를 집 PC에서 다시 받아 옴]
다른 PC로 옮기기: 하던 PC에서 --save 하고 커밋·푸시 → 다른 PC에서 pull, pc.py login, --bring. 그림과 모델(수백 MB)은 깃에 넣지 않고 작업 번호로 받음
다시 만들 것은 output/art_hole_ai/redo.txt에 한 줄에 하나: 'pic 이름'(새 밑그림으로 그림부터, 밑그림은 먼저 draft.py로) 또는 'glb 이름'(같은 그림으로 3D만). 다 되면 그 줄을 지움"""
import json, os, shutil, subprocess, sys, threading
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); import make, order, pc
W, REDO, S = make.W, make.W + '/redo.txt', os.path.join(HERE, 'state')


def redo(): return [l.split() for l in open(REDO, encoding='utf-8').read().splitlines() if l.strip()] if os.path.exists(REDO) else []


def rough():
    done = read(W + '/mend.json'); return [n for n in order.MORE if n not in order.HAND and (make.book.get(n, {}).get('glb') not in (done.get(n, {}).get('from'), read(f'{W}/local/{n}/done.json').get('from')) or 'glb' not in make.book.get(n, {}))]


def read(path): return json.load(open(path, encoding='utf-8')) if os.path.exists(path) else {}


def write(path, d):
    with open(path + '.new', 'w', encoding='utf-8') as f: json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(path + '.new', path)


def save():
    """공개 저장소이니 작업 번호만. 파일 보내기 번호(box)와 맡긴 채인 것은 빼고, 다시 만들 때 보낼 밑그림과 비교할 옛 사진은 다시 받을 수 없어 함께 둠"""
    shutil.rmtree(S, ignore_errors=True); os.makedirs(S + '/draft'); os.makedirs(S + '/before')
    write(S + '/jobs.json', {n: {k: v for k, v in b.items() if k in ('pic', 'glb', 'detail', 'seconds')} for n, b in make.book.items()}); write(S + '/mend.json', read(W + '/mend.json'))
    with open(S + '/redo.txt', 'w', encoding='utf-8', newline='\n') as f: f.write(''.join(f'{k} {n}\n' for k, n in redo()))
    for k, n in redo():
        if k == 'pic': shutil.copy(f'{W}/draft/{n}.png', S + '/draft')
    for f in sorted(os.listdir(W + '/before')) if os.path.isdir(W + '/before') else []:
        if f.endswith('.jpg'): shutil.copy(f'{W}/before/{f}', S + '/before')
    print('저장함', len(make.book), '개,', sum(os.path.getsize(os.path.join(d, f)) for d, _, q in os.walk(S) for f in q) >> 10, 'KB → 커밋하고 푸시할 것')


def bring():
    """이미 있는 것은 건너뛰니 끊겨도 다시 돌리면 됨. 이 PC가 더 나중에 만든 것(번호가 큼)은 그대로 둠"""
    here, mended, jobs, fixes, todo, bad, lock = make.book, read(W + '/mend.json'), read(S + '/jobs.json'), read(S + '/mend.json'), [], [], threading.Lock(); got = read(W + '/brought.json')
    for d in ('draft', 'before', 'pic', 'glb', 'view', 'fix'): os.makedirs(f'{W}/{d}', exist_ok=True)
    had = {f'{n} {k}': b.get(q) for n, b in here.items() for k, q in (('pic', 'pic'), ('glb', 'glb'), ('view', 'glb'))} | {f'{n} {k}': m['job'] for n, m in mended.items() for k in ('fix', 'look')}      # 이 PC에서 만든 것
    late = [n for n in jobs if here.get(n, {}).get('glb', 0) > jobs[n]['glb'] or mended.get(n, {}).get('job', 0) > fixes.get(n, {}).get('job', 0)]
    for n in jobs:
        if n not in late: here[n] = dict(jobs[n])
        if n in fixes and n not in late: mended[n] = fixes[n]
    def need(key, job, path, how):
        if not (os.path.exists(path) and job in (got.get(key), had.get(key))): todo.append((key, job, path, how))
    def picture(job, path):
        text, pics, no = pc.call('get_result', job_id=job)
        if no or not pics: raise RuntimeError('사진 없음 ' + text[:80])
        with open(path, 'wb') as f: f.write(pics[0])
        return text
    def look(job, path):
        text = picture(job, path)
        with open(os.path.join(os.path.dirname(path), 'said.txt'), 'w', encoding='utf-8') as f: f.write(text.split('http')[0])
    for n in jobs:
        if n in late: continue
        need(n + ' pic', jobs[n]['pic'], f'{W}/pic/{n}.png', lambda j, p: make.fetch(j, 'image.png', p)); need(n + ' glb', jobs[n]['glb'], f'{W}/glb/{n}.glb', lambda j, p: make.fetch(j, 'model.glb', p)); need(n + ' view', jobs[n]['glb'], f'{W}/view/{n}.jpg', picture)
        if n in fixes: os.makedirs(f'{W}/fix/{n}', exist_ok=True); need(n + ' fix', fixes[n]['job'], f'{W}/fix/{n}/{n}.glb', lambda j, p: make.fetch(j, 'model.glb', p)); need(n + ' look', fixes[n]['job'], f'{W}/fix/{n}/look.jpg', look)
    print('받을 것', len(todo), '| 이 PC가 더 새것이라 그대로 두는 것', *late or ['없음'], flush=True); total = len(todo)
    def work():
        while True:
            with lock:
                if not todo: return
                key, job, path, how = todo.pop(0)
            try:
                how(job, path)
                with lock:
                    got[key] = job
                    if len(got) % 20 == 0: write(W + '/brought.json', got); print(total - len(todo), '/', total, flush=True)
            except Exception as e: bad.append(key); print('못 받음', key, type(e).__name__, str(e)[:160], flush=True)
    T = [threading.Thread(target=work) for _ in range(5)]; [t.start() for t in T]; [t.join() for t in T]; write(W + '/brought.json', got)
    write(make.BOOK, here); write(W + '/mend.json', mended)
    for d in ('draft', 'before'):
        for f in os.listdir(f'{S}/{d}') if os.path.isdir(f'{S}/{d}') else []: shutil.copy(f'{S}/{d}/{f}', f'{W}/{d}')
    if not late or not os.path.exists(REDO): shutil.copy(S + '/redo.txt', REDO)
    print('끝, 못 받은 것', bad or '없음', flush=True); return not bad


if '--save' in sys.argv: sys.exit(save())
if '--list' not in sys.argv: pc.ready()
if '--bring' in sys.argv and not bring(): sys.exit(1)
new = [n for n in order.MORE if 'glb' not in make.book.get(n, {})]; print('안 만든 것', len(new), *new); print('다시 만들 것', len(redo()), *[' '.join(r) for r in redo()], sep=' | '); print('다듬을 것', len(rough()), *rough(), flush=True)
if '--list' in sys.argv or '--bring' in sys.argv: sys.exit()
if new and not make.run(new, 'fast'): sys.exit('못 만든 것이 있어 멈춤: 하루 제한이면 내일 다시')
while q := redo():
    kind = q[0][0]; two = [n for k, n in q if k == kind][:2]
    if not make.run(two, 'fast', kind): sys.exit('다시 만들기 실패: ' + ' '.join(two))
    with open(REDO, 'w', encoding='utf-8') as f: f.write(''.join(f'{k} {n}\n' for k, n in q if not (k == kind and n in two)))
sys.exit(subprocess.call([sys.executable, '-X', 'utf8', '-u', os.path.join(HERE, 'mend.py'), '--both', '2']))
