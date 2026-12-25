// 납골당 시안의 싸움: 주인공·괴물·날아가는 것·떨어진 것. 화면을 모르고, 일어난 일은 ev에 쌓아 화면과 소리가 가져감
import { CELL, SKILLS, makeFloor, makeItem, statsOf, startGear, xpNeed, rng, priceOf, clamp, pick } from './rules.js';
const { PI, hypot, atan2, sin, cos, abs, max, min, round, random } = Math, TAU = PI * 2;
const turn = (a, b) => { const d = (b - a) % TAU; return d > PI ? d - TAU : d < -PI ? d + TAU : d; };
// 괴물: 생명력, 피해, 빠르기, 몸 굵기, 닿는 거리, 힘 모으는 시간, 때린 뒤 쉬는 시간, 경험치
// 괴물 세기: near는 첫 방에서 가장 가까운 방, far는 가장 먼 방에서 곱하는 값
export const TUNE = { hp: 2.4, dmg: 2, boss: 1.25, near: .62, far: 1.12 };
export const FOES = {
  skel: { n: '해골 병사', hp: 36, dmg: 8, sp: 2.7, r: .5, reach: 1.7, wind: .5, rest: .75, xp: 9, h: 1.75 },
  ghoul: { n: '구울', hp: 27, dmg: 7, sp: 4.3, r: .5, reach: 1.6, wind: .34, rest: .55, xp: 8, h: 1.6 },
  cult: { n: '이단 사제', hp: 26, dmg: 10, sp: 2.5, r: .45, reach: 8, wind: .7, rest: 1.5, xp: 11, h: 1.8 },
  boss: { n: '뿔 달린 도살자', hp: 980, dmg: 24, sp: 3.1, r: 1.15, reach: 3.3, wind: .85, rest: .8, xp: 160, h: 3.6 },
};
const ELITE = { key: ['종지기 그렘', 7, 1.35], guard: ['상자지기', 5.5, 1.3] };
export const freshHero = () => ({ lv: 1, xp: 0, sp: 0, rank: [1, 1, 1, 0, 0], gold: 0, gear: startGear(), bag: [], depth: 1 });
export const BAG = 18;

export class Sim {
  constructor(h, seed = random() * 1e9 | 0, map = null) {
    this.h = h; this.depth = h.depth; this.F = map || makeFloor(seed, h.depth); this.r = rng(seed ^ 0x51ed); this.ev = []; this.t = 0; this.kills = 0; this.found = []; this.over = null; this.key = false; this.open = false; this.goal = 0;
    this.shots = []; this.fires = []; this.loot = []; this.marks = []; this.later = [];
    this.in = { x: 0, z: 0, atk: false }; this.flow = new Int16Array(this.F.W * this.F.H); this.flowAt = -1; this.seen = new Uint8Array(this.F.W * this.F.H);
    const [x, z] = this.F.start; this.p = { x: x + 1, z: z + 1, a: PI * 1.25, st: 'idle', t: 0, dur: 1, cd: [0, 0, 0], roll: 0, safe: 0, pot: 3, potCd: 0, sip: 0, hurt: 0, claw: 0, clawT: 0, r: .45, vx: 0, vz: 0, was: 9 };
    this.stat(); this.p.hp = this.s.hp; this.p.mp = this.s.mp;
    const up = 1 + .38 * (this.depth - 1), hit = 1 + .24 * (this.depth - 1);
    this.foes = this.F.foes.map((f, i) => {
      const k = FOES[f.k], e = f.elite && ELITE[f.elite], way = f.k === 'boss' ? 1 : TUNE.near + (TUNE.far - TUNE.near) * (f.hard ?? 1), q = { id: i, k: f.k, x: f.x, z: f.z, a: random() * TAU, st: 'sleep', t: 0, r: k.r * (e ? 1.25 : 1), size: e ? e[2] : .94 + random() * .12, elite: f.elite || '', n: e ? e[0] : k.n, room: f.room, sp: k.sp * (.92 + random() * .16), wait: random() * .4, stun: 0, burn: 0, kx: 0, kz: 0, flash: 0, side: random() < .5 ? 1 : -1, act: '', hx: f.x, hz: f.z };
      q.max = q.hp = round(k.hp * up * way * TUNE.hp * (e ? e[1] : f.k === 'boss' ? TUNE.boss : 1)); q.dmg = k.dmg * hit * way * TUNE.dmg * (e ? 1.45 : 1); q.xp = k.xp * (1 + .3 * (this.depth - 1)) * (e ? 5 : 1); return q;
    });
    this.boss = this.foes.find(f => f.k === 'boss'); this.boss.next = 0; this.boss.call = 0; this.total = this.foes.length;
  }
  stat() { const old = this.s; this.s = statsOf(this.h); if (old && this.p) { this.p.hp = min(this.s.hp, this.p.hp + max(0, this.s.hp - old.hp)); this.p.mp = min(this.s.mp, this.p.mp); } }
  say(e, o) { this.ev.push({ e, ...o }); }
  // ── 길과 부딪힘 ──
  solid(x, y) { const F = this.F; if (x < 0 || y < 0 || x >= F.W || y >= F.H || !F.g[y * F.W + x]) return true; return !this.open && F.gate.some(g => g[0] === x && g[1] === y); }
  block(x, z) { return this.solid(x / CELL | 0, z / CELL | 0); }
  clear(x0, z0, x1, z1) { const d = hypot(x1 - x0, z1 - z0), n = Math.ceil(d / .5); for (let i = 1; i < n; i++) if (this.block(x0 + (x1 - x0) * i / n, z0 + (z1 - z0) * i / n)) return false; return true; }
  push(o, dx, dz) {
    const d = hypot(dx, dz), n = max(1, Math.ceil(d / .3)); let bump = false;
    for (let i = 0; i < n; i++) { o.x += dx / n; o.z += dz / n; if (this.fit(o)) bump = true; }
    return bump;
  }
  fit(o) {
    const r = min(o.r, .8), cx = o.x / CELL | 0, cz = o.z / CELL | 0; let hit = false;
    for (let y = cz - 1; y <= cz + 1; y++) for (let x = cx - 1; x <= cx + 1; x++) if (this.solid(x, y)) {
      const px = clamp(o.x, x * CELL, (x + 1) * CELL), pz = clamp(o.z, y * CELL, (y + 1) * CELL); let dx = o.x - px, dz = o.z - pz, d = hypot(dx, dz);
      if (d >= r) continue; hit = true;
      if (d > 1e-5) { o.x += dx / d * (r - d); o.z += dz / d * (r - d); } else { o.x = o.lx ?? o.x; o.z = o.lz ?? o.z; }
    }
    for (const p of this.F.props) if (!p.flat && !p.gone) { const dx = o.x - p.x, dz = o.z - p.z, m = p.r + r * .8, d = hypot(dx, dz); if (d < m && d > 1e-5) { o.x += dx / d * (m - d); o.z += dz / d * (m - d); hit = true; } }
    if (!this.block(o.x, o.z)) { o.lx = o.x; o.lz = o.z; }
    return hit;
  }
  route() {
    const F = this.F, c = (this.p.z / CELL | 0) * F.W + (this.p.x / CELL | 0); if (c === this.flowAt) return; this.flowAt = c;
    this.flow.fill(-1); const q = [c]; this.flow[c] = 0;
    for (let i = 0; i < q.length; i++) { const k = q[i], d = this.flow[k]; if (d > 22) break; const x = k % F.W, y = k / F.W | 0; for (const [a, b] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) { const n = (y + b) * F.W + x + a; if (this.flow[n] < 0 && !this.solid(x + a, y + b)) { this.flow[n] = d + 1; q.push(n); } } }
  }
  downhill(f) {
    const F = this.F, x = f.x / CELL | 0, y = f.z / CELL | 0, d = this.flow[y * F.W + x]; if (d < 0) return null; let best = null;
    for (const [a, b] of [[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1], [1, -1], [-1, 1], [-1, -1]]) { if (a && b && (this.solid(x + a, y) || this.solid(x, y + b))) continue; const n = this.flow[(y + b) * F.W + x + a]; if (n >= 0 && n < d && (!best || n < best[0])) best = [n, (x + a + .5) * CELL, (y + b + .5) * CELL]; }
    return best && [best[1] - f.x, best[2] - f.z];
  }
  // ── 주인공이 하는 일 ──
  get busy() { return this.p.st !== 'idle' && this.p.st !== 'run'; }
  nearest(far, wide) {
    const p = this.p, a = this.in.x || this.in.z ? atan2(this.in.x, this.in.z) : p.a; let best = null;
    for (const f of this.foes) if (f.hp > 0) { const d = hypot(f.x - p.x, f.z - p.z) - f.r; if (d > far || !this.clear(p.x, p.z, f.x, f.z)) continue; const s = d + abs(turn(a, atan2(f.x - p.x, f.z - p.z))) * (wide ? .5 : 1.1); if (!best || s < best[0]) best = [s, f, d]; }
    return best && { f: best[1], d: best[2] };
  }
  face(far) { const n = this.nearest(far); if (n) this.p.a = atan2(n.f.x - this.p.x, n.f.z - this.p.z); else if (this.in.x || this.in.z) this.p.a = atan2(this.in.x, this.in.z); return n; }
  set(st, dur) { const p = this.p; p.st = st; p.t = 0; p.dur = dur; p.done = 0; }
  skill(i) {
    const p = this.p, k = SKILLS[i], s = this.s; if (this.over || p.st === 'dead' || p.st === 'spin' || p.st === 'leap' || p.st === 'roll' || p.st === 'wave' && p.t < p.dur * .7) return false;
    if (p.cd[i] > 0) return false; if (p.mp < k.mp) { this.say('nomana'); return false; }
    p.mp -= k.mp; p.cd[i] = k.cd;
    if (i === 0) { this.set('spin', this.h.rank[0] >= 3 ? 1.45 : 1.05); this.say('spin'); }
    if (i === 1) { this.face(11); this.set('wave', .46 / s.as ** .5); }
    if (i === 2) { const n = this.face(8), d = n ? clamp(n.d + .2, .5, 6.5) : 5; this.set('leap', .56); let q = d; while (q > .6 && (this.block(p.x + sin(p.a) * q, p.z + cos(p.a) * q) || !this.clear(p.x, p.z, p.x + sin(p.a) * q, p.z + cos(p.a) * q))) q -= .4; p.leap = max(0, q) / p.dur; this.say('leap'); }
    return true;
  }
  roll() {
    const p = this.p; if (this.over || p.roll > 0 || p.st === 'dead' || p.st === 'leap' || p.st === 'roll') return false;
    if (this.in.x || this.in.z) p.a = atan2(this.in.x, this.in.z); this.set('roll', .44); p.roll = 1.15; p.safe = max(p.safe, .4); p.cut = new Set(); this.say('roll', { x: p.x, z: p.z }); return true;
  }
  potion() {
    const p = this.p; if (this.over || p.st === 'dead' || p.pot < 1 || p.potCd > 0 || p.hp >= this.s.hp) return false;
    p.pot--; p.potCd = 1.2; const n = round(this.s.hp * .45); p.hp = min(this.s.hp, p.hp + n); if (this.s.u.has('dome')) p.safe = 3; this.say('potion', { n }); return true;
  }
  hitFoe(f, mul, o = {}) {
    if (f.hp <= 0) return; const s = this.s, crit = random() < s.cc, n = max(1, round((s.min + random() * (s.max - s.min)) * mul * (crit ? s.cd : 1) * (o.plain ? 1 : 1))), p = this.p;
    f.hp -= n; f.flash = 1; if (f.st === 'sleep') this.wake(f);
    const a = o.a ?? atan2(f.x - p.x, f.z - p.z), k = (o.knock ?? 1.6) * (f.k === 'boss' ? .06 : f.elite ? .35 : 1); f.kx += sin(a) * k * 3; f.kz += cos(a) * k * 3;
    if (o.stun && f.k !== 'boss') { f.stun = max(f.stun, o.stun * (f.elite ? .5 : 1)); if (f.st === 'wind') { f.st = 'chase'; this.drop(f); } }
    if (o.burn) { f.burn = 3; f.burnBy = (s.min + s.max) / 2 * .32; }
    this.say(o.soft ? 'burn' : 'hit', { x: f.x, z: f.z, y: FOES[f.k].h * f.size, n, crit, k: f.k, a });
    if (crit && s.u.has('butcher') && !o.echo) for (const g of this.foes) if (g !== f && g.hp > 0 && hypot(g.x - f.x, g.z - f.z) < 2.6) this.hitFoe(g, mul * .5, { echo: 1, knock: .6 });
    if (f.hp <= 0) this.kill(f, a);
  }
  drop(f) { this.marks = this.marks.filter(m => m.f !== f); }
  kill(f, a) {
    const s = this.s, p = this.p, r = this.r; f.hp = 0; f.st = 'dead'; f.t = 0; f.da = a; this.drop(f); this.kills++; this.say('die', { x: f.x, z: f.z, k: f.k, elite: f.elite, id: f.id });
    if (p.st !== 'dead') p.hp = min(s.hp, p.hp + s.loh + (s.u.has('skull') ? s.hp * .04 : 0));
    if (this.kills % 12 === 0 && p.pot < 4) { p.pot++; this.say('pot'); }
    this.xp(f.xp); const lv = max(1, this.depth * 2 - 1 + (this.h.lv >> 1)), it = o => this.toss(f.x, f.z, { it: makeItem(r, lv, o) }), gold = n => this.toss(f.x, f.z, { gold: round(n * (1 + .3 * (this.depth - 1)) * s.gf * (.7 + r() * .6)) });
    if (f.k === 'boss') { it({ rar: 3 }); it({ rar: 2 }); it({ rar: 2 }); it({ rar: 1 }); for (let i = 0; i < 6; i++) gold(26); this.goal = 3; this.later.push([2.2, () => { this.over = 'win'; this.say('win'); }]); this.foes.forEach(g => { if (g !== f && g.hp > 0 && g.room === 9) { g.hp = 0; g.st = 'dead'; g.t = 0; g.da = random() * TAU; this.kills++; this.say('die', { x: g.x, z: g.z, k: g.k, id: g.id }); } }); return; }
    if (f.elite) { it({ rar: r() < .3 ? 3 : 2 }); it({ rar: 1 }); for (let i = 0; i < 3; i++) gold(14); if (f.elite === 'key') this.toss(f.x, f.z, { key: 1 }); return; }
    if (r() < .38) gold(9);
    // 처음 몇은 넉넉히: 셋째와 여섯째 괴물은 꼭 무언가를 떨어뜨림
    if (this.kills === 3 && this.depth === 1) it({ rar: 1, slot: 'weapon' }); else if (this.kills === 6 && this.depth === 1) it({ rar: 1, slot: 'shield' }); else if (r() < .15) it();
  }
  xp(n) { const h = this.h; h.xp += n; while (h.xp >= xpNeed(h.lv)) { h.xp -= xpNeed(h.lv); h.lv++; h.sp++; this.stat(); this.p.hp = this.s.hp; this.p.mp = this.s.mp; this.say('level', { lv: h.lv }); } }
  toss(x, z, o) {
    const a = random() * TAU, q = { x, z, r: .3, ...o }; let d = .7 + random() * 1.1; while (d > .2 && this.block(x + sin(a) * d, z + cos(a) * d)) d -= .3;
    const e = { x: x + sin(a) * d, z: z + cos(a) * d, r: .3 }; this.fit(e); Object.assign(q, { tx: e.x, tz: e.z, fx: x, fz: z, t: 0, id: random() }); this.loot.push(q); this.say('toss', { rar: o.it ? o.it.rar : -1, key: o.key, l: q });
  }
  hurt(n, a, o = {}) {
    const p = this.p, s = this.s; if (p.safe > 0 || p.st === 'dead' || this.over) return false;
    n = max(1, round(n * (.88 + random() * .24) * (1 - s.cut) * (s.u.has('black') && p.hp < s.hp / 3 ? .5 : 1))); p.hp -= n; p.hurt = 1; this.say('hurt', { n, x: p.x, z: p.z, a, big: n > s.hp * .16 });
    if (s.u.has('crack') && random() < .2) this.later.push([0, () => { this.say('burst', { x: p.x, z: p.z, r: 3 }); this.around(p.x, p.z, 3, 1.2, { burn: 1 }); }]);
    if (o.push) this.push(p, sin(a) * o.push, cos(a) * o.push);
    if (p.hp <= 0) { p.hp = 0; this.set('dead', 1); this.over = 'lose'; this.say('lose'); }
    return true;
  }
  around(x, z, r, mul, o) { let n = 0; for (const f of this.foes) if (f.hp > 0 && hypot(f.x - x, f.z - z) < r + f.r) { this.hitFoe(f, mul, { a: atan2(f.x - x, f.z - z), ...o }); n++; } this.smash(x, z, r); return n; }
  smash(x, z, r) { for (const q of this.F.props) if (q.hp && !q.gone && hypot(q.x - x, q.z - z) < r + q.r) { q.gone = true; this.say('urn', { p: q }); if (this.r() < .4) this.toss(q.x, q.z, { gold: round(5 + this.r() * 8) }); else if (this.r() < .08) this.toss(q.x, q.z, { pot: 1 }); } }
  // ── 시간이 흐름 ──
  step(dt) {
    this.t += dt; const p = this.p, s = this.s, I = this.in; this.route();
    for (let i = this.later.length - 1; i >= 0; i--) if ((this.later[i][0] -= dt) <= 0) { const f = this.later[i][1]; this.later.splice(i, 1); f(); }
    for (let i = 0; i < 3; i++) p.cd[i] = max(0, p.cd[i] - dt); p.roll = max(0, p.roll - dt); p.safe = max(0, p.safe - dt); p.potCd = max(0, p.potCd - dt); p.hurt = max(0, p.hurt - dt * 4); if ((p.clawT -= dt) <= 0) p.claw = 0;
    if (p.st !== 'dead') { p.hp = min(s.hp, p.hp + s.hpr * dt); p.mp = min(s.mp, p.mp + s.mpr * dt); this.act(dt); }
    this.things(dt); for (const f of this.foes) this.foe(f, dt); this.apart(); this.pickup(dt);
    this.explore();
  }
  act(dt) {
    const p = this.p, s = this.s, I = this.in, len = hypot(I.x, I.z), rk = this.h.rank; p.t += dt; let mv = 0;
    const spin = a => { p.a += turn(p.a, a) * min(1, dt * 14); };
    if (p.st === 'idle' || p.st === 'run') {
      let go = false;
      if (I.atk) {
        const n = this.nearest(len > .2 ? s.reach + .3 : 6.5), urn = !n && this.F.props.find(q => q.hp && !q.gone && hypot(q.x - p.x, q.z - p.z) < s.reach);
        if (n && n.d <= s.reach - .25 || urn || !n) { if (n) p.a = atan2(n.f.x - p.x, n.f.z - p.z); else if (urn) p.a = atan2(urn.x - p.x, urn.z - p.z); else if (len > .2) p.a = atan2(I.x, I.z); this.set('cut', .56 / (s.as * (s.u.has('claw') ? 1 + p.claw * .03 : 1))); p.flip = !p.flip; this.say('swing'); }
        else if (len <= .2) { const d = this.clear(p.x, p.z, n.f.x, n.f.z) ? [n.f.x - p.x, n.f.z - p.z] : null; if (d) { const q = hypot(...d); spin(atan2(...d)); this.push(p, d[0] / q * s.ms * dt, d[1] / q * s.ms * dt); go = true; } }
      }
      if (p.st !== 'cut') { if (len > .12) { spin(atan2(I.x, I.z)); this.push(p, I.x / max(1, len) * s.ms * dt, I.z / max(1, len) * s.ms * dt); go = true; } p.st = go ? 'run' : 'idle'; }
      return;
    }
    if (p.st === 'cut') {
      mv = .3; if (!p.done && p.t >= p.dur * .42) {
        p.done = 1; let n = 0; const wide = s.kind === 'axe' ? 1.45 : 1.15;
        for (const f of this.foes) if (f.hp > 0) { const d = hypot(f.x - p.x, f.z - p.z) - f.r; if (d < s.reach && (d < .5 || abs(turn(p.a, atan2(f.x - p.x, f.z - p.z))) < wide)) { this.hitFoe(f, 1, { stun: s.kind === 'hammer' && random() < .25 ? .7 : 0 }); n++; } }
        for (const q of this.F.props) if (q.hp && !q.gone && hypot(q.x - p.x, q.z - p.z) < s.reach && abs(turn(p.a, atan2(q.x - p.x, q.z - p.z))) < 1.3) this.smash(q.x, q.z, .1);
        if (n) { p.mp = min(s.mp, p.mp + 4 + n); if (s.u.has('claw')) { p.claw = min(10, p.claw + 1); p.clawT = 3; } }
      }
    } else if (p.st === 'spin') {
      mv = .85; const every = .2; while (p.done * every < p.t && p.t < p.dur) { p.done++; const hit = this.around(p.x, p.z, s.reach + .15, SKILLS[0].mul * (1 + .2 * (rk[0] - 1)) * s.sk[0], { knock: .5 }); if (hit) p.mp = min(s.mp, p.mp + .6 * hit); if (s.u.has('ember')) this.fires.push({ x: p.x, z: p.z, r: 1.3, t: 0, dur: 2.6, tick: 0, mul: .3 }); }
    } else if (p.st === 'wave') {
      mv = .15; if (!p.done && p.t >= p.dur * .45) { p.done = 1; const m = SKILLS[1].mul * (1 + .2 * (rk[1] - 1)) * s.sk[1]; for (const o of s.u.has('eye') ? [-.32, 0, .32] : [0]) this.shots.push({ k: 'wave', x: p.x + sin(p.a + o) * .8, z: p.z + cos(p.a + o) * .8, a: p.a + o, sp: 15, r: .95, t: 0, life: .78, mul: m, hit: new Set(), burn: rk[1] >= 3 }); this.say('wave'); }
    } else if (p.st === 'leap') {
      p.safe = max(p.safe, .1); this.push(p, sin(p.a) * p.leap * dt, cos(p.a) * p.leap * dt);
      if (p.t >= p.dur) { this.slam(1); if (s.u.has('bell')) { const x = p.x, z = p.z; this.later.push([.55, () => { this.say('bell', { x, z }); this.around(x, z, 4, 1.5 * s.sk[2], { stun: .6, knock: 1 }); }]); } this.set('land', .34); }
      return;
    } else if (p.st === 'roll') {
      const v = 9.6 * (1 - p.t / p.dur * .45); this.push(p, sin(p.a) * v * dt, cos(p.a) * v * dt);
      if (s.u.has('crow')) for (const f of this.foes) if (f.hp > 0 && !p.cut.has(f.id) && hypot(f.x - p.x, f.z - p.z) < 1.3 + f.r) { p.cut.add(f.id); this.hitFoe(f, 1.3, { knock: 1 }); }
    }
    if (mv && len > .12) { this.push(p, I.x / max(1, len) * s.ms * mv * dt, I.z / max(1, len) * s.ms * mv * dt); if (p.st === 'spin') p.a = atan2(I.x, I.z); }
    if (p.t >= p.dur) this.set(len > .12 ? 'run' : 'idle', 1);
  }
  slam() { const p = this.p, s = this.s, rk = this.h.rank[2]; this.say('slam', { x: p.x, z: p.z }); this.around(p.x, p.z, 3.1, SKILLS[2].mul * (1 + .2 * (rk - 1)) * s.sk[2], { stun: 1.1, knock: 2.4 }); if (rk >= 3) this.fires.push({ x: p.x, z: p.z, r: 2.6, t: 0, dur: 3, tick: 0, mul: .3 }); }
  things(dt) {
    const p = this.p;
    for (const q of this.shots) {
      q.t += dt; q.x += sin(q.a) * q.sp * dt; q.z += cos(q.a) * q.sp * dt; if (q.t > q.life || this.block(q.x, q.z)) { q.end = true; if (q.k === 'bolt') this.say('fizz', { x: q.x, z: q.z }); continue; }
      if (q.k === 'wave') { for (const f of this.foes) if (f.hp > 0 && !q.hit.has(f.id) && hypot(f.x - q.x, f.z - q.z) < q.r + f.r) { q.hit.add(f.id); this.hitFoe(f, q.mul, { a: q.a, knock: 1.2, burn: q.burn }); } this.smash(q.x, q.z, .6); }
      else if (hypot(p.x - q.x, p.z - q.z) < q.r + p.r && p.safe <= 0 && p.st !== 'dead') { this.hurt(q.dmg, q.a); q.end = true; this.say('fizz', { x: q.x, z: q.z }); }
    }
    this.shots = this.shots.filter(q => !q.end);
    for (const q of this.fires) { q.t += dt; if ((q.tick -= dt) <= 0) { q.tick = .5; for (const f of this.foes) if (f.hp > 0 && hypot(f.x - q.x, f.z - q.z) < q.r + f.r * .5) this.hitFoe(f, q.mul, { soft: 1, knock: 0 }); } }
    this.fires = this.fires.filter(q => q.t < q.dur); this.marks = this.marks.filter(m => (m.t += dt) < m.dur);
  }
  wake(f) { if (f.st !== 'sleep') return; f.st = 'chase'; f.t = 0; f.wait = .1 + random() * .3; if (f.k === 'boss') { this.say('boss'); this.goal = max(this.goal, 2); } for (const g of this.foes) if (g.st === 'sleep' && g.room === f.room && hypot(g.x - f.x, g.z - f.z) < 7) { g.st = 'chase'; g.wait = .15 + random() * .6; } this.say('wake', { k: f.k, elite: f.elite }); }
  foe(f, dt) {
    if (f.st === 'dead') { f.t += dt; f.kx *= .9; f.kz *= .9; return; }
    const p = this.p, K = FOES[f.k], dx = p.x - f.x, dz = p.z - f.z, d = hypot(dx, dz), a = atan2(dx, dz); f.flash = max(0, f.flash - dt * 6); f.t += dt; f.v = 0;
    if (abs(f.kx) + abs(f.kz) > .05) { this.push(f, f.kx * dt, f.kz * dt); const q = Math.exp(-9 * dt); f.kx *= q; f.kz *= q; }
    if (f.burn > 0) { f.burn -= dt; if ((f.bt = (f.bt || 0) - dt) <= 0) { f.bt = .5; const n = max(1, round(f.burnBy)); f.hp -= n; this.say('burn', { x: f.x, z: f.z, y: K.h * f.size, n, k: f.k }); if (f.hp <= 0) return this.kill(f, f.a + PI); } }
    if (f.st === 'sleep') { if (p.st !== 'dead' && d < (f.k === 'boss' ? 11 : 9.5) && this.clear(f.x, f.z, p.x, p.z)) this.wake(f); return; }
    if (f.st === 'rise') { if (f.t > .9) { f.st = 'chase'; f.wait = .1; f.stun = 0; } return; }
    if (f.stun > 0) { f.stun -= dt; return; } if (p.st === 'dead') { f.st = 'idle'; return; }
    if (f.st === 'wind') { if (f.act !== 'dash' || f.t < f.dur * .6) f.a += turn(f.a, a) * min(1, dt * (f.k === 'boss' ? 1.6 : 5) * (f.t < f.dur * .6 ? 1 : .15)); if (f.t >= f.dur) { f.st = 'hit'; f.t = 0; this.strike(f, d); } return; }
    if (f.st === 'hit') { if (f.act === 'dash') { const q = this.push(f, sin(f.a) * 13 * dt, cos(f.a) * 13 * dt); if (!f.got && hypot(p.x - f.x, p.z - f.z) < f.r + 1) { f.got = this.hurt(f.dmg * 1.1, f.a, { push: 1.6 }); } if (f.t > .62 || q && f.t > .15) { f.st = 'rest'; f.t = 0; f.dur = 1; if (q) this.say('crash', { x: f.x, z: f.z }); } } else if (f.t > .3) { f.st = 'rest'; f.t = 0; f.dur = K.rest * (.8 + random() * .5); } return; }
    if (f.st === 'rest') { f.a += turn(f.a, a) * min(1, dt * 3); if (f.t > f.dur) f.st = 'chase'; else if (f.k !== 'ghoul') return; }
    if ((f.wait -= dt) > 0) return;
    const see = d < 14 && this.clear(f.x, f.z, p.x, p.z), gap = d - f.r - p.r; if (f.k === 'boss') return this.bossDo(f, dt, d, a, see);
    let go = null;
    if (f.k === 'cult') { if (see && d < K.reach && d > 2) { if (f.st === 'chase') { f.st = 'wind'; f.t = 0; f.dur = K.wind; f.act = 'cast'; f.a = a; this.say('chant', { x: f.x, z: f.z }); return; } } if (see && d < 4.2) go = [-dx, -dz]; else if (!see || d > K.reach - 1) go = see ? [dx, dz] : this.downhill(f); }
    else { if (gap < K.reach - 1 && f.st === 'chase') { f.st = 'wind'; f.t = 0; f.dur = K.wind * (f.elite ? 1.15 : 1); f.act = 'slash'; f.a = a; return; } if (f.st === 'rest') { go = [dz * f.side - dx * .4, -dx * f.side - dz * .4]; } else go = see ? [dx, dz] : this.downhill(f); }
    if (go) { const q = hypot(...go) || 1, v = f.sp * (f.st === 'rest' ? .6 : 1); f.a += turn(f.a, atan2(...go)) * min(1, dt * 9); this.push(f, go[0] / q * v * dt, go[1] / q * v * dt); f.v = v; }
    else f.a += turn(f.a, a) * min(1, dt * 6);
    if (f.elite === 'key' && !f.call && f.hp < f.max * .55) { f.call = 1; this.call(f, 3); }
  }
  strike(f, d) {
    const p = this.p, K = FOES[f.k], a = atan2(p.x - f.x, p.z - f.z);
    if (f.act === 'cast') { for (const o of f.elite ? [-.28, 0, .28] : [0]) this.shots.push({ k: 'bolt', x: f.x + sin(f.a) * .6, z: f.z + cos(f.a) * .6, a: f.a + o, sp: 7.6, r: .3, t: 0, life: 2.4, dmg: f.dmg }); this.say('bolt', { x: f.x, z: f.z }); return; }
    if (f.act === 'slash') { this.say('claw', { k: f.k, x: f.x, z: f.z }); if (d < K.reach * (f.elite ? 1.2 : 1) + .55 && abs(turn(f.a, a)) < 1.1) this.hurt(f.dmg, f.a); return; }
    if (f.act === 'cleave') { this.say('crash', { x: f.x + sin(f.a) * 2.4, z: f.z + cos(f.a) * 2.4 }); if (d < 4.6 && abs(turn(f.a, a)) < 1.05) this.hurt(f.dmg * 1.15, f.a, { push: 1.2 }); }
    if (f.act === 'quake') { this.say('quake', { x: f.x, z: f.z }); if (d < 3.6 + p.r) this.hurt(f.dmg * 1.3, a, { push: 1.8 }); const n = f.hp < f.max * .5 ? 14 : 10; for (let i = 0; i < n; i++) this.shots.push({ k: 'bolt', x: f.x + sin(i / n * TAU) * 1.6, z: f.z + cos(i / n * TAU) * 1.6, a: i / n * TAU + f.a, sp: 5.4, r: .32, t: 0, life: 2.6, dmg: f.dmg * .45 }); }
    if (f.act === 'dash') { f.got = false; this.say('dash', { x: f.x, z: f.z }); }
  }
  call(f, n) { this.say('call', { x: f.x, z: f.z }); for (let i = 0; i < n; i++) { const a = i / n * TAU + random(), q = this.foes[0], e = { x: f.x + sin(a) * 2.6, z: f.z + cos(a) * 2.6, r: .5 }; if (this.block(e.x, e.z)) { e.x = f.x + sin(a) * .8; e.z = f.z + cos(a) * .8; } this.fit(e); const K = FOES.skel, up = 1 + .38 * (this.depth - 1); this.foes.push({ ...q, id: this.foes.length, k: 'skel', n: K.n, x: e.x, z: e.z, lx: e.x, lz: e.z, r: .5, size: 1, elite: '', act: '', st: 'rise', t: 0, wait: .9, stun: .9, burn: 0, kx: 0, kz: 0, flash: 0, call: 0, sp: K.sp, max: round(K.hp * up * .8 * TUNE.hp), hp: round(K.hp * up * .8 * TUNE.hp), dmg: K.dmg * TUNE.dmg * (1 + .24 * (this.depth - 1)), xp: 3, room: f.room, born: this.t }); this.say('rise', { x: e.x, z: e.z }); } this.total = this.foes.length; }
  bossDo(f, dt, d, a, see) {
    if (f.st !== 'chase') return; const low = f.hp < f.max * .5, fast = low ? .8 : 1, go = (act, dur, mark) => { f.st = 'wind'; f.t = 0; f.dur = dur * fast; f.act = act; f.a = act === 'quake' ? f.a : a; this.marks.push({ f, t: 0, dur: f.dur, x: f.x, z: f.z, a: f.a, ...mark }); this.say('wind', { act }); };
    if (f.call < 2 && f.hp < f.max * (f.call ? .33 : .66)) { f.call++; f.wait = 1.1; this.say('roar', { x: f.x, z: f.z }); this.call(f, 3 + (this.depth > 1)); return; }
    f.next -= dt;
    if (see && d < 4.3) { const n = f.turnNo = (f.turnNo || 0) + 1; if (n % 3 === 0) return go('quake', 1.05, { k: 'ring', r: 3.6 }); return go('cleave', .82, { k: 'fan', r: 4.6, w: 1.05 }); }
    if (see && d > 5.5 && f.next <= 0) { f.next = low ? 3.4 : 5.2; return go('dash', .8, { k: 'line', r: 8.4, w: 1.25 }); }
    const q = see ? [sin(a), cos(a)] : this.downhill(f); if (q) { const l = hypot(...q) || 1, v = f.sp * (low ? 1.2 : 1); f.a += turn(f.a, atan2(...q)) * min(1, dt * 4); this.push(f, q[0] / l * v * dt, q[1] / l * v * dt); f.v = v; }
  }
  apart() {
    const p = this.p, L = this.foes.filter(f => f.hp > 0 && f.st !== 'sleep');
    for (let i = 0; i < L.length; i++) { const a = L[i]; for (let j = i + 1; j < L.length; j++) { const b = L[j], dx = b.x - a.x, dz = b.z - a.z, m = (a.r + b.r) * .92, d = hypot(dx, dz); if (d < m && d > 1e-4) { const q = (m - d) / d / 2, wa = a.k === 'boss' ? 0 : b.k === 'boss' ? 2 : 1, wb = 2 - wa; this.push(a, -dx * q * wa, -dz * q * wa); this.push(b, dx * q * wb, dz * q * wb); } }
      if (p.st !== 'roll' && p.st !== 'leap') { const dx = p.x - a.x, dz = p.z - a.z, m = a.r + p.r * .8, d = hypot(dx, dz); if (d < m && d > 1e-4) { const q = (m - d) / d; this.push(p, dx * q * (a.k === 'boss' ? 1 : .35), dz * q * (a.k === 'boss' ? 1 : .35)); if (a.k !== 'boss') this.push(a, -dx * q * .65, -dz * q * .65); } } }
  }
  pickup(dt) {
    const p = this.p, h = this.h; if (p.st === 'dead') return;
    for (const l of this.loot) {
      l.t += dt; if (l.t < .55) { const q = l.t / .55; l.x = l.fx + (l.tx - l.fx) * q; l.z = l.fz + (l.tz - l.fz) * q; l.y = sin(q * PI) * 1.3; continue; } l.y = 0; const d = hypot(l.x - p.x, l.z - p.z);
      if (l.gold || l.pot || l.key) { if (l.t > .7 && d < 3.2) { const v = min(1, dt * (11 - d * 2)); l.x += (p.x - l.x) * v; l.z += (p.z - l.z) * v; } if (d < .8) { l.end = true; if (l.gold) { h.gold += l.gold; this.say('gold', { n: l.gold }); } if (l.pot) { p.pot = min(4, p.pot + 1); this.say('pot'); } if (l.key) { this.key = true; this.goal = 1; this.say('key'); } } continue; }
      if (d < 1.05 && l.t > .8) { if (h.bag.length < BAG) { l.end = true; h.bag.push(l.it); this.found.push(l.it); this.say('take', { it: l.it }); } else if (!l.full) { l.full = true; this.say('full'); } } else if (d > 2) l.full = false;
    }
    this.loot = this.loot.filter(l => !l.end);
    for (const q of this.F.props) {
      const near = hypot(q.x - p.x, q.z - p.z);
      if (q.k === 'chest' && !q.used && near < 2.1 && !this.foes.some(f => f.elite === 'guard' && f.hp > 0)) { q.used = true; this.say('chest', { p: q }); const lv = max(1, this.depth * 2 - 1 + (h.lv >> 1)); this.later.push([.5, () => { this.toss(q.x, q.z, { it: makeItem(this.r, lv, { rar: 2 }) }); this.toss(q.x, q.z, { it: makeItem(this.r, lv, { rar: this.r() < .35 ? 3 : 2 }) }); this.toss(q.x, q.z, { it: makeItem(this.r, lv, { rar: 1 }) }); for (let i = 0; i < 5; i++) this.toss(q.x, q.z, { gold: 14 + (this.r() * 12 | 0) }); }]); }
      if (q.k === 'altar' && !q.used && near < 2.3 && (p.hp < this.s.hp * .7 || p.pot < 2)) { q.used = true; p.hp = this.s.hp; p.mp = this.s.mp; p.pot = max(p.pot, 3); this.say('altar', { p: q }); }
    }
    if (!this.open && this.key) for (const [x, y] of this.F.gate) if (hypot((x + .5) * CELL - p.x, (y + .5) * CELL - p.z) < 3) { this.open = true; this.flowAt = -1; this.say('gate'); break; }
    if (!this.open && !this.key && (this.nag = (this.nag || 0) - dt) <= 0) for (const [x, y] of this.F.gate) if (hypot((x + .5) * CELL - p.x, (y + .5) * CELL - p.z) < 2.6) { this.nag = 6; this.say('locked'); break; }
  }
  explore() { const F = this.F, p = this.p, x = p.x / CELL | 0, y = p.z / CELL | 0, c = y * F.W + x; if (c === this.exAt) return; this.exAt = c; for (let b = -6; b <= 6; b++) for (let a = -6; a <= 6; a++) { const u = x + a, v = y + b; if (u < 0 || v < 0 || u >= F.W || v >= F.H || a * a + b * b > 40 || this.seen[v * F.W + u]) continue; if (F.g[v * F.W + u] && this.clear(p.x, p.z, (u + .5) * CELL, (v + .5) * CELL)) this.seen[v * F.W + u] = 1; } }
  sell(it) { const n = priceOf(it); this.h.gold += n; this.h.bag = this.h.bag.filter(q => q !== it); return n; }
  wear(it) { const h = this.h, i = h.bag.indexOf(it), old = h.gear[it.slot]; if (i < 0) return; if (old) h.bag[i] = old; else h.bag.splice(i, 1); h.gear[it.slot] = it; this.stat(); }
}
export { turn, pick };
