"""카드 실적 (cards.py, /api/ledger/cards): 결제 알림 → 카드마다 실적, 사람마다 따로, 금액별 구간·혜택별, 실적에서 뺄 가게·취소,
확정해도 남고 버리면 빠짐, 결제를 다른 카드로·실적에서 빼기, 결제 알림 답의 실적 한 줄·채움, 홈 카드, 설정·순서·지우기, 예전 /card/ 주소"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import tempfile, threading, socket, json, urllib.request, urllib.error
from datetime import date, datetime, timedelta
out = tempfile.mkdtemp()
os.environ.update(OUTPUT_DIR=out, LOG_LEVEL='CRITICAL', ADMIN_PASSWORD='Secr3t!', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, ledger, cards, ledger_parse

storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{port}'


def call(path, body=None, cookie='', raw=None, ctype='application/json'):
    data = raw.encode() if raw is not None else (json.dumps(body).encode() if body is not None else None)
    r = urllib.request.Request(BASE + path, data=data, method='POST' if data is not None else 'GET',
                               headers={'Content-Type': ctype, 'Cookie': cookie})
    try:
        with urllib.request.urlopen(r) as res:
            return res.status, json.loads(res.read()) if res.headers.get('Content-Type', '').startswith('application/json') else {}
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
admin = login('임기범', 'Secr3t!')
for name in ('지은', '민수'):
    ledger.signup(name, 'pw1234')
    ledger.approve(next(p['id'] for p in ledger.people()['pending'] if p['name'] == name))
jieun, minsu = login('지은', 'pw1234'), login('민수', 'pw1234')


def hook_of(cookie):
    return call('/api/ledger/hook-key', {'action': 'create'}, cookie=cookie)[1]['url'][len(BASE):]


hook_j, hook_m = hook_of(jieun), hook_of(minsu)
today = date.today()
md = f'{today.month}/{today.day}'
n = [0]


def pay(hook, amount, shop, card='삼성카드', cancel=False):
    n[0] += 1
    text = f'[{card}] 지*님 {md} 12:{n[0]:02d} {amount:,}원 {"승인취소" if cancel else "일시불"} {shop}'
    code, reply = call(hook, {'text': text})
    assert code == 200 and reply['result'] == 'saved', reply
    return reply['item']


def state(cookie, month=''):
    code, data = call('/api/ledger/cards' + (f'?month={month}' if month else ''), cookie=cookie)
    assert code == 200, data
    return data


def card_of(data, name):
    return next(c for c in data['cards'] if c['name'] == name)


# ---- 로그인 없으면 거절, 처음엔 카드 없음. 결제는 카드가 없어도 모아 둠 (카드에 안 붙은 결제)
assert call('/api/ledger/cards')[0] == 401 and call('/api/ledger/cards', {'action': 'add'})[0] == 401
item = pay(hook_j, 100000, '이마트 성수점')
assert 'perf' not in item, item          # 카드가 없으면 실적 한 줄 없음
d = state(jieun)
assert d['cards'] == [] and [p['merchant'] for p in d['loose']] == ['이마트 성수점'] and d['card_names'] == ['삼성카드'], d
assert d['settings'] == {'line': True, 'goal': True, 'home': True, 'deadline': True, 'discount': True}

# ---- 카드 더하기 (금액별): 이름·알림 이름 없으면 거절
assert call('/api/ledger/cards', {'action': 'add', 'name': '', 'aliases': ['삼성카드']}, jieun)[0] == 400
code, r = call('/api/ledger/cards', {'action': 'add', 'name': '삼성 taptap', 'aliases': []}, jieun)
assert code == 400 and '이름' in r['message'], r
assert call('/api/ledger/cards', {'action': 'add', 'name': 'x', 'aliases': ['a'], 'tiers': [{'amount': 1, 'note': ''}, {'amount': 1, 'note': ''}]}, jieun)[0] == 400
code, r = call('/api/ledger/cards', {'action': 'add', 'name': '삼성 taptap', 'aliases': ['삼성카드'], 'basis': 'prev', 'start_day': 1, 'mode': 'amount',
                                     'tiers': [{'amount': 500000, 'note': '통신비'}, {'amount': 300000, 'note': '커피 30%'}],
                                     'excludes': ['상품권']}, jieun)
assert code == 200, r
samsung = r['id']
d = state(jieun)
c = card_of(d, '삼성 taptap')
assert [t['amount'] for t in c['tiers']] == [300000, 500000] and d['loose'] == []          # 구간은 금액 순, 이미 읽은 결제도 붙음
s = c['summary']
assert (s['perf'], s['goals'], s['reached'], s['next'], s['left']) == (100000, [300000, 500000], [], 300000, 200000), s

# ---- 결제가 오면 바로 셈: 실적 한 줄, 구간을 넘기면 채움
item = pay(hook_j, 150000, '쿠팡')
assert item['perf']['line'] == '삼성 taptap · 이번 달 250,000원 — 30만까지 50,000원' and item['perf']['reached'] == '', item
item = pay(hook_j, 60000, '스타벅스 강남점')
assert item['perf']['reached'] == '🎉 삼성 taptap 이번 달 실적 30만원 채움 · 다음 50만까지 190,000원' and item['perf']['ratio'] == 0.62, item
item = pay(hook_j, 30000, '컬쳐랜드 상품권')           # 실적에서 뺄 가게
assert '310,000원' in item['perf']['line'] and not item['perf']['reached'], item
item = pay(hook_j, 20000, '쿠팡', cancel=True)        # 취소는 실적에서 뺌
assert '290,000원' in item['perf']['line'], item
s = card_of(state(jieun), '삼성 taptap')['summary']
assert (s['used'], s['excluded'], s['perf'], s['reached']) == (320000, 30000, 290000, []), s
item = pay(hook_j, 5000, '김밥천국', card='하나카드')    # 다른 카드 → 안 붙음
assert 'perf' not in item

# ---- 민수의 카드·결제는 따로 (지은에게 안 보이고, 지은의 카드에 안 셈)
pay(hook_m, 999000, '이마트', card='삼성카드')
dm = state(minsu)
assert dm['cards'] == [] and len(dm['loose']) == 1
assert card_of(state(jieun), '삼성 taptap')['summary']['perf'] == 290000
assert call('/api/ledger/cards', {'action': 'delete', 'id': samsung}, minsu)[0] == 400          # 남의 카드는 못 지움
mpay = dm['loose'][0]['id']
assert call('/api/ledger/cards', {'action': 'assign', 'pay': mpay, 'card': samsung}, minsu)[0] == 400   # 남의 카드로 못 옮김

# ---- 결제를 실적에서 빼기·넣기, 다른 카드로
d = state(jieun)
c = card_of(d, '삼성 taptap')
coupang = next(p for p in c['payments'] if p['merchant'] == '쿠팡' and not p['cancel'])
gift = next(p for p in c['payments'] if '상품권' in p['merchant'])
assert gift['auto_excluded'] and gift['excluded'] is None and coupang['pending']
assert call('/api/ledger/cards', {'action': 'exclude', 'pay': gift['id'], 'excluded': False}, jieun)[0] == 200    # 직접 넣기
assert card_of(state(jieun), '삼성 taptap')['summary']['perf'] == 320000
assert call('/api/ledger/cards', {'action': 'exclude', 'pay': gift['id'], 'excluded': None}, jieun)[0] == 200     # 설정대로
hana_pay = next(p for p in state(jieun)['loose'] if p['merchant'] == '김밥천국')
assert call('/api/ledger/cards', {'action': 'assign', 'pay': hana_pay['id'], 'card': samsung}, jieun)[0] == 200
assert card_of(state(jieun), '삼성 taptap')['summary']['perf'] == 295000 and state(jieun)['loose'] == []
assert call('/api/ledger/cards', {'action': 'assign', 'pay': coupang['id'], 'card': 0}, jieun)[0] == 200          # 카드 없음
d = state(jieun)
assert card_of(d, '삼성 taptap')['summary']['perf'] == 145000 and [p['merchant'] for p in d['loose']] == ['쿠팡']
assert call('/api/ledger/cards', {'action': 'assign', 'pay': coupang['id'], 'card': None}, jieun)[0] == 200       # 알림 이름대로
assert card_of(state(jieun), '삼성 taptap')['summary']['perf'] == 295000

# ---- 대기함에서 확정해도 남고, 버리면 빠지고 되살리면 다시
ib = call('/api/ledger/inbox', cookie=jieun)[1]['items']
emart = next(x for x in ib if x['merchant'] == '이마트 성수점')
cat = ledger.state('')['categories'][0]['id']
assert call('/api/ledger/inbox', {'action': 'update', 'id': emart['id'], 'category_id': cat}, jieun)[0] == 200
assert call('/api/ledger/inbox', {'action': 'confirm', 'id': emart['id']}, jieun)[0] == 200
c = card_of(state(jieun), '삼성 taptap')
p = next(p for p in c['payments'] if p['merchant'] == '이마트 성수점')
assert not p['pending'] and c['summary']['perf'] == 295000, (p, c['summary'])
star = next(x for x in ib if x['merchant'] == '스타벅스 강남점')
# 가계부에서 버려도 카드 실적에는 그대로 (가족카드 결제처럼 내 소비가 아니어도 실적에는 듦), '확인 대기'로는 안 보임
assert call('/api/ledger/inbox', {'action': 'discard', 'id': star['id']}, jieun)[0] == 200
c = card_of(state(jieun), '삼성 taptap')
assert c['summary']['perf'] == 295000 and not next(p for p in c['payments'] if p['merchant'] == '스타벅스 강남점')['pending'], c
assert call('/api/ledger/inbox', {'action': 'restore', 'id': star['id']}, jieun)[0] == 200
assert card_of(state(jieun), '삼성 taptap')['summary']['perf'] == 295000
# 대기함에서 금액을 고쳐도 카드는 알림 글 그대로 (가계부와 따로, test_card_ledger_edit.py)
assert call('/api/ledger/inbox', {'action': 'update', 'id': star['id'], 'amount': 70000}, jieun)[0] == 200
assert card_of(state(jieun), '삼성 taptap')['summary']['perf'] == 295000

# ---- 혜택별 카드: 혜택마다 필요한 실적, 할인 가게·한도, 전월 실적이면 지난달 실적으로 할인
code, r = call('/api/ledger/cards', {'action': 'add', 'name': '하나 원더', 'aliases': ['하나카드'], 'basis': 'this', 'mode': 'benefit',
                                     'benefits': [{'name': '스타벅스 50%', 'icon': '☕', 'min': 10000, 'shops': ['스타벅스', '투썸'], 'rate': 50, 'limit': 10000},
                                                  {'name': '통신비', 'min': 300000, 'shops': [], 'fixed': 10000}],
                                     'skip_benefit': True}, jieun)
assert code == 200, r
hana = r['id']
pay(hook_j, 31000, '투썸플레이스', card='하나카드')
pay(hook_j, 8000, '스타벅스 역삼', card='하나카드')
c = card_of(state(jieun), '하나 원더')
s = c['summary']
assert s['perf'] == 0 and s['used'] == 39000 and s['excluded'] == 39000, s          # 혜택 가게 결제는 실적에서 뺌
b = s['benefits'][0]
assert (b['met'], b['active'], b['discount'], b['hits']) == (False, False, 0, 2), b
assert call('/api/ledger/cards', {'action': 'edit', 'id': hana, 'name': '하나 원더', 'aliases': ['하나카드'], 'basis': 'this', 'mode': 'benefit',
                                  'benefits': c['benefits'], 'skip_benefit': False}, jieun)[0] == 200
s = card_of(state(jieun), '하나 원더')['summary']
b = s['benefits'][0]
assert s['perf'] == 39000 and (b['met'], b['active'], b['discount']) == (True, True, 10000) and s['benefits'][1]['left'] == 261000, s   # 50% = 19,500 → 한도 10,000

# ---- 지난달: 전월 실적 카드의 지난달 실적
last = (today.replace(day=1) - timedelta(days=1)).strftime('%Y-%m')
d = state(jieun, last)
assert d['month'] == last and card_of(d, '삼성 taptap')['summary']['perf'] == 0 and card_of(d, '삼성 taptap')['payments'] == []
assert call('/api/ledger/cards?month=2026-1', cookie=jieun)[0] == 400

# ---- 실적 기간 시작일 (15일이면 15일~다음 달 14일)
c = {'start_day': 15, 'minus_cancel': True, 'excludes': [], 'benefits': [], 'skip_benefit': False}
assert cards.period(c, '2026-12') == (date(2026, 12, 15), date(2027, 1, 15))
assert cards.month_of(c, date(2027, 1, 3)) == '2026-12' and cards.month_of(c, date(2027, 1, 15)) == '2027-01'
assert call('/api/ledger/cards', {'action': 'add', 'name': 'x', 'aliases': ['x'], 'start_day': 29}, jieun)[0] == 400

# ---- 홈 카드: 카드마다 이번 기간 실적, 설정에서 끄면 없음. 민수는 카드가 없어 없음
h = call('/api/ledger/home', cookie=jieun)[1]['cards']
assert [(x['name'], x['perf'], x['next'], x['left']) for x in h['cards']] == [('삼성 taptap', 295000, 300000, 5000), ('하나 원더', 39000, 300000, 261000)], h
assert call('/api/ledger/home', cookie=minsu)[1]['cards'] is None
assert call('/api/ledger/cards', {'action': 'settings', 'home': False, 'line': False}, jieun)[1]['settings'] == {'line': False, 'goal': True, 'home': False, 'deadline': True, 'discount': True}
assert call('/api/ledger/home', cookie=jieun)[1]['cards'] is None
item = pay(hook_j, 1000, '편의점')
assert item['perf']['line'] == '' and item['perf']['card'] == '삼성 taptap', item     # 한 줄은 끄고 채움 알림만
assert call('/api/ledger/cards', {'action': 'settings', 'goal': False}, jieun)[0] == 200
assert 'perf' not in pay(hook_j, 1000, '편의점')

# ---- 순서·지우기 (지워도 결제는 남고 직접 고른 카드는 풀림)
assert call('/api/ledger/cards', {'action': 'reorder', 'ids': [hana, samsung]}, jieun)[0] == 200
assert [c['name'] for c in state(jieun)['cards']] == ['하나 원더', '삼성 taptap']
assert call('/api/ledger/cards', {'action': 'reorder', 'ids': [hana]}, jieun)[0] == 400
assert call('/api/ledger/cards', {'action': 'delete', 'id': samsung}, jieun)[0] == 200
d = state(jieun)
assert [c['name'] for c in d['cards']] == ['하나 원더'] and '이마트 성수점' in [p['merchant'] for p in d['loose']]
assert '김밥천국' in [p['merchant'] for p in d['cards'][0]['payments']]    # 고른 카드가 풀려 알림 이름(하나카드)대로
with storage._db() as conn:
    assert conn.execute("SELECT assigned FROM card_payments WHERE merchant = '김밥천국'").fetchone()[0] is None

# ---- 처음 한 번: 이미 대기함에 있던 결제를 옮겨 둠 (시험 알림은 빼고)
with storage._db() as conn, conn:
    conn.execute("DELETE FROM card_payments")
    test_text = ledger.TEST_NOTICE.format(date=md, time='10:00')
    ledger._store_notice(conn, 2, test_text, ledger_parse.parse(test_text))
    cards.sync_all(conn)
    assert conn.execute("SELECT COUNT(*) FROM card_payments WHERE raw LIKE '%가계부 연결 시험%'").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM card_payments").fetchone()[0] > 0

# ---- 예전 '카드 혜택 한도' 주소는 카드 실적으로
r = urllib.request.Request(BASE + '/card/')
opener = urllib.request.build_opener(type('NoRedirect', (urllib.request.HTTPRedirectHandler,), {'redirect_request': lambda *a, **k: None}))
try:
    opener.open(r)
    raise AssertionError('넘겨주지 않음')
except urllib.error.HTTPError as e:
    assert e.code == 301 and e.headers['Location'] == '/cards/', (e.code, e.headers['Location'])
assert call('/api/card', {'action': 'list'})[0] in (400, 404)
print('카드 실적 OK')
