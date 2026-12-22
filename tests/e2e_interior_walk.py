import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import tempfile, threading, time, socket, json, urllib.request
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, interior_live
from config import OWNER_LOGIN_ID
from selenium.webdriver import Chrome, ActionChains
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By

# 인테리어 걸어 보기: 왼쪽 아래 조이스틱으로 걷고, 닫힌 문은 못 지나가며, 문 가까이에서 🚪 버튼(F 키)으로 열면 지나감.
# 연 문은 함께 보는 사람에게도 (서버가 기억해 hello·door 소식으로)
storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
API = '/api/ledger/interior'


def call(path, body, cookie=''):
    r = urllib.request.Request(BASE + path, data=json.dumps(body).encode(), method='POST',
                               headers={'Content-Type': 'application/json', 'Cookie': cookie})
    with urllib.request.urlopen(r) as res:
        return res.headers.get('Set-Cookie'), json.loads(res.read())


common.owner_login()   # 원래 관리자(아이디 thesing87)의 비밀번호를 정해 둠 (관리자 암호는 없음)
cookie = call('/api/ledger/session', {'action': 'login', 'name': OWNER_LOGIN_ID, 'password': common.OWNER_PASSWORD})[0].split(';')[0]
# 방 하나(400×350)를 가로 칸막이 벽(z 170~180)으로 나누고, 현관 쪽 문(o9) 바로 앞에 칸막이 문(p14, x 70~220)
PLAN = {'room': {'w': 400, 'd': 350, 'h': 240, 'floor': 'oak', 'wall': '#f3ede4', 'shape': 'rect', 'cut': {'pos': 'fr', 'w': 150, 'd': 120, 'off': None},
                 'rooms': [{'id': 13, 'name': '방', 'kind': 'room', 'x': 0, 'z': 0, 'w': 400, 'd': 350}], 'open': []},
        'nextId': 15, 'items': [], 'outside': [],
        'openings': [{'id': 9, 'type': 'door', 'wall': 'r13b', 'off': 110, 'w': 90, 'h': 210, 'sill': 0, 'hinge': 'left', 'swing': 'in'}],
        'parts': [{'id': 14, 'axis': 'h', 'at': 170, 'a0': 0, 'len': 400, 't': 10, 'dw': 150, 'doff': 70, 'dh': 210, 'dk': 'door', 'dside': -1, 'dlo': True}]}
pid = call(API, {'action': 'add', 'name': '문 시험', 'data': PLAN}, cookie)[1]['plan']['id']

o = Options()
for a in ['--headless=new', '--window-size=1280,900', '--use-angle=swiftshader', '--enable-unsafe-swiftshader']:
    o.add_argument(a)
if os.path.exists('/opt/pw-browsers/chromium'):
    o.binary_location = '/opt/pw-browsers/chromium'
d = Chrome(options=o)
js = d.execute_script


def pos():
    """서버가 받은 내 아바타 자리 (화면이 0.15초마다 보냄)"""
    ps = [v for (p, u), v in interior_live.HUB.pos.items() if p == pid]
    return ps[0] if ps else None


def push(dx, dy, sec, until=None):
    """조이스틱 손잡이를 가운데에서 (dx, dy)만큼 끌어 sec초 동안. until(자리)이 있으면 거기 닿을 때까지 더 (많아야 15초:
    그래픽 카드 없이 그리는 시험 크롬은 PC가 바쁘면 느리게 걸음)"""
    joy = d.find_element(By.ID, 'joy')
    ActionChains(d).move_to_element(joy).click_and_hold().move_by_offset(dx, dy).perform()
    time.sleep(sec)
    end = time.time() + 15
    while until and not until(pos()) and time.time() < end:
        time.sleep(0.1)
    ActionChains(d).release().perform()
    time.sleep(0.5)


try:
    d.get(BASE + f'/interior/#{pid}')
    time.sleep(1.5)
    if d.find_element(By.ID, 'auth').is_displayed():
        # 로그인 전에 도면을 읽으려다 받은 401은 로그인 창을 띄우는 정상 답. 그것만 있는지 보고 비워 둠 (맨 끝에서는 로그인 뒤 오류만 봄)
        early = [x for x in d.get_log('browser') if x['level'] == 'SEVERE']
        assert all(API in x['message'] and '401' in x['message'] for x in early), early
        d.find_element(By.ID, 'loginName').send_keys(OWNER_LOGIN_ID)
        d.find_element(By.ID, 'loginPw').send_keys(common.OWNER_PASSWORD)
        d.find_element(By.CSS_SELECTOR, '#loginForm button[type=submit]').click()
    end = time.time() + 20
    while time.time() < end and not pos():
        time.sleep(0.3)
    p0 = pos()
    assert p0, '함께 보기에 들어오지 못함'
    # 걸어 보기: 조이스틱이 보이고 문 버튼은 현관문 가까이라 보임 (조이스틱은 걸어 보기에서만)
    assert not d.find_element(By.ID, 'joy').is_displayed()
    js("document.querySelector('[data-view=walk]').click()")
    time.sleep(0.8)
    assert d.find_element(By.ID, 'joy').is_displayed()
    p0 = pos()
    assert 80 < p0['x'] < 200 and p0['z'] > 250, p0
    # 위로 밀면 앞(-z)으로 걷다가 닫힌 칸막이 문에 막힘
    push(0, -60, 3, lambda p: p['z'] < 215)
    p1 = pos()
    assert 190 < p1['z'] < 215, p1
    btn = d.find_element(By.ID, 'doorBtn')
    assert btn.is_displayed() and btn.text.replace('🚪', '').strip() == '열기', btn.text
    # 문 열기 → 서버가 기억, 버튼은 '닫기', 이제 지나감
    btn.click()
    time.sleep(0.8)
    assert interior_live.HUB.doors.get(pid) == {'p14'}, interior_live.HUB.doors
    assert btn.text.replace('🚪', '').strip() == '닫기'
    push(0, -60, 2, lambda p: p['z'] < 140)
    p2 = pos()
    assert p2['z'] < 140, p2
    # 열린 문짝(경첩 x 75에서 안쪽 방으로 선 판)에도 부딪힘: 왼쪽으로 밀어도 문짝 앞에서 멈춤
    push(-60, 0, 1.5, lambda p: p['x'] < 105)
    p2b = pos()
    assert 95 < p2b['x'] < 105, p2b
    push(0, -40, 0.3)   # 다시 앞을 봄 (아래 '되돌아가기'가 카메라 쪽 = +z가 되게)
    # 문을 F 키로 닫으면 다시 막힘: 되돌아가려 해도 칸막이 앞에서 멈춤
    ActionChains(d).send_keys('f').perform()
    time.sleep(0.5)
    assert interior_live.HUB.doors.get(pid) == set(), interior_live.HUB.doors
    push(0, 60, 3)   # 아래로 = 카메라 쪽으로 돌아서 걸음
    p3 = pos()
    assert p3['z'] < 160, p3
    # 다른 사람이 문을 열면 내 화면에서도 열려 지나감
    with interior_live.HUB.lock:
        interior_live.HUB.doors[pid] = {'p14'}
        interior_live.HUB._send(pid, 'door', {'id': 999, 'what': 'p14', 'open': True})
    time.sleep(0.4)
    push(0, 60, 2, lambda p: p['z'] > 200)
    p4 = pos()
    assert p4['z'] > 200, p4
    # 휴대폰: 조이스틱은 왼쪽 아래, 채팅은 그 위
    d.set_window_size(390, 844)
    # 아래 시트가 다 접힐 때까지 (0.22초에 걸쳐 접히며 조이스틱도 따라 내려감)
    end = time.time() + 10
    while time.time() < end and not js("return document.getElementById('side').classList.contains('collapsed') && document.getElementById('side').getAnimations().length === 0"):
        time.sleep(0.1)
    time.sleep(0.6)
    jr = js("return document.getElementById('joy').getBoundingClientRect().toJSON()")
    cr = js("return document.getElementById('chatBox').getBoundingClientRect().toJSON()")
    assert jr['left'] < 40 and jr['bottom'] > 700, jr
    assert cr['bottom'] <= jr['top'] + 1, (cr, jr)
    errs = [x for x in d.get_log('browser') if x['level'] == 'SEVERE'] if hasattr(d, 'get_log') else []
    assert not errs, errs
finally:
    d.quit()
print('e2e_interior_walk OK')
