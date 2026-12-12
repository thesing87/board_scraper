"""카드사 할인 알림 ('[삼성카드] 할인내역 안내 / 1,493원 할인! / - 이용처 : 스타벅스 / - 결제금액 : 149,328원'):
가계부 대기함에는 넣지 않고(결과 'discount') card_discounts에 두어 카드 탭의 받은 할인으로 셈.
혜택은 이용처가 맞는 혜택에, 알림이 온 결제는 알림 금액으로(할인율로 또 어림하지 않음), 알림이 안 온 결제만 어림, 한도까지,
어느 혜택에도 안 맞으면 기타 할인, 받은 할인을 직접 넣었으면 그 뒤 알림만, 실적이 모자란 혜택도 알림은 셈, 고정 할인은 알림이 있으면 어림 안 함"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import tempfile, threading, socket, json, urllib.request, urllib.error
from datetime import date, datetime, timedelta
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', ADMIN_PASSWORD='Secr3t!', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, ledger
from ledger_parse import parse, parse_discount

# ==== 알림 글 읽기
NOW = datetime(2026, 12, 12, 9, 8)
STAR = '[삼성카드] 할인내역 안내\n1,493원 할인! 받은 혜택을 확인해 보세요.\n- 이용처 : 스타벅스\n- 결제금액 : 149,328원'
SFC = '[삼성카드] 122원 할인! SFC 전용 혜택 안내\n홍*동님,\nez멤버스 SFC결제일할인 혜택을 받았어요.\n- 이용처 : GS25역삼\n- 결제금액 : 6,100원'
assert parse_discount(STAR, NOW) == {'amount': 1493, 'pay_amount': 149328, 'merchant': '스타벅스', 'card': '삼성카드',
                                     'used_on': '2026-12-12', 'time': '09:08'}, parse_discount(STAR, NOW)
assert parse_discount(SFC, NOW)['amount'] == 122 and parse_discount(SFC, NOW)['merchant'] == 'GS25역삼'
assert parse_discount('[현대카드] 할인금액 : 1,000원\n이용처 : 이마트\n11/25 12:00', NOW) == {
    'amount': 1000, 'pay_amount': 0, 'merchant': '이마트', 'card': '현대카드', 'used_on': '2026-11-25', 'time': '12:00'}
# 카드 이름이 글에 없으면 보낸 카드사 앱 이름으로
assert parse_discount('1,000원 할인 받았어요\n- 이용처 : 스타벅스', NOW) is None
assert parse_discount('1,000원 할인 받았어요\n- 이용처 : 스타벅스', NOW, '삼성카드')['card'] == '삼성카드'
NOT_DISCOUNTS = [
    '[삼성카드]1655승인 홍*동\n13,900원 일시불\n11/24 21:03 스타벅스',                                        # 결제
    '[삼성카드] 승인 9,000원 (1,000원 할인 적용) 스타벅스 11/24 21:03',                                      # 할인이 붙은 결제
    '[삼성카드]1655취소\n11/20 쿠팡\n-22,800원',                                                              # 취소
    '정기결제 완료\n이용 중인 <CU 할인> 상품의 정기결제가 완료되어 새로운 이용 기간이 시작돼요.\n\n- 결제 금액: 0원 (-4,900원 할인)',
    '(광고) 한화리조트 윈터 바우처 LIVE\n객실 1박+워터파크 → 209,000원 부터~\n√ 제휴카드 7% 추가 할인',
    '[삼성카드] 스타벅스 3,000원 할인 쿠폰이 도착했어요',                                                     # 쿠폰 안내
    '[신한카드] 5,000원 할인! 이번 주말 혜택을 확인하세요',                                                    # 이용처·결제금액 없는 혜택 광고
]
for text in NOT_DISCOUNTS:
    assert parse_discount(text, NOW) is None, (text, parse_discount(text, NOW))
assert parse(STAR, NOW) is None and parse(SFC, NOW) is None       # 결제 알림으로도 안 읽음 (그대로)

# ==== 서버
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
hook = call('/api/ledger/hook-key', {'action': 'create'}, cookie=jieun)[1]['url'][len(BASE):]
today = date.today()
day = today.isoformat()
this_month = today.strftime('%Y-%m')
ago = lambda minutes: (datetime.now() - timedelta(minutes=minutes)).strftime('%Y-%m-%d %H:%M:%S')

BENEFITS = [{'name': '스타벅스 10%', 'min': 0, 'shops': ['스타벅스'], 'rate': 10, 'limit': 5000},
            {'name': '쿠팡 10%', 'min': 0, 'shops': ['쿠팡'], 'rate': 10, 'limit': 5000},
            {'name': '영화 큰 혜택', 'min': 900000, 'shops': ['CGV'], 'rate': 50, 'limit': 10000},     # 실적이 모자란 혜택
            {'name': '통신비', 'min': 0, 'shops': ['SKT'], 'fixed': 5000}]
code, r = call('/api/ledger/cards', {'action': 'add', 'notice_only': False, 'name': '삼성 taptap', 'aliases': ['삼성카드'], 'basis': 'this', 'start_day': 1,
                                     'benefits': BENEFITS}, jieun)
assert code == 200, r
samsung = r['id']


def put(amount, shop, card='삼성카드', created_at=None, user='지은'):
    with storage._db() as conn, conn:
        conn.execute("""INSERT INTO card_payments(user_id, amount, merchant, card, source, raw, used_on, created_at)
                        VALUES(?, ?, ?, ?, '', ?, ?, ?)""", (uid[user], amount, shop, card, f'{card} {amount}원 {shop}', day, created_at or ago(60)))


def notice(amount, shop, pay_amount=0, card='삼성카드', created_at=None, user='지은'):
    with storage._db() as conn, conn:
        conn.execute("""INSERT INTO card_discounts(user_id, amount, pay_amount, merchant, card, raw, used_on, created_at)
                        VALUES(?, ?, ?, ?, ?, ?, ?, ?)""", (uid[user], amount, pay_amount, shop, card, f'[{card}] {amount}원 할인', day,
                                                            created_at or ago(60)))


def summary():
    code, d = call('/api/ledger/cards', cookie=jieun)
    assert code == 200, d
    return next(c for c in d['cards'] if c['id'] == samsung)['summary']


def ben(name):
    return next(b for b in summary()['benefits'] if b['name'] == name)


def inbox_count():
    with storage._db() as conn:
        return conn.execute("SELECT COUNT(*) FROM ledger_inbox WHERE user_id = ?", (uid['지은'],)).fetchone()[0]


# ---- 할인 알림은 대기함(가계부)에 안 들어가고 card_discounts에, 같은 글이 또 오면 duplicate
put(149328, '스타벅스 역삼')                                    # 결제 알림 (어림하면 14,932 → 한도 5,000)
assert ben('스타벅스 10%')['discount'] == 5000
code, reply = call(hook, {'text': STAR, 'app': '카카오톡'})
assert code == 200 and reply == {'success': True, 'result': 'discount'}, reply
assert call(hook, {'text': STAR, 'app': '카카오톡'})[1]['result'] == 'duplicate'
assert inbox_count() == 0
b = ben('스타벅스 10%')
# 그 결제는 알림 금액으로만 (10% 어림 14,932를 더하지 않음)
assert (b['discount'], b['notices'], b['estimated'], b['alert_discount']) == (1493, 1, 0, 1493), b

# ---- 알림이 안 온 결제는 어림해서 더함, 한도까지
put(20000, '스타벅스 선릉')
b = ben('스타벅스 10%')
assert (b['discount'], b['notices'], b['estimated']) == (3493, 1, 1), b
put(40000, '스타벅스 강남')
assert ben('스타벅스 10%')['discount'] == 5000

# ---- 결제금액이 없는 알림은 가게 이름으로 결제를 찾음
put(30000, '쿠팡')
notice(1500, '쿠팡(주)')
b = ben('쿠팡 10%')
assert (b['discount'], b['notices'], b['estimated']) == (1500, 1, 0), b

# ---- 어느 혜택에도 안 맞는 알림은 기타 할인, SFC(GS25) 알림도 hook으로
assert call(hook, {'text': SFC})[1]['result'] == 'discount'
s = summary()
assert (s['other_discount'], s['other_count']) == (122, 1), s

# ---- 실적이 모자란 혜택도 알림은 셈 (어림은 안 함)
put(20000, 'CGV 강남')
b = ben('영화 큰 혜택')
assert (b['active'], b['discount'], b['countable']) == (False, 0, True), b
notice(7000, 'CGV 강남', 20000)
b = ben('영화 큰 혜택')
assert (b['active'], b['discount'], b['notices']) == (False, 7000, 1), b

# ---- 고정 할인: 알림이 오면 알림 금액만 (5,000 어림 안 함)
put(55000, 'SKT 요금')
assert ben('통신비')['discount'] == 5000
notice(3000, 'SKT', 55000)
assert ben('통신비')['discount'] == 3000

# ---- 받은 할인 직접 넣기: 넣기 전에 온 알림은 넣은 금액에 든 것으로, 넣은 뒤 알림만 더함
assert call('/api/ledger/cards', {'action': 'manual', 'id': samsung, 'month': this_month, 'discounts': {'쿠팡 10%': 2000}}, jieun)[0] == 200
assert ben('쿠팡 10%')['discount'] == 2000
put(8000, '쿠팡 로켓', created_at=ago(-1))                   # 넣은 뒤 결제와 그 할인 알림
notice(800, '쿠팡', 8000, created_at=ago(-1))
b = ben('쿠팡 10%')
assert (b['discount'], b['notices'], b['estimated'], b['alert_discount']) == (2800, 1, 0, 2300), b
put(5000, '쿠팡이츠', created_at=ago(-1))                    # 넣은 뒤 결제, 알림 없음 → 500 어림
b = ben('쿠팡 10%')
assert (b['discount'], b['notices'], b['estimated']) == (3300, 1, 1), b

# ---- 다른 카드·다른 사람의 알림은 안 셈
notice(9999, '스타벅스', card='현대카드')
notice(9999, '스타벅스', user='민수')
assert ben('스타벅스 10%')['discount'] == 5000 and summary()['other_discount'] == 122
print('OK')
