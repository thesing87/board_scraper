// 3D 인테리어의 집 밖 동네 (걸어 보기에서만): 우리 집 지붕·마당·울타리·데크, 앞길, 이웃집(겉모습만), 연못 공원·벤치·그네
// - townPlan(): 도면만 보고 자리를 정함 (그리지 않음). 같은 도면이면 누구에게나 같은 동네. 부딪히는 것·앉는 자리도 여기서 나옴
// - buildTown(): 그 자리대로 그림. 재질이 같은 것은 한데 모아 휴대폰에서도 가볍게
// 재는 법: 집 가운데가 0, +x가 현관 앞쪽인 좌표(m)로 놓고 통째로 90°씩 돌림. 밖으로 내주는 값은 도면 좌표(cm)
import * as THREE from '/vendor/three/three.module.min.js';
import * as ART from '/interior-art.js';
import { M, bx, cyl, rng } from '/interior-furniture.js';
import { swingAt } from '/interior-pose.js';

const FRONT = 4.8, SIDE = 3, BACK = 5.6;           // 마당 깊이: 앞·옆·뒤
const WALK = 1.8, ROAD = 5.4, PARK = 16, PARK_D = 14;   // 보도·찻길 너비, 공원 길이·깊이
const GATE = 0.85;                                 // 대문 너비의 반
export const SWING_H = 2.2, SEAT_H = 0.45;

// H: { w, d (cm), rooms: [{x, z, w, d}], eave (cm, 처마 높이), exits: [{x, z (문 바깥 면 가운데), n: 바깥 방향}] 나갈 문 (첫째가 현관) }
export function townPlan(H) {
  const ex = H.exits[0], [dx, dz] = ex ? ex.n : [0, 1], c = dx, s = -dz, W = H.w / 100, D = H.d / 100;
  const cm = (u, v) => [(u * c + v * s + W / 2) * 100, (-u * s + v * c + D / 2) * 100], face = (u, v) => { const x = u * c + v * s, z = -u * s + v * c; return Math.atan2(-x, -z); };
  const loc = (x, z) => { const X = x / 100 - W / 2, Z = z / 100 - D / 2; return [X * c - Z * s, X * s + Z * c]; };
  const locRect = q => { const a = loc(q.x, q.z), b = loc(q.x + q.w, q.z + q.d); return [Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.max(a[0], b[0]), Math.max(a[1], b[1])]; };
  const box = ([u0, v0, u1, v1]) => { const a = cm(u0, v0), b = cm(u1, v1); return { x0: Math.min(a[0], b[0]), x1: Math.max(a[0], b[0]), z0: Math.min(a[1], b[1]), z1: Math.max(a[1], b[1]) }; };
  const A = (dx ? W : D) / 2, B = (dx ? D : W) / 2, rooms = H.rooms.map(locRect), exits = H.exits.map(e => loc(e.x, e.z));
  const [eu, ev] = ex ? exits[0] : [A, 0];
  const wallU = v => { const l = rooms.filter(r => v > r[1] - 0.05 && v < r[3] + 0.05).map(r => r[2]); return (l.length ? Math.max(...l) : A) + 0.15; };   // 그 자리 집 앞면
  const yard = [-A - BACK, -B - SIDE, A + FRONT, B + SIDE], S1 = yard[2] + 0.2, R0 = S1 + WALK, R1 = R0 + ROAD, S2 = R1 + WALK;   // 보도 안쪽 · 찻길 · 건너편 보도 끝
  const park = [S1 - PARK_D, yard[3] + 0.3, S1 - 0.1, yard[3] + 0.3 + PARK], pc = (park[1] + park[3]) / 2, ends = [yard[1] - 13, park[3] + 8];
  const solids = [], rounds = [], seats = [], keep = [], put = (r, k = true) => { solids.push(r); if (k) keep.push(r); return r; };
  const ring = (u, v, r) => { const p = cm(u, v); rounds.push({ x: p[0], z: p[1], r: r * 100 }); };
  const seat = (key, a, u, v, fu, fv, y, icon, name = '앉기') => { const p = cm(u, v); seats.push({ key: 't:' + key, item: null, town: true, kind: 'sit', a, x: Math.round(p[0] * 10) / 10, z: Math.round(p[1] * 10) / 10, yaw: face(fu, fv), y, icon, name }); };
  const T = { A, B, eu, ev, yard, S1, R0, R1, S2, park, pc, ends, rooms, eave: H.eave / 100, turn: Math.atan2(s, c), fences: [], rails: [], benches: [], lamps: [], trees: [], houses: [], swings: [], exits, cm, loc };

  // 마당: 울타리(대문은 현관과 마주 봄) · 벤치 · 데크와 파라솔
  const fence = (u0, v0, u1, v1, kind = 'fences') => { if (Math.hypot(u1 - u0, v1 - v0) < 0.3) return; T[kind].push([u0, v0, u1, v1]); put([Math.min(u0, u1) - 0.05, Math.min(v0, v1) - 0.05, Math.max(u0, u1) + 0.05, Math.max(v0, v1) + 0.05], false); };
  fence(yard[2], yard[1], yard[2], ev - GATE); fence(yard[2], ev + GATE, yard[2], yard[3]);
  fence(yard[0], yard[1], yard[2], yard[1]); fence(yard[0], yard[3], yard[2], yard[3]); fence(yard[0], yard[1], yard[0], yard[3]);
  keep.push([eu, ev - 0.9, S2, ev + 0.9]);
  const side = yard[3] - ev >= ev - yard[1] ? 1 : -1, nearExit = (v, r) => exits.some((e, i) => i && Math.abs(e[1] - v) < r && e[0] > 0);
  const dv = ev + side * Math.min(4.7, (side > 0 ? yard[3] - ev : ev - yard[1]) - 2.1);
  if (Math.abs(dv - ev) > 2.7) {
    T.deck = [A + 0.9, dv - 1.75, A + 4.3, dv + 1.75]; keep.push(T.deck); T.table = [A + 2.7, dv]; ring(...T.table, 0.5);
    [[-1, 0], [0.35, -0.94], [0.35, 0.94]].forEach(([u, v], i) => { const p = [T.table[0] + u * 0.95, T.table[1] + v * 0.95]; ring(...p, 0.18); seat('d' + i, 'chair', ...p, -u, -v, 45, '⛱️'); });
    T.stools = [[-1, 0], [0.35, -0.94], [0.35, 0.94]].map(([u, v]) => [T.table[0] + u * 0.95, T.table[1] + v * 0.95]);
  }
  const bench = (key, u, v, fu, fv) => {
    T.benches.push([u, v, Math.atan2(fu, fv)]); put(fu ? [u - 0.28, v - 0.86, u + 0.28, v + 0.86] : [u - 0.86, v - 0.28, u + 0.86, v + 0.28]);
    for (const k of [-0.42, 0.42]) seat(key + (k > 0 ? 1 : 0), 'chair', u + (fu ? fu * 0.02 : k), v + (fu ? k : fv * 0.02), fu, fv, 46, '🪑');
  };
  for (const bv of [ev - side * 2.5, ev + side * 2.2]) if (bv > yard[1] + 1.2 && bv < yard[3] - 1.2 && !nearExit(bv, 1.7) && (!T.deck || Math.abs(bv - dv) > 2.8)) { T.yardBench = bv; bench('y', wallU(bv) + 0.5, bv, 1, 0); break; }

  // 길: 가로등 · 막아 둔 양 끝 · 이웃집 (길 건너, 이쪽 이웃, 길 끝에서 마주 보는 집)
  keep.push([S1 - 0.1, ends[0] - 30, S2 + 0.1, ends[1] + 30]);
  for (const v of ends) put([S1, v - 0.2, S2, v + 0.2], false);
  fence(S2 + 0.12, ends[0], S2 + 0.12, ends[1], 'rails'); fence(S1 - 0.1, ends[0], S1 - 0.1, yard[1], 'rails'); fence(S1 - 0.1, park[3], S1 - 0.1, ends[1], 'rails');
  for (let v = ends[0] + 4, i = 0; v < ends[1] - 1; v += 12, i++) for (const [u, w] of [[R0 - 0.25, v], [R1 + 0.25, v + 6]]) if (w < ends[1] - 1 && Math.abs(w - ev) > 2) { T.lamps.push([u, w]); ring(u, w, 0.08); }
  const LOOK = [   // 벽 · 지붕 · 문 번호 · 2층 · 용마루가 길과 나란한지
    ['#efe3cd', '#6b7885', 0, 1, 1], ['#dbe5e6', '#a8614a', 1, 0, 1], ['#f1dfd2', '#5f7160', 3, 1, 0], ['#e8e4d8', '#8c5a48', 2, 0, 1], ['#cfdccb', '#6e5a50', 1, 1, 1], ['#f3ead2', '#7a4a3e', 0, 0, 0]];
  const house = (u, v, fu, fv, w, d, look, far) => { const [f, r, dr, two, along] = LOOK[look % LOOK.length], hu = fu ? d / 2 : w / 2, hv = fu ? w / 2 : d / 2; T.houses.push({ u, v, ry: Math.atan2(fu, fv), w, d, wall: f, roof: r, door: dr, two, along, far, h: two ? 5.1 : 2.8, r: put([u - hu - 0.2, v - hv - 0.2, u + hu + 0.2, v + hv + 0.2]) }); };
  const len = ends[1] - ends[0], n = Math.max(3, Math.round(len / 11.4));
  for (let i = 0; i < n; i++) house(S2 + 6.6, ends[0] + len * (i + 0.5) / n, -1, 0, 7.6 + (i % 3) * 0.5, 6.4, i);
  house(S1 - 7.4, yard[1] - 6.2, 1, 0, 8.2, 6.6, 4); house(S1 - 7.4, park[3] + 6, 1, 0, 8, 6.6, 5);
  for (const k of [0, 1]) house((R0 + R1) / 2, ends[k] + (k ? 1 : -1) * 15, 0, k ? -1 : 1, 9, 6.4, 2 + k, true);

  // 공원: 들머리에서 안쪽 길까지, 연못과 마주 보는 벤치, 그네
  const [p0, p1, p2, p3] = park, cu = p2 - 5.4;
  T.parkPaths = [[cu, pc - 0.8, p2 + 0.15, pc + 0.8], [cu - 1.6, p1 + 1.6, cu, p3 - 1.4]]; keep.push(...T.parkPaths);
  fence(p2, p1, p2, pc - 1.3, 'rails'); fence(p2, pc + 1.3, p2, p3, 'rails'); fence(p0, p1, p0, p3, 'rails'); fence(p0, p3, p2, p3, 'rails'); if (p0 < yard[0]) fence(p0, p1, yard[0], p1, 'rails');
  T.pond = [cu - 5.2, pc - 3.2, 2.7]; ring(T.pond[0], T.pond[1], 2.85); keep.push([T.pond[0] - 3.4, T.pond[1] - 3.4, T.pond[0] + 3.4, T.pond[1] + 3.4]);
  bench('p', cu + 0.45, pc - 4.5, -1, 0); bench('q', cu + 0.45, pc - 2, -1, 0); bench('r', cu + 0.45, pc + 3.6, -1, 0);
  T.swing = [cu - 4.6, pc + 3.9]; keep.push([T.swing[0] - 2.2, T.swing[1] - 2, T.swing[0] + 2.2, T.swing[1] + 2]);
  for (const k of [-1, 1]) { put([T.swing[0] - 0.9, T.swing[1] + k * 1.62 - 0.06, T.swing[0] + 0.9, T.swing[1] + k * 1.62 + 0.06]); seat('s' + (k > 0 ? 1 : 0), 'swing', T.swing[0], T.swing[1] + k * 0.75, 1, 0, SEAT_H * 100, '🎠', '그네 타기'); T.swings.push({ u: T.swing[0], v: T.swing[1] + k * 0.75, seat: seats[seats.length - 1] }); }
  T.lamps.push([cu + 0.4, pc + 1.3]); ring(cu + 0.4, pc + 1.3, 0.08);
  // 나무 [종류, u, v, 크기, 잎 색]
  const tree = (k, u, v, z, l) => { T.trees.push([k, u, v, z, l]); if (k !== 'bush') ring(u, v, 0.1 * z); else ring(u, v, 0.32 * z); };
  [['round', p0 + 1.3, p1 + 1.4, 1.5, 0], ['pine', p0 + 1.2, p1 + 5.6, 1.7, 1], ['round', p0 + 1.4, p3 - 5.4, 1.6, 2], ['pine', p0 + 1.3, p3 - 1.5, 1.6, 1], ['round', cu - 3.6, p3 - 1.2, 1.35, 3], ['round', p2 - 1.5, p1 + 1.5, 1.35, 1], ['round', p2 - 1.6, p3 - 1.5, 1.45, 0],
    ['bush', p2 - 0.9, pc - 2.1, 1.1, 2], ['bush', p2 - 0.9, pc + 2.1, 1.1, 0], ['bush', T.pond[0] - 1, T.pond[1] - 3.5, 1.2, 3], ['bush', cu - 5.6, pc + 0.3, 1.2, 1]].forEach(t => tree(...t));
  T.houses.forEach((h, i) => { if (h.far) return; const f = h.u > 0 && h.u > S2 ? -1 : 1, u = h.u + f * (h.d / 2 + 1.7); tree('round', u, h.v + h.w * 0.44, 1.15 + (i % 3) * 0.12, i % 4); tree('bush', u - f * 0.95, h.v - h.w * 0.02, 1, (i + 1) % 4); tree('bush', u - f * 0.95, h.v + h.w * 0.24, 1.1, (i + 2) % 4); });
  tree('round', yard[2] - 1.1, side > 0 ? yard[1] + 1.3 : yard[3] - 1.3, 1.2, 2);

  return Object.assign(T, {
    dir: [dx, dz], seats, rounds, solids: solids.map(box), keep: keep.map(box), blocks: T.houses.map(h => ({ ...box(h.r), h: h.h + 1.6 })),
    limits: box([Math.min(p0, yard[0]), ends[0], S2, ends[1]]), exitAt: ex ? { x: ex.x, z: ex.z, yaw: face(-1, 0) } : null,
  });
}

// ───────── 그리기 ─────────
const sk = (k, c, r = 0.9, q = 1) => ART.skin(k, c, r, q);
const LEAF = ['#5f9e4a', '#4f8a3e', '#77b356', '#8bbf5a'], WHITE = '#f7f4ec';
function slab(g, [u0, v0, u1, v1], kind, color, y, h = 0.04) { const m = bx(g, u1 - u0, h, v1 - v0, sk(kind, color, 0.95), (u0 + u1) / 2, y - h / 2, (v0 + v1) / 2); m.userData.flat = true; return m; }
function quad(pts, uv, mat) {   // 네 점 (왼아래·오른아래·오른위·왼위)
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pts.flat(), 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(uv.flat(), 2)); g.setIndex([0, 1, 2, 0, 2, 3]); g.computeVertexNormals(); return new THREE.Mesh(g, mat);
}
// 문·창 사진 (한 장에 모아 둔 것에서 잘라 씀): 문 0~3, 창 4·5
function front(g, i, w, h, x, y, z) {
  const [a, b, c, d] = i < 4 ? [i / 4, 0.5, (i + 1) / 4, 1] : [(i - 4) / 2, 0.125, (i - 3) / 2, 0.5], e = 0.002;
  const m = new THREE.MeshStandardMaterial({ map: ART.tex('fronts', true, '#cfd3d6'), roughness: 0.45, envMapIntensity: 0.8 });
  const q = quad([[-w / 2, 0, 0], [w / 2, 0, 0], [w / 2, h, 0], [-w / 2, h, 0]], [[a + e, b + e], [c - e, b + e], [c - e, d - e], [a + e, d - e]], m); q.position.set(x, y, z); q.userData.flat = true; g.add(q); return q;
}
// 박공지붕: 네모(x0,z0)-(x1,z1)를 덮고 용마루는 along(없으면 긴 쪽)으로. 기와 줄은 처마와 나란히
function gable(g, x0, z0, x1, z1, y, color, wallM, { along, pitch = 0.42, over = 0.42 } = {}) {
  const alongX = along ?? x1 - x0 >= z1 - z0, W = alongX ? z1 - z0 : x1 - x0, L = alongX ? x1 - x0 : z1 - z0, q = new THREE.Group(), rise = W / 2 * pitch, T = 1.2, k = Math.hypot(1, pitch);
  const e = W / 2 + over, y0 = -over * pitch, l = L / 2 + over, tile = sk('roof', color, 0.85), trim = M(WHITE, 0.7), th = 0.09, run = e * k;
  for (const s of [-1, 1]) {
    const top = quad(s > 0 ? [[e, y0 + th, l], [e, y0 + th, -l], [0, rise + th, -l], [0, rise + th, l]] : [[-e, y0 + th, -l], [-e, y0 + th, l], [0, rise + th, l], [0, rise + th, -l]], [[0, 0], [2 * l / T, 0], [2 * l / T, run / T], [0, run / T]], tile); q.add(top);
    const low = quad(s > 0 ? [[e, y0, -l], [e, y0, l], [0, rise, l], [0, rise, -l]] : [[-e, y0, l], [-e, y0, -l], [0, rise, -l], [0, rise, l]], [[0, 0], [1, 0], [1, 1], [0, 1]], M('#e9e4d9', 0.9)); q.add(low);
    bx(q, 0.05, 0.16, 2 * l, trim, s * e, y0 + th / 2 - 0.02, 0);
    for (const z of [-l, l]) { const b = bx(q, run, 0.17, 0.05, trim, s * e / 2, (y0 + rise) / 2 + th / 2 - 0.01, z); b.rotation.z = -s * Math.atan(pitch); }
  }
  bx(q, 0.2, 0.07, 2 * l, sk('roof', color, 0.85), 0, rise + th + 0.01, 0);
  for (const s of [-1, 1]) { const z = s * L / 2, t = quad([[-s * W / 2, 0, z], [s * W / 2, 0, z], [0, rise, z], [0, rise, z]], [[0, 0], [W / T, 0], [W / 2 / T, rise / T], [W / 2 / T, rise / T]], wallM()); q.add(t); }
  q.position.set((x0 + x1) / 2, y, (z0 + z1) / 2); if (alongX) q.rotation.y = Math.PI / 2; g.add(q); return rise;
}
// 방들이 모인 모양을 네모 몇 개로 덮음 (지붕 하나씩): 아직 못 덮은 자리를 가장 넓게 덮는 것부터
function cover(rects) {
  const R = rects.map(r => [r[0] - 0.14, r[1] - 0.14, r[2] + 0.14, r[3] + 0.14]), line = i => { const l = [...new Set(R.flatMap(r => [r[i], r[i + 2]]))].sort((a, b) => a - b); return l.filter((v, k) => !k || v - l[k - 1] > 0.02); };
  const xs = line(0), zs = line(1), nx = xs.length - 1, nz = zs.length - 1, on = [], left = [];
  for (let i = 0; i < nx; i++) for (let j = 0; j < nz; j++) { const cx = (xs[i] + xs[i + 1]) / 2, cz = (zs[j] + zs[j + 1]) / 2; on[i * nz + j] = R.some(r => cx > r[0] && cx < r[2] && cz > r[1] && cz < r[3]); left[i * nz + j] = on[i * nz + j]; }
  const out = [], area = (i, j) => (xs[i + 1] - xs[i]) * (zs[j + 1] - zs[j]);
  while (out.length < 7) {
    let best = null, bs = 0.35;
    for (let i0 = 0; i0 < nx; i0++) for (let j0 = 0; j0 < nz; j0++) {
      let j9 = nz; const sum = [];
      for (let i1 = i0; i1 < nx && j9 > j0; i1++) {
        for (let j = j0, s = 0; j < j9; j++) { if (!on[i1 * nz + j]) { j9 = j; break; } s += left[i1 * nz + j] ? area(i1, j) : 0; sum[j] = (sum[j] || 0) + s; }
        for (let j = j0; j < j9; j++) { const full = (xs[i1 + 1] - xs[i0]) * (zs[j + 1] - zs[j0]), v = sum[j] + full * 0.001; if (sum[j] > 0.35 && v > bs) { bs = v; best = [i0, j0, i1, j]; } }
      }
    }
    if (!best) break;
    for (let i = best[0]; i <= best[2]; i++) for (let j = best[1]; j <= best[3]; j++) left[i * nz + j] = false;
    out.push([xs[best[0]], zs[best[1]], xs[best[2] + 1], zs[best[3] + 1]]);
  }
  return out;
}
function picket(g, [u0, v0, u1, v1]) {   // 하얀 말뚝 울타리
  const L = Math.hypot(u1 - u0, v1 - v0), q = new THREE.Group(), n = Math.max(1, Math.round(L / 0.16)), w = M('#f6f3ec', 0.7);
  for (let i = 0; i <= n; i++) { const p = i % 12 === 0 || i === n; bx(q, p ? 0.09 : 0.08, p ? 0.98 : 0.78, p ? 0.09 : 0.025, w, i / n * L, p ? 0.49 : 0.46, 0); }
  bx(q, L, 0.06, 0.03, w, L / 2, 0.28, -0.03); bx(q, L, 0.06, 0.03, w, L / 2, 0.66, -0.03); q.position.set(u0, 0, v0); q.rotation.y = -Math.atan2(v1 - v0, u1 - u0); g.add(q);
}
function railing(g, [u0, v0, u1, v1]) {   // 통나무 울타리
  const L = Math.hypot(u1 - u0, v1 - v0), q = new THREE.Group(), n = Math.max(1, Math.round(L / 1.9)), w = sk('wood', '#8a6a4c', 0.85);
  for (let i = 0; i <= n; i++) bx(q, 0.1, 0.86, 0.1, w, i / n * L, 0.43, 0);
  for (const y of [0.36, 0.7]) bx(q, L, 0.09, 0.05, w, L / 2, y, 0); q.position.set(u0, 0, v0); q.rotation.y = -Math.atan2(v1 - v0, u1 - u0); g.add(q);
}
function bench(g, [u, v, ry]) {
  const q = new THREE.Group(), w = sk('wood', '#a9764a', 0.6), s = M('#3b4046', 0.5, 0.6);
  for (let i = 0; i < 4; i++) bx(q, 1.7, 0.035, 0.1, w, 0, 0.44, -0.17 + i * 0.115);
  for (let i = 0; i < 3; i++) { const b = bx(q, 1.7, 0.1, 0.03, w, 0, 0.58 + i * 0.13, -0.27 - i * 0.03); b.rotation.x = -0.2; }
  for (const k of [-0.7, 0.7]) { bx(q, 0.05, 0.42, 0.05, s, k, 0.21, 0.14); bx(q, 0.05, 0.42, 0.05, s, k, 0.21, -0.16); bx(q, 0.05, 0.04, 0.42, s, k, 0.4, 0); const b = bx(q, 0.05, 0.5, 0.04, s, k, 0.68, -0.3); b.rotation.x = -0.2; }
  q.position.set(u, 0, v); q.rotation.y = ry; g.add(q);
}
function lampPost(g, [u, v]) {
  const q = new THREE.Group(), s = M('#34393f', 0.5, 0.6), l = M('#fff3d2', 0.3); l.emissive.set('#ffdf9a'); l.emissiveIntensity = 0.7;
  cyl(q, 0.035, 0.06, 3.1, s, 0, 1.55, 0, 10); cyl(q, 0.1, 0.13, 0.25, s, 0, 0.12, 0, 10); cyl(q, 0.17, 0.11, 0.34, l, 0, 3.25, 0, 8); cyl(q, 0.03, 0.22, 0.14, s, 0, 3.48, 0, 8); q.position.set(u, 0, v); g.add(q);
}
const PETAL = ['#f4d35e', '#ee6c8a', '#ffffff', '#b388eb', '#ff9f5a'];
function flowers(g, [u0, v0, u1, v1], n, R) {
  const stem = M('#4f8a3e', 0.9), pet = PETAL.map(c => M(c, 0.8));
  for (let i = 0; i < n; i++) {
    const x = u0 + R() * (u1 - u0), z = v0 + R() * (v1 - v0), h = 0.13 + R() * 0.2, r = 0.028 + R() * 0.022, m = new THREE.Mesh(new THREE.IcosahedronGeometry(r, 0), pet[Math.floor(R() * 5)]);
    cyl(g, 0.006, 0.008, h, stem, x, h / 2, z, 3); const lf = bx(g, 0.1, 0.012, 0.035, stem, x, h * 0.35, z); lf.rotation.set(0.4, R() * 6.3, 0.3); m.position.set(x, h, z); m.scale.y = 0.7; m.rotation.y = R() * 6; g.add(m);
  }
}
function board(g, text, x, y, z, ry, w, h, back = '#7a5738', paper = '#f7ecd9', ink = '#4a3424') {   // 글씨 판
  const c = document.createElement('canvas'), k = c.getContext('2d'); c.width = 512; c.height = Math.round(512 * h / w); k.fillStyle = back; k.fillRect(0, 0, 512, c.height); k.fillStyle = paper; k.fillRect(14, 14, 484, c.height - 28);
  k.fillStyle = ink; k.textAlign = 'center'; k.textBaseline = 'middle'; let f = Math.round(c.height * 0.5); do { k.font = `bold ${f}px "Noto Sans KR","Malgun Gothic",sans-serif`; f -= 4; } while (k.measureText(text).width > 440 && f > 20); k.fillText(text, 256, c.height / 2 + 4);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4; const s = M(back, 0.7), b = new THREE.Group(), q = quad([[-w / 2, -h / 2, 0.028], [w / 2, -h / 2, 0.028], [w / 2, h / 2, 0.028], [-w / 2, h / 2, 0.028]], [[0, 0], [1, 0], [1, 1], [0, 1]], new THREE.MeshStandardMaterial({ map: t, roughness: 0.75 })); bx(b, w, h, 0.05, s, 0, 0, 0); q.userData.solo = q.userData.flat = true; b.add(q); b.position.set(x, y, z); b.rotation.y = ry; g.add(b);
}
// 이웃집 (앞이 +z)
function house(g, o, R) {
  const q = new THREE.Group(), { w, d, h, two } = o, wall = () => sk('siding', o.wall, 0.9), trim = M(WHITE, 0.7), z = d / 2;
  bx(q, w, h, d, wall(), 0, h / 2, 0); bx(q, w + 0.06, 0.36, d + 0.06, sk('paver', '#a99f93', 0.95), 0, 0.18, 0);
  for (const a of [-1, 1]) for (const b of [-1, 1]) bx(q, 0.13, h, 0.13, trim, a * (w / 2 - 0.03), h / 2, b * (d / 2 - 0.03));
  if (two) bx(q, w + 0.05, 0.12, d + 0.05, trim, 0, 2.72, 0);
  const rise = gable(q, -w / 2, -d / 2, w / 2, d / 2, h, o.roof, wall, { along: !!o.along, pitch: two ? 0.5 : 0.55, over: 0.45 });
  const win = (i, ww, x, y, zz, ry) => { const s = new THREE.Group(); front(s, i, ww, ww * 0.75, 0, 0, 0.012); bx(s, ww + 0.14, 0.06, 0.16, trim, 0, -0.03, 0.05); s.position.set(x, y, zz); s.rotation.y = ry; q.add(s); };
  const px = -w * 0.22; front(q, o.door, 1.1, 2.2, px, 0.16, z + 0.035); bx(q, 1.9, 0.16, 1.2, sk('paver', '#c9c1b4', 0.95), px, 0.08, z + 0.6);
  for (const s of [-1, 1]) bx(q, 0.1, 2.35, 0.1, trim, px + s * 0.82, 1.3, z + 1.05); gable(q, px - 0.95, z - 0.1, px + 0.95, z + 1.15, 2.48, o.roof, () => M(WHITE, 0.8), { along: false, pitch: 0.5, over: 0.16 });
  win(4 + o.door % 2, 1.7, w * 0.22, 1, z + 0.02, 0); if (two) { win(4, 1.35, px, 3.35, z + 0.02, 0); win(5, 1.35, w * 0.22, 3.35, z + 0.02, 0); }
  if (!two && !o.along) win(4, 1, 0, h + 0.35, z + 0.02, 0);
  for (const s of [-1, 1]) { win(5, 1.35, s * (w / 2 + 0.02), 1.1, -d * 0.1, s * Math.PI / 2); if (two) win(4, 1.2, s * (w / 2 + 0.02), 3.4, d * 0.12, s * Math.PI / 2); }
  bx(q, 0.55, rise + 0.6, 0.55, sk('paver', '#a5705c', 0.95), w * 0.28, h + (rise + 0.6) / 2, -d * 0.16); bx(q, 0.65, 0.09, 0.65, M('#8d8377', 0.9), w * 0.28, h + rise + 0.62, -d * 0.16);
  if (!o.far) { slab(q, [px - 0.55, z + 1.1, px + 0.55, z + 3.35], 'paver', '#c9bfb0', 0.02); flowers(q, [w * 0.02, z + 0.25, w * 0.46, z + 0.65], 16, R); }
  q.position.set(o.u, 0, o.v); q.rotation.y = o.ry; g.add(q);
}

export function buildTown(T, { grass = true } = {}) {
  const root = new THREE.Group(), g = new THREE.Group(), R = rng(Math.round(T.A * 137 + T.B * 911) + 3), { yard: Y, S1, R0, R1, S2, ev, eu, A, pc, park: P, ends: E } = T;
  root.rotation.y = T.turn; root.add(g);
  // 땅 (먼 들판까지)
  if (grass) { const m = new THREE.Mesh(new THREE.PlaneGeometry(260, 260), sk('grass', '#ffffff', 1)), u = m.geometry.attributes.uv, n = 260 / ART.tileOf('grass'); for (let i = 0; i < 4; i++) u.setXY(i, u.getX(i) * n, u.getY(i) * n); m.rotation.x = -Math.PI / 2; m.position.y = -0.02; m.userData.flat = true; g.add(m); }
  // 우리 집: 지붕 · 현관 처마와 디딤돌 · 대문까지 돌길 · 우편함
  const roof = new THREE.Group(); cover(T.rooms).forEach((r, i) => gable(roof, r[0], r[1], r[2], r[3], T.eave + 0.03 + i * 0.012, '#a5604a', () => sk('siding', '#f3ede2', 0.9))); roof.traverse(o => { o.userData.roof = true; }); g.add(roof);
  const hood = new THREE.Group(); root.add(hood);   // 현관 차양 (집 안을 볼 때 카메라가 벽 밖에 있으면 화면 위에 걸려 따로 감춤)
  if (T.dir) { bx(hood, 1.05, 0.09, 1.9, sk('wood', '#8a6547', 0.7), eu + 0.5, 2.3, ev).receiveShadow = true; slab(g, [eu, ev - 0.85, eu + 1.15, ev + 0.85], 'paver', '#d2c9bb', 0.025, 0.05); }
  for (let u = eu + 1.5, i = 0; u < S1 - 0.1; u += 0.62, i++) { const m = cyl(g, 0.29, 0.3, 0.05, sk('stone', i % 2 ? '#cdc5b8' : '#d9d2c6'), u, 0.008, ev + (i % 2 ? 0.07 : -0.07), 9); m.scale.z = 1.25; m.rotation.y = R() * 6; m.userData.flat = true; }
  T.fences.forEach(f => picket(g, f)); T.rails.forEach(f => railing(g, f));
  { const v = ev - GATE - 0.35, mb = new THREE.Group(); bx(mb, 0.07, 1, 0.07, sk('wood', '#8a6547', 0.8), 0, 0.5, 0); bx(mb, 0.36, 0.2, 0.2, M('#d9574a', 0.5), 0, 1.08, 0); const t = cyl(mb, 0.1, 0.1, 0.36, M('#d9574a', 0.5), 0, 1.18, 0, 16); t.rotation.z = Math.PI / 2; mb.position.set(Y[2] + 0.02, 0, v); g.add(mb); }
  // 데크 · 파라솔 · 의자
  if (T.deck) {
    const [u0, v0, u1, v1] = T.deck, n = Math.round((v1 - v0) / 0.14); for (let i = 0; i < n; i++) { const m = bx(g, u1 - u0, 0.05, 0.125, sk('wood', i % 3 ? '#b88a5e' : '#ad7f55', 0.75), (u0 + u1) / 2, 0, v0 + (i + 0.5) * (v1 - v0) / n); m.userData.flat = true; }
    const [u, v] = T.table; cyl(g, 0.5, 0.5, 0.04, sk('wood', '#a9764a', 0.6), u, 0.71, v, 28); cyl(g, 0.04, 0.05, 0.68, M('#3b4046', 0.5, 0.6), u, 0.35, v, 10); cyl(g, 0.22, 0.24, 0.05, M('#3b4046', 0.5, 0.6), u, 0.04, v, 16); cyl(g, 0.025, 0.025, 1.7, M('#e8e2d6'), u, 1.55, v, 8);
    for (let i = 0; i < 8; i++) { const a = i / 8 * 6.2832, b = (i + 1) / 8 * 6.2832, r = 1.45, m = new THREE.Mesh(new THREE.BufferGeometry(), Object.assign(M(i % 2 ? '#f6efe2' : '#e9785e', 0.9), { side: THREE.DoubleSide })); m.geometry.setAttribute('position', new THREE.Float32BufferAttribute([0, 0.5, 0, Math.cos(b) * r, 0, Math.sin(b) * r, Math.cos(a) * r, 0, Math.sin(a) * r], 3)); m.geometry.setAttribute('uv', new THREE.Float32BufferAttribute([0, 0, 0, 0, 0, 0], 2)); m.geometry.setIndex([0, 1, 2]); m.geometry.computeVertexNormals(); m.position.set(u, 2.02, v); g.add(m); }
    for (const [a, b] of T.stools) { cyl(g, 0.19, 0.18, 0.05, sk('wood', '#c39768', 0.6), a, 0.425, b, 20); for (let i = 0; i < 4; i++) { const k = i * 1.5708 + 0.78; cyl(g, 0.014, 0.012, 0.41, M('#3b4046', 0.5, 0.6), a + Math.cos(k) * 0.13, 0.205, b + Math.sin(k) * 0.13, 6); } }
  }
  T.benches.forEach(b => bench(g, b)); T.lamps.forEach(l => lampPost(g, l));
  const wallAt = v => { const l = T.rooms.filter(r => v > r[1] && v < r[3]).map(r => r[2]); return l.length ? Math.max(...l) + 0.18 : null; };
  for (let v = -T.B + 0.3; v < T.B - 0.3; v += 0.8) { const w = wallAt(v + 0.4); if (w == null || T.exits.some((e, i) => e[0] > 0 && Math.abs(v + 0.4 - e[1]) < (i ? 1.7 : 1.4)) || (T.yardBench != null && Math.abs(v + 0.4 - T.yardBench) < 1.3)) continue; flowers(g, [w + 0.05, v, w + 0.35, v + 0.8], 7, R); }
  for (const [a, b] of [[Y[1] + 0.4, ev - 1.6], [ev + 1.3, Y[3] - 0.4]]) if (b - a > 0.6) flowers(g, [Y[2] - 0.5, a, Y[2] - 0.15, b], Math.round((b - a) * 8), R);
  // 앞길: 보도블록 · 경계석 · 아스팔트 · 가운데 줄 · 대문 앞 건널목 · 양 끝 막음
  const v0 = E[0] - 11.5, v1 = E[1] + 11.5, line = M('#f2efe6', 0.8);
  for (const [a, b] of [[S1, R0], [R1, S2]]) slab(g, [a, v0, b, v1], 'paver', '#cdbfae', 0.05, 0.08);
  for (const u of [R0, R1]) slab(g, [u - 0.08, v0, u + 0.08, v1], 'stone', '#b9b3a9', 0.06, 0.1); slab(g, [R0, v0, R1, v1], 'asphalt', '#77797d', 0.012, 0.03);
  for (let v = E[0] - 12; v < E[1] + 12; v += 3.2) if (Math.abs(v + 0.8 - ev) > 2.6) { const m = bx(g, 0.12, 0.01, 1.6, line, (R0 + R1) / 2, 0.012, v + 0.8); m.userData.flat = true; }
  for (let u = R0 + 0.35; u < R1 - 0.3; u += 0.78) { const m = bx(g, 0.42, 0.01, 2.8, line, u + 0.1, 0.012, ev); m.userData.flat = true; }
  const red = M('#d9574a', 0.6), wh = M('#f7f4ec', 0.6);
  for (const v of E) {
    for (let u = S1 + 0.25, i = 0; u < S2 - 0.2; u += 0.45, i++) for (const y of [0.5, 0.86]) bx(g, 0.45, 0.17, 0.04, (i + (y > 0.6)) % 2 ? red : wh, u + 0.2, y, v);
    for (let u = S1 + 0.4; u < S2; u += 1.95) { bx(g, 0.07, 1, 0.07, wh, u, 0.5, v); bx(g, 0.07, 0.05, 0.6, wh, u, 0.03, v); }
    board(g, '공사 중', (R0 + R1) / 2, 1.28, v, v === E[0] ? 0 : Math.PI, 1.1, 0.5, '#c9493d', '#fff8e6', '#a33227');
  }
  T.houses.forEach(h => house(g, h, R));
  // 공원
  T.parkPaths.forEach((r, i) => slab(g, r, 'paver', '#dccfb8', 0.02 - i * 0.004, 0.04));
  { const [u, v, r] = T.pond, w = new THREE.Mesh(new THREE.CircleGeometry(r, 48), new THREE.MeshStandardMaterial({ color: '#48717c', roughness: 0.04, metalness: 0.2, envMap: ART.sky(), envMapIntensity: 1.1 })); w.rotation.x = -Math.PI / 2; w.position.set(u, 0.03, v); w.userData.flat = w.userData.solo = true; g.add(w);
    for (let i = 0; i < 40; i++) { const a = i / 40 * 6.283, k = 0.17 + R() * 0.13, m = new THREE.Mesh(new THREE.DodecahedronGeometry(k, 0), sk('stone', i % 3 ? '#b8b0a4' : '#cbc4b8')); m.position.set(u + Math.cos(a) * (r + 0.08 + R() * 0.1), 0.04, v + Math.sin(a) * (r + 0.08 + R() * 0.1)); m.rotation.set(R() * 6, R() * 6, 0); m.scale.y = 0.7; g.add(m); }
    for (let i = 0; i < 9; i++) { const a = R() * 6.283, k = Math.sqrt(R()) * (r - 0.5), m = new THREE.Mesh(new THREE.CircleGeometry(0.13 + R() * 0.12, 14, 0.3, 5.7), M(i % 2 ? '#5d9a4c' : '#4c8541', 0.6)); m.rotation.set(-Math.PI / 2, 0, R() * 6); m.position.set(u + Math.cos(a) * k, 0.04, v + Math.sin(a) * k); m.userData.flat = true; g.add(m); if (i % 3 === 0) { const f = new THREE.Mesh(new THREE.IcosahedronGeometry(0.06, 0), M('#f3a6bd', 0.7)); f.position.set(m.position.x + 0.05, 0.08, m.position.z); g.add(f); } }
    for (let i = 0; i < 26; i++) { const a = 2.4 + R() * 1.4, k = r - 0.15 - R() * 0.35, h = 0.5 + R() * 0.6, c = cyl(g, 0.006, 0.014, h, M('#6f9a4c', 0.9), u + Math.cos(a) * k, h / 2, v + Math.sin(a) * k, 3); c.rotation.z = (R() - 0.5) * 0.25; } }
  { board(g, '동네 공원', P[2] - 0.05, 1.32, pc - 2.15, Math.PI / 2, 1.5, 0.52); for (const k of [-0.6, 0.6]) bx(g, 0.08, 1.6, 0.08, sk('wood', '#7a5738', 0.8), P[2] - 0.1, 0.8, pc - 2.15 + k); }
  flowers(g, [P[2] - 0.75, pc + 1.6, P[2] - 0.25, pc + 4.2], 26, R); flowers(g, [T.pond[0] + 1, T.pond[1] + 3, T.pond[0] + 3.4, T.pond[1] + 3.5], 22, R);
  // 그네: 틀은 합치고, 줄과 앉는 판은 매달린 채 흔들림
  const swings = [], blue = M('#4e8fc7', 0.4, 0.2);
  { const [u, v] = T.swing; for (const s of [-1, 1]) for (const k of [-1, 1]) { const l = cyl(g, 0.04, 0.04, 2.36, blue, u + k * 0.4, SWING_H / 2, v + s * 1.62, 10); l.rotation.z = k * 0.345; } const t = cyl(g, 0.045, 0.045, 3.4, blue, u, SWING_H, v, 10); t.rotation.x = Math.PI / 2;
    slab(g, [u - 1.6, v - 1.5, u + 1.6, v + 1.5], 'paver', '#d8c3a0', 0.012, 0.03);
    for (const w of T.swings) { const p = new THREE.Group(), L = SWING_H - SEAT_H, m = M('#5b6168', 0.4, 0.7); bx(p, 0.24, 0.035, 0.52, sk('wood', '#8a5a3a', 0.6), 0, -L - 0.02, 0); for (const k of [-0.235, 0.235]) cyl(p, 0.009, 0.009, L, m, 0, -L / 2, k, 6); p.position.set(w.u, SWING_H, w.v); p.traverse(o => { o.userData.solo = true; }); g.add(p); swings.push({ p, seat: w.seat, k: 0 }); } }
  // 나무: 카메라가 잎 속에 들어가면 숨기려고 한 그루씩
  const trees = [], bark = sk('wood', '#7d654e', 0.95, 3);
  T.trees.forEach(([kind, u, v, s, l], i) => { if (kind !== 'bush') { const th = kind === 'pine' ? 2.1 : 1.6; cyl(g, 0.025 * s, 0.09 * s, th * s, bark, u, th / 2 * s, v, 8); } const m = ART.foliage(kind, s, new THREE.Color(LEAF[l]), i + 60); m.position.set(u, 0, v); m.userData.solo = true; root.add(m); const [x, z] = T.cm(u, v); if (kind !== 'bush') trees.push({ m, x, z, y: (kind === 'pine' ? 1.6 : 1.7) * s, r: 1.05 * s }); });
  g.traverse(o => { if (o.isMesh) { o.receiveShadow = true; o.castShadow = !o.userData.flat && !o.userData.roof; } }); root.traverse(o => { if (o.isMesh && o.parent === root) { o.castShadow = true; o.receiveShadow = false; } });
  ART.pack(g, m => (Array.isArray(m.material) ? false : `${+m.castShadow}`));
  return {
    root, trees, hood,
    // 그네 흔들기: riders = 앉아 있는 사람들 [{a, x, z, sw}] (sw: 흔들림 세기 0..1)
    update(dt, riders) { for (const w of swings) { const r = riders.find(o => o.a === 'swing' && Math.hypot(o.x - w.seat.x, o.z - w.seat.z) < 20); w.k = r ? r.sw : w.k * Math.exp(-dt * 0.9); w.p.rotation.z = swingAt(w.seat.x, w.seat.z) * w.k; } },
  };
}
