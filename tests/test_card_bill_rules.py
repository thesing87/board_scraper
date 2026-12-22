"""청구서 알림 규칙 (card_bills.py 규칙, 카드 설정 > 청구서 알림 알아보기, action bill_rule_test/bill_rule_save/bill_rule_delete/bill_builtin):
고른 낱말이 모두 든 알림만 청구서 (띄어쓰기·대소문자 무시), 낱말이 많은 규칙이 먼저, 금액 자리(N번째 금액), 고른 카드로 붙이기,
저장하면 지난 못 읽은 알림을 청구서로 옮김, 기본 낱말 끄기, 남의 카드·규칙은 거절, 고르기 목록에서 '청구서 같아요'"""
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


def state(cookie):
    code, d = call('/api/ledger/cards', cookie=cookie)
    assert code == 200, d
    return d['bills']


def by_card(cookie):
    return {b['card']: b for b in state(cookie)['bills']}


def act(cookie, **b):
    return call('/api/ledger/cards', b, cookie)


def unread_count(user):
    with storage._db() as conn:
        return conn.execute("SELECT COUNT(*) FROM ledger_unread WHERE user_id = ?", (uid[user],)).fetchone()[0]


key = ledger.create_hook_key({'id': uid['지은']})
pay_day = (today + timedelta(days=10)).day
hyundai = add(jieun, name='현대 M', aliases=['현대카드'], pay_day=pay_day)
samsung = add(jieun, name='삼성 taptap', aliases=['삼성카드'], pay_day=pay_day)
mine = add(minsu, name='민수 카드', aliases=['국민카드'], pay_day=pay_day)

# 기본 낱말로는 못 읽는 청구서 알림 → 못 읽은 알림으로 (설정 > 알림 읽는 법 본보기)
odd = '[현대카드] 임*범님 이번달 카드 대금은 435,000원 입니다 (최소 43,500원)'
assert ledger_parse.parse_bill(odd, card_hint='') is None
assert ledger.receive_hook_detail(key, odd)[0] == 'ignored'
assert unread_count('지은') == 1
assert hyundai not in by_card(jieun) or by_card(jieun)[hyundai]['amount'] is None
s = state(jieun)
assert s['builtin'] is True and s['rules'] == [], s

# 저장 전에 맞춰 보기: 띄어쓰기·대소문자 무시
code, r = act(jieun, action='bill_rule_test', words=['현대카드', '카드대금'])
assert code == 200 and r['hits'] == 1 and r['total'] >= 1 and r['samples'][0]['amount'] == 435000, r
assert act(jieun, action='bill_rule_test', words=['현대카드', '없는낱말'])[1]['hits'] == 0
# 결제로 읽은 알림도 맞으면 따로 셈 (저장하면 그런 결제 알림도 청구서가 되니 화면에서 알림)
with storage._db() as conn, conn:
    conn.execute("""INSERT INTO card_payments(user_id, amount, merchant, card, source, raw, used_on, is_cancel, created_at)
                    VALUES(?, 5000, '가게', '현대카드', '', '[현대카드] 승인 5,000원 가게', ?, 0, ?)""", (uid['지은'], today.isoformat(), ago(30)))
r = act(jieun, action='bill_rule_test', words=['현대카드'])[1]
assert r['hits'] == 2 and r['pay_hits'] == 1, r
assert act(jieun, action='bill_rule_test', words=['현대카드', '카드대금'])[1]['pay_hits'] == 0
assert next(x for x in act(jieun, action='bill_rule_test', words=['현대카드'], amount_nth=2)[1]['samples'] if '대금' in x['text'])['amount'] == 43500

# 잘못된 규칙은 거절
for bad in ({'words': []}, {'words': 'x'}, {'words': [' ']}, {'words': ['a'] * 9}, {'words': ['x' * 31]},
            {'words': ['현대카드'], 'amount_nth': -1}, {'words': ['현대카드'], 'amount_nth': '1'}, {'words': ['현대카드'], 'card_id': mine}):
    assert act(jieun, action='bill_rule_save', **bad)[0] == 400, bad

# 저장하면 지난 못 읽은 알림이 청구서로 (대기함에는 안 들어감)
code, r = act(jieun, action='bill_rule_save', words=['현대카드', '카드 대금'], sample=odd)
assert code == 200 and r['moved'] == 1, r
rule1 = r['id']
assert unread_count('지은') == 0
assert by_card(jieun)[hyundai]['amount'] == 435000
s = state(jieun)
assert s['rules'][0]['words'] == ['현대카드', '카드 대금'] and s['rules'][0]['card_id'] is None and s['rules'][0]['sample'] == odd, s['rules']
# 같은 낱말은 한 번만
assert act(jieun, action='bill_rule_save', id=rule1, words=['현대카드', '카드 대금', '카드대금'])[0] == 200
assert state(jieun)['rules'][0]['words'] == ['현대카드', '카드 대금'] and state(jieun)['rules'][0]['sample'] == odd

# 새로 오는 알림: 규칙에 맞으면 'bill', 맞은 수를 셈
new = '[현대카드] 임*범님 이번달 카드 대금은 436,000원 입니다'
assert ledger.receive_hook_detail(key, new)[0] == 'bill'
assert by_card(jieun)[hyundai]['amount'] == 436000
r1 = next(x for x in state(jieun)['rules'] if x['id'] == rule1)
assert r1['hits'] == 1 and r1['last_hit'], r1

# 낱말이 많은 규칙이 먼저: 두 번째 금액 자리를 쓰는 규칙
code, r = act(jieun, action='bill_rule_save', words=['현대카드', '카드대금', '최소'], amount_nth=2)
assert code == 200, r
rule2 = r['id']
assert ledger.receive_hook_detail(key, '[현대카드] 이번달 카드대금 500,000원 (최소 50,000원)')[0] == 'bill'
assert by_card(jieun)[hyundai]['amount'] == 50000
assert next(x for x in state(jieun)['rules'] if x['id'] == rule2)['hits'] == 1
# 글에 금액이 모자라면 이름 뒤·첫 금액으로
assert card_bills.bill_by_rule({'id': 9, 'words': ['x'], 'amount_nth': 3, 'card_id': None}, 'x 결제예정금액 12,000원')['amount'] == 12000
assert card_bills.bill_by_rule({'id': 9, 'words': ['x'], 'amount_nth': 0, 'card_id': None}, 'x 금액 없음') is None

# 카드를 정한 규칙: 글에 카드 이름이 없어도 그 카드로
code, r = act(jieun, action='bill_rule_save', words=['우리집', '카드값 안내'], card_id=samsung)
assert code == 200, r
assert ledger.receive_hook_detail(key, '우리집 카드값 안내 812,300원')[0] == 'bill'
assert by_card(jieun)[samsung]['amount'] == 812300
assert next(x for x in state(jieun)['rules'] if x['id'] == r['id'])['card_name'] == '삼성 taptap'

# 기본 낱말 끄기: '결제예정금액' 알림도 내 규칙에 안 맞으면 청구서가 아님
builtin = '[삼성카드] 임*범님 결제예정금액 700,000원'
assert act(jieun, action='bill_builtin', on='no')[0] == 400
assert act(jieun, action='bill_builtin', on=False)[0] == 200
assert state(jieun)['builtin'] is False
assert ledger.receive_hook_detail(key, builtin)[0] != 'bill'
assert by_card(jieun)[samsung]['amount'] == 812300
assert act(jieun, action='bill_builtin', on=True)[0] == 200
assert ledger.receive_hook_detail(key, builtin + ' ')[0] == 'bill'
assert by_card(jieun)[samsung]['amount'] == 700000
# 다른 사람은 기본 낱말 그대로
assert state(minsu)['builtin'] is True and state(minsu)['rules'] == []

# 고르기 목록: 내 규칙에 맞는 글은 '청구서 같아요'
ledger.receive_hook_detail(key, '[현대카드] 알림 시험 1,000원 다음달')   # 규칙에 안 맞는 글
code, r = act(jieun, action='bill_candidates', id=hyundai)
assert code == 200
like = {i['text']: i['bill_like'] for i in r['items']}
assert like.get('[현대카드] 이번달 카드대금 500,000원 (최소 50,000원)') is True, like

# 지우기 · 남의 규칙
assert act(minsu, action='bill_rule_delete', id=rule1)[0] == 400
assert act(minsu, action='bill_rule_save', id=rule1, words=['국민카드'])[0] == 400
assert act(jieun, action='bill_rule_delete', id=rule1)[0] == 200
assert act(jieun, action='bill_rule_delete', id=rule1)[0] == 400
assert rule1 not in [x['id'] for x in state(jieun)['rules']]
# 카드를 지우면 규칙은 '알림 속 카드 이름대로'
with storage._db() as conn, conn:
    conn.execute("DELETE FROM cards WHERE id = ?", (samsung,))
assert all(x['card_id'] is None for x in state(jieun)['rules'])
print('OK 청구서 알림 규칙')
