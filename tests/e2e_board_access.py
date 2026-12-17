"""키워드 게시판 손님 화면: 로그인 전에는 로그인 창만, 가입 요청 → 관리 패널 '사용자'에서 게시판을 골라 허락 →
손님은 고른 게시판의 글만 보고 안 읽은 글·보관함 보기와 별표가 없음. 예전에 관리자로 로그인한 기기(로그인 키만 기억)는
그대로 모든 게시판. 메인 대시보드는 로그인 전이면 게시판 카드에 안내만"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT, shot_dir
import tempfile, threading, time, socket
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', ADMIN_PASSWORD='Secr3t!', TELEGRAM_TOKEN='')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, board_access
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

def make_post(pid, title):
    return {'id': pid, 'title': title, 'author': 'a', 'date': 'd', 'views': '1', 'votes': '3', 'comment_count': '1',
            'link': '/' + pid, 'content': [], 'videos': [], 'comments': []}

storage.init_db()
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
    # 가입 요청
    js("document.getElementById('board-gate-name').value = '손님'; document.getElementById('board-gate-pwd').value = 'pw12'")
    js("document.getElementById('board-signup').click()"); time.sleep(1)
    assert '가입 요청' in js("return document.getElementById('board-gate-hint').textContent")
    assert [p['name'] for p in board_access.people()['pending']] == ['손님']
    # 허락 전 로그인은 안내
    js("document.getElementById('board-gate-pwd').value = 'pw12'; document.getElementById('board-gate-form').requestSubmit()"); time.sleep(1)
    assert '허락' in js("return document.getElementById('board-gate-error').textContent")
    d.save_screenshot(os.path.join(shots, '1-gate.png'))
    print('GATE OK')

    # 2) 관리자: 로그인 창의 '관리자 로그인'으로 들어가 '사용자' 탭에서 캐스퍼만 골라 허락
    js("document.querySelector('.board-gate-admin').click()")
    js("document.getElementById('admin-pwd-input').value = 'Secr3t!'; document.getElementById('login-form').requestSubmit()"); time.sleep(2.5)
    assert not visible('#board-gate')
    assert sorted(titles()) == ['비밀 글', '캐스퍼 글'], titles()
    js("document.querySelector('[data-action=\"open-settings\"]').click()"); time.sleep(0.5)
    js("document.querySelector('.settings-tab[data-tab=\"users\"]').click()"); time.sleep(1.5)
    assert '손님' in js("return document.getElementById('settings-users-pending').textContent")
    js(f"document.querySelector('#settings-users-pending input[value=\"{g_car}\"]').click()")
    js("document.querySelector('#settings-users-pending [data-op=\"approve\"]').click()"); time.sleep(1.5)
    assert '손님' in js("return document.getElementById('settings-users-members').textContent")
    assert board_access.people()['members'][0]['groups'] == [g_car]
    d.save_screenshot(os.path.join(shots, '2-users.png'))
    # 체크를 바꾸면 바로 저장 (비밀도 켰다가 다시 끔)
    js(f"document.querySelector('#settings-users-members input[value=\"{g_sec}\"]').click()"); time.sleep(1.5)
    assert board_access.people()['members'][0]['groups'] == sorted([g_car, g_sec])
    js(f"document.querySelector('#settings-users-members input[value=\"{g_sec}\"]').click()"); time.sleep(1.5)
    assert board_access.people()['members'][0]['groups'] == [g_car]
    print('ADMIN PANEL OK')

    # 3) 관리자 로그아웃 → 다시 로그인 창. 손님으로 로그인하면 캐스퍼 글만, 손님에게 없는 보기·별표는 숨김
    js("document.querySelector('[data-action=\"logout\"]').click()"); time.sleep(1)
    d.delete_all_cookies()
    d.get(BASE + '/board/'); time.sleep(1.5)
    assert visible('#board-gate')
    js("document.getElementById('board-gate-name').value = '손님'; document.getElementById('board-gate-pwd').value = 'pw12'")
    js("document.getElementById('board-gate-form').requestSubmit()"); time.sleep(2.5)
    assert not visible('#board-gate')
    assert titles() == ['캐스퍼 글'], titles()
    assert js("return document.body.classList.contains('is-member')")
    assert '손님' in js("return document.getElementById('member-logout').textContent")
    tabs = js("return [...document.querySelectorAll('#view-bar-tabs [data-filter]')].map(b => b.dataset.filter)")
    assert 'unread' not in tabs and 'saved' not in tabs and 'comments' not in tabs, tabs
    assert not js("return [...document.querySelectorAll('.star-btn')].some(b => b.offsetHeight > 0)")
    d.save_screenshot(os.path.join(shots, '3-guest.png'))
    # 손님 로그아웃
    js("document.getElementById('member-logout').click()"); time.sleep(1.5)
    assert visible('#board-gate')
    print('GUEST VIEW OK')

    # 4) 예전에 관리자로 로그인한 기기 (쿠키 없이 로그인 키만): 그대로 모든 게시판
    d.delete_all_cookies()
    js(f"localStorage.setItem('admin_token', '{web_server.ADMIN_TOKEN}')")
    d.get(BASE + '/board/'); time.sleep(2)
    assert not visible('#board-gate') and sorted(titles()) == ['비밀 글', '캐스퍼 글'], titles()
    print('OLD ADMIN DEVICE OK')

    # 5) 대시보드: 로그인 전이면 게시판 카드에 안내, 인기글·통계 카드는 숨김
    d.delete_all_cookies()
    js("localStorage.removeItem('admin_token')")
    d.get(BASE + '/'); time.sleep(2)
    assert '로그인' in js("return document.getElementById('board-sub').textContent")
    assert not visible('#card-popular') and not visible('#card-stats')
    d.save_screenshot(os.path.join(shots, '4-dashboard.png'))
    print('DASHBOARD OK')
finally:
    d.quit()
