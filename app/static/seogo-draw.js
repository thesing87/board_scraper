// 서고의 밤: 그리기. 규칙(seogo-sim.js)의 지금 모습을 붓(seogo-pen.js)으로 그림.
// 받은 그림(seogo/sheet.webp와 sheet2~4.webp, 자리는 seogo-art.js와 seogo-art2~4.js)은 화면 배율에 맞게 한 번만 구워 큰 한 장(ATLAS)에 모아 두고 잘라 씀
'use strict';

const OUT = '#1c1226', CREAM = '#fff3da', SEAL = '#e5483f';
/* 길(path)을 칠함 · 선을 그음 · 타원 */
const fill = (c, d, f) => { c.fillStyle = f; c.fill(new Path2D(d)); };
const line = (c, d, s, w) => { c.strokeStyle = s; c.lineWidth = w; c.lineCap = c.lineJoin = 'round'; c.stroke(new Path2D(d)); };
const oval = (c, x, y, a, b, f, r = 0) => { c.fillStyle = f; c.beginPath(); c.ellipse(x, y, a, b, r, 0, TAU); c.fill(); };

/* ───────── 그림 받기 ───────── */
const picture = k => new Promise((ok, no) => { const i = new Image(); i.onload = () => ok(i); i.onerror = no; i.src = artUrl(k); });
const artUrl = k => `/seogo/${k}.webp?v=${['sheet', 'floor', 'hall', 'hall-w', 'cast'].includes(k) ? ART_V : { sheet3: ART3_V, sheet4: ART4_V }[k] || ART2_V}`;
let SHEET = null, SHEET2 = null, SHEET3 = null, SHEET4 = null, CAST = null;     // 그림 묶음, 해금한 것들의 그림 묶음, 사건과 유물의 그림 묶음, 깊은 밤과 옷의 그림 묶음, 처음 화면의 견습 사서와 적들
const FLOORS = {};                                // 스테이지마다 바닥
const loaded = Promise.all(['sheet', 'sheet2', 'sheet3', 'sheet4', 'cast', 'floor', 'floor-yard', 'floor-press', 'floor-sky', 'logo'].map(picture))
    .then(([a, b, c, d, e, ...floors]) => { [SHEET, SHEET2, SHEET3, SHEET4, CAST] = [a, b, c, d, e]; ['lib', 'yard', 'press', 'sky'].forEach((k, i) => { FLOORS[k] = floors[i]; }); });
/* 글쇠에 새길 글자 */
[...'ㄱㄴㄷㄹㅁㅂㅅㅎ'].forEach((t, i) => { ART['type' + i] = { ...ART.key, t }; });
ART.blue = { ...ART.flame };                      // 푸른 불 도깨비가 쏘는 불
ART.foxGhost = { ...ART.fox2, foot: 0, hot: 0 };  // 구미호의 분신: 그림자가 없음
/* 그림 한 장면을 가운데가 (0,0)이 되게 찍음 */
function stick(c, k, f = 0) {
    const { w, h, at, t, more } = ART[k];
    c.imageSmoothingQuality = 'high';
    c.drawImage([SHEET, SHEET2, SHEET3, SHEET4][more || 0], ...at[f], -w / 2, -h / 2, w, h);
    if (!t) return;
    c.fillStyle = '#4b2a7c'; c.font = '700 12px "Noto Sans KR","Malgun Gothic",sans-serif'; c.textAlign = 'center'; c.textBaseline = 'middle';
    c.fillText(t, 0, -1.6);
}

const app = $('app'), stage = $('stage');
const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
const joy = { on: false, id: 0, x0: 0, y0: 0, x: 0, y: 0 };     // 막대의 가운데와 손가락이 지금 있는 곳

/* ───────── 그림 굽기 ───────── */
const sheet = (w, h) => {
    const v = document.createElement('canvas');
    v.width = Math.max(1, Math.ceil(w));
    v.height = Math.max(1, Math.ceil(h));
    return v;
};
const free = (...list) => { for (const v of list) v.width = v.height = 0; };     // 다 쓴 캔버스는 기다리지 않고 바로 돌려줌
/* 화면 글자 옆에만 쓰는 그림 (게임판에는 나오지 않음) */
const ONLY_ICON = new Set(['rug', 'key', 'coffee', 'mark', 'glass', 'shoes', 'coat', 'clip', 'sand', 'pencil', 'wax', 'milk', 'bag', 'lampI', 'penE', 'moonE', 'sealE', 'pressE', 'swampE', 'compassE',
    'scissorsE', 'needle', 'needleE', 'bell', 'bellE', 'clubE', 'stone', 'thimble', 'tassel', 'yeop', 'sRoll', 'sWind', 'sClock', 'sTwin', 'stLib', 'stYard', 'stPress', 'stSky', 'lock', 'rHeart', 'rFox', 'rStar', 'rMirror', 'rThorn', 'rSand', 'rLedger', 'kRice', 'kLuck', 'kBook', 'kRelic', 'deepMoon', 'endless', ...DECOS]);
/* 그 스테이지에만 나오는 것은 거기서만 구움 (큰 그림이 많아 메모리를 아낌) */
const PLACE = { boss: 'lib', rug: 'lib', papers: 'lib press', open: 'lib', moon: 'lib sky', snow: 'yard', icicle: 'yard', snowman: 'yard', ice: 'yard', steps: 'yard', plum: 'yard', jars: 'yard', gear: 'press', soldier: 'press', presser: 'press', cogs: 'press', vent: 'press', ink1: 'press', comet: 'sky', fox: 'sky', dial: 'sky', chart: 'sky', lens: 'sky',
    boss2: 'lib', arm: 'lib', snowman2: 'yard', iceUp: 'yard', presser2: 'press', fox2: 'sky', foxGhost: 'sky' };
const here = k => /^c[A-Z]/.test(k) ? k === G.coat : !PLACE[k] || PLACE[k].split(' ').includes(G.stage);     // 옷(cHan…)은 입은 것만

/* 적이 쏘는 것: 주워야 하는 조각이나 내 무기와 헷갈리지 않게 모두 밝은 테두리를 두르고, 먹물 구슬·얼음 조각·활자는 붉게 물들임 */
const SHOTS = ['blot', 'fire', 'blue', 'ball', 'wisp', 'shard', ...[0, 1, 2, 3, 4, 5, 6, 7].map(i => 'type' + i)], DYE = { blot: ['color', '#ff3a1a'], shard: ['multiply', '#ff5a3c'], type: ['multiply', '#ff8a70'] };     // color는 빛깔만 바꾸고, multiply는 밝은 그림을 물들임
let SHOT = {};
function dye(v, [how, color]) {
    const keep = sheet(v.width, v.height), c = v.getContext('2d');
    keep.getContext('2d').drawImage(v, 0, 0);
    c.setTransform(1, 0, 0, 1, 0, 0);
    c.globalCompositeOperation = how;
    c.fillStyle = color;
    c.fillRect(0, 0, v.width, v.height);
    c.globalCompositeOperation = 'destination-in';
    c.drawImage(keep, 0, 0);
    free(keep);
}
function bakeShot(k, s) {
    const rim = 2.4, edge = 1.6, { w, h } = ART[k], [W, H] = [w, h].map(n => (n + 4 + (rim + edge) * 2) * s), v = sheet(W, H), body = sheet(W, H), flat = sheet(W, H), c = v.getContext('2d'), b = body.getContext('2d'), z = flat.getContext('2d');
    b.translate(body.width / 2, body.height / 2);
    b.scale(s, s);
    stick(b, k);
    const tint = DYE[k] || (k.startsWith('type') && DYE.type);
    if (tint) dye(body, tint);
    z.drawImage(body, 0, 0);
    z.globalCompositeOperation = 'source-in';
    for (const [r, color] of [[rim + edge, OUT], [rim, CREAM]]) {
        z.fillStyle = color;
        z.fillRect(0, 0, flat.width, flat.height);
        for (let i = 0; i < 24; i++) c.drawImage(flat, Math.cos(i / 24 * TAU) * r * s, Math.sin(i / 24 * TAU) * r * s);
    }
    c.drawImage(body, 0, 0);
    free(body, flat);
    return v;
}

/* 그림 하나를 배율 s로 구움 → { r 그림, rh 맞아서 하얘진 것 }. rim: 둘레에 두르는 밝은 테두리의 굵기 */
function bake(k, f, s, hot, rim = 0) {
    const { w, h, foot, wide } = ART[k], W = (w + 4 + rim * 2) * s, H = (h + 4 + rim * 2 + (foot ? wide * .16 : 0)) * s, out = { r: sheet(W, H) };
    const c = out.r.getContext('2d');
    c.translate(out.r.width / 2, out.r.height / 2);
    c.scale(s, s);
    if (foot) oval(c, 0, foot, wide * .36, wide * .12, 'rgba(12,6,20,.42)');     // 발밑 그림자
    if (rim) {     // 한 가지 색으로 칠한 그림을 둘레로 조금씩 밀어 가며 찍음
        const flat = sheet(W, H), z = flat.getContext('2d');
        z.translate(flat.width / 2, flat.height / 2);
        z.scale(s, s);
        stick(z, k, f);
        z.globalCompositeOperation = 'source-in';
        z.fillStyle = CREAM;
        z.fillRect(-W, -H, W * 2, H * 2);
        for (let i = 0; i < 24; i++) c.drawImage(flat, Math.cos(i / 24 * TAU) * rim - flat.width / 2 / s, Math.sin(i / 24 * TAU) * rim - flat.height / 2 / s, flat.width / s, flat.height / s);
        free(flat);
    }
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
const TILT = { quill: [-.78, 1.24], plane: [-.55, 1.12], paperDragon: [-.35, 1.1], ruler: [-.7, 1.26], pencil: [-.78, 1.24], scissors: [-.6, 1.1], club: [.5, 1.05] };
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
/* 작은 그림보다 크게 보일 때 (상인) */
const portrait = (k, tall) => bake(k, 0, tall * Math.min(3, window.devicePixelRatio || 1) / ART[k].h).r.toDataURL();

/* 바닥에 놓인 것: 적보다 튀지 않게 바닥 빛깔로 가라앉힘 */
const lay = (k, shade, turn = 0) => { const { w, h } = ART[k], s = turn ? Math.hypot(w, h) : 0; return [s || w, s || h, c => { c.rotate(turn); stick(c, k); c.rotate(-turn); c.globalCompositeOperation = 'source-atop'; c.fillStyle = shade; c.fillRect(-200, -200, 400, 400); }]; };
const WOOD = 'rgba(40,20,44,.52)', SNOW = 'rgba(84,102,158,.44)', IRON = 'rgba(52,30,34,.52)', NIGHT = 'rgba(46,42,96,.56)';
const FLOORART = {
    rug: lay('rug', 'rgba(28,12,40,.42)'),
    moon: [270, 230, c => {
        for (let r = 0; r < 3; r++) for (let q = 0; q < 2; q++) {
            const x = -92 + q * 82 + r * 26, y = -96 + r * 64;
            fill(c, `M${x} ${y}H${x + 72}L${x + 94} ${y + 54}H${x + 22}Z`, 'rgba(150,176,255,.15)');
        }
    }],
    papers: lay('papers', WOOD, -.2), open: lay('open', WOOD, -.12),
    puddle: [120, 120, c => { c.globalAlpha = .74; stick(c, 'puddle'); }], swamp: [120, 120, c => { c.globalAlpha = .84; stick(c, 'swamp'); }],
    ice: lay('ice', 'rgba(110,132,190,.3)'), steps: lay('steps', 'rgba(84,102,158,.5)', .5), jars: lay('jars', SNOW), plum: lay('plum', SNOW),
    cogs: lay('cogs', IRON), vent: lay('vent', 'rgba(52,30,34,.34)'), ink1: lay('inkpool', IRON),
    dial: lay('dial', NIGHT), chart: lay('chart', NIGHT), lens: lay('lens', NIGHT),
};
const LAYS = {     // 스테이지마다 330칸에 하나씩, 자리에 따라 정해짐
    lib: ['rug', 'moon', 'papers', 0, 'moon', 'open', 'papers', 0, 'moon', 'rug', 0, 'open'],
    yard: ['ice', 'steps', 'plum', 0, 'ice', 'jars', 'steps', 0, 'ice', 'plum', 0, 'jars'],
    press: ['cogs', 'vent', 'papers', 0, 'ink1', 'vent', 'papers', 0, 'cogs', 'ink1', 0, 'vent'],
    sky: ['dial', 'chart', 'lens', 0, 'moon', 'chart', 'moon', 0, 'dial', 'lens', 0, 'chart'],
};
const hash = (x, y) => { let h = Math.imul(x, 374761393) ^ Math.imul(y, 668265263); h = Math.imul(h ^ h >>> 13, 1274126177); return (h ^ h >>> 16) >>> 0; };
/* 바닥 한 칸 (이어 붙임): 그림의 네 가장자리가 서로 이어짐 */
function planks(z) {
    const n = Math.max(64, Math.round(380 * z)), v = sheet(n, n), c = v.getContext('2d');
    c.imageSmoothingQuality = 'high';
    c.drawImage(FLOORS[G.stage], 0, 0, n, n);
    return v;
}

const AURA = { queen: '255,127,192', candle: '57,200,255', boss: '134,80,255', snowman: '143,230,255', presser: '255,138,61', fox: '199,155,255' };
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
    const z = baked, all = [], heroes = new Set([...Object.values(HERO).map(h => h.art), G.coat]);
    SPR = {};
    for (const k in ART) {
        if (ONLY_ICON.has(k) || !here(k) || (SHOTS.includes(k) && !k.startsWith('type'))) continue;     // 활자는 내 무기로도 날아감
        SPR[k] = ART[k].at.map((_, f) => bake(k, f, z, ART[k].hot, heroes.has(k) ? 2.6 : 0));
        for (const s of SPR[k]) for (const side in s) all.push([s, side]);
    }
    SHOT = {};
    for (const k of SHOTS) if (here(k) && (G.stage === 'press' || !k.startsWith('type'))) SHOT[k] = bakeShot(k, z);     // 활자를 쏘는 적은 인쇄소의 보스뿐
    DECO = {};
    for (const k in FLOORART) if (here(k)) DECO[k] = panel(FLOORART[k][0], FLOORART[k][1], z, FLOORART[k][2]);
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
    for (const [k, rgb] of [['gold', '255,210,122'], ['blue', '150,220,255'], ['violet', '176,92,255'], ...Object.entries(AURA)]) PAPER[k] = panel(100, 100, z, c => {     // 사건과 유물, 둘째 모습이 된 보스를 둘러싼 빛
        const g = c.createRadialGradient(0, 0, 0, 0, 0, 50);
        for (const [at, a] of [[0, .9], [.4, .42], [1, 0]]) g.addColorStop(at, `rgba(${rgb},${a})`);
        c.fillStyle = g;
        c.fillRect(-50, -50, 100, 100);
    });
    PAPER.pointer = panel(60 * FAR, 60 * FAR, z, c => { c.scale(FAR, FAR); oval(c, 0, 0, 17, 17, CREAM); fill(c, 'M26 0L13.6 8.4V-8.4Z', CREAM); });     // 화면 밖의 물건을 가리키는 것
    PAPER.white = panel(4 / z, 4 / z, z, c => { c.fillStyle = '#fff'; c.fillRect(-4, -4, 8, 8); });     // 붓이 도형을 칠할 때 쓰는 흰 점
    DIGIT = [['#ffffff', 12], ['#ffd86e', 17]].map(([color, px]) => Array.from({ length: 10 }, (_, i) => panel(px * .62 + 5, px + 6, z, c => {
        c.font = `800 ${px}px ${FONT}`; c.textAlign = 'center'; c.textBaseline = 'middle'; c.lineJoin = 'round';
        c.strokeStyle = OUT; c.lineWidth = 3.4; c.strokeText(i, 0, 0);
        c.fillStyle = color; c.fillText(i, 0, 0);
    })));
    for (const group of [SHOT, DECO, SPLAT, GLOW, PAPER, ...DIGIT]) for (const k in group) all.push([group, k]);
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
const FAR = 1.5;             // 얼마나 멀리서 보는지: 클수록 넓게 보이고 캐릭터가 작아짐 (바꾸면 tests/sim_seogo.py의 view도)
let quality = 1;             // 느린 기기에서는 해상도를 낮춤 (seogo.js의 adapt)
let full = 0, baked = 0, bakedAt = '';     // 화질을 낮추지 않았을 때의 배율, 그림을 구운 배율, 그때의 스테이지와 옷
const scenery = () => G.stage + G.coat;
function resize(force = false) {
    const w = stage.clientWidth, h = stage.clientHeight;
    if (!w || !h || !SHEET) return;
    const dpr = Math.min(2, window.devicePixelRatio || 1), want = clamp(Math.sqrt(w * h) / 545, .82, 1.7) / FAR * dpr;     // 어느 기기에서나 비슷한 넓이가 보이게
    if (force || bakedAt !== scenery() || Math.abs(want / full - 1) > .06) {
        full = want;
        baked = Math.min(full, pen.limit / 1500);     // 그림 한 장의 크기에 한도가 있는 기기에서는 조금 작게 구워 늘려 그림
        bakedAt = scenery();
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
    const still = e.stun > 0, size = (e.b.sc || 1) * e.grow;
    let frame = still ? 0 : (e.ph * .8 | 0) & 1, x = e.x, y = e.y, swell = 1, hot = e.fl > 0, alpha = 1;
    let q = still ? 0 : Math.sin(e.ph * 1.7) * .055;     // 숨 쉬듯 조금씩 늘고 줄어듦
    if ((e.k === 'crane' || e.k === 'gear') && e.st === 1) { x += Math.sin(e.tm * 70) * 1.8; aim(e, 217, 3, .25 + (.7 - e.tm) * .6); }
    else if (e.k === 'bat') y += Math.sin(e.ph * 1.1) * 4;
    else if (e.k === 'mimic' || e.k === 'icicle') { frame = e.st; if (e.st) y -= Math.sin(clamp(e.tm / .42, 0, 1) * Math.PI) * 13; q *= e.st ? 0 : 2; }
    else if (e.k === 'ember' && e.st === 1) {     // 부풀며 깜빡임: 터질 자리도 보여 줌
        const p = 1 - e.tm / FUSE;
        swell = 1 + p * .55;
        hot = (e.tm * 14 | 0) % 2 === 0;
        disc(e.x, e.y, BLAST, '#ff6e32', .1 + p * .16);
        hoop(e.x, e.y, BLAST, 2.4, '#ff9650', .4 + p * .5);
    } else if (e.k === 'ghost') { alpha = .86; y += Math.sin(e.ph * .7) * 5; }
    else if (e.b.boss && e.st === 1) { x += Math.sin(e.tm * 70) * 2.4; aim(e, 330, 9, .22 + (.95 - e.tm) * .5); }
    if (e.two) {
        if (!lite) halo(e.k, x, y, 150 + Math.sin(e.ph * .9) * 8, .62);
        if (e.k === 'fox' && e.st === 4) for (const [gx, gy] of shades(e)) {     // 분신: 그림자가 없고 조금 비침
            const a = e.num ? .72 : .72 * (1 - clamp(e.life / .45, 0, 1));
            halo('fox', gx, gy, 110, a * .6);
            put(SPR.foxGhost[0].r, gx, gy + Math.sin(e.ph + gx) * 3, size * (gx > G.x ? -1 : 1), size, 0, a);
        }
    }
    const set = SPR[e.two ? SECOND[e.k].art : e.b.art || e.k], s = set[frame % set.length];
    put(hot ? s.rh : s.r, x, y, size * swell * (1 - q) * (e.dir < 0 ? -1 : 1), size * swell * (1 + q), 0, alpha);
    if (e.k === 'golem' && e.hp < e.mh) bar(e.x, e.y + 45, 46, e.hp / e.mh, '#ff5d52', 4);
}
function drawHero() {
    const art = SPR[G.coat || HERO[G.hero].art], f = G.face;
    if (G.mode === 'down') { const p = Math.min(1, (1.3 - G.end) * 2.4); put(art[0].r, G.x, G.y + p * 10, f, 1, f * p * 1.45); return; }
    const walking = G.walk > 0, s = art[walking ? 1 + (G.walk | 0) % 2 : 0], hop = (walking ? Math.abs(Math.sin(G.walk * Math.PI)) * 2.6 : Math.sin(G.t * 2.4) * .6) + (G.hop > 0 ? Math.sin(G.hop / .4 * Math.PI) * 34 : 0), blink = G.hit > 0 && (G.hit * 14 | 0) % 2;
    if (G.buff > 0) { disc(G.x, G.y + 4, 42, '#ffd84f', .2 + Math.sin(G.t * 9) * .07); hoop(G.x, G.y + 4, 42, 2.6, '#ff6a4a', .75); }
    if (G.twin > 0) put(SPR.shade[walking ? (G.walk | 0) % 2 : 0].r, G.x - f * 32, G.y - hop, f, 1, 0, Math.min(1, G.twin) * .85);
    if (G.dash > 0) { const turn = (1 - G.dash / .3) * TAU * f; for (const [k, a] of [[34, .18], [17, .34]]) put(s.r, G.x - G.dx * k, G.y - G.dy * k, f, 1, turn - .5, a); put(s.r, G.x, G.y, f, 1, turn); return; }
    put(blink ? s.rh : s.r, G.x, G.y - hop, f, 1, 0, blink ? .85 : 1);
}
/* 내 공격과 고양이: 많아져도 주인공이 묻히지 않게, 주인공에 가까울수록 옅게 (멀어지면 또렷함) */
function mine(im, x, y, sx, sy, rot = 0, alpha = 1) {
    put(im, x, y, sx, sy, rot, Math.min(1, alpha) * clamp((hyp(x - G.x, (y - G.y) * .85) - 34) / 56, .16, 1));     // 주인공은 위아래로 길어서 위아래는 조금 더 멀리까지
}
function drawCat() {
    const w = weapon('cat'), p = G.cat;
    if (!w || !p) return;
    const im = SPR[w.e ? 'tiger' : 'cat'][p.moving ? (p.ph * 9 | 0) & 1 : 1].r, k = G.m.area, side = p.dir < 0 ? -k : k, hop = p.moving ? Math.abs(Math.sin(p.ph * 14)) * 5 : 0;
    if (p.run > 0) mine(im, p.x - p.vx * .045, p.y - p.vy * .045 - hop, side, k, 0, .28);     // 잔상
    mine(im, p.x, p.y - hop, side, k);
}

/* ───────── 한 장면 ───────── */
const seen = [];
function drawFloor(hw, hh) {
    const inside = n => (Math.round(n * view.z) % TILE + TILE) % TILE;
    pen.floor(inside(ox), inside(oy), TILE);
    for (let gy = Math.floor((oy - 130) / 330); gy * 330 < oy + hh * 2 + 130; gy++) for (let gx = Math.floor((ox - 140) / 330); gx * 330 < ox + hw * 2 + 140; gx++) {
        const h = hash(gx, gy), k = LAYS[G.stage][h % 12];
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
    for (const z of zones.a) if (z.k === 'row') drawRow(z); else if (z.t < z.w) { disc(z.x, z.y, z.r * z.t / z.w, '#ff6e32', .34); hoop(z.x, z.y, z.r, 2.6, '#ff8c46', .45 + z.t / z.w * .5); }
    drawQuest();
    for (const g of gems.a) put(SPR[g.coin ? 'coin' : g.v < 3 ? 'gem1' : g.v < 10 ? 'gem2' : 'gem3'][0].r, g.x, g.y + Math.sin(G.t * 4 + g.t) * 1.6);
    for (const o of items) {
        disc(o.x, o.y, 27, '#ffe8a0', .16 + Math.sin(o.t * 5) * .06);
        put(SPR[o.k][0].r, o.x, o.y + Math.sin(o.t * 4) * 3);
    }
    for (const s of drops.a) if (s.k === 'stamp' && s.t < s.w) disc(s.x, s.y, s.r * (1 - s.t / s.w * .6), SEAL, .26);
}
/* 달아오른 줄: 알리는 동안에는 옅게 차오르고, 뜨거워지면 환해짐. 옆의 식은 줄은 푸르게 */
function drawRow(z) {
    const hot = z.t >= z.w, p = Math.min(1, z.t / z.w), out = Math.min(1, (z.w + z.l - z.t) * 5), cx = ox + view.w / 2, cy = oy + view.h / 2;
    const strip = (at, r, color, a) => z.tall ? slab(z.x + at, cy, r, 0, 0, view.h / 2, color, a) : slab(cx, z.y + at, view.w / 2, 0, 0, r, color, a);
    if (hot) { strip(0, z.r, '#ff5a1e', .62 * out); strip(0, z.r * (.5 + Math.sin(z.t * 30) * .06), '#ffc44a', .5 * out); }
    else { strip(0, z.r * p, '#ff5a1e', .16 + p * .16); strip(84, z.r, '#7fe0a0', .07); }
    for (const s of [-1, 1]) strip(s * z.r, 1.6, '#ffb04a', hot ? .9 * out : .4 + p * .5);
}
/* 얼음 기둥: 바닥에서 솟았다가 가라앉음 */
function drawIce() {
    for (const z of zones.a) if (z.k === 'ice' && z.t >= z.w) {
        const k = Math.min(1, (z.t - z.w) * 9, (z.w + z.l - z.t) * 5);
        put(SPR.iceUp[0].r, z.x, z.y + 12 - 31 * k, z.o, k);
    }
}

/* ───────── 사건과 유물 ───────── */
const halo = (k, x, y, r, a) => put(PAPER[k], x, y, r / 50, r / 50, 0, a);
/* 바닥의 둥근 자리. part: 위에서부터 돌아가며 찬 정도 */
function plate(x, y, r, color, part = 0, w = 6) {
    disc(x, y, r, color, .13);
    hoop(x, y, r, w, color, .34);
    hoop(x, y, r * .82, 2, color, .4);
    for (let i = 0, n = 56; i < n * part; i++) {
        const a = -TAU / 4 + (i + .5) / n * TAU, c = Math.cos(a), s = Math.sin(a), long = r * TAU / n / 2 + .6;
        slab(x + c * r, y + s * r, -s * long, c * long, c * w / 2, s * w / 2, color, 1);
    }
}
const DRAWQUEST = {
    seal(q, t) { const [x, y] = q.p[0]; halo('gold', x, y, 150, .5); plate(x, y, SEAL_R, '#ffd27a', q.n / SEAL_T); put(SPR.pillar[0].r, x, y - 26 + Math.sin(t * 2.4) * 2); },
    books(q, t) { q.p.forEach(([x, y], i) => { halo('blue', x, y, 82, .8); put(SPR.lost[0].r, x, y + Math.sin(t * 3 + i * 2) * 5, 1, 1, Math.sin(t * 1.7 + i) * .1); }); },
    worm(q) { halo('gold', q.p[0][0], q.p[0][1], 84, .75); },     // 책벌레는 적으로 그려짐
    baby(q, t) { const [b, l] = q.p; halo('gold', l[0], l[1] + 6, 150, .8 + Math.sin(t * 5) * .08); put(SPR.lantern[0].r, l[0], l[1] - 26); ghostling(b[0], b[1], t, l[0] < b[0]); },
    cursed(q, t) { const [x, y] = q.p[0]; halo('violet', x, y, 120, .7 + Math.sin(t * 6) * .12); plate(x, y + 6, 44, '#b05cff', 0, 4); put(SPR.cursed[0].r, x, y - 8 + Math.sin(t * 2.6) * 4, 1, 1, Math.sin(t * 9) * .03); },
    shop(q, t) { const [x, y] = q.p[0]; halo('gold', x, y + 8, 110, .6); plate(x, y + 34, 46, '#ffd27a', 0, 3); put(SPR.merchant[0].r, x, y, x > G.x ? -1 : 1, 1 + Math.sin(t * 2.2) * .012); },
};
/* 아기 유령: 둥실 떠다님 */
function ghostling(x, y, t, left) { halo('blue', x, y, 52, .6); put(SPR.baby[0].r, x, y + Math.sin(t * 3.4) * 4, left ? -1 : 1, 1, Math.sin(t * 2.3) * .08, .95); }
function drawQuest() {
    for (const f of fires.a) { const p = f.t / f.l, k = Math.min(1, f.t * 7) * (1 - p * .35) * (1 + Math.sin(f.t * 15 + f.x) * .08); if (!lite) halo('blue', f.x, f.y, 40, .42 * (1 - p)); put(SPR.flame[0].r, f.x, f.y - 14 * k, (f.x * 7 | 0) & 1 ? k : -k, k, 0, Math.min(1, (1 - p) * 3) * .92); }
    if (owns('moon') && stood() && G.mode !== 'down') { const p = Math.min(1, (G.still - .25) * 5); halo('gold', G.x, G.y + 12, 96 * p, .75); hoop(G.x, G.y + 14, 58 * p, 3, '#ffe27a', .8); put(SPR.rMoon[0].r, G.x, G.y + 32, p, p); }
    if (G.quest) DRAWQUEST[G.quest.k](G.quest, G.t);
}
/* 해금 무기: 바늘의 실, 종소리, 방망이. 바닥에서 솟는 먹물 팔 */
const DRAWCUT = {
    arm(q, p) { const k = Math.min(1, q.t * 16) * Math.min(1, (1 - p) * 3); put(SPR.arm[0].r, q.x, q.y + 14 - 44 * k, q.c, k, 0, Math.min(1, k * 2)); },
    thread(q, p) {
        const n = q.pts.length - 1, at = Math.min(1, p * 2.2) * n, fade = Math.min(1, (1 - p) * 2.4);
        for (let i = 0; i < n && i < at; i++) {
            const [x0, y0] = q.pts[i], [x1, y1] = q.pts[i + 1], k = Math.min(1, at - i), dx = (x1 - x0) * k, dy = (y1 - y0) * k, l = hyp(dx, dy) || 1, w = q.e ? 2.4 : 1.8;
            for (const [m, color] of [[1.9, OUT], [1, q.c]]) slab(x0 + dx / 2, y0 + dy / 2, dx / 2, dy / 2, -dy / l * w * m, dx / l * w * m, color, fade);
            if (k === 1) { if (q.e) { hoop(x1, y1, 10 + p * 22, 2.4, '#ffe14f', fade * .8); disc(x1, y1, 6, '#fffbe2', fade); } else disc(x1, y1, 4, '#ffffff', fade); }
            else if (!q.e) put(SPR.pin[0].r, x0 + dx, y0 + dy, 1, 1, Math.atan2(dy, dx), fade);
        }
    },
    bell(q, p) {
        const r = q.r * Math.min(1, p * 1.1), a = Math.min(1, (1 - p) * 1.8);
        disc(G.x, G.y, r, q.c, .1 * a);
        hoop(G.x, G.y, r, q.e ? 8 : 6, q.c, .75 * a);
        hoop(G.x, G.y, r * .82, 2.4, q.c, .45 * a);
        const w = SPR[q.e ? 'bellE1' : 'bell1'][0].r;
        put(w, G.x, G.y - 62, .9, .9, Math.sin(p * 22) * .5 * (1 - p), Math.min(1, (1 - p) * 3));
    },
};
function drawClub(s) {
    if (s.t > s.w) return;
    const p = 1 - s.t / s.w, k = s.r / 40;
    disc(s.x, s.y, s.r * p, '#ffd24a', .2);
    mine(SPR[s.e ? 'clubG' : 'club'][0].r, s.x - 8 * k, s.y - 34 * k * (1 - p) - 20 * k, k, k, -1.3 + p * p * 2.2, Math.min(1, p * 4));
}
/* 휘두르거나 터진 자리 */
function drawCut(q) {
    if (q.t < 0) return;
    const p = clamp(q.t / q.w, 0, 1);
    if (DRAWCUT[q.k]) DRAWCUT[q.k](q, p);
    else if (q.k === 'boom') {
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
/* 고양이와 내 공격 */
function drawShots() {
    drawCat();
    const orbit = weapon('orbit');
    if (orbit && orbit.vis > .06) for (let i = 0, n = orbit.n || 2; i < n; i++) {
        const a = orbit.a + i * TAU / n, im = SPR[orbit.e ? 'tomeE' : 'book'][0].r, k = G.m.area * (.4 + orbit.vis * .6);
        mine(im, G.x + Math.cos(a - .24) * orbit.r, G.y + Math.sin(a - .24) * orbit.r, k, k, a - .24 + 1.57, .22 * orbit.vis);
        mine(im, G.x + Math.cos(a) * orbit.r, G.y + Math.sin(a) * orbit.r, k, k, a + 1.57, orbit.vis * 1.3);
    }
    if (G.dragon && G.dragon.tr.length > 3) for (let i = 8 + G.m.n * 2; i >= 0; i--) {
        const p = dragonAt(i), k = G.m.area * (i ? 1.05 - i * .045 : 1.05);
        if (p) mine(SPR[i ? 'paperBody' : 'paperDragon'][0].r, p[0], p[1], k, i || Math.cos(p[2]) > 0 ? k : -k, p[2]);
    }
    for (const q of cuts.a) drawCut(q);
    for (const s of bolts.a) {
        if (s.k === 'mail' || s.k === 'parcel') { mine(SPR[s.k][0].r, s.x, s.y, s.sc, s.sc, Math.sin(s.t * 13) * .16 + .001); continue; }
        if (s.k === 'scissors') { mine(SPR[s.e ? 'scissorsG' : 'scissors'][(s.t * 9 | 0) & 1].r, s.x, s.y, s.sc, s.sc, s.a); continue; }
        if (s.k === 'star') {     // 별 항아리에서 튄 별: 꼬리가 남음
            for (let i = 1; i < 5; i++) disc(s.x - s.vx * i * .016, s.y - s.vy * i * .016, 7 - i * 1.3, '#ffd84f', .5 - i * .1);
            put(SPR.star[0].r, s.x, s.y, .8, .8, s.t * 9);
            continue;
        }
        if (s.k === 'knife') { put(SPR.leg[0].r, s.x, s.y, .5, .8, s.a, Math.min(1, (s.l - s.t) * 6)); continue; }     // 가시 책갈피의 종이칼
        const flip = s.k === 'plane' && Math.cos(s.a) < 0 ? -1 : 1;
        mine(SPR[s.k === 'type' ? 'type' + s.g : s.k][0].r, s.x, s.y, s.sc, s.sc * flip, s.k === 'type' ? s.t * 6 : s.a);
    }
    for (const s of drops.a) {
        if (s.k === 'club') drawClub(s);
        else if (s.k === 'pot') {     // 포물선으로 날아가는 잉크병
            const p = clamp(1 - s.t / s.w, 0, 1);
            mine(SPR.pot[0].r, s.x0 + (s.x - s.x0) * p, s.y0 + (s.y - s.y0) * p - Math.sin(p * Math.PI) * 70, .9, .9, p * 7);
        } else if (s.t < s.w * .5) {     // 위에서 내려찍는 도장. 큰 관인은 화면을 가리지 않게 조금 작게 (맞는 넓이는 바닥의 붉은 원)
            const p = s.t / (s.w * .5), k = Math.min(1.7, s.r / 46);
            mine(SPR[s.e ? 'sealF' : 'stampF'][0].r, s.x, s.y - 26 * k - p * p * 240, k, k, 0, Math.min(1, 1.7 - p));
        }
    }
}
/* 적이 쏜 것과 튀는 조각 */
function drawBlots() {
    for (const b of blots.a) { const k = 1 + Math.sin(b.t * 14) * .1; put(SHOT[b.k], b.x, b.y, k, k); }
    for (const p of bits.a) { const s = p.s * (1 - p.t / p.l * .7); box(p.x - s / 2, p.y - s / 2, s, s, p.c); }
}
function drawNumbers() {
    for (const n of nums.a) {
        const big = n.big ? 1 : 0, str = String(n.v), w = big ? 11 : 7.8;
        const k = n.t < .08 ? .7 + n.t * 5 : 1.1 - Math.min(.1, n.t * .3), alpha = n.t > .34 ? 1 - (n.t - .34) / .16 : 1;
        for (let i = 0; i < str.length; i++) put(DIGIT[big][+str[i]], n.x + (i - (str.length - 1) / 2) * w * k, n.y, k, k, 0, alpha);
    }
}
/* 떨어지는 별똥별, 눈, 시간 멈춤 (모두 위에 덧그림) */
function drawSky() {
    const t = performance.now() / 1000;
    for (const z of traps.a) if (z.k === 'star' && z.t < .55) { const k = z.t / .55; put(SPR.meteor[0].r, z.x + k * 190, z.y - k * 430, 1, 1, Math.PI - 1.16); }
    if (G.stage === 'yard' && !calm) {
        const wind = G.gust > 0 ? Math.min(1, G.gust, 5 - G.gust) * G.gdir : 0, n = lite ? 26 : 60;
        for (let i = 0; i < n; i++) {
            const h = hash(i, 99), v = 34 + (h >> 20 & 31), far = ((h & 1023) / 1023 * view.w + t * (12 + wind * 520) * (.6 + (h >> 10 & 7) / 10) - G.x * .6) % view.w, x = ox + (far + view.w) % view.w, y = oy + (((h >> 5 & 1023) / 1023 * view.h + t * v - G.y * .6) % view.h + view.h) % view.h, r = 1.1 + (h >> 25 & 3) * .5;
            slab(x, y, r + Math.abs(wind) * 11, 0, 0, r, '#ffffff', .75);
        }
    }
    if (G.lag > 0 && G.mode === 'play') { const a = Math.min(1, G.lag * 2) * .16; slab(ox + view.w / 2, oy + view.h / 2, view.w / 2, 0, 0, view.h / 2, '#ffb060', a); hoop(G.x, G.y, 34 + (LAG - G.lag) * 90, 3, '#ffe2b0', a * 3); }     // 깨진 모래시계
    if (G.curse > 0 && G.mode === 'play') slab(ox + view.w / 2, oy + view.h / 2, view.w / 2, 0, 0, view.h / 2, '#7a2cff', Math.min(1, G.curse) * .1);     // 금지된 책
    if (G.freeze > 0 && G.mode === 'play') { const a = Math.min(1, G.freeze) * .2; slab(ox + view.w / 2, oy + view.h / 2, view.w / 2, 0, 0, view.h / 2, '#6f8cff', a); hoop(G.x, G.y, 30 + (3 - G.freeze) * 60, 3, '#dfe8ff', a * 2.4); }
}
/* 화면 밖에 있는 물건은 가장자리에서 방향을 알려 줌 */
function drawPointers(hw, hh) {
    const Q = G.quest && QUEST[G.quest.k];
    for (const o of [...items, ...(Q ? aims().map(([x, y]) => ({ x, y, k: G.quest.k === 'baby' && G.quest.on ? 'lantern' : Q.ic, big: true })) : [])]) {     // 사건은 조금 크게
        const dx = o.x - G.x, dy = o.y - G.y;
        if (Math.abs(dx) < hw - 10 && Math.abs(dy) < hh - 10) continue;
        const k = Math.min((hw - 30 * FAR) / Math.max(1, Math.abs(dx)), (hh - 74 * FAR) / Math.max(1, Math.abs(dy))), x = G.x + dx * k, y = G.y + dy * k, a = Math.atan2(dy, dx);
        const k1 = o.big ? 1.25 + Math.sin(G.t * 6) * .06 : 1, k2 = o.big ? 34 / Math.max(ART[o.k].w, ART[o.k].h) * 1.25 : .58 * FAR;
        put(PAPER.pointer, x, y, k1, k1, a);
        put(SPR[o.k][0].r, x, y, k2, k2);
    }
}
/* 마우스로 끌 때의 막대. 휴대폰의 고정한 막대는 seogo.html의 #pad */
function drawStick() {
    const k = view.w / stage.clientWidth, x0 = ox + joy.x0 * k, y0 = oy + joy.y0 * k;     // 손가락 자리는 화면의 길이라 게임 안의 길이로 바꿈
    disc(x0, y0, 52 * k, CREAM, .1);
    hoop(x0, y0, 52 * k, 2 * k, CREAM, .42);
    disc(ox + joy.x * k, oy + joy.y * k, 21 * k, CREAM, .62);
}
function draw() {
    if (bakedAt !== scenery()) resize();
    const z = view.z, hw = view.w / 2, hh = view.h / 2, playing = G.mode === 'play' && !G.bot;
    let cx = G.x, cy = G.y;
    if (G.shake > .3 && !calm) { cx += rnd(-1, 1) * G.shake * .7; cy += rnd(-1, 1) * G.shake * .7; }
    ox = Math.round((cx - hw) * z) / z;
    oy = Math.round((cy - hh + view.lift) * z) / z;
    drawFloor(hw, hh);
    drawGround();
    seen.length = 0;
    for (const e of foes.a) if (!e.dead && Math.abs(e.x - ox - hw) < hw + 90 && Math.abs(e.y - oy - hh) < hh + 110) seen.push(e);
    seen.sort((a, b) => a.y + a.r - b.y - b.r);     // 아래에 있는 것이 앞에 보이게
    for (const e of seen) drawFoe(e);
    drawIce();
    drawShots();
    if (G.baby) ghostling(G.baby.x, G.baby.y, G.baby.t, G.baby.x > G.x);
    drawHero();     // 적과 내 공격이 아무리 많아도 가리지 않게 그 위에. 적이 쏜 것은 피해야 하므로 주인공보다 앞에
    drawBlots();
    drawSky();
    if (G.mode === 'play' || G.mode === 'level' || G.mode === 'pause') bar(G.x, G.y + 34, 40, G.hp / G.m.max, G.hp / G.m.max < .3 ? '#ff5d52' : '#6fdc5a');
    drawNumbers();
    if (G.wipe > 0) slab(ox + view.w * ((1 - G.wipe / .5) * 1.9 - .33) - view.h * .175, oy + hh, view.w * .17, 0, -view.h * .175, hh, '#fff0f6', .45);     // 지우개가 화면을 비스듬히 쓸고 지나감
    if (playing) { drawPointers(hw, hh); if (joy.on && !TOUCH) drawStick(); }
    pen.done();
}

/* 그림 하나를 캔버스로 (보스를 크게 보여 줄 때). 그림자는 빼고 */
const poster = (k, z) => panel(ART[k].w, ART[k].h, z, c => stick(c, k));
/* ───────── 처음 화면의 주인공과 적들: 고른 스테이지와 캐릭터, 입은 옷으로 ───────── */
function castOn(v, stage, hero, coat = '') {
    const box = v.getBoundingClientRect(), k = clamp(Math.min(box.width / 1000, box.height / 600) * Math.min(3, window.devicePixelRatio || 1), .12, 1);     // 보이는 크기 그대로 그려야 가장자리가 매끈함
    v.width = 1000 * k; v.height = 600 * k;
    const c = v.getContext('2d'), S = STAGES[stage];
    c.scale(k, k);
    c.imageSmoothingQuality = 'high';
    if (stage === 'lib' && hero === 'lib' && !coat) { const i = CAST, z = Math.min(1000 / i.width, 600 / i.height); c.drawImage(i, 500 - i.width * z / 2, 600 - i.height * z, i.width * z, i.height * z); return; }
    const stand = (k, x, y, tall, flip = 1) => { const z = tall / ART[k].h; c.save(); c.translate(x, y - tall / 2); c.scale(flip * z, z); stick(c, k); c.restore(); };
    const [a, b] = S.foes, up = { lib: 'bat', yard: 'crane', press: 'ember', sky: 'scribe' }[stage];
    stand(S.boss, 610, 560, 520, S.boss === 'snowman' ? -1 : 1);
    stand(up, 212, 210, 150);
    stand(a, 895, 580, 185, -1);
    stand(b, 106, 575, 190);
    stand(coat || HERO[hero].art, 335, 598, hero === 'rabbit' ? 370 : 330);
}
