// 까치네 과일청: 그리기. 캔버스 한 장에 풍경 → 떠다니는 것 → 병 뒤쪽 → 과일 → 병 앞쪽 → 까치 차례로 그림
// - 풍경은 철(봄·여름·가을·겨울)과 낮밤(사이트의 밝은·어두운 화면)에 따라 다르고, 자리가 바뀔 때만 한 장으로 구워 둠
// - 과일·얼굴·병·까치도 처음에 구워 두고 다음부터는 찍기만 함 (휴대폰에서 끊기지 않게)
'use strict';

const $ = id => document.getElementById(id);
const cv = $('cv'), ctx = cv.getContext('2d');
const calm = matchMedia('(prefers-reduced-motion: reduce)');
let dark = false;            // 어두운 화면이면 밤 풍경
/* w·h 화면, d 화소 배율, s 병 배율, x·y 병 안쪽의 왼쪽 위 */
const view = { w: 0, h: 0, d: 1, s: 1, x: 0, y: 0 };
let want = null;             // 옮겨 갈 자리 {s, x, y}
let back = null, backWas = null, fade = 1;     // 구워 둔 풍경, 바뀌기 전 풍경, 바뀐 정도
let skins = [], lights = [], baked = 0;

/* ───────── 철과 낮밤 ───────── */
const SEASON = ['winter', 'winter', 'spring', 'spring', 'spring', 'summer', 'summer', 'summer', 'autumn', 'autumn', 'autumn', 'winter'][new Date().getMonth()];
const SNOW = SEASON === 'winter';
/* 하늘(위·가운데·아래), 먼 산과 가까운 산(위·아래). 겨울 산은 눈이 덮임 */
const SKY = {
    spring: { sky: ['#5bb0ea', '#a4d8f5', '#fdf0f3'], far: ['#d3ead9', '#93c4b4'], near: ['#a9d98c', '#6cae66'] },
    summer: { sky: ['#1f86dc', '#62bdf2', '#d8f4fc'], far: ['#8fcab0', '#549f8b'], near: ['#55b25a', '#24803f'] },
    autumn: { sky: ['#2f86d2', '#86c4ec', '#fdf0d8'], far: ['#e2b98f', '#a98b8a'], near: ['#f0a047', '#b85a30'] },
    winter: { sky: ['#3f9fe0', '#8accf0', '#e2f4fb'], far: ['#f7fcff', '#9cc8e2'], near: ['#eef8fd', '#7fb4d2'] },
}[SEASON];
const mix = (a, b, k) => '#' + [1, 3, 5].map(i => Math.round(parseInt(a.slice(i, i + 2), 16) * (1 - k) + parseInt(b.slice(i, i + 2), 16) * k).toString(16).padStart(2, '0')).join('');
/* ink: 꽃·잎처럼 낮 색만 정해 둔 것. 밤에는 남색을 섞음 */
const DAY = { ...SKY, ink: v => v, cloud: '#ffffff', cloud2: '#d5ebf7', tile: '#44506b', tile2: '#5e6c8c', tile3: '#2f3950', wall: '#e8d6b8', stone: ['#cdb48d', '#d9c4a0', '#bfa67f'], snow: '#ffffff', snow2: '#cfe3f1', wood: ['#e0a262', '#b06f38'], seam: '#8f5528', bark: '#5d3d30', pot: ['#8a4a2c', '#5b2d1c', '#c98a5c'], glass: ['rgba(247,252,255,.9)', 'rgba(222,240,249,.93)'], tint: '#a9dcf2', guide: 'rgba(20,48,92,.42)', shade: 'rgba(70,35,10,.3)' };
const NIGHT = { sky: ['#0b1433', '#1d3266', '#4a679f'], far: SNOW ? ['#7f9bd0', '#31497f'] : SKY.far.map(v => mix(v, '#1b2f66', .68)), near: SNOW ? ['#5f7bb4', '#22366a'] : SKY.near.map(v => mix(v, '#142350', .68)), ink: v => mix(v, '#1c2a5c', .46), cloud: 'rgba(120,146,200,.4)', cloud2: 'rgba(70,96,156,.4)', tile: '#1b2442', tile2: '#2d3a62', tile3: '#10172e', wall: '#4d4a66', stone: ['#3f3d58', '#5a5675', '#36344e'], snow: '#c3d4f4', snow2: '#7e96c9', wood: ['#7a5238', '#432b20'], seam: '#2c1b15', bark: '#2a1c22', pot: ['#4a2c29', '#2a181b', '#8a5e4a'], glass: ['rgba(38,56,108,.9)', 'rgba(24,36,76,.94)'], tint: '#7fa9e6', guide: 'rgba(214,228,255,.5)', shade: 'rgba(5,6,20,.5)' };
const hues = () => dark ? NIGHT : DAY;

/* 부드럽게 이은 선 */
const smooth = p => { let d = `M${p[0][0]} ${p[0][1]}`; for (let i = 1; i < p.length - 1; i++) d += `Q${p[i][0]} ${p[i][1]} ${(p[i][0] + p[i + 1][0]) / 2} ${(p[i][1] + p[i + 1][1]) / 2}`; return d + `L${p.at(-1)[0]} ${p.at(-1)[1]}`; };
/* 담장 위로 늘어진 꽃과 잎: x에서 시작해 옆으로 휘어 내려오는 줄기. fn(x, y, i)이 줄기마다 놓일 것을 그림 */
function trail(c, x, y, way, long, color, wide, step, fn) {
    const pts = [];
    for (let i = 0; i <= 12; i++) { const k = i / 12; pts.push([x + way * long * .62 * Math.sin(k * 1.9), y - long * .3 * Math.sin(Math.min(1, k * 2.4) * Math.PI) + long * k * k]); }
    line(c, 'M' + pts.map(p => p.join(' ')).join('L'), color, wide);
    for (let i = 1; i <= 12; i += step) fn(...pts[i], i);
}
/* 담장 가운데는 병이 가리니 양옆부터 촘촘히 */
function onWall(c, w, top, u, T) {
    const q = fixed(23);
    if (SEASON === 'spring') for (let x = -10 * u; x < w + 20 * u; x += (22 + q() * 16) * u) trail(c, x, top + 4 * u, q() < .5 ? -1 : 1, (44 + q() * 44) * u, T.ink('#8a7a3a'), 1.8 * u, 1, (a, b, i) => { for (const s of [-1, 1]) goldbell(c, a + s * (2 + q() * 3) * u, b + (q() - .5) * 5 * u, (5.4 + q() * 2) * u, q() * TAU, T); });
    else if (SEASON === 'summer') for (let x = -10 * u; x < w + 20 * u; x += (30 + q() * 22) * u) trail(c, x, top + 6 * u, q() < .5 ? -1 : 1, (40 + q() * 46) * u, T.ink('#4d7a2e'), 2 * u, 1, (a, b, i) => {
        for (const s of [-1, 1]) leaf(c, a, b, s * .5 + Math.PI / 2 + (q() - .5), (13 + q() * 6) * u, T.ink(i % 3 ? '#3f9c45' : '#57b352'), T.ink('#2a7434'));
        if (i % 4 === 2 || i > 10) trumpet(c, a + (q() - .5) * 8 * u, b + 3 * u, (7.5 + q() * 2.5) * u, q() * TAU, T);
    });
    else if (SEASON === 'autumn') for (let x = -10 * u; x < w + 20 * u; x += (30 + q() * 24) * u) trail(c, x, top + 6 * u, q() < .5 ? -1 : 1, (34 + q() * 44) * u, T.ink('#7a4a2e'), 1.8 * u, 1, (a, b) => { for (const s of [-1, 1]) maple(c, a + s * (3 + q() * 4) * u, b + (q() - .5) * 6 * u, (6 + q() * 3) * u, Math.PI + (q() - .5) * 1.6, T.ink(LEAVES[q() * 4 | 0])); });
}
/* 가까운 산의 나무: 봄 벚나무, 여름 숲, 가을 단풍. 뒤(위)에서 앞(아래)으로 */
function onHill(c, w, y, u, T) {
    const q = fixed(41), pal = { spring: [['#f6b3cc', '#ffd6e4'], ['#f29fbf', '#fcc4d8'], ['#8ec873', '#b4df95']], summer: [['#2f8d45', '#4fae58'], ['#3a9b4c', '#64bd63'], ['#277d3f', '#459f50']], autumn: [['#d9452a', '#f2703c'], ['#e89a1f', '#fcc64a'], ['#c23a2c', '#e35f42'], ['#e5762a', '#f7a04e']] }[SEASON];
    if (!pal) return;
    for (let row = 0; row < 4; row++) for (let x = -20 * u + q() * 30 * u; x < w + 20 * u; x += (26 + q() * 34) * u) {
        const r = (8 + row * 1.6 + q() * 4) * u, b = y + (row * 21 + q() * 12) * u, [dim, lit] = pal[q() * pal.length | 0].map(T.ink);
        line(c, `M${x} ${b + r * .4}V${b + r * 1.5}`, T.ink('#6b4a34'), 2.2 * u);
        for (const [f, k, up] of [[dim, 1, 0], [lit, .7, .2]]) { c.fillStyle = f; c.beginPath(); for (const [a, h, o] of [[-.62, .1, .62], [.6, .12, .6], [0, -.42, .74], [0, .22, .7]]) { c.moveTo(x + (a - up) * r + o * r * k, b + (h - up) * r); c.arc(x + (a - up) * r, b + (h - up) * r, o * r * k, 0, TAU); } c.fill(); }
    }
}
/* 감나무 가지의 마디마다: 봄 벚꽃, 여름 푸른 잎과 풋감, 가을 물든 잎과 감, 겨울 까치밥과 눈 */
const TWIG = [[-8, -33], [-20, -26], [-34, -20], [-48, -16], [-62, -15], [-78, -17], [-92, -20], [-104, -24], [-114, -31], [-121, -41], [-124, -49], [-60, -10], [-74, -5], [-90, -1], [-106, 0], [-122, -2], [-34, -28], [-40, -40], [-43, -52], [-44, -61]];
function bough(c, T) {
    const q = fixed(9);
    line(c, 'M8 -34C-26 -18 -58 -14 -92 -20', T.bark, 9); line(c, 'M-52 -16C-72 -4 -92 2 -124 -2M-92 -20C-108 -26 -118 -36 -124 -48M-28 -20C-40 -34 -44 -48 -44 -60', T.bark, 5);
    const hang = (list, raw) => { for (const [x, y, r] of list) { line(c, `M${x} ${y - r}V${y - r - 14}`, T.bark, 3); kaki(c, x, y, r, T, raw); if (SNOW) oval(c, x, y - r * .82, r * .62, r * .26, T.snow); } };
    const leaves = (skip, pick) => { for (const [x, y] of TWIG) for (let i = 0; i < 2; i++) { if (q() < skip) continue; const [a, b] = pick(); leaf(c, x, y, .25 + q() * 2.6, 22 + q() * 13, T.ink(a), T.ink(b)); } };
    if (SEASON === 'spring') {
        leaves(.86, () => ['#9ccf5a', '#6ea83a']);
        for (const [x, y] of TWIG) for (let i = 0; i < 3; i++) blossom(c, x + (q() - .5) * 22, y + (q() - .5) * 20, 6.5 + q() * 3.6, q() * TAU, T);
    } else if (SEASON === 'summer') { hang([[-62, 17, 12], [-114, 20, 11], [-20, 10, 12]], true); leaves(.12, () => q() < .5 ? ['#46a24a', '#2c7a38'] : ['#62b858', '#3a8b41']); }
    else if (SEASON === 'autumn') { leaves(.5, () => [['#e8622a', '#b03a1a'], ['#f2a02a', '#bf6d14'], ['#d8452c', '#9a2418']][q() * 3 | 0]); hang([[-60, 16, 15], [-112, 18, 13], [-22, 8, 14], [-86, 24, 12], [-40, -14, 11]]); }
    else {
        line(c, 'M4 -38C-28 -23 -58 -19 -88 -25', T.snow, 5); line(c, 'M-62 -14C-78 -5 -94 -2 -118 -5', T.snow, 3.4);
        hang([[-60, 16, 15], [-112, 18, 13], [-22, 8, 14]]);
    }
}
/* 풍경: 하늘 · 산 · 기와 담장 · 장독 · 평상 · 감나무 가지. at은 병이 놓일 자리 */
function scene(at) {
    /* u: 풍경 배율, base: 병 바닥이 닿는 높이, bar: 위쪽 바에 가리는 높이 */
    const v = document.createElement('canvas'), { w, h, d } = view, T = hues(), u = Math.max(at.s, .55), base = at.y + (H + 14) * at.s, q = fixed(7), bar = page === 'home' ? roof() : 0;
    v.width = Math.round(w * d);
    v.height = Math.round(h * d);
    const c = v.getContext('2d');
    c.scale(d, d);
    const down = (list, y0, y1) => { const g = c.createLinearGradient(0, y0, 0, y1); list.forEach((f, i) => g.addColorStop(i / (list.length - 1), f)); return g; };
    c.fillStyle = down(T.sky, 0, base - 120 * u);
    c.fillRect(0, 0, w, h);
    if (dark) {
        for (let i = 0; i < 70; i++) { const r = .5 + q() * 1.1; c.globalAlpha = .35 + q() * .6; oval(c, q() * w, q() * base * .62, r, r, '#fff'); }
        c.globalAlpha = 1;
        const low = page === 'home' && !wideNow(), mx = w * (low ? .15 : .5), my = low ? at.y * .82 : bar + Math.max(54, (at.y - bar) * .36), r = 30 * u;     // 제목과 겹치지 않게
        const g = c.createRadialGradient(mx, my, r * .8, mx, my, r * 4); g.addColorStop(0, 'rgba(255,238,190,.4)'); g.addColorStop(1, 'rgba(255,238,190,0)');
        c.fillStyle = g; c.fillRect(mx - r * 4, my - r * 4, r * 8, r * 8);
        oval(c, mx, my, r, r, '#ffe9b0'); oval(c, mx - r * .2, my - r * .16, r * .74, r * .74, '#fff6d8'); oval(c, mx + r * .3, my + r * .26, r * .2, r * .2, '#f1d592'); oval(c, mx - r * .3, my + r * .34, r * .12, r * .12, '#f1d592');
    } else { const g = c.createRadialGradient(0, 0, 0, 0, 0, Math.max(w, h) * .7); g.addColorStop(0, 'rgba(255,255,255,.55)'); g.addColorStop(1, 'rgba(255,255,255,0)'); c.fillStyle = g; c.fillRect(0, 0, w, h); }
    const cloud = (x, y, k) => { for (const [f, o] of [[T.cloud2, 5], [T.cloud, 0]]) { c.fillStyle = f; c.beginPath(); for (const [a, b, r] of [[-46, 0, 20], [-20, -14, 28], [16, -20, 32], [46, -4, 23], [0, 2, 26]]) c.moveTo(x + a * k + r * k, y + b * k + o * k), c.arc(x + a * k, y + b * k + o * k, r * k, 0, TAU); c.fill(); } };
    cloud(w * .16, base - 455 * u, .95 * u); cloud(w * .86, base - 330 * u, 1.15 * u); cloud(w * .04, base - 290 * u, .8 * u);
    if (w > h) { cloud(w * .3, base - 560 * u, .8 * u); cloud(w * .72, base - 520 * u, .7 * u); }
    /* 산 두 겹 */
    for (const [k, [a, b], step] of [[270, T.far, 210], [205, T.near, 260]]) {
        const p = [[-60, base]];
        for (let x = -60, i = 0; x < w + step * u; x += step * u * .5, i++) p.push([x, base - (k + (i & 1 ? 66 : -34) + q() * 40) * u]);
        p.push([w + 60, base]);
        const hill = new Path2D(smooth(p) + `V${base}H-60Z`);
        c.fillStyle = down([a, b], base - (k + 80) * u, base - (k - 90) * u);
        c.fill(hill);
        if (k === 205) { c.save(); c.clip(hill); onHill(c, w, base - k * u, u, T); c.restore(); }
    }
    /* 기와 담장 */
    const top = base - 176 * u, tw = 22 * u;
    c.fillStyle = T.wall; c.fillRect(0, top + 34 * u, w, 200 * u);
    for (let row = 0; row < 5; row++) for (let x = -20 * u + (row & 1) * 22 * u; x < w + 30 * u;) { const a = (28 + q() * 26) * u, b = 20 * u, y = top + (52 + row * 27) * u; c.fillStyle = T.stone[q() * 3 | 0]; c.beginPath(); c.roundRect(x, y + q() * 3 * u, a, b, 9 * u); c.fill(); x += a + 7 * u; }
    c.fillStyle = T.shade; c.fillRect(0, top + 34 * u, w, 9 * u);
    c.fillStyle = T.tile; c.fillRect(0, top + 6 * u, w, 26 * u);
    for (let x = (w / 2 % tw) - tw; x < w + tw; x += tw) {
        c.fillStyle = T.tile3; c.fillRect(x + tw * .64, top + 6 * u, tw * .36, 25 * u);
        c.fillStyle = T.tile2; c.fillRect(x + tw * .16, top + 6 * u, tw * .16, 25 * u);
        oval(c, x + tw * .32, top + 32 * u, tw * .34, tw * .34, T.tile3); oval(c, x + tw * .32, top + 32 * u, tw * .22, tw * .22, T.tile2);
    }
    c.fillStyle = T.tile3; c.fillRect(0, top - 3 * u, w, 11 * u);
    if (SNOW) {
        const p = [[-20, top + 6 * u]], hang = [];
        for (let x = -20; x < w + 60; x += 34 * u) { p.push([x, top - (11 + q() * 7) * u]); hang.unshift([x, top + (4 + q() * 11) * u]); }
        fill(c, smooth(p) + 'L' + smooth(hang).slice(1) + 'Z', T.snow);
        line(c, smooth(hang.map(([x, y]) => [x, y - 2 * u])), T.snow2, 3 * u);
    } else onWall(c, w, top, u, T);
    /* 장독대: 옆이 넓을 때만 */
    const side = Math.min(at.x, w - at.x - W * at.s) / u;
    if (side > 130) { onggi(c, at.x - 84 * u, base - 6 * u, 62 * u, T, SNOW); onggi(c, at.x + W * at.s + 92 * u, base - 4 * u, 72 * u, T, SNOW); }
    if (side > 250) { onggi(c, at.x - 196 * u, base + 8 * u, 84 * u, T, SNOW); onggi(c, at.x + W * at.s + 208 * u, base + 10 * u, 56 * u, T, SNOW); }
    /* 평상 */
    const y0 = base - 17 * u;
    c.fillStyle = down(T.wood, y0, h + 40); c.fillRect(0, y0, w, h - y0);
    for (let i = -9; i <= 9; i++) line(c, `M${w / 2 + i * 74 * u} ${y0}L${w / 2 + i * 74 * u * (1 + (h - y0) / (190 * u))} ${h}`, T.seam, 1.6 * u);
    c.fillStyle = 'rgba(255,255,255,.22)'; c.fillRect(0, y0, w, 2.5 * u);
    c.fillStyle = T.shade; c.fillRect(0, y0 - 3 * u, w, 3 * u);
    /* 평상에 떨어진 꽃잎과 잎 */
    if (SEASON === 'spring' || SEASON === 'autumn') for (let i = 0; i < w / 17 / u; i++) {
        const x = q() * w, y = y0 + (4 + q() * Math.max(20, h - y0 - 8)), r = (3.4 + q() * 2.6) * u;
        if (SEASON === 'spring') pin(c, x, y, r, q() * TAU, () => { c.scale(1, .6); fill(c, PETAL, T.ink(i & 1 ? '#ffc9db' : '#ffe0ea')); });
        else { c.save(); c.translate(x, y); c.scale(1, .62); if (i % 3) maple(c, 0, 0, r * 1.9, q() * TAU, T.ink(LEAVES[i % 4])); else ginkgo(c, 0, 0, r * 1.7, q() * TAU, T); c.restore(); }
    }
    if (dark) { const g = c.createRadialGradient(w * .5, base, 0, w * .5, base, 330 * u); g.addColorStop(0, 'rgba(255,190,100,.3)'); g.addColorStop(1, 'rgba(255,190,100,0)'); c.fillStyle = g; c.fillRect(0, 0, w, h); }
    /* 감나무 가지: 오른쪽 위에서 뻗어 나옴 */
    c.save();
    c.translate(w + 6, w > h * 1.15 ? bar + 58 * u : Math.max(at.y - 84 * u, page === 'home' ? $('title').getBoundingClientRect().bottom + 62 * u : 0));     // 제목 아래로
    const k = u * (w > h * 1.15 ? 1.5 : 1);
    c.scale(k, k);
    bough(c, T);
    c.restore();
    /* 병 그림자 */
    c.save(); c.translate(at.x, at.y); c.scale(at.s, at.s);
    oval(c, W / 2 + 26, H + 15, W / 2 + 34, 13, T.shade); oval(c, W / 2, H + 13, W / 2 - 14, 8, T.shade);
    c.restore();
    return v;
}

/* ── 유리병 ── */
const BOWL = `M0 -2V${H - CORNER}A${CORNER} ${CORNER} 0 0 0 ${CORNER} ${H}H${W - CORNER}A${CORNER} ${CORNER} 0 0 0 ${W} ${H - CORNER}V-2`;
const SHELL = `M-9 -2V${H - CORNER}A${CORNER + 9} ${CORNER + 15} 0 0 0 ${CORNER} ${H + 15}H${W - CORNER}A${CORNER + 9} ${CORNER + 15} 0 0 0 ${W + 9} ${H - CORNER}V-2`;
const bowl = new Path2D(BOWL + 'Z'), shell = new Path2D(SHELL + 'Z'), rind = new Path2D(SHELL + 'Z' + BOWL + 'Z');
const lip = (c, a, b, color, wide, cap = 'butt') => { c.beginPath(); c.ellipse(W / 2, -3, W / 2 + 11, 11, 0, a, b); c.strokeStyle = color; c.lineWidth = wide; c.lineCap = cap; c.stroke(); };
function jarBack(c, T = hues()) {
    const g = c.createLinearGradient(0, 0, 0, H);
    g.addColorStop(0, T.glass[0]); g.addColorStop(1, T.glass[1]);
    c.fillStyle = g;
    c.fill(bowl);
    oval(c, W / 2, -3, W / 2 + 9, 10, T.glass[0]);
    lip(c, Math.PI, TAU, T.tint, 8); lip(c, Math.PI, TAU, 'rgba(255,255,255,.75)', 4);
}
function jarFront(c, T = hues()) {
    c.globalAlpha = .62; c.fillStyle = T.tint; c.fill(rind, 'evenodd'); c.globalAlpha = 1;
    c.strokeStyle = 'rgba(255,255,255,.9)'; c.lineWidth = 3; c.stroke(shell);
    c.strokeStyle = 'rgba(255,255,255,.55)'; c.lineWidth = 1.6; c.stroke(new Path2D(BOWL));
    line(c, `M17 58V${H - 150}`, 'rgba(255,255,255,.5)', 11); line(c, `M17 ${H - 118}V${H - 96}`, 'rgba(255,255,255,.5)', 11); line(c, `M36 74V${H - 250}`, 'rgba(255,255,255,.26)', 5);
    line(c, `M${W - 14} 120V${H - 70}`, 'rgba(255,255,255,.3)', 6);
    line(c, `M${CORNER + 16} ${H + 7}H${W - CORNER - 40}`, 'rgba(255,255,255,.6)', 4);
    lip(c, 0, Math.PI, T.tint, 11); lip(c, 0, Math.PI, 'rgba(255,255,255,.82)', 6); lip(c, .1 * Math.PI, .42 * Math.PI, 'rgba(255,255,255,.55)', 3, 'round');
}
/* 뚜껑. (0, 0)이 병 테두리 가운데 */
function lid(c) {
    const w = W / 2 + 20;
    c.save();
    c.beginPath(); c.roundRect(-w, -64, w * 2, 70, [30, 30, 8, 8]); c.clip();
    c.fillStyle = '#d5362a'; c.fillRect(-w, -64, w * 2, 80);
    c.fillStyle = '#ee5443'; c.fillRect(-w, -64, w * 2, 20);
    for (let x = -w; x < w; x += 20) { c.fillStyle = '#b82519'; c.fillRect(x, -38, 6, 50); c.fillStyle = '#e8503f'; c.fillRect(x + 9, -38, 4, 50); }
    c.fillStyle = 'rgba(90,0,20,.25)'; c.fillRect(w * .5, -64, w, 80); c.fillRect(-w, -4, w * 2, 20);
    c.restore();
    line(c, `M${-w + 34} -54H${-w * .2}`, 'rgba(255,255,255,.75)', 8);
}

/* ── 구워 둔 그림 ── 화면 배율(baked)에 맞게 처음 한 번만 그려 두고 다음부터는 찍기만 함 (휴대폰에서 끊기지 않게).
   (x, y, w, h)는 그림이 놓일 네모, size는 부르는 쪽에서 더 곱해 둔 배율 */
let stamps = new Map();
function stamp(c, key, x, y, w, h, size, fn, mx = 0, my = 0) {     // c가 없으면 구워 두기만
    let v = stamps.get(key);
    if (!v) {
        v = document.createElement('canvas');
        v.width = Math.ceil(w * baked * size);
        v.height = Math.ceil(h * baked * size);
        const q = v.getContext('2d');
        q.scale(v.width / w, v.height / h);
        q.translate(-x, -y);
        fn(q);
        stamps.set(key, v);
    }
    if (c) c.drawImage(v, x + mx, y + my, w, h);
}
function mask(c, l, mood, shut, gx = 0, gy = 0) {     // 얼굴. (gx, gy)는 눈동자가 보는 쪽
    const { ex, ey, er } = FACE[l], x = ex + er * 2.7 + 5, top = ey - er * 2.7 - 4, low = ey + er * 1.5 + 5 + er * 2.2 + 4, size = FRUIT[l].r / 100, wide = wideEyed(mood);
    stamp(c, `face ${l} ${mood} ${shut}`, -x, top, x * 2, low - top, size, q => face(q, l, mood, shut));
    if (seeing(mood, shut)) for (const s of [-1, 1]) stamp(c, `eye ${l} ${wide}`, -er, -er * 1.2, er * 2, er * 2.4, size, q => pupil(q, er, wide), s * ex + gx * er * .35, ey + gy * er * .4);
}
const MOODS = [['', false], ['', true], ['joy', false], ['sleep', false], ['fall', false], ['worry', false]];

/* ── 과일 한 알 ── r 그릴 반지름 */
function fruit(c, l, x, y, r, a = 0, mood = '', shut = false, gx = 0, gy = 0, q = 0, qa = 0) {
    c.save();
    c.translate(x, y);
    if (q) { c.rotate(qa); c.scale(1 - q, 1 + q); c.rotate(-qa); }
    const k = r * SPREAD;
    c.rotate(a);
    c.drawImage(skins[l], -k, -k, k * 2, k * 2);
    c.rotate(-a);
    c.drawImage(lights[l], -k, -k, k * 2, k * 2);
    c.rotate(a);
    c.scale(r / 100, r / 100);
    const cos = Math.cos(a), sin = Math.sin(a);
    mask(c, l, mood, shut && !mood, gx * cos + gy * sin, gy * cos - gx * sin);
    c.restore();
}
/* 지금 배율에 맞게 과일을 구움 */
function bakeAll(s) {
    if (s < baked * 1.01 && s > baked * .62) return;     // 조금 작아진 것은 줄여서 찍어도 깨끗함
    baked = s;
    stamps = new Map();
    skins = FRUIT.map(({ r }, l) => bake(r * s, c => skin(c, l, r * s)));
    lights = FRUIT.map(({ r }, l) => bake(r * s, c => light(c, l)));
    for (let l = 0; l <= TOP; l++) for (const [mood, shut] of MOODS) mask(null, l, mood, shut);
    for (const [mood, open, blink] of [['', 0, false], ['', 0, true], ['joy', 0, false], ['joy', 1, false], ['joy', 2, false], ['scare', 2, false], ['scare', 2, true]]) torso(null, mood, open, blink);
    for (const on of [false, true]) { glass(null, on); feather(null, on); }
    for (let k = 0; k < 4; k++) speck(null, k);
}
/* 다 담은 병 한 개 (결과·선반). list: [종류, x, y, 각도]. 넘친 병은 뚜껑이 비스듬히 얹힘 */
function jarPic(list, wide, label = '') {
    const v = document.createElement('canvas'), k = wide * 2 / (W + 60), most = Math.min(0, ...list.map(([l, , y]) => y - FRUIT[l].r)), room = 78 - most;
    v.width = wide * 2;
    v.height = Math.round((H + 24 + room) * k);
    const c = v.getContext('2d');
    c.scale(k, k);
    c.translate(30, room);
    jarBack(c, DAY);
    for (const [l, x, y, a] of [...list].sort((p, q) => q[0] - p[0])) fruit(c, l, x, y, FRUIT[l].r, a, 'sleep');
    c.save(); c.clip(bowl); const g = c.createLinearGradient(0, H * .18, 0, H); g.addColorStop(0, 'rgba(255,190,60,.12)'); g.addColorStop(.03, 'rgba(255,184,50,.3)'); g.addColorStop(1, 'rgba(240,140,20,.42)'); c.fillStyle = g; c.fillRect(0, H * .18, W, H); c.restore();
    jarFront(c, DAY);
    c.save();
    c.translate(W / 2, Math.min(0, most + 6) - 2);
    if (most < -6) c.rotate(-.07);
    lid(c);
    c.restore();
    if (label) {
        c.save(); c.translate(W / 2, H * .66); c.rotate(-.02);
        c.fillStyle = 'rgba(40,20,10,.25)'; c.beginPath(); c.roundRect(-126, -54, 260, 122, 12); c.fill();
        c.fillStyle = '#fff'; c.beginPath(); c.roundRect(-130, -60, 260, 122, 12); c.fill();
        c.strokeStyle = '#d5362a'; c.lineWidth = 4; c.beginPath(); c.roundRect(-121, -51, 242, 104, 7); c.stroke();
        c.textAlign = 'center'; c.fillStyle = '#14305c'; c.font = `900 54px ${FONT}`; c.fillText(label[0], 0, 6, 226); c.fillStyle = '#4d6788'; c.font = `600 21px ${FONT}`; c.fillText(label[1], 0, 40, 226);
        c.restore();
    }
    return v;
}
const FONT = '"Noto Sans KR", system-ui, -apple-system, "Malgun Gothic", "Apple SD Gothic Neo", sans-serif';

/* ── 튀는 과즙 · 번지는 고리 · 떠오르는 점수 ── */
let bits = [], rings = [], pops = [];
function splash(x, y, l, n, r) {
    const L = LOOK[Math.min(l, TOP)], q = calm.matches ? 0 : n;
    for (let i = 0; i < q; i++) { const a = Math.random() * TAU, v = 90 + Math.random() * 60 + r * 3.2 * Math.random(); bits.push({ x: x + Math.cos(a) * r * .7, y: y + Math.sin(a) * r * .7, vx: Math.cos(a) * v, vy: Math.sin(a) * v - 90, r: 2 + Math.random() * (2.5 + r * .06), t: 0, f: .45 + Math.random() * .3, c: i % 3 ? L.base : '#fff' }); }
    rings.push({ x, y, r, t: 0, c: L.base });
}
const pop = (x, y, text, size, color, hold = .9, tag = '') => { if (tag) pops = pops.filter(p => p.tag !== tag); pops.push({ x, y: Math.max(18, y), text, size, color, t: 0, hold, tag }); };     // tag가 같으면 앞의 말을 지우고 새로 띄움
function flow(dt) {
    for (const b of bits) { b.t += dt; b.vy += 900 * dt; b.x += b.vx * dt; b.y += b.vy * dt; }
    for (const r of rings) r.t += dt;
    for (const p of pops) p.t += dt;
    bits = bits.filter(b => b.t < b.f);
    rings = rings.filter(r => r.t < .38);
    pops = pops.filter(p => p.t < p.hold);
}
function word(c, p) {
    const a = p.t / p.hold, k = p.t < .12 ? .5 + p.t / .12 * .65 : p.t < .2 ? 1.15 - (p.t - .12) / .08 * .15 : 1;
    c.save();
    c.translate(p.x, p.y - 26 * a);
    c.scale(k, k);
    c.globalAlpha = a > .7 ? (1 - a) / .3 : 1;
    c.font = `900 ${p.size}px ${FONT}`;
    c.textAlign = 'center';
    const half = c.measureText(p.text).width / 2 + 6;     // 병 밖으로 잘리지 않게
    if (p.x - half < -8) c.translate(half - 8 - p.x, 0); else if (p.x + half > W + 8) c.translate(W + 8 - half - p.x, 0);
    c.lineWidth = p.size * .26; c.lineJoin = 'round'; c.strokeStyle = '#14305c';
    c.strokeText(p.text, 0, 0);
    c.fillStyle = p.color; c.fillText(p.text, 0, 0);
    c.restore();
}

/* ── 바람에 떠다니는 것 ── 봄 꽃잎 · 여름 잠자리(밤에는 반딧불이) · 가을 낙엽 · 겨울 눈 */
let air = [], airWas = null;
const FLY = SEASON === 'summer';
/* k: 네 가지 가운데 몇 번째 */
const speck = (c, k) => stamp(c, `speck ${k} ${dark}`, ...(FLY && !dark ? [-22, -20, 44, 40, 1] : [-12, -12, 24, 24, .8]), q => {
    const T = hues();
    if (SNOW) oval(q, 0, 0, 10, 10, dark ? 'rgba(214,226,255,.75)' : '#fff');
    else if (SEASON === 'spring') { q.translate(0, 6); fill(q, PETAL, T.ink(k & 1 ? '#ffd3e2' : '#ffbfd5')); }
    else if (SEASON === 'autumn') { if (k === 3) ginkgo(q, 0, 0, 10, 0, T); else maple(q, 0, 0, 10, 0, T.ink(LEAVES[k])); }
    else if (dark) { glow(q, 0, 0, 12, 'rgba(226,255,130,.95)', 'rgba(190,255,90,0)'); oval(q, 0, 0, 2.6, 2.6, '#fbffd8'); }
    else dragonfly(q, T);
});
function drift(c, w, h, dt) {
    if (calm.matches) return;
    if (airWas !== dark) {     // 낮밤이 바뀌면 새로 (여름은 낮과 밤에 나오는 것이 다름)
        airWas = dark;
        air = Array.from({ length: SNOW ? 34 : FLY ? dark ? 16 : 3 : SEASON === 'spring' ? 20 : 12 }, (_, i) => ({ x: Math.random(), y: Math.random() * (FLY && !dark ? .3 : 1), r: SNOW ? .8 + Math.random() * 1.9 : FLY ? 1 : 5 + Math.random() * 3, v: .03 + Math.random() * .05, p: Math.random() * 7, k: i % 4, at: 0, way: 1 }));
    }
    for (const f of air) {
        c.save();
        if (FLY && !dark) {     // 잠자리: 가만히 떠 있다가 휙 옮겨 감
            if (clockT > f.at) { f.at = clockT + 1.8 + Math.random() * 3.5; f.tx = .04 + Math.random() * .92; f.ty = .03 + Math.random() * .34; f.way = f.tx < f.x ? -1 : 1; }
            const k = 1 - Math.exp(-2.2 * dt);
            f.x += (f.tx - f.x) * k; f.y += (f.ty - f.y) * k;
            c.translate(f.x * w, f.y * h + Math.sin(clockT * 2.1 + f.p) * 4);
            c.scale(f.way * .8, .8);
        } else if (FLY) {     // 반딧불이: 천천히 맴돌며 깜빡임
            c.globalAlpha = Math.max(0, Math.sin(clockT * 1.1 + f.p)) ** .7;
            c.translate((f.x + Math.sin(clockT * .31 + f.p) * .05) * w, (.25 + f.y * .7 + Math.sin(clockT * .43 + f.p * 2) * .03) * h);
        } else {
            f.y += f.v * dt * (SNOW ? 1 : .8);
            if (f.y > 1.03) { f.y = -.03; f.x = Math.random(); }
            c.translate((f.x + Math.sin(clockT * .7 + f.p) * (SNOW ? .02 : .045)) * w, f.y * h);
            if (!SNOW) { c.rotate(f.p + Math.sin(clockT * .8 + f.p) * 1.3); c.scale(f.r / 10 * (.3 + .7 * Math.abs(Math.sin(clockT * .9 + f.p))), f.r / 10); }     // 팔랑팔랑 뒤집히며
            else c.scale(f.r / 10, f.r / 10);
        }
        speck(c, f.k);
        c.restore();
    }
}

/* ── 까치 ── */
const bird = { x: W / 2, dir: 1, beat: 0, mood: '', until: 0, open: 0, y: 0 };
let aim = W / 2;             // 떨어뜨릴 자리
let clockT = 0;              // 그림이 움직이는 시각
const glass = (c, front) => stamp(c, `jar ${front} ${dark}`, -20, -24, W + 40, H + 44, 1, q => (front ? jarFront : jarBack)(q));
const feather = (c, dim) => stamp(c, 'wing ' + dim, -54, -66, 66, 82, .82, q => wing(q, dim));
const torso = (c, mood, open, blink) => stamp(c, `body ${mood} ${open} ${blink}`, -100, -78, 164, 82, .82, q => body(q, mood, open / 2, blink));
const feel = (mood, sec) => { bird.mood = mood; bird.until = clockT + sec; };
function fly(c, dt) {
    const l = G.now, r = FRUIT[l].r, to = inside(aim, l), gap = to - bird.x;
    bird.x += gap * (1 - Math.exp(-26 * dt));
    if (Math.abs(gap) > 3) bird.dir += (Math.sign(gap) - bird.dir) * Math.min(1, dt * 14);
    else bird.dir += ((bird.dir < 0 ? -1 : 1) - bird.dir) * Math.min(1, dt * 14);
    if (bird.mood && clockT > bird.until) bird.mood = '';
    const mood = G.danger > .5 ? 'scare' : bird.mood;
    bird.beat += dt * (mood === 'scare' ? 26 : 15 + Math.min(9, Math.abs(gap) * .1));
    bird.open += ((bird.mood === 'joy' && Math.sin(clockT * 26) > 0 ? 1 : mood === 'scare' ? .8 : 0) - bird.open) * Math.min(1, dt * 24);
    const held = G.wait <= 0 ? 1 : Math.max(0, 1 - G.wait / .2), rest = G.wait > 0 ? Math.sin(Math.min(1, (REST - G.wait) / REST) * Math.PI) : 0;
    const bob = Math.sin(bird.beat) * 2.2, y = -16 - r * 2 * held - rest * 12 + bob;
    bird.y = y;
    if (held > 0) fruit(c, l, bird.x, -16 - r + bob, r * held, Math.max(-.35, Math.min(.35, -gap * .012)), '', clockT % 3.1 < .1, 0, .6);
    c.save();
    c.translate(bird.x, y);
    c.scale((Math.abs(bird.dir) < .15 ? .15 : bird.dir) * .82, .82);
    const flap = -.62 + Math.sin(bird.beat) * .82, open = Math.round(bird.open * 2);
    const plume = (a, dim) => { c.save(); c.translate(-5, -42); c.rotate(a); feather(c, dim); c.restore(); };
    plume(flap * .8 + .28, true);
    torso(c, mood, open, mood !== 'joy' && clockT % 3.7 < .1);
    plume(flap, false);
    c.restore();
}

/* ── 한 장면 ── part: 두 걸음 사이의 어디쯤인지 (움직임이 고르게 보이게) */
let sway = 0;
function draw(part, dt) {
    const { w, h, d } = view, T = hues(), c = ctx;
    clockT += dt;
    flow(dt);
    if (want) {
        const k = 1 - Math.exp(-11 * dt);
        for (const n of ['s', 'x', 'y']) view[n] += (want[n] - view[n]) * k;
        if (Math.abs(want.s - view.s) * 500 + Math.abs(want.x - view.x) + Math.abs(want.y - view.y) < .6) { Object.assign(view, want); want = null; }
    }
    c.setTransform(d, 0, 0, d, 0, 0);
    if (fade < 1 && backWas) {
        fade = Math.min(1, fade + dt / .3);
        c.drawImage(backWas, 0, 0, w, h);
        c.globalAlpha = fade; c.drawImage(back, 0, 0, w, h); c.globalAlpha = 1;
        if (fade === 1) backWas = null;
    } else c.drawImage(back, 0, 0, w, h);
    drift(c, w, h, dt);
    const amp = G.shake > 0 ? Math.min(1, G.shake * 3) : 0;
    sway = amp ? Math.sin(clockT * 44) * 9 * amp : 0;
    c.setTransform(d * view.s, 0, 0, d * view.s, d * (view.x + sway * view.s), d * view.y);
    if (amp) { c.translate(W / 2, H); c.rotate(sway * .0028); c.translate(-W / 2, -H); }
    glass(c, false);
    /* 안내선과 떨어질 자리 */
    const showing = G.mode === 'play' && G.wait <= 0 && !demo;
    if (showing) {
        const x = inside(aim, G.now), r = FRUIT[G.now].r, { y } = landing(x, G.now);
        if (y > 0) {
            c.strokeStyle = T.guide; c.lineWidth = 2.4; c.lineCap = 'round'; c.setLineDash([.1, 9]);
            c.beginPath(); c.moveTo(x, 6); c.lineTo(x, y - r); c.stroke();
            c.setLineDash([5, 7]); c.beginPath(); c.arc(x, y, r - 1, 0, TAU); c.stroke(); c.setLineDash([]);
        }
    }
    const look = falling && falling.r ? falling : null;
    for (const f of [...fs].sort((a, b) => b.l - a.l || a.id - b.id)) {
        const x = f.px + (f.x - f.px) * part, y = f.py + (f.y - f.py) * part, a = f.pa + (f.a - f.pa) * part;
        const same = showing && f.l === G.now, born = f.born && f.t < .32 ? 1 + Math.sin(f.t / .32 * Math.PI) * .1 : 1;
        let mood = '', gx = 0, gy = 0;
        if (G.mode === 'over') mood = 'worry';
        else if (f.o > .35 || G.danger > 1 && f.y < 150) mood = 'worry';
        else if (f.joy > clockT) mood = 'joy';
        else if (f.t < 1 && f.vy > 330 && !f.born || G.shake > 0) mood = 'fall';
        else if (!same && clockT - (f.woke || 0) > 8 + f.id % 7) mood = 'sleep';
        if (same) { const d = Math.hypot(bird.x - x, y + 40) || 1; gx = (bird.x - x) / d; gy = -(y + 40) / d; }
        else if (look && look !== f) { const d = Math.hypot(look.x - x, look.y - y) || 1; gx = (look.x - x) / d; gy = (look.y - y) / d; }
        const j = f.jt === undefined ? 0 : f.jq * Math.exp(-8 * (clockT - f.jt)) * Math.cos(30 * (clockT - f.jt));
        fruit(c, f.l, x, y, f.r * born, a, mood, (clockT + f.id * 1.37) % 4.1 < .11, gx, gy, Math.abs(j) > .003 ? j : 0, f.ja || 0);
    }
    for (const r of rings) { const k = r.t / .38; c.globalAlpha = (1 - k) * .8; c.strokeStyle = r.c; c.lineWidth = 9 * (1 - k) + 1; c.beginPath(); c.arc(r.x, r.y, r.r * (1 + k * .55), 0, TAU); c.stroke(); c.strokeStyle = '#fff'; c.lineWidth = 3 * (1 - k); c.stroke(); }
    c.globalAlpha = 1;
    glass(c, true);
    for (const b of bits) { c.globalAlpha = Math.min(1, (b.f - b.t) * 5); oval(c, b.x, b.y, b.r, b.r, b.c); }
    c.globalAlpha = 1;
    /* 넘치려고 할 때: 붉은 줄, 넘친 과일에 남은 시간 */
    if (G.danger > .35) {
        c.globalAlpha = Math.min(1, (G.danger - .35) * 2) * (.65 + .35 * Math.sin(clockT * 12));
        line(c, `M4 0H${W - 4}`, '#ff3b2f', 5);
        c.globalAlpha = 1;
        for (const f of fs) if (f.o > .35 && G.mode === 'play') { c.strokeStyle = '#ff3b2f'; c.lineWidth = 6; c.lineCap = 'round'; c.beginPath(); c.arc(f.x, f.y, f.r + 5, -Math.PI / 2, -Math.PI / 2 + TAU * Math.min(1, f.o / LIMIT)); c.stroke(); }
    }
    fly(c, dt);
    for (const p of pops) word(c, p);
}
