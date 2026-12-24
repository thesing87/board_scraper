// 구름섬 날씨지기: 싸움 한 판의 셈 (화면을 만지지 않음, 그래서 tests/sim_skyisle.py가 빨리 돌려 볼 수 있음). 규칙표는 skyisle-rules.js, 길은 skyisle-roads.js
// 화면은 new War(이어서 할 것, 섬, tell)을 만들어 step(초)을 부르고, 보이고 들려줄 일은 tell(이름, 내용)으로 받음
'use strict';

const REST = 14;                                     // 무리와 무리 사이에 쉬는 시간(초)
const GAP = { cloud: .95, spark: .45, fog: 1.1, hail: 1.5, frog: 1.05, parasol: 1.35, stack: 2, whale: 1, turtle: 1 };      // 같은 적이 잇달아 나오는 사이
const LEAP = { rest: .75, air: .45, far: 36 };       // 웅덩이개굴: 쉬고, 뛰는 시간, 뛰는 거리
const FADE = [3.2, 1.3];                             // 안개도둑: 보이는 시간, 안개가 된 시간

/* 길: 점을 4칸마다 다시 놓아 두고 거리로 자리를 찾음 */
const STEP = 4, PATHS = {};
function pathsOf(map) {
    return PATHS[map] ||= ROADS[map].ways.map(way => {
        const p = [];
        let left = 0;
        for (let i = 0; i + 3 < way.length; i += 2) {
            const [x, y, X, Y] = way.slice(i, i + 4), l = Math.hypot(X - x, Y - y);
            for (; left < l; left += STEP) p.push([x + (X - x) * left / l, y + (Y - y) * left / l]);
            left -= l;
        }
        p.push(way.slice(-2));
        return { p, long: (p.length - 1) * STEP };
    });
}
/* 거리 s의 자리와 나아가는 쪽 [x, y, dx, dy] */
function spotOn(path, s, side = 0) {
    const q = Math.max(0, Math.min(path.p.length - 1.001, s / STEP)), i = Math.floor(q), [x, y] = path.p[i], [X, Y] = path.p[i + 1], l = Math.hypot(X - x, Y - y) || 1, dx = (X - x) / l, dy = (Y - y) / l;
    return [x + (X - x) * (q - i) - dy * side, y + (Y - y) * (q - i) + dx * side, dx, dy];
}

class War {
    static fresh(stage, isle) {
        const S = STAGES[stage];
        return { v: 1, stage, w: 0, hp: springOf(isle), gold: S.gold + isle.jar * 20, cards: null, team: [], open: [], calls: 0, called: null, hero: null, skill: 0, kills: 0, secs: 0, seed: Math.floor(Math.random() * 2 ** 31) };
    }
    constructor(d, isle, tell = () => {}) {
        this.stage = d.stage; this.S = STAGES[d.stage]; this.M = ROADS[this.S.map]; this.paths = pathsOf(this.S.map);
        this.isle = isle; this.tell = tell; this.seed = d.seed;
        this.w = d.w; this.max = springOf(isle); this.hp = Math.min(d.hp, this.max); this.gold = d.gold;
        this.calls = d.calls; this.called = d.called; this.kills = d.kills; this.secs = d.secs;
        this.phase = 'ready'; this.rest = REST; this.t = 0; this.ids = 0; this.win = false;
        this.foes = []; this.shots = []; this.queue = []; this.pick = null;
        this.pads = this.M.pads.map(([x, y], i) => ({ i, x, y, vine: this.M.vines.indexOf(i) >= 0 && this.M.vines.indexOf(i) < (this.S.vines || 0) && !d.open.includes(i), mate: null }));
        const [hx, hy] = d.hero || [this.M.goal[0] + 34, this.M.goal[1] - 58];
        this.hero = { x: hx, y: hy, tx: hx, ty: hy, wait: 0, skill: d.skill, side: 1, hit: -9 };
        for (const [k, stage, end, pad] of d.team) this.stand(k, stage, end, this.pads[pad]);
        this.cards = d.cards;
        if (!this.cards) { const l = [...this.S.team]; this.cards = [0, 1, 2].map(() => l.splice(Math.floor(this.rnd() * l.length), 1)[0]); }      // 처음 셋은 서로 다르게
        this.lone();
        this.keep();
    }
    rnd() { this.seed = Math.imul(this.seed, 1103515245) + 12345 & 0x7fffffff; return (this.seed >> 8) % 65536 / 65536; }
    get mates() { return this.pads.map(p => p.mate).filter(Boolean); }
    get wave() { return this.w < this.S.waves.length ? waveOf(this.S.waves[this.w]) : null; }
    get sky() { const n = this.wave; return this.called || (n ? n.sky : 'sun'); }
    get power() { return powerOf(this.stage, this.w); }

    /* ───────── 이어서 하기 ───────── 무리가 오기 바로 앞의 모습을 둠 (싸우다 나가면 그 무리부터 다시) */
    keep() {
        const h = this.hero;
        this.kept = { v: 1, stage: this.stage, w: this.w, hp: this.hp, gold: this.gold, cards: [...this.cards], team: this.pads.filter(p => p.mate).map(({ i, mate: m }) => [m.k, m.stage, m.end, i]), open: this.pads.filter(p => !p.vine && this.M.vines.includes(p.i)).map(p => p.i),
            calls: this.calls, called: this.called, hero: [Math.round(h.x), Math.round(h.y)], skill: Math.round(h.skill * 10) / 10, kills: this.kills, secs: Math.round(this.secs), seed: this.seed };
    }
    data() { if (this.phase === 'ready') this.keep(); return this.kept; }
    result() { return { stage: this.stage, waves: this.w, hp: this.hp, win: this.win, kills: this.kills, secs: Math.round(this.secs) }; }

    /* ───────── 친구 부르기·겹치기 ───────── */
    draw() {
        const l = this.S.team, one = k => this.mates.filter(m => m.k === k && !m.stage).length % 2 ? 1.6 : 1, sum = l.reduce((n, k) => n + one(k), 0);      // 짝을 기다리는 친구가 조금 더 잘 나옴
        let q = this.rnd() * sum;
        return l.find(k => (q -= one(k)) < 0) || l[0];
    }
    stand(k, stage, end, pad) {
        const m = { id: ++this.ids, k, stage, end, pad, x: pad.x, y: pad.y, wait: .4, stun: 0, n: 0, side: 1, hit: -9, born: this.t };
        pad.mate = m;
        if (stage === 2 && end === null) this.pick = m;
        return m;
    }
    form(m) { return formOf(m.k, m.stage, m.end ?? 0); }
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
    /* 산들담비가 북돋는 친구 */
    lone() { const l = this.mates, c = l.filter(m => this.form(m).cheer && m.end !== null); for (const m of l) m.fast = c.some(o => o !== m && Math.hypot(o.x - m.x, o.y - m.y) <= CHEER_R) ? 1 + FRIEND.wind.ends[1].cheer : 1; }

    /* ───────── 날씨와 무리 ───────── */
    callSky(k) { if (this.calls >= callsOf(this.isle) || k === this.sky || this.phase === 'over') return false; this.calls++; this.called = k; this.tell('sky', k); return true; }
    begin() {
        if (this.phase !== 'ready' || this.pick) return false;
        if (this.w) { const bonus = Math.ceil(this.rest); this.gold += bonus; if (bonus > 1) this.tell('early', bonus); }
        this.keep();
        this.phase = 'fight';
        let at = .3, way = this.w % this.paths.length;
        for (const { k, n, chief } of this.wave.list) {
            for (let i = 0; i < n; i++) { this.queue.push({ at, k, chief, way: way++ % this.paths.length }); at += GAP[k] * (chief ? 2.4 : 1); }
            at += 1;
        }
        this.clock = 0;
        this.tell('wave', this.w);
        return true;
    }
    enter({ k, chief, way }, s = 0, hp = 1) {
        const F = FOE[k], most = this.power * F.hp * (chief ? CHIEF.hp : 1) * hp;
        const f = { id: ++this.ids, k, F, chief, way, path: this.paths[way], s, side: F.boss ? 0 : (this.rnd() - .5) * 18, hp: most, most, z: chief ? CHIEF.z : 1, slow: 0, slowT: 0, stop: 0, air: 0, soak: 0, soakT: 0, burn: 0, burnT: 0, mend: 0, skill: k === 'whale' ? 5 : 7, fade: this.rnd() * FADE[0], leap: this.rnd() * LEAP.rest, hit: -9, x: 0, y: 0, dx: 0, dy: 1 };
        [f.x, f.y, f.dx, f.dy] = spotOn(f.path, s, f.side);
        this.foes.push(f);
        return f;
    }

    /* ───────── 맞히기 ───────── */
    open(f) { return f.hp > 0 && !f.faded && f.s > 4; }
    reach(x, y, r) { return this.foes.filter(f => this.open(f) && Math.hypot(f.x - x, f.y - y) <= r + (f.F.boss ? 20 : 6)); }
    /* 노리는 차례: 샘에 가까운 순서. 이기는 기운이면 먼저, 지는 기운이면 나중. 눈 친구는 튼튼한 것부터 */
    aim(m, l) {
        const rank = f => { const q = versus(m.k, f.F.sky); return (m.k === 'snow' ? f.hp / this.power * 60 : 0) + f.s - f.path.long + (q > 1 ? 70 : q < 1 ? -70 : 0); };
        return l.sort((a, b) => rank(b) - rank(a));
    }
    force(m, A) { return A.hit * (1 + this.isle.nest * .05) * (m.k === this.sky ? blessOf(this.isle, !!this.called) : 1); }
    hurt(f, v, sky, quiet = false) {
        if (f.hp <= 0) return;
        const q = versus(sky, f.F.sky);
        v *= q * (f.soakT > 0 ? 1 + f.soak : 1);
        if (f.F.armor) v = Math.max(v * .3, v - (3 + this.stage * .9) * (f.F.armor / .3));
        if (f.shell > 0) v *= .2;
        f.hp -= v;
        f.hit = this.t;
        if (!quiet) this.tell('hit', { f, v, q });
        if (f.hp <= 0) this.fell(f);
    }
    fell(f) {
        f.hp = 0;
        this.kills++;
        const pay = f.child ? 1 : f.chief ? FOE[f.k].pay * CHIEF.pay : FOE[f.k].pay;
        this.gold += pay;
        if (f.k === 'stack') for (let i = 0; i < 3; i++) this.enter({ k: 'cloud', chief: false, way: f.way }, Math.max(0, f.s - 14 + i * 14), f.chief ? 1.6 : .55).child = true;
        this.tell('fell', { f, pay });
    }
    halt(f, t) { f.stop = Math.max(f.stop, t * (f.F.boss ? .3 : f.chief ? .6 : 1)); }
    push(f, d) { f.s = Math.max(5, f.s - d * (f.F.boss ? .15 : f.chief ? .4 : 1)); }
    slow(f, v, t) { if (v >= f.slow || f.slowT <= 0) f.slow = v; f.slowT = Math.max(f.slowT, t * (f.F.boss ? .7 : 1)); }

    fight(m, dt) {
        if (m.stun > 0) { m.stun -= dt; return; }
        m.wait -= dt * (m.fast || 1);
        if (m.wait > 0 || m.end === null && m.stage === 2) return;
        const A = this.form(m), l = this.reach(m.x, m.y, A.r);
        if (!l.length) { m.wait = .08; return; }
        const v = this.force(m, A), [f] = this.aim(m, l);
        m.wait = A.cd; m.n++; m.hit = this.t; m.side = f.x < m.x ? -1 : 1;
        const cast = o => this.tell('cast', { m, A, f, ...o }), fly = o => { this.shots.push({ m, A, f, k: m.k, v, x: m.x, y: m.y - 26, x0: m.x, y0: m.y - 26, fx: f.x, fy: f.y, t: 0, ...o }); cast({}); };
        if (A.do === 'ring') { cast({}); for (const o of l) this.hurt(o, v, m.k); }
        else if (A.do === 'beam') { const hit = l.slice(0, A.count); cast({ l: hit }); for (const o of hit) { o.burn = v * A.burn / 3; o.burnT = 3; this.hurt(o, v, m.k); } }
        else if (A.do === 'chain') {
            const seen = [f];
            let at = f;
            while (seen.length < A.count) { const n = this.reach(at.x, at.y, 58).filter(o => !seen.includes(o)).sort((a, b) => Math.hypot(a.x - at.x, a.y - at.y) - Math.hypot(b.x - at.x, b.y - at.y))[0]; if (!n) break; seen.push(at = n); }
            cast({ l: seen });
            seen.forEach((o, i) => this.hurt(o, v * .9 ** i, m.k));
        } else if (A.do === 'strike') { cast({ l: [f] }); this.halt(f, A.stun); this.hurt(f, v, m.k); }
        else if (A.do === 'drop') fly({ T: .42 });
        else if (A.do === 'shot') fly({ T: .2 + Math.hypot(f.x - m.x, f.y - m.y) / 700, ice: A.stun && m.n % A.every === 0 });
        else fly({ T: .1 + Math.hypot(f.x - m.x, f.y - m.y) / 520, gust: A.push && m.n % A.every === 0 });
    }
    land(s) {
        const { f, A, v, k } = s;
        this.tell('land', s);
        if (A.do === 'drop') {
            for (const o of this.reach(s.fx, s.fy, A.area)) { this.slow(o, A.slow, 1.7); if (A.soak) { o.soak = A.soak; o.soakT = 3; } this.hurt(o, v, k); }
        } else if (A.do === 'shot') {
            if (this.open(f)) { if (s.ice) this.halt(f, A.stun); this.hurt(f, v, k); }
            if (A.area) for (const o of this.reach(s.fx, s.fy, A.area)) if (o !== f) this.hurt(o, v * .6, k);
        } else if (s.gust) for (const o of this.reach(s.fx, s.fy, 40)) { this.push(o, A.push); this.halt(o, .35); this.hurt(o, v, k); }
        else if (this.open(f)) this.hurt(f, v, k);
    }

    /* ───────── 하늬 ───────── */
    walk(x, y) { this.hero.tx = Math.max(14, Math.min(370, x)); this.hero.ty = Math.max(70, Math.min(this.M.goal[1] + 60, y)); }
    kite() {
        const h = this.hero;
        if (h.skill > 0 || this.phase !== 'fight') return false;
        h.skill = skillWait(this.isle); h.cast = this.t;
        const l = this.reach(h.x, h.y, HERO.skillR), v = this.S.hp * HERO.skillHit * (1 + this.isle.kite * .3);
        this.tell('kite', { h, l });
        for (const f of l) { f.air = Math.max(f.air, HERO.lift * (f.F.boss ? .35 : 1)); this.hurt(f, v, null); }
        return true;
    }
    hike(dt) {
        const h = this.hero, dx = h.tx - h.x, dy = h.ty - h.y, l = Math.hypot(dx, dy), go = HERO.v * dt;
        h.walk = l > 1;
        if (l > go) { h.x += dx / l * go; h.y += dy / l * go; if (Math.abs(dx) > 2) h.side = dx < 0 ? -1 : 1; } else { h.x = h.tx; h.y = h.ty; }
        h.skill = Math.max(0, h.skill - dt);
        h.wait -= dt;
        if (h.wait > 0) return;
        const f = this.reach(h.x, h.y, HERO.r).sort((a, b) => b.s - b.path.long - a.s + a.path.long)[0];
        if (!f) return;
        h.wait = HERO.cd; h.hit = this.t; h.side = f.x < h.x ? -1 : 1;
        this.tell('swing', { h, f });
        this.hurt(f, this.S.hp * HERO.hit * (1 + this.isle.kite * .3), null);
    }

    /* ───────── 먹구름단이 걷기 ───────── */
    march(f, dt) {
        for (const k of ['slowT', 'soakT', 'mend']) f[k] = Math.max(0, f[k] - dt);
        if (f.burnT > 0) { f.burnT -= dt; this.hurt(f, f.burn * dt, 'sun', true); if (f.hp <= 0) return; }
        if (f.k === 'parasol' && !(f.air > 0)) for (const o of this.foes) if (o !== f && o.hp > 0 && !o.mend && o.hp < o.most && Math.hypot(o.x - f.x, o.y - f.y) < 62 * f.z) { o.mend = .5; o.hp = Math.min(o.most, o.hp + o.most * (o.F.boss ? .003 : .012)); o.healed = this.t; }
        if (f.air > 0) { f.air -= dt; return; }
        if (f.stop > 0) { f.stop -= dt; return; }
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
        }
        const v = 1 - (f.slowT > 0 ? f.slow : 0);
        if (f.k === 'frog') {
            f.leap += dt * v;
            if (f.leap > LEAP.rest) { f.s += LEAP.far / LEAP.air * dt * v; f.jump = Math.min(1, (f.leap - LEAP.rest) / LEAP.air); if (f.jump >= 1) { f.leap = f.jump = 0; } }
        } else f.s += f.F.v * (f.chief ? CHIEF.v : 1) * v * dt;
    }

    step(dt) {
        if (this.phase === 'over' || this.pick) return;
        this.t += dt;
        this.hike(dt);
        if (this.phase === 'ready') { for (const m of this.mates) m.stun = 0; if (this.w) { this.rest -= dt; if (this.rest <= 0) { this.rest = 0; this.begin(); } } return; }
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
            s.y = s.y0 + (s.fy - 14 - s.y0) * q - (s.A.do === 'drop' ? Math.sin(q * Math.PI) * 34 : 0);
            if (q >= 1) { s.done = true; this.land(s); }
        }
        this.shots = this.shots.filter(s => !s.done);
        this.foes = this.foes.filter(f => f.hp > 0);
        if (!this.foes.length && !this.queue.length) this.pass();
    }
    /* 무리를 다 막음 */
    pass() {
        const pay = 14 + this.w * 3;
        this.w++;
        this.shots = [];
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
