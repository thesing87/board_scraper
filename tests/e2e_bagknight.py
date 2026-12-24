"""게임 '배낭 기사'(/games/bagknight/) 화면: 게임 목록에서 열기 → 손가락으로 움직이고 구르기 → 방 깨기 → 전리품을 끌어 넣고 룬을 붙여 새 무기 → 문 고르기 → 멈춤
→ 나갔다가 이어서 하기 → 쓰러지면 결과와 보석 → 마을 고치기·새 주인공·깊이 → 새로 떠나기 → 다른 기기 → 연결이 끊겼을 때 → 앱의 뒤로가기·탭 옮기기
→ 화면 크기마다 넘치거나 가려지지 않음 → PC 마우스와 키보드 → 한 장면을 그리는 시간. 규칙과 난이도는 sim_bagknight.py, 서버 저장은 test_games_bagknight.py
둘로 나눠 동시에 돌리려면 python tests/e2e_bagknight.py play (앱까지), python tests/e2e_bagknight.py look (화면 크기부터)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import tempfile, threading, time, socket
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, accounts, bagknight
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
ended = lambda rooms, **k: {'depth': 1, 'rooms': rooms, 'bosses': rooms // 4 if rooms < 12 else 2, 'kills': rooms * 7, 'secs': 60 * rooms, 'win': False, 'gems': rooms * 10, 'who': 'boy', **k}
mom = person('mama1')
bagknight.finish(mom, 'run-mom-1', ended(6))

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
    raise AssertionError(f'기다려도 안 됨: {cond} · 지금 {js("return typeof page === `undefined` ? location.href : [page, live, play.ph, play.n, pack.open, ready, ov.textContent.slice(0, 200)]")}')


def touch(kind, *points):
    cdp('Input.dispatchTouchEvent', {'type': kind, 'touchPoints': [{'x': p[0], 'y': p[1], 'id': i} for i, p in enumerate(points)]})


def middle(sel):
    return js("const e = document.querySelector(arguments[0]); e.scrollIntoView({block: 'nearest'}); const r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]", sel)


def tap(sel):
    """그 단추를 화면에서 실제로 누름 (다른 것에 가려 있으면 눌리지 않음)"""
    p = middle(sel)
    touch('touchStart', p); touch('touchEnd'); time.sleep(.06)


def drag(a, b):
    touch('touchStart', a)
    for i in range(1, 6):
        touch('touchMove', [a[k] + (b[k] - a[k]) * i / 5 for k in (0, 1)])
    time.sleep(.05); touch('touchEnd'); time.sleep(.06)


def load(path, ready='true'):
    for _ in range(4):      # 크롬이 막 떴을 때 첫 연결이 끊겨 오류 화면이 뜨는 일이 가끔 있음
        d.get(BASE + path)
        if js('return location.protocol') == 'http:':
            break
        time.sleep(.5)
    wait(ready, 15)


def open_game(query=''):
    load('/games/bagknight/' + query, "typeof ready !== 'undefined' && ready && document.body.classList.contains('ready')")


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
state = lambda: bagknight.state(me)
kept = lambda: state()['run']
# 이 방의 남은 괴물을 모두 쓰러뜨림 / 다치지 않게
WIN = 'play.wave = play.plan.waves.length; for (const e of [...play.foes]) { e.hp = 0; play.kill(e); }'
SAFE = 'play.hero.inv = 1e6'


def cell(k, x, y):
    """가방 칸 (x, y)에 그 물건의 왼쪽 위가 오도록 손가락이 가야 할 자리 (손가락보다 38px 위에 보임)"""
    return js("""const o = pack.items.find(o => o.k === arguments[0] && !o.own) || pack.items.find(o => o.k === arguments[0]), [w, h] = pack.size(o), r = document.getElementById('grid').getBoundingClientRect(), s = pack.cell;
        return [r.x + (arguments[1] + w / 2) * s, r.y + (arguments[2] + h / 2) * s + 38]""", k, x, y)


def ware(k):
    return js("const r = pack.items.find(o => o.k === arguments[0] && !o.own).el.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]", k)


def clear_room():
    """방을 깨고 전리품은 그냥 두고 떠남"""
    js(SAFE); wait('play.wave > 0'); js(WIN); wait('pack.open'); time.sleep(.1); tap('#packgo'); wait("!pack.open && play.ph === 'door'")


def play():
    device(phone=True)

    # ---- 게임 목록 → 마을
    load('/games/', "document.getElementById('bagknight-play').textContent !== ''"); time.sleep(.4)
    assert text('#bagknight-status') == '새 게임을 시작해 보세요' and text('#bagknight-play') == '시작' and text('#bagknight-records') == ''
    assert js("return document.querySelector('#game-bagknight img').naturalWidth > 0")
    tap('#game-bagknight')
    wait("location.pathname === '/games/bagknight/' && typeof ready !== 'undefined' && ready && document.body.classList.contains('ready')", 15)
    assert text('#leave') == '모험 떠나기' and text('#picker') == '배낭 소년 잠김 잠김' and text('#deep') == '' and js("return document.getElementById('site-top').offsetHeight > 0")
    tap('[data-who=helm]'); assert js("return document.getElementById('toast').classList.contains('on')") and js('return chosen()') == 'boy'
    tap('[data-do=rank]'); assert 'mama1 수정 동굴 3번째 방 1,210' in text('.card'), text('.card')
    tap('[data-do=close]'); tap('[data-do=book]'); assert '화염검' in text('.card') and '아직 몰라요' in text('.card'); tap('[data-do=close]')
    tap('[data-do=fix]'); assert js("return [...document.querySelectorAll('[data-fix]')].every(b => b.disabled)"); tap('[data-do=close]'); assert js('return page') == ''
    step('마을')

    # ---- 손가락을 밀면 그쪽으로 가고, 단추나 다른 손가락으로 구르고, 무기는 저절로 나감
    tap('[data-do=begin]'); wait("live && play.ph === 'fight'"); js(SAFE)
    assert js("return document.getElementById('site-top').offsetHeight") == 0 and text('#how') == '화면을 밀면 움직여요. 무기는 저절로 나가요. 맞기 직전에 구르면 필살기가 크게 차요.'
    x, y = js('return [play.hero.x, play.hero.y]')
    touch('touchStart', (190, 600)); touch('touchMove', (190, 530)); time.sleep(.5)
    assert js('return play.hero.y') < y - 25 and abs(js('return play.hero.x') - x) < 4
    touch('touchMove', (250, 560)); time.sleep(.3); assert js('return play.hero.x') > x + 10
    touch('touchStart', (250, 560), (100, 600)); time.sleep(.05); assert js('return play.hero.roll') > 0      # 다른 손가락
    touch('touchEnd'); time.sleep(.1); assert js('return play.stick') is None
    wait('play.hero.roll <= 0'); time.sleep(.2); x, y = js('return [play.hero.x, play.hero.y]'); time.sleep(.3); assert js('return [play.hero.x, play.hero.y]') == [x, y]      # 떼면 멈춤
    wait('play.hero.rcd <= 0'); tap('#roll'); assert js('return play.hero.rcd') > 0 and js("return document.getElementById('roll').classList.contains('wait')")
    wait('play.foes.length'); js('const e = play.foes[0]; e.st = "go"; e.x = play.hero.x + 20; e.y = play.hero.y - 6; e.hp = e.max = 9999'); wait('play.foes[0].hp < 9999')
    tap('#bagb'); assert not js('return pack.open') and '싸우는 동안에는' in js("return document.getElementById('toast').textContent")
    step('움직이기·구르기·베기')

    # ---- 필살기: 때릴수록 차고, 달려드는 것을 구르며 피하면 크게 차고, 다 차기 전에는 못 씀. 주인공마다 다름
    js('play.hero.fury = 0; hud.fury(0)'); tap('#ult'); assert js('return play.hero.ult') is None and '때릴수록 차요' in js("return document.getElementById('toast').textContent")
    js('play.hurt(play.foes[0], 4000, 1, 0)'); a = js('return play.hero.fury'); assert .02 < a < .2, a
    js('asleep = true; const h = play.hero; h.hp = 4; h.inv = 0; h.rcd = h.roll = 0; play.dash(); play.ouch(h.x, h.y); play.ouch(h.x, h.y)'); b = js('return [play.hero.hp, play.hero.fury, play.slow > 0]')
    assert b[0] == 4 and abs(b[1] - a - .35) < .01 and b[2], (a, b)      # 한 번 구를 때 한 번만
    js('const h = play.hero; h.roll = 0; h.inv = 0; h.neat = false; h.guard = 0; play.ouch(h.x, h.y); asleep = false'); assert js('return play.hero.hp') == 3; js(SAFE)
    js('play.fill(1)'); assert js("return document.getElementById('ult').classList.contains('full')")
    js('for (const w of play.arms) w.cd = w.t = 1e9; const e = play.foes[0]; e.hp = e.max = 9999; e.x = play.hero.x + 20; e.y = play.hero.y'); tap('#ult'); assert js('return play.hero.ult !== null && play.hero.fury') == 0
    wait('play.hero.ult === null'); assert js('return play.foes[0].hp') < 9990 and js('return play.hero.fury') == 0; js('play.equip()')
    for who in ('helm', 'girl'):
        js("play.who = arguments[0]; play.hero.fury = 1; const e = play.foes[0]; e.hp = 9999; e.x = play.hero.x + 24; e.y = play.hero.y; for (const w of play.arms) w.cd = w.t = 1e9; play.skill()", who); wait('play.hero.ult === null && play.foes[0].hp < 9999'); js('play.equip()')
    js("play.who = 'boy'; play.hero.hp = 5")
    step('필살기')

    # ---- 방을 깨면 전리품: 끌어 넣기, 셋째는 못 가져감, 룬을 검에 붙여 화염검
    js(WIN); wait('pack.open'); time.sleep(.2)
    assert kept()['data']['ph'] == 'loot' and '0/2' in text('#packtop') and text('#packgo') == '그냥 떠나기'
    js("for (const o of pack.items.filter(o => !o.own)) pack.items.splice(pack.items.indexOf(o), 1); for (const k of ['fire', 'stone', 'boots', 'bow']) pack.put(k, 0, 0, 0, 0, false); pack.fit()")
    drag(ware('fire'), cell('fire', 1, 0))
    assert js("return pack.mine().map(o => [o.k, o.x, o.y])") == [['sword', 0, 0], ['potion', 1, 0], ['fire', 2, 0]] or js("return pack.took()") in (0, 1), js('return pack.dump()')
    if not js("return pack.took()"):      # 그 자리에 물약이 있으면 제자리로 돌아가므로, 물약부터 옮김
        drag(js("const r = pack.items.find(o => o.k === 'potion').el.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]"), cell('potion', 3, 3))
        drag(ware('fire'), cell('fire', 1, 0))
    assert js("return pack.items.find(o => o.k === 'fire').x") == 1 and '1/2' in text('#packtop') and text('#packgo') == '합치고 떠나기' and js("return document.querySelectorAll('.joint.mix').length") == 1, js('return pack.dump()')
    touch('touchStart', ware('stone')); touch('touchEnd'); time.sleep(.08); assert '숫돌' in text('#about')
    tap('[data-c=take]'); assert js('return pack.took()') == 2
    drag(ware('boots'), cell('boots', 2, 2)); assert js('return pack.took()') == 2 and '두 개까지만' in js("return document.getElementById('toast').textContent")
    tap('#packgo'); wait("!pack.open && play.ph === 'door'", 4)
    assert js("return play.arms.map(a => a.k)") == ['flame'] and js("return pack.all('stone').length") == 1 and len(js('return play.gates')) == 2, js('return pack.dump()')
    # 문이 열린 뒤에는 가방을 다시 정리할 수 있고, 무기를 모두 버릴 수는 없음
    tap('#bagb'); wait('pack.open'); assert text('#packtop').startswith('가방 정리')
    touch('touchStart', js("const r = pack.items.find(o => o.k === 'flame').el.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]")); touch('touchEnd'); time.sleep(.08)
    tap('[data-c=drop]'); assert len(js('return play.arms')) == 1 and js("return pack.items.find(o => o.k === 'flame').own"); tap('#packgo'); wait('!pack.open')
    # 문으로 걸어 들어감
    gate = js('return play.gates[0]'); js('play.hero.x = arguments[0]; play.hero.y = play.a.y + 60', gate['x'])
    touch('touchStart', (190, 600)); touch('touchMove', (190, 520)); wait('play.n === 1', 4); touch('touchEnd')
    assert js('return play.prize') == gate['p'] and kept()['data']['n'] == 1
    step('전리품·합치기·문')

    # ---- 멈춤: 서버에 바로 저장, 소리 끔은 기억 → 나갔다가 새로 열어도 그 방부터
    js('play.gem = 41.5; play.hero.hp = 3'); tap('#stop'); wait("page === 'pause'"); time.sleep(.25)
    r = kept()['data']; assert r['gem'] == 41.5 and r['hp'] == 3 and r['n'] == 1 and any(i[0] == 'flame' for i in r['items']), r
    t = js('return play.time'); time.sleep(.3); assert js('return play.time') == t
    tap('[data-do=mute]'); assert js('return quiet') and text('[data-do=mute]') == '소리 꺼짐'
    tap('[data-do=on]'); wait("page === ''"); tap('#stop'); tap('[data-do=later]'); wait('!live')
    assert text('[data-do=resume]') == '이어서 하기 배낭 소년, 잊힌 숲 유적 2번째 방', text('#leave')
    load('/games/', "document.getElementById('bagknight-play').textContent === '이어서'")
    assert text('#bagknight-status') == '하던 모험: 잊힌 숲 유적 2번째 방', text('#bagknight-status')
    assert js("return [...document.querySelectorAll('.game.ybox')].map(e => e.id)") == ['game-bagknight']      # 하던 게임 하나만 굵은 테두리
    open_game(); assert js('return quiet')
    tap('[data-do=resume]'); wait('live'); assert js('return [play.n, play.hero.hp, play.arms[0].k, Math.floor(play.gem)]') == [1, 3, 'flame', 41]
    clear_room()
    step('멈춤과 이어서 하기')

    # ---- 쓰러지면 결과: 점수는 서버와 같고 보석이 쌓임 → 마을 고치기
    js("play.enter(4); play.rooms = 4; play.bosses = 1; play.gem = 63.4"); js("play.hero.inv = 0; play.hero.guard = 0; play.hero.hp = 1; pack.items = pack.items.filter(o => o.k !== 'potion'); play.ouch(0, 0)")
    wait("page === 'over' && !document.getElementById('word').textContent.includes('올리는')")
    st = state(); score = js("return document.querySelector('.over dd').textContent")
    assert st['run'] is None and st['gems'] >= 63 and st['plays'] == 1 and f"{st['best']['score']:,}" == score and st['bosses'] == 1, (st, score)
    assert '투구 기사가 함께하기로' in text('#word') and '이번 주 가족' in text('#word') and text('[data-do=town]') == '마을 고치러 가기', text('#word')
    tap('[data-do=town]'); wait("page === 'fix'"); had = st['gems']
    tap('[data-fix=smith]'); wait('me.home.smith === 1'); assert state()['gems'] == had - bagknight.COST[0] and state()['home']['smith'] == 1
    tap('.fix [data-do=close]'); wait("page === ''"); assert text('#picker') == '배낭 소년 투구 기사 잠김'
    tap('[data-who=helm]'); assert js('return chosen()') == 'helm'
    step('결과와 마을 고치기')

    # ---- 붉은 용을 이기면 모두 열리고 더 깊은 곳으로
    tap('[data-do=begin]'); wait('live'); js("play.enter(11); play.rooms = 11; play.bosses = 2; play.kills = 90; play.time = 400"); js(SAFE); wait('play.foes.length'); js(WIN)
    wait("page === 'over' && !document.getElementById('word').textContent.includes('올리는')", 12)
    st = state(); assert text('.over h2') == '붉은 용을 이겼어요!' and st['wins'] == 1 and st['depth'] == 2 and st['bosses'] == 3 and '깊이 2' in text('#word'), text('.over')
    tap('[data-do=town]'); wait('!live'); js('shut()'); assert '깊이 2' in text('#deep')
    tap('[data-do=up]'); assert '깊이 1' in text('#deep'); tap('[data-do=down]'); assert '깊이 2' in text('#deep')
    tap('[data-who=girl]'); tap('[data-do=begin]'); wait('live'); assert js('return [play.depth, play.who]') == [2, 'girl'] and '깊이 2' in text('#way')
    step('용을 이긴 뒤')

    # ---- 새로 떠나기: 하던 모험은 여기까지로 기록하고 보석을 받음
    clear_room(); js('play.gem = 30'); had = state()['gems']; tap('#stop'); tap('[data-do=later]'); wait('!live')
    tap('[data-do=anew]'); assert js('return page') == 'ask'; tap('[data-do=yes]'); wait('live && play.n === 0 && play.rooms === 0')
    st = state(); assert st['plays'] == 3 and st['gems'] == had + 30, (st, had)
    step('새로 떠나기')

    # ---- 다른 기기에서 더 나아갔으면 이어 하려 할 때 알리고 그 모험으로. 끝냈으면 끝났다고 알림
    js(SAFE); tap('#stop'); time.sleep(.2); tap('[data-do=later]'); wait('!live'); time.sleep(.25)
    r = kept(); bagknight.save(me, r['id'], r['seq'] + 20, {**r['data'], 'n': 6, 'rooms': 6})
    tap('[data-do=resume]'); wait("!live && document.getElementById('toast').textContent === '다른 기기에서 더 나아간 모험이 있어요'")
    assert '수정 동굴 3번째 방' in text('#leave'), text('#leave')
    tap('[data-do=resume]'); wait('live && play.n === 6')
    bagknight.finish(me, r['id'], ended(7)); js('keep(true)')
    wait("!live && document.getElementById('toast').textContent === '이 모험은 다른 기기에서 끝났어요'")
    assert text('#leave') == '모험 떠나기' and js("return store.get('run')") is None
    step('다른 기기')

    # ---- 연결이 끊김: 하던 모험과 결과를 이 기기에 두었다가, 다시 닿으면 한 번만 올림
    cdp('Network.enable', {})
    net = lambda off: cdp('Network.emulateNetworkConditions', {'offline': off, 'latency': 0, 'downloadThroughput': -1, 'uploadThroughput': -1})
    tap('[data-do=begin]'); wait('live'); clear_room(); had = state()
    net(True); js('play.gem = 77; play.enter(1); play.hero.inv = 0; play.hero.guard = 0; play.hero.hp = 1; pack.items = pack.items.filter(o => o.k !== "potion"); play.ouch(0, 0)')
    wait("page === 'over' && document.getElementById('word').textContent.includes('연결되면')")
    assert js("return store.get('unsent').length") == 1 and state()['plays'] == had['plays']
    tap('[data-do=town]'); wait('!live'); net(False); js("shut(); seenAt = -1e6; window.appTabHidden()"); time.sleep(.1); js("window.dispatchEvent(new Event('online'))")
    wait("store.get('unsent').length === 0"); time.sleep(.2); st = state()
    assert st['plays'] == had['plays'] + 1 and st['gems'] == had['gems'] + 77 and st['run'] is None, st
    tap('[data-do=begin]'); wait('live'); time.sleep(.3); net(True); js('play.gem = 55; pause()'); wait("page === 'pause'"); time.sleep(.2); net(False)
    assert kept()['data']['gem'] != 55
    open_game(); assert text('#leave').startswith('이어서 하기') and kept()['data']['gem'] == 55
    step('연결이 끊겼을 때')

    # ---- 앱: 탭을 옮기면 멈추고 저장, 뒤로가기는 멈춤 → 마을 → 게임 목록(앱이 처리)
    tap('[data-do=resume]'); wait('live')
    js('window.appTabHidden()'); assert js("return page === 'pause' && window.appGesture(1, 1) === ''")
    tap('[data-do=on]'); wait("page === ''")
    assert js('return window.ledgerBack()') is True and js('return page') == 'pause'
    assert js('return window.ledgerBack()') is True and not js('return live') and js('return window.ledgerBack()') is False
    tap('[data-do=book]'); assert js('return window.ledgerBack()') is True and js('return page') == ''
    as_app(); open_game()
    assert js("return document.getElementById('site-top').offsetHeight") == 0
    step('앱')


def look():
    # ---- 화면 크기마다: 가로로 넘치지 않고, 눌러야 할 단추가 화면 안에 있고 다른 것에 가리지 않음
    #      마을은 가장 길 때로: 하던 모험이 있고 깊이를 고를 수 있음. 가방은 가장 클 때로: 여섯 칸에 다섯 칸, 전리품 넷
    device(phone=True); as_app()
    for i, name in enumerate(('papa1', 'kid01', 'gran1')):
        bagknight.finish(person(name), f'run-{name}', ended(3 + i))
    bagknight.finish(me, 'run-look-1', ended(12, win=True, bosses=3, gems=1900, depth=1))
    for h, n in (('smith', 5), ('herb', 1), ('pack', 5)):
        with storage._db() as c, c:
            c.execute("UPDATE bagknight_scores SET gems = 9000 WHERE run_id = 'run-look-1'")
        for i in range(n):
            bagknight.fix(me, h, i)
    hid = """const out = [], seen = e => { for (let p = e; p; p = p.parentElement) if (getComputedStyle(p).display === 'none' || getComputedStyle(p).visibility === 'hidden') return false; return true; };
        for (const b of document.querySelectorAll(arguments[0])) { if (arguments[1]) b.scrollIntoView({block: 'nearest'}); const r = b.getBoundingClientRect(); if (!r.width || !seen(b)) continue;
            const e = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
            if (r.left < -.5 || r.top < -.5 || r.right > innerWidth + .5 || r.bottom > innerHeight + .5 || !e || !b.contains(e) && b !== e) out.push([b.id || b.dataset.do || b.dataset.who || b.className, Math.round(r.x), Math.round(r.y), Math.round(r.right), Math.round(r.bottom), e && (e.id || e.className)]); }
        if (document.documentElement.scrollWidth > innerWidth) out.push('가로로 넘침'); return out"""
    BIG = "pack.show([['bow', 0], ['spear', 1], ['shield', 0], ['glass', 0]], () => {})"
    LOOK = {'마을': ('', '#town button'), '싸움': ("DO.resume()", '#stop, #bagb, #roll, #ult'), '멈춤': ('pause()', '#ov button'), '가방': (f"shut(); {BIG}", '#packgo, .thing'), '설명': ("pack.sel = pack.items.find(o => o.k === 'spear'); pack.lay()", '#packgo, [data-c]'),
            '결과': ("pack.close(); play.hero.guard = 0; play.hero.inv = 0; play.hero.hp = 1; pack.items = pack.items.filter(o => o.k !== 'potion'); play.ouch(0, 0)", None)}
    for query in ('', '?web'):      # 앱, 브라우저(위쪽 바가 있음)
        for w, h in ((360, 640), (390, 844), (844, 390), (820, 1180), (1280, 760)):
            cdp('Emulation.setDeviceMetricsOverride', {'width': w, 'height': h, 'deviceScaleFactor': 1, 'mobile': False})
            data = {'v': 1, 'seed': 5, 'who': 'helm', 'depth': 2, 'n': 2, 'ph': 'fight', 'prize': 'arm', 'hp': 9, 'items': [['sword', 0, 0, 0, 1], ['potion', 1, 0, 0, 0], ['axe', 2, 0, 0, 0], ['ruby', 4, 0, 0, 0]], 'loot': None, 'doors': None, 'gem': 1234, 'kills': 5, 'secs': 99, 'rooms': 2, 'bosses': 0}
            bagknight.save(me, f'run-{w}-{h}-{len(query)}', 1, data); js('try { localStorage.clear() } catch (e) {}'); open_game(query); wait(f'innerWidth === {w} && seen.w === {w}')
            for name, (go, sel) in LOOK.items():
                js(go); time.sleep(.12)
                if name == '결과':
                    wait("page === 'over' && !document.getElementById('word').textContent.includes('올리는')")
                    js("document.getElementById('ov').scrollTop = 1e4"); time.sleep(.05); sel = '#ov button'
                bad = js(hid, sel, name == '마을' and h == 390 and query); assert not bad, (w, h, query, name, bad)      # 눕힌 휴대폰의 브라우저에서는 위쪽 바 때문에 마을 판을 밀어서 봄
            js('home()')
            for k in ('fix', 'book', 'rank'):      # 긴 것은 밀어서 볼 수 있고 끝에 닫기 단추
                js(f"DO.{k}(); document.getElementById('ov').scrollTop = 1e4"); time.sleep(.04); bad = js(hid, '#ov [data-do=close]'); assert not bad, (w, h, query, k, bad)
                assert js("return ov.scrollWidth <= ov.clientWidth"), (w, h, k)
            js('shut()')
        step('화면 크기 ' + (query or '앱'))
    # 하는 중에 화면을 돌려도 주인공이 바닥 안에 있음
    js("begin()"); wait('live')
    for w, h in ((844, 390), (390, 844)):
        cdp('Emulation.setDeviceMetricsOverride', {'width': w, 'height': h, 'deviceScaleFactor': 1, 'mobile': False}); wait(f'seen.w === {w}')
        assert js('const a = play.a, h = play.hero; return h.x > a.x && h.x < a.x + a.w && h.y > a.y - 5 && h.y < a.y + a.h + 5')
    js('home()')
    cdp('Emulation.clearDeviceMetricsOverride', {})
    step('돌려도 그대로')

    # ---- PC: 방향키와 WASD, 스페이스로 구르기, 가방에서 끄는 중 R로 돌리기, Esc·P로 멈춤
    device(phone=False); d.set_window_size(1280, 800)
    js('try { localStorage.clear() } catch (e) {}'); open_game('?web'); js("saved = null; begin()"); wait('live'); js(SAFE)
    assert text('#how').startswith('방향키나 WASD로')
    send = lambda k: ActionChains(d).send_keys(k).perform()
    x, y = js('return [play.hero.x, play.hero.y]')
    ActionChains(d).key_down(Keys.ARROW_UP).perform(); time.sleep(.3); ActionChains(d).key_up(Keys.ARROW_UP).perform(); assert js('return play.hero.y') < y - 15
    ActionChains(d).key_down('a').perform(); time.sleep(.3); send(' '); assert js('return play.hero.roll') > 0; ActionChains(d).key_up('a').perform(); assert js('return play.hero.x') < x - 15
    send(Keys.ESCAPE); assert js('return page') == 'pause'; send(Keys.ESCAPE); wait("page === 'pause' || page === ''"); js("if (page) shut()")
    send('p'); assert js('return page') == 'pause'; send(Keys.ENTER); wait("page === ''")      # 계속하기가 골라져 있음
    wait('play.foes.length'); js('play.fill(1)'); send('e'); assert js('return play.hero.ult !== null'); wait('play.hero.ult === null')
    js(WIN); wait('pack.open'); js("for (const o of pack.items.filter(o => !o.own)) pack.items.splice(pack.items.indexOf(o), 1); pack.put('bow', 0, 0, 0, 0, false); pack.fit()")
    mouse = lambda kind, p, held=1: cdp('Input.dispatchMouseEvent', {'type': kind, 'x': p[0], 'y': p[1], 'button': 'left' if held or kind == 'mouseReleased' else 'none', 'buttons': held, 'clickCount': 1})
    a, b = ware('bow'), js("const r = document.getElementById('grid').getBoundingClientRect(), s = pack.cell; return [r.x + 2.5 * s, r.y + 3.5 * s]")
    mouse('mouseMoved', a, 0); mouse('mousePressed', a); mouse('mouseMoved', (a[0] - 40, a[1])); mouse('mouseMoved', (b[0], b[1] - 60))
    for kind in ('keyDown', 'keyUp'):
        cdp('Input.dispatchKeyEvent', {'type': kind, 'key': 'r', 'code': 'KeyR'})
    assert js("return pack.items.find(o => o.k === 'bow').r") == 1
    mouse('mouseMoved', b); mouse('mouseReleased', b, 0)
    assert js("const o = pack.items.find(o => o.k === 'bow'); return [o.own, o.r, o.y]") == [True, 1, 3], js('return pack.dump()')
    js("Object.defineProperty(document, 'hidden', { get: () => true, configurable: true }); document.dispatchEvent(new Event('visibilitychange'))"); assert js('return asleep')
    js("delete document.hidden; wakeUp()"); js('pack.go()'); wait("play.ph === 'door'")
    step('마우스와 키보드')

    # ---- 속도: 괴물이 많은 방과 대장 방에서 화면이 바뀌는 사이 시간 (이 PC의 헤드리스 크롬은 그래픽카드 없이 그림. 그리는 함수의 시간만 재면 실제보다 짧게 나옴)
    slow = {}
    for name, w, h, r in (('휴대폰', 390, 844, 2), ('PC', 1280, 760, 1)):
        cdp('Emulation.setDeviceMetricsOverride', {'width': w, 'height': h, 'deviceScaleFactor': r, 'mobile': False}); time.sleep(.3)
        for n in (2, 10, 11):
            js("play.enter(arguments[0]); play.hero.inv = 1e9; play.wait = 0", n); time.sleep(1.2)
            js("if (play.n !== 11) for (const k of ['slime', 'goblin', 'bones', 'imp', 'bat', 'slime', 'imp', 'bones']) { const e = play.spawn(k, play.hero.x + rnd(-90, 90), play.hero.y - rnd(40, 200)); e.hp = e.max = 1e6; }")
            slow[name, n] = d.execute_async_script("const done = arguments[0], l = []; let a = performance.now(); const f = t => { const b = performance.now(); l.push(b - a); a = b; if (l.length < 90) requestAnimationFrame(f); else done(l.slice(5).reduce((p, q) => p + q) / 85); }; requestAnimationFrame(f)")
    print('      화면 사이', {f'{k[0]} {k[1] + 1}번째 방': f'{v:.1f}ms' for k, v in slow.items()}, '그림 촘촘함', js('return quality'))
    assert max(slow.values()) < 40, slow
    step('속도')


try:
    part = sys.argv[1] if len(sys.argv) > 1 else ''
    if part != 'look':
        play()
    if part != 'play':
        look()
    print('OK e2e_bagknight')
finally:
    d.quit()
    srv.shutdown()
