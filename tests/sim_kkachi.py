"""게임 '까치네 과일청'의 규칙(app/static/kkachi-sim.js)만 빠르게 돌려 보는 시험. 저절로 담는 사람이 여러 병을 담음
(크롬 하나에서 일꾼 여섯이 나눠 돌려 30초쯤, 씨앗을 정해 두어 돌릴 때마다 같은 결과)
 - 어떤 병도 끝없이 이어지지 않고, 과일이 병을 뚫거나 서로 파고들지 않고, 가만히 둔 더미는 떨지 않음
 - 난이도: 아무 데나 떨어뜨리면 금세 차고, 생각하며 담으면 점수가 두 배를 넘고, 흔들기를 쓰면 더 오르고, 수박은 가끔 나옴
 - 화면이 센 점수와 서버(app/kkachi.py)가 다시 셈한 점수가 늘 같음 (제대로 담은 병을 서버가 깎지 않음)
 - 씨앗과 떨어뜨린 자리가 같으면 결과가 같고, 담았다가(pack) 되살려도(unpack) 그대로
규칙을 고칠 때는 python tests/sim_kkachi.py show 로 병마다 자세한 결과를 봄. rules 를 붙이면 규칙 하나씩만 몇 초 만에 봄"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import APP_DIR
import tempfile, time
from collections import Counter
from statistics import median
os.environ.setdefault('OUTPUT_DIR', tempfile.mkdtemp())
import kkachi
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

SHOW, QUICK = 'show' in sys.argv, 'rules' in sys.argv
RULES = open(os.path.join(APP_DIR, 'static', 'kkachi-sim.js'), encoding='utf-8').read()
WORKER = r"""
function rng(n) { let a = n >>> 0; return () => { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
/* 사람 흉내: 같은 과일에 닿는 자리 > 한 단계 큰 것 옆 > 낮은 자리. slip은 손이 빗나가는 정도 */
function choose(rnd, slip) {
    const l = G.now;
    let best = -1e9, at = W / 2;
    for (let i = 0; i <= 40; i++) {
        const x = inside(i / 40 * W, l), { y, on } = landing(x, l);
        let v = y / H * 40 + rnd() * 2 - x / W * (l >= 3 ? 7 : -5);
        if (on) v += on.l === l ? 60 : on.l === l + 1 ? 12 : on.l < l ? -9 * (l - on.l) : Math.max(0, 5 - (on.l - l));
        if (y - FRUIT[l].r < 30 && !(on && on.l === l)) v -= 80;
        if (v > best) { best = v; at = x; }
    }
    return at + (rnd() - .5) * 2 * slip;
}
/* 다섯 자리에 미리 떨어뜨려 보고 고름 */
function ponder(rnd) {
    const l = G.now, spots = [], pick = [];
    for (let i = 0; i <= 24; i++) {
        const x = inside(i / 24 * W, l), { y, on } = landing(x, l);
        let v = y / H * 40 + rnd() * 3;
        if (on) v += on.l === l ? 60 : on.l === l + 1 ? 14 : on.l < l ? -9 * (l - on.l) : 0;
        if (y - FRUIT[l].r < 20 && !(on && on.l === l)) v -= 60;
        spots.push([v, x]);
    }
    for (const [, x] of spots.sort((a, b) => b[0] - a[0])) { if (pick.every(p => Math.abs(p - x) > 22)) pick.push(x); if (pick.length === 5) break; }
    const G0 = JSON.stringify(G), f0 = fs.map(f => ({ ...f })), back = () => { Object.assign(G, JSON.parse(G0)); fs = f0.map(f => ({ ...f })); cs.length = 0; pairs.clear(); };
    let best = -1e9, at = pick[0];
    for (const x of pick) {
        back();
        const s0 = G.score;
        drop(x);
        for (let k = 0; k < 44; k++) step();
        let v = (G.score - s0) * 1.6 - fs.length * 3 - (G.mode === 'play' ? 0 : 500);
        for (const f of fs) v -= Math.max(0, 200 - (f.y - f.r)) * .05 * (f.R / 40);
        for (const c of cs) if (c.a && c.s < 6) { const g = Math.abs(c.a.l - c.b.l); v += g === 1 ? 1.5 + Math.min(c.a.l, c.b.l) * .5 : g > 3 ? -1 : 0; }
        if (v > best) { best = v; at = x; }
    }
    back();
    return at;
}
const put = list => { reset(1); for (const [l, x, y, a = 0] of list) Object.assign(add(l, x, y), { a, t: 1 }); };
const until = (done, sec = 20) => { let n = 0; while (!done() && n++ < sec * 60) step(); return n / 60; };
const run = {
    game({ seed, kind, slip, gap, shakes }) {
        reset(seed);
        const rnd = rng(seed * 31 + 7);
        let out = 0, sink = 0, most = 0, hold = 0, n = 0, won = 0;
        for (; n < 60 * 60 * 40 && G.mode === 'play'; n++) {
            hold += DT;
            if (G.wait <= 0 && hold > gap) { drop(kind === 'any' ? rnd() * W : kind === 'deep' ? ponder(rnd) + (rnd() - .5) * 2 * slip : choose(rnd, slip)); hold = 0; }
            if (shakes && G.danger > 1 && G.shakes) shake();
            step();
            won += events.filter(e => e.e === 'earn').length;
            most = Math.max(most, fs.length);
            for (const f of fs) {
                if (!isFinite(f.x + f.y + f.vx + f.vy + f.w)) throw new Error('이상한 값');
                if (f.t > .5) out = Math.max(out, f.r - f.x, f.x + f.r - W, f.y + f.r - H);
            }
            if (n % 30 === 0) for (const c of cs) if (c.a && c.a.r === c.a.R && c.b.r === c.b.R && c.a.t > .5 && c.b.t > .5) sink = Math.max(sink, -c.s);
        }
        return { over: G.mode === 'over', t: Math.round(G.t), out, sink, most, left: fs.length, merges: G.merges, won, shaken: SHAKES + won - G.shakes, result: result() };
    },
    /* 쏟아부은 더미를 8초 둔 뒤 2초 동안 움직인 거리 */
    calm({ seed }) {
        reset(seed);
        const rnd = rng(seed), tick = n => { for (let k = 0; k < n; k++) { for (const f of fs) f.o = 0; step(); } };
        for (let i = 0; i < 34; i++) { G.now = rnd() * 9 | 0; G.wait = 0; drop(rnd() * W); tick(24); }
        tick(480);
        const p = new Map(fs.map(f => [f.id, [f.x, f.y]]));
        tick(120);
        return { n: fs.length, path: Math.max(...fs.map(f => p.has(f.id) ? Math.hypot(f.x - p.get(f.id)[0], f.y - p.get(f.id)[1]) : 0)) };
    },
    /* 같은 씨앗은 같은 결과. 담았다가 되살리면 그대로이고, 이어 담아도 끝까지 감 */
    same({ seed }) {
        const play = () => { reset(seed); const rnd = rng(seed); for (let n = 0; n < 60 * 60; n++) { if (G.wait <= 0) drop(choose(rnd, 8)); step(); } return JSON.stringify(pack()); };
        const a = play(), b = play(), d = JSON.parse(b), ok = unpack(d), c = JSON.stringify(pack());
        const old = { ...d }; delete old.gauge;     // 게이지가 생기기 전에 담던 병
        const past = unpack(old) && G.gauge === 0;
        const odd = [null, {}, { ...d, gauge: 'x' }, { ...d, v: 2 }, { ...d, now: 9 }, { ...d, next: 'x' }, { ...d, made: [1] }, { ...d, score: undefined }, { ...d, f: null }, { ...d, f: [[1, 2, 3]] }, { ...d, f: [[99, 9, 9, 0, 0, 0, 0, 0]] }, { ...d, f: [[1, 9999, 9, 0, 0, 0, 0, 0]] }, { ...d, f: Array(121).fill(d.f[0]) }].filter(x => fits(x));
        return { same: a === b, ok, back: b === c, past, size: b.length, odd: odd.length };
    },
    rules() {
        const out = {};
        /* 앵두 둘 → 블루베리 1점. 물고 있던 것과 다음 것이 차례로 넘어감 */
        reset(5); G.now = 0; G.next = 0;
        drop(100); const early = drop(100); until(() => G.wait <= 0); drop(100);     // early: 다음 과일을 물기 전이라 안 떨어짐
        until(() => G.merges === 1);
        out.pair = [G.score, G.made[1], fs.length, fs[0].l, !!early, G.drops];
        /* 크기 차례로 놓인 병에 앵두 하나: 열 번 이어져 수박 */
        put(CHAIN); G.now = 0; until(() => false, 1); const before = G.merges; drop(226); until(() => fs.some(f => f.l === TOP) || G.mode !== 'play');
        out.chain = [before, G.merges, G.long, G.score, G.bonus, G.made.slice(1).join()];
        /* 게이지: 열 번 이어지면 0+1+…+9 = 45칸. 스무 칸에 흔들기 하나를 받아 셋이 되고, 셋이면 가득 찬 채로 기다렸다가 하나를 쓰면 바로 채워 줌 */
        out.gauge = [G.shakes, G.gauge]; shake(); out.gauge.push(G.shakes); step(); out.gauge.push(G.shakes, G.gauge, events.filter(e => e.e === 'earn').length);
        /* 흔든 뒤 2.5초 동안은 합쳐져도 차지 않음 */
        put(CHAIN); G.now = 0; until(() => false, 1); G.stir = G.t + 99; drop(226); until(() => fs.some(f => f.l === TOP) || G.mode !== 'play');
        out.stir = [G.merges, G.shakes, G.gauge];
        /* 수박 둘이 만나면 화채: 병에서 사라지고 100점 */
        put([[TOP, 105, H - 97], [TOP, 296, H - 97]]); until(() => G.punch, 3);
        out.punch = [G.punch, G.score, fs.length];
        /* 넘친 채 3초면 끝. 잠깐 넘친 것은 괜찮고, 담았다가 되살려도 넘친 시간이 이어짐 */
        for (let k = 1; k < 20 && !(out.over < 3); k++) {     // 넘친 뒤 저절로 내려앉는 병도 있으니 몇 병 해 봄
            reset(k); const rnd = rng(k);
            until(() => { if (G.wait <= 0) drop(rnd() * W); return G.danger > 1.5; }, 300);
            unpack(pack()); out.keep = Math.max(...fs.map(f => f.o)); out.over = until(() => G.mode === 'over', 4);
        }
        /* 흔들기 두 번. 흔드는 동안 과일이 병 밖으로 나가지 않음 */
        put(CHAIN); const shook = [shake(), shake()]; until(() => G.shake <= 0); shook.push(shake()); until(() => G.shake <= 0); shook.push(shake()); until(() => false, 2);
        out.shake = [shook, G.shakes, fs.every(f => f.x > 0 && f.x < W && f.y < H)];
        /* 안내선이 가리킨 자리에 처음 닿음 */
        out.aim = 0;
        for (let i = 0; i <= 20; i++) { put(CHAIN); until(() => false, .5); G.now = i % 5; const l = G.now, x = inside(i / 20 * W, l), at = landing(x, l).y, f = drop(x); until(() => events.some(e => (e.a === f || e.b === f)), 3); out.aim = Math.max(out.aim, Math.abs(f.y - at)); }
        /* 결과: 넘친 과일은 병 그림에서 빼고 가장 큰 과일은 병에 있는 것까지 */
        put([[7, 100, 400, 9], [3, 200, 10]]); const r = result(); out.result = [r.big, r.jar.length, r.jar[0][0], Math.abs(r.jar[0][3]) < 6.3];
        return out;
    },
};
onmessage = ({ data }) => { try { postMessage({ ...data, ...run[data.do](data) }); } catch (e) { postMessage({ ...data, err: e.stack }); } };
"""
# 앵두 하나로 수박까지 이어지게 놓은 병 [종류, x, y, 각도]
CHAIN = [[9, 83, 437, -.35], [8, 193.2, 328.2, 3.07], [7, 226.4, 458, -.91], [6, 341.6, 465, 3.59], [5, 354.5, 366.9, -1.77], [4, 362, 283.7, -.05], [3, 296.4, 315.6, -1.54], [2, 303.4, 258, 2.15], [1, 257.7, 262.6, -1.95], [0, 226.1, 247.6, -3.06]]
DRIVE = """
const [source, jobs, done] = arguments, url = URL.createObjectURL(new Blob([source])), out = [];
let i = 0;
for (let k = 0; k < Math.min(6, jobs.length); k++) {
    const w = new Worker(url), next = () => { if (i < jobs.length) w.postMessage(jobs[i++]); };
    const got = r => { out.push(r); next(); if (out.length === jobs.length) done(out); };
    w.onmessage = e => got(e.data);
    w.onerror = e => got({ err: e.message + ' ' + e.lineno });
    next();
}"""
# 담는 사람: 손이 빗나가는 정도(slip), 떨어뜨리는 사이(gap 초), 위험할 때 병을 흔드는지, 몇 병
KINDS = {'any': ('아무 데나', dict(slip=0, gap=.7), 8), 'clumsy': ('서툰 손', dict(slip=26, gap=1.1), 8), 'plain': ('보통 손', dict(slip=9, gap=1.3), 10),
         'shaker': ('보통 손과 흔들기', dict(slip=9, gap=1.3, shakes=True), 10), 'deep': ('꼼꼼한 손', dict(slip=4, gap=1.0), 5)}

jobs = [dict(do='game', kind=k, seed=1000 + i, **how) for k, (_, how, n) in KINDS.items() for i in range(n)]
jobs.sort(key=lambda j: j['kind'] != 'deep')      # 오래 걸리는 것부터
jobs += [dict(do='calm', seed=i) for i in range(4)] + [dict(do='same', seed=i) for i in range(2)] + [dict(do='rules')]
if QUICK:
    jobs = jobs[-1:]
o = Options()
for a in ['--headless=new', '--disable-gpu', '--window-size=300,200']:
    o.add_argument(a)
d = Chrome(options=o)
try:
    d.set_script_timeout(170)
    started = time.time()
    out = d.execute_async_script(DRIVE, RULES + WORKER + f'const CHAIN = {CHAIN};', jobs)
    took = time.time() - started
finally:
    d.quit()
bad = [r for r in out if r.get('err')]
assert not bad, bad[0]

# 1) 규칙 하나씩
r = next(r for r in out if r['do'] == 'rules')
assert r['pair'] == [1, 1, 1, 1, False, 2], r['pair']
assert r['chain'] == [0, 10, 10, 445, 225, ','.join(['1'] * 10)], r['chain']      # 1+3+6+…+55 = 220점, 이어진 덤 0+5+…+45 = 225점
assert r['gauge'] == [3, 20, 2, 3, 0, 1], r['gauge']
assert r['stir'] == [10, 2, 0], r['stir']
assert r['punch'] == [1, 100, 0], r['punch']
assert 1.4 < r['keep'] < 1.7 and 1.3 < r['over'] < 1.6, (r['keep'], r['over'])
assert r['shake'] == [[True, False, True, False], 0, True], r['shake']
assert r['aim'] < 10, r['aim']      # 닿은 걸음(1/60초)이 끝난 뒤의 자리라 조금 미끄러져 있음
assert r['result'] == [7, 1, 7, True], r['result']
if QUICK:
    print(f'OK sim_kkachi 규칙만 ({took:.0f}초)')
    sys.exit()

# 2) 모든 병이 끝나고, 과일이 유리 두께(9)보다 밖으로 밀리거나 서로 깊이 파고들지 않음 (합쳐져 커지는 순간 잠깐 밀림)
games = [r for r in out if r['do'] == 'game']
assert all(r['over'] for r in games), [r for r in games if not r['over']][:1]
assert max(r['out'] for r in games) < 9 and max(r['sink'] for r in games) < 9, (max(r['out'] for r in games), max(r['sink'] for r in games))
assert max(r['most'] for r in games) <= 90      # 서버가 받는 병 속 과일 수 (kkachi.MAX_JAR)
calm = [r for r in out if r['do'] == 'calm']
assert max(r['path'] for r in calm) < .5, calm

# 3) 서버가 다시 셈한 점수와 병 속 과일이 화면이 보낸 그대로
for r in games:
    sent, got = r['result'], kkachi.tally(r['result'])
    assert (got['score'], got['big'], got['merges'], got['chain'], got['drops'], got['secs']) == (sent['score'], sent['big'], r['merges'], sent['long'], sent['drops'], sent['secs']), (got, sent)
    assert kkachi._jar(sent['jar']) == sent['jar'] and 0 < len(sent['jar']) < r['left'], (len(sent['jar']), r['left'])

# 4) 난이도
mid = {}
for k, (name, _, n) in KINDS.items():
    rs = sorted((r for r in games if r['kind'] == k), key=lambda r: r['result']['score'])
    scores = [r['result']['score'] for r in rs]
    mid[k] = median(scores)
    big = Counter(kkachi.FRUITS[r['result']['big']] for r in rs)
    print(f"{name}: 점수 가운데 {mid[k]:.0f} ({scores[0]}~{scores[-1]}) · {median(r['t'] for r in rs) / 60:.1f}분 · {median(r['result']['drops'] for r in rs):.0f}알 · 수박 {sum(r['result']['made'][10] > 0 for r in rs)}/{n} · 가장 큰 과일 {dict(big.most_common(3))}")
    if k == 'shaker':
        print(f"   게이지로 받은 흔들기 평균 {sum(r['won'] for r in rs) / n:.1f}번 ({min(r['won'] for r in rs)}~{max(r['won'] for r in rs)})")
        assert all(r['won'] <= 20 for r in rs) and median(r['won'] for r in rs) >= 1, [r['won'] for r in rs]
    if SHOW:
        for r in rs:
            print('  ', r['result']['score'], '점 ·', r['t'], '초 ·', r['result']['drops'], '알 · 가장 길게', r['result']['long'], '· 흔들기', r['shaken'], '(받은 것', r['won'], ')', '·', r['result']['made'][1:])
assert mid['any'] * 2 < min(mid['clumsy'], mid['plain'], mid['deep']) and 2000 < mid['plain'] < mid['shaker'] < 6000, mid
melon = sum(r['result']['made'][10] > 0 for r in games if r['kind'] in ('plain', 'shaker', 'deep'))
assert 1 <= melon <= 12, melon      # 스물다섯 병 가운데

# 5) 담았다가 되살리기
for r in (r for r in out if r['do'] == 'same'):
    assert r['same'] and r['ok'] and r['back'] and r['past'] and r['odd'] == 0 and r['size'] < 4000, r
print(f'OK sim_kkachi ({took:.0f}초, 수박 {melon}/25)')
