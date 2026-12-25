// 게임 '검은 종'의 싸움: 주인공·날아가는 것·떨어진 것, 물과 찬 기운. 괴물은 blackbell-foes.js. 화면을 모르고, 일어난 일은 ev에 쌓아 화면과 소리가 가져감
// 마을도 같은 틀에서 걷기만 함 (new Sim(h, { town: true }))
import { CELL, SKILLS, SK, ACTIVE, POW, FLOORS, BAG, MAX_LV, pitFloor, isDeep, twistsOf, blessed, nextLand, trialOf, passed, formOf, note, makeItem, statsOf, xpNeed, rng, priceOf, breakOf, clamp, pick, pack, unpack } from './blackbell-rules.js';
import { tally } from './blackbell-daily.js';
import { makeFloor, makeTown, closed } from './blackbell-map.js';
import { FOES, brain, growth, turn, PIT, pitTier } from './blackbell-foes.js';
import { crew } from './blackbell-crew.js';
export { FOES, MODS, TUNE, PIT, turn } from './blackbell-foes.js';
const { PI, hypot, atan2, sin, cos, abs, max, min, round, random } = Math, TAU = PI * 2;
const b64 = a => btoa(String.fromCharCode(...a)), un64 = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));

/* 검은 종 울리기: 닿는 거리, 피해(공격력의 배), 멎는 시간. 차는 만큼: 괴물 하나, 정예 하나, 딱 맞춰 구르기 한 번 */
export const TOLL = { r: 13, mul: 4, stun: 2.5, kill: .03, elite: .12, dodge: .15 };
const SPIN_ON = 2.6;                                        // 멈추지 않는 회오리가 0.2초마다 쓰는 마나
const BRISK = 3;                                            // 초, 둘레에 깨어 있는 적이 이만큼 없으면 빠른 걸음

const dear = l => l.key ? 9 : l.it ? l.it.rar + 1 : 0;      // 하던 층을 둘 때 먼저 챙길 것

export class Sim {
    /* o: { depth, seed, trial 시련 단계 } 새 층, { run } 하던 층 이어서, { town } 마을, { pit } 나락의 층 (blackbell-rules.js의 판의 모양). own: 동료가 연 층이라 내 몫의 운을 따로 굴림 */
    constructor(h, o = {}) {
        const run = o.run, pit = o.pit || run && run.a || null, depth = o.town || pit ? 0 : run ? run.d : o.depth || 1, seed = run ? run.s : o.seed ?? (random() * 1e9 | 0), trial = o.town || pit ? 0 : (run ? run.tr : o.trial) || 0, T = trial ? trialOf(trial) : null;
        Object.assign(this, { h, depth, seed, trial, T, town: !!o.town, ab: pit && { ...pit, b: { ...pit.b } }, twist: pit ? twistsOf(seed, pit.n, pit.r) : T && T.swift ? ['swift'] : [], F: o.town ? makeTown(h.far > FLOORS.length) : pit ? makeFloor(seed, 0, pitFloor(pit)) : makeFloor(seed, depth), r: rng(run || o.own ? random() * 1e9 | 0 : seed ^ 0x51ed), ev: [], t: 0, kills: 0, found: [], over: null, key: false, open: false, goal: 0, exitAt: null, seals: 0, rage: 0, risen: !!(pit && pit.z), knell: 6, side: 0, heat: [0, 0, 0, 0, 0], clapAt: -9, blows: 0, lag: 0, drank: false,
            // 함께 하기 (blackbell-crew.js). 혼자면 crew가 false이고 나머지는 쓰지 않음
            crew: false, guest: false, me: 0, g: 0, mates: new Map(), out: [], up: [], owed: [], loud: false, many: 1, clock: 0, vel: [0, 0], px: 0, pz: 0, room: BAG });
        this.K = pit ? pitFloor(pit) : FLOORS[depth - 1] || null;
        this.tier = pit ? pitTier(pit.n) : T ? T.tier(depth) : depth;
        const g = growth(this.tier);
        this.grow = pit ? [g[0] * PIT.hp ** (pit.n - 1), g[1] * PIT.dmg ** (pit.n - 1)] : T ? [g[0] * T.hp, g[1] * T.dmg] : g;
        this.shots = []; this.fires = []; this.blaze = []; this.storms = []; this.wets = []; this.surges = []; this.spikes = []; this.loot = []; this.marks = []; this.later = [];
        this.in = { x: 0, z: 0, atk: false, spin: false };      // spin: 회오리 단추를 누르고 있는지 (멈추지 않는 회오리)
        this.flow = new Int16Array(this.F.W * this.F.H); this.flowAt = -1; this.seen = new Uint8Array(this.F.W * this.F.H);
        const [x, z] = this.F.start;
        this.p = { x: this.town ? x : x + 1, z: this.town ? z : z + 1, a: PI * 1.25, st: 'idle', t: 0, dur: 1, cd: [0, 0, 0], roll: 0, rolls: 1, safe: 0, pot: this.most, potCd: 0, hurt: 0, claw: 0, clawT: 0, r: .45, giant: 0, rich: 0, dark: 0, hits: 0, chill: 0, bitten: 9, numb: 0, fleet: 0, tide: 0, sear: .15, keen: 0, fine: true, calm: 0, hops: 0, hopT: 0, hook: null };
        this.stat();
        this.p.hp = this.s.hp; this.p.mp = this.s.mp;
        if (o.pit && pit.hp) Object.assign(this.p, { hp: clamp(pit.hp, 1, this.s.hp), mp: clamp(pit.mp, 0, this.s.mp), pot: pit.pot });
        this.foes = this.F.foes.map((f, i) => this.made(f, i, ...this.grow));
        if (this.K && this.K.way === 'hunt') this.K.need = Math.ceil(this.foes.filter(f => f.room !== 9).length * .7);
        this.boss = this.foes.find(f => f.big) || null;
        this.total = this.foes.length;
        if (run) this.resume(run);
        this.lava(9);
    }
    get most() { return 3 + (this.h.flask || 0) + this.bl('flask'); }      // 층에 들어설 때의 물약
    get lvl() { return clamp(round(this.tier * 2 - 1) + (this.h.lv >> 1), 1, 199); }      // 떨어지는 장비의 레벨
    get deep() { return this.K ? this.K.r : 0; }        // 지금 있는 지역
    /* 나락에서 받은 축복의 수 */
    bl(k) { return this.ab ? this.ab.b[k] || 0 : 0; }
    get icy() { return this.deep === 2 || this.twist.includes('snow'); }      // 가만히 있어도 찬 기운이 쌓이는 곳
    /* i번째 싸우는 기술(0 회오리, 1 불꽃, 2 도약)의 갈래 */
    form(i) { return formOf(this.h, i); }
    /* 시련에서 더 얻는 만큼 */
    get gain() { return this.T ? this.T.gain : 1; }
    get luck() { return this.T ? this.T.luck : 1; }
    /* 둘레에 적이 없어 빨리 걷는지 */
    get brisk() { return !this.town && this.p.calm > BRISK; }
    /* 오늘의 의뢰에 맞는 일을 함 */
    did(k, n, land) { for (const i of tally(this.h, k, n, land)) this.say('quest', { i }); }
    /* 나락의 다음 층. 생명력과 물약은 그대로 가지고 내려감. 대장을 쓰러뜨렸으면 축복을 하나 더 고름 */
    down() {
        const a = this.ab, p = this.p, s = this.s, big = isDeep(a.n), hp = p.hp + (s.hp - p.hp) * (1 - .5 ** this.bl('breath'));
        return { n: a.n + 1, r: a.q, q: nextLand(random, a.q), f: a.f, ...(a.co ? { co: 1 } : {}), b: a.b, o: a.o + (big ? 1 : 0), k: a.k + this.kills, t: a.t + round(this.t), hp: max(1, round(hp)), mp: round(p.mp), pot: big ? max(p.pot, this.most) : p.pot, z: big ? 0 : +this.risen };
    }

    /* 함께 내려갈 나락의 다음 층: 깊이, 지역, 그다음 지역, 씨앗 */
    onward() { const a = this.ab; return { n: a.n + 1, r: a.q, q: nextLand(random, a.q), s: random() * 1e9 | 0 }; }

    /* ───────── 용암 ─────────
       줄기마다 뜨거운 정도(0~1). 작은 종의 층은 종을 울릴 때마다 하나씩 식고, 다른 층은 두 줄기가 번갈아 뜨거워짐. 대장의 방은 대장이 종을 내리칠 때마다 바뀜 */
    lava(dt) {
        const F = this.F, H = this.heat;
        if (!F.lava) return;
        const last = this.K.end === 'boss', swap = this.t % 15 < 7.5 ? 1 : 2, done = this.goal >= 3;
        if (this.K.way !== 'sbell' && this.swap && this.swap !== swap && !done) this.say('flow');
        this.swap = swap;
        for (let v = 1; v < 5; v++) {
            const on = v > 2 && last ? !done && v === 3 + this.side : v === 4 ? true : done ? false : this.K.way === 'sbell' ? v > this.seals : v === swap;
            H[v] = clamp(H[v] + (on ? dt / 1.2 : -dt / 1.5), 0, 1);
        }
    }
    turnLava() { this.side ^= 1; }
    /* 밟으면 다치는 뜨거운 용암인지 */
    molten(x, z) { const F = this.F; if (!F.lava) return false; const c = (z / CELL | 0) * F.W + (x / CELL | 0), v = F.lava[c]; return !!v && !F.span[c] && this.heat[v] > .75; }
    /* 불 위에 서 있는지 (잿불 걸음) */
    onFire() { const p = this.p; return this.molten(p.x, p.z) || [...this.blaze, ...this.fires].some(q => hypot(p.x - q.x, p.z - q.z) < q.r); }
    sear(dt) {
        const p = this.p;
        if (p.safe > 0 || p.st === 'leap' || !this.molten(p.x, p.z) || this.s.u.has('step')) { p.sear = .15; return; }
        if ((p.sear -= dt) > 0) return;
        p.sear = .5;
        this.say('sear', { x: p.x, z: p.z });
        this.hurt(this.s.hp * .07, p.a + PI, { raw: 1 });
    }
    /* 물을 다 뺐는지. 대장의 방에 고인 물은 그대로 */
    get dry() { return this.open && !!this.K && this.K.way === 'valve'; }
    wet(x, z) {
        const F = this.F;
        if (F.pool) { const c = (z / CELL | 0) * F.W + (x / CELL | 0); if (F.pool[c] && !(this.dry && F.g[c] !== 9)) return true; }
        return this.wets.some(q => q.t > .15 && hypot(x - q.x, z - q.z) < q.r);
    }
    /* 불이 타고 있는 화로 곁인지 */
    warm(x, z) { const F = this.F; return (this.hot ||= F.lights.filter(l => l.k === 'coal')).some(l => hypot(x - l.x, z - l.z) < 3.4) || F.props.some(q => q.k === 'bowl' && q.used && hypot(x - q.x, z - q.z) < 3.8); }
    /* 지금 걷는 빠르기에 곱하는 값 */
    get pace() { const p = this.p; return (this.town ? 1 : this.wet(p.x, p.z) ? .7 : this.molten(p.x, p.z) && !this.s.u.has('step') ? .85 : 1) * (p.numb > 0 ? .65 : 1) * (p.fleet > 0 ? 1.2 : 1) * (p.chill > 60 ? .9 : 1) * (this.brisk ? 1.35 : 1); }
    stat() { const old = this.s; this.s = statsOf(this.h); if (this.ab) blessed(this.s, this.ab.b); if (old && this.p) { this.p.hp = min(this.s.hp, this.p.hp + max(0, this.s.hp - old.hp)); this.p.mp = min(this.s.mp, this.p.mp); } }
    say(e, o) { this.ev.push({ e, ...o }); if (this.crew) this.heard(e, o); }
    known(k) { return Object.hasOwn(FOES, k); }
    rk(k) { return this.h.rank[SK[k]]; }

    /* ───────── 하던 층 두기와 잇기 ───────── */
    data() {
        const p = this.p, F = this.F, R = v => round(v * 10) / 10, bits = new Uint8Array(this.seen.length + 7 >> 3);
        this.seen.forEach((v, i) => { if (v) bits[i >> 3] |= 1 << (i & 7); });
        return { d: this.depth, ...(this.ab ? { a: this.ab } : {}), ...(this.trial ? { tr: this.trial } : {}), s: this.seed, dr: +this.drank, t: round(this.t), k: this.kills, x: R(p.x), z: R(p.z), hp: round(p.hp), mp: round(p.mp), pot: p.pot, key: +this.key, open: +this.open, goal: this.goal, seals: this.seals, rage: this.rage, risen: +this.risen,
            dead: this.foes.filter(f => f.hp <= 0 && f.id < this.F.foes.length).map(f => f.id), weak: this.foes.filter(f => f.hp > 0 && f.elite && f.hp < f.max).map(f => [f.id, round(f.hp / f.max * 100)]),
            gone: F.props.map((q, i) => q.gone || q.used ? i : -1).filter(i => i >= 0), seen: b64(bits), loot: this.loot.filter(l => !l.gold).sort((a, b) => dear(b) - dear(a)).slice(0, 40).map(l => [R(l.tx), R(l.tz), l.it ? pack(l.it) : l.key ? 'key' : 'pot']) };
    }
    resume(d) {
        const p = this.p, F = this.F;
        Object.assign(this, { t: d.t, kills: d.k, key: !!d.key, open: !!d.open, goal: d.goal, seals: d.seals, rage: d.rage, risen: !!d.risen, drank: !!d.dr });
        Object.assign(p, { x: d.x, z: d.z, lx: d.x, lz: d.z, hp: clamp(d.hp, 1, this.s.hp), mp: clamp(d.mp, 0, this.s.mp), pot: d.pot });
        for (const i of d.dead) if (this.foes[i]) Object.assign(this.foes[i], { hp: 0, st: 'dead', t: 99 });
        for (const [i, v] of d.weak || []) if (this.foes[i]) this.foes[i].hp = max(1, this.foes[i].max * v / 100);
        for (const i of d.gone) { const q = F.props[i]; if (q) { if (q.k === 'sbell') { q.hp = 0; q.used = true; } else if (q.hp) q.gone = true; else q.used = true; } }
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
        const F = this.F, cell = o => (o.z / CELL | 0) * F.W + (o.x / CELL | 0), q = this.crew ? [...new Set(this.alive().map(cell))] : [cell(this.p)], c = this.crew ? q.join() : q[0];
        if (c === this.flowAt) return;
        this.flowAt = c;
        this.flow.fill(-1);
        for (const k of q) this.flow[k] = 0;
        for (let i = 0; i < q.length; i++) { const k = q[i], d = this.flow[k]; if (d > 22) break; const x = k % F.W, y = k / F.W | 0; for (const [a, b] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) { const n = (y + b) * F.W + x + a; if (this.flow[n] < 0 && !this.solid(x + a, y + b)) { this.flow[n] = d + 1; q.push(n); } } }
    }
    downhill(f) {
        const F = this.F, x = f.x / CELL | 0, y = f.z / CELL | 0, d = this.flow[y * F.W + x];
        if (d < 0) return null;
        let best = null;
        for (const [a, b] of [[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1], [1, -1], [-1, 1], [-1, -1]]) { if (a && b && (this.solid(x + a, y) || this.solid(x, y + b))) continue; const n = this.flow[(y + b) * F.W + x + a]; if (n >= 0 && n < d && (!best || n < best[0])) best = [n, (x + a + .5) * CELL, (y + b + .5) * CELL]; }
        return best && [best[1] - f.x, best[2] - f.z];
    }

    /* ───────── 걸어갈 길 (마우스로 누른 곳까지) ───────── */
    /* 주인공의 몸이 지나갈 수 있는 자리인지. hot이면 뜨거운 용암도 가리지 않음 */
    pass(x, z, hot) {
        const cx = x / CELL | 0, cz = z / CELL | 0;
        for (let j = cz - 1; j <= cz + 1; j++) for (let i = cx - 1; i <= cx + 1; i++) if (this.solid(i, j) && hypot(x - clamp(x, i * CELL, (i + 1) * CELL), z - clamp(z, j * CELL, (j + 1) * CELL)) < .44) return false;
        return (hot || !this.molten(x, z)) && !this.F.props.some(q => !q.flat && !q.gone && hypot(x - q.x, z - q.z) < q.r + .35);
    }
    straight(x0, z0, x1, z1, hot) { const n = Math.ceil(hypot(x1 - x0, z1 - z0) / .25); for (let i = 1; i <= n; i++) if (!this.pass(x0 + (x1 - x0) * i / n, z0 + (z1 - z0) * i / n, hot)) return false; return true; }
    /* 그 자리까지 벽·관·용암을 돌아가는 길 [[x, z]…]. 갈 수 없는 자리면 가장 가까운 곳까지. 아직 못 본 곳으로는 돌아가지 않음. most: 이보다 멀리 돌아가야 하면 가지 않음(m) */
    trail(x, z, most = 60) {
        const p = this.p, F = this.F, hot = this.molten(p.x, p.z) || this.s.u.has('step');
        if (this.straight(p.x, p.z, x, z, hot)) return [[x, z]];
        const G = .25, N = 200, x0 = (p.x / G | 0) - N / 2, z0 = (p.z / G | 0) - N / 2, know = new Uint8Array(N * N), from = new Int32Array(N * N).fill(-1), far = new Uint16Array(N * N), X = c => (x0 + c % N + .5) * G, Z = c => (z0 + (c / N | 0) + .5) * G;
        for (const q of F.props) if (!q.flat && !q.gone) { const m = q.r + .35, k = Math.ceil(m / G), cx = (q.x / G | 0) - x0, cz = (q.z / G | 0) - z0; for (let j = max(0, cz - k); j <= min(N - 1, cz + k); j++) for (let i = max(0, cx - k); i <= min(N - 1, cx + k); i++) if (hypot(X(i) - q.x, Z(j * N) - q.z) < m) know[j * N + i] = 2; }
        const shut = (u, v) => this.solid(Math.floor(u / CELL), Math.floor(v / CELL)), ok = c => {
            if (!know[c]) { const u = X(c), v = Z(c); know[c] = shut(u, v) || shut(u + .44, v) || shut(u - .44, v) || shut(u, v + .44) || shut(u, v - .44) || !this.town && !this.seen[(v / CELL | 0) * F.W + (u / CELL | 0)] || !hot && this.molten(u, v) ? 2 : 1; }
            return know[c] === 1;
        };
        const q = [], tx = Math.floor(x / G) - x0, tz = Math.floor(z / G) - z0, T = tx >= 0 && tz >= 0 && tx < N && tz < N ? tz * N + tx : -1;
        for (let j = -3; j <= 3; j++) for (let i = -3; i <= 3; i++) { const c = (N / 2 + j) * N + N / 2 + i; if (hypot(i, j) < 3.2 && ok(c)) { from[c] = c; q.push(c); } }
        let best = null;
        for (let i = 0; i < q.length; i++) {
            const c = q[i], cx = c % N, cz = c / N | 0, v = hypot(X(c) - x, Z(c) - z) + far[c] * G * .25;
            if (c === T) { best = [0, c]; break; }
            if (!best || v < best[0]) best = [v, c];
            if (far[c] * G > most) continue;
            for (const [a, b] of [[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1], [1, -1], [-1, 1], [-1, -1]]) { if (cx + a < 0 || cz + b < 0 || cx + a >= N || cz + b >= N) continue; const n = c + a + b * N; if (from[n] < 0 && ok(n) && (!a || !b || ok(c + a) && ok(c + b * N))) { from[n] = c; far[n] = far[c] + 1; q.push(n); } }
        }
        if (!best) return [[x, z]];
        // 칸을 따라간 길을 곧게 폄
        const path = [];
        for (let c = best[1]; ; c = from[c]) { path.unshift([X(c), Z(c)]); if (from[c] === c) break; }
        if (best[1] === T && this.pass(x, z, hot)) path[path.length - 1] = [x, z];
        if (best[1] === T && path.length === 1) return path;      // 바로 곁인데 모서리에 살짝 가림: 벽을 스치며 감
        const see = (a, b) => { const n = Math.ceil(hypot(b[0] - a[0], b[1] - a[1]) / .12); for (let i = 1; i < n; i++) if (!ok((Math.floor((a[1] + (b[1] - a[1]) * i / n) / G) - z0) * N + Math.floor((a[0] + (b[0] - a[0]) * i / n) / G) - x0)) return false; return true; }, way = [];
        for (let i = 0; i < path.length - 1;) { let j = path.length - 1; while (j > i + 1 && !see(path[i], path[j])) j--; way.push(path[i = j]); }
        return way;      // 이미 갈 수 있는 가장 가까운 곳이면 빈 길
    }

    /* 큰 지도에서 고른 곳까지 칸을 따라가는 길 [[x, z]…] (칸의 가운데). 본 칸으로만 감. 용암은 되도록 피하고, 갈 수 없으면 null */
    course(x, z) {
        const F = this.F, W = F.W, p = this.p, ok = (a, b) => !this.solid(a, b) && !!this.seen[b * W + a], gx = x / CELL | 0, gz = z / CELL | 0, away = (a, b) => hypot((a + .5) * CELL - x, (b + .5) * CELL - z);
        let goal = null;
        for (let b = gz - 2; b <= gz + 2; b++) for (let a = gx - 2; a <= gx + 2; a++) if (a >= 0 && b >= 0 && a < W && b < F.H && ok(a, b) && away(a, b) < 4 && (!goal || away(a, b) < away(...goal))) goal = [a, b];
        if (!goal) return null;
        const s = (p.z / CELL | 0) * W + (p.x / CELL | 0), g = goal[1] * W + goal[0];
        for (const hot of [false, true]) {
            // 벽에 붙은 칸은 조금 멀게 쳐서 길 가운데로 (값이 10이나 15뿐이라 값마다 줄을 세움)
            const from = new Int32Array(W * F.H).fill(-1), cost = new Int32Array(W * F.H).fill(1e9), Q = [[s]], edge = (a, b) => this.solid(a + 1, b) || this.solid(a - 1, b) || this.solid(a, b + 1) || this.solid(a, b - 1);
            from[s] = s; cost[s] = 0;
            for (let v = 0; v < Q.length && from[g] < 0 || v < Q.length && v < cost[g]; v++) for (const c of Q[v] || []) if (cost[c] === v) { const a = c % W, b = c / W | 0; for (const [d, e] of [[1, 0], [0, 1], [-1, 0], [0, -1]]) { const x = a + d, y = b + e, n = y * W + x; if (x < 0 || x >= W || y < 0 || y >= F.H || !ok(x, y) || !hot && F.lava && F.lava[n] && !F.span[n]) continue; const w = v + (edge(x, y) ? 15 : 10); if (w < cost[n]) { cost[n] = w; from[n] = c; (Q[w] ||= []).push(n); } } }
            if (from[g] < 0) continue;
            const way = [];
            for (let c = g; ; c = from[c]) { way.unshift([(c % W + .5) * CELL, ((c / W | 0) + .5) * CELL]); if (from[c] === c) break; }
            if (away(...goal) < 1.5 && !this.block(x, z)) way[way.length - 1] = [x, z];
            return way;
        }
        return null;
    }

    /* ───────── 주인공이 하는 일 ─────────
       in.aim: 마우스로 가리킨 곳 { x, z, f 그 자리의 괴물 }. 있으면 베기와 기술이 그쪽으로 나가고, 없으면(휴대폰·자판만) 걷는 쪽의 가까운 적에게 */
    toward(o) { return atan2(o.x - this.p.x, o.z - this.p.z); }
    nearest(far, wide) {
        const p = this.p, A = this.in.aim, a = A ? this.toward(A) : this.in.x || this.in.z ? atan2(this.in.x, this.in.z) : p.a, off = f => hypot(f.x - p.x, f.z - p.z) - f.r;
        if (A && A.f && A.f.hp > 0 && off(A.f) <= far && this.clear(p.x, p.z, A.f.x, A.f.z)) return { f: A.f, d: off(A.f) };
        let best = null;
        for (const f of this.foes) if (f.hp > 0) { const d = off(f); if (d > far || !this.clear(p.x, p.z, f.x, f.z)) continue; const w = abs(turn(a, this.toward(f))); if (A && w > .7) continue; const s = d + w * (A ? 5 : wide ? .5 : 1.1); if (!best || s < best[0]) best = [s, f, d]; }
        return best && { f: best[1], d: best[2] };
    }
    face(far) { const n = this.nearest(far); if (n) this.p.a = this.toward(n.f); else if (this.in.aim) this.p.a = this.toward(this.in.aim); else if (this.in.x || this.in.z) this.p.a = atan2(this.in.x, this.in.z); return n; }
    set(st, dur) { const p = this.p; p.st = st; p.t = 0; p.dur = dur; p.done = 0; }
    /* 가까이에 깨어 있는 적이 있는지 (마을 문을 여는 데 씀) */
    get danger() { const p = this.p; return this.foes.some(f => f.hp > 0 && f.st !== 'sleep' && hypot(f.x - p.x, f.z - p.z) < 14); }
    skill(i) {
        const p = this.p, k = SKILLS[ACTIVE[i]], s = this.s;
        if (this.over || this.town || ['dead', 'ice', 'spin', 'leap', 'roll'].includes(p.st) || p.st === 'wave' && p.t < p.dur * .7) return false;
        const form = this.form(i);
        if (i === 2 && this.hopping) p.hops--;                       // 세 번 뛰기: 이어서 뛰는 것은 그냥 뜀
        else {
            if (p.cd[i] > 0) return false;
            if (p.mp < k.mp) { this.say('nomana'); return false; }
            if (!(s.u.has('twin') && random() < .25)) p.mp -= k.mp;
            p.cd[i] = this.cool(i);
            if (i === 2) p.hops = form === 2 ? 2 : 0;
        }
        if (i === 0) { this.set('spin', this.rk('spin') >= 3 ? 1.45 : 1.05); this.say('spin'); }
        if (i === 1) { this.face(11); this.set('wave', .46 / s.as ** .5); }
        p.hook = null;
        if (i === 2 && form === 3 && this.reel()) { this.set('leap', .56); p.leap = 0; }
        else if (i === 2) {
            const n = this.face(8), A = this.in.aim, spot = A && !(n && n.f === A.f), d = spot ? clamp(hypot(A.x - p.x, A.z - p.z), .5, 6.5) : n ? clamp(n.d + .2, .5, 6.5) : 5;
            if (spot) p.a = this.toward(A);
            this.set('leap', .56);
            let q = d;
            while (q > .6 && (this.block(p.x + sin(p.a) * q, p.z + cos(p.a) * q) || !this.clear(p.x, p.z, p.x + sin(p.a) * q, p.z + cos(p.a) * q))) q -= .4;
            p.leap = max(0, q) / p.dur;
            this.say('leap');
        }
        if (s.u.has('pearl')) this.later.push([.08, () => { this.say('splash', { x: p.x, z: p.z, r: 3 }); this.around(p.x, p.z, 3, .5, { slow: 2, knock: .8 }); }]);
        return true;
    }
    get hopping() { return this.form(2) === 2 && this.p.hops > 0 && this.p.hopT > 0; }
    /* 사슬 낚아채기: 앞쪽 멀리 있는 적을 넷까지 걺. 대장은 끌려오지 않음 */
    reel() {
        const p = this.p;
        this.face(11);
        const L = this.foes.filter(f => f.hp > 0 && !f.big && f.st !== 'rise' && hypot(f.x - p.x, f.z - p.z) < 11 + f.r && abs(turn(p.a, this.toward(f))) < .5 && this.clear(p.x, p.z, f.x, f.z)).sort((a, b) => hypot(a.x - p.x, a.z - p.z) - hypot(b.x - p.x, b.z - p.z)).slice(0, 4);
        if (!L.length || L.every(f => hypot(f.x - p.x, f.z - p.z) < 2.6)) return false;      // 다 곁에 있으면 여느 때처럼 뜀
        p.hook = L;
        for (const f of L) this.afflict(f, { stun: f.elite ? .5 : .9 });
        this.say('hook', { x: p.x, z: p.z, L });
        return true;
    }
    /* 걸린 적을 앞으로 당김 */
    haul(dt) {
        const p = this.p, x = p.x + sin(p.a) * 1.5, z = p.z + cos(p.a) * 1.5;
        for (const f of p.hook) if (f.hp > 0) { const dx = x - f.x, dz = z - f.z, d = hypot(dx, dz); if (d < f.r + .3) continue; const v = min(d, 26 * dt) / d; if (this.guest) { this.tug(f, dx * v, dz * v); f.x += dx * v; f.z += dz * v; } else this.push(f, dx * v, dz * v); }
    }
    /* 검은 종이 참 */
    charge(n) { const h = this.h, was = h.bell; h.bell = min(1, was + n); if (was < 1 && h.bell > .999) { h.bell = 1; this.say('belled'); } }
    /* 검은 종 울리기: 화면 가득 퍼지는 종소리. 가까운 적부터 차례로 맞음 */
    ring() {
        const p = this.p, h = this.h;
        if (this.over || this.town || p.st === 'dead' || p.st === 'ice') return false;
        if (h.bell < 1) { this.say('nobell'); return false; }
        h.bell = 0;
        p.safe = max(p.safe, .5);
        this.say('ring', { x: p.x, z: p.z, r: TOLL.r });
        let n = 0;
        for (const f of this.foes) { const d = hypot(f.x - p.x, f.z - p.z); if (f.hp > 0 && d < TOLL.r + f.r && (f.st !== 'sleep' || this.clear(p.x, p.z, f.x, f.z))) this.later.push([.12 + d / 26, () => { if (f.hp <= 0) return; this.hitFoe(f, TOLL.mul, { knock: 1.6, stun: TOLL.stun }); if (f.hp <= (this.guest ? .5 : 0)) n++; }]); }
        this.later.push([.8, () => { if (n) this.did('ring', n); }]);
        this.smash(p.x, p.z, 5);
        return true;
    }
    /* 딱 맞춰 구르기: 적이 때리는 순간에 구르고 있었음. 한 번 구를 때 한 번만 */
    perfect() {
        const p = this.p;
        if (p.st !== 'roll' || p.fine || p.t > .34) return;
        p.fine = true;
        p.keen = 3;
        this.charge(TOLL.dodge);
        // 혼자면 둘레의 시간이 잠깐 느려짐. 함께 할 때는 가까운 적만 느려짐
        if (!this.crew) this.lag = .9; else for (const f of this.foes) if (f.hp > 0 && f.st !== 'sleep' && hypot(f.x - p.x, f.z - p.z) < 6) this.afflict(f, { slow: 1.6 });
        this.say('perfect', { x: p.x, z: p.z });
        this.did('dodge');
    }
    cool(i) { return i === 2 && this.rk('leap') >= 3 ? 4.8 : SKILLS[ACTIVE[i]].cd; }
    get rollMost() { return this.s.u.has('ghost') ? 2 : 1; }
    roll() {
        const p = this.p;
        if (p.st === 'ice') { if (!this.over && p.t > .15) { p.dur -= .16; this.say('crack', { x: p.x, z: p.z }); } return false; }      // 얼어붙었을 때 두드리면 빨리 깨짐
        if (this.over || p.rolls < 1 || p.st === 'dead' || p.st === 'leap' || p.st === 'roll' && p.t < p.dur * .8) return false;
        if (this.in.x || this.in.z) p.a = atan2(this.in.x, this.in.z);
        this.set('roll', .44);
        Object.assign(p, { fine: this.town, rx: p.x, rz: p.z, ember: 0 });      // rx·rz: 구르기 시작한 자리 (거기 있었으면 맞았을지 봄)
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
        this.drank = true;
        const n = round(s.hp * .45);
        p.hp = min(s.hp, p.hp + n);
        if (s.u.has('dome')) p.safe = 3;
        if (s.u.has('moon')) { this.say('frost', { x: p.x, z: p.z, r: 5 }); for (const f of this.foes) if (f.hp > 0 && f.st !== 'sleep' && hypot(f.x - p.x, f.z - p.z) < 5 + f.r) this.afflict(f, { slow: 3.5, ...(f.big ? {} : { stun: 2, ice: 2 }) }); }
        this.say('potion', { n });
        return true;
    }
    hitFoe(f, mul, o = {}) {
        if (f.hp <= 0) return;
        const s = this.s, p = this.p, crit = random() < s.cc + (f.slow > 0 && s.u.has('frost') ? .15 : 0);
        if (f.burn > 0) mul *= s.bd * (s.u.has('forge') ? 1.3 : 1);
        if (f.weak > 0) mul *= 1 + f.weakBy;
        if (s.u.has('antler') && p.mp > s.mp / 2) mul *= 1.2;
        if (s.u.has('step') && this.onFire()) mul *= 1.3;
        if (f.rage > 0) mul *= .65;
        if (p.rich > 0) mul *= 1.25;
        if (p.giant > 0) mul *= 1.4;
        if (f.mods.includes('tough')) mul *= .62;
        // 게는 앞쪽이 단단함: 옆이나 뒤에서 베어야 제대로 들어감
        const hard = f.k === 'crab' && !o.soft && f.stun <= 0 && f.st !== 'sleep' && abs(turn(f.a, atan2(p.x - f.x, p.z - f.z))) < 1;
        if (hard) mul *= .4;
        const n = max(1, round((s.min + random() * (s.max - s.min)) * mul * (crit ? s.cd : 1)));
        const a = o.a ?? atan2(f.x - p.x, f.z - p.z);
        this.deal(f, { n, a, k: o.knock ?? 1.6, stun: o.stun || 0, burn: o.burn ? this.heatOf() : 0, slow: o.slow || 0, soft: o.soft });
        this.say(o.soft ? 'burn' : 'hit', { x: f.x, z: f.z, y: FOES[f.k].h * f.size, n, crit, k: f.k, a, hard, id: f.id });
        if (crit && s.u.has('butcher') && !o.echo) for (const g of this.foes) if (g !== f && g.hp > 0 && hypot(g.x - f.x, g.z - f.z) < 2.6) this.hitFoe(g, mul * .5, { echo: 1, knock: .6 });
        if (crit && s.u.has('clap') && !o.soft && this.t - this.clapAt > .9) { this.clapAt = this.t; this.say('bell', { x: f.x, z: f.z, r: 3.4 }); for (const g of this.foes) if (g.hp > 0 && !g.big && g.st !== 'sleep' && hypot(g.x - f.x, g.z - f.z) < 3.4 + g.r) this.afflict(g, { stun: g.elite ? .5 : 1 }); }
        this.settle(f, { a, soft: o.soft });
    }
    /* 괴물이 맞음. 동료를 돕는 손이면 주인에게 알리고, 여기서는 미리 보이기만 함 */
    deal(f, { n, a, k, stun, burn, slow, soft }) {
        if (this.guest) {
            this.up.push(['hit', f.id, n, round(a * 100) / 100, k, stun, round(burn * 10) / 10, slow, soft ? 1 : 0]);
            this.owe(f, n); f.flash = 1; f.myT = this.t + .4;
            if (stun && !f.big) f.stun = max(f.stun, .3);
            if (burn) { f.burn = max(f.burn, .4); f.burnBy = burn; }
            if (slow) f.slow = max(f.slow, .4);
            return;
        }
        f.hp -= n;
        f.flash = 1;
        if (f.st === 'sleep') this.aloud(() => this.wake(f));
        const v = k * (f.big ? .06 : f.elite ? .35 : 1);
        f.kx += sin(a) * v * 3; f.kz += cos(a) * v * 3;
        if (stun && !f.big) { f.stun = max(f.stun, stun * (f.elite ? .5 : 1)); if (f.st === 'wind') { f.st = 'chase'; this.drop(f); } }
        if (burn) this.light(f, burn);
        if (slow) f.slow = max(f.slow, slow);
    }
    /* 맞은 뒤의 일: 되쏘는 괴물의 번개, 쓰러짐 */
    settle(f, { a, soft }) {
        if (this.guest) return;
        if (f.mods.includes('volt') && !soft && (f.voltAt || -9) < this.t - 1.3 && f.hp > 0) { f.voltAt = this.t; const at = random() * TAU; this.aloud(() => { for (let i = 0; i < 6; i++) this.cast('fling', { k: 'bolt', x: f.x, z: f.z, a: at + i / 6 * TAU, sp: 5, r: .28, life: 1.5, dmg: f.dmg * .5 }); this.say('bolt', { x: f.x, z: f.z }); }); }
        if (f.hp <= 0) this.kill(f, a);
    }
    /* 내가 붙인 불의 세기, 불을 붙임, 느리게·멎게·약하게 함 */
    heatOf() { return (this.s.min + this.s.max) / 2 * .32 * (1 + .2 * this.rk('spread')) * this.s.bd; }
    light(f, by = this.heatOf()) { if (this.guest) { this.afflict(f, { by }); return; } f.burn = this.wet(f.x, f.z) ? 1 : 3; f.burnBy = by; }
    afflict(f, o) {
        if (this.guest) { this.up.push(['afflict', f.id, o]); f.myT = this.t + .4; if (o.stun) f.stun = max(f.stun, .3); if (o.ice) f.ice = .4; if (o.slow) f.slow = max(f.slow, .4); if (o.weak) { f.weak = .4; f.weakBy = o.weakBy; } if (o.by) { f.burn = .4; f.burnBy = o.by; } return; }
        if (o.slow) f.slow = max(f.slow, o.slow);
        if (o.stun && !f.big) { f.stun = max(f.stun, o.stun); if (f.st === 'wind') { f.st = 'chase'; this.drop(f); } }
        if (o.ice && !f.big) f.ice = o.ice;
        if (o.weak) { f.weak = o.weak; f.weakBy = o.weakBy; }
        if (o.by) { this.light(f, o.by); if (o.burn) f.burn = o.burn; }
    }
    /* 되돌려 주는 피해: 치명타와 밀침이 없음 */
    bite(f, n) { if (f.hp <= 0) return; n = max(1, round(n)); this.say('burn', { x: f.x, z: f.z, y: FOES[f.k].h * f.size, n, k: f.k, id: f.id }); if (this.guest) { this.deal(f, { n, a: f.a + PI, k: 0, stun: 0, burn: 0, slow: 0, soft: 1 }); return; } f.hp -= n; f.flash = .6; if (f.hp <= 0) this.kill(f, f.a + PI); }
    drop(f) { this.marks = this.marks.filter(m => m.f !== f && m.by !== f); }
    kill(f, a) {
        if (this.guest) return;                                      // 쓰러졌는지는 주인이 정함
        if (this.crew) this.out.push(['die', f.id, round(a * 100) / 100]);
        this.hush(() => this.fell(f, a));
    }
    /* 괴물이 쓰러진 뒤의 일. 함께 할 때는 기기마다 저마다: 경험치와 떨어지는 것은 자기 몫 */
    fell(f, a) {
        const s = this.s, p = this.p, r = this.r, h = this.h;
        f.hp = 0; f.st = 'dead'; f.t = 0; f.da = a;
        this.drop(f);
        this.kills++; h.kills++;
        this.charge(f.elite || f.big ? TOLL.elite : TOLL.kill);
        this.did('kill'); if (f.elite) this.did('elite', 1, this.deep); if (f.burn > 0) this.did('burn');
        this.say('die', { x: f.x, z: f.z, k: f.k, elite: f.elite, id: f.id });
        if (p.st !== 'dead') p.hp = min(s.hp, p.hp + s.loh + (s.u.has('skull') ? s.hp * .04 : 0));
        if (this.kills % (12 - 3 * this.bl('flask')) === 0 && p.pot < this.most + 1) { p.pot++; this.say('pot'); }
        if (this.rk('giant') && p.giant <= 0 && ++this.rage >= 25) { this.rage = 0; p.giant = 8; this.say('giant', { x: p.x, z: p.z }); }
        // 번지는 불
        const sp = this.rk('spread');
        if (sp && f.burn > -.3 && f.burnBy) for (const g of this.foes) if (g !== f && g.hp > 0 && hypot(g.x - f.x, g.z - f.z) < 2.4 + .6 * sp + g.r) { if (g.burn <= 0) this.say('catch', { x: g.x, z: g.z, fx: f.x, fz: f.z }); this.light(g); if (g.st === 'sleep' && !this.guest) this.aloud(() => this.wake(g)); }
        // 부푼 구울은 잠깐 뒤에 터짐
        if (f.k === 'bloat') { this.marks.push({ k: 'ring', x: f.x, z: f.z, a: 0, r: 2.8, t: 0, dur: .95, gas: 1 }); this.later.push([.95, () => { this.say('gas', { x: f.x, z: f.z, r: 2.8 }); if (hypot(p.x - f.x, p.z - f.z) < 2.8 + p.r) this.hurt(f.dmg * 1.5, atan2(p.x - f.x, p.z - f.z), { push: 1 }); if (!this.guest) for (const g of this.foes) if (g.hp > 0 && hypot(g.x - f.x, g.z - f.z) < 2.8 + g.r) this.bite(g, f.max * .45); }]); }
        // 잿불 악마도 쓰러지면 잠깐 뒤에 불길로 터짐
        if (f.k === 'imp') { this.marks.push({ k: 'ring', x: f.x, z: f.z, a: 0, r: 2, t: 0, dur: .8 }); this.later.push([.8, () => { this.say('boom', { x: f.x, z: f.z, r: 2 }); if (hypot(p.x - f.x, p.z - f.z) < 2 + p.r * .7) this.hurt(f.dmg * .9, atan2(p.x - f.x, p.z - f.z), { push: .8 }); if (!this.guest) for (const g of this.foes) if (g.hp > 0 && g.k !== 'golem' && hypot(g.x - f.x, g.z - f.z) < 2 + g.r) this.bite(g, min(f.max, g.max) * .3); }]); }
        // 나락: 웬만큼 쓰러뜨리면 다음 층으로 가는 문이 열림
        if (this.K.way === 'hunt' && !this.open && f.room !== 9 && f.st === 'dead' && ++this.seals >= this.K.need) { this.goal = max(this.goal, 2); this.open = true; this.flowAt = -1; this.later.push([.5, () => this.say('gate')]); }
        this.xp(f.xp);
        // 나락에서는 네 지역의 전설이 모두 나오고, 깊을수록 잘 나옴
        const lv = this.lvl, ab = this.ab, luck = this.luck, it = o => this.toss(f.x, f.z, { it: makeItem(r, lv, { deep: ab ? 3 : this.deep, luck, ...(ab && r() < min(.12, .004 * ab.n) ? { rar: 3 } : {}), ...o }) }), gold = n => this.toss(f.x, f.z, { gold: round(n * (1 + .3 * (this.tier - 1)) * s.gf * this.gain * (.7 + r() * .6)) });
        if (f.big) {
            const boss = !!FOES[f.k].boss;
            it({ rar: boss || r() < (ab ? min(.4, .12 + .006 * ab.n) : min(.85, .4 * luck)) ? 3 : 2, own: boss, ...(boss ? { deep: this.deep } : {}) }); it({ rar: 2 }); if (boss) it({ rar: 2 }); it({ rar: 1 });
            for (let i = 0; i < 6; i++) gold(boss ? 26 : 16);
            for (const g of this.foes) if (g !== f && g.hp > 0 && g.room === 9) { g.hp = 0; g.st = 'dead'; g.t = 0; g.da = random() * TAU; this.kills++; this.say('die', { x: g.x, z: g.z, k: g.k, id: g.id }); }
            this.goal = 3;
            if (boss) { h.wins++; this.did('boss'); }
            if (!ab) passed(h, this.depth, this.trial);
            if (!this.drank) this.did('dry');
            if (this.t <= 240) this.did('fast');
            if (ab) this.did('pit');
            if (this.trial) this.did('trial');
            this.later.push([1.4, () => { this.way(); this.say('way', { boss }); }]);
            return;
        }
        if (f.elite) { it({ rar: r() < min(.5, (f.elite === 'champ' ? .16 : .24) * luck) ? 3 : 2 }); it({ rar: 1 }); for (let i = 0; i < 3; i++) gold(14); if (f.elite === 'key' && !this.key) this.toss(f.x, f.z, { key: 1 }); return; }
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
        if (this.F.lava && this.F.lava[cz * this.F.W + cx]) return false;      // 물건이 용암에 떨어지지 않게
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
        if (p.st === 'dead' || this.over) return false;
        if (p.safe > 0) { if (!o.raw) this.hush(() => this.perfect()); return false; }
        if (this.loud) return this.hush(() => this.hurt(n, a, o));
        n *= (.88 + random() * .24) * (o.raw ? 1 : 1 - s.cut);
        if (s.u.has('shell') && hypot(this.in.x, this.in.z) < .12) n *= .7;
        if (s.u.has('black') && p.hp < s.hp / 3) n *= .5;
        if (p.giant > 0) n *= .7;
        if (p.st === 'spin' && this.form(0) === 1) n *= .6;
        if (f && f.weak > 0) n *= 1 - f.weakBy;
        if (f && f.burn > 0) n *= 1 - .08 * this.rk('cinder');
        n = max(1, round(n));
        p.hp -= n;
        p.hurt = 1; p.calm = 0;
        this.say('hurt', { n, x: p.x, z: p.z, a, big: n > s.hp * .16 });
        // 쇳물 심장: 열 번 맞으면 터짐
        if (s.u.has('molten') && !o.raw && p.hp > 0 && ++this.blows >= 10) { this.blows = 0; p.hp = min(s.hp, p.hp + s.hp * .08); this.later.push([0, () => { this.say('melted', { x: p.x, z: p.z }); this.around(p.x, p.z, 3.4, 2, { burn: 1, knock: 1.6 }); }]); }
        if (this.bl('husk') && !o.raw && random() < .33) this.later.push([0, () => { this.say('husk', { x: p.x, z: p.z }); this.around(p.x, p.z, 3.2, .7 * this.bl('husk'), { knock: 3.4, stun: .35 }); }]);
        if (s.u.has('crack') && !o.raw && random() < .2) this.later.push([0, () => { this.say('burst', { x: p.x, z: p.z, r: 3 }); this.around(p.x, p.z, 3, 1.2, { burn: 1 }); }]);
        if (f && f.hp > 0) {
            const back = s.th + (s.u.has('thorn') ? s.arm : 0);
            if (back) this.later.push([0, () => this.bite(f, back)]);
            if (this.rk('cinder')) { if (f.burn <= 0) this.say('catch', { x: f.x, z: f.z, fx: p.x, fz: p.z }); this.light(f); }
        }
        const cold = (o.chill || 0) + (f ? (FOES[f.k].chill || 0) + (f.mods.includes('cold') ? 22 : 0) : 0);
        if (o.numb) p.numb = max(p.numb, o.numb);
        if (cold && p.hp > 0) this.freeze(cold);
        if (o.push && p.giant <= 0) this.push(p, sin(a) * o.push, cos(a) * o.push);
        if (p.hp <= 0) {
            if (this.rk('phoenix') && !this.risen) { this.risen = true; p.hp = round(s.hp / 2); p.safe = 2; this.say('phoenix', { x: p.x, z: p.z }); this.later.push([0, () => this.around(p.x, p.z, 4.6, 3, { burn: 1, knock: 3 })]); return true; }
            p.hp = 0;
            this.set('dead', 1);
            if (this.crew) { this.say('downed'); return true; }       // 동료가 있으면 일으켜 주기를 기다림
            this.over = 'lose';
            this.say('lose');
        }
        return true;
    }
    /* 찬 기운이 쌓임. 가득 차면 잠깐 얼어붙음 */
    freeze(n) {
        const p = this.p;
        if (this.s.u.has('hearth') || p.st === 'ice' || p.st === 'dead') return;
        p.chill += n; p.bitten = 0;
        if (p.chill < 100) return;
        p.chill = 30;
        this.set('ice', 1.5);
        this.say('iced', { x: p.x, z: p.z });
    }
    /* 얼음 가시가 한 줄로 솟음. o.mul이면 내 것, o.dmg면 괴물의 것 */
    row(x, z, a, len, o) {
        const hit = new Set(), p = this.p;
        if (o.mul && this.crew) this.out.push(['palrow', round(x * 100) / 100, round(z * 100) / 100, round(a * 100) / 100, len]);
        for (let i = 1; i * .95 < len; i++) {
            const X = x + sin(a) * i * .95, Z = z + cos(a) * i * .95;
            if (this.block(X, Z)) break;
            this.later.push([i * .05, () => {
                this.spikes.push({ x: X + random() * .3 - .15, z: Z + random() * .3 - .15, t: 0, dur: 1.15, s: .75 + random() * .45, a: random() * TAU });
                if (i % 3 === 1) this.say('ice', { x: X, z: Z });
                if (o.pal) return;
                if (!o.mul) { if (!hit.has(p) && hypot(p.x - X, p.z - Z) < .8 + p.r && this.hurt(o.dmg, a, { push: .8, chill: 22 })) hit.add(p); return; }
                for (const f of this.foes) if (f.hp > 0 && !hit.has(f) && hypot(f.x - X, f.z - Z) < .9 + f.r) { hit.add(f); this.hitFoe(f, o.mul, { a, knock: .7, slow: 1.8 }); }
                this.smash(X, Z, .6);
            }]);
        }
    }
    around(x, z, r, mul, o) { let n = 0; for (const f of this.foes) if (f.hp > 0 && hypot(f.x - x, f.z - z) < r + f.r) { this.hitFoe(f, mul, { a: atan2(f.x - x, f.z - z), ...o }); n++; } this.smash(x, z, r); return n; }
    smash(x, z, r) {
        for (const q of this.F.props) if (q.hp && !q.gone && hypot(q.x - x, q.z - z) < r + q.r) {
            if (q.k !== 'urn') { this.knock(q); continue; }
            if (this.crew) this.out.push(['urn', this.F.props.indexOf(q)]);
            this.urn(q);
        }
    }
    urn(q) {
        q.gone = true;
        this.say('urn', { p: q });
        if (this.r() < .4) this.toss(q.x, q.z, { gold: round(5 + this.r() * 8) }); else if (this.r() < .08) this.toss(q.x, q.z, { pot: 1 });
    }
    /* 봉인석·사슬·작은 종을 침. 함께 할 때는 주인이 셈 */
    knock(q) {
        if (q.used || q.gone || !q.hp || q.k !== 'sbell' && (q.hitAt || -9) > this.t - .3) return;
        q.hitAt = this.t;
        if (this.guest) { this.up.push(['prop', this.F.props.indexOf(q)]); return; }
        q.hp = q.k === 'sbell' ? 0 : q.hp - 1;
        if (this.crew) this.out.push(['prop', this.F.props.indexOf(q), q.hp]);
        this.prop(q);
    }
    prop(q) {
        if (q.k === 'sbell') { q.used = true; this.seals++; this.say('chime', { p: q, x: q.x, z: q.z, n: this.seals }); this.one(q, .8); return; }
        if (q.hp > 0) { this.say('chip', { p: q, x: q.x, z: q.z }); return; }
        q.gone = true;
        this.sealed(q);
    }
    /* 봉인석이 깨짐: 해골이 일어나고, 셋째면 문이 열림 */
    sealed(q) {
        this.seals++;
        this.say(q.k, { p: q, x: q.x, z: q.z, n: this.seals });
        this.one(q, .5);
    }
    /* 문을 여는 일을 하나 함: 남았으면 괴물이 몰려오고, 마지막이면 문이 열림 */
    one(q, wait) {
        if (this.seals < this.K.need) { if (!this.guest) this.after(wait, () => this.call({ x: q.x, z: q.z, room: 0 }, 3)); return; }
        this.goal = max(this.goal, 2); this.open = true; this.flowAt = -1;
        if (this.K.way === 'chain') { const [x, y] = this.F.gate[0]; this.later.push([.5, () => this.say('fall', { x: (x + .5) * CELL, z: (y + .5) * CELL })]); }      // 큰 종이 떨어지며 문을 부숨
        this.later.push([.9, () => this.say('gate')]);
    }
    /* 수문 바퀴와 꺼진 화로: 곁에 서 있으면 차오르고, 다 되면 돌아가거나 불이 붙음 */
    hold(dt) {
        const p = this.p, way = this.K.way;
        if (this.open || this.guest || way !== 'valve' && way !== 'bowl') return;
        for (const q of this.F.props) if (q.k === way && !q.used) {
            const near = this.crew ? this.alive().some(m => m.st !== 'ice' && hypot(q.x - m.x, q.z - m.z) < q.r + 1.6) : hypot(q.x - p.x, q.z - p.z) < q.r + 1.6 && p.st !== 'dead' && p.st !== 'ice';
            if (near && !q.on) this.say('hold', { p: q, x: q.x, z: q.z });
            q.on = near;
            q.turn = clamp((q.turn || 0) + dt * (near ? .55 : -.4), 0, 1);
            if (q.turn < 1) continue;
            if (this.crew) this.out.push(['turned', this.F.props.indexOf(q)]);
            this.turned(q);
        }
    }
    turned(q) {
        q.used = true; q.on = false;
        this.seals++;
        this.say(q.k, { p: q, x: q.x, z: q.z, n: this.seals });
        this.one(q, .6);
    }
    /* 찬 기운: 성채에서는 가만히 있어도 조금씩 쌓이고(얼어붙을 만큼은 아님), 불 곁에서는 녹음 */
    cold(dt) {
        const p = this.p;
        p.bitten += dt;
        if (this.s.u.has('hearth')) {
            p.chill = 0;
            if ((p.aura = (p.aura || 0) - dt) <= 0) { p.aura = .5; for (const f of this.foes) if (f.hp > 0 && f.st !== 'sleep' && f.burn < .6 && hypot(f.x - p.x, f.z - p.z) < 2.6 + f.r) this.afflict(f, { by: this.heatOf() * .45, burn: 1 }); }
            return;
        }
        const icy = this.icy, most = this.twist.includes('snow') ? 78 : 50;
        if (!icy && p.chill <= 0) return;
        if (this.warm(p.x, p.z)) p.chill = max(0, p.chill - 40 * dt);
        else if (icy && p.chill < most) p.chill += (most > 50 ? 3 : 1.4) * dt;
        else if (p.bitten > 3 && p.chill > 50) p.chill = max(50, p.chill - 5 * dt);
    }

    /* ───────── 시간이 흐름 ───────── */
    step(dt) {
        this.t += dt;
        const p = this.p, s = this.s, slow = this.lag > 0 ? dt * .3 : dt;      // slow: 적과 적이 쏜 것에게 흐르는 시간
        this.lag = max(0, this.lag - dt);
        if (this.mates.size) this.crewStep(dt); else if (p.st === 'dead' && !this.over) this.lose();
        if (this.town) { p.t += dt; p.hp = this.s.hp; p.mp = this.s.mp; this.act(dt); this.meet(); return; }
        if (!this.guest) this.route();
        for (const l of this.later.splice(0)) { if ((l[0] -= dt) <= 0) l[1](); else this.later.push(l); }
        for (let i = 0; i < 3; i++) p.cd[i] = max(0, p.cd[i] - dt);
        if (p.rolls < this.rollMost && (p.roll -= dt) <= 0) { p.rolls++; p.roll = p.rolls < this.rollMost ? 1.15 : 0; }
        for (const k of ['safe', 'potCd', 'giant', 'rich', 'dark', 'numb', 'fleet', 'keen', 'hopT']) p[k] = max(0, p[k] - dt);
        p.calm = this.danger || p.st === 'cut' ? 0 : p.calm + dt;
        p.hurt = max(0, p.hurt - dt * 4);
        if ((p.clawT -= dt) <= 0) p.claw = 0;
        if (p.st !== 'dead') { p.hp = min(s.hp, p.hp + s.hpr * dt); p.mp = min(s.mp, p.mp + s.mpr * dt); this.act(dt); this.cold(dt); this.hold(dt); this.sear(dt); } else if (this.crew) this.hold(dt);
        this.lava(dt);
        // 솟는 불길: 싸우는 동안 발밑에서 불이 솟음
        if (this.twist.includes('blaze') && p.st !== 'dead' && (this.vent = (this.vent ?? 3) - dt) <= 0) { this.vent = 1; if (this.danger) { this.vent = 2.6; for (let i = 0; i < 2; i++) { const w = random() * TAU, o = i * (2 + random() * 2.4), x = p.x + sin(w) * o, z = p.z + cos(w) * o; if (!this.block(x, z)) this.erupt(x, z, 9 * this.grow[1] * 1.9, 1.5); } } }      // 함께 할 때도 저마다 자기 발밑에서만
        this.things(dt, slow);
        if (this.guest) for (const f of this.foes) this.puppet(f, dt); else { this.loud = this.crew; for (const f of this.foes) this.foe(f, slow); this.loud = false; }
        this.apart();
        this.loose(dt);
        this.pickup(dt);
        this.explore();
        if (s.u.has('knell') && p.st !== 'dead' && this.foes.some(f => f.hp > 0 && f.st !== 'sleep' && hypot(f.x - p.x, f.z - p.z) < 6) && (this.knell -= dt) <= 0) { this.knell = 12; this.say('bell', { x: p.x, z: p.z, r: 5 }); this.around(p.x, p.z, 5, 2.4, { stun: .5, knock: 1.4 }); }
        if (this.exitAt && !this.over && !this.crew) { const near = hypot(p.x - this.exitAt.x, p.z - this.exitAt.z); if (near > 3.4) this.away = true; if (near < 1.25 && this.away) { this.away = false; this.say('exit'); } }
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
        const p = this.p, s = this.s, I = this.in, len = hypot(I.x, I.z), town = this.town, ms = s.ms * this.pace, fleet = p.fleet > 0 ? 1.2 : 1;
        if (!town) p.t += dt;
        let mv = 0;
        const spin = a => { p.a += turn(p.a, a) * min(1, dt * 14); };
        if (p.st === 'idle' || p.st === 'run') {
            let go = false;
            if (I.atk && !town) {
                const A = I.aim, n = this.nearest(A || len > .2 ? s.reach + .3 : 6.5), urn = !n && this.F.props.find(q => q.hp && !q.gone && hypot(q.x - p.x, q.z - p.z) < s.reach + (q.k === 'urn' ? 0 : .3) && (!A || abs(turn(this.toward(A), this.toward(q))) < .9));
                if (A || n && n.d <= s.reach - .25 || urn || !n) {
                    if (n) p.a = this.toward(n.f); else if (urn) p.a = this.toward(urn); else if (A) p.a = this.toward(A); else if (len > .2) p.a = atan2(I.x, I.z);
                    this.set('cut', .56 / (s.as * fleet * (s.u.has('claw') ? 1 + p.claw * .03 : 1)));
                    p.flip = !p.flip;
                    this.say('swing', { dark: p.dark > 0 });
                } else if (len <= .2) { const d = this.clear(p.x, p.z, n.f.x, n.f.z) ? [n.f.x - p.x, n.f.z - p.z] : null; if (d) { const q = hypot(...d); spin(atan2(...d)); this.push(p, d[0] / q * ms * dt, d[1] / q * ms * dt); go = true; } }
            }
            if (p.st !== 'cut') { if (len > .12) { spin(atan2(I.x, I.z)); this.push(p, I.x / max(1, len) * ms * dt, I.z / max(1, len) * ms * dt); go = true; } p.st = go ? 'run' : 'idle'; }
            return;
        }
        if (p.st === 'cut') {
            mv = .3;
            if (!p.done && p.t >= p.dur * .42) {
                p.done = 1;
                let n = 0;
                if (s.u.has('trident') && ++p.tide % 3 === 0) { this.mine('shots', { k: 'wave', tide: 1, mine: 1, x: p.x + sin(p.a) * .9, z: p.z + cos(p.a) * .9, a: p.a, sp: 11, r: 1.1, t: 0, life: .6, mul: .9, knock: 3, hit: new Set() }); this.say('surf', { x: p.x, z: p.z }); }
                const wide = s.kind === 'axe' ? 1.45 : 1.15, dark = (p.dark > 0 ? 1.5 + .5 * this.rk('shadow') : 1) + (p.keen > 0 ? 1 : 0);
                for (const f of this.foes) if (f.hp > 0) { const d = hypot(f.x - p.x, f.z - p.z) - f.r; if (d < s.reach && (d < .5 || abs(turn(p.a, atan2(f.x - p.x, f.z - p.z))) < wide)) { this.hitFoe(f, dark, { stun: s.kind === 'hammer' && random() < .25 ? .7 : 0, slow: s.u.has('frost') ? 2 : 0, burn: s.u.has('forge') && random() < .25 || random() < .25 * this.bl('flame') }); n++; } }
                for (const q of this.F.props) if (q.hp && !q.gone && hypot(q.x - p.x, q.z - p.z) < s.reach + (q.k === 'urn' ? 0 : .4) && abs(turn(p.a, atan2(q.x - p.x, q.z - p.z))) < 1.3) this.smash(q.x, q.z, .1);
                if (n) {
                    p.mp = min(s.mp, p.mp + 4 + n);
                    p.dark = p.keen = 0;
                    if (s.u.has('claw')) { p.claw = min(10, p.claw + 1); p.clawT = 3; }
                    if (s.u.has('mace') && ++p.hits % 4 === 0) { this.say('dawn', { x: p.x, z: p.z }); this.around(p.x, p.z, 3.2, 1.1, { knock: 1.2 }); }
                }
            }
        } else if (p.st === 'spin') {
            mv = .85;
            const form = this.form(0);
            // 멈추지 않는 회오리: 누르고 있으면 마나를 쓰며 계속 돎
            if (form === 3 && I.spin) { mv = .72; if (p.t >= p.dur - dt * 1.5 && p.mp >= SPIN_ON) { p.mp -= SPIN_ON; p.dur += .2; } }
            const every = .2, r = this.rk('spin'), pull = [0, 3, 4.6, 6.4][this.rk('pull')], reach = (s.reach + .15) * (s.u.has('scythe') ? 1.38 : 1), mul = POW.spin(r) * s.sk[0] * (1 + .08 * this.rk('pull'));
            p.wide = reach;
            if (pull) for (const f of this.foes) if (f.hp > 0 && !f.big && f.st !== 'sleep') { const dx = p.x - f.x, dz = p.z - f.z, d = hypot(dx, dz); if (d < 5.4 && d > f.r + 1) { const v = pull * (f.elite ? .4 : 1) * dt / d; if (this.guest) this.tug(f, dx * v, dz * v); else this.push(f, dx * v, dz * v); } }
            while (p.done * every < p.t && p.t < p.dur) { p.done++; const hit = this.around(p.x, p.z, reach, mul, { knock: pull ? .1 : .5, burn: form === 2 }); if (hit) p.mp = min(s.mp, p.mp + .6 * hit); if (s.u.has('ember')) this.mine('fires', { k: 'fire', x: p.x, z: p.z, r: 1.3, t: 0, dur: 2.6, tick: 0, mul: .3 }); }
            if (p.t >= p.dur && this.rk('storm')) { this.mine('storms', { x: p.x, z: p.z, t: 0, dur: 4, tick: 0, r: reach * .8, mul: mul * .6 }); this.say('storm', { x: p.x, z: p.z }); }
        } else if (p.st === 'wave') {
            mv = .15;
            if (!p.done && p.t >= p.dur * .45) {
                p.done = 1;
                const r = this.rk('wave'), t = this.rk('tri'), m = POW.wave(r) * s.sk[1] * (t ? .45 + .15 * t : 1), form = this.form(1);
                if (form === 2) { this.pillars(m, t); this.say('wave'); }
                else if (form === 1) { for (const o of t ? [-.34, 0, .34] : [0]) this.mine('shots', { k: 'orb', mine: 1, x: p.x + sin(p.a + o) * .9, z: p.z + cos(p.a + o) * .9, a: p.a + o, sp: 9, r: .7, t: 0, life: 1.1, mul: m * 1.25, back: s.u.has('eye') }); this.say('wave'); }
                else for (const o of t ? [-.3, 0, .3] : [0]) this.mine('shots', { k: 'wave', mine: 1, x: p.x + sin(p.a + o) * .8, z: p.z + cos(p.a + o) * .8, a: p.a + o, sp: 15, r: .95, t: 0, life: .78, mul: m, hit: new Set(), burn: r >= 2, back: s.u.has('eye') });
                if (!form || form === 3) this.say('wave');
            }
        } else if (p.st === 'leap') {
            p.safe = max(p.safe, .1);
            if (p.hook) this.haul(dt);
            this.push(p, sin(p.a) * p.leap * dt, cos(p.a) * p.leap * dt);
            if (p.t >= p.dur) { this.slam(); this.set('land', .34); }
            return;
        } else if (p.st === 'roll') {
            const v = 9.6 * (1 - p.t / p.dur * .45);
            this.push(p, sin(p.a) * v * dt, cos(p.a) * v * dt);
            // 불꽃 걸음: 지나온 자리가 타오름
            if (!town && this.form(1) === 3 && p.t >= p.ember * .1) { p.ember++; this.mine('fires', { k: 'fire', x: p.x, z: p.z, r: 1.1, t: 0, dur: 2.4, tick: .1, mul: .22 * POW.wave(this.rk('wave')) * s.sk[1], burn: 1 }); }
            if (s.u.has('crow')) for (const f of this.foes) if (f.hp > 0 && !p.cut.has(f.id) && hypot(f.x - p.x, f.z - p.z) < 1.3 + f.r) { p.cut.add(f.id); this.hitFoe(f, 1.3, { knock: 1 }); }
            if (p.t >= p.dur && this.rk('shadow')) p.dark = 2;
            if (p.t >= p.dur && s.u.has('wolf')) p.fleet = 3;
            if (town && p.t >= p.dur) { p.rolls = 1; p.roll = 0; }
        }
        if (mv && len > .12) { this.push(p, I.x / max(1, len) * ms * mv * dt, I.z / max(1, len) * ms * mv * dt); if (p.st === 'spin') p.a = atan2(I.x, I.z); }
        if (p.t >= p.dur) this.set(len > .12 ? 'run' : 'idle', 1);
    }
    slam() {
        const p = this.p, s = this.s, x = p.x, z = p.z, q = this.rk('quake'), w = this.rk('shout');
        const form = this.form(2), mul = POW.leap(this.rk('leap')) * s.sk[2], L = this.foes.filter(f => f.hp > 0);
        this.say('slam', { x, z });
        this.around(x, z, 3.1, mul * (form === 2 ? .72 : 1), { stun: 1.1, knock: p.hook ? .6 : 2.4 });
        const fell = L.filter(f => f.hp <= (this.guest ? .5 : 0)).length;
        if (fell) this.did('slam', fell);
        p.hook = null;
        if (p.hops > 0) p.hopT = 2;
        if (form === 1) this.rift(x, z, p.a, 9.5, mul * .7);
        if (q) this.mine('fires', { k: 'crack', x, z, r: 3, t: 0, dur: 2 + .5 * q, tick: .2, mul: .2 + .1 * q });
        if (w) { this.say('shout', { x, z }); for (const f of this.foes) if (f.hp > 0 && f.st !== 'sleep' && hypot(f.x - x, f.z - z) < 5.5 + f.r) this.afflict(f, { weak: 5, weakBy: .08 + .07 * w }); }
        if (s.u.has('rime')) this.row(x, z, p.a, 9, { mul: 1.3 * s.sk[2] });
        if (s.u.has('bell')) this.later.push([.55, () => { this.say('bell', { x, z, r: 4.3 }); this.around(x, z, 4, 1.5 * s.sk[2], { stun: .6, knock: 1 }); }]);
    }
    /* 지진: 앞으로 땅이 길게 갈라짐 */
    rift(x, z, a, len, mul) {
        const hit = new Set();
        for (let i = 1; i * 1.25 < len; i++) {
            const X = x + sin(a) * (1.2 + i * 1.25), Z = z + cos(a) * (1.2 + i * 1.25);
            if (this.block(X, Z)) break;
            this.later.push([i * .045, () => {
                this.mine('fires', { k: 'crack', x: X, z: Z, r: 1.5, t: 0, dur: 1.5, tick: 9, mul: 0 });
                this.say('rift', { x: X, z: Z });
                for (const f of this.foes) if (f.hp > 0 && !hit.has(f) && hypot(f.x - X, f.z - Z) < 1.35 + f.r) { hit.add(f); this.hitFoe(f, mul, { a, knock: 1.4, stun: .8 }); }
                this.smash(X, Z, 1);
            }]);
        }
    }
    /* 불기둥: 가리킨 곳, 없으면 가까운 적의 발밑에서 솟음. 세 갈래 불이 있으면 셋 */
    pillars(mul, three) {
        const p = this.p, A = this.in.aim, n = this.nearest(10.5), x = n ? n.f.x : A ? A.x : p.x + sin(p.a) * 5, z = n ? n.f.z : A ? A.z : p.z + cos(p.a) * 5, a = atan2(x - p.x, z - p.z), side = a + PI / 2;
        let d = min(10.5, hypot(x - p.x, z - p.z));
        while (d > .6 && !this.clear(p.x, p.z, p.x + sin(a) * d, p.z + cos(a) * d)) d -= .4;
        for (const o of three ? [0, -2.3, 2.3] : [0]) {
            const X = p.x + sin(a) * d + sin(side) * o, Z = p.z + cos(a) * d + cos(side) * o, burst = k => { this.say('pillar', { x: X, z: Z, r: 2.1 }); this.around(X, Z, 2.1, mul * 1.15 * k, { burn: 1, knock: .4, stun: .3 }); };
            if (this.block(X, Z)) continue;
            this.later.push([.2 + abs(o) * .04, () => { burst(1); this.mine('fires', { k: 'fire', x: X, z: Z, r: 1.5, t: 0, dur: 1.6, tick: .5, mul: mul * .16 }); }]);
            if (this.s.u.has('eye')) this.later.push([.9 + abs(o) * .04, () => burst(.6)]);
        }
    }
    /* 큰 불덩이가 터짐. 호박 눈 목걸이가 있으면 되돌아오며 한 번 더 */
    blast(q) {
        this.say('blast', { x: q.x, z: q.z, r: 3 });
        this.around(q.x, q.z, 3, q.mul, { burn: 1, knock: 1.8 });
        if (q.back) this.mine('shots', { ...q, back: false, end: false, a: atan2(this.p.x - q.x, this.p.z - q.z), t: 0, life: .7, mul: q.mul * .6, arm: .25 });
    }
    /* slow: 적이 쏜 것에게 흐르는 시간 (딱 맞춰 구른 뒤에는 느림) */
    things(dt, slow = dt) {
        const p = this.p;
        for (const q of this.shots) {
            const dt_ = q.mine ? dt : slow;
            q.t += dt_; q.x += sin(q.a) * q.sp * dt_; q.z += cos(q.a) * q.sp * dt_;
            if (q.t > q.life || this.block(q.x, q.z)) {
                if (q.back && q.k === 'wave') { q.back = false; q.a += PI; q.t = 0; q.x += sin(q.a) * .8; q.z += cos(q.a) * .8; q.life = .9; q.hit.clear(); continue; }
                q.end = true;
                if (q.k === 'orb' && !q.pal) this.blast(q); else if (q.k !== 'wave' && q.k !== 'orb') this.say('fizz', { x: q.x, z: q.z, k: q.k });
                continue;
            }
            if (q.pal) continue;                                       // 동료의 것은 보이기만 함
            if (q.k === 'wave') { for (const f of this.foes) if (f.hp > 0 && !q.hit.has(f.id) && hypot(f.x - q.x, f.z - q.z) < q.r + f.r) { q.hit.add(f.id); this.hitFoe(f, q.mul * (!q.tide && this.wet(f.x, f.z) ? .65 : 1), { a: q.a, knock: q.knock || 1.2, burn: q.burn }); } this.smash(q.x, q.z, .6); }
            else if (q.k === 'orb') { if (q.t > (q.arm || 0) && this.foes.some(f => f.hp > 0 && hypot(f.x - q.x, f.z - q.z) < q.r + f.r)) { q.end = true; this.blast(q); } }
            else if (q.mine) { const f = this.foes.find(f => f.hp > 0 && hypot(f.x - q.x, f.z - q.z) < q.r + f.r); if (f) { this.hitFoe(f, 1.4, { a: q.a, knock: 1 }); q.end = true; } }
            else if (p.st === 'spin' && this.form(0) === 1 && hypot(p.x - q.x, p.z - q.z) < q.r + p.r + 1) { q.mine = 1; q.a = atan2(q.x - p.x, q.z - p.z); q.t = 0; q.sp *= 1.2; this.say('ting', { x: q.x, z: q.z }); }      // 강철 회오리가 튕겨 냄
            else if (p.st === 'roll' && !p.fine && hypot(p.x - q.x, p.z - q.z) < q.r + p.r + .35) this.perfect();
            else if (hypot(p.x - q.x, p.z - q.z) < q.r + p.r && p.safe <= 0 && p.st !== 'dead') {
                if (this.s.u.has('mirror') && random() < .5) { q.mine = 1; q.a += PI; q.t = 0; q.sp *= 1.3; this.say('ting', { x: q.x, z: q.z }); continue; }
                this.hurt(q.dmg, q.a, q.ice ? { chill: 16, numb: 1.6 } : q.k === 'jet' ? { push: 1.3 } : {});
                if (q.k === 'jet') this.puddle(p.x, p.z, 1.3, 4);
                q.end = true;
                this.say('fizz', { x: q.x, z: q.z, k: q.k });
            } else if (this.crew && this.alive().some(m => m !== p && !m.safe && m.st !== 'roll' && hypot(m.x - q.x, m.z - q.z) < q.r + m.r)) { q.end = true; this.say('fizz', { x: q.x, z: q.z, k: q.k }); }
        }
        this.shots = this.shots.filter(q => !q.end);
        for (const q of this.fires) { q.t += dt; if (!q.pal && (q.tick -= dt) <= 0) { q.tick = .5; for (const f of this.foes) if (f.hp > 0 && hypot(f.x - q.x, f.z - q.z) < q.r + f.r * .5) { this.hitFoe(f, q.mul, { soft: 1, knock: 0, slow: q.k === 'crack' ? .7 : 0 }); if (q.burn && f.hp > 0) this.light(f); } } }
        this.fires = this.fires.filter(q => q.t < q.dur);
        for (const q of this.blaze) { q.t += dt; if (q.t > .4 && (q.tick -= dt) <= 0 && hypot(p.x - q.x, p.z - q.z) < q.r + .2) { q.tick = .6; if (!this.s.u.has('step') && p.safe <= 0) this.hurt(q.dmg, 0); } }
        this.blaze = this.blaze.filter(q => q.t < q.dur);
        for (const q of this.wets) q.t += dt;
        this.wets = this.wets.filter(q => q.t < q.dur);
        for (const q of this.spikes) q.t += dt;
        this.spikes = this.spikes.filter(q => q.t < q.dur);
        // 어미 게의 물결: 지나가는 순간에 구르거나 뛰고 있으면 넘어감
        for (const q of this.surges) { q.t += slow; q.r += q.v * slow; const d = hypot(p.x - q.x, p.z - q.z); if (!q.hit && abs(d - q.r) < .45 && p.st === 'roll' && !p.fine) { q.hit = true; this.perfect(); } else if (!q.hit && abs(d - q.r) < .45 && p.safe <= 0 && p.st !== 'dead') { q.hit = true; this.hurt(q.dmg, atan2(p.x - q.x, p.z - q.z), { push: 1.2 }); } }
        this.surges = this.surges.filter(q => q.r < q.most);
        // 칼날 폭풍: 가까운 적을 쫓아다님
        for (const q of this.storms) {
            q.t += dt;
            let best = null;
            for (const f of this.foes) if (f.hp > 0 && f.st !== 'sleep') { const d = hypot(f.x - q.x, f.z - q.z); if (d < 9 && (!best || d < best[0])) best = [d, f]; }
            if (best && best[0] > .4) { const d = best[0], x = q.x + (best[1].x - q.x) / d * 3.4 * dt, z = q.z + (best[1].z - q.z) / d * 3.4 * dt; if (!this.block(x, z)) { q.x = x; q.z = z; } }
            if (!q.pal && (q.tick -= dt) <= 0) { q.tick = .3; this.around(q.x, q.z, q.r, q.mul, { knock: .1 }); }
        }
        this.storms = this.storms.filter(q => q.t < q.dur);
        this.marks = this.marks.filter(m => (m.t += m.f || m.by ? slow : dt) < m.dur);
    }
    /* 손이 닿는 곳에 떨어진 장비·물약·열쇠: 가까운 차례로. 자리가 없어 못 줍는 것은 뒤로 */
    spoils() {
        const p = this.p, far = l => hypot(l.x - p.x, l.z - p.z), no = l => l.it ? this.h.bag.length >= BAG : !!l.pot && p.pot > this.most;
        return this.loot.filter(l => !l.gold && l.t > .6 && far(l) < 2.4 && this.clear(p.x, p.z, l.x, l.z)).sort((a, b) => no(a) - no(b) || far(a) - far(b));
    }
    /* 그 가운데 첫 번째를 주움 */
    grab() {
        const p = this.p, h = this.h, l = !this.town && !this.over && p.st !== 'dead' && this.spoils()[0];
        if (!l) return false;
        if (l.it) { if (h.bag.length >= BAG) { this.say('full'); return false; } this.keep(l.it); }
        else if (l.pot) { if (p.pot > this.most) { this.say('brim'); return false; } p.pot++; this.say('pot'); }
        else { if (this.crew) this.out.push(['key']); this.gotKey(); }
        this.loot = this.loot.filter(q => q !== l);
        return true;
    }
    /* 손이 닿는 것을 모두 주움. 몇 개를 주웠는지 */
    grabAll() { let n = 0; for (let k = this.spoils().length; k > 0; k--) { const l = this.spoils()[0]; if (!l || l.it && this.h.bag.length >= BAG && n || l.pot && this.p.pot > this.most && n || !this.grab()) break; n++; } return n; }
    /* 장비를 가방에 넣음. 처음 보는 전설이면 도감에도 */
    keep(it) {
        const h = this.h, was = h.codex.length;
        h.bag.push(it); this.found.push(it);
        this.say('take', { it });
        if (it.rar > 1) this.did('rare');
        if (note(h, it)) { this.stat(); this.say('codex', { it, set: (was / 5 | 0) < (h.codex.length / 5 | 0) }); }
    }
    pickup(dt) {
        const p = this.p, h = this.h, F = this.F;
        const dead = p.st === 'dead';
        if (dead && !this.crew) return;                              // 함께 할 때는 쓰러져 있어도 문과 상자를 돌봄
        if (!dead) for (const l of this.loot) {
            l.t += dt;
            if (l.t < .55) { const q = l.t / .55; l.x = l.fx + (l.tx - l.fx) * q; l.z = l.fz + (l.tz - l.fz) * q; l.y = sin(q * PI) * 1.3; continue; }
            l.y = 0;
            if (!l.gold) continue;      // 금화만 저절로 끌려옴. 나머지는 grab()
            const d = hypot(l.x - p.x, l.z - p.z);
            if (l.t > .7 && d < 3.2) { const v = min(1, dt * (11 - d * 2)); l.x += (p.x - l.x) * v; l.z += (p.z - l.z) * v; }
            if (d < .8) { l.end = true; h.gold += l.gold; if (this.s.u.has('greed')) p.rich = 4; this.say('gold', { n: l.gold }); }
        }
        this.loot = this.loot.filter(l => !l.end);
        for (const q of F.props) {
            if (q.used || q.k !== 'chest' && q.k !== 'altar') continue;
            const near = hypot(q.x - p.x, q.z - p.z);
            if (q.k === 'chest' && !this.guest && this.near(q.x, q.z, 2.1) && !this.foes.some(f => f.elite === 'guard' && f.hp > 0)) { if (this.crew) this.out.push(['chest', F.props.indexOf(q)]); this.opened(q); }
            if (q.k === 'altar' && !dead && near < 2.3 && (p.hp < this.s.hp * .7 || p.pot < 2)) { q.used = true; p.hp = this.s.hp; p.mp = this.s.mp; p.pot = max(p.pot, this.most); this.say('altar', { p: q }); }
        }
        if (this.open) return;
        const gate = r => !dead && F.gate.some(([x, y]) => hypot((x + .5) * CELL - p.x, (y + .5) * CELL - p.z) < r);
        if (this.key && !this.guest && (gate(3) || this.crew && F.gate.some(([x, y]) => this.near((x + .5) * CELL, (y + .5) * CELL, 3)))) { if (this.crew) this.out.push(['gate']); this.ungate(); }
        else if (!this.key && (this.nag = (this.nag || 0) - dt) <= 0 && gate(2.6)) { this.nag = 6; this.say('locked'); }
    }
    gotKey() { if (this.key) return; this.key = true; this.goal = max(1, this.goal); this.loot = this.loot.filter(l => !l.key || l.end); this.say('key'); }
    ungate() { this.open = true; this.flowAt = -1; this.goal = max(2, this.goal); this.say('gate'); }
    /* 상자가 열림: 나오는 것은 저마다 자기 몫 */
    opened(q) {
        q.used = true;
        this.say('chest', { p: q });
        this.did('chest');
        const lv = this.lvl, R = this.r;
        this.later.push([.5, () => { for (const rar of [2, R() < min(.7, .28 * this.luck) ? 3 : 2, 1]) this.toss(q.x, q.z, { it: makeItem(R, lv, { rar, deep: this.ab ? 3 : this.deep }) }); for (let i = 0; i < 5; i++) this.toss(q.x, q.z, { gold: round((14 + (R() * 12 | 0)) * this.gain * (this.T ? 4 : 1)) }); }]);
    }
    /* 손이 끌어당긴 만큼을 모아 주인에게 알림 */
    tug(f, dx, dz) { const l = this.up.find(q => q[0] === 'shift' && q[1] === f.id); if (l) { l[2] += dx; l[3] += dz; } else this.up.push(['shift', f.id, dx, dz]); }
    explore() {
        const p = this.p, c = (p.z / CELL | 0) * this.F.W + (p.x / CELL | 0);
        if (c === this.exAt) return;
        this.exAt = c;
        this.look(p.x, p.z);
    }
    /* 그 자리에서 보이는 칸을 지도에 적음 */
    look(px, pz) {
        const F = this.F, x = px / CELL | 0, y = pz / CELL | 0;
        for (let b = -6; b <= 6; b++) for (let a = -6; a <= 6; a++) { const u = x + a, v = y + b; if (u < 0 || v < 0 || u >= F.W || v >= F.H || a * a + b * b > 40 || this.seen[v * F.W + u]) continue; if (F.g[v * F.W + u] && this.clear(px, pz, (u + .5) * CELL, (v + .5) * CELL)) this.seen[v * F.W + u] = 1; }
    }

    /* ───────── 장비 ───────── */
    sell(it) { const n = this.town ? priceOf(it) : breakOf(it); this.h.gold += n; this.h.bag = this.h.bag.filter(q => q !== it); return n; }
    wear(it) { const h = this.h, i = h.bag.indexOf(it), old = h.gear[it.slot]; if (i < 0) return; if (old) h.bag[i] = old; else h.bag.splice(i, 1); h.gear[it.slot] = it; this.stat(); }
}
Object.assign(Sim.prototype, brain, crew);
export { pick };
