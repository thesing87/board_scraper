"""게임 '서고의 밤'(/games/seogo/) 화면: 게임 목록에서 열기 → 손가락으로 움직이기 → 레벨업에서 고르기 → 멈춤 → 저장하고 나갔다가 이어서 하기
→ 사건·유물·상인 → 쓰러짐·새벽과 점수·금화·가족 순위 → 끝없는 밤으로 이어 가기와 보스 소개 → 힘 키우기·밤참 가방 → 깊은 밤·옷장 → 새로 열린 것·고르기·금화로 바로 열기·재주 단추 → 다른 기기에서 더 한 판 → 연결이 끊겼을 때 → 앱의 뒤로가기·탭 옮기기 → PC 키보드
→ 화면 크기마다 넘침 없음 → 속도 재기 → 그래픽 장치를 잃었을 때. 규칙 자체는 sim_seogo.py, 서버 저장은 test_games_seogo.py
둘로 나눠 동시에 돌리려면 python tests/e2e_seogo.py play (앱까지), python tests/e2e_seogo.py look (키보드부터)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import tempfile, threading, time, socket, json
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, accounts, games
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
mom = accounts.user_for_token(common.member_login(login_id='mama1', features=['yeye', 'games']))['id']
games.finish(mom, 'run-mom-1', {'secs': 400, 'kills': 2000, 'level': 25, 'bosses': 2, 'win': False, 'gold': 100, 'ranked': True})     # 12,250점

o = Options()
for a in ['--headless=new', '--window-size=390,844', '--mute-audio', '--screen-info={1600x1200}']:     # 가상 화면(기본 800×600)이 작으면 전체화면(game-full.js)이 됐을 때 그 아래를 누른 것이 창 밖으로 처리됨
    o.add_argument(a)
o.set_capability('goog:loggingPrefs', {'browser': 'ALL'})
d = Chrome(options=o)
me = accounts.user_for_token(common.member_login(d, BASE, 'namu1', ['yeye', 'games']))['id']
js = d.execute_script
cdp = d.execute_cdp_cmd


def wait(cond, sec=6):
    end = time.time() + sec
    while time.time() < end:
        if js('return ' + cond):
            return
        time.sleep(.03)
    raise AssertionError(f'기다려도 안 됨: {cond} · 지금 {js("return typeof page === `undefined` ? location.href : [page, G.mode, ov.textContent.slice(0, 200)]")}')


def touch(kind, *points):
    cdp('Input.dispatchTouchEvent', {'type': kind, 'touchPoints': [{'x': x, 'y': y} for x, y in points]})


def tap(sel):
    """그 단추를 화면에서 실제로 누름 (다른 것에 가려 있으면 눌리지 않음)"""
    x, y = js("const e = document.querySelector(arguments[0]); e.scrollIntoView({block: 'nearest'}); const r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]", sel)
    touch('touchStart', (x, y))
    touch('touchEnd')
    time.sleep(.05)


def load(path, ready='true'):
    for _ in range(4):      # 크롬이 막 떴을 때 첫 연결이 끊겨 오류 화면이 뜨는 일이 가끔 있음
        d.get(BASE + path)
        if js('return location.protocol') == 'http:':
            break
        time.sleep(.5)
    wait(ready)


def open_game(query=''):
    load('/games/seogo/' + query, "typeof page !== 'undefined' && page === 'home' && ready")


def step(name):
    print(f'{time.time() - started:5.1f}s {name}', flush=True)


def painted():
    """한 장면을 그려 보고 색이 몇 가지인지 (아무것도 안 그려졌으면 1)"""
    return js("draw(); const c = document.createElement('canvas'); c.width = c.height = 40; const x = c.getContext('2d'); x.drawImage(cv, 0, 0, 40, 40); return new Set(new Uint32Array(x.getImageData(0, 0, 40, 40).data.buffer)).size")


text = lambda sel: js("const e = document.querySelector(arguments[0]); return e ? e.innerText.replace(/\\s+/g, ' ').trim() : null", sel)
saved = lambda: games.state(me)['run']
SWARM = "for (let i = 0; i < 14; i++) spawn('worm', G.x + i - 7, G.y + 4);"
started = time.time()


def device(phone):
    cdp('Emulation.setTouchEmulationEnabled', {'enabled': phone, 'maxTouchPoints': 5})
    cdp('Emulation.setUserAgentOverride', {'userAgent': 'Mozilla/5.0 (%s) AppleWebKit/537.36 Chrome/159.0 Safari/537.36' % ('Linux; Android 15' if phone else 'Windows NT 10.0; Win64; x64')})


def as_app():
    """주소에 ?web이 없으면 YeYe홈 앱 안인 것처럼"""
    cdp('Page.addScriptToEvaluateOnNewDocument', {'source': "if (!location.search.includes('web')) window.LedgerApp = {}"})


def play():
    device(phone=True)

    # ---- 게임 목록 → 처음 화면
    load('/games/', "document.getElementById('seogo-play').textContent !== ''"); time.sleep(.4)
    assert text('#seogo-status') == '새 게임을 시작해 보세요' and text('#seogo-play') == '시작' and text('#seogo-records') == ''
    assert js("return document.querySelector('#game-seogo img').naturalWidth > 0")
    tap('#game-seogo')
    wait("location.pathname === '/games/seogo/' && typeof ready !== 'undefined' && ready")
    assert text('.go') == '스테이지 큰 서고 캐릭터 견습 사서 재주 아직 없어요 시작하기 스틱 왼쪽 아래 고정 바꾸기 스틱으로 움직이고, 공격은 저절로 나가요.', text('.go')
    assert text('.rank').startswith('이번 주 가족 순위') and 'mama1 6:40 12,250' in text('.rank'), text('.rank')
    assert js("return document.getElementById('site-top').offsetHeight > 0")
    assert js("const l = ov.querySelector('.logo'); return l.naturalWidth > 0 && l.alt") == '서고의 밤' and '해금 0/19' in text('.three')
    # 처음 화면의 한 줄로도 바꾸고, 이 기기가 기억함
    tap('.holdline'); assert text('.holdline') == '스틱 누른 곳에 나타남 바꾸기' and js("return page === 'home' && store.get('hold') === 'any'"), text('.holdline')
    open_game(); assert text('.holdline') == '스틱 누른 곳에 나타남 바꾸기'
    tap('.holdline'); assert text('.holdline') == '스틱 왼쪽 아래 고정 바꾸기'
    step('처음 화면')

    # ---- 시작: 위쪽 바가 사라지고, 왼쪽 아래에 고정한 스틱으로 움직이고, 1초 움직이면 안내가 사라지고, 떼면 멈춤
    tap('[data-do=begin]')
    wait("G.mode === 'play' && !G.bot && page === 'play'")
    assert js("return document.getElementById('site-top').offsetHeight") == 0 and text('#time') in ('10:00', '9:59')
    assert text('#hint') == '왼쪽 아래 스틱을 움직여 보세요' and js("return document.getElementById('hint').classList.contains('on')")
    PAD = "(r => [r.x + r.width / 2, r.y + r.height / 2])(document.getElementById('pad').getBoundingClientRect())"
    px, py = js('return ' + PAD)
    assert px < 120 and py > 844 - 120 and js("return getComputedStyle(document.getElementById('pad')).visibility") == 'visible', (px, py)
    # 스틱에서 먼 곳(오른쪽 아래, 위쪽)은 끌어도 움직이지 않음
    for x, y in ((300, 700), (100, 400)):
        touch('touchStart', (x, y)); touch('touchMove', (x + 40, y)); time.sleep(.2); touch('touchEnd')
        assert js('return [G.x, G.y, joy.on]') == [0, 0, False], (x, y)
    # 가운데가 아닌 곳을 눌러도 스틱 가운데에서 그쪽으로 가고, 멀리 끌어도 스틱은 제자리. 손잡이는 스틱 안에 머묾
    touch('touchStart', (px + 30, py)); touch('touchMove', (px + 80, py)); touch('touchMove', (px + 190, py))
    wait("!document.getElementById('hint').classList.contains('on')")      # PC가 바쁘면 게임 안의 1초가 더 걸림
    x, y = js('return [G.x, G.y]')
    assert x > 100 and abs(y) < 5, (x, y)
    knob = "(r => r.x + r.width / 2)(document.querySelector('#pad i').getBoundingClientRect())"
    assert js('return ' + PAD) == [px, py] and 30 < js('return ' + knob) - px < 40, js('return ' + knob)
    touch('touchMove', (px + 60, py - 80)); touch('touchMove', (px, py - 80)); time.sleep(.4)
    assert js('return G.y') < y - 20
    touch('touchEnd'); time.sleep(.12)
    a = js('return [G.x, G.y]'); time.sleep(.25)
    assert a == js('return [G.x, G.y]') and abs(js('return ' + knob) - px) < 1
    # 멈춤 화면에서 '누른 곳에 나타남'을 고르면: 안 누를 때는 안 보이고, 오른쪽 위를 눌러도 거기에 나타나 움직이고, 멀리 끌면 따라옴
    held_now = lambda: js("return [...document.querySelectorAll('.hold [data-hold]')].map(b => b.dataset.hold + b.getAttribute('aria-pressed'))")
    seen_pad = lambda: js("return getComputedStyle(document.getElementById('pad')).visibility") == 'visible'
    tap('#pause'); wait("page === 'pause'"); assert held_now() == ['fixtrue', 'anyfalse'] and text('.hold') == '스틱 왼쪽 아래 고정 누른 곳에 나타남', (held_now(), text('.hold'))
    tap('[data-hold=any]'); assert held_now() == ['fixfalse', 'anytrue'] and js("return store.get('hold')") == 'any'
    tap('[data-do=go]'); wait("page === 'play'"); time.sleep(.1); assert not seen_pad()
    x = js('return G.x')
    touch('touchStart', (280, 300)); touch('touchMove', (310, 300)); time.sleep(.25)
    at = js('return ' + PAD); assert seen_pad() and abs(at[0] - 280) < 1 and abs(at[1] - 300) < 1 and js('return G.x') > x + 15, (at, js('return G.x'), x)
    touch('touchMove', (180, 300)); time.sleep(.25); at = js('return ' + PAD); assert 225 < at[0] < 240, at      # 가운데가 52만큼 떨어져 따라옴
    touch('touchEnd'); time.sleep(.12); assert not seen_pad() and not js('return joy.on')
    # 다시 고정으로: 제자리로 돌아오고 먼 곳은 안 먹음
    tap('#pause'); wait("page === 'pause'"); tap('[data-hold=fix]'); tap('[data-do=go]'); wait("page === 'play'"); time.sleep(.1)
    assert js('return ' + PAD) == [px, py] and seen_pad()
    touch('touchStart', (280, 300)); touch('touchMove', (310, 300)); assert not js('return joy.on'); touch('touchEnd')
    step('손가락으로 움직이기·스틱 고르기')

    # ---- 레벨업: 셋 중 하나, 고르는 동안 시간이 멈춤, 다시 뽑기, 누른 것이 들어옴
    js('G.pend = 1; G.hp = 100'); wait("page === 'level'")
    t = js('return G.t'); time.sleep(.35)
    assert js("return document.querySelectorAll('.card').length") == 3 and js('return G.t') == t
    tap('[data-do=roll]')
    assert js('return G.roll') == 1 and text('[data-do=roll]') == '다시 뽑기 · 1번 남음'
    name = text('.card b')
    had = js('return JSON.stringify([G.w.map(w => w.k + w.l), G.tl])')
    # 열리자마자(0.28초 안) 누른 것은 고르지 않음. PC가 바빠도 같은 결과가 나오게 여는 순간과 누르는 것을 한 번에
    js("openAt = performance.now(); document.querySelector('.card').click()"); assert js('return page') == 'level'
    time.sleep(.3); tap('.card'); wait("page === 'play'")
    assert js('return JSON.stringify([G.w.map(w => w.k + w.l), G.tl])') != had, name
    # 고르던 채로 닫아도 같은 카드가 그대로
    js('G.pend = 1'); wait("page === 'level'")
    names = js("return [...document.querySelectorAll('.card b')].map(b => b.textContent)")
    js("window.dispatchEvent(new Event('pagehide'))"); time.sleep(.2)
    open_game()
    assert '이어서 하기 레벨 1, 새벽까지 9:5' in text('.go'), text('.go')
    tap('[data-do=resume]'); wait("page === 'level'")
    assert js("return [...document.querySelectorAll('.card b')].map(b => b.textContent)") == names
    time.sleep(.3); tap('.card'); wait("page === 'play'")
    step('레벨업')

    # ---- 멈춤: 서버에 바로 저장, 계속하기, 소리 끔은 기억
    js("G.t = 200; G.ev = EVENTS.findIndex(e => e[0] > 200); G.lv = 14; G.w[0].l = 4; G.hp = 80; G.gold = 33; G.kills = 700")
    tap('#pause'); wait("page === 'pause'"); time.sleep(.2)
    run = saved()
    assert run['data']['lv'] == 14 and run['data']['kills'] >= 700 and run['data']['t'] >= 200, run
    tap('[data-do=go]'); wait("page === 'play'")
    tap('#mute'); assert js('return muted') and js("return document.getElementById('mute').getAttribute('aria-label')") == '소리 켜기'
    # 저장하고 나가기 → 처음 화면·게임 목록에 하던 판 → 새로 열어 이어서
    tap('#pause'); wait("page === 'pause'"); tap('[data-do=later]'); wait("page === 'home'")
    assert text('.go').startswith('이어서 하기 레벨 14, 새벽까지 6:'), text('.go')
    load('/games/', "document.getElementById('seogo-play').textContent === '이어서'")
    assert text('#seogo-status').startswith('하던 판: 레벨 14, 새벽까지 6:') and text('#seogo-play') == '이어서', text('#seogo-status')
    open_game()
    assert js('return muted')
    tap('[data-do=resume]'); wait("page === 'play' && !G.bot")
    now = js('return [G.lv, G.t, G.w[0].l, Math.round(G.hp), Math.floor(G.gold), G.kills]')
    assert now[0] == 14 and 200 < now[1] < 210 and now[2] == 4 and now[4] == 33 and now[5] >= 700, now
    step('저장하고 이어서 하기')

    # ---- 사건: 위쪽 줄에 할 일이 보이고, 나갔다가 이어서 해도 하던 만큼 남아 있고, 해내면 상자
    js("G.inv = 1e9; G.need = 1e9; foes.clear(); G.quest = null; G.plan = ['seal', 'seal', 'shop', 'shop']; G.late = 0"); wait("G.quest && document.getElementById('boss').classList.contains('on')")
    assert text('#toast') == '봉인 지키기: 빛나는 원 안에서 버티세요' and text('#boss').startswith('봉인 안으로 2') and js('return aims().length') == 1, (text('#toast'), text('#boss'))
    js('[G.x, G.y] = G.quest.p[0]; G.quest.n = 7'); wait("document.getElementById('boss-name').textContent === '봉인 지키기'")
    assert painted() > 100 and 0.3 < js("return parseFloat(document.getElementById('boss-hp').style.transform.slice(7))") < .5, js("return document.getElementById('boss-hp').style.cssText")
    tap('#pause'); wait("page === 'pause'"); tap('[data-do=later]'); wait("page === 'home'"); open_game()
    tap('[data-do=resume]'); wait("page === 'play' && G.quest && G.quest.k === 'seal' && G.quest.n >= 7 && away(G.quest.p[0]) < 2")
    js('G.inv = 1e9; G.need = 1e9; G.pend = 0; G.quest.n = 19.8'); wait("page === 'level' && deck === 'card'"); assert js('return G.quest === null && G.boxes === 1 && G.feats === 1')
    time.sleep(.3); tap('.card'); wait("page === 'play'")
    # 유물: 셋 중 하나, 다시 뽑기는 없고, 고르다 닫아도 같은 셋. 고르면 위쪽 줄과 멈춤 화면에 보임
    js('G.down = 1; G.due = 1; G.wait = 0'); wait("page === 'level' && deck === 'relic'")
    assert text('.level h2') == '책벌레 여왕의 유물' and js("return [document.querySelectorAll('.card .bad').length, document.querySelectorAll('[data-do=roll]').length]") == [3, 0], text('.level')
    names = js("return [...document.querySelectorAll('.card b')].map(b => b.textContent)")
    js("window.dispatchEvent(new Event('pagehide'))"); time.sleep(.2); open_game(); tap('[data-do=resume]'); wait("page === 'level' && deck === 'relic'")
    assert js("return [...document.querySelectorAll('.card b')].map(b => b.textContent)") == names
    js("openAt = performance.now(); document.querySelector('.card').click()"); assert js('return page') == 'level'      # 열리자마자 누른 것은 고르지 않음
    time.sleep(.5); tap('.card'); wait("page === 'play'")
    assert js('return G.rel.map(k => RELIC[k].n)') == names[:1] and text('#toast').startswith(names[0]), (js('return G.rel'), text('#toast'))
    js("G.rel = ['sand', 'star']; calc(); G.inv = 1e9; G.need = 1e9; foes.clear()"); wait("document.querySelectorAll('#slots .relic').length === 2")
    tap('#pause'); wait("page === 'pause'"); assert js("return [...document.querySelectorAll('.rel b')].map(b => b.textContent)") == ['깨진 모래시계', '별 항아리']
    tap('[data-do=go]'); wait("page === 'play'"); js('G.pend = 1'); wait("page === 'level' && deck === 'card'")
    assert text('[data-do=roll]') == '다시 뽑기 · 모래시계가 깨져 못 써요' and js("return document.querySelector('[data-do=roll]').disabled"); time.sleep(.3); tap('.card'); wait("page === 'play'")
    # 상인: 모자란 것은 못 사고, 안 사면 금화가 그대로, 사면 줄어듦. 보다가 닫으면 이어서 할 때 다시 보여 줌
    js("G.gold = 100; gems.clear(); foes.clear(); G.quest = null; G.late = 2"); wait("G.quest && G.quest.k === 'shop'"); js('[G.x, G.y] = G.quest.p[0]'); wait("page === 'level' && deck === 'shop'")
    assert text('.seller') == '떠돌이 상인 하나만 팔고 떠나요 이 판에서 모은 금화 100닢' and js("return [...document.querySelectorAll('.card')].map(c => c.disabled)") == [False, True, True], text('.seller')
    js("window.dispatchEvent(new Event('pagehide'))"); time.sleep(.2); open_game(); tap('[data-do=resume]'); wait("page === 'level' && deck === 'shop'")
    time.sleep(.5); js('choose(2)'); assert js("return page === 'level' && G.gold") == 100
    tap('[data-do=pass]'); wait("page === 'play' && G.quest === null"); assert js('return G.gold') == 100
    js("gems.clear(); foes.clear(); G.inv = 1e9; G.need = 1e9; G.late = 3"); wait("G.quest && G.quest.k === 'shop'"); js('[G.x, G.y] = G.quest.p[0]'); wait("page === 'level' && deck === 'shop'")
    most = js('return G.m.max'); time.sleep(.5); tap('.card'); wait("page === 'play'"); assert js('return [Math.floor(G.gold) < 40, G.m.max, G.hp === G.m.max, G.quest]') == [True, most + 15, True, None], js('return [G.gold, G.m.max, G.hp]')
    js("G.rel = []; G.brew = 0; G.need = needFor(G.lv); calc()")
    step('사건·유물·상인')

    # ---- 쓰러짐: 한 번은 다시 일어나고, 두 번째에 끝. 점수는 서버와 같고 순위에 오름
    js('G.pend = 0; G.xp = 0; G.hp = 1; G.inv = 0;' + SWARM); wait('G.life === 0')
    assert js("return G.mode === 'play' && G.hp >= 50") and '한 번 더 일어났어요' in text('#toast')
    js('G.pend = 0; G.xp = 0; G.hp = 1; G.inv = 0;' + SWARM); wait("page === 'over' && document.getElementById('gain').textContent.includes('모두')")
    out = js("return [score(false), purse(false), document.querySelector('.over h2').textContent, [...document.querySelectorAll('.sum dd')].map(e => e.textContent)]")
    st = games.state(me)
    assert out[2] == '쓰러졌어요' and st['best']['score'] == out[0] == int(out[3][3].replace(',', '')) and st['gold'] == out[1] and st['run'] is None, (out, st['best'], st['gold'])
    assert '내 최고 점수를 새로 세웠어요' in text('.gain') and '큰 서고에서 이번 주 가족 2위예요. mama1까지' in text('.gain'), text('.gain')
    step('쓰러짐과 점수')

    # ---- 새벽: 한 판 더 → 10분을 버티면 이김, 1위
    tap('[data-do=begin]'); wait("page === 'play' && G.t < 2")
    js('G.t = 599.8; G.ev = EVENTS.length; G.down = 3; G.kills = 9000; G.lv = 40; G.inv = 99; G.gold = 500')
    wait("page === 'over' && document.getElementById('gain').textContent.includes('모두')")
    st = games.state(me)
    assert text('.over h2') == '새벽이 왔어요' and st['wins'] == 1 and st['best']['score'] == js('return score(true)') >= 33500, st['best']
    assert '이번 주 가족 1위예요' in text('.gain') and st['gold'] >= 700, (text('.gain'), st['gold'])
    # 이 판으로 새로 열린 것이 결과에 나오고, 다음에 열릴 것도 나옴
    fresh = js("return [...document.querySelectorAll('.fresh .gift b')].map(b => b.textContent)")
    assert fresh == ['눈 내린 안마당', '우체부', '순찰 할아버지', '책장 바람', '바늘과 실', '단단한 밤'] and len(js("return [...document.querySelectorAll('#soon .thing')].map(b => b.dataset.see)")) == 2, fresh
    time.sleep(.4)      # 새로 열린 것이 끼어들어 단추가 밀린 바로 뒤에는 누른 것을 받지 않음
    step('새벽')

    # ---- 계속 버티기: 이긴 판을 무기 그대로 이어 감. 새 판이 아니라 점수와 판 수는 그대로
    assert text('.longer').startswith('끝없는 밤 지금 무기 그대로 더 버텨요') and js("return ov.querySelectorAll('.fresh button').length") == 0, text('.longer')
    was, plays = js('return [G.lv, G.w.map(w => w.k + w.l).join()]'), st['plays']
    tap('[data-do=goOn]'); wait("page === 'play' && G.endless")
    assert js('return [G.lv, G.w.map(w => w.k + w.l).join()]') == was and text('#until') == '끝없는 밤' and text('#time') == '0:00', (text('#until'), text('#time'))
    # 보스가 나올 때: 크게 보여 주는 동안 시간이 멈추고, 나오자마자 누른 것은 안 먹고, 조금 뒤에 누르면 바로 넘어감
    js('G.inv = 1e9; G.need = 1e9; G.pend = 0; G.t = 604.95'); wait("G.scene && document.getElementById('scene').classList.contains('on')")
    assert text('.said') == '끝없는 밤, 1번째 보스 여왕나방 날개 가루의 벌어진 틈으로 피하세요' and js("return document.querySelectorAll('.figs canvas').length") == 1, text('.said')
    t = js('G.scene.t = 0; skip(); return G.t'); assert js('return !!G.scene')
    js('G.scene.t = .5'); assert js('return G.t') == t
    touch('touchStart', (300, 300)); touch('touchEnd'); wait("!G.scene && !document.getElementById('scene').classList.contains('on')")
    wait("document.getElementById('boss').classList.contains('on')"); assert text('#boss-name') == '여왕나방' and painted() > 100, text('#boss-name')
    js("present('둘째 모습', SECOND.boss.turn, SECOND.boss.tip, ['boss2'], true)"); wait("document.querySelector('#scene.on.flash svg')"); wait('!G.scene', 4)     # 그대로 두면 저절로 넘어감
    # 저장하고 나갔다가 이어서
    tap('#pause'); wait("page === 'pause'"); tap('[data-do=later]'); wait("page === 'home'"); assert '끝없는 밤 0:0' in text('.go .main'), text('.go')
    load('/games/', "document.getElementById('seogo-play').textContent === '이어서'"); assert text('#seogo-status') .startswith('하던 판: 레벨 40, 끝없는 밤 0:0'), text('#seogo-status')
    open_game(); tap('[data-do=resume]'); wait("page === 'play' && G.endless && G.boss && G.boss.two")
    js('foes.a.forEach(e => e.dead = true); sweep(); G.boss = null; G.t = 664.2; G.ee = 8; G.life = 0; G.hp = 1; G.inv = 0; G.pend = 0; G.m.dodge = 0;' + SWARM); wait("page === 'over' && document.getElementById('gain').textContent.includes('모두')")
    old, st = st, games.state(me)
    assert text('.over h2').startswith('끝없는 밤 1:0') and '큰 서고의 끝없는 밤에서 이번 주 가족 1위예요' in text('.gain') and '내 가장 긴 밤을 새로 세웠어요' in text('.gain'), (text('.over h2'), text('.gain'))
    assert st['plays'] == plays and st['best'] == old['best'] and st['gold'] > old['gold'] and st['run'] is None and 63 <= st['week']['lib']['over'][0]['over'] <= 69, st['week']['lib']['over']
    time.sleep(.4)
    # ---- 힘 키우기: 금화가 줄고, 모자라면 못 누르고, 다음 판에 쓰이고, 그 판은 순위에 안 오름
    gold = st['gold']
    tap('#to-shop'); wait("page === 'shop'")
    assert js("return document.querySelectorAll('.powers li').length") == 9 and js("return document.querySelector('[data-buy=life]').disabled")
    tap('[data-buy=hp]'); wait('me.power.hp === 1')
    assert games.state(me)['gold'] == gold - 100 and text('.head .gold') == f'{gold - 100:,}' and text('[data-buy=hp]') == '200'
    # 밤참 가방: 챙기면 '챙겼어요'. 다음 한 판이 가져가고 없어짐
    tap('[data-counter=bag]'); assert js("return document.querySelectorAll('.kits li').length") == 4 and text('.counter [aria-selected=true]') == '밤참 가방'
    tap('[data-stow=rice]'); wait("me.bag.kit.length === 1"); assert '챙겼어요' in text('.kits .got') and games.state(me)['gold'] == gold - 190
    tap('[data-do=home]'); wait("page === 'home'")
    assert text('.switch') == '키운 힘과 밤참 가방 쓰기 이 판은 가족 순위에 안 올라가요' and js("return document.querySelector('.switch').getAttribute('aria-checked')") == 'true'
    tap('[data-do=begin]'); wait("page === 'play'")
    assert js('return [G.hp, G.m.max, G.rice, G.kit.join()]') == [110, 110, 1, 'rice'] and js('return me.bag.kit.length') == 0
    tap('#pause'); wait("page === 'pause'"); tap('[data-do=stop]'); wait("page === 'ask'"); tap('[data-do=yes]')
    wait("page === 'over' && document.getElementById('gain').textContent.includes('모두')")
    assert '준비물을 쓴 판이라 순위에는 안 올라가요' in text('.gain') and games.state(me)['bag']['kit'] == [] and text('.over h2') == '여기서 마쳤어요'
    with storage._db() as c:
        assert [r[0] for r in c.execute('SELECT ranked FROM seogo_scores WHERE user_id = ? ORDER BY id', (me,))] == [1, 1, 0]
    time.sleep(.4); tap('[data-do=home]'); wait("page === 'home'"); assert text('.switch').startswith('키운 힘 쓰기 이 판은'); tap('.switch')
    assert text('.switch').endswith('끄고 한 판은 가족 순위에 올라가요')
    tap('[data-do=begin]'); wait("page === 'play'"); assert js('return G.m.max') == 100
    step('끝없는 밤·힘 키우기·밤참 가방')

    # ---- 고르기: 새로 열린 스테이지·캐릭터·재주를 골라 시작하고, 잠긴 것은 금화로 바로 엶
    tap('#pause'); wait("page === 'pause'"); tap('[data-do=later]'); wait("page === 'home'")
    with storage._db() as c, c:
        c.execute('UPDATE seogo_saves SET run_id = NULL, run_seq = 0, run_json = NULL WHERE user_id = ?', (me,))
    js("held = null; store.set('run', null); home()")
    assert text('.choices') == '스테이지 큰 서고 캐릭터 견습 사서 재주 구르기', text('.choices')
    tap('.choice[data-tab=stage]'); wait("page === 'pick' && !G.freeze")
    assert text('.peek h2') == '큰 서고' and js("return document.querySelectorAll('.thing').length") == 4 and text('.foot') == '이대로 하기'
    tap('[data-see="stage.press"]'); assert text('.foot .btn').startswith('금화 1,500닢이면') and js("return document.querySelector('.foot .btn').disabled")
    tap('[data-see="stage.yard"]'); assert text('.peek h2') == '눈 내린 안마당' and js("return G.stage === 'yard' && G.boss.k === 'snowman'"); time.sleep(.3)
    assert painted() > 100 and js("return bakedAt") == 'yard'
    tap('[data-do=take]'); wait("page === 'home'"); assert text('.choice b') == '눈 내린 안마당' and '눈 내린 안마당, 일요일 밤까지 아직 아무도 없어요' in text('.rank'), text('.rank')
    assert 'hall-yard' in js("return getComputedStyle(stage).getPropertyValue('--sg-hall')")
    tap('.choice[data-tab=hero]'); wait("page === 'pick'"); tap('[data-see="hero.post"]'); tap('[data-do=take]'); wait("page === 'home'")
    with storage._db() as c, c:
        c.execute('UPDATE seogo_saves SET gold = 1000 WHERE user_id = ?', (me,))
    js("seenAt = -1e6; window.appTabHidden(); window.dispatchEvent(new Event('online'))"); wait('me.gold === 1000')
    tap('[data-do=pick]'); wait("page === 'pick'"); tap('.tabs [data-tab=skill]'); tap('[data-see="skill.clock"]')
    assert '바로 열기' in text('.foot'), text('.foot')
    tap('[data-do=unlock]'); wait("me.gold === 100 && ov.querySelector('[data-do=take]')")
    assert games.state(me)['locks']['skill.clock']['open'] and games.state(me)['locks']['skill.clock']['have'] == 0
    tap('[data-do=take]'); wait("page === 'home'")
    assert text('.choices') == '스테이지 눈 내린 안마당 캐릭터 우체부 재주 시간 멈춤', text('.choices')
    # 재주 단추: 한 손가락으로 끌면서 다른 손가락으로 누름. 쓰고 나면 남은 시간이 보이고 바로 또 누르면 아무 일도 없음
    tap('[data-do=begin]'); wait("page === 'play'")
    assert js('return [G.stage, G.hero, G.skill, G.w[0].k, G.m.max]') == ['yard', 'post', 'clock', 'mail', 95] and js("return G.open.slice().sort()") == ['needle']
    assert text('#hint') == '왼쪽 아래 스틱을 움직여 보세요. 재주는 오른쪽 아래 단추예요.', text('#hint')
    ux, uy = js("const r = document.getElementById('use').getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]")
    touch('touchStart', (82, 760)); touch('touchMove', (30, 760)); time.sleep(.2)
    touch('touchStart', (30, 760), (ux, uy)); time.sleep(.15)
    assert js('return G.freeze > 0 && G.scd > 5'), js('return [G.freeze, G.scd]')
    x = js('return G.x'); touch('touchEnd'); assert x < -20
    assert text('#use-left').isdigit() and js("return document.getElementById('use').classList.contains('wait')")
    left = js('return G.scd'); tap('#use'); assert js('return G.scd') <= left
    # 이 스테이지의 순위에만 오르고, 하던 판에는 스테이지 이름이 보임
    tap('#pause'); wait("page === 'pause'"); time.sleep(.2); assert saved()['data']['stage'] == 'yard'
    tap('[data-do=later]'); wait("page === 'home'"); assert '눈 내린 안마당, 레벨 1' in text('.go .main'), text('.go')
    open_game(); assert text('.choices') == '스테이지 눈 내린 안마당 캐릭터 우체부 재주 시간 멈춤'
    tap('[data-do=resume]'); wait("page === 'play' && G.stage === 'yard' && G.skill === 'clock'")
    js('G.t = 310; G.ev = EVENTS.length; G.kills = 900; G.life = 0; G.hp = 1; G.inv = 0; G.pend = 0; G.xp = 0; G.dodged = 1e9;' + SWARM)
    wait("page === 'over' && !!document.querySelector('.fresh')")
    assert '눈 내린 안마당에서 이번 주 가족 1위예요' in text('.gain') and js("return [...document.querySelectorAll('.fresh .gift b')].map(b => b.textContent)") == ['처마 종'], (text('.gain'), text('.fresh'))
    time.sleep(.4); tap('.gift'); wait("page === 'pick'"); assert text('.peek h2') == '처마 종'
    tap('[data-evo="1"]'); assert text('.peek h2') == '새벽종' and js('return G.w[0].e')
    assert js('return window.ledgerBack()') is True and js('return page') == 'home' and js('return view.lift') == 0
    load('/games/', "document.getElementById('seogo-play').textContent === '시작' && document.getElementById('seogo-records').textContent.includes('이번 주 안마당 1위')")
    step('고르기·해금·재주')

    # ---- 깊은 밤: 이긴 다음 단계까지만 고를 수 있고, 고른 것을 기억함. 옷장: 사면 바로 입고 판에도 그 모습으로 나옴
    open_game(); js("store.set('chosen', {}); home()")
    assert text('.nightline') == '보통 밤 깊은 밤 1단계까지 열렸어요 바꾸기' and js("return ov.querySelectorAll('.moons .lit').length") == 0, text('.nightline')
    tap('.nightline'); wait("page === 'deep'"); assert js("return [...document.querySelectorAll('.nights button')].map(b => b.disabled)") == [False, False, True, True, True, True] and text('.stay') == '보통 밤으로 하기'
    tap('[data-deep="1"]'); assert text('.stay') == '1단계로 하기'; tap('[data-do=takeNight]'); wait("page === 'home'")
    assert text('.nightline') == '깊은 밤 1단계 금화 20% 더, 적이 25% 더 단단해요 바꾸기', text('.nightline')
    with storage._db() as c, c:
        c.execute('UPDATE seogo_saves SET gold = 1250 WHERE user_id = ?', (me,))
    open_game(); assert text('.nightline').startswith('깊은 밤 1단계'); tap('[data-do=shop]'); wait("page === 'shop'"); tap('[data-counter=coat]')
    assert js("return document.querySelectorAll('.coat').length") == 14 and js("return [...document.querySelectorAll('.coat img')].every(i => i.src.startsWith('data:'))") and '아직 잠긴 캐릭터예요' in text('.shop')
    assert js("return document.querySelector('[data-wear=snow]').disabled") and js("return !document.querySelector('[data-wear=star], [data-wear=tiger]')")      # 모자란 것, 도전으로 받는 것, 잠긴 캐릭터의 것
    tap('[data-wear=han]'); wait("me.bag.wear.lib === 'han'"); assert text('.coat.on') == '설빔 입고 있어요' and games.state(me)['gold'] == 50, text('.coat.on')
    assert js('return window.ledgerBack()') is True and js('return page') == 'home'
    tap('[data-do=begin]'); wait("page === 'play'"); js("G.skill = ''"); time.sleep(.2)
    assert js('return [G.deep, G.coat, bakedAt]') == [1, 'cHan', 'libcHan'] and painted() > 100, js('return [G.deep, G.coat, bakedAt]')
    step('깊은 밤·옷장')

    # ---- 다른 기기에서 그 판을 더 했으면: 이어서 하려 할 때 바로 알리고 그 판으로 바꿔 놓음
    tap('#pause'); wait("page === 'pause'"); tap('[data-do=later]'); wait("page === 'home'")
    end = time.time() + 6
    while (saved() or {}).get('seq') != js('return held.seq'):      # 마지막 저장이 서버에 닿을 때까지
        assert time.time() < end, saved(); time.sleep(.03)
    run = saved()
    games.save(me, run['id'], run['seq'] + 20, {**run['data'], 't': 333.0, 'lv': 21, 'ev': 27})
    # 처음 화면을 15초 넘게 열어 두었으면 누르는 순간 상태도 새로 읽음. 그 답이 저장의 답보다 늦게 와도 알림이 남아 있어야 함
    js("seenAt = -1e6; window.late = 0; const real = window.fetch; window.fetch = async (u, o) => { const r = await real(u, o); if (!o || o.method !== 'POST') { while (!document.querySelector('.word')) await new Promise(f => setTimeout(f, 20)); await new Promise(f => setTimeout(f, 200)); window.fetch = real; setTimeout(() => window.late++, 100); } return r; }")
    tap('[data-do=resume]'); wait("page === 'home' && !!document.querySelector('.word')"); wait('late === 1')
    assert text('.word') == '다른 기기에서 더 진행한 판이 있어요' and '레벨 21, 새벽까지 4:27' in text('.go'), text('.go')
    tap('[data-do=resume]'); wait("page === 'play'"); assert js('return G.lv') == 21
    # 하는 중에 다른 기기가 그 판을 끝냄 → 다음 저장 때 알리고 멈춤
    games.finish(me, run['id'], {'secs': 340, 'kills': 1500, 'level': 21, 'bosses': 1, 'win': False, 'gold': 90, 'ranked': True})
    js('keep(true)'); wait("page === 'home' && !!document.querySelector('.word')")
    assert text('.word') == '이 판은 다른 기기에서 끝났어요' and text('.go .main') == '시작하기' and js("return store.get('run')") is None
    # 다른 화면에 다녀오면 지난 알림은 안 나옴
    tap('[data-do=book]'); wait("page === 'book'"); tap('[data-do=home]'); wait("page === 'home'")
    assert text('.word') is None, text('.word')
    # 새로 시작: 하던 판은 끝난 것으로 셈
    tap('[data-do=begin]'); wait("page === 'play'"); js('G.t = 100; G.kills = 300'); tap('#pause'); wait("page === 'pause'"); tap('[data-do=later]'); wait("page === 'home'")
    plays = games.state(me)['plays']; old = saved()['id']
    tap('[data-do=again]'); wait("page === 'ask'"); tap('[data-do=yes]'); wait("page === 'play' && G.t < 3")
    end = time.time() + 6
    while games.state(me)['plays'] != plays + 1 or (saved() or {'id': old})['id'] == old:      # 끝난 판의 결과와 새 판의 첫 저장이 서버에 닿을 때까지
        assert time.time() < end, (plays, games.state(me)['plays'], old, saved()); time.sleep(.03)
    step('다른 기기')

    # ---- 연결이 끊김: 하던 판과 결과를 이 기기에 두었다가, 다시 닿으면 한 번만 올림
    cdp('Network.enable', {})
    net = lambda off: cdp('Network.emulateNetworkConditions', {'offline': off, 'latency': 0, 'downloadThroughput': -1, 'uploadThroughput': -1})
    st = games.state(me)
    net(True)
    js("G.t = 120; G.kills = 400; G.life = 0; G.hp = 1; G.inv = 0; G.pend = 0;" + SWARM)
    wait("page === 'over' && document.getElementById('gain').textContent.includes('닿지')")
    want, n = js("return [score(false), store.get('unsent').length]")
    assert n == 1 and games.state(me)['plays'] == st['plays']
    tap('[data-do=home]'); wait("page === 'home'")
    net(False)
    js("seenAt = -1e6; window.appTabHidden()"); time.sleep(.1); js("window.dispatchEvent(new Event('online'))")
    wait("store.get('unsent').length === 0"); time.sleep(.2)
    now = games.state(me)
    assert now['plays'] == st['plays'] + 1 and now['gold'] > st['gold'] and now['run'] is None, now
    with storage._db() as c:
        assert c.execute('SELECT score FROM seogo_scores ORDER BY id DESC LIMIT 1').fetchone()[0] == want
    # 끊긴 채 멈춘 판: 이 기기의 사본이 더 새것이면 그것으로 이어서
    tap('[data-do=begin]'); wait("page === 'play'"); time.sleep(.3)
    net(True); js('G.t = 250; G.ev = 21; G.lv = 17'); tap('#pause'); wait("page === 'pause'"); time.sleep(.2); net(False)
    assert saved()['data']['lv'] == 1
    open_game()
    assert '레벨 17, 새벽까지 5:' in text('.go') and saved()['data']['lv'] == 17, (text('.go'), saved()['data']['lv'])
    step('연결이 끊겼을 때')

    # ---- 앱: 탭을 옮기면 멈추고 저장, 뒤로가기는 멈춤 → 저장하고 처음 화면 → 게임 목록(앱이 처리)
    tap('[data-do=resume]'); wait("page === 'play'")
    js('window.appTabHidden()'); assert js("return page === 'pause' && window.appGesture(1, 1) === ''")
    tap('[data-do=go]'); wait("page === 'play'")
    assert js('return window.ledgerBack()') is True and js('return page') == 'pause'
    assert js('return window.ledgerBack()') is True and js('return page') == 'home'
    tap('.nightline'); assert js("return page === 'deep' && window.ledgerBack()") is True and js('return page') == 'home'
    tap('[data-do=book]'); assert js('return page') == 'book' and js("return document.querySelectorAll('.book .combo li').length") == 14 and '구미호' in text('.book')
    assert js('return window.ledgerBack()') is True and js('return window.ledgerBack()') is False
    as_app(); open_game()
    assert js("return document.getElementById('site-top').offsetHeight") == 0 and text('.to-list') == '‹ 게임'
    step('앱')


def look():
    # ---- 화면 크기마다: 가로로 넘치지 않고, 꼭 눌러야 할 단추가 화면 안에 있음.
    #      처음 화면은 가장 길 때로: 하던 판과 키운 힘·준비물·깊은 밤이 있고, 순위에 넷과 지난주 1등이 있고, 나는 꼴찌
    device(phone=True); as_app()
    end = {'secs': 600, 'kills': 9000, 'level': 40, 'bosses': 3, 'win': True, 'gold': 300, 'ranked': True}
    for uid in ('papa1', 'kid01'):
        games.finish(accounts.user_for_token(common.member_login(login_id=uid, features=['yeye', 'games']))['id'], f'run-{uid}', end)
    games.finish(mom, 'run-mom-0', end)
    with storage._db() as c, c:
        c.execute("UPDATE seogo_scores SET created_at = datetime(created_at, '-7 days') WHERE run_id = 'run-mom-0'")
    games.over(accounts.user_for_token(common.member_login(login_id='papa1', features=['yeye', 'games']))['id'], 'run-papa1', {'secs': 200, 'gold': 1})
    for n in (0, 1):
        games.finish(me, f'run-look-{n}', {**end, 'kills': 10, 'bosses': 0, 'deep': n})
    games.buy(me, 'hp', 0); games.stow(me, 'rice'); games.stow(me, 'luck')
    LOOK = {'home': "store.set('deep', { lib: 1 }); held = { id: 'run-look-2', seq: 1, data: pack() }; home()", 'level': "begin(); G.pend = 1", 'pause': "begin(); for (const k of ['orbit', 'lamp', 'cat', 'mail']) arm(k); pause()",
            'level-relic': "begin(); G.t = 100; G.rel = ['star']; G.down = 2; G.due = 1; G.wait = 0", 'level-shop': "begin(); G.t = 100; G.gold = 99; G.quest = { k: 'shop', t: 30, n: 0, on: 0, p: [[G.x, G.y]], id: 0 }",
            'pause-relic': "begin(); for (const k of ['orbit', 'lamp', 'cat', 'mail']) arm(k); G.rel = ['sand', 'heart']; pause()",
            'over': "begin(); G.dmg = {quill: 9, star: 8, thorn: 7, cat: 6, mail: 5}; finish(false, true)", 'over-win': "begin(); G.t = RUN; G.down = 3; G.mode = 'over'; G.dmg = {quill: 9, star: 8, thorn: 7, cat: 6, mail: 5}; finish(true)",
            'over-late': "goOn(); G.t = 700; G.dmg = {quill: 9, star: 8, thorn: 7, cat: 6, mail: 5}; finish(false)", 'shop': "counter = 'power'; shop()", 'shop-bag': "counter = 'bag'; shop()", 'shop-coat': "counter = 'coat'; shop()", 'deep': 'deepPage(2)', 'book': 'book()', 'pick': "openTab('hero')"}
    open_game(); js("setHold('any'); begin()"); assert text('#hint').startswith('아무 데나 누른 채 끌어 보세요'), text('#hint'); js("setHold('fix'); home()")
    for query in ('', '?web'):      # 앱, 브라우저(위쪽 바가 있음)
        open_game(query)
        assert js("return document.querySelectorAll('.rank li').length") >= 3 and '지난주 1등' in text('.rank')
        for w, h in ((360, 640), (390, 844), (844, 390), (820, 1180), (1280, 800)):
            d.set_window_size(w, h); wait(f'innerWidth === {w} && innerHeight === {h} && view.w > 0')
            for name, go in LOOK.items():
                js(go); wait(f"page === '{name.split('-')[0]}'"); time.sleep(.03)
                over, low = js("""const main = ov.querySelector('.btn.main, .card'), r = main && main.getBoundingClientRect();
                    return [Math.max(document.documentElement.scrollWidth - innerWidth, ov.scrollWidth - ov.clientWidth), r ? Math.round(r.bottom - innerHeight) : 0]""")
                assert over <= 0 and low <= 0, (w, h, query, name, over, low)
                if name.startswith('level-'):      # 유물과 상인의 것은 밀지 않아도 모두 보임
                    assert js('return ov.scrollHeight - ov.clientHeight') <= 0, (w, h, query, name)
                if name == 'home' and h > 480:      # 주인공과 책벌레 그림이 제목과 단추 사이에 보임 (눕힌 화면은 배경만)
                    top, tall, under = js("const at = s => ov.querySelector(s).getBoundingClientRect(), c = at('.cast'); return [c.top - at('.title').bottom, c.height, at('.go').top - c.bottom]")
                    assert top > -2 and tall > 60 and under > -2, (w, h, query, top, tall, under)
            # 보스를 크게 보여 주는 장면: 그림과 글이 화면 안에 있고, 이름은 한 줄(둘이 함께면 두 줄까지), 그림의 머리가 잘리지 않음
            js('begin()'); wait("page === 'play'")
            for shown in ("present(RANK[1], MOB.queen.n, SECOND.queen.hello, ['queen'], false)", "present('둘째 모습', SECOND.presser.turn, SECOND.presser.tip, ['presser2'], true)", "present('끝없는 밤, 4번째 보스', '푸른 불 도깨비와 달아오른 인쇄기', '둘이 함께 깨어났어요', ['candle2', 'presser2'], false)"):
                js(shown); wait("document.getElementById('scene').classList.contains('on')"); js("document.getElementById('scene').getAnimations({ subtree: true }).forEach(a => a.cancel())")
                b, lines, top, wide = js("const s = document.querySelector('.said'), b = s.querySelector('b'), r = s.getBoundingClientRect(), f = [...document.querySelectorAll('.figs canvas')].map(c => c.getBoundingClientRect()); return [r.bottom - innerHeight, b.getBoundingClientRect().height / parseFloat(getComputedStyle(b).lineHeight), Math.min(...f.map(c => c.top)), Math.max(...f.map(c => c.right)) - Math.min(...f.map(c => c.left)) - innerWidth]")
                assert b <= 0 and round(lines) <= (2 if '함께' in shown else 1) and top >= 0 and wide <= w * .12, (w, h, shown, b, lines, top, wide)
                js('G.scene = null; scene(null)')
            js('home()')
    step('화면 크기')

    # ---- PC: 방향키·W A S D, Esc·P로 멈춤, 숫자로 고르기, R로 다시 뽑기, 창을 벗어나면 멈춤
    device(phone=False)
    open_game('?web'); js("held = null; store.set('chosen', { skill: 'wind' }); begin()")
    assert text('#hint').startswith('방향키나 W A S D로')
    js('pause()'); assert js("return !document.querySelector('.hold')"); js("home()"); assert js("return !document.querySelector('.holdline')"); js("held = null; begin()")      # 스틱 고르기는 휴대폰·태블릿에만
    key = lambda k, sec: (ActionChains(d).key_down(k).perform(), time.sleep(sec), ActionChains(d).key_up(k).perform())
    x, y = js('return [G.x, G.y]'); key('d', .35); key(Keys.ARROW_UP, .35); a = js('return [G.x, G.y]')
    assert a[0] > x + 20 and a[1] < y - 20, (x, y, a)
    ActionChains(d).send_keys(Keys.ESCAPE).perform(); assert js('return page') == 'pause'
    ActionChains(d).send_keys('p').perform(); assert js('return page') == 'play'
    js('G.pend = 1'); wait("page === 'level'"); time.sleep(.3)
    ActionChains(d).send_keys('r').perform(); assert js('return G.roll') == 1
    time.sleep(.3); ActionChains(d).send_keys('2').perform(); assert js('return page') == 'play'
    js("G.t = 100; G.ev = EVENTS.length; G.gold = 90; G.quest = { k: 'shop', t: 30, n: 0, on: 0, p: [[G.x, G.y]], id: 0 }"); wait("page === 'level' && deck === 'shop'"); time.sleep(.5)
    ActionChains(d).send_keys('3').perform(); assert js('return page') == 'level'      # 모자라면 숫자로도 못 삼
    ActionChains(d).send_keys(Keys.ESCAPE).perform(); assert js("return page === 'play' && G.gold >= 90 && G.quest === null")      # Esc는 안 사기
    js('G.scd = 0'); ActionChains(d).send_keys(' ').perform(); assert js("return G.skill === 'wind' && G.scd > 10 && page === 'play'"); assert text('#hint').endswith('재주는 스페이스 키예요.')
    js("G.scd = 0; wake('boss')"); assert js('return !!G.scene'); js('G.scene.t = .5'); ActionChains(d).send_keys(' ').perform(); assert js('return G.scene === null && G.scd === 0')      # 보스를 보여 줄 때의 스페이스는 넘기기만 함
    js("window.dispatchEvent(new Event('blur'))"); assert js('return page') == 'pause'
    step('키보드')

    # ---- 진화한 무기를 다섯씩 들고 적과 보스를 한 화면에 그려도 오류가 없고 모두 적을 맞힘. 적 300마리 속도 재기가 끝남
    js("""go(); G.inv = 1e9; G.need = 1e9; window.armAll = list => { G.w = []; G.dmg = {}; for (const k of list) { arm(k); Object.assign(G.w[G.w.length - 1], { l: 5, e: true }); } };
        window.crowdOf = () => { G.inv = G.need = 1e9; const all = new Set(['bat', 'golem', ...STAGES.lib.mix.map(m => m[0]), ...STAGES[G.stage].mix.map(m => m[0]), ...STAGES[G.stage].foes]); for (const k of all) for (let i = 0; i < 4; i++) spawn(k); };""")
    # 스테이지마다 그 적·보스·캐릭터와, 무기 열넷을 나눠서
    for (st, hero, skill), five in zip((('lib', 'guard', 'roll'), ('yard', 'imp', 'wind'), ('press', 'printer', 'clock'), ('sky', 'rabbit', 'twin')), ('0, 5', '5, 10', '9, 14', '10, 14')):
        js(f"reset(false, {{}}, {{ stage: '{st}', hero: '{hero}', skill: '{skill}', open: WK }}); G.t = 200; G.ev = EVENTS.length; crowdOf(); wake(STAGES.{st}.boss); G.boss.y = G.y - 200; gift('charm'); gift('scroll'); gift('pouch'); armAll(WK.slice({five})); useSkill()")
        assert js('return [G.stage, G.boss.k]') == [st, {'lib': 'boss', 'yard': 'snowman', 'press': 'presser', 'sky': 'fox'}[st]]
        wait("(G.mode === 'level' && choose(0), G.w.every(w => G.dmg[w.k]))", 12)      # 골렘의 상자를 주우면 하나 고르고 이어서
    assert painted() > 200, painted()
    # 내 공격과 적이 한자리에 아무리 겹쳐도 주인공은 그대로 보이고(몸 한가운데의 색이 안 바뀜), 적이 쏜 것은 주인공보다 앞에 보임. 스테이지마다 다른 캐릭터로
    for st, hero in (('lib', 'lib'), ('yard', 'post'), ('press', 'guard'), ('sky', 'rabbit')):
        same, front = js("""reset(false, {}, { stage: arguments[0], hero: arguments[1], open: WK }); foes.clear(); G.w = [];
            const body = () => { draw(); const n = 12 * view.z, c = document.createElement('canvas'); c.width = c.height = 12; const x = c.getContext('2d', { willReadFrequently: true });
                x.drawImage(cv, (G.x - ox) * view.z - n / 2, (G.y + 10 - oy) * view.z - n / 2, n, n, 0, 0, 12, 12); return x.getImageData(0, 0, 12, 12).data; };
            const gap = (a, b) => a.reduce((most, v, i) => Math.max(most, Math.abs(v - b[i])), 0), alone = body();
            for (let i = 0; i < 40; i++) { Object.assign(bolts.get(), { k: 'type', g: i % 8, x: G.x + i % 5 - 2, y: G.y + 10, sc: 1.4, t: i, a: 0 }); spawn('golem', G.x, G.y + 12); }
            arm('cat'); G.w[0].e = true; G.cat = { x: G.x, y: G.y, vx: 0, vy: 0, dir: 1, ph: 0, run: 0, moving: false };
            const buried = body(); blot(G.x, G.y + 10, 0, 1, 1, 'x'); const hit = body();
            return [gap(alone, buried), gap(alone, hit)]""", st, hero)
        assert same <= 3 and front > 60, (st, hero, same, front)
    step('겹쳐도 주인공이 보임')
    js('home(); bench()'); wait("page === 'over'", 40)
    fps = text('.sum'); assert '평균' in fps and 'fps' in fps, fps
    step('속도 재기: ' + fps)

    # ---- 그래픽 장치를 잃으면 멈췄다가 되돌려 받는 대로 이어 가고, 보고 있는데도 안 돌아오면 2D 캔버스로 다시 열려 하던 판을 이어서
    js('begin(); G.inv = 1e9')
    if js('return !!gl'):
        js("window.kit = gl.getExtension('WEBGL_lose_context'); kit.loseContext()"); wait('!ATLAS')
        t = js('return G.t'); time.sleep(.3); assert js('return G.t') == t
        js('kit.restoreContext()'); wait(f'ATLAS && G.t > {t}'); assert painted() > 100
        js('kit.loseContext()'); time.sleep(4); assert js('return !!gl')
    else:
        js("sessionStorage.setItem('seogo-flat', '1'); location.reload()")
    wait("typeof gl !== 'undefined' && gl === null && page === 'home' && ready", 10)
    assert '이어서 하기' in text('.go')
    tap('[data-do=resume]') if js("return matchMedia('(pointer: coarse)').matches") else js("document.querySelector('[data-do=resume]').click()")
    wait("page === 'play'"); assert painted() > 100, painted()
    js('home()'); step('그래픽 장치를 잃었을 때')


try:
    for part in sys.argv[1:] or ('play', 'look'):
        {'play': play, 'look': look}[part]()
    # 끊어 본 연결과, 아직 누르지 않은 화면의 진동 안내 말고는 오류가 없음
    log = [m for m in d.get_log('browser') if m['level'] == 'SEVERE' and not any(w in m['message'] for w in ('ERR_INTERNET_DISCONNECTED', 'vibrate'))]
    assert not log, log[:3]
    print('OK e2e_seogo')
finally:
    d.quit()
    srv.shutdown()
