"""관리자 로그인: 관리자 암호는 없어요. 원래 관리자도 아이디(thesing87)·비밀번호로 로그인하고, 관리 요청은 로그인 값(로그인 키)으로 받음.
예전 관리자 암호 로그인(/api/login)은 늘 거절. 틀린 키는 거부하며 실패 횟수를 세어 잠금"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT
import tempfile, threading, json, socket, urllib.request, urllib.error
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server

storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()

def post(path, body):
    req = urllib.request.Request(f'http://127.0.0.1:{port}{path}', data=json.dumps(body).encode(), method='POST',
                                 headers={'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req) as res:
            return res.status, json.load(res)
    except urllib.error.HTTPError as e:
        return e.code, json.load(e)

# 1) 예전 관리자 암호 로그인은 없어짐 (암호가 맞아도). 원래 관리자는 비밀번호를 정하기 전에는 로그인 못 함
code, body = post('/api/login', {'password': 'Secr3t!'})
assert code == 410 and not body['success'] and 'token' not in body, (code, body)
code, body = post('/api/board/session', {'action': 'login', 'login_id': 'thesing87', 'password': 'Secr3t!'})
assert code == 401, (code, body)
code, body = post('/api/board/session', {'action': 'login', 'login_id': '', 'password': 'Secr3t!'})
assert code == 401, (code, body)
import accounts
assert accounts.set_owner_password('Secr3t!') == 'thesing87'
code, body = post('/api/board/session', {'action': 'login', 'login_id': 'thesing87', 'password': 'Secr3t!'})
token = body.get('token')
assert code == 200 and body['role'] == 'admin' and body['owner'] is True and token and token != 'Secr3t!', (code, body)
print('LOGIN OK')

# 2) 관리 요청은 로그인 키로 받고, 비밀번호·틀린 키는 거부
assert post('/api/site', {'site': 'fmkorea', 'name': '에펨', 'short': 'FM', 'password': token})[1]['success']
assert post('/api/site', {'site': 'fmkorea', 'name': '에펨코리아', 'short': 'FM', 'password': 'Secr3t!'})[0] == 401
assert post('/api/site', {'site': 'fmkorea', 'name': '에펨', 'short': 'FM', 'password': token[:-1] + ('0' if token[-1] != '0' else '4')})[0] == 401
assert post('/api/site', {'site': 'fmkorea', 'name': '에펨', 'short': 'FM'})[0] == 401     # 로그인 안 한 요청
print('TOKEN OK')

# 3) 틀린 키가 쌓이면 잠김 (앞의 틀린 것 2번 + 3번). 키를 보내지 않은 요청은 세지 않음
for _ in range(3):
    post('/api/site', {'site': 'fmkorea', 'name': '에펨', 'short': 'FM', 'password': 'nope'})
code, body = post('/api/site', {'site': 'fmkorea', 'name': '에펨', 'short': 'FM', 'password': token})
assert code == 429 and not body['success'], (code, body)
print('LOCKOUT OK')
