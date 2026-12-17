import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT, owner_login, OWNER_PASSWORD
import common
import tempfile, threading, time, socket
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, system_status, accounts
from config import OWNER_LOGIN_ID
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

# 대시보드 로그인: 로그인 전에는 대시보드 대신 로그인 창(/board/?next=/)이 뜨고, 관리자로 로그인하면 대시보드로 돌아와
# 카드·만화 메뉴와 NAS 상태 카드가 보임. 로그아웃하면 다시 로그인 창. 허락받은 손님도 로그인하면 원래 가려던 화면으로
# (이 시험 PC에는 /proc이 없을 수 있어 NAS 값은 흉내냄)
_proc = {'/proc/stat': 'cpu  100 0 100 800 0 0 0\n',
         '/proc/meminfo': 'MemTotal: 2000000 kB\nMemAvailable: 1000000 kB\nSwapTotal: 1000 kB\nSwapFree: 1000 kB\n',
         '/proc/loadavg': '0.50 0.40 0.30 1/2 3\n', '/proc/uptime': '7200.0 0\n'}
system_status._read = lambda path: _proc[path]
system_status.CPU_SAMPLE_SECONDS = 0
storage.init_db()
owner_login()   # 원래 관리자(아이디 thesing87)의 비밀번호를 정해 둠 (관리자 암호는 없음)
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
navs = lambda: js("return [...document.querySelectorAll('.site-nav [data-nav]')].map(a => a.dataset.nav)")
visible = lambda i: js(f"const e = document.getElementById('{i}'); return !!e && !e.hidden && e.offsetHeight > 0")
try:
    # 로그인 전: 대시보드 대신 로그인 창
    d.get(BASE + '/'); time.sleep(1.5)
    assert d.current_url == BASE + '/board/?next=/', d.current_url
    assert visible('board-gate') and js("return document.getElementById('board-gate-title').textContent") == '로그인'
    # 관리자도 같은 로그인 창에 아이디(thesing87)로: 틀린 비밀번호는 안내, 맞으면 대시보드로 돌아옴 (관리자 암호 로그인은 없음)
    assert not js("return !!document.getElementById('admin-pwd-input')")
    gate_login = lambda login_id, pw: js("document.getElementById('board-gate-id').value = arguments[0]; document.getElementById('board-gate-pwd').value = arguments[1];"
                                         "document.getElementById('board-gate-form').requestSubmit()", login_id, pw)
    gate_login(OWNER_LOGIN_ID, '틀림'); time.sleep(1)
    assert js("return document.getElementById('board-gate-error').textContent"), 'no error'
    web_server._clear_auth_failures('127.0.0.1')
    gate_login(OWNER_LOGIN_ID, OWNER_PASSWORD); time.sleep(2.5)
    assert d.current_url == BASE + '/', d.current_url
    assert js("return localStorage.getItem('admin_token')")   # 관리자 기기: 로그인 값을 기억 (nav.js가 me 답에서)
    assert 'card' in navs() and 'comics' in navs(), navs()
    assert visible('card-system')
    body = js("return document.getElementById('system-body').textContent")
    assert 'CPU' in body and '메모리' in body and '디스크' in body and '수집기' in body and '동영상 변환' in body, body
    assert '켜진 지 2시간' in js("return document.getElementById('system-sub').textContent") or '확인 필요' in js("return document.getElementById('system-sub').textContent")
    assert js("return document.getElementById('admin-label').textContent") == '관리자'
    print('LOGIN OK')
    # 로그아웃 (확인 창) → 다시 로그인 창
    js("document.getElementById('admin-btn').click()")
    d.switch_to.alert.dismiss()
    assert js("return localStorage.getItem('admin_token')")
    js("document.getElementById('admin-btn').click()")
    d.switch_to.alert.accept(); time.sleep(2)
    assert not js("return localStorage.getItem('admin_token')")
    assert d.current_url == BASE + '/board/?next=/', d.current_url
    print('LOGOUT OK')
    # 관리자로 로그인했던 기기(로그인 값만 있고 쿠키는 지움): 로그인 창에서 쿠키를 다시 받아 대시보드로 바로 돌아감
    js("localStorage.setItem('admin_token', arguments[0])", common.ADMIN_KEY)
    d.delete_all_cookies()
    d.get(BASE + '/'); time.sleep(2.5)
    assert d.current_url == BASE + '/', d.current_url
    assert visible('card-system')
    print('OLD DEVICE OK')
    # 허락받은 손님: 가려던 화면(유지비)에서 로그인 창 → 로그인하면 그 화면으로. 대시보드에 관리자 카드는 없음
    js("localStorage.clear()")
    d.delete_all_cookies()
    accounts.signup('guest1', '손님', 'pw1234')
    guest_id = accounts.people()['pending'][0]['id']
    accounts.approve(guest_id)
    accounts.set_features(guest_id, ['ev'])
    d.get(BASE + '/ev/'); time.sleep(1.5)
    assert d.current_url == BASE + '/board/?next=/ev/', d.current_url
    js("document.getElementById('board-gate-id').value = 'guest1'; document.getElementById('board-gate-pwd').value = 'pw1234';"
       "document.getElementById('board-gate-form').requestSubmit()"); time.sleep(2)
    assert d.current_url == BASE + '/ev/', d.current_url
    d.get(BASE + '/'); time.sleep(1.5)
    assert d.current_url == BASE + '/' and not visible('card-system') and 'card' not in navs()
    assert js("return document.getElementById('admin-label').textContent") == '로그아웃'   # 회원은 로그아웃 단추
    # 다른 사이트 주소는 next로 받지 않음
    d.get(BASE + '/board/?next=//example.com/'); time.sleep(1.5)
    assert d.current_url.startswith(BASE + '/board/'), d.current_url
    print('MEMBER OK')
    # 휴대폰: 아이콘 버튼, 넘침 없음
    d.get(BASE + '/'); time.sleep(1.5)
    d.set_window_size(390, 844); time.sleep(.5)
    assert js("return document.getElementById('admin-btn').getBoundingClientRect().width") < 40
    assert js("return document.documentElement.scrollWidth <= innerWidth")
    print('MOBILE OK')
finally:
    d.quit()
    srv.shutdown()
