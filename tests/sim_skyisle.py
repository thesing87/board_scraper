"""게임 '구름섬 날씨지기'의 난이도: 저절로 하는 사람 셋(서툰·보통·잘하는)이 첫 판부터 차례로 하며 무지개 조각으로 섬을 가꿈. 판마다 몇 번 만에 이기는지, 별과 남은 샘, 걸린 시간을 봄.
진짜 게임의 규칙(skyisle-rules.js·roads.js·sim.js)을 화면 없이 빨리 돌림
python tests/sim_skyisle.py [서툰|보통|잘하는|모두] [사람 수]. 사람마다 창을 나눠 동시에 돌리면 빠름
python tests/sim_skyisle.py stage 번호 [사람 수]: 그 판만, 섬을 가꾼 정도를 바꿔 가며
python tests/sim_skyisle.py part 처음 끝 실력 [사람 수] [단계]: 그 사이의 판마다, 섬을 그 단계까지 가꾼 채로 한 번씩 (새 판의 숫자를 고를 때. 여럿을 동시에 돌리기)
python tests/sim_skyisle.py sky 지도 실력 [사람 수] [단계] [열린 판]: 끝없는 하늘에서 그 섬의 몇 주 치를 하며 몇 무리까지 막는지
friend 친구이름: 데려갈 다섯에 그 친구를 꼭 넣음, hero=0|1|2: 영웅 (하늬·우르·소복)
끝에 hp=1.5 up=.01 처럼 적으면 먹구름단의 힘을 그만큼 바꿔서 (숫자를 고를 때)"""
import os, sys
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app', 'static')
code = '\n'.join(open(os.path.join(HERE, f'skyisle-{n}.js'), encoding='utf-8').read().replace("'use strict';", '') for n in ('rules', 'roads', 'sim'))
tune = {a.split('=')[0]: float(a.split('=')[1]) for a in sys.argv[1:] if '=' in a}
arg = [a for a in sys.argv[1:] if '=' not in a]
must = arg[arg.index('friend') + 1] if 'friend' in arg else ''
arg = (arg[:arg.index('friend')] if must else arg) + [''] * 6
code += f"\nfor (const l of Object.values(LAND)) l[0] *= {tune.get('hp', 1)}; ENDLESS.up += {tune.get('up', 0)};"
code += f"\nfor (const s of STAGES) {{ s.hp *= {tune.get('hp', 1)}; s.up += {tune.get('up', 0)}; }}\nconst MUST = '{must}', WHO = {int(tune.get('hero', -1))};\n"
# wait: 다시 손대기까지 걸리는 시간(초), plan: 좋은 자리를 고르는 정도, pair: 겹치기를 알아채는 정도, kite·sky·hero: 연·날씨·하늬를 쓰는 정도, type: 다음 무리를 보고 고르는 정도, early: 미리 부르기
SKILL = {'서툰': dict(wait=2.6, plan=.35, pair=.55, kite=.3, sky=.15, hero=.2, type=.1, early=0, idle=.35),
         '보통': dict(wait=1.4, plan=.75, pair=.9, kite=.7, sky=.5, hero=.6, type=.5, early=0, idle=.1),
         '잘하는': dict(wait=.7, plan=1, pair=1, kite=1, sky=1, hero=1, type=.9, early=.15, idle=0)}
BOT = r"""
const R = Math.random, DT = 1 / 30;
const cover = (war, p, r) => { let n = 0; for (const q of war.paths) for (const [x, y] of q.p) if (Math.hypot(x - p.x, y - p.y) <= r) n++; return n / war.paths.length; };
function play(stage, isle, S, notes, open = stage + 1) {
    /* 함께 갈 다섯: 잘하는 사람은 알아서 고르기(bestFive), 아니면 날씨마다 하나씩 아무나. 영웅은 만난 영웅 가운데 하나 */
    const have = friendsOf(open), men = heroesOf(open), H = WHO >= 0 ? Object.keys(HEROES)[WHO] : men[Math.floor(R() * men.length)];
    let five = have.length <= TEAM ? undefined : R() < S.type ? [...bestFive(stage, open)] : SKIES.map(k => { const l = have.filter(o => skyOf(o) === k); return l[Math.floor(R() * l.length)]; });
    if (MUST && five && !five.includes(MUST)) five = five.map(k => skyOf(k) === skyOf(MUST) ? MUST : k);
    const war = new War(War.fresh(stage, isle, five, H), isle, (w, o) => { if (w === 'bite') notes.bite[o.f.k] = (notes.bite[o.f.k] || 0) + o.bite; });
    const best = war.pads.map(p => [p, cover(war, p, 95)]);
    let wait = 0, waveAt = [];
    const spot = () => { const l = war.pads.filter(p => !p.vine && !p.mate); if (!l.length) return null; if (R() > S.plan) return l[Math.floor(R() * l.length)]; return l.sort((a, b) => best[b.i][1] - best[a.i][1])[0]; };
    const need = () => { const n = war.wave; if (!n) return {}; const o = {}; for (const f of n.list) { const b = FOE[f.k].sky && beater(FOE[f.k].sky); if (b) o[b] = (o[b] || 0) + f.n * FOE[f.k].hp * (f.chief ? 5 : 1); } o[n.sky] = (o[n.sky] || 0) + 6; return o; };
    function act() {
        if (war.pick) { war.choose(R() < .5 ? 0 : 1); return; }
        if (war.due) { const l = war.due; war.take(l[Math.floor(R() * 3)]); return; }
        const M = war.mates;
        if (R() < S.pair) {      // 같은 모습 둘을 겹침
            for (const m of M) { if (m.stage > 1) continue; const o = M.find(x => x !== m && x.k === m.k && x.stage === m.stage); if (o) { const [a, b] = best[m.pad.i][1] < best[o.pad.i][1] ? [m, o] : [o, m]; war.drop(a, b.pad); return; } }
        }
        if (S.sky > R() && war.phase === 'ready' && war.w > 2 && war.calls < war.callsMax && war.wave.list.some(o => o.chief || FOE[o.k].boss)) { const c = {}; for (const m of M) c[skyOf(m.k)] = (c[skyOf(m.k)] || 0) + 2 ** m.stage; const k = Object.keys(c).sort((a, b) => c[b] - c[a])[0]; if (k && k !== war.sky) { war.callSky(k); return; } }
        if (war.phase === 'fight' && S.kite > R() && war.hero.skill <= 0 && war.reach(war.hero.x, war.hero.y, war.H.wall ? 70 : war.H.skillR).length >= 3) { war.kite(); return; }
        if (war.phase === 'fight' && S.hero > R()) { const f = war.foes.slice().sort((a, b) => b.s - b.path.long - a.s + a.path.long)[0]; if (f) { const [x, y] = spotOn(f.path, Math.min(f.path.long - 70, f.s + 26)); war.walk(x, y); } }
        const can = war.cards.map((k, i) => ({ k, i })).filter(o => FRIEND[o.k].cost <= war.gold), want = need();
        const mateOf = k => M.find(m => m.k === k && !m.stage);
        if (can.length) {
            const pair = can.find(o => mateOf(o.k));
            if (pair && R() < S.pair) { war.place(pair.i, mateOf(pair.k).pad); return; }
            const p = spot();
            if (p) {
                const kinds = new Set(M.map(m => m.k)), l = can.map(o => [o, (want[skyOf(o.k)] || 0) * S.type + (kinds.has(o.k) ? 3 : 1.5 * S.type) + R() * 6]).sort((a, b) => b[1] - a[1]);
                if (M.length < 9 || war.gold > 160) { war.place(l[0][0].i, p); return; }
            }
        }
        const v = war.pads.find(p => p.vine);
        if (v && war.gold > 110 && war.pads.filter(p => !p.vine && !p.mate).length < 2) { war.clear(v); return; }
        if (war.gold > 75 && R() < S.pair && !can.some(o => mateOf(o.k))) war.reroll();
    }
    let guard = 0;
    while (war.phase !== 'over' && guard++ < 200000) {
        wait -= DT;
        if (wait <= 0) { wait = S.wait * (.6 + R() * .8); if (R() >= S.idle || war.pick) act(); }
        if (war.phase === 'ready' && !war.pick) { if (war.w === 0 ? war.gold < 50 || war.t > 40 : R() < S.early * DT && war.gold < 50) { waveAt.push(war.hp); war.begin(); } }
        if (war.pick || war.due) act();
        war.step(DT);
    }
    return { win: war.win, w: war.w, hp: war.hp, max: war.max, secs: war.secs, t: war.t, forms: war.mates.reduce((a, m) => (a[m.stage]++, a), [0, 0, 0]), gold: war.gold };
}
function career(S) {
    const isle = { ...NOISLE }, stars = STAGES.map(() => 0), log = [];
    let shards = 0;
    for (let n = 0; n < STAGES.length; n++) {
        let tries = 0, r;
        const notes = { bite: {} }, was = Object.values(isle).join('');
        do {
            r = play(n, isle, S, notes); tries++;
            const got = r.win ? starsOf(r.hp / r.max) : 0;
            shards += payOf(n, r.w, r.win) + Math.max(0, got - stars[n]) * STAR_PAY;
            stars[n] = Math.max(stars[n], got);
            for (;;) { const k = Object.keys(isle).filter(k => isle[k] < 4 && COST[isle[k]] <= shards).sort((a, b) => isle[a] - isle[b] || R() - .5)[0]; if (!k) break; shards -= COST[isle[k]++]; }
        } while (!r.win && tries < 12);
        log.push([tries, r.win ? stars[n] : 0, Math.round(r.hp / r.max * 100), Math.round(r.t), was, r.forms.join('/'), r.gold, notes.bite]);
        if (!r.win) break;
    }
    return log;
}
"""


def median(l):
    l = sorted(l)
    return l[len(l) // 2]


o = Options()
o.add_argument('--headless=new')
d = Chrome(options=o)
d.set_script_timeout(280)
try:
    if arg[0] == 'stage':
        n, times = int(arg[1]), int(arg[2] or 20)
        for who, S in SKILL.items():
            for deep in (0, 1, 2, 3, 4):
                l = d.execute_script(code + BOT + 'const [n, S, times, deep] = arguments, isle = { spring: deep, jar: deep, nest: deep, kite: deep, bell: deep }, out = []; for (let i = 0; i < times; i++) { const r = play(n, isle, S, { bite: {} }); out.push([r.win, r.w, r.hp / r.max]); } return out;', n, S, times, deep)
                print(who, f'섬 {deep}단계', f'이김 {sum(x[0] for x in l) / len(l) * 100:.0f}%', '남은 샘', f'{sum(x[2] for x in l if x[0]) / max(1, sum(x[0] for x in l)) * 100:.0f}%', '막은 무리', sorted(x[1] for x in l)[len(l) // 2], flush=True)
    elif arg[0] == 'sky':
        land, S, times, deep, opened = arg[1], SKILL[arg[2]], int(arg[3] or 6), int(arg[4] or 2), int(arg[5] or 24)
        l, bite = d.execute_script(code + BOT + '''const [land, S, times, deep, open] = arguments, isle = { spring: deep, jar: deep, nest: deep, kite: deep, bell: deep }, bite = {}, out = [], weeks = [];
            for (let i = 0; weeks.length < times; i++) { const w = new Date(Date.UTC(2026, 11, 21 + 7 * i)).toISOString().slice(0, 10); if (heaven(w).map === land) weeks.push(w); }
            for (const w of weeks) { const r = play(w, isle, S, { bite }, open); out.push([r.w, r.t, r.forms.join("/"), r.gold]); } return [out, bite];''', land, S, times, deep, opened)
        w = sorted(x[0] for x in l); top = sorted(bite.items(), key=lambda q: -q[1])[:4]
        print(f'{land} {arg[2]} 섬{deep} 막은 무리 {w[0]}~{w[len(w) // 2]}~{w[-1]} {median([x[1] for x in l]):.0f}초 친구 {median([x[2] for x in l])} 빗방울 {median([x[3] for x in l])} 샌 것 {", ".join(f"{k}{v}" for k, v in top)}', flush=True)
    elif arg[0] == 'part':
        a, b, S, times, deep = int(arg[1]), int(arg[2]), SKILL[arg[3]], int(arg[4] or 12), int(arg[5] or 2)
        for n in range(a, b):
            l = d.execute_script(code + BOT + 'const [n, S, times, deep] = arguments, isle = { spring: deep, jar: deep, nest: deep, kite: deep, bell: deep }, bite = {}, out = []; for (let i = 0; i < times; i++) { const r = play(n, isle, S, { bite }); out.push([r.win, r.w, r.hp / r.max, r.t, r.forms.join("/"), r.gold]); } return [out, bite];', n, S, times, deep)
            l, bite = l
            top = sorted(bite.items(), key=lambda q: -q[1])[:4]
            print(f'{arg[3]} 섬{deep} {n + 1:2d}판 이김 {sum(x[0] for x in l) / len(l) * 100:3.0f}% 남은 샘 {sum(x[2] for x in l if x[0]) / max(1, sum(x[0] for x in l)) * 100:3.0f}% 막은 무리 {sorted(x[1] for x in l)[len(l) // 2]} {median([x[3] for x in l]):.0f}초 친구 {median([x[4] for x in l])} 빗방울 {median([x[5] for x in l])} 샌 것 {", ".join(f"{k}{v}" for k, v in top)}', flush=True)
    else:
        for who in SKILL if arg[0] in ('', '모두') else [arg[0]]:
            people = d.execute_script(code + BOT + 'const [S, n] = arguments; return Array.from({ length: n }, () => career(S));', SKILL[who], int(arg[1] or 12))
            print(f'\n{who} {len(people)}명')
            for n in range(30):
                l = [p[n] for p in people if len(p) > n]
                if not l:
                    print(n + 1, '아무도 못 옴'); break
                bite = {}
                for x in l:
                    for k, v in x[7].items():
                        bite[k] = bite.get(k, 0) + v
                top = sorted(bite.items(), key=lambda q: -q[1])[:3]
                print(f'{n + 1:2d}판 {sum(x[0] for x in l) / len(l):.1f}번(많게 {max(x[0] for x in l)}) 못 넘음 {sum(1 for x in l if not x[1])} 별 {sum(x[1] for x in l) / len(l):.1f} 샘 {sum(x[2] for x in l) / len(l):.0f}% {median([x[3] for x in l])}초 섬 {median([x[4] for x in l])} 친구 {median([x[5] for x in l])} 빗방울 {median([x[6] for x in l])} 샌 것 {", ".join(f"{k}{v}" for k, v in top)}', flush=True)
finally:
    d.quit()
