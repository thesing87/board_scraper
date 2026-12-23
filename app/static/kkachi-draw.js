// 까치네 과일청: 그리기. 캔버스 한 장에 풍경 → 떠다니는 것 → 병 뒤쪽 → 과일 → 병 앞쪽 → 까치 차례로 그림
// - 풍경은 철(봄·여름·가을·겨울)과 낮밤(사이트의 밝은·어두운 화면)에 따라 다르고, 자리가 바뀔 때만 한 장으로 구워 둠
// - 풍경과 까치·과일 껍질은 받은 그림(app/static/kkachi/), 병과 얼굴은 코드로 그림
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
const mix = (a, b, k) => '#' + [1, 3, 5].map(i => Math.round(parseInt(a.slice(i, i + 2), 16) * (1 - k) + parseInt(b.slice(i, i + 2), 16) * k).toString(16).padStart(2, '0')).join('');
/* ink: 떠다니는 꽃잎·잎의 색 (밤에는 남색을 섞음), sky: 풍경 그림이 오기 전에 깔아 둘 하늘 */
const DAY = { ink: v => v, sky: ['#5db4ea', '#e6f3fa'], glass: ['rgba(247,252,255,.7)', 'rgba(226,242,250,.78)'], tint: '#a9dcf2', guide: 'rgba(20,48,92,.5)', shade: 'rgba(70,35,10,.34)' };
const NIGHT = { ink: v => mix(v, '#1c2a5c', .46), sky: ['#0b1433', '#33508c'], glass: ['rgba(44,64,122,.5)', 'rgba(30,42,88,.4)'], tint: '#7fa9e6', guide: 'rgba(214,228,255,.6)', shade: 'rgba(5,6,20,.55)' };
const hues = () => dark ? NIGHT : DAY;

/* ───────── 풍경 ───────── 철·낮밤·가로세로마다 한 장. 쓸 것만 받고, 늦게 오면 하늘색을 깔아 두었다가 바꿈 */
const picture = k => new Promise((ok, no) => { const i = new Image(); i.onload = () => ok(i); i.onerror = no; i.src = `/kkachi/${k}.webp?v=${ART_V}`; });
const scenes = {};
function scenery() {
    const wide = view.w > view.h * .9, k = SEASON + (wide ? '-w' : '') + (dark ? '-night' : ''), s = scenes[k] ||= { line: wide ? .895 : .872 };     // line: 그림에서 평상의 뒤쪽 끝이 있는 높이
    s.wait ||= picture(k).then(i => { s.im = i; repaint(); }, () => { s.wait = null; });     // repaint는 kkachi.js
    return s;
}
/* at은 병이 놓일 자리. 병 바닥이 평상 위에 닿도록 그림의 배율과 높이를 맞춤 */
function scene(at) {
    const v = document.createElement('canvas'), { w, h, d } = view, T = hues(), u = Math.max(at.s, .55), base = at.y + (H + 14) * at.s, { im, line: edge } = scenery();
    v.width = Math.round(w * d);
    v.height = Math.round(h * d);
    const c = v.getContext('2d');
    c.scale(d, d);
    c.imageSmoothingQuality = 'high';
    if (im) {
        const y0 = base - 17 * u, z = Math.max(w / im.width, y0 / (edge * im.height)), y = y0 - edge * im.height * z, end = y + im.height * z;
        c.drawImage(im, (w - im.width * z) / 2, y, im.width * z, im.height * z);
        if (end < h) c.drawImage(im, 0, im.height - 6, im.width, 6, (w - im.width * z) / 2, end - 1, im.width * z, h - end + 1);     // 그림보다 아래는 평상 앞면을 늘려 채움
    } else { const g = c.createLinearGradient(0, 0, 0, h); T.sky.forEach((f, i) => g.addColorStop(i, f)); c.fillStyle = g; c.fillRect(0, 0, w, h); }
    /* 병 그림자 */
    c.translate(at.x, at.y); c.scale(at.s, at.s);
    c.filter = 'blur(6px)';
    oval(c, W / 2 + 26, H + 15, W / 2 + 34, 13, T.shade); oval(c, W / 2, H + 13, W / 2 - 14, 8, T.shade);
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
    skins = FRUIT.map(({ r }, l) => bake(r * s, c => skin(c, l)));
    lights = FRUIT.map(({ r }, l) => bake(r * s, c => light(c, l)));
    for (let l = 0; l <= TOP; l++) for (const [mood, shut] of MOODS) mask(null, l, mood, shut);
    for (const on of [false, true]) glass(null, on);
    for (let i = 0; i < BIRDS.length; i++) magpie(null, i);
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
/* 까치. 발끝이 (0, 0). i는 날개(위·가운데·아래) x 5 + 표정(보통·깜빡·기쁨·노래·놀람) */
const SPAN = 128, magpie = (c, i) => stamp(c, `bird ${i}`, -SPAN * BIRD_FOOT, 3 - SPAN * BIRD_TALL, SPAN, SPAN * BIRD_TALL, 1, q => { q.imageSmoothingQuality = 'high'; q.drawImage(SHEET, ...BIRDS[i], -SPAN * BIRD_FOOT, 3 - SPAN * BIRD_TALL, SPAN, SPAN * BIRD_TALL); });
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
    c.scale(Math.abs(bird.dir) < .15 ? .15 : bird.dir, 1);
    const up = Math.sin(bird.beat), wing = up > .4 ? 0 : up > -.4 ? 1 : 2, face = mood === 'scare' ? 4 : bird.open > .4 ? 3 : mood === 'joy' ? 2 : clockT % 3.7 < .1 ? 1 : 0;
    magpie(c, wing * 5 + face);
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
