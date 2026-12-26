"""회원마다 할 게임을 하나씩 고르기(accounts.set_games)와 아이디 바꾸기(로그인의 switch).
고르지 않은 회원은 모든 게임. 고른 회원은 그 게임만: 목록·화면·저장·함께 하기·공유 주소·순위 모두에서, 손님 쿠키로도 돌아가지 못함"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import json, socket, tempfile, threading, urllib.error, urllib.request
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
import accounts, guests, hole, storage, web_server
from storage import _db

storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


opener = urllib.request.build_opener(NoRedirect)


def call(path, token='', body=None, cookies=''):
    """(상태, JSON이면 푼 것·아니면 글, Set-Cookie 목록, Location)"""
    cookie = '; '.join(c for c in (f'board_session={token}; ledger_session={token}' if token else '', cookies) if c)
    req = urllib.request.Request(f'http://127.0.0.1:{port}{path}', None if body is None else json.dumps(body).encode(),
                                 {'Content-Type': 'application/json', **({'Cookie': cookie} if cookie else {})})
    try:
        res = opener.open(req)
    except urllib.error.HTTPError as e:
        res = e
    text = res.read().decode('utf-8', 'replace')
    return res.status, json.loads(text) if text[:1] == '{' else text, res.headers.get_all('Set-Cookie') or [], res.headers.get('Location')


def member(login_id, name, features):
    accounts.signup(login_id, name, 'pw123456')
    with _db() as conn:
        uid = conn.execute("SELECT id FROM ledger_users WHERE login_id = ?", (login_id,)).fetchone()[0]
    accounts.approve(uid)
    accounts.set_features(uid, features)
    return uid, accounts.login(login_id, 'pw123456')[0]


ALL = list(guests.GAMES)
KEY = common.owner_login()
kid, kid_key = member('minsu07', '민수', ['yeye', 'games'])
mom, mom_key = member('mom1', '엄마', ['yeye', 'games', 'ledger'])
dad, dad_key = member('papa1', '아저씨', ['ledger'])
admin = lambda **b: call('/api/admin/users', KEY, {'password': KEY, **b})
person = lambda uid: next(u for u in admin(action='list')[1]['members'] if u['id'] == uid)
me = lambda key: call('/api/board/session', key, {'action': 'me'})[1]
shown = lambda key: [g for g in ALL if f'href="/games/{g}/"' in call('/games/', key)[1]]

# 1) 고르지 않으면 모든 게임 (지금 회원들은 그대로), 게임 기능이 없으면 없음
assert me(kid_key)['games'] == ALL == me(KEY)['games'] and me(dad_key)['games'] == [] and shown(kid_key) == ALL
assert person(kid)['games'] is None and [g['key'] for g in admin(action='list')[1]['games']] == ALL
assert 'id="share-all"' in call('/games/', kid_key)[1]

# 2) 네 게임만 고름: 목록·화면·저장·짧은 요약
PICK = ['sudoku', 'kkachi', 'minicar', 'hole']
code, out, *_ = admin(action='games', user_id=kid, games=PICK[::-1])
assert code == 200 and next(u for u in out['members'] if u['id'] == kid)['games'] == PICK
assert me(kid_key)['games'] == PICK == shown(kid_key) and shown(mom_key) == ALL == shown(KEY)
page = call('/games/', kid_key)[1]
assert 'share-all' not in page and 'data-no-share' in page and page.count('class="game"') == 4 and '</html>' in page
for g in ALL:
    code, text, *_ = call(f'/games/{g}/', kid_key)
    assert code == (200 if g in PICK else 403), (g, code)
    if g not in PICK:
        assert '이 게임을 허락하지 않았어요' in text and 'href="/games/"' in text, g
    if g in web_server.KeywordAPIServer.GAME_API:
        for path in (f'/api/games/{g}', f'/api/games/{g}?brief=1'):
            assert call(path, kid_key)[0] == (200 if g in PICK else 403), path
        assert call(f'/api/games/{g}', kid_key, {'action': 'nope'})[0] == (400 if g in PICK else 403), g
        assert call(f'/api/games/{g}', mom_key)[0] == 200, g
assert call('/api/games/blackbell/live', kid_key)[0] == 403
assert call('/api/games/minicar?rooms=1', kid_key)[0] == 200
admin(action='games', user_id=mom, games=['blackbell'])
assert call('/api/games/minicar?rooms=1', mom_key)[0] == 403 and call('/api/games/minicar/live', mom_key)[0] == 403
assert call('/api/games/minicar/live', mom_key, {'action': 'gather', 'track': 0})[0] == 403
admin(action='games', user_id=mom, games=None)

# 3) 공유 주소: 할 수 있는 게임의 것만, 전체 주소는 모든 게임을 할 수 있을 때만. 손님 주소나 손님 쿠키로도 막힌 게임은 못 함
links = call('/api/games/links', kid_key)[1]['links']
assert sorted(links) == sorted(PICK) and set(call('/api/games/links', mom_key)[1]['links']) == {*ALL, guests.ALL}
key = guests.links()['seogo']['key']
code, _, cookies, where = call(f'/play/seogo/{key}', kid_key)
assert code == 302 and where == '/games/seogo/' and call(where, kid_key)[0] == 403
guest = f'guest_seogo={key}.{guests.new_token()}'
assert call('/api/games/seogo', cookies=guest)[0] == 200 and call('/api/games/seogo', kid_key, cookies=guest)[0] == 403

# 4) 순위: 그 게임을 할 수 있는 사람만 (기록은 남아 있어 다시 켜면 돌아옴)
names = lambda: [r['name'] for r in call('/api/games/hole', mom_key)[1]['week']['total']]
EAT = {'stage': 0, 'score': 900, 'stars': 1, 'eaten': 30, 'secs': 60}
assert call('/api/games/hole', kid_key, {'action': 'finish', 'run': 'run-kid-0001', 'result': EAT})[0] == 200 and names() == ['민수'], names()
admin(action='games', user_id=kid, games=['sudoku'])
assert names() == []
admin(action='games', user_id=kid, games=PICK)
assert names() == ['민수']

# 5) 하나도 안 고름 → 안내만. 게임 기능을 껐다 켜도 고른 것은 그대로. 관리자 권한을 받으면 모두
admin(action='games', user_id=kid, games=[])
assert person(kid)['games'] == [] and shown(kid_key) == [] and '아직 할 수 있는 게임이 없어요' in call('/games/', kid_key)[1]
admin(action='games', user_id=kid, games=PICK)
admin(action='features', user_id=kid, features=['yeye'])
assert me(kid_key)['games'] == [] and call('/games/', kid_key)[0] == 403 and call('/api/games/hole', kid_key)[0] == 403
admin(action='features', user_id=kid, features=['yeye', 'games'])
assert me(kid_key)['games'] == PICK
admin(action='manager', user_id=kid, on=True)
assert me(kid_key)['games'] == ALL and call('/games/seogo/', kid_key)[0] == 200 and shown(kid_key) == ALL
admin(action='manager', user_id=kid, on=False)
assert me(kid_key)['games'] == PICK

# 6) 새로 생긴 게임: 모든 게임이면 저절로, 고른 회원은 켜 줄 때까지 안 됨
guests.GAMES['newone'] = ('새 게임', '')
assert 'newone' in me(mom_key)['games'] and 'newone' not in me(kid_key)['games']
del guests.GAMES['newone']

# 7) 잘못된 요청, 관리자가 아닌 사람
for bad in ('hole', ['nope'], [1], [None], [''], {'hole': 1}, 0, False):
    assert admin(action='games', user_id=kid, games=bad)[0] == 400, bad
assert admin(action='games', user_id=kid)[0] == 400 and admin(action='games', user_id=99999, games=None)[0] == 400
assert call('/api/admin/users', kid_key, {'action': 'games', 'user_id': kid, 'games': None})[0] == 401 and person(kid)['games'] == PICK

# 8) 같은 사람 합치기: 게임을 받은 쪽의 것을 더함. 한쪽이라도 모든 게임이면 모든 게임
for a, b, want in ((['hole'], ['seogo', 'hole'], ['seogo', 'hole']), (['hole'], None, None), ('off', ['kkachi'], ['kkachi']), (['kkachi'], 'off', ['kkachi'])):
    n = f'{len(str(a))}{len(str(b))}{want and len(want) or 0}'
    ids = [member(f'join{n}{i}', f'합침{n}{i}', [] if g == 'off' else ['games'])[0] for i, g in enumerate((a, b))]
    for uid, g in zip(ids, (a, b)):
        if g != 'off':
            accounts.set_games(uid, g)
    with _db() as conn, conn:
        conn.execute("UPDATE ledger_users SET same_as = ? WHERE id = ?", ids)
    accounts.merge(ids[1], ids[0])
    assert person(ids[0])['games'] == want and 'games' in person(ids[0])['features'], (a, b, person(ids[0]))
accounts.remove(ids[0])
with _db() as conn:
    assert not conn.execute("SELECT 1 FROM user_games WHERE user_id NOT IN (SELECT id FROM ledger_users)").fetchone()

# 9) 아이디 바꾸기: 비밀번호가 틀리면 앞사람 그대로, 맞으면 앞사람의 로그인이 끊김. 보통 로그인은 예전처럼 다른 로그인을 건드리지 않음
login = lambda key, who, pw='pw123456', **more: call('/api/board/session', key, {'action': 'login', 'login_id': who, 'password': pw, **more})
code, out, cookies, _ = login(mom_key, 'minsu07', 'wrong-pw', switch=True)
assert code == 401 and not cookies and me(mom_key)['login_id'] == 'mom1'
code, out, cookies, _ = login(mom_key, 'minsu07', switch=True)
new = next(c.split(';')[0].split('=', 1)[1] for c in cookies if c.startswith('board_session='))
assert code == 200 and out['login_id'] == 'minsu07' and out['games'] == PICK and 'token' not in out and any(c.startswith(f'ledger_session={new}') for c in cookies)
assert me(new)['login_id'] == 'minsu07' and me(mom_key)['role'] is None and call('/api/ledger/home', mom_key)[0] == 401
mom_key = accounts.login('mom1', 'pw123456')[0]
assert login(mom_key, 'minsu07')[0] == 200 and me(mom_key)['login_id'] == 'mom1'
two = accounts.login('minsu07', 'pw123456')[0]      # 가계부 쿠키만 다른 사람인 기기: 둘 다 끊음
req = urllib.request.Request(f'http://127.0.0.1:{port}/api/board/session', json.dumps({'action': 'login', 'login_id': 'papa1', 'password': 'pw123456', 'switch': True}).encode(),
                             {'Content-Type': 'application/json', 'Cookie': f'board_session={mom_key}; ledger_session={two}'})
assert opener.open(req).status == 200 and me(mom_key)['role'] is None and me(two)['role'] is None and me(KEY)['role'] == 'admin'

srv.shutdown()
print('OK')
