"""혜택의 최소 결제금액 (min_pay): 결제 한 번이 이보다 적으면 그 혜택 할인으로 세지 않음.
어림 할인·이용금액 한도·'할인받은 결제 빼기'에 모두, 할인 알림이 온 결제는 그대로. 조건을 바꾸면 바로 다시 셈"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import tempfile, threading, socket, json, urllib.request, urllib.error
from datetime import date, datetime, timedelta
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', ADMIN_PASSWORD='Secr3t!', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, ledger

# ==== 서버
storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{port}'


def call(path, body=None, cookie=''):
    r = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None,
                               method='POST' if body is not None else 'GET', headers={'Content-Type': 'application/json', 'Cookie': cookie})
    try:
        with urllib.request.urlopen(r) as res:
            return res.status, json.loads(res.read())
    except urllib.error.HTTPError as e:
        d = e.read()
        return e.code, (json.loads(d) if d else {})


def login(name, password):
    r = urllib.request.Request(BASE + '/api/ledger/session', data=json.dumps({'action': 'login', 'name': name, 'password': password}).encode(),
                               method='POST', headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(r) as res:
        return (res.headers.get('Set-Cookie') or '').split(';')[0]


for name in ('지은', '민수'):
    ledger.signup(name, 'pw1234')
    ledger.approve(next(p['id'] for p in ledger.people()['pending'] if p['name'] == name))
jieun, minsu = login('지은', 'pw1234'), login('민수', 'pw1234')
uid = {n: next(p['id'] for p in ledger.people()['members'] if p['name'] == n) for n in ('지은', '민수')}
hook = call('/api/ledger/hook-key', {'action': 'create'}, cookie=jieun)[1]['url'][len(BASE):]
today = date.today()
day = today.isoformat()
this_month = today.strftime('%Y-%m')
ago = lambda minutes: (datetime.now() - timedelta(minutes=minutes)).strftime('%Y-%m-%d %H:%M:%S')

def save(min_pay):
    code, r = call('/api/ledger/cards', {'action': 'edit', 'id': samsung, 'name': '삼성 SFC', 'aliases': ['삼성카드'], 'basis': 'this',
                                         'start_day': 1, 'skip_benefit': True,
                                         'benefits': [{'name': '스타벅스 30%', 'shops': ['스타벅스'], 'rate': 30, 'limit': 30000,
                                                       'limit_by': 'spend', 'min_pay': min_pay}]}, jieun)
    assert code == 200, r


code, r = call('/api/ledger/cards', {'action': 'add', 'name': '삼성 SFC', 'aliases': ['삼성카드'], 'basis': 'this', 'start_day': 1,
                                     'benefits': [{'name': '스타벅스 30%', 'shops': ['스타벅스'], 'rate': 30}], 'skip_benefit': True}, jieun)
assert code == 200, r
samsung = r['id']


def put(amount, shop):
    with storage._db() as conn, conn:
        conn.execute("""INSERT INTO card_payments(user_id, amount, merchant, card, source, raw, used_on, created_at)
                        VALUES(?, ?, ?, '삼성카드', '', ?, ?, ?)""", (uid['지은'], amount, shop, f'삼성카드 {amount}원 {shop}', day, ago(60)))


def notice(amount, shop, pay_amount):
    with storage._db() as conn, conn:
        conn.execute("""INSERT INTO card_discounts(user_id, amount, pay_amount, merchant, card, raw, used_on, created_at)
                        VALUES(?, ?, ?, ?, '삼성카드', ?, ?, ?)""", (uid['지은'], amount, pay_amount, shop, f'[삼성카드] {amount}원 할인', day, ago(30)))


def card():
    code, d = call('/api/ledger/cards', cookie=jieun)
    assert code == 200, d
    return next(c for c in d['cards'] if c['id'] == samsung)


def pay(c, amount):
    return next(p for p in c['payments'] if p['amount'] == amount)


put(12500, '스타벅스 강남')
put(6000, '스타벅스 역삼')
put(20000, '이마트')

# 조건이 없으면 둘 다 할인 · 둘 다 실적에서 빠짐
save(0)
c = card()
b = c['summary']['benefits'][0]
assert b['min_pay'] == 0 and b['spend'] == 18500 and b['discount'] == 5550, b
assert c['summary']['perf'] == 20000, c['summary']
assert pay(c, 6000)['est_discount'] == 1800 and pay(c, 6000)['below_min'] is None

# 1만원 이상 결제만: 6,000원 결제는 할인 없음 · 이용금액에 안 쌓임 · 실적으로 (바로 다시 셈)
save(10000)
c = card()
b = c['summary']['benefits'][0]
assert b['min_pay'] == 10000 and b['spend'] == 12500 and b['discount'] == 3750 and b['hits'] == 1, b
assert c['summary']['perf'] == 26000, c['summary']
p = pay(c, 6000)
assert p['est_discount'] is None and p['below_min'] == 10000 and not p['auto_excluded'] and p['perf'] == 6000, p
assert pay(c, 12500)['est_discount'] == 3750 and pay(c, 12500)['below_min'] is None
assert pay(c, 20000)['below_min'] is None

# 카드사 할인 알림이 온 결제는 1만원보다 적어도 받은 할인 (실적에서도 빠짐)
notice(1800, '스타벅스 역삼', 6000)
c = card()
p = pay(c, 6000)
assert p['discount'] == 1800 and p['below_min'] is None and p['perf'] == 0, p
assert c['summary']['perf'] == 20000, c['summary']

# 조건을 지우면 예전대로
save(0)
assert card()['summary']['benefits'][0]['hits'] == 2

# 틀린 값
code, r = call('/api/ledger/cards', {'action': 'edit', 'id': samsung, 'name': '삼성 SFC', 'aliases': ['삼성카드'],
                                     'benefits': [{'name': 'x', 'min_pay': -1}]}, jieun)
assert code == 400, (code, r)
print('OK')
