import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import http.client, json, socket, tempfile, threading, time, urllib.request
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, ledger, interior_live
from config import OWNER_LOGIN_ID
from selenium.webdriver import ActionChains, Chrome
from selenium.webdriver.chrome.options import Options
interior_live.PING = 0.3   # 끊긴 연결을 빨리 알아채게

# 인테리어 앉기·눕기: 가구 가까이 가면 앉기(F)·눕기(G) 단추가 뜨고, 앉으면 자세와 높이가 서버로 가며, '일어나기'나 조이스틱으로 일어남.
# 벽 너머 가구·남이 앉은 자리에는 못 앉고, 앉은 가구를 누가 옮기면 따라가고 지우면 일어남. 새로 고쳐도 앉은 그대로
storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
API, HUB = '/api/ledger/interior', interior_live.HUB


def call(path, body=None, cookie=''):
    r = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None, method='POST' if body is not None else 'GET',
                               headers={'Content-Type': 'application/json', 'Cookie': cookie})
    with urllib.request.urlopen(r) as res:
        return res.headers.get('Set-Cookie'), json.loads(res.read())


def login(name, password):
    return call('/api/ledger/session', {'action': 'login', 'name': name, 'password': password})[0].split(';')[0]


common.owner_login()
me = login(OWNER_LOGIN_ID, common.OWNER_PASSWORD)
ledger.signup('예예', 'pw1234')
ledger.approve(next(p['id'] for p in ledger.people()['pending'] if p['name'] == '예예'))
other = login('예예', 'pw1234')
my_id = ledger.user_for_token(me.split('=', 1)[1])['id']
item = lambda i, t, name, x, z, w, d, h, **k: {'id': i, 'type': t, 'name': name, 'w': w, 'd': d, 'h': h, 'color': '#c89b6d', 'x': x, 'z': z, 'y': 0, 'rot': 0, **k}
SOFA = item(1, 'sofa', '소파', 200, 50, 220, 88, 80)
# 거실(0~600)과 침실(600~1000), 사이는 벽. 침실 의자는 벽에 붙어 있어 거실 쪽 (560, 300)에서 가깝지만 벽 너머
PLAN = {'room': {'w': 1000, 'd': 500, 'h': 240, 'floor': 'oak', 'wall': '#f3ede4', 'shape': 'rect', 'cut': {'pos': 'fr', 'w': 150, 'd': 120, 'off': None},
                 'rooms': [{'id': 13, 'name': '거실', 'kind': 'living', 'x': 0, 'z': 0, 'w': 600, 'd': 500}, {'id': 14, 'name': '침실', 'kind': 'room', 'x': 600, 'z': 0, 'w': 400, 'd': 500}], 'open': []},
        'nextId': 20, 'openings': [], 'parts': [], 'outside': [],
        'items': [SOFA, item(2, 'chair', '의자', 635, 300, 45, 50, 90), item(3, 'bed', '침대', 850, 110, 150, 200, 95), item(4, 'tub', '욕조', 100, 440, 160, 75, 58)]}
pid = call(API, {'action': 'add', 'name': '앉기 시험', 'data': PLAN}, me)[1]['plan']['id']

o = Options()
for a in ['--headless=new', '--window-size=1280,900', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--disable-features=BackForwardCache']:   # 화면을 떠나면 바로 나간 것이 되게
    o.add_argument(a)
if os.path.exists('/opt/pw-browsers/chromium'):
    o.binary_location = '/opt/pw-browsers/chromium'
d = Chrome(options=o)
js = d.execute_script


def until(f, sec=12):
    end = time.time() + sec
    while time.time() < end:
        if f():
            return True
        time.sleep(0.1)
    return False


pos = lambda: dict(HUB.pos.get((pid, my_id)) or {})
act = lambda: pos().get('a')
btn = lambda i: js("const b=document.getElementById(arguments[0]);return b.classList.contains('hidden')?'':b.querySelector('span').textContent", i)
key = lambda k: ActionChains(d).send_keys(k).perform()
edit = lambda v: call(API, {'action': 'edit', 'id': pid, 'ops': [{'k': 'items', 'id': 1, 'v': v}]}, other)
STANDING = ('idle', 'walk', 'run')


def stand_at(x, z, yaw=0, **k):
    """그 자리에 선 채로(또는 k대로) 들어와 걸어 보기"""
    d.get('about:blank')
    assert until(lambda: (pid, my_id) not in HUB.pos), '나가지지 않음'
    with HUB.lock:
        HUB.last[(pid, my_id)] = ({'x': x, 'z': z, 'yaw': yaw, 'a': 'idle', **k}, time.time())
    d.get(BASE + f'/interior/#{pid}')
    assert until(lambda: pos() and js("return document.querySelectorAll('#list .nm').length") >= 3, 30), '도면을 못 불러옴'
    js("document.querySelector('[data-view=walk]').click()")


def joy(dx, dy, done):
    ActionChains(d).move_to_element(d.find_element('id', 'joy')).click_and_hold().move_by_offset(dx, dy).perform()
    ok = until(done)
    ActionChains(d).release().perform()
    return ok


try:
    d.get(BASE + '/interior.css')
    k, v = me.split('=', 1)
    d.add_cookie({'name': k, 'value': v, 'path': '/'})
    js("localStorage.setItem('interior_gesture_seen', JSON.stringify('1'))")

    # ---- 소파 앞: 앉기·눕기 단추, F로 앉으면 자세·높이가 서버로. 다시 F로 일어나 서 있던 자리로
    stand_at(200, 130)
    assert until(lambda: btn('sitBtn') == '앉기' and btn('lieBtn') == '눕기'), (btn('sitBtn'), btn('lieBtn'), pos())
    key('f')
    assert until(lambda: act() == 'sit'), pos()
    p = pos()
    assert 28 <= p['y'] <= 55 and 20 < p['z'] < 90 and abs(abs(p['yaw']) - 3.14) < 0.02, p   # 소파 앞(+z)을 봄
    assert btn('sitBtn') == '일어나기' and btn('lieBtn') == ''
    key('f')
    assert until(lambda: act() in STANDING), pos()
    p = pos()
    assert 'y' not in p and abs(p['z'] - 130) < 3 and abs(p['x'] - 200) < 3, p
    # 단추로 눕고, 조이스틱을 밀면 일어나 걸음
    assert until(lambda: btn('lieBtn') == '눕기')
    js("document.getElementById('lieBtn').click()")
    assert until(lambda: act() == 'loll'), pos()
    assert joy(0, 60, lambda: act() in STANDING and pos()['z'] > 150), pos()

    # ---- 다른 사람이 먼저 앉은 자리: 소파에 누울 수 없고, 앉으면 그 옆자리
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=60)
    c.request('GET', f'{API}/live?plan={pid}', headers={'Cookie': other})
    live_sock, live_res = c.sock, c.getresponse()
    stand_at(200, 130)
    assert until(lambda: btn('sitBtn') == '앉기')
    key('f')
    assert until(lambda: act() == 'sit')
    seat = pos()
    key('f')
    assert until(lambda: act() in STANDING)
    assert 'taken' not in call(API, {'action': 'move', 'id': pid, **seat}, other)[1]
    assert until(lambda: btn('lieBtn') == ''), '남이 앉은 소파에 눕기 단추가 뜸'
    assert until(lambda: btn('sitBtn') == '앉기')
    key('f')
    assert until(lambda: act() == 'sit') and abs(pos()['x'] - seat['x']) > 40, (pos(), seat)
    call(API, {'action': 'move', 'id': pid, 'x': 400, 'z': 300, 'yaw': 0, 'a': 'idle'}, other)
    assert call(API, {'action': 'move', 'id': pid, **pos()}, other)[1].get('taken') is True

    # ---- 앉아 있는 소파를 다른 사람이 옮기면 따라가고, 지우면 일어남 (걸어 보기 밖에서도 앉은 그대로)
    x = pos()['x']
    edit({**SOFA, 'x': 240})
    assert until(lambda: act() == 'sit' and abs(pos()['x'] - x - 40) < 3), (pos(), x)
    js("document.querySelector('[data-view=\"3d\"]').click()"); time.sleep(0.5)
    assert act() == 'sit'
    js("document.querySelector('[data-view=walk]').click()"); time.sleep(0.5)
    assert act() == 'sit' and btn('sitBtn') == '일어나기'
    edit(None)
    assert until(lambda: act() in STANDING), pos()
    live_sock.shutdown(socket.SHUT_RDWR); live_sock.close(); live_res.close()

    # ---- 바닥에 앉기(채팅의 몸짓) → 다른 몸짓을 하면 일어남
    js("document.querySelector('#emotes [data-a=floor]').click()")
    assert until(lambda: act() == 'floor'), pos()
    js("document.querySelector('#emotes [data-a=look]').click()")
    assert until(lambda: act() == 'look' and 'y' not in pos()), pos()

    # ---- 벽 너머 의자에는 단추가 안 뜸, 침대는 눕기와 걸터앉기
    stand_at(560, 300); time.sleep(1)
    assert btn('sitBtn') == '' and btn('lieBtn') == '', (btn('sitBtn'), btn('lieBtn'))
    stand_at(740, 130)
    assert until(lambda: btn('lieBtn') == '눕기' and btn('sitBtn') == '앉기'), (btn('sitBtn'), btn('lieBtn'))
    key('g')
    assert until(lambda: act() == 'lie') and 30 <= pos()['y'] <= 70 and pos()['x'] < 850, pos()   # 가까운 쪽 자리
    # 새로 고쳐도 누운 그대로, 단추로 일어나면 침대 밖
    lying = pos()
    stand_at(**lying)
    assert until(lambda: btn('sitBtn') == '일어나기') and act() == 'lie' and abs(pos()['x'] - lying['x']) < 1, (pos(), lying)
    js("document.getElementById('sitBtn').click()")
    assert until(lambda: act() in STANDING), pos()
    p = pos()
    assert not (775 - 10 < p['x'] < 925 + 10 and p['z'] < 210 + 10), p

    # ---- 욕조: 몸 담그기
    stand_at(100, 370)
    assert until(lambda: btn('sitBtn') == '몸 담그기'), btn('sitBtn')
    key('f')
    assert until(lambda: act() == 'tub') and pos()['y'] <= 15, pos()
    # 1인칭으로 바꿔도 앉은 그대로, 조이스틱으로 일어남
    js("document.getElementById('walkCam').click()"); time.sleep(0.4)
    assert act() == 'tub' and btn('sitBtn') == '일어나기'
    assert joy(0, -60, lambda: act() in STANDING), pos()
    errs = [x for x in d.get_log('browser') if x['level'] == 'SEVERE' and 'favicon' not in x['message']] if hasattr(d, 'get_log') else []
    assert not errs, errs
finally:
    d.quit()
print('e2e_interior_seat OK')
