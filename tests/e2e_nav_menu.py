import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import tempfile, threading, time
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.keys import Keys

# 바로가기 메뉴의 묶음 칸(커뮤니티·자동차): 누르면 이동하지 않고 아래로 목록만 펼쳐지고, 고르면 그 화면으로.
# 고른 뒤에는 묶음 이름 대신 고른 화면 이름이 보이고, 다른 화면으로 가면 묶음 이름으로 돌아옴. 새 글 수, 게시판 ↔ 인기글
storage.init_db()
storage.save_group(None, '싼타페', [{'board': 'car', 'keyword': '싼타페'}])
def post(no):
    storage.save_keyword_post('car', '싼타페', {'id': no, 'title': '글', 'author': 'a', 'date': 'd', 'views': '1', 'votes': '0', 'comment_count': '0',
                                                'link': '/' + no, 'content': ['<p>본문</p>'], 'videos': [], 'comments': []}, is_new=True)
post('801'); post('802')
srv = web_server.ThreadedHTTPServer(('127.0.0.1', 0), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{srv.server_port}'
o = Options()
for a in ['--headless=new', '--window-size=1280,900', '--disable-direct-composition']:
    o.add_argument(a)
d = Chrome(options=o)
js = d.execute_script

def until(check, what):      # 될 때까지 기다림 (8초)
    end = time.time() + 8
    while time.time() < end:
        try:
            if check():
                return
        except Exception:    # 화면이 바뀌는 중
            pass
        time.sleep(.05)
    raise AssertionError((what, d.current_url, chip('community'), chip('car'), menu()))
def press(css):              # 진짜 마우스 누르기 (가려져 있으면 실패)
    d.find_element('css selector', css).click()
def menu():                  # 펼친 목록: [묶음, 안에 든 화면들, 지금 화면 표시]. 닫혀 있으면 None
    return js("const m=[...document.querySelectorAll('.site-nav-menu')], b=[...document.querySelectorAll('.site-nav [aria-expanded=true]')];"
              " if (!m.length && !b.length) return null;"
              " return [b.map(x => x.dataset.group).join(), m.map(x => [...x.querySelectorAll('a')].map(a => a.dataset.nav).join()).join('/'),"
              "  m.map(x => [...x.querySelectorAll('[aria-current=page]')].map(a => a.dataset.nav).join()).join('/')]")
def chip(group):             # 묶음 칸: [보이는 이름, 새 글 수, 지금 화면인지]
    return js("const b=document.querySelector(`.site-nav button[data-group=${arguments[0]}]`), n=b.querySelector('.site-nav-badge');"
              " return [[...b.querySelectorAll('.site-nav-long, .site-nav-short')].filter(e => e.offsetWidth).map(e => e.textContent).join(),"
              "  n.hidden ? '' : n.textContent, b.classList.contains('is-current') && b.getAttribute('aria-current') === 'page']", group)
def at(path, community, car, what):   # 그 화면이고 두 묶음 칸의 이름이 맞을 때까지
    until(lambda: d.current_url == BASE + path and chip('community')[::2] == community and chip('car')[::2] == car and menu() is None, what)
COMMUNITY, CAR = '.site-nav [data-group=community]', '.site-nav [data-group=car]'
FOLDED = {'community': ['커뮤니티', False], 'car': ['자동차', False]}
def pick(group, key):
    press(f'.site-nav [data-group={group}]'); press(f'.site-nav-menu [data-nav={key}]')

try:
    token = common.admin_device(d, BASE)
    d.get(BASE + '/stats/'); js("localStorage.setItem('admin_token', arguments[0])", token)
    for width in (1280, 390):
        d.set_window_size(width, 900); d.get(BASE + '/')
        at('/', *FOLDED.values(), width)
        js("window.__stay = 1")
        press(COMMUNITY)
        assert menu() == ['community', 'board,popular,memes', ''], (width, menu())
        # 칸 바로 아래, 화면 안에 있고 다른 것에 가려지지 않음
        assert js("const b=document.querySelector(arguments[0]).getBoundingClientRect(), m=document.querySelector('.site-nav-menu').getBoundingClientRect();"
                  " return m.top >= b.bottom && m.top - b.bottom < 12 && m.left >= 0 && m.right <= innerWidth && m.bottom <= innerHeight", COMMUNITY), width
        assert js("return [...document.querySelectorAll('.site-nav-menu a')].every(a => { const r=a.getBoundingClientRect();"
                  " return r.height >= 40 && a.contains(document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2)); })"), width
        press(CAR)                                 # 다른 묶음을 누르면 앞의 것은 닫힘
        assert menu() == ['car', 'ev,charger,fuel', ''], (width, menu())
        assert js("const m=document.querySelector('.site-nav-menu').getBoundingClientRect(); return m.left >= 0 && m.right <= innerWidth"), width
        press(CAR)                                 # 다시 누르면 접힘
        assert menu() is None
        press(COMMUNITY); press('.site-top-brand h1')   # 바깥을 누르면 닫힘
        assert menu() is None
        press(COMMUNITY)
        js("window.siteNav.saveFeatures(['*'])")   # 펼친 사이 메뉴를 다시 그려도 펼친 채로
        assert menu() == ['community', 'board,popular,memes', ''], (width, menu())
        # 키보드: Esc로 닫으면 단추로 돌아가고, Enter로 펼치면 첫 화면부터 ↓·↑로 옮김
        keys = lambda k: d.switch_to.active_element.send_keys(k)
        focus = lambda: js("return document.activeElement.dataset.group || document.activeElement.dataset.nav")
        keys(Keys.ESCAPE)
        assert menu() is None and focus() == 'community'
        js("window.siteNav.saveFeatures(['*'])")   # 메뉴를 다시 그려도 초점은 그대로
        assert focus() == 'community'
        keys(Keys.ENTER)
        assert menu() and focus() == 'board'
        keys(Keys.ARROW_DOWN)
        assert focus() == 'popular'
        keys(Keys.ARROW_UP); keys(Keys.ARROW_UP)
        assert focus() == 'memes'
        keys(Keys.TAB)
        assert menu() is None and focus() == 'apt'
        assert js("return window.__stay") == 1 and d.current_url == BASE + '/'   # 여기까지 한 번도 이동하지 않음

        # 고르면 그 화면으로 가고, 묶음 이름 자리에 고른 화면 이름. 칸은 하나뿐이고 줄 안에 보임
        pick('community', 'memes')
        at('/memes/', ['밈', True], FOLDED['car'], width)
        assert js("return [...document.querySelectorAll('.site-nav [aria-current=page]')].map(a => a.dataset.nav)") == ['memes']
        assert js("const r=document.querySelector(arguments[0]).getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth", COMMUNITY), width
        press(COMMUNITY)                           # 다시 누르면 목록에 지금 화면 표시(✓)
        assert menu() == ['community', 'board,popular,memes', 'memes'], (width, menu())
        assert js("return getComputedStyle(document.querySelector('.site-nav-menu [data-nav=memes]'), '::after').content").startswith('"✓"')
        press(COMMUNITY)
        pick('car', 'ev')                          # 다른 묶음의 화면으로 가면 앞의 칸은 묶음 이름으로 돌아옴
        at('/ev/', FOLDED['community'], ['유지비', True], width)
        pick('car', 'charger')
        at('/charger/', FOLDED['community'], ['충전기', True], width)
        d.back(); at('/ev/', FOLDED['community'], ['유지비', True], width)
        press('.site-nav [data-nav=home]')         # 대시보드로 나가면 둘 다 묶음 이름으로
        at('/', *FOLDED.values(), width)
    print('MENU OK')

    # 새 글 수: 접힌 커뮤니티 칸과 펼친 목록의 '게시판' 옆에. 밈 화면의 칸('밈')에는 붙이지 않음
    badges = lambda: js("return [...document.querySelectorAll('.site-nav-menu .site-nav-badge')].map(b => b.hidden ? '' : b.textContent)")
    until(lambda: chip('community') == ['커뮤니티', '2', False], '새 글 수')
    press(COMMUNITY)
    assert badges() == ['2', '', ''], badges()
    post('803'); d.get(BASE + '/')
    until(lambda: chip('community') == ['커뮤니티', '3', False], '새 글 수')
    print('BADGE OK')

    # 게시판·인기글: 다른 페이지에서 와도 게시판 안에서 골라도 그 보기로 열리고, 칸 이름도 따라 바뀜
    view = lambda: js("return typeof app === 'object' && app.state ? app.filter : null")
    def board(name, popular, what):
        until(lambda: d.current_url.split('#')[0] == BASE + '/board/' and (view() == 'popular') == popular and view() is not None
              and chip('community')[::2] == [name, True] and menu() is None, what)
    for width in (1280, 390):
        d.set_window_size(width, 900); d.get(BASE + '/memes/')
        at('/memes/', ['밈', True], FOLDED['car'], width)
        pick('community', 'popular'); board('인기글', True, (width, '밈에서 인기글'))
        until(lambda: js("return !!document.querySelector('.popular-grid, .popular-tools')"), width)
        d.refresh(); board('인기글', True, (width, '새로고침'))
        d.get(BASE + '/apt/'); at('/apt/', *FOLDED.values(), width)
        pick('community', 'popular'); board('인기글', True, (width, '실거래가에서 인기글'))
        # 게시판 안에서 '게시판': 페이지를 다시 읽지 않고 게시판 첫 보기로 (마지막 보기였던 인기글로 돌아가지 않음)
        js("window.__noReload = 1")
        press(COMMUNITY)
        until(lambda: badges()[0] == js("return String(app.state.all.unread_count || '')"), (width, '목록의 새 글 수'))
        press('.site-nav-menu [data-nav=board]'); board('게시판', False, (width, '인기글에서 게시판'))
        assert chip('community')[1] == js("return String(app.state.all.unread_count || '')"), (width, chip('community'))
        pick('community', 'popular'); board('인기글', True, (width, '게시판에서 인기글'))
        assert js("return window.__noReload") == 1
        # 다른 페이지에서 '게시판'으로 오면 인기글이 아닌 게시판 첫 보기
        d.get(BASE + '/memes/'); at('/memes/', ['밈', True], FOLDED['car'], width)
        pick('community', 'board'); board('게시판', False, (width, '밈에서 게시판'))
    # 휴대폰 게시판: 메뉴 줄은 상단 바 안에 있어 스크롤하면 함께 숨고 다시 보임
    assert js("return document.querySelector('.topbar').contains(document.querySelector('.site-nav'))")
    print('LINKS OK')
finally:
    d.quit()
    srv.shutdown()
