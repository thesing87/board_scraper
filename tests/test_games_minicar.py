"""게임 '거실 그랑프리'의 저장 (minicar.py, /api/games/minicar): 한 판의 동전은 한 번만, 있을 수 없는 판은 받지 않기, 메달로 다음 길 열기(메달이 없으면 다섯 판),
차 사기와 황금 레이스카, 가족의 유령 차, 이번 주 가족 순위, 게임 기능이 없는 사람 막기. 그리고 화면(minicar-rules.js)과 같은 숫자를 쓰는지, 화면이 쓰는 모양·그림·소리가 모두 있는지"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT
import re, json, tempfile, threading, socket, urllib.request, urllib.error
from datetime import timedelta
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, accounts, games, minicar
from storage import _db

storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()


def fetch(path, token=None, body=None):
    req = urllib.request.Request(f'http://127.0.0.1:{port}{path}', data=json.dumps(body).encode() if body is not None else None,
                                 headers={'Content-Type': 'application/json', **({'Cookie': f'board_session={token}'} if token else {})})
    try:
        return urllib.request.urlopen(req)
    except urllib.error.HTTPError as e:
        return e


def call(token, body=None, query=''):
    """(상태, 답) body가 있으면 POST"""
    res = fetch(f'/api/games/minicar{query}', token, body)
    return res.status, json.loads(res.read().decode('utf-8'))


def make_user(login_id, name, features):
    accounts.signup(login_id, name, 'pw123456')
    with _db() as conn:
        uid = conn.execute("SELECT id FROM ledger_users WHERE login_id = ?", (login_id,)).fetchone()[0]
    accounts.approve(uid)
    accounts.set_features(uid, features)
    return uid, accounts.login(login_id, 'pw123456')[0]


mom, mom_key = make_user('mom1', '엄마', ['yeye', 'games'])
dad, dad_key = make_user('dad1', '아빠', ['yeye', 'games'])
kid, kid_key = make_user('kid1', '아이', ['yeye', 'games'])
guest, guest_key = make_user('guest1', '손님', ['yeye'])
raced = lambda ms, track=0, **k: {'track': track, 'ms': ms, 'lap': ms // 3 - 100, 'car': 'red', 'tape': [v for i in range(ms // 100) for v in (i, -i, 0, 100)], **k}
finish = lambda key, run, result: call(key, {'action': 'finish', 'run': run, 'result': result})[1]
G = [[int(x * 1000) for x in g] for g in minicar.GOAL]


def rich(uid, coins):
    with _db() as conn, conn:
        minicar._row(conn, uid)
        conn.execute("UPDATE minicar_saves SET coins = ? WHERE user_id = ?", (coins, uid))


# 1) 로그인 전 401, 게임 기능이 없으면 403 (읽기와 쓰기, 유령 모두)
for token, want in ((None, 401), (guest_key, 403)):
    assert call(token)[0] == want and call(token, query='?ghosts=0')[0] == want and call(token, {'action': 'finish', 'run': 'run-aaaa1', 'result': raced(50000)})[0] == want

# 2) 처음: 거실과 빨간 차만
s = call(mom_key)[1]
assert (s['coins'], s['cars'], s['car'], s['best'], s['medals'], s['open'], s['runs'], s['races']) == (0, ['red'], 'red', [None] * 4, [3] * 4, 1, [0] * 4, 0) and s['week'] == {'tracks': [[]] * 4, 'total': [], 'last': None}, s
assert call(mom_key, query='?ghosts=0')[1]['ghosts'] == []
assert call(mom_key, query='?brief=1')[1]['races'] == 0

# 3) 한 판의 동전. 같은 판을 다시 보내면 더하지 않음
r = finish(mom_key, 'run-mom-1', raced(G[0][2] + 1))
assert (r['earned'], r['coins'], r['medal'], r['fresh'], r['record'], r['opened'], r['open'], r['again']) == (25, 25, 3, [], True, None, 1, False), r
r = finish(mom_key, 'run-mom-1', raced(G[0][0]))
assert (r['earned'], r['coins'], r['again'], r['races']) == (0, 25, True, 1)
r = finish(mom_key, 'run-mom-2', raced(G[0][2]))                 # 꼭 그 시간이면 메달
assert (r['earned'], r['medal'], r['fresh'], r['opened'], r['open']) == (45 + 100 + 30, 2, [2], 1, 2), r
r = finish(mom_key, 'run-mom-3', raced(G[0][0]))                 # 은을 건너뛰고 금이면 둘 다
assert (r['earned'], r['medal'], r['fresh'], r['opened'], r['medals']) == (100 + 600 + 30, 0, [0, 1], None, [0, 3, 3, 3]), r
r = finish(mom_key, 'run-mom-4', raced(G[0][0] + 100))
assert (r['earned'], r['fresh'], r['record'], r['best'][0]['ms']) == (70, [], False, G[0][0])

# 4) 있을 수 없는 판: 닫힌 길, 너무 빠르거나 느린 시간, 이상한 값. 없는 차는 빨간 차로
for bad in ({'action': 'finish', 'run': 'x', 'result': raced(50000)}, {'action': 'finish', 'run': 'run-mom-9', 'result': 'nothing'}, {'action': 'finish', 'run': 'run-mom-9', 'result': raced(50000, 2)}, {'action': 'finish', 'run': 'run-mom-9', 'result': raced(50000, -1)},
            {'action': 'finish', 'run': 'run-mom-9', 'result': raced(19999)}, {'action': 'finish', 'run': 'run-mom-9', 'result': {**raced(50000), 'ms': 600001}}, {'action': 'finish', 'run': 'run-mom-9', 'result': {**raced(50000), 'ms': 45000.5}},
            {'action': 'finish', 'run': 'run-mom-9', 'result': {**raced(50000), 'ms': True}}, {'action': 'finish', 'run': 'run-mom-9', 'result': {**raced(50000), 'track': '0'}}, {'action': 'cheat'}, {}, {'action': 'choose', 'key': 'plane'}, {'action': 'choose', 'key': ['red']}):
    assert call(mom_key, bad)[0] == 400, bad
r = finish(mom_key, 'run-mom-5', raced(60000, 1, car='gold', lap=-5, tape='drop table'))
assert r['best'][1] == {'ms': 60000, 'lap': 60000 // 9, 'car': 'red'} and r['races'] == 5 and call(mom_key, query='?ghosts=1')[1]['ghosts'] == []      # 자취가 이상하면 유령만 없음

# 5) 메달이 없어도 다섯 판을 끝까지 달리면 다음 길이 열림
for i in range(minicar.TRY):
    r = finish(kid_key, f'run-kid-{i}', raced(70000 - i))
    assert (r['open'], r['opened']) == ((2, 1) if i == minicar.TRY - 1 else (1, None)), (i, r['open'], r['opened'])
assert r['medals'] == [3] * 4 and r['coins'] == 5 * 25 + 4 * 30 and finish(kid_key, 'run-kid-9', raced(70000, 1))['races'] == 6

# 6) 유령 차: 가족이 세운 가장 빠른 판의 자취가 빠른 차례로. 게임 기능이 없어진 사람은 빠짐
finish(dad_key, 'run-dad-1', raced(G[0][1], tape=[1, 2, 3, 4] * 20))
finish(dad_key, 'run-dad-2', raced(G[0][1] + 500, tape=[9, 9, 9, 9] * 20))      # 더 느린 판은 자취를 바꾸지 않음
g = call(mom_key, query='?ghosts=0')[1]['ghosts']
assert [(x['name'], x['ms'], x['me']) for x in g] == [('엄마', G[0][0], True), ('아빠', G[0][1], False), ('아이', 69996, False)] and g[1]['tape'] == [1, 2, 3, 4] * 20, [(x['name'], x['ms']) for x in g]
accounts.set_features(kid, ['yeye'])
assert len(call(mom_key, query='?ghosts=0')[1]['ghosts']) == 2 and call(mom_key, query='?ghosts=../x')[1]['track'] == 0
accounts.set_features(kid, ['yeye', 'games'])
for bad in ([1.5] * 40, [1] * 41, [10 ** 5] * 40, [1] * 20, [0] * (minicar.TAPE + 4), None, {'a': 1}, [True] * 40):
    assert minicar._tape(bad) is None, str(bad)[:40]

# 7) 차: 동전이 있어야 사고, 산 것은 언제든 갈아탐. 황금 레이스카는 네 길의 금메달로만
rich(mom, 299); assert call(mom_key, {'action': 'choose', 'key': 'blue'})[0] == 400
rich(mom, 1000); s = call(mom_key, {'action': 'choose', 'key': 'blue'})[1]
assert (s['coins'], s['cars'], s['car']) == (700, ['red', 'blue'], 'blue')
assert call(mom_key, {'action': 'choose', 'key': 'red'})[1]['car'] == 'red' and call(mom_key, {'action': 'choose', 'key': 'blue'})[1]['coins'] == 700
assert call(mom_key, {'action': 'choose', 'key': 'gold'})[0] == 400
assert finish(mom_key, 'run-mom-6', raced(G[1][0], 1, car='blue'))['best'][1]['car'] == 'blue'
assert finish(mom_key, 'run-mom-7', raced(G[2][0], 2))['open'] == 4
r = finish(mom_key, 'run-mom-8', raced(G[3][0], 3))
assert r['gift'] == 'gold' and 'gold' in r['cars'] and r['medals'] == [0] * 4 and r['opened'] is None
assert finish(mom_key, 'run-mom-10', raced(G[3][0] - 1, 3, car='gold'))['gift'] is None and call(mom_key, {'action': 'choose', 'key': 'gold'})[1]['car'] == 'gold'

# 8) 이번 주 가족 순위: 길마다 빠른 차례대로 점수, 지난주 1등
w = call(dad_key)[1]['week']
assert [(x['name'], x['ms'], x['me']) for x in w['tracks'][0]] == [('엄마', G[0][0], False), ('아빠', G[0][1], True), ('아이', 69996, False)]
assert [(x['name'], x['points']) for x in w['total']] == [('엄마', 40), ('아이', 12), ('아빠', 7)] and w['last'] is None, w['total']      # 아이는 거실 셋째 5점과 부엌 둘째 7점
before = (games.week_start() - timedelta(days=2)).strftime('%Y-%m-%d %H:%M:%S')
with _db() as conn, conn:
    conn.execute("UPDATE minicar_runs SET created_at = ? WHERE user_id = ?", (before, mom))
w = call(dad_key)[1]['week']
assert [(x['name'], x['points']) for x in w['total']] == [('아이', 17), ('아빠', 10)] and w['last'] == {'name': '엄마', 'points': 40}
b = call(dad_key, query='?brief=1')[1]
assert (b['run'], b['rank'], b['players'], b['best'], b['golds'], b['races'], b['where_to'], b['cars']) == (None, 2, 2, 1, 0, 2, '부엌', 1), b

# 9) 화면과 같은 숫자
js = open(os.path.join(ROOT, 'app/static/minicar-rules.js'), encoding='utf-8').read()
rows = lambda name: re.search(rf'export const {name} = [\[{{]\n(.*?)\n[\]}}];', js, re.S).group(1)
tracks = re.findall(r"name: '([^']+)', goal: (\[[^\]]+\]).*?song: (\d)", rows('TRACKS'))
assert [(n, tuple(json.loads(g)), int(s)) for n, g, s in tracks] == [(minicar.TRACKS[i], minicar.GOAL[i], i + 1) for i in range(4)], tracks
assert all(a < b < c for a, b, c in minicar.GOAL) and all(minicar.FAST < g[0] * 1000 * .8 for g in minicar.GOAL)
cars = re.findall(r"(\w+): \{ name: '[^']+', cost: (\d+),( gift: 1,)?", rows('CARS'))
assert {k: int(c) for k, c, _ in cars} == minicar.CARS and [k for k, _, g in cars if g] == [minicar.GIFT]
one = lambda name: re.search(rf'\b{name} = (\[[^\]]+\]|\d+)', js).group(1)
assert tuple(json.loads(one('PAY'))) == minicar.PAY and tuple(json.loads(one('FIRST'))) == minicar.FIRST and int(one('RECORD')) == minicar.RECORD and tuple(json.loads(one('POINTS'))) == minicar.POINTS and int(one('TRY')) == minicar.TRY
assert minicar.TAPE == int(re.search(r'trail\.slice\(0, (\d+)\)', open(os.path.join(ROOT, 'app/static/minicar.js'), encoding='utf-8').read()).group(1))

# 10) 화면이 쓰는 모양·그림·소리가 모두 있고 열림
view, sound, place, main, page, css = (open(os.path.join(ROOT, 'app/static', n), encoding='utf-8').read() for n in ('minicar-view.js', 'minicar-sound.js', 'minicar-tracks.js', 'minicar.js', 'minicar.html', 'minicar.css'))
statues = {k for block in re.findall(r'statue: \[(\[.*?\])\],', place) for k in re.findall(r"\['(\w+)'", block)}
toys = (set(re.findall(r"put\.(?:one|stack|pins)\('(\w+)'", place)) | set(re.findall(r"put\.pyramid\([^)]*?'(\w+)'\)", place))) - {'block', 'domino'}
shapes = set(minicar.CARS) | statues | toys | {k for k in ('engine', 'wagon', 'duck') if f"'{k}'" in view}
pictures = {f'{k}-n' for k in minicar.CARS} | set(re.findall(r"'([\w-]+)'", re.search(r"const arts = \[(.*?)\.\.\.", view).group(1))) | set(re.findall(r"art: '(\w+)'", place)) | {'card', 'icon'} | {f'i-{k}' for k in minicar.CARS}
sounds = {'menu', '1', '2', '3', '4'} | set(re.findall(r"once\('(\w+)'", sound)) | set(re.findall(r"spin\('(\w+)'", sound))
have = set(os.listdir(os.path.join(ROOT, 'app/static/minicar')))
rims = dict(re.findall(r"(\w+): \['(\w+)', '#", re.search(r'const RIM = \{(.*?)\};', view).group(1)))
assert set(rims) == set(minicar.CARS), rims
files = {f'm-{k}.json' for k in shapes} | {f'w-{k}.json' for k in rims.values()} | {f'{k}.webp' for k in shapes | pictures} | {f's-{k}.mp3' for k in sounds} | {'title.woff2', 'share.jpg'}
assert files <= have, ('없음', sorted(files - have))
assert have <= files, ('안 쓰는 것', sorted(have - files))
for name in sorted(files):
    res = fetch('/minicar/' + name); body = res.read()
    assert res.status == 200 and res.headers['Content-Type'] == {'webp': 'image/webp', 'jpg': 'image/jpeg', 'json': 'application/json', 'mp3': 'audio/mpeg', 'woff2': 'font/woff2'}[name.split('.')[-1]] and len(body) > 100, (name, res.status)
    if name.endswith('.json'):
        assert ({'groups', 'p', 'n', 'i'} if name.startswith('w-') else {'size', 'p', 'n', 'u', 'i'}) <= set(json.loads(body)), name
for path in ('/minicar/nothing.webp', '/minicar/../web_server.py', '/minicar/title.js'):
    assert fetch(path).status in (404, 403, 400), path

print('OK test_games_minicar')
