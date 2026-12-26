"""회원가입 알림 (signup_push.py): 가입 요청이 들어오면 원래 관리자의 휴대폰에만, 앱 1.78부터는 '허락' 단추를 붙일 데이터 알림·그전 앱은 시스템 알림,
알림에서 허락하면 가입한 페이지의 기능만 켜짐, 이미 허락했거나 지운 요청, 관리자가 아닌 사람은 못 함"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import tempfile, threading, socket, json, urllib.request, urllib.error
out = tempfile.mkdtemp()
os.environ.update(OUTPUT_DIR=out, LOG_LEVEL='CRITICAL', ADMIN_PASSWORD='Secr3t!', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범',
                  FCM_SERVICE_ACCOUNT=os.path.join(out, 'fcm.json'))
import storage, web_server, accounts, duty_push, signup_push

storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{port}'


def call(path, body, cookie=''):
    r = urllib.request.Request(BASE + path, data=json.dumps(body).encode(), headers={'Content-Type': 'application/json', 'Cookie': cookie})
    try:
        with urllib.request.urlopen(r) as res:
            return res.status, json.loads(res.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b'{}')


def login(login_id, password):
    r = urllib.request.Request(BASE + '/api/ledger/session', data=json.dumps({'action': 'login', 'login_id': login_id, 'password': password}).encode(),
                               headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(r) as res:
        return next(c for c in res.headers.get_all('Set-Cookie') if c.startswith('ledger_session=')).split(';')[0]


def person(login_id):
    return next(p for k in ('pending', 'members') for p in accounts.people()[k] if p['login_id'] == login_id)


fresh = lambda: web_server.signup_times.clear()      # 한 주소의 가입 횟수 제한은 다른 시험에서 봄
admin_call = lambda **b: call('/api/ledger/admin', b, admin)
common.owner_login()
admin = login('임기범', 'Secr3t!')
for who, name in (('mom1', '엄마'), ('boss1', '아빠')):
    accounts.signup(who, name, 'pw123456')
    accounts.approve(person(who)['id'])
accounts.set_manager(person('boss1')['id'], True)
mom, boss = login('mom1', 'pw123456'), login('boss1', 'pw123456')

sent = []
real_fire, signup_push._fire = signup_push._fire, sent.extend
SIGNUP = {'action': 'signup', 'login_id': 'minsu07', 'name': '민수', 'password': 'pw123456', 'note': '옆집이에요', 'page': '/games/'}

# ---- 받을 휴대폰이 없으면 보내지 않고, 가입 요청은 그대로
assert call('/api/board/session', {**SIGNUP, 'login_id': 'nobody1', 'name': '아무개'})[0] == 200 and sent == []

# ---- 원래 관리자의 휴대폰에만 (관리자 권한을 받은 회원·다른 가족에게는 가지 않음). 새 앱은 데이터 알림, 예전 앱은 시스템 알림
for cookie, tok, more in ((admin, 'own-new', {'signup': True, 'memo': True}), (admin, 'own-old', {}), (mom, 'mom-new', {'signup': True}), (boss, 'boss-new', {'signup': True})):
    assert call('/api/ledger/duty', {'action': 'push-token', 'token': tok, **more}, cookie)[1]['registered'] is True
code, reply = call('/api/board/session', SIGNUP)
minsu = person('minsu07')['id']
assert code == 200 and len(sent) == 2, (reply, sent)
new, old = sent
assert new['tokens'] == ['own-new'] and old['tokens'] == ['own-old'], sent
assert new['title'] == old['title'] == '회원가입 요청 · 민수' and new['body'] == old['body'] == '아이디 minsu07\n“옆집이에요”\n허락하면 게임만 쓸 수 있어요', new
p = duty_push._payload('own-new', new)['message']
assert 'notification' not in p and p['data'] == {'kind': 'signup', 'user_id': str(minsu), 'title': new['title'], 'body': new['body']} and p['android']['priority'] == 'high', p
p = duty_push._payload('own-old', old)['message']
assert p['notification']['title'] == new['title'] and p['data'] == {'kind': 'signup', 'user_id': str(minsu)} and p['android']['notification']['channel_id'] == 'user_alert', p

# ---- 거절된 가입(겹치는 아이디)은 알리지 않음
sent.clear()
assert call('/api/board/session', SIGNUP)[0] == 400 and sent == []

# ---- 다른 화면의 가입, 딱 맞는 기능이 없는 곳, 예전 앱의 이름만 보내는 가입도
fresh()
assert call('/api/ledger/session', {'action': 'signup', 'login_id': 'jisu08', 'name': '지수', 'password': 'pw123456'})[0] == 200
assert sent[0]['body'] == '아이디 jisu08\n허락하면 가계부만 쓸 수 있어요', sent
sent.clear()
assert call('/api/board/session', {**SIGNUP, 'login_id': 'plain1', 'name': '그냥', 'note': '', 'page': '/'})[0] == 200
assert sent[0]['body'] == '아이디 plain1\n허락한 뒤 쓸 기능은 관리자 페이지에서 켜 주세요', sent
sent.clear()
assert call('/api/ledger/session', {'action': 'signup', 'name': ' 옛  이름 ', 'password': 'pw123456'})[0] == 200
assert sent[0]['title'] == '회원가입 요청 · 옛 이름', sent

# ---- 알림에서 보기와 허락: 로그인하지 않았거나 관리자가 아니면 못 함
for cookie, want in (('', 401), (mom, 403)):
    for action in ('signup', 'signup-approve'):
        assert call('/api/ledger/admin', {'action': action, 'user_id': minsu}, cookie)[0] == want
assert person('minsu07') in accounts.people()['pending']
assert admin_call(action='signup', user_id=minsu) == (200, {'success': True, 'title': new['title'], 'body': new['body']})
code, reply = admin_call(action='signup-approve', user_id=minsu)
assert code == 200 and reply == {'success': True, 'message': '민수님을 허락했어요. 게임만 쓸 수 있어요.'}, reply
assert person('minsu07')['features'] == ['games'] and person('minsu07') in accounts.people()['members']
login('minsu07', 'pw123456')
# 한 번 더 누르거나 그사이 지운 요청
for action in ('signup', 'signup-approve'):
    assert admin_call(action=action, user_id=minsu) == (400, {'success': False, 'message': '민수님은 이미 허락했어요.'})
gone = person('nobody1')['id']
accounts.remove(gone)
assert admin_call(action='signup-approve', user_id=gone) == (400, {'success': False, 'message': '이미 거절했거나 지운 요청이에요.'})
assert admin_call(action='signup-approve', user_id='1')[0] == 400
assert admin_call(action='signup-approve', user_id=person('plain1')['id'])[1]['message'].endswith('쓸 기능은 관리자 페이지에서 켜 주세요.') and person('plain1')['features'] == []
# 원래 관리자는 이 길로 바꿀 수 없음
assert admin_call(action='signup-approve', user_id=person('mom1')['id'])[0] == 400

# ---- 보내다 잘못되어도 가입 요청은 됨 (따로 스레드에서)
signup_push._fire = real_fire
tried = threading.Event()


def broken(got, label):
    tried.set()
    raise RuntimeError('끊김')


duty_push.send = broken
fresh()
assert call('/api/board/session', {**SIGNUP, 'login_id': 'later1', 'name': '나중'})[0] == 200 and tried.wait(5)
real, signup_push.messages = signup_push.messages, broken
assert call('/api/board/session', {**SIGNUP, 'login_id': 'later2', 'name': '나중둘'})[0] == 200
signup_push.messages = real
srv.shutdown()
print('OK')
