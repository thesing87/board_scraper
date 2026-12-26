// 꿀꺽 구멍 모델링 도구: 코드로 부품을 깎아 붙이고, 틈새 그늘을 구워 한 덩어리로 만듦
// - 겉면 그림(텍스처) 없이 꼭짓점마다 색·거칠기·쇠붙이·결(천, 나무, 빵…)을 적으므로 아무리 가까이 봐도 뭉개지지 않음
// - 단위는 자유. 다 만든 뒤 fit()으로 게임이 쓰는 크기 상자에 맞춤 (배치·점수가 그대로 유지됨)
import * as THREE from 'three';
import { mergeVertices, toCreasedNormals } from 'three/addons/utils/BufferGeometryUtils.js';
const { sin, cos, tan, acos, atan2, PI, hypot, min, max, abs, sqrt, round, floor } = Math; export const TAU = PI * 2;
export const V = (x = 0, y = 0, z = 0) => new THREE.Vector3(x, y, z), lerp = (a, b, t) => a + (b - a) * t, clamp = (v, a = 0, b = 1) => v < a ? a : v > b ? b : v, step = (a, b, v) => { const t = clamp((v - a) / (b - a)); return t * t * (3 - 2 * t); };
export const col = c => c instanceof THREE.Color ? c : new THREE.Color(c), mix = (a, b, t) => col(a).clone().lerp(col(b), clamp(t));
export function rng(s) { return () => ((s = Math.imul(s ^ s >>> 15, 1 | s) + 0x6D2B79F5 | 0, s ^ s >>> 14) >>> 0) / 4294967296; }
const hash = (x, y, z) => { const s = sin(x * 127.1 + y * 311.7 + z * 74.7) * 43758.5453; return s - floor(s); };
export function noise(x, y, z) { const i = floor(x), j = floor(y), k = floor(z), u = x - i, v = y - j, w = z - k, f = t => t * t * (3 - 2 * t), a = f(u), b = f(v), c = f(w), h = (p, q, r) => hash(i + p, j + q, k + r); return lerp(lerp(lerp(h(0, 0, 0), h(1, 0, 0), a), lerp(h(0, 1, 0), h(1, 1, 0), a), b), lerp(lerp(h(0, 0, 1), h(1, 0, 1), a), lerp(h(0, 1, 1), h(1, 1, 1), a), b), c) * 2 - 1; }
export const golden = (i, n) => { const y = 1 - (i + .5) * 2 / n, r = sqrt(1 - y * y), a = i * 2.399963; return V(cos(a) * r, y, sin(a) * r); };

// ───────── 재질. 결: 1 천, 2 나무(가로), 3 나무(세로), 4 빵·과자, 5 과일 껍질, 6 털 ─────────
export const mat = (c, r = .3, o = {}) => ({ c, r, m: 0, k: 0, f: 0, ao: 1, ...o });            // ao: 틈새 그늘을 받는 정도 (불 켜진 곳은 작게)
export const metal = (c = '#e9edf2', r = .18) => mat(c, r, { m: 1 }), cloth = (c, f = 60) => mat(c, .82, { k: 1, f }), wood = (c, f = 16, up = false) => mat(c, .5, { k: up ? 3 : 2, f }), glass = (c = '#20405e') => mat(c, .04, { m: .35 });

// ───────── 평면 도형 ─────────
export function fillet(pts, closed = false, n = 4) {                                      // [x, y, 모서리 둥글기]
  const out = [], L = pts.length;
  pts.forEach((p, i) => {
    const r = p[2] || 0; if (!r || !closed && (i === 0 || i === L - 1)) { out.push([p[0], p[1]]); return; }
    const a = pts[(i - 1 + L) % L], b = pts[(i + 1) % L], la = hypot(a[0] - p[0], a[1] - p[1]), lb = hypot(b[0] - p[0], b[1] - p[1]), ax = (a[0] - p[0]) / la, ay = (a[1] - p[1]) / la, bx = (b[0] - p[0]) / lb, by = (b[1] - p[1]) / lb, g = acos(clamp(ax * bx + ay * by, -1, 1));
    if (g > PI - .02) { out.push([p[0], p[1]]); return; } const t = min(r / tan(g / 2), la * .499, lb * .499), rr = t * tan(g / 2), ml = hypot(ax + bx, ay + by), cd = rr / sin(g / 2), cx = p[0] + (ax + bx) / ml * cd, cy = p[1] + (ay + by) / ml * cd;
    const s = atan2(p[1] + ay * t - cy, p[0] + ax * t - cx); let e = atan2(p[1] + by * t - cy, p[0] + bx * t - cx) - s; while (e > PI) e -= TAU; while (e < -PI) e += TAU; for (let k = 0; k <= n; k++) out.push([cx + cos(s + e * k / n) * rr, cy + sin(s + e * k / n) * rr]);
  }); return out;
}
export const rrect = (w, h, r, n = 4) => fillet([[-w / 2, -h / 2, r], [w / 2, -h / 2, r], [w / 2, h / 2, r], [-w / 2, h / 2, r]], true, n);
export const circle = (r, n = 24, ry = r) => Array.from({ length: n }, (_, i) => [cos(i / n * TAU) * r, sin(i / n * TAU) * ry]);
export const star = (r, q = .5, n = 5, f = .1) => fillet(Array.from({ length: n * 2 }, (_, i) => { const a = i / n / 2 * TAU + PI / 2, l = i % 2 ? r * q : r; return [cos(a) * l, sin(a) * l, r * f]; }), true, 3);
export const heart = (r, n = 30) => Array.from({ length: n }, (_, i) => { const t = i / n * TAU; return [-16 * sin(t) ** 3 * r / 16, (13 * cos(t) - 5 * cos(2 * t) - 2 * cos(3 * t) - cos(4 * t)) * r / 16]; });

// ───────── 입체 ─────────
const geoOf = (pos, idx) => { const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setIndex(idx); return g; };
export function soft(g, crease) {                                                        // 같은 자리 꼭짓점을 붙이고 매끈하게. crease(도)보다 꺾인 곳은 모서리로
  for (const k of Object.keys(g.attributes)) if (k !== 'position') g.deleteAttribute(k); g = mergeVertices(g, 1e-5);
  const id = [], p = g.attributes.position; for (let i = 0; i < g.index.count; i += 3) { const [a, b, c] = [0, 1, 2].map(q => g.index.getX(i + q)); if (a !== b && b !== c && a !== c) id.push(a, b, c); } g.setIndex(id);
  if (crease) { g = mergeVertices(toCreasedNormals(g, crease * PI / 180), 1e-5); return g; } g.computeVertexNormals(); return g;
}
function outward(g) { const p = g.attributes.position, d = g.index; let v = 0; const a = V(), b = V(), c = V(); for (let i = 0; i < d.count; i += 3) { a.fromBufferAttribute(p, d.getX(i)); b.fromBufferAttribute(p, d.getX(i + 1)); c.fromBufferAttribute(p, d.getX(i + 2)); v += a.dot(b.cross(c)); } if (v < 0) flip(g); return g; }
function flip(g) { const d = g.index; for (let i = 0; i < d.count; i += 3) { const t = d.getX(i); d.setX(i, d.getX(i + 1)); d.setX(i + 1, t); } return g; }
export function sheet(nu, nv, fn, { wrapU, wrapV, open, crease, turn } = {}) {                 // fn(u, v) → [x, y, z]
  const pos = [], idx = [], U = wrapU ? nu : nu + 1, W = wrapV ? nv : nv + 1; for (let j = 0; j < W; j++) for (let i = 0; i < U; i++) { const p = fn(i / nu, j / nv); pos.push(...(p.isVector3 ? p.toArray() : p)); }
  for (let j = 0; j < nv; j++) for (let i = 0; i < nu; i++) { const a = j * U + i, b = j * U + (i + 1) % U, c = (j + 1) % W * U + i, d = (j + 1) % W * U + (i + 1) % U; idx.push(a, b, d, a, d, c); }
  const g = geoOf(pos, idx); if (turn) flip(g); if (!open) outward(g); return soft(g, crease);
}
export function outside(g, o = V()) {                                                   // 열린 면이 o의 바깥쪽을 보게 뒤집음
  const p = g.attributes.position, n = g.attributes.normal, a = V(), b = V(); let s = 0; for (let i = 0; i < p.count; i++) s += a.fromBufferAttribute(p, i).sub(o).dot(b.fromBufferAttribute(n, i)); if (s < 0) { flip(g); for (let i = 0; i < n.count; i++) n.setXYZ(i, -n.getX(i), -n.getY(i), -n.getZ(i)); } return g;
}
export function cut(g, ax, at) {                                                              // 평면으로 잘라 [아래, 위] 두 조각. 색 경계를 칼같이 나눌 때
  const P = g.attributes.position, N = g.attributes.normal, d = g.index, out = [[[], []], [[], []]], get = i => [P.getX(i), P.getY(i), P.getZ(i), N.getX(i), N.getY(i), N.getZ(i)];
  for (let t = 0; t < d.count; t += 3) { const T = [0, 1, 2].map(k => get(d.getX(t + k))); [0, 1].forEach(side => { const ins = v => side ? v[ax] >= at : v[ax] <= at, o = []; T.forEach((a, k) => { const b = T[(k + 1) % 3]; if (ins(a)) o.push(a); if (ins(a) !== ins(b) && a[ax] !== at && b[ax] !== at) { const q = (at - a[ax]) / (b[ax] - a[ax]); o.push(a.map((v, i) => i === ax ? at : v + (b[i] - v) * q)); } }); for (let k = 1; k < o.length - 1; k++) for (const v of [o[0], o[k], o[k + 1]]) { out[side][0].push(v[0], v[1], v[2]); const l = hypot(v[3], v[4], v[5]) || 1; out[side][1].push(v[3] / l, v[4] / l, v[5] / l); } }); }
  return out.map(([p, n]) => { const q = new THREE.BufferGeometry(); q.setAttribute('position', new THREE.Float32BufferAttribute(p, 3)); q.setAttribute('normal', new THREE.Float32BufferAttribute(n, 3)); return p.length ? mergeVertices(q, 1e-5) : null; });
}
export const lathe = (prof, seg = 28, { crease = 38, mod } = {}) => sheet(seg, prof.length - 1, (u, v) => { const p = prof[round(v * (prof.length - 1))], a = u * TAU, r = mod ? mod(a, p[0], p[1]) : p[0]; return [cos(a) * r, p[1], sin(a) * r]; }, { wrapU: true, crease });
export const ball = (x, y = x, z = x, n = 20, fn) => sheet(n, max(4, round(n * .6)), (u, v) => { const a = u * TAU, b = v * PI, d = [sin(b) * cos(a), -cos(b), sin(b) * sin(a)], k = fn ? fn(...d) : 1; return [d[0] * x * k, d[1] * y * k, d[2] * z * k]; }, { wrapU: true });
export function box(w, h, d, r = .05, { a = 3, m = 1, puff = 0, warp } = {}) {              // 모서리가 둥근 상자. puff: 방석처럼 부풀림
  r = min(r, w / 2, h / 2, d / 2); if (a <= 1 && !puff && !warp) return slab([[-w / 2, -h / 2], [w / 2, -h / 2], [w / 2, h / 2], [-w / 2, h / 2]], d, min(r, .49 * min(w, h, d)), { n: 1 }); const S = [w / 2, h / 2, d / 2], pos = [], idx = [], line = s => { const l = s - r, o = []; for (let i = a; i > 0; i--) o.push(-l - r * tan(i / a * PI / 4)); for (let i = 0; i <= m; i++) o.push(lerp(-l, l, i / m)); for (let i = 1; i <= a; i++) o.push(l + r * tan(i / a * PI / 4)); return l < 1e-6 ? o.filter((v, i) => i === 0 || abs(v - o[i - 1]) > 1e-9) : o; };
  for (let ax = 0; ax < 3; ax++) for (const sg of [-1, 1]) {
    const b = (ax + 1) % 3, c = (ax + 2) % 3, L1 = line(S[b]), L2 = line(S[c]), base = pos.length / 3;
    for (const q of L2) for (const p of L1) { const P = [0, 0, 0]; P[ax] = sg * S[ax]; P[b] = p; P[c] = q; const C = P.map((v, i) => clamp(v, -S[i] + r, S[i] - r)), D = P.map((v, i) => v - C[i]), l = hypot(...D) || 1, O = C.map((v, i) => v + D[i] / l * r);
      if (puff) { const k = [0, 1, 2].map(i => cos(clamp(O[i] / S[i], -1, 1) * PI / 2)); O[ax] += sg * puff * (k[b] * k[c]) ** .55; } pos.push(...(warp ? warp(...O) : O)); }
    const n1 = L1.length; for (let j = 0; j < L2.length - 1; j++) for (let i = 0; i < n1 - 1; i++) { const q = base + j * n1 + i; sg > 0 ? idx.push(q, q + 1, q + n1 + 1, q, q + n1 + 1, q + n1) : idx.push(q, q + n1 + 1, q + 1, q, q + n1, q + n1 + 1); }
  } return soft(geoOf(pos, idx));
}
export function slab(pts, h, bevel = 0, { n = 2, holes = [], crease = 40 } = {}) {              // 평면 도형을 z로 두껍게 (가운데가 0), 앞뒤 모서리는 둥글게
  const cw = l => THREE.ShapeUtils.area(l.map(p => new THREE.Vector2(...p))) < 0, O = cw(pts) ? [...pts].reverse() : pts, H = holes.map(l => cw(l) ? l : [...l].reverse()), pos = [], idx = [];
  const inset = (l, d) => l.map((p, i) => { const a = l[(i - 1 + l.length) % l.length], b = l[(i + 1) % l.length], n1 = [p[1] - a[1], a[0] - p[0]], n2 = [b[1] - p[1], p[0] - b[0]], l1 = hypot(...n1) || 1, l2 = hypot(...n2) || 1, x = n1[0] / l1 + n2[0] / l2, y = n1[1] / l1 + n2[1] / l2, q = max(.6, (x * x + y * y) / 2); return [p[0] - x / q * d, p[1] - y / q * d]; });
  const lv = []; if (bevel) for (let i = 0; i <= n; i++) { const t = i / n * PI / 2; lv.push([bevel * (1 - sin(t)), -h / 2 + bevel * (1 - cos(t))]); } else lv.push([0, -h / 2]); for (const [d, z] of [...lv].reverse()) lv.push([d, -z]); const all = [O, ...H], capA = [], capB = [];
  for (const l of all) { const base = pos.length / 3, N = l.length; lv.forEach(([d, z]) => inset(l, d).forEach(p => pos.push(p[0], p[1], z))); for (let j = 0; j < lv.length - 1; j++) for (let i = 0; i < N; i++) { const a = base + j * N + i, b = base + j * N + (i + 1) % N; idx.push(a, b, b + N, a, b + N, a + N); } for (let i = 0; i < N; i++) { capA.push(base + i); capB.push(base + (lv.length - 1) * N + i); } }
  const v2 = l => inset(l, lv[0][0]).map(p => new THREE.Vector2(...p)), T = THREE.ShapeUtils.triangulateShape(v2(O), H.map(v2)); for (const [a, b, c] of T) idx.push(capB[a], capB[b], capB[c], capA[a], capA[c], capA[b]); return soft(geoOf(pos, idx), crease);
}
export function tube(pts, r = .02, { n = 24, s = 8, closed = false, flat = 1, caps = true, straight = false } = {}) {      // 점을 잇는 관. r은 수나 t의 함수
  const P = pts.map(p => p.isVector3 ? p : V(...p)), c = straight ? { getPointAt: t => { const q = t * (P.length - 1), i = min(P.length - 2, floor(q)); return P[i].clone().lerp(P[i + 1], q - i); } } : new THREE.CatmullRomCurve3(P, closed, 'centripetal'); if (straight) n = P.length - 1;
  const at = [], T = []; for (let i = 0; i <= n; i++) at.push(c.getPointAt(i / n)); for (let i = 0; i <= n; i++) T.push(at[min(n, i + 1)].clone().sub(at[max(0, i - 1)]).normalize()); if (closed) T[0] = T[n] = at[1].clone().sub(at[n - 1]).normalize();
  const N = [], up = abs(T[0].y) < .9 ? V(0, 1, 0) : V(1, 0, 0); N.push(up.clone().sub(T[0].clone().multiplyScalar(up.dot(T[0]))).normalize()); for (let i = 1; i <= n; i++) { const q = new THREE.Quaternion().setFromUnitVectors(T[i - 1], T[i]); N.push(N[i - 1].clone().applyQuaternion(q)); }
  const rad = typeof r === 'function' ? r : () => r, ring = []; if (caps && !closed) for (const k of [.05, .45, .8]) ring.push([0, -sqrt(1 - k * k), k]); for (let i = 0; i <= n; i++) ring.push([i, 0, 1]); if (caps && !closed) for (const k of [.8, .45, .05]) ring.push([n, sqrt(1 - k * k), k]);
  return sheet(s, ring.length - 1, (u, v) => { const [i, o, k] = ring[round(v * (ring.length - 1))], R = rad(i / n), B = T[i].clone().cross(N[i]), a = u * TAU; return at[i].clone().addScaledVector(T[i], o * R).addScaledVector(N[i], cos(a) * R * k * flat).addScaledVector(B, sin(a) * R * k); }, { wrapU: true });
}
export const pill = (l, r, s = 8) => tube([[-l / 2, 0, 0], [l / 2, 0, 0]], r, { straight: true, s }), torus = (R, r, n = 32, s = 8) => sheet(s, n, (u, v) => { const a = u * TAU, b = v * TAU; return [cos(b) * (R + cos(a) * r), sin(a) * r, sin(b) * (R + cos(a) * r)]; }, { wrapU: true, wrapV: true });
// 잎: x로 뻗고 위(y)를 봄. bend: 끝이 처지는 정도, fold: 가운데 골, wide: 가장 넓은 자리
export const leaf = (l, w, { bend = .3, fold = .25, n = 6, t = .012, wide = .42, wave = 0, tip = 1 } = {}) => { const up = (u, v, s) => { const x = u, q = (u < wide ? sin(u / wide * PI / 2) : cos((u - wide) / (1 - wide) * PI / 2) ** tip) * w / 2, y = v * 2 - 1; return [x * l * (1 - bend * .12 * x), abs(y) * fold * q - bend * l * x * x * .6 + sin(u * 20) * wave * abs(y) + s * t * sqrt(max(0, 1 - y * y * .9)) / 2, y * q]; }; const a = sheet(n, 2, (u, v) => up(u, v, 1), { open: true, turn: true }), b = sheet(n, 2, (u, v) => up(u, v, -1), { open: true }); return [a, b]; };

// ───────── 광선 (그늘 굽기, 곡면에 붙이기) ─────────
export class Rays {
  constructor(pos, idx) {
    const n = idx.length / 3, c = new Float32Array(n * 3), o = this.o = new Uint32Array(n).map((_, i) => i); this.p = pos; this.i = idx; this.b = []; this.l = [];
    for (let t = 0; t < n; t++) for (let k = 0; k < 3; k++) c[t * 3 + k] = (pos[idx[t * 3] * 3 + k] + pos[idx[t * 3 + 1] * 3 + k] + pos[idx[t * 3 + 2] * 3 + k]) / 3;
    const make = (a, b) => { const id = this.l.length, B = [1e9, 1e9, 1e9, -1e9, -1e9, -1e9]; this.b.push(B); this.l.push([a, b, -1, -1]); for (let q = a; q < b; q++) for (let v = 0; v < 3; v++) for (let k = 0; k < 3; k++) { const x = pos[idx[o[q] * 3 + v] * 3 + k]; if (x < B[k]) B[k] = x; if (x > B[k + 3]) B[k + 3] = x; }
      if (b - a > 4) { const e = [0, 1, 2].map(k => B[k + 3] - B[k]), ax = e.indexOf(max(...e)); o.subarray(a, b).sort((x, y) => c[x * 3 + ax] - c[y * 3 + ax]); const m = (a + b) >> 1; const L = make(a, m), R = make(m, b); this.l[id][2] = L; this.l[id][3] = R; } return id; }; make(0, n);
  }
  hit(ox, oy, oz, dx, dy, dz, far = 1e9, both = true) {                                 // 가장 가까운 거리와 삼각형
    const ix = 1 / (dx || 1e-12), iy = 1 / (dy || 1e-12), iz = 1 / (dz || 1e-12), st = [0], { p, i, o } = this; let best = far, tri = -1;
    while (st.length) { const id = st.pop(), B = this.b[id]; let a = (B[0] - ox) * ix, b = (B[3] - ox) * ix, lo = min(a, b), hi = max(a, b); a = (B[1] - oy) * iy; b = (B[4] - oy) * iy; lo = max(lo, min(a, b)); hi = min(hi, max(a, b)); a = (B[2] - oz) * iz; b = (B[5] - oz) * iz; lo = max(lo, min(a, b)); hi = min(hi, max(a, b)); if (hi < max(0, lo) || lo > best) continue;
      const N = this.l[id]; if (N[2] >= 0) { st.push(N[2], N[3]); continue; }
      for (let q = N[0]; q < N[1]; q++) { const t = o[q] * 3, A = i[t] * 3, Bq = i[t + 1] * 3, C = i[t + 2] * 3, ax = p[A], ay = p[A + 1], az = p[A + 2], ex = p[Bq] - ax, ey = p[Bq + 1] - ay, ez = p[Bq + 2] - az, fx = p[C] - ax, fy = p[C + 1] - ay, fz = p[C + 2] - az, hx = dy * fz - dz * fy, hy = dz * fx - dx * fz, hz = dx * fy - dy * fx, det = ex * hx + ey * hy + ez * hz; if (both ? abs(det) < 1e-14 : det < 1e-14) continue;
        const v = 1 / det, sx = ox - ax, sy = oy - ay, sz = oz - az, u = (sx * hx + sy * hy + sz * hz) * v; if (u < 0 || u > 1) continue; const qx = sy * ez - sz * ey, qy = sz * ex - sx * ez, qz = sx * ey - sy * ex, w = (dx * qx + dy * qy + dz * qz) * v; if (w < 0 || u + w > 1) continue; const T = (fx * qx + fy * qy + fz * qz) * v; if (T > 1e-6 && T < best) { best = T; tri = o[q]; this.u = u; this.w = w; } } }
    return tri < 0 ? null : { t: best, tri, u: this.u, w: this.w };
  }
}
// 곡면(g) 위에 도형을 붙임. from: 바라보는 자리와 방향 {o: 원점, x: 오른쪽, y: 위} (도형의 평면). 광선은 -(x×y) 쪽으로 쏨
export class Skin {
  constructor(g) { this.g = g; this.r = new Rays(g.attributes.position.array, g.index.array); this.n = g.attributes.normal; }
  at(F, a, b, lift = 0) { const z = F.x.clone().cross(F.y), o = F.o.clone().addScaledVector(F.x, a).addScaledVector(F.y, b), shot = (u, v) => this.r.hit(o.x + F.x.x * u + F.y.x * v, o.y + F.x.y * u + F.y.y * v, o.z + F.x.z * u + F.y.z * v, -z.x, -z.y, -z.z), h = [shot(0, 0), shot(3e-4, 2e-4), shot(-3e-4, -2e-4)].reduce((p, q) => !p || q && q.t < p.t - .01 ? q : p); if (!h) return null; const i = this.g.index, N = V(); [1 - h.u - h.w, h.u, h.w].forEach((k, q) => N.addScaledVector(V().fromBufferAttribute(this.n, i.getX(h.tri * 3 + q)), k)); N.normalize(); return { p: o.addScaledVector(z, -h.t).addScaledVector(N, lift), n: N }; }
  patch(F, pts, { lift = .004, rings = 4, edge = .12, dome = 0, fine = .035 } = {}) { pts = pts.flatMap((p, i) => { const q = pts[(i + 1) % pts.length], n = max(1, Math.ceil(hypot(q[0] - p[0], q[1] - p[1]) / fine)); return Array.from({ length: n }, (_, k) => [lerp(p[0], q[0], k / n), lerp(p[1], q[1], k / n)]); });                        // 도형 모양의 판 (유리, 이름표)
    const cx = pts.reduce((s, p) => s + p[0], 0) / pts.length, cy = pts.reduce((s, p) => s + p[1], 0) / pts.length, pos = [], nor = [], idx = [], N = pts.length, K = [1, 1 - edge * .35, 1 - edge]; for (let i = 1; i < rings; i++) K.push((1 - edge) * (1 - i / rings)); K.push(0);
    K.forEach((k, j) => pts.forEach(p => { const h = this.at(F, cx + (p[0] - cx) * k, cy + (p[1] - cy) * k, 0) || { p: V(...(pos.length ? pos.slice(-3) : [0, 0, 0])), n: V(0, 1, 0) }, q = h.p.addScaledVector(h.n, (j === 0 ? -.3 : j === 1 ? .8 : 1) * lift + dome * (1 - k * k)); pos.push(q.x, q.y, q.z); nor.push(h.n.x, h.n.y, h.n.z); }));
    for (let j = 0; j < K.length - 1; j++) for (let i = 0; i < N; i++) { const a = j * N + i, b = j * N + (i + 1) % N; idx.push(a, b, b + N, a, b + N, a + N); } const g = geoOf(pos, idx); g.setAttribute('normal', new THREE.Float32BufferAttribute(nor, 3));
    const p = g.attributes.position, A = V().fromBufferAttribute(p, 0), B = V().fromBufferAttribute(p, 1), C = V().fromBufferAttribute(p, N * 2 + 1), z = F.x.clone().cross(F.y); if (B.sub(A).cross(C.sub(A)).dot(z) < 0) flip(g); return g;
  }
  line(F, pts, r = .004, { closed = false, lift = 0, s = 5, step: st = .03 } = {}) {                 // 곡면을 따라가는 선 (문틈, 테두리)
    const L = closed ? [...pts, pts[0]] : pts, o = []; for (let i = 0; i < L.length - 1; i++) { const l = hypot(L[i + 1][0] - L[i][0], L[i + 1][1] - L[i][1]), n = max(1, Math.ceil(l / st)); for (let k = 0; k < n; k++) { const h = this.at(F, lerp(L[i][0], L[i + 1][0], k / n), lerp(L[i][1], L[i + 1][1], k / n), lift); if (h) o.push(h.p); } } if (!closed) { const e = this.at(F, ...L.at(-1), lift); if (e) o.push(e.p); }
    return closed ? tube(o, r, { closed: true, n: o.length, s }) : tube(o, r, { straight: true, s });
  }
}
export const FRONT = (z = 5, x = 0, y = 0) => ({ o: V(x, y, z), x: V(1, 0, 0), y: V(0, 1, 0) }), BACK = () => ({ o: V(0, 0, -5), x: V(-1, 0, 0), y: V(0, 1, 0) }), LEFT = () => ({ o: V(-5, 0, 0), x: V(0, 0, 1), y: V(0, 1, 0) }), RIGHT = () => ({ o: V(5, 0, 0), x: V(0, 0, -1), y: V(0, 1, 0) }), TOP = () => ({ o: V(0, 5, 0), x: V(1, 0, 0), y: V(0, 0, -1) });

// ───────── 한 덩어리로 모으기 ─────────
export class Kit {
  constructor(o) { Object.assign(this, o); this.P = []; this.N = []; this.C = []; this.S = []; this.L = []; this.I = []; this.A = []; this.m = new THREE.Matrix4(); }
  at(x, y, z, fn, { rx = 0, ry = 0, rz = 0, s = 1, order = 'YXZ' } = {}) { const was = this.m.clone(), k = Array.isArray(s) ? s : [s, s, s]; this.m.multiply(new THREE.Matrix4().compose(V(x, y, z), new THREE.Quaternion().setFromEuler(new THREE.Euler(rx, ry, rz, order)), V(...k))); fn(this); this.m = was; return this; }
  aim(p, dir, fn, roll = 0, s = 1) { const was = this.m.clone(), q = new THREE.Quaternion().setFromUnitVectors(V(0, 1, 0), dir.clone().normalize()).multiply(new THREE.Quaternion().setFromAxisAngle(V(0, 1, 0), roll)); this.m.multiply(new THREE.Matrix4().compose(p, q, V(s, s, s))); fn(this); this.m = was; return this; }      // y축이 dir을 보게
  twin(fn) { fn(this, 1); const was = this.m.clone(); this.m.multiply(new THREE.Matrix4().makeScale(-1, 1, 1)); fn(this, -1); this.m = was; return this; }                        // 좌우로 하나씩
  add(g, M, x = 0, y = 0, z = 0, o) {
    if (x || y || z || o) return this.at(x, y, z, () => this.add(g, M), o); if (Array.isArray(g)) { g.forEach(q => this.add(q, M)); return this; }
    const p = g.attributes.position, n = g.attributes.normal, b = this.P.length / 3, nm = new THREE.Matrix3().getNormalMatrix(this.m), v = V(), w = V(), neg = this.m.determinant() < 0, fixed = typeof M.c === 'function' ? null : col(M.c);
    for (let i = 0; i < p.count; i++) { v.fromBufferAttribute(p, i); w.fromBufferAttribute(n, i); const c = fixed || col(M.c(v, w)); this.C.push(c.r, c.g, c.b); this.L.push(v.x, v.y, v.z); v.applyMatrix4(this.m); w.applyMatrix3(nm).normalize(); this.P.push(v.x, v.y, v.z); this.N.push(w.x, w.y, w.z); this.S.push(typeof M.r === 'function' ? M.r(V().fromBufferAttribute(p, i)) : M.r, M.m, M.k, M.f); this.A.push(M.ao); }
    const d = g.index; for (let i = 0; i < d.count; i += 3) { const A = b + d.getX(i), B = b + d.getX(i + 1), C = b + d.getX(i + 2); neg ? this.I.push(A, C, B) : this.I.push(A, B, C); } return this;
  }
  bounds() { const a = [1e9, 1e9, 1e9], b = [-1e9, -1e9, -1e9]; for (let i = 0; i < this.P.length; i++) { const k = i % 3; a[k] = min(a[k], this.P[i]); b[k] = max(b[k], this.P[i]); } return [a, b]; }
  fit(size, most = 1.12) { const [a, b] = this.bounds(); let s = size.map((v, k) => v / (b[k] - a[k])), g = Math.cbrt(s[0] * s[1] * s[2]); s = this.loose ? s.map(() => 1) : s.map(v => clamp(v, g / most, g * most)); { const over = max(...s.map((v, k) => v * (b[k] - a[k]) / size[k])); s = s.map(v => v / over); g = Math.cbrt(s[0] * s[1] * s[2]); }      // 상자에 맞춤. 찌그러지지 않게 most배까지만 늘이고 남으면 비워 둠. loose: 비율을 그대로 지킴
    this.bend = s.map(v => +(v / g).toFixed(2)); for (let i = 0; i < this.P.length; i++) { const k = i % 3; this.P[i] = (this.P[i] - (k === 1 ? a[1] : (a[k] + b[k]) / 2)) * s[k]; } for (let i = 0; i < this.N.length; i += 3) { const x = this.N[i] / s[0], y = this.N[i + 1] / s[1], z = this.N[i + 2] / s[2], l = hypot(x, y, z) || 1; this.N[i] = x / l; this.N[i + 1] = y / l; this.N[i + 2] = z / l; } return this; }
  shade({ rays = 48, far = .30, dark = ['#8a5a70', .16], floor = .5, power = 1 } = {}) { const n0 = this.P.length / 3, ao = new Float32Array(n0), sunk = new Uint8Array(n0);        // 틈새 그늘 굽기 (바닥에서 튀는 빛도 조금 막음)
    const R = new Rays(this.P, this.I), dirs = Array.from({ length: rays }, (_, i) => { const r = sqrt((i + .5) / rays), a = i * 2.399963; return [cos(a) * r, sin(a) * r, sqrt(1 - r * r)]; }), n = V(), t = V(), b = V();
    for (let i = 0; i < this.P.length; i += 3) { n.set(this.N[i], this.N[i + 1], this.N[i + 2]); t.set(abs(n.y) < .9 ? 0 : 1, abs(n.y) < .9 ? 1 : 0, 0).cross(n).normalize(); b.copy(n).cross(t); const ox = this.P[i] + n.x * .003, oy = this.P[i + 1] + n.y * .003, oz = this.P[i + 2] + n.z * .003; let s = 0, near = 0;
      for (const [x, y, z] of dirs) { const dx = t.x * x + b.x * y + n.x * z, dy = t.y * x + b.y * y + n.y * z, dz = t.z * x + b.z * y + n.z * z, h = R.hit(ox, oy, oz, dx, dy, dz, far); let o = h ? 1 - (h.t / far) ** .8 : 0; if (h && h.t < .045) near++; if (dy < 0) { const g = -oy / dy; if (g < far) o = max(o, floor * (1 - g / far)); } s += o; }
      ao[i / 3] = (1 - s / rays) ** power; if (near > rays * .86) sunk[i / 3] = 1; }
    for (let pass = 0; pass < 6; pass++) { const sum = new Float32Array(n0), cnt = new Uint16Array(n0); for (let t = 0; t < this.I.length; t += 3) for (let a = 0; a < 3; a++) for (let b = 0; b < 3; b++) { const p = this.I[t + a], q = this.I[t + b]; if (sunk[p] && !sunk[q]) { sum[p] += ao[q]; cnt[p]++; } } let any = 0; for (let v = 0; v < n0; v++) if (sunk[v] && cnt[v]) { ao[v] = sum[v] / cnt[v] * .92; sunk[v] = 0; any = 1; } if (!any) break; }
    return this.tint(Uint8Array.from(ao, v => round(clamp(v) * 255)), dark);
  }
  tint(bytes, dark = ['#8a5a70', .16]) {                                                 // 구워 둔 그늘을 색에 입힘
    const D = col(dark[0]); this.ao = bytes; for (let v = 0; v < bytes.length; v++) { const a = lerp(1, bytes[v] / 255, this.A[v]), k = lerp(dark[1], 1, a), i = v * 3; this.C[i] *= lerp(D.r * k, 1, a); this.C[i + 1] *= lerp(D.g * k, 1, a); this.C[i + 2] *= lerp(D.b * k, 1, a); } return this;
  }
  done() { const g = new THREE.BufferGeometry(), f = (a, n) => new THREE.Float32BufferAttribute(a, n); g.setAttribute('position', f(this.P, 3)); g.setAttribute('normal', f(this.N, 3)); g.setAttribute('color', f(this.C, 3)); g.setAttribute('aSurf', f(this.S, 4)); g.setAttribute('aLoc', f(this.L, 3)); g.setIndex(this.I); return g; }
}

// ───────── 겉면: 꼭짓점의 거칠기·쇠붙이와 결을 읽는 재질 ─────────
export const surf = s => {
  s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nattribute vec4 aSurf; attribute vec3 aLoc; varying vec4 vSurf; varying vec3 vLoc;').replace('#include <begin_vertex>', '#include <begin_vertex>\nvSurf = aSurf; vLoc = aLoc;');
  s.fragmentShader = s.fragmentShader.replace('#include <common>', `#include <common>
varying vec4 vSurf; varying vec3 vLoc;
float hh(vec3 p){ p = fract(p * vec3(.1031, .1030, .0973)); p += dot(p, p.yxz + 33.33); return fract((p.x + p.y) * p.z); }
float vn(vec3 p){ vec3 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f); return mix(mix(mix(hh(i), hh(i + vec3(1,0,0)), f.x), mix(hh(i + vec3(0,1,0)), hh(i + vec3(1,1,0)), f.x), f.y), mix(mix(hh(i + vec3(0,0,1)), hh(i + vec3(1,0,1)), f.x), mix(hh(i + vec3(0,1,1)), hh(i + vec3(1,1,1)), f.x), f.y), f.z); }
float grainH = 0.0, grainK = 0.0;`)
    .replace('#include <color_fragment>', `#include <color_fragment>
{ int kind = int(vSurf.z + .5); float f = vSurf.w; if (kind > 0) { vec3 p = vLoc * f; float fw = max(length(dFdx(p)), length(dFdy(p))), near = 1.0 - smoothstep(.25, .9, fw); vec3 fn = abs(cross(dFdx(vLoc), dFdy(vLoc)));
  if (kind == 1) { vec2 q = fn.x > fn.y && fn.x > fn.z ? p.yz : fn.y > fn.z ? p.xz : p.xy; float w = sin(q.x * 6.2832) * sin(q.y * 6.2832); grainH = w; grainK = .05 * near; diffuseColor.rgb *= 1.0 + w * .07 * near; }
  else if (kind == 2 || kind == 3) { vec3 q = kind == 2 ? p : p.yxz; float a = vn(vec3(q.x * .09, q.y * .55, q.z * .55)) * 7.0, g = abs(fract(a) - .5) * 2.0, e = vn(vec3(q.x * .5, q.y * 5.0, q.z * 5.0)); near = 1.0 - smoothstep(.5, 2.2, fw); diffuseColor.rgb *= mix(vec3(1.0), mix(vec3(.72, .60, .50), vec3(1.07), smoothstep(.0, .55, g)) * (.93 + .14 * e), near); }
  else if (kind == 4) { float a = vn(p) * .6 + vn(p * 2.3) * .4; grainH = a; grainK = .55 * near; diffuseColor.rgb *= mix(1.0, .80 + .40 * a, near); }
  else if (kind == 5) { float a = vn(p); grainH = a; grainK = .22 * near; diffuseColor.rgb *= 1.0 + (a - .5) * .10 * near; }
  else if (kind == 6) { float a = vn(p * vec3(1.0, .35, 1.0)) * .6 + vn(p * vec3(2.4, .8, 2.4)) * .4; grainH = a; grainK = .8 * near; diffuseColor.rgb *= mix(1.0, .74 + .52 * a, near); } } }`)
    .replace('#include <roughnessmap_fragment>', 'float roughnessFactor = vSurf.x;').replace('#include <metalnessmap_fragment>', 'float metalnessFactor = vSurf.y;')
    .replace('#include <normal_fragment_maps>', `#include <normal_fragment_maps>
if (grainK > 0.001) { vec3 px = dFdx(-vViewPosition), py = dFdy(-vViewPosition); float sc = length(px) / max(1e-6, length(dFdx(vLoc))) / max(1.0, vSurf.w); vec3 r1 = cross(py, normal), r2 = cross(normal, px); float det = dot(px, r1); vec3 g = sign(det) * (dFdx(grainH) * r1 + dFdy(grainH) * r2); normal = normalize(abs(det) * normal - grainK * sc * g); }`);
};
export const toy = () => { const m = new THREE.MeshStandardMaterial({ vertexColors: true }); m.onBeforeCompile = surf; m.customProgramCacheKey = () => 'toy'; return m; };
