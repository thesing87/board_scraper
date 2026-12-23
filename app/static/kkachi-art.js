// 까치네 과일청: 그림. 과일 껍질·까치·떠다니는 것은 받은 그림(kkachi/sheet.webp, 자리는 kkachi-atlas.js)이고 빛과 얼굴은 코드로 그림 (찍어 내는 일은 kkachi-draw.js)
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
    { base: '#f0202c', shade: '90,0,20' }, { base: '#6a78f0', shade: '20,14,100' }, { base: '#ff4f62', shade: '120,0,40', soft: .85 }, { base: '#ff9310', shade: '150,40,0' },
    { base: '#a04ad0', shade: '34,0,80' }, { base: '#ee2c26', shade: '96,0,20' }, { base: '#eda02c', shade: '110,46,0', soft: .75 }, { base: '#ffa58c', shade: '170,40,60', soft: .5 },
    { base: '#ffc60a', shade: '160,80,0' }, { base: '#a9d077', shade: '30,80,30', soft: .6 }, { base: '#6cc22e', shade: '0,50,20' },
];

/* ───────── 얼굴 ───────── */
/* ex 눈 사이, ey 눈 높이, er 눈 크기, m 입, w 흰자가 있는 눈(짙은 과일), b 볼, br 눈썹 */
const FACE = [
    { ex: 36, ey: 6, er: 16.5, m: 'dot', b: '255,170,150' }, { ex: 34, ey: 12, er: 14.5, m: 'smile', w: 1, b: '255,130,190' }, { ex: 34, ey: 12, er: 13.5, m: 'grin', b: '255,196,190' }, { ex: 34, ey: 8, er: 13.5, m: 'cat', b: '255,84,60' },
    { ex: 33, ey: 8, er: 13, m: 'pout', w: 1, b: '255,120,190', br: 1 }, { ex: 32, ey: 8, er: 12.5, m: 'grin', b: '255,176,150' }, { ex: 32, ey: 8, er: 12, m: 'flat', b: '255,96,70' }, { ex: 31, ey: 8, er: 12, m: 'smile', b: '255,92,120' },
    { ex: 30, ey: 6, er: 11.5, m: 'grin', b: '255,110,60' }, { ex: 30, ey: 6, er: 11.5, m: 'smirk', w: 1, b: '255,120,130' }, { ex: 30, ey: 4, er: 11.5, m: 'grin', w: 1, b: '255,130,150' },
];
const MOUTH = { smile: 'M-10 0Q0 11 10 0', cat: 'M-13 0Q-6.5 9 0 0Q6.5 9 13 0', flat: 'M-9 3H9', pout: 'M-9 6Q0 -3 9 6', smirk: 'M-8 4Q4 8 12 -2', wave: 'M-13 4Q-8.5 -3 -4 3T4 3T13 2' };
/* mood: ''(제 표정) · sleep · joy · fall · worry. shut: 눈 깜빡임. gx, gy: 보는 쪽 */
const seeing = (mood, shut) => !shut && mood !== 'joy' && mood !== 'sleep';      // 눈동자가 보이는 표정
const wideEyed = mood => mood === 'fall' || mood === 'worry';
/* 눈동자: 짙은 갈색 유리알. 아래쪽에 되비친 빛, 왼쪽 위에 큰 반짝임. rim: 짙은 과일에서는 옅은 테 */
function pupil(c, er, wide, rim) {
    const a = er * (wide ? .72 : 1), b = er * (wide ? .84 : 1.22), g = c.createRadialGradient(0, b * .55, 0, 0, b * .1, b * 1.15);
    g.addColorStop(0, '#9a5a2c'); g.addColorStop(.45, '#4a2014'); g.addColorStop(1, '#1d0b0e');
    if (rim && !wide) oval(c, 0, 0, a * 1.13, b * 1.11, 'rgba(255,240,230,.5)');
    oval(c, 0, 0, a, b, g);
    oval(c, -a * .32, -b * .4, a * .4, a * .44, '#fff');
    oval(c, a * .36, b * .34, a * .17, a * .17, 'rgba(255,255,255,.85)');
}
/* 눈동자는 따로 (보는 쪽으로 움직이니까) */
function face(c, l, mood = '', shut = false) {
    const F = FACE[l], { ex, ey, er } = F, my = ey + er * 1.5 + 4, wide = wideEyed(mood);
    for (const s of [-1, 1]) {
        c.save();     // 볼: 번지는 분홍
        c.translate(s * (ex + er * 1.05 + 3), ey + er * 1.55); c.scale(1, .62);
        const g = c.createRadialGradient(0, 0, 0, 0, 0, er * 1.55); g.addColorStop(0, `rgba(${F.b},.92)`); g.addColorStop(.45, `rgba(${F.b},.6)`); g.addColorStop(1, `rgba(${F.b},0)`);
        c.fillStyle = g; c.fillRect(-er * 1.6, -er * 1.6, er * 3.2, er * 3.2);
        c.restore();
        const x = s * ex, lid = d => { if (F.w) line(c, d, 'rgba(255,240,230,.5)', er * .62); line(c, d, '#2a1014', er * .38); };
        if (mood === 'sleep' || shut) lid(`M${x - er} ${ey}Q${x} ${ey + er * .95} ${x + er} ${ey}`);
        else if (mood === 'joy') lid(`M${x - er} ${ey + er * .4}Q${x} ${ey - er * 1.1} ${x + er} ${ey + er * .4}`);
        else if (wide) { const g = c.createLinearGradient(0, ey - er * 1.7, 0, ey + er * 1.7); g.addColorStop(0, '#d8dbe8'); g.addColorStop(.4, '#fff'); oval(c, x, ey, er * 1.5, er * 1.72, 'rgba(42,16,20,.75)'); oval(c, x, ey, er * 1.38, er * 1.6, g); }
        if (mood === 'worry') line(c, `M${x - er * s} ${ey - er * 2.3}L${x + er * s} ${ey - er * 1.8}`, INK, er * .36);
        else if (F.br && !mood && !shut) line(c, `M${x - er * s} ${ey - er * 1.6}L${x + er * s} ${ey - er * 2.1}`, INK, er * .36);
    }
    c.save();
    c.translate(0, my);
    c.scale(er / 11.5, er / 11.5);
    const m = mood === 'sleep' ? 'dot' : mood === 'joy' ? 'grin' : mood === 'fall' ? 'o' : mood === 'worry' ? 'wave' : F.m, dark = '#2a1014';
    if (m === 'grin') {
        const lips = shape('M-13 -1Q0 3 13 -1Q11 17 0 17Q-11 17 -13 -1Z'), g = c.createLinearGradient(0, 0, 0, 17); g.addColorStop(0, '#5a0f1e'); g.addColorStop(1, '#9c2438');
        fill(c, lips, g); fill(c, 'M-8 14Q-4 7 0 8.4Q4 7 8 14Q4 17 0 17Q-4 17 -8 14Z', '#ff8c98'); line(c, lips, dark, 2.2);
    } else if (m === 'o') { oval(c, 0, 5, 6.4, 8, dark); oval(c, 0, 6, 4.4, 5.8, '#a02a3c'); }
    else if (m === 'dot') oval(c, 0, 3, 3.6, 3, dark);
    else { if (F.w) line(c, MOUTH[m], 'rgba(255,240,230,.45)', 6.4); line(c, MOUTH[m], dark, 3.8); }
    c.restore();
}
/* 과일 한 겹씩 */
let SHEET = null;     // 받은 그림 묶음
const skin = (c, l) => { c.imageSmoothingQuality = 'high'; c.drawImage(SHEET, ...SKINS[l], -105, -150, 210, 255); };
/* (그라데이션의 안쪽 원은 바깥 원 안에 쏙 들어 있어야 함. 삐져나오면 온몸에 흰빛이 덮임)
   구르지 않는 빛: 뒤에 지는 옅은 그림자, 오른쪽 아래로 짙어지는 그늘, 바닥에서 되비친 테, 왼쪽 위에 비친 창문 빛 */
function light(c, l) {
    const { shade, soft = 1 } = LOOK[l], blur = (x, y, r0, X, Y, r1, stops, far = 101) => { const g = c.createRadialGradient(x, y, r0, X, Y, r1); for (const [at, f] of stops) g.addColorStop(at, f); c.fillStyle = g; c.fillRect(-far, -far, far * 2, far * 2); };
    c.save();     // 몸통 바깥으로만 지는 그림자. 겹친 과일이 또렷이 나뉘어 보임
    const ring = new Path2D(); ring.rect(-125, -125, 250, 250); ring.arc(0, 0, 99.6, 0, TAU); c.clip(ring, 'evenodd');
    blur(2, 4, 94, 2, 4, 114, [[0, `rgba(${shade},.42)`], [.4, `rgba(${shade},.16)`], [1, `rgba(${shade},0)`]], 125);
    c.restore();
    c.save();
    c.beginPath(); c.arc(0, 0, 100.4, 0, TAU); c.clip();
    blur(-30, -36, 30, -12, -14, 122, [[0, `rgba(${shade},0)`], [.5, `rgba(${shade},.03)`], [.8, `rgba(${shade},.22)`], [1, `rgba(${shade},.56)`]]);
    blur(-7, -8, 88, 0, 0, 101, [[0, 'rgba(255,255,255,0)'], [.7, `rgba(255,236,206,${.1 * soft})`], [1, `rgba(255,240,214,${.34 * soft})`]]);
    blur(-38, -46, 0, -38, -46, 58, [[0, `rgba(255,255,255,${.5 * soft})`], [.4, `rgba(255,255,255,${.2 * soft})`], [1, 'rgba(255,255,255,0)']]);
    c.restore();
    c.save();     // 창문 빛: 둥근 막대와 작은 점
    c.translate(-43, -58); c.rotate(-.64);
    const g = c.createLinearGradient(0, -10, 0, 11); g.addColorStop(0, `rgba(255,255,255,${.96 * soft})`); g.addColorStop(1, `rgba(255,255,255,${.3 * soft})`);
    c.fillStyle = g; c.beginPath(); c.ellipse(0, 0, 23, 10.5, 0, 0, TAU); c.fill();
    oval(c, -36, 4, 5.4, 4.6, `rgba(255,255,255,${.75 * soft})`);
    c.restore();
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
/* 꽃잎·낙엽·눈송이·잠자리. (0, 0)이 가운데, 큰 쪽이 2r. night: 밤에는 남색을 덧입힘 */
function bit(c, at, r, night) {
    const [x, y, w, h] = at, k = 2 * r / Math.max(w, h);
    c.imageSmoothingQuality = 'high';
    c.drawImage(SHEET, x, y, w, h, -w * k / 2, -h * k / 2, w * k, h * k);
    if (night) { c.save(); c.globalCompositeOperation = 'source-atop'; c.fillStyle = 'rgba(24,36,88,.42)'; c.fillRect(-r, -r, r * 2, r * 2); c.restore(); }
}
