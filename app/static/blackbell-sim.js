// 게임 '검은 종'의 싸움: 주인공·괴물·날아가는 것·떨어진 것. 화면을 모르고, 일어난 일은 ev에 쌓아 화면과 소리가 가져감
// 마을도 같은 틀에서 걷기만 함 (new Sim(h, { town: true }))
import { CELL, SKILLS, SK, ACTIVE, POW, FLOORS, BAG, MAX_LV, makeItem, statsOf, xpNeed, rng, priceOf, breakOf, clamp, pick, pack, unpack } from './blackbell-rules.js';
import { makeFloor, makeTown, closed } from './blackbell-map.js';
const { PI, hypot, atan2, sin, cos, abs, max, min, round, random } = Math, TAU = PI * 2;
export const turn = (a, b) => { const d = (b - a) % TAU; return d > PI ? d - TAU : d < -PI ? d + TAU : d; };
// 괴물 세기: near는 첫 방에서 가장 가까운 방, far는 가장 먼 방에서 곱하는 값. up·hit는 한 층 내려갈 때마다 느는 생명력과 피해
export const TUNE = { hp: 2.3, dmg: 1.9, boss: 2.1, near: .62, far: 1.12, up: .75, hit: .7 };
/* 괴물: 생명력, 피해, 빠르기, 몸 굵기, 닿는 거리, 힘 모으는 시간, 때린 뒤 쉬는 시간, 경험치, 키, 쓰는 모형 */
export const FOES = {
    skel: { n: '해골 병사', hp: 36, dmg: 8, sp: 2.7, r: .5, reach: 1.7, wind: .5, rest: .75, xp: 9, h: 1.75, body: 'skel' },
    ghoul: { n: '구울', hp: 27, dmg: 7, sp: 4.3, r: .5, reach: 1.6, wind: .34, rest: .55, xp: 8, h: 1.6, body: 'ghoul' },
    cult: { n: '이단 사제', hp: 26, dmg: 10, sp: 2.5, r: .45, reach: 8, wind: .7, rest: 1.5, xp: 11, h: 1.8, body: 'cult' },
    arch: { n: '해골 궁수', hp: 25, dmg: 9, sp: 2.6, r: .45, reach: 9, wind: .8, rest: 1.5, xp: 11, h: 1.75, body: 'skel' },
    bloat: { n: '부푼 구울', hp: 62, dmg: 12, sp: 2.1, r: .72, reach: 1.8, wind: .6, rest: .9, xp: 14, h: 1.6, body: 'ghoul', size: 1.42 },
    boss: { n: '뿔 달린 도살자', hp: 980, dmg: 24, sp: 3.1, r: 1.15, reach: 3.3, wind: .85, rest: .8, xp: 220, h: 3.6, body: 'boss' },
};
export const MODS = { fast: '재빠른', fire: '불타는', tough: '단단한', volt: '되쏘는' };
// 정예: 생명력 곱, 몸 크기, 피해 곱, 경험치 곱
const ELITE = { key: [7, 1.35, 1.45, 5], guard: [5.5, 1.3, 1.45, 5], champ: [5, 1.24, 1.3, 4], stairs: [20, 1.72, 1.5, 9] };
const KEEPER = ['', '종지기 그렘', '', '문지기 오스릭'];
const b64 = a => btoa(String.fromCharCode(...a)), un64 = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));

export class Sim {
    /* o: { depth, seed } 새 층, { run } 하던 층 이어서, { town } 마을 */
    constructor(h, o = {}) {
        const run = o.run, depth = o.town ? 0 : run ? run.d : o.depth || 1, seed = run ? run.s : o.seed ?? (random() * 1e9 | 0);
        Object.assign(this, { h, depth, seed, town: !!o.town, F: o.town ? makeTown() : makeFloor(seed, depth), r: rng(run ? random() * 1e9 | 0 : seed ^ 0x51ed), ev: [], t: 0, kills: 0, found: [], over: null, key: false, open: false, goal: 0, exitAt: null, seals: 0, rage: 0, risen: false, knell: 6 });
        this.K = FLOORS[depth - 1] || null;
        this.shots = []; this.fires = []; this.blaze = []; this.storms = []; this.loot = []; this.marks = []; this.later = [];
        this.in = { x: 0, z: 0, atk: false };
        this.flow = new Int16Array(this.F.W * this.F.H); this.flowAt = -1; this.seen = new Uint8Array(this.F.W * this.F.H);
        const [x, z] = this.F.start;
        this.p = { x: this.town ? x : x + 1, z: this.town ? z : z + 1, a: PI * 1.25, st: 'idle', t: 0, dur: 1, cd: [0, 0, 0], roll: 0, rolls: 1, safe: 0, pot: this.most, potCd: 0, hurt: 0, claw: 0, clawT: 0, r: .45, giant: 0, rich: 0, dark: 0, hits: 0 };
        this.stat();
        this.p.hp = this.s.hp; this.p.mp = this.s.mp;
        const up = 1 + TUNE.up * (depth - 1), hit = 1 + TUNE.hit * (depth - 1);
        this.foes = this.F.foes.map((f, i) => this.made(f, i, up, hit));
        this.boss = this.foes.find(f => f.k === 'boss' || f.elite === 'stairs') || null;
        this.total = this.foes.length;
        if (run) this.resume(run);
    }
    get most() { return 3 + (this.h.flask || 0); }      // 층에 들어설 때의 물약
    get lvl() { return max(1, this.depth * 2 - 1 + (this.h.lv >> 1)); }      // 떨어지는 장비의 레벨
    made(f, i, up, hit) {
        const k = FOES[f.k], e = f.elite && ELITE[f.elite], M = f.mods || [], way = f.k === 'boss' ? 1 : TUNE.near + (TUNE.far - TUNE.near) * (f.hard ?? 1);
        const n = !e ? k.n : f.elite === 'key' ? KEEPER[this.depth] : f.elite === 'guard' ? '상자지기' : f.elite === 'stairs' ? this.K.guard[0] : `${M.map(m => MODS[m]).join(' ')} ${k.n}`;
        const q = { id: i, k: f.k, x: f.x, z: f.z, a: random() * TAU, st: 'sleep', t: 0, r: k.r * (e ? 1.25 : 1), size: (e ? e[1] : .94 + random() * .12) * (k.size || 1), elite: f.elite || '', mods: M, n, room: f.room, sp: k.sp * (.92 + random() * .16) * (M.includes('fast') ? 1.32 : 1), wait: random() * .4, stun: 0, burn: 0, slow: 0, weak: 0, kx: 0, kz: 0, flash: 0, side: random() < .5 ? 1 : -1, act: '', next: 0, call: 0 };
        q.big = f.k === 'boss' || f.elite === 'stairs';
        q.max = q.hp = round(k.hp * up * way * TUNE.hp * (e ? e[0] : f.k === 'boss' ? TUNE.boss : 1));
        q.dmg = k.dmg * hit * way * TUNE.dmg * (e ? e[2] : 1);
        q.xp = k.xp * (1 + .3 * (this.depth - 1)) * (e ? e[3] : 1);
        return q;
    }
    stat() { const old = this.s; this.s = statsOf(this.h); if (old && this.p) { this.p.hp = min(this.s.hp, this.p.hp + max(0, this.s.hp - old.hp)); this.p.mp = min(this.s.mp, this.p.mp); } }
    say(e, o) { this.ev.push({ e, ...o }); }
    rk(k) { return this.h.rank[SK[k]]; }

    /* ───────── 하던 층 두기와 잇기 ───────── */
    data() {
        const p = this.p, F = this.F, R = v => round(v * 10) / 10, bits = new Uint8Array(this.seen.length + 7 >> 3);
        this.seen.forEach((v, i) => { if (v) bits[i >> 3] |= 1 << (i & 7); });
        return { d: this.depth, s: this.seed, t: round(this.t), k: this.kills, x: R(p.x), z: R(p.z), hp: round(p.hp), mp: round(p.mp), pot: p.pot, key: +this.key, open: +this.open, goal: this.goal, seals: this.seals, rage: this.rage, risen: +this.risen,
            dead: this.foes.filter(f => f.hp <= 0 && f.id < this.F.foes.length).map(f => f.id), weak: this.foes.filter(f => f.hp > 0 && f.elite && f.hp < f.max).map(f => [f.id, round(f.hp / f.max * 100)]),
            gone: F.props.map((q, i) => q.gone || q.used ? i : -1).filter(i => i >= 0), seen: b64(bits), loot: this.loot.filter(l => l.it || l.key || l.pot).slice(0, 24).map(l => [R(l.tx), R(l.tz), l.it ? pack(l.it) : l.key ? 'key' : 'pot']) };
    }
    resume(d) {
        const p = this.p, F = this.F;
        Object.assign(this, { t: d.t, kills: d.k, key: !!d.key, open: !!d.open, goal: d.goal, seals: d.seals, rage: d.rage, risen: !!d.risen });
        Object.assign(p, { x: d.x, z: d.z, lx: d.x, lz: d.z, hp: clamp(d.hp, 1, this.s.hp), mp: clamp(d.mp, 0, this.s.mp), pot: d.pot });
        for (const i of d.dead) if (this.foes[i]) Object.assign(this.foes[i], { hp: 0, st: 'dead', t: 99 });
        for (const [i, v] of d.weak || []) if (this.foes[i]) this.foes[i].hp = max(1, this.foes[i].max * v / 100);
        for (const i of d.gone) { const q = F.props[i]; if (q) { if (q.hp) q.gone = true; else q.used = true; } }
        const bits = un64(d.seen || '');
        for (let i = 0; i < this.seen.length; i++) this.seen[i] = bits[i >> 3] >> (i & 7) & 1;
        for (const [x, z, v] of d.loot || []) { const it = Array.isArray(v) ? unpack(v) : null; if (it || v === 'key' || v === 'pot') this.loot.push({ x, z, tx: x, tz: z, fx: x, fz: z, r: .3, t: 1, id: random(), ...(it ? { it } : { [v]: 1 }) }); }
        if (this.goal >= 3) this.way();
        if (this.block(p.x, p.z)) { p.x = F.start[0] + 1; p.z = F.start[1] + 1; }
        this.fit(p);
    }

    /* ───────── 길과 부딪힘 ───────── */
    solid(x, y) { const F = this.F; if (x < 0 || y < 0 || x >= F.W || y >= F.H || closed(F.g[y * F.W + x])) return true; return !this.open && F.gate.some(g => g[0] === x && g[1] === y); }
    block(x, z) { return this.solid(x / CELL | 0, z / CELL | 0); }
    clear(x0, z0, x1, z1) { const d = hypot(x1 - x0, z1 - z0), n = Math.ceil(d / .5); for (let i = 1; i < n; i++) if (this.block(x0 + (x1 - x0) * i / n, z0 + (z1 - z0) * i / n)) return false; return true; }
    push(o, dx, dz) {
        const d = hypot(dx, dz), n = max(1, Math.ceil(d / .3));
        let bump = false;
        for (let i = 0; i < n; i++) { o.x += dx / n; o.z += dz / n; if (this.fit(o)) bump = true; }
        return bump;
    }
    fit(o) {
        const r = min(o.r, .8), cx = o.x / CELL | 0, cz = o.z / CELL | 0;
        let hit = false;
        for (let y = cz - 1; y <= cz + 1; y++) for (let x = cx - 1; x <= cx + 1; x++) if (this.solid(x, y)) {
            const px = clamp(o.x, x * CELL, (x + 1) * CELL), pz = clamp(o.z, y * CELL, (y + 1) * CELL), dx = o.x - px, dz = o.z - pz, d = hypot(dx, dz);
            if (d >= r) continue;
            hit = true;
            if (d > 1e-5) { o.x += dx / d * (r - d); o.z += dz / d * (r - d); } else { o.x = o.lx ?? o.x; o.z = o.lz ?? o.z; }
        }
        for (const p of this.F.props) if (!p.flat && !p.gone) { const dx = o.x - p.x, dz = o.z - p.z, m = p.r + r * .8, d = hypot(dx, dz); if (d < m && d > 1e-5) { o.x += dx / d * (m - d); o.z += dz / d * (m - d); hit = true; } }
        if (!this.block(o.x, o.z)) { o.lx = o.x; o.lz = o.z; }
        return hit;
    }
    route() {
        const F = this.F, c = (this.p.z / CELL | 0) * F.W + (this.p.x / CELL | 0);
        if (c === this.flowAt) return;
        this.flowAt = c;
        this.flow.fill(-1);
        const q = [c];
        this.flow[c] = 0;
        for (let i = 0; i < q.length; i++) { const k = q[i], d = this.flow[k]; if (d > 22) break; const x = k % F.W, y = k / F.W | 0; for (const [a, b] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) { const n = (y + b) * F.W + x + a; if (this.flow[n] < 0 && !this.solid(x + a, y + b)) { this.flow[n] = d + 1; q.push(n); } } }
    }
    downhill(f) {
        const F = this.F, x = f.x / CELL | 0, y = f.z / CELL | 0, d = this.flow[y * F.W + x];
        if (d < 0) return null;
        let best = null;
        for (const [a, b] of [[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1], [1, -1], [-1, 1], [-1, -1]]) { if (a && b && (this.solid(x + a, y) || this.solid(x, y + b))) continue; const n = this.flow[(y + b) * F.W + x + a]; if (n >= 0 && n < d && (!best || n < best[0])) best = [n, (x + a + .5) * CELL, (y + b + .5) * CELL]; }
        return best && [best[1] - f.x, best[2] - f.z];
    }

    /* ───────── 주인공이 하는 일 ───────── */
    nearest(far, wide) {
        const p = this.p, a = this.in.x || this.in.z ? atan2(this.in.x, this.in.z) : p.a;
        let best = null;
        for (const f of this.foes) if (f.hp > 0) { const d = hypot(f.x - p.x, f.z - p.z) - f.r; if (d > far || !this.clear(p.x, p.z, f.x, f.z)) continue; const s = d + abs(turn(a, atan2(f.x - p.x, f.z - p.z))) * (wide ? .5 : 1.1); if (!best || s < best[0]) best = [s, f, d]; }
        return best && { f: best[1], d: best[2] };
    }
    face(far) { const n = this.nearest(far); if (n) this.p.a = atan2(n.f.x - this.p.x, n.f.z - this.p.z); else if (this.in.x || this.in.z) this.p.a = atan2(this.in.x, this.in.z); return n; }
    set(st, dur) { const p = this.p; p.st = st; p.t = 0; p.dur = dur; p.done = 0; }
    /* 가까이에 깨어 있는 적이 있는지 (마을 문을 여는 데 씀) */
    get danger() { const p = this.p; return this.foes.some(f => f.hp > 0 && f.st !== 'sleep' && hypot(f.x - p.x, f.z - p.z) < 14); }
    skill(i) {
        const p = this.p, k = SKILLS[ACTIVE[i]], s = this.s;
        if (this.over || this.town || p.st === 'dead' || p.st === 'spin' || p.st === 'leap' || p.st === 'roll' || p.st === 'wave' && p.t < p.dur * .7) return false;
        if (p.cd[i] > 0) return false;
        if (p.mp < k.mp) { this.say('nomana'); return false; }
        if (!(s.u.has('twin') && random() < .25)) p.mp -= k.mp;
        p.cd[i] = this.cool(i);
        if (i === 0) { this.set('spin', this.rk('spin') >= 3 ? 1.45 : 1.05); this.say('spin'); }
        if (i === 1) { this.face(11); this.set('wave', .46 / s.as ** .5); }
        if (i === 2) {
            const n = this.face(8), d = n ? clamp(n.d + .2, .5, 6.5) : 5;
            this.set('leap', .56);
            let q = d;
            while (q > .6 && (this.block(p.x + sin(p.a) * q, p.z + cos(p.a) * q) || !this.clear(p.x, p.z, p.x + sin(p.a) * q, p.z + cos(p.a) * q))) q -= .4;
            p.leap = max(0, q) / p.dur;
            this.say('leap');
        }
        return true;
    }
    cool(i) { return i === 2 && this.rk('leap') >= 3 ? 4.8 : SKILLS[ACTIVE[i]].cd; }
    get rollMost() { return this.s.u.has('ghost') ? 2 : 1; }
    roll() {
        const p = this.p;
        if (this.over || p.rolls < 1 || p.st === 'dead' || p.st === 'leap' || p.st === 'roll' && p.t < p.dur * .8) return false;
        if (this.in.x || this.in.z) p.a = atan2(this.in.x, this.in.z);
        this.set('roll', .44);
        p.rolls--;
        if (p.roll <= 0) p.roll = 1.15;
        p.safe = max(p.safe, .4);
        p.cut = new Set();
        this.say('roll', { x: p.x, z: p.z });
        return true;
    }
    potion() {
        const p = this.p, s = this.s;
        if (this.over || this.town || p.st === 'dead' || p.pot < 1 || p.potCd > 0 || p.hp >= s.hp) return false;
        p.pot--;
        p.potCd = 1.2;
        const n = round(s.hp * .45);
        p.hp = min(s.hp, p.hp + n);
        if (s.u.has('dome')) p.safe = 3;
        if (s.u.has('moon')) { this.say('frost', { x: p.x, z: p.z, r: 5 }); for (const f of this.foes) if (f.hp > 0 && f.st !== 'sleep' && hypot(f.x - p.x, f.z - p.z) < 5 + f.r) { f.slow = 3.5; if (!f.big) { f.stun = max(f.stun, 2); f.ice = 2; if (f.st === 'wind') { f.st = 'chase'; this.drop(f); } } } }
        this.say('potion', { n });
        return true;
    }
    hitFoe(f, mul, o = {}) {
        if (f.hp <= 0) return;
        const s = this.s, p = this.p, crit = random() < s.cc + (f.slow > 0 && s.u.has('frost') ? .15 : 0);
        if (f.burn > 0) mul *= s.bd * (s.u.has('forge') ? 1.3 : 1);
        if (f.weak > 0) mul *= 1 + f.weakBy;
        if (s.u.has('antler') && p.mp > s.mp / 2) mul *= 1.2;
        if (p.rich > 0) mul *= 1.25;
        if (p.giant > 0) mul *= 1.4;
        if (f.mods.includes('tough')) mul *= .62;
        const n = max(1, round((s.min + random() * (s.max - s.min)) * mul * (crit ? s.cd : 1)));
        f.hp -= n;
        f.flash = 1;
        if (f.st === 'sleep') this.wake(f);
        const a = o.a ?? atan2(f.x - p.x, f.z - p.z), k = (o.knock ?? 1.6) * (f.big ? .06 : f.elite ? .35 : 1);
        f.kx += sin(a) * k * 3; f.kz += cos(a) * k * 3;
        if (o.stun && !f.big) { f.stun = max(f.stun, o.stun * (f.elite ? .5 : 1)); if (f.st === 'wind') { f.st = 'chase'; this.drop(f); } }
        if (o.burn) this.light(f);
        if (o.slow) f.slow = max(f.slow, o.slow);
        this.say(o.soft ? 'burn' : 'hit', { x: f.x, z: f.z, y: FOES[f.k].h * f.size, n, crit, k: f.k, a });
        if (crit && s.u.has('butcher') && !o.echo) for (const g of this.foes) if (g !== f && g.hp > 0 && hypot(g.x - f.x, g.z - f.z) < 2.6) this.hitFoe(g, mul * .5, { echo: 1, knock: .6 });
        if (f.mods.includes('volt') && !o.soft && (f.voltAt || -9) < this.t - 1.3 && f.hp > 0) { f.voltAt = this.t; const at = random() * TAU; for (let i = 0; i < 6; i++) this.shots.push({ k: 'bolt', x: f.x, z: f.z, a: at + i / 6 * TAU, sp: 5, r: .28, t: 0, life: 1.5, dmg: f.dmg * .5 }); this.say('bolt', { x: f.x, z: f.z }); }
        if (f.hp <= 0) this.kill(f, a);
    }
    /* 불을 붙임 */
    light(f) { f.burn = 3; f.burnBy = (this.s.min + this.s.max) / 2 * .32 * (1 + .2 * this.rk('spread')) * this.s.bd; }
    /* 되돌려 주는 피해: 치명타와 밀침이 없음 */
    bite(f, n) { if (f.hp <= 0) return; f.hp -= n = max(1, round(n)); f.flash = .6; this.say('burn', { x: f.x, z: f.z, y: FOES[f.k].h * f.size, n, k: f.k }); if (f.hp <= 0) this.kill(f, f.a + PI); }
    drop(f) { this.marks = this.marks.filter(m => m.f !== f); }
    kill(f, a) {
        const s = this.s, p = this.p, r = this.r, h = this.h;
        f.hp = 0; f.st = 'dead'; f.t = 0; f.da = a;
        this.drop(f);
        this.kills++; h.kills++;
        this.say('die', { x: f.x, z: f.z, k: f.k, elite: f.elite, id: f.id });
        if (p.st !== 'dead') p.hp = min(s.hp, p.hp + s.loh + (s.u.has('skull') ? s.hp * .04 : 0));
        if (this.kills % 12 === 0 && p.pot < this.most + 1) { p.pot++; this.say('pot'); }
        if (this.rk('giant') && p.giant <= 0 && ++this.rage >= 25) { this.rage = 0; p.giant = 8; this.say('giant', { x: p.x, z: p.z }); }
        // 번지는 불
        const sp = this.rk('spread');
        if (sp && f.burn > -.3 && f.burnBy) for (const g of this.foes) if (g !== f && g.hp > 0 && hypot(g.x - f.x, g.z - f.z) < 2.4 + .6 * sp + g.r) { if (g.burn <= 0) this.say('catch', { x: g.x, z: g.z, fx: f.x, fz: f.z }); this.light(g); if (g.st === 'sleep') this.wake(g); }
        // 부푼 구울은 잠깐 뒤에 터짐
        if (f.k === 'bloat') { this.marks.push({ k: 'ring', x: f.x, z: f.z, a: 0, r: 2.8, t: 0, dur: .95, gas: 1 }); this.later.push([.95, () => { this.say('gas', { x: f.x, z: f.z, r: 2.8 }); if (hypot(p.x - f.x, p.z - f.z) < 2.8 + p.r) this.hurt(f.dmg * 1.5, atan2(p.x - f.x, p.z - f.z), { push: 1 }); for (const g of this.foes) if (g.hp > 0 && hypot(g.x - f.x, g.z - f.z) < 2.8 + g.r) this.bite(g, f.max * .45); }]); }
        this.xp(f.xp);
        const lv = this.lvl, it = o => this.toss(f.x, f.z, { it: makeItem(r, lv, o) }), gold = n => this.toss(f.x, f.z, { gold: round(n * (1 + .3 * (this.depth - 1)) * s.gf * (.7 + r() * .6)) });
        if (f.big) {
            const boss = f.k === 'boss';
            it({ rar: boss || r() < .4 ? 3 : 2 }); it({ rar: 2 }); if (boss) it({ rar: 2 }); it({ rar: 1 });
            for (let i = 0; i < 6; i++) gold(boss ? 26 : 16);
            for (const g of this.foes) if (g !== f && g.hp > 0 && g.room === 9) { g.hp = 0; g.st = 'dead'; g.t = 0; g.da = random() * TAU; this.kills++; this.say('die', { x: g.x, z: g.z, k: g.k, id: g.id }); }
            this.goal = 3;
            if (boss) h.wins++;
            h.far = max(h.far, this.depth + 1);
            this.later.push([1.4, () => { this.way(); this.say('way', { boss }); }]);
            return;
        }
        if (f.elite) { it({ rar: r() < (f.elite === 'champ' ? .16 : .24) ? 3 : 2 }); it({ rar: 1 }); for (let i = 0; i < 3; i++) gold(14); if (f.elite === 'key') this.toss(f.x, f.z, { key: 1 }); return; }
        if (r() < .38) gold(9);
        // 처음 몇은 넉넉히: 셋째와 여섯째 괴물은 꼭 무언가를 떨어뜨림
        if (h.kills === 3) it({ rar: 1, slot: 'weapon' }); else if (h.kills === 6) it({ rar: 1, slot: 'shield' }); else if (r() < .13) it();
    }
    /* 층의 끝을 엶: 계단 앞의 푸른 불이 꺼지거나, 대장이 쓰러진 자리에 푸른 문이 열림 */
    way() { const b = this.F.rooms.find(q => q.boss); this.exitAt = this.F.down || { x: (b.x + b.w / 2) * CELL, z: (b.y + b.h / 2) * CELL, portal: 1 }; this.away = false; }
    xp(n) {
        const h = this.h;
        if (h.lv >= MAX_LV) return;
        h.xp += n;
        while (h.lv < MAX_LV && h.xp >= xpNeed(h.lv)) { h.xp -= xpNeed(h.lv); h.lv++; this.stat(); this.p.hp = this.s.hp; this.p.mp = this.s.mp; this.say('level', { lv: h.lv }); }
    }
    /* 주인공의 몸이 설 수 있는 자리인지. own: 물건이 나온 상자는 막힌 것으로 치지 않음 */
    free(x, z, own) {
        const r = this.p.r, cx = x / CELL | 0, cz = z / CELL | 0;
        for (let j = cz - 1; j <= cz + 1; j++) for (let i = cx - 1; i <= cx + 1; i++) if (this.solid(i, j) && hypot(x - clamp(x, i * CELL, (i + 1) * CELL), z - clamp(z, j * CELL, (j + 1) * CELL)) < r) return false;
        return !this.F.props.some(p => !p.flat && !p.gone && !p.hp && p !== own && hypot(x - p.x, z - p.z) < p.r + r * .8);
    }
    /* 물건이 떨어질 자리: 관과 벽 사이처럼 걸어서 닿지 못하는 틈은 피하고, 마땅한 곳이 없으면 주인공 발밑 */
    spot(x, z) {
        const own = this.F.props.find(p => hypot(p.x - x, p.z - z) < .05);
        for (let k = 0; k < 12; k++) {
            const a = random() * TAU, far = (own ? own.r + .5 : .7) + random() * 1.1;
            let d = 0;
            while (d < far && this.free(x + sin(a) * (d + .2), z + cos(a) * (d + .2), own)) d += .2;
            const e = { x: x + sin(a) * d, z: z + cos(a) * d };
            if (d > .5 && this.free(e.x, e.z) && this.F.on(e.x, e.z)) return e;
        }
        return { x: this.p.x, z: this.p.z };
    }
    toss(x, z, o) {
        const q = { x, z, r: .3, ...o }, e = this.spot(x, z);
        Object.assign(q, { tx: e.x, tz: e.z, fx: x, fz: z, t: 0, id: random() });
        this.loot.push(q);
        this.say('toss', { rar: o.it ? o.it.rar : -1, key: o.key, l: q });
    }
    /* o.from: 때린 괴물 (되돌림과 불씨 갑옷이 봄) */
    hurt(n, a, o = {}) {
        const p = this.p, s = this.s, f = o.from;
        if (p.safe > 0 || p.st === 'dead' || this.over) return false;
        n *= (.88 + random() * .24) * (1 - s.cut);
        if (s.u.has('black') && p.hp < s.hp / 3) n *= .5;
        if (p.giant > 0) n *= .7;
        if (f && f.weak > 0) n *= 1 - f.weakBy;
        if (f && f.burn > 0) n *= 1 - .08 * this.rk('cinder');
        n = max(1, round(n));
        p.hp -= n;
        p.hurt = 1;
        this.say('hurt', { n, x: p.x, z: p.z, a, big: n > s.hp * .16 });
        if (s.u.has('crack') && random() < .2) this.later.push([0, () => { this.say('burst', { x: p.x, z: p.z, r: 3 }); this.around(p.x, p.z, 3, 1.2, { burn: 1 }); }]);
        if (f && f.hp > 0) {
            const back = s.th + (s.u.has('thorn') ? s.arm : 0);
            if (back) this.later.push([0, () => this.bite(f, back)]);
            if (this.rk('cinder')) { if (f.burn <= 0) this.say('catch', { x: f.x, z: f.z, fx: p.x, fz: p.z }); this.light(f); }
        }
        if (o.push && p.giant <= 0) this.push(p, sin(a) * o.push, cos(a) * o.push);
        if (p.hp <= 0) {
            if (this.rk('phoenix') && !this.risen) { this.risen = true; p.hp = round(s.hp / 2); p.safe = 2; this.say('phoenix', { x: p.x, z: p.z }); this.later.push([0, () => this.around(p.x, p.z, 4.6, 3, { burn: 1, knock: 3 })]); return true; }
            p.hp = 0;
            this.set('dead', 1);
            this.over = 'lose';
            this.say('lose');
        }
        return true;
    }
    around(x, z, r, mul, o) { let n = 0; for (const f of this.foes) if (f.hp > 0 && hypot(f.x - x, f.z - z) < r + f.r) { this.hitFoe(f, mul, { a: atan2(f.x - x, f.z - z), ...o }); n++; } this.smash(x, z, r); return n; }
    smash(x, z, r) {
        for (const q of this.F.props) if (q.hp && !q.gone && hypot(q.x - x, q.z - z) < r + q.r) {
            if (q.k === 'seal') { if ((q.hitAt || -9) > this.t - .3) continue; q.hitAt = this.t; if (--q.hp > 0) { this.say('chip', { p: q, x: q.x, z: q.z }); continue; } q.gone = true; this.sealed(q); continue; }
            q.gone = true;
            this.say('urn', { p: q });
            if (this.r() < .4) this.toss(q.x, q.z, { gold: round(5 + this.r() * 8) }); else if (this.r() < .08) this.toss(q.x, q.z, { pot: 1 });
        }
    }
    /* 봉인석이 깨짐: 해골이 일어나고, 셋째면 문이 열림 */
    sealed(q) {
        this.seals++;
        this.say('seal', { p: q, x: q.x, z: q.z, n: this.seals });
        if (this.seals < 3) this.later.push([.5, () => this.call({ x: q.x, z: q.z, room: 0 }, 3)]);
        else { this.goal = max(this.goal, 2); this.open = true; this.flowAt = -1; this.later.push([.9, () => this.say('gate')]); }
    }

    /* ───────── 시간이 흐름 ───────── */
    step(dt) {
        this.t += dt;
        const p = this.p, s = this.s;
        if (this.town) { p.t += dt; p.hp = this.s.hp; p.mp = this.s.mp; this.act(dt); this.meet(); return; }
        this.route();
        for (const l of this.later.splice(0)) { if ((l[0] -= dt) <= 0) l[1](); else this.later.push(l); }
        for (let i = 0; i < 3; i++) p.cd[i] = max(0, p.cd[i] - dt);
        if (p.rolls < this.rollMost && (p.roll -= dt) <= 0) { p.rolls++; p.roll = p.rolls < this.rollMost ? 1.15 : 0; }
        for (const k of ['safe', 'potCd', 'giant', 'rich', 'dark']) p[k] = max(0, p[k] - dt);
        p.hurt = max(0, p.hurt - dt * 4);
        if ((p.clawT -= dt) <= 0) p.claw = 0;
        if (p.st !== 'dead') { p.hp = min(s.hp, p.hp + s.hpr * dt); p.mp = min(s.mp, p.mp + s.mpr * dt); this.act(dt); }
        this.things(dt);
        for (const f of this.foes) this.foe(f, dt);
        this.apart();
        this.loose(dt);
        this.pickup(dt);
        this.explore();
        if (s.u.has('knell') && p.st !== 'dead' && this.foes.some(f => f.hp > 0 && f.st !== 'sleep' && hypot(f.x - p.x, f.z - p.z) < 6) && (this.knell -= dt) <= 0) { this.knell = 12; this.say('bell', { x: p.x, z: p.z, r: 5 }); this.around(p.x, p.z, 5, 2.4, { stun: .5, knock: 1.4 }); }
        if (this.exitAt && !this.over) { const near = hypot(p.x - this.exitAt.x, p.z - this.exitAt.z); if (near > 3.4) this.away = true; if (near < 1.25 && this.away) { this.away = false; this.say('exit'); } }
    }
    /* 관과 벽 사이 같은 틈으로 밀려 들어가, 걸으려 해도 제자리면 마지막으로 멀쩡했던 자리로. 부순 봉인이 있던 자리는 멀쩡함 */
    loose(dt) {
        const p = this.p, F = this.F;
        if (F.on(p.x, p.z) || F.props.some(q => q.gone && hypot(q.x - p.x, q.z - p.z) < q.r + .6)) { p.gx = p.x; p.gz = p.z; p.lost = 0; return; }
        if (!p.lost || hypot(p.x - p.wx, p.z - p.wz) > .4) { p.wx = p.x; p.wz = p.z; p.lost = 1e-6; }
        if (p.st === 'run' && (p.lost += dt) > .6) { this.jump = hypot(p.x - p.gx, p.z - p.gz); p.x = p.gx ?? F.start[0] + 1; p.z = p.gz ?? F.start[1] + 1; p.lost = 0; this.freed = (this.freed || 0) + 1; }
    }
    /* 마을에서 곁에 있는 사람이나 물건 */
    meet() {
        const p = this.p;
        let best = null;
        for (const q of this.F.people) { const d = min(hypot(q.at[0] - p.x, q.at[1] - p.z), hypot(q.x - p.x, q.z - p.z) - .5); if (d < 1.5 && (!best || d < best[0])) best = [d, q]; }
        this.who = best && best[1];
    }
    act(dt) {
        const p = this.p, s = this.s, I = this.in, len = hypot(I.x, I.z), town = this.town;
        if (!town) p.t += dt;
        let mv = 0;
        const spin = a => { p.a += turn(p.a, a) * min(1, dt * 14); };
        if (p.st === 'idle' || p.st === 'run') {
            let go = false;
            if (I.atk && !town) {
                const n = this.nearest(len > .2 ? s.reach + .3 : 6.5), urn = !n && this.F.props.find(q => q.hp && !q.gone && hypot(q.x - p.x, q.z - p.z) < s.reach + (q.k === 'seal' ? .3 : 0));
                if (n && n.d <= s.reach - .25 || urn || !n) {
                    if (n) p.a = atan2(n.f.x - p.x, n.f.z - p.z); else if (urn) p.a = atan2(urn.x - p.x, urn.z - p.z); else if (len > .2) p.a = atan2(I.x, I.z);
                    this.set('cut', .56 / (s.as * (s.u.has('claw') ? 1 + p.claw * .03 : 1)));
                    p.flip = !p.flip;
                    this.say('swing', { dark: p.dark > 0 });
                } else if (len <= .2) { const d = this.clear(p.x, p.z, n.f.x, n.f.z) ? [n.f.x - p.x, n.f.z - p.z] : null; if (d) { const q = hypot(...d); spin(atan2(...d)); this.push(p, d[0] / q * s.ms * dt, d[1] / q * s.ms * dt); go = true; } }
            }
            if (p.st !== 'cut') { if (len > .12) { spin(atan2(I.x, I.z)); this.push(p, I.x / max(1, len) * s.ms * dt, I.z / max(1, len) * s.ms * dt); go = true; } p.st = go ? 'run' : 'idle'; }
            return;
        }
        if (p.st === 'cut') {
            mv = .3;
            if (!p.done && p.t >= p.dur * .42) {
                p.done = 1;
                let n = 0;
                const wide = s.kind === 'axe' ? 1.45 : 1.15, dark = p.dark > 0 ? 1.5 + .5 * this.rk('shadow') : 1;
                for (const f of this.foes) if (f.hp > 0) { const d = hypot(f.x - p.x, f.z - p.z) - f.r; if (d < s.reach && (d < .5 || abs(turn(p.a, atan2(f.x - p.x, f.z - p.z))) < wide)) { this.hitFoe(f, dark, { stun: s.kind === 'hammer' && random() < .25 ? .7 : 0, slow: s.u.has('frost') ? 2 : 0, burn: s.u.has('forge') && random() < .25 }); n++; } }
                for (const q of this.F.props) if (q.hp && !q.gone && hypot(q.x - p.x, q.z - p.z) < s.reach + (q.k === 'seal' ? .4 : 0) && abs(turn(p.a, atan2(q.x - p.x, q.z - p.z))) < 1.3) this.smash(q.x, q.z, .1);
                if (n) {
                    p.mp = min(s.mp, p.mp + 4 + n);
                    p.dark = 0;
                    if (s.u.has('claw')) { p.claw = min(10, p.claw + 1); p.clawT = 3; }
                    if (s.u.has('mace') && ++p.hits % 4 === 0) { this.say('dawn', { x: p.x, z: p.z }); this.around(p.x, p.z, 3.2, 1.1, { knock: 1.2 }); }
                }
            }
        } else if (p.st === 'spin') {
            mv = .85;
            const every = .2, r = this.rk('spin'), pull = [0, 3, 4.6, 6.4][this.rk('pull')], reach = (s.reach + .15) * (s.u.has('scythe') ? 1.38 : 1), mul = POW.spin(r) * s.sk[0] * (1 + .08 * this.rk('pull'));
            p.wide = reach;
            if (pull) for (const f of this.foes) if (f.hp > 0 && !f.big && f.st !== 'sleep') { const dx = p.x - f.x, dz = p.z - f.z, d = hypot(dx, dz); if (d < 5.4 && d > f.r + 1) { const v = pull * (f.elite ? .4 : 1) * dt / d; this.push(f, dx * v, dz * v); } }
            while (p.done * every < p.t && p.t < p.dur) { p.done++; const hit = this.around(p.x, p.z, reach, mul, { knock: pull ? .1 : .5 }); if (hit) p.mp = min(s.mp, p.mp + .6 * hit); if (s.u.has('ember')) this.fires.push({ k: 'fire', x: p.x, z: p.z, r: 1.3, t: 0, dur: 2.6, tick: 0, mul: .3 }); }
            if (p.t >= p.dur && this.rk('storm')) { this.storms.push({ x: p.x, z: p.z, t: 0, dur: 4, tick: 0, r: reach * .8, mul: mul * .6 }); this.say('storm', { x: p.x, z: p.z }); }
        } else if (p.st === 'wave') {
            mv = .15;
            if (!p.done && p.t >= p.dur * .45) {
                p.done = 1;
                const r = this.rk('wave'), t = this.rk('tri'), m = POW.wave(r) * s.sk[1] * (t ? .45 + .15 * t : 1);
                for (const o of t ? [-.3, 0, .3] : [0]) this.shots.push({ k: 'wave', mine: 1, x: p.x + sin(p.a + o) * .8, z: p.z + cos(p.a + o) * .8, a: p.a + o, sp: 15, r: .95, t: 0, life: .78, mul: m, hit: new Set(), burn: r >= 2, back: s.u.has('eye') });
                this.say('wave');
            }
        } else if (p.st === 'leap') {
            p.safe = max(p.safe, .1);
            this.push(p, sin(p.a) * p.leap * dt, cos(p.a) * p.leap * dt);
            if (p.t >= p.dur) { this.slam(); this.set('land', .34); }
            return;
        } else if (p.st === 'roll') {
            const v = 9.6 * (1 - p.t / p.dur * .45);
            this.push(p, sin(p.a) * v * dt, cos(p.a) * v * dt);
            if (s.u.has('crow')) for (const f of this.foes) if (f.hp > 0 && !p.cut.has(f.id) && hypot(f.x - p.x, f.z - p.z) < 1.3 + f.r) { p.cut.add(f.id); this.hitFoe(f, 1.3, { knock: 1 }); }
            if (p.t >= p.dur && this.rk('shadow')) p.dark = 2;
            if (town && p.t >= p.dur) { p.rolls = 1; p.roll = 0; }
        }
        if (mv && len > .12) { this.push(p, I.x / max(1, len) * s.ms * mv * dt, I.z / max(1, len) * s.ms * mv * dt); if (p.st === 'spin') p.a = atan2(I.x, I.z); }
        if (p.t >= p.dur) this.set(len > .12 ? 'run' : 'idle', 1);
    }
    slam() {
        const p = this.p, s = this.s, x = p.x, z = p.z, q = this.rk('quake'), w = this.rk('shout');
        this.say('slam', { x, z });
        this.around(x, z, 3.1, POW.leap(this.rk('leap')) * s.sk[2], { stun: 1.1, knock: 2.4 });
        if (q) this.fires.push({ k: 'crack', x, z, r: 3, t: 0, dur: 2 + .5 * q, tick: .2, mul: .2 + .1 * q });
        if (w) { this.say('shout', { x, z }); for (const f of this.foes) if (f.hp > 0 && f.st !== 'sleep' && hypot(f.x - x, f.z - z) < 5.5 + f.r) { f.weak = 5; f.weakBy = .08 + .07 * w; } }
        if (s.u.has('bell')) this.later.push([.55, () => { this.say('bell', { x, z, r: 4.3 }); this.around(x, z, 4, 1.5 * s.sk[2], { stun: .6, knock: 1 }); }]);
    }
    things(dt) {
        const p = this.p;
        for (const q of this.shots) {
            q.t += dt; q.x += sin(q.a) * q.sp * dt; q.z += cos(q.a) * q.sp * dt;
            if (q.t > q.life || this.block(q.x, q.z)) {
                if (q.back) { q.back = false; q.a += PI; q.t = 0; q.x += sin(q.a) * .8; q.z += cos(q.a) * .8; q.life = .9; q.hit.clear(); continue; }
                q.end = true;
                if (q.k !== 'wave') this.say('fizz', { x: q.x, z: q.z, k: q.k });
                continue;
            }
            if (q.k === 'wave') { for (const f of this.foes) if (f.hp > 0 && !q.hit.has(f.id) && hypot(f.x - q.x, f.z - q.z) < q.r + f.r) { q.hit.add(f.id); this.hitFoe(f, q.mul, { a: q.a, knock: 1.2, burn: q.burn }); } this.smash(q.x, q.z, .6); }
            else if (q.mine) { const f = this.foes.find(f => f.hp > 0 && hypot(f.x - q.x, f.z - q.z) < q.r + f.r); if (f) { this.hitFoe(f, 1.4, { a: q.a, knock: 1 }); q.end = true; } }
            else if (hypot(p.x - q.x, p.z - q.z) < q.r + p.r && p.safe <= 0 && p.st !== 'dead') {
                if (this.s.u.has('mirror') && random() < .5) { q.mine = 1; q.a += PI; q.t = 0; q.sp *= 1.3; this.say('ting', { x: q.x, z: q.z }); continue; }
                this.hurt(q.dmg, q.a);
                q.end = true;
                this.say('fizz', { x: q.x, z: q.z, k: q.k });
            }
        }
        this.shots = this.shots.filter(q => !q.end);
        for (const q of this.fires) { q.t += dt; if ((q.tick -= dt) <= 0) { q.tick = .5; for (const f of this.foes) if (f.hp > 0 && hypot(f.x - q.x, f.z - q.z) < q.r + f.r * .5) this.hitFoe(f, q.mul, { soft: 1, knock: 0, slow: q.k === 'crack' ? .7 : 0 }); } }
        this.fires = this.fires.filter(q => q.t < q.dur);
        for (const q of this.blaze) { q.t += dt; if (q.t > .4 && (q.tick -= dt) <= 0 && hypot(p.x - q.x, p.z - q.z) < q.r + .2) { q.tick = .6; this.hurt(q.dmg, 0); } }
        this.blaze = this.blaze.filter(q => q.t < q.dur);
        // 칼날 폭풍: 가까운 적을 쫓아다님
        for (const q of this.storms) {
            q.t += dt;
            let best = null;
            for (const f of this.foes) if (f.hp > 0 && f.st !== 'sleep') { const d = hypot(f.x - q.x, f.z - q.z); if (d < 9 && (!best || d < best[0])) best = [d, f]; }
            if (best && best[0] > .4) { const d = best[0], x = q.x + (best[1].x - q.x) / d * 3.4 * dt, z = q.z + (best[1].z - q.z) / d * 3.4 * dt; if (!this.block(x, z)) { q.x = x; q.z = z; } }
            if ((q.tick -= dt) <= 0) { q.tick = .3; this.around(q.x, q.z, q.r, q.mul, { knock: .1 }); }
        }
        this.storms = this.storms.filter(q => q.t < q.dur);
        this.marks = this.marks.filter(m => (m.t += dt) < m.dur);
    }
    wake(f) {
        if (f.st !== 'sleep') return;
        f.st = 'chase'; f.t = 0; f.wait = .1 + random() * .3;
        if (f.big) { this.say('boss', { n: f.n, k: f.k }); this.goal = max(this.goal, 2); }
        for (const g of this.foes) if (g.st === 'sleep' && g.room === f.room && hypot(g.x - f.x, g.z - f.z) < 7) { g.st = 'chase'; g.wait = .15 + random() * .6; }
        this.say('wake', { k: f.k, elite: f.elite, n: f.n });
    }
    foe(f, dt) {
        if (f.st === 'dead') { f.t += dt; f.kx *= .9; f.kz *= .9; return; }
        const p = this.p, K = FOES[f.k], dx = p.x - f.x, dz = p.z - f.z, d = hypot(dx, dz), a = atan2(dx, dz), slow = f.slow > 0 ? .5 : 1;
        f.flash = max(0, f.flash - dt * 6); f.t += dt; f.v = 0; f.slow = max(0, f.slow - dt); f.weak = max(0, f.weak - dt); f.ice = max(0, (f.ice || 0) - dt);
        if (abs(f.kx) + abs(f.kz) > .05) { this.push(f, f.kx * dt, f.kz * dt); const q = Math.exp(-9 * dt); f.kx *= q; f.kz *= q; }
        if (f.burn > -1) { f.burn -= dt; if (f.burn > 0 && (f.bt = (f.bt || 0) - dt) <= 0) { f.bt = .5; const n = max(1, round(f.burnBy)); f.hp -= n; this.say('burn', { x: f.x, z: f.z, y: K.h * f.size, n, k: f.k }); if (f.hp <= 0) return this.kill(f, f.a + PI); } }
        if (f.st === 'sleep') { if (p.st !== 'dead' && d < (f.big ? 10 : 9.5) && this.clear(f.x, f.z, p.x, p.z)) this.wake(f); return; }
        if (f.st === 'rise') { if (f.t > .9) { f.st = 'chase'; f.wait = .1; f.stun = 0; } return; }
        if (f.stun > 0) { f.stun -= dt; return; }
        if (p.st === 'dead') { f.st = 'idle'; return; }
        if (f.mods.includes('fire') && (f.trail = (f.trail || 0) - dt) <= 0) { f.trail = .55; this.blaze.push({ x: f.x, z: f.z, r: .9, t: 0, dur: 3, tick: 0, dmg: f.dmg * .4 }); }
        if (f.st === 'wind') { if (f.act !== 'dash' || f.t < f.dur * .6) f.a += turn(f.a, a) * min(1, dt * (f.big ? 1.6 : 5) * (f.t < f.dur * .6 ? 1 : .15)); if (f.t >= f.dur) { f.st = 'hit'; f.t = 0; this.strike(f, d); } return; }
        if (f.st === 'hit') {
            if (f.act === 'dash') { const q = this.push(f, sin(f.a) * 13 * dt, cos(f.a) * 13 * dt); if (!f.got && hypot(p.x - f.x, p.z - f.z) < f.r + 1) f.got = this.hurt(f.dmg * 1.1, f.a, { push: 1.6, from: f }); if (f.t > .62 || q && f.t > .15) { f.st = 'rest'; f.t = 0; f.dur = 1; if (q) this.say('crash', { x: f.x, z: f.z }); } }
            else if (f.t > .3) { f.st = 'rest'; f.t = 0; f.dur = K.rest * (.8 + random() * .5) * (f.mods.includes('fast') ? .7 : 1); }
            return;
        }
        if (f.st === 'rest') { f.a += turn(f.a, a) * min(1, dt * 3); if (f.t > f.dur) f.st = 'chase'; else if (f.k !== 'ghoul' || f.big) return; }
        if ((f.wait -= dt) > 0) return;
        const see = d < 14 && this.clear(f.x, f.z, p.x, p.z), gap = d - f.r - p.r;
        if (f.big) return this.bossDo(f, dt, d, a, see, slow);
        let go = null;
        const far = f.k === 'cult' || f.k === 'arch';
        if (far) {
            if (see && d < K.reach && d > 2 && f.st === 'chase') { f.st = 'wind'; f.t = 0; f.dur = K.wind * (f.mods.includes('fast') ? .75 : 1); f.act = f.k === 'arch' ? 'shoot' : 'cast'; f.a = a; this.say(f.k === 'arch' ? 'draw' : 'chant', { x: f.x, z: f.z }); return; }
            if (see && d < 4.2) go = [-dx, -dz]; else if (!see || d > K.reach - 1) go = see ? [dx, dz] : this.downhill(f);
        } else {
            if (gap < K.reach - 1 && f.st === 'chase') { f.st = 'wind'; f.t = 0; f.dur = K.wind * (f.elite ? 1.15 : 1) * (f.mods.includes('fast') ? .75 : 1); f.act = 'slash'; f.a = a; return; }
            go = f.st === 'rest' ? [dz * f.side - dx * .4, -dx * f.side - dz * .4] : see ? [dx, dz] : this.downhill(f);
        }
        if (go) { const q = hypot(...go) || 1, v = f.sp * slow * (f.st === 'rest' ? .6 : 1); f.a += turn(f.a, atan2(...go)) * min(1, dt * 9); this.push(f, go[0] / q * v * dt, go[1] / q * v * dt); f.v = v; }
        else f.a += turn(f.a, a) * min(1, dt * 6);
        if (f.elite === 'key' && !f.call && f.hp < f.max * .55) { f.call = 1; this.call(f, 3); }
    }
    strike(f, d) {
        const p = this.p, K = FOES[f.k], a = atan2(p.x - f.x, p.z - f.z), shot = (o, x) => this.shots.push({ k: 'bolt', x: f.x + sin(f.a + o) * .6, z: f.z + cos(f.a + o) * .6, a: f.a + o, sp: 7.6, r: .3, t: 0, life: 2.4, dmg: f.dmg, ...x });
        if (f.act === 'cast') { for (const o of f.elite ? [-.28, 0, .28] : [0]) shot(o, f.big ? { sp: 8.6 } : {}); this.say('bolt', { x: f.x, z: f.z }); return; }
        if (f.act === 'shoot') { for (const o of f.elite ? [-.16, 0, .16] : [0]) shot(o, { k: 'arrow', sp: 13.5, r: .22, life: 1.1 }); this.say('arrow', { x: f.x, z: f.z }); return; }
        if (f.act === 'slash') { this.say('claw', { k: f.k, x: f.x, z: f.z }); if (d < K.reach * (f.elite ? 1.2 : 1) * (K.size || 1) + .55 && abs(turn(f.a, a)) < 1.1) this.hurt(f.dmg, f.a, { from: f }); return; }
        const small = f.k !== 'boss';
        if (f.act === 'cleave') { const R = small ? 3.6 : 4.6; this.say('crash', { x: f.x + sin(f.a) * R * .5, z: f.z + cos(f.a) * R * .5 }); if (d < R && abs(turn(f.a, a)) < 1.05) this.hurt(f.dmg * 1.15, f.a, { push: 1.2, from: f }); }
        if (f.act === 'quake') { this.say('quake', { x: f.x, z: f.z }); if (d < 3.6 + p.r) this.hurt(f.dmg * 1.3, a, { push: 1.8, from: f }); const n = f.hp < f.max * .5 ? 14 : 10; for (let i = 0; i < n; i++) shot(i / n * TAU, { x: f.x + sin(i / n * TAU + f.a) * 1.6, z: f.z + cos(i / n * TAU + f.a) * 1.6, sp: 5.4, r: .32, life: 2.6, dmg: f.dmg * .45 }); }
        if (f.act === 'nova') { this.say('bolt', { x: f.x, z: f.z }); this.say('quake', { x: f.x, z: f.z, soft: 1 }); const n = f.hp < f.max * .5 ? 16 : 11; for (let i = 0; i < n; i++) shot(i / n * TAU, { sp: 4.6, r: .32, life: 3, dmg: f.dmg * .7 }); }
        if (f.act === 'dash') { f.got = false; this.say('dash', { x: f.x, z: f.z }); }
    }
    call(f, n) {
        const K = FOES.skel;
        this.say('call', { x: f.x, z: f.z, k: f.k });
        for (let i = 0; i < n; i++) {
            const a = i / n * TAU + random(), e = { x: f.x + sin(a) * 2.6, z: f.z + cos(a) * 2.6, r: .5 };
            if (this.block(e.x, e.z)) { e.x = f.x + sin(a) * .8; e.z = f.z + cos(a) * .8; }
            this.fit(e);
            const q = this.made({ k: 'skel', x: e.x, z: e.z, room: f.room, hard: .3 }, this.foes.length, 1 + TUNE.up * (this.depth - 1), 1 + TUNE.hit * (this.depth - 1));
            Object.assign(q, { lx: e.x, lz: e.z, st: 'rise', wait: .9, stun: 0, xp: 3 });
            this.foes.push(q);
            this.say('rise', { x: e.x, z: e.z });
        }
        this.total = this.foes.length;
    }
    /* 대장과 계단지기: 예고를 보이고 큰 동작을 함 */
    bossDo(f, dt, d, a, see, slow) {
        if (f.st !== 'chase') return;
        const boss = f.k === 'boss', low = f.hp < f.max * .5, fast = low ? .8 : 1, go = (act, dur, mark) => { f.st = 'wind'; f.t = 0; f.dur = dur * fast; f.act = act; f.a = act === 'quake' || act === 'nova' ? f.a : a; if (mark) this.marks.push({ f, t: 0, dur: f.dur, x: f.x, z: f.z, a: f.a, ...mark }); this.say('wind', { act }); };
        if (f.call < 2 && f.hp < f.max * (f.call ? .33 : .66)) { f.call++; f.wait = 1.1; this.say('roar', { x: f.x, z: f.z }); this.call(f, 3 + (this.depth > 2)); return; }
        f.next -= dt;
        const n = f.turnNo || 0;
        if (f.k === 'cult') {
            if (see && d < 10 && f.next <= 0) { f.turnNo = n + 1; f.next = low ? 1.2 : 1.7; return n % 3 === 2 ? go('nova', 1, { k: 'ring', r: 2.2 }) : go('cast', .62); }
        } else {
            if (see && d < (boss ? 4.3 : 3.2)) { f.turnNo = n + 1; if (boss && n % 3 === 2) return go('quake', 1.05, { k: 'ring', r: 3.6 }); return go('cleave', boss ? .82 : .66, { k: 'fan', r: boss ? 4.6 : 3.6, w: 1.05 }); }
            if (see && d > 5 && f.next <= 0) { f.next = low ? 3.4 : 5.2; return go('dash', .8, { k: 'line', r: 8.4, w: boss ? 1.25 : .9 }); }
        }
        const near = f.k === 'cult' && see && d < 5, q = near ? [-sin(a), -cos(a)] : f.k === 'cult' && see && d < 7.5 ? [cos(a) * f.side, -sin(a) * f.side] : see ? [sin(a), cos(a)] : this.downhill(f);
        if (q) { const l = hypot(...q) || 1, v = f.sp * slow * (low ? 1.2 : 1) * (boss ? 1 : .85); f.a += turn(f.a, near ? a : atan2(...q)) * min(1, dt * 4); if (this.push(f, q[0] / l * v * dt, q[1] / l * v * dt) && f.k === 'cult' && random() < dt * 3) f.side *= -1; f.v = v; }
    }
    apart() {
        const p = this.p, L = this.foes.filter(f => f.hp > 0 && f.st !== 'sleep');
        for (let i = 0; i < L.length; i++) {
            const a = L[i];
            for (let j = i + 1; j < L.length; j++) { const b = L[j], dx = b.x - a.x, dz = b.z - a.z, m = (a.r + b.r) * .92, d = hypot(dx, dz); if (d < m && d > 1e-4) { const q = (m - d) / d / 2, wa = a.big ? 0 : b.big ? 2 : 1, wb = 2 - wa; this.push(a, -dx * q * wa, -dz * q * wa); this.push(b, dx * q * wb, dz * q * wb); } }
            if (p.st !== 'roll' && p.st !== 'leap') { const dx = p.x - a.x, dz = p.z - a.z, m = a.r + p.r * .8, d = hypot(dx, dz); if (d < m && d > 1e-4) { const q = (m - d) / d; this.push(p, dx * q * (a.big ? 1 : .35), dz * q * (a.big ? 1 : .35)); if (!a.big) this.push(a, -dx * q * .65, -dz * q * .65); } }
        }
    }
    pickup(dt) {
        const p = this.p, h = this.h, F = this.F;
        if (p.st === 'dead') return;
        for (const l of this.loot) {
            l.t += dt;
            if (l.t < .55) { const q = l.t / .55; l.x = l.fx + (l.tx - l.fx) * q; l.z = l.fz + (l.tz - l.fz) * q; l.y = sin(q * PI) * 1.3; continue; }
            l.y = 0;
            const d = hypot(l.x - p.x, l.z - p.z);
            if (l.gold || l.pot || l.key) {
                if (l.t > .7 && d < 3.2) { const v = min(1, dt * (11 - d * 2)); l.x += (p.x - l.x) * v; l.z += (p.z - l.z) * v; }
                if (d < .8) { if (l.pot && p.pot > this.most) continue; l.end = true; if (l.gold) { h.gold += l.gold; if (this.s.u.has('greed')) p.rich = 4; this.say('gold', { n: l.gold }); } if (l.pot) { p.pot++; this.say('pot'); } if (l.key) { this.key = true; this.goal = max(1, this.goal); this.say('key'); } }
                continue;
            }
            if (d < 1.05 && l.t > .8) { if (h.bag.length < BAG) { l.end = true; h.bag.push(l.it); this.found.push(l.it); this.say('take', { it: l.it }); } else if (!l.full) { l.full = true; this.say('full'); } } else if (d > 2) l.full = false;
        }
        this.loot = this.loot.filter(l => !l.end);
        for (const q of F.props) {
            if (q.used || q.k !== 'chest' && q.k !== 'altar') continue;
            const near = hypot(q.x - p.x, q.z - p.z);
            if (q.k === 'chest' && near < 2.1 && !this.foes.some(f => f.elite === 'guard' && f.hp > 0)) {
                q.used = true;
                this.say('chest', { p: q });
                const lv = this.lvl, R = this.r;
                this.later.push([.5, () => { this.toss(q.x, q.z, { it: makeItem(R, lv, { rar: 2 }) }); this.toss(q.x, q.z, { it: makeItem(R, lv, { rar: R() < .28 ? 3 : 2 }) }); this.toss(q.x, q.z, { it: makeItem(R, lv, { rar: 1 }) }); for (let i = 0; i < 5; i++) this.toss(q.x, q.z, { gold: 14 + (R() * 12 | 0) }); }]);
            }
            if (q.k === 'altar' && near < 2.3 && (p.hp < this.s.hp * .7 || p.pot < 2)) { q.used = true; p.hp = this.s.hp; p.mp = this.s.mp; p.pot = max(p.pot, this.most); this.say('altar', { p: q }); }
        }
        if (this.open) return;
        const gate = r => F.gate.some(([x, y]) => hypot((x + .5) * CELL - p.x, (y + .5) * CELL - p.z) < r);
        if (this.key && gate(3)) { this.open = true; this.flowAt = -1; this.goal = max(2, this.goal); this.say('gate'); }
        else if (!this.key && (this.nag = (this.nag || 0) - dt) <= 0 && gate(2.6)) { this.nag = 6; this.say('locked'); }
    }
    explore() {
        const F = this.F, p = this.p, x = p.x / CELL | 0, y = p.z / CELL | 0, c = y * F.W + x;
        if (c === this.exAt) return;
        this.exAt = c;
        for (let b = -6; b <= 6; b++) for (let a = -6; a <= 6; a++) { const u = x + a, v = y + b; if (u < 0 || v < 0 || u >= F.W || v >= F.H || a * a + b * b > 40 || this.seen[v * F.W + u]) continue; if (F.g[v * F.W + u] && this.clear(p.x, p.z, (u + .5) * CELL, (v + .5) * CELL)) this.seen[v * F.W + u] = 1; }
    }

    /* ───────── 장비 ───────── */
    sell(it) { const n = this.town ? priceOf(it) : breakOf(it); this.h.gold += n; this.h.bag = this.h.bag.filter(q => q !== it); return n; }
    wear(it) { const h = this.h, i = h.bag.indexOf(it), old = h.gear[it.slot]; if (i < 0) return; if (old) h.bag[i] = old; else h.bag.splice(i, 1); h.gear[it.slot] = it; this.stat(); }
}
export { pick };
