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

# 모든 페이지 공통 바로가기 메뉴: 아홉 칸, 지금 페이지 표시, 휴대폰 아이콘 줄, 게시판의 메뉴 버튼, 인기글로 이동, 새 글 수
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

PAGES = {'/': 'home', '/cards/': 'card', '/apt/': 'apt', '/stats/': 'stats', '/ev/': 'ev', '/charger/': 'charger', '/board/': 'board', '/games/': 'games', '/games/sudoku/': 'games', '/comics/': 'comics', '/yeye/': 'yeye', '/ledger/': 'ledger', '/duty/': 'duty', '/memo/': 'memo', '/stocks/': 'stocks', '/karaoke/': 'karaoke', '/memes/': 'memes', '/interior/': 'interior'}
ADMIN_ONLY = ('charger', 'interior', 'card', 'yeye', 'ledger', 'duty', 'memo', 'stocks', 'karaoke', 'comics', 'videos')
KEYS = ['home', 'board', 'popular', 'memes', 'apt', 'ev', 'charger', 'comics', 'videos', 'stats', 'yeye', 'stocks', 'ledger', 'card', 'duty', 'memo', 'interior', 'karaoke', 'games']
# YeYe홈 앱 탭과 같은 화면: 맨 뒤 'YeYe홈' 묶음 (이 기기에서 둘 이상 보일 때만 묶음)
APP = ('yeye', 'stocks', 'ledger', 'card', 'duty', 'memo', 'interior', 'karaoke', 'games')
PLAIN = ".site-nav [data-nav]:not(.site-nav-group *)"
GROUPED = ".site-nav-group [data-nav]"
o = Options()
for a in ['--headless=new', '--window-size=1280,900']:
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
        shapes = set()
        for path, key in PAGES.items():
            d.get(BASE + path); time.sleep(1.2)
            # 카드·만화는 관리자 기기에서만 (그 페이지에 있을 때는 보임)
            expected = [k for k in KEYS if k not in ADMIN_ONLY or k == key]
            assert js("return [...document.querySelectorAll('.site-nav [data-nav]')].map(a => a.dataset.nav)") == expected, path
            assert js("return document.querySelector('.site-nav [aria-current=page]').dataset.nav") == key, path
            assert js("return document.documentElement.scrollWidth <= innerWidth"), (path, width)
            compact = js("return document.querySelector('.site-nav').classList.contains('is-compact')")
            assert compact == (width <= 820), (path, width)
            # 인테리어는 휴대폰에서 햄버거 버튼(.nav-tg) 안에 메뉴를 접어 둠
            if compact and path == '/interior/':
                js("document.querySelector('.nav-tg').click()"); time.sleep(.15)
            # 묶음 밖 항목은 한 줄 (인테리어 모바일 햄버거 팝오버만 flex-wrap 허용)
            tops = js(f"return [...document.querySelectorAll('{PLAIN}')].map(a => Math.round(a.getBoundingClientRect().top))")
            if not (compact and path == '/interior/'):
                assert len(set(tops)) == 1, (path, width, tops)
            else:
                assert all(t > 0 for t in tops), (path, width, tops)
            grouped = js(f"return [...document.querySelectorAll('{GROUPED}')].map(a => a.dataset.nav)")
            app = [k for k in expected if k in APP]
            assert grouped == (app if len(app) >= 2 else []), (path, grouped)
            if grouped:
                # C안: YeYe홈 항목은 드롭다운/바텀 시트 안에 접혀 있다가 토글 버튼으로 열림
                assert js("return document.querySelector('.site-nav-popover').hidden"), (path, width)
                if not compact:
                    gt = js("return Math.round(document.querySelector('.site-nav-group-toggle').getBoundingClientRect().top)")
                    assert gt == tops[0], (path, width, tops, gt)
                js("document.querySelector('.site-nav-group-toggle').click()"); time.sleep(.15)
                assert js("return !document.querySelector('.site-nav-popover').hidden"), (path, width)
                gtops = js(f"return [...document.querySelectorAll('{GROUPED}')].map(a => Math.round(a.getBoundingClientRect().top))")
                assert len(gtops) == len(grouped) and all(t > 0 for t in gtops), (path, width, gtops)
                js("document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))")
                assert js("return document.querySelector('.site-nav-popover').hidden"), (path, width)
            # 버튼 크기·글자도 페이지마다 같아야 함
            shapes.add(js("const a=document.querySelector('.site-nav [data-nav=ev]'), r=a.getBoundingClientRect(), s=getComputedStyle(a);"
                          " return [Math.round(r.height), s.fontSize, s.borderRadius, a.closest('.is-compact') ? 0 : Math.round(r.width)].join('|')"))
            names = js("return [...document.querySelectorAll('.site-nav > [data-nav] .site-nav-short')].filter(e => e.offsetWidth > 0).length")
            plain_cnt = len(expected) - len(grouped)
            assert names == (plain_cnt if compact else 0), (path, names, plain_cnt)
        assert len(shapes) == 1, (width, shapes)
    print('PAGES OK')

    # 관리자로 로그인한 기기: 카드·만화가 보이고, 휴대폰 아이콘 줄이 그만큼 나뉨
    d.get(BASE + '/stats/'); time.sleep(.8)
    js("localStorage.setItem('admin_token', arguments[0])", common.admin_device(d, BASE))
    d.get(BASE + '/'); time.sleep(1.2)
    # 동영상은 관리자 기기여도 숨어 있다가, 대시보드 제목을 3초 안에 5번 누르면 보임
    assert js("return [...document.querySelectorAll('.site-nav [data-nav]')].map(a => a.dataset.nav)") == [k for k in KEYS if k != 'videos']
    for _ in range(4):
        js("document.querySelector('.site-top-brand h1').click()")
    assert 'videos' not in js("return [...document.querySelectorAll('.site-nav [data-nav]')].map(a => a.dataset.nav)")
    js("document.querySelector('.site-top-brand').click()"); time.sleep(.3)
    assert js("return [...document.querySelectorAll('.site-nav [data-nav]')].map(a => a.dataset.nav)") == KEYS
    assert js("return document.querySelector('.site-nav [data-nav=videos]').classList.contains('is-revealed')")
    # C안: 휴대폰 1줄 슬림 칩 + YeYe홈 ▾ 바텀 시트 (3x3 타일)
    plain = [k for k in KEYS if k not in APP]
    tops = js(f"return [...document.querySelectorAll('{PLAIN}')].map(a => Math.round(a.getBoundingClientRect().top))")
    assert len(tops) == len(plain) and len(set(tops)) == 1, tops
    js("document.querySelector('.site-nav-group-toggle').click()"); time.sleep(.15)
    assert js("return !document.querySelector('.site-nav-popover').hidden && !document.querySelector('.site-nav-backdrop').hidden")
    gtops = js(f"return [...document.querySelectorAll('{GROUPED}')].map(a => Math.round(a.getBoundingClientRect().top))")
    assert len(gtops) == len(APP) and len(set(gtops)) == 3, gtops          # 3x3 격자
    js("document.querySelector('.site-nav-backdrop').click()"); time.sleep(.1)
    assert js("return document.querySelector('.site-nav-popover').hidden")
    assert js("return Math.round(document.querySelector('.site-nav [data-nav]').getBoundingClientRect().width)") >= 40   # 누르기 좋은 폭
    # 다른 페이지로 가면 숨겨지고, 대시보드를 다시 열어도(새로고침) 숨겨짐
    d.get(BASE + '/stats/'); time.sleep(1)
    assert 'videos' not in js("return [...document.querySelectorAll('.site-nav [data-nav]')].map(a => a.dataset.nav)")
    d.get(BASE + '/'); time.sleep(1.2)
    assert 'videos' not in js("return [...document.querySelectorAll('.site-nav [data-nav]')].map(a => a.dataset.nav)")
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
    assert js("return document.querySelectorAll('.site-nav > [data-nav]').length") == len(KEYS) - len(ADMIN_ONLY)
    print('ADMIN ONLY OK')

    # 대시보드: 게시판 칸에 안 읽은 새 글 수 (관리자 권한으로 '싼타페' 게시판 글 확인)
    common.board_admin(d, BASE)
    d.set_window_size(1280, 900)
    d.get(BASE + '/'); time.sleep(1.5)
    assert js("return document.querySelector('[data-badge=board]').textContent") == '1'
    assert not js("return document.querySelector('[data-badge=board]').hidden")
    storage.save_keyword_post('car', '싼타페', {'id': '802', 'title': '새 글', 'author': 'a', 'date': 'd', 'views': '1', 'votes': '0',
                                                'comment_count': '0', 'link': '/802', 'content': ['<p>본문</p>'], 'videos': [], 'comments': []}, is_new=True)
    d.get(BASE + '/'); time.sleep(1.5)
    assert js("return document.querySelector('[data-badge=board]').textContent") == '2'
    assert not js("return document.querySelector('[data-badge=board]').hidden")
    # 대시보드에서 실거래가로
    js("document.querySelector('.site-nav [data-nav=apt]').click()"); time.sleep(1)
    assert d.current_url == BASE + '/apt/'

    # 인기글·게시판: 넓은 화면·휴대폰 모두, 다른 페이지에서 와도 게시판 안에서 눌러도 그 보기로 열리고 메뉴 표시도 맞음
    current = lambda: js("return document.querySelector('.site-nav [aria-current=page]').dataset.nav")
    for width in (1280, 390):
        d.set_window_size(width, 900)
        d.get(BASE + '/stats/'); time.sleep(1.2)
        js("document.querySelector('.site-nav [data-nav=popular]').click()"); time.sleep(2.5)
        assert d.current_url == BASE + '/board/'
        assert js("return app.filter") == 'popular' and current() == 'popular', (width, js("return app.filter"), current())
        assert js("return !!document.querySelector('.popular-grid, .popular-tools')")
        # 게시판 안에서 '게시판': 페이지를 다시 읽지 않고 게시판 첫 보기로 (마지막 보기였던 인기글로 돌아가지 않음)
        js("window.__noReload = 1")
        js("document.querySelector('.site-nav [data-nav=board]').click()"); time.sleep(1.5)
        assert js("return window.__noReload") == 1
        assert js("return app.filter") != 'popular' and current() == 'board', (width, js("return app.filter"))
        # 다시 '인기글'
        js("document.querySelector('.site-nav [data-nav=popular]').click()"); time.sleep(1.5)
        assert js("return window.__noReload") == 1 and js("return app.filter") == 'popular' and current() == 'popular'
        # 다른 페이지에서 '게시판'으로 오면 인기글이 아닌 게시판 첫 보기
        d.get(BASE + '/'); time.sleep(1.2)
        js("document.querySelector('.site-nav [data-nav=board]').click()"); time.sleep(2.5)
        assert js("return app.filter") != 'popular' and current() == 'board', (width, js("return app.filter"))
    # 휴대폰 게시판: 메뉴 줄은 상단 바 안에 있어 스크롤하면 함께 숨고 다시 보임
    assert js("return document.querySelector('.topbar').contains(document.querySelector('.site-nav'))")
    print('LINKS OK')
finally:
    d.quit()
    srv.shutdown()
