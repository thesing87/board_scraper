"""게임 '검은 종'(/games/blackbell/) 화면: 게임 목록에서 열기 → 마을을 걸어 상인에게 가면 창이 열림 → 사고 끼고 벼리고 새기고 맡기고 기술을 찍음 → 여정에서 납골당으로 → 싸우고 줍고
→ 문을 열어 마을에 다녀와도 하던 층이 그대로 → 쓰러지기와 층 끝내기 → 저장: 새로고침해도 하던 곳에서, 연결이 끊겨도, 다른 기기에서 더 했으면 물어보기, 두 창 → 앱의 뒤로가기·PC 자판
→ 지하 수로와 성채: 자료를 처음 갈 때 받기, 물길과 수문, 화로와 찬 기운, 두 대장, 그림이 끊겼을 때 → 주조소와 나락: 용암과 쇠다리, 작은 종과 사슬, 마지막 대장과 새벽 마을, 나락 창과 축복·이어 하기·순위 → 화면 크기마다 넘치거나 겹치지 않음 → 층마다 한 장면을 그리는 시간
→ 컴퓨터 조작: 누른 곳까지 걷기, 누른 괴물을 끝까지 베기, W A S D로 걸으며 커서 쪽 베기, 커서 쪽으로 나가는 기술과 구르기, 두 단추 함께, 가방에서 두 번 눌러 끼기 → 줍기: 금화만 저절로, 나머지는 곁에서 단추나 E로 하나씩
나눠 돌리려면 python tests/e2e_blackbell.py play · save · desk · equip · bind · pick · deep · forge · look · tall · speed"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import json, tempfile, threading, time, socket
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, accounts, blackbell
from selenium.webdriver import Chrome, ActionChains
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.chrome.options import Options

storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
threading.Thread(target=web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer).serve_forever, daemon=True).start()

o = Options()
for a in ['--headless=new', '--window-size=390,844', '--mute-audio', '--screen-info={1600x1200}', '--use-angle=d3d11', '--enable-gpu', '--ignore-gpu-blocklist', '--disable-direct-composition']:
    o.add_argument(a)
o.set_capability('goog:loggingPrefs', {'browser': 'ALL'})
d = Chrome(options=o)
d.set_script_timeout(60)
me = accounts.user_for_token(common.member_login(d, BASE, 'namu1', ['yeye', 'games']))['id']
js, cdp = d.execute_script, d.execute_cdp_cmd
started = time.time()
READY = 'window.blackbell && blackbell.ready'
SHOTS = common.shot_dir('blackbell')
shot = lambda name: d.save_screenshot(os.path.join(SHOTS, name + '.png'))
OK_NOISE = ('AudioContext', 'navigator.vibrate')


def wait(cond, sec=10):
    end = time.time() + sec
    while time.time() < end:
        if js('return ' + cond):
            return
        time.sleep(.03)
    raise AssertionError(f'기다려도 안 됨: {cond} · 지금 {js("return window.blackbell ? [blackbell.mode, blackbell.tab, blackbell.S && blackbell.S.depth] : location.href")} {[l["message"][:300] for l in d.get_log("browser")]}')


def touch(kind, *points):
    cdp('Input.dispatchTouchEvent', {'type': kind, 'touchPoints': [{'x': p[0], 'y': p[1], 'id': p[2] if len(p) > 2 else i} for i, p in enumerate(points)]})


def tap(sel):
    """그 단추를 화면에서 실제로 누름 (다른 것에 가려 있으면 눌리지 않음)"""
    p = js("const e = document.querySelector(arguments[0]); e.scrollIntoView({block: 'nearest'}); const r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]", sel)
    touch('touchStart', p); touch('touchEnd'); time.sleep(.08)


def load(path='/games/blackbell/', ready=READY):
    for _ in range(4):      # 크롬이 막 떴을 때 첫 연결이 끊겨 오류 화면이 뜨는 일이 가끔 있음
        d.get(BASE + path)
        if js('return location.protocol') == 'http:':
            break
        time.sleep(.5)
    wait(ready, 40)


def device(phone):
    cdp('Emulation.setTouchEmulationEnabled', {'enabled': phone, 'maxTouchPoints': 5})
    cdp('Emulation.setUserAgentOverride', {'userAgent': 'Mozilla/5.0 (%s) AppleWebKit/537.36 Chrome/159.0 Safari/537.36' % ('Linux; Android 15' if phone else 'Windows NT 10.0; Win64; x64')})


def calm():
    """화면의 오류. 소리와 떨림 경고는 스크립트가 시작해서 나는 것"""
    bad = [l['message'][:300] for l in d.get_log('browser') if l['level'] == 'SEVERE' and not any(n in l['message'] for n in OK_NOISE)]
    assert not bad, bad


text = lambda sel: js('const e = document.querySelector(arguments[0]); return e ? e.textContent : null', sel)
hero = lambda key: js(f'return blackbell.hero.{key}')
stored = lambda: blackbell.state(me)
FULL = """const R = await import('/blackbell-rules.js'), h = blackbell.hero, r = R.rng(5); Object.assign(h, { lv: 9, gold: 1850, far: 3, deep: 0, week: null, top: 0, tfar: 1, form: [0, 0, 0], codex: [], bell: 0 }); h.rank[0] = 3; h.rank[1] = 2; h.rank[5] = 2;
for (const k of Object.keys(R.SLOTS)) h.gear[k] = R.makeItem(r, 6, k === 'weapon' ? { slot: k, rar: 3 } : { slot: k, rar: 1 + (r() * 2 | 0) });
h.bag = []; h.stash = []; for (let i = 0; i < 11; i++) h.bag.push(R.makeItem(r, 7, {})); for (let i = 0; i < 7; i++) h.stash.push(R.makeItem(r, 5, {})); h.gear.weapon.up = 2; h.shop = R.makeShop(r, 6); blackbell.S.stat(); blackbell.V.dress();"""


def go_down(d_):
    """여정 창에서 층을 고르고 내려감"""
    tap(f'[data-d="{d_}"]'); assert js("return document.querySelector('[data-d][aria-pressed=true]').dataset.d") == str(d_); tap('#panel [data-go]')


def full():
    """레벨 9에 장비를 갖춘 기사로"""
    js('window.OK = 0; (async () => {' + FULL + '})().then(() => { window.OK = 1 }, e => { window.OK = String(e) })'); wait('window.OK'); assert js('return window.OK') == 1, js('return window.OK')


def walk(who):
    """마을 사람 곁까지 걸어감: 왼쪽을 끌어 그쪽으로"""
    touch('touchStart', (110, 560))
    for _ in range(160):
        x, y, dist = js("const p = blackbell.S.p, q = blackbell.S.F.people.find(q => q.k === arguments[0]), dx = q.at[0] - p.x, dz = q.at[1] - p.z, l = Math.hypot(dx, dz); return [(dx - dz) / l * Math.SQRT1_2, (dx + dz) / l * Math.SQRT1_2, l]", who)
        if dist < .5 or js('return blackbell.tab') or js("return !!blackbell.S.who && blackbell.S.who.k === arguments[0]", who):
            break
        r = js("const k = document.getElementById('stick').getBoundingClientRect(); return [k.x + k.width / 2, k.y + k.height / 2]")
        touch('touchMove', (r[0] + x * 44, r[1] + y * 44)); time.sleep(.03)
    touch('touchEnd')


def play():
    device(True)
    # ---- 게임 목록에서 열기
    load('/games/', "document.getElementById('blackbell-status').textContent.includes('종소리를 따라')")
    assert js("const i = document.querySelector('#game-blackbell img'); i.scrollIntoView(); return i.complete")
    tap('#game-blackbell'); wait(READY, 40)
    assert text('#go') == '시작하기' and js("return document.getElementById('fresh').hidden && document.querySelector('.stage').getBoundingClientRect().top === document.getElementById('site-top').offsetHeight")
    tap('#go'); wait("blackbell.mode === 'play' && blackbell.S.town")
    assert js("return document.getElementById('site-top').offsetHeight === 0")
    # ---- 마을: 상인 곁에 서면 창이 저절로 열리고, 닫으면 멀어졌다 올 때까지 다시 열리지 않음
    js('blackbell.hero.gold = 1500')
    walk('trader'); wait("blackbell.tab === 'trader'", 3); shot('1-trader')
    price = js("return +document.querySelector('.goods span').textContent.replace(',', '')")
    n = js("return blackbell.hero.shop.length"); tap('[data-b]')
    assert (hero('gold'), hero('bag.length'), hero('shop.length')) == (1500 - price, 1, n - 1)
    gold = hero('gold'); tap('[data-luck]'); assert hero('bag.length') == 2 and hero('gold') < gold and js('return document.querySelector(".info h3").textContent') == js('return blackbell.hero.bag[1].n')
    tap('[data-flask]'); assert hero('flask') == 1 and text('#b-pot b') == '4' or time.sleep(.2) or text('#b-pot b') == '4'
    tap('[data-t=sell]'); assert js("return document.querySelectorAll('.bag .slot:not([disabled])').length") == 2
    tap('[data-i="0"]'); worth = js("return +document.querySelector('[data-s]').textContent.replace(/[^0-9]/g, '')"); gold = hero('gold'); tap('[data-s]')
    if js("return !!document.querySelector('[data-s].hot')"): tap('[data-s]')      # 희귀한 것은 한 번 더 물어봄
    assert hero('gold') == gold + worth and hero('bag.length') == 1
    tap('.x'); assert not js('return blackbell.tab'); time.sleep(.5); assert not js('return blackbell.tab')
    # ---- 대장장이: 벼리기와 다시 새기기
    walk('smith'); wait("blackbell.tab === 'smith'", 3)
    js('blackbell.hero.gold = 3000; blackbell.smith()'); power = js('return blackbell.S.s.power'); tap('[data-f]')
    assert hero('gear.weapon.up') == 1 and js('return blackbell.S.s.power') > power and hero('gold') < 3000
    tap('[data-i="0"]')
    if js("return !!document.querySelector('[data-c]')"):
        aff, gold = js('return JSON.stringify(blackbell.hero.bag[0].aff)'), hero('gold'); tap('[data-c="0"]'); assert js('return JSON.stringify(blackbell.hero.bag[0].aff)') != aff and hero('gold') < gold
    shot('2-smith'); tap('.x')
    # ---- 창고: 누르면 고르고 한 번 더 누르면 옮김
    walk('trunk'); wait("blackbell.tab === 'trunk'", 3)
    tap('[data-i="0"]'); tap('[data-i="0"]'); assert (hero('stash.length'), hero('bag.length')) == (1, 0)
    tap('[data-o="0"]'); tap('[data-m]'); assert (hero('stash.length'), hero('bag.length')) == (0, 1); tap('.x')
    # ---- 가방에서 끼기, 기술 찍기
    tap('#b-bag'); slot_ = js('return blackbell.hero.bag[0].slot'); name = js('return blackbell.hero.bag[0].n'); tap('[data-i="0"]'); tap('[data-w]'); assert js('return blackbell.hero.gear[arguments[0]].n', slot_) == name; tap('.x')
    js('blackbell.hero.lv = 4'); tap('#b-skill'); tap('[data-k="5"]'); tap('[data-up]'); assert hero('rank[5]') == 2
    tap('[data-k="9"]'); assert js("return document.querySelector('[data-up]').disabled") and '점을 찍으면 열려요' in text('.about'); shot('3-skill')
    js('blackbell.hero.gold = 5000; blackbell.skills()'); tap('[data-reset]'); tap('[data-a="0"]'); assert hero('rank[5]') == 1; tap('.x')
    # ---- 여정: 1층만 열려 있음. 골라서 내려감
    walk('down'); wait("blackbell.tab === 'journey'", 3); shot('4-journey')
    assert js("return [...document.querySelectorAll('[data-d]')].map(b => b.disabled)") == [False, True, True] and js("return [...document.querySelectorAll('[data-r]')].map(b => b.disabled)") == [False, True, True, True] and not js("return document.querySelector('[data-p]') || document.querySelector('[data-t]')")      # 나락과 시련은 마지막 층을 지난 뒤에
    go_down(1); wait("!blackbell.S.town && blackbell.S.depth === 1"); time.sleep(.5)
    # ---- 던전: 왼쪽을 끌어 걷고, 단추를 누르고 있으면 벰
    x, z = js('return [blackbell.S.p.x, blackbell.S.p.z]')
    touch('touchStart', (100, 560)); touch('touchMove', (140, 560)); touch('touchMove', (146, 520)); time.sleep(.6)
    assert js("return !document.getElementById('stick').hidden")
    touch('touchEnd'); time.sleep(.1)
    assert js('return Math.hypot(blackbell.S.p.x - arguments[0], blackbell.S.p.z - arguments[1])', x, z) > .8 and js("return document.getElementById('stick').hidden")
    js("""const S = blackbell.S, f = S.foes.find(f => !f.elite && f.k === 'skel'); window.F0 = f; f.st = 'chase'; f.x = S.p.x + 1.2; f.z = S.p.z; f.hp = f.max = 40; S.p.safe = 5""")
    r = js("const r = document.getElementById('b-atk').getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]")
    touch('touchStart', r); wait('F0.hp <= 0', 6); touch('touchEnd'); assert js('return blackbell.S.kills') == 1; shot('5-fight')
    mp = js('blackbell.S.p.mp = 60; return blackbell.S.p.mp'); tap('#b-1'); time.sleep(.3); assert js('return blackbell.S.p.mp') < mp
    wait("blackbell.S.p.st === 'idle' || blackbell.S.p.st === 'run'"); tap('#b-roll'); assert js("return blackbell.S.p.st") == 'roll'
    js('blackbell.S.p.hp = 20; blackbell.S.p.potCd = 0'); time.sleep(.4); tap('#b-pot'); assert js('return blackbell.S.p.hp') > 40
    js("for (const f of blackbell.S.foes) if (f.st !== 'sleep') f.hp = 0"); tap('#mapb'); assert js('return blackbell.tab') == 'map' and '방 ' in text('#atlas .nm p'); shot('5-map'); tap('#atlas .x'); assert not js('return blackbell.tab') and js("return document.getElementById('atlas').hidden")
    # ---- 마을에 다녀와도 하던 층은 그대로. 괴물이 가까우면 문이 열리지 않음
    js("F0 = blackbell.S.foes.find(f => f.hp > 0 && !f.elite && f.k === 'skel'); F0.st = 'chase'; F0.x = blackbell.S.p.x + 3; F0.z = blackbell.S.p.z; blackbell.S.p.safe = 9; blackbell.S.p.hp = 100"); time.sleep(.1)
    tap('#home'); time.sleep(.2); assert not js('return blackbell.S.town') and '문을 열 수 없어요' in text('#toast')
    away = js('const S = blackbell.S, n = S.foes.filter(f => f.hp > 0).length; S.foes = S.foes.filter(f => f.hp <= 0 || f !== F0 && Math.hypot(f.x - S.p.x, f.z - S.p.z) > 14); return n - S.foes.filter(f => f.hp > 0).length'); time.sleep(.1)      # 시험에서 잠깐 치움 (F0의 소리에 깬 이웃까지)
    kills, seed, left = js('return [blackbell.S.kills, blackbell.S.seed, blackbell.S.foes.filter(f => f.hp > 0).length]')
    tap('#home'); wait('blackbell.S.town', 5); time.sleep(.4); shot('6-back')
    assert js("return document.getElementById('goal').textContent.includes('푸른 문') && blackbell.run.d") == 1
    js("const S = blackbell.S; S.p.x = S.door.x; S.p.z = S.door.z"); wait('!blackbell.S.town', 5)
    back = js('return [blackbell.S.kills, blackbell.S.seed, blackbell.S.foes.filter(f => f.hp > 0).length]'); assert back == [kills, seed, left + away], (back, kills, seed, left, away)      # 쓰러뜨리지 않은 것은 그대로 있음
    # ---- 쓰러지면 레벨과 장비는 그대로, 층만 새로
    time.sleep(.6); lv, gold = hero('lv'), hero('gold')
    js("const S = blackbell.S; S.p.safe = 0; S.p.hp = 0; S.over = 'lose'; S.p.st = 'dead'; S.p.t = 0"); wait("blackbell.tab === 'end'", 5)
    assert text('.end h2') == '쓰러졌어요' and (hero('lv'), hero('gold')) == (lv, gold) and js('return blackbell.run') is None; shot('7-dead')
    tap('[data-b]'); assert js('return blackbell.tab') == 'bag'; tap('.x'); assert js('return blackbell.tab') == 'end'      # 가방을 보고 닫으면 끝 창으로
    tap('[data-n]'); wait("!blackbell.tab && blackbell.S.depth === 1 && blackbell.S.p.hp > 0"); time.sleep(.5); assert js('return blackbell.S.seed') != seed
    # ---- 층을 끝내면 다음 층이 열림
    js("const S = blackbell.S, f = S.boss = S.foes.find(f => f.elite === 'stairs'); f.st = 'chase'; f.hp = 1; S.p.safe = 60; S.p.x = f.x + 1.6; S.p.z = f.z; S.p.a = -Math.PI / 2; S.in.atk = true")
    touch('touchStart', r); wait('blackbell.S.exitAt', 8); touch('touchEnd'); assert hero('far') == 2      # 계단지기를 쓰러뜨리면 다음 층이 열림
    js("const S = blackbell.S; S.p.st = 'idle'; S.p.x = S.exitAt.x; S.p.z = S.exitAt.z + 5"); time.sleep(.3); js("const S = blackbell.S; S.p.x = S.exitAt.x; S.p.z = S.exitAt.z + .5")
    wait("blackbell.tab === 'end'", 5); shot('8-win')
    assert '지나왔어요' in text('.end h2') and hero('far') == 2 and hero('wins') == 0
    tap('[data-n]'); wait("!blackbell.tab && blackbell.S.depth === 2")
    time.sleep(.3); calm()
    print(f'PLAY OK ({time.time() - started:.0f}초)')


def save():
    device(True); load(); tap('#go'); wait("blackbell.mode === 'play'"); time.sleep(.3)
    # ---- 하던 층에서 새로고침: 첫 화면에 하던 곳이 적히고, 그 자리에서 이어짐
    js("blackbell.hero.lv = 5; blackbell.hero.far = 2; blackbell.enter({ depth: 2, seed: 11 })"); time.sleep(.3)
    js("const S = blackbell.S; S.kills = 7; S.p.x += 1.5; blackbell.put(true)"); wait('blackbell.doc.sent === blackbell.doc.seq')
    a = js('return [blackbell.S.p.x, blackbell.S.seed, blackbell.S.kills]'); s = stored(); assert s['data']['at'] == 'floor' and s['data']['h']['lv'] == 5 and s['data']['run']['d'] == 2
    load(); assert '레벨 5, 납골당 2층 하던 중' in text('#go'); tap('#go'); wait("blackbell.mode === 'play' && blackbell.S.depth === 2")
    b = js('return [blackbell.S.p.x, blackbell.S.seed, blackbell.S.kills]'); assert abs(a[0] - b[0]) < .3 and a[1:] == b[1:], (a, b)
    # ---- 게임 목록에도
    load('/games/', "document.getElementById('blackbell-status').textContent.includes('레벨 5, 납골당 2층')")
    assert '하던 층' in text('#game-blackbell') or '이어' in text('#blackbell-play')
    # ---- 연결이 끊김: 이 기기에 두었다가 다음에 열 때 올림
    load(); tap('#go'); wait("blackbell.mode === 'play'"); time.sleep(.3)
    js("window.realFetch = fetch; window.fetch = (u, o) => String(u).includes('/api/') ? Promise.reject(new TypeError('x')) : realFetch(u, o); blackbell.hero.gold = 777; blackbell.put(true)"); time.sleep(.2)
    assert stored()['data']['h']['gold'] != 777 and js('return blackbell.doc.seq > blackbell.doc.sent && !blackbell.online')
    js('blackbell.pause()'); assert '이 기기에만 저장' in text('.card'); js('window.fetch = realFetch')
    load(); wait('blackbell.doc.sent === blackbell.doc.seq'); assert stored()['data']['h']['gold'] == 777
    # ---- 다른 기기에서 더 함: 이 기기에 못 보낸 것이 없으면 말없이 그것으로
    s = stored(); more = json.loads(json.dumps(s['data'])); more['h']['lv'] = 8
    assert blackbell.save(me, 'other-device', s['seq'] + 5, s['seq'], more)['stale'] is False
    load(); assert '레벨 8' in text('#go') and not js('return blackbell.tab')
    # ---- 양쪽에서 따로 더 함: 어느 것으로 할지 물음
    tap('#go'); wait("blackbell.mode === 'play'"); time.sleep(.3); wait('blackbell.doc.sent === blackbell.doc.seq'); s = stored(); more['h']['lv'] = 10      # 막 올리던 저장이 끝난 뒤에
    assert blackbell.save(me, 'other-device', s['seq'] + 5, s['seq'], more)['stale'] is False
    js('blackbell.hero.gold = 888; blackbell.put(true)'); wait("blackbell.tab === 'ask'"); shot('s1-choose')
    assert '레벨 10' in text('.card') and '레벨 8' in text('.card') and js("window.ledgerBack(); return blackbell.tab") == 'ask'      # 고를 때까지 닫히지 않음
    tap('[data-a="0"]'); wait("!blackbell.tab && blackbell.hero.lv === 10"); assert hero('gold') != 888
    wait('blackbell.doc.sent === blackbell.doc.seq'); s = stored(); more['h']['lv'] = 11; assert blackbell.save(me, 'other-device', s['seq'] + 5, s['seq'], more)['stale'] is False; js('blackbell.hero.gold = 999; blackbell.put(true)'); wait("blackbell.tab === 'ask'")
    tap('[data-a="1"]'); wait('blackbell.doc.sent === blackbell.doc.seq'); s = stored(); assert (s['data']['h']['lv'], s['data']['h']['gold']) == (10, 999)
    # ---- 같은 브라우저의 다른 창에서 하기 시작하면 여기는 멈춤
    first = d.current_window_handle; d.switch_to.new_window('tab'); load(); js("document.getElementById('go').click()"); wait("blackbell.mode === 'play'"); time.sleep(.3)
    second = d.current_window_handle; d.switch_to.window(first); time.sleep(.3); assert '다른 창에서' in text('.card'); seq = stored()['seq']; js('blackbell.put(true)'); time.sleep(.3); assert stored()['seq'] == seq
    d.switch_to.window(second); d.close(); d.switch_to.window(first)
    # ---- 처음부터 새로: 한 번 물어보고
    load(); tap('#fresh'); assert '되돌릴 수 없어요' in text('.card'); tap('[data-a="1"]'); assert not js('return blackbell.tab') and js('return blackbell.mode') == 'title'
    tap('#fresh'); tap('[data-a="0"]'); wait("blackbell.mode === 'play' && blackbell.S.town"); wait('blackbell.doc.sent === blackbell.doc.seq'); assert (stored()['data']['h']['lv'], stored()['data']['run']) == (1, None)
    calm(); print(f'SAVE OK ({time.time() - started:.0f}초)')

    # ---- 앱: 위쪽 바가 없고 '‹ 게임'이 보임. 뒤로가기는 한 겹씩, 다른 탭으로 옮기면 멈춤
    added = cdp('Page.addScriptToEvaluateOnNewDocument', {'source': "window.LedgerApp = {version: () => '1.74'}"})['identifier']
    load()
    assert js("return document.getElementById('site-top').offsetHeight === 0 && document.querySelector('.to-list').offsetHeight > 0 && window.appGesture() === ''") and js('return window.ledgerBack()') is False
    tap('#go'); wait("blackbell.mode === 'play'"); js('blackbell.enter({ depth: 1, seed: 3 })'); time.sleep(.2)
    assert js('return ledgerBack() && blackbell.tab') == 'pause' and js('return ledgerBack() && blackbell.tab') == ''
    js('appTabHidden()'); assert js('return blackbell.tab') == 'pause'; t = js('return blackbell.S.t'); time.sleep(.3); assert js('return blackbell.S.t') == t
    tap('[data-x]:not(.x)'); time.sleep(.3); assert js('return blackbell.S.t') > t
    tap('#hold'); tap('[data-q]'); assert js('return blackbell.mode') == 'title'
    tap('.to-list'); wait("location.pathname === '/games/'")
    cdp('Page.removeScriptToEvaluateOnNewDocument', {'identifier': added}); print('APP OK')

    # ---- PC: W A S D로 걷고 마우스로 베고 Esc로 멈춤
    device(False); d.set_window_size(1280, 800); load(); d.find_element('css selector', '#go').click(); wait("blackbell.mode === 'play'"); js('blackbell.enter({ depth: 1, seed: 7 })'); time.sleep(.5)
    x = js('return blackbell.S.p.x'); ActionChains(d).key_down('d').pause(.5).key_up('d').perform(); assert js('return blackbell.S.p.x') > x + .5
    js("const S = blackbell.S, f = S.foes.find(f => !f.elite && f.k === 'skel'); window.F0 = f; f.st = 'chase'; f.x = S.p.x + 1.2; f.z = S.p.z; f.hp = f.max = 30; S.p.safe = 9"); time.sleep(.1)
    x, y = js("const o = {}; blackbell.V.xy(F0.x, .6, F0.z, o); return [o.x, o.y]")
    ActionChains(d).move_by_offset(0, 0).perform(); a = ActionChains(d); a.w3c_actions.pointer_action.move_to_location(int(x), int(y)); a.click_and_hold().perform(); wait('F0.hp <= 0', 6); ActionChains(d).release().perform()
    ActionChains(d).send_keys(Keys.ESCAPE).perform(); assert js('return blackbell.tab') == 'pause'; ActionChains(d).send_keys(Keys.ESCAPE).perform(); assert not js('return blackbell.tab')
    ActionChains(d).send_keys('i').perform(); assert js('return blackbell.tab') == 'bag'; ActionChains(d).send_keys('i').perform(); ActionChains(d).send_keys('k').perform(); assert js('return blackbell.tab') == 'skill'
    d.set_window_size(390, 844); calm(); print(f'KEYS OK ({time.time() - started:.0f}초)')


def mouse(kind, x, y, button='none', buttons=0):
    cdp('Input.dispatchMouseEvent', {'type': kind, 'x': x, 'y': y, 'button': button, 'buttons': buttons, 'clickCount': 1 if button != 'none' else 0, 'pointerType': 'mouse'})


def click(x, y, button='left', hold=.05):
    n = 1 if button == 'left' else 2
    mouse('mouseMoved', x, y); mouse('mousePressed', x, y, button, n); time.sleep(hold); mouse('mouseReleased', x, y, button, 0)


key = lambda kind, code, k: cdp('Input.dispatchKeyEvent', {'type': kind, 'code': code, 'key': k, 'windowsVirtualKeyCode': {'Space': 32, 'Tab': 9, 'ShiftLeft': 16}.get(code, ord(code[-1]))})
center = lambda sel: js('const r = document.querySelector(arguments[0]).getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]', sel)


def desk():
    """컴퓨터 조작. 마우스는 진짜 입력으로 넣음 (buttons: 1 왼쪽, 2 오른쪽)"""
    device(False); d.set_window_size(1280, 800); load(); d.find_element('css selector', '#go').click(); wait("blackbell.mode === 'play'"); full()
    at = lambda x, z, y=0: js('const o = blackbell.V.xy(arguments[0], arguments[1], arguments[2]); return [o.x, o.y]', x, y, z)
    pos = lambda: js('return [blackbell.S.p.x, blackbell.S.p.z]')
    far = lambda x, z: js('return Math.hypot(blackbell.S.p.x - arguments[0], blackbell.S.p.z - arguments[1])', x, z)

    # ---- 마을: 사람을 한 번 누르면 모닥불을 돌아 다가가 창이 열림. 닫고 곁에서 다시 누르면 또 열림
    for who, tab in (('smith', 'smith'), ('trader', 'trader')):
        x, z = js('const q = blackbell.S.F.people.find(q => q.k === arguments[0]); return [q.x, q.z]', who); click(*at(x, z, 1)); wait(f"blackbell.tab === '{tab}'", 8)
        ActionChains(d).send_keys(Keys.ESCAPE).perform(); assert not js('return blackbell.tab'); time.sleep(.3); click(*at(x, z, 1)); wait(f"blackbell.tab === '{tab}'", 2); ActionChains(d).send_keys(Keys.ESCAPE).perform()

    # ---- 바닥을 한 번 누르면 손을 떼도 그곳까지. 벽 너머는 돌아서, 누르고 있다가 떼면 멈춤
    js("blackbell.enter({ depth: 1, seed: 7 }); const S = blackbell.S; S.foes = S.foes.filter(f => f.elite === 'stairs'); S.seen.fill(1)"); time.sleep(.6)
    away = """const S = blackbell.S, p = S.p, [lo, hi, straight] = arguments; for (let i = 0; i < 4000; i++) { const a = Math.random() * 7, r = lo + Math.random() * (hi - lo), x = p.x + Math.sin(a) * r, z = p.z + Math.cos(a) * r, o = blackbell.V.xy(x, 0, z);
      if (!S.pass(x, z) || !S.F.on(x, z) || S.straight(p.x, p.z, x, z) !== straight || o.x < 300 || o.x > innerWidth - 330 || o.y < 90 || o.y > innerHeight - 130 || S.F.props.some(q => q.hp && Math.hypot(q.x - x, q.z - z) < 1.6)) continue; const w = S.trail(x, z); if (!straight && (w.length < 2 || w.at(-1)[0] !== x)) continue; return [x, z]; } return null"""
    x, z = js(away, 4, 6, True); click(*at(x, z)); wait(f'Math.hypot(blackbell.S.p.x - {x}, blackbell.S.p.z - {z}) < .4', 5); time.sleep(.3); assert far(x, z) < .5
    spot = None
    for depth, seed in ((1, 7), (1, 8), (2, 3), (2, 5), (3, 4)):      # 가까운데 벽이나 관을 돌아가야 하는 자리
        js('blackbell.enter({ depth: arguments[0], seed: arguments[1] }); const S = blackbell.S; S.foes = S.foes.filter(f => f.elite === "stairs"); S.seen.fill(1)', depth, seed); time.sleep(.5); spot = js(away, 3, 8, False)
        if spot:
            break
    assert spot; x, z = spot; click(*at(x, z)); wait(f'Math.hypot(blackbell.S.p.x - {x}, blackbell.S.p.z - {z}) < .4', 14)
    x, z = js(away, 5, 7, True); mouse('mouseMoved', *at(x, z)); mouse('mousePressed', *at(x, z), 'left', 1); time.sleep(.5); mouse('mouseReleased', *at(x, z), 'left', 0); time.sleep(.15); a = pos(); time.sleep(.3); assert far(*a) < .1      # 누르고 있다가 떼면 멈춤

    # ---- 괴물을 한 번 누르면 다가가 쓰러질 때까지 벰. 머리를 눌러도 됨
    fresh = """blackbell.enter({ depth: 1, seed: 7 }); const S = blackbell.S; window.POOL = S.foes.filter(f => !f.elite && f.k === 'skel'); S.foes = S.foes.filter(f => f.elite === 'stairs'); S.p.safe = 1e9;
      window.put = (dx, dz, hp) => { const f = POOL.pop(), S = blackbell.S; Object.assign(f, { st: 'chase', x: S.p.x + dx, z: S.p.z + dz, hp, max: hp, stun: 1e9, sp: 0 }); S.foes.push(f); return f; }"""
    js(fresh); time.sleep(.6)
    way = js("const S = blackbell.S, p = S.p; for (let i = 0; i < 64; i++) { const a = i / 64 * 6.283, x = p.x + Math.sin(a) * 5, z = p.z + Math.cos(a) * 5; if (S.straight(p.x, p.z, x, z) && S.straight(p.x, p.z, p.x - Math.sin(a) * 2.5, p.z - Math.cos(a) * 2.5)) return [Math.sin(a), Math.cos(a)]; } return null"); assert way; sx, sz = way
    js('window.F1 = put(arguments[0] * 4.5, arguments[1] * 4.5, 400)', sx, sz); time.sleep(.1); click(*at(*js('return [F1.x, F1.z]'), 1.6)); wait('F1.hp <= 0', 12); time.sleep(.5); assert js("return blackbell.S.in.atk") is False

    # ---- W A S D로 걸으면서 왼쪽 단추: 누른 쪽으로 가지 않고 커서 쪽을 벰. Shift는 제자리에서 벰
    js(fresh); time.sleep(.6); js('window.F2 = put(arguments[0] * 1.6, arguments[1] * 1.6, 9999); window.F3 = put(-arguments[0] * 1.6, -arguments[1] * 1.6, 9999)', sx, sz); time.sleep(.1)
    x, y = at(*js('return [F2.x + arguments[0], F2.z + arguments[1]]', sx, sz), .6); key('keyDown', 'ShiftLeft', 'Shift'); a = pos(); mouse('mouseMoved', x, y); mouse('mousePressed', x, y, 'left', 1); time.sleep(1.2); assert far(*a) < .3; mouse('mouseReleased', x, y, 'left', 0); key('keyUp', 'ShiftLeft', 'Shift')
    assert js('return [F2.hp < F2.max, F3.hp === F3.max]') == [True, True]
    js('F2.hp = F2.max; F3.hp = F3.max'); time.sleep(.5); x, y = at(*js('return [F3.x - arguments[0], F3.z - arguments[1]]', sx, sz), .6)      # 이제 반대쪽
    code = js("const [x, z] = arguments, dx = (x - z), dy = (x + z); return Math.abs(dx) > Math.abs(dy) ? dx > 0 ? 'KeyD' : 'KeyA' : dy > 0 ? 'KeyS' : 'KeyW'", sx, sz); a = pos(); key('keyDown', code, code[-1].lower()); mouse('mouseMoved', x, y); mouse('mousePressed', x, y, 'left', 1); time.sleep(.45); b = pos(); time.sleep(.2); mouse('mouseReleased', x, y, 'left', 0); key('keyUp', code, code[-1].lower())
    assert js('return F3.hp < F3.max') and (b[0] - a[0]) * sx + (b[1] - a[1]) * sz > 0, (a, b, code)      # 뒤쪽을 베면서 앞으로 걸었음

    # ---- 기술과 구르기는 커서 쪽으로. 왼쪽 단추를 누른 채 오른쪽 단추도 됨. 칼을 휘두르는 중에 눌러도 이어서 나감
    js(fresh); time.sleep(.6); toward = lambda: js('const p = blackbell.S.p; return Math.sin(p.a) * arguments[0] + Math.cos(p.a) * arguments[1]', sx, sz)
    front, back = [at(*js('const p = blackbell.S.p; return [p.x + arguments[0], p.z + arguments[1]]', sx * n, sz * n)) for n in (4, -2.2)]
    for (px, py), sign in ((front, 1), (back, -1)):
        js("Object.assign(blackbell.S.p, { mp: 60, cd: [0, 0, 0], st: 'idle' })"); click(px, py, 'right'); wait("blackbell.S.p.st === 'wave'", 1); assert toward() * sign > .9; time.sleep(.7)
    js("Object.assign(blackbell.S.p, { mp: 60, cd: [0, 0, 0], rolls: 1 })"); a = pos(); mouse('mouseMoved', *front); key('keyDown', 'Space', ' '); wait("blackbell.S.p.st === 'roll'", 1); key('keyUp', 'Space', ' '); assert toward() > .9; time.sleep(.6); assert far(*a) > 1.5
    js(fresh); time.sleep(.6); js("Object.assign(blackbell.S.p, { mp: 60, cd: [0, 0, 0] })"); goal = js('const p = blackbell.S.p; return [p.x + arguments[0] * 3.5, p.z + arguments[1] * 3.5]', sx, sz); mouse('mouseMoved', *at(*goal)); key('keyDown', 'Digit3', '3'); key('keyUp', 'Digit3', '3'); wait("blackbell.S.p.st === 'land'", 2); assert far(*goal) < .6      # 도약은 커서가 가리킨 자리로
    js(fresh); time.sleep(.6); js('window.F4 = put(arguments[0] * 1.6, arguments[1] * 1.6, 99999); Object.assign(blackbell.S.p, { mp: 60, cd: [0, 0, 0] })', sx, sz); time.sleep(.1); x, y = at(*js('return [F4.x, F4.z]'), .8)
    mouse('mouseMoved', x, y); mouse('mousePressed', x, y, 'left', 1); wait("blackbell.S.p.st === 'cut'", 2); mouse('mousePressed', x, y, 'right', 3); wait("blackbell.S.p.st === 'wave'", 1); mouse('mouseReleased', x, y, 'right', 1); wait("blackbell.S.p.st === 'cut'", 2); time.sleep(.4); mouse('mouseReleased', x, y, 'left', 0); time.sleep(.7); assert js("return blackbell.S.p.st !== 'cut' && blackbell.S.in.atk === false")
    js("Object.assign(blackbell.S.p, { mp: 60, cd: [0, 0, 0], rolls: 1 })"); key('keyDown', 'Space', ' '); key('keyUp', 'Space', ' '); wait("blackbell.S.p.st === 'roll'", 1); key('keyDown', 'Digit1', '1'); key('keyUp', 'Digit1', '1'); time.sleep(.05); assert js('return blackbell.S.p.st') == 'roll'
    js("blackbell.S.p.st = 'roll'; blackbell.S.p.t = blackbell.S.p.dur - .15"); key('keyDown', 'Digit1', '1'); key('keyUp', 'Digit1', '1'); wait("blackbell.S.p.st === 'spin'", 1)      # 구르는 끝에 눌러 둔 기술

    calm(); print(f'DESK OK ({time.time() - started:.0f}초)')


def equip():
    """자판으로 창 열기와, 가방에서 두 번 눌러 끼기"""
    device(False); d.set_window_size(1280, 800); load(); d.find_element('css selector', '#go').click(); wait("blackbell.mode === 'play'"); full(); js('blackbell.enter({ depth: 1, seed: 7 })'); time.sleep(.5)
    # ---- 자판: Tab은 지도, 가방과 기술은 바로 바꿔 엶
    key('keyDown', 'Tab', 'Tab'); key('keyUp', 'Tab', 'Tab'); assert js('return blackbell.tab') == 'map'; key('keyDown', 'Tab', 'Tab'); key('keyUp', 'Tab', 'Tab'); assert not js('return blackbell.tab')
    for k, tab in (('i', 'bag'), ('k', 'skill'), ('i', 'bag')): ActionChains(d).send_keys(k).perform(); assert js('return blackbell.tab') == tab

    # ---- 가방: 두 번 누르면 끼고, 끼던 것은 그 칸으로. 한 번씩 천천히 누르거나 서로 다른 것을 누르면 끼지 않음
    pick = "const h = blackbell.hero; return h.bag.findIndex((q, i) => i >= arguments[0] && h.gear[q.slot] !== q && h.bag.filter(o => o.n.startsWith(q.n)).length === 1)"; i = js(pick, 3); name, slot_, old = js('const h = blackbell.hero, q = h.bag[arguments[0]]; return [q.n, q.slot, h.gear[q.slot].n]', i); n = hero('bag.length')
    cell = lambda: f'''.bag [data-i="{js("return [...document.querySelectorAll('.bag [data-i]')].findIndex(b => b.getAttribute('aria-label').startsWith(arguments[0]))", name)}"]'''      # 가방은 좋은 것부터 늘어놓음
    x, y = center(cell()); click(x, y); time.sleep(.8); click(*center(cell())); assert js('return blackbell.hero.gear[arguments[0]].n', slot_) == old and text('.weigh h3').startswith(name) and js("return document.querySelectorAll('.weigh .rows > div').length") > 1
    time.sleep(.6); x, y = center(cell()); click(x, y, hold=.03); time.sleep(.06); click(x, y, hold=.03); time.sleep(.1); shot('9-equip');
    got = js('const h = blackbell.hero; return [h.gear[arguments[0]].n, h.bag[arguments[1]].n, h.bag.length]', slot_, i); assert got == [name, old, n], (got, name, old, n, i)
    assert '끼고 있어요' in text('.weigh .who p')
    # 어느 장비를 골라도 창이 밀리지 않아 두 번째 누름이 빗나가지 않음 (화면 크기마다)
    for size in ((1280, 800), (1920, 1080), (844, 390), (390, 844)):
        d.set_window_size(*size); time.sleep(.3); moved = js("const at = () => document.querySelector('[data-i=\"0\"]').getBoundingClientRect(), n = blackbell.hero.bag.length, y = []; for (let i = 0; i < n; i++) { const b = document.querySelector(`[data-i=\"${i}\"]`); b.dispatchEvent(new MouseEvent('click', { bubbles: true, clientX: 20 + i * 40, clientY: 5 })); y.push(at().y); } return [Math.max(...y) - Math.min(...y), at().height, y.map(Math.round)]"); assert moved[0] < moved[1] * .3, (size, moved)
    d.set_window_size(1280, 800); time.sleep(.6); gear = js('return JSON.stringify(blackbell.hero.gear)'); click(*center('[data-i="0"]'), hold=.02); click(*center('[data-i="5"]'), hold=.02); time.sleep(.1); assert js('return JSON.stringify(blackbell.hero.gear)') == gear
    assert '두 번 누르면' in text('.pack .note'); ActionChains(d).send_keys(Keys.ESCAPE).perform(); ActionChains(d).send_keys(Keys.ESCAPE).perform(); assert '바로 끼기' in text('.keys'); shot('9-keys')
    d.set_window_size(390, 844); calm(); print(f'EQUIP OK ({time.time() - started:.0f}초)')


# 보이는 글자와 단추가 화면 밖으로 나가거나 서로 겹치는지. 창 안은 위아래로 넘기는 곳이라 옆으로만 봄
CHECK = """const card = document.querySelector('.card'), inside = !document.getElementById('panel').hidden, box = (inside ? card : document.getElementById('stage')).getBoundingClientRect(), out = [], see = [];
for (const e of document.querySelectorAll(arguments[0])) { const r = e.getBoundingClientRect(); if (!r.width || getComputedStyle(e).visibility === 'hidden') continue; const id = e.id || e.className + ' ' + e.textContent.slice(0, 20);
  if (r.left < box.left - 1 || r.right > box.right + 1 || !inside && (r.top < box.top - 1 || r.bottom > box.bottom + 1)) out.push('밖 ' + id);
  if (e.scrollWidth > e.clientWidth + 2 && getComputedStyle(e).display !== 'inline' && !e.matches('#tools button, #b-pot')) out.push('잘림 ' + id); see.push([e, r, id]); }
if (inside && (box.left < 0 || box.right > innerWidth || box.top < 0 || box.bottom > innerHeight + 1 || card.scrollWidth > card.clientWidth + 1)) out.push('창이 화면보다 큼');
for (const [a, p, n] of see) for (const [b, q, m] of see) if (a !== b && !a.contains(b) && !b.contains(a) && !a.closest('.about, .weigh') && !b.closest('.about, .weigh') && a.compareDocumentPosition(b) & 4) { const w = Math.min(p.right, q.right) - Math.max(p.left, q.left), h = Math.min(p.bottom, q.bottom) - Math.max(p.top, q.top); const c = Math.hypot(p.x + p.width / 2 - q.x - q.width / 2, p.y + p.height / 2 - q.y - q.height / 2); if (w > 2 && h > 2 && !(a.matches('.act') && b.matches('.act') && c > (p.width + q.width) / 2)) out.push('겹침 ' + n + ' / ' + m); }
return [see.length, out]"""
INSIDE = '.card h2, .card .x, .binds button, .binds span, .picks button, .bind button, .gold, .card .btn, .card .slot, .info h3, .info li, .info .sub, .node, .limb h3, .about h3, .about p, .land h3, .land p, .land img, .tally div, .tabs button, .extra p, .extra img, .carve button, .cap span, .opts label, .hole span, .rk div, .rk em, .pick b, .pick img, .note, .steps button, .odds p, .odds b, .lands button, .floors button, .leaf h3, .leaf p, .book .slot, .jobs .job p, .jobs .job em, .jobs .job .btn, .forms button, .rise p, .nums div, .weigh h3, .weigh .rows span, .weigh .rows b, .weigh .who p, .might, .opt button'


def bind():
    """단축키와 오른쪽 단추 고르기: 바꾸기, 겹치면 맞바꾸기, 쓸 수 없는 단추, 싸움에서 그대로 나가기, 새로고침해도 남기, 휴대폰에는 없음"""
    device(False); d.set_window_size(1280, 800); load(); js("localStorage.removeItem('blackbell-opt')"); load(); d.find_element('css selector', '#go').click(); wait("blackbell.mode === 'play'"); full()
    BASIC = ['Digit1', 'Digit2', 'Digit3', 'Space', 'KeyQ', 'KeyR', 'KeyG']
    opt = lambda: js('return [[...blackbell.opt.keys], blackbell.opt.right]')
    tags = lambda: js("return ['b-0', 'b-1', 'b-2', 'b-roll'].map(i => { const e = document.querySelector(`#${i} em`); return e.textContent + (e.querySelector('svg') ? '*' : ''); })")
    esc = lambda: ActionChains(d).send_keys(Keys.ESCAPE).perform()
    at = lambda i: click(*center(f'[data-b="{i}"]'))
    waits = lambda i: js('return document.querySelector(`[data-b="${arguments[0]}"]`).classList.contains("on")', i)
    def press(code, more=0):
        for _ in range(1 + more): cdp('Input.dispatchKeyEvent', {'type': 'keyDown', 'code': code, 'key': ' ' if code == 'Space' else code[-1].lower(), 'windowsVirtualKeyCode': {'Space': 32, 'Enter': 13, 'Tab': 9, 'F6': 117}.get(code, ord(code[-1])), 'autoRepeat': _ > 0})
        key('keyUp', code, ' ' if code == 'Space' else code[-1].lower())
    assert opt() == [BASIC, 1] and tags() == ['1', '2*', '3', '띄어쓰기'], (opt(), tags())

    # ---- 멈춤 창에서 열기. 새 단추, 겹치면 맞바꿈, 다른 데 쓰는 단추와 브라우저 단추는 안 됨
    esc(); click(*center('[data-bind]')); assert js('return blackbell.tab') == 'keys'; shot('9-binds')
    at(0); assert waits(0); press('KeyV'); assert opt() == [['KeyV', *BASIC[1:]], 1] and not waits(0) and tags()[0] == 'V'
    at(1); press('KeyV'); assert opt()[0][:2] == ['Digit2', 'KeyV'] and '서로 바꿨어요' in text('.tell')
    was = opt(); at(2)
    for code, said in (('KeyW', '걷기'), ('KeyI', '가방'), ('Tab', '지도'), ('Enter', '말하기'), ('F6', '쓸 수 없어요')):
        press(code); assert waits(2) and opt() == was and said in text('.tell'), (code, text('.tell'))
    esc(); assert js('return blackbell.tab') == 'keys' and not waits(2) and opt() == was      # Esc는 고르기만 그만둠
    at(2); press('Space', 5); assert opt()[0] == ['Digit2', 'KeyV', 'Space', 'Digit3', 'KeyQ', 'KeyR', 'KeyG'] and not any(waits(i) for i in range(7)), opt()      # 꾹 눌러도 다시 고르기로 들어가지 않음
    # ---- 오른쪽 단추: 고르는 중에 우클릭해도(창 밖이어도) 정해짐. 창은 닫히지 않음
    at(0); click(*center('[data-b="0"]'), 'right'); assert opt()[1] == 0 and tags() == ['2*', 'V', '띄어쓰기', '3'], tags()
    at(3); click(30, 400, 'right'); assert opt()[1] == 3 and js('return blackbell.tab') == 'keys'
    click(*center('[data-r="0"]')); assert opt()[1] == 0 and js("return document.querySelectorAll('.picks [aria-pressed=true]').length") == 1; shot('9-binds2')
    esc(); assert js('return blackbell.tab') == 'pause' and '회오리 베기' in text('.keys') and '2 V 띄어쓰기' in text('.keys'); esc(); assert not js('return blackbell.tab')

    # ---- 싸움: 정한 대로 나가고 예전 단추는 아무 일도 하지 않음
    js("blackbell.enter({ depth: 1, seed: 7 }); blackbell.S.foes = blackbell.S.foes.filter(f => f.elite === 'stairs'); blackbell.S.p.safe = 1e9"); time.sleep(.6)
    ready_ = "Object.assign(blackbell.S.p, { mp: 60, cd: [0, 0, 0], rolls: 1, roll: 0 })"; still = "['idle', 'run'].includes(blackbell.S.p.st)"; x, y = 640, 330
    for go, st in ((lambda: click(x, y, 'right'), 'spin'), (lambda: press('Digit2'), 'spin'), (lambda: press('KeyV'), 'wave'), (lambda: press('Digit3'), 'roll'), (lambda: press('Space'), 'leap')):
        wait(still, 4); js(ready_); mouse('mouseMoved', x, y); go(); wait(f"blackbell.S.p.st === '{st}'", 1)
    wait(still, 4); js(ready_); press('Digit1'); time.sleep(.3); assert js('return ' + still)
    # ---- 오른쪽 단추로 물약, 쓰지 않음
    js("blackbell.binds(); document.querySelector('[data-r=\"4\"]').click()"); assert text('.tell') == '우클릭하면 물약을 마셔요'; esc(); esc()
    js("Object.assign(blackbell.S.p, { hp: 20, pot: 3, potCd: 0 })"); click(x, y, 'right'); time.sleep(.1); assert js('return blackbell.S.p.pot') == 2
    js("blackbell.binds(); document.querySelector('[data-r=\"-1\"]').click()"); esc(); assert '오른쪽 단추' not in text('.keys'); esc(); assert not any('*' in t for t in tags())
    js(ready_); click(x, y, 'right'); time.sleep(.3); assert js('return ' + still) and js('return blackbell.S.p.pot') == 2

    # ---- 기술 나무에서: 고른 기술의 단추를 바로 기다리고, 닫으면 기술 나무로. 늘 켜진 기술에는 없음
    press('KeyK'); js("document.querySelector('[data-k=\"5\"]').click()"); assert 'V' in text('.bind b'); shot('9-tree'); click(*center('[data-bind]')); assert js('return blackbell.tab') == 'keys' and waits(1); press('KeyH'); esc()
    assert js('return blackbell.tab') == 'skill' and text('.bind b') == 'H'; js("document.querySelector('[data-k=\"2\"]').click()"); assert text('.bind') is None; esc(); assert not js('return blackbell.tab')

    # ---- 화면 크기마다 창이 넘치지 않음. 새로고침해도 남고, 처음대로 되돌리기, 망가진 저장은 처음 것으로
    for size in ((1280, 800), (1920, 1080), (1366, 600), (1100, 480), (820, 760)):
        d.set_window_size(*size); time.sleep(.2); js('blackbell.binds()'); count, out = js(CHECK, INSIDE); shot(f'9-binds-{size[0]}'); assert count and not out, (size, out); assert js("const c = document.querySelector('.card'); return c.scrollHeight <= c.clientHeight + 1"), size; js("document.querySelector('.x').click(); document.querySelector('.x').click()")
    d.set_window_size(1280, 800); was = opt(); load(); assert opt() == was and tags()[1] == 'H' and was[0][1] == 'KeyH'
    d.find_element('css selector', '#go').click(); wait("blackbell.mode === 'play'"); js("blackbell.binds(); document.querySelector('[data-w]').click()"); assert opt() == [BASIC, 1]
    for bad in ({'keys': ['KeyW', 'Digit2', 'Digit3', 'Space', 'KeyQ'], 'right': 9}, {'keys': ['KeyV', 'KeyV', 'Digit3', 'Space', 'KeyQ'], 'right': 'x'}, {'keys': 'KeyV'}):
        js("localStorage.setItem('blackbell-opt', JSON.stringify(arguments[0]))", bad); load(); assert opt() == [BASIC, 1], (bad, opt())
    # ---- 종 울리기와 새 장비 끼기가 없던 때에 고른 단추는 그대로 두고, 둘만 비어 있는 단추로
    js("localStorage.setItem('blackbell-opt', JSON.stringify({ keys: ['KeyR', 'Digit2', 'Digit3', 'Space', 'KeyQ'], right: 0 }))"); load(); assert opt() == [['KeyR', 'Digit2', 'Digit3', 'Space', 'KeyQ', 'KeyG', 'KeyV'], 0], opt()
    js("localStorage.removeItem('blackbell-opt')")
    # ---- 휴대폰에는 단축키가 보이지 않음
    d.set_window_size(390, 844); device(True); load(); tap('#go'); wait("blackbell.mode === 'play'"); js('blackbell.pause()'); assert not js("return document.querySelector('[data-bind]')"); js("document.querySelector('.x').click(); blackbell.skills()"); assert not js("return document.querySelector('[data-bind]')") and js("return getComputedStyle(document.querySelector('#b-roll em')).display") == 'none'
    calm(); print(f'BIND OK ({time.time() - started:.0f}초)')


DROP = """window.R = await import('/blackbell-rules.js'); window.lay = (dx, dz, o) => { const S = blackbell.S, x = S.p.x + dx, z = S.p.z + dz; S.loot.push({ x, z, tx: x, tz: z, fx: x, fz: z, r: .3, t: 1, id: Math.random(), ...o }); }; window.thing = (rar, slot) => R.makeItem(R.rng(rar * 7 + 3), 6, { rar, slot });
blackbell.enter({ depth: 1, seed: 7 }); blackbell.S.foes = blackbell.S.foes.filter(f => f.elite === 'stairs'); blackbell.hero.bag = [];"""


def drop():
    js('window.OK = 0; (async () => {' + DROP + '})().then(() => { window.OK = 1 }, e => { window.OK = String(e) })'); wait('window.OK'); assert js('return window.OK') == 1, js('return window.OK'); time.sleep(.6)


def pick_up():
    """떨어진 것 줍기"""
    shown = "document.getElementById('grab').offsetHeight > 0"
    # ---- 휴대폰: 밟고 서 있어도 금화만 저절로. 둘레가 조용하면 공격 단추가 줍기로 바뀌고, 누를 때마다 가까운 것부터 하나씩
    take = "document.getElementById('b-atk').classList.contains('take')"
    device(True); d.set_window_size(390, 844); load(); tap('#go'); wait("blackbell.mode === 'play'"); full(); drop(); assert not js('return ' + shown) and not js('return ' + take)
    gold = hero('gold'); js("blackbell.S.p.pot = 1; lay(.1, 0, { it: thing(3, 'weapon') }); lay(.9, .3, { it: thing(1, 'shield') }); lay(-.6, .9, { pot: 1 }); lay(.4, .4, { gold: 30 })"); wait(f'blackbell.hero.gold === {gold} + 30', 3); time.sleep(.5)
    names = js('return blackbell.S.spoils().map(l => l.it ? l.it.n : "물약")'); assert hero('bag.length') == 0 and js('return blackbell.S.p.pot') == 1 and len(names) == 3 and js('return ' + take) and not js('return ' + shown) and text('#b-atk .take b') == '줍기' and text('#b-atk small') == '모두 3개', (names, text('#b-atk small'))
    shot('10-pick-phone')
    left = 3
    while left:      # 하나씩
        tap('#b-atk'); left -= 1; time.sleep(.1); assert js('return blackbell.S.loot.length') == left, left
    time.sleep(.1); assert not js('return ' + take) and hero('bag').__len__() == 2 and js('return blackbell.S.p.pot') == 2 and names[0] in text('#toast') + text('#find')
    # ---- 길게 누르면 모두
    lay3 = "lay(.1, 0, { it: thing(2, 'ring') }); lay(.9, .3, { it: thing(1, 'shield') }); lay(-.6, .9, { it: thing(1, 'boots') })"
    js(lay3); time.sleep(.3); n = hero('bag.length'); r = center('#b-atk'); touch('touchStart', r); time.sleep(.25); assert hero('bag.length') == n + 1; time.sleep(.45); touch('touchEnd'); assert hero('bag.length') == n + 3 and js('return blackbell.S.loot.length') == 0; shot('10-pick-all')
    # ---- 싸우는 동안에는 공격 단추 그대로, 줍기는 따로 작게
    js("window.F9 = Object.assign({ ...blackbell.S.foes[0] }, { id: 9999, big: false, elite: '', st: 'chase', hp: 999, max: 999, dmg: 0, sp: 0, stun: 1e9, x: blackbell.S.p.x + 3, z: blackbell.S.p.z }); blackbell.S.foes.push(F9); lay(.2, 0, { pot: 1 }); blackbell.S.p.pot = 1"); time.sleep(.3); assert not js('return ' + take) and js('return ' + shown); tap('#grab'); time.sleep(.1); assert js('return blackbell.S.p.pot') == 2 and not js('return ' + shown); js('blackbell.S.foes = blackbell.S.foes.filter(f => f !== F9)')
    # ---- 멀거나 벽 너머면 나오지 않음
    js('lay(3, 0, { pot: 1 })'); time.sleep(.2); assert not js(f'return {shown} || {take}'); js('blackbell.S.loot = []')
    # ---- 가방이나 물약이 꽉 찼으면 알려 주고 그대로 둠. 주울 수 있는 것이 먼저
    js("const h = blackbell.hero; while (h.bag.length < R.BAG) h.bag.push(thing(0, 'boots')); lay(.2, 0, { it: thing(2, 'ring') }); lay(1.2, 0, { pot: 1 })"); time.sleep(.2); assert text('#b-atk small') == '물약'; tap('#b-atk'); time.sleep(.2); assert not js('return ' + take) and js('return ' + shown); tap('#grab'); assert '가방이 꽉 찼어요' in text('#toast') and js('return blackbell.S.loot.length') == 1
    js("blackbell.S.p.pot = blackbell.S.most + 1; blackbell.S.loot = []; lay(.2, 0, { pot: 1 })"); time.sleep(.2); tap('#grab'); assert '물약을 더 들 수 없어요' in text('#toast') and js('return blackbell.S.loot.length') == 1
    # ---- 열쇠: 줍기 전에는 문이 열리지 않고, 어디 있는지 알려 줌. 물건이 많이 쌓여도 하던 층을 두었다가 이으면 열쇠와 좋은 것이 남음
    js("const S = blackbell.S; S.loot = []; for (let i = 0; i < 60; i++) lay(8, 0, { it: thing(0, 'boots') }); lay(8, 0, { it: thing(3, 'weapon') }); lay(.5, 0, { key: 1 })"); time.sleep(.3); assert '바닥에 떨어진 열쇠' in text('#goal') and text('#b-atk small') == '열쇠' and js('return blackbell.S.key') is False
    kept = js("const L = blackbell.S.data().loot; return [L.length, L.filter(l => l[2] === 'key').length, L.filter(l => Array.isArray(l[2]) && l[2][2] === 3).length]"); assert kept == [40, 1, 1], kept
    tap('#b-atk'); time.sleep(.2); assert js('return blackbell.S.key') is True and '열쇠로 잠긴 문' in text('#goal'); calm()

    # ---- PC: 아래 가운데에 E와 함께. 단추를 눌러도, E를 눌러도 줍고, 멀리 있는 물건을 누르면 그리로 걸어감
    device(False); d.set_window_size(1280, 800); load(); d.find_element('css selector', '#go').click(); wait("blackbell.mode === 'play'"); drop()
    js("lay(.3, 0, { it: thing(3, 'weapon') }); lay(.9, .3, { it: thing(2, 'ring') }); lay(-.6, .9, { pot: 1 })"); time.sleep(.3); r = js("const r = document.getElementById('grab').getBoundingClientRect(); return [r.x + r.width / 2, r.bottom, document.getElementById('pad').getBoundingClientRect().top]"); assert abs(r[0] - 640) < 2 and r[1] < r[2] and js("return document.querySelector('#grab kbd').offsetHeight > 0"), r; shot('10-pick-pc')
    a = js('return [blackbell.S.p.x, blackbell.S.p.z]'); click(*center('#grab')); time.sleep(.3); assert js('return blackbell.S.loot.length') == 2 and js('return Math.hypot(blackbell.S.p.x - arguments[0], blackbell.S.p.z - arguments[1])', *a) < .05      # 단추를 눌렀을 때 걸어가지 않음
    ActionChains(d).send_keys('e').perform(); ActionChains(d).send_keys('e').perform(); time.sleep(.1); assert js('return blackbell.S.loot.length') == 0 and not js('return ' + shown)
    spot = js("const S = blackbell.S, p = S.p; for (let i = 0; i < 64; i++) { const a = i / 64 * 6.283, x = Math.sin(a) * 4.5, z = Math.cos(a) * 4.5, o = blackbell.V.xy(p.x + x, .5, p.z + z); if (S.straight(p.x, p.z, p.x + x, p.z + z) && o.y > 150 && o.y < 600) { lay(x, z, { it: thing(2, 'ring') }); return [o.x, o.y]; } } return null"); assert spot; time.sleep(.2); assert not js('return ' + shown)
    n = hero('bag.length'); click(*spot); wait(shown, 4); time.sleep(.8); assert hero('bag.length') == n; ActionChains(d).send_keys('e').perform(); assert hero('bag.length') == n + 1
    # ---- E를 길게 누르면 모두
    js(lay3); time.sleep(.3); n = hero('bag.length'); assert '외 2개, 길게 누르면 모두' in text('#grab small'); key('keyDown', 'KeyE', 'e'); time.sleep(.7); key('keyUp', 'KeyE', 'e'); assert hero('bag.length') == n + 3
    d.set_window_size(390, 844); calm(); print(f'PICK OK ({time.time() - started:.0f}초)')


def fresh():
    """검은 종 울리기, 딱 맞춘 구르기, 바로 끼기, 큰 지도로 걷기, 마을 바로가기, 갈래, 의뢰, 도감, 시련"""
    device(False); d.set_window_size(1600, 900); load(); click(*center('#go')); wait("blackbell.mode === 'play' && !!blackbell.S", 20); time.sleep(.6); js("blackbell.S.town ? 0 : blackbell.town()");      # 앞 시험이 하던 층에서 이어졌으면 마을로
    wait('blackbell.S && blackbell.S.town && !blackbell.tab'); full(); K = lambda code, k: (key('keyDown', code, k), key('keyUp', code, k), time.sleep(.12))
    # ---- 마을: 1~4로 그 사람에게 걸어가 바로 말을 걺
    for code, tab_ in (('Digit1', 'smith'), ('Digit2', 'trader'), ('Digit3', 'trunk'), ('Digit4', 'journey')):
        K(code, code[-1]); wait(f"blackbell.tab === '{tab_}'", 12); js("document.querySelector('#panel .x').click()")
    # ---- 종: 덜 찼으면 알려 주고, 다 차면 R로 둘레를 모두 때림
    drop(); js("const S = blackbell.S; window.F8 = [0, 1, 2].map(i => Object.assign({ ...S.foes[0] }, { id: 9100 + i, k: 'skel', big: false, elite: '', st: 'chase', hp: 1e5, max: 1e5, dmg: 0, sp: 0, stun: 1e9, x: S.p.x + 3 + i, z: S.p.z + i })); S.foes.push(...F8)")
    K('KeyR', 'r'); assert '아직' in text('#toast') and js('return F8.every(f => f.hp === 1e5)'), text('#toast')
    js('blackbell.hero.bell = 1'); time.sleep(.2); K('KeyR', 'r'); shot('11-bell'); wait('F8.every(f => f.hp < 1e5)', 3); assert hero('bell') < .2
    # ---- 딱 맞춰 구르면 종이 차고 잠깐 느려짐. 한 번 구를 때 한 번만
    js("blackbell.hero.bell = 0; const S = blackbell.S; S.foes = S.foes.filter(f => !F8.includes(f)); S.p.st = 'idle'; S.p.rolls = 1; S.p.safe = 0; S.roll(); S.step ? 0 : 0; const hp = S.p.hp; S.hurt(5, 0, {}); S.hurt(5, 0, {}); window.HP = [hp, S.p.hp]"); shot('11-dodge')
    assert js('return HP[0] === HP[1]') and abs(hero('bell') - .15) < .02 and js('return blackbell.S.p.fine'), (hero('bell'), js('return HP'))
    time.sleep(1.2)
    # ---- 더 센 장비를 주우면 G로 바로 낌
    js("const h = blackbell.hero, g = R.makeItem(R.rng(4), 30, { rar: 2, slot: 'armor' }); window.NEW = g; lay(.2, 0, { it: g })"); time.sleep(.3); K('KeyE', 'e'); time.sleep(.2); assert js('return blackbell.finds.length') == 1 and js("return NEW.n") in text('#find') and js("return document.querySelector('#find button').offsetHeight") > 40; shot('11-find')
    K('KeyG', 'g'); assert js('return blackbell.hero.gear.armor === NEW && !blackbell.finds.length') and '꼈어요' in text('#toast')
    # ---- 큰 지도: 본 곳을 누르면 걸어가고, 손을 대면 멈춤
    js("blackbell.S.foes = []; blackbell.S.seen.fill(1); const S = blackbell.S; window.AT = [S.p.x, S.p.z]"); K('KeyM', 'm'); assert js('return blackbell.tab') == 'map'; shot('11-atlas')
    pins = js("return [...document.querySelectorAll('#atlas [data-pin]')].map(b => { const r = b.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; })"); assert pins
    click(*center('#atlas [data-walk]')); assert not js('return blackbell.tab') and js('return !!blackbell.tour'); goal_ = js('return blackbell.tour.way.at(-1)'); time.sleep(1.2); moved = js('return Math.hypot(blackbell.S.p.x - AT[0], blackbell.S.p.z - AT[1])'); assert moved > 2, moved
    key('keyDown', 'KeyW', 'w'); time.sleep(.1); key('keyUp', 'KeyW', 'w'); assert not js('return blackbell.tour')
    K('KeyM', 'm'); click(*center('#atlas [data-walk]')); wait(f'!blackbell.tour', 40); assert js(f'return Math.hypot(blackbell.S.p.x - {goal_[0]}, blackbell.S.p.z - {goal_[1]})') < 3; K('KeyM', 'm'); K('Escape', 'Escape'); assert not js('return blackbell.tab')
    # ---- 갈래: 레벨이 되어야 고를 수 있고, 골라 두면 저장됨
    js("blackbell.S.foes = []; blackbell.skills(5)"); assert js("return [...document.querySelectorAll('[data-form]')].map(b => b.disabled)") == [False, True, True]; click(*center('[data-form="1"]')); assert hero('form') == [0, 1, 0]; shot('11-form'); js("document.querySelector('#panel .x').click()")
    # ---- 의뢰: 다 하면 알려 주고, 받으면 금화와 장비가 들어오고, 셋을 다 받으면 전설 상자. 두 번은 못 받음
    js("blackbell.town()"); wait('blackbell.S && blackbell.S.town && !blackbell.tab', 8); js("const h = blackbell.hero; h.bag = []; h.quest.q.forEach(q => { q[2] = 999; q[3] = 0; }); h.quest.box = 0; for (const q of h.quest.q) q[2] = blackbell.QUESTS[q[0]].n; blackbell.refresh ? 0 : 0; blackbell.panels.quests()"); shot('11-quest'); gold = hero('gold')
    click(*center('.jobs [data-claim="0"]')); assert hero('gold') > gold; click(*center('.jobs [data-claim="1"]')); assert hero('bag.length') == 1 and hero('bag[0].rar') == 2; click(*center('.jobs [data-claim="2"]')); click(*center('.jobs [data-claim="3"]')); shot('11-quest2')
    assert hero('bag.length') == 2 and hero('bag[1].rar') == 3 and not js("return document.querySelector('.jobs [data-claim]')") and hero('quest.box') == 1 and js('return [1, 2].every(i => document.querySelector(".jobs").textContent.includes(blackbell.hero.bag[i - 1].n))'); js("document.querySelector('#panel .x').click()")
    # ---- 시련: 마지막 층을 지나야 보이고, 골라서 내려가면 괴물이 세짐
    js("Object.assign(blackbell.hero, { far: 13, top: 2, tfar: 3 }); blackbell.panels.forget(); blackbell.journey()"); assert js("return [...document.querySelectorAll('[data-t]')].map(b => b.disabled)") == [False, False, False, True, True] and text('[data-t][aria-pressed=true]').startswith('시련 2')
    click(*center('[data-t="1"]')); click(*center('[data-r="0"]')); click(*center('[data-d="2"]')); shot('11-trial'); click(*center('#panel [data-go]')); wait('!blackbell.S.town && blackbell.S.trial === 1', 20); assert '시련 1' in text('#goal b') and js('return blackbell.S.depth') == 2
    # ---- 새로 읽어도 그대로: 갈래, 도감, 의뢰, 시련의 하던 층
    js('blackbell.put(true)'); before = js("const h = blackbell.hero; return [h.form, h.codex, h.top, h.tfar, h.quest.box, blackbell.doc.data.run && blackbell.doc.data.run.tr]"); js('blackbell.home()'); time.sleep(1.2); load(); click(*center('#go')); wait("blackbell.mode === 'play' && blackbell.S && blackbell.S.trial === 1", 20); after = js("const h = blackbell.hero; return [h.form, h.codex, h.top, h.tfar, h.quest.box, blackbell.doc.data.run && blackbell.doc.data.run.tr]"); assert before[:1] + before[2:] == after[:1] + after[2:] and set(before[1]) <= set(after[1]) and before[5] == 1 and len(before[1]) > 0, (before, after)
    calm(); print(f'FRESH OK ({time.time() - started:.0f}초)')


def look(sizes=((844, 390), (740, 360))):
    n, bad = 0, []
    for app in (False, True):
        added = app and cdp('Page.addScriptToEvaluateOnNewDocument', {'source': "window.LedgerApp = {version: () => '1.74'}"})['identifier']
        for w, h in sizes:
            d.set_window_size(w, h); device(w < 1000); load()

            def check(name, sel=INSIDE):
                nonlocal n
                time.sleep(.05); count, out = js(CHECK, sel)
                shot(f'look-{"app" if app else "web"}-{w}-{name}')
                assert count, name
                if out:
                    bad.append((app, w, h, name, out[:4]))
                n += 1
            check('title', '#title h1, #title .in > p, .to-list, #ear, .side > button, #start .btn, #how')
            js("document.getElementById('go').click()"); time.sleep(.2); full()
            check('town', '#goal, #tools button:not([hidden]), #b-atk, #b-roll, .orb, #xp')
            for k in ('bag', 'skills', 'smith', 'trader', 'trunk', 'journey', 'pause', 'pit', 'panels.codex', 'panels.quests'):
                js(f'blackbell.{k}()'); check(k.split('.')[-1])
                if k == 'bag': js("document.querySelector('.bag [data-i]').click()"); check('bag2')
                js("document.querySelector('#panel .x').click()")
            js("const h = blackbell.hero, v = [h.far, h.top, h.tfar]; Object.assign(h, { far: 13, top: 5, tfar: 4 }); blackbell.panels.forget(); blackbell.journey(); [h.far, h.top, h.tfar] = v; blackbell.panels.forget()"); check('trial'); js("document.querySelector('#panel .x').click()")
            if w > 1000:      # 단축키 창은 컴퓨터에서만
                js('blackbell.binds()'); check('keys'); js("document.querySelector('.x').click(); document.querySelector('.x').click()")
            js("blackbell.trader(); document.querySelector('[data-t=sell]').click()"); check('sell'); js("document.querySelector('.x').click()")
            js("blackbell.hero.far = Math.max(blackbell.hero.far, 3); blackbell.enter({ depth: 3, seed: 5 }); blackbell.S.goal = 2; blackbell.S.boss.hp = 1; document.getElementById('boss').hidden = false; document.querySelector('#boss b').textContent = blackbell.S.boss.n; const S = blackbell.S; for (let i = 0; i < 12; i++) S.loot.push({ x: S.p.x, z: S.p.z, tx: S.p.x, tz: S.p.z, fx: S.p.x, fz: S.p.z, r: .3, t: 1, id: i, it: { ...blackbell.hero.bag[0], n: '가시 돋친 늑대 가죽 장화', rar: 2 } })"); time.sleep(.25)
            assert js("return document.getElementById('grab').offsetHeight > 0 || document.getElementById('b-atk').classList.contains('take')"); check('floor', '#goal, #boss b, #boss i, #mapb, #tools button, .act, .orb, #xp, #grab')
            js("for (const f of blackbell.S.foes) f.st = 'sleep'; document.getElementById(blackbell.arc ? 'mapb' : 'b-map').click()"); assert js('return blackbell.tab') == 'map'; check('map', '#atlas .nm h2, #atlas .nm p, #atlas .x, #atlas .btn, #atlas .bot p, #atlas .todo, .pins p'); js("document.querySelector('#atlas [data-x]').click()")
            js("blackbell.pause()"); check('hold'); js("document.querySelector('.x').click()")
            js("const S = blackbell.S; S.found = blackbell.hero.bag.slice(0, 8); S.over = 'lose'; S.p.hp = 0; S.p.st = 'dead'"); wait("blackbell.tab === 'end'", 4); check('end')
            js("document.querySelector('[data-m]').click()"); wait('blackbell.S.town && !blackbell.tab', 5); js("Object.assign(blackbell.hero, { far: 13, deep: 26 }); blackbell.pit()"); wait("document.querySelectorAll('[data-f]').length === 3"); time.sleep(.15); check('pit2'); js("document.querySelector('.x').click()")
            js("blackbell.enter({ pit: { n: 26, r: 0, q: 1, f: 26, b: { haste: 2, husk: 1, edge: 1 }, o: 1, k: 3, t: 60 } })"); check('bless'); js("document.querySelector('[data-k]').click()"); time.sleep(.2); check('pitfloor', '#goal, #mapb, #tools button, .act, .orb, #xp')
            js("const S = blackbell.S; S.over = 'lose'; S.p.hp = 0; S.p.st = 'dead'"); wait("blackbell.tab === 'end'", 4); check('fallen'); js("document.querySelector('[data-m]').click()"); wait('blackbell.S.town && !blackbell.tab', 5); js("blackbell.enter({ depth: 12, seed: 5 }); const S = blackbell.S; S.ev.push({ e: 'exit' })"); wait("blackbell.tab === 'end' && document.querySelector('.dawn').complete", 5); check('dawn', INSIDE + ', .dawn')
        if app:
            cdp('Page.removeScriptToEvaluateOnNewDocument', {'identifier': added})
    assert not bad, '\n'.join(map(str, bad))
    calm()
    print(f'LOOK OK ({n}장, {time.time() - started:.0f}초)')


def tall():
    look(((320, 568), (360, 740)))


def tablet():
    look(((412, 915), (768, 1024)))


def broad():
    look(((1280, 800),))


def deep():
    """지하 수로와 성채"""
    device(True); load(); tap('#go'); wait("blackbell.mode === 'play'"); full(); time.sleep(.2)
    js("const h = blackbell.hero; h.lv = 18; h.far = 4; blackbell.S.stat(); for (const k of ['water', 'cold', 'valve', 'bowl', 'shell', 'iced']) h.tips[k] = 1")
    has = lambda r: js('return !!blackbell.V.A.has[arguments[0]]', r)
    stand = lambda x, z: js("const S = blackbell.S; S.p.x = arguments[0]; S.p.z = arguments[1]; S.p.st = 'idle'; S.p.safe = 60; S.fit(S.p); blackbell.V.at.set(S.p.x, 0, S.p.z)", x, z)
    alone = "blackbell.S.foes = blackbell.S.foes.filter(f => f === blackbell.S.boss);"

    def work(kind, n):
        """수문이나 화로 곁에 서서 모두 켬"""
        for i in range(n):
            js(alone); x, z = js('const q = blackbell.S.F.props.filter(q => q.k === arguments[0])[arguments[1]]; return [q.x, q.z]', kind, i); assert not js('return blackbell.S.open')
            stand(x + 1.5, z + 1.5); wait(f'blackbell.S.seals === {i + 1}', 8)
        wait('blackbell.S.open', 3)
    # ---- 자료를 받지 못하면 마을에 남고, 다시 가면 받음
    js("blackbell.town(); window.realFetch = fetch; window.fetch = (u, o) => String(u).includes('props1') ? Promise.reject(new TypeError('x')) : realFetch(u, o); blackbell.journey()")
    assert not has(1); go_down(4); time.sleep(1.5); assert js('return blackbell.S.town') and '그림을 받지 못했어요' in text('#toast') and not has(1)
    d.get_log('browser'); js('window.fetch = realFetch; blackbell.journey()'); go_down(4); wait('blackbell.S.depth === 4', 20); assert has(1) and not has(2); time.sleep(.6)
    # ---- 물길: 발밑이 낮고 걸음이 느림. 수문을 다 열면 물이 빠지고 문이 열림
    x, z = js("const F = blackbell.S.F; for (let i = 0; i < F.pool.length; i++) if (F.pool[i] && F.g[i] !== 9) return [i % F.W * 2 + 1, (i / F.W | 0) * 2 + 1]"); js(alone); stand(x, z); time.sleep(.4)
    slow = js('return [blackbell.S.pace, blackbell.V.stage.low(blackbell.S.p.x, blackbell.S.p.z)]'); assert slow[0] < .8 and slow[1] < -.2, slow
    shot('d1-water'); assert '(0 / 2)' in text('#goal'); work('valve', 2); stand(x, z); time.sleep(.3); assert js('return blackbell.S.pace') > .8; shot('d2-dry')
    # ---- 하던 층을 이어도 연 수문은 그대로
    js('blackbell.put(true)'); wait('blackbell.doc.sent === blackbell.doc.seq'); load(); assert '지하 수로 1층' in text('#go'); tap('#go'); wait("blackbell.mode === 'play' && blackbell.S && blackbell.S.depth === 4", 20)
    assert js("return [blackbell.S.seals, blackbell.S.open, blackbell.S.F.props.filter(q => q.k === 'valve' && q.used).length]") == [2, True, 2]
    # ---- 두 대장: 쓰러뜨리면 다음 지역이 열리고, 그 지역의 자료를 미리 받음
    for depth, foe, name, after, img in ((6, 'mother', '수로의 어미 게', '얼어붙은 성채가 열렸어요', 'd3-mother'), (9, 'lord', '서리 성주', '검은 종 주조소가 열렸어요', 'd6-lord')):
        js("blackbell.hero.far = Math.max(blackbell.hero.far, arguments[0]); blackbell.enter({ depth: arguments[0], seed: 5 })", depth); time.sleep(.3)
        js(alone + "const S = blackbell.S, f = S.boss; S.p.x = f.x; S.p.z = f.z + 4; S.p.safe = 60; blackbell.V.at.set(S.p.x, 0, S.p.z)"); assert js('return blackbell.S.boss.k') == foe
        wait("!document.getElementById('boss').hidden", 5); assert text('#boss b') == name; time.sleep(2.2); shot(img)
        js("const S = blackbell.S, f = S.boss; f.hp = 1; S.p.safe = 60; S.p.st = 'idle'; S.p.x = f.x; S.p.z = f.z + 1.8; S.bite(f, 5)"); wait('blackbell.S.exitAt', 8); assert hero('far') == depth + 1
        if depth == 6: wait('blackbell.V.A.has[2]', 25)
        js("const S = blackbell.S; S.p.st = 'idle'; S.p.x = S.exitAt.x; S.p.z = S.exitAt.z + 5"); time.sleep(.3); js("const S = blackbell.S; S.p.x = S.exitAt.x; S.p.z = S.exitAt.z + .5"); wait("blackbell.tab === 'end'", 6)
        assert name in text('.end h2') and after in text('.end'), text('.end')
        if depth == 6:      # 다음 지역으로 바로. 화로를 켜면 얼어붙은 문이 녹고, 곁에서는 찬 기운이 녹음
            tap('[data-n]'); wait('blackbell.S.depth === 7 && !blackbell.tab', 10); time.sleep(.4); work('bowl', 3); js('blackbell.S.p.chill = 80'); time.sleep(.6); assert js('return blackbell.S.p.chill') < 65; shot('d4-bowl')
            x, z = js("const S = blackbell.S, F = S.F; for (const q of F.rooms) { const x = q.x * 2 + q.w, z = q.y * 2 + q.h; if (!q.boss && !S.warm(x, z)) return [x, z]; }"); js(alone); stand(x, z); js('blackbell.S.p.chill = 95; blackbell.S.freeze(20)'); assert js('return blackbell.S.p.st') == 'ice'; time.sleep(.12)
            assert js('return blackbell.V.fx.block.visible'); shot('d5-ice')
            for _ in range(4): tap('#b-roll')
            wait("blackbell.S.p.st !== 'ice'", 1.2); time.sleep(.1); assert not js('return blackbell.V.fx.block.visible')
    calm()
    # ---- 그림이 끊김: 저장해 두고, 다시 열면 이어짐
    js("blackbell.enter({ depth: 8, seed: 11 })"); time.sleep(.3); js("blackbell.S.p.safe = 60; blackbell.V.r.getContext().getExtension('WEBGL_lose_context').loseContext()"); wait("blackbell.tab === 'ask'", 5)
    assert '그림이 멈췄어요' in text('.card') and js('ledgerBack(); return blackbell.tab') == 'ask'; wait('blackbell.doc.sent === blackbell.doc.seq'); d.get_log('browser'); tap('[data-a]'); time.sleep(.5); wait(READY, 40); assert '성채 2층' in text('#go')
    calm(); print(f'DEEP OK ({time.time() - started:.0f}초)')


def forge():
    """주조소, 새벽 마을, 끝없는 나락"""
    device(True); load(); tap('#go'); wait("blackbell.mode === 'play'"); full(); time.sleep(.2)
    js("const h = blackbell.hero; h.lv = 26; h.far = 10; blackbell.S.stat(); for (const k of ['lava', 'sbell', 'sear', 'ringer', 'cold']) h.tips[k] = 1")
    stand = lambda x, z: js("const S = blackbell.S; S.p.x = arguments[0]; S.p.z = arguments[1]; S.p.st = 'idle'; S.p.safe = 60; S.fit(S.p); blackbell.V.at.set(S.p.x, 0, S.p.z)", x, z)
    alone = "blackbell.S.foes = blackbell.S.foes.filter(f => f === blackbell.S.boss);"
    leave_ = "const S = blackbell.S; S.p.st = 'idle'; S.p.x = S.exitAt.x; S.p.z = S.exitAt.z + 5"
    out = lambda: (js(leave_), time.sleep(.3), js("const S = blackbell.S; S.p.x = S.exitAt.x; S.p.z = S.exitAt.z + .5"))

    def strike(kind, n):
        """작은 종이나 사슬 곁에 서서 칼로 침"""
        r = js("const r = document.getElementById('b-atk').getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]")
        for i in range(n):
            js(alone); x, z = js('const q = blackbell.S.F.props.filter(q => q.k === arguments[0])[arguments[1]]; return [q.x, q.z]', kind, i); assert not js('return blackbell.S.open')
            stand(x + 1.2, z + 1.2); js('blackbell.S.p.a = -Math.PI * .75'); touch('touchStart', r); wait(f'blackbell.S.seals === {i + 1}', 10); touch('touchEnd')
        wait('blackbell.S.open', 3)
    # ---- 1층: 뜨거운 용암을 밟으면 다치고, 쇠다리는 괜찮음. 작은 종을 울리면 줄기가 식음
    js('blackbell.town(); blackbell.journey()'); go_down(10); wait('blackbell.S.depth === 10', 25); time.sleep(.8); js(alone)
    hot, bridge = js("const F = blackbell.S.F, at = i => [i % F.W * 2 + 1, (i / F.W | 0) * 2 + 1]; let a, b; F.lava.forEach((v, i) => { if (v === 1 && F.g[i] !== 9) { if (F.span[i]) b ||= at(i); else a ||= at(i); } }); return [a, b]")
    stand(*bridge); js('blackbell.S.p.safe = 0'); hp = js('return blackbell.S.p.hp'); time.sleep(.8); assert js('return blackbell.S.p.hp') >= hp and js('return blackbell.V.stage.low(blackbell.S.p.x, blackbell.S.p.z)') == 0; shot('f1-bridge')
    stand(*hot); js('blackbell.S.p.safe = 0'); time.sleep(.8); assert js('return blackbell.S.p.hp') < hp and js('return blackbell.V.stage.low(blackbell.S.p.x, blackbell.S.p.z)') < -.1; shot('f2-lava')
    js('blackbell.S.p.hp = blackbell.S.s.hp'); strike('sbell', 3); stand(*hot); js('blackbell.S.p.safe = 0'); time.sleep(1.6); js(alone + ' blackbell.S.shots = []'); hp = js('return blackbell.S.p.hp'); time.sleep(.8); assert js('return blackbell.S.p.hp') >= hp; shot('f3-cold')      # 앞의 종이 늦게 부른 괴물은 치움
    # ---- 3층: 사슬을 다 끊으면 큰 종이 떨어지며 문이 부서짐. 하던 층을 이어도 그대로
    js("blackbell.hero.far = 12; blackbell.enter({ depth: 12, seed: 5 })"); time.sleep(.4); strike('chain', 3); time.sleep(1.2); assert js('return blackbell.V.stage.gate.visible') is False; shot('f4-fall')
    js('blackbell.put(true)'); wait('blackbell.doc.sent === blackbell.doc.seq'); load(); assert '주조소 3층' in text('#go'); tap('#go'); wait("blackbell.mode === 'play' && blackbell.S && blackbell.S.depth === 12", 25); assert js('return [blackbell.S.seals, blackbell.S.open]') == [3, True]
    # ---- 마지막 대장: 절반을 깎으면 머리의 종이 깨지고, 쓰러뜨리면 새벽이 밝음
    js(alone + "const S = blackbell.S, f = S.boss; S.p.x = f.x; S.p.z = f.z + 4; S.p.safe = 60; blackbell.V.at.set(S.p.x, 0, S.p.z)"); wait("!document.getElementById('boss').hidden", 5); assert text('#boss b') == '검은 종의 주인'; time.sleep(2.4); shot('f5-master')
    js("const S = blackbell.S; S.boss.hp = S.boss.max * .45"); wait('blackbell.S.boss.mad', 6); time.sleep(.5); shot('f6-mad')
    js("const S = blackbell.S, f = S.boss; f.hp = 1; S.p.safe = 60; S.p.st = 'idle'; S.p.x = f.x; S.p.z = f.z + 1.8; S.bite(f, 5)"); wait('blackbell.S.exitAt', 8); assert hero('far') == 13; out(); wait("blackbell.tab === 'end'", 6)
    assert '검은 종의 주인을 쓰러뜨렸어요' in text('.end h2') and '새벽' in text('.end') and js("return document.querySelector('[data-n]')") is None; time.sleep(.4); shot('f7-dawn')
    tap('[data-m]'); wait('blackbell.S.town && !blackbell.tab', 6); time.sleep(.8); assert js('return blackbell.S.F.dawn'); shot('f8-town')
    # ---- 나락: 구멍 곁에 서면 창이 열림. 처음에는 깊이 1부터만
    walk('abyss'); wait("blackbell.tab === 'pit'", 3); wait("document.querySelector('.rk, .note').textContent.includes('아무도')", 4); shot('f9-pit'); assert js("return [...document.querySelectorAll('[data-f]')].map(b => b.dataset.f)") == ['1']
    tap('[data-f="1"]'); wait('!blackbell.S.town && blackbell.S.ab && !blackbell.tab', 25); time.sleep(.5); assert text('#goal b').startswith('나락 깊이 1') and hero('deep') == 1; shot('f10-abyss')
    # ---- 웬만큼 쓰러뜨리면 문이 열리고, 계단지기 뒤의 계단으로 바로 다음 층
    js("const S = blackbell.S; S.p.safe = 60; for (const f of S.foes) if (f.room !== 9 && !S.open) S.bite(f, 1e6)"); wait('blackbell.S.open', 3); js("const S = blackbell.S, f = S.boss = S.foes.find(f => f.elite === 'stairs'); f.st = 'chase'; S.bite(f, 1e6)"); wait('blackbell.S.exitAt', 8)
    hp = js('return blackbell.S.p.hp = 77'); out(); wait('blackbell.S.ab && blackbell.S.ab.n === 2', 25); time.sleep(.5); assert hero('deep') == 2 and js('return blackbell.S.p.hp') < 95 and not js('return blackbell.tab'), js('return blackbell.S.p.hp')
    # ---- 다섯째 층의 대장 뒤에는 축복을 고름. 고르기 전에 새로고침해도 다시 물어봄
    js("blackbell.hero.deep = 5; blackbell.enter({ pit: { n: 5, r: 0, q: 2, f: 1, b: {}, o: 0, k: 9, t: 200 } })"); time.sleep(.4); js(alone + "const S = blackbell.S; S.open = true; S.goal = 2; S.p.safe = 60; S.boss.st = 'chase'; S.bite(S.boss, 1e6)"); wait('blackbell.S.exitAt', 8); out(); wait("blackbell.tab === 'bless'", 25); time.sleep(.6); shot('f11-bless')
    assert js('return blackbell.S.ab.n') == 6 and js("return document.querySelectorAll('[data-k]').length") == 3 and js('return ledgerBack() && blackbell.tab') == 'bless'
    wait('blackbell.doc.sent === blackbell.doc.seq'); assert blackbell.brief(me)['run']['place'] == '나락 깊이 6'
    load(); assert '나락 깊이 6 하던 중' in text('#go'); tap('#go'); wait("blackbell.tab === 'bless'", 25); k = js("return document.querySelector('[data-k]').dataset.k"); tap('[data-k]'); assert not js('return blackbell.tab') and js('return blackbell.S.ab.b[arguments[0]]', k) == 1 and js("return document.querySelectorAll('.got i').length") in (0, 1)
    time.sleep(.3); assert js("return document.querySelectorAll('.got i').length") == 1
    # ---- 마을에 다녀와도 이어지고, 쓰러지면 그 판은 끝. 순위에 오름
    js("blackbell.S.foes = []"); tap('#home'); wait('blackbell.S.town', 5); time.sleep(.4); js('blackbell.pit()'); assert '이어 하기' in text('.card'); tap('[data-r]'); wait('blackbell.S.ab && blackbell.S.ab.n === 6 && !blackbell.S.town', 6); time.sleep(.5); assert not js('return blackbell.tab')
    js("const S = blackbell.S; S.p.safe = 0; S.p.hp = 0; S.over = 'lose'; S.p.st = 'dead'; S.p.t = 0"); wait("blackbell.tab === 'end'", 5); assert '깊이 6에서' in text('.end h2') and js('return blackbell.run') is None; shot('f12-fallen')
    tap('[data-p]'); wait("blackbell.tab === 'pit' && document.querySelector('.rk .me')", 6); assert '깊이 6' in text('.rk .me') and js("return [...document.querySelectorAll('[data-f]')].map(b => b.dataset.f)") == ['1', '6']; time.sleep(.5); shot('f13-rank')
    # ---- 깊이 6부터: 축복 하나를 고르고 들어감
    tap('[data-f="6"]'); wait("blackbell.tab === 'bless'", 25); tap('[data-k]'); time.sleep(.3); assert js('return [blackbell.S.ab.n, blackbell.S.ab.f, blackbell.S.ab.o]') == [6, 6, 0]
    # ---- 눈보라가 붙은 층에서는 찬 기운이 쌓임
    js("blackbell.hero.deep = 12; blackbell.enter({ pit: { n: 12, r: 3, q: 2, f: 11, b: { ward: 2 }, o: 0, k: 0, t: 0 } }); blackbell.S.twist = ['snow']; blackbell.V.setFloor(blackbell.S)"); js(alone); time.sleep(1); assert js('return blackbell.S.p.chill') > 1; shot('f14-snow')
    load('/games/', "document.getElementById('blackbell-status').textContent.includes('나락 깊이')"); assert '이번 주 가족 1위' in text('#blackbell-records')
    calm(); print(f'FORGE OK ({time.time() - started:.0f}초)')


def speed():
    """네 배 느린 휴대폰 흉내: 마을과 층마다 한 장면이 늦지 않고, 층을 만드는 데 오래 걸리지 않음"""
    device(True); load(); tap('#go'); wait("blackbell.mode === 'play'"); full(); cdp('Emulation.setCPUThrottlingRate', {'rate': 4}); rows = []
    js('blackbell.hero.far = arguments[0]', len(blackbell.FLOORS) + 1)
    d.execute_async_script("const ok = arguments[0], A = blackbell.V.A; A.need(1).then(() => A.need(2)).then(() => A.need(3)).then(() => ok(1), e => ok(String(e)))")
    for depth in range(len(blackbell.FLOORS) + 1):
        t = js("const t = performance.now(); if (arguments[0]) blackbell.enter({ depth: arguments[0], seed: 21 }); else blackbell.town(); blackbell.step(1 / 60); return performance.now() - t", depth); time.sleep(.6)
        if depth:      # 괴물 여섯을 깨워 둘레에 세움
            js("const S = blackbell.S; let n = 0; for (const f of S.foes) if (!f.elite && n < 6) { f.st = 'chase'; f.x = S.p.x + Math.cos(n) * 2.5; f.z = S.p.z + Math.sin(n) * 2.5; n++; } S.p.safe = 60; S.in.atk = true")
        fps = js("const f = []; const t0 = performance.now(); return new Promise(ok => { const go = t => { f.push(t); if (t - t0 < 2500) requestAnimationFrame(go); else ok((f.length - 1) / (t - f[0]) * 1000); }; requestAnimationFrame(go); })")
        rows.append((depth, round(t), round(fps)))
    cdp('Emulation.setCPUThrottlingRate', {'rate': 1}); print('  (층, 만드는 시간 ms, 1초에 그린 장)', rows)
    assert all(t < 2500 and f > 40 for _, t, f in rows), rows
    calm(); print(f'SPEED OK ({time.time() - started:.0f}초)')


try:
    for name in sys.argv[1:] or ('play', 'save', 'desk', 'equip', 'bind', 'pick', 'deep', 'forge', 'fresh', 'look', 'tall', 'tablet', 'broad', 'speed'):
        {'play': play, 'save': save, 'desk': desk, 'equip': equip, 'bind': bind, 'pick': pick_up, 'deep': deep, 'forge': forge, 'fresh': fresh, 'look': look, 'tall': tall, 'tablet': tablet, 'broad': broad, 'speed': speed}[name]()
    print('ALL OK')
finally:
    d.quit()
