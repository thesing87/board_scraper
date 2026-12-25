// 배낭 기사: 가방. 끌어다 칸에 맞춰 넣음. 가방에 든 무기가 싸움에 나가고, 붙어 있는 돌과 룬이 힘을 보탬 (물건 표는 bagknight-rules.js)
'use strict';
const PICKS = 2;             // 방마다 가져갈 수 있는 전리품 수 (모험가의 나침반이 있으면 셋)
const pack = {
    open: false, picks: PICKS, used: 0, items: [], id: 0, cols: 4, rows: 4, sel: null, cell: 50, wares: null, home: {}, power: powerOf({}, 0),

    /* 저장한 모양 [[이름, x, y, 돌림, 별], …] ↔ 가방 속 물건 */
    load(list, home, power) {
        Object.assign(this, { items: [], sel: null, home, power, cols: power.cols, rows: power.rows });
        for (const [k, x, y, r, s] of list) this.put(k, x, y, r, s);
    },
    dump() { return this.mine().map(o => [o.k, o.x, o.y, o.r, o.s]); },
    put(k, x, y, r = 0, s = 0, own = true) {
        const o = { id: ++this.id, k, x, y, r, s, own, was: own };
        this.items.push(o);
        return o;
    },
    mine() { return this.items.filter(o => o.own); },
    size(o) { const [w, h] = GEAR[o.k]; return o.r ? [h, w] : [w, h]; },
    cells(o, x = o.x, y = o.y) {
        const [w, h] = this.size(o), l = [];
        for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) l.push([x + i, y + j]);
        return l;
    },
    fits(o, x, y) {
        const full = new Set(this.mine().filter(p => p !== o).flatMap(p => this.cells(p).map(q => q.join())));
        return this.cells(o, x, y).every(([i, j]) => i >= 0 && j >= 0 && i < this.cols && j < this.rows && !full.has(i + ',' + j));
    },
    /* 붙어 있는 물건들 */
    next(o) {
        const a = this.cells(o);
        return this.mine().filter(p => p !== o && this.cells(p).some(([x, y]) => a.some(([i, j]) => Math.abs(i - x) + Math.abs(j - y) === 1)));
    },
    /* 들어갈 빈자리. 필요하면 돌려서 */
    room(o) {
        for (const r of [o.r, 1 - o.r]) {
            const was = o.r;
            o.r = r;
            for (let y = 0; y < this.rows; y++) for (let x = 0; x < this.cols; x++) if (this.fits(o, x, y)) return [x, y];
            o.r = was;
        }
        return null;
    },
    /* 가방에 든 도움 물건의 힘: 모두 더하거나(sum) 가장 큰 것 */
    all(k) { return this.mine().filter(o => o.k === k); },
    sum(k) { return this.all(k).reduce((n, o) => n + BOOST[k][o.s], 0); },
    /* 가방을 싸움에서 쓸 무기로 바꿈 */
    arms() {
        const glove = this.sum('glove'), glass = this.sum('glass');
        return this.mine().filter(o => THING[o.k].hit).sort((p, q) => p.y - q.y || p.x - q.x).map(o => {
            const T = THING[o.k], by = this.next(o), n = k => by.filter(p => p.k === k).reduce((v, p) => v + p.s + 1, 0);
            const stone = by.filter(p => p.k === 'stone').reduce((v, p) => v + BOOST.stone[p.s], 0);
            return {
                k: o.k, id: o.id, do: T.do, r: T.r, many: T.many || 1, cd: T.cd / (1 + glass), t: rnd(.1, .5), hit: T.hit * STAR[o.s] * (1 + this.power.dmg) * (1 + stone + glove), ...T.x,
                burn: (T.burn || 0) + n('fire'), ice: (T.ice || 0) + n('ice'), storm: (T.storm || 0) + n('storm'), venom: (T.venom || 0) + n('venom'),
            };
        });
    },

    /* ── 전리품 ── 문에서 고른 종류 둘에 다른 것 하나. 처음 방은 지금 무기와 합쳐지는 룬이 꼭 나오고, 대장은 별이 붙은 것만 [[이름, 별], …] */
    loot(kind, region) {
        const n = this.power.wares + this.picks - PICKS, of = t => shuffle(Object.keys(THING).filter(k => THING[k].t === t && opened(k, this.home)));
        const hands = this.mine().flatMap(o => MIX.filter(m => m[0] === o.k)).map(m => m[1]).filter(k => opened(k, this.home));      // 지금 무기와 짝이 되는 룬
        const rune = () => { const l = of('rune'); return hands.length && Math.random() < .5 ? [pickOne(hands), ...l].filter((k, i, a) => a.indexOf(k) === i) : l; };
        const bag = { arm: of('arm'), rune: rune(), gear: of('gear') }, take = t => bag[t].shift(), any = shuffle(['arm', 'rune', 'gear'].filter(t => t !== kind));
        let l;
        if (kind === 'first') { const m = hands.length ? pickOne(hands) : 'fire', a = bag.arm.find(k => !this.all(k).length); l = [a, m, bag.rune.find(k => k !== m), take('gear')]; }
        else if (bag[kind]) l = [take(kind), take(kind), take(any[0]), take(any[1])];
        else l = [take('arm'), take('rune'), take('gear'), take(pickOne(['arm', 'rune', 'gear']))];
        l.push(...shuffle(Object.values(bag).flat()).slice(0, 1));
        return l.filter(Boolean).slice(0, n).map(k => [k, kind === 'boss' || Math.random() < [0, .14, .28][region] ? 1 : 0]);
    },

    /* wares가 없으면 정리만. price가 있으면 상인에게서 사는 것 */
    show(wares, done, price = 0) {
        Object.assign(this, { open: true, done, wares, price, got: 0, used: 0, items: this.mine(), sel: null });
        for (const o of this.items) o.was = true;
        for (const [k, s] of wares || []) this.put(k, 0, 0, 0, s, false);
        $('pack').classList.add('on');
        $('table').innerHTML = '<div id="grid"></div><div id="shelf"><span></span></div>';
        this.fit();
    },
    close() { this.open = false; $('pack').classList.remove('on'); },
    many() { return this.picks > PICKS ? '세' : '두'; },
    /* 새로 넣은 수. 합쳐서 사라진 것(used)도 셈: 합치고 나서 더 가져가거나, 산 것을 값 없이 가져가지 않게 */
    took() { return this.used + this.items.filter(o => o.own && !o.was).length; },

    /* ── 놓기 ── */
    fit() {
        const w = Math.min(stage.clientWidth, 460) - 56, h = stage.clientHeight;
        this.two = wide;
        this.cell = Math.floor(Math.min((wide ? 420 : w) / this.cols, wide ? (h - 190) / this.rows : (h - 334) / (this.rows + 2.1), wide ? 88 : 74));
        this.lay();
    },
    lay() {
        const t = $('table'), s = this.cell, gw = this.cols * s, gh = this.rows * s, wares = this.items.filter(o => !o.own), area = o => this.size(o)[0] * this.size(o)[1], big = [...wares].sort((p, q) => area(q) - area(p));
        const sw = this.two ? 300 : Math.max(gw, Math.min(stage.clientWidth, 460) - 56), sh = this.two ? Math.min(gh - 30, s * 3) : s * 1.9;
        let u = s, spots;
        for (; u > 14; u--) {      // 전리품이 선반에 다 들어갈 때까지 조금씩 작게
            const X = Math.floor((sw - 8) / u), Y = Math.floor(sh / u), used = new Set();
            spots = new Map();
            for (const o of big) {
                const [w, h] = this.size(o);
                find: for (let y = 0; y + h <= Y; y++) for (let x = 0; x + w <= X; x++) {
                    const l = this.cells(o, x, y).map(q => q.join());
                    if (l.some(q => used.has(q))) continue;
                    l.forEach(q => used.add(q));
                    spots.set(o, [x, y]);
                    break find;
                }
            }
            if (spots.size === wares.length) break;
        }
        const W = this.two ? gw + 34 + sw : sw, sx = this.two ? gw + 34 : 0, sy = this.two ? 0 : gh + 26;
        this.gx = this.two ? 0 : Math.round((W - gw) / 2);
        this.ware = u;
        const used = Math.max(0, ...wares.map(o => (spots.get(o) || [0])[0] + this.size(o)[0])) * u, pad = Math.round((sw - used) / 2);
        for (const o of wares) { const [x, y] = spots.get(o) || [0, 0]; o.px = sx + pad + x * u; o.py = sy + 6 + y * u; }
        t.style.width = W + 'px';
        t.style.height = (this.two ? Math.max(gh, sh + 34) : gh + 26 + sh + 34) + 'px';
        Object.assign($('shelf').style, { left: sx + 'px', top: sy + 'px', width: sw + 'px', height: sh + 34 + 'px' });
        $('shelf').firstChild.textContent = wares.length ? '두고 갈 것은 여기에' : '버릴 것을 여기로 끌어 놓으세요';
        const G = $('grid'), key = `${s}/${this.cols}/${this.rows}`;
        Object.assign(G.style, { left: this.gx + 'px', width: gw + 'px', height: gh + 'px' });
        if (G.dataset.key !== key) {
            G.dataset.key = key;
            G.innerHTML = Array.from({ length: this.cols * this.rows }, (_, i) => `<i style="left:${i % this.cols * s}px;top:${Math.floor(i / this.cols) * s}px;width:${s}px;height:${s}px"></i>`).join('');
        }
        t.querySelectorAll('.thing').forEach(e => { if (!this.items.some(o => o.id == e.dataset.id)) e.remove(); });
        for (const o of this.items) this.tile(o);
        this.links();
    },
    tile(o) {
        const t = $('table'), u = o.own ? this.cell : this.ware, key = `${o.k}${o.r}${o.s}${u}`, [w, h] = this.size(o);
        let e = t.querySelector(`[data-id="${o.id}"]`);
        if (!e) {
            e = document.createElement('div');
            e.className = 'thing';
            e.dataset.id = o.id;
            e.setAttribute('role', 'button');
            e.tabIndex = 0;
            t.appendChild(e);
            this.grab(e, o);
        }
        if (e.dataset.key !== key) { e.dataset.key = key; e.innerHTML = img(o.k) + stars(o.s); this.pose(e, o, u); }
        Object.assign(e.style, { width: w * u + 'px', height: h * u + 'px', left: (o.own ? this.gx + o.x * u : o.px) + 'px', top: (o.own ? o.y * u : o.py) + 'px' });
        e.classList.toggle('sel', this.sel === o);
        e.setAttribute('aria-label', THING[o.k].n + (o.s ? ` 별 ${o.s}개` : ''));
        o.el = e;
    },
    pose(e, o, u) {
        const v = e.firstChild, [w, h] = GEAR[o.k];
        v.style.width = w * u * .94 + 'px';
        v.style.height = h * u * .94 + 'px';
        v.style.transform = `translate(-50%, -50%)${o.r ? ' rotate(90deg)' : ''}`;
    },

    /* ── 합치기 ── 붙어 있는 짝 [남는 것, 사라지는 것, 새 이름, 새 별]. 같은 물건 둘이 먼저 */
    pairs() {
        const l = [], gone = new Set(), mine = this.mine();
        const add = (a, b, k, s) => { l.push([a, b, k, s]); gone.add(a).add(b); };
        for (const o of mine) if (o.s < 2 && !gone.has(o)) { const p = this.next(o).find(p => p.k === o.k && p.s === o.s && !gone.has(p)); if (p) add(o.was || !p.was ? o : p, o.was || !p.was ? p : o, o.k, o.s + 1); }
        for (const [a, b, r] of MIX) for (const o of mine) if (o.k === a && !gone.has(o)) { const p = this.next(o).find(p => p.k === b && !gone.has(p)); if (p) add(o, p, r, Math.min(2, o.s + p.s)); }
        return l;
    },
    /* 힘이 이어진 곳: 푸른 점, 합쳐질 짝은 빛나는 금색 점 */
    links() {
        const t = $('table'), s = this.cell, pairs = this.pairs(), dot = (o, p, mix) => {
            const [a, b] = this.cells(o).flatMap(a => this.cells(p).map(b => [a, b])).find(([a, b]) => Math.abs(a[0] - b[0]) + Math.abs(a[1] - b[1]) === 1), e = document.createElement('i');
            e.className = 'joint' + (mix ? ' mix' : '');
            e.style.left = this.gx + (a[0] + b[0] + 1) / 2 * s + 'px';
            e.style.top = (a[1] + b[1] + 1) / 2 * s + 'px';
            t.appendChild(e);
        };
        t.querySelectorAll('.joint').forEach(e => e.remove());
        for (const o of this.mine()) if (THING[o.k].aura) for (const p of this.next(o)) if (THING[p.k].hit && !pairs.some(q => q.includes(o) && q.includes(p))) dot(o, p);
        for (const [a, b] of pairs) dot(a, b, true);
        this.about(pairs);
    },
    about(pairs = this.pairs()) {
        const o = this.sel, n = this.took(), mine = k => this.all(k).length ? 0 : 1, l = o ? MIX.filter(m => (m[0] === o.k || m[1] === o.k) && opened(m[0], this.home) && opened(m[1], this.home)).sort((p, q) => mine(p[0]) - mine(q[0])).slice(0, 2) : [];      // 이것으로 만들 수 있는 새 무기 둘까지. 룬이면 지금 가진 무기의 것부터
        fill($('packtop'), `<h2>${this.price ? '떠돌이 상인' : this.wares ? '전리품' : '가방 정리'}</h2><p>${this.price ? `가방에 넣으면 보석 <b>${num(this.price)}</b>개를 내요` : this.wares ? `${this.many()} 개까지 가방에 넣을 수 있어요 <b>${n}/${this.picks}</b>` : '자리를 바꾸거나 버릴 수 있어요'}</p>`);
        fill($('about'), o
            ? `<span><b>${THING[o.k].n}${stars(o.s)}</b><small>${describe(o)}${l.length ? `. <em>${l.map(m => m[0] === o.k ? `${THING[m[1]].n}을 붙이면 ${THING[m[2]].n}` : `${THING[m[0]].n}에 붙이면 ${THING[m[2]].n}`).join(', ')}</em>` : ''}</small></span><span class="acts">${GEAR[o.k][0] !== GEAR[o.k][1] ? '<button type="button" class="btn" data-c="turn">돌리기</button>' : ''}<button type="button" class="btn" data-c="${o.own ? 'drop' : 'take'}">${o.own ? '빼기' : '넣기'}</button></span>`
            : `<span><b>붙이면 힘이 생겨요</b><small>숫돌과 룬은 무기 옆 칸에, 같은 물건은 둘씩 붙여 두세요.${finger ? ' 물건을 누르면 설명이 나와요.' : ' 끌면서 R을 누르면 돌아가요.'}</small></span>`);
        fill($('packmix'), this.price && pairs.some(([a, b]) => !a.was || !b.was) ? '사서 합치기' : '합치기');
        $('packmix').disabled = !pairs.length;
        $('packmix').classList.toggle('glow', !!pairs.length);
        fill($('packgo'), this.price ? (n ? '사기' : '사지 않기') : this.wares && !n ? '그냥 떠나기' : '떠나기');
    },

    /* ── 단추 ── */
    act(k) {
        const o = this.sel;
        if (!o) return;
        SFX.tap();
        if (k === 'turn') this.turn(o);
        else if (k === 'drop') this.drop(o);
        else { const q = this.room(o); if (q) this.take(o, ...q); else { toast('넣을 자리가 없어요. 자리를 바꿔 보세요'); SFX.no(); } }
    },
    take(o, x, y) {
        if (!o.was && !o.own && this.took() >= this.picks) { toast(`${this.many()} 개까지만 가져갈 수 있어요`); SFX.no(); return false; }
        Object.assign(o, { own: true, x, y });
        this.sel = o;
        SFX.put();
        this.lay();
        return true;
    },
    drop(o) {
        if (THING[o.k].hit && this.mine().filter(p => THING[p.k].hit).length < 2) { toast('무기는 하나 있어야 해요'); SFX.no(); this.lay(); return; }
        o.own = false;
        SFX.put();
        this.lay();
    },
    turn(o) {
        o.r = 1 - o.r;
        if (o.own) {
            const q = [[0, 0], [-1, 0], [0, -1], [1, 0], [0, 1], [-2, 0], [0, -2], [-1, -1]].map(([i, j]) => [o.x + i, o.y + j]).find(q => this.fits(o, ...q));
            if (!q) { o.r = 1 - o.r; toast('돌릴 자리가 없어요'); SFX.no(); return; }
            [o.x, o.y] = q;
        }
        this.lay();
    },
    press() { if (this.spin) this.spin(); else if (this.sel) this.turn(this.sel); },

    /* ── 끌기 ── */
    grab(e, o) {
        let d = null;
        const at = ev => { const r = $('table').getBoundingClientRect(); return [ev.clientX - r.left, ev.clientY - r.top]; }, s = () => this.cell;
        const spot = () => { const [w, h] = this.size(o); return [Math.round((d.x - this.gx - w * s() / 2) / s()), Math.round((d.y - h * s() / 2) / s())]; };
        const over = () => {
            const [x, y] = spot(), [w, h] = this.size(o);
            return x > -w && y > -h && x < this.cols && y < this.rows && d.x > this.gx - s() * .6 && d.x < this.gx + this.cols * s() + s() * .4 && d.y < this.rows * s() + s() * .3;
        };
        const paint = () => {
            const [w, h] = this.size(o), [x, y] = spot(), ok = this.fits(o, x, y) && (o.own || o.was || this.took() < this.picks);
            Object.assign(e.style, { width: w * s() + 'px', height: h * s() + 'px', left: d.x - w * s() / 2 + 'px', top: d.y - h * s() / 2 + 'px' });
            const on = over() ? new Set(this.cells(o, x, y).filter(([i, j]) => i >= 0 && j >= 0 && i < this.cols && j < this.rows).map(([i, j]) => j * this.cols + i)) : new Set();
            [...$('grid').children].forEach((q, i) => { q.className = on.has(i) ? (ok ? 'ok' : 'no') : ''; });
        };
        e.addEventListener('pointerdown', ev => {
            ev.preventDefault();
            try { e.setPointerCapture(ev.pointerId); } catch (x) { /* 이미 뗀 손가락 */ }
            const [x, y] = at(ev);
            d = { sx: x, sy: y, x, y, r: o.r, lift: ev.pointerType === 'touch' ? 38 : 0 };      // 손가락에 가리지 않게 조금 위에 보임
            if (this.sel !== o) { this.sel = o; for (const p of this.items) p.el.classList.toggle('sel', p === o); this.about(); SFX.tap(); }
        });
        e.addEventListener('pointermove', ev => {
            if (!d) return;
            const [x, y] = at(ev);
            if (!d.on && Math.hypot(x - d.sx, y - d.sy) < 7) return;
            if (!d.on) {
                d.on = true;
                e.classList.add('drag');
                $('table').querySelectorAll('.joint').forEach(q => q.remove());
                this.pose(e, o, s());
                this.spin = () => { o.r = 1 - o.r; this.pose(e, o, s()); paint(); };
            }
            d.x = x;
            d.y = y - d.lift;
            paint();
        });
        const end = ev => {
            if (!d) return;
            const was = d, q = was.on && ev.type !== 'pointercancel' ? { at: spot(), over: over() } : null;
            d = null;
            this.spin = null;
            e.classList.remove('drag');
            e.dataset.key = '';
            [...$('grid').children].forEach(q => { q.className = ''; });
            if (!q) { if (was.on) o.r = was.r; this.lay(); return; }
            if (!q.over) { if (o.own) this.drop(o); else this.lay(); }
            else if (!this.fits(o, ...q.at)) { SFX.no(); o.r = was.r; this.lay(); }
            else if (o.own) { [o.x, o.y] = q.at; SFX.put(); this.lay(); }
            else if (!this.take(o, ...q.at)) this.lay();
            if (o.own && !this.fits(o, o.x, o.y)) { o.r = was.r; this.lay(); }
        };
        e.addEventListener('pointerup', end);
        e.addEventListener('pointercancel', end);
        e.addEventListener('contextmenu', ev => { ev.preventDefault(); if (this.spin) this.spin(); });
        e.addEventListener('keydown', ev => { if (ev.key !== 'Enter') return; if (this.sel === o) this.act(o.own ? 'drop' : 'take'); else { this.sel = o; this.lay(); } });
    },

    /* 붙어 있는 짝을 모두 합침. 새로 넣은 것이 들어갔으면 그만큼 이미 가져간 것으로 침 */
    merge() {
        const made = [];
        for (let l = this.pairs(), n = 0; l.length && n < 6; l = this.pairs(), n++) for (const [a, b, k, s] of l) {
            this.used += !a.was + !b.was;
            this.items = this.items.filter(o => o !== b);
            Object.assign(a, { k, s, was: true });
            if (!made.includes(a)) made.push(a);
        }
        return made.filter(o => this.items.includes(o));
    },
    /* '합치기': 가방은 열어 둠. 빈칸에 더 넣거나 자리를 바꿀 수 있게 */
    mix() {
        const made = this.merge();
        if (!made.length) return;
        this.sel = made[0];
        SFX.fuse();
        this.lay();
        for (const { el } of made) { el.classList.remove('made'); void el.offsetWidth; el.classList.add('made'); }      // 이어서 또 합쳐도 다시 빛나게
        toast(`${THING[made[0].k].n}${made[0].s ? ` 별 ${made[0].s}개` : ''} 완성!`, 1300);
    },
    /* '떠나기': 짝이 남아 있어도 합치지 않고 그대로 */
    go() {
        this.got = this.took();
        SFX.tap();
        this.items = this.mine();
        this.close();
        this.done();
    },
};
/* 끌고 난 바로 뒤의 누르기는 click이 안 생길 때가 있어서, 손을 떼는 순간 누른 것으로 침 */
{
    let from = null, at = -1e9;
    const hit = e => e.target.closest('#packmix, #packgo, [data-c]'), act = b => b.id === 'packmix' ? pack.mix() : b.id ? pack.go() : pack.act(b.dataset.c);
    $('pack').addEventListener('pointerdown', e => { from = hit(e); });
    $('pack').addEventListener('pointerup', e => {
        const b = from;
        from = null;
        if (!b || b.disabled || !b.isConnected) return;
        const r = b.getBoundingClientRect();
        if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) return;
        at = performance.now();
        act(b);
    });
    $('pack').addEventListener('click', e => { const b = hit(e); if (b && !b.disabled && performance.now() - at > 500) act(b); });
}
