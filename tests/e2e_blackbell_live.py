"""검은 종 '함께 하기' 화면: 브라우저 둘로 마을에서 서로 보기 → 말하기 → 내려가며 묻기 → 함께 가기 → 괴물·열쇠·문이 같음 → 쓰러지면 일으키기 → 함께 나가 다음 층
→ 저장은 저마다 (따라간 사람의 하던 층은 그대로) → 마을에 다녀와 동료에게 돌아가기 → 함께 간 나락과 순위 → 주인이 나가거나 연결이 끊겨도 이어짐 → 손님은 혼자. 서버만 보는 것은 test_games_blackbell_live.py
나눠서 동시에 돌리려면 python tests/e2e_blackbell_live.py town · floor · pit · lost · look · speed"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import json, tempfile, threading, time, socket
from concurrent.futures import ThreadPoolExecutor
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, accounts, blackbell, blackbell_live, guests
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
threading.Thread(target=web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer).serve_forever, daemon=True).start()
HUB, SHOTS, started = blackbell_live.HUB, common.shot_dir('blackbell_live'), time.time()
OK_NOISE = ('AudioContext', 'navigator.vibrate', 'favicon', 'ERR_INTERNET_DISCONNECTED', '/api/games/blackbell/live')


class Phone:
    def __init__(self, login_id, w=390, h=844, phone=True):
        o = Options()
        for a in ['--headless=new', '--window-size=390,844', '--mute-audio', '--screen-info={1600x1200}', '--use-angle=d3d11', '--enable-gpu', '--ignore-gpu-blocklist', '--disable-direct-composition']:
            o.add_argument(a)
        o.set_capability('goog:loggingPrefs', {'browser': 'ALL'})
        self.d = Chrome(options=o); self.d.set_script_timeout(40); self.js, self.cdp, self.name = self.d.execute_script, self.d.execute_cdp_cmd, login_id
        self.id = accounts.user_for_token(common.member_login(self.d, BASE, login_id, ['yeye', 'games']))['id']
        self.screen(w, h, phone)

    def screen(self, w, h, phone=True):
        self.phone = phone
        self.cdp('Emulation.setTouchEmulationEnabled', {'enabled': phone, 'maxTouchPoints': 5})
        self.cdp('Emulation.setUserAgentOverride', {'userAgent': 'Mozilla/5.0 (%s) AppleWebKit/537.36 Chrome/159.0 Safari/537.36' % ('Linux; Android 15' if phone else 'Windows NT 10.0; Win64; x64')})
        self.cdp('Emulation.setDeviceMetricsOverride', {'width': w, 'height': h, 'deviceScaleFactor': 2 if phone else 1, 'mobile': phone})

    def load(self, path='/games/blackbell/'):
        for _ in range(4):
            self.d.get(BASE + path)
            if self.js('return location.protocol') == 'http:':
                break
            time.sleep(.5)
        self.wait('window.blackbell && blackbell.ready', 60)

    def begin(self):
        self.load(); self.tap('#go'); self.wait("blackbell.S && blackbell.S.town && blackbell.live.up")

    def wait(self, cond, sec=12):
        end = time.time() + sec
        while time.time() < end:
            if self.js('return ' + cond):
                return
            time.sleep(.04)
        self.shot('fail'); now = self.js('const b = window.blackbell, S = b && b.S; return S ? [b.mode, b.tab, S.town, S.depth, S.guest, S.crew, S.over, S.p.st, !!S.door, document.getElementById("fade").className, b.live.at, JSON.stringify(b.live.crews)] : location.href')
        raise AssertionError(f'{self.name}: 기다려도 안 됨: {cond} · 지금 {now} {self.errors()}')

    def tap(self, sel):
        """그 단추를 화면에서 실제로 누름 (다른 것에 가려 있으면 눌리지 않음)"""
        p = self.js("const e = document.querySelector(arguments[0]); e.scrollIntoView({block: 'nearest'}); const r = e.getBoundingClientRect(); return {x: r.x + r.width / 2, y: r.y + r.height / 2, id: 0}", sel)
        if not self.phone:
            for t in ('mouseMoved', 'mousePressed', 'mouseReleased'): self.cdp('Input.dispatchMouseEvent', {'type': t, 'x': p['x'], 'y': p['y'], 'button': 'none' if t == 'mouseMoved' else 'left', 'clickCount': t != 'mouseMoved' and 1 or 0})
            time.sleep(.08); return
        self.cdp('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [p]}); self.cdp('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []}); time.sleep(.08)

    def text(self, sel):
        return self.js("const e = document.querySelector(arguments[0]); return e ? e.innerText.replace(/\\s+/g, ' ').trim() : null", sel)

    def errors(self):
        return [l['message'][:300] for l in self.d.get_log('browser') if l['level'] == 'SEVERE' and not any(n in l['message'] for n in OK_NOISE)]

    def shot(self, name): self.d.save_screenshot(os.path.join(SHOTS, f'{name}-{self.name}.png'))

    def still(self): self.wait("!document.getElementById('fade').classList.contains('on')"); time.sleep(.15)

    def put(self, x, z): self.js("const p = blackbell.S.p; p.st = 'idle'; p.x = p.lx = arguments[0]; p.z = p.lz = arguments[1]", x, z)

    def close(self):
        bad = self.errors(); self.d.quit(); assert not bad, (self.name, bad)


def two(*names):
    with ThreadPoolExecutor(3) as ex:
        L = list(ex.map(Phone, names or ('dad1', 'mom1'))); list(ex.map(Phone.begin, L))
    for p in L: p.wait(f'blackbell.S.mates.size === {len(L) - 1}')
    return L


STRONG = """const R = await import('/blackbell-rules.js'), h = blackbell.hero, r = R.rng(5); Object.assign(h, { lv: 20, gold: 900, far: arguments[0], bag: [] }); h.rank[0] = 3;
for (const k of Object.keys(R.SLOTS)) h.gear[k] = R.makeItem(r, 16, k === 'weapon' ? { slot: k, rar: 2 } : { slot: k, rar: 1 }); h.shop = R.makeShop(r, 9); blackbell.S.stat(); blackbell.put(true)"""
strong = lambda p, far=6: (p.d.execute_async_script("const done = arguments[arguments.length - 1], far = arguments[0]; (async function () {" + STRONG + "})(far).then(() => done(1), e => done(String(e)))", far) == 1 or p.wait('0', .1))
MATE = "[...blackbell.S.mates.values()][0]"
state = lambda p: p.js("const S = blackbell.S; return [S.depth, S.seed, S.foes.length, S.key, S.open, S.seals, S.goal, S.foes.filter(f => f.hp <= 0).map(f => f.id).join()]")


def same(a, b, sec=5):
    """두 기기의 층이 같아질 때까지 (괴물·열쇠·문·목표)"""
    end = time.time() + sec
    while time.time() < end:
        x, y = state(a), state(b)
        if x == y: return x
        time.sleep(.1)
    raise AssertionError((x, y))


def together(a, b, depth=1):
    """a가 층으로 내려가고 b가 물음에 '함께 가기'를 누름"""
    a.js('blackbell.dive({ depth: arguments[0] })', depth); b.wait("!document.getElementById('call').hidden"); b.tap('#call .btn')
    b.wait('!blackbell.S.town && blackbell.S.guest && blackbell.S.ready', 25); a.wait(f'!blackbell.S.town && blackbell.S.crew && {MATE}.tx !== undefined && blackbell.S.here({MATE})'); b.wait(f'blackbell.S.here({MATE})'); a.still(); b.still()


def town():
    a, b = two()
    # ---- 서로 보임: 이름, 다른 망토 색, 걸으면 따라 움직임
    assert a.js(f'return {MATE}.name') and a.js(f'return {MATE}.hue') != b.js(f'return {MATE}.hue') and a.text('#pty') and not a.js("return document.getElementById('b-say').hidden")
    a.put(24, 34); b.wait(f'Math.hypot({MATE}.x - 24, {MATE}.z - 34) < .3', 4)
    assert b.js(f'return blackbell.V.pals.size === 1 && [...blackbell.V.pals.values()][0].A.root.visible')
    strong(a); b.wait(f'{MATE}.lv === 20 && {MATE}.look === {json.dumps(a.js("return blackbell.hero.gear.weapon.look"))}', 4); assert '레벨 20' in b.text('#pty')
    # ---- 말하기: 직접 쓴 말은 글자로만 보이고, 고른 말도 감
    a.js("window.heard = []; const f = blackbell.mates.said; blackbell.mates.said = d => { heard.push(d.say); f(d); }"); b.tap('#b-say'); assert b.js("return !document.getElementById('talk').hidden && !document.querySelector('#talk form').hidden")
    b.js("document.querySelector('#talk input').value = '<img src=x onerror=alert(1)> 안녕'"); b.tap('#talk .btn'); a.wait("heard.length === 1 && heard[0].endsWith('안녕')", 4); a.shot('1-say')
    b.tap('#b-say'); b.tap('#talk [data-word="1"]'); a.wait('heard[1] === 1', 4); assert b.js("return document.getElementById('talk').hidden") and a.js("return !document.querySelector('#ui img[src=x]')")
    # ---- 내려가며 묻기: 마을에 있기를 고르면 남고, 왼쪽 위 칸에서 나중에 따라갈 수 있음
    a.js('blackbell.dive({ depth: 2 })'); b.wait("!document.getElementById('call').hidden"); time.sleep(.3); b.shot('2-call'); assert '납골당 2층' in b.text('#call') and '함께 가기' in b.text('#call') and '셀 수' in b.text('#call')
    b.tap('#call .btn.dim'); assert b.js("return document.getElementById('call').hidden && blackbell.S.town"); a.wait('!blackbell.S.town'); assert not a.js('return blackbell.S.crew')
    b.wait("!!document.querySelector('#pty button')", 4); assert '함께 하기' in b.text('#pty'); b.shot('3-join'); b.tap('#pty button')
    b.wait('!blackbell.S.town && blackbell.S.guest && blackbell.S.ready', 25); assert same(a, b)[0] == 2 and b.js('return blackbell.hero.far') == 1
    # ---- 멈춤 창에서 끄면 혼자가 되고 상대에게도 안 보임. 다시 켜면 마을에서 만남
    b.still(); b.js('blackbell.pause()'); assert '멈추지 않아요' in b.text('#panel'); b.tap('[data-o=co]'); a.wait('!blackbell.S.crew', 5); b.wait('!blackbell.S.crew && !blackbell.S.guest', 3)
    b.js("document.querySelector('.x').click()"); assert HUB.folk and len(HUB.folk) == 1
    b.js('blackbell.goTown()'); b.wait('blackbell.S.town', 12); a.js('blackbell.goTown()'); a.wait('blackbell.S.town', 12); a.still(); b.still()
    b.js('blackbell.pause()'); b.tap('[data-o=co]'); b.js("document.querySelector('.x').click()"); a.wait('blackbell.S.mates.size === 1'); b.wait('blackbell.S.mates.size === 1')
    # ---- 손님은 혼자 함: 연결하지 않고, 켜는 칸도 없음
    guests.set_on('blackbell', True); b.d.delete_all_cookies(); b.load(f"/play/blackbell/{guests.links()['blackbell']['key']}"); b.tap('#go'); b.wait('blackbell.S && blackbell.S.town'); end = time.time() + 12
    while [m.id for m in HUB.folk if m.conn] != [a.id] and time.time() < end: time.sleep(.2)      # 쿠키를 지워 나간다고 알리지 못했으므로, 서버가 빈 줄을 보내 보고 알아챔
    time.sleep(1); assert b.js('return !!window.GUEST && !blackbell.live.up && !blackbell.S.crew') and [m.id for m in HUB.folk if m.conn] == [a.id]
    b.js('blackbell.pause()'); assert '가족과 함께' not in b.text('#panel')
    a.close(); b.close()


def floor():
    a, b = two(); strong(a); strong(b, 3)
    # b는 혼자 1층을 하다가 마을에 와 있음 (따라간 뒤에도 하던 층이 그대로여야 함)
    b.js('window.call0 = blackbell.live.on.call; blackbell.live.on.call = () => {}; blackbell.dive({ depth: 1 })'); b.wait('!blackbell.S.town'); time.sleep(.3); mine = b.js('return blackbell.S.seed'); b.js('blackbell.goTown()'); b.wait('blackbell.S.town && !!blackbell.run', 12)
    b.js('blackbell.live.on.call = window.call0'); a.wait('blackbell.S.mates.size === 1'); together(a, b, 1); first = same(a, b); assert first[1] != mine; a.shot('4-floor'); b.shot('4-floor')
    # ---- 괴물: 손이 벤 만큼 주인에게서도 줄고, 쓰러뜨리면 둘 다 경험치를 얻음
    a.js('blackbell.S.p.safe = 999'); b.js('blackbell.S.p.safe = 999')
    i = a.js("const S = blackbell.S, f = S.foes.find(f => f.hp > 0 && !f.elite && f.room !== 9); f.max = f.hp = 5000; return f.id"); b.js(f'const f = blackbell.S.foes[{i}]; f.max = f.hp = 5000')
    a.js(f"const S = blackbell.S, f = S.foes[{i}]; S.wake && S.wake(f); f.st = 'chase'; f.stun = 60"); b.wait(f"blackbell.S.foes[{i}].st !== 'sleep' && blackbell.S.foes[{i}].hp > 4000", 5)
    b.js(f"const S = blackbell.S; S.bite(S.foes[{i}], 700)"); a.wait(f'blackbell.S.foes[{i}].hp < 4990 && blackbell.S.foes[{i}].hp > 100', 4)
    xp = [p.js('return blackbell.hero.lv * 1e6 + blackbell.hero.xp') for p in (a, b)]; b.js(f"const S = blackbell.S; S.bite(S.foes[{i}], 99999)"); a.wait(f'blackbell.S.foes[{i}].hp <= 0', 4); b.wait(f'blackbell.S.foes[{i}].hp <= 0', 4)
    assert all(p.js('return blackbell.hero.lv * 1e6 + blackbell.hero.xp') > x for p, x in zip((a, b), xp)); same(a, b)
    # ---- 쓰러지면: 끝나지 않고, 동료가 곁에 3초 서 있으면 일어남
    a.js("const S = blackbell.S; for (const f of S.foes) if (f.hp > 0 && f.st !== 'sleep' && f.room !== 9) S.bite(f, 1e6)"); x, z = a.js('const p = blackbell.S.p; return [p.x, p.z]')
    b.put(x + 1, z); a.put(x, z + 7) if not a.js('return blackbell.S.block(arguments[0], arguments[1])', x, z + 7) else None; time.sleep(.4)
    b.js("const S = blackbell.S; S.p.safe = 0; S.p.hp = 1; S.hurt(9999, 0, {})"); b.wait("blackbell.S.p.st === 'dead'", 3); a.wait(f"{MATE}.st === 'dead'", 3); time.sleep(.6); a.shot('5-down'); b.shot('5-down')
    assert not b.js('return blackbell.S.over') and not a.js('return blackbell.S.over')
    p = b.js('const p = blackbell.S.p; return [p.x, p.z]'); a.put(p[0] + .8, p[1]); t = time.time(); b.wait('blackbell.S.p.up > .3', 3); a.shot('6-up'); b.wait("blackbell.S.p.st !== 'dead'", 6); assert 1.2 < time.time() - t < 6 and b.js('return blackbell.S.p.hp') > 10
    # ---- 층지기의 열쇠 → 문 → 층지기: 두 기기가 같이 열림
    a.js("blackbell.S.p.safe = 999; const S = blackbell.S; S.gotKey(); S.out.push(['key'])"); b.wait('blackbell.S.key', 4)
    g = b.js('const [x, y] = blackbell.S.F.gate[0]; return [x * 2 + 1, y * 2 + 1]'); b.js('blackbell.S.p.safe = 999'); near = b.js("const S = blackbell.S, [x, z] = arguments[0]; for (let r = 1.4; r < 3; r += .3) for (let i = 0; i < 16; i++) { const u = x + Math.sin(i / 2.546) * r, v = z + Math.cos(i / 2.546) * r; if (!S.block(u, v)) return [u, v]; }", g)
    b.put(*near); a.wait('blackbell.S.open', 5); b.wait('blackbell.S.open', 5); same(a, b)
    a.js("const S = blackbell.S, f = S.foes.find(f => f.elite === 'stairs') || S.boss; f.st = 'chase'; S.bite(f, 1e7)"); a.wait('blackbell.S.exitAt', 8); b.wait('blackbell.S.exitAt', 8); same(a, b)
    # ---- 함께 나가기: 한 사람만 서 있으면 기다리고, 모두 서면 곧 나감
    e = a.js('return [blackbell.S.exitAt.x, blackbell.S.exitAt.z]'); spot = lambda p, r: p.js("const S = blackbell.S, [x, z] = arguments[0], r = arguments[1]; for (let i = 0; i < 24; i++) { const u = x + Math.sin(i / 3.82) * r, v = z + Math.cos(i / 3.82) * r; if (!S.block(u, v)) return [u, v]; }", e, r)
    for p in (a, b): p.put(*spot(p, 5))
    time.sleep(.7); a.put(*spot(a, .8)); a.wait('blackbell.S.going', 3); b.wait('blackbell.S.going', 3); assert a.js('return blackbell.S.going.slice(0, 2)') == [1, 2] and not a.js('return blackbell.S.over'); a.shot('7-going')
    b.put(*spot(b, .8)); a.wait("blackbell.tab === 'end'", 6); b.wait("blackbell.tab === 'end'", 6); a.shot('8-end'); assert a.js('return blackbell.S.over') == b.js('return blackbell.S.over') == 'win'
    # ---- 저마다 따로 다음 층을 눌러도 한곳에서 만남
    time.sleep(.6); a.tap('[data-n]'); time.sleep(.2); b.wait('blackbell.live.crews.some(c => c.d === 2)', 6); b.js("document.querySelector('[data-n]').click()"); b.wait('!blackbell.S.town && blackbell.S.depth === 2 && blackbell.S.guest && blackbell.S.ready', 25); a.wait('blackbell.S.crew && blackbell.S.depth === 2'); same(a, b)
    # ---- 저장: 연 사람은 하던 층, 따라간 사람은 마을과 원래 하던 층
    for p in (a, b): p.js('blackbell.put(true); blackbell.push && blackbell.push()')
    end = time.time() + 6
    while time.time() < end:
        A, B = blackbell.state(a.id)['data'], blackbell.state(b.id)['data']
        if A and B and A['at'] == 'floor' and B['run'] and A['run']['d'] == 2: break
        time.sleep(.1)
    assert (A['at'], A['run']['d'], A['run']['s']) == ('floor', 2, a.js('return blackbell.S.seed')) and B['at'] == 'town' and (B['run']['d'], B['run']['s']) == (1, mine), (A['at'], B['at'], B['run'])
    # ---- 마을에 다녀오기: 푸른 문으로 동료에게 돌아감
    b.still()
    b.js("Object.defineProperty(blackbell.S, 'danger', { value: false }); blackbell.goTown()"); b.wait('blackbell.S.town', 12); assert b.js('return !!blackbell.S.door'); a.wait('!blackbell.S.crew', 4); time.sleep(.3); b.shot('9-door')
    b.js("const S = blackbell.S; S.p.x = S.door.x; S.p.z = S.door.z"); b.wait('!blackbell.S.town && blackbell.S.depth === 2 && blackbell.S.guest && blackbell.S.ready', 25); a.wait('blackbell.S.crew'); same(a, b)
    # ---- 모두 쓰러지면 끝 창, 같은 층을 다시
    for p in (a, b): p.js("const S = blackbell.S; S.p.st = 'idle'; S.p.safe = 0; S.p.hp = 1; S.hurt(9999, 0, {})")
    for p in (a, b): p.wait("blackbell.tab === 'end' && blackbell.S.over === 'lose'", 8)
    time.sleep(.6); b.js("document.querySelector('[data-n]').click()"); b.wait('!blackbell.S.town && !blackbell.S.over && blackbell.S.depth === 2', 20); a.js("document.querySelector('[data-n]').click()"); a.wait('!blackbell.S.over && blackbell.S.crew && blackbell.S.ready', 25); same(a, b)
    a.close(); b.close()


def pit():
    a, b = two(); strong(a, 13); strong(b, 13); b.js('blackbell.hero.deep = 3; blackbell.put(true)'); week = b.js('return JSON.stringify(blackbell.hero.week)')
    # ---- 나락 창에서 '함께'를 골라 시작 → 마을의 사람에게 물음
    a.js('blackbell.pit()'); a.wait("!!document.querySelector('[data-t]')", 5); a.tap('[data-t="1"]'); assert '함께' in a.text('#panel') and '아직 함께' in a.text('#panel'); a.shot('p1-pit'); a.tap('[data-f="1"]')
    b.wait("!document.getElementById('call').hidden", 8); assert '나락 깊이 1' in b.text('#call'); b.tap('#call .btn'); b.wait('blackbell.S.ab && blackbell.S.guest && blackbell.S.ready', 25); a.wait('blackbell.S.crew'); a.still(); b.still(); same(a, b)
    # ---- 다음 깊이로 함께: 같은 층, 순위에는 함께 간 것만
    for n in (2, 3):
        for p in (a, b): p.js('blackbell.S.p.safe = 999')
        a.js("const S = blackbell.S; S.goal = 3; S.open = true; S.way()"); b.js("const S = blackbell.S; S.goal = 3; S.open = true; S.way()"); e = a.js('return [blackbell.S.exitAt.x, blackbell.S.exitAt.z]')
        for r in (5, .8):
            for p in (a, b): p.put(*p.js("const S = blackbell.S, [x, z] = arguments[0], r = arguments[1]; for (let i = 0; i < 24; i++) { const u = x + Math.sin(i / 3.82) * r, v = z + Math.cos(i / 3.82) * r; if (!S.block(u, v)) return [u, v]; }", e, r))
            time.sleep(.7)
        for p in (a, b): p.wait(f'blackbell.S.ab && blackbell.S.ab.n === {n} && !blackbell.S.over && blackbell.S.crew && blackbell.S.here({MATE})', 30)
        assert same(a, b)[0] == a.js('return blackbell.S.depth')
    pals = blackbell.state(a.id)['pit']['pals']; assert len(pals) == 1 and pals[0]['depth'] == 3 and pals[0]['me'] and len(pals[0]['names']) == 2, pals
    assert blackbell.state(a.id)['pit']['rows'] == [] and b.js('return [blackbell.hero.deep, JSON.stringify(blackbell.hero.week)]') == [3, week] and a.js('return blackbell.hero.deep') == 0
    # ---- 모두 쓰러짐: 저장에는 나락이 남지 않고, 나락 창의 '함께' 순위에 보임
    a.shot('p2-deep')
    for p in (a, b): p.js("const S = blackbell.S; S.p.st = 'idle'; S.p.safe = 0; S.p.hp = 1; S.hurt(9999, 0, {})")
    for p in (a, b): p.wait("blackbell.tab === 'end'", 8)
    assert '깊이 3에서' in a.text('.end h2'); time.sleep(.5); a.js("document.querySelector('[data-p]').click()"); a.wait("blackbell.S.town && blackbell.tab === 'journey' || blackbell.S.town && !!document.querySelector('[data-t]')", 10); time.sleep(.6)
    a.wait("document.querySelector('.rk') && document.querySelector('.rk').innerText.includes('깊이 3')", 6); a.shot('p3-rank'); assert blackbell.state(a.id)['data']['run'] is None
    a.close(); b.close()


def lost():
    a, b = two(); strong(a); strong(b); together(a, b, 2); same(a, b)
    for p in (a, b): p.js('blackbell.S.p.safe = 9999')
    # ---- 연결이 잠깐 끊겼다가 다시 이어짐: 하던 그대로
    b.js("window.first = blackbell.S"); b.cdp('Network.enable', {}); b.cdp('Network.emulateNetworkConditions', {'offline': True, 'latency': 0, 'downloadThroughput': 0, 'uploadThroughput': 0}); time.sleep(1.5)
    b.cdp('Network.emulateNetworkConditions', {'offline': False, 'latency': 0, 'downloadThroughput': -1, 'uploadThroughput': -1}); b.wait('blackbell.live.up && blackbell.S.crew && blackbell.S.ready && blackbell.S === window.first', 15)
    a.wait(f'blackbell.S.crew && blackbell.S.here({MATE})', 10); same(a, b)
    # ---- 주인이 창을 닫음: 남은 사람이 괴물을 이어받아 혼자 계속함
    a.js("const S = blackbell.S, f = S.foes.find(f => f.hp > 0 && !f.elite && f.room !== 9); S.wake(f); window.fid = f.id"); i = a.js('return window.fid'); b.wait(f"blackbell.S.foes[{i}].st !== 'sleep'", 5); assert b.js('return blackbell.S.guest')
    many = b.js('return blackbell.S.many'); a.d.get('about:blank'); b.wait('!blackbell.S.crew && !blackbell.S.guest', 15); assert many > 1 and b.js('return blackbell.S.many') == 1 and not b.js('return blackbell.S.over')
    k = b.js(f"const f = blackbell.S.foes[{i}]; f.t = 0; return blackbell.S.t"); time.sleep(.5); assert b.js('return blackbell.S.t') > k
    # ---- 다시 들어온 사람은 왼쪽 위 칸에서 찾아감. 이번에는 b가 주인
    a.load(); a.tap('#go'); a.wait('blackbell.S && blackbell.live.up')
    if not a.js('return blackbell.S.town'):
        a.js("Object.defineProperty(blackbell.S, 'danger', { value: false }); blackbell.goTown()"); a.wait('blackbell.S.town', 12)
    c = b.js('return blackbell.live.at'); assert c; a.wait(f'blackbell.live.crews.some(c => c.id === {json.dumps(c)})', 5); a.still(); a.js('blackbell.meet(arguments[0])', c); a.wait('blackbell.S.guest && blackbell.S.ready', 25); b.wait('blackbell.S.crew'); same(a, b)
    # ---- 쓰러져 있는데 동료가 떠나면: 혼자이므로 그대로 끝
    a.js("const S = blackbell.S; S.p.safe = 0; S.p.hp = 1; S.hurt(9999, 0, {})"); a.wait("blackbell.S.p.st === 'dead' && !blackbell.S.over", 3); b.js("Object.defineProperty(blackbell.S, 'danger', { value: false }); blackbell.goTown()"); a.wait("blackbell.S.over === 'lose' && blackbell.tab === 'end'", 14); b.wait('blackbell.S.town', 12)
    # ---- 다른 창으로 들어오면 앞의 창은 혼자 이어서 함 (끊임없이 서로 밀어내지 않음)
    a.js("document.querySelector('[data-m]').click()"); a.wait('blackbell.S.town && blackbell.S.mates.size === 1', 12)
    a.js("window.open('/games/blackbell/', '_blank')"); old = a.d.window_handles[0]; a.d.switch_to.window(a.d.window_handles[1]); a.wait('window.blackbell && blackbell.ready', 60); a.js('blackbell.begin()'); a.wait('blackbell.S && blackbell.live.up'); time.sleep(1)
    a.d.switch_to.window(old); assert not a.js('return blackbell.live.up'); time.sleep(1.5); assert not a.js('return blackbell.live.up') and len(HUB.folk) == 2
    a.close(); b.close()


def look(pc=False):
    if pc:      # 한 사람은 컴퓨터에서
        with ThreadPoolExecutor(2) as ex: a, b = ex.map(lambda q: Phone(*q), (('dad1', 1366, 768, False), ('gran1',))); list(ex.map(Phone.begin, (a, b)))
        a.wait('blackbell.S.mates.size === 1'); assert not a.js('return blackbell.arc')
    else: a, b = two('dad1', 'gran1')
    strong(a); strong(b)
    BOX = """const out = [], vis = e => { const r = e.getBoundingClientRect(); return r.width && r.height && getComputedStyle(e).visibility !== 'hidden' ? r : null; }, W = innerWidth, H = innerHeight, all = {};
    for (const s of ['#goal', '#pty', '#mapb', '#tools button', '#ways button', '#today', '#find button', '#pad .act', '.orb', '#call', '#talk', '#toast', '#boss', '#grab']) for (const e of document.querySelectorAll(s)) { const r = vis(e); if (r) (all[s] ||= []).push(r); }
    for (const [s, L] of Object.entries(all)) for (const r of L) if (r.left < -1 || r.top < -1 || r.right > W + 1 || r.bottom > H + 1) out.push([s, '밖으로', r.left | 0, r.top | 0, r.right | 0, r.bottom | 0]);
    const hit = (p, q) => p.left < q.right - 1 && q.left < p.right - 1 && p.top < q.bottom - 1 && q.top < p.bottom - 1;
    for (const [p, q] of arguments[0]) for (const x of all[p] || []) for (const y of all[q] || []) if (hit(x, y)) out.push([p, q]);
    for (const e of document.querySelectorAll('#pty *, #call *, #talk *')) if (e.scrollWidth > e.clientWidth + 2 && e.clientWidth && getComputedStyle(e).display !== 'inline') out.push([e.className || e.tagName, '넘침']);
    for (const e of document.querySelectorAll('#pty button, #call button, #talk button, #b-say')) { const r = vis(e); if (r && blackbell.arc && (r.height < 42 || r.width < 42)) out.push([e.textContent, '작음', r.width | 0, r.height | 0]); } return out"""
    PAIRS = [['#pty', '#mapb'], ['#pty', '#tools button'], ['#pty', '#pad .act'], ['#pty', '#ways button'], ['#pty', '.orb'], ['#pty', '#toast'], ['#goal', '#pty'], ['#talk', '#tools button'], ['#talk', '#pad .act'], ['#tools button', '#pad .act'], ['#tools button', '#mapb'], ['#pty', '#boss'], ['#boss', '#tools button'], ['#boss', '#mapb'], ['#talk', '#boss'], ['#call', '.orb'], ['#call', '#ways button'], ['#grab', '#talk'], ['#grab', '#pty'], ['#grab', '#pad .act'], ['#grab', '#tools button'], ['#grab', '.orb'], ['#grab', '#ways button'], ['#grab', '#boss'], ['#grab', '#mapb'], ['#pty', '#today'], ['#pty', '#find button'], ['#call', '#today'], ['#call', '#mapb'], ['#talk', '#today'], ['#talk', '#ways button'], ['#find button', '#pad .act'], ['#find button', '.orb'], ['#find button', '#tools button'], ['#find button', '#mapb'], ['#find button', '#grab'], ['#find button', '#boss']]
    # 이름이 긴 사람 셋이 더 있는 마을
    crowd = "const L = blackbell.live, me = L.folk.find(q => q.id === L.me); L.folk = [...L.folk.filter(q => q.id < 900), ...[901, 902].map((id, i) => ({ id, name: '이름이아주긴우리가족' + i, hue: 2 + i, lv: 30, look: 'axe', shield: '', far: 3, away: false, crew: L.at }))]; blackbell.band(); blackbell.mates.panel()"
    sizes = [(360, 640, True), (390, 844, True), (844, 390, True), (740, 360, True), (768, 1024, True), (1366, 768, False)]
    if pc: sizes = [(1366, 768, False), (1600, 900, False), (1000, 660, False), (1280, 600, False)]
    bad = []
    def check(p, w, name):
        time.sleep(.25); p.shot(f'{"pc" if pc else "l"}-{w}-{name}'); out = p.js(BOX, PAIRS)
        if out: bad.append((w, name, out))
    for w, h, phone in sizes:
        a.screen(w, h, phone); time.sleep(.4); a.js(crowd); a.js("const t = document.getElementById('toast'); t.innerHTML = '<div><span>시험 글</span></div>'"); check(a, w, 'town'); a.js('blackbell.mates.talk(true)'); check(a, w, 'talk'); a.js('blackbell.mates.talk(false)')
        a.js("const L = blackbell.live; L.crews = [{ id: 'zz', d: 9, a: null, s: 1, shut: false, host: 901, who: [901] }]; L.folk.find(q => q.id === 901).crew = 'zz'; blackbell.band(); blackbell.mates.panel(); blackbell.mates.call({ crew: 'zz', id: 901, name: '', d: 9, n: 0 })"); assert a.js("return !document.getElementById('call').hidden"); check(a, w, 'call'); a.js("blackbell.mates.quiet(); document.getElementById('toast').innerHTML = ''")
    a.screen(*sizes[1]); b.js('blackbell.live.tell({ card: { lv: 21, look: "axe", shield: "", far: 6 } })'); a.wait('blackbell.live.folk.length === 2', 4); together(a, b, 3)
    a.still(); lay = "const S = blackbell.S, p = S.p; S.loot = S.loot.filter(l => l.gold); for (const n of ['피를 머금은 검은 종의 부서진 전투 도끼', '사자 방패']) { const it = { ...blackbell.hero.gear.weapon, n }; S.loot.push({ x: p.x + .5, z: p.z, tx: p.x + .5, tz: p.z, fx: p.x, fz: p.z, r: .3, t: 1, id: Math.random(), it }); }"
    for w, h, phone in sizes:
        a.screen(w, h, phone); time.sleep(.4); a.js(crowd); a.js(lay); a.js("window.R0 ||= blackbell.hero.bag.length; blackbell.hero.bag.length = 0; const it = { ...blackbell.hero.gear.weapon, n: '피를 머금은 검은 종의 부서진 전투 도끼', min: 999, max: 1999 }; blackbell.hero.bag.push(it); blackbell.S.say('take', { it })"); a.wait("!document.getElementById('grab').hidden || document.getElementById('b-atk').classList.contains('take')", 4); a.js("const t = document.getElementById('toast'); t.innerHTML = '<div><span>시험 글</span></div>'"); check(a, w, 'floor')
        if phone:      # 싸우는 동안에는 줍기가 따로 작게 나옴
            a.js("const S = blackbell.S; window.F9 = Object.assign({ ...S.foes[0] }, { id: 9999, big: false, elite: '', st: 'chase', hp: 999, max: 999, dmg: 0, sp: 0, stun: 1e9, x: S.p.x + 3, z: S.p.z }); S.foes.push(F9)"); a.wait("!document.getElementById('grab').hidden", 4); check(a, w, 'fight'); a.js('blackbell.S.foes = blackbell.S.foes.filter(f => f !== F9)')
        a.js("document.getElementById('boss').hidden = false; document.querySelector('#boss b').textContent = '계단지기'"); check(a, w, 'boss'); a.js('blackbell.mates.talk(true)'); check(a, w, 'words'); a.js("blackbell.mates.talk(false); document.getElementById('toast').innerHTML = ''; document.getElementById('boss').hidden = true")
    # 종소리는 동료에게도 보이고, 큰 지도에는 동료의 자리가 나옴
    a.js("blackbell.hero.bell = 1"); a.js('blackbell.S.ring()'); b.wait("blackbell.V.fx.rings.length > 0", 4); time.sleep(.2); b.shot('l-rung'); a.js("document.getElementById(blackbell.arc ? 'mapb' : 'b-map').click()"); a.wait("blackbell.tab === 'map'"); time.sleep(.3); a.shot(f'{"pc" if pc else "l"}-atlas'); assert 'gran1' in a.js("return document.querySelector('#atlas .pins').textContent") or '할머니' in a.js("return document.querySelector('#atlas .pins').textContent"), a.js("return document.querySelector('#atlas .pins').textContent")
    a.close(); b.close(); assert not bad, '\n'.join(map(str, bad))


def desk():
    look(True)


def speed():
    """네 배 느린 휴대폰 흉내: 네 사람이 괴물 여섯과 한데 모여 싸워도 한 장면이 늦지 않음 (다른 셋의 움직임은 꾸며서 1초에 열 번씩 넣음)"""
    a = Phone('dad1'); a.begin(); strong(a, 13); rows = []
    a.d.execute_async_script("const ok = arguments[0], A = blackbell.V.A; A.need(1).then(() => A.need(2)).then(() => A.need(3)).then(() => ok(1), e => ok(String(e)))"); a.cdp('Emulation.setCPUThrottlingRate', {'rate': 4})
    for depth in (1, 4, 8, 10, 12):
        a.js('blackbell.dive({ depth: arguments[0] })', depth); a.wait(f'blackbell.S.depth === {depth} && !!blackbell.live.at', 20); time.sleep(.8)
        a.js("""const L = blackbell.live, S = blackbell.S; clearInterval(window.tm); L.folk = [...L.folk.filter(q => q.id < 900), ...[901, 902, 903].map((id, i) => ({ id, name: '가족' + i, hue: i, lv: 20, look: ['axe', 'mace', 'ember'][i], shield: 'shield1', far: 9, away: false, crew: L.at }))]; blackbell.band();
        let n = 0; for (const f of S.foes) if (!f.elite && n < 6) { f.st = 'chase'; f.x = S.p.x + Math.cos(n) * 2.5; f.z = S.p.z + Math.sin(n) * 2.5; f.max = f.hp = 1e6; n++; } S.p.safe = 60; S.in.atk = true; let k = 0;
        window.tm = setInterval(() => { k++; [901, 902, 903].forEach((id, i) => { const b = k / 10 + i * 2.1; L.hear(id, { n: k, g: S.g, p: [(S.p.x + Math.cos(b) * 2) * 100 | 0, (S.p.z + Math.sin(b) * 2) * 100 | 0, b * 100 | 0, [2, 3, 1][(k / 10 + i | 0) % 3], k % 10 * 6, 60, k / 10 & 1, 300, 400, 10, 10, 0, 0, 0, 240], e: k % 10 ? [] : [['by', 'slam', { x: S.p.x, z: S.p.z, r: 3 }]] }); }); }, 100)"""); time.sleep(.6)
        fps = a.js("const f = []; const t0 = performance.now(); return new Promise(ok => { const go = t => { f.push(t); if (t - t0 < 3000) requestAnimationFrame(go); else ok((f.length - 1) / (t - f[0]) * 1000); }; requestAnimationFrame(go); })")
        rows.append((depth, round(fps), a.js('return [...blackbell.V.pals.values()].filter(w => w.A.root.visible).length')))
        if depth == 1: a.shot('s-four')
        a.js('clearInterval(window.tm); blackbell.town()'); time.sleep(.3)
    a.cdp('Emulation.setCPUThrottlingRate', {'rate': 1}); print('  (층, 1초에 그린 장, 보이는 동료)', rows); a.close(); assert all(f > 40 and n == 3 for _, f, n in rows), rows


PARTS = {f.__name__: f for f in (town, floor, pit, lost, look, desk, speed)}
for part in sys.argv[1:] or PARTS:
    PARTS[part](); print(f'{part} 통과 ({time.time() - started:.0f}초)')
