"""게임 '구름섬 날씨지기'(/games/skyisle/) 화면: 게임 목록에서 열기 → 카드를 누르거나 끌어 친구 부르기 → 겹쳐서 진화하고 갈래 고르기 → 하늬 걷기·연·날씨·덩굴 → 무리를 막고 저장
→ 나갔다가 이어서 하기 → 이기면 별과 조각, 다음 판 → 섬 가꾸기 → 지면 결과 → 다른 기기 → 연결이 끊겼을 때 → 앱의 뒤로가기·탭 옮기기
→ 화면 크기마다 넘치거나 가려지지 않음 → PC 마우스와 자판 → 한 장면을 그리는 시간. 규칙과 난이도는 sim_skyisle.py, 서버 저장은 test_games_skyisle.py
다섯으로 나눠 동시에 돌리려면 python tests/e2e_skyisle.py play (앱까지), more (함께 갈 친구와 영웅 고르기, 번개 봉우리와 눈꽃 고원), last (폭풍의 눈, 마무리 장면, 끝없는 하늘), sizes (앱의 화면 크기), rest (브라우저의 화면 크기부터 끝까지)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import tempfile, threading, time, socket
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, accounts, skyisle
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
WAVES = [w for _, w in skyisle.STAGES]
won = lambda stage, hp=20: {'stage': stage, 'waves': WAVES[stage], 'hp': hp, 'win': True, 'kills': 60, 'secs': 400}
mom = person('mama1')
for i in range(3):
    skyisle.finish(mom, f'run-mom-{i}', won(i))

o = Options()
for a in ['--headless=new', '--window-size=390,844', '--mute-audio', '--screen-info={1600x1200}', '--use-angle=d3d11', '--enable-gpu', '--ignore-gpu-blocklist', '--disable-direct-composition']:
    o.add_argument(a)
o.set_capability('goog:loggingPrefs', {'browser': 'ALL'})
d = Chrome(options=o)
me = accounts.user_for_token(common.member_login(d, BASE, 'namu1', ['yeye', 'games']))['id']
js, cdp = d.execute_script, d.execute_cdp_cmd
started = time.time()


def wait(cond, sec=8):
    end = time.time() + sec
    while time.time() < end:
        if js(f'return !!({cond})'):
            return
        time.sleep(.03)
    raise AssertionError(f'기다려도 안 됨: {cond} · 지금 {js("return typeof page === `undefined` ? location.href : [page, live, war && [war.phase, war.w, war.gold], ready, online, ov.textContent.slice(0, 200)]")}')


def until(ok, sec=6):
    """서버에 닿을 때까지 (저장은 기다리지 않고 보내므로)"""
    end = time.time() + sec
    while not ok():
        assert time.time() < end, '서버에 닿지 않음'
        time.sleep(.05)


def touch(kind, *points):
    cdp('Input.dispatchTouchEvent', {'type': kind, 'touchPoints': [{'x': p[0], 'y': p[1], 'id': i} for i, p in enumerate(points)]})


def middle(sel):
    at = lambda: js("const e = document.querySelector(arguments[0]); if (!e) return null; e.scrollIntoView({block: 'nearest'}); const r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]", sel)
    end, was = time.time() + 3, at()
    while time.time() < end:      # 막 나타났거나 글꼴이 늦게 와서 자리가 옮겨지는 중이면, 멈춘 뒤에
        time.sleep(.03)
        now = at()
        if now and now == was and not js("const o = document.getElementById('ov'); return !!o && o.getAnimations({ subtree: true }).some(a => a.playState === 'running' && a.effect.getComputedTiming().endTime < 1e6)"):      # 떠오르는 동작이 아직 첫 자리에 있을 수도 있음
            return now
        was = now
    raise AssertionError(f'누를 단추가 없음: {sel}')


def poke(p):
    touch('touchStart', p)
    touch('touchEnd')
    time.sleep(.07)


tap = lambda sel: poke(middle(sel))      # 그 단추를 화면에서 실제로 누름 (다른 것에 가려 있으면 눌리지 않음)


def drag(a, b):
    touch('touchStart', a)
    for i in range(1, 6):
        touch('touchMove', [a[k] + (b[k] - a[k]) * i / 5 for k in (0, 1)])
    time.sleep(.06)
    touch('touchEnd')
    time.sleep(.07)


LIFT = 26      # 끄는 친구는 손가락보다 이만큼 위에 보임
pad = lambda i: js("const p = war.pads[arguments[0]], r = cv.getBoundingClientRect(), [x, y] = toScreen(p.x, p.y - (p.mate ? 14 : 0)); return [r.x + x, r.y + y]", i)
onto = lambda i: [pad(i)[0], pad(i)[1] + LIFT]
team = lambda: js("return war.pads.filter(p => p.mate).map(p => [p.mate.k, p.mate.stage, p.mate.end, p.i])")
gold = lambda: js('return war.gold')
WIN = "war.queue = []; for (const f of [...war.foes]) { f.hp = 0; war.fell(f); } war.foes = []; war.queue = []"      # 이 무리의 먹구름단을 모두 쓰러뜨림


def load(path, ready='true'):
    for _ in range(4):      # 크롬이 막 떴을 때 첫 연결이 끊겨 오류 화면이 뜨는 일이 가끔 있음
        d.get(BASE + path)
        if js('return location.protocol') == 'http:':
            break
        time.sleep(.5)
    wait(ready, 15)


OPEN = "typeof ready !== 'undefined' && ready && document.body.classList.contains('ready')"
open_game = lambda query='': load('/games/skyisle/' + query, OPEN)


def device(phone):
    cdp('Emulation.setTouchEmulationEnabled', {'enabled': phone, 'maxTouchPoints': 5})
    cdp('Emulation.setUserAgentOverride', {'userAgent': 'Mozilla/5.0 (%s) AppleWebKit/537.36 Chrome/159.0 Safari/537.36' % ('Linux; Android 15' if phone else 'Windows NT 10.0; Win64; x64')})


def as_app():
    """주소에 ?web이 없으면 YeYe홈 앱 안인 것처럼"""
    cdp('Page.addScriptToEvaluateOnNewDocument', {'source': "if (!location.search.includes('web')) window.LedgerApp = {}"})


def step(name):
    bad = [e['message'] for e in d.get_log('browser') if e['level'] == 'SEVERE' and not any(k in e['message'] for k in ('favicon', 'ERR_INTERNET_DISCONNECTED', 'navigator.vibrate'))]
    assert not bad, (name, bad[:3])
    print(f'{time.time() - started:5.1f}s {name}', flush=True)


text = lambda sel: js("const e = document.querySelector(arguments[0]); return e ? e.innerText.replace(/\\s+/g, ' ').trim() : null", sel)
state = lambda: skyisle.state(me)
kept = lambda: state()['run']


def play():
    device(phone=True)
    # ---- 게임 목록과 대시보드에서
    load('/games/', "document.getElementById('skyisle-status')")
    assert js("const i = document.querySelector('#game-skyisle img'); return i.getAttribute('src').startsWith('/skyisle/card.webp')")
    js("document.getElementById('game-skyisle').click()")
    wait(OPEN, 15)
    assert js('return location.pathname') == '/games/skyisle/' and text('#leave') == '시작하기 첫 바람 언덕, 무리 6개' and text('#row').startswith('0 섬 가꾸기')
    tap('[data-stage="1"]')
    assert '먼저 지켜 주세요' in text('#toast')
    tap('[data-do=rank]')
    assert 'mama1' in text('#ov')
    tap('[data-do=close]')
    step('첫 화면')

    # ---- 첫 판: 안내대로 카드를 누르고 자리를 누름. 끌어다 놓아도 됨
    tap('[data-do=begin]')
    wait('live && war')
    wait("/친구 카드를 눌러/.test(document.getElementById('say').innerText)")
    assert len(set(js('return war.cards'))) == 3 and gold() == 170 and text('#next') == '시작'
    until(lambda: kept() and kept()['data']['stage'] == 0)
    js("war.cards = ['sun', 'sun', 'wind']")
    time.sleep(.05)
    tap('[data-card="0"]')
    assert js('return hand.card') == 0
    wait("/밝게 빛나는 자리/.test(document.getElementById('say').innerText)")
    poke(pad(6))
    assert team() == [['sun', 0, None, 6]] and gold() == 115, (team(), gold())
    js("war.cards[1] = 'sun'")
    time.sleep(.05)
    drag(middle('[data-card="1"]'), onto(6))      # 같은 친구 위로 끌면 바로 진화
    assert team() == [['sun', 1, None, 6]] and gold() == 60, (team(), gold())
    js("war.cards[2] = 'wind'")
    time.sleep(.05)
    drag(middle('[data-card="2"]'), onto(8))
    assert team() == [['sun', 1, None, 6], ['wind', 0, None, 8]] and gold() == 10, (team(), gold())
    tap('[data-card="0"]')
    assert '모자라요' in text('#toast') and js('return hand.card') == -1
    js("war.gold = 500; war.stand('sun', 1, null, war.pads[7])")
    drag(pad(8), onto(9))      # 빈 자리로 옮기기
    assert [t[3] for t in team() if t[0] == 'wind'] == [9]
    drag(pad(9), onto(7))      # 다른 친구와는 자리를 바꿈
    assert [t[3] for t in team() if t[0] == 'wind'] == [7] and ['sun', 1, None, 9] in team(), team()
    drag(pad(9), onto(6))      # 둘째 모습끼리 겹치면 두 갈래
    wait("page === 'bloom'")
    assert '햇갈기가 진화해요!' in text('#ov') and '태양왕' in text('#ov') and '노을갈기' in text('#ov')
    assert any(t[:3] == ['sun', 2, None] for t in js("return store.get('run').data.team"))      # 고르기 전에 창이 닫혀도 다시 물어봄
    open_game()
    tap('[data-do=resume]')
    wait("page === 'bloom'")
    time.sleep(.45)
    tap('[data-end="1"]')
    assert ['sun', 2, 1, 6] in team() and js("return page") == ''
    step('부르고 겹치고 진화')

    # ---- 친구 고르기·보내기, 빈 자리부터 고르기, 다시 뽑기
    poke(pad(7))
    wait("stage.classList.contains('picked')")
    assert text('#mate').startswith('휘담비') and '보내기' in text('#mate')
    was = gold()
    tap('[data-do=sell]')
    assert gold() > was and not any(t[3] == 7 for t in team())
    poke(pad(7))
    assert js('return hand.spot === war.pads[7]')
    js("war.cards[0] = 'rain'")
    time.sleep(.05)
    tap('[data-card="0"]')
    assert ['rain', 0, None, 7] in team()
    was = gold()
    tap('[data-do=reroll]')
    assert gold() == was - 10
    # ---- 하늬는 누른 땅으로 걷고, 연은 싸울 때만
    x, y = js("const [x, y] = toScreen(330, 480), r = cv.getBoundingClientRect(); return [r.x + x, r.y + y]")      # 자리에서 먼 땅
    poke([x, y])
    wait('war.hero.y < 560')
    tap('#kite')
    assert '먹구름단이 올 때' in text('#toast')
    tap('#next')
    assert js('return war.phase') == 'fight' and js("return document.getElementById('next').disabled")
    wait('war.foes.length > 1')
    js('for (const f of war.foes) f.s = 330; war.hero.x = war.hero.tx = 240; war.hero.y = war.hero.ty = 330')
    wait('war.foes.some(f => Math.hypot(f.x - war.hero.x, f.y - war.hero.y) < 84)')
    tap('#kite')
    assert js('return war.hero.skill') > 24, js('return war.hero.skill')
    tap('#speed')
    assert text('#speed') == 'x2' and js('return speed') == 2
    tap('#speed')
    js(WIN)
    wait("war.phase === 'ready' && war.w === 1")
    until(lambda: kept()['data']['w'] == 1)
    assert '다음 무리' in text('#next') and '바람' in text('#fore')
    # ---- 날씨 부르기: 이번 무리만, 한 판에 한 번
    tap('#call')
    assert js("return page") == 'wx' and js("return document.querySelector('[data-sky=wind]').disabled")
    tap('[data-sky=snow]')
    assert js('return [war.sky, war.calls]') == ['snow', 1] and '부른 날씨 눈' in text('#fore')
    tap('#call')
    assert js('return page') == ''
    step('싸움')

    # ---- 나갔다가 이어서. 다른 기기(이 기기의 사본이 없음)에서도 같은 자리
    before = team()
    tap('#stop')
    assert '무리 2 / 6' in text('#ov')
    tap('[data-do=later]')
    wait('!live')
    assert text('#leave').startswith('이어서 하기 첫 바람 언덕, 무리 2 / 6')
    until(lambda: kept()['data']['called'] == 'snow')
    js('localStorage.clear()')
    open_game()
    tap('[data-do=resume]')
    wait('live && war')
    assert team() == before and js('return [war.w, war.sky, war.calls]') == [1, 'snow', 1]
    load('/games/', "/무리/.test(document.getElementById('skyisle-status').innerText)")
    assert '첫 바람 언덕, 2번째 무리' in text('#skyisle-status')
    # ---- 이기면 별·조각·다음 판
    open_game()
    tap('[data-do=resume]')
    wait('live && war')
    js('war.w = 5; war.secs = 300; war.called = null; war.keep()')
    tap('#next')
    wait('war.foes.length')
    js(WIN)
    wait("page === 'over'")
    assert '첫 바람 언덕을 지켰어요!' in text('#ov') and js("return document.querySelectorAll('.big .on').length") == 3
    wait("document.querySelector('#onward [data-play]')")
    assert '+85' in text('#won') and state()['open'] == 2 and state()['shards'] == 85 and kept() is None and '찌릿염' in text('#word'), text('#ov')
    time.sleep(.4)
    tap('#onward [data-play]')
    wait('live && war && war.stage === 1')
    # ---- 지면
    js('war.w = 2; war.secs = 90; war.keep()')
    tap('#next')
    wait('war.foes.length')
    js('war.hp = 1; war.foes[0].s = 1e5')
    wait("page === 'over'")
    assert '샘이 흐려졌어요' in text('#ov')
    wait("/\\+6/.test(document.getElementById('won').innerText)")
    until(lambda: state()['shards'] == 91)
    time.sleep(.4)
    tap('#onward [data-do=grow]')
    wait("page === 'isle'")
    tap('[data-grow=jar]')
    until(lambda: state()['isle']['jar'] == 1)
    wait("/41/.test(document.querySelector('.won.small').innerText)")
    assert js("return [...document.querySelectorAll('[data-grow]')].every(b => b.disabled)")
    tap('[data-do=close]')
    step('결과와 섬 가꾸기')

    # ---- 새 판: 가꾼 만큼 빗방울이 더. 다른 기기에서 더 나아가면 여기서는 멈추고 그것부터
    tap('[data-stage="1"]')
    tap('[data-do=begin]')
    wait('live && war')
    assert gold() == 190
    until(lambda: kept())
    r = kept()
    skyisle.save(me, r['id'], 900, {**r['data'], 'w': 4})
    js('keep(true)')
    wait("!live")
    assert '더 나아간 판' in text('#toast') and '무리 5 / 7' in text('#leave')
    skyisle.finish(me, r['id'], {'stage': 1, 'waves': 4, 'hp': 0, 'win': False, 'kills': 9, 'secs': 100})
    tap('[data-do=resume]')
    wait("!live && /다른 기기에서 끝났어요/.test(document.getElementById('toast').innerText)")
    assert state()['plays'] == 3
    # ---- 새로 시작: 하던 판은 막아 낸 만큼 조각을 받음
    js("begin(0)")
    wait('live && war')
    js('war.w = 3; war.secs = 60; war.keep(); keep(true); DO.later()')
    tap('[data-do=anew]')
    was = state()['shards']
    tap('[data-do=yes]')
    until(lambda: state()['shards'] == was + 9 and not kept())
    step('다른 기기')

    # ---- 연결이 끊겨도 계속하고, 끝난 판은 연결되면 한 번만 올림
    tap('[data-stage="1"]')
    tap('[data-do=begin]')
    wait('live && war')
    plays = state()['plays']
    cdp('Network.enable', {})
    cdp('Network.emulateNetworkConditions', {'offline': True, 'latency': 0, 'downloadThroughput': 0, 'uploadThroughput': 0})
    js('war.w = 6; war.secs = 300; war.keep()')
    tap('#next')
    wait('war.foes.length')
    js(WIN)
    wait("page === 'over' && /닿지 않아요/.test(document.getElementById('word').innerText)")
    time.sleep(.4)
    tap('[data-do=isleward]')
    wait('!live')
    assert state()['plays'] == plays
    cdp('Network.emulateNetworkConditions', {'offline': False, 'latency': 0, 'downloadThroughput': -1, 'uploadThroughput': -1})
    d.get_log('browser')
    open_game()
    assert state()['plays'] == plays + 1 and state()['open'] == 3 and js("return store.get('unsent', []).length") == 0
    assert js('return me.open') == 3
    # 누구 것인지 모르는 채 이 기기에 남은 판이 아직 안 열린 판이면 버리고 그대로 이어감
    js("store.set('run', { who: 0, id: 'run-stray-1', seq: 4, data: War.fresh(9, NOISLE) })")
    js("const r = store.get('run'); r.data.cards = ['sun', 'rain', 'wind']; store.set('run', r)")
    open_game()
    assert js("return [online, saved, store.get('run')]") == [True, None, None] and kept() is None
    d.get_log('browser')      # 받지 않은 저장(400)
    step('끊겼다가 이어짐')

    # ---- 앱: 위쪽 바 없이 '‹ 게임', 뒤로가기는 한 겹씩, 다른 탭으로 옮기면 멈춤
    as_app()
    open_game()
    assert js("return document.getElementById('site-top').offsetHeight") == 0 and js("return document.querySelector('a.to-list').offsetHeight") > 0
    tap('[data-do=begin]')
    wait('live && war')
    js("take(0)")
    back = lambda: js('return window.ledgerBack()')
    assert back() is True and js('return hand.card') == -1
    assert back() is True and js('return page') == 'pause'
    assert back() is True and not js('return live') and back() is False
    tap('[data-do=book]')
    assert back() is True and js('return page') == ''
    tap('[data-do=resume]')
    wait('live && war')
    js('window.appTabHidden()')
    assert js('return page') == 'pause' and js('return asleep')
    tap('[data-do=close]')
    wait('!asleep && page === ""')
    step('앱')


def more():
    """열두 판을 지킨 뒤: 새 친구와 영웅을 만나고, 판마다 다섯을 골라 가고, 번개 바위·얼음길·새 공격이 화면에서 오류 없이 돎"""
    device(phone=True)
    as_app()
    for i in range(11):
        skyisle.finish(me, f'run-more-{i}', won(i))
    open_game()
    assert js("return document.querySelectorAll('#land i').length") == 6 and js('return me.open') == 12
    # 지역은 화살표로 넘기거나 판을 옆으로 밀어서 넘김. 끝에서 더 가면 반대쪽 끝. 위아래로 민 것은 넘기지 않음
    x, y = middle('#land')
    assert text('#land') == '비 오는 숲'
    for go, want in ((lambda: tap('#land-next'), '번개 봉우리'), (lambda: drag([x + 80, y], [x - 80, y + 8]), '눈꽃 고원'), (lambda: drag([x - 80, y], [x + 80, y]), '번개 봉우리'), (lambda: drag([x, y], [x + 30, y + 90]), '번개 봉우리'),
                     (lambda: tap('#land-prev'), '비 오는 숲'), (lambda: tap('#land-prev'), '구름 들판'), (lambda: tap('#land-prev'), '끝없는 하늘'), (lambda: tap('#land-next'), '구름 들판')):
        go()
        assert text('#land') == want, (text('#land'), want)
    assert js("return document.querySelectorAll('#land .on').length") == 1 and js("return document.getElementById('land-next').getAttribute('aria-label')") == '비 오는 숲 보기'
    tap('#land-next')
    js("DO.begin()")      # 아직 고를 것이 없으면 바로 시작
    wait('live && war && war.stage === 11')
    assert js('return [war.five.length, war.who]') == [5, 'hani']
    js('war.w = 14; war.secs = 700; war.keep()')
    tap('#next')
    wait('war.foes.length')
    js(WIN)
    wait("page === 'over' && document.querySelector('#onward [data-play]')")
    assert '깜빡반디와 영웅 우르가' in text('#word') and '번개 봉우리가 열렸어요' in text('#word') and state()['open'] == 13, text('#word')
    time.sleep(.4)
    # ---- 다음 판: 누구와 갈지 먼저 고름
    tap('#onward [data-play]')
    wait("page === 'team'")
    on = lambda: js("return [...document.querySelectorAll('.mate.on')].map(b => b.dataset.mate)")
    assert len(on()) == 5 and js("return document.querySelectorAll('.mate').length") == 10 and js("return document.querySelectorAll('.mate:not([disabled])').length") == 6 and js("return document.querySelectorAll('.man').length") == 2
    if 'fly' in on():
        tap('[data-mate=bolt]')      # 같은 날씨끼리 바뀜
    tap('[data-mate=fly]')
    assert 'fly' in on() and 'bolt' not in on() and len(on()) == 5, on()
    tap('[data-mate=sun]')
    assert len(on()) == 4 and js("return document.querySelector('[data-do=depart]').disabled")
    tap('[data-mate=sun]')
    tap('[data-man=uru]')
    assert '북' in text('#ov .art')
    tap('[data-do=depart]')
    wait('live && war && war.stage === 12')
    assert js('return war.who') == 'uru' and js('return war.five.includes("fly")') and js('return war.pads.filter(p => p.rod).length') == 2 and '번개 바위' in text('#say')
    until(lambda: kept() and kept()['data']['who'] == 'uru' and 'fly' in kept()['data']['five'])
    open_game()      # 이어서 해도 같은 친구와 영웅
    tap('[data-do=resume]')
    wait('live && war')
    assert js('return [war.who, war.five.includes("fly")]') == ['uru', True]
    step('함께 갈 친구 고르기')

    # ---- 새 친구 다섯의 모든 모습이 새 먹구름단 여섯과 싸움. 우르의 북은 둘레 친구를 신나게
    js('''home(); saved = null; begin(12)''')
    wait('live && war')
    FIGHT = '''const [ks, st, end, foes] = arguments; war.gold = 900; war.pads.forEach(p => { p.mate = null; }); war.pads.slice(0, 10).forEach((p, i) => war.stand(ks[i % ks.length], st, st > 1 ? end : null, p)); war.lone();
        if (war.phase === 'ready') war.begin(); war.queue = []; war.foes = []; war.hp = war.max = 1e6; foes.forEach((k, i) => war.enter({ k, way: i % war.paths.length }, 120 + i * 45)); for (const f of war.foes) f.hp = f.most = f.most * 4;'''
    new = ['fly', 'quill', 'glide', 'hare', 'duck']
    foes = ['beetle', 'bat', 'ball', 'jelly', 'boar', 'mammoth', 'cloud', 'whale', 'turtle']
    for st, end in ((0, 0), (1, 0), (2, 0), (2, 1)):
        js(FIGHT, new, st, end, foes)
        time.sleep(1.6)
        assert js('return war.foes.some(f => f.hp < f.most) || war.foes.length < 9'), (st, end)
    for who, check in (('uru', 'war.mates.some(m => m.thrill > 0)'), ('sobok', '!!war.wall'), ('hani', 'war.foes.some(f => f.air > 0)')):
        js("war.who = arguments[0]; war.H = HEROES[war.who]; const f = arguments[0] === 'uru' ? war.mates[0] : war.foes.find(f => !f.F.fly && !f.F.boss); war.hero.x = war.hero.tx = f.x + 20; war.hero.y = war.hero.ty = f.y; war.hero.skill = 0; war.kite()", who)
        assert js(f'return {check}'), who
        time.sleep(.5)
    step('새 친구와 영웅의 싸움')
    # ---- 얼음길: 해가 뜨면 녹음. 매머드의 눈보라는 친구를 느리게
    for i in range(12, 18):
        skyisle.finish(me, f'run-more-{i}', won(i))
    open_game()
    js('''home(); saved = null; begin(18)''')
    wait('live && war')
    assert '얼음' in text('#say')
    js(FIGHT, new, 2, 0, foes)
    js('war.foes.find(f => f.k === "mammoth").skill = 0; war.foes.find(f => f.k === "boar").skill = 0')
    wait('war.cold > 0')
    time.sleep(1.2)
    fast = js('''const f = war.foes.find(f => f.F.fly !== true && !f.F.boss) || war.foes[0], out = []; war.pads.forEach(p => { p.mate = null; }); war.zones = []; war.wall = null; war.orbs = []; war.leaves = []; war.shots = [];
        const at = f.path.ice.indexOf(true) * 4; for (const sky of ['snow', 'sun']) { Object.assign(f, { s: at + 8, stop: 0, air: 0, slowT: 0, roll: 0, held: -9, k: 'cloud' }); war.called = sky; const a = f.s; war.march(f, .1); out.push(f.s - a); } war.called = null; return out''')
    assert fast[0] > fast[1] * 1.4, fast
    time.sleep(.4)
    step('얼음길과 눈보라')
    tap('#stop')
    tap('[data-do=later]')
    wait('!live')
    for k in ('book', 'help'):
        js(f'DO.{k}()')
        time.sleep(.2)
    js('DO.book()')
    assert '우르' in text('#ov') and '번개 봉우리' in text('#ov') and '깜빡반디' in text('#ov') and '퐁오리' not in text('#ov')
    js('shut()')
    step('도감')


def last():
    """스물네 판을 지킨 뒤: 폭풍의 눈(햇빛이 드는 동그라미, 회오리로 건너뛰기, 새 적), 먹구름대왕을 이기면 마무리 장면, 끝없는 하늘(선물·저장·순위)"""
    device(phone=True)
    as_app()
    for i in range(5):
        skyisle.finish(me, f'run-last-{i}', won(i))
    open_game()
    tap('[data-tab="5"]')
    assert '아직 잠겨 있어요' in text('#map') and '폭풍고래의 밤' in text('#map') and '풍차 마을' not in text('#leave') and text('#leave').startswith('시작하기 폭풍고래의 밤')
    for i in range(5, 24):
        skyisle.finish(me, f'run-last-{i}', won(i))
    open_game()
    assert js('return me.open') == 25 and text('#leave') == '시작하기 폭풍의 문, 무리 14개'
    tap('[data-do=begin]')
    wait("page === 'team'")
    assert '햇빛이 드는 동그라미' in text('#ov .rule')
    tap('[data-do=depart]')
    wait('live && war && war.stage === 24')
    assert '햇빛이 드는 동그라미' in text('#say') and js('return !!war.eye && !!war.eyeAt(1) && String(war.eye) !== String(war.eyeAt(1))')
    # ---- 폭풍의 눈 안의 친구는 40% 더 세고, 가려지면 그대로. 무리가 바뀌면 다음 자리로
    power = js("""const at = war.pads.find(p => war.inEye(p)), out = war.pads.find(p => !war.inEye(p)), hit = p => { const m = war.stand('sun', 0, null, p); const v = war.force(m, war.form(m)); p.mate = null; return v; };
        const a = hit(at), b = hit(out); war.dim = 1; const c = hit(at); war.dim = 0; return [a / b, c / b]""")
    assert abs(power[0] - 1.4) < .001 and abs(power[1] - 1) < .001, power
    was = js('const e = war.eyeAt(1); war.w = 1; const n = war.eye; war.w = 0; return String(e) === String(n)')
    assert was
    # ---- 회오리: 먹구름단이 길이 끊긴 데서 건너편으로. 가운데에는 나타나지 않음
    js("war.gold = 900; war.stand('sun', 0, null, war.pads[13]); war.begin(); war.queue = []; war.foes = []; war.hp = war.max = 1e6; window.F = war.enter({ k: 'cloud', way: 0 }, war.paths[0].jump[0] - 8); F.hp = F.most = 1e9; window.SEEN = []; const step = war.step.bind(war); war.step = dt => { step(dt); SEEN.push([F.x, F.y, F.warp > 0]); }")
    wait('F.s > war.paths[0].jump[0] + 30', 12)
    gate = js('return war.M.gates[0]')
    assert js('return SEEN.some(s => s[2])') and all(min(((x - gate[k]) ** 2 + (y - gate[k + 1]) ** 2) ** .5 for k in (0, 2)) < 75 for x, y, _ in js('return SEEN')), js('return SEEN.filter((_, i) => i % 9 === 0)')
    # ---- 변덕구름은 날씨를 바꿔 입고, 꼬마태풍은 둘레를 빠르게
    r = js("""war.foes = []; const m = war.enter({ k: 'mimic', way: 0 }, 60), c = war.enter({ k: 'cloud', way: 0 }, 200), was = m.sky; m.side = c.side = 0; m.turn = .01; war.march(m, .02);
        const go = () => { const s = c.s; war.march(c, .1); return c.s - s; }, slow = go(), t = war.enter({ k: 'twist', way: 0 }, 210); war.march(t, .02); const fast = go(); return [was, m.sky, fast / slow]""")
    assert r[0] != r[1] and abs(r[2] - 1.35) < .02, r
    time.sleep(.5)
    step('폭풍의 눈')

    # ---- 마지막 판: 대왕이 해를 가리고, 돌풍을 일으키고, 힘이 줄면 날씨를 바꿔 입고 부하를 부름
    for i in range(24, 29):
        skyisle.finish(me, f'run-last-{i}', won(i))
    js("home(); saved = null; begin(29)")
    wait('live && war')
    js("war.w = 16; war.secs = 900; war.stand('sun', 1, null, war.pads[8]); war.stand('rain', 1, null, war.pads[11]); war.begin(); war.queue = []; war.foes = []; window.K = war.enter({ k: 'king', way: 0 }, 1500); K.hp = K.most = 3e4; K.skill = 0")
    wait('war.dim > 0')
    wait("/햇빛을 가렸어요/.test($('toast').innerText)")
    js('K.skill = 0')
    wait('war.mates.some(m => m.stun > 0)')
    js('K.skill = 0')
    wait('war.gale > 0')
    was = js('return K.sky')
    js('K.hp = K.most * .6')
    wait('K.turns === 1 && war.foes.length > 3')
    assert js('return K.sky') != was
    time.sleep(.5)
    js(WIN)
    wait("page === 'end'", 5)
    assert '먹구름이 걷혔어요' in text('#ov') and js("return document.querySelector('.scene').naturalWidth") == 960
    time.sleep(.45)
    tap('[data-do=after]')
    wait("page === 'over' && document.querySelector('#word p')")
    assert '먹구름대왕의 하늘을 지켰어요!' in text('#ov') and '맑은 하늘이 돌아왔어요' in text('#word') and not js("return document.querySelector('#onward [data-play]')")
    assert state()['open'] == 30 and state()['stars'][29] == 3
    time.sleep(.45)
    tap('[data-do=isleward]')
    wait('!live')
    js('DO.book()')
    assert '먹구름대왕' in text('#ov') and '아직' not in text('#ov')
    tap('[data-do=scene]')
    wait("page === 'end'")
    time.sleep(.45)
    tap('[data-do=after]')
    assert js('return [page, live]') == ['', False]
    step('먹구름대왕과 마무리')

    # ---- 끝없는 하늘: 이번 주의 섬에서. 다섯 무리마다 선물을 고르고, 나갔다가 와도 그대로
    week = state()['sky']['week']
    skyisle.finish(mom, 'run-mom-x1', {'stage': week, 'waves': 0, 'kills': 0, 'secs': 9}) if skyisle.state(mom)['open'] > 6 else None
    tap('[data-tab="5"]')
    assert '이번 주는' in text('#map') and '아직' in text('#map') and '몇 무리까지' in text('#leave')
    open_game()
    assert '이번 주는' in text('#map')      # 고른 곳을 기억함
    tap('[data-do=begin]')
    wait("page === 'team'")
    tap('[data-do=depart]')
    wait('live && war && war.S.endless')
    assert js('return war.stage') == week and text('#way') == '무리 1'
    until(lambda: kept() and kept()['data']['stage'] == week)
    js("war.stand('sun', 0, null, war.pads.find(p => !p.vine)); war.w = 4; war.secs = 200; war.keep()")
    tap('#next')
    wait('war.foes.length')
    js(WIN)
    wait("page === 'gift'")
    want = js('return giftsAt(war.stage, 1)')
    assert js("return [...document.querySelectorAll('[data-gift]')].map(b => b.dataset.gift)") == want and len(set(want)) == 3
    assert js('const t = war.t; war.step(.1); return war.t === t && window.ledgerBack()') and js('return page') == 'gift'
    open_game()      # 고르기 전에 닫혀도 다시 물어봄
    tap('[data-do=resume]')
    wait("page === 'gift'")
    time.sleep(.45)
    tap('[data-gift]')
    assert js('return [page, war.gifts]') == ['', want[:1]] and '받았어요' in text('#toast')
    until(lambda: kept()['data'].get('gifts') == want[:1])
    tap('#stop')
    assert js("return document.querySelectorAll('.got span').length") == 1 and '무리 6 /' not in text('#ov')
    tap('[data-do=later]')
    wait('!live')
    assert text('#leave').startswith('이어서 하기 끝없는 하늘, 무리 6')
    load('/games/', "/무리/.test(document.getElementById('skyisle-status').innerText)")
    assert '끝없는 하늘, 6번째 무리' in text('#skyisle-status') and '별 90/90' in text('#skyisle-records'), text('#skyisle-records')
    open_game()
    tap('[data-do=resume]')
    wait('live && war')
    # 선물마다 제 몫을 함
    r = js("""const S = war.stage, mk = gifts => new War({ ...War.fresh(S, NOISLE), gifts }, NOISLE), a = mk([]), hit = (w, k) => { const m = w.stand(k, 0, null, w.pads.find(p => !p.vine)); const v = w.force(m, w.form(m)), r = w.form(m).r; m.pad.mate = null; return [v, r]; };
        const g = k => mk([k]), day = a.sky; return { power: hit(g('power'), 'sun')[0] / hit(a, 'sun')[0], rain: hit(g('rain'), 'rain')[0] / hit(a, 'rain')[0], other: hit(g('rain'), 'sun')[0] / hit(a, 'sun')[0], reach: hit(g('reach'), 'sun')[1] / hit(a, 'sun')[1], heal: g('heal').max - a.max, call: g('call').callsMax - a.callsMax, hero: g('hero').heroMore / a.heroMore, skill: a.skillWait - g('hero').skillWait, quick: g('speed').quick, dull: g('slow').dull }""")
    near = dict(power=1.15, rain=1.3, other=1, reach=1.1, heal=5, call=2, hero=1.6, skill=3, quick=.12, dull=.94)
    assert all(abs(r[k] - v) < .01 for k, v in near.items()), r
    # ---- 샘이 마르면 막은 무리로 기록
    js('war.w = 23; war.secs = 1500; war.kills = 333; war.keep(); war.gifts = ["power", "power", "power", "power"]')
    tap('#next')
    wait('war.foes.length')
    js('war.hp = 1; war.foes[0].s = 1e5')
    wait("page === 'over'")
    assert '23무리를 막아 냈어요!' in text('#ov') and '가장 멀리 왔어요' in text('#ov')
    wait("document.querySelector('#word p')")
    assert '+69' in text('#won') and '가족 1위예요' in text('#word') and state()['sky']['best'] == 23 and kept() is None and state()['plays'] == 30, text('#word')
    time.sleep(.45)
    tap('[data-do=isleward]')
    wait('!live')
    tap('[data-do=rank]')
    assert '23무리' in text('#ov ol') and js('return board') == 'sky'
    tap('[data-board=stage]')
    assert '23무리' not in text('#ov') and '점' in text('#ov')
    tap('[data-do=close]')
    tap('[data-tab="0"]')
    assert '끝없는' not in text('#leave') and js("return document.querySelectorAll('#map .spot').length") == 6
    step('끝없는 하늘')

    # ---- 끝없는 하늘의 먼 무리처럼 북적일 때의 속도
    cdp('Emulation.setDeviceMetricsOverride', {'width': 390, 'height': 844, 'deviceScaleFactor': 2, 'mobile': False})
    js("home(); saved = null; begin(29)")
    wait('live && war')
    js("war.pads.slice(0, 14).forEach((p, i) => war.stand(['sun', 'rain', 'wind', 'bolt', 'snow'][i % 5], 2, i % 2, p)); war.pick = null; war.w = 5; war.begin(); war.hp = 1e6; for (let i = 0; i < 34; i++) war.enter({ k: ['mimic', 'twist', 'cloud', 'jelly', 'bat'][i % 5], way: 0 }, 60 + i * 24); war.gale = 9; for (const f of war.foes) f.hp = f.most = 1e8")
    time.sleep(.8)
    v = d.execute_async_script("const done = arguments[0], l = []; let a = performance.now(); const f = t => { const b = performance.now(); l.push(b - a); a = b; if (l.length < 90) requestAnimationFrame(f); else done(l.slice(5).reduce((p, q) => p + q) / 85); }; requestAnimationFrame(f)")
    cost = js("const a = performance.now(); for (let i = 0; i < 40; i++) { war.step(1 / 60); drawWar(g, war, hand, clock); } return (performance.now() - a) / 40")
    print(f'      화면 사이 {v:.1f}ms, 한 장면 셈과 그리기 {cost:.1f}ms')
    assert v < 40, v
    cdp('Emulation.clearDeviceMetricsOverride', {})
    step('속도')


def look(part):
    # ---- 화면 크기마다: 가로로 넘치지 않고, 눌러야 할 단추가 화면 안에 있고 다른 것에 가리지 않고, 글이 단추를 넘치지 않음
    device(phone=True)
    as_app()
    for i, name in enumerate(('papa1', 'kid01', 'gran1')):
        skyisle.finish(person(name), f'run-{name}', won(0, 10 + i))
    for i in range(11):
        skyisle.finish(me, f'run-look-{i}', won(i))
    week = skyisle.state(me)['sky']['week']
    for i, who in enumerate((mom, me)):
        for n in range(3, 6) if who == mom else ():
            skyisle.finish(who, f'run-lk-m{n}', won(n))
        skyisle.finish(who, f'run-lk-s{i}', {'stage': week, 'waves': 31 - i, 'kills': 400, 'secs': 2000})
    with storage._db() as c, c:
        c.execute('UPDATE skyisle_saves SET shards = 1888 WHERE user_id = ?', (me,))
    hid = """const out = [], seen = e => { for (let p = e; p; p = p.parentElement) if (getComputedStyle(p).display === 'none' || getComputedStyle(p).visibility === 'hidden') return false; return true; };
        for (const b of document.querySelectorAll(arguments[0])) { if (arguments[1]) b.scrollIntoView({block: 'nearest'}); const r = b.getBoundingClientRect(); if (!r.width || !seen(b)) continue;
            const e = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
            if (r.left < -.5 || r.top < -.5 || r.right > innerWidth + .5 || r.bottom > innerHeight + .5 || !e || getComputedStyle(b).pointerEvents !== 'none' && !b.contains(e) && b !== e) out.push(['가림', b.id || b.innerText.slice(0, 20), Math.round(r.x), Math.round(r.y), Math.round(r.right), Math.round(r.bottom), e && (e.id || e.className)]);
            for (const t of b.querySelectorAll('*')) { const q = t.getBoundingClientRect(); if (q.width && !t.closest('svg') && (q.left < r.left - 1 || q.right > r.right + 1 || q.bottom > r.bottom + 2)) { out.push(['글이 넘침', b.id || b.innerText.slice(0, 20), t.className || t.tagName, Math.round(q.right - r.right), Math.round(q.bottom - r.bottom)]); break; } }
            const line = parseFloat(getComputedStyle(b).borderLeftWidth), w = document.createTreeWalker(b, NodeFilter.SHOW_TEXT);      // 글자 자체가 테두리에 닿거나 잘리지 않음 (칸은 안에 있어도 글이 삐져나올 수 있음)
            for (let t; t = w.nextNode();) { if (!t.data.trim() || !seen(t.parentElement) || t.parentElement.tagName === 'EM') continue; const g = document.createRange(); g.selectNodeContents(t); const q = g.getBoundingClientRect(); if (q.left < r.left + line - .5 || q.right > r.right - line + .5 || q.top < r.top - 1 || q.bottom > r.bottom + 1) out.push(['글이 잘림', t.data.slice(0, 20), Math.round(q.left - r.left), Math.round(q.right - r.right), Math.round(q.bottom - r.bottom)]); }
            if (r.height < 34 || r.width < 40) out.push(['작음', b.id || b.innerText, r.width, r.height]); }
        if (document.documentElement.scrollWidth > innerWidth) out.push('가로로 넘침'); return out"""
    # 앱(WebView)이 휴대폰의 글자 크기 설정만큼 글자를 키우는 것을 흉내: 모든 규칙의 글자 크기를 그만큼 곱함
    BIG = "const z = arguments[0]; for (const s of document.styleSheets) (function walk(l) { for (const r of l) { if (r.style && /px/.test(r.style.fontSize)) r.style.setProperty('font-size', `calc((${r.style.fontSize}) * ${z})`, r.style.getPropertyPriority('font-size')); if (r.cssRules) walk(r.cssRules); } })(s.cssRules); fit()"
    FULL = "war.w = 11; war.gold = 1888; war.pads.slice(0, 8).forEach((p, i) => { p.vine = false; war.stand(['sun', 'rain', 'wind', 'bolt', 'snow'][i % 5], 2, i % 2, p); }); war.pick = null; war.lone()"
    LOOK = {'첫 화면': ('', '#home button'), '고르기': ("begin(11)", '#bar button, #dock button'), '싸움': (FULL + "; war.cards = ['fly', 'glide', 'duck']; war.gold = 12345; war.begin(); hud()", '#bar button, #bar .pill, #way, #dock button'), '친구': ('hand.pick = war.pads[1].mate; hud()', '#dock button'),
            '갈래': ("bare(); hud(); bloom(war.stand('bolt', 2, null, war.pads[2]))", '#ov button'), '날씨': ('war.choose(0); shut(); skyCard()', '#ov button'), '멈춤': ('shut(); pause()', '#ov button')}
    for query in {'sizes': [''], 'rest': ['?web']}.get(part, ['', '?web']):      # 앱, 브라우저(위쪽 바가 있음)
        for w, h, big in ((360, 640, 1), (390, 844, 1), (667, 375, 1), (844, 390, 1), (820, 1180, 1), (1280, 760, 1), *([(360, 560, 1)] if query else [(320, 568, 1), (360, 740, 1.3), (740, 360, 1.3)])):      # big: 휴대폰의 글자 크기를 키운 배율
            cdp('Emulation.setDeviceMetricsOverride', {'width': w, 'height': h, 'deviceScaleFactor': 1, 'mobile': False})
            js('try { localStorage.clear() } catch (e) {}')
            open_game(query)
            wait(f'innerWidth === {w} && seen.w === {w}')
            if big > 1:
                js(BIG, big)
                sizes = js("return [$('land').firstChild, $('kite')].map(e => Math.round(parseFloat(getComputedStyle(e).fontSize) * 10) / 10)")
                assert sizes == [23.1, 14 if w < 380 else 13], sizes      # 보통 글은 1할만 커지고, 좁은 단추의 글은 그대로
            for name, (go, sel) in LOOK.items():
                js(go)
                if name == '고르기':
                    wait('live && war')
                    # 친구가 설 자리와 샘이 모두 보이고 다른 것에 가리지 않음
                    lost = js("return war.pads.filter(p => { const r = cv.getBoundingClientRect(), [x, y] = toScreen(p.x, p.y); return document.elementFromPoint(r.x + x, r.y + y) !== cv; }).map(p => p.i)")
                    assert not lost, (w, h, query, '가린 자리', lost)
                time.sleep(.28)      # 뜨는 동작이 끝난 뒤
                bad = js(hid, sel, name == '첫 화면' and h < 400)      # 눕힌 휴대폰의 브라우저에서는 위쪽 바 때문에 판을 밀어서 봄
                assert not bad, (w, h, query, name, bad)
            js("shut(); war.w = 14; war.secs = 500; war.hp = 15; war.end(true)")
            wait("page === 'over' && !/올리는/.test(document.getElementById('word').innerText)")
            bad = js(hid, '#ov button', True)
            assert not bad, (w, h, query, '결과', bad)
            js('home(); me.open = 24; pick = { stage: 20, five: [...bestFive(20, 24)], who: "sobok" }; crew()')      # 함께 갈 친구 고르기
            time.sleep(.28)
            bad = js(hid, '#ov button:not([disabled])', True)
            assert not bad and js("return ov.scrollWidth <= ov.clientWidth"), (w, h, query, '함께 갈 친구', bad)
            js('shut(); home()')
            js("tab = HEAVEN; panel()")      # 끝없는 하늘의 칸, 선물 고르기, 마무리 장면, 새 지도 둘
            time.sleep(.2)
            bad = js(hid, '#home button', h < 400)
            assert not bad and js("const r = document.querySelector('.heaven').getBoundingClientRect(), e = document.querySelector('.heaven .marks').getBoundingClientRect(); return e.bottom <= r.bottom + 1 && e.right <= r.right + 1"), (w, h, query, '끝없는 하늘', bad)
            js("tab = null; board = 'sky'; ranks()")
            time.sleep(.28)
            bad = js(hid, '#ov button', True)
            assert not bad, (w, h, query, '끝없는 하늘 순위', bad)
            js('shut(); scene()')
            time.sleep(.28)
            bad = js(hid, '#ov button', True)
            assert not bad and js("return ov.scrollWidth <= ov.clientWidth"), (w, h, query, '마무리', bad)
            js('shut(); begin(me.sky.week)')
            wait('live && war')
            js("war.w = 5; gifts(['reach', 'heal', 'chief'])")
            time.sleep(.28)
            bad = js(hid, '#ov button', True)
            assert not bad, (w, h, query, '선물', bad)
            for n in range(11, 29) if state()['open'] < 30 else ():      # 안 열린 판은 서버가 저장을 받지 않음. 첫 크기는 잠긴 판이 있는 채로, 다음부터는 모두 열린 채로 봄
                skyisle.finish(me, f'run-look-{n}', won(n))
            for n in (24, 29):
                js('home(); saved = null; begin(arguments[0])', n)
                wait('live && war')
                time.sleep(.1)
                lost = js("return war.pads.filter(p => { const r = cv.getBoundingClientRect(), [x, y] = toScreen(p.x, p.y); return document.elementFromPoint(r.x + x, r.y + y) !== cv; }).map(p => p.i)")
                assert not lost, (w, h, query, n, '가린 자리', lost)
            js("home(); saved = null; store.set('run', null); store.set('unsent', [])")
            for k in ('isle', 'book', 'rank', 'help'):      # 긴 것은 밀어서 볼 수 있고 끝에 닫기 단추
                js(f"DO.{k}()")
                time.sleep(.28)
                bad = js(hid, '#ov button', True)
                assert not bad and js("return ov.scrollWidth <= ov.clientWidth"), (w, h, query, k, bad)
            js('shut()')
        step('화면 크기 ' + (query or '앱'))
    if part == 'sizes':
        return
    # 하는 중에 화면을 돌려도 자리가 모두 화면 안에 있음
    js("begin(5)")
    wait('live && war')
    for w, h in ((844, 390), (390, 844)):
        cdp('Emulation.setDeviceMetricsOverride', {'width': w, 'height': h, 'deviceScaleFactor': 1, 'mobile': False})
        wait(f'seen.w === {w}')
        time.sleep(.2)
        assert js("return war.pads.every(p => { const [x, y] = toScreen(p.x, p.y); return x > 0 && y > 0 && x < seen.w && y < seen.h && document.elementFromPoint(x, y) === cv; })"), (w, h)
    js('home()')
    cdp('Emulation.clearDeviceMetricsOverride', {})
    step('돌려도 그대로')

    # ---- PC: 마우스로 누르고 끌기, 자판 1 2 3 · R · 스페이스 · Q · W · F · Esc · P
    device(phone=False)
    d.set_window_size(1280, 800)
    js('try { localStorage.clear() } catch (e) {}')
    open_game('?web')
    js("saved = null; begin(3)")
    wait('live && war')
    send = lambda k: ActionChains(d).send_keys(k).perform()
    mouse = lambda kind, p, held=1: cdp('Input.dispatchMouseEvent', {'type': kind, 'x': p[0], 'y': p[1], 'button': 'left' if held or kind == 'mouseReleased' else 'none', 'buttons': held, 'clickCount': 1})
    js("war.gold = 400; war.cards = ['sun', 'rain', 'bolt']")
    send('1')
    assert js('return hand.card') == 0
    p = pad(4)
    mouse('mousePressed', p)
    mouse('mouseReleased', p, 0)
    assert team() == [['sun', 0, None, 4]], team()
    js("war.cards = ['wind', 'rain', 'bolt']")
    time.sleep(.05)
    a, b = middle('[data-card="1"]'), pad(5)
    mouse('mouseMoved', a, 0)
    mouse('mousePressed', a)
    mouse('mouseMoved', (a[0] - 40, a[1] - 40))
    mouse('mouseMoved', b)
    mouse('mouseReleased', b, 0)
    assert ['rain', 0, None, 5] in team(), team()
    was = gold()
    send('r')
    assert gold() == was - 10
    send('w')
    assert js('return page') == 'wx'
    send(Keys.ESCAPE)
    assert js('return page') == ''
    send(' ')
    assert js('return war.phase') == 'fight'
    send('q')
    assert js('return war.hero.skill') > 20
    send('f')
    assert js('return speed') == 2
    send('f')
    send('p')
    assert js('return page') == 'pause'
    send(Keys.ENTER)      # 계속하기가 골라져 있음
    wait("page === ''")
    send(Keys.ESCAPE)
    assert js('return page') == 'pause'
    send(Keys.ESCAPE)
    assert js('return page') == ''
    step('마우스와 자판')

    # ---- 속도: 친구 열둘과 먹구름단 서른이 한꺼번에 싸울 때 화면이 바뀌는 사이 시간
    slow = {}
    for name, w, h, r in (('휴대폰', 390, 844, 2), ('PC', 1280, 760, 1)):
        cdp('Emulation.setDeviceMetricsOverride', {'width': w, 'height': h, 'deviceScaleFactor': r, 'mobile': False})
        time.sleep(.3)
        js("""home(); saved = null; begin(11)""")
        wait('live && war')
        js(FULL + "; war.w = 5; war.begin(); war.hp = 1e6; for (let i = 0; i < 30; i++) { war.enter({ k: ['cloud', 'spark', 'frog', 'fog', 'hail'][i % 5], way: i % war.paths.length }, 60 + i * 16); } for (const f of war.foes) f.hp = f.most = 1e7")
        time.sleep(.8)
        slow[name] = d.execute_async_script("const done = arguments[0], l = []; let a = performance.now(); const f = t => { const b = performance.now(); l.push(b - a); a = b; if (l.length < 90) requestAnimationFrame(f); else done(l.slice(5).reduce((p, q) => p + q) / 85); }; requestAnimationFrame(f)")
    print('      화면 사이', {k: f'{v:.1f}ms' for k, v in slow.items()}, '그림 촘촘함', js('return quality'))
    assert max(slow.values()) < 40, slow
    step('속도')


try:
    part = sys.argv[1] if len(sys.argv) > 1 else ''
    if part in ('', 'play'):
        play()
    if part in ('', 'more'):
        if not part:
            with storage._db() as c, c:
                c.execute('DELETE FROM skyisle_saves WHERE user_id = ?', (me,))
        more()
    if part in ('', 'last'):
        last()
    if part not in ('play', 'more', 'last'):
        look(part)
    print('OK e2e_skyisle')
finally:
    d.quit()
    srv.shutdown()
