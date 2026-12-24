// 게임 '거실 그랑프리'의 3D 화면: 방 네 곳 꾸미기, 차, 날아가는 물건, 움직이는 것, 먼지. three.js는 /vendor/three/
// 가구·바닥은 3D 인테리어 것(/interior-furniture.js), 차와 소품은 로컬 AI로 만든 것(/minicar/m-*.json과 같은 이름의 webp, 만드는 법은 mockups/games-3d-tool). 규칙은 minicar.js, 길은 minicar-tracks.js
import * as THREE from '/vendor/three/three.module.min.js';
import { RoomEnvironment } from '/vendor/three/addons/environments/RoomEnvironment.js';
import { GLTFLoader } from '/vendor/three/addons/loaders/GLTFLoader.js';
import * as KIT from '/interior-art.js';
import { B, M, bx, cyl, rb } from '/interior-furniture.js';
import { HW, N, clamp, ease, lerp } from '/minicar-tracks.js';

const { sin, cos, min, max, abs, PI, hypot } = Math;
export const V3 = (x = 0, y = 0, z = 0) => new THREE.Vector3(x, y, z);
export const Quat = THREE.Quaternion;
const FIRST = /^(cover-|blocks|vac|board|playmat|bathmat)/, CAR = /^([mi]-)?(red|blue|yellow|green|police|ice|fire|gold)(-n)?$/;                // 처음 그대로인 그림. 나머지(차·소품)는 2026-12-24에 두 번 바꿔 3 (오래 보관하게 주므로 바꾸면 번호를 올림)
export const ART = (name, ext = 'webp') => `/minicar/${name}.${ext}?v=${FIRST.test(name) ? 1 : CAR.test(name) ? 4 : 3}`;
const LEN = .17;                                                               // 차의 길이(m)

/* ───────── 그리는 틀 ───────── */
export const scene = new THREE.Scene(), cam = new THREE.PerspectiveCamera(66, 1, .02, 30);
export let gl = null, W = 1, HH = 1;
let dpr = 1, box = null;
const hemi = new THREE.HemisphereLight('#ffffff', '#a98c6c', .95), sun = new THREE.DirectionalLight('#fff1d6', 3.4);
export function open(cv, stage) {
    gl = new THREE.WebGLRenderer({ canvas: cv, antialias: true, powerPreference: 'high-performance' });
    gl.toneMapping = THREE.ACESFilmicToneMapping; gl.toneMappingExposure = 1.02;
    gl.shadowMap.enabled = true; gl.shadowMap.type = THREE.PCFSoftShadowMap; gl.shadowMap.autoUpdate = false;      // 방의 그림자는 한 번만 그림
    KIT.init(gl);
    const p = new THREE.PMREMGenerator(gl); scene.environment = p.fromScene(new RoomEnvironment(), .04).texture; p.dispose();
    scene.environmentIntensity = .42; scene.background = new THREE.Color('#d9e8f2');
    sun.position.set(-1.7, 4.2, 6.2); sun.castShadow = true; sun.shadow.mapSize.set(2048, 2048);
    Object.assign(sun.shadow.camera, { left: -5.6, right: 5.6, top: 5, bottom: -5, near: .5, far: 16 }); sun.shadow.bias = -.0006; sun.shadow.normalBias = .012; sun.shadow.radius = 3;
    scene.add(hemi, sun, sun.target, puffs);
    dpr = min(devicePixelRatio || 1, 2); box = stage; new ResizeObserver(resize).observe(stage); resize();
}
function resize() {
    const b = box.getBoundingClientRect(); W = max(1, b.width); HH = max(1, b.height);
    gl.setPixelRatio(dpr); gl.setSize(W, HH, false); cam.aspect = W / HH; cam.updateProjectionMatrix();
}
export function lighter() { if (dpr <= 1) return; dpr = max(1, dpr - .25); resize(); }      // 느린 기기: 조금 성기게 그림
export const lens = fov => { if (abs(cam.fov - fov) > .02) { cam.fov = fov; cam.updateProjectionMatrix(); } };

/* ───────── 모델과 그림 받기 ───────── */
const tl = new THREE.TextureLoader(), models = {}, pics = {};
const retry = (bag, key, make) => bag[key] ||= make().catch(e => { delete bag[key]; throw e; });      // 받지 못했으면 다음에 다시 받게
const pic = (name, flat = false) => retry(pics, name, async () => { const t = await tl.loadAsync(ART(name)); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; if (flat) { t.flipY = false; t.needsUpdate = true; } return t; });
const relief = name => retry(pics, name, async () => { const t = await tl.loadAsync(ART(name)); t.flipY = false; t.anisotropy = 4; return t; });      // 요철 그림(차마다 이름-n)
const bytes = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));
/* 모델 하나: {g 모양 (바닥이 y 0, 차는 길이가 1, 나머지는 가장 긴 쪽이 1), map 색, bump 요철(차만), size, wheel} */
const model = name => retry(models, name, async () => {
    const [d, map, bump] = await Promise.all([fetch(ART('m-' + name, 'json')).then(r => { if (!r.ok) throw Error(r.status); return r.json(); }), pic(name, true), CAR.test(name) ? relief(name + '-n') : null]);
    const g = new THREE.BufferGeometry(), at = (k, T, w) => new THREE.BufferAttribute(new T(bytes(d[k]).buffer), w, true);
    g.setAttribute('position', at('p', Int16Array, 3)); g.setAttribute('normal', at('n', Int8Array, 3)); g.setAttribute('uv', at('u', Uint16Array, 2)); g.setIndex(new THREE.BufferAttribute(new Uint16Array(bytes(d.i).buffer), 1));
    g.scale(32767 / 32000, 32767 / 32000, 32767 / 32000); return { g, map, bump, size: d.size, wheel: d.wheel };
});
/* 바퀴: 축이 x, 반지름 1, 폭 1. 묶음 셋(고무, 휠, 쇠) */
const tyre = kind => retry(models, 'w-' + kind, async () => {
    const d = await fetch(ART('w-' + kind, 'json')).then(r => { if (!r.ok) throw Error(r.status); return r.json(); }), g = new THREE.BufferGeometry(); let a = 0;
    g.setAttribute('position', new THREE.BufferAttribute(new Int16Array(bytes(d.p).buffer), 3, true)); g.setAttribute('normal', new THREE.BufferAttribute(new Int8Array(bytes(d.n).buffer), 3, true)); g.setIndex(new THREE.BufferAttribute(new Uint16Array(bytes(d.i).buffer), 1));
    d.groups.forEach((n, i) => { g.addGroup(a, n, i); a += n; }); g.scale(32767 / 32000, 32767 / 32000, 32767 / 32000); return g;
});
/* 인테리어 가구 모델은 저쪽에서 따로 받으므로, 이 방에 쓰는 것이 다 올 때까지 기다림 */
const furniture = new Map();
function furnish(names) {
    KIT.whenReady(n => furniture.get(n)?.done());
    return Promise.all(names.map(n => {
        if (!furniture.has(n)) { const f = {}; f.wait = new Promise(done => { f.done = done; }); furniture.set(n, f); }
        KIT.load(n); return Promise.race([furniture.get(n).wait, new Promise(done => setTimeout(done, 15000))]);      // 끝내 못 받으면 인테리어의 임시 모양으로
    }));
}

const shadowMap = (() => { const c = document.createElement('canvas'); c.width = c.height = 64; const x = c.getContext('2d'), g = x.createRadialGradient(32, 32, 4, 32, 32, 32); g.addColorStop(0, 'rgba(0,0,0,.72)'); g.addColorStop(.55, 'rgba(0,0,0,.42)'); g.addColorStop(1, 'rgba(0,0,0,0)'); x.fillStyle = g; x.fillRect(0, 0, 64, 64); return new THREE.CanvasTexture(c); })();
const blobMat = new THREE.MeshBasicMaterial({ map: shadowMap, transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -4, polygonOffsetUnits: -4 }), blobGeo = new THREE.PlaneGeometry(1, 1).rotateX(-PI / 2);
const blob = (w, d) => { const m = new THREE.Mesh(blobGeo, blobMat); m.scale.set(w, 1, d); m.renderOrder = 3; return m; };
const plain = (c, r = .62) => new THREE.MeshStandardMaterial({ color: c, roughness: r });

/* ───────── 방 꾸미기 ───────── */
const flat = o => ({ polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2, ...o });
/* 길을 따라 붙인 띠. 칸마다 한 색이라 경계가 또렷함 */
function ribbon(T, off, w, y, paint) {
    const p = [], c = [], idx = [], col = new THREE.Color(), edge = (i, s) => { const q = T.way[i % N], o = off + s * w / 2, x = q.x + q.tz * o, z = q.z - q.tx * o; return [x, T.floorY(x, z) + y, z]; };
    for (let i = 0; i < N; i++) { const n = i * 4; p.push(...edge(i, -1), ...edge(i, 1), ...edge(i + 1, -1), ...edge(i + 1, 1)); col.set(paint(i)); for (let k = 0; k < 4; k++) c.push(col.r, col.g, col.b); idx.push(n, n + 1, n + 2, n + 1, n + 3, n + 2); }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(c, 3)); g.setIndex(idx); g.computeVertexNormals(); return g;
}
function shell(T, fixed, g) {                                                  // 바닥 · 벽 · 창 · 창밖
    const { RX, RZ, look: L } = T, H = 2.4, [y0, y1] = L.win || [.5, 2.05];
    const floor = KIT.skin(L.floor, L.tint || '#ffffff', L.rough), fg = new THREE.PlaneGeometry(RX * 2, RZ * 2).rotateX(-PI / 2), u = fg.attributes.uv, s = L.tile || KIT.tileOf(L.floor);
    for (let i = 0; i < u.count; i++) u.setXY(i, u.getX(i) * RX * 2 / s, u.getY(i) * RZ * 2 / s);
    const fm = new THREE.Mesh(fg, floor); fixed.add(fm);
    const wall = KIT.skin('wall', L.wall, .95), base = M('#f4f1ea', .5), slab = (w, h, d, x, y, z, m = wall) => bx(fixed, w, h, d, m, x, y, z);
    slab(RX * 2 + .2, H, .1, 0, H / 2, -RZ - .05); slab(.1, H, RZ * 2, -RX - .05, H / 2, 0); slab(.1, H, RZ * 2, RX + .05, H / 2, 0); slab(RX * 2 + .2, .08, RZ * 2 + .2, 0, H + .04, 0, M('#f6f3ec', .95));
    let x = -RX - .1;
    for (const [a, b] of [...L.holes, [RX + .1, 0]]) {
        slab(a - x, H, .1, (a + x) / 2, H / 2, RZ + .05);
        if (b) {
            slab(b - a, y0, .1, (a + b) / 2, y0 / 2, RZ + .05); slab(b - a, H - y1, .1, (a + b) / 2, (H + y1) / 2, RZ + .05);
            for (const fx of [a, (a + b) / 2, b]) rb(fixed, .05, y1 - y0, .07, base, fx, (y0 + y1) / 2, RZ + .05, .008);
            for (const fy of [y0, y1]) rb(fixed, b - a, .05, .1, base, (a + b) / 2, fy, RZ + .04, .008);
        }
        x = b;
    }
    for (const [w, d, px, pz] of [[RX * 2, .014, 0, -RZ + .007], [RX * 2, .014, 0, RZ - .007], [.014, RZ * 2, -RX + .007, 0], [.014, RZ * 2, RX - .007, 0]]) slab(w, .075, d, px, .0375, pz, base);
    const out = new THREE.Mesh(new THREE.CylinderGeometry(14, 14, 11, 32, 1, true), new THREE.MeshBasicMaterial({ map: KIT.tex('pano_s'), side: THREE.BackSide, toneMapped: false })); out.position.y = 1.4; out.userData.noShadow = true; g.add(out);
    return fm;
}
async function build(T) {
    const g = new THREE.Group(), fixed = new THREE.Group(), kinds = [...new Set([...T.statue.map(s => s[0]), ...T.things.map(t => t.k).filter(k => k !== 'block' && k !== 'domino'), ...T.movers.flatMap(m => ({ train: ['engine', 'wagon'], ducks: ['duck'] })[m.kind] || [])])]; g.add(fixed);
    const arts = ['cover-0', 'cover-1', 'blocks', 'vac', 'board', ...T.rugs.map(r => r.art).filter(Boolean)], list = [...new Set(T.furn.map(f => f[0]))];
    const [got, maps, walker] = await Promise.all([Promise.all(kinds.map(model)), Promise.all(arts.map(a => pic(a))), T.movers.some(m => m.kind === 'person') ? person() : null, furnish(list.filter(n => ['sofa', 'chair', 'plant', 'bed', 'wc'].includes(n)))]);
    const kit = Object.fromEntries(kinds.map((k, i) => [k, got[i]])), art = Object.fromEntries(arts.map((a, i) => [a, maps[i]]));
    const fm = shell(T, fixed, g);
    for (const [n, fx, fz, w, d, h, a, c, y = 0, more = {}] of T.furn) {
        const f = new THREE.Group(), drop = []; B[n](f, w, d, h, new THREE.Color(c), 7, more); f.position.set(fx, y, fz); f.rotation.y = a;
        f.traverse(o => { if (o.isLight) drop.push(o); }); drop.forEach(o => o.removeFromParent()); fixed.add(f);
    }
    for (const r of T.rugs) {
        const m = r.art ? new THREE.MeshStandardMaterial({ map: art[r.art], roughness: 1 }) : KIT.skin('rug', '#ffffff', .8), side = plain('#d8d2c4', 1), o = new THREE.Mesh(new THREE.BoxGeometry(r.w, r.y, r.d), r.art ? [side, side, m, side, side, side] : m); o.position.set(r.x, r.y / 2, r.z); fixed.add(o);
    }
    // 점프대: 그림책이나 도마를 비스듬히 괸 것
    const paper = plain('#f4ecd8', .9), oak = plain('#c99a64', .7);
    T.ramps.forEach((r, n) => {
        const f = new THREE.Group(), tall = .014, L2 = hypot(r.up, r.len), book = r.art === 'book', top = new THREE.MeshStandardMaterial({ map: book ? art['cover-' + n % 2] : art.board, roughness: book ? .45 : .6 }), edge = book ? paper : oak;
        f.position.set(r.x, 0, r.z); f.rotation.y = r.h;
        const m = new THREE.Mesh(new THREE.BoxGeometry(r.w, tall, L2), [edge, edge, top, book ? plain('#2f6fb3') : oak, edge, edge]); m.position.set(0, r.up / 2 - tall / 2, 0); m.rotation.x = -Math.atan2(r.up, r.len); f.add(m);
        let y = 0; for (let i = 0; y < r.up - .03; i++) { const t = min(.032, r.up - tall * 1.4 - y); if (t < .008) break; rb(f, r.w * .86, t - .001, .16, plain(['#e8573f', '#2aa39a', '#f2b632', '#5f6fd0'][(i + n) % 4], .5), 0, y + t / 2, r.len / 2 - .09, .003); y += t; }
        fixed.add(f);
    });
    // 소품
    let cat = null; const lit = k => new THREE.MeshStandardMaterial({ map: kit[k].map, roughness: k === 'pot' ? .3 : .8 });
    for (const [k, x, z, s, a] of T.statue) {
        const m = new THREE.Mesh(kit[k].g, lit(k)); m.scale.setScalar(s); m.position.set(x, k === 'cat' ? .035 : 0, z); m.rotation.y = a; fixed.add(m); m.userData.solo = true;
        if (k === 'cat') { cat = m; const bed = new THREE.Mesh(new THREE.CylinderGeometry(.27, .29, .05, 40), KIT.skin('cloth', '#6f8fa8', .95)); bed.position.set(x, .025, z); fixed.add(bed); }
    }
    fixed.traverse(o => { if (o.isMesh) { o.receiveShadow = true; o.castShadow = !o.userData.noShadow && o !== fm; } }); KIT.pack(fixed);

    // 물웅덩이: 물가가 구불구불하고 창빛이 비침
    if (T.puddles.length) {
        const wet = new THREE.MeshStandardMaterial(flat({ color: '#9fc4d4', roughness: .03, metalness: .25, envMapIntensity: 3, transparent: true, opacity: .42, depthWrite: false })), rim = new THREE.MeshBasicMaterial(flat({ color: '#ffffff', transparent: true, opacity: .32, depthWrite: false }));
        for (const [px, pz, a, b, t] of T.puddles) {
            const at = (i, k) => { const q = i / 48 * PI * 2, w = (1 + .07 * sin(q * 3 + px * 5) + .05 * sin(q * 5 + pz * 7)) * k; return [cos(q) * a * w, sin(q) * b * w]; };
            const face = new THREE.Shape(Array.from({ length: 48 }, (_, i) => new THREE.Vector2(...at(i, 1)))), ring = new THREE.Shape(Array.from({ length: 48 }, (_, i) => new THREE.Vector2(...at(i, 1.015)))); ring.holes.push(new THREE.Path(Array.from({ length: 48 }, (_, i) => new THREE.Vector2(...at(i, .965)))));
            for (const [s, m, y] of [[face, wet, .0011], [ring, rim, .0013]]) { const o = new THREE.Mesh(new THREE.ShapeGeometry(s).rotateX(-PI / 2).scale(1, 1, -1), m); o.material.side = THREE.DoubleSide; o.position.set(px, y, pz); o.rotation.y = t; o.renderOrder = 1; g.add(o); }
        }
    }
    // 테이프로 붙인 길, 출발선, 연필 두 자루로 세운 출발 문. 깃발은 따로: 출발선에 모일 때는 카메라 바로 앞을 가려서 감춤
    const bunting = new THREE.Group();
    const COLOR = ['#f2452e', '#ffffff', '#1f7fd1'], tape = new THREE.MeshStandardMaterial(flat({ vertexColors: true, roughness: .7, side: THREE.DoubleSide }));
    for (const s of [-1, 1]) { const m = new THREE.Mesh(ribbon(T, s * HW, .026, .0016, i => abs(T.way[i].c) > .55 ? COLOR[Math.floor(i / 5) % 2] : COLOR[2]), tape); m.receiveShadow = true; m.renderOrder = 2; g.add(m); }
    { const m = new THREE.Mesh(ribbon(T, 0, HW * 2 - .026, .0008, () => '#ffffff'), new THREE.MeshStandardMaterial({ vertexColors: true, transparent: true, opacity: .16, roughness: .8, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -1 })); m.receiveShadow = true; g.add(m); }
    {
        const p = T.way[T.START], c = new THREE.Group(), tile = new THREE.PlaneGeometry(HW * 2 / 10, .05).rotateX(-PI / 2), white = new THREE.MeshStandardMaterial(flat({ color: '#ffffff', roughness: .7 })), black = new THREE.MeshStandardMaterial(flat({ color: '#14181f', roughness: .7 }));
        for (let i = 0; i < 10; i++) for (let j = 0; j < 3; j++) { const m = new THREE.Mesh(tile, (i + j) % 2 ? white : black); m.position.set((i - 4.5) * HW / 5, .0022, (j - 1) * .05); c.add(m); }
        for (const s of [-1, 1]) { const x = s * (HW + .07); cyl(c, .012, .012, .34, plain('#f2b632', .5), x, .17, 0, 6); cyl(c, .001, .012, .04, plain('#ecd3a8', .8), x, .36, 0, 6); cyl(c, .0125, .0125, .02, plain('#e87a8b', .7), x, .01, 0, 12); rb(c, .06, .03, .06, plain('#4a90d9', .7), x, .015, 0, .006); }
        for (let i = 0; i < 9; i++) { const t = (i + .5) / 9 * 2 - 1, m = new THREE.Mesh(new THREE.CircleGeometry(.036, 3).rotateZ(-PI / 2), new THREE.MeshStandardMaterial({ color: ['#f2452e', '#ffd23f', '#2f9fd6', '#3fb67a'][i % 4], roughness: .8, side: THREE.DoubleSide })); m.position.set(t * (HW + .05), .30 - (1 - t * t) * .035, 0); bunting.add(m); }
        for (const o of [c, bunting]) { o.position.set(p.x, 0, p.z); o.rotation.y = p.h; KIT.pack(o); g.add(o); }
    }
    // 가속 발판
    {
        const c = new THREE.Group(), mat = new THREE.MeshStandardMaterial({ color: '#ff8a1f', emissive: '#ff6a00', emissiveIntensity: .5, roughness: .5, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: -3, polygonOffsetUnits: -3 }), s = new THREE.Shape(); s.moveTo(-.09, -.03); s.lineTo(0, .045); s.lineTo(.09, -.03); s.lineTo(.09, .005); s.lineTo(0, .08); s.lineTo(-.09, .005);
        const cg = new THREE.ShapeGeometry(s).rotateX(PI / 2); for (const i of T.pads) for (let j = 0; j < 3; j++) { const p = T.at(i + j * 2.6), m = new THREE.Mesh(cg, mat); m.position.set(p.x, T.floorY(p.x, p.z) + .0026, p.z); m.rotation.y = p.h; c.add(m); }
        KIT.pack(c); g.add(c);
    }

    // 건드리면 날아가는 것: 갈래마다 한 번에 그림
    const sets = [], cube = new THREE.BoxGeometry(1, 1, 1), bu = cube.attributes.uv; for (let i = 0; i < bu.count; i++) bu.setXY(i, (bu.getX(i) + [0, 1, 2, 0, 1, 2][i >> 2]) / 3, (bu.getY(i) + (i >> 2) % 2) / 2);
    for (const k of new Set(T.things.map(t => t.k))) {
        const who = T.things.map((t, i) => t.k === k ? i : -1).filter(i => i >= 0), q = kit[k];
        const m = new THREE.InstancedMesh(k === 'block' ? cube : k === 'domino' ? new THREE.BoxGeometry(1, 1, 1) : q.g.clone().translate(0, -q.size[1] / 2, 0), k === 'block' ? new THREE.MeshStandardMaterial({ map: art.blocks, roughness: .6 }) : k === 'domino' ? plain('#ffffff', .5) : lit(k), who.length);
        if (k === 'domino') who.forEach((i, n) => m.setColorAt(n, new THREE.Color(T.things[i].c))); m.frustumCulled = false; g.add(m); sets.push({ m, who, size: T.things[who[0]].k === 'domino' ? t => [t.w, t.s, .016] : t => [t.s, t.s, t.s] });
    }
    const blobs = new THREE.InstancedMesh(blobGeo, blobMat, max(1, T.things.length)); blobs.frustumCulled = false; blobs.renderOrder = 3; g.add(blobs);

    // 움직이는 것
    const movers = T.movers.map(m => {
        const o = new THREE.Group(), parts = []; g.add(o);
        const add = (k, s, y = 0) => { const p = new THREE.Group(), q = new THREE.Mesh(kit[k].g, lit(k)); q.scale.setScalar(s); q.position.y = y; p.add(q, blob(kit[k].size[0] * s * 1.5, kit[k].size[2] * s * 1.35)); o.add(p); parts.push(p); return p; };
        if (m.kind === 'vac') {
            const p = new THREE.Group(), body = plain('#eceef0', .35); cyl(p, .165, .165, .062, body, 0, .045, 0, 48); cyl(p, .158, .165, .008, body, 0, .08, 0, 48); cyl(p, .04, .042, .022, plain('#20242a', .4), 0, .094, 0, 28);
            const t = new THREE.Mesh(new THREE.CircleGeometry(.158, 48).rotateX(-PI / 2), new THREE.MeshStandardMaterial({ map: art.vac, roughness: .35 })); t.position.y = .0845; p.add(t, blob(.46, .46)); o.add(p); parts.push(p);
        } else if (m.kind === 'train') {
            for (let i = 0; i < 3; i++) add(i ? 'wagon' : 'engine', i ? .2 : .24, .004);
            const wood = new THREE.MeshStandardMaterial(flat({ color: '#c08a52', roughness: .7, side: THREE.DoubleSide })), tie = new THREE.MeshStandardMaterial(flat({ color: '#8d5f34', roughness: .8, side: THREE.DoubleSide })), rail = new THREE.Group();
            for (const s of [-1, 1]) { const q = new THREE.Mesh(new THREE.RingGeometry(m.R + s * .036 - .007, m.R + s * .036 + .007, 120).rotateX(-PI / 2), wood); q.position.y = .0036; rail.add(q); }
            const plank = new THREE.PlaneGeometry(.018, .11).rotateX(-PI / 2); for (let i = 0; i < 72; i++) { const a = i / 72 * PI * 2, q = new THREE.Mesh(plank, tie); q.position.set(sin(a) * m.R, .0026, cos(a) * m.R); q.rotation.y = a; rail.add(q); }
            KIT.pack(rail); rail.traverse(q => { if (q.isMesh) { q.receiveShadow = true; q.renderOrder = 2; } }); rail.position.set(m.x, T.floorY(m.x, m.z), m.z); g.add(rail);
        } else if (m.kind === 'ducks') for (let i = 0; i < 4; i++) add('duck', i ? .11 : .2);
        else if (m.kind === 'person') { o.add(walker.root); parts.push(walker.root); for (let i = 0; i < 2; i++) { const b = blob(.2, .34); o.add(b); parts.push(b); } }
        return { kind: m.kind, parts, walker };
    });
    return { T, g, cat, sets, blobs, movers, bunting };
}

/* 부엌을 걸어 다니는 가족: 인테리어의 잠옷 캐릭터 (interior-avatar.js와 같은 파일) */
const gltf = new GLTFLoader();
async function person() {
    const at = f => `/avatar/${f}?v=2`, tex = async (f, color) => Object.assign(await tl.loadAsync(at(f)), { flipY: false, anisotropy: 4, colorSpace: color ? THREE.SRGBColorSpace : THREE.NoColorSpace });
    const [body, moves, gait, map, normalMap] = await Promise.all([gltf.loadAsync(at('pajama.glb')), gltf.loadAsync(at('moves.glb')), gltf.loadAsync('/avatar/pajama_run.glb?v=2'), tex('pajama_c.webp', true), tex('pajama_n.webp', false)]);
    const root = new THREE.Group(), wrap = new THREE.Group(), tall = 1.62, skin = new THREE.MeshStandardMaterial({ map, normalMap, roughness: .88 }), hip = body.scene.getObjectByName('Hips').position.clone();
    body.scene.traverse(o => { if (o.isMesh) { o.material = skin; o.frustumCulled = false; } }); wrap.scale.setScalar(tall); wrap.rotation.y = PI; wrap.add(body.scene); root.add(wrap);      // 몸이 -z를 보는 캐릭터라 돌려 세움
    const mixer = new THREE.AnimationMixer(body.scene), act = {};
    for (const c of [moves.animations.find(c => c.name === 'Idle_A'), gait.animations.find(c => c.name === 'Walk_A')]) {      // 서 있기는 모두 같이 쓰는 것, 걷기는 잠옷의 다리 길이에 맞춘 것 (?v=는 interior-avatar.js의 RUN_V와 같게). 엉덩이 자리는 '엉덩이 높이 = 1'로 적혀 있음
        const tracks = c.tracks.map(t => { if (t.name !== 'Hips.position') return t; const v = t.values.slice(); for (let i = 0; i < v.length; i += 3) { v[i] = hip.x + v[i] * hip.y; v[i + 1] = hip.y + v[i + 1] * hip.y; v[i + 2] = hip.z + v[i + 2] * hip.y; } return new THREE.VectorKeyframeTrack(t.name, t.times, v); });
        act[c.name] = mixer.clipAction(new THREE.AnimationClip(c.name, c.duration, tracks));
    }
    act.Idle_A.play(); act.Walk_A.play(); act.Walk_A.setEffectiveWeight(0); let go = 0;
    return { root, step(dt, v) { go = lerp(go, v ? 1 : 0, ease(6, dt)); act.Walk_A.setEffectiveWeight(go); act.Idle_A.setEffectiveWeight(1 - go); act.Walk_A.timeScale = v ? clamp(v / (1.6 * hip.y * tall), .35, 1.5) : .5; mixer.update(dt); }, feet: ['FootL', 'FootR'].map(n => body.scene.getObjectByName(n)).filter(Boolean) };
}

/* 방 하나를 화면에 둠. 한 번 꾸민 방은 두었다가 다시 씀 */
const rooms = {};
export let view = null;
export async function dress(T, wanted = () => true) {
    const r = await (rooms[T.index] ||= build(T).catch(e => { delete rooms[T.index]; throw e; }));
    if (!wanted()) return;
    if (view) scene.remove(view.g); view = r; scene.add(r.g); gl.shadowMap.needsUpdate = true;
    hemi.groundColor.set(T.look.bounce || '#a98c6c');
}
/* 화면에 있는 것을 모두 한 번 그려 둠: 모양·그림·셰이더를 미리 올려서, 달리다가 처음 보이는 순간에 멈칫하지 않게 */
export function warm() {
    const all = []; scene.traverse(o => { if (o.frustumCulled) { o.frustumCulled = false; all.push(o); } });
    gl.render(scene, cam); for (const o of all) o.frustumCulled = true;
}

/* ───────── 차 ───────── */
const RIM = { red: ['sport', '#dfe3e8'], blue: ['sport', '#f2f4f6'], green: ['sport', '#54585e'], gold: ['sport', '#e0b040'], yellow: ['classic', '#f6f0df'], police: ['classic', '#26282c'], ice: ['classic', '#fbf3ef'], fire: ['classic', '#b5232c'] };      // 휠의 모양과 색
/* 차 한 대: 몸통 + 도는 바퀴. ghost는 유령 차의 비치는 정도, name을 주면 머리 위에 이름표 */
export async function makeCar(key, { ghost = 0, name = '', tint = '' } = {}) {
    const [shape, paint] = RIM[key] || RIM.red, [k, wg] = await Promise.all([model(key), tyre(shape)]), o = new THREE.Group(), body = new THREE.Group(), w = k.wheel || { f: .30, b: -.29, x: .86, r: .145 }, r = w.r * LEN, veil = { transparent: !!ghost, opacity: ghost || 1 };
    const mats = [new THREE.MeshPhysicalMaterial({ map: k.map, normalMap: k.bump, normalScale: new THREE.Vector2(1, -1), roughness: key === 'gold' ? .22 : .32, metalness: key === 'gold' ? .35 : .05, clearcoat: ghost ? 0 : .8, clearcoatRoughness: .12, envMapIntensity: 1.6, ...veil }), new THREE.MeshStandardMaterial({ color: '#1b1c1f', roughness: .85, ...veil }), new THREE.MeshStandardMaterial({ color: paint, roughness: .34, metalness: .25, envMapIntensity: 1.6, ...veil }), new THREE.MeshStandardMaterial({ color: '#e8ebef', roughness: .18, metalness: .85, envMapIntensity: 2, ...veil })];
    if (tint) mats[0].color.set(tint);
    const near = !ghost && name ? { value: 1 } : null; if (near) for (const m of mats) sieve(m, near);
    const hull = new THREE.Mesh(k.g, mats[0]); hull.scale.setScalar(LEN); hull.position.y = r * (w.up ?? .62); body.add(hull); o.add(body); if (ghost) veiled(hull);
    else if (key === 'ice' || key === 'fire') { const m = new THREE.MeshStandardMaterial({ map: k.map, side: THREE.BackSide, roughness: .7 }), a = new THREE.Mesh(k.g, m); mats.push(m); if (near) sieve(m, near); a.scale.setScalar(.96); a.position.y = .012; hull.add(a); }      // 창이 뚫린 차: 벽의 안쪽을 조금 작게 그려 건너편이 비치지 않게
    const u = o.userData = { key, body, wheels: [], blob: blob(LEN * .95, LEN * 1.45), mats, ghost, r, near, top: { ice: .145, fire: .1 }[key] ?? .075 };
    for (const [z, front] of [[w.f, 1], [w.b, 0]]) for (const s of [-1, 1]) { const h = new THREE.Group(), q = new THREE.Mesh(wg, mats.slice(1)); q.scale.set(s * LEN * .13, r, r); h.position.set(s * k.size[0] * w.x * .5 * LEN, r, z * LEN); h.add(q); body.add(h); if (ghost) veiled(q); u.wheels.push([h, q, front]); }
    o.add(u.blob); if (name) { u.tag = tag(name, key === 'ice' ? .17 : key === 'fire' ? .125 : .105); u.top = u.tag.position.y + .012; o.add(u.tag); }      // top: 말풍선이 뜨는 높이
    return o;
}
/* 함께 달리는 사람의 차가 눈앞에 오거나 내 차와 카메라 사이에 들면(fade) 앞을 가리지 않게 옅어짐: 점을 촘촘히 솎아서, 속이 비치거나 그리는 순서가 뒤바뀌지 않음 */
function sieve(m, near) {
    m.onBeforeCompile = s => { s.uniforms.uNear = near; s.fragmentShader = s.fragmentShader.replace('void main() {', 'uniform float uNear;\nvoid main() {\n\tif (uNear < 1. && fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(.06711056, .00583715)))) >= uNear) discard;'); };
    m.customProgramCacheKey = () => 'near';
}
/* 유령은 겉면만 비치게: 깊이를 먼저 그려 속과 뒷바퀴를 가림 */
const HIDE = new THREE.MeshBasicMaterial({ colorWrite: false, transparent: true });
function veiled(m) { const a = new THREE.Mesh(m.geometry, HIDE); a.renderOrder = 3.5; m.renderOrder = 4; m.add(a); }
function tag(name, high) {
    if (name.length > 9) name = name.slice(0, 8) + '…';
    const c = document.createElement('canvas'), x = c.getContext('2d'), font = '700 40px "Minicar", sans-serif'; x.font = font; c.width = Math.ceil(x.measureText(name).width) + 36; c.height = 60; x.font = font;
    x.fillStyle = 'rgba(20, 33, 58, .78)'; x.beginPath(); x.roundRect(0, 0, c.width, c.height, 18); x.fill(); x.fillStyle = '#fff'; x.textBaseline = 'middle'; x.fillText(name, 18, 32);
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: t, transparent: true, depthWrite: false, toneMapped: false })); s.scale.set(.021 * c.width / c.height, .021, 1); s.position.y = high; s.renderOrder = 6; return s;
}
export function drop(o) { if (!o) return; o.removeFromParent(); for (const m of o.userData.mats) m.dispose(); if (o.userData.tag) { o.userData.tag.material.map.dispose(); o.userData.tag.material.dispose(); } }
/* c: {x, y, z, h, tilt, roll, steer}, sp: 바퀴가 도는 빠르기, fade: 유령을 더 흐리게 (0~1) */
export function pose(o, c, dt, sp, fade = 1) {
    const u = o.userData, y = view.T.floorY(c.x, c.z); o.position.set(c.x, c.y, c.z); o.rotation.y = c.h; u.body.rotation.x = c.tilt || 0; u.body.rotation.z = c.roll || 0;
    for (const [h, q, front] of u.wheels) { q.rotation.x += sp * dt / u.r; if (front) h.rotation.y = -(c.steer || 0) * .42; }
    u.blob.position.y = y - c.y + .0024; const k = 1 + (c.y - y) * 2.5; u.blob.scale.set(LEN * .95 * k, 1, LEN * 1.45 * k);
    if (u.ghost) { o.visible = fade > .04; for (const m of u.mats) m.opacity = u.ghost * fade; if (u.tag) u.tag.material.opacity = fade; u.blob.visible = fade > .5; }
    if (u.near) { const d = Math.hypot(c.x - cam.position.x, c.z - cam.position.z), f = u.near.value = min(clamp((d - .17) / .13, 0, 1), fade); u.body.visible = f > 0; u.blob.visible = f > .5; u.tag.material.opacity = min(clamp((d - .28) / .12, 0, 1), fade); }
}

/* ───────── 먼지와 불꽃 ───────── */
const DN = 110, dp = new Float32Array(DN * 3), dc = new Float32Array(DN * 4), dv = Array.from({ length: DN }, () => [0, 0, 0, 0, 0]), PX = { value: 800 }, dg = new THREE.BufferGeometry(); let di = 0;
dg.setAttribute('position', new THREE.BufferAttribute(dp, 3)); dg.setAttribute('aC', new THREE.BufferAttribute(dc, 4));
const puffs = new THREE.Points(dg, new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, uniforms: { uPx: PX },
    vertexShader: 'attribute vec4 aC; varying vec4 vC; uniform float uPx; void main(){ vC=aC; vec4 m=modelViewMatrix*vec4(position,1.); gl_Position=projectionMatrix*m; gl_PointSize=uPx*(aC.a>1.?.016:.05*(1.4-aC.a))/max(.05,-m.z); }',
    fragmentShader: 'varying vec4 vC; void main(){ float r=length(gl_PointCoord-.5); float a=smoothstep(.5,vC.a>1.?.2:.0,r); gl_FragColor=vec4(vC.rgb,a*min(1.,vC.a)*(vC.a>1.?1.:.55)); }',
})); puffs.frustumCulled = false; puffs.renderOrder = 8;
const HUE = [[.93, .9, .85], [.25, .75, 1], [1, .55, .1], [.86, .95, 1]];      // 먼지, 드리프트 힘, 큰 힘과 가속, 물방울
export function dust(c, n, hue = 0) {
    while (n--) {
        const i = di = (di + 1) % DN, s = Math.random() < .5 ? -1 : 1, up = hue === 3 ? 1.8 : 1;
        dp.set([c.x - sin(c.h) * .065 + cos(c.h) * s * .04, c.y + .012, c.z - cos(c.h) * .065 - sin(c.h) * s * .04], i * 3);
        dv[i] = [(Math.random() - .5) * .5 * up - c.vx * .12, (.12 + Math.random() * .35) * up, (Math.random() - .5) * .5 * up - c.vz * .12, hue ? 1.45 : .75, hue]; dc.set([...HUE[hue], dv[i][3]], i * 4);
    }
}
export function puff(dt) {
    for (let i = 0; i < DN; i++) {
        const v = dv[i]; if (v[3] <= 0) continue; v[3] -= dt * (v[4] ? 1.9 : 1.5);
        dp[i * 3] += v[0] * dt; dp[i * 3 + 1] = max(.004, dp[i * 3 + 1] + v[1] * dt); dp[i * 3 + 2] += v[2] * dt; if (v[4]) v[1] -= dt * (v[4] === 3 ? 4 : 1.6);
        dc[i * 4 + 3] = v[4] && v[3] <= 1 ? 0 : max(0, v[3]); if (v[4] && v[3] <= 1) v[3] = 0;
    }
    dg.attributes.position.needsUpdate = dg.attributes.aC.needsUpdate = true;
}

/* ───────── 매 순간 그리기 ─────────
   state: 날아가는 것마다 {p 자리, q 돌림}, now: 움직이는 것마다의 자리들 (minicar-tracks.js의 at) */
const T4 = new THREE.Matrix4(), S3 = V3(), P3 = V3(), Q0 = new THREE.Quaternion();
export function draw(dt, clock, state) {
    const { T, sets, blobs, movers, cat } = view;
    for (const { m, who, size } of sets) { who.forEach((i, n) => m.setMatrixAt(n, T4.compose(state[i].p, state[i].q, S3.set(...size(T.things[i]))))); m.instanceMatrix.needsUpdate = true; }
    T.things.forEach((t, i) => { const s = state[i], w = max(t.s, t.w || 0) * 1.7 * (s.p.y < .3 ? 1 : 0); blobs.setMatrixAt(i, T4.compose(P3.set(s.p.x, T.floorY(s.p.x, s.p.z) + .002, s.p.z), Q0, S3.set(w, 1, w))); }); blobs.instanceMatrix.needsUpdate = true;
    movers.forEach(({ kind, parts, walker }, i) => {
        const now = T.now[i];
        if (kind === 'person') { const [x, z] = now[0].mid; walker.root.position.set(x, 0, z); walker.root.rotation.y = now[0].a; walker.step(dt, now[0].v); parts.slice(1).forEach((b, k) => { const f = walker.feet[k]; if (f) { f.getWorldPosition(P3); b.position.set(P3.x, .002, P3.z); b.rotation.y = now[0].a; } }); return; }
        now.forEach((o, k) => { const p = parts[k]; p.position.set(o.x, T.floorY(o.x, o.z), o.z); p.rotation.y = o.a; if (kind === 'ducks') { const w = clock * (k ? 13 : 9) + k; p.children[0].rotation.z = o.v ? sin(w) * .16 : 0; p.children[0].position.y = o.v ? abs(cos(w)) * .006 : 0; } });
    });
    if (cat) cat.scale.y = cat.scale.x * (1 + sin(clock * 1.5) * .018);          // 자는 고양이의 숨
    PX.value = HH * dpr * .5 / Math.tan(cam.fov * PI / 360); gl.render(scene, cam);
}
