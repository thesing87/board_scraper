"""혜택 한도를 다 쓴 뒤의 혜택 가게 결제는 실적으로 (cards._over_limit_ids):
실적 제외 가게(excludes)나 '혜택 가게 결제는 실적에서 빼기'(skip_benefit)로 빠지는 결제도, 맞는 혜택의 월 한도를 그 결제 전에 다 채웠으면 실적에 셈.
한도는 받은 할인 직접 넣기 + 할인 알림 + 어림을 결제 순서대로 쌓음. 한도를 넘기는 결제·한도가 없는 혜택·실적이 모자란 혜택·직접 뺀 결제는 그대로 뺌.
결제 목록에는 '한도 다 써서 실적' (over_limit)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import tempfile, threading, socket, json, urllib.request, urllib.error
from datetime import date, datetime, timedelta
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', ADMIN_PASSWORD='Secr3t!', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, ledger, cards, duty_push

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
for name in ('지은',):
    ledger.signup(name, 'pw1234')
    ledger.approve(next(p['id'] for p in ledger.people()['pending'] if p['name'] == name))
jieun = login('지은', 'pw1234')
uid = {n: next(p['id'] for p in ledger.people()['members'] if p['name'] == n) for n in ('지은',)}
today = date.today()
this_month = today.strftime('%Y-%m')
prev_month = cards._shift_month(this_month, -1)
ago = lambda minutes: (datetime.now() - timedelta(minutes=minutes)).strftime('%Y-%m-%d %H:%M:%S')


def add(cookie, **b):
    code, r = call('/api/ledger/cards', {'action': 'add', 'basis': 'this', **b}, cookie)
    assert code == 200, r
    return r['id']


def put(user, used_on, amount, card, shop='가게', created_at=None):
    """결제를 바로 넣음 (날짜·들어온 때를 정해 두려고 대기함을 거치지 않음)"""
    with storage._db() as conn, conn:
        return conn.execute("""INSERT INTO card_payments(user_id, amount, merchant, card, source, raw, used_on, created_at)
                               VALUES(?, ?, ?, ?, '', ?, ?, ?)""",
                            (uid[user], amount, shop, card, f'{card} {amount}원 {shop}', used_on, created_at or ago(60))).lastrowid


def manual(cookie, card_id, month=this_month, **b):
    return call('/api/ledger/cards', {'action': 'manual', 'id': card_id, 'month': month, **b}, cookie)


def set_at(table, card_id, minutes):
    """넣은 때를 앞당김 (그 뒤에 들어온 결제를 만들려고)"""
    with storage._db() as conn, conn:
        conn.execute(f"UPDATE {table} SET set_at = ? WHERE card_id = ?", (ago(minutes), card_id))


def card(cookie, card_id, month=''):
    code, d = call('/api/ledger/cards' + (f'?month={month}' if month else ''), cookie=cookie)
    assert code == 200, d
    return next(c for c in d['cards'] if c['id'] == card_id)




def ben(c, name):
    return next(b for b in c['summary']['benefits'] if b['name'] == name)


def ids(c):
    return {p['id']: p for p in c['payments']}


# 삼성카드 알림 그대로 (12/12 14:12 스타벅스_주문 3,600원) — 가게 이름에 '_주문'이 붙어도 '스타벅스' 혜택에 맞음
from ledger_parse import parse
assert parse('삼성1655승인 임*범\n3,600원 일시불\n12/12 14:12 스타벅스_주문\n누적3,260,189원', datetime(2026, 12, 12, 14, 13))['merchant'] == '스타벅스_주문'

STAR = {'name': '스타벅스 30%', 'min': 0, 'shops': ['스타벅스'], 'rate': 30, 'limit': 3000}
day = today.isoformat() if today.day >= 1 else ''

# ==== 실적 제외 가게 + 한도 3,000원: 5,000원(1,500) · 5,000원(→3,000 채움) 뒤 3,600원은 실적
c1 = add(jieun, name='삼성', aliases=['삼성카드'], start_day=1, benefits=[STAR], excludes=['스타벅스'])
a = put('지은', day, 5000, '삼성카드', '스타벅스_주문', ago(50))
b = put('지은', day, 5000, '삼성카드', '스타벅스_주문', ago(40))
x = put('지은', day, 3600, '삼성카드', '스타벅스_주문', ago(30))
with storage._db() as conn, conn:   # 같은 날 시간 순서
    for pid, t in ((a, '09:00'), (b, '10:00'), (x, '14:12')):
        conn.execute("UPDATE card_payments SET used_time = ? WHERE id = ?", (t, pid))
c = card(jieun, c1)
assert c['summary']['perf'] == 3600 and c['summary']['excluded'] == 10000, c['summary']
p = ids(c)
assert p[x]['over_limit'] and not p[x]['auto_excluded'], p[x]
assert p[a]['auto_excluded'] and not p[a]['over_limit'] and p[b]['auto_excluded']
assert ben(c, '스타벅스 30%')['discount'] == 3000

# 한도를 넘기는 결제(할인을 조금이라도 받음)는 그대로 뺌: 한도 4,000이면 두 번째 5,000원 결제가 넘김(1,500→3,000), 3,600원은 남은 1,000을 받음 → 실적 0
call('/api/ledger/cards', {'action': 'edit', 'id': c1, **{k: c[k] for k in ('name', 'color', 'aliases', 'basis', 'start_day', 'tiers', 'excludes',
                                                                          'minus_cancel', 'skip_benefit', 'count_always')},
                           'benefits': [{**STAR, 'limit': 4000}]}, jieun)
c = card(jieun, c1)
assert c['summary']['perf'] == 0 and not ids(c)[x]['over_limit'], c['summary']

# 한도가 없는 혜택은 늘 뺌
call('/api/ledger/cards', {'action': 'edit', 'id': c1, **{k: c[k] for k in ('name', 'color', 'aliases', 'basis', 'start_day', 'tiers', 'excludes',
                                                                          'minus_cancel', 'skip_benefit', 'count_always')},
                           'benefits': [{**STAR, 'limit': 0}]}, jieun)
assert card(jieun, c1)['summary']['perf'] == 0

# ==== 받은 할인 직접 넣기로 한도를 채웠으면 넣은 뒤의 결제는 실적 (한도 3,000, 넣은 할인 3,000)
call('/api/ledger/cards', {'action': 'edit', 'id': c1, **{k: c[k] for k in ('name', 'color', 'aliases', 'basis', 'start_day', 'tiers', 'excludes',
                                                                          'minus_cancel', 'skip_benefit', 'count_always')},
                           'benefits': [STAR]}, jieun)
code, r = manual(jieun, c1, discounts={'스타벅스 30%': 3000})
assert code == 200, r
set_at('card_benefit_manual', c1, 45)            # a는 넣기 전, b·x는 넣은 뒤
c = card(jieun, c1)
assert c['summary']['perf'] == 8600, c['summary']   # 한도가 이미 차서 b·x 둘 다 실적
assert ids(c)[b]['over_limit'] and ids(c)[x]['over_limit']

# 직접 뺀 결제는 그대로 뺌
code, r = call('/api/ledger/cards', {'action': 'exclude', 'pay': x, 'excluded': True}, jieun)
assert code == 200, r
c = card(jieun, c1)
assert c['summary']['perf'] == 5000 and not ids(c)[x]['over_limit']
call('/api/ledger/cards', {'action': 'exclude', 'pay': x, 'excluded': None}, jieun)

# ==== '혜택 가게 결제는 실적에서 빼기'(skip_benefit) + 전월 실적 카드: 지난달 실적이 모자라면 할인이 없어 그대로 뺌, 못 채워도 세기 켜면 실적
c2 = add(jieun, name='신한', aliases=['신한카드'], basis='prev', start_day=1, skip_benefit=True,
         benefits=[{**STAR, 'name': '스벅', 'min': 300000, 'limit': 1000}])
for t, amt in (('09:00', 4000), ('10:00', 3600)):
    pid = put('지은', day, amt, '신한카드', '스타벅스 강남점', ago(20))
    with storage._db() as conn, conn:
        conn.execute("UPDATE card_payments SET used_time = ? WHERE id = ?", (t, pid))
assert card(jieun, c2)['summary']['perf'] == 0
cur = card(jieun, c2)
call('/api/ledger/cards', {'action': 'edit', 'id': c2, **{k: cur[k] for k in ('name', 'color', 'aliases', 'basis', 'start_day', 'tiers', 'excludes',
                                                                            'minus_cancel', 'skip_benefit', 'benefits')}, 'count_always': True}, jieun)
assert card(jieun, c2)['summary']['perf'] == 3600, card(jieun, c2)['summary']   # 4,000원에서 1,200 → 한도 1,000 참

# 지난달 실적이 충분하면 (지난달 결제 40만) 켜지 않아도 실적
call('/api/ledger/cards', {'action': 'edit', 'id': c2, **{k: cur[k] for k in ('name', 'color', 'aliases', 'basis', 'start_day', 'tiers', 'excludes',
                                                                            'minus_cancel', 'skip_benefit', 'benefits')}, 'count_always': False}, jieun)
put('지은', f'{prev_month}-10', 400000, '신한카드', '이마트', ago(60 * 24 * 40))
assert card(jieun, c2)['summary']['perf'] == 3600

print('test_card_over_limit OK')
