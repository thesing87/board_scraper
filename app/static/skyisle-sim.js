// 구름섬 날씨지기: 싸움 한 판의 셈 (화면을 만지지 않음, 그래서 tests/sim_skyisle.py가 빨리 돌려 볼 수 있음). 규칙표는 skyisle-rules.js, 길은 skyisle-roads.js
// 화면은 new War(이어서 할 것, 섬, tell)을 만들어 step(초)을 부르고, 보이고 들려줄 일은 tell(이름, 내용)으로 받음
'use strict';

const REST = 14;                                     // 무리와 무리 사이에 쉬는 시간(초)
const GAP = { cloud: .95, spark: .45, fog: 1.1, hail: 1.5, frog: 1.05, parasol: 1.35, stack: 2, whale: 1, turtle: 1, beetle: 1.25, bat: .8, boar: 1, ball: 1.6, jelly: 1.3, mammoth: 1, mimic: 1.3, twist: 1.5, king: 1 };      // 같은 적이 잇달아 나오는 사이
const LEAP = { rest: .75, air: .45, far: 36 };       // 웅덩이개굴: 쉬고, 뛰는 시간, 뛰는 거리
const FADE = [3.2, 1.3];                             // 안개도둑: 보이는 시간, 안개가 된 시간

const DASH = { every: 9, ready: .9, go: 1.5, v: 4.6 };   // 천둥멧돼지: 발을 구르는 시간, 달리는 시간과 빠르기
const COLD = { every: 11, long: 3.6, slow: .5 };     // 눈보라매머드의 눈보라
const ROD = { every: 8, stun: 1.8, fast: .3, thrill: 4 };      // 번개 바위: 번개 치는 날 벼락이 떨어지는 사이, 멈추는 시간, 늘 빨라지는 몫, 번개 친구가 신나는 시간
const SLIDE = 1.5;                                   // 얼음길에서 빨라지는 만큼
const TURN = 4;                                      // 변덕구름이 날씨를 바꿔 입는 사이
const WHIRL = { r: 66, v: 1.35 };                    // 꼬마태풍: 휩쓰는 거리, 빨라지는 만큼
const WARP = .6;                                     // 회오리로 건너뛰는 시간
const KING = { every: 8, dim: 5.5, stun: 2.2, gale: 3.5, v: 1.4 };      // 먹구름대왕: 재주의 사이, 폭풍의 눈을 가리는 시간, 친구가 멈추는 시간, 돌풍이 부는 시간과 빨라지는 만큼
const ROLL = 150, LEAF = .95, FAST = .6;             // 번개 구슬의 빠르기, 부메랑이 갔다 오는 시간, 신난 친구가 빨라지는 몫
const GROUND = { pool: true, roll: true, hop: true };      // 땅으로만 가는 공격

/* 길: 점을 4칸마다 다시 놓아 두고 거리로 자리를 찾음 */
const STEP = 4, PATHS = {};
function pathsOf(map) {
    return PATHS[map] ||= ROADS[map].ways.map(way => {
        const p = [], jump = [];                     // jump: 회오리를 타는 곳 (끊긴 곳 바로 앞까지의 거리)
        let left = 0;
        for (let i = 0; i + 3 < way.length; i += 2) {
            const [x, y, X, Y] = way.slice(i, i + 4), l = Math.hypot(X - x, Y - y);
            if ((ROADS[map].gates || []).some(g => Math.hypot(g[0] - x, g[1] - y) < 3 && Math.hypot(g[2] - X, g[3] - Y) < 3)) { p.push([x, y]); jump.push((p.length - 1) * STEP); left = 0; continue; }
            for (; left < l; left += STEP) p.push([x + (X - x) * left / l, y + (Y - y) * left / l]);
            left -= l;
        }
        p.push(way.slice(-2));
        return { p, jump, long: (p.length - 1) * STEP, ice: p.map(([x, y]) => (ROADS[map].ice || []).some(([X, Y, r]) => Math.hypot(x - X, y - Y) < r)) };
    });
}
/* 거리 s의 자리와 나아가는 쪽 [x, y, dx, dy] */
function spotOn(path, s, side = 0) {
    const q = Math.max(0, Math.min(path.p.length - 1.001, s / STEP));
    let i = Math.floor(q);
    if (path.jump.includes(i * STEP)) {              // 끊긴 곳의 가운데에는 아무도 없음
        const far = q - i > .5, [a, b] = far ? [i + 1, i + 2] : [i - 1, i], [x, y] = path.p[far ? a : b], [x0, y0] = path.p[a], [x1, y1] = path.p[b], l = Math.hypot(x1 - x0, y1 - y0) || 1, dx = (x1 - x0) / l, dy = (y1 - y0) / l;
        return [x - dy * side, y + dx * side, dx, dy];
    }
    const [x, y] = path.p[i], [X, Y] = path.p[i + 1], l = Math.hypot(X - x, Y - y) || 1, dx = (X - x) / l, dy = (Y - y) / l;
    return [x + (X - x) * (q - i) - dy * side, y + (Y - y) * (q - i) + dx * side, dx, dy];
}

class War {
    static fresh(stage, isle, five = stageOf(stage).team, who = 'hani') {
        const S = stageOf(stage);
        return { v: 1, stage, five, who, w: 0, hp: springOf(isle), gold: S.gold + isle.jar * 20, cards: null, team: [], open: [], calls: 0, called: null, hero: null, skill: 0, kills: 0, secs: 0, seed: Math.floor(Math.random() * 2 ** 31), ...S.endless && { gifts: [] } };
    }
    constructor(d, isle, tell = () => {}) {
        this.stage = d.stage; this.S = stageOf(d.stage); this.M = ROADS[this.S.map]; this.paths = pathsOf(this.S.map);
        this.isle = isle; this.tell = tell; this.seed = d.seed;
        this.five = Array.isArray(d.five) && d.five.length > 2 && d.five.every(k => FRIEND[k]) ? d.five : this.S.team;      // 함께 온 친구
        this.who = HEROES[d.who] ? d.who : 'hani'; this.H = HEROES[this.who];
        this.gifts = this.S.endless && Array.isArray(d.gifts) ? d.gifts.filter(k => GIFT[k]) : []; this.gifted();
        this.w = d.w; this.max = springOf(isle) + this.gift('heal') * 5; this.hp = Math.min(d.hp, this.max); this.gold = d.gold;
        this.calls = d.calls; this.called = d.called; this.kills = d.kills; this.secs = d.secs;
        this.phase = 'ready'; this.rest = REST; this.t = 0; this.ids = 0; this.win = false;
        this.foes = []; this.shots = []; this.queue = []; this.pick = null;
        this.dim = 0; this.gale = 0;                  // 폭풍의 눈이 가려진 시간, 돌풍이 부는 시간
        this.low = Math.max(this.M.goal[1] + 60, ...this.M.pads.map(p => p[1] + 60));      // 영웅이 내려갈 수 있는 데
        this.zones = []; this.orbs = []; this.leaves = []; this.wall = null; this.cold = 0; this.boltAt = ROD.every;      // 웅덩이·눈밭, 구슬, 부메랑, 눈사람, 눈보라가 남은 시간, 다음 벼락까지
        this.pads = this.M.pads.map(([x, y], i) => ({ i, x, y, vine: this.M.vines.indexOf(i) >= 0 && this.M.vines.indexOf(i) < (this.S.vines || 0) && !d.open.includes(i), rod: (this.M.rods || []).indexOf(i) >= 0 && this.M.rods.indexOf(i) < (this.S.rods || 0), mate: null }));
        const [hx, hy] = d.hero || [this.M.goal[0] + 34, this.M.goal[1] - 58];
        this.hero = { x: hx, y: hy, tx: hx, ty: hy, wait: 0, skill: d.skill, side: 1, hit: -9 };
        for (const [k, stage, end, pad] of d.team) this.stand(k, stage, end, this.pads[pad]);
        this.cards = d.cards;
        if (!this.cards) { const l = [...this.five]; this.cards = [0, 1, 2].map(() => l.splice(Math.floor(this.rnd() * l.length), 1)[0]); }      // 처음 셋은 서로 다르게
        this.lone();
        this.keep();
    }
    rnd() { this.seed = Math.imul(this.seed, 1103515245) + 12345 & 0x7fffffff; return (this.seed >> 8) % 65536 / 65536; }
    get mates() { return this.pads.map(p => p.mate).filter(Boolean); }
    get wave() { return this.w < this.S.waves.length ? waveOf(this.S.waves[this.w]) : null; }
    get sky() { const n = this.wave; return this.called || (n ? n.sky : 'sun'); }
    get power() { return powerOf(this.stage, this.w); }
    get tough() { return 3 + (this.S.endless ? this.w : this.stage) * .9; }      // 껍데기가 튕겨 내는 만큼

    /* ───────── 폭풍의 눈 ───────── 무리마다 다음 자리로 옮겨 감 */
    eyeAt(w) { const l = this.S.eye && this.M.eyes; return l && w < this.S.waves.length ? l[(w + (this.S.endless ? 0 : this.stage)) % l.length] : null; }
    get eye() { return this.eyeAt(this.w); }
    inEye(m) { const c = this.eye; return !!c && !(this.dim > 0) && Math.hypot(m.x - c[0], m.y - c[1]) <= EYE.r; }

    /* ───────── 끝없는 하늘의 선물 ───────── */
    gift(k) { return this.gifts.filter(q => q === k).length; }
    gifted() { this.far = 1 + this.gift('reach') * .1; this.quick = this.gift('speed') * .12; this.dull = .94 ** this.gift('slow'); this.wide = {}; }
    get due() { const n = this.gifts.length + 1; return this.S.endless && this.phase === 'ready' && this.w >= n * ENDLESS.gift ? giftsAt(this.stage, n) : null; }      // 고를 선물 셋
    take(k) {
        if (!this.due?.includes(k)) return false;
        this.gifts.push(k); this.gifted();
        if (k === 'heal') { this.max += 5; this.hp += 5; }
        if (k === 'jar') this.gold += rainOf(this.w);
        this.lone(); this.keep(); this.tell('gift', k);
        return true;
    }
    get callsMax() { return callsOf(this.isle) + this.gift('call') * 2; }
    get heroMore() { return 1 + this.isle.kite * .3 + this.gift('hero') * .6; }
    get skillWait() { return Math.max(10, skillWait(this.isle, this.who) - this.gift('hero') * 3); }

    /* ───────── 이어서 하기 ───────── 무리가 오기 바로 앞의 모습을 둠 (싸우다 나가면 그 무리부터 다시) */
    keep() {
        const h = this.hero;
        this.kept = { v: 1, stage: this.stage, five: this.five, who: this.who, w: this.w, hp: this.hp, gold: this.gold, cards: [...this.cards], team: this.pads.filter(p => p.mate).map(({ i, mate: m }) => [m.k, m.stage, m.end, i]), open: this.pads.filter(p => !p.vine && this.M.vines.includes(p.i)).map(p => p.i),
            calls: this.calls, called: this.called, hero: [Math.round(h.x), Math.round(h.y)], skill: Math.round(h.skill * 10) / 10, kills: this.kills, secs: Math.round(this.secs), seed: this.seed, ...this.S.endless && { gifts: [...this.gifts] } };
    }
    data() { if (this.phase === 'ready') this.keep(); return this.kept; }
    result() { return { stage: this.stage, waves: this.w, hp: this.hp, win: this.win, kills: this.kills, secs: Math.round(this.secs) }; }

    /* ───────── 친구 부르기·겹치기 ───────── */
    draw() {
        const l = this.five, one = k => this.mates.filter(m => m.k === k && !m.stage).length % 2 ? 1.6 : 1, sum = l.reduce((n, k) => n + one(k), 0);      // 짝을 기다리는 친구가 조금 더 잘 나옴
        let q = this.rnd() * sum;
        return l.find(k => (q -= one(k)) < 0) || l[0];
    }
    stand(k, stage, end, pad) {
        const m = { id: ++this.ids, k, stage, end, pad, x: pad.x, y: pad.y, wait: .4, stun: 0, thrill: 0, n: 0, side: 1, hit: -9, born: this.t };
        pad.mate = m;
        if (stage === 2 && end === null) this.pick = m;
        return m;
    }
    form(m) { const A = formOf(m.k, m.stage, m.end ?? 0); return this.far === 1 ? A : this.wide[A.pic] ||= { ...A, r: Math.round(A.r * this.far) }; }
    fits(k, stage, pad) { return !pad.vine && (!pad.mate || pad.mate.k === k && pad.mate.stage === stage && stage < 2); }
    place(i, pad) {
        const k = this.cards[i], cost = FRIEND[k].cost;
        if (this.phase === 'over' || this.gold < cost || !this.fits(k, 0, pad)) return false;
        this.gold -= cost;
        if (pad.mate) this.grow(pad.mate); else this.tell('come', this.stand(k, 0, null, pad));
        this.cards[i] = this.draw();
        this.lone();
        return true;
    }
    reroll() {
        if (this.phase === 'over' || this.gold < REROLL) return false;
        this.gold -= REROLL;
        const was = this.cards.join();
        for (let n = 0; n < 6 && (n === 0 || this.cards.join() === was); n++) this.cards = [0, 1, 2].map(() => this.draw());
        this.tell('reroll');
        return true;
    }
    grow(m) {
        m.stage++; m.wait = .5; m.n = 0; m.born = this.t; m.stun = 0;
        if (m.stage === 2) { m.end = null; this.pick = m; }
        this.tell('grow', m);
    }
    choose(end) { const m = this.pick; if (!m) return; m.end = end; m.born = this.t; this.pick = null; this.lone(); this.tell('bloom', m); }
    /* 끌어다 놓기: 빈 자리면 옮기고, 같은 모습이면 겹치고, 다른 친구면 자리를 바꿈 */
    drop(m, pad) {
        if (pad === m.pad || pad.vine || this.phase === 'over') return false;
        const o = pad.mate, from = m.pad;
        if (o && o.k === m.k && o.stage === m.stage && m.stage < 2) { from.mate = null; this.grow(o); this.lone(); return 'grow'; }
        const go = (a, p) => { a.pad = p; a.x = p.x; a.y = p.y; a.wait = Math.max(a.wait, .8); p.mate = a; };
        from.mate = null;
        if (o) go(o, from);
        go(m, pad);
        this.lone();
        this.tell('move', m);
        return 'move';
    }
    sell(m) { m.pad.mate = null; const v = worth(m.k, m.stage); this.gold += v; if (this.pick === m) this.pick = null; this.lone(); this.tell('sell', { ...m, v }); return v; }
    clear(pad) { if (!pad.vine || this.gold < VINE || this.phase === 'over') return false; this.gold -= VINE; pad.vine = false; this.tell('clear', pad); return true; }
    /* 산들담비가 북돋거나 번개 바위에 선 친구는 빨라짐 */
    lone() { const l = this.mates, c = l.filter(m => this.form(m).cheer && m.end !== null); for (const m of l) m.fast = 1 + (c.some(o => o !== m && Math.hypot(o.x - m.x, o.y - m.y) <= CHEER_R) ? FRIEND.wind.ends[1].cheer : 0) + (m.pad.rod ? ROD.fast : 0); }

    /* ───────── 날씨와 무리 ───────── */
    callSky(k) { if (this.calls >= this.callsMax || k === this.sky || this.phase === 'over') return false; this.calls++; this.called = k; this.tell('sky', k); return true; }
    begin() {
        if (this.phase !== 'ready' || this.pick || this.due) return false;
        if (this.w) { const bonus = Math.ceil(this.rest); this.gold += bonus; if (bonus > 1) this.tell('early', bonus); }
        this.keep();
        this.phase = 'fight';
        let at = .3, way = this.w % this.paths.length;
        for (const { k, n, chief } of this.wave.list) {
            for (let i = 0; i < n; i++) { this.queue.push({ at, k, chief, way: way++ % this.paths.length }); at += GAP[k] * (chief ? 2.4 : 1); }
            at += 1;
        }
        this.clock = 0;
        this.boltAt = ROD.every * .6;
        this.tell('wave', this.w);
        return true;
    }
    enter({ k, chief, way }, s = 0, hp = 1) {
        const F = FOE[k], most = this.power * F.hp * (chief ? CHIEF.hp : 1) * hp;
        const f = { id: ++this.ids, k, F, chief, way, path: this.paths[way], s, side: F.boss ? 0 : (this.rnd() - .5) * 18, hp: most, most, z: chief ? CHIEF.z : 1, slow: 0, slowT: 0, stop: 0, air: 0, soak: 0, soakT: 0, burn: 0, burnT: 0, mend: 0, skill: k === 'whale' || k === 'king' ? 5 : 7, sky: F.sky || (k === 'mimic' ? SKIES[Math.floor(this.rnd() * 5)] : k === 'king' ? 'bolt' : null), turn: TURN, turns: 0, swept: 0, warp: 0, guard: (F.guard || 0) * (chief ? 2 : 1), roll: 0, dash: 0, cracked: false, fade: this.rnd() * FADE[0], leap: this.rnd() * LEAP.rest, hit: -9, x: 0, y: 0, dx: 0, dy: 1 };
        [f.x, f.y, f.dx, f.dy] = spotOn(f.path, s, f.side);
        this.foes.push(f);
        return f;
    }

    /* ───────── 맞히기 ───────── */
    open(f) { return f.hp > 0 && !f.faded && !(f.warp > 0) && f.s > 4; }
    reach(x, y, r, ground = false) { return this.foes.filter(f => this.open(f) && !(ground && f.F.fly) && Math.hypot(f.x - x, f.y - y) <= r + (f.F.boss ? 20 : 6)); }
    /* (x, y)에서 a 쪽으로 곧게 뻗은 줄에 걸린 적 */
    along(x, y, a, long, wide) { const c = Math.cos(a), s = Math.sin(a); return this.foes.filter(f => { if (!this.open(f)) return false; const dx = f.x - x, dy = f.y - y, q = dx * c + dy * s, big = f.F.boss ? 16 : 5; return q > -big && q < long + big && Math.abs(dx * s - dy * c) < wide + big; }); }
    /* 여럿이 한 줄에 걸리는 쪽 (비슷하면 앞에 선 적 쪽) */
    line(m, l, long, wide) { let best = 0, a = 0; for (const f of l.slice(0, 7)) { const b = Math.atan2(f.y - m.y, f.x - m.x), n = this.along(m.x, m.y, b, long, wide).length; if (n > best) { best = n; a = b; } } return a; }
    /* 노리는 차례: 샘에 가까운 순서. 이기는 기운이면 먼저, 지는 기운이면 나중. 눈 친구는 튼튼한 것부터 */
    aim(m, l) {
        const rank = f => { const q = versus(skyOf(m.k), f.sky); return (FRIEND[m.k].heavy ? f.hp / this.power * 60 : 0) + f.s - f.path.long + (q > 1 ? 70 : q < 1 ? -70 : 0); };
        return l.sort((a, b) => rank(b) - rank(a));
    }
    force(m, A) { return A.hit * (1 + this.isle.nest * .05) * (1 + this.gift('power') * .15 + this.gift(skyOf(m.k)) * .3) * (this.inEye(m) ? 1 + EYE.more : 1) * (skyOf(m.k) === this.sky ? blessOf(this.isle, !!this.called) : 1); }
    hurt(f, v, sky, quiet = false, pierce = false) {
        if (f.hp <= 0) return;
        if (f.guard > 0 && !quiet) { f.guard--; f.hit = this.t; this.tell('guard', f); return; }
        const q = versus(sky, f.sky);
        v *= q * (f.soakT > 0 ? 1 + f.soak : 1) * (f.F.boss || f.chief ? 1 + this.gift('chief') * .35 : 1);
        if (f.F.armor && !f.cracked && !pierce) v = Math.max(v * .3, v - this.tough * (f.F.armor / .3));
        if (f.shell > 0) v *= .2;
        f.hp -= v;
        f.hit = this.t;
        if (!quiet) this.tell('hit', { f, v, q });
        if (f.hp <= 0) this.fell(f);
    }
    fell(f) {
        f.hp = 0;
        this.kills++;
        let pay = f.child ? 1 : f.chief ? FOE[f.k].pay * CHIEF.pay : FOE[f.k].pay;
        if (!f.child) for (const m of this.mates) { const A = this.form(m); if (A.tip && m.end !== null && Math.hypot(m.x - f.x, m.y - f.y) <= A.r + 6) { pay += A.tip; break; } }      // 보따리다람
        if (!f.child) pay += this.gift('tip');
        this.gold += pay;
        if (f.k === 'jelly') {
            const m = this.mates.map(m => [Math.hypot(m.x - f.x, m.y - f.y), m]).filter(q => q[0] < 105).sort((a, b) => a[0] - b[0])[0];
            if (m) { m[1].stun = Math.max(m[1].stun, f.chief ? 3 : 1.5); this.tell('chill', { f, m: m[1] }); }
        }
        if (f.k === 'stack') for (let i = 0; i < 3; i++) this.enter({ k: 'cloud', chief: false, way: f.way }, Math.max(0, f.s - 14 + i * 14), f.chief ? 1.6 : .55).child = true;
        this.tell('fell', { f, pay });
    }
    halt(f, t) { f.stop = Math.max(f.stop, t * (f.F.boss ? .3 : f.chief ? .6 : 1)); f.dash = 0; }
    push(f, d) { f.s = Math.max(5, f.s - d * (f.F.boss ? .15 : f.chief ? .4 : 1)); }
    slow(f, v, t) { if (v >= f.slow || f.slowT <= 0) f.slow = v; f.slowT = Math.max(f.slowT, t * (f.F.boss ? .7 : 1)); }

    fight(m, dt) {
        if (m.thrill > 0) m.thrill -= dt;
        if (m.stun > 0) { m.stun -= dt; return; }
        m.wait -= dt * ((m.fast || 1) + this.quick + (m.thrill > 0 ? FAST : 0)) * (this.cold > 0 ? COLD.slow : 1);
        if (m.wait > 0 || m.end === null && m.stage === 2) return;
        const A = this.form(m), l = this.reach(m.x, m.y, A.r, GROUND[A.do]), sky = skyOf(m.k);
        if (!l.length) { m.wait = .08; return; }
        const v = this.force(m, A), [f] = this.aim(m, l);
        m.wait = A.cd; m.n++; m.hit = this.t; m.side = f.x < m.x ? -1 : 1;
        const cast = o => this.tell('cast', { m, A, f, ...o }), fly = o => { this.shots.push({ m, A, f, k: m.k, v, x: m.x, y: m.y - 26, x0: m.x, y0: m.y - 26, fx: f.x, fy: f.y, t: 0, ...o }); cast({}); };
        if (A.do === 'ring') { cast({}); for (const o of l) this.hurt(o, v, sky); }
        else if (A.do === 'beam') { const hit = l.slice(0, A.count); cast({ l: hit }); for (const o of hit) { o.burn = v * A.burn / 3; o.burnT = 3; this.hurt(o, v, sky); } }
        else if (A.do === 'chain') {
            const seen = [f];
            let at = f;
            while (seen.length < A.count) { const n = this.reach(at.x, at.y, 58).filter(o => !seen.includes(o)).sort((a, b) => Math.hypot(a.x - at.x, a.y - at.y) - Math.hypot(b.x - at.x, b.y - at.y))[0]; if (!n) break; seen.push(at = n); }
            cast({ l: seen });
            seen.forEach((o, i) => this.hurt(o, v * .9 ** i, sky));
        } else if (A.do === 'strike') { cast({ l: [f] }); this.halt(f, A.stun); this.hurt(f, v, sky); }
        else if (A.do === 'line') {
            const long = A.r + 26, a = this.line(m, l, long, A.wide), L = A.rays ? [a - .42, a, a + .42] : [a];
            m.side = Math.cos(a) < 0 ? -1 : 1;
            cast({ rays: L.map(b => [m.x + Math.cos(b) * long, m.y + Math.sin(b) * long]) });
            for (const o of new Set(L.flatMap(b => this.along(m.x, m.y, b, long, A.wide)))) this.hurt(o, v, sky, false, A.pierce);
        } else if (A.do === 'boom') {
            const long = A.r + 8, a = this.line(m, l, long, 13);
            m.side = Math.cos(a) < 0 ? -1 : 1;
            cast({});
            for (const b of A.rays ? [a - .5, a, a + .5] : [a]) this.leaves.push({ m, x0: m.x, y0: m.y, a: b, long, v, sky, t: 0, x: m.x, y: m.y, out: new Set(), back: new Set() });
        } else if (A.do === 'roll') { cast({}); for (let i = 0; i < (A.twin ? 2 : 1); i++) this.orbs.push({ A, v, sky, path: f.path, s: Math.min(f.path.long - 16, f.s + 26 + i * 34), left: A.run, x: f.x, y: f.y, seen: new Set() }); }
        else if (A.do === 'drop' || A.do === 'pool') fly({ T: .42 });
        else if (A.do === 'hop') { fly({ T: .4 }); m.leap = this.shots.at(-1); }
        else if (A.do === 'shot') fly({ T: .2 + Math.hypot(f.x - m.x, f.y - m.y) / 700, ice: A.stun && m.n % A.every === 0 });
        else fly({ T: .1 + Math.hypot(f.x - m.x, f.y - m.y) / 520, gust: A.push && m.n % A.every === 0 });
    }
    land(s) {
        const { f, A, v } = s, k = skyOf(s.k);
        this.tell('land', s);
        if (A.do === 'drop') {
            for (const o of this.reach(s.fx, s.fy, A.area)) { this.slow(o, A.slow, 1.7); if (A.soak) { o.soak = A.soak; o.soakT = 3; } this.hurt(o, v, k); }
        } else if (A.do === 'pool') {
            if (A.push) for (const o of this.reach(s.fx, s.fy, A.area, true)) { this.push(o, A.push); this.halt(o, .25); }
            this.zones.push({ x: s.fx, y: s.fy, r: A.area, left: A.last, all: A.last, next: 0, v, sky: k, slow: A.slow, soak: A.soak || 0 });
        } else if (A.do === 'hop') {
            for (const o of this.reach(s.fx, s.fy, A.area, true)) { o.cracked = true; if (A.stun) this.halt(o, A.stun); this.hurt(o, v, k); }
            if (A.field) this.zones.push({ x: s.fx, y: s.fy, r: A.area, left: A.field, all: A.field, next: .5, v: v * .1, sky: k, slow: A.slow, soak: 0, snow: true });
        } else if (A.do === 'shot') {
            if (this.open(f)) { if (s.ice) this.halt(f, A.stun); this.hurt(f, v, k); }
            if (A.area) for (const o of this.reach(s.fx, s.fy, A.area)) if (o !== f) this.hurt(o, v * .6, k);
        } else if (s.gust) for (const o of this.reach(s.fx, s.fy, 40)) { this.push(o, A.push); this.halt(o, .35); this.hurt(o, v, k); }
        else if (this.open(f)) this.hurt(f, v, k);
    }
    /* 땅에 남는 것과 굴러가고 날아다니는 것 */
    drift(dt) {
        for (const z of this.zones) {
            z.left -= dt;
            if ((z.next -= dt) > 0) continue;
            z.next = .5;
            for (const o of this.reach(z.x, z.y, z.r, true)) { this.slow(o, z.slow, .7); if (z.soak) { o.soak = z.soak; o.soakT = Math.max(o.soakT, .7); } this.hurt(o, z.v, z.sky); }
        }
        for (const o of this.orbs) {
            o.s -= ROLL * dt; o.left -= ROLL * dt;
            [o.x, o.y] = spotOn(o.path, Math.max(4, o.s));
            for (const f of this.reach(o.x, o.y, o.A.size, true)) if (!o.seen.has(f)) { o.seen.add(f); if (o.A.stun) this.halt(f, o.A.stun); this.hurt(f, o.v, o.sky); }
            if (o.left <= 0 || o.s <= 4) { o.done = true; this.tell('burst', o); if (o.A.burst) for (const f of this.reach(o.x, o.y, o.A.burst, true)) this.hurt(f, o.v * .6, o.sky); }
        }
        for (const o of this.leaves) {
            o.t += dt;
            const q = Math.min(1, o.t / LEAF), far = Math.sin(q * Math.PI) * o.long, seen = q < .5 ? o.out : o.back;
            o.x = o.x0 + Math.cos(o.a) * far; o.y = o.y0 + Math.sin(o.a) * far;
            for (const f of this.reach(o.x, o.y, 10)) if (!seen.has(f)) { seen.add(f); this.hurt(f, o.v, o.sky); }
            if (q >= 1) o.done = true;
        }
        this.zones = this.zones.filter(z => z.left > 0); this.orbs = this.orbs.filter(o => !o.done); this.leaves = this.leaves.filter(o => !o.done);
        if (this.cold > 0) this.cold -= dt;
        if (this.gale > 0) this.gale -= dt;
        if (this.dim > 0 && (this.dim -= dt) <= 0) this.tell('clear-eye');
        if (this.wall && (this.wall.left -= dt * (this.wall.boss ? 4 : 1)) <= 0) { this.tell('melt', this.wall); this.wall = null; }
        /* 번개 치는 날의 번개 바위 */
        if (this.S.rods && this.sky === 'bolt' && (this.boltAt -= dt) <= 0) {
            this.boltAt = ROD.every;
            const l = this.pads.filter(p => p.rod && p.mate), p = l[Math.floor(this.rnd() * l.length)];
            if (p) { const good = skyOf(p.mate.k) === 'bolt'; if (good) p.mate.thrill = ROD.thrill; else p.mate.stun = Math.max(p.mate.stun, ROD.stun); this.tell('rod', { p, good }); }
        }
    }

    /* ───────── 영웅 ───────── */
    walk(x, y) { this.hero.tx = Math.max(14, Math.min(370, x)); this.hero.ty = Math.max(70, Math.min(this.low, y)); }
    /* 재주: 하늬는 연으로 띄우기, 우르는 북으로 친구들 북돋기, 소복은 눈사람으로 길 막기 */
    kite() {
        const h = this.hero, H = this.H;
        if (h.skill > 0 || this.phase !== 'fight') return false;
        h.skill = this.skillWait; h.cast = this.t;
        const l = this.reach(h.x, h.y, H.skillR), v = this.S.hp * H.skillHit * this.heroMore;
        if (H.beat) { const c = this.mates.filter(m => Math.hypot(m.x - h.x, m.y - h.y) <= H.skillR); for (const m of c) { m.thrill = H.beat; m.stun = 0; } this.tell('drum', { h, l: c }); for (const f of l) this.halt(f, .4); }
        else if (H.wall) this.block(h, H.wall);
        else { this.tell('kite', { h, l }); for (const f of l) { f.air = Math.max(f.air, H.lift * (f.F.boss ? .35 : 1)); f.dash = 0; } }
        for (const f of l) this.hurt(f, v, null);
        return true;
    }
    /* 눈사람: 가장 가까운 길 위에. at은 길마다 막는 곳들 (스스로 건너는 길에서는 두 곳) */
    block(h, long) {
        let x = h.x, y = h.y, far = 1e9;
        for (const q of this.paths) for (const [X, Y] of q.p) { const l = Math.hypot(X - h.x, Y - h.y); if (l < far) { far = l; x = X; y = Y; } }
        const at = this.paths.map(q => q.p.reduce((l, [X, Y], i) => { if (Math.hypot(X - x, Y - y) < 15 && (!l.length || i * STEP - l.at(-1) > 60)) l.push(i * STEP + 6); return l; }, []));
        this.wall = { x, y, left: long, all: long, at, born: this.t, boss: false };
        this.tell('wall', this.wall);
    }
    held(f) {
        const W = this.wall;
        if (!W || f.F.fly || !W.at[f.way].some(s => f.s >= s - 14 - f.id % 4 * 6 && f.s < s + 4)) return false;
        if (f.F.boss) W.boss = true;
        return true;
    }
    hike(dt) {
        const h = this.hero, dx = h.tx - h.x, dy = h.ty - h.y, far = Math.hypot(dx, dy), H = this.H, go = H.v * dt;
        h.walk = far > 1;
        if (far > go) { h.x += dx / far * go; h.y += dy / far * go; if (Math.abs(dx) > 2) h.side = dx < 0 ? -1 : 1; } else { h.x = h.tx; h.y = h.ty; }
        h.skill = Math.max(0, h.skill - dt);
        h.wait -= dt;
        if (h.wait > 0) return;
        const l = this.reach(h.x, h.y, H.r).sort((a, b) => b.s - b.path.long - a.s + a.path.long).slice(0, H.many || 1), f = l[0];
        if (!f) return;
        h.wait = H.cd; h.hit = this.t; h.side = f.x < h.x ? -1 : 1;
        this.tell('swing', { h, f, l, who: this.who });
        for (const o of l) { if (H.slow) this.slow(o, H.slow, 1.2); this.hurt(o, this.S.hp * H.hit * this.heroMore, null); }
    }

    /* ───────── 먹구름단이 걷기 ───────── */
    march(f, dt) {
        for (const k of ['slowT', 'soakT', 'mend', 'swept']) f[k] = Math.max(0, f[k] - dt);
        if (f.burnT > 0) { f.burnT -= dt; this.hurt(f, f.burn * dt, 'sun', true); if (f.hp <= 0) return; }
        if (f.k === 'parasol' && !(f.air > 0)) for (const o of this.foes) if (o !== f && o.hp > 0 && !o.mend && o.hp < o.most && Math.hypot(o.x - f.x, o.y - f.y) < 62 * f.z) { o.mend = .5; o.hp = Math.min(o.most, o.hp + o.most * (o.F.boss ? .003 : .012)); o.healed = this.t; }
        if (f.k === 'mimic' && (f.turn -= dt) <= 0) { f.turn = TURN; f.sky = SKIES[(SKIES.indexOf(f.sky) + 1) % 5]; f.changed = this.t; }
        if (f.warp > 0) {                            // 회오리 속: 반은 사라지고, 반은 건너편에서 나타남
            f.warp -= dt;
            const i = f.path.jump.find(j => j === f.s);
            if (f.warp <= WARP / 2 && i !== undefined) f.s = i + STEP;
            return;
        }
        if (f.air > 0) { f.air -= dt; f.roll = 0; return; }
        if (f.stop > 0) { f.stop -= dt; f.roll = 0; return; }
        if (this.held(f)) { f.roll = 0; f.held = this.t; return; }
        if (f.k === 'twist') for (const o of this.foes) if (o.k !== 'twist' && o.hp > 0 && Math.hypot(o.x - f.x, o.y - f.y) < WHIRL.r * f.z) o.swept = .3;
        if (f.k === 'fog') { f.fade += dt; const was = f.faded; f.faded = f.fade % (FADE[0] + FADE[1]) > FADE[0]; if (f.faded && !was) this.tell('fade', f); }
        if (f.F.boss) {
            f.skill -= dt;
            if (f.k === 'whale' && f.skill <= 0 && f.s > 60) {
                f.skill = 7.5;
                const l = this.mates.filter(m => Math.hypot(m.x - f.x, m.y - f.y) < 190).sort((a, b) => Math.hypot(a.x - f.x, a.y - f.y) - Math.hypot(b.x - f.x, b.y - f.y)).slice(0, 2);
                for (const m of l) m.stun = 2.4;
                f.roar = this.t;
                this.tell('thunder', { f, l });
            }
            if (f.k === 'turtle') {
                if (f.shell > 0) { f.shell -= dt; if (f.shell <= 0) { for (let i = 0; i < 2; i++) this.enter({ k: 'frog', chief: false, way: f.way }, f.s + 12 + i * 16, .8).child = true; this.tell('hatch', f); } return; }
                if (f.skill <= 0 && f.s > 60) { f.skill = 10; f.shell = 3; f.roar = this.t; this.tell('shell', f); return; }
            }
            if (f.k === 'boar') {
                if (f.skill <= 0 && f.s > 60) { f.skill = DASH.every; f.dash = DASH.ready + DASH.go; f.roar = this.t; this.tell('stamp', f); }
                if (f.dash > 0) { f.dash -= dt; if (f.dash > DASH.go) return; }
            }
            if (f.k === 'mammoth' && f.skill <= 0 && f.s > 60) { f.skill = COLD.every; this.cold = COLD.long; f.roar = this.t; this.tell('blizzard', f); }
            if (f.k === 'king') this.reign(f);
        }
        let v = (1 - (f.slowT > 0 ? f.slow : 0)) * this.dull;
        if (f.swept > 0) v *= f.F.boss ? 1.15 : WHIRL.v;
        if (this.gale > 0 && !f.F.boss) v *= KING.v;
        if (this.S.ice && !f.F.fly && this.sky !== 'sun' && f.path.ice[Math.min(f.path.ice.length - 1, Math.floor(f.s / STEP))]) v *= SLIDE;
        if (f.dash > 0) v *= DASH.v;
        if (f.k === 'ball') { f.roll += dt * v; v *= 1 + Math.min(1.1, f.roll * .06); }
        const from = f.s;
        if (f.k === 'frog') {
            f.leap += dt * v;
            if (f.leap > LEAP.rest) { f.s += LEAP.far / LEAP.air * dt * v; f.jump = Math.min(1, (f.leap - LEAP.rest) / LEAP.air); if (f.jump >= 1) { f.leap = f.jump = 0; } }
        } else f.s += f.F.v * (f.chief ? CHIEF.v : 1) * v * dt;
        const gate = f.path.jump.find(j => from <= j && f.s > j);
        if (gate !== undefined) { f.s = gate; f.warp = WARP; f.jump = f.leap = 0; this.tell('gate', f); }
    }
    /* 먹구름대왕: 힘이 셋에 하나씩 줄 때마다 날씨를 바꿔 입고 심술구름을 부름. 재주 셋을 돌려 씀 */
    reign(f) {
        const part = Math.floor((1 - f.hp / f.most) * 3);
        if (part > f.turns && part < 3) {
            f.turns = part; f.sky = SKIES[(SKIES.indexOf(f.sky) + 2 + Math.floor(this.rnd() * 2)) % 5]; f.changed = f.roar = this.t; f.stop = Math.max(f.stop, 1);
            for (let i = 0; i < 4; i++) this.enter({ k: i % 2 ? 'mimic' : 'cloud', chief: false, way: f.way }, Math.max(6, f.s - 24 + i * 16), .8).child = true;
            this.tell('change', f);
            return;
        }
        if (f.skill > 0 || f.s < 60) return;
        f.skill = KING.every; f.roar = this.t; f.n = (f.n || 0) + 1;
        const what = [this.eye ? 'dim' : 'thunder', 'thunder', 'gale'][(f.n - 1) % 3];
        if (what === 'dim') this.dim = KING.dim;
        else if (what === 'gale') this.gale = KING.gale;
        else {
            const l = this.mates.map(m => [Math.hypot(m.x - f.x, m.y - f.y), m]).filter(q => q[0] < 210).sort((a, b) => a[0] - b[0]).slice(0, 2).map(q => q[1]);
            for (const m of l) m.stun = Math.max(m.stun, KING.stun);
            this.tell('thunder', { f, l });
            return;
        }
        this.tell(what, f);
    }

    step(dt) {
        if (this.phase === 'over' || this.pick || this.due) return;
        this.t += dt;
        this.hike(dt);
        if (this.phase === 'ready') { for (const m of this.mates) m.stun = m.thrill = 0; if (this.w && !this.due) { this.rest -= dt; if (this.rest <= 0) { this.rest = 0; this.begin(); } } return; }
        this.secs += dt;
        this.clock += dt;
        while (this.queue.length && this.queue[0].at <= this.clock) this.enter(this.queue.shift());
        for (const f of [...this.foes]) {
            if (f.hp <= 0) continue;
            this.march(f, dt);
            [f.x, f.y, f.dx, f.dy] = spotOn(f.path, f.s, f.side);
            if (f.hp > 0 && f.s >= f.path.long - 14) {
                const bite = f.chief ? CHIEF.bite : f.F.bite;
                f.hp = 0;
                f.gone = true;
                this.hp = Math.max(0, this.hp - bite);
                this.tell('bite', { f, bite });
                if (!this.hp) { this.end(false); return; }
            }
        }
        for (const m of this.mates) this.fight(m, dt);
        for (const s of this.shots) {
            s.t += dt;
            if (s.f.hp > 0) { s.fx = s.f.x; s.fy = s.f.y - (s.f.air > 0 ? 20 : 0); }
            const q = Math.min(1, s.t / s.T);
            s.x = s.x0 + (s.fx - s.x0) * q;
            s.y = s.y0 + (s.fy - 14 - s.y0) * q - (s.A.do === 'drop' || s.A.do === 'pool' ? Math.sin(q * Math.PI) * 34 : 0);
            if (q >= 1) { s.done = true; this.land(s); }
        }
        this.shots = this.shots.filter(s => !s.done);
        this.drift(dt);
        this.foes = this.foes.filter(f => f.hp > 0);
        if (!this.foes.length && !this.queue.length) this.pass();
    }
    /* 무리를 다 막음 */
    pass() {
        const pay = 14 + this.w * 3;
        this.w++;
        this.shots = []; this.zones = []; this.orbs = []; this.leaves = []; this.wall = null; this.cold = this.dim = this.gale = 0;
        this.called = null;
        if (this.w >= this.S.waves.length) { this.end(true); return; }
        this.gold += pay;
        this.phase = 'ready';
        this.rest = REST;
        this.keep();
        this.tell('pass', pay);
    }
    end(win) { this.phase = 'over'; this.win = win; this.tell('over', win); }
}
