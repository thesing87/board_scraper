// 주유비의 작은 지도: 지도 그림(OpenStreetMap, 우리 서버가 받아 둔 것 /api/fuel/tile/)을 깔고 값 표시를 얹음.
// 끌기·두 손가락·휠·+/- 단추로 움직임. 위치는 0~1로 편 메르카토르 좌표(x, y)와 배율 z로 기억함
'use strict';

class FuelMap {
    static MIN = 6;
    static MAX = 17;

    // onTap(id): 값 표시를 누름, onMove(): 손으로 움직인 뒤, center: 가운데에 고정된 표시를 둠 (위치 고르기)
    constructor(el, { onTap, onMove, center = false } = {}) {
        this.el = el;
        this.onTap = onTap;
        this.onMove = onMove;
        [this.x, this.y] = FuelMap.pack(37.5665, 126.978);
        this.z = 11;
        this.tiles = new Map();
        this.pins = [];
        this.radius = 0;
        el.innerHTML = '<div class="pane"><div class="tiles" aria-hidden="true"></div><div class="ring" hidden></div><div class="me" hidden></div><div class="pins"></div></div>'
            + (center ? '<div class="aim" aria-hidden="true"></div>' : '')
            + '<div class="zoom"><button type="button" aria-label="지도 크게">+</button><button type="button" aria-label="지도 작게">−</button></div>'
            + '<span class="osm">© OpenStreetMap</span>';
        const q = s => el.querySelector(s);
        this.pane = q('.pane'); this.tileBox = q('.tiles'); this.ring = q('.ring'); this.meEl = q('.me'); this.pinBox = q('.pins');
        const [plus, minus] = el.querySelectorAll('.zoom button');
        plus.addEventListener('click', () => this.zoomTo(Math.floor(this.z + 1.01)));
        minus.addEventListener('click', () => this.zoomTo(Math.ceil(this.z - 1.01)));
        this.listen();
        new ResizeObserver(() => { if (this.want && this.el.clientWidth) this.want(); this.draw(); }).observe(el);
    }

    static pack(lat, lon) {
        return [(lon + 180) / 360, (1 - Math.asinh(Math.tan(lat * Math.PI / 180)) / Math.PI) / 2];
    }

    get at() {
        return { lat: Math.atan(Math.sinh(Math.PI * (1 - 2 * this.y))) * 180 / Math.PI, lon: this.x * 360 - 180 };
    }

    get size() { return 256 * 2 ** this.z; }

    // ---- 보일 곳. 화면에 아직 안 보이는 동안 부르면(폭 0) 보이게 된 뒤에 맞춤
    fit(run) {
        this.want = () => { this.want = null; run(); this.z = Math.min(FuelMap.MAX, Math.max(FuelMap.MIN, this.z)); this.draw(); };
        if (this.el.clientWidth) this.want();
    }

    // 둘레 radius m가 다 보이게
    show(lat, lon, radius) {
        this.fit(() => {
            [this.x, this.y] = FuelMap.pack(lat, lon);
            const px = Math.min(this.el.clientWidth, this.el.clientHeight) / 2 - 14;
            this.z = Math.log2(px * 40075016.686 * Math.cos(lat * Math.PI / 180) / (radius * 256));
        });
    }

    // 여러 곳이 다 보이게
    showAll(points) {
        const all = points.filter(p => p.lat).map(p => FuelMap.pack(p.lat, p.lon));
        if (!all.length) return;
        this.fit(() => {
            const xs = all.map(p => p[0]), ys = all.map(p => p[1]);
            const [l, r, t, b] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
            this.x = (l + r) / 2;
            this.y = (t + b) / 2;
            this.z = Math.min(15, Math.log2(Math.min((this.el.clientWidth - 80) / (r - l || 1e-9), (this.el.clientHeight - 90) / (b - t || 1e-9)) / 256));
            this.y -= 12 / this.size;      // 값 표시가 자리 위로 솟아 있어 조금 내림
        });
    }

    moveTo(lat, lon) {
        this.fit(() => { [this.x, this.y] = FuelMap.pack(lat, lon); });
    }

    setCircle(point, radius, mark) {
        this.circle = point && { p: FuelMap.pack(point[0], point[1]), lat: point[0], mark };
        this.radius = radius || 0;
        this.meEl.hidden = !this.circle || mark === undefined;
        this.meEl.textContent = mark || '';
        this.meEl.classList.toggle('dot', mark === '');
        this.draw();
    }

    // pins: [{id, lat, lon, text, label, cls}] 앞에 있는 것이 먼저 자리를 차지하고, 겹치는 것은 점으로
    setPins(pins, picked) {
        this.pinBox.textContent = '';
        this.pins = pins.filter(p => p.lat).map(p => {
            const el = document.createElement('button');
            el.type = 'button';
            el.dataset.id = p.id;
            el.setAttribute('aria-label', p.label);
            this.pinBox.append(el);
            return { ...p, el, p: FuelMap.pack(p.lat, p.lon) };
        });
        this.pick(picked);
    }

    pick(id) {
        this.picked = id;
        this.draw();
    }

    zoomTo(z, px = this.el.clientWidth / 2, py = this.el.clientHeight / 2) {
        z = Math.min(FuelMap.MAX, Math.max(FuelMap.MIN, z));
        const dx = px - this.el.clientWidth / 2, dy = py - this.el.clientHeight / 2;
        const k = 1 / this.size - 1 / (256 * 2 ** z);
        this.x += dx * k;
        this.y += dy * k;
        this.z = z;
        this.draw();
        if (this.onMove) this.onMove();
    }

    draw() {
        if (this.frame) return;
        this.frame = requestAnimationFrame(() => { this.frame = 0; this.paint(); });
    }

    paint() {
        const W = this.el.clientWidth, H = this.el.clientHeight, S = this.size;
        if (!W) return;
        const sx = x => (x - this.x) * S + W / 2, sy = y => (y - this.y) * S + H / 2;
        // 지도 그림: 또렷한 화면에서는 한 단계 자세한 것을 줄여 씀
        const tz = Math.min(FuelMap.MAX, Math.max(FuelMap.MIN, Math.round(this.z + (devicePixelRatio >= 1.5 ? 1 : 0)))), n = 2 ** tz, T = S / n;
        const need = new Set();
        for (let tx = Math.floor((this.x * S - W / 2) / T); tx * T < this.x * S + W / 2; tx++) {
            for (let ty = Math.floor((this.y * S - H / 2) / T); ty * T < this.y * S + H / 2; ty++) {
                if (tx < 0 || ty < 0 || tx >= n || ty >= n) continue;
                const key = `${tz}/${tx}/${ty}`;
                need.add(key);
                if (this.tiles.has(key)) continue;
                const img = new Image();
                img.alt = '';
                img.draggable = false;
                const t = { img, tz, tx, ty, done: false };
                img.onload = () => { t.done = true; img.style.opacity = 1; this.draw(); };
                img.onerror = () => { t.done = true; this.draw(); };
                img.src = `/api/fuel/tile/${key}.png`;
                this.tiles.set(key, t);
                this.tileBox.append(img);
            }
        }
        const ready = [...need].every(k => this.tiles.get(k).done);
        for (const [key, t] of this.tiles) {
            // 배율이 바뀌면 새 그림이 다 올 때까지 앞의 그림을 늘여서 보임
            if (!need.has(key) && (ready || t.tz === tz)) { t.img.remove(); this.tiles.delete(key); continue; }
            const side = S / 2 ** t.tz;
            t.img.style.cssText = `width:${side + .6}px;height:${side + .6}px;transform:translate(${sx(t.tx / 2 ** t.tz)}px,${sy(t.ty / 2 ** t.tz)}px);z-index:${t.tz === tz ? 1 : 0};opacity:${t.done && t.img.naturalWidth ? 1 : 0}`;
        }
        // 둘레 원과 그 가운데
        const c = this.circle;
        this.ring.hidden = !c || !this.radius;
        if (c) {
            const r = this.radius * S / (40075016.686 * Math.cos(c.lat * Math.PI / 180)), at = `translate(${sx(c.p[0])}px,${sy(c.p[1])}px)`;
            this.ring.style.cssText = `width:${2 * r}px;height:${2 * r}px;margin:${-r}px;transform:${at}`;
            this.meEl.style.transform = at;
        }
        this.paintPins(sx, sy);
    }

    paintPins(sx, sy) {
        const rank = p => p.id === this.picked ? 3 : p.cls.includes('best') ? 2 : p.cls.includes('fav') ? 1 : 0;
        const boxes = [], order = [...this.pins].sort((a, b) => rank(b) - rank(a));     // 고른 곳, 가장 싼 곳, 단골, 나머지는 싼 순
        if (this.circle && !this.meEl.hidden) {
            const x = sx(this.circle.p[0]), y = sy(this.circle.p[1]);
            boxes.push([x - 15, y - 15, x + 15, y + 15]);
        }
        order.forEach((p, i) => {
            const x = sx(p.p[0]), y = sy(p.p[1]), big = p.cls.includes('best') || p.id === this.picked;
            const w = (big ? 36 : 29) + (p.text.length > 5 ? 9 : 0), h = big ? 36 : 30, box = [x - w, y - h, x + w, y + 3];
            const free = big || !boxes.some(b => box[0] < b[2] && b[0] < box[2] && box[1] < b[3] && b[1] < box[3]);
            if (free) boxes.push(box);
            p.el.className = `pin ${p.cls}${p.id === this.picked ? ' on' : ''}${free ? '' : ' dot'}`;
            p.el.textContent = free ? p.text : '';
            p.el.style.transform = `translate(${x}px,${y}px) translate(-50%,${free ? '-100%' : '-50%'})`;
            p.el.style.zIndex = p.id === this.picked ? 999 : free ? 500 - i : 1;
        });
    }

    listen() {
        const pane = this.pane, fingers = new Map();
        let moved = false, start = null;
        const spot = e => { const r = this.el.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
        // 휙 떼면 크롬이 던지기로 여겨 다음 누름을 삼키는 것을 막음. 이러면 click도 안 오므로 값 표시 누름은 pointerup에서
        pane.addEventListener('touchstart', e => e.preventDefault(), { passive: false });
        pane.addEventListener('pointerdown', e => {
            if (e.pointerType === 'mouse' && e.button) return;
            if (!fingers.size) { moved = false; start = { at: spot(e), pin: e.target.closest('.pin') }; }
            fingers.set(e.pointerId, spot(e));
            pane.setPointerCapture(e.pointerId);
        });
        pane.addEventListener('pointermove', e => {
            if (!fingers.has(e.pointerId)) return;
            const before = [...fingers.values()], now = spot(e);
            if (!moved && fingers.size === 1 && Math.hypot(now[0] - start.at[0], now[1] - start.at[1]) < 7) return;
            moved = true;
            fingers.set(e.pointerId, now);
            const after = [...fingers.values()].slice(0, 2), mid = l => [(l[0][0] + l[l.length - 1][0]) / 2, (l[0][1] + l[l.length - 1][1]) / 2];
            const a = mid(before.slice(0, 2)), b = mid(after);
            this.x -= (b[0] - a[0]) / this.size;
            this.y -= (b[1] - a[1]) / this.size;
            if (after.length === 2) {
                const gap = l => Math.hypot(l[0][0] - l[1][0], l[0][1] - l[1][1]) || 1;
                this.zoomTo(this.z + Math.log2(gap(after) / gap(before.slice(0, 2))), b[0], b[1]);
            }
            this.draw();
        });
        const end = e => {
            if (!fingers.delete(e.pointerId) || fingers.size) return;
            if (moved) { if (this.onMove) this.onMove(); }
            else if (e.type === 'pointerup' && this.onTap) this.onTap(start.pin ? start.pin.dataset.id : null);
        };
        pane.addEventListener('pointerup', end);
        pane.addEventListener('pointercancel', end);
        pane.addEventListener('click', e => {      // 자판으로 누름
            const pin = e.target.closest('.pin');
            if (pin && e.detail === 0 && this.onTap) this.onTap(pin.dataset.id);
        });
        pane.addEventListener('dblclick', e => { if (!e.target.closest('.pin')) this.zoomTo(Math.floor(this.z + 1.01), ...spot(e)); });
        pane.addEventListener('wheel', e => {
            e.preventDefault();
            this.zoomTo(this.z - Math.max(-1, Math.min(1, e.deltaY / 240)), ...spot(e));
        }, { passive: false });
    }
}
