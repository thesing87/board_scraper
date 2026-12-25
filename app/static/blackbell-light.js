// 횃불 빛과 시야. 층을 만들 때 칸마다 빛을 미리 셈해 그림(격자)으로 두고, 모든 재질이 그 그림을 읽음 (등불이 몇십 개여도 느려지지 않음)
import * as T from '/vendor/three/three.module.min.js';
import { CELL } from './blackbell-rules.js';
export const TX = 4;                                            // 한 칸을 4x4로 나눔 (0.5m)
const KIND = { torch: [[1, .47, .17], 2.5, 8.5], coal: [[1, .38, .12], 2.7, 8.5], altar: [[.3, .62, 1], 2.1, 8], candle: [[1, .58, .26], .95, 4.4],
  deep: [[.3, .55, 1], 1.9, 6.5], fire: [[1, .5, .2], 3.6, 12], lamp: [[1, .62, .3], 1.9, 7.5] };      // 봉인석(seal)은 부서지면 꺼져야 해서 움직이는 불빛으로 (blackbell-fx.js)
const { hypot, min, max, sqrt, ceil } = Math;

// 재질들이 함께 읽는 값
export const U = {
  uGrid: { value: null }, uDir: { value: null }, uVis: { value: null }, uMap: { value: new T.Vector2(92, 92) }, uT: { value: 0 }, uEye: { value: new T.Vector3() }, uCam: { value: new T.Vector3(0, 1, 0) },
  uLp: { value: [0, 1, 2, 3].map(() => new T.Vector4()) }, uLc: { value: [0, 1, 2, 3].map(() => new T.Vector3()) },
};

const now0 = (L, k, v) => { L.now[k] = L.mem[k] = v; L.v8[k] = v * 255; };

export class Light {
  constructor(F) {
    this.F = F; const W = this.W = F.W * TX, H = this.H = F.H * TX, S = CELL / TX; this.S = S;
    const solid = this.wall = new Uint8Array(W * H); for (let j = 0; j < H; j++) for (let i = 0; i < W; i++) solid[j * W + i] = F.g[(j / TX | 0) * F.W + (i / TX | 0)] ? 0 : 1;
    this.shut = []; for (const [x, y] of F.gate) for (let b = 0; b < TX; b++) for (let a = 0; a < TX; a++) this.shut.push((y * TX + b) * W + x * TX + a);
    const rgb = new Float32Array(W * H * 3), dir = new Float32Array(W * H * 4);
    for (const l of F.lights) {
      if (!KIND[l.k]) continue; const [c, pow, R] = KIND[l.k], n = ceil(R / S), ci = l.x / S | 0, cj = l.z / S | 0;
      for (let j = max(0, cj - n); j <= min(H - 1, cj + n); j++) for (let i = max(0, ci - n); i <= min(W - 1, ci + n); i++) {
        const k = j * W + i; if (solid[k]) continue; const dx = l.x - (i + .5) * S, dz = l.z - (j + .5) * S, d = hypot(dx, dz); if (d > R) continue;
        const see = this.ray(l.x, l.z, (i + .5) * S, (j + .5) * S); if (!see) continue;
        const f = 1 - (d / R) ** 2, a = pow * f * f / (1 + d * d * .16), h = l.y - .5, q = 1 / hypot(dx, dz, h), w = a * (c[0] + c[1] + c[2]);
        rgb[k * 3] += c[0] * a; rgb[k * 3 + 1] += c[1] * a; rgb[k * 3 + 2] += c[2] * a; dir[k * 4] += dx * q * w; dir[k * 4 + 1] += h * q * w; dir[k * 4 + 2] += dz * q * w; dir[k * 4 + 3] += w;
      }
    }
    // 그림자 가장자리를 부드럽게: 열린 칸끼리만 섞음
    const soft = (src, n) => { const out = new Float32Array(src.length); for (let j = 1; j < H - 1; j++) for (let i = 1; i < W - 1; i++) { const k = j * W + i; if (solid[k]) continue; let t = 0; for (let b = -1; b <= 1; b++) for (let a = -1; a <= 1; a++) { const q = k + b * W + a; if (solid[q]) continue; const w = a || b ? 1 : 2; t += w; for (let c = 0; c < n; c++) out[k * n + c] += src[q * n + c] * w; } for (let c = 0; c < n; c++) out[k * n + c] /= t; } return out; };
    const A = soft(soft(rgb, 3), 3), D = soft(dir, 4), g8 = new Uint8Array(W * H * 4), d8 = new Uint8Array(W * H * 4);
    // 벽 가까운 바닥은 조금 어둡게
    for (let j = 0; j < H; j++) for (let i = 0; i < W; i++) {
      const k = j * W + i; let near = 0, all = 0; if (!solid[k]) for (let b = -2; b <= 2; b++) for (let a = -2; a <= 2; a++) { const u = i + a, v = j + b; all++; if (u < 0 || v < 0 || u >= W || v >= H || solid[v * W + u]) near++; }
      for (let c = 0; c < 3; c++) g8[k * 4 + c] = min(255, sqrt(A[k * 3 + c] / 4) * 255); g8[k * 4 + 3] = solid[k] ? 0 : 255 * (1 - .62 * near / all);
      const w = D[k * 4 + 3] || 1; for (let c = 0; c < 3; c++) d8[k * 4 + c] = 127.5 + 127.5 * D[k * 4 + c] / w; d8[k * 4 + 3] = 255;
    }
    const tex = (d, f) => { const t = new T.DataTexture(d, W, H, f); t.minFilter = t.magFilter = T.LinearFilter; t.unpackAlignment = 1; t.needsUpdate = true; return t; };
    this.grid = tex(g8, T.RGBAFormat); this.dirs = tex(d8, T.RGBAFormat); this.now = new Float32Array(W * H); this.aim = new Float32Array(W * H); this.mem = new Float32Array(W * H); this.v8 = new Uint8Array(W * H); this.vis = tex(this.v8, T.RedFormat);
    // 마을은 하늘 아래라 다 보임. 먼 곳만 어둠에 잠김
    if (F.town) { for (let j = 0; j < H; j++) for (let i = 0; i < W; i++) { const x = (i + .5) * S, z = (j + .5) * S, d = hypot(max(0, x - 30), max(0, z - 30)), k = j * W + i, q = max(0, min(1, (15 - d) / 13)); if (solid[k]) continue; now0(this, k, q * q * (3 - 2 * q)); } this.vis.needsUpdate = true; }
    this.phase = 0; this.wasOpen = false; U.uGrid.value = this.grid; U.uDir.value = this.dirs; U.uVis.value = this.vis; U.uMap.value.set(F.W * CELL, F.H * CELL);
  }
  ray(x0, z0, x1, z1, shut) {
    const S = this.S, d = hypot(x1 - x0, z1 - z0), n = ceil(d / .34), W = this.W; for (let i = 1; i < n; i++) { const k = ((z0 + (z1 - z0) * i / n) / S | 0) * W + ((x0 + (x1 - x0) * i / n) / S | 0); if (this.wall[k] || shut && this.block[k]) return false; } return true;
  }
  // 주인공이 보는 곳. 눈 자리를 조금씩 흔들어 가며 셈하고 시간으로 섞어서 가장자리를 부드럽게 함
  see(x, z, dt, open) {
    if (this.F.town) return;
    const { W, H, S, aim, now, mem, v8 } = this; if (!this.block || open !== this.wasOpen) { this.block = new Uint8Array(W * H); if (!open) for (const k of this.shut) this.block[k] = 1; this.wasOpen = open; }
    const ph = this.phase++ % 4, ex = x + [.22, -.22, .22, -.22][ph], ez = z + [.22, -.22, -.22, .22][ph], R = 12, n = ceil(R / S), ci = x / S | 0, cj = z / S | 0;
    aim.fill(0);
    for (let j = max(0, cj - n); j <= min(H - 1, cj + n); j++) for (let i = max(0, ci - n); i <= min(W - 1, ci + n); i++) {
      const k = j * W + i; if (this.wall[k]) continue; const px = (i + .5) * S, pz = (j + .5) * S, d = hypot(px - x, pz - z); if (d > R || !this.ray(ex, ez, px, pz, true)) continue; const q = max(0, min(1, (R - d) / 4)); aim[k] = q * q * (3 - 2 * q);
    }
    const f = 1 - Math.exp(-dt * 9); for (let k = 0; k < now.length; k++) { const a = aim[k]; let v = now[k]; if (v !== a) { v += (a - v) * f; now[k] = v < .002 ? 0 : v; } if (v > mem[k]) mem[k] = v; const o = max(v, mem[k] * .3); v8[k] = o * 255; }
    this.vis.needsUpdate = true;
  }
  at(x, z) { const i = x / this.S | 0, j = z / this.S | 0; return i < 0 || j < 0 || i >= this.W || j >= this.H ? 0 : this.now[j * this.W + i]; }
  free() { this.grid.dispose(); this.dirs.dispose(); this.vis.dispose(); }
}

// 재질에 격자 빛·시야·움직이는 불빛을 더함. own은 이 재질만의 값(맞은 번쩍임, 사라짐)
export function lit(m, { wall = false, cut = false, off = .3, own = null, spec = 1, grain = 0 } = {}) {
  m.onBeforeCompile = s => {
    Object.assign(s.uniforms, U, own || {}, { uOff: { value: off }, uSp: { value: spec } });
    s.vertexShader = s.vertexShader.replace('#include <common>', `#include <common>
varying vec3 vWp; ${wall ? 'attribute vec2 aS; varying vec2 vS;' : ''}`).replace('#include <project_vertex>', `#include <project_vertex>
{ vec4 wq = vec4(transformed, 1.);
#ifdef USE_INSTANCING
wq = instanceMatrix * wq;
#endif
vWp = (modelMatrix * wq).xyz; ${wall ? 'vS = aS;' : ''} }`);
    s.fragmentShader = s.fragmentShader.replace('#include <common>', `#include <common>
uniform sampler2D uGrid, uDir, uVis; uniform vec2 uMap; uniform float uT, uOff, uSp; uniform vec3 uEye, uCam; uniform vec4 uLp[4]; uniform vec3 uLc[4]; varying vec3 vWp; ${wall ? 'varying vec2 vS;' : ''} ${own ? 'uniform float uFlash, uGone; uniform vec3 uTint;' : ''}
float ign(vec2 p) { return fract(52.9829189 * fract(dot(p, vec2(.06711056, .00583715)))); }
float hash3(vec3 p) { p = fract(p * .3183099 + .1); p *= 17.; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
float vnoise(vec3 x) { vec3 i = floor(x), f = fract(x); f = f * f * (3. - 2. * f); return mix(mix(mix(hash3(i), hash3(i + vec3(1,0,0)), f.x), mix(hash3(i + vec3(0,1,0)), hash3(i + vec3(1,1,0)), f.x), f.y), mix(mix(hash3(i + vec3(0,0,1)), hash3(i + vec3(1,0,1)), f.x), mix(hash3(i + vec3(0,1,1)), hash3(i + vec3(1,1,1)), f.x), f.y), f.z); }`)
      .replace('#include <clipping_planes_fragment>', `#include <clipping_planes_fragment>
${wall ? '{ float v0 = texture2D(uVis, (vWp.xz + vS) / uMap).r; if (vWp.y > .57 && v0 < .02 + .16 * ign(gl_FragCoord.xy)) discard; }' : ''}
${cut ? '{ vec3 dl = vWp - uEye; float f = dot(dl, uCam); if (f > .7 && vWp.y > .6) { float r = length(dl - uCam * f); if (smoothstep(1.1, 2.3, r) < ign(gl_FragCoord.xy)) discard; } }' : ''}
${own ? 'float goneN = 1.; if (uGone > 0.) { goneN = vnoise(vWp * 9.) * .7 + vnoise(vWp * 23.) * .3 - uGone; if (goneN < 0.) discard; }' : ''}`)
      .replace('#include <color_fragment>', `#include <color_fragment>
${grain === 1 ? 'float gA = vnoise(vec3(vWp.xz * .42, 1.)), gB = vnoise(vec3(vWp.xz * 2.3, 5.)); diffuseColor.rgb *= .5 + .62 * gA + .3 * gB;' : grain === 2 ? 'diffuseColor.rgb *= .5 + .5 * vnoise(vWp * 2.3) + .5 * vnoise(vWp * vec3(11., 8., 11.));' : ''}`)
      .replace('#include <roughnessmap_fragment>', `#include <roughnessmap_fragment>
${grain === 1 ? 'roughnessFactor = mix(roughnessFactor, .24, smoothstep(.52, .8, gA * .7 + gB * .3));' : ''}`)
      .replace('#include <lights_fragment_end>', `#include <lights_fragment_end>
vec3 wn = normalize(inverseTransformDirection(normal, viewMatrix)); vec2 guv = (vWp.xz + ${wall ? 'vS' : 'wn.xz * uOff'}) / uMap;
{ vec4 g = texture2D(uGrid, guv); vec3 irr = g.rgb * g.rgb * 4. * (.93 + .07 * sin(uT * 9. + vWp.x * .7 + vWp.z * .9) * sin(uT * 6.3 + vWp.z * .6)); vec3 L = texture2D(uDir, guv).xyz * 2. - 1.;
float ao = mix(g.a, 1., clamp(vWp.y * .8, 0., 1.)); irr *= 1. - .8 * smoothstep(1.9, 3.5, vWp.y);
reflectedLight.indirectDiffuse += irr * (.3 + .95 * max(dot(wn, L), 0.)) * material.diffuseColor * ao; reflectedLight.indirectDiffuse *= .35 + .65 * ao;
vec3 V = normalize(cameraPosition - vWp), hv = normalize(normalize(L + vec3(0., 1e-3, 0.)) + V); float sh = 1. - material.roughness; reflectedLight.indirectSpecular += irr * pow(max(dot(wn, hv), 0.), 6. + 90. * sh * sh) * (.12 + sh * 1.1) * mix(vec3(.5), material.diffuseColor + material.specularColor, .5) * uSp * ao;
for (int i = 0; i < 4; i++) { vec3 d = uLp[i].xyz - vWp; float q = length(d), a = max(0., 1. - q / max(uLp[i].w, .01)); if (a > 0.) reflectedLight.directDiffuse += uLc[i] * a * a * (.25 + .75 * max(dot(wn, d / max(q, .01)), 0.)) * material.diffuseColor; } }`)
      .replace('#include <opaque_fragment>', `{ float vs = texture2D(uVis, guv).r; ${own ? 'outgoingLight += diffuseColor.rgb * vec3(.8, .86, 1.) * (.1 + .42 * max(normal.z, 0.)); outgoingLight = outgoingLight * uTint * (1. + uFlash * 1.8) + vec3(.06, .035, .02) * uFlash; if (uGone > 0.) outgoingLight += vec3(2.2, .7, .15) * smoothstep(.12, 0., goneN);' : ''} outgoingLight = mix(vec3(dot(outgoingLight, vec3(.3, .59, .11))) * vec3(.72, .84, 1.1), outgoingLight, smoothstep(.28, .6, vs)) * vs; }
#include <opaque_fragment>`);
  };
  m.customProgramCacheKey = () => `blackbell${+wall}${+cut}${+!!own}${grain}`; return m;
}
