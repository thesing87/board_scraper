"""로컬 AI로 물건 만들기: 밑그림(draft/) → 로컬 AI가 다시 그림(pic/) → 로컬 AI가 3D로 만듦(glb/). 다음은 mend.py. 일은 집 PC가 하고 여기서는 맡기고 받기만 함 (pc.py).
make.py 이름… [--detail fast|fine] [--again pic|glb] [--redraw 지금 그림을 새 주문으로 고쳐 그리고 3D도 다시]   어디까지 했는지 jobs.json에 적어 두어, 끊겨도 다시 돌리면 이어서 함. 주문은 order.py"""
import json, os, sys, threading, time, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pc, order
HERE = os.path.dirname(os.path.abspath(__file__))
W = os.path.join(pc.ROOT, 'output', 'art_hole_ai'); BOOK = os.path.join(W, 'jobs.json'); lock, sending = threading.Lock(), threading.Lock()
for d in ('pic', 'glb', 'view'): os.makedirs(f'{W}/{d}', exist_ok=True)
book = json.load(open(BOOK, encoding='utf-8')) if os.path.exists(BOOK) else {}


def note(name, **k):
    with lock:
        book.setdefault(name, {}).update(k)
        with open(BOOK + '.new', 'w', encoding='utf-8') as f: json.dump(book, f, ensure_ascii=False, indent=1)
        os.replace(BOOK + '.new', BOOK)


def fetch(job, want, path):
    text, _, bad = pc.call('get_files', job_id=job)
    line = next((l for l in text.splitlines() if l.startswith(f'- {want} ')), None)
    if bad or not line: raise RuntimeError(f'파일 없음 {want}: ' + text[:300].split('http')[0])
    for n in range(3):
        try:
            with urllib.request.urlopen(line.rsplit(': ', 1)[1], timeout=300) as r, open(path + '.new', 'wb') as f:
                while d := r.read(1 << 20): f.write(d)
            os.replace(path + '.new', path); return
        except OSError:
            if n == 2: raise
            time.sleep(5)


def ask(tool, name=None, step=None, **args):
    """맡기고 끝까지 기다림. 한꺼번에 맡길 수 있는 수를 넘으면 기다렸다가. name·step을 주면 번호를 받는 대로 적어 두어, 끊긴 뒤에 다시 맡기지 않고 이어받음"""
    had = book.get(name, {}).get('wait_' + step) if name else None
    while True:
        got = pc.call('get_result', job_id=had) if had else pc.call(tool, **args)
        if got[2] and pc.number(got[0]) is None and ('한꺼번에' in got[0] or '기다리는' in got[0]): time.sleep(15); continue
        break
    job = had or pc.number(got[0])
    if name and job: note(name, **{'wait_' + step: job})
    got = pc.finish(got)
    if name: drop(name, 'wait_' + step)
    if got[2]: raise RuntimeError(got[0][:300])
    return job or pc.number(got[0]), got


def drop(name, key):
    with lock: book.get(name, {}).pop(key, None)


class Full(Exception):
    """하루에 열 수 있는 파일 보내기 주소를 다 씀 (app/claude_files.py의 MAX_BOXES)"""


def send(name, rest):
    """밑그림을 집 PC로 보냄 → (upload_id, 몇 번째 사진). 하루에 열 수 있는 주소가 정해져 있어, 다음에 만들 것까지 한 주소에 세 장(localai.MAX_PICTURES)씩 담음. 담은 것은 하루 동안 씀"""
    with sending:
        had = book.get(name, {}).get('box')
        if had and time.time() - had[2] < 20 * 3600: return had[:2]
        names = [name] + [n for n in rest if n != name and 'pic' not in book.get(n, {}) and 'box' not in book.get(n, {})][:2]
        text, _, bad = pc.call('get_upload_link')
        if bad: raise (Full if '너무 많이' in text else RuntimeError)(text[:200])
        box = text.split('upload_id: ')[1].split()[0]; to = text.split('-T "FILE" "')[1].split('"')[0]
        for i, n in enumerate(names):
            with open(f'{W}/draft/{n}.png', 'rb') as f: d = f.read()
            with urllib.request.urlopen(urllib.request.Request(to + n + '.png', d, {'Content-Type': 'image/png'}, method='PUT'), timeout=120) as r: r.read()
            note(n, box=[box, i + 1, round(time.time())])
        return [box, 1]


def picture(name, rest=(), old=None):
    if book.get(name, {}).get('wait_pic'): job, _ = ask('', name, 'pic')      # 맡겨 둔 것이 있으면 그것부터
    elif old: job, _ = ask('edit_image', name, 'pic', job_id=old, prompt=order.picture(name))      # 앞서 그린 그림을 새 주문으로 고쳐 그림 (보내는 주소를 쓰지 않음)
    else:
        box, i = send(name, rest); job, _ = ask('edit_image', name, 'pic', upload_id=box, photo=i, prompt=order.picture(name))
    fetch(job, 'image.png', f'{W}/pic/{name}.png'); note(name, pic=job)


def model(name, detail):
    t = time.time(); job, got = ask('generate_3d_model', name, 'glb', job_id=book[name]['pic'], detail=detail, upright=False)
    if got[1]: open(f'{W}/view/{name}.jpg', 'wb').write(got[1][0])
    fetch(job, 'model.glb', f'{W}/glb/{name}.glb'); note(name, glb=job, detail=detail, seconds=round(time.time() - t))


def run(names, detail, again=None, both=2, redraw=False):
    """그림과 3D를 한 줄에 두 개씩만 맡겨, 다른 일이 끼어들 수 있게 함"""
    todo, t, bad, tries = list(names), time.time(), [], {}
    say = lambda *x: print(f'{round(time.time() - t)} ' + ' '.join(map(str, x)) + '\n', end='', flush=True)

    def work():
        while True:
            with lock:
                if not todo: return
                n = todo.pop(0)
            try:
                if again == 'pic' and not redraw and n not in tries: drop(n, 'box')      # 밑그림을 새로 찍었을 수 있으니 전에 보낸 것을 쓰지 않음
                if again == 'pic' and n not in tries or 'pic' not in book.get(n, {}): picture(n, list(todo), book.get(n, {}).get('pic') if redraw else None); say(n, '그림')
                if again in ('pic', 'glb') or 'glb' not in book[n]: model(n, detail); say(n, '3D', book[n]['seconds'], '초', os.path.getsize(f'{W}/glb/{n}.glb') >> 20, 'MB')
            except Full as e:
                say('멈춤', n, e)
                with lock: bad.extend([n] + todo); todo.clear()
            except Exception as e:                          # 사이트가 다시 켜지거나 집 PC의 관리 프로그램이 바뀌는 사이면 조금 뒤에 다시
                k = tries[n] = tries.get(n, 0) + 1; say('다시' if k < 4 else '실패', n, type(e).__name__, str(e)[:300]); time.sleep(20 * k)
                with lock: (todo.insert(0, n) if k < 4 else bad.append(n))
    T = [threading.Thread(target=work) for _ in range(both)]; [x.start() for x in T]; [x.join() for x in T]
    say('끝', len(names) - len(bad), '개, 실패', bad); return not bad


if __name__ == '__main__':
    a = sys.argv[1:]; opt = lambda k, d=None: a.pop(a.index(k) + 1) if k in a else d
    detail, again, redraw = opt('--detail', 'fast'), opt('--again'), '--redraw' in a
    sys.exit(0 if run([n for n in a if not n.startswith('--')], detail, 'pic' if redraw else again, redraw=redraw) else 1)
