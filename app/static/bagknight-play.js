// 배낭 기사: 싸움. 나는 움직이고 구르고 필살기를 쓰고, 가방에 든 무기는 저마다 저절로 나감. 괴물·방의 숫자는 bagknight-rules.js, 필살기는 bagknight-skill.js, 새 무기와 유물은 bagknight-arms.js, 지도와 사건 방은 bagknight-map.js, 그림은 bagknight-draw.js
// - 한 판은 방 열둘(지역 셋마다 방 셋과 대장). 방에 들어설 때, 방을 깼을 때, 문이 열렸을 때마다 pack()한 것을 저장해 이어서 할 수 있음
'use strict';
const play = {
    /* ───────── 시작하고 이어서 하기 ───────── */
    fresh(who, depth, home, castle) {
        const power = powerOf(home, castle);
        pack.load([], home, power);
        for (const k of [HERO[who].arm, 'potion', ...(power.ruby ? ['ruby'] : [])]) { const o = pack.put(k, 0, 0, 0, 0, false), q = pack.room(o); Object.assign(o, { x: q[0], y: q[1], own: true }); }
        return { v: 1, seed: Math.floor(Math.random() * 2 ** 31), who, depth, n: 0, ph: depth > 1 ? 'relic' : 'fight', prize: 'first', hp: 99, items: pack.dump(), loot: null, gem: 0, kills: 0, secs: 0, rooms: 0, bosses: 0, relics: [], offer: null, trail: [0], more: 0, stock: null };
    },
    /* 저장할 모양 */
    data() {
        const { seed, who, depth, n, ph, prize, wares, kills, rooms, bosses, relics, offer, trail, more, stock } = this;
        return { v: 1, seed, who, depth, n, ph, prize, hp: this.hero.hp, items: pack.open && this.before || pack.dump(), loot: wares, gem: Math.round(this.gem * 100) / 100, kills, secs: Math.round(this.time), rooms, bosses, relics, offer, trail, more, stock, fury: Math.round(this.hero.fury * 100) / 100 };
    },
    start(d, home, castle) {
        const W = HERO[d.who], power = powerOf(home, castle);
        Object.assign(this, { seed: d.seed, who: d.who, depth: d.depth, prize: d.prize, wares: d.loot, gem: d.gem, kills: d.kills, time: d.secs, rooms: d.rooms, bosses: d.bosses, deep: deep(d.depth), power, stick: null, moved: 0, arms: [], pets: [], tolls: 0, beat: 0, ended: false, before: null, relics: (d.relics || []).filter(k => RELIC[k]), offer: d.offer || null, trail: d.trail || null, more: d.more || 0, stock: d.stock || null });
        pack.load(d.items, home, power);
        const base = W.hp + power.hp + this.more;
        this.hero = { x: 0, y: 0, hp: d.hp, max: base, base, inv: 0, roll: 0, rcd: 0, kx: 0, ky: 0, walk: 0, swing: 0, T: .3, face: 0, side: 1, guard: 1, gcd: 0, fury: d.fury || 0, ult: null, sore: 0, land: 0 };
        this.equip();
        hud.skill(this.who, this.hero.fury);
        this.enter(d.n, d.ph);
        hint(this.time < 3);
    },
    /* 가방이 바뀔 때마다: 무기와 도움 물건을 싸움에 쓸 힘으로 */
    equip() {
        const h = this.hero, W = HERO[this.who], best = k => Math.max(-1, ...pack.all(k).map(o => o.s)), boots = best('boots'), shield = best('shield'), was = Object.fromEntries(this.arms.map(a => [a.id, a.t]));
        this.arms = pack.arms();
        for (const a of this.arms) { a.t = was[a.id] ?? a.t; if (this.has('belt') && GEAR[a.k][0] * GEAR[a.k][1] > 2) a.hit *= 1.4; }
        pack.picks = PICKS + (this.has('compass') ? 1 : 0);
        h.max = h.base + pack.sum('ruby');
        h.hp = Math.min(h.hp, h.max);
        h.v = W.v + (boots < 0 ? 0 : BOOST.boots[boots]);
        h.cool = W.roll * (boots < 0 ? 1 : [.7, .6, .5][boots]);
        h.shield = shield < 0 ? 0 : BOOST.shield[shield];
        if (!h.shield) h.guard = 0; else if (!h.gcd) h.guard = 1;
        h.hold = (this.arms.find(o => o.do === 'slash') || this.arms[0]).k;
        this.rich = this.deep.gem * (1 + this.power.gem + pack.sum('clover'));
        hud.arms();
        hud.relics(this.relics);
        if (!this.pets.length || !this.has('crown')) this.call();
    },

    /* ───────── 방 ───────── 화면보다 조금 넓고, 화면이 나를 따라다님 */
    fit() {
        if (this.n === undefined) return;
        const old = this.a;
        this.size();
        if (old) for (const o of [this.hero, ...this.foes]) { o.x = this.a.x + (o.x - old.x) * this.a.w / old.w; o.y = this.a.y + (o.y - old.y) * this.a.h / old.h; }
        this.cam = null;
    },
    size() {
        const top = Math.ceil((wide ? 56 : 82) / unit), w = clamp(VW - 44, 410, 560), h = clamp(VH - WALL - top - (wide ? 36 : 110), 290, 540), px = Math.max(48, Math.ceil((VW - w) / 2)), py = top + 12, low = Math.max(30, VH - py - WALL - h);
        this.a = { x: px, y: py + WALL, w, h };
        this.W = w + px * 2;
        this.H = py + WALL + h + low;
        const M = this.plan.mood, b = bakeRoom(M, this.W, this.H, this.a, RS, () => { if (live && this.plan.mood === M) this.size(); });
        this.bg = b.bg;
        this.lamps = b.lamps;
        this.obs = this.plan.pillars.map(([x, y]) => ({ x: this.a.x + w * x, y: this.a.y + h * y, r: 13 }));
        if (this.plan.calm) this.obs.push({ x: this.a.x + w / 2, y: this.a.y + h * .4, r: 21, calm: this.plan.calm });
        this.gateX = this.n === ROOMS - 1 ? [] : this.plan.step === 2 ? [.5] : [.25, .75];
    },
    enter(n, ph = 'fight') {
        const h = this.hero, plan = planOf(this.seed, n, this.depth, this.prize);
        if (plan.calm && ph === 'fight') ph = 'event';
        Object.assign(this, { n, ph, plan, off: false, wave: 0, foes: [], shots: [], mark: [], gems: [], box: null, wait: .7, stop: 0, slow: 0, cam: null, fell: [], pows: [], ghosts: [] });
        $('stage').classList.toggle('boss', plan.boss || !!plan.elite);
        fx.clear();
        this.size();
        h.x = this.a.x + this.a.w / 2;
        h.y = this.a.y + this.a.h - 26;
        h.roll = 0;
        h.ult = null;
        this.call();
        if (this.wear) this.wear();      // 나올 괴물의 그림 (bagknight-scene.js)
        hud.way();
        if (!plan.calm) toast(plan.elite ? `${REGION[plan.region].rival}이 나타나요!` : placeOf(n), 1500);
        tune(plan.boss ? 'boss' : plan.calm ? 'home' : REGION[this.plan.region].mood);
        if (ph === 'loot') this.treasure(500);
        else if (ph === 'door') this.unlock();
        else if (ph === 'relic') this.altar();
        keep(true);
        if (n + 1 < ROOMS) { const next = planOf(this.seed, n + 1, this.depth).mood; if (next !== this.plan.mood) wantRoom(roomPic(next, this.a)); }      // 다음 지역 그림을 미리
    },
    /* big: 1 큰 괴물, 2 강적 */
    spawn(k, x, y, big = 0) {
        const F = FOE[k], size = big > 1 ? RULE.elite : RULE.big, hp = F.hp * this.deep.hp * (F.boss ? 1 : REGION[this.plan.region].hp) * (big ? size[0] : 1), z = big ? size[1] : 1;
        const e = { k, F, x, y, hp, max: hp, r: F.r * z, v: F.v, zoom: z, big, boss: !!F.boss, z: 0, vx: 0, vy: 0, st: 'in', t: .7, hit: 0, burn: 0, tick: 0, dose: 0, slow: 0, ph: rnd(6), right: false, n: 0 };
        this.foes.push(e);
        return e;
    },
    /* 한 무리가 나옴: 나와 너무 가깝지도 멀지도 않은 곳에 */
    come(letters) {
        const a = this.a, h = this.hero;
        let star = 0;
        for (const c of letters) {
            if (c === '*') { star = 1; continue; }      // 다음 것이 강적
            const k = LETTER[c.toLowerCase()];
            let x, y, n = 0;
            do { x = a.x + rnd(24, a.w - 24); y = a.y + rnd(34, a.h * .72); } while (n++ < 40 && (Math.hypot(x - h.x, y - h.y) < 120 || Math.hypot(x - h.x, y - h.y) > 300 || this.obs.some(o => Math.hypot(o.x - x, o.y - y) < 32) || this.foes.some(o => Math.hypot(o.x - x, o.y - y) < 34)));
            if (FOE[k].boss) { x = a.x + a.w / 2; y = a.y + a.h * .42; SFX.roar(); }
            if (star) SFX.roar();
            this.spawn(k, x, y, star ? 2 : c !== c.toLowerCase() ? 1 : 0);
            star = 0;
        }
    },

    /* ───────── 조작 ───────── */
    dir() {
        const s = this.stick;
        if (s) { const x = s.x - s.ox, y = s.y - s.oy, l = Math.hypot(x, y), q = Math.max(l, 24 / unit); return l < 6 / unit ? [0, 0] : [x / q, y / q]; }
        const on = (...l) => l.some(k => held[k]) ? 1 : 0, x = on('ArrowRight', 'KeyD') - on('ArrowLeft', 'KeyA'), y = on('ArrowDown', 'KeyS') - on('ArrowUp', 'KeyW'), l = Math.hypot(x, y) || 1;
        return [x / l, y / l];
    },
    down(x, y, id) { if (!this.stick) this.stick = { ox: x, oy: y, x, y, id }; else this.dash(); },      // 다른 손가락으로 누르면 구르기
    move(x, y, id) {
        const s = this.stick, q = 36 / unit;
        if (!s || s.id !== id) return;
        s.x = x;
        s.y = y;
        const dx = x - s.ox, dy = y - s.oy, l = Math.hypot(dx, dy);
        if (l > q) { s.ox = x - dx / l * q; s.oy = y - dy / l * q; }
    },
    up(id) { if (this.stick && this.stick.id === id) this.stick = null; },
    dash() {
        const h = this.hero;
        if (!live || busy() || h.hp <= 0 || h.rcd > 0 || h.roll > 0 || h.ult) return;
        const [x, y] = this.dir(), l = Math.hypot(x, y);
        h.rx = l ? x / l : Math.cos(h.face);
        h.ry = l ? y / l : Math.sin(h.face);
        h.face = Math.atan2(h.ry, h.rx);
        h.roll = .32;
        h.inv = Math.max(h.inv, .4);
        h.rcd = h.cool;
        h.swing = 0;
        h.neat = false;
        h.cut = new Set();
        SFX.roll();
        fx.puff(h.x, h.y, '#fff3dc', 7);
    },

    /* ───────── 때리고 맞기 ───────── */
    gap(e, x, y) { return Math.hypot((e.x - x) * (e.boss ? .8 : 1), (e.y - y) * 1.15) - e.r; },      // 몸 가장자리까지. 대장은 몸이 커서 가로로 넓게 셈
    near(x, y, d) { return this.foes.filter(e => e.st !== 'in' && e.hp > 0 && this.gap(e, x, y) < d).sort((p, q) => this.gap(p, x, y) - this.gap(q, x, y)); },
    chest(e) { return e.y - e.F.ch * e.zoom - e.z; },
    hurt(e, d, dx, dy, a = {}, kb = 80) {
        if (e.hp <= 0 || e.st === 'in') return;
        const l = Math.hypot(dx, dy) || 1, Y = this.chest(e), F = e.F;
        d = Math.max(1, Math.round(d * rnd(.9, 1.1) * (e.st === 'dizzy' ? 1.5 : 1)));
        e.hp -= d;
        e.hit = .12;
        e.kt = .3;
        e.kd = Math.sign(dx) || 1;
        if (!a.ult) this.charge(e, d);
        this.pows.push({ x: e.x - e.kd * 4, y: Y, t: .14, a: rnd(TAU), r: F.boss ? 30 : d > e.max * .3 ? 26 : 19 });
        e.vx += dx / l * kb * F.kb / e.zoom;
        e.vy += dy / l * kb * F.kb / e.zoom;
        const hard = d > 40 || e.st === 'dizzy';
        fx.num(e.x, Y - (F.boss ? F.top * .4 : 26), d, hard ? '#f9e130' : '#fff', hard ? 2 : 1);
        fx.burst(e.x, Y, ['#fff', '#f9e130'], 4, 70);
        SFX.hit();
        if (a.burn) { e.burn = Math.max(e.burn, 2 + a.burn * .5); e.burnD = Math.max(e.burnD || 0, 2 + a.hit * .1 * (1 + a.burn * .5)); }
        if (a.venom) { e.dose = Math.min(12, e.dose + a.venom); e.venom = 3; e.venomD = Math.max(e.venomD || 0, .8 + a.hit * .06); }
        if (a.ice) e.slow = 1.4 + a.ice * .3;
        if (a.storm) {
            const o = this.foes.find(q => q !== e && q.hp > 0 && q.st !== 'in' && Math.hypot(q.x - e.x, q.y - e.y) < 100);
            if (o) { this.mark.push({ k: 'bolt', x: e.x, y: Y, X: o.x, Y: this.chest(o), t: .18 }); this.hurt(o, d * (.35 + a.storm * .15), o.x - e.x, o.y - e.y, {}, 20); }
        }
        if (e.hp <= 0) this.kill(e);
    },
    kill(e) {
        const F = e.F, n = F.gem * [1, 3, 8][e.big];
        if (e.dead) return;
        e.dead = true;
        this.kills++;
        this.fell.push({ k: e.k, x: e.x, y: e.y, d: Math.sign(e.x - this.hero.x) || 1, t: 0, z: e.zoom, up: e.z + (F.up || 0), right: e.right, boss: e.boss });
        fx.burst(e.x, this.chest(e), F.col, F.boss ? 90 : e.big ? 34 : 18, F.boss ? 210 : 110);
        SFX.down();
        this.drop(e.x, e.y - 6, n);
        if (!F.boss) return;
        for (const f of this.foes) { f.hp = 0; f.dead = true; }
        this.shots = [];
        this.mark = [];
        fx.quake(8);
        this.stop = .4;
        SFX.big();
    },
    drop(x, y, n) { for (let i = 0; i < n; i++) this.gems.push({ x, y, vx: rnd(-50, 50), vy: rnd(-50, 30), t: 0, n: this.rich }); },
    /* 아픔. e는 몸으로 부딪친 괴물. 구르는 동안이면 맞지 않고, 달려들던 것을 피한 것이면 필살기가 참 */
    ouch(x, y, e) {
        const h = this.hero, l = Math.hypot(h.x - x, h.y - y) || 1;
        if (h.roll > 0 && (!e || ['run', 'fly', 'dash'].includes(e.st))) this.neat();
        if (h.inv > 0 || h.hp <= 0 || this.ended || this.ph !== 'fight') return;
        h.kx = (h.x - x) / l * 170;
        h.ky = (h.y - y) / l * 170;
        if (h.guard) {
            h.guard = 0;
            h.gcd = h.shield;
            h.inv = h.sore = .7;
            SFX.guard();
            fx.burst(h.x, h.y - 15, ['#9cc8ff', '#fff', '#f9e130'], 16, 100);
            this.mark.push({ k: 'ring', x: h.x, y: h.y - 14, r: 24, t: .3, f: '#9cc8ff' });
            return;
        }
        h.hp--;
        if (h.hp <= 0 && this.rise()) { keep(); return; }
        h.inv = h.sore = RULE.inv;
        fx.quake(5);
        fx.burst(h.x, h.y - 18, ['#d8392c', '#ffc07a'], 12, 100);
        SFX.hurt();
        buzz(40);
        this.stop = .08;
        const p = h.hp <= 2 && h.hp > 0 && pack.all('potion').sort((a, b) => a.s - b.s)[0];
        if (p) {
            pack.items = pack.items.filter(o => o !== p);
            h.hp = Math.min(h.max, h.hp + BOOST.potion[p.s]);
            SFX.heal();
            toast('붉은 물약을 마셨어요', 1200);
            fx.burst(h.x, h.y - 24, ['#ff7a6a', '#fff'], 16, 60);
            this.equip();
        }
        if (h.hp <= 0) { this.stick = null; this.finish(false); } else keep();
    },
    /* 무기 하나가 나감. 닿는 적이 없으면 기다림 */
    fire(a) {
        const h = this.hero, l = this.near(h.x, h.y, a.r);
        if (!l.length) return false;
        const e = l[0], cy = h.y - 13, up = Math.atan2(this.chest(e) - cy, e.x - h.x), flat = Math.atan2(e.y - h.y, e.x - h.x), hit = (q, kb) => this.hurt(q, a.hit, q.x - h.x, q.y - h.y, a, kb);
        h.face = flat;
        if (a.do === 'slash') {
            SFX.slash();
            this.mark.push({ k: 'arc', an: flat, r: a.r - 2, t: .2, side: (a.n = -(a.n || 1)), f: a.burn ? ['#fff6b0', '#f9c430', '#f0801e'] : a.venom ? ['#f4ffd0', '#a6ee5c', '#4fae2c'] : a.ice ? ['#fff', '#bdf3f7', '#3aa0c8'] : ['#fff', '#dfe6f4', '#8590b0'] });
            const cold = a.freeze && (a.c = (a.c || 0) + 1) % a.freeze === 0;
            for (const q of l) {
                let w = Math.abs(Math.atan2(q.y - h.y, q.x - h.x) - flat);
                w = Math.min(w, TAU - w);
                if (w >= 1.2) continue;
                hit(q, a.cd < .4 ? 50 : cold ? 20 : 110);
                if (cold && !q.boss && q.hp > 0) { q.held = Math.max(q.held || 0, 1.2); q.iced = true; }
            }
            if (cold) { SFX.snow(); fx.burst(h.x + Math.cos(flat) * 26, h.y - 14 + Math.sin(flat) * 20, ['#bdf3ff', '#fff', '#59c8f5'], 14, 110); }
            if (a.shard) this.shots.push({ me: 1, k: 'shard', x: h.x + Math.cos(up) * 16, y: cy + Math.sin(up) * 16, vx: Math.cos(up) * 330, vy: Math.sin(up) * 330, an: up, r: 6, t: .4, a: { ...a, hit: a.hit * a.shard }, hit: new Set() });
            this.stop = a.cd < .4 ? .012 : .03;
            fx.quake(1);
        } else if (a.do === 'spin') {
            SFX.spin();
            this.mark.push({ k: 'spin', r: a.r - 2, t: .3, f: a.burn ? ['#fff6b0', '#f0801e'] : a.storm ? ['#fffbe0', '#ffc52e'] : a.ice ? ['#fff', '#74d4e8'] : ['#fff', '#98a3b4'] });
            for (const q of l) hit(q, 160);
            if (a.pool) this.mark.push({ k: 'pool', x: h.x, y: h.y, r: a.r * .85, t: 2.6, next: 2.2, a: { ...a, hit: a.hit * a.pool, storm: 0 } });
            this.stop = .05;
            fx.quake(2.5);
        } else if (a.do === 'thrust') {
            SFX.slash();
            const ways = (a.fork ? [-.42, 0, .42] : [0]).map(q => [Math.cos(flat + q), Math.sin(flat + q)]);
            for (const [x, y] of ways) this.mark.push({ k: 'thrust', an: Math.atan2(y, x), r: a.r, t: .2, f: a.burn ? ['#fff6b0', '#f0801e'] : a.ice ? ['#fff', '#59c8f5'] : ['#fff', '#98a3b4'] });
            for (const q of this.near(h.x, h.y, a.r + 12)) { const dx = q.x - h.x, dy = q.y - h.y; if (ways.some(([x, y]) => dx * x + dy * y > -6 && Math.abs(dx * y - dy * x) < 12 + q.r)) hit(q, 130); }
            this.stop = .03;
            fx.quake(1.5);
        } else if (a.do === 'arrow') {
            SFX.arrow();
            for (let i = 0; i < a.many; i++) { const q = up + (i - (a.many - 1) / 2) * .2; this.shots.push({ me: 1, k: 'arrow', x: h.x, y: cy, vx: Math.cos(q) * 320, vy: Math.sin(q) * 320, an: q, r: 5, t: .9, a, hit: new Set() }); }
        } else if (a.do === 'orb') {
            SFX.orb();
            this.shots.push({ me: 1, k: 'orb', x: h.x, y: cy, vx: Math.cos(up) * 170, vy: Math.sin(up) * 170, r: 7, t: 1.4, a, hit: new Set() });
        } else if (a.do !== 'bolt') this[a.do](a, flat, up);      // 나중에 더한 무기 (bagknight-arms.js)
        else {
            SFX.zap();
            let x = h.x, y = cy - 8;
            for (const q of l.slice(0, 4)) { const Y = this.chest(q); this.mark.push({ k: 'bolt', x, y, X: q.x, Y, t: .22 }); x = q.x; y = Y; hit(q, 40); }
        }
        if (h.swing < h.T * .5 || a.do === 'spin') {      // 앞선 동작이 반은 지나야 다음 동작으로 (때리는 것은 그대로)
            h.swing = h.T = a.do === 'spin' ? .4 : Math.min(.36, a.cd * .9);
            h.with = a.k;
            h.act = { slash: 'swing', slam: 'swing', rang: 'swing', spin: 'spin', thrust: 'thrust' }[a.do] || 'aim';
        }
        return true;
    },
    boom(s) {
        SFX.big();
        fx.quake(2);
        this.mark.push({ k: 'ring', x: s.x, y: s.y, r: 40, t: .28, f: '#f9c430' });
        fx.burst(s.x, s.y, ['#f0801e', '#f9c430', '#fff6b0'], 14, 110);
        for (const e of this.near(s.x, s.y + 16, 38)) this.hurt(e, s.a.hit, e.x - s.x, e.y - s.y, s.a, 90);
    },
    ball(x, y, an, v, r = 4, col = 'fire') { this.shots.push({ k: 'ball', x, y, vx: Math.cos(an) * v * this.deep.speed, vy: Math.sin(an) * v * this.deep.speed, r, t: 5, col }); },

    /* ───────── 한 장면씩 ───────── */
    step(dt) {
        const h = this.hero, a = this.a;
        if (this.ph === 'fight') this.time += dt;
        if (this.stop > 0) { this.stop -= dt; return; }
        if (this.slow > 0) { this.slow -= dt; dt *= .4; }
        if (this.sway) this.sway(dt);      // 보이는 움직임만 (bagknight-scene.js)
        for (const m of this.mark) m.t -= dt;
        this.mark = this.mark.filter(m => m.t > 0);
        if (h.hp <= 0) return;
        this.walk(dt);
        this.spell(dt);
        this.arms.forEach((w, i) => {
            if (w.do === 'orbit') return;
            this.echo(w, dt);
            w.t = Math.max(0, w.t - dt);
            if (w.t <= 0 && h.roll <= 0 && !h.ult && this.fire(w)) { w.t = w.cd; this.toll(w); }
            hud.cool(i, w.t / w.cd);
        });
        this.orbit(dt);
        this.follow(dt);
        hud.guard(h.shield ? h.gcd / h.shield : 0);
        for (const e of this.foes) if (e.hp > 0) this.think(e, dt * this.deep.speed * REGION[this.plan.region].speed * (e.slow > 0 ? (e.boss ? .8 : .5) : 1), dt);
        this.shove();
        this.foes = this.foes.filter(e => e.hp > 0);
        this.fly(dt);
        this.traps();
        for (const q of this.gems) {
            q.t += dt;
            const dx = h.x - q.x, dy = h.y - 14 - q.y, l = Math.hypot(dx, dy) || 1;
            if (q.t < .4) { q.x += q.vx * dt; q.y += q.vy * dt; } else { q.x += dx / l * 240 * dt; q.y += dy / l * 240 * dt; if (l < 12) { q.gone = true; this.gain(q); beep(980, .06, 'square', .025, 1300); } }
        }
        this.gems = this.gems.filter(q => !q.gone);
        if (this.ended) return;
        const more = this.wave < this.plan.waves.length;
        if (this.ph === 'fight' && this.foes.length <= (more && this.wave ? REGION[this.plan.region].rush : 0)) {      // 깊은 지역에서는 다 잡기 전에 다음 무리가 나옴
            this.wait -= dt;
            if (this.wait > 0) return;
            if (more) { this.come(this.plan.waves[this.wave++]); this.wait = .6; } else this.clear();
        }
        this.idle(dt);
    },
    walk(dt) {
        const h = this.hero;
        for (const k of ['inv', 'sore', 'rcd', 'swing', 'gcd']) h[k] = Math.max(0, h[k] - dt);
        if (h.shield && !h.guard && !h.gcd) { h.guard = 1; SFX.put(); }
        hud.roll(h.rcd > 0);
        let [mx, my] = this.dir(), v = h.v;
        if (h.roll > 0) { if (this.has('cloak')) this.shade(); h.roll -= dt; mx = h.rx; my = h.ry; v = Math.max(290, h.v * 2.3); if (Math.random() < .5) fx.puff(h.x, h.y, '#fff3dc', 1); }
        if (h.ult) v *= ULT[this.who].walk;
        h.x += (mx * v + h.kx) * dt;
        h.y += (my * v * .9 + h.ky) * dt;
        h.kx *= .86;
        h.ky *= .86;
        if (mx || my) { h.walk += dt; if ((this.moved += dt) > 1.5) hint(false); if (!h.swing) h.face = Math.atan2(my, mx); } else h.walk = 0;
        this.bound(h, 7);
        const c = Math.cos(h.face);
        if (Math.abs(c) > .2) h.side = c > 0 ? 1 : -1;
        if ((mx || my) && h.roll <= 0 && Math.floor(h.walk * 4.7) !== Math.floor((h.walk - dt) * 4.7)) fx.puff(h.x - h.side * 7, h.y, '#fff3dc', 1);
    },
    /* 괴물끼리 겹치지 않게 */
    shove() {
        const l = this.foes, fixed = e => e.F.kb === 0;
        for (let i = 0; i < l.length; i++) for (let j = i + 1; j < l.length; j++) {
            const p = l[i], q = l[j], dx = q.x - p.x, dy = q.y - p.y, d = Math.hypot(dx, dy) || 1, o = p.r + q.r - d;
            if (o <= 0 || p.boss || q.boss) continue;
            const u = fixed(p) ? 0 : .5, w = fixed(q) ? 0 : .5;
            p.x -= dx / d * o * u; p.y -= dy / d * o * u;
            q.x += dx / d * o * w; q.y += dy / d * o * w;
        }
    },
    fly(dt) {
        const h = this.hero, a = this.a;
        for (const s of this.shots) {
            s.t -= dt;
            if (s.go) { this[s.go](s, dt); continue; }
            s.x += s.vx * dt;
            s.y += s.vy * dt;
            if (s.me) {
                for (const e of this.foes) if (e.hp > 0 && e.st !== 'in' && !s.hit.has(e) && Math.hypot(e.x - s.x, this.chest(e) - s.y) < e.r + s.r + (e.boss ? 4 : 0)) {
                    s.hit.add(e);
                    if (s.k === 'orb') { this.boom(s); s.t = 0; break; }
                    this.hurt(e, s.a.hit, s.vx, s.vy, s.a, 50);
                    if (s.a.blast) { this.boom({ x: s.x, y: s.y, a: { ...s.a, hit: s.a.hit * s.a.blast } }); s.t = 0; break; }
                    s.t = Math.min(s.t, s.hit.size > 1 ? 0 : .5);
                }
            } else if (Math.hypot(h.x - s.x, h.y - 13 - s.y) < 6 + s.r) { const hurt = h.inv <= 0; this.ouch(s.x, s.y + 13); if (hurt) s.t = 0; }
            if (this.obs.some(o => Math.hypot(o.x - s.x, o.y - 14 - s.y) < o.r + 1)) { if (s.k === 'orb' && s.t > 0) this.boom(s); s.t = 0; }
            if (s.x < a.x - 4 || s.x > a.x + a.w + 4 || s.y < a.y - 34 || s.y > a.y + a.h) s.t = 0;
        }
        this.shots = this.shots.filter(s => s.t > 0);
    },
    /* 바닥에 미리 보인 자리가 터짐: 떨어지는 불·수정(fall), 솟는 수정(spike) */
    traps() {
        const h = this.hero;
        for (const m of this.mark) if (m.k === 'rain') this.pour(m); else if (m.k === 'pool') this.pool(m);
        for (const m of this.mark) if ((m.k === 'fall' || m.k === 'spike') && !m.did && m.t < .3) {
            m.did = true;
            if (m.k === 'fall') { SFX.big(); fx.quake(2); } else beep(rnd(500, 700), .09, 'triangle', .035, 200);
            fx.burst(m.x, m.y, m.ice ? ['#59c8f5', '#dffaff', '#8f7bff'] : ['#f0801e', '#f9c430', '#d8392c'], m.k === 'fall' ? 12 : 5, 90);
            if (Math.hypot(h.x - m.x, (h.y - m.y) * 1.3) < m.r + 4) this.ouch(m.x, m.y);
        }
    },
    gain(q) { this.gem += q.n; hud.gem(this.gem); },
    bound(o, r) {
        const a = this.a;
        o.x = clamp(o.x, a.x + r, a.x + a.w - r);
        o.y = clamp(o.y, a.y + 10, a.y + a.h - 3);
        for (const b of this.obs) {
            const dx = o.x - b.x, dy = (o.y - b.y) * 1.4, l = Math.hypot(dx, dy) || 1, q = b.r + r - 3 - l;
            if (q > 0) { o.x += dx / l * q; o.y += dy / l * q / 1.4; }
        }
    },

    /* ───────── 방을 깬 뒤 ───────── 보물 상자 → 가방 → 문 */
    clear() {
        const h = this.hero, { boss, region } = this.plan;
        this.rooms++;
        if (boss) this.bosses++;
        if (this.n === ROOMS - 1) { this.finish(true); return; }
        this.ph = 'loot';
        this.shots = [];
        this.wares = pack.loot(boss || this.plan.elite ? 'boss' : this.prize, region);
        SFX.win();
        const heal = boss ? RULE.heal.boss : this.prize === 'rest' ? RULE.heal.rest : this.depth > 7 ? 0 : RULE.heal.room;
        if (heal) { h.hp = Math.min(h.max, h.hp + heal); fx.burst(h.x, h.y - 24, ['#ff7a6a', '#fff'], 14, 70); }
        this.treasure(900);
        if (this.prize === 'gem') this.drop(this.box.x, this.box.y - 10, 8 + region * 4);
        keep(true);
    },
    treasure(ms) {
        const h = this.hero;
        this.box = { x: this.a.x + this.a.w / 2, y: this.a.y + this.a.h * .46, t: 0 };
        setTimeout(() => { if (live && this.hero === h && h.hp > 0 && this.ph === 'loot') this.bag(this.wares); }, ms);
    },
    /* 가방 열기. sale은 상인에게서 고른 것 [이름, 별, 값, 팔았는지]: 가방에 넣었을 때만 값을 냄 */
    bag(wares, sale) {
        this.stick = null;
        this.before = pack.dump();
        pack.show(wares, () => {
            const h = this.hero, was = h.max;
            this.before = null;
            this.box = null;
            this.equip();
            if (h.max > was) h.hp += h.max - was;
            if (sale) { if (pack.got) this.pay(sale); } else if (wares) { if (this.plan.boss) this.altar(); else this.unlock(); }
            keep(true);
        }, sale ? sale[2] : 0);
        if (!sale) return;
        const o = pack.items.find(o => !o.own), q = pack.room(o);      // 산 것은 빈자리에 저절로. 마음에 안 들면 옮기거나 빼면 됨
        if (q) pack.take(o, ...q); else toast('넣을 자리가 없어요. 자리를 비워 보세요', 2400);
    },
    peek() {
        if (!live || busy()) return;
        if (this.ph === 'door' || this.ph === 'event') this.bag(null);
        else if (this.ph === 'fight') toast('싸우는 동안에는 가방을 열 수 없어요', 1300);
    },
    finish(win) {
        if (this.ended) return;
        this.ended = true;
        for (const q of this.gems) { this.gain(q); q.n = 0; }
        const { depth, rooms, bosses, kills, who } = this;
        ended(win, { depth, rooms, bosses, kills, who, win, secs: Math.round(this.time), gems: Math.floor(this.gem), arms: this.arms.map(a => a.k).slice(0, 6) }, placeOf(this.n));
    },

    /* ───────── 괴물의 움직임 ───────── */
    think(e, dt, real) {
        const h = this.hero, a = this.a, dx = h.x - e.x, dy = h.y - e.y, l = Math.hypot(dx, dy) || 1, to = Math.atan2(dy, dx);
        const go = (v, an = to) => { e.x += Math.cos(an) * v * dt; e.y += Math.sin(an) * v * .9 * dt; if (Math.abs(Math.cos(an)) > .2) e.right = Math.cos(an) > 0; };
        e.t -= dt;
        e.ph += dt;
        e.hit = Math.max(0, e.hit - real);
        e.slow = Math.max(0, e.slow - real);
        e.x += e.vx * real;
        e.y += e.vy * real;
        e.vx *= .85;
        e.vy *= .85;
        if (e.st === 'in') {
            if (e.t <= 0) { e.st = 'go'; e.t = e.boss ? 1 : rnd(.4, 1); fx.puff(e.x, e.y - 6, '#e6d8ee', 10); if (e.boss) fx.quake(6); }
            return;
        }
        if (this.ail(e, real)) return;
        if (e.held > 0 && !e.z) { e.held -= real; this.bound(e, e.r); return; }      // 어질어질: 움직이지도 때리지도 못함
        BRAIN[e.k](e, dt, { h, a, dx, dy, l, to, go });
        if (e.st === 'fly') { e.x = clamp(e.x, a.x + e.r, a.x + a.w - e.r); e.y = clamp(e.y, a.y + 10, a.y + a.h - 3); } else this.bound(e, e.r);
        if (e.z < 9 && this.gap(e, h.x, h.y) < (e.boss ? -4 : 3) && e.st !== 'dizzy' && e.st !== 'rest') this.ouch(e.x, e.y, e);
    },
    /* 불과 독: 반 초마다 아픔. 이것으로 쓰러지면 true */
    ail(e, dt) {
        if (e.burn <= 0 && !e.dose) return false;
        const y = this.chest(e), bit = (d, f, x) => { d = Math.max(1, Math.round(d)); e.hp -= d; this.charge(e, d); fx.num(e.x + x, y - 16, d, f); };
        e.burn = Math.max(0, e.burn - dt);
        if (e.dose && (e.venom -= dt) <= 0) e.dose = 0;
        if (e.burn && Math.random() < .35) fx.spark(e.x + rnd(-9, 9), y + rnd(-12, 12), pickOne(['#f0801e', '#f9c430', '#d8392c']));
        if (e.dose && Math.random() < .3) fx.spark(e.x + rnd(-9, 9), y + rnd(-12, 12), pickOne(['#7ddc3a', '#c6f58a', '#4fae2c']));
        if ((e.tick += dt) < .5) return false;
        e.tick = 0;
        if (e.burn) bit(e.burnD, '#ff9a3a', 10);
        if (e.dose) bit(e.venomD * e.dose, '#9cec52', -10);
        if (e.hp > 0) return false;
        this.kill(e);
        return true;
    },
    /* 대장이 절반 아래로 내려가면 화를 냄 */
    anger(e) {
        const mad = e.hp < e.max / 2;
        if (mad && !e.mad) { e.mad = true; toast(`${e.F.n}이 화났어요!`, 1300); fx.quake(6); SFX.roar(); if (e.k === 'dragon') for (const q of [.15, .85]) this.spawn('bat', this.a.x + this.a.w * q, this.a.y + 40); }
        return mad;
    },
    mouth(e) { return [e.x + (e.right ? 1 : -1) * MOUTH[0], e.y - MOUTH[1]]; },
};
const MOUTH = [42, 80];      // 용의 입 자리 (발에서)

/* 괴물마다 하는 짓. st: go 다가오기 · set 준비 · 그 밖은 괴물마다. s = { h 나, a 바닥, dx, dy, l 거리, to 방향, go(빠르기, 방향) } */
const BRAIN = {
    bat(e, dt, s) { s.go(e.v * (1 + Math.sin(e.ph * 3) * .5), s.to + Math.sin(e.ph * 2.2) * 1.2); },
    slime(e, dt, { dx, dy, l }) {
        if (e.st === 'go' && e.t <= 0) { e.st = 'set'; e.t = .4; }
        else if (e.st === 'set' && e.t <= 0) { const d = Math.min(l + 8, 92); Object.assign(e, { st: 'fly', t: .5, jx: dx / l * d * 2, jy: dy / l * d * 2, right: dx > 0 }); }
        else if (e.st === 'fly') {
            e.x += e.jx * dt;
            e.y += e.jy * dt;
            e.z = Math.sin((1 - e.t / .5) * Math.PI) * 28;
            if (e.t <= 0) { e.z = 0; e.st = 'go'; e.t = rnd(.6, 1.1); fx.puff(e.x, e.y, '#8ad640', 5); }
        }
    },
    /* 고블린: 멈칫한 뒤 곧게 달려듦 */
    goblin(e, dt, { dx, l, to, go }) {
        if (e.st === 'go') { go(e.v); if (l < 100 && e.t <= 0) { e.st = 'set'; e.t = .65; e.an = to; } }
        else if (e.st === 'set') { e.right = dx > 0; if (e.t > .22) e.an = to; if (e.t <= 0) { e.st = 'run'; e.t = .42; SFX.slash(); } }
        else if (e.st === 'run') { go(250, e.an); if (e.t <= 0) { e.st = 'rest'; e.t = .85; } }
        else if (e.t <= 0) { e.st = 'go'; e.t = .4; }
    },
    /* 뿔딱정벌레: 벽에 닿을 때까지 들이받고, 부딪히면 어질어질 */
    beetle(e, dt, { a, dx, l, to, go }) {
        if (e.st === 'go') { go(e.v); if (l < 190 && e.t <= 0) { e.st = 'set'; e.t = .8; e.an = to; } }
        else if (e.st === 'set') { e.right = dx > 0; if (e.t > .3) e.an = to; if (e.t <= 0) { e.st = 'run'; e.t = 1.1; SFX.roll(); } }
        else if (e.st === 'run') {
            go(235, e.an);
            if (Math.random() < .4) fx.puff(e.x, e.y, '#cfe6ff', 1);
            const wall = e.x <= a.x + e.r + 1 || e.x >= a.x + a.w - e.r - 1 || e.y <= a.y + 11 || e.y >= a.y + a.h - 4 || play.obs.some(o => Math.hypot(o.x - e.x, (o.y - e.y) * 1.4) < o.r + e.r);
            if (wall || e.t <= 0) { e.st = 'rest'; e.t = wall ? 1.4 : .7; if (wall) { fx.quake(2); SFX.hit(); fx.burst(e.x, e.y - 12, ['#59c8f5', '#fff'], 8, 90); } }
        } else if (e.t <= 0) { e.st = 'go'; e.t = .6; }
    },
    bones(e, dt, { h, dx, dy, l, go }) {
        if (e.st === 'go') { go(e.v); if (l < 52 * e.zoom && e.t <= 0) { e.st = 'set'; e.t = .6; e.right = dx > 0; } }
        else if (e.st === 'set') {
            if (e.t > 0) return;
            const s = e.right ? 1 : -1;
            e.st = 'rest';
            e.t = .7;
            SFX.slash();
            play.mark.push({ k: 'arc', x: e.x, y: e.y - 18, an: s > 0 ? 0 : Math.PI, r: 44 * e.zoom, t: .2, side: s, f: ['#fff', '#d9c9ac', '#a81f24'] });
            if (dx * s > -10 && Math.hypot(dx, dy * 1.3) < 54 * e.zoom) play.ouch(e.x, e.y);
        } else if (e.t <= 0) { e.st = 'go'; e.t = .5; }
    },
    shroom(e, dt, { dx, to }) {
        e.right = dx > 0;
        if (e.st === 'go' && e.t <= 0) { e.st = 'set'; e.t = .6; }
        else if (e.st === 'set' && e.t <= 0) {
            for (const q of e.big ? [-.7, -.35, 0, .35, .7] : [-.35, 0, .35]) play.ball(e.x, e.y - 12, to + q, 92, 4, 'spore');
            e.st = 'go';
            e.t = 2.2;
            beep(420, .1, 'square', .03, 260);
        }
    },
    /* 불꼬마: 거리를 두고 맴돌며 불덩이를 던짐 */
    imp(e, dt, { h, dx, l, to, go }) {
        e.right = dx > 0;
        if (e.st === 'go') {
            const side = Math.sin(e.ph * .9) > 0 ? 1 : -1;
            go(e.v, l < 105 ? to + Math.PI + side * .6 : l > 165 ? to : to + side * 1.6);
            e.right = dx > 0;
            if (e.t <= 0) { e.st = 'set'; e.t = .55; }
        } else if (e.st === 'set') { if (e.t <= 0) { const y = e.y - 26; for (const q of e.big ? [-.25, 0, .25] : [0]) play.ball(e.x, y, Math.atan2(h.y - 13 - y, h.x - e.x) + q, 150, 5); e.st = 'rest'; e.t = .35; SFX.orb(); } }
        else if (e.t <= 0) { e.st = 'go'; e.t = rnd(1.3, 2.1); }
    },

    /* 임금 슬라임: 내 자리로 뛰어올라 짓누름. 세 번 뛰면 지쳐서 어질어질. 3분의 1씩 줄 때마다 작은 슬라임이 떨어져 나옴 */
    king(e, dt, { h, a, dx, dy, l }) {
        const mad = play.anger(e), part = Math.ceil(e.hp / e.max * 3);
        if (part < (e.part ?? 3)) { e.part = part; for (const q of [-1, 1]) play.spawn('slime', clamp(e.x + q * 46, a.x + 20, a.x + a.w - 20), clamp(e.y + 14, a.y + 20, a.y + a.h - 10)); }
        if (e.st === 'go') { e.right = dx > 0; if (e.t <= 0) { e.st = 'set'; e.t = mad ? .45 : .62; e.n++; } }
        else if (e.st === 'set') {
            if (e.t > .12) { const d = Math.min(l, mad ? 240 : 190); e.right = dx > 0; e.tx = clamp(e.x + dx / l * d, a.x + e.r, a.x + a.w - e.r); e.ty = clamp(e.y + dy / l * d, a.y + 24, a.y + a.h - 6); }
            if (e.t <= 0) { e.st = 'fly'; e.t = .74; e.fx = e.x; e.fy = e.y; SFX.roll(); }
        } else if (e.st === 'fly') {
            const q = clamp(1 - e.t / .74, 0, 1);
            e.x = lerp(e.fx, e.tx, q);
            e.y = lerp(e.fy, e.ty, q);
            e.z = Math.sin(q * Math.PI) * 112;
            if (e.t > 0) return;
            e.z = 0;
            fx.quake(7);
            SFX.big();
            fx.burst(e.x, e.y, ['#8cf07a', '#e4ffd0', '#3fc84a'], 26, 150);
            play.mark.push({ k: 'ring', x: e.x, y: e.y, r: 66, t: .3, f: '#c9ffb0', flat: true });
            if (Math.hypot(h.x - e.x, (h.y - e.y) * 1.25) < 54) play.ouch(e.x, e.y);
            const third = e.n % 3 === 0;
            if (third || mad) { const n = third ? (mad ? 13 : 9) : 6, o = rnd(TAU); for (let i = 0; i < n; i++) play.ball(e.x, e.y - 8, o + i * TAU / n, 105, 5, 'goo'); }
            e.st = third ? 'dizzy' : 'go';
            e.t = third ? 1.8 : mad ? .22 : .5;
        } else if (e.t <= 0) { e.st = 'go'; e.t = .4; }
    },

    /* 수정 골렘: 땅을 쳐서 수정 솟게 하기, 몸으로 들이받기, 수정 비 */
    golem(e, dt, { h, a, dx, l, to, go }) {
        const mad = play.anger(e), inside = (x, y) => x > a.x + 8 && x < a.x + a.w - 8 && y > a.y + 14 && y < a.y + a.h;
        if (e.st === 'go') {
            go(e.v * (mad ? 1.4 : 1));
            if (e.t > 0) return;
            const m = ['raise', 'aim', 'rain'][e.n++ % 3];
            e.right = dx > 0;
            e.st = m;
            e.t = { raise: mad ? .62 : .82, aim: .85, rain: 1.3 }[m];
            e.again = mad ? 1 : 0;
            if (m === 'rain') { SFX.roar(); for (let i = 0, n = mad ? 18 : 12; i < n; i++) play.mark.push({ k: 'fall', ice: true, x: i ? a.x + rnd(24, a.w - 24) : h.x, y: i ? a.y + rnd(30, a.h - 14) : h.y, r: 25, t: 1.2 + i * .07 }); }
        } else if (e.st === 'raise') {
            if (e.t > .2) { e.an = to; e.right = dx > 0; }
            if (e.t > 0) return;
            e.st = 'smash';
            e.t = .75;
            SFX.big();
            fx.quake(7);
            play.mark.push({ k: 'ring', x: e.x, y: e.y, r: 60, t: .3, f: '#bff0ff', flat: true });
            if (Math.hypot(h.x - e.x, (h.y - e.y) * 1.25) < 52) play.ouch(e.x, e.y);
            for (const q of mad ? [-.5, 0, .5] : [-.16, .16]) for (let i = 1; i < 10; i++) { const x = e.x + Math.cos(e.an + q) * (i * 29 + 18), y = e.y + Math.sin(e.an + q) * (i * 27 + 14); if (inside(x, y)) play.mark.push({ k: 'spike', ice: true, x, y, r: 15, t: .42 + i * .075 }); }
        } else if (e.st === 'aim') {
            if (e.t > .28) { e.an = to; e.right = dx > 0; }
            if (e.t <= 0) { e.st = 'dash'; e.t = .85; SFX.roar(); }
        } else if (e.st === 'dash') {
            go(265, e.an);
            if (Math.random() < .6) fx.puff(e.x, e.y, '#cfe6ff', 2);
            const wall = e.x <= a.x + e.r + 1 || e.x >= a.x + a.w - e.r - 1 || e.y <= a.y + 12 || e.y >= a.y + a.h - 5;
            if (!wall && e.t > 0) return;
            if (wall) { fx.quake(5); SFX.big(); fx.burst(e.x, e.y - 40, ['#59c8f5', '#fff', '#8590b0'], 20, 140); }
            if (e.again-- > 0) { e.st = 'aim'; e.t = .5; } else { e.st = 'dizzy'; e.t = 1.9; }
        } else if (e.st === 'rain' || e.st === 'smash') { if (e.t <= 0) { e.st = 'rest'; e.t = mad ? .45 : .8; } }
        else if (e.t <= 0) { e.st = 'go'; e.t = mad ? .6 : 1; }
    },

    /* 붉은 용: 불 뿜기, 불비, 날아올라 내려찍기 */
    dragon(e, dt, { h, a, dx, go }) {
        const mad = play.anger(e);
        if (e.st === 'go') {
            go(e.v * (mad ? 1.4 : 1));
            if (e.t > 0) return;
            const m = ['aim', 'rain', 'up'][e.n++ % 3];
            e.right = dx > 0;
            e.st = m;
            e.t = { aim: mad ? .65 : .85, rain: 1.3, up: .55 }[m];
            e.again = mad ? 1 : 0;
            if (m === 'rain') { SFX.roar(); for (let i = 0, n = mad ? 20 : 13; i < n; i++) play.mark.push({ k: 'fall', x: i ? a.x + rnd(24, a.w - 24) : h.x, y: i ? a.y + rnd(30, a.h - 14) : h.y, r: 27, t: 1.2 + i * .07 }); }
            if (m === 'up') SFX.roll();
        } else if (e.st === 'aim') {
            e.right = dx > 0;
            const [x, y] = play.mouth(e);
            e.an = Math.atan2(h.y - 13 - y, h.x - x);
            if (e.t <= 0) { e.st = 'breath'; e.t = 1.1; e.c = 0; SFX.roar(); }
        } else if (e.st === 'breath') {
            e.c -= dt;
            if (e.c <= 0) {
                e.c = mad ? .085 : .11;
                const [x, y] = play.mouth(e), k = Math.sin((1.1 - e.t) * 5.2) * .55;
                play.ball(x, y, e.an + k + rnd(-.05, .05), RULE.breath, 5);
                beep(rnd(120, 180), .08, 'sawtooth', .025, 70);
            }
            if (e.t <= 0) { e.st = 'rest'; e.t = mad ? .7 : 1.1; }
        } else if (e.st === 'rain') { if (e.t <= 0) { e.st = 'rest'; e.t = .6; } }
        else if (e.st === 'up') { e.z = (1 - e.t / .55) * 150; if (e.t <= 0) { e.st = 'air'; e.t = mad ? .75 : .95; } }
        else if (e.st === 'air') {
            e.z = 150;
            if (e.t > .3) { const q = Math.min(1, dt * 6); e.x += (clamp(h.x, a.x + 40, a.x + a.w - 40) - e.x) * q; e.y += (clamp(h.y + 6, a.y + 50, a.y + a.h - 8) - e.y) * q; }
            if (e.t <= 0) { e.st = 'fall'; e.t = .14; }
        } else if (e.st === 'fall') {
            e.z = Math.max(0, e.t / .14 * 150);
            if (e.t > 0) return;
            e.z = 0;
            fx.quake(8);
            SFX.big();
            fx.burst(e.x, e.y, ['#d9cdb4', '#8d6f66', '#f9c430'], 34, 170);
            play.mark.push({ k: 'ring', x: e.x, y: e.y, r: 74, t: .3, f: '#fff6b0', flat: true });
            if (Math.hypot(h.x - e.x, (h.y - e.y) * 1.25) < 62) play.ouch(e.x, e.y);
            const n = mad ? 14 : 10, o = rnd(TAU);
            for (let i = 0; i < n; i++) play.ball(e.x, e.y - 8, o + i * TAU / n, RULE.burst[mad ? 1 : 0]);
            if (e.again-- > 0) { e.st = 'up'; e.t = .55; } else { e.st = 'dizzy'; e.t = 1.6; }
        } else if (e.t <= 0) { e.st = 'go'; e.t = RULE.cool[mad ? 1 : 0]; }
    },
};
