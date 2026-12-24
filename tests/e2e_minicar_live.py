"""거실 그랑프리 '함께 달리기' 화면: 브라우저 둘로 첫 화면의 초록 줄 → 출발선에 모이기 → 차·길 바꾸기 → 같은 순간에 출발 → 서로의 차가 제자리에 보임 → 닿으면 밀려남
→ 쉬는 동안에도 계속 → 결과와 저장 → 한 판 더, 그만 달리기, 끊겼다 잇기, 앱의 뒤로가기. 그리고 화면 크기마다 넘치거나 가려지지 않는지. 서버는 test_games_minicar_live.py
chat은 채팅: 출발선의 말풍선, 지난 대화(두 줄과 펼친 판), 달리는 동안의 고른 말, 결과 화면, 자판이 올라온 동안의 자리, 바로 뒤에 붙은 차가 앞을 가리지 않는지.
나눠서 동시에 돌리려면 python tests/e2e_minicar_live.py room, race, chat, look"""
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


def chat():
    mom, dad = phones; both(lambda p: (p.screen(390, 844), p.load())); BUBS = "return [...document.querySelectorAll('.bub')].map(e => e.textContent)"
    write = lambda p, q, t: p.js("document.querySelector(arguments[0] + ' input').value = arguments[1]; document.querySelector(arguments[0]).requestSubmit()", q, t)
    # 1) 출발선: 말한 사람의 차 위에 말풍선. 태그처럼 생긴 글도 글 그대로. 새 말은 앞 말을 밀어내고, 잠시 뒤 사라짐
    mom.js('minicar.gather()'); mom.wait("minicar.S.mode === 'room'"); dad.js(f"minicar.gather('{next(iter(HUB.rooms))}')"); both(lambda p: p.wait('minicar.S.others.length === 1', 20))
    write(mom, '#room .chat', '  <b>오늘은</b> 내가 이긴다 '); both(lambda p: p.wait("document.querySelector('.bub')?.textContent === '<b>오늘은</b> 내가 이긴다'")); assert mom.js("return document.querySelector('#room .chat input').value") == ''
    where = "const [o, e] = [arguments[0] ? minicar.S.others[0] : minicar.S.mine, document.querySelector('.bub')], v = o.position.clone().project(minicar.VIEW.cam), r = e.getBoundingClientRect(), s = document.getElementById('cv').getBoundingClientRect(); return [(v.x + 1) / 2 * s.width + s.x, (1 - v.y) / 2 * s.height + s.y, r.left, r.right, r.bottom, innerWidth, e.className]"
    for p, other in ((mom, False), (dad, True)): x, y, left, right, low, W, name = p.js(where, other); assert 0 <= left < x < right <= W and 0 < low < y and ('me' in name) is not other, (x, y, left, right, low, name)
    write(dad, '#room .chat', '좋아'); both(lambda p: p.wait("document.querySelectorAll('.bub').length === 2")); write(mom, '#room .chat', '시작!'); dad.wait("[...document.querySelectorAll('.bub')].map(e => e.textContent).join() === '좋아,시작!'"); a, b = dad.js("return [...document.querySelectorAll('.bub')].map(e => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; })"); assert a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1], (a, b)
    for i in range(4): write(mom, '#room .chat', f'빨리 {i}'); time.sleep(.05)
    mom.wait("document.getElementById('toast').textContent.includes('천천히')"); mom.wait("document.querySelector('#room .chat input').value === '빨리 3'"); mom.js("document.querySelector('#room .chat input').value = ''"); both(lambda p: p.wait("document.querySelectorAll('.bub').length === 0", 9)); assert all('400' in x['message'] for x in mom.d.get_log('browser') if x['level'] == 'SEVERE'); step('출발선의 말풍선')      # 너무 빨라 거절된 것(400)만

    # 1-2) 지난 대화: 말풍선이 사라져도 적는 칸 위에 최근 두 줄이 남고, 누르면 모두 펼쳐짐. 닫기나 뒤로가기로 닫음. 펼쳐 둔 동안 온 말도 보임
    LOG = "return [...document.querySelectorAll('#room .log i')].map(e => [e.querySelector('b').textContent, e.lastChild.textContent, e.className])"; PAST = "return [...document.querySelectorAll('.past:not([hidden]) li')].map(e => e.className === 'mark' ? e.textContent : e.querySelector('b').textContent + ': ' + e.lastChild.textContent)"
    assert mom.js(LOG) == [['나', '빨리 1', 'me'], ['나', '빨리 2', 'me']] and dad.js(LOG) == [['mama1', '빨리 1', ''], ['mama1', '빨리 2', '']], (mom.js(LOG), dad.js(LOG)); assert mom.js(PAST) == []
    dad.tap('#room .log'); talk = ['mama1: <b>오늘은</b> 내가 이긴다', '나: 좋아', 'mama1: 시작!', 'mama1: 빨리 0', 'mama1: 빨리 1', 'mama1: 빨리 2']; assert dad.js(PAST) == talk, dad.js(PAST); write(dad, '#room .chat', '그래'); dad.wait("document.querySelector('#room .past li:last-child').textContent === '나그래'")
    r = dad.js("const b = q => document.querySelector(q).getBoundingClientRect(), p = b('#room .past'), l = b('#room .past li:last-child'), n = b('#room .name'), w = b('#room .chat input'); return [p.top - n.bottom, w.top - p.bottom, p.bottom - l.bottom, p.left, innerWidth - p.right]"); assert r[0] >= 0 and 0 < r[1] < 12 and r[2] > 0 and r[3] >= 0 and r[4] >= 0, r
    dad.tap('#room .past button'); assert dad.js(PAST) == []; dad.tap('#room .log'); assert dad.js(PAST) and dad.js('return window.ledgerBack()') is True and dad.js(PAST) == [] and dad.js('return minicar.S.mode') == 'room'
    # 휴대폰을 눕히면 두 줄 대신 단추, 안 본 말의 수가 붙었다가 펼치면 사라짐. 나갔다 다시 온 사람도 앞의 말을 봄
    dad.screen(844, 390); dad.wait("document.querySelector('.stage.low')"); mom.tap('#room .log'); write(mom, '#room .chat', '눕혔어?'); dad.wait("document.querySelector('#room .log em:not([hidden])')?.textContent === '1'"); mom.wait("document.querySelector('#room .past li:last-child').textContent === '나눕혔어?'"); mom.tap('#room .past button')
    dad.tap('#room .log'); assert dad.js(PAST)[-1] == 'mama1: 눕혔어?' and dad.js("return document.querySelector('#room .log em').hidden"); dad.tap('#room .chat input'); time.sleep(.5); assert dad.js(PAST) == [] and dad.js("return document.querySelector('.stage').classList.contains('typing')"); dad.tap('#room .log'); assert dad.js(PAST) and not dad.js("return document.querySelector('.stage').classList.contains('typing')"); dad.tap('#room .log'); assert dad.js(PAST) == []; dad.screen(390, 844); dad.wait("!document.querySelector('.stage.low')")
    dad.js("document.querySelector('#room .out').click()"); dad.wait("minicar.S.mode === 'title'"); dad.js(f"minicar.gather('{next(iter(HUB.rooms))}')"); both(lambda p: p.wait("minicar.S.mode === 'room' && minicar.S.others.length === 1", 20)); assert dad.js(LOG) == [['나', '그래', 'me'], ['mama1', '눕혔어?', '']], dad.js(LOG); step('지난 대화')

    # 2) 휴대폰에서 적는 동안: 칸은 자판 위에, 차가 보임. 적는 글자가 게임 키로 먹지 않음. 뒤로가기는 자판만 닫음. 자판이 창을 줄이는 휴대폰에서도
    mom.tap('#room .chat input'); time.sleep(.7); y = mom.js("const r = document.querySelector('#room .chat').getBoundingClientRect(); return [r.top, r.bottom, innerHeight, getComputedStyle(document.getElementById('ready')).display === 'none' || !document.getElementById('ready').offsetWidth]"); assert y[1] <= y[2] * .5 + 2 and y[0] > y[2] * .3 and y[3], y
    mom.js("document.activeElement.dispatchEvent(new KeyboardEvent('keydown', {code: 'KeyW', bubbles: true}))"); assert not mom.js("return minicar.keys.KeyW"); assert mom.js('return window.ledgerBack()') is True and mom.js('return minicar.S.mode') == 'room'; time.sleep(.15); assert mom.js("return document.getElementById('ready').offsetWidth > 0 && document.activeElement === document.body")
    mom.tap('#room .chat input'); mom.screen(390, 500); time.sleep(.7); y = mom.js("const r = document.querySelector('#room .chat').getBoundingClientRect(); return [r.top, r.bottom, innerHeight, r.left, r.right]"); assert y[2] == 500 and 460 < y[1] <= 500 and y[3] >= 0 and y[4] <= 390, y; mom.screen(390, 844); time.sleep(.5); assert not mom.js("return document.querySelector('.stage').classList.contains('typing')"); step('적는 동안의 자리')

    # 3) 달리는 동안: 가속을 밟은 채 다른 손가락으로 말을 고름 → 두 사람의 차례 목록, 그 사람 이름 옆에. 4초 뒤 사라짐
    ready(); both(lambda p: p.wait('minicar.S.clock > minicar.S.start + .2', 9)); assert dad.js("return !document.getElementById('talk').hidden && document.getElementById('words').hidden && !document.querySelector('#room .chat').offsetWidth")
    spot = lambda p, q: p.js("const r = document.querySelector(arguments[0]).getBoundingClientRect(); return {x: r.x + r.width / 2, y: r.y + r.height / 2}", q); gas = {**spot(dad, '#gas'), 'id': 1}; touch = lambda kind, pts: dad.cdp('Input.dispatchTouchEvent', {'type': kind, 'touchPoints': pts}); touch('touchStart', [gas])
    for q in ('#talk', '[data-word="4"]'): two = {**spot(dad, q), 'id': 2}; touch('touchStart', [gas, two]); touch('touchEnd', [two]); time.sleep(.12)
    both(lambda p: p.wait("[...document.querySelectorAll('#order em')].map(e => e.textContent).join() === '미안!'")); v = dad.js('return minicar.car.v'); time.sleep(.3); assert dad.js('return minicar.car.v') > max(.1, v * .9) and dad.js("return document.getElementById('words').hidden"); touch('touchEnd', [])
    assert mom.js("return document.querySelector('#order em').parentNode.innerText.includes('papa1')") and dad.js("return document.querySelector('#order .me em')?.textContent") == '미안!'; mom.js("dispatchEvent(new KeyboardEvent('keydown', {code: 'Digit3'})); dispatchEvent(new KeyboardEvent('keyup', {code: 'Digit3'}))"); dad.wait("[...document.querySelectorAll('#order em')].some(e => e.textContent === '잘한다!')"); both(lambda p: p.wait("!document.querySelector('#order em')", 6))
    mom.tap('#talk'); mom.wait("!document.getElementById('words').hidden"); mom.wait("document.getElementById('words').hidden", 8); step('달리는 동안의 고른 말')

    # 4) 바로 뒤에 붙은 차는 옅어지고, 옆이나 앞의 차는 그대로
    near = [mom.js("""const [b, s] = arguments, c = minicar.car, g = minicar.S.ghosts[0]; clearInterval(window.PIN); window.PIN = setInterval(() => { g.m = null; Object.assign(g, { x: c.x - Math.sin(c.h) * b + Math.cos(c.h) * s, z: c.z - Math.cos(c.h) * b - Math.sin(c.h) * s, h: c.h, vx: 0, vz: 0, v: 0, ex: 0, ez: 0, eh: 0 }); }, 5); return new Promise(ok => setTimeout(() => ok(minicar.S.others[0].userData.near.value), 350))""", *at) for at in ((.18, 0), (.36, 0), (0, .16), (-.4, 0))]; mom.js('clearInterval(window.PIN)'); assert near[0] < .35 and near[1] < .1 and near[2] == near[3] == 1, near; step('바로 뒤에 붙은 차')

    # 5) 결과 화면에서도 적어 보냄. 방을 나가면 적는 칸도 없음. 혼자 달릴 때는 말하기 단추가 없음
    both(lambda p: p.js('minicar.S.run.go -= 60000; minicar.S.laps.push(20, 20)')); time.sleep(.3)
    for p in phones: p.js("minicar.car.prog = 640 * 3 - 1; minicar.keys.ArrowUp = 1; for (let i = 0; i < 200 && !minicar.S.over; i++) minicar.step(1 / 60); delete minicar.keys.ArrowUp")
    both(lambda p: p.wait("minicar.S.page === 'done'", 9)); write(dad, '#chat-over', '한 판 더 하자'); both(lambda p: p.wait("[...document.querySelectorAll('.board q:not([hidden])')].map(e => e.textContent).join() === '한 판 더 하자'")); assert mom.js("return document.querySelector('.board q:not([hidden])').closest('li').innerText.includes('papa1')")
    mom.wait("[...document.querySelectorAll('#chat-over .log i')].map(e => e.lastChild.textContent).join() === '잘한다!,한 판 더 하자'"); mom.tap('#chat-over .log'); got = mom.js(PAST); won = [x for x in got if x.endswith('1등')]; assert len(won) == 1 and won[0] in ('내가 1등', 'papa1 1등') and got[got.index('거실 달리기'):] == ['거실 달리기', 'papa1: 미안!', '나: 잘한다!', won[0], 'papa1: 한 판 더 하자'], got
    mom.tap('#chat-over .past button'); assert mom.js(PAST) == []; step('결과 화면의 지난 대화')
    mom.tap('.stay [data-do=title]'); mom.wait("minicar.S.mode === 'title'"); assert mom.js("return minicar.live.say(1)") == '방과 연결이 끊어졌어요'; mom.js("minicar.race()"); mom.wait("minicar.S.mode === 'play'", 9); assert mom.js("return document.getElementById('talk').hidden"); step('결과 화면과 혼자 달릴 때')


# 보이는 글자와 단추가 화면 밖으로 나가거나 서로 덮지 않는지 (e2e_minicar.py의 것을 씀)
FITS = re.search(r'FITS = r"""(.*?)"""', open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'e2e_minicar.py'), encoding='utf-8').read(), re.S).group(1)
FITS = FITS.replace("arguments[0] === 'title' ? '#title' : '#page'", "arguments[0] === 'title' ? '#title' : arguments[0] === 'room' ? '#room' : '#page'").replace("'#drift', '#aside']", "'#drift', '#aside', '#order']").replace("['.name', '.side', '.desk'] : []", "['.name', '.side', '.desk'] : pane === '#room' ? ['.name', '.desk'] : []")
# 지난 대화의 두 줄(낮은 화면에서는 단추)과 펼친 판이 화면 안에 있고 다른 것을 덮지 않는지
HANG = """const [q, low] = arguments, s = document.getElementById('cv').getBoundingClientRect(), b = e => e.getBoundingClientRect(), f = document.querySelector(q), log = b(f.querySelector('.log')), word = b(f.elements.word), past = f.querySelector('.past'), out = [], hit = (a, b) => a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom;
if (log.height < 44 || log.left < s.left || log.right > s.right || log.top < s.top) out.push('지난 대화가 화면 밖'); if (low ? log.right > word.left || word.width < 150 : log.bottom > word.top) out.push('두 줄이 칸을 덮음'); if (!low && f.querySelectorAll('.log i').length !== 2) out.push('두 줄이 아님'); for (const e of document.querySelectorAll('.stay button')) if (hit(b(e), log)) out.push(e.textContent + '를 덮음');
f.querySelector('.log').click(); const p = b(past), o = past.querySelector('ol'), l = b(o.lastElementChild); if (p.top < s.top || p.left < s.left || p.right > s.right || p.bottom > s.bottom || p.bottom > word.top && p.top < word.bottom || p.height < 150) out.push('펼친 판 ' + [p.left, p.top, p.right, p.bottom].map(Math.round)); if (o.scrollWidth > o.clientWidth) out.push('펼친 판이 옆으로 넘침'); if (l.bottom > p.bottom) out.push('마지막 말이 안 보임'); return out;"""
SIZES = ((320, 568), (360, 780), (360, 664), (430, 740), (390, 844), (430, 932), (780, 360), (844, 390), (820, 1180), (1280, 800))


def look():
    """화면 크기 열 가지를 두 브라우저가 나눠 봄. 상대는 서버에 바로 넣은 셋 (이름이 긴 사람도)"""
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
            me.js('return minicar.refresh()'); me.wait("!document.getElementById('call').hidden"); time.sleep(.1); bad['title'] = me.js(FITS, 'title'); save('title', w, h); me.js(f"minicar.gather('{room.id}')"); me.wait("minicar.S.mode === 'room' && minicar.S.others.length === 3", 20); HUB.act({'k': keys[1], 'ready': True}); [HUB.act({'k': k, 'say': t}) for k, t in zip(keys, ('좋아', '여섯 살 때부터 이 차만 몰았으니까 오늘은 꼭 내가 이길 거야', 'ㅋㅋ'))]; time.sleep(.3); bad['room'] = me.js(FITS, 'room')
            bad['bubs'] = me.js("const s = document.getElementById('cv').getBoundingClientRect(), out = document.querySelector('#room .out').getBoundingClientRect(), all = [...document.querySelectorAll('.bub')]; return (all.length === 3 ? [] : ['말풍선 ' + all.length]).concat(all.filter(e => { const r = e.getBoundingClientRect(); return r.left < s.left || r.right > s.right || r.top < s.top || r.bottom > s.bottom || r.left < out.right && r.top < out.bottom; }).map(e => e.textContent))")
            save('room', w, h)
            LOW = me.js("return document.querySelector('.stage').classList.contains('low')"); bad['log'] = [] if LOW == ((w, h) in ((320, 568), (780, 360), (844, 390))) else [f'낮은 화면 {LOW}']
            me.js("minicar.live.log = [...arguments[0].map((t, i) => ({ n: 0, id: -1, name: arguments[1], say: t })), ...minicar.live.log]", [f'앞에 한 말 {i}' if i % 4 else '지난번에 한 말이 줄을 넘길 만큼 길면 어떻게 되는지도 봄' for i in range(12)], names[0]); bad['log'] += me.js(HANG, '#room .chat', LOW); time.sleep(.15); save('past', w, h); me.js("document.querySelector('#room .past button').click()")
            for q in (0, 2): HUB.act({'k': keys[q], 'ready': True})
            me.wait('!document.getElementById("ready").disabled'); me.js("minicar.live.tell({ ready: true })"); me.wait("minicar.S.mode === 'play' && minicar.S.clock > minicar.S.start + .3", 15); bad['play'] = me.js(FITS, 'play')
            for q in (0, 1): HUB.act({'k': keys[q], 'say': 5})
            me.js("minicar.pick(true)"); me.wait("document.querySelectorAll('#order em').length === 2"); bad['words'] = me.js("""const s = document.getElementById('cv').getBoundingClientRect(), box = e => e.getBoundingClientRect(), [talk, home, stop] = ['#talk', '#home', '#hud [data-do=pause]'].map(q => box(document.querySelector(q))), out = [];
                for (const e of document.querySelectorAll('#words, #words button, #order em')) { const r = box(e); if (r.left < s.left || r.right > s.right || r.top < s.top || r.bottom > s.bottom) out.push(e.textContent + ' 화면 밖'); if (e.scrollWidth > e.clientWidth + 1) out.push(e.textContent + ' 넘침'); }
                const w = box(document.getElementById('words')); if ([talk, home, stop].some(b => w.left < b.right && b.left < w.right && w.top < b.bottom && b.top < w.bottom)) out.push('말 판이 단추를 덮음'); if (home.bottom > talk.top || home.left !== talk.left) out.push('되돌아가기가 말하기 위에 없음'); for (const e of document.querySelectorAll('#order em')) { const r = box(e); if (r.right > home.left && r.bottom > home.top && r.top < talk.bottom) out.push('한 말이 단추에 닿음'); } for (const b of document.querySelectorAll('#words button')) if (box(b).height < 44) out.push('작은 단추'); return out;"""); save('words', w, h); me.js("minicar.pick(false)")
            save('play', w, h)
            me.js("minicar.open('pause')"); bad['pause'] = me.js(FITS, 'pause'); me.js("minicar.show('play')")
            run = room.race['run']; HUB.act({'k': keys[0], 'done': run, 'ms': 48210}); HUB.act({'k': keys[1], 'quit': 1})
            me.js("minicar.S.run.go -= 45000; minicar.S.laps.push(16, 16)"); time.sleep(.2); me.js("minicar.car.prog = 640 * 3 - 1; minicar.keys.ArrowUp = 1"); me.js("for (let i = 0; i < 200 && !minicar.S.over; i++) minicar.step(1 / 60); delete minicar.keys.ArrowUp"); me.wait("minicar.S.page === 'done'", 8); time.sleep(.2); bad['done'] = me.js(FITS, 'done')
            bad['done chat'] = me.js("""const box = q => document.querySelector(q).getBoundingClientRect(), hit = (a, b) => a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom, s = box('#cv'), c = [box('#chat-over input'), box('#chat-over [type=submit]')]; return [...document.querySelectorAll('.stay button')].filter(b => c.some(r => hit(r, b.getBoundingClientRect()))).map(b => b.textContent + ' 겹침').concat(c.some(r => r.bottom > s.bottom || r.left < s.left || r.right > s.right || r.height < 44) ? ['칸이 화면 밖'] : []);""")
            save('done', w, h); bad['done log'] = me.js(HANG, '#chat-over', LOW); time.sleep(.1); save('done-past', w, h); me.js("document.querySelector('#chat-over .past button').click()")
            for q in keys: HUB.act({'k': q, 'leave': 1})
            me.tap('.stay [data-do=title]'); me.wait("minicar.S.mode === 'title'")
            out[w, h] = {n: v[:4] for n, v in bad.items() if v}
        return out
    bad = {k: v for part in both(seen) for k, v in part.items() if v}; assert not bad, bad
    step('화면 크기 열 가지')


shots = os.environ.get('SHOTS')
phones = list(ThreadPoolExecutor(2).map(Phone, ('mama1', 'papa1')))
with _db() as c, c:      # 엄마는 거실을 다섯 번 달려 부엌까지 열려 있고, 아빠는 차를 살 동전이 있음
    c.executemany("INSERT INTO minicar_runs(user_id, run_id, track, ms, lap, medal, pay, car, created_at) VALUES(?, ?, 0, 599000, 199000, 3, 0, 'red', ?)", [(phones[0].id, f'run-old-{i}', storage._now()) for i in range(minicar.TRY)])
    minicar._row(c, phones[1].id); c.execute('UPDATE minicar_saves SET coins = 500 WHERE user_id = ?', (phones[1].id,))
try:
    what = sys.argv[1:] or ['room', 'race', 'chat', 'look']
    if 'room' in what: room()
    if 'race' in what: race()
    if 'chat' in what: chat()
    if 'look' in what: look()
    print('OK e2e_minicar_live', *what, flush=True)
finally:
    for p in phones: p.d.quit()
os._exit(0)
