// 게임 '검은 종'의 함께 하기: 여러 기기의 싸움을 하나로 맞춤. Sim에 붙여 씀 (blackbell-sim.js의 Object.assign). 화면과 연결을 모름 (연결은 blackbell-live.js)
// - 괴물은 한 기기(주인 host)만 움직이고, 나머지(손 guest)는 받은 대로 보여 줌. 내 기사는 언제나 내 기기가 움직임
// - 괴물의 공격은 주인이 "여기를 이렇게 쳤다"고 알리면(cast) 저마다 자기 기사가 맞았는지 봄. 그래서 연결이 늦어도 보이는 대로 피하면 맞지 않음
// - 손이 벤 것은 피해를 주인에게 보냄(up). 주인이 받았다고 할 때까지는 owed에 적어 두고 생명력에서 미리 뺌
// - 떨어지는 장비·금화·경험치는 저마다 자기 기기에서 정함
// - 주인이 나가면 서버가 다음 사람을 주인으로 정하고, 그 기기는 갖고 있던 모습에서 이어서 괴물을 움직임
const { hypot, atan2, abs, max, min, round, exp, sin, cos, random, PI } = Math, TAU = PI * 2;
const turn = (a, b) => { const d = (b - a) % TAU; return d > PI ? d - TAU : d < -PI ? d + TAU : d; };
const CELL = 2, r2 = v => round(v * 100) / 100;
/* 사람이 하나 늘 때마다 괴물의 생명력이 이만큼 늘어남 */
export const MORE = .75;
/* 다른 사람의 망토 색 [이름, 색상, 글자 색]. 수를 바꾸면 blackbell_live.py의 HUES도 함께 */
export const HUES = [['파랑', 212, '#6aaeff'], ['초록', 128, '#79cf77'], ['노랑', 43, '#eec25a'], ['보라', 278, '#bd8cff'], ['청록', 178, '#5cd6ce'], ['분홍', 328, '#ff93c0']];
export const UP = 3, NEAR = 1.9;                       // 일으켜 세우는 데 걸리는 시간(초)과 거리
const QUIET = 2.5;                                      // 초, 이만큼 소식이 없는 사람은 없는 것으로 침
const STS = ['idle', 'run', 'cut', 'spin', 'wave', 'leap', 'land', 'roll', 'ice', 'dead'];
const FST = ['chase', 'wind', 'hit', 'rest', 'idle', 'rise'];
const ACTS = ['', 'slash', 'cast', 'shoot', 'jet', 'pour', 'ring', 'pounce', 'bite', 'cleave', 'quake', 'nova', 'dash', 'toll', 'spit', 'melt', 'knoll', 'hail', 'spikes'];
/* 내 기사에게 일어난 일 가운데 다른 사람 화면에도 보일 것 */
const SHOW = new Set(['wave', 'leap', 'slam', 'bell', 'roll', 'storm', 'shout', 'dawn', 'frost', 'phoenix', 'level', 'potion', 'burst', 'husk', 'melted', 'surf', 'iced', 'ting', 'altar', 'downed', 'risen', 'ring', 'perfect', 'pillar', 'blast', 'rift', 'hook']);
/* 주인이 알리는 일 가운데 다른 기기가 그대로 부르는 것 */
const CASTS = new Set(['area', 'fling', 'gush', 'erupt', 'surge', 'row', 'pour', 'puddle', 'flame']);
const lite = v => typeof v === 'number' ? r2(v) : Array.isArray(v) ? v.map(lite) : v && typeof v === 'object' ? Object.fromEntries(Object.entries(v).filter(([, q]) => q !== undefined && !(q instanceof Set)).map(([k, q]) => [k, lite(q)])) : v;
/* 받은 것 씻기: 글자는 짧게 하고 화면에 그대로 넣어도 되게, 수는 엉뚱한 값을 없앰 */
export function wash(v, deep = 0) {
    if (typeof v === 'number') return Number.isFinite(v) && abs(v) < 4e9 ? v : 0;
    if (typeof v === 'string') return v.slice(0, 6000).replace(/[<>&"']/g, '');
    if (typeof v === 'boolean' || v === null) return v;
    if (deep > 6 || typeof v !== 'object') return null;
    if (Array.isArray(v)) return v.slice(0, 400).map(q => wash(q, deep + 1));
    return Object.fromEntries(Object.entries(v).slice(0, 60).filter(([k]) => /^\w{1,12}$/.test(k) && !(k in Object.prototype)).map(([k, q]) => [k, wash(q, deep + 1)]));
}

const HAMMER = ['hammer', 'mace', 'clap'];                // 둔기로 휘두르는 무기의 모습
/* 다른 사람의 기사 하나 */
export const mate = (id, o = {}) => ({ id, name: '', lv: 1, hue: 0, look: 'sword', shield: '', g: '', r: .45, x: 0, z: 0, a: 0, st: 'idle', t: 0, dur: 1, flip: 0, hp: 1, max: 1, up: 0, vx: 0, vz: 0, giant: 0, dark: 0, safe: 0, chill: 0, hurt: 0, rich: 0, fleet: 0, age: 9, n: -1, far: false, no: 0, s: { reach: 2.2, ms: 5.4, look: 'sword', kind: 'sword' }, ...o });

/* 내 기사의 지금 모습. 받는 쪽은 seen()이 품 */
export function stance(p, s, v) {
    return [round(p.x * 100), round(p.z * 100), round(turn(0, p.a) * 100), STS.indexOf(p.st), round(p.t * 100), round(p.dur * 100), +!!p.flip, max(0, Math.ceil(p.hp)), round(s.hp), round(v[0] * 10), round(v[1] * 10),
        (p.giant > 0 ? 1 : 0) | (p.dark > 0 ? 2 : 0) | (p.safe > .5 ? 4 : 0) | (p.fleet > 0 ? 8 : 0) | (p.rich > 0 ? 16 : 0), round(min(100, p.chill || 0)), round((p.up || 0) * 100), round((p.wide || s.reach) * 100)];
}
/* 다른 기사의 새 모습을 받음 */
export function seen(m, d) {
    if (!Array.isArray(d) || d.length < 15 || d.some(v => !Number.isFinite(v))) return;
    const st = STS[d[3]] || 'idle', t = d[4] / 100, x = d[0] / 100, z = d[1] / 100, jump = hypot(x - m.x, z - m.z) > 4 || m.age > 5;
    m.fresh = st !== m.st || t < m.t - .15 && st !== 'run' && st !== 'idle';                      // 새로 시작한 동작인지
    if (d[7] < m.hp && m.age < 5) m.hurt = 1;
    if (m.fresh && st === 'cut') m.swing = true;
    m.s.reach = d[14] / 100;
    Object.assign(m, { tx: x, tz: z, ta: d[2] / 100, st, t: m.fresh || abs(t - m.t) > .2 ? t : m.t, dur: max(.05, d[5] / 100), flip: d[6], hp: d[7], max: max(1, d[8]), vx: d[9] / 10, vz: d[10] / 10, giant: d[11] & 1 ? max(.5, m.giant) : 0, dark: d[11] & 2, safe: d[11] & 4 ? 1 : 0, fleet: d[11] & 8, rich: d[11] & 16, chill: d[12], up: d[13] / 100, wide: d[14] / 100, age: 0 });
    if (d[11] & 1 && m.giant < 1) m.giant = 1;
    if (jump) { m.x = x; m.z = z; m.a = m.ta; }
}
/* 소식 사이에는 가던 쪽으로 내다보고, 어긋난 만큼은 조금씩 좁힘 */
export function follow(m, dt) {
    m.age += dt; m.t += dt; m.hurt = max(0, m.hurt - dt * 4);
    if (m.tx === undefined) return;
    const q = min(m.age, .22), k = 1 - exp(-dt * 13), x = m.tx + m.vx * q, z = m.tz + m.vz * q;
    m.x += (x - m.x) * k; m.z += (z - m.z) * k; m.a += turn(m.a, m.ta) * k;
}

export const crew = {
    /* 함께 있는 사람이 바뀜. host: 내가 괴물을 움직이는지. L: [{id, …}] 이 층에 함께 온 다른 사람들 */
    band(L, host) {
        const was = this.guest;
        for (const id of [...this.mates.keys()]) if (!L.some(q => q.id === id)) this.mates.delete(id);
        for (const q of L) { const m = this.mates.get(q.id); if (m) Object.assign(m, q); else this.mates.set(q.id, mate(q.id, { ...q, x: this.p.x, z: this.p.z })); }
        for (const m of this.mates.values()) Object.assign(m.s, { look: m.look, kind: HAMMER.includes(m.look) ? 'hammer' : 'sword' });
        this.crew = this.mates.size > 0;
        this.guest = this.crew && !host;
        if (!this.crew) { this.out = []; this.up = []; this.owed = []; }
        if (was && !this.guest) this.inherit();
        if (!this.guest && !this.town) this.swell(1 + MORE * this.mates.size);
    },
    /* 주인을 이어받음: 받아서 보여 주던 괴물을 이제 내가 움직임 */
    inherit() {
        this.owed = []; this.up = [];
        for (const f of this.foes) if (f.hp > 0) { f.net = null; f.kx = f.kz = 0; f.hp = max(1, round(f.hp)); if (f.st === 'hit' || f.st === 'wind') { f.st = 'rest'; f.t = 0; f.dur = .6; this.drop(f); } f.next = max(f.next || 0, .5); }
        this.flowAt = -1;
    },
    /* 사람 수에 맞춰 괴물의 생명력을 늘리거나 줄임 */
    swell(v) {
        if (v === this.many) return;
        const k = v / this.many;
        this.many = v;
        for (const f of this.foes) { f.max = max(1, round(f.max * k)); if (f.hp > 0) f.hp = max(1, round(f.hp * k)); }
    },
    here(m) { return m.age < QUIET && m.g === this.g; },
    /* 서 있는 사람들 (나까지) */
    alive() { const L = this.p.st === 'dead' ? [] : [this.p]; if (this.crew) for (const m of this.mates.values()) if (this.here(m) && m.st !== 'dead') L.push(m); return L; },
    near(x, z, r) { return !this.crew ? hypot(this.p.x - x, this.p.z - z) < r : this.alive().some(q => hypot(q.x - x, q.z - z) < r); },
    /* 괴물이 겨누는 사람: 가까운 쪽. 한번 겨누면 웬만해서는 바꾸지 않음 */
    prey(f) {
        if (!this.crew) return this.p;
        const now = f.aim, ok = now && now.st !== 'dead' && (now === this.p || this.mates.get(now.id) === now && this.here(now));
        if (ok && (f.st === 'wind' || f.st === 'hit' || this.t < (f.aimT || 0))) return now;
        let best = null;
        for (const q of this.alive()) { const d = hypot(q.x - f.x, q.z - f.z) * (q === now ? .7 : 1); if (!best || d < best[0]) best = [d, q]; }
        f.aimT = this.t + (f.big ? 1.6 : .5) + random() * .4;
        return f.aim = best ? best[1] : this.p;
    },

    /* ───────── 알리기 ───────── */
    aloud(f) { const was = this.loud; this.loud = this.crew && !this.guest; try { f(); } finally { this.loud = was; } },
    hush(f) { const was = this.loud; this.loud = false; try { return f(); } finally { this.loud = was; } },
    /* 괴물이 하는 일: 여기서도 하고, 알리는 중이면 다른 기기에서도 똑같이 하게 함 */
    cast(k, ...a) { if (!this.loud) { this[k](...a); return; } this.out.push([k, ...a.map(lite)]); this.hush(() => this[k](...a)); },
    after(t, f) { this.later.push([t, this.crew ? () => this.aloud(f) : f]); },
    heard(e, o) {
        if (this.loud) { if (e !== 'burn' && e !== 'draw') this.out.push(['say', e, lite(o || {})]); return; }
        if (SHOW.has(e)) this.out.push(['by', e, o ? lite({ x: o.x, z: o.z, r: o.r }) : {}]);
    },
    /* 예고 표시. by면 괴물을 따라 돌지 않음 */
    omen(f, m, by) { this.marks.push({ ...m, t: 0, [by ? 'by' : 'f']: f }); if (this.loud) this.out.push(['omen', f.id, lite(m), by ? 1 : 0]); },
    /* 내 기사가 만든 것 (불꽃, 폭풍, 갈라진 땅): 다른 사람에게는 보이기만 함 */
    mine(list, q) { this[list].push(q); if (this.crew) this.out.push(['pal', list, lite({ k: q.k, x: q.x, z: q.z, a: q.a, sp: q.sp, r: q.r, t: 0, life: q.life, dur: q.dur, tide: q.tide, back: q.back })]); },

    /* ───────── 괴물의 공격: 기기마다 자기 기사로 봄 ───────── */
    /* 휘두른 자리: R 닿는 거리(몸의 가운데까지), w 너비(0이면 둥글게), out이면 바깥으로 밀림 */
    area(id, x, z, a, R, w, dmg, push, out) {
        const p = this.p, d = hypot(p.x - x, p.z - z), q = atan2(p.x - x, p.z - z), at = (X, Z) => hypot(X - x, Z - z) < R && (!w || abs(turn(a, atan2(X - x, Z - z))) < w);
        // 구르지 않았으면 맞았을 자리: 딱 맞춰 구름
        if (p.st === 'roll' && !p.fine && at(p.rx, p.rz)) { this.hush(() => this.perfect()); return; }
        if (d < R && (!w || abs(turn(a, q)) < w)) this.hurt(dmg, out ? q : a, { from: this.foes[id], ...(push ? { push } : {}) });
    },
    fling(q) { this.shots.push({ t: 0, ...q }); },
    surge(q) { this.surges.push({ t: 0, ...q }); },
    flame(q) { this.blaze.push({ t: 0, tick: 0, ...q }); },

    /* ───────── 손: 벤 것을 주인에게 ───────── */
    /* 지금까지 벤 것 가운데 주인이 아직 받지 않은 만큼 */
    debt(id) { let n = 0; for (const q of this.owed) n += q.m.get(id) || 0; return n; },
    owe(f, n) {
        let q = this.owed.at(-1);
        if (!q || q.no) this.owed.push(q = { no: 0, at: this.t, m: new Map() });
        q.m.set(f.id, (q.m.get(f.id) || 0) + n);
        f.hp = max(.5, f.hp - n);
    },

    /* ───────── 보내기와 받기 ───────── */
    /* 주인이 보내는 괴물의 모습 */
    snap() {
        const L = [];
        for (const f of this.foes) if (f.hp > 0 && f.st !== 'sleep') {
            const q = [f.id, round(f.x * 50), round(f.z * 50), round(turn(0, f.a) * 50), max(0, FST.indexOf(f.st)), max(0, ACTS.indexOf(f.act)), round(f.t * 50), round((f.dur || 0) * 50), Math.ceil(f.hp), round((f.v || 0) * 10),
                (f.stun > 0 ? 1 : 0) | (f.slow > 0 ? 2 : 0) | (f.burn > 0 ? 4 : 0) | (f.rage > 0 ? 8 : 0) | (f.ice > 0 ? 16 : 0) | (f.weak > 0 ? 32 : 0) | (f.mad ? 64 : 0) | (f.side > 0 ? 128 : 0)];
            if (f.big) q.push(f.call, round(max(0, f.wait) * 50), round((f.weakBy || 0) * 100)); else if (f.weak > 0) q.push(0, 0, round((f.weakBy || 0) * 100));
            L.push(q);
        }
        const u = this.K.way === 'valve' || this.K.way === 'bowl' ? this.F.props.map((q, i) => q.k === this.K.way && !q.used && q.turn > 0 ? [i, round(q.turn * 100), +!!q.on] : null).filter(Boolean) : [], ack = {};
        for (const m of this.mates.values()) ack[m.id] = m.no;
        return { t: r2(this.t), h: [this.goal, this.seals, +this.open, +this.key, this.side, round(this.many * 100)], f: L, k: ack, ...(u.length ? { u } : {}), ...(this.going ? { g: this.going } : {}) };
    },
    /* 보낼 것 한 묶음. no는 연결이 매기는 차례 */
    parcel(no) {
        const o = { e: this.out.splice(0, 150) };
        if (this.town) return {};
        if (this.guest) { if (this.up.length) o.o = this.up.splice(0, 150); const q = this.owed.at(-1); if (q && !q.no) q.no = no; }
        else o.w = this.snap();
        if (!o.e.length) delete o.e;
        return o;
    },
    /* 다른 사람 m이 보낸 한 묶음 */
    hear(m, d) {
        for (const q of Array.isArray(d.e) ? d.e : []) if (Array.isArray(q)) this.told(m, q);
        if (this.guest) { if (d.w && m.host) this.watch(d.w); return; }
        for (const q of Array.isArray(d.o) ? d.o : []) if (Array.isArray(q)) this.asked(m, q);
        m.no = d.n;
    },
    /* 모두에게 온 소식 하나 */
    told(m, [k, ...a]) {
        const f = this.foes[a[0]], q = this.F.props[a[0]], boss = m.host && this.guest;
        if (k === 'by') { if (SHOW.has(a[0])) this.ev.push({ e: a[0], x: m.x, z: m.z, ...a[1], by: m }); return; }
        if (k === 'pal') { const o = a[1]; if (o && ['shots', 'fires', 'storms'].includes(a[0]) && this[a[0]].length < 40) this[a[0]].push({ tick: 0, mul: 0, hit: new Set(), ...o, pal: 1, mine: 1 }); return; }
        if (k === 'palrow') { this.row(a[0], a[1], a[2], min(12, a[3]), { pal: 1 }); return; }
        if (k === 'urn') { if (q && q.k === 'urn' && !q.gone) this.urn(q); return; }
        if (k === 'key') { this.gotKey(); return; }
        if (!boss) return;                                                                 // 여기부터는 주인만 알릴 수 있는 일
        if (k === 'say') { if (typeof a[0] === 'string') this.ev.push({ ...a[1], e: a[0] }); if (a[0] === 'boss') this.goal = max(this.goal, 2); }
        else if (CASTS.has(k)) this[k](...a);
        else if (k === 'omen') { if (f && a[1]) this.omen(f, a[1], a[2]); }
        else if (k === 'born') this.born(...a);
        else if (k === 'die') { if (f && f.hp > 0) this.fell(f, a[1]); }
        else if (k === 'prop') { if (q && !q.gone && !q.used) { q.hp = a[1]; this.prop(q); } }
        else if (k === 'turned') { if (q && !q.used) this.turned(q); }
        else if (k === 'chest') { if (q && !q.used) this.opened(q); }
        else if (k === 'gate') { if (!this.open) this.ungate(); }
        else if (k === 'lose') this.lose();
        else if (k === 'leave') this.depart(a[0]);
    },
    /* 손이 주인에게 부탁한 일 하나 */
    asked(m, [k, i, ...a]) {
        const f = this.foes[i];
        if (k === 'need') { m.need = true; return; }
        if (k === 'key') { if (!this.key && this.K.way === 'key') { this.out.push(['key']); this.gotKey(); } return; }
        if (k === 'prop') { const q = this.F.props[i]; if (q && ['sbell', 'seal', 'chain'].includes(q.k)) this.knock(q); return; }
        if (!f || f.hp <= 0) return;
        if (k === 'hit') { const [n, q, knock, stun, burn, slow, soft] = a; this.deal(f, { n: max(0, n), a: q, k: knock, stun, burn, slow, soft }); this.settle(f, { a: q, soft }); }
        else if (k === 'afflict') { this.afflict(f, a[0] || {}); if (f.st === 'sleep') this.aloud(() => this.wake(f)); }
        else if (k === 'shift') this.push(f, max(-3, min(3, a[0])), max(-3, min(3, a[1])));
    },
    /* 손: 주인이 보낸 괴물의 모습을 받아 적음 */
    watch(w) {
        const [goal, seals, open, key, side, many] = Array.isArray(w.h) ? w.h : [], ack = w.k && w.k[this.me];
        if (Number.isFinite(w.t) && abs(this.t - w.t) > .4) this.t = w.t;
        if (many >= 100 && many < 900) this.swell(many / 100);
        this.side = side ? 1 : 0;
        this.going = Array.isArray(w.g) ? w.g : null;
        // 놓친 소식이 있어도 결국 같아지게 함
        if (seals > this.seals) this.seals = seals;
        if (open && !this.open) { this.lateT = (this.lateT || 0) + 1; if (this.lateT > 12) this.ungate(); } else this.lateT = 0;
        if (this.key && !key && (this.reKey = (this.reKey || 0) + 1) % 15 === 0) this.up.push(['key']);
        if (goal > this.goal && goal < 3) this.goal = goal;
        this.owed = this.owed.filter(q => (!q.no || q.no > ack) && this.t - q.at < 4 && q.at <= this.t + 1);
        for (const q of Array.isArray(w.u) ? w.u : []) { const o = this.F.props[q[0]]; if (o && !o.used) { if (q[2] && !o.on) this.say('hold', { p: o, x: o.x, z: o.z }); o.turn = q[1] / 100; o.on = !!q[2]; } }
        if (!w.u) for (const o of this.F.props) if (o.on && !o.used) { o.on = false; o.turn = 0; }
        const at = this.clock;
        for (const d of Array.isArray(w.f) ? w.f : []) {
            const f = this.foes[d[0]];
            if (!f || f.hp <= 0) continue;
            const x = d[1] / 50, z = d[2] / 50, st = FST[d[4]] || 'chase', act = ACTS[d[5]] || '', t = d[6] / 50, n = f.net, gap = n ? max(.04, at - n.at) : 1, F = d[10];
            f.net = { x, z, a: d[3] / 50, at, vx: n && gap < .5 ? (x - n.x) / gap : 0, vz: n && gap < .5 ? (z - n.z) / gap : 0 };
            if (f.st === 'sleep' || hypot(f.x - x, f.z - z) > 4) { f.x = x; f.z = z; f.a = f.net.a; }
            if (f.st !== st || f.act !== act || t < f.t - .3) { if (f.st === 'wind' && st !== 'hit') this.drop(f); f.st = st; f.act = act; f.t = t; f.got = false; }
            f.dur = d[7] / 50 || 1; f.v = d[9] / 10;
            const hp = max(.5, d[8] - this.debt(f.id)), mine = this.t < (f.myT || 0);
            if (hp < f.hp - .5) f.flash = max(f.flash, .5);
            f.hp = min(hp, f.max);
            f.stun = F & 1 ? .4 : mine ? f.stun : 0; f.slow = F & 2 ? .4 : mine ? f.slow : 0; f.burn = F & 4 ? .4 : mine ? f.burn : 0; f.rage = F & 8 ? .4 : 0; f.ice = F & 16 ? .4 : mine ? f.ice : 0; f.weak = F & 32 ? .4 : mine ? f.weak : 0; f.mad = F & 64 ? 1 : 0; f.side = F & 128 ? 1 : -1;
            if (d.length > 11) { if (f.big) { f.call = d[11]; f.wait = d[12] / 50; } if (d[13]) f.weakBy = d[13] / 100; }
        }
    },
    /* 손: 괴물 하나를 받은 대로 움직임. 몸으로 들이받는 공격은 내 기사와 닿았는지 여기서 봄 */
    puppet(f, dt) {
        f.t += dt;
        if (f.st === 'dead') return;
        f.flash = max(0, f.flash - dt * 6);
        for (const k of ['stun', 'slow', 'burn', 'rage', 'ice', 'weak', 'wait']) f[k] = max(0, (f[k] || 0) - dt);
        const n = f.net, p = this.p;
        if (!n || f.st === 'sleep') return;
        const age = min(.25, this.clock - n.at), k = 1 - exp(-dt * 13);
        f.x += (n.x + n.vx * age - f.x) * k; f.z += (n.z + n.vz * age - f.z) * k; f.a += turn(f.a, n.a) * k;
        if (f.st !== 'hit' || f.got) return;
        const d = hypot(p.x - f.x, p.z - f.z);
        if (f.act === 'dash' && f.t < .7 && d < f.r + 1) f.got = this.hurt(f.dmg * 1.1, f.a, { push: 1.6, from: f });
        if (f.act === 'bite' && f.t < .35 && d < f.r + p.r + .5) f.got = this.hurt(f.dmg, f.a, { from: f });
    },
    /* 불려 나온 괴물이 하나 생김 */
    born(id, k, x, z, room, hard) {
        if (id !== this.foes.length || id > 600 || !this.known(k)) return null;
        const q = this.made({ k, x, z, room, hard }, id, ...this.grow);
        if (this.many !== 1) q.max = q.hp = round(q.hp * this.many);
        Object.assign(q, { lx: x, lz: z, st: 'rise', wait: .9, stun: 0, xp: 3, hard });
        this.foes.push(q);
        this.total = this.foes.length;
        return q;
    },

    /* ───────── 뒤늦게 온 사람에게 이 층의 모습을 통째로 ───────── */
    full() {
        const F = this.F, bits = new Uint8Array(this.seen.length + 7 >> 3), q = this.alive()[0] || this.p;
        this.seen.forEach((v, i) => { if (v) bits[i >> 3] |= 1 << (i & 7); });
        return lite({ x: q.x, z: q.z, t: this.t, key: +this.key, open: +this.open, goal: this.goal, seals: this.seals, side: this.side, many: this.many, dead: this.foes.filter(f => f.hp <= 0).map(f => f.id),
            born: this.foes.slice(F.foes.length).map(f => [f.id, f.k, f.x, f.z, f.room, f.hard || .3]), hp: this.foes.filter(f => f.hp > 0 && f.hp < f.max).map(f => [f.id, f.hp]),
            gone: F.props.map((o, i) => o.gone || o.used && o.k !== 'altar' ? i : -1).filter(i => i >= 0), prop: F.props.map((o, i) => o.hp && !o.gone && (o.k === 'seal' || o.k === 'chain') ? [i, o.hp] : null).filter(Boolean), seen: btoa(String.fromCharCode(...bits)), snap: this.snap() });
    },
    /* 통째로 받은 모습에 맞춤. 내 기사와 내 몫으로 떨어진 물건은 그대로. first면 동료 곁에 섬 */
    sync(d, first) {
        const F = this.F, p = this.p, A = v => Array.isArray(v) ? v : [];
        Object.assign(this, { t: d.t || 0, key: !!d.key, open: !!d.open, seals: d.seals | 0, side: d.side ? 1 : 0, owed: [], up: [] });
        // 불려 나온 괴물은 모두 새로 맞춤 (잠깐 끊긴 사이 저마다 다르게 불러냈을 수 있음)
        this.foes.length = min(this.foes.length, F.foes.length);
        for (const q of A(d.born)) this.born(...q);
        const gone = new Set(A(d.dead));
        for (const f of this.foes) if (f.hp <= 0 && !gone.has(f.id)) Object.assign(f, { hp: f.max, st: 'chase', act: '', t: 0, net: null });
        if (d.many >= 1 && d.many < 9) this.swell(d.many);
        for (const i of A(d.dead)) { const f = this.foes[i]; if (f && f.hp > 0) { Object.assign(f, { hp: 0, st: 'dead', t: 99 }); this.drop(f); } }
        for (const [i, v] of A(d.hp)) { const f = this.foes[i]; if (f && f.hp > 0) f.hp = max(1, min(f.max, v)); }
        for (const i of A(d.gone)) { const q = F.props[i]; if (q) { if (q.k === 'sbell') { q.hp = 0; q.used = true; } else if (q.hp) q.gone = true; else q.used = true; } }
        for (const [i, v] of A(d.prop)) if (F.props[i] && F.props[i].hp) F.props[i].hp = v;
        try { const b = atob(d.seen || ''); for (let i = 0; i < this.seen.length; i++) if (b.charCodeAt(i >> 3) >> (i & 7) & 1) this.seen[i] = 1; } catch { /* 지도는 걸으며 다시 그림 */ }
        if (this.key) this.loot = this.loot.filter(l => !l.key);
        else if (this.K.way === 'key' && !this.open && !this.loot.some(l => l.key)) { const f = this.foes.find(q => q.elite === 'key'); if (f && f.hp <= 0) this.toss(f.x, f.z, { key: 1 }); }      // 열쇠지기는 쓰러졌는데 아직 아무도 줍지 않음
        this.goal = max(this.goal, d.goal | 0);
        if (this.goal >= 3 && !this.exitAt) this.way();
        if (d.snap) this.watch(d.snap);
        if (first && Number.isFinite(d.x) && Number.isFinite(d.z)) {
            const e = this.spot(d.x, d.z); p.x = p.lx = d.x; p.z = p.lz = d.z;
            if (!this.block(e.x, e.z) && hypot(e.x - d.x, e.z - d.z) < 3) { p.x = e.x; p.z = e.z; }
            this.fit(p); p.gx = p.x; p.gz = p.z; p.safe = 2;
        }
        this.flowAt = -1;
        this.lava(9);
        this.ready = true;
    },

    /* ───────── 쓰러짐과 일으켜 세우기, 함께 나가기 ───────── */
    /* 내가 쓰러져 있는 동안: 동료가 곁에 서 있으면 차오름. 셈은 쓰러진 사람의 기기가 함 */
    fallen(dt) {
        const p = this.p, by = this.crew && this.alive().find(m => hypot(m.x - p.x, m.z - p.z) < NEAR);
        p.up = max(0, min(1, (p.up || 0) + dt * (by ? 1 / UP : -.5)));
        if (by && p.up >= 1) {
            p.up = 0; p.hp = round(this.s.hp * .5); p.mp = max(p.mp, round(this.s.mp * .4)); p.chill = 0; p.safe = 2.2;
            this.set('idle', 1);
            this.say('risen', { x: p.x, z: p.z, n: by.name });
        }
    },
    lose() { if (this.over) return; this.p.st = 'dead'; this.over = 'lose'; this.say('lose'); },
    /* 주인: 모두 쓰러졌는지, 모두 문 앞에 모였는지 */
    judge(dt) {
        const L = this.alive(), E = this.exitAt;
        this.wipe = L.length ? 0 : (this.wipe || 0) + dt;
        if (this.wipe > 1) { this.out.push(['lose']); this.lose(); return; }
        if (!E) { this.going = null; return; }
        let n = 0;
        for (const q of L) { const d = hypot(q.x - E.x, q.z - E.z); if (d > 3.4) q.far = true; if (d < 2.6 && q.far) n++; }
        if (!n || !L.length) { this.goT = 0; this.going = null; return; }
        this.goT = (this.goT || 0) + dt;
        const most = n === L.length ? .8 : 12;
        this.going = [n, L.length, max(0, Math.ceil(most - this.goT))];
        if (this.goT < most) return;
        const next = this.ab ? this.onward() : null;
        this.out.push(['leave', next]);
        this.depart(next);
    },
    /* 다 함께 이 층을 떠남. 바닥에 남은 내 몫은 챙겨 감 */
    depart(next) {
        if (this.over || this.gone) return;
        this.gone = true;
        const p = this.p;
        for (const l of this.loot) { if (l.gold) { this.h.gold += l.gold; l.end = true; } else if (l.it && this.h.bag.length < this.room) { this.hush(() => this.keep(l.it)); l.end = true; } else if (l.pot && p.pot < this.most) { p.pot++; l.end = true; } }
        this.loot = this.loot.filter(l => !l.end);
        if (p.st === 'dead') { p.hp = round(this.s.hp * .5); p.st = 'idle'; p.up = 0; }
        this.say('exit', { next });
    },
    /* 손과 주인이 함께 쓰는 한 걸음 */
    crewStep(dt) {
        const p = this.p;
        this.clock += dt;
        if (dt > 0) { const k = 1 - exp(-dt * 16); this.vel[0] += ((p.x - this.px) / dt - this.vel[0]) * k; this.vel[1] += ((p.z - this.pz) / dt - this.vel[1]) * k; }
        this.px = p.x; this.pz = p.z;
        for (const m of this.mates.values()) { follow(m, dt); if (m.swing) { m.swing = false; this.ev.push({ e: 'swing', x: m.x, z: m.z, dark: !!m.dark, by: m }); } }
        if (this.town || !this.crew) return;
        for (const m of this.mates.values()) if (this.here(m)) { const c = (m.z / CELL | 0) * this.F.W + (m.x / CELL | 0); if (c !== m.exAt) { m.exAt = c; this.look(m.x, m.z); } }
        if (p.st === 'dead') this.fallen(dt); else p.up = 0;
        if (!this.guest) this.judge(dt);
    },
};
