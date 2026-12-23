// 시안 '거실 그랑프리': 장난감 자동차로 우리 집 거실을 세 바퀴. 가구는 3D 인테리어 것을 그대로 씀 (lib/, interior/)
// 단위 m, 바닥 y = 0. 차의 앞쪽은 (sin h, cos h)
import * as THREE from './three.module.min.js';
import { B, M, rb, bx, cyl, wood } from './lib/interior-furniture.js';
import * as ART from './lib/interior-art.js';
import { RoomEnvironment } from './lib/RoomEnvironment.js';

const $ = id => document.getElementById(id), { sin, cos, min, max, abs, PI, hypot, exp, sign } = Math, TAU = PI * 2;
const clamp = (v, a, b) => v < a ? a : v > b ? b : v, lerp = (a, b, t) => a + (b - a) * t, ease = (r, dt) => 1 - exp(-r * dt);
const wrap = a => a - TAU * Math.round(a / TAU), V3 = (x, y, z) => new THREE.Vector3(x, y, z);
function rng(s) { return () => ((s = Math.imul(s ^ s >>> 15, 1 | s) + 0x6D2B79F5 | 0, s ^ s >>> 14) >>> 0) / 4294967296; }

// ───────── 고르는 것 ─────────
const LOOKS = {
  day: { name: '낮 거실', sun: ['#fff1d6', 3.4], hemi: ['#ffffff', '#a98c6c', .95], env: .42, exp: 1.02, bg: '#d9e8f2', tape: ['#f2452e', '#ffffff', '#1f7fd1'], glow: 0, lamp: 0, tone: THREE.ACESFilmicToneMapping },
  night: { name: '밤 거실', sun: ['#8fb0ff', .55], hemi: ['#7388c4', '#2c2230', .32], env: .09, exp: 1.18, bg: '#0a1024', tape: ['#ff5a3c', '#fff3d0', '#38c6ff'], glow: .75, lamp: 1, tone: THREE.ACESFilmicToneMapping },
  toy: { name: '장난감 나라', sun: ['#fff6e6', 2.5], hemi: ['#ffffff', '#ffd9c2', 1.5], env: .3, exp: 1.0, bg: '#bfe6f5', tape: ['#ff7a59', '#ffffff', '#43b7c9'], glow: .12, lamp: 0, tone: THREE.NeutralToneMapping },
};
const CARS = {
  red: { name: '빨간 로드스터', note: '가장 빠르지만 잘 미끄러져요', top: 2.62, acc: 2.1, turn: 3.05, grip: 7.4 },
  blue: { name: '파란 랠리카', note: '굽은 길이 편해요', top: 2.5, acc: 2.4, turn: 3.45, grip: 9.0 },
  yellow: { name: '노란 승합차', note: '묵직해서 부딪혀도 덜 느려져요', top: 2.52, acc: 2.0, turn: 3.15, grip: 8.4, heavy: 1 },
  green: { name: '초록 트럭', note: '출발과 다시 속도 내기가 빨라요', top: 2.46, acc: 3.0, turn: 3.2, grip: 8.6 },
};
const SAVE = 'car-mock-1'; let me = { look: 'day', car: 'red', best: null, lap: null, ghost: null, mute: false };
try { me = { ...me, ...JSON.parse(localStorage.getItem(SAVE) || '{}') }; } catch { /* 저장이 막힌 곳에서는 그때그때만 */ }
if (!LOOKS[me.look]) me.look = 'day'; if (!CARS[me.car]) me.car = 'red';
const keep = () => { try { localStorage.setItem(SAVE, JSON.stringify(me)); } catch { /* 위와 같음 */ } };

// ───────── 길 ─────────
const RX = 4.5, RZ = 3.2, HW = .25, LAPS = 3, LEN = .17;
const path = new THREE.CatmullRomCurve3([[-2.9, -2.15], [-1.2, -2.18], [.4, -2.12], [1.5, -1.72], [2.6, -1.58], [3.45, -1.35], [3.82, -.55], [3.72, .7], [3.35, 1.75], [2.45, 2.32], [1.3, 2.3], [.1, 2.0], [-1.0, 1.66], [-2.2, 1.62], [-3.15, 1.6], [-3.72, 1.42], [-3.93, 1.06], [-3.7, .7], [-3.15, .54], [-2.3, .56], [-1.2, .6], [-.3, .38], [.16, -.2], [-.12, -.82], [-1.0, -1.02], [-2.2, -.88], [-3.25, -.98], [-3.86, -1.5], [-3.58, -2.02]].map(([x, z]) => V3(x, 0, z)), true, 'centripetal');
const LONG = path.getLength(), N = 640, way = path.getSpacedPoints(N).slice(0, N).map(p => ({ x: p.x, z: p.z }));
way.forEach((p, i) => { const a = way[(i + N - 2) % N], b = way[(i + 2) % N], d = hypot(b.x - a.x, b.z - a.z); p.tx = (b.x - a.x) / d; p.tz = (b.z - a.z) / d; p.h = Math.atan2(p.tx, p.tz); });
way.forEach((p, i) => { let c = 0; for (let k = -10; k < 10; k++) c += wrap(way[(i + k + 1 + N) % N].h - way[(i + k + N) % N].h); p.c = c / (20 * LONG / N); });      // 굽은 정도 (1/m)
const at = s => way[((Math.round(s) % N) + N) % N], START = 74, seg = LONG / N;
const near = (x, z, from = 0, span = N) => { let b = 0, bd = 1e9; for (let k = -span; k <= span; k++) { const i = (from + k + N * 4) % N, p = way[i], d = (p.x - x) ** 2 + (p.z - z) ** 2; if (d < bd) { bd = d; b = k; } } return [b, Math.sqrt(bd)]; };
const spot = (x, z) => (near(x, z, 0, N / 2)[0] + N) % N;

// 솟은 곳: 그림책 점프대, 러그. [자리 번호, 길이, 높이]
const ramps = [[spot(2.3, 2.34), .62, .125], [spot(-2.6, -.9), .5, .075]].map(([i, len, h]) => { const p = way[i]; return { i, x: p.x, z: p.z, h: p.h, len, w: HW * 2.1, up: h }; });
const RUG = { x: -2.0, z: .62, w: 2.7, d: 1.75, y: .012 };
function floorY(x, z) {
  let y = min(1, max(0, min(RUG.w / 2 - abs(x - RUG.x), RUG.d / 2 - abs(z - RUG.z)) / .02)) * RUG.y;
  for (const r of ramps) { const dx = x - r.x, dz = z - r.z, f = dx * sin(r.h) + dz * cos(r.h), s = dx * cos(r.h) - dz * sin(r.h); if (abs(s) < r.w / 2 && f > -r.len / 2 && f < r.len / 2) y = max(y, r.up * (f / r.len + .5)); }
  return y;
}
const pads = [spot(-.2, -2.16), spot(3.8, -.2), spot(-1.6, .59), spot(-1.4, -.97)];

// ───────── 거실 ─────────
// 부딪히는 것: 둥근 것 [x, z, 반지름, 높이], 네모난 것 [x, z, 폭, 깊이, 각도, 높이]
const round = [], square = [];
const FURN = [
  ['sofa', -2.2, 2.62, 2.1, .9, .8, PI, '#c9c0b2', '#ff9d86'], ['coffee', -2.0, .6, 1.25, .62, .40, 0, '#b98d5e', '#ffd166'], ['tvstand', -2.2, -2.96, 2.0, .4, .42, 0, '#a77b50', '#7cc6b8'], ['tv', -2.2, -3.0, 1.35, .22, .8, 0, '#17191d', '#3f5b8c', .42],
  ['plant', -4.1, -2.75, .5, .5, 1.2, .4, '#f1eee8', '#8ecf7d'], ['lamp', -4.05, 2.72, .42, .42, 1.55, 0, '#f3e6cf', '#ffe08a'], ['table', 2.6, -1.56, 1.6, .9, .74, 0, '#b98d5e', '#ffd166'],
  ['chair', 2.15, -2.42, .46, .5, .85, 0, '#c4cbd0', '#8fb8ff'], ['chair', 3.05, -2.42, .46, .5, .85, 0, '#c4cbd0', '#8fb8ff'], ['chair', 2.1, -.72, .46, .5, .85, PI - .12, '#c4cbd0', '#8fb8ff'], ['chair', 3.02, -.62, .46, .5, .85, PI + .5, '#c4cbd0', '#8fb8ff'],
  ['shelf', 4.33, 1.35, 1.7, .3, 1.7, -PI / 2, '#b48a5c', '#ff9fb2'], ['dresser', .3, 2.93, 1.0, .45, .8, PI, '#e9e4da', '#b9a4ee'],
];
for (const [k, x, z, w, d, h, a] of FURN) {
  const leg = (dx, dz, r, hh = h) => round.push([x + dx * cos(a) + dz * sin(a), z - dx * sin(a) + dz * cos(a), r, hh]);
  if (k === 'table' || k === 'coffee') for (const i of [-1, 1]) for (const j of [-1, 1]) leg(i * (w / 2 - .07), j * (d / 2 - .07), .028);
  else if (k === 'chair') for (const i of [-1, 1]) for (const j of [-1, 1]) leg(i * .19, j * .2, .024);
  else if (k === 'lamp') leg(0, 0, .15, .06), leg(0, 0, .02); else if (k === 'plant') leg(0, 0, .17); else if (k !== 'tv') square.push([x, z, w, d, a, h]);
}
const CAT = { x: -.74, z: -.2, r: .25 }; round.push([CAT.x, CAT.z, CAT.r * .82, .3]); const TEDDY = { x: 3.95, z: 2.72 }; round.push([TEDDY.x, TEDDY.z, .17, .5]);
const VAC = { x: 3.76, z: .55, r: .165, a: 0 }, vacHit = [VAC.x, VAC.z, VAC.r, .09]; round.push(vacHit);

const cv = $('cv'), gl = new THREE.WebGLRenderer({ canvas: cv, antialias: true, powerPreference: 'high-performance' });
gl.toneMapping = THREE.ACESFilmicToneMapping; gl.shadowMap.enabled = true; gl.shadowMap.type = THREE.PCFSoftShadowMap; gl.shadowMap.autoUpdate = false; ART.init(gl);
const scene = new THREE.Scene(), cam = new THREE.PerspectiveCamera(66, 1, .02, 30);
{ const p = new THREE.PMREMGenerator(gl); scene.environment = p.fromScene(new RoomEnvironment(), .04).texture; p.dispose(); }
const hemi = new THREE.HemisphereLight(), sun = new THREE.DirectionalLight(), headlight = new THREE.SpotLight('#fff0cc', 0, 2.6, .55, .7, 1.4), tvGlow = new THREE.PointLight('#7fb2ff', 0, 3.2, 1.5), warm = new THREE.PointLight('#ffbe78', 0, 5, 1.3);
sun.position.set(-1.7, 4.2, 6.2); sun.castShadow = true; sun.shadow.mapSize.set(2048, 2048); Object.assign(sun.shadow.camera, { left: -5.6, right: 5.6, top: 5, bottom: -5, near: .5, far: 16 }); sun.shadow.bias = -.0006; sun.shadow.normalBias = .012; sun.shadow.radius = 3;
tvGlow.position.set(-2.2, .8, -2.5); warm.position.set(2.6, 1.5, -1.5); scene.add(hemi, sun, sun.target, headlight, headlight.target, tvGlow, warm);
let dpr = min(devicePixelRatio || 1, 2), W = 1, H = 1, fov = 66;
function resize() { const b = $('stage').getBoundingClientRect(); W = max(1, b.width); H = max(1, b.height); gl.setPixelRatio(dpr); gl.setSize(W, H, false); cam.aspect = W / H; cam.updateProjectionMatrix(); drawMap(); }

// AI 모델과 그림 받기
const bytes = s => Uint8Array.from(atob(s), c => c.charCodeAt(0)), tl = new THREE.TextureLoader();
const pic = async (f, color = true) => { const t = await tl.loadAsync('./' + f); if (color) t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; return t; };
function geometry(d) {
  const g = new THREE.BufferGeometry(), at = (k, T, w) => new THREE.BufferAttribute(new T(bytes(d[k]).buffer), w, true);
  g.setAttribute('position', at('p', Int16Array, 3)); g.setAttribute('normal', at('n', Int8Array, 3)); g.setAttribute('uv', at('u', Uint16Array, 2)); g.setIndex(new THREE.BufferAttribute(new Uint16Array(bytes(d.i).buffer), 1));
  g.scale(32767 / 32000, 32767 / 32000, 32767 / 32000); g.userData = d; return g;
}
const kits = {};
const kit = s => kits[s] ||= (async () => {
  const m = await fetch(`./m_${s}.json`).then(r => { if (!r.ok) throw Error(r.status); return r.json(); }), k = { g: {}, map: {} };
  await Promise.all([...Object.keys(m).map(async n => { k.g[n] = geometry(m[n]); const t = await pic(`${s}/${n}.webp`); t.flipY = false; t.needsUpdate = true; k.map[n] = t; }), pic(`${s}/wheel.webp`).then(t => { k.wheel = t; })]); return k;
})().catch(e => { delete kits[s]; throw e; });
let shared = null;
const common = () => shared ||= Promise.all([Promise.all([pic('cover_0.webp'), pic('cover_1.webp')]), pic('blocks.webp'), pic('vac.webp'), new Promise(done => { const left = new Set(['sofa', 'chair', 'plant']); ART.whenReady(n => { left.delete(n); if (!left.size) done(); }); for (const n of left) ART.load(n); })]).catch(e => { shared = null; throw e; });

const shadowTex = (() => { const c = document.createElement('canvas'); c.width = c.height = 64; const x = c.getContext('2d'), g = x.createRadialGradient(32, 32, 4, 32, 32, 32); g.addColorStop(0, 'rgba(0,0,0,.72)'); g.addColorStop(.55, 'rgba(0,0,0,.42)'); g.addColorStop(1, 'rgba(0,0,0,0)'); x.fillStyle = g; x.fillRect(0, 0, 64, 64); return new THREE.CanvasTexture(c); })();
const blobMat = new THREE.MeshBasicMaterial({ map: shadowTex, transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -4, polygonOffsetUnits: -4 });
const blob = (w, d) => { const m = new THREE.Mesh(new THREE.PlaneGeometry(w, d).rotateX(-PI / 2), blobMat); m.renderOrder = 3; return m; };

function ribbon(off, w, y, paint, from = 0, to = N) {                                 // 길을 따라 붙인 테이프
  const p = [], c = [], idx = [], col = new THREE.Color(), edge = (i, s) => { const q = way[i % N], o = off + s * w / 2, x = q.x + q.tz * o, z = q.z - q.tx * o; return [x, floorY(x, z) + y, z]; };
  for (let i = from; i < to; i++) { const n = (i - from) * 4; p.push(...edge(i, -1), ...edge(i, 1), ...edge(i + 1, -1), ...edge(i + 1, 1)); col.set(paint(i % N)); for (let k = 0; k < 4; k++) c.push(col.r, col.g, col.b); idx.push(n, n + 1, n + 2, n + 1, n + 3, n + 2); }   // 칸마다 한 색 (경계가 또렷하게)
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(c, 3)); g.setIndex(idx); g.computeVertexNormals(); return g;
}
let room = null;
async function build(look) {
  const L = LOOKS[look], toy = look === 'toy', [k, [covers, blocks, vac]] = await Promise.all([kit(toy ? 's' : 'r'), common()]), g = new THREE.Group(), fixed = new THREE.Group(); g.add(fixed);
  const plain = (c, r = .62) => new THREE.MeshStandardMaterial({ color: c, roughness: r });
  // 바닥 · 벽 · 창
  const mat = () => { const c = document.createElement('canvas'); c.width = c.height = 256; const x = c.getContext('2d'); for (let i = 0; i < 4; i++) { x.fillStyle = ['#ffe2b0', '#ffd0a0', '#ffd0a0', '#ffe2b0'][i]; x.fillRect(i % 2 * 128, (i >> 1) * 128, 128, 128); x.strokeStyle = 'rgba(190,120,70,.35)'; x.lineWidth = 2; x.strokeRect(i % 2 * 128, (i >> 1) * 128, 128, 128); } const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = 8; t.repeat.setScalar(1.9); return new THREE.MeshStandardMaterial({ map: t, roughness: .72 }); };   // 장난감 나라: 놀이 매트
  const floor = toy ? mat() : ART.skin('floor_oak', '#ffffff', .46); if (!toy) { floor.map = floor.map.clone(); floor.normalMap = floor.normalMap.clone(); }
  const fg = new THREE.PlaneGeometry(RX * 2, RZ * 2).rotateX(-PI / 2); { const u = fg.attributes.uv; for (let i = 0; i < u.count; i++) u.setXY(i, u.getX(i) * RX * 2 / 1.7, u.getY(i) * RZ * 2 / 1.7); } const fm = new THREE.Mesh(fg, floor); if (!toy) { floor.map = ART.tex('floor_oak'); floor.normalMap = ART.tex('floor_oak_n', false); } fixed.add(fm);
  const wall = toy ? plain('#9fe0f2', .9) : ART.skin('wall', '#f1ece2', .95), base = toy ? plain('#ffffff') : M('#f4f1ea', .5), HH = 2.4;
  const slab = (w, h, d, x, y, z, m = wall) => bx(fixed, w, h, d, m, x, y, z);
  slab(RX * 2 + .2, HH, .1, 0, HH / 2, -RZ - .05); slab(.1, HH, RZ * 2, -RX - .05, HH / 2, 0); slab(.1, HH, RZ * 2, RX + .05, HH / 2, 0); slab(RX * 2 + .2, .08, RZ * 2 + .2, 0, HH + .04, 0, toy ? plain('#ffffff', .9) : M('#f6f3ec', .95));
  const holes = [[-3.4, -1.0], [.9, 3.3]], y0 = .5, y1 = 2.05; let x = -RX - .1; for (const [a, b] of [...holes, [RX + .1, 0]]) { slab(a - x, HH, .1, (a + x) / 2, HH / 2, RZ + .05); if (b) { slab(b - a, y0, .1, (a + b) / 2, y0 / 2, RZ + .05); slab(b - a, HH - y1, .1, (a + b) / 2, (HH + y1) / 2, RZ + .05); for (const fx of [a, (a + b) / 2, b]) rb(fixed, .05, y1 - y0, .07, base, fx, (y0 + y1) / 2, RZ + .05, .008); for (const fy of [y0, y1]) rb(fixed, b - a, .05, .1, base, (a + b) / 2, fy, RZ + .04, .008); } x = b; }
  for (const [w, d, px, pz] of [[RX * 2, .014, 0, -RZ + .007], [RX * 2, .014, 0, RZ - .007], [.014, RZ * 2, -RX + .007, 0], [.014, RZ * 2, RX - .007, 0]]) slab(w, .075, d, px, .0375, pz, base);
  const out = new THREE.Mesh(new THREE.CylinderGeometry(14, 14, 11, 32, 1, true), new THREE.MeshBasicMaterial({ map: toy ? null : ART.tex('pano_s'), color: toy ? '#dff4ff' : look === 'night' ? '#1d2c55' : '#ffffff', side: THREE.BackSide, toneMapped: false })); out.position.y = 1.4; out.userData.noShadow = true; g.add(out);
  // 가구
  for (const [n, fx, fz, w, d, h, a, c1, c2, y = 0] of FURN) {
    const f = new THREE.Group(), c = new THREE.Color(toy ? c2 : c1); B[n](f, w, d, h, c, 7, {}); f.position.set(fx, y, fz); f.rotation.y = a; const drop = []; f.traverse(o => { if (o.isLight) drop.push(o); }); drop.forEach(o => o.removeFromParent());
    if (toy && n !== 'tv') f.traverse(o => { if (o.isMesh) { const p = n === 'plant', q = o.material; o.material = p ? Object.assign(q.clone(), { roughness: .6 }) : plain(q.emissiveIntensity > 1 ? '#fff3c4' : n === 'shelf' && q.map && q.map !== ART.tex('wood') ? '#ffffff' : c, .6); if (!p && n === 'shelf' && q.map && q.map !== ART.tex('wood')) o.material.map = q.map; if (o.geometry.attributes.color && q.vertexColors) o.material.vertexColors = true; } });
    fixed.add(f);
  }
  { const m = toy ? plain('#ff9fb2', .95) : ART.skin('rug', '#ffffff', 1); if (!toy) m.normalScale.setScalar(.8); const r = new THREE.Mesh(new THREE.BoxGeometry(RUG.w, RUG.y, RUG.d), m); r.position.set(RUG.x, RUG.y / 2, RUG.z); fixed.add(r); }
  // 점프대: 그림책을 비스듬히 괸 것
  const cover = i => new THREE.MeshStandardMaterial({ map: covers[i], roughness: .45 }), paper = plain('#f4ecd8', .9);
  ramps.forEach((r, n) => {
    const f = new THREE.Group(), tilt = Math.atan2(r.up, r.len), T = .014; f.position.set(r.x, 0, r.z); f.rotation.y = r.h; const L2 = hypot(r.up, r.len);
    const book = new THREE.Mesh(new THREE.BoxGeometry(r.w, T, L2), [paper, paper, cover(n), plain('#2f6fb3'), paper, paper]); book.position.set(0, r.up / 2 - T / 2, 0); book.rotation.x = -tilt; f.add(book);
    let y = 0; for (let i = 0; y < r.up - .03; i++) { const t = min(.032, r.up - T * 1.4 - y); if (t < .008) break; rb(f, r.w * .86, t - .001, .16, plain(['#e8573f', '#2aa39a', '#f2b632', '#5f6fd0'][(i + n) % 4], .5), 0, y + t / 2, r.len / 2 - .09, .003); y += t; } fixed.add(f);
  });
  // 고양이 · 곰 인형
  const put = (n, s, px, pz, a, y = 0) => { const m = new THREE.Mesh(k.g[n], new THREE.MeshStandardMaterial({ map: k.map[n], roughness: .85 })); m.scale.setScalar(s); m.position.set(px, y, pz); m.rotation.y = a; return m; };
  const bed = new THREE.Mesh(new THREE.CylinderGeometry(.27, .29, .05, 40), toy ? plain('#8fb8ff') : ART.skin('cloth', '#6f8fa8', .95)); bed.position.set(CAT.x, .025, CAT.z); fixed.add(bed); const cat = put('cat', .44, CAT.x, CAT.z, -.75, .035); fixed.add(cat, put('teddy', .5, TEDDY.x, TEDDY.z, -2.5));
  fixed.traverse(o => { if (o.isMesh) { o.receiveShadow = true; o.castShadow = !o.userData.noShadow && o !== fm; } }); ART.pack(fixed);
  // 테이프로 붙인 길
  const tm = (o = {}) => { const m = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: .7, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2, side: THREE.DoubleSide, ...o }); if (L.glow) { m.emissive.set('#ffffff'); m.emissiveIntensity = L.glow; m.onBeforeCompile = s => { s.fragmentShader = s.fragmentShader.replace('#include <emissivemap_fragment>', 'totalEmissiveRadiance*=vColor.rgb;'); }; m.customProgramCacheKey = () => 'tape'; } return m; };
  const edge = i => abs(way[i].c) > .55 ? L.tape[Math.floor(i / 5) % 2] : L.tape[2], tape = tm();
  for (const s of [-1, 1]) { const m = new THREE.Mesh(ribbon(s * HW, .026, .0016, edge), tape); m.receiveShadow = true; m.renderOrder = 1; g.add(m); }
  { const m = new THREE.Mesh(ribbon(0, HW * 2 - .026, .0008, () => look === 'night' ? '#2a3a66' : '#ffffff'), new THREE.MeshStandardMaterial({ vertexColors: true, transparent: true, opacity: toy ? .5 : look === 'night' ? .30 : .16, roughness: .8, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -1 })); m.receiveShadow = true; g.add(m); }
  { const p = way[START], c = new THREE.Group(), a = new THREE.PlaneGeometry(HW * 2 / 10, .05).rotateX(-PI / 2), white = tm({ vertexColors: false, color: '#ffffff' }), black = tm({ vertexColors: false, color: '#14181f' }); if (L.glow) { white.onBeforeCompile = () => { }; white.emissiveIntensity = L.glow * .6; black.emissiveIntensity = 0; black.onBeforeCompile = () => { }; white.customProgramCacheKey = black.customProgramCacheKey = () => 'start'; } for (let i = 0; i < 10; i++) for (let j = 0; j < 3; j++) { const m = new THREE.Mesh(a, (i + j) % 2 ? white : black); m.position.set((i - 4.5) * HW / 5, .0022, (j - 1) * .05); c.add(m); } c.position.set(p.x, 0, p.z); c.rotation.y = p.h; g.add(c); }
  // 출발 문: 연필 두 자루와 깃발 줄
  { const p = way[START], f = new THREE.Group(); f.position.set(p.x, 0, p.z); f.rotation.y = p.h; for (const s of [-1, 1]) { const x2 = s * (HW + .07); cyl(f, .012, .012, .34, plain('#f2b632', .5), x2, .17, 0, 6); cyl(f, .001, .012, .04, plain('#ecd3a8', .8), x2, .36, 0, 6); cyl(f, .0125, .0125, .02, plain('#e87a8b', .7), x2, .01, 0, 12); rb(f, .06, .03, .06, plain('#4a90d9', .7), x2, .015, 0, .006); } const F = ['#f2452e', '#ffd23f', '#2f9fd6', '#3fb67a']; for (let i = 0; i < 9; i++) { const t = (i + .5) / 9 * 2 - 1, m = new THREE.Mesh(new THREE.CircleGeometry(.036, 3).rotateZ(-PI / 2), new THREE.MeshStandardMaterial({ color: F[i % 4], roughness: .8, side: THREE.DoubleSide, emissive: F[i % 4], emissiveIntensity: L.glow * .5 })); m.position.set(t * (HW + .05), .30 - (1 - t * t) * .035, 0); f.add(m); } g.add(f); }
  // 가속 발판
  const padMat = new THREE.MeshStandardMaterial({ color: '#ff8a1f', emissive: '#ff6a00', emissiveIntensity: .5 + L.glow, roughness: .5, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: -3, polygonOffsetUnits: -3 }), chev = new THREE.Shape(); chev.moveTo(-.09, -.03); chev.lineTo(0, .045); chev.lineTo(.09, -.03); chev.lineTo(.09, .005); chev.lineTo(0, .08); chev.lineTo(-.09, .005); const cg = new THREE.ShapeGeometry(chev).rotateX(PI / 2);
  for (const i of pads) for (let j = 0; j < 3; j++) { const p = at(i + j * 2.6), m = new THREE.Mesh(cg, padMat); m.position.set(p.x, floorY(p.x, p.z) + .0026, p.z); m.rotation.y = p.h; g.add(m); }
  // 로봇청소기
  const v = new THREE.Group(), body = plain(toy ? '#ffffff' : '#eceef0', .35); cyl(v, .165, .165, .062, body, 0, .045, 0, 48); cyl(v, .158, .165, .008, body, 0, .08, 0, 48); { const t = new THREE.Mesh(new THREE.CircleGeometry(.158, 48).rotateX(-PI / 2), new THREE.MeshStandardMaterial({ map: vac, roughness: .35 })); t.position.y = .0845; v.add(t); cyl(v, .04, .042, .022, plain('#20242a', .4), 0, .094, 0, 28); } v.add(blob(.46, .46)); g.add(v);
  // 건드리면 날아가는 것
  const bg = new THREE.BoxGeometry(1, 1, 1), bu = bg.attributes.uv; for (let i = 0; i < bu.count; i++) bu.setXY(i, (bu.getX(i) + [0, 1, 2, 0, 1, 2][i >> 2]) / 3, (bu.getY(i) + (i >> 2) % 2) / 2); const bm = new THREE.MeshStandardMaterial({ map: blocks, roughness: .6 });
  const crayon = new THREE.Group(); const toys = things.map(t => { let m; if (t.k === 'block') { m = new THREE.Mesh(bg, bm); m.scale.setScalar(t.s); } else if (t.k === 'duck' || t.k === 'mug') { m = new THREE.Group(); const q = put(t.k, t.s, 0, 0, 0); q.geometry.computeBoundingBox(); q.position.y = -q.geometry.boundingBox.max.y * t.s / 2; m.add(q); } else { m = new THREE.Mesh(new THREE.BoxGeometry(t.w, t.s, .016), plain(t.c, .5)); } const o = new THREE.Group(); o.add(m); o.userData.b = blob(max(t.s, t.w || 0) * 1.7, max(t.s, t.w || 0) * 1.7); g.add(o, o.userData.b); return o; });
  return { g, fixed, vac: v, cat, toys, k, look, toyLook: toy };
}
// 차 한 대: AI 몸통 + 도는 바퀴
function makeCar(k, name, ghost = 0) {
  const o = new THREE.Group(), body = new THREE.Group(), d = k.g[name].userData, sz = d.size, w = d.wheel || { f: .30, b: -.29, x: .86, r: .145 }, S = LEN, r = w.r * S;
  const mat = new THREE.MeshPhysicalMaterial({ map: k.map[name], roughness: .32, metalness: .05, clearcoat: ghost ? 0 : .8, clearcoatRoughness: .12, envMapIntensity: 1.6, transparent: !!ghost, opacity: ghost || 1, depthWrite: !ghost || ghost > .5 });
  const shell = new THREE.Mesh(k.g[name], mat); shell.scale.setScalar(S); shell.position.y = r * (w.up ?? .62); body.add(shell); o.add(body); o.userData = { body, wheels: [], blob: blob(S * .95, S * 1.45), mat };
  const face = new THREE.MeshStandardMaterial({ map: k.wheel, color: '#c6cbd2', roughness: .4, transparent: !!ghost, opacity: ghost || 1 }), rubber = new THREE.MeshStandardMaterial({ color: '#1b1c1f', roughness: .85, transparent: !!ghost, opacity: ghost || 1 }), wg = new THREE.CylinderGeometry(r, r, S * .13, 24).rotateZ(PI / 2);
  for (const [zz, fr] of [[w.f, 1], [w.b, 0]]) for (const s of [-1, 1]) { const h = new THREE.Group(), q = new THREE.Mesh(wg, [rubber, face, face]); h.position.set(s * (sz[0] * w.x * .5 * S), r, zz * S); h.add(q); body.add(h); o.userData.wheels.push([h, q, fr]); }
  o.add(o.userData.blob); return o;
}

// ───────── 건드리면 날아가는 것들의 자리 ─────────
const things = []; {
  const r = rng(42), side = (i, off) => { const p = at(i); return [p.x + p.tz * off, p.z - p.tx * off, p.h]; };
  const pyramid = (x, z, a, s) => { for (const [i, y] of [[-1, 0], [0, 0], [1, 0], [-.5, 1], [.5, 1], [0, 2]]) things.push({ k: 'block', s, x: x + cos(a) * i * s * 1.12, z: z - sin(a) * i * s * 1.12, y: s / 2 + y * s, a: a + (r() - .5) * .16 }); };
  { const [x, z, a] = side(spot(.6, 2.2), .33); pyramid(x, z, a, .072); } { const [x, z, a] = side(spot(-3.5, -1.06), -.36); pyramid(x, z, a, .072); } { const [x, z, a] = side(spot(3.2, -1.44), -.35); pyramid(x, z, a, .066); }
  const D = ['#f2452e', '#ff9f1c', '#ffd23f', '#3fb67a', '#2f9fd6', '#7a5fd0']; for (const [i0, n] of [[spot(-.6, 1.76), 9], [spot(-2.9, -.92) + 26, 8]]) for (let j = 0; j < n; j++) { const [x, z, a] = side(i0 + j * 1.35, HW * .95 - j * .055); things.push({ k: 'domino', s: .085, w: .044, c: D[j % 6], x, z, y: .0425, a: a + .5 }); }
  for (const [px, pz, k, s, a] of [[1.05, 1.9, 'duck', .13, 2], [-3.55, 1.95, 'duck', .11, 1], [.75, -1.55, 'mug', .15, 1], [3.95, -1.65, 'mug', .14, 2]]) things.push({ k, s, x: px, z: pz, y: s * .42, a });
}
const state = things.map(() => ({ p: V3(0, 0, 0), v: V3(0, 0, 0), q: new THREE.Quaternion(), w: V3(0, 0, 0), on: false }));
const tidy = () => state.forEach((s, i) => { const t = things[i]; s.p.set(t.x, t.y + floorY(t.x, t.z), t.z); s.v.set(0, 0, 0); s.w.set(0, 0, 0); s.q.setFromAxisAngle(V3(0, 1, 0), t.a); s.on = false; });
const dq = new THREE.Quaternion(), ax = V3(0, 0, 0);
function toys(dt) {
  if (!room) return;
  state.forEach((s, i) => {
    const t = things[i], o = room.toys[i], R = t.s * .5;
    if (s.on) {
      s.v.y -= 9.8 * dt * .75; s.p.addScaledVector(s.v, dt); const w = s.w.length(); if (w > .01) { dq.setFromAxisAngle(ax.copy(s.w).divideScalar(w), w * dt); s.q.premultiply(dq); }
      const y = floorY(s.p.x, s.p.z) + R; if (s.p.y < y) { s.p.y = y; if (s.v.y < -.35) { s.v.y *= -.32; s.w.multiplyScalar(.6); } else s.v.y = 0; s.v.x *= exp(-dt * 5); s.v.z *= exp(-dt * 5); s.w.multiplyScalar(exp(-dt * 7)); if (hypot(s.v.x, s.v.z) < .04 && w < .6) s.on = false; }
      s.p.x = clamp(s.p.x, -RX + R, RX - R); s.p.z = clamp(s.p.z, -RZ + R, RZ - R);
    } else if (t.y > t.s * .6 && t.k === 'block' && state.some((b, j) => j < i && things[j].k === 'block' && things[j].y < t.y && hypot(things[j].x - t.x, things[j].z - t.z) < t.s && (b.on || b.p.distanceTo(ax.set(things[j].x, things[j].y, things[j].z)) > .03)) && s.p.y > R * 1.5) { s.on = true; s.w.set((i % 3 - 1) * 3, 0, (i % 2 - .5) * 5); }
    o.position.copy(s.p); o.quaternion.copy(s.q); const b = o.userData.b; b.position.set(s.p.x, floorY(s.p.x, s.p.z) + .002, s.p.z); b.visible = s.p.y < .3;
  });
}
function knock(c) {                                                                    // 차가 건드린 것을 날림. 옆 것도 따라 넘어짐
  let n = 0; state.forEach((s, i) => { const t = things[i], r = t.s * .5 + .055, dx = s.p.x - c.x, dz = s.p.z - c.z, d = hypot(dx, dz); if (d > r || abs(s.p.y - c.y - .03) > t.s * .5 + .06) return; const v = hypot(c.vx, c.vz); if (v < .3) return; s.on = true; s.v.set(c.vx * 1.05 + dx / (d + .01) * .5, .35 + v * .22 + Math.random() * .3, c.vz * 1.05 + dz / (d + .01) * .5); s.w.set((Math.random() - .5) * 22, (Math.random() - .5) * 14, (Math.random() - .5) * 22); n++; });
  if (n) { c.v *= 1 - min(.12, n * .035); sound.block(); }
}
const hits = (x, z, y, R) => {                                                         // 부딪힌 방향과 깊이
  let best = null; const put = (nx, nz, m) => { if (m > 0 && (!best || m > best[2])) best = [nx, nz, m]; };
  for (const [a, b, r, h] of round) { if (y > h) continue; const dx = x - a, dz = z - b, d = hypot(dx, dz); if (d < r + R && d > 1e-5) put(dx / d, dz / d, r + R - d); }
  for (const [a, b, w, dd, t, h] of square) { if (y > h) continue; const dx = x - a, dz = z - b, c = cos(t), s = sin(t), lx = dx * c - dz * s, lz = dx * s + dz * c, px = w / 2 + R - abs(lx), pz = dd / 2 + R - abs(lz); if (px > 0 && pz > 0) { const [nx, nz, m] = px < pz ? [sign(lx) || 1, 0, px] : [0, sign(lz) || 1, pz]; put(nx * c + nz * s, -nx * s + nz * c, m); } }
  put(1, 0, -RX + R - x); put(-1, 0, x - RX + R); put(0, 1, -RZ + R - z); put(0, -1, z - RZ + R); return best;
};

// ───────── 달리기 ─────────
const PACE = [['느긋한 유령', 'yellow', .80, -.09], ['날쌘 유령', 'green', .915, .09], ['번개 유령', 'blue', 1.0, 0]];
const car = { x: 0, z: 0, y: 0, vy: 0, h: 0, vx: 0, vz: 0, v: 0, steer: 0, idx: 0, prog: 0, off: 0, drift: 0, side: 0, charge: 0, boost: 0, air: 0, lost: 0, tilt: 0, roll: 0, spin: 0 };
let mode = 'title', clock = 0, start = 0, laps = [], ghosts = [], trail = [], shake = 0, fpsLog = [], rank = 1, over = 0, tapeRec = 0;
function grid() {
  const slot = (i, o) => { const p = at(START - 9 - i * 7); return { x: p.x + p.tz * o, z: p.z - p.tx * o, h: p.h, s: START - 9 - i * 7 }; }, m = slot(2, .10);
  Object.assign(car, { x: m.x, z: m.z, y: 0, vy: 0, h: m.h, vx: 0, vz: 0, v: 0, steer: 0, idx: (m.s + N) % N, prog: m.s - START, off: 0, drift: 0, charge: 0, boost: 0, air: 0, lost: 0, tilt: 0, roll: 0 });
  ghosts = PACE.map(([name, c, pace, o], i) => { const g = slot([1, 0, 0][i], [-.1, .1, -.1][i]); return { name, c, pace, o, s: g.s, off: [-.1, .1, -.1][i], v: 0, done: 0, y: 0, vy: 0 }; }); if (me.ghost) ghosts.push({ name: '내 최고 기록', c: me.car, tape: me.ghost, done: 0, s: m.s, x: m.x, z: m.z, h: m.h, y: 0 });
  laps = []; trail = []; tapeRec = 0; tidy(); fpsLog = []; over = 0; VAC.a = 0;
}
let countT = [];
function race() {
  grid(); dressGhosts(); show('play'); sound.start(); start = Infinity; camSnap = true; for (const t of countT) clearTimeout(t); countT = [];
  const n = $('count'); ['3', '2', '1', '출발!'].forEach((s, i) => countT.push(setTimeout(() => { if (mode !== 'play') return; n.textContent = s; n.className = ''; void n.offsetWidth; n.className = 'on'; sound.beep(i === 3); if (i === 3) { start = clock; say('누른 채 좌우로 끌면 돌아요', 3); setTimeout(() => mode === 'play' && !me.best && say('굽은 길에서는 드리프트를 함께 눌러요', 3.5), 4200); } }, 500 + i * 700)));
}
let touch = null, driftOn = false; const keys = {};
function drive(dt) {
  const K = CARS[me.car], c = car, go = clock >= start && !over; let st = touch ? touch.x : 0; const kx = (keys.ArrowRight || keys.KeyD ? 1 : 0) - (keys.ArrowLeft || keys.KeyA ? 1 : 0); if (kx) st = kx; const want = driftOn || keys.Space || keys.ShiftLeft || keys.ShiftRight;
  c.steer = lerp(c.steer, st, ease(kx ? 9 : 14, dt)); const onWay = c.off < HW * 1.12, fast = c.boost > 0 ? 1.36 : 1, ground = c.air <= 0;
  let top = K.top * fast * (onWay ? 1 : .68) * (1 - abs(c.steer) * (c.drift ? .03 : .085)); if (over) top = .9; const acc = c.boost > 0 ? 6 : K.acc * (1.15 - c.v / K.top * .6);
  if (go || over) c.v = c.v < top ? min(top, c.v + acc * dt) : lerp(c.v, top, ease(2.6, dt)); else c.v = 0;
  if (want && ground && c.v > 1.2 && abs(c.steer) > .22 && !c.drift) { c.drift = 1; c.side = sign(c.steer); c.charge = 0; c.vy = .32; c.air = .01; } if (c.drift && (!want || c.v < .8)) { if (c.charge > .55) { c.boost = c.charge > 1.25 ? 1.0 : .55; sound.boost(); say(c.charge > 1.25 ? '큰 가속!' : '가속!', .8); } c.drift = 0; c.charge = 0; }
  const rate = K.turn * clamp(c.v / .9, 0, 1) * (c.drift ? 1 : .93), turn = c.drift ? (c.side * .62 + c.steer * .72) * 1.22 : c.steer; c.h -= turn * rate * dt * (ground ? 1 : .35); if (c.drift && ground) c.charge += dt * (.65 + abs(c.steer) * .5);
  const fx = sin(c.h), fz = cos(c.h), grip = ground ? (c.drift ? 3.1 : K.grip) : .4, sp = hypot(c.vx, c.vz); let dx = sp > .05 ? c.vx / sp : fx, dz = sp > .05 ? c.vz / sp : fz; const e = ease(grip, dt); dx = lerp(dx, fx, e); dz = lerp(dz, fz, e); const dl = hypot(dx, dz) || 1; c.vx = dx / dl * c.v; c.vz = dz / dl * c.v; c.slip = wrap(c.h - Math.atan2(dx, dz)); c.x += c.vx * dt; c.z += c.vz * dt; c.boost = max(0, c.boost - dt);
  for (let n = 0; n < 2; n++) { const b = hits(c.x, c.z, c.y, .052); if (!b) break; const [nx, nz, m] = b, vn = c.vx * nx + c.vz * nz; c.x += nx * m; c.z += nz * m; if (vn < 0) { const f = abs(vn) / max(c.v, .1); c.vx -= nx * vn * 1.35; c.vz -= nz * vn * 1.35; if (f > .18) { c.v *= 1 - f * (K.heavy ? .45 : .72); if (abs(vn) > .5) { shake = min(.5, abs(vn) * .16); sound.bump(abs(vn)); navigator.vibrate?.(20); c.drift = 0; } } const wantH = Math.atan2(c.vx + nx * .25, c.vz + nz * .25); c.h += wrap(wantH - c.h) * min(1, f * .55); } }
  const fy = floorY(c.x, c.z), was = c.y; if (c.air > 0 || c.y > fy + .004) { c.air += dt; c.vy -= 9.8 * dt * .62; c.y += c.vy * dt; if (c.y <= fy) { if (c.vy < -.55) { shake = max(shake, .14); sound.land(); dust(c, 10); } c.y = fy; c.vy = 0; c.air = 0; } } else { c.vy = clamp((fy - was) / max(dt, .001), 0, 1.15); c.y = fy; const a = floorY(c.x + c.vx * dt * 1.5, c.z + c.vz * dt * 1.5); if (a < fy - .02 && c.vy > .1) { c.air = .01; if (c.vy > .3) sound.whoosh(); } }
  const nose = floorY(c.x + fx * .06, c.z + fz * .06), tail = floorY(c.x - fx * .06, c.z - fz * .06); c.tilt = lerp(c.tilt, c.air > 0 ? clamp(-c.vy * .28, -.35, .3) : -Math.atan2(nose - tail, .12), ease(c.air > 0 ? 5 : 16, dt)); c.roll = lerp(c.roll, turn * c.v * .045, ease(8, dt)); c.spin += c.v * dt / .024;
  const [k, d] = near(c.x, c.z, c.idx, 26); c.idx = (c.idx + k + N) % N; c.prog += k; c.off = d; if (go && (d > HW * 3 || c.v < .22 && clock - start > 2)) c.lost += dt; else c.lost = 0; if (c.lost > 2) { const p = way[c.idx]; Object.assign(c, { x: p.x, z: p.z, h: p.h, vx: 0, vz: 0, v: .4, y: floorY(p.x, p.z), lost: 0, drift: 0 }); camSnap = true; say('길 위로 옮겨 드렸어요', 1.6); }
  for (const i of pads) for (let j = 0; j < 2; j++) { const p = at(i + j * 3.5); if (c.air <= 0 && hypot(p.x - c.x, p.z - c.z) < .115 && c.boost < .5) { c.boost = .75; sound.boost(); } }
  knock(c); if (c.drift && c.air <= 0 && Math.random() < dt * 60) dust(c, 1, c.charge > 1.25 ? 2 : c.charge > .55 ? 1 : 0); if (c.boost > 0 && Math.random() < dt * 70) dust(c, 1, 2);
  if (go) {
    if ((tapeRec += dt) > .1) { tapeRec -= .1; trail.push(Math.round(c.x * 1000), Math.round(c.z * 1000), Math.round(c.y * 1000), Math.round(wrap(c.h) * 1000)); }
    const n = Math.floor(c.prog / N); if (n > laps.length) { const t = clock - start - laps.reduce((a, b) => a + b, 0); laps.push(t); if (laps.length >= LAPS) finish(); else { sound.lap(); say(laps.length === LAPS - 1 ? `마지막 바퀴! ${t.toFixed(2)}초` : `한 바퀴 ${t.toFixed(2)}초`, 2); } }
  }
}
function rivals(dt) {
  const t = clock - start;
  for (const g of ghosts) {
    if (g.tape) { if (t <= 0) { const a = g.tape; g.x = a[0] / 1000; g.z = a[1] / 1000; g.h = a[3] / 1000; continue; } const n = g.tape.length / 4, f = min(n - 1.001, t / .1), i = Math.floor(f), k = f - i, a = i * 4, b = a + 4, q = g.tape; g.x = lerp(q[a], q[b], k) / 1000; g.z = lerp(q[a + 1], q[b + 1], k) / 1000; g.y = lerp(q[a + 2], q[b + 2], k) / 1000; g.h = q[a + 3] / 1000 + wrap((q[b + 3] - q[a + 3]) / 1000) * k; if (t >= me.best && !g.done) g.done = me.best; const [k2] = near(g.x, g.z, ((Math.round(g.s) % N) + N) % N, 26); g.s += k2; continue; }
    if (t > 0) { const c = max(abs(at(g.s + 8).c), abs(at(g.s + 18).c)), want = 2.42 * g.pace * (1 - min(.24, c * .13)) * (1 + .02 * sin(t * .7 + g.o * 40)); g.v = lerp(g.v, want, ease(1.6, dt)); const old = Math.floor((g.s - START) / N); g.s += g.v * dt / seg; if (!g.done && old < LAPS && Math.floor((g.s - START) / N) >= LAPS) g.done = t; }
    const i = Math.floor(g.s), f = g.s - i, p = at(i), q = at(i + 1); g.off = lerp(g.off, clamp(g.o - p.c * .05, -.16, .16), ease(.9, dt)); g.x = lerp(p.x, q.x, f) + p.tz * g.off; g.z = lerp(p.z, q.z, f) - p.tx * g.off; g.h = p.h + p.c * .10; const y = floorY(g.x, g.z); if (g.y > y + .004) { g.vy -= 6 * dt; g.y = max(y, g.y + g.vy * dt); } else { g.vy = clamp((y - g.y) / max(dt, .001), 0, 1.1); g.y = y; }
  }
}
const goalOf = g => g.done || (LAPS * N + START - g.s) * seg / 2.2 + (clock - start);
function finish() {
  over = clock; const total = laps.reduce((a, b) => a + b, 0); rank = 1 + ghosts.filter(g => goalOf(g) < total).length; const rec = !me.best || total < me.best; const fast = min(...laps); for (const g of ghosts) if (!g.done) g.done = goalOf(g); sound.win(rank);
  const rows = [...ghosts.map(g => [g.name, g.done, g.c]), ['나', total, me.car, 1]].sort((a, b) => a[1] - b[1]);
  $('r-title').textContent = rank === 1 ? '1등으로 들어왔어요!' : `${rank}등으로 들어왔어요`; $('r-note').textContent = rec && me.best ? `내 최고 기록을 ${(me.best - total).toFixed(2)}초 앞당겼어요.` : rec ? '첫 기록이에요. 다음 판부터 이 기록이 유령 차로 함께 달려요.' : `내 최고 기록은 ${me.best.toFixed(2)}초예요.`;
  $('r-list').replaceChildren(...rows.map(([n, t, c, mine], i) => { const li = document.createElement('li'); if (mine) li.className = 'mine'; const a = document.createElement('b'), im = new Image(), s = document.createElement('span'), e = document.createElement('em'); a.textContent = i + 1; im.src = `./${me.look === 'toy' ? 's' : 'r'}/i_${c}.webp`; im.alt = ''; s.textContent = n; e.textContent = `${t.toFixed(2)}초`; li.append(a, im, s, e); return li; }));
  $('r-laps').textContent = `바퀴마다 ${laps.map(x => x.toFixed(2)).join(' · ')}초`; if (rec) { me.best = total; me.ghost = trail.slice(0, 4 * 1200); } me.lap = me.lap ? min(me.lap, fast) : fast; keep();
  const f = fpsLog.filter(x => x < 400).sort((a, b) => a - b), avg = f.length ? 1000 / (f.reduce((a, b) => a + b, 0) / f.length) : 0, slow = f.length ? 1000 / f[Math.floor(f.length * .98)] : 0; $('r-fps').textContent = avg ? `이 기기에서 1초에 평균 ${Math.round(avg)}장, 느릴 때 ${Math.round(min(avg, slow))}장 그렸어요.` : '';
  $('count').textContent = rank === 1 ? '1등!' : '도착!'; $('count').className = ''; void $('count').offsetWidth; $('count').className = 'on'; setTimeout(() => mode === 'play' && over && show('done'), 1900);
}

// ───────── 먼지와 불꽃 ─────────
const DN = 110, dp = new Float32Array(DN * 3), dc = new Float32Array(DN * 4), dv = Array.from({ length: DN }, () => [0, 0, 0, 0, 1]); let di = 0; const dg = new THREE.BufferGeometry(); dg.setAttribute('position', new THREE.BufferAttribute(dp, 3)); dg.setAttribute('aC', new THREE.BufferAttribute(dc, 4));
const PX = { value: 800 }, puffs = new THREE.Points(dg, new THREE.ShaderMaterial({ transparent: true, depthWrite: false, uniforms: { uPx: PX }, vertexShader: 'attribute vec4 aC; varying vec4 vC; uniform float uPx; void main(){ vC=aC; vec4 m=modelViewMatrix*vec4(position,1.); gl_Position=projectionMatrix*m; gl_PointSize=uPx*(aC.a>1.?.016:.05*(1.4-aC.a))/max(.05,-m.z); }', fragmentShader: 'varying vec4 vC; void main(){ float r=length(gl_PointCoord-.5); float a=smoothstep(.5,vC.a>1.?.2:.0,r); gl_FragColor=vec4(vC.rgb,a*min(1.,vC.a)*(vC.a>1.?1.:.55)); }' })); puffs.frustumCulled = false; puffs.renderOrder = 8; scene.add(puffs);
const HUE = [[.93, .9, .85], [.25, .75, 1], [1, .55, .1]];
function dust(c, n, hue = 0) { while (n--) { const i = di = (di + 1) % DN, s = Math.random() < .5 ? -1 : 1, bx2 = c.x - sin(c.h) * .065 + cos(c.h) * s * .04, bz = c.z - cos(c.h) * .065 - sin(c.h) * s * .04; dp.set([bx2, c.y + .012, bz], i * 3); dv[i] = [(Math.random() - .5) * .5 - c.vx * .12, .12 + Math.random() * .35, (Math.random() - .5) * .5 - c.vz * .12, hue ? 1.45 : .75, hue]; dc.set([...HUE[hue], dv[i][3]], i * 4); } }
function puff(dt) { for (let i = 0; i < DN; i++) { const v = dv[i]; if (v[3] <= 0) continue; v[3] -= dt * (v[4] ? 1.9 : 1.5); dp[i * 3] += v[0] * dt; dp[i * 3 + 1] = max(.004, dp[i * 3 + 1] + v[1] * dt); dp[i * 3 + 2] += v[2] * dt; if (v[4]) v[1] -= dt * 1.6; dc[i * 4 + 3] = v[4] && v[3] <= 1 ? 0 : max(0, v[3]); if (v[4] && v[3] <= 1) v[3] = 0; } dg.attributes.position.needsUpdate = dg.attributes.aC.needsUpdate = true; }

// ───────── 손가락 · 자판 ─────────
cv.addEventListener('pointerdown', e => { if (mode !== 'play' || touch) return; touch = { id: e.pointerId, x0: e.clientX, y0: e.clientY, x: 0 }; try { cv.setPointerCapture(e.pointerId); } catch { /* 이미 뗀 손가락 */ } stick(); });
cv.addEventListener('pointermove', e => { if (!touch || e.pointerId !== touch.id) return; const R = 62; let x = e.clientX - touch.x0; if (abs(x) > R) { touch.x0 += x - sign(x) * R; x = sign(x) * R; } touch.x = sign(x) * Math.pow(abs(x) / R, 1.2); stick(); });
for (const t of ['pointerup', 'pointercancel']) cv.addEventListener(t, e => { if (touch && e.pointerId === touch.id) { touch = null; stick(); } });
cv.addEventListener('touchstart', e => e.preventDefault(), { passive: false }); cv.addEventListener('contextmenu', e => e.preventDefault());
const db = $('drift'), setDrift = v => { driftOn = v; db.classList.toggle('on', v); }; db.addEventListener('pointerdown', e => { e.preventDefault(); setDrift(true); try { db.setPointerCapture(e.pointerId); } catch { /* 이미 뗀 손가락 */ } }); for (const t of ['pointerup', 'pointercancel', 'lostpointercapture']) db.addEventListener(t, () => setDrift(false)); db.addEventListener('touchstart', e => e.preventDefault(), { passive: false }); db.addEventListener('contextmenu', e => e.preventDefault());
function stick() { const s = $('stick'); s.classList.toggle('on', !!touch); if (touch) { const b = $('stage').getBoundingClientRect(); s.style.transform = `translate(${touch.x0 - b.left}px,${touch.y0 - b.top}px)`; s.firstElementChild.style.transform = `translateX(${touch.x * 44}px)`; } }
addEventListener('keydown', e => { if (mode === 'play' && /^(Arrow|Space)/.test(e.code)) e.preventDefault(); keys[e.code] = 1; if (e.code === 'Escape' && !e.repeat) mode === 'play' ? pause() : mode === 'pause' && resume(); }); addEventListener('keyup', e => { delete keys[e.code]; }); addEventListener('blur', () => { for (const k in keys) delete keys[k]; });
const pause = () => { if (mode === 'play' && !over && clock >= start) show('pause'); }, resume = () => { last = 0; show('play'); };
document.addEventListener('visibilitychange', () => { if (document.hidden) pause(); });

// ───────── 화면 ─────────
let sayT = 0; const say = (s, sec) => { const e = $('say'); e.textContent = s; e.classList.add('on'); clearTimeout(sayT); sayT = setTimeout(() => e.classList.remove('on'), sec * 1000); };
let mine = null, others = [], camSnap = true, camH = 0; const cp = V3(0, 0, 0), cl = V3(0, 0, 0), t1 = V3(0, 0, 0), t2 = V3(0, 0, 0);
const bin = o => { if (!o) return; o.removeFromParent(); };
function dressCar() { bin(mine); mine = makeCar(room.k, me.car); scene.add(mine); }
function dressGhosts() { others.forEach(bin); others = ghosts.map(g => { const o = makeCar(room.k, g.c, g.tape ? .32 : .5); if (g.tape) o.userData.mat.color.set('#bfe8ff'); scene.add(o); return o; }); }
function pose(o, c, dt, sp) { const u = o.userData; o.position.set(c.x, c.y, c.z); o.rotation.y = c.h; u.body.rotation.x = c.tilt || 0; u.body.rotation.z = c.roll || 0; for (const [h, q, f] of u.wheels) { q.rotation.x += sp * dt / .024; if (f) h.rotation.y = -(c.steer || 0) * .42; } const fy = floorY(c.x, c.z); u.blob.position.y = fy - c.y + .0024; u.blob.scale.setScalar(1 + (c.y - fy) * 2.5); }
function camera(dt) {
  if (mode === 'title' || mode === 'sheet') { const p = at(START + 6), a = p.h + PI + 2.35 + sin(clock * .16) * .5, wide = W > H, d = wide ? .46 : .5; Object.assign(car, { x: p.x, z: p.z, y: 0, h: p.h, tilt: 0, roll: 0, steer: sin(clock * .5) * .5 }); cp.set(p.x + sin(a) * d, .13 + sin(clock * .21) * .015, p.z + cos(a) * d); const s = wide ? .16 : 0; cl.set(p.x + cos(a) * -s, wide ? .06 : .035, p.z + sin(a) * s); cam.fov = wide ? 40 : 52; cam.position.copy(cp); cam.lookAt(cl); cam.updateProjectionMatrix(); return; }
  const c = car, tall = W < H, vh = c.v > .15 ? Math.atan2(c.vx, c.vz) : c.h, wantH = c.h + wrap(vh - c.h) * .45; camH = camSnap ? wantH : camH + wrap(wantH - camH) * ease(6.5, dt); const back = (tall ? .40 : .37) + c.v * .022 + (c.boost > 0 ? .05 : 0), high = tall ? .16 : .145; t1.set(c.x - sin(camH) * back, c.y * .7 + high, c.z - cos(camH) * back); t1.x = clamp(t1.x, -RX + .05, RX - .05); t1.z = clamp(t1.z, -RZ + .05, RZ - .05); t1.y = max(t1.y, floorY(t1.x, t1.z) + .1);
  t2.set(c.x + sin(camH) * .42, c.y * .8 + .06, c.z + cos(camH) * .42); if (camSnap) { cp.copy(t1); cl.copy(t2); camSnap = false; } else { cp.lerp(t1, ease(13, dt)); cl.lerp(t2, ease(15, dt)); } cam.position.copy(cp); if (shake > 0) { shake -= dt; cam.position.x += (Math.random() - .5) * shake * .05; cam.position.y += (Math.random() - .5) * shake * .05; } cam.lookAt(cl);
  fov = lerp(fov, (tall ? 72 : 58) + clamp(c.v - 1.5, 0, 2) * 7 + (c.boost > 0 ? 6 : 0), ease(5, dt)); if (abs(cam.fov - fov) > .02) { cam.fov = fov; cam.updateProjectionMatrix(); }
}
let hudT = 0; const mapBox = { x: -4.3, z: -2.6, w: 8.6, h: 5.3 };
function drawMap() { $('road').setAttribute('d', way.filter((_, i) => i % 5 === 0).map((p, i) => `${i ? 'L' : 'M'}${(p.x * 10).toFixed(1)} ${(p.z * 10).toFixed(1)}`).join('') + 'Z'); }
function hud(dt) {
  if ((hudT -= dt) > 0) return; hudT = .08; const t = max(0, (over || clock) - start); rank = over ? rank : 1 + ghosts.filter(g => g.s - START > car.prog).length;
  $('rank').textContent = rank; $('of').textContent = `/${ghosts.length + 1}`; $('lap').textContent = `${min(LAPS, laps.length + 1)}/${LAPS}바퀴`; $('time').textContent = (isFinite(t) ? t : 0).toFixed(1); $('kmh').textContent = Math.round(hypot(car.vx, car.vz) * 3.6 * 22);
  const d = $('dots').children; [...ghosts, car].forEach((g, i, a) => { const e = d[i]; if (!e) return; const c = i === a.length - 1; e.setAttribute('cx', (g.x * 10).toFixed(1)); e.setAttribute('cy', (g.z * 10).toFixed(1)); e.setAttribute('r', c ? 3.6 : 2.4); e.setAttribute('class', c ? 'me' : g.tape ? 'old' : ''); e.style.display = ''; }); for (let i = ghosts.length + 1; i < d.length; i++) d[i].style.display = 'none';
  db.style.setProperty('--c', clamp(car.charge / 1.25, 0, 1)); db.classList.toggle('hot', car.charge > .55); $('speed').classList.toggle('on', car.boost > 0);
}
function show(m) { mode = m; document.body.dataset.mode = m; if (m !== 'play') { touch = null; stick(); setDrift(false); } if (m === 'title') { for (const t of countT) clearTimeout(t); others.forEach(bin); others = []; ghosts = []; tidy(); over = 0; } sound.idle(m !== 'play'); bestLine(); }
const bestLine = () => { $('best').textContent = me.best ? `내 최고 기록 ${me.best.toFixed(2)}초 · 가장 빠른 바퀴 ${me.lap.toFixed(2)}초` : '세 바퀴를 돌아요. 한 판은 1분 안쪽이에요.'; };

// ───────── 소리 (시안용: 코드로 만든 소리) ─────────
const sound = (() => {
  let ac, out, eng, engG, f, sk; const on = () => { if (ac) { ac.resume?.(); return; } try { ac = new (window.AudioContext || window.webkitAudioContext)(); } catch { return; } out = ac.createGain(); out.gain.value = me.mute ? 0 : .7; out.connect(ac.destination); eng = [ac.createOscillator(), ac.createOscillator()]; eng[0].type = 'sawtooth'; eng[1].type = 'square'; f = ac.createBiquadFilter(); f.type = 'lowpass'; f.frequency.value = 600; engG = ac.createGain(); engG.gain.value = 0; eng.forEach(o => { o.connect(f); o.start(); }); f.connect(engG).connect(out); const n = ac.createBuffer(1, ac.sampleRate, ac.sampleRate), d = n.getChannelData(0); for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1; const s = ac.createBufferSource(), b = ac.createBiquadFilter(); s.buffer = n; s.loop = true; b.type = 'bandpass'; b.frequency.value = 2400; b.Q.value = 1.4; sk = ac.createGain(); sk.gain.value = 0; s.connect(b).connect(sk).connect(out); s.start(); };
  const tone = (a, b, t, g, type = 'sine', at = 0) => { if (!ac || me.mute) return; const o = ac.createOscillator(), v = ac.createGain(), n = ac.currentTime + at; o.type = type; o.frequency.setValueAtTime(a, n); o.frequency.exponentialRampToValueAtTime(b, n + t); v.gain.setValueAtTime(g, n); v.gain.exponentialRampToValueAtTime(.0008, n + t); o.connect(v).connect(out); o.start(n); o.stop(n + t + .03); };
  return { start: on, run(v, drift, air) { if (!ac) return; const n = ac.currentTime, p = 62 + v * 52 + (air ? 40 : 0); eng[0].frequency.setTargetAtTime(p, n, .05); eng[1].frequency.setTargetAtTime(p * .5, n, .05); f.frequency.setTargetAtTime(380 + v * 420, n, .06); engG.gain.setTargetAtTime(.05 + v * .012, n, .08); sk.gain.setTargetAtTime(drift ? .07 : 0, n, .05); }, idle(q) { if (ac && q) { engG.gain.setTargetAtTime(0, ac.currentTime, .1); sk.gain.setTargetAtTime(0, ac.currentTime, .05); } }, beep(go) { tone(go ? 1046 : 523, go ? 1046 : 523, go ? .5 : .18, .22, 'square'); }, boost() { tone(220, 900, .4, .16, 'sawtooth'); }, bump(v) { tone(170, 60, .16, min(.45, .15 + v * .12), 'square'); }, land() { tone(130, 55, .14, .3); }, whoosh() { tone(300, 620, .3, .1); }, block() { tone(820, 480, .07, .16, 'triangle'); tone(610, 380, .08, .14, 'triangle', .05); }, lap() { [659, 880].forEach((x, i) => tone(x, x, .2, .16, 'triangle', i * .1)); }, win(r) { (r === 1 ? [523, 659, 784, 1046, 1318] : [523, 659, 784]).forEach((x, i) => tone(x, x, .32, .18, 'triangle', i * .12)); }, mute() { if (out) out.gain.value = me.mute ? 0 : .7; } };
})();

// ───────── 돌리기 ─────────
let last = 0, slowT = 0, slowN = 0, frames = 0;
function step(dt) { clock += dt; const a = VAC.a += dt; vacHit[0] = VAC.x + sin(a * .62) * .34; vacHit[1] = VAC.z + sin(a * .31) * .12; if (mode === 'play') { drive(dt); rivals(dt); sound.run(car.v, car.drift && car.air <= 0, car.air > .08); } toys(dt); puff(dt); }
function frame(now) {
  requestAnimationFrame(frame); if (!room) return; const raw = last ? now - last : 16; last = now; let dt = min(.05, raw / 1000);
  if (mode !== 'pause') { if (dt > .02) { step(dt / 2); step(dt / 2); } else step(dt); }
  if (mode === 'play' && clock > start && raw < 400) { fpsLog.push(raw); slowT += raw; if (++slowN === 90) { if (slowT / 90 > 21 && dpr > 1) { dpr = max(1, dpr - .25); resize(); } slowT = slowN = 0; } }
  camera(dt); if (mine) { pose(mine, car, mode === 'title' || mode === 'sheet' ? 0 : dt, car.v); mine.visible = true; } others.forEach((o, i) => { const g = ghosts[i]; if (!g) return; pose(o, g, dt, g.v || 2); const d = hypot(g.x - cp.x, g.z - cp.z); o.visible = d > .16 && mode !== 'title'; });
  room.vac.position.set(vacHit[0], 0, vacHit[1]); room.vac.rotation.y = VAC.a * .7; room.cat.scale.set(.44, .44 * (1 + sin(clock * 1.5) * .018), .44); const n = room.look === 'night'; if (n) { headlight.position.set(car.x + sin(car.h) * .08, car.y + .045, car.z + cos(car.h) * .08); headlight.target.position.set(car.x + sin(car.h), car.y - .02, car.z + cos(car.h)); }
  PX.value = H * dpr * .5 / Math.tan(cam.fov * PI / 360); gl.render(scene, cam); if (mode === 'play') hud(dt); frames++;
}

// ───────── 단추 ─────────
const rooms = {};
async function wear(l) {
  document.body.classList.add('busy'); $('fail').hidden = true;
  try {
    const r = rooms[l] ||= await build(l), L = LOOKS[l]; if (room) scene.remove(room.g); room = r; scene.add(r.g); me.look = l; keep(); hemi.color.set(L.hemi[0]); hemi.groundColor.set(L.hemi[1]); hemi.intensity = L.hemi[2]; sun.color.set(L.sun[0]); sun.intensity = L.sun[1]; scene.environmentIntensity = L.env; gl.toneMappingExposure = L.exp; gl.toneMapping = L.tone; scene.background = new THREE.Color(L.bg); headlight.intensity = L.lamp * 3.4; tvGlow.intensity = L.lamp * 1.6; warm.intensity = L.lamp * 2.2;
    headlight.visible = tvGlow.visible = warm.visible = !!L.lamp; gl.shadowMap.needsUpdate = true; dressCar(); if (ghosts.length) dressGhosts(); document.documentElement.dataset.look = l;
    for (const b of document.querySelectorAll('[data-look]')) if (b.tagName === 'BUTTON') b.setAttribute('aria-pressed', b.dataset.look === l); for (const i of document.querySelectorAll('img[data-i]')) i.src = `./${l === 'toy' ? 's' : 'r'}/i_${i.dataset.i}.webp`;
  } catch (e) { console.error(e); $('fail').hidden = false; } document.body.classList.remove('busy');
}
function pick(c) { me.car = c; keep(); if (room) dressCar(); for (const b of document.querySelectorAll('[data-car]')) b.setAttribute('aria-pressed', b.dataset.car === c); $('carname').textContent = CARS[c].name; $('carnote').textContent = CARS[c].note; }
for (const b of document.querySelectorAll('button[data-look]')) b.onclick = () => wear(b.dataset.look); for (const b of document.querySelectorAll('[data-car]')) b.onclick = () => pick(b.dataset.car);
for (const b of document.querySelectorAll('[data-go]')) b.onclick = () => { const g = b.dataset.go; g === 'race' ? room && race() : g === 'pause' ? pause() : g === 'play' ? resume() : show(g); };
$('mute').onclick = () => { me.mute = !me.mute; keep(); sound.mute(); $('mute').textContent = me.mute ? '소리 켜기' : '소리 끄기'; }; $('mute').textContent = me.mute ? '소리 켜기' : '소리 끄기';
tidy(); new ResizeObserver(resize).observe($('stage')); resize(); show('title');
wear(me.look).then(() => { pick(me.car); document.body.classList.add('ready'); requestAnimationFrame(frame); });
window.__car = { go() { for (const t of countT) clearTimeout(t); start = clock; }, car, way, near, at, keys, step, race, show, wear, pick, gl, scene, cam, LAPS, N, START, LONG, round, square, hits, floorY, get mode() { return mode; }, get laps() { return laps; }, get ghosts() { return ghosts; }, get me() { return me; }, set me(v) { me = v; }, get frames() { return frames; }, get clock() { return clock; }, get start() { return start; }, get rank() { return rank; }, get over() { return over; }, state, things };
