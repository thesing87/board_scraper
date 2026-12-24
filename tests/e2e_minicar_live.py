"""거실 그랑프리 '함께 달리기' 화면: 브라우저 둘로 첫 화면의 초록 줄 → 출발선에 모이기 → 차·길 바꾸기 → 같은 순간에 출발 → 서로의 차가 제자리에 보임 → 닿으면 밀려남
→ 쉬는 동안에도 계속 → 결과와 저장 → 한 판 더, 그만 달리기, 끊겼다 잇기, 앱의 뒤로가기. 그리고 화면 크기마다 넘치거나 가려지지 않는지. 서버는 test_games_minicar_live.py
나눠서 동시에 돌리려면 python tests/e2e_minicar_live.py room, race, look"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import re, tempfile, threading, time, socket
from concurrent.futures import ThreadPoolExecutor
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, accounts, guests, minicar, minicar_live
from storage import _db
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
threading.Thread(target=web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer).serve_forever, daemon=True).start()
HUB, started = minicar_live.HUB, time.time()
READY = "!!window.minicar && !!minicar.S.T && minicar.S.online && document.getElementById('app').classList.contains('ready')"
# 저절로 모는 손: 앞쪽 길을 보고 화살표 키를 누름. window.hold면 가만히 있음
HAND = """setInterval(() => { const S = minicar.S, c = minicar.car, K = minicar.keys; if (S.mode !== 'play' || window.hold) { delete K.ArrowUp; delete K.ArrowLeft; delete K.ArrowRight; return; } const p = S.T.way[(c.idx + Math.round(13 + c.v * 7)) % 640]; let e = c.h - Math.atan2(p.x - c.x, p.z - c.z);
    e -= 2 * Math.PI * Math.round(e / 2 / Math.PI); delete K.ArrowLeft; delete K.ArrowRight; if (e > .07) K.ArrowRight = 1; else if (e < -.07) K.ArrowLeft = 1; K.ArrowUp = 1; }, 16)"""


class Phone:
    def __init__(self, login_id):
        o = Options()
        for a in ['--headless=new', '--window-size=390,844', '--mute-audio', '--screen-info={1600x1200}', '--use-angle=d3d11', '--enable-gpu', '--ignore-gpu-blocklist', '--disable-direct-composition']:
            o.add_argument(a)
        o.set_capability('goog:loggingPrefs', {'browser': 'ALL'})
        self.d = Chrome(options=o); self.js, self.cdp, self.name = self.d.execute_script, self.d.execute_cdp_cmd, login_id
        self.id = accounts.user_for_token(common.member_login(self.d, BASE, login_id, ['games']))['id']

    def screen(self, w, h, phone=True):
        self.cdp('Emulation.setTouchEmulationEnabled', {'enabled': phone, 'maxTouchPoints': 5})
        self.cdp('Emulation.setUserAgentOverride', {'userAgent': 'Mozilla/5.0 (%s) AppleWebKit/537.36 Chrome/159.0 Safari/537.36' % ('Linux; Android 15' if phone else 'Windows NT 10.0; Win64; x64')})
        self.cdp('Emulation.setDeviceMetricsOverride', {'width': w, 'height': h, 'deviceScaleFactor': 2 if phone else 1, 'mobile': phone})

    def load(self):
        for _ in range(4):
            self.d.get(BASE + '/games/minicar/')
            if self.js('return location.protocol') == 'http:':
                break
            time.sleep(.5)
        self.wait(READY, 30)

    def wait(self, cond, sec=10):
        end = time.time() + sec
        while time.time() < end:
            if self.js('return ' + cond):
                return
            time.sleep(.03)
        raise AssertionError(f'{self.name}: 기다려도 안 됨: {cond} · 지금 {self.js("return window.minicar ? [minicar.S.mode, minicar.S.page, minicar.S.clock, minicar.S.start, minicar.car.prog, JSON.stringify(minicar.live.room)] : location.href")}')

    def tap(self, sel):
        """그 단추를 화면에서 실제로 누름 (다른 것에 가려 있으면 눌리지 않음)"""
        p = self.js("const e = document.querySelector(arguments[0]); e.scrollIntoView({block: 'nearest'}); const r = e.getBoundingClientRect(); return {x: r.x + r.width / 2, y: r.y + r.height / 2, id: 0}", sel)
        self.cdp('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [p]}); self.cdp('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []}); time.sleep(.08)

    def text(self, sel):
        return self.js("const e = document.querySelector(arguments[0]); return e ? e.innerText.replace(/\\s+/g, ' ').trim() : null", sel)

    def clean(self):
        bad = [e['message'] for e in self.d.get_log('browser') if e['level'] == 'SEVERE' and not any(k in e['message'] for k in ('favicon', 'ERR_INTERNET_DISCONNECTED', 'navigator.vibrate'))]
        assert not bad, (self.name, bad[:3])


def step(name):
    for p in phones:
        p.clean()
    print(f'{time.time() - started:5.1f}s {name}', flush=True)


def both(act):
    return list(ThreadPoolExecutor(2).map(act, phones))


def ready():
    """둘 다 출발선에 모여 준비를 누르고, 달리기 시작할 때까지"""
    mom, dad = phones
    if mom.js("return minicar.S.mode") == 'title':
        mom.js('minicar.gather()'); mom.wait("minicar.S.mode === 'room'"); dad.js('minicar.gather()')
    both(lambda p: p.wait("minicar.S.mode === 'room' && minicar.S.others.length === 1 && !document.getElementById('ready').disabled")); both(lambda p: p.tap('#ready')); both(lambda p: p.wait("minicar.S.mode === 'play'"))


# 마지막 바퀴만 남기고, 시계는 30초 앞으로 (끝까지 달리는 것을 기다리지 않게)
SKIP = "minicar.S.run.go -= 30000; minicar.S.laps.push(16, 16); minicar.car.prog += 1280; minicar.car.far = minicar.car.prog; if (minicar.car.home) minicar.car.home[1] += 1280"


def room():
    mom, dad = phones; both(lambda p: (p.screen(390, 844), p.load()))
    # 1) 엄마가 방을 열면 아빠의 첫 화면에 초록 줄이 뜸 → 참가 → 둘 다 출발선에
    assert mom.text('#go') == '혼자 달리기' and dad.js("return document.getElementById('call').hidden"); mom.tap('#with'); mom.wait("minicar.S.mode === 'room'"); assert '기다려요' in mom.text('#room-say') and mom.text('#who').count('빈 자리') == 3
    dad.wait("!document.getElementById('call').hidden", 8); assert 'mama1님이 기다려요' in dad.text('#call') and '거실 · 1명' in dad.text('#call')
    dad.tap('#call button'); dad.wait("minicar.S.mode === 'room'"); mom.wait('minicar.S.others.length === 1'); dad.wait('minicar.S.others.length === 1')
    assert 'papa1 고르는 중' in mom.text('#who') and 'mama1님이 길을 골라요' in dad.text('#road-pick') and not dad.js("return !!document.querySelector('[data-road]')"); step('출발선에 모이기')

    # 2) 차를 바꾸면 상대의 출발선에서도 바뀜. 길을 고르면 둘 다 그 길로 옮겨 가고 준비가 풀림
    dad.tap('#room [data-open=cars]'); assert dad.text('.stay') == '출발선으로'; dad.tap('[data-car=blue]'); mom.wait("minicar.S.ghosts[0]?.c === 'blue' && minicar.S.others[0]?.userData.key === 'blue'"); dad.tap('.stay .go'); dad.wait("minicar.S.mode === 'room' && minicar.S.others.length === 1")
    dad.tap('#ready'); mom.wait("document.querySelector('#who .ready')"); assert dad.text('#ready') == '준비 취소'
    mom.tap('[data-road="1"]'); both(lambda p: p.wait('minicar.S.T.index === 1 && !document.getElementById("ready").disabled', 20)); assert dad.text('#ready') == '준비' and '부엌' in dad.text('#road-pick'); mom.tap('[data-road="0"]'); both(lambda p: p.wait('minicar.S.T.index === 0 && !document.getElementById("ready").disabled', 20))
    step('차와 길 바꾸기')

    # 3) 도중에 그만 달리면 출발선으로 돌아오고, 남은 사람은 계속. 연결이 끊겼다 이어지면 그대로 달림
    ready(); dad.wait('minicar.S.clock > minicar.S.start', 9); dad.tap('#hud [data-do=pause]'); dad.tap('[data-do=quit]'); dad.wait("minicar.S.mode === 'room'"); mom.wait('minicar.S.ghosts[0].out === true'); assert 'mama1 달리는 중' in dad.text('#who') and mom.js('return minicar.S.mode') == 'play'
    mom.cdp('Network.enable', {}); mom.cdp('Network.emulateNetworkConditions', {'offline': True, 'latency': 0, 'downloadThroughput': 0, 'uploadThroughput': 0}); time.sleep(.5); mom.cdp('Network.emulateNetworkConditions', {'offline': False, 'latency': 0, 'downloadThroughput': -1, 'uploadThroughput': -1}); mom.wait('minicar.live.room && !minicar.live.down'); assert mom.js('return minicar.S.mode') == 'play'
    mom.tap('#hud [data-do=pause]'); mom.tap('[data-do=quit]'); mom.wait("minicar.S.mode === 'room'"); step('그만 달리기·다시 잇기')

    # 4) 다른 탭으로 옮기면 준비가 풀림. 뒤로가기는 방에서 나감 → 남은 사람의 출발선에서 사라짐. 창을 닫아도
    dad.wait("!document.getElementById('ready').disabled"); dad.tap('#ready'); dad.wait("document.getElementById('ready').textContent === '준비 취소'"); dad.js('window.appTabHidden()'); dad.wait("document.getElementById('ready').textContent === '준비'"); dad.js("dispatchEvent(new Event('focus'))")
    assert dad.js('return window.ledgerBack()') is True and dad.js('return minicar.S.mode') == 'title' and dad.js('return window.ledgerBack()') is False; mom.wait('minicar.S.ghosts.length === 0 && minicar.S.others.length === 0'); assert mom.text('#who').count('빈 자리') == 3
    mom.d.get(BASE + '/games/'); time.sleep(.6); assert not HUB.rooms; dad.wait("document.getElementById('call').hidden", 8); step('나가기')

    # 5) 손님 주소로 들어온 사람은 예전처럼 혼자만: '함께 달리기'가 없고, 누가 기다려도 묻지 않음
    mom.load(); mom.js('minicar.gather()'); mom.wait("minicar.S.mode === 'room'"); dad.d.delete_all_cookies(); dad.d.get(f"{BASE}/play/minicar/{guests.links()['minicar']['key']}"); dad.wait("window.minicar && minicar.S.mode === 'title' && document.getElementById('go').textContent === '달리기'", 20)
    time.sleep(5.5); assert dad.js("return window.GUEST && getComputedStyle(document.getElementById('with')).display === 'none' && document.getElementById('call').hidden && !performance.getEntriesByType('resource').some(r => r.name.includes('rooms=1')) && document.getElementById('go').offsetWidth > innerWidth * .7"); step('손님은 혼자')


def race():
    mom, dad = phones; both(lambda p: (p.screen(390, 844), p.load()))
    # 1) 모두 준비하면 같은 순간에 출발. 저마다 다른 자리에서, 나를 뺀 사람만 보임
    ready(); both(lambda p: p.js(HAND))
    at = both(lambda p: p.js('return [performance.timeOrigin + minicar.S.run.go, minicar.car.x, minicar.car.z, minicar.S.ghosts[0].x, minicar.S.ghosts[0].z]')); assert abs(at[0][0] - at[1][0]) < 120, at
    assert max(abs(at[0][1 + i] - at[1][3 + i]) + abs(at[1][1 + i] - at[0][3 + i]) for i in (0, 1)) < .001, at      # 상대가 선 자리가 서로 맞음
    both(lambda p: p.wait('minicar.S.clock > minicar.S.start + 1.5', 9)); step('함께 출발')

    # 2) 달리는 동안: 상대의 차가 그 사람의 화면에서 있는 자리와 맞고, 튀지 않고 움직임
    LOOK = "return new Promise(ok => { const out = [], id = setInterval(() => { const g = minicar.S.ghosts[0], c = minicar.car; out.push([performance.timeOrigin + performance.now(), c.x, c.z, g.x, g.z, c.v]); if (out.length > 150) { clearInterval(id); ok(out); } }, 16); })"
    a, b = both(lambda p: p.js(LOOK)); near = lambda rows, t: min(rows, key=lambda r: abs(r[0] - t)); d2 = lambda p, q: ((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2) ** .5
    off = sorted(d2(r[3:5], near(b, r[0])[1:3]) for r in a if b[0][0] < r[0] < b[-1][0]); jump = max(d2(p[3:5], q[3:5]) for p, q in zip(a, a[1:])); print(f'   상대 차의 어긋남: 가운데 {off[len(off) // 2] * 100:.1f}cm, 95% {off[int(len(off) * .95)] * 100:.1f}cm · 한 번에 가장 멀리 옮긴 것 {jump * 100:.1f}cm')
    assert off[len(off) // 2] < .09 and off[int(len(off) * .95)] < .16 and jump < .25 and a[-1][5] > .8, (off[-5:], jump)
    assert dad.js("return document.querySelectorAll('#order li').length") == 2 and dad.js("return document.querySelectorAll('#order .me').length") == 1; step('서로의 차가 제자리에')

    # 3) 닿으면 내 차만 밀려남. 그냥 지나가는 동안(깜빡임)이나 다 달린 차와는 부딪히지 않음. 로봇청소기 같은 움직이는 것이 밀지 않는 빈자리에서 봄
    got = mom.js("""const c = minicar.car, g = minicar.S.ghosts[0], keep = { ...c }, was = { ...g }, fix = o => { g.m = null; Object.assign(g, { quiet: false, out: false, done: Infinity, vx: 0, vz: 0, y: c.y, h: c.h }, o); }, T = minicar.S.T, p = T.way.find((p, i) => i > 20 && Math.abs(p.c) < .2 && minicar.S.state.every(q => Math.hypot(q.p.x - p.x, q.p.z - p.z) > .5) && T.now.flat().every(o => Math.hypot(o.x - p.x, o.z - p.z) > o.r + .5)), try_ = (o, more = {}) => { Object.assign(c, { x: p.x, z: p.z, y: T.floorY(p.x, p.z), h: p.h, vx: 0, vz: 0, v: 0, safe: 0, air: 0, back: 0, boost: 0, drift: 0 }, more); fix({ x: p.x + p.tz * .06, z: p.z - p.tx * .06, ...o }); for (let i = 0; i < 12; i++) minicar.step(1 / 60); return ((c.x - p.x) * p.tz - (c.z - p.z) * p.tx) * 100; };
        window.hold = true; for (const k in minicar.keys) delete minicar.keys[k]; const r = [try_({}), try_({}, { safe: 5 }), try_({ done: 40 }), try_({ quiet: true }), try_({ y: c.y + .3 })], still = [g.x, g.z]; Object.assign(g, was); Object.assign(c, keep); window.hold = false; return r""")
    assert got[0] < -.5 and all(abs(v) < .05 for v in got[1:]), got; step('닿으면 밀려남')

    # 4) 쉬는 화면을 열어도 경주는 계속. 그동안 차는 천천히 섬
    dad.tap('#hud [data-do=pause]'); assert '다른 사람은 계속' in dad.text('#page'); t = dad.js('return minicar.S.clock'); time.sleep(1); assert dad.js('return minicar.S.clock') > t + .9; assert dad.js('return window.ledgerBack()') is True and dad.js('return minicar.S.mode') == 'play'
    # 화면을 그리지 않던 동안에도 시간은 흐름 (다른 앱을 보고 온 것과 같음)
    a = dad.js('const t = minicar.S.clock, w = performance.now(); while (performance.now() - w < 1500); return [t, w]'); time.sleep(.3); assert abs(dad.js('return minicar.S.clock - minicar.S.start - (performance.now() - minicar.S.run.go) / 1000')) < .1; step('쉬는 동안에도 계속')

    # 5) 결과: 먼저 들어온 사람은 상대가 달리는 중인 것을 보고, 상대가 들어오면 저절로 바뀜. 기록은 저마다 저장됨
    both(lambda p: p.js(SKIP)); dad.js("window.hold = true"); mom.wait("minicar.S.page === 'done'", 80); assert '1등으로' in mom.text('#page h2') and '달리는 중' in mom.text('.board'); dad.js('window.hold = false')
    dad.wait("minicar.S.page === 'done'", 90); assert 'mama1' in dad.text('#page h2') and '이겼어요' in dad.text('#page h2') and '나는 2등' in dad.text('#page'); mom.wait("document.querySelector('#page h2').textContent.includes('내가 이겼어요')")
    assert mom.js("return [...document.querySelectorAll('.board li')].map(e => e.innerText.replace(/\\s+/g, ' '))")[0].startswith('1 나'); both(lambda p: p.wait("JSON.parse(localStorage.getItem('minicar-unsent')).length === 0"))
    for p in phones:
        s = minicar.state(p.id); assert s['races'] == (1 if p is dad else 1 + minicar.TRY) and abs(s['best'][0]['ms'] - next(r['ms'] for r in list(HUB.rooms.values())[0].race['rows'] if r['id'] == p.id)) == 0 and minicar.ghosts(p.id, 0)['ghosts'], s
    step('결과와 저장')

    # 6) 한 판 더: 늦게 들어온 아빠가 앞자리(0번)
    both(lambda p: p.tap('[data-do=lobby]')); ready(); assert [r['id'] for r in list(HUB.rooms.values())[0].race['rows']] == [dad.id, mom.id]; both(lambda p: p.wait('minicar.S.clock > minicar.S.start', 9)); step('한 판 더')


# 보이는 글자와 단추가 화면 밖으로 나가거나 서로 덮지 않는지 (e2e_minicar.py의 것을 씀)
FITS = re.search(r'FITS = r"""(.*?)"""', open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'e2e_minicar.py'), encoding='utf-8').read(), re.S).group(1)
FITS = FITS.replace("arguments[0] === 'title' ? '#title' : '#page'", "arguments[0] === 'title' ? '#title' : arguments[0] === 'room' ? '#room' : '#page'").replace("'#speed', '#pads', '#home']", "'#speed', '#pads', '#home', '#order']").replace("['.name', '.side', '.desk'] : []", "['.name', '.side', '.desk'] : pane === '#room' ? ['.name', '.desk'] : []")
SIZES = ((320, 568), (360, 780), (390, 844), (430, 932), (780, 360), (844, 390), (820, 1180), (1280, 800))


def look():
    """화면 크기 여덟 가지를 두 브라우저가 나눠 봄. 상대는 서버에 바로 넣은 셋 (이름이 긴 사람도)"""
    names = ['이름이아주아주긴사람', '아빠', 'grandmother', '이름이아주아주긴사람2', '엄마', 'grandfather2']; bots = [accounts.user_for_token(common.member_login(login_id=f'bot{i}aa', features=['games'])) for i in range(6)]
    with _db() as c, c:
        for i, b in enumerate(bots): c.execute('UPDATE ledger_users SET name = ? WHERE id = ?', (names[i], b['id']))
    def seen(me):
        k = phones.index(me); mine, out = [{**b, 'name': names[k * 3 + i]} for i, b in enumerate(bots[k * 3:k * 3 + 3])], {}
        save = lambda what, w, h: shots and open(os.path.join(shots, f'{what}-{w}x{h}.png'), 'wb').write(me.d.get_screenshot_as_png())
        for w, h in SIZES[k::2]:
            phone = w < 1000; me.screen(w, h, phone); me.load(); bad = {}
            with HUB.lock:
                room = minicar_live.Room(0); HUB.rooms[room.id] = room
            keys = [HUB.join(b, room.id, 'bot')[1]['key'] for b in mine];
            me.js('return minicar.refresh()'); me.wait("!document.getElementById('call').hidden"); time.sleep(.1); bad['title'] = me.js(FITS, 'title'); save('title', w, h); me.js(f"minicar.gather('{room.id}')"); me.wait("minicar.S.mode === 'room' && minicar.S.others.length === 3", 20); HUB.act({'k': keys[1], 'ready': True}); time.sleep(.3); bad['room'] = me.js(FITS, 'room')
            save('room', w, h)
            for q in (0, 2): HUB.act({'k': keys[q], 'ready': True})
            me.wait('!document.getElementById("ready").disabled'); me.js("minicar.live.tell({ ready: true })"); me.wait("minicar.S.mode === 'play' && minicar.S.clock > minicar.S.start + .3", 15); bad['play'] = me.js(FITS, 'play')
            save('play', w, h)
            me.js("minicar.open('pause')"); bad['pause'] = me.js(FITS, 'pause'); me.js("minicar.show('play')")
            run = room.race['run']; HUB.act({'k': keys[0], 'done': run, 'ms': 48210}); HUB.act({'k': keys[1], 'quit': 1})
            me.js("minicar.S.run.go -= 45000; minicar.S.laps.push(16, 16)"); time.sleep(.2); me.js("minicar.car.prog = 640 * 3 - 1; minicar.keys.ArrowUp = 1"); me.js("for (let i = 0; i < 200 && !minicar.S.over; i++) minicar.step(1 / 60); delete minicar.keys.ArrowUp"); me.wait("minicar.S.page === 'done'", 8); time.sleep(.2); bad['done'] = me.js(FITS, 'done')
            save('done', w, h)
            for q in keys: HUB.act({'k': q, 'leave': 1})
            me.tap('.stay [data-do=title]'); me.wait("minicar.S.mode === 'title'")
            out[w, h] = {n: v[:4] for n, v in bad.items() if v}
        return out
    bad = {k: v for part in both(seen) for k, v in part.items() if v}; assert not bad, bad
    step('화면 크기 여덟 가지')


shots = os.environ.get('SHOTS')
phones = list(ThreadPoolExecutor(2).map(Phone, ('mama1', 'papa1')))
with _db() as c, c:      # 엄마는 거실을 다섯 번 달려 부엌까지 열려 있고, 아빠는 차를 살 동전이 있음
    c.executemany("INSERT INTO minicar_runs(user_id, run_id, track, ms, lap, medal, pay, car, created_at) VALUES(?, ?, 0, 599000, 199000, 3, 0, 'red', ?)", [(phones[0].id, f'run-old-{i}', storage._now()) for i in range(minicar.TRY)])
    minicar._row(c, phones[1].id); c.execute('UPDATE minicar_saves SET coins = 500 WHERE user_id = ?', (phones[1].id,))
try:
    what = sys.argv[1:] or ['room', 'race', 'look']
    if 'room' in what: room()
    if 'race' in what: race()
    if 'look' in what: look()
    print('OK e2e_minicar_live', *what, flush=True)
finally:
    for p in phones: p.d.quit()
os._exit(0)
