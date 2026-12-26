// 꿀꺽 구멍의 3D 모양 읽기와, 화면에 보이는 크기에 따라 세 단계로 나눠 그리기
// - 파일(hole/m-<이름>.bin)은 로컬 AI가 만든 모델을 mockups/games-graphics-tool/hole/pack.mjs가 묶은 것: 모양 세 단계 + 색·요철·거칠기 그림
import * as THREE from '/vendor/three/three.module.min.js';

export async function readModel(res) {
  if (!res.ok) throw Error(res.status); const file = await res.arrayBuffer(), [ver, ...len] = new Uint32Array(file, 0, 5); if (ver !== 3) throw Error('모르는 모양 ' + ver);
  let at = 20; const part = len.map(n => { const b = new Uint8Array(file, at, n); at += n; return b; }), pic = async (b, color) => { const t = new THREE.Texture(await createImageBitmap(new Blob([b], { type: 'image/webp' }), { colorSpaceConversion: 'none' })); t.flipY = false; t.anisotropy = 4; if (color) t.colorSpace = THREE.SRGBColorSpace; t.needsUpdate = true; return t; };
  const [geo, map, bumps, rough] = await Promise.all([new Response(new Blob([part[0]]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer().then(shapes), pic(part[1], true), pic(part[2]), pic(part[3])]); return { geo, map, bumps, rough };
}

// 다음 꼭짓점을 이미 나온 것으로 짐작: 같은 세모의 두 점과 그 변을 나눠 쓰는 앞 세모의 맞은편 점 (평행사변형). 어긋난 만큼만 적으면 짧아짐. pack.mjs와 hole-model.js가 같아야 함
function guess(I, n) {
  const g = new Int32Array(n * 3).fill(-1); let top = 0; for (let t = 0; t < I.length; t += 3) for (let k = 0; k < 3; k++) {
    const v = I[t + k]; if (v < top) continue; top = v + 1; const a = I[t + (k + 1) % 3], b = I[t + (k + 2) % 3], A = a < v, B = b < v; let c = -1;
    if (A && B) for (let s = t - 3; s >= 0 && s > t - 60; s -= 3) { const x = I[s], y = I[s + 1], z = I[s + 2]; if ((x === a || y === a || z === a) && (x === b || y === b || z === b)) { c = x + y + z - a - b; break; } }
    g[v * 3] = A ? a : B ? b : v - 1; g[v * 3 + 1] = A && B ? b : -1; g[v * 3 + 2] = c;
  } return g;
}
const near = (A, w, k, g, v) => { const a = g[v * 3], b = g[v * 3 + 1], c = g[v * 3 + 2]; return a < 0 ? 0 : b < 0 ? A[a * w + k] : c < 0 ? A[a * w + k] + A[b * w + k] >> 1 : A[a * w + k] + A[b * w + k] - A[c * w + k]; };
// 접선은 법선에 수직이라 각도 하나면 됨 (한 바퀴를 128로)
function side(x, y, z) { const s = z < 0 ? -1 : 1, a = -1 / (s + z), b = x * y * a; return [1 + s * x * x * a, s * b, -s * x, b, s + y * y * a, -y]; }
const open = (a, b) => { let x = a / 127, y = b / 127; const z = 1 - Math.abs(x) - Math.abs(y); if (z < 0) { const q = x; x = (1 - Math.abs(y)) * (x < 0 ? -1 : 1); y = (1 - Math.abs(q)) * (y < 0 ? -1 : 1); } const l = Math.hypot(x, y, z); return [x / l, y / l, z / l]; };
function shapes(buf) {
  const head = new Uint32Array(buf, 0, 6); let at = 24; const take = k => { const s = new Uint8Array(buf, at, k); at += k; return s; }, zag = z => z & 1 ? -(z + 1 >> 1) : z >> 1;
  return [0, 1, 2].map(l => {
    const n = head[l * 2], ni = head[l * 2 + 1], lo = take(ni), hi = take(ni), f = new Uint16Array(ni); let top = 0; for (let i = 0; i < ni; i++) { const v = top - zag(lo[i] | hi[i] << 8); f[i] = v; if (v >= top) top = v + 1; }
    const g = guess(f, n), wide = w => { const o = new Int16Array(n * w); for (let k = 0; k < w; k++) { const a = take(n), b = take(n); for (let v = 0; v < n; v++) o[v * w + k] = near(o, w, k, g, v) + zag(a[v] | b[v] << 8); } return o; };
    const P = wide(3), N = wide(2), U = wide(2), T = take(n), p = new Int16Array(n * 4), q = new Int8Array(n * 4), u = new Uint16Array(n * 2), t = new Int8Array(n * 4), was = new Uint8Array(n);
    for (let v = 0; v < n; v++) {
      for (let k = 0; k < 3; k++) p[v * 4 + k] = P[v * 3 + k] * 4; for (let k = 0; k < 2; k++) u[v * 2 + k] = Math.round(U[v * 2 + k] * 65535 / 4095);
      const m = open(N[v * 2], N[v * 2 + 1]), s = side(...m), d = g[v * 3] < 0 ? 0 : was[g[v * 3]], e = (T[v] & 127) + (d & 127) & 127 | (T[v] ^ d) & 128, a = (e & 127) / 64 * Math.PI, c = Math.cos(a), i = Math.sin(a); was[v] = e;
      for (let k = 0; k < 3; k++) { q[v * 4 + k] = Math.round(m[k] * 127); t[v * 4 + k] = Math.round((s[k] * c + s[k + 3] * i) * 127); } t[v * 4 + 3] = e & 128 ? -127 : 127;
    }
    const G = new THREE.BufferGeometry(); G.setAttribute('position', new THREE.BufferAttribute(p, 4, true)); G.setAttribute('normal', new THREE.BufferAttribute(q, 4, true)); G.setAttribute('uv', new THREE.BufferAttribute(u, 2, true)); G.setAttribute('tangent', new THREE.BufferAttribute(t, 4, true)); G.setIndex(new THREE.BufferAttribute(f, 1)); return G;
  });
}
export const UNIT = 32767 / 16000;                                                     // 모양의 정수 → 가장 긴 쪽 1

// 같은 물건 여럿. 놓인 자리(setMatrixAt)를 갖고 있다가, 그리기 직전(sort)에 화면에서 큰 것은 자세한 모양으로, 작은 것은 가벼운 모양으로 나눔. 화면 밖은 그리지 않음
// 그림자는 모두를 가벼운 모양 하나로 (화면 밖 물건의 그림자도 안으로 들어오므로)
const V = new THREE.Vector3(), F = new THREE.Frustum(), PV = new THREE.Matrix4(), BALL = new THREE.Sphere(), STEP = [170, 60];
export class Crowd {
  constructor(geo, mat, n, box, shade) {
    this.n = n; this.at = new Float32Array(n * 16); this.mid = box[1] / 2; this.r = Math.hypot(...box) / 2; this.instanceMatrix = { needsUpdate: false };      // 쓰는 쪽은 InstancedMesh처럼 씀
    this.show = geo.map(g => { const m = new THREE.InstancedMesh(g, mat, n); m.count = 0; m.receiveShadow = true; m.frustumCulled = false; return m; });
    const s = this.cast = new THREE.InstancedMesh(geo[shade], mat, n); s.count = 0; s.castShadow = true; s.frustumCulled = false; s.onBeforeShadow = () => { s.count = n; }; s.onAfterShadow = () => { s.count = 0; }; this.all = [...this.show, s];
  }
  setMatrixAt(i, m) { const a = this.at; for (let k = 0; k < 12; k++) a[i * 16 + k] = m.elements[k] * UNIT; a[i * 16 + 12] = m.elements[12]; a[i * 16 + 13] = m.elements[13]; a[i * 16 + 14] = m.elements[14]; a[i * 16 + 15] = 1; this.cast.instanceMatrix.array.set(a.subarray(i * 16, i * 16 + 16), i * 16); this.cast.instanceMatrix.needsUpdate = true; }
  sort(cam, scale) {                                                                   // F와 PV는 aim()이 맞춰 둠
    const a = this.at, c = [0, 0, 0]; for (let i = 0; i < this.n; i++) {
      const o = i * 16, sx = Math.hypot(a[o], a[o + 1], a[o + 2]); if (!sx) continue; const sy = Math.hypot(a[o + 4], a[o + 5], a[o + 6]), sz = Math.hypot(a[o + 8], a[o + 9], a[o + 10]), r = this.r * Math.max(sx, sy, sz) / UNIT, h = this.mid / UNIT;
      V.set(a[o + 12] + a[o + 4] * h, a[o + 13] + a[o + 5] * h, a[o + 14] + a[o + 6] * h); BALL.set(V, r); if (!F.intersectsSphere(BALL)) continue;
      const px = r * 2 * scale / V.distanceTo(cam.position), l = px > STEP[0] ? 0 : px > STEP[1] ? 1 : 2; this.show[l].instanceMatrix.array.set(a.subarray(o, o + 16), c[l]++ * 16); }
    this.show.forEach((m, l) => { m.count = c[l]; if (c[l]) m.instanceMatrix.needsUpdate = true; });
  }
}
export function sortAll(crowds, cam, height) { cam.updateMatrixWorld(); F.setFromProjectionMatrix(PV.multiplyMatrices(cam.projectionMatrix, cam.matrixWorldInverse)); const s = height / (2 * Math.tan(cam.fov * Math.PI / 360)); for (const c of crowds) c.sort(cam, s); }
