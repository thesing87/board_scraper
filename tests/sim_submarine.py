"""게임 '심해 잠수정'의 난이도: 저절로 모는 사람 셋(서툰·보통·잘하는)이 처음부터 전설의 보물 넷을 모두 건질 때까지 몇 번 잠수하는지.
진짜 게임(submarine.js)의 규칙을 화면을 그리지 않고 빨리 돌리고, 돈과 키우기는 진짜 서버로. 사람처럼 가까이 보이는 것과 음파에 잡힌 것만 알고 움직임
python tests/sim_submarine.py [서툰|보통|잘하는] [가장 많은 잠수 수]. 셋을 동시에 돌리려면 창을 나눠서"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import tempfile, threading, time, socket, json
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, accounts, submarine
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

WHO = sys.argv[1] if len(sys.argv) > 1 else '보통'
MOST = int(sys.argv[2]) if len(sys.argv) > 2 else 80
# see: 물고기와 보물을 알아보는 거리, wobble: 조종이 흔들리는 정도, spare: 돌아올 때 남겨 두는 산소(초), alert: 사나운 것이 다가올 때 음파를 쓰는 확률, slow: 최고 속도로 가지 못하는 만큼
SKILL = {'서툰': dict(see=17, wobble=.55, spare=15, alert=.35, slow=.80), '보통': dict(see=24, wobble=.28, spare=10, alert=.75, slow=.9), '잘하는': dict(see=32, wobble=.1, spare=6, alert=.97, slow=.97)}[WHO]
PILOT = r"""
const done = arguments[arguments.length - 1], K = arguments[0], G = submarine, {sub, stat} = G, {hypot, atan2, max, min, abs, PI} = Math;
window.requestAnimationFrame = () => 0;                    // 그리지 않음
(async () => {
    const R = await import('/submarine-rules.js'), dist = (a, b) => hypot(a.x - b.x, a.y - b.y, a.z - b.z);
    await G.dive(); let S = G.S; const base = R.SEAS[S.here].base, lim = stat('hull') - base, legend = R.SEAS[S.here].legend, goal = S.loot.find(o => o.k === legend), seen = new Set(), dt = 1 / 30;
    let t = S.clock, target = null, wob = 0, turn = 0, stuck = 0, jam = 0, was = {...sub.p}, ran = 0, way = (Math.random() - .5) * 1.2, hits = 0, air0 = S.air;
    const canLegend = -goal.p.y < lim + 1, far = p => (max(hypot(p.x, p.z), abs(p.y + 5) / .7) + 4) / (stat('engine') * K.slow);      // 떠오르는 빠르기는 앞으로 가는 것의 .7
    const wantLegend = canLegend && !S.me.legends[S.here] && stat('air') > far(goal.p) * 2 + K.spare + 8;
    for (let i = 0; i < 30 * 160; i++) {
        S = G.S; if (S.mode !== 'play') break; t += dt; ran += dt;
        if (i % 6 === 0) {
            const back = far(sub.p) + K.spare, full = S.bag.length >= stat('bag'), over = full ? min(...S.bag.map(b => R.KINDS[b[0]].pay)) : 0, foe = S.bigs.find(b => b.mad > 0 && dist(b.p, sub.p) < 14);
            if (foe && !foe.thought) { foe.thought = true; if (Math.random() < K.alert) G.sonar(); } if (foe === undefined) for (const b of S.bigs) b.thought = false;
            if (ran > 8 && ran % 9 < .25 && !S.bigs.some(b => R.BIGS[b.k].angry && dist(b.p, sub.p) < 30)) G.sonar();      // 가끔 음파로 둘러봄
            if (S.ping < 3) for (const o of S.loot) if (dist(o.p, sub.p) < min(52, S.ping * 24)) seen.add(o);
            const things = [...S.loot, ...S.fish].filter(o => !o.gone && R.KINDS[o.k].pay > over && -o.p.y < lim + 1.5 && (seen.has(o) || dist(o.p, sub.p) < K.see));
            const got = S.bag.some(b => b[0] === legend);
            if (S.air < back || got || full && over >= R.KINDS[Object.keys(R.KINDS).find(k => /^chest/.test(k) && R.KINDS[k].sea === S.here)].pay * .6) target = {home: true, p: {x: 0, y: S.here ? -8 : -4, z: 0}};
            else if (wantLegend && (ran > 6 || S.here)) { const o = things.filter(o => dist(o.p, sub.p) < 9).sort((a, b) => dist(a.p, sub.p) - dist(b.p, sub.p))[0]; target = o || goal; }
            else {
                let best = null, score = 0; for (const o of things) { const d = dist(o.p, sub.p), s = (R.KINDS[o.k].pay - over) / (d / stat('engine') + 1.6) * (S.air > d / stat('engine') + far(o.p) + K.spare ? 1 : 0) * (o === target ? 1.5 : 1); if (s > score) { score = s; best = o; } }
                target = best || {p: {x: Math.sin(way) * 70, y: -min(lim - 2, 60), z: -20 - 110 * min(1, lim / 66)}};
            }
        }
        const p = target.p; let dx = p.x - sub.p.x, dz = p.z - sub.p.z;
        if (Math.random() < K.alert) for (const v of S.sea.vents) { const vx = sub.p.x - v.x, vz = sub.p.z - v.z, q = hypot(vx, vz); if (q < v.r + 6 && sub.p.y > v.y - 2 && sub.p.y < v.y + v.h + 2) { dx += vx / q * 14; dz += vz / q * 14; } }      // 물기둥을 비켜 감
        const flat = hypot(dx, dz); let dy = p.y - sub.p.y;
        const ahead = S.sea.floorAt(sub.p.x + dx / (flat || 1) * 9, sub.p.z + dz / (flat || 1) * 9) + 2.6; if (flat > 10 && sub.p.y + dy * min(1, 9 / flat) < ahead) dy = ahead - sub.p.y + 1;      // 언덕을 넘어감
        if (target.home && flat > 9) dy = max(dy, -2) * 1 + (flat > 30 ? -4 : 0);
        let yaw = atan2(-dx, -dz) - sub.yaw; yaw = ((yaw + PI) % (2 * PI) + 2 * PI) % (2 * PI) - PI;
        if (i % 12 === 0) { wob = (Math.random() - .5) * 2 * K.wobble; if (dist(was, sub.p) < .5 && stuck <= 0) { stuck = 1.2; jam++; } was = {...sub.p}; }
        const h = dy + wob * 3, under = jam % 3 === 0;      // 막히면 옆으로 돌며 넘어가고, 세 번에 한 번은 곧게 물러남 (문 아래처럼 위가 막힌 곳)
        if (stuck > 0) { stuck -= dt; G.touch = under ? {x: 0, y: 1} : {x: .6, y: -.8}; G.pad.up = !under; G.pad.down = false; }
        else { G.touch = {x: max(-1, min(1, -yaw * 1.5 + wob)), y: -max(0, Math.cos(yaw)) * min(1, .3 + flat / 5)}; G.pad.up = h > 1.2; G.pad.down = h < -1.2 && (flat < 10 || -dy > flat * .45); }      // 왼손은 앞으로 가며 돌고, 오른손은 높이를 맞춤 (가까워진 뒤에 내려감)
        const a0 = S.air; G.tick(dt * (K.slow > 1 ? 1 : 1), t); if (a0 - G.S.air > 4) hits++;
    }
    if (G.S.mode === 'play') G.end(false);
    for (let i = 0; i < 100 && JSON.parse(localStorage.getItem('submarine-unsent') || '[]').length; i++) await new Promise(r => setTimeout(r, 20));
    done({secs: Math.round(ran), hits, bag: S.bag.length, want: wantLegend, legend: S.bag.some(b => b[0] === legend)});
})().catch(e => done({error: String(e.stack || e)}));
"""


def shopping(user):
    """번 돈 쓰기: 다음 바다에 필요한 선체를 먼저, 나머지는 싼 것부터. 잠수정은 살 수 있으면 삼"""
    bought = []
    while True:
        s = submarine.state(user); lv, coins, seas = s['levels'], s['coins'], s['seas']
        sea = min(seas - 1, max(i for i in range(4) if submarine.ENTER[i] <= lv['hull']))
        need = submarine.ENTER[seas - 1] if lv['hull'] < submarine.ENTER[seas - 1] else min(8, submarine.ENTER[sea] + 1 if sea else 2)
        can = [(c[lv[k]] * (.45 if k == 'hull' and lv['hull'] < need else {'air': .8, 'engine': 1, 'bag': 1.1, 'hull': 1}[k]), k) for k, c in submarine.COST.items() if lv[k] < len(c) and (k != 'hull' or submarine.HULL_SEA[lv[k] + 1] < seas)]
        if 'manta' not in s['subs'] and seas > 1 and WHO != '서툰': can.append((submarine.SUBS['manta'][0] * 1.2, 'manta'))
        if not can: return bought
        k = min(can)[1]; price = submarine.SUBS['manta'][0] if k == 'manta' else submarine.COST[k][lv[k]]
        if coins < price: return bought
        submarine.choose(user, k) if k == 'manta' else submarine.upgrade(user, k, lv[k]); bought.append(k)


if __name__ == '__main__':
    storage.init_db()
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        port = s.getsockname()[1]
    base = f'http://127.0.0.1:{port}'
    threading.Thread(target=web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer).serve_forever, daemon=True).start()
    o = Options()
    for a in ['--headless=new', '--window-size=390,844', '--mute-audio', '--use-angle=d3d11', '--enable-gpu', '--ignore-gpu-blocklist', '--disable-direct-composition']:
        o.add_argument(a)
    d = Chrome(options=o); d.set_script_timeout(120)
    me = accounts.user_for_token(common.member_login(d, base, 'namu1', ['yeye', 'games']))['id']
    began, total, opened = time.time(), 0, {}
    d.get(base + '/games/submarine/')
    for n in range(1, MOST + 1):
        s = submarine.state(me); here = max(i for i in range(s['seas']) if submarine.ENTER[i] <= s['levels']['hull'])
        end = time.time() + 30
        while time.time() < end and not d.execute_script("return !!window.submarine && !!submarine.S.sea && submarine.S.online"): time.sleep(.05)
        d.execute_async_script("const done = arguments[1]; submarine.refresh().then(() => submarine.look(arguments[0])).then(() => done())", here)
        r = d.execute_async_script(PILOT, SKILL)
        assert not r.get('error'), r
        after = submarine.state(me); total += r['secs'] + 12
        with storage._db() as c:
            row = c.execute('SELECT pay, depth, safe, legend FROM submarine_dives WHERE user_id = ? ORDER BY id DESC LIMIT 1', (me,)).fetchone()
        bought = shopping(me)
        print(f"{n:3d} {submarine.SEAS[here]:<7} {r['secs']:4d}초 {'돌아옴' if row['safe'] else '구조됨'} 다침 {r['hits']} 짐 {r['bag']:2d} 값 {row['pay']:6d} 깊이 {row['depth']:5d} {'★' if row['legend'] else ' '} {'산 것 ' + ', '.join(bought) if bought else ''}  {after['levels']}", flush=True)
        for i, won in enumerate(after['legends']):
            if won and i not in opened: opened[i] = (n, round(total / 60))
        if all(after['legends']): break
    print(f'{WHO}: 바다마다 보물을 건진 잠수', {submarine.SEAS[i]: f'{a}번째 (놀이 {b}분)' for i, (a, b) in opened.items()}, '· 시험에 걸린 시간', round(time.time() - began), '초')
    d.quit(); os._exit(0 if len(opened) else 1)
