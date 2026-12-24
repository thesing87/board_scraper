"""들어간 페이지에서 회원가입하면 그 페이지의 권한만: 근무표의 '처음이면 회원가입' → 근무표 회원가입 창 → 관리자가 허락하면 근무표만 켜짐.
다른 페이지(가계부·메모·유지비)는 막힘. 로그인해야 여는 화면(유지비)·충전기·가계부 가입, 대시보드 가입(모두 꺼진 채)도"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import shot_dir, owner_login
import common
import tempfile, threading, time, socket, json, urllib.request, urllib.error
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, accounts
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

storage.init_db()
owner_login()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()

o = Options()
for a in ['--headless=new', '--window-size=1280,900']:
    o.add_argument(a)
d = Chrome(options=o)
js = d.execute_script
shots = shot_dir('page_signup')
shot = lambda name: d.save_screenshot(os.path.join(shots, name + '.png'))
visible = lambda sel: js("const e = document.querySelector(arguments[0]); return !!e && !e.hidden && e.offsetHeight > 0", sel)
text = lambda sel: js("return document.querySelector(arguments[0]).textContent.trim()", sel)
person = lambda login_id: [p for k in ('pending', 'members') for p in accounts.people()[k] if p['login_id'] == login_id][0]

def wait(check, why, seconds=8):
    end = time.time() + seconds
    while time.time() < end:
        try:
            if check():
                return
        except Exception:
            pass   # 화면이 넘어가는 중
        time.sleep(.1)
    raise AssertionError(f'{why}: {d.current_url}')

def click(sel):
    js("document.querySelector(arguments[0]).click()", sel)

def fresh():
    d.get(BASE + '/tokens.css')
    d.execute_cdp_cmd('Network.clearBrowserCookies', {})   # /api/ledger/에만 붙는 쿠키까지
    js("localStorage.clear()")

def status(path, token):
    req = urllib.request.Request(BASE + path, headers={'Cookie': f'board_session={token}; ledger_session={token}'})
    try:
        return urllib.request.urlopen(req).status
    except urllib.error.HTTPError as e:
        return e.code

def sign_up(login_id, name):
    """가입 창(사이트 로그인 창)을 채워 보냄 (IP마다 한 시간에 세 번 제한은 시험에서 비움)"""
    web_server.signup_times.clear()
    for field, value in (('signup-id', login_id), ('signup-name', name), ('signup-pwd', 'pw1234'), ('signup-pwd2', 'pw1234')):
        d.find_element('id', field).send_keys(value)
    js("document.getElementById('board-signup-form').requestSubmit()")
    wait(lambda: visible('#board-signup-done'), '가입 요청을 보내지 못함')

try:
    # 1) YeYe홈 페이지마다 자기 로그인 칸 아래 '처음이면 회원가입' → 그 페이지의 가입 창이 바로 열림
    for page, label in (('yeye', '홈'), ('stocks', '주식'), ('cards', '카드'), ('memo', '메모'), ('interior', '인테리어'), ('karaoke', '노래'), ('duty', '근무표')):
        fresh()
        d.get(f'{BASE}/{page}/')
        wait(lambda: visible('.auth-join'), f'{page}: 회원가입 단추가 안 보임')
        shot(f'1-{page}')
        click('.auth-join')
        wait(lambda: visible('#board-signup-form') and text('#board-signup-title') == f'{label} 회원가입', f'{page}: 가입 창')
        assert d.current_url == f'{BASE}/board/?next=/{page}/&signup=1', d.current_url
        assert text('#board-signup-scope') == f'관리자가 허락하면 {label}만 쓸 수 있어요.', text('#board-signup-scope')
        assert not visible('#board-gate-form')
    shot('2-signup')
    d.set_window_size(390, 844); time.sleep(.3)
    shot('2-signup-phone')
    assert js("return document.documentElement.scrollWidth <= innerWidth")
    js("document.documentElement.classList.add('theme-dark'); document.body.classList.add('theme-dark')"); time.sleep(.3)
    shot('2-signup-dark')
    d.set_window_size(1280, 900)
    sign_up('nurse1', '간호사')
    assert '근무표만' in text('#board-signup-done-text') and 'nurse1' in text('#board-signup-done-text')
    assert person('nurse1')['signup'] == {'key': 'duty', 'label': '근무표'} and person('nurse1')['features'] == []
    print('JOIN OK')

    # 2) 관리자 페이지: 어디서 가입했는지 보이고, 허락하면 그 기능만 켜짐
    fresh()
    common.admin_device(d, BASE)
    d.get(BASE + '/admin/')
    wait(lambda: '간호사' in text('#pending-list'), '가입 요청이 안 보임')
    assert '근무표에서 가입' in text('#pending-list') and text('#pending-list [data-op="approve"]') == '허락하고 근무표 켜기', text('#pending-list')
    shot('3-admin-pending')
    click('#pending-list [data-op="approve"]')
    wait(lambda: '근무표만 켰어요' in text('#app-msg'), '허락 안내')
    assert person('nurse1')['features'] == ['duty'], person('nurse1')
    on = js("return [...document.querySelectorAll('#member-list input[data-user=\"' + arguments[0] + '\"]:checked')].map(b => b.dataset.feature)", person('nurse1')['id'])
    assert on == ['duty'], on
    shot('3-admin-approved')
    print('APPROVE OK')

    # 3) 가입한 사람: 근무표의 로그인 → 근무표만 열리고 나머지는 막힘
    fresh()
    d.get(BASE + '/board/?next=/duty/&signup=1')
    wait(lambda: visible('#board-signup-form'), '가입 창')
    click('#board-signup-form [data-view="login"]')
    d.find_element('id', 'board-gate-id').send_keys('nurse1')
    d.find_element('id', 'board-gate-pwd').send_keys('pw1234')
    js("document.getElementById('board-gate-form').requestSubmit()")
    wait(lambda: d.current_url == BASE + '/duty/' and visible('#app') and not visible('#auth'), '로그인 뒤 근무표로')
    shot('4-duty')
    token, _ = accounts.login('nurse1', 'pw1234')
    assert status('/api/ledger/duty', token) == 200
    for path in ('/api/ledger/state', '/api/ledger/memo', '/api/ledger/cards', '/api/ledger/home', '/api/ledger/interior', '/api/ledger/stocks',
                 '/api/posts', '/api/memes', '/ev/', '/apt/', '/games/', '/stats/'):
        assert status(path, token) == 403, (path, status(path, token))
    print('ONLY THAT PAGE OK')

    # 4) 로그인해야 여는 화면(유지비)·충전기: 로그인 창에서 '처음이면 회원가입' → 그 화면의 가입
    fresh()
    d.get(BASE + '/ev/')
    wait(lambda: visible('#board-gate-form'), '유지비 로그인 창')
    click('#board-gate-form [data-view="signup"]')
    wait(lambda: text('#board-signup-title') == '유지비 회원가입', '유지비 가입 창')
    fresh()
    d.get(BASE + '/charger/')
    wait(lambda: visible('#need-login'), '충전기 로그인 안내')
    shot('5-charger')
    click('#need-login-link')
    wait(lambda: visible('#board-gate-form'), '충전기 로그인 창')
    click('#board-gate-form [data-view="signup"]')
    wait(lambda: text('#board-signup-title') == '충전기 회원가입', '충전기 가입 창')
    sign_up('driver1', '운전자')
    accounts.approve(person('driver1')['id'])
    assert person('driver1')['features'] == ['charger']
    print('LOCKED PAGE OK')

    # 5) 가계부는 자기 가입 칸에서: 가계부만
    web_server.signup_times.clear()
    fresh()
    d.get(BASE + '/ledger/')
    wait(lambda: visible('#auth'), '가계부 로그인 칸')
    click('#tab-signup')
    for field, value in (('su-id', 'saver1'), ('su-name', '절약'), ('su-pw', 'pw1234'), ('su-pw2', 'pw1234')):
        d.find_element('id', field).send_keys(value)
    shot('6-ledger')
    js("document.getElementById('signup-form').requestSubmit()")
    wait(lambda: '가계부만' in text('#auth-msg'), '가계부 가입 안내')
    accounts.approve(person('saver1')['id'])
    assert person('saver1')['features'] == ['ledger']
    print('LEDGER OK')

    # 6) 대시보드에서 가입: 딱 맞는 기능이 없어 모두 꺼진 채. 게시판에서 가입: 게시판·인기글
    fresh()
    d.get(BASE + '/')
    wait(lambda: visible('#board-gate-form'), '대시보드 로그인 창')
    click('#board-gate-form [data-view="signup"]')
    wait(lambda: '기능을 켜 주면' in text('#board-signup-scope'), '대시보드 가입 안내')
    assert text('#board-signup-title') == '회원가입'
    sign_up('looker1', '구경')
    assert person('looker1')['signup'] is None and '만 쓸 수' not in text('#board-signup-done-text')
    accounts.approve(person('looker1')['id'])
    assert person('looker1')['features'] == []
    fresh()
    d.get(BASE + '/board/')
    wait(lambda: visible('#board-gate-form'), '게시판 로그인 창')
    click('#board-gate-form [data-view="signup"]')
    wait(lambda: text('#board-signup-title') == '게시판·인기글 회원가입', '게시판 가입 창')
    sign_up('reader1', '독자')
    assert person('reader1')['signup']['key'] == 'board'
    print('DASHBOARD OK')
finally:
    d.quit()
    srv.shutdown()
