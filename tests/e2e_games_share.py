"""게임을 외부인에게 공유하기 (game-share.js, 서버 guests.py): 목록의 카드마다 단추 → '주소 복사 / 공유하기' 창 → 복사·보내기·꺼 둔 게임·주소를 못 받을 때
→ 게임에서는 위쪽 바의 '공유', 앱과 전체화면에서는 첫 화면 오른쪽 위의 단추 (하는 동안에는 없음) → 앱의 공유 창과 뒤로가기
→ 받은 사람은 로그인 없이 아홉 게임을 시작하고 기록이 남음, 가족 이야기와 다른 화면으로 가는 길이 없음 → 관리자 페이지에서 끄고 켜고 바꾸기.
'전체 공유'로 보낸 주소를 받은 사람은 e2e_games_share_all.py에서"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import json, tempfile, threading, time, socket
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
import storage, web_server, guests
from selenium.webdriver import Chrome, ActionChains
from selenium.webdriver.common.keys import Keys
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
START = {'seogo': '.go .btn.main', 'kkachi': '#ov .main', 'bagknight': '#leave .hot', 'sudoku': '#board .cell', 'submarine': '#go', 'minicar': '#go', 'skyisle': '#leave .hot', 'hole': '#go', 'blackbell': '#go'}
OPEN = "!!document.querySelector('.share-sheet[open]')"
SHOWN = OPEN + " && !document.querySelector('.share-sheet').getAnimations({subtree: true}).length"      # 다 올라와 멈춤. 올라오는 0.2초 동안 자리를 재서 누르면 단추를 빗나감
SEEN = "[...document.querySelectorAll('button.game-share')].filter(b => b.offsetHeight).length"
# 보낸 것과 복사한 것을 적어 둠
SPY = """window.SENT = []; window.COPIED = [];
Object.defineProperty(navigator, 'clipboard', {value: {writeText: async t => { COPIED.push(t); }}, configurable: true});"""
SHARE = "Object.defineProperty(navigator, 'share', {value: async x => { SENT.push(x); }, configurable: true});"
APP = "window.LedgerApp = {version: () => '1.74', share: (title, text) => SENT.push([title, text])};"


def wait(cond, sec=20):
    end = time.time() + sec
    while time.time() < end:
        if js('return ' + cond):
            return
        time.sleep(.05)
    raise AssertionError(f'기다려도 안 됨: {cond} · {js("return [location.pathname, document.documentElement.className, document.body.innerText.slice(0, 200)]")}')


def click(sel):
    ActionChains(d).click(d.find_element('css selector', sel)).perform()


def tap(sel):
    x, y = js("const e = document.querySelector(arguments[0]); e.scrollIntoView({block: 'nearest'}); const r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]", sel)
    cdp('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': x, 'y': y}]})
    cdp('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})


def phone(w=390, h=844):
    cdp('Emulation.setDeviceMetricsOverride', {'width': w, 'height': h, 'deviceScaleFactor': 1, 'mobile': True})
    cdp('Emulation.setTouchEmulationEnabled', {'enabled': True, 'maxTouchPoints': 5})


def on_every_page(source):
    return cdp('Page.addScriptToEvaluateOnNewDocument', {'source': source})['identifier']


def off_every_page(one):
    cdp('Page.removeScriptToEvaluateOnNewDocument', {'identifier': one})


def note():
    return js("return document.querySelector('.share-sheet [data-part=note]').textContent")


try:
    common.member_login(d, BASE, 'namu1', ['yeye', 'games'])
    url = {g: f"{BASE}/play/{g}/{v['key']}" for g, v in guests.links().items()}
    on_every_page(SPY)
    share = on_every_page(SHARE)

    # ---- 목록 (PC): 카드마다 단추 하나. 눌러도 게임으로 가지 않고 창이 뜸
    d.get(BASE + '/games/')
    wait("document.querySelectorAll('.game-slot > a.game + button.on-card').length === 9")
    assert js('return ' + SEEN) == 9 and js("return document.querySelectorAll('a button').length") == 0
    boxes = js("return [...document.querySelectorAll('.game-slot')].map(s => { const a = s.querySelector('a').getBoundingClientRect(), b = s.querySelector('button').getBoundingClientRect(); return [a.right - b.right, b.top - a.top, b.width, a.height] })")
    assert all(8 <= x[0] <= 20 and 8 <= x[1] <= 20 and x[2] >= 40 and x[3] >= 200 for x in boxes), boxes
    click('#game-kkachi + button')
    wait(SHOWN)
    assert js("return location.pathname") == '/games/' and js("return document.querySelector('.share-sheet').innerText").split('\n')[0] == '까치네 과일청' and note() == '받은 사람은 로그인 없이 바로 할 수 있어요'
    click('[data-share=copy]')
    wait('COPIED.length === 1')
    wait('!' + OPEN)
    assert js('return COPIED') == [url['kkachi']] and '복사했어요' in js("return document.querySelector('.nav-toast').textContent")
    click('#game-seogo + button')
    wait(SHOWN)
    click('[data-share=share]')
    wait('SENT.length === 1')
    assert js('return SENT[0]') == {'title': '서고의 밤', 'text': '서고의 밤 같이 해요!', 'url': url['seogo']}
    wait('!' + OPEN)
    # 닫기: 엑스, 창 밖, Esc. 닫으면 보낸 것이 없음
    for close in ('x', 'out', 'esc'):
        click('#game-sudoku + button')
        wait(SHOWN)
        if close == 'x':
            click('.share-x')
        elif close == 'out':
            ActionChains(d).move_by_offset(0, 0).move_to_element_with_offset(d.find_element('css selector', 'body'), -500, -300).click().perform()
        else:
            ActionChains(d).send_keys(Keys.ESCAPE).perform()
        wait('!' + OPEN)
        ActionChains(d).reset_actions()
    assert js('return [SENT.length, COPIED.length]') == [1, 1]
    # 관리자가 꺼 둔 게임, 주소를 못 받을 때
    guests.set_on('minicar', False)
    js("document.querySelector('#game-minicar + button').click()")
    wait("document.querySelector('.share-sheet [data-part=note]').textContent.includes('꺼 두었어요')")
    assert js("return [...document.querySelectorAll('.share-two button')].every(b => b.disabled)")
    js("document.querySelector('.share-x').click()")
    guests.set_on('minicar', True)
    js("window.REAL = window.fetch; window.fetch = () => Promise.reject(new Error('끊김')); document.querySelector('#game-minicar + button').click()")
    wait("document.querySelector('.share-sheet [data-part=note]').textContent.includes('받지 못했어요')")
    js("window.fetch = REAL; document.querySelector('[data-share=copy]').click()")
    wait('COPIED.length === 2')
    assert js('return COPIED[1]') == url['minicar']
    # 전체 공유: 목록 위의 단추와 위쪽 바의 '공유'가 같은 창을 엶
    for sel in ('#share-all', '.site-share-btn'):
        n = js('return COPIED.length')
        click(sel)
        wait(SHOWN)
        assert js("return document.querySelector('.share-sheet').innerText").split('\n')[0] == '모든 게임' and note() == '받은 사람은 로그인 없이 모든 게임을 할 수 있어요', sel
        wait("document.querySelector('.share-head img').naturalWidth === 1200")
        click('[data-share=copy]')
        wait(f'COPIED.length === {n + 1}')
        assert js('return COPIED.at(-1)') == url['all'], sel
        wait('!' + OPEN)
    click('#share-all')
    wait(SHOWN)
    click('[data-share=share]')
    wait('SENT.length === 2')
    assert js('return SENT[1]') == {'title': '게임', 'text': '게임 같이 해요!', 'url': url['all']}
    wait('!' + OPEN)
    guests.set_on('all', False)
    click('#share-all')
    wait("document.querySelector('.share-sheet [data-part=note]').textContent.includes('모든 게임의 손님 주소를 꺼 두었어요')")
    js("document.querySelector('.share-x').click()")
    guests.set_on('all', True)
    print('LIST OK')

    # ---- 게임 (PC): 위쪽 바의 '공유'가 같은 창을 엶. 첫 화면의 단추는 없음. 창에서 누른 글쇠가 게임을 시작하지 않음
    for g in READY:
        d.get(f'{BASE}/games/{g}/')
        wait(READY[g])
        assert js('return ' + SEEN) == 0, g
        js("[...document.querySelectorAll('.site-top button')].find(b => /공유/.test(b.innerText + b.title + b.getAttribute('aria-label'))).click()")
        wait(SHOWN)
        js("window.KEYS = 0; addEventListener('keydown', () => KEYS++)")
        js("document.querySelector('[data-share=copy]').focus()")
        ActionChains(d).send_keys('a').send_keys(Keys.ENTER).perform()
        wait('COPIED.length === 1')
        assert js('return [COPIED[0], KEYS]') == [url[g], 0] and js('return ' + READY[g]), g
    print('BAR OK')

    # ---- 공유 창이 없는 곳 (예전 앱과 몇몇 브라우저): 복사하고 알려 줌
    off_every_page(share)
    none = on_every_page("Object.defineProperty(navigator, 'share', {value: undefined, configurable: true});")
    d.get(BASE + '/games/')
    wait("document.querySelectorAll('.game-slot').length === 9")
    click('#game-kkachi + button')
    wait(SHOWN)
    click('[data-share=share]')
    wait('COPIED.length === 1')
    assert '공유 창이 없어' in js('return document.body.innerText')
    # clipboard가 없으면 (http로 열었을 때) 예전 방법으로. 창 안에서 골라야 복사됨
    js("Object.defineProperty(navigator, 'clipboard', {value: undefined, configurable: true}); document.execCommand = c => { const a = document.activeElement; COPIED.push([c, a.value, !!a.closest('.share-sheet')]); return true; }")
    click('#game-kkachi + button')
    wait(SHOWN)
    click('[data-share=copy]')
    wait('COPIED.length === 2')
    assert js('return COPIED[1]') == ['copy', url['kkachi'], True], js('return COPIED[1]')
    print('FALLBACK OK')

    # ---- YeYe홈 앱: 첫 화면 오른쪽 위의 단추 → 앱의 공유 창. 뒤로가기는 창부터 닫음. 하는 동안에는 단추가 없음
    app = on_every_page(APP)
    cdp('Emulation.setSafeAreaInsetsOverride', {'insets': {'top': 40, 'topMax': 40, 'left': 0, 'leftMax': 0, 'bottom': 0, 'bottomMax': 0, 'right': 0, 'rightMax': 0}})
    for w, h in ((360, 740), (412, 915)):
        phone(w, h)
        for g in READY:
            d.get(f'{BASE}/games/{g}/')
            wait(READY[g])
            wait(SEEN + ' === 1', 5)
            r = js("const b = document.querySelector('button.game-share'), r = b.getBoundingClientRect(); return [r.x, r.y, r.width, r.height, r.right, b.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2)), document.documentElement.scrollWidth]")
            assert r[1] >= 40 and r[1] < 130 and r[2] >= 32 and r[3] >= 32 and r[4] <= w and r[5] and r[6] <= w, (g, w, r)
            tap('button.game-share')
            wait(SHOWN)
            assert js('return ledgerBack()') is True and not js('return ' + OPEN), g
            tap('button.game-share')
            wait(SHOWN)
            tap('[data-share=share]')
            wait('SENT.length === 1')
            title = guests.GAMES[g][0]
            assert js('return SENT[0]') == [title, f'{title} 같이 해요!\n{url[g]}'], g
            wait('!' + OPEN)
            if g != 'sudoku' and w == 412:
                js("document.querySelector(arguments[0]).click()", START[g])
                wait(SEEN + ' === 0', 10)
        # 목록 위의 '전체 공유': 좁은 휴대폰에서도 크게·작게, 순서 바꾸기와 한 줄에
        d.get(BASE + '/games/')
        wait("document.querySelectorAll('.game-slot').length === 9")
        r = js("return ['.size-seg', '#order-btn', '#share-all'].map(s => { const r = document.querySelector(s).getBoundingClientRect(); return [r.left, r.right, r.top + r.height / 2] })")
        assert r[0][0] >= 0 and r[0][1] < r[1][0] and r[1][1] < r[2][0] and r[2][1] <= w and max(x[2] for x in r) - min(x[2] for x in r) < 2 and js('return document.documentElement.scrollWidth') <= w, (w, r)
        tap('#share-all')
        wait(SHOWN)
        assert js('return ledgerBack()') is True and not js('return ' + OPEN)
        tap('#share-all')
        wait(SHOWN)
        tap('[data-share=share]')
        wait('SENT.length === 1')
        assert js('return SENT[0]') == ['게임', f"게임 같이 해요!\n{url['all']}"]
        wait('!' + OPEN)
    off_every_page(app)
    off_every_page(none)
    print('APP OK')

    # ---- 받은 사람: 로그인 없이 시작하고, 기록이 자기 것으로만 남음
    cdp('Emulation.setSafeAreaInsetsOverride', {'insets': {}})
    phone()
    d.delete_all_cookies()
    d.get(BASE + '/games/')
    js('localStorage.clear()')
    d.get_log('browser')
    for g in READY:
        d.get(url[g])
        wait(READY[g])
        text = js('return document.body.innerText')
        assert '손님으로 하는 중' in text and '가족' not in text and js("return document.querySelectorAll('a[href], button.game-share, .site-nav').length") == 0 and js('return GUEST'), (g, text)
        assert js("return document.documentElement.scrollWidth <= innerWidth"), g
        js("document.querySelector(arguments[0]).click()", START[g])
        time.sleep(.6)
        assert js('return location.pathname') == url[g][len(BASE):], g
    for g, look in {'submarine': '[data-open=rank]', 'minicar': '[data-open=rank]', 'bagknight': '[data-do=rank]', 'skyisle': '[data-do=rank]', 'hole': '#rank'}.items():
        d.get(url[g])
        wait(READY[g])
        js("document.querySelector(arguments[0]).click()", look)
        time.sleep(.4)
        text = js('return document.body.innerText')
        assert '내 기록' in text and '가족' not in text and '사람이 없어요' not in text and '합계' not in text, (g, text)
    # 끝낸 판을 올리면 이번 주 내 기록에 보임
    END = {'made': [0, 8, 6, 4, 3, 3, 1, 0, 0, 0, 0], 'punch': 0, 'bonus': 30, 'long': 3, 'big': 6, 'drops': 40, 'secs': 95, 'jar': [[8, 196, 448, -2.6]]}
    d.get(url['kkachi'])
    wait(READY['kkachi'])
    js("fetch('/api/games/kkachi', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({action: 'finish', run: 'run-guest1', result: arguments[0]})}).then(r => window.DONE = r.status)", END)
    wait('window.DONE === 200')
    d.get(url['kkachi'])
    wait(READY['kkachi'])
    wait("/이번 주 내 선반/.test(document.body.innerText) && !/아직 없어요/.test(document.body.innerText)")
    assert '위' not in js("return [...document.querySelectorAll('.shelf b, .shelf span, .shelf i')].map(e => e.textContent).join(' ')")
    assert guests.counts()['kkachi']['guests'] == 1
    bad = [l for l in d.get_log('browser') if l['level'] == 'SEVERE']
    assert not bad, bad[:3]
    # 쿠키를 막아 둔 브라우저: 다시 열기를 되풀이하지 않고 이 기기에서 게임은 됨
    for g in ('seogo', 'kkachi', 'bagknight', 'submarine', 'minicar', 'skyisle', 'hole', 'blackbell'):
        d.get(url[g])
        d.delete_all_cookies()
        js("sessionStorage.n = 0")
        opened = on_every_page("sessionStorage.n = Number(sessionStorage.n || 0) + 1; document.cookie = ''; const real = window.fetch; window.fetch = (u, o) => real(u, {...o, credentials: 'omit'});")
        d.get(url[g])
        wait(READY[g])
        time.sleep(1)
        assert js('return sessionStorage.n') == '1', (g, js('return sessionStorage.n'))
        off_every_page(opened)
    # 끈 주소
    guests.set_on('kkachi', False)
    d.get(url['kkachi'])
    assert '닫혔어요' in js('return document.body.innerText')
    guests.set_on('kkachi', True)
    print('GUEST OK')

    # ---- 관리자 페이지: 끄기 · 켜기 · 새 주소
    cdp('Emulation.clearDeviceMetricsOverride', {})
    cdp('Emulation.setTouchEmulationEnabled', {'enabled': False})
    key = common.admin_device(d, BASE)
    d.get(BASE + '/admin/')
    js("localStorage.admin_token = arguments[0]", key)
    d.get(BASE + '/admin/')
    row = lambda g: js("return document.querySelector(`[data-link=${arguments[0]}]`).innerText", g)
    wait("document.querySelectorAll('[data-link]').length === 10")
    assert js("return document.querySelector('[data-link]').dataset.link") == 'all' and '모든 게임' in row('all') and '켜 둔 게임을 모두' in row('all') and '열림' in row('all'), row('all')
    assert '손님 1명' in row('kkachi') and '기기에만' in row('sudoku') and all('열림' in row(g) for g in READY), [row(g) for g in READY]
    d.find_element('css selector', '[data-link=seogo] [data-op=link-off]').click()
    d.switch_to.alert.dismiss()
    time.sleep(.2)
    assert guests.links()['seogo']['on']
    d.find_element('css selector', '[data-link=seogo] [data-op=link-off]').click()
    d.switch_to.alert.accept()
    wait("document.querySelector('[data-link=seogo]').innerText.includes('꺼 둠')")
    assert not guests.links()['seogo']['on'] and '껐어요' in js("return document.getElementById('app-msg').textContent") and js("return !document.querySelector('[data-link=seogo] [data-op=link-renew]')")
    d.find_element('css selector', '[data-link=seogo] [data-op=link-on]').click()
    wait("document.querySelector('[data-link=seogo]').innerText.includes('열림')")
    assert guests.links()['seogo']['on'] and url['seogo'].endswith(guests.links()['seogo']['key'])
    d.find_element('css selector', '[data-link=seogo] [data-op=link-renew]').click()
    d.switch_to.alert.accept()
    wait("document.getElementById('app-msg').textContent.includes('바꿨어요')")
    assert guests.links()['seogo']['key'] not in url['seogo']
    print('ADMIN OK')
    print('OK')
finally:
    d.quit()
    srv.shutdown()
