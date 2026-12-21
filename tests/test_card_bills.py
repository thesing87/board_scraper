"""통장별 카드값 (card_bills.py, /api/ledger/cards의 bills · action bank_add/bank_edit/bank_delete/bill):
이용 기간 계산(결제일로 어림·직접 정함·말일), 기간 안 결제 합 − 취소 − 할인 알림, 할부는 달마다 한 몫(나머지는 첫 달),
실적에서 뺀 결제도 카드값, 명세서 금액 맞추기, 통장별 묶음, 통장 지우면 '안 정함', 남의 통장·카드는 거절, 예전 화면(칸 없음)은 그대로"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import tempfile, threading, socket, json, urllib.request, urllib.error
from datetime import date, datetime, timedelta
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', ADMIN_PASSWORD='Secr3t!', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, ledger, cards, duty_push, card_bills

storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{port}'


def call(path, body=None, cookie=''):
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(BASE + path, data=data, method='POST' if data is not None else 'GET',
                               headers={'Content-Type': 'application/json', 'Cookie': cookie})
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


from common import owner_login
owner_login()   # 원래 관리자 비밀번호를 정함 (관리자 암호는 없어요)
login('임기범', 'Secr3t!')
for name in ('지은', '민수'):
    ledger.signup(name, 'pw1234')
    ledger.approve(next(p['id'] for p in ledger.people()['pending'] if p['name'] == name))
jieun, minsu = login('지은', 'pw1234'), login('민수', 'pw1234')
uid = {n: next(p['id'] for p in ledger.people()['members'] if p['name'] == n) for n in ('지은', '민수')}
today = date.today()
this_month = today.strftime('%Y-%m')
prev_month = cards._shift_month(this_month, -1)
ago = lambda minutes: (datetime.now() - timedelta(minutes=minutes)).strftime('%Y-%m-%d %H:%M:%S')


def add(cookie, **b):
    code, r = call('/api/ledger/cards', {'action': 'add', 'basis': 'prev', 'mode': 'amount', **b}, cookie)
    assert code == 200, r
    return r['id']


def put(user, used_on, amount, card, shop='가게', raw_extra='', cancel=0):
    with storage._db() as conn, conn:
        return conn.execute("""INSERT INTO card_payments(user_id, amount, merchant, card, source, raw, used_on, is_cancel, created_at)
                               VALUES(?, ?, ?, ?, '', ?, ?, ?, ?)""",
                            (uid[user], amount, shop, card, f'{card} {amount}원 {raw_extra} {shop}', used_on, cancel, ago(60))).lastrowid


def bills(cookie):
    code, d = call('/api/ledger/cards', cookie=cookie)
    assert code == 200, d
    return d['bills']


def act(cookie, **b):
    return call('/api/ledger/cards', b, cookie)


# ---- 이용 기간 계산 (함수만)
C = lambda pay, start=0, lag=1: {'pay_day': pay, 'bill_start': start, 'bill_lag': lag}
assert card_bills.default_cycle(14) == (1, 1) and card_bills.default_cycle(25) == (12, 1) and card_bills.default_cycle(1) == (18, 2)
assert card_bills.bill_range(C(14), '2027-01') == (date(2026, 12, 1), date(2027, 1, 1))
assert card_bills.bill_range(C(1), '2027-01') == (date(2026, 11, 18), date(2026, 12, 18))
assert card_bills.bill_range(C(14, 31, 2), '2027-03') == (date(2027, 1, 31), date(2027, 2, 28))   # 2월엔 31일이 없어 말일
assert card_bills.bill_range(C(14, 31, 2), '2027-04') == (date(2027, 2, 28), date(2027, 3, 31))   # 기간이 이어짐
assert card_bills.bill_month_of(C(14), date(2026, 12, 31)) == '2027-01'
assert card_bills.bill_month_of(C(14), date(2027, 1, 1)) == '2027-02'
assert card_bills.bill_month_of(C(1), date(2026, 12, 17)) == '2027-01' and card_bills.bill_month_of(C(1), date(2026, 12, 18)) == '2027-02'
assert card_bills.pay_date(C(31), '2027-02') == date(2027, 2, 28)
assert card_bills.next_month(C(14), date(2026, 12, 14)) == '2026-12' and card_bills.next_month(C(14), date(2026, 12, 15)) == '2027-01'

# ---- 통장 더하기·고치기·지우기
code, r = act(jieun, action='bank_add', name='국민 생활비')
assert code == 200, r
kb = r['id']
code, r = act(jieun, action='bank_add', name='신한 용돈', color='#0F6E56')
sh = r['id']
assert act(jieun, action='bank_add', name='국민 생활비')[0] == 400                 # 같은 이름
assert act(jieun, action='bank_add', name='')[0] == 400
assert act(minsu, action='bank_edit', id=kb, name='남의 통장')[0] == 400            # 남의 통장
assert act(jieun, action='bank_edit', id=kb, name='국민 생활비 통장', color='#B45309')[0] == 200
d = bills(jieun)
assert [b['name'] for b in d['banks']] == ['국민 생활비 통장', '신한 용돈'] and d['bills'] == [] and d['unset'] == 0, d
assert bills(minsu)['banks'] == []

# ---- 카드: 예전 화면처럼 칸 없이 더하면 결제일 없음 → 카드값에 안 나옴
old = add(jieun, name='예전 카드', aliases=['예전카드'])
d = bills(jieun)
assert d['bills'] == [] and d['unset'] == 1

# 결제일 14일(→ 전달 1일~말일), 국민 통장
pay_day = min(28, max(1, today.day))   # 오늘이 결제일이라 이번 달 결제분
samsung = add(jieun, name='삼성 taptap', aliases=['삼성카드'], excludes=['상품권'], pay_day=pay_day, bank_id=kb, bill_start=1, bill_lag=1)
hyundai = add(jieun, name='현대 M', aliases=['현대카드'], pay_day=pay_day, bank_id=kb, bill_start=1, bill_lag=1)
hana = add(jieun, name='하나', aliases=['하나카드'], pay_day=pay_day, bank_id=sh, bill_start=1, bill_lag=1)
assert act(jieun, action='add', name='x', aliases=['x'], pay_day=40)[0] == 400
assert act(jieun, action='add', name='x', aliases=['x'], pay_day=10, bill_lag=3)[0] == 400
code, r = call('/api/ledger/cards', {'action': 'add', 'name': '남의 통장 카드', 'aliases': ['y'], 'pay_day': 10, 'bank_id': kb}, minsu)
assert code == 400, r

ym = card_bills.next_month(C(pay_day, 1, 1), today)   # 보통 이번 달 (29~31일엔 다음 달)
prev = cards._shift_month(ym, -1)
pd = lambda d: f'{prev}-{d:02d}'
put('지은', pd(3), 100000, '삼성카드', '쿠팡')
put('지은', pd(5), 30000, '삼성카드', '상품권')                    # 실적에서 빠져도 카드값
put('지은', pd(6), 10000, '삼성카드', '쿠팡', cancel=1)            # 취소는 뺌
put('지은', pd(7), 120000, '삼성카드', '가전', raw_extra='할부 03개월')  # 이번 달 40,000
put('지은', f'{ym}-01', 99999, '삼성카드', '다음 기간')               # 다음 달 결제분
put('지은', pd(2), 50000, '현대카드')
put('지은', pd(9), 70000, '하나카드')
# 지난 할부: 두 달 전 결제 3개월 할부 (31,000 → 10,334 + 10,333 + 10,333)
put('지은', f'{cards._shift_month(ym, -2)}-10', 31000, '삼성카드', '노트북', raw_extra='3개월 할부')
with storage._db() as conn, conn:
    conn.execute("""INSERT INTO card_discounts(user_id, amount, pay_amount, merchant, card, raw, used_on, created_at)
                    VALUES(?, 1500, 100000, '쿠팡', '삼성카드', '삼성카드 할인', ?, ?)""", (uid['지은'], pd(3), ago(30)))

d = bills(jieun)
by = {b['card']: b for b in d['bills']}
sb = by[samsung]
assert sb['month'] == ym and sb['start'] == f'{prev}-01' and sb['bank_id'] == kb, sb
assert sb['lump'] == 100000 + 30000 - 10000, sb
assert sb['installments'] == 40000 + 10333 and sb['installment_count'] == 2, sb
assert sb['discount'] == 1500 and sb['amount'] == sb['estimate'] == 120000 + 50333 - 1500, sb
assert sb['manual'] is None and sb['open'] is (today < date.fromisoformat(f'{ym}-01'))
assert by[hyundai]['amount'] == 50000 and by[hana]['amount'] == 70000 and by[hana]['bank_id'] == sh
assert old not in by

# ---- 명세서 금액 맞추기
assert act(jieun, action='bill', id=samsung, month=ym, amount=171000)[0] == 200
sb = {b['card']: b for b in bills(jieun)['bills']}[samsung]
assert (sb['amount'], sb['manual'], sb['estimate']) == (171000, 171000, 168833), sb
assert act(minsu, action='bill', id=samsung, month=ym, amount=1)[0] == 400
assert act(jieun, action='bill', id=samsung, month='2026-13', amount=1)[0] == 400
assert act(jieun, action='bill', id=samsung, month=ym, amount=-1)[0] == 400
assert act(jieun, action='bill', id=samsung, month=ym, amount=None)[0] == 200
assert {b['card']: b for b in bills(jieun)['bills']}[samsung]['manual'] is None

# ---- 예전 화면으로 고쳐도 (pay_day 칸 없음) 결제 설정은 그대로
code, r = call('/api/ledger/cards', {'action': 'edit', 'id': hana, 'name': '하나 원큐', 'aliases': ['하나카드'], 'basis': 'prev', 'mode': 'amount'}, jieun)
assert code == 200, r
hb = {b['card']: b for b in bills(jieun)['bills']}[hana]
assert hb['name'] == '하나 원큐' and hb['bank_id'] == sh and hb['amount'] == 70000

# ---- 결제일로 어림한 이용 기간
code, r = call('/api/ledger/cards', {'action': 'edit', 'id': hana, 'name': '하나 원큐', 'aliases': ['하나카드'], 'pay_day': 14, 'bill_start': 0, 'bank_id': sh}, jieun)
assert code == 200, r
hb = {b['card']: b for b in bills(jieun)['bills']}[hana]
assert hb['bill_auto'] is True and (hb['bill_start'], hb['bill_lag']) == (1, 1), hb

# ---- 통장을 지우면 그 통장 카드는 '안 정함'
assert act(jieun, action='bank_delete', id=sh)[0] == 200
hb = {b['card']: b for b in bills(jieun)['bills']}[hana]
assert hb['bank_id'] is None
assert [b['name'] for b in bills(jieun)['banks']] == ['국민 생활비 통장']
assert act(jieun, action='bank_delete', id=sh)[0] == 400

# ---- 카드 목록에도 결제 칸이 보임
code, st = call('/api/ledger/cards', cookie=jieun)
c = next(c for c in st['cards'] if c['id'] == samsung)
assert (c['pay_day'], c['bank_id'], c['bill_start'], c['bill_lag']) == (pay_day, kb, 1, 1), c
print('OK 통장별 카드값')
