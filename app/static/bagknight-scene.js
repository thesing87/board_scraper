// 배낭 기사: 싸움 장면 그리기. 규칙(bagknight-play.js)의 지금 모습을 그대로 그림
'use strict';
const FALL = { slime: 0, bat: 1, goblin: 1, beetle: .4, shroom: .5, imp: 1, bones: .3 };      // 쓰러지는 괴물이 날아가며 도는 정도
const POW = ['#ffb52e', '#fff8d8'];
Object.assign(play, {
    /* ───────── 보이는 움직임 ───────── 싸움의 셈에는 들지 않고 그리는 데만 쓰는 값 (play.step이 한 장면마다 부름) */
    sway(dt) {
        const h = this.hero, [mx, my] = this.dir(), go = h.hp > 0 && h.roll <= 0 ? Math.min(1, Math.hypot(mx, my)) : 0, dim = k => { h[k] = Math.max(0, h[k] - dt); };
        h.lean += (go * .13 - h.lean) * .16;
        dim('turn');
        dim('land');
        if (h.was && h.was !== h.side) h.turn = .12;
        h.was = h.side;
        if (h.rolled && h.roll <= 0) h.land = .16;
        h.rolled = h.roll > 0;
        if (h.hp <= 0) h.gone = (h.gone || 0) + dt;
        if (h.roll > 0 && (this.tock = !this.tock)) this.ghosts.push({ x: h.x, y: h.y, f: clamp((.32 - h.roll) / .32, 0, 1), side: h.side, t: .2 });
        for (const o of this.pows) o.t -= dt;
        for (const o of this.ghosts) o.t -= dt;
        for (const o of this.fell) {
            const was = o.t;
            o.t += dt;
            if (o.boss) { if (o.t < 1.1 && Math.floor(o.t * 9) !== Math.floor(was * 9)) { fx.burst(o.x + rnd(-34, 34), o.y - rnd(10, FOE[o.k].top * .8), FOE[o.k].col, 10, 120); fx.quake(2.5); } }
            else if (was < .34 && o.t >= .34) fx.puff(o.x + o.d * 46, o.y, '#e9dfc8', 8);
        }
        this.pows = this.pows.filter(o => o.t > 0);
        this.ghosts = this.ghosts.filter(o => o.t > 0);
        this.fell = this.fell.filter(o => o.t < (o.boss ? 2 : 1.05));
        for (const e of this.foes) { e.kt = Math.max(0, (e.kt || 0) - dt); if (e.st !== 'in') e.born = Math.min(1, (e.born || 0) + dt / .32); }
    },
    draw(c) {
        const h = this.hero, a = this.a, t = clock, M = MOOD[this.plan.mood], shake = fx.shake;
        const X = this.W <= VW ? (this.W - VW) / 2 : clamp(h.x - VW / 2, 0, this.W - VW), Y = this.H <= VH ? 0 : clamp(h.y - VH * .52, 0, this.H - VH);
        if (!this.cam) this.cam = [X, Y];
        this.cam[0] += (X - this.cam[0]) * .14;
        this.cam[1] += (Y - this.cam[1]) * .14;
        const cx = this.cam[0] + rnd(-shake, shake) * .6, cy = this.cam[1] + rnd(-shake, shake) * .6;
        c.setTransform(RS, 0, 0, RS, 0, 0);
        box(c, 0, 0, VW, VH, M.void);
        c.save();
        c.translate(-Math.round(cx * RS) / RS, -Math.round(cy * RS) / RS);
        c.drawImage(this.bg, 0, 0, this.W, this.H);
        this.gateX.forEach(q => gate(c, this.plan.mood, a.x + a.w * q, a.y + 1, this.ph === 'door', t));
        for (const [x, y] of this.lamps) {
            if (M.lamp === 'lamp') glow(c, x, y + 16, 40 + Math.sin(t * 2 + x) * 3, M.glow, .45);
            else { glow(c, x, y - 4, 40 + Math.sin(t * 9 + x) * 2, M.glow, .5); flame(c, x, y + 6, t + x, FIRE, .8); }
        }
        for (const m of this.mark) this.warn(c, m, t);
        for (const w of this.arms) if (w.fog && h.hp > 0) this.mist(c, w, t);
        for (const o of this.ghosts) tumble(c, this.who, o.x, o.y, o.f, o.side, o.t * 1.5);
        for (const e of this.foes) this.aim(c, e);
        if (M.halo) {      // 어두운 곳에서는 저마다 둘레가 밝음
            for (const e of this.foes) if (e.st !== 'in') halo(c, e.x, e.y - e.z - e.F.ch * e.zoom, e.boss ? 110 : 40 * e.zoom, M.halo, .3);
            halo(c, h.x, h.y - 22, 56, M.halo, .42);
        }
        const all = [...this.fell.map(o => [o.y - 4, () => this.corpse(c, o)]), ...this.obs.map(o => [o.y, () => this.pillar(c, o, M, t)]), ...this.foes.map(e => [e.y, () => this.foe(c, e, t)]), [h.y, () => this.me(c, h, t)]];
        for (const m of this.mark) if (m.k === 'spike' && m.did) all.push([m.y, () => { const q = m.t / .3; put(c, 'cluster', m.x, m.y + 4, { z: .8, sy: Math.min(1, (1 - q) * 5) * Math.min(1, q * 3 + .2) }); }]);
        if (h.hp > 0) for (const w of this.arms) if (w.do === 'orbit' && !w.fog) for (const [x, y] of this.stars(w)) all.push([y + 14, () => this.orb(c, w, x, y, t)]);
        for (const p of this.pets) all.push([p.y, () => this.pet(c, p)]);
        if (this.box) all.push([this.box.y, () => this.chestbox(c)]);
        all.sort((p, q) => p[0] - q[0]);
        for (const o of all) o[1]();
        for (const q of this.gems) icon(c, 'gem', q.x, q.y, 15);
        for (const s of this.shots) this.shot(c, s);
        for (const m of this.mark) this.flash(c, m);
        for (const o of this.pows) this.pow(c, o);
        fx.draw(c);
        fx.words(c);
        c.restore();
        hud.hp(h);
        const D = this.foes.find(e => e.boss || e.big > 1 && e.st !== 'in');
        if (D) this.lifebar(c, D);
        const s = this.stick;
        if (s && finger) { ring(c, s.ox, s.oy, 36 / unit, 'rgba(255, 248, 230, .55)', 3 / unit); disc(c, s.x, s.y, 15 / unit, 'rgba(255, 248, 230, .55)'); }
    },
    /* 사건 방의 상인·모루·샘 */
    npc(c, o, t) {
        const K = KIND[o.calm], h = { shop: 66, forge: 60, spring: 50 }[o.calm], wait = this.ph === 'event', top = o.y + 10 - h;
        disc(c, o.x, o.y + 4, { shop: 22, forge: 24, spring: 33 }[o.calm], 'rgba(8, 10, 28, .4)', { shop: 7, forge: 8, spring: 12 }[o.calm]);
        if (o.calm !== 'shop') glow(c, o.x, o.y - h * .5, 62, o.calm === 'forge' ? '#ff9a3a' : '#5ff0ff', wait ? .55 + Math.sin(t * 3) * .1 : .2);
        const q = o.calm === 'shop' ? 1 + Math.sin(t * 3.2) * .018 : 1;
        c.save();
        c.translate(o.x, o.y + 10);
        c.scale(2 - q, q);
        icon(c, K[0], 0, -h / 2, h);
        c.restore();
        if (o.calm === 'spring') for (let i = 0; i < 6; i++) { const j = (t * .4 + i / 6) % 1; c.globalAlpha = 1 - j; star(c, o.x + Math.sin(i * 2.4) * 22, o.y - 22 - j * 34, 3.4 * (1 - j * .5), '#d9fdff', t + i); c.globalAlpha = 1; }
        if (o.calm === 'forge') for (let i = 0; i < 5; i++) { const j = (t * .8 + i / 5) % 1; disc(c, o.x - 6 + Math.sin(i * 3.1) * 10 * j, o.y - 40 - j * 26, 1.7 * (1 - j), '#ffd23e'); }
        if (!wait) return;
        say(c, K[1], o.x, top - 8, 13, '#ffe9a8');
        const y = o.y + 26 + Math.abs(Math.sin(t * 4)) * 5;      // 이리로 오라는 표시
        c.globalAlpha = .9;
        line(c, o.x - 7, y + 6, o.x, y, '#ffd23e', 4);
        line(c, o.x, y, o.x + 7, y + 6, '#ffd23e', 4);
        c.globalAlpha = 1;
    },
    pillar(c, o, M, t) {
        if (o.calm) { this.npc(c, o, t); return; }
        disc(c, o.x, o.y + 2, 21, 'rgba(8, 10, 28, .4)', 8);
        put(c, M.prop, o.x, o.y + 7);
        if (M.prop === 'brazier') { glow(c, o.x, o.y - 40, 50, M.glow, .55); flame(c, o.x, o.y - 32, t + o.x, FIRE, 1.6); }
        else if (M.prop === 'cluster') glow(c, o.x, o.y - 22, 46, M.glow, .28 + Math.sin(t * 2) * .06);
    },
    chestbox(c) {
        const b = this.box;
        b.t += .016;
        const up = Math.abs(Math.sin(Math.min(b.t, .8) * 5)) * 10, open = b.t > .55;
        disc(c, b.x, b.y, 20, 'rgba(8, 10, 28, .36)', 6);
        glow(c, b.x, b.y - 16, open ? 60 : 40, '#ffd23e', open ? .8 : .45);
        put(c, open ? 'chest2' : 'chest', b.x, b.y - up);
    },
    /* 대장의 체력: 줄어든 만큼이 잠깐 노랗게 남음 */
    lifebar(c, D) {
        const w = Math.min(VW - 64, 260), X = (VW - w) / 2 + 8, Y = 100 / unit, H = 12, q = Math.max(0, D.hp) / D.max;
        D.lag = Math.max(q, (D.lag ?? 1) - .004);
        box(c, X - 6, Y - 6, w + 12, H + 12, INK, 12);
        box(c, X - 4, Y - 4, w + 8, H + 8, '#e0a93b', 10);
        box(c, X - 2, Y - 2, w + 4, H + 4, INK, 8);
        box(c, X, Y, w, H, '#4a1a2e', 6);
        box(c, X, Y, w * D.lag, H, '#ffd98a', 6);
        box(c, X, Y, w * q, H, '#e8332a', 6);
        box(c, X + 4, Y + 2, w * q - 8, 3, 'rgba(255, 255, 255, .45)', 2);
        icon(c, 'skull', X - 6, Y + H / 2 - 1, 40);
        say(c, D.F.n || REGION[this.plan.region].rival, X + w / 2 + 8, Y + H + 20, 15, '#ffe9a8');
    },

    /* ───────── 바닥에 미리 알려 주는 자리 ───────── */
    warn(c, m, t) {
        if (m.k === 'pool') {      // 용암 도끼가 남긴 불바닥
            const q = Math.min(1, m.t / .5, (2.6 - m.t) / .12), n = 7;
            c.globalAlpha = q;
            disc(c, m.x, m.y, m.r, 'rgba(216, 52, 28, .34)', m.r * .72);
            disc(c, m.x, m.y, m.r * .72, 'rgba(255, 138, 31, .42)', m.r * .52);
            for (let i = 0; i < n; i++) { const a = i * TAU / n + m.r, k = i % 2 ? .75 : .4; flame(c, m.x + Math.cos(a) * m.r * k, m.y + Math.sin(a) * m.r * k * .72 + 3, t + i, FIRE, .75 * q); }
            c.globalAlpha = 1;
            return;
        }
        if (m.k === 'thud') {      // 철퇴로 친 땅
            const q = 1 - m.t / .34, r = m.r * (.55 + .55 * ease(q));
            c.globalAlpha = 1 - q;
            disc(c, m.x, m.y, r, 'rgba(255, 233, 192, .3)', r * .74);
            ring(c, m.x, m.y, r, m.f, 7 * (1 - q) + 1, r * .74);
            c.lineCap = 'round';
            for (let i = 0; i < 7; i++) { const a = i * TAU / 7 + m.r; line(c, m.x + Math.cos(a) * r * .25, m.y + Math.sin(a) * r * .19, m.x + Math.cos(a) * r * .8, m.y + Math.sin(a) * r * .6, INK, 3); }
            c.globalAlpha = 1;
            return;
        }
        if (m.k === 'crack') { this.crack(c, m); return; }
        if (m.k !== 'fall' && m.k !== 'spike') return;
        const ice = m.ice, red = ice ? '40, 190, 255' : '255, 66, 34';
        if (!m.did) {
            const k = clamp(1 - (m.t - .3) / (m.k === 'fall' ? 1 : .5), 0, 1), q = m.t - .3;
            disc(c, m.x, m.y, m.r, `rgba(${red}, .2)`, m.r / 1.3);
            disc(c, m.x, m.y, m.r * k, `rgba(${red}, .5)`, m.r * k / 1.3);
            ring(c, m.x, m.y, m.r, `rgb(${red})`, 2.4, m.r / 1.3);
            if (m.k !== 'fall' || q > .45) return;
            const Y = m.y - q * 520;
            glow(c, m.x, Y, 24, ice ? '#59c8f5' : '#ff8a1f', .7);
            if (ice) put(c, 'cluster', m.x, Y + 14, { z: .7, sy: -1 }); else flame(c, m.x, Y + 6, t, FIRE, 1.7);
        } else if (m.k === 'fall') {
            disc(c, m.x, m.y, m.r * m.t / .3, ice ? '#8fe6ff' : '#ff8a1f', m.r * m.t / .39);
            if (!ice) for (const q of [-9, 0, 9]) flame(c, m.x + q, m.y + 4, t + q, FIRE, 1.6);
        }
    },
    /* 괴물이 무엇을 하려는지: 나타날 자리, 달려올 길, 벨 자리, 내려찍을 자리 */
    aim(c, e) {
        if (e.st === 'in') {
            const q = 1 - e.t / .7, r = 8 + q * e.r;
            ring(c, e.x, e.y, r, '#c08bff', 3, r * .45);
            ring(c, e.x, e.y, r * .6, '#efdcff', 2, r * .27);
            return;
        }
        if (e.big > 1) glow(c, e.x, e.y - e.r, e.r * 3.4, '#ff5a3a', .34 + Math.sin(clock * 4) * .08);
        if (e.big) ring(c, e.x, e.y, e.r * 1.5 + Math.sin(clock * 5) * 1.5, e.big > 1 ? '#ff5a3a' : '#ffd23e', 2.4, e.r * .62);
        if (e.st === 'set' && e.k === 'goblin') this.lane(c, e.x, e.y - 4, e.an, 104);
        if (e.st === 'set' && e.k === 'beetle') this.lane(c, e.x, e.y - 4, e.an, 200);
        if (e.st === 'aim' && e.k === 'golem') for (const o of [-20, 0, 20]) this.lane(c, e.x - Math.sin(e.an) * o, e.y - 6 + Math.cos(e.an) * o, e.an, 230);
        if (e.st === 'raise') for (const q of e.mad ? [-.5, 0, .5] : [-.16, .16]) this.lane(c, e.x, e.y, (e.an ?? 0) + q, 240);
        if (e.st === 'set' && e.k === 'bones') {
            const R = 50 * e.zoom;
            c.save();
            c.translate(e.x, e.y - 2);
            c.scale(e.right ? 1 : -1, .76);
            c.globalAlpha = .35 + .3 * clamp(1 - e.t / .6, 0, 1);
            c.fillStyle = c.strokeStyle = '#ff5a3a';
            c.beginPath(); c.moveTo(0, 0); c.arc(0, 0, R, -1.35, 1.35); c.closePath(); c.fill();
            c.globalAlpha = 1;
            c.lineWidth = 2.4;
            c.beginPath(); c.arc(0, 0, R, -1.35, 1.35); c.stroke();
            c.restore();
        }
        const land = (x, y, r, k) => { disc(c, x, y, r, 'rgba(255, 60, 30, .18)', r * .8); disc(c, x, y, r * k, 'rgba(255, 70, 30, .42)', r * .8 * k); ring(c, x, y, r, '#ff4a2a', 3, r * .8); };
        if (e.k === 'king' && e.tx !== undefined && (e.st === 'fly' || e.st === 'set' && e.t < .35)) land(e.tx, e.ty, 50, e.st === 'fly' ? clamp(1 - e.t / .74, 0, 1) : 0);
        if (e.k !== 'dragon') return;
        if (e.st === 'air' || e.st === 'up') land(e.x, e.y, 56, e.st === 'air' ? clamp(1 - e.t / .95, 0, 1) : 0);
        if (e.st === 'aim') { const [x, y] = this.mouth(e); for (const q of [-.5, 0, .5]) this.lane(c, x, y, e.an + q, 190); }
    },
    /* 흐르는 화살표 */
    lane(c, x, y, an, L) {
        const o = clock * 60 % 16;
        c.save();
        c.translate(x, y);
        c.rotate(an);
        c.lineCap = c.lineJoin = 'round';
        for (let i = 16 + o; i < L; i += 16) {
            c.globalAlpha = clamp(Math.min((i - 10) / 14, (L - i) / 24), 0, 1);
            for (const [f, w] of [[INK, 5], ['#ff5a3a', 3]]) { c.strokeStyle = f; c.lineWidth = w; c.beginPath(); c.moveTo(i - 4, -5); c.lineTo(i + 1, 0); c.lineTo(i - 4, 5); c.stroke(); }
        }
        c.restore();
    },

    /* ───────── 날아가는 것 ───────── */
    shot(c, s) {
        if (s.k === 'rang') {
            const m = PIC[s.a.k], w = 36, h = m ? w * m.naturalHeight / m.naturalWidth : 0, f = s.a.ice ? '#8fe6ff' : s.a.leap ? '#ffd23e' : '#ffffff';
            c.save();
            c.translate(s.x, s.y);
            c.globalAlpha = .3;
            ring(c, 0, 0, 15, f, 4);
            c.globalAlpha = 1;
            c.rotate(s.spin);
            if (m) c.drawImage(m, -w / 2, -h / 2, w, h);
            c.restore();
            if (s.a.leap || s.a.ice) glow(c, s.x, s.y, 24, f, .5);
            return;
        }
        if (s.k === 'wave') {      // 유성 철퇴의 굴러가는 불길
            const an = Math.atan2(s.vy, s.vx), x = -Math.sin(an), y = Math.cos(an) * .8, q = Math.min(1, s.t / .25);
            glow(c, s.x, s.y - 8, 44, '#ff8a1f', .6 * q);
            for (const i of y > 0 ? [-2, -1, 0, 1, 2] : [2, 1, 0, -1, -2]) flame(c, s.x + x * i * 12 + (y ? i % 2 * 6 : 0), s.y + y * i * 8 + 3, clock + i, FIRE, (1.45 - Math.abs(i) * .22) * q);
            return;
        }
        if (s.k === 'snow') {      // 눈보라: 도는 눈발
            const q = Math.min(1, s.t / .3, (2.4 - s.t) / .15), r = s.r;
            c.save();
            c.translate(s.x, s.y - 8);
            c.scale(1, .82);
            c.globalAlpha = .3 * q;
            disc(c, 0, 0, r, '#bdeeff');
            c.lineCap = 'round';
            for (let i = 0; i < 6; i++) { const a = clock * 5 + i * TAU / 6, R = r * (.35 + i % 3 * .26); c.globalAlpha = .75 * q; c.strokeStyle = i % 2 ? '#fff' : '#8fdcff'; c.lineWidth = 3; c.beginPath(); c.arc(0, 0, R, a, a + 1.25); c.stroke(); }
            c.globalAlpha = q;
            for (let i = 0; i < 9; i++) { const a = -clock * 3.4 + i * 2.4, R = r * (.2 + i * .37 % .8); disc(c, Math.cos(a) * R, Math.sin(a) * R, 2.3, '#fff'); }
            c.restore();
            return;
        }
        if (s.k === 'shard') {      // 번개 단검의 번개 조각
            glow(c, s.x, s.y, 22, '#ffd23e', .6);
            c.save();
            c.translate(s.x, s.y);
            c.rotate(s.an);
            c.lineJoin = 'round';
            c.lineWidth = 3;
            c.strokeStyle = INK;
            c.fillStyle = '#ffe766';
            c.beginPath();
            for (const [x, y] of [[12, 0], [0, -5], [1, -1], [-11, -4], [-2, 4], [-1, 1]]) c.lineTo(x, y);
            c.closePath();
            c.stroke();
            c.fill();
            c.restore();
            return;
        }
        if (s.k === 'ball') {
            const [G, A, B, C] = { fire: ['#ff7a1f', '#e8332a', '#ff9a2a', '#fff3b8'], goo: ['#6fe04a', '#2f9e34', '#7be04f', '#f0ffd8'], spore: ['#b06be6', '#7a2fb8', '#c98bff', '#f6e6ff'] }[s.col];
            glow(c, s.x, s.y, s.r * 4.2, G, .55);
            disc(c, s.x, s.y, s.r + 2.6, INK);
            disc(c, s.x, s.y, s.r + 1.4, A);
            disc(c, s.x, s.y, s.r - .3, B);
            disc(c, s.x - 1, s.y - 1, s.r * .48, C);
        } else if (s.k === 'orb') {
            for (let i = 5; i > 0; i--) { c.globalAlpha = .75 - i * .12; disc(c, s.x - s.vx * i * .015, s.y - s.vy * i * .015, 8 - i, i > 3 ? '#e8332a' : '#ff9a2a'); }
            c.globalAlpha = 1;
            glow(c, s.x, s.y, 28, '#ff8a1f', .7);
            for (const [r, f] of [[8.4, INK], [7, '#e8332a'], [5, '#ff9a2a']]) disc(c, s.x, s.y, r, f);
            disc(c, s.x - 1, s.y - 1, 2.6, '#fff3b8');
        } else {
            const x = Math.cos(s.an), y = Math.sin(s.an), { ice, burn, venom } = s.a, T = burn ? '#ff8a1f' : venom ? '#7ddc3a' : ice ? '#59c8f5' : '#ffffff', l = (p, q, f, w) => line(c, s.x + x * p, s.y + y * p, s.x + x * q, s.y + y * q, f, w);
            c.globalAlpha = .35;
            l(-30, -8, T, 3);
            c.globalAlpha = 1;
            l(-12, 8, INK, 5.4);
            l(-11, 4, ice ? '#9fe6ff' : '#c98242', 2.8);
            c.save();
            c.translate(s.x + x * 8, s.y + y * 8);
            c.rotate(s.an);
            c.lineJoin = 'round';
            c.lineWidth = 2.6;
            c.strokeStyle = INK;
            c.fillStyle = ice ? '#a8efff' : '#eef3ff';
            c.beginPath(); c.moveTo(8, 0); c.lineTo(-2, -5); c.lineTo(0, 0); c.lineTo(-2, 5); c.closePath(); c.stroke(); c.fill();
            c.restore();
            l(-12, -9, burn ? '#ff8a1f' : venom ? '#7ddc3a' : '#ff5a5a', 4.4);
        }
    },
    /* 책의 별과 불덩이, 독안개, 왕관을 쓴 작은 슬라임 */
    orb(c, w, x, y, t) {
        glow(c, x, y, w.burn ? 24 : 20, w.burn ? '#ff8a1f' : '#59e0f5', .75);
        if (w.burn) { flame(c, x, y + 7, t + x, FIRE, 1.05); return; }
        star(c, x, y, 9, '#7feaff', t * 4);
        disc(c, x, y, 2.6, '#fff');
    },
    mist(c, w, t) {
        const h = this.hero, r = w.r + 8;
        halo(c, h.x, h.y - 4, r * 1.25, '96, 190, 50', .5);
        for (let i = 0; i < 9; i++) { const a = t * .7 + i * TAU / 9, R = r * (.72 + Math.sin(t * 1.3 + i * 2) * .16); halo(c, h.x + Math.cos(a) * R, h.y - 4 + Math.sin(a) * R * .72, 23 + Math.sin(t * 2 + i) * 4, i % 2 ? '126, 220, 58' : '70, 150, 60', .42); }
    },
    pet(c, p) {
        const m = PIC.pet, H = 21, w = m ? H * m.naturalWidth / m.naturalHeight : H, q = p.jump ? p.jump.t / .38 : 0, j = p.jump ? Math.cos(q * TAU) * .14 : Math.sin(clock * 5 + p.side) * .05;
        disc(c, p.x, p.y + 1, 9 - p.z * .1, 'rgba(8, 10, 28, .34)', 3);
        if (!m) return;
        c.save();
        c.translate(p.x, p.y + 2 - p.z);
        c.scale(p.d * (1 - j), 1 + j);
        c.drawImage(m, -w / 2, -H, w, H);
        c.restore();
    },
    /* 칼자국: 초승달. 앞날은 밝고 뒤로 갈수록 사라짐 */
    moon(c, x, y, r, a0, a1, f, flat = .88, fat = 15) {
        const n = 22;
        c.save();
        c.translate(x, y);
        c.scale(1, flat);
        for (const [w, col, al] of [[1, f[2], .55], [.7, f[1], .9], [.32, f[0], 1]]) {
            c.globalAlpha = al;
            c.fillStyle = col;
            c.beginPath();
            for (let i = 0; i <= n; i++) { const an = a0 + (a1 - a0) * i / n; c.lineTo(Math.cos(an) * r, Math.sin(an) * r); }
            for (let i = n; i >= 0; i--) { const u = i / n, an = a0 + (a1 - a0) * u, q = r - fat * w * Math.sin(Math.pow(u, .8) * Math.PI); c.lineTo(Math.cos(an) * q, Math.sin(an) * q); }
            c.fill();
        }
        c.restore();
    },
    /* 땅이 갈라진 자국: 가운데에서 별 모양으로 뻗었다가 사라짐 */
    crack(c, m) {
        const k = ease(clamp((.9 - m.t) / .16, 0, 1)), r = rng(m.a * 1e6);
        c.save();
        c.translate(m.x, m.y);
        c.scale(1, .72);
        c.globalAlpha = clamp(m.t / .45, 0, 1);
        disc(c, 0, 0, m.r * k, 'rgba(255, 170, 60, .22)');
        c.lineJoin = c.lineCap = 'round';
        const L = Array.from({ length: 9 }, (_, i) => { const a = m.a + i * TAU / 9 + r() * .4, P = [[0, 0]]; for (let j = 1; j < 5; j++) { const q = m.r * k * j / 4 * (.8 + r() * .2), b = a + (r() - .5) * .34; P.push([Math.cos(b) * q, Math.sin(b) * q]); } return P; });
        for (const [f, w] of [[INK, 7], ['#ff9a2a', 3.4], ['#ffe9a0', 1.2]]) { c.strokeStyle = f; c.lineWidth = w; for (const P of L) { c.beginPath(); P.forEach(p => c.lineTo(...p)); c.stroke(); } }
        c.restore();
    },
    /* 때린 자리에 번쩍이는 별 */
    pow(c, o) {
        const q = 1 - o.t / .14, r = o.r * (.5 + .7 * ease(q));
        c.save();
        c.translate(o.x, o.y);
        c.rotate(o.a);
        c.globalAlpha = 1 - q * q;
        POW.forEach((f, n) => { const z = n ? .62 : 1; c.fillStyle = f; c.beginPath(); for (let i = 0; i < 12; i++) { const a = i * TAU / 12, R = r * z * (i % 2 ? .3 : i % 4 ? .7 : 1); c.lineTo(Math.cos(a) * R, Math.sin(a) * R); } c.fill(); });
        c.restore();
    },
    flash(c, m) {
        const h = this.hero;
        if (m.k === 'rain') {
            if (m.x === undefined) return;
            const Y = m.y - Math.max(0, m.t - .25) * 900, k = clamp(m.t / .25, 0, 1);      // 꽂힌 뒤에는 잠깐 남았다가 사라짐
            if (!m.did) { ring(c, m.x, m.y, 9, 'rgba(255, 210, 62, .8)', 2, 4); c.globalAlpha = .5; line(c, m.x, Y - 46, m.x, Y - 14, '#fff3b8', 3); }
            c.globalAlpha = m.did ? k : 1;
            line(c, m.x, Y - 24, m.x, Y, INK, 5.4);
            line(c, m.x, Y - 23, m.x, Y - 3, '#ffd23e', 2.8);
            line(c, m.x, Y - 25, m.x, Y - 20, '#ff5a5a', 4.6);
            c.globalAlpha = 1;
            return;
        }
        if (m.k === 'ring') {
            const r = m.r * (1.15 - m.t * 1.6), fl = m.flat ? 1.3 : 1, k = clamp(m.t / .3, 0, 1);
            c.globalAlpha = k;
            ring(c, m.x, m.y, r, m.f, 2 + 7 * k, r / fl);
            ring(c, m.x, m.y, r * .82, '#fff', 1 + 2 * k, r * .82 / fl);
            c.globalAlpha = 1;
        } else if (m.k === 'bolt') {
            const n = Math.max(3, Math.floor(Math.hypot(m.X - m.x, m.Y - m.y) / 13)), P = [[m.x, m.y]];
            for (let i = 1; i <= n; i++) P.push([lerp(m.x, m.X, i / n) + (i < n ? rnd(-7, 7) : 0), lerp(m.y, m.Y, i / n) + (i < n ? rnd(-7, 7) : 0)]);
            c.lineCap = c.lineJoin = 'round';
            for (const [f, w] of [['rgba(255, 180, 20, .45)', 11], ['#ffc52e', 5.5], ['#fffbe0', 2.4]]) { c.strokeStyle = f; c.lineWidth = w; c.beginPath(); P.forEach(p => c.lineTo(...p)); c.stroke(); }
            glow(c, m.X, m.Y, 26, '#ffd23e', .7);
        } else if (m.k === 'arc') {
            const x = m.x ?? h.x, y = m.y ?? h.y - 14, k = clamp((.2 - m.t) / .11, 0, 1), from = m.an - m.side * 1.3, tail = clamp((.11 - m.t) / .11, 0, 1);
            this.moon(c, x, y, m.r, from + m.side * 2.08 * tail, from + m.side * 2.6 * k, m.f, .88, 17 * (1 - tail * .6));
        } else if (m.k === 'spin') {
            const k = 1 - m.t / .3, a = k * TAU * 1.3;
            this.moon(c, h.x, h.y - 11, m.r, a - 4.4, a, [m.f[0], m.f[0], m.f[1]], .8, 18 * (1 - k * .5));
        } else if (m.k === 'thrust') {      // 창: 앞으로 길게 뻗는 빛
            const k = clamp((.2 - m.t) / .07, 0, 1), R = m.r * k + 8, w = 7 * clamp(m.t / .13, 0, 1);
            c.save();
            c.translate(h.x, h.y - 14);
            c.rotate(m.an);
            for (const [f, q, al] of [[m.f[1], 1, .75], [m.f[0], .5, 1]]) { c.globalAlpha = al; c.fillStyle = f; c.beginPath(); c.moveTo(10, 0); c.quadraticCurveTo(R * .7, -w * q * 1.5, R, 0); c.quadraticCurveTo(R * .7, w * q * 1.5, 10, 0); c.fill(); }
            c.restore();
        }
    },

    /* ───────── 괴물과 나 ───────── */
    foe(c, e, t) {
        if (e.st === 'in') return;
        const up = e.z + (e.F.up ? e.F.up + Math.sin(e.ph * 5) * 3 : 0), big = (e.boss ? 54 : 1.35 * e.r) * (1 - e.z / 260);
        disc(c, e.x, e.y + 1, Math.max(5, big), 'rgba(8, 10, 28, .36)', Math.max(2, big * .32));
        const jig = ['set', 'aim', 'raise'].includes(e.st) && !(e.held > 0) ? (Math.floor(e.ph * 30) % 2 ? 1 : -1) : 0;
        const pose = {
            dragon: { up: 'f', air: 'f', fall: 'f', aim: 'm', breath: 'm', rain: 'm', dizzy: 'd' },
            golem: { raise: 'm', rain: 'm', smash: 's', aim: 's', dash: 's', dizzy: 'd' },
            king: { set: 'm', fly: 'j', dizzy: 'm' },
        }[e.k]?.[e.st] || '';
        const act = ['fly', 'run', 'dash'].includes(e.st) || e.k === 'bones' && e.st === 'rest' && e.t > .4 || e.k === 'imp' && e.st === 'rest' || e.k === 'shroom' && e.st === 'go' && e.t > 1.85;
        const b = this.bend(e);
        c.save();
        c.translate(e.x, e.y);
        c.rotate(b.rot);
        c.scale(b.sx, b.sy);
        mob(c, e.k, 0, 2 - up, e.ph, { jig, right: e.right, pose, m: e.st === 'set', act, still: e.st === 'rest', z: e.zoom, white: e.hit > .06 || e.st === 'set' && e.t < .1 ? (e.boss ? .4 : 1) : 0 });
        c.restore();
        if (e.k === 'dragon' && e.st === 'breath') { const [x, y] = this.mouth(e); glow(c, x, y, 34, '#ff8a1f', .8); }
        if (e.slow > 0) for (let i = 0; i < 4; i++) { const q = e.ph * 2 + i * 1.57; disc(c, e.x + Math.cos(q) * e.r * 1.2, e.y - 12 + Math.sin(q) * 6 - i * 3, 2, i % 2 ? '#bdf3ff' : '#fff'); }
        if (e.held > 0 && e.iced) { c.globalAlpha = .82 * Math.min(1, e.held / .15); put(c, 'cluster', e.x, e.y + 5, { z: .62 * e.r / 11, sy: 1.15 }); c.globalAlpha = 1; }
        else if (e.st === 'dizzy' || e.held > 0) for (let i = 0, n = e.boss ? 4 : 3; i < n; i++) { const q = t * 5 + i * TAU / n; star(c, e.x + (e.k === 'dragon' ? (e.right ? 34 : -34) : 0) + Math.cos(q) * (e.boss ? 22 : 12), e.y - (e.boss ? e.F.top * .84 : tall(e.k) * e.zoom + 4) + Math.sin(q) * (e.boss ? 6 : 3.5), e.boss ? 5.5 : 3.8, '#ffd23e', q); }
        if (!e.boss && e.big < 2 && e.hp < e.max) {
            const y = e.y - tall(e.k) * e.zoom - up - 6, q = Math.max(0, e.hp) / e.max, w = 13 * e.zoom;
            box(c, e.x - w - 2, y, w * 2 + 4, 7, INK, 3.5);
            box(c, e.x - w, y + 2, w * 2 * q, 3, '#ff5a4a', 1.5);
        }
    },
    /* 괴물의 몸짓: 나타날 때 통통, 걸을 때 뒤뚱, 힘을 모을 때 웅크림, 달려들 때 쭉, 맞으면 휘청. 발을 축으로 { sx, sy, rot } */
    bend(e) {
        const b = e.born ?? 1, k = (e.kt || 0) / .3, wob = k * Math.sin((1 - k) * 11 + 1.2), s = e.right ? 1 : -1, soft = e.boss ? .22 : 1;
        const pop = b < 1 ? 1 + Math.sin(b * Math.PI * 1.6) * .28 * (1 - b) : 1, grow = Math.min(1, b / .3 + .01);
        let sx = pop * grow * (1 + .16 * k * soft), sy = (2 - pop) * grow * (1 - .13 * k * soft), rot = (e.kd || 0) * .34 * wob * soft;
        if (e.boss) return { sx, sy, rot };
        if (e.st === 'set') { const q = Math.sin(clamp(1 - e.t / .5, 0, 1) * Math.PI / 2); sx *= 1 + .13 * q; sy *= 1 - .17 * q; rot -= s * .1 * q; }
        else if (e.st === 'run') { sx *= 1.12; sy *= .94; rot += s * .16; }
        else if (e.st === 'fly' && e.k === 'slime') { const q = Math.cos((1 - e.t / .5) * Math.PI) ** 2; sy *= 1 + .26 * q; sx *= 1 - .16 * q; }
        else if (e.st === 'go' && e.F.v && e.k !== 'bat' && !(e.held > 0)) { const w = Math.sin(e.ph * 9); rot += w * .07; sy *= 1 + Math.abs(w) * .05; }
        return { sx, sy, rot };
    },
    /* 쓰러지는 괴물: 맞은 쪽으로 날아가 떨어지고, 납작해졌다가 사라짐. 대장은 그 자리에서 부르르 떨다가 주저앉음 */
    corpse(c, o) {
        const n = o.k + 'd';
        c.save();
        if (o.boss) {
            const q = clamp((o.t - 1.1) / .3, 0, 1), end = clamp((o.t - 1.5) / .5, 0, 1), jig = o.t < 1.1 ? (Math.floor(o.t * 40) % 2 ? 2 : -2) : 0;
            disc(c, o.x, o.y + 1, 54 * (1 - end), 'rgba(8, 10, 28, .34)', 17 * (1 - end));
            c.globalAlpha = 1 - end;
            c.translate(o.x + jig, o.y - o.up * Math.max(0, 1 - o.t * 5));
            c.scale(1 + .06 * q, 1 - .16 * q);
            put(c, n, 0, 2, { flip: o.right, white: o.t < 1.1 && Math.floor(o.t * 9) % 3 === 0 ? .5 : 0 });
            c.restore();
            return;
        }
        const q = clamp(o.t / .34, 0, 1), up = lerp(o.up, 0, q) + Math.sin(q * Math.PI) * 26, land = clamp((o.t - .34) / .16, 0, 1), end = clamp((o.t - .74) / .3, 0, 1), x = o.x + o.d * 46 * ease(q), j = Math.sin(land * Math.PI);
        disc(c, x, o.y + 1, 13 * o.z * (1 - end), 'rgba(8, 10, 28, .3)', 4 * o.z * (1 - end));
        c.globalAlpha = 1 - end;
        c.translate(x, o.y - up);
        if (q < 1) {      // 날아가는 동안: 쭉 늘어나며 돎
            const w = o.t < .07 ? 1 : 0, m = Math.sin(q * Math.PI);
            c.rotate(o.d * FALL[o.k] * lerp(0, .8, q));
            c.scale(1 - .14 * m, 1 + .16 * m);
            if (o.t < .1 || o.k === 'slime') mob(c, o.k, 0, 2, 0, { right: o.right, white: w, z: o.z, still: true }); else put(c, n, 0, 2, { flip: o.d < 0, z: o.z });
        } else { c.scale(1 + .12 * j, 1 - .2 * j); put(c, n, 0, 3, { flip: o.d < 0, z: o.z }); }
        c.restore();
    },
    me(c, h, t) {
        const w = this.who, s = h.side, away = this.shots.some(q => q.k === 'rang'), arm = k => away && THING[k].do === 'rang' ? null : k, o = { lean: h.lean, turn: h.turn / .12, land: h.land / .16 }, shade = (r = 13) => disc(c, h.x, h.y + 1, r, 'rgba(8, 10, 28, .36)', r * .34);
        if (h.hp <= 0) {      // 뒤로 날아가 쓰러짐
            const q = clamp((h.gone || 0) / .3, 0, 1), j = Math.sin(clamp(((h.gone || 0) - .3) / .22, 0, 1) * Math.PI);
            disc(c, h.x, h.y, 22, 'rgba(8, 10, 28, .36)', 6);
            c.save();
            c.translate(h.x - s * 16 * ease(q), h.y - Math.sin(q * Math.PI) * 22);
            if (q < .8) { c.rotate(-s * .9 * q); hero(c, w, 0, 0, 'hurt', 0, s); } else { c.scale(s * (1 + .1 * j), 1 - .2 * j); put(c, w + '-down', 0, 0); }
            c.restore();
            return;
        }
        if (h.ult) { this.trick(c, h, s, o); return; }
        if (h.roll > 0) { const f = clamp((.32 - h.roll) / .32, 0, 1); shade(13 - 3 * Math.sin(f * Math.PI)); tumble(c, w, h.x, h.y, f, s); return; }
        shade();
        if (h.sore > 0 && h.sore < 1 && Math.floor(h.sore * 14) % 2) return;      // 맞은 뒤 깜빡임
        if (h.sore > RULE.inv - .2) hero(c, w, h.x, h.y, 'hurt', clamp((RULE.inv - h.sore) / .2, 0, 1), s, h.hold, { white: h.sore > RULE.inv - .09 });
        else if (h.swing > 0) hero(c, w, h.x, h.y, h.act, 1 - h.swing / h.T, s, arm(h.with), o);
        else hero(c, w, h.x, h.y, h.walk ? 'walk' : 'idle', h.walk ? h.walk * h.v / 8.8 : t, s, arm(h.hold), o);
        if (!h.guard) return;
        c.globalAlpha = .1 + Math.sin(t * 4) * .04;
        disc(c, h.x, h.y - 21, 27, '#59b8ff', 28);
        c.globalAlpha = .8;
        ring(c, h.x, h.y - 21, 27, '#bfe6ff', 1.8, 28);
        c.globalAlpha = 1;
    },
    /* 필살기를 쓰는 모습 */
    trick(c, h, s, o) {
        const U = ULT[this.who], u = h.ult, w = this.who, cy = h.y - 12;
        if (w === 'boy') {
            const a = u.t * 17, k = Math.min(1, u.t / .15, (U.t - u.t) / .2), R = U.r * (.5 + .5 * k);
            disc(c, h.x, h.y + 1, 15, 'rgba(8, 10, 28, .36)', 5);
            c.globalAlpha = .16 * k;
            disc(c, h.x, h.y, R, '#dff2ff', R * .8);
            c.globalAlpha = 1;
            const back = i => this.moon(c, h.x, cy + 6 - i * 13, R * (1 - i * .2), a + i * 2.1 - 3.6, a + i * 2.1, ['#fff', '#dff2ff', '#8fc4ff'], .56, 17);
            back(0);
            const x = Math.cos(a);
            hero(c, w, h.x, h.y - 5 * k, 'spin', .5, s * (Math.sign(x) || 1), h.hold, { turn: 0 });
            back(1);
            back(2);
            if (Math.random() < .8) { const q = rnd(TAU); fx.spark(h.x + Math.cos(q) * R, h.y + Math.sin(q) * R * .7, pickOne(['#fff', '#bfe6ff'])); }
        } else if (w === 'helm') {
            const up = u.t < .5 ? Math.sin(clamp(u.t / .36, 0, 1) * 1.9) * (u.t < .36 ? 1 : (.5 - u.t) / .14) : 0;
            disc(c, h.x, h.y + 1, 13 - 5 * up, 'rgba(8, 10, 28, .36)', 4.4 - 1.6 * up);
            if (u.t < .36) hero(c, w, h.x, h.y, 'jump', u.t / .36, s, h.hold);
            else if (u.t < .5) hero(c, w, h.x, h.y - 51 * (.5 - u.t) / .14, 'slam', 1, s, h.hold);
            else hero(c, w, h.x, h.y, 'slam', (u.t - .5) / .3, s, h.hold);
        } else {
            disc(c, h.x, h.y + 1, 13, 'rgba(8, 10, 28, .36)', 4.4);
            hero(c, w, h.x, h.y, 'cast', u.t / U.t, s, h.hold, o);
            if (u.t < .3) glow(c, h.x + s * 8, h.y - 62, 20 + u.t * 60, '#ffd23e', .7);
            else for (let i = 0; i < 5; i++) { const y = h.y - 60 - (u.t - .3) * 900 - i * 16, x = h.x + s * 8 + (i - 2) * 9; line(c, x, y - 22, x, y, INK, 5); line(c, x, y - 21, x, y - 2, '#ffd23e', 2.6); }
        }
    },
});
