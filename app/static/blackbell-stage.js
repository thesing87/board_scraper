// 층의 모양: 바닥, 벽(먼 벽은 높고 앞을 가리는 가까운 벽은 낮음), 소품, 횃불 불꽃, 쇠창살 문
import * as T from '/vendor/three/three.module.min.js';
import { CELL } from './blackbell-rules.js';
import { lit, U } from './blackbell-light.js';
const { PI, max, min, abs, sin, cos, sqrt } = Math, TALL = 3.3, LOW = .55;

class Mesher {
  constructor() { this.p = []; this.n = []; this.u = []; this.c = []; this.s = []; this.i = []; }
  // 네 점(반시계), 법선, 무늬 자리 네 개, 밝기 네 개(또는 하나), 빛을 읽을 자리를 옮기는 값
  quad(P, n, uv, c = 1, s = [n[0] * .3, n[2] * .3]) { const b = this.p.length / 3; for (let k = 0; k < 4; k++) { this.p.push(...P[k]); this.n.push(...n); this.u.push(...uv[k]); const v = Array.isArray(c) ? c[k] : c; this.c.push(v, v, v); this.s.push(...s); } this.i.push(b, b + 1, b + 2, b, b + 2, b + 3); }
  // 상자: 카메라에서 보이는 +x, +y, +z 면과 옆면
  box(x0, y0, z0, x1, y1, z1, s, c = 1, faces = 'xyzX') {
    const k = .235; if (faces.includes('z')) this.quad([[x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1]], [0, 0, 1], [[x0 * k, y0 * k], [x1 * k, y0 * k], [x1 * k, y1 * k], [x0 * k, y1 * k]], c, s);
    if (faces.includes('x')) this.quad([[x1, y0, z1], [x1, y0, z0], [x1, y1, z0], [x1, y1, z1]], [1, 0, 0], [[-z1 * k, y0 * k], [-z0 * k, y0 * k], [-z0 * k, y1 * k], [-z1 * k, y1 * k]], c, s);
    if (faces.includes('X')) this.quad([[x0, y0, z0], [x0, y0, z1], [x0, y1, z1], [x0, y1, z0]], [-1, 0, 0], [[z0 * k, y0 * k], [z1 * k, y0 * k], [z1 * k, y1 * k], [z0 * k, y1 * k]], c, s);
    if (faces.includes('Z')) this.quad([[x1, y0, z0], [x0, y0, z0], [x0, y1, z0], [x1, y1, z0]], [0, 0, -1], [[x1 * k, y0 * k], [x0 * k, y0 * k], [x0 * k, y1 * k], [x1 * k, y1 * k]], c, s);
    if (faces.includes('y')) this.quad([[x0, y1, z1], [x1, y1, z1], [x1, y1, z0], [x0, y1, z0]], [0, 1, 0], [[x0 * k, z1 * k], [x1 * k, z1 * k], [x1 * k, z0 * k], [x0 * k, z0 * k]], c, s);
  }
  geo() { const g = new T.BufferGeometry(), f = (n, a, k) => g.setAttribute(n, new T.BufferAttribute(new Float32Array(a), k)); f('position', this.p, 3); f('normal', this.n, 3); f('uv', this.u, 2); f('color', this.c, 3); f('aS', this.s, 2); g.setIndex(this.i); return g; }
}

export class Stage {
  constructor(F, A) {
    this.F = F; this.A = A; this.root = new T.Group(); this.junk = []; this.gone = [];
    const open = (x, y) => x >= 0 && y >= 0 && x < F.W && y < F.H && F.g[y * F.W + x] > 0;
    // 바닥
    const fl = new Mesher(), bo = new Mesher(), out = new Mesher(), br = F.end === 'boss' && F.rooms.find(q => q.boss);
    for (let y = 0; y < F.H; y++) for (let x = 0; x < F.W; x++) if (open(x, y) && F.g[y * F.W + x] !== 201) { const v = F.g[y * F.W + x], boss = br && v === 9, x0 = x * CELL, z0 = y * CELL, x1 = x0 + CELL, z1 = z0 + CELL, k = boss ? .1 : F.town ? (v === 200 ? .13 : .17) : .235, ox = boss ? br.x * CELL : 0, oz = boss ? br.y * CELL : 0, q = (a, b) => [(a - ox) * k, -(b - oz) * k]; (boss ? bo : v === 200 ? out : fl).quad([[x0, 0, z1], [x1, 0, z1], [x1, 0, z0], [x0, 0, z0]], [0, 1, 0], [q(x0, z1), q(x1, z1), q(x1, z0), q(x0, z0)], 1, [0, 0]); }
    const wall = new Mesher(), trim = new Mesher();
    const tallAt = (x, y) => !open(x, y) && (open(x, y + 1) || open(x + 1, y) || open(x + 1, y + 1)), high = (x, y) => tallAt(x, y) ? TALL : LOW;
    for (let y = 0; y < F.H; y++) for (let x = 0; x < F.W; x++) {
      if (open(x, y)) continue; let any = false, sx = 0, sz = 0; for (let b = -1; b <= 1; b++) for (let a = -1; a <= 1; a++) if (open(x + a, y + b)) { any = true; const w = a && b ? .5 : 1; sx += a * w; sz += b * w; } if (!any) continue;
      const x0 = x * CELL, z0 = y * CELL, x1 = x0 + CELL, z1 = z0 + CELL, h = high(x, y), l = Math.hypot(sx, sz) || 1, sh = [sx / l * 1.5, sz / l * 1.5];
      wall.box(x0, h, z0, x1, h, z1, sh, h > 1 ? .1 : .3, 'y');
      for (const [a, b, f] of [[0, 1, 'z'], [1, 0, 'x']]) {
        const op = open(x + a, y + b), nh = op ? 0 : any && !op && nearOpen(x + a, y + b) ? high(x + a, y + b) : 0; if (nh >= h) continue;
        if (!op) { wall.box(x0, nh, z0, x1, h, z1, sh, .3, f); continue; }
        wall.box(x0, 0, z0, x1, h, z1, [a * .3, b * .3], 1, f); if (h < 1) continue;
        // 밑돌림, 윗돌림, 두 칸마다 벽기둥, 기둥 사이 뾰족아치
        const along = f === 'z' ? x : y, s = [a * .55, b * .55], same = k => f === 'z' ? !open(x + k, y) && open(x + k, y + 1) : !open(x, y + k) && open(x + 1, y + k);
        const put = (p0, p1, out, y0, y1, c = 1, fs = 'xyzXZ') => f === 'z' ? trim.box(x0 + p0, y0, z1 - .02, x0 + p1, y1, z1 + out, s, c, fs) : trim.box(x1 - .02, y0, z0 + p0, x1 + out, y1, z0 + p1, s, c, fs);
        put(0, CELL, .13, 0, .3, .92, 'xyz'); put(0, CELL, .12, 2.98, 3.3, .7, 'xyz');
        if (!(along & 1)) { const w = .27; put(same(-1) ? -w : 0, w, .24, 0, 3.02, .98); put(same(-1) ? -w - .07 : 0, w + .07, .31, 0, .46, .9); put(same(-1) ? -w - .07 : 0, w + .07, .31, 2.1, 2.26, .95); }
        if (!same(1) && (along & 1)) put(CELL - .27, CELL, .24, 0, 3.02, .98);
        // 아치의 한쪽 팔: 짝수 칸은 왼쪽 기둥에서 올라가고 홀수 칸은 내려옴
        if (same(along & 1 ? -1 : 1)) for (let k = 0; k < 6; k++) { const at = t => { const u = 1.73 * t; return [along & 1 ? CELL - .27 - u : .27 + u, 2.14 + .82 * sqrt(1 - (1 - t) ** 2) * .86 + .1 * t]; }, [p, q] = at(k / 6), [p2, q2] = at((k + 1) / 6); put(min(p, p2), max(p, p2), .15, min(q, q2) - .02, max(q, q2) + .15, .95, 'xyzXZ'); }
      }
    }
    function nearOpen(x, y) { for (let b = -1; b <= 1; b++) for (let a = -1; a <= 1; a++) if (open(x + a, y + b)) return true; return false; }
    const add = (geo, m, cast, get = true) => { const o = new T.Mesh(geo, m); o.castShadow = cast; o.receiveShadow = get; o.frustumCulled = false; this.root.add(o); this.junk.push(geo); return o; };
    this.pit(F, wall, trim);
    for (const [x0, z0, x1, z1] of F.rails || []) { const s = [0, 0]; trim.box(x0, 0, z0, x1, .72, z1, s, .82, 'xyzXZ'); trim.box(x0 - .07, .72, z0 - .07, x1 + .07, .86, z1 + .07, s, 1, 'xyzXZ'); for (const [x, z] of [[x0, z0], [x1 - .5, z1 - .5]]) { trim.box(x - .08, 0, z - .08, x + .58, 1.12, z + .58, s, .9, 'xyzXZ'); trim.box(x - .15, 1.12, z - .15, x + .65, 1.26, z + .65, s, 1, 'xyzXZ'); } }
    if (fl.i.length) add(fl.geo(), F.town ? A.mat.yard : A.mat.floor, false); if (bo.i.length) add(bo.geo(), A.mat.boss, false); if (out.i.length) add(out.geo(), A.mat.earth, false); add(wall.geo(), A.mat.wall, false); add(trim.geo(), A.mat.trim, false);
    // 소품: 종류마다 한 번에 그림
    this.inst = {}; const by = {}; for (const p of F.props) if (!p.gone) (by[p.k] ||= []).push(p); // 하던 층을 이을 때 이미 부서진 것은 빼고
    by.torch = F.lights.filter(l => l.k === 'torch').map(l => ({ k: 'torch', x: l.x, z: l.z, y: l.y - .62, a: l.a }));
    const M = new T.Matrix4(), Q = new T.Quaternion(), Y = new T.Vector3(0, 1, 0), P = new T.Vector3(), S = new T.Vector3(); this.tmp = { M, Q, Y, P, S };
    for (const [k, L] of Object.entries(by)) { const g = A.prop[k]; if (!g) continue; const o = new T.InstancedMesh(g.geo, g.mat, L.length); o.castShadow = !['candles', 'torch'].includes(k); o.receiveShadow = true; o.frustumCulled = false; L.forEach((p, i) => { p.at = [o, i]; const s = k === 'pillar' ? p.r / .62 : k === 'statue' ? (p.r > .7 ? 1.35 : 1) : k === 'urn' ? .85 + (i * 7 % 5) * .08 : p.s || 1; o.setMatrixAt(i, M.compose(P.set(p.x, p.y || 0, p.z), Q.setFromAxisAngle(Y, p.a), S.set(s, s, s))); }); this.root.add(o); this.inst[k] = o; }
    if (F.gate.length) this.bars(F, A, add);
    // 불꽃과 빛무리
    const cold = l => l.k === 'altar' || l.k === 'deep' ? 1 : 0, fire = F.lights.filter(l => l.k !== 'seal').map((l, i) => l.k === 'torch' ? [l.x + sin(l.a) * .16, l.y + .06, l.z + cos(l.a) * .16, .62, i, 0] : l.k === 'coal' ? [l.x, l.flat ? .72 : 1.0, l.z, l.flat ? .55 : 1.0, i, 0] : l.k === 'altar' ? [l.x, 1.05, l.z, .85, i, 1] : l.k === 'fire' ? [l.x, .3, l.z, 1.55, i, 0] : l.k === 'lamp' ? [l.x, l.y - .1, l.z, .26, i, 0] : l.k === 'deep' ? [l.x, -1.4, l.z, .9, i, 1] : [l.x, .42, l.z, .3, i, cold(l)]);
    this.root.add(this.flame = flames(fire, this.junk));
    // 계단을 막은 푸른 불: 계단지기가 쓰러지면 꺼짐
    if (F.pit && !F.town) { this.root.add(this.ward = flames(Array.from({ length: 7 }, (_, i) => [F.pit.x + .35 + i * .55, .02, F.pit.z + F.pit.l + .1, .8 + (i % 2) * .16, i + 60, 1]), this.junk)); }
  }
  /* 아래로 내려가는 계단: 앞에서 뒤(-z)로 내려감 */
  pit(F, wall, trim) {
    if (!F.pit) return;
    const { x, z, w, l } = F.pit, n = 9, D = 3, s = [0, 0], lip = .22;
    for (let i = 0; i < n; i++) { const y = -(i + 1) * D / n, z1 = z + l - i * l / n, z0 = z1 - l / n, c = max(F.town ? .5 : .08, 1 - i / n) * (F.town ? 2.6 : 1); trim.quad([[x, y, z1], [x + w, y, z1], [x + w, y, z0], [x, y, z0]], [0, 1, 0], [[x * .235, z1 * .235], [(x + w) * .235, z1 * .235], [(x + w) * .235, z0 * .235], [x * .235, z0 * .235]], [c * .4, c * .4, c * 1.3, c * 1.3], s); }
    const k = .235, dark = [F.town ? .5 : .06, .5, .95, .95], W = (P, nn, uv, c) => wall.quad(P, nn, uv, c, s);
    W([[x, -D, z], [x, -D, z + l], [x, 0, z + l], [x, 0, z]], [1, 0, 0], [[-z * k, -D * k], [-(z + l) * k, -D * k], [-(z + l) * k, 0], [-z * k, 0]], [.05, .3, .95, .8]); W([[x, -D, z], [x + w, -D, z], [x + w, 0, z], [x, 0, z]], [0, 0, 1], [[x * k, -D * k], [(x + w) * k, -D * k], [(x + w) * k, 0], [x * k, 0]], [dark[0], dark[0], .75, .75]);
    trim.box(x - lip, 0, z, x, .34, z + l + .1, s, .95, 'xyzXZ'); trim.box(x + w, 0, z, x + w + lip, .34, z + l + .1, s, .95, 'xyzXZ'); for (const a of [x - .34, x + w - .06]) { trim.box(a, 0, z + l - .1, a + .4, .8, z + l + .3, s, .95, 'xyzXZ'); trim.box(a - .06, .8, z + l - .16, a + .46, .92, z + l + .36, s, 1, 'xyzXZ'); }
  }
  /* 쇠창살 문 */
  bars(F, A, add) {
    const [g0, g1] = F.gate, mx = (g0[0] + g1[0] + 1) / 2 * CELL, mz = (g0[1] + g1[1] + 1) / 2 * CELL, turn = g0[0] === g1[0], gm = new Mesher();
    for (let i = 0; i <= 8; i++) { const x = -1.9 + i * .475; gm.box(x - .045, 0, -.045, x + .045, 2.75, .045, [0, .6], 1, 'xzXZ'); } for (const y of [.5, 1.35, 2.2]) gm.box(-2, y, -.06, 2, y + .1, .06, [0, .6], 1, 'xyzXZ');
    this.gate = add(gm.geo(), A.mat.iron, true); this.gate.position.set(mx, 0, mz); if (turn) this.gate.rotation.y = PI / 2; this.gateY = 0;
    // 문 양옆 돌기둥과 상인방
    const jm = new Mesher(); for (const s of [-1, 1]) { jm.box(s * 2 - .28, 0, -.4, s * 2 + .28, 3.1, .4, [0, 0], 1, 'xyzXZ'); jm.box(s * 2 - .38, 0, -.5, s * 2 + .38, .4, .5, [0, 0], .9, 'xyzXZ'); } jm.box(-2.3, 2.75, -.34, 2.3, 3.25, .34, [0, 0], .9, 'xyzXZ');
    const j = add(jm.geo(), A.mat.trim, true); j.position.copy(this.gate.position); j.rotation.y = this.gate.rotation.y;
  }
  smash(p) { const [o, i] = p.at || []; if (!o) return; o.setMatrixAt(i, this.tmp.M.makeScale(0, 0, 0)); o.instanceMatrix.needsUpdate = true; }
  /* 물건 위에서 살짝 떨림 (봉인석이 맞았을 때) */
  jolt(p, t) { const [o, i] = p.at || []; if (!o) return; const { M, Q, Y, P, S } = this.tmp, s = p.s || 1; o.setMatrixAt(i, M.compose(P.set(p.x + sin(t * 90) * .05 * t, 0, p.z + sin(t * 70) * .05 * t), Q.setFromAxisAngle(Y, p.a), S.set(s, s, s))); o.instanceMatrix.needsUpdate = true; }
  // 상자 뚜껑이 열린 것처럼 살짝 튀어오르게
  bump(p, t) { const [o, i] = p.at || []; if (!o) return; const { M, Q, Y, P, S } = this.tmp, s = 1 + .16 * sin(min(1, t) * PI); o.setMatrixAt(i, M.compose(P.set(p.x, 0, p.z), Q.setFromAxisAngle(Y, p.a), S.set(2 - s, s, 2 - s))); o.instanceMatrix.needsUpdate = true; }
  step(dt, open, way) { if (this.ward) { this.ward.visible = !way; } if (open && this.gate && this.gateY < 2.7) { this.gateY = min(2.7, this.gateY + dt * 1.9); this.gate.position.y = this.gateY; this.gate.visible = this.gateY < 2.6; } }
  free() { this.junk.forEach(g => g.dispose()); for (const o of Object.values(this.inst)) o.dispose(); }
}

// 불꽃: 카메라를 보는 네모에 셰이더로 그린 불. 못 보는 곳의 불은 어둡게
const NOISE = 'float h2(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); } float n2(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f); return mix(mix(h2(i), h2(i + vec2(1,0)), f.x), mix(h2(i + vec2(0,1)), h2(i + vec2(1,1)), f.x), f.y); }';
let flameMat = null;
export function flames(list, junk) {
  const g = new T.InstancedBufferGeometry(), n = list.length; g.setAttribute('position', new T.BufferAttribute(new Float32Array([-1, 0, 0, 1, 0, 0, 1, 1, 0, -1, 1, 0]), 3)); g.setIndex([0, 1, 2, 0, 2, 3]); g.instanceCount = n * 2;
  // 앞 절반은 빛무리, 뒤 절반은 불꽃
  const a = new Float32Array(n * 2 * 4), b = new Float32Array(n * 2 * 3); list.forEach(([x, y, z, s, seed, c], i) => { for (const k of [0, 1]) { const q = i + k * n; a.set([x, y, z, s], q * 4); b.set([seed * 1.37, c, k], q * 3); } });
  g.setAttribute('iP', new T.InstancedBufferAttribute(a, 4)); g.setAttribute('iK', new T.InstancedBufferAttribute(b, 3)); junk.push(g);
  flameMat ||= new T.ShaderMaterial({ uniforms: { uT: U.uT, uVis: U.uVis, uMap: U.uMap }, transparent: true, depthWrite: false, blending: T.AdditiveBlending,
    vertexShader: `attribute vec4 iP; attribute vec3 iK; varying vec2 vU; varying vec3 vK; varying float vA; uniform sampler2D uVis; uniform vec2 uMap;
void main() { vK = iK; vec4 m = viewMatrix * vec4(iP.xyz, 1.); if (iK.z > .5) { vU = vec2(position.x, position.y); m.xy += vec2(position.x * .62, position.y * 1.5 - .16) * iP.w; m.z += .25; } else { vU = vec2(position.x, position.y * 2. - 1.); m.xy += vU * iP.w * 2.6 + vec2(0., iP.w * .35); m.z += .6; }
vA = texture2D(uVis, iP.xz / uMap).r; vA *= vA; gl_Position = projectionMatrix * m; }`,
    fragmentShader: `varying vec2 vU; varying vec3 vK; varying float vA; uniform float uT; ${NOISE}
void main() { if (vA < .02) discard; vec3 col; if (vK.z < .5) { float r = length(vU), f = pow(max(0., 1. - r), 2.4) * (.34 + .05 * sin(uT * 8. + vK.x * 5.)); col = mix(vec3(1., .46, .14), vec3(.25, .55, 1.), vK.y) * f; }
else { float y = vU.y, t = uT * 1.9 + vK.x * 7., w = n2(vec2(vU.x * 1.6 + vK.x * 9., y * 2.2 - t)) - .5, w2 = n2(vec2(vU.x * 4. + vK.x * 3., y * 4.6 - t * 1.9)) - .5; float x = vU.x + (w * 1.1 + w2 * .5) * y; float wide = .62 * pow(max(0., 1. - y), .75) * smoothstep(-.06, .2, y) + .02, d = 1. - abs(x) / wide; d += w2 * .5 * y; float f = smoothstep(0., .55, d), core = smoothstep(.35, 1., d - y * .35);
vec3 warm = mix(vec3(.85, .16, .02), vec3(1., .55, .12), f) * f + vec3(1., .85, .45) * core, cold = mix(vec3(.05, .2, .8), vec3(.25, .6, 1.), f) * f + vec3(.7, .92, 1.) * core; col = mix(warm, cold, vK.y) * smoothstep(1., .55, y); }
gl_FragColor = vec4(col * vA, 1.); }` });
  const m = new T.Mesh(g, flameMat); m.frustumCulled = false; m.renderOrder = 5; return m;
}
export { NOISE, TALL };
