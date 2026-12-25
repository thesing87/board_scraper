"""게임 '꿀꺽 구멍'(/games/hole/) 화면: 게임 목록에서 열기 → 손가락으로 끌어 삼키고 점수와 경험치가 오름 → 멈춤 → 시간이 다 되면 결과, 계정에 남고 다음 판으로 → 가족 순위
→ 연결이 끊겼을 때 → 앱의 뒤로가기·탭 옮기기 → PC 자판 → 화면 크기마다 넘치거나 겹치지 않음 → 네 판의 총점과 물건 수가 서버와 같고, 저절로 노는 손이 목표를 채움 → 한 장면을 그리는 시간
나눠 돌리려면 python tests/e2e_hole.py play (끊김·앱·자판까지) · look (화면 크기) · stages (네 판)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import tempfile, threading, time, socket
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, accounts, hole
from selenium.webdriver import Chrome, ActionChains
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.chrome.options import Options

storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
threading.Thread(target=web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer).serve_forever, daemon=True).start()
person = lambda login_id: accounts.user_for_token(common.member_login(login_id=login_id, features=['yeye', 'games']))['id']
hole.finish(person('mama1'), 'run-mom-1', {'stage': 0, 'score': 9000, 'stars': 2, 'eaten': 120, 'secs': 120})

o = Options()
for a in ['--headless=new', '--window-size=390,844', '--mute-audio', '--screen-info={1600x1200}', '--use-angle=d3d11', '--enable-gpu', '--ignore-gpu-blocklist', '--disable-direct-composition']:
    o.add_argument(a)
o.set_capability('goog:loggingPrefs', {'browser': 'ALL'})
d = Chrome(options=o)
me = accounts.user_for_token(common.member_login(d, BASE, 'namu1', ['yeye', 'games']))['id']
js, cdp = d.execute_script, d.execute_cdp_cmd
started = time.time()
READY = "!!window.hole && hole.S.mode === 'title' && document.body.classList.contains('ready') && !document.querySelector('.stage.wait')"
SHOTS = common.shot_dir('hole')
shot = lambda name: d.save_screenshot(os.path.join(SHOTS, name + '.png'))


def wait(cond, sec=10):
    end = time.time() + sec
    while time.time() < end:
        if js('return ' + cond):
            return
        time.sleep(.03)
    raise AssertionError(f'기다려도 안 됨: {cond} · 지금 {js("return window.hole ? [hole.S.mode, hole.S.stage, hole.S.G.score] : location.href")}')


def touch(kind, *points):
    cdp('Input.dispatchTouchEvent', {'type': kind, 'touchPoints': [{'x': p[0], 'y': p[1], 'id': i} for i, p in enumerate(points)]})


def tap(sel):
    """그 단추를 화면에서 실제로 누름 (다른 것에 가려 있으면 눌리지 않음)"""
    p = js("const e = document.querySelector(arguments[0]); e.scrollIntoView({block: 'nearest'}); const r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]", sel)
    touch('touchStart', p); touch('touchEnd'); time.sleep(.08)


def load(path='/games/hole/', ready=READY):
    for _ in range(4):      # 크롬이 막 떴을 때 첫 연결이 끊겨 오류 화면이 뜨는 일이 가끔 있음
        d.get(BASE + path)
        if js('return location.protocol') == 'http:':
            break
        time.sleep(.5)
    wait(ready, 30)


def device(phone):
    cdp('Emulation.setTouchEmulationEnabled', {'enabled': phone, 'maxTouchPoints': 5})
    cdp('Emulation.setUserAgentOverride', {'userAgent': 'Mozilla/5.0 (%s) AppleWebKit/537.36 Chrome/159.0 Safari/537.36' % ('Linux; Android 15' if phone else 'Windows NT 10.0; Win64; x64')})


def calm():
    """화면의 오류. 소리 경고는 스크립트가 시작해서 나는 것"""
    bad = [l['message'][:200] for l in d.get_log('browser') if l['level'] == 'SEVERE' and 'AudioContext' not in l['message']]
    assert not bad, bad


def play():
    device(True)
    # ---- 게임 목록에서 열기
    load('/games/', "document.getElementById('hole-status').textContent.includes('거실에서 딸기부터')")
    assert js("const i = document.querySelector('#game-hole img'); i.scrollIntoView(); return i.complete")
    tap('#game-hole'); wait(READY, 30)
    assert js("return [...document.querySelectorAll('#stages b')].map(b => b.textContent)") == list(hole.STAGES)
    assert js("return document.querySelector('.stage').getBoundingClientRect().top === document.getElementById('site-top').offsetHeight")
    # ---- 시작: 손가락으로 끌면 구멍이 따라오고, 삼키면 점수와 경험치가 오름
    tap('#go'); wait("hole.S.mode === 'play'")
    assert js("return document.getElementById('site-top').offsetHeight === 0")
    js("hole.at(0, 2.6, 0)")
    x = js('return hole.S.G.x')
    touch('touchStart', (195, 600)); touch('touchMove', (240, 600)); touch('touchMove', (250, 600)); time.sleep(.35)
    assert js("return document.getElementById('knob').classList.contains('on')") and js('return hole.S.G.x') > x + .05
    touch('touchEnd'); time.sleep(.35)
    assert js("return !document.getElementById('knob').classList.contains('on') && Math.abs(hole.S.G.vx) < .05")
    js("const i = hole.S.items.find(i => i.k === 'berry' && i.y < .01); hole.at(i.x, i.z, 0)")
    wait('hole.S.G.eaten >= 1')
    time.sleep(.3)
    g = js("const g = hole.S.G; return [g.score, document.getElementById('xpT').textContent, document.getElementById('xpP').textContent, document.getElementById('xpN').textContent]")
    assert g[0] > 0 and g[1] == f'총 {g[0]:,}점' and g[2] != '0%' and '점' in g[3], g
    shot('1-play')
    # ---- 멈춤: 시간이 가지 않음
    tap('#hold'); wait("hole.S.mode === 'pause'")
    t = js('return hole.S.G.time'); time.sleep(.4)
    assert js('return hole.S.G.time') == t
    tap('#mute')
    assert js("return document.getElementById('mute').textContent") == '소리 켜기' and js("return JSON.parse(localStorage.getItem('hole-opt')).mute")
    tap('#mute'); tap('#back'); wait("hole.S.mode === 'play'"); time.sleep(.3)
    assert js('return hole.S.G.time') < t
    # ---- 시간이 다 되면 결과. 계정에 남고 순위가 나옴
    score = js('hole.S.G.time = .05; return hole.S.G.score')
    wait("hole.S.mode === 'done'"); wait("document.getElementById('place').textContent.includes('가족 2위')")
    s = hole.state(me)
    assert s['plays'] == [1, 0, 0, 0] and score <= s['week']['stages'][0][1]['score'] and js("return JSON.parse(localStorage.getItem('hole-unsent')).length") == 0, s
    assert js("return document.getElementById('next').textContent") == '다음 판: 부엌'
    shot('2-done')
    tap('#next'); wait("hole.S.mode === 'play' && hole.S.stage === 1", 30)
    # ---- 가족 순위
    tap('#hold'); tap('#quit'); wait(READY)
    assert hole.state(me)['plays'] == [1, 0, 0, 0]      # 그만둔 판은 남기지 않음
    tap('#rank'); wait("hole.S.mode === 'board' && document.querySelectorAll('#sheet li').length === 2")
    assert js("return [...document.querySelectorAll('#sheet li span')].map(e => e.textContent)")[1] == '나' and '9,000점' in js("return document.querySelector('#sheet li').textContent")
    tap('[data-tab="0"]'); assert '59%' in js("return document.querySelector('#sheet li').textContent"); shot('3-rank')
    tap('[data-tab="2"]'); assert '아직 기록이 없어요' in js("return document.getElementById('sheet').textContent")
    tap('[data-do=title]'); assert js('return hole.S.mode') == 'title'
    print(f'PLAY OK ({time.time() - started:.0f}초)')

    # ---- 연결이 끊김: 이 기기에 두었다가 다음에 열 때 올림. 같은 판은 한 번만
    js("window.realFetch = fetch; window.fetch = (u, o) => String(u).includes('/api/') ? Promise.reject(new TypeError('x')) : realFetch(u, o)")
    tap('#go'); wait("hole.S.mode === 'play'"); js('hole.S.G.time = .05'); wait("hole.S.mode === 'done'"); time.sleep(.3)
    assert js("return JSON.parse(localStorage.getItem('hole-unsent')).length") == 1 and hole.state(me)['plays'][1] == 0
    load(); wait("JSON.parse(localStorage.getItem('hole-unsent')).length === 0")
    assert hole.state(me)['plays'] == [1, 1, 0, 0] and js('return hole.S.stage') == 1      # 고른 판도 이 기기에 남음
    print('OFFLINE OK')

    # ---- 앱: 위쪽 바가 없고 '‹ 게임'이 보임. 뒤로가기는 한 겹씩, 다른 탭으로 옮기면 멈춤
    added = cdp('Page.addScriptToEvaluateOnNewDocument', {'source': "window.LedgerApp = {version: () => '1.74'}"})['identifier']
    load()
    assert js("return document.getElementById('site-top').offsetHeight === 0 && document.querySelector('.to-list').offsetHeight > 0 && window.appGesture() === ''")
    assert js('return window.ledgerBack()') is False
    tap('#rank'); assert js("return ledgerBack() && hole.S.mode") == 'title'
    tap('#go'); wait("hole.S.mode === 'play'")
    assert js("return ledgerBack() && hole.S.mode") == 'pause' and js("return ledgerBack() && hole.S.mode") == 'play'
    js('appTabHidden()'); assert js('return hole.S.mode') == 'pause'
    tap('#back'); t = js('return hole.S.G.time'); time.sleep(.4); assert js('return hole.S.mode') == 'play' and js('return hole.S.G.time') < t
    js('hole.S.G.time = .05'); wait("hole.S.mode === 'done'"); assert js("return ledgerBack() && hole.S.mode") == 'title'
    tap('.to-list'); wait("location.pathname === '/games/'"); wait("document.getElementById('hole-status').textContent.includes('부엌')")
    cdp('Page.removeScriptToEvaluateOnNewDocument', {'identifier': added})
    print('APP OK')

    # ---- PC: 방향키로 움직이고 Esc로 멈춤
    device(False); d.set_window_size(1280, 800); load(); d.find_element('css selector', '#go').click(); wait("hole.S.mode === 'play'")
    x = js('return hole.S.G.x'); ActionChains(d).key_down(Keys.ARROW_RIGHT).pause(.4).key_up(Keys.ARROW_RIGHT).perform()
    assert js('return hole.S.G.x') > x + .05
    ActionChains(d).send_keys(Keys.ESCAPE).perform(); assert js('return hole.S.mode') == 'pause'
    d.set_window_size(390, 844); calm()
    print(f'KEYS OK ({time.time() - started:.0f}초)')


# 보이는 글자와 단추가 화면 밖으로 나가거나 서로 겹치는지
CHECK = """const box = document.getElementById('stage').getBoundingClientRect(), out = [], see = [];
for (const e of document.querySelectorAll(arguments[0])) { const r = e.getBoundingClientRect(); if (!r.width || getComputedStyle(e).visibility === 'hidden') continue;
  if (r.left < box.left - 1 || r.right > box.right + 1 || r.top < box.top - 1 || r.bottom > box.bottom + 1) out.push('밖 ' + (e.id || e.className || e.textContent));
  if (e.scrollWidth > e.clientWidth + 2 && getComputedStyle(e).display !== 'inline') out.push('잘림 ' + (e.id || e.textContent)); see.push([e, r]); }
for (const [a, p] of see) for (const [b, q] of see) if (a !== b && !a.contains(b) && !b.contains(a) && a.compareDocumentPosition(b) & 4) { const w = Math.min(p.right, q.right) - Math.max(p.left, q.left), h = Math.min(p.bottom, q.bottom) - Math.max(p.top, q.top); if (w > 2 && h > 2) out.push('겹침 ' + (a.id || a.textContent) + ' · ' + (b.id || b.textContent)); }
return [see.length, out]"""


def look():
    n = 0
    for app in (False, True):
        added = app and cdp('Page.addScriptToEvaluateOnNewDocument', {'source': "window.LedgerApp = {version: () => '1.74'}"})['identifier']
        for w, h in ((320, 568), (360, 740), (412, 915), (844, 390), (768, 1024), (1280, 800)):
            d.set_window_size(w, h); device(w < 1000); load()
            def check(name, sel):
                nonlocal n
                count, out = js(CHECK, sel)
                shot(f'look-{"app" if app else "web"}-{w}-{name}')
                assert count and not out, (app, w, h, name, out)
                n += 1
            check('title', '#title h1, #lead, .to-list, .side > button, #title .card, #stages button, .two button, .how')
            js("document.getElementById('rank').click()"); time.sleep(.15); check('board', '#sheet, #sheet h2, .tabs button, #sheet ol, #sheet .go')
            js("document.querySelector('[data-do=title]').click(); hole.start(); hole.S.G.score = 14995; document.getElementById('xpT').textContent = '총 14,995점'; document.getElementById('say').className = ''"); time.sleep(.15)
            check('play', '#xp, #xp > *, #goals li, #time, #hold')
            js("hole.show('pause')"); check('pause', '#pause .box, #pause h2, #pause button')
            js("const i = hole.S; i.G.stars = 3; i.G.eaten = 213; i.G.big = i.items[0]; hole.show('play'); hole.finish()"); wait("document.getElementById('place').textContent"); check('done', '#done .box, #done h2, #stars, .score, .sum, #note, #place, #done button')
        if app:
            cdp('Page.removeScriptToEvaluateOnNewDocument', {'identifier': added})
    calm()
    print(f'LOOK OK ({n}장, {time.time() - started:.0f}초)')


def stages():
    device(True); load()
    for i, name in enumerate(hole.STAGES):
        js("window.OK = false; hole.load(arguments[0]).then(() => window.OK = true)", i); wait('window.OK', 30)
        got = js("const a = hole.S.items.filter(i => !i.guard); return [a.reduce((s, i) => s + i.pts, 0), a.length, a.every(i => i.pts % 5 === 0)]")
        assert got == [hole.TOTAL[i], hole.THINGS[i], True], (name, got, 'hole.py의 TOTAL·THINGS와 다름')
        r = js('return hole.sim(0)')
        assert r['pct'] >= 80 and len(r['goals']) >= 2, (name, r)
        print(f"  {name}: 저절로 {r['pct']}%, 목표 {len(r['goals'])}/3, 남은 물건 {r['left']}개")
    # 모두 삼키면 2분보다 일찍 끝나고, 걸린 시간이 남음
    js("hole.start(); hole.S.G.time = 60; hole.S.G.score = arguments[0]; hole.finish()", hole.TOTAL[3])
    assert js("return document.getElementById('pct').textContent + document.getElementById('head').textContent") == '100동네가 텅 비었어요'
    wait("JSON.parse(localStorage.getItem('hole-unsent')).length === 0")
    assert hole.state(me)['week']['stages'][3][0]['secs'] == 60 and hole.state(me)['best'][3] == 100
    # 네 배 느린 휴대폰에서도 한 장면이 늦지 않음
    js('hole.home()'); cdp('Emulation.setCPUThrottlingRate', {'rate': 4})
    fps = js("hole.start(); hole.S.G.time = 100; const f = []; let t0 = performance.now(); return new Promise(ok => { const go = t => { f.push(t); if (t - t0 < 4000) requestAnimationFrame(go); else ok((f.length - 1) / (t - f[0]) * 1000); }; requestAnimationFrame(go); })")
    cdp('Emulation.setCPUThrottlingRate', {'rate': 1})
    assert fps > 40, fps
    calm()
    print(f'STAGES OK (느린 기기 흉내 1초 {fps:.0f}장, {time.time() - started:.0f}초)')


try:
    for name in sys.argv[1:] or ('play', 'look', 'stages'):
        {'play': play, 'look': look, 'stages': stages}[name]()
    print('ALL OK')
finally:
    d.quit()
