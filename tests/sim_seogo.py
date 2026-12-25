"""게임 '서고의 밤'의 규칙(app/static/seogo-sim.js와 seogo-quest.js·seogo-deep.js)만 빠르게 돌려 보는 시험. 저절로 하는 사람이 10분짜리 판을 여러 번 함
(크롬 하나에서 일꾼 넷이 나눠 돌려 1분쯤, 난수 씨앗을 정해 두어 돌릴 때마다 같은 결과)
 - 어떤 판도 오류로 멈추지 않고, 적이 끝없이 쌓이지 않고, 보스 셋이 제때 나옴
 - 스테이지마다 거기에만 나오는 적과 마지막 보스가 나오고, 큰 서고 → 안마당 → 인쇄소 → 천문대로 갈수록 어려움
 - 해금하지 않은 무기·도구·물건은 판에 나오지 않음. 캐릭터의 다른 점과 재주 넷, 물건 셋이 설명대로 됨
 - 난이도: 서툴게 움직여도 카드를 잘 고르면 절반 넘게 이기고, 카드를 아무거나 골라도 가끔은 이기고, 힘을 다 키우면 거의 이김
 - 무기 열네 가지가 처음부터 진화까지 모두 적을 쓰러뜨리고, 한 무기만 지나치게 세지 않음
 - 시작하자마자 책벌레 열 마리가 둘레에 있고, 가까이 떨어진 경험치 조각은 합쳐지되 받는 경험치는 그대로
 - 판마다 다른 사건 넷: 여섯 가지 모두 해내면 약속한 것을 받고, 못 해내도 아무 일도 없음
 - 보스가 주는 유물 여덟 가지: 얻는 것과 잃는 것이 설명대로 되고, 보스 둘을 잠재우면 둘을 가짐
 - 깊은 밤 다섯 단계의 규칙이 하나씩 쌓이고, 단계만큼 점수와 금화를 더 받음
 - 보스의 둘째 모습: 마지막 보스는 언제나, 앞의 둘은 깊은 밤 2단계부터. 새 공격 여섯 가지가 나오고, 맞으면 다치고, 끝나면 하던 행동으로 돌아감
 - 끝없는 밤: 이긴 판을 이어 가면 보스가 둘째 모습으로 하나씩, 나중에는 둘씩 나오고 언젠가는 쓰러짐. 준비물 넷이 설명대로 됨
 - 하던 판을 담았다가(pack) 되살리면(unpack) 시각·레벨·체력·무기·도구·보스 체력·유물·하던 사건이 그대로
규칙을 고칠 때는 python tests/sim_seogo.py show 로 판마다 자세한 결과와 무기 세기 표를 봄"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import APP_DIR
import time
from statistics import mean
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

SHOW = 'show' in sys.argv
RULES = ''.join(open(os.path.join(APP_DIR, 'static', f), encoding='utf-8').read() for f in ('seogo-sim.js', 'seogo-quest.js', 'seogo-deep.js'))
WORKER = r"""
function seed(n) { let a = n >>> 0; Math.random = () => { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
const run = {
    /* 한 판을 끝까지. cards: smart 짝을 맞춰 고름, random 아무거나 */
    game({ cards, power, set }) {
        reset(true, power, set);
        G.clumsy = true;
        G.policy = { smart, random: l => l[Math.random() * l.length | 0] }[cards];
        const boss = {}, seen = new Set(), found = new Set(), two = new Set();
        let most = 0, t0 = Date.now();
        for (let i = 0; i < RUN * 60 + 600 && G.mode !== 'over'; i++) {
            step(1 / 60);
            most = Math.max(most, foes.a.length);
            if (G.boss && G.boss.two) two.add(G.boss.k);
            if (i % 20 === 0) { for (const e of foes.a) seen.add(e.k); for (const o of items) found.add(o.k); }
            if (G.boss) boss[G.boss.k] = boss[G.boss.k] || Math.round(G.t);
            if (!(G.hp <= G.m.max) || !isFinite(G.x + G.y)) throw new Error(`이상한 값: 체력 ${G.hp}, 자리 ${G.x},${G.y}`);
        }
        const win = G.t >= RUN;
        return { over: G.mode === 'over', win, t: Math.round(G.t), lv: G.lv, kills: G.kills, most, boss, down: G.down, score: score(win), gold: purse(win), by: G.by, beat: G.beat, two: [...two], boxes: G.boxes, seen: [...seen], found: [...found], tl: Object.keys(G.tl), wk: G.w.map(w => w.k), rel: [...G.rel], feats: G.feats, w: G.w.map(w => w.k + (w.e ? '*' : w.l)).join(' '), ms: Date.now() - t0 };
    },
    /* 무기 하나만 들고 12초 동안 준 피해 (1초마다). 적이 화면 밖에서 다가오는 처음 6초는 빼고 잼 (넣으면 멀리 닿는 무기만 세게 나옴) */
    weapon({ k, l, e, t }) {
        reset('show');
        G.t = t;
        G.ev = EVENTS.length;
        G.w.length = 0;
        arm(k);
        Object.assign(G.w[0], { l, e });
        for (let i = 0; i < 60 * 18; i++) { if (i === 60 * 6) G.dmg = {}; G.need = 1e9; step(1 / 60); }
        return { dps: G.dmg[k] / 12 || 0, kills: G.kills };
    },
    /* t초까지 한 뒤 담고 되살려 견줌 */
    keep({ t, set, quest, rel = [] }) {
        reset(true, { hp: 2, atk: 1 }, set);
        G.policy = smart;
        if (quest) G.plan = [quest, quest, quest, quest];
        rel.forEach(wear);
        for (let i = 0; i < t * 60; i++) { G.hp = G.m.max * .8; step(1 / 60); }
        const cards = choices(), a = JSON.parse(JSON.stringify(pack(cards)));
        const had = { gems: gems.a.reduce((s, g) => s + (g.coin ? 0 : g.v), 0), max: G.m.max, boss: G.boss && G.boss.k };
        if (!unpack(a)) throw new Error('되살리지 못함');
        const b = JSON.parse(JSON.stringify(pack(cards))), diff = Object.keys(a).filter(k => !['gems', 'left', 'items'].includes(k) && JSON.stringify(a[k]) !== JSON.stringify(b[k]));
        const back = { gems: gems.a.reduce((s, g) => s + (g.coin ? 0 : g.v), 0), max: G.m.max, boss: G.boss && G.boss.k };
        for (let i = 0; i < 600; i++) { G.hp = G.m.max; step(1 / 60); if (G.mode === 'level') { take(choices()[0]); G.mode = 'play'; } }
        const odd = [null, {}, { ...a, v: 2 }, { ...a, w: [] }, { ...a, w: [['없는 무기', 1, 0]] }, { ...a, w: [...WK].slice(0, SLOTS + 1).map(k => [k, 1, 0]) }, { ...a, t: undefined }, { ...a, lords: [['없는 보스', 9, 9, 0]] }, { ...a, lords: [['toString', 9, 9, 0]] }, { ...a, lords: [['queen', 0, 9, 0]] }, { ...a, deep: 6 }, { ...a, deep: -1 }, { ...a, deep: 1.5 }, { ...a, kit: ['toString'] }, { ...a, kit: ['rice', 'luck', 'book'] }, { ...a, ee: 'x' }, { ...a, tl: { 없는도구: 1 } }, { ...a, stage: '없는 곳' }, { ...a, hero: '없는 사람' }, { ...a, skill: '없는 재주' }, { ...a, open: 'all' }, { ...a, rel: ['없는 유물'] }, { ...a, rel: ['heart', 'moon', 'fox'] }, { ...a, plan: ['seal'] }, { ...a, offer: ['toString'] }, { ...a, forge: '없는 무기' }, { ...a, quest: { k: '없는 사건', p: [] } }].filter(x => unpack(x));
        const old = { ...a };     // 해금이 생기기 전에 담은 판에는 이 칸들이 없음
        for (const k of ['stage', 'hero', 'skill', 'scd', 'open', 'boxes', 'beat', 'rel', 'due', 'offer', 'plan', 'late', 'feats', 'brew', 'forge', 'baby', 'curse', 'quest', 'deep', 'kit', 'rice', 'lords']) delete old[k];
        old.boss = ['queen', 3000];     // 둘째 모습이 생기기 전에 담은 판의 보스
        if (!unpack(old) || [G.stage, G.hero, G.skill, G.open.length, G.boxes, G.beat].join() !== 'lib,lib,,0,0,false' || G.lv !== a.lv || G.rel.length || G.quest || G.plan.length !== 4 || G.deep || G.kit.length || lords().length !== 1 || G.boss.k !== 'queen' || G.boss.hp !== 3000 || G.boss.mh !== MOB.queen.hp || G.boss.two) throw new Error('예전 판을 되살리지 못함');
        return { diff, had, back, size: JSON.stringify(a).length, foes: foes.a.length, odd: odd.length, t: a.t, boss: a.lords.length, doing: a.quest && a.quest.k, worn: a.rel };
    },
    /* 사건 여섯과 유물 여덟을 하나씩 */
    quests() {
        const out = { done: {}, miss: {}, rel: {} }, tick = (n, at) => { for (let i = 0; i < n; i++) { G.need = 1e9; G.inv = 1; if (at) at(i); step(1 / 60); } };
        const fresh = (rel = []) => { reset(false); G.ev = EVENTS.length; G.next = 1e9; G.t = 100; foes.clear(); G.sp = 1e9; G.w.length = 0; rel.forEach(wear); G.hp = G.m.max; regrid(); };
        const open = k => { G.plan = [k, k, k, k]; G.late = 0; tick(1); if (!G.quest || G.quest.k !== k) throw new Error('시작하지 않음: ' + k); };
        const coins = () => gems.a.reduce((s, g) => s + (g.coin ? g.v : 0), 0) + G.gold, on = p => { [G.x, G.y] = p; };
        const near2 = (x, y) => { const e = spawn('mimic', x, y); e.hp = e.mh = 1e6; e.v = 0; regrid(); return e; };
        const DO = {
            seal() { on(G.quest.p[0]); tick(60 * 19); const still = !!G.quest, crowd = foes.a.length; tick(90); return { still, crowd, chest: G.boxes + items.filter(o => o.k === 'chest').length, left: foes.a.filter(e => !e.dead && Math.hypot(e.x - G.x, e.y - G.y) < 200).length }; },
            books() { G.need = 100; G.xp = 0; for (let n = 0; n < 3; n++) { const lv = G.lv; on(G.quest.p[0]); step(1 / 60); if (n < 2 && (G.lv !== lv || G.quest.n !== n + 1)) return 'early'; } const pend = G.pend + (G.mode === 'level' ? 1 : 0); G.mode = 'play'; return { up: G.lv - 1, pend }; },
            worm() { const e = foes.a.find(e => e.k === 'gold'), was = coins(), d0 = away([e.x, e.y]); on([e.x - 60, e.y]); tick(60, () => {}); const ran = away([e.x, e.y]) > 60; hit(e, 1e6, 0, 0, 'quill'); tick(1); return { ran, coin: coins() - was, seen: d0 > 100 }; },
            baby() {
                const l = [...G.quest.p[1]], far = away(l);
                tick(60 * 3); const wait = away(l) === far && !G.baby;     // 가만히 있으면 끝나지 않음
                on(G.quest.p[0]); for (let i = 0; i < 60 * 12 && G.quest; i++) { const d = away(l); if (d > 20) { G.x += (l[0] - G.x) / d * 2; G.y += (l[1] - G.y) / d * 2; } tick(1); }
                if (!G.baby) return 'no baby';
                gems.clear(); gem(G.x + 190, G.y, 5); const xp = G.xp; tick(60 * 4); return { wait, got: gems.a.length === 0 && G.xp > xp };
            },
            cursed() { const was = crowd(G.t), x0 = G.xp; gain(1); const one = G.xp - x0; on(G.quest.p[0]); tick(1); const x1 = G.xp; gain(1); const r = { curse: Math.round(G.curse), xp: (G.xp - x1) / one, was }; tick(60 * 31); return { ...r, over: G.curse <= 0 && !goal() }; },
            shop() {
                G.gold = 100; let shown = 0; const old = say.shop; say.shop = () => shown++;
                on(G.quest.p[0]); step(1 / 60); step(1 / 60); say.shop = old;
                const mode = G.mode, poor = sell('box'), max = G.m.max; G.hp = 10; const ok = sell('tea'); G.mode = 'play';
                return { shown, mode, poor, ok, gold: G.gold, max: G.m.max - max, full: G.hp === G.m.max, gone: !G.quest };
            },
        };
        for (const k in QUEST) {
            fresh(); open(k); const said = goal(), arrow = aims().length;
            out.done[k] = { ...DO[k](), feats: G.feats, ended: !G.quest, said: !!(said && said.n && said.left && said.part >= 0 && said.part <= 1), arrow };
            if (typeof DO[k] !== 'function') throw new Error(k);
            fresh(); open(k); G.gold = 50; const hp = G.hp; tick(60 * 42, () => { G.x = 5000; });     // 가지 않고 기다림
            out.miss[k] = { ended: !G.quest, feats: G.feats, foes: foes.a.length, hp: G.hp === hp, gold: G.gold, coin: coins(), curse: G.curse, items: items.length };
        }
        // 보스가 있거나 다음 보스까지 시간이 모자라면 열리지 않음
        fresh(); G.t = 160; G.plan = ['seal', 'seal', 'seal', 'seal']; G.late = 0; tick(1); out.late = !G.quest && G.late === null;
        // 판마다 다른 넷
        const plans = Array.from({ length: 400 }, draft);
        out.plan = { kinds: new Set(plans.flat()).size, four: plans.every(p => new Set(p).size === 4), shop: plans.every(p => p.indexOf('shop') < 0 || p.indexOf('shop') > 1), baby: plans.every(p => p[3] !== 'baby'), ways: new Set(plans.map(String)).size };
        // 유물
        fresh(); const plain = { dmg: G.m.dmg, max: G.m.max, spd: G.m.spd, reach: G.m.reach };
        const R = out.rel;
        fresh(['heart']); R.heart = [G.m.dmg / plain.dmg, G.m.max / plain.max];
        fresh(['moon']); G.ix = 1; tick(30); const run1 = pace(); G.ix = 0; tick(30); R.moon = [run1, pace(), G.m.spd / plain.spd];
        fresh(['fox']); { const e = near2(G.x + 90, G.y + 10); G.ix = 1; tick(90); G.ix = 0; const lit = fires.a.length; tick(30); R.fox = [lit > 4, (G.dmg.fox || 0) > 0, pace()]; tick(200); R.fox.push(fires.a.length); }
        fresh(['star']); { near2(G.x + 80, G.y); gem(G.x + 5, G.y, 3); tick(60); R.star = [(G.dmg.star || 0) > 0, G.m.reach / plain.reach]; }
        fresh(); arm('quill'); near2(G.x + 150, G.y); const shots = () => { let n = 0, d = 0; for (let i = 0; i < 200 && !n; i++) { tick(1); n = bolts.a.length; d = n ? bolts.a[0].d : 0; } return [n, d]; };
        const one = shots(); fresh(['mirror']); arm('quill'); near2(G.x + 150, G.y); const two = shots(); R.mirror = [two[0] / one[0], two[1] / one[1], bolts.a.some(b => b.vx < 0) && bolts.a.some(b => b.vx > 0)];
        fresh(['thorn']); { near2(G.x + 100, G.y); G.inv = 0; hurt(10, 'x'); const n = bolts.a.filter(b => b.k === 'knife').length; tick(40); G.hp = 20; sip(40); R.thorn = [n, (G.dmg.thorn || 0) > 0, G.hp]; }
        fresh(['sand']); { blot(G.x + 100, G.y, Math.PI, 100, 5, 'x'); const b = blots.a[0]; b.vx = -100; b.vy = 0; tick(40); const slow = G.lag > 0, x = b.x; tick(10); const moved = x - b.x; tick(120); const over = G.lag <= 0; blots.clear(); blot(G.x + 40, G.y, Math.PI, 100, 5, 'x'); blots.a[0].vx = -1; tick(5); R.sand = [slow, Math.round(moved / (100 / 6) * 100) / 100, over, G.lag <= 0]; }
        fresh(['ledger']); G.gold = 500; const rich = wealth(); G.gold = 0; R.ledger = [rich, wealth()];
        // 고를 셋: 서로 다르고 가진 것은 안 나오고, 쌍거울은 날리는 무기가 있을 때만
        fresh(['fox']); arm('pot'); const deals = Array.from({ length: 200 }, relics); arm('quill'); const more = Array.from({ length: 200 }, relics);
        out.deal = { three: [...deals, ...more].every(d => new Set(d).size === 3 && !d.includes('fox')), without: deals.flat().includes('mirror'), with: more.flat().includes('mirror') };
        // 첫째와 둘째 보스를 잠재우면 사람에게는 고르는 화면이 열림
        out.gift = {};
        for (const k of ['queen', 'candle', 'boss']) { fresh(); let shown = 0; const old = say.relic; say.relic = () => shown++; G.down = { queen: 0, candle: 1, boss: 2 }[k]; wake(k); hit(G.boss, 1e9, 0, 0, 'quill'); for (let i = 0; i < 300 && G.mode === 'play'; i++) { G.inv = 1; G.need = 1e9; step(1 / 60); } say.relic = old; out.gift[k] = [shown, G.offer ? G.offer.length : 0]; }
        return { out, names: { quest: Object.keys(QUEST), relic: Object.keys(RELIC) } };
    },
    /* 깊은 밤·둘째 모습·준비물을 하나씩 */
    deeps() {
        const out = {}, fresh = (set = {}, bot = true) => { reset(bot, {}, set); G.policy = smart; G.ev = EVENTS.length; G.next = 1e9; G.t = 100; foes.clear(); G.sp = 1e9; G.w.length = 0; G.quest = null; G.late = null; regrid(); };
        const tick = (n, at) => { for (let i = 0; i < n; i++) { G.need = 1e9; if (at) at(i); step(1 / 60); } };
        // 단계마다: 적의 체력과 빠르기, 차 한 잔, 골렘의 수와 상자, 점수와 금화
        out.level = DEEP.map((_, deep) => {
            fresh({ deep });
            const herd = Array.from({ length: 300 }, () => spawn('worm')), hp = herd[0].hp, v = herd.reduce((s, e) => s + e.v, 0) / 300;
            foes.clear(); G.hp = 10; sip(40); const tea = G.hp - 10;
            happen([0, 'golem']); const golems = foes.a.map(e => e); golems.forEach(e => hit(e, 1e9, 0, 0, 'quill')); sweep();
            G.kills = 1000; G.lv = 20; G.down = 2; G.gold = 100; G.t = 300;
            return { hp, v, tea, golems: golems.length, chests: items.filter(o => o.k === 'chest').length, score: score(false), gold: purse(false) };
        });
        // 둘째 모습: 언제 바뀌는지, 한 방에 많이 깎여도 절반부터
        out.turn = {};
        const LORDS = { queen: 'lib', candle: 'lib', boss: 'lib', snowman: 'yard', presser: 'press', fox: 'sky' };
        for (const k in LORDS) out.turn[k] = [0, 1, 2].map(deep => { fresh({ deep, stage: LORDS[k] }); wake(k); const e = G.boss; hit(e, e.mh * .4, 0, 0, 'quill'); const early = e.two; hit(e, e.mh * .4, 0, 0, 'quill'); return [early, e.two, Math.round(e.hp / e.mh * 100)]; });
        // 새 공격: 가만히 서 있으면 맞고, 끝나면 하던 행동으로 돌아가고, 보스를 잠재우면 남은 것도 사라짐
        out.cast = {};
        for (const k in LORDS) {
            let hurts = 0, casts = 0, back = 0, shot = 0;
            for (let n = 0; n < 6; n++) {
                fresh({ stage: LORDS[k] }); wake(k); const e = G.boss; e.two = 1; e.hp = e.mh * .5; e.x = G.x + 30; e.y = G.y - 190; e.tm = 0; e.v = 0;
                let cast = false;
                G.bot = false; tick(60 * 9, () => { G.x = 0; G.y = 0; if (e.st === 4 && !cast) { cast = true; casts++; G.hp = 100; G.inv = 0; } if (cast) { shot = Math.max(shot, blots.a.length + traps.a.length + zones.a.length); if (e.st !== 4 && !back) back = 1; } if (cast && G.hp < 100) { hurts++; G.hp = 100; } });
                hit(e, 1e9, 0, 0, 'quill');
                if (blots.a.length + traps.a.length + zones.a.length) throw new Error('보스가 잠든 뒤에도 남음: ' + k);
            }
            out.cast[k] = { casts, hurts, back, shot };
        }
        // 구미호의 분신은 진짜와 함께 나를 둘러쌈
        fresh({ stage: 'sky' }); wake('fox'); { const e = G.boss; e.x = G.x; e.y = G.y - 200; out.shades = shades(e).map(([x, y]) => Math.round(Math.hypot(x - G.x, y - G.y))); }
        // 사람이 할 때는 등장과 변신을 크게 보여 주고 그동안 시간이 멈춤. 저절로 하는 판에는 없음
        fresh({}, false); wake('boss'); out.scene = { on: !!G.scene, name: G.scene.name }; { const t = G.t, e = G.boss, y = e.y; tick(60); out.scene.still = G.t === t && e.y === y; tick(50); out.scene.over = !G.scene; hit(e, e.mh * .6, 0, 0, 'quill'); out.scene.turn = G.scene && [G.scene.name, G.scene.art[0], G.scene.flash]; }
        fresh(); wake('boss'); out.scene.bot = !!G.scene;
        // 끝없는 밤의 넷째부터는 보스 둘이 함께. 담았다 되살려도 둘 다 남은 체력 그대로고, 하나를 잠재워도 다른 하나가 남음
        fresh({ stage: 'press' }); arm('quill'); Object.assign(G, { t: RUN, mode: 'over' }); onward(); G.rounds = 3; enthrone(); hit(lords()[0], 5000, 0, 0, 'quill');
        { const who = () => lords().map(e => [e.k, Math.round(e.hp), Math.round(e.mh), e.two].join()).join(' '), was = who(), a = JSON.parse(JSON.stringify(pack(null))); if (!unpack(a)) throw new Error('되살리지 못함'); G.bot = true; const now = who(); hit(lords()[0], 1e9, 0, 0, 'quill'); sweep(); out.pair = [lords().length + 1, was === now, !!G.boss && G.boss === lords()[0]]; }
        // 준비물
        out.kit = {};
        const pack1 = kit => { reset(false); const roll = G.roll; stock(kit); return { roll: G.roll - roll, lv: G.lv, pend: G.pend, due: G.due, holds: holds() }; };
        for (const k in KIT) out.kit[k] = pack1([k]);
        reset(false); stock(['rice']); G.inv = 0; hurt(1e6, 'x'); out.rice = [G.mode, Math.round(G.hp), G.life]; for (let i = 0; i < 2; i++) { G.inv = 0; hurt(1e6, 'x'); out.rice.push(G.mode); }
        reset(false); stock(['relic']); { let shown = 0; const old = say.relic; say.relic = () => shown++; for (let i = 0; i < 120 && G.mode === 'play'; i++) step(1 / 60); say.relic = old; out.box = [shown, G.offer && G.offer.length]; }
        return { out };
    },
    /* 이긴 판을 끝없는 밤으로 이어서 쓰러질 때까지. 25초에 담았다가 되살려 견줌 */
    endless({ deep, stage, power }) {
        for (let n = 0; n < 4; n++) {     // 먼저 새벽까지 이김 (드물게 지면 다시)
            reset(true, power, { deep, stage });
            G.policy = smart; G.clumsy = true;
            while (G.mode !== 'over') step(1 / 60);
            if (G.t >= RUN) break;
        }
        if (G.t < RUN) throw new Error('새벽을 못 맞음');
        const pay = [score(true), purse(true)];
        onward();
        let same = null, first = null, most = 0;
        for (let i = 0; i < 60 * 1500 && G.mode !== 'over'; i++) {
            step(1 / 60);
            const L = lords();
            most = Math.max(most, foes.a.length);
            if (L.length && !first) first = [Math.round(beyond()), L[0].k, L[0].two];
            if (i === 1500 && G.mode === 'play') { const a = JSON.parse(JSON.stringify(pack(null))); if (!unpack(a)) throw new Error('되살리지 못함'); const b = JSON.parse(JSON.stringify(pack(null))); same = ['t', 'endless', 'base', 'rounds', 'ee', 'lords', 'deep', 'kit'].filter(k => JSON.stringify(a[k]) !== JSON.stringify(b[k])); G.bot = true; G.policy = smart; G.clumsy = true; }
        }
        return { over: G.mode === 'over', secs: Math.round(beyond()), by: G.by, first, rounds: G.rounds, same, foes: most, pay, gold: spoils() };
    },
    /* 캐릭터·재주·물건·해금을 하나씩 */
    parts() {
        const out = {}, tick = n => { for (let i = 0; i < n; i++) { G.need = 1e9; step(1 / 60); } };
        const fresh = (set = {}, power = {}) => { reset(false, power, set); G.ev = EVENTS.length; G.next = 1e9; G.inv = 0; };
        const empty = () => { foes.clear(); G.sp = 1e9; G.w.length = 0; regrid(); };
        out.hero = {};
        for (const k in HERO) { fresh({ hero: k }); out.hero[k] = { w: G.w.map(w => w.k), hp: G.hp, max: G.m.max, spd: +G.m.spd.toFixed(1), gold: G.m.gold }; }
        // 재주: 쓰면 기다려야 하고, 재주가 없으면 아무 일도 없음
        fresh(); out.none = useSkill();
        out.skill = {};
        for (const k in SKILL) {
            fresh({ skill: k }); empty();
            const e = spawn('mimic', G.x + 60, G.y); e.hp = e.mh = 1e6; blot(G.x + 200, G.y, 0, 1, 5, 'x'); regrid();
            G.ix = 1;
            const x = G.x, ex = e.x, used = useSkill(), twice = useSkill();
            const hp = G.hp; tick(6); hurt(50, 'x');
            const safe = G.hp === hp, blot0 = blots.a.length;
            tick(12);
            out.skill[k] = { used, twice, safe, blots: blot0, moved: Math.round(G.x - x), pushed: Math.round(e.x - ex), cd: G.scd };
            G.ix = 0; G.scd = .01; tick(2); out.skill[k].again = useSkill();
        }
        // 분신과 붉은 부적은 피해를 늘림
        const power = (skill, buff) => { seed(5); fresh({ skill }); empty(); arm('type'); G.w[0].l = 3; for (let i = 0; i < 12; i++) { const a = i / 12 * TAU, e = spawn('mimic', G.x + Math.cos(a) * 90, G.y + Math.sin(a) * 90); e.hp = e.mh = 1e6; e.v = 0; } regrid(); if (skill) useSkill(); if (buff) G.buff = 6; G.bench = true; tick(300); return G.dmg.type; };
        const plain = power('', false);
        out.twin = power('twin', false) / plain;
        out.buff = power('', true) / plain;
        // 줍는 물건
        out.item = {};
        for (const k of ['charm', 'scroll', 'pouch']) { fresh(); empty(); gift(k, G.x, G.y); const was = [G.buff, G.pend + G.lv, G.gold]; step(1 / 60); let coin = 0; for (const g of gems.a) if (g.coin) coin += g.v; out.item[k] = { left: items.length, buff: G.buff, up: G.pend + G.lv - was[1], coin: coin + G.gold }; }
        // 박쥐 떼는 보이는 곳에서 사라지지 않고, 병정 줄은 나를 지나감 (넓은 화면에서도)
        out.cross = { inside: 0, bats: 0, past: 1e9 };
        for (let n = 0; n < 12; n++) {
            fresh(); empty(); happen([0, 'bats', 9]);
            const herd = new Set(foes.a);
            for (let i = 0; i < 60 * 25 && herd.size; i++) { G.inv = 1; tick(1); for (const e of herd) if (e.dead) { herd.delete(e); out.cross.bats++; if (Math.abs(e.x - G.x) < view.w / 2 && Math.abs(e.y - G.y) < view.h / 2) out.cross.inside++; } }
            fresh({ stage: 'press' }); empty(); march(5);
            const e = foes.a[0], c = Math.sign(Math.round(e.vx)), s = Math.sign(Math.round(e.vy));
            for (let i = 0; i < 60 * 25 && (e.vx || e.vy); i++) { G.inv = 1; tick(1); }
            out.cross.past = Math.min(out.cross.past, (e.x - G.x) * c + (e.y - G.y) * s);
        }
        // 달토끼: 한 번은 피하고, 바로 또 맞으면 다침
        fresh({ hero: 'rabbit' }); empty(); hurt(20, 'x'); const first = G.hp; G.inv = 0; hurt(20, 'x'); out.dodge = [first === G.m.max, G.hp < G.m.max];
        // 시작하자마자 책벌레가 둘레에 있음 (이어서 하는 판에는 다시 안 나옴)
        reset(false); step(1 / 60);
        const near = foes.a.map(e => Math.hypot(e.x - G.x, e.y - G.y));
        out.first = { n: foes.a.filter(e => e.k === 'worm').length, min: Math.min(...near), close: near.filter(r => r < 340).length };
        // 가까운 조각은 합쳐지고, 먼 것·금화·끌려오는 것과는 안 합쳐짐
        fresh(); empty(); gems.clear();
        crumb(300, 0, 1); crumb(330, 20, 3); crumb(360, 0, 2); gem(500, 0, 5, true); crumb(500, 0, 4); gem(700, 0, 6); gems.a[gems.a.length - 1].p = true; crumb(700, 0, 7);
        out.crumbs = gems.a.map(g => [g.x, g.v, !!g.coin]).sort((a, b) => a[0] - b[0] || a[1] - b[1]).join(' ');
        return { out, names: { open: WK.filter(k => WEAP[k].shut), tools: WK.filter(k => WEAP[k].shut).map(k => WEAP[k].pair), stages: Object.fromEntries(Object.entries(STAGES).map(([k, s]) => [k, { boss: s.boss, foes: s.foes }])) } };
    },
};
onmessage = ({ data }) => {
    seed(data.seed * 7919 + 13);
    view.w = 556;     // 휴대폰(412×892)에서 보이는 넓이. seogo-draw.js의 FAR를 바꾸면 함께
    view.h = 1204;
    try { postMessage({ ...data, ...run[data.do](data) }); } catch (e) { postMessage({ ...data, err: e.stack }); }
};
"""
DRIVE = """
const [source, jobs, done] = arguments, url = URL.createObjectURL(new Blob([source])), out = [];
let i = 0;
for (let k = 0; k < Math.min(4, jobs.length); k++) {
    const w = new Worker(url), next = () => { if (i < jobs.length) w.postMessage(jobs[i++]); };
    const got = r => { out.push(r); next(); if (out.length === jobs.length) done(out); };
    w.onmessage = e => got(e.data);
    w.onerror = e => got({ err: e.message + ' ' + e.lineno });
    next();
}"""
WEAPONS = 'quill orbit lamp plane stamp type pot ruler mail cat scissors needle bell club'.split()
LEVELS = [(1, False, 45), (3, False, 150), (5, False, 270), (5, True, 420)]     # 레벨, 진화, 그때의 시각
FULL = {'hp': 5, 'atk': 5, 'cd': 3, 'spd': 3, 'pick': 3, 'xp': 3, 'gold': 3, 'roll': 2, 'life': 1}
GAMES = [('smart', {}, 8), ('random', {}, 8), ('random', FULL, 6)]
OPEN = ['scissors', 'needle', 'bell', 'club', 'charm', 'scroll', 'pouch']
PICKS = [('lib', ''), ('post', 'roll'), ('guard', 'wind'), ('imp', 'clock'), ('printer', 'twin'), ('rabbit', '')]     # 새 스테이지마다 이 여섯으로 한 판씩, 다시 견습 사서로 네 판

jobs = [dict(do='game', cards=c, power=p, seed=100 + i) for c, p, n in GAMES for i in range(n)]
jobs += [dict(do='weapon', k=k, l=l, e=e, t=t, seed=i) for k in WEAPONS for l, e, t in LEVELS for i in range(24 if l == 1 else 8)]     # 적이 멀리서 와서 들쭉날쭉함. 1레벨은 맞히는 수가 적어 더 많이 잼
jobs += [dict(do='game', cards='smart', power={}, set=dict(stage=s, hero=h, skill=k, open=OPEN), seed=200 + i) for s in ('yard', 'press', 'sky') for i, (h, k) in enumerate(PICKS + [('lib', '')] * 4)]
jobs += [dict(do='parts', seed=1), dict(do='quests', seed=2), dict(do='deeps', seed=3)]
jobs += [dict(do='game', cards='smart', power=FULL, set=dict(stage='lib', deep=n), seed=300 + i) for n in (1, 3, 5) for i in range(4)]     # 깊은 밤은 힘을 다 키운 사람의 것
jobs += [dict(do='endless', deep=n, stage=s, power=FULL, seed=400 + i) for i, (n, s) in enumerate(((0, 'lib'), (0, 'yard'), (2, 'press'), (5, 'sky')))]
jobs += [dict(do='keep', t=t, seed=7, set=s) for t, s in ((30, {}), (186, dict(stage='yard', hero='post', skill='roll', open=OPEN)), (370, dict(stage='press', hero='printer', skill='clock', open=OPEN)), (530, dict(stage='sky', hero='rabbit', skill='twin', open=OPEN)))]     # 186초는 책벌레 여왕, 370초는 촛대 도깨비
jobs += [dict(do='keep', t=t, seed=9, set={}, quest=k, rel=rel) for t, k, rel in ((97, 'seal', []), (252, 'books', ['fox']), (314, 'worm', ['star', 'thorn']), (438, 'shop', ['heart', 'ledger']))]     # 사건을 하던 때, 530초는 그믐달 여우가 있을 때
o = Options()
for a in ['--headless=new', '--disable-gpu', '--window-size=300,200']:
    o.add_argument(a)
d = Chrome(options=o)
try:
    d.set_script_timeout(170)
    started = time.time()
    out = d.execute_async_script(DRIVE, RULES + WORKER, jobs)
    took = time.time() - started
finally:
    d.quit()
bad = [r for r in out if r.get('err')]
assert not bad, bad[0]

# 1) 판이 끝까지 돌고, 적이 끝없이 쌓이지 않고, 보스가 제때 나옴
games = [r for r in out if r['do'] == 'game']
nights = [r for r in games if (r.get('set') or {}).get('deep')]     # 깊은 밤 한 판
places = [r for r in games if r.get('set') and r not in nights]     # 새 스테이지에서 한 판
parts = next(r for r in out if r['do'] == 'parts')
known = parts['names']['stages']
wins = {}
for cards, power, n in GAMES:
    rs = [r for r in games if not r.get('set') and r['cards'] == cards and bool(r['power']) == bool(power)]
    wins[cards, bool(power)] = sum(r['win'] for r in rs)
    print(f"카드 {'짝 맞춰' if cards == 'smart' else '아무거나'}, 힘 {'다 키움' if power else '안 키움'}: 새벽까지 {sum(r['win'] for r in rs)}/{n}"
          f" · 레벨 {mean(r['lv'] for r in rs):.0f} · 처치 {mean(r['kills'] for r in rs):.0f} · 점수 {mean(r['score'] for r in rs):.0f} · 금화 {mean(r['gold'] for r in rs):.0f}")
    if SHOW:
        for r in rs:
            print('  ', r['t'], '초', '새벽까지' if r['win'] else r['by'], '· 레벨', r['lv'], '· 처치', r['kills'], '· 가장 많을 때 적', r['most'], '· 보스', r['down'], '·', r['w'])
for s in ('yard', 'press', 'sky'):
    rs = sorted((r for r in places if r['set']['stage'] == s), key=lambda r: r['seed'])
    wins[s] = sum(r['win'] for r in rs)
    print(f"{s}: 새벽까지 {wins[s]}/{len(rs)} · 레벨 {mean(r['lv'] for r in rs):.0f} · 처치 {mean(r['kills'] for r in rs):.0f} · 금화 {mean(r['gold'] for r in rs):.0f} · 마지막 보스 {sum(r['beat'] for r in rs)}")
    if SHOW:
        for r in rs:
            print('  ', r['set']['hero'], r['set']['skill'], r['t'], '초', '새벽까지' if r['win'] else r['by'], '· 레벨', r['lv'], '· 처치', r['kills'], '· 가장 많을 때 적', r['most'], '· 보스', r['down'], '·', r['w'])
for n in (1, 3, 5):
    rs = [r for r in nights if r['set']['deep'] == n]
    wins[n] = sum(r['win'] for r in rs)
    print(f"깊은 밤 {n}단계, 힘 다 키움: 새벽까지 {wins[n]}/{len(rs)} · 버틴 시간 {mean(r['t'] for r in rs):.0f}초 · 금화 {mean(r['gold'] for r in rs):.0f}")
assert all(r['over'] for r in games), [r for r in games if not r['over']][:1]
assert max(r['most'] for r in games) <= 340, max(r['most'] for r in games)     # 저절로 나오는 것은 230까지(crowd), 금지된 책을 펼치면 300까지. 떼로 오는 사건과 보스가 부르는 것이 더해짐
for r in games:
    here = known[(r.get('set') or {}).get('stage', 'lib')]
    for k, at in (('queen', 180), ('candle', 360), (here['boss'], 514)):
        assert (r['boss'].get(k) == at) if r['t'] > at else (k not in r['boss']), (r['t'], r['boss'])
    # 다른 스테이지의 적과 보스, 잠긴 무기·도구·물건은 나오지 않음
    others = {f for k, s in known.items() if s is not here for f in (*(s['foes'] if k != 'lib' else ()), s['boss'])}     # 큰 서고의 책벌레와 잉크 방울은 어디에나 나옴
    assert not others & set(r['seen']), (here, others & set(r['seen']))
    if r['t'] > 150:
        assert set(here['foes']) <= set(r['seen']), (here, r['seen'])
    # 마지막 보스는 언제나 모습이 바뀌고, 앞의 둘은 깊은 밤 2단계부터
    assert set(r['two']) <= ({'queen', 'candle', here['boss']} if (r.get('set') or {}).get('deep', 0) >= 2 else {here['boss']}) and (not r['beat'] or here['boss'] in r['two']), (r['two'], r.get('set'))
    if not r.get('set') or r in nights:
        assert not set(r['wk']) & set(parts['names']['open']) and not set(r['tl']) & set(parts['names']['tools']) and not set(r['found']) & {'charm', 'scroll', 'pouch'}, r
assert parts['names']['open'] == OPEN[:4] and set(known) == {'lib', 'yard', 'press', 'sky'}, parts['names']
assert {k for r in places for k in r['found']} >= {'charm', 'scroll', 'pouch'} and {k for r in places for k in r['wk']} >= set(OPEN[:4])     # 열면 나옴
assert all(r['lv'] >= 20 and r['kills'] > 3000 for r in games if r['win']), [(r.get('set'), r['lv'], r['kills']) for r in games if r['win'] and (r['lv'] < 20 or r['kills'] <= 3000)]

# 2) 난이도
assert wins['smart', False] >= 4, wins
assert 1 <= wins['random', False] <= 6, wins
assert wins['random', True] >= 5 and wins['random', True] / 6 > wins['random', False] / 8, wins

# 이길 수 있지만 큰 서고보다 어려움. 열 판씩은 우연이 커서(크게 재면 셋 다 45~60%) 하나하나는 느슨하게, 셋을 합쳐서는 빡빡하게 봄
assert all(1 <= wins[s] <= 9 for s in ('yard', 'press', 'sky')) and 7 <= wins['yard'] + wins['press'] + wins['sky'] <= 21, wins
assert wins[1] >= 1 and wins[1] >= wins[5], wins     # 힘을 다 키우면 깊은 밤도 해 볼 만하고, 깊을수록 어려움
# 캐릭터·재주·물건
p = parts['out']
assert {k: v['w'] for k, v in p['hero'].items()} == {'lib': ['quill'], 'post': ['mail'], 'guard': ['lamp'], 'imp': ['club'], 'printer': ['type'], 'rabbit': ['bell']}, p['hero']
hp = {k: v['max'] for k, v in p['hero'].items()}
assert hp == {'lib': 100, 'post': 95, 'guard': 135, 'imp': 105, 'printer': 100, 'rabbit': 100} and all(v['hp'] == v['max'] for v in p['hero'].values()), p['hero']
assert p['hero']['post']['spd'] > p['hero']['lib']['spd'] > p['hero']['guard']['spd'] and p['hero']['imp']['gold'] == 2 * p['hero']['lib']['gold'], p['hero']
assert p['none'] is False and all(s['used'] and not s['twice'] and s['again'] and s['cd'] > 5 for s in p['skill'].values()), p['skill']
s = p['skill']
assert s['roll']['safe'] and s['clock']['safe'] and not s['twin']['safe'], s                       # 구르는 동안과 시간이 멈춘 동안은 다치지 않음
assert s['roll']['moved'] > s['twin']['moved'] + 60 and s['wind']['pushed'] > 80, s
assert s['wind']['blots'] == s['clock']['blots'] == 0 and s['roll']['blots'] == s['twin']['blots'] == 1 and abs(s['clock']['pushed']) <= 1, s
assert 1.6 < p['twin'] < 2.4 and 1.8 < p['buff'] < 2.2, p
assert all(i['left'] == 0 for i in p['item'].values()) and p['item']['charm']['buff'] > 7 and p['item']['scroll']['up'] == 1 and p['item']['pouch']['coin'] > 20, p['item']
assert p['dodge'] == [True, True], p['dodge']
assert p['first']['n'] >= 10 and p['first']['min'] > 220 and p['first']['close'] >= 10, p['first']
assert p['crumbs'] == '300,4,false 360,2,false 500,4,false 500,5,true 700,6,false 700,7,false', p['crumbs']
assert p['cross']['bats'] == 108 and p['cross']['inside'] == 0 and p['cross']['past'] > 120, p['cross']

# 사건: 해내면 약속한 것을 받고, 못 해내도 잃는 것이 없음
q = next(r for r in out if r['do'] == 'quests')
assert q['names'] == {'quest': ['seal', 'books', 'worm', 'baby', 'cursed', 'shop'], 'relic': ['heart', 'moon', 'fox', 'star', 'mirror', 'thorn', 'sand', 'ledger']}, q['names']
q = q['out']
done = q['done']
assert all(v['ended'] and v['feats'] == 1 and v['said'] and v['arrow'] >= 1 for v in done.values()), done
assert done['seal']['still'] and done['seal']['crowd'] >= 12 and done['seal']['chest'] == 1 and done['seal']['left'] == 0, done['seal']
assert done['books']['up'] == 1 and done['books']['pend'] == 1, done['books']
assert done['worm']['ran'] and done['worm']['coin'] >= 60, done['worm']
assert done['baby']['wait'] and done['baby']['got'], done['baby']
assert done['cursed']['curse'] == 30 and done['cursed']['xp'] == 2 and done['cursed']['over'], done['cursed']
s = done['shop']
assert s['shown'] == 1 and s['mode'] == 'level' and s['poor'] is False and s['ok'] and s['gold'] == 20 and s['max'] == 15 and s['full'] and s['gone'], s
assert all(v == {'ended': True, 'feats': 0, 'foes': 0, 'hp': True, 'gold': 50, 'coin': 50, 'curse': 0, 'items': 0} for v in q['miss'].values()), q['miss']
assert q['late'] and q['plan'] == {'kinds': 6, 'four': True, 'shop': True, 'baby': True, 'ways': q['plan']['ways']} and q['plan']['ways'] > 50, (q['late'], q['plan'])
# 유물: [얻는 것, 잃는 것]
r = q['rel']
close = lambda a, b: abs(a - b) < .02
assert close(r['heart'][0], 1.6) and close(r['heart'][1], .5), r['heart']
assert r['moon'][:2] == [1, 2] and close(r['moon'][2], .9), r['moon']
assert r['fox'][:2] == [True, True] and close(r['fox'][2], .7) and r['fox'][3] == 0, r['fox']
assert r['star'][0] and close(r['star'][1], .7), r['star']
assert r['mirror'][0] == 2 and close(r['mirror'][1], .75) and r['mirror'][2], r['mirror']
assert r['thorn'] == [14, True, 40], r['thorn']
assert r['sand'][0] and close(r['sand'][1], .35) and r['sand'][2:] == [True, True], r['sand']
assert close(r['ledger'][0], 1.5) and r['ledger'][1] == 1, r['ledger']
assert q['deal'] == {'three': True, 'without': False, 'with': True}, q['deal']
assert q['gift'] == {'queen': [1, 3], 'candle': [1, 3], 'boss': [0, 0]}, q['gift']
for r in games:
    assert len(set(r['rel'])) == len(r['rel']) <= 2 and (not r['win'] or len(r['rel']) == 2), r

# 깊은 밤: 규칙이 하나씩 쌓임
d1 = next(r for r in out if r['do'] == 'deeps')['out']
lv0, *lvs = d1['level']
for n, v in enumerate(lvs, 1):
    assert close(v['hp'] / lv0['hp'], 1.25) and close(v['v'] / lv0['v'], 1.15 if n >= 3 else 1) and v['tea'] == (20 if n >= 4 else 40) and v['golems'] == (2 if n >= 5 else 1) and v['chests'] == 1, (n, v)
    assert v['score'] == int(lv0['score'] * (100 + n * 10) / 100) and v['gold'] == lv0['gold'] * (100 + n * 20) / 100, (n, v)
assert lv0['tea'] == 40 and lv0['golems'] == lv0['chests'] == 1 and lv0['gold'] == 150, lv0
for k, (at0, at1, at2) in d1['turn'].items():
    early = k in ('queen', 'candle')     # 앞의 두 보스. 급소를 맞기도 해서 남은 체력은 조금씩 다름
    assert at2 == [0, 1, 50] and all(v[:2] == [0, 0] and 5 < v[2] < 30 if early else v == at2 for v in (at0, at1)), (k, at0, at1, at2)
for k, v in d1['cast'].items():
    assert v['casts'] == 6 and v['hurts'] >= 2 and v['back'] and v['shot'] >= (8 if k == 'fox' else 10), (k, v)
assert d1['shades'] == [200, 200] and d1['scene'] == {'on': True, 'name': '먹물 사서', 'still': True, 'over': True, 'turn': ['가면이 깨졌어요', 'boss2', True], 'bot': False}, (d1['shades'], d1['scene'])
assert d1['pair'] == [2, True, True], d1['pair']
NONE = {'roll': 0, 'lv': 1, 'pend': 0, 'due': 0, 'holds': 2}
assert d1['kit'] == {'rice': NONE, 'luck': {**NONE, 'roll': 3}, 'book': {**NONE, 'lv': 3, 'pend': 2}, 'relic': {**NONE, 'due': 1, 'holds': 3}}, d1['kit']
assert d1['rice'] == ['play', 40, 1, 'play', 'down'] and d1['box'] == [1, 3], (d1['rice'], d1['box'])
# 끝없는 밤: 새벽 5초 뒤 여왕나방부터. 언젠가는 쓰러지고, 담았다 되살려도 그대로
ends = [r for r in out if r['do'] == 'endless']
for r in ends:
    print(f"끝없는 밤 ({r['stage']}, {r['deep']}단계): {r['secs']}초 · 보스 {r['rounds']}번 · 금화 {r['gold']}")
    assert r['over'] and r['secs'] > 10 and r['first'] == [5, 'queen', 1] and r['foes'] <= 420 and r['gold'] >= r['secs'] // 6 - 1 and (r['same'] == [] if r['secs'] > 26 else True), r
assert any(r['same'] == [] for r in ends), ends

# 3) 무기 세기: 단계마다 열네 가지의 평균과 견줘 너무 약하거나 세지 않음
table = {}
for l, e, t in LEVELS:
    dps = {k: mean(r['dps'] for r in out if r['do'] == 'weapon' and (r['k'], r['l'], r['e']) == (k, l, e)) for k in WEAPONS}
    avg = mean(dps.values())
    for k in WEAPONS:
        table.setdefault(k, []).append((dps[k], dps[k] / avg))
if SHOW:
    print('초당 피해 (평균 대비)   레벨 1 · 레벨 3 · 레벨 5 · 진화')
    for k, row in table.items():
        print(f'{k:7s}' + ''.join(f'{v:7.0f} {part:4.0%}' for v, part in row))
for k, row in table.items():
    assert all(.3 < part < 2 for _, part in row), (k, row)
    assert row[0][0] < row[1][0] < row[2][0] < row[3][0], (k, row)      # 키울수록 세짐

# 4) 하던 판 담기
kept = sorted((r for r in out if r['do'] == 'keep'), key=lambda r: r['t'])
for r in kept:
    assert not r['diff'] and r['had']['max'] == r['back']['max'] and r['had']['boss'] == r['back']['boss'], r
    assert abs(r['had']['gems'] - r['back']['gems']) <= 1, r             # 떨어져 있던 조각의 합도 그대로
    assert r['size'] < 6000 and r['foes'] > 0 and r['odd'] == 0, r
assert [bool(r['boss']) for r in kept if not r.get('quest')] == [False, True, True, True], [r['boss'] for r in kept]
assert all(r['doing'] == r['quest'] and r['worn'][:len(r['rel'])] == r['rel'] for r in kept if r.get('quest')), [(r['t'], r['doing'], r['worn']) for r in kept]     # 하던 사건과 가진 유물도 담김
print(f'OK sim_seogo ({took:.0f}초, 담은 판 {max(r["size"] for r in kept)}자)')
