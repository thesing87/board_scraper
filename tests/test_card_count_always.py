"""전월 실적을 못 채워도 혜택 세기 (cards.count_always)와 홈의 혜택 한도 (cards.home benefits):
끄면 지난달 실적이 모자란 혜택은 실적 부족, 켜면 이번 달 할인·남은 한도를 셈 (실적·목표는 그대로), 이번 달 실적 카드에는 안 먹음,
칸이 없는 요청(예전 화면)은 저장된 값 그대로, 한도가 없거나 할인을 셀 수 없는 혜택은 홈에 안 나옴, 예전 DB에는 칸을 더함"""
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



STAR = {'name': '스타벅스', 'min': 300000, 'shops': ['스타벅스'], 'rate': 50, 'limit': 10000}
MART = {'name': '이마트', 'min': 300000, 'shops': ['이마트'], 'rate': 10, 'limit': 5000}
FREE = {'name': '한도 없음', 'min': 300000, 'shops': ['쿠팡'], 'rate': 5}
NOTE = {'name': '적어만 둔 혜택', 'min': 300000, 'shops': [], 'limit': 5000}
base = dict(name='현대', aliases=['현대카드'], basis='prev', tiers=[{'amount': 300000, 'note': ''}], benefits=[STAR, MART, FREE, NOTE])


def edit(card_id, **b):
    code, r = call('/api/ledger/cards', {'action': 'edit', 'id': card_id, **base, **b}, jieun)
    assert code == 200, r


def home(card_id):
    h = next(c for c in cards.home({'id': uid['지은']})['cards'] if c['id'] == card_id)
    return h, {b['name']: b for b in h['benefits']}


cid = add(jieun, **base)
day = today.isoformat()
put('지은', day, 12400, '현대카드', '스타벅스 강남')
put('지은', day, 80000, '현대카드', '이마트')

# ---- 처음에는 꺼짐: 지난달 실적이 모자라 실적 부족
assert card(jieun, cid)['count_always'] is False
h, b = home(cid)
assert list(b) == ['스타벅스', '이마트'] and not b['스타벅스']['active'] and b['스타벅스']['discount'] == 0, h
# ---- 켜면 이번 달 할인을 셈, 실적·목표는 그대로
edit(cid, count_always=True)
c = card(jieun, cid)
assert c['count_always'] is True and ben(c, '스타벅스')['discount'] == 6200 and not ben(c, '스타벅스')['met'], c
h2, b = home(cid)
assert b['스타벅스'] == {'name': '스타벅스', 'limit': 10000, 'used': 6200, 'discount': 6200, 'left': 3800, 'spend': False, 'after_rate': 0, 'after_discount': 0, 'active': True}, b
assert b['이마트']['discount'] == 5000 and b['이마트']['left'] == 0, b    # 한도까지
assert {k: h[k] for k in ('perf', 'next', 'left')} == {k: h2[k] for k in ('perf', 'next', 'left')}
# ---- 예전 화면처럼 칸이 없으면 그대로, 끄면 꺼짐
edit(cid)
assert card(jieun, cid)['count_always'] is True
edit(cid, count_always=False)
assert card(jieun, cid)['count_always'] is False and not home(cid)[1]['스타벅스']['active']
# ---- 이번 달 실적 카드에는 안 먹음
edit(cid, count_always=True, basis='this')
assert not home(cid)[1]['스타벅스']['active']
# ---- 지난달 실적을 채웠으면 꺼도 셈
edit(cid, count_always=False)
put('지은', f'{prev_month}-15', 300000, '현대카드', '가전')
assert home(cid)[1]['스타벅스']['discount'] == 6200
# ---- 예전 DB: 칸이 없으면 더하고 카드는 그대로
with storage._db() as conn, conn:
    conn.execute('ALTER TABLE cards DROP COLUMN count_always')
    storage._add_missing_columns(conn)
c = card(jieun, cid)
assert c['count_always'] is False and c['name'] == '현대'
print('전월 실적 없이 혜택 세기·홈 혜택 한도 OK')
srv.shutdown()
