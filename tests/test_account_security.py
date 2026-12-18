"""로그인 보안: HTTPS로 들어온 요청에는 쿠키 Secure·HSTS, 집 안 http에는 없음.
오래(accounts.SESSION_IDLE_DAYS) 쓰지 않은 로그인은 무효이고 prune_sessions가 지움(묶인 푸시 토큰도).
가입 요청은 같은 IP에서 한 시간에 SIGNUP_MAX_PER_IP번까지, 허락 대기 요청은 accounts.PENDING_MAX개까지"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import OWNER_PASSWORD, owner_login
import tempfile, threading, json, urllib.request, urllib.error
from datetime import datetime, timedelta
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
import storage, web_server, accounts
from config import OWNER_LOGIN_ID

storage.init_db()
owner_login()
srv = web_server.ThreadedHTTPServer(('127.0.0.1', 0), web_server.KeywordAPIServer)
port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()


def post(path, body, headers=None):
    req = urllib.request.Request(f'http://127.0.0.1:{port}{path}', method='POST', data=json.dumps(body).encode(),
                                 headers={'Content-Type': 'application/json', **(headers or {})})
    try:
        with urllib.request.urlopen(req) as res:
            return res.status, json.load(res), res.headers
    except urllib.error.HTTPError as e:
        return e.code, json.load(e), e.headers


LOGIN = {'action': 'login', 'login_id': OWNER_LOGIN_ID, 'password': OWNER_PASSWORD}

# --- 1) HTTPS(역방향 프록시가 알려 줌)로 로그인: 쿠키 둘 다 Secure, HSTS 있음
code, _, headers = post('/api/board/session', LOGIN, {'X-Forwarded-Proto': 'https', 'Host': 'example.synology.me'})
assert code == 200, code
cookies = headers.get_all('Set-Cookie')
assert len(cookies) == 2 and all(c.endswith('; Secure') and c.count('Secure') == 1 for c in cookies), cookies
assert headers.get('Strict-Transport-Security') == web_server.HSTS_HEADER, headers.get('Strict-Transport-Security')
# 로그아웃(쿠키 지우기)도 Secure로 내려야 브라우저가 Secure 쿠키를 지움
token = cookies[0].split(';')[0].split('=', 1)[1]

# --- 2) 집 안 http로 로그인: Secure·HSTS 없음 (붙이면 http에서는 쿠키가 저장되지 않아 로그인이 안 됨)
code, _, headers = post('/api/board/session', LOGIN)
assert code == 200, code
assert not any('Secure' in c for c in headers.get_all('Set-Cookie')), headers.get_all('Set-Cookie')
assert headers.get('Strict-Transport-Security') is None
print('SECURE COOKIE / HSTS OK')

# --- 3) 오래 쓰지 않은 로그인은 무효, prune_sessions가 지우고 묶인 푸시 토큰도 함께
assert accounts.user_for_token(token)
old = (datetime.now() - timedelta(days=accounts.SESSION_IDLE_DAYS + 1)).strftime('%Y-%m-%d %H:%M:%S')
recent = (datetime.now() - timedelta(days=accounts.SESSION_IDLE_DAYS - 1)).strftime('%Y-%m-%d %H:%M:%S')
fresh, _ = accounts.login(OWNER_LOGIN_ID, OWNER_PASSWORD)
with storage._db() as conn, conn:
    conn.execute("UPDATE ledger_sessions SET last_seen = ? WHERE token_hash = ?", (old, accounts.token_hash(token)))
    conn.execute("UPDATE ledger_sessions SET last_seen = ? WHERE token_hash = ?", (recent, accounts.token_hash(fresh)))
    conn.execute("INSERT INTO duty_push_tokens(token, session_hash, updated_at) VALUES('fcm-old', ?, ?)",
                 (accounts.token_hash(token), old))
assert accounts.user_for_token(token) is None, '오래된 로그인이 아직 통함'
assert accounts.user_for_token(fresh), '아직 기한 안의 로그인이 막힘'
assert accounts.prune_sessions() == 1
with storage._db() as conn:
    assert not conn.execute("SELECT 1 FROM ledger_sessions WHERE token_hash = ?", (accounts.token_hash(token),)).fetchone()
    assert conn.execute("SELECT 1 FROM ledger_sessions WHERE token_hash = ?", (accounts.token_hash(fresh),)).fetchone()
    assert not conn.execute("SELECT 1 FROM duty_push_tokens WHERE token = 'fcm-old'").fetchone(), '푸시 토큰이 남음'
assert accounts.prune_sessions() == 0
print('SESSION IDLE EXPIRY OK')

# --- 4) 같은 IP에서 가입 요청은 한 시간에 SIGNUP_MAX_PER_IP번까지 (실패한 요청은 세지 않음)
code, body, _ = post('/api/board/session', {'action': 'signup', 'login_id': 'bad id!', 'name': '틀림', 'password': 'pw1234'})
assert code == 400, (code, body)
for i in range(web_server.SIGNUP_MAX_PER_IP):
    code, body, _ = post('/api/board/session', {'action': 'signup', 'login_id': f'guest{i}x', 'name': f'손님{i}', 'password': 'pw1234'})
    assert code == 200 and body['success'], (i, code, body)
code, body, _ = post('/api/board/session', {'action': 'signup', 'login_id': 'guest9x', 'name': '손님9', 'password': 'pw1234'})
assert code == 429 and not body['success'], (code, body)
with storage._db() as conn:
    assert not conn.execute("SELECT 1 FROM ledger_users WHERE login_id = 'guest9x'").fetchone()
# 다른 IP는 따로 셈
assert web_server._signup_allowed('203.0.113.9') and not web_server._signup_allowed('127.0.0.1')
print('SIGNUP RATE LIMIT OK')

# --- 5) 허락 대기 요청이 PENDING_MAX개면 새 요청을 받지 않음 (관리자가 정리하면 다시 받음)
with storage._db() as conn:
    pending = conn.execute("SELECT COUNT(*) FROM ledger_users WHERE status = 'pending'").fetchone()[0]
for i in range(accounts.PENDING_MAX - pending):
    accounts.signup(f'wait{i:02d}x', f'대기{i}', 'pw1234')
try:
    accounts.signup('overflow1', '넘침', 'pw1234')
    raise AssertionError('대기 요청 상한을 넘었는데 받음')
except accounts.AccountError as e:
    assert '밀려' in str(e), e
with storage._db() as conn, conn:
    conn.execute("DELETE FROM ledger_users WHERE login_id = 'wait00x'")
accounts.signup('overflow1', '넘침', 'pw1234')
print('PENDING LIMIT OK')

srv.shutdown()
print('로그인 보안 통과')
