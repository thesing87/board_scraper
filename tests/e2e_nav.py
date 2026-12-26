import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import board_admin
import common
from common import ROOT
import tempfile, threading, time, socket
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

# 모든 페이지 공통 바로가기 메뉴: 지금 페이지 표시, 휴대폰 칩 줄, 묶음(커뮤니티·자동차), 관리자 페이지의 탭(회원 | 수집 통계).
# 묶음 칸을 눌러 펼치고 고르는 것은 e2e_nav_menu.py
storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()

PAGES = {'/': 'home', '/cards/': 'card', '/apt/': 'apt', '/stats/': 'stats', '/ev/': 'ev', '/charger/': 'charger', '/fuel/': 'fuel', '/board/': 'board', '/games/': 'games', '/games/sudoku/': 'games', '/games/seogo/': 'games', '/games/kkachi/': 'games', '/games/bagknight/': 'games', '/games/submarine/': 'games', '/games/minicar/': 'games', '/games/skyisle/': 'games', '/games/hole/': 'games', '/games/blackbell/': 'games', '/comics/': 'comics', '/yeye/': 'yeye', '/ledger/': 'ledger', '/duty/': 'duty', '/memo/': 'memo', '/stocks/': 'stocks', '/karaoke/': 'karaoke', '/memes/': 'memes', '/interior/': 'interior'}
ADMIN_ONLY = ('ai', 'charger', 'fuel', 'interior', 'card', 'yeye', 'ledger', 'duty', 'memo', 'stocks', 'karaoke', 'comics', 'videos')
KEYS = ['home', 'board', 'popular', 'memes', 'apt', 'ev', 'charger', 'fuel', 'comics', 'videos', 'ai', 'yeye', 'stocks', 'ledger', 'card', 'duty', 'memo', 'interior', 'karaoke', 'games']
# 한 칸으로 묶이는 화면들: 그 안의 화면에 있으면 칸이 묶음 이름 대신 지금 화면이 됨. 하나만 쓸 수 있으면 묶지 않음
GROUPS = {'community': ['board', 'popular', 'memes'], 'car': ['ev', 'charger', 'fuel']}
def folded(keys, current):
    out = []
    for k in keys:
        name = next((g for g, m in GROUPS.items() if k in m), None)
        members = [m for m in GROUPS.get(name, []) if m in keys]
        if len(members) < 2:
            out.append(k)
        elif k == members[0]:
            out.append(current if current in members else name)
    return out
NAVS = "return [...document.querySelectorAll('.site-nav [data-nav]')].map(a => a.dataset.nav)"
# YeYe홈 앱 탭과 같은 화면: 둘째 줄 'YeYe홈' (이 기기에서 둘 이상 보일 때만 두 줄, B안)
APP = ('yeye', 'stocks', 'ledger', 'card', 'duty', 'memo', 'interior', 'karaoke', 'games')
PLAIN = ".site-nav [data-nav]:not(.site-nav-row-app *)"
GROUPED = ".site-nav-row-app [data-nav]"
o = Options()
for a in ['--headless=new', '--window-size=1280,900', '--disable-direct-composition']:
    o.add_argument(a)
d = Chrome(options=o)
# 관리자가 아닌 기기: 사이트 기능(게시판·밈·실거래가·유지비·통계·게임)을 받은 회원으로 로그인 (web_server.py SITE_LOCKED_PAGES)
SITE = ['board', 'memes', 'apt', 'ev', 'stats', 'games']
common.member_login(d, BASE, 'member1', SITE)
js = d.execute_script
try:
    # 모든 페이지가 같은 모양: 넓은 화면은 버튼 줄, 휴대폰은 아이콘 줄. 어느 페이지든 제목 줄 바로 아래 한 줄
    for width in (1280, 390):
        d.set_window_size(width, 900); time.sleep(.3)
        shapes, folds = set(), set()
        for path, key in PAGES.items():
            d.get(BASE + path); time.sleep(1.2)
            # 카드·만화는 관리자 기기에서만 (그 페이지에 있을 때는 보임)
            expected = folded([k for k in KEYS if k not in ADMIN_ONLY or k == key], key)
            assert js("return [...document.querySelectorAll('.site-nav [data-nav]')].map(a => a.dataset.nav)") == expected, path
            # 수집 통계는 메뉴에 없음 (관리자 페이지의 탭, 회원은 대시보드 카드로)
            assert js("return [...document.querySelectorAll('.site-nav [aria-current=page]')].map(a => a.dataset.nav)") == ([] if key == 'stats' else [key]), path
            # 묶음 안의 화면: 묶음 이름 대신 지금 화면 이름이 진한 칸으로 (게시판·밈·충전기·주유비. 유지비는 이 회원이 자동차에서 하나만 쓸 수 있어 묶이지 않음)
            here = {'board': ['게시판', '커뮤니티: 게시판 · 인기글 · 밈'], 'memes': ['밈', '커뮤니티: 게시판 · 인기글 · 밈'], 'charger': ['충전기', '자동차: 유지비 · 충전기'], 'fuel': ['주유비', '자동차: 유지비 · 주유비']}.get(key)
            assert js("const b=document.querySelector('.site-nav button.is-current[aria-current=page]'); return b && [b.querySelector('.site-nav-short').textContent, b.title]") == here, path
            assert js("return document.documentElement.scrollWidth <= innerWidth"), (path, width)
            compact = js("return document.querySelector('.site-nav').classList.contains('is-compact')")
            assert compact == (width <= 820), (path, width)
            # 인테리어는 휴대폰에서 햄버거 버튼(.nav-tg) 안에 메뉴를 접어 둠
            if compact and path == '/interior/':
                js("document.querySelector('.nav-tg').click()"); time.sleep(.15)
            # 윗줄(사이트 기능)은 한 줄 (인테리어 모바일 햄버거 팝오버만 flex-wrap 허용)
            tops = js(f"return [...document.querySelectorAll('{PLAIN}')].map(a => Math.round(a.getBoundingClientRect().top))")
            if not (compact and path == '/interior/'):
                assert len(set(tops)) == 1, (path, width, tops)
                # 휴대폰에서는 지금 페이지 칩이 줄 안에 보임
                if compact and key not in APP and key != 'stats':
                    assert js("const a=document.querySelector('.site-nav [aria-current=page]'), r=a.getBoundingClientRect(),"
                              " w=(a.closest('.site-nav-row')||a.closest('.site-nav')).getBoundingClientRect(); return r.left >= w.left - 1 && r.right <= w.right + 1"), (path, width)
            else:
                assert all(t > 0 for t in tops), (path, width, tops)
            grouped = js(f"return [...document.querySelectorAll('{GROUPED}')].map(a => a.dataset.nav)")
            app = [k for k in expected if k in APP]
            assert grouped == (app if len(app) >= 2 else []), (path, grouped)
            if grouped:
                # B안: YeYe홈 기능은 접지 않고 윗줄 바로 아래 둘째 줄에 펼쳐져 한 번에 누를 수 있음
                assert not js("return !!document.querySelector('.site-nav-group, .site-nav-popover')"), (path, width)
                assert js("return document.querySelector('.site-nav-row-label').textContent") == 'YeYe홈'
                gtops = js(f"return [...document.querySelectorAll('{GROUPED}')].map(a => Math.round(a.getBoundingClientRect().top))")
                assert len(set(gtops)) == 1 and gtops[0] > tops[0], (path, width, tops, gtops)
                # 지금 페이지가 YeYe홈 기능이면 휴대폰에서도 그 칩이 줄 안에 보임 (자동 스크롤)
                if key in APP and compact and path != '/interior/':
                    assert js("const a=document.querySelector('.site-nav [aria-current=page]'), r=a.getBoundingClientRect(),"
                              " w=a.parentElement.getBoundingClientRect(); return r.left >= w.left - 1 && r.right <= w.right + 1"), (path, width)
            # 버튼 크기·글자도 페이지마다 같아야 함
            shapes.add(js("const a=document.querySelector('.site-nav [data-nav=apt]'), r=a.getBoundingClientRect(), s=getComputedStyle(a);"
                          " return [Math.round(r.height), s.fontSize, s.borderRadius, a.closest('.is-compact') ? 0 : Math.round(r.width)].join('|')"))
            # 묶음 칸에만 소메뉴 표시(이름 뒤 화살표, 안에 든 이름은 title로)
            assert js("return [...document.querySelectorAll('.site-nav [data-nav]')].filter(a => a.querySelector('.site-nav-more')).map(a => a.dataset.nav)") == [k for k in expected if k in GROUPS or (here and k == key)], path
            if 'community' in expected:
                assert js("return document.querySelector('.site-nav [data-nav=community]').title") == '게시판 · 인기글 · 밈'
                # 묶음 칸은 단추라서 페이지마다 다른 button 모양에 물들지 않아야 함
                folds.add(js("const a=document.querySelector('.site-nav button[data-nav=community]'), r=a.getBoundingClientRect(), s=getComputedStyle(a);"
                             " return [Math.round(r.height), s.fontSize, s.fontWeight, s.padding, s.borderRadius, s.backgroundColor, s.color, s.cursor].join('|')"))
            names = js("return [...document.querySelectorAll('.site-nav [data-nav] .site-nav-short')].filter(e => e.offsetWidth > 0).length")
            assert names == (len(expected) if compact else 0), (path, names, len(expected))
        assert len(shapes) == 1 and len(folds) == 1, (width, shapes, folds)
    print('PAGES OK')

    # 관리자로 로그인한 기기: 카드·만화가 보이고, 휴대폰 아이콘 줄이 그만큼 나뉨
    d.get(BASE + '/stats/'); time.sleep(.8)
    js("localStorage.setItem('admin_token', arguments[0])", common.admin_device(d, BASE))
    d.get(BASE + '/'); time.sleep(1.2)
    # 동영상은 관리자 기기여도 숨어 있다가, 대시보드 제목을 3초 안에 5번 누르면 보임
    assert js(NAVS) == folded([k for k in KEYS if k != 'videos'], 'home')
    for _ in range(4):
        js("document.querySelector('.site-top-brand h1').click()")
    assert 'videos' not in js("return [...document.querySelectorAll('.site-nav [data-nav]')].map(a => a.dataset.nav)")
    js("document.querySelector('.site-top-brand').click()"); time.sleep(.3)
    assert js(NAVS) == folded(KEYS, 'home') and len(folded(KEYS, 'home')) == 7 + len(APP)
    assert js("return document.querySelector('.site-nav [data-nav=videos]').classList.contains('is-revealed')")
    # B안: 휴대폰 두 줄 슬림 칩 (윗줄 사이트 기능, 아랫줄 YeYe홈 기능 9개), 줄마다 가로 스크롤
    plain = folded([k for k in KEYS if k not in APP], 'home')
    tops = js(f"return [...document.querySelectorAll('{PLAIN}')].map(a => Math.round(a.getBoundingClientRect().top))")
    assert len(tops) == len(plain) and len(set(tops)) == 1, tops
    gtops = js(f"return [...document.querySelectorAll('{GROUPED}')].map(a => Math.round(a.getBoundingClientRect().top))")
    assert len(gtops) == len(APP) and len(set(gtops)) == 1 and gtops[0] > tops[0], gtops
    assert js("return Math.round(document.querySelector('.site-nav [data-nav]').getBoundingClientRect().width)") >= 40   # 누르기 좋은 폭
    # 다른 페이지로 가면 숨겨지고, 대시보드를 다시 열어도(새로고침) 숨겨짐
    d.get(BASE + '/stats/'); time.sleep(1)
    assert 'videos' not in js("return [...document.querySelectorAll('.site-nav [data-nav]')].map(a => a.dataset.nav)")
    d.get(BASE + '/'); time.sleep(1.2)
    assert 'videos' not in js("return [...document.querySelectorAll('.site-nav [data-nav]')].map(a => a.dataset.nav)")
    # 관리자 페이지의 탭: 회원 | 수집 통계
    tabs = "return [...document.querySelectorAll('.site-subnav')].filter(e => e.offsetHeight).map(e => [...e.querySelectorAll('a')].map(a => a.textContent + (a.getAttribute('aria-current') ? '*' : '')).join(' '))"
    d.get(BASE + '/'); time.sleep(1.2)
    js("document.getElementById('manage-btn').click()"); time.sleep(1.2)
    assert d.current_url == BASE + '/admin/' and js(tabs) == ['회원* 수집 통계'], js(tabs)
    js("document.querySelector('.site-subnav a[href=\"/stats/\"]').click()"); time.sleep(1.2)
    assert d.current_url == BASE + '/stats/' and js(tabs) == ['회원 수집 통계*'], js(tabs)
    assert js("return document.querySelector('.site-top h1').textContent") == '관리자 페이지' and js("return !!document.querySelector('#daily-chart').children.length")
    print('ADMIN TABS OK')
    d.get(BASE + '/'); time.sleep(1.2)
    # 천천히 누르면(3초 넘게 걸리면) 안 열림
    for _ in range(5):
        js("document.querySelector('.site-top-brand h1').click()"); time.sleep(.8)
    assert 'videos' not in js("return [...document.querySelectorAll('.site-nav [data-nav]')].map(a => a.dataset.nav)")
    assert js("return document.documentElement.scrollWidth <= innerWidth")
    # 다시 관리자가 아닌 회원으로 (관리자 쿠키가 있으면 로그인 값을 다시 기억하므로 쿠키도 바꿈)
    js("localStorage.removeItem('admin_token')")
    d.delete_all_cookies()
    common.member_login(d, BASE, 'member1', SITE)
    d.get(BASE + '/'); time.sleep(1.2)
    shown = js("return [...document.querySelectorAll('.site-nav [data-nav]')].map(a => a.dataset.nav)")
    assert not set(ADMIN_ONLY) & set(shown), shown
    # 관리자가 아니면 제목을 5번 눌러도 아무 일 없음
    for _ in range(5):
        js("document.querySelector('.site-top-brand h1').click()")
    assert 'videos' not in js("return [...document.querySelectorAll('.site-nav [data-nav]')].map(a => a.dataset.nav)")
    assert shown == folded([k for k in KEYS if k not in ADMIN_ONLY], 'home') == ['home', 'community', 'apt', 'ev', 'games'], shown
    # 통계를 받은 회원: 메뉴에는 없고 대시보드 카드로. 관리자 페이지의 탭은 안 보임
    assert js("return !document.getElementById('card-stats').hidden && document.querySelector('#card-stats .card-head').getAttribute('href')") == '/stats/'
    d.get(BASE + '/stats/'); time.sleep(1.2)
    assert js("return document.querySelector('.site-subnav').offsetHeight") == 0 and js("return document.querySelector('.site-top h1').textContent") == '수집 통계'
    d.get(BASE + '/'); time.sleep(1.2)
    assert not js("return document.querySelector('.site-nav').classList.contains('is-split')")   # YeYe홈 기능이 하나뿐이면 한 줄
    print('ADMIN ONLY OK')
finally:
    d.quit()
    srv.shutdown()
