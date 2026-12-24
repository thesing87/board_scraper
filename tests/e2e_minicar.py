"""게임 '거실 그랑프리'(/games/minicar/) 화면: 게임 목록에서 열기 → 발판(가속·브레이크·후진)과 손가락으로 돌기, 드리프트, 되돌아가기 → 멈춤 → 세 바퀴를 끝내 메달과 동전 → 다음 길 → 차고·순위 → 가족의 유령 차 → 연결이 끊겼을 때
→ 앱의 뒤로가기·탭 옮기기 → 길 네 곳이 모두 그려지는지 → 화면 크기마다 넘치거나 가려지지 않음 → PC 자판 → 한 장면을 그리는 시간. 난이도는 sim_minicar.py, 서버 저장은 test_games_minicar.py
나눠서 동시에 돌리려면 python tests/e2e_minicar.py play, look, speed (speed는 혼자 돌려야 제대로 잼)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import tempfile, threading, time, socket, json
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, accounts, minicar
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
person = lambda login_id, features=('yeye', 'games'): accounts.user_for_token(common.member_login(login_id=login_id, features=list(features)))['id']

o = Options()
# disable-direct-composition: 화면이 잠긴 동안에는 윈도우가 화면 넘김을 1초에 4장으로 늦춰서, 켜 두어야 제 속도로 돌아감
for a in ['--headless=new', '--window-size=390,844', '--mute-audio', '--screen-info={1600x1200}', '--use-angle=d3d11', '--enable-gpu', '--ignore-gpu-blocklist', '--disable-direct-composition']:
    o.add_argument(a)
o.set_capability('goog:loggingPrefs', {'browser': 'ALL'})
d = Chrome(options=o)
me = accounts.user_for_token(common.member_login(d, BASE, 'namu1', ['games']))['id']      # 게임만 켠 회원: 인테리어의 가구 그림도 받을 수 있어야 함
js, cdp = d.execute_script, d.execute_cdp_cmd
started = time.time()
READY = "!!window.minicar && !!minicar.S.T && minicar.S.online && document.getElementById('app').classList.contains('ready')"
SENT = "JSON.parse(localStorage.getItem('minicar-unsent')).length === 0"


def wait(cond, sec=10):
    end = time.time() + sec
    while time.time() < end:
        if js('return ' + cond):
            return
        time.sleep(.03)
    raise AssertionError(f'기다려도 안 됨: {cond} · 지금 {js("return window.minicar ? [minicar.S.mode, minicar.S.page, minicar.S.here, minicar.S.clock, minicar.S.online] : location.href")}')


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


def screen(w, h, phone=True):
    cdp('Emulation.setTouchEmulationEnabled', {'enabled': phone, 'maxTouchPoints': 5})
    cdp('Emulation.setUserAgentOverride', {'userAgent': 'Mozilla/5.0 (%s) AppleWebKit/537.36 Chrome/159.0 Safari/537.36' % ('Linux; Android 15' if phone else 'Windows NT 10.0; Win64; x64')})
    cdp('Emulation.setDeviceMetricsOverride', {'width': w, 'height': h, 'deviceScaleFactor': 2 if phone else 1, 'mobile': phone})


def step(name):
    bad = [e['message'] for e in d.get_log('browser') if e['level'] == 'SEVERE' and not any(k in e['message'] for k in ('favicon', 'ERR_INTERNET_DISCONNECTED', 'navigator.vibrate'))]
    assert not bad, (name, bad[:3])
    print(f'{time.time() - started:5.1f}s {name}', flush=True)


text = lambda sel: js("const e = document.querySelector(arguments[0]); return e ? e.innerText.replace(/\\s+/g, ' ').trim() : null", sel)
state = lambda: minicar.state(me)
raced = lambda ms, track=0, **k: {'track': track, 'ms': ms, 'lap': ms // 3, 'car': 'red', 'tape': [0, 0, 0, 0] * 20, **k}
# 저절로 몰아서 끝까지 (화면을 그리지 않고 셈만). arguments[0]은 가장 많이 셈할 초
DRIVE = """for (let k = 0; k < arguments[0] * 60 && !minicar.S.over; k++) { const S = minicar.S, c = minicar.car, K = minicar.keys, p = S.T.way[(c.idx + Math.round(13 + c.v * 7)) % 640]; let e = c.h - Math.atan2(p.x - c.x, p.z - c.z);
    e -= 2 * Math.PI * Math.round(e / 2 / Math.PI); delete K.ArrowLeft; delete K.ArrowRight; if (e > .07) K.ArrowRight = 1; else if (e < -.07) K.ArrowLeft = 1; K.ArrowUp = 1; minicar.step(1 / 60); } delete minicar.keys.ArrowUp; delete minicar.keys.ArrowLeft; delete minicar.keys.ArrowRight; return minicar.S.laps.length"""


def rich(coins, medals=0):
    with _db() as c, c:
        minicar._row(c, me)
        c.execute('UPDATE minicar_saves SET coins = ? WHERE user_id = ?', (coins, me))
        for i in range(medals):
            c.execute("INSERT OR IGNORE INTO minicar_runs(user_id, run_id, track, ms, lap, medal, pay, car, created_at) VALUES(?, ?, ?, 45000, 15000, 2, 0, 'red', ?)", (me, f'run-fake-{i}', i, storage._now()))


def go():
    """달리기를 누르고 출발할 때까지"""
    tap('.go'); wait("minicar.S.mode === 'play' && minicar.S.clock > minicar.S.start")


def play():
    screen(390, 844)
    minicar.finish(person('mama1'), 'run-mom-1', raced(41000))
    # 1) 게임 목록 → 게임
    load('/games/', "document.getElementById('minicar-status').textContent.includes('첫 경주')")
    assert js("return document.querySelector('#game-minicar img').naturalWidth") == 960
    tap('#game-minicar'); wait("location.pathname === '/games/minicar/'"); wait(READY, 30)
    assert text('#purse') == '0' and '거실' in text('#tracks') and text('#go') == '혼자 달리기' and text('#with') == '함께 달리기' and js("return document.querySelector('[data-track=\"-1\"]').disabled")
    tap('[data-track="1"]'); assert js("return document.getElementById('go').disabled") and '거실에서 메달' in text('#tracks'); wait('minicar.S.T.index === 1', 20)      # 닫힌 길도 구경은 할 수 있음
    tap('[data-track="0"]'); wait('minicar.S.T.index === 0', 20); step('목록에서 열기')

    # 2) 발판, 손가락으로 돌기와 드리프트. 처음 온 사람에게는 하는 법이 나옴. 가족의 유령 차도 함께
    go(); assert js("return document.documentElement.classList.contains('playing') && getComputedStyle(document.getElementById('site-top')).display === 'none'")
    assert js('return minicar.S.ghosts.map(g => g.name)') == ['금메달 유령', '은메달 유령', '동메달 유령', 'mama1']
    wait("document.getElementById('say').textContent.includes('오른손으로 가속')"); time.sleep(.3); assert js('return minicar.car.v') == 0 and text('#brake') == '후진'      # 밟기 전에는 서 있음
    gas, brake, drift = (js("const r = document.getElementById(arguments[0]).getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]", k) for k in ('gas', 'brake', 'drift'))
    touch('touchStart', gas); wait('minicar.car.v > 1.3', 5); assert text('#brake') == '브레이크'; a = js('return minicar.car.h')
    touch('touchStart', gas, [60, 560]); touch('touchMove', gas, [90, 560]); touch('touchMove', gas, [130, 560]); wait('minicar.car.steer > .5', 3)
    assert js("return document.getElementById('stick').classList.contains('on')") and js('return minicar.pedal.gas'); wait(f'minicar.car.h < {a} - .15', 3)      # 가속하면서 오른쪽
    touch('touchMove', drift, [130, 560]); wait('minicar.car.drift === 1', 3)                # 손가락을 떼지 않고 드리프트로 미끄러짐
    touch('touchMove', brake, [130, 560]); wait('minicar.car.drift === 0 && minicar.car.v === 0', 5); wait('minicar.car.back > .1', 3); touch('touchEnd')      # 멈춘 뒤 계속 밟으면 후진
    wait('minicar.car.back === 0 && minicar.car.v === 0', 3); assert not js("return document.getElementById('stick').classList.contains('on')"); step('발판·돌기·드리프트·후진')

    # 2-1) 후진은 곧게 뒤로 가고 바퀴 수를 세지 않으며, 서 있거나 후진하는 동안에는 길 위로 옮기지 않음. 가속을 밟은 채 막혀 있을 때만 옮김
    js("minicar.play(); minicar.grid([]); minicar.go()")
    assert js("const c = minicar.car, x = c.x, z = c.z, p = c.prog; minicar.keys.ArrowDown = 1; for (let k = 0; k < 60; k++) minicar.step(1 / 60); const q = [(c.x - x) * Math.sin(c.h) + (c.z - z) * Math.cos(c.h), c.prog - p, c.safe, minicar.S.laps.length]; delete minicar.keys.ArrowDown; return q[0] < -.3 && q[1] < 0 && !q[2] && !q[3]")
    assert js("const c = minicar.car; for (let k = 0; k < 300; k++) minicar.step(1 / 60); return c.safe === 0 && c.v === 0")
    assert js("const c = minicar.car; minicar.keys.ArrowUp = 1; const x = c.x, z = c.z; for (let k = 0; k < 260 && !c.safe; k++) { Object.assign(c, { x, z }); minicar.step(1 / 60); } delete minicar.keys.ArrowUp; return c.safe > 0")
    step('후진과 길 위로 옮기기')

    # 2-2) 되돌아가기 단추: 가속을 밟은 채 눌러도 벗어난 자리로 돌아가 앞을 봄. 나아간 만큼은 늘지 않고, 거꾸로 달린 때도 됨
    js("minicar.grid([]); minicar.go(); minicar.keys.ArrowUp = 1; for (let k = 0; k < 90; k++) minicar.step(1 / 60); delete minicar.keys.ArrowUp; const c = minicar.car, p = minicar.S.T.at(c.idx + 12); window.was = c.home[1]; Object.assign(c, { x: p.x + p.tz * .9, z: p.z - p.tx * .9, v: 0, vx: 0, vz: 0 }); for (let k = 0; k < 50; k++) minicar.step(1 / 60)")
    assert js('return minicar.car.off > .4 && minicar.car.prog >= was'); wait("document.getElementById('home').classList.contains('on')", 3)
    p = js("const r = document.getElementById('home').getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]")
    touch('touchStart', p); touch('touchStart', p, gas); assert js('return minicar.pedal.gas && !minicar.car.safe'); touch('touchEnd'); wait('minicar.car.safe > 0', 3)      # 두 손가락이 함께 있으면 click은 오지 않음
    assert js('return minicar.car.off < .2 && minicar.car.prog <= was + 40')
    assert js("minicar.grid([]); minicar.go(); const c = minicar.car, S = minicar.S, far = c.prog; c.h += Math.PI; minicar.keys.ArrowUp = 1; for (let k = 0; k < 60; k++) minicar.step(1 / 60); delete minicar.keys.ArrowUp; const wrong = c.astray > 0, at = c.prog; for (let k = 0; k < 70; k++) minicar.step(1 / 60); dispatchEvent(new KeyboardEvent('keydown', { code: 'KeyR' })); return wrong && at < far && c.prog < far && Math.abs(Math.sin(c.h - S.T.way[c.idx].h)) < .01 && Math.cos(c.h - S.T.way[c.idx].h) > .9 && !S.laps.length")
    js('delete minicar.keys.KeyR'); p = js("const r = document.querySelector('#hud [data-do=pause]').getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]")
    touch('touchStart', p); touch('touchStart', p, gas); touch('touchEnd'); wait("minicar.S.page === 'pause'", 3); tap('#page [data-do=resume]'); wait("minicar.S.mode === 'play'", 3)      # 가속을 밟은 채 멈춤
    step('되돌아가기 단추')

    # 3) 멈춤과 이어 하기, 끝까지 달려 메달
    tap('[data-do=pause]'); assert text('#page h2') == '잠깐 멈췄어요'; t = js('return minicar.S.clock'); time.sleep(.4); assert js('return minicar.S.clock') == t
    tap('#page [data-do=race]'); wait("minicar.S.mode === 'play' && minicar.S.clock > minicar.S.start")      # 처음부터
    assert js(DRIVE, 100) == 3; wait("minicar.S.page === 'done'"); wait(SENT); s = state(); medal = s['medals'][0]
    assert medal < 3 and s['races'] == 1 and s['open'] == 2 and '메달이에요' in text('#page h2') and '부엌이 열렸어요' in text('.news') and len(js("return [...document.querySelectorAll('.board li')]")) == 5
    assert s['coins'] == js('return minicar.S.me.coins') == minicar.PAY[medal] + sum(minicar.FIRST[medal:]) and minicar.ghosts(me, 0)['ghosts'][-1]['me'] | minicar.ghosts(me, 0)['ghosts'][0]['me']
    tape = next(g['tape'] for g in minicar.ghosts(me, 0)['ghosts'] if g['me']); assert abs(len(tape) / 4 - s['best'][0]['ms'] / 100) < 4, (len(tape), s['best'][0])
    step('세 바퀴를 달려 메달')

    # 4) 다음 길로, 차고, 순위
    tap('.stay [data-do=title]'); wait('minicar.S.T.index === 1', 20); assert '부엌' in text('#tracks') and not js("return document.getElementById('go').disabled")
    rich(500); js('return minicar.refresh()'); wait('minicar.S.me.coins === 500'); tap('.tools [data-open=cars]')
    assert text('.fleet').count('타는 중') == 1 and js("return document.querySelector('[data-car=green]').disabled") and '네 길에서 금메달' in text('.fleet')
    tap('[data-car=blue]'); wait("minicar.S.me.car === 'blue'"); assert state()['coins'] == 200 and state()['cars'] == ['red', 'blue']
    tap('.stay [data-do=title]'); tap('.tools [data-open=rank]'); wait("document.querySelectorAll('.board li').length === 2"); assert '점' in text('.board') and js("return document.querySelectorAll('.board .me').length") == 1
    tap('[data-tab="0"]'); assert '41.00초' in text('.board'); tap('[data-tab="2"]'); assert '아직 달린 사람이 없어요' in text('#page'); tap('.stay [data-do=title]')
    step('다음 길·차고·순위')

    # 5) 내 최고 기록도 유령 차로. 오래 벗어나 있으면 길 위로 옮김
    js("return minicar.look(0)"); wait('minicar.S.T.index === 0', 20); go(); assert '내 최고 기록' in js('return minicar.S.ghosts.map(g => g.name)')
    js("Object.assign(minicar.car, { x: 0, z: 0, v: 0, vx: 0, vz: 0 }); for (let k = 0; k < 150 && minicar.car.safe === 0; k++) { minicar.keys.ArrowUp = 1; Object.assign(minicar.car, { x: -4.3, z: 2.0 }); minicar.step(1 / 60); } delete minicar.keys.ArrowUp; minicar.step(1 / 60)")
    assert js('return minicar.car.safe > 0 && minicar.car.off < .3'); tap('[data-do=pause]'); tap('.stay [data-do=title]'); step('내 유령과 길 위로 옮기기')

    # 6) 연결이 끊긴 채 끝난 판은 남겨 두었다가 보냄
    go(); before = state()
    cdp('Network.enable', {}); cdp('Network.emulateNetworkConditions', {'offline': True, 'latency': 0, 'downloadThroughput': 0, 'uploadThroughput': 0})
    assert js(DRIVE, 100) == 3; wait("minicar.S.page === 'done'"); coins = js('return minicar.S.me.coins'); assert coins > before['coins'] and state()['coins'] == before['coins']
    tap('.stay [data-do=title]'); tap('.tools [data-open=cars]'); tap('[data-car=red]'); wait("document.getElementById('toast').classList.contains('on')"); assert '연결' in text('#toast')
    cdp('Network.emulateNetworkConditions', {'offline': False, 'latency': 0, 'downloadThroughput': -1, 'uploadThroughput': -1})
    d.refresh(); wait(READY, 30); wait(SENT); assert state()['coins'] == coins and js('return minicar.S.me.coins') == coins and state()['races'] == before['races'] + 1
    step('연결이 끊겼을 때')

    # 7) YeYe홈 앱: 뒤로가기는 멈춤, 다른 탭으로 가면 멈춤
    cdp('Page.addScriptToEvaluateOnNewDocument', {'source': 'window.LedgerApp = {}'}); d.refresh(); wait(READY, 30)
    assert js("return document.querySelector('.to-list').offsetWidth") > 20 and js('return window.ledgerBack()') is False
    go(); assert js('return window.ledgerBack()') is True and js('return minicar.S.page') == 'pause'
    assert js('return window.ledgerBack()') is True and js('return minicar.S.mode') == 'play'
    js('window.appTabHidden()'); assert js('return minicar.S.page') == 'pause'; tap('.stay [data-do=title]'); wait("minicar.S.mode === 'title'"); step('앱의 뒤로가기와 탭')


# 보이는 글자와 단추가 화면 밖으로 나가거나 서로 덮지 않는지
FITS = r"""
const bad = [], W = innerWidth, H = innerHeight, seen = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return r.width && r.height && s.visibility !== 'hidden' && s.opacity > .1 && !e.closest('[hidden]'); };
if (document.documentElement.scrollWidth > W) bad.push('가로로 넘침');
const pane = arguments[0] === 'play' ? '#hud' : arguments[0] === 'title' ? '#title' : '#page';
for (const e of document.querySelectorAll(`${pane} :is(button, h1, h2, p, b, span, li, a, em)`)) {
    if (!seen(e) || e.closest('#stick, #say, #count')) continue; const r = e.getBoundingClientRect(), what = (e.id || e.className) + ' ' + e.textContent.slice(0, 20);
    if (r.left < -1 || r.right > W + 1) bad.push('옆으로 나감 ' + what);
    if (pane !== '#page' && (r.top < -1 || r.bottom > H + 1)) bad.push('위아래로 나감 ' + what);
    if (e.scrollWidth > e.clientWidth + 2 && getComputedStyle(e).display !== 'inline' && getComputedStyle(e).textOverflow !== 'ellipsis') bad.push('글자가 넘침 ' + what);
}
const parts = pane === '#hud' ? ['.tl', '.tr', '#speed', '#gas', '#brake', '#drift', '#aside'] : pane === '#title' ? ['.name', '.side', '.desk'] : [];
parts.forEach((a, i) => parts.slice(i + 1).forEach(b => { const p = document.querySelector(pane + ' ' + a).getBoundingClientRect(), q = document.querySelector(pane + ' ' + b).getBoundingClientRect(); if (p.left < q.right - 1 && q.left < p.right - 1 && p.top < q.bottom - 1 && q.top < p.bottom - 1) bad.push(a + '와 ' + b + '가 겹침'); }));
for (const b of document.querySelectorAll(`${pane} button`)) { if (!seen(b)) continue; const r = b.getBoundingClientRect(); if (r.height < 40 || r.width < 40) bad.push('단추가 작음 ' + b.textContent.slice(0, 12) + Math.round(r.width) + '×' + Math.round(r.height)); }
return bad;
"""


def look():
    minicar.finish(person('grandma12'), 'run-gma-1', raced(51000)); rich(123456, medals=3)
    for k in ('blue', 'fire'):
        minicar.choose(me, k)
    screen(390, 844); load('/games/minicar/')
    # 길 네 곳이 모두 그려짐
    for i in range(4):
        js('return minicar.look(arguments[0])', i); wait(f'minicar.S.T.index === {i}', 20); go(); time.sleep(.3)
        n = js('return [minicar.VIEW.gl.info.render.calls, minicar.VIEW.gl.info.render.triangles]'); assert n[0] > 25 and n[1] > 20000, (i, n)
        if i == 1:      # 부엌을 걷는 가족: 발밑 그림자가 발을 따라감 (뼈 이름이 바뀌면 방 가운데에 멈춤)
            assert js("const w = minicar.VIEW.view.movers.find(m => m.kind === 'person'), P = minicar.VIEW.V3(); return w.walker.feet.length === 2 && w.walker.feet.every((f, k) => { f.getWorldPosition(P); return Math.hypot(P.x - w.parts[k + 1].position.x, P.z - w.parts[k + 1].position.z) < .05; })")
        tap('[data-do=pause]'); tap('.stay [data-do=title]')
    step('길 네 곳')

    for w, h in ((320, 568), (360, 780), (390, 844), (430, 932), (780, 360), (844, 390), (820, 1180), (1280, 800)):
        phone = w < 1000; screen(w, h, phone); load('/games/minicar/'); time.sleep(.2); bad = {'title': js(FITS, 'title')}
        js('return minicar.look(0)'); wait('minicar.S.T.index === 0'); js("minicar.race()"); wait("minicar.S.mode === 'play' && minicar.S.clock > minicar.S.start"); bad['play'] = js(FITS, 'play')
        for page in ('pause', 'set', 'cars', 'rank'):
            js('minicar.open(arguments[0])', page); time.sleep(.05); bad[page] = js(FITS, page)
        js("minicar.show('play')"); js(DRIVE, 100); wait("minicar.S.page === 'done'"); bad['done'] = js(FITS, 'done')
        assert not any(bad.values()), (w, h, {k: v[:4] for k, v in bad.items() if v})
    step('화면 크기 여덟 가지')


def speed():
    rich(0, medals=3)
    # PC 자판
    screen(1280, 800, False); load('/games/minicar/'); js("minicar.race()"); wait("minicar.S.mode === 'play' && minicar.S.clock > minicar.S.start + .4"); a = js('return minicar.car.h')
    ActionChains(d).key_down(Keys.ARROW_UP).pause(.6).key_down(Keys.ARROW_LEFT).key_down(' ').pause(.4).perform(); assert js('return minicar.car.h') > a + .1 and js("return document.getElementById('drift').offsetWidth >= 0")
    assert js('return minicar.car.v') > .5; ActionChains(d).key_up(Keys.ARROW_UP).key_up(Keys.ARROW_LEFT).key_up(' ').send_keys(Keys.ESCAPE).perform(); assert js('return minicar.S.page') == 'pause'; ActionChains(d).send_keys(Keys.ESCAPE).perform(); assert js('return minicar.S.mode') == 'play'
    step('PC 자판')

    # 한 장면을 그리는 시간: 휴대폰 크기에서 처리 속도를 4배 늦춰, 길 네 곳
    screen(390, 844); fps = {}
    for i in range(4):
        load('/games/minicar/'); js('return minicar.look(arguments[0])', i); wait(f'minicar.S.T.index === {i}', 20)
        cdp('Emulation.setCPUThrottlingRate', {'rate': 4}); js('minicar.race()'); wait("minicar.S.mode === 'play' && minicar.S.clock > minicar.S.start + .2"); js('minicar.S.frames.length = 0'); time.sleep(3)
        fps[minicar.TRACKS[i]] = js("const f = minicar.S.frames.slice(2); return [Math.round(1000 / (f.reduce((a, b) => a + b, 0) / f.length)), Math.round(Math.max(...f)), minicar.VIEW.gl.info.render.calls, minicar.VIEW.gl.info.render.triangles]"); cdp('Emulation.setCPUThrottlingRate', {'rate': 1})
    print('   1초에 그린 장수, 가장 오래 걸린 한 장(1/1000초), 그리기 횟수, 삼각형:', fps); assert all(v[0] > 40 for v in fps.values()), fps
    step('그리는 시간')


try:
    what = sys.argv[1:] or ['play', 'look', 'speed']
    if 'play' in what: play()
    if 'look' in what: look()
    if 'speed' in what: speed()
    print('OK e2e_minicar', *what, flush=True)
finally:
    d.quit()
os._exit(0)
