"""게임 '까치네 과일청'(/games/kkachi/) 화면: 게임 목록에서 열기 → 손가락으로 떨어뜨려 합치기 → 병 흔들기 → 멈춤 → 나갔다가 이어서 담기
→ 넘치면 끝, 점수와 가족 선반 → 새로 시작하면 담던 병은 기록으로 → 다른 기기에서 더 담은 병 → 연결이 끊겼을 때 → 앱의 뒤로가기·탭 옮기기
→ 화면 크기마다 넘치거나 겹치지 않음 → PC 마우스와 키보드 → 어두운 화면과 네 철. 규칙 자체는 sim_kkachi.py, 서버 저장은 test_games_kkachi.py
둘로 나눠 동시에 돌리려면 python tests/e2e_kkachi.py play (앱까지), python tests/e2e_kkachi.py look (화면 크기부터)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import tempfile, threading, time, socket
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, accounts, kkachi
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
person = lambda login_id: accounts.user_for_token(common.member_login(login_id=login_id, features=['yeye', 'games']))['id']
JAR = [[8, 120, 440, -.6], [7, 264, 456, .4], [6, 346, 380, .2], [5, 60, 340, .1]]
ended = lambda n: {'made': [0, n] + [0] * 9, 'punch': 0, 'bonus': 0, 'long': 1, 'big': 4, 'drops': n * 2, 'secs': 300, 'jar': JAR}     # n점짜리 병
mom = person('mama1')
kkachi.finish(mom, 'run-mom-1', ended(700))

o = Options()
for a in ['--headless=new', '--window-size=390,844', '--mute-audio', '--screen-info={1600x1200}']:     # 가상 화면(기본 800×600)이 작으면 전체화면(game-full.js)이 됐을 때 그 아래를 누른 것이 창 밖으로 처리됨
    o.add_argument(a)
o.set_capability('goog:loggingPrefs', {'browser': 'ALL'})
d = Chrome(options=o)
me = accounts.user_for_token(common.member_login(d, BASE, 'namu1', ['yeye', 'games']))['id']
js, cdp = d.execute_script, d.execute_cdp_cmd
started = time.time()


def wait(cond, sec=8):
    end = time.time() + sec
    while time.time() < end:
        if js('return ' + cond):
            return
        time.sleep(.03)
    raise AssertionError(f'기다려도 안 됨: {cond} · 지금 {js("return typeof page === `undefined` ? location.href : [page, G.mode, G.wait, ov.textContent.slice(0, 200)]")}')


def touch(kind, *points):
    cdp('Input.dispatchTouchEvent', {'type': kind, 'touchPoints': [{'x': x, 'y': y} for x, y in points]})


def tap(sel):
    """그 단추를 화면에서 실제로 누름 (다른 것에 가려 있으면 눌리지 않음)"""
    x, y = js("const e = document.querySelector(arguments[0]); e.scrollIntoView({block: 'nearest'}); const r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]", sel)
    touch('touchStart', (x, y)); touch('touchEnd'); time.sleep(.05)


def load(path, ready='true'):
    for _ in range(4):      # 크롬이 막 떴을 때 첫 연결이 끊겨 오류 화면이 뜨는 일이 가끔 있음
        d.get(BASE + path)
        if js('return location.protocol') == 'http:':
            break
        time.sleep(.5)
    wait(ready)


def open_game(query=''):
    load('/games/kkachi/' + query, "typeof page !== 'undefined' && page === 'home' && ready")


def device(phone):
    cdp('Emulation.setTouchEmulationEnabled', {'enabled': phone, 'maxTouchPoints': 5})
    cdp('Emulation.setUserAgentOverride', {'userAgent': 'Mozilla/5.0 (%s) AppleWebKit/537.36 Chrome/159.0 Safari/537.36' % ('Linux; Android 15' if phone else 'Windows NT 10.0; Win64; x64')})


def as_app():
    """주소에 ?web이 없으면 YeYe홈 앱 안인 것처럼"""
    cdp('Page.addScriptToEvaluateOnNewDocument', {'source': "if (!location.search.includes('web')) window.LedgerApp = {}"})


def step(name):
    bad = [e['message'] for e in d.get_log('browser') if e['level'] == 'SEVERE' and 'favicon' not in e['message'] and 'ERR_INTERNET_DISCONNECTED' not in e['message']]
    assert not bad, (name, bad[:3])
    print(f'{time.time() - started:5.1f}s {name}', flush=True)


text = lambda sel: js("const e = document.querySelector(arguments[0]); return e ? e.innerText.replace(/\\s+/g, ' ').trim() : null", sel)
state = lambda: kkachi.state(me)
saved = lambda: state()['run']


def until(cond, sec=8):
    """서버 쪽이 그렇게 될 때까지 (PC가 바쁘면 저장이 늦게 닿음)"""
    end = time.time() + sec
    while not cond():
        assert time.time() < end, ('기다려도 안 됨', state())
        time.sleep(.03)


stored = lambda: until(lambda: (saved() or {}).get('seq') == js('return (run || held).seq'))     # 화면이 마지막으로 저장한 것이 서버에 닿을 때까지
at = lambda x: js('const r = cv.getBoundingClientRect(); return r.left + view.x + arguments[0] * view.s', x)     # 병 안의 가로 자리 → 화면 자리


def drop_at(x):
    """손가락으로 자리를 잡고 뗌"""
    wait('G.wait <= 0'); touch('touchStart', (195, 500)); touch('touchMove', (at(x), 480)); time.sleep(.05); touch('touchEnd')


def merge():
    """합쳐질 때까지 앵두를 같은 자리에 떨어뜨림 (다른 과일이 사이에 끼면 몇 알 더)"""
    n = js('return G.merges')
    for _ in range(10):
        wait('G.wait <= 0'); js('G.now = 0'); drop_at(20); time.sleep(.75)
        if js('return G.merges') > n:
            return
    raise AssertionError('합쳐지지 않음')


def score(n):
    """앵두를 n번 합친 것과 같은 점수의 병으로. 과일은 저마다 다른 넷만 남김 (굴러가던 것이 뒤늦게 합쳐져 점수가 달라지지 않게)"""
    js('fs = []; for (const f of [[6, 120, 440], [5, 264, 456], [4, 346, 380], [3, 60, 340]]) Object.assign(add(...f), {t: 1})')
    js('G.made = G.made.map((v, l) => l === 1 ? arguments[0] : 0); G.bonus = G.punch = 0; G.score = G.merges = arguments[0]; G.drops = arguments[0] * 2; G.long = 1', n)


# 서로 다른 큰 과일을 병 위로 넘치게 쌓음 (같은 것끼리 합쳐지면 작은 과일 없이 생긴 것이라 서버가 점수를 깎음)
SPILL = "fs = []; for (const [l, x, y, o] of [[9, 200, 437, 0], [10, 200, 258, 0], [8, 200, 70, 2.9], [7, 200, -70, 2.9]]) Object.assign(add(l, x, y), {t: 1, o});"
DONE = "page === 'over' && !document.getElementById('standing').textContent.includes('올리는')"


def play():
    device(phone=True)

    # ---- 게임 목록 → 처음 화면
    load('/games/', "document.getElementById('kkachi-play').textContent !== ''"); time.sleep(.4)
    assert text('#kkachi-status') == '새 게임을 시작해 보세요' and text('#kkachi-play') == '시작' and text('#kkachi-records') == ''
    assert js("return document.querySelector('#game-kkachi img').naturalWidth > 0")
    tap('#game-kkachi')
    wait("location.pathname === '/games/kkachi/' && typeof ready !== 'undefined' && ready")
    assert text('#panel .main') == '시작하기' and text('.shelf ol') == '1위 mama1 700점 나 아직 없어요', text('.shelf')
    assert js("return document.getElementById('site-top').offsetHeight > 0 && document.querySelector('.shelf img').naturalWidth > 0")
    step('처음 화면')

    # ---- 손가락으로 자리를 잡고 떼면 그 자리로 떨어지고, 같은 과일이 닿으면 합쳐짐
    tap('[data-do=begin]'); wait("page === 'play' && !demo && !want")
    assert js("return document.getElementById('site-top').offsetHeight") == 0 and text('#hint') == '손가락으로 자리를 잡고, 떼면 떨어져요'
    js('G.now = G.next = 0'); wait('G.wait <= 0')
    touch('touchStart', (195, 500)); touch('touchMove', (at(300), 480)); time.sleep(.1)
    assert abs(js('return aim') - 300) < 3 and js('return G.drops') == 0
    touch('touchMove', (at(120), 470)); touch('touchEnd'); time.sleep(.05)
    assert js('return G.drops') == 1 and abs(js('return fs[0].x') - 120) < 4 and not js("return document.getElementById('hint').classList.contains('on')")
    js('G.now = 0'); drop_at(120); wait('G.merges === 1')
    assert js('return [G.score, fs.length, fs[0].l]') == [1, 1, 1] and '합쳐졌어요' in text('#hint')
    wait("document.getElementById('score').textContent === '1'")
    # 흔들기 두 번
    tap('#shake'); assert js('return G.shakes') == 1 and text('#shakes') == '1'
    wait('G.shake <= 0'); tap('#shake'); wait("G.shakes === 0 && document.getElementById('shake').disabled")
    step('떨어뜨리기·합치기·흔들기')

    # ---- 게이지: 연달아 합치면 둘레의 고리가 차고, 가득 차면 다 쓴 흔들기가 하나 생김. 흔든 뒤 잠깐은 차지 않음
    ring = lambda: float(js("return $('shake').style.getPropertyValue('--p')"))
    PAIRS = "fs = []; for (const [l, x, y] of [[0, 150, 505], [0, 178, 505], [1, 164, 470], [2, 164, 425]]) Object.assign(add(l, x, y), {t: 1}); G.chain = 0;"
    wait('G.shake <= 0'); js('G.stir = 0; G.gauge = 0; ' + PAIRS); wait('G.chain >= 2 && G.gauge > 0')
    n = js('return G.gauge'); assert js('return G.shakes') == 0 and '연달아 합치면' in text('#hint') and js("return $('shake').disabled")
    wait('!drips.length'); time.sleep(.1); assert abs(ring() - js('return G.gauge') / 20) < .001 and ring() >= n / 20, (ring(), n)
    js('G.gauge = 19; ' + PAIRS); wait('G.shakes === 1'); time.sleep(.1)
    assert ring() == 1 and js("return $('shake').classList.contains('full') && !$('shake').disabled && pops.some(p => p.text === '흔들기 +1!')") and text('#shakes') == '1' and js('return G.gauge') < 5
    wait("!$('shake').classList.contains('full')")
    js('G.gauge = 0; G.shakes = 1'); tap('#shake'); js(PAIRS); n = js('return G.merges'); wait(f'G.merges >= {n} + 2'); assert js('return [G.shakes, G.gauge]') == [0, 0]
    js('G.gauge = 7')
    step('게이지')

    # ---- 소리: 뒤에서 미리 만들어 둔 것을 틂. 하는 동안 음악이 흐르고, 큰 과일이 나오면 악기가 늘고, 멈추면 잦아듦
    js("window.ear = AC.createAnalyser(); ear.fftSize = 8192; out.connect(ear); window.loud = () => { const b = new Float32Array(8192); ear.getFloatTimeDomainData(b); return b.reduce((m, v) => Math.max(m, Math.abs(v)), 0); };"
       "window.asked = []; const was = SOUND.music; SOUND.music = w => { asked.push(w.part); was(w); }")
    wait('loud() > .02')
    big = js('return G.big'); js('G.big = 5'); wait('asked.at(-1) === 1'); js('G.big = 9'); wait('asked.at(-1) === 2'); js('G.big = arguments[0]', big)
    for name, args in [('drop', '0'), ('hit', '8, 900, .3, true'), ('merge', '3, 1, 0'), ('merge', '9, 6, 0'), ('big', ''), ('punch', ''), ('call', ''), ('shake', ''), ('warn', '2.5'), ('over', ''), ('lid', 'false'), ('lid', 'true'), ('pick', '')]:
        js(f'SOUND.play.{name}({args})'); time.sleep(.05)
    tap('#pause'); wait("page === 'pause'"); wait('loud() < .003', 9)
    tap('[data-do=tune]'); assert js('return still') and text('[data-do=tune]') == '음악 꺼짐'
    tap('[data-do=go]'); wait("page === 'play'"); n = js('return asked.length'); time.sleep(.3); assert js('return asked.length') == n
    tap('#pause'); wait("page === 'pause'"); tap('[data-do=tune]'); tap('[data-do=go]'); wait("page === 'play'"); wait('loud() > .02')
    step('소리')

    # ---- 멈춤: 서버에 바로 저장, 소리 끔은 기억 → 나갔다가 새로 열어도 과일 자리까지 그대로
    wait('G.shake <= 0'); merge(); score(340); time.sleep(.8)
    tap('#pause'); wait("page === 'pause'"); stored()
    assert saved()['data']['score'] == 340, saved()
    t = js('return G.t'); time.sleep(.3); assert js('return G.t') == t
    tap('[data-do=mute]'); assert js('return quiet && out.gain.value === 0') and text('[data-do=mute]') == '소리 꺼짐'
    tap('[data-do=go]'); wait("page === 'play'"); tap('#pause'); wait("page === 'pause'")
    tap('[data-do=later]'); wait("page === 'home'")
    was = js('return held.data.f')
    assert text('#panel .main').startswith('이어서 담기 340점, 가장 큰 과일은 '), text('#panel')
    load('/games/', "document.getElementById('kkachi-play').textContent === '이어서'")
    assert text('#kkachi-status').startswith('담던 병: 340점, 가장 큰 과일 '), text('#kkachi-status')
    open_game()
    assert js('return quiet') and js('return held.data.f') == was
    tap('[data-do=resume]'); wait("page === 'play'")
    assert js('return [G.score, G.shakes, fs.length]') == [340, 0, len(was)] and js('return G.gauge') == js('return run.data.gauge') >= 7
    step('멈춤과 이어서 담기')

    # ---- 병이 넘치면 끝: 점수는 서버와 같고 선반에 내 병이 놓임
    js(SPILL); wait(DONE, 12)
    n, st = js('return G.score'), state()
    assert st['best'] == n and st['plays'] == 1 and st['run'] is None and text('.result h2') == '병이 가득 찼어요', (n, st['best'], st['run'])
    assert text('#standing').startswith('이번 주 가족 '), text('#standing')
    assert js("const i = document.querySelector('.jar img'); return i.naturalWidth > 100 && i.alt").endswith(f'{n:,}점')
    tap('[data-do=home]'); wait("page === 'home'")
    assert f'나 {n:,}점' in text('.shelf ol') and text('#panel .main') == '시작하기' and js("return document.querySelectorAll('.shelf li > img').length") == 2, text('.shelf')
    step('넘치면 끝')

    # ---- 새로 시작: 담던 병은 지금 점수로 기록에 남음 (멈춤 화면에서, 처음 화면에서)
    tap('[data-do=begin]'); wait("page === 'play' && !want"); merge(); score(2000); time.sleep(.7)
    tap('#pause'); wait("page === 'pause'"); tap('[data-do=again]'); wait("page === 'ask'"); tap('[data-do=yes]'); wait("page === 'play' && G.drops === 0"); until(lambda: state()['plays'] == 2)
    st = state(); assert st['plays'] == 2 and st['best'] == 2000 and [r['me'] for r in st['week']['rows']] == [True, False], st
    merge(); score(55); time.sleep(.7); tap('#pause'); wait("page === 'pause'"); tap('[data-do=later]'); wait("page === 'home'"); time.sleep(.2)
    tap('[data-do=anew]'); assert js('return page') == 'home' and text('[data-do=anew]').startswith('한 번 더 누르면 새로 시작해요')
    tap('[data-do=anew]'); wait("page === 'play'"); until(lambda: state()['plays'] == 3)
    with storage._db() as c:
        assert [r[0] for r in c.execute('SELECT score FROM kkachi_scores WHERE user_id = ? ORDER BY id', (me,))][1:] == [2000, 55]
    # 한 번도 못 합친 병은 기록하지 않음
    drop_at(200); time.sleep(.8); js('G.score = 0'); tap('#pause'); wait("page === 'pause'"); tap('[data-do=again]'); tap('[data-do=yes]'); time.sleep(.4)
    assert state()['plays'] == 3
    step('새로 시작')

    # ---- 다른 기기에서 그 병을 더 담았으면 이어 담으려 할 때 바로 알리고 그 병으로 바꿔 놓음. 끝냈으면 끝났다고 알림
    merge(); score(120); time.sleep(.7); tap('#pause'); wait("page === 'pause'"); tap('[data-do=later]'); wait("page === 'home'"); stored()
    run = saved()
    kkachi.save(me, run['id'], run['seq'] + 20, {**run['data'], 'score': 980})
    # 처음 화면을 15초 넘게 열어 두었으면 누르는 순간 상태도 새로 읽음. 그 답이 저장의 답보다 늦게 와도 알림이 남아 있어야 함
    js("seenAt = -1e6; window.late = 0; const real = window.fetch; window.fetch = async (u, o) => { const r = await real(u, o); if (!o || o.method !== 'POST') { while (!document.querySelector('.word')) await new Promise(f => setTimeout(f, 20)); await new Promise(f => setTimeout(f, 200)); window.fetch = real; setTimeout(() => window.late++, 100); } return r; }")
    tap('[data-do=resume]'); wait("page === 'home' && !!document.querySelector('.word')"); wait('late === 1')
    assert text('.word') == '다른 기기에서 더 담은 병이 있어요' and '980점' in text('#panel .main'), text('#panel')
    tap('[data-do=resume]'); wait("page === 'play'"); assert js('return G.score') == 980
    kkachi.finish(me, run['id'], ended(990))
    js('keep(true)'); wait("page === 'home' && !!document.querySelector('.word')")
    assert text('.word') == '이 병은 다른 기기에서 다 담았어요' and text('#panel .main') == '시작하기' and js("return store.get('run')") is None
    # 새로 담기 시작한 뒤에는 지난 알림이 안 나옴
    tap('[data-do=begin]'); wait("page === 'play' && !want"); tap('#pause'); wait("page === 'pause'"); tap('[data-do=later]'); wait("page === 'home'")
    assert text('.word') is None, text('#panel')
    step('다른 기기')

    # ---- 연결이 끊김: 담던 병과 결과를 이 기기에 두었다가, 다시 닿으면 한 번만 올림
    cdp('Network.enable', {})
    net = lambda off: cdp('Network.emulateNetworkConditions', {'offline': off, 'latency': 0, 'downloadThroughput': -1, 'uploadThroughput': -1})
    tap('[data-do=begin]'); wait("page === 'play' && !want"); merge(); score(3000)
    plays = state()['plays']
    net(True); js(SPILL); wait(DONE, 12)
    n = js('return G.score')
    assert '연결되면 올릴게요' in text('#standing') and js("return store.get('unsent').length") == 1 and state()['plays'] == plays
    assert text('.result h2') == '최고 기록이에요!'
    tap('[data-do=home]'); wait("page === 'home'"); net(False)
    js("seenAt = -1e6; window.appTabHidden()"); time.sleep(.1); js("window.dispatchEvent(new Event('online'))")
    wait("store.get('unsent').length === 0"); time.sleep(.2)
    st = state(); assert st['plays'] == plays + 1 and st['best'] == n and st['run'] is None, st
    tap('[data-do=begin]'); wait("page === 'play' && !want"); merge(); js('keep(true)'); stored()
    net(True); score(777); js('pause()'); wait("page === 'pause'"); time.sleep(.2); net(False)
    assert saved()['data']['score'] != 777
    open_game(); assert '777점' in text('#panel .main') and saved()['data']['score'] == 777, text('#panel')
    step('연결이 끊겼을 때')

    # ---- 앱: 탭을 옮기면 멈추고 저장, 뒤로가기는 멈춤 → 처음 화면 → 게임 목록(앱이 처리)
    tap('[data-do=resume]'); wait("page === 'play'")
    js('window.appTabHidden()'); assert js("return page === 'pause' && window.appGesture(1, 1) === ''")
    tap('[data-do=again]'); assert js('return window.ledgerBack()') is True and js('return page') == 'pause'
    tap('[data-do=go]'); wait("page === 'play'")
    assert js('return window.ledgerBack()') is True and js('return page') == 'pause'
    assert js('return window.ledgerBack()') is True and js('return page') == 'home' and js('return window.ledgerBack()') is False
    as_app(); open_game()
    assert js("return document.getElementById('site-top').offsetHeight") == 0 and text('.to-list') == '‹ 게임'
    step('앱')


def look():
    # ---- 화면 크기마다: 가로로 넘치지 않고, 눌러야 할 단추가 화면 안에 있고, 제목·병·판이 겹치지 않음
    #      처음 화면은 가장 길 때로: 담던 병이 있고, 선반에 넷(나는 다섯째)과 지난주 1등이 있음
    device(phone=True); as_app()
    with storage._db() as c, c:      # play에서 낸 내 기록은 비움
        c.execute('DELETE FROM kkachi_scores WHERE user_id = ?', (me,))
    for i, name in enumerate(('papa1', 'kid01', 'gran1')):
        kkachi.finish(person(name), f'run-{name}', ended(500 + i))
    kkachi.finish(mom, 'run-mom-0', ended(1500))
    with storage._db() as c, c:
        c.execute("UPDATE kkachi_scores SET created_at = datetime(created_at, '-7 days') WHERE run_id = 'run-mom-0'")
    kkachi.finish(me, 'run-look-1', ended(9))
    LOOK = {'home': "begin(); demo = false; for (const f of arguments[0]) Object.assign(add(f[0], f[1], f[2]), {t: 1}); G.drops = 9; G.score = 12345; keep(true); pause(); DO.later()", 'play': 'resume()', 'pause': 'pause()', 'ask': 'DO.again()',
            'over': "DO.go(); G.made[1] = 99; G.score = 12345; G.mode = 'over'; for (let i = 0; i < 2; i++) Object.assign(add(5, 100 + i * 200, -30), {t: 2, o: 3}); finish()"}
    for query in ('', '?web'):      # 앱, 브라우저(위쪽 바가 있음)
        open_game(query)
        assert js("return document.querySelectorAll('.shelf li').length") == 4 and '5위 나' in text('.shelf') and '지난주 1등은 mama1' in js("return document.querySelector('.shelf').textContent")
        for w, h in ((360, 640), (390, 844), (844, 390), (820, 1180), (1280, 800)):
            cdp('Emulation.setDeviceMetricsOverride', {'width': w, 'height': h, 'deviceScaleFactor': 1, 'mobile': False})
            wait(f'innerWidth === {w} && view.w === {w} && view.h === {h}')
            for name, go in LOOK.items():
                js(go, JAR); wait(f"page === '{name}'"); time.sleep(.04)
                if name == 'play':      # 흔들기 단추가 화면 안에 있고, 과일 줄·병과 겹치지 않음
                    lap = js("const b = $('shake').getBoundingClientRect(), o = $('order').getBoundingClientRect(), v = want || view; return [b.right + 5 <= innerWidth && b.bottom + 5 <= innerHeight, wideNow() ? b.left - (v.x + W * v.s) : b.left - o.right, b.top - (v.y + H * v.s), wideNow()]")
                    assert lap[0] and lap[1] > 4 and (lap[3] or lap[2] > 0), (w, h, query, lap)
                over, low, top, bottom = js("""const r = [...ov.querySelectorAll('button')].map(b => b.getBoundingClientRect()), v = want || view;
                    return [Math.max(document.documentElement.scrollWidth - innerWidth, ov.scrollWidth - ov.clientWidth), Math.max(0, ...r.map(b => b.bottom - innerHeight)), v.y, v.y + (H + 15) * v.s]""")
                assert over <= 0 and low <= 0 and top > 0 and bottom <= h, (w, h, query, name, over, low, top, bottom)
                if name == 'home':
                    lap = js("""const t = $('title').getBoundingClientRect(), p = $('panel').getBoundingClientRect(), v = want || view;
                        return [t.bottom - p.top, wideNow() ? p.right - v.x : Math.max(t.bottom - v.y, v.y + H * v.s - p.top), v.s]""")
                    assert lap[0] <= 1 and lap[1] <= 0 and lap[2] > .2, (w, h, query, lap)
            js('home()')
        step('화면 크기 ' + (query or '앱'))
    cdp('Emulation.clearDeviceMetricsOverride', {})

    # ---- PC: 마우스를 따라오고 누르면 떨어짐, 방향키와 스페이스, S로 흔들기, Esc·P로 멈춤
    device(phone=False); d.set_window_size(1280, 800)
    open_game('?web'); js('held = null; begin()'); wait('G.wait <= 0 && !want')
    assert text('#hint').startswith('마우스로 자리를 잡고')
    a = ActionChains(d, duration=0); a.w3c_actions.pointer_action.move_to_location(int(at(300)), 400); a.perform()
    assert abs(js('return aim') - 300) < 3 and js('return G.drops') == 0
    a = ActionChains(d, duration=0); a.w3c_actions.pointer_action.click(); a.perform(); wait('G.drops === 1')
    x = js('return aim'); ActionChains(d).key_down(Keys.ARROW_LEFT).perform(); time.sleep(.3); ActionChains(d).key_up(Keys.ARROW_LEFT).perform()
    assert js('return aim') < x - 40; wait('G.wait <= 0')
    send = lambda k: ActionChains(d).send_keys(k).perform()
    send(' '); wait('G.drops === 2'); send('s'); assert js('return G.shakes') == 1
    send(Keys.ESCAPE); assert js('return page') == 'pause'
    send('p'); assert js('return page') == 'play'
    js("Object.defineProperty(document, 'hidden', { get: () => true, configurable: true }); document.dispatchEvent(new Event('visibilitychange'))"); assert js('return page') == 'pause'
    step('마우스와 키보드')

    # ---- 밝은·어두운 화면이 바로 바뀌고, 네 철의 풍경이 저마다 다름
    js('delete document.hidden; wakeUp()')
    paint = "const c = document.createElement('canvas'); c.width = c.height = 30; const x = c.getContext('2d'); x.drawImage(back, 0, 0, 30, 30); return [...new Uint32Array(x.getImageData(0, 0, 30, 30).data.buffer)].join()"
    day = js(paint); js("document.documentElement.classList.toggle('theme-dark')"); wait('dark === document.documentElement.classList.contains("theme-dark")'); time.sleep(.1)
    assert js(paint) != day
    seen = set()
    for month in (3, 6, 9, 0):
        k = cdp('Page.addScriptToEvaluateOnNewDocument', {'source': f'Date.prototype.getMonth = () => {month}'})['identifier']
        open_game('?web'); time.sleep(.3); seen.add(js(paint)); cdp('Page.removeScriptToEvaluateOnNewDocument', {'identifier': k})
    assert len(seen) == 4, len(seen)
    step('어두운 화면과 네 철')


try:
    part = sys.argv[1] if len(sys.argv) > 1 else ''
    if part != 'look':
        play()
    if part != 'play':
        look()
    print('OK e2e_kkachi')
finally:
    d.quit()
    srv.shutdown()
