// 배낭 기사: 갈림길 지도와 사건 방(떠돌이 상인·대장간·요정 샘). 방을 깰 때마다 지도에서 다음 길을 고름. 지도·방의 종류와 값은 bagknight-rules.js, 카드 모양은 bagknight.js의 chartcard·shopcard·forgecard·springcard
'use strict';
Object.assign(play, {
    /* ───────── 지도 ───────── trail: 이 지역에서 지나온 칸들. 지도가 없던 때 저장한 모험이면 모르는 칸은 -1(어디로든 갈 수 있음) */
    path(step) { const l = step ? (this.trail || []).slice(-step) : []; while (l.length < step) l.unshift(-1); return l; },
    /* 다음에 갈 수 있는 칸들 */
    ways() {
        const { region, step } = stageOf(this.n + 1), rows = mapOf(this.seed, region);
        return step ? roads(rows, step - 1, this.path(step)[step - 1]) : rows[0].map((_, i) => i);
    },
    chart() {
        const { region, step } = stageOf(this.n + 1);
        this.stick = null;
        chartcard({ region, step, rows: mapOf(this.seed, region), trail: this.path(step), ways: this.ways() });
    },
    go(i) {
        const h = this.hero, { region, step } = stageOf(this.n + 1);
        if (this.ph !== 'door' || this.off || !this.ways().includes(i)) return;
        this.off = true;
        for (const q of this.gems) this.gain(q);      // 바닥에 남은 보석은 챙겨서 떠남
        this.gems = [];
        SFX.take();
        fadeTo(() => {
            if (!live || this.hero !== h) return;
            this.trail = [...this.path(step), i];
            this.prize = mapOf(this.seed, region)[step][i];
            this.stock = null;
            this.enter(this.n + 1);
        });
    },
    unlock() {
        Object.assign(this, { ph: 'door', wares: null, wait: .55 });
    },
    /* 싸움이 없는 동안: 문이 열렸으면 지도를, 사건 방이면 다가갔을 때 그 카드를. 덮은 화면을 닫고 돌아오면 다시 보여 줌 */
    idle(dt) {
        const h = this.hero;
        if (busy() || h.hp <= 0) return;
        if (this.ph === 'door' && !this.off && (this.wait -= dt) < 0 && (!this.gems.length || this.wait < -1.6)) { this.wait = .3; this.chart(); }
        else if (this.ph === 'event') { const o = this.obs[0]; if (Math.hypot(h.x - o.x, (h.y - o.y) * 1.2) < 54) this.visit(); }
    },

    /* ───────── 사건 방 ───────── */
    visit() {
        const k = this.plan.calm, { region } = this.plan;
        this.stick = null;
        if (k === 'spring') { springcard(); return; }
        if (k === 'forge') { forgecard(this.dull(), 0); return; }
        if (!this.stock) {      // [이름, 별, 값, 팔았는지]. 무기 하나, 다른 것 하나, 물약, 별 붙이기
            const cost = (k, s = 0) => Math.round(COSTS[k][region] * (s ? 1.6 : 1) * this.deep.gem), l = pack.loot('arm', region), two = l.slice(1).find(q => q[0] !== 'potion' && THING[q[0]].t !== 'arm') || l[1];
            this.stock = [l[0], two].map(([k, s]) => { s = s || Math.random() < .35 ? 1 : 0; return [k, s, cost('ware', s), 0]; });
            this.stock.push(['potion', 0, cost('potion'), 0], ['star', 0, cost('star'), 0]);
            keep(true);
        }
        shopcard(this.stock, this.gem);
    },
    /* 별을 더 붙일 수 있는 물건들 */
    dull() { return pack.mine().filter(o => o.s < 2); },
    buy(i) {
        const q = this.stock && this.stock[i];
        if (!q || q[3] || this.gem < q[2]) return;
        if (q[0] === 'star') forgecard(this.dull(), q[2]); else this.bag([[q[0], q[1]]], q);
    },
    pay(q) {
        q[3] = 1;
        this.gem -= q[2];
        hud.gem(this.gem);
        SFX.take();
    },
    /* 물건 하나에 별 붙이기. 상인에게서는 값을 내고, 대장간에서는 한 번 그냥 */
    temper(id) {
        const o = this.dull().find(o => o.id === id), q = this.stock && this.stock.find(q => q[0] === 'star');
        if (this.ph !== 'event' || !o || this.plan.calm === 'shop' && (!q || q[3] || this.gem < q[2])) return;
        o.s++;
        const was = this.hero.max;
        this.equip();
        this.hero.hp += Math.max(0, this.hero.max - was);
        SFX.fuse();
        fx.burst(this.hero.x, this.hero.y - 24, ['#ffd23e', '#fff', '#ff9a3a'], 22, 100);
        toast(`${THING[o.k].n}에 별이 붙었어요. ${describe(o)}`, 2800);
        if (this.plan.calm === 'shop') { this.pay(q); keep(true); } else this.pass();
    },
    /* 요정 샘: 하트를 모두 채우거나(full), 이번 모험 동안 하트 하나를 늘림(more) */
    drink(k) {
        const h = this.hero;
        if (this.ph !== 'event' || this.plan.calm !== 'spring') return;
        if (k === 'more') { this.more++; h.base++; this.equip(); h.hp++; } else h.hp = h.max;
        SFX.heal();
        fx.burst(h.x, h.y - 24, ['#8ff6ff', '#fff', '#ff7a6a'], 24, 90);
        this.pass();
    },
    /* 사건 방을 떠남 */
    pass() {
        if (this.ph !== 'event') return;
        this.rooms++;
        this.stock = null;
        this.unlock();
        keep(true);
    },
});
