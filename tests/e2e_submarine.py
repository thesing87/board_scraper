"""게임 '심해 잠수정'(/games/submarine/) 화면: 게임 목록에서 열기 → 손가락으로 몰고 음파 → 건지고 돌아와 결과 → 키우기·도감·순위·잠수정 → 구조되면 반만 → 바다 네 곳이 모두 그려지는지
→ 연결이 끊겼을 때 → 앱의 뒤로가기·탭 옮기기 → 화면 크기마다 넘치거나 가려지지 않음 → PC 자판 → 한 장면을 그리는 시간. 규칙과 난이도는 sim_submarine.py, 서버 저장은 test_games_submarine.py
둘로 나눠 동시에 돌리려면 python tests/e2e_submarine.py play (앱까지), python tests/e2e_submarine.py look (화면 크기부터)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import tempfile, threading, time, socket, json
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, accounts, submarine
from storage import _db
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
dived = lambda *items, sea=0, **k: {'sea': sea, 'sub': 'yellow', 'items': [[i, 50] for i in items], 'safe': True, 'met': False, 'depth': 30, 'secs': 70, **k}
submarine.finish(person('mama1'), 'run-mom-1', dived('chest', 'vase'))

o = Options()
for a in ['--headless=new', '--window-size=390,844', '--mute-audio', '--screen-info={1600x1200}', '--use-angle=d3d11', '--enable-gpu', '--ignore-gpu-blocklist', '--disable-direct-composition']:
    o.add_argument(a)
o.set_capability('goog:loggingPrefs', {'browser': 'ALL'})
d = Chrome(options=o)
me = accounts.user_for_token(common.member_login(d, BASE, 'namu1', ['yeye', 'games']))['id']
js, cdp = d.execute_script, d.execute_cdp_cmd
started = time.time()
READY = "!!window.submarine && !!submarine.S.sea && submarine.S.online && document.getElementById('app').classList.contains('ready')"


def wait(cond, sec=10):
    end = time.time() + sec
    while time.time() < end:
        if js('return ' + cond):
            return
        time.sleep(.03)
    raise AssertionError(f'기다려도 안 됨: {cond} · 지금 {js("return window.submarine ? [submarine.S.mode, submarine.S.page, submarine.S.here, submarine.S.air, submarine.S.online] : location.href")}')


def touch(kind, *points):
    cdp('Input.dispatchTouchEvent', {'type': kind, 'touchPoints': [{'x': p[0], 'y': p[1], 'id': i} for i, p in enumerate(points)]})


def tap(sel):
    """그 단추를 화면에서 실제로 누름 (다른 것에 가려 있으면 눌리지 않음)"""
    p = js("const e = document.querySelector(arguments[0]); e.scrollIntoView({block: 'nearest'}); const r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]", sel)
    touch('touchStart', p); touch('touchEnd'); time.sleep(.08)


def load(path, ready=READY):
    for _ in range(4):      # 크롬이 막 떴을 때 첫 연결이 끊겨 오류 화면이 뜨는 일이 가끔 있음
        d.get(BASE + path)
        if js('return location.protocol') == 'http:':
            break
        time.sleep(.5)
    wait(ready, 30)


def device(phone):
    cdp('Emulation.setTouchEmulationEnabled', {'enabled': phone, 'maxTouchPoints': 5})
    cdp('Emulation.setUserAgentOverride', {'userAgent': 'Mozilla/5.0 (%s) AppleWebKit/537.36 Chrome/159.0 Safari/537.36' % ('Linux; Android 15' if phone else 'Windows NT 10.0; Win64; x64')})


def screen(w, h, phone=True):
    device(phone); cdp('Emulation.setDeviceMetricsOverride', {'width': w, 'height': h, 'deviceScaleFactor': 2 if phone else 1, 'mobile': phone})


def step(name):
    bad = [e['message'] for e in d.get_log('browser') if e['level'] == 'SEVERE' and not any(k in e['message'] for k in ('favicon', 'ERR_INTERNET_DISCONNECTED', 'navigator.vibrate'))]
    assert not bad, (name, bad[:3])
    print(f'{time.time() - started:5.1f}s {name}', flush=True)


text = lambda sel: js("const e = document.querySelector(arguments[0]); return e ? e.innerText.replace(/\\s+/g, ' ').trim() : null", sel)
state = lambda: submarine.state(me)


def rich(coins, legends=0, **levels):
    with _db() as c, c:
        submarine._row(c, me)
        c.execute('UPDATE submarine_saves SET coins = ?, levels = ? WHERE user_id = ?', (coins, json.dumps(levels), me))
        for i in range(legends):
            c.execute("INSERT OR IGNORE INTO submarine_dives(user_id, run_id, pay, sea, depth, secs, safe, legend, sub, items, created_at) VALUES(?, ?, 10, ?, 50, 60, 1, 1, 'yellow', '[]', ?)", (me, f'run-fake-{i}', i, storage._now()))


# 잠수정을 물고기나 보물 바로 뒤에 데려다 놓음. 상어가 짐을 떨어뜨리지 않게 재워 둠
NEAR = "const S = submarine.S, o = S[arguments[0]].find(o => !o.gone && (!arguments[1] || o.k === arguments[1])), s = submarine.sub; if (!o) return; s.p.copy(o.p); s.p.z += 3; s.p.y += .6; s.yaw = 0; s.pitch = 0; s.v.set(0, 0, 0); for (const b of S.bigs) b.rest = 99"


def catch(what, k=None):
    """그것 곁에 붙어 건질 때까지 (물고기는 달아나므로 자꾸 다시 다가감)"""
    n, end = js('return submarine.S.bag.map(b => b[0])'), time.time() + 8
    while time.time() < end:
        js(NEAR, what, k); time.sleep(.2)
        if js('return submarine.S.bag.map(b => b[0])') != n:
            return
    raise AssertionError(('건지지 못함', what, k, n))


HOME = "submarine.sub.p.set(0, submarine.S.here ? -8 : -4, 1)"


def play():
    screen(390, 844)
    # 1) 게임 목록 → 게임
    load('/games/', "document.getElementById('submarine-status').textContent.includes('첫 잠수')")
    assert js("return document.querySelector('#game-submarine img').naturalWidth") == 640
    tap('#game-submarine'); wait("location.pathname === '/games/submarine/'"); wait(READY, 30)
    assert text('#purse') == '0' and '산호 바다' in text('#seas') and text('#go') == '잠수하기' and js("return document.querySelector('[data-sea=\"-1\"]').disabled")
    step('목록에서 열기')

    # 2) 손가락으로 몰기와 음파
    tap('#go'); wait("submarine.S.mode === 'play'")
    assert js("return document.documentElement.classList.contains('playing') && getComputedStyle(document.getElementById('site-top')).display === 'none'")
    a = js("return submarine.sub.p.toArray()")
    touch('touchStart', [195, 500]); touch('touchMove', [195, 530]); touch('touchMove', [215, 560]); time.sleep(.9)
    assert js("return document.getElementById('stick').classList.contains('on')"); touch('touchEnd')
    b = js("return submarine.sub.p.toArray()"); assert b[2] < a[2] - 1.5 and b[1] < a[1] - .3, (a, b)      # 앞으로, 아래로
    assert js('return submarine.S.ping') > 8
    touch('touchStart', [195, 500]); time.sleep(.05); touch('touchEnd'); time.sleep(.1)
    assert js('return submarine.S.ping') < 1 and js("return document.getElementById('sonar').classList.contains('wait')")
    step('손가락으로 몰고 음파')

    # 3) 건지기, 멈춤, 돌아와 결과
    catch('fish')
    catch('loot', 'vase')
    tap('[data-do=pause]'); assert text('#page h2') == '잠깐 멈췄어요'; air = js('return submarine.S.air'); time.sleep(.4); assert js('return submarine.S.air') == air
    tap('[data-do=resume]'); wait("submarine.S.mode === 'play'"); assert js("return submarine.S.left")
    js(HOME); wait("submarine.S.mode === 'over' && submarine.S.page === 'done'")
    got = js('return submarine.S.bag'); wait("JSON.parse(localStorage.getItem('submarine-unsent')).length === 0")
    pay = sum(submarine.PAY[0][k] for k, _ in got); s = state()
    assert text('#page h2') == '무사히 돌아왔어요' and s['coins'] == pay and s['dives'] == 1 and str(pay) in text('.sum') and '처음' in text('.haul')
    step('건지고 돌아와 결과')

    # 4) 키우기, 도감, 순위, 잠수정
    rich(5500, hull=0); js('return submarine.refresh()'); wait('submarine.S.me.coins === 5500'); tap('.stay [data-open=shop]')
    assert not js("return document.querySelector('[data-up=air]').disabled") and '90' in text('[data-up=air]')
    tap('[data-up=air]'); wait('submarine.S.me.levels.air === 1'); assert state()['coins'] == 5410 and '84초 → 93초' in text('[data-up=air]')
    for i in range(3): js("document.querySelector('[data-up=hull]').click()"); wait(f'submarine.S.me.levels.hull === {min(i + 1, 2)}') if i < 2 else None
    assert js("return document.querySelector('[data-up=hull]').disabled") and '다음 바다' in text('[data-up=hull]')
    tap('.stay [data-do=port]'); wait("submarine.S.mode === 'port'"); tap('.tools [data-open=book]')
    assert len(js("return [...document.querySelectorAll('.book li')].map(e => e.innerText)")) == 7 and '옛 항아리' in text('.book') and '아직 몰라요' in text('.book')
    tap('.stay [data-do=port]'); tap('.tools [data-open=rank]'); wait("document.querySelectorAll('.board li').length === 2")
    assert js("return document.querySelectorAll('.board .me').length") == 1 and '125' in text('.board')
    tap('.stay [data-do=port]'); tap('.tools [data-open=subs]'); assert text('.fleet').count('타는 중') == 1 and '가라앉은 도시가 열리면' in text('.fleet')
    tap('.stay [data-do=port]'); step('키우기·도감·순위·잠수정')

    # 5) 산소가 떨어지면 짐의 반만. 짐칸이 가득 차면 더 값진 것만 바꿔 담음
    tap('#go'); wait("submarine.S.mode === 'play'")
    while js('return submarine.S.bag.length') < 6: catch('fish', 'clown')
    catch('loot', 'chest'); bag = js('return submarine.S.bag')
    assert len(bag) == 6 and bag[-1][0] == 'chest', bag
    js("submarine.air = .2"); wait("submarine.S.page === 'done'"); assert '구조' in text('#page h2') and '짐 3개를' in text('#page')
    wait("JSON.parse(localStorage.getItem('submarine-unsent')).length === 0"); assert state()['dives'] == 2
    step('바꿔 담기와 구조')

    # 6) 전설의 보물을 가져오면 다음 바다가 열림. 네 바다가 모두 그려짐
    rich(9999, hull=8, air=4, bag=4, engine=3); js('return submarine.refresh()'); wait('submarine.S.me.levels.hull === 8'); tap('.stay [data-do=dive]'); wait("submarine.S.mode === 'play'")
    catch('loot', 'mask'); time.sleep(.3); js(HOME); wait("submarine.S.page === 'done'")
    assert text('#page h2') == '황금 가면을 건졌어요!' and '가라앉은 도시가 열렸어요' in text('.news'); wait("JSON.parse(localStorage.getItem('submarine-unsent')).length === 0"); assert state()['seas'] == 2
    tap('.stay [data-do=port]'); wait('submarine.S.sea.index === 1', 20); assert '가라앉은 도시' in text('#seas')
    rich(99999, legends=3, hull=8, air=4, bag=4, engine=3); js('return submarine.refresh()'); wait('submarine.S.me.seas === 4')
    for i in (2, 3):
        tap(f'[data-sea="{i}"]'); wait(f'submarine.S.sea.index === {i}', 20); time.sleep(.3)
        tap('#go'); wait("submarine.S.mode === 'play'"); time.sleep(.5); n = js('return submarine.VIEW.gl.info.render.calls'); assert n > 25, n
        tap('[data-do=pause]'); tap('[data-do=giveup]'); wait("submarine.S.page === 'done'"); tap('.stay [data-do=port]')
    tap('.tools [data-open=subs]'); tap('[data-sub=manta]'); wait("submarine.S.me.sub === 'manta'"); wait("submarine.VIEW.view.subKey === 'manta'"); assert js("return submarine.stat('bag')") == submarine.BAG[4] - 1
    tap('.stay [data-do=port]'); step('다음 바다와 새 잠수정')

    # 7) 연결이 끊긴 채 끝난 잠수는 남겨 두었다가 보냄
    tap('#go'); wait("submarine.S.mode === 'play'"); before = state()
    catch('loot', 'chest4')
    cdp('Network.enable', {}); cdp('Network.emulateNetworkConditions', {'offline': True, 'latency': 0, 'downloadThroughput': 0, 'uploadThroughput': 0})
    js(HOME); wait("submarine.S.page === 'done'"); coins = js('return submarine.S.me.coins'); assert coins > before['coins'] and state()['coins'] == before['coins']
    tap('.stay [data-open=shop]'); tap('[data-up=air]'); wait("document.getElementById('toast').classList.contains('on')"); assert '연결' in text('#toast')
    cdp('Network.emulateNetworkConditions', {'offline': False, 'latency': 0, 'downloadThroughput': -1, 'uploadThroughput': -1})
    d.refresh(); wait(READY, 30); wait("JSON.parse(localStorage.getItem('submarine-unsent')).length === 0"); assert state()['coins'] == coins and js('return submarine.S.me.coins') == coins
    step('연결이 끊겼을 때')

    # 8) YeYe홈 앱: 뒤로가기는 멈춤, 다른 탭으로 가면 멈춤
    cdp('Page.addScriptToEvaluateOnNewDocument', {'source': 'window.LedgerApp = {}'}); d.refresh(); wait(READY, 30)
    assert js("return document.querySelector('.to-list').offsetWidth") > 20 and js('return window.ledgerBack()') is False
    tap('#go'); wait("submarine.S.mode === 'play'"); assert js('return window.ledgerBack()') is True and js('return submarine.S.page') == 'pause'
    assert js('return window.ledgerBack()') is True and js('return submarine.S.mode') == 'play'
    js('window.appTabHidden()'); assert js('return submarine.S.page') == 'pause'; tap('[data-do=giveup]'); wait("submarine.S.page === 'done'"); assert js('return window.ledgerBack()') is True and js('return submarine.S.mode') == 'port'
    step('앱의 뒤로가기와 탭')


# 보이는 글자와 단추가 화면 밖으로 나가거나 서로 덮지 않는지
FITS = r"""
const bad = [], W = innerWidth, H = innerHeight, seen = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return r.width && r.height && s.visibility !== 'hidden' && s.opacity > .1 && !e.closest('[hidden]'); };
if (document.documentElement.scrollWidth > W) bad.push('가로로 넘침');
const pane = arguments[0] === 'play' ? '#hud' : arguments[0] === 'port' ? '#port' : '#page', roll = document.getElementById('over');
for (const e of document.querySelectorAll(`${pane} :is(button, h1, h2, p, b, span, li, a)`)) {
    if (!seen(e) || e.closest('.mark, #ring, #stick, #say')) continue; const r = e.getBoundingClientRect();
    if (r.left < -1 || r.right > W + 1) bad.push('옆으로 나감 ' + e.className + ' ' + e.textContent.slice(0, 20));
    if (pane !== '#page' && (r.top < -1 || r.bottom > H + 1)) bad.push('위아래로 나감 ' + e.className + ' ' + e.textContent.slice(0, 20));
    if (e.scrollWidth > e.clientWidth + 2 && getComputedStyle(e).display !== 'inline') bad.push('글자가 넘침 ' + e.className + ' ' + e.textContent.slice(0, 20));
}
const parts = pane === '#hud' ? ['.o2', '.to', '.round', '.depth', '#bag', '#sonar'] : pane === '#port' ? ['.name', '.side', '.desk'] : [];
parts.forEach((a, i) => parts.slice(i + 1).forEach(b => { const p = document.querySelector(pane + ' ' + a).getBoundingClientRect(), q = document.querySelector(pane + ' ' + b).getBoundingClientRect(); if (p.left < q.right - 1 && q.left < p.right - 1 && p.top < q.bottom - 1 && q.top < p.bottom - 1) bad.push(a + '와 ' + b + '가 겹침'); }));
for (const b of document.querySelectorAll(`${pane} button`)) { if (!seen(b)) continue; const r = b.getBoundingClientRect(); if (r.height < 40 || r.width < 40) bad.push('단추가 작음 ' + b.textContent.slice(0, 12) + Math.round(r.width) + '×' + Math.round(r.height)); }
return bad;
"""


def spots():
    """네 바다 × 잠수 60번: 보물마다 잠수정이 다가갈 수 있고(부딪히는 자리에 막히지 않고) 물고기와 보물이 모두 제자리를 찾음"""
    d.set_script_timeout(60)
    r = d.execute_async_script("""const done = arguments[0]; (async () => { const { makeSea } = await import('/submarine-sea.js'), out = {};
        for (let i = 0; i < 4; i++) { const S = makeSea(i); let shut = 0, stray = 0;
            for (let n = 1; n <= 60; n++) { const L = S.live(n);
                for (const o of L.loot) { let ok = 0; for (let a = 0; a < 12; a++) for (const h of [.8, 2.4]) { const p = { x: o.x + Math.cos(a / 12 * 6.283) * 3, y: o.y + h, z: o.z + Math.sin(a / 12 * 6.283) * 3 }; for (let k = 0; k < 4; k++) S.hit(p, 1.15); if (Math.hypot(p.x - o.x, p.y - o.y, p.z - o.z) < 4.4) ok++; } if (ok < 8) shut++; if (o.x === 0 && o.z === -20) stray++; }
                for (const f of L.fish) if (f.school.home.x === 0 && f.school.home.z === -20) stray++; }
            out[S.id] = [shut, stray]; }
        done(out); })().catch(e => done(String(e.stack)))""")
    assert r == {k: [0, 0] for k in ['reef', 'city', 'fire', 'bone']}, r
    step('보물 자리')


def look():
    rich(1234567, legends=4, hull=8, air=6, bag=6, engine=5)
    for i, k in enumerate(submarine.PAY):
        submarine.finish(me, f'run-look-{i}', dived(*k, sea=i, met=True, depth=submarine.BASE[i] + 60))
    submarine.choose(me, 'whale')
    for w, h in ((320, 568), (360, 780), (390, 844), (430, 932), (780, 360), (844, 390), (820, 1180), (1280, 800)):
        phone = w < 1000; screen(w, h, phone); load('/games/submarine/'); time.sleep(.3); bad = {'port': js(FITS, 'port')}
        js("submarine.dive()"); wait("submarine.S.mode === 'play'"); time.sleep(.25); bad['play'] = js(FITS, 'play')
        for page in ('pause', 'set', 'shop', 'subs', 'book', 'rank'):
            js('submarine.open(arguments[0])', page); time.sleep(.05); bad[page] = js(FITS, page)
        js("submarine.show('play'); submarine.end(true)"); time.sleep(.05); bad['done'] = js(FITS, 'done')
        assert not any(bad.values()), (w, h, {k: v[:4] for k, v in bad.items() if v})
    step('화면 크기 여덟 가지')

    # PC 자판
    screen(1280, 800, False); js("submarine.dive()"); wait("submarine.S.mode === 'play'"); a = js('return submarine.sub.p.toArray()')
    ActionChains(d).key_down(Keys.ARROW_DOWN).key_down(Keys.ARROW_RIGHT).pause(.7).key_up(Keys.ARROW_DOWN).key_up(Keys.ARROW_RIGHT).send_keys(' ').perform()
    b = js('return submarine.sub.p.toArray()'); assert b[1] < a[1] - .3 and js('return submarine.S.ping') < 2 and '스페이스' in text('#sonar')
    ActionChains(d).send_keys(Keys.ESCAPE).perform(); assert js('return submarine.S.page') == 'pause'; ActionChains(d).send_keys(Keys.ESCAPE).perform(); assert js('return submarine.S.mode') == 'play'
    step('PC 자판')

    # 한 장면을 그리는 시간: 휴대폰 크기에서 처리 속도를 4배 늦춰, 바다 네 곳
    screen(390, 844); fps = {}
    for i in range(4):
        load('/games/submarine/'); js('submarine.look(arguments[0])', i); wait(f'submarine.S.sea.index === {i}', 20); js('submarine.dive()'); wait("submarine.S.mode === 'play'"); js("submarine.keys.ArrowDown = 1"); time.sleep(.8); js("delete submarine.keys.ArrowDown; submarine.keys.ShiftLeft = 1")
        cdp('Emulation.setCPUThrottlingRate', {'rate': 4}); js('submarine.S.frames.length = 0'); time.sleep(3)
        fps[submarine.SEAS[i]] = js("const f = submarine.S.frames.slice(5); return [Math.round(1000 / (f.reduce((a, b) => a + b, 0) / f.length)), submarine.VIEW.gl.info.render.calls, submarine.VIEW.gl.info.render.triangles]"); cdp('Emulation.setCPUThrottlingRate', {'rate': 1}); js('delete submarine.keys.ShiftLeft')
    print('   1초에 그린 장수, 그리기 횟수, 삼각형:', fps); assert all(v[0] > 40 for v in fps.values()), fps
    step('그리는 시간')


try:
    what = sys.argv[1:] or ['play', 'look']
    if 'play' in what: play()
    if 'look' in what: look()
    if 'look' in what: spots()
    print('OK e2e_submarine', flush=True)
finally:
    d.quit()
os._exit(0)
