"""게임 전체화면 (game-full.js): PC는 위쪽 바의 단추 → 켜지면 앱과 같은 모양, 나가면 원래대로 → 휴대폰은 게임을 누르면 저절로,
나간 뒤에는 저절로 켜지 않음, 링크를 누를 때는 켜지 않음 → YeYe홈 앱에서는 앱이 하므로 아무것도 하지 않음
→ 카메라 구멍(안전 영역)을 비킴 (세움·눕힘) → 게임마다 앱에서 '‹ 게임'으로 목록에 돌아감. 앱 쪽은 MainActivity의 applyFull.
게임을 골라 나눠 돌릴 수 있음: python tests/e2e_games_full.py seogo kkachi"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import tempfile, threading, time, socket
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
import storage, web_server
from selenium.webdriver import Chrome, ActionChains
from selenium.webdriver.chrome.options import Options

storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
o = Options()
for a in ['--headless=new', '--window-size=1280,800', '--mute-audio', '--screen-info={1600x1200}', '--use-angle=d3d11', '--enable-gpu', '--ignore-gpu-blocklist', '--disable-direct-composition']:     # 가상 화면(기본 800×600)이 작으면 전체화면(game-full.js)이 됐을 때 그 아래를 누른 것이 창 밖으로 처리됨
    o.add_argument(a)
d = Chrome(options=o)
common.member_login(d, BASE, 'namu1', ['yeye', 'games'])
js, cdp = d.execute_script, d.execute_cdp_cmd
READY = {'seogo': "typeof page !== 'undefined' && page === 'home' && ready", 'kkachi': "typeof page !== 'undefined' && page === 'home' && ready",
         'bagknight': "document.documentElement.classList.contains('ready') || !!document.querySelector('.ready')", 'sudoku': "typeof game !== 'undefined' && !!game",
         'submarine': "document.getElementById('app').classList.contains('ready') && submarine.S.mode === 'port'",
         'minicar': "document.getElementById('app').classList.contains('ready') && minicar.S.mode === 'title'",
         'skyisle': "typeof ready !== 'undefined' && ready && document.body.classList.contains('ready')",
         'hole': "!!window.hole && hole.S.mode === 'title' && document.getElementById('stage').parentElement.classList.contains('ready')",
         'blackbell': "!!window.blackbell && blackbell.ready && blackbell.mode === 'title'"}
START = {'seogo': '.go .btn.main', 'kkachi': '#ov .main', 'bagknight': '#leave .hot', 'sudoku': '#board .cell', 'submarine': '#go', 'minicar': '#go', 'skyisle': '#leave .hot', 'hole': '#go', 'blackbell': '#go'}
START = {g: sel for g, sel in START.items() if g in (sys.argv[1:] or START)}
PAUSE = {'seogo': '#pause', 'kkachi': '#pause', 'bagknight': '#stop', 'submarine': '#hud [data-do=pause]', 'minicar': '#hud [data-do=pause]', 'skyisle': '#stop', 'hole': '#hold', 'blackbell': '#hold'}
LIVE = {'seogo': "page === 'play'", 'kkachi': "page === 'play'", 'bagknight': 'live', 'submarine': "submarine.S.mode === 'play'", 'minicar': "minicar.S.mode === 'play'", 'skyisle': 'live', 'hole': "hole.S.mode === 'play'", 'blackbell': "(blackbell.mode === 'play' && !blackbell.stop)"}
FULL = "document.fullscreenElement === document.documentElement && document.documentElement.classList.contains('in-app')"


def wait(cond, sec=20):
    end = time.time() + sec
    while time.time() < end:
        if js('return ' + cond):
            return
        time.sleep(.05)
    raise AssertionError(f'기다려도 안 됨: {cond} · {js("return [location.pathname, document.documentElement.className, !!document.fullscreenElement]")}')


def open_game(g):
    d.get(f'{BASE}/games/{g}/')
    wait(READY[g])


def tap(sel):
    """화면에서 실제로 누름 (브라우저는 사람이 눌렀을 때만 전체화면을 허락함)"""
    x, y = js("const e = document.querySelector(arguments[0]); e.scrollIntoView({block: 'nearest'}); const r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]", sel)
    cdp('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': x, 'y': y}]})
    cdp('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})


FLICK = {'seogo': (90, 750)}     # 스틱이 왼쪽 아래에 고정된 게임은 그 위에서
AWAY = {'blackbell': 'blackbell.S.p.x = 25; blackbell.S.p.z = 30'}     # 마을 사람 곁까지 걸어가 창이 열리지 않게 빈 마당에서
def flick_then_tap(g, times=4):
    """게임판에서 손가락을 휙 떼고 바로 멈춤 단추를 누르기를 되풀이해 단추가 눌린 횟수 (멈추지는 않게 여기서 가로챔)"""
    wait(LIVE[g], 30)
    js(AWAY.get(g, ''))
    js("window.CK = 0; const q = arguments[0]; window.addEventListener('click', e => { if (e.target.closest(q)) { CK++; e.stopImmediatePropagation(); } }, true)", PAUSE[g])
    for k in range(times):
        x, y = FLICK.get(g, (200, 540))
        dx, dy = (0, -26) if k % 2 else (24, 0)
        assert js('return ' + LIVE[g] + ' && document.elementFromPoint(arguments[0], arguments[1]) === cv', x, y), (g, k)
        cdp('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': x, 'y': y}]})
        for i in range(1, 6):
            cdp('Input.dispatchTouchEvent', {'type': 'touchMove', 'touchPoints': [{'x': x + dx * i, 'y': y + dy * i}]})
            time.sleep(.008)
        cdp('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
        time.sleep(.06)
        tap(PAUSE[g])
        time.sleep(.55)      # 앞의 것이 다음 것에 영향을 주지 않게
    return js('return CK')


def leave_full():
    js('document.exitFullscreen()')
    wait("!document.fullscreenElement && !document.documentElement.classList.contains('in-app')")


def phone(on):
    cdp('Emulation.setTouchEmulationEnabled', {'enabled': on, 'maxTouchPoints': 5})
    cdp('Emulation.setUserAgentOverride', {'userAgent': 'Mozilla/5.0 (%s) AppleWebKit/537.36 Chrome/159.0 Safari/537.36' % ('Linux; Android 15' if on else 'Windows NT 10.0; Win64; x64')})


try:
    # ---- PC: 단추를 눌러야만. 켜지면 위쪽 바가 사라지고 '‹ 게임'이 보임, 나가면 원래대로
    phone(False)
    for g in START:
        open_game(g)
        assert js("return document.querySelector('.site-full-btn').innerText.trim()") == '전체화면', g
        ActionChains(d).click(d.find_element('css selector', '.site-top-brand .site-top-mark')).perform()
        time.sleep(.2)
        assert not js('return !!document.fullscreenElement'), g
        ActionChains(d).click(d.find_element('css selector', '.site-full-btn')).perform()
        wait(FULL)
        assert js("return document.querySelector('.site-top').offsetHeight") == 0, g
        assert js("return document.querySelector('a.to-list, a.app-back-btn').offsetHeight") > 0, g
        if g == 'sudoku':
            assert js("return document.querySelector('.app-back').contains(document.getElementById('sizes'))")
        leave_full()
        assert js("return document.querySelector('.site-top').offsetHeight") > 0 and js("return document.querySelector('a.to-list, a.app-back-btn').offsetHeight") == 0, g
        if g == 'sudoku':
            assert js("return document.getElementById('diffs').previousElementSibling.id") == 'sizes'
    open_game('seogo')
    ActionChains(d).click(d.find_element('css selector', '.go .btn.main')).perform()
    wait("page === 'play'")
    time.sleep(.3)
    assert not js('return !!document.fullscreenElement')      # PC는 시작을 눌러도 저절로 켜지지 않음
    print('PC OK')

    # ---- 휴대폰: 게임을 누르면 저절로, 한 번 나가면 그 화면에서는 저절로 켜지 않음
    phone(True)
    d.set_window_size(390, 844)
    for g in START:
        open_game(g)
        assert not js('return !!document.fullscreenElement'), g
        tap(START[g])
        wait(FULL)
        if g != 'sudoku':       # 전체화면에서도 게임판의 손가락 누름을 막을 수 있어야 함 (막지 못하면 휙 뗀 뒤 다음 단추가 안 눌림)
            js("window.TT = []; cv.addEventListener('touchstart', e => TT.push(e.cancelable), {passive: true})")
            time.sleep(.4)
            for y in (300, 560 if g in ('minicar', 'skyisle') else 700):      # 거실 그랑프리는 아래쪽에 가속·브레이크 발판, 구름섬 날씨지기는 친구 카드가 있음
                assert js('return document.elementFromPoint(200, arguments[0]) === cv', y), (g, y, js('return document.elementFromPoint(200, arguments[0]).outerHTML.slice(0, 80)', y))
                cdp('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': 200, 'y': y}]})
                cdp('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
                time.sleep(.1)
            assert js('return TT') == [True, True], (g, js('return TT'))
            hit = flick_then_tap(g)
            assert hit == 4, f'{g}: 휙 뗀 뒤 단추가 4번 가운데 {hit}번만 눌림'
        leave_full()
        js("document.querySelector('main').click()")
        tap('main canvas' if g != 'sudoku' else '#board .cell')
        time.sleep(.3)
        assert not js('return !!document.fullscreenElement'), g
    open_game('kkachi')
    tap('.site-top .back-link')       # 목록으로 가는 링크
    wait("location.pathname === '/games/'")
    assert not js('return !!document.fullscreenElement')
    print('PHONE OK')

    # ---- YeYe홈 앱: 앱이 하므로 단추도, 저절로 켜기도 없음. 카메라 구멍 아래(옆)로 비킴. '‹ 게임'으로 목록에
    cdp('Page.addScriptToEvaluateOnNewDocument', {'source': "window.LedgerApp = {version: () => '1.73'}"})
    for (w, h), (top, left) in [((412, 915), (40, 0)), ((915, 412), (0, 40))]:
        d.set_window_size(w, h)
        cdp('Emulation.setSafeAreaInsetsOverride', {'insets': {'top': top, 'topMax': top, 'left': left, 'leftMax': left, 'bottom': 0, 'bottomMax': 0, 'right': 0, 'rightMax': 0}})
        for g in START:
            open_game(g)
            assert js("return document.querySelector('.site-full-btn')") is None, g
            settled = f"document.querySelector('a.to-list, a.app-back-btn').getBoundingClientRect().left >= {left}"      # 흉내 낸 안전 영역은 화면이 뜬 뒤 조금 늦게 들어옴
            wait(settled, 3)
            r = js("const r = document.querySelector('a.to-list, a.app-back-btn').getBoundingClientRect(); return [r.left, r.top, r.height]")
            assert r[0] >= left and r[1] >= top and r[2] >= 30, (g, w, r)
            tap(START[g])
            time.sleep(.8)
            assert not js('return !!document.fullscreenElement'), g
            # 하는 동안의 단추와 글자
            for sel in {'seogo': ['#lv', '#time', '#pause'], 'kkachi': ['#score', '#pause'], 'bagknight': ['#stop', '#hp'], 'sudoku': ['#board', '#timer'], 'submarine': ['#airn', '#hud [data-do=pause]'], 'minicar': ['#rank', '#time', '#hud [data-do=pause]', '#drift'], 'skyisle': ['#stop', '#spring', '#gold', '#next', '#cards'], 'hole': ['#hold', '#time', '#xp', '#goals'], 'blackbell': ['#hold', '#goal', '#bar', '#b-atk']}[g]:
                r = js("const r = document.querySelector(arguments[0]).getBoundingClientRect(); return [r.left, r.top, r.width]", sel)
                assert r[2] > 0 and r[0] >= left and r[1] >= top, (g, sel, w, r)
            assert js("return document.documentElement.scrollWidth <= innerWidth"), (g, w)
            open_game(g)
            wait(settled, 3)
            tap('a.to-list, a.app-back-btn')
            wait("location.pathname === '/games/'")
    print('APP OK')
finally:
    d.quit()
    srv.shutdown()
