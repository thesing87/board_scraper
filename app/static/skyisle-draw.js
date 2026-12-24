// 구름섬 날씨지기: 그리기. 싸움(skyisle-sim.js의 War)을 보고 지도·친구·먹구름단·날씨·효과를 캔버스에 그림. 그림 목록 PICS와 길은 skyisle-roads.js
'use strict';

const TAU = Math.PI * 2, clamp = (v, a, b) => v < a ? a : v > b ? b : v, lerp = (a, b, t) => a + (b - a) * t;
const WORLD = { w: 384, h: 832, bottom: 794, head: 66 };      // 지도의 크기, 아래로 여기까지 보임, 위로는 맨 위 자리에 선 친구의 머리까지
const TALL = { sun: [50, 60, 70], rain: [54, 62, 70], bolt: [54, 62, 70], snow: [50, 60, 68], wind: [52, 60, 68] };      // 친구의 키 (모습마다)
const LINE = '#2f4a70';
const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
const pic = k => `/skyisle/${k}.${PICS[k][1] || 'webp'}?v=${PICS[k][0]}`;

/* ───────── 그림 불러오기 ───────── */
const IMG = {};
function want(k) {
    if (IMG[k]) return IMG[k].ready;
    const im = IMG[k] = new Image();
    im.src = pic(k);
    return im.ready = im.decode().then(() => { im.ok = true; }, () => { im.bad = true; delete IMG[k]; });
}
const CUT = new Map();      // 쓰는 크기로 미리 줄여 둔 그림 (희게 물들인 것도)
function cut(k, h, white) {
    const px = Math.max(8, Math.round(h * view.z * view.d)), id = k + px + (white ? 'w' : ''), had = CUT.get(id);
    if (had) return had;
    const im = IMG[k];
    if (!im) { want(k); return null; }
    if (!im.ok) return null;
    const c = document.createElement('canvas'), g = c.getContext('2d');
    c.height = px;
    c.width = Math.max(1, Math.round(im.naturalWidth * px / im.naturalHeight));
    g.imageSmoothingQuality = 'high';
    g.drawImage(im, 0, 0, c.width, px);
    if (white) { g.globalCompositeOperation = 'source-atop'; g.fillStyle = white; g.fillRect(0, 0, c.width, px); }
    if (CUT.size > 260) CUT.clear();
    CUT.set(id, c);
    return c;
}

/* ───────── 화면과 지도의 자리 ───────── */
const view = { W: 390, H: 700, d: 1, z: 1, x: 0, y: 0, ground: null, map: '' };
/* 그림판 전체 크기와, 그 안에서 지도를 놓을 곳 (box: x, y, w, h) */
function frameView(c, W, H, d, box, map) {
    const z = map ? Math.min(box.w / WORLD.w, box.h / (WORLD.bottom + WORLD.head - Math.min(...ROADS[map].pads.map(p => p[1])))) : 1;
    if (view.d * view.z !== d * z) CUT.clear();
    Object.assign(view, { W, H, d, z, x: box.x + (box.w - WORLD.w * z) / 2, y: box.y + box.h - WORLD.bottom * z, box });
    if (c.width !== Math.round(W * d) || c.height !== Math.round(H * d)) { c.width = Math.round(W * d); c.height = Math.round(H * d); }
    view.map = map;
    view.ground = null;
}
const toWorld = (x, y) => [(x - view.x) / view.z, (y - view.y) / view.z];
const toScreen = (x, y) => [x * view.z + view.x, y * view.z + view.y];
/* 지도를 한 번만 그려 둠. 지도보다 넓은 화면은 흐린 지도로 채움 */
function ground() {
    if (view.ground) return view.ground;
    const im = IMG['m-' + view.map];
    if (!im || !im.ok) { want('m-' + view.map); return null; }
    const { W, H, d, z, x, y } = view, c = document.createElement('canvas'), g = c.getContext('2d');
    c.width = Math.round(W * d);
    c.height = Math.round(H * d);
    g.scale(d, d);
    g.imageSmoothingQuality = 'high';
    const w = WORLD.w * z, h = WORLD.h * z;
    if (x > w * .3 || y > 0) {
        const s = Math.max(W / w, H / h) * 1.06;
        g.filter = `blur(${22 * d}px)`;
        g.drawImage(im, (W - w * s) / 2, (H - h * s) / 2, w * s, h * s);
        g.filter = 'none';
        g.fillStyle = 'rgba(38, 66, 110, .2)';
        g.fillRect(0, 0, W, H);
        g.shadowColor = 'rgba(20, 40, 80, .5)';
        g.shadowBlur = 26 * d;
    } else if (x > 0) for (const at of [x + 1, x + w * 2 - 1]) {      // 좁은 틈은 지도를 거울처럼 뒤집어 이어서 메움
        g.save();
        g.translate(at, 0);
        g.scale(-1, 1);
        g.drawImage(im, 0, y, w, h);
        g.restore();
    }
    g.drawImage(im, x, y, w, h);
    return view.ground = c;
}

/* ───────── 효과 ───────── */
const fx = {
    l: [], nums: [], shake: 0, flash: 0,
    clear() { this.l = []; this.nums = []; this.shake = this.flash = 0; },
    add(k, o, T) { if (this.l.length < 170) this.l.push({ k, t: 0, T, ...o }); },
    bits(x, y, colors, n = 7, v = 60, g = 120) { for (let i = 0; i < n; i++) { const a = Math.random() * TAU, q = v * (.4 + Math.random() * .6); this.add('bit', { x, y, vx: Math.cos(a) * q, vy: Math.sin(a) * q - 24, g, c: colors[i % colors.length], s: 1.6 + Math.random() * 2.2 }, .3 + Math.random() * .3); } },
    puff(x, y, c, n = 5, s = 9) { for (let i = 0; i < n; i++) { const a = i / n * TAU + Math.random(); this.add('puff', { x: x + Math.cos(a) * 6, y: y + Math.sin(a) * 5, vx: Math.cos(a) * 24, vy: Math.sin(a) * 18 - 14, c, s: s * (.7 + Math.random() * .5) }, .4 + Math.random() * .2); } },
    num(x, y, v, c, k = 1) { if (this.nums.length < 46) this.nums.push({ x: x + (Math.random() - .5) * 12, y, v, c, k, t: 0 }); },
    quake(v) { if (!calm) this.shake = Math.max(this.shake, v); },
    step(dt) {
        for (const o of this.l) { o.t += dt; if (o.vx !== undefined) { o.x += o.vx * dt; o.y += o.vy * dt; o.vy += (o.g || 0) * dt; } }
        this.l = this.l.filter(o => o.t < o.T);
        for (const o of this.nums) o.t += dt;
        this.nums = this.nums.filter(o => o.t < .8);
        this.shake = Math.max(0, this.shake - dt * 16);
        this.flash = Math.max(0, this.flash - dt * 3.2);
    },
};
const TINT = { sun: ['#ffd45e', '#ff9a3c', '#fff3b8'], rain: ['#6cb8ff', '#3f7fdc', '#d6f0ff'], bolt: ['#ffe14a', '#fff7b8', '#c79bff'], snow: ['#ffffff', '#bfe9ff', '#7cc8f2'], wind: ['#8ee6bd', '#d8ffe9', '#3fb984'] };
/* 싸움이 알려 준 일을 보이는 것으로 (War의 tell) */
function show(what, o) {
    if (what === 'cast') {
        const { m, A, f, l } = o, y = m.y - 26;
        if (A.do === 'ring') fx.add('ring', { x: m.x, y: m.y - 6, r: A.r, c: m.stage === 2 ? '#ffc83a' : '#ffd97a' }, .42);
        else if (A.do === 'beam') for (const e of l) fx.add('beam', { x: m.x, y, X: e.x, Y: e.y - 16, c: '#ff9a4c' }, .3);
        else if (A.do === 'chain') { let [x, Y] = [m.x, y - 14]; for (const e of l) { fx.add('zap', { x, y: Y, X: e.x, Y: e.y - 16, c: '#ffe14a', w: m.stage + 2, seed: Math.random() * 99 }, .2); [x, Y] = [e.x, e.y - 16]; } }
        else if (A.do === 'strike') { fx.add('zap', { x: f.x + 26, y: f.y - 210, X: f.x, Y: f.y - 12, c: '#fff07a', w: 7, seed: Math.random() * 99 }, .28); fx.bits(f.x, f.y - 12, TINT.bolt, 10, 110); fx.quake(2.5); }
    } else if (what === 'land') {
        const { A, k, ice, gust, fx: x, fy: y } = o;
        if (A.do === 'drop') { fx.add('splash', { x, y, r: A.area, c: A.soak ? '#c8a8ff' : '#6cb8ff' }, .4); fx.bits(x, y - 8, TINT.rain, 5, 60); }
        else if (A.do === 'shot') { fx.bits(x, y - 16, TINT.snow, ice ? 10 : 4, 70); if (A.area) fx.add('flower', { x, y: y - 12, r: A.area }, .4); if (ice) fx.add('ice', { x, y: y - 14, r: 24 }, .5); }
        else if (gust) fx.add('gust', { x, y: y - 8, r: 40 }, .55);
        else fx.bits(x, y - 16, TINT[k], 2, 46);
    } else if (what === 'hit') { const { f, v, q } = o; if (q > 1 || v > f.most * .22 || Math.random() < .3) fx.num(f.x, f.y - f.F.h * f.z - 4, Math.max(1, Math.round(v)), q > 1 ? '#ff7a1a' : q < 1 ? '#8b99ad' : '#ffffff', q > 1 ? 1.3 : 1); }
    else if (what === 'fell') {
        const { f, pay } = o, h = f.F.h * f.z;
        fx.puff(f.x, f.y - h * .4, f.F.sky ? SKY[f.F.sky].c : '#6d7686', f.F.boss ? 14 : f.chief ? 9 : 5, f.F.boss ? 20 : f.chief ? 13 : 9);
        fx.bits(f.x, f.y - h * .5, ['#fff', '#8fd3ff'], f.F.boss ? 24 : 5, 80);
        if (pay > 1) fx.num(f.x, f.y - 10, '+' + pay, '#3aa0ff', f.F.boss || f.chief ? 1.4 : .9);
        if (f.F.boss) { fx.quake(8); fx.flash = .8; }
    } else if (what === 'bite') { const [x, y] = [o.f.x, o.f.y]; fx.puff(x, y - 10, '#ff8f8f', 7, 11); fx.num(x, y - 34, '-' + o.bite, '#ff4d4d', 1.7); fx.quake(5); }
    else if (what === 'come' || what === 'move') fx.puff(o.x, o.y - 4, '#ffffff', 5, 8);
    else if (what === 'grow' || what === 'bloom') { fx.add('rise', { x: o.x, y: o.y, c: TINT[o.k][0] }, .8); fx.bits(o.x, o.y - 26, TINT[o.k], 16, 110); fx.add('ring', { x: o.x, y: o.y - 6, r: 54, c: TINT[o.k][0] }, .5); }
    else if (what === 'sell') { fx.puff(o.x, o.y - 14, '#ffffff', 7, 10); fx.num(o.x, o.y - 40, '+' + o.v, '#3aa0ff', 1.3); }
    else if (what === 'clear') fx.bits(o.x, o.y - 14, ['#2f8a7c', '#59c1a8', '#1d5f63'], 16, 100);
    else if (what === 'swing') fx.add('swipe', { x: o.f.x, y: o.f.y - 16, side: o.h.side }, .2);
    else if (what === 'kite') { fx.add('gust', { x: o.h.x, y: o.h.y - 8, r: HERO.skillR, big: true }, .9); fx.quake(3); }
    else if (what === 'thunder') { for (const m of o.l) fx.add('zap', { x: o.f.x, y: o.f.y - 60, X: m.x, Y: m.y - 24, c: '#d9b3ff', w: 5, seed: Math.random() * 99 }, .35); fx.flash = .7; fx.quake(5); }
    else if (what === 'hatch' || what === 'shell') fx.add('splash', { x: o.x, y: o.y, r: 56, c: '#4fc3c0' }, .5);
    else if (what === 'sky') fx.flash = .6;
}

/* ───────── 도형 ───────── */
const dot = (g, x, y, r, c, ry = r) => { g.fillStyle = c; g.beginPath(); g.ellipse(x, y, r, ry, 0, 0, TAU); g.fill(); };
function say(g, s, x, y, size, c, edge = '#22334a') { g.font = `${size}px "Sky Jua", sans-serif`; g.textAlign = 'center'; g.lineJoin = 'round'; g.lineWidth = size * .26; g.strokeStyle = edge; g.strokeText(s, x, y); g.fillStyle = c; g.fillText(s, x, y); }
/* 발밑이 (x, y)인 그림. sx·sy는 늘이고 줄이기, flip은 좌우 */
const MID = { kid: .72 };      // 그림에서 몸의 가운데 (들고 있는 연 때문에 치우친 것만)
function put(g, k, x, y, h, { sx = 1, sy = 1, flip = 1, turn = 0, alpha = 1, white } = {}) {
    const c = cut(k, h, white);
    if (!c) return;
    const w = h * c.width / c.height;
    g.save();
    g.globalAlpha *= alpha;
    g.translate(x, y);
    if (turn) g.rotate(turn);
    g.scale(sx * flip, sy);
    g.drawImage(c, -w * (MID[k] || .5), -h, w, h);
    g.restore();
}
function zap(g, o, q) {
    const n = 7, r = i => Math.sin(o.seed * 13.7 + i * 91.3) * 9;
    g.lineCap = g.lineJoin = 'round';
    for (const [w, c, a] of [[o.w + 4, o.c, .4], [o.w, o.c, 1], [o.w * .4, '#fff', 1]]) {
        g.globalAlpha = a * (1 - q); g.strokeStyle = c; g.lineWidth = w; g.beginPath(); g.moveTo(o.x, o.y);
        for (let i = 1; i < n; i++) g.lineTo(lerp(o.x, o.X, i / n) + r(i), lerp(o.y, o.Y, i / n) + r(i + 9));
        g.lineTo(o.X, o.Y); g.stroke();
    }
    g.globalAlpha = 1;
}
function effect(g, o) {
    const q = o.t / o.T, out = 1 - (1 - q) ** 3;
    if (o.k === 'bit') { g.globalAlpha = Math.min(1, (1 - q) * 2); dot(g, o.x, o.y, o.s * (1 - q * .5), o.c); }
    else if (o.k === 'puff') { g.globalAlpha = (1 - q) * .85; dot(g, o.x, o.y, o.s * (.6 + out * .7), o.c); }
    else if (o.k === 'ring') { g.globalAlpha = (1 - q) * .3; dot(g, o.x, o.y, o.r * out, o.c, o.r * out * .82); g.globalAlpha = (1 - q) * .95; g.strokeStyle = o.c; g.lineWidth = 5 * (1 - q) + 1; g.beginPath(); g.ellipse(o.x, o.y, o.r * out, o.r * out * .82, 0, 0, TAU); g.stroke(); }
    else if (o.k === 'splash') { g.globalAlpha = (1 - q) * .55; dot(g, o.x, o.y, o.r * out, o.c, o.r * out * .6); g.globalAlpha = 1 - q; g.strokeStyle = '#eaf8ff'; g.lineWidth = 2.5; g.beginPath(); g.ellipse(o.x, o.y, o.r * out, o.r * out * .6, 0, 0, TAU); g.stroke(); }
    else if (o.k === 'beam') { g.lineCap = 'round'; for (const [w, c, a] of [[13, o.c, .45], [7, '#ffd45e', .95], [3, '#fff', 1]]) { g.globalAlpha = a * (1 - q); g.strokeStyle = c; g.lineWidth = w * (1 - q * .5); g.beginPath(); g.moveTo(o.x, o.y); g.lineTo(o.X, o.Y); g.stroke(); } }
    else if (o.k === 'zap') zap(g, o, q);
    else if (o.k === 'flower') { g.globalAlpha = 1 - q; g.strokeStyle = '#ffffff'; g.lineWidth = 3; g.lineCap = 'round'; for (let i = 0; i < 6; i++) { const a = i / 6 * TAU + .3, c = Math.cos(a), s = Math.sin(a), r = o.r * out; g.beginPath(); g.moveTo(o.x + c * r * .3, o.y + s * r * .26); g.lineTo(o.x + c * r, o.y + s * r * .85); g.stroke(); dot(g, o.x + c * r, o.y + s * r * .85, 4, i % 2 ? '#ffc4dd' : '#bfe9ff'); } }
    else if (o.k === 'ice') { g.globalAlpha = (1 - q) * .75; g.fillStyle = '#c9efff'; g.strokeStyle = '#fff'; g.lineWidth = 2; g.beginPath(); for (let i = 0; i < 6; i++) { const a = i / 6 * TAU; g.lineTo(o.x + Math.cos(a) * o.r, o.y + Math.sin(a) * o.r); } g.closePath(); g.fill(); g.stroke(); }
    else if (o.k === 'gust') { g.lineCap = 'round'; for (let i = 0; i < (o.big ? 5 : 3); i++) { g.globalAlpha = (1 - q) * .9; g.strokeStyle = i % 2 ? '#fff' : '#8ee6bd'; g.lineWidth = o.big ? 5 : 3.5; const r = o.r * (.3 + i * .17) * (.5 + out * .5), a = q * 9 + i * 1.7; g.beginPath(); g.ellipse(o.x, o.y - i * 7, r, r * .5, 0, a, a + 3.6); g.stroke(); } }
    else if (o.k === 'rise') { g.globalAlpha = (1 - q) * .75; const w = 24 * (1 - q * .4), t = g.createLinearGradient(0, o.y - 120, 0, o.y); t.addColorStop(0, 'rgba(255,255,255,0)'); t.addColorStop(1, o.c); g.fillStyle = t; g.fillRect(o.x - w, o.y - 120, w * 2, 120); }
    else if (o.k === 'swipe') { g.globalAlpha = 1 - q; g.strokeStyle = '#ff5a4a'; g.lineWidth = 5 * (1 - q) + 1; g.lineCap = 'round'; g.beginPath(); g.arc(o.x, o.y, 15, o.side > 0 ? -1.7 + q : 1.4 + q, o.side > 0 ? .5 + q : 3.6 + q); g.stroke(); }
    g.globalAlpha = 1;
}

/* ───────── 날씨 ───────── 떠다니는 알갱이. 바뀌면 천천히 갈아탐 */
const weather = {
    k: 'sun', a: 0, l: [], t: 0, next: 0,
    set(k) { if (this.k !== k) { this.k = k; this.a = 0; this.l = []; } },
    step(dt) {
        this.t += dt;
        this.a = Math.min(1, this.a + dt * .9);
        const n = calm ? 0 : { sun: 12, rain: 54, bolt: 26, snow: 40, wind: 18 }[this.k], b = view.box;
        while (this.l.length < n) this.l.push({ x: Math.random(), y: Math.random(), z: .5 + Math.random() * .5, p: Math.random() * TAU });
        for (const o of this.l) {
            if (this.k === 'rain' || this.k === 'bolt') { o.y += dt * 1.5 * o.z; o.x -= dt * .16; } else if (this.k === 'snow') { o.y += dt * .1 * o.z; o.x += Math.sin(this.t + o.p) * dt * .03; } else if (this.k === 'wind') { o.x += dt * .42 * o.z; o.y += Math.sin(this.t * 2 + o.p) * dt * .09; } else { o.y -= dt * .02; o.x += Math.sin(this.t * .7 + o.p) * dt * .012; }
            if (o.y > 1) o.y -= 1; if (o.y < 0) o.y += 1; if (o.x > 1) o.x -= 1; if (o.x < 0) o.x += 1;
        }
        if (this.k === 'bolt' && !calm && this.t > this.next) { this.next = this.t + 3.5 + Math.random() * 5; fx.flash = Math.max(fx.flash, .35); }
        return b;
    },
    draw(g) {
        const { W, H } = view, t = this.t, a = this.a, tint = { sun: 'rgba(255, 206, 92, .07)', rain: 'rgba(44, 82, 150, .20)', bolt: 'rgba(52, 44, 110, .26)', snow: 'rgba(200, 232, 255, .20)', wind: 'rgba(120, 220, 170, .08)' }[this.k];
        g.globalAlpha = a;
        g.fillStyle = tint;
        g.fillRect(0, 0, W, H);
        if (this.k === 'sun') {      // 왼쪽 위에서 내려오는 햇살
            for (let i = 0; i < 4; i++) { const q = .5 + Math.sin(t * .5 + i * 1.9) * .5, x = W * (.02 + i * .2), r = g.createLinearGradient(x, 0, x + H * .3, H * .8); r.addColorStop(0, `rgba(255, 240, 170, ${.12 * q + .03})`); r.addColorStop(1, 'rgba(255, 240, 170, 0)'); g.fillStyle = r; g.beginPath(); g.moveTo(x, 0); g.lineTo(x + W * .1, 0); g.lineTo(x + W * .1 + H * .42, H); g.lineTo(x + H * .3, H); g.fill(); }
            for (const o of this.l) { g.globalAlpha = a * (.35 + Math.sin(t * 2 + o.p) * .3); dot(g, o.x * W, o.y * H, 2.2 * o.z, '#fff6c2'); }
        } else if (this.k === 'rain' || this.k === 'bolt') {
            g.strokeStyle = this.k === 'rain' ? 'rgba(214, 238, 255, .75)' : 'rgba(222, 214, 255, .6)'; g.lineWidth = 1.4; g.beginPath();
            for (const o of this.l) { const x = o.x * W * 1.1, y = o.y * H; g.moveTo(x, y); g.lineTo(x - 3 * o.z, y + 17 * o.z); }
            g.stroke();
        } else if (this.k === 'snow') { g.fillStyle = 'rgba(255, 255, 255, .92)'; g.beginPath(); for (const o of this.l) { const x = o.x * W, y = o.y * H, r = 2.9 * o.z; g.moveTo(x + r, y); g.arc(x, y, r, 0, TAU); } g.fill(); }
        else for (const o of this.l) { const x = o.x * W, y = o.y * H; if (o.p < 3) { g.fillStyle = o.p < 1.5 ? '#6fcf97' : '#ffc2d6'; g.beginPath(); g.ellipse(x, y, 5 * o.z, 2.4 * o.z, t * 2 + o.p, 0, TAU); g.fill(); } else { g.strokeStyle = 'rgba(255, 255, 255, .6)'; g.lineWidth = 2; g.lineCap = 'round'; g.beginPath(); g.moveTo(x, y); g.quadraticCurveTo(x + 18 * o.z, y - 6, x + 40 * o.z, y); g.stroke(); } }
        g.globalAlpha = 1;
    },
};

/* ───────── 싸움판 ───────── hand: { k 고른 카드의 친구 또는 끄는 친구, stage, mate 끄는 친구, at [x, y] 손가락 자리, pick 고른 친구 } */
function badge(g, k, x, y, s = 13) { const c = cut('k-' + k, s); dot(g, x, y, s * .72, '#fff'); if (c) g.drawImage(c, x - s * c.width / c.height / 2, y - s / 2, s * c.width / c.height, s); }
function range(g, x, y, r, c) { g.globalAlpha = .18; dot(g, x, y, r, c, r); g.globalAlpha = .9; g.strokeStyle = c; g.lineWidth = 2; g.setLineDash([7, 6]); g.beginPath(); g.arc(x, y, r, 0, TAU); g.stroke(); g.setLineDash([]); g.globalAlpha = 1; }
function drawMate(g, m, war, t, ghost) {
    const A = war.form(m), h = TALL[m.k][m.stage], since = war.t - m.hit, born = Math.min(1, (war.t - m.born) / .4), x = ghost ? ghost[0] : m.x, y = ghost ? ghost[1] : m.y;
    const beat = Math.sin(t * 2.6 + m.id * 1.7), kick = since < .22 ? Math.sin(since / .22 * Math.PI) : 0, pop = born < 1 ? 1 + Math.sin(born * Math.PI) * .22 : 1, today = m.k === war.sky;
    if (!ghost) {
        dot(g, x, y, 23, 'rgba(255, 255, 255, .55)', 12);
        if (today) { g.globalAlpha = .55 + Math.sin(t * 4) * .2; g.strokeStyle = SKY[m.k].c; g.lineWidth = 3; g.beginPath(); g.ellipse(x, y, 25, 13.5, 0, 0, TAU); g.stroke(); g.globalAlpha = 1; }
        dot(g, x, y - 1, 16, 'rgba(24, 48, 84, .28)', 7);
    }
    const o = { flip: m.side || 1, sx: (1 - beat * .012 + kick * .08) * pop, sy: (1 + beat * .02 - kick * .1) * pop, alpha: ghost ? .85 : 1 };
    put(g, A.pic, x + kick * 4 * (m.side || 1), y + 3, h, o);
    if (m.stun > 0) { put(g, A.pic, x, y + 3, h, { ...o, white: '#8a86b8', alpha: .5 }); for (let i = 0; i < 3; i++) { const a = t * 5 + i * TAU / 3; dot(g, x + Math.cos(a) * 15, y - h + Math.sin(a) * 5, 2.6, '#ffe14a'); } }
    if (ghost) return;
    for (let i = 0; i <= m.stage; i++) { const X = x + (i - m.stage / 2) * 9, c = cut('star', 10); if (c) g.drawImage(c, X - 5, y + 7, 10, 10); }
    if (m.fast > 1) { g.fillStyle = '#35a97c'; for (const i of [0, 1]) { const Y = y - 6 - i * 5 - t * 8 % 5; g.beginPath(); g.moveTo(x + 21, Y - 4); g.lineTo(x + 25, Y); g.lineTo(x + 17, Y); g.fill(); } }
}
function drawFoe(g, f, war, t) {
    const F = f.F, h = F.h * f.z, step = Math.sin(t * (F.v > 40 ? 15 : 8) + f.id * 2.1), moving = !(f.stop > 0 || f.air > 0 || f.shell > 0), lift = f.air > 0 ? Math.min(1, f.air * 3) * (30 + Math.sin(t * 6 + f.id) * 4) : f.k === 'frog' && f.jump ? Math.sin(f.jump * Math.PI) * 24 : f.k === 'whale' ? 6 + Math.sin(t * 2) * 5 : 0;
    dot(g, f.x, f.y, h * .33, 'rgba(24, 40, 74, .28)', h * .13);
    const squash = f.k === 'frog' ? f.jump ? 1.08 : 1 - Math.max(0, f.leap / LEAP.rest - .6) * .3 : 1, hide = f.shell > 0 ? .78 + Math.sin(t * 20) * .015 : 1, born = clamp(f.s / 26, 0, 1);
    const o = { flip: (f.dx < -.25 ? -1 : 1) * (f.k === 'whale' ? -1 : 1), sy: (1 + (moving ? step * .035 : 0)) * squash * hide, sx: (1 - (moving ? step * .03 : 0)) / Math.sqrt(squash), turn: f.air > 0 ? Math.sin(t * 7 + f.id) * .3 : moving && !F.boss ? step * .05 : 0, alpha: (f.faded ? .28 : 1) * born }, y = f.y + 3 - lift - (moving && !F.boss ? Math.abs(step) * 2 : 0);
    put(g, f.k, f.x, y, h, o);
    const since = war.t - f.hit;
    if (since < .09) put(g, f.k, f.x, y, h, { ...o, white: '#ffffff', alpha: F.boss ? .2 : .75 });
    if (f.slowT > 0) { g.globalAlpha = .5; dot(g, f.x, f.y + 1, h * .36, f.soakT > 0 ? '#c8a8ff' : '#7cc4ff', h * .12); g.globalAlpha = 1; }
    if (f.burnT > 0) for (let i = 0; i < 3; i++) { const q = (t * 1.6 + i / 3 + f.id * .3) % 1; g.globalAlpha = 1 - q; dot(g, f.x + Math.sin(i * 4 + t * 3) * h * .22, f.y - h * .3 - q * 18, 4 * (1 - q) + 1, i % 2 ? '#ffcf4a' : '#ff8a3c'); g.globalAlpha = 1; }
    if (f.stop > 0 && f.air <= 0) { g.globalAlpha = .55; g.fillStyle = '#d5f2ff'; g.beginPath(); for (let i = 0; i < 6; i++) g.lineTo(f.x + Math.cos(i / 6 * TAU) * h * .42, f.y - h * .45 + Math.sin(i / 6 * TAU) * h * .48); g.fill(); g.globalAlpha = 1; }
    if (f.healed && war.t - f.healed < .4) { g.globalAlpha = 1 - (war.t - f.healed) / .4; g.fillStyle = '#5fd07a'; g.fillRect(f.x + h * .3, f.y - h * .7, 3, 9); g.fillRect(f.x + h * .3 - 3, f.y - h * .7 + 3, 9, 3); g.globalAlpha = 1; }
}
/* 힘 막대와 기운 표시는 맨 위에 */
function drawBar(g, f) {
    const h = f.F.h * f.z, w = f.F.boss ? 74 : f.chief ? 42 : 25, big = f.F.boss || f.chief, y = f.y - h - (f.air > 0 ? 32 : 8), q = clamp(f.hp / f.most, 0, 1);
    if (f.faded) return;
    if (q < 1 || big) {
        const H = big ? 8 : 5.5;
        g.fillStyle = LINE; g.beginPath(); g.roundRect(f.x - w / 2 - 1.5, y - 1.5, w + 3, H + 3, 5); g.fill();
        g.fillStyle = '#fff'; g.beginPath(); g.roundRect(f.x - w / 2, y, w, H, 3.5); g.fill();
        g.fillStyle = q > .5 ? '#4cc26a' : q > .25 ? '#f5b52e' : '#ee5a4a'; g.beginPath(); g.roundRect(f.x - w / 2, y, Math.max(3, w * q), H, 3.5); g.fill();
    }
    if (f.F.sky) badge(g, f.F.sky, f.x - w / 2 - 6, y + 3, big ? 17 : 12);
}
function drawShot(g, s, t) {
    const { x, y, k, A } = s, a = Math.atan2(s.fy - 14 - s.y0, s.fx - s.x0);
    if (A.do === 'drop') { const r = 4.5 + s.m.stage * 1.6 + (A.area > 50 ? 3 : 0); dot(g, x, y, r + 1.5, '#2c62b8'); dot(g, x, y, r, A.soak ? '#c8a8ff' : '#6cb8ff'); dot(g, x - r * .3, y - r * .35, r * .3, '#fff'); }
    else if (A.do === 'shot') { g.save(); g.translate(x, y); g.rotate(a); g.globalAlpha = .5; g.fillStyle = '#e6f8ff'; g.fillRect(-26, -2, 24, 4); g.globalAlpha = 1; g.rotate(t * 8); g.strokeStyle = s.ice ? '#58b6ff' : '#7cc8f2'; g.lineWidth = 5; g.lineCap = 'round'; const r = 5 + s.m.stage * 1.5; for (const [w, c] of [[5, '#4fa9dd'], [2.4, '#fff']]) { g.lineWidth = w; g.strokeStyle = c; g.beginPath(); for (let i = 0; i < 3; i++) { const q = i / 3 * Math.PI; g.moveTo(-Math.cos(q) * r, -Math.sin(q) * r); g.lineTo(Math.cos(q) * r, Math.sin(q) * r); } g.stroke(); } g.restore(); }
    else { g.save(); g.translate(x, y); g.rotate(a); const r = (s.gust ? 15 : 8) + s.m.stage * 2; for (const [w, c] of [[6, '#35a97c'], [3, '#e6fff2']]) { g.strokeStyle = c; g.lineWidth = w; g.lineCap = 'round'; g.beginPath(); g.arc(-r * .6, 0, r, -.95, .95); g.stroke(); } g.restore(); }
}
function drawPads(g, war, hand, t) {
    for (const p of war.pads) {
        if (p.vine) { dot(g, p.x, p.y, 21, 'rgba(24, 48, 84, .22)', 10); put(g, 'vine', p.x, p.y + 11, 43, { sy: 1 + Math.sin(t * 1.6 + p.i) * .015 }); if (!hand.k && war.gold >= VINE) { const c = cut('drop', 12); g.fillStyle = '#fff'; g.beginPath(); g.roundRect(p.x - 17, p.y + 8, 34, 15, 7.5); g.fill(); if (c) g.drawImage(c, p.x - 13, p.y + 9.5, 12 * c.width / c.height, 12); g.font = '12px "Sky Jua", sans-serif'; g.textAlign = 'center'; g.fillStyle = '#22334a'; g.fillText(VINE, p.x + 5, p.y + 20); } continue; }
        const fit = hand.k && war.fits(hand.k, hand.stage, p) && (!hand.mate || p !== hand.mate.pad), grow = fit && p.mate;
        if (p.mate && !grow) continue;
        const beat = .5 + Math.sin(t * 5) * .5;
        if (grow) { g.globalAlpha = .5 + beat * .4; g.strokeStyle = '#ffb21a'; g.lineWidth = 4; g.beginPath(); g.ellipse(p.x, p.y, 28 + beat * 3, 15 + beat * 2, 0, 0, TAU); g.stroke(); g.globalAlpha = 1; say(g, '진화', p.x, p.y - TALL[p.mate.k][p.mate.stage] - 8, 15, '#ffd84a'); continue; }
        dot(g, p.x, p.y, 22, fit ? `rgba(120, 255, 170, ${.35 + beat * .3})` : 'rgba(255, 255, 255, .28)', 12);
        const on = p === hand.spot;      // 고른 빈 자리
        if (on) dot(g, p.x, p.y, 25 + beat * 2, 'rgba(255, 206, 74, .6)', 14 + beat);
        g.strokeStyle = on ? '#e08a00' : fit ? '#1d9a5b' : 'rgba(255, 255, 255, .95)'; g.lineWidth = fit || on ? 3 : 2.2; g.setLineDash([6, 5]); g.beginPath(); g.ellipse(p.x, p.y, 22, 12, 0, 0, TAU); g.stroke(); g.setLineDash([]);
    }
}
function drawHero(g, war, t) {
    const h = war.hero, since = war.t - (h.cast ?? -9), up = since < 1.1, walk = h.walk ? Math.abs(Math.sin(t * 10)) : 0, kick = war.t - h.hit < .22 ? Math.sin((war.t - h.hit) / .22 * Math.PI) : 0;
    if (h.walk) { g.globalAlpha = .7; g.strokeStyle = '#ff5a4a'; g.lineWidth = 3; const r = 9 + Math.sin(t * 9) * 2; g.beginPath(); g.ellipse(h.tx, h.ty, r, r * .55, 0, 0, TAU); g.stroke(); g.globalAlpha = 1; }
    dot(g, h.x, h.y, 14, 'rgba(24, 48, 84, .3)', 6);
    put(g, up ? 'kid2' : 'kid', h.x + kick * 5 * h.side, h.y + 3 - walk * 4, up ? 82 : 57, { flip: h.side * -1, turn: h.walk ? Math.sin(t * 10) * .06 : kick * .12 * h.side, sy: 1 + Math.sin(t * 2.4) * .012 });
}
function drawWar(g, war, hand, t) {
    const { W, H, d, z, x, y } = view, G = ground();
    g.setTransform(d, 0, 0, d, 0, 0);
    if (!G) { g.fillStyle = '#bfe3f7'; g.fillRect(0, 0, W, H); return; }
    const q = fx.shake, sx = q ? (Math.random() - .5) * q : 0, sy = q ? (Math.random() - .5) * q : 0;
    g.drawImage(G, sx, sy, W, H);
    g.save();
    g.translate(x + sx, y + sy);
    g.scale(z, z);
    /* 샘의 빛 */
    const [gx, gy] = war.M.goal, beat = .5 + Math.sin(t * 2) * .5, L = g.createRadialGradient(gx, gy, 4, gx, gy, 62);
    L.addColorStop(0, `rgba(255, 255, 255, ${.4 + beat * .25})`); L.addColorStop(1, 'rgba(190, 240, 255, 0)');
    g.fillStyle = L; g.fillRect(gx - 62, gy - 62, 124, 124);
    drawPads(g, war, hand, t);
    const m = hand.pick;
    if (m && m.pad && m.pad.mate === m) range(g, m.x, m.y, war.form(m).r, SKY[m.k].c);
    for (const o of fx.l) if (o.k === 'ring' || o.k === 'splash') effect(g, o);
    const l = [...war.mates.filter(o => o !== hand.mate).map(o => [o.y, () => drawMate(g, o, war, t)]), ...war.foes.map(f => [f.y + (f.F.boss ? 6 : 0), () => drawFoe(g, f, war, t)]), [war.hero.y, () => drawHero(g, war, t)]].sort((a, b) => a[0] - b[0]);
    for (const o of l) o[1]();
    for (const s of war.shots) drawShot(g, s, t);
    for (const o of fx.l) if (o.k !== 'ring' && o.k !== 'splash') effect(g, o);
    for (const f of war.foes) drawBar(g, f);
    for (const o of fx.nums) { const p = o.t / .8; g.globalAlpha = Math.min(1, (1 - p) * 2.5); say(g, o.v, o.x, o.y - 20 * (1 - (1 - p) ** 2), 13 * o.k * (1 + Math.max(0, .3 - p) * 1.4), o.c); }
    g.globalAlpha = 1;
    g.restore();
    weather.draw(g);
    if (fx.flash > 0) { g.fillStyle = `rgba(255, 255, 255, ${fx.flash * .55})`; g.fillRect(0, 0, W, H); }
    /* 끌고 있는 친구 */
    if (hand.at) {
        const [X, Y] = toWorld(...hand.at), p = padNear(war, X, Y);
        g.save(); g.translate(x, y); g.scale(z, z);
        const k = hand.k, A = formOf(k, hand.stage, hand.mate ? hand.mate.end : 0), to = p && !p.vine ? p : null;
        range(g, to ? to.x : X, to ? to.y : Y, A.r, SKY[k].c);
        drawMate(g, { ...hand.mate || { k, stage: hand.stage, end: null, id: 0 }, hit: -9, born: -9, stun: 0, fast: 1, side: 1 }, war, t, [X, Y - 8]);
        g.restore();
    }
}
/* 누른 곳에서 가장 가까운 자리 */
function padNear(war, x, y, r = 34) {
    let best = null, far = r;
    for (const p of war.pads) { const l = Math.hypot(p.x - x, (p.y - (p.mate ? 14 : 0) - y) * .9); if (l < far) { far = l; best = p; } }
    return best;
}
