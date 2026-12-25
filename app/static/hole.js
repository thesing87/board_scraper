// 꿀꺽 구멍: 바닥의 구멍을 움직여 작은 것부터 삼키고, 커지면 소파·냉장고·나무·집까지 삼킴. 판마다 다른 것은 hole-stages.js에 있음
// - 단위 m, 바닥 y = 0, 카메라는 +z 쪽 위에서 내려다봄
// - 최고 기록·별·가족 순위는 계정에 둠 (/api/games/hole, 서버 hole.py). 끝난 판은 보낼 줄에 세워 두어 연결이 끊겨도 잃지 않음
// - YeYe홈 앱: 다른 탭으로 옮기면 window.appTabHidden, 뒤로가기는 window.ledgerBack이 불림. 끌어내려 새로고침은 window.appGesture로 막음
import * as THREE from '/vendor/three/three.module.min.js';
import { RoomEnvironment } from '/vendor/three/addons/environments/RoomEnvironment.js';
import { ART, STAGES, KIND, NEED, RX, RZ } from '/hole-stages.js';

const $ = id => document.getElementById(id), { sin, cos, min, max, abs, PI, hypot, exp, sqrt } = Math, TAU = PI * 2;
const clamp = (v, a, b) => v < a ? a : v > b ? b : v, lerp = (a, b, t) => a + (b - a) * t, ease = (r, dt) => 1 - exp(-r * dt);
function rng(s) { return () => ((s = Math.imul(s ^ s >>> 15, 1 | s) + 0x6D2B79F5 | 0, s ^ s >>> 14) >>> 0) / 4294967296; }

// ───────── 정해 둔 값 ─────────
const TIME = 120;                                                                    // 서버 hole.py와 같아야 함
const SIZES = [.07, .095, .13, .175, .235, .31, .41, .54, .70, .88];              // 구멍 반지름 (단계마다)
const FEED = .4;                                                                     // 지금 삼킬 수 있는 것 전체의 이만큼을 먹으면 다음 단계 (판에 feed가 있으면 그 값)
// 반짝이는 새 장난감 (2026-12-25에 고름). rough: 겉면 거칠기, glow: 가장자리 빛, sat: 색 짙기, at: 해 자리
const L = { sun: ['#fff3dc', 2.7], hemi: ['#ffffff', '#ffc4a8', 1.15], env: .8, exp: 1, bg: '#7fd0f0', tone: THREE.NeutralToneMapping, wall: ['#7a5be0', '#1a0d3a'], rim: '#ffffff', bar: '#ffd02e', rough: .26, glow: ['#ffffff', .22], sat: 1.12, at: [-3.2, 7.4, 4.4], soft: 3, shade: '#5a2a18' };

// ───────── 이 기기에 두는 것과 계정 ─────────
const store = {
  get(k, d = null) { try { return JSON.parse(localStorage.getItem('hole-' + k)) ?? d; } catch (e) { return d; } },
  set(k, v) { try { localStorage.setItem('hole-' + k, JSON.stringify(v)); } catch (e) { /* 저장이 막힌 곳에서는 그냥 넘어감 */ } },
};
const opt = { stage: 0, mute: false, ...store.get('opt', {}) }, keep = () => store.set('opt', opt);
let stage = STAGES[opt.stage] || STAGES[0];
const API = '/api/games/hole', none = () => STAGES.map(() => 0);
const NEW = { me: 0, best: none(), stars: none(), plays: none(), week: { stages: STAGES.map(() => []), total: [], last: null } };
let me = { ...NEW, ...store.get('me', {}) }, seenAt = 0;                                // 서버가 준 내 상태. 닿기 전에는 이 기기의 사본
async function call(body) {
  const res = await fetch(API, body ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), keepalive: true }      // keepalive: 창을 닫아도 마저 보냄
    : { cache: 'no-store', signal: AbortSignal.timeout?.(8000) }), data = await res.json();
  if (!res.ok) throw Object.assign(new Error(data.message), { status: res.status }); return data;
}
function learn(s) { me = Object.fromEntries(Object.keys(NEW).map(k => [k, s[k] ?? NEW[k]])); store.set('me', me); }
// 끝난 판을 줄에 세우고 차례로 보냄. 닿지 않으면 남겨 두었다가 다음에 다시 (서버는 같은 판을 한 번만 셈)
const unsent = () => store.get('unsent', []), mine = x => !(me.me && x.who && x.who !== me.me);      // 같은 기기를 쓰는 다른 가족의 것은 그대로 둠
let sending = Promise.resolve();
const flush = () => sending = sending.catch(() => { /* 앞의 것은 앞에서 다룸 */ }).then(async () => {
  for (const x of unsent().filter(mine)) { try { learn(await call({ action: 'finish', run: x.id, result: x.result })); } catch (e) { if (e.status !== 400) throw e; } store.set('unsent', unsent().filter(y => y.id !== x.id)); }
});
const lost = e => { if (e.status === 401 && !window.GUEST) location.reload(); };        // 로그인이 풀림: 서버가 로그인 창으로 보냄
async function connect() { seenAt = performance.now(); try { learn(await call()); await flush(); } catch (e) { lost(e); } marks(); if (mode === 'board') board(); }
const played = i => me.plays[i] + unsent().filter(x => mine(x) && x.result.stage === i).length;      // 그 판을 한 수: 할 때마다 목표가 바뀜

// ───────── 화면 ─────────
const root = document.documentElement, cv = $('cv'), gl = new THREE.WebGLRenderer({ canvas: cv, antialias: true, powerPreference: 'high-performance' });
gl.shadowMap.enabled = true; gl.shadowMap.type = THREE.PCFSoftShadowMap; gl.shadowMap.autoUpdate = false;
const scene = new THREE.Scene(), FOV = 34, cam = new THREE.PerspectiveCamera(FOV, 1, .05, 60);
{ const p = new THREE.PMREMGenerator(gl); scene.environment = p.fromScene(new RoomEnvironment(), .04).texture; p.dispose(); }
const hemi = new THREE.HemisphereLight(), sun = new THREE.DirectionalLight(); sun.position.set(-3.2, 7.4, 4.4); sun.castShadow = true; sun.shadow.mapSize.set(2048, 2048);
Object.assign(sun.shadow.camera, { left: -4.6, right: 4.6, top: 4.9, bottom: -4.9, near: 1, far: 16 }); sun.shadow.bias = -.0005; sun.shadow.normalBias = .01; sun.shadow.radius = 3; scene.add(hemi, sun, sun.target);
let dpr = min(devicePixelRatio || 1, 2), W = 1, H = 1;
function resize() { const b = $('stage').getBoundingClientRect(); W = max(1, b.width); H = max(1, b.height); gl.setPixelRatio(dpr); gl.setSize(W, H, false); cam.aspect = W / H; cam.updateProjectionMatrix(); }

// 바닥은 구멍 자리를 비우고, 구멍에 빠진 것은 깊을수록 어둡게
const uGlow = { value: new THREE.Vector4(1, 1, 1, 0) }, uSat = { value: 1 }, uHole = { value: new THREE.Vector3(0, 0, .07) }, uDeep = { value: .2 };
function patch(m, cut) {
  m.onBeforeCompile = s => {
    s.uniforms.uHole = uHole; s.uniforms.uDeep = uDeep; s.uniforms.uGlow = uGlow; s.uniforms.uSat = uSat;
    s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vAtW;').replace('#include <project_vertex>', '#include <project_vertex>\nvec4 atW = vec4(transformed, 1.0);\n#ifdef USE_INSTANCING\natW = instanceMatrix * atW;\n#endif\nvAtW = (modelMatrix * atW).xyz;');
    s.fragmentShader = s.fragmentShader.replace('#include <common>', '#include <common>\nvarying vec3 vAtW; uniform vec3 uHole; uniform float uDeep, uSat; uniform vec4 uGlow;'); const tone = 'gl_FragColor.rgb = max(mix(vec3(dot(gl_FragColor.rgb, vec3(.3, .59, .11))), gl_FragColor.rgb, uSat), 0.0);\n';
    s.fragmentShader = cut ? s.fragmentShader.replace('#include <clipping_planes_fragment>', 'if (distance(vAtW.xz, uHole.xy) < uHole.z) discard;\n#include <clipping_planes_fragment>').replace('#include <tonemapping_fragment>', tone + '#include <tonemapping_fragment>') : s.fragmentShader.replace('#include <tonemapping_fragment>', (m.isMeshStandardMaterial ? 'gl_FragColor.rgb += uGlow.rgb * uGlow.a * pow(1.0 - clamp(dot(normalize(vNormal), normalize(vViewPosition)), 0.0, 1.0), 2.6) * diffuseColor.rgb;\n' : '') + tone + 'gl_FragColor.rgb *= clamp(1.0 + vAtW.y / uDeep, 0.0, 1.0);\n#include <tonemapping_fragment>');
  };
  m.customProgramCacheKey = () => cut ? 'cut' : 'deep'; return m;
}

// ───────── 모델 받기 ─────────
const bytes = s => Uint8Array.from(atob(s), c => c.charCodeAt(0)), tl = new THREE.TextureLoader();
function geometry(d) {
  const g = new THREE.BufferGeometry(), at = (k, T, w) => new THREE.BufferAttribute(new T(bytes(d[k]).buffer), w, true);
  g.setAttribute('position', at('p', Int16Array, 3)); g.setAttribute('normal', at('n', Int8Array, 3)); g.setAttribute('uv', at('u', Uint16Array, 2)); g.setIndex(new THREE.BufferAttribute(new Uint16Array(bytes(d.i).buffer), 1)); g.scale(32767 / 32000, 32767 / 32000, 32767 / 32000); return g;
}
const pic = async (n, more) => { const t = await tl.loadAsync(ART(n)); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; if (more) t.wrapS = t.wrapT = THREE.MirroredRepeatWrapping; return t; };
async function kit(id) {
  const m = await fetch(ART('m-' + id, 'json')).then(r => { if (!r.ok) throw Error(r.status); return r.json(); }), k = {};
  await Promise.all(Object.keys(m).map(async n => { const t = await pic(n); t.flipY = false; t.anisotropy = 4; k[n] = { geo: geometry(m[n]), size: m[n].size, map: t }; })); return k;
}

// ───────── 판에 놓기 ─────────
function layout(K, st) {
  const out = [], decos = [], R = rng(20261225), long = k => st.size?.[k] ?? KIND[k][1], dim = k => { const v = KIND[k]; return v.length > 2 ? [v[1], v[3], v[2]] : (K[k]?.size || [1, 1, 1]).map(q => q * long(k)); };
  const put = (k, x, z, a = 0, y = 0, on = null) => { const [w, h, d] = dim(k), o = { k, x, y, z, a, w, h, d, on: on ? [].concat(on) : null, f: min(w, d) / 2, need: st.need?.[k] ?? (st.size?.[k] ? 0 : NEED[k]) ?? 0 }; o.need ||= .56 * sqrt(w * d); o.pts = 5 * max(1, Math.round((o.need * 100) ** 1.5 / 3)); out.push(o); return o; };
  const deco = (k, x, z, a = 0, y = 0, s = 1) => decos.push({ k, x, y, z, a, s });
  const free = (x, z, f) => abs(x) < RX - .12 && abs(z) < RZ - .12 && out.every(o => o.y > .01 || hypot(o.x - x, o.z - z) > max(o.w, o.d) / 2 + f + .025) && hypot(x, z - 2.72) > .17;
  const strew = (k, n, x0, x1, z0, z1) => { const f = max(dim(k)[0], dim(k)[2]) / 2; for (let i = 0, t = 0; i < n && t < 400; t++) { const x = lerp(x0, x1, R()), z = lerp(z0, z1, R()); if (free(x, z, f)) { put(k, x, z, R() * TAU); i++; } } };
  st.place({ put, strew, dim, deco, R });
  const c = put(st.guard, ...st.spots[0], -.7); c.guard = true; c.pts = 0; c.need = 9; return { list: out, decos };
}

const shadeTex = (() => { const c = document.createElement('canvas'); c.width = c.height = 64; const x = c.getContext('2d'), g = x.createRadialGradient(32, 32, 4, 32, 32, 32); g.addColorStop(0, 'rgba(255,255,255,.62)'); g.addColorStop(.45, 'rgba(255,255,255,.34)'); g.addColorStop(1, 'rgba(255,255,255,0)'); x.fillStyle = g; x.fillRect(0, 0, 64, 64); return new THREE.CanvasTexture(c); })();
const MATTE = new Set(['teddy', 'cat', 'dog', 'cushion', 'plant', 'cookie', 'books', 'basket', 'bread', 'picnic', 'bush', 'tree', 'tent', 'broccoli']);
async function build(st) {
  const g = new THREE.Group(), [K, floorT, wallT, outT, ...rugT] = await Promise.all([kit(st.id), pic(st.floor[0], true), st.wall ? pic(st.wall[0], true) : null, st.out ? pic(st.out, true) : null, ...st.rugs.map(r => pic(r.tex, !!r.ty))]);
  const plain = (c, r) => new THREE.MeshStandardMaterial({ color: c, roughness: r }), cloth = (map, r = 1) => new THREE.MeshStandardMaterial({ map, roughness: r, envMapIntensity: .5 });
  const ground = (map, w, d, tile, y, r) => { const q = new THREE.PlaneGeometry(w, d).rotateX(-PI / 2), u = q.attributes.uv; for (let i = 0; i < u.count; i++) u.setXY(i, u.getX(i) * w / tile, u.getY(i) * d / tile); const m = new THREE.Mesh(q, patch(cloth(map, r), true)); m.position.y = y; m.receiveShadow = true; g.add(m); return m; };
  { const m = ground(floorT, RX * 2, RZ * 2, st.floor[1], 0, st.wall ? min(1, L.rough + .16) : .95).material; if (st.floor[2]) m.color.set(st.floor[2]); } if (outT) ground(outT, 34, 34, 2.4, -.012, 1).material.color.set('#cfe3c0');
  st.rugs.forEach((r, i) => { const y = r.y ||= r.ty || r.tex === 't-cross' ? .004 : .012, q = new THREE.BoxGeometry(r.w, y, r.d), u = q.attributes.uv; if (r.ty) for (let j = 0; j < u.count; j++) { const a = u.getX(j), b = u.getY(j); r.turn ? u.setXY(j, b, a * r.ty) : u.setXY(j, a, b * r.ty); } const m = new THREE.Mesh(q, patch(cloth(rugT[i]), true)); m.position.set(r.x, y / 2, r.z); m.receiveShadow = true; g.add(m); });
  if (st.wall) {
    const wall = cloth(wallT, .95), base = plain('#ffffff', .5), edge = plain('#ffffff', .8), HH = 2.3, T = .12, tile = st.wall[1];
    const slab = (w, h, d, x, y, z, m = wall) => { const q = new THREE.BoxGeometry(w, h, d); if (m === wall) { const u = q.attributes.uv, l = max(w, d); for (let i = 0; i < u.count; i++) u.setXY(i, u.getX(i) * l / tile, u.getY(i) * h / tile); } const o = new THREE.Mesh(q, m); o.position.set(x, y, z); o.receiveShadow = true; g.add(o); };
    slab(RX * 2 + T * 2, HH, T, 0, HH / 2, -RZ - T / 2); slab(T, HH, RZ * 2, -RX - T / 2, HH / 2, 0); slab(T, HH, RZ * 2, RX + T / 2, HH / 2, 0);
    slab(RX * 2 + T * 2, .03, T, 0, HH + .015, -RZ - T / 2, base); slab(T, .03, RZ * 2, -RX - T / 2, HH + .015, 0, base); slab(T, .03, RZ * 2, RX + T / 2, HH + .015, 0, base);
    slab(RX * 2, .075, .014, 0, .0375, -RZ + .007, base); slab(.014, .075, RZ * 2, -RX + .007, .0375, 0, base); slab(.014, .075, RZ * 2, RX - .007, .0375, 0, base); slab(RX * 2 + T * 2, .5, .1, 0, -.25, RZ + .05, edge);
  }
  if (st.fence) {                                                                    // 둥근 말뚝 울타리: 뒤와 양옆
    const M = new THREE.Matrix4(), q = new THREE.Quaternion(), up = new THREE.Vector3(0, 1, 0), one = new THREE.Vector3(1, 1, 1), run = [[0, -RZ - .1, RX * 2 + .3, 0], [-RX - .1, 0, RZ * 2 + .3, PI / 2], [RX + .1, 0, RZ * 2 + .3, PI / 2]], post = [], rail = [];
    for (const [x, z, l, a] of run) { q.setFromAxisAngle(up, a); const n = Math.round(l / .215); for (let i = 0; i < n; i++) { const t = -l / 2 + (i + .5) * l / n; post.push(M.compose(new THREE.Vector3(x + cos(a) * t, .2, z - sin(a) * t), q, one).clone()); } for (const y of [.13, .3]) rail.push(M.compose(new THREE.Vector3(x, y, z), q, new THREE.Vector3(l, 1, 1)).clone()); }
    for (const [geo, ms] of [[new THREE.CapsuleGeometry(.075, .32, 3, 10).scale(1, 1, .42), post], [new THREE.BoxGeometry(1, .055, .1), rail]]) { const m = new THREE.InstancedMesh(geo, patch(new THREE.MeshStandardMaterial({ color: st.fence, roughness: L.rough + .15 }), false), ms.length); ms.forEach((v, i) => m.setMatrixAt(i, v)); m.castShadow = m.receiveShadow = true; m.frustumCulled = false; g.add(m); }
  }
  // 물건: 같은 것끼리 한 번에 그림
  const { list, decos } = layout(K, st), miss = new Set(), skin = {}, mesh = (k, n) => { const M = K[k]; if (!M) { miss.add(k); return null; } const m = new THREE.InstancedMesh(M.geo, skin[k] ||= patch(new THREE.MeshStandardMaterial({ map: M.map, roughness: L.rough + (MATTE.has(k) ? (1 - L.rough) * .7 : 0) }), false), n); m.castShadow = m.receiveShadow = true; m.frustumCulled = false; g.add(m); return m; };
  const scale = k => { const v = KIND[k], z = K[k].size, l = st.size?.[k] ?? v[1]; return v.length > 2 ? [v[1] / z[0], v[3] / z[1], v[2] / z[2]] : [l, l, l]; }, by = l => { const o = {}; for (const i of l) (o[i.k] ||= []).push(i); return Object.entries(o); };
  for (const [k, l] of by(list)) { const m = mesh(k, l.length); if (m) { const sc = scale(k); l.forEach((it, i) => { it.mesh = m; it.i = i; it.sc = sc; }); } }
  for (const [k, l] of by(decos)) { const m = mesh(k, l.length); if (m) { const v = KIND[k], sc = v.length > 2 ? scale(k) : [v[1], v[1], v[1]]; l.forEach((o, i) => m.setMatrixAt(i, new THREE.Matrix4().compose(new THREE.Vector3(o.x, o.y, o.z), new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), o.a), new THREE.Vector3(...sc.map(v => v * o.s))))); } }
  const all = list.filter(i => i.mesh), bl = new THREE.InstancedMesh(new THREE.PlaneGeometry(1, 1).rotateX(-PI / 2), patch(new THREE.MeshBasicMaterial({ map: shadeTex, color: L.shade, transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -3, polygonOffsetUnits: -3 }), true), all.length); bl.frustumCulled = false; bl.renderOrder = 2; g.add(bl);
  if (miss.size) console.warn('모델 없음', st.id, [...miss].join(' ')); let total = 0; all.forEach((it, i) => { it.id = i; total += it.pts; it.home = [it.x, it.y, it.z, it.a]; }); return { g, items: all, bl, st, total };
}
function toss(w) { w.g.traverse(o => { if (!o.isMesh) return; o.geometry.dispose(); if (o.material.map && o.material.map !== shadeTex) o.material.map.dispose(); o.material.dispose(); o.dispose?.(); }); }

// ───────── 구멍 ─────────
const pit = new THREE.Mesh(new THREE.CylinderGeometry(1, .9, 2.4, 56, 1, true).translate(0, -1.2, 0), new THREE.ShaderMaterial({ side: THREE.BackSide, uniforms: { a: { value: new THREE.Color() }, b: { value: new THREE.Color() } }, vertexShader: 'varying float y; void main(){ y = -position.y / 2.4; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }', fragmentShader: 'varying float y; uniform vec3 a, b; void main(){ gl_FragColor = vec4(mix(a, b, smoothstep(0.0, 0.62, y)) * (1.0 - 0.10 * step(0.5, fract(y * 9.0))), 1.0);\n#include <colorspace_fragment>\n}' }));
const lid = new THREE.Mesh(new THREE.CircleGeometry(.92, 40).rotateX(-PI / 2).translate(0, -2.39, 0), new THREE.MeshBasicMaterial({ color: '#000' }));
const rimU = { at: { value: 0 }, rim: { value: new THREE.Color() }, bar: { value: new THREE.Color() }, k: { value: 1 } };
const ring = (k, test) => new THREE.Mesh(new THREE.RingGeometry(.985, 1.24, 72, 1).rotateX(-PI / 2), new THREE.ShaderMaterial({ transparent: true, depthWrite: false, depthTest: test, polygonOffset: true, polygonOffsetFactor: -6, polygonOffsetUnits: -6, uniforms: { ...rimU, k: { value: k } }, vertexShader: 'varying vec2 p; void main(){ p = position.xz; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }', fragmentShader: `varying vec2 p; uniform float at, k; uniform vec3 rim, bar;
void main(){ float r = length(p), w = fwidth(r) * 1.2, t = atan(p.x, -p.y) / 6.2831853; t = t < 0.0 ? t + 1.0 : t;
 float a = smoothstep(.985, .985 + w, r) * (1.0 - smoothstep(1.06 - w, 1.06, r)), b = smoothstep(1.095, 1.095 + w, r) * (1.0 - smoothstep(1.195 - w, 1.195, r));
 vec4 c = vec4(rim, a); c = mix(c, t < at ? vec4(bar, 1.0) : vec4(.10, .05, .14, .42), b); c.a *= k; if (c.a < .01) discard; gl_FragColor = c;\n#include <colorspace_fragment>\n}` }));
const rim1 = ring(1, true), rim2 = ring(.3, false); rim1.renderOrder = 4; rim2.renderOrder = 9; for (const o of [pit, lid, rim1, rim2]) { o.frustumCulled = false; scene.add(o); }

// 삼킬 때 구멍 테두리에서 튀는 작은 조각
const BITS = 48, bitM = new THREE.InstancedMesh(new THREE.IcosahedronGeometry(1, 1), new THREE.MeshBasicMaterial({ toneMapped: false }), BITS), bit = [...Array(BITS)].map((_, i) => ({ t: 0, x: 0, y: 0, z: 0, vx: 0, vy: 0, vz: 0, s: 0 })); let bitN = 0; bitM.frustumCulled = false; scene.add(bitM);
{ const c = new THREE.Color(); for (let i = 0; i < BITS; i++) bitM.setMatrixAt(i, new THREE.Matrix4().makeScale(0, 0, 0)), bitM.setColorAt(i, c.set(['#ffd02e', '#ff7d9c', '#6fe0c2', '#ffffff', '#a58bff'][i % 5])); }
function burst(it) { const n = clamp(Math.round(3 + it.need * 22), 3, 14), R = G.R; for (let i = 0; i < n; i++) { const b = bit[bitN++ % BITS], a = Math.random() * TAU, v = R * (.7 + Math.random() * 1.1); b.t = .5 + Math.random() * .25; b.x = G.x + cos(a) * R * .95; b.z = G.z + sin(a) * R * .95; b.y = .01; b.vx = cos(a) * v; b.vz = sin(a) * v; b.vy = R * (3.4 + Math.random() * 3.2); b.s = R * (.045 + Math.random() * .05); } }
function bits(dt) { let any = false; for (let i = 0; i < BITS; i++) { const b = bit[i]; if (b.t <= 0) { if (b.s) { b.s = 0; bitM.setMatrixAt(i, ZERO); any = true; } continue; } any = true; b.t -= dt; b.vy -= G.R * 15 * dt; b.x += b.vx * dt; b.y = max(.004, b.y + b.vy * dt); b.z += b.vz * dt; const s = b.s * min(1, max(0, b.t) * 5); bitM.setMatrixAt(i, M4.compose(P.set(b.x, b.y, b.z), Q.identity(), S.set(s, s, s))); } if (any) bitM.instanceMatrix.needsUpdate = true; }

// ───────── 놀이 ─────────
const REST = 0, TIP = 1, LOOSE = 2, HOP = 3, GONE = 4;
let world = null, items = [], mode = 'load', demo = true, goals = [], G = {}, dirty = 0;
const M4 = new THREE.Matrix4(), M5 = new THREE.Matrix4(), Q = new THREE.Quaternion(), Q2 = new THREE.Quaternion(), P = new THREE.Vector3(), S = new THREE.Vector3(), UP = new THREE.Vector3(0, 1, 0), AX = new THREE.Vector3(), ZERO = new THREE.Matrix4().makeScale(0, 0, 0);
function pose(it) {                                                                    // 가운데를 축으로 기울임
  if (it.st === GONE) { it.mesh.setMatrixAt(it.i, ZERO); it.mesh.instanceMatrix.needsUpdate = true; return; }
  Q.setFromAxisAngle(UP, it.a); if (it.tilt) Q.premultiply(Q2.setFromAxisAngle(AX.set(it.ax, 0, it.az), it.tilt));
  const s = it.sc, h = it.h / 2; M4.compose(P.set(it.x, it.y + h + (it.up || 0), it.z), Q, S.set(1, 1, 1)); M4.multiply(M5.makeTranslation(0, -h, 0)); M4.scale(S.set(s[0], s[1], s[2]));
  it.mesh.setMatrixAt(it.i, M4); it.mesh.instanceMatrix.needsUpdate = true;
}
const lift = (x, z) => { let y = 0; for (const r of world.st.rugs) if (abs(x - r.x) < r.w / 2 && abs(z - r.z) < r.d / 2) y = max(y, r.y); return y; };       // 깔개·길 위의 높이
function foot(it) {                                                                    // 바닥에 닿은 그늘
  const on = it.st === REST && it.y < .01 || it.st === HOP; if (!on) M4.copy(ZERO); else { Q.setFromAxisAngle(UP, it.a); const r = it.k === 'table' || it.k === 'coffee' ? 0 : 1.42; M4.compose(P.set(it.x, lift(it.x, it.z) + .001, it.z), Q, S.set(it.w * r, 1, it.d * r)); } world.bl.setMatrixAt(it.id, M4); world.bl.instanceMatrix.needsUpdate = true;
}
function reset(n = 0) {
  for (const it of items) { [it.x, it.y, it.z, it.a] = it.home; Object.assign(it, { st: REST, tilt: 0, ax: 1, az: 0, up: 0, wob: 0, vy: 0, vx: 0, vz: 0, t: 0 }); pose(it); foot(it); }
  G = { x: 0, z: 2.72, vx: 0, vz: 0, lv: 0, R: SIZES[0], fed: 0, from: 0, to: 1, score: 0, eaten: 0, time: TIME, combo: 0, comboT: 0, log: [], big: null, stars: 0 };
  goals = world.st.goals[n % 3].map(([k, c]) => ({ k, c: min(c, items.filter(i => i.k === k).length), got: 0 })); next(); dirty = 2;
}
function next() {                                                                      // 다음 단계까지 먹을 몫: 지금 삼킬 수 있는 것에서 셈하니 언제나 닿을 수 있음
  if (G.lv >= SIZES.length - 1) { G.from = G.to = G.score; return; }
  const feed = (world.st.feed || FEED) * min(1, .3 + .2 * G.lv); let sum = 0; for (const it of items) if (it.need <= SIZES[G.lv]) sum += it.pts; G.from = G.score; G.to = max(G.score + 5, Math.round((sum * feed + (G.lv ? G.from * (1 - feed) * .55 : 0)) / 10) * 10);
}
const bar = () => G.lv >= SIZES.length - 1 ? 1 : clamp((G.score - G.from) / (G.to - G.from), 0, 1), done = () => G.score / world.total;
const input = { x: 0, z: 0 };
function free(it) { for (const c of items) if (c.st === REST && c.on && c.on.includes(it)) { c.st = LOOSE; const a = Math.atan2(c.x - it.x, c.z - it.z); c.vx = sin(a) * .25 + (Math.random() - .5) * .2; c.vz = cos(a) * .25 + (Math.random() - .5) * .2; c.vy = .5; c.spin = (Math.random() - .5) * 5; free(c); } }
function swallow(it, dx, dz, d) {
  it.st = TIP; it.rx = dx; it.rz = dz; it.up = 0; const long = max(it.w, it.d) / min(it.w, it.d) > 1.5; let vx = -dx, vz = -dz;
  if (long) { const along = it.w > it.d ? [cos(it.a), -sin(it.a)] : [sin(it.a), cos(it.a)], s = vx * along[0] + vz * along[1] < 0 ? -1 : 1; vx = along[0] * s; vz = along[1] * s; } const l = hypot(vx, vz) || 1; if (l < 1e-4) vx = 1;
  it.ax = vz / l; it.az = -vx / l; if (it.tilt) it.tilt = 0; it.spin = 0; free(it); foot(it); dirty = 2;
}
function eat(it) {
  it.st = GONE; pose(it); dirty = max(dirty, 1); G.score += it.pts; G.eaten++; G.combo = G.comboT > 0 ? G.combo + 1 : 1; G.comboT = .9; if (!G.big || it.need > G.big.need) G.big = it;
  if (!demo) { gain(it.pts); burst(it); sound.eat(it.need, G.combo); for (const g of goals) if (g.k === it.k && g.got < g.c) { g.got++; hud(); if (g.got === g.c) { G.stars++; sound.goal(); say(`${KIND[g.k][0]} 다 모았어요!`); } } if (it.need > .24 && it.k !== 'chair' && !(it.need < .3 && stage.id === 'town')) say(`${KIND[it.k][0]} 꿀꺽!`); }
  while (G.lv < SIZES.length - 1 && G.score >= G.to) { G.lv++; G.log.push([G.lv, Math.round(TIME - G.time)]); next(); if (!demo) { sound.grow(G.lv); say('구멍이 커졌어요'); } for (const o of items) if (o.st === REST && o.y < .01) { const q = hypot(o.x - G.x, o.z - G.z); if (q < G.R * 7) o.wob = -(q / G.R) * .02 - .001; } }
}
function step(dt) {
  if (!demo) G.time = max(0, G.time - dt); G.comboT -= dt;
  G.R += (SIZES[G.lv] - G.R) * ease(5, dt); const R = G.R, sp = .36 + 1.6 * R, k = ease(11, dt); G.vx += (input.x * sp - G.vx) * k; G.vz += (input.z * sp - G.vz) * k;
  const ox = G.x, oz = G.z; G.x = clamp(G.x + G.vx * dt, -RX + R * .72, RX - R * .72); G.z = clamp(G.z + G.vz * dt, -RZ + R * .72, RZ - R * 1.02); const mx = G.x - ox, mz = G.z - oz, g = min(9.8, 34 * R + 1.2);
  for (const it of items) {
    if (it.st === GONE) continue;
    if (it.st === REST) {
      const dx = it.x - G.x, dz = it.z - G.z, d = hypot(dx, dz);
      if (it.y < .01) {
        if (it.guard) { if (d < R + .34) leap(it); }
        else if (it.need <= R) { if (d < R - it.f * .25) { swallow(it, dx, dz, d); continue; } if (d < R + it.f * .35) { it.wob = max(it.wob, .12); it.ax = -dz / (d || 1); it.az = dx / (d || 1); } }
        else if (d < R + it.f * .55 && !(it.wob > 0)) { it.wob = .3; it.ax = -dz / (d || 1); it.az = dx / (d || 1); if (!demo) hint(it); }
      }
      if (it.wob) { if (it.wob < 0) { it.wob = min(0, it.wob + dt); if (it.wob === 0) it.hop = .28; } else { it.wob = max(0, it.wob - dt); it.tilt = sin(it.wob * 42) * .035 * min(1, it.wob * 6); if (!it.wob) it.tilt = 0; } pose(it); }
      if (it.hop > 0) { it.hop = max(0, it.hop - dt); it.up = sin(it.hop / .28 * PI) * min(.05, G.R * .22); if (!it.hop) it.up = 0; pose(it); }
      continue;
    }
    if (it.st === TIP) {
      it.t += dt; it.vy -= g * dt; const c = exp(-dt * (4 + it.t * 14)); it.rx *= c; it.rz *= c; it.x = G.x + it.rx; it.z = G.z + it.rz; it.y += it.vy * dt; it.tilt = min(1.9, it.tilt + dt * min(7, .5 + it.t * 13) * sqrt(g / 9.8) * min(1, .5 / max(.2, it.h)) * 1.6 ** 2);
      if (it.y + it.h < -R * 1.5 || it.y < -R * 2.4 - it.h * .4) eat(it); else pose(it); continue;
    }
    if (it.st === LOOSE) {
      it.vy -= 6.5 * dt; it.y += it.vy * dt; it.x = clamp(it.x + it.vx * dt, -RX + it.f + .02, RX - it.f - .02); it.z = clamp(it.z + it.vz * dt, -RZ + it.f + .02, RZ - it.f - .02); it.a += it.spin * dt; it.tilt = sin(it.t * 9) * .22 * exp(-it.t); it.t += dt;
      if (it.y <= 0) { const dx = it.x - G.x, dz = it.z - G.z, d = hypot(dx, dz); it.y = 0; if (d < R - it.f * .25 && it.need <= R) { it.vy = 0; it.t = 0; swallow(it, dx, dz, d); continue; } if (it.vy < -.7) { it.vy *= -.34; it.vx *= .6; it.vz *= .6; if (!demo) sound.thud(it.need); } else { it.st = REST; it.vy = it.tilt = it.t = 0; it.on = null; foot(it); dirty = 2; } } pose(it); continue;
    }
    if (it.st === HOP) { it.t += dt / .62; const t = min(1, it.t); it.x = lerp(it.fx, it.tx, t); it.z = lerp(it.fz, it.tz, t); it.up = sin(t * PI) * .55; it.a += dt * 2; if (t >= 1) { it.st = REST; it.up = 0; it.t = 0; dirty = 2; } pose(it); foot(it); }
  }
  if (!demo && G.time <= 0 && mode === 'play') finish(); if (!demo && mode === 'play' && !items.some(i => !i.guard && i.st !== GONE)) finish();
}
function leap(it) { let b = null, bd = -1; for (const [x, z] of world.st.spots) { const far = hypot(x - G.x, z - G.z), room = items.every(o => o === it || o.st !== REST || o.y > .01 || hypot(o.x - x, o.z - z) > max(o.w, o.d) / 2 + .2); const v = far + (room ? 5 : 0); if (v > bd) { bd = v; b = [x, z]; } } it.st = HOP; it.t = 0; it.fx = it.x; it.fz = it.z; [it.tx, it.tz] = b; if (!demo) { sound[world.st.guard](); say(world.st.shy); } }

// 저절로 노는 손 (처음 화면의 배경, 난이도 재기)
const bot = { t: 0, it: null, wait: .28, miss: .1 };
function steer(dt) {
  bot.t -= dt; if (bot.t <= 0 || !bot.it || bot.it.st !== REST) { bot.t = bot.wait + Math.random() * .3; let b = null, bv = 0; for (const it of items) { if (it.st !== REST || it.y > .01 || it.guard || it.need > G.R * .99) continue; const d = hypot(it.x - G.x, it.z - G.z), goal = goals.some(g => g.k === it.k && g.got < g.c) ? 1.7 : 1, v = it.pts ** .8 * goal / (d + G.R * 1.1) * (1 + bot.miss * 4 * (Math.random() - .5)); if (v > bv) { bv = v; b = it; } } bot.it = b; }
  const it = bot.it; if (!it) { input.x = input.z = 0; return; } const dx = it.x - G.x, dz = it.z - G.z, d = hypot(dx, dz) || 1, v = min(1, d / (G.R * .5)); input.x = dx / d * v; input.z = dz / d * v;
}

// ───────── 소리 ─────────
const sound = (() => {
  let ac, out; const on = () => { if (ac) { ac.resume?.(); return; } try { ac = new (window.AudioContext || window.webkitAudioContext)(); } catch { return; } out = ac.createGain(); out.gain.value = .6; out.connect(ac.destination); };
  const tone = (a, b, t, g, type = 'sine', at = 0) => { if (!ac || opt.mute) return; const o = ac.createOscillator(), v = ac.createGain(), n = ac.currentTime + at; o.type = type; o.frequency.setValueAtTime(a, n); o.frequency.exponentialRampToValueAtTime(max(20, b), n + t); v.gain.setValueAtTime(0, n); v.gain.linearRampToValueAtTime(g, n + .008); v.gain.exponentialRampToValueAtTime(.0008, n + t); o.connect(v).connect(out); o.start(n); o.stop(n + t + .02); };
  return { on, sleep() { ac?.suspend?.(); }, eat(n, c) { const f = clamp(150 / (n + .06), 90, 1500) * 2 ** (min(c, 12) / 12); tone(f * .7, f * 1.5, .1 + n * .2, .22); if (n > .15) tone(130, 42, .22 + n * .3, .5); }, grow() { [523, 659, 784, 1047].forEach((f, i) => tone(f, f, .22, .16, 'triangle', i * .06)); }, goal() { [784, 988, 1175, 1568].forEach((f, i) => tone(f, f, .3, .15, 'triangle', i * .08)); }, thud(n) { tone(170, 60, .12, .1 + n * .4); }, cat() { tone(620, 980, .14, .14, 'sawtooth'); tone(960, 520, .26, .12, 'sawtooth', .13); }, dog() { tone(420, 190, .1, .2, 'sawtooth'); tone(460, 200, .12, .2, 'sawtooth', .17); }, end() { [523, 659, 784, 1047, 1319].forEach((f, i) => tone(f, f, .5, .15, 'triangle', i * .11)); }, tick() { tone(880, 880, .06, .1, 'square'); } };
})();

// ───────── 글과 단추 ─────────
let sayT = 0, hintT = 0, lastSec = -1;
const say = t => { const e = $('say'); e.textContent = t; e.className = ''; void e.offsetWidth; e.className = 'on'; sayT = 1.2; };
const hint = it => { if (hintT > 0 || G.lv > 2) return; hintT = 5; say(`${KIND[it.k][0]}, 아직 너무 커요`); };
function hud() { $('goals').innerHTML = goals.map(g => `<li class="${g.got >= g.c ? 'ok' : ''}"><img src="${ART('i-' + g.k)}" alt="${KIND[g.k][0]}" width="44" height="44"><b>${g.got >= g.c ? '완료' : g.c - g.got}</b></li>`).join(''); }
const show = m => { mode = m; $('stage').dataset.mode = m; root.classList.toggle('playing', m === 'play' || m === 'pause' || m === 'done'); awake(m === 'play'); };
// 떠오르는 점수: 거의 같이 삼킨 것은 한데 모아 한 번에
const pops = [...Array(8)].map(() => { const e = document.createElement('b'); $('pops').append(e); return e; }), XP = { sum: 0, t: 0, n: 0, show: 0, last: '' }; const V3 = new THREE.Vector3(), won = n => n.toLocaleString('ko-KR');
function spot(x, y, z) { V3.set(x, y, z).project(cam); return [(V3.x + 1) / 2 * W, (1 - V3.y) / 2 * H]; }
function gain(n) { XP.sum += n; if (XP.t <= 0) XP.t = .09; }
function pop(n) { const e = pops[XP.n++ % pops.length], [x, y] = spot(G.x, 0, G.z - G.R * 1.05), side = (XP.n % 3 - 1) * 26; e.textContent = '+' + won(n); e.className = ''; e.style.left = clamp(x + side, 40, W - 40) + 'px'; e.style.top = max(150, y - 6) + 'px'; e.style.fontSize = clamp(20 + Math.log2(n / 5 + 1) * 3.4, 22, 54) + 'px'; void e.offsetWidth; e.className = n >= 200 ? 'on big' : 'on'; }
function xp(dt) {
  if (XP.t > 0 && (XP.t -= dt) <= 0) { pop(XP.sum); XP.sum = 0; } XP.show += (G.score - XP.show) * ease(12, dt); if (abs(G.score - XP.show) < 3) XP.show = G.score;
  const top = G.lv >= SIZES.length - 1, a = top ? XP.show : max(0, XP.show - G.from), b = top ? world.total : max(1, G.to - G.from), p = clamp(a / b, 0, 1), key = `${Math.round(a)}/${b}/${G.lv}/${Math.round(XP.show)}`;
  if (key !== XP.last) { XP.last = key; $('xpLv').textContent = top ? '가장 큼' : `크기 ${G.lv + 1}`; $('xpN').textContent = `${won(Math.round(a))} / ${won(b)}점`; $('xpP').textContent = Math.floor(p * 100) + '%'; $('xpT').textContent = `총 ${won(Math.round(XP.show))}점`; $('xpBar').style.transform = `scaleX(${p})`; }
}
function clock() { const s = Math.ceil(G.time); if (s === lastSec) return; lastSec = s; $('time').textContent = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`; $('time').classList.toggle('hurry', s <= 10); if (s <= 10 && s > 0) sound.tick(); }
let run = '';                                                                        // 이 판의 번호
function start() { sound.on(); demo = false; input.x = input.z = 0; run = `h${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`; reset(played(STAGES.indexOf(stage))); hud(); lastSec = -1; clock(); XP.sum = XP.t = XP.show = 0; XP.last = ''; pops.forEach(e => { e.className = ''; }); view.snap = true; show('play'); say('끌어서 움직여요'); sayT = 2.2; }
const josa = (w, a, b) => w + ((w.charCodeAt(w.length - 1) - 44032) % 28 ? a : b);
function finish() {
  const at = STAGES.indexOf(stage), p = Math.floor(done() * 100), old = me.best[at], best = p > old, nx = STAGES[at + 1]; if (best) me.best[at] = p;
  stick = null; knob.classList.remove('on'); input.x = input.z = 0; sound.end(); show('done');
  store.set('unsent', [...unsent(), { who: me.me, id: run, result: { stage: at, score: G.score, stars: G.stars, eaten: G.eaten, secs: Math.round(TIME - G.time) } }].slice(-20));
  $('place').textContent = ''; flush().then(() => { if (mode === 'done') place(at); }).catch(lost);
  $('where').textContent = stage.name; $('pct').textContent = p; $('sum').textContent = `${won(G.score)}점`; $('head').textContent = p >= 100 ? `${josa(stage.name, '이', '가')} 텅 비었어요` : G.stars === 3 ? '목표를 모두 채웠어요' : '시간이 다 됐어요'; $('stars').innerHTML = [0, 1, 2].map(i => `<i class="${i < G.stars ? 'on' : ''}"></i>`).join(''); $('stars').setAttribute('aria-label', `별 셋 가운데 ${G.stars}개`);
  $('note').textContent = (G.big ? `물건 ${G.eaten}개를 삼켰고, 가장 큰 것은 ${josa(KIND[G.big.k][0], '이에요', '예요')}.` : '이번에는 아무것도 삼키지 않았어요.') + (best && old ? ' 새 기록!' : '');
  $('next').textContent = nx ? `다음 판: ${nx.name}` : '다른 목표로 한 판 더'; $('again').hidden = !nx; if (nx) { fetch(ART('m-' + nx.id, 'json')).then(r => r.json()).then(m => { for (const k in m) new Image().src = ART(k); }).catch(() => { /* 미리 받기일 뿐 */ }); }
}
function place(at) { const i = me.week.stages[at].findIndex(r => r.me); if (i >= 0 && !window.GUEST) $('place').textContent = `이번 주 ${STAGES[at].name} 가족 ${i + 1}위예요`; }      // 손님(game-share.js)에게는 자기 것만 있음
// 이번 주 순위 창. tab은 몇째 판, 4는 합계
let tab = 4; const esc = s => String(s).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`), mmss = s => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
function board() {
  const w = me.week, guest = window.GUEST, rows = tab === 4 ? w.total : w.stages[tab];
  $('sheet').innerHTML = `<h2>${guest ? '이번 주 내 기록' : '이번 주 가족 순위'}</h2><div class="tabs">${[4, 0, 1, 2, 3].filter(v => !guest || v < 4).map(v => `<button type="button" data-tab="${v}" aria-pressed="${v === tab}">${v === 4 ? '합계' : STAGES[v].name}</button>`).join('')}</div>
    ${rows.length ? `<ol>${rows.map((r, i) => `<li class="${r.me ? 'me' : ''}">${guest ? '' : `<b class="num">${i + 1}</b>`}<span>${r.me ? '나' : esc(r.name)}</span><em class="num">${won(r.score)}점</em>${r.pct === undefined ? '' : `<small>${r.pct === 100 ? mmss(r.secs) + '에 다 삼킴' : r.pct + '%'}</small>`}</li>`).join('')}</ol>` : '<p class="empty">이번 주에는 아직 기록이 없어요.</p>'}
    ${w.last && !guest && tab === 4 ? `<p>지난주 1등은 ${esc(w.last.name)}, ${won(w.last.score)}점이에요.</p>` : ''}<button type="button" class="go" data-do="title">닫기</button>`;
}
function home() { demo = true; reset(0); view.snap = true; show('title'); marks(); }
$('stages').innerHTML = STAGES.map((s, i) => `<button type="button" data-stage="${i}"><img src="${ART('i-' + s.icon)}" alt="" width="56" height="56"><b>${s.name}</b><small></small></button>`).join('');
const marks = () => { $('lead').textContent = `${stage.from}, ${josa(stage.name, '을', '를')} 통째로 삼켜요`; document.querySelectorAll('[data-stage]').forEach(b => { const s = STAGES[b.dataset.stage]; b.setAttribute('aria-pressed', s === stage); const p = me.best[b.dataset.stage]; b.lastChild.textContent = p ? `최고 ${p}%` : '새 판'; }); };
let wearing = 0;
async function load(at = STAGES.indexOf(stage), after) {
  const no = ++wearing; opt.stage = at; stage = STAGES[at]; keep(); marks(); $('stage').classList.add('wait');
  try { const w = await build(stage); if (no !== wearing) { toss(w); return; } if (world) { scene.remove(world.g); toss(world); } world = w; items = w.items; scene.add(w.g); } catch (e) { if (no === wearing) { $('stage').classList.remove('wait'); $('err').hidden = false; } console.error(e); return; }
  $('err').hidden = true; dirty = 2; (after || home)(); $('stage').classList.remove('wait'); document.body.classList.add('ready');
}
{ gl.toneMapping = L.tone; gl.toneMappingExposure = L.exp; scene.background = new THREE.Color(L.bg); scene.environmentIntensity = L.env; sun.color.set(L.sun[0]); sun.intensity = L.sun[1]; hemi.color.set(L.hemi[0]); hemi.groundColor.set(L.hemi[1]); hemi.intensity = L.hemi[2];
  pit.material.uniforms.a.value.set(L.wall[0]); pit.material.uniforms.b.value.set(L.wall[1]); rimU.rim.value.set(L.rim); rimU.bar.value.set(L.bar); const c = new THREE.Color(L.glow[0]); uGlow.value.set(c.r, c.g, c.b, L.glow[1]); uSat.value = L.sat; sun.position.set(...L.at); sun.shadow.radius = L.soft; }
let stick = null; const knob = $('knob');
cv.addEventListener('touchstart', e => e.preventDefault(), { passive: false });               // 휙 뗀 뒤 크롬이 다음 단추 누름을 삼키지 않게
cv.addEventListener('webglcontextrestored', () => { dirty = 2; });
cv.addEventListener('pointerdown', e => { if (mode !== 'play') return; sound.on(); stick = { id: e.pointerId, x: e.clientX, y: e.clientY }; try { cv.setPointerCapture(e.pointerId); } catch { /* 이미 떨어진 손가락 */ } knob.style.transform = `translate(${e.clientX}px,${e.clientY}px)`; knob.firstElementChild.style.transform = ''; knob.classList.add('on'); });
cv.addEventListener('pointermove', e => { if (!stick || stick.id !== e.pointerId) return; let dx = e.clientX - stick.x, dy = e.clientY - stick.y; const l = hypot(dx, dy), m = 56; if (l > m) { stick.x += dx * (1 - m / l); stick.y += dy * (1 - m / l); dx *= m / l; dy *= m / l; } knob.style.transform = `translate(${stick.x}px,${stick.y}px)`; knob.firstElementChild.style.transform = `translate(${dx}px,${dy}px)`; const v = min(1, hypot(dx, dy) / 40), a = Math.atan2(dy, dx); input.x = l < 4 ? 0 : cos(a) * v; input.z = l < 4 ? 0 : sin(a) * v; });
const drop = e => { if (stick && stick.id === e.pointerId) { stick = null; input.x = input.z = 0; knob.classList.remove('on'); } }; for (const n of ['pointerup', 'pointercancel', 'lostpointercapture']) cv.addEventListener(n, drop);
const keys = {}; const typed = () => { const x = (keys.ArrowRight || keys.KeyD ? 1 : 0) - (keys.ArrowLeft || keys.KeyA ? 1 : 0), z = (keys.ArrowDown || keys.KeyS ? 1 : 0) - (keys.ArrowUp || keys.KeyW ? 1 : 0), l = hypot(x, z) || 1; input.x = x / l; input.z = z / l; };
addEventListener('keydown', e => { if (e.code === 'Escape' || e.code === 'KeyP') { if (mode === 'play') show('pause'); else if (mode === 'pause') show('play'); return; } if (mode !== 'play' || !/^(Arrow|Key[WASD]$)/.test(e.code)) return; e.preventDefault(); keys[e.code] = 1; typed(); });
addEventListener('keyup', e => { if (keys[e.code]) { delete keys[e.code]; if (mode === 'play') typed(); } }); addEventListener('blur', () => { for (const k in keys) delete keys[k]; stick = null; input.x = input.z = 0; knob.classList.remove('on'); }); 
let away = false, lock = null;
function awake(on) {                                                                   // 하는 동안 화면이 꺼지지 않게
  if (!navigator.wakeLock || on === !!lock) return;
  if (on) lock = navigator.wakeLock.request('screen').catch(() => null); else { lock.then(l => l && l.release()).catch(() => { /* 이미 풀림 */ }); lock = null; }
}
function leave() { away = true; if (mode === 'play') show('pause'); sound.sleep(); }
function wakeUp() { if (document.hidden) return; if (away) { away = false; last = 0; } if (mode !== 'play' && performance.now() - seenAt > 60000) connect(); }      // 다른 기기에서 한 것을 맞춤
document.addEventListener('visibilitychange', () => { if (document.hidden) leave(); else wakeUp(); }); addEventListener('pagehide', leave);
for (const n of ['focus', 'pageshow', 'online']) addEventListener(n, wakeUp); addEventListener('pointerdown', () => { if (away) wakeUp(); }, true);
if (window.LedgerApp) root.classList.add('in-app');
window.appTabHidden = leave; window.appGesture = () => '';
window.ledgerBack = () => { if (mode === 'play') show('pause'); else if (mode === 'pause') $('back').onclick(); else if (mode === 'board') show('title'); else if (mode === 'done') home(); else return false; return true; };
const topBar = $('site-top'), fitTop = () => $('stage').style.setProperty('--bar', `${topBar.offsetHeight}px`); new ResizeObserver(fitTop).observe(topBar); fitTop();      // 브라우저에서는 위쪽 바 아래부터

const muted = () => { $('mute').textContent = opt.mute ? '소리 켜기' : '소리 끄기'; $('ear').setAttribute('aria-pressed', opt.mute); $('ear').setAttribute('aria-label', opt.mute ? '소리 켜기' : '소리 끄기'); }; $('mute').onclick = $('ear').onclick = () => { opt.mute = !opt.mute; keep(); muted(); }; muted();
$('go').onclick = $('again').onclick = start; $('hold').onclick = () => show('pause'); $('back').onclick = () => { sound.on(); show('play'); }; $('quit').onclick = $('quit2').onclick = home;
$('rank').onclick = () => { tab = window.GUEST ? STAGES.indexOf(stage) : 4; board(); show('board'); connect(); };
$('sheet').onclick = e => { const b = e.target.closest('button'); if (!b) return; if (b.dataset.do) show('title'); else { tab = +b.dataset.tab; board(); } };
document.querySelectorAll('[data-stage]').forEach(b => { b.onclick = () => { if (+b.dataset.stage !== STAGES.indexOf(stage) || !world) load(+b.dataset.stage); }; }); $('next').onclick = () => { const at = STAGES.indexOf(stage) + 1; sound.on(); if (at < STAGES.length) load(at, start); else start(); };

// ───────── 그리기 ─────────
const view = { x: 0, z: 2.7, s: 1, snap: true }, fps = { v: 60, slow: 0 };
function look(dt) {
  const R = G.R, title = mode === 'title' || mode === 'board', span = (R * 7.2 + .34 + max(0, R - .6) * 1.6) * (title ? 1.25 : 1), k = view.snap ? 1 : ease(4, dt); view.snap = false; view.s += (span - view.s) * k; const half = view.s / 2 * max(1, W / H / .62), lx = max(0, RX + .25 - half), tx = clamp(G.x, -lx - (RX - lx) * .1, lx + (RX - lx) * .1), tz = clamp(G.z, -RZ + min(RZ * .8, view.s * .45), RZ - min(RZ * .8, view.s * .5)); view.x += (tx - view.x) * (k === 1 ? 1 : ease(9, dt)); view.z += (tz - view.z) * (k === 1 ? 1 : ease(9, dt));
  const t = Math.tan(FOV * PI / 360), dist = view.s / (2 * t * min(cam.aspect, .62)), pitch = 1.02; const shift = title ? dist * .10 : 0; cam.position.set(view.x, sin(pitch) * dist, view.z + cos(pitch) * dist + shift); cam.lookAt(view.x, 0, view.z + shift); cam.near = dist * .08; cam.far = dist * 2 + 16; cam.updateProjectionMatrix();
  uHole.value.set(G.x, G.z, R); uDeep.value = R * 1.9; const y = lift(G.x, G.z); pit.scale.setScalar(R); lid.scale.setScalar(R); pit.position.set(G.x, 0, G.z); lid.position.copy(pit.position); for (const o of [rim1, rim2]) { o.scale.setScalar(R); o.position.set(G.x, y + .0015, G.z); } rimU.at.value += (bar() - rimU.at.value) * ease(10, dt);
}
let last = 0, shadowT = 0;
function frame(now) {
  requestAnimationFrame(frame); const raw = min(.25, (now - last) / 1000 || 0), dt = min(.05, raw); last = now; if (!world || document.hidden || away) return;
  if (raw > 0 && mode === 'play') { fps.v += (1 / raw - fps.v) * .03; if (fps.v < 40 && dpr > 1) { fps.slow += raw; if (fps.slow > 2.5) { fps.slow = 0; dpr = max(1, dpr - .35); resize(); } } else fps.slow = 0; }
  if (mode === 'title' || mode === 'board') { steer(dt); step(dt); if (done() > .9 || G.lv > 8) reset(0); } else if (mode === 'play') { step(dt); clock(); } bits(dt);
  if (sayT > 0 && (sayT -= dt) <= 0) $('say').className = 'off'; hintT -= dt; look(dt); if (mode === 'play') xp(dt); shadowT -= dt; if (dirty && shadowT <= 0) { gl.shadowMap.needsUpdate = true; dirty--; shadowT = .12; } gl.render(scene, cam);
}
new ResizeObserver(resize).observe($('stage')); resize(); requestAnimationFrame(frame); $('retry').onclick = () => load();
load(); connect();

// 시험(tests/)에서 씀
window.hole = { gl, bot, input, load, start, show, finish, home, connect, STAGES, KIND, SIZES, get S() { return { mode, G, items, goals, me, stage: STAGES.indexOf(stage), fps: fps.v, total: world?.total }; },
  sim(n = 0, wait = .3, miss = .1) {                                                    // 저절로 노는 손으로 한 판: 커진 때, 목표를 채운 때, 비운 %
    const was = [demo, mode]; demo = true; reset(n); bot.wait = wait; bot.miss = miss; const at = {};
    for (let t = 0; t < TIME; t += 1 / 60) { G.time = TIME - t; steer(1 / 60); step(1 / 60); for (const g of goals) { const c = items.filter(i => i.k === g.k && i.st === GONE).length; g.got = min(c, g.c); if (c >= g.c) at[g.k] ??= Math.round(t); } }
    const r = { levels: G.log, goals: at, pct: Math.floor(done() * 100), left: items.filter(i => i.st !== GONE && !i.guard).length }; [demo, mode] = was; return r;
  },
  at(x, z, lv) { G.x = x; G.z = z; G.vx = G.vz = 0; G.lv = lv; G.R = SIZES[lv]; next(); view.snap = true; }, play(sec) { for (let t = 0; t < sec; t += 1 / 60) { steer(1 / 60); step(1 / 60); } view.snap = true; hud(); clock(); }, xpTick: xp, pop };
