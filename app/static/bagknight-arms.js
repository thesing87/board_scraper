// 배낭 기사: 나중에 더한 무기의 움직임(땅을 치는 철퇴, 돌아오는 부메랑, 둘레를 도는 책, 눈보라, 불바닥)과 대장의 유물. 숫자는 bagknight-rules.js의 THING·RELIC, 그리기는 bagknight-scene.js
// - 무기: play.fire가 a.do 이름 그대로 부름. 날아가는 것은 shots에 go(한 장면씩 움직이는 함수 이름)를 적어 둠
// - 유물: 대장을 이기면(깊이 2부터는 떠날 때도) 셋 가운데 하나를 고름. 가방 자리는 안 차지하고 그 모험이 끝날 때까지 함께함
'use strict';
Object.assign(play, {
    /* ───────── 철퇴 ───────── 앞의 땅을 넓게 침. sky 번개가 떨어지는 수, roll 앞으로 굴러가는 불길의 세기 */
    slam(a, flat) {
        const h = this.hero, c = Math.cos(flat), s = Math.sin(flat), x = h.x + c * a.r * .55, y = h.y + s * a.r * .5, R = a.r * .8;
        SFX.thud();
        this.mark.push({ k: 'thud', x, y, r: R, t: .34, f: a.burn ? '#ff9a2a' : a.sky ? '#ffd23e' : '#ffe9c0' });
        for (const q of this.near(x, y, R)) this.hurt(q, a.hit, q.x - h.x, q.y - h.y, a, 230);
        this.stop = .05;
        fx.quake(3);
        fx.burst(x, y, ['#d9cdb4', '#8d6f66', '#fff3dc'], 10, 110);
        if (a.sky) for (const q of shuffle(this.near(h.x, h.y, 150)).slice(0, a.sky)) {
            const Y = this.chest(q);
            this.mark.push({ k: 'bolt', x: q.x + rnd(-26, 26), y: Y - 150, X: q.x, Y, t: .2 });
            this.hurt(q, a.hit * .5, q.x - h.x, q.y - h.y, {}, 20);
            SFX.zap();
        }
        if (a.roll) this.shots.push({ me: 1, go: 'roller', k: 'wave', x, y, vx: c * 165, vy: s * 150, r: 18, t: 1, a: { ...a, hit: a.hit * a.roll }, hit: new Set() });
    },
    /* 굴러가는 불길: 지나가는 길의 적을 한 번씩 */
    roller(s, dt) {
        const A = this.a;
        s.x += s.vx * dt;
        s.y += s.vy * dt;
        for (const e of this.near(s.x, s.y, s.r)) if (!s.hit.has(e)) { s.hit.add(e); this.hurt(e, s.a.hit, s.vx, s.vy, s.a, 90); }
        if (s.x < A.x + 4 || s.x > A.x + A.w - 4 || s.y < A.y + 6 || s.y > A.y + A.h) s.t = 0;
    },

    /* ───────── 부메랑 ───────── 나갈 때 한 번, 돌아올 때 한 번. leap이면 적 사이를 튕겨 다님 */
    rang(a, flat, up) {
        const h = this.hero;
        SFX.rang();
        for (let i = 0; i < a.many; i++) this.shots.push({ me: 1, go: 'rangs', k: 'rang', x: h.x, y: h.y - 13, an: up + (i - (a.many - 1) / 2) * .42, v: 430, spin: rnd(TAU), t: 4, a, left: a.leap || 0, hit: new Set() });
    },
    rangs(s, dt) {
        const h = this.hero, A = this.a, to = (x, y, v) => { const dx = x - s.x, dy = y - s.y, l = Math.hypot(dx, dy) || 1, q = Math.min(l, v * dt); s.x += dx / l * q; s.y += dy / l * q; return l; };
        s.spin += dt * 19;
        if (s.left) {
            if (!s.aim || s.aim.hp <= 0) s.aim = this.near(s.x, s.y + 14, 170).find(e => e !== s.last) || (s.last && s.last.hp > 0 && s.last.boss ? s.last : null);      // 대장 혼자면 제자리에서 여러 번
            if (!s.aim) s.left = 0;
            else if (to(s.aim.x, this.chest(s.aim), 400) < s.aim.r + 8 && (s.rest = (s.rest || 0) - dt) <= 0) {
                const e = s.last = s.aim;
                s.aim = null;
                s.left--;
                s.rest = .12;
                this.mark.push({ k: 'bolt', x: e.x - 14, y: this.chest(e) - 12, X: e.x + 12, Y: this.chest(e) + 8, t: .14 });
                this.hurt(e, s.a.hit, e.x - s.x || 1, e.y - s.y, s.a, 40);
            }
            if (!s.left) s.back = true;
            return;
        }
        if (s.back) { s.v = Math.min(430, s.v + 900 * dt); if (to(h.x, h.y - 13, s.v) < 14) s.t = 0; }
        else {
            s.x += Math.cos(s.an) * s.v * dt;
            s.y += Math.sin(s.an) * s.v * dt;
            s.v -= 650 * dt;
            if (s.v <= 0 || s.x < A.x || s.x > A.x + A.w || s.y < A.y - 24 || s.y > A.y + A.h - 6) { s.back = true; s.v = 60; s.hit.clear(); }
        }
        if (s.a.leap) return;
        for (const e of this.foes) if (e.hp > 0 && e.st !== 'in' && !s.hit.has(e) && Math.hypot(e.x - s.x, this.chest(e) - s.y) < e.r + 10) { s.hit.add(e); this.hurt(e, s.a.hit, e.x - h.x, e.y - h.y, s.a, s.back ? -30 : 60); }
    },

    /* ───────── 눈보라 ───────── 천천히 밀고 나가며 안에 든 적을 자꾸 때림 */
    snow(a, flat) {
        const h = this.hero;
        SFX.snow();
        this.shots.push({ me: 1, go: 'storms', k: 'snow', x: h.x + Math.cos(flat) * 20, y: h.y + Math.sin(flat) * 16, vx: Math.cos(flat) * 74, vy: Math.sin(flat) * 66, r: 36, t: 2.4, next: 2.3, a });
    },
    storms(s, dt) {
        const A = this.a;
        s.x = clamp(s.x + s.vx * dt, A.x + 16, A.x + A.w - 16);
        s.y = clamp(s.y + s.vy * dt, A.y + 16, A.y + A.h - 6);
        if (s.t > s.next) return;
        s.next -= .35;
        for (const e of this.near(s.x, s.y, s.r)) this.hurt(e, s.a.hit, s.vx, s.vy, s.a, 12);
    },

    /* ───────── 책 ───────── 별이 둘레를 돌며 적을 치고 날아오는 것을 지움. fog면 둘레에 안개가 깔림 */
    stars(w) {      // 숨 쉬듯 좁아졌다 넓어져서 바싹 붙은 적도 침
        const h = this.hero, t = w.turn || 0, R = w.r * (.78 + .22 * Math.cos(t * 1.1));
        return Array.from({ length: w.many }, (_, i) => { const q = t + i * TAU / w.many; return [h.x + Math.cos(q) * R, h.y - 14 + Math.sin(q) * R * .8]; });
    },
    orbit(dt) {
        const h = this.hero;
        this.beat = (this.beat || 0) + dt;
        for (const w of this.arms) {
            if (w.do !== 'orbit') continue;
            w.turn = (w.turn || 0) + dt * (w.fog ? 1 : 3.4);
            if (h.ult) continue;
            if (w.fog) {
                if ((w.gas = (w.gas ?? .3) - dt) > 0) continue;
                w.gas = w.cd;
                for (const e of this.near(h.x, h.y, w.r)) this.hurt(e, w.hit, e.x - h.x, e.y - h.y, w, 12);
                continue;
            }
            w.seen = w.seen || new Map();
            for (const [x, y] of this.stars(w)) {
                for (const e of this.foes) if (e.hp > 0 && e.st !== 'in' && (w.seen.get(e) || 0) <= this.beat && Math.hypot(e.x - x, this.chest(e) - y) < e.r + 10) { w.seen.set(e, this.beat + w.cd); this.hurt(e, w.hit, e.x - h.x, e.y - h.y, w, 70); }
                for (const s of this.shots) if (!s.me && s.t > 0 && Math.hypot(s.x - x, s.y - y) < s.r + 9) { s.t = 0; fx.burst(s.x, s.y, ['#fff', w.burn ? '#ffb43a' : '#8ff0ff'], 5, 60); }
            }
        }
    },
    /* 불바닥(용암 도끼): 0.4초마다 */
    pool(m) {
        if (m.t > m.next) return;
        m.next -= .4;
        for (const e of this.near(m.x, m.y, m.r)) this.hurt(e, m.a.hit, e.x - m.x, e.y - m.y, m.a, 0);
    },

    /* ───────── 유물 ───────── */
    has(k) { return this.relics.includes(k); },
    /* 고르는 화면. 고를 셋을 저장해 두어, 나갔다 와도 같은 것이 나옴 */
    altar() {
        if (!this.offer) this.offer = shuffle(Object.keys(RELIC).filter(k => !RELIC[k].hide && !this.relics.some(r => r === k || RELIC[r].was === k))).slice(0, 3);
        this.ph = 'relic';
        this.stick = null;
        keep(true);
        gift(this.offer);
    },
    bless(k) {
        if (this.ph !== 'relic' || !this.offer.includes(k)) return;
        this.relics.push(k);
        this.offer = null;
        this.equip();
        SFX.fuse();
        fx.burst(this.hero.x, this.hero.y - 24, ['#ffd23e', '#fff', '#a6ecff'], 24, 110);
        if (this.plan.boss) this.unlock(); else this.ph = 'fight';
        keep(true);
        toast(`${RELIC[k].n}: ${RELIC[k].d}`, 3000);
    },
    /* 메아리 종: 다섯 번째 공격마다 조금 뒤에 한 번 더 */
    toll(w) { if (this.has('bell') && (this.tolls = (this.tolls || 0) + 1) % 5 === 0) w.echo = .17; },
    echo(w, dt) { if (w.echo > 0 && (w.echo -= dt) <= 0 && this.fire(w)) { SFX.bell(); this.mark.push({ k: 'ring', x: this.hero.x, y: this.hero.y - 14, r: 26, t: .24, f: '#ffd23e' }); } },
    /* 그림자 망토: 구르며 지나간 적을 벰 */
    shade() {
        const h = this.hero;
        for (const e of this.near(h.x, h.y, 24)) if (!h.cut.has(e)) {
            h.cut.add(e);
            this.mark.push({ k: 'arc', x: e.x, y: this.chest(e), an: h.face, r: 24, t: .2, side: h.cut.size % 2 ? 1 : -1, f: ['#fff', '#d9b3ff', '#7a3fd0'] });
            this.hurt(e, this.might() * .55, h.rx, h.ry, {}, 60);
        }
    },
    /* 불새 깃털: 쓰러질 때 한 번 되살아남 */
    rise() {
        const h = this.hero, i = this.relics.indexOf('feather');
        if (i < 0) return false;
        this.relics[i] = 'ash';
        h.hp = Math.min(3, h.max);
        h.inv = 2.4;
        SFX.fuse();
        fx.quake(6);
        fx.burst(h.x, h.y - 16, ['#ff8a1f', '#ffe27a', '#d8341c'], 50, 190);
        this.mark.push({ k: 'ring', x: h.x, y: h.y, r: 110, t: .3, f: '#ff9a2a', flat: true });
        for (const e of this.near(h.x, h.y, 110)) this.hurt(e, this.might() * 2, e.x - h.x, e.y - h.y, { ult: 1 }, 260);
        for (const s of this.shots) if (!s.me) s.t = 0;
        toast('불새 깃털이 다시 일으켜 주었어요', 2200);
        this.equip();
        return true;
    },
    /* 임금의 왕관: 작은 슬라임 둘이 따라다니며 가까운 적에게 뛰어듦 */
    call() { const h = this.hero; this.pets = this.has('crown') ? [-1, 1].map(q => ({ x: h.x + q * 24, y: h.y + 6, z: 0, t: rnd(.2, .8), side: q, d: 1 })) : []; },
    follow(dt) {
        const h = this.hero;
        for (const p of this.pets) {
            p.t -= dt;
            if (!p.jump) {
                if (p.t > 0) continue;
                const e = this.near(p.x, p.y, 230).find(e => !this.pets.some(o => o !== p && o.jump && o.jump.e === e)) || this.near(p.x, p.y, 230)[0], x = e ? e.x : h.x + p.side * 24, y = e ? e.y + 3 : h.y + 6, l = Math.hypot(x - p.x, y - p.y);
                if (!e && l < 26) { p.t = .3; continue; }
                const q = Math.min(1, 95 / l);
                p.jump = { e, x0: p.x, y0: p.y, x: p.x + (x - p.x) * q, y: p.y + (y - p.y) * q, t: 0 };
                if (Math.abs(x - p.x) > 2) p.d = x > p.x ? 1 : -1;
            } else {
                const j = p.jump, q = Math.min(1, (j.t += dt) / .38);
                p.x = lerp(j.x0, j.x, q);
                p.y = lerp(j.y0, j.y, q);
                p.z = Math.sin(q * Math.PI) * 24;
                if (q < 1) continue;
                p.jump = null;
                p.t = rnd(.4, .6);
                const e = this.near(p.x, p.y, 12)[0];
                if (e) { this.hurt(e, this.might() * .13, e.x - p.x || .1, e.y - p.y, {}, 40); fx.burst(p.x, p.y - 8, ['#8fdcff', '#e6fbff'], 5, 70); }
            }
        }
    },
});
