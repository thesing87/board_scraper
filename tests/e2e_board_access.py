"""키워드 게시판 회원 화면: 로그인 전에는 로그인 창만, 가입 요청 → 관리자 페이지(/admin/)에서 허락하고 '게시판·인기글'을 켜고
게시판을 고름 → 회원은 고른 게시판의 글만 보고 안 읽은 글·보관함 보기와 별표가 없음. 게시판 기능이 없으면 안내만.
관리자로 로그인한 기기(로그인 값만 기억)는 그대로 모든 게시판. 메인 대시보드는 로그인 전이면 로그인 창"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT, shot_dir, owner_login, OWNER_PASSWORD
import common
import tempfile, threading, time, socket
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, accounts
from config import OWNER_LOGIN_ID
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

def make_post(pid, title):
    return {'id': pid, 'title': title, 'author': 'a', 'date': 'd', 'views': '1', 'votes': '3', 'comment_count': '1',
            'link': '/' + pid, 'content': [], 'videos': [], 'comments': []}

storage.init_db()
owner_login()   # 원래 관리자(아이디 thesing87)의 비밀번호를 정해 둠 (관리자 암호는 없음)
g_car, _ = storage.save_group(None, '캐스퍼', [{'board': 'car', 'keyword': '캐스퍼'}])
g_sec, _ = storage.save_group(None, '비밀', [{'board': 'car', 'keyword': '비밀'}])
storage.save_keyword_post('car', '캐스퍼', make_post('901', '캐스퍼 글'), is_new=True)
storage.save_keyword_post('car', '비밀', make_post('902', '비밀 글'), is_new=True)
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
visible = lambda sel: js(f"const e = document.querySelector('{sel}'); return !!e && !e.hidden && e.offsetHeight > 0")
titles = lambda: js("return [...document.querySelectorAll('#feed .post-title')].map(e => e.textContent.trim())")
shots = shot_dir('board_access')
try:
    # 1) 로그인 전: 로그인 창만, 글은 없음
    d.get(BASE + '/board/'); time.sleep(1.5)
    assert visible('#board-gate'), '로그인 창이 안 보임'
    assert titles() == [], titles()
    d.save_screenshot(os.path.join(shots, '1-gate.png'))
    # 회원가입 화면: 아이디를 이미 쓰면 바로 알려 줌, 비밀번호 확인이 다르면 안내
    accounts.signup('taken1', '먼저', 'pw0000')
    js("document.querySelector('[data-action=\"gate-view\"][data-view=\"signup\"]').click()")
    assert visible('#board-signup-form') and not visible('#board-gate-form')
    def fill(field, value):
        el = d.find_element('id', field)
        el.clear(); el.send_keys(value)
    fill('signup-id', 'taken1'); d.find_element('id', 'signup-name').click(); time.sleep(1)
    assert '이미' in js("return document.getElementById('signup-id-note').textContent")
    fill('signup-id', 'Guest1'); d.find_element('id', 'signup-name').click(); time.sleep(1)
    assert '쓸 수 있는' in js("return document.getElementById('signup-id-note').textContent")
    fill('signup-name', '손님'); fill('signup-pwd', 'pw1234'); fill('signup-pwd2', 'pw9999'); fill('signup-note', '회사 동료예요')
    js("document.getElementById('board-signup-form').requestSubmit()"); time.sleep(0.5)
    assert '확인' in js("return document.getElementById('board-signup-error').textContent")
    d.save_screenshot(os.path.join(shots, '1-signup.png'))
    fill('signup-pwd2', 'pw1234')
    js("document.getElementById('board-signup-form').requestSubmit()"); time.sleep(1)
    assert visible('#board-signup-done') and 'guest1' in js("return document.getElementById('board-signup-done-text').textContent")
    assert [(p['login_id'], p['name']) for p in accounts.people()['pending']] == [('taken1', '먼저'), ('guest1', '손님')]
    d.save_screenshot(os.path.join(shots, '1-signup-done.png'))
    # 허락 전 로그인은 안내 (아이디는 가입할 때 넣은 것이 미리 들어가 있음)
    js("document.querySelector('#board-signup-done [data-action=\"gate-view\"]').click()")
    assert js("return document.getElementById('board-gate-id').value") == 'guest1'
    js("document.getElementById('board-gate-pwd').value = 'pw1234'; document.getElementById('board-gate-form').requestSubmit()"); time.sleep(1)
    assert '허락' in js("return document.getElementById('board-gate-error').textContent")
    accounts.remove(accounts.people()['pending'][0]['id'])
    print('GATE OK')

    # 2) 관리자: 같은 로그인 창에 관리자 아이디(thesing87)로 들어가고, 관리자 페이지(/admin/)에서 허락 → 게시판·인기글을 켜고 캐스퍼만
    assert not js("return !!document.querySelector('.board-gate-admin')")   # 관리자 암호 로그인은 없음
    js("document.getElementById('board-gate-id').value = arguments[0]; document.getElementById('board-gate-pwd').value = arguments[1];"
       "document.getElementById('board-gate-form').requestSubmit()", OWNER_LOGIN_ID, OWNER_PASSWORD)
    time.sleep(2.5)
    assert js("return localStorage.getItem('admin_token')")   # 관리자로 로그인하면 이 기기가 관리자 기기 (로그인 값을 기억)
    assert not visible('#board-gate')
    assert sorted(titles()) == ['비밀 글', '캐스퍼 글'], titles()
    # 게시판 관리 창의 '사용자' 탭은 관리자 페이지 안내
    js("document.querySelector('[data-action=\"open-settings\"]').click()"); time.sleep(0.5)
    js("document.querySelector('.settings-tab[data-tab=\"users\"]').click()"); time.sleep(0.5)
    assert js("return !!document.querySelector('[data-pane=\"users\"] a[href=\"/admin/\"]')")
    d.get(BASE + '/admin/'); time.sleep(1.5)
    pending_text = js("return document.getElementById('pending-list').textContent")
    assert '손님' in pending_text and 'guest1' in pending_text and '회사 동료예요' in pending_text, pending_text
    js("document.querySelector('#pending-list [data-op=\"approve\"]').click()"); time.sleep(1.5)
    uid = [m for m in accounts.people()['members'] if m['login_id'] == 'guest1'][0]['id']
    member = lambda: [m for m in accounts.people()['members'] if m['id'] == uid][0]
    assert member()['features'] == []
    js(f"document.querySelector('#member-list input[data-feature=\"board\"][data-user=\"{uid}\"]').click()"); time.sleep(1.5)
    assert member()['features'] == ['board']
    js(f"document.querySelector('#member-list input[data-group=\"{g_car}\"][data-user=\"{uid}\"]').click()"); time.sleep(1.5)
    assert member()['groups'] == [g_car]
    d.save_screenshot(os.path.join(shots, '2-admin.png'))
    # 비밀번호 초기화: 임시 비밀번호가 관리자 페이지에만 보임 (회원은 이걸로 로그인)
    js(f"window.confirm = () => true; document.querySelector('#member-list [data-op=\"reset\"][data-user=\"{uid}\"]').click()"); time.sleep(1.5)
    temp = js("const c = document.querySelector('#member-list .temp code'); return c ? c.textContent : ''")
    assert len(temp) == 8, temp
    d.get(BASE + '/board/'); time.sleep(1.5)
    print('ADMIN PANEL OK')

    # 3) 관리자 로그아웃 → 다시 로그인 창. 손님으로 로그인하면 캐스퍼 글만, 손님에게 없는 보기·별표는 숨김
    js("document.querySelector('[data-action=\"logout\"]').click()"); time.sleep(1)
    d.delete_all_cookies()
    d.get(BASE + '/board/'); time.sleep(1.5)
    assert visible('#board-gate')
    js("document.getElementById('board-gate-id').value = 'guest1'; document.getElementById('board-gate-pwd').value = '" + temp + "'")
    js("document.getElementById('board-gate-form').requestSubmit()"); time.sleep(2.5)
    assert not visible('#board-gate')
    assert titles() == ['캐스퍼 글'], titles()
    assert js("return document.body.classList.contains('is-member')")
    assert '손님' in js("return document.getElementById('member-account').textContent")
    tabs = js("return [...document.querySelectorAll('#view-bar-tabs [data-filter]')].map(b => b.dataset.filter)")
    assert 'unread' not in tabs and 'saved' not in tabs and 'comments' not in tabs, tabs
    assert not js("return [...document.querySelectorAll('.star-btn')].some(b => b.offsetHeight > 0)")
    d.save_screenshot(os.path.join(shots, '3-guest.png'))
    # 내 계정: 비밀번호 바꾸기 (확인이 다르면 안내) → 로그아웃
    js("document.getElementById('member-account').click()"); time.sleep(0.3)
    assert visible('#board-account') and 'guest1' in js("return document.getElementById('board-account-who').textContent")
    js(f"""document.getElementById('account-pwd').value = '{temp}'; document.getElementById('account-new').value = 'newpw99';
          document.getElementById('account-new2').value = 'newpw98'; document.getElementById('board-password-form').requestSubmit()""")
    time.sleep(0.5)
    assert '확인' in js("return document.getElementById('board-account-error').textContent")
    js("document.getElementById('account-new2').value = 'newpw99'; document.getElementById('board-password-form').requestSubmit()"); time.sleep(1.5)
    assert visible('#board-account-done') and '바꿨어요' in js("return document.getElementById('board-account-done').textContent")
    d.save_screenshot(os.path.join(shots, '3-account.png'))
    js("document.getElementById('member-logout').click()"); time.sleep(1.5)
    assert visible('#board-gate')
    print('GUEST VIEW OK')

    # 4) 관리자로 로그인한 기기 (쿠키 없이 로그인 값만 기억): 그대로 모든 게시판
    d.delete_all_cookies()
    js("localStorage.setItem('admin_token', arguments[0])", common.ADMIN_KEY)
    d.get(BASE + '/board/'); time.sleep(2)
    assert not visible('#board-gate') and sorted(titles()) == ['비밀 글', '캐스퍼 글'], titles()
    print('OLD ADMIN DEVICE OK')

    # 5) 대시보드: 로그인 전이면 대시보드 대신 로그인 창 (로그인하면 대시보드로, e2e_dashboard_login.py)
    d.delete_all_cookies()
    js("localStorage.removeItem('admin_token')")
    d.get(BASE + '/'); time.sleep(2)
    assert d.current_url == BASE + '/board/?next=/' and visible('#board-gate'), d.current_url
    assert js("return document.getElementById('board-gate-title').textContent") == '로그인'
    d.save_screenshot(os.path.join(shots, '4-dashboard.png'))
    print('DASHBOARD OK')
finally:
    d.quit()
