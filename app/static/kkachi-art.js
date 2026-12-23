// 까치네 과일청: 그림. 과일 껍질과 까치는 받은 그림(kkachi/sheet.webp, 자리는 kkachi-atlas.js)이고 빛·얼굴·떠다니는 것은 코드로 그림 (찍어 내는 일은 kkachi-draw.js)
// - 과일은 반지름 100으로 그려 두고 화면 배율에 맞게 한 번만 구워서 찍어 씀
// - 빛은 늘 왼쪽 위에서 오니까 같이 구르는 무늬(skin)와 구르지 않는 그늘·윤기(light)를 따로 굽고, 얼굴도 표정마다 따로 구움
'use strict';

const TAU = Math.PI * 2, INK = '#43202f';
const shape = d => typeof d === 'string' ? new Path2D(d) : d;
const fill = (c, d, f) => { c.fillStyle = f; c.fill(shape(d)); };
const line = (c, d, s, w) => { c.strokeStyle = s; c.lineWidth = w; c.lineCap = c.lineJoin = 'round'; c.stroke(shape(d)); };
const oval = (c, x, y, a, b, f, r = 0) => { c.fillStyle = f; c.beginPath(); c.ellipse(x, y, a, b, r, 0, TAU); c.fill(); };
const glow = (c, x, y, r, f, g = 'rgba(255,255,255,0)') => { const q = c.createRadialGradient(x, y, 0, x, y, r); q.addColorStop(0, f); q.addColorStop(1, g); c.fillStyle = q; c.fillRect(-110, -110, 220, 220); };
/* ───────── 과일 ───────── */
/* base 튀는 과즙의 색, shade 그늘 색, soft 윤기를 줄일 것(털·거친 껍질) */
const LOOK = [
    { base: '#ee2f3b', shade: '110,0,40' }, { base: '#5c70e6', shade: '24,10,110' }, { base: '#ff4265', shade: '130,0,50' }, { base: '#ff9416', shade: '185,50,0' },
    { base: '#8c4ab8', shade: '40,0,80' }, { base: '#e3302a', shade: '110,0,40' }, { base: '#e8b85a', shade: '140,70,10', soft: .7 }, { base: '#ffa498', shade: '190,40,80', soft: .6 },
    { base: '#ffc60a', shade: '200,95,0' }, { base: '#a5d088', shade: '40,100,60', soft: .7 }, { base: '#6fc046', shade: '0,60,40' },
];

/* ───────── 얼굴 ───────── */
/* ex 눈 사이, ey 눈 높이, er 눈 크기, m 입, w 흰자가 있는 눈(짙은 과일), b 볼, br 눈썹 */
const FACE = [
    { ex: 33, ey: 4, er: 13, m: 'dot', b: '#ff9a8a' }, { ex: 30, ey: 10, er: 11, m: 'smile', w: 1, b: '#ff9fc0' }, { ex: 30, ey: 8, er: 10.5, m: 'grin', b: '#ffb0a0' }, { ex: 30, ey: 4, er: 10, m: 'cat', b: '#ff7a3c' },
    { ex: 28, ey: 4, er: 9.5, m: 'pout', w: 1, b: '#ff8fc4', br: 1 }, { ex: 28, ey: 2, er: 9, m: 'grin', b: '#ff9a7a' }, { ex: 28, ey: 4, er: 8.5, m: 'flat', b: '#f0906a' }, { ex: 25, ey: 6, er: 8, m: 'smile', b: '#ff5c7d' },
    { ex: 25, ey: 2, er: 8, m: 'grin', b: '#ff9a3c' }, { ex: 24, ey: 4, er: 7.5, m: 'smirk', b: '#f5a58a' }, { ex: 23, ey: 0, er: 7.5, m: 'grin', w: 1, b: '#ff9a9a' },
];
const MOUTH = { smile: 'M-10 0Q0 11 10 0', cat: 'M-13 0Q-6.5 9 0 0Q6.5 9 13 0', flat: 'M-9 3H9', pout: 'M-9 6Q0 -3 9 6', smirk: 'M-8 4Q4 8 12 -2', wave: 'M-13 4Q-8.5 -3 -4 3T4 3T13 2' };
/* mood: ''(제 표정) · sleep · joy · fall · worry. shut: 눈 깜빡임. gx, gy: 보는 쪽 */
const seeing = (mood, shut) => !shut && mood !== 'joy' && mood !== 'sleep';      // 눈동자가 보이는 표정
const wideEyed = mood => mood === 'fall' || mood === 'worry';
function pupil(c, er, wide) { oval(c, 0, 0, er * (wide ? .72 : .88), er * (wide ? .86 : 1.1), INK); oval(c, -er * .28, -er * .42, er * .3, er * .34, '#fff'); }
/* 눈동자는 따로 (보는 쪽으로 움직이니까) */
function face(c, l, mood = '', shut = false) {
    const F = FACE[l], { ex, ey, er } = F, my = ey + er * 1.5 + 5, wide = wideEyed(mood);
    for (const s of [-1, 1]) {
        oval(c, s * (ex + er * 1.5 + 3), ey + er * 1.35, er * 1.05, er * .62, F.b);
        const x = s * ex;
        if (mood === 'sleep' || shut) line(c, `M${x - er} ${ey}Q${x} ${ey + er * .95} ${x + er} ${ey}`, INK, er * .42);
        else if (mood === 'joy') line(c, `M${x - er} ${ey + er * .4}Q${x} ${ey - er * 1.1} ${x + er} ${ey + er * .4}`, INK, er * .46);
        else if (F.w || wide) oval(c, x, ey, er * (wide ? 1.58 : 1.32), er * (wide ? 1.8 : 1.5), '#fff');
        if (mood === 'worry') line(c, `M${x - er * s} ${ey - er * 2.3}L${x + er * s} ${ey - er * 1.7}`, INK, er * .4);
        else if (F.br && !mood && !shut) line(c, `M${x - er * s} ${ey - er * 1.5}L${x + er * s} ${ey - er * 2.2}`, INK, er * .42);
    }
    c.save();
    c.translate(0, my);
    c.scale(er / 9, er / 9);
    const m = mood === 'sleep' ? 'dot' : mood === 'joy' ? 'grin' : mood === 'fall' ? 'o' : mood === 'worry' ? 'wave' : F.m;
    if (m === 'grin') { fill(c, 'M-13 -1Q0 3 13 -1Q11 17 0 17Q-11 17 -13 -1Z', '#7c1630'); fill(c, 'M-7 13Q0 6 7 13Q4 17 0 17Q-4 17 -7 13Z', '#ff8a96'); }
    else if (m === 'o') oval(c, 0, 5, 5.5, 7, '#7c1630');
    else if (m === 'dot') oval(c, 0, 3, 3.6, 3.2, '#7c1630');
    else line(c, MOUTH[m], INK, 4.2);
    c.restore();
}
/* 과일 한 겹씩 */
let SHEET = null;     // 받은 그림 묶음
const skin = (c, l) => { c.imageSmoothingQuality = 'high'; c.drawImage(SHEET, ...SKINS[l], -105, -150, 210, 255); };
function light(c, l) {     // 말랑한 공처럼: 오른쪽 아래로 짙어지는 그늘, 바닥에서 되비친 빛, 왼쪽 위의 윤기
    const { shade, soft = 1 } = LOOK[l], blur = (x, y, r0, X, Y, r1, stops) => { const g = c.createRadialGradient(x, y, r0, X, Y, r1); for (const [at, f] of stops) g.addColorStop(at, f); c.fillStyle = g; c.fillRect(-101, -101, 202, 202); };
    c.save();
    c.beginPath(); c.arc(0, 0, 100.5, 0, TAU); c.clip();
    blur(-34, -38, 22, -14, -16, 124, [[0, `rgba(${shade},0)`], [.45, `rgba(${shade},.07)`], [.78, `rgba(${shade},.32)`], [1, `rgba(${shade},.68)`]]);
    blur(-16, -18, 88, 0, 0, 101, [[0, 'rgba(255,255,255,0)'], [1, `rgba(255,236,214,${.2 * soft})`]]);
    blur(-38, -42, 0, -38, -42, 50, [[0, `rgba(255,255,255,${.62 * soft})`], [.35, `rgba(255,255,255,${.3 * soft})`], [1, 'rgba(255,255,255,0)']]);
    c.restore();
    c.save(); c.translate(-45, -50); c.rotate(-.75); c.scale(1, .56); glow(c, 0, 0, 21, `rgba(255,255,255,${.95 * soft})`); c.restore();
}
const SPREAD = 1.5;     // 잎과 꼭지까지 담는 너비 (반지름의 몇 배)
function bake(px, fn) {
    const v = document.createElement('canvas'), n = v.width = v.height = Math.ceil(px * SPREAD * 2), c = v.getContext('2d');
    c.translate(n / 2, n / 2);
    c.scale(px / 100, px / 100);
    fn(c);
    return v;
}
/* 글자 옆에 쓸 작은 그림 */
const icons = {};
function icon(l, size = 96, mood = '') {
    return icons[l + mood + size] ||= bake(size / 2.7, c => { c.translate(0, 13); skin(c, l); light(c, l); face(c, l, mood); if (seeing(mood)) for (const s of [-1, 1]) { c.save(); c.translate(s * FACE[l].ex, FACE[l].ey); pupil(c, FACE[l].er, wideEyed(mood)); c.restore(); } }).toDataURL();
}

/* ───────── 바람에 떠다니는 것 ───────── (T는 kkachi-draw.js의 낮·밤 색) */
/* 꽃과 잎. r은 반지름, (0, 0)이 가운데 */
const pin = (c, x, y, r, turn, fn) => { c.save(); c.translate(x, y); c.rotate(turn); c.scale(r / 10, r / 10); fn(); c.restore(); };
const PETAL = 'M0 0C-7 -3 -7 -11 -2 -11.5L0 -9.6L2 -11.5C7 -11 7 -3 0 0Z';
/* 단풍잎 */
const MAPLE = 'M0 10L.8 3.6L5.4 6L4.4 3L10 2.6L6.6 -.2L9.4 -4.4L4.6 -3.2L4.4 -6L1.6 -3.8L0 -10L-1.6 -3.8L-4.4 -6L-4.6 -3.2L-9.4 -4.4L-6.6 -.2L-10 2.6L-4.4 3L-5.4 6L-.8 3.6Z';
const maple = (c, x, y, r, turn, color) => pin(c, x, y, r, turn, () => { fill(c, MAPLE, color); line(c, 'M0 10V-5M0 2L6 1.6M0 2L-6 1.6', 'rgba(90,10,0,.28)', .8); });
/* 은행잎 */
const ginkgo = (c, x, y, r, turn, T) => pin(c, x, y, r, turn, () => { line(c, 'M0 10C.4 6 .2 3 0 1', T.ink('#c99a1c'), 1.4); fill(c, 'M0 3C-3 1 -9 -1 -10 -4C-7 -8 -3 -8.6 -.8 -7.4L0 -4L.8 -7.4C3 -8.6 7 -8 10 -4C9 -1 3 1 0 3Z', T.ink('#ffc928')); });
const LEAVES = ['#e8452c', '#f2801e', '#d63a2f', '#f6a81c'];     // 가을 잎
/* 잠자리: 오른쪽을 봄 */
function dragonfly(c, T) {
    c.fillStyle = 'rgba(255,255,255,.62)';
    for (const [x, y, a, b, t] of [[-1, -8, 3.2, 9, -.25], [5, -8.4, 3.2, 9.4, .22], [-1, 7, 2.8, 7, .3], [5, 7.2, 2.8, 7.4, -.2]]) { c.beginPath(); c.ellipse(x, y, a, b, t, 0, TAU); c.fill(); c.strokeStyle = T.ink('#6d8bb0'); c.lineWidth = .5; c.stroke(); }
    line(c, 'M-18 1C-10 0 -4 0 3 0', T.ink('#d8392c'), 2.4);
    oval(c, 4, 0, 5, 2.9, T.ink('#b52a22')); oval(c, 10, 0, 2.9, 3, T.ink('#8c1f1c')); oval(c, 11, -1.2, 1, 1, '#fff');
}
