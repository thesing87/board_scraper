"""한도를 다 쓴 뒤 할인율 (after_rate): 삼성카드처럼 3%로 한도를 다 쓰면 같은 가게에서 1%로 한도 없이 계속 할인.
한도 뒤 결제는 할인 알림이 와도 실적, 한도 뒤 할인은 after_discount로 따로 (알림이 없으면 1%로 어림), 할인 받음 알림에 '1% 할인 중'.
앱이 센 한도가 남아 있어도 1%로 온 할인 알림(카드사 기준 한도 다 씀)이면 그 결제부터 한도 뒤 (실적, 한도 뒤 할인)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import tempfile, threading, socket, json, urllib.request, urllib.error
from datetime import date, datetime, timedelta
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', ADMIN_PASSWORD='Secr3t!', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, ledger, cards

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
ago = lambda minutes: (datetime.now() - timedelta(minutes=minutes)).strftime('%Y-%m-%d %H:%M:%S')
BEN = {'name': '쿠팡 3%', 'min': 0, 'shops': ['쿠팡'], 'rate': 3, 'limit': 600, 'after_rate': 1}
code, r = call('/api/ledger/cards', {'action': 'add', 'name': '삼성 iD', 'aliases': ['삼성카드'], 'basis': 'this', 'start_day': 1,
                                     'benefits': [BEN], 'skip_benefit': True}, jieun)
assert code == 200, r
cid = r['id']


def put(amount, t):
    with storage._db() as conn, conn:
        return conn.execute("""INSERT INTO card_payments(user_id, amount, merchant, card, source, raw, used_on, used_time, created_at)
                               VALUES(?, ?, '쿠팡', '삼성카드', '', ?, ?, ?, ?)""",
                            (uid['지은'], amount, f'삼성카드 {amount}원 쿠팡', day, t, ago(60))).lastrowid


def notice(amount, pay_amount):
    with storage._db() as conn, conn:
        return conn.execute("""INSERT INTO card_discounts(user_id, amount, pay_amount, merchant, card, raw, used_on, created_at)
                               VALUES(?, ?, ?, '쿠팡', '삼성카드', ?, ?, ?)""",
                            (uid['지은'], amount, pay_amount, f'[삼성카드] {amount}원 할인', day, ago(30))).lastrowid


def card():
    code, d = call('/api/ledger/cards', cookie=jieun)
    assert code == 200, d
    return next(c for c in d['cards'] if c['id'] == cid)


# 저장: after_rate가 그대로
assert card()['benefits'][0]['after_rate'] == 1

# 3% 300 · 300 (한도 600 채움) → 1% 120 (알림) → 15,000원은 알림 없음 (1%로 어림 150)
a, b = put(10000, '09:00'), put(10000, '10:00')
c3, d4 = put(12000, '11:00'), put(15000, '12:00')
notice(300, 10000)
notice(300, 10000)
n3 = notice(120, 12000)
c = card()
s, ben = c['summary'], c['summary']['benefits'][0]
assert ben['discount'] == 600 and ben['after_discount'] == 270, ben
assert s['perf'] == 27000, s                          # 한도 뒤 결제는 알림이 와도 실적
pays = {p['id']: p for p in c['payments']}
assert pays[c3]['over_limit'] and pays[c3]['perf'] == 12000 and pays[c3]['discount'] == 120, pays[c3]
assert pays[d4]['over_limit'] and pays[d4]['est_discount'] == 150, pays[d4]
assert pays[a]['auto_excluded'] and pays[a]['perf'] == 0
msg = cards.discount_message(uid['지은'], n3)
assert msg['body'].endswith('이번 달 받은 할인 600 / 600원 · 한도 다 씀 · 1% 할인 중 (+270원)'), msg

# 홈에도
hb = cards._home_benefits(s)[0]
assert hb['after_rate'] == 1 and hb['after_discount'] == 270 and hb['left'] == 0, hb

# 한도 뒤 할인율이 없으면 예전 그대로: 알림이 온 12,000원은 할인받은 결제라 실적에서 뺌, 한도 뒤 할인 0
cur = card()
code, r = call('/api/ledger/cards', {'action': 'edit', 'id': cid, **{k: cur[k] for k in ('name', 'color', 'aliases', 'basis', 'start_day', 'tiers', 'excludes',
                                                                                     'minus_cancel', 'skip_benefit', 'count_always')},
                                     'benefits': [{**BEN, 'after_rate': 0}]}, jieun)
assert code == 200, r
c = card()
assert c['summary']['perf'] == 15000 and c['summary']['benefits'][0]['after_discount'] == 0, c['summary']
assert not {p['id']: p for p in c['payments']}[d4].get('est_discount')

# 이용금액 한도 혜택에는 저장되지 않음
code, r = call('/api/ledger/cards', {'action': 'edit', 'id': cid, **{k: cur[k] for k in ('name', 'color', 'aliases', 'basis', 'start_day', 'tiers', 'excludes',
                                                                                     'minus_cancel', 'skip_benefit', 'count_always')},
                                     'benefits': [{**BEN, 'limit_by': 'spend'}]}, jieun)
assert code == 200 and card()['benefits'][0]['after_rate'] == 0

# ==== 앱이 센 한도가 남아 있어도 1%로 온 할인 알림이면 카드사 기준으로 한도 다 씀 (민수의 카드)
code, r = call('/api/ledger/cards', {'action': 'add', 'name': '삼성 iD', 'aliases': ['삼성카드'], 'basis': 'this', 'start_day': 1,
                                     'benefits': [BEN], 'skip_benefit': True}, minsu)
assert code == 200, r
mid = r['id']


def mput(amount, t):
    with storage._db() as conn, conn:
        return conn.execute("""INSERT INTO card_payments(user_id, amount, merchant, card, source, raw, used_on, used_time, created_at)
                               VALUES(?, ?, '쿠팡', '삼성카드', '', ?, ?, ?, ?)""",
                            (uid['민수'], amount, f'삼성카드 {amount}원 쿠팡', day, t, ago(60))).lastrowid


def mnotice(amount, pay_amount):
    with storage._db() as conn, conn:
        return conn.execute("""INSERT INTO card_discounts(user_id, amount, pay_amount, merchant, card, raw, used_on, created_at)
                               VALUES(?, ?, ?, '쿠팡', '삼성카드', ?, ?, ?)""",
                            (uid['민수'], amount, pay_amount, f'[삼성카드] {amount}원 할인', day, ago(30))).lastrowid


def mcard():
    code, d = call('/api/ledger/cards', cookie=minsu)
    assert code == 200, d
    return next(c for c in d['cards'] if c['id'] == mid)


# 10,000원 (알림 없음: 앱 어림 3% 300, 한도 600 중 300만 씀) → 20,000원에 1% 200 알림 → 5,000원 알림 없음
m1, m2, m3 = mput(10000, '09:00'), mput(20000, '10:00'), mput(5000, '11:00')
mnotice(200, 20000)
c = mcard()
s, ben = c['summary'], c['summary']['benefits'][0]
pays = {p['id']: p for p in c['payments']}
assert pays[m2]['over_limit'] and pays[m2]['perf'] == 20000 and pays[m2]['discount'] == 200, pays[m2]   # 1% 알림 결제는 실적
assert pays[m3]['over_limit'] and pays[m3]['perf'] == 5000 and pays[m3]['est_discount'] == 50, pays[m3]  # 그 뒤도 한도 뒤 1%
assert pays[m1]['auto_excluded'] and pays[m1]['perf'] == 0                                               # 앞 결제는 3% 할인받은 결제
assert s['perf'] == 25000, s
assert ben['discount'] == 600 and ben['after_discount'] == 250, ben                                       # 한도 다 씀 + 한도 뒤 200 + 50
assert cards.after_notice(BEN, 300, 10000) is False and cards.after_notice(BEN, 100, 10000) is True
assert cards.after_notice(BEN, 200, 10000) is False                                                       # 2%: 3%에 더 가까움 아님 (같으면 아님)
assert cards.after_notice({**BEN, 'after_rate': 0}, 100, 10000) is False and cards.after_notice(BEN, 100, 0) is False
print('test_card_after_rate OK')
