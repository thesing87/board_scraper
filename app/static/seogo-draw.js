// 서고의 밤: 그리기. 규칙(seogo-sim.js)의 지금 모습을 붓(seogo-pen.js)으로 그림.
// 받은 그림(seogo/sheet.webp, 자리는 seogo-art.js)은 화면 배율에 맞게 한 번만 구워 큰 한 장(ATLAS)에 모아 두고 잘라 씀
'use strict';

const OUT = '#1c1226', CREAM = '#fff3da', SEAL = '#e5483f';
/* 길(path)을 칠함 · 선을 그음 · 타원 */
const fill = (c, d, f) => { c.fillStyle = f; c.fill(new Path2D(d)); };
const line = (c, d, s, w) => { c.strokeStyle = s; c.lineWidth = w; c.lineCap = c.lineJoin = 'round'; c.stroke(new Path2D(d)); };
const oval = (c, x, y, a, b, f, r = 0) => { c.fillStyle = f; c.beginPath(); c.ellipse(x, y, a, b, r, 0, TAU); c.fill(); };

/* ───────── 그림 받기 ───────── */
const picture = k => new Promise((ok, no) => { const i = new Image(); i.onload = () => ok(i); i.onerror = no; i.src = `/seogo/${k}.webp?v=${ART_V}`; });
let SHEET = null, BOARDS = null;     // 그림 묶음, 마룻바닥
const loaded = Promise.all([picture('sheet'), picture('floor')]).then(([a, b]) => { SHEET = a; BOARDS = b; });
/* 글쇠에 새길 글자 */
[...'ㄱㄴㄷㄹㅁㅂㅅㅎ'].forEach((t, i) => { ART['type' + i] = { ...ART.key, t }; });
/* 그림 한 장면을 가운데가 (0,0)이 되게 찍음 */
function stick(c, k, f = 0) {
    const { w, h, at, t } = ART[k];
    c.imageSmoothingQuality = 'high';
    c.drawImage(SHEET, ...at[f], -w / 2, -h / 2, w, h);
    if (!t) return;
    c.fillStyle = '#4b2a7c'; c.font = '700 12px "Noto Sans KR","Malgun Gothic",sans-serif'; c.textAlign = 'center'; c.textBaseline = 'middle';
    c.fillText(t, 0, -1.6);
}

const app = $('app'), stage = $('stage');
const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
const joy = { on: false, id: 0, x0: 0, y0: 0, x: 0, y: 0 };     // 손가락을 댄 곳과 지금 있는 곳

/* ───────── 그림 굽기 ───────── */
const sheet = (w, h) => {
    const v = document.createElement('canvas');
    v.width = Math.max(1, Math.ceil(w));
    v.height = Math.max(1, Math.ceil(h));
    return v;
};
const free = (...list) => { for (const v of list) v.width = v.height = 0; };     // 다 쓴 캔버스는 기다리지 않고 바로 돌려줌
/* 화면 글자 옆에만 쓰는 그림 (게임판에는 나오지 않음) */
const ONLY_ICON = new Set(['rug', 'key', 'coffee', 'mark', 'glass', 'shoes', 'coat', 'clip', 'sand', 'pencil', 'wax', 'milk', 'bag', 'lampI', 'penE', 'moonE', 'sealE', 'pressE', 'swampE', 'compassE']);

/* 그림 하나를 배율 s로 구움 → { r 그림, rh 맞아서 하얘진 것 } */
function bake(k, f, s, hot) {
    const { w, h, foot, wide } = ART[k], W = (w + 4) * s, H = (h + 4 + (foot ? wide * .16 : 0)) * s, out = { r: sheet(W, H) };
    const c = out.r.getContext('2d');
    c.translate(out.r.width / 2, out.r.height / 2);
    c.scale(s, s);
    if (foot) oval(c, 0, foot, wide * .36, wide * .12, 'rgba(12,6,20,.42)');     // 발밑 그림자
    stick(c, k, f);
    if (hot) {
        out.rh = sheet(W, H);
        const z = out.rh.getContext('2d');
        z.drawImage(out.r, 0, 0);
        z.globalCompositeOperation = 'source-atop';
        z.fillStyle = `rgba(255,255,255,${hot})`;
        z.fillRect(0, 0, W, H);
    }
    return out;
}
/* 단추와 카드에 쓰는 작은 그림 (data 주소). 납작한 그림은 비스듬히 놓아 칸을 채움 */
const TILT = { quill: [-.78, 1.24], plane: [-.55, 1.12], paperDragon: [-.35, 1.1], ruler: [-.7, 1.26], pencil: [-.78, 1.24] };
const icons = {};
function icon(k) {
    if (icons[k]) return icons[k];
    const { w, h } = ART[k], [turn, zoom] = TILT[k] || [0, 1], im = bake(k, 0, 96 * zoom / Math.max(w, h)).r;
    let v = im;
    if (turn) {
        v = sheet(116, 116);
        const c = v.getContext('2d');
        c.translate(58, 58);
        c.rotate(turn);
        c.drawImage(im, -im.width / 2, -im.height / 2);
    }
    return icons[k] = v.toDataURL();
}

/* 바닥에 깔린 것: 양탄자 · 창으로 든 달빛 · 흩어진 종이 · 펼친 책 · 먹물 웅덩이 둘 (테두리 없이 구움) */
const FLOORART = {
    rug: [ART.rug.w, ART.rug.h, c => { stick(c, 'rug'); c.globalCompositeOperation = 'source-atop'; c.fillStyle = 'rgba(28,12,40,.42)'; c.fillRect(-200, -200, 400, 400); }],     // 적보다 튀지 않게 가라앉힘
    moon: [270, 230, c => {
        for (let r = 0; r < 3; r++) for (let q = 0; q < 2; q++) {
            const x = -92 + q * 82 + r * 26, y = -96 + r * 64;
            fill(c, `M${x} ${y}H${x + 72}L${x + 94} ${y + 54}H${x + 22}Z`, 'rgba(150,176,255,.15)');
        }
    }],
    papers: [90, 74, c => {
        for (const [x, y, r] of [[-16, 6, -.4], [14, -8, .25], [6, 14, .8]]) {
            c.save(); c.translate(x, y); c.rotate(r);
            fill(c, 'M-13 -17H13V17H-13Z', 'rgba(222,208,214,.42)'); line(c, 'M-8 -10H8M-8 -4H8M-8 2H3', 'rgba(60,40,66,.5)', 1.4);
            c.restore();
        }
    }],
    open: [80, 54, c => {
        c.rotate(-.12);
        fill(c, 'M-32 -17H32V19H-32Z', 'rgba(74,38,70,.9)');
        fill(c, 'M-29 -17Q-14 -22 0 -15V17Q-14 11 -29 16Z', 'rgba(214,200,208,.55)'); fill(c, 'M29 -17Q14 -22 0 -15V17Q14 11 29 16Z', 'rgba(190,174,190,.5)');
        line(c, 'M-24 -10Q-14 -13 -5 -9M-24 -3Q-14 -6 -5 -2M24 -10Q14 -13 5 -9M24 -3Q14 -6 5 -2', 'rgba(60,40,66,.5)', 1.4);
    }],
    puddle: [120, 120, c => puddle(c, '#6f8cff', '#2a2f86', '#3f4bc0')],
    swamp: [120, 120, c => puddle(c, '#b08cff', '#2b1c5e', '#4b3696')],
};
function puddle(c, rim, deep, light) {
    const blob = r => { let d = ''; for (let i = 0; i <= 18; i++) { const a = i / 18 * TAU, q = r * (1 + Math.sin(a * 3 + 1) * .06 + Math.sin(a * 5) * .045); d += `${i ? 'L' : 'M'}${Math.cos(a) * q} ${Math.sin(a) * q}`; } return d + 'Z'; };
    c.lineJoin = 'round';
    c.globalAlpha = .8;
    fill(c, blob(50), deep);
    c.globalAlpha = .9;
    line(c, blob(50), rim, 3);
    c.globalAlpha = .5;
    fill(c, blob(33), light);
    c.globalAlpha = .85;
    oval(c, -20, -22, 11, 4.4, rim, -.5);
    oval(c, 24, 16, 4, 4, rim);
    oval(c, 12, 28, 2.4, 2.4, rim);
}
const LAY = ['rug', 'moon', 'papers', 0, 'moon', 'open', 'papers', 0, 'moon', 'rug', 0, 'open'];     // 330칸마다 하나씩, 자리에 따라 정해짐
const hash = (x, y) => { let h = Math.imul(x, 374761393) ^ Math.imul(y, 668265263); h = Math.imul(h ^ h >>> 13, 1274126177); return (h ^ h >>> 16) >>> 0; };
/* 마룻바닥 한 칸 (이어 붙임): 그림의 네 가장자리가 서로 이어짐 */
function planks(z) {
    const n = Math.max(64, Math.round(380 * z)), v = sheet(n, n), c = v.getContext('2d');
    c.imageSmoothingQuality = 'high';
    c.drawImage(BOARDS, 0, 0, n, n);
    return v;
}

let SPR = {}, DECO = {}, SPLAT = {}, GLOW = [], DIGIT = [], PAPER = {}, TILE = 256;     // TILE: 마룻바닥 한 칸의 크기
const FONT = '"Noto Sans KR","Malgun Gothic",system-ui,sans-serif';
/* 가운데가 (0,0)인 캔버스에 그려서 돌려줌 */
function panel(w, h, z, draw) {
    const v = sheet(w * z, h * z), c = v.getContext('2d');
    c.translate(v.width / 2, v.height / 2);
    c.scale(z, z);
    draw(c);
    return v;
}
function bakeAll() {
    const z = baked, all = [];
    SPR = {};
    for (const k in ART) {
        if (ONLY_ICON.has(k)) continue;
        SPR[k] = ART[k].at.map((_, f) => bake(k, f, z, ART[k].hot));
        for (const s of SPR[k]) for (const side in s) all.push([s, side]);
    }
    DECO = {};
    for (const k in FLOORART) DECO[k] = panel(FLOORART[k][0], FLOORART[k][1], z, FLOORART[k][2]);
    SPLAT = {};
    for (const color of [...new Set(Object.values(MOB).map(m => m.c)), '#1c0f18']) SPLAT[color] = panel(60, 60, z, c => {     // 쓰러진 자리의 얼룩 (맨 끝 색은 불에 탄 자리)
        for (const [x, y, r] of [[0, 0, 12], [13, 5, 6], [-14, -4, 5], [5, -14, 4.4], [-7, 14, 5.4], [20, -8, 2.6], [-21, 9, 2.4]]) oval(c, x, y, r, r, color);
    });
    GLOW = [['255,206,120', '255,226,160'], ['214,226,255', '255,244,206']].map(([a, b]) => panel(212, 212, z, c => {     // 등불과 보름달의 둥근 빛
        const g = c.createRadialGradient(0, 0, 10, 0, 0, 100);
        g.addColorStop(0, `rgba(${b},.30)`); g.addColorStop(.75, `rgba(${a},.17)`); g.addColorStop(1, `rgba(${a},.24)`);
        c.fillStyle = g;
        c.beginPath(); c.arc(0, 0, 100, 0, TAU); c.fill();
        c.strokeStyle = `rgba(${b},.75)`; c.lineWidth = 2; c.setLineDash([10, 7]); c.stroke();
    }));
    const letters = (c, color, px, t) => { c.font = `800 ${px}px ${FONT}`; c.textAlign = 'center'; c.textBaseline = 'middle'; c.fillStyle = color; c.fillText(t, 0, 2); };
    PAPER = { seal: panel(110, 110, z, c => { c.strokeStyle = SEAL; c.lineWidth = 6; c.strokeRect(-41, -41, 82, 82); c.lineWidth = 2; c.strokeRect(-34, -34, 68, 68); letters(c, SEAL, 32, '확인'); }) };     // 도장이 찍힌 자국
    PAPER.night = panel(100, 100, z, c => {     // 등불 둘레는 따뜻하게, 바깥은 어둡게 (바닥에만 덮어 적은 또렷하게 보임)
        const g = c.createRadialGradient(0, 0, 0, 0, 0, 50);
        for (const [at, color] of [[0, 'rgba(255,196,104,.2)'], [.2, 'rgba(255,176,92,.1)'], [.38, 'rgba(30,14,44,0)'], [1, 'rgba(12,5,26,.56)']]) g.addColorStop(at, color);
        c.fillStyle = g;
        c.fillRect(-50, -50, 100, 100);
    });
    PAPER.pointer = panel(60, 60, z, c => { oval(c, 0, 0, 17, 17, CREAM); fill(c, 'M26 0L13.6 8.4V-8.4Z', CREAM); });     // 화면 밖의 물건을 가리키는 것
    PAPER.white = panel(4 / z, 4 / z, z, c => { c.fillStyle = '#fff'; c.fillRect(-4, -4, 8, 8); });     // 붓이 도형을 칠할 때 쓰는 흰 점
    DIGIT = [['#ffffff', 12], ['#ffd86e', 17]].map(([color, px]) => Array.from({ length: 10 }, (_, i) => panel(px * .62 + 5, px + 6, z, c => {
        c.font = `800 ${px}px ${FONT}`; c.textAlign = 'center'; c.textBaseline = 'middle'; c.lineJoin = 'round';
        c.strokeStyle = OUT; c.lineWidth = 3.4; c.strokeText(i, 0, 0);
        c.fillStyle = color; c.fillText(i, 0, 0);
    })));
    for (const group of [DECO, SPLAT, GLOW, PAPER, ...DIGIT]) for (const k in group) all.push([group, k]);
    packAtlas(all);
}
/* all: [담긴 곳, 이름] 목록의 캔버스들을 한 장에 모으고, 그 자리에 { x, y, width, height, 큰 장에서의 비율 u0~v1 }을 넣음 */
function packAtlas(all) {
    const W = Math.min(pen.limit, baked > 1.6 ? 4096 : 2048), spots = all.map(([o, k]) => ({ o, k, v: o[k] })).sort((a, b) => b.v.height - a.v.height);
    let x = 0, y = 0, row = 0;
    for (const s of spots) {
        if (x + s.v.width + 2 > W) { x = 0; y += row + 2; row = 0; }
        s.x = x;
        s.y = y;
        x += s.v.width + 2;
        row = Math.max(row, s.v.height);
    }
    const big = sheet(W, y + row), H = big.height, c = big.getContext('2d');
    for (const s of spots) {
        const { width, height } = s.v;
        c.drawImage(s.v, s.x, s.y);
        s.o[s.k] = { x: s.x, y: s.y, width, height, u0: s.x / W, v0: s.y / H, u1: (s.x + width) / W, v1: (s.y + height) / H };
        free(s.v);
    }
    pen.load(big, PAPER.white);
}

/* ───────── 화면 크기와 화질 ───────── */
let quality = 1;             // 느린 기기에서는 해상도를 낮춤 (seogo.js의 adapt)
let full = 0, baked = 0;     // 화질을 낮추지 않았을 때의 배율, 그림을 구운 배율
function resize(force) {
    const w = stage.clientWidth, h = stage.clientHeight;
    if (!w || !h || !SHEET) return;
    const dpr = Math.min(2, window.devicePixelRatio || 1), want = clamp(Math.sqrt(w * h) / 545, .82, 1.7) * dpr;     // 어느 기기에서나 비슷한 넓이가 보이게
    if (force === true || !full || Math.abs(want / full - 1) > .06) {
        full = want;
        baked = Math.min(full, pen.limit / 1500);     // 그림 한 장의 크기에 한도가 있는 기기에서는 조금 작게 구워 늘려 그림
        bakeAll();
    }
    const z = full * quality;
    cv.width = Math.round(w * dpr * quality);
    cv.height = Math.round(h * dpr * quality);
    view.z = z;
    view.w = cv.width / z;
    view.h = cv.height / z;
    ratio = z / baked;
    const tile = planks(z);
    TILE = tile.width;
    pen.lay(tile);
}

/* ───────── 적과 주인공 ───────── */
function bar(x, y, w, v, color, h = 5) {
    box(x - w / 2 - 1.5, y - 1.5, w + 3, h + 3, OUT);
    box(x - w / 2, y, w, h, '#5b4a66');
    box(x - w / 2, y, w * clamp(v, 0, 1), h, color);
}
const aim = (e, length, width, alpha) => dash(e.x, e.y, e.ax, e.ay, length, width, '#ff5046', alpha);     // 돌진하기 전의 붉은 선
function drawFoe(e) {
    const still = e.stun > 0, size = e.b.sc || 1;
    let frame = still ? 0 : (e.ph * .8 | 0) & 1, x = e.x, y = e.y, swell = 1, hot = e.fl > 0, alpha = 1;
    let q = still ? 0 : Math.sin(e.ph * 1.7) * .055;     // 숨 쉬듯 조금씩 늘고 줄어듦
    if (e.k === 'crane' && e.st === 1) { x += Math.sin(e.tm * 70) * 1.8; aim(e, 217, 3, .25 + (.7 - e.tm) * .6); }
    else if (e.k === 'bat') y += Math.sin(e.ph * 1.1) * 4;
    else if (e.k === 'mimic') { frame = e.st; if (e.st) y -= Math.sin(clamp(e.tm / .42, 0, 1) * Math.PI) * 13; q *= e.st ? 0 : 2; }
    else if (e.k === 'ember' && e.st === 1) {     // 부풀며 깜빡임: 터질 자리도 보여 줌
        const p = 1 - e.tm / FUSE;
        swell = 1 + p * .55;
        hot = (e.tm * 14 | 0) % 2 === 0;
        disc(e.x, e.y, BLAST, '#ff6e32', .1 + p * .16);
        hoop(e.x, e.y, BLAST, 2.4, '#ff9650', .4 + p * .5);
    } else if (e.k === 'ghost') { alpha = .86; y += Math.sin(e.ph * .7) * 5; }
    else if (e.b.boss && e.st === 1) { x += Math.sin(e.tm * 70) * 2.4; aim(e, 330, 9, .22 + (.95 - e.tm) * .5); }
    const set = SPR[e.b.art || e.k], s = set[frame % set.length];
    put(hot ? s.rh : s.r, x, y, size * swell * (1 - q) * (e.dir < 0 ? -1 : 1), size * swell * (1 + q), 0, alpha);
    if (e.k === 'golem' && e.hp < e.mh) bar(e.x, e.y + 45, 46, e.hp / e.mh, '#ff5d52', 4);
}
function drawHero() {
    if (G.mode === 'down') { const p = Math.min(1, (1.3 - G.end) * 2.4); put(SPR.hero[0].r, G.x, G.y + p * 10, G.face, 1, G.face * p * 1.45); return; }
    const walking = G.walk > 0, s = SPR.hero[walking ? 1 + (G.walk | 0) % 2 : 0];
    const hop = walking ? Math.abs(Math.sin(G.walk * Math.PI)) * 2.6 : Math.sin(G.t * 2.4) * .6, blink = G.hit > 0 && (G.hit * 14 | 0) % 2;
    put(blink ? s.rh : s.r, G.x, G.y - hop, G.face, 1, 0, blink ? .85 : 1);
}
function drawCat() {
    const w = weapon('cat'), p = G.cat;
    if (!w || !p) return;
    const im = SPR[w.e ? 'tiger' : 'cat'][p.moving ? (p.ph * 9 | 0) & 1 : 1].r, k = G.m.area, side = p.dir < 0 ? -k : k, hop = p.moving ? Math.abs(Math.sin(p.ph * 14)) * 5 : 0;
    if (p.run > 0) put(im, p.x - p.vx * .045, p.y - p.vy * .045 - hop, side, k, 0, .28);     // 잔상
    put(im, p.x, p.y - hop, side, k);
}

/* ───────── 한 장면 ───────── */
const seen = [];
function drawFloor(hw, hh) {
    const inside = n => (Math.round(n * view.z) % TILE + TILE) % TILE;
    pen.floor(inside(ox), inside(oy), TILE);
    for (let gy = Math.floor((oy - 130) / 330); gy * 330 < oy + hh * 2 + 130; gy++) for (let gx = Math.floor((ox - 140) / 330); gx * 330 < ox + hw * 2 + 140; gx++) {
        const h = hash(gx, gy), k = LAY[h % 12];
        if (k) put(DECO[k], gx * 330 + 100 + (h >> 5 & 127), gy * 330 + 100 + (h >> 13 & 127));
    }
    const wide = Math.hypot(hw, hh) * 2.1 / 100;
    if (!lite) put(PAPER.night, G.x, G.y, wide, wide);
}
/* 바닥에 붙은 것: 얼룩 · 웅덩이 · 등불 빛 · 터질 자리 · 조각 · 물건 */
function drawGround() {
    for (const s of marks.a) {
        const a = 1 - s.t / s.l;
        if (s.k === 'mark') put(PAPER.seal, s.x, s.y, s.s, s.s, s.o, Math.min(1, a * 1.5) * .9);
        else if (s.k === 'burn') put(SPLAT['#1c0f18'], s.x, s.y, s.s * 2, s.s * 1.6, s.o, a * .7);
        else put(SPLAT[s.c], s.x, s.y, s.s, s.s * .7, s.o, a * .38);
    }
    for (const p of pools.a) {
        const grow = Math.min(1, p.t * 6), k = p.r / 50 * (grow + Math.sin(p.t * 5) * .02);
        put(DECO[p.e ? 'swamp' : 'puddle'], p.x, p.y, k, k * .94, p.o, Math.min(1, (p.l - p.t) * 2.4) * .92);
    }
    const lamp = weapon('lamp');
    if (lamp && lamp.r) { const k = lamp.r / 100 * (1 + lamp.p * .035); put(GLOW[lamp.e ? 1 : 0], G.x, G.y, k, k, G.t * .12, .72 + lamp.p * .28); }
    if (G.pulse > 0 && G.mode !== 'dawn') hoop(G.x, G.y, 20 + Math.max(0, .4 - G.pulse) * 240, 5, '#aefcf0', G.pulse * 2);
    if (G.mode === 'dawn') disc(G.x, G.y, (2.4 - G.end) * 420, '#ffe9a8', .3);
    for (const z of traps.a) {
        const p = 1 - clamp(z.t / z.w, 0, 1);
        disc(z.x, z.y, z.r * p, '#ff6e32', .34);
        hoop(z.x, z.y, z.r, 2.6, '#ff8c46', .45 + p * .5);
    }
    for (const g of gems.a) put(SPR[g.coin ? 'coin' : g.v < 3 ? 'gem1' : g.v < 10 ? 'gem2' : 'gem3'][0].r, g.x, g.y + Math.sin(G.t * 4 + g.t) * 1.6);
    for (const o of items) {
        disc(o.x, o.y, 27, '#ffe8a0', .16 + Math.sin(o.t * 5) * .06);
        put(SPR[o.k][0].r, o.x, o.y + Math.sin(o.t * 4) * 3);
    }
    for (const s of drops.a) if (s.k === 'stamp' && s.t < s.w) disc(s.x, s.y, s.r * (1 - s.t / s.w * .6), SEAL, .26);
}
/* 휘두르거나 터진 자리 */
function drawCut(q) {
    if (q.t < 0) return;
    const p = clamp(q.t / q.w, 0, 1);
    if (q.k === 'boom') {
        const r = q.r * (.4 + .6 * Math.sqrt(p));
        disc(q.x, q.y, r, q.c, (1 - p) * .3);
        hoop(q.x, q.y, r, 1 + 6 * (1 - p), q.c, 1 - p);
    } else if (q.k === 'ruler') {
        const a = q.a - q.half + 2 * q.half * (1 - (1 - p) ** 2);
        fan(G.x, G.y, q.r, q.a - q.half, a, '#ffe296', .4 * (1 - p));
        put(SPR.ruler[0].r, G.x + Math.cos(a) * q.r * .55, G.y + Math.sin(a) * q.r * .55, q.r * .9 / 80, Math.min(1.3, q.r / 86), a);
    } else {
        const a = q.a + p * TAU;
        for (let i = 0; i < 4; i++) fan(G.x, G.y, q.r, a - (i + 1) * .3, a, '#d6e2ff', .13);
        hoop(G.x, G.y, q.r, 2.4, '#d6e2ff', .5 * (1 - p));
        put(SPR.leg[0].r, G.x + Math.cos(a) * q.r * .52, G.y + Math.sin(a) * q.r * .52, q.r * .96 / 112, Math.min(1.6, q.r / 112), a);
    }
}
function drawShots() {
    const orbit = weapon('orbit');
    if (orbit && orbit.vis > .06) for (let i = 0, n = orbit.n || 2; i < n; i++) {
        const a = orbit.a + i * TAU / n, im = SPR[orbit.e ? 'tomeE' : 'book'][0].r, k = G.m.area * (.4 + orbit.vis * .6);
        put(im, G.x + Math.cos(a - .24) * orbit.r, G.y + Math.sin(a - .24) * orbit.r, k, k, a - .24 + 1.57, .22 * orbit.vis);
        put(im, G.x + Math.cos(a) * orbit.r, G.y + Math.sin(a) * orbit.r, k, k, a + 1.57, orbit.vis * 1.3);
    }
    if (G.dragon && G.dragon.tr.length > 3) for (let i = 8 + G.m.n * 2; i >= 0; i--) {
        const p = dragonAt(i), k = G.m.area * (i ? 1.05 - i * .045 : 1.05);
        if (p) put(SPR[i ? 'paperBody' : 'paperDragon'][0].r, p[0], p[1], k, i || Math.cos(p[2]) > 0 ? k : -k, p[2]);
    }
    for (const q of cuts.a) drawCut(q);
    for (const s of bolts.a) {
        if (s.k === 'mail' || s.k === 'parcel') { put(SPR[s.k][0].r, s.x, s.y, s.sc, s.sc, Math.sin(s.t * 13) * .16 + .001); continue; }
        const flip = s.k === 'plane' && Math.cos(s.a) < 0 ? -1 : 1;
        put(SPR[s.k === 'type' ? 'type' + s.g : s.k][0].r, s.x, s.y, s.sc, s.sc * flip, s.k === 'type' ? s.t * 6 : s.a);
    }
    for (const s of drops.a) {
        if (s.k === 'pot') {     // 포물선으로 날아가는 잉크병
            const p = clamp(1 - s.t / s.w, 0, 1);
            put(SPR.pot[0].r, s.x0 + (s.x - s.x0) * p, s.y0 + (s.y - s.y0) * p - Math.sin(p * Math.PI) * 70, .9, .9, p * 7);
        } else if (s.t < s.w * .5) {     // 위에서 내려찍는 도장. 큰 관인은 화면을 가리지 않게 조금 작게 (맞는 넓이는 바닥의 붉은 원)
            const p = s.t / (s.w * .5), k = Math.min(1.7, s.r / 46);
            put(SPR[s.e ? 'sealF' : 'stampF'][0].r, s.x, s.y - 26 * k - p * p * 240, k, k, 0, Math.min(1, 1.7 - p));
        }
    }
    for (const b of blots.a) { const k = 1 + Math.sin(b.t * 14) * .1; put(SPR[b.k][0].r, b.x, b.y, k, k); }
    for (const p of bits.a) { const s = p.s * (1 - p.t / p.l * .7); box(p.x - s / 2, p.y - s / 2, s, s, p.c); }
}
function drawNumbers() {
    for (const n of nums.a) {
        const big = n.big ? 1 : 0, str = String(n.v), w = big ? 11 : 7.8;
        const k = n.t < .08 ? .7 + n.t * 5 : 1.1 - Math.min(.1, n.t * .3), alpha = n.t > .34 ? 1 - (n.t - .34) / .16 : 1;
        for (let i = 0; i < str.length; i++) put(DIGIT[big][+str[i]], n.x + (i - (str.length - 1) / 2) * w * k, n.y, k, k, 0, alpha);
    }
}
/* 화면 밖에 있는 물건은 가장자리에서 방향을 알려 줌 */
function drawPointers(hw, hh) {
    for (const o of items) {
        const dx = o.x - G.x, dy = o.y - G.y;
        if (Math.abs(dx) < hw - 10 && Math.abs(dy) < hh - 10) continue;
        const k = Math.min((hw - 30) / Math.max(1, Math.abs(dx)), (hh - 74) / Math.max(1, Math.abs(dy))), x = G.x + dx * k, y = G.y + dy * k, a = Math.atan2(dy, dx);
        put(PAPER.pointer, x, y, 1, 1, a);
        put(SPR[o.k][0].r, x, y, .58, .58);
    }
}
function drawStick() {
    const k = view.w / stage.clientWidth, x0 = ox + joy.x0 * k, y0 = oy + joy.y0 * k;     // 손가락 자리는 화면의 길이라 게임 안의 길이로 바꿈
    disc(x0, y0, 52 * k, CREAM, .1);
    hoop(x0, y0, 52 * k, 2 * k, CREAM, .42);
    disc(ox + joy.x * k, oy + joy.y * k, 21 * k, CREAM, .62);
}
function draw() {
    const z = view.z, hw = view.w / 2, hh = view.h / 2, playing = G.mode === 'play' && !G.bot;
    let cx = G.x, cy = G.y;
    if (G.shake > .3 && !calm) { cx += rnd(-1, 1) * G.shake * .7; cy += rnd(-1, 1) * G.shake * .7; }
    ox = Math.round((cx - hw) * z) / z;
    oy = Math.round((cy - hh) * z) / z;
    drawFloor(hw, hh);
    drawGround();
    seen.length = 0;
    for (const e of foes.a) if (!e.dead && Math.abs(e.x - ox - hw) < hw + 90 && Math.abs(e.y - oy - hh) < hh + 110) seen.push(e);
    seen.sort((a, b) => a.y + a.r - b.y - b.r);     // 아래에 있는 것이 앞에 보이게
    let hero = false;
    for (const e of seen) { if (!hero && e.y + e.r > G.y + 22) { drawHero(); hero = true; } drawFoe(e); }
    if (!hero) drawHero();
    drawCat();
    drawShots();
    if (G.mode === 'play' || G.mode === 'level' || G.mode === 'pause') bar(G.x, G.y + 34, 40, G.hp / G.m.max, G.hp / G.m.max < .3 ? '#ff5d52' : '#6fdc5a');
    drawNumbers();
    if (G.wipe > 0) slab(ox + view.w * ((1 - G.wipe / .5) * 1.9 - .33) - view.h * .175, oy + hh, view.w * .17, 0, -view.h * .175, hh, '#fff0f6', .45);     // 지우개가 화면을 비스듬히 쓸고 지나감
    if (playing) { drawPointers(hw, hh); if (joy.on) drawStick(); }
    pen.done();
}
