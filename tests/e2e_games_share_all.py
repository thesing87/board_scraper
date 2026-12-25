"""게임 '전체 공유'의 주소를 받은 사람 (game-share.js, games.js, 서버 guests.py): 로그인 없이 게임 목록이 열리고, 크게·작게를 고르고,
고른 게임에서 목록으로 돌아오고, 자기 기록이 남음. 가족 이야기와 다른 화면으로 가는 길이 없고, 꺼 둔 게임은 목록에서 빠짐. 보내는 쪽은 e2e_games_share.py에서"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import tempfile, threading, time, socket
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
import storage, web_server, guests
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
for a in ['--headless=new', '--window-size=1280,900', '--mute-audio', '--screen-info={1600x1200}', '--use-angle=d3d11', '--enable-gpu', '--ignore-gpu-blocklist', '--disable-direct-composition']:
    o.add_argument(a)
o.set_capability('goog:loggingPrefs', {'browser': 'ALL'})
d = Chrome(options=o)
js, cdp = d.execute_script, d.execute_cdp_cmd
READY = {'seogo': "typeof page !== 'undefined' && page === 'home' && ready", 'kkachi': "typeof page !== 'undefined' && page === 'home' && ready",
         'bagknight': "!!document.querySelector('.ready')", 'sudoku': "typeof game !== 'undefined' && !!game",
         'submarine': "document.getElementById('app').classList.contains('ready') && submarine.S.mode === 'port'",
         'minicar': "document.getElementById('app').classList.contains('ready') && minicar.S.mode === 'title'",
         'skyisle': "typeof ready !== 'undefined' && ready && document.body.classList.contains('ready')",
         'hole': "!!window.hole && hole.S.mode === 'title' && document.getElementById('stage').parentElement.classList.contains('ready')",
         'blackbell': "!!window.blackbell && blackbell.ready && blackbell.mode === 'title'"}
SEEN = "[...document.querySelectorAll('button.game-share')].filter(b => b.offsetHeight).length"


def wait(cond, sec=20):
    end = time.time() + sec
    while time.time() < end:
        if js('return ' + cond):
            return
        time.sleep(.05)
    raise AssertionError(f'기다려도 안 됨: {cond} · {js("return [location.pathname, document.documentElement.className, document.body.innerText.slice(0, 200)]")}')


def tap(sel):
    x, y = js("const e = document.querySelector(arguments[0]); e.scrollIntoView({block: 'nearest'}); const r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]", sel)
    cdp('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': x, 'y': y}]})
    cdp('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})


def phone(w=390, h=844):
    cdp('Emulation.setDeviceMetricsOverride', {'width': w, 'height': h, 'deviceScaleFactor': 1, 'mobile': True})
    cdp('Emulation.setTouchEmulationEnabled', {'enabled': True, 'maxTouchPoints': 5})


try:
    url = f"{BASE}/play/all/{guests.links()['all']['key']}"
    home = url[len(BASE):] + '/'
    CARDS = "[...document.querySelectorAll('.games .game')].map(a => a.getAttribute('href'))"
    shots = common.shot_dir('games_share')
    for w, h in ((360, 740), (390, 844), (1280, 900)):
        phone(w, h)
        d.get(url)
        wait("document.getElementById('hole-status').textContent.includes('딸기부터') && document.getElementById('minicar-status').textContent.includes('첫 경주')")      # 게임마다 물어본 답이 옴
        text = js('return document.body.innerText')
        assert '손님으로 하는 중' in text and '가족' not in text and '순서 바꾸기' not in text and '공유' not in text and js('return GUEST'), text
        assert js('return ' + CARDS) == [f'{home}{g}/' for g in guests.GAMES] and js("return document.querySelectorAll('a[href]').length") == 9
        assert js('return ' + SEEN) == 0 and js("return document.querySelectorAll('.site-nav').length") == 0 and js('return document.documentElement.scrollWidth <= innerWidth')
        d.save_screenshot(os.path.join(shots, f'guest-list-{w}.png'))
    phone()
    # 크게·작게는 손님도 고름
    tap('[data-size=small]')
    box = js("return [...document.querySelectorAll('.games .game')].slice(0, 2).map(a => { const r = a.getBoundingClientRect(); return [r.top, r.width, r.height] })")
    assert box[0][0] == box[1][0] and box[0][1] < 200 and 150 < box[0][2] < 230, box
    d.save_screenshot(os.path.join(shots, 'guest-list-small.png'))
    tap('[data-size=big]')
    for g in READY:
        d.get(url)
        js("document.querySelector(arguments[0]).click()", f'#game-{g}')
        wait(f"location.pathname === '{home}{g}/'")
        wait(READY[g])
        text = js('return document.body.innerText')
        assert '손님으로 하는 중' in text and '가족' not in text and js('return GUEST') and js("return document.querySelectorAll('button.game-share, .site-nav').length") == 0, (g, text)
        assert set(js("return [...document.querySelectorAll('a[href]')].map(a => a.getAttribute('href'))")) == {home}, g
        # 전체화면에서는 위쪽 바가 없고 첫 화면 왼쪽 위의 '‹ 게임'으로
        js("document.documentElement.classList.add('in-app')")
        assert js("const a = [...document.querySelectorAll('a.to-list, a.app-back-btn')].filter(a => a.offsetHeight); return a.length === 1 && a[0].textContent === '‹ 게임'"), g
        js("document.documentElement.classList.remove('in-app')")
        js("document.querySelector('.site-top .back-link').click()")
        wait(f"location.pathname === '{home}'")
    END = {'made': [0, 8, 6, 4, 3, 3, 1, 0, 0, 0, 0], 'punch': 0, 'bonus': 30, 'long': 3, 'big': 6, 'drops': 40, 'secs': 95, 'jar': [[8, 196, 448, -2.6]]}
    # 끝낸 판이 남고, 목록에 자기 기록이 보임 (순위는 없음)
    js("fetch('/api/games/kkachi', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({action: 'finish', run: 'run-guest2', result: arguments[0]})}).then(r => window.DONE = r.status)", END)
    wait('window.DONE === 200')
    d.get(url)
    wait("/^최고 [\\d,]+점$/.test(document.getElementById('kkachi-records').textContent)")
    # 꺼 둔 게임은 목록에서 빠지고, 나머지는 그대로 돌아감
    guests.set_on('sudoku', False)
    guests.set_on('minicar', False)
    d.get(url)
    wait("document.getElementById('hole-status').textContent.includes('딸기부터') && document.getElementById('kkachi-records').textContent.includes('최고')")
    assert js('return ' + CARDS) == [f'{home}{g}/' for g in guests.GAMES if g not in ('sudoku', 'minicar')]
    guests.set_on('sudoku', True)
    guests.set_on('minicar', True)
    bad = [l for l in d.get_log('browser') if l['level'] == 'SEVERE']
    assert not bad, bad[:3]
    guests.set_on('all', False)
    d.get(url)
    assert '닫혔어요' in js('return document.body.innerText')
    guests.set_on('all', True)
    print('OK')
finally:
    d.quit()
    srv.shutdown()
