"""카드 '지금 쓸 카드'와 실적 마감 알림 (cards.pick · cards.deadline_due): 아직 다음 실적을 못 채운 카드 중 마감이 가장 가까운 카드,
마감 3일 전부터 아침 9시가 지나 10만 원 이하 남은 카드를 내 휴대폰에 기간마다 한 번, 설정에서 끄기, 남의 휴대폰엔 안 감"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import tempfile, threading, socket, json, urllib.request, urllib.error
from datetime import date, datetime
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


login('임기범', 'Secr3t!')
for name in ('지은', '민수'):
    ledger.signup(name, 'pw1234')
    ledger.approve(next(p['id'] for p in ledger.people()['pending'] if p['name'] == name))
jieun, minsu = login('지은', 'pw1234'), login('민수', 'pw1234')
uid = {n: next(p['id'] for p in ledger.people()['members'] if p['name'] == n) for n in ('지은', '민수')}
tok = lambda c: c.split('=', 1)[1]


def add(cookie, **b):
    code, r = call('/api/ledger/cards', {'action': 'add', 'basis': 'prev', 'mode': 'amount', **b}, cookie)
    assert code == 200, r
    return r['id']


def put(user, used_on, amount, card, shop='가게'):
    """결제를 바로 넣음 (날짜를 정해 두려고 대기함을 거치지 않음)"""
    with storage._db() as conn, conn:
        conn.execute("""INSERT INTO card_payments(user_id, amount, merchant, card, source, raw, used_on, created_at)
                        VALUES(?, ?, ?, ?, '', ?, ?, ?)""", (uid[user], amount, shop, card, f'{card} {amount}원 {shop}', used_on, storage._now()))


# 지은: 세 카드 (2027-03 기준, 15일 시작이면 2/15~3/14)
samsung = add(jieun, name='삼성 taptap', aliases=['삼성카드'], start_day=15,
              tiers=[{'amount': 300000, 'note': '커피 30%'}, {'amount': 500000, 'note': '통신비'}])
shinhan = add(jieun, name='신한 딥드림', aliases=['신한카드'], start_day=1, tiers=[{'amount': 300000, 'note': ''}])
hyundai = add(jieun, name='현대 ZERO', aliases=['현대카드'], start_day=15, tiers=[{'amount': 300000, 'note': '주유'}])
put('지은', '2027-03-01', 462000, '삼성카드')     # 50만까지 38,000원
put('지은', '2027-03-02', 310000, '신한카드')     # 30만 채움
put('지은', '2027-03-03', 150000, '현대카드')     # 30만까지 150,000원 (마감은 같고 더 많이 남음)


def current(user, today):
    with storage._db() as conn:
        return cards._current(cards._cards(conn, uid[user]), cards._pays(conn, uid[user]), today)


# ---- 지금 쓸 카드: 못 채운 카드 중 마감이 가까운 것, 같으면 남은 금액이 적은 것. 채운 카드는 안 고름
p = cards.pick(current('지은', date(2027, 3, 11)))
assert (p['id'], p['left'], p['next'], p['days'], p['end'], p['note'], p['basis']) == (samsung, 38000, 500000, 3, '2027-03-14', '통신비', 'prev'), p
assert p['benefits'] == ['통신비'], p
# 신한(3/31 마감)만 못 채웠으면 신한, 모두 채웠으면 없음
put('지은', '2027-03-04', 200000, '삼성카드')
put('지은', '2027-03-05', 200000, '현대카드')
p = cards.pick(current('지은', date(2027, 3, 11)))
assert p is None, p        # 삼성 66.2만·현대 35만 모두 채움, 신한도 채움
# 새 기간(3/15~4/14)엔 삼성·현대 모두 30만까지 30만 원, 마감도 같아 카드 순서대로 삼성. 신한(3월)은 채움
p = cards.pick(current('지은', date(2027, 3, 21)))
assert (p['id'], p['left'], p['days'], p['note']) == (samsung, 300000, 24, '커피 30%'), p
with storage._db() as conn, conn:
    conn.execute("DELETE FROM card_payments")
put('지은', '2027-03-01', 462000, '삼성카드')
put('지은', '2027-03-03', 150000, '현대카드')
put('지은', '2027-03-02', 310000, '신한카드')
# 마감이 가까운 카드가 먼저: 신한(3/31)이 1만 원만 남아도 3/14 마감인 현대(15만 원)를 고름
with storage._db() as conn, conn:
    conn.execute("DELETE FROM card_payments WHERE card = '삼성카드'")
    conn.execute("UPDATE card_payments SET amount = 290000 WHERE card = '신한카드'")
assert cards.pick(current('지은', date(2027, 3, 11)))['id'] == hyundai
# 같은 마감이면 남은 금액이 적은 카드
put('지은', '2027-03-01', 462000, '삼성카드')
assert cards.pick(current('지은', date(2027, 3, 11)))['id'] == samsung
with storage._db() as conn, conn:
    conn.execute("UPDATE card_payments SET amount = 310000 WHERE card = '신한카드'")
assert cards.pick([]) is None

# ---- 화면(카드 탭)에는 이번 달일 때만 pick이 옴 (오늘 날짜로 셈)
code, d = call('/api/ledger/cards', cookie=jieun)
assert code == 200 and 'pick' in d and d['settings']['deadline'] is True, d
assert call(f"/api/ledger/cards?month=2020-01", cookie=jieun)[1]['pick'] is None

# ---- 마감 알림: 휴대폰이 없으면 보내지 않고 기억도 안 함
assert cards.deadline_due(datetime(2027, 3, 11, 9, 30)) == []
assert duty_push.register(tok(jieun), 'phone-jieun', True, True)
assert duty_push.register(tok(minsu), 'phone-minsu', True, True)
assert duty_push.register(tok(minsu), 'phone-minsu-off', True, False)   # 가계부 알림을 끈 휴대폰

# 아침 9시 전이면 아직, 마감 4일 전이면 아직
assert cards.deadline_due(datetime(2027, 3, 11, 8, 59)) == []
assert cards.deadline_due(datetime(2027, 3, 10, 12, 0)) == []
m = cards.deadline_due(datetime(2027, 3, 11, 9, 0))
assert len(m) == 1, m
m = m[0]
assert m['tokens'] == ['phone-jieun'] and m['channel'] == 'ledger_change' and m['data'] == {'kind': 'ledger'}, m
assert m['title'] == '💳 카드 실적 마감 3일 전' and m['body'] == '삼성 taptap · 50만까지 38,000원 남음 (3/14까지)', m   # 현대는 15만 남아 안 알림
# 같은 기간엔 한 번만
assert cards.deadline_due(datetime(2027, 3, 12, 9, 0)) == []

# ---- 두 카드가 함께면 한 알림에 (마감 가까운 것부터), 마지막 날은 '오늘 마감'
put('지은', '2027-03-05', 60000, '현대카드')       # 현대 30만까지 90,000원
m = cards.deadline_due(datetime(2027, 3, 14, 10, 0))
assert len(m) == 1 and m[0]['title'] == '💳 카드 실적 오늘 마감' and m[0]['body'] == '현대 ZERO · 30만까지 90,000원 남음 (3/14까지)', m
with storage._db() as conn, conn:
    conn.execute("DELETE FROM card_deadline_sent")
m = cards.deadline_due(datetime(2027, 3, 13, 10, 0))
assert m[0]['title'] == '💳 카드 실적 마감이 다가와요', m
assert m[0]['body'] == '삼성 taptap · D-1 · 50만까지 38,000원\n현대 ZERO · D-1 · 30만까지 90,000원', m

# ---- 다음 기간엔 다시 알림
put('지은', '2027-04-01', 280000, '신한카드')      # 신한 4월 30만까지 20,000원 (4/30 마감)
m = cards.deadline_due(datetime(2027, 4, 27, 9, 0))
assert len(m) == 1 and m[0]['body'] == '신한 딥드림 · 30만까지 20,000원 남음 (4/30까지)', m

# ---- 설정에서 끄면 안 옴 (지은만), 민수는 카드가 없어 안 옴
put('지은', '2027-05-01', 450000, '삼성카드')      # 4/15~5/14 기간: 50만까지 50,000원
assert call('/api/ledger/cards', {'action': 'settings', 'deadline': False}, jieun)[1]['settings']['deadline'] is False
assert cards.deadline_due(datetime(2027, 5, 12, 9, 0)) == []
assert call('/api/ledger/cards', {'action': 'settings', 'deadline': True}, jieun)[1]['settings']['deadline'] is True
m = cards.deadline_due(datetime(2027, 5, 12, 9, 0))
assert len(m) == 1 and m[0]['tokens'] == ['phone-jieun'] and m[0]['body'].startswith('삼성 taptap · 50만까지 50,000원'), m

# ---- 민수의 카드는 민수 휴대폰 (가계부 알림을 켠 것)에만
add(minsu, name='민수 카드', aliases=['국민카드'], start_day=1, tiers=[{'amount': 300000, 'note': ''}])
put('민수', '2027-06-02', 250000, '국민카드')
m = cards.deadline_due(datetime(2027, 6, 28, 9, 0))
assert len(m) == 1 and m[0]['tokens'] == ['phone-minsu'] and m[0]['body'] == '민수 카드 · 30만까지 50,000원 남음 (6/30까지)', m

# ---- 카드를 지우면 보낸 기록도 지워짐
call('/api/ledger/cards', {'action': 'delete', 'id': samsung}, jieun)
with storage._db() as conn:
    assert not conn.execute("SELECT 1 FROM card_deadline_sent WHERE card_id = ?", (samsung,)).fetchone()

# ---- 예전 DB (card_settings에 deadline 없음)에 컬럼을 더함 (꺼 둔 사람 없이 켜진 채로)
with storage._db() as conn, conn:
    conn.execute("DELETE FROM card_settings")
    conn.execute("ALTER TABLE card_settings DROP COLUMN deadline")
    conn.execute("INSERT INTO card_settings(user_id, line, goal, home) VALUES(?, 1, 0, 1)", (uid['지은'],))
    storage._add_missing_columns(conn)
    assert conn.execute("SELECT deadline, goal FROM card_settings").fetchone()[:] == (1, 0)
print('카드 마감 알림 OK')
