"""앱의 게임 탭이 열리는지: 로그인해야 여는 화면(/games/)은 게시판 쿠키(board_session)로 로그인을 봐요.
계정을 합치기 전에 앱(가계부)으로 로그인한 기기는 가계부 쿠키(ledger_session, /api/ledger/에만 붙음)만 있어서
게임이 로그인 창으로 보내졌어요 → 홈·가계부를 열 때(가계부 로그인 확인) 빠진 게시판 쿠키를 같은 값으로 채워 줘요.
가족 계정(YeYe홈을 쓰는 회원)에는 게임 기능을 한 번 켜 주고(accounts.family_games), 기능이 없을 때 앱에는 '홈으로' 안내"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT
import tempfile, threading, socket, urllib.request, urllib.error
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, accounts
from storage import _db, _set_meta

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
APP_UA = 'Mozilla/5.0 (Linux; Android 14) Chrome/120 Mobile LedgerNotifyApp/1.61'


def get(path, cookies=None, ua=None):
    """(상태, 본문 글, Set-Cookie 목록)"""
    h = {}
    if cookies:
        h['Cookie'] = '; '.join(f'{k}={v}' for k, v in cookies.items())
    if ua:
        h['User-Agent'] = ua
    req = urllib.request.Request(f'http://127.0.0.1:{port}{path}', headers=h)
    try:
        res = opener.open(req)
    except urllib.error.HTTPError as e:
        res = e
    return res.status if hasattr(res, 'status') else res.code, res.read().decode('utf-8', 'replace'), \
        res.headers.get_all('Set-Cookie') or [], res.headers.get('Location')


def board_cookie(set_cookies):
    got = [c.split(';', 1)[0].split('=', 1)[1] for c in set_cookies if c.startswith('board_session=')]
    return got[0] if got else None


def make_user(login_id, name, features):
    accounts.signup(login_id, name, 'pw123456')
    with _db() as conn:
        uid = conn.execute("SELECT id FROM ledger_users WHERE login_id = ?", (login_id,)).fetchone()[0]
    accounts.approve(uid)
    accounts.set_features(uid, features)
    token, _ = accounts.login(login_id, 'pw123456')
    return uid, token


# 1) 가족 계정(홈·가계부만, 게임 없음)이 가계부 쿠키만 가진 휴대폰
mom, mom_token = make_user('mom1', '엄마', ['yeye', 'ledger'])
code, _, _, loc = get('/games/', {'ledger_session': mom_token})
assert code == 302 and loc == '/board/?next=/games/', (code, loc)       # 예전엔 여기서 앱이 막혀 게임이 안 열렸음

# 2) 홈을 열면(가계부 로그인 확인) 빠진 게시판 쿠키를 같은 값으로 채워 줌
code, _, cookies, _ = get('/api/ledger/me', {'ledger_session': mom_token})
assert code == 200 and board_cookie(cookies) == mom_token, cookies
assert any('Max-Age=' in c for c in cookies if c.startswith('board_session=')), cookies   # 브라우저를 닫아도 남게
# 이미 같은 값이면 다시 주지 않음
code, _, cookies, _ = get('/api/ledger/me', {'ledger_session': mom_token, 'board_session': mom_token})
assert code == 200 and board_cookie(cookies) is None, cookies
# 지난(끊긴) 게시판 쿠키는 바꿔 줌
code, _, cookies, _ = get('/api/ledger/me', {'ledger_session': mom_token, 'board_session': 'old-gone-token'})
assert code == 200 and board_cookie(cookies) == mom_token, cookies
# 가계부 로그인이 안 되면(401) 쿠키를 주지 않음
code, _, cookies, _ = get('/api/ledger/me', {'ledger_session': 'nope'})
assert code == 401 and board_cookie(cookies) is None, cookies

# 3) 다른 사람으로 살아 있는 게시판 쿠키는 건드리지 않음
other, other_token = make_user('friend1', '친구', ['board'])
code, _, cookies, _ = get('/api/ledger/me', {'ledger_session': mom_token, 'board_session': other_token})
assert code == 200 and board_cookie(cookies) is None, cookies

# 4) 게임 기능이 아직 없으면 403 안내: 브라우저는 대시보드로, 앱은 홈 탭으로
code, body, _, _ = get('/games/', {'board_session': mom_token})
assert code == 403 and 'href="/"' in body and '대시보드로' in body, body
code, body, _, _ = get('/games/', {'board_session': mom_token}, ua=APP_UA)
assert code == 403 and 'href="/yeye/"' in body and '홈으로' in body, body

# 5) 한 번만: YeYe홈을 쓰는 가족 계정에 게임을 켜 줌 (게시판만 쓰는 회원·허락 전인 사람은 그대로)
accounts.signup('wait1', '대기', 'pw123456')
with _db() as conn, conn:
    _set_meta(conn, 'family_games', '')
    accounts.family_games(conn)
    accounts.family_games(conn)   # 두 번 불러도 같음
TOKENS = {mom: mom_token, other: other_token}
feats = lambda uid: set(accounts.user_for_token(TOKENS[uid])['features'])
assert 'games' in feats(mom), feats(mom)
assert 'games' not in feats(other), feats(other)
with _db() as conn:
    wait_id = conn.execute("SELECT id FROM ledger_users WHERE login_id = 'wait1'").fetchone()[0]
    assert not conn.execute("SELECT 1 FROM user_features WHERE user_id = ? AND feature = 'games'", (wait_id,)).fetchone()
# 다시 지워도 이미 한 번 했으면 다시 켜지 않음 (관리자가 끈 것을 되살리지 않게)
accounts.set_features(mom, ['yeye', 'ledger'])
with _db() as conn, conn:
    accounts.family_games(conn)
assert 'games' not in feats(mom)
# 새로 허락하는 가족(가계부에서 허락)은 처음부터 게임도
assert 'games' in accounts.FAMILY_FEATURES

# 6) 게임 기능이 있으면 게시판 쿠키로 게임 목록과 게임들이 열림
accounts.set_features(mom, ['yeye', 'ledger', 'games'])
for path in ('/games/', '/games/sudoku/', '/games/seogo/', '/games/kkachi/', '/games/bagknight/', '/games/submarine/', '/games/minicar/', '/games/skyisle/', '/games/hole/', '/games/blackbell/'):
    code, body, _, _ = get(path, {'board_session': mom_token}, ua=APP_UA)
    assert code == 200 and '<html' in body.lower(), (path, code)

srv.shutdown()
print('OK test_games_access')
