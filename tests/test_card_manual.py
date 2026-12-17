"""카드 사용금액 직접 넣기 (cards.set_manual, /api/ledger/cards action 'manual'): 카드·실적 기간마다 '지금까지 쓴 금액'을 넣으면
그 기간 실적은 넣은 금액 + 넣은 뒤에 들어온 결제 (넣기 전 결제는 '넣은 금액에 포함'), 다음 기간·다른 카드엔 영향 없음, 지난달도 고쳐
전월 실적에 반영, 지우면 알림대로, 홈 카드·마감 알림도 맞춘 금액으로, 남의 카드·틀린 값·아직 안 온 기간은 거절, 카드를 지우면 함께 지움"""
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


def put(user, used_on, amount, card, shop='가게', created_at=None):
    """결제를 바로 넣음 (날짜·들어온 때를 정해 두려고 대기함을 거치지 않음)"""
    with storage._db() as conn, conn:
        return conn.execute("""INSERT INTO card_payments(user_id, amount, merchant, card, source, raw, used_on, created_at)
                               VALUES(?, ?, ?, ?, '', ?, ?, ?)""",
                            (uid[user], amount, shop, card, f'{card} {amount}원 {shop}', used_on, created_at or ago(60))).lastrowid


def manual(cookie, card_id, amount, month=this_month):
    return call('/api/ledger/cards', {'action': 'manual', 'id': card_id, 'month': month, 'amount': amount}, cookie)


def back_date(card_id, minutes):
    """넣은 때를 앞당김 (그 뒤에 들어온 결제를 만들려고)"""
    with storage._db() as conn, conn:
        conn.execute("UPDATE card_manual SET set_at = ? WHERE card_id = ?", (ago(minutes), card_id))


def card(cookie, card_id, month=''):
    code, d = call('/api/ledger/cards' + (f'?month={month}' if month else ''), cookie=cookie)
    assert code == 200, d
    return next(c for c in d['cards'] if c['id'] == card_id)


samsung = add(jieun, name='삼성 taptap', aliases=['삼성카드'], excludes=['상품권'],
              tiers=[{'amount': 300000, 'note': '커피 30%'}, {'amount': 500000, 'note': '통신비'}])
shinhan = add(jieun, name='신한 딥드림', aliases=['신한카드'], tiers=[{'amount': 300000, 'note': ''}])
day = today.isoformat()
put('지은', day, 100000, '삼성카드', '쿠팡')
put('지은', day, 50000, '삼성카드', '이마트')
put('지은', day, 120000, '신한카드')

# ---- 넣기 전: 알림대로
c = card(jieun, samsung)
s = c['summary']
assert (s['perf'], s['used'], s['manual']) == (150000, 150000, None), s
assert not any(p['in_manual'] for p in c['payments'])

# ---- 지금까지 쓴 금액 412,000원: 실적은 넣은 금액 그대로, 그전 결제는 '넣은 금액에 포함'
code, r = manual(jieun, samsung, 412000)
assert code == 200, r
c = card(jieun, samsung)
s = c['summary']
assert (s['perf'], s['used'], s['count'], s['next'], s['left'], s['reached']) == (412000, 412000, 2, 500000, 88000, [300000]), s
m = s['manual']
assert (m['amount'], m['after_count'], m['after_perf'], m['alert_perf']) == (412000, 0, 0, 150000), m
assert all(p['in_manual'] for p in c['payments']) and len(c['payments']) == 2
assert card(jieun, shinhan)['summary']['perf'] == 120000            # 다른 카드는 그대로

# ---- 넣은 뒤에 들어온 결제는 더함 (실적에서 뺄 가게·취소 규칙도 그대로)
back_date(samsung, 30)
late = put('지은', day, 35000, '삼성카드', '스타벅스', created_at=ago(5))
put('지은', day, 30000, '삼성카드', '컬쳐랜드 상품권', created_at=ago(4))
old = put('지은', day, 9000, '삼성카드', 'GS25', created_at=ago(40))   # 넣기 전에 들어온 알림 → 넣은 금액에 포함
c = card(jieun, samsung)
s = c['summary']
assert (s['perf'], s['used'], s['excluded'], s['left']) == (447000, 477000, 30000, 53000), s
assert (s['manual']['after_count'], s['manual']['after_perf'], s['manual']['alert_perf']) == (2, 35000, 194000), s['manual']
flags = {p['id']: p['in_manual'] for p in c['payments']}
assert flags[late] is False and flags[old] is True, flags

# ---- 넣기 전 결제를 다른 카드로 옮기면 그 카드엔 더해지지만, 이 카드 실적은 그대로 (넣은 금액에 이미 들어 있어서)
assert call('/api/ledger/cards', {'action': 'assign', 'pay': old, 'card': shinhan}, jieun)[0] == 200
assert card(jieun, samsung)['summary']['perf'] == 447000 and card(jieun, shinhan)['summary']['perf'] == 129000
# 넣은 뒤 결제를 빼면 바로 빠짐
assert call('/api/ledger/cards', {'action': 'exclude', 'pay': late, 'excluded': True}, jieun)[0] == 200
assert card(jieun, samsung)['summary']['perf'] == 412000
assert call('/api/ledger/cards', {'action': 'exclude', 'pay': late, 'excluded': None}, jieun)[0] == 200

# ---- 다시 넣으면 넣은 때가 지금으로 바뀌어 그때까지의 결제는 모두 포함
assert manual(jieun, samsung, 480000)[0] == 200
s = card(jieun, samsung)['summary']
assert (s['perf'], s['manual']['after_count'], s['left']) == (480000, 0, 20000), s

# ---- 홈 카드 · 마감 알림도 맞춘 금액으로
h = next(x for x in cards.home({'id': uid['지은']})['cards'] if x['id'] == samsung)
assert (h['perf'], h['left']) == (480000, 20000), h
with storage._db() as conn:
    cur = dict((c['id'], s) for c, s in cards._current(cards._cards(conn, uid['지은']), cards._pays(conn, uid['지은']), today))
assert cur[samsung]['perf'] == 480000

# ---- 결제 알림의 실적 한 줄 (notice_line)도 맞춘 금액에서 이어짐
with storage._db() as conn, conn:
    inbox = conn.execute("""INSERT INTO ledger_inbox(user_id, raw, amount, merchant, card, used_on, used_time, is_cancel, created_at)
                            VALUES(?, '[삼성카드] 12,000원 김밥', 12000, '김밥', '삼성카드', ?, '', 0, ?)""",
                         (uid['지은'], day, storage._now())).lastrowid
    cards.sync_user(conn, uid['지은'])
    conn.execute("UPDATE card_payments SET created_at = ? WHERE inbox_id = ?", ('2999-01-01 00:00:00', inbox))  # 넣은 뒤에 들어온 것으로
line = cards.notice_line(uid['지은'], inbox)
assert line['line'] == '삼성 taptap · 이번 달 492,000원 — 50만까지 8,000원', line

# ---- 지난달도 넣을 수 있고, 전월 실적(지금 받는 혜택)에 반영
assert manual(jieun, samsung, 320000, prev_month)[0] == 200
s = card(jieun, samsung)['summary']
assert s['prev_perf'] == 320000 and [t['active'] for t in s['tiers']] == [True, False], s
p = card(jieun, samsung, prev_month)['summary']
assert (p['perf'], p['manual']['amount']) == (320000, 320000), p
# 이번 달 값은 그대로 (기간마다 따로)
assert card(jieun, samsung)['summary']['manual']['amount'] == 480000

# ---- 지우면 알림대로 (그 기간만)
assert manual(jieun, samsung, None)[0] == 200
s = card(jieun, samsung)['summary']
assert s['manual'] is None and s['perf'] == 35000 + 50000 + 100000 + 12000 and s['prev_perf'] == 320000, s

# ---- 거절: 남의 카드, 틀린 금액·달, 아직 시작하지 않은 기간, 로그인 없음
assert manual(minsu, samsung, 1000)[0] == 400
for bad in (-1, '1000', 1.5, True, 10 ** 10):
    assert manual(jieun, samsung, bad)[0] == 400, bad
for bad in ('2026-13', '202612', None, 202612):
    assert manual(jieun, samsung, 1000, bad)[0] == 400, bad
code, r = manual(jieun, samsung, 1000, cards._shift_month(this_month, 2))
assert code == 400 and '시작하지 않은' in r['message'], r
assert call('/api/ledger/cards', {'action': 'manual', 'id': samsung, 'month': this_month, 'amount': 1}, '')[0] == 401
assert manual(jieun, 999999, 1000)[0] == 400

# ---- 시작일이 15일인 카드: 오늘이 든 기간의 달로 넣음
hyundai = add(jieun, name='현대 ZERO', aliases=['현대카드'], start_day=15, tiers=[{'amount': 300000, 'note': ''}])
hm = card(jieun, hyundai)['summary']['month']
assert manual(jieun, hyundai, 77000, hm)[0] == 200
s = card(jieun, hyundai)['summary']
assert s['perf'] == 77000 and s['start'] == cards.period({'start_day': 15}, hm)[0].isoformat(), s

# ---- 카드를 지우면 넣은 금액도 지움
assert call('/api/ledger/cards', {'action': 'delete', 'id': hyundai}, jieun)[0] == 200
with storage._db() as conn:
    assert conn.execute("SELECT COUNT(*) FROM card_manual WHERE card_id = ?", (hyundai,)).fetchone()[0] == 0

srv.shutdown()
print('test_card_manual: OK')
