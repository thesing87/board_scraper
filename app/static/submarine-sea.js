// 게임 '심해 잠수정'의 바다 네 곳: 바닥 모양, 놓이는 것, 부딪히는 자리, 생물과 보물이 나오는 자리.
// 좌표는 m, 그 바다의 맨 위가 y = 0, 배(기지)는 (0, 0), 앞쪽(-z)으로 갈수록 깊어짐. 지형과 놓이는 것은 늘 같고, 생물과 보물은 잠수마다 다름
import { KINDS, SEAS, inSea } from '/submarine-rules.js';

const { sin, cos, min, max, abs, PI, hypot, round } = Math;
export const clamp = (v, a, b) => v < a ? a : v > b ? b : v, lerp = (a, b, t) => a + (b - a) * t;
export const step = (a, b, v) => { const t = clamp((v - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
export function rng(s) { return () => ((s = Math.imul(s ^ s >>> 15, 1 | s) + 0x6D2B79F5 | 0, s ^ s >>> 14) >>> 0) / 4294967296; }
export const hash = (x, z) => { const s = sin(x * 127.1 + z * 311.7) * 43758.5453; return s - Math.floor(s); };
function noise(x, z) {
    const i = Math.floor(x), j = Math.floor(z), u = step(0, 1, x - i), v = step(0, 1, z - j);
    return lerp(lerp(hash(i, j), hash(i + 1, j), u), lerp(hash(i, j + 1), hash(i + 1, j + 1), u), v) * 2 - 1;
}
const edge = (d, x, z) => -lerp(d, 2, max(step(74, 100, abs(x)), step(24, 46, z), step(-150, -172, z)));      // 가장자리는 벽

/* ───────── 바닥: (x, z) → y (음수) ───────── */
const WRECK = { x: -34, z: -80 }, winding = z => sin(z * .032) * 24;      // 골짜기의 가운데
const FLOOR = {
    reef(x, z) {
        const w = noise(x * .03 + 7, z * .03) * 9;                        // 절벽 선이 구불구불하게
        let d = 12 + 15 * step(8, -58, z + w) + 12 * step(-62, -76, z + w) + 24 * step(-98, -114, z + w * 1.3);
        d += noise(x * .045, z * .045) * 3.2 + noise(x * .11 + 40, z * .11) * 1.1;
        return edge(lerp(d, 39, step(17, 8, hypot(x - WRECK.x, z - WRECK.z))), x, z);
    },
    city(x, z) {                                                          // 반듯한 층계 네 층, 바깥쪽은 언덕
        const out = step(30, 58, abs(x)), n = noise(x * .05, z * .05) * 3 + noise(x * .12 + 9, z * .12);
        return edge(14 + 10 * step(-15, -23, z) + 12 * step(-61, -70, z) + 21 * step(-102, -113, z) - out * 7 + n * lerp(.12, 1.1, out), x, z);
    },
    fire(x, z) {                                                          // 구불구불한 골짜기, 양쪽은 가파른 벽
        const w = 16 + 6 * sin(z * .05 + 1) + noise(x * .06, z * .06) * 4, base = 17 + 14 * step(0, -46, z) + 13 * step(-64, -80, z) + 17 * step(-104, -120, z);
        return edge(max(9, base - 21 * step(w, w + 9, abs(x - winding(z)))) + noise(x * .07 + 3, z * .07) * 2.2 + noise(x * .19, z * .19) * .7, x, z);
    },
    bone(x, z) {                                                          // 넓은 모래 언덕, 끝은 깊은 구덩이
        const w = noise(x * .025 + 2, z * .025) * 10;
        return edge(17 + 11 * step(4, -40, z + w) + 11 * step(-52, -72, z + w) + 22 * step(-98, -116, z + w) + noise(x * .04 + 5, z * .04) * 3.8 + noise(x * .1, z * .1) * 1.2, x, z);
    },
};

/* 무너진 신전 모델에서 잰, 기둥과 지붕의 부딪히는 자리 (크기 1일 때 옆, 위, 앞, 반지름) */
const GATE = (".19,.2,.08,.19,.32,.08,.18,.19,-.08,-.2,.17,-.07,.19,.19,-.19,.17,.46,-.3,.18,.32,-.09,-.06,.16,-.2,.07,.17,-.19,.07,.59,-.31,.18,.33,-.31,.19,.19,-.32,.3,.18,.07,-.08,.16,.2,-.06,.59,-.31,.19,.19,.32,.16,.46,-.17,-.3,.73,-.2,.18,.16,.19,-.05,.2,.3,-.31,.71,.18,-.19,.59,-.3,.19,.33,.33,.18,.57,.32,-.06,.6,.32,-.07,.18,-.06,.07,.15,.2,.06,.58,.31,-.19,.16,-.19,-.3,.71,.07,-.21,.7,-.32,.18,.45,.33,-.07,.17,.07,-.2,.59,.32,.3,.18,-.08,-.18,.18,-.3,.08,.33,-.2,-.19,.15,.08,-.29,.72,-.07,-.04,.32,.31,-.3,.18,.33,-.04,.45,.31,-.29,.7,.33,-.06,.32,-.3,-.29,.59,-.2,-.06,.11,-.32,-.29,.45,-.09,-.2,.11,.32,-.3,.59,-.06,-.23,.33,.32,-.19,.33,-.29,.07,.13,.07,-.07,.46,-.29,-.29,.59,.19,-.19,.45,-.29,-.3,.58,-.31,.06,.11,-.3,-.3,.32,-.09,-.23,.45,.31,.28,.43,.09,-.3,.19,-.31,-.2,.11,.2,-.3,.32,-.3,-.24,.6,.07,.06,.13,-.06,-.3,.11,-.05,-.3,.45,-.3,.29,.11,-.32,.28,.33,-.14,-.29,.2,.16,-.29,.33,.1,.19,.11,.42,-.29,.45,.1,.28,.11,-.19,-.24,.81,.05,-.29,.11,.05,-.29,.12,-.21").split(',').reduce((a, v, i) => { i % 3 ? a.at(-1).push(+v) : a.push([+v]); return a; }, []).map(b => [...b, .07]);

/* ───────── 바다 하나 만들기 ───────── */
/* 돌려주는 것
   place: {모양 이름: [{x, y, z, s 크기, sy 높이, a 도는 각, lean 기울기}]} 여럿 놓는 것
   solid: [[x, y, z, 반지름]] 부딪히는 공, vents: [{x, y, z, r, h}] 뜨거운 물기둥, glows: [[x, y, z, 크기, 색]] 은은한 빛, start: 보물 자리 따위 */
export function makeSea(index) {
    const { id } = SEAS[index], floorAt = FLOOR[id], place = {}, solid = [], vents = [], glows = [], keep = [];     // keep: 다른 것을 놓지 않을 자리 [x, z, r]
    const r = rng(20261224 + index * 77), slope = (x, z) => hypot(floorAt(x + 1, z) - floorAt(x - 1, z), floorAt(x, z + 1) - floorAt(x, z - 1)) / 2;
    const put = (k, x, y, z, s, sy = s, a = r() * PI * 2, lean = 0) => { (place[k] ||= []).push({ x, y, z, s, sy, a, lean }); };
    const spot = (n, lo, hi, f, steep = .55) => {
        for (let guard = n * 60; n && guard--;) {
            const x = (r() - .5) * 176, z = 30 - r() * 184, y = floorAt(x, z);
            if (-y < lo || -y > hi || slope(x, z) > steep || hypot(x, z) < 9 || keep.some(([kx, kz, kr]) => hypot(x - kx, z - kz) < kr)) continue;
            if (f(x, y, z) !== false) n--;
        }
    };
    const rocks = (n, s0 = 1.8, s1 = 5) => spot(n, 9, 68, (x, y, z) => { const s = s0 + r() * r() * s1; put('rock', x, y - s * .14, z, s); solid.push([x, y + s * .22, z, s * .43]); }, .9);
    const spires = (n, lo = 18) => spot(n, lo, 68, (x, y, z) => { const s = 8 + r() * 9; put('spire', x, y - s * .05, z, s); for (let i = 0; i < 4; i++) solid.push([x, y + s * (.12 + i * .22), z, s * (.23 - i * .045)]); }, .9);
    const corals = (n, lo, hi) => spot(n, lo, hi, (x, y, z) => {          // 산호는 모여 자람
        for (let i = 0; i < 5; i++) {
            const a = r() * PI * 2, d = i ? 1.4 + r() * 3.4 : 0, px = x + cos(a) * d, pz = z + sin(a) * d, py = floorAt(px, pz), s = 1.1 + r() * 1.7;
            put(r() < .5 ? 'coral1' : 'coral2', px, py - .12, pz, s);
            if (s > 2) solid.push([px, py + s * .3, pz, s * .3]);
        }
    });
    const kelp = (n, lo, hi) => spot(n, lo, hi, (x, y, z) => { for (let i = 0; i < 6; i++) { const px = x + (r() - .5) * 5, pz = z + (r() - .5) * 5, s = 3.2 + r() * 4.6; put('kelp', px, floorAt(px, pz) - .1, pz, .9 + r() * .4, s); } });
    /* 큰 것 하나를 놓고, 그 안에서의 자리로 부딪히는 공을 더함: balls = [[옆, 위, 앞, 반지름]] (크기 1일 때) */
    const big = (k, x, z, s, a, balls, sink = .02, room = .6) => {
        const y = floorAt(x, z) - s * sink;
        put(k, x, y, z, s, s, a);
        for (const [bx, by, bz, br] of balls) solid.push([x + (bx * cos(a) + bz * sin(a)) * s, y + by * s, z + (bz * cos(a) - bx * sin(a)) * s, br * s]);
        keep.push([x, z, s * room]);
    };
    let legend, chests, stay;                                              // 전설의 보물 자리, 정해진 상자 자리, 사나운 생물이 도는 자리
    if (id === 'reef') {
        for (const [t, h, R] of [[-8, 2.6, 3], [-4, 2.6, 3.6], [0, 2.2, 3.4], [4, 2.6, 3.6], [8, 3, 3]]) solid.push([WRECK.x + t * cos(.5), -39 + h, WRECK.z - t * sin(.5), R]);
        put('wreck', WRECK.x, -39.9, WRECK.z, 25, 25, .5);
        keep.push([WRECK.x, WRECK.z, 15]);
        rocks(46); spires(20); corals(26, 11, 34); kelp(34, 10, 30);
        legend = [24, -128]; chests = [[WRECK.x + 8, WRECK.z + 8]];
        stay = [[WRECK.x + 6, -31, WRECK.z + 4], [16, -52, -122]];
    } else if (id === 'city') {
        const house = GATE;
        big('gate', 0, -84, 27, 0, house, .02, .62);
        for (const [x, z, s, a] of [[-27, -40, 17, .5], [28, -44, 18, -.45], [-34, -88, 16, .9], [36, -92, 17, -.8], [26, -4, 14, -.7]]) big('gate', x, z, s, a, house);
        const man = [[0, .16, 0, .2], [0, .44, 0, .22], [0, .74, 0, .15]];
        for (const [x, z, s, a] of [[-15, -58, 11, .45], [15, -58, 11, -.45], [-17, -118, 16, .7], [17, -118, 16, -.7]]) big('statue', x, z, s, a, man);
        for (let z = -9; z > -104; z -= 8.5) for (const side of [-1, 1]) {      // 큰길 양쪽의 기둥. 더러는 부러지거나 쓰러짐
            if (r() < .16 || abs(z + 84) < 16 || abs(z + 58) < 5) continue;
            const x = side * (9.5 + r() * .6), y = floorAt(x, z), h = 9 + r() * 2, cut = r() < .34 ? .35 + r() * .4 : 1;
            put('column', x, y - (1 - cut) * h - .1, z, h, h, r() * PI * 2);
            for (let q = .8; q < h * cut; q += 1.6) solid.push([x, y + q, z, 1.15]);
            keep.push([x, z, 3]);
        }
        keep.push([0, -40, 7], [0, -128, 8]);
        spot(30, 13, 66, (x, y, z) => { const s = 3 + r() * 4.5; put('block', x, y - s * .06, z, s); solid.push([x, y + s * .26, z, s * .42]); });
        rocks(16); corals(12, 13, 40); kelp(16, 12, 34);
        legend = [0, -128]; chests = [[0, -99], [-31, -52]];
        stay = [[-22, -24, -62], [6, -48, -118]];
    } else if (id === 'fire') {
        const hot = [];
        for (let i = 0, guard = 900; i < 17 && guard--;) {                 // 굴뚝은 골짜기 바닥에
            const z = -12 - r() * 126, x = winding(z) + (r() - .5) * 24, y = floorAt(x, z);
            if (slope(x, z) > .7 || hypot(x - winding(-130), z + 130) < 9 || hot.some(h => hypot(x - h[0], z - h[1]) < 11)) continue;
            const s = 6 + r() * 5; hot.push([x, z, s]); i++;
            big('vent', x, z, s, r() * 6.28, [[0, .15, 0, .3], [0, .45, 0, .2], [0, .75, 0, .16]], .05, .55);
            vents.push({ x, y: y + s * .92, z, r: s * .2 + .5, h: 15 });
            glows.push([x, y + s * .16, z, s * 2.1, '#ff6a1c'], [x, y + s * .98, z, s * .9, '#ff9a4a']);
        }
        for (const [hx, hz, hs] of hot) for (let i = 0; i < 2; i++) { const a = r() * 6.28, d = hs * .5 + 1.5 + r() * 2, x = hx + cos(a) * d, z = hz + sin(a) * d, s = 2 + r() * 1.6; put('tube', x, floorAt(x, z) - .15, z, s); solid.push([x, floorAt(x, z) + s * .4, z, s * .36]); }
        keep.push([winding(-130), -130, 9]);
        spot(26, 12, 68, (x, y, z) => { const s = 3 + r() * r() * 6; put('crystal', x, y - s * .06, z, s); solid.push([x, y + s * .3, z, s * .36]); glows.push([x, y + s * .5, z, s * 1.7, r() < .5 ? '#8f6bff' : '#5aa2ff']); }, .8);
        rocks(38); spires(16, 14);
        legend = [winding(-130), -130]; chests = [[winding(-70) + 9, -70]];
        stay = [[winding(-96), -36, -96]];
    } else {
        const tunnel = []; for (let i = -3; i <= 3; i++) { const q = i * .13; tunnel.push([q, .1, -.27, .045], [q, .1, .27, .045], [q, .26, -.25, .045], [q, .26, .25, .045], [q, .38, 0, .06]); }      // 안으로 지나갈 수 있는 갈비뼈 굴
        for (const [x, z, s, a] of [[-16, -34, 28, .5], [26, -58, 30, -.9], [-38, -84, 30, 1.2], [8, -92, 27, .2], [48, -104, 24, 2.2]]) {
            big('ribs', x, z, s, a + PI / 2, tunnel, .02, .55);
            const hx = x + sin(a) * s * .72, hz = z + cos(a) * s * .72, hs = s * .5; if (hz < 20) big('skull', hx, hz, hs, a + PI / 2, [[.3, .14, 0, .16], [.05, .14, 0, .17], [-.2, .12, 0, .13]], .02, .5);
        }
        keep.push([-6, -130, 9]);
        spot(34, 13, 68, (x, y, z) => { for (let i = 0; i < 3; i++) { const a = r() * 6.28, d = i ? 1 + r() * 2.6 : 0, px = x + cos(a) * d, pz = z + sin(a) * d, s = 1.4 + r() * 2; put('anem', px, floorAt(px, pz) - .1, pz, s); if (!i) glows.push([px, floorAt(px, pz) + s * .55, pz, s * 2.6, r() < .6 ? '#38ffe0' : '#ff5ad0']); } });
        rocks(38, 2.2, 6); spires(14);
        legend = [-6, -130]; chests = [[-16, -34], [8, -92]];              // 갈비뼈 굴 안
        stay = [[2, -46, -116]];
    }

    /* 부딪히면 밖으로 밀어내고 부딪힌 세기를 돌려줌 */
    const hit = (p, R) => {
        let bump = 0; const y = floorAt(p.x, p.z) + R;
        if (p.y < y) { bump = y - p.y; p.y = y; }
        for (const [x, sy, z, rad] of solid) {
            const dx = p.x - x, dy = p.y - sy, dz = p.z - z, m = rad + R; if (dx > m || dx < -m || dz > m || dz < -m) continue;
            const d = hypot(dx, dy, dz);
            if (d < m && d > .001) { const k = (m - d) / d; p.x += dx * k; p.y += dy * k; p.z += dz * k; bump = max(bump, m - d); }
        }
        return bump;
    };
    /* 잠수정(p)과 카메라(c) 사이에 바위가 끼면 카메라를 바위 앞으로 당김 */
    const clearView = (p, c) => {
        const x = c.x - p.x, y = c.y - p.y, z = c.z - p.z, L = hypot(x, y, z); let k = 1;
        for (const [sx, sy, sz, rad] of solid) {
            const ax = sx - p.x, ay = sy - p.y, az = sz - p.z, R = rad * .92, t = (ax * x + ay * y + az * z) / L; if (t <= 0 || t > L + R) continue;
            const q = ax * ax + ay * ay + az * az - t * t, e = q < R * R ? t - Math.sqrt(R * R - q) : 99; if (e > .4) k = min(k, max(.5, (e - .4) / L));
        }
        for (const m of [1, .8, .62, .46]) {                              // 사이에 언덕이 끼면 넘어다보게 올리고, 너무 높이 올려야 하면 가까이 당김
            const q = min(k, m); let top = p.y + y * q + (1 - q) * .9;
            for (const t of [.2, .35, .5, .75, 1]) top = max(top, p.y + (floorAt(p.x + x * q * t, p.z + z * q * t) + .5 + t * .6 - p.y) / t);
            if (top > p.y + 5.5 && m > .46) continue;
            c.set(p.x + x * q, min(top, p.y + 8, -.7), p.z + z * q); break;
        }
    };

    /* 이번 잠수의 물고기·보물·해파리·큰 생물 자리 (글자와 수만, 3D는 submarine-view.js). n이 같으면 늘 같음 */
    const live = n => {
        const q = rng(n * 7919 + 11 + index * 131), fish = [], loot = [], jelly = [], bigs = [], ks = inSea(index);
        const water = (lo, hi, over) => { for (let i = 0; i < 500; i++) { const x = (q() - .5) * 130, z = 8 - q() * 148, y = floorAt(x, z); if (-y > lo && -y < hi && hypot(x, z) > 14 && (id !== 'fire' || abs(x - winding(z)) < 24) && !solid.some(s => hypot(x - s[0], y + over + 1 - s[1], z - s[2]) < s[3] + 1.6)) return { x, y: y + over, z }; } return { x: 0, y: -9, z: -20 }; };
        ks.filter(k => KINDS[k].n).forEach((k, order) => {
            const K = KINDS[k]; let i = 0;
            for (let s = 0; s < K.schools; s++) {
                const near = order < 2 && s === 0, nx = order ? 12 : -9, over = K.low ? .4 : 3 + q() * 3;      // 첫 두 가지는 배 가까이에 한 무리씩
                const home = near ? { x: nx, y: floorAt(nx, -26) + (K.low ? .4 : 4.5), z: -26 } : water(K.lo, K.hi, over), school = { home, a: q() * 9 };
                for (let j = 0; j < K.n; j++) {
                    const size = round(100 * min(1, (q() + q() + q()) / 3 * 1.25 * (q() < .06 ? 1.6 : 1))), spread = K.len > 1.7 ? 7 : 5;     // 아주 큰 것은 드물게
                    fish.push({ k, i: i++, school, size, s: K.len * (.8 + size * .004), o: [(q() - .5) * spread, (q() - .5) * (K.low ? .3 : 2.4), (q() - .5) * spread], t: q() * 9 });
                }
            }
        });
        const lay = (k, x, z) => { const top = k === SEAS[index].legend; loot.push({ k, x, y: floorAt(x, z) + (top ? KINDS[k].len * .46 : -.1), z, a: top ? .3 : q() * 6, tilt: top ? -.3 : (q() - .5) * .5, size: 50 }); };
        const rest = ks.filter(k => !KINDS[k].n), [common, chest] = rest;
        for (const [lo, hi, c] of [[12, 22, 3], [22, 32, 3], [34, 45, 2]]) for (let i = 0; i < c; i++) { const p = water(lo, hi, 0); lay(common, p.x, p.z); }
        const fixed = chests[n % chests.length]; lay(chest, ...fixed);
        for (const [lo, hi] of [[22, 34], [50, 66]]) { const p = water(lo, hi, 0); lay(chest, p.x, p.z); }
        lay(SEAS[index].legend, ...legend);
        for (let i = 0; i < 9; i++) { const p = water(18, 48, 5 + q() * 5); jelly.push({ ...p, t: q() * 9, s: 1.7 + q() }); }
        const angry = { reef: 'shark', city: 'hammer', fire: 'gsquid', bone: 'levi' }[id];
        stay.forEach((h, i) => bigs.push({ k: angry, home: h, a: i * 2, wide: angry === 'levi' ? 20 : 15 }));
        if (id === 'reef') { bigs.push({ k: 'turtle', home: [10, -9, -34], a: 1, wide: 17 }, { k: 'turtle', home: [-26, -15, -52], a: 4, wide: 14 }); }
        if (id === 'city') bigs.push({ k: 'whale', home: [0, -8, -66], a: 2.4, wide: 34 });
        return { fish, loot, jelly, bigs };
    };
    return { index, id, floorAt, place, solid, vents, glows, hit, clearView, live, legend };
}
