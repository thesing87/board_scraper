"""'할인받은 결제 빼기'(skip_benefit)를 켠 카드: 혜택 가게 결제뿐 아니라 카드사 할인 알림이 온 결제도 실적에서 뺌.
삼성카드 할인내역 안내 (쿠팡 9,900원 결제 · 297원 할인)처럼 혜택 가게로 정하지 않은 곳의 할인도. 끄면 그대로 실적"""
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

code, r = call('/api/ledger/cards', {'action': 'add', 'name': '삼성 SFC', 'aliases': ['삼성카드'], 'basis': 'this', 'start_day': 1,
                                     'benefits': [{'name': '스타벅스 10%', 'min': 0, 'shops': ['스타벅스'], 'rate': 10, 'limit': 5000}],
                                     'skip_benefit': True}, jieun)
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


put(9900, '쿠팡')
put(20000, '이마트')
put(8000, '스타벅스 역삼')                 # 혜택 가게 (예전처럼 빠짐)
assert card()['summary']['perf'] == 29900, card()['summary']
notice(297, '나이스정보통신(주)[쿠팡]', 9900)   # 할인 알림이 오면 그 결제는 실적에서 빠짐
c = card()
assert c['summary']['perf'] == 20000, c['summary']
p = next(p for p in c['payments'] if p['merchant'] == '쿠팡')
assert p['auto_excluded'] and p['perf'] == 0 and p['discount'] == 297, p
assert next(p for p in c['payments'] if p['merchant'] == '이마트')['perf'] == 20000

# 설정을 끄면 할인받은 결제도 실적 (혜택 가게도)
with storage._db() as conn, conn:
    conn.execute("UPDATE card_payments SET excluded = NULL")
    conn.execute("UPDATE cards SET skip_benefit = 0 WHERE id = ?", (samsung,))
assert card()['summary']['perf'] == 37900, card()['summary']
print('OK')
