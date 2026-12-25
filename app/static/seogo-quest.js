// 서고의 밤: 판 안의 사건과 유물의 규칙. seogo-sim.js의 한 걸음(step)이 부름. 그리기는 seogo-draw.js, 고르는 화면은 seogo.js
// - 사건: 여섯 가지 가운데 넷이 판마다 다른 차례로 나옴 (때는 seogo-sim.js의 EVENTS). 보스가 있으면 나오지 않고, 못 해내도 아무 일도 없음
// - 유물: 첫째와 둘째 보스를 잠재우면 셋 가운데 하나를 고름. 판이 끝날 때까지 가고, 얻는 것과 잃는 것이 함께 있음
'use strict';

/* ───────── 유물 ───────── */
/* n 이름, way 싸우는 방식, d 얻는 것, bad 잃는 것, ic 그림 */
const RELIC = {
    heart: { n: '잉크 심장', way: '한 방 승부', ic: 'rHeart', d: '모든 공격이 60% 세져요', bad: '최대 체력이 절반이 돼요' },
    moon: { n: '보름달 방석', way: '버티고 서기', ic: 'rMoon', d: '멈춰 서면 공격이 두 배 빨라져요', bad: '걸음이 10% 느려져요' },
    fox: { n: '여우불', way: '쉬지 않고 달리기', ic: 'rFox', d: '지나간 자리에 불길이 남아요', bad: '멈추면 공격이 30% 뜸해져요' },
    star: { n: '별 항아리', way: '누비며 줍기', ic: 'rStar', d: '조각을 주우면 별이 튀어 적을 맞혀요', bad: '줍는 거리가 30% 줄어요' },
    mirror: { n: '쌍거울', way: '둘러싸여 싸우기', ic: 'rMirror', d: '날리는 무기가 뒤로도 나가요', bad: '날리는 한 발이 25% 약해져요' },
    thorn: { n: '가시 책갈피', way: '부딪치며 싸우기', ic: 'rThorn', d: '맞으면 종이칼이 사방으로 퍼져요', bad: '차를 마셔도 절반만 차요' },
    sand: { n: '깨진 모래시계', way: '아슬아슬 피하기', ic: 'rSand', d: '적의 공격이 코앞에 오면 시간이 느려져요 (8초마다)', bad: '다시 뽑기를 못 써요' },
    ledger: { n: '욕심쟁이 장부', way: '금화 모으기', ic: 'rLedger', d: '가진 금화 10닢마다 공격이 1% 세져요', bad: '금화를 쓰면 그만큼 약해져요' },
};
const HOLDS = 2;                                                        // 한 판에 가지는 유물 (유물 상자를 챙겼으면 하나 더: holds)
const owns = k => G.rel.includes(k);
const throws = w => ['quill', 'plane', 'type', 'mail', 'scissors'].includes(w.k) && !(w.k === 'plane' && w.e);     // 날리는 무기 (종이 용은 날아다니지만 던지는 것이 아님)
/* 고를 것 셋. 쌍거울은 날리는 무기가 있을 때만 */
function relics() {
    const bag = Object.keys(RELIC).filter(k => !owns(k) && (k !== 'mirror' || G.w.some(throws))), out = [];
    while (out.length < 3) out.push(bag.splice(Math.random() * bag.length | 0, 1)[0]);
    return out;
}
function wear(k) {
    G.rel.push(k);
    G.offer = null;
    calc();
    breathe();
}
/* 도구를 합친 값(calc)에 유물을 더함 */
function boons(m) {
    if (owns('heart')) { m.dmg *= 1.6; m.max = Math.round(m.max * .5); }
    if (owns('moon')) m.spd *= .9;
    if (owns('star')) m.reach *= .7;
}
/* 공격이 나가는 빠르기: 0.25초 넘게 멈춰 서면 보름달 방석은 두 배, 여우불은 0.7배 */
const stood = () => G.still > .25;
const pace = () => stood() ? (owns('moon') ? 2 : 1) * (owns('fox') ? .7 : 1) : 1;
const wealth = () => owns('ledger') ? 1 + Math.floor(G.gold / 10) * .01 : 1;
const sips = v => Math.round(v * (owns('thorn') ? .5 : 1) * (deeper(4) ? .5 : 1));     // 차를 마시면 차는 만큼 (가시 책갈피와 목마른 밤은 절반)
const sip = v => { G.hp = Math.min(G.m.max, G.hp + sips(v)); };
/* 유물이 주는 피해: 적이 단단해지는 만큼 세짐 */
const might = v => v * tough(G.t);
/* 쌍거울: 방금 나간 것(bolts의 n번째부터)을 뒤로도 하나씩 */
function reflect(n) {
    for (let i = n, end = bolts.a.length; i < end; i++) {
        const s = bolts.a[i], b = bolts.get(), h = b.h || [];
        s.d *= .75;
        h.length = 0;
        Object.assign(b, s, { h, x: 2 * G.x - s.x, y: 2 * (G.y - 4) - s.y, vx: -s.vx, vy: -s.vy, a: s.a + Math.PI, twin: true });
    }
}
/* 별 항아리: 조각을 주운 자리에서 별 하나가 가까운 적에게 */
function toss() {
    let n = 0;
    for (const s of bolts.a) if (s.k === 'star') n++;
    if (n >= 16) return;     // 자석으로 한꺼번에 주워도 화면이 별로 덮이지 않게
    const e = pick(closest(6, 300));
    shot('star', e ? Math.atan2(e.y - G.y, e.x - G.x) + rnd(-.1, .1) : rnd(TAU), 430, might(45), 2, .9, 14);
    say.sound('star');
}
/* 가시 책갈피: 맞은 자리에서 종이칼이 사방으로 */
function spikes() {
    for (let i = 0; i < 14; i++) shot('knife', i / 14 * TAU, 400, might(42), 3, .62, 15);
    say.sound('swish');
}
/* 깨진 모래시계: 적의 공격이 곧 닿을 때인지 (날아오는 것, 터질 자리, 돌진) */
function brink() {
    for (const b of blots.a) if (hyp(b.x - G.x, b.y - G.y) < 66 && (G.x - b.x) * b.vx + (G.y - b.y) * b.vy > 0) return true;
    for (const z of traps.a) if (z.t < .45 && hyp(z.x - G.x, z.y - G.y) < z.r + 8) return true;
    for (const z of zones.a) if (z.t < z.w && z.t > z.w - .4 && inside(z, G.x, G.y, 6)) return true;
    for (const e of near(G.x, G.y, 96)) if (e.st === 2 && (e.k === 'crane' || e.k === 'gear' || e.b.boss)) return true;
    return false;
}
const LAG = 1.6, LAGGED = .35, AGAIN = 8;
const lag = () => G.lag > 0 ? LAGGED : 1;     // 적의 시간이 흐르는 빠르기

const fires = new Pool;     // 여우불이 지나간 자리
function charms(dt) {
    if (G.lag > 0) G.lag -= dt;
    if (owns('sand') && G.t - G.lagAt > AGAIN && brink()) { G.lag = LAG; G.lagAt = G.t; say.sound('slow'); }
    if (owns('fox') && G.still === 0 && hyp(G.x - G.fx, G.y - G.fy) > 25) {
        const f = fires.get();
        f.x = G.x; f.y = G.y + 16; f.t = 0; f.l = 3;
        G.fx = G.x; G.fy = G.y;
    }
    for (let i = fires.a.length - 1; i >= 0; i--) {
        const f = fires.a[i];
        f.t += dt;
        if (f.t > f.l) { fires.cut(i); continue; }
        for (const e of near(f.x, f.y, 28)) if (G.t >= e.c[5]) { e.c[5] = G.t + .32; hit(e, might(44), 0, 0, 'fox', true); }
    }
}

/* ───────── 사건 ───────── */
const SEAL_R = 104, SEAL_T = 20, CURSE = 30;     // 봉인의 반지름과 버틸 시간, 금지된 책이 펼쳐져 있는 시간
const away = p => hyp(p[0] - G.x, p[1] - G.y);
const aside = r => { const a = rnd(TAU); return [G.x + Math.cos(a) * r, G.y + Math.sin(a) * r]; };
/* n 이름, ic 그림, c 색, t 기다리는 시간(초), d 도감에 적을 말, say 시작할 때 알리는 말, bye 못 해냈을 때.
   go(q) 시작, tick(q, dt) 한 걸음(true면 끝), aim(q) 가야 할 곳, bar(q) 위쪽 한 줄 [이름, 남은 것, 찬 정도].
   q: { k, t 남은 시간, n 해낸 만큼, on 시작했는지, p 자리들 } */
const QUEST = {
    seal: {
        n: '봉인 지키기', ic: 'pillar', c: '#ffd27a', t: 25, d: '바닥의 봉인 안에서 20초를 버티면 상자가 나오고 둘레의 적이 사라져요', say: '봉인 지키기: 빛나는 원 안에서 버티세요', bye: '봉인이 다시 잠들었어요',
        go(q) { q.p = [aside(210)]; },
        tick(q, dt) {
            if (away(q.p[0]) > SEAL_R) return false;
            q.t += dt;     // 안에 있는 동안에는 기다리는 시간이 줄지 않음
            if (!q.on) { q.on = 1; surround(12 + G.t / 24 | 0); }
            if ((q.n += dt) < SEAL_T) return false;
            const [x, y] = q.p[0];
            burst(x, y, 240, '#ffd27a');
            for (const e of near(x, y, 230).slice()) hit(e, e.k === 'golem' ? e.mh * .5 : 1e6, 0, 0, 'eraser', true);
            gift('chest', x, y);
            say.toast('봉인을 지켜 냈어요');
            return true;
        },
        aim: q => away(q.p[0]) > SEAL_R * .6 ? [q.p[0]] : [],
        bar: q => away(q.p[0]) > SEAL_R ? ['봉인 안으로', `${Math.ceil(q.t)}초`, q.n / SEAL_T] : ['봉인 지키기', `${Math.ceil(SEAL_T - q.n)}초 남음`, q.n / SEAL_T],
    },
    books: {
        n: '잃어버린 책 찾기', ic: 'lost', c: '#7fd4ff', t: 40, d: '화살표를 따라 40초 안에 책 세 권을 모두 주우면 레벨이 하나 올라요', say: '잃어버린 책 세 권을 찾아 주세요', bye: '책은 다음에 다시 찾아요',
        go(q) { const o = rnd(TAU); q.p = [0, 1, 2].map(i => { const a = o + i * TAU / 3 + rnd(-.4, .4), r = rnd(280, 380); return [G.x + Math.cos(a) * r, G.y + Math.sin(a) * r]; }); },
        tick(q) {
            const i = q.p.findIndex(p => away(p) < 36);
            if (i < 0) return false;
            burst(...q.p[i], 40, '#bfe8ff');
            q.p.splice(i, 1);
            q.n++;
            say.sound('pick');
            if (q.p.length) return false;
            gain((G.need - G.xp) / G.m.xp / (G.curse > 0 ? 2 : 1) + .01);
            say.toast('책을 모두 찾았어요. 레벨이 하나 올라요');
            return true;
        },
        aim: q => q.p,
        bar: q => [`잃어버린 책 ${q.n}/3`, `${Math.ceil(q.t)}초`, q.t / 40],
    },
    worm: {
        n: '황금 책벌레 쫓기', ic: 'goldworm', c: '#ffd27a', t: 20, d: '달아나는 황금 책벌레를 20초 안에 잡으면 금화 60닢이 쏟아져요', say: '황금 책벌레다! 달아나기 전에 잡으세요', bye: '황금 책벌레가 숨어 버렸어요',
        go(q) { q.p = [aside(170)]; },
        tick(q) {
            const e = q.id && foes.a.find(e => e.id === q.id);
            if (e && !e.dead) { q.p[0][0] = e.x; q.p[0][1] = e.y; q.n = e.hp / e.mh; return false; }
            if (q.id) return true;     // 잡았음 (die가 금화를 쏟음)
            const w = spawn('gold', ...q.p[0]);
            if (!w) return true;
            q.id = w.id;
            if (q.n) w.hp *= q.n;
            return false;
        },
        end(q) { for (const e of foes.a) if (e.id === q.id) e.dead = e.gone = true; },
        aim: q => q.p,
        bar: q => ['황금 책벌레', `${Math.ceil(q.t)}초`, q.t / 20],
    },
    baby: {
        n: '아기 유령 데려다주기', ic: 'baby', c: '#9fe3ff', t: 40, d: '길 잃은 아기 유령을 석등까지 데려다주면 끝까지 따라다니며 조각을 주워 줘요', say: '길 잃은 아기 유령을 석등까지 데려다주세요', bye: '아기 유령은 혼자 돌아갔어요',
        go(q) { const p = aside(150), a = Math.atan2(p[1] - G.y, p[0] - G.x) + rnd(-.8, .8); q.p = [p, [p[0] + Math.cos(a) * 620, p[1] + Math.sin(a) * 620]]; },
        tick(q, dt) {
            const [b, l] = q.p, home = hyp(b[0] - l[0], b[1] - l[1]), d = away(b);
            q.on = d < 150 ? 1 : 0;     // 멀어지면 그 자리에서 기다림
            const to = home < 150 ? l : q.on && d > 40 ? [G.x, G.y] : null;
            if (to) { const r = hyp(to[0] - b[0], to[1] - b[1]) || 1, v = Math.min(r, 138 * dt); b[0] += (to[0] - b[0]) / r * v; b[1] += (to[1] - b[1]) / r * v; }
            q.n = clamp(1 - home / 620, 0, 1);
            if (home > 34) return false;
            G.baby = { x: b[0], y: b[1], t: 0, to: null };
            burst(l[0], l[1], 80, '#9fe3ff');
            say.toast('아기 유령이 고맙다며 따라다녀요');
            return true;
        },
        aim: q => q.on ? [q.p[1]] : [q.p[0]],
        bar: q => [q.on ? '석등까지 데려다주기' : '아기 유령에게 가기', `${Math.ceil(q.t)}초`, q.n],
    },
    cursed: {
        n: '금지된 책', ic: 'cursed', c: '#c79bff', t: 17, d: '밟으면 30초 동안 적이 두 배로 몰려오고 경험치도 두 배로 받아요', say: '금지된 책이 나타났어요. 밟으면 펼쳐져요', bye: '금지된 책이 사라졌어요',
        go(q) { q.p = [aside(165)]; },
        tick(q) {
            if (away(q.p[0]) > 40) return false;
            G.curse = CURSE;
            burst(...q.p[0], 130, '#b05cff');
            G.shake = 7;
            say.toast('30초 동안 적도 경험치도 두 배예요');
            say.sound('boss');
            return true;
        },
        aim: q => q.p,
        bar: q => ['금지된 책', `밟으면 펼쳐져요 ${Math.ceil(q.t)}초`, q.t / 17],
    },
    shop: {
        n: '떠돌이 상인', ic: 'merchant', c: '#ffd27a', t: 30, d: '이 판에서 모은 금화로 물건을 하나 살 수 있어요. 쓴 금화는 판이 끝나도 못 받아요', say: '떠돌이 상인이 왔어요. 다가가면 물건을 보여 줘요', bye: '떠돌이 상인이 길을 떠났어요',
        go(q) { q.p = [aside(170)]; },
        tick(q) { if (away(q.p[0]) < 46) G.door = true; return false; },     // 물건을 고르거나 안 산다고 하면 끝남 (sell)
        aim: q => q.p,
        bar: q => ['떠돌이 상인', `${Math.ceil(q.t)}초`, q.t / 30],
    },
};
/* 이 판에 나올 사건 넷. 상인은 금화가 모인 뒤에, 아기 유령은 오래 따라다닐 수 있게 마지막 전에 */
function draft() {
    for (;;) {
        const bag = Object.keys(QUEST), out = [];
        while (out.length < 4) out.push(bag.splice(Math.random() * bag.length | 0, 1)[0]);
        const shop = out.indexOf('shop');
        if ((shop < 0 || shop > 1) && out[3] !== 'baby') return out;
    }
}
const BOSS_AT = EVENTS.filter(e => e[1] === 'queen' || e[1] === 'candle' || e[1] === 'boss').map(e => e[0]);
/* 미뤄 둔 사건: 보스나 앞 사건이 끝나면 시작함. 다음 보스 전에 끝낼 시간이 없으면 건너뜀 */
function openQuest() {
    if (G.late === null || G.boss || G.quest || G.curse > 0) return;
    const k = G.plan[G.late], next = BOSS_AT.find(t => t > G.t) || RUN, need = { seal: 34, cursed: 47 }[k] || QUEST[k].t;
    G.late = null;
    if (next - G.t < need) return;
    const q = G.quest = { k, t: QUEST[k].t, n: 0, on: 0, p: [], id: 0 };
    QUEST[k].go(q);
    say.toast(QUEST[k].say);
    say.sound('quest');
}
/* 사건을 거둠. done: 해냄, quiet: 아무 말 없이 (보스가 깨어날 때) */
function endQuest(done, quiet = false) {
    const q = G.quest, Q = QUEST[q.k];
    G.quest = null;
    G.door = false;
    if (Q.end) Q.end(q);
    if (done) { G.feats++; if (q.k !== 'cursed') say.sound('win'); } else if (!quiet) say.toast(Q.bye);
}
function quests(dt) {
    if (G.curse > 0 && (G.curse -= dt) <= 0) say.toast('금지된 책이 덮였어요');
    openQuest();
    const q = G.quest;
    if (!q) return;
    q.t -= dt;
    if (QUEST[q.k].tick(q, dt)) endQuest(true);
    else if (q.t <= 0 && !G.door) endQuest(false);
}
/* 아기 유령: 가까운 조각으로 날아가 모아서 보내 줌 */
function helper(dt) {
    const b = G.baby;
    if (!b) return;
    b.t += dt;
    if ((b.think = (b.think || 0) - dt) < 0) {
        b.think = .25;
        b.to = null;
        let best = 250;
        for (const g of gems.a) { if (g.p || hyp(g.x - G.x, g.y - G.y) > 230) continue; const d = hyp(g.x - b.x, g.y - b.y); if (d < best) { best = d; b.to = [g.x, g.y]; } }
    }
    const [x, y] = b.to || [G.x - G.face * 34, G.y - 14], dx = x - b.x, dy = y - b.y, d = hyp(dx, dy), v = Math.min(d, (d > 320 ? 640 : 210) * dt);
    if (d > 1) { b.x += dx / d * v; b.y += dy / d * v; }
    if (b.to && d < 24) { for (const g of gems.a) if (!g.p && hyp(g.x - b.x, g.y - b.y) < 46) g.p = 60; b.to = null; }
}
/* 황금 책벌레: 가까이 가면 달아나고, 멀어지면 돌아보며 기다림. 달리다가 잠깐씩 지침 */
MOVE.gold = (e, dt, dx, dy, d) => {
    const tired = e.age % 3 > 2.2;
    if (d > 290 || tired) { mvx *= .02; mvy *= .02; return; }
    const a = Math.atan2(-dy, -dx) + Math.sin(e.age * 2.3 + e.id) * .7, v = e.b.v;
    mvx = Math.cos(a) * v;
    mvy = Math.sin(a) * v;
    if ((e.tm -= dt) < 0) { e.tm = 1.1; gem(e.x, e.y, 1, true); }
};

/* ───────── 상인 ───────── */
const GOODS = {
    tea: { n: '따끈한 찻주전자', ic: 'tea', cost: 80, d: () => `체력을 ${sips(100) < 100 ? '절반쯤' : '모두'} 채우고 최대 체력이 15 늘어요`, buy() { G.brew++; calc(); sip(G.m.max - G.hp); } },
    box: { n: '수상한 상자', ic: 'chest', cost: 150, d: () => '카드를 하나 더 골라요', buy() { G.pend++; G.chests++; G.boxes++; } },
    stone: { n: '비법 숫돌', ic: 'stone', cost: 320, d: () => `가장 많이 때린 ${weaponName(favorite())}의 피해가 25% 늘어요`, buy() { G.forge = favorite(); } },
};
const favorite = () => G.w.map(w => w.k).sort((a, b) => (G.dmg[b] || 0) - (G.dmg[a] || 0))[0];
const weaponName = k => weapon(k) && weapon(k).e ? WEAP[k].en : WEAP[k].n;
/* 하나를 사거나(k) 그냥 보냄(없음) */
function sell(k) {
    const o = GOODS[k];
    if (o && G.gold < o.cost) return false;
    if (o) { G.gold -= o.cost; o.buy(); }
    endQuest(!!o);
    breathe();
    return true;
}

/* ───────── 한 걸음에 한 번씩 ───────── */
function extras(dt) {
    charms(dt);
    helper(dt);
    quests(dt);
    moveZones(dt * lag());
}
/* 유물이나 상인 앞에서 멈춰 고를 차례인지. 고르기 화면을 열었으면 true */
function pausing(dt) {
    if (G.due > 0 && (G.wait -= dt) <= 0) {
        G.due--;
        G.wait = .5;
        G.offer = relics();
        if (G.bot) wear(G.taste ? G.taste(G.offer) : pick(G.offer)); else { G.mode = 'level'; say.relic(); }
        return true;
    }
    if (G.door) {
        G.door = false;
        if (G.bot) { sell(G.hp < G.m.max * .5 && G.gold >= 80 ? 'tea' : ['stone', 'box', 'tea'].find(k => G.gold >= GOODS[k].cost)); } else { G.mode = 'level'; say.shop(); }
        return true;
    }
    return false;
}
/* 위쪽 한 줄에 보일 것 { n 이름, left 남은 것, part 찬 정도, c 색 }. 없으면 null */
function goal() {
    const q = G.quest;
    if (q) { const [n, left, part] = QUEST[q.k].bar(q); return { n, left, part, c: QUEST[q.k].c }; }
    return G.curse > 0 ? { n: '적도 경험치도 두 배', left: `${Math.ceil(G.curse)}초`, part: G.curse / CURSE, c: QUEST.cursed.c } : null;
}
const aims = () => G.quest ? [...QUEST[G.quest.k].aim(G.quest)] : [];     // 가야 할 곳들

/* ───────── 담아 두기 ───────── 자리는 주인공에게서 떨어진 만큼으로 */
function packMore() {
    const q = G.quest;
    return {
        rel: [...G.rel], due: G.due, offer: G.offer, plan: [...G.plan], late: G.late, feats: G.feats, brew: G.brew, forge: G.forge, baby: G.baby ? 1 : 0, curse: near1(Math.max(0, G.curse)),
        quest: q ? { k: q.k, t: near1(q.t), n: Math.round(q.n * 100) / 100, on: q.on, p: q.p.map(p => [Math.round(p[0] - G.x), Math.round(p[1] - G.y)]) } : null,
    };
}
/* 사건과 유물이 생기기 전에 담은 판에는 이 칸들이 없음. 모르는 이름이 있으면 false */
function unpackMore(s) {
    const known = (list, table) => Array.isArray(list) && list.every(k => typeof k === 'string' && Object.hasOwn(table, k));
    const { rel = [], due = 0, offer = null, plan = G.plan, late = null, feats = 0, brew = 0, forge = '', baby = 0, curse = 0, quest = null } = s;
    if (!known(rel, RELIC) || rel.length > holds() || (offer && !known(offer, RELIC)) || !known(plan, QUEST) || plan.length !== 4 || (forge && !WEAP[forge]) || (quest && (!Object.hasOwn(QUEST, quest.k) || !Array.isArray(quest.p)))) return false;
    Object.assign(G, { rel: [...rel], due, offer, plan: [...plan], late, feats, brew, forge, curse, baby: baby ? { x: -34, y: -14, t: 0, to: null } : null, quest: quest ? { ...quest, p: quest.p.map(p => [...p]), id: 0 } : null });
    return true;
}
