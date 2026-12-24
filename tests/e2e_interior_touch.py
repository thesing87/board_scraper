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
# 가구 목록은 방별로 접혀 있고, 고른 가구의 방이 펼쳐짐 · 도면 복사는 적혀 있는 이름 그대로 한 번 더 누르면 됨
# 화면 아래 막대: 가구를 고르면 칸은 그대로 두고 단추 넷 · 카드를 누르면 바로 놓기 · 하는 일의 안내와 '끝내기'가 남아 있음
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
    js("[...document.querySelectorAll('#list .nm')].find(x=>x.textContent===arguments[0]).closest('li').click()", name)
    # ↻는 크기가 다른 가구를 고르면 새로 만들어져 다음 화면에 나옴 (✥는 앞서 고른 것의 자리가 남아 있을 수 있음)
    assert until(lambda: shown('.move-knob') and js("return [...document.querySelectorAll('.knob')].some(e=>e.textContent==='↻'&&e.getBoundingClientRect().width>0)")), name


def tap(p):
    """짧게 누르기. PC가 바쁘면 손을 떼는 것이 늦어 '길게 누르기' 메뉴가 뜨므로, 그때는 메뉴만 닫고 다시"""
    for _ in range(4):
        touch('touchStart', p); touch('touchEnd'); time.sleep(0.3)
        if js(MENU) is None:
            return
        js("ledgerBack()")


def bar():
    """막대가 하는 일 (sel · place · mode), 안 보이면 None"""
    return js("const e=document.getElementById('mbar');return e.getBoundingClientRect().width>0?e.dataset.k:null")


def text(q):
    return js("return document.querySelector(arguments[0]).textContent.trim()", q)


def low():
    """설정 칸이 접혀 있음 (탭 줄만)"""
    return js("return document.getElementById('side').classList.contains('collapsed')")


def on(q):
    return js("return document.querySelector(arguments[0]).classList.contains('on')", q)


def put(q, v):
    js("const e=document.querySelector(arguments[0]);e.value=arguments[1];e.dispatchEvent(new Event('change',{bubbles:true}))", q, v)


def apart(*qs):
    """막대가 이 단추들과 안 겹침"""
    return steady(lambda: js("const m=document.getElementById('mbar').getBoundingClientRect();return arguments[0].every(q=>{const r=document.querySelector(q).getBoundingClientRect();return !r.width||r.bottom<=m.top||r.top>=m.bottom||r.right<=m.left||r.left>=m.right})", qs))


def rooms():
    """가구 목록의 방들: {방 이름: (가구 수, 보이는 가구 이름들)}. 방 이름 없이 그냥 목록이면 이름이 ''"""
    return {n: (c, i) for n, c, i in js("""const out=[];for(const li of document.querySelectorAll('#list > li')){
        if(li.classList.contains('rg')){out.push([li.querySelector('b').textContent,+li.querySelector('em').textContent,[]]);continue}
        if(!out.length)out.push(['',document.querySelectorAll('#list .nm').length,[]]);
        if(!li.classList.contains('hidden'))out.at(-1)[2].push(li.querySelector('.nm').textContent)} return out""")}


MENU = "return document.getElementById('ctx').classList.contains('hidden') ? null : document.getElementById('ctx').textContent"
VIEW = "return document.getElementById('view').dataset.v"
try:
    d.get(BASE + '/interior.css')
    k, v = cookie.split('=', 1)
    d.add_cookie({'name': k, 'value': v, 'path': '/'})
    js("localStorage.setItem('interior_gesture_seen', JSON.stringify('1'))")
    d.get(BASE + '/interior/')
    assert until(lambda: js("return document.querySelectorAll('#list .nm').length") == 2, 30), '도면을 못 불러옴'
    time.sleep(1)
    if shown('#gesture'):
        click('#gOk')

    # ---- 가구 목록: 처음에는 방 이름만. 방을 누르면 펼치고, 고른 가구의 방은 저절로 펼쳐지며 다른 방 가구를 고르면 다시 접힘
    assert rooms() == {'거실': (1, []), '침실': (1, [])}, rooms()
    tap(center('#sheetTabs [data-t=items]')); assert until(lambda: not low(), 4)
    js("document.querySelector('#list').scrollIntoView({block:'center'})"); assert center('#list .rg button') and js("return document.querySelector('#list .rg button').offsetHeight") >= 40
    tap(center('#list .rg button')); assert rooms() == {'거실': (1, ['책상']), '침실': (1, [])}, rooms()
    tap(center('#list .rg button')); assert rooms()['거실'] == (1, []), rooms()
    pick('책상'); assert rooms() == {'거실': (1, ['책상']), '침실': (1, [])}, rooms()
    pick('침대'); assert rooms() == {'거실': (1, []), '침실': (1, ['침대'])}, rooms()
    put('#sX', 150); assert until(lambda: saved()[2]['x'] != 600, 6) and rooms() == {'': (2, ['책상', '침대'])}, rooms()   # 가구가 한 방에만 있으면 묶지 않음
    click('#undoBtn'); assert until(lambda: saved()[2]['x'] == 600, 6)
    js("ledgerBack()")
    while not low():
        js("document.getElementById('sheetGrip').dispatchEvent(new KeyboardEvent('keydown',{key:'Enter'}))")   # 반 → 크게 → 접기

    # ---- ↻·✥를 오래 눌러도 메뉴가 안 뜨고 보기도 그대로
    pick('책상')
    for q in ('.knob:not(.move-knob)', '.move-knob'):
        hold(center(q))
        assert js(MENU) is None and js(VIEW) == '3d', (q, js(MENU), js(VIEW), center(q))
        assert shown('#mbar') and bar() == 'sel', (q, bar())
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

    # ---- 가구를 고르면 칸은 접힌 채 막대만: 이름·크기·상태와 돌리기·복제·삭제·자세히
    js("ledgerBack()"); assert bar() is None and low()
    pick('침대')
    assert bar() == 'sel' and low(), (bar(), low())
    assert text('.mb-tx').split() == ['침대', '1500×2000×950', '잘', '들어감'], text('.mb-tx')
    assert apart('#camBtns', '.chat')
    tap(center('#mbRot'))
    assert until(lambda: saved()[2]['rot'] % 360 != 0, 6), saved()[2]
    click('#undoBtn'); assert until(lambda: saved()[2]['rot'] == 0, 6)
    pick('침대'); tap(center('#mbDup'))
    assert until(lambda: len(saved()) == 3, 6) and bar() == 'sel' and low(), (saved(), bar(), low())
    tap(center('#mbDel'))
    assert until(lambda: set(saved()) == {1, 2}, 6) and bar() is None, (saved(), bar())
    # 이름이 길어 두 줄, 벽 밖이면 빨간 상태 글 (알약 배경은 없음). 막대가 바뀐 높이만큼 채팅·화면 단추가 비켜남
    pick('침대'); put('#sName', '안방 창가에 두는 아주아주 긴 이름의 킹사이즈 침대와 협탁 세트 하나 더')
    assert until(lambda: saved()[2]['name'] != '침대', 6)   # 잇달아 바꾸면 되돌리기 한 번에 묶이므로 하나씩
    put('#sX', 850); assert until(lambda: saved()[2]['x'] != 600, 6)
    assert text('#mbT').startswith('안방 창가') and text('#mbSt') == '벽 밖으로 나감', text('.mb-tx')
    assert js("const s=getComputedStyle(document.getElementById('mbSt'));return s.backgroundColor==='rgba(0, 0, 0, 0)'&&s.paddingLeft==='0px'")
    assert apart('#camBtns', '.chat')
    click('#undoBtn'); click('#undoBtn')
    assert until(lambda: (saved()[2]['name'], saved()[2]['x']) == ('침대', 600), 6) and set(saved()) == {1, 2}, saved()
    pick('침대'); tap(center('#mbMore'))
    assert until(lambda: not low() and shown('#selPanel'), 4) and bar() is None
    js("document.getElementById('sheetGrip').dispatchEvent(new KeyboardEvent('keydown',{key:'Enter'}))")   # 반 → 크게
    js("document.getElementById('sheetGrip').dispatchEvent(new KeyboardEvent('keydown',{key:'Enter'}))")   # 크게 → 접기
    assert low() and bar() == 'sel'
    tap(center('#mbX')); assert until(lambda: bar() is None and not shown('.move-knob'), 4)

    # ---- 가구 카드: 누르면 칸이 내려가고 바로 놓기 → 바닥을 찍으면 저장됨
    click('[data-view=top]'); pick('책상'); spot = center('.tag'); spot = [spot[0], spot[1] + 40]; click('#mbX')
    tap(center('#sheetTabs [data-t=items]')); assert until(lambda: not low(), 4)
    assert text('.fcard[data-k=chair] small') == '450×500' and shown('.fcard[data-k=chair] small') and not shown('#aForm')
    js("document.querySelector('.fcard[data-k=chair]').scrollIntoView({block:'center'})")
    tap(center('.fcard[data-k=chair]'))
    assert until(lambda: low() and bar() == 'place', 4), (low(), bar())
    assert text('#mbS') == '의자 450×500×850' and text('#mbEnd') == '그만' and apart('#camBtns', '.chat')
    center('#mbar'); tap(spot)
    assert until(lambda: len(saved()) == 3, 6), saved()
    c2 = next(i for n, i in saved().items() if n not in (1, 2))
    assert c2['type'] == 'chair' and abs(c2['x'] - 250) < 120 and abs(c2['z'] - 200) < 160, c2
    assert bar() == 'sel' and low() and text('#mbT') == '의자'
    tap(center('#mbDel')); assert until(lambda: len(saved()) == 2, 6)
    # '크기'를 누르면 놓기 전에 크기를 바꿀 수 있고, 뒤로 버튼은 크기 칸 → 놓기 차례로 닫음
    click('.fcard[data-k=chair]'); tap(center('#mbSub'))
    assert until(lambda: not low() and shown('#aForm') and not shown('.fcard[data-k=chair]'), 4) and bar() == 'place'
    put('#aW', 60)   # 칸의 값은 cm로 읽고 씀 (화면에는 mm)
    assert text('#mbS') == '의자 600×500×850', text('#mbS')
    assert js("return ledgerBack()") is True and low() and bar() == 'place'
    # 칸을 손잡이로 내려도 크기는 닫힌 것: 다시 한 번만 누르면 열림
    tap(center('#mbSub')); assert until(lambda: not low(), 4)
    for _ in range(2):
        js("document.getElementById('sheetGrip').dispatchEvent(new KeyboardEvent('keydown',{key:'Enter'}))")
    assert low() and shown('#mbSub') and not js("return document.getElementById('foldItem').classList.contains('sizing')")
    tap(center('#mbSub')); assert until(lambda: not low(), 4)
    tap(center('#aAdd')); assert until(low, 4) and bar() == 'place'
    center('#mbar'); tap(spot)
    assert until(lambda: any(i['type'] == 'chair' and i['w'] == 60 for i in saved().values()), 6), saved()
    tap(center('#mbDel')); assert until(lambda: len(saved()) == 2, 6)
    click('.fcard[data-k=chair]'); tap(center('#mbEnd')); assert until(lambda: bar() is None, 4) and len(saved()) == 2
    click('.fcard[data-k=chair]'); assert js("return ledgerBack()") is True and bar() is None

    # ---- 방 고치기·벽 그리기·줄자: 칸이 내려가고, 안내와 끝내는 단추가 끝낼 때까지 남아 있음
    for b, name, end in (('#roomBtn', '방 고치기', '끝내기'), ('#drawBtn', '벽 그리기', '그만'), ('#tapeBtn', '줄자', '끝내기')):
        click('#sheetTabs [data-t=items]'); assert not low()
        click(b); assert low() and bar() == 'mode' and (text('#mbT'), text('#mbEnd')) == (name, end), (b, text('#mbar'))
        time.sleep(2); assert bar() == 'mode' and on(b) and apart('#camBtns', '.chat'), b
        tap(center('#mbEnd')); assert until(lambda: bar() is None and not on(b), 4), b
    click('[data-view=top]'); spot = center('#view')
    click('#tapeBtn'); assert text('#mbS') == '시작점을 찍어 주세요' and not shown('#mbSub')
    tap(spot); assert until(lambda: text('#mbS') == '끝점을 찍어 주세요', 4), (text('#mbS'), js(MENU))
    tap([spot[0] - 60, spot[1]]); assert until(lambda: text('#mbS') == '시작점을 찍어 주세요' and text('#mbSub') == '지우기' and shown('#mbSub'), 4), (text('#mbar'), js(MENU))
    tap(center('#mbSub')); assert until(lambda: not shown('#mbSub'), 4) and bar() == 'mode'
    assert js("return ledgerBack()") is True and bar() is None

    # ---- 걸어 보기: 벽 그리기는 끝나고, 놓는 중 막대는 위에 떠서 채팅 단추가 조이스틱 위로 내려오지 않음
    click('[data-view="3d"]'); click('#drawBtn'); click('[data-view=walk]')
    assert js(VIEW) == 'walk' and not on('#drawBtn') and bar() is None
    y = center('.chat')[1]
    click('.fcard[data-k=chair]')
    assert bar() == 'place' and center('.chat')[1] == y and center('#mbar')[1] < 250, (y, center('.chat'), center('#mbar'))
    assert js("return ledgerBack()") is True and js(VIEW) == 'walk' and bar() is None
    click('[data-view="3d"]')

    # ---- 넓은 화면(PC·눕힌 휴대폰)에는 막대가 없음
    pick('침대'); assert bar() == 'sel'
    size = lambda w: d.execute_cdp_cmd('Emulation.setDeviceMetricsOverride', {'width': w, 'height': 780, 'deviceScaleFactor': 1, 'mobile': True})
    size(761); assert until(lambda: bar() is None, 5) and shown('.move-knob')
    size(390); assert until(lambda: bar() == 'sel', 5)
    js("ledgerBack()")

    # ---- 처음 예시로: 취소하면 그대로, 확인하면 바뀌고 되돌리기도 됨
    click('#resetBtn'); a = d.switch_to.alert
    assert '손가락 시험' in a.text, a.text
    a.dismiss(); time.sleep(0.8)
    assert set(saved()) == {1, 2}
    click('#resetBtn'); d.switch_to.alert.accept()
    assert until(lambda: len(saved()) == 9, 8), len(saved())
    click('#undoBtn')
    assert until(lambda: set(saved()) == {1, 2} and saved()[1]['name'] == '책상', 8), saved()

    # ---- 도면 복사: 이름이 이미 적혀 있고 자판은 안 뜸. 한 번 더 누르면 베낀 도면이 열리고 원래 것은 그대로
    before = saved('data'); src, chat = pid, js("return document.getElementById('chatBox').classList.contains('fold')")
    js("ledgerBack()"); tap(center('#sheetTabs [data-t=plan]')); assert until(lambda: not low(), 4)
    js("document.getElementById('planCopy').scrollIntoView({block:'center'})"); tap(center('#planCopy'))
    assert shown('#planForm') and js("return document.getElementById('planName').value") == '손가락 시험 2안' and text('#planOk') == '복사하기'
    assert js("return document.activeElement.id") != 'planName'
    js("document.getElementById('planOk').scrollIntoView({block:'center'})"); tap(center('#planOk'))
    assert until(lambda: js("return document.getElementById('planSel').value") != str(src), 8) and not shown('#planForm')
    pid = int(js("return document.getElementById('planSel').value"))
    assert saved('data') == before and text('#planSel option:checked') == '손가락 시험 2안', saved('data')
    pick('책상'); put('#sX', 20); assert until(lambda: saved()[1]['x'] != 250, 6)
    pid = src; assert saved('data') == before
    assert chat and js("return document.getElementById('chatBox').classList.contains('fold')")   # 휴대폰 채팅은 늘 접힌 채
    errs = [x for x in d.get_log('browser') if x['level'] == 'SEVERE' and 'favicon.ico' not in x['message']]   # 쿠키를 넣으려고 연 /interior.css에는 아이콘이 없음
    assert not errs, errs
finally:
    d.quit()
print('e2e_interior_touch OK')
