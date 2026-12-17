"""단계가 나뉜 혜택 (cards._benefit_groups)과 모든 가게 혜택 (benefits all):
할인 대상이 같거나 숫자를 뺀 이름이 같으면 한 묶음, 지난달 채운 가장 높은 단계만 shown·홈에 (못 채웠으면 가장 낮은 것,
못 채워도 세는 카드는 맨 위), 할인 가게를 비운 단계는 묶음의 가게로 셈, 모든 가게는 뺄 가게·직접 뺀 결제 말고 모두,
할인 가게에 카드 이름을 적어 둔 혜택은 한 번 '모든 가게'로"""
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



def b(name, low, limit, shops=(), **k):
    return {'name': name, 'min': low, 'limit': limit, 'shops': list(shops), 'rate': 10, **k}


# ---- 묶기
names = lambda *bs: sorted(sorted(g) for g in cards._benefit_groups(list(bs)))
assert names(b('쿠팡할인 5000', 1, 1, ['쿠팡']), b('스타벅스', 1, 1, ['스타벅스']), b('쿠팡할인 10000', 2, 1)) == [[0, 2], [1]]
assert names(b('10% 할인', 1, 1, all=True), b('전부 5%', 2, 1, all=True)) == [[0, 1]]
assert names(b('10% 할인', 1, 1, ['쿠팡']), b('20% 할인', 2, 1, ['이마트'])) == [[0], [1]]    # 가게가 다르면 이름이 같아도 따로
assert names(b('1000', 1, 1), b('2000', 2, 1)) == [[0], [1]]

base = dict(name='하나', aliases=['하나카드'], basis='prev', tiers=[], excludes=['상품권'], benefits=[
    b('10% 할인 15000원', 300000, 15000, all=True), b('10% 할인 30000원', 600000, 30000, all=True), b('10% 할인 60000원', 1000000, 60000, all=True),
    b('쿠팡할인 5000', 300000, 5000, ['쿠팡']), b('쿠팡할인 10000', 600000, 10000)])
cid = add(jieun, **base)
day = today.isoformat()
put('지은', day, 40000, '하나카드', '쿠팡')
put('지은', day, 200000, '하나카드', '병원')
put('지은', day, 100000, '하나카드', '문화상품권')          # 뺄 가게
out = put('지은', day, 70000, '하나카드', '직접 뺀 가게')
with storage._db() as conn, conn:
    conn.execute('UPDATE card_payments SET excluded = 1 WHERE id = ?', (out,))


def edit(**k):
    code, r = call('/api/ledger/cards', {'action': 'edit', 'id': cid, **base, **k}, jieun)
    assert code == 200, r


def home():
    return [(x['name'], x['discount'], x['active']) for x in next(c for c in cards.home({'id': uid['지은']})['cards'] if c['id'] == cid)['benefits']]


assert card(jieun, cid)['benefits'][0]['all'] is True
# ---- 지난달 못 채움: 가장 낮은 단계만 실적 부족
assert home() == [('10% 할인 15000원', 0, False), ('쿠팡할인 5000', 0, False)], home()
# ---- 지난달 70만: 60만 단계만. 비운 할인 가게는 묶음의 쿠팡으로, 모든 가게 할인은 24만의 10%
put('지은', f'{prev_month}-15', 700000, '하나카드', '가전')
assert home() == [('10% 할인 30000원', 24000, True), ('쿠팡할인 10000', 4000, True)], home()
c = card(jieun, cid)
assert [x['name'] for x in c['summary']['benefits'] if x['shown']] == ['10% 할인 30000원', '쿠팡할인 10000']
assert c['summary']['goals'] == [300000, 600000, 1000000] and len(c['summary']['benefits']) == 5     # 목표는 모두 그대로
# ---- 못 채워도 세기: 맨 위 단계
edit(count_always=True)
assert home() == [('10% 할인 60000원', 24000, True), ('쿠팡할인 10000', 4000, True)], home()
edit(count_always=False)
# ---- '혜택 가게 결제는 실적에서 빼기'여도 모든 가게 혜택 때문에 다 빠지지는 않음
edit(skip_benefit=True)
assert card(jieun, cid)['summary']['perf'] == 200000
# ---- 한 번: 할인 가게에 카드 이름을 적어 둔 혜택은 모든 가게로
with storage._db() as conn, conn:
    set_ = lambda v: conn.execute('UPDATE cards SET benefits = ? WHERE id = ?', (json.dumps(v, ensure_ascii=False), cid))
    get = lambda: json.loads(conn.execute('SELECT benefits FROM cards WHERE id = ?', (cid,)).fetchone()[0])
    set_([b('가', 1, 1, ['하 나']), b('나', 1, 1, ['하나로마트'])])
    conn.execute("DELETE FROM meta WHERE key = 'card_benefit_all_shops'")
    storage._card_benefit_all_shops(conn)
    assert get() == [b('가', 1, 1, [], all=True), b('나', 1, 1, ['하나로마트'])], get()
    set_([b('가', 1, 1, ['하나'])])
    storage._card_benefit_all_shops(conn)
    assert 'all' not in get()[0]
srv.shutdown()
print('test_card_benefit_steps: OK')
