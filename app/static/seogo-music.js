// 서고의 밤: 배경음악. 소리 파일 없이 악기 한 음씩을 계산해 만들어 두고(처음 한 번), 아래에 적은 곡을 그때그때 연주함
// - 스테이지마다 곡이 하나씩, 보스가 나오면 그 스테이지의 조로 옮긴 보스 곡. 시간이 갈수록 악기가 늘어남 (part 0~2)
// - 조각 줍는 소리와 다른 효과음도 같은 조로 나게 음 자리를 알려 줌 (scale, shift)
// 악보: 가락은 '음이름+높이.길이'(길이는 8분음표 수, 없으면 1, - 는 쉼), 화음은 마디마다 하나(또는 둘), 장단은 16분음표마다 세기 1~9
'use strict';

const MUSIC = (() => {
const TAU2 = Math.PI * 2, SR = 32000;
const NOTE = { c: 0, d: 2, e: 4, f: 5, g: 7, a: 9, b: 11 };
const hz = m => 440 * 2 ** ((m - 69) / 12);

/* ───────── 악기: 한 음을 계산해 만듦 ───────── */
/* 줄어드는 배음을 더함. list [[몇 배 높이, 세기, 줄어드는 시간(초)], …] */
function ring(m, sec, list, soft = .002, sr = SR) {
    const n = sec * sr | 0, out = new Float32Array(n), f = hz(m);
    for (const [k, a, d] of list) {
        const w = TAU2 * f * k / sr;
        if (w > 2.9) continue;
        const r = Math.exp(-1 / (d * sr)), c = 2 * r * Math.cos(w), rr = r * r;
        let y1 = 0, y2 = -a * Math.sin(w) / r;     // 사인에서 시작
        for (let i = 0, end = Math.min(n, d * sr * 11 | 0); i < end; i++) { const y = c * y1 - rr * y2; out[i] += y; y2 = y1; y1 = y; }     // 들리지 않을 만큼 작아지면 그만
    }
    return shape(out, soft, .03, sr);
}
/* 처음과 끝이 튀지 않게 */
function shape(o, attack, release, sr = SR) {
    const a = Math.max(1, attack * sr | 0), z = Math.max(1, release * sr | 0), n = o.length;
    for (let i = 0; i < a && i < n; i++) o[i] *= .5 - .5 * Math.cos(Math.PI * i / a);
    for (let i = 0; i < z && i < n; i++) o[n - 1 - i] *= i / z;
    return o;
}
/* 가장 큰 곳을 1로 */
function full(o) { let m = 1e-9; for (const v of o) m = Math.max(m, Math.abs(v)); for (let i = 0; i < o.length; i++) o[i] /= m; return o; }
const lerp = (a, b, t) => a + (b - a) * t;
/* 뜯는 줄: p 뜯는 자리, d 줄어드는 시간, b 높은 배음이 먼저 잦아드는 정도, stiff 줄이 뻣뻣한 정도 */
function string(m, sec, p, d, b, stiff = 0, most = 26) {
    const list = [];
    for (let n = 1; n <= most; n++) list.push([n * Math.sqrt(1 + stiff * n * n), Math.sin(Math.PI * n * p) / n, d / (1 + b * (n - 1) * (1 + n * .12))]);
    return ring(m, sec, list, .0012);
}
/* 이어지는 소리: 한 바퀴의 모양을 둘(어두운 것, 밝은 것) 그려 두고 읽음. rise 부풀어 오르는 시간, late 밝아지는 시간, 떨림(깊이는 센트), 숨소리 */
const CYCLE = 1024;
function cycle(amps, f, seed) {
    const o = new Float32Array(CYCLE + 1);
    amps.forEach((a, j) => { if (f * (j + 1) < SR * .45) for (let i = 0; i <= CYCLE; i++) o[i] += a * Math.sin(TAU2 * i / CYCLE * (j + 1) + seed * j); });
    return o;
}
function sing(m, sec, amps, { rise = .05, late = 0, vib = 0, rate = 5.2, wait = .3, breath = 0, bend = 0, detune = 0, seed = 0 } = {}) {
    const n = sec * SR | 0, out = new Float32Array(n), f = hz(m + detune / 100), dark = cycle(amps.map((a, j) => a / (1 + j * j * .5)), f, seed), lit = cycle(amps, f, seed);
    let at = seed * 131 % CYCLE, b1 = 0, b2 = 0, speed = 0, loud = 0, bright = 0;
    const bw = 2 * Math.cos(TAU2 * f / SR) * .985, slow = rise + late * amps.length * .6;
    for (let i = 0; i < n; i++) {
        if (!(i & 15)) {     // 천천히 바뀌는 것은 열여섯 번에 한 번만 셈
            const t = i / SR, v = vib ? vib * Math.min(1, Math.max(0, (t - wait) / .5)) * Math.sin(TAU2 * rate * t + seed) : 0;
            speed = f * (1 + (v - bend * Math.exp(-t * 22)) * .000578) / SR * CYCLE;
            loud = 1 - Math.exp(-(t + .0005) / rise);
            bright = 1 - Math.exp(-t / slow);
        }
        at += speed;
        if (at >= CYCLE) at -= CYCLE;
        const k = at | 0, u = at - k, a = dark[k] + (dark[k + 1] - dark[k]) * u, b = lit[k] + (lit[k + 1] - lit[k]) * u;
        let s = (a + (b - a) * bright) * loud;
        if (breath) { const y = (Math.random() * 2 - 1) * .12 + bw * b1 - .9702 * b2; b2 = b1; b1 = y; s += y * breath * (.4 + 1.6 * Math.exp(-i / SR * 14)); }
        out[i] = s;
    }
    return shape(out, .004, .12);
}
/* 북: 높이가 뚝 떨어지는 사인과 두드리는 잡음 */
function drum(from, to, drop, d, slap = 0, tone = 0, sr = 44100) {
    const n = d * 5 * sr | 0, out = new Float32Array(n);
    let ph = 0, lp = 0;
    for (let i = 0; i < n; i++) {
        const t = i / sr;
        ph += TAU2 * (to + (from - to) * Math.exp(-t / drop)) / sr;
        lp += ((Math.random() * 2 - 1) - lp) * .35;
        out[i] = Math.sin(ph) * Math.exp(-t / d) + slap * lp * Math.exp(-t / .012) + tone * Math.sin(ph * 1.59) * Math.exp(-t / (d * .5));
    }
    return shape(out, .0008, .02, sr);
}
/* 잡음: 높은 소리만 남기고(hp) 줄어듦. grain은 자글거림 */
function dust(d, hp, soft = .001, lpf = 1, sr = 44100) {
    const n = d * 6 * sr | 0, out = new Float32Array(n);
    let x1 = 0, y = 0, z = 0;
    for (let i = 0; i < n; i++) { const x = Math.random() * 2 - 1; y = hp * (y + x - x1); x1 = x; z += (y - z) * lpf; out[i] = z * Math.exp(-i / sr / d); }
    return shape(out, soft, .01, sr);
}
const mix = (...list) => { const out = new Float32Array(Math.max(...list.map(l => l[0].length))); for (const [o, v] of list) for (let i = 0; i < o.length; i++) out[i] += o[i] * v; return out; };
const saw = (n, tilt) => Array.from({ length: n }, (_, i) => 1 / (i + 1) / (1 + ((i + 1) / tilt) ** 2));

/* 이름: { at 만들어 둘 음들, make(음) → 소리(양쪽이 다르면 둘), v 세기, pan 자리, wet 울림, hold 이어지는 악기인지, tail 뗀 뒤 남는 시간 } */
const BAND = {
    celesta: { at: [65, 77, 89], v: .3, pan: .18, wet: .5, tail: .5, make: m => mix([ring(m, 2.4, [[1, 1, .62], [2.01, .16, .4], [4.02, .3, .16], [6.8, .1, .05], [9.4, .07, .025]], .001), 1], [ring(m + 24, .1, [[2.7, .14, .012]], .0005), 1]) },
    harp: { at: [48, 60, 72, 84], v: .3, pan: -.28, wet: .4, tail: .5, make: m => string(m, 2.2, .31, .75 * 2 ** ((60 - m) / 26), .42) },
    gaya: { at: [55, 67, 79], v: .34, pan: -.12, wet: .35, tail: .35, make: m => bent(string(m, 1.9, .13, .52 * 2 ** ((60 - m) / 30), .2, .00006, 30), 26) },
    pizz: { at: [36, 48, 60, 72], v: .44, pan: -.08, wet: .26, tail: .2, make: m => mix([string(m, 1.1, .24, .2 * 2 ** ((60 - m) / 22), .62), 1], [drum(190, 120, .012, .02, .5, 0, SR), .24]) },
    pad: { at: [48, 60, 72], v: .15, pan: 0, wet: .55, hold: true, tail: .5, make: m => [0, 1].map(s => mix(...[-7, 1, 8].map((c, i) => [sing(m, 4.6, saw(12, 4.5), { rise: .34, vib: 7, rate: 4.7 + i * .5 + s * .3, wait: .1, detune: c * (s ? 1 : -1) + s, seed: 1 + i * 2.1 + s }), .4]))) },
    flute: { at: [67, 79], v: .28, pan: .1, wet: .5, hold: true, tail: .12, make: m => sing(m, 3.2, [1, .3, .13, .05, .02], { rise: .035, late: .02, vib: 15, breath: .16, bend: 40 }) },
    daegeum: { at: [67, 79], v: .27, pan: .1, wet: .55, hold: true, tail: .14, make: m => sing(m, 3.6, [1, .5, .34, .2, .12, .09, .05], { rise: .05, late: .012, vib: 34, rate: 4.6, wait: .34, breath: .32, bend: 110 }) },
    clar: { at: [58, 70, 82], v: .25, pan: .14, wet: .42, hold: true, tail: .1, make: m => sing(m, 3.2, [1, .05, .46, .06, .2, .05, .1, .03, .05], { rise: .03, late: .006, vib: 9, breath: .05, bend: 22 }) },
    horn: { at: [50, 62, 74], v: .27, pan: -.14, wet: .45, hold: true, tail: .14, make: m => sing(m, 3, saw(16, 5.5), { rise: .03, late: .011, vib: 8, wait: .5, bend: 30 }) },
    stac: { at: [38, 50, 62], v: .3, pan: -.2, wet: .25, tail: .08, make: m => { const o = mix([sing(m, .5, saw(22, 7), { rise: .006, detune: -5 }), .6], [sing(m, .5, saw(22, 7), { rise: .006, detune: 6, seed: 2 }), .6]); for (let i = 0; i < o.length; i++) o[i] *= Math.exp(-i / SR / .13); return o; } },
    kick: { v: .5, pan: 0, wet: .06, sr: 44100, make: () => drum(118, 47, .028, .1, .25) },
    buk: { v: .5, pan: -.1, wet: .34, sr: 44100, make: () => drum(138, 72, .035, .17, .9, .35) },
    rim: { v: .26, pan: .2, wet: .3, sr: 44100, make: () => mix([drum(420, 330, .01, .03, 1.1, .5), 1], [dust(.02, .93), .5]) },
    brush: { v: .2, pan: .08, wet: .22, sr: 44100, make: () => mix([dust(.055, .8, .004, .6), 1], [drum(210, 180, .02, .035, .2), .35]) },
    shaker: { v: .09, pan: .34, wet: .12, sr: 44100, make: () => dust(.024, .55, .009) },
    hat: { v: .07, pan: -.34, wet: .08, sr: 44100, make: () => dust(.016, .4, .0005) },
    tick: { v: .15, pan: .42, wet: .3, sr: 44100, make: () => ring(84, .16, [[1, 1, .016], [1.62, .6, .01], [2.71, .3, .006]], .0004, 44100) },
    sleigh: { v: .055, pan: -.4, wet: .3, sr: 44100, make: () => mix([ring(108, .4, [[1, 1, .05], [1.27, .8, .06], [1.53, .8, .045], [1.93, .5, .035]], .003, 44100), .5], [dust(.03, .4, .004), .5]) },
    clank: { v: .13, pan: .3, wet: .4, sr: 44100, make: () => ring(74, .6, [[1, .7, .07], [1.47, .8, .1], [2.09, .7, .06], [2.56, .6, .08], [3.93, .5, .035], [5.17, .35, .02]], .0005, 44100) },
    swell: { v: .12, pan: 0, wet: .4, sr: 44100, make: () => dust(.42, .5, .012, .8) },
};
/* 가야금처럼 뜯자마자 음이 살짝 높았다가 제자리로 (읽는 자리를 조금 빠르게 시작) */
function bent(o, cents) {
    const out = new Float32Array(o.length);
    let p = 0;
    for (let i = 0; i < out.length && p < o.length - 1; i++) { const k = p | 0; out[i] = lerp(o[k], o[k + 1], p - k); p += 1 + cents * .000578 * Math.exp(-i / SR / .05); }
    return out;
}

/* ───────── 악보 ───────── */
const SONGS = {
    /* 큰 서고: 살금살금 걷는 첼레스타와 줄 뜯는 소리, 똑딱이는 시계. 라단조 */
    lib: {
        bpm: 112, key: 2, minor: true, swing: .1,
        form: 'ABAC',
        A: { chords: 'Dm Dm/C Bb A7 Dm Gm A7 Dm', lead: ['celesta', 'clar'], tune: 'a4.2 d5 e5 f5.3 e5 | d5.2 a4.2 - a4 d5 e5 | f5.2 g5 f5 d5.3 f5 | e5.2 c#5.2 a4.3 - | a4.2 d5 e5 f5.3 g5 | a#5.2 a5 g5 d5.3 g5 | a5 g5 f5 e5 g5 f5 e5 c#5 | d5.4 -.4' },
        B: { chords: 'F C Gm Dm Bb F Em7b5 A7', lead: ['clar', 'flute'], tune: 'c5.3 a4 c5.2 f5.2 | e5.3 d5 c5.2 g4.2 | a#4.3 a4 a#4.2 d5.2 | a4.4 - d5 e5 f5 | g5.3 f5 d5.2 a#4.2 | f5.3 e5 c5.2 a4.2 | g5.2 f5 e5 d5.2 a#4.2 | a4.2 c#5.2 e5.2 g5.2' },
        C: { chords: 'Bb C Dm Dm Bb C F A7', lead: ['celesta', 'flute'], tune: 'd5 f5 d5 f5 g5.2 f5.2 | e5 g5 e5 g5 a5.2 g5.2 | f5.4 a5.2 d6.2 | a5.6 -.2 | d5 f5 d5 f5 a#5.2 a5.2 | g5.2 e5.2 c5.2 e5.2 | f5.2 a5.2 c6.2 a5.2 | g5 e5 c#5 e5 a4.4' },
        comp: 'pizz', bass: ['8.......6.......', '8.......6.....5.', '8.....5.6...4.5.'], chop: ['....5.......5...', '....5.......5.3.', '....6..3....6.3.'], run: 'harp',
        beat: { tick: ['4...2...3...2...', '4.2.3.2.4.2.3.2.', '4.2.3.2.4.2.3.2.'], kick: ['', '7.......6.......', '8.....5.7.......'], brush: ['', '....5.......5...', '....6..2....6..3'], shaker: ['', '..3...3...3...3.', '4.2.5.2.4.2.5.2.'], hat: ['', '', '3.231.323.231.32'] }, fill: '........4.4.5.67',
    },
    /* 눈 내린 안마당: 굿거리장단에 대금과 가야금. 솔 라 도 레 미 */
    yard: {
        bpm: 100, key: 0, wide: 24,
        form: 'ABAC',
        A: { chords: 'C Am F G C Am Dm C', lead: ['daegeum', 'gaya'], tune: 'g4.3 c5.2 d5 e5.4 d5.2 | c5.2 d5 c5.2 a4 a4.4 -.2 | a4.3 c5.2 d5 e5.3 g5.3 | d5.9 -.3 | e5.3 g5.2 a5 g5.4 e5.2 | d5.2 e5 d5.2 c5 a4.4 c5.2 | d5.3 e5.2 d5 c5.3 a4.3 | c5.9 -.3' },
        B: { chords: 'F C Dm Am F C Dm G', lead: ['gaya', 'daegeum'], tune: 'a5.2 g5 e5.2 g5 a5.3 c6.3 | g5.2 e5 d5.2 e5 g5.4 -.2 | a5.2 g5 e5.2 d5 e5.3 d5.3 | c5.2 d5 e5.2 d5 c5.3 a4.3 | c5.3 d5.2 e5 g5.3 a5.3 | g5.3 a5.2 g5 e5.4 d5.2 | d5.2 e5 g5.2 e5 d5.3 c5.3 | d5.9 -.3' },
        C: { chords: 'Am Am F C Am Dm G G', lead: ['daegeum', 'celesta'], tune: 'a5.6 g5.3 e5.3 | a5.4 c6.2 a5.6 | g5.3 e5.2 g5 a5.3 g5.3 | e5.9 -.3 | a5.3 g5.2 e5 d5.3 e5.3 | d5.3 c5.2 a4 d5.6 | e5.2 d5 e5.2 g5 a5.3 g5.3 | d5.9 -.3' },
        comp: 'gaya', bass: ['7...........5...........', '8.....4.....6.....4.....', '8.....5.....7.....5...4.'], chop: ['......4...4.......4...3.', '......5...4.......5...4.', '......5...4.......5...4.'], run: 'gaya',
        beat: { sleigh: ['5.....3.....4.....3.....', '5...2.4...2.5...2.4...2.', '5.2.2.4.2.2.5.2.2.4.2.2.'], buk: ['', '8.....6.....7.....6.....', '9.....7...3.8.....7...34'], rim: ['', '....5.....3.....5.....3.', '....6.....434...6.....43'], shaker: ['', '', '4.2.3.4.2.3.4.2.3.4.2.3.'] }, fill: '............5.4.5.6.7.89',
    },
    /* 지하 인쇄소: 톱니처럼 맞물리는 낮은 현과 쇳소리. 마단조 */
    press: {
        bpm: 118, key: 4, minor: true,
        form: 'ABAC',
        A: { chords: 'Em Em C D Em Em Am B7', lead: ['clar', 'celesta'], tune: 'e5.3 g5 f#5.2 e5.2 | b4.4 -.2 b4 d5 | e5.3 g5 b5.2 g5.2 | a5.3 f#5 d5.4 | e5.3 g5 f#5.2 e5.2 | b5.4 -.2 a5 b5 | c6.2 b5 a5 e5.2 a5.2 | b5.2 f#5.2 d#5.4' },
        B: { chords: 'C D Em Em Am Em F#m7b5 B7', lead: ['celesta', 'horn'], tune: 'g5 e5 c5 e5 g5.2 c6.2 | a5 f#5 d5 f#5 a5.2 d6.2 | b5.3 a5 g5.2 f#5.2 | e5.6 -.2 | c6 a5 e5 a5 c6.2 b5.2 | b5 g5 e5 g5 b5.4 | a5.2 g5 f#5 e5.2 c5.2 | b4.2 d#5.2 f#5.2 a5.2' },
        C: { chords: 'Em C G D Em C Am B7', lead: ['horn', 'clar'], tune: 'e4.4 b4.4 | g4.3 a4 g4.2 e4.2 | d5.4 b4.4 | a4.6 f#4.2 | e4.2 g4.2 b4.2 e5.2 | e5.3 d5 c5.2 g4.2 | a4.2 c5.2 e5.2 d5 c5 | b4.4 d#5.4' },
        comp: 'pizz', bass: ['8.....5.6.......', '8.....5.6...5...', '8..5..5.6..5..5.'], chop: ['....4.......4...', '....5.......5...', '....5.......5...'], drive: ['', '6.4.5.4.6.4.5.4.', '6.446.4.6.446.44'],
        beat: { clank: ['....5.......4...', '....6.......5..3', '....6.......6..4'], tick: ['3.3.4.3.3.3.4.3.', '3.3.4.3.3.3.4.3.', '3.3.4.3.3.3.4.3.'], kick: ['', '8.......7.......', '8.....6.7.6.....'], brush: ['', '....5.......5...', '....6.......6..3'], hat: ['', '..4...4...4...4.', '4.354.354.354.35'] }, fill: '........5.5.6677',
    },
    /* 옥상 천문대: 하프가 별처럼 오르내리고 플루트가 노래함. 나단조 */
    sky: {
        bpm: 104, key: 11, minor: true,
        form: 'ABAC',
        A: { chords: 'G A Bm F#m G A D F#m', lead: ['flute', 'celesta'], tune: 'f#5.3 d5 b4.2 d5.2 | e5.3 c#5 a4.4 | d5.3 f#5 b5.2 a5.2 | f#5.6 -.2 | g5.2 f#5 d5 b5.3 a5 | e5.2 a5.2 c#6.3 b5 | a5.4 f#5.2 d5.2 | e5.2 f#5 e5 c#5.4' },
        B: { chords: 'Em A D Bm G A Bm Bm', lead: ['celesta', 'flute'], tune: 'b5.2 g5 e5 g5.2 b5.2 | a5.3 c#6 e6.2 c#6.2 | d6.3 a5 f#5.2 a5.2 | b5.6 -.2 | b5 d6 b5 g5 d5.2 g5.2 | a5 c#6 a5 e5 c#5.2 e5.2 | f#5.3 e5 d5.2 c#5.2 | b4.6 -.2' },
        C: { chords: 'G D Em Bm G D A F#m', lead: ['flute', 'clar'], tune: 'b5.4 a5.2 g5.2 | f#5.4 a5.4 | g5.3 f#5 e5.2 b4.2 | d5.6 -.2 | d5.2 g5.2 b5.2 d6.2 | c#6.2 a5.2 f#5.4 | e5.3 f#5 a5.2 e5.2 | c#5.4 f#5.4' },
        comp: 'harp', bass: ['7...............', '8.......5.......', '8.....5.6.....5.'], chop: ['', '....3.......3...', '....4.......4...'], run: 'harp', glitter: true,
        beat: { kick: ['', '7.........5.....', '8.....4...6.....'], rim: ['', '........5.......', '....5.......5...'], shaker: ['', '3.2.4.2.3.2.4.2.', '4.324.324.324.32'], hat: ['', '', '..4...4...4...4.'], tick: ['2.......1.......', '', ''] }, fill: '............4.56',
    },
    /* 보스: 몰아치는 낮은 현과 큰북. 라단조로 적고 스테이지의 조로 옮김 */
    boss: {
        bpm: 138, key: 2, minor: true,
        form: 'AB',
        A: { chords: 'Dm Gm Bb A7 Dm Gm Eb A7', lead: ['horn', 'clar'], tune: 'd5.2 d#5 d5 a5.3 g#5 | g5.2 f5 e5 d5.4 | f5.2 g5 f5 d5.2 a#4.2 | c#5.2 e5.2 g5.3 a5 | d5.2 d#5 d5 a5.3 a#5 | a#5.2 a5 g5 d5.4 | d#5.2 g5.2 a#5.2 g5.2 | a5 g5 e5 c#5 e5.2 a4.2' },
        B: { chords: 'Gm Dm Eb Bb Gm A7 Dm A7', lead: ['clar', 'horn'], tune: 'g5 a#5 g5 d5 g5.2 a#5.2 | a5 f5 d5 f5 a5.4 | g5 a#5 g5 d#5 g5.2 a#5.2 | f5.2 d5.2 a#4.4 | d5.2 g5.2 a#5.3 a5 | g5.2 e5.2 c#5.2 e5.2 | f5 e5 d5 e5 f5 g5 a5 f5 | e5.2 c#5.2 a4.4' },
        comp: 'pizz', bass: ['8..6..6.8..6..6.'], chop: ['....6..4....6...'], drive: ['7.446.447.446.44'],
        beat: { buk: ['9.....6.8..6....'], kick: ['8...6...8...6...'], rim: ['....7.......7..4'], hat: ['5.355.355.355.35'], shaker: ['4.3.4.3.4.3.4.3.'] }, fill: '7..7..7.77778899',
    },
};
/* 화음 이름 → {root 낮은 음, notes 구성음(0~11)} */
const KIND = { '': [0, 4, 7], m: [0, 3, 7], 7: [0, 4, 7, 10], m7b5: [0, 3, 6, 10] };
function chord(name) {
    const [, r, sharp, kind, low, ls] = name.match(/^([A-G])([#b]?)(m7b5|m|7)?(?:\/([A-G])([#b]?))?$/), at = (l, s) => (NOTE[l.toLowerCase()] + (s === '#' ? 1 : s === 'b' ? 11 : 0)) % 12;
    const root = at(r, sharp);
    return { root: low ? at(low, ls) : root, fifth: (root + KIND[kind || ''][2]) % 12, notes: KIND[kind || ''].map(n => (root + n) % 12) };
}
/* 가락 → [{bar, at 16분음표 자리, m 음, len 16분음표 길이}] */
function melody(text, wide) {
    const out = [];
    text.split('|').forEach((bar, b) => {
        let at = 0;
        for (const w of bar.trim().split(/\s+/)) {
            const [name, len] = w.split('.'), n = (+len || 1) * 2, g = name.match(/^([a-g])(#?)(\d)$/);
            if (g) out.push({ bar: b, at, m: 12 * (+g[3] + 1) + NOTE[g[1]] + (g[2] ? 1 : 0), len: n });
            at += n;
        }
        if (at !== wide) throw new Error(`마디 길이가 다름: ${bar}`);
    });
    return out;
}
/* 가운데 음 c에 가장 가까운 자리로 펼침 */
const near2 = (pc, c) => { let m = c + ((pc - c) % 12 + 12) % 12; if (m - c > 6) m -= 12; return m; };

/* 곡을 16분음표마다 칠 것으로 펼침: [[{i 악기, m 음, v 세기, len 길이, lo·hi 나오는 part}, …], …] */
const written = {};
function write(name) {
    if (written[name]) return written[name];
    const S = SONGS[name], wide = S.wide || 16, steps = [], put = (at, e) => { (steps[at] = steps[at] || []).push(e); };
    const beats = (list, at, make) => list.forEach((p, part) => { for (let i = 0; i < p.length; i++) if (p[i] !== '.') put(at + i, { ...make(i), v: +p[i] / 9, lo: part, hi: list.length === 1 ? 2 : part }); });
    [...S.form].forEach((sec, s) => {
        const P = S[sec], from = s * 8 * wide, chords = P.chords.split(' ').map(chord), again = S.form.indexOf(sec) < s;
        chords.forEach((c, b) => {
            const at = from + b * wide, tones = c.notes.map(n => near2(n, 62)).sort((x, y) => x - y), low = near2(c.root, 41), five = near2(c.fifth, 43);
            for (const m of tones.slice(0, 3)) put(at, { i: 'pad', m: S.drive ? m - 12 : m, v: .62, len: wide, lo: 0, hi: 2 });
            beats(S.bass, at, i => ({ i: 'pizz', m: i === 0 || i > wide - 5 ? low : i >= wide / 2 ? five : low, len: 5 }));
            if (S.bass.length === 1) put(at, { i: 'stac', m: low, v: .9, len: 3, lo: 0, hi: 2 });
            beats(S.chop, at, () => ({ i: S.comp, chord: tones.slice(-3), len: 3 }));
            if (S.drive) beats(S.drive, at, i => ({ i: 'stac', m: [low, low, low + 12, low, low, five, low, low][i / 2 & 7] + (S.drive.length === 1 ? 0 : 12), len: 2 }));
            if (S.run) {     // 오르내리는 화음: 노래가 다시 나올 때와 뒤로 갈수록 촘촘하게
                const up = [...tones, tones[0] + 12, tones[1] + 12, tones[2] + 12].slice(0, 6), way = wide === 24 ? [0, 1, 2, 3, 4, 5, 4, 3, 2, 3, 2, 1] : [0, 1, 2, 3, 4, 3, 2, 1];
                for (let i = 0; i < wide; i += 2) put(at + i, { i: S.run, m: up[way[(i / 2) % way.length] % up.length], v: i % (wide / 4) ? .34 : .46, len: 4, lo: S.glitter ? 0 : again || sec === 'C' ? 0 : 1, hi: S.glitter ? 1 : 2 });
                if (S.glitter) for (let i = 0; i < wide; i++) put(at + i, { i: S.run, m: up[way[i % way.length] % up.length] + (i & 8 ? 12 : 0), v: i % 4 ? .28 : .42, len: 4, lo: 2, hi: 2 });
            }
            for (const [k, list] of Object.entries(S.beat)) if (!(b === 7 && k === 'buk')) beats(list, at, () => ({ i: k }));
            if (b === 7) for (let i = 0; i < wide; i++) if (S.fill[i] !== '.') put(at + i, { i: 'buk', v: +S.fill[i] / 10, lo: S.bass.length === 1 ? 0 : 1, hi: 2 });
        });
        put(from, { i: 'swell', v: .8, lo: S.bass.length === 1 ? 0 : 1, hi: 2 });
        for (const n of melody(P.tune, wide)) {
            const at = from + n.bar * wide + n.at, [one, two] = P.lead, strong = n.at % (wide / 2) === 0;
            put(at, { i: one, m: n.m, v: strong ? 1 : .84, len: n.len, lead: true, lo: 0, hi: 2 });
            put(at, { i: two, m: n.m - (BAND[two].hold ? 12 : 0), v: again || sec === 'C' ? .6 : .46, len: n.len, lo: again ? 0 : 1, hi: 2 });      // 한 옥타브 아래에서 받쳐 줌
        }
    });
    for (let i = 0, all = S.form.length * 8 * wide; i < all; i++) steps[i] = steps[i] || [];
    return written[name] = { steps, wide, gap: 60 / S.bpm / (wide === 24 ? 6 : 4), swing: S.swing || 0 };
}

/* ───────── 연주 ───────── */
let ac = null, bus = null, tone = null, strips = {}, bank = {}, list = [], helper = null, wait = 0;
/* 악기마다 세기·자리·울림을 맡는 줄. light 느린 기기에서는 울림을 뺌. path 이 파일의 주소: 주면 악기 소리를 뒤쪽 일꾼이 만듦 */
function open(ctx, out, light = false, path = '') {
    ac = ctx;
    strips = {};
    bus = ac.createGain();
    bus.gain.value = 0;
    tone = ac.createBiquadFilter();
    tone.type = 'lowpass';
    tone.frequency.value = 17000;
    bus.connect(tone).connect(out);
    let room = null;
    if (!light) {     // 책이 많은 방의 울림: 높은 소리가 먼저 잦아드는 잡음
        const sr = ac.sampleRate, n = sr * 1.7 | 0, ir = ac.createBuffer(2, n, sr);
        for (let c = 0; c < 2; c++) {
            const d = ir.getChannelData(c);
            let lp = 0;
            for (let i = sr * .014 | 0; i < n; i++) { const t = i / n; lp += ((Math.random() * 2 - 1) - lp) * (.62 - .5 * t); d[i] = lp * Math.exp(-t * 6.4) * (1 - t); }
        }
        room = ac.createConvolver();
        room.buffer = ir;
        room.connect(bus);
    }
    for (const k in BAND) {
        const B = BAND[k], g = ac.createGain(), p = ac.createStereoPanner ? ac.createStereoPanner() : null;
        g.gain.value = B.v;
        if (p) { p.pan.value = B.pan; g.connect(p).connect(bus); } else g.connect(bus);
        if (room) { const s = ac.createGain(); s.gain.value = B.wet * .8; (p || g).connect(s).connect(room); }
        strips[k] = g;
    }
    if (wait || Object.keys(bank).length) return;
    list = Object.keys(BAND).flatMap(k => (BAND[k].at || [0]).map(m => [k, m]));
    wait = list.length;
    if (!path) return;
    const alone = () => { helper = null; };     // 일꾼을 못 쓰는 곳에서는 여기서 하나씩
    try {
        helper = new Worker(path);
        helper.onerror = alone;
        helper.onmessage = ({ data: [k, m, sides] }) => { list = list.filter(x => x[0] !== k || x[1] !== m); keep(k, m, sides); if (!wait) { helper.terminate(); helper = null; } };
        helper.postMessage(list);
    } catch (e) { alone(); }
}
const made = (k, m) => { const got = BAND[k].make(m); return (Array.isArray(got) ? got : [got]).map(full); };
function keep(k, m, sides) {
    const b = ac.createBuffer(sides.length, sides[0].length, BAND[k].sr || SR);
    sides.forEach((s, i) => b.copyToChannel(s, i));
    (bank[k] = bank[k] || []).push([m, b]);
    wait--;
}
/* 악기 소리를 하나씩 만듦 (한꺼번에 하면 화면이 멈칫하므로 장면마다 하나). 다 됐으면 true */
function tune() {
    if (wait && !helper && list.length) { const [k, m] = list.shift(); keep(k, m, made(k, m)); }
    return !wait;
}
function hit(k, m, v, t, sec) {
    const B = BAND[k], s = ac.createBufferSource(), g = ac.createGain();
    let best = bank[k][0];
    for (const b of bank[k]) if (Math.abs(b[0] - m) < Math.abs(best[0] - m)) best = b;
    s.buffer = best[1];
    if (B.at) s.playbackRate.value = 2 ** ((m - best[0]) / 12);
    g.gain.setValueAtTime(v, t);
    s.connect(g).connect(strips[k]);
    s.start(t);
    if (B.at) { const end = t + sec; g.gain.setTargetAtTime(0, end, B.tail / 3); s.stop(end + B.tail * 1.6); }
}
/* 한 자리에서 칠 것을 모두 침 */
function strike(W, i, part, up, t) {
    if (W.swing && i & 1) t += W.gap * W.swing * 2;
    for (const e of W.steps[i]) {
        if (part < e.lo || part > e.hi) continue;
        const v = e.v * (.94 + Math.random() * .12), at = t + (e.lead ? 0 : Math.random() * .006), sec = (e.len || 1) * W.gap;
        if (e.chord) e.chord.forEach((m, n) => hit(e.i, m + up, v * .5, at + n * .008, sec));
        else hit(e.i, (e.m || 0) + (BAND[e.i].at ? up : 0), v, at, BAND[e.i].hold ? sec * (e.i === 'pad' ? 1.04 : .94) : sec);
    }
}
/* 보스 곡을 스테이지의 조로 옮길 반음 수 (가장 가까운 쪽으로). 다장조 스테이지는 나란한 가단조로 */
const tonic = stage => SONGS[stage].minor ? SONGS[stage].key : (SONGS[stage].key + 9) % 12;
const shift = stage => { const d = ((tonic(stage) - 2) % 12 + 12) % 12; return d > 6 ? d - 12 : d; };
let song = '', step = 0, due = 0, stageOn = '', part = 0;
/* 장면마다 부름. want {stage, boss 보스가 있는지, part 0~2, hush 카드를 고르는 중이라 작고 먹먹하게} */
function play(want) {
    if (!ac || ac.state !== 'running' || !tune()) return;
    const now = ac.currentTime, name = want.boss ? 'boss' : want.stage;
    if (!song || due < now - .3) {      // 처음이거나 쉬었다가 다시: 하던 마디의 처음부터
        if (!song || stageOn !== want.stage) { song = name; step = 0; part = want.part; }
        step -= step % write(song).wide;
        due = now + .08;
    }
    stageOn = want.stage;
    bus.gain.setTargetAtTime(want.hush ? .5 : 1, now, .12);
    tone.frequency.setTargetAtTime(want.hush ? 900 : 17000, now, .1);
    while (due < now + .22) {
        let W = write(song);
        if (step % W.wide === 0) {      // 마디가 바뀔 때만 곡과 악기 수를 바꿈
            if (song !== name) { song = name; step = 0; W = write(song); }
            part = want.part;
        }
        strike(W, step, part, song === 'boss' ? shift(want.stage) : 0, due);
        due += W.gap;
        step = (step + 1) % W.steps.length;
    }
}
/* 멈춤·판이 끝남: 곧 잦아듦 */
function rest() { if (bus && due > 0) { bus.gain.setTargetAtTime(0, ac.currentTime, .09); due = 0; } }
/* 새 판: 처음부터 */
function begin() { song = ''; step = 0; due = 0; }
/* 시험과 시안: 정해진 만큼 한꺼번에 적어 둠 */
function record(ctx, out, name, howMany, bars, up = 0) {
    open(ctx, out);
    while (!tune());
    bus.gain.value = 1;
    const W = write(name);
    for (let i = 0; i < bars * W.wide; i++) strike(W, i % W.steps.length, howMany, up, .05 + i * W.gap);
    return .05 + bars * W.wide * W.gap;
}
/* 경험치가 찰수록 오르는 음 자리 (낮은 것부터). 단조는 라 레 미 파 솔 라 …, 안마당은 라 도 레 미 솔 …을 그 조로 옮김 */
function scale(stage) {
    const minor = SONGS[stage].minor, notes = minor ? [0, 2, 3, 5, 7] : [0, 3, 5, 7, 10], root = 74 + (minor ? shift(stage) : -5), out = minor ? [root - 5] : [];
    for (let o = 0; out.length < 12; o += 12) for (const n of notes) if (out.length < 12) out.push(root + o + n);
    return out;
}
/* 뒤쪽 일꾼으로 불렸을 때: 받은 차례대로 만들어 보냄 */
if (typeof document === 'undefined') onmessage = ({ data }) => { for (const [k, m] of data) { const sides = made(k, m); postMessage([k, m, sides], sides.map(s => s.buffer)); } };
return { open, tune, play, rest, begin, record, scale, shift, SONGS, write };
})();
