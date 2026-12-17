"""카드 실적 구간과 혜택 함께 (cards._goals·summary·goal_note) · 받은 할인 직접 넣기 (cards.set_manual discounts, card_benefit_manual):
한 카드에 구간과 혜택을 함께 두면 목표는 둘을 모은 것이고 요약에 둘 다, 혜택마다 받은 할인을 넣으면 넣은 금액 + 넣은 뒤 결제로 어림한 할인
(한도까지, 고정 할인은 넣기 전 결제가 없을 때만), 할인만 고쳐도 쓴 금액은 그대로, 지우면 알림대로, 틀린 값·남의 카드는 거절,
카드를 지우면 함께 지움, 예전 카드의 안 쓰던 쪽 구간·혜택은 한 번 비움"""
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


def mode_of(card_id):
    with storage._db() as conn:
        return conn.execute("SELECT mode FROM cards WHERE id = ?", (card_id,)).fetchone()[0]


STAR = {'name': '스타벅스 50%', 'icon': '☕', 'min': 300000, 'shops': ['스타벅스'], 'rate': 50, 'limit': 10000}
TEL = {'name': '통신비 할인', 'icon': '📱', 'min': 500000, 'shops': [], 'fixed': 5000}
SKT = {'name': 'SKT 5천원', 'min': 0, 'shops': ['SKT'], 'fixed': 5000}
GS = {'name': '편의점 1천원', 'min': 0, 'shops': ['GS25'], 'fixed': 1000}
samsung = add(jieun, name='삼성 taptap', aliases=['삼성카드'], mode='benefit',     # 예전 앱이 보내는 mode도 받음
              tiers=[{'amount': 300000, 'note': '커피 30%'}, {'amount': 500000, 'note': '통신비'}], benefits=[STAR, TEL, SKT, GS])
day = today.isoformat()
put('지은', day, 300000, '삼성카드', '쿠팡')
put('지은', day, 12400, '삼성카드', '스타벅스 강남')
put('지은', day, 30000, '삼성카드', 'SKT 요금')

# ---- 한 카드에 실적 구간과 혜택을 함께: 목표는 둘을 모은 것, 요약에 구간과 혜택 모두
c = card(jieun, samsung)
s = c['summary']
assert mode_of(samsung) == 'amount' and len(c['tiers']) == 2 and len(c['benefits']) == 4, c
assert s['perf'] == 342400 and s['goals'] == [300000, 500000] and s['reached'] == [300000] and s['next'] == 500000 and s['left'] == 157600, s
assert [(t['amount'], t['met'], t['active']) for t in s['tiers']] == [(300000, True, True), (500000, False, False)], s['tiers']
b = ben(c, '스타벅스 50%')
assert (b['active'], b['discount'], b['alert_discount'], b['hits'], b['manual']) == (True, 6200, 6200, 1, None), b
b = ben(c, '통신비 할인')
assert (b['met'], b['left'], b['discount']) == (False, 157600, 0), b
assert ben(c, 'SKT 5천원')['discount'] == 5000
with storage._db() as conn:
    raw = next(x for x in cards._cards(conn, uid['지은']) if x['id'] == samsung)
# 그 실적에 혜택이 있으면 혜택 이름만 (구간 메모와 겹쳐 두 번 나오지 않게), 혜택이 없으면 구간 메모
assert cards.goal_note(raw, 300000) == '스타벅스 50%' and cards.goal_note(raw, 500000) == '통신비 할인'
assert cards.goal_benefits(raw, 500000) == ['통신비 할인'] and cards.goal_benefits(raw, 400000) == []
raw2 = dict(raw, benefits=[])
assert cards.goal_benefits(raw2, 300000) == ['커피 30%'] and cards.goal_note(raw2, 500000) == '통신비'
# 혜택마다 필요한 실적이 구간과 달라도 목표에 들어감
lotte = add(jieun, name='롯데 LOCA', aliases=['롯데카드'], tiers=[{'amount': 300000, 'note': ''}],
            benefits=[{'name': '배달 10%', 'min': 200000, 'shops': ['배민'], 'rate': 10}])
assert card(jieun, lotte)['summary']['goals'] == [200000, 300000]
# 혜택만 넣은 카드는 예전처럼 mode 'benefit'으로 남김 (구간 없음)
hana = add(jieun, name='하나 원더', aliases=['하나카드'], benefits=[{'name': '통신비', 'min': 300000, 'fixed': 10000}])
assert mode_of(hana) == 'benefit' and card(jieun, hana)['summary']['tiers'] == []
# 같은 이름의 혜택·틀린 mode는 거절
code, r = call('/api/ledger/cards', {'action': 'add', 'name': 'x', 'aliases': ['x'], 'benefits': [{'name': 'a'}, {'name': 'a'}]}, jieun)
assert code == 400 and '같은 이름' in r['message'], r
assert call('/api/ledger/cards', {'action': 'add', 'name': 'x', 'aliases': ['x'], 'mode': 'zzz'}, jieun)[0] == 400

# ---- 받은 할인 직접 넣기: 넣은 금액 + 넣은 뒤 결제로 어림한 할인 (한도까지), 쓴 금액은 그대로
code, r = manual(jieun, samsung, discounts={'스타벅스 50%': 8500, 'SKT 5천원': 5000, '편의점 1천원': 0})
assert code == 200, r
c = card(jieun, samsung)
b = ben(c, '스타벅스 50%')
assert (b['discount'], b['manual']['amount'], b['alert_discount'], c['summary']['manual'], c['summary']['perf']) == (8500, 8500, 6200, None, 342400), b
set_at('card_benefit_manual', samsung, 30)
put('지은', day, 2000, '삼성카드', '스타벅스 역삼', ago(1))      # 넣은 뒤: 50% = 1,000
put('지은', day, 9000, '삼성카드', 'SKT 요금', ago(1))           # 넣기 전에 SKT 결제가 있어 고정 할인을 또 더하지 않음
put('지은', day, 3000, '삼성카드', 'GS25 역삼', ago(1))          # 넣기 전 결제가 없어 고정 할인 1,000을 더함
c = card(jieun, samsung)
assert (ben(c, '스타벅스 50%')['discount'], ben(c, '스타벅스 50%')['hits']) == (9500, 2), ben(c, '스타벅스 50%')
assert ben(c, 'SKT 5천원')['discount'] == 5000 and ben(c, '편의점 1천원')['discount'] == 1000
put('지은', day, 4000, '삼성카드', '스타벅스 선릉', ago(1))      # 2,000 더 → 11,500이지만 한도 10,000
assert ben(card(jieun, samsung), '스타벅스 50%')['discount'] == 10000
# 실적이 모자라 아직 못 받는 혜택도 넣은 할인은 보임 (알림으로 어림한 값은 0)
assert manual(jieun, samsung, discounts={'통신비 할인': 5000})[0] == 200
b = ben(card(jieun, samsung), '통신비 할인')
assert (b['active'], b['discount'], b['alert_discount']) == (False, 5000, 0), b

# ---- 쓴 금액과 함께 넣기, 할인만 고치면 쓴 금액(넣은 때)은 그대로
assert manual(jieun, samsung, amount=400000, discounts={'스타벅스 50%': 9000})[0] == 200
with storage._db() as conn:
    amount_at = conn.execute("SELECT set_at FROM card_manual WHERE card_id = ?", (samsung,)).fetchone()[0]
c = card(jieun, samsung)
assert c['summary']['manual']['amount'] == 400000 and c['summary']['perf'] == 400000 and ben(c, '스타벅스 50%')['discount'] == 9000, c['summary']
with storage._db() as conn, conn:
    conn.execute("UPDATE card_manual SET set_at = ? WHERE card_id = ?", (ago(10), samsung))
    amount_at = conn.execute("SELECT set_at FROM card_manual WHERE card_id = ?", (samsung,)).fetchone()[0]
assert manual(jieun, samsung, discounts={'스타벅스 50%': 9500})[0] == 200
with storage._db() as conn:
    assert conn.execute("SELECT amount, set_at FROM card_manual WHERE card_id = ?", (samsung,)).fetchone()[:] == (400000, amount_at)

# ---- 지우면 알림으로 어림한 값으로 (쓴 금액은 그대로), 지금 설정에 없는 이름도 지울 수 있음
assert manual(jieun, samsung, discounts={'스타벅스 50%': None, '예전 혜택 이름': None})[0] == 200
c = card(jieun, samsung)
b = ben(c, '스타벅스 50%')
assert b['manual'] is None and b['discount'] == b['alert_discount'] == 9200 and c['summary']['manual']['amount'] == 400000, b
# 쓴 금액과 할인을 한 번에 지우기 ('알림으로 되돌리기')
assert manual(jieun, samsung, amount=None, discounts={'SKT 5천원': None, '편의점 1천원': None, '통신비 할인': None})[0] == 200
c = card(jieun, samsung)
assert c['summary']['manual'] is None and not any(b['manual'] for b in c['summary']['benefits']), c['summary']

# ---- 지난달 할인은 지난달에만
assert manual(jieun, samsung, prev_month, discounts={'스타벅스 50%': 3000})[0] == 200
assert ben(card(jieun, samsung, prev_month), '스타벅스 50%')['discount'] == 3000
assert ben(card(jieun, samsung), '스타벅스 50%')['manual'] is None

# ---- 틀린 요청은 거절
for bad in ({'discounts': {'없는 혜택': 1000}}, {'discounts': {'스타벅스 50%': -1}}, {'discounts': {'스타벅스 50%': '1000'}},
            {'discounts': ['스타벅스 50%']}, {'discounts': {}}, {}):
    code, r = manual(jieun, samsung, **bad)
    assert code == 400, (bad, r)
assert manual(minsu, samsung, discounts={'스타벅스 50%': 1000})[0] == 400
assert manual(jieun, samsung, cards._shift_month(this_month, 2), discounts={'스타벅스 50%': 1000})[0] == 400
assert manual(jieun, samsung, amount=1000)[0] == 200 and manual(jieun, samsung, amount=None)[0] == 200   # 쓴 금액만은 예전 그대로

# ---- 카드를 지우면 넣은 할인도 지움
assert call('/api/ledger/cards', {'action': 'delete', 'id': samsung}, jieun)[0] == 200
with storage._db() as conn:
    assert conn.execute("SELECT COUNT(*) FROM card_benefit_manual WHERE card_id = ?", (samsung,)).fetchone()[0] == 0

# ---- 한 번만: 예전 카드에서 고르지 않은 쪽에 남아 있던 구간·혜택을 비움 (화면에 보이던 그대로)
with storage._db() as conn, conn:
    now = storage._now()
    ids = [conn.execute("""INSERT INTO cards(user_id, name, color, aliases, basis, start_day, mode, tiers, benefits, excludes, position, created_at, updated_at)
                           VALUES(?, ?, '#1D3A8A', '[]', 'prev', 1, ?, ?, ?, '[]', 9, ?, ?)""",
                        (uid['민수'], n, m, '[{"amount": 300000, "note": ""}]', '[{"name": "a", "min": 1}]', now, now)).lastrowid
           for n, m in (('예전 금액별', 'amount'), ('예전 혜택별', 'benefit'))]
    conn.execute("DELETE FROM meta WHERE key = 'card_modes_merged'")
    storage._merge_card_modes(conn)
    rows = [conn.execute("SELECT tiers, benefits FROM cards WHERE id = ?", (i,)).fetchone()[:] for i in ids]
    assert rows == [('[{"amount": 300000, "note": ""}]', '[]'), ('[]', '[{"name": "a", "min": 1}]')], rows
    conn.execute("UPDATE cards SET benefits = '[{\"name\": \"b\"}]' WHERE id = ?", (ids[0],))
    storage._merge_card_modes(conn)          # 두 번째는 그대로
    assert conn.execute("SELECT benefits FROM cards WHERE id = ?", (ids[0],)).fetchone()[0] == '[{"name": "b"}]'

srv.shutdown()
print('test_card_perf_benefit: OK')
