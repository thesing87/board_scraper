"""카드 실적 화면(/cards/): 카드 없을 때 안내 → 카드 더하기(최근 알림의 카드 이름, 실적 구간) → 목록(구간 막대·남은 금액) →
카드 하나(결제 빼기·다른 카드로) → 혜택만 넣은 카드 → 카드에 안 붙은 결제 고르기 → 설정(알림·홈) → 목록에서 카드 끌어 순서 바꾸기 → 홈 탭의 카드 실적 → 휴대폰 넘침 없음"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
from common import shot_dir
import tempfile, threading, socket, time
from datetime import date
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, ledger, cards, ledger_parse
from selenium.webdriver import Chrome, ActionChains
from selenium.webdriver.chrome.options import Options

storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
SHOTS = shot_dir('cards')

ledger.people()
with storage._db() as conn:
    me = conn.execute("SELECT id FROM ledger_users WHERE is_admin = 1").fetchone()[0]
today = date.today()
md = f'{today.month}/{today.day}'


def pay(amount, shop, card='삼성카드', minute=0, cancel=False):
    text = f'[{card}] 임*범님 {md} 12:{minute:02d} {amount:,}원 {"승인취소" if cancel else "일시불"} {shop}'
    with storage._db() as conn, conn:
        ledger._store_notice(conn, me, text, ledger_parse.parse(text), card)
        cards.sync_user(conn, me)


pay(132800, '이마트 성수점', minute=1)
pay(54300, '쿠팡', minute=2)
pay(6100, '스타벅스 강남R점', minute=3)
pay(19000, '컬쳐랜드 상품권', minute=4)
pay(8500, '김밥천국 역삼점', card='하나카드', minute=5)
pay(39500, '무신사', minute=6, cancel=True)

o = Options()
for a in ['--headless=new', '--window-size=390,900']:
    o.add_argument(a)
d = Chrome(options=o)
js = d.execute_script
vis = lambda i: js(f"const e = document.getElementById('{i}'); return !!e && !e.hidden && e.offsetHeight > 0")
txt = lambda i: js(f"return document.getElementById('{i}').textContent.replace(/\\s+/g, ' ').trim()")
click = lambda sel: js("document.querySelector(arguments[0]).click()", sel)
def typ(sel, value):
    js("const e = document.querySelector(arguments[0]); e.focus(); e.value = arguments[1]; e.dispatchEvent(new Event('input', {bubbles: true})); e.blur(); "
       "e.dispatchEvent(new FocusEvent('focusout', {bubbles: true}))", sel, value)
overflow = lambda: js("return document.documentElement.scrollWidth > window.innerWidth + 1")
try:
    d.get(BASE + '/cards/'); time.sleep(1.2)
    assert vis('auth') and not vis('app')
    js("localStorage.setItem('admin_token', arguments[0])", common.admin_device(d, BASE))
    d.refresh(); time.sleep(1.5)
    # ---- 카드가 없으면 안내 (최근 알림의 카드 이름)
    assert vis('list-view') and '카드를 더해 주세요' in txt('cards') and '삼성카드' in txt('cards') and '하나카드' in txt('cards'), txt('cards')
    assert txt('me') == '임기범' and not vis('add-btn')
    d.save_screenshot(os.path.join(SHOTS, '1-empty.png'))
    # ---- 카드 더하기: 최근 알림 이름을 누르면 알림 이름·카드 이름, 실적 구간 둘
    click('[data-new]'); time.sleep(.4)
    assert vis('edit-view') and js("return location.hash") == '#new' and '임기범' in txt('e-who')
    click('#e-sugg [data-sugg="삼성카드"]'); time.sleep(.1)
    assert js("return document.getElementById('e-name').value") == '삼성카드' and '삼성카드' in txt('edit-view')
    typ('#e-name', '삼성 taptap O')
    click('#e-add-tier'); typ('[data-tier="0"][data-f="amount"]', '300000'); typ('[data-tier="0"][data-f="note"]', '커피 30% · 할인 월 1만원')
    click('#e-add-tier'); typ('[data-tier="1"][data-f="amount"]', '500000')
    # 새 구간을 더하면 앞 구간은 한 줄 요약으로 접힘 ('30만 이상 · 받는 혜택')
    assert '30만 이상' in txt('e-tiers') and '커피 30%' in txt('e-tiers'), txt('e-tiers')
    js("const i = document.querySelector('[data-chip-in=\"excludes\"]'); i.value = '상품권'"); click('[data-chip-add="excludes"]')
    d.save_screenshot(os.path.join(SHOTS, '2-edit.png'))
    assert not overflow()
    click('#e-save'); time.sleep(1.2)
    assert vis('detail-view') and js("return location.hash").startswith('#c'), txt('edit-msg')
    # 이마트 132,800 + 쿠팡 54,300 + 스타벅스 6,100 − 무신사 39,500 (상품권 19,000은 실적에서 뺌) = 153,700
    assert '153,700 원 실적' in txt('detail') and '실적 제외 19,000원' in txt('detail') and '30만까지 146,300원' in txt('detail'), txt('detail')
    assert '다음 달 받는 혜택' in txt('detail') and '커피 30%' in txt('detail')
    d.save_screenshot(os.path.join(SHOTS, '3-detail.png'))
    # ---- 결제를 누르면 실적에서 빼기
    click('#detail .pay[data-pay] .m'); time.sleep(.2)
    js("[...document.querySelectorAll('#detail .pay')].find(p => p.textContent.includes('쿠팡')).click()"); time.sleep(.2)
    click('#detail [data-ex="out"]'); time.sleep(1)
    assert '99,400 원 실적' in txt('detail') and '직접 뺌' in txt('detail'), txt('detail')
    js("[...document.querySelectorAll('#detail .pay')].find(p => p.textContent.includes('쿠팡')).click()"); time.sleep(.2)
    click('#detail [data-ex="auto"]'); time.sleep(1)
    assert '153,700 원 실적' in txt('detail')
    # ---- 목록: 구간 막대와 남은 금액, 하나카드 결제는 안 붙음
    d.back(); time.sleep(.6)
    assert vis('list-view') and '153,700원' in txt('cards') and '30만까지 146,300원' in txt('cards') and '다음 달 혜택' in txt('cards'), txt('cards')
    assert '카드에 안 붙은 결제 1건' in txt('loose-note')
    # ---- 혜택만 넣은 카드
    click('#add-btn'); time.sleep(.3)
    click('#e-sugg [data-sugg="하나카드"]'); typ('#e-name', '하나 원더')
    click('#e-basis [data-v="this"]')
    click('#e-add-ben'); typ('[data-ben="0"][data-f="icon"]', '🍙'); typ('[data-ben="0"][data-f="name"]', '분식 10%'); typ('[data-ben="0"][data-f="min"]', '5000')
    js("const i = document.querySelector('[data-chip-in=\"shops:0\"]'); i.value = '김밥'"); click('[data-chip-add="shops:0"]')
    typ('[data-ben="0"][data-f="rate"]', '10'); typ('[data-ben="0"][data-f="limit"]', '5000')
    typ('[data-ben="0"][data-f="min_pay"]', '1000')            # 결제 한 번에 1,000원 이상 (김밥 8,500원은 할인)
    d.save_screenshot(os.path.join(SHOTS, '4a-benefit-open.png'))
    click('#e-add-ben')
    assert '1,000원 이상 결제' in txt('e-benefits'), txt('e-benefits')
    typ('[data-ben="1"][data-f="name"]', '통신비'); typ('[data-ben="1"][data-f="min"]', '300000')
    d.save_screenshot(os.path.join(SHOTS, '4-edit-benefit.png'))
    assert not overflow()
    click('#e-save'); time.sleep(1.2)
    assert vis('detail-view') and '분식 10%' in txt('detail') and '850 / 5,000원' in txt('detail') and '이번 달 할인' in txt('detail') and '30만까지 291,500원' in txt('detail'), txt('detail')
    d.save_screenshot(os.path.join(SHOTS, '5-detail-benefit.png'))
    d.back(); time.sleep(.6)
    assert '카드에 안 붙은' not in txt('loose-note')
    d.save_screenshot(os.path.join(SHOTS, '6-list.png'))
    assert not overflow()
    # ---- 하나카드 결제를 삼성으로 옮기면 하나는 0, 삼성 실적에 더해짐
    click('.cc[data-card]:last-child'); time.sleep(.4)
    js("document.querySelector('#detail .pay').click()"); time.sleep(.2)
    sid = js("return document.querySelector('#detail [data-move] option[value]:not([value=\"\"]):not([value=\"0\"])').value")
    js("const s = document.querySelector('#detail [data-move]'); s.value = arguments[0]; s.dispatchEvent(new Event('change', {bubbles: true}))", sid); time.sleep(1)
    assert '0 원 실적' in txt('detail') and '이 기간에 읽은 결제가 없어요' in txt('detail'), txt('detail')
    d.back(); time.sleep(.6)
    assert '162,200원' in txt('cards'), txt('cards')
    # ---- 설정: 홈 카드 끄기 (카드 순서는 설정에 없음)
    click('#set-btn'); time.sleep(.4)
    assert vis('set-view') and '카드 순서' not in txt('set-view')
    click('[data-set="home"]'); time.sleep(1)
    with storage._db() as conn:
        assert conn.execute("SELECT home FROM card_settings WHERE user_id = ?", (me,)).fetchone()[0] == 0
    click('[data-set="home"]'); time.sleep(1)
    # 알림 네 가지 (settings.js): 누르면 서버에 저장
    click('[data-al="goal"]'); time.sleep(.8)
    with storage._db() as conn:
        assert tuple(conn.execute("SELECT line, goal, home FROM card_settings WHERE user_id = ?", (me,)).fetchone()) == (1, 0, 1)
    click('[data-al="goal"]'); time.sleep(.6)
    d.save_screenshot(os.path.join(SHOTS, '7-settings.png'))
    d.back(); time.sleep(.6)
    # ---- 목록: 제목 줄 ↕ → 같은 목록에서 카드가 이름·막대 한 칸으로 줄고, 둘째 카드 손잡이를 맨 위로 끌어 놓으면 저장, '완료'로 펼침
    assert vis('list-top') and vis('add-btn') and vis('order-btn') and vis('set-btn') and not vis('order-top')
    click('#order-btn'); time.sleep(.3)
    assert vis('order-top') and vis('order-hint') and not vis('list-top') and not vis('sum') and vis('cards')
    assert txt('cards').startswith('삼성') and js("return document.querySelectorAll('#cards .oc').length") == 2, txt('cards')
    assert js("return document.querySelectorAll('#cards .oc .bar').length") >= 1 and not js("return !!document.querySelector('#cards .state, #cards .disc-box')")
    grip = d.find_elements('css selector', '#cards .oc .grip')[1]
    ActionChains(d).click_and_hold(grip).pause(.1).move_by_offset(0, -30).pause(.1).move_by_offset(0, -40).pause(.1).release().perform()
    time.sleep(.3)
    d.save_screenshot(os.path.join(SHOTS, '7-order.png'))
    time.sleep(1)
    assert txt('cards').startswith('하나 원더'), txt('cards')
    with storage._db() as conn:
        assert conn.execute("SELECT name FROM cards WHERE user_id = ? ORDER BY position LIMIT 1", (me,)).fetchone()[0] == '하나 원더'
    assert not overflow()
    click('#order-done'); time.sleep(.3)
    assert vis('list-top') and vis('sum') and not vis('order-top') and js("return document.querySelector('#cards .cc b').textContent") == '하나 원더'
    d.save_screenshot(os.path.join(SHOTS, '7-list-top.png'))
    assert not overflow()
    # ---- 홈 탭: 이번 달 카드 실적
    d.get(BASE + '/yeye/'); time.sleep(2)
    assert vis('perf-card') and '하나 원더' in txt('perf-body') and '30만까지 137,800' in txt('perf-body'), txt('perf-body')
    d.save_screenshot(os.path.join(SHOTS, '8-home.png'))
    # ---- 전월 실적 카드로 바꾸면 홈에 '실적 부족', '못 채워도 혜택 세기'를 켜면 남은 한도
    with storage._db() as conn:
        hid = conn.execute("SELECT id FROM cards WHERE name = '하나 원더'").fetchone()[0]
        conn.execute("UPDATE card_payments SET assigned = NULL")
        conn.commit()
    for on in (False, True):
        d.get(BASE + f'/cards/#e{hid}'); d.refresh(); time.sleep(1.2)
        if not on:
            assert not vis('e-always-row')      # 이번 달 실적 카드에는 없음
            click('#e-basis [data-v="prev"]')
        assert vis('e-always-row')
        if on:
            click('#e-always')
        d.save_screenshot(os.path.join(SHOTS, f'9-always-{int(on)}.png'))
        assert not overflow()
        click('#e-save'); time.sleep(1.2)
        d.get(BASE + '/yeye/'); time.sleep(2)
        t = txt('perf-body')
        assert '분식 10%' in t and ('4,150원 남음' in t if on else '실적 부족' in t), t
        assert '통신비' not in t                  # 한도 없는 혜택은 안 나옴
        js("document.getElementById('perf-card').scrollIntoView({block: 'center'})")
        d.save_screenshot(os.path.join(SHOTS, f'10-home-{int(on)}.png'))
        assert not overflow()
    # ---- 모든 가게: 켜면 할인 가게 칸이 없어지고 저장됨, 단계가 나뉜 혜택은 맨 위만 (못 채워도 세는 카드)
    d.get(BASE + f'/cards/#e{hid}'); d.refresh(); time.sleep(1.2)
    click('[data-ben-open="0"]'); time.sleep(.2)              # 혜택은 한 줄 요약으로 접혀 있음
    click('[data-ben-all-v="0"][data-v="1"]'); time.sleep(.3)
    assert not js("return !!document.querySelector('[data-chip-in=\"shops:0\"]')")
    click('#e-add-ben'); typ('[data-ben="2"][data-f="name"]', '분식 20%'); typ('[data-ben="2"][data-f="min"]', '600000')
    typ('[data-ben="2"][data-f="rate"]', '20'); typ('[data-ben="2"][data-f="limit"]', '20000')
    js("document.getElementById('e-benefits').scrollIntoView({block: 'center'})")
    d.save_screenshot(os.path.join(SHOTS, '11-all-shops.png'))
    assert not overflow()
    click('#e-save'); time.sleep(1.2)
    t = js("return document.querySelector('#detail .disc-box').innerText")
    assert '분식 20%' in t and '분식 10%' not in t and '1,700 / 20,000원' in t, t
    assert '분식 10%' in txt('detail')            # 목표 목록에는 남음
    js("document.querySelector('#detail .disc-box').scrollIntoView({block: 'center'})")
    d.save_screenshot(os.path.join(SHOTS, '12-detail-discounts.png'))
    assert not overflow()
    # ---- 예전 주소 /card/ → 카드
    d.get(BASE + '/card/'); time.sleep(1.2)
    assert d.current_url.endswith('/cards/') and vis('list-view')
    print('카드 화면 OK')
finally:
    d.quit()
