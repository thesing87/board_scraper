// 까치네 과일청: 그림. 사진이나 이미지 파일 없이 모두 코드로 그림 (찍어 내는 일은 kkachi-draw.js)
// - 과일은 반지름 100으로 그려 두고 화면 배율에 맞게 한 번만 구워서 찍어 씀
// - 빛은 늘 왼쪽 위에서 오니까 같이 구르는 무늬(skin)와 구르지 않는 그늘·윤기(light)를 따로 굽고, 얼굴도 표정마다 따로 구움
'use strict';

const TAU = Math.PI * 2, INK = '#43202f';
const shape = d => typeof d === 'string' ? new Path2D(d) : d;
const fill = (c, d, f) => { c.fillStyle = f; c.fill(shape(d)); };
const line = (c, d, s, w) => { c.strokeStyle = s; c.lineWidth = w; c.lineCap = c.lineJoin = 'round'; c.stroke(shape(d)); };
const oval = (c, x, y, a, b, f, r = 0) => { c.fillStyle = f; c.beginPath(); c.ellipse(x, y, a, b, r, 0, TAU); c.fill(); };
const glow = (c, x, y, r, f, g = 'rgba(255,255,255,0)') => { const q = c.createRadialGradient(x, y, 0, x, y, r); q.addColorStop(0, f); q.addColorStop(1, g); c.fillStyle = q; c.fillRect(-110, -110, 220, 220); };
/* 씨앗이 정해진 난수: 무늬가 늘 같게 */
const fixed = n => () => (n = Math.imul(n ^ n >>> 15, 0x2C1B3C6D) + 0x9E3779B9 | 0, ((n ^ n >>> 13) >>> 0) / 4294967296);
const leaf = (c, x, y, turn, long, a, b) => { c.save(); c.translate(x, y); c.rotate(turn); fill(c, `M0 0C${long * .2} ${-long * .42} ${long * .72} ${-long * .4} ${long} 0C${long * .72} ${long * .3} ${long * .2} ${long * .3} 0 0Z`, a); line(c, `M4 0L${long * .82} -1`, b, Math.max(3, long * .06)); c.restore(); };
const dots = (c, seed, color, r, gap, clear = 48) => {     // 서로 gap만큼 떨어진 점. 얼굴 자리는 비움
    const q = fixed(seed), put = [];
    for (let i = 0; i < 700; i++) {
        const x = q() * 190 - 95, y = q() * 190 - 95;
        if (x * x + y * y > 8300 || Math.abs(x) < clear && y > -16 && y < 42 || put.some(p => (p[0] - x) ** 2 + (p[1] - y) ** 2 < gap * gap)) continue;
        put.push([x, y]);
        oval(c, x, y, r * (.75 + q() * .5), r * (.75 + q() * .5), color);
    }
};

/* ───────── 과일 ───────── */
/* base 바탕, shade 그늘, edge 테두리, soft 윤기를 줄일 것(털·거친 껍질), back 몸 뒤, skin 몸 위 무늬(동그라미 안쪽만), top 몸 앞 */
const LOOK = [
    { base: '#ee2f3b', shade: '120,0,50,.26', edge: '#a51230', back(c) { line(c, 'M2 -84C4 -108 14 -126 32 -138', '#7d9a3f', 10); }, skin(c) { oval(c, -16, -18, 70, 66, '#ff4d52'); }, top(c) { oval(c, 3, -84, 18, 6, '#a51230'); } },
    { base: '#4f6bd8', shade: '20,10,110,.3', edge: '#28388c', back() {}, skin(c) { oval(c, -14, -8, 76, 72, '#6c88ee'); glow(c, 30, 40, 70, 'rgba(190,205,255,.35)', 'rgba(190,205,255,0)'); },
        top(c) { fill(c, 'M-36 -66L-25 -88L-12 -77L0 -97L12 -77L25 -88L36 -66C24 -50 -24 -50 -36 -66Z', '#3a50b4'); oval(c, 0, -66, 21, 7, '#1f2c76'); } },
    { base: '#ff4265', shade: '140,0,70,.24', edge: '#b01743', back(c) { line(c, 'M0 -90C0 -108 6 -118 14 -126', '#4b9a3e', 10); }, skin(c) { oval(c, -14, -10, 78, 74, '#ff6580'); for (const [x, y] of [[-68, -18], [-80, 16], [-58, 48], [-28, 70], [8, 80], [42, 66], [68, 40], [82, 6], [70, -28], [-40, -40], [40, -40]]) { oval(c, x, y + 1.5, 4.6, 7, '#c4224c', x / 160); oval(c, x, y, 4, 6, '#ffe48f', x / 160); } },
        top(c) { for (const [a, l] of [[2.75, 56], [.38, 56], [2.25, 50], [.9, 50], [1.57, 40]]) leaf(c, 0, -90, a, l, '#54b848', '#2f8a39'); } },
    { base: '#ff9416', shade: '190,50,0,.3', edge: '#c25a00', back() {}, skin(c) { oval(c, -14, -12, 78, 74, '#ffab3a'); dots(c, 5, '#f08205', 2.7, 19); }, top(c) { leaf(c, 6, -88, -.5, 62, '#5bb546', '#38893a'); for (const a of [0, 1.05, 2.1, 3.14, 4.2, 5.2]) oval(c, Math.cos(a) * 9, -86 + Math.sin(a) * 4, 9, 5, '#4a9a3c', a); oval(c, 0, -88, 6, 4, '#7a6a2c'); } },
    { base: '#8c2d7c', shade: '40,0,60,.34', edge: '#4c1448', back(c) { line(c, 'M4 -84C5 -102 -2 -116 -12 -124', '#7a5230', 10); }, skin(c) { oval(c, -20, -18, 70, 66, '#a8449a'); glow(c, -34, -30, 60, 'rgba(236,190,255,.38)', 'rgba(236,190,255,0)'); line(c, 'M5 -98C44 -62 50 34 16 98', '#631a58', 6); }, top(c) { oval(c, 4, -86, 17, 6, '#4c1448'); } },
    { base: '#e3302a', shade: '110,0,40,.28', edge: '#94101f', back() {}, skin(c) { oval(c, -14, -12, 78, 74, '#f34c3c'); glow(c, 0, -86, 78, 'rgba(255,210,92,.95)', 'rgba(255,210,92,0)'); dots(c, 31, 'rgba(255,222,160,.75)', 2.3, 24); },
        top(c) { oval(c, 0, -85, 32, 10, '#8d2a1c'); line(c, 'M0 -84C1 -104 6 -118 14 -128', '#6e4426', 11); leaf(c, 6, -106, -.42, 70, '#62ba4a', '#3c9140'); } },
    { base: '#e8b85a', shade: '150,80,10,.28', edge: '#9a6820', soft: .55, back() {}, skin(c) { oval(c, -14, -12, 78, 74, '#f6d189'); glow(c, 0, -90, 60, 'rgba(196,132,48,.55)', 'rgba(196,132,48,0)'); dots(c, 11, '#fde9b8', 2, 12); }, top(c) { oval(c, 0, -86, 26, 8, '#93622a'); line(c, 'M1 -86C2 -104 6 -116 9 -130', '#6e4a28', 13); oval(c, 9, -131, 9, 5, '#8a6238', -.2); } },
    { base: '#ffb39c', shade: '190,30,90,.22', edge: '#c44d63', soft: .35, back(c) { leaf(c, 2, -92, -.35, 70, '#66b94c', '#3f9242'); leaf(c, -2, -92, 3.5, 64, '#58aa45', '#37853a'); }, skin(c) { glow(c, -30, -30, 110, '#ffd9bd', 'rgba(255,217,189,0)'); glow(c, 54, 30, 118, '#ff6786', 'rgba(255,103,134,0)'); glow(c, -84, 50, 60, 'rgba(255,120,145,.7)', 'rgba(255,120,145,0)'); line(c, 'M-4 -99C-46 -66 -56 -30 -53 0', '#e2607a', 5); }, top(c) { oval(c, 0, -89, 20, 7, '#a8505a'); line(c, 'M0 -88V-104', '#6e4a28', 10); } },
    { base: '#ffc60a', shade: '205,105,0,.36', edge: '#b67a00', back(c) { line(c, 'M0 -90C2 -106 -4 -116 -10 -122', '#7f9a45', 11); }, skin(c) { oval(c, -14, -12, 78, 74, '#ffd53a'); for (const x of [51, 83]) { c.beginPath(); c.ellipse(0, 0, x, 98, 0, 0, TAU); c.strokeStyle = '#e9a800'; c.lineWidth = 14; c.stroke(); c.strokeStyle = '#fffbe6'; c.lineWidth = 8.5; c.stroke(); } }, top(c) { oval(c, 0, -91, 17, 8, '#8fa54e'); oval(c, 0, -92, 9, 4, '#6d8238'); oval(c, 0, 92, 9, 4, '#c98a00'); } },
    { base: '#a5d088', shade: '50,110,50,.3', edge: '#55834a', soft: .5, back(c) { line(c, 'M0 -90V-120M-30 -120C-14 -124 12 -118 31 -126', '#86ad63', 14); }, skin(c) { oval(c, -14, -12, 78, 74, '#b9de9c'); net(c); }, top(c) { oval(c, 0, -91, 19, 7, '#6d9556'); } },
    { base: '#3fae56', shade: '0,55,50,.34', edge: '#0f5230', back(c) { line(c, 'M0 -88C-3 -106 10 -112 5 -126C1 -137 -15 -134 -11 -123', '#4b8a3c', 10); }, skin(c) { oval(c, -14, -12, 80, 76, '#5cc46c'); for (const [x, w] of [[50, 8], [77, 7.5], [96, 6]]) for (const s of [-1, 1]) stripe(c, x * s, w); }, top(c) { oval(c, 0, -90, 16, 6, '#0f5230'); } },
];
/* 멜론 그물: 세로·가로 곡선을 조금씩 어긋나게 */
function net(c) {
    const q = fixed(77), wob = () => (q() - .5) * 13;
    c.strokeStyle = '#f3f8e2';
    c.lineCap = c.lineJoin = 'round';
    for (const x of [-92, -72, -48, -20, 12, 40, 66, 88]) { c.lineWidth = 3 + q() * 2.4; c.beginPath(); for (let i = -7; i <= 7; i++) { const y = i * 14.2, k = Math.sqrt(Math.max(0, 1 - (y / 101) ** 2)); c.lineTo(x * k + wob() * k, y + wob() * .4); } c.stroke(); }
    for (const y of [-74, -52, -28, -4, 22, 47, 70]) { c.lineWidth = 2.6 + q() * 2.2; c.beginPath(); for (let i = -7; i <= 7; i++) { const x = i * 14, k = 1 - (x / 100) ** 2; c.lineTo(x, y + 9 * k + wob()); } c.stroke(); }
}
/* 수박 줄무늬: 세로 곡선을 따라 들쭉날쭉한 띠 */
function stripe(c, x, w) {
    const L = [], R = [];
    for (let i = -10; i <= 10; i++) { const y = i * 9.8, k = Math.sqrt(1 - (y / 101) ** 2), z = (i & 1 ? 1 : -.35) * w * .62; L.push(`${x * k - (w * .75 + z) * k} ${y}`); R.unshift(`${x * k + (w * .75 - z) * k} ${y}`); }
    fill(c, 'M' + [...L, ...R].join('L') + 'Z', '#14693a');
}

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
/* 과일 한 겹씩. px는 화면 배율까지 셈한 반지름 */
function skin(c, l, px) {
    const L = LOOK[l], w = Math.min(12, Math.max(5.5, 130 / px));
    L.back(c);
    oval(c, 0, 0, 100, 100, L.edge);
    c.save();
    c.beginPath(); c.arc(0, 0, 100 - w, 0, TAU); c.clip();
    c.fillStyle = L.base; c.fillRect(-100, -100, 200, 200);
    L.skin(c);
    c.restore();
    L.top(c);
}
function light(c, l) {
    const k = LOOK[l].soft || 1;
    c.save();
    c.beginPath(); c.arc(0, 0, 96, 0, TAU); c.clip();
    c.beginPath(); c.rect(-120, -120, 240, 240); c.arc(-17, -20, 99, 0, TAU, true); c.fillStyle = `rgba(${LOOK[l].shade})`; c.fill('evenodd');
    c.beginPath(); c.arc(0, 0, 97, 0, TAU); c.arc(9, 11, 97, 0, TAU, true); c.fillStyle = `rgba(255,255,255,${.26 * k + .06})`; c.fill('evenodd');
    c.restore();
    oval(c, -47, -50, 20, 11, `rgba(255,255,255,${.86 * k})`, -.75);
    oval(c, -68, -24, 6, 5, `rgba(255,255,255,${.8 * k})`);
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
    return icons[l + mood + size] ||= bake(size / 2.7, c => { c.translate(0, 13); skin(c, l, size / 2.7); light(c, l); face(c, l, mood); if (seeing(mood)) for (const s of [-1, 1]) { c.save(); c.translate(s * FACE[l].ex, FACE[l].ey); pupil(c, FACE[l].er, wideEyed(mood)); c.restore(); } }).toDataURL();
}

/* ───────── 까치 ───────── */
/* 오른쪽을 봄, 발끝이 (0, 0). 날개는 어깨가 (0, 0). mood '' · joy · scare, open 부리 */
const PLUME = '#1f2437';
function wing(c, dim) {
    fill(c, 'M7 4C4 -18 -12 -46 -38 -60C-47 -63 -51 -57 -49 -48C-46 -24 -34 -3 -16 7C-7 11 6 12 7 4Z', PLUME);
    fill(c, 'M-20 -40C-27 -50 -34 -55 -39 -57C-45 -58 -47 -54 -45 -47C-42 -26 -33 -8 -20 1C-23 -12 -24 -26 -20 -40Z', dim ? '#234a86' : '#2f6bc2');
    line(c, 'M-41 -48C-38 -28 -31 -14 -22 -4M-33 -50C-31 -34 -27 -20 -21 -8', dim ? '#1a3a6d' : '#1f4e9a', 2);
    fill(c, 'M3 -1C0 -16 -8 -30 -19 -39C-23 -26 -20 -10 -12 1C-6 5 1 5 3 -1Z', dim ? '#dfe5f2' : '#fff');
}
function body(c, mood = '', open = 0, blink = false) {
    fill(c, 'M-15 -45C-38 -57 -66 -66 -88 -66C-97 -65 -98 -57 -91 -54C-68 -47 -40 -29 -16 -24Z', PLUME);
    c.save();
    c.translate(0, -37);
    line(c, 'M-24 -5C-46 -14 -66 -21 -86 -23', '#3b86a8', 3.4);
    line(c, 'M-26 3C-46 -4 -62 -11 -78 -15', '#2f6bc2', 2.6);
    line(c, 'M-4 22L-6 35M7 22L6 35', '#5a6078', 3.4);
    oval(c, 1, 5, 27, 21, PLUME, -.12);
    fill(c, 'M-19 11C-12 27 17 31 26 9C27 2 20 -1 11 2C1 6 -9 9 -19 11Z', '#fff');
    fill(c, 'M-19 11C-12 27 17 31 26 9C20 20 -4 22 -19 11Z', '#d5deee');
    oval(c, 21, -17, 19.5, 18.5, PLUME);
    oval(c, 15, -25, 9, 5.5, '#39425f', -.5);
    fill(c, `M36 -24C44 -24 52 -20 57 ${-15 - open * 3}C50 -13 43 -13 36 -14Z`, '#6b7288');
    fill(c, `M36 -15C43 -14 49 -13 53 ${-12 + open * 7}C47 ${-8 + open * 6} 41 -8 35 -10Z`, '#454b60');
    if (mood === 'joy' || blink) line(c, mood === 'joy' ? 'M19 -17Q25 -26 31 -17' : 'M19 -20Q25 -15 31 -20', '#fff', 3);
    else { const k = mood === 'scare' ? 1.22 : 1; oval(c, 25, -20, 7.2 * k, 7.8 * k, '#fff'); oval(c, 27, -19.4, mood === 'scare' ? 2.6 : 4.2, mood === 'scare' ? 3 : 4.8, '#12141f'); oval(c, 25.6, -21.6, 1.7, 1.8, '#fff'); }
    oval(c, 17, -9, 4.6, 2.8, '#ff8d7c');
    c.restore();
}

/* ───────── 풍경에 놓이는 것 ───────── (T는 kkachi-draw.js의 낮·밤 색) */
/* 까치밥으로 남겨 둔 감. raw는 여름의 풋감 */
function kaki(c, x, y, r, T, raw = false) {
    c.save();
    c.translate(x, y);
    c.scale(r / 100, r / 100);
    oval(c, 0, 0, 104, 92, T.ink(raw ? '#4d7a26' : '#a83c0c'));
    oval(c, 0, 0, 95, 83, T.ink(raw ? '#7fb03a' : '#f0641e'));
    oval(c, -16, -14, 68, 58, T.ink(raw ? '#9cc956' : '#ff8433'));
    oval(c, -40, -36, 20, 11, 'rgba(255,255,255,.75)', -.6);
    for (const a of [.5, 2.1, 3.7, 5.3]) leaf(c, 0, -72, a, 44, T.ink('#6b8a3a'), T.ink('#4b6526'));
    c.restore();
}
/* 장독 */
function onggi(c, x, y, r, T, snowy) {
    c.save();
    c.translate(x, y);
    c.scale(r / 100, r / 100);
    oval(c, 12, 0, 104, 14, T.shade);
    fill(c, 'M-58 0C-96 -46 -104 -110 -66 -158H66C104 -110 96 -46 58 0Z', T.pot[0]);
    fill(c, 'M58 0C96 -46 104 -110 66 -158H30C70 -110 66 -46 20 0Z', T.pot[1]);
    line(c, 'M-86 -96C-40 -86 40 -86 87 -96M-84 -84C-40 -74 40 -74 85 -84', T.pot[1], 4);
    line(c, 'M-70 -130C-84 -104 -84 -70 -72 -44', T.pot[2], 8);
    fill(c, 'M-78 -156C-78 -174 78 -174 78 -156C78 -148 -78 -148 -78 -156Z', T.pot[1]);
    fill(c, 'M-74 -164C-62 -186 62 -186 74 -164C50 -156 -50 -156 -74 -164Z', T.pot[0]);
    if (snowy) { fill(c, 'M-80 -166C-78 -200 -30 -208 4 -206C44 -206 80 -196 82 -166C70 -156 58 -168 44 -162C26 -154 14 -168 -6 -162C-28 -154 -40 -168 -56 -162C-68 -158 -76 -158 -80 -166Z', T.snow); fill(c, 'M82 -166C70 -156 58 -168 44 -162C26 -154 14 -168 -6 -162C20 -176 60 -178 82 -166Z', T.snow2); }
    c.restore();
}
/* 꽃과 잎. r은 반지름, (0, 0)이 가운데 */
const pin = (c, x, y, r, turn, fn) => { c.save(); c.translate(x, y); c.rotate(turn); c.scale(r / 10, r / 10); fn(); c.restore(); };
const PETAL = 'M0 0C-7 -3 -7 -11 -2 -11.5L0 -9.6L2 -11.5C7 -11 7 -3 0 0Z';
const blossom = (c, x, y, r, turn, T) => pin(c, x, y, r, turn, () => {     // 벚꽃
    for (let i = 0; i < 5; i++) { c.rotate(TAU / 5); fill(c, PETAL, T.ink(i & 1 ? '#ffd9e6' : '#ffc6da')); }
    for (let i = 0; i < 5; i++) { c.rotate(TAU / 5); line(c, 'M0 0V-4.6', T.ink('#e98aab'), .7); }
    oval(c, 0, 0, 1.8, 1.8, T.ink('#e0527f'));
});
const goldbell = (c, x, y, r, turn, T) => pin(c, x, y, r, turn, () => {     // 개나리
    for (let i = 0; i < 4; i++) { c.rotate(TAU / 4); fill(c, 'M0 0C-5 -3 -4.6 -10 0 -12C4.6 -10 5 -3 0 0Z', T.ink(i & 1 ? '#ffe14a' : '#ffd21f')); }
    oval(c, 0, 0, 1.9, 1.9, T.ink('#e39a00'));
});
const trumpet = (c, x, y, r, turn, T) => pin(c, x, y, r, turn, () => {     // 능소화
    for (let i = 0; i < 5; i++) { c.rotate(TAU / 5); oval(c, 0, -5.6, 4.9, 5.4, T.ink(i & 1 ? '#ff9345' : '#ff8130')); }
    oval(c, 0, 0, 4.6, 4.6, T.ink('#e04a1c')); oval(c, .6, .8, 2.6, 2.6, T.ink('#ffce5c'));
});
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
