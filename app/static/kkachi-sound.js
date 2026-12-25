// 까치네 과일청: 소리. 소리 파일 없이 효과음과 악기 한 음씩을 계산해 만들어 두고(화면을 열 때 뒤쪽 일꾼이), 놀이 중에는 틀기만 함
// - 효과음: 과일은 크기마다 몸통 소리, 병에 닿으면 유리 소리, 합쳐지면 물방울이 터지는 소리와 유리병 음. 과일이 있는 쪽에서 들림
// - 배경 음악: 한 곡을 철마다 다른 악기로. 큰 과일이 나올수록 악기가 늘어남 (part 0~2)
// - 소리를 실시간으로 많이 섞으면 느린 기기에서 게임이 멈칫하므로, 울림은 미리 입히고 음악은 일꾼이 한 마디씩 통째로 섞어 보냄
// - 합칠 때 나는 음은 그때 흐르는 화음에서 시작해 이어질수록 한 음씩 올라감
// 악보: 가락은 '음이름+높이.길이'(길이는 8분음표 수, 없으면 1, - 는 쉼), 화음은 마디마다 하나(+로 이으면 반 마디씩), 장단은 16분음표마다 세기 1~9
'use strict';

const SOUND = (() => {
const TAU2 = Math.PI * 2, SR = 32000, FINE = 44100;     // 악기, 효과음의 1초 표본 수
const NOTE = { c: 0, d: 2, e: 4, f: 5, g: 7, a: 9, b: 11 };
const hz = m => 440 * 2 ** ((m - 69) / 12);
let seed = 1;                // 늘 같은 소리가 나게 난수도 씨앗을 둠
const luck = () => { seed = Math.imul(seed, 1664525) + 1013904223 | 0; return (seed >>> 0) / 4294967296; };
const spread = (a, b) => a + (b - a) * luck();

/* ───────── 소리 만들기 ───────── */
const blank = (sec, sr = FINE) => new Float32Array(sec * sr | 0);
/* src를 out의 at초 자리에 v만큼 더함 */
function lay(out, src, v = 1, at = 0, sr = FINE) { const s = at * sr | 0; for (let i = 0, n = Math.min(src.length, out.length - s); i < n; i++) out[s + i] += src[i] * v; return out; }
const both = (...list) => { const out = new Float32Array(Math.max(...list.map(l => l[0].length))); for (const [o, v] of list) lay(out, o, v); return out; };
/* 처음과 끝이 튀지 않게 */
function shape(o, attack, release, sr = SR) {
    const a = Math.max(1, attack * sr | 0), z = Math.max(1, release * sr | 0), n = o.length;
    for (let i = 0; i < a && i < n; i++) o[i] *= .5 - .5 * Math.cos(Math.PI * i / a);
    for (let i = 0; i < z && i < n; i++) o[n - 1 - i] *= i / z;
    return o;
}
/* 두드린 물건: 저마다 줄어드는 울림을 더함. list [[몇 배 높이, 세기, 줄어드는 시간(초)], …] */
function ring(f, sec, list, soft = .002, sr = SR) {
    const n = sec * sr | 0, out = new Float32Array(n);
    for (const [k, a, d] of list) {
        const w = TAU2 * f * k / sr;
        if (w > 2.9) continue;
        const r = Math.exp(-1 / (d * sr)), c = 2 * r * Math.cos(w), rr = r * r;
        let y1 = 0, y2 = -a * Math.sin(w) / r;
        for (let i = 0, end = Math.min(n, d * sr * 11 | 0); i < end; i++) { const y = c * y1 - rr * y2; out[i] += y; y2 = y1; y1 = y; }
    }
    return shape(out, soft, .02, sr);
}
/* 물방울: 높이가 from에서 to로 미끄러지며 빨리 잦아듦 */
function bubble(from, to, slide, d, sr = FINE) {
    const n = d * 7 * sr | 0, out = new Float32Array(n);
    let ph = 0;
    for (let i = 0; i < n; i++) { const t = i / sr; ph += TAU2 * (to + (from - to) * Math.exp(-t / slide)) / sr; out[i] = Math.sin(ph) * Math.exp(-t / d); }
    return shape(out, .0015, .01, sr);
}
/* 잘게 터지는 물방울 여럿: 촉촉한 느낌 */
function fizz(sec, many, low, high, sr = FINE) {
    const out = blank(sec + .08, sr);
    for (let i = 0; i < many; i++) { const f = low * (high / low) ** luck(), at = sec * luck() ** 1.5; lay(out, bubble(f, f * spread(1.3, 2), .012, spread(.0035, .010), sr), spread(.3, 1) * (1 - at / sec * .6), at, sr); }
    return out;
}
/* 바람·물결: 잡음에서 freq(t) 둘레만 남김. loud(t)는 세기 */
function breeze(sec, freq, q, loud, sr = FINE) {
    const n = sec * sr | 0, out = new Float32Array(n);
    let low = 0, band = 0, g = 0;
    for (let i = 0; i < n; i++) {
        const t = i / sr;
        if (!(i & 15)) g = Math.tan(Math.PI * Math.min(.45, freq(t) / sr));
        const k = 1 / q, a = 1 / (1 + g * (g + k)), v = (luck() * 2 - 1) - low, b = a * (band + g * v), l = low + g * b;     // 상태 변수 거르개
        band = 2 * b - band;
        low = 2 * l - low;
        out[i] = b * k * loud(t) * 2;
    }
    return shape(out, .001, .01, sr);
}
/* 부풀었다 잦아드는 세기 */
const puff = (rise, d) => t => (1 - Math.exp(-t / rise)) * Math.exp(-t / d);
/* 북: 높이가 뚝 떨어지는 소리와 두드리는 잡음 */
function drum(from, to, drop, d, slap = 0, over = 0, sr = FINE) {
    const n = d * 6 * sr | 0, out = new Float32Array(n);
    let ph = 0, lp = 0;
    for (let i = 0; i < n; i++) {
        const t = i / sr;
        ph += TAU2 * (to + (from - to) * Math.exp(-t / drop)) / sr;
        lp += ((luck() * 2 - 1) - lp) * .35;
        out[i] = Math.sin(ph) * Math.exp(-t / d) + slap * lp * Math.exp(-t / .01) + over * Math.sin(ph * 1.59) * Math.exp(-t / (d * .5));
    }
    return shape(out, .0008, .02, sr);
}
/* 높은 잡음: 셰이커·솔 */
function dust(d, hp, soft = .001, lpf = 1, sr = FINE) {
    const n = d * 6 * sr | 0, out = new Float32Array(n);
    let x1 = 0, y = 0, z = 0;
    for (let i = 0; i < n; i++) { const x = luck() * 2 - 1; y = hp * (y + x - x1); x1 = x; z += (y - z) * lpf; out[i] = z * Math.exp(-i / sr / d); }
    return shape(out, soft, .01, sr);
}
/* 뜯는 줄: p 뜯는 자리, d 줄어드는 시간, b 높은 배음이 먼저 잦아드는 정도, stiff 줄이 뻣뻣한 정도 */
function string(m, sec, p, d, b, stiff = 0, most = 24) {
    const list = [];
    for (let n = 1; n <= most; n++) list.push([n * Math.sqrt(1 + stiff * n * n), Math.sin(Math.PI * n * p) / n, d / (1 + b * (n - 1) * (1 + n * .12))]);
    return ring(hz(m), sec, list, .0012);
}
/* 부는 소리·켜는 소리: 한 바퀴의 모양을 둘(어두운 것, 밝은 것) 그려 두고 읽음. rise 부풀어 오르는 시간, late 밝아지는 시간, vib 떨림(센트), breath 숨소리, bend 아래에서 끌어올리는 정도(센트) */
const CYCLE = 1024;
function cycle(amps, f, turn) {
    const o = new Float32Array(CYCLE + 1);
    amps.forEach((a, j) => { if (f * (j + 1) < SR * .45) for (let i = 0; i <= CYCLE; i++) o[i] += a * Math.sin(TAU2 * i / CYCLE * (j + 1) + turn * j); });
    return o;
}
function sing(m, sec, amps, { rise = .05, late = 0, vib = 0, rate = 5.2, wait = .3, breath = 0, bend = 0, detune = 0, turn = 0 } = {}) {
    const n = sec * SR | 0, out = new Float32Array(n), f = hz(m + detune / 100), dark = cycle(amps.map((a, j) => a / (1 + j * j * .5)), f, turn), lit = cycle(amps, f, turn);
    let at = turn * 131 % CYCLE, b1 = 0, b2 = 0, speed = 0, loud = 0, bright = 0;
    const bw = 2 * Math.cos(TAU2 * f / SR) * .985, slow = rise + late * amps.length * .6;
    for (let i = 0; i < n; i++) {
        if (!(i & 15)) {
            const t = i / SR, v = vib ? vib * Math.min(1, Math.max(0, (t - wait) / .5)) * Math.sin(TAU2 * rate * t + turn) : 0;
            speed = f * (1 + (v - bend * Math.exp(-t * 22)) * .000578) / SR * CYCLE;
            loud = 1 - Math.exp(-(t + .0005) / rise);
            bright = 1 - Math.exp(-t / slow);
        }
        at += speed;
        if (at >= CYCLE) at -= CYCLE;
        const k = at | 0, u = at - k, a = dark[k] + (dark[k + 1] - dark[k]) * u, b = lit[k] + (lit[k + 1] - lit[k]) * u;
        let s = (a + (b - a) * bright) * loud;
        if (breath) { const y = (luck() * 2 - 1) * .12 + bw * b1 - .9702 * b2; b2 = b1; b1 = y; s += y * breath * (.4 + 1.6 * Math.exp(-i / SR * 14)); }
        out[i] = s;
    }
    return shape(out, .004, .12);
}
const saw = (n, tilt) => Array.from({ length: n }, (_, i) => 1 / (i + 1) / (1 + ((i + 1) / tilt) ** 2));
/* 가야금처럼 뜯자마자 음이 살짝 높았다가 제자리로 */
function bent(o, cents) {
    const out = new Float32Array(o.length);
    let p = 0;
    for (let i = 0; i < out.length && p < o.length - 1; i++) { const k = p | 0; out[i] = o[k] + (o[k + 1] - o[k]) * (p - k); p += 1 + cents * .000578 * Math.exp(-i / SR / .05); }
    return out;
}
const tap = (f, d, v) => [ring(f, d * 9, [[1, 1, d], [1.62, .6, d * .7], [2.71, .35, d * .4]], .0004), v];     // 채가 닿는 소리

/* ───────── 악기 ───────── */
/* { at 만들어 둘 음들, make(음) → 소리(양쪽이 다르면 둘), v 세기, pan 자리, wet 울림, hold 이어지는 악기인지, tail 뗀 뒤 남는 시간, up 옥타브 옮김 } */
const BAND = {
    /* 합칠 때 나는 유리병 음 */
    jar: { at: [67, 74, 81, 88, 95], v: .4, pan: 0, wet: .42, tail: 1, make: m => both([ring(hz(m), 2.2, [[1, 1, .46], [1.003, .14, .5], [2.01, .13, .24], [2.76, .2, .15], [5.4, .1, .05], [8.93, .05, .018]], .0012), 1], tap(2100, .004, .22)) },
    /* 철마다 가락을 맡는 뜯고 두드리는 악기 */
    kal: { at: [60, 67, 74, 81], v: .34, pan: -.08, wet: .34, tail: .7, make: m => both([ring(hz(m), 2, [[1, 1, .52 * 2 ** ((67 - m) / 40)], [2.002, .1, .3], [3.01, .07, .2], [5.43, .26, .09], [8.6, .12, .035]], .0014), 1], tap(1250, .008, .32)) },
    mar: { at: [60, 67, 74, 81], v: .36, pan: -.08, wet: .32, tail: .6, make: m => both([ring(hz(m), 1.5, [[1, 1, .3 * 2 ** ((67 - m) / 30)], [3.98, .4, .1], [9.6, .18, .03]], .0012), 1], tap(900, .007, .34)) },
    gaya: { at: [55, 62, 69, 76, 83], v: .4, pan: -.1, wet: .34, tail: .4, make: m => bent(string(m, 1.9, .13, .55 * 2 ** ((60 - m) / 30), .2, .00006, 30), 24) },
    cel: { at: [60, 67, 74, 81], v: .3, pan: -.08, wet: .42, tail: .6, make: m => both([ring(hz(m), 2.2, [[1, 1, .6], [2.01, .16, .38], [4.02, .36, .2], [6.8, .14, .07], [9.4, .09, .035]], .0012), 1], tap(1500, .005, .14)) },
    /* 철마다 이어 부르는 악기 */
    flute: { at: [65, 72, 79, 86], v: .2, pan: .16, wet: .46, hold: true, tail: .12, make: m => sing(m, 2.6, [1, .28, .12, .045, .02], { rise: .04, late: .02, vib: 13, breath: .13, bend: 34 }) },
    whis: { at: [77, 84, 91], v: .17, pan: .16, wet: .5, hold: true, tail: .1, up: 12, make: m => sing(m, 2.6, [1, .035, .012], { rise: .035, vib: 20, rate: 5.6, wait: .22, breath: .16, bend: 90 }) },
    dae: { at: [65, 72, 79, 86], v: .19, pan: .16, wet: .5, hold: true, tail: .14, make: m => sing(m, 2.6, [1, .48, .3, .17, .1, .07, .04], { rise: .05, late: .012, vib: 30, rate: 4.7, wait: .34, breath: .26, bend: 95 }) },
    clar: { at: [55, 62, 69, 76, 83], v: .18, pan: .16, wet: .4, hold: true, tail: .1, make: m => sing(m, 2.6, [1, .05, .44, .06, .19, .05, .09, .03, .04], { rise: .035, late: .007, vib: 8, breath: .05, bend: 20 }) },
    /* 받쳐 주는 악기 */
    nylon: { at: [48, 55, 62, 69, 76], v: .3, pan: -.34, wet: .24, tail: .22, make: m => both([string(m, 1.8, .17, .5 * 2 ** ((60 - m) / 26), .3, .00002), 1], tap(210, .012, .16)) },
    uke: { at: [60, 67, 74], v: .3, pan: -.34, wet: .22, tail: .16, make: m => both([string(m, 1.1, .2, .27 * 2 ** ((67 - m) / 28), .3, .00003), 1], tap(380, .008, .2)) },
    bass: { at: [33, 40, 47, 54], v: .46, pan: 0, wet: .1, tail: .16, make: m => both([string(m, 1.4, .2, .42 * 2 ** ((42 - m) / 26), .4, 0, 14), 1], [drum(150, 90, .012, .025, .3, 0, SR), .22]) },
    pad: { at: [53, 60, 67], v: .1, pan: 0, wet: .5, hold: true, tail: .5, make: m => [0, 1].map(s => both(...[-7, 1, 8].map((c, i) => [sing(m, 3.4, saw(10, 3.6), { rise: .36, vib: 6, rate: 4.6 + i * .5 + s * .3, wait: .1, detune: c * (s ? 1 : -1) + s, turn: 1 + i * 2.1 + s }), .4]))) },
    harp: { at: [60, 72, 84], v: .3, pan: .2, wet: .5, tail: .8, make: m => string(m, 2.2, .31, .72 * 2 ** ((60 - m) / 26), .42) },
    /* 장단 */
    kick: { v: .4, pan: 0, wet: .05, sr: FINE, make: () => drum(112, 52, .026, .085, .16) },
    brush: { v: .22, pan: .1, wet: .2, sr: FINE, make: () => both([dust(.05, .8, .004, .55), 1], [drum(205, 180, .02, .032, .15), .32]) },
    shaker: { v: .13, pan: .36, wet: .12, sr: FINE, make: () => dust(.024, .55, .009) },
    wood: { v: .1, pan: -.3, wet: .3, sr: FINE, make: () => ring(860, .3, [[1, 1, .022], [2.55, .3, .01], [4.9, .12, .005]], .0005, FINE) },
    tri: { v: .07, pan: .4, wet: .4, sr: FINE, make: () => ring(2480, 1.2, [[1, .7, .22], [1.62, .8, .26], [2.41, .55, .16], [3.3, .3, .1]], .0008, FINE) },
    conga: { v: .22, pan: -.24, wet: .24, sr: FINE, make: () => both([drum(262, 208, .02, .085, .3, .25), 1]) },
    buk: { v: .3, pan: -.2, wet: .28, sr: FINE, make: () => drum(150, 92, .03, .12, .7, .35) },
    sleigh: { v: .075, pan: -.36, wet: .3, sr: FINE, make: () => both([ring(4186, .4, [[1, 1, .05], [1.27, .8, .06], [1.53, .8, .045], [1.93, .5, .035]], .003, FINE), .5], [dust(.03, .4, .004), .5]) },
};
/* 철마다: 가락 one, 이어 부르는 two, 반주 pick, 곁들이는 장단 */
const SEASONS = {
    spring: { one: 'kal', two: 'flute', pick: 'nylon', side: 'tri', at: ['', '5...............', '5.......3.......'] },
    summer: { one: 'mar', two: 'whis', pick: 'uke', side: 'conga', at: ['', '......5.....4.6.', '....4.6...4.5.6.'] },
    autumn: { one: 'gaya', two: 'dae', pick: 'nylon', side: 'buk', at: ['', '7.........4.....', '7.....3...5..34.'] },
    winter: { one: 'cel', two: 'clar', pick: 'nylon', side: 'sleigh', at: ['3.......3.......', '5...3...5...3...', '5.2.3.2.5.2.3.2.'] },
};

/* ───────── 효과음 ───────── */
/* 과일 반지름 (kkachi-sim.js의 FRUIT와 같음) */
const SIZE = [15, 20, 26, 32, 38, 45.5, 53.5, 62, 72, 83, 96, 110];
/* 유리병을 건드리는 소리 */
const glass = (f, d) => ring(f, d * 9, [[1, 1, d], [1.043, .6, d * .9], [2.32, .5, d * .6], [4.25, .24, d * .3], [6.6, .1, d * .16]], .0004, FINE);
const FX = {
    /* 까치가 과일을 놓음: 부리가 열리는 짧은 소리와 떨어지는 바람 */
    drop: { many: 3, v: .34, make: (l, i) => { const o = blank(.3); lay(o, bubble(700 + i * 40, 430 + i * 25, .03, .02), .8); lay(o, ring(1750 + i * 130, .06, [[1, 1, .005], [1.7, .5, .003]], .0004, FINE), .28); return lay(o, breeze(.24, t => 1500 - 3600 * t, 1.6, puff(.03, .06)), .5, .015); } },
    /* 과일이 부딪힘: 작으면 톡, 크면 속이 찬 통 */
    hit: { each: 11, v: .8, make: l => {
        const f = 600 * (15 / SIZE[l]) ** .8, d = .015 + .0058 * l, up = 1 + l * .2;      // up: 휴대폰 스피커는 낮은 음을 못 내므로 큰 과일일수록 위쪽 울림을 더함
        return both([ring(f, d * 9 + .02, [[1.04, .5, d * .35], [1, 1, d], [1.59, .42, d * .6], [2.27, .3 * up, d * .46], [3.4, .2 * up, d * .32], [5.1, .12 * up, d * .2]], .0008 + l * .00012, FINE), 1], [breeze(.05, () => 2500 - l * 165, .8, t => Math.exp(-t / (.0035 + l * .0005))), .55]);
    } },
    /* 병에 부딪힘: 위에 얹는 유리 소리 */
    glass: { many: 6, v: .15, make: (l, i) => both([glass([2380, 2110, 1840, 1560, 1330, 1130][i], .034 + i * .006), 1], [dust(.004, .6), .4]) },
    /* 합쳐짐: 껍질이 터지며 물방울이 올라오고 과즙이 튐 */
    pop: { each: 12, v: .8, make: l => {
        const f = 700 * (20 / SIZE[l]) ** .74, d = .024 + l * .0034, o = blank(.34 + l * .022);
        lay(o, bubble(f * .78, f * 1.75, .038 + l * .002, d), 1);
        lay(o, bubble(f * 1.3, f * 2.5, .022, d * .5), .42, .045 + l * .003);
        lay(o, breeze(.2, t => 700 + (2600 - l * 110) * Math.exp(-(((t - .03) / .03) ** 2)), 1.5, puff(.006, .032 + l * .003)), .75);
        lay(o, fizz(.1 + l * .014, 7 + l * 2, 900 - l * 25, 4200 - l * 120), .24, .012);
        if (l > 4) lay(o, drum(190 - l * 6, 88 - l * 3, .03, .035 + l * .006, .15), .16 * (l - 4) ** .7);
        return o;
    } },
    /* 수박·화채: 과즙이 쏟아짐 */
    splash: { v: .6, make: () => { const o = blank(1.1); lay(o, breeze(.9, t => 2600 * Math.exp(-t * 3) + 700, .8, puff(.012, .16)), .9); lay(o, fizz(.75, 60, 700, 3800), .34, .02); return lay(o, bubble(210, 480, .06, .07), .7); } },
    /* 화채: 얼음이 그릇에 부딪힘 */
    ice: { v: .3, make: () => { const o = blank(1.2); for (let i = 0; i < 9; i++) lay(o, glass(spread(1900, 3600), spread(.03, .07)), spread(.4, 1), .04 + i * .07 + spread(0, .04)); return o; } },
    /* 까치: 깍깍깍. 거친 떨림을 목의 울림 셋으로 거름 */
    call: { many: 2, v: .5, make: (l, i) => {
        const o = blank(.62), n = i ? 3 : 4;
        for (let k = 0; k < n; k++) {
            const sec = .078, len = sec * FINE | 0, raw = new Float32Array(len), base = 235 - k * 6 + i * 14;
            let ph = 0, jitter = 0;
            for (let j = 0; j < len; j++) {
                const t = j / len;
                if (!(j & 63)) jitter = spread(-.16, .16);
                ph += (base * (1 + .5 * Math.sin(Math.PI * t)) * (1 + jitter)) / FINE;
                raw[j] = ((ph % 1) < .22 ? 1 : -.28) * .8 + (luck() * 2 - 1) * .5;
            }
            for (const [f, up, q, v] of [[1050, 520, 5, .8], [2050, 500, 7, 1], [3350, 300, 8, .55]]) {
                let low = 0, band = 0;
                const y = new Float32Array(len);
                for (let j = 0; j < len; j++) {
                    const t = j / len, g = Math.tan(Math.PI * (f + up * Math.sin(Math.PI * t)) / FINE), a = 1 / (1 + g * (g + 1 / q)), b = a * (band + g * (raw[j] - low)), lo = low + g * b;
                    band = 2 * b - band; low = 2 * lo - low;
                    y[j] = b / q * Math.min(1, t / .1) * Math.min(1, (1 - t) / .35);
                }
                lay(o, y, v * (k ? .86 - k * .05 : 1), .004 + k * (.118 + i * .02));
            }
        }
        return o;
    } },
    /* 병 흔들기: 0.15초마다 좌우로 쏠림 (kkachi-sim.js의 step과 같은 박자) */
    shake: { v: .6, make: () => {
        const L = blank(1.25), R = blank(1.25);
        for (let k = 0; k < 6; k++) {
            const at = .1 + k * .15, a = k % 2 ? .45 : 1, b = k % 2 ? 1 : .45, one = breeze(.24, t => 420 + 900 * Math.exp(-(((t - .06) / .05) ** 2)), 1.3, puff(.028, .06)), two = fizz(.12, 7, 600, 2600), three = glass(spread(1250, 2100), .03);
            for (const [o, v] of [[L, a], [R, b]]) { lay(o, one, v, at); lay(o, two, .22 * v, at + .02); lay(o, three, .13 * v, at + .05 + spread(0, .02)); }
        }
        return [L, R];
    } },
    /* 넘치려 함: 나무를 두드리는 두 번의 똑똑 */
    warn: { v: .6, make: () => { const o = blank(.4), knock = f => both([ring(f, .2, [[1, 1, .026], [2.55, .3, .011], [4.9, .14, .005]], .0006, FINE), 1], [dust(.003, .5), .3]); lay(o, knock(660), 1); return lay(o, knock(784), .8, .13); } },
    /* 병뚜껑: 유리와 쇠고리가 닫힘 */
    lid: { v: .7, make: () => { const o = blank(.9); lay(o, drum(210, 120, .02, .045, .8, .3), .8); lay(o, glass(980, .1), .3, .002); lay(o, glass(1480, .06), .16, .03); lay(o, ring(2900, .1, [[1, 1, .008], [1.47, .8, .006], [2.1, .5, .004]], .0004, FINE), .3, .15); return lay(o, drum(340, 260, .008, .018, .9), .34, .152); } },
    /* 단추 */
    pick: { v: .3, make: () => both([ring(980, .16, [[1, 1, .014], [2.55, .3, .007]], .0006, FINE), 1], [dust(.0025, .4), .25]) },
};

/* ───────── 울림 ───────── 실시간으로 하면 소리 장치가 바빠져 느린 기기에서 게임이 멈칫하므로, 소리마다 미리 입혀 둠 */
const HALL = 48000;
/* 작은 나무 방: 가까운 벽 넷과 곧 잦아드는 잡음 */
let walls = null;
function wall() {
    seed = 48;
    return walls = walls || [0, 1].map(c => {
        const d = blank(1.15, HALL), n = d.length, less = Math.exp(-6.2 / n);
        let lp = 0, e = .94;
        for (let i = HALL * .011 | 0; i < n; i++) { const t = i / n; lp += ((luck() * 2 - 1) - lp) * (.55 - .45 * t); d[i] = lp * e * (1 - t); e *= less; }
        for (const [ms, v] of [[13, .5], [21, -.36], [29, .3], [41, -.2]]) d[(ms + c * 2.7) * HALL / 1000 | 0] += v;
        return d;
    });
}
const waves = {}, halls = {};
/* 빠른 푸리에 변환 (길이는 2의 거듭제곱, 제자리). re와 im을 바꿔 넣으면 거꾸로 */
function fft(re, im) {
    const n = re.length, [c, s] = waves[n] = waves[n] || [Math.cos, Math.sin].map(f => { const w = new Float32Array(n / 2); for (let i = 0; i < n / 2; i++) w[i] = f(-TAU2 * i / n); return w; });
    for (let i = 1, j = 0; i < n; i++) {
        let b = n >> 1;
        for (; j & b; b >>= 1) j ^= b;
        j ^= b;
        if (i < j) { let t = re[i]; re[i] = re[j]; re[j] = t; t = im[i]; im[i] = im[j]; im[j] = t; }
    }
    for (let half = 1; half < n; half *= 2) for (let from = 0, hop = n / half / 2; from < n; from += half * 2) for (let a = from, b = from + half, k = 0; a < from + half; a++, b++, k += hop) {
        const wr = c[k], wi = s[k], x = re[b] * wr - im[b] * wi, y = re[b] * wi + im[b] * wr, p = re[a], q = im[a];
        re[b] = p - x; im[b] = q - y; re[a] = p + x; im[a] = q + y;
    }
}
/* 왼쪽 re, 오른쪽 im으로 한꺼번에 변환한 것에서 k번째의 왼쪽 값과 오른쪽 값 [실수, 허수, 실수, 허수] */
const pair = (re, im, k, j) => [(re[k] + re[j]) / 2, (im[k] - im[j]) / 2, (im[k] + im[j]) / 2, (re[j] - re[k]) / 2];
/* 소리 l·r이 방에서 울리는 소리만, long초까지. 울림은 어두워서 표본 수를 반으로 줄여 셈해도 똑같이 들림 */
function hollow(l, r, sr, long) {
    const slow = sr / 2, m = l.length >> 1, all = m + long * slow | 0, n = 2 ** Math.ceil(Math.log2(all)), name = `${sr} ${n} ${long}`;
    if (!halls[name]) {
        const re = new Float32Array(n), im = new Float32Array(n), ir = wall(), hop = HALL / slow;
        let power = 0;
        for (const d of ir) for (const v of d) power += v * v;
        const loud = .00125 / Math.sqrt(power / ir[0].length / 2) * 44100 / HALL;     // 방의 크기를 고르게 (웹 표준 울림 장치와 같은 셈)
        ir.forEach((d, c) => { const o = c ? im : re, end = Math.min(d.length, long * HALL | 0); for (let i = 0; i < end; i++) o[i / hop | 0] += d[i] * loud * Math.min(1, (end - i) / HALL * 8); });
        fft(re, im);
        halls[name] = Array.from({ length: 4 }, () => new Float32Array(n / 2 + 1));
        for (let k = 0; k <= n / 2; k++) pair(re, im, k, (n - k) % n).forEach((v, i) => { halls[name][i][k] = v; });
    }
    const re = new Float32Array(n), im = new Float32Array(n), [a, b, c, d] = halls[name];
    for (let i = 0; i < m; i++) { re[i] = (l[2 * i] + l[2 * i + 1]) / 2; im[i] = (r[2 * i] + r[2 * i + 1]) / 2; }
    fft(re, im);
    for (let k = 0; k <= n / 2; k++) {
        const j = (n - k) % n, lr = (re[k] + re[j]) / 2, li = (im[k] - im[j]) / 2, rr = (im[k] + im[j]) / 2, ri = (re[j] - re[k]) / 2;     // pair와 같음 (여러 번 돌아 풀어 씀)
        const pr = lr * a[k] - li * b[k], pi = lr * b[k] + li * a[k], qr = rr * c[k] - ri * d[k], qi = rr * d[k] + ri * c[k];
        re[k] = pr - qi; im[k] = pi + qr; re[j] = pr + qi; im[j] = qr - pi;
    }
    fft(im, re);
    return [re, im].map(y => { const o = new Float32Array(all * 2); for (let i = 0; i < all; i++) { o[2 * i] = y[i] / n; o[2 * i + 1] = (y[i] + (y[i + 1] || 0)) / 2 / n; } return o; });
}
/* 마른 소리에 울림을 v만큼 더함. 끝의 들리지 않는 데는 잘라 냄 */
function airy(l, r, wetL, wetR, sr, v, long) {
    const out = hollow(wetL, wetR, sr, long);
    [l, r].forEach((d, c) => { const o = out[c]; for (let i = 0; i < o.length; i++) o[i] = o[i] * v + (d[i] || 0); });
    let end = out[0].length;
    while (end > 1 && Math.abs(out[0][end - 1]) < .0006 && Math.abs(out[1][end - 1]) < .0006) end--;
    const fade = Math.min(end, sr * .02 | 0);
    return out.map(o => { o = o.slice(0, end); for (let i = 1; i <= fade; i++) o[end - i] *= i / fade; return o; });
}

/* ───────── 악보 ───────── 다장조. 느긋하게 흔들리는 여덟 마디 네 토막 */
const SONG = {
    bpm: 100, lilt: .575,      // 한 박을 반으로 나눌 때 앞쪽이 차지하는 만큼
    form: 'ADBDCD',
    A: { lead: 0, chords: 'C G/B Am F C F Dm+G C', tune: 'e5.2 e5 g5 a5.2 g5.2 | e5.2 d5 c5 d5.4 | c5.2 c5 d5 e5.2 c5.2 | a4.4 -.2 g4 a4 | c5.2 c5 e5 g5.2 e5.2 | a5.2 g5 e5 c5.4 | d5.2 e5 f5 e5.2 d5.2 | c5.4 -.4', under: 'g4.8 | g4.4 f4.4 | e4.8 | f4.4 -.2 e4 f4 | g4.4 c5.4 | a4.8 | f4.4 g4.4 | e4.4 g4 a4 c5 d5' },
    D: { lead: 0, chords: 'C G/B Am F F Em+Am Dm+G C', tune: 'e5.2 e5 g5 a5.2 g5.2 | e5.2 d5 c5 d5.4 | c5.2 c5 d5 e5.2 c5.2 | a4.4 -.2 g4 a4 | a5.2 a5 g5 a5 c6.3 | g5.2 e5 d5 e5.4 | f5 e5 d5 c5 d5.2 g4.2 | c5.6 -.2', under: 'c5.2 c5 e5 e5.2 e5.2 | b4.2 b4 a4 b4.4 | a4.2 a4 b4 c5.2 a4.2 | f4.4 -.2 e4 f4 | f5.2 f5 e5 f5 a5.3 | b4.4 c5.4 | a4.4 b4.4 | g4.6 -.2' },
    B: { lead: 1, chords: 'F C/E Dm G Em Am F G', tune: 'a4.2 c5 d5 f5.2 e5 d5 | e5.3 g5 c5.4 | d5.2 f5 a5 g5.2 f5 e5 | d5.4 -.2 g4 b4 | e5.3 d5 b4.2 g4.2 | c5.3 d5 e5.4 | f5 e5 f5 a5 c6.2 a5.2 | b5.2 a5 g5 d5.2 -.2', under: 'f4.4 a4.4 | g4.4 e4.4 | f4.4 a4.4 | b4.4 g4.4 | g4.4 e4.4 | a4.4 g4.4 | a4.4 c5.4 | d5.4 b4.4' },
    C: { lead: 0, chords: 'Am Em F C Am F Dm G', tune: 'a5 - e5 - c5 - e5.2 | g5 - e5 - b4 - d5.2 | a5 - c6 - a5 g5 f5.2 | e5.3 d5 c5.2 g4.2 | a5 b5 c6.2 b5 a5 e5.2 | f5.2 a5.2 g5 f5 e5.2 | d5.2 f5 e5 d5.2 a4.2 | b4.2 d5.2 g5.4', under: 'c5.4 a4.4 | b4.4 g4.4 | c5.4 a4.4 | g4.4 e4.4 | e5.4 c5.4 | c5.4 a4.4 | a4.4 f4.4 | g4.4 d5.4' },
    bass: ['8.......6.......', '8.....4.6.....5.', '8.....5.6...4.6.'],
    pick: ['6...4...5...4...', '6.4.5.4.6.4.5.4.', '6.4.5.4.6.4.5.4.'], strum: ['', '', '....5.......5..3'],
    beat: { kick: ['', '7.......6.......', '8.....4.6.......'], brush: ['', '....4.......5...', '....6..2....6..3'], shaker: ['', '3.5.3.5.3.5.3.5.', '4.6.4.6.4.6.4.6.'], wood: ['', '', '..4...3.....4...'] },
};
const KIND = { '': [0, 4, 7], m: [0, 3, 7] };
function chord(name) {
    const [, r, kind, low] = name.match(/^([A-G])(m)?(?:\/([A-G]))?$/), root = NOTE[r.toLowerCase()], notes = KIND[kind || ''].map(n => (root + n) % 12);
    return { root: low ? NOTE[low.toLowerCase()] : root, fifth: notes[2], notes };
}
/* 가락 한 마디 */
function melody(text) {
    const out = [];
    let at = 0;
    for (const w of text.trim().split(/\s+/)) {
        const [name, len] = w.split('.'), n = (+len || 1) * 2, g = name.match(/^([a-g])(\d)$/);
        if (g) out.push({ at, m: 12 * (+g[2] + 1) + NOTE[g[1]], len: n });
        at += n;
    }
    if (at !== 16) throw new Error(`마디 길이가 다름: ${text}`);
    return out;
}
const near = (pc, c) => { let m = c + ((pc - c) % 12 + 12) % 12; if (m - c > 6) m -= 12; return m; };     // c에 가장 가까운 자리
const BARS = SONG.form.length * 8;
/* bar번째 마디를 16분음표마다 칠 것으로 펼침: steps[자리] = [{i 악기, m 음, v 세기, len 길이, lo·hi 나오는 part}, …], tones[자리] = 그때의 화음. 한꺼번에 펼치면 화면이 멈칫해서 그때그때 */
let sheet = [], sheetOf = '';
function write(bar) {
    if (sheetOf !== season) { sheet = []; sheetOf = season; }
    if (sheet[bar]) return sheet[bar];
    const S = SONG, N = SEASONS[season], sec = S.form[bar >> 3], P = S[sec], b = bar & 7, names = P.chords.split(' '), chordsOf = name => name.split('+').map(chord), half = chordsOf(names[b]), next = b < 7 ? chordsOf(names[b + 1])[0] : null, two = half.length > 1;
    const steps = Array.from({ length: 16 }, () => []), put = (at, e) => steps[at].push(e), turn = i => two && i > 7 ? 1 : 0;
    const beats = (list, make) => list.forEach((p, part) => { for (let i = 0; i < p.length; i++) if (p[i] !== '.') put(i, { ...make(i), v: +p[i] / 9, lo: part, hi: part }); });
    const hands = half.map(c => { const t = c.notes.map(n => near(n, 63)).sort((x, y) => x - y); return [...t, t[0] + 12]; }), lead = [N.one, N.two][P.lead], other = [N.two, N.one][P.lead];
    half.forEach((c, k) => c.notes.forEach(n => put(k * 8, { i: 'pad', m: near(n, 60), v: .7, len: two ? 8 : 16, lo: 0, hi: 2 })));
    beats(S.bass, i => { const c = half[turn(i)], low = near(c.root, 41); return { i: 'bass', m: i > 13 && next ? near(next.root, 41) + 2 : !two && i > 7 && i < 14 ? near(c.fifth, 42) : low, len: 5 }; });
    beats(S.pick, i => ({ i: N.pick, m: hands[turn(i)][[0, 2, 1, 3, 0, 2, 1, 2][i / 2]], len: two ? Math.min(6, 8 - i % 8) : 6 }));
    beats(S.strum, i => ({ i: N.pick, chord: hands[turn(i)].slice(1), len: 3 }));
    for (const [k, list] of Object.entries(S.beat)) if (sec !== 'C' || k !== 'kick') beats(list, () => ({ i: k }));
    beats(N.at, () => ({ i: N.side }));
    for (const n of melody(P.tune.split('|')[b])) put(n.at, { i: lead, m: n.m, v: n.at % 8 ? .84 : 1, len: n.len, lead: true, lo: 0, hi: 2 });
    for (const n of melody(P.under.split('|')[b])) put(n.at, { i: other, m: n.m, v: P.lead ? .5 : .62, len: n.len, lo: sec === 'A' ? 1 : 0, hi: 2 });
    return sheet[bar] = { steps, tones: steps.map((_, i) => half[turn(i)].notes) };
}
const STEP = 60 / SONG.bpm / 4;      // 16분음표 하나의 길이 (초)

/* 한 마디를 악기 수 many로 섞음 → { sides 양쪽 소리, tones 앞뒤 반 마디의 화음 }. 끝 음이 마디를 넘어 울리는 것까지 담겨서, 틀 때는 마디마다 겹쳐 놓기만 하면 됨 */
const BAR = 16 * STEP;
function bake(bar, many) {
    const { steps, tones } = write(bar), size = (BAR * 2 + 1.2) * SR | 0, mix = Array.from({ length: 4 }, () => new Float32Array(size));     // 왼쪽, 오른쪽, 울릴 왼쪽, 울릴 오른쪽
    let last = 0;
    const pluck = (k, m, v, t, sec) => {
        const B = BAND[k], list = raw[k];
        m += B.up || 0;
        let best = list[0];
        for (const b of list) if (Math.abs(b[0] - m) < Math.abs(best[0] - m)) best = b;
        const hop = (B.at ? 2 ** ((m - best[0]) / 12) : 1) * (B.sr || SR) / SR, from = t * SR | 0, off = B.at ? from + sec * SR : size, less = B.at ? Math.exp(-3 / B.tail / SR) : 1, ang = (B.pan + 1) * Math.PI / 4;
        best[1].forEach((o, c) => {
            const two = best[1].length > 1, vl = B.v * (two ? 1 - c : Math.cos(ang)), vr = B.v * (two ? c : Math.sin(ang)), end = Math.min(size, from + (o.length - 1) / hop | 0, B.at ? off + B.tail * 1.6 * SR | 0 : size);
            const [L, R, WL, WR] = mix, wet = B.wet;
            let e = v, p = 0;
            for (let i = from; i < end; i++) {
                const n = p | 0, w = o[n], x = (w + (o[n + 1] - w) * (p - n)) * e, xl = x * vl, xr = x * vr;
                L[i] += xl; R[i] += xr; WL[i] += xl * wet; WR[i] += xr * wet;
                p += hop;
                if (i > off) e *= less;
            }
            last = Math.max(last, end);
        });
    };
    steps.forEach((list, i) => {
        const pos = i % 4, lilt = SONG.lilt * 4, t = STEP * (i - pos + (pos < 2 ? pos * lilt / 2 : lilt + (pos - 2) * (4 - lilt) / 2));     // 한 박 안에서 뒤쪽 반을 조금 늦춤
        for (const e of list) {
            if (many < e.lo || many > e.hi) continue;
            const v = e.v * (.92 + Math.random() * .16), at = t + (e.lead ? 0 : Math.random() * .007), sec = (e.len || 1) * STEP;
            if (e.chord) e.chord.forEach((m, n) => pluck(e.i, m, v * .5, at + n * .014, sec));
            else pluck(e.i, e.m || 0, v, at, BAND[e.i].hold ? sec * (e.i === 'pad' ? 1.04 : .93) : sec);
        }
    });
    const [l, r, wl, wr] = mix.map(d => d.subarray(0, last)), sides = airy(l, r, wl, wr, SR, 1, 1.15);
    for (const d of sides) for (let i = 1, was = 0; i < d.length - 1; i++) { const v = d[i]; d[i] = v * 1.24 - (was + d[i + 1]) * .12; was = v; }     // 표본 수를 두 번 바꾸며 흐려진 높은 소리를 되살림
    return { sides, tones: [tones[0], tones[8]] };
}

/* ───────── 만들어 두기 ───────── 뒤쪽 일꾼이 함. 효과음은 화면으로 보내고, 악기는 일꾼이 갖고 있다가 마디를 섞을 때 씀 */
let season = 'spring';
const raw = {};              // 일꾼이 갖는 악기: 이름 → [[음, 소리들], …]
const bank = {};             // 화면이 갖는 효과음: 이름 → [[음 또는 몇 번째, AudioBuffer], …]
const BELLS = ['jar', 'harp'];     // 효과음에 쓰는 악기
const each = list => list.flatMap(k => (BAND[k].at || [0]).map(m => [k, m]));
const jobs = s => [
    ...Object.keys(FX).flatMap(k => Array.from({ length: FX[k].each || FX[k].many || 1 }, (_, i) => [k, i])), ...each(BELLS),
    ...each([SEASONS[s].one, SEASONS[s].two, SEASONS[s].pick, SEASONS[s].side, 'bass', 'pad', ...Object.keys(SONG.beat)]),
];
const rateOf = k => FX[k] ? FINE : BAND[k].sr || SR;
function made(k, m) {
    seed = [...k].reduce((a, c) => a * 31 + c.charCodeAt(0) | 0, m + 7);
    const got = FX[k] ? FX[k].make(m, m) : BAND[k].make(m), sides = Array.isArray(got) ? got : [got];
    let top = 1e-9;
    for (const s of sides) for (const v of s) top = Math.max(top, Math.abs(v));
    for (const s of sides) for (let i = 0; i < s.length; i++) s[i] /= top;
    return sides;
}
/* 일꾼이 하는 일 하나. send(답, 넘겨줄 메모리) */
function work(job, send) {
    if (job.season) season = job.season;
    else if (job.make) {
        const [k, m] = job.make, sides = made(k, m);
        if (!FX[k] && !BELLS.includes(k)) (raw[k] = raw[k] || []).push([m, sides]);
        else { const l = sides[0], r = sides[1] || l, out = airy(l, r, l, r, rateOf(k), .2, .6); send({ k, m, sides: out }, out.map(o => o.buffer)); }
    } else if (job.last) { bake(0, 2); send({ ready: true }); }     // 한 번 섞어 보아 첫 마디가 늦지 않게
    else { const b = bake(job.bar, job.many); send({ ...job, ...b }, b.sides.map(o => o.buffer)); }
}
const buffer = (sides, sampleRate) => { const b = new AudioBuffer({ numberOfChannels: 2, length: sides[0].length, sampleRate }); sides.forEach((s, c) => b.copyToChannel(s, c)); return b; };
let helper = null, able = false, ask = null;     // 일꾼, 다 만들었는지, 일을 맡기는 법
/* 화면을 열 때 부름. path 이 파일의 주소. 일꾼을 못 쓰는 곳에서는 여기서 틈틈이 하나씩. 다 되면 이행 */
function load(which, path) {
    return new Promise(done => {
        const list = [{ season: which }, ...jobs(which).map(make => ({ make })), { last: true }];
        const got = a => {
            if (a.ready) { able = true; done(); }
            else if (a.k) { bank[a.k] = [...(bank[a.k] || []).filter(b => b[0] !== a.m), [a.m, buffer(a.sides, rateOf(a.k))]]; }
            else if (a.id === order) next = { tones: a.tones, sound: buffer(a.sides, SR) };
        };
        const alone = () => { helper = null; able = false; ask = job => setTimeout(() => work(job, got)); const go = () => { if (list.length) { work(list.shift(), got); setTimeout(go); } }; go(); };
        if (!path) return alone();
        try {
            helper = new Worker(path);
            helper.onerror = alone;
            helper.onmessage = e => got(e.data);
            ask = job => helper.postMessage(job);
            list.forEach(ask);
        } catch (e) { alone(); }
    });
}

/* ───────── 틀기 ───────── */
const LOUD = .3;            // 음악 크기 (효과음보다 작게)
let ac = null, fx = null, bus = null, tone = null;
/* 소리 장치가 켜질 때: 효과음 줄과 음악 줄 */
function open(ctx, out) {
    ac = ctx;
    level = 0;
    hushed = false;
    fx = ac.createGain();
    fx.gain.value = .36;
    fx.connect(out);
    bus = ac.createGain();
    bus.gain.value = 0;
    tone = ac.createBiquadFilter();
    tone.type = 'lowpass';
    tone.frequency.value = 16000;
    bus.connect(tone).connect(out);
}
/* 효과음에 쓰는 악기로 음 하나: sec초 뒤에 떼면 잦아듦 */
function pluck(k, m, v, t, sec) {
    const B = BAND[k], list = bank[k];
    if (!list) return;
    const s = ac.createBufferSource(), g = ac.createGain(), end = t + sec;
    let best = list[0];
    for (const b of list) if (Math.abs(b[0] - m) < Math.abs(best[0] - m)) best = b;
    s.buffer = best[1];
    s.playbackRate.value = 2 ** ((m - best[0]) / 12);
    g.gain.value = B.v * v * Math.SQRT1_2;
    g.gain.setTargetAtTime(0, end, B.tail / 3);
    s.connect(g).connect(fx);
    s.start(t);
    s.stop(end + B.tail * 1.6);
}
/* 효과음 하나. i 몇 번째(크기나 갈래), v 세기, x 나는 자리(-1~1), rate 높이 */
function shot(k, { i = 0, v = 1, x = 0, rate = 1, at = 0 } = {}) {
    const b = (bank[k] || []).find(b => b[0] === i);
    if (!b) return;
    const t = ac.currentTime + at, s = ac.createBufferSource(), g = ac.createGain();
    s.buffer = b[1];
    s.playbackRate.value = rate;
    g.gain.value = FX[k].v * v;
    if (x && ac.createStereoPanner) { const p = ac.createStereoPanner(), a = Math.abs(x) * Math.PI / 2; p.pan.value = x; g.gain.value /= Math.hypot(Math.cos(a), 1 + Math.sin(a)); s.connect(g).connect(p).connect(fx); } else s.connect(g).connect(fx);     // 어느 쪽에서 나든 크기는 같게
    s.start(t);
}
const bell = (m, v, at = 0, sec = .5) => pluck('jar', m, v, ac.currentTime + at, sec);
const some = n => Math.random() * n | 0, near1 = (k = .04) => 1 + (Math.random() * 2 - 1) * k;     // 같은 소리가 되풀이되지 않게 조금씩 다르게
/* 다섯 음(도 레 미 솔 라)의 사다리 */
const LADDER = Array.from({ length: 18 }, (_, i) => 60 + [0, 2, 4, 7, 9][i % 5] + 12 * (i / 5 | 0));
let rung = 0, rungLast = -1;
/* 이번에 합칠 때 낼 사다리 칸: 첫 번째는 지금 흐르는 화음의 음(작은 과일은 높게, 큰 과일은 낮게), 이어지면 한 칸씩 위로 */
function climb(l, n) {
    if (n > 1) return rung = Math.min(rung + 1, LADDER.length - 1);
    const now = chords.filter(c => c[0] <= ac.currentTime + .05).pop(), notes = now && ac.currentTime - now[0] < 3 ? now[1] : [0, 4, 7], can = [];
    for (let i = 3; i < 10; i++) if (notes.includes(LADDER[i] % 12)) can.push(i);
    let k = Math.min(can.length - 1, Math.max(0, can.length - 1 - (l * can.length / 9 | 0)));
    if (can[k] === rungLast) k = k ? k - 1 : Math.min(1, can.length - 1);     // 같은 음이 잇따르지 않게
    return rungLast = rung = can[k];
}
const PLAY = {
    drop(x) { shot('drop', { i: some(3), x, rate: near1() }); },
    /* l 큰 쪽 과일, v 부딪힌 빠르기, x 자리, jar 병에 닿았는지 */
    hit(l, v, x, jar) { const p = Math.min(1, v / 1000) ** 1.2; shot('hit', { i: Math.min(l, 10), v: .1 + .9 * p, x, rate: near1(.05) }); if (jar) shot('glass', { i: Math.min(5, l * .6 | 0), v: .12 + .88 * p, x, rate: near1(.05) }); },
    merge(l, n, x) {
        const k = climb(l, n), v = Math.min(1, .72 + n * .05 + l * .015);
        shot('pop', { i: Math.min(l, 11), v, x, rate: near1(.03) });
        bell(LADDER[k], .8 * v, .012);
        if (n > 2) bell(LADDER[k - 2], .42, .012);
        if (n > 4) bell(LADDER[Math.min(k + 5, 17)], .22, .05);
        if (l > 6) [LADDER[k] - 12, LADDER[Math.max(0, k - 3)], LADDER[k - 1]].forEach((m, i) => pluck('harp', m, .75, ac.currentTime + .02 + i * .045, .9));     // 큰 과일은 아래에서 화음을 받쳐 줌
    },
    big() { duck(1.9); shot('splash', { v: .7 }); [60, 64, 67, 72, 76, 79, 84, 88].forEach((m, i) => pluck('harp', m, .95, ac.currentTime + i * .055, 1.4)); [72, 76, 79, 84].forEach((m, i) => bell(m, .7, .46 + i * .012, 1.4)); [91, 96].forEach((m, i) => bell(m, .26, .6 + i * .12, .8)); },
    punch() { duck(2.8); shot('splash', { rate: .85 }); shot('ice', { at: .12 }); [60, 67, 72, 76, 79, 84, 88, 91].forEach((m, i) => pluck('harp', m, .95, ac.currentTime + i * .05, 1.6)); [[72, 76, 81], [74, 79, 83], [76, 79, 84, 88]].forEach((c, k) => c.forEach((m, i) => bell(m, k > 1 ? .55 : .42, .5 + k * .24 + i * .012, k > 1 ? 1.6 : .3))); },
    call() { shot('call', { i: some(2), rate: near1(.05) }); },
    shake() { shot('shake'); },
    /* 게이지가 차서 흔들기를 받음: 꿀방울이 또르르 올라가 맑게 맺힘 */
    earn() { [67, 72, 76, 79].forEach((m, i) => pluck('harp', m, .8, ac.currentTime + .1 + i * .06, .9)); [84, 88].forEach((m, i) => bell(m, .5 - i * .14, .36 + i * .07, 1)); },
    /* d 넘친 채 지난 시간: 끝이 가까울수록 높고 크게 */
    warn(d) { shot('warn', { v: .55 + .15 * d, rate: .92 + .07 * d }); },
    over() { duck(9); [81, 79, 76, 72].forEach((m, i) => bell(m, .8 - i * .06, .1 + i * .2, .7)); [[65, 69], [64, 67], [60, 64], [57, 60]].forEach((c, k) => c.forEach(m => pluck('harp', m, .55, ac.currentTime + .1 + k * .2, 1))); },
    /* 뚜껑이 닫히고 병이 완성됨. best 최고 기록이면 더 화려하게 */
    lid(best) {
        shot('lid');
        const run = best ? [67, 72, 76, 79, 84] : [60, 67, 72];
        run.forEach((m, i) => pluck('harp', m, .7, ac.currentTime + .34 + i * .07, 1.3));
        if (best) [[76, 79, 84], [77, 81, 86], [79, 84, 88]].forEach((c, k) => c.forEach((m, i) => bell(m, k > 1 ? .55 : .4, .78 + k * .2 + i * .01, k > 1 ? 1.6 : .22)));
        else [76, 79].forEach((m, i) => bell(m, .4, .55 + i * .09, 1));
    },
    pick() { shot('pick'); bell(84, .16, .004, .1); },
};
let ducked = 0;              // 이때까지는 음악을 작게 (큰 소리가 날 때)
const duck = sec => { ducked = ac.currentTime + sec; };

/* 음악: 다음 마디를 미리 일꾼에게 맡겨 두고, 오면 앞 마디에 이어 붙임 */
let bar = 0, due = 0, chords = [];     // 다음에 틀 마디와 그 시각(0이면 쉬는 중), 요즘 흐른 화음 [[시각, 음들], …]
let order = 0, asked = false, next = null, live = [];     // 맡긴 번호, 맡겼는지, 받은 마디, 틀고 있는 것 [{ s, at, bar }, …]
let level = 0, hushed = false;      // 지금 맞춰 둔 음악 크기와 먹먹함
const forget = () => { order++; asked = false; next = null; };     // 맡긴 것을 무름
/* 하는 동안 장면마다 부름. want {part 악기 수 0~2, hush 넘치려 해서 음악을 먹먹하게} */
function music(want) {
    if (!ac || ac.state !== 'running' || !able) return;
    const now = ac.currentTime, v = LOUD * (now < ducked ? .3 : want.hush ? .6 : 1);
    if (!due) { for (const l of live) l.s.stop(); live = []; due = now; }      // 처음이거나 쉬었다가 다시
    if (v !== level) bus.gain.setTargetAtTime(level = v, now, .12);      // 바뀔 때만: 장면마다 적으면 소리 장치에 할 일이 쌓임
    if (want.hush !== hushed) tone.frequency.setTargetAtTime((hushed = want.hush) ? 1100 : 16000, now, .15);
    if (!asked && due < now + 1.2) { asked = true; ask({ bar, many: want.part, id: ++order }); }      // 악기는 마디가 바뀔 때만 늘어남
    if (!next || due > now + .4) return;
    const s = ac.createBufferSource(), at = Math.max(due, now + .03);
    s.buffer = next.sound;
    s.connect(bus);
    s.start(at);
    live = [...live.slice(-2), { s, at, bar }];
    chords = [...chords.slice(-4), [at, next.tones[0]], [at + BAR / 2, next.tones[1]]];
    due = at + BAR;
    bar = (bar + 1) % BARS;
    asked = false;
    next = null;
}
/* 멈춤·판이 끝남: 곧 잦아듦. 다시 하면 하던 마디의 처음부터 */
function rest() {
    if (!ac || !due) return;
    const now = ac.currentTime, cur = live.find(l => l.at + BAR > now);
    bus.gain.setTargetAtTime(level = 0, now, .12);
    for (const l of live) l.s.stop(now + 1);
    if (cur) bar = cur.bar;
    due = 0;
    forget();
}
/* 새 병: 처음부터 */
function begin() { if (due) rest(); bar = 0; ducked = 0; chords = []; rungLast = -1; }
/* 뒤쪽 일꾼으로 불렸을 때 */
if (typeof document === 'undefined') onmessage = e => work(e.data, postMessage);
return { load, open, music, rest, begin, bake, play: PLAY };
})();
