// 배낭 기사: 싸움 장면 그리기. 규칙(bagknight-play.js)의 지금 모습을 그대로 그림
'use strict';
Object.assign(play, {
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
        this.gateX.forEach((q, i) => gate(c, this.plan.mood, a.x + a.w * q, a.y + 1, this.gates && this.gates[i] ? PRIZE[this.gates[i].p][0] : null, t));
        for (const [x, y] of this.lamps) {
            if (M.lamp === 'lamp') glow(c, x, y + 16, 40 + Math.sin(t * 2 + x) * 3, M.glow, .45);
            else { glow(c, x, y - 4, 40 + Math.sin(t * 9 + x) * 2, M.glow, .5); flame(c, x, y + 6, t + x, FIRE, .8); }
        }
        for (const m of this.mark) this.warn(c, m, t);
        for (const e of this.foes) this.aim(c, e);
        if (M.halo) {      // 어두운 곳에서는 저마다 둘레가 밝음
            for (const e of this.foes) if (e.st !== 'in') halo(c, e.x, e.y - e.z - e.F.ch * e.zoom, e.boss ? 110 : 40 * e.zoom, M.halo, .3);
            halo(c, h.x, h.y - 22, 56, M.halo, .42);
        }
        const all = [...this.obs.map(o => [o.y, () => this.pillar(c, o, M, t)]), ...this.foes.map(e => [e.y, () => this.foe(c, e, t)]), [h.y, () => this.me(c, h, t)]];
        for (const m of this.mark) if (m.k === 'spike' && m.did) all.push([m.y, () => { const q = m.t / .3; put(c, 'cluster', m.x, m.y + 4, { z: .8, sy: Math.min(1, (1 - q) * 5) * Math.min(1, q * 3 + .2) }); }]);
        if (this.box) all.push([this.box.y, () => this.chestbox(c)]);
        all.sort((p, q) => p[0] - q[0]);
        for (const o of all) o[1]();
        for (const q of this.gems) icon(c, 'gem', q.x, q.y, 15);
        for (const s of this.shots) this.shot(c, s);
        for (const m of this.mark) this.flash(c, m);
        fx.draw(c);
        fx.words(c);
        c.restore();
        hud.hp(h);
        const D = this.foes.find(e => e.boss);
        if (D) this.lifebar(c, D);
        const s = this.stick;
        if (s && finger) { ring(c, s.ox, s.oy, 36 / unit, 'rgba(255, 248, 230, .55)', 3 / unit); disc(c, s.x, s.y, 15 / unit, 'rgba(255, 248, 230, .55)'); }
    },
    pillar(c, o, M, t) {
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
        say(c, D.F.n, X + w / 2 + 8, Y + H + 20, 15, '#ffe9a8');
    },

    /* ───────── 바닥에 미리 알려 주는 자리 ───────── */
    warn(c, m, t) {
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
        if (e.big) ring(c, e.x, e.y, e.r * 1.5 + Math.sin(clock * 5) * 1.5, '#ffd23e', 2.4, e.r * .62);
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
    flash(c, m) {
        const h = this.hero;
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
        const jig = ['set', 'aim', 'raise'].includes(e.st) ? (Math.floor(e.ph * 30) % 2 ? 1 : -1) : 0;
        const pose = {
            dragon: { up: 'f', air: 'f', fall: 'f', aim: 'm', breath: 'm', rain: 'm', dizzy: 'd' },
            golem: { raise: 'm', rain: 'm', smash: 's', aim: 's', dash: 's', dizzy: 'd' },
            king: { set: 'm', fly: 'j', dizzy: 'm' },
        }[e.k]?.[e.st] || '';
        const act = ['fly', 'run', 'dash'].includes(e.st) || e.k === 'bones' && e.st === 'rest' && e.t > .4 || e.k === 'imp' && e.st === 'rest' || e.k === 'shroom' && e.st === 'go' && e.t > 1.85;
        mob(c, e.k, e.x, e.y - up + 2, e.ph, { jig, right: e.right, pose, m: e.st === 'set', act, still: e.st === 'rest', z: e.zoom, white: e.hit > .06 || e.st === 'set' && e.t < .1 ? (e.boss ? .4 : 1) : 0 });
        if (e.k === 'dragon' && e.st === 'breath') { const [x, y] = this.mouth(e); glow(c, x, y, 34, '#ff8a1f', .8); }
        if (e.slow > 0) for (let i = 0; i < 4; i++) { const q = e.ph * 2 + i * 1.57; disc(c, e.x + Math.cos(q) * e.r * 1.2, e.y - 12 + Math.sin(q) * 6 - i * 3, 2, i % 2 ? '#bdf3ff' : '#fff'); }
        if (e.st === 'dizzy') for (let i = 0; i < 4; i++) { const q = t * 5 + i * 1.57; star(c, e.x + (e.k === 'dragon' ? (e.right ? 34 : -34) : 0) + Math.cos(q) * 22, e.y - e.F.top * .84 + Math.sin(q) * 6, 5.5, '#ffd23e', q); }
        if (!e.boss && e.hp < e.max) {
            const y = e.y - tall(e.k) * e.zoom - up - 6, q = Math.max(0, e.hp) / e.max, w = 13 * e.zoom;
            box(c, e.x - w - 2, y, w * 2 + 4, 7, INK, 3.5);
            box(c, e.x - w, y + 2, w * 2 * q, 3, '#ff5a4a', 1.5);
        }
    },
    me(c, h, t) {
        const w = this.who, s = h.side;
        if (h.hp <= 0) { disc(c, h.x, h.y, 22, 'rgba(8, 10, 28, .36)', 6); hero(c, w, h.x, h.y, 'down', 0, s); return; }
        disc(c, h.x, h.y + 1, 13, 'rgba(8, 10, 28, .36)', 4.4);
        if (h.roll > 0) { hero(c, w, h.x, h.y, 'roll', clamp((.32 - h.roll) / .32, 0, 1), s); return; }
        if (h.inv > 0 && h.inv < 1 && Math.floor(h.inv * 14) % 2) return;      // 맞은 뒤 깜빡임
        if (h.inv > RULE.inv - .2) hero(c, w, h.x, h.y, 'hurt', 0, s, h.hold, h.inv > RULE.inv - .09);
        else if (h.swing > 0) hero(c, w, h.x, h.y, h.act, 1 - h.swing / .28, s, h.with);
        else hero(c, w, h.x, h.y, h.walk ? 'walk' : 'idle', h.walk ? h.walk * 9.4 : t, s, h.hold);
        if (!h.guard) return;
        c.globalAlpha = .1 + Math.sin(t * 4) * .04;
        disc(c, h.x, h.y - 21, 27, '#59b8ff', 28);
        c.globalAlpha = .8;
        ring(c, h.x, h.y - 21, 27, '#bfe6ff', 1.8, 28);
        c.globalAlpha = 1;
    },
});
