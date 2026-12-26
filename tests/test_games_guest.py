"""게임을 외부인에게 공유하는 손님 주소 (guests.py, /play/게임/비밀글자, /api/games/links, /api/admin/games): 로그인 없이 그 게임만, 가족의 기록과 섞이지 않기,
손님끼리도 섞이지 않기, 전체 주소(/play/all/비밀글자)로 목록과 켜 둔 게임 모두, 끄거나 바꾸면 예전 주소와 쿠키가 바로 막히기, 하던 기록은 새 주소에서도 이어지기, 손님 화면의 회원가입과 로그인하면 기록 옮기기(guests.move), 너무 많이 보내면 막기, 손님 화면에 가족 이야기와 링크가 없는지"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT, owner_login
import json, re, sqlite3, tempfile, threading, socket, urllib.request, urllib.error
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, accounts, guests
from storage import _db

storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


opener = urllib.request.build_opener(NoRedirect)


def ask(path, cookie='', body=None):
    """(상태, 글, 머리말)"""
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None, headers={'Content-Type': 'application/json', **({'Cookie': cookie} if cookie else {})})
    try:
        res = opener.open(req)
    except urllib.error.HTTPError as e:
        res = e
    return res.status, res.read().decode('utf-8', 'replace'), res.headers


def call(game, cookie='', body=None, query=''):
    code, text, _ = ask(f'/api/games/{game}{query}', cookie, body)
    return code, json.loads(text)


def make_user(login_id, name, features):
    accounts.signup(login_id, name, 'pw123456')
    with _db() as conn:
        uid = conn.execute("SELECT id FROM ledger_users WHERE login_id = ?", (login_id,)).fetchone()[0]
    accounts.approve(uid)
    accounts.set_features(uid, features)
    return f"board_session={accounts.login(login_id, 'pw123456')[0]}"


def visit(game, cookie=''):
    """지금 손님 주소로 들어가 받은 쿠키"""
    code, _, head = ask(f"/play/{game}/{guests.links()[game]['key']}", cookie)
    assert code == 200, (game, code)
    return head['Set-Cookie'].split(';')[0]


mom, friend = make_user('mom1', '엄마', ['yeye', 'games']), make_user('friend1', '친구', ['board'])
SAVED = [g for g in guests.GAMES if g not in ('sudoku', 'blackbell')]      # 끝낸 판을 올리는 게임. 검은 종은 기사를 통째로 두므로 4-1에서 따로
RUN = {'seogo': {'v': 1, 't': 341.5, 'lv': 14, 'w': [['quill', 5, 1]], 'tl': {}, 'power': {}},
       'kkachi': {'v': 1, 'seed': 7, 't': 41.5, 'score': 1240, 'big': 6, 'now': 2, 'next': 0, 'f': [[7, 63.2, 457.9, -1.41, 0, 0, 0, 0]]},
       'bagknight': {'v': 1, 'seed': 77, 'who': 'boy', 'depth': 1, 'n': 5, 'ph': 'fight', 'prize': 'arm', 'hp': 3, 'items': [['sword', 0, 0, 0, 0]], 'loot': None, 'doors': None, 'gem': 31.5, 'kills': 33, 'secs': 150, 'rooms': 5, 'bosses': 1},
       'skyisle': {'v': 1, 'stage': 0, 'w': 3, 'hp': 18, 'gold': 77, 'cards': ['sun', 'rain', 'wind'], 'team': [['sun', 1, None, 4]], 'open': [], 'calls': 0, 'called': None, 'hero': None, 'skill': 0, 'kills': 21, 'secs': 88, 'seed': 5}}
END = {'seogo': {'secs': 300, 'kills': 200, 'level': 10, 'bosses': 1, 'win': False, 'gold': 20, 'ranked': True},
       'kkachi': {'made': [0, 8, 6, 4, 3, 3, 1, 0, 0, 0, 0], 'punch': 0, 'bonus': 30, 'long': 3, 'big': 6, 'drops': 40, 'secs': 95, 'jar': [[8, 196, 448, -2.6]]},
       'bagknight': {'depth': 1, 'rooms': 5, 'bosses': 1, 'kills': 40, 'secs': 200, 'win': False, 'gems': 60, 'who': 'boy'},
       'submarine': {'sea': 0, 'sub': 'yellow', 'items': [['clown', 50], ['vase', 50]], 'safe': True, 'met': False, 'depth': 30, 'secs': 70},
       'minicar': {'track': 0, 'ms': 50000, 'lap': 16000, 'car': 'red', 'tape': [v for i in range(500) for v in (i, -i, 0, 100)]},
       'skyisle': {'stage': 0, 'waves': 6, 'hp': 18, 'win': True, 'kills': 40, 'secs': 200},
       'hole': {'stage': 0, 'score': 9000, 'stars': 2, 'eaten': 90, 'secs': 120}}
end = lambda game, cookie, run='run-aaaa1': call(game, cookie, {'action': 'finish', 'run': run, 'result': END[game]})


def rows(week):
    """이번 주 순위의 모든 줄 (게임마다 모양이 다름)"""
    found = []
    def walk(v):
        if isinstance(v, dict):
            found.append(v) if 'name' in v and 'me' in v else [walk(x) for x in v.values()]
        elif isinstance(v, list):
            [walk(x) for x in v]
    walk(week)
    return found


# 1) 주소: 게임을 볼 수 있는 가족만 받음. 부를 때마다 같은 주소
assert ask('/api/games/links')[0] == 401 and ask('/api/games/links', friend)[0] == 403
links = json.loads(ask('/api/games/links', mom)[1])['links']
assert set(links) == {'all', *guests.GAMES} and all(re.fullmatch(rf'{BASE}/play/{g}/[A-Za-z0-9]{{12}}', u) for g, u in links.items()), links
assert json.loads(ask('/api/games/links', mom)[1])['links'] == links and len({u.rsplit('/', 1)[1] for u in links.values()}) == 10
whole = links.pop('all')

# 2) 손님 화면: 메뉴·링크·가족 이야기가 없고, 대화방에 보일 그림과 말이 있음. 그림은 로그인 없이도 받음
for g, u in links.items():
    path = u[len(BASE):]
    code, html, head = ask(path)
    assert code == 200 and 'class="guest"' in html and '손님으로 하는 중' in html and 'data-no-share' in html, g
    body = re.sub(r'<!--.*?-->', '', html.split('<body>')[1], flags=re.S)
    assert not re.search(r'<a\b|site-nav|가족|순위</', body), (g, re.search(r'<a\b.{60}|site-nav|.{30}가족|순위</', body))
    assert 'rel="manifest"' not in html and f'<meta property="og:title" content="{guests.GAMES[g][0]}">' in html and f'content="{u}"' in html and 'content="noindex"' in html, g
    pic = re.search(r'og:image" content="([^"]+)"', html).group(1)
    req = urllib.request.urlopen(pic)
    assert req.headers['Content-Type'] == 'image/jpeg' and 20000 < len(req.read()) < 300000, pic
    assert re.fullmatch(rf'guest_{g}={path.rsplit("/", 1)[1]}\.[\w-]{{32}}; Path=/; Max-Age=\d+; HttpOnly; SameSite=Lax', head['Set-Cookie']), head['Set-Cookie']
    assert "script-src 'self'" in head['Content-Security-Policy'] and 'no-store' in head['Cache-Control'], g
    for file in re.findall(r'(?:src|href)="(/[^"]+)"', html):
        assert ask(file)[0] == 200, (g, file)       # 화면이 쓰는 파일이 모두 로그인 없이 열림
    assert ask(path, mom)[2]['Location'] == f'/games/{g}/' and ask(path, friend)[0] == 200      # 가족은 자기 기록으로 하는 원래 화면으로
    # 회원가입은 로그인하지 않은 손님에게만. 게임의 스크립트보다 먼저 읽음
    scripts = re.findall(r'<script[^>]* src="([^"]+)"', html)
    assert scripts.index('/game-join.js') == scripts.index('/game-share.js') + 1 < len(scripts) - 1 and '/game-join.css' in html and 'game-join' not in ask(path, friend)[1], (g, scripts)
    assert ask(f'/play/{g}/{"a" * 12}')[0] == 404 and '닫혔어요' in ask(f'/play/{g}/x')[1]
assert ask('/play/seogo/')[0] == 404 and ask('/play/nothing/abc')[0] == 404 and ask(links['seogo'][len(BASE):].replace('seogo', 'kkachi'))[0] == 404      # 다른 게임의 글자로는 안 됨

# 3) 손님 쿠키로 닿는 곳은 그 게임의 저장뿐
me = {g: visit(g) for g in guests.GAMES}
everything = '; '.join(me.values())
for path in ('/api/games/links', '/api/ledger/session', '/api/prefs'):
    assert ask(path, everything)[0] in (401, 403, 404), (path, ask(path, everything)[0])
assert ask('/games/', everything)[0] == 302 and ask('/games/seogo/', everything)[0] == 302
assert ask('/api/admin/games', everything, {'action': 'list', 'password': ''})[0] == 401

# 4) 일곱 게임: 읽기만 해서는 손님이 생기지 않음. 끝낸 판이 남고, 순위에는 자기 것만. 가족 쪽에는 아무것도 없음
for g in SAVED:
    assert call(g)[0] == 401 and call(g, me['sudoku'])[0] == 401 and call(g, body={'action': 'finish', 'run': 'run-aaaa1', 'result': END[g]})[0] == 401
    assert end(g, mom, 'run-mom-1')[0] == 200
    code, s = call(g, me[g])
    assert code == 200 and rows(s['week']) == [], (g, s['week'])
    assert call(g, me[g], query='?brief=1')[0] == 200
assert all(v == {'guests': 0, 'last': None} for v in guests.counts().values())
for g in SAVED:
    if g in RUN:
        assert call(g, me[g], {'action': 'save', 'run': 'run-aaaa1', 'seq': 2, 'data': RUN[g]})[1]['stale'] is False
        assert call(g, me[g])[1]['run'] == {'id': 'run-aaaa1', 'seq': 2, 'data': RUN[g]} and call(g, mom)[1]['run'] is None
    code, r = end(g, me[g])
    assert code == 200, (g, r)
    assert end(g, me[g])[1].get('again', True)
    s = call(g, me[g])[1]
    assert {(x['name'], x['me']) for x in rows(s['week'])} == {('나', True)}, (g, s['week'])
    assert {x['name'] for x in rows(call(g, mom)[1]['week'])} == {'엄마'}, g
    assert call(g, me[g], {'action': 'cheat'})[0] == 400 and call(g, me[g], {'action': ['finish']})[0] == 400 and call(g, me[g], {'action': '__init__'})[0] == 400
    # 다른 손님은 처음부터, 서로 보이지 않음
    other = visit(g)
    assert other != me[g] and rows(call(g, other)[1]['week']) == [] and end(g, other)[0] == 200 and len({x['name'] for x in rows(call(g, me[g])[1]['week'])}) == 1
assert [x['name'] for x in call('minicar', mom, query='?ghosts=0')[1]['ghosts']] == ['엄마'] and [x['name'] for x in call('minicar', me['minicar'], query='?ghosts=0')[1]['ghosts']] == ['나']
assert call('submarine', me['submarine'], {'action': 'upgrade', 'key': 'air', 'level': 0})[0] in (200, 400) and call('submarine', me['submarine'], {'action': 'choose', 'key': 'yellow'})[0] == 200
with _db() as conn:
    assert conn.execute("SELECT COUNT(*) FROM ledger_users WHERE name = '나'").fetchone()[0] == 0
    for t in [r['name'] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'") if r['name'].split('_')[0] in SAVED]:
        assert conn.execute(f"SELECT COUNT(*) FROM {t} WHERE user_id >= ?", (guests.FIRST_ID,)).fetchone()[0] == 0, t
raw = sqlite3.connect(guests.GUEST_DB_FILE)
assert raw.execute("SELECT COUNT(*) FROM ledger_users").fetchone()[0] == len(SAVED) * 2 and not any(me[g].split('.')[1] in str(r) for r in raw.execute("SELECT * FROM ledger_users") for g in SAVED)      # 열쇠는 그대로 두지 않음
raw.close()
assert not getattr(storage._borrowed, 'opener', None)

# 4-1) 검은 종: 기사와 하던 층을 손님 쪽에. 가족과도 다른 손님과도 섞이지 않음
KNIGHT = {'v': 1, 'at': 'town', 'run': None, 'h': {'lv': 3, 'xp': 5, 'gold': 70, 'rank': [2, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0], 'gear': {'weapon': [0, 5, 0, 1, 100, 0, 0, 0]}, 'bag': [], 'stash': [], 'shop': [], 'far': 1, 'flask': 0, 'tips': {}, 'kills': 9, 'wins': 0}}
put = lambda cookie, seq=1, was=0: call('blackbell', cookie, {'action': 'save', 'dev': 'guest-phone', 'seq': seq, 'was': was, 'data': KNIGHT})
assert call('blackbell')[0] == 401 and call('blackbell', me['sudoku'])[0] == 401 and put('')[0] == 401
assert call('blackbell', me['blackbell'])[1]['data'] is None and guests.counts()['blackbell'] == {'guests': 0, 'last': None}
assert put(me['blackbell'])[1]['stale'] is False and call('blackbell', me['blackbell'])[1]['data'] == KNIGHT and call('blackbell', mom)[1]['data'] is None
assert call('blackbell', me['blackbell'], query='?brief=1')[1]['best'] == 3 and call('blackbell', visit('blackbell'))[1]['data'] is None and guests.counts()['blackbell']['guests'] == 1
assert put(mom)[1]['stale'] is False and put(me['blackbell'], 2, 1)[1]['stale'] is False
with _db() as conn:
    assert conn.execute("SELECT COUNT(*) FROM blackbell_saves WHERE user_id >= ?", (guests.FIRST_ID,)).fetchone()[0] == 0

# 5) 다시 들어와도 같은 손님. 쿠키가 이상하면 새 손님, 망가진 쿠키도 오류 없이
again = visit('kkachi', me['kkachi'])
assert again == me['kkachi']
for bad in ('guest_kkachi=x', 'guest_kkachi=abc.short', f"guest_kkachi={me['kkachi'].split('=')[1].split('.')[0]}.<script>aaaaaaaaaaaaaaaaa", 'guest_kkachi="'):
    assert call('kkachi', bad)[0] == 401 and visit('kkachi', bad) != me['kkachi'], bad

# 6) 관리자 화면: 관리자만. 끄면 주소도 쿠키도 바로 막히고, 켜면 그대로 이어짐
key = owner_login()
def admin(**body):
    code, text, _ = ask('/api/admin/games', '', {'password': key, **body})
    return code, json.loads(text)
assert ask('/api/admin/games', mom, {'action': 'off', 'game': 'seogo'})[0] == 401 and guests.links()['seogo']['on']
code, a = admin(action='list')
row = {x['game']: x for x in a['games']}
assert code == 200 and list(row) == ['all', *guests.GAMES] and row['all']['name'] == '모든 게임' and row['all']['on'] and row['seogo']['guests'] == 2 and row['seogo']['last'] and row['sudoku']['saves'] is False and row['sudoku']['guests'] == 0, a
assert 'key' not in row['seogo'] and all(admin(**b)[0] == 400 for b in ({'action': 'off'}, {'action': 'off', 'game': 'chess'}, {'action': 'off', 'game': ['seogo']}, {'action': 'drop', 'game': 'seogo'}, {}))
assert not next(x for x in admin(action='off', game='seogo')[1]['games'] if x['game'] == 'seogo')['on']
assert ask(links['seogo'][len(BASE):])[0] == 404 and call('seogo', me['seogo'])[0] == 401 and end('seogo', me['seogo'], 'run-late1')[0] == 401
assert json.loads(ask('/api/games/links', mom)[1])['links']['seogo'] is None and ask(links['kkachi'][len(BASE):])[0] == 200 and call('seogo', mom)[0] == 200
admin(action='on', game='seogo')
assert visit('seogo', me['seogo']) == me['seogo'] and call('seogo', me['seogo'])[1]['plays'] == 1
# 새 주소로 바꾸면 예전 주소와 쿠키는 막히고, 새 주소를 받아 들어온 사람은 하던 기록을 이어 감
admin(action='off', game='seogo'); admin(action='renew', game='seogo')
fresh = json.loads(ask('/api/games/links', mom)[1])['links']['seogo']
assert fresh and fresh != links['seogo'] and ask(links['seogo'][len(BASE):])[0] == 404 and call('seogo', me['seogo'])[0] == 401
moved = visit('seogo', me['seogo'])
assert moved != me['seogo'] and moved.split('.')[1] == me['seogo'].split('.')[1] and call('seogo', moved)[1]['plays'] == 1

# 6-1) 전체 주소: 로그인 없이 목록이 열리고, 켜 둔 게임을 모두 함. 목록과 게임에 가족 이야기와 다른 화면으로 가는 길이 없음
home = whole[len(BASE):] + '/'
code, html, head = ask(whole[len(BASE):])
assert code == 200 and ask(home)[0] == 200 and f'class="guest" data-home="{home}"' in html and 'data-no-share' in html and '<h1>게임</h1><span class="guest-tag">' in html
body = re.sub(r'<!--.*?-->', '', html.split('<body>')[1], flags=re.S)
assert not re.search(r'site-nav|가족|우리 집|href="/games/', body) and re.findall(r'<a [^>]*href="([^"]+)"', body) == [f'{home}{g}/' for g in guests.GAMES], body
assert all(f'<span class="game-desc">{about}</span>' in body for _, about in guests.GAMES.values()) and 'rel="manifest"' not in html and 'content="noindex"' in html and 'no-store' in head['Cache-Control']
pic = urllib.request.urlopen(re.search(r'og:image" content="([^"]+)"', html).group(1))
assert pic.headers['Content-Type'] == 'image/jpeg' and 20000 < len(pic.read()) < 300000 and f'og:url" content="{BASE}{home}"' in html
for file in re.findall(r'(?:src|href)="(/[^"]+)"', html):
    assert ask(file)[0] == 200, file
jar = lambda head: {c.split('=')[0][6:]: c.split(';')[0] for c in head.get_all('Set-Cookie')}
mine = jar(head)
assert set(mine) == set(guests.GAMES) and len({c.split('.')[1] for c in mine.values()}) == 9 and all(c.endswith('; Path=/; Max-Age=15552000; HttpOnly; SameSite=Lax') for c in head.get_all('Set-Cookie'))
before = guests.counts()
for g in guests.GAMES:
    code, html, head = ask(f'{home}{g}/', '; '.join(mine.values()))
    body = re.sub(r'<!--.*?-->', '', html.split('<body>')[1], flags=re.S)
    assert code == 200 and jar(head) == {g: mine[g]} and '손님으로 하는 중' in html and not re.search(r'site-nav|가족|순위</', body) and set(re.findall(r'<a [^>]*href="([^"]+)"', body)) == {home}, g
    if g != 'sudoku':
        assert call(g, mine[g], query='?brief=1')[0] == 200, g
assert guests.counts() == before       # 둘러보기만 해서는 손님이 생기지 않음
for g in SAVED:
    assert end(g, mine[g], 'run-whole1')[0] == 200 and {(x['name'], x['me']) for x in rows(call(g, mine[g])[1]['week'])} == {('나', True)} and 'run-whole1' not in json.dumps(call(g, mom)[1]), g
# 게임 하나짜리 주소로 하던 사람이 전체 주소로 와도 그 기록 그대로. 거꾸로도
old = visit('hole', me['hole'])
came = jar(ask(home, old)[2])
assert came['hole'].split('.')[1] == old.split('.')[1] and came['hole'] != old and call('hole', came['hole'])[1]['week'] == call('hole', old)[1]['week'] and visit('hole', came['hole']) == old
# 가족은 원래 화면으로, 게임 기능이 없는 회원은 손님으로. 다른 글자나 게임 하나짜리 주소의 글자로는 목록이 열리지 않음
assert ask(home, mom)[2]['Location'] == '/games/' and ask(f'{home}hole/', mom)[2]['Location'] == '/games/hole/' and ask(home, friend)[0] == 200
assert all(ask(p)[0] == 404 for p in ('/play/all/', f'/play/all/{"a" * 12}/', f"/play/all/{links['hole'].rsplit('/', 1)[1]}/", f'{home}chess/', f'{home}all/', f"{links['hole'][len(BASE):]}/kkachi/"))
assert ask('/games/', '; '.join(mine.values()))[0] == 302 and ask('/api/games/links', '; '.join(mine.values()))[0] == 401
# 꺼 둔 게임은 목록에서도 빠지고 저장도 막힘. 나머지는 그대로
admin(action='off', game='sudoku'); admin(action='off', game='minicar')
html = ask(home)[1]
assert 'minicar' not in html and '/sudoku/' not in html and html.count('class="game"') == 7 and set(jar(ask(home)[2])) == set(guests.GAMES) - {'sudoku', 'minicar'}
assert ask(f'{home}minicar/')[0] == 404 and call('minicar', mine['minicar'])[0] == 401 and call('hole', mine['hole'])[0] == 200
admin(action='on', game='sudoku'); admin(action='on', game='minicar')
assert call('minicar', mine['minicar'])[1]['week']
# 전체 주소를 끄면 그 주소와 그리로 받은 쿠키만 막히고, 게임 하나짜리 주소는 그대로. 새 주소로 바꾸면 하던 기록을 이어 감
admin(action='off', game='all')
assert ask(home)[0] == 404 and '닫혔어요' in ask(home)[1] and ask(f'{home}hole/')[0] == 404 and call('hole', mine['hole'])[0] == 401 and call('hole', old)[0] == 200 and ask(links['hole'][len(BASE):])[0] == 200
assert json.loads(ask('/api/games/links', mom)[1])['links']['all'] is None
assert next(x for x in admin(action='renew', game='all')[1]['games'] if x['game'] == 'all')['on']
fresh = json.loads(ask('/api/games/links', mom)[1])['links']['all']
assert fresh != whole and ask(home)[0] == 404 and call('hole', mine['hole'])[0] == 401
moved = jar(ask(fresh[len(BASE):], '; '.join(mine.values()))[2])
assert all(moved[g].split('.')[1] == mine[g].split('.')[1] and moved[g] != mine[g] for g in guests.GAMES) and rows(call('hole', moved['hole'])[1]['week'])
for g in guests.GAMES:
    guests.set_on(g, False)
assert ask(fresh[len(BASE):])[0] == 404       # 켜 둔 게임이 하나도 없으면 닫힌 것과 같음
for g in guests.GAMES:
    guests.set_on(g, True)

# 6-2) 손님 화면에서 회원가입 → 관리자가 허락하면 게임만 켜짐 → 하던 기기에서 로그인하면 기록이 계정으로 옮겨지고 손님은 사라짐
def login(login_id, cookie=''):
    """(답, 로그인 쿠키, 지워진 손님 쿠키의 게임들)"""
    code, text, head = ask('/api/board/session', cookie, {'action': 'login', 'login_id': login_id, 'password': 'pw123456'})
    assert code == 200, text
    cookies = head.get_all('Set-Cookie')
    return json.loads(text), next(c for c in cookies if c.startswith('board_session=')).split(';')[0], {c.split('=')[0][6:] for c in cookies if c.startswith('guest_') and '=; ' in c and 'Max-Age=0' in c}


assert 'game-join.js' in ask(fresh[len(BASE):])[1] and 'game-join' not in ask(fresh[len(BASE):], friend)[1]
hand = jar(ask(fresh[len(BASE):])[2])
for g in SAVED:
    if g in RUN:
        assert call(g, hand[g], {'action': 'save', 'run': 'run-hand2', 'seq': 5, 'data': RUN[g]})[0] == 200
    assert end(g, hand[g], 'run-hand1')[0] == 200
assert put(hand['blackbell'])[0] == 200
was = {g: call(g, hand[g])[1] for g in guests.GAMES if g != 'sudoku'}
stranger = {g: call(g, moved[g])[1] for g in SAVED}
code, text, _ = ask('/api/board/session', '; '.join(hand.values()), {'action': 'signup', 'login_id': 'newbie1', 'name': '민수', 'password': 'pw123456', 'page': '/games/'})
assert code == 200 and json.loads(text)['label'] == '게임', text
code, text, _ = ask('/api/board/session', '; '.join(hand.values()), {'action': 'login', 'login_id': 'newbie1', 'password': 'pw123456'})
assert code == 403 and '허락하지 않았어요' in text and call('hole', hand['hole'])[1] == was['hole']      # 기다리는 동안은 손님으로 그대로
newbie = next(p for p in accounts.people()['pending'] if p['login_id'] == 'newbie1')['id']
accounts.approve(newbie)
reply, cookie, gone = login('newbie1', '; '.join(hand.values()))
assert reply['features'] == ['games'] and reply['user_id'] == newbie and gone == set(reply['moved']) == set(guests.GAMES) - {'sudoku'}, (reply, gone)
for g, old_state in was.items():
    now = call(g, cookie)[1]
    assert old_state['me'] == reply['moved'][g] and now['me'] == newbie, g
    same = lambda s: {k: v for k, v in s.items() if k not in ('me', 'week', 'castle', 'sky', 'pit', 'pals')}
    assert same(now) == same(old_state), (g, now, old_state)
    assert call(g, hand[g])[1]['me'] == 0, g       # 예전 손님 쿠키로는 처음부터
    if g in SAVED:
        assert {'엄마', '민수'} <= {x['name'] for x in rows(call(g, mom)[1]['week'])}, g       # 이번 주 가족 순위에도
        assert end(g, cookie, 'run-hand1')[1].get('again', True) and call(g, cookie)[1].get('plays') == now.get('plays'), g      # 같은 판을 다시 보내도 한 번만
assert {g: call(g, moved[g])[1] for g in SAVED} == stranger       # 다른 손님의 것은 그대로
assert login('newbie1', '; '.join(hand.values()))[0].get('moved') is None and call('hole', cookie)[1]['me'] == newbie
# 이미 기록이 있는 게임은 회원의 것도 손님의 것도 그대로. 게임을 못 쓰는 회원에게는 옮기지 않음. 닫힌 주소로 하던 것은 옮겨짐
more = jar(ask(fresh[len(BASE):])[2])
assert end('hole', more['hole'], 'run-more1')[0] == 200 and end('kkachi', more['kkachi'], 'run-more1')[0] == 200
mine_now, theirs = call('hole', cookie)[1], call('hole', more['hole'])[1]
reply, _, gone = login('newbie1', more['hole'])
assert 'moved' not in reply and not gone and call('hole', cookie)[1] == mine_now and call('hole', more['hole'])[1] == theirs
assert 'moved' not in login('friend1', more['kkachi'])[0] and call('kkachi', more['kkachi'])[1]['plays'] == 1
late = make_user('late1', '늦이', ['games'])
admin(action='off', game='kkachi')
reply, cookie, gone = login('late1', more['kkachi'] + '; guest_seogo=x; guest_hole=abc.short')
assert gone == {'kkachi'} == set(reply['moved']), reply
admin(action='on', game='kkachi')
assert call('kkachi', cookie)[1]['plays'] == 1
# 옮기다 잘못되어도 로그인은 되고, 손님의 기록은 그대로 남음
more = jar(ask(fresh[len(BASE):])[2])
assert end('minicar', more['minicar'], 'run-more2')[0] == 200
real, guests.move = guests.move, lambda *a: (_ for _ in ()).throw(sqlite3.OperationalError('database is locked'))
reply, cookie, gone = login('late1', more['minicar'])
guests.move = real
assert reply['success'] and 'moved' not in reply and not gone and call('minicar', more['minicar'])[1]['races'] == 1
with _db() as conn:
    assert conn.execute("SELECT COUNT(*) FROM ledger_users WHERE name = '나'").fetchone()[0] == 0

# 7) 너무 많이 보내면 429 (읽기는 그대로). 오래 오지 않은 손님의 기록은 지워짐
guests.NEW_PER_IP = len(guests._seen[('new', '127.0.0.1')]) + 1
one, two = visit('kkachi'), visit('kkachi')
assert end('kkachi', one)[0] == 200 and end('kkachi', two)[0] == 429 and call('kkachi', two)[0] == 200 and end('kkachi', one, 'run-bbbb1')[0] == 200
guests.NEW_PER_IP = 10 ** 6
guests.POSTS_PER_IP = len(guests._seen[('post', '127.0.0.1')])
assert end('kkachi', one, 'run-cccc1')[0] == 429 and end('kkachi', mom, 'run-mom-2')[0] == 200      # 가족은 막지 않음
guests.POSTS_PER_IP = 10 ** 6
raw = sqlite3.connect(guests.GUEST_DB_FILE)
with raw:
    raw.execute("UPDATE ledger_users SET seen_at = '2020-01-01 00:00:00' WHERE game = 'kkachi'")
raw.close()
assert end('kkachi', two)[0] == 200 and guests.counts()['kkachi']['guests'] == 1 and call('kkachi', one)[1]['plays'] == 0
raw = sqlite3.connect(guests.GUEST_DB_FILE)
assert raw.execute("SELECT COUNT(*) FROM kkachi_saves").fetchone()[0] == 0 and raw.execute("SELECT COUNT(*) FROM kkachi_scores").fetchone()[0] == 1, '지운 손님의 기록이 남음'
raw.close()
guests.MAX_GUESTS = 1
assert end('kkachi', visit('kkachi'))[0] == 429
guests.MAX_GUESTS = 5000

# 8) 첫 저장이 한꺼번에 와도 손님은 하나
both, codes = visit('bagknight'), []
before = guests.counts()['bagknight']['guests']
threads = [threading.Thread(target=lambda i=i: codes.append(end('bagknight', both, f'run-both{i}')[0])) for i in range(6)]
[t.start() for t in threads]; [t.join() for t in threads]
assert codes == [200] * 6 and guests.counts()['bagknight']['guests'] == before + 1, codes

# 9) 나중에 게임 표에 칸이 늘면 손님 쪽도 따라 늘어남
with _db() as conn, conn:
    conn.execute("ALTER TABLE minicar_saves ADD COLUMN later_added INTEGER NOT NULL DEFAULT 0")
guests._ready = False
assert call('minicar', me['minicar'])[0] == 200
raw = sqlite3.connect(guests.GUEST_DB_FILE)
assert 'later_added' in [r[1] for r in raw.execute("PRAGMA table_info(minicar_saves)")]
raw.close()
print('OK')
