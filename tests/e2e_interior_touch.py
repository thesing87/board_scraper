import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import tempfile, threading, time, socket, json, urllib.request
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server
from config import OWNER_LOGIN_ID
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

# 인테리어 휴대폰 손가락: ✥·↻를 오래 눌러도 메뉴가 안 뜨고, 그다음 끌기가 저장·되돌리기까지 됨. 길게 눌러 뜬 메뉴는 손을 떼도 안 눌림.
# 앱 뒤로 버튼은 가구 놓기·벽 그리기를 그만둠 · '처음 예시로'는 물어봄 · 복제는 같은 방 바로 옆에
storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
API = '/api/ledger/interior'


def call(path, body=None, cookie=''):
    r = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None, method='POST' if body is not None else 'GET',
                               headers={'Content-Type': 'application/json', 'Cookie': cookie})
    with urllib.request.urlopen(r) as res:
        return res.headers.get('Set-Cookie'), json.loads(res.read())


common.owner_login()
cookie = call('/api/ledger/session', {'action': 'login', 'name': OWNER_LOGIN_ID, 'password': common.OWNER_PASSWORD})[0].split(';')[0]
# 거실(500×400) 오른쪽에 침실(400×400)
PLAN = {'room': {'w': 900, 'd': 400, 'h': 240, 'floor': 'oak', 'wall': '#f3ede4', 'shape': 'rect', 'cut': {'pos': 'fr', 'w': 150, 'd': 120, 'off': None},
                 'rooms': [{'id': 13, 'name': '거실', 'kind': 'living', 'x': 0, 'z': 0, 'w': 500, 'd': 400}, {'id': 14, 'name': '침실', 'kind': 'room', 'x': 500, 'z': 0, 'w': 400, 'd': 400}], 'open': []},
        'nextId': 20, 'openings': [], 'parts': [], 'outside': [],
        'items': [{'id': 1, 'type': 'desk', 'name': '책상', 'w': 120, 'd': 60, 'h': 74, 'color': '#c89b6d', 'x': 250, 'z': 200, 'y': 0, 'rot': 0},
                  {'id': 2, 'type': 'bed', 'name': '침대', 'w': 150, 'd': 200, 'h': 95, 'color': '#8fb3d9', 'x': 600, 'z': 110, 'y': 0, 'rot': 0}]}
pid = call(API, {'action': 'add', 'name': '손가락 시험', 'data': PLAN}, cookie)[1]['plan']['id']

o = Options()
for a in ['--headless=new', '--window-size=1280,900', '--use-angle=swiftshader', '--enable-unsafe-swiftshader']:
    o.add_argument(a)
o.add_experimental_option('mobileEmulation', {'deviceMetrics': {'width': 390, 'height': 780, 'pixelRatio': 1, 'touch': True, 'mobile': True}})
if os.path.exists('/opt/pw-browsers/chromium'):
    o.binary_location = '/opt/pw-browsers/chromium'
d = Chrome(options=o)
js = d.execute_script


def saved(what='items'):
    data = call(f'{API}?id={pid}', cookie=cookie)[1]['plan']['data']
    return {i['id']: i for i in data['items']} if what == 'items' else data


def until(f, sec=15):
    end = time.time() + sec
    while time.time() < end:
        if f():
            return True
        time.sleep(0.1)
    return False


def touch(kind, *ps):
    d.execute_cdp_cmd('Input.dispatchTouchEvent', {'type': kind, 'touchPoints': [{'x': x, 'y': y} for x, y in ps]})


def steady(at):
    """at()이 알려 주는 화면 자리. 시트가 오르내리며 화면 크기가 바뀌는 동안은 단추도 움직이므로, 다시 그려도 그대로일 때까지 기다림"""
    frame = "const f=arguments[0];let n=0;(function g(){++n>3?f():requestAnimationFrame(g)})()"
    p, same, end = at(), 0, time.time() + 15
    while same < 2 and time.time() < end:
        d.execute_async_script(frame)
        n = at()
        same = same + 1 if n == p else 0
        p = n
    return p


def center(q):
    return steady(lambda: js("const r=document.querySelector(arguments[0]).getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]", q))


def hold(p, sec=0.9):
    touch('touchStart', p); time.sleep(sec); touch('touchEnd'); time.sleep(0.5)


def drag(p, dx, dy):
    touch('touchStart', p)
    for i in range(1, 5):
        touch('touchMove', (p[0] + dx * i / 4, p[1] + dy * i / 4))
    touch('touchEnd'); time.sleep(0.3)


def shown(q):
    return js("const e=document.querySelector(arguments[0]);return !!e&&e.getBoundingClientRect().width>0", q)


def click(q):
    js("document.querySelector(arguments[0]).click()", q)


def pick(name):
    js("[...document.querySelectorAll('#list li')].find(x=>x.querySelector('.nm').textContent===arguments[0]).click()", name)
    assert until(lambda: shown('.move-knob')), name


MENU = "return document.getElementById('ctx').classList.contains('hidden') ? null : document.getElementById('ctx').textContent"
VIEW = "return document.getElementById('view').dataset.v"
try:
    d.get(BASE + '/interior.css')
    k, v = cookie.split('=', 1)
    d.add_cookie({'name': k, 'value': v, 'path': '/'})
    js("localStorage.setItem('interior_gesture_seen', JSON.stringify('1'))")
    d.get(BASE + '/interior/')
    assert until(lambda: js("return document.querySelectorAll('#list li').length") == 2, 30), '도면을 못 불러옴'
    time.sleep(1)
    if shown('#gesture'):
        click('#gOk')

    # ---- ↻·✥를 오래 눌러도 메뉴가 안 뜨고 보기도 그대로
    pick('책상')
    for q in ('.knob:not(.move-knob)', '.move-knob'):
        hold(center(q))
        assert js(MENU) is None and js(VIEW) == '3d', (q, js(MENU), js(VIEW), center(q))
        assert shown('#selPanel'), q
    # ---- 그다음 ✥ 끌기: 서버에 저장되고 되돌리기도 됨
    drag(center('.move-knob'), -30, 16)
    assert until(lambda: abs(saved()[1]['x'] - 250) + abs(saved()[1]['z'] - 200) > 20, 6), ('저장 안 됨', saved()[1])
    click('#undoBtn')
    assert until(lambda: (saved()[1]['x'], saved()[1]['z']) == (250, 200), 6), ('되돌리기 안 됨', saved()[1])

    # ---- 가구를 길게 누르면 메뉴: 손을 떼도 그대로 떠 있고, 그 뒤 ✥ 끌기도 저장됨
    pick('침대')
    tag = center('.tag')
    js("ledgerBack()"); time.sleep(0.3)   # 고른 것 풀기
    hold((tag[0], tag[1] + 14))
    assert js(MENU) and '침대' in js(MENU) and js(VIEW) == '3d', (js(MENU), js(VIEW))
    assert js("return ledgerBack()") is True and js(MENU) is None   # 뒤로 버튼으로 메뉴만 닫음 (화면을 누르면 메뉴가 덮은 자리일 수 있음)
    pick('책상')
    drag(center('.move-knob'), -30, 16)
    assert until(lambda: abs(saved()[1]['x'] - 250) + abs(saved()[1]['z'] - 200) > 20, 6), ('메뉴 뒤 저장 안 됨', saved()[1])
    click('#undoBtn')
    assert until(lambda: (saved()[1]['x'], saved()[1]['z']) == (250, 200), 6)
    assert set(saved()) == {1, 2} and len(saved('data')['room']['rooms']) == 2   # 메뉴가 떴을 뿐 아무것도 안 눌림

    # ---- 방 고치기에서 방을 길게 눌러 뜬 메뉴도 손을 떼며 눌리지 않고, 그다음 방 끌기가 됨 (■ 손잡이는 메뉴 없음)
    # 위에서 보기로: 3D에서는 방이 작아 '+ 문·창' 표시가 방 가운데를 덮음
    click('[data-view=top]'); click('#roomBtn')
    # 방 가운데의 이름표 자리 (이름표는 누르기를 막지 않음)
    lab = steady(lambda: js("return [...document.querySelectorAll('.rname')].filter(e=>/^침실/.test(e.textContent)).map(e=>{const r=e.getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]})[0]"))
    assert lab, '침실 이름표가 없음'
    hold(lab)
    assert js(MENU) and '침실' in js(MENU) and js(VIEW) == 'top', (lab, js(MENU), js(VIEW))
    assert js("return document.getElementById('roomBtn').classList.contains('on')")
    assert js("return ledgerBack()") is True and js(MENU) is None   # 뒤로 버튼으로 메뉴만 닫음 (화면을 누르면 메뉴가 덮은 자리일 수 있음)
    drag(lab, 60, 30)
    room = lambda: next(q for q in saved('data')['room']['rooms'] if q['id'] == 14)
    assert until(lambda: (room()['x'], room()['z']) != (500, 0), 6), ('방 끌기 저장 안 됨', room())
    click('#undoBtn')
    assert until(lambda: (room()['x'], room()['z']) == (500, 0), 6), room()
    assert js("return ledgerBack()") is True and not js("return document.getElementById('roomBtn').classList.contains('on')")

    click('[data-view="3d"]')

    # ---- 앱 뒤로 버튼: 가구 놓기·벽 그리기를 그만둠
    click('#aAdd')
    assert js("return document.getElementById('aAdd').classList.contains('placing')")
    assert js("return ledgerBack()") is True and not js("return document.getElementById('aAdd').classList.contains('placing')")
    click('#drawBtn')
    assert js("return document.getElementById('drawBtn').classList.contains('on')")
    assert js("return ledgerBack()") is True and not js("return document.getElementById('drawBtn').classList.contains('on')")

    # ---- 복제: 침실 침대는 침실 안 바로 오른쪽에, 한 번 더 하면 겹치지 않는 침실 안 다른 자리에
    pick('침대')
    click('#dupBtn')
    assert until(lambda: len(saved()) == 3, 6), saved()
    c1 = next(i for n, i in saved().items() if n not in (1, 2))
    assert (c1['x'], c1['z']) == (750, 110), c1
    assert js("return document.getElementById('selState').textContent") == '잘 들어감'
    click('#delBtn')
    assert until(lambda: len(saved()) == 2, 6)

    # ---- 처음 예시로: 취소하면 그대로, 확인하면 바뀌고 되돌리기도 됨
    click('#resetBtn'); a = d.switch_to.alert
    assert '손가락 시험' in a.text, a.text
    a.dismiss(); time.sleep(0.8)
    assert set(saved()) == {1, 2}
    click('#resetBtn'); d.switch_to.alert.accept()
    assert until(lambda: len(saved()) == 9, 8), len(saved())
    click('#undoBtn')
    assert until(lambda: set(saved()) == {1, 2} and saved()[1]['name'] == '책상', 8), saved()
    errs = [x for x in d.get_log('browser') if x['level'] == 'SEVERE' and 'favicon.ico' not in x['message']]   # 쿠키를 넣으려고 연 /interior.css에는 아이콘이 없음
    assert not errs, errs
finally:
    d.quit()
print('e2e_interior_touch OK')
