"""카드 하나 화면의 '묶음으로 빼기': 결제를 누르고 '묶음으로 빼기' → 알림 글 낱말을 골라 묶음(붙은 낱말은 한 덩어리, 떨어지면 …)을 만들면 이번 기간에 빠질 결제와 실적 미리보기 →
'실적에서 빼기'로 저장하면 그 결제들에 '실적 제외 묶음' 표시, 카드 설정의 '실적에서 뺄 묶음' 칩 → 칩을 지우고 저장하면 다시 실적 → 휴대폰 넘침 없음"""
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
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
SHOTS = shot_dir('card_exclude_words')

ledger.people()
with storage._db() as conn:
    me = conn.execute("SELECT id FROM ledger_users WHERE is_admin = 1").fetchone()[0]
today = date.today()
md = f'{today.month}/{today.day}'


def pay(amount, shop, minute, extra=''):
    text = f'[신한카드] 임*범님 {md} 12:{minute:02d} {amount:,}원 일시불 {extra}{shop}'
    with storage._db() as conn, conn:
        ledger._store_notice(conn, me, text, ledger_parse.parse(text), '신한카드')
        cards.sync_user(conn, me)


pay(48200, 'AMAZON.COM', 1, '해외 ')
pay(14000, 'APPLE.COM', 2, '해외 ')
pay(20000, '스타벅스 역삼점', 3)
cid = cards.add_card({'id': me}, {'name': '신한 Deep', 'aliases': ['신한카드'], 'basis': 'this', 'start_day': 1,
                                  'tiers': [{'amount': 300000, 'note': ''}]})

o = Options()
for a in ['--headless=new', '--window-size=390,900']:
    o.add_argument(a)
d = Chrome(options=o)
js = d.execute_script
vis = lambda i: js(f"const e = document.getElementById('{i}'); return !!e && !e.hidden && e.offsetHeight > 0")
txt = lambda i: js(f"return document.getElementById('{i}').textContent.replace(/\\s+/g, ' ').trim()")
click = lambda sel: js("document.querySelector(arguments[0]).click()", sel)
overflow = lambda: js("return document.documentElement.scrollWidth > window.innerWidth + 1")
perf = lambda: next(c for c in cards.state({'id': me})['cards'] if c['id'] == cid)['summary']['perf']
try:
    d.get(BASE + '/cards/'); time.sleep(1.2)
    js("localStorage.setItem('admin_token', arguments[0])", common.admin_device(d, BASE))
    d.refresh(); time.sleep(1.5)
    click(f'[data-card="{cid}"]'); time.sleep(1)
    assert vis('detail-view'), txt('list-view')[:300]
    assert perf() == 82200
    # ---- 결제를 누르면 '묶음으로 빼기' → 알림 글 낱말
    pid = js("return [...document.querySelectorAll('#detail [data-pay]')].find(b => b.textContent.includes('AMAZON')).dataset.pay")
    click(f'#detail [data-pay="{pid}"]'); time.sleep(.2)
    acts = js("return document.querySelector(arguments[0]).textContent", f'#detail [data-for="{pid}"]').replace(' ', '')
    assert acts.startswith('실적에서빼기이결제만묶음으로'), acts
    assert js("return document.querySelector('#detail .ex-row').offsetHeight < 40"), '버튼 줄이 한 줄'
    click(f'#detail [data-for="{pid}"] [data-words]'); time.sleep(.2)
    assert '이 알림에서 뺄 낱말' in txt('detail'), txt('detail')
    words = js("return [...document.querySelectorAll('#detail [data-word]')].map(b => b.textContent)")
    assert '해외' in words and 'AMAZON.COM' in words and '48,200' not in words, words
    assert js("return document.querySelector('#detail [data-wsave]').disabled")
    pick = lambda w: js("[...document.querySelectorAll('#detail [data-word]')].find(b => b.textContent === arguments[0]).click()", w) or time.sleep(.2)
    clear = lambda: click('#detail [data-wclear]') or time.sleep(.2)
    group = lambda: js("return document.querySelector('#detail .wgroup b').textContent")
    # ---- '해외' 하나: 이번 기간에 빠질 결제 둘과 실적 미리보기
    pick('해외')
    t = txt('detail')
    assert group() == '해외' and '이 묶음이 든 결제 · 이번 기간 2건' in t and '82,200 → 20,000원' in t and 'APPLE.COM' in t, t
    assert js("return document.querySelector('#detail .raw mark').textContent") == '해외'
    # ---- 붙은 낱말은 한 덩어리: '해외' + 'AMAZON.COM' → AMAZON 결제 하나만
    pick('AMAZON.COM')
    t = txt('detail')
    assert group() == '해외 AMAZON.COM' and '이번 기간 1건' in t and '82,200 → 34,000원' in t, t
    assert js("return document.querySelectorAll('#detail .raw mark').length") == 2
    assert not overflow()
    js("document.querySelector('#detail .wsheet').scrollIntoView({block: 'center'})"); time.sleep(.2)
    d.save_screenshot(os.path.join(SHOTS, '1-pick.png'))
    js("document.querySelector('#detail .pay-acts').scrollIntoView({block: 'center'})"); time.sleep(.2)
    d.save_screenshot(os.path.join(SHOTS, '0-acts.png'))
    # ---- 흔한 낱말만 고르면 안내
    clear(); pick('일시불')
    assert '거의 모든 결제 알림' in txt('detail'), txt('detail')
    # ---- 떨어진 낱말은 '…': '신한카드 … AMAZON.COM'
    clear(); pick('AMAZON.COM'); pick('신한카드')
    assert group() == '신한카드 … AMAZON.COM' and '이번 기간 1건' in txt('detail'), group()
    # ---- 저장하면 실적에서 빠지고 표시
    click('#detail [data-wsave]'); time.sleep(1.2)
    assert perf() == 34000
    assert txt('detail').count("실적 제외 묶음 '신한카드 … AMAZON.COM'") == 1, txt('detail')
    assert '이 알림에서 뺄 낱말' not in txt('detail')
    d.save_screenshot(os.path.join(SHOTS, '2-saved.png'))
    # 빠진 결제의 버튼 줄: '실적에서 빠짐' [다시 넣기] [묶음으로]
    click(f'#detail [data-pay="{pid}"]'); time.sleep(.2)
    acts = js("return document.querySelector(arguments[0]).textContent", f'#detail [data-for="{pid}"]').replace(' ', '')
    assert acts.startswith('실적에서빠짐다시넣기묶음으로'), acts
    assert js("const r = document.querySelector('#detail .ex-row'); return r.offsetHeight < 40"), '버튼 줄이 한 줄'
    js("document.querySelector('#detail .pay-acts').scrollIntoView({block: 'center'})"); time.sleep(.2)
    d.save_screenshot(os.path.join(SHOTS, '2b-acts-ex.png'))
    click(f'#detail [data-pay="{pid}"]'); time.sleep(.2)
    # ---- 카드 설정의 '실적에서 뺄 묶음' 칩: 지우고 저장하면 다시 실적
    d.get(BASE + f'/cards/#e{cid}'); time.sleep(1.2)
    assert js("return document.querySelector('[data-chips=\"exclude_words\"]').textContent").startswith('신한카드 … AMAZON.COM')
    d.save_screenshot(os.path.join(SHOTS, '3-edit.png'))
    assert not overflow()
    click('[data-chip-x="exclude_words"]'); time.sleep(.1)
    click('#e-save'); time.sleep(1.2)
    assert perf() == 82200
    assert next(c for c in cards.state({'id': me})['cards'] if c['id'] == cid)['exclude_words'] == []
    # ---- '설정대로' 버튼이 함께 나와도 버튼 줄은 한 줄: 직접 넣은 결제(묶음으로 빠지는데 넣음) · 직접 뺀 결제
    cards.add_exclude_word({'id': me}, cid, '해외')
    with storage._db() as conn, conn:
        ids = {r['merchant']: r['id'] for r in conn.execute("SELECT id, merchant FROM card_payments WHERE user_id = ?", (me,))}
    cards.set_excluded({'id': me}, ids['AMAZON.COM'], False)
    cards.set_excluded({'id': me}, ids['스타벅스 역삼점'], True)
    d.get(BASE + f'/cards/#c{cid}'); d.refresh(); time.sleep(1.5)
    for shop, want, shot in (('AMAZON.COM', '실적에서빼기이결제만묶음으로설정대로', '4-auto-in'), ('스타벅스 역삼점', '실적에서빠짐다시넣기묶음으로설정대로', '5-auto-out')):
        pid = ids[shop]
        click(f'#detail [data-pay="{pid}"]'); time.sleep(.3)
        acts = js("return document.querySelector(arguments[0]).textContent", f'#detail [data-for="{pid}"]').replace(' ', '')
        assert acts.startswith(want), acts
        h = js("return document.querySelector('#detail .ex-row').offsetHeight")
        js("document.querySelector('#detail .pay-acts').scrollIntoView({block: 'center'})"); time.sleep(.2)
        d.save_screenshot(os.path.join(SHOTS, f'{shot}.png'))
        assert h < 40, (shop, h)
        assert not overflow()
        click(f'#detail [data-pay="{pid}"]'); time.sleep(.2)
    print('묶음으로 빼기 화면 OK')
finally:
    d.quit()
