"""카드 목록의 '최근 실적'·'할인' 줄은 같은 결제 기준 (cards.js latestPay): 가장 최근 결제의 실적과 그 결제에 온 할인 알림
(없으면 어림한 할인 예상, 둘 다 없으면 '할인 없음 (까닭)'). 앞 결제에 온 할인 알림은 목록에 안 보임. 할인 알림은 카드를 열기 전까지 '새로'"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import tempfile, threading, socket, time
from datetime import date
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', ADMIN_PASSWORD='Secr3t!', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, ledger, cards
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()

ledger.people()
with storage._db() as conn:
    me = conn.execute("SELECT id FROM ledger_users WHERE is_admin = 1").fetchone()[0]
user = {'id': me}
cards.discount_push = lambda *a: None
cards.add_card(user, {'name': '삼성 iD', 'aliases': ['삼성카드'], 'basis': 'this', 'start_day': 1,
                      'benefits': [{'name': '스타벅스 30%', 'min': 0, 'shops': ['스타벅스'], 'rate': 30, 'limit': 10000},
                                   {'name': '쿠팡 10%', 'min': 0, 'shops': ['쿠팡'], 'rate': 10, 'limit': 10000}]})
day = date.today().isoformat()


def put(amount, shop, hhmm):
    with storage._db() as conn, conn:
        conn.execute("""INSERT INTO card_payments(user_id, amount, merchant, card, source, raw, used_on, used_time, is_cancel, created_at)
                        VALUES(?, ?, ?, '삼성카드', '', 'x', ?, ?, 0, ?)""", (me, amount, shop, day, hhmm, storage._now()))


def notice(amount, pay, shop):
    with storage._db() as conn, conn:
        conn.execute("""INSERT INTO card_discounts(user_id, amount, pay_amount, merchant, card, source, raw, used_on, created_at)
                        VALUES(?, ?, ?, ?, '삼성카드', '', ?, ?, ?)""", (me, amount, pay, shop, f'{shop} 할인', day, storage._now()))


o = Options()
for a in ['--headless=new', '--window-size=390,900']:
    o.add_argument(a)
d = Chrome(options=o)
js = d.execute_script


def lines():
    d.get(BASE + '/cards/'); time.sleep(1.2)
    return js("return [...document.querySelectorAll('#cards .got')].map(e => e.textContent.replace(/\\s+/g, ' ').trim())")


try:
    d.get(BASE + '/cards/'); time.sleep(.8)
    js("localStorage.setItem('admin_token', arguments[0])", web_server.ADMIN_TOKEN)
    # ---- 스타벅스 결제에 할인 알림: 두 줄 모두 스타벅스, 할인은 '새로'
    put(6000, '스타벅스 강남', '09:10')
    notice(1800, 6000, '스타벅스')
    got = lines()
    assert len(got) == 2 and all('스타벅스 강남' in g for g in got), got
    assert '+6,000원 실적' in got[0] and '1,800원 할인 받음' in got[1] and '새로' in got[1], got
    # ---- 뒤에 한 이마트 결제: 실적 줄은 이마트, 할인 줄은 '할인 없음 (할인 가게 아님)' (앞 결제의 할인 알림은 안 보임)
    put(23000, '이마트 역삼', '10:00')
    got = lines()
    assert len(got) == 2 and '+23,000원 실적' in got[0] and all('이마트 역삼' in g for g in got), got
    assert got[1].startswith('할인 없음 (할인 가게 아님)') and '할인 받음' not in got[1], got
    assert js("return document.querySelectorAll('#cards .got.no-disc').length") == 1
    # 실적 줄과 같은 왼쪽 정렬·여백 (빈 목록 안내 .none의 가운데 정렬이 붙던 것)
    box = js("const [a, b] = document.querySelectorAll('#cards .got'); const s = getComputedStyle(b); "
             "return [s.textAlign, s.paddingTop, getComputedStyle(a).paddingTop, b.querySelector('span').getBoundingClientRect().left - b.getBoundingClientRect().left, "
             "a.querySelector('span').getBoundingClientRect().left - a.getBoundingClientRect().left]")
    assert box[0] != 'center' and box[1] == box[2] and abs(box[3] - box[4]) < 1, box
    # ---- 알림이 안 온 쿠팡 결제: 실적 줄과 같은 쿠팡의 할인 예상
    put(20000, '쿠팡', '11:00')
    got = lines()
    assert len(got) == 2 and all('쿠팡' in g for g in got) and '2,000원 할인 예상' in got[1], got
    # ---- 쿠팡 할인 알림이 오면 받음으로, 카드를 열어 보면 '새로'가 빠짐
    notice(1500, 20000, '쿠팡')
    got = lines()
    assert '1,500원 할인 받음' in got[1] and '새로' in got[1], got
    js("document.querySelector('#cards [data-id], #cards button').click()"); time.sleep(1)
    got = lines()
    assert '1,500원 할인 받음' in got[1] and '새로' not in got[1], got
    print('카드 목록 실적·할인 줄 OK')
finally:
    d.quit()
