"""게임 '서고의 밤'의 저장 (games.py, /api/games/seogo): 하던 판을 다른 기기에서 이어 하기, 한 판의 점수와 금화는 한 번만,
금화로 힘 키우기, 이번 주 가족 순위(키운 힘 없이 한 판만), 게임 기능이 없는 사람 막기"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT
import re, json, tempfile, threading, socket, urllib.request, urllib.error
from datetime import datetime, timedelta
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, accounts, games
from storage import _db

storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()


def call(token, body=None, query=''):
    """(상태, 답) body가 있으면 POST"""
    req = urllib.request.Request(f'http://127.0.0.1:{port}/api/games/seogo{query}', data=json.dumps(body).encode() if body is not None else None,
                                 headers={'Content-Type': 'application/json', **({'Cookie': f'board_session={token}'} if token else {})})
    try:
        res = urllib.request.urlopen(req)
    except urllib.error.HTTPError as e:
        res = e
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
kid, kid_key = make_user('kid1', '막내', ['yeye', 'games'])
guest, guest_key = make_user('friend1', '친구', ['board'])

# 1) 로그인 전 401, 게임 기능이 없으면 403 (읽기와 쓰기 모두)
for token, want in ((None, 401), (guest_key, 403)):
    assert call(token)[0] == want and call(token, {'action': 'buy', 'key': 'hp', 'level': 0})[0] == want

# 2) 처음: 금화 0, 하던 판 없음, 순위 비어 있음
code, s = call(mom_key)
assert code == 200 and s['gold'] == 0 and s['power'] == {} and s['run'] is None and s['best'] is None and s['plays'] == 0, s
assert s['week']['rows'] == [] and s['week']['last'] is None and s['shop']['hp'][0] == 100, s

# 3) 하던 판: 휴대폰에서 저장 → PC에서 그대로 읽음. 순번이 늦은 저장은 받지 않고 지금 상태를 돌려줌
RUN = {'v': 1, 't': 341.5, 'lv': 14, 'w': [['quill', 5, 1], ['cat', 2, 0]], 'tl': {'coffee': 2}, 'power': {}}
assert call(mom_key, {'action': 'save', 'run': 'run-aaaa1', 'seq': 3, 'data': RUN})[1]['stale'] is False
run = call(mom_key)[1]['run']
assert run == {'id': 'run-aaaa1', 'seq': 3, 'data': RUN}, run
newer = {**RUN, 't': 400, 'lv': 17}
assert call(mom_key, {'action': 'save', 'run': 'run-aaaa1', 'seq': 5, 'data': newer})[1]['stale'] is False
old = call(mom_key, {'action': 'save', 'run': 'run-aaaa1', 'seq': 4, 'data': RUN})[1]
assert old['stale'] is True and old['state']['run']['data']['t'] == 400, old
assert call(dad_key)[1]['run'] is None     # 다른 사람 것은 보이지 않음
# 카드에 쓰는 한 줄
b = call(mom_key, query='?brief=1')[1]
assert b['run'] == {'level': 17, 'left': 200} and b['rank'] is None and b['players'] == 0 and 'shop' not in b, b
# 망가진 값은 400
for bad in ({'action': 'save', 'run': 'x', 'seq': 1, 'data': RUN}, {'action': 'save', 'run': 'run-aaaa2', 'seq': 0, 'data': RUN}, {'action': 'save', 'run': 'run-aaaa2', 'seq': 1, 'data': {'v': 1}},
            {'action': 'save', 'run': 'run-aaaa2', 'seq': 1, 'data': {**RUN, 'x': 'a' * 30000}}, {'action': 'finish', 'run': 'run-aaaa1'}, {'action': 'nope'}, {}):
    assert call(mom_key, bad)[0] == 400, bad

# 4) 끝내기: 점수는 서버가 셈, 금화가 쌓이고 하던 판이 비워짐. 같은 판을 다시 보내도 한 번만
END = {'secs': 600, 'kills': 3000, 'level': 40, 'bosses': 3, 'win': True, 'gold': 420, 'ranked': True}
code, f = call(mom_key, {'action': 'finish', 'run': 'run-aaaa1', 'result': END})
assert code == 200 and f['score'] == 6000 + 6000 + 2000 + 4500 + 3000 and f['earned'] == 420 and f['gold'] == 420 and f['run'] is None and f['record'] and not f['again'], f
f = call(mom_key, {'action': 'finish', 'run': 'run-aaaa1', 'result': END})[1]
assert f['again'] and f['earned'] == 0 and f['gold'] == 420 and f['plays'] == 1 and f['wins'] == 1 and not f['record'], f
late = call(mom_key, {'action': 'save', 'run': 'run-aaaa1', 'seq': 9, 'data': newer})[1]     # 이미 끝난 판을 다른 기기가 뒤늦게 저장
assert late['stale'] is True and late['state']['run'] is None, late
# 앞뒤가 맞지 않는 값은 있을 수 있는 만큼만: 10분을 못 채웠는데 이겼다거나 금화가 터무니없음
f = call(kid_key, {'action': 'finish', 'run': 'run-kid01', 'result': {'secs': 100, 'kills': -5, 'level': 'x', 'bosses': 99, 'win': True, 'gold': 10**9, 'ranked': True}})[1]
assert f['score'] == 1000 + 50 + 4500 and f['gold'] == 500 and f['wins'] == 0, f

# 5) 순위: 키운 힘을 쓴 판은 빠지고, 저마다 가장 잘한 판끼리. 나는 me로
assert call(dad_key, {'action': 'finish', 'run': 'run-dad01', 'result': {**END, 'kills': 9000, 'ranked': False}})[1]['best']['score'] == 33500
rows = call(dad_key)[1]['week']['rows']
assert [r['name'] for r in rows] == ['엄마', '막내'] and not any(r['me'] for r in rows), rows
call(dad_key, {'action': 'finish', 'run': 'run-dad02', 'result': {**END, 'kills': 4000}})
call(dad_key, {'action': 'finish', 'run': 'run-dad03', 'result': {**END, 'kills': 100, 'win': False, 'secs': 50}})
rows = call(dad_key)[1]['week']['rows']
assert [(r['name'], r['me'], r['score']) for r in rows] == [('아빠', True, 23500), ('엄마', False, 21500), ('막내', False, 5550)] and rows[0]['win'] and rows[0]['secs'] == 600, rows
b = call(mom_key, query='?brief=1')[1]
assert b['rank'] == 2 and b['players'] == 3 and b['run'] is None and b['best'] == 21500 and b['gold'] == 420, b
# 지난주 기록은 이번 주 순위에서 빠지고 '지난주 1등'으로. 게임 기능을 끈 사람은 순위에서 빠짐
monday = games.week_start()
assert monday.weekday() == 0 and monday <= datetime.now() < monday + timedelta(days=7)
assert games.week_start(datetime(2026, 12, 20, 23, 59)) == datetime(2026, 12, 14) and games.week_start(datetime(2026, 12, 21)) == datetime(2026, 12, 21)
with _db() as conn, conn:
    conn.execute("UPDATE seogo_scores SET created_at = ? WHERE user_id = ?", ((monday - timedelta(hours=1)).strftime('%Y-%m-%d %H:%M:%S'), dad))
week = call(mom_key)[1]['week']
assert [r['name'] for r in week['rows']] == ['엄마', '막내'] and week['last'] == {'name': '아빠', 'score': 23500}, week
accounts.set_features(kid, ['yeye'])
assert [r['name'] for r in call(mom_key)[1]['week']['rows']] == ['엄마']

# 6) 힘 키우기: 값만큼 줄고 한 단계 오름. 두 번 눌려도(본 단계가 다르면) 한 번만, 모자라거나 끝까지 키웠으면 거절
s = call(mom_key, {'action': 'buy', 'key': 'hp', 'level': 0})[1]
assert s['gold'] == 320 and s['power'] == {'hp': 1}, s
s = call(mom_key, {'action': 'buy', 'key': 'hp', 'level': 0})[1]
assert s['gold'] == 320 and s['power'] == {'hp': 1}, s
code, s = call(mom_key, {'action': 'buy', 'key': 'life', 'level': 0})
assert code == 400 and '모자라요' in s['message'], s
assert call(mom_key, {'action': 'buy', 'key': 'nope', 'level': 0})[0] == 400
with _db() as conn, conn:
    conn.execute("UPDATE seogo_saves SET gold = 5000 WHERE user_id = ?", (mom,))
for lv in range(1, 5):
    assert call(mom_key, {'action': 'buy', 'key': 'hp', 'level': lv})[1]['power'] == {'hp': lv + 1}
code, s = call(mom_key, {'action': 'buy', 'key': 'hp', 'level': 5})
assert code == 400 and '끝까지' in s['message'] and call(mom_key)[1]['gold'] == 5000 - 200 - 300 - 400 - 500, s

# 7) 화면(seogo-sim.js)과 서버가 같은 식·같은 이름을 쓰는지
sim = open(os.path.join(ROOT, 'app', 'static', 'seogo-sim.js'), encoding='utf-8').read()
power = re.search(r'const POWER = \{(.*?)\n\};', sim, re.S).group(1)
assert re.findall(r'^    (\w+): \{', power, re.M) == list(games.SHOP), '키우는 힘의 이름이 달라요'
assert f'const RUN = {games.RUN_SECS};' in sim
assert 'G.kills * 2 + G.lv * 50 + G.down * 1500 + (win ? 3000 : 0)' in sim and games.score_of(10, 2, 3, 1, True) == 100 + 4 + 150 + 1500 + 3000

# 8) 화면 파일과 잠금: 로그인 전에는 로그인 창으로, 사람을 지우면 기록도 함께 지워짐
for path in ('/seogo.js', '/seogo-sim.js', '/seogo-art.js', '/seogo-pen.js', '/seogo-draw.js', '/seogo.css'):
    with urllib.request.urlopen(f'http://127.0.0.1:{port}{path}') as r:
        assert r.status == 200 and len(r.read()) > 500, path
# 그림이 모두 열리고 오래 보관하게 줌 (스도쿠의 책상과 목록 카드도 여기서)
for path in (*(f'/seogo/{n}.webp' for n in ('sheet', 'floor', 'hall', 'hall-w', 'cast', 'card', 'icon')), *(f'/sudoku/{n}.webp' for n in ('desk', 'desk-w', 'card')), '/bagknight/card.webp'):
    with urllib.request.urlopen(f'http://127.0.0.1:{port}{path}?v=1') as r:
        assert r.status == 200 and r.headers['Content-Type'] == 'image/webp' and 'max-age=2592000' in r.headers['Cache-Control'], path
with _db() as conn, conn:
    accounts._delete(conn, kid)
    assert not conn.execute("SELECT 1 FROM seogo_scores WHERE user_id = ?", (kid,)).fetchone()

srv.shutdown()
print('OK test_games_seogo')
