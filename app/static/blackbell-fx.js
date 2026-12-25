// 효과: 불티·먼지·뼛조각, 칼 궤적, 불꽃 칼날, 대장의 예고 표시, 전설 물건의 빛기둥
import * as T from '/vendor/three/three.module.min.js';
import { U } from './blackbell-light.js';
import { NOISE } from './blackbell-stage.js';
const { PI, random, sin, cos, min, max } = Math, TAU = PI * 2, R = (a, b) => a + random() * (b - a);
const ADD = { transparent: true, depthWrite: false, blending: T.AdditiveBlending };

// 알갱이 묶음 하나. 자리가 다 차면 가장 오래된 것을 다시 씀
export class Dust {
  constructor(n, glow) {
    this.n = n; this.k = 0; this.live = 0; this.P = new Float32Array(n * 3); this.V = new Float32Array(n * 3); this.C = new Float32Array(n * 4); this.S = new Float32Array(n); this.D = new Float32Array(n * 6);      // D: 나이, 수명, 무게, 끌림, 크기, 커짐
    const g = this.g = new T.BufferGeometry(); g.setAttribute('position', this.aP = new T.BufferAttribute(this.P, 3).setUsage(T.DynamicDrawUsage)); g.setAttribute('aC', this.aC = new T.BufferAttribute(this.C, 4).setUsage(T.DynamicDrawUsage)); g.setAttribute('aS', this.aS = new T.BufferAttribute(this.S, 1).setUsage(T.DynamicDrawUsage)); this.px = { value: 900 };
    this.o = new T.Points(g, new T.ShaderMaterial({ transparent: true, depthWrite: false, blending: glow ? T.AdditiveBlending : T.NormalBlending, uniforms: { uPx: this.px },
      vertexShader: 'attribute vec4 aC; attribute float aS; varying vec4 vC; uniform float uPx; void main() { vC = aC; vec4 m = modelViewMatrix * vec4(position, 1.); gl_Position = projectionMatrix * m; gl_PointSize = aS * uPx / -m.z; if (aS <= 0.) gl_Position = vec4(2., 2., 2., 1.); }',
      fragmentShader: `varying vec4 vC; void main() { float r = length(gl_PointCoord - .5) * 2.; ${glow ? 'float f = pow(max(0., 1. - r), 1.6);' : 'float f = smoothstep(1., .45, r);'} gl_FragColor = vec4(vC.rgb, vC.a * f); }` })); this.o.frustumCulled = false; this.o.renderOrder = glow ? 7 : 6; this.S.fill(0);
  }
  add(x, y, z, vx, vy, vz, life, size, col, a = 1, grav = 0, drag = 0, grow = 0) { const i = this.k; this.k = (i + 1) % this.n; this.P.set([x, y, z], i * 3); this.V.set([vx, vy, vz], i * 3); this.C.set([col[0], col[1], col[2], a], i * 4); this.D.set([0, life, grav, drag, size, grow], i * 6); this.S[i] = size; this.A ||= new Float32Array(this.n); this.A[i] = a; }
  step(dt) {
    const { P, V, C, S, D, n } = this; for (let i = 0; i < n; i++) { const d = i * 6; if (!(D[d + 1] > 0)) continue; const t = D[d] += dt; if (t >= D[d + 1]) { D[d + 1] = 0; S[i] = 0; continue; } const q = t / D[d + 1], k = i * 3, f = Math.exp(-D[d + 3] * dt); V[k] *= f; V[k + 1] = V[k + 1] * f - D[d + 2] * dt; V[k + 2] *= f; P[k] += V[k] * dt; P[k + 1] += V[k + 1] * dt; P[k + 2] += V[k + 2] * dt; if (P[k + 1] < .03 && D[d + 2] > 0) { P[k + 1] = .03; V[k + 1] *= -.35; V[k] *= .6; V[k + 2] *= .6; } C[i * 4 + 3] = this.A[i] * (1 - q * q); S[i] = D[d + 4] * (1 + D[d + 5] * q); }
    this.aP.needsUpdate = this.aC.needsUpdate = this.aS.needsUpdate = true;
  }
}

// 부채꼴 띠: 칼 궤적과 불꽃 칼날. u는 각도(0~1), v는 안쪽→바깥쪽
function sector(half, r0, r1, n = 36) { const p = [], u = [], x = []; for (let i = 0; i <= n; i++) { const a = -half + 2 * half * i / n; for (const [r, v] of [[r0, 0], [r1, 1]]) { p.push(sin(a) * r, 0, cos(a) * r); u.push(i / n, v); } if (i < n) { const b = i * 2; x.push(b, b + 1, b + 2, b + 1, b + 3, b + 2); } } const g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(p, 3)); g.setAttribute('uv', new T.Float32BufferAttribute(u, 2)); g.setIndex(x); return g; }

export class Fx {
  constructor(sc) {
    this.sc = sc; this.glow = new Dust(640, true); this.dust = new Dust(280, false); sc.add(this.glow.o, this.dust.o); this.lamps = []; this.shake = 0;
    const arcG = sector(1.5, .42, 1), arcM = () => new T.ShaderMaterial({ ...ADD, side: T.DoubleSide, uniforms: { uQ: { value: 0 }, uC: { value: new T.Color() }, uH: { value: 0 }, uT: U.uT }, vertexShader: 'varying vec2 vU; void main() { vU = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }',
      fragmentShader: `varying vec2 vU; uniform float uQ, uH, uT; uniform vec3 uC; ${NOISE} void main() { float head = uQ * 1.5, tail = head - .75, a = smoothstep(tail, head, vU.x) * step(vU.x, head) * smoothstep(1., .55, uQ); float e = pow(vU.y, 1.8) * smoothstep(1., .94, vU.y); float n = .55 + .9 * n2(vec2(vU.x * 9. - uT * 3., vU.y * 5.)) * uH + .45 * (1. - uH); gl_FragColor = vec4((uC * e * n * 1.5 + vec3(1., .96, .88) * smoothstep(.8, .97, vU.y) * smoothstep(1., .97, vU.y) * .9) * a, 1.); }` });
    this.arcs = [0, 1, 2, 3, 4].map(() => { const m = new T.Mesh(arcG, arcM()); m.visible = false; m.frustumCulled = false; m.renderOrder = 6; sc.add(m); return { m, t: 9, d: 1 }; });
    // 회오리: 한 바퀴 도는 띠
    this.ring = new T.Mesh(sector(PI, .35, 1, 64), new T.ShaderMaterial({ ...ADD, side: T.DoubleSide, uniforms: { uA: { value: 0 }, uC: { value: new T.Color() }, uT: U.uT }, vertexShader: 'varying vec2 vU; void main() { vU = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }',
      fragmentShader: `varying vec2 vU; uniform float uA, uT; uniform vec3 uC; ${NOISE} void main() { float t = pow(vU.x, 1.6), e = pow(vU.y, 1.5) * smoothstep(1., .93, vU.y), n = .5 + .8 * n2(vec2(vU.x * 12., vU.y * 5. - uT * 6.)); gl_FragColor = vec4((uC * e * n * 1.5 + vec3(1., .9, .7) * smoothstep(.82, .96, vU.y) * smoothstep(1., .97, vU.y)) * t * uA, 1.); }` })); this.ring.visible = false; this.ring.frustumCulled = false; this.ring.renderOrder = 6; sc.add(this.ring);
    // 날아가는 불꽃 칼날
    const wg = sector(.95, .5, 1), wm = new T.ShaderMaterial({ ...ADD, side: T.DoubleSide, uniforms: { uT: U.uT }, vertexShader: 'varying vec2 vU; void main() { vU = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }', fragmentShader: `varying vec2 vU; uniform float uT; ${NOISE} void main() { float side = smoothstep(0., .3, vU.x) * smoothstep(1., .7, vU.x), n = n2(vec2(vU.x * 7., vU.y * 4. + uT * 9.)); float e = pow(vU.y, 2.2) * smoothstep(1., .92, vU.y), b = smoothstep(.12 + n * .55, 1., vU.y); gl_FragColor = vec4((mix(vec3(.9, .16, .02), vec3(1., .62, .16), vU.y) * b * 1.7 + vec3(1., .9, .6) * smoothstep(.8, .96, vU.y) * smoothstep(1., .97, vU.y) * 1.4) * side * (.35 + e), 1.); }` });
    this.waves = [0, 1, 2, 3, 4, 5].map(() => { const m = new T.Mesh(wg, wm); m.visible = false; m.frustumCulled = false; m.renderOrder = 6; m.scale.setScalar(1.35); sc.add(m); return m; });
    // 바닥 표시: 부채꼴·고리·줄(대장의 예고), 퍼지는 충격, 불길
    this.more();
    const pg = new T.PlaneGeometry(2, 2).rotateX(-PI / 2), mk = () => new T.ShaderMaterial({ ...ADD, uniforms: { uK: { value: 0 }, uQ: { value: 0 }, uW: { value: 1 }, uT: U.uT, uC: { value: new T.Color(1, .22, .06) } }, vertexShader: 'varying vec2 vP; void main() { vP = vec2(position.x, position.z); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }',
      fragmentShader: `varying vec2 vP; uniform float uK, uQ, uW, uT; uniform vec3 uC; ${NOISE}
void main() { float r = length(vP), a = 0., g = n2(vP * 5. + uT * .6); if (uK < .5) { float an = abs(atan(vP.x, vP.y)); if (an > uW || r > 1.) discard; float ed = max(smoothstep(.93, 1., r), smoothstep(uW - .05 / max(r, .08), uW, an)); a = .2 + .5 * step(r, uQ) * (.55 + .45 * g) + ed * .8; }
else if (uK < 1.5) { if (r > 1.) discard; a = .2 + .5 * step(r, uQ) * (.55 + .45 * g) + smoothstep(.93, 1., r) * .8; }
else if (uK < 2.5) { if (abs(vP.x) > uW || vP.y < 0.) discard; float ed = smoothstep(uW - .03, uW, abs(vP.x)); a = .18 + .5 * step(vP.y, uQ) * (.55 + .45 * g) + ed * .6; }
else if (uK < 3.5) { float d = abs(r - uQ * .95); if (r > 1.) discard; a = smoothstep(.16, 0., d) * (1. - uQ) * 1.6 + smoothstep(uQ, 0., r) * (1. - uQ) * .5; }
else if (uK > 4.5) { if (r > 1.) discard; float an = atan(vP.x, vP.y), c = 9.; for (int i = 0; i < 7; i++) { float b = float(i) * .8976 + .5 * sin(float(i) * 2.3), w = abs(sin((an - b) * .5 + .16 * n2(vec2(r * 7., float(i) * 5.)) - .08)) * r; c = min(c, w); } float e = smoothstep(.07 * (1.1 - r), 0., c) + .35 * smoothstep(.25, 0., c) * (1. - r); a = e * uQ * smoothstep(1., .6, r); gl_FragColor = vec4(uC * a * (.8 + .4 * g), 1.); return; }
else { if (r > 1.) discard; float f = n2(vP * 3.4 + vec2(0., -uT * 1.4)) * .7 + n2(vP * 8. + vec2(uT, -uT * 2.)) * .5; a = smoothstep(.35, .95, f * (1.25 - r)) * 1.5 * uQ; gl_FragColor = vec4(mix(vec3(.9, .14, .02), vec3(1., .7, .2), a) * a, 1.); return; }
gl_FragColor = vec4(uC * a, 1.); }` });
    this.flats = Array.from({ length: 24 }, () => { const m = new T.Mesh(pg, mk()); m.visible = false; m.frustumCulled = false; m.renderOrder = 3; m.position.y = .05; sc.add(m); return m; }); this.rings = [];
    // 빛기둥
    const bg = new T.CylinderGeometry(.13, .2, 1, 14, 1, true).translate(0, .5, 0); this.beams = Array.from({ length: 8 }, () => { const m = new T.Mesh(bg, new T.ShaderMaterial({ ...ADD, side: T.DoubleSide, uniforms: { uC: { value: new T.Color() }, uT: U.uT }, vertexShader: 'varying vec2 vU; varying float vF; void main() { vU = uv; vec3 n = normalize(normalMatrix * normal); vF = abs(n.z); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }', fragmentShader: `varying vec2 vU; varying float vF; uniform vec3 uC; uniform float uT; ${NOISE} void main() { float a = pow(1. - vU.y, 1.5) * pow(vF, 1.6) * (.75 + .5 * n2(vec2(vU.x * 6., vU.y * 5. - uT * 1.2))); gl_FragColor = vec4(uC * a, 1.); }` })); m.visible = false; m.frustumCulled = false; m.renderOrder = 6; sc.add(m); return m; });
  }
  /* 정식 게임에서 더한 것: 떠도는 칼날, 화살, 푸른 문 */
  more() {
    this.blades = [0, 1].map(() => { const m = new T.Mesh(this.ring.geometry, this.ring.material.clone()); m.material.uniforms.uT = U.uT; m.visible = false; m.frustumCulled = false; m.renderOrder = 6; this.sc.add(m); return m; });
    const a = new T.CylinderGeometry(.022, .022, .95, 5).rotateX(PI / 2), b = new T.ConeGeometry(.06, .2, 5).rotateX(PI / 2).translate(0, 0, .55), mat = new T.MeshBasicMaterial({ color: 0xd8c7a0 }), tip = new T.MeshBasicMaterial({ color: 0xff9a4a });
    this.arrows = Array.from({ length: 12 }, () => { const o = new T.Group(); o.add(new T.Mesh(a, mat), new T.Mesh(b, tip)); o.visible = false; this.sc.add(o); return o; });
    const dg = new T.PlaneGeometry(2, 3).translate(0, 1.5, 0); this.doors = [0, 1].map(() => { const m = new T.Mesh(dg, new T.ShaderMaterial({ ...ADD, side: T.DoubleSide, uniforms: { uT: U.uT, uA: { value: 0 } }, vertexShader: 'varying vec2 vU; void main() { vU = uv * 2. - 1.; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }',
      fragmentShader: `varying vec2 vU; uniform float uT, uA; ${NOISE} void main() { vec2 p = vU; p.x *= 1.02; float r = length(p) / max(uA, .01), an = atan(p.y, p.x), n = n2(vec2(an * 2. + uT * .8, r * 4. - uT * 1.6)) * .6 + n2(vec2(an * 5. - uT, r * 9. - uT * 3.)) * .4; if (r > 1.) discard; float rim = smoothstep(.62, .9, r + n * .16) * smoothstep(1., .92, r), in_ = (1. - r) * .5 + n * .55 * smoothstep(1., .2, r); gl_FragColor = vec4(vec3(.12, .42, 1.) * in_ * 1.1 + vec3(.55, .85, 1.) * rim * 1.7, 1.); }` })); m.visible = false; m.frustumCulled = false; m.renderOrder = 5; m.rotation.y = PI / 4; this.sc.add(m); return m; });
  }
  slash(x, y, z, a, r, dur, col, flip, tilt = .2, hot = 0) { const q = this.arcs.reduce((b, c) => c.t / c.d > b.t / b.d ? c : b); q.t = 0; q.d = dur; q.m.visible = true; q.m.position.set(x, y, z); q.m.rotation.set(0, a, 0, 'YXZ'); q.m.rotateX(.1); q.m.rotateZ(flip ? PI - tilt : tilt); q.m.scale.set(r, r, r); q.m.material.uniforms.uC.value.setRGB(...col); q.m.material.uniforms.uH.value = hot; }
  /* 층이 바뀔 때 남은 효과를 지움 */
  clear() { this.lamps = []; this.rings = []; this.shake = 0; for (const d of [this.glow, this.dust]) { d.D.fill(0); d.S.fill(0); d.step(0); } for (const q of this.arcs) q.m.visible = false; for (const m of [...this.beams, ...this.waves, ...this.blades, ...this.arrows, ...this.doors, this.ring]) m.visible = false; }
  lamp(x, y, z, r, col, dur) { this.lamps.push({ x, y, z, r, col, t: 0, d: dur }); if (this.lamps.length > 6) this.lamps.shift(); }
  shock(x, z, r, dur, col = [1, .5, .16]) { this.rings.push({ x, z, r, t: 0, d: dur, col }); if (this.rings.length > 4) this.rings.shift(); }
  sparks(x, y, z, n, col, sp = 4, a = null, up = 2) { for (let i = 0; i < n; i++) { const q = a == null ? random() * TAU : a + R(-.7, .7), v = R(.3, 1) * sp; this.glow.add(x, y, z, sin(q) * v, R(-.3, 1) * up + 1, cos(q) * v, R(.22, .55), R(.06, .13), col, 1, 9, 1.5); } }
  chips(x, y, z, n, col, a = null, sp = 3) { for (let i = 0; i < n; i++) { const q = a == null ? random() * TAU : a + R(-.8, .8), v = R(.3, 1) * sp, k = R(.75, 1.15); this.dust.add(x + R(-.15, .15), y + R(-.3, .3), z + R(-.15, .15), sin(q) * v, R(.5, 3), cos(q) * v, R(.5, 1), R(.05, .12), [col[0] * k, col[1] * k, col[2] * k], 1, 11, .4); } }
  puff(x, y, z, n, col, size = .7, a = .35, sp = 1.2) { for (let i = 0; i < n; i++) { const q = random() * TAU, v = R(.2, 1) * sp; this.dust.add(x + sin(q) * .2, y + R(0, .2), z + cos(q) * .2, sin(q) * v, R(.1, .7), cos(q) * v, R(.5, 1.1), size * R(.6, 1.2), col, a * R(.6, 1), -.3, 1.8, 1.4); } }
  ember(x, y, z, col = [1, .5, .15], s = .09) { this.glow.add(x, y, z, R(-.4, .4), R(.6, 1.8), R(-.4, .4), R(.4, .9), s * R(.6, 1.2), col, .9, -.6, .8); }
  step(dt, sim) {
    this.glow.step(dt); this.dust.step(dt); this.shake = max(0, this.shake - dt * 2.6);
    for (const q of this.arcs) if (q.m.visible) { q.t += dt; q.m.material.uniforms.uQ.value = min(1, q.t / q.d); if (q.t >= q.d) q.m.visible = false; }
    let k = 0; const flat = (kind, x, z, a, r, w, q, c) => { const m = this.flats[k++]; if (!m) return; m.visible = true; m.position.set(x, .05 + k * .004, z); m.rotation.y = a; m.scale.set(r, 1, r); const u = m.material.uniforms; u.uK.value = kind; u.uW.value = w; u.uQ.value = q; u.uC.value.setRGB(...c); };
    for (const m of sim.marks) flat(m.k === 'fan' ? 0 : m.k === 'ring' ? 1 : 2, m.f && m.k !== 'line' ? m.f.x : m.x, m.f && m.k !== 'line' ? m.f.z : m.z, m.f && m.f.st === 'wind' ? m.f.a : m.a, m.r, m.k === 'line' ? m.w / m.r : m.w || 1, m.t / m.dur, m.gas ? [.45, .9, .12] : [1, .2, .05]);
    for (const f of sim.fires) flat(f.k === 'crack' ? 5 : 4, f.x, f.z, f.x * 7, f.r * 1.15, 1, min(1, f.t * 5) * min(1, (f.dur - f.t) * 2), f.k === 'crack' ? [1.5, .62, .16] : [1, .5, .1]);
    for (const f of sim.blaze) flat(4, f.x, f.z, f.x * 5, f.r * 1.1, 1, min(1, f.t * 3) * min(1, (f.dur - f.t) * 2), [1, .4, .1]);
    const now = sim.t; sim.F.lights.forEach(l => { if (l.k !== 'seal' || sim.F.props[l.p].gone) return; if (Math.hypot(l.x - sim.p.x, l.z - sim.p.z) < 16) { flat(1, l.x, l.z, 0, 1.5 + .06 * sin(now * 2), 1, 0, [.55, .22, 1]); this.lamps.push({ x: l.x, y: 1.3, z: l.z, r: 7, col: [1.5 + .3 * sin(now * 3), .55, 2.8], t: 0, d: 1e-4 }); if (random() < dt * 9) this.glow.add(l.x + R(-.5, .5), R(.2, 1.4), l.z + R(-.5, .5), 0, R(.3, .8), 0, 1.1, .12, [.7, .3, 1], .9); } });
    this.rings = this.rings.filter(r => (r.t += dt) < r.d); for (const r of this.rings) flat(3, r.x, r.z, 0, r.r, 1, r.t / r.d, r.col); for (let i = k; i < this.flats.length; i++) this.flats[i].visible = false;
    // 움직이는 불빛 네 개: 밝은 것부터
    const L = this.lamps.map(l => { const q = 1 - l.t / l.d; return [l.x, l.y, l.z, l.r, l.col.map(v => v * q * q)]; }); this.lamps = this.lamps.filter(l => (l.t += dt) < l.d); for (const s of sim.shots) L.push([s.x, .9, s.z, s.k === 'wave' ? 5.5 : 2.8, s.k === 'wave' ? [3.2, 1.3, .3] : s.k === 'arrow' ? [.5, .3, .15] : [1.3, .35, 1.5]]); for (const q of sim.storms) L.push([q.x, .9, q.z, 4.5, [1.6, .8, .3]]); for (const d of this.doors) if (d.visible) L.push([d.position.x, 1.4, d.position.z, 6, [.5, 1.3, 2.8]]); for (const f of sim.fires) L.push([f.x, .6, f.z, f.r * 2.2, [1.6, .55, .12]]); if (sim.boss && sim.boss.hp > 0 && !sim.town) L.push([sim.boss.x + .8, 3.4, sim.boss.z + .8, 8.5, [2.6, 1.25, .6]]);      // 대장 위의 잿불 빛: 어두운 방에서도 몸짓이 보이게
    L.sort((a, b) => b[4][0] + b[4][2] - a[4][0] - a[4][2]); for (let i = 0; i < 4; i++) { const l = L[i]; if (l) { U.uLp.value[i].set(l[0], l[1], l[2], l[3]); U.uLc.value[i].set(...l[4]); } else { U.uLp.value[i].set(0, -99, 0, .01); U.uLc.value[i].set(0, 0, 0); } }
  }
}
export { R };
