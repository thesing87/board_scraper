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

# 휴대폰에서 문·창·벽·기둥·나무를 고르면 가구처럼 칸은 접힌 채 아래 막대에 알맞은 단추만 나옴
# 바깥 벽은 누른 자리에 문·창 달기 · 앱 뒤로 버튼은 무엇을 골랐든 풀어 줌 · PC는 그대로
# 위에서 보기에서 얇은 안쪽 벽은 조금 빗나가도 골라지고, 막대에 깔린 자리는 화면을 올려 보여 줌
# 막대 단추가 뜰 자리에 있는 것을 눌러도, 그 손가락으로 막 뜬 단추까지 눌리지는 않음
# SHOTS=<폴더>를 주면 모습도 찍어 둠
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
# 거실(500×400) 오른쪽에 침실(400×400). 거실 뒷벽에 문과 창문, 거실에 칸막이 벽, 침실에 사각·둥근 기둥, 바깥에 나무 하나
PLAN = {'room': {'w': 900, 'd': 400, 'h': 240, 'floor': 'oak', 'wall': '#f3ede4', 'shape': 'rect', 'cut': {'pos': 'fr', 'w': 150, 'd': 120, 'off': None},
                 'rooms': [{'id': 13, 'name': '거실', 'kind': 'living', 'x': 0, 'z': 0, 'w': 500, 'd': 400}, {'id': 14, 'name': '침실', 'kind': 'room', 'x': 500, 'z': 0, 'w': 400, 'd': 400}], 'open': []},
        'nextId': 40, 'outside': [{'id': 30, 'kind': 'pine', 'x': -200, 'z': 200, 's': 1.2, 'rot': 0, 'c': 0}],
        'openings': [{'id': 20, 'type': 'door', 'wall': 'r13t', 'off': 40, 'w': 90, 'h': 210, 'sill': 0, 'hinge': 'left', 'swing': 'in'},
                     {'id': 21, 'type': 'window', 'wall': 'r13t', 'off': 340, 'w': 120, 'h': 120, 'sill': 90}],
        'parts': [{'id': 25, 'axis': 'v', 'at': 250, 'a0': 250, 'len': 150, 't': 10, 'dw': 0, 'doff': None, 'dh': 210}],
        'items': [{'id': 1, 'type': 'desk', 'name': '책상', 'w': 120, 'd': 60, 'h': 74, 'color': '#c89b6d', 'x': 100, 'z': 330, 'y': 0, 'rot': 0},
                  {'id': 2, 'type': 'pillar', 'name': '기둥 1', 'w': 40, 'd': 30, 'x': 700, 'z': 150, 'y': 0, 'rot': 0},
                  {'id': 3, 'type': 'pillar', 'name': '기둥 2', 'w': 30, 'd': 30, 'x': 800, 'z': 300, 'y': 0, 'rot': 0, 'mode': 'round'}]}
pid = call(API, {'action': 'add', 'name': '단추 시험', 'data': PLAN}, cookie)[1]['plan']['id']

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


def slide(dy):
    """화면을 끌어내리고 멈췄다 뗌. 휙 떼면 크롬이 바로 다음 누르기의 click을 버려, 엉뚱한 단추가 눌리는 것을 못 잡음"""
    touch('touchStart', (20, 200))
    for i in range(1, 9):
        touch('touchMove', (20, 200 + dy * i / 8)); time.sleep(0.03)
    time.sleep(0.3); touch('touchEnd'); time.sleep(0.6)


def shown(q):
    return js("const e=document.querySelector(arguments[0]);return !!e&&e.getBoundingClientRect().width>0", q)


def click(q):
    js("document.querySelector(arguments[0]).click()", q)


def tap(p):
    """짧게 누르기. PC가 바쁘면 손을 떼는 것이 늦어 '길게 누르기' 메뉴가 뜨므로, 그때는 메뉴만 닫고 다시"""
    for _ in range(4):
        touch('touchStart', p); touch('touchEnd'); time.sleep(0.3)
        if js(MENU) is None:
            return
        js("ledgerBack()")
        if js("return document.elementFromPoint(arguments[0], arguments[1]).tagName", *p) != 'CANVAS':   # 길게 눌러 골라져 막대가 그 자리에 떴음: 다시 누르면 막대 단추가 눌리므로 고른 것부터 풂
            js("ledgerBack()"); time.sleep(0.3)


def bar():
    """막대가 하는 일 (sel · place · mode), 안 보이면 None"""
    return js("const e=document.getElementById('mbar');return e.getBoundingClientRect().width>0?e.dataset.k:null")


def text(q):
    return js("return document.querySelector(arguments[0]).textContent.trim()", q)


def low():
    """설정 칸이 접혀 있음 (탭 줄만)"""
    return js("return document.getElementById('side').classList.contains('collapsed')")


def put(q, v):
    js("const e=document.querySelector(arguments[0]);e.value=arguments[1];e.dispatchEvent(new Event('change',{bubbles:true}))", q, v)


def apart(*qs):
    """막대가 이 단추들과 안 겹침"""
    return steady(lambda: js("const m=document.getElementById('mbar').getBoundingClientRect();return arguments[0].every(q=>{const r=document.querySelector(q).getBoundingClientRect();return !r.width||r.bottom<=m.top||r.top>=m.bottom||r.right<=m.left||r.left>=m.right})", qs))


TOAST = "return document.querySelector('.toast,#toast')?.textContent||''"
MENU = "return document.getElementById('ctx').classList.contains('hidden') ? null : document.getElementById('ctx').textContent"


def row():
    """막대의 단추 글들"""
    return js("return [...document.querySelectorAll('#mbar .mb-btns button')].filter(e=>e.getBoundingClientRect().width>0).map(e=>e.textContent.trim())")


def choose(q, name, sub, btns):
    """목록에서 고르기: 칸은 접힌 채, 막대에 이름·치수와 알맞은 단추만"""
    js("[...document.querySelectorAll(arguments[0])].find(e=>e.querySelector('.nm').textContent===arguments[1]).click()", q, name)
    look(name, sub, btns)


def look(name, sub, btns):
    assert until(lambda: bar() == 'sel' and text('#mbT') == name, 5) and low(), (name, bar(), text('#mbT'), low())
    assert (text('#mbS'), row()) == (sub, btns + ['자세히']), (name, text('#mbS'), row())
    assert apart('#camBtns', '.chat') and not shown('.ptb-dock'), name
    assert js("return [...document.querySelectorAll('#mbar .mb-btns button')].every(e=>e.offsetHeight>=44&&e.scrollWidth<=e.clientWidth&&e.querySelector('svg').children.length)"), name


def more(panel):
    """자세히: 그것의 칸이 열리고 막대는 사라짐. 칸을 내리면 막대가 다시"""
    tap(center('#mbMore')); assert until(lambda: not low() and shown(panel), 5) and bar() is None, panel
    for _ in range(2):
        js("document.getElementById('sheetGrip').dispatchEvent(new KeyboardEvent('keydown',{key:'Enter'}))")   # 반 → 크게 → 접기
    assert low() and bar() == 'sel', panel


def one(what, i):
    return next((x for x in saved('data')[what] if x['id'] == i), None)


def back():
    """앱의 뒤로 버튼: 고른 것이 풀림"""
    assert js("return ledgerBack()") is True and until(lambda: bar() is None, 5), text('#mbT')
    assert js("return ledgerBack()") is not True


def undo(f):
    click('#undoBtn'); assert until(f, 6), saved('data')


SHOTS = os.environ.get('SHOTS')


def shot(n):
    if SHOTS:
        time.sleep(0.6); d.save_screenshot(os.path.join(SHOTS, n + '.png'))


try:
    d.get(BASE + '/interior.css')
    k, v = cookie.split('=', 1)
    d.add_cookie({'name': k, 'value': v, 'path': '/'})
    js("localStorage.setItem('interior_gesture_seen', JSON.stringify('1'))")
    d.get(BASE + '/interior/')
    assert until(lambda: js("return document.querySelectorAll('#olist li').length") == 2, 30), '도면을 못 불러옴'
    time.sleep(1)
    if shown('#gesture'):
        click('#gOk')
    for _ in range(3):
        if not low():
            js("document.getElementById('sheetGrip').dispatchEvent(new KeyboardEvent('keydown',{key:'Enter'}))")
    assert low() and bar() is None

    # ---- 문: 여는 쪽·경첩·삭제. 양문이면 경첩이 없음
    choose('#olist li', '문', '900×2100', ['여는 쪽', '경첩', '삭제']); shot('b_door')
    tap(center('#mbFlip')); assert until(lambda: one('openings', 20)['swing'] == 'out', 6), one('openings', 20)
    tap(center('#mbHinge')); assert until(lambda: one('openings', 20)['hinge'] == 'right', 6), one('openings', 20)
    look('문', '900×2100', ['여는 쪽', '경첩', '삭제']); more('#openPanel')
    js("const e=document.getElementById('oDd');e.checked=true;e.dispatchEvent(new Event('change',{bubbles:true}))")
    look('문', '1200×2100', ['여는 쪽', '삭제']); assert until(lambda: one('openings', 20).get('dd') is True, 6)
    tap(center('#mbDel')); assert until(lambda: one('openings', 20) is None, 6) and bar() is None and '되돌려요' in js(TOAST)
    undo(lambda: one('openings', 20) is not None)
    choose('#olist li', '창문', '1200×1200', ['삭제']); shot('b_win'); time.sleep(0.5); p = center('.move-knob'); back()

    # ---- 바깥 벽을 손가락으로 누르면: 다섯 가지를 그 자리에 달기. 달면 단 것의 단추로 바뀜
    spots = [(p[0] - x, p[1] - y) for x in (38, 45, 30) for y in (50, 42, 58)]   # ✥는 바닥 쪽, 벽은 그 위
    for q in spots:
        tap(q)
        if text('#mbT') == '거실 뒷벽' and bar() == 'sel':
            break
        js("ledgerBack()")
    assert text('#mbT') == '거실 뒷벽', (p, q, text('#mbT'))
    look('거실 뒷벽', '누른 자리에 달기', ['문', '현관문', '창문', '샷시창', '베란다']); shot('b_wall')
    more('#wThick')   # 벽 두께는 자세히에
    tap(center('#mbWindow'))
    assert until(lambda: len(saved('data')['openings']) == 3, 6); look('창문', '1200×1200', ['삭제'])
    n = saved('data')['openings'][-1]; assert (n['type'], n['wall']) == ('window', 'r13t'), n
    tap(center('#mbDel')); assert until(lambda: len(saved('data')['openings']) == 2, 6) and bar() is None
    tap(q); look('거실 뒷벽', '누른 자리에 달기', ['문', '현관문', '창문', '샷시창', '베란다']); back()

    # ---- 칸막이 벽: 문 달기 → 문의 단추 → 문짝 떼면 '문짝 달기' → 문 빼기
    choose('#plist li', '칸막이 벽 1', '길이 1500', ['문 달기', '가로·세로', '삭제']); shot('b_part')
    tap(center('#mbAddDoor')); look('칸막이 벽 1', '문 900', ['여는 쪽', '경첩', '문 빼기']); assert until(lambda: one('parts', 25)['dw'] == 90, 6); shot('b_pdoor')
    was = one('parts', 25); tap(center('#mbFlip')); assert until(lambda: one('parts', 25).get('dside') != was.get('dside'), 6), (was, one('parts', 25))
    tap(center('#mbHinge')); assert until(lambda: bool(one('parts', 25).get('dlo')) != bool(was.get('dlo')), 6), (was, one('parts', 25))
    more('#partPanel'); put('#qDk', 'hole'); look('칸막이 벽 1', '문 900', ['문짝 달기', '문 빼기'])
    tap(center('#mbDoor')); look('칸막이 벽 1', '문 900', ['여는 쪽', '경첩', '문 빼기'])
    tap(center('#mbNoDoor')); look('칸막이 벽 1', '길이 1500', ['문 달기', '가로·세로', '삭제'])
    tap(center('#mbAxis')); assert until(lambda: one('parts', 25)['axis'] == 'h', 6); look('칸막이 벽 1', '길이 9000', ['문 달기', '가로·세로', '삭제'])
    undo(lambda: one('parts', 25)['axis'] == 'v')
    choose('#plist li', '칸막이 벽 1', '길이 1500', ['문 달기', '가로·세로', '삭제'])
    tap(center('#mbDel')); assert until(lambda: one('parts', 25) is None, 6) and bar() is None
    undo(lambda: one('parts', 25) is not None)

    # ---- 방 사이 벽: 벽 없애기(트임), 되돌리면 다시 벽
    choose('#plist li', '거실·침실 사이 벽', '길이 4000', ['문 달기', '벽 없애기']); shot('b_joint')
    tap(center('#mbOpen')); assert until(lambda: saved('data')['room']['open'] == ['13-14'], 6) and bar() is None, saved('data')['room']
    undo(lambda: saved('data')['room']['open'] == [])

    # ---- 바깥 나무
    for q in ((16, 318), (16, 300), (24, 330), (10, 330)):   # 집 왼쪽에 보이는 나무를 손가락으로 누름
        tap(q)
        if text('#mbT') == '뾰족한 나무' and bar() == 'sel':
            break
        js("ledgerBack()")
    look('뾰족한 나무', '크기 120%', ['돌리기', '삭제']); shot('b_tree')
    tap(center('#mbRot')); assert until(lambda: one('outside', 30)['rot'] == 45, 6), one('outside', 30)
    back(); tap(q); more('#outPanel'); tap(center('#mbDel')); assert until(lambda: one('outside', 30) is None, 6) and bar() is None
    undo(lambda: one('outside', 30) is not None)
    click('#addPine'); look('뾰족한 나무', '크기 110%', ['돌리기', '삭제'])   # 새로 심으면 그것이 골라짐
    tap(center('#mbDel')); assert until(lambda: len(saved('data')['outside']) == 1, 6) and bar() is None

    # ---- 기둥: 가구와 같은 단추. 둥근 기둥은 돌리기가 없음
    choose('#plList li', '기둥 1', '400×300×2400', ['돌리기', '복제', '삭제']); shot('b_pillar')
    tap(center('#mbRot')); assert until(lambda: saved()[2]['rot'] % 360 != 0, 6), saved()[2]
    more('#pillarPanel'); back()
    choose('#plList li', '기둥 2', '300×300×2400', ['복제', '삭제']); shot('b_round')
    tap(center('#mbDup')); assert until(lambda: len(saved()) == 4, 6); look(text('#mbT'), '300×300×2400', ['복제', '삭제'])
    tap(center('#mbDel')); assert until(lambda: len(saved()) == 3, 6) and bar() is None

    # ---- 위에서 보기에서도 벽 옆에 뜨던 단추 줄 대신 막대. 걸어 보기에는 안 뜸
    click('[data-view=top]'); choose('#plist li', '칸막이 벽 1', '길이 1500', ['문 달기', '가로·세로', '삭제'])
    assert not js("return [...document.querySelectorAll('.ptb')].some(e=>e.getBoundingClientRect().width>0)"); shot('b_top')
    # 벽은 화면에서 몇 px뿐이라, 손가락은 7px 옆을 눌러도 그 벽 (마우스는 아님)
    ends = js("return [...document.querySelectorAll('.knob.sq')].map(e=>e.getBoundingClientRect()).filter(r=>r.width).map(r=>[r.x+r.width/2,r.y+r.height/2])")
    assert len(ends) == 2 and abs(ends[0][0] - ends[1][0]) < 1, ends
    wx, wy = ends[0][0], sum(e[1] for e in ends) / 2; back()
    for side in (-7, 7):
        tap((wx + side, wy)); look('칸막이 벽 1', '길이 1500', ['문 달기', '가로·세로', '삭제']); back()
    tap((wx + 22, wy)); assert bar() is None, text('#mbT')
    mouse = lambda x, y: [d.execute_cdp_cmd('Input.dispatchMouseEvent', {'type': t, 'x': x, 'y': y, 'button': 'left', 'clickCount': 1}) for t in ('mousePressed', 'mouseReleased')]
    mouse(wx + 7, wy); time.sleep(0.3); assert bar() is None, text('#mbT')
    # 고른 벽 옆을 또 눌러도 그대로이고, 벽을 바로 누르면 그 자리에 문. 손잡이가 없는 방 사이 벽에서
    def name():   # 침실 이름표 가운데 (고르기를 풀면 새로 만들어지니 그려질 때까지)
        at = lambda: js("const e=[...document.querySelectorAll('#view *')].find(e=>/^침실/.test(e.textContent)&&e.textContent.length<16&&e.getBoundingClientRect().width);if(!e)return null;const r=e.getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]")
        assert until(at, 5), '침실 이름표'
        return steady(at)
    cx, cy = name(); half = js("return document.querySelector('canvas').clientWidth") / (9 + 1.3) / 1.08 * 2   # 방 세로 400의 반 (화면 px)
    joint = lambda: next(p for p in saved('data')['parts'] if p.get('rj') == '13-14')
    side = (cx - half - 7, cy - half / 2)
    for _ in range(2):
        tap(side); look('거실·침실 사이 벽', '길이 4000', ['문 달기', '벽 없애기'])
    time.sleep(1); assert joint()['dw'] == 0, joint()
    tap((cx - half, cy - half / 2)); look('거실·침실 사이 벽', '문 900', ['여는 쪽', '경첩', '문 빼기'])
    assert until(lambda: joint()['dw'] == 90, 6) and abs(joint()['doff'] + 45 - 100) < 15, joint()
    undo(lambda: joint()['dw'] == 0); js("ledgerBack()")

    # 앞쪽 벽: 막대 밑에 깔릴 자리를 누르면 '끝에서 몇 mm' 글까지 막대 위로 화면이 올라옴. 이미 보이는 뒷벽은 안 움직임
    tap((wx, cy - half - 3)); assert until(lambda: bar() == 'sel' and text('#mbT') == '거실 뒷벽', 5), text('#mbT'); time.sleep(0.6); assert abs(name()[1] - cy) < 1; back()
    low_y = js("return document.getElementById('sheetHead').getBoundingClientRect().top") - 60; slide(low_y - cy - half - 3)
    y = name()[1]; tap((wx, y + half + 3)); assert until(lambda: bar() == 'sel' and text('#mbT') == '거실 앞벽', 5), (text('#mbT'), y, half)
    gap = lambda: js("return document.getElementById('mbar').getBoundingClientRect().top-document.querySelector('.wallAt').getBoundingClientRect().bottom")
    assert until(lambda: gap() >= 0, 5), gap(); assert name()[1] < y - 20; shot('b_front')
    time.sleep(1); assert text('#mbT') == '거실 앞벽' and len(saved('data')['openings']) == 2, saved('data')['openings']   # 문·창이 저절로 안 달림
    back(); click('#cFit'); assert until(lambda: abs(name()[1] - cy) < 1, 5), (name(), cy)   # ⤢ 다 보이게
    # 책상을 막대 단추 줄 높이로 끌어내려 한 번 누르면 고르기만 함 (돌리기·복제·삭제가 눌리던 것)
    slide(low_y + 15 - cy - half * 0.65); x, y = name(); p = (x - half * 3, y + half * 0.65); was = saved()
    tap(p); assert until(lambda: bar() == 'sel' and text('#mbT') == '책상', 5), (text('#mbT'), p)
    r = js("const r=document.querySelector('#mbar .mb-btns').getBoundingClientRect();return [r.top,r.bottom]"); assert r[0] < p[1] < r[1], (r, p)
    time.sleep(1); assert text('#mbT') == '책상' and saved() == was, (was, saved()); back(); click('#cFit')
    click('[data-view=walk]'); assert bar() is None
    click('[data-view="3d"]')
    # ---- 넓은 화면(PC)에는 막대 대신 벽의 단추 줄이 그대로
    choose('#plist li', '칸막이 벽 1', '길이 1500', ['문 달기', '가로·세로', '삭제'])
    size = lambda w: d.execute_cdp_cmd('Emulation.setDeviceMetricsOverride', {'width': w, 'height': 780, 'deviceScaleFactor': 1, 'mobile': True})
    size(761); assert until(lambda: bar() is None and shown('.ptb'), 5)
    size(390); assert until(lambda: bar() == 'sel' and not shown('.ptb-dock'), 5)
    errs = [x for x in d.get_log('browser') if x['level'] == 'SEVERE' and 'favicon.ico' not in x['message']]
    assert not errs, errs
except BaseException:
    shot('b_fail'); raise
finally:
    d.quit()
print('e2e_interior_bar OK')
