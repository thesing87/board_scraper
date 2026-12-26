// 꿀꺽 구멍의 3D 모양: 압축을 풀어 기하로 만들고, 꼭짓점에 적힌 거칠기·쇠붙이·결(천, 나무, 빵, 털)을 읽는 겉면을 입힘 (겉면 그림 없음)
// - 파일은 mockups/games-graphics-tool/hole/build.mjs가 만듦 (hole/m-<이름>.bin). 한 파일에 가까이·중간·멀리 세 단계
import * as THREE from '/vendor/three/three.module.min.js';

export async function readModel(res) {
  const buf = await new Response(res.body.pipeThrough(new DecompressionStream('gzip'))).arrayBuffer(), [ver, n, a, b, c, hasG] = new Uint32Array(buf, 0, 6); if (ver !== 1) throw Error('모르는 모양 ' + ver); let at = 24;
  const take = k => { const s = new Uint8Array(buf, at, k); at += k; return s; };
  const wide = (to, w, stride) => { for (let k = 0; k < w; k++) { const lo = take(n), hi = take(n); let v = 0; for (let i = 0; i < n; i++) { const z = lo[i] | hi[i] << 8; v += z & 1 ? -(z + 1 >> 1) : z >> 1; to[i * stride + k] = v; } } return to; };
  const thin = (to, w, stride) => { for (let k = 0; k < w; k++) { const s = take(n); let v = 0; for (let i = 0; i < n; i++) to[i * stride + k] = v = v + s[i] & 255; } return to; };
  const pos = wide(new Int16Array(n * 4), 3, 4), oct = wide(new Int16Array(n * 2), 2, 2), nor = new Int16Array(n * 4);
  for (let i = 0; i < n; i++) { let x = oct[i * 2] / 1000, y = oct[i * 2 + 1] / 1000; const z = 1 - Math.abs(x) - Math.abs(y); if (z < 0) { const q = x; x = (1 - Math.abs(y)) * (x < 0 ? -1 : 1); y = (1 - Math.abs(q)) * (y < 0 ? -1 : 1); } const l = 32767 / Math.hypot(x, y, z); nor[i * 4] = x * l; nor[i * 4 + 1] = y * l; nor[i * 4 + 2] = z * l; }
  const col = thin(new Uint8Array(n * 4), 3, 4), surf = thin(new Uint8Array(n * 4), 3, 4), grain = hasG ? wide(new Int16Array(n * 4), 3, 4) : null;
  const face = k => { const lo = take(k), hi = take(k), to = new Uint16Array(k); let top = 0; for (let i = 0; i < k; i++) { const z = lo[i] | hi[i] << 8, v = top - (z & 1 ? -(z + 1 >> 1) : z >> 1); to[i] = v; if (v >= top) top = v + 1; } return new THREE.BufferAttribute(to, 1); };
  const A = { position: new THREE.BufferAttribute(pos, 4, true), normal: new THREE.BufferAttribute(nor, 4, true), aCol: new THREE.BufferAttribute(col, 4, true), aSurf: new THREE.BufferAttribute(surf, 4, false), aGrain: new THREE.BufferAttribute(grain || new Int16Array(n * 4), 4, false) };
  return [a, b, c].map(k => { const g = new THREE.BufferGeometry(); for (const q in A) g.setAttribute(q, A[q]); g.setIndex(face(k)); return g; });      // 꼭짓점은 셋이 같이 씀
}
export const UNIT = 32767 / 16000;                                                     // 모양의 정수 → 가장 긴 쪽 1

export function surf(s) {
  s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nattribute vec4 aCol, aSurf, aGrain; varying vec3 vCol, vSurf, vGrain;').replace('#include <begin_vertex>', '#include <begin_vertex>\nvCol = aCol.rgb * aCol.rgb; vSurf = vec3(aSurf.xy / 255.0, aSurf.z); vGrain = aGrain.xyz / 128.0;');
  s.fragmentShader = s.fragmentShader.replace('#include <common>', `#include <common>
varying vec3 vCol, vSurf, vGrain;
float hh(vec3 p){ p = fract(p * vec3(.1031, .1030, .0973)); p += dot(p, p.yxz + 33.33); return fract((p.x + p.y) * p.z); }
float vn(vec3 p){ vec3 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f); return mix(mix(mix(hh(i), hh(i + vec3(1,0,0)), f.x), mix(hh(i + vec3(0,1,0)), hh(i + vec3(1,1,0)), f.x), f.y), mix(mix(hh(i + vec3(0,0,1)), hh(i + vec3(1,0,1)), f.x), mix(hh(i + vec3(0,1,1)), hh(i + vec3(1,1,1)), f.x), f.y), f.z); }
float grainH = 0.0, grainK = 0.0;`)
    .replace('#include <color_fragment>', `diffuseColor.rgb *= vCol;
{ int kind = int(vSurf.z + .5); if (kind > 0) { vec3 p = vGrain; float fw = max(length(dFdx(p)), length(dFdy(p))), near = 1.0 - smoothstep(.25, .9, fw); vec3 fn = abs(cross(dFdx(p), dFdy(p)));
  if (kind == 1) { vec2 q = fn.x > fn.y && fn.x > fn.z ? p.yz : fn.y > fn.z ? p.xz : p.xy; float w = sin(q.x * 6.2832) * sin(q.y * 6.2832); grainH = w; grainK = .05 * near; diffuseColor.rgb *= 1.0 + w * .07 * near; }
  else if (kind == 2 || kind == 3) { vec3 q = kind == 2 ? p : p.yxz; float a = vn(vec3(q.x * .09, q.y * .55, q.z * .55)) * 7.0, g = abs(fract(a) - .5) * 2.0, e = vn(vec3(q.x * .5, q.y * 5.0, q.z * 5.0)); near = 1.0 - smoothstep(.5, 2.2, fw); diffuseColor.rgb *= mix(vec3(1.0), mix(vec3(.72, .60, .50), vec3(1.07), smoothstep(.0, .55, g)) * (.93 + .14 * e), near); }
  else if (kind == 4) { float a = vn(p) * .6 + vn(p * 2.3) * .4; grainH = a; grainK = .55 * near; diffuseColor.rgb *= mix(1.0, .80 + .40 * a, near); }
  else if (kind == 5) { float a = vn(p); grainH = a; grainK = .22 * near; diffuseColor.rgb *= 1.0 + (a - .5) * .10 * near; }
  else if (kind == 6) { float a = vn(p * vec3(1.0, .35, 1.0)) * .6 + vn(p * vec3(2.4, .8, 2.4)) * .4; grainH = a; grainK = .8 * near; diffuseColor.rgb *= mix(1.0, .74 + .52 * a, near); } } }`)
    .replace('#include <roughnessmap_fragment>', 'float roughnessFactor = vSurf.x;').replace('#include <metalnessmap_fragment>', 'float metalnessFactor = vSurf.y;')
    .replace('#include <normal_fragment_maps>', `#include <normal_fragment_maps>
if (grainK > 0.001) { vec3 px = dFdx(-vViewPosition), py = dFdy(-vViewPosition); float sc = length(px) / max(1e-6, length(dFdx(vGrain))); vec3 r1 = cross(py, normal), r2 = cross(normal, px); float det = dot(px, r1); vec3 g = sign(det) * (dFdx(grainH) * r1 + dFdy(grainH) * r2); normal = normalize(abs(det) * normal - grainK * sc * g); }`);
}
