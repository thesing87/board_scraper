// 배낭 기사: 그리기 도구. 그림 불러오기, 주인공과 손에 든 무기, 괴물, 방, 빛과 불꽃. 그림 자리표(ART)는 bagknight-art.js
// - 길이는 모두 '그림판 한 칸'(휴대폰 화면 점 하나쯤). 실제 점 수(RS)만큼 키워 그림
'use strict';
const $ = id => document.getElementById(id);
const INK = '#131936', TAU = Math.PI * 2;
const clamp = (v, a, b) => v < a ? a : v > b ? b : v, lerp = (a, b, t) => a + (b - a) * t;

/* ───────── 도형 ───────── */
function sheetOf(w, h) {
    const v = document.createElement('canvas');
    v.width = Math.max(1, Math.round(w));
    v.height = Math.max(1, Math.round(h));
    return v;
}
function box(c, x, y, w, h, f, r = 0) {
    if (w <= 0 || h <= 0) return;
    c.fillStyle = f;
    if (!r) { c.fillRect(x, y, w, h); return; }
    c.beginPath();
    c.roundRect(x, y, w, h, Math.min(r, w / 2, h / 2));
    c.fill();
}
function disc(c, x, y, r, f, ry = r) {
    if (r <= 0 || ry <= 0) return;
    c.fillStyle = f;
    c.beginPath();
    c.ellipse(x, y, r, ry, 0, 0, TAU);
    c.fill();
}
function ring(c, x, y, r, f, w = 2, ry = r) {
    if (r <= 0 || ry <= 0) return;
    c.strokeStyle = f;
    c.lineWidth = w;
    c.beginPath();
    c.ellipse(x, y, r, ry, 0, 0, TAU);
    c.stroke();
}
function line(c, x0, y0, x1, y1, f, w = 2) {
    c.strokeStyle = f;
    c.lineWidth = w;
    c.lineCap = 'round';
    c.beginPath();
    c.moveTo(x0, y0);
    c.lineTo(x1, y1);
    c.stroke();
}
function star(c, x, y, r, f, a = 0) {
    c.fillStyle = f;
    c.strokeStyle = INK;
    c.lineWidth = r * .32;
    c.lineJoin = 'round';
    c.beginPath();
    for (let i = 0; i < 10; i++) {
        const q = i % 2 ? r * .46 : r, b = a - Math.PI / 2 + i * Math.PI / 5;
        c.lineTo(x + Math.cos(b) * q, y + Math.sin(b) * q);
    }
    c.closePath();
    c.stroke();
    c.fill();
}
/* 굵은 남색 테두리 글자 */
function say(c, s, x, y, size, f, edge = INK) {
    c.font = `${size}px "Bag Jua", "Noto Sans KR", sans-serif`;
    c.textAlign = 'center';
    c.lineJoin = 'round';
    c.lineWidth = size * .26;
    c.strokeStyle = edge;
    c.strokeText(s, x, y);
    c.fillStyle = f;
    c.fillText(s, x, y);
}

/* ───────── 그림 ───────── ART.spr: 이름 → [묶음, x, y, 너비, 높이, 발 x, 발 y, 화면에서의 크기] */
let RS = 2;                  // 그림판 한 칸이 실제 점 몇 개
const file = f => `/bagknight/${f}.webp?v=${ART.v}`;
const PIC = {}, CUT = new Map();
const load = src => new Promise(ok => {
    const m = new Image();
    m.onload = () => ok(m);
    m.onerror = () => ok(null);
    m.src = src;
});
const loaded = Promise.all([...Object.entries(ART.sheet), ...ART.item.map(k => [k, 'i-' + k])].map(async ([k, f]) => { PIC[k] = await load(file(f)) || await load(file(f) + 'b'); }));     // 한 번 실패하면 다시
/* 화면 크기에 맞춰 한 번만 줄여 두고 씀. white(0~1)는 맞았을 때 하얘지는 정도 */
function pic(k, z, white) {
    const key = `${k}/${z.toFixed(3)}/${+white || 0}`;
    let v = CUT.get(key);
    if (v) return v;
    const [s, x, y, w, h] = ART.spr[k], m = PIC[s];
    if (!m) return null;
    v = sheetOf(w * z, h * z);
    const c = v.getContext('2d');
    c.imageSmoothingQuality = 'high';
    c.drawImage(m, x, y, w, h, 0, 0, v.width, v.height);
    if (white) {
        c.globalCompositeOperation = 'source-atop';
        c.fillStyle = `rgba(255, 255, 255, ${white * .88})`;
        c.fillRect(0, 0, v.width, v.height);
    }
    CUT.set(key, v);
    return v;
}
/* 그림 하나 찍기. x, y는 발 자리. flip 뒤집기, sx·sy 늘이기, rot 몸 가운데를 축으로 돌리기, z 크기, white 흰빛, al 투명, rs 실제 점 수 */
function put(c, k, x, y, o = {}) {
    const q = ART.spr[k];
    if (!q) return;
    const z = q[7] * (o.z || 1), v = pic(k, z * (o.rs || RS), o.white);
    if (!v) return;
    const w = q[3] * z, h = q[4] * z;
    c.save();
    c.translate(x, y);
    if (o.al !== undefined) c.globalAlpha *= o.al;
    if (o.rot) { c.translate(0, -h * .5); c.rotate(o.rot); c.translate(0, h * .5); }
    c.scale((o.flip ? -1 : 1) * (o.sx || 1), o.sy || 1);
    c.drawImage(v, -q[5] * z, -q[6] * z, w, h);
    c.restore();
}
const tall = k => ART.spr[k][6] * ART.spr[k][7];

/* ───────── 물건 ───────── 손에 들 때 쥐는 곳(그림 속 비율)과 화면에서의 길이 */
const GRIP = {
    sword: [.5, .83, 36], flame: [.5, .83, 39], dagger: [.5, .8, 27], fang: [.5, .77, 29], axe: [.5, .78, 38], thunder: [.5, .74, 42], spear: [.44, .6, 62], frost: [.44, .6, 66],
    bow: [.87, .5, 42], icebow: [.8, .48, 45], staff: [.5, .62, 54], bolt: [.5, .62, 54],
    mace: [.5, .8, 36], hammer: [.5, .8, 39], meteor: [.5, .84, 39], rang: [.1, .4, 14], icerang: [.08, .7, 17], zaprang: [.1, .3, 19], book: [.4, .7, 24], sunbook: [.4, .7, 25], toxbook: [.4, .7, 25],
    icesword: [.5, .83, 39], flash: [.5, .8, 31], lava: [.5, .78, 42], lance: [.5, .6, 66], firebow: [.88, .5, 45], blizzard: [.5, .62, 56],
};
const isBow = k => ['bow', 'icebow', 'firebow'].includes(k), isLong = k => ['staff', 'bolt', 'blizzard', 'spear', 'frost', 'lance'].includes(k) || isBow(k);
function wield(c, k, x, y, a, rs = RS) {
    const m = PIC[k], [gx, gy, L] = GRIP[k];
    if (!m) return;
    const z = L / m.naturalHeight, w = m.naturalWidth * z, key = `${k}/${(z * rs).toFixed(3)}`;
    let v = CUT.get(key);
    if (!v) {
        v = sheetOf(w * rs, L * rs);
        const q = v.getContext('2d');
        q.imageSmoothingQuality = 'high';
        q.drawImage(m, 0, 0, v.width, v.height);
        CUT.set(key, v);
    }
    c.save();
    c.translate(x, y);
    c.rotate(a);
    c.drawImage(v, -w * gx, -L * gy, w, L);
    c.restore();
}
function icon(c, k, x, y, h) {
    const m = PIC[k];
    if (!m) return;
    const w = h * m.naturalWidth / m.naturalHeight;
    c.imageSmoothingQuality = 'high';
    c.drawImage(m, x - w / 2, y - h / 2, w, h);
}

/* ───────── 주인공 ───────── 손은 빈주먹으로 그려 두고, 무기를 얹은 다음 주먹만 다시 덧그려 쥔 것처럼 보임.
   ART.hand: 발에서 손까지 [x, y, 칼의 각도]. 자세 그림 몇 장 사이를 기울기·늘임·무기의 각도로 이어서 부드럽게 보이게 함 */
const RUN = ['go1', 'go2', 'go3', 'go4', 'run3'];
const ease = q => 1 - (1 - q) ** 3, glide = q => q < .5 ? 4 * q ** 3 : 1 - (2 - 2 * q) ** 3 / 2;
/* 한 순간의 자세. act: idle walk swing spin aim thrust hurt cast jump slam, f는 동작의 진행(0~1)이나 걸음 수(walk)·지난 시간(idle), lean 앞으로 기운 만큼
   → { k 그림, an 무기의 각도, tail 무기가 지나온 각도, sx·sy 늘임, rot 기울기, up 뜬 높이, dx 앞으로 나간 만큼, turn 옆으로 돌아선 정도(1 앞, -1 뒤) } */
function pose(H, act, f, lean = 0) {
    if (act === 'walk') {
        const k = RUN[Math.floor(f) % 5], u = f / 5 * TAU, q = Math.cos(u) * .028;
        return { k, an: H[k][2] + Math.sin(u) * .14, up: Math.max(0, Math.sin(u - 2.4)) * 4, sx: 1 + q, sy: 1 - q, rot: lean * .75 + Math.sin(u) * .025 };
    }
    if (act === 'swing') {      // 뒤로 젖혔다가 크게 베고 몸이 따라 나감
        if (f < .15) { const q = ease(f / .15); return { k: 'coil', an: lerp(-.5, -1.25, q), sx: 1 - .05 * q, sy: 1 - .02 * q, rot: -.13 * q, dx: -3 * q }; }
        if (f < .5) { const q = ease((f - .15) / .35), an = lerp(-.55, 1.75, q); return { k: q > .8 ? 'lunge' : 'slash', an, tail: [.2, .42, .66, .9].map(v => an - v * (1.15 - q)), sx: 1 + .1 * (1 - q), sy: 1 - .06 * (1 - q), rot: lerp(-.02, .15, q), dx: 9 * q }; }
        const q = ease((f - .5) / .5), low = q < .45;
        return { k: low ? 'lunge' : 'after', an: low ? 1.72 : lerp(1.95, 2.35, q), sx: 1 + .03 * (1 - q), sy: 1 - .05 * (1 - q), rot: .12 * (1 - q), dx: 9 * (1 - q) };
    }
    if (act === 'spin') {       // 몸이 한 바퀴 돌며 휩쓺
        if (f < .16) return { k: 'coil', an: -1.1, sy: .93, rot: -.1 };
        const x = Math.cos(glide(clamp((f - .16) / .66, 0, 1)) * TAU);
        return { k: f > .84 ? 'after' : 'slash', an: f > .84 ? 2.3 : 1.55, sy: 1.03, rot: .06, up: Math.sin(clamp((f - .1) / .75, 0, 1) * Math.PI) * 9, turn: Math.abs(x) < .18 ? .18 * (Math.sign(x) || 1) : x };
    }
    if (act === 'thrust') { const q = f < .18 ? -ease(f / .18) * .55 : f < .45 ? ease((f - .18) / .27) * 1.55 - .55 : 1 - ease((f - .45) / .55); return { k: 'slash', an: Math.PI / 2, push: q * 11, dx: q * 6, sx: 1 + Math.max(0, q) * .07, sy: 1 - Math.max(0, q) * .04, rot: q * .08 }; }
    if (act === 'aim') { const q = 1 - ease(f); return { k: 'slash', aim: true, sx: 1 - q * .06, sy: 1 + q * .02, rot: -q * .07, dx: -q * 3.5 }; }
    if (act === 'cast') { const q = Math.sin(clamp(f, 0, 1) * Math.PI); return { k: 'cast', an: -.15, sx: 1 - q * .04, sy: 1 + q * .06 }; }
    if (act === 'jump') { const q = clamp(f, 0, 1); return { k: 'cast', an: lerp(-.9, -.2, q), up: Math.sin(q * 1.9) * 54, sx: 1 - .06 * Math.sin(q * Math.PI), sy: 1 + .1 * Math.sin(q * Math.PI) }; }
    if (act === 'slam') { const q = ease(clamp(f, 0, 1)); return { k: 'lunge', an: 1.8, sx: 1 + .16 * (1 - q), sy: 1 - .18 * (1 - q), rot: .1 }; }
    if (act === 'hurt') return { k: 'hurt', an: H.hurt[2], rot: -.16 * (1 - f), dx: -4 * (1 - f), sx: 1 - .06 * (1 - f), sy: 1 + .05 * (1 - f) };
    const q = Math.sin(f * 3.4) * .02;
    return { k: 'idle', an: H.idle[2] + Math.sin(f * 3.4 - .5) * .05, sx: 1 - q, sy: 1 + q, rot: lean };
}
/* o: lean 기울기, turn 방향을 바꾸는 중(1 → 0), land 막 구르고 난 뒤(1 → 0), white 흰빛, rs 실제 점 수 */
function hero(c, who, x, y, act = 'idle', f = 0, side = 1, hold = null, o = {}) {
    const HAND = ART.hand[who], land = o.land || 0, p = pose(HAND, land > .4 && act === 'idle' ? 'slam' : act, land > .4 && act === 'idle' ? 1 - land : f, o.lean), H = HAND[p.k];
    const sx = (p.sx || 1) + land * .1, sy = (p.sy || 1) - land * .13, n = `${who}-${p.k}`, look = { sx, sy, white: o.white, rs: o.rs };
    c.save();
    c.translate(x + (p.dx || 0) * side, y - (p.up || 0));
    c.scale(side * (p.turn ?? (o.turn ? .25 + .75 * Math.abs(1 - 2 * o.turn) : 1)), 1);
    if (p.rot) { c.translate(0, -18); c.rotate(p.rot); c.translate(0, 18); }
    if (!hold || !H) put(c, n, 0, 0, look);
    else {
        const X = H[0] * sx, Y = H[1] * sy, bow = isBow(hold), calmly = act === 'idle' || act === 'walk' || act === 'hurt';
        const an = p.aim ? (bow ? 0 : lerp(-.1, .55, ease(f))) : isLong(hold) && calmly ? (bow ? H[2] * .25 : .16) + (p.an - H[2]) * .5 : p.an;
        const arm = () => {
            (p.tail || []).forEach((q, i) => { c.save(); c.globalAlpha *= .42 - i * .09; wield(c, hold, X, Y, q, o.rs); c.restore(); });
            wield(c, hold, X + (p.push || 0), Y, an, o.rs);
        };
        if (H[0] < 0) arm();      // 등 뒤로 젖힌 무기는 몸에 가림
        put(c, n, 0, 0, look);
        if (H[0] >= 0) {
            arm();
            c.save();
            c.beginPath();
            c.arc(X, Y, 3.5, 0, TAU);
            c.clip();
            put(c, n, 0, 0, look);
            c.restore();
        }
    }
    c.restore();
}
/* 구르기: 한 바퀴 돌며 조금 뜸. ghost면 지나간 자리에 남는 그림자 */
function tumble(c, who, x, y, f, side, ghost) {
    const q = Math.sin(f * Math.PI), k = ghost ? 1 : 1 + .16 * q;
    c.save();
    if (ghost) c.globalAlpha *= ghost;
    c.translate(x, y - q * 9);
    c.scale(side * k, 2 - k);
    put(c, `${who}-roll`, 0, 0, { rot: glide(f) * TAU, white: ghost ? .55 : 0 });
    c.restore();
}

/* ───────── 괴물 ───────── t는 도는 시간. o.m 공격 준비, o.act 공격 중, o.still 멈춤, o.pose 정해진 자세, o.right 오른쪽 보기 */
function mob(c, k, x, y, t = 0, o = {}) {
    const q = { flip: o.right, white: o.white, rs: o.rs, z: o.z, sx: 1, sy: 1, rot: 0 }, s = o.right ? -1 : 1;
    let n = k, up = 0;
    if (o.pose && ART.spr[k + o.pose]) n = k + o.pose;
    if (k === 'slime') { const j = o.m ? .17 : o.act ? -.16 : Math.sin(t * 5) * .035; q.sx = 1 + j; q.sy = 1 - j; }
    else if (k === 'king') { const j = o.pose ? Math.sin(t * 9) * .012 : Math.sin(t * 4) * .03; q.sx = 1 + j; q.sy = 1 - j; }
    else if (k === 'bat') { const w = Math.sin(t * 20); if (w > 0) n = 'bat2'; up = w * 2; q.rot = Math.sin(t * 3) * .08; }
    else if (k === 'imp') { const w = Math.sin(t * 12); if (o.act) n = 'imp2'; else if (w > 0) n = 'impw'; up = Math.sin(t * 4) * 2.5; if (o.m) { q.rot = s * -.16; q.sy = 1.05; } }
    else if (k === 'shroom') { const w = Math.sin(t * 5); if (o.act) n = 'shroom2'; else if (o.m) { q.sx = 1.1; q.sy = .88; } else { if (w > 0) n = 'shroomw'; q.sy = 1 + Math.abs(w) * .03; } }
    else if (k === 'dragon' || k === 'golem') {
        const w = Math.sin(t * 2.4) * .014;
        q.sy = 1 + w;
        q.sx = 1 - w * .6;
        if (o.pose === 'f') { q.sy = 1 + Math.sin(t * 13) * .05; q.sx = 1 - Math.sin(t * 13) * .035; }
        if (k === 'golem' && !o.pose && !o.still) { q.rot = Math.sin(t * 5) * .035; up = Math.abs(Math.cos(t * 5)) * 3; }
    } else if (o.act) { n = k + '2'; if (k === 'beetle') q.rot = Math.sin(t * 40) * .03; }
    else if (o.m) { q.rot = s * .13; q.sy = .96; }
    else if (!o.still) { const w = Math.sin(t * 9); if (w > 0) n = k + 'w'; up = Math.abs(Math.cos(t * 9)) * 2; q.rot = w * .03; }
    put(c, n, x + (o.jig || 0), y - up, q);
}

/* ───────── 빛과 불꽃 ───────── */
const GLOW = {};
function soft(f, far, lighter) {
    const key = f + far;
    let v = GLOW[key];
    if (v) return v;
    v = GLOW[key] = sheetOf(128, 128);
    const q = v.getContext('2d'), G = q.createRadialGradient(64, 64, 2, 64, 64, 64);
    if (lighter) { G.addColorStop(0, f); G.addColorStop(.35, f + '88'); G.addColorStop(1, f + '00'); } else { G.addColorStop(0, `rgba(${f}, 1)`); G.addColorStop(1, `rgba(${f}, 0)`); }
    q.fillStyle = G;
    q.fillRect(0, 0, 128, 128);
    return v;
}
function glow(c, x, y, r, f, a = .5) {
    c.save();
    c.globalCompositeOperation = 'lighter';
    c.globalAlpha *= a;
    c.drawImage(soft(f, 'g', true), x - r, y - r, r * 2, r * 2);
    c.restore();
}
function halo(c, x, y, r, f, a) {
    c.save();
    c.globalAlpha *= a;
    c.drawImage(soft(f, 'h', false), x - r, y - r, r * 2, r * 2);
    c.restore();
}
const FIRE = ['#d8341c', '#ff8a1f', '#ffe27a'], COLD = ['#1f77c9', '#59c8f5', '#e6fbff'];
/* 물방울 모양 세 겹이 흔들리는 불꽃 */
function flame(c, x, y, t, col = FIRE, k = 1) {
    c.save();
    c.translate(x, y);
    for (let i = 0; i < 3; i++) {
        const s = k * [1, .7, .4][i], w = 6.5 * s, h = (17 + Math.sin(t * 9 + i) * 2.4 + Math.sin(t * 17) * 1.2) * s, b = Math.sin(t * 7 + i * .8) * 3 * s;
        c.fillStyle = col[i];
        c.beginPath();
        c.moveTo(b, -h);
        c.bezierCurveTo(w * .5 + b * .5, -h * .62, w, -h * .42, w, -h * .14);
        c.bezierCurveTo(w, h * .16, -w, h * .16, -w, -h * .14);
        c.bezierCurveTo(-w, -h * .42, -w * .4, -h * .5, b, -h);
        c.fill();
        if (!i) { c.strokeStyle = 'rgba(19, 25, 54, .75)'; c.lineWidth = 1.4 * k; c.stroke(); }
    }
    c.restore();
}

/* ───────── 방 ───────── */
const MOOD = {
    forest: { n: '잊힌 숲 유적', void: '#16261c', glow: '#fff0a8', prop: 'column', lamp: '' },
    crystal: { n: '수정 동굴', void: '#0d1230', glow: '#8fe6ff', prop: 'cluster', lamp: 'lamp', halo: '170, 214, 255' },
    ember: { n: '불의 성', void: '#170b12', glow: '#ffb050', prop: 'brazier', lamp: 'torch', halo: '255, 196, 140' },
    lair: { n: '붉은 용의 방', void: '#1a0a0c', glow: '#ffb050', prop: 'brazier', lamp: 'torch', halo: '255, 196, 140' },
};
const WALL = 52;             // 위쪽 벽 높이
const ROOMPIC = {};
/* 맵 그림은 세로·정사각·가로가 있어서 바닥 모양이 가장 비슷한 것을 씀. ART.map: [파일, [바닥 x0, y0, x1, y1](그림에 대한 비율), 너비, 높이] */
function roomPic(mood, a) {
    const want = Math.log(a.w / a.h), off = m => Math.abs(Math.log((m[1][2] - m[1][0]) * m[2] / ((m[1][3] - m[1][1]) * m[3])) - want);
    return Object.values(ART.map[mood]).sort((p, q) => off(p) - off(q))[0];
}
function wantRoom(m, then) {
    if (ROOMPIC[m[0]] !== undefined) return;
    ROOMPIC[m[0]] = null;
    load(file(m[0])).then(v => {
        if (v) { ROOMPIC[m[0]] = v; if (then) then(); } else delete ROOMPIC[m[0]];
    });
}
/* 방 하나를 미리 그려 둠. a = {x, y, w, h}는 걸어 다니는 바닥 */
function bakeRoom(mood, W, H, a, rs, then) {
    const M = MOOD[mood], m = roomPic(mood, a), im = ROOMPIC[m[0]], v = sheetOf(W * rs, H * rs), c = v.getContext('2d');
    if (!im) wantRoom(m, then);
    c.scale(rs, rs);
    box(c, 0, 0, W, H, M.void);
    if (im) {
        const [x0, y0, x1, y1] = m[1], w = a.w / (x1 - x0), h = a.h / (y1 - y0), X = a.x - x0 * w, Y = a.y - y0 * h;
        const fade = (xa, ya, xb, yb, x, y, fw, fh) => {
            const G = c.createLinearGradient(xa, ya, xb, yb);
            G.addColorStop(0, M.void);
            G.addColorStop(1, M.void + '00');
            c.fillStyle = G;
            c.fillRect(x, y, fw, fh);
        };
        c.imageSmoothingQuality = 'high';
        /* 그림이 모자라는 가장자리는 뒤집은 그림으로 잇고 바깥으로 갈수록 어둡게 */
        for (const [sx, tx] of [[-1, 2 * X], [-1, 2 * (X + w)], [1, 0]]) for (const [sy, ty] of [[-1, 2 * Y], [-1, 2 * (Y + h)], [1, 0]]) { c.save(); c.translate(tx, ty); c.scale(sx, sy); c.drawImage(im, X, Y, w, h); c.restore(); }
        if (Y > 0) fade(0, Y - 70, 0, Y + 6, 0, 0, W, Y + 6);
        if (Y + h < H) fade(0, Y + h + 70, 0, Y + h - 6, 0, Y + h - 6, W, H - Y - h + 6);
        if (X > 0) fade(X - 90, 0, X + 6, 0, 0, 0, X + 6, H);
        if (X + w < W) fade(X + w + 90, 0, X + w - 6, 0, X + w - 6, 0, W - X - w + 6, H);
    }
    const lamps = M.lamp ? [.25, .75].flatMap(q => [a.x + a.w * q - 52, a.x + a.w * q + 52]).filter(x => x > a.x + 14 && x < a.x + a.w - 14 && Math.abs(x - a.x - a.w / 2) > 42) : [];
    for (const x of lamps) put(c, M.lamp, x, a.y - 14, { rs });
    return { bg: v, lamps: lamps.map(x => [x, a.y - 14 - tall(M.lamp)]) };
}
/* 문: 열리면 다음 방의 보상이 떠오름 */
function gate(c, mood, x, y, prize, t) {
    const M = MOOD[mood], k = 'door_' + (mood === 'lair' ? 'ember' : mood);
    disc(c, x, y + 1, 33, 'rgba(8, 10, 28, .4)', 6);
    put(c, prize ? k + '2' : k, x, y + 2);
    if (!prize) return;
    glow(c, x, y - 30, 48, M.glow, .55);
    for (let i = 0; i < 7; i++) { const j = (t * 24 + i * 9) % 42; disc(c, x - 13 + i * 4.4, y - j, 1.5 * (1 - j / 46), '#fff6c8'); }
    const b = Math.sin(t * 4) * 1.8;
    disc(c, x, y - 31 + b, 16, 'rgba(19, 25, 54, .82)');
    ring(c, x, y - 31 + b, 16, '#ffd23e', 2.4);
    icon(c, prize, x, y - 31 + b, prize === 'sword' ? 29 : 22);
}
