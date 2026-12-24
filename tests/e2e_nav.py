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
from selenium.webdriver.common.keys import Keys

# 모든 페이지 공통 바로가기 메뉴: 지금 페이지 표시, 휴대폰 칩 줄, 묶음(커뮤니티·자동차), 인기글로 이동, 새 글 수, 관리자 페이지의 탭(회원 | 수집 통계)
storage.init_db()
gid = storage.save_group(None, '싼타페', [{'board': 'car', 'keyword': '싼타페'}])[0]
storage.save_keyword_post('car', '싼타페', {'id': '801', 'title': '글', 'author': 'a', 'date': 'd', 'views': '1', 'votes': '0',
                                            'comment_count': '0', 'link': '/801', 'content': ['<p>본문</p>'], 'videos': [], 'comments': []}, is_new=True)
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()

PAGES = {'/': 'home', '/cards/': 'card', '/apt/': 'apt', '/stats/': 'stats', '/ev/': 'ev', '/charger/': 'charger', '/board/': 'board', '/games/': 'games', '/games/sudoku/': 'games', '/games/seogo/': 'games', '/games/kkachi/': 'games', '/games/bagknight/': 'games', '/games/submarine/': 'games', '/games/minicar/': 'games', '/comics/': 'comics', '/yeye/': 'yeye', '/ledger/': 'ledger', '/duty/': 'duty', '/memo/': 'memo', '/stocks/': 'stocks', '/karaoke/': 'karaoke', '/memes/': 'memes', '/interior/': 'interior'}
ADMIN_ONLY = ('ai', 'charger', 'interior', 'card', 'yeye', 'ledger', 'duty', 'memo', 'stocks', 'karaoke', 'comics', 'videos')
KEYS = ['home', 'board', 'popular', 'memes', 'apt', 'ev', 'charger', 'comics', 'videos', 'ai', 'yeye', 'stocks', 'ledger', 'card', 'duty', 'memo', 'interior', 'karaoke', 'games']
# 한 칸으로 묶이는 화면들: 그 안의 화면에 있을 때만 펼쳐짐. 하나만 쓸 수 있으면 묶지 않음
GROUPS = {'community': ['board', 'popular', 'memes'], 'car': ['ev', 'charger']}
def folded(keys, current):
    out = []
    for k in keys:
        name = next((g for g, m in GROUPS.items() if k in m), None)
        members = [m for m in GROUPS.get(name, []) if m in keys]
        if len(members) < 2 or current in members:
            out.append(k)
        elif name not in out:
            out.append(name)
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
            assert js("return [...document.querySelectorAll('.site-nav-grp')].map(g => g.getAttribute('aria-label'))") == ({'board': ['커뮤니티'], 'memes': ['커뮤니티'], 'charger': ['자동차']}.get(key, [])), path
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
                # 휴대폰에서는 지금 페이지 칩(펼친 묶음이면 묶음 전체)이 줄 안에 보임
                if compact and key not in APP and key != 'stats':
                    assert js("const a=document.querySelector('.site-nav [aria-current=page]'), b=a.closest('.site-nav-grp')||a, r=b.getBoundingClientRect(),"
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
            # 접힌 묶음에만 소메뉴 표시(이름 뒤 화살표, 안에 든 이름은 title로)
            assert js("return [...document.querySelectorAll('.site-nav [data-nav]')].filter(a => a.querySelector('.site-nav-more')).map(a => a.dataset.nav)") == [k for k in expected if k in GROUPS], path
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
    # 묶음: 누르면 이동하지 않고 칸 아래로 목록만 펼쳐지고, 고르면 그 화면으로. 안에서는 펼쳐진 칸으로 한 번에 오감
    current = lambda: js("return document.querySelector('.site-nav [aria-current=page]').dataset.nav")
    def press(css):      # 진짜 마우스 누르기 (가려져 있으면 실패)
        d.find_element('css selector', css).click()
    def menu():          # 펼친 목록: (묶음, 안에 든 화면들). 닫혀 있으면 None
        return js("const m=document.querySelectorAll('.site-nav-menu'), b=[...document.querySelectorAll('.site-nav [aria-expanded=true]')];"
                  " if (!m.length && !b.length) return null;"
                  " return [b.map(x => x.dataset.nav).join(), [...m].map(x => [...x.querySelectorAll('a')].map(a => a.dataset.nav).join()).join('/')]")
    COMMUNITY, CAR = ['community', 'board,popular,memes'], ['car', 'ev,charger']
    for width in (1280, 390):
        d.set_window_size(width, 900); d.get(BASE + '/'); time.sleep(1.2)
        js("window.__stay = 1")
        assert menu() is None
        press('.site-nav [data-nav=community]')
        assert menu() == COMMUNITY, (width, menu())
        # 칸 바로 아래, 화면 안에 있고 다른 것에 가려지지 않음
        assert js("const b=document.querySelector('.site-nav [data-nav=community]').getBoundingClientRect(), m=document.querySelector('.site-nav-menu').getBoundingClientRect();"
                  " return m.top >= b.bottom && m.top - b.bottom < 12 && m.left >= 0 && m.right <= innerWidth && m.bottom <= innerHeight"), width
        assert js("return [...document.querySelectorAll('.site-nav-menu a')].every(a => { const r=a.getBoundingClientRect();"
                  " return r.height >= 40 && a.contains(document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2)); })"), width
        press('.site-nav [data-nav=car]')          # 다른 묶음을 누르면 앞의 것은 닫힘
        assert menu() == CAR, (width, menu())
        assert js("const m=document.querySelector('.site-nav-menu').getBoundingClientRect(); return m.left >= 0 && m.right <= innerWidth"), width
        press('.site-nav [data-nav=car]')          # 다시 누르면 접힘
        assert menu() is None
        press('.site-nav [data-nav=community]')
        press('.site-top-brand h1')                # 바깥을 누르면 닫힘
        assert menu() is None
        press('.site-nav [data-nav=community]')
        js("window.siteNav.saveFeatures(['*'])")   # 펼친 사이 메뉴를 다시 그려도 펼친 채로
        assert menu() == COMMUNITY, (width, menu())
        # 키보드: Esc로 닫으면 단추로 돌아가고, Enter로 펼치면 첫 화면부터 ↓·↑로 옮김
        keys = lambda k: d.switch_to.active_element.send_keys(k)
        keys(Keys.ESCAPE)
        assert menu() is None and js("return document.activeElement.dataset.nav") == 'community'
        keys(Keys.ENTER)
        assert menu() == COMMUNITY and js("return document.activeElement.dataset.nav") == 'board'
        keys(Keys.ARROW_DOWN)
        assert js("return document.activeElement.dataset.nav") == 'popular'
        keys(Keys.ARROW_UP); keys(Keys.ARROW_UP)
        assert js("return document.activeElement.dataset.nav") == 'memes'
        keys(Keys.TAB)
        assert menu() is None and js("return document.activeElement.dataset.nav") == 'apt'
        assert js("return window.__stay") == 1 and d.current_url == BASE + '/'   # 여기까지 한 번도 이동하지 않음
        press('.site-nav [data-nav=community]'); press('.site-nav-menu [data-nav=memes]'); time.sleep(1.2)
        assert d.current_url == BASE + '/memes/' and current() == 'memes' and menu() is None
        d.back(); time.sleep(1.2)                  # 뒤로 돌아오면 접혀 있음
        assert d.current_url == BASE + '/' and menu() is None
    d.set_window_size(1280, 900)
    press('.site-nav [data-nav=car]'); press('.site-nav-menu [data-nav=ev]'); time.sleep(1.2)
    assert d.current_url == BASE + '/ev/' and current() == 'ev'
    js("document.querySelector('.site-nav [data-nav=charger]').click()"); time.sleep(1.2)
    assert d.current_url == BASE + '/charger/' and current() == 'charger'
    d.get(BASE + '/memes/'); time.sleep(1.2)
    assert js("return [...document.querySelectorAll('.site-nav-grp [data-nav]')].map(a => a.dataset.nav)") == GROUPS['community']
    press('.site-nav [data-nav=car]')              # 다른 화면에서도 같음: 펼치기만 하고 그대로
    assert d.current_url == BASE + '/memes/' and menu() == CAR
    press('.site-nav-menu [data-nav=charger]'); time.sleep(1.2)
    assert d.current_url == BASE + '/charger/' and current() == 'charger'
    # 관리자 페이지의 탭: 회원 | 수집 통계
    tabs = "return [...document.querySelectorAll('.site-subnav')].filter(e => e.offsetHeight).map(e => [...e.querySelectorAll('a')].map(a => a.textContent + (a.getAttribute('aria-current') ? '*' : '')).join(' '))"
    d.get(BASE + '/'); time.sleep(1.2)
    js("document.getElementById('manage-btn').click()"); time.sleep(1.2)
    assert d.current_url == BASE + '/admin/' and js(tabs) == ['회원* 수집 통계'], js(tabs)
    js("document.querySelector('.site-subnav a[href=\"/stats/\"]').click()"); time.sleep(1.2)
    assert d.current_url == BASE + '/stats/' and js(tabs) == ['회원 수집 통계*'], js(tabs)
    assert js("return document.querySelector('.site-top h1').textContent") == '관리자 페이지' and js("return !!document.querySelector('#daily-chart').children.length")
    print('GROUPS OK')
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

    # 대시보드: 접힌 커뮤니티 칸에 게시판의 안 읽은 새 글 수 (관리자 권한으로 '싼타페' 게시판 글 확인)
    common.board_admin(d, BASE)
    d.set_window_size(1280, 900)
    d.get(BASE + '/'); time.sleep(1.5)
    assert js("return document.querySelector('[data-badge=community]').textContent") == '1'
    assert not js("return document.querySelector('[data-badge=community]').hidden")
    storage.save_keyword_post('car', '싼타페', {'id': '802', 'title': '새 글', 'author': 'a', 'date': 'd', 'views': '1', 'votes': '0',
                                                'comment_count': '0', 'link': '/802', 'content': ['<p>본문</p>'], 'videos': [], 'comments': []}, is_new=True)
    d.get(BASE + '/'); time.sleep(1.5)
    assert js("return document.querySelector('[data-badge=community]').textContent") == '2'
    assert not js("return document.querySelector('[data-badge=community]').hidden")
    # 펼친 목록에서는 '게시판' 옆에 새 글 수
    press('.site-nav [data-nav=community]')
    assert js("return [...document.querySelectorAll('.site-nav-menu .site-nav-badge')].map(b => b.hidden ? '' : b.textContent)") == ['2', '', '']
    # 대시보드에서 실거래가로
    js("document.querySelector('.site-nav [data-nav=apt]').click()"); time.sleep(1)
    assert d.current_url == BASE + '/apt/'

    # 인기글·게시판: 넓은 화면·휴대폰 모두, 다른 페이지에서 와도 게시판 안에서 눌러도 그 보기로 열리고 메뉴 표시도 맞음
    current = lambda: js("return document.querySelector('.site-nav [aria-current=page]').dataset.nav")
    for width in (1280, 390):
        d.set_window_size(width, 900)
        d.get(BASE + '/memes/'); time.sleep(1.2)
        js("document.querySelector('.site-nav [data-nav=popular]').click()"); time.sleep(2.5)
        assert d.current_url == BASE + '/board/'
        assert js("return app.filter") == 'popular' and current() == 'popular', (width, js("return app.filter"), current())
        assert js("return !!document.querySelector('.popular-grid, .popular-tools')")
        # 새로고침해도 인기글이고 메뉴 표시도 인기글. 다른 페이지에서는 커뮤니티 칸을 펼쳐 인기글을 고름
        d.refresh(); time.sleep(2.5)
        assert js("return app.filter") == 'popular' and current() == 'popular', (width, js("return app.filter"), current())
        d.get(BASE + '/apt/'); time.sleep(1.2)
        press('.site-nav [data-nav=community]'); press('.site-nav-menu [data-nav=popular]'); time.sleep(2.5)
        assert d.current_url == BASE + '/board/' and js("return app.filter") == 'popular' and current() == 'popular', (width, d.current_url)
        # 펼쳐진 묶음에서는 '게시판' 옆에 안 읽은 새 글 수
        assert js("return document.querySelector('[data-badge=board]').textContent") == js("return String(app.state.all.unread_count || '')")
        # 게시판 안에서 '게시판': 페이지를 다시 읽지 않고 게시판 첫 보기로 (마지막 보기였던 인기글로 돌아가지 않음)
        js("window.__noReload = 1")
        js("document.querySelector('.site-nav [data-nav=board]').click()"); time.sleep(1.5)
        assert js("return window.__noReload") == 1
        assert js("return app.filter") != 'popular' and current() == 'board', (width, js("return app.filter"))
        # 다시 '인기글'
        js("document.querySelector('.site-nav [data-nav=popular]').click()"); time.sleep(1.5)
        assert js("return window.__noReload") == 1 and js("return app.filter") == 'popular' and current() == 'popular'
        # 다른 페이지에서 '게시판'으로 오면 인기글이 아닌 게시판 첫 보기
        d.get(BASE + '/memes/'); time.sleep(1.2)
        js("document.querySelector('.site-nav [data-nav=board]').click()"); time.sleep(2.5)
        assert js("return app.filter") != 'popular' and current() == 'board', (width, js("return app.filter"))
    # 휴대폰 게시판: 메뉴 줄은 상단 바 안에 있어 스크롤하면 함께 숨고 다시 보임
    assert js("return document.querySelector('.topbar').contains(document.querySelector('.site-nav'))")
    print('LINKS OK')
finally:
    d.quit()
    srv.shutdown()
