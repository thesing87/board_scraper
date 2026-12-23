"""게임 '까치네 과일청'의 저장 (kkachi.py, /api/games/kkachi): 담던 병을 다른 기기에서 이어 담기, 한 병의 점수는 한 번만,
점수는 서버가 다시 셈하고 있을 수 없는 값은 받지 않기, 이번 주 가족 선반(저마다 가장 잘 담은 병과 그 속의 과일), 게임 기능이 없는 사람 막기"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT
import re, json, tempfile, threading, socket, urllib.request, urllib.error
from datetime import timedelta
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, accounts, games, kkachi
from storage import _db

storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()


def call(token, body=None, query=''):
    """(상태, 답) body가 있으면 POST"""
    req = urllib.request.Request(f'http://127.0.0.1:{port}/api/games/kkachi{query}', data=json.dumps(body).encode() if body is not None else None,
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
JAR = [[8, 196, 448, -2.6], [5, 60, 474, .4]]
END = {'made': [0, 8, 6, 4, 3, 3, 1, 0, 0, 0, 0], 'punch': 0, 'bonus': 30, 'long': 3, 'big': 6, 'drops': 40, 'secs': 95, 'jar': JAR}
END_SCORE = 8 * 1 + 6 * 3 + 4 * 6 + 3 * 10 + 3 * 15 + 1 * 21 + 30

# 1) 로그인 전 401, 게임 기능이 없으면 403 (읽기와 쓰기 모두)
for token, want in ((None, 401), (guest_key, 403)):
    assert call(token)[0] == want and call(token, {'action': 'finish', 'run': 'run-aaaa1', 'result': END})[0] == want

# 2) 처음: 담던 병 없음, 선반 비어 있음
code, s = call(mom_key)
assert code == 200 and s['run'] is None and s['best'] == 0 and s['plays'] == 0 and s['week'] == {'rows': [], 'last': None}, s

# 3) 담던 병: 휴대폰에서 저장 → PC에서 그대로 읽음. 순번이 늦은 저장은 받지 않고 지금 상태를 돌려줌
RUN = {'v': 1, 'seed': 7, 't': 41.5, 'score': 1240, 'big': 6, 'now': 2, 'next': 0, 'f': [[7, 63.2, 457.9, -1.41, 0, 0, 0, 0], [1, 336.6, 310.9, -.13, 0, 0, 0, 0]]}
assert call(mom_key, {'action': 'save', 'run': 'run-aaaa1', 'seq': 3, 'data': RUN})[1]['stale'] is False
assert call(mom_key)[1]['run'] == {'id': 'run-aaaa1', 'seq': 3, 'data': RUN}
newer = {**RUN, 'score': 1500}
assert call(mom_key, {'action': 'save', 'run': 'run-aaaa1', 'seq': 5, 'data': newer})[1]['stale'] is False
old = call(mom_key, {'action': 'save', 'run': 'run-aaaa1', 'seq': 4, 'data': RUN})[1]
assert old['stale'] is True and old['state']['run']['data']['score'] == 1500, old
assert call(dad_key)[1]['run'] is None     # 다른 사람 것은 보이지 않음
# 카드에 쓰는 한 줄: 가장 큰 과일은 만든 것과 병에 있는 것 가운데 큰 쪽
b = call(mom_key, query='?brief=1')[1]
assert b['run'] == {'score': 1500, 'big': 7, 'fruit': '복숭아'} and b['rank'] is None and b['players'] == 0 and b['best'] == 0 and 'week' not in b, b
# 망가진 값은 400
for bad in ({'action': 'save', 'run': 'x', 'seq': 1, 'data': RUN}, {'action': 'save', 'run': 'run-aaaa2', 'seq': 0, 'data': RUN}, {'action': 'save', 'run': 'run-aaaa2', 'seq': 1, 'data': {'v': 1}},
            {'action': 'save', 'run': 'run-aaaa2', 'seq': 1, 'data': {**RUN, 'x': 'a' * 13000}}, {'action': 'finish', 'run': 'run-aaaa1'}, {'action': 'nope'}, {}):
    assert call(mom_key, bad)[0] == 400, bad
# 카드 한 줄은 모양이 이상한 병이 담겨 있어도 오류 없이
call(kid_key, {'action': 'save', 'run': 'run-odd01', 'seq': 1, 'data': {'v': 1, 'f': [None, [], ['x'], [99]], 'big': 'z', 'score': None}})
assert call(kid_key, query='?brief=1')[1]['run'] == {'score': 0, 'big': 10, 'fruit': '수박'}

# 4) 끝내기: 점수는 서버가 셈하고 담던 병이 비워짐. 같은 병을 다시 보내도 한 번만
code, f = call(mom_key, {'action': 'finish', 'run': 'run-aaaa1', 'result': END})
assert code == 200 and f['score'] == END_SCORE == f['best'] and f['run'] is None and f['record'] and not f['again'] and f['plays'] == 1, f
f = call(mom_key, {'action': 'finish', 'run': 'run-aaaa1', 'result': END})[1]
assert f['again'] and f['plays'] == 1 and not f['record'], f
late = call(mom_key, {'action': 'save', 'run': 'run-aaaa1', 'seq': 9, 'data': newer})[1]     # 이미 끝난 병을 다른 기기가 뒤늦게 저장
assert late['stale'] is True and late['state']['run'] is None, late
# 다른 병을 끝내도 지금 담던 병은 그대로
call(mom_key, {'action': 'save', 'run': 'run-aaaa3', 'seq': 1, 'data': RUN})
f = call(mom_key, {'action': 'finish', 'run': 'run-aaaa2', 'result': {**END, 'bonus': 0}})[1]
assert f['run']['id'] == 'run-aaaa3' and not f['record'] and f['score'] == END_SCORE - 30, f

# 5) 있을 수 없는 값은 있을 수 있는 만큼만
T = kkachi.tally
assert T(END) == {'score': END_SCORE, 'big': 6, 'merges': 25, 'chain': 3, 'drops': 40, 'secs': 95}
assert T({**END, 'made': [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 99], 'punch': 50, 'big': 10})['score'] == 0     # 작은 것 없이 수박부터
assert T({**END, 'drops': 4})['merges'] == 2 + 3 + 3 + 3 + 3 + 1, T({**END, 'drops': 4})
assert T({**END, 'bonus': 10**9})['score'] == END_SCORE - 30 + 25 * 2 * 5 // 2     # 셋까지 이은 병에서 받을 수 있는 덤까지만
assert T({})['score'] == 0 and T({'made': 'x', 'drops': -3, 'secs': float('nan'), 'long': None, 'big': True, 'bonus': 'a'}) == {'score': 0, 'big': 0, 'merges': 0, 'chain': 0, 'drops': 0, 'secs': 0}
assert T({'drops': 20000, 'made': [0] + [20000] * 10, 'punch': 9999, 'long': 20000, 'bonus': 0})['score'] < 10**7
f = call(kid_key, {'action': 'finish', 'run': 'run-kid01', 'result': {**END, 'made': [0, 9**9] + [0] * 9, 'bonus': 0, 'jar': [[99, 1, 1, 1], 'x', [3, -50, 9000, 99], [1, 2], [2, 10, 20, .5]]}})[1]
assert f['score'] == 20, f
assert f['week']['rows'][1] == {'name': '막내', 'score': 20, 'big': 4, 'jar': [[3, 0, 520, 7], [2, 10, 20, .5]], 'me': True}, f['week']

# 6) 가족 선반: 저마다 가장 잘 담은 병 하나씩, 그 병의 과일 그대로. 나는 me로
call(dad_key, {'action': 'finish', 'run': 'run-dad01', 'result': {**END, 'bonus': 60, 'jar': [[9, 200, 430, 0]]}})
call(dad_key, {'action': 'finish', 'run': 'run-dad02', 'result': {**END, 'bonus': 0, 'jar': []}})
rows = call(dad_key)[1]['week']['rows']
assert [(r['name'], r['me'], r['score']) for r in rows] == [('아빠', True, END_SCORE + 30), ('엄마', False, END_SCORE), ('막내', False, 20)], rows
assert rows[0]['jar'] == [[9, 200, 430, 0]] and rows[1]['jar'] == JAR, rows
b = call(mom_key, query='?brief=1')[1]
assert b['rank'] == 2 and b['players'] == 3 and b['best'] == END_SCORE and b['run']['score'] == 1240, b
# 지난주 기록은 이번 주 선반에서 빠지고 '지난주 1등'으로. 게임 기능을 끈 사람은 빠짐
monday = games.week_start()
with _db() as conn, conn:
    conn.execute("UPDATE kkachi_scores SET created_at = ? WHERE user_id = ?", ((monday - timedelta(hours=1)).strftime('%Y-%m-%d %H:%M:%S'), dad))
week = call(mom_key)[1]['week']
assert [r['name'] for r in week['rows']] == ['엄마', '막내'] and week['last'] == {'name': '아빠', 'score': END_SCORE + 30}, week
assert call(dad_key)[1]['best'] == END_SCORE + 30     # 내 최고 점수는 주가 바뀌어도 그대로
accounts.set_features(kid, ['yeye'])
assert [r['name'] for r in call(mom_key)[1]['week']['rows']] == ['엄마']

# 7) 화면(kkachi-sim.js)과 서버가 같은 과일·같은 식·같은 병을 쓰는지
sim = open(os.path.join(ROOT, 'app', 'static', 'kkachi-sim.js'), encoding='utf-8').read()
assert tuple(re.findall(r"\['(\S+?)', [\d.]+\]", re.search(r'const FRUIT = (.*)', sim).group(1))) == kkachi.FRUITS
assert len(re.search(r'const ODDS = \[(.*?)\]', sim).group(1).split(',')) == kkachi.PICKED
assert f'const PUNCH = {kkachi.PUNCH};' in sim and f'const extra = n => {kkachi.CHAIN} * (n - 1);' in sim and 'const worth = l => l * (l + 1) / 2;' in sim
assert f'const W = {kkachi.WIDE}, H = {kkachi.DEEP},' in sim

# 화면에 쓰는 파일이 모두 열림. 한 번도 못 합친 0점 병은 선반에 오르지 않음
for path in ('/kkachi.js', '/kkachi-sim.js', '/kkachi-atlas.js', '/kkachi-art.js', '/kkachi-draw.js', '/kkachi-sound.js', '/kkachi.css'):
    with urllib.request.urlopen(f'http://127.0.0.1:{port}{path}') as res:
        assert res.status == 200 and len(res.read()) > 1000, path
# 그림(과일·까치 한 장, 네 철의 낮밤을 세로·가로로, 목록 카드와 아이콘, 제목·단추·선반·종이)이 모두 열리고 오래 보관하게 줌. 폴더 밖은 열리지 않음
for name in ('sheet', 'card', 'icon', 'logo1', 'logo2', 'button', 'shelf', 'paper', 'paper-night', *(f'{s}{w}{n}' for s in ('spring', 'summer', 'autumn', 'winter') for w in ('', '-w') for n in ('', '-night'))):
    with urllib.request.urlopen(f'http://127.0.0.1:{port}/kkachi/{name}.webp?v=1') as res:
        assert res.status == 200 and res.headers['Content-Type'] == 'image/webp' and 'max-age=2592000' in res.headers['Cache-Control'], name
for path in ('/kkachi/nope.webp', '/kkachi/../kkachi.js', '/kkachi/%2e%2e/kkachi.js', '/kkachi/sheet.py'):
    try:
        status = urllib.request.urlopen(f'http://127.0.0.1:{port}{path}').status
    except urllib.error.HTTPError as e:
        status = e.code
    assert status == 404, (path, status)
call(dad_key, {'action': 'finish', 'run': 'run-dad03', 'result': {'drops': 3}})
assert [r['name'] for r in call(mom_key)[1]['week']['rows']] == ['엄마']

# 8) 사람을 지우면 기록도 함께 지워짐
with _db() as conn, conn:
    accounts._delete(conn, kid)
    assert not conn.execute("SELECT 1 FROM kkachi_scores WHERE user_id = ?", (kid,)).fetchone() and not conn.execute("SELECT 1 FROM kkachi_saves WHERE user_id = ?", (kid,)).fetchone()

srv.shutdown()
print('OK test_games_kkachi')
