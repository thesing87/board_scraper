"""게임 '심해 잠수정'(/games/submarine/) 화면: 게임 목록에서 열기 → 두 손으로 몰고 음파, 건지기 도움 → 건지고 돌아와 결과 → 키우기·도감·순위·잠수정 → 구조되면 반만 → 바다 네 곳이 모두 그려지는지
→ 연결이 끊겼을 때 → 앱의 뒤로가기·탭 옮기기 → 화면 크기마다 넘치거나 가려지지 않음 → PC 자판 → 한 장면을 그리는 시간. 조종 방식 셋(끌어서 앞뒤, 끌어서 위아래, PC의 마우스로 가리키기)을 바꿔 가며. 규칙과 난이도는 sim_submarine.py, 서버 저장은 test_games_submarine.py
나눠 돌리려면 python tests/e2e_submarine.py play (앱까지) · look (화면 크기) · hands (끌어서 위아래) · keys (PC 자판, 그리는 시간) · mouse (PC에서 마우스로 가리키기) · spots (보물 자리). 메모리가 8GB인 PC에서는 한 번에 하나씩 (3D 크롬 둘이면 탭이 죽음)"""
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


def second_up(p):
    """둘째 손가락만 뗌 (touchEnd에는 뗀 손가락을 적음)"""
    cdp('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': [{'x': p[0], 'y': p[1], 'id': 1}]})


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

    # 2) 왼손으로 앞·뒤·돌기, 오른손으로 떠오르기·가라앉기·음파
    tap('#go'); wait("submarine.S.mode === 'play'")
    assert js("return document.documentElement.classList.contains('playing') && getComputedStyle(document.getElementById('site-top')).display === 'none'")
    a = js("return submarine.sub.p.toArray()")
    pos, spot = lambda: js("return submarine.sub.p.toArray()"), lambda sel: js("const r = document.querySelector(arguments[0]).getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]", sel)
    up, down, ping, pause = spot('#up'), spot('#down'), spot('#sonar'), spot('#hud [data-do=pause]')
    touch('touchStart', [100, 600]); touch('touchMove', [100, 560]); touch('touchMove', [100, 526]); time.sleep(.9)
    assert js("return document.getElementById('stick').classList.contains('on')"); b = pos(); assert b[2] < a[2] - 1.5 and abs(b[1] - a[1]) < .5, (a, b)      # 앞으로만
    touch('touchStart', [100, 526], down); time.sleep(.8); c = pos(); assert c[1] < b[1] - 1.2 and c[2] < b[2] - 1.5 and js("return document.getElementById('down').classList.contains('on')"), (b, c)      # 가면서 가라앉음
    touch('touchMove', [100, 526], up); time.sleep(.1); assert js("return submarine.pad.up && !submarine.pad.down")      # 떼지 않고 미끄러져 떠오르기로
    second_up(up); time.sleep(.05); assert js("return !submarine.pad.up && !submarine.pad.down") and js('return submarine.S.ping') > 8
    touch('touchStart', [100, 526], ping); time.sleep(.1); assert js('return submarine.S.ping') < 1; wait("document.getElementById('sonar').classList.contains('wait')", 2); second_up(ping)      # 몰면서 음파
    touch('touchStart', [100, 526], pause); second_up(pause); time.sleep(.1); assert js('return submarine.S.page') == 'pause'; touch('touchEnd')      # 몰면서 멈춤
    tap('[data-do=resume]'); wait("submarine.S.mode === 'play' && submarine.sub.v.length() < .6"); a = pos()
    touch('touchStart', [100, 526]); touch('touchMove', [100, 600]); time.sleep(.9); touch('touchEnd'); b = pos(); assert b[2] > a[2] + .8, (a, b)      # 뒤로
    js("submarine.S.bag.length = 0"); touch('touchStart', [100, 500]); time.sleep(.05); touch('touchEnd'); time.sleep(.1); assert js('return submarine.S.ping') > 1      # 화면을 톡 눌러서는 음파가 나가지 않음
    step('두 손으로 몰고 음파')

    # 건지기 도움: 끝까지 키운 엔진으로 보물마다 여덟 방향에서 조금 비껴 앞으로만 밀고 지나감. 도움을 켜면 훨씬 많이 건짐. 언덕은 저절로 넘어감
    r = js('''const G = submarine, s = G.sub, was = {...G.S.me.levels}, out = {}, dt = 1 / 60, {sin, cos, PI, max, hypot} = Math; let t = G.S.clock; Object.assign(G.S.me.levels, {engine: 5, hull: 2});
        const tick = () => { G.air = 70; for (const b of G.S.bigs) b.rest = 99; for (const j of G.S.jelly) j.hurt = 99; G.tick(dt, t += dt); }, floor = (x, z) => G.S.sea.floorAt(x, z), all = [...G.S.fish, ...G.S.loot];
        const put = (x, y, z, yaw) => { s.p.set(x, y, z); s.v.set(0, 0, 0); s.yaw = yaw; s.pitch = s.turn = s.go = 0; G.touch = {x: 0, y: -1}; };
        for (const on of [true, false]) { G.opt.help = on; let got = 0, n = 0; for (const o of G.S.loot) for (let a = 0; a < 8; a++) { const w = a * PI / 4, x = o.p.x + sin(w) * 14, z = o.p.z + cos(w) * 14; if (o.p.y < -60 || hypot(x, z) < 8) continue; G.S.bag.length = 0; for (const q of all) q.gone = q === o ? 0 : 1; put(x, max(floor(x, z) + 3, o.p.y + 1), z, w + (a % 2 ? .22 : -.22)); n++; for (let i = 0; i < 200 && !G.S.bag.length; i++) tick(); got += G.S.bag.length; } out[on ? '켬' : '끔'] = got / n; }
        G.opt.help = true; let scrape = 0; for (const q of all) q.gone = 1; for (let a = 0; a < 8; a++) { put(0, floor(0, -40) + 3, -40, a * PI / 4); for (let i = 0; i < 240; i++) { tick(); if (s.p.y - floor(s.p.x, s.p.z) < 1.2) scrape++; } }
        out.바닥에_끌림 = scrape / 1920; G.touch = null; Object.assign(G.S.me.levels, was); for (const q of all) q.gone = 0; G.S.bag.length = 0; G.air = 70; return out''')
    print('   건지기 도움:', r); assert r['켬'] > r['끔'] + .2 and r['바닥에_끌림'] < .05, r
    step('건지기 도움과 언덕')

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
const parts = pane === '#hud' ? ['.o2', '.to', '.round', '.depth', '#bag', '#pads'] : pane === '#port' ? ['.name', '.side', '.desk'] : [];
parts.forEach((a, i) => parts.slice(i + 1).forEach(b => { const p = document.querySelector(pane + ' ' + a).getBoundingClientRect(), q = document.querySelector(pane + ' ' + b).getBoundingClientRect(); if (p.left < q.right - 1 && q.left < p.right - 1 && p.top < q.bottom - 1 && q.top < p.bottom - 1) bad.push(a + '와 ' + b + '가 겹침'); }));
for (const b of document.querySelectorAll(`${pane} button`)) { if (!seen(b)) continue; const r = b.getBoundingClientRect(); if (r.height < 40 || r.width < 40) bad.push('단추가 작음 ' + b.textContent.slice(0, 12) + Math.round(r.width) + '×' + Math.round(r.height)); }
return bad;
"""


def spots():
    """네 바다 × 잠수 60번: 보물마다 잠수정이 다가갈 수 있고(부딪히는 자리에 막히지 않고) 물고기와 보물이 모두 제자리를 찾음"""
    load('/games/submarine/'); d.set_script_timeout(60)
    r = d.execute_async_script("""const done = arguments[0]; (async () => { const { makeSea } = await import('/submarine-sea.js'), out = {};
        for (let i = 0; i < 4; i++) { const S = makeSea(i); let shut = 0, stray = 0;
            for (let n = 1; n <= 60; n++) { const L = S.live(n);
                for (const o of L.loot) { let ok = 0; for (let a = 0; a < 12; a++) for (const h of [.8, 2.4]) { const p = { x: o.x + Math.cos(a / 12 * 6.283) * 3, y: o.y + h, z: o.z + Math.sin(a / 12 * 6.283) * 3 }; for (let k = 0; k < 4; k++) S.hit(p, 1.15); if (Math.hypot(p.x - o.x, p.y - o.y, p.z - o.z) < 4.4) ok++; } if (ok < 8) shut++; if (o.x === 0 && o.z === -20) stray++; }
                for (const f of L.fish) if (f.school.home.x === 0 && f.school.home.z === -20) stray++; }
            out[S.id] = [shut, stray]; }
        done(out); })().catch(e => done(String(e.stack)))""")
    assert r == {k: [0, 0] for k in ['reef', 'city', 'fire', 'bone']}, r
    step('보물 자리')


def hands():
    """끌어서 위아래: 기지에서 고르고, 왼손으로 끌어 떠오르기·가라앉기·돌기(끄는 만큼), 오른손으로 앞으로·뒤로·음파. 잠수하다가 멈춰서 바꿈"""
    screen(390, 844); load('/games/submarine/'); pos = lambda: js("return submarine.sub.p.toArray()")
    spot = lambda sel: js("const r = document.querySelector(arguments[0]).getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]", sel)
    on = lambda: js("return Object.keys(submarine.pad).filter(k => submarine.pad[k]).sort().join(' ')")
    seen = lambda sel: js("return document.querySelector(arguments[0]).getBoundingClientRect().width > 0", sel)
    still = lambda: (js("submarine.sub.p.set(0, -8, -20); submarine.sub.yaw = 0; submarine.sub.v.set(0, 0, 0); submarine.sub.go = submarine.sub.turn = 0; for (const o of [...submarine.S.fish, ...submarine.S.loot]) o.gone = 1; for (const b of submarine.S.bigs) b.rest = 99"), pos())[1]
    pull = lambda x, y: (touch('touchStart', [110, 600]), touch('touchMove', [110 + x * .5, 600 + y * .5]), touch('touchMove', [110 + x, 600 + y]))
    tap('[data-do=set]'); assert js("return document.querySelector('[data-drive-to=drag]').getAttribute('aria-pressed')") == 'true' and '위는 앞으로' in text('.how')      # 처음에는 예전 방식 그대로
    tap('[data-drive-to=rise]'); assert js("return document.querySelector('[data-drive-to=rise]').getAttribute('aria-pressed')") == 'true' and '위는 떠오르기' in text('.how') and js("return JSON.parse(localStorage.getItem('submarine-opt')).drive") == 'rise'
    js("localStorage.setItem('submarine-opt', JSON.stringify({...JSON.parse(localStorage.getItem('submarine-opt')), drive: 'keys'}))")      # 잠깐 있던 '방향키로 몰기'를 고른 기기는 새 방식으로
    load('/games/submarine/'); tap('#go'); wait("submarine.S.mode === 'play'"); assert seen('#fore') and seen('#aft') and not seen('#up') and not seen('#down') and '앞뒤로' in text('#say')

    fore, aft, ping = spot('#fore'), spot('#aft'), spot('#sonar')
    a = still(); touch('touchStart', fore); time.sleep(.8); b = pos(); assert on() == 'fore' and b[2] < a[2] - 1.5 and abs(b[1] - a[1]) < .6, (on(), a, b)      # 앞으로만
    touch('touchMove', aft); time.sleep(.05); assert on() == 'aft'; a = still(); time.sleep(.9); b = pos(); touch('touchEnd'); assert b[2] > a[2] + .8, (a, b)      # 떼지 않고 미끄러져 뒤로
    a = still(); pull(0, -74); time.sleep(.6); b = pos(); assert js("return document.getElementById('stick').classList.contains('on')") and b[1] > a[1] + 1 and abs(b[2] - a[2]) < .4 and abs(js('return submarine.sub.yaw')) < .05, (a, b)      # 제자리에서 떠오르기만
    full = b[1] - a[1]; touch('touchEnd'); a = still(); pull(0, -34); time.sleep(.6); b = pos(); touch('touchEnd'); assert .15 < b[1] - a[1] < full * .7, (full, a, b)      # 조금만 끌면 천천히
    a = still(); pull(0, 74); time.sleep(.6); b = pos(); touch('touchEnd'); assert b[1] < a[1] - 1, (a, b)      # 가라앉기
    a = still(); pull(-74, 0); time.sleep(.6); yaw, b = js('return submarine.sub.yaw'), pos(); touch('touchEnd'); assert yaw > .4 and max(abs(p - q) for p, q in zip(a, b)) < .4, (yaw, a, b)      # 제자리에서 돌기만
    a = still(); pull(52, -52); time.sleep(.05); touch('touchStart', [162, 548], fore); time.sleep(.7); b = pos(); yaw = js('return submarine.sub.yaw'); assert on() == 'fore' and yaw < -.15 and b[1] > a[1] + .4 and b[2] < a[2] - .8, (on(), yaw, a, b)      # 비스듬히 끌며 앞으로
    second_up(fore); time.sleep(.05); assert on() == ''; touch('touchStart', [162, 548], ping); time.sleep(.1); assert js('return submarine.S.ping') < 1; second_up(ping); touch('touchEnd')      # 끌면서 음파

    # 끝까지 끌었을 때와 조금 끌었을 때의 빠르기 [위로 m/초, 돌기]: 끌어서 위아래는 끝에서만 20% 더 빠름
    r = js('''const G = submarine, s = G.sub, was = G.opt.drive, out = {}; let t = G.S.clock;
        const run = (drive, x, y) => { G.opt.drive = drive; G.touch = {x, y: drive === 'rise' ? y : 0}; G.pad.up = drive === 'drag' && !!y; s.p.set(0, -12, -20); s.v.set(0, 0, 0); s.yaw = s.turn = s.go = 0; for (let i = 0; i < 80; i++) { G.air = 70; G.tick(1 / 60, t += 1 / 60); } return y ? s.v.y : abs(s.turn); }, {abs} = Math;
        for (const d of ['drag', 'rise']) out[d] = [run(d, 0, -1), run(d, -1, 0)]; out.조금 = [run('drag', -.3, 0), run('rise', -.3, 0)]; G.touch = null; G.pad.up = false; G.opt.drive = was; return out''')
    print('   빠르기:', r); assert all(abs(n / o - 1.2) < .02 for o, n in zip(r['drag'], r['rise'])) and abs(r['조금'][1] / r['조금'][0] - 1) < .05, r

    touch('touchStart', [162, 548]); p = spot('#hud [data-do=pause]'); touch('touchStart', [162, 548], p); second_up(p); time.sleep(.1); assert js('return submarine.S.page') == 'pause'; touch('touchEnd')
    tap('[data-drive-to=drag]'); tap('[data-do=resume]'); wait("submarine.S.mode === 'play'"); assert seen('#up') and not seen('#fore')      # 잠수하다가 바꿈
    a = still(); pull(0, -74); time.sleep(.8); b = pos(); touch('touchEnd'); assert b[2] < a[2] - 1.5 and abs(b[1] - a[1]) < .6, (a, b)
    js("submarine.open('pause')"); tap('[data-do=giveup]'); wait("submarine.S.page === 'done'"); step('끌어서 위아래와 방식 바꾸기')


def look():
    rich(1234567, legends=4, hull=8, air=6, bag=6, engine=5)
    for i, k in enumerate(submarine.PAY):
        submarine.finish(me, f'run-look-{i}', dived(*k, sea=i, met=True, depth=submarine.BASE[i] + 60))
    submarine.choose(me, 'whale')
    for w, h in ((320, 568), (360, 780), (390, 844), (430, 932), (780, 360), (844, 390), (820, 1180), (1280, 800)):
        phone = w < 1000; screen(w, h, phone); load('/games/submarine/'); time.sleep(.3); bad = {'port': js(FITS, 'port')}
        js("submarine.dive()"); wait("submarine.S.mode === 'play'"); time.sleep(.25); js("document.getElementById('stage').dataset.drive = 'drag'"); bad['play'] = js(FITS, 'play')      # PC의 마우스로 가리키기는 mouse()에서
        js("document.getElementById('stage').dataset.drive = 'rise'"); bad['play rise'] = js(FITS, 'play'); js("document.getElementById('stage').dataset.drive = 'drag'")
        for page in ('pause', 'set', 'shop', 'subs', 'book', 'rank'):
            js('submarine.open(arguments[0])', page); time.sleep(.05); bad[page] = js(FITS, page)
        js("submarine.show('play'); submarine.end(true)"); time.sleep(.05); bad['done'] = js(FITS, 'done')
        assert not any(bad.values()), (w, h, {k: v[:4] for k, v in bad.items() if v})
    step('화면 크기 여덟 가지')


PC = "const mm = matchMedia.bind(window); window.matchMedia = q => q === '(pointer: coarse)' ? {matches: false} : mm(q)"      # 터치 화면이 달린 PC에서 시험해도 마우스로 여기게


def mouse():
    """마우스로 가리키기: PC의 처음 값, 왼쪽 단추나 W로 커서 쪽으로, 떼면 멈춤, 오른쪽 단추 음파, 뒤로·위아래·돌기 자판이 먼저, 화살표만으로 몰기, 창 크기"""
    rich(500, hull=2, air=3, bag=2, engine=2); screen(1280, 800, False); mine = cdp('Page.addScriptToEvaluateOnNewDocument', {'source': PC})['identifier']
    move = lambda kind, x, y, button='none', buttons=0: cdp('Input.dispatchMouseEvent', {'type': 'mouse' + kind, 'x': x, 'y': y, 'button': button, 'buttons': buttons, 'clickCount': int(kind != 'Moved')})
    drive, seen = lambda: js('return submarine.opt.drive'), lambda sel: js('return document.querySelector(arguments[0]).getBoundingClientRect().width > 0', sel)
    now = lambda: js('const s = submarine.sub; return {x: s.p.x, y: s.p.y, z: s.p.z, yaw: s.yaw, v: s.v.length(), on: submarine.cur.on, line: document.getElementById("stick").classList.contains("on")}')

    # 처음 값: 전에 저장된 '끌어서 앞뒤'는 새 방식으로, '끌어서 위아래'는 그대로. 직접 고르면 그 뒤로는 지킴
    load('/games/submarine/')
    for was, then in (('drag', 'point'), ('rise', 'rise')):
        js("localStorage.removeItem('submarine-picked'); localStorage.setItem('submarine-opt', JSON.stringify({drive: arguments[0]}))", was); load('/games/submarine/'); assert drive() == then, (was, drive())
    js("submarine.open('set')"); assert js("return document.querySelectorAll('[data-drive-to]').length") == 3
    js("document.querySelector('[data-drive-to=drag]').click()"); load('/games/submarine/'); assert drive() == 'drag'
    js("submarine.open('set'); document.querySelector('[data-drive-to=point]').click()"); assert '커서 쪽으로' in text('.how') and '오른쪽 단추' in text('.how'); load('/games/submarine/'); assert drive() == 'point'

    js("submarine.dive()"); wait("submarine.S.mode === 'play' && submarine.S.frames.length > 20"); assert '마우스로 누르고 있으면' in text('#say') and seen('#up') and seen('#aft') and not seen('#fore'), text('#say')
    def still():
        js("const G = submarine, s = G.sub; for (const o of [...G.S.fish, ...G.S.loot]) o.gone = 1; for (const b of G.S.bigs) b.rest = 1e9; for (const j of G.S.jelly) j.hurt = 1e9; G.air = 90; s.p.set(0, -14, -30); s.v.set(0, 0, 0); s.yaw = s.turn = s.pitch = s.go = 0; G.camP.set(0, -11.5, -22.6); G.camL.set(0, -13.5, -37)"); time.sleep(.06); return now()
    def press(x, y, sec=.8):
        move('Moved', x, y); a = still(); move('Pressed', x, y, 'left', 1); time.sleep(sec); b = now(); move('Released', x, y, 'left'); return a, b
    a, b = press(640, 390); assert b['on'] and b['line'] and a['z'] - b['z'] > 2 and abs(b['y'] - a['y']) < .4 and abs(b['yaw']) < .03, (a, b)      # 가운데: 곧게
    time.sleep(1.2); c = now(); assert not c['on'] and not c['line'] and c['v'] < .8, c      # 떼면 멈춤
    a, b = press(640, 510); assert a['z'] - b['z'] > 2 and abs(b['y'] - a['y']) < .4 and abs(b['yaw']) < .03, (a, b)      # 잠수정 몸 위: 곧게
    a, far = press(1000, 250); assert far['yaw'] < -.4 and far['y'] > a['y'] + .8 and far['z'] < a['z'] - .8, (a, far)      # 오른쪽 위: 돌면서 떠오름
    a, b = press(740, 390); assert far['yaw'] * .7 < b['yaw'] < -.03, (far, b)      # 가운데에 가까우면 천천히 돎
    a, b = press(280, 640); assert b['yaw'] > .4 and b['y'] < a['y'] - .8, (a, b)      # 왼쪽 아래
    move('Moved', 1000, 250); a = still(); time.sleep(.5); b = now(); assert abs(b['yaw']) < .01 and b['v'] < .1, b      # 누르지 않으면 커서를 따라가지 않음

    # 누른 채 오른쪽 단추로 음파, 오른쪽 단추부터 눌러도 됨
    js('submarine.sonar()'); time.sleep(5.2); still(); move('Pressed', 640, 390, 'left', 1); time.sleep(.1); move('Pressed', 640, 390, 'right', 3); time.sleep(.1); assert js('return submarine.S.ping') < 1 and now()['on']
    move('Released', 640, 390, 'left', 2); time.sleep(.1); assert not now()['on']; move('Pressed', 640, 390, 'left', 3); time.sleep(.1); assert now()['on']; move('Released', 640, 390, 'right', 1); time.sleep(.1); assert now()['on']; move('Released', 640, 390, 'left'); time.sleep(.1); assert not now()['on']

    # 자판: W는 커서 쪽, 화살표는 커서와 상관없이, S·Q·A는 커서보다 먼저
    def hold(*ks, mouse_at=None, sec=.8):
        a = still(); [ActionChains(d, duration=0).key_down(k).perform() for k in ks]
        if mouse_at: move('Pressed', *mouse_at, 'left', 1)
        time.sleep(sec); b = now(); [ActionChains(d, duration=0).key_up(k).perform() for k in ks]
        if mouse_at: move('Released', *mouse_at, 'left')
        return a, b
    move('Moved', 1000, 250); a, b = hold('w'); assert b['on'] and b['yaw'] < -.4 and b['y'] > a['y'] + .8, (a, b)
    a, b = hold(Keys.ARROW_UP); assert not b['on'] and a['z'] - b['z'] > 2 and abs(b['yaw']) < .03 and abs(b['y'] - a['y']) < .4, (a, b)
    a, b = hold('s', mouse_at=(1000, 250)); assert not b['on'] and b['z'] > a['z'] + .8 and abs(b['yaw']) < .03, (a, b)
    a, b = hold('q', 'a', mouse_at=(1000, 250)); assert b['on'] and b['y'] < a['y'] - .8 and b['yaw'] > .4, (a, b)
    p = js("const r = document.getElementById('aft').getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]"); a, b = press(*p); assert not b['on'] and b['z'] > a['z'] + .8, (a, b)      # 목록의 '뒤로'를 눌러도 됨

    # 누른 채 멈추면 놓은 것으로 침. 이어서 누르면 다시 감
    still(); move('Moved', 640, 390); move('Pressed', 640, 390, 'left', 1); time.sleep(.2); ActionChains(d).send_keys(Keys.ESCAPE).perform(); assert js('return submarine.S.page') == 'pause' and not now()['on'] and not now()['line']; move('Released', 640, 390, 'left')
    js("document.querySelector('[data-do=resume]').click()"); a, b = press(640, 390); assert b['on'] and a['z'] - b['z'] > 2, (a, b)

    # 커서로 따라가며 건지기 (도움을 꺼도)
    js('submarine.opt.help = false')
    for side, dist, up in ((.6, 16, 3), (0, 12, -4)):
        still(); js("const [a, l, y] = arguments[0], s = submarine.sub, o = submarine.S.loot[0]; o.gone = 0; o.p.set(s.p.x + Math.sin(a) * l, s.p.y + y, s.p.z - Math.cos(a) * l)", [side, dist, up]); time.sleep(.1); end, held, x, y = time.time() + 8, 0, 640, 390
        while time.time() < end:
            x, y, gone = js("const o = submarine.S.loot[0], v = o.p.clone().project(submarine.VIEW.cam); return [(v.x + 1) * 640, (1 - v.y) * 400, o.gone]")
            if gone: break
            x, y = min(1276, max(4, x)), min(796, max(4, y)); move('Moved', x, y, 'left' if held else 'none', held)
            if not held: held = 1; move('Pressed', x, y, 'left', 1)
            time.sleep(.08)
        move('Released', x, y, 'left'); assert gone, (side, dist, up, now())
    js('submarine.opt.help = true'); step('마우스로 가리키기')

    for w, h in ((1920, 1080), (1000, 620), (600, 700)):      # 창 크기
        screen(w, h, False); time.sleep(.2); bad = {'play': [b for b in js(FITS, 'play') if '단추가 작음' not in b]}      # 목록은 자판 이름을 알려 주는 것이라 손가락 크기가 아니어도 됨
        for page in ('pause', 'set'):
            js('submarine.open(arguments[0])', page); time.sleep(.05); bad[page] = js(FITS, page)
        js("submarine.show('play')"); assert not any(bad.values()), (w, h, bad)
    cdp('Page.removeScriptToEvaluateOnNewDocument', {'identifier': mine})
    screen(390, 844); load('/games/submarine/'); touchy = js("return matchMedia('(pointer: coarse)').matches"); assert not touchy or drive() == 'drag' and js("submarine.open('set'); return document.querySelectorAll('[data-drive-to]').length") == 2, (touchy, drive()); step(f'창 크기와 휴대폰(손가락 {touchy})')


def keys():
    # PC 자판
    rich(1234567, legends=4, hull=8, air=6, bag=6, engine=5); screen(1280, 800, False)
    mouse = cdp('Page.addScriptToEvaluateOnNewDocument', {'source': PC})['identifier']
    load('/games/submarine/')
    js("submarine.dive()"); wait("submarine.S.mode === 'play' && submarine.S.frames.length > 20"); a = js('return submarine.sub.p.toArray()')
    ActionChains(d).key_down(Keys.ARROW_UP).key_down(Keys.ARROW_RIGHT).key_down('q').pause(.8).key_up('q').key_up(Keys.ARROW_UP).key_up(Keys.ARROW_RIGHT).send_keys(' ').perform()
    b = js('return submarine.sub.p.toArray()'); assert b[1] < a[1] - .5 and b[2] < a[2] - 1 and js('return submarine.sub.yaw') < -.3 and js('return submarine.S.ping') < 2 and '스페이스' in text('#sonar'), (a, b, js('return [submarine.sub.yaw, submarine.S.ping]'), text('#sonar'))
    ActionChains(d).send_keys(Keys.ESCAPE).perform(); assert js('return submarine.S.page') == 'pause'; ActionChains(d).send_keys(Keys.ESCAPE).perform(); assert js('return submarine.S.mode') == 'play'
    # 끌어서 위아래: 화살표는 떠오르기·돌기, W는 앞으로. 마우스로 단추를 누르거나 화면을 끌어도 됨
    js("submarine.open('pause')"); js("document.querySelector('[data-drive-to=rise]').click(); document.querySelector('[data-do=resume]').click()"); wait("submarine.S.mode === 'play'")
    js("const s = submarine.sub; s.p.set(0, -8, -20); s.v.set(0, 0, 0); s.yaw = s.turn = s.go = 0"); a = js('return submarine.sub.p.toArray()')
    ActionChains(d).key_down(Keys.ARROW_UP).pause(.6).key_up(Keys.ARROW_UP).perform(); b = js('return submarine.sub.p.toArray()'); assert b[1] > a[1] + 1 and abs(b[2] - a[2]) < .5, (a, b)
    ActionChains(d).key_down('w').key_down(Keys.ARROW_RIGHT).pause(.8).key_up('w').key_up(Keys.ARROW_RIGHT).perform(); c = js('return submarine.sub.p.toArray()'); assert c[2] < b[2] - 1 and js('return submarine.sub.yaw') < -.3 and 'W' in text('#fore'), (b, c)
    ActionChains(d).click_and_hold(d.find_element('id', 'fore')).perform(); assert js('return submarine.pad.fore'); ActionChains(d).release().perform(); assert not js('return submarine.pad.fore')
    js("const s = submarine.sub; s.p.set(0, -8, -20); s.v.set(0, 0, 0)"); ActionChains(d).move_to_element(d.find_element('id', 'cv')).click_and_hold().move_by_offset(0, -70).pause(.6).perform(); y = js('return submarine.sub.p.y'); ActionChains(d).release().perform(); assert y > -7, y
    js("submarine.open('pause'); document.querySelector('[data-drive-to=drag]').click(); document.querySelector('[data-do=resume]').click()")
    cdp('Page.removeScriptToEvaluateOnNewDocument', {'identifier': mouse}); step('PC 자판')

    # 한 장면을 그리는 시간: 휴대폰 크기에서 처리 속도를 4배 늦춰, 바다 네 곳
    screen(390, 844); fps = {}
    for i in (0, 0, 1, 2, 3):      # 막 뜬 크롬은 처음 한 번이 느려서 산호 바다는 두 번 재고 뒤의 것을 씀
        load('/games/submarine/'); js('submarine.look(arguments[0])', i); wait(f'submarine.S.sea.index === {i}', 20); js('submarine.dive()'); wait("submarine.S.mode === 'play'"); js("submarine.keys.KeyQ = submarine.keys.ArrowUp = 1"); time.sleep(.8); js("delete submarine.keys.KeyQ")
        cdp('Emulation.setCPUThrottlingRate', {'rate': 4}); js('submarine.S.frames.length = 0'); time.sleep(3)
        fps[submarine.SEAS[i]] = js("const f = submarine.S.frames.slice(5).sort((a, b) => a - b); return [Math.round(1000 / f[f.length >> 1]), Math.round(1000 / (f.reduce((a, b) => a + b, 0) / f.length)), submarine.VIEW.gl.info.render.calls, submarine.VIEW.gl.info.render.triangles]"); cdp('Emulation.setCPUThrottlingRate', {'rate': 1}); js('delete submarine.keys.ArrowUp')
    print('   1초에 그린 장수 (가운데 값, 평균), 그리기 횟수, 삼각형:', fps); assert all(v[0] > 40 and v[1] > 8 for v in fps.values()), fps
    step('그리는 시간')


try:
    what = sys.argv[1:] or ['play', 'look', 'hands', 'keys', 'mouse', 'spots']
    if 'play' in what: play()
    if 'look' in what: look()
    if 'hands' in what: hands()
    if 'keys' in what: keys()
    if 'mouse' in what: mouse()
    if 'spots' in what: spots()
    print('OK e2e_submarine', flush=True)
finally:
    d.quit()
os._exit(0)
