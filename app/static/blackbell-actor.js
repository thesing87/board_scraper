// 캐릭터: 뼈마다 미리 뽑아 둔 회전 표본을 이어서 움직임. 동작이 바뀌면 지금 자세에서 새 동작으로 부드럽게 넘어감
import * as T from '/vendor/three/three.module.min.js';
import { lit } from './blackbell-light.js';
const { min, max, abs, sin, exp, sqrt } = Math;
export const bytes = s => Uint8Array.from(atob(s), c => c.charCodeAt(0)).buffer;

// 압축한 점(0~65535)을 되돌림
export function unpack(j) {
  const g = new T.BufferGeometry(), p = new Uint16Array(bytes(j.pos)), P = new Float32Array(p.length); for (let i = 0; i < p.length; i++) { const k = i % 3; P[i] = j.lo[k] + p[i] / 65535 * (j.hi[k] - j.lo[k]); }
  g.setAttribute('position', new T.BufferAttribute(P, 3)); g.setAttribute('normal', new T.BufferAttribute(new Int8Array(bytes(j.nrm)), 3, true)); g.setAttribute('uv', new T.BufferAttribute(new Uint16Array(bytes(j.uv)), 2, true)); g.setIndex(new T.BufferAttribute(new Uint16Array(bytes(j.idx)), 1)); return g;
}

export class Kind {
  constructor(name, j, tex, h) {
    this.name = name; this.h = h; this.geo = unpack(j); this.geo.setAttribute('skinIndex', new T.BufferAttribute(new Uint8Array(bytes(j.si)), 4)); this.geo.setAttribute('skinWeight', new T.BufferAttribute(new Uint8Array(bytes(j.sw)), 4, true));
    this.bones = j.bones; this.names = j.bones.map(b => b[0]); this.tex = tex; this.grip = j.grip; this.sh = j.sh; this.nb = j.bones.length + 1; this.clips = {};
    for (const [k, c] of Object.entries(j.clips)) { const q = new Int16Array(bytes(c.q)), Q = new Float32Array(q.length); for (let i = 0; i < q.length; i++) Q[i] = q[i] / 32767; this.clips[k] = { n: c.n, loop: c.loop, q: Q, p: new Float32Array(bytes(c.p)) }; }
  }
  mat(o = {}) { const u = { uFlash: { value: 0 }, uGone: { value: 0 }, uTint: { value: new T.Color(1, 1, 1) } }; const m = new T.MeshStandardMaterial({ map: this.tex.map, normalMap: this.tex.n, roughness: .55, metalness: 0, ...(this.tex.e ? { emissive: 0xffffff, emissiveMap: this.tex.e, emissiveIntensity: 1.6 } : {}), ...o }); lit(m, { own: u, spec: .9 }); m.userData.u = u; return m; }
}

const qa = new T.Quaternion(), qb = new T.Quaternion(), qc = new T.Quaternion(), X = new T.Vector3(1, 0, 0), Y = new T.Vector3(0, 1, 0);
export class Actor {
  constructor(K, o) {
    this.K = K; const nb = K.nb; this.mat = K.mat(o); this.u = this.mat.userData.u; this.root = new T.Group(); this.mesh = new T.SkinnedMesh(K.geo, this.mat); this.mesh.frustumCulled = false; this.mesh.castShadow = this.mesh.receiveShadow = true;
    this.bones = K.bones.map(() => new T.Bone()); K.bones.forEach(([n, p, x, y, z], i) => { const b = this.bones[i]; b.name = n; if (p < 0) { b.position.set(x, y, z); this.root.add(b); } else { const q = K.bones[p]; b.position.set(x - q[2], y - q[3], z - q[4]); this.bones[p].add(b); } });
    const inv = K.bones.map(([, , x, y, z]) => new T.Matrix4().makeTranslation(-x, -y, -z)); this.root.add(this.mesh); this.mesh.bind(new T.Skeleton(this.bones, inv), new T.Matrix4());
    // 손이 없는 몸(게·늑대)은 쥐는 자리도 없음
    this.hold = new T.Bone(); this.arm = new T.Group(); this.left = new T.Group(); const at = n => this.bones[K.names.indexOf(n)];
    if (K.sh) { this.arm.position.set(...K.sh.p); this.arm.quaternion.set(...K.sh.q); at('forearm.L').add(this.arm); }
    // 왼손에 드는 것(활): 팔을 앞으로 뻗으면 곧게 섬
    if (K.grip) { this.hold.position.set(...K.grip); at('hand.R').add(this.hold); this.left.position.set(-K.grip[0], K.grip[1], K.grip[2]); this.left.rotation.y = Math.PI / 2; at('hand.L').add(this.left); }
    this.all = [...this.bones, this.hold]; this.q = new Float32Array(nb * 4); this.from = new Float32Array(nb * 4); this.p = new Float32Array(3); this.pf = new Float32Array(3); this.w = 1; this.clip = ''; this.span = .1; this.root.scale.setScalar(K.h); this.first = true;
    this.c1 = K.names.indexOf('cape1'); this.c2 = K.names.indexOf('cape2'); this.cape = { a: .12, b: .16, va: 0, vb: 0, s: 0, vs: 0 }; this.chest = K.names.indexOf('chest');
  }
  give(which, geo, mat, s) { const at = which === 'weapon' ? this.hold : which === 'left' ? this.left : this.arm; at.clear(); if (!geo) return; const m = new T.Mesh(geo, mat); m.castShadow = true; m.receiveShadow = true; m.frustumCulled = false; m.scale.setScalar(s / this.K.h); at.add(m); return m; }
  // clip의 진행 t(0~1), dt는 넘어가는 시간을 셈하는 데 씀
  pose(clip, t, dt, span = .1) {
    const c = this.K.clips[clip], nb = this.K.nb, q = this.q; if (clip !== this.clip) { this.clip = clip; this.from.set(q); this.pf.set(this.p); this.w = this.first ? 1 : 0; this.span = span; this.first = false; } if (this.w < 1) this.w = min(1, this.w + dt / this.span);
    const f = c.loop ? (t % 1 + 1) % 1 * c.n : max(0, min(1, t)) * (c.n - 1), i = Math.floor(f), u = f - i, a = (i % c.n) * nb * 4, b = (c.loop ? (i + 1) % c.n : min(c.n - 1, i + 1)) * nb * 4, w = this.w * this.w * (3 - 2 * this.w), Q = c.q, F = this.from;
    for (let k = 0; k < nb; k++) {
      const o = k * 4; let sg = Q[a + o] * Q[b + o] + Q[a + o + 1] * Q[b + o + 1] + Q[a + o + 2] * Q[b + o + 2] + Q[a + o + 3] * Q[b + o + 3] < 0 ? -u : u, x = Q[a + o] * (1 - u) + Q[b + o] * sg, y = Q[a + o + 1] * (1 - u) + Q[b + o + 1] * sg, z = Q[a + o + 2] * (1 - u) + Q[b + o + 2] * sg, r = Q[a + o + 3] * (1 - u) + Q[b + o + 3] * sg;
      if (w < 1) { const g = x * F[o] + y * F[o + 1] + z * F[o + 2] + r * F[o + 3] < 0 ? -w : w; x = F[o] * (1 - w) + x * g; y = F[o + 1] * (1 - w) + y * g; z = F[o + 2] * (1 - w) + z * g; r = F[o + 3] * (1 - w) + r * g; }
      const l = 1 / sqrt(x * x + y * y + z * z + r * r); q[o] = x * l; q[o + 1] = y * l; q[o + 2] = z * l; q[o + 3] = r * l; this.all[k].quaternion.set(q[o], q[o + 1], q[o + 2], q[o + 3]);
    }
    const pa = (i % c.n) * 3, pb = (c.loop ? (i + 1) % c.n : min(c.n - 1, i + 1)) * 3; for (let k = 0; k < 3; k++) { const v = c.p[pa + k] * (1 - u) + c.p[pb + k] * u; this.p[k] = this.pf[k] * (1 - w) + v * w; } this.bones[0].position.set(this.p[0], this.p[1], this.p[2]);
  }
  // 망토: 빠르기에 따라 뒤로 날리고 출렁임 (몸통 회전과 따로 움직이게 되돌려 줌). lift = 0~1, side = 도는 쪽으로 쏠림
  wind(dt, lift, side, t, free = 1) {
    if (this.c1 < 0) return; const c = this.cape, n = max(1, Math.ceil(dt / .017)), h = min(.05, dt) / n;
    for (let i = 0; i < n; i++) { const ta = .1 + lift * .75 + sin(t * 7.5) * .05 * (.3 + lift), tb = .14 + lift * 1.1 + sin(t * 7.5 - 1.3) * .14 * (.25 + lift); c.va += ((ta - c.a) * 90 - c.va * 11) * h; c.vb += ((tb - c.b) * 60 - c.vb * 8) * h; c.vs += ((side - c.s) * 60 - c.vs * 8) * h; c.a += c.va * h; c.b += c.vb * h; c.s += c.vs * h; }
    // 가슴의 세상 회전 = 엉덩이 x 가슴. 망토는 가슴이 숙인 만큼을 되돌리고 뒤로 듦
    qa.copy(this.bones[0].quaternion).multiply(this.bones[this.chest].quaternion); const e = 2 * Math.atan2(qa.y, qa.w); qb.setFromAxisAngle(Y, e * .8); qc.setFromAxisAngle(X, max(.02, c.a)); qb.multiply(qc); qc.setFromAxisAngle(new T.Vector3(0, 0, 1), c.s * .5); qb.multiply(qc); qa.invert().multiply(qb); const b1 = this.bones[this.c1].quaternion, b2 = this.bones[this.c2].quaternion; b1.slerp(qa, free); qc.setFromAxisAngle(X, max(-.1, c.b - c.a)); qb.setFromAxisAngle(new T.Vector3(0, 0, 1), c.s * .5); b2.slerp(qc.multiply(qb), free);
  }
  free() { this.mat.dispose(); this.mesh.skeleton.dispose(); }
}
