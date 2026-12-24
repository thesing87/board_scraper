// 3D 인테리어의 재질·가구 모델·바깥 나무 (interior.js·interior-furniture.js가 씀)
// 그림과 모델은 집 PC의 로컬 AI와 Blender(의자·변기·화장대·서랍장 부품)로 만들어 app/static/interior/에 둠 (만드는 법: mockups/interior-art-tool/README.md)
// - 재질: 결만 남긴 무늬라 고른 색을 곱하면 그 색의 나무·천이 됨. 실제 크기(m)대로 펴 발라 가구를 늘려도 무늬는 안 늘어남
// - 모델: 크기를 바꾸면 양 끝(팔걸이·다리)은 그대로 두고 가운데만 늘림. 고른 색은 가림막이 있는 곳(천·잎·몸통)에만 입힘
import * as THREE from '/vendor/three/three.module.min.js';
import { GLTFLoader } from '/vendor/three/addons/loaders/GLTFLoader.js';

const V = 2;   // 그림·모델 파일을 바꾸면 올림 (브라우저가 오래 보관함)
const url = f => `/interior/${f}?v=${V}`;
const small = matchMedia('(pointer: coarse)').matches;   // 휴대폰·태블릿: 먼 풍경은 작은 그림으로
export const thumb = type => url(`t_${type}.webp`);

// ───────── 재질 ─────────
const TILE = {   // 무늬 한 판의 크기(m) · 요철 세기(0이면 요철 그림 없음)
  wood: [1.3, 0.25], cloth: [0.42, 0.7], wall: [1.4, 0.5], stone: [1.6, 0], bath: [1.2, 0.6], rug: [0, 0.8], wicker: [0.3, 0.8],
  roof: [1.2, 0.6], siding: [1.2, 0.6], paver: [1.2, 0.5], asphalt: [2.4, 0],   // 집 밖 동네
  floor_oak: [1.7, 0.5], floor_light: [1.7, 0.5], floor_tile: [1.2, 0.5], grass: [2.2, 0],
};
export const tileOf = kind => TILE[kind][0];
let aniso = 1;
export function init(renderer) { aniso = Math.min(8, renderer.capabilities.getMaxAnisotropy()); }
// 그림이 오기 전에는 한 가지 색(요철은 평평한 값)으로 보이다가, 오면 갈아 끼움
function dot(rgb) { const c = document.createElement('canvas'); c.width = c.height = 1; const g = c.getContext('2d'); g.fillStyle = rgb; g.fillRect(0, 0, 1, 1); return c; }
const WHITE = dot('#fff'), FLAT = dot('#8080ff');
function fetchInto(t, name, tries = 3) {
  const im = new Image(); im.src = url(name + '.webp');
  im.decode().then(() => { t.dispose(); t.image = im; t.needsUpdate = true; }).catch(() => { if (tries > 1) setTimeout(() => fetchInto(t, name, tries - 1), 1500); });
}
const texs = {};
export function tex(name, color = true, blank = '') {
  if (texs[name]) return texs[name];
  const t = texs[name] = new THREE.Texture(blank ? dot(blank) : color ? WHITE : FLAT);
  t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = aniso; t.userData.keep = true; t.needsUpdate = true;   // keep: 여럿이 같이 써서 disposeTree가 버리지 않음
  if (color) t.colorSpace = THREE.SRGBColorSpace;
  fetchInto(t, name);
  return t;
}
export function sky() {
  const t = tex(small ? 'pano_s' : 'pano', true, '#9db8d6'); t.mapping = THREE.EquirectangularReflectionMapping;
  return t;
}
// kind 무늬를 입힌 재질. k: 요철을 더하거나 덜함
export function skin(kind, color, rough = 0.8, k = 1) {
  const m = new THREE.MeshStandardMaterial({ color, roughness: rough, map: tex(kind) });
  if (TILE[kind][1]) { m.normalMap = tex(kind + '_n', false); m.normalScale.setScalar(TILE[kind][1] * k); }
  m.userData.tile = TILE[kind][0]; m.userData.kind = kind;
  return m;
}
// 면마다 실제 크기(m)대로 무늬를 펴 바름 (x0·y0·z0: 놓일 자리 — 이어진 면끼리 무늬도 이어짐). 나무는 긴 쪽으로 결이 가게
const v1 = new THREE.Vector3(), v2 = new THREE.Vector3();
export function spread(geo, mat, x0 = 0, y0 = 0, z0 = 0) {
  const s = mat.userData.tile; if (!s) return geo;
  const P = geo.attributes.position, N = geo.attributes.normal, uv = geo.attributes.uv;
  geo.computeBoundingBox(); geo.boundingBox.getSize(v1); const L = [v1.x, v1.y, v1.z], grain = mat.userData.kind === 'wood';
  for (let i = 0; i < P.count; i++) {
    const a = [Math.abs(N.getX(i)), Math.abs(N.getY(i)), Math.abs(N.getZ(i))], p = [P.getX(i) + x0, P.getY(i) + y0, P.getZ(i) + z0];
    let [u, v] = a[0] >= a[1] && a[0] >= a[2] ? [2, 1] : a[1] >= a[2] ? [0, 2] : [0, 1];
    if (grain && L[u] > L[v]) [u, v] = [v, u];
    uv.setXY(i, p[u] / s, p[v] / s);
  }
  uv.needsUpdate = true;
  return geo;
}

// 구석 그늘: 벽 아래·위와 벽에 닿는 바닥 가장자리를 은은하게 어둡게 (화면 전체 효과 없이 재질에서 바로 계산해 휴대폰에서도 가벼움)
function corner(m, key, uni, code) {
  m.onBeforeCompile = s => {
    Object.assign(s.uniforms, uni);
    s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vAt;').replace('#include <project_vertex>', '#include <project_vertex>\nvAt = (modelMatrix * vec4(transformed, 1.0)).xyz;');
    s.fragmentShader = s.fragmentShader.replace('#include <common>', '#include <common>\nvarying vec3 vAt;\n' + Object.keys(uni).map(k => `uniform ${uni[k].value.isVector4 ? 'vec4' : 'float'} ${k};`).join('\n'))
      .replace('#include <map_fragment>', '#include <map_fragment>\n' + code);
  };
  m.customProgramCacheKey = () => key;
  return m;
}
export const cornerWall = (m, H) => corner(m, 'wall', { uH: { value: H } }, 'diffuseColor.rgb *= mix(0.74, 1.0, smoothstep(-0.05, 0.7, vAt.y)) * mix(0.80, 1.0, smoothstep(-0.05, 0.6, uH - vAt.y));');
// r: 방의 [x0, z0, x1, z1](m), on: 그 변에 벽이 있으면 1 (트인 쪽은 0)
export const cornerFloor = (m, r, on) => corner(m, 'floor', { uR: { value: new THREE.Vector4(...r) }, uOn: { value: new THREE.Vector4(...on) } },
  'vec4 e = vec4(vAt.xz - uR.xy, uR.zw - vAt.xz); e = mix(vec4(1.0), mix(vec4(0.66), vec4(1.0), smoothstep(-0.04, 0.55, e)), uOn); diffuseColor.rgb *= e.x * e.y * e.z * e.w;');

// ───────── 가구 모델 ─────────
// size: 이 크기(m)일 때 본디 모양. cap: 늘릴 때 그대로 둘 양 끝의 비율 [x, y, z]. hue: 고른 색을 따르는 정도, gain: 가장 밝게 할 배수, metal: 금속 칸의 세기(없으면 0.6)
const MODELS = {
  sofa: { size: [2.0, 0.8, 0.88], cap: [0.16, 0.3, 0.3] },
  bed: { size: [1.5, 0.95, 2.0], cap: [0.12, 0.3, 0.2] },
  chair: { size: [0.45, 0.85, 0.5], cap: [0.3, 0.3, 0.3] },
  plant: { size: [0.45, 1.1, 0.45], hue: 0.3, gain: 1.7 },
  wc: { size: [0.4, 0.8, 0.7], metal: 1 },
  vanity: { size: [1.0, 1.4, 0.45], cap: [0.4, 0, 0], metal: 1 },
  shirt: { size: [0.5, 0.8, 0.12] }, coat: { size: [0.5, 1.1, 0.12] },
  fold: { size: [0.3, 0.2, 0.28] },
};
const loader = new THREE.TextureLoader(), gltf = new GLTFLoader();
const got = {}, asked = new Set();
let infoP = null, onReady = () => {};
export function whenReady(fn) { onReady = fn; }   // fn(이름): 그 모델을 다 받음 → 그 모델을 기다리던 가구를 다시 그림
export const missing = new Set();                 // 아직 못 받아 임시 모양으로 그린 모델 이름 (가구 하나를 그리기 전에 비우고, 그린 뒤 봄)
export function load(name, tries = 3) {
  if (!MODELS[name] || asked.has(name)) return;
  asked.add(name);
  infoP ||= fetch(url('models.json')).then(r => r.json());
  // 그림은 모델 밖에 따로 (사이트 보안 규칙이 모델 안에 든 그림을 막음)
  const pic = (k, color) => loader.loadAsync(url(`${name}_${k}.webp`)).then(t => { t.flipY = false; t.anisotropy = aniso; t.userData.keep = true; if (color) t.colorSpace = THREE.SRGBColorSpace; return t; });
  Promise.all([gltf.loadAsync(url(name + '.glb')), infoP, pic('c', true), pic('m'), pic('n')]).then(([g, info, map, rm, nm]) => {
    let mesh = null; g.scene.updateMatrixWorld(true); g.scene.traverse(o => { if (o.isMesh && !mesh) mesh = o; });
    const geo = mesh.geometry; geo.applyMatrix4(mesh.matrixWorld); geo.computeBoundingBox();
    const b = geo.boundingBox, size = MODELS[name].size, s = b.getSize(new THREE.Vector3());
    geo.translate(-(b.min.x + b.max.x) / 2, -b.min.y, -(b.min.z + b.max.z) / 2);
    geo.scale(size[0] / s.x, size[1] / s.y, size[2] / s.z);
    got[name] = { geo, ref: info[name]?.ref, cut: new Map(), mat: new THREE.MeshStandardMaterial({ map, roughnessMap: rm, metalnessMap: rm, normalMap: nm, roughness: 1, metalness: MODELS[name].metal ?? 0.6, envMapIntensity: 0.9 }) };
    onReady(name);
  }).catch(() => { asked.delete(name); infoP = null; if (tries > 1) setTimeout(() => load(name, tries - 1), 2000); });
}
// 늘리기: 양 끝 cap만큼은 본디 크기, 가운데만 늘어남 (줄일 때는 고르게)
const stretch = (p, L0, L, c) => (L <= L0 || !c ? p * L / L0 : p < c * L0 ? p : p > L0 * (1 - c) ? p + L - L0 : c * L0 + (p - c * L0) * (L - 2 * c * L0) / (L0 * (1 - 2 * c)));
function sized(m, M, w, h, d) {   // 같은 크기는 모양을 같이 씀 (의자 넷이 하나를)
  const key = [w, h, d].map(v => v.toFixed(3)).join('x'); let geo = m.cut.get(key); if (geo) return geo;
  geo = m.geo.clone(); const P = geo.attributes.position, [W, H, D] = M.size, [cx, cy, cz] = M.cap || [0, 0, 0];
  for (let i = 0; i < P.count; i++) P.setXYZ(i, stretch(P.getX(i) + W / 2, W, w, cx) - w / 2, stretch(P.getY(i), H, h, cy), stretch(P.getZ(i) + D / 2, D, d, cz) - d / 2);
  geo.boundingBox = null; geo.computeBoundingSphere(); geo.userData.keep = true;
  if (m.cut.size > 30) { const k = m.cut.keys().next().value; m.cut.get(k).dispose(); m.cut.delete(k); }   // 버려도 아직 쓰는 가구가 있으면 three가 다시 올림
  m.cut.set(key, geo);
  return geo;
}
// 부품: 파일 하나에 든 여러 조각을 코드가 치수대로 조립함 (서랍장). 꼭짓점 색 = 구워 둔 틈새 그늘
// → { 조각 이름: 모양 }. 아직 못 받았으면 받기 시작하고 null
export function parts(name, tries = 3) {
  if (got[name]) return got[name];
  missing.add(name);
  if (!asked.has(name)) {
    asked.add(name);
    gltf.loadAsync(url(name + '.glb')).then(g => {
      const p = {}; g.scene.updateMatrixWorld(true);
      g.scene.traverse(o => { if (!o.isMesh) return; const q = p[o.name] = o.geometry.applyMatrix4(o.matrixWorld); q.setAttribute('uv', new THREE.Float32BufferAttribute(q.attributes.position.count * 2, 2)); q.userData.keep = true; });
      got[name] = p; onReady(name);
    }).catch(() => { asked.delete(name); if (tries > 1) setTimeout(() => parts(name, tries - 1), 2000); });
  }
  return null;
}
// 가운데가 원점인 판을 w×h(m)로. 가장자리 cap(m)은 그대로 두고 가운데만 늘리거나 줄임
export function fit(geo, w, h, cap) {
  const g = geo.clone(), P = g.attributes.position, s = geo.boundingBox || (geo.computeBoundingBox(), geo.boundingBox), W = s.max.x - s.min.x, H = s.max.y - s.min.y;
  const at = (p, L0, L) => (L < cap * 2.1 ? p * L / L0 : Math.abs(p) > L0 / 2 - cap ? p + Math.sign(p) * (L - L0) / 2 : p * (L - 2 * cap) / (L0 - 2 * cap));
  for (let i = 0; i < P.count; i++) { P.setX(i, at(P.getX(i), W, w)); P.setY(i, at(P.getY(i), H, h)); }
  g.userData = {}; g.boundingBox = null; g.boundingSphere = null;
  return g;
}
const lum = (r, g, b) => 0.2126 * r + 0.7152 * g + 0.0722 * b;
// 가구 모델 하나 (w·h·d m, color: THREE.Color). 아직 못 받았으면 받기 시작하고 null
export function model(name, w, h, d, color) {
  const m = got[name], M = MODELS[name];
  if (!m) { load(name); missing.add(name); return null; }
  const mat = m.mat.clone();
  if (m.ref) {   // 고른 색 입히기: 본디 그림의 밝고 어두움은 살리고 색만 바꿈
    const L0 = lum(...m.ref), L1 = lum(color.r, color.g, color.b), up = Math.min(L1 / L0, M.gain || 99), k = up / Math.max(L1, 1e-4);
    const tint = { value: new THREE.Vector4(color.r * k, color.g * k, color.b * k, up) }, hue = { value: M.hue ?? 0.92 };
    mat.onBeforeCompile = s => {
      s.uniforms.uTint = tint; s.uniforms.uHue = hue;
      s.fragmentShader = s.fragmentShader.replace('#include <common>', '#include <common>\nuniform vec4 uTint; uniform float uHue;')
        .replace('#include <map_fragment>', '#include <map_fragment>\nfloat tintAt = texture2D(roughnessMap, vRoughnessMapUv).r; diffuseColor.rgb = mix(diffuseColor.rgb, mix(diffuseColor.rgb * uTint.w, uTint.rgb * dot(diffuseColor.rgb, vec3(0.2126, 0.7152, 0.0722)), uHue), tintAt);');
    };
    mat.customProgramCacheKey = () => 'tint';
  }
  const mesh = new THREE.Mesh(sized(m, M, w, h, d), mat); mesh.userData.solo = true;
  return mesh;
}

// ───────── 책 (책등 그림을 한 권씩 잘라 붙임) ─────────
let books = null, booksP = null;
export function bookList() {
  if (!books) { missing.add('books'); booksP ||= fetch(url('books.json')).then(r => r.json()).then(j => { books = j; onReady('books'); }).catch(() => { booksP = null; }); }
  return books;
}
export function book(i, h) {   // → { w: 두께(m), tone: 표지 색, uv: 책등 그림에서 이 책의 자리 [왼, 아래, 오른, 위] }
  const [a, y0, b, y1, tone] = books.books[i % books.books.length];
  return { w: h * (b - a) / (y1 - y0), tone, uv: [a / books.w, 1 - y1 / books.h, b / books.w, 1 - y0 / books.h] };
}

// ───────── 바깥 나무·소나무·덤불 ─────────
// 잎 뭉치(소나무는 솔가지) 그림을 여러 장 겹침. 한 그루가 그리기 한 번이고, 빛은 나무 겉모양을 따라 부드럽게 받음
const GREEN = { leaf: 0.17, spray: 0.075 };   // 그림의 본디 밝기
export function foliage(kind, s, color, seed) {
  let q = seed * 9301 + 49297; const R = () => ((q = (q * 1103515245 + 12345) & 0x7fffffff) / 0x7fffffff);
  const pine = kind === 'pine', bush = kind === 'bush', pic = pine ? 'spray' : 'leaf', pos = [], nor = [], uv = [], col = [], idx = [];
  const X = new THREE.Vector3(), Y = new THREE.Vector3(), Z = new THREE.Vector3(), C = new THREE.Vector3(), n = new THREE.Vector3(), up = new THREE.Vector3(0, 1, 0);
  const card = (w, h, drop, shade, mid) => {   // C에서 X·Y 쪽으로 펼친 네모. drop: 그림 위 끝이 C에서 얼마나 올라가는지 (0.5면 C가 가운데)
    const at = pos.length / 3;
    for (const [a, b] of [[-0.5, 0], [0.5, 0], [0.5, 1], [-0.5, 1]]) {
      v2.copy(C).addScaledVector(X, a * w).addScaledVector(Y, (b - 1 + drop) * h); pos.push(v2.x, v2.y, v2.z);
      n.set(v2.x - mid[0], v2.y - mid[1], v2.z - mid[2]).normalize().addScaledVector(up, 0.35).normalize(); nor.push(n.x, n.y, n.z);
      uv.push(a + 0.5, b); col.push(shade, shade, shade);
    }
    idx.push(at, at + 1, at + 2, at, at + 2, at + 3);
  };
  if (pine) {
    for (let k = 0; k < 12; k++) {   // 아래에서 위로 갈수록 짧아지는 가지 층
      const t = k / 11, len = (1.02 - 0.72 * t) * s, y = (0.72 + 1.8 * t) * s, many = 8 - Math.round(t * 3), turn = R() * 6.28;
      for (let i = 0; i < many; i++) {
        const a = turn + i / many * 6.283 + (R() - 0.5) * 0.3, tilt = -0.42 - 0.25 * (1 - t) + (R() - 0.5) * 0.16;
        Y.set(Math.cos(a) * Math.cos(tilt), Math.sin(tilt), Math.sin(a) * Math.cos(tilt)).negate(); X.set(-Math.sin(a), 0, Math.cos(a)); C.set(0, y, 0);
        card(len * 1.05, len * 1.1, 0, 0.5 + 0.4 * t + R() * 0.3, [0, y - len * 0.7, 0]);
      }
    }
    for (const a of [0, 1.57]) { X.set(Math.cos(a), 0, Math.sin(a)); C.set(0, 2.2 * s, 0); Y.set(0, -1, 0); card(0.42 * s, 0.66 * s, 0, 1, [0, 2.1 * s, 0]); }   // 꼭대기
  } else {
    // 덩어리 몇 개가 뭉친 모양 [x, y, z, 반지름, 장수]
    const mid = bush ? [0, 0.05 * s, 0] : [0, 1.65 * s, 0], big = (bush ? 0.42 : 0.66) * s;
    const puffs = bush ? [[0, 0.17, 0, 0.27, 12], [-0.22, 0.13, 0.04, 0.2, 8], [0.22, 0.14, -0.03, 0.2, 8]]
      : [[0, 1.75, 0, 0.6, 22], [-0.42, 1.45, 0.18, 0.4, 13], [0.42, 1.5, -0.14, 0.42, 13], [0.1, 1.42, 0.4, 0.36, 10], [-0.08, 1.5, -0.42, 0.36, 10], [0.05, 2.18, 0.05, 0.42, 12]];
    for (const [px, py, pz, pr, many] of puffs) for (let i = 0; i < many; i++) {   // 덩어리 겉면에 고르게 흩은 자리(나선)에 바깥을 보는 잎 뭉치
      const y = bush ? 1 - i / many * 1.1 : 1 - 2 * (i + 0.5) / many, a = i * 2.39996 + R() * 0.7, c = Math.sqrt(Math.max(0, 1 - y * y)), deep = i % 3 === 0 ? 0.3 : 0.55 + R() * 0.35;
      Z.set(Math.cos(a) * c, y, Math.sin(a) * c); C.set((px + Z.x * pr * deep) * s, (py + Z.y * pr * deep) * s, (pz + Z.z * pr * deep) * s);
      Z.x += (R() - 0.5) * 0.9; Z.y += (R() - 0.5) * 0.7; Z.z += (R() - 0.5) * 0.9; Z.normalize();
      X.crossVectors(Math.abs(Z.y) > 0.95 ? n.set(1, 0, 0) : up, Z).normalize(); Y.crossVectors(Z, X); X.applyAxisAngle(Z, R() * 6.28); Y.crossVectors(Z, X);
      card(big * (0.85 + R() * 0.35), big * (0.85 + R() * 0.35), 0.5, 0.42 + 0.17 * (y + 1) + deep * 0.3, mid);
    }
  }
  const geo = new THREE.BufferGeometry(), F = THREE.Float32BufferAttribute;
  geo.setAttribute('position', new F(pos, 3)); geo.setAttribute('normal', new F(nor, 3)); geo.setAttribute('uv', new F(uv, 2)); geo.setAttribute('color', new F(col, 3)); geo.setIndex(idx);
  const L = lum(color.r, color.g, color.b), k = Math.min(pine ? 1.5 : 1.1, Math.max(0.8, L / GREEN[pic]));
  const c = new THREE.Color(1, 1, 1).lerp(new THREE.Color(color.r / L * 0.9, color.g / L * 0.9, color.b / L * 0.9), pine ? 0.25 : 0.12).multiplyScalar(k);
  const mat = new THREE.MeshStandardMaterial({ map: tex(pic), color: c, vertexColors: true, alphaTest: 0.42, side: THREE.DoubleSide, roughness: 0.85, envMapIntensity: 0.6 });
  mat.onBeforeCompile = o => { o.fragmentShader = o.fragmentShader.replace('#include <normal_fragment_begin>', '#include <normal_fragment_begin>\nnormal = normalize(vNormal);'); };   // 뒷면도 앞면과 같은 빛
  mat.customProgramCacheKey = () => 'leaf';
  return new THREE.Mesh(geo, mat);
}

// ───────── 한데 모으기: 재질이 같은 조각을 한 번에 그리게 (색과 구워 둔 그늘은 꼭짓점에). 책장 하나가 그리기 100번 → 4번 ─────────
// tag(mesh): 이 값이 같은 것끼리만 모음 (누르면 고르는 이름표 등). false면 그대로 둠. 고치는 재질(onBeforeCompile)·모델은 그대로
const plain = THREE.Material.prototype.onBeforeCompile;
export function pack(g, tag = () => '') {
  const sets = new Map(); g.updateMatrixWorld(true); const inv = g.matrixWorld.clone().invert();
  g.traverse(m => {
    if (!m.isMesh || m.userData.solo) return;
    const a = m.material, t = tag(m); if (t === false || Array.isArray(a) || !a.isMeshStandardMaterial || a.onBeforeCompile !== plain || (a.vertexColors && !a.userData.shade)) return;   // shade: 꼭짓점 색이 구워 둔 그늘인 재질
    const key = [t, a.map?.uuid, a.normalMap?.uuid, a.normalScale.x.toFixed(2), a.roughness.toFixed(1), a.metalness.toFixed(1), a.side, a.transparent && a.opacity, a.depthWrite, a.emissive.getHex() && a.emissiveIntensity && a.emissive.getHex() + ':' + a.emissiveIntensity, a.emissiveMap?.uuid, m.castShadow, m.receiveShadow, !!m.userData.noShadow].join('|');
    if (!sets.has(key)) sets.set(key, []); sets.get(key).push(m);
  });
  for (const ms of sets.values()) {
    if (ms.length < 2) continue;
    let nv = 0, ni = 0; for (const m of ms) { nv += m.geometry.attributes.position.count; ni += m.geometry.index ? m.geometry.index.count : m.geometry.attributes.position.count; }
    const pos = new Float32Array(nv * 3), nor = new Float32Array(nv * 3), uv = new Float32Array(nv * 2), col = new Float32Array(nv * 3), idx = nv > 65535 ? new Uint32Array(ni) : new Uint16Array(ni);
    let v = 0, k = 0; const T = new THREE.Matrix4(), N = new THREE.Matrix3();
    for (const m of ms) {
      const G = m.geometry, P = G.attributes.position, Q = G.attributes.normal, U = G.attributes.uv, C = m.material.vertexColors && G.attributes.color, c = m.material.color, n = P.count;
      T.multiplyMatrices(inv, m.matrixWorld); N.getNormalMatrix(T); const flip = T.determinant() < 0;
      for (let i = 0; i < n; i++) {
        v1.fromBufferAttribute(P, i).applyMatrix4(T); pos.set([v1.x, v1.y, v1.z], (v + i) * 3);
        v1.fromBufferAttribute(Q, i).applyMatrix3(N).normalize(); nor.set([v1.x, v1.y, v1.z], (v + i) * 3);
        if (U) { uv[(v + i) * 2] = U.getX(i); uv[(v + i) * 2 + 1] = U.getY(i); }
        const k1 = C ? C.getX(i) : 1; col[(v + i) * 3] = c.r * k1; col[(v + i) * 3 + 1] = c.g * k1; col[(v + i) * 3 + 2] = c.b * k1;
      }
      const I = G.index, cnt = I ? I.count : n; for (let i = 0; i < cnt; i++) { const j = flip ? i - i % 3 + 2 - i % 3 : i; idx[k + i] = v + (I ? I.getX(j) : j); }
      v += n; k += cnt;
    }
    const geo = new THREE.BufferGeometry(), A = THREE.BufferAttribute;
    geo.setAttribute('position', new A(pos, 3)); geo.setAttribute('normal', new A(nor, 3)); geo.setAttribute('uv', new A(uv, 2)); geo.setAttribute('color', new A(col, 3)); geo.setIndex(new A(idx, 1));
    const mat = ms[0].material.clone(); mat.color.set('#fff'); mat.vertexColors = true;
    const one = new THREE.Mesh(geo, mat); one.userData = { ...ms[0].userData }; one.castShadow = ms[0].castShadow; one.receiveShadow = ms[0].receiveShadow;
    for (const m of ms) { m.removeFromParent(); if (!m.geometry.userData.keep) m.geometry.dispose(); m.material.dispose(); }
    g.add(one);
  }
  return g;
}
