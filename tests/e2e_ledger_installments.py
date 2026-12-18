"""가계부 할부 화면: 입력 창의 '💳 할부'(지출만, 고르면 한 달 몫) → 내역 줄의 '3개월 할부' → '할부 나눠 보기'(할부 기록이 있을 때만,
이 기기에 기억) → 다음 달에 '할부 2/3'와 한 몫, 누르면 전체 금액·결제한 날로 고치기 → 월별 합계도 나눠서 → 일시불로 되돌리기,
확인할 결제의 'N개월 할부', 휴대폰 넘침 없음. 스크린샷은 tests/_shots/ledger_installments/"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import tempfile, threading, socket, time
from datetime import date
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, ledger
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

SHOTS = common.shot_dir('ledger_installments')
storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
T = date.today()
DAY = T.replace(day=10).isoformat()     # 이 달 10일 (다음 달에도 같은 날이 있게)
NEXT = (T.replace(day=1) + __import__('datetime').timedelta(days=32)).replace(day=10)

o = Options()
for a in ['--headless=new', '--window-size=1280,900']:
    o.add_argument(a)
d = Chrome(options=o)
d.execute_cdp_cmd('Page.addScriptToEvaluateOnNewDocument', {'source':
    "const mm = window.matchMedia.bind(window); window.matchMedia = q => /pointer:\\s*coarse/.test(q) ? mm('(max-width: 0px)') : mm(q);"})
js = d.execute_script
vis = lambda i: js(f"const e = document.getElementById('{i}'); return !!e && !e.hidden && e.offsetHeight > 0")
txt = lambda i: js(f"return document.getElementById('{i}').textContent.replace(/\\s+/g, ' ').trim()")
def typ(i, v):
    js("const e = document.getElementById(arguments[0]); e.value = arguments[1]; e.dispatchEvent(new Event('input', {bubbles: true}))", i, v)
def pick(i, v):
    js("const e = document.getElementById(arguments[0]); e.value = arguments[1]; e.dispatchEvent(new Event('change', {bubbles: true}))", i, v)
def click(sel):
    js("document.querySelector(arguments[0]).click()", sel)
def shot(name):
    d.save_screenshot(os.path.join(SHOTS, name + '.png'))
def entries():
    with storage._db() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM ledger_entries ORDER BY id")]
def row_text(entry_id):
    return js(f"const e = document.querySelector('#list [data-entry=\"{entry_id}\"]'); return e ? e.textContent.replace(/\\s+/g, ' ').trim() : null")
try:
    token = common.admin_device(d, BASE)
    d.get(BASE + '/ledger/'); time.sleep(1)
    js("localStorage.setItem('admin_token', arguments[0]); localStorage.removeItem('ledgerSplit')", token)
    d.get(BASE + '/ledger/'); time.sleep(2)
    assert vis('app')
    # 할부 기록이 없으면 나눠 보기 단추도 없음
    assert not vis('inst-split')

    # ---- 입력 창: 지출이면 '💳 할부' (처음엔 일시불), 고르면 한 달 몫
    click('#fab'); time.sleep(.3)
    assert vis('inst-row') and js("return document.getElementById('inst').value") == '1' and txt('inst-per') == ''
    typ('amount', '100000'); pick('inst', '3')
    assert txt('inst-per') == '월 33,334원, 다음 달부터 33,333원', txt('inst-per')
    typ('amount', '90000')
    assert txt('inst-per') == '월 30,000원', txt('inst-per')
    typ('amount', '100000'); typ('memo', '냉장고')
    pick('used-on', DAY)
    shot('1_entry_installment')
    # 수입으로 바꾸면 할부 칸이 숨음
    click('#kind-income'); time.sleep(.2)
    assert not vis('inst-row')
    click('#kind-expense'); time.sleep(.2)
    assert vis('inst-row') and js("return document.getElementById('inst').value") == '3'
    click('#save'); time.sleep(1.2)
    assert not vis('sheet-wrap')
    e = entries()[-1]
    assert (e['amount'], e['installments'], e['used_on']) == (100000, 3, DAY), e
    assert '3개월 할부' in row_text(e['id']) and '100,000원' in row_text(e['id']), row_text(e['id'])

    # ---- 나눠 보기 단추가 생김 → 켜면 이 달은 첫 몫 '할부 1/3'
    assert vis('inst-split') and js("return document.getElementById('inst-split').getAttribute('aria-pressed')") == 'false'
    click('#inst-split'); time.sleep(1)
    assert js("return document.getElementById('inst-split').classList.contains('on')")
    assert js("return localStorage.getItem('ledgerSplit')") == '1'
    assert '할부 1/3' in row_text(e['id']) and '33,334원' in row_text(e['id']), row_text(e['id'])
    assert '33,334' in txt('m-ex'), txt('m-ex')
    shot('2_split_this_month')
    # 다음 달: '할부 2/3', 33,333원 (결제하지 않은 달에도 보임)
    click('#next'); time.sleep(1.2)
    assert '할부 2/3' in row_text(e['id']) and '33,333원' in row_text(e['id']), row_text(e['id'])
    shot('3_split_next_month')
    # 나눈 줄을 누르면 원래 기록(전체 금액·결제한 날·3개월)으로 고치기
    click(f'#list [data-entry="{e["id"]}"]'); time.sleep(.6)
    assert vis('sheet-wrap') and js("return document.getElementById('amount').value") == '100,000'
    assert js("return document.getElementById('used-on').value") == DAY and js("return document.getElementById('inst').value") == '3'
    # 6개월로 바꿔 저장 → 다음 달 몫 16,666원
    pick('inst', '6')
    assert txt('inst-per') == '월 16,670원, 다음 달부터 16,666원', txt('inst-per')
    click('#save'); time.sleep(1.5)
    assert entries()[-1]['installments'] == 6 and entries()[-1]['amount'] == 100000
    assert '할부 2/6' in row_text(e['id']) and '16,666원' in row_text(e['id']), row_text(e['id'])

    # ---- 새로 열어도 나눠 보기 그대로 (이 기기에 기억), 끄면 결제한 달에 전체 금액
    d.refresh(); time.sleep(2)
    assert js("return document.getElementById('inst-split').classList.contains('on')")
    assert '할부 1/6' in row_text(e['id'])   # 새로 열면 이 달
    click('#inst-split'); time.sleep(1.2)
    assert '6개월 할부' in row_text(e['id']) and '100,000원' in row_text(e['id']), row_text(e['id'])
    click('#next'); time.sleep(1.2)
    assert row_text(e['id']) is None

    # ---- 월별 합계도 나눠 보기를 따름
    click('#views [data-view="cal"]'); time.sleep(.4)
    click('#tot-seg [data-tot="month"]'); time.sleep(1.2)
    off = txt('mtable')
    click('#inst-split'); time.sleep(1.5)
    on = txt('mtable')
    assert off != on and '16,666' in on, (off, on)   # 다음 달이 있는 해: 나눠 보면 달마다 16,666원
    shot('4_year_split')
    click('#views [data-view="list"]'); time.sleep(.3)

    # ---- 일시불로 되돌리기
    click('#prev'); time.sleep(1.2)
    click(f'#list [data-entry="{e["id"]}"]'); time.sleep(.6)
    pick('inst', '1')
    assert txt('inst-per') == ''
    click('#save'); time.sleep(1.5)
    assert entries()[-1]['installments'] == 1
    assert '할부' not in row_text(e['id']) and '100,000원' in row_text(e['id'])
    assert vis('inst-split')    # 할부 기록은 없어도 켜 둔 동안은 단추가 남음 (끌 수 있게)

    # ---- 확인할 결제: 알림에 할부가 있으면 'N개월 할부', 확정하면 할부 기록
    me = {'id': entries()[-1]['user_id'], 'name': '임기범', 'admin': True}
    key = ledger.create_hook_key(me)
    assert ledger.receive_hook(key, f'[신한카드] 승인 임*범 600,000원 할부 6개월 {T.month}/{T.day} 15:00 하이마트') in ('saved', 'sent')
    d.refresh(); time.sleep(2.5)
    assert '6개월 할부' in txt('inbox'), txt('inbox')
    shot('5_inbox')

    # ---- 휴대폰: 넘침 없음
    d.set_window_size(390, 844); time.sleep(.5)
    d.refresh(); time.sleep(2)
    click('#fab'); time.sleep(.3)
    pick('inst', '12'); typ('amount', '1200000')
    assert vis('inst-row') and txt('inst-per') == '월 100,000원'
    assert js("return document.documentElement.scrollWidth <= innerWidth")
    shot('6_mobile_entry')
    assert not [m for m in d.get_log('browser') if m['level'] == 'SEVERE'], d.get_log('browser')
    print('LEDGER INSTALLMENTS OK')
finally:
    d.quit()
    srv.shutdown()
