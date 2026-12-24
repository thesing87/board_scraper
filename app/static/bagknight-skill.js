// 배낭 기사: 필살기와 딱 맞춰 구르기. 숫자는 bagknight-rules.js의 ULT·FURY, 그리기는 bagknight-scene.js
// - 때릴수록 차고(hero.fury 0~1), 다 차면 단추(E)로 씀. 쓰는 동안(hero.ult)에는 맞지 않고, 무기는 쉼
'use strict';
Object.assign(play, {
    /* 내 무기들이 1초에 주는 피해: 필살기의 세기 */
    might() { return this.arms.reduce((n, a) => n + a.hit * (a.do === 'orbit' ? 1.4 : Math.min(3, a.many)) / a.cd, 0); },
    /* e를 d만큼 때렸을 때 차는 만큼 */
    charge(e, d) { this.fill(Math.min(1, d / e.max) * (e.boss ? FURY.boss : e.big ? FURY.big : FURY.mob)); },
    fill(n) {
        const h = this.hero, was = h.fury;
        if (h.ult || was >= 1) return;
        h.fury = Math.min(1, was + n);
        if (h.fury >= 1) SFX.ready();
        hud.fury(h.fury);
    },
    /* 맞기 직전에 구름: 한 번 구를 때 한 번. 잠깐 느려지고 필살기가 크게 참 */
    neat() {
        const h = this.hero;
        if (h.neat || h.roll <= 0 || h.hp <= 0 || this.ph !== 'fight') return;
        h.neat = true;
        h.inv = Math.max(h.inv, h.roll + .25);
        this.slow = .3;
        this.fill(FURY.dodge);
        SFX.neat();
        fx.num(h.x, h.y - 46, '딱!', '#a6ecff', 2);
        this.mark.push({ k: 'ring', x: h.x, y: h.y - 14, r: 30, t: .3, f: '#8fdcff' });
    },
    /* 단추를 눌렀을 때 */
    skill() {
        const h = this.hero;
        if (!live || busy() || h.hp <= 0 || h.ult || this.ended) return;
        if (h.fury < 1) { toast(`${ULT[this.who].n}: 적을 때릴수록 차요`, 1500); SFX.no(); return; }
        if (this.ph !== 'fight' || !this.foes.length) { toast('적이 있을 때 쓸 수 있어요', 1300); return; }
        const U = ULT[this.who];
        h.fury = 0;
        h.roll = h.swing = 0;
        h.inv = Math.max(h.inv, U.t + .35);
        h.ult = { t: 0, n: 0, a: { hit: this.might() * U.hit, ult: 1 } };
        hud.fury(0);
        SFX[U.pic]();
        buzz(30);
    },
    /* 쓰는 동안 한 장면씩 */
    spell(dt) {
        const h = this.hero, u = h.ult;
        if (!u) return;
        const U = ULT[this.who], was = u.t, hit = (e, kb) => this.hurt(e, u.a.hit, e.x - h.x, e.y - h.y, u.a, kb);
        u.t += dt;
        if (this.who === 'boy') {
            if (u.t > (u.n + .5) * U.t / U.many && u.n < U.many) {      // 돌 때마다 조금씩 끌어당기며 벰
                u.n++;
                for (const e of this.near(h.x, h.y, U.r)) hit(e, Math.hypot(e.x - h.x, e.y - h.y) > 42 ? -40 : 0);
                fx.quake(1.5);
                if (u.n % 2) SFX.spin();
            }
        } else if (this.who === 'helm') {
            if (was < .5 && u.t >= .5) {
                for (const e of this.near(h.x, h.y, U.r)) { hit(e, 220); e.held = e.boss ? .8 : 1.7; e.iced = false; }
                fx.quake(9);
                this.stop = .06;
                SFX.big();
                this.mark.push({ k: 'crack', x: h.x, y: h.y, r: U.r, t: .9, a: rnd(TAU) }, { k: 'ring', x: h.x, y: h.y, r: U.r * .8, t: .3, f: '#ffd98a', flat: true });
                fx.burst(h.x, h.y, ['#d9cdb4', '#8d6f66', '#ffd98a'], 34, 190);
            }
        } else if (was < .3 && u.t >= .3) {      // 하늘로 쏜 화살이 적의 머리 위로 하나씩 떨어짐
            for (let i = 0; i < U.many; i++) this.mark.push({ k: 'rain', t: .5 + i * .075, r: U.r, a: u.a });
        }
        if (u.t >= U.t) h.ult = null;
    },
    /* 화살비 한 발: 떨어지기 직전에 겨눈 적의 자리로 */
    pour(m) {
        if (m.x === undefined && m.t < .5) {
            const l = this.near(this.hero.x, this.hero.y, 260), e = l.length ? pickOne(l) : null, a = this.a;
            m.x = e ? e.x + rnd(-9, 9) : clamp(this.hero.x + rnd(-90, 90), a.x + 8, a.x + a.w - 8);
            m.y = e ? e.y + rnd(-6, 6) : clamp(this.hero.y + rnd(-90, 90), a.y + 14, a.y + a.h - 4);
        }
        if (m.did || m.t > .25) return;
        m.did = true;
        for (const e of this.near(m.x, m.y, m.r - 10)) this.hurt(e, m.a.hit, e.x - m.x || .1, e.y - m.y, m.a, 30);
        fx.burst(m.x, m.y - 2, ['#ffe27a', '#fff', '#c98242'], 4, 70);
        if (Math.random() < .5) SFX.arrow();
    },
});
