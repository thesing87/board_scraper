"""실거래가 단지 찾아보기 (로그인 없이): 지역 → 단지를 고르면 등록 없이 그 단지의 최근가·면적·그래프·거래(처음 3건, 모두 보기)를 보여 주고,
주소(#find-지역-단지)로 새로고침해도 다시 열림. '관심 단지로 추가'는 로그인이 안 되어 있으면 그 자리에서 암호를 받고 추가 →
찾아보기가 닫히고 관심 단지 목록에 나타남. 이미 있는 단지는 '관심 단지에 있어요'와 남은 면적. 휴대폰 폭에서 가로로 넘치지 않음"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import board_admin
import common  # noqa: F401  (경로)
import tempfile, threading, socket, time
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', APT_API_KEY='test-key')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, apt_trades, apt_store
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import Select

storage.init_db()
months = apt_trades.month_list(apt_trades.SEARCH_MONTHS)
def T(seq, name, area, floor, amount, ym, d=5, canceled=False):
    return {'lawd_cd': '11680', 'apt_seq': seq, 'apt_name': name, 'umd_name': '역삼동', 'area': area, 'floor': floor, 'amount': amount,
            'deal_date': f'{ym[:4]}-{ym[4:]}-{d:02d}', 'build_year': 2005, 'canceled': canceled, 'cancel_date': '', 'dealing': '중개거래'}
book = {months[0]: [T('11680-1', '예시아파트', 84.97, 9, 152000, months[0]), T('11680-2', '옆단지', 59.9, 3, 80000, months[0])],
        months[1]: [T('11680-1', '예시아파트', 84.97, 15, 149000, months[1]), T('11680-1', '예시아파트', 59.5, 2, 110000, months[1])],
        months[3]: [T('11680-1', '예시아파트', 84.97, 15, 155000, months[3]), T('11680-1', '예시아파트', 84.97, 4, 150000, months[3], canceled=True)],
        months[14]: [T('11680-1', '예시아파트', 84.97, 2, 118000, months[14])]}
fetches = []
def fake_fetch(lawd_cd, ym):
    fetches.append((lawd_cd, ym))
    return [dict(t) for t in book.get(ym, [])] if lawd_cd == '11680' else []
apt_trades.fetch_month = fake_fetch
apt_trades.request_sync = lambda: None

with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
SHOTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), '_shots')
os.makedirs(SHOTS, exist_ok=True)

o = Options()
for a in ['--headless=new', '--window-size=1280,900']:
    o.add_argument(a)
d = Chrome(options=o)
# 실거래가는 로그인해야 들어옴 (web_server.py SITE_LOCKED_PAGES). 처음엔 관리자가 아닌 회원(실거래가만 켬)으로
common.member_login(d, BASE, 'member1', ['apt'])
js = d.execute_script
txt = lambda sel: js("const e = document.querySelector(arguments[0]); return e ? e.textContent.replace(/\\s+/g, ' ').trim() : null", sel)
def wait(cond, what, timeout=8):
    end = time.time() + timeout
    while time.time() < end:
        if js('return ' + cond):
            return
        time.sleep(.1)
    raise AssertionError(f'기다리다 끝남: {what}')
def pick_region(text):
    js("const i = document.getElementById('region-input'); i.focus(); i.value = arguments[0]; i.dispatchEvent(new Event('input'))", text)
    wait("document.querySelector('#region-list [data-region]')", '지역 목록')
    js("document.getElementById('region-input').dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter'}))")
    wait("document.querySelector('#complex-select option[value=\"11680-1\"]')", '단지 목록')
def pick_complex(seq):
    Select(d.find_element('id', 'complex-select')).select_by_value(seq)
    wait("document.querySelector('#lookup-view .lookup-name')", '찾아본 단지')
def no_overflow():
    return js("return document.documentElement.scrollWidth <= innerWidth")

try:
    # 1) 로그인 없이 찾아보기: 관리 칸은 닫혀 있고 찾아보기는 맨 위
    d.get(BASE + '/apt/'); time.sleep(1)
    assert js("return !document.getElementById('lookup').hidden && document.getElementById('manage-view').hidden")
    assert js("return document.getElementById('lookup').compareDocumentPosition(document.getElementById('list-view')) & Node.DOCUMENT_POSITION_FOLLOWING")
    assert '단지 찾아보기' in txt('#list-view .empty')
    pick_region('강남')
    assert js("return document.getElementById('region-input').value") == '서울특별시 강남구'
    assert not js("return document.getElementById('complex-filter').hidden")
    pick_complex('11680-1')
    assert txt('.lookup-name') == '예시아파트' and '찾아본 단지' in txt('.lookup-head')
    # 거래가 가장 많은 면적(85㎡)으로 시작: 최근가 15억 2,000, 직전 대비 ▲ 3,000
    assert js("return document.querySelector('[data-larea=\"85\"]').getAttribute('aria-pressed')") == 'true'
    assert txt('#lookup-view .headline .big') == '15억 2,000' and '▲ 3,000' in txt('#lookup-view .headline'), txt('#lookup-view .headline')
    assert js("return document.querySelectorAll('#lookup-chart circle.dot').length") == 4      # 취소된 거래 제외
    assert js("return document.querySelectorAll('.lookup-table tbody tr').length") == 3
    assert txt('[data-showall]') == '거래 5건 모두 보기'
    js("document.querySelector('[data-showall]').click()")
    assert js("return document.querySelectorAll('.lookup-table tbody tr').length") == 5 and txt('[data-showall]') == '접기'
    js("document.querySelector('[data-larea=\"\"]').click()")
    assert js("return document.querySelectorAll('.lookup-table tbody tr').length") == 6       # 펼친 채 모든 면적 (60㎡ 1건 더)
    js("document.querySelector('[data-larea=\"85\"]').click()")
    # 2) 주소에 남아 새로고침해도 다시 열림 (지역 거래는 서버가 받아 둔 것을 씀: 다시 받지 않음)
    assert d.current_url.endswith('#find-11680-11680-1'), d.current_url
    got = len(fetches)
    assert got == apt_trades.SEARCH_MONTHS, got
    d.refresh()
    wait("document.querySelector('#lookup-view .lookup-name')", '새로고침 뒤 찾아본 단지')
    assert txt('.lookup-name') == '예시아파트' and len(fetches) == got
    assert js("return document.getElementById('complex-select').value") == '11680-1'
    # 3) 관심 단지로 추가: 추가할 면적은 보고 있는 85㎡, 관리자가 아니라 '관리자 아이디로 로그인' 링크 (암호 칸은 없음)
    assert js("return document.querySelector('[data-addarea=\"85\"]').getAttribute('aria-pressed')") == 'true'
    assert js("return !document.getElementById('add-pwd') && !document.querySelector('[data-addnow]')")
    assert js("return document.querySelector('.addbar a[data-relogin]').getAttribute('href')") == '/board/?next=/apt/'
    d.save_screenshot(os.path.join(SHOTS, 'apt_lookup_pc.png'))
    assert not apt_store.list_watches()
    # 관리자 기기로 (아이디로 로그인한 쿠키) → 새로고침하면 같은 단지·면적에 바로 추가 단추
    d.delete_all_cookies()
    js("localStorage.setItem('admin_token', arguments[0])", board_admin(d, BASE))
    d.refresh()
    wait("document.querySelector('[data-addnow]')", '관리자는 바로 추가 단추')
    js("document.querySelector('[data-addnow]').click()")
    wait("document.querySelector('#list-view [data-watch]')", '관심 단지 목록에 추가')
    watches = apt_store.list_watches()
    assert [(w['apt_seq'], w['apt_name'], w['umd_name'], w['area']) for w in watches] == [('11680-1', '예시아파트', '역삼동', 85)], watches
    assert js("return document.getElementById('lookup-view').innerHTML.trim()") == '' and not d.current_url.endswith('-11680-1')
    assert js("return document.querySelector('#list-view [data-watch]').classList.contains('is-added')")
    # 4) 이미 관심 단지인 단지를 다시 고르면: 있어요 + 상세로 가기 + 남은 면적(모든 면적·60㎡)만, 로그인했으니 바로 추가 단추
    pick_complex('11680-1')
    assert '85㎡로 관심 단지에 있어요' in txt('.addbar .add-head'), txt('.addbar')
    assert js("return document.querySelector('.addbar .btn-ghost').getAttribute('href')") == f"#w-{watches[0]['id']}"
    assert js("return [...document.querySelectorAll('[data-addarea]')].map(b => b.dataset.addarea)") == ['', '60']
    assert js("return !document.querySelector('[data-addnow]')")                                  # 85㎡는 이미 있어 고른 면적 없음
    js("document.querySelector('[data-addarea=\"60\"]').click()")
    assert txt('[data-addnow]') == '60㎡로 관심 단지에 추가'
    # 상세로 갔다가 뒤로 오면 찾아보기가 그대로
    js("document.querySelector('.addbar .btn-ghost').click()")
    wait("!document.getElementById('detail-view').hidden && document.getElementById('lookup').hidden", '관심 단지 상세')
    d.back()
    wait("document.querySelector('#lookup-view .lookup-name')", '뒤로 와서 찾아보기')
    # 5) 휴대폰 폭: 지역·단지 한 줄, 가로로 넘치지 않음
    d.set_window_size(390, 844); time.sleep(.8)
    assert js("const a = document.querySelector('.lookup-pick .combo').getBoundingClientRect(), b = document.getElementById('complex-select').getBoundingClientRect(); return Math.abs(a.top - b.top) < 2")
    assert no_overflow()
    d.save_screenshot(os.path.join(SHOTS, 'apt_lookup_mobile.png'))
    js("document.querySelector('[data-close]').click()")
    assert js("return document.getElementById('lookup-view').innerHTML.trim()") == '' and d.current_url.endswith('#find-11680')
    # 관리 칸에는 등록한 단지만 (찾기는 위로 옮김)
    js("document.getElementById('manage-btn').click()")
    assert js("return !document.querySelector('#manage-view #region-input')") and '예시아파트' in txt('#watch-manage')
    print('APT LOOKUP E2E OK')
finally:
    d.quit()
    srv.shutdown()
