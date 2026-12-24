"""게임 '구름섬 날씨지기'의 저장 (skyisle.py, /api/games/skyisle): 하던 판을 다른 기기에서 이어서 하기, 한 판의 별과 무지개 조각은 한 번만,
별·조각·점수는 서버가 다시 셈하고 있을 수 없는 판은 받지 않기, 앞 판을 이겨야 다음 판이 열리기, 조각으로 섬 가꾸기, 이번 주 가족 순위, 끝없는 하늘(주마다 막은 무리로 겨루기), 게임 기능이 없는 사람 막기,
그리고 화면(skyisle-rules.js)과 같은 숫자를 쓰는지, 화면이 쓰는 그림·소리·글자가 모두 있는지"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT
import re, json, tempfile, threading, socket, urllib.request, urllib.error
from datetime import timedelta
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, accounts, games, skyisle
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
    res = fetch(f'/api/games/skyisle{query}', token, body)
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
WAVES = [w for _, w in skyisle.STAGES]
won = lambda stage, hp=20, **k: {'stage': stage, 'waves': WAVES[stage], 'hp': hp, 'win': True, 'kills': 40, 'secs': 400, **k}
lost = lambda stage, waves, **k: {'stage': stage, 'waves': waves, 'hp': 0, 'win': False, 'kills': 12, 'secs': 120, **k}
RUN = {'v': 1, 'stage': 0, 'w': 3, 'hp': 18, 'gold': 77, 'cards': ['sun', 'rain', 'wind'], 'team': [['sun', 1, None, 4], ['wind', 0, None, 5]], 'open': [], 'calls': 0, 'called': None, 'hero': [200, 600], 'skill': 0, 'kills': 21, 'secs': 88, 'seed': 5}
save = lambda key, run, seq, data: call(key, {'action': 'save', 'run': run, 'seq': seq, 'data': data})
finish = lambda key, run, result: call(key, {'action': 'finish', 'run': run, 'result': result})

# 1) 로그인 전 401, 게임 기능이 없으면 403 (읽기와 쓰기 모두)
for token, want in ((None, 401), (guest_key, 403)):
    assert call(token)[0] == want and finish(token, 'run-aaaa1', won(0))[0] == want

# 2) 처음: 첫 판만 열려 있고 섬은 아직 가꾸지 않음
code, s = call(mom_key)
assert code == 200 and (s['shards'], s['isle'], s['stars'], s['open'], s['run'], s['plays']) == (0, dict.fromkeys(skyisle.ISLE, 0), [0] * 30, 1, None, 0) and s['week'] == {'rows': [], 'last': None}, s
WEEK = games.week_start().date().isoformat()
assert s['sky'] == {'week': WEEK, 'rows': [], 'last': None, 'best': 0}, s['sky']
b = call(mom_key, query='?brief=1')[1]
assert (b['run'], b['rank'], b['best'], b['plays'], b['where_to']) == (None, None, None, 0, '첫 바람 언덕') and 'week' not in b, b

# 3) 하던 판: 휴대폰에서 저장 → PC에서 그대로 읽음. 순번이 늦은 저장은 받지 않고 지금 상태를 돌려줌
assert save(mom_key, 'run-aaaa1', 3, RUN)[1]['stale'] is False and call(mom_key)[1]['run'] == {'id': 'run-aaaa1', 'seq': 3, 'data': RUN}
assert save(mom_key, 'run-aaaa1', 5, {**RUN, 'w': 4})[1]['stale'] is False
old = save(mom_key, 'run-aaaa1', 4, RUN)[1]
assert old['stale'] is True and old['state']['run']['data']['w'] == 4, old
assert call(dad_key)[1]['run'] is None
assert call(mom_key, query='?brief=1')[1]['run'] == {'place': '첫 바람 언덕', 'wave': 5, 'waves': 6}
for bad in ({'action': 'save', 'run': 'x', 'seq': 1, 'data': RUN}, {'action': 'save', 'run': 'run-aaaa2', 'seq': 0, 'data': RUN}, {'action': 'save', 'run': 'run-aaaa2', 'seq': 1, 'data': {'v': 1}},
            {'action': 'save', 'run': 'run-aaaa2', 'seq': 1, 'data': {**RUN, 'v': 2}}, {'action': 'save', 'run': 'run-aaaa2', 'seq': 1, 'data': {**RUN, 'team': None}}, {'action': 'save', 'run': 'run-aaaa2', 'seq': 1, 'data': {**RUN, 'stage': 1}},
            {'action': 'save', 'run': 'run-aaaa2', 'seq': 1, 'data': {**RUN, 'stage': True}}, {'action': 'save', 'run': 'run-aaaa2', 'seq': 1, 'data': {**RUN, 'x': 'a' * 7000}}, {'action': 'finish', 'run': 'run-aaaa1'}, {'action': 'nope'}, {}):
    assert call(mom_key, bad)[0] == 400, bad
save(kid_key, 'run-odd01', 1, {**RUN, 'w': 'z'})      # 모양이 이상해도 카드 한 줄은 오류 없이
assert call(kid_key, query='?brief=1')[1]['run'] == {'place': '첫 바람 언덕', 'wave': 1, 'waves': 6}

# 4) 이기면: 별과 조각을 받고 다음 판이 열리고 하던 판이 비워짐. 같은 판을 다시 보내도 한 번만
f = finish(mom_key, 'run-aaaa1', won(0, 19))[1]
assert (f['got'], f['fresh'], f['earned'], f['shards'], f['open'], f['opened'], f['run'], f['score']) == (3, 3, 25 + 60, 85, 2, 1, None, 60 + 100 + 95) and f['stars'][0] == 3, f
f = finish(mom_key, 'run-aaaa1', won(0, 19))[1]
assert f['again'] and f['earned'] == 0 and f['shards'] == 85 and f['plays'] == 1 and not f['record'], f
late = save(mom_key, 'run-aaaa1', 9, RUN)[1]      # 이미 끝난 판을 다른 기기가 뒤늦게 저장
assert late['stale'] is True and late['state']['run'] is None, late
save(mom_key, 'run-aaaa3', 1, {**RUN, 'stage': 1})
f = finish(mom_key, 'run-aaaa2', won(0, 20))[1]
assert f['run']['id'] == 'run-aaaa3' and f['earned'] == 25 and f['fresh'] == 0 and f['record'] and f['best'][0] == 260, f      # 다른 판을 끝내도 지금 하던 것은 그대로, 이미 딴 별은 다시 주지 않음
# 지면: 막아 낸 무리만큼의 조각. 별은 없음
f = finish(mom_key, 'run-aaaa4', lost(1, 4))[1]
assert (f['got'], f['earned'], f['open'], f['score']) == (0, 12, 2, round(40 * 1.15)) and f['stars'][1] == 0, f
# 별을 더 따면 더 딴 만큼만
assert finish(mom_key, 'run-aaaa5', won(1, 5))[1]['got'] == 1
f = finish(mom_key, 'run-aaaa6', won(1, 12))[1]
assert f['got'] == 2 and f['fresh'] == 1 and f['earned'] == 29 + 20 and f['stars'][:3] == [3, 2, 0], f

# 5) 있을 수 없는 판은 받지 않거나 있을 수 있는 만큼만
for bad in (won(3), won(-1), {**won(0), 'stage': 'x'}, {**won(0), 'stage': True}, won(0, secs=3), {}):
    assert finish(mom_key, 'run-bad01', bad)[0] == 400, bad
for i, odd in enumerate((won(0, waves=5), won(0, 0), won(0, win=1))):      # 무리가 남았거나 샘이 말랐으면 이긴 것이 아님
    assert finish(dad_key, f'run-odd1{i}', odd)[1]['got'] == 0, odd
f = finish(dad_key, 'run-dad01', won(0, 99, kills=10 ** 9))[1]
assert f['score'] == 60 + 200 and f['got'] == 3, f      # 샘은 가꾼 만큼까지만

# 6) 섬 가꾸기: 조각을 쓰고 한 단계. 본 단계가 다르면(두 번 눌림, 다른 기기) 쓰지 않음
grow = lambda key, k, lv: call(key, {'action': 'grow', 'key': k, 'level': lv})
have = call(mom_key)[1]['shards']
code, f = grow(mom_key, 'spring', 0)
assert code == 200 and f['isle']['spring'] == 1 and f['shards'] == have - skyisle.COST[0], f
f = grow(mom_key, 'spring', 0)[1]
assert f['isle']['spring'] == 1 and f['shards'] == have - skyisle.COST[0], f
with _db() as conn, conn:
    conn.execute("UPDATE skyisle_saves SET shards = 100 WHERE user_id = ?", (mom,))
assert grow(mom_key, 'spring', 1)[0] == 400 and grow(mom_key, 'moon', 0)[0] == 400 and grow(mom_key, ['spring'], 0)[0] == 400 and call(mom_key)[1]['shards'] == 100      # 모자람, 없는 곳
with _db() as conn, conn:
    conn.execute("UPDATE skyisle_saves SET shards = 9000 WHERE user_id = ?", (mom,))
for lv in range(1, 4):
    assert grow(mom_key, 'spring', lv)[0] == 200
assert grow(mom_key, 'spring', 4)[0] == 400 and call(mom_key)[1]['shards'] == 9000 - sum(skyisle.COST[1:])      # 다 가꿈
assert finish(mom_key, 'run-aaaa7', won(0, 29))[1]['got'] == 3 and finish(mom_key, 'run-aaaa8', won(2, 28))[1]['got'] == 2      # 가꾼 샘(32)에 견준 별

# 7) 이번 주 가족 순위: 판마다 가장 높은 점수를 더함. 게임 기능이 없는 사람 것은 빠짐. 지난주 기록은 '지난주 1위'로
finish(kid_key, 'run-kid01', lost(0, 2))
s = call(mom_key)[1]
rows = s['week']['rows']
assert [(r['name'], r['me'], r['place']) for r in rows] == [('엄마', True, '우박 고개'), ('아빠', False, '첫 바람 언덕'), ('막내', False, '첫 바람 언덕')], rows
assert rows[0]['score'] == sum(s['best']) and rows[0]['stars'] == 3 + 2 + 2 and rows[2]['score'] == 20, rows
b = call(mom_key, query='?brief=1')[1]
assert (b['rank'], b['players'], b['best'], b['most'], b['where_to']) == (1, 3, 7, 90, '풍차 마을'), b
accounts.set_features(kid, ['yeye'])
assert len(call(mom_key)[1]['week']['rows']) == 2
monday = games.week_start()
with _db() as conn, conn:
    conn.execute("UPDATE skyisle_scores SET created_at = ? WHERE user_id = ?", ((monday - timedelta(hours=1)).strftime('%Y-%m-%d %H:%M:%S'), dad))
week = call(mom_key)[1]['week']
assert [r['name'] for r in week['rows']] == ['엄마'] and week['last'] == {'name': '아빠', 'score': 260}, week
assert call(dad_key)[1]['open'] == 2      # 열린 판은 그대로

# 7-1) 끝없는 하늘: 여섯째 판을 이긴 뒤부터. 판 번호 대신 그 주의 월요일로 저장하고, 한 번에 가장 많이 막은 무리로 겨룸
SKY = {**RUN, 'stage': WEEK, 'w': 12, 'gifts': ['power', 'heal']}
heaven = lambda waves, week=WEEK, **k: {'stage': week, 'waves': waves, 'hp': 0, 'win': False, 'kills': waves * 9, 'secs': 900, **k}
assert save(mom_key, 'run-sky01', 1, SKY)[0] == 400 and finish(mom_key, 'run-sky01', heaven(9))[0] == 400      # 아직 잠김
for i in range(3, 6):
    finish(mom_key, f'run-up{i:03}', won(i, 32))
for i in range(6):
    finish(dad_key, f'run-du{i:03}', won(i))
assert call(mom_key)[1]['open'] == 7
later = (monday + timedelta(days=7)).date().isoformat()
for week in (later, '2026-12-22', '2026-12-14', '2026-13-01', '20261221', '', 'x' * 10):      # 앞으로 올 주, 월요일이 아닌 날, 하늘이 열리기 전
    assert save(mom_key, 'run-sky01', 1, {**SKY, 'stage': week})[0] == 400 and finish(mom_key, 'run-sky01', heaven(9, week))[0] == 400, week
assert finish(mom_key, 'run-sky01', heaven(9, secs=5))[0] == 400
assert save(mom_key, 'run-sky01', 1, SKY)[1]['stale'] is False and call(mom_key)[1]['run']['data'] == SKY
b = call(mom_key, query='?brief=1')[1]
assert b['run'] == {'place': '끝없는 하늘', 'wave': 13, 'waves': 20} and b['sky'] is None, b
before = call(mom_key)[1]
f = finish(mom_key, 'run-sky01', heaven(14))[1]
assert (f['earned'], f['shards'], f['record'], f['run'], f['sky']['best']) == (42, before['shards'] + 42, True, None, 14) and f['week'] == before['week'] and f['stars'] == before['stars'] and f['open'] == 7, f      # 판 점수와 별에는 섞이지 않음
f = finish(mom_key, 'run-sky01', heaven(14))[1]
assert f['again'] and f['earned'] == 0 and f['shards'] == before['shards'] + 42, f
assert save(mom_key, 'run-sky01', 9, SKY)[1]['stale'] is True
assert not finish(mom_key, 'run-sky02', heaven(8))[1]['record']
finish(dad_key, 'run-sky03', heaven(14, kills=200))      # 무리가 같으면 많이 쓰러뜨린 사람이 위
sky = call(mom_key)[1]['sky']
assert sky['rows'] == [{'name': '아빠', 'waves': 14, 'kills': 200, 'me': False}, {'name': '엄마', 'waves': 14, 'kills': 126, 'me': True}], sky
assert finish(mom_key, 'run-sky04', heaven(10 ** 6, secs=20000))[1]['sky']['best'] == 200      # 있을 수 있는 만큼만
with _db() as conn, conn:
    conn.execute("UPDATE skyisle_endless SET week = ? WHERE user_id = ?", ((monday - timedelta(days=7)).date().isoformat(), dad))
sky = call(mom_key)[1]['sky']
assert [r['name'] for r in sky['rows']] == ['엄마'] and sky['last'] == {'name': '아빠', 'waves': 14}, sky
assert call(mom_key, query='?brief=1')[1]['sky'] == 200

# 8) 화면(skyisle-rules.js)과 서버가 같은 숫자를 쓰는지
read = lambda *p: open(os.path.join(ROOT, 'app', 'static', *p), encoding='utf-8').read()
rules = read('skyisle-rules.js')
stages = re.findall(r"\{ map: '(\w+)', n: '(.*?)', team: (\w+), gold: \d+,(?: vines: \d,| rods: \d,| ice: true,| eye: true,)? hp: \d+, up: [\d.]+, waves: \[(.*?)\] \}", rules)
assert tuple((n, w.count("'") // 2) for _, n, _, w in stages) == skyisle.STAGES, stages
assert f"const COST = [{', '.join(map(str, skyisle.COST))}];" in rules and f'const SPRING = {skyisle.SPRING};' in rules and f'const STAR_PAY = {skyisle.STAR_PAY};' in rules
assert tuple(re.findall(r'^    (\w+): \{', re.search(r'const ISLE = \{(.*?)\n\};', rules, re.S).group(1), re.M)) == skyisle.ISLE
for line in ('springOf = isle => SPRING + isle.spring * 3;', 'starsOf = left => left >= .9 ? 3 : left >= .5 ? 2 : 1;', '? 25 + stage * 4 : waves * 3;', 'Math.round((waves * 10 + (win ? 100 + left * 100 : 0)) * (1 + stage * .15));'):
    assert line in rules, line
assert (m := re.search(r"const ENDLESS = \{ n: '(.*?)', open: (\d+), long: (\d+),", rules)) and (m[1], int(m[2]), int(m[3])) == skyisle.ENDLESS and "win && !isSky(stage) ?" in rules
assert [skyisle.score_of(2, 8, .5, True), skyisle.score_of(1, 3, 0, False)] == [299, 35]      # 반올림도 화면(Math.round)과 같게

# 9) 화면에 쓰는 파일과 그림·소리가 모두 열리고, 오래 보관하게 줌. 폴더 밖은 열리지 않음
html = read('skyisle.html')
for path in set(re.findall(r'(?:src|href)="(/[^"]*(?:skyisle|game-)[^"]*\.(?:js|css|webp)[^"]*)"', html)) | {'/skyisle/jua.woff2', '/skyisle/share.jpg'}:
    res = fetch(path)
    assert res.status == 200 and len(res.read()) > 1000, path
roads = read('skyisle-roads.js')
pics = json.loads(re.search(r'const PICS = (\{.*?\});', roads, re.S).group(1))
for k, v in pics.items():
    res = fetch(f'/skyisle/{k}.{v[1] if len(v) > 1 else "webp"}?v={v[0]}')
    assert res.status == 200 and 'max-age=2592000' in res.headers['Cache-Control'] and res.headers['Content-Type'].startswith('image/'), k
friends = re.findall(r"pic: '(\w+)'", rules)
foes = re.findall(r'^    (\w+): \{ n:', re.search(r'const FOE = \{(.*?)\n\};', rules, re.S).group(1), re.M)
heroes = re.findall(r"pic: '(\w+)', act: '(\w+)'", rules)
gifts = re.search(r'const GIFT = \{(.*?)\n\};', rules, re.S).group(1)
assert set(re.findall(r"pic: '([\w-]+)'", gifts)) <= set(pics) and {'end', 'king2'} <= set(pics)
friends = re.findall(r"pic: '(\w+)'", rules.replace(gifts, ''))
assert len(friends) == 40 + 3 and len(heroes) == 3 and len(foes) == 18 and {*sum(heroes, ()), 'rod', 'snowman', 'vine'} <= set(pics) and {*friends, *foes, *(f'm-{m}' for m, *_ in stages), *re.findall(r"pic: '(h-\w+)'", rules)} <= set(pics)
for f, body in ((f, read(f)) for f in ('skyisle.html', 'games.html', 'dashboard.js')):      # 화면 글에 바로 적힌 판 번호
    assert all(pics[k][0] == v for k, v in re.findall(r'/skyisle/([\w-]+)\.webp\?v=(\w+)', body)) and '/skyisle/' in body, f
for s_ in ('home', '1', '2', '3', '4', '5', 'boss', 'last', 'drum', 'thud', 'boar', 'sun', 'drop', 'zap', 'bolt', 'ice', 'wind', 'gust', 'poof', 'bite', 'vine', 'roar', 'cheer'):
    res = fetch(f'/skyisle/s-{s_}.mp3')
    assert res.status == 200 and res.headers['Content-Type'] == 'audio/mpeg' and len(res.read()) > 2000, s_
for path in ('/skyisle/nope.webp', '/skyisle/../skyisle.js', '/skyisle/%2e%2e/skyisle.js', '/skyisle/icon.py'):
    assert fetch(path).status in (301, 302, 401, 403, 404), path
# 길: 판마다 쓰는 지도가 있고, 덩굴은 자리 위에. 자리끼리, 자리와 길이 너무 붙지 않음 (손가락으로 고를 수 있게)
maps = {k: (json.loads(p), json.loads(v), json.loads(w)) for k, v, p, w in re.findall(r'^    (m\d+): \{ goal: \[.*?\], vines: (\[.*?\]),.*? pads: (\[\[.*?\]\]),\s*ways: (\[\[.*?\]\])', roads, re.M | re.S)}
extra = {m: {n: json.loads(v) for n, v in re.findall(r'(rods|ice|gates|eyes): (\[\[?.*?\]\]?), (?=pads|ice|gates|eyes)', line)} for m, line in re.findall(r'^    (m\d+): (.*)$', roads, re.M)}      # 번개 바위, 얼음길, 회오리, 폭풍의 눈
assert set(maps) == {m for m, *_ in stages} and set(re.search(r'const ORDER = \[(.*?)\]', rules).group(1).replace("'", '').split(', ')) == set(maps), maps.keys()
for m, (pads, vines, ways) in maps.items():
    need = max([int(n) for q, n in re.findall(r"map: '(m\d+)'.*? rods: (\d)", rules) if q == m] or [0])
    assert len(extra[m].get('rods', [])) >= need and all(i < len(pads) for i in extra[m].get('rods', [])) and bool(extra[m].get('ice')) == bool(re.search(rf"map: '{m}'[^\n]* ice: true", rules)), m
    assert bool(extra[m].get('eyes')) == bool(re.search(rf"map: '{m}'[^\n]* eye: true", rules)), m
    dist = lambda a, b: ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** .5
    road = [w[i:i + 2] for w in ways for i in range(0, len(w), 2)]
    assert len(pads) >= 12 and all(v < len(pads) for v in vines), m
    assert all(sum(dist(p, c) <= 90 for p in pads) >= 3 for c in extra[m].get('eyes', [])) and all(min(dist(r, g[i:i + 2]) for r in road) < 3 for g in extra[m].get('gates', []) for i in (0, 2)), m      # 폭풍의 눈마다 자리가 셋은 들어감, 회오리는 길 끝에
    assert min(dist(a, b) for i, a in enumerate(pads) for b in pads[:i]) >= 44 and min(dist(p, r) for p in pads for r in road) >= 38, m
# 게임에 나오는 글자가 글꼴에 모두 있음 (없으면 그 글자만 다른 글꼴로 보임). 글을 바꿨으면 mockups/games-graphics-tool/skyisle/font.py
said = set(re.findall('[가-힣]', ''.join(re.sub(r'/\*.*?\*/|(?<![:\'"])//.*', '', read(f), flags=re.S if f.endswith('css') else 0) for f in ('skyisle.html', 'skyisle.js', 'skyisle-rules.js', 'skyisle-draw.js'))))
have = set(open(os.path.join(ROOT, 'app', 'static', 'skyisle', 'jua.txt'), encoding='utf-8').read())
assert said <= have, f'글꼴에 없는 글자: {"".join(sorted(said - have))}'

# 10) 사람을 지우면 기록도 함께 지워짐
with _db() as conn, conn:
    accounts._delete(conn, kid)
    assert not conn.execute("SELECT 1 FROM skyisle_scores WHERE user_id = ?", (kid,)).fetchone() and not conn.execute("SELECT 1 FROM skyisle_saves WHERE user_id = ?", (kid,)).fetchone() and not conn.execute("SELECT 1 FROM skyisle_endless WHERE user_id = ?", (kid,)).fetchone()

srv.shutdown()
print('OK test_games_skyisle')
