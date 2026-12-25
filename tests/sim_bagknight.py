"""게임 '배낭 기사'의 규칙(bagknight-rules.js·bagknight-bag.js·bagknight-play.js·bagknight-skill.js·bagknight-arms.js·bagknight-map.js)만 화면 없이 빠르게 돌려 보는 시험. 저절로 피하고 가방을 꾸리는 사람이 여러 모험을 떠남
(크롬 하나에서 일꾼 여덟이 나눠 돌려 40초쯤, 씨앗을 정해 두어 돌릴 때마다 같은 결과)
 - 어떤 모험도 끝없이 이어지지 않고, 방마다 문이 열리고, 지도에서 이어진 길로만 가고, 가방 속 물건은 겹치거나 밖으로 나가지 않음
 - 난이도: 처음에는 잘해도 끝까지 가기 어렵고, 마을을 고칠수록 멀리 감. 잘 피하면 서툰 쪽보다 훨씬 멀리 가고, 서툴러도 마을을 다 고치면 용을 만남
 - 쌓이는 재미: 마을이 무너진 처음부터 시작해 모은 보석으로 고쳐 가면 몇 판째에 처음 이기는지
 - 화면이 센 점수·보석과 서버(app/bagknight.py)가 받는 점수·보석이 늘 같음 (제대로 한 모험을 서버가 깎지 않음)
규칙을 고칠 때는 python tests/sim_bagknight.py show 로 자세한 결과를 봄"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import APP_DIR
import json, tempfile, time
from collections import Counter
from statistics import median
os.environ.setdefault('OUTPUT_DIR', tempfile.mkdtemp())
import bagknight
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

SHOW = 'show' in sys.argv
read = lambda name: open(os.path.join(APP_DIR, 'static', name), encoding='utf-8').read()
STAGE = r"""
/* 화면·소리 대신 */
const fake = new Proxy(function () {}, { get: (t, k) => k === Symbol.toPrimitive ? () => 0 : fake, apply: () => fake, set: () => true });
const $ = () => fake, SFX = fake, fx = fake, hud = fake, stage = fake, img = () => '', stars = () => '', fill = () => {}, finger = true, INK = '', TAU = Math.PI * 2, WALL = 52;
const clamp = (v, a, b) => v < a ? a : v > b ? b : v, lerp = (a, b, t) => a + (b - a) * t;
let VW = 390, VH = 844, unit = 1, wide = false, live = true, RS = 1, clock = 0, last = null, saves = 0;
const rnd = (a = 1, b) => b === undefined ? Math.random() * a : a + Math.random() * (b - a), pickOne = l => l[Math.floor(Math.random() * l.length)];
const shuffle = l => { l = [...l]; for (let i = l.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [l[i], l[j]] = [l[j], l[i]]; } return l; };
const toast = () => {}, tune = () => {}, hint = () => {}, beep = () => {}, buzz = () => {}, fadeTo = f => f(), roomPic = () => [], wantRoom = () => {}, bakeRoom = () => ({ bg: null, lamps: [] }), busy = () => pack.open || !!asked;
const keep = () => { saves++; play.data(); }, ended = (win, r, place) => { last = r; };
let later = [], asked = null;      // asked: 지금 떠 있는 카드에서 할 일
const num = String;
const held = {};
const setTimeout = f => later.push(f);
"""
BOT = r"""
pack.lay = pack.fit = () => {};
/* 사람 흉내. wit(0~1)은 위험을 알아채는 정도: 반의 반 초마다 알아챘는지 새로 정함 */
let casts = 0, wit = .78, awake = true, tick = 0, was = [0, 0], around = 0;
function think() {
    const h = play.hero, a = play.a;
    let ax = 0, ay = 0, jump = false;
    if (++tick % 15 === 0) awake = Math.random() < wit;
    if (awake) {
        const off = (dx, dy, w) => { const l = Math.hypot(dx, dy) || 1; ax += dx / l * w; ay += dy / l * w; };
        const aside = (an, dx, dy, w) => { const p = Math.sign(-Math.sin(an) * dx + Math.cos(an) * dy) || 1; ax += -Math.sin(an) * p * w; ay += Math.cos(an) * p * w; };
        for (const s of play.shots) if (!s.me) {
            const dx = h.x - s.x, dy = h.y - 13 - s.y, l = Math.hypot(dx, dy), V = Math.hypot(s.vx, s.vy), miss = Math.abs(dx * s.vy - dy * s.vx) / V;
            if (l < 56 && dx * s.vx + dy * s.vy > 0 && miss < 16) { aside(Math.atan2(s.vy, s.vx), dx, dy, 1.5); if (l < 20) jump = true; }
        }
        for (const m of play.mark) if ((m.k === 'fall' || m.k === 'spike') && !m.did) { const dx = h.x - m.x, dy = (h.y - m.y) * 1.3; if (Math.hypot(dx, dy) < m.r + 10) { off(dx, dy, 3); if (m.t < .42) jump = true; } }
        for (const e of play.foes) {
            const dx = h.x - e.x, dy = h.y - e.y, l = Math.hypot(dx, dy) || 1, st = e.st;
            if (e.k === 'dragon') {
                if (['up', 'air', 'fall'].includes(st) && l < 78) { off(dx, dy, 3); if (st === 'air' && e.t < .35) jump = true; }
                if ((st === 'aim' || st === 'breath') && l > 90) { ax += (Math.sign(dx) || 1) * 1.5; ay -= 1; }
            } else if (e.k === 'king') { if (st === 'fly' && Math.hypot(h.x - e.tx, h.y - e.ty) < 68) { off(h.x - e.tx, h.y - e.ty, 3); if (e.t < .3) jump = true; } }
            else if (e.k === 'golem') {
                if (st === 'raise' || st === 'aim' || st === 'dash') { if (l < 260) aside(e.an ?? 0, dx, dy, 2.5); if (st === 'raise' && l < 66) off(dx, dy, 2); if (st === 'dash' && l < 80) jump = true; }
            } else if (e.k === 'goblin' || e.k === 'beetle') { if ((st === 'set' || st === 'run') && l < (e.k === 'goblin' ? 130 : 210)) { aside(e.an, dx, dy, 2); if (st === 'run' && l < 50) jump = true; } }
            else if (e.k === 'bones' && st === 'set' && l < 70 * e.zoom) { off(dx, dy, 3); if (e.t < .2) jump = true; }
            else if (e.k === 'slime' && (st === 'set' || st === 'fly') && l < 60) off(dx, dy, 1.5);
            if (play.gap(e, h.x, h.y) < 14 && st !== 'dizzy' && st !== 'rest') off(dx, dy, 2);
        }
    }
    if (!ax && !ay) {
        if (play.ph === 'event') { ax = play.obs[0].x - h.x; ay = play.obs[0].y - h.y; }
        else {
            const e = play.near(h.x, h.y, 999)[0];
            if (e) {
                const R = Math.max(...play.arms.map(a => ['slash', 'spin', 'thrust', 'slam', 'orbit'].includes(a.do) ? a.r : 0)) || 120, G = play.gap(e, h.x, h.y), dx = e.x - h.x, dy = e.y - h.y;
                if (G > R - 8) { ax = dx; ay = dy; } else if (G < R - 20 && wit > .5) { ax = -dx; ay = -dy; }
            }
        }
    }
    const m = 26;
    if (h.x < a.x + m && ax < 0 || h.x > a.x + a.w - m && ax > 0) ay += ay >= 0 ? 1 : -1;
    if (around > 0) { around--; ax += ay || 1; } else if ((ax || ay) && Math.hypot(h.x - was[0], h.y - was[1]) < .15) around = 25;      // 기둥에 막히면 옆으로 돌아감
    was = [h.x, h.y];
    const l = Math.hypot(ax, ay);
    play.stick = l > .01 ? { ox: 0, oy: 0, x: ax / l * 60, y: ay / l * 60, id: 1 } : null;
    if (jump) play.dash();
    /* 필살기: 대장이거나 셋이 모였을 때. 서툰 쪽은 가끔 잊음 */
    if (h.fury >= 1 && !h.ult && tick % 20 === 0 && Math.random() < wit && (play.plan.boss ? play.foes.some(e => e.boss && e.st !== 'in' && e.z < 9 && play.gap(e, h.x, h.y) < 60) : play.near(h.x, h.y, ULT[play.who].r + 20).length > 1)) { play.skill(); casts++; }
}
/* 유물: 서툰 쪽은 아무거나, 잘하는 쪽은 저마다 쳐주는 만큼 */
const LIKE = { feather: 3, crown: 2.6, belt: 1.5, bell: 2, cloak: 2, compass: 2.4 };
const gift = l => {
    if (l.length !== 3 || new Set(l).size !== 3 || l.some(k => play.has(k))) throw Error('유물 셋이 이상함 ' + l);
    const k = wit < .5 ? pickOne(l) : [...l].sort((p, q) => (LIKE[q] + Math.random()) - (LIKE[p] + Math.random()))[0];
    later.push(() => play.bless(k));
};
/* 갈림길: 잘하는 쪽은 다친 정도와 가진 보석을 보고, 서툰 쪽은 아무 데나 */
const met = {}, tried = new Set();
const chartcard = ({ rows, step, ways, region }) => {
    const h = play.hero, row = rows[step], hurt = h.max - h.hp;
    if (!ways.length || ways.some(i => !row[i])) throw Error('갈 길이 이상함 ' + JSON.stringify([rows, step, ways]));
    if (rows.length !== 4 || rows[3][0] !== 'boss') throw Error('지도가 이상함 ' + rows);
    const want = k => ({ arm: 3, rune: 3, gear: 2.4, gem: 1.4, elite: hurt < 3 ? 4 : 1, forge: 3.6, spring: hurt > 2 ? 5 : 2.2, shop: play.gem > COSTS.ware[region] * play.deep.gem * 2 ? 3.8 : 1 }[k] || 0) + Math.random();
    const i = wit < .5 ? pickOne(ways) : [...ways].sort((p, q) => want(row[q]) - want(row[p]))[0];
    met[row[i]] = (met[row[i]] || 0) + 1;
    asked = () => play.go(i);
};
const shopcard = stock => { const l = stock.map((q, i) => [q, i]).filter(([q, i]) => !q[3] && play.gem >= q[2] && !tried.has(play.n + '/' + i) && (q[0] !== 'star' || play.dull().length)), at = l.length ? pickOne(l) : null; if (at) tried.add(play.n + '/' + at[1]); asked = () => at ? play.buy(at[1]) : play.pass(); };
const forgecard = l => { const best = [...l].sort((p, q) => (THING[q.k].hit ? THING[q.k].hit / THING[q.k].cd : 3) - (THING[p.k].hit ? THING[p.k].hit / THING[p.k].cd : 3))[0], o = wit < .5 && l.length ? pickOne(l) : best; asked = () => o ? play.temper(o.id) : play.pass(); };
const springcard = () => { const h = play.hero; asked = () => play.drink(h.max - h.hp > 2 ? 'full' : 'more'); };
const WORTH = { rang: 3.6, book: 3.4 };      // 피해만으로 셈하기 어려운 무기
/* 전리품을 둘까지: 힘이 되는 것과 합쳐지는 자리를 고르고, 넣을 때마다 합쳐서 빈칸을 다시 씀. 서툰 쪽은 아무거나 넣고 끝에 한 번 합침 */
function pick() {
    const kind = o => THING[o.k];
    for (let g = 0; g < pack.picks; g++) {
        const l = pack.items.filter(o => !o.own);
        if (!l.length) break;
        if (wit < .5) { const o = pickOne(l), q = pack.room(o); if (q) pack.take(o, ...q); continue; }
        let best = null;
        const arms = pack.mine().filter(o => kind(o).hit).length;
        for (const o of l) for (const r of [0, 1]) {
            const was = o.r;
            o.r = r;
            for (let y = 0; y < pack.rows; y++) for (let x = 0; x < pack.cols; x++) if (pack.fits(o, x, y)) {
                const X = o.x, Y = o.y;
                Object.assign(o, { x, y, own: true });
                const T = kind(o), by = pack.next(o), twin = by.some(p => p.k === o.k && p.s === o.s && o.s < 2);
                let v = T.hit ? (WORTH[o.k] || T.hit / T.cd / 4) * STAR[o.s] - (arms > 3 ? 3 : 0) : T.aura ? by.filter(p => kind(p).hit).length * 2.5 - 1 : { shield: 3.5, ruby: 3.2, potion: pack.all('potion').length > 1 ? 1 : 3.4, boots: 1.6, glove: 1 + arms * .7, glass: 1 + arms * .6, clover: 1 }[o.k];
                if (twin) v += 4;
                if (MIX.some(m => m[0] === o.k && by.some(p => p.k === m[1]) || m[1] === o.k && by.some(p => p.k === m[0]))) v += 5;
                v += Math.random() * .3;
                Object.assign(o, { x: X, y: Y, own: false });
                if (!best || v > best.v) best = { v, o, x, y, r };
            }
            o.r = was;
        }
        if (!best) break;
        best.o.r = best.r;
        if (!pack.take(best.o, best.x, best.y)) throw Error('넣지 못함 ' + pack.took());
        pack.merge();
    }
    /* 겹치거나 밖으로 나간 것이 없어야 함 */
    for (const o of pack.mine()) if (!pack.fits(o, o.x, o.y)) throw Error('가방이 겹침 ' + JSON.stringify(pack.dump()));
    pack.merge();
    if (pack.took() > pack.picks) throw Error('너무 많이 가져감 ' + pack.took());
    pack.go();
}
/* 한 모험. resume이면 방마다 저장한 것을 되살려 이어서 함 */
function trip(o, seed) {
    Math.random = rng(seed);
    wit = o.wit;
    last = null;
    casts = 0;
    asked = null;
    tried.clear();
    for (const k in met) delete met[k];
    let s = 0;
    const lost = [];
    play.start(play.fresh(o.who, o.depth, o.home, o.castle), o.home, o.castle);
    while (!last && s < 60 * 1500) {
        if (later.length) { const l = later; later = []; for (const f of l) f(); }
        if (asked) { const f = asked; asked = null; f(); if (play.gem < 0) throw Error('보석보다 많이 씀'); continue; }
        if (pack.open) { pick(); if (o.resume) play.start(JSON.parse(JSON.stringify(play.data())), o.home, o.castle); continue; }
        const hp = play.hero.hp;
        think();
        play.step(1 / 60);
        if (play.hero.hp < hp) lost.push(play.n);
        s++;
    }
    later = [];
    if (!last) return { stuck: JSON.stringify([play.n, play.ph, play.wave, play.prize, play.foes.map(e => [e.k, e.st, e.x | 0, e.y | 0, e.hp | 0])]) };
    return { ...last, n: play.n, hp: play.hero.hp, real: Math.round(s / 60), score: scoreOf(last), lost, casts, relics: play.relics.join('+'), met: { ...met }, bag: play.arms.map(a => a.k).join('+') };
}
/* 처음부터 마을을 고쳐 가며 여러 모험: 싼 것부터 */
function career(o, seed) {
    const home = { smith: 0, herb: 0, pack: 0 }, l = [];
    let gems = 0, sum = 0, beaten = 0;
    for (let i = 0; i < o.trips; i++) {
        const r = trip({ ...o, home: { ...home }, castle: 0, who: 'boy', depth: 1 }, seed + i * 101);
        l.push(r);
        if (r.stuck) break;
        gems += r.gems;
        for (;;) { const k = Object.keys(home).sort((a, b) => home[a] - home[b])[0]; if (home[k] >= COST.length || gems < COST[home[k]]) break; gems -= COST[home[k]++]; }
        r.home = Object.values(home).join('');
        if (r.win && o.stop) break;
    }
    return l;
}
onmessage = ({ data }) => { try { postMessage(data.trips ? career(data, data.seed) : [trip(data, data.seed)]); } catch (e) { postMessage([{ stuck: String(e.stack || e).slice(0, 900) }]); } };
"""
RUN = r"""
const [src, jobs] = arguments, done = arguments[arguments.length - 1], url = URL.createObjectURL(new Blob([src])), out = [];
let next = 0, left = jobs.length;
for (let i = 0; i < 8; i++) {
    const w = new Worker(url);
    let at = -1;
    const go = () => { if (next < jobs.length) { at = next++; w.postMessage(jobs[at]); } };
    w.onmessage = e => { out[at] = e.data; if (!--left) done(out); else go(); };
    w.onerror = e => { out[at] = [{ stuck: e.message + ' ' + e.lineno }]; if (!--left) done(out); else go(); };
    go();
}
"""
SRC = '\n'.join([STAGE, *(read(f'bagknight-{k}.js') for k in ('rules', 'bag', 'play', 'skill', 'arms', 'map')), BOT])
GOOD, POOR = .78, .35


def run(jobs):
    o = Options()
    for a in ['--headless=new', '--mute-audio']:
        o.add_argument(a)
    d = Chrome(options=o)
    d.set_script_timeout(280)
    d.get('about:blank')
    out = d.execute_async_script(RUN, SRC, jobs)
    d.quit()
    return out


def tell(name, l):
    w = [r for r in l if r['win']]
    print(f"  {name}: {len(l)}판 {len(w)}승 ({len(w) / len(l):.0%}) · 깬 방 {sum(r['rooms'] for r in l) / len(l):.1f} · 쓰러진 방 {dict(sorted(Counter(r['n'] + 1 for r in l if not r['win']).items()))} · 걸린 시간 {median(r['secs'] for r in l) / 60:.1f}분"
          f"{f' (이긴 판 {median(r["secs"] for r in w) / 60:.1f}분, 남은 하트 {sum(r["hp"] for r in w) / len(w):.1f})' if w else ''} · 보석 {median(r['gems'] for r in l)} · 필살기 {sum(r['casts'] for r in l) / len(l):.1f}번 · 간 곳 {dict(sum((Counter(r['met']) for r in l), Counter()))} · 맞은 방 {dict(sorted(Counter(n + 1 for r in l for n in r['lost']).items()))}", flush=True)


if __name__ == '__main__':
    t0 = time.time()
    home = lambda n: {'smith': n, 'herb': n, 'pack': n}
    N = 48
    groups = {}
    jobs = []

    def group(name, n, **o):
        groups[name] = range(len(jobs), len(jobs) + n)
        jobs.extend({'who': 'boy', 'depth': 1, 'home': home(0), 'castle': 0, 'wit': GOOD, 'seed': len(jobs) * 7 + i + 1, **o} for i in range(n))

    only = [a[5:] for a in sys.argv if a.startswith('only=')]
    for lv in (0, 1, 3, 5):
        group(f'잘함 마을 {lv}', N, home=home(lv))
        group(f'서툶 마을 {lv}', N, home=home(lv), wit=POOR)
    group('기사 마을 2', N, home=home(2), who='helm')
    group('소녀 마을 2', N, home=home(2), who='girl')
    group('소년 마을 2', N, home=home(2), resume=True)
    group('잘함 깊이 5', N, home=home(5), depth=5, castle=3)
    group('잘함 깊이 10', 32, home=home(5), depth=10, castle=3)
    group('여러 판 잘함', 8, trips=16, stop=True)
    group('여러 판 서툶', 8, trips=20, stop=True, wit=POOR)
    if only:
        groups = {k: v for k, v in groups.items() if only[0] in k}
        order = [i for v in groups.values() for i in v]
        got = dict(zip(order, run([jobs[i] for i in order])))
    else:
        got = dict(enumerate(run(sorted(jobs, key=lambda j: -j.get('trips', 0)))))      # 오래 걸리는 것부터
        order = sorted(range(len(jobs)), key=lambda i: -jobs[i].get('trips', 0))
        got = {i: got[n] for n, i in enumerate(order)}
    res = {k: [got[i] for i in v] for k, v in groups.items()}
    every = [r for l in res.values() for c in l for r in c]
    stuck = [r['stuck'] for r in every if 'stuck' in r]
    assert not stuck, stuck[:2]
    flat = {k: [r for c in l for r in c] for k, l in res.items() if not k.startswith('여러')}
    if SHOW or only:
        for k, l in flat.items():
            tell(k, l)
        for k, l in res.items():
            if k.startswith('여러'):
                print(f"  {k}: 처음 이긴 판 {sorted(len(c) if c[-1]['win'] else 99 for c in l)}")
                for c in l[:3]:
                    print('     ', ' '.join(f"{r['rooms']}방({r['gems']})→{r['home']}" for r in c))
        print(f'{time.time() - t0:.0f}초')
    if only:
        sys.exit()

    # 서버가 다시 셈한 점수와 보석이 화면과 같음
    for r in every:
        got = bagknight.settle(r, bagknight.BOSSES, bagknight.DEPTHS)
        assert all(got[k] == r[k] for k in ('depth', 'rooms', 'bosses', 'kills', 'secs', 'win', 'gems', 'who', 'score')), (r, got)
    won = lambda k: sum(r['win'] for r in flat[k]) / len(flat[k])
    far = lambda k: sum(r['rooms'] for r in flat[k]) / len(flat[k])
    assert .08 <= won('잘함 마을 0') <= .5 and won('서툶 마을 0') <= .1, '처음에는 잘해도 이기기 어려움'
    assert far('서툶 마을 0') >= 4, '서툴러도 첫 대장은 만남'
    assert won('잘함 마을 3') >= .8 and won('잘함 마을 5') >= .9 and won('서툶 마을 5') >= .15, '마을을 고칠수록 쉬워짐'
    assert far('서툶 마을 0') < far('서툶 마을 3') < far('서툶 마을 5')
    assert all(.45 <= won(k) for k in ('기사 마을 2', '소녀 마을 2', '소년 마을 2')), '세 주인공의 힘이 비슷함 (소년은 방마다 저장한 것을 되살리며 함)'
    assert .3 <= won('잘함 깊이 5') and won('잘함 깊이 10') <= .4, '깊은 곳은 마을을 다 고쳐도 어려움'
    assert 3.5 <= median(r['secs'] for r in every if r['win'] and r['depth'] == 1) / 60 <= 9, '한 모험은 5분 안팎'
    first = {k: sorted(len(c) if c[-1]['win'] else 99 for c in res[k]) for k in ('여러 판 잘함', '여러 판 서툶')}
    assert median(first['여러 판 잘함']) <= 4 and 4 <= median(first['여러 판 서툶']) <= 18, first
    print(f'OK sim_bagknight: 모험 {len(every)}번, {time.time() - t0:.0f}초. 처음 이긴 판은 잘함 {first["여러 판 잘함"]}, 서툶 {first["여러 판 서툶"]}')
