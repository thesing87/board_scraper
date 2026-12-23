// 게임 '거실 그랑프리'의 길 네 곳: 길의 모양, 가구와 부딪히는 자리, 점프대, 발판, 물웅덩이, 건드리면 날아가는 것, 움직이는 것.
// 단위 m, 바닥 y = 0. 방의 가운데가 (0, 0), 창은 앞(+z) 벽. 차의 앞쪽은 (sin h, cos h). 그리는 일은 minicar-view.js
import * as THREE from '/vendor/three/three.module.min.js';
import { LAPS } from '/minicar-rules.js';

const { sin, cos, min, max, abs, PI, hypot, exp, sign, sqrt } = Math, TAU = PI * 2;
export const clamp = (v, a, b) => v < a ? a : v > b ? b : v, lerp = (a, b, t) => a + (b - a) * t, ease = (r, dt) => 1 - exp(-r * dt), wrap = a => a - TAU * Math.round(a / TAU);
export const HW = .25, N = 640;                                               // 길의 반 폭, 한 바퀴를 나눈 수
const RAINBOW = ['#f2452e', '#ff9f1c', '#ffd23f', '#3fb67a', '#2f9fd6', '#7a5fd0'];

/* ───────── 움직이는 것: at(t)는 달리기 시작한 뒤 t초의 자리들 [{x, z, a 보는 쪽, r 반지름, h 높이, v 빠르기}] ───────── */
/* 여러 자리를 차례로 들름. stops = [[x, z, 그 자리에서 쉬는 초]], 끝에 가면 되돌아옴 */
function stroll(stops, speed) {
    const legs = []; let t = 0; const add = (a, b, sec, v) => { legs.push({ t0: t, t1: t + sec, a, b, v }); t += sec; };
    const line = [...stops, ...stops.slice(1, -1).reverse()];
    line.forEach((p, i) => { const q = line[(i + 1) % line.length], d = hypot(q[0] - p[0], q[1] - p[1]); if (p[2]) add(p, p, p[2], 0); add(p, q, d / speed, speed); });
    const yaw = l => Math.atan2(l.b[0] - l.a[0], l.b[1] - l.a[1]), all = t;
    return now => {
        const s = ((now % all) + all) % all, i = legs.findIndex(l => s < l.t1), l = legs[i < 0 ? 0 : i], k = clamp((s - l.t0) / (l.t1 - l.t0), 0, 1);
        const prev = legs.slice(0, i + 1).reverse().find(x => x.v) || legs.findLast(x => x.v), next = legs.slice(i + 1).find(x => x.v) || legs.find(x => x.v);
        let a = l.v ? yaw(l) : yaw(prev); if (!l.v) a += wrap(yaw(next) - a) * clamp((k - .6) / .4, 0, 1);
        return { x: lerp(l.a[0], l.b[0], k), z: lerp(l.a[1], l.b[1], k), a, v: l.v };
    };
}
const MOVERS = {
    /* 로봇청소기: 조금씩 왔다 갔다 */
    vac: ({ x, z, sway = [.34, .12] }) => t => [{ x: x + sin(t * .62) * sway[0], z: z + sin(t * .31) * sway[1], a: t * .7, r: .165, h: .09, v: 0 }],
    /* 걸어 다니는 가족: 발 두 개 */
    person: ({ stops, speed = .78 }) => { const at = stroll(stops, speed); return t => { const p = at(t), sx = cos(p.a) * .085, sz = -sin(p.a) * .085; return [{ ...p, r: .085, h: 9, x: p.x + sx, z: p.z + sz, mid: [p.x, p.z] }, { ...p, r: .085, h: 9, x: p.x - sx, z: p.z - sz }]; }; },
    /* 장난감 기차: 동그란 철길 */
    train: ({ x, z, R, speed = .5, n = 3 }) => t => Array.from({ length: n }, (_, i) => { const a = -(t * speed - i * .235) / R; return { x: x + sin(a) * R, z: z + cos(a) * R, a: a - PI / 2, r: .07, h: .16, v: speed }; }),
    /* 오리 가족: 한 줄로 뒤뚱뒤뚱 */
    ducks: ({ stops, speed = .24, n = 4 }) => { const at = stroll(stops, speed); return t => Array.from({ length: n }, (_, i) => { const p = at(t - i * (i ? .58 : 0) - (i ? .22 : 0)); return { ...p, r: i ? .045 : .08, h: i ? .1 : .18, big: !i }; }); },
};

/* ───────── 길 ─────────
   furn: [이름, x, z, 폭, 깊이, 높이, 돌린 각, 색, 바닥에서 뜬 높이]. statue: [이름, x, z, 크기, 각, 부딪히는 반지름, 높이] */
const ROOMS = [
    {   // 거실
        RX: 4.5, RZ: 3.2, start: 74,
        pts: [[-2.9, -2.15], [-1.2, -2.18], [.4, -2.12], [1.5, -1.72], [2.6, -1.58], [3.45, -1.35], [3.82, -.55], [3.72, .7], [3.35, 1.75], [2.45, 2.32], [1.3, 2.3], [.1, 2.0], [-1.0, 1.66], [-2.2, 1.62], [-3.15, 1.6], [-3.72, 1.42], [-3.93, 1.06], [-3.7, .7], [-3.15, .54], [-2.3, .56], [-1.2, .6], [-.3, .38], [.16, -.2], [-.12, -.82], [-1.0, -1.02], [-2.2, -.88], [-3.25, -.98], [-3.86, -1.5], [-3.58, -2.02]],
        ramps: [[2.3, 2.34, .62, .125], [-2.6, -.9, .5, .075]], pads: [[-.2, -2.16], [3.8, -.2], [-1.6, .59], [-1.4, -.97]],
        rugs: [{ x: -2.0, z: .62, w: 2.7, d: 1.75, y: .012, skin: 'rug' }], look: { floor: 'floor_oak', rough: .46, wall: '#f1ece2', holes: [[-3.4, -1.0], [.9, 3.3]] },
        furn: [
            ['sofa', -2.2, 2.72, 2.1, .9, .8, PI, '#c9c0b2'], ['coffee', -2.0, .6, 1.25, .62, .40, 0, '#b98d5e'], ['tvstand', -2.2, -2.96, 2.0, .4, .42, 0, '#a77b50'], ['tv', -2.2, -3.0, 1.35, .22, .8, 0, '#17191d', .42],
            ['plant', -4.1, -2.75, .5, .5, 1.2, .4, '#f1eee8'], ['lamp', -4.05, 2.72, .42, .42, 1.55, 0, '#f3e6cf'], ['table', 2.6, -1.56, 1.6, .9, .74, 0, '#b98d5e'],
            ['chair', 2.15, -2.42, .46, .5, .85, 0, '#c4cbd0'], ['chair', 3.05, -2.42, .46, .5, .85, 0, '#c4cbd0'], ['chair', 2.1, -.72, .46, .5, .85, PI - .12, '#c4cbd0'], ['chair', 3.02, -.62, .46, .5, .85, PI + .5, '#c4cbd0'],
            ['shelf', 4.33, 1.35, 1.7, .3, 1.7, -PI / 2, '#b48a5c'], ['dresser', .3, 2.93, 1.0, .45, .8, PI, '#e9e4da'],
        ],
        statue: [['cat', -.74, -.2, .44, -.75, .205, .3], ['teddy', 3.95, 2.72, .5, -2.5, .17, .5]],
        movers: [{ kind: 'vac', x: 3.76, z: .55 }],
        toys(T, put) {
            put.pyramid(.6, 2.2, .33, .072); put.pyramid(-3.5, -1.06, -.36, .072); put.pyramid(3.2, -1.44, -.35, .066); put.domino(-.6, 1.76, 9, 0); put.domino(-2.9, -.92, 8, 26);
            put.one('duck', .13, 1.05, 1.9, 2); put.one('duck', .11, -3.55, 1.95, 1); put.one('mug', .15, .75, -1.55, 1); put.one('mug', .14, 3.95, -1.65, 2);
        },
    },
    {   // 부엌: 개수대 앞의 물, 식탁 밑, 조리대를 한 바퀴
        RX: 4.1, RZ: 3.1, start: 62,
        pts: [[-2.6, -2.02], [-1.2, -2.04], [.4, -2.02], [1.8, -1.98], [2.9, -1.8], [3.5, -1.2], [3.55, -.3], [3.4, .5], [2.95, .95], [2.2, 1.02], [1.4, 1.0], [.7, 1.16], [.1, 1.66], [-.7, 2.2], [-1.8, 2.38], [-2.9, 2.25], [-3.52, 1.7], [-3.45, .98], [-2.8, .56], [-1.9, .5], [-.9, .52], [-.02, .4], [.46, -.1], [.4, -.72], [-.2, -1.1], [-1.2, -1.14], [-2.3, -1.08], [-3.1, -1.0], [-3.62, -1.38], [-3.36, -1.88]],
        ramps: [[-1.9, 2.4, .56, .115, 'board'], [-1.7, .5, .44, .07, 'board']], pads: [[-1.6, -2.03], [3.55, -.5], [-3.05, 2.16], [-1.0, -1.13]],
        puddles: [[1.0, -2.0, .5, .24, .1], [.44, -.45, .24, .3, .2], [-3.5, 1.35, .24, .34, -.1]],
        rugs: [], look: { floor: 'floor_tile', tile: 1.2, rough: .3, wall: '#e6ecdf', holes: [[-1.7, 1.5]] },
        furn: [
            ['sink', -.4, -2.76, 3.4, .62, .88, 0, '#dfe5dc'], ['kcab', -.4, -2.9, 3.4, .36, .7, 0, '#dfe5dc', 1.5, { mode: 'upper' }], ['fridge', -2.75, -2.7, .86, .74, 1.8, 0, '#dcdfe2'], ['kcab', -3.62, -2.76, .8, .62, 2.1, 0, '#dfe5dc', 0, { mode: 'tall' }],
            ['island', -1.15, -.32, 2.0, .82, .9, 0, '#8fa58c'], ['table', 2.2, 1.0, 1.7, 1.0, .74, 0, '#b98d5e'],
            ['chair', 1.75, .3, .46, .5, .85, 0, '#c98a6a'], ['chair', 2.65, .26, .46, .5, .85, .1, '#c98a6a'], ['chair', 1.8, 1.78, .46, .5, .85, PI, '#c98a6a'], ['chair', 2.7, 1.84, .46, .5, .85, PI + .35, '#c98a6a'],
            ['shelf', 3.92, 2.2, 1.2, .3, 1.7, -PI / 2, '#b48a5c'], ['plant', 3.7, -2.7, .5, .5, 1.2, .4, '#f1eee8'], ['box', -3.86, 2.9, .45, .35, .32, 0, '#c8a273'], ['box', .9, 2.85, .5, .36, .3, 0, '#c8a273'],
        ],
        statue: [['pot', -2.1, 1.42, .34, .5, .15, .26], ['cat', 1.15, -.75, .44, .9, .205, .3]],
        movers: [{ kind: 'person', stops: [[1.55, -2.2, 3.4], [1.95, -1.2, 0], [2.25, -.35, 3]] }],
        toys(T, put) {
            put.stack('milk', .15, -.55, 1.98, -.36, 3); put.pyramid(3.42, -1.4, .36, .07, 'lemon'); put.pyramid(-3.5, .92, -.35, .07, 'lemon'); put.domino(-2.2, .5, 9, 14); put.domino(.2, -2.02, 8, 34);
            put.one('mug', .15, .85, .62, 1); put.one('mug', .14, -.55, -1.5, 2); put.one('lemon', .085, .1, 1.05, 1); put.one('lemon', .085, .45, 2.1, 1); put.one('milk', .16, 3.1, -1.25, 2);
        },
    },
    {   // 아이 방: 책상 밑, 놀이 매트의 S자, 장난감 기차가 길을 건넘
        RX: 4.1, RZ: 3.2, start: 60,
        pts: [[-2.4, 2.42], [-1.0, 2.44], [.6, 2.4], [2.0, 2.42], [3.0, 2.16], [3.55, 1.5], [3.4, .78], [2.7, .46], [1.8, .52], [.9, .72], [0, .78], [-.75, .45], [-.85, -.25], [-.3, -.75], [.6, -.88], [1.6, -.82], [2.5, -.72], [3.25, -.88], [3.6, -1.5], [3.25, -2.2], [2.4, -2.5], [1.2, -2.56], [0, -2.5], [-1.1, -2.42], [-2.0, -2.1], [-2.3, -1.4], [-2.05, -.6], [-1.95, .2], [-2.3, .85], [-2.95, 1.2], [-3.42, 1.75], [-3.15, 2.25]],
        ramps: [[1.5, 2.42, .6, .13], [-2.0, -.35, .5, .09]], pads: [[-.4, 2.43], [3.42, 1.15], [.7, -.88], [-.3, -2.48]],
        rugs: [{ x: 1.0, z: -.15, w: 4.0, d: 2.7, y: .012, art: 'playmat' }], look: { floor: 'floor_light', rough: .5, wall: '#f3e3cf', holes: [[-2.9, -.7], [.7, 2.9]] },
        furn: [
            ['bed', -3.52, -.95, 1.15, 2.05, .8, 0, '#9fc0dd'], ['desk', 1.2, -2.65, 1.5, 1.1, .72, 0, '#d9b483'], ['chair', 1.05, -1.88, .46, .5, .85, PI + .25, '#8fb8d8'], ['shelf', 3.92, .1, 1.5, .3, 1.5, -PI / 2, '#d9b483'],
            ['dresser', -1.15, -3.0, 1.0, .4, .8, 0, '#f0d9d2'], ['wardrobe', 2.95, -2.98, 1.1, .4, 1.8, 0, '#efe6d6'], ['lamp', -3.8, -2.8, .4, .4, 1.4, 0, '#ffd9a0'], ['box', -.2, 3.0, .7, .34, .34, 0, '#8fb8d8'], ['babybed', -2.4, -2.9, 1.2, .55, .9, 0, '#f4efe4'],
        ],
        statue: [['dino', 1.55, -.16, .62, .5, .17, .4], ['rocket', 2.7, 1.45, .55, .4, .13, .55], ['teddy', -3.75, 2.75, .5, 2.3, .17, .5], ['rocket', -1.4, 1.5, .46, 1, .11, .45]],
        movers: [{ kind: 'train', x: 1.55, z: -.16, R: 1.3 }],
        toys(T, put) {
            put.pyramid(.3, 2.4, .36, .075); put.pyramid(2.6, -2.45, -.36, .072); put.pyramid(-2.4, .95, -.36, .072); put.domino(-.95, -2.44, 9, 0); put.domino(3.5, 1.2, 8, 12); put.domino(-.1, .77, 8, 0);
            put.one('duck', .13, -.2, -1.35, 1); put.one('block', .08, 2.15, -.1, .4); put.one('block', .08, 2.05, 1.9, .9); put.one('block', .08, -1.4, .9, .2); put.one('duck', .11, .4, 1.8, 2);
        },
    },
    {   // 욕실: 젖은 타일, 오리 가족, 비누와 샴푸 통
        RX: 3.7, RZ: 3.0, start: 58,
        pts: [[2.3, 2.42], [1.1, 2.44], [-.2, 2.4], [-1.3, 2.34], [-2.1, 2.05], [-2.4, 1.4], [-2.02, .86], [-1.25, .86], [-.5, 1.2], [.35, 1.32], [1.0, .95], [.98, .25], [.45, -.32], [-.45, -.5], [-1.35, -.38], [-2.2, -.32], [-2.88, -.68], [-2.85, -1.32], [-2.2, -1.62], [-1.0, -1.62], [.2, -1.66], [1.2, -1.6], [1.9, -1.1], [2.02, -.35], [2.2, .4], [2.75, 1.0], [3.12, 1.7], [2.88, 2.24]],
        ramps: [[-.6, 2.4, .58, .12, 'board'], [-1.0, -1.62, .5, .085, 'board']], pads: [[.8, 2.44], [-.05, 1.3], [-2.0, -.32], [2.05, -.1]],
        puddles: [[-2.38, 1.55, .26, .36, .1], [.98, .55, .26, .34, -.1], [-2.86, -1.0, .24, .32, 0], [1.6, -1.42, .36, .24, .6], [2.95, 1.35, .24, .36, .5]],
        rugs: [{ x: -1.55, z: -1.35, w: 1.3, d: .78, y: .014, art: 'bathmat' }], look: { floor: 'floor_tile', tile: .9, rough: .16, wall: '#d5e6e8', holes: [[-.6, .9]] },
        furn: [
            ['tub', -1.55, -2.5, 1.75, .8, .56, 0, '#f6f7f7'], ['basin', .35, -2.68, .8, .5, .84, 0, '#d9c3a3'], ['wc', 1.45, -2.58, .42, .68, .78, 0, '#f6f7f7'], ['shower', 3.02, -2.32, 1.1, 1.1, 2.05, 0, '#dfe2e2'],
            ['washer', -3.32, .55, .62, .64, .86, PI / 2, '#f0f1f2'], ['dryer', -3.32, 1.24, .62, .64, .86, PI / 2, '#f0f1f2'], ['plant', 3.3, -.9, .42, .42, 1.0, .4, '#f1eee8'], ['box', -3.2, 2.62, .5, .4, .4, 0, '#c8a273'], ['shelf', 3.52, .25, .8, .28, 1.3, -PI / 2, '#d9c3a3'],
        ],
        statue: [['basket', .02, .1, .5, .4, .2, .4]],
        movers: [{ kind: 'ducks', stops: [[-.9, .1, 1.5], [.1, .72, 0], [.25, 1.9, 1.5]] }, { kind: 'vac', x: 2.05, z: .3, sway: [.3, .1] }],
        toys(T, put) {
            put.pins('bottle', .16, 2.55, 1.25, -.02); put.pyramid(-1.4, 2.34, .36, .075, 'soap'); put.pyramid(.75, -.1, .36, .072); put.domino(-1.2, .86, 8, 0); put.domino(.6, -1.66, 8, 0);
            put.one('soap', .11, -1.7, .35, 1); put.one('duck', .13, 1.5, -.6, 2); put.one('duck', .11, -.6, -1.05, 1); put.one('bottle', .17, 1.45, .3, 1); put.one('soap', .11, 1.4, 1.9, 2);
        },
    },
];

/* ───────── 길 하나 만들기 ───────── */
const made = [];
export function makeTrack(index) {
    if (made[index]) return made[index];
    const R = ROOMS[index], { RX, RZ } = R;
    const path = new THREE.CatmullRomCurve3(R.pts.map(([x, z]) => new THREE.Vector3(x, 0, z)), true, 'centripetal'); path.arcLengthDivisions = 1200;
    const LONG = path.getLength(), seg = LONG / N, way = path.getSpacedPoints(N).slice(0, N).map(p => ({ x: p.x, z: p.z }));
    way.forEach((p, i) => { const a = way[(i + N - 2) % N], b = way[(i + 2) % N], d = hypot(b.x - a.x, b.z - a.z); p.tx = (b.x - a.x) / d; p.tz = (b.z - a.z) / d; p.h = Math.atan2(p.tx, p.tz); });
    way.forEach((p, i) => { let c = 0; for (let k = -10; k < 10; k++) c += wrap(way[(i + k + 1 + N) % N].h - way[(i + k + N) % N].h); p.c = c / (20 * seg); });      // 굽은 정도 (1/m)
    const at = s => way[((Math.round(s) % N) + N) % N];
    /* 가장 가까운 길의 자리: [from에서 몇 칸, 거리] */
    const near = (x, z, from = 0, span = N) => { let b = 0, bd = 1e9; for (let k = -span; k <= span; k++) { const p = way[(from + k + N * 4) % N], d = (p.x - x) ** 2 + (p.z - z) ** 2; if (d < bd) { bd = d; b = k; } } return [b, sqrt(bd)]; };
    const spot = (x, z) => (near(x, z, 0, N / 2)[0] + N) % N;

    const ramps = R.ramps.map(([x, z, len, up, art = 'book']) => { const i = spot(x, z), p = way[i]; return { i, x: p.x, z: p.z, h: p.h, len, w: HW * 2.1, up, art }; });
    const pads = R.pads.map(([x, z]) => spot(x, z)), puddles = R.puddles || [], rugs = R.rugs;
    /* 그 자리의 바닥 높이: 깔개와 점프대 */
    const floorY = (x, z) => {
        let y = 0;
        for (const r of rugs) { const e = min(r.w / 2 - abs(x - r.x), r.d / 2 - abs(z - r.z)); if (e > 0) y = max(y, min(1, e / .02) * r.y); }
        for (const r of ramps) { const dx = x - r.x, dz = z - r.z, f = dx * sin(r.h) + dz * cos(r.h), s = dx * cos(r.h) - dz * sin(r.h); if (abs(s) < r.w / 2 && f > -r.len / 2 && f < r.len / 2) y = max(y, r.up * (f / r.len + .5)); }
        return y;
    };
    const wet = (x, z) => puddles.some(([px, pz, a, b, t]) => { const dx = x - px, dz = z - pz, u = dx * cos(t) - dz * sin(t), v = dx * sin(t) + dz * cos(t); return (u / a) ** 2 + (v / b) ** 2 < 1; });

    /* 부딪히는 것: 둥근 것 [x, z, 반지름, 높이], 네모난 것 [x, z, 폭, 깊이, 각, 높이] */
    const round = [], square = [];
    for (const [k, x, z, w, d, h, a, , up = 0] of R.furn) {
        if (up > .2 || k === 'tv') continue;
        const leg = (dx, dz, r, hh = h) => round.push([x + dx * cos(a) + dz * sin(a), z - dx * sin(a) + dz * cos(a), r, hh]), four = (lx, lz, r) => { for (const i of [-1, 1]) for (const j of [-1, 1]) leg(i * lx, j * lz, r); };
        if (k === 'table' || k === 'coffee' || k === 'desk') four(w / 2 - .07, d / 2 - .07, .028);
        else if (k === 'chair') four(.19, .2, .024);
        else if (k === 'lamp') { leg(0, 0, .15, .06); leg(0, 0, .02); } else if (k === 'plant') leg(0, 0, w * .34);
        else square.push([x, z, w, d, a, h]);
    }
    const statue = R.statue; for (const [k, x, z, , , r, h] of statue) round.push([x, z, r, h, k]);
    const movers = R.movers.map(m => ({ ...m, at: MOVERS[m.kind](m) }));
    let now = movers.map(m => m.at(0));
    const move = t => { now = movers.map(m => m.at(t)); };
    /* 그 자리에서 가장 깊이 부딪힌 것: [밀어내는 방향 x, z, 깊이, 움직이는 것의 갈래, 세워 둔 것의 이름]. calm: 움직이는 것은 그냥 지나감 */
    const hits = (x, z, y, Q, calm) => {
        let best = null; const put = (nx, nz, m, mover, statue) => { if (m > 0 && (!best || m > best[2])) best = [nx, nz, m, mover, statue]; };
        for (const [a, b, r, h, k] of round) { if (y > h) continue; const dx = x - a, dz = z - b, d = hypot(dx, dz); if (d < r + Q && d > 1e-5) put(dx / d, dz / d, r + Q - d, null, k); }
        for (const [a, b, w, dd, t, h] of square) { if (y > h) continue; const dx = x - a, dz = z - b, c = cos(t), s = sin(t), lx = dx * c - dz * s, lz = dx * s + dz * c, px = w / 2 + Q - abs(lx), pz = dd / 2 + Q - abs(lz); if (px > 0 && pz > 0) { const [nx, nz, m] = px < pz ? [sign(lx) || 1, 0, px] : [0, sign(lz) || 1, pz]; put(nx * c + nz * s, -nx * s + nz * c, m); } }
        if (!calm) for (let i = 0; i < now.length; i++) for (const o of now[i]) { if (y > o.h) continue; const dx = x - o.x, dz = z - o.z, d = hypot(dx, dz); if (d < o.r + Q && d > 1e-5) put(dx / d, dz / d, o.r + Q - d, movers[i].kind); }
        put(1, 0, -RX + Q - x); put(-1, 0, x - RX + Q); put(0, 1, -RZ + Q - z); put(0, -1, z - RZ + Q); return best;
    };

    /* 건드리면 날아가는 것: {k, s 크기, w 폭, c 색, x, y, z, a} */
    const things = []; {
        let n = 41; const r = () => (n = (n * 16807) % 2147483647) / 2147483647; for (let i = 0; i < 9; i++) r();
        const side = (i, off) => { const p = at(i); return [p.x + p.tz * off, p.z - p.tx * off, p.h]; };
        const put = {
            one: (k, s, x, z, a) => things.push({ k, s, x, z, y: s * (k === 'block' || k === 'lemon' ? .5 : .42), a }),
            /* 길 (x, z)의 옆 off에 세 층으로 쌓은 여섯 개 */
            pyramid(x, z, off, s, k = 'block') { const [px, pz, a] = side(spot(x, z), off), h = k === 'soap' ? .5 : k === 'lemon' ? .82 : 1; for (const [i, y] of [[-1, 0], [0, 0], [1, 0], [-.5, 1], [.5, 1], [0, 2]]) things.push({ k, s, x: px + cos(a) * i * s * 1.12, z: pz - sin(a) * i * s * 1.12, y: s * h * (.5 + y), a: a + (r() - .5) * .16, up: y }); },
            stack(k, s, x, z, off, n2) { const [px, pz, a] = side(spot(x, z), off); for (let i = 0; i < n2; i++) things.push({ k, s, x: px + cos(a) * (i - 1) * s * .7, z: pz - sin(a) * (i - 1) * s * .7, y: s / 2, a: a + (r() - .5) * .5 }); },
            /* 볼링 핀처럼 세 줄 여섯 개. 길 가장자리에 걸쳐서 스치면 쓰러짐 */
            pins(k, s, x, z) { const [px, pz, a] = side(spot(x, z), .3); for (let i = 0; i < 3; i++) for (let j = 0; j <= i; j++) { const u = (j - i / 2) * s * .62, v = i * s * .55; things.push({ k, s, x: px + cos(a) * (v) + sin(a) * u, z: pz - sin(a) * (v) + cos(a) * u, y: s / 2, a: r() * 6 }); } },
            /* 길을 비스듬히 막아 선 도미노 */
            domino(x, z, n2, from) { const i0 = spot(x, z) + from; for (let j = 0; j < n2; j++) { const [px, pz, a] = side(i0 + j * 1.35, HW * .95 - j * .055); things.push({ k: 'domino', s: .085, w: .044, c: RAINBOW[j % 6], x: px, z: pz, y: .0425, a: a + .5 }); } },
        };
        R.toys(null, put);
    }
    /* 출발하는 자리: i번째 줄, 길 가운데에서 옆으로 o */
    const slot = (i, o) => { const s = R.start - 9 - i * 7, p = at(s); return { x: p.x + p.tz * o, z: p.z - p.tx * o, h: p.h, s }; };
    return made[index] = { index, RX, RZ, LONG, seg, way, at, near, spot, START: R.start, ramps, pads, puddles, rugs, floorY, wet, round, square, statue, movers, move, get now() { return now; }, hits, things, slot, furn: R.furn, look: R.look };
}

/* 컴퓨터 유령이 꼭 goal초에 들어오게 하는 달리기: 0.05초마다의 길 자리. 굽은 곳에서는 느려짐 */
export function paceOf(T, s0, goal) {
    const DT = .05, long = LAPS * N + T.START - s0;
    const run = V => { const out = [0]; let s = 0, v = 0, t = 0; while (s < long && t < 200) { const c = max(abs(T.at(s0 + s + 8).c), abs(T.at(s0 + s + 18).c)), want = V * (1 - min(.24, c * .13)) * (1 + .02 * sin(t * .7 + s0)); v = lerp(v, want, ease(1.6, DT)); const d = v * DT / T.seg; if (s + d >= long) return [out, t + DT * (long - s) / d]; s += d; t += DT; out.push(s); } return [out, t]; };
    let lo = .8, hi = 5; for (let i = 0; i < 22; i++) { const m = (lo + hi) / 2; if (run(m)[1] > goal) lo = m; else hi = m; }
    const [list] = run(hi), tail = list.length > 1 ? list.at(-1) - list.at(-2) : 1;
    return t => { const f = t / DT, i = Math.floor(f); return s0 + (t <= 0 ? 0 : i + 1 < list.length ? lerp(list[i], list[i + 1], f - i) : list.at(-1) + (f - list.length + 1) * tail); };
}
