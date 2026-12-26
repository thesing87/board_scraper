"""손님으로 게임하는 화면의 회원가입과 로그인 (game-join.js, 서버 guests.move): 목록의 안내 상자와 위쪽 바의 단추, 전체화면의 게임 첫 화면 → 창에서 가입 요청
(빈칸·겹치는 아이디 알림) → 단추가 '로그인'으로 → 허락 전에는 안내 → 허락하면 로그인해서 원래 화면으로, 하던 판과 못 보낸 결과까지 계정으로.
창에 글을 쓰는 동안 뒤의 게임이 움직이지 않음, 게임이 켜지지 않은 회원, 어두운 화면, 낮은 화면.
    python tests/e2e_games_join.py [place|type|flow|rest …]   (이름을 주면 그 부분만. 서로 상관없어 따로 돌려도 됨)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import json, tempfile, threading, time, socket
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
import storage, web_server, guests, accounts, kkachi, blackbell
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
OPEN = "!!document.querySelector('.join-sheet[open]')"
SHOWN = OPEN + " && !document.querySelector('.join-sheet').getAnimations({subtree: true}).length"
TITLE = "document.getElementById('join-title').textContent"
ERROR = "([...document.querySelectorAll('.join-error')].find(e => e.offsetHeight) || {textContent: ''}).textContent"
post = """const [url, body] = arguments; window.DONE = 0; fetch(url, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)}).then(r => window.DONE = r.status)"""
LIST = "document.getElementById('hole-status').textContent.includes('딸기부터')"
shots = common.shot_dir('games_join')
ONLY = set(sys.argv[1:])
part = lambda name: not ONLY or name in ONLY
T0 = time.time()
done = lambda name: print(f'{name} OK ({time.time() - T0:.0f}초)', flush=True)
shot = lambda name: d.save_screenshot(os.path.join(shots, name + '.png'))


def wait(cond, sec=20):
    end = time.time() + sec
    while time.time() < end:
        try:
            if js('return ' + cond):
                return
        except Exception:
            pass      # 화면이 넘어가는 중
        time.sleep(.05)
    raise AssertionError(f'기다려도 안 됨: {cond} · {js("return [location.pathname, document.documentElement.className, document.body.innerText.slice(0, 200)]")}')


def middle(sel):
    return js("""const e = [...document.querySelectorAll(arguments[0])].find(e => e.offsetHeight); e.scrollIntoView({block: 'nearest'}); const r = e.getBoundingClientRect(), x = r.x + r.width / 2, y = r.y + r.height / 2;
        return [x, y, e.contains(document.elementFromPoint(x, y))]""", sel)


def click(sel):
    x, y, top = middle(sel)
    assert top, f'{sel}: 다른 것에 가려 누를 수 없음'
    for kind in ('mousePressed', 'mouseReleased'):
        cdp('Input.dispatchMouseEvent', {'type': kind, 'x': x, 'y': y, 'button': 'left', 'clickCount': 1})


def tap(sel):
    x, y, top = middle(sel)
    assert top, f'{sel}: 다른 것에 가려 누를 수 없음'
    cdp('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': x, 'y': y}]})
    cdp('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})


def phone(w=390, h=844):
    cdp('Emulation.setDeviceMetricsOverride', {'width': w, 'height': h, 'deviceScaleFactor': 1, 'mobile': True})
    cdp('Emulation.setTouchEmulationEnabled', {'enabled': True, 'maxTouchPoints': 5})


def desk():
    cdp('Emulation.setDeviceMetricsOverride', {'width': 1280, 'height': 900, 'deviceScaleFactor': 1, 'mobile': False})
    cdp('Emulation.setTouchEmulationEnabled', {'enabled': False})


def write(**values):
    for name, value in values.items():
        box = d.find_element('css selector', f'.join-sheet [name="{name.replace("_", "-")}"]')
        box.clear()
        box.send_keys(value)


def go():
    js("[...document.querySelectorAll('.join-sheet .join-go')].find(b => b.offsetHeight).click()")


def new_guest():
    d.get(BASE + '/tokens.css')
    d.delete_all_cookies()
    js('localStorage.clear()')


def person(login_id):
    return next(p for k in ('pending', 'members') for p in accounts.people()[k] if p['login_id'] == login_id)


try:
    link = {g: f"{BASE}/play/{g}/{v['key']}" for g, v in guests.links().items()}
    home = link['all'][len(BASE):] + '/'

    if part('place'):
        # ---- 단추 자리: 목록은 위쪽 바와 안내 상자, 게임은 위쪽 바와 전체화면의 첫 화면. 좁은 휴대폰에서도 넘치거나 제목이 잘리지 않음
        for w, h in ((360, 740), (390, 844), (1280, 900)):
            phone(w, h) if w < 1000 else desk()
            d.get(link['all'])
            wait(LIST)
            r = js("return [...document.querySelectorAll('.join-btn')].map(b => { const r = b.getBoundingClientRect(); return [b.textContent, r.left, r.right, r.height] })")
            assert len(r) == 2 and all(x[0] == '회원가입' and x[1] >= 0 and x[2] <= w and x[3] >= 36 for x in r) and js('return document.documentElement.scrollWidth <= innerWidth'), (w, r)
            assert js("const h = document.querySelector('.site-top h1'); return h.scrollWidth <= h.clientWidth") and '손님으로 하는 중' in js('return document.body.innerText')
            assert js("return document.querySelector('.join-band').getBoundingClientRect().bottom <= document.getElementById('games-tools').getBoundingClientRect().top")
            shot(f'list-{w}')
        for g in READY:
            phone(360, 740)
            d.get(link['all'] + f'/{g}/')
            wait(READY[g])
            assert js("const h = document.querySelector('.site-top h1, .site-top-brand p') || document.querySelector('.site-top-brand'); return h.scrollWidth <= h.clientWidth"), f'{g}: 제목이 잘림'
            tap('.site-top .join-btn')
            wait(SHOWN)
            assert js(f'return {TITLE}') == '게임 회원가입' and not js('return document.fullscreenElement'), g
            assert js("return ledgerBack()") is True and not js('return ' + OPEN), g      # 뒤로가기는 창부터 닫음
            js("document.documentElement.classList.add('in-app'); dispatchEvent(new Event('resize'))")
            assert js("return [...document.querySelectorAll('.join-open')].filter(b => b.offsetHeight).length") == 0, g      # 전체 주소로 왔으면 '‹ 게임'만
            d.get(link[g])
            wait(READY[g])
            js("document.documentElement.classList.add('in-app'); dispatchEvent(new Event('resize'))")
            time.sleep(.3)
            r = js("return [...document.querySelectorAll('.join-open')].filter(b => b.offsetHeight).map(b => { const r = b.getBoundingClientRect(); return [b.textContent, r.left, r.top, r.right, r.height, getComputedStyle(b).backgroundColor] })")
            assert len(r) == 1 and r[0][0] == '회원가입' and r[0][1] >= 0 and r[0][2] >= 0 and r[0][1] < 60 and r[0][3] < 200 and r[0][4] >= 32 and r[0][5] == 'rgb(255, 212, 59)', (g, r)
            shot(f'full-{g}')
            js("document.querySelector('.join-open:not(.join-btn)').focus()")
            ActionChains(d).send_keys(Keys.ENTER).perform()      # 자판으로도
            wait(SHOWN)
            js('ledgerBack()')
            tap('.join-open:not(.join-btn)')
            wait(SHOWN)
            assert js('return ' + READY[g]), g
            box = js("const r = document.querySelector('.join-sheet').getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom, document.documentElement.scrollWidth]")
            assert box[0] >= 0 and box[1] >= 0 and box[2] <= 360 and box[3] <= 740 and box[4] <= 360, (g, box)
            if g == 'kkachi':
                shot('form-360')
        done('PLACE')

    if part('type'):
        # ---- 창에 글을 쓰는 동안 뒤의 게임이 시작되거나 글쇠를 가로채지 않음 (PC)
        desk()
        for g in READY:
            d.get(link[g])
            wait(READY[g])
            click('.site-top .join-btn')
            wait(SHOWN)
            assert js('return document.activeElement.name') == 'new-id', g
            ActionChains(d).send_keys('was d1 jkm').perform()
            assert js("return document.activeElement.value") == 'was d1 jkm' and js('return ' + READY[g]) and js('return ' + OPEN), g
            # 적던 것이 있으면 창 밖을 눌러도 그대로, Esc나 엑스로 닫음
            for kind in ('mousePressed', 'mouseReleased'):
                cdp('Input.dispatchMouseEvent', {'type': kind, 'x': 30, 'y': 500, 'button': 'left', 'clickCount': 1})
            assert js('return ' + OPEN), g
            ActionChains(d).send_keys(Keys.ESCAPE).perform()
            wait('!' + OPEN)
            assert js('return ' + READY[g]), g
        done('TYPE')

    if part('flow'):
        # ---- 가입 요청: 빈칸과 겹치는 아이디를 알리고, 보내면 단추가 '로그인'으로
        accounts.signup('mom1', '엄마', 'pw123456')
        mom = person('mom1')['id']
        accounts.approve(mom)
        accounts.set_features(mom, ['yeye', 'games'])
        new_guest()
        phone()
        d.get(link['all'])
        wait(LIST)
        tap('.join-band .join-btn')
        wait(SHOWN)
        go()
        assert '4~20자' in js('return ' + ERROR)
        write(new_id='Mom1')
        js("document.querySelector('[name=new-id]').blur()")
        wait("document.querySelector('[data-part=id-note]').textContent.includes('이미 쓰고')")
        write(new_id='minsu07', new_name='민수', new_pw='pw123456', new_pw2='pw12345')
        wait("document.querySelector('[data-part=id-note]').textContent.includes('쓸 수 있는')")
        go()
        assert '확인이 맞지 않아요' in js('return ' + ERROR)
        shot('form-error')
        write(new_pw2='pw123456', new_name='엄마')
        go()
        wait(ERROR + ".includes('이미 있는 이름')")
        write(new_name='민수', new_note='옆집이에요')
        go()
        wait(TITLE + " === '가입 요청을 보냈어요'")
        assert 'minsu07' in js("return document.querySelector('.join-say').textContent")
        shot('done')
        p = person('minsu07')
        assert p['signup'] == {'key': 'games', 'label': '게임'} and p['note'] == '옆집이에요' and p['features'] == []
        go()
        wait('!' + OPEN)
        text = js('return document.body.innerText')
        assert js("return [...document.querySelectorAll('.join-open')].map(b => b.textContent)") == ['로그인', '로그인'] and '가입 요청을 보냈어요' in text and 'minsu07' in text and '가족' not in text, text
        done('SIGNUP')

        # ---- 허락을 기다리는 동안 손님으로 계속 함: 끝낸 판, 하던 판, 아직 못 보낸 결과
        END = {'made': [0, 8, 6, 4, 3, 3, 1, 0, 0, 0, 0], 'punch': 0, 'bonus': 30, 'long': 3, 'big': 6, 'drops': 40, 'secs': 95, 'jar': [[8, 196, 448, -2.6]]}
        RUN = {'v': 1, 'seed': 7, 't': 41.5, 'score': 1240, 'big': 6, 'now': 2, 'next': 0, 'f': [[7, 63.2, 457.9, -1.41, 0, 0, 0, 0]]}
        d.get(link['kkachi'])
        wait(READY['kkachi'])
        for body in ({'action': 'finish', 'run': 'run-guest1', 'result': END}, {'action': 'save', 'run': 'run-guest2', 'seq': 3, 'data': RUN}):
            js(post, '/api/games/kkachi', body)
            wait('window.DONE === 200')
        js(post, '/api/games/hole', {'action': 'finish', 'run': 'run-guest4', 'result': {'stage': 0, 'score': 9000, 'stars': 2, 'eaten': 90, 'secs': 120}})
        wait('window.DONE === 200')
        guest = js("return fetch('/api/games/kkachi').then(r => r.json()).then(s => s.me)")
        assert guest > guests.FIRST_ID
        # 연결이 끊긴 사이의 것이 이 기기에만 남아 있음
        js("""localStorage.setItem('kkachi-unsent', JSON.stringify([{who: arguments[0], id: 'run-guest3', result: arguments[1]}, {who: 999, id: 'run-other1', result: arguments[1]}]));
            localStorage.setItem('kkachi-run', JSON.stringify({who: arguments[0], id: 'run-guest2', seq: 9, data: {...arguments[2], score: 1300}}))""", guest, END, RUN)
        d.get(link['all'])
        wait("document.getElementById('kkachi-status').textContent.includes('담던 병')")
        tap('.site-top .join-btn')
        wait(SHOWN)
        assert js(f'return {TITLE}') == '로그인' and js("return document.querySelector('[name=my-id]').value") == 'minsu07'
        write(my_pw='wrong-one')
        go()
        wait(ERROR + ".includes('맞지 않아요')")
        write(my_pw='pw123456')
        go()
        wait(ERROR + ".includes('아직 관리자가 허락하지 않았어요')")
        shot('login-wait')
        js("document.querySelector('.join-sheet [data-join=signup]').click()")
        assert js(f'return {TITLE}') == '게임 회원가입' and not js('return ' + ERROR)
        js("[...document.querySelectorAll('.join-sheet [data-join=login]')][0].click()")
        done('WAIT')

        # ---- 허락 → 로그인: 가족이 보는 원래 화면으로 가고, 기록이 모두 계정에 있음
        accounts.approve(p['id'])
        write(my_id='minsu07', my_pw='pw123456')
        go()
        wait("location.pathname === '/games/' && !!document.getElementById('order-btn').offsetHeight")
        own = js("return [JSON.parse(localStorage.getItem('kkachi-unsent')).map(x => x.who), JSON.parse(localStorage.getItem('kkachi-run')).who, localStorage.getItem('games-asked')]")
        assert own == [[p['id'], 999], p['id'], None], own
        wait("document.getElementById('kkachi-records').textContent.includes('최고')")
        assert '회원가입' not in js('return document.body.innerText') and js("return document.querySelectorAll('.join-open').length") == 0
        s = kkachi.state(p['id'])
        assert s['plays'] == 1 and s['run']['id'] == 'run-guest2' and s['run']['seq'] == 3 and guests.counts()['kkachi']['guests'] == guests.counts()['hole']['guests'] == 0
        d.get(BASE + '/games/kkachi/')
        wait(READY['kkachi'])
        end = time.time() + 10
        while time.time() < end and kkachi.state(p['id'])['plays'] < 2:
            time.sleep(.1)
        s = kkachi.state(p['id'])
        assert s['plays'] == 2 and s['run']['seq'] == 9 and s['run']['data']['score'] == 1300, s      # 못 보낸 결과와 더 새로운 사본까지
        assert js("return JSON.parse(localStorage.getItem('kkachi-unsent')).map(x => x.id)") == ['run-other1']      # 다른 가족의 것은 그대로 둠
        shot('member-kkachi')
        # 손님 주소를 다시 열어도 원래 화면으로
        d.get(link['kkachi'])
        assert js('return location.pathname') == '/games/kkachi/'
        done('MOVE')

    if part('rest'):
        # ---- 검은 종: 서버에 아직 못 올린 만큼도 이어짐. 사이트의 로그인 창(/board/)으로 들어와도 같음
        KNIGHT = {'v': 1, 'at': 'town', 'run': None, 'h': {'lv': 3, 'xp': 5, 'gold': 70, 'rank': [2, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0], 'gear': {'weapon': [0, 5, 0, 1, 100, 0, 0, 0]}, 'bag': [], 'stash': [], 'shop': [], 'far': 1, 'flask': 0, 'tips': {}, 'kills': 9, 'wins': 0}}
        accounts.signup('jisu08', '지수', 'pw123456', page='/games/')
        jisu = person('jisu08')['id']
        accounts.approve(jisu)
        new_guest()
        desk()
        d.get(link['blackbell'])
        wait(READY['blackbell'])
        dev = js("return JSON.parse(localStorage.getItem('blackbell-dev'))")
        js(post, '/api/games/blackbell', {'action': 'save', 'dev': dev, 'seq': 4, 'was': 0, 'data': KNIGHT})
        wait('window.DONE === 200')
        guest = js("return fetch('/api/games/blackbell').then(r => r.json()).then(s => s.me)")
        d.get(BASE + '/board/?next=/games/')
        js("localStorage.setItem('blackbell-v1', JSON.stringify({me: arguments[0], seq: 6, sent: 4, by: 'x', data: {...arguments[1], h: {...arguments[1].h, gold: 95}}}))", guest, KNIGHT)
        wait("!!document.getElementById('board-gate-id').offsetHeight")
        d.find_element('id', 'board-gate-id').send_keys('jisu08')
        d.find_element('id', 'board-gate-pwd').send_keys('pw123456')
        js("document.getElementById('board-gate-form').requestSubmit()")
        wait("location.pathname === '/games/'")
        assert blackbell.state(jisu)['data']['h']['gold'] == 70 and js("return JSON.parse(localStorage.getItem('blackbell-v1')).me") == jisu
        d.get(BASE + '/games/blackbell/')
        wait(READY['blackbell'])
        end = time.time() + 10
        while time.time() < end and blackbell.state(jisu)['data']['h']['gold'] != 95:
            time.sleep(.1)
        assert blackbell.state(jisu)['data']['h']['gold'] == 95
        done('KNIGHT')

        # ---- 게임이 켜지지 않은 회원: 로그인은 되지만 손님으로 계속 하고, 다시 열면 회원가입 단추가 없음
        accounts.signup('friend1', '친구', 'pw123456')
        accounts.approve(person('friend1')['id'])
        new_guest()
        cdp('Emulation.setEmulatedMedia', {'features': [{'name': 'prefers-color-scheme', 'value': 'dark'}]})
        d.get(link['all'])
        js("localStorage.setItem('theme', 'dark')")
        d.get(link['all'])
        wait(LIST)
        js("siteNav.setTheme('dark')")
        shot('dark-list')
        click('.site-top .join-btn')
        wait(SHOWN)
        shot('dark-form')
        js("document.querySelector('.join-sheet [data-join=login]').click()")
        write(my_id='friend1', my_pw='pw123456')
        go()
        wait(TITLE + " === '아직 게임을 쓸 수 없어요'")
        go()
        wait("document.querySelectorAll('.join-open').length === 0 && " + LIST)
        assert js('return location.pathname + location.search').startswith(home.rstrip('/')) and js('return GUEST')
        done('FRIEND')

        # ---- 낮은 화면(휴대폰을 눕힘): 창 안에서 밀어 맨 아래 단추까지 닿음
        new_guest()
        phone(740, 360)
        d.get(link['hole'])
        wait(READY['hole'])
        tap('.site-top .join-btn')
        wait(SHOWN)
        r = js("const s = document.querySelector('.join-sheet'), r = s.getBoundingClientRect(); return [r.top, r.bottom, s.scrollHeight > s.clientHeight]")
        assert r[0] >= 0 and r[1] <= 360 and r[2], r
        assert middle('.join-sheet form:not([hidden]) .join-go')[2]
        shot('low')
        # 연결이 끊겼을 때
        js("window.fetch = () => Promise.reject(new Error('끊김'))")
        write(new_id='lowly01', new_name='낮이', new_pw='pw123456', new_pw2='pw123456')
        go()
        wait(ERROR + ".includes('연결하지 못했어요')")
        assert js("return ![...document.querySelectorAll('.join-go')].some(b => b.disabled)")
    # 401·403은 비밀번호를 틀리거나 허락을 기다린 것
    bad = [l for l in d.get_log('browser') if l['level'] == 'SEVERE' and not any(x in l['message'] for x in ('/api/board/session', 'favicon.ico'))]
    assert not bad, bad[:3]
    print('OK')
finally:
    d.quit()
    srv.shutdown()
