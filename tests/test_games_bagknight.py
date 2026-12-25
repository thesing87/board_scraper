"""게임 '배낭 기사'의 저장 (bagknight.py, /api/games/bagknight): 하던 모험을 다른 기기에서 이어서 하기, 한 모험의 점수와 보석은 한 번만,
점수는 서버가 다시 셈하고 있을 수 없는 값은 받지 않기, 보석으로 마을 고치기, 새 주인공과 깊이 열기, 온 가족의 성, 이번 주 가족 순위, 게임 기능이 없는 사람 막기,
그리고 화면(bagknight-rules.js)과 같은 숫자를 쓰는지, 화면이 쓰는 그림이 모두 있는지"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT
import re, json, tempfile, threading, socket, urllib.request, urllib.error
from datetime import timedelta
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, accounts, games, bagknight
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
    res = fetch(f'/api/games/bagknight{query}', token, body)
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
END = {'depth': 1, 'rooms': 5, 'bosses': 1, 'kills': 40, 'secs': 200, 'win': False, 'gems': 60, 'who': 'boy'}
WIN = {'depth': 1, 'rooms': 12, 'bosses': 3, 'kills': 110, 'secs': 400, 'win': True, 'gems': 190, 'who': 'boy'}
RUN = {'v': 1, 'seed': 77, 'who': 'boy', 'depth': 1, 'n': 5, 'ph': 'fight', 'prize': 'arm', 'hp': 3, 'items': [['sword', 0, 0, 0, 0], ['potion', 1, 0, 0, 0]], 'loot': None, 'doors': None, 'gem': 31.5, 'kills': 33, 'secs': 150, 'rooms': 5, 'bosses': 1}
finish = lambda key, run, result: call(key, {'action': 'finish', 'run': run, 'result': result})[1]

# 1) 로그인 전 401, 게임 기능이 없으면 403 (읽기와 쓰기 모두)
for token, want in ((None, 401), (guest_key, 403)):
    assert call(token)[0] == want and call(token, {'action': 'finish', 'run': 'run-aaaa1', 'result': END})[0] == want

# 2) 처음: 마을은 무너져 있고 소년만, 깊이 1만
code, s = call(mom_key)
assert code == 200 and (s['gems'], s['home'], s['bosses'], s['depth'], s['run'], s['best'], s['plays']) == (0, {'smith': 0, 'herb': 0, 'pack': 0}, 0, 1, None, None, 0), s
assert s['castle'] == {'sum': 0, 'mine': 0} and s['week'] == {'rows': [], 'last': None}, s

# 3) 하던 모험: 휴대폰에서 저장 → PC에서 그대로 읽음. 순번이 늦은 저장은 받지 않고 지금 상태를 돌려줌
save = lambda key, run, seq, data: call(key, {'action': 'save', 'run': run, 'seq': seq, 'data': data})
assert save(mom_key, 'run-aaaa1', 3, RUN)[1]['stale'] is False and call(mom_key)[1]['run'] == {'id': 'run-aaaa1', 'seq': 3, 'data': RUN}
assert save(mom_key, 'run-aaaa1', 5, {**RUN, 'n': 6})[1]['stale'] is False
old = save(mom_key, 'run-aaaa1', 4, RUN)[1]
assert old['stale'] is True and old['state']['run']['data']['n'] == 6, old
assert call(dad_key)[1]['run'] is None
b = call(mom_key, query='?brief=1')[1]
assert b['run'] == {'place': '수정 동굴 3번째 방', 'room': 6, 'depth': 1} and b['rank'] is None and b['best'] is None and 'week' not in b, b
for bad in ({'action': 'save', 'run': 'x', 'seq': 1, 'data': RUN}, {'action': 'save', 'run': 'run-aaaa2', 'seq': 0, 'data': RUN}, {'action': 'save', 'run': 'run-aaaa2', 'seq': 1, 'data': {'v': 1}},
            {'action': 'save', 'run': 'run-aaaa2', 'seq': 1, 'data': {**RUN, 'items': []}}, {'action': 'save', 'run': 'run-aaaa2', 'seq': 1, 'data': {**RUN, 'who': 'dragon'}}, {'action': 'save', 'run': 'run-aaaa2', 'seq': 1, 'data': {**RUN, 'who': []}},
            {'action': 'save', 'run': 'run-aaaa2', 'seq': 1, 'data': {**RUN, 'x': 'a' * 13000}}, {'action': 'finish', 'run': 'run-aaaa1'}, {'action': 'nope'}, {}):
    assert call(mom_key, bad)[0] == 400, bad
save(kid_key, 'run-odd01', 1, {**RUN, 'n': 'z', 'depth': None})      # 모양이 이상해도 카드 한 줄은 오류 없이
assert call(kid_key, query='?brief=1')[1]['run'] == {'place': '잊힌 숲 유적 1번째 방', 'room': 0, 'depth': 1}

# 4) 끝내기: 점수는 서버가 셈하고 보석이 쌓이고 하던 모험이 비워짐. 같은 모험을 다시 보내도 한 번만
f = finish(mom_key, 'run-aaaa1', END)
assert f['score'] == 5 * 100 + 400 + 40 * 5 == f['best']['score'] and f['gems'] == f['earned'] == 60 and f['run'] is None and f['record'] and f['bosses'] == 1 and f['depth'] == 1, f
f = finish(mom_key, 'run-aaaa1', END)
assert f['again'] and f['gems'] == 60 and f['earned'] == 0 and f['plays'] == 1 and not f['record'], f
late = save(mom_key, 'run-aaaa1', 9, RUN)[1]      # 이미 끝난 모험을 다른 기기가 뒤늦게 저장
assert late['stale'] is True and late['state']['run'] is None, late
save(mom_key, 'run-aaaa3', 1, RUN)
assert finish(mom_key, 'run-aaaa2', {**END, 'gems': 0})['run']['id'] == 'run-aaaa3'      # 다른 모험을 끝내도 지금 하던 것은 그대로

# 5) 있을 수 없는 값은 있을 수 있는 만큼만
S = bagknight.settle
assert S({}, 0, 1) == {'depth': 1, 'rooms': 0, 'bosses': 0, 'kills': 0, 'secs': 0, 'win': False, 'score': 0, 'gems': 0, 'who': 'boy'}
r = S({**WIN, 'rooms': 3}, 0, 1)
assert r['win'] is False and r['bosses'] == 0, r      # 방을 다 깨지 않고 이겼을 수는 없음
r = S({'depth': 9, 'rooms': 99, 'bosses': 99, 'kills': 10**9, 'secs': -5, 'win': True, 'gems': 10**9, 'who': 'girl'}, 1, 2)
assert (r['depth'], r['rooms'], r['bosses'], r['kills'], r['gems'], r['who']) == (2, 12, 3, 13 * 80, int(13 * 160 * 1.25), 'boy'), r
assert S({'depth': 'x', 'rooms': float('nan'), 'bosses': None, 'kills': True, 'win': 1, 'gems': [], 'who': ['boy']}, 3, 10)['score'] == 0

# 6) 마을 고치기: 보석을 쓰고 한 단계. 본 단계가 다르면(두 번 눌림, 다른 기기) 쓰지 않음
fix = lambda key, k, lv: call(key, {'action': 'fix', 'key': k, 'level': lv})
code, f = fix(mom_key, 'smith', 0)
assert code == 200 and f['home']['smith'] == 1 and f['gems'] == 60 - bagknight.COST[0], f
f = fix(mom_key, 'smith', 0)[1]
assert f['home']['smith'] == 1 and f['gems'] == 60 - bagknight.COST[0], f
assert fix(mom_key, 'smith', 1)[0] == 400 and fix(mom_key, 'castle', 0)[0] == 400 and call(mom_key)[1]['gems'] == 40      # 모자람, 없는 집

# 7) 붉은 용을 이기면 세 주인공과 깊이 2가 열림. 깊이가 깊을수록 점수가 큼
f = finish(dad_key, 'run-dad01', WIN)
assert f['bosses'] == 3 and f['depth'] == 2 and f['wins'] == 1 and f['score'] == 1200 + 1200 + 550 + 1000 + 500, f
f = finish(dad_key, 'run-dad02', {**WIN, 'depth': 2, 'who': 'girl'})
assert f['depth'] == 3 and f['score'] == round(4450 * 1.5) and f['week']['rows'][0] == {'name': '아빠', 'score': f['score'], 'depth': 2, 'place': '붉은 용을 이김', 'win': True, 'who': 'girl', 'me': True}, f

# 8) 온 가족의 성: 마을을 고치느라 쓴 보석도 셈. 게임 기능이 없는 사람 것은 빠짐
finish(kid_key, 'run-kid01', {**END, 'rooms': 3, 'bosses': 0, 'gems': 25})
s = call(mom_key)[1]
assert s['castle'] == {'sum': 60 + 190 * 2 + 25, 'mine': 60}, s['castle']
assert [(r['name'], r['me'], r['place']) for r in s['week']['rows']] == [('아빠', False, '붉은 용을 이김'), ('엄마', True, '수정 동굴 2번째 방'), ('막내', False, '잊힌 숲 유적 대장')], s['week']
b = call(mom_key, query='?brief=1')[1]
assert b['rank'] == 2 and b['players'] == 3 and b['best'] == 1100 and b['run']['room'] == 5, b
accounts.set_features(kid, ['yeye'])
s = call(mom_key)[1]
assert len(s['week']['rows']) == 2 and s['castle']['sum'] == 60 + 190 * 2, s
# 지난주 기록은 이번 주 순위에서 빠지고 '지난주 1위'로. 열린 것과 최고 점수는 그대로
monday = games.week_start()
with _db() as conn, conn:
    conn.execute("UPDATE bagknight_scores SET created_at = ? WHERE user_id = ?", ((monday - timedelta(hours=1)).strftime('%Y-%m-%d %H:%M:%S'), dad))
week = call(mom_key)[1]['week']
assert [r['name'] for r in week['rows']] == ['엄마'] and week['last'] == {'name': '아빠', 'score': 6675}, week
assert call(dad_key)[1]['depth'] == 3 and call(dad_key)[1]['best']['score'] == 6675

# 9) 화면(bagknight-rules.js)과 서버가 같은 숫자를 쓰는지
read = lambda *p: open(os.path.join(ROOT, 'app', 'static', *p), encoding='utf-8').read()
rules = read('bagknight-rules.js')
nums = lambda name: tuple(int(x) for x in re.search(rf'const {name} = \[(.*?)\]', rules).group(1).split(','))
assert nums('COST') == bagknight.COST and nums('CASTLE') == bagknight.CASTLE
assert f'const ROOMS = {bagknight.ROOMS};' in rules and f'const DEPTHS = {bagknight.DEPTHS};' in rules
assert {k: int(n) for k, n in re.findall(r'^    (boy|helm|girl): \{.*need: (\d)', rules, re.M)} == bagknight.HEROES
assert tuple(re.findall(r"\{ mood: '\w+', n: '(.*?)'", rules)) == bagknight.PLACES
assert re.search(r'const HOME = \{(.*?)\n\};', rules, re.S).group(1).count('n: ') == len(bagknight.HOUSES)
assert 'rooms * 100 + bosses * 400 + kills * 5 + (win ? 1000 + Math.max(0, 900 - secs) : 0)) * (1 + (depth - 1) * .5)' in rules

# 10) 화면에 쓰는 파일과 그림이 모두 열리고, 그림은 오래 보관하게 줌. 폴더 밖은 열리지 않음
for path in ('/bagknight.js', '/bagknight-rules.js', '/bagknight-art.js', '/bagknight-reel.js', '/bagknight-draw.js', '/bagknight-cast.js', '/bagknight-bag.js', '/bagknight-play.js', '/bagknight-skill.js', '/bagknight-arms.js', '/bagknight-map.js', '/bagknight-scene.js', '/bagknight.css', '/bagknight/icon.webp', '/bagknight/jua.woff2'):
    res = fetch(path)
    assert res.status == 200 and len(res.read()) > 1000, path
art = json.loads(re.search(r'const ART = (\{.*\});', read('bagknight-art.js'), re.S).group(1))
files = [*art['sheet'].values(), *(f'i-{k}' for k in art['item']), *(m[0] for d in art['map'].values() for m in d.values()), *(f for t in art['town'].values() for f in t['pic']),
         *(f'{a}-{k}' for a in 'fb' for k in bagknight.HEROES), *(f'h-{h}{i}' for h in bagknight.HOUSES for i in range(3))]
for f in files:
    res = fetch(f'/bagknight/{f}.webp?v={art["v"]}')
    assert res.status == 200 and 'max-age=2592000' in res.headers['Cache-Control'] and res.headers['Content-Type'] == 'image/webp', f
# 움직이는 그림: 주인공 셋과 괴물 열이 모두 있고, 자리표의 한 장 한 장이 그림 안에 있음
cast = json.loads(re.search(r'const CAST = (\{.*\});', read('bagknight-reel.js')).group(1))
assert set(cast) == {*bagknight.HEROES, *re.findall(r'^    (\w+): \{', re.search(r'const FOE = \{(.*?)\n\};', rules, re.S).group(1), re.M)}
for k, a in cast.items():
    size = []
    for f in a['f']:
        res = fetch(f'/bagknight/{f}.webp')
        assert res.status == 200 and res.headers['Content-Type'] == 'image/webp', f
        head = res.read()[:30]
        assert head[12:16] == b'VP8X', f      # 너비와 높이는 머리말 24·27째 자리에 (하나 뺀 값, 세 바이트씩)
        size.append([int.from_bytes(head[i:i + 3], 'little') + 1 for i in (24, 27)])
    assert all(x + w <= size[n][0] and y + h <= size[n][1] for n, x, y, w, h, *_ in a['t']), k
    assert len(a['t']) == sum(n * len(dirs) for n, _, dirs, _ in a['a'].values()), k
used = re.search(r'const THING = \{(.*?)\n\};', rules, re.S).group(1)
assert set(re.findall(r'^    (\w+): \{ n:', used, re.M)) <= set(art['item'])
kept = dict(re.findall(r"^    (\w+): \{ n: '[^\n]*?(?:was: '(\w+)' )?\},$", re.search(r'const RELIC = \{(.*?)\n\};', rules, re.S).group(1), re.M))
assert len(kept) == 7 and {v or k for k, v in kept.items()} <= set(art['item']), kept
assert set(re.findall(r"\w+: \['(\w+)', '", re.search(r'const KIND = \{(.*?)\n\};', rules, re.S).group(1))) <= set(art['item'])
# 합치기 열여덟: 무기마다 둘, 재료와 새 무기가 모두 표에 있고 가방 칸이 있음
mix = re.findall(r"\['(\w+)', '(\w+)', '(\w+)'\]", re.search(r'const MIX = \[(.*?)\n\];', rules, re.S).group(1))
sizes = set(re.findall(r'(\w+): \[\d, \d\]', re.search(r'const GEAR = \{(.*?)\n\};', rules, re.S).group(1)))
assert len(mix) == 18 == len({m[2] for m in mix}) and all(sum(m[0] == a for m in mix) == 2 for a in {m[0] for m in mix}) and {k for m in mix for k in m} <= sizes == set(re.findall(r'^    (\w+): \{ n:', used, re.M)), mix
for path in ('/bagknight/nope.webp', '/bagknight/../bagknight.js', '/bagknight/%2e%2e/bagknight.js', '/bagknight/icon.py'):
    assert fetch(path).status in (301, 302, 401, 403, 404), path
# 게임에 나오는 글자가 글꼴에 모두 있음 (없으면 그 글자만 다른 글꼴로 보임). 글을 바꿨으면 mockups/games-graphics-tool/bagknight/font.py
said = set(re.findall('[가-힣]', ''.join(re.sub(r'/\*.*?\*/|(?<![:\'"])//.*', '', read(f), flags=re.S if f.endswith('css') else 0) for f in ('bagknight.html', 'bagknight.js', 'bagknight-rules.js', 'bagknight-bag.js', 'bagknight-play.js', 'bagknight-skill.js', 'bagknight-arms.js', 'bagknight-map.js', 'bagknight-scene.js'))))
have = set(open(os.path.join(ROOT, 'app', 'static', 'bagknight', 'jua.txt'), encoding='utf-8').read())
assert said <= have, f'글꼴에 없는 글자: {"".join(sorted(said - have))}'

# 11) 사람을 지우면 기록도 함께 지워짐
with _db() as conn, conn:
    accounts._delete(conn, kid)
    assert not conn.execute("SELECT 1 FROM bagknight_scores WHERE user_id = ?", (kid,)).fetchone() and not conn.execute("SELECT 1 FROM bagknight_saves WHERE user_id = ?", (kid,)).fetchone()

srv.shutdown()
print('OK test_games_bagknight')
