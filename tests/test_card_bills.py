"""통장별 카드값 (card_bills.py, /api/ledger/cards의 bills · action bank_add/bank_edit/bank_delete/bill):
청구서 알림 읽기(ledger_parse.parse_bill)와 연결 주소로 받기('bill', 대기함에 안 들어감), 카드에 붙이기, 결제 달(글의 결제일 · 카드 결제일),
청구서가 안 온 카드는 금액 없음(결제 알림으로 세지 않음), 최근 청구서가 이김, 청구 금액 직접 넣기, 통장별 묶음, 통장 지우면 '안 정함',
결제일 없는 카드는 글의 결제일로, 남의 통장·카드는 거절, 예전 화면(칸 없음)은 그대로"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import tempfile, threading, socket, json, urllib.request, urllib.error
from datetime import date, datetime, timedelta
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', ADMIN_PASSWORD='Secr3t!', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, ledger, cards, duty_push, card_bills, ledger_parse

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


def by_card(cookie):
    return {b['card']: b for b in bills(cookie)['bills']}


def act(cookie, **b):
    return call('/api/ledger/cards', b, cookie)


def bills(cookie):
    code, d = call('/api/ledger/cards', cookie=cookie)
    assert code == 200, d
    return d['bills']


def act(cookie, **b):
    return call('/api/ledger/cards', b, cookie)


def hook_key(user):
    return ledger.create_hook_key({'id': uid[user]})


def notice(user, amount, card, pay_on='', created=None):
    with storage._db() as conn, conn:
        conn.execute("INSERT INTO card_bill_notices(user_id, amount, card, source, raw, pay_on, created_at) VALUES(?, ?, ?, '', ?, ?, ?)",
                     (uid[user], amount, card, f'[{card}] 결제예정금액 {amount:,}원', pay_on, created or ago(10)))


# ---- 청구서 알림 읽기 (함수만)
n = datetime(2026, 12, 21, 10)
pb = lambda t, hint='': ledger_parse.parse_bill(t, n, card_hint=hint)
assert pb('[삼성카드] 임*범님 01월 14일 결제예정금액 812,300원') == {'amount': 812300, 'card': '삼성카드', 'pay_on': '2027-01-14'}
assert pb('[현대카드] 1월 청구금액 435,000원 결제일 1/15') == {'amount': 435000, 'card': '현대카드', 'pay_on': '2027-01-15'}
assert pb('신한카드 12월 청구서 금액 1,234,560원 결제일 2027.01.14')['pay_on'] == '2027-01-14'
assert pb('[KB국민카드] 12/15(월) 결제 예정 금액 330,100원입니다')['pay_on'] == '2026-12-15'
assert pb('하나카드 결제하실 금액 214,800원 (1/25 출금 예정)') == {'amount': 214800, 'card': '하나카드', 'pay_on': '2027-01-25'}
assert pb('롯데카드 이용대금명세서 청구금액 99,000원') == {'amount': 99000, 'card': '롯데카드', 'pay_on': ''}
assert pb('(결제예정) 99,000원', hint='롯데카드')['card'] == '롯데카드'          # 글에 카드 이름이 없으면 보낸 카드사 앱 이름
assert pb('[삼성카드] 결제대금 812,300원 출금완료') is None                        # 이미 빠진 것
assert pb('삼성카드 승인 임*범 12,000원 일시불 스타벅스') is None                  # 결제 알림
assert pb('[SKT] 12월 요금 50,000원 결제예정') is None                           # 카드가 아님
assert pb('(광고) 삼성카드 결제예정 금액 할인 이벤트 10,000원') is None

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

# ---- 카드: 예전 화면처럼 칸 없이 더하면 결제일 없음 → 청구서도 없으면 카드값에 안 나옴
old = add(jieun, name='예전 카드', aliases=['예전카드'])
d = bills(jieun)
assert d['bills'] == [] and d['unset'] == 1, d

pay_day = min(28, max(1, today.day))   # 오늘이 결제일 (29~31일엔 28일이라 다음 달 결제분)
samsung = add(jieun, name='삼성 taptap', aliases=['삼성카드'], pay_day=pay_day, bank_id=kb)
hyundai = add(jieun, name='현대 M', aliases=['현대카드'], pay_day=pay_day, bank_id=kb)
hana = add(jieun, name='하나', aliases=['하나카드'], pay_day=pay_day, bank_id=sh)
assert act(jieun, action='add', name='x', aliases=['x'], pay_day=40)[0] == 400
code, r = call('/api/ledger/cards', {'action': 'add', 'name': '남의 통장 카드', 'aliases': ['y'], 'pay_day': 10, 'bank_id': kb}, minsu)
assert code == 400, r
ym = card_bills.next_month({'pay_day': pay_day}, today)

# 결제 알림이 있어도 카드값으로 세지 않음: 청구서가 없으면 금액 없음
with storage._db() as conn, conn:
    conn.execute("INSERT INTO card_payments(user_id, amount, merchant, card, raw, used_on, created_at) VALUES(?, 50000, '쿠팡', '삼성카드', '삼성카드 50,000원', ?, ?)",
                 (uid['지은'], today.isoformat(), ago(60)))
by = by_card(jieun)
assert by[samsung]['amount'] is None and by[samsung]['notice'] is None and by[samsung]['month'] == ym, by[samsung]
assert by[samsung]['pay_date'] == f'{ym}-{pay_day:02d}'

# ---- 연결 주소로 받은 청구서 알림: 대기함에 안 들어가고 그 카드의 이번 결제분 금액
key = hook_key('지은')
with storage._db() as conn:
    before = conn.execute("SELECT COUNT(*) FROM ledger_inbox WHERE user_id = ?", (uid['지은'],)).fetchone()[0]
pay_on = f'{ym}-{pay_day:02d}'
text = f'[삼성카드] 임*범님 {int(ym[5:])}월 {pay_day}일 결제예정금액 812,300원'
assert ledger.receive_hook_detail(key, text)[0] == 'bill'
assert ledger.receive_hook_detail(key, text)[0] == 'duplicate'
with storage._db() as conn:
    assert conn.execute("SELECT COUNT(*) FROM ledger_inbox WHERE user_id = ?", (uid['지은'],)).fetchone()[0] == before
    assert conn.execute("SELECT pay_on FROM card_bill_notices WHERE user_id = ?", (uid['지은'],)).fetchone()[0] == pay_on
by = by_card(jieun)
assert by[samsung]['amount'] == 812300 and by[samsung]['notice']['amount'] == 812300, by[samsung]
assert by[hyundai]['amount'] is None and by[hyundai]['bank_id'] == kb
assert old not in by

# 결제일이 안 적힌 청구서: 알림이 온 날 다음 결제일의 달로. 더 최근 청구서가 이김
notice('지은', 430000, '현대카드', created=ago(120))
notice('지은', 435000, '현대카드', created=ago(5))
notice('지은', 999999, '현대카드', pay_on=f'{cards._shift_month(ym, -1)}-{pay_day:02d}', created=ago(1))   # 지난 결제분은 안 씀
assert by_card(jieun)[hyundai]['amount'] == 435000
# 글의 결제일이 카드 결제일과 다르면 글의 날짜
notice('지은', 214800, '하나카드', pay_on=f'{ym}-{min(28, pay_day + 1) if pay_day < 28 else 28:02d}')
hb = by_card(jieun)[hana]
assert hb['amount'] == 214800 and hb['pay_date'] == f'{ym}-{min(28, pay_day + 1) if pay_day < 28 else 28:02d}' and hb['bank_id'] == sh, hb
# 카드에 안 붙은 청구서는 따로 셈
notice('지은', 10000, '우리카드')
assert bills(jieun)['loose'] == 1

# ---- 청구 금액 직접 넣기 (청구서 알림보다 먼저)
assert act(jieun, action='bill', id=samsung, month=ym, amount=811000)[0] == 200
sb = by_card(jieun)[samsung]
assert (sb['amount'], sb['manual'], sb['notice']['amount']) == (811000, 811000, 812300), sb
assert act(minsu, action='bill', id=samsung, month=ym, amount=1)[0] == 400
assert act(jieun, action='bill', id=samsung, month='2026-13', amount=1)[0] == 400
assert act(jieun, action='bill', id=samsung, month=ym, amount=-1)[0] == 400
assert act(jieun, action='bill', id=samsung, month=ym, amount=None)[0] == 200
assert by_card(jieun)[samsung]['amount'] == 812300

# ---- 결제일 없는 카드: 글에 적힌 결제일이 오늘 뒤면 그 결제분으로
lotte = add(jieun, name='롯데', aliases=['롯데카드'], bank_id=kb)
assert lotte not in by_card(jieun)
later = date.fromordinal(today.toordinal() + 10).isoformat()
notice('지은', 77000, '롯데카드', pay_on=later)
lb = by_card(jieun)[lotte]
assert (lb['amount'], lb['pay_date'], lb['month']) == (77000, later, later[:7]), lb

# ---- 예전 화면으로 고쳐도 (pay_day 칸 없음) 결제 설정은 그대로
code, r = call('/api/ledger/cards', {'action': 'edit', 'id': hana, 'name': '하나 원큐', 'aliases': ['하나카드'], 'basis': 'prev', 'mode': 'amount'}, jieun)
assert code == 200, r
hb = by_card(jieun)[hana]
assert hb['name'] == '하나 원큐' and hb['bank_id'] == sh and hb['amount'] == 214800

# ---- 통장을 지우면 그 통장 카드는 '안 정함'
assert act(jieun, action='bank_delete', id=sh)[0] == 200
assert by_card(jieun)[hana]['bank_id'] is None
assert [b['name'] for b in bills(jieun)['banks']] == ['국민 생활비 통장']
assert act(jieun, action='bank_delete', id=sh)[0] == 400

# ---- 남은 청구서·결제는 다른 사람에게 안 보임
assert bills(minsu)['bills'] == [] and bills(minsu)['loose'] == 0
code, st = call('/api/ledger/cards', cookie=jieun)
c = next(c for c in st['cards'] if c['id'] == samsung)
assert (c['pay_day'], c['bank_id']) == (pay_day, kb), c

# ---- 지난 알림에서 청구서 고르기
with storage._db() as conn, conn:
    conn.execute("INSERT INTO ledger_unread(user_id, raw, source, created_at) VALUES(?, '[현대카드] 이번 달 결제예정금액 440,000원', '현대카드', ?)", (uid['지은'], ago(600)))
    conn.execute("INSERT INTO ledger_unread(user_id, raw, source, created_at) VALUES(?, '[현대카드] 혜택 안내 최대 10,000원 할인', '현대카드', ?)", (uid['지은'], ago(300)))
    conn.execute("INSERT INTO ledger_unread(user_id, raw, source, created_at) VALUES(?, '[신한카드] 결제예정금액 1,000원', '신한카드', ?)", (uid['지은'], ago(300)))
    conn.execute("INSERT INTO ledger_unread(user_id, raw, source, created_at) VALUES(?, '[현대카드] 오래된 결제예정금액 1원', '', ?)", (uid['지은'], '2000-01-01 00:00:00'))
    conn.execute("INSERT INTO card_payments(user_id, amount, merchant, card, raw, used_on, created_at) VALUES(?, 450000, '청구금액', '현대카드', '현대카드 청구금액 450,000원', ?, ?)",
                 (uid['지은'], today.isoformat(), ago(200)))
    unread_id = conn.execute("SELECT id FROM ledger_unread WHERE raw LIKE '%440,000%'").fetchone()[0]
    ad_id = conn.execute("SELECT id FROM ledger_unread WHERE raw LIKE '%혜택 안내%'").fetchone()[0]
code, r = act(jieun, action='bill_candidates', id=hyundai)
assert code == 200, r
texts = [i['text'] for i in r['items']]
assert all('현대카드' in t for t in texts) and not any('오래된' in t for t in texts), texts
assert [i['bill_like'] for i in r['items']][:3] == [True, True, True] and r['items'][-1]['bill_like'] is False, r['items']
it = next(i for i in r['items'] if i['ref'] == unread_id and i['kind'] == 'unread')
assert it['amount'] == 440000 and r['bill']['card'] == hyundai
code, r2 = act(jieun, action='bill_candidates', id=hyundai, all=True)
assert any('신한카드' in i['text'] for i in r2['items'])
assert act(minsu, action='bill_candidates', id=hyundai)[0] == 400
# 고르면 그 금액이 이번 결제분 (같은 결제분의 청구서 알림보다 먼저)
code, r = act(jieun, action='bill_pick', id=hyundai, kind='unread', ref=unread_id)
assert code == 200 and r['amount'] == 440000 and r['month'] == ym, r
hb = by_card(jieun)[hyundai]
assert hb['amount'] == 440000 and hb['notice']['picked'] is True, hb
# 다시 고르면 바꿈 (하나만), 금액을 넣어 고를 수도
assert act(jieun, action='bill_pick', id=hyundai, kind='unread', ref=ad_id)[0] == 200
assert by_card(jieun)[hyundai]['amount'] == 10000
assert act(jieun, action='bill_pick', id=hyundai, kind='unread', ref=ad_id, amount=436000)[0] == 200
assert by_card(jieun)[hyundai]['amount'] == 436000
with storage._db() as conn:
    assert conn.execute("SELECT COUNT(*) FROM card_bill_notices WHERE picked = 1").fetchone()[0] == 1
pay_ref = next(i['ref'] for i in act(jieun, action='bill_candidates', id=hyundai)[1]['items'] if i['kind'] == 'pay')
assert act(jieun, action='bill_pick', id=hyundai, kind='pay', ref=pay_ref)[0] == 200
assert by_card(jieun)[hyundai]['amount'] == 450000
assert act(minsu, action='bill_pick', id=hyundai, kind='pay', ref=pay_ref)[0] == 400       # 남의 카드
assert act(jieun, action='bill_pick', id=hyundai, kind='nope', ref=1)[0] == 400
assert act(jieun, action='bill_pick', id=hyundai, kind='unread', ref=999999)[0] == 400
# 다른 카드 이름이 든 알림도 '모든 알림'에서 골라 이 카드로
other = next(i for i in r2['items'] if '신한카드' in i['text'])
assert act(jieun, action='bill_pick', id=samsung, kind=other['kind'], ref=other['ref'])[0] == 200
assert by_card(jieun)[samsung]['amount'] == 1000 and by_card(jieun)[hyundai]['amount'] == 450000
assert bills(jieun)['loose'] == 1          # 고른 것은 '카드 이름이 안 맞는 청구서'로 세지 않음 (우리카드 하나만)
# 고르기 취소: 청구서 알림대로
assert act(jieun, action='bill_unpick', id=hyundai)[0] == 200
assert by_card(jieun)[hyundai]['amount'] == 435000 and by_card(jieun)[hyundai]['notice']['picked'] is False
assert act(jieun, action='bill_unpick', id=samsung)[0] == 200
assert by_card(jieun)[samsung]['amount'] == 812300
with storage._db() as conn:
    assert conn.execute("SELECT COUNT(*) FROM ledger_unread WHERE id = ?", (unread_id,)).fetchone()[0] == 1   # 원래 알림은 그대로
print('OK 통장별 카드값 (청구서 알림)')
