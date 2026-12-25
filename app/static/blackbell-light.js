// 횃불 빛과 시야. 층을 만들 때 칸마다 빛을 미리 셈해 그림(격자)으로 두고, 모든 재질이 그 그림을 읽음 (등불이 몇십 개여도 느려지지 않음)
import * as T from '/vendor/three/three.module.min.js';
import { CELL } from './blackbell-rules.js';
export const TX = 4;                                            // 한 칸을 4x4로 나눔 (0.5m)
const KIND = { torch: [[1, .47, .17], 2.5, 8.5], coal: [[1, .38, .12], 2.7, 8.5], altar: [[.3, .62, 1], 2.1, 8], candle: [[1, .58, .26], .95, 4.4],
  deep: [[.3, .55, 1], 1.9, 6.5], fire: [[1, .5, .2], 3.6, 12], lamp: [[1, .62, .3], 1.9, 7.5],
  pool: [[.1, .85, .72], .8, 5.4], shroom: [[.22, .9, .7], 1.15, 4.6], moon: [[.42, .6, 1], 1.25, 11], bowl: [[1, .42, .14], 3.3, 10.5], kiln: [[1, .42, .13], 2.6, 8], abyss: [[.5, .34, 1], 2, 6.5] };      // 봉인석(seal)은 부서지면 꺼져야 해서 움직이는 불빛으로 (blackbell-fx.js)
const { hypot, min, max, sqrt, ceil } = Math;

const none = new T.DataTexture(new Uint8Array(4), 1, 1); none.needsUpdate = true;
// 재질들이 함께 읽는 값. uLava: 용암 줄기 넷의 빛이 닿는 곳(rgba), uHeat: 줄기마다 뜨거운 정도, uFog: 먼 곳의 빛깔(새벽 마을)
export const U = {
  uGrid: { value: null }, uDir: { value: null }, uVis: { value: null }, uMap: { value: new T.Vector2(92, 92) }, uT: { value: 0 }, uEye: { value: new T.Vector3() }, uCam: { value: new T.Vector3(0, 1, 0) },
  uLava: { value: none }, uHeat: { value: new T.Vector4() }, uFog: { value: new T.Vector3() },
  uLp: { value: [0, 1, 2, 3].map(() => new T.Vector4()) }, uLc: { value: [0, 1, 2, 3].map(() => new T.Vector3()) },
};

const now0 = (L, k, v) => { L.now[k] = L.mem[k] = v; L.v8[k] = v * 255; };

export class Light {
  constructor(F) {
    this.F = F; const W = this.W = F.W * TX, H = this.H = F.H * TX, S = CELL / TX; this.S = S;
    const solid = this.wall = new Uint8Array(W * H); for (let j = 0; j < H; j++) for (let i = 0; i < W; i++) solid[j * W + i] = F.g[(j / TX | 0) * F.W + (i / TX | 0)] ? 0 : 1;
    this.shut = []; for (const [x, y] of F.gate) for (let b = 0; b < TX; b++) for (let a = 0; a < TX; a++) this.shut.push((y * TX + b) * W + x * TX + a);
    this.rgb = new Float32Array(W * H * 3); this.dir = new Float32Array(W * H * 4); this.g8 = new Uint8Array(W * H * 4); this.d8 = new Uint8Array(W * H * 4);
    for (const l of F.lights) this.cast(l);
    for (const p of F.props) if (p.k === 'bowl' && p.used) this.cast({ k: 'bowl', x: p.x, z: p.z, y: 1.6 });      // 하던 층: 이미 켠 화로
    this.bake(0, 0, W - 1, H - 1);
    const tex = (d, f) => { const t = new T.DataTexture(d, W, H, f); t.minFilter = t.magFilter = T.LinearFilter; t.unpackAlignment = 1; t.needsUpdate = true; return t; };
    this.grid = tex(this.g8, T.RGBAFormat); this.dirs = tex(this.d8, T.RGBAFormat); this.now = new Float32Array(W * H); this.aim = new Float32Array(W * H); this.mem = new Float32Array(W * H); this.v8 = new Uint8Array(W * H); this.vis = tex(this.v8, T.RedFormat);
    // 마을은 하늘 아래라 다 보임. 먼 곳만 어둠에 잠김
    if (F.town) { for (let j = 0; j < H; j++) for (let i = 0; i < W; i++) { const x = (i + .5) * S, z = (j + .5) * S, d = hypot(max(0, x - 30), max(0, z - 30)), k = j * W + i, q = max(0, min(1, (15 - d) / 13)); if (solid[k]) continue; now0(this, k, q * q * (3 - 2 * q)); } this.vis.needsUpdate = true; }
    this.lava = F.lava ? tex(this.flow(), T.RGBAFormat) : null; U.uLava.value = this.lava || none;
    this.phase = 0; this.wasOpen = false; U.uGrid.value = this.grid; U.uDir.value = this.dirs; U.uVis.value = this.vis; U.uMap.value.set(F.W * CELL, F.H * CELL);
  }
  /* 용암 줄기의 빛: 줄기마다 가까운 칸에서 멀어질수록 어둡게. 벽 너머로는 새지 않게 칸을 따라 퍼뜨림 */
  flow() {
    const { W, H, S, F, wall } = this, out = new Uint8Array(W * H * 4), R = 4.2 / S;
    for (let v = 1; v < 5; v++) {
      const d = new Float32Array(W * H).fill(99); let q = []; for (let k = 0; k < W * H; k++) if (F.lava[(k / W / TX | 0) * F.W + (k % W / TX | 0)] === v) { d[k] = 0; q.push(k); }
      while (q.length) { const n = []; for (const k of q) for (const [o, w] of [[1, 1], [-1, 1], [W, 1], [-W, 1], [W + 1, 1.41], [W - 1, 1.41], [1 - W, 1.41], [-W - 1, 1.41]]) { const c = k + o; if (c >= 0 && c < W * H && !wall[c] && d[k] + w < d[c] - .01 && d[k] + w < R) { d[c] = d[k] + w; n.push(c); } } q = n; }
      for (let k = 0; k < W * H; k++) if (d[k] < R) { const a = 1 - d[k] / R; out[k * 4 + v - 1] = 255 * a * a; }
    }
    return out;
  }
  /* 등불 하나의 빛을 칸에 더함 */
  cast(l) {
      if (!KIND[l.k]) return; const { W, H, S, rgb, dir, wall: solid } = this, [c, pow, R] = KIND[l.k], n = ceil(R / S), ci = l.x / S | 0, cj = l.z / S | 0;
      for (let j = max(0, cj - n); j <= min(H - 1, cj + n); j++) for (let i = max(0, ci - n); i <= min(W - 1, ci + n); i++) {
        const k = j * W + i; if (solid[k]) continue; const dx = l.x - (i + .5) * S, dz = l.z - (j + .5) * S, d = hypot(dx, dz); if (d > R) continue;
        if (!this.ray(l.x, l.z, (i + .5) * S, (j + .5) * S)) continue;
        const f = 1 - (d / R) ** 2, a = pow * f * f / (1 + d * d * .16), h = l.y - .5, q = 1 / hypot(dx, dz, h), w = a * (c[0] + c[1] + c[2]);
        rgb[k * 3] += c[0] * a; rgb[k * 3 + 1] += c[1] * a; rgb[k * 3 + 2] += c[2] * a; dir[k * 4] += dx * q * w; dir[k * 4 + 1] += h * q * w; dir[k * 4 + 2] += dz * q * w; dir[k * 4 + 3] += w;
      }
  }
  /* 층을 하는 동안 새로 켠 불 */
  add(l) { this.cast(l); const n = ceil(KIND[l.k][2] / this.S) + 3, i = l.x / this.S | 0, j = l.z / this.S | 0; this.bake(max(0, i - n), max(0, j - n), min(this.W - 1, i + n), min(this.H - 1, j + n)); this.grid.needsUpdate = this.dirs.needsUpdate = true; }
  /* 더해 둔 빛을 그림으로. 네모 안만 다시 */
  bake(i0, j0, i1, j1) {
    const { W, H, rgb, dir, wall: solid, g8, d8 } = this;
    // 그림자 가장자리를 부드럽게: 열린 칸끼리만 섞음
    const soft = (src, n) => { const out = new Float32Array(src.length); for (let j = max(1, j0); j <= min(H - 2, j1); j++) for (let i = max(1, i0); i <= min(W - 2, i1); i++) { const k = j * W + i; if (solid[k]) continue; let t = 0; for (let b = -1; b <= 1; b++) for (let a = -1; a <= 1; a++) { const q = k + b * W + a; if (solid[q]) continue; const w = a || b ? 1 : 2; t += w; for (let c = 0; c < n; c++) out[k * n + c] += src[q * n + c] * w; } for (let c = 0; c < n; c++) out[k * n + c] /= t; } return out; };
    const A = soft(soft(rgb, 3), 3), D = soft(dir, 4);
    // 벽 가까운 바닥은 조금 어둡게
    for (let j = j0; j <= j1; j++) for (let i = i0; i <= i1; i++) {
      const k = j * W + i; let near = 0, all = 0; if (!solid[k]) for (let b = -2; b <= 2; b++) for (let a = -2; a <= 2; a++) { const u = i + a, v = j + b; all++; if (u < 0 || v < 0 || u >= W || v >= H || solid[v * W + u]) near++; }
      for (let c = 0; c < 3; c++) g8[k * 4 + c] = min(255, sqrt(A[k * 3 + c] / 4) * 255); g8[k * 4 + 3] = solid[k] ? 0 : 255 * (1 - .62 * near / all);
      const w = D[k * 4 + 3] || 1; for (let c = 0; c < 3; c++) d8[k * 4 + c] = 127.5 + 127.5 * D[k * 4 + c] / w; d8[k * 4 + 3] = 255;
    }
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
  free() { this.grid.dispose(); this.dirs.dispose(); this.vis.dispose(); if (this.lava) this.lava.dispose(); }
}

// 이끼(land 1)와 눈(land 2), 그을음(land 3): 바닥은 벽 가까이와 얼룩진 곳에, 벽은 윗면과 아래쪽에
const LAND = {
  floor: ['', `{ float nr = 1. - texture2D(uGrid, vWp.xz / uMap).a, k = smoothstep(.5, .8, vnoise(vWp * vec3(.9, 1., .9)) * .58 + gB * .3 + nr * .6); vec3 mo = mix(vec3(.04, .06, .022), vec3(.115, .15, .05), vnoise(vWp * 7.)); diffuseColor.rgb = mix(diffuseColor.rgb, mo, k * .72); gL = k * .8; }`,
    `{ float nr = 1. - texture2D(uGrid, vWp.xz / uMap).a, k = smoothstep(.5, .7, vnoise(vWp * vec3(.55, 1., .55) + 3.) * .64 + gB * .16 + nr * .7); vec3 sn = vec3(.3, .345, .43) * (.82 + .3 * vnoise(vWp * 5.)); diffuseColor.rgb = mix(diffuseColor.rgb, sn, k * .92); gL = k; }`,
    `{ float nr = 1. - texture2D(uGrid, vWp.xz / uMap).a, k = smoothstep(.45, .85, vnoise(vWp * vec3(.7, 1., .7) + 9.) * .6 + gB * .2 + nr * .5); diffuseColor.rgb = mix(diffuseColor.rgb, vec3(.022, .019, .018), k * .62); gL = k * .5; }`],
  wall: ['', `{ vec3 fn = inverseTransformDirection(normalize(vNormal), viewMatrix); float n = vnoise(vWp * 1.25) * .7 + vnoise(vWp * 5.) * .3, k = smoothstep(.52, .72, n + .3 * smoothstep(1.2, .1, vWp.y) - .1); k = max(k, smoothstep(.5, .9, fn.y) * smoothstep(.35, .62, n) * .8); diffuseColor.rgb = mix(diffuseColor.rgb, mix(vec3(.035, .055, .02), vec3(.1, .14, .045), vnoise(vWp * 8.)), k * .75); }`,
    `{ vec3 fn = inverseTransformDirection(normalize(vNormal), viewMatrix); float n = vnoise(vWp * 1.7) * .6 + vnoise(vWp * 6.) * .4, k = smoothstep(.45, .8, fn.y) * smoothstep(.12, .4, n + .15); k = max(k, smoothstep(.42, .05, vWp.y - n * .55) * .9); diffuseColor.rgb = mix(diffuseColor.rgb, vec3(.32, .37, .46) * (vWp.y > 2. ? .5 : 1.) * (.82 + .3 * n), k); }`,
    `{ float n = vnoise(vWp * 1.4) * .65 + vnoise(vWp * 5.) * .35, k = smoothstep(.42, .8, n * .7 + .4 * smoothstep(1.6, .1, vWp.y)); diffuseColor.rgb = mix(diffuseColor.rgb, vec3(.03, .024, .021), k * .6); }`],
};
// 재질에 격자 빛·시야·움직이는 불빛을 더함. own은 이 재질만의 값(맞은 번쩍임, 사라짐)
export function lit(m, { wall = false, cut = false, off = .3, own = null, spec = 1, grain = 0, land = 0, fill = 0 } = {}) {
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
uniform sampler2D uGrid, uDir, uVis, uLava; uniform vec4 uHeat; uniform vec3 uFog; uniform vec2 uMap; uniform float uT, uOff, uSp; uniform vec3 uEye, uCam; uniform vec4 uLp[4]; uniform vec3 uLc[4]; varying vec3 vWp; ${wall ? 'varying vec2 vS;' : ''} ${own ? 'uniform float uFlash, uGone; uniform vec3 uTint;' : ''}
float ign(vec2 p) { return fract(52.9829189 * fract(dot(p, vec2(.06711056, .00583715)))); }
float hash3(vec3 p) { p = fract(p * .3183099 + .1); p *= 17.; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
float vnoise(vec3 x) { vec3 i = floor(x), f = fract(x); f = f * f * (3. - 2. * f); return mix(mix(mix(hash3(i), hash3(i + vec3(1,0,0)), f.x), mix(hash3(i + vec3(0,1,0)), hash3(i + vec3(1,1,0)), f.x), f.y), mix(mix(hash3(i + vec3(0,0,1)), hash3(i + vec3(1,0,1)), f.x), mix(hash3(i + vec3(0,1,1)), hash3(i + vec3(1,1,1)), f.x), f.y), f.z); }`)
      .replace('#include <clipping_planes_fragment>', `#include <clipping_planes_fragment>
${wall ? '{ float v0 = texture2D(uVis, (vWp.xz + vS) / uMap).r; if (vWp.y > .57 && v0 < .02 + .16 * ign(gl_FragCoord.xy)) discard; }' : ''}
${cut ? '{ vec3 dl = vWp - uEye; float f = dot(dl, uCam); if (f > .7 && vWp.y > .6) { float r = length(dl - uCam * f); if (smoothstep(1.1, 2.3, r) < ign(gl_FragCoord.xy)) discard; } }' : ''}
${own ? 'float goneN = 1.; if (uGone > 0.) { goneN = vnoise(vWp * 9.) * .7 + vnoise(vWp * 23.) * .3 - uGone; if (goneN < 0.) discard; }' : ''}`)
      .replace('#include <color_fragment>', `#include <color_fragment>
${grain === 1 ? 'float gA = vnoise(vec3(vWp.xz * .42, 1.)), gB = vnoise(vec3(vWp.xz * 2.3, 5.)); diffuseColor.rgb *= .5 + .62 * gA + .3 * gB; float gL = 0.;' : grain === 2 ? 'diffuseColor.rgb *= .5 + .5 * vnoise(vWp * 2.3) + .5 * vnoise(vWp * vec3(11., 8., 11.));' : ''}
${LAND[wall ? 'wall' : 'floor'][land]}`)
      .replace('#include <roughnessmap_fragment>', `#include <roughnessmap_fragment>
${grain === 1 ? 'roughnessFactor = mix(roughnessFactor, .24, smoothstep(.52, .8, gA * .7 + gB * .3)); roughnessFactor = mix(roughnessFactor, .92, gL);' : ''}`)
      .replace('#include <lights_fragment_end>', `#include <lights_fragment_end>
vec3 wn = normalize(inverseTransformDirection(normal, viewMatrix)); vec2 guv = (vWp.xz + ${wall ? 'vS' : 'wn.xz * uOff'}) / uMap; ${fill ? 'vec3 irr0 = vec3(0.);' : ''}
{ vec4 g = texture2D(uGrid, guv); vec3 irr = g.rgb * g.rgb * 4. * (.93 + .07 * sin(uT * 9. + vWp.x * .7 + vWp.z * .9) * sin(uT * 6.3 + vWp.z * .6)); vec3 L = texture2D(uDir, guv).xyz * 2. - 1.; ${fill ? 'irr0 = irr;' : ''}
float lv = dot(texture2D(uLava, guv), uHeat); if (lv > .002) { vec3 lc = vec3(2.6, .86, .2) * lv * (.92 + .08 * sin(uT * 2.3 + vWp.x * .8 + vWp.z * .6)); reflectedLight.indirectDiffuse += lc * material.diffuseColor * (.34 + .66 * max(0., 1. - wn.y)) * (1. - .75 * smoothstep(.2, 3.2, vWp.y)); ${fill ? 'irr0 += lc * .4;' : ''} }
float ao = mix(g.a, 1., clamp(vWp.y * .8, 0., 1.)); irr *= 1. - .8 * smoothstep(1.9, 3.5, vWp.y);
reflectedLight.indirectDiffuse += irr * (.3 + .95 * max(dot(wn, L), 0.)) * material.diffuseColor * ao; reflectedLight.indirectDiffuse *= .35 + .65 * ao;
vec3 V = normalize(cameraPosition - vWp), hv = normalize(normalize(L + vec3(0., 1e-3, 0.)) + V); float sh = 1. - material.roughness; reflectedLight.indirectSpecular += irr * pow(max(dot(wn, hv), 0.), 6. + 90. * sh * sh) * (.12 + sh * 1.1) * mix(vec3(.5), material.diffuseColor + material.specularColor, .5) * uSp * ao;
for (int i = 0; i < 4; i++) { vec3 d = uLp[i].xyz - vWp; float q = length(d), a = max(0., 1. - q / max(uLp[i].w, .01)); if (a > 0.) reflectedLight.directDiffuse += uLc[i] * a * a * (.25 + .75 * max(dot(wn, d / max(q, .01)), 0.)) * material.diffuseColor; } }`)
      .replace('#include <opaque_fragment>', `{ float vs = texture2D(uVis, guv).r; ${fill ? 'outgoingLight += diffuseColor.rgb * (irr0 * .55 + vec3(.05, .06, .075)) * max(normal.z, 0.);' : ''} ${own ? 'outgoingLight += diffuseColor.rgb * vec3(.8, .86, 1.) * (.1 + .42 * max(normal.z, 0.)); outgoingLight = outgoingLight * uTint * (1. + uFlash * 1.8) + vec3(.06, .035, .02) * uFlash; if (uGone > 0.) outgoingLight += vec3(2.2, .7, .15) * smoothstep(.12, 0., goneN);' : ''} outgoingLight = mix(vec3(dot(outgoingLight, vec3(.3, .59, .11))) * vec3(.72, .84, 1.1), outgoingLight, smoothstep(.28, .6, vs)) * vs + uFog * (1. - vs); }
#include <opaque_fragment>`);
  };
  m.customProgramCacheKey = () => `blackbell${+wall}${+cut}${+!!own}${grain}${land}${+!!fill}`; return m;
}
