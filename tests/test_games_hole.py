"""게임 '꿀꺽 구멍'의 저장 (hole.py, /api/games/hole): 한 판은 한 번만, 있을 수 없는 점수는 깎거나 받지 않기, 판마다 최고 %와 별,
이번 주 가족 순위와 지난주 1등, 게임 기능이 없는 사람 막기. 그리고 화면(hole-stages.js·hole.js)과 같은 숫자를 쓰는지, 화면이 쓰는 그림이 모두 있는지"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT
import re, json, tempfile, threading, socket, urllib.request, urllib.error
from datetime import timedelta
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, accounts, games, hole
from storage import _db

storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
threading.Thread(target=web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer).serve_forever, daemon=True).start()


def fetch(path, token=None, body=None):
    req = urllib.request.Request(f'http://127.0.0.1:{port}{path}', data=json.dumps(body).encode() if body is not None else None,
                                 headers={'Content-Type': 'application/json', **({'Cookie': f'board_session={token}'} if token else {})})
    try:
        return urllib.request.urlopen(req)
    except urllib.error.HTTPError as e:
        return e


def call(token, body=None, query=''):
    """(상태, 답) body가 있으면 POST"""
    res = fetch(f'/api/games/hole{query}', token, body)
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
ate = lambda score, stage=0, stars=1, **k: {'stage': stage, 'score': score, 'stars': stars, 'eaten': 50, 'secs': 120, **k}
finish = lambda key, run, result: call(key, {'action': 'finish', 'run': run, 'result': result})[1]

# 1) 로그인 전 401, 게임 기능이 없으면 403
for token, want in ((None, 401), (guest_key, 403)):
    assert call(token)[0] == want and call(token, {'action': 'finish', 'run': 'run-aaaa1', 'result': ate(100)})[0] == want

# 2) 처음
s = call(mom_key)[1]
assert (s['best'], s['stars'], s['plays'], s['week']) == ([0] * 4, [0] * 4, [0] * 4, {'stages': [[]] * 4, 'total': [], 'last': None}), s
b = call(mom_key, query='?brief=1')[1]
assert (b['run'], b['rank'], b['players'], b['best'], b['most'], b['plays'], b['where_to'], b['pct']) == (None, None, 0, 0, 12, 0, '거실', 0), b

# 3) 한 판은 한 번만. 최고 %와 별은 판마다 따로 가장 좋은 것
r = finish(mom_key, 'run-mom-1', ate(7505, stars=2))
assert (r['again'], r['record'], r['best'], r['stars'], r['plays']) == (False, True, [50, 0, 0, 0], [2, 0, 0, 0], [1, 0, 0, 0]), r
r = finish(mom_key, 'run-mom-1', ate(15000, stars=3))
assert (r['again'], r['record'], r['best'], r['plays']) == (True, False, [50, 0, 0, 0], [1, 0, 0, 0]), r
r = finish(mom_key, 'run-mom-2', ate(3000, stars=3))
assert (r['record'], r['best'], r['stars'], r['plays']) == (False, [50, 0, 0, 0], [3, 0, 0, 0], [2, 0, 0, 0]), r
r = finish(mom_key, 'run-mom-3', ate(hole.TOTAL[0] - 5, stars=3))
assert r['best'][0] == 99 and r['record']                          # 100은 다 삼켰을 때만
r = finish(mom_key, 'run-mom-4', ate(hole.TOTAL[0], stars=3, secs=97))
assert r['best'][0] == 100 and r['week']['stages'][0] == [{'name': '엄마', 'score': hole.TOTAL[0], 'pct': 100, 'secs': 97, 'me': True}], r['week']['stages'][0]
assert finish(mom_key, 'run-mom-5', ate(0, 1, 0, eaten=0))['week']['stages'][1] == []      # 하나도 못 삼킨 판은 순위에 없음

# 4) 있을 수 없는 판은 받지 않고, 넘친 값은 깎음
for bad in ({'action': 'finish', 'run': 'x', 'result': ate(5)}, {'action': 'finish', 'run': 'run-mom-9', 'result': 'nothing'}, {'action': 'finish', 'run': 'run-mom-9', 'result': ate(5, 4)}, {'action': 'finish', 'run': 'run-mom-9', 'result': ate(5, -1)},
            {'action': 'finish', 'run': 'run-mom-9', 'result': ate(5, '0')}, {'action': 'finish', 'run': 'run-mom-9', 'result': ate(5, True)}, {'action': 'finish', 'run': 'run-mom-9', 'result': ate(5, None)}, {'action': 'cheat'}, {}):
    assert call(mom_key, bad)[0] == 400, bad
with _db() as conn:
    assert conn.execute("SELECT COUNT(*) FROM hole_scores WHERE run_id = 'run-mom-9'").fetchone()[0] == 0
assert hole.settle(ate(10 ** 9, 3, 99, eaten=10 ** 9, secs=1)) == {'stage': 3, 'score': hole.TOTAL[3], 'stars': 3, 'eaten': hole.THINGS[3], 'secs': hole.FASTEST}
assert hole.settle(ate(1003, 2, -4, eaten=-1, secs=40)) == {'stage': 2, 'score': 1000, 'stars': 0, 'eaten': 0, 'secs': 120}      # 남긴 것이 있으면 2분을 다 쓴 것
assert hole.settle({'stage': 1, 'score': 'many', 'stars': None}) == {'stage': 1, 'score': 0, 'stars': 0, 'eaten': 0, 'secs': 120}

# 5) 이번 주 가족 순위: 점수가 높은 차례, 같으면 일찍 끝낸 차례. 합계는 판마다 최고를 더한 것
finish(dad_key, 'run-dad-1', ate(hole.TOTAL[0], stars=3, secs=88))
finish(dad_key, 'run-dad-2', ate(4000, 3))
finish(kid_key, 'run-kid-1', ate(9000, 2)); finish(kid_key, 'run-kid-2', ate(8000, 2))
w = finish(mom_key, 'run-mom-6', ate(5000, 3))['week']
assert [(r['name'], r['secs']) for r in w['stages'][0]] == [('아빠', 88), ('엄마', 97)] and [r['name'] for r in w['stages'][3]] == ['엄마', '아빠'] and len(w['stages'][2]) == 1
assert [(r['name'], r['score'], r['me']) for r in w['total']] == [('엄마', hole.TOTAL[0] + 5000, True), ('아빠', hole.TOTAL[0] + 4000, False), ('아이', 9000, False)] and w['last'] is None, w['total']
b = call(dad_key, query='?brief=1')[1]
assert (b['rank'], b['players'], b['best'], b['plays'], b['where_to'], b['pct']) == (2, 3, 4, 2, '동네', 21), b
accounts.set_features(kid, ['yeye'])
assert len(call(mom_key)[1]['week']['total']) == 2 and call(kid_key)[0] == 403      # 게임 기능이 없어진 사람은 빠짐
accounts.set_features(kid, ['yeye', 'games'])
with _db() as conn, conn:       # 지난주로 옮기면 이번 주 순위에서 빠지고 지난주 1등이 됨. 최고 기록은 그대로
    conn.execute("UPDATE hole_scores SET created_at = ?", ((games.week_start() - timedelta(days=2)).strftime('%Y-%m-%d %H:%M:%S'),))
s = call(kid_key)[1]
assert s['week'] == {'stages': [[]] * 4, 'total': [], 'last': {'name': '엄마', 'score': hole.TOTAL[0] + 5000}} and s['best'] == [0, 0, 52, 0], s

# 6) 화면과 같은 숫자, 화면이 쓰는 그림이 모두 있음
static = os.path.join(ROOT, 'app', 'static')
read = lambda name: open(os.path.join(static, name), encoding='utf-8').read()
stages, code, page = read('hole-stages.js'), read('hole.js'), read('hole.html')
assert tuple(re.findall(r"\{ id: '\w+', name: '([^']+)'", stages)) == hole.STAGES and int(re.search(r'const TIME = (\d+);', code).group(1)) == hole.TIME
have = {f.rsplit('.', 1)[0] for f in os.listdir(os.path.join(static, 'hole')) if f.endswith(('.webp', '.bin'))}
table = lambda name: set(re.findall(r"\b(\w+): \[", re.search(rf"export const {name} = \{{(.*?)\n\}};", stages, re.S).group(1)))
used = {f'm-{k}' for k in table('KIND')}      # 물건마다 모양 파일 하나, 크기 상자도 빠짐없이
assert table('KIND') == table('BOX'), table('KIND') ^ table('BOX')
assert len(used) > 80 and not used - have, sorted(used - have)
assert not set(re.findall(r"'(t-[a-z0-9-]+)'", stages)) - have and not {f'i-{k}' for k in re.findall(r"icon: '(\w+)'", stages)} - have
for name in ('card.webp', 'icon.webp', 'share.jpg', 'jua.woff2'):
    assert os.path.getsize(os.path.join(static, 'hole', name)) > 5000, name
letters = set(read('hole/jua.txt'))
assert not {c for t in (stages, code, page) for c in t if '가' <= c <= '힣'} - letters, '글을 고친 뒤 mockups/games-graphics-tool/hole/stamp.py를 돌리지 않음'
assert not [f for f in os.listdir(os.path.join(static, 'hole')) if f.endswith('.json')]
res = fetch('/hole/m-apple.bin')
assert res.status == 200 and res.headers['Content-Type'] == 'application/octet-stream' and 'max-age' in res.headers['Cache-Control'] and fetch('/hole-model.js').status == 200 and fetch('/hole/no-such.webp').status == 404 and fetch('/hole/OFL.txt').status == 404
print('ALL OK')
