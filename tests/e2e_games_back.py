"""게임 화면에서 밀어서 뒤로 가기 막기 (game-full.js의 holdBack): 휴대폰 브라우저는 게임을 누른 뒤 뒤로 가도 그 화면 그대로(하던 것도 그대로)이고
나가는 법을 알림, '‹'로는 나가짐, 목록에서 뒤로 돌아가는 길은 막지 않음 → 아이폰은 게임판 가장자리에서 시작한 손가락질을 받지 않음
→ PC는 옆으로 밀기만 막고 뒤로 단추는 그대로 → 앱에서는 기록을 건드리지 않고 gameHold만 (앱 쪽은 MainActivity의 holdEdges) → 손님 화면.
차례를 골라 돌릴 수 있음: python tests/e2e_games_back.py phone | iphone | pc | app | guest"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import tempfile, threading, time, socket
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
import guests, storage, web_server
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
o = Options()
for a in ['--headless=new', '--window-size=360,780', '--mute-audio', '--screen-info={1600x1200}', '--use-angle=d3d11', '--enable-gpu', '--ignore-gpu-blocklist', '--disable-direct-composition']:
    o.add_argument(a)
d = Chrome(options=o)
js, cdp = d.execute_script, d.execute_cdp_cmd
UA = {'phone': 'Linux; Android 15', 'iphone': 'iPhone; CPU iPhone OS 18_0 like Mac OS X', 'pc': 'Windows NT 10.0; Win64; x64'}
HELD = "!!(history.state && history.state.gameHold)"
TOAST = "(document.querySelector('.nav-toast.is-shown') || {}).textContent"


def wait(cond, sec=20):
    end = time.time() + sec
    while time.time() < end:
        if js('return ' + cond):
            return
        time.sleep(.05)
    raise AssertionError(f'기다려도 안 됨: {cond} · {js("return [location.pathname, history.length, history.state]")}')


def device(kind):
    cdp('Emulation.setTouchEmulationEnabled', {'enabled': kind != 'pc', 'maxTouchPoints': 5})
    cdp('Emulation.setUserAgentOverride', {'userAgent': f'Mozilla/5.0 ({UA[kind]}) AppleWebKit/537.36 Chrome/159.0 Safari/537.36'})


def touch(x, y):
    cdp('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': x, 'y': y}]})
    cdp('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})


def open_game(path):
    d.get(BASE + path)
    wait("document.readyState === 'complete' && !!window.siteNav")
    js('window.MARK = 1')      # 화면을 다시 읽으면 사라짐


def back_stays(path, says):
    """누르고 뒤로 가기를 세 번: 화면이 그대로"""
    for k in range(3):
        touch(180, 390)
        wait(HELD, 5)
        js("const t = document.querySelector('.nav-toast'); if (t) t.classList.remove('is-shown')")
        d.back()
        wait(TOAST, 5)
        assert says in js('return ' + TOAST), js('return ' + TOAST)
        assert js("const t = document.querySelector('.nav-toast'); return t.scrollWidth <= t.clientWidth"), '알림 글이 잘림'
        assert js(f'return location.pathname === arguments[0] && window.MARK === 1 && {HELD}', path), (path, k)


def phone(kind='phone'):
    device(kind)
    for g in guests.GAMES:
        path = f'/games/{g}/'
        d.get(BASE + '/games/')
        cdp('Page.resetNavigationHistory', {})      # 앞 게임에서 뒤로 돌아온 자리라 앞쪽 기록이 남아 있음
        n = js('return history.length')
        open_game(path)
        assert js('return history.length') == n + 1 and not js('return ' + HELD), g      # 누르기 전에는 얹지 않음
        back_stays(path, '‹')
        assert js('return history.length') == n + 2, g      # 되풀이해도 쌓이지 않음
        assert js("return document.documentElement.scrollWidth <= innerWidth"), g
        js("document.exitFullscreen && document.fullscreenElement && document.exitFullscreen()")
        wait('!document.fullscreenElement')
        # 나가는 링크로는 나가지고, 거기서 뒤로 가면 게임을 지나 목록까지 돌아감
        js("document.querySelector('a.back-link').click()")
        wait("location.pathname === '/games/'")
        d.back()
        wait(f"location.pathname === '{path}'")
        d.back()
        wait("location.pathname === '/games/'")
    print(kind.upper(), 'OK')


def iphone():
    device('iphone')
    for g in guests.GAMES:
        open_game(f'/games/{g}/')
        if g != 'sudoku':
            js("window.TT = []; document.getElementById('cv').addEventListener('touchstart', e => TT.push(e.defaultPrevented), {capture: true, passive: true})")
            # 첫 화면 창이 덮고 있어도 게임판에 바로 보냄
            js("""const cv = document.getElementById('cv');
                for (const x of [5, innerWidth - 5]) {
                    const t = new Touch({identifier: 1, target: cv, clientX: x, clientY: 400});
                    cv.dispatchEvent(new TouchEvent('touchstart', {touches: [t], changedTouches: [t], targetTouches: [t], bubbles: true, cancelable: true}));
                }""")
            assert js('return TT') == [True, True], (g, js('return TT'))
        # 가장자리의 단추는 그대로 눌려야 함
        assert js("""const b = document.querySelector('a.back-link'), t = new Touch({identifier: 1, target: b, clientX: 5, clientY: 20});
            return b.dispatchEvent(new TouchEvent('touchstart', {touches: [t], changedTouches: [t], targetTouches: [t], bubbles: true, cancelable: true}))"""), g
        back_stays(f'/games/{g}/', '‹')
    print('IPHONE OK')


def pc():
    device('pc')
    for g in guests.GAMES:
        d.get(BASE + '/games/')
        open_game(f'/games/{g}/')
        n = js('return history.length')
        assert js("return [document.documentElement, document.body].map(e => getComputedStyle(e).overscrollBehaviorX)") == ['none', 'none'], g
        js("document.querySelector('main').click()")
        assert js('return history.length') == n and not js('return ' + HELD), g
        d.back()
        wait("location.pathname === '/games/'")
    assert js("return getComputedStyle(document.body).overscrollBehaviorX") == 'auto'      # 게임 목록은 그대로
    print('PC OK')


def app():
    device('phone')
    cdp('Page.addScriptToEvaluateOnNewDocument', {'source': "window.LedgerApp = {version: () => '1.75'}"})
    for g in guests.GAMES:
        open_game(f'/games/{g}/')
        n = js('return history.length')
        wait('window.gameHold === true', 5)
        touch(180, 390)
        time.sleep(.2)
        assert js('return history.length') == n and not js('return ' + HELD), g      # 앱의 뒤로 단추는 기록을 따라가므로 얹지 않음
    d.get(BASE + '/games/')
    assert js('return window.gameHold === undefined')
    print('APP OK')


def guest():
    """손님: 게임 하나만 받았으면 나갈 목록이 없어 창을 닫으라고, 전부를 받았으면 손님의 목록으로"""
    device('phone')
    cdp('Network.clearBrowserCookies', {})
    keys = guests.links()
    one, every = f"/play/seogo/{keys['seogo']['key']}", f"/play/all/{keys['all']['key']}/kkachi"
    open_game(one)
    back_stays(js('return location.pathname'), '창을 닫아')
    open_game(every)
    back_stays(js('return location.pathname'), '‹')
    print('GUEST OK')


PARTS = {'phone': phone, 'iphone': iphone, 'pc': pc, 'app': app, 'guest': guest}
try:
    common.member_login(d, BASE, 'namu1', ['yeye', 'games'])
    for name in sys.argv[1:] or PARTS:
        PARTS[name]()
finally:
    d.quit()
    srv.shutdown()
