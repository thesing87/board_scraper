"""할인 받음 알림 (cards.discount_due · discount_message) · 카드 목록의 '받은 할인' 줄 (recent_discount):
카드사 할인 알림이 오면 내 휴대폰에만 ('가계부 변경 알림'을 꺼도, 카드 기능을 받은 사람), 받은 금액·혜택·이번 달 받은 할인과 남은 한도,
기타 할인·카드 탭에 없는 카드, 설정에서 끄기, 같은 글이 또 오면(duplicate) 안 보냄, 목록엔 3일 안의 가장 최근 알림"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import tempfile, threading, socket, json, urllib.request, urllib.error
from datetime import date, datetime, timedelta
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', ADMIN_PASSWORD='Secr3t!', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import accounts, storage, web_server, ledger, cards, duty_push

storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{port}'


def call(path, body=None, cookie=''):
    r = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None,
                               method='POST' if body is not None else 'GET', headers={'Content-Type': 'application/json', 'Cookie': cookie})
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


for name in ('지은', '민수'):
    ledger.signup(name, 'pw1234')
    ledger.approve(next(p['id'] for p in ledger.people()['pending'] if p['name'] == name))
jieun, minsu = login('지은', 'pw1234'), login('민수', 'pw1234')
uid = {n: next(p['id'] for p in ledger.people()['members'] if p['name'] == n) for n in ('지은', '민수')}
tok = lambda c: c.split('=', 1)[1]
hook = call('/api/ledger/hook-key', {'action': 'create'}, cookie=jieun)[1]['url'][len(BASE):]
today = date.today()
day = today.isoformat()

code, r = call('/api/ledger/cards', {'action': 'add', 'name': '삼성 iD', 'aliases': ['삼성카드'], 'basis': 'this', 'start_day': 1,
                                     'benefits': [{'name': '스타벅스 30%', 'min': 0, 'shops': ['스타벅스'], 'rate': 30, 'limit': 10000},
                                                  {'name': '통신비', 'min': 0, 'shops': ['SKT'], 'fixed': 5000}]}, jieun)
assert code == 200, r
samsung = r['id']


def put(amount, shop, card='삼성카드'):
    with storage._db() as conn, conn:
        conn.execute("""INSERT INTO card_payments(user_id, amount, merchant, card, source, raw, used_on, created_at)
                        VALUES(?, ?, ?, ?, '', ?, ?, ?)""", (uid['지은'], amount, shop, card, f'{card} {amount}원 {shop}', day, storage._now()))


def last_id():
    with storage._db() as conn:
        return conn.execute("SELECT MAX(id) FROM card_discounts").fetchone()[0]


# 휴대폰 알림을 그 자리에서 보내지 않고 모아 봄 (FCM 키가 없어 보내도 0이지만, 무엇을 보냈는지 보려고)
sent = []
cards.discount_push = lambda user_id, discount_id: sent.append((user_id, discount_id))

STAR = '[삼성카드] 할인내역 안내\n1,800원 할인! 받은 혜택을 확인해 보세요.\n- 이용처 : 스타벅스\n- 결제금액 : 6,000원'
put(6000, '스타벅스 역삼')
put(15000, '스타벅스 강남')       # 알림이 안 온 결제 → 4,500 어림

# ---- 휴대폰이 없으면 보낼 것 없음 (알림은 그래도 셈)
assert call(hook, {'text': STAR})[1]['result'] == 'discount'
first = last_id()
assert sent == [(uid['지은'], first)], sent
assert cards.discount_due(uid['지은'], first) == []
# 같은 글이 또 오면 duplicate, 알림 안 보냄
assert call(hook, {'text': STAR})[1]['result'] == 'duplicate' and len(sent) == 1

assert duty_push.register(tok(jieun), 'phone-jieun', True, True)
assert duty_push.register(tok(jieun), 'phone-jieun-off', True, False)    # 가계부 알림을 끈 휴대폰
assert duty_push.register(tok(jieun), 'phone-jieun-memo', False, False, True)   # 메모 알림만 켠 휴대폰
assert duty_push.register(tok(minsu), 'phone-minsu', True, True)         # 남의 휴대폰

# ---- 내 휴대폰에만, 받은 금액·이용처·결제금액·혜택, 이번 달 받은 할인(알림 1,800 + 어림 4,500)과 남은 한도.
#      가계부 변경 알림을 끈 휴대폰에도 (그 앱이 버리지 않는 회원 알림 칸으로)
m = cards.discount_due(uid['지은'], first)
assert len(m) == 2 and m[0]['tokens'] == ['phone-jieun'] and m[0]['channel'] == 'ledger_change' and m[0]['data'] == {'kind': 'ledger'}, m
assert m[1]['tokens'] == ['phone-jieun-memo', 'phone-jieun-off'] and m[1]['channel'] == 'user_alert' and m[1]['data'] == {'kind': 'charger'}, m
assert (m[1]['title'], m[1]['body']) == (m[0]['title'], m[0]['body'])
assert m[0]['title'] == '💸 삼성 iD 1,800원 할인 받음', m
assert m[0]['body'] == '스타벅스 6,000원 결제 · 스타벅스 30%\n이번 달 받은 할인 6,300 / 10,000원 · 3,700원 남음', m[0]['body']

# ---- 알림을 모두 끄면 앱이 토큰을 지움 → 그 휴대폰만 안 옴
duty_push.unregister('phone-jieun-memo')
assert [x['tokens'] for x in cards.discount_due(uid['지은'], first)] == [['phone-jieun'], ['phone-jieun-off']]

# ---- 카드 기능이 없으면 끈 휴대폰엔 안 보냄 (카드 설정을 볼 수 없어 끌 수도 없음). 가계부 알림을 켠 휴대폰엔 예전처럼.
#      카드 기능만 있으면 가계부 탭을 볼 수 없으니 켠 휴대폰에도 회원 알림 칸으로
with storage._db() as conn, conn:
    was = accounts.features_of(conn, uid['지은'])
    conn.execute("DELETE FROM user_features WHERE user_id = ? AND feature = 'card'", (uid['지은'],))
assert [x['tokens'] for x in cards.discount_due(uid['지은'], first)] == [['phone-jieun']]
with storage._db() as conn, conn:
    conn.execute("DELETE FROM user_features WHERE user_id = ? AND feature = 'ledger'", (uid['지은'],))
assert cards.discount_due(uid['지은'], first) == []
with storage._db() as conn, conn:
    conn.execute("INSERT INTO user_features(user_id, feature) VALUES(?, 'card')", (uid['지은'],))
m = cards.discount_due(uid['지은'], first)
assert len(m) == 1 and m[0]['tokens'] == ['phone-jieun', 'phone-jieun-off'] and m[0]['channel'] == 'user_alert', m
with storage._db() as conn, conn:
    conn.execute("INSERT INTO user_features(user_id, feature) VALUES(?, 'ledger')", (uid['지은'],))
    assert accounts.features_of(conn, uid['지은']) == was

# ---- 한도를 다 채우면 '한도 다 채움'
put(40000, '스타벅스 선릉')
assert cards.discount_message(uid['지은'], first)['body'].endswith('이번 달 받은 할인 10,000 / 10,000원 · 한도 다 채움')

# ---- 한도가 없는 혜택 (고정 할인)
call(hook, {'text': '[삼성카드] 3,000원 할인!\n- 이용처 : SKT\n- 결제금액 : 55,000원'})
assert cards.discount_message(uid['지은'], last_id())['body'] == 'SKT 55,000원 결제 · 통신비\n이번 달 받은 할인 3,000원'

# ---- 혜택에 안 맞으면 그 밖에 받은 할인 (카드에서 이름을 안 정했을 때)
call(hook, {'text': '[삼성카드] 122원 할인!\n- 이용처 : GS25역삼\n- 결제금액 : 6,100원'})
gs = last_id()
assert cards.discount_message(uid['지은'], gs) == {'title': '💸 삼성 iD 122원 할인 받음',
                                                    'body': 'GS25역삼 6,100원 결제 · 그 밖에 받은 할인\n이번 달 그 밖에 받은 할인 122원'}

# ---- 카드 탭에 없는 카드: 알림 속 카드 이름으로
call(hook, {'text': '[현대카드] 할인금액 : 1,000원\n이용처 : 이마트'})
assert cards.discount_message(uid['지은'], last_id()) == {'title': '💸 현대카드 1,000원 할인 받음', 'body': '이마트'}

# ---- 남의 알림 id로는 없음
assert cards.discount_message(uid['민수'], gs) is None

# ---- 설정에서 끄면 안 보냄
code, d = call('/api/ledger/cards', cookie=jieun)
assert d['settings']['discount'] is True, d['settings']
assert call('/api/ledger/cards', {'action': 'settings', 'discount': False}, jieun)[1]['settings']['discount'] is False
assert cards.discount_due(uid['지은'], gs) == [] and cards.discount_message(uid['지은'], gs) is None
assert call('/api/ledger/cards', {'action': 'settings', 'discount': True}, jieun)[1]['settings'] == {
    'line': True, 'goal': True, 'home': True, 'deadline': True, 'discount': True}

# ---- 카드 목록의 '받은 할인' 줄: 카드마다 가장 최근(GS25), 사흘이 지난 알림은 안 보임, 지난달 화면엔 없음
code, d = call('/api/ledger/cards', cookie=jieun)
c = next(c for c in d['cards'] if c['id'] == samsung)
assert c['recent_discount']['id'] == gs and c['recent_discount']['amount'] == 122 and c['recent_discount']['merchant'] == 'GS25역삼', c['recent_discount']
assert c['recent_discount']['used_on'] == day and len(c['recent_discount']['time']) == 5
old = (datetime.now() - timedelta(days=3)).strftime('%Y-%m-%d %H:%M:%S')
with storage._db() as conn, conn:
    conn.execute("UPDATE card_discounts SET created_at = ? WHERE user_id = ?", (old, uid['지은']))
code, d = call('/api/ledger/cards', cookie=jieun)
assert next(c for c in d['cards'] if c['id'] == samsung)['recent_discount'] is None
prev = (today.replace(day=1) - timedelta(days=1)).strftime('%Y-%m')
assert all(c['recent_discount'] is None for c in call(f'/api/ledger/cards?month={prev}', cookie=jieun)[1]['cards'])
print('OK')
