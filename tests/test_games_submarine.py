"""게임 '심해 잠수정'의 저장 (submarine.py, /api/games/submarine): 한 번 잠수의 값은 한 번만, 있을 수 없는 짐은 받지 않기, 전설의 보물로 다음 바다 열기,
키우기와 잠수정 사기, 도감과 쪽 상금, 이번 주 가족 순위, 게임 기능이 없는 사람 막기. 그리고 화면(submarine-rules.js)과 같은 숫자를 쓰는지, 화면이 쓰는 그림과 소리가 모두 있는지"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT
import re, json, tempfile, threading, socket, urllib.request, urllib.error
from datetime import timedelta
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, accounts, games, submarine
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
    res = fetch(f'/api/games/submarine{query}', token, body)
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
guest, guest_key = make_user('friend1', '친구', ['board'])
dived = lambda *items, sea=0, safe=True, **k: {'sea': sea, 'sub': 'yellow', 'items': [[i, 50] if isinstance(i, str) else i for i in items], 'safe': safe, 'met': False, 'depth': 30, 'secs': 70, **k}
finish = lambda key, run, result: call(key, {'action': 'finish', 'run': run, 'result': result})[1]


def rich(uid, coins, **levels):
    """돈과 단계를 손으로 맞춤"""
    with _db() as conn, conn:
        submarine._row(conn, uid)
        conn.execute("UPDATE submarine_saves SET coins = ?, levels = ? WHERE user_id = ?", (coins, json.dumps(levels), uid))


# 1) 로그인 전 401, 게임 기능이 없으면 403 (읽기와 쓰기 모두)
for token, want in ((None, 401), (guest_key, 403)):
    assert call(token)[0] == want and call(token, {'action': 'finish', 'run': 'run-aaaa1', 'result': dived('clown')})[0] == want

# 2) 처음: 산호 바다와 노랑이호만
s = call(mom_key)[1]
assert (s['coins'], s['seas'], s['subs'], s['sub'], s['found'], s['dives'], s['best']) == (0, 1, ['yellow'], 'yellow', {}, 0, None) and s['levels'] == {'air': 0, 'hull': 0, 'engine': 0, 'bag': 0} and s['week'] == {'rows': [], 'last': None}

# 3) 한 번 잠수의 값과 도감. 같은 잠수를 다시 보내면 더하지 않음
r = finish(mom_key, 'run-mom-1', dived('clown', ['clown', 90], 'vase', met=True))
assert (r['earned'], r['coins'], r['again'], r['record'], r['page'], r['opened']) == (51, 51, False, True, 0, None) and r['fresh'] == ['clown', 'vase', 'turtle'] and r['found'] == {'clown': [2, 90], 'vase': [1, 50], 'turtle': [1, 0]}
r = finish(mom_key, 'run-mom-1', dived('chest', 'chest'))
assert (r['earned'], r['coins'], r['again'], r['dives']) == (0, 51, True, 1)

# 4) 있을 수 없는 것: 다른 바다의 것, 짐칸보다 많은 짐, 한 번에 하나뿐인 보물 여럿, 이상한 값
r = finish(mom_key, 'run-mom-2', dived('crown', 'star', *['mask'] * 5, *['tang'] * 9, 'nothing', 5, ['clown'], None, sea=3, depth=10 ** 9, secs=-5))
assert r['earned'] == 300 + 12 * 5 and r['seas'] == 2 and r['opened'] == 1 and r['deepest'] == 80, r      # 짐칸 여섯: 가면 하나와 블루탱 다섯, 바다는 열려 있던 산호 바다로
for bad in ({'action': 'finish', 'run': 'x', 'result': dived('clown')}, {'action': 'finish', 'run': 'run-mom-9', 'result': 'nothing'}, {'action': 'finish', 'run': None, 'result': {}}, {'action': 'cheat'}, {}, {'action': 'upgrade', 'key': ['air'], 'level': 0}, {'action': 'choose', 'key': None}):
    assert call(mom_key, bad)[0] == 400, bad
assert finish(mom_key, 'run-mom-3', {'items': 'clown', 'sea': 'reef', 'sub': 7, 'safe': 'yes'})['earned'] == 0

# 5) 다음 바다: 전설의 보물을 배까지 가져와야 열리고, 선체가 약하면 그 바다의 것은 받지 않음
r = finish(dad_key, 'run-dad-1', dived('mask', safe=False))
assert r['seas'] == 1 and r['earned'] == 300 and r['legends'] == [False] * 4      # 구조되면 값만
assert finish(dad_key, 'run-dad-2', dived('mask'))['seas'] == 2
assert finish(dad_key, 'run-dad-3', dived('crown', 'octo', sea=1))['earned'] == 0
rich(dad, 0, hull=3)
r = finish(dad_key, 'run-dad-4', dived('crown', 'octo', 'mask', sea=1, depth=231))
assert r['earned'] == 945 and r['seas'] == 3 and r['opened'] == 2 and r['deepest'] == 231 and r['best'] == {'pay': 945, 'sea': '가라앉은 도시'}

# 6) 키우기: 돈이 있어야, 두 번 눌러도 한 번만, 깊은 선체는 다음 바다가 열려야
assert call(mom_key, {'action': 'upgrade', 'key': 'air', 'level': 0})[1]['coins'] == 51 + 360 - 90
s = call(mom_key, {'action': 'upgrade', 'key': 'air', 'level': 0})[1]
assert s['levels']['air'] == 1 and s['coins'] == 321      # 이미 산 단계를 다시 누른 것
assert call(mom_key, {'action': 'upgrade', 'key': 'air', 'level': 1})[1]['coins'] == 41 and call(mom_key, {'action': 'upgrade', 'key': 'air', 'level': 2})[0] == 400
rich(mom, 10 ** 6, hull=4)
status, s = call(mom_key, {'action': 'upgrade', 'key': 'hull', 'level': 4})
assert status == 400 and '다음 바다' in s['message']
rich(mom, 10 ** 6, bag=6)
assert call(mom_key, {'action': 'upgrade', 'key': 'bag', 'level': 6})[0] == 400

# 7) 잠수정: 열린 바다에 맞춰 사고, 산 것은 언제든 갈아탐. 짐칸 보탬도 셈에 들어감
assert call(mom_key, {'action': 'choose', 'key': 'whale'})[0] == 400 and call(mom_key, {'action': 'choose', 'key': 'brass'})[0] == 400
s = call(mom_key, {'action': 'choose', 'key': 'manta'})[1]
assert s['coins'] == 10 ** 6 - 5000 and s['sub'] == 'manta' and s['subs'] == ['yellow', 'manta']
assert call(mom_key, {'action': 'choose', 'key': 'yellow'})[1]['sub'] == 'yellow' and call(mom_key, {'action': 'choose', 'key': 'manta'})[1]['coins'] == 10 ** 6 - 5000
rich(mom, 0)
assert finish(mom_key, 'run-mom-4', dived(*['clown'] * 9, sub='manta'))['earned'] == 8 * 5      # 가오리호는 한 칸 적음
assert finish(mom_key, 'run-mom-5', dived(*['clown'] * 9, sub='whale'))['earned'] == 8 * 6      # 없는 잠수정은 노랑이호로 셈

# 8) 도감 한 쪽을 다 채우면 상금은 한 번만
s = call(mom_key)[1]
missing = [k for k in submarine.PAY[0] if k not in s['found']]
r = finish(mom_key, 'run-mom-6', dived(*missing))
assert missing == ['puffer', 'chest'] and r['page'] == 300 and r['coins'] == s['coins'] + 22 + 90 + 300
assert finish(mom_key, 'run-mom-7', dived(*missing))['page'] == 0

# 9) 이번 주 가족 순위: 한 번 잠수로 번 값, 지난주 1등
w = call(mom_key)[1]['week']
assert [(x['name'], x['pay'], x['me']) for x in w['rows']] == [('아빠', 945, False), ('엄마', 360, True)] and w['last'] is None and w['rows'][0]['sea'] == '가라앉은 도시'
before = (games.week_start() - timedelta(days=2)).strftime('%Y-%m-%d %H:%M:%S')
with _db() as conn, conn:
    conn.execute("UPDATE submarine_dives SET created_at = ? WHERE user_id = ?", (before, dad))
w = call(mom_key)[1]['week']
assert [x['name'] for x in w['rows']] == ['엄마'] and w['last'] == {'name': '아빠', 'pay': 945}
b = call(mom_key, query='?brief=1')[1]
assert (b['run'], b['rank'], b['players'], b['best'], b['where_to'], b['legends']) == (None, 1, 1, 360, '가라앉은 도시', 1)

# 10) 화면과 같은 숫자
js = open(os.path.join(ROOT, 'app/static/submarine-rules.js'), encoding='utf-8').read()
rows = lambda name: re.search(rf'export const {name} = [\[{{]\n(.*?)\n[\]}}];', js, re.S).group(1)
seas = re.findall(r"name: '([^']+)', base: (\d+), hull: (\d+), legend: '(\w+)', big: '(\w+)', page: (\d+)", rows('SEAS'))
assert seas == [(submarine.SEAS[i], str(submarine.BASE[i]), str(submarine.ENTER[i]), submarine.LEGENDS[i], submarine.BIGS[i], str(submarine.PAGES[i])) for i in range(4)], seas
kinds = re.findall(r"(\w+): \{ sea: (\d), name: '[^']+', pay: (\d+)", rows('KINDS'))
assert [{k: int(p) for k, sea, p in kinds if int(sea) == i} for i in range(4)] == list(submarine.PAY)
ups = {k: (json.loads(v), json.loads(c), rest) for k, v, c, rest in re.findall(r"(\w+): \{ name: '[^']+', v: (\[[^\]]+\]), cost: (\[[^\]]+\])(.*)", rows('UP'))}
assert {k: tuple(v[1]) for k, v in ups.items()} == submarine.COST and tuple(ups['air'][0]) == submarine.AIR and tuple(ups['bag'][0]) == submarine.BAG and all(len(v[0]) == len(v[1]) + 1 for v in ups.values())
assert tuple(json.loads(re.search(r'sea: (\[[^\]]+\])', ups['hull'][2]).group(1))) == submarine.HULL_SEA
for i, need in enumerate(submarine.ENTER):
    assert ups['hull'][0][need] > submarine.BASE[i] + 15 and submarine.HULL_SEA[need] <= i      # 들어갈 수 있게 된 바다에서는 바로 쓸 만큼 내려갈 수 있음
subs = {k: (int(c), int(s), int(b), int(a)) for k, c, s, a, b in re.findall(r"(\w+): \{ name: '[^']+', art: '\w+', cost: (\d+), sea: (\d)(?:, all: true)?, air: (-?\d+), engine: [\d.]+, bag: (-?\d+)", rows('SUBS'))}
assert subs == submarine.SUBS, subs
assert {k: int(v) for k, v in re.findall(r'(\w+): (\d+)', re.search(r'export const RARE = \{(.*?)\};', js).group(1))} == submarine.RARE

# 11) 화면이 쓰는 모양·그림·소리가 모두 있고 열림. 요철이 있는 것은 -n도
view, sound = (open(os.path.join(ROOT, f'app/static/submarine-{n}.js'), encoding='utf-8').read() for n in ('view', 'sound'))
place = open(os.path.join(ROOT, 'app/static/submarine-sea.js'), encoding='utf-8').read()
arts = dict(re.findall(r"(\w+): \{ name: '[^']+', art: '(\w+)'", js)).values()
used = {k for k, *_ in kinds if not re.match(r'chest\d', k)} | set(re.findall(r"^    (\w+): \{ name: '[^']+', len", js, re.M)) | set(arts) | {'boat', 'bell'} | set(re.findall(r"(?:put|big)\('(\w+)'", place)) - {'kelp'} | {'coral1', 'coral2'}
bumpy = set(re.findall(r"'(\w+)'", re.search(r'BUMPY = new Set\(\[(.*?)\]\)', view).group(1)))
icons = {'i-' + k for k in [k for k, *_ in kinds if not re.match(r'chest\d', k)] + list(submarine.BIGS) + list(arts)}
songs = {f's-{n}.mp3' for n in ('port', '1', '2', '3', '4', 'bed', 'hum', 'vent', *re.findall(r"once\('(\w+)'", sound))}
files = {f'{k}.{e}' for k in used for e in ('json', 'webp')} | {f'{k}-n.webp' for k in used & bumpy} | {f'{k}.webp' for k in icons} | {f'{k}{n}.webp' for k in ('sand', 'cliff') for n in ('', '2', '3', '4')} | songs | {'kelp.webp', 'jelly.webp', 'title.woff2', 'card.webp', 'icon.webp', 'share.jpg'}
have = set(os.listdir(os.path.join(ROOT, 'app/static/submarine')))
assert files <= have, ('없음', sorted(files - have))
assert have <= files, ('안 쓰는 것', sorted(have - files))
for name in sorted(files):
    res = fetch('/submarine/' + name); body = res.read()
    assert res.status == 200 and res.headers['Content-Type'] == {'webp': 'image/webp', 'jpg': 'image/jpeg', 'json': 'application/json', 'mp3': 'audio/mpeg', 'woff2': 'font/woff2'}[name.split('.')[-1]] and len(body) > 100, (name, res.status, res.headers['Content-Type'])
    if name.endswith('.json'):
        assert set(json.loads(body)) == {'size', 'p', 'n', 'u', 'i'}, name
for path in ('/submarine/nothing.webp', '/submarine/../web_server.py', '/submarine/title.js'):
    assert fetch(path).status in (404, 403, 400), path

print('OK test_games_submarine')
