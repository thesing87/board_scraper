// 3D 인테리어 (/interior/): 서버 interior.py (/api/ledger/interior, 가계부 로그인). three.js는 /vendor/three/ (importmap 없이 주소로)
// - 방은 하나하나 따로(크기·바닥·벽 색·천장, 끌어 다른 방에 대면 붙음) · 가구(치수 넣기, 끌어서 배치, 자석·격자)
// - 문·현관문·창문·샷시창·베란다 입구는 방의 어느 변에든 (바깥 벽·방 사이 벽) · 칸막이 벽
// - 위에서 보기 · 3D 보기 · 걸어 보기, 줄자, 되돌리기, 오른쪽 클릭·길게 누르기 메뉴
// - 도면 여럿을 가계부 식구가 함께 씀. 고치면 잠시 뒤 자동 저장 (rev로 다른 사람이 먼저 고친 것을 덮어쓰지 않음)
import * as THREE from '/vendor/three/three.module.min.js';
import { OrbitControls } from '/vendor/three/addons/controls/OrbitControls.js';
import { RoundedBoxGeometry } from '/vendor/three/addons/geometries/RoundedBoxGeometry.js';
import { CSS2DRenderer, CSS2DObject } from '/vendor/three/addons/renderers/CSS2DRenderer.js';
import { RoomEnvironment } from '/vendor/three/addons/environments/RoomEnvironment.js';
import { EffectComposer } from '/vendor/three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from '/vendor/three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from '/vendor/three/addons/postprocessing/UnrealBloomPass.js';
import { OutputPass } from '/vendor/three/addons/postprocessing/OutputPass.js';
import { initAvatars, HEIGHT as AV_HEIGHT } from '/interior-avatar.js';
let AV = null;   // 아바타 · 함께 보기 · 채팅 (interior-avatar.js), 맨 아래에서 붙임

// ───────── 가구 종류 (기본 치수 cm) ─────────
const TYPES = {
  bed:      { name: '침대',   w: 150, d: 200, h: 95,  color: '#8fb3d9' },
  sofa:     { name: '소파',   w: 200, d: 88,  h: 80,  color: '#d98f6a' },
  desk:     { name: '책상',   w: 120, d: 60,  h: 74,  color: '#c89b6d', surface: true },
  table:    { name: '식탁',   w: 140, d: 80,  h: 74,  color: '#b07f52', surface: true },
  chair:    { name: '의자',   w: 45,  d: 50,  h: 85,  color: '#6f8f72' },
  wardrobe: { name: '옷장',   w: 120, d: 60,  h: 200, color: '#efe6d8' },
  shelf:    { name: '책장',   w: 80,  d: 30,  h: 180, color: '#c9a27a' },
  tvstand:  { name: 'TV장',   w: 160, d: 40,  h: 45,  color: '#a87b54', surface: true },
  tv:       { name: 'TV',     w: 123, d: 25,  h: 78,  color: '#2a2d33', stack: true },
  fridge:   { name: '냉장고', w: 91,  d: 75,  h: 180, color: '#d9dde2' },
  plant:    { name: '화분',   w: 40,  d: 40,  h: 90,  color: '#5f9e5a', stack: true },
  lamp:     { name: '스탠드 조명', w: 40, d: 40, h: 160, color: '#f5e6c8' },
  box:      { name: '상자형 (직접)', w: 60, d: 40, h: 50, color: '#b8a7d9', surface: true, stack: true },
  rug:      { name: '러그',   w: 200, d: 140, h: 1,   color: '#e8c9a0', flat: true },
  syshelf:  { name: '시스템 선반', w: 100, d: 40, h: 210, color: '#f1ece4', modes: { shelf: '선반', rod: '옷봉', mix: '선반+옷봉' } },
  sink:     { name: '싱크대', w: 180, d: 60, h: 90, color: '#f3f1ec' },
  // 주방 수납장: 칸 종류마다 깊이·높이·바닥에서 높이 (위장은 벽에 달려 아래로 다른 가구가 들어감)
  kcab:     { name: '주방 수납장', w: 80, d: 60, h: 90, color: '#f3f1ec', modes: { low: '아래장', upper: '위장', tall: '키큰장' },
              dims: { low: { d: 60, h: 90, y: 0 }, upper: { d: 35, h: 70, y: 150 }, tall: { d: 60, h: 210, y: 0 } } },
  island:   { name: '아일랜드 식탁', w: 180, d: 90, h: 90, color: '#f3f1ec', surface: true },
  wc:       { name: '변기',   w: 40,  d: 70,  h: 80,  color: '#fbfbf8' },
  basin:    { name: '세면대', w: 60,  d: 45,  h: 85,  color: '#e9e4dc' },
  // 샤워부스: 뒤(-z)는 늘 벽, 칸 종류로 어느 옆면이 벽인지 (벽인 쪽은 유리 없음)
  shower:   { name: '샤워부스', w: 90, d: 90, h: 200, color: '#f4f6f7', modes: { glass3: '앞·양옆 유리', left: '왼쪽이 벽', right: '오른쪽이 벽' } },
  tub:      { name: '욕조',   w: 150, d: 75,  h: 55,  color: '#fdfdfb' },
  // 가전·생활 (y: 넣을 때 바닥에서 높이 cm, soft: 겹쳐도 괜찮음 — 커튼은 창문·가구 앞에 걸림)
  washer:   { name: '세탁기', w: 60, d: 65, h: 85, color: '#f2f4f6', surface: true },
  dryer:    { name: '건조기', w: 60, d: 65, h: 85, color: '#e6e9ed', surface: true, stack: true },
  acwall:   { name: '벽걸이 에어컨', w: 90, d: 25, h: 30, color: '#f8f9fa', y: 200 },
  acstand:  { name: '스탠드 에어컨', w: 45, d: 40, h: 180, color: '#f8f9fa' },
  curtain:  { name: '커튼', w: 200, d: 15, h: 230, color: '#e9dcc9', soft: true },
  vanity:   { name: '화장대', w: 100, d: 45, h: 140, color: '#efe6d8' },
  babybed:  { name: '아기 침대', w: 125, d: 70, h: 95, color: '#f1e3cf' },
  coffee:   { name: '거실 테이블', w: 100, d: 50, h: 40, color: '#b98a5e', surface: true },
  dresser:  { name: '서랍장', w: 80, d: 45, h: 100, color: '#e8dccb', surface: true },
  shoecab:  { name: '신발장', w: 100, d: 35, h: 110, color: '#efe6d8', surface: true },
};

function exampleState() {
  return {
    room: { w: 400, d: 350, h: 240, floor: 'oak', wall: '#f3ede4', shape: 'rect', cut: { pos: 'fr', w: 150, d: 120, off: null },
      rooms: [{ id: 13, name: '방', kind: 'room', x: 0, z: 0, w: 400, d: 350 }], open: [] },
    parts: [],
    nextId: 14,
    openings: [
      { id: 9, type: 'door', wall: 'r13b', off: 110, w: 90, h: 210, sill: 0, hinge: 'left', swing: 'in' },
      { id: 10, type: 'window', wall: 'r13t', off: 190, w: 120, h: 110, sill: 110 },
      { id: 11, type: 'balcony', wall: 'r13r', off: 150, w: 180, h: 220, sill: 0 },
    ],
    items: [
      { id: 1, type: 'wardrobe', name: '옷장', w: 120, d: 60, h: 200, color: '#efe6d8', x: 30, z: 80, y: 0, rot: 90 },
      { id: 2, type: 'bed', name: '침대 (퀸)', w: 150, d: 200, h: 95, color: '#8fb3d9', x: 250, z: 100, y: 0, rot: 0 },
      { id: 3, type: 'desk', name: '책상', w: 120, d: 60, h: 74, color: '#c89b6d', x: 280, z: 320, y: 0, rot: 180 },
      { id: 4, type: 'chair', name: '의자', w: 45, d: 50, h: 85, color: '#6f8f72', x: 280, z: 262, y: 0, rot: 0 },
      { id: 5, type: 'rug', name: '러그', w: 160, d: 120, h: 1, color: '#e8c9a0', x: 150, z: 230, y: 0, rot: 0 },
      { id: 6, type: 'plant', name: '화분', w: 40, d: 40, h: 90, color: '#5f9e5a', x: 373, z: 23, y: 0, rot: 0 },
      { id: 7, type: 'tvstand', name: 'TV장', w: 160, d: 40, h: 45, color: '#a87b54', x: 20, z: 250, y: 0, rot: 90 },
      { id: 12, type: 'lamp', name: '스탠드 조명', w: 40, d: 40, h: 160, color: '#f5e6c8', x: 152, z: 25, y: 0, rot: 0 },
      { id: 8, type: 'tv', name: 'TV 55인치', w: 123, d: 25, h: 78, color: '#2a2d33', x: 15, z: 250, y: 45, rot: 90, yAuto: true },
    ],
  };
}
// 새 도면: 문 하나 있는 빈 방
function blankState() {
  return {
    room: { w: 400, d: 350, h: 240, floor: 'oak', wall: '#f3ede4', shape: 'rect', cut: { pos: 'fr', w: 150, d: 120, off: null },
      rooms: [{ id: 2, name: '방', kind: 'room', x: 0, z: 0, w: 400, d: 350 }], open: [] },
    parts: [], nextId: 3, items: [],
    openings: [{ id: 1, type: 'door', wall: 'r2b', off: 110, w: 90, h: 210, sill: 0, hinge: 'left', swing: 'in' }],
  };
}
function normalize(d) {
  if (!d || !d.room || !Array.isArray(d.items)) d = blankState();
  if (!Array.isArray(d.openings)) d.openings = [];
  if (!Array.isArray(d.parts)) d.parts = [];
  if (!d.room.shape) d.room.shape = 'rect';
  if (!d.room.cut) d.room.cut = { pos: 'fr', w: 150, d: 120, off: null };
  d.items = d.items.filter(i => TYPES[i.type]);
  if (!Array.isArray(d.room.rooms) || !d.room.rooms.length) roomsFromShape(d);
  if (!Array.isArray(d.room.open)) d.room.open = [];
  migrateOpenings(d);
  return d;
}
// 옛 도면(네모·ㄱ자·ㄷ자 한 방)을 방 네모 여럿으로: 바닥 칸을 큰 네모로 묶고, 그 사이는 벽 없이 트임
function roomsFromShape(d) {
  const r = d.room, cuts = shapeCuts(r), W = r.w, D = r.d;
  const xs = [...new Set([0, W, ...cuts.flatMap(c => [c.x0, c.x1])])].sort((a, b) => a - b);
  const zs = [...new Set([0, D, ...cuts.flatMap(c => [c.z0, c.z1])])].sort((a, b) => a - b);
  const nx = xs.length - 1, nz = zs.length - 1;
  const free = (i, j) => { const cx = (xs[i] + xs[i + 1]) / 2, cz = (zs[j] + zs[j + 1]) / 2; return !cuts.some(c => cx > c.x0 && cx < c.x1 && cz > c.z0 && cz < c.z1); };
  const used = new Set(), ok = (i, j) => free(i, j) && !used.has(i + ',' + j), out = [];
  for (let j = 0; j < nz; j++) for (let i = 0; i < nx; i++) {
    if (!ok(i, j)) continue;
    let i2 = i; while (i2 + 1 < nx && ok(i2 + 1, j)) i2++;
    let j2 = j; const rowOk = jj => { for (let k = i; k <= i2; k++) if (!ok(k, jj)) return false; return true; };
    while (j2 + 1 < nz && rowOk(j2 + 1)) j2++;
    for (let k = i; k <= i2; k++) for (let l = j; l <= j2; l++) used.add(k + ',' + l);
    out.push({ x: xs[i], z: zs[j], w: xs[i2 + 1] - xs[i], d: zs[j2 + 1] - zs[j] });
  }
  const ids = [...d.items, ...(d.openings || []), ...(d.parts || []), ...(d.outside || [])].map(o => o.id + 1);
  d.nextId = Math.max(d.nextId || 1, ...ids);
  r.rooms = out.map((q, k) => ({ id: d.nextId++, name: out.length > 1 ? `방 ${k + 1}` : '방', kind: 'room', ...q }));
  r.open = [...new Set(sharedEdgesOf(r.rooms).map(e => e.key))];
  r.shape = 'rect';
}
// 처음 서버에서 도면을 받기 전까지는 예시 방을 그려 둠 (받으면 loadPlan으로 바꿈)
let S = exampleState();
let saveT = 0;
// ───────── 되돌리기 · 다시 하기 · 함께 고치기 ─────────
// 도면을 조각으로 나눠 봄: room(방 전체) · items:12 · openings:3 · parts:4 · outside:7 (조각마다 JSON 글자)
// - 바뀐 게 0.25초 멈추면(끄는 중엔 기다림) 바뀐 조각만 한 단계로 기록하고 서버에 보냄 (서버가 합쳐 저장하고 같은 도면을 보는 모두에게 알림)
// - base: 내가 아는 '정해진' 도면 (내가 기록한 것 + 다른 사람이 고친 것). S가 base와 다른 조각 = 내가 고치는 중
// - 되돌리기는 내가 고친 조각만, 그 뒤 다른 사람이 또 고치지 않았을 때만 되돌림
const COLLS = ['items', 'openings', 'parts', 'outside'];
function pieces(s) {
  const m = new Map([['room', JSON.stringify(s.room)]]);
  for (const c of COLLS) for (const x of s[c] || []) m.set(c + ':' + x.id, JSON.stringify(x));
  return m;
}
function pieceOf(s, k) {
  if (k === 'room') return JSON.stringify(s.room);
  const [c, id] = k.split(':'), x = (s[c] || []).find(o => o.id === +id);
  return x ? JSON.stringify(x) : null;
}
// 조각 하나를 넣거나 뺌. 있던 것은 그 자리에서 바꿈 (끄는 중인 것을 가리키는 변수가 그대로 맞게)
function putPiece(s, k, v) {
  if (k === 'room') { const o = JSON.parse(v); for (const q of Object.keys(s.room)) delete s.room[q]; Object.assign(s.room, o); return; }
  const [c, id] = k.split(':'), arr = s[c] || (s[c] = []), i = arr.findIndex(x => x.id === +id);
  if (v == null) { if (i >= 0) arr.splice(i, 1); return; }
  const o = JSON.parse(v);
  if (i >= 0) { for (const q of Object.keys(arr[i])) delete arr[i][q]; Object.assign(arr[i], o); } else arr.push(o);
}
const hist = [], fut = [];
let base = pieces(S);
function save() { clearTimeout(saveT); saveT = setTimeout(commit, 250); }
function diffOps() {
  const cur = pieces(S), ops = [];
  for (const [k, v] of cur) if (base.get(k) !== v) ops.push({ k, b: base.get(k) ?? null, a: v });
  for (const [k, v] of base) if (!cur.has(k)) ops.push({ k, b: v, a: null });
  return [cur, ops];
}
const pendingLocal = () => diffOps()[1].length > 0;
function commit(to) {   // to: 되돌리기·다시 하기면 반대쪽 목록
  clearTimeout(saveT);
  if (drag) { saveT = setTimeout(commit, 250); return; }
  const [cur, ops] = diffOps(); if (!ops.length) return;
  const list = Array.isArray(to) ? to : hist;
  list.push(ops); if (list.length > 200) list.shift(); if (list === hist && !Array.isArray(to)) fut.length = 0;
  base = cur; queueOps(ops.map(o => o.k)); updUndo();
}
function updUndo() { const u = document.getElementById('undoBtn'), r = document.getElementById('redoBtn'); u.disabled = !hist.length; r.disabled = !fut.length; }
function undoStep(from, to) {
  if (drag) return; commit();
  while (from.length) {
    const ops = from.pop(), ok = ops.filter(o => (base.get(o.k) ?? null) === o.a);
    if (!ok.length) { toast('다른 사람이 그 뒤에 고친 것이라 건너뛰었어요'); continue; }
    for (const o of ok) putPiece(S, o.k, o.b);
    afterPieces(ok.map(o => o.k)); commit(to); return;
  }
  updUndo();
}
function undo() { undoStep(hist, fut); }
function redo() { undoStep(fut, hist); }

let selId = null, selOpen = null, selPart = null, selOut = null;
const sel = () => S.items.find(i => i.id === selId) || null;
// 숨긴 가구는 잠시 방에서 뺀 것처럼: 안 보이고, 겹침·치수·붙기·걷기에서도 빠짐 (도면에는 남음)
const live = () => S.items.filter(i => !i.hidden);
const selO = () => S.openings.find(o => o.id === selOpen) || null;
const selP = () => S.parts.find(p => p.id === selPart) || null;
const selT = () => (S.outside || []).find(o => o.id === selOut) || null;

// ───────── 치수 계산 (모두 cm, x: 왼쪽 벽→오른쪽, z: 뒷벽→앞) ─────────
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
function ext(it) {
  const r = it.rot * Math.PI / 180, c = Math.abs(Math.cos(r)), s = Math.abs(Math.sin(r));
  return { hx: (it.w * c + it.d * s) / 2, hz: (it.w * s + it.d * c) / 2 };
}
function box(it) { const e = ext(it); return { x0: it.x - e.hx, x1: it.x + e.hx, z0: it.z - e.hz, z1: it.z + e.hz }; }
function corners(it) {
  const r = it.rot * Math.PI / 180, c = Math.cos(r), s = Math.sin(r), hw = it.w / 2, hd = it.d / 2;
  return [[-hw, -hd], [hw, -hd], [hw, hd], [-hw, hd]].map(([lx, lz]) => [it.x + lx * c + lz * s, it.z - lx * s + lz * c]);
}
const isFlat = it => !!TYPES[it.type].flat;
function vOverlap(a, b) { const ay = a.y || 0, by = b.y || 0; return ay + a.h > by + 0.5 && by + b.h > ay + 0.5; }
const isSoft = it => !!TYPES[it.type].soft;
function overlap(a, b) {
  if (isFlat(a) || isFlat(b) || isSoft(a) || isSoft(b) || !vOverlap(a, b)) return false;
  return sat(corners(a), corners(b));
}
function sat(A, B) {
  for (const P of [A, B]) for (let i = 0; i < 4; i++) {
    const p = P[i], q = P[(i + 1) % 4], nx = q[1] - p[1], nz = p[0] - q[0], len = Math.hypot(nx, nz);
    let a0 = Infinity, a1 = -Infinity, b0 = Infinity, b1 = -Infinity;
    for (const v of A) { const d = v[0] * nx + v[1] * nz; a0 = Math.min(a0, d); a1 = Math.max(a1, d); }
    for (const v of B) { const d = v[0] * nx + v[1] * nz; b0 = Math.min(b0, d); b1 = Math.max(b1, d); }
    if (a1 - b0 < 0.5 * len || b1 - a0 < 0.5 * len) return false;
  }
  return true;
}
function outside(it) { return corners(it).some(([x, z]) => x < -0.5 || z < -0.5 || x > S.room.w + 0.5 || z > S.room.d + 0.5) || cutRects().some(r => hitRect(it, r)); }
function clampInside(it) {
  const e = ext(it), W = S.room.w, D = S.room.d;
  if (2 * e.hx <= W) it.x = clamp(it.x, e.hx, W - e.hx);
  if (2 * e.hz <= D) it.z = clamp(it.z, e.hz, D - e.hz);
  for (const r of cutRects()) {  // 잘라 낸 자리(방 밖)에 걸치면 가까운 쪽으로 밀어내기
    const b = box(it); if (b.x1 <= r.x0 + 0.01 || b.x0 >= r.x1 - 0.01 || b.z1 <= r.z0 + 0.01 || b.z0 >= r.z1 - 0.01) continue;
    const c = [];
    if (r.x0 > 0.01) c.push([r.x0 - e.hx - it.x, 0]); if (r.x1 < W - 0.01) c.push([r.x1 + e.hx - it.x, 0]);
    if (r.z0 > 0.01) c.push([0, r.z0 - e.hz - it.z]); if (r.z1 < D - 0.01) c.push([0, r.z1 + e.hz - it.z]);
    c.sort((p, q) => Math.hypot(...p) - Math.hypot(...q)); if (c[0]) { it.x += c[0][0]; it.z += c[0][1]; }
  }
}
const inBox = (b, x, z) => x >= b.x0 && x <= b.x1 && z >= b.z0 && z <= b.z1;
function findFree(it) {
  const e = ext(it), W = S.room.w, D = S.room.d, c = [];
  for (let x = e.hx; x <= W - e.hx + 0.01; x += 10) for (let z = e.hz; z <= D - e.hz + 0.01; z += 10) c.push([x, z]);
  c.sort((p, q) => Math.hypot(p[0] - W / 2, p[1] - D / 2) - Math.hypot(q[0] - W / 2, q[1] - D / 2));
  for (const [x, z] of c) { it.x = x; it.z = z; if (!outside(it) && !partHit(it) && !live().some(o => o !== it && overlap(it, o))) return; }
  it.x = W / 2; it.z = D / 2;
}

// ───────── 방 모양: 바깥 네모에서 잘라 낸 자리 + 칸막이 벽 ─────────
const SX = v => (v - S.room.w / 2) / 100, SZ = v => (v - S.room.d / 2) / 100;
// 방 바깥 네모(0..w × 0..d) 중 방이 아닌 자리. 방이 여럿이면 방 네모로 덮이지 않은 칸 모두 (방은 따로따로라 둘러싸인 빈 칸도 바깥)
let cutCache = { sig: '', v: [] };
function cutRects() {
  const R = S.room.rooms;
  if (!R || !R.length) return shapeCuts(S.room);
  const W = S.room.w, D = S.room.d, sig = W + 'x' + D + ':' + R.map(q => [q.x, q.z, q.w, q.d].join(',')).join('|');
  if (sig === cutCache.sig) return cutCache.v;
  const xs = [...new Set([0, W, ...R.flatMap(q => [q.x, q.x + q.w])])].filter(v => v >= 0 && v <= W).sort((a, b) => a - b);
  const zs = [...new Set([0, D, ...R.flatMap(q => [q.z, q.z + q.d])])].filter(v => v >= 0 && v <= D).sort((a, b) => a - b);
  const nx = xs.length - 1, nz = zs.length - 1;
  const empty = (i, j) => { const cx = (xs[i] + xs[i + 1]) / 2, cz = (zs[j] + zs[j + 1]) / 2; return !R.some(q => cx > q.x && cx < q.x + q.w && cz > q.z && cz < q.z + q.d); };
  const out = new Set();
  for (let i = 0; i < nx; i++) for (let j = 0; j < nz; j++) if (empty(i, j)) out.add(i + ',' + j);
  const v = [];
  for (let j = 0; j < nz; j++) for (let i = 0; i < nx; i++) {  // 한 줄에서 이어진 빈 칸은 하나로
    if (!out.has(i + ',' + j)) continue;
    let i2 = i; while (i2 + 1 < nx && out.has(i2 + 1 + ',' + j)) i2++;
    v.push({ x0: xs[i], x1: xs[i2 + 1], z0: zs[j], z1: zs[j + 1] }); i = i2;
  }
  cutCache = { sig, v };
  return v;
}
function shapeCuts(r) {
  const c = r.cut; if (!c || !r.shape || r.shape === 'rect') return [];
  const W = r.w, D = r.d;
  if (r.shape === 'L') {
    const pos = ['fr', 'fl', 'br', 'bl'].includes(c.pos) ? c.pos : 'fr';
    const cw = clamp(c.w, 30, W - 50), cd = clamp(c.d, 30, D - 50);
    const x0 = pos[1] === 'r' ? W - cw : 0, z0 = pos[0] === 'f' ? D - cd : 0;
    return [{ x0, z0, x1: x0 + cw, z1: z0 + cd }];
  }
  const pos = ['front', 'back', 'left', 'right'].includes(c.pos) ? c.pos : 'front';
  const horiz = pos === 'front' || pos === 'back', L = horiz ? W : D, Dp = horiz ? D : W;
  const cw = clamp(c.w, 30, L - 60), cd = clamp(c.d, 30, Dp - 50);
  const off = c.off == null || isNaN(c.off) ? (L - cw) / 2 : clamp(c.off, 30, L - cw - 30);
  if (pos === 'front') return [{ x0: off, x1: off + cw, z0: D - cd, z1: D }];
  if (pos === 'back') return [{ x0: off, x1: off + cw, z0: 0, z1: cd }];
  if (pos === 'left') return [{ x0: 0, x1: cd, z0: off, z1: off + cw }];
  return [{ x0: W - cd, x1: W, z0: off, z1: off + cw }];
}
// 방 바닥 테두리 (시계 방향 점들): 격자 칸을 모아 바깥 변만 남김
function roomPoly() {
  const W = S.room.w, D = S.room.d, cuts = cutRects();
  const xs = [...new Set([0, W, ...cuts.flatMap(c => [c.x0, c.x1])])].sort((a, b) => a - b);
  const zs = [...new Set([0, D, ...cuts.flatMap(c => [c.z0, c.z1])])].sort((a, b) => a - b);
  const E = new Map(), key = p => p[0] + ',' + p[1];
  for (let i = 0; i < xs.length - 1; i++) for (let j = 0; j < zs.length - 1; j++) {
    const cx = (xs[i] + xs[i + 1]) / 2, cz = (zs[j] + zs[j + 1]) / 2;
    if (cuts.some(c => cx > c.x0 && cx < c.x1 && cz > c.z0 && cz < c.z1)) continue;
    const p = [[xs[i], zs[j]], [xs[i + 1], zs[j]], [xs[i + 1], zs[j + 1]], [xs[i], zs[j + 1]]];
    for (let k = 0; k < 4; k++) {
      const a = p[k], b = p[(k + 1) % 4], rev = key(b) + '>' + key(a);
      if (E.has(rev)) E.delete(rev); else E.set(key(a) + '>' + key(b), [a, b]);
    }
  }
  const next = new Map(); for (const [a, b] of E.values()) next.set(key(a), b);
  const first = E.values().next().value[0], pts = [];
  let cur = first;
  do { pts.push(cur); cur = next.get(key(cur)); } while (cur && key(cur) !== key(first) && pts.length < 200);
  const n = pts.length;
  return pts.filter((p, i) => { const a = pts[(i - 1 + n) % n], b = pts[(i + 1) % n]; return Math.abs((b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])) > 1e-6; });
}
// 옛 도면의 벽 이름(집 둘레 n번째 벽: back2 …) → 그 벽 목록. 옛 문·창문을 방의 변으로 옮길 때만 씀
const WALL_BASE = { back: '뒷벽', front: '앞벽', left: '왼쪽 벽', right: '오른쪽 벽' };
let EDGES = [], EDGE = {};
function legacyEdges() {
  const P = roomPoly(), n = P.length, conv = new Set(), list = [];
  for (let i = 0; i < n; i++) {
    const a = P[(i - 1 + n) % n], b = P[i], c = P[(i + 1) % n];
    if ((b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]) > 0) conv.add(b + '');
  }
  for (let i = 0; i < n; i++) {
    const a = P[i], b = P[(i + 1) % n], dx = Math.sign(b[0] - a[0]), dz = Math.sign(b[1] - a[1]);
    const nn = [-dz, dx], horiz = dz === 0;
    const [A, B] = (horiz ? a[0] < b[0] : a[1] < b[1]) ? [a, b] : [b, a];
    const type = horiz ? (nn[1] > 0 ? 'back' : 'front') : (nn[0] > 0 ? 'left' : 'right');
    list.push({ type, A, B, n: nn, horiz, len: horiz ? B[0] - A[0] : B[1] - A[1], cA: conv.has(A + ''), cB: conv.has(B + '') });
  }
  const outer = e => ({ back: e.A[1], front: -e.A[1], left: e.A[0], right: -e.A[0] }[e.type]);  // 바깥 테두리 벽이 먼저
  const byType = {};
  for (const e of list) (byType[e.type] ||= []).push(e);
  for (const [t, arr] of Object.entries(byType)) {
    arr.sort((p, q) => outer(p) - outer(q) || (p.horiz ? p.A[0] - q.A[0] : p.A[1] - q.A[1]));
    arr.forEach((e, i) => { e.key = i ? t + (i + 1) : t; });
  }
  return Object.fromEntries(list.map(e => [e.key, e]));
}
// 벽 목록: 방마다 네 변 (key 'r'+방 번호+변 t 뒤·b 앞·l 왼·r 오른). 가로 벽은 왼쪽 끝(A)→오른쪽 끝(B), 세로 벽은 뒤(A)→앞(B). n = 그 방 안쪽 방향
// segs: 변 위 구간 [a0, a1, 맞닿은 방 번호 | null(바깥 벽)] (a는 A에서 cm)
const SIDE_TYPE = { t: 'back', b: 'front', l: 'left', r: 'right' }, SIDE_N = { t: [0, 1], b: [0, -1], l: [1, 0], r: [-1, 0] };
const WALL_T = 12;   // 벽 두께 cm (바깥 벽과 방 사이 벽이 같아야 만나는 곳에 턱이 안 생김)
function edgeSegs(q, s) {
  const horiz = s === 't' || s === 'b', len = horiz ? q.w : q.d, sh = [];
  for (const o of S.room.rooms) {
    if (o === q) continue;
    const touch = s === 't' ? Math.abs(o.z + o.d - q.z) < 0.5 : s === 'b' ? Math.abs(o.z - q.z - q.d) < 0.5 : s === 'l' ? Math.abs(o.x + o.w - q.x) < 0.5 : Math.abs(o.x - q.x - q.w) < 0.5;
    if (!touch) continue;
    const a = Math.max(0, horiz ? o.x - q.x : o.z - q.z), b = Math.min(len, horiz ? o.x + o.w - q.x : o.z + o.d - q.z);
    if (b - a > 20) sh.push([a, b, o.id]);
  }
  sh.sort((u, v) => u[0] - v[0]);
  const out = []; let at = 0;
  for (const [a, b, id] of sh) { if (a > at + 0.5) out.push([at, a, null]); out.push([Math.max(a, at), b, id]); at = Math.max(at, b); }
  if (at < len - 0.5) out.push([at, len, null]);
  return out;
}
function computeEdges() {
  const list = [];
  for (const q of S.room.rooms) for (const s of ['t', 'b', 'l', 'r']) {
    const horiz = s === 't' || s === 'b', A = s === 'b' ? [q.x, q.z + q.d] : s === 'r' ? [q.x + q.w, q.z] : [q.x, q.z];
    list.push({ key: 'r' + q.id + s, room: q, side: s, type: SIDE_TYPE[s], A, B: horiz ? [A[0] + q.w, A[1]] : [A[0], A[1] + q.d], n: SIDE_N[s], horiz,
      len: horiz ? q.w : q.d, name: `${q.name} ${WALL_BASE[SIDE_TYPE[s]]}`, segs: edgeSegs(q, s) });
  }
  EDGES = list; EDGE = Object.fromEntries(list.map(e => [e.key, e]));
}
// 그 변의 a 자리가 바깥 벽인지 (맞닿은 방이 없음)
const exposedAt = (e, a) => !e.segs.some(([s0, s1, id]) => id != null && a > s0 && a < s1);
const roomH = q => (q && q.h) || S.room.h;
const roomWall = q => (q && q.wall) || S.room.wall;
const hMax = () => Math.max(S.room.h, ...S.room.rooms.map(roomH));
const DOORISH = ['door', 'entry'];   // 문짝이 있어 경첩·여는 방향이 있는 것
const PASS = ['door', 'entry', 'balcony', 'sash'];   // 바닥까지 뚫려 지나다니는 것
// 옛 문·창문(집 둘레 n번째 벽)을 그 자리의 방 변으로
function migrateOpenings(d) {
  if (!d.openings.some(o => !/^r\d+[tblr]$/.test(o.wall))) return;
  const S0 = S; S = d;
  try {
    const old = legacyEdges(); computeEdges();
    d.openings = d.openings.filter(o => {
      if (/^r\d+[tblr]$/.test(o.wall)) return true;
      const e0 = old[o.wall]; if (!e0) return false;
      const a = o.off + o.w / 2, p = [e0.A[0] + (e0.horiz ? a : 0), e0.A[1] + (e0.horiz ? 0 : a)];
      let best = null, bd = Infinity;
      for (const e of EDGES) {
        if (e.horiz !== e0.horiz) continue;
        const dd = segDist(p, e) + (e.n[0] === e0.n[0] && e.n[1] === e0.n[1] ? 0 : 1000);
        if (dd < bd) { bd = dd; best = e; }
      }
      if (!best || bd > 30) return false;
      o.wall = best.key; o.off = along(p, best) - o.w / 2; return true;
    });
  } finally { S = S0; }
}
const along = (p, e) => (e.horiz ? p[0] - e.A[0] : p[1] - e.A[1]);
function segDist(p, e) { const a = clamp(along(p, e), 0, e.len); return Math.hypot(p[0] - (e.A[0] + (e.horiz ? a : 0)), p[1] - (e.A[1] + (e.horiz ? 0 : a))); }
// ───────── 여러 방 · 복도 (S.room.rooms: 방마다 네모 cm, S.room.open: 벽 없이 트인 두 방 '작은 번호-큰 번호') ─────────
// 맞닿은 두 방 사이는 칸막이 벽(rj = 두 방)이 저절로 생기고 따라다님. 문은 그 벽의 문, 트임이면 벽 없음
const RK = { room: { n: '방', w: 300, d: 300, c: '#e8d3b4' }, hall: { n: '복도', w: 120, d: 300, c: '#efe7da' }, bath: { n: '욕실', w: 200, d: 220, c: '#dfe7ec' }, bal: { n: '베란다', w: 150, d: 300, c: '#d9d6cf' }, entry: { n: '현관', w: 160, d: 140, c: '#c9c8c2' }, pantry: { n: '팬트리', w: 120, d: 150, c: '#e8d3b4' }, dress: { n: '드레스룸', w: 200, d: 180, c: '#e8d3b4' }, kitchen: { n: '주방', w: 300, d: 250, c: '#e8d3b4' }, living: { n: '거실', w: 400, d: 350, c: '#e8d3b4' }, toilet: { n: '화장실', w: 150, d: 120, c: '#dfe7ec' } };
const OPEN_KINDS = ['hall', 'entry', 'kitchen', 'living'];  // 붙일 때 트임으로 붙는 방
const jKey = (a, b) => Math.min(a, b) + '-' + Math.max(a, b);
const inRect = (q, x, z, pad = 0) => x >= q.x - pad && x <= q.x + q.w + pad && z >= q.z - pad && z <= q.z + q.d + pad;
// 맞닿은 변: v = 세로 선(x = c, z a..b), h = 가로 선(z = c, x a..b)
function sharedEdgesOf(rooms) {
  const out = [];
  for (let i = 0; i < rooms.length; i++) for (let j = i + 1; j < rooms.length; j++) {
    const A = rooms[i], B = rooms[j], key = jKey(A.id, B.id);
    for (const [P, Q] of [[A, B], [B, A]]) {
      if (Math.abs(P.x + P.w - Q.x) < 0.5) { const a = Math.max(P.z, Q.z), b = Math.min(P.z + P.d, Q.z + Q.d); if (b - a > 20) out.push({ key, axis: 'v', c: Q.x, a, b, lo: P, hi: Q }); }
      if (Math.abs(P.z + P.d - Q.z) < 0.5) { const a = Math.max(P.x, Q.x), b = Math.min(P.x + P.w, Q.x + Q.w); if (b - a > 20) out.push({ key, axis: 'h', c: Q.z, a, b, lo: P, hi: Q }); }
    }
  }
  return out;
}
// 방 배치가 괜찮은지: 크기, 겹침, 모두 이어져 있는지 → 안 되면 까닭
function roomsOk(list) {
  for (const q of list) if (q.w < 50 || q.d < 50) return '방은 500mm보다 커야 해요';
  for (let i = 0; i < list.length; i++) for (let j = i + 1; j < list.length; j++) {
    const A = list[i], B = list[j];
    if (Math.min(A.x + A.w, B.x + B.w) - Math.max(A.x, B.x) > 0.5 && Math.min(A.z + A.d, B.z + B.d) - Math.max(A.z, B.z) > 0.5) return `${A.name}·${B.name}이 겹쳐요`;
  }
  if (Math.max(...list.map(q => q.x + q.w)) - Math.min(...list.map(q => q.x)) > 4000 || Math.max(...list.map(q => q.z + q.d)) - Math.min(...list.map(q => q.z)) > 4000) return '집이 너무 커요 (40m까지)';
  return null;   // 방은 따로따로: 다른 방에 붙어 있지 않아도 됨
}
const jointState = key => (S.room.open.includes(key) ? 'open' : (S.parts.find(p => p.rj === key) || {}).dw > 0 ? 'door' : 'wall');
// 방 사이 벽 맞추기: 맞닿은 변마다 하나 (트임이면 없음), 변이 없어진 벽은 지움. 문 설정은 그대로
function syncJoints() {
  const R = S.room.rooms, ids = new Set(R.map(q => q.id));
  S.room.open = S.room.open.filter(k => k.split('-').every(x => ids.has(+x)));
  const seen = new Set(), E = sharedEdgesOf(R);
  // 방의 그 변 가운데 다른 방과 맞닿지 않은 곳(바깥 벽)이 남는지
  const exposed = (q, e) => {
    const [s0, s1] = e.axis === 'v' ? [q.z, q.z + q.d] : [q.x, q.x + q.w];
    const segs = E.filter(o => o.axis === e.axis && Math.abs(o.c - e.c) < 0.5 && (o.lo === q || o.hi === q)).map(o => [o.a, o.b]).sort((x, y) => x[0] - y[0]);
    let at = s0;
    for (const [a, b] of segs) { if (a > at + 1) return true; at = Math.max(at, b); }
    return at < s1 - 1;
  };
  // 한 줄로 이어진 칸막이(같은 선 위에서 맞닿거나 겹침)는 함께 정함: 따로 정하면 만나는 곳에서 벽면이 어긋남
  const live = E.filter((e, i) => !S.room.open.includes(e.key) && E.findIndex(o => o.key === e.key) === i);
  const side = new Map();
  for (const e of live) {
    if (side.has(e)) continue;
    const chain = [e];
    for (let k = 0; k < chain.length; k++) for (const o of live) if (!chain.includes(o) && o.axis === e.axis && Math.abs(o.c - e.c) < 0.5 && o.a <= chain[k].b + 1 && o.b >= chain[k].a - 1) chain.push(o);
    // 그 선 위로 칸막이 끝에 이어지는 다른 방(예: 트인 주방)의 바깥 벽도 봄: 그 벽면과도 맞아야 함
    const v = e.axis === 'v', a0 = Math.min(...chain.map(o => o.a)), b0 = Math.max(...chain.map(o => o.b));
    const onLine = (q, far) => Math.abs((v ? q.x : q.z) + (far ? (v ? q.w : q.d) : 0) - e.c) < 0.5 && (v ? q.z : q.x) <= b0 + 1 && (v ? q.z + q.d : q.x + q.w) >= a0 - 1;
    const s = [R.some(q => onLine(q, true) && exposed(q, e)), R.some(q => onLine(q, false) && exposed(q, e))];
    for (const o of chain) side.set(o, s);
  }
  for (const e of E) {
    if (seen.has(e.key)) continue; seen.add(e.key);
    if (S.room.open.includes(e.key)) continue;
    let pt = S.parts.find(p => p.rj === e.key);
    if (!pt) { pt = { id: S.nextId++, axis: e.axis, at: 0, a0: 0, len: 0, t: WALL_T, dw: 0, doff: null, dh: 210, rj: e.key }; S.parts.push(pt); }
    pt.t = WALL_T;
    // 칸막이 자리: 바깥 벽이 이어지는 방 쪽 벽면에 맞추고 두께는 다른 방으로 (그래야 벽면에 턱이 안 생김), 둘 다 같으면 가운데
    const [xl, xh] = side.get(e);
    pt.axis = e.axis; pt.at = xl && !xh ? e.c : xh && !xl ? e.c - pt.t : e.c - pt.t / 2; pt.a0 = e.a; pt.len = e.b - e.a; clampPart(pt);
  }
  S.parts = S.parts.filter(p => !p.rj || (seen.has(p.rj) && !S.room.open.includes(p.rj)));
}
// 집 전체를 옮김 (방 좌표가 0부터 시작하게): 방·가구·칸막이·나무·평면도 그림·문 자리(pts)
function shiftAll(dx, dz, pts) {
  for (const q of S.room.rooms) { q.x += dx; q.z += dz; }
  for (const it of S.items) { it.x += dx; it.z += dz; }
  for (const p of S.parts) { if (p.axis === 'v') { p.at += dx; p.a0 += dz; } else { p.a0 += dx; p.at += dz; } }
  for (const o of S.outside || []) { o.x += dx; o.z += dz; }
  if (S.room.under) { S.room.under.x += dx; S.room.under.z += dz; }
  for (const m of pts) if (m) m[0] = [m[0][0] + dx, m[0][1] + dz];
}
// 방을 옮기면 그 안의 가구·칸막이 벽도 같이 (문·창문은 방의 변에 붙어 있어 저절로 따라감)
function moveRoomContent(q, dx, dz) {
  for (const it of S.items) if (inRect(q, it.x, it.z)) { it.x += dx; it.z += dz; }
  for (const p of S.parts) {
    if (p.rj) continue;
    const [x, z] = pXZ(p, p.a0 + p.len / 2, p.at + p.t / 2);
    if (inRect(q, x, z)) { if (p.axis === 'v') { p.at += dx; p.a0 += dz; } else { p.a0 += dx; p.at += dz; } }
  }
}
// 방 크기를 바꾸면: 왼쪽·뒤쪽 변이 움직여도 옆 변의 문·창문은 제자리에 (변 시작이 바뀐 만큼 되돌림)
function resizeOpenings(q, c) {
  for (const o of S.openings) {
    const m = /^r(\d+)([tblr])$/.exec(o.wall); if (!m || +m[1] !== q.id) continue;
    o.off += m[2] === 't' || m[2] === 'b' ? q.x - c.x : q.z - c.z;
  }
}
// 끌어 붙인 방의 변이 다른 두 방 사이 벽의 줄 위에서 그 벽 끝에 이어지면: 사이 벽은 그대로 두고
// 붙인 방의 변을 그 벽면까지 들여 (그 방 크기가 그만큼 줄고 바깥 벽이 사이 벽과 한 줄로 이어짐)
// face: 사이 벽 자리를 아직 모르면 null (가운데로 보고 줄임), 알면 그 벽의 면으로 맞춤
function fitToParts(q, useFace) {
  const others = S.room.rooms.filter(o => o !== q), mine = sharedEdgesOf(S.room.rooms).filter(e => e.lo === q || e.hi === q);
  let moved = false;
  for (const e of sharedEdgesOf(others)) {
    if (S.room.open.includes(e.key)) continue;
    const v = e.axis === 'v', P0 = v ? 'x' : 'z', L = v ? 'w' : 'd', A0 = v ? 'z' : 'x', AL = v ? 'd' : 'w';
    const a = q[A0], b = q[A0] + q[AL];
    if (!(Math.abs(a - e.b) < 1 || Math.abs(b - e.a) < 1)) continue;   // 그 벽 끝에 이어지는 자리만
    if (mine.some(o => o.axis === e.axis && Math.abs(o.c - e.c) < 0.5)) continue;   // 그 줄에서 다른 방과 맞닿아 있으면 그대로
    const pt = useFace && S.parts.find(p => p.rj === e.key), half = WALL_T / 2;
    if (Math.abs(q[P0] + q[L] - e.c) < 0.5 || (useFace && pt && Math.abs(q[P0] + q[L] - (e.c - half)) < 0.5)) {   // 붙인 방이 줄의 앞쪽(작은 쪽)
      const to = pt ? pt.at : e.c - half, n = to - q[P0];
      if (n >= 60 && Math.abs(q[P0] + q[L] - to) > 0.01) { q[L] = n; moved = true; }
    } else if (Math.abs(q[P0] - e.c) < 0.5 || (useFace && pt && Math.abs(q[P0] - (e.c + half)) < 0.5)) {   // 줄의 뒤쪽(큰 쪽)
      const to = pt ? pt.at + pt.t : e.c + half, n = q[P0] + q[L] - to;
      if (n >= 60 && Math.abs(q[P0] - to) > 0.01) { const c = { ...q, [P0]: to, [L]: n }; resizeOpenings(q, c); Object.assign(q, c); moved = true; }
    }
  }
  return moved;
}
// 방 바꾸기: fn이 방·안의 것을 고친 뒤, 좌표를 0부터로 맞추고 방 사이 벽을 다시 맞춤. 화면은 그대로 보이게 카메라도 같이 옮김
// 새로 맞닿은 두 방 사이는 기본으로: 둘 다 트인 방(복도·현관·주방·거실)이면 트임, 아니면 문 없는 벽 (문은 방 사이 표시를 눌러 달기)
function roomOp(fn, opt = {}) {
  const W0 = S.room.w, D0 = S.room.d, before = new Set(sharedEdgesOf(S.room.rooms).map(e => e.key));
  fn();
  const fitted = opt.fit && fitToParts(opt.fit, false);
  const R = S.room.rooms, mx = Math.min(...R.map(q => q.x)), mz = Math.min(...R.map(q => q.z));
  if (mx || mz) shiftAll(-mx, -mz, []);
  S.room.w = Math.max(...R.map(q => q.x + q.w)); S.room.d = Math.max(...R.map(q => q.z + q.d));
  const fresh = [...new Set(sharedEdgesOf(R).map(e => e.key))].filter(k => !before.has(k));
  for (const k of fresh) { const [a, b] = k.split('-').map(id => R.find(q => q.id === +id)); if (OPEN_KINDS.includes(a.kind) && OPEN_KINDS.includes(b.kind)) S.room.open.push(k); }
  syncJoints();
  if (opt.fit && fitToParts(opt.fit, true)) syncJoints();
  computeEdges();
  S.openings = S.openings.filter(o => EDGE[o.wall]);   // 뺀 방의 벽에 있던 것은 지움
  S.openings.forEach(clampOpening);
  S.parts.forEach(clampPart); S.items.forEach(clampInside);
  const dx = (-mx - (S.room.w - W0) / 2) / 100, dz = (-mz - (S.room.d - D0) / 2) / 100;
  for (const [c, t] of [[ortho, ctlT], [persp, ctl3]]) { c.position.x += dx; c.position.z += dz; t.target.x += dx; t.target.z += dz; t.update(); }
  if (!S.parts.some(p => p.id === selPart)) { selPart = null; $('partPanel').classList.add('hidden'); }
  if (!S.openings.some(o => o.id === selOpen)) { selOpen = null; $('openPanel').classList.add('hidden'); }
  const top0 = ortho.top;
  clearTapes(); buildRoom();
  if (ortho.top !== top0) { ortho.zoom *= ortho.top / top0; ortho.updateProjectionMatrix(); }  // 위에서 보기 크기도 그대로
  if (opt.items) rebuildAll(); else S.items.forEach(syncItem);
  fillRoom(); refresh();
  if (fitted) toast(`${opt.fit.name}을 옆 방 사이 벽에 맞췄어요 · ${mm(opt.fit.w)}×${mm(opt.fit.d)}`);
}
// 방 사이 벽(rj) 위에 단 문·창문 (두 방 어느 쪽 변에 단 것이든): 그 벽 길이 방향 자리 s0..s1(cm)
function partOps(pt) {
  if (!pt.rj) return [];
  const out = [];
  for (const o of S.openings) {
    const e = EDGE[o.wall]; if (!e || e.horiz !== (pt.axis === 'h')) continue;
    const c = e.horiz ? e.A[1] : e.A[0]; if (c < pt.at - 1 || c > pt.at + pt.t + 1) continue;
    const s0 = (e.horiz ? e.A[0] : e.A[1]) + o.off, m = s0 + o.w / 2;
    if (m < pt.a0 || m > pt.a0 + pt.len) continue;
    out.push({ o, e, s0: Math.max(s0, pt.a0), s1: Math.min(s0 + o.w, pt.a0 + pt.len) });
  }
  return out;
}
// 칸막이 벽이 차지하는 자리 (문 구멍·바닥까지 뚫린 문·샷시 자리는 비움)
function partRects(pt) {
  const holes = (pt.dw > 0 ? [[pt.a0 + pt.doff, pt.a0 + pt.doff + pt.dw]] : []).concat(partOps(pt).filter(r => PASS.includes(r.o.type)).map(r => [r.s0, r.s1])).sort((u, v) => u[0] - v[0]);
  const rs = [], segs = []; let at = pt.a0;
  for (const [h0, h1] of holes) { segs.push([at, h0]); at = Math.max(at, h1); }
  segs.push([at, pt.a0 + pt.len]);
  for (const [s, e] of segs) if (e - s > 0.5) rs.push(pt.axis === 'v' ? { x0: pt.at, x1: pt.at + pt.t, z0: s, z1: e } : { x0: s, x1: e, z0: pt.at, z1: pt.at + pt.t });
  return rs;
}
function clampPart(pt) {
  const v = pt.axis === 'v', span = v ? S.room.d : S.room.w, across = v ? S.room.w : S.room.d;
  pt.t = clamp(pt.t || 10, 5, 40); pt.len = clamp(pt.len, 20, span); pt.a0 = clamp(pt.a0, 0, span - pt.len); pt.at = clamp(pt.at, 0, across - pt.t);
  pt.dw = clamp(pt.dw || 0, 0, pt.len - 10); if (pt.dw > 0 && pt.dw < 30) pt.dw = Math.min(30, pt.len - 10);
  if (pt.doff == null || isNaN(pt.doff)) pt.doff = (pt.len - pt.dw) / 2;
  pt.doff = clamp(pt.doff, 0, pt.len - pt.dw); pt.dh = clamp(pt.dh || 210, 100, hMax());
  // 문짝: dk 'door'면 달림(없으면 빈 문 구멍), dside 1이면 at이 커지는 쪽(오른쪽·앞쪽 칸)으로 열림, dlo면 경첩이 벽 시작 끝 쪽
  if (pt.dside !== -1) pt.dside = 1; pt.dlo = pt.dlo !== false;
  if (pt.dk !== 'door') delete pt.dk;
  if (pt.dd !== true || !pt.dk) delete pt.dd;  // 양문: 문짝 둘이 가운데에서 만남 (경첩은 양 끝)
}
// 칸막이 벽 좌표: a = 벽 길이 방향, c = 벽을 가로지르는 방향 (세로 벽이면 a=z, c=x)
const pXZ = (pt, a, c) => (pt.axis === 'v' ? [c, a] : [a, c]);
const pAC = (pt, p) => (pt.axis === 'v' ? [p[1], p[0]] : [p[0], p[1]]);
const pSpan = pt => (pt.axis === 'v' ? S.room.d : S.room.w);
const pLeaf = pt => pt.dw > 0 && pt.dk === 'door';
// 칸막이 문이 열리는 자리 (가구가 막으면 안 되는 자리)
function partZone(pt) {
  if (!pLeaf(pt)) return null;
  const a0 = pt.a0 + pt.doff, a1 = a0 + pt.dw, cs = pt.dside > 0 ? pt.at + pt.t : pt.at, c1 = cs + pt.dside * (pt.dd ? pt.dw / 2 : pt.dw);
  const [x0, z0] = pXZ(pt, a0, Math.min(cs, c1)), [x1, z1] = pXZ(pt, a1, Math.max(cs, c1));
  return { type: 'box', x: (x0 + x1) / 2, z: (z0 + z1) / 2, w: x1 - x0, d: z1 - z0, h: 9999, y: 0, rot: 0 };
}
// 열리는 방향 이름: 세로 벽은 왼쪽·오른쪽 칸, 가로 벽은 뒤쪽·앞쪽 칸
function partSwingName(pt) {
  const v = pt.axis === 'v';
  if (pt.dd) return `${pt.dside > 0 ? (v ? '오른쪽' : '앞쪽') : (v ? '왼쪽' : '뒤쪽')} 칸으로 (양문)`;
  return `${pt.dside > 0 ? (v ? '오른쪽' : '앞쪽') : (v ? '왼쪽' : '뒤쪽')} 칸으로 · 경첩 ${pt.dlo ? (v ? '뒤쪽' : '왼쪽') : (v ? '앞쪽' : '오른쪽')}`;
}
const rectItem = r => ({ type: 'box', x: (r.x0 + r.x1) / 2, z: (r.z0 + r.z1) / 2, w: r.x1 - r.x0, d: r.z1 - r.z0, h: 9999, y: 0, rot: 0 });
// 벽 두께만큼 떨어져 마주 보는 두 방: 서로 바깥 벽이 같은 자리에 겹쳐 섬 → 한쪽에 단 문·창문은 다른 쪽 벽에도 구멍 [문·창문, 이 변에서의 off, true]
const lineOf = e => (e.horiz ? e.A[1] : e.A[0]), startOf = e => (e.horiz ? e.A[0] : e.A[1]);
function facingOps(e) {
  const out = [], nn = e.horiz ? e.n[1] : e.n[0];
  for (const f of EDGES) {
    if (f.room === e.room || f.horiz !== e.horiz || (f.horiz ? f.n[1] : f.n[0]) !== -nn || Math.abs(lineOf(f) - (lineOf(e) - nn * WALL_T)) > 0.5) continue;
    for (const o of S.openings) if (o.wall === f.key && exposedAt(f, o.off + o.w / 2)) out.push([o, startOf(f) + o.off - startOf(e), true]);
  }
  return out;
}
// 걷기·가구 막힘: 방 밖 빈 곳은 막되, 바깥 벽에 단 문 바로 바깥(벽 두께)은 비움 (벽 두께만큼 떨어진 옆 방으로 문으로 지나감)
function solidCuts() {
  let rs = cutRects();
  for (const o of S.openings) {
    if (!PASS.includes(o.type)) continue;
    const e = EDGE[o.wall]; if (!e || !exposedAt(e, o.off + o.w / 2)) continue;
    const a0 = startOf(e) + o.off, a1 = a0 + o.w, l = lineOf(e), nn = e.horiz ? e.n[1] : e.n[0], c0 = Math.min(l, l - nn * WALL_T), c1 = Math.max(l, l - nn * WALL_T);
    const h = e.horiz ? { x0: a0, x1: a1, z0: c0, z1: c1 } : { x0: c0, x1: c1, z0: a0, z1: a1 };
    rs = rs.flatMap(r => {
      if (h.x1 <= r.x0 || h.x0 >= r.x1 || h.z1 <= r.z0 || h.z0 >= r.z1) return [r];
      return [{ ...r, z1: h.z0 }, { ...r, z0: h.z1 }, { x0: r.x0, x1: h.x0, z0: Math.max(r.z0, h.z0), z1: Math.min(r.z1, h.z1) }, { x0: h.x1, x1: r.x1, z0: Math.max(r.z0, h.z0), z1: Math.min(r.z1, h.z1) }]
        .filter(u => u.x1 - u.x0 > 0.01 && u.z1 - u.z0 > 0.01);
    });
  }
  return rs;
}
const solids = () => [...solidCuts(), ...S.parts.flatMap(partRects)];
const hitRect = (it, r) => sat(corners(it), corners(rectItem(r)));
const partHit = it => !isFlat(it) && !isSoft(it) && S.parts.flatMap(partRects).some(r => hitRect(it, r));

// ───────── three.js 기본 ─────────
const stage = document.getElementById('stage');
const renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.0;
stage.appendChild(renderer.domElement);
const labelR = new CSS2DRenderer();
labelR.domElement.className = 'labels';
stage.appendChild(labelR.domElement);

const scene = new THREE.Scene();
scene.background = new THREE.Color('#dfe7ee');  // applyLook에서 하늘로 바꿈
const fog = new THREE.Fog('#dfe7ee', 18, 45);
scene.fog = fog;
const persp = new THREE.PerspectiveCamera(40, 1, 0.05, 120);
const ortho = new THREE.OrthographicCamera(-5, 5, 5, -5, 0.1, 100);
ortho.up.set(0, 0, -1);
ortho.position.set(0, 30, 0);

const hemi = new THREE.HemisphereLight('#fff6ea', '#b8a68c', 1.5);
scene.add(hemi);
const sun = new THREE.DirectionalLight('#fff3e0', 2.4);
sun.castShadow = true;
sun.shadow.mapSize.set(2048, 2048);
sun.shadow.bias = -0.0004;
sun.shadow.normalBias = 0.02;
sun.shadow.radius = 4;
scene.add(sun, sun.target);
const fill = new THREE.DirectionalLight('#dbe8ff', 0.5);
fill.position.set(4, 3, -5);
scene.add(fill);
// ───────── 기본 그래픽 꾸미기: 하늘·반사광·구석 그림자(AO)·빛 번짐(bloom) ─────────
function canvasTex(w, h, paint, repeat) {
  const cv = document.createElement('canvas'); cv.width = w; cv.height = h; paint(cv.getContext('2d'), w, h);
  const t = new THREE.CanvasTexture(cv); t.colorSpace = THREE.SRGBColorSpace;
  if (repeat) { t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = renderer.capabilities.getMaxAnisotropy(); }
  return t;
}
const skyTex = canvasTex(4, 512, (g, w, h) => {
  const gr = g.createLinearGradient(0, 0, 0, h);
  gr.addColorStop(0, '#5aa3e8'); gr.addColorStop(0.55, '#a9d3f5'); gr.addColorStop(0.8, '#fbe3c8'); gr.addColorStop(1, '#f6d2a8');
  g.fillStyle = gr; g.fillRect(0, 0, w, h);
});
const grassTex = canvasTex(512, 512, (g, w, h) => {
  const R = rng(11); g.fillStyle = '#7fae5b'; g.fillRect(0, 0, w, h);
  for (let i = 0; i < 9000; i++) { g.fillStyle = `hsla(${90 + R() * 30},${40 + R() * 25}%,${32 + R() * 22}%,${0.25 + R() * 0.4})`; g.fillRect(R() * w, R() * h, 2, 3 + R() * 4); }
  for (let i = 0; i < 40; i++) { g.fillStyle = ['#f7f3a1', '#ffffff', '#f4b6c8'][i % 3]; g.beginPath(); g.arc(R() * w, R() * h, 2.2, 0, 7); g.fill(); }
}, true);
const tvTex = canvasTex(256, 144, (g, w, h) => {
  const gr = g.createLinearGradient(0, 0, 0, h); gr.addColorStop(0, '#3b82f6'); gr.addColorStop(1, '#fbbf77');
  g.fillStyle = gr; g.fillRect(0, 0, w, h);
  g.fillStyle = '#fff4d6'; g.beginPath(); g.arc(w * 0.72, h * 0.42, 16, 0, 7); g.fill();
  g.fillStyle = '#2f6f4f'; g.beginPath(); g.moveTo(0, h); g.lineTo(0, h * 0.7); g.quadraticCurveTo(w * 0.3, h * 0.45, w * 0.55, h * 0.72); g.quadraticCurveTo(w * 0.8, h * 0.55, w, h * 0.68); g.lineTo(w, h); g.fill();
  g.fillStyle = '#245a40'; g.beginPath(); g.moveTo(0, h); g.lineTo(0, h * 0.85); g.quadraticCurveTo(w * 0.5, h * 0.7, w, h * 0.9); g.lineTo(w, h); g.fill();
});
const pmrem = new THREE.PMREMGenerator(renderer);
const envTex = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
const composer = new EffectComposer(renderer);
composer.setPixelRatio(Math.min(devicePixelRatio, 1.5));
const renderPass = new RenderPass(scene, persp);
const bloom = new UnrealBloomPass(new THREE.Vector2(2, 2), 0.22, 0.5, 1.6);
composer.addPass(renderPass); composer.addPass(bloom); composer.addPass(new OutputPass());
// 가구 밑 부드러운 바닥 그림자 (구석 그림자 효과 대신)
const blobTex = canvasTex(128, 128, (g, w, h) => { g.fillStyle = '#000'; g.fillRect(0, 0, w, h); g.filter = 'blur(10px)'; g.fillStyle = '#fff'; g.beginPath(); g.roundRect(22, 22, w - 44, h - 44, 14); g.fill(); });
blobTex.colorSpace = THREE.NoColorSpace;

// ───────── 바깥 풍경: 나무·덤불 (S.outside에 저장, 위치는 방과 같은 cm 좌표 — 방 밖이라 음수이거나 방 크기보다 큼) ─────────
const OUT_NAME = { pine: '뾰족한 나무', round: '둥근 나무', bush: '덤불' };
const OUT_LEAF = ['#5f9e4a', '#4f8a3e', '#77b356', '#8bbf5a'];
const outR = o => (o.kind === 'bush' ? 32 : 85) * o.s;    // 고리·비켜 두기 반지름 (cm)
const outH = o => (o.kind === 'bush' ? 0.45 : o.kind === 'pine' ? 2.35 : 2.6) * o.s;  // 이름표 높이 (m)
// 처음 풍경: 예전에 늘 그리던 그대로 (같은 난수 순서)
function defaultOutside() {
  computeEdges();
  const R = rng(42), W = S.room.w / 100, D = S.room.d / 100, t = 0.12, out = [];
  const cx = v => Math.round((v + W / 2) * 1000) / 10, cz = v => Math.round((v + D / 2) * 1000) / 10;
  const tree = (x, z, s) => { const c = Math.floor(R() * 4), kind = R() < 0.4 ? 'pine' : 'round'; out.push({ id: S.nextId++, kind, x: cx(x), z: cz(z), s: Math.round(s * 100) / 100, rot: Math.round(R() * 360), c }); };
  const bush = (x, z, s) => { const c = Math.floor(R() * 4); for (let i = 0; i < 9; i++) R(); out.push({ id: S.nextId++, kind: 'bush', x: cx(x), z: cz(z), s: Math.round(s * 100) / 100, rot: 0, c }); };
  for (let i = 0; i < 6; i++) tree(-W / 2 - 1 + R() * (W + 2), -D / 2 - t - 2.4 - R() * 3, 0.9 + R() * 0.5);
  for (let i = 0; i < 4; i++) tree(-W / 2 - t - 2.4 - R() * 3, -D / 2 + R() * D, 0.9 + R() * 0.5);
  tree(-W / 2 - 3.5, -D / 2 - 3.5, 1.4);
  // 덤불: 뒷벽·왼쪽 벽 바깥, 문 앞은 비움
  const freeAt = (wall, a) => !S.openings.some(o => { const e = EDGE[o.wall]; if (o.wall !== wall || !e || o.type === 'window') return false; const s0 = (e.horiz ? e.A[0] : e.A[1]) + o.off; return a > s0 - 40 && a < s0 + o.w + 40; });
  for (let a = 30; a < S.room.w - 20; a += 70 + R() * 40) if (freeAt('back', a)) bush(-W / 2 + a / 100, -D / 2 - t - 0.35, 0.9 + R() * 0.4);
  for (let a = 30; a < S.room.d - 20; a += 70 + R() * 40) if (freeAt('left', a)) bush(-W / 2 - t - 0.35, -D / 2 + a / 100, 0.9 + R() * 0.4);
  return out;
}
function ensureOutside() { if (!Array.isArray(S.outside)) S.outside = defaultOutside(); }
// 방(벽 포함) 안으로는 못 들어가게, 잔디 밖으로도 못 나가게
function clampOut(o) {
  const r = o.kind === 'bush' ? 20 * o.s : 45 * o.s, x0 = -12 - r, x1 = S.room.w + 12 + r, z0 = -12 - r, z1 = S.room.d + 12 + r;
  if (o.x > x0 && o.x < x1 && o.z > z0 && o.z < z1) {
    const d = [[o.x - x0, 'x', x0], [x1 - o.x, 'x', x1], [o.z - z0, 'z', z0], [z1 - o.z, 'z', z1]].sort((a, b) => a[0] - b[0])[0];
    o[d[1]] = d[2];
  }
  const L = 3800, r1 = v => Math.round(v * 10) / 10;  // 0.1cm로 끊음 (서버도 소수 둘째 자리까지만 둠)
  o.x = r1(clamp(o.x, S.room.w / 2 - L, S.room.w / 2 + L)); o.z = r1(clamp(o.z, S.room.d / 2 - L, S.room.d / 2 + L));
}
const outG = new THREE.Group(); scene.add(outG);
const outMeshes = new Map();
let outRing = null;
function buildOutside() {
  ensureOutside();
  disposeTree(outG); outG.clear(); outMeshes.clear(); outRing = null;
  const leafs = OUT_LEAF.map(c => new THREE.MeshStandardMaterial({ color: c, roughness: 0.85, flatShading: true }));
  const bark = M('#7a5a3e', 0.9);
  for (const o of S.outside) {
    if (o.x > 0 && o.x < S.room.w && o.z > 0 && o.z < S.room.d) clampOut(o);  // 방을 넓혀서 안에 들어온 것은 밖으로
    const g = new THREE.Group(), s = o.s, leaf = leafs[o.c] || leafs[0];
    if (o.kind === 'pine') {
      const tr = new THREE.Mesh(new THREE.CylinderGeometry(0.07 * s, 0.1 * s, 0.6 * s, 7), bark); tr.position.y = 0.3 * s; g.add(tr);
      for (let i = 0; i < 3; i++) { const c = new THREE.Mesh(new THREE.ConeGeometry((0.9 - i * 0.22) * s, 1.1 * s, 8), leaf); c.position.y = (0.9 + i * 0.55) * s; g.add(c); }
    } else if (o.kind === 'round') {
      const tr = new THREE.Mesh(new THREE.CylinderGeometry(0.08 * s, 0.13 * s, 1.3 * s, 7), bark); tr.position.y = 0.65 * s; g.add(tr);
      for (const [dx, dy, dz, r] of [[0, 1.75, 0, 0.75], [-0.4, 1.45, 0.2, 0.55], [0.42, 1.5, -0.15, 0.55], [0.05, 2.2, 0.05, 0.5]]) {
        const b = new THREE.Mesh(new THREE.IcosahedronGeometry(r * s, 1), leaf); b.position.set(dx * s, dy * s, dz * s); g.add(b);
      }
    } else {
      const R = rng(o.id * 7 + 1);
      for (let i = 0; i < 3; i++) { const b = new THREE.Mesh(new THREE.IcosahedronGeometry((0.28 + R() * 0.12) * s, 1), leaf); b.position.set((R() - 0.5) * 0.4 * s, 0.18 * s, (R() - 0.5) * 0.3 * s); b.scale.y = 0.8; g.add(b); }
    }
    g.traverse(m => { if (m.isMesh) { m.castShadow = true; m.userData.outId = o.id; } });
    g.position.set(SX(o.x), 0, SZ(o.z)); g.rotation.y = o.rot * Math.PI / 180;
    outG.add(g); outMeshes.set(o.id, g);
  }
  const t = selT();
  if (t) {
    const r = outR(t) / 100;
    outRing = new THREE.Mesh(new THREE.RingGeometry(r - 0.025, r, 64), new THREE.MeshBasicMaterial({ color: '#2563EB', transparent: true, opacity: 0.85, depthTest: false, side: THREE.DoubleSide }));
    outRing.rotation.x = -Math.PI / 2; outRing.renderOrder = 7; outRing.position.set(SX(t.x), 0.02, SZ(t.z)); outG.add(outRing);
  }
  $('outCnt').textContent = `${S.outside.length}개`; updTabCounts();
}
function syncOut(o) {
  const g = outMeshes.get(o.id); if (g) g.position.set(SX(o.x), 0, SZ(o.z));
  if (outRing && o.id === selOut) outRing.position.set(SX(o.x), 0.02, SZ(o.z));
}
// 나무를 가리키는지: 벽이 앞에 있으면 아님
function pickOut() {
  const h = ray.intersectObjects(outG.children, true).find(x => x.object.userData.outId);
  if (!h) return null;
  for (const w of ray.intersectObjects(roomG.children, true)) {
    if (w.distance >= h.distance) break;
    let o = w.object, vis = true; while (o) { if (o.visible === false) vis = false; o = o.parent; }
    if (vis && w.object.isMesh && !w.object.userData.ground && w.object.material && w.object.material.opacity !== 0) return null;
  }
  return S.outside.find(o => o.id === h.object.userData.outId) || null;
}

// ───────── 빛·하늘 ─────────
function applyLook() {
  fog.color.set('#f3e4d2');
  scene.background = skyTex;
  scene.environment = envTex; scene.environmentIntensity = 0.55;
  hemi.color.set('#d6ebff'); hemi.groundColor.set('#c7a27a');
  sun.color.set('#ffe0b5');
  scene.fog = view === 'top' ? null : fog;  // 위에서 보기는 카메라가 멀어 안개가 끼면 색이 바래 보임
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = view === 'top' ? 0.8 : 0.9;
  if (renderer.shadowMap.type !== THREE.PCFSoftShadowMap) { renderer.shadowMap.type = THREE.PCFSoftShadowMap; renderer.shadowMap.needsUpdate = true; }
  hemi.intensity = 0.8; sun.intensity = view === 'top' ? 1.6 : 2.3;
}
function draw() {
  if (view !== 'top') composer.render();  // 3D: 빛 번짐
  else renderer.render(scene, cam());
}


const M = (color, rough = 0.8, metal = 0) => new THREE.MeshStandardMaterial({ color, roughness: rough, metalness: metal });
const shade = (c, l) => new THREE.Color(c).offsetHSL(0, 0, l);
function rb(g, w, h, d, mat, x, y, z, r = 0.02) {
  w = Math.max(w, 0.002); h = Math.max(h, 0.002); d = Math.max(d, 0.002);
  const rr = Math.max(0.0005, Math.min(r, w / 2 - 0.0005, h / 2 - 0.0005, d / 2 - 0.0005));
  const m = new THREE.Mesh(new RoundedBoxGeometry(w, h, d, 3, rr), mat);
  m.position.set(x, y, z); g.add(m); return m;
}
function bx(g, w, h, d, mat, x, y, z) {
  const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mat); m.position.set(x, y, z); g.add(m); return m;
}
function rng(seed) { let s = (seed >>> 0) || 1; return () => (s = (Math.imul(s, 1664525) + 1013904223) >>> 0) / 4294967296; }

// ───────── 가구 모양 (치수 m, 앞면 = +z, 바닥 중심 = 원점) ─────────
const B = {
  bed(g, w, d, h, c) {
    const fb = Math.min(0.28, h * 0.3), mh = Math.min(0.22, h * 0.25), hb = Math.min(0.08, d * 0.1), top = fb + mh;
    const dark = shade(c, -0.22);
    rb(g, w, fb, d, M(dark, 0.7), 0, fb / 2, 0, 0.02);
    rb(g, w - 0.06, mh, d - hb - 0.05, M('#f6f3ec', 0.95), 0, fb + mh / 2, hb / 2, 0.06);
    rb(g, w, h, hb, M(dark, 0.75), 0, h / 2, -d / 2 + hb / 2, 0.035);
    const bl = (d - hb) * 0.62;
    rb(g, w - 0.03, 0.07, bl, M(c, 0.95), 0, top + 0.015, d / 2 - bl / 2 - 0.015, 0.035);
    const n = w >= 1.1 ? 2 : 1, pw = Math.min(0.6, (w - 0.15) / n - 0.05);
    for (let i = 0; i < n; i++) rb(g, pw, 0.13, 0.34, M('#ffffff', 0.95), n === 1 ? 0 : (i ? 1 : -1) * w / 4, top + 0.06, -d / 2 + hb + 0.22, 0.06);
  },
  sofa(g, w, d, h, c) {
    const leg = 0.05, sh = Math.min(0.44, h * 0.55), aw = Math.min(0.17, w * 0.12), bd = Math.min(0.2, d * 0.28);
    const armH = Math.min(h, sh + 0.17), baseTop = sh - 0.12, iw = w - 2 * aw;
    const fab = M(c, 0.95), fabD = M(shade(c, -0.07), 0.95), wood = M('#5b4636', 0.6);
    rb(g, w, baseTop - leg, d, fabD, 0, leg + (baseTop - leg) / 2, 0, 0.03);
    const n = iw > 1.3 ? 3 : iw > 0.7 ? 2 : 1, cw = iw / n;
    for (let i = 0; i < n; i++) rb(g, cw - 0.015, 0.13, d - bd - 0.02, fab, -iw / 2 + cw * (i + 0.5), baseTop + 0.065, bd / 2 + 0.01, 0.05);
    rb(g, iw, h - leg, bd, fabD, 0, leg + (h - leg) / 2, -d / 2 + bd / 2, 0.06);
    for (const s of [-1, 1]) rb(g, aw, armH - leg, d, fab, s * (w / 2 - aw / 2), leg + (armH - leg) / 2, 0, 0.06);
    for (const sx of [-1, 1]) for (const sz of [-1, 1]) bx(g, 0.04, leg, 0.04, wood, sx * (w / 2 - 0.06), leg / 2, sz * (d / 2 - 0.06));
  },
  table(g, w, d, h, c, desk) {
    const t = 0.035, lw = 0.045, wood = M(c, 0.55), leg = M(shade(c, -0.15), 0.6);
    rb(g, w, t, d, wood, 0, h - t / 2, 0, 0.012);
    const ix = w / 2 - 0.04 - lw / 2, iz = d / 2 - 0.04 - lw / 2;
    for (const sx of [-1, 1]) for (const sz of [-1, 1]) rb(g, lw, h - t, lw, leg, sx * ix, (h - t) / 2, sz * iz, 0.008);
    if (desk) {
      const dw = Math.min(0.42, w * 0.33), dx = w / 2 - 0.04 - lw - dw / 2 - 0.01;
      rb(g, dw, 0.14, d - 0.1, wood, dx, h - t - 0.07, 0, 0.01);
      for (const s of [-1, 1]) rb(g, 0.1, 0.015, 0.02, M('#9aa3ad', 0.3, 0.8), dx, h - t - 0.07, s * (d / 2 - 0.05 + 0.012), 0.006);
    }
  },
  desk(g, w, d, h, c) { B.table(g, w, d, h, c, true); },
  chair(g, w, d, h, c) {
    const sh = Math.min(0.46, h * 0.55), wood = M(c, 0.7), leg = M(shade(c, -0.2), 0.6), lw = 0.035;
    rb(g, w, 0.05, d, wood, 0, sh - 0.025, 0, 0.015);
    for (const sx of [-1, 1]) for (const sz of [-1, 1]) rb(g, lw, sh - 0.05, lw, leg, sx * (w / 2 - 0.03), (sh - 0.05) / 2, sz * (d / 2 - 0.03), 0.006);
    rb(g, w, (h - sh) * 0.55, 0.035, wood, 0, h - (h - sh) * 0.275, -d / 2 + 0.03, 0.012);
    for (const s of [-1, 1]) rb(g, lw, h - sh, lw, leg, s * (w / 2 - 0.03), sh + (h - sh) / 2 - 0.01, -d / 2 + 0.03, 0.006);
  },
  wardrobe(g, w, d, h, c) {
    const body = M(c, 0.65), seam = M('#6d6257', 0.8), metal = M('#a7adb5', 0.3, 0.8);
    rb(g, w, h - 0.06, d, body, 0, 0.06 + (h - 0.06) / 2, 0, 0.012);
    bx(g, w - 0.04, 0.06, d - 0.04, M(shade(c, -0.3), 0.8), 0, 0.03, 0);
    const n = w > 1.5 ? 3 : w > 0.75 ? 2 : 1;
    for (let i = 1; i < n; i++) {
      const x = -w / 2 + w * i / n;
      bx(g, 0.006, h - 0.12, 0.004, seam, x, 0.06 + (h - 0.06) / 2, d / 2 + 0.001);
      for (const s of [-1, 1]) rb(g, 0.02, 0.26, 0.02, metal, x + s * 0.04, h * 0.55, d / 2 + 0.012, 0.006);
    }
    if (n === 1) rb(g, 0.02, 0.26, 0.02, metal, w / 2 - 0.06, h * 0.55, d / 2 + 0.012, 0.006);
  },
  shelf(g, w, d, h, c, id) {
    const t = 0.025, wood = M(c, 0.6), R = rng(id * 97 + 13), n = Math.max(2, Math.round(h / 0.36)), iw = w - 2 * t;
    for (const s of [-1, 1]) rb(g, t, h, d, wood, s * (w / 2 - t / 2), h / 2, 0, 0.006);
    bx(g, iw, h, 0.01, M(shade(c, -0.15), 0.8), 0, h / 2, -d / 2 + 0.005);
    const step = (h - t) / n;
    for (let i = 0; i <= n; i++) bx(g, iw, t, d, wood, 0, t / 2 + i * step, 0);
    for (let i = 0; i < n; i++) {
      const gap = step - t, y0 = t + i * step; let x = -iw / 2 + 0.01;
      while (x < iw / 2 - 0.04) {
        if (R() < 0.18) { x += 0.06 + R() * 0.1; continue; }
        const bw = 0.018 + R() * 0.028, bh = gap * (0.55 + R() * 0.35);
        const col = new THREE.Color().setHSL(R(), 0.45 + R() * 0.3, 0.38 + R() * 0.25);
        bx(g, bw, bh, d * 0.72, M(col, 0.85), x + bw / 2, y0 + bh / 2, d * 0.1);
        x += bw + 0.003;
      }
    }
  },
  // 시스템 선반: 뒤쪽 레일·앞 기둥, 칸 종류(it.mode)에 따라 선반 / 옷봉(옷) / 위 선반+옷봉+아래 선반
  syshelf(g, w, d, h, c, id, it) {
    const mode = it?.mode || 'shelf', R = rng(id * 131 + 7), t = 0.02, iw = w - 0.03;
    const post = M('#3a3d42', 0.45, 0.6), board = M(c, 0.6);
    for (const sx of [-1, 1]) {
      bx(g, 0.022, h, 0.022, post, sx * (w / 2 - 0.011), h / 2, -d / 2 + 0.011);
      bx(g, 0.022, h, 0.022, post, sx * (w / 2 - 0.011), h / 2, d / 2 - 0.011);
    }
    const shelfAt = y => rb(g, iw, t, d - 0.01, board, 0, y, 0, 0.004);
    const goods = (y0, gap) => {  // 선반 위 상자·통
      let x = -iw / 2 + 0.02;
      while (x < iw / 2 - 0.08) {
        if (R() < 0.25) { x += 0.05 + R() * 0.08; continue; }
        const bw = 0.07 + R() * 0.12, bh = Math.min(gap - 0.03, 0.08 + R() * 0.18), col = new THREE.Color().setHSL(R(), 0.25 + R() * 0.3, 0.55 + R() * 0.25);
        if (x + bw > iw / 2 - 0.02) break;
        rb(g, bw, bh, d * (0.5 + R() * 0.3), M(col, 0.8), x + bw / 2, y0 + bh / 2, 0, 0.01);
        x += bw + 0.015;
      }
    };
    const clothes = (yTop, len) => {  // 옷봉과 걸린 옷
      bx(g, iw, 0.02, 0.02, M('#a7adb5', 0.3, 0.8), 0, yTop, 0);
      let x = -iw / 2 + 0.04;
      while (x < iw / 2 - 0.04) {
        if (R() < 0.15) { x += 0.06; continue; }
        const l = len * (0.6 + R() * 0.4), col = new THREE.Color().setHSL(R(), 0.2 + R() * 0.4, 0.3 + R() * 0.4);
        rb(g, 0.035, l, d * 0.78, M(col, 0.95), x, yTop - 0.03 - l / 2, 0, 0.012);
        x += 0.045 + R() * 0.03;
      }
    };
    if (mode === 'rod') {
      shelfAt(h - t / 2); shelfAt(0.08);
      clothes(h - 0.1, Math.min(1.1, h - 0.35));
    } else if (mode === 'mix') {
      const mid = Math.max(0.5, h * 0.42);
      shelfAt(h - t / 2); shelfAt(mid); shelfAt(0.08);
      clothes(h - 0.1, Math.min(0.9, h - 0.1 - mid - 0.12));
      goods(0.08 + t / 2, mid - 0.08 - t);
    } else {
      const n = Math.max(2, Math.round(h / 0.42)), step = (h - 0.08 - t / 2) / n;
      for (let i = 0; i <= n; i++) shelfAt(0.08 + i * step);
      for (let i = 0; i < n; i++) goods(0.08 + i * step + t / 2, step - t);
    }
  },
  // 주방 아래장 몸통 (걸레받이·문짝 나눔·손잡이), 위에 상판은 따로
  kbase(g, w, d, h, c, top = true) {
    const body = M(c, 0.5), seam = M(shade(c, -0.25), 0.8), metal = M('#a7adb5', 0.3, 0.8), kick = 0.1, tt = top ? 0.03 : 0;
    bx(g, w - 0.01, kick, d - 0.06, M('#4a4743', 0.8), 0, kick / 2, -0.03);
    rb(g, w - 0.004, h - kick - tt, d - 0.02, body, 0, kick + (h - kick - tt) / 2, -0.01, 0.006);
    const n = Math.max(1, Math.round(w / 0.45));
    for (let i = 0; i < n; i++) {
      const cx = -w / 2 + w * (i + 0.5) / n;
      if (i) bx(g, 0.004, h - kick - tt - 0.02, 0.004, seam, -w / 2 + w * i / n, kick + (h - kick - tt) / 2, d / 2 - 0.009);
      bx(g, Math.min(0.2, w / n - 0.1), 0.012, 0.015, metal, cx, h - tt - 0.06, d / 2 - 0.004);
    }
    if (top) rb(g, w, tt, d, M('#d9d6cf', 0.35), 0, h - tt / 2, 0, 0.004);
  },
  sink(g, w, d, h, c) {
    B.kbase(g, w, d, h, c);
    const steel = M('#c3c8ce', 0.25, 0.9), dark = M('#2c2c2a', 0.4, 0.3);
    const sw = Math.min(0.75, w * 0.42), sx = -w / 2 + Math.max(0.08, w * 0.08) + sw / 2;  // 개수대는 왼쪽, 쿡탑은 오른쪽
    bx(g, sw, 0.006, d * 0.68, steel, sx, h + 0.001, 0.02);
    bx(g, sw - 0.04, 0.004, d * 0.6, M('#8a9097', 0.3, 0.8), sx, h + 0.003, 0.02);
    const fx = sx, fz = -d / 2 + 0.06;  // 수전
    bx(g, 0.03, 0.28, 0.03, steel, fx, h + 0.14, fz);
    bx(g, 0.025, 0.025, 0.2, steel, fx, h + 0.27, fz + 0.09);
    const cw = Math.min(0.6, w - sw - 0.25);
    if (cw > 0.35) {
      const cxp = w / 2 - Math.max(0.08, w * 0.06) - cw / 2;
      bx(g, cw, 0.008, d * 0.85, dark, cxp, h + 0.004, 0);
      for (const [ox, oz, r] of [[-0.13, -0.1, 0.09], [0.13, -0.1, 0.07], [-0.13, 0.12, 0.07], [0.13, 0.12, 0.09]]) {
        const ring = new THREE.Mesh(new THREE.TorusGeometry(r * (cw / 0.6), 0.004, 6, 24), M('#6b6b68', 0.5));
        ring.rotation.x = -Math.PI / 2; ring.position.set(cxp + ox * (cw / 0.6), h + 0.009, oz * (d / 0.6)); g.add(ring);
      }
    }
  },
  kcab(g, w, d, h, c, id, it) {
    const mode = it?.mode || 'low';
    if (mode === 'low') { B.kbase(g, w, d, h, c); return; }
    const body = M(c, 0.5), seam = M(shade(c, -0.25), 0.8), metal = M('#a7adb5', 0.3, 0.8);
    rb(g, w - 0.004, h, d, body, 0, h / 2, 0, 0.006);
    const n = Math.max(1, Math.round(w / 0.45));
    for (let i = 1; i < n; i++) bx(g, 0.004, h - 0.02, 0.004, seam, -w / 2 + w * i / n, h / 2, d / 2 + 0.001);
    if (mode === 'tall') bx(g, w - 0.02, 0.004, 0.004, seam, 0, Math.min(h * 0.45, 0.9), d / 2 + 0.001);
    for (let i = 0; i < n; i++) {
      const cx = -w / 2 + w * (i + 0.5) / n + (w / n) * 0.3;
      bx(g, 0.012, mode === 'upper' ? 0.12 : 0.25, 0.015, metal, cx, mode === 'upper' ? 0.1 : h * 0.5, d / 2 + 0.008);
    }
  },
  island(g, w, d, h, c) {
    const over = Math.min(0.3, d * 0.35), bd = d - over;  // 뒤쪽(-z)은 수납장, 앞쪽(+z)은 상판만 튀어나와 의자 자리
    const sub = new THREE.Group(); g.add(sub);
    B.kbase(sub, w - 0.02, bd, h - 0.04, c, false);
    sub.rotation.y = Math.PI; sub.position.z = -d / 2 + bd / 2;
    rb(g, w, 0.04, d, M('#d9d6cf', 0.35), 0, h - 0.02, 0, 0.006);
  },
  // 변기: 뒤(-z) 물탱크, 앞으로 둥근 변기와 덮인 뚜껑
  wc(g, w, d, h, c) {
    const por = M(c, 0.2), ell = (rx, rz, hh, mat, y, z) => {
      const m = new THREE.Mesh(new THREE.CylinderGeometry(1, 1, hh, 32), mat); m.scale.set(rx, 1, rz); m.position.set(0, y, z); g.add(m); return m;
    };
    const tk = Math.min(0.2, d * 0.3), bh = Math.min(0.42, h * 0.55);
    rb(g, w, h - bh + 0.02, tk, por, 0, bh - 0.02 + (h - bh + 0.02) / 2, -d / 2 + tk / 2, 0.02);
    bx(g, 0.05, 0.015, 0.02, M('#c3c8ce', 0.25, 0.9), w / 2 - 0.07, h - 0.06, -d / 2 + tk + 0.005);  // 물 내리는 손잡이
    const bz = (d - tk) / 2, cz = -d / 2 + tk + bz * 0.95;
    ell(w * 0.32, bz * 0.7, bh - 0.06, por, (bh - 0.06) / 2, cz - bz * 0.15);  // 받침
    ell(w * 0.48, bz * 0.98, 0.1, por, bh - 0.09, cz);                       // 변기 몸
    ell(w * 0.47, bz * 0.95, 0.025, M(shade(c, -0.04), 0.25), bh - 0.025, cz); // 뚜껑
  },
  // 세면대: 하부장 위 세면볼과 수전, 위 벽(-z)에 거울
  basin(g, w, d, h, c) {
    const body = M(c, 0.5), por = M('#fdfdfb', 0.15), steel = M('#c3c8ce', 0.25, 0.9);
    rb(g, w - 0.004, h - 0.12, d - 0.04, body, 0, 0.12 + (h - 0.12) / 2 - 0.02, -0.02, 0.008);
    bx(g, w - 0.08, 0.004, 0.004, M(shade(c, -0.25), 0.8), 0, h * 0.5, d / 2 - 0.019);
    bx(g, 0.18, 0.012, 0.015, steel, 0, h - 0.16, d / 2 - 0.012);
    rb(g, w, 0.04, d, por, 0, h - 0.02, 0, 0.01);
    const bowl = new THREE.Mesh(new THREE.CylinderGeometry(1, 1, 0.01, 32), M('#e6eef2', 0.2));
    bowl.scale.set(Math.min(0.22, w * 0.36), 1, Math.min(0.15, d * 0.33)); bowl.position.set(0, h + 0.001, 0.03); g.add(bowl);
    bx(g, 0.03, 0.16, 0.03, steel, 0, h + 0.08, -d / 2 + 0.06);
    bx(g, 0.025, 0.025, 0.1, steel, 0, h + 0.15, -d / 2 + 0.1);
    const mw = Math.max(0.3, w - 0.06), mh = 0.6;  // 거울
    rb(g, mw + 0.03, mh + 0.03, 0.02, M('#d9d6cf', 0.4), 0, h + 0.3 + mh / 2, -d / 2 + 0.01, 0.006);
    bx(g, mw, mh, 0.005, M('#bcd2e0', 0.05, 0.9), 0, h + 0.3 + mh / 2, -d / 2 + 0.022);
  },
  // 샤워부스: 낮은 받침, 유리 칸막이(벽 쪽 빼고), 뒤 벽에 샤워기
  shower(g, w, d, h, c, id, it) {
    const mode = it?.mode || 'glass3', steel = M('#c3c8ce', 0.25, 0.9), th = 0.05;
    const glass = new THREE.MeshStandardMaterial({ color: '#d4ebf5', transparent: true, opacity: 0.28, roughness: 0.05, metalness: 0.1, depthWrite: false });
    rb(g, w, th, d, M(c, 0.3), 0, th / 2, 0, 0.01);
    const drain = new THREE.Mesh(new THREE.CylinderGeometry(0.04, 0.04, 0.004, 20), steel); drain.position.set(0, th + 0.002, 0); g.add(drain);
    const gh = h - th, gy = th + gh / 2;
    bx(g, w, gh, 0.008, glass, 0, gy, d / 2 - 0.004);                 // 앞 유리
    bx(g, w, 0.02, 0.02, steel, 0, h - 0.01, d / 2 - 0.004);         // 위 테
    if (mode !== 'left') { bx(g, 0.008, gh, d, glass, -w / 2 + 0.004, gy, 0); bx(g, 0.02, 0.02, d, steel, -w / 2 + 0.004, h - 0.01, 0); }
    if (mode !== 'right') { bx(g, 0.008, gh, d, glass, w / 2 - 0.004, gy, 0); bx(g, 0.02, 0.02, d, steel, w / 2 - 0.004, h - 0.01, 0); }
    bx(g, 0.004, gh, 0.012, steel, 0, gy, d / 2 - 0.004);            // 문 이음
    bx(g, 0.015, 0.3, 0.025, steel, 0.06, 1.0, d / 2 + 0.01);        // 손잡이
    bx(g, 0.022, 1.1, 0.022, steel, 0, th + 0.9 + 0.55 - 0.1, -d / 2 + 0.03);  // 샤워 봉
    const head = new THREE.Mesh(new THREE.CylinderGeometry(0.11, 0.11, 0.015, 24), steel);
    head.position.set(0, Math.min(h - 0.08, 1.95), -d / 2 + 0.16); g.add(head);
    bx(g, 0.02, 0.02, 0.14, steel, 0, Math.min(h - 0.08, 1.95) + 0.01, -d / 2 + 0.09);
    bx(g, 0.08, 0.08, 0.05, steel, 0, 1.05, -d / 2 + 0.03);           // 수전
  },
  // 욕조: 하얀 몸통, 안쪽 물받이, 벽(-z) 쪽 한 끝에 수전
  tub(g, w, d, h, c) {
    const por = M(c, 0.2), steel = M('#c3c8ce', 0.25, 0.9), rim = Math.min(0.07, w * 0.08);
    rb(g, w, h, d, por, 0, h / 2, 0, 0.03);
    rb(g, w - rim * 2, 0.012, d - rim * 2, M('#cfe2ec', 0.15), 0, h - 0.004, 0, 0.05);  // 안쪽
    bx(g, w - rim * 2 - 0.06, 0.004, d - rim * 2 - 0.06, M('#e4eef3', 0.1), 0, h + 0.004, 0);
    const fx = w / 2 - rim - 0.08;
    bx(g, 0.04, 0.12, 0.04, steel, fx, h + 0.06, -d / 2 + rim / 2);
    bx(g, 0.03, 0.03, 0.12, steel, fx, h + 0.11, -d / 2 + rim / 2 + 0.06);
    const dr = new THREE.Mesh(new THREE.CylinderGeometry(0.025, 0.025, 0.004, 16), steel); dr.position.set(fx, h + 0.008, 0); g.add(dr);
  },
  tvstand(g, w, d, h, c) {
    const lg = Math.min(0.08, h * 0.2), body = M(c, 0.55), seam = M(shade(c, -0.3), 0.8), metal = M('#2b2f36', 0.4, 0.6);
    rb(g, w, h - lg, d, body, 0, lg + (h - lg) / 2, 0, 0.012);
    for (const sx of [-1, 1]) for (const sz of [-1, 1]) bx(g, 0.03, lg, 0.03, metal, sx * (w / 2 - 0.05), lg / 2, sz * (d / 2 - 0.05));
    const n = w > 1.2 ? 3 : 2;
    for (let i = 0; i < n; i++) {
      const cx = -w / 2 + w * (i + 0.5) / n;
      if (i) bx(g, 0.005, h - lg - 0.04, 0.004, seam, -w / 2 + w * i / n, lg + (h - lg) / 2, d / 2 + 0.001);
      rb(g, 0.12, 0.012, 0.015, metal, cx, lg + (h - lg) * 0.72, d / 2 + 0.008, 0.005);
    }
  },
  tv(g, w, d, h, c) {
    const sd = Math.min(d, 0.05), stH = Math.min(0.18, h * 0.22), metal = M('#3a3f47', 0.35, 0.7);
    rb(g, Math.min(w * 0.42, 0.55), 0.02, Math.min(d, 0.25), metal, 0, 0.01, 0, 0.008);
    bx(g, 0.06, stH, 0.03, metal, 0, stH / 2, -0.005);
    const sh = h - stH;
    rb(g, w, sh, sd, M(c, 0.4, 0.2), 0, stH + sh / 2, 0, 0.01);
    const scr = new THREE.Mesh(new THREE.PlaneGeometry(w - 0.025, sh - 0.025),
      new THREE.MeshStandardMaterial({ color: '#0d1724', roughness: 0.12, metalness: 0.4, emissive: '#ffffff', emissiveMap: tvTex, emissiveIntensity: 0.9 }));
    scr.position.set(0, stH + sh / 2, sd / 2 + 0.0015); g.add(scr);
  },
  // 세탁기·건조기: 앞에 둥근 문 (세탁기는 어두운 유리, 건조기는 밝은 유리 + 손잡이)
  washer(g, w, d, h, c, id, it, dryer) {
    const body = M(c, 0.35, 0.15), dark = M('#59606a', 0.5), metal = M('#c7ccd2', 0.25, 0.85);
    rb(g, w, h, d, body, 0, h / 2, 0, 0.02);
    bx(g, w - 0.03, Math.min(0.09, h * 0.12), 0.004, M(shade(c, -0.08), 0.5), 0, h - Math.min(0.09, h * 0.12) / 2 - 0.02, d / 2 + 0.001);
    rb(g, 0.05, 0.05, 0.02, dark, w / 2 - 0.08, h - 0.065, d / 2 + 0.008, 0.02);
    const r = Math.min(w, h) * 0.3, cy = h * 0.45;
    const ring = new THREE.Mesh(new THREE.TorusGeometry(r, Math.max(0.012, r * 0.12), 10, 36), metal); ring.position.set(0, cy, d / 2 + 0.012); g.add(ring);
    const glass = new THREE.Mesh(new THREE.CircleGeometry(r * 0.94, 36), M(dryer ? '#aab4bf' : '#2f3a46', 0.08, 0.4)); glass.position.set(0, cy, d / 2 + 0.008); g.add(glass);
    if (dryer) rb(g, 0.03, r * 0.5, 0.03, metal, r * 0.75, cy, d / 2 + 0.03, 0.01);
  },
  dryer(g, w, d, h, c, id, it) { B.washer(g, w, d, h, c, id, it, true); },
  // 벽걸이 에어컨: 둥근 몸통 + 아래쪽 바람 나오는 틈
  acwall(g, w, d, h, c) {
    rb(g, w, h, d, M(c, 0.4), 0, h / 2, 0, Math.min(0.05, h * 0.3));
    bx(g, w - 0.08, Math.max(0.012, h * 0.08), 0.01, M('#4a5058', 0.6), 0, h * 0.2, d / 2 - 0.002);
    rb(g, 0.04, 0.012, 0.006, M('#3fb0ff', 0.3), w / 2 - 0.1, h * 0.62, d / 2 + 0.002, 0.003);
  },
  // 스탠드 에어컨: 키 큰 몸통, 위쪽 바람 나오는 곳 · 작은 화면
  acstand(g, w, d, h, c) {
    rb(g, w, h, d, M(c, 0.4), 0, h / 2, 0, Math.min(0.06, w * 0.2));
    rb(g, w * 0.72, h * 0.32, 0.01, M('#6b737d', 0.6), 0, h * 0.74, d / 2, 0.02);
    rb(g, w * 0.3, 0.06, 0.006, M('#1f2a36', 0.2), 0, h * 0.5, d / 2 + 0.002, 0.01);
    bx(g, w - 0.02, 0.04, d - 0.02, M(shade(c, -0.25), 0.7), 0, 0.02, 0);
  },
  // 커튼: 위 봉 + 주름 (앞뒤로 조금씩 엇갈린 천 조각)
  curtain(g, w, d, h, c) {
    const rod = new THREE.Mesh(new THREE.CylinderGeometry(0.012, 0.012, w + 0.06, 10), M('#8d8f93', 0.35, 0.7));
    rod.rotation.z = Math.PI / 2; rod.position.set(0, h - 0.02, 0); g.add(rod);
    const n = Math.max(4, Math.round(w / 0.1)), pw = w / n, cloth = M(c, 1), cloth2 = M(shade(c, -0.06), 1);
    for (let i = 0; i < n; i++) bx(g, pw * 1.05, h - 0.05, Math.min(0.02, d * 0.3), i % 2 ? cloth : cloth2, -w / 2 + pw * (i + 0.5), (h - 0.05) / 2, (i % 2 ? 1 : -1) * Math.min(0.025, d * 0.25));
  },
  // 화장대: 서랍 있는 낮은 장 + 뒤에 거울
  vanity(g, w, d, h, c) {
    const hb = Math.min(0.75, h * 0.55), body = M(c, 0.6), seam = M(shade(c, -0.3), 0.8), metal = M('#c9a86a', 0.3, 0.8);
    rb(g, w, hb, d, body, 0, hb / 2, 0, 0.012);
    const n = w > 0.8 ? 2 : 1;
    for (let i = 0; i < n; i++) { const x = -w / 2 + w * (i + 0.5) / n; bx(g, w / n - 0.03, 0.004, 0.004, seam, x, hb * 0.6, d / 2 + 0.001); rb(g, 0.06, 0.015, 0.015, metal, x, hb * 0.78, d / 2 + 0.01, 0.005); }
    const mh = Math.max(0.1, h - hb - 0.04), mw = Math.min(w * 0.6, 0.7);
    rb(g, mw + 0.05, mh, 0.03, body, 0, hb + 0.02 + mh / 2, -d / 2 + 0.03, 0.02);
    bx(g, mw, mh - 0.05, 0.005, M('#dfe8ee', 0.05, 0.9), 0, hb + 0.02 + mh / 2, -d / 2 + 0.047);
  },
  // 아기 침대: 네 기둥 + 둘레 살 + 매트
  babybed(g, w, d, h, c) {
    const wood = M(c, 0.6), post = 0.04, mh = h * 0.35, sp = 0.075;
    for (const sx of [-1, 1]) for (const sz of [-1, 1]) rb(g, post, h, post, wood, sx * (w / 2 - post / 2), h / 2, sz * (d / 2 - post / 2), 0.008);
    rb(g, w - 0.06, 0.1, d - 0.06, M('#ffffff', 0.95), 0, mh + 0.05, 0, 0.03);
    bx(g, w - 0.06, 0.03, d - 0.06, wood, 0, mh - 0.015, 0);
    for (const sz of [-1, 1]) { for (const y of [mh, h - 0.03]) bx(g, w - post, 0.03, 0.025, wood, 0, y, sz * (d / 2 - post / 2));
      const n = Math.floor((w - 2 * post) / sp); for (let i = 1; i < n; i++) bx(g, 0.018, h - mh - 0.03, 0.018, wood, -w / 2 + post + i * (w - 2 * post) / n, (mh + h - 0.03) / 2, sz * (d / 2 - post / 2)); }
    for (const sx of [-1, 1]) { for (const y of [mh, h - 0.03]) bx(g, 0.025, 0.03, d - post, wood, sx * (w / 2 - post / 2), y, 0);
      const n = Math.floor((d - 2 * post) / sp); for (let i = 1; i < n; i++) bx(g, 0.018, h - mh - 0.03, 0.018, wood, sx * (w / 2 - post / 2), (mh + h - 0.03) / 2, -d / 2 + post + i * (d - 2 * post) / n); }
  },
  coffee(g, w, d, h, c) { B.table(g, w, d, h, c); },
  // 서랍장: 줄마다 서랍 + 손잡이
  dresser(g, w, d, h, c) {
    const body = M(c, 0.6), seam = M(shade(c, -0.3), 0.8), metal = M('#a7adb5', 0.3, 0.8);
    rb(g, w, h - 0.05, d, body, 0, 0.05 + (h - 0.05) / 2, 0, 0.01);
    bx(g, w - 0.04, 0.05, d - 0.04, M(shade(c, -0.3), 0.8), 0, 0.025, 0);
    const n = Math.max(2, Math.round((h - 0.05) / 0.22)), step = (h - 0.08) / n;
    for (let i = 0; i < n; i++) { const y = 0.06 + step * (i + 0.5); if (i) bx(g, w - 0.03, 0.004, 0.004, seam, 0, 0.06 + step * i, d / 2 + 0.001); rb(g, Math.min(0.12, w * 0.2), 0.015, 0.015, metal, 0, y, d / 2 + 0.01, 0.005); }
  },
  shoecab(g, w, d, h, c) { B.wardrobe(g, w, d, h, c); },
  fridge(g, w, d, h, c) {
    const body = M(c, 0.3, 0.35), seam = M('#7d848c', 0.6), metal = M('#c7ccd2', 0.25, 0.85);
    rb(g, w, h, d, body, 0, h / 2, 0, 0.03);
    const sy = h * 0.64;
    bx(g, w - 0.01, 0.006, 0.004, seam, 0, sy, d / 2 + 0.001);
    if (w > 0.8) bx(g, 0.006, sy - 0.02, 0.004, seam, 0, sy / 2, d / 2 + 0.001);
    rb(g, 0.022, Math.min(0.3, (h - sy) * 0.5), 0.03, metal, w / 2 - 0.07, sy + 0.25, d / 2 + 0.016, 0.008);
    rb(g, 0.022, Math.min(0.35, sy * 0.4), 0.03, metal, w / 2 - 0.07, sy - 0.25, d / 2 + 0.016, 0.008);
  },
  plant(g, w, d, h, c) {
    const r = Math.min(w, d) / 2, ph = Math.min(h * 0.35, 0.35);
    const pot = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.72, r * 0.55, ph, 20), M('#c4704f', 0.75));
    pot.position.y = ph / 2; g.add(pot);
    const soil = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.66, r * 0.66, 0.01, 20), M('#4a3526', 1));
    soil.position.y = ph - 0.01; g.add(soil);
    const fh = h - ph, leaf = new THREE.MeshStandardMaterial({ color: c, roughness: 0.85, flatShading: true });
    const blobs = [[0, 0.5, 0, 1], [-0.35, 0.32, 0.15, 0.7], [0.32, 0.38, -0.12, 0.72], [0.05, 0.78, 0.05, 0.62]];
    for (const [bxx, by, bz, s] of blobs) {
      const m = new THREE.Mesh(new THREE.IcosahedronGeometry(r * s, 1), leaf);
      m.scale.y = Math.max(0.6, (fh / 2) / r) * 0.8;
      m.position.set(bxx * r, ph + by * fh, bz * r); g.add(m);
    }
  },
  lamp(g, w, d, h, c) {
    const r = Math.min(w, d) / 2, metal = M('#3b3f45', 0.35, 0.7), sh = Math.min(0.3, h * 0.25);
    const base = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.7, r * 0.8, 0.03, 24), metal); base.position.y = 0.015; g.add(base);
    const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.012, 0.012, h - sh * 0.6, 10), metal); pole.position.y = (h - sh * 0.6) / 2; g.add(pole);
    const shade = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.6, r, sh, 28, 1, true),
      new THREE.MeshStandardMaterial({ color: c, roughness: 0.9, side: THREE.DoubleSide, emissive: '#ffcf8a', emissiveIntensity: 0.9 }));
    shade.position.y = h - sh / 2; shade.userData.noShadow = true; g.add(shade);
    const bulb = new THREE.Mesh(new THREE.SphereGeometry(0.045, 16, 12), new THREE.MeshStandardMaterial({ color: '#fff3d6', emissive: '#ffd9a0', emissiveIntensity: 6 }));
    bulb.position.y = h - sh * 0.55; bulb.userData.noShadow = true; g.add(bulb);
    const light = new THREE.PointLight('#ffb866', 4, 5, 1.6); light.position.y = h - sh * 0.55; g.add(light);
  },
  box(g, w, d, h, c) {
    rb(g, w, h, d, M(c, 0.75), 0, h / 2, 0, 0.02);
    bx(g, w - 0.03, 0.004, 0.003, M(shade(c, -0.25), 0.8), 0, h * 0.82, d / 2 + 0.001);
  },
  rug(g, w, d, h, c) {
    rb(g, w, 0.012, d, M(c, 1), 0, 0.006, 0, 0.012);
    rb(g, w - 0.16, 0.013, d - 0.16, M(shade(c, 0.07), 1), 0, 0.0068, 0, 0.01);
    rb(g, w - 0.24, 0.014, d - 0.24, M(shade(c, -0.05), 1), 0, 0.0072, 0, 0.01);
  },
};

// ───────── 문 · 창문 · 베란다 입구 ─────────
const OPEN = {
  door:    { name: '문',         w: 90,  h: 210, sill: 0 },
  entry:   { name: '현관문',     w: 100, h: 210, sill: 0 },
  window:  { name: '창문',       w: 120, h: 120, sill: 90 },
  sash:    { name: '샷시창',     w: 240, h: 220, sill: 0 },
  balcony: { name: '베란다 입구', w: 180, h: 220, sill: 0 },
};
const wallLen = k => (EDGE[k] ? EDGE[k].len : 0);
function wallGeo(k) {  // 방 좌표(cm): 벽 안쪽 면 위의 점(벽 시작 끝에서 a만큼), 방 안쪽 방향
  const e = EDGE[k]; if (!e) return null;
  return { p: a => [e.A[0] + (e.horiz ? a : 0), e.A[1] + (e.horiz ? 0 : a)], n: e.n, e };
}
// 방 안에서 그 벽을 바라볼 때 경첩이 왼쪽/오른쪽 → 벽 좌표가 큰 쪽(끝)에 경첩이 있는지
function hingeAtEnd1(o) {
  const e = EDGE[o.wall], n = e.n, u = e.horiz ? [1, 0] : [0, 1], lv = [-n[1], n[0]];
  return (o.hinge === 'left') === (u[0] * lv[0] + u[1] * lv[1] > 0);
}
// 가구가 막으면 안 되는 자리 (회전 없는 사각형)
function openZone(o) {
  if (o.type === 'window' || (DOORISH.includes(o.type) && o.swing === 'out')) return null;
  const dep = DOORISH.includes(o.type) ? (o.dd ? o.w / 2 : o.w) : 60, g = wallGeo(o.wall); if (!g) return null;
  const p0 = g.p(o.off), p1 = g.p(o.off + o.w), xs = [p0[0], p1[0], p0[0] + g.n[0] * dep, p1[0] + g.n[0] * dep], zs = [p0[1], p1[1], p0[1] + g.n[1] * dep, p1[1] + g.n[1] * dep];
  const x0 = Math.min(...xs), x1 = Math.max(...xs), z0 = Math.min(...zs), z1 = Math.max(...zs);
  return { type: 'box', x: (x0 + x1) / 2, z: (z0 + z1) / 2, w: x1 - x0, d: z1 - z0, h: 9999, y: 0, rot: 0 };
}
function clampOpening(o) {
  if (!EDGE[o.wall]) o.wall = EDGES[0].key;
  const L = wallLen(o.wall);
  o.w = clamp(o.w, 30, L); o.off = clamp(o.off, 0, L - o.w);
  const H = roomH(EDGE[o.wall].room);
  o.sill = o.type === 'window' ? clamp(o.sill, 0, H - 30) : 0;
  o.h = clamp(o.h, 30, H - o.sill);
  if (o.dd && !DOORISH.includes(o.type)) delete o.dd;
}
const glassM = new THREE.MeshStandardMaterial({ color: '#cfe8ff', transparent: true, opacity: 0.3, roughness: 0.03, metalness: 0.3, depthWrite: false, emissive: '#dff2ff', emissiveIntensity: 0.12 });
// 문짝을 경첩 축(hx, lz)에 매단 그룹으로 옮김: 걸어 보기에서 열고 닫을 때 이 그룹만 돌림
// g.children[n0..]가 방금 그린 문짝·손잡이. h1이면 경첩이 +x 끝 (문짝은 -x 쪽으로 뻗음). 열면 lz 쪽(열리는 쪽 면)으로 90° 돎
const doorPivots = new Map();   // 문 이름('o12'·'p3') → [경첩 그룹]
const openDoors = new Set();    // 지금 열린 문 이름 (걸어 보기, 함께 보는 사람과 같음 · 도면엔 저장하지 않음)
function doorPivot(g, n0, key, hx, lz, h1) {
  const piv = new THREE.Group(); piv.position.set(hx, 0, lz);
  for (const m of g.children.splice(n0)) { m.position.x -= hx; m.position.z -= lz; m.parent = null; piv.add(m); }
  const ang = (h1 ? 1 : -1) * (lz >= 0 ? 1 : -1) * Math.PI / 2 * 0.97;
  piv.userData.door = { key, ang, cur: openDoors.has(key) ? 1 : 0 };
  piv.rotation.y = ang * piv.userData.door.cur;
  g.add(piv);
  if (!doorPivots.has(key)) doorPivots.set(key, []);
  doorPivots.get(key).push(piv);
}
function buildOpening(g, p, t, ins) {
  const o = p.o, w = p.x1 - p.x0, h = p.tp - p.b, cx = (p.x0 + p.x1) / 2, fw = 0.045, fd = t + 0.02, on = o.id === selOpen;
  const metalFrame = o.type === 'balcony' || o.type === 'sash';
  const frameM = new THREE.MeshStandardMaterial({ color: metalFrame ? '#e3e7eb' : '#fbfaf7', roughness: metalFrame ? 0.35 : 0.6, metalness: metalFrame ? 0.5 : 0,
    emissive: on ? '#2563EB' : '#000000', emissiveIntensity: on ? 0.45 : 0 });
  const ob = (ww, hh, dd, mat, x, y, z, glass) => { const m = bx(g, ww, hh, dd, mat, x, y, z); m.userData.openId = o.id; m.castShadow = !glass; m.receiveShadow = !glass; return m; };
  ob(fw, h, fd, frameM, p.x0 + fw / 2, p.b + h / 2, 0);
  ob(fw, h, fd, frameM, p.x1 - fw / 2, p.b + h / 2, 0);
  ob(w, fw, fd, frameM, cx, p.tp - fw / 2, 0);
  if (o.type === 'door' || o.type === 'entry') {
    // 문짝 (양문이면 둘). 현관문은 짙은 철문에 도어락·세로 손잡이
    const ent = o.type === 'entry', e1 = hingeAtEnd1(o), lz = (o.swing === 'out' ? -ins : ins) * (t / 2 - 0.025);
    const leafM = ent ? M('#4b5058', 0.45, 0.55) : M('#d9c3a5', 0.6), metal = M('#b9bfc6', 0.3, 0.85), lh = h - fw - 0.01;
    const leaves = o.dd ? [[p.x0 + fw, cx, false], [cx, p.x1 - fw, true]] : [[p.x0 + fw, p.x1 - fw, e1]];  // [시작, 끝, 경첩이 끝 쪽]
    for (const [l0, l1, h1] of leaves) {
      const lw = l1 - l0 - 0.006, lc = (l0 + l1) / 2, n0 = g.children.length;
      ob(lw, lh, ent ? 0.055 : 0.04, leafM, lc, lh / 2, lz);
      const hx = h1 ? l0 + 0.08 : l1 - 0.08;   // 손잡이는 경첩 반대쪽
      if (ent) {
        for (const s of [-1, 1]) {
          ob(0.03, 0.35, 0.03, metal, hx, 1.05, lz + s * 0.045);                           // 세로 손잡이
          ob(0.07, 0.14, 0.012, M('#1f2329', 0.3, 0.4), hx, 1.35, lz + s * 0.034);        // 도어락
        }
        for (let k = 1; k < 3; k++) ob(lw - 0.12, 0.012, 0.004, M('#3d4148', 0.5, 0.5), lc, lh * k / 3, lz + ins * 0.03);
        for (let k = 1; k < 3; k++) ob(lw - 0.12, 0.012, 0.004, M('#3d4148', 0.5, 0.5), lc, lh * k / 3, lz - ins * 0.03);
      } else for (const s of [-1, 1]) ob(0.12, 0.02, 0.02, metal, hx + (h1 ? 0.04 : -0.04), 1.0, lz + s * 0.035);
      doorPivot(g, n0, 'o' + o.id, h1 ? l1 : l0, lz, h1);
    }
  } else if (o.type === 'sash') {
    // 샷시창: 바닥까지 미닫이 유리 2짝 (두 줄 레일에 앞뒤로), 굵은 흰 프레임
    ob(w, 0.05, fd, frameM, cx, 0.025, 0);
    const pw = (w - 2 * fw) / 2 + 0.04, ph = h - fw - 0.05, pf = 0.06, sashM = M('#f4f5f3', 0.45, 0.1);
    for (const [px, pz] of [[p.x0 + fw + pw / 2, 0.03], [p.x1 - fw - pw / 2, -0.03]]) {
      const yc = 0.05 + ph / 2;
      ob(pw - 2 * pf, ph - 2 * pf, 0.012, glassM, px, yc, pz, true);
      ob(pf, ph, 0.05, sashM, px - pw / 2 + pf / 2, yc, pz);
      ob(pf, ph, 0.05, sashM, px + pw / 2 - pf / 2, yc, pz);
      ob(pw, pf, 0.05, sashM, px, 0.05 + pf / 2, pz);
      ob(pw, pf, 0.05, sashM, px, 0.05 + ph - pf / 2, pz);
      const hx = px < cx ? px + pw / 2 - pf / 2 : px - pw / 2 + pf / 2;   // 가운데 만나는 쪽 손잡이
      ob(0.025, 0.16, 0.025, M('#9aa0a6', 0.3, 0.8), hx, 1.0, pz + (pz > 0 ? 0.04 : -0.04));
    }
  } else if (o.type === 'window') {
    ob(w, fw, fd, frameM, cx, p.b + fw / 2, 0);
    ob(w + 0.1, 0.025, 0.07, frameM, cx, p.b - 0.0125, ins * (t / 2 + 0.03));
    const pw = (w - 2 * fw) / 2 + 0.02, ph = h - 2 * fw;
    ob(pw, ph, 0.012, glassM, p.x0 + fw + pw / 2, p.b + h / 2, 0.015, true);
    ob(pw, ph, 0.012, glassM, p.x1 - fw - pw / 2, p.b + h / 2, -0.015, true);
    ob(0.03, ph, 0.05, frameM, cx, p.b + h / 2, 0);
  } else if (o.type === 'balcony') {
    ob(w, 0.03, fd, frameM, cx, 0.015, 0);
    const pw = (w - 2 * fw) / 2 + 0.03, ph = h - fw - 0.03, pf = 0.035;
    for (const [px, pz] of [[p.x0 + fw + pw / 2, 0.022], [p.x1 - fw - pw / 2, -0.022]]) {
      ob(pw - 2 * pf, ph - 2 * pf, 0.01, glassM, px, 0.03 + ph / 2, pz, true);
      ob(pf, ph, 0.035, frameM, px - pw / 2 + pf / 2, 0.03 + ph / 2, pz);
      ob(pf, ph, 0.035, frameM, px + pw / 2 - pf / 2, 0.03 + ph / 2, pz);
      ob(pw, pf, 0.035, frameM, px, 0.03 + pf / 2, pz);
      ob(pw, pf, 0.035, frameM, px, 0.03 + ph - pf / 2, pz);
    }
    // 바깥 베란다 바닥과 난간
    const bd = 1.2, oz = -ins * (t / 2 + bd / 2), slab = M('#d9d6cf', 0.8), rail = M('#c9ced4', 0.3, 0.7);
    const s = ob(w + 0.6, 0.04, bd, slab, cx, -0.02, oz); s.castShadow = false;
    const rz = -ins * (t / 2 + bd - 0.03);
    ob(w + 0.6, 0.04, 0.04, rail, cx, 0.95, rz);
    ob(w + 0.56, 0.8, 0.01, glassM, cx, 0.5, rz, true);
    for (const sx_ of [-1, 1]) ob(0.04, 0.95, 0.04, rail, cx + sx_ * (w / 2 + 0.28), 0.475, rz);
  }
}

// ───────── 방 ─────────
const roomG = new THREE.Group(); scene.add(roomG);
const itemsG = new THREE.Group(); scene.add(itemsG);
let walls = [], gridG = null, roomLabels = [], roomNames = [], zoneMats = {};
const wallCur = {};
let ceilM = null;
const texCache = {};
function floorTex(kind0) {
  const kind = kind0;
  if (texCache[kind]) return texCache[kind];
  const cv = document.createElement('canvas'); cv.width = cv.height = 1024;
  const g = cv.getContext('2d'), R = rng(7);
  let size, rough;
  if (kind0 === 'tile') {
    size = 1.2; rough = 0.42; const n = 2, s = 1024 / n;
    for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) {
      g.fillStyle = `hsl(35,9%,${85 + R() * 4}%)`; g.fillRect(i * s, j * s, s, s);
      for (let k = 0; k < 500; k++) { g.fillStyle = `hsla(30,10%,${60 + R() * 30}%,${R() * 0.25})`; g.fillRect(i * s + R() * s, j * s + R() * s, 2, 2); }
    }
    g.fillStyle = '#bdb6ac';
    for (let i = 0; i <= n; i++) { g.fillRect(i * s - 3, 0, 6, 1024); g.fillRect(0, i * s - 3, 1024, 6); }
  } else {
    size = 1.8; rough = 0.6;
    const [H, Sa, L] = kind0 === 'light' ? [36, 38, 72] : [28, 46, 50];
    const rows = 10, rh = 1024 / rows;
    for (let r = 0; r < rows; r++) {
      let x = -R() * 400;
      while (x < 1024) {
        const len = (0.6 + R() * 0.9) / size * 1024, l = L + (R() - 0.5) * 10;
        g.save(); g.beginPath(); g.rect(x, r * rh, len, rh); g.clip();
        g.fillStyle = `hsl(${H + (R() - 0.5) * 5},${Sa}%,${l}%)`; g.fillRect(x, r * rh, len, rh);
        for (let k = 0; k < 16; k++) {
          g.strokeStyle = `hsla(${H},${Sa}%,${l - 14}%,${0.06 + R() * 0.12})`; g.lineWidth = 1 + R() * 1.5;
          const yy = r * rh + R() * rh; g.beginPath(); g.moveTo(x, yy);
          g.bezierCurveTo(x + len * 0.3, yy + (R() - 0.5) * 7, x + len * 0.7, yy + (R() - 0.5) * 7, x + len, yy + (R() - 0.5) * 5); g.stroke();
        }
        g.restore();
        g.fillStyle = `hsla(${H},${Sa}%,${L - 28}%,0.55)`; g.fillRect(x + len - 2, r * rh, 2, rh);
        x += len;
      }
      g.fillStyle = `hsla(${H},${Sa}%,${L - 28}%,0.5)`; g.fillRect(0, r * rh, 1024, 2);
    }
  }
  const tex = new THREE.CanvasTexture(cv);
  tex.wrapS = tex.wrapT = THREE.RepeatWrapping; tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = renderer.capabilities.getMaxAnisotropy();
  return (texCache[kind] = { tex, size, rough });
}
function disposeTree(o) {
  o.traverse(m => {
    if (m.geometry) m.geometry.dispose();
    if (m.material) (Array.isArray(m.material) ? m.material : [m.material]).forEach(x => { if (x.map && !Object.values(texCache).some(t => t.tex === x.map)) x.map.dispose(); x.dispose(); });
    if (m.isCSS2DObject) m.element.remove();
  });
}
function buildRoom() {
  disposeTree(roomG); roomG.clear(); walls = []; roomLabels = []; doorPivots.clear();
  const W = S.room.w / 100, D = S.room.d / 100, t = WALL_T / 100;
  computeEdges();
  const sx = SX, sz = SZ;
  // 바닥·천장: 방마다 따로 (바닥 종류·천장 높이). 욕실·베란다·현관은 따로 정하지 않으면 타일
  const TILE = { bath: '#ffffff', toilet: '#ffffff', bal: '#d6d2ca', entry: '#a9a8a2' };
  ceilM = new THREE.Group(); ceilM.visible = view === 'walk'; roomG.add(ceilM);  // 천장: 걸어 보기에서만
  const ceilMat = new THREE.MeshStandardMaterial({ color: '#f7f4ee', roughness: 1, side: THREE.BackSide });
  for (const q of S.room.rooms) {
    const kind = q.floor || (TILE[q.kind] ? 'tile' : S.room.floor), ft = floorTex(kind), tx = ft.tex.clone(); tx.needsUpdate = true;
    tx.repeat.set(q.w / 100 / ft.size, q.d / 100 / ft.size); tx.offset.set(q.x / 100 / ft.size, q.z / 100 / ft.size);
    const tint = kind === 'tile' && TILE[q.kind] && !q.floor ? TILE[q.kind] : '#ffffff';
    const geo = new THREE.PlaneGeometry(q.w / 100, q.d / 100);
    const m = new THREE.Mesh(geo, new THREE.MeshPhysicalMaterial({ map: tx, color: tint, roughness: ft.rough, clearcoat: kind === 'tile' ? 0 : 0.55, clearcoatRoughness: 0.28 }));
    m.rotation.x = -Math.PI / 2; m.position.set(sx(q.x + q.w / 2), 0, sz(q.z + q.d / 2)); m.receiveShadow = true; roomG.add(m);
    const c = new THREE.Mesh(geo, ceilMat); c.rotation.x = -Math.PI / 2; c.position.set(sx(q.x + q.w / 2), roomH(q) / 100, sz(q.z + q.d / 2)); ceilM.add(c);
  }
  grassTex.repeat.set(30, 30);
  const ground = new THREE.Mesh(new THREE.PlaneGeometry(80, 80), new THREE.MeshStandardMaterial({ map: grassTex, roughness: 1 }));
  ground.rotation.x = -Math.PI / 2; ground.position.y = -0.003; ground.receiveShadow = true; ground.userData.ground = true; roomG.add(ground);
  const wmC = {}, wmOf = c => (wmC[c] ||= new THREE.MeshStandardMaterial({ color: c, roughness: 0.95 }));
  const cap = M('#5e554c', 0.9), bbM = M('#fbfaf6', 0.6);
  // 벽 한 토막 그리기: g 안에서 x 방향으로 a0..a1(m), 구멍(ops)은 비우고 문틀·창을 넣음. mats(높이 y1) → 6면 재질
  const wallPieces = (g, a0, a1, H, T, ops, mats, ins, base) => {
    const piece = (x0, x1, y0, y1, lintel) => {
      if (x1 - x0 < 0.001 || y1 - y0 < 0.001) return;
      const m = new THREE.Mesh(new THREE.BoxGeometry(x1 - x0, y1 - y0, T), mats(y1 >= H - 1e-6));
      m.position.set((x0 + x1) / 2, (y0 + y1) / 2, 0); m.castShadow = m.receiveShadow = true;
      if (lintel) m.userData.lintel = true;
      g.add(m);
    };
    let cur = a0;
    for (const p of ops) {
      piece(cur, Math.max(cur, p.x0), 0, H);
      piece(p.x0, p.x1, p.tp, H, true); piece(p.x0, p.x1, 0, p.b);
      cur = Math.max(cur, p.x1); if (!p.hole) buildOpening(g, p, T, p.ins ?? ins);
    }
    piece(cur, a1, 0, H);
    if (base == null) return;
    // 걸레받이 (방 쪽 면): 문·바닥까지 뚫린 자리는 비움
    let bcur = base[0];
    const gaps = ops.filter(p => p.b < 0.01).map(p => [p.x0, p.x1]); gaps.push([base[1], base[1]]);
    for (const [g0, g1] of gaps) {
      if (g0 - bcur > 0.001) { const m = bx(g, g0 - bcur, 0.08, 0.016, bbM, (bcur + g0) / 2, 0.04, ins * (T / 2 + 0.008)); m.receiveShadow = true; }
      bcur = Math.max(bcur, g1);
    }
  };
  const opRec = (o, s0, mid, H, ins) => ({ o, x0: (s0 - mid) / 100, x1: (s0 + o.w - mid) / 100, b: o.sill / 100, tp: Math.min(H, (o.sill + o.h) / 100), ins });
  // 바깥 벽: 방마다 변의 바깥 구간에, 방 바깥쪽으로 두께 t. 볼록한 모서리는 가로 벽을 t만큼 늘려 메움
  for (const e of EDGES) {
    const q = e.room, H = roomH(q) / 100, wm = wmOf(roomWall(q));
    const onBox = e.horiz ? (e.A[1] < 0.5 || e.A[1] > S.room.d - 0.5) : (e.A[0] < 0.5 || e.A[0] > S.room.w - 0.5);
    const crossKey = e.side === 't' ? ['l', 'r', 0, 0] : e.side === 'b' ? ['l', 'r', 1, 1] : null;  // 가로 벽 양 끝의 세로 변 (뒤 변이면 세로 변 시작, 앞 변이면 끝)
    e.segs.forEach(([s0, s1, other], si) => {
      if (other != null) return;
      let x0 = s0, x1 = s1;
      if (crossKey) {
        const at = (k, end) => { const v = EDGE['r' + q.id + k]; return exposedAt(v, end ? v.len - 0.5 : 0.5); };
        if (s0 < 0.5 && at(crossKey[0], crossKey[2])) x0 -= WALL_T;
        if (s1 > e.len - 0.5 && at(crossKey[1], crossKey[3])) x1 += WALL_T;
      }
      const mid = (s0 + s1) / 2, ins = e.horiz ? e.n[1] : -e.n[0], key = e.key + ':' + si;
      const g = new THREE.Group();
      if (e.horiz) g.position.set(sx(e.A[0] + mid), 0, sz(e.A[1]) - e.n[1] * t / 2);
      else { g.position.set(sx(e.A[0]) - e.n[0] * t / 2, 0, sz(e.A[1] + mid)); g.rotation.y = -Math.PI / 2; }
      g.userData = { n: [-e.n[0], -e.n[1]], cur: wallCur[key] ?? 1, key, inner: !onBox }; g.scale.y = g.userData.cur;
      // 이 벽 자리의 문·창문 + 벽 두께만큼 떨어져 마주 보는 다른 방 벽에 단 것(두 바깥 벽이 겹쳐 서므로 구멍만 같이 뚫음)
      const ops = [...S.openings.filter(o => o.wall === e.key).map(o => [o, o.off, false]), ...facingOps(e)]
        .filter(([o, off]) => off + o.w / 2 >= s0 && off + o.w / 2 <= s1).map(([o, off, hole]) => {
          const r = opRec(o, off, mid, H, ins); r.x0 = Math.max(r.x0, (s0 - mid) / 100); r.x1 = Math.min(r.x1, (s1 - mid) / 100); if (hole) r.hole = true; return r;
        }).sort((u, v) => u.x0 - v.x0);
      wallPieces(g, (x0 - mid) / 100, (x1 - mid) / 100, H, t, ops, top => [wm, wm, top ? cap : wm, wm, wm, wm], ins, [(s0 - mid) / 100, (s1 - mid) / 100]);
      walls.push(g); roomG.add(g);
    });
  }
  // 칸막이 벽 · 방 사이 벽 (문 구멍엔 문틀만, 방 사이 벽엔 두 방의 문·창문도). 방 사이 벽은 양쪽 면이 각 방의 벽 색
  for (const pt of S.parts) {
    const g = new THREE.Group(), T = pt.t / 100, len = pt.len / 100, mid = pt.a0 + pt.len / 2, key = 'p' + pt.id;
    const [r1, r2] = pt.rj ? pt.rj.split('-').map(id => S.room.rooms.find(q => q.id === +id)) : [];
    const inside = r1 ? null : roomAt(pXZ(pt, mid, pt.at + pt.t / 2));
    const H = (r1 ? Math.max(roomH(r1), roomH(r2)) : inside ? roomH(inside) : hMax()) / 100;
    // 낮은 쪽(at이 작은 쪽) 방과 높은 쪽 방
    const lo = r1 && (pt.axis === 'v' ? r1.x < r2.x : r1.z < r2.z) ? r1 : r2, hi = lo === r1 ? r2 : r1;
    const hl = pt.id === selPart, mk = c => (hl ? new THREE.MeshStandardMaterial({ color: c, roughness: 0.95, emissive: '#2563EB', emissiveIntensity: 0.3 }) : wmOf(c));
    const mLo = mk(roomWall(lo || inside)), mHi = mk(roomWall(hi || inside));
    // 그룹의 +z: 가로 벽은 앞쪽(높은 쪽) 방, 세로 벽은 돌려 놓아 왼쪽(낮은 쪽) 방
    const [pz, nz] = pt.axis === 'h' ? [mHi, mLo] : [mLo, mHi];
    if (pt.axis === 'h') g.position.set(sx(mid), 0, sz(pt.at + pt.t / 2));
    else { g.position.set(sx(pt.at + pt.t / 2), 0, sz(mid)); g.rotation.y = -Math.PI / 2; }
    g.userData = { n: [0, 0], cur: wallCur[key] ?? 1, key, inner: true, part: true }; g.scale.y = g.userData.cur;
    const b0 = -len / 2, ops = [];
    let dh = 0, d0 = 0, d1 = 0;
    if (pt.dw > 0) {
      d0 = b0 + pt.doff / 100; d1 = d0 + pt.dw / 100; dh = Math.min(H, pt.dh / 100);
      ops.push({ o: { id: -1, type: 'arch' }, x0: d0, x1: d1, b: 0, tp: dh, ins: 1 });
    }
    for (const { o, e, s0, s1 } of partOps(pt)) {
      const ins = pt.axis === 'h' ? e.n[1] : -e.n[0], s = (e.horiz ? e.A[0] : e.A[1]) + o.off;
      const r = opRec(o, s, mid, H, ins); r.x0 = (s0 - mid) / 100; r.x1 = (s1 - mid) / 100; ops.push(r);
    }
    ops.sort((u, v) => u.x0 - v.x0);
    wallPieces(g, b0, -b0, H, T, ops, top => [pz, pz, top ? cap : pz, pz, pz, nz], 1, null);
    if (pLeaf(pt)) {  // 문짝: 닫힌 채 열리는 쪽 면에 붙여 그림 (세로 벽은 돌려 놓아 그룹의 +z가 방의 -x)
      const fw = 0.045, w = d1 - d0, lz = (pt.axis === 'h' ? 1 : -1) * pt.dside * (T / 2 - 0.025), metal = M('#b9bfc6', 0.3, 0.85);
      const leafM = M('#d9c3a5', 0.6);
      if (pt.dd) {  // 양문: 가운데에서 만나는 문짝 둘, 손잡이는 가운데 양쪽
        const mid2 = (d0 + d1) / 2, lw = w / 2 - fw - 0.006;
        for (const sd of [-1, 1]) {
          const n0 = g.children.length;
          bx(g, lw, dh - fw - 0.01, 0.04, leafM, mid2 + sd * (lw / 2 + 0.003), (dh - fw) / 2, lz).castShadow = true;
          for (const s2 of [-1, 1]) bx(g, 0.02, 0.3, 0.02, metal, mid2 + sd * 0.06, 1.0, lz + s2 * 0.035);
          doorPivot(g, n0, 'p' + pt.id, mid2 + sd * (lw + 0.003), lz, sd > 0);
        }
      } else {
        const n0 = g.children.length;
        bx(g, w - 2 * fw - 0.008, dh - fw - 0.01, 0.04, leafM, (d0 + d1) / 2, (dh - fw) / 2, lz).castShadow = true;
        const hx = pt.dlo ? d1 - fw - 0.12 : d0 + fw + 0.12;
        for (const s2 of [-1, 1]) bx(g, 0.12, 0.02, 0.02, metal, hx, 1.0, lz + s2 * 0.035);
        doorPivot(g, n0, 'p' + pt.id, pt.dlo ? d0 + fw + 0.004 : d1 - fw - 0.004, lz, !pt.dlo);
      }
    }
    g.traverse(m => { if (m.isMesh && !(m.userData.openId > 0)) { delete m.userData.openId; m.userData.partId = pt.id; } });
    walls.push(g); roomG.add(g);
  }
  // 문이 열리는 자리 · 베란다 앞 비워 둘 자리 (바닥 표시)
  zoneMats = {};
  for (const o of S.openings) {
    const z = openZone(o); if (!z) continue;
    const fillM = new THREE.MeshBasicMaterial({ color: '#2563EB', transparent: true, opacity: 0.08, depthWrite: false, side: THREE.DoubleSide });
    const lineM = new THREE.LineBasicMaterial({ color: '#2563EB', transparent: true, opacity: 0.9, depthWrite: false });
    zoneMats[o.id] = [fillM, lineM];
    const wg = wallGeo(o.wall), n = wg.n;
    let fillPts, linePts;
    if (DOORISH.includes(o.type)) {
      const e1 = hingeAtEnd1(o), r = o.dd ? o.w / 2 : o.w;
      const leaves = o.dd ? [[o.off, o.off + o.w], [o.off + o.w, o.off]] : [e1 ? [o.off + o.w, o.off] : [o.off, o.off + o.w]];
      fillPts = []; linePts = [];
      for (const [ha, la] of leaves) {   // 문짝마다 경첩에서 부채꼴
        const hp = wg.p(ha), lp = wg.p(la), u = [(lp[0] - hp[0]) / o.w, (lp[1] - hp[1]) / o.w], arc = [];
        for (let i = 0; i <= 24; i++) { const a = i / 24 * Math.PI / 2; arc.push([hp[0] + r * (Math.cos(a) * u[0] + Math.sin(a) * n[0]), hp[1] + r * (Math.cos(a) * u[1] + Math.sin(a) * n[1])]); }
        for (let i = 0; i < 24; i++) { fillPts.push(hp, arc[i], arc[i + 1]); linePts.push(arc[i], arc[i + 1]); }
        linePts.push(hp, arc[24]);
      }
    } else {
      const c = [[z.x - z.w / 2, z.z - z.d / 2], [z.x + z.w / 2, z.z - z.d / 2], [z.x + z.w / 2, z.z + z.d / 2], [z.x - z.w / 2, z.z + z.d / 2]];
      fillPts = [c[0], c[1], c[2], c[0], c[2], c[3]];
      linePts = [c[0], c[1], c[1], c[2], c[2], c[3], c[3], c[0]];
    }
    const toV = pts => new THREE.Float32BufferAttribute(pts.flatMap(([x, zz]) => [sx(x), 0, sz(zz)]), 3);
    const fg = new THREE.BufferGeometry(); fg.setAttribute('position', toV(fillPts)); fg.computeVertexNormals();
    const fm = new THREE.Mesh(fg, fillM); fm.position.y = 0.006; fm.userData.openId = o.id; roomG.add(fm);
    const lg = new THREE.BufferGeometry(); lg.setAttribute('position', toV(linePts));
    const lm = new THREE.LineSegments(lg, lineM); lm.position.y = 0.007; lm.userData.openId = o.id; roomG.add(lm);
  }
  // 칸막이 문이 열리는 자리 (부채꼴)
  for (const pt of S.parts) {
    if (!pLeaf(pt)) continue;
    const fillM = new THREE.MeshBasicMaterial({ color: '#2563EB', transparent: true, opacity: 0.08, depthWrite: false, side: THREE.DoubleSide });
    const lineM = new THREE.LineBasicMaterial({ color: '#2563EB', transparent: true, opacity: 0.9, depthWrite: false });
    zoneMats['p' + pt.id] = [fillM, lineM];
    const cs = pt.dside > 0 ? pt.at + pt.t : pt.at, fillPts = [], linePts = [];
    const leaves = pt.dd ? [[pt.a0 + pt.doff, 1], [pt.a0 + pt.doff + pt.dw, -1]] : [[pt.a0 + pt.doff + (pt.dlo ? 0 : pt.dw), pt.dlo ? 1 : -1]];
    const r = pt.dd ? pt.dw / 2 : pt.dw;
    for (const [ha, dir] of leaves) {  // 문짝마다 경첩에서 부채꼴
      const hp = pXZ(pt, ha, cs), arc = [];
      for (let i = 0; i <= 24; i++) { const a = i / 24 * Math.PI / 2; arc.push(pXZ(pt, ha + dir * r * Math.cos(a), cs + pt.dside * r * Math.sin(a))); }
      for (let i = 0; i < 24; i++) { fillPts.push(hp, arc[i], arc[i + 1]); linePts.push(arc[i], arc[i + 1]); }
      linePts.push(hp, arc[24]);
    }
    const toV = pts => new THREE.Float32BufferAttribute(pts.flatMap(([x, zz]) => [sx(x), 0, sz(zz)]), 3);
    const fg = new THREE.BufferGeometry(); fg.setAttribute('position', toV(fillPts));
    const fm = new THREE.Mesh(fg, fillM); fm.position.y = 0.006; roomG.add(fm);
    const lg = new THREE.BufferGeometry(); lg.setAttribute('position', toV(linePts));
    const lm = new THREE.LineSegments(lg, lineM); lm.position.y = 0.007; roomG.add(lm);
  }
  // 격자 (10cm, 50cm)
  gridG = new THREE.Group();
  for (const [step, op] of [[0.1, 0.13], [0.5, 0.32]]) {
    const pts = [];
    const cuts = cutRects().map(r => [r.x0 / 100, r.x1 / 100, r.z0 / 100, r.z1 / 100]);  // 잘라 낸 자리엔 격자 없음
    const segs = (lo, hi, holes) => { let out = [[lo, hi]]; for (const [h0, h1] of holes) out = out.flatMap(([a, b]) => (h1 <= a || h0 >= b) ? [[a, b]] : [[a, h0], [h1, b]].filter(([u, v]) => v - u > 1e-6)); return out; };
    // 잘라 낸 자리의 가장자리 선도 뺌 (방 바닥 가장자리는 벽 밑이라 안 보임)
    for (let x = 0; x <= W + 1e-6; x += step) for (const [a, b] of segs(0, D, cuts.filter(c => x > c[0] - 1e-6 && x < c[1] + 1e-6).map(c => [c[2], c[3]]))) pts.push(x - W / 2, 0, a - D / 2, x - W / 2, 0, b - D / 2);
    for (let z = 0; z <= D + 1e-6; z += step) for (const [a, b] of segs(0, W, cuts.filter(c => z > c[2] - 1e-6 && z < c[3] + 1e-6).map(c => [c[0], c[1]]))) pts.push(a - W / 2, 0, z - D / 2, b - W / 2, 0, z - D / 2);
    const geo = new THREE.BufferGeometry(); geo.setAttribute('position', new THREE.Float32BufferAttribute(pts, 3));
    const l = new THREE.LineSegments(geo, new THREE.LineBasicMaterial({ color: '#1f2a44', transparent: true, opacity: op, depthWrite: false }));
    l.position.y = 0.003; gridG.add(l);
  }
  roomG.add(gridG);
  // 방 치수 글씨
  const lb = (text, x, z) => { const e = document.createElement('div'); e.className = 'roomlb'; e.textContent = text; const o = new CSS2DObject(e); o.position.set(x, 0, z); roomG.add(o); roomLabels.push(o); };
  lb(`가로 ${mm(S.room.w)} mm`, 0, -D / 2 - t - 0.22);
  lb(`세로 ${mm(S.room.d)} mm`, -W / 2 - t - 0.45, 0);
  // 방 이름 (방이 여럿이거나 방 고치는 중) · 방 사이 벽·문·트임 표시 (방 고치는 중, 누르면 바뀜)
  roomNames = [];
  if (S.room.rooms.length > 1 || roomOn) for (const q of S.room.rooms) {
    const e = document.createElement('div'); e.className = 'roomlb rname';
    const b = document.createElement('b'); b.textContent = q.name; e.append(b, document.createElement('br'), `${mm(q.w)}×${mm(q.d)}`);
    const o = new CSS2DObject(e); o.position.set(sx(q.x + q.w / 2), 0, sz(q.z + q.d / 2)); roomG.add(o); roomNames.push(o);
  }
  if (roomOn) {
    const seen = new Set();
    for (const e of sharedEdgesOf(S.room.rooms)) {
      if (seen.has(e.key)) continue; seen.add(e.key);
      const st = jointState(e.key), m = e.a + (e.b - e.a) * 0.25, [x, z] = e.axis === 'v' ? [e.c, m] : [m, e.c];  // 가운데(■ 손잡이·문)를 비켜 둠
      const b = document.createElement('button'); b.type = 'button'; b.className = 'jtag ' + st;
      b.textContent = { wall: '벽', door: '문', open: '트임' }[st]; b.title = '눌러서 벽 → 문 → 트임';
      b.addEventListener('pointerdown', ev => ev.stopPropagation());
      b.onclick = ev => { ev.stopPropagation(); setJoint(e.key, { wall: 'door', door: 'open', open: 'wall' }[st]); };
      const o = new CSS2DObject(b); o.position.set(sx(x), 0.05, sz(z)); roomG.add(o);
    }
    // 바깥 벽: + 를 누르면 문·현관문·창문·샷시창·베란다 입구 고르기
    for (const e of EDGES) e.segs.forEach(([s0, s1, other]) => {
      if (other != null || s1 - s0 < 60) return;
      const a = s0 + (s1 - s0) * 0.72, p = [e.A[0] + (e.horiz ? a : 0) - e.n[0] * 28, e.A[1] + (e.horiz ? 0 : a) - e.n[1] * 28];
      const b = document.createElement('button'); b.type = 'button'; b.className = 'jtag ext'; b.textContent = '+ 문·창'; b.title = `${e.name}에 문·창문 달기`;
      b.addEventListener('pointerdown', ev => ev.stopPropagation());
      b.onclick = ev => { ev.stopPropagation(); extMenu(b, e.key, a); };
      const o = new CSS2DObject(b); o.position.set(sx(p[0]), 0.05, sz(p[1])); roomG.add(o);
    });
  }
  // 그림자 범위
  const R = Math.max(W, D) / 2 + 1;
  buildOutside();
  if (selWall && !EDGE[selWall.key]) clearWallSel(); else drawWallSel();
  // 기본 그래픽은 해가 뒤쪽 창으로 들어오게 (방 안에 햇살 무늬)
  sun.position.set(-R * 0.55, R * 2.0 + 2.5, -R * 1.25);
  sun.target.position.set(0, 0, 0);
  Object.assign(sun.shadow.camera, { left: -R * 2.4, right: R * 2.4, top: R * 2.4, bottom: -R * 2.4, near: 0.5, far: R * 8 + 14 });
  sun.shadow.camera.updateProjectionMatrix();
  fitTop(); fillWallOpts(); buildUnder(); updateRoomUI();
}

// ───────── 가구 메시 ─────────
const meshes = new Map();
function toScene(it) { return [(it.x - S.room.w / 2) / 100, (it.y || 0) / 100, (it.z - S.room.d / 2) / 100]; }
function buildItem(it) {
  const old = meshes.get(it.id);
  if (old) { disposeTree(old); itemsG.remove(old); }
  const g = new THREE.Group(), w = it.w / 100, d = it.d / 100, h = Math.max(it.h, 0.5) / 100;
  B[it.type](g, w, d, h, new THREE.Color(it.color), it.id, it);
  g.traverse(o => { if (o.isMesh) { o.castShadow = !isFlat(it) && !o.userData.noShadow; o.receiveShadow = true; o.userData.itemId = it.id; } });
  // 바닥 표시판 (선택·겹침)
  const plate = new THREE.Group();
  const pm = new THREE.Mesh(new THREE.PlaneGeometry(w, d), new THREE.MeshBasicMaterial({ color: '#2563EB', transparent: true, opacity: 0.18, depthWrite: false }));
  pm.rotation.x = -Math.PI / 2; pm.userData.itemId = it.id;
  const ol = new THREE.LineLoop(new THREE.BufferGeometry().setFromPoints([[-w / 2, -d / 2], [w / 2, -d / 2], [w / 2, d / 2], [-w / 2, d / 2]].map(([x, z]) => new THREE.Vector3(x, 0, z))),
    new THREE.LineBasicMaterial({ color: '#2563EB', depthTest: false, transparent: true }));
  ol.renderOrder = 5;
  plate.add(pm, ol); plate.position.y = 0.015; plate.visible = false;
  g.add(plate); g.userData.plate = plate;
  if (!isFlat(it)) {
    const blob = new THREE.Mesh(new THREE.PlaneGeometry(w + 0.22, d + 0.22), new THREE.MeshBasicMaterial({ color: '#000', alphaMap: blobTex, transparent: true, opacity: 0.42, depthWrite: false }));
    blob.rotation.x = -Math.PI / 2; blob.position.y = 0.004; blob.renderOrder = 1; g.add(blob);
  }
  
  itemsG.add(g); meshes.set(it.id, g); syncItem(it);
}
function syncItem(it) {
  const g = meshes.get(it.id); if (!g) return;
  g.position.set(...toScene(it)); g.rotation.y = it.rot * Math.PI / 180; g.visible = !it.hidden;
}
function rebuildAll() { for (const g of meshes.values()) { disposeTree(g); itemsG.remove(g); } meshes.clear(); S.items.forEach(buildItem); }

// ───────── 치수선 · 이름표 ─────────
const NDIM = 6;
const dimGeo = new THREE.BufferGeometry();
dimGeo.setAttribute('position', new THREE.Float32BufferAttribute(new Float32Array(NDIM * 3 * 2 * 3), 3));
const dimLines = new THREE.LineSegments(dimGeo, new THREE.LineBasicMaterial({ color: '#1d4ed8', depthTest: false, transparent: true }));
dimLines.renderOrder = 10; dimLines.frustumCulled = false; scene.add(dimLines);
// 치수 숫자: 누르면 그 자리에서 값을 넣어 고침 (dimSet[i]가 있는 것만)
const dimSet = Array(NDIM).fill(null);
let dimEditing = null;
const dimLabels = Array.from({ length: NDIM }, (_, i) => {
  const e = document.createElement('div'); e.className = 'dim'; const o = new CSS2DObject(e); scene.add(o);
  e.addEventListener('click', ev => { ev.stopPropagation(); editDim(i); });
  return o;
});
function dimText(i, txt) { const e = dimLabels[i].element; if (e !== dimEditing) e.textContent = txt; }
function editDim(i) {
  const f = dimSet[i], e = dimLabels[i].element; if (!f || dimEditing === e) return;
  const inp = document.createElement('input'); inp.type = 'number'; inp.step = 'any'; inp.value = parseFloat(e.textContent) || 0;  // mm
  e.textContent = ''; e.appendChild(inp); dimEditing = e; inp.focus(); inp.select();
  let done = false;
  const finish = ok => {
    if (done) return; done = true; dimEditing = null;
    const v = parseFloat(inp.value) / 10;  // mm → cm
    if (ok && !isNaN(v) && v >= 0) f(v); else refresh();
  };
  inp.addEventListener('keydown', ev => { ev.stopPropagation(); if (ev.key === 'Enter') finish(true); else if (ev.key === 'Escape') finish(false); });
  inp.addEventListener('blur', () => finish(true));
  inp.addEventListener('pointerdown', ev => ev.stopPropagation());
}
function setDim(i, A, B, tick, y, gap, set, near) {  // A·B: 장면 [x, z], tick: 끝 눈금 반쪽 [x, z]
  dimGeo.attributes.position.array.set([A[0], y, A[1], B[0], y, B[1],
    A[0] - tick[0], y, A[1] - tick[1], A[0] + tick[0], y, A[1] + tick[1],
    B[0] - tick[0], y, B[1] - tick[1], B[0] + tick[0], y, B[1] + tick[1]], i * 18);
  const l = dimLabels[i]; l.position.set((A[0] + B[0]) / 2, y, (A[1] + B[1]) / 2);
  dimText(i, mm(gap) + ' mm'); l.element.classList.toggle('near', !!near); l.visible = true;
  dimSet[i] = set || null; l.element.classList.toggle('ed', !!set);
}
// 고른 것 위의 이름표
const tagEl = document.createElement('div'); tagEl.className = 'tag';
const tagTxt = document.createElement('span'); tagEl.appendChild(tagTxt);
const tag = new CSS2DObject(tagEl); scene.add(tag);
// 이동 손잡이 ✥: 회전 손잡이처럼 고른 것 옆의 작은 동그라미. 이걸 누른 채로 끌어야만 옮겨짐 (가구 몸통을 끌면 화면만 돎 → 오터치 방지)
// 누름은 화면(canvas)에서 위치로 알아냄 — 손가락으로도 잘 눌리게
const moveEl = document.createElement('div'); moveEl.className = 'knob move-knob'; moveEl.textContent = '✥';
const moveLb = new CSS2DObject(moveEl); moveLb.visible = false; scene.add(moveLb);
const curKey = () => selId != null ? 'i' + selId : selOpen != null ? 'o' + selOpen : selPart != null ? 'p' + selPart : selOut != null ? 't' + selOut : null;
function updateMoveBtn(x, y, z) {
  if (x !== undefined) { moveLb.position.set(x, y, z); moveLb.visible = true; }
}
// 손가락은 조금 넉넉하게
function pickMoveBtn(e) {
  if (!moveLb.visible || curKey() == null || (view === 'walk' && !sel())) return false;
  const r = moveEl.getBoundingClientRect(), pad = e.pointerType === 'mouse' ? 3 : 12;
  return r.width > 0 && e.clientX >= r.left - pad && e.clientX <= r.right + pad && e.clientY >= r.top - pad && e.clientY <= r.bottom + pad;
}
const fmt = v => (Math.round(v * 10) / 10).toString();

function updateDims() {
  const it = sel(), pos = dimGeo.attributes.position;
  pos.array.fill(0);
  dimLabels.forEach((l, i) => { l.visible = false; dimSet[i] = null; }); tag.visible = false; moveLb.visible = false; hidePartUI();
  if (!it) { const o = selO(), pt = selP(), tr = selT(); if (o) openDims(o); else if (pt) partDims(pt); else { pos.needsUpdate = true; if (tr) outDims(tr); } return; }
  const a = box(it), others = live().filter(o => o !== it && !isFlat(o) && !riders.includes(o) && (isFlat(it) || vOverlap(o, it)));
  const zc = (a.z0 + a.z1) / 2, xc = (a.x0 + a.x1) / 2, W = S.room.w, D = S.room.d, y = Math.max(0.02, (it.y || 0) / 100 + 0.02), obs = others.map(box).concat(solids());
  const res = [];
  { let gap = a.x0; for (const b of obs) { if (b.z0 < a.z1 && b.z1 > a.z0 && b.x1 <= a.x0 + 0.5) gap = Math.min(gap, a.x0 - b.x1); } res.push([a.x0 - gap, zc, a.x0, zc, gap]); }
  { let gap = W - a.x1; for (const b of obs) { if (b.z0 < a.z1 && b.z1 > a.z0 && b.x0 >= a.x1 - 0.5) gap = Math.min(gap, b.x0 - a.x1); } res.push([a.x1, zc, a.x1 + gap, zc, gap]); }
  { let gap = a.z0; for (const b of obs) { if (b.x0 < a.x1 && b.x1 > a.x0 && b.z1 <= a.z0 + 0.5) gap = Math.min(gap, a.z0 - b.z1); } res.push([xc, a.z0 - gap, xc, a.z0, gap]); }
  { let gap = D - a.z1; for (const b of obs) { if (b.x0 < a.x1 && b.x1 > a.x0 && b.z0 >= a.z1 - 0.5) gap = Math.min(gap, b.z0 - a.z1); } res.push([xc, a.z1, xc, a.z1 + gap, gap]); }
  const sx = v => (v - W / 2) / 100, sz = v => (v - D / 2) / 100;
  res.forEach(([x0, z0, x1, z1, gap], i) => {
    if (gap < 0.5) return;
    const horiz = z0 === z1, tk = 0.05, s = [1, -1, 1, -1][i];
    // 숫자를 누르고 값을 넣으면 그 거리만큼 떨어지게 옮김 (위에 올린 것도 같이)
    const set = v => edit(o => {
      const d = (v - gap) * s, dx = horiz ? d : 0, dz = horiz ? 0 : d, rs = ridersOf(o);
      o.x += dx; o.z += dz; rs.forEach(r => { r.x += dx; r.z += dz; }); clampWith(o, rs); rs.forEach(syncItem);
    });
    setDim(i, [sx(x0), sz(z0)], [sx(x1), sz(z1)], horiz ? [0, tk] : [tk, 0], y, gap, set, gap < 30);
  });
  pos.needsUpdate = true;
  const [tx, ty, tz] = toScene(it);
  tag.position.set(tx, ty + it.h / 100 + 0.05, tz);
  tagTxt.textContent = drag && drag.mode === 'rot' ? `${it.name}  ${fmt(it.rot)}°` : it.name;  // 치수는 설정 칸에 있으니 이름만 (뒤를 덜 가리게)
  tagEl.classList.toggle('bad', bad.has(it.id));
  tag.visible = true;
  { const r = Math.hypot(it.w, it.d) / 200 + 0.14, k = r * Math.SQRT1_2, t = it.rot * Math.PI / 180;  // 회전 손잡이의 반대쪽(앞-왼쪽)
    updateMoveBtn(tx - k * Math.cos(t) + k * Math.sin(t), ty + 0.02, tz + k * Math.sin(t) + k * Math.cos(t)); }
}

function outDims(o) {
  const x = SX(o.x), z = SZ(o.z);
  tag.position.set(x, outH(o) + 0.1, z); tagTxt.textContent = OUT_NAME[o.kind]; tagEl.classList.remove('bad'); tag.visible = true;
  updateMoveBtn(x, 0.02, z + outR(o) / 100);
}
function openDims(o) {
  const pos = dimGeo.attributes.position, wg = wallGeo(o.wall), n = wg.n, L = wallLen(o.wall), W = S.room.w, D = S.room.d;
  let a0 = 0, a1 = L;
  for (const q of S.openings) if (q !== o && q.wall === o.wall) {
    if (q.off + q.w <= o.off + 0.5) a0 = Math.max(a0, q.off + q.w);
    if (q.off >= o.off + o.w - 0.5) a1 = Math.min(a1, q.off);
  }
  const y = 0.02, inset = 18, tk = 0.05;
  const P = a => { const p = wg.p(a); return [(p[0] + n[0] * inset - W / 2) / 100, (p[1] + n[1] * inset - D / 2) / 100]; };
  [[a0, o.off], [o.off + o.w, a1]].forEach(([s, e2], i) => {
    const gap = e2 - s; if (gap < 0.5) return;
    setDim(i, P(s), P(e2), [n[0] * tk, n[1] * tk], y, gap, i === 0 ? v => editOpen(q => (q.off = a0 + v)) : v => editOpen(q => (q.off = a1 - q.w - v)));
  });
  pos.needsUpdate = true;
  const c = wg.p(o.off + o.w / 2);
  tag.position.set((c[0] + n[0] * 10 - W / 2) / 100, (o.sill + o.h) / 100 + 0.08, (c[1] + n[1] * 10 - D / 2) / 100);
  tagTxt.textContent = OPEN[o.type].name;
  tagEl.classList.toggle('bad', badOpen.has(o.id)); tag.visible = true;
  updateMoveBtn((c[0] + n[0] * 35 - W / 2) / 100, 0.02, (c[1] + n[1] * 35 - D / 2) / 100);
}

// ───────── 겹침 상태 ─────────
let bad = new Set(), badOpen = new Set(), badPart = new Set();
function refresh() {
  bad = new Set();
  const why = {};
  for (const a of live()) {
    if (outside(a)) { bad.add(a.id); why[a.id] = '벽 밖으로 나감'; }
    for (const b of live()) if (a !== b && overlap(a, b)) { bad.add(a.id); why[a.id] = why[a.id] || `겹침: ${b.name}`; }
    if (partHit(a)) { bad.add(a.id); why[a.id] = why[a.id] || '칸막이 벽과 겹침'; }
  }
  badOpen = new Set();
  const openWhy = {};
  for (const o of S.openings) {
    const z = openZone(o);
    if (z) for (const a of live()) if (!isFlat(a) && overlap(a, z)) {
      bad.add(a.id); why[a.id] = why[a.id] || (DOORISH.includes(o.type) ? '문 열리는 자리를 막음' : '드나드는 자리를 막음');
      badOpen.add(o.id); openWhy[o.id] = openWhy[o.id] || `막힘: ${a.name}`;
    }
    for (const q of S.openings) if (q !== o && q.wall === o.wall && q.off < o.off + o.w - 0.5 && o.off < q.off + q.w - 0.5) { badOpen.add(o.id); openWhy[o.id] = '다른 문·창문과 겹침'; }
    const m = zoneMats[o.id];
    if (m) { const c = badOpen.has(o.id) ? '#DC2626' : '#2563EB'; m[0].color.set(c); m[1].color.set(c); m[0].opacity = badOpen.has(o.id) ? 0.22 : o.id === selOpen ? 0.2 : 0.12; }
  }
  badPart = new Set();
  for (const pt of S.parts) {
    const z = partZone(pt); if (!z) continue;
    for (const a of live()) if (!isFlat(a) && overlap(a, z)) { bad.add(a.id); why[a.id] = why[a.id] || '칸막이 문 열리는 자리를 막음'; badPart.add(pt.id); }
    const m = zoneMats['p' + pt.id];
    if (m) { const on = badPart.has(pt.id), c = on ? '#DC2626' : '#2563EB'; m[0].color.set(c); m[1].color.set(c); m[0].opacity = on ? 0.22 : pt.id === selPart ? 0.2 : 0.12; }
  }
  const os = $('oState'), o = selO();
  os.className = o && badOpen.has(o.id) ? 'warn' : 'ok';
  os.textContent = o ? (badOpen.has(o.id) ? openWhy[o.id] : '좋아요') : '';
  renderOpenList(openWhy);
  for (const it of S.items) {
    const g = meshes.get(it.id); if (!g) continue;
    const p = g.userData.plate, isBad = bad.has(it.id), isSel = it.id === selId;
    p.visible = isBad || isSel;
    const col = isBad ? '#DC2626' : '#2563EB';
    p.children[0].material.color.set(col); p.children[0].material.opacity = isBad ? 0.28 : 0.16;
    p.children[1].material.color.set(col);
  }
  const st = document.getElementById('selState'), it = sel();
  st.className = it && bad.has(it.id) ? 'warn' : 'ok';
  st.textContent = it ? (bad.has(it.id) ? why[it.id] : '잘 들어감') : '';
  updateDims(); updateGizmo(); renderList(why); renderPartList(); updTabCounts(); save();
}

// ───────── 끌어서 옮기기 · 돌리기 ─────────
const ray = new THREE.Raycaster(), ndc = new THREE.Vector2(), floorPlane = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0), hitV = new THREE.Vector3();
let drag = null, riders = [], downAt = null;
const el = renderer.domElement;
ray.params.Line.threshold = 0.02;
let lastPtr = null;   // 마지막으로 누른 자리 (화면 px, 손가락이면 손잡이를 넉넉히)
function setNdc(e) { lastPtr = { x: e.clientX, y: e.clientY, type: e.pointerType }; const r = el.getBoundingClientRect(); ndc.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1); ray.setFromCamera(ndc, cam()); }
function pickItem() {
  const hits = ray.intersectObjects(itemsG.children, true);
  for (const h of hits) if (h.object.userData.itemId && h.object.visible !== false) {
    let o = h.object, vis = true; while (o) { if (o.visible === false) vis = false; o = o.parent; }
    if (vis) return S.items.find(i => i.id === h.object.userData.itemId);
  }
  return null;
}
// 고른 가구를 가리키는지 (위에 올린 TV 등에 가려도 그 가구면)
function pickItemId(id) {
  if (id == null) return null;
  for (const h of ray.intersectObjects(itemsG.children, true)) if (h.object.userData.itemId === id) {
    let o = h.object, vis = true; while (o) { if (o.visible === false) vis = false; o = o.parent; }
    if (vis) return S.items.find(i => i.id === id) || null;
  }
  return null;
}
function pickOpening() {
  for (const h of ray.intersectObjects(roomG.children, true)) {
    let o = h.object, vis = true; while (o) { if (o.visible === false) vis = false; o = o.parent; }
    if (!vis) continue;
    if (h.object.userData.openId) return S.openings.find(q => q.id === h.object.userData.openId) || null;
    if (walls.includes(h.object.parent)) return null;
  }
  return null;
}
// 바깥 벽을 가리키면 {key: 방 변, a: 변 시작에서 cm} (문·창문·칸막이·가구 등이 앞에 있으면 아님)
// 위에서 보기는 벽이 화면에서 얇아, 바깥 벽 둘레 25cm 안을 눌러도 그 벽으로
function pickWall() {
  for (const h of ray.intersectObjects(roomG.children, true)) {
    let o = h.object, vis = true; while (o) { if (o.visible === false) vis = false; o = o.parent; }
    if (!vis || !h.object.isMesh) continue;
    const u = h.object.userData, g = h.object.parent;
    if (u.openId || u.partId) return null;
    if (walls.includes(g) && g.userData.key) {
      const e = EDGE[g.userData.key.split(':')[0]]; if (!e) return null;
      return { key: e.key, a: Math.round(clamp(along([h.point.x * 100 + S.room.w / 2, h.point.z * 100 + S.room.d / 2], e), 0, e.len)) };
    }
    if (h.point.y > 0.05 && !u.ground && h.object.material && h.object.material.opacity !== 0) return null;
    break;   // 바닥
  }
  if (view !== 'top') return null;
  const p = floorHit(); if (!p) return null;
  let best = null, bd = Infinity;
  for (const e of EDGES) {
    const a = along(p, e), out = -((p[0] - e.A[0]) * e.n[0] + (p[1] - e.A[1]) * e.n[1]);   // 벽 바깥쪽으로 떨어진 거리 (n은 방 안쪽)
    if (out < -25 || out > WALL_T + 25) continue;
    if (!e.segs.some(([s0, s1, id]) => id == null && a >= s0 && a <= s1)) continue;
    const dd = Math.abs(out - WALL_T / 2);
    if (dd < bd) { bd = dd; best = { key: e.key, a: Math.round(clamp(a, 0, e.len)) }; }
  }
  return best;
}
function pickPart() {
  for (const h of ray.intersectObjects(roomG.children, true)) {
    let o = h.object, vis = true; while (o) { if (o.visible === false) vis = false; o = o.parent; }
    if (!vis) continue;
    if (h.object.userData.partId) return S.parts.find(q => q.id === h.object.userData.partId) || null;
    if (h.object.userData.openId || walls.includes(h.object.parent)) return null;
  }
  return null;
}
// 칸막이 벽을 가리키면 그 벽과 벽 길이 방향 자리(a, cm)
function pickPartHit() {
  for (const h of ray.intersectObjects(roomG.children, true)) {
    let o = h.object, vis = true; while (o) { if (o.visible === false) vis = false; o = o.parent; }
    if (!vis) continue;
    if (h.object.userData.partId) {
      const pt = S.parts.find(q => q.id === h.object.userData.partId); if (!pt) return null;
      return { pt, a: pAC(pt, [h.point.x * 100 + S.room.w / 2, h.point.z * 100 + S.room.d / 2])[0] };
    }
    if (h.object.userData.openId || walls.includes(h.object.parent)) return null;
  }
  return null;
}
// 칸막이 벽의 a 자리(없으면 가운데)에 90cm 문 달기
function addPartDoorAt(pt, a) {
  if (selPart !== pt.id) selectPart(pt.id);
  editPart(p => { p.dw = Math.min(90, p.len - 10); p.dk = 'door'; p.doff = a == null ? null : a - p.a0 - p.dw / 2; });
  toast('문을 달았어요 · ⇔ 끌어 옮기고 ● 끌어 폭을 바꿔요');
}
function floorHit() { if (!ray.ray.intersectPlane(floorPlane, hitV)) return null; return [hitV.x * 100 + S.room.w / 2, hitV.z * 100 + S.room.d / 2]; }

// 위에 올라간 물건(TV 등)은 같이 움직이고 같이 돎
function ridersOf(it) { const ab = box(it); return live().filter(o => o !== it && o.yAuto && Math.abs((o.y || 0) - ((it.y || 0) + it.h)) < 0.6 && inBox(ab, o.x, o.z)); }
const norm = d => ((d % 360) + 360) % 360;
function turn(it, d, list) {
  const r = d * Math.PI / 180, c = Math.cos(r), s = Math.sin(r);
  for (const o of list) { const lx = o.x - it.x, lz = o.z - it.z; o.x = it.x + lx * c + lz * s; o.z = it.z - lx * s + lz * c; o.rot = norm(o.rot + d); syncItem(o); }
  it.rot = norm(it.rot + d);
}
function clampWith(it, list) { const x0 = it.x, z0 = it.z; clampInside(it); for (const o of list) { o.x += it.x - x0; o.z += it.z - z0; syncItem(o); } }

// 회전 고리: 선택한 가구 둘레의 파란 고리 + 앞쪽 손잡이
const gizmo = new THREE.Group(); gizmo.visible = false; scene.add(gizmo);
const gzMat = new THREE.MeshBasicMaterial({ color: '#2563EB', transparent: true, opacity: 0.75, depthTest: false, side: THREE.DoubleSide });
const gzHitMat = new THREE.MeshBasicMaterial({ transparent: true, opacity: 0, depthTest: false, depthWrite: false, side: THREE.DoubleSide });
const knobEl = document.createElement('div'); knobEl.className = 'knob'; knobEl.textContent = '↻';
const knobLb = new CSS2DObject(knobEl);
let gzR = -1, gzParts = [];
function buildGizmo(r) {
  gizmo.children.slice().forEach(c => { if (c !== knobLb) { c.geometry?.dispose(); gizmo.remove(c); } });
  const flat = m => { m.rotation.x = -Math.PI / 2; m.renderOrder = 7; gizmo.add(m); return m; };
  const ring = flat(new THREE.Mesh(new THREE.RingGeometry(r - 0.022, r, 96), gzMat));
  const hit = flat(new THREE.Mesh(new THREE.RingGeometry(r - 0.12, r + 0.1, 64), gzHitMat));
  const knob = flat(new THREE.Mesh(new THREE.CircleGeometry(0.12, 32), gzHitMat));
  const k = r * Math.SQRT1_2;  // 손잡이는 앞-오른쪽 대각선: 치수선과 안 겹치게
  knob.position.set(k, 0, k);
  knobLb.position.set(k, 0, k); gizmo.add(knobLb);
  gzParts = [hit, knob]; gzR = r; gizmo.userData.ring = ring;
}
function updateGizmo() {
  const it = sel();
  gizmo.visible = !!it && !(drag && drag.mode === 'move');
  knobLb.visible = gizmo.visible;
  if (!gizmo.visible) return;
  const r = Math.hypot(it.w, it.d) / 200 + 0.14;
  if (Math.abs(r - gzR) > 0.001) buildGizmo(r);
  const [x, y, z] = toScene(it);
  gizmo.position.set(x, y + 0.02, z); gizmo.rotation.y = it.rot * Math.PI / 180;
}
// 마우스를 올렸을 때: 옮기는 중인 것 위는 손 모양, 고를 수 있는 것 위는 손가락
function updateHover() {
  if (drag || view === 'walk' || tapeOn) return;
  if (lastMove && pickMoveBtn(lastMove)) { hoverGizmo(false); moveEl.classList.add('on'); el.style.cursor = 'move'; return; }
  moveEl.classList.remove('on');
  const hk = lastMove && pickHandle(lastMove);
  for (const [k2, o] of Object.entries(PH)) o.element.classList.toggle('on', k2 === hk);
  if (hk) { hoverGizmo(false); ghost.visible = false; el.style.cursor = hk === 'door' ? 'grab' : 'ew-resize'; return; }
  const g = pickGizmo(); hoverGizmo(g);
  const it = pickItem(), op = !it && pickOpening(), pp = !it && !op && pickPart();
  const wh = !it && !op && !pp ? pickWall() : null;
  if ((wh && wh.key) !== (hovWall && hovWall.key)) { hovWall = wh; drawWallSel(); }
  const k = it ? 'i' + it.id : op ? 'o' + op.id : pp ? 'p' + pp.id : wh ? 'w' : pickOut() ? 't' : null;
  // 고른 막힌 칸막이 벽 위: 누르면 문이 생길 자리를 미리 보여 줌
  const ph = pp && pp.id === selPart && !pp.dw ? pickPartHit() : null;
  if (ph && ph.pt === pp) {
    const a = clamp(ph.a, pp.a0 + 45, pp.a0 + pp.len - 45), [x, z] = pXZ(pp, a, pp.at + pp.t / 2);
    ghost.position.set(SX(x), Math.min(1.2, S.room.h / 200), SZ(z)); ghost.visible = true;
  } else ghost.visible = false;
  el.style.cursor = g ? 'grab' : ph ? 'copy' : k ? 'pointer' : '';
}
function pickGizmo() {
  if (!gizmo.visible) return false;
  if (lastPtr && knobLb.visible) {   // ↻ 단추: 화면에서 비켜 놓은 자리 그대로 (손가락은 둘레 12px 더)
    const r = knobEl.getBoundingClientRect(), pad = lastPtr.type === 'mouse' ? 2 : 12;
    if (r.width > 0 && lastPtr.x >= r.left - pad && lastPtr.x <= r.right + pad && lastPtr.y >= r.top - pad && lastPtr.y <= r.bottom + pad) return true;
  }
  return ray.intersectObjects(gzParts, false).length > 0;
}
function hoverGizmo(on) { gzMat.opacity = on ? 1 : 0.75; knobEl.classList.toggle('on', on); }

// 화면을 누르고 있는 동안은 이름표를 흐리게: 손가락·마우스 아래 뒤 사물이 보이게
el.addEventListener('pointerdown', () => tagEl.classList.add('faded'), true);
for (const ev of ['pointerup', 'pointercancel']) el.addEventListener(ev, () => tagEl.classList.remove('faded'));
// ───────── 걸어 보기 손가락: 한 손가락 끌기 = 방향 돌리기, 두 손가락 끌기 = 3인칭이면 아바타 둘레로 카메라만 돌리기, 오므리기·벌리기 = 확대·축소 ─────────
const wt = new Map();   // 화면에 닿은 손가락 (pointerId → 자리)
let wt2 = null;         // 두 손가락의 가운데·사이 거리
function wtMid() { const [a, b] = [...wt.values()]; return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, d: Math.hypot(a.x - b.x, a.y - b.y) }; }
function walkZoom(r) {  // r < 1 이면 가까이
  if (AV && AV.isThird()) walk.zoom = clamp((walk.zoom || 1) * r, 0.45, 2.2);
  else { persp.fov = clamp(persp.fov * r, 25, 80); persp.updateProjectionMatrix(); }
}
function walkTouchDown(e) {
  if (wt.size >= 2) return;
  wt.set(e.pointerId, { x: e.clientX, y: e.clientY });
  try { el.setPointerCapture(e.pointerId); } catch { /* 이미 뗀 손가락 */ }
  if (wt.size === 2) wt2 = wtMid();
}
function walkTouchMove(e) {
  const p = wt.get(e.pointerId); if (!p) return;
  const dx = e.clientX - p.x, dy = e.clientY - p.y; p.x = e.clientX; p.y = e.clientY;
  if (wt.size === 1) { walk.yaw -= dx * 0.0045; walk.pitch = clamp(walk.pitch - dy * 0.0045, -1.2, 1.2); return; }
  const m = wtMid(), mx = m.x - wt2.x, my = m.y - wt2.y;
  if (AV && AV.isThird()) { walk.oy -= mx * 0.006; walk.op = clamp(walk.op - my * 0.006, -1.2 - walk.pitch, 1.2 - walk.pitch); }
  else { walk.yaw -= mx * 0.0045; walk.pitch = clamp(walk.pitch - my * 0.0045, -1.2, 1.2); }
  if (wt2.d > 20 && m.d > 20) walkZoom(wt2.d / m.d);
  wt2 = m;
}
function walkTouchUp(e) { wt.delete(e.pointerId); wt2 = wt.size === 2 ? wtMid() : null; }
el.addEventListener('wheel', e => { if (view !== 'walk') return; e.preventDefault(); walkZoom(e.deltaY > 0 ? 1.1 : 1 / 1.1); }, { passive: false });

el.addEventListener('pointerdown', e => {
  // 걸어 보기: 마우스 오른쪽 끌기 = 몸과 함께 둘러보기, 왼쪽 끌기 = 3인칭이면 아바타 둘레로 카메라만 돌리기 (손가락은 위 walkTouch…). 그 밖에는 왼쪽 단추만
  // 걸어 보기에서 고른 가구: ✥·↻ 고리를 누른 채 끌면 평면·3D와 똑같이 옮기고 돌림 (손가락도)
  if (view === 'walk' && !drag && sel() && (e.pointerType !== 'mouse' || e.button === 0)) {
    setNdc(e);
    if (pickMoveBtn(e)) startMove(e); else if (pickGizmo()) startRot(e);
    if (drag) { downAt = null; walkTap = null; return; }   // 손을 떼도 문 열기·고르기로 치지 않음
  }
  if (view === 'walk' && e.pointerType === 'touch') { walkTouchDown(e); return; }
  if (drag || (e.pointerType === 'mouse' && (view === 'walk' ? e.button !== 0 && e.button !== 2 : e.button !== 0))) return;
  setNdc(e);
  downAt = [e.clientX, e.clientY];
  if (view === 'walk') { const orbit = e.button === 0 && AV && AV.isThird(); drag = { mode: orbit ? 'orbit' : 'look', id: e.pointerId, x: e.clientX, y: e.clientY }; el.setPointerCapture(e.pointerId); el.style.cursor = 'grabbing'; return; }
  if (tapeOn) return;
  if (underMode) { underDown(e); return; }
  if (roomOn) { roomDown(e); return; }
  if (drawOn) { startDraw(e); return; }
  const hk = pickHandle(e);
  if (hk) { startHandle(e, hk); return; }
  if (pickMoveBtn(e)) { startMove(e); return; }
  if (pickGizmo()) { startRot(e); return; }
  // 그 밖에는 아무것도 하지 않음: 화면 돌리기·이동이 되고, 손을 떼면(누르기) 고름 (endDrag)
});
// ↻ 고리를 누른 채로 끌기 시작: 고른 가구를 돌림
function startRot(e) {
  const it = sel(), p = floorHit(); if (!it || !p) return;
  ctl().enabled = false; riders = ridersOf(it);
  drag = { mode: 'rot', it, id: e.pointerId, a0: Math.atan2(p[0] - it.x, p[1] - it.z), r0: it.rot };
  el.setPointerCapture(e.pointerId); el.style.cursor = 'grabbing'; hoverGizmo(true);
}
// ✥를 누른 채로 끌기 시작: 고른 것을 손잡이와 함께 옮김
function startMove(e) {
  const p = floorHit(); if (!p) return;
  const it = sel(), pp = selP(), op = selO(), tr = selT();
  ctl().enabled = false;
  if (tr) drag = { mode: 'out', o: tr, id: e.pointerId, ox: tr.x - p[0], oz: tr.z - p[1] };
  else if (it) {
    riders = ridersOf(it);
    drag = { mode: 'move', it, id: e.pointerId, ox: it.x - p[0], oz: it.z - p[1], sx: it.x, sz: it.z, last: [it.x, it.z], rs: riders.map(o => [o, o.x, o.z]) };
  } else if (pp) drag = { mode: 'part', pt: pp, id: e.pointerId, gx: p[0], gz: p[1], at0: pp.at, a00: pp.a0 };
  else if (op) drag = { mode: 'open', o: op, id: e.pointerId, grab: along(p, EDGE[op.wall]) - op.off };
  else { ctl().enabled = true; return; }
  el.setPointerCapture(e.pointerId); el.style.cursor = 'grabbing'; moveEl.classList.add('on');
}
// 칸막이 손잡이 끌기: ■ 벽 끝(길이), ● 문 끝(폭), ⇔ 문 옮기기
function startHandle(e, k) {
  const p = floorHit(), pt = selP(); if (!p || !pt) return;
  ctl().enabled = false;
  drag = { mode: 'ph', k, pt, id: e.pointerId, grab: pAC(pt, p)[0] - (pt.a0 + pt.doff) };
  el.setPointerCapture(e.pointerId); el.style.cursor = 'grabbing'; PH[k].element.classList.add('on');
}
const snapG = v => (gridStep > 0 ? Math.round(v / gridStep) * gridStep : v);
function moveHandle(p) {
  const pt = drag.pt, a = pAC(pt, p)[0], span = pSpan(pt), end = pt.a0 + pt.len, dAbs = pt.a0 + pt.doff;
  if (drag.k === 'end0') {
    let na = snapG(a); if (magnet && Math.abs(na) < 10) na = 0;
    na = clamp(na, 0, end - 20); pt.a0 = na; pt.len = end - na; pt.doff = dAbs - na;
  } else if (drag.k === 'end1') {
    let ne = snapG(a); if (magnet && Math.abs(span - ne) < 10) ne = span;
    pt.len = clamp(ne, pt.a0 + 20, span) - pt.a0;
  } else if (drag.k === 'dl') {
    const r = dAbs + pt.dw, na = clamp(snapG(a), pt.a0, r - 30); pt.doff = na - pt.a0; pt.dw = r - na;
  } else if (drag.k === 'dr') {
    pt.dw = clamp(snapG(a) - dAbs, 30, end - dAbs);
  } else {
    let off = snapG(a - drag.grab) - pt.a0;
    if (magnet) { if (Math.abs(off) < 8) off = 0; if (Math.abs(pt.len - pt.dw - off) < 8) off = pt.len - pt.dw; }
    pt.doff = off;
  }
  clampPart(pt); buildRoom(); refresh(); fillPart();
}
// 벽 그리기: 바닥을 누른 채 끌면 가로·세로 중 더 긴 쪽으로 칸막이 벽이 생김
let drawOn = false;
function setDraw(on) {
  drawOn = on; $('drawBtn').classList.toggle('on', on); $('pDraw').classList.toggle('on', on);
  if (on) { if (tapeOn) setTapeMode(false); if (roomOn) setRoomMode(false); if (underMode) setUnderMode(null); if (view === 'walk') setView('3d'); select(null); toast('바닥에서 끌어 칸막이 벽을 그려요 · Esc 그만'); }
  el.style.cursor = on ? 'crosshair' : ''; setHint();
}
function startDraw(e) {
  const p = floorHit(); if (!inRoom(p)) return;
  const s = [snapG(p[0]), snapG(p[1])];
  const pt = { id: S.nextId++, axis: 'v', at: s[0] - 5, a0: s[1], len: 20, t: 10, dw: 0, doff: null, dh: 210 };
  clampPart(pt); S.parts.push(pt); selPart = pt.id;
  ctl().enabled = false;
  drag = { mode: 'draw', pt, s, id: e.pointerId, len: 0 };
  el.setPointerCapture(e.pointerId); buildRoom(); refresh();
}
function moveDraw(p) {
  const pt = drag.pt, s = drag.s, q = [snapG(p[0]), snapG(p[1])], v = Math.abs(q[1] - s[1]) >= Math.abs(q[0] - s[0]);
  pt.axis = v ? 'v' : 'h';
  const [sa, sc] = pAC(pt, s), qa = pAC(pt, q)[0], span = pSpan(pt);
  let lo = Math.min(sa, qa), hi = Math.max(sa, qa);
  if (magnet) { if (lo < 10) lo = 0; if (span - hi < 10) hi = span; }
  pt.at = sc - pt.t / 2; pt.a0 = lo; pt.len = Math.max(20, hi - lo); drag.len = hi - lo;
  clampPart(pt); buildRoom(); refresh();
}
function endDraw() {
  const pt = drag.pt, ok = drag.len >= 40;
  drag = null; ctl().enabled = true;
  if (!ok) { S.parts = S.parts.filter(q => q !== pt); selPart = null; buildRoom(); refresh(); toast('400mm보다 길게 끌어야 벽이 생겨요'); return; }
  setDraw(false); selectPart(pt.id); toast('벽을 세웠어요 · 벽을 한 번 더 누르면 그 자리에 문');
}
function moveTo(rx, rz) {
  drag.last = [rx, rz];
  place(drag.it, rx, rz);
  for (const [o, x, z] of drag.rs) { o.x = x + drag.it.x - drag.sx; o.z = z + drag.it.z - drag.sz; syncItem(o); }
  syncItem(drag.it); refresh(); fillSel(true);
}
let lastMove = null;
el.addEventListener('pointermove', onPtrMove);
function onPtrMove(e) {
  if (wt.has(e.pointerId)) { walkTouchMove(e); return; }
  setNdc(e); lastMove = e;
  if (!drag && placing) { if (e.pointerType === 'mouse') ghostTo(floorHit()); el.style.cursor = 'copy'; return; }
  if (!drag) {
    if (view === 'walk') {
      const mb = pickMoveBtn(e), g = !mb && pickGizmo();
      moveEl.classList.toggle('on', mb); hoverGizmo(g);
      el.style.cursor = mb ? 'move' : g ? 'grab' : pickItem() ? 'pointer' : 'grab';
      return;
    }
    if (drawOn) { el.style.cursor = 'crosshair'; ghost.visible = false; return; }
    if (underMode) { underHover(); return; }
    if (roomOn) { roomHover(); return; }
    if (tapeOn) {
      el.style.cursor = 'crosshair';
      if (tapeCur) { const p = floorHit(); if (p) setTape(tapeCur, tapeCur.a, tapeSnap(p, e.shiftKey, tapeCur.a)); }
      return;
    }
    updateHover(); return;
  }
  if (e.pointerId !== drag.id) return;
  if (drag.mode === 'orbit') {   // 카메라만 아바타 둘레로 (걷기 시작하면 천천히 뒤로 돌아옴)
    walk.oy -= (e.clientX - drag.x) * 0.0045; walk.op = clamp(walk.op - (e.clientY - drag.y) * 0.0045, -1.2 - walk.pitch, 1.2 - walk.pitch);
    drag.x = e.clientX; drag.y = e.clientY; return;
  }
  if (drag.mode === 'look') {
    walk.yaw -= (e.clientX - drag.x) * 0.0045; walk.pitch = clamp(walk.pitch - (e.clientY - drag.y) * 0.0045, -1.2, 1.2);
    drag.x = e.clientX; drag.y = e.clientY; return;
  }
  const p = floorHit(); if (!p) return;
  if (drag.mode === 'ph') { moveHandle(p); return; }
  if (drag.mode === 'draw') { moveDraw(p); return; }
  if (drag.mode === 'rmv' || drag.mode === 'rsz') { roomDragMove(p); return; }
  if (drag.mode === 'under') { const u = S.room.under; u.x = Math.round(drag.x0 + p[0] - drag.g[0]); u.z = Math.round(drag.z0 + p[1] - drag.g[1]); buildUnder(); return; }
  if (drag.mode === 'part') {
    const pt = drag.pt, v = pt.axis === 'v', dx = p[0] - drag.gx, dz = p[1] - drag.gz, span = v ? S.room.d : S.room.w;
    let at = drag.at0 + (v ? dx : dz), a0 = drag.a00 + (v ? dz : dx);
    if (gridStep > 0) { at = Math.round(at / gridStep) * gridStep; a0 = Math.round(a0 / gridStep) * gridStep; }
    if (magnet) { if (Math.abs(a0) < 10) a0 = 0; if (Math.abs(span - pt.len - a0) < 10) a0 = span - pt.len; }
    pt.at = at; pt.a0 = a0; clampPart(pt); buildRoom(); refresh(); fillPart(true);
    return;
  }
  if (drag.mode === 'out') {
    const o = drag.o; o.x = p[0] + drag.ox; o.z = p[1] + drag.oz; clampOut(o); syncOut(o); updateDims();
    return;
  }
  if (drag.mode === 'open') {
    const o = drag.o;
    let k = o.wall, bd = segDist(p, EDGE[o.wall]) - 5;  // 지금 벽을 조금 더 좋아함 (모서리에서 왔다 갔다 안 하게)
    for (const e2 of EDGES) { const d = segDist(p, e2); if (d < bd) { bd = d; k = e2.key; } }
    if (k !== o.wall) { o.wall = k; drag.grab = Math.min(o.w, wallLen(k)) / 2; }
    let off = along(p, EDGE[k]) - drag.grab;
    if (gridStep > 0) off = Math.round(off / gridStep) * gridStep;
    const L = wallLen(k);
    if (magnet) { if (Math.abs(off) < 8) off = 0; if (Math.abs(L - o.w - off) < 8) off = L - o.w; }
    o.off = off; clampOpening(o); buildRoom(); refresh(); fillOpen(true);
    return;
  }
  if (drag.mode === 'rot') {
    const it = drag.it, step = e.shiftKey ? 1 : 15;
    const a = Math.atan2(p[0] - it.x, p[1] - it.z);
    const target = norm(Math.round((drag.r0 + (a - drag.a0) * 180 / Math.PI) / step) * step);
    const d = ((target - it.rot + 540) % 360) - 180;
    if (d) { turn(it, d, riders); syncItem(it); refresh(); fillSel(true); }
    return;
  }
  moveTo(p[0] + drag.ox, p[1] + drag.oz);
}
// 끄는 중에 손가락·마우스가 화면 가장자리에 닿으면 그쪽으로 화면을 같이 옮김 (끌던 것도 손가락 아래로 따라옴)
const EDGE_PAN = new Set(['move', 'out', 'part', 'open', 'under', 'rmv', 'rsz', 'ph', 'draw']);
function edgePanStep(dt) {
  if (!drag || !EDGE_PAN.has(drag.mode) || !lastMove || lastMove.pointerId !== drag.id || view === 'walk') return;
  const r = el.getBoundingClientRect(), m = Math.min(56, Math.min(r.width, r.height) * 0.12);
  const ex = (x, lo, hi) => (x < lo + m ? -(lo + m - x) / m : x > hi - m ? (x - (hi - m)) / m : 0);
  let mx = ex(lastMove.clientX, r.left, r.right), my = -ex(lastMove.clientY, r.top, r.bottom);  // 화면 오른쪽·위쪽이 +
  mx = clamp(mx, -1, 1); my = clamp(my, -1, 1);
  if (!mx && !my) return;
  let d, t;
  if (view === 'top') {
    const up = new THREE.Vector3(-Math.sin(topAng), 0, -Math.cos(topAng)), right = new THREE.Vector3(-up.z, 0, up.x);
    const sp = (ortho.top - ortho.bottom) / ortho.zoom * 0.9 * dt;
    d = up.multiplyScalar(my * sp).add(right.multiplyScalar(mx * sp)); t = ctlT.target;
  } else {
    t = ctl3.target;
    const off = persp.position.clone().sub(t), fwd = new THREE.Vector3(-off.x, 0, -off.z).normalize(), right = new THREE.Vector3(-fwd.z, 0, fwd.x);
    const sp = Math.max(1.5, off.length() * 0.5) * dt;
    d = fwd.multiplyScalar(my * sp).add(right.multiplyScalar(mx * sp));
  }
  // 집 밖으로 끝없이 흘러가지 않게
  const hx = S.room.w / 200 + 0.5, hz = S.room.d / 200 + 0.5;
  d.x = clamp(t.x + d.x, -hx, hx) - t.x; d.z = clamp(t.z + d.z, -hz, hz) - t.z;
  if (Math.abs(d.x) < 1e-6 && Math.abs(d.z) < 1e-6) return;
  cam().position.add(d); t.add(d); cam().updateMatrixWorld();
  onPtrMove(lastMove);
}
// 옮기는 중에 휠을 굴리면 15°씩 돌리기
el.addEventListener('wheel', e => {
  if (!drag || drag.mode !== 'move') return;
  e.preventDefault(); e.stopImmediatePropagation();
  const it = drag.it, x0 = it.x, z0 = it.z;
  turn(it, e.deltaY > 0 ? -15 : 15, riders);
  for (const r of drag.rs) { r[1] = r[0].x - (x0 - drag.sx); r[2] = r[0].z - (z0 - drag.sz); }
  moveTo(...drag.last);
}, { passive: false, capture: true });
function endDrag(e) {
  if (wt.has(e.pointerId)) { walkTouchUp(e); return; }
  if (lpFired) { lpFired = false; downAt = null; return; }  // 길게 눌러 메뉴를 연 손가락을 뗀 것
  if (drag && e.pointerId === drag.id) {
    if (drag.mode === 'look' || drag.mode === 'orbit') { drag = null; downAt = null; el.style.cursor = 'grab'; return; }
    if (drag.mode === 'draw') { endDraw(); downAt = null; return; }
    if (drag.mode === 'rmv' || drag.mode === 'rsz') { endRoomDrag(e); downAt = null; return; }
    if (drag.mode === 'under') { drag = null; ctl().enabled = true; downAt = null; refresh(); return; }
    if (drag.mode === 'ph') { Object.values(PH).forEach(o => o.element.classList.remove('on')); ptbSig = ''; }
    if (drag.mode === 'rot') { clampWith(drag.it, riders); syncItem(drag.it); }
    drag = null; riders = []; ctl().enabled = true; el.style.cursor = 'grab'; moveEl.classList.remove('on'); refresh(); fillSel();
  } else if (downAt && !drag && Math.hypot(e.clientX - downAt[0], e.clientY - downAt[1]) < 5) {
    setNdc(e);
    if (placing) placeTap();
    else if (tapeOn) tapeClick(e);
    else if (underMode === 's1' || underMode === 's2') underTap();
    else if (roomOn || underMode) { /* 방 고르기는 누를 때 */ }
    else if (!pickGizmo()) {
      const it = pickItem(), op = !it && pickOpening(), pp = !it && !op && pickPart();
      if (it) { if (it.id !== selId) select(it.id); }
      else if (op) { if (op.id !== selOpen) selectOpen(op.id); }
      else if (pp) {
        if (pp.id !== selPart) selectPart(pp.id);
        else if (!pp.dw) { const h = pickPartHit(); addPartDoorAt(pp, h && h.pt === pp ? h.a : null); }  // 고른 막힌 벽을 한 번 더 누르면 그 자리에 문
      }
      else { const w = pickWall(); if (w) selectWall(w); else { const tr = pickOut(); if (tr) { if (tr.id !== selOut) selectOut(tr.id); } else select(null); } }
    }
  }
  downAt = null;
}
el.addEventListener('pointerup', endDrag);
el.addEventListener('pointercancel', endDrag);

let gridStep = 5, magnet = true;
function place(it, rx, rz) {
  const e = ext(it), W = S.room.w, D = S.room.d;
  let x = rx, z = rz;
  if (gridStep > 0) { x = Math.round((rx - e.hx) / gridStep) * gridStep + e.hx; z = Math.round((rz - e.hz) / gridStep) * gridStep + e.hz; }
  if (magnet) {
    const T = 8, cx = [e.hx, W - e.hx], cz = [e.hz, D - e.hz];
    const bs = live().filter(o => !(o === it || riders.includes(o) || isFlat(o) !== isFlat(it))).map(box).concat(solids());
    for (const b of bs) {
      if (rz + e.hz > b.z0 - 30 && rz - e.hz < b.z1 + 30) cx.push(b.x1 + e.hx, b.x0 - e.hx, b.x0 + e.hx, b.x1 - e.hx);
      if (rx + e.hx > b.x0 - 30 && rx - e.hx < b.x1 + 30) cz.push(b.z1 + e.hz, b.z0 - e.hz, b.z0 + e.hz, b.z1 - e.hz);
    }
    let bx_ = null, bd = T; for (const c of cx) if (Math.abs(c - rx) < bd) { bd = Math.abs(c - rx); bx_ = c; }
    let bz_ = null, bdz = T; for (const c of cz) if (Math.abs(c - rz) < bdz) { bdz = Math.abs(c - rz); bz_ = c; }
    if (bx_ !== null) x = bx_; if (bz_ !== null) z = bz_;
  }
  it.x = x; it.z = z; clampInside(it);
  if (TYPES[it.type].stack) {
    let top = null;
    for (const o of live()) if (o !== it && !riders.includes(o) && TYPES[o.type].surface && inBox(box(o), it.x, it.z)) top = Math.max(top ?? 0, (o.y || 0) + o.h);
    if (top !== null) { it.y = top; it.yAuto = true; } else if (it.yAuto) { it.y = 0; it.yAuto = false; }
  }
}

// ───────── 카메라 ─────────
const ctl3 = new OrbitControls(persp, el);
ctl3.enableDamping = true; ctl3.maxPolarAngle = Math.PI * 0.46; ctl3.minDistance = 1.2; ctl3.maxDistance = 30;
ctl3.mouseButtons = { LEFT: THREE.MOUSE.PAN, MIDDLE: THREE.MOUSE.DOLLY, RIGHT: THREE.MOUSE.ROTATE };  // 빈 곳 왼쪽 끌기 = 이동, 오른쪽 끌기 = 돌리기
ctl3.screenSpacePanning = false;  // 이동은 바닥을 따라
const ctlT = new OrbitControls(ortho, el);
ctlT.enableRotate = false; ctlT.screenSpacePanning = true; ctlT.minZoom = 0.4; ctlT.maxZoom = 8;
ctlT.mouseButtons = { LEFT: THREE.MOUSE.PAN, MIDDLE: THREE.MOUSE.DOLLY, RIGHT: null };  // 오른쪽 끌기는 topTurn이 돌림
ctlT.touches = { ONE: THREE.TOUCH.PAN, TWO: THREE.TOUCH.DOLLY_PAN };
ctl3.touches = { ONE: THREE.TOUCH.PAN, TWO: THREE.TOUCH.DOLLY_ROTATE };  // 휴대폰 3D: 한 손가락 = 화면 이동, 두 손가락 끌기 = 돌리기 · 오므려 확대
ctlT.zoomToCursor = true;  // 휠로 마우스가 있는 곳을 확대
ctlT.enabled = false;
let view = '3d', topRot = 0, topAng = 0;  // 위에서 보기 돌린 각 (topRot은 가장 가까운 90° 칸 번호)
// 화면 단추: 확대 · 축소 · 다 보이게 · 90° 돌리기 (위에서 보기는 위쪽 방향을, 3D는 보는 방향을 돌림)
const TOP_UP = [[0, 0, -1], [-1, 0, 0], [0, 0, 1], [1, 0, 0]];
// 위에서 보기 돌리기: 화면 위쪽이 가리키는 바닥 방향을 topAng만큼 돌림 (0 = 북쪽(-z))
function setTopAng(a, quiet) {
  topAng = Math.atan2(Math.sin(a), Math.cos(a));
  topRot = ((Math.round(topAng / (Math.PI / 2)) % 4) + 4) % 4;
  ortho.up.set(-Math.sin(topAng), 0, -Math.cos(topAng));
  if (!quiet) fitTop();
  ctlT.update(); updateDims();
}
// 위에서 보기 오른쪽 끌기: 화면 가운데를 축으로 자유롭게 돌림
let topTurn = null;
function topTurnDown(e) {
  if (view !== 'top' || e.button !== 2 || e.pointerType !== 'mouse') return;
  const r = el.getBoundingClientRect(), cx = r.left + r.width / 2, cy = r.top + r.height / 2;
  topTurn = { cx, cy, a0: Math.atan2(e.clientY - cy, e.clientX - cx), ang: topAng, id: e.pointerId };
}
addEventListener('pointermove', e => {
  if (!topTurn || e.pointerId !== topTurn.id) return;
  const a = Math.atan2(e.clientY - topTurn.cy, e.clientX - topTurn.cx);
  setTopAng(topTurn.ang + (a - topTurn.a0), true);
});
addEventListener('pointerup', e => { if (topTurn && e.pointerId === topTurn.id) { topTurn = null; fitTop(); } });
function camZoom(f) {
  if (view === 'top') { ortho.zoom = clamp(ortho.zoom * f, ctlT.minZoom, ctlT.maxZoom); ortho.updateProjectionMatrix(); }
  else if (view === '3d') { const t = ctl3.target, off = persp.position.clone().sub(t); persp.position.copy(t).add(off.setLength(clamp(off.length() / f, ctl3.minDistance, ctl3.maxDistance))); ctl3.update(); }
}
function camFit() {
  if (view === 'top') { ortho.zoom = 1; ortho.position.set(0, 30, 0); ctlT.target.set(0, 0, 0); ortho.updateProjectionMatrix(); ctlT.update(); }
  else fit3d();
}
function camRot() {
  if (view === 'top') setTopAng((Math.round(topAng / (Math.PI / 2)) + 1) * Math.PI / 2);
  else if (view === '3d') { const t = ctl3.target, off = persp.position.clone().sub(t); off.applyAxisAngle(new THREE.Vector3(0, 1, 0), -Math.PI / 2); persp.position.copy(t).add(off); ctl3.update(); }
}
// 키보드로 카메라 (위에서 보기·3D): WASD(아무것도 안 골랐으면 방향키도) 화면 이동, Q·E 돌리기(가구 고른 중엔 가구를 돌림), + − 확대, F 다 보이게
const camKeys = new Set();
const CAM_MOVE = { w: [0, 1], s: [0, -1], a: [-1, 0], d: [1, 0], arrowup: [0, 1], arrowdown: [0, -1], arrowleft: [-1, 0], arrowright: [1, 0] };
function camKeyDown(e) {
  if (view === 'walk' || e.altKey) return false;
  const k = e.key.toLowerCase(), picked = sel() || selP() || selO() || selT();
  if (k in CAM_MOVE && (!k.startsWith('arrow') || !picked)) { e.preventDefault(); camKeys.add(k); if (e.shiftKey) camKeys.add('shift'); return true; }
  if ((k === 'q' || k === 'e') && !sel()) {
    if (view === 'top') { if (!e.repeat) setTopAng((Math.round(topAng / (Math.PI / 2)) + (k === 'e' ? 1 : -1)) * Math.PI / 2); }  // 위에서 보기는 90°씩
    else camKeys.add(k);
    return true;
  }
  if (k === '+' || k === '=') { camZoom(1.15); return true; }
  if (k === '-' || k === '_') { camZoom(1 / 1.15); return true; }
  if (k === 'f' && !e.repeat) { camFit(); return true; }
  return false;
}
addEventListener('keyup', e => { const k = e.key.toLowerCase(); camKeys.delete(k); if (k === 'shift') camKeys.delete('shift'); });
addEventListener('blur', () => camKeys.clear());
function camKeyStep(dt) {
  if (/INPUT|SELECT|TEXTAREA/.test(document.activeElement.tagName)) { camKeys.clear(); return; }
  let mx = 0, my = 0;
  for (const k of camKeys) { const m = CAM_MOVE[k]; if (m) { mx += m[0]; my += m[1]; } }
  const fast = camKeys.has('shift') ? 2.5 : 1;
  if (view === 'top') {
    if (!mx && !my) return;
    const up = new THREE.Vector3(-Math.sin(topAng), 0, -Math.cos(topAng)), right = new THREE.Vector3(-up.z, 0, up.x);  // 화면 위·오른쪽 방향 (바닥 위)
    const sp = (ortho.top - ortho.bottom) / ortho.zoom * 0.7 * fast * dt;
    const d = up.multiplyScalar(my * sp).add(right.multiplyScalar(mx * sp));
    ortho.position.add(d); ctlT.target.add(d);
  } else if (view === '3d') {
    const t = ctl3.target, off = persp.position.clone().sub(t);
    const rot = (camKeys.has('q') ? 1 : 0) - (camKeys.has('e') ? 1 : 0);
    if (rot) { off.applyAxisAngle(new THREE.Vector3(0, 1, 0), rot * 1.6 * fast * dt); persp.position.copy(t).add(off); }
    if (mx || my) {
      const fwd = new THREE.Vector3(-off.x, 0, -off.z).normalize(), right = new THREE.Vector3(-fwd.z, 0, fwd.x);
      const sp = Math.max(1.5, off.length() * 0.6) * fast * dt, d = fwd.multiplyScalar(my * sp).add(right.multiplyScalar(mx * sp));
      persp.position.add(d); t.add(d);
    }
  }
}
const noCtl = { enabled: false, update() {} };
const cam = () => (view === 'top' ? ortho : persp), ctl = () => (view === '3d' ? ctl3 : view === 'top' ? ctlT : noCtl);
function fit3d() {
  const R = Math.max(S.room.w, S.room.d) / 100 * Math.max(1, 1.2 / aspect);
  persp.position.set(R * 0.7, R * 1.2 + 1.6, R * 1.45); ctl3.target.set(0, 0.2, 0); ctl3.update();
}
let aspect = 1;
function fitTop() {
  let W = S.room.w / 100 + 1.3, D = S.room.d / 100 + 1.3;
  { const c = Math.abs(Math.cos(topAng)), s = Math.abs(Math.sin(topAng)); [W, D] = [W * c + D * s, W * s + D * c]; }  // 돌려 보면 화면에 들어갈 가로·세로가 바뀜
  const hh = Math.max(D, W / aspect) / 2 * 1.08;
  Object.assign(ortho, { left: -hh * aspect, right: hh * aspect, top: hh, bottom: -hh });
  ortho.updateProjectionMatrix();
}
function setView(v) {
  if (view === 'walk' && v !== 'walk') leaveWalk();
  const enter = v === 'walk' && view !== 'walk';
  view = v; ctl3.enabled = v === '3d'; ctlT.enabled = v === 'top'; $('view').dataset.v = v;
  if (enter) { if (tapeOn) setTapeMode(false); if (roomOn) setRoomMode(false); if (underMode) setUnderMode(null); select(null); enterWalk(); }
  if ((v === 'walk') !== (side.dataset.walk === '1')) sheetWalk(v === 'walk');
  applyLook();
  document.querySelectorAll('[data-view]').forEach(b => b.classList.toggle('on', b.dataset.view === v));
  $('walkPad').classList.toggle('hidden', v !== 'walk'); $('joy').classList.toggle('hidden', v !== 'walk'); $('camBtns').classList.toggle('hidden', v === 'walk');
  setHint(); if (selPart != null) updateDims(); updateRoomUI();
}
document.querySelectorAll('[data-view]').forEach(b => b.onclick = () => setView(b.dataset.view));
// 휴대폰: 위 바로가기는 ☰ 안으로, 줄자·방 고치기·벽 그리기·격자는 ⋯ 안으로 (화면을 넓게)
const byId = id => document.getElementById(id);
function toggleOpen(btn, box, cls, on) { box.classList.toggle(cls, on); btn.setAttribute('aria-expanded', on ? 'true' : 'false'); }
const siteTop = document.querySelector('.site-top');
byId('navTg').onclick = e => { e.stopPropagation(); toggleOpen(byId('navTg'), siteTop, 'nav-open', !siteTop.classList.contains('nav-open')); };
byId('toolMore').onclick = () => toggleOpen(byId('toolMore'), byId('tools'), 'more-open', !byId('tools').classList.contains('more-open'));
document.addEventListener('pointerdown', e => { if (!siteTop.contains(e.target)) toggleOpen(byId('navTg'), siteTop, 'nav-open', false); }, true);
new ResizeObserver(() => {
  const w = stage.clientWidth, h = stage.clientHeight; if (!w || !h) return;
  renderer.setSize(w, h); labelR.setSize(w, h); aspect = w / h; composer.setSize(w, h);
  persp.aspect = aspect; persp.updateProjectionMatrix(); fitTop();
  if (!fitted) { fitted = true; fit3d(); }
}).observe(stage);
let fitted = false;

// ───────── 화면 그리기 (벽 자동 낮추기) ─────────
let lastT = performance.now();
function loop() {
  requestAnimationFrame(loop);
  const now = performance.now(), dt = Math.min(0.05, (now - lastT) / 1000); lastT = now;
  if (view !== 'walk' && camKeys.size) camKeyStep(dt);
  edgePanStep(dt);
  ctl().update();
  if (view === 'walk') walkStep(dt);
  doorStep(dt);
  if (AV) AV.frame(dt);
  updateHolds();
  if (ceilM) ceilM.visible = view === 'walk';
  const low = Math.min(1, 0.14 / (S.room.h / 100)), cp = cam().position, ch = Math.hypot(cp.x, cp.z) || 1;
  const partNear = Math.min(S.room.w, S.room.d) / 100 * 0.25;
  for (const w of walls) {
    const [nx, nz] = w.userData.n;
    // 카메라 쪽을 보는 바깥 벽은 낮춤. 홈 안쪽 벽은 방 가운데보다 카메라 쪽에 있으면 낮춤.
    // 칸막이 벽은 카메라 쪽으로 방 폭의 1/4보다 더 나와 있을 때만 낮춤 (가운데 칸막이가 바닥에 박힌 듯 보이지 않게), 고른 칸막이는 늘 다 보임
    const near = (w.position.x * cp.x + w.position.z * cp.z) / ch;
    const part = w.userData.part, picked = part && w.userData.key === 'p' + selPart;
    const facing = view === '3d' && !picked && (part ? near > partNear : (((cp.x - w.position.x) * nx + (cp.z - w.position.z) * nz) > 0 || (w.userData.inner && near > 0)));
    const tgt = facing ? low : 1;
    w.userData.cur += (tgt - w.userData.cur) * 0.18; w.scale.y = w.userData.cur; wallCur[w.userData.key] = w.userData.cur;
    for (const c of w.children) if (c.userData.lintel) c.visible = view !== 'top';
  }
  if (gridG) { gridG.visible = view === 'top' || !!drag; }
  roomLabels.forEach(o => (o.visible = view === 'top' && !roomOn));  // 방 고치는 중엔 방마다 크기가 보이니 집 전체 치수는 숨김 (+와 안 겹치게)
  roomNames.forEach(o => (o.visible = view === 'top' || (roomOn && view === '3d')));
  if (underMesh) underMesh.visible = underMesh.userData.ok && view !== 'walk';
  draw(); labelR.render(scene, cam()); layoutHandles();
}

// ───────── 휴대폰(손가락): 고른 가구의 ✥·↻ 손잡이와 치수 글씨가 겹치지 않게 화면 px로 벌려 놓음 ─────────
// 가구가 화면에서 작으면 손잡이가 가구 위에 몰리므로 가운데에서 HANDLE_GAP px 밖으로 밀고, 치수 글씨는 손잡이·이름표·서로를 비킴
const touchMQ = matchMedia('(pointer: coarse), (max-width: 760px)');
const HANDLE_GAP = 58, HANDLE_R = 26, HANDLE_DIRS = [[0, -1], [0, 1], [-1, 0], [1, 0], [-1, -1], [1, -1], [-1, 1], [1, 1]];
const pv = new THREE.Vector3(), wv = new THREE.Vector3();
function toScr(v, r) { pv.copy(v).project(cam()); return [(pv.x + 1) / 2 * r.width, (1 - pv.y) / 2 * r.height]; }
function layoutHandles() {
  const dimEls = dimLabels.map(l => l.element);
  const reset = () => { for (const e of [moveEl, knobEl, tagEl, ...dimEls]) if (e.style.translate) e.style.translate = ''; };
  const it = sel();
  if (!touchMQ.matches || !it || view === 'walk' || !moveLb.visible) { reset(); return; }
  const r = el.getBoundingClientRect(), [tx, ty, tz] = toScene(it), c = toScr(wv.set(tx, ty, tz), r);
  const circles = [], boxes = [];
  const push = (lb, e, def) => {
    lb.getWorldPosition(wv); const p = toScr(wv, r);
    let dx = p[0] - c[0], dy = p[1] - c[1], d = Math.hypot(dx, dy);
    if (d < 1) { [dx, dy] = def; d = Math.hypot(dx, dy); }
    const need = Math.max(d, HANDLE_GAP), nx = c[0] + dx / d * need, ny = c[1] + dy / d * need;
    e.style.translate = `${Math.round(nx - p[0])}px ${Math.round(ny - p[1])}px`; circles.push([nx, ny, HANDLE_R + 4]);
  };
  push(moveLb, moveEl, [-1, 1]);
  if (knobLb.visible) push(knobLb, knobEl, [1, 1]); else knobEl.style.translate = '';
  // 이름표: 손잡이와 겹치면 위로
  if (tag.visible) {
    tag.getWorldPosition(wv); const p = toScr(wv, r), w = tagEl.offsetWidth / 2, h = tagEl.offsetHeight / 2;
    let up = 0; for (const [x, y, rad] of circles) if (Math.abs(x - p[0]) < w + rad && Math.abs(y - (p[1] - up)) < h + rad) up = Math.max(up, (p[1] - y) + h + rad);
    tagEl.style.translate = up ? `0 ${-Math.round(up)}px` : ''; boxes.push([p[0], p[1] - up, w + 2, h + 2]);
  }
  // 치수 글씨: 손잡이·이름표·앞에 놓은 치수와 겹치면 덜 겹치는 쪽으로 밀어 냄
  dimLabels.forEach((l, i) => {
    const e = dimEls[i]; if (!l.visible) { e.style.translate = ''; return; }
    l.getWorldPosition(wv); const p = toScr(wv, r), w = e.offsetWidth / 2 + 2, h = e.offsetHeight / 2 + 2;
    const obs = [...circles.map(([x, y, rad]) => [x, y, rad, rad]), ...boxes];
    const hits = (ox, oy) => obs.some(([x, y, bw, bh]) => Math.abs(p[0] + ox - x) < w + bw && Math.abs(p[1] + oy - y) < h + bh);
    let ox = 0, oy = 0;
    if (hits(0, 0)) {   // 가까운 자리부터 둘레를 돌며 비는 곳 (위·아래 먼저)
      found: for (let st = 1; st <= 10; st++) for (const [ux, uy] of HANDLE_DIRS) if (!hits(ux * st * 12, uy * st * 9)) { ox = ux * st * 12; oy = uy * st * 9; break found; }
    }
    e.style.translate = ox || oy ? `${Math.round(ox)}px ${Math.round(oy)}px` : '';
    boxes.push([p[0] + ox, p[1] + oy, w, h]);
  });
}

// ───────── 다른 사람이 잡고 있는 가구: 그 사람 색 테두리 + 이름표, 끄는 중이면 그 자리에 미리 보임 ─────────
const holdG = new THREE.Group(); scene.add(holdG);
const holdViz = new Map();     // 사람 id → {line, tag, e}
let holdMoved = new Set();     // 다른 사람이 끄는 중이라 자리를 옮겨 보인 가구 id
const boxEdges = new THREE.EdgesGeometry(new THREE.BoxGeometry(1, 1, 1));
function updateHolds() {
  if (!AV) return;
  const it0 = sel();   // 내가 잡은 것 알리기 (끄는 중이면 자리도)
  AV.setHold(it0 ? { what: 'i' + it0.id, ...(drag && drag.it === it0 ? { x: Math.round(it0.x * 10) / 10, z: Math.round(it0.z * 10) / 10, rot: it0.rot } : {}) } : null);
  const seen = new Set(), moved = new Set();
  for (const h of AV.holds()) {
    if (!h.what || h.what[0] !== 'i') continue;
    const it = S.items.find(i => i.id === +h.what.slice(1)), g = it && meshes.get(it.id);
    if (!g || it.hidden) continue;
    let v = holdViz.get(h.id);
    if (!v) {
      const line = new THREE.LineSegments(boxEdges, new THREE.LineBasicMaterial({ color: h.color, depthTest: false, transparent: true, opacity: 0.95 }));
      line.renderOrder = 6;
      const e = document.createElement('div'); e.className = 'hold-tag';
      const tag = new CSS2DObject(e); holdG.add(line, tag);
      v = holdViz.set(h.id, { line, tag, e }).get(h.id);
    }
    seen.add(h.id);
    v.line.material.color.set(h.color); v.e.style.background = h.color; v.e.textContent = (h.name || '다른 사람') + ' ✋';
    const k = 'items:' + it.id;
    if (h.x != null && dragTarget() !== it && pieceOf(S, k) === (base.get(k) ?? null)) {   // 내가 고치는 중이 아니면 그 사람이 끄는 자리에
      g.position.set(SX(h.x), (it.y || 0) / 100, SZ(h.z)); g.rotation.y = h.rot * Math.PI / 180; moved.add(it.id);
    }
    const hh = Math.max(it.h, 1) / 100;
    v.line.position.set(g.position.x, g.position.y + hh / 2, g.position.z); v.line.rotation.y = g.rotation.y;
    v.line.scale.set(it.w / 100 + 0.04, hh + 0.02, it.d / 100 + 0.04);
    v.tag.position.set(g.position.x, g.position.y + hh + 0.18, g.position.z);
  }
  for (const [id, v] of holdViz) if (!seen.has(id)) { holdG.remove(v.line, v.tag); v.line.material.dispose(); v.e.remove(); holdViz.delete(id); }
  for (const id of holdMoved) if (!moved.has(id)) { const it = S.items.find(i => i.id === id); if (it) syncItem(it); }
  holdMoved = moved;
}

// ───────── 왼쪽 판 ─────────
const $ = id => document.getElementById(id);
// 치수는 화면에서 모두 mm. 저장·계산은 cm 그대로라, data-mm 입력칸은 value를 읽으면 cm(÷10), 넣으면 mm(×10)로 보이게 바꿔 줌
{
  const nat = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value');
  for (const inp of document.querySelectorAll('input[data-mm]')) Object.defineProperty(inp, 'value', {
    get() { const v = nat.get.call(this); return v === '' || isNaN(+v) ? v : String(+v / 10); },
    set(v) { nat.set.call(this, v === '' || v == null || isNaN(+v) ? '' : String(Math.round(+v * 10))); },
  });
}
// 화면에 보이는 길이 글씨 (cm 값 → mm)
const mm = v => String(Math.round(v * 10));
const aType = $('aType');
for (const [k, t] of Object.entries(TYPES)) aType.add(new Option(t.name, k));
// 칸 종류 고르기 목록을 가구 종류에 맞게 채움
function modeOpts(sel, t) { sel.innerHTML = ''; for (const [k, n] of Object.entries(t.modes || {})) sel.add(new Option(n, k)); }
function fillAdd() {
  const t = TYPES[aType.value]; $('aW').value = t.w; $('aD').value = t.d; $('aH').value = t.h; $('aC').value = t.color; $('aH').disabled = !!t.flat;
  $('aModeRow').classList.toggle('hidden', !t.modes); modeOpts($('aMode'), t);
}
$('aMode').onchange = () => { const dm = TYPES[aType.value].dims?.[$('aMode').value]; if (dm) { $('aD').value = dm.d; $('aH').value = dm.h; } };
aType.onchange = fillAdd; fillAdd();
const num = (id, min = 1) => Math.max(min, parseFloat($(id).value) || min);
// 가구 넣기: 누르면 반투명 가구가 마우스 바닥 자리를 따라다니고, 바닥을 찍은 자리에 놓임 (휴대폰은 찍은 자리에 바로)
// 놓기 전 가구는 도면(S.items)에 없음 → 저장·함께 고치기에 안 섞임. 메시만 id -1로
let placing = null;   // { it, shown }
const GHOST = -1;
$('aAdd').onclick = () => { if (placing) endPlace(); else startPlace(); };
function startPlace() {
  const t = TYPES[aType.value];
  const it = { id: GHOST, type: aType.value, name: $('aName').value.trim() || t.name, w: num('aW'), d: num('aD'), h: t.flat ? 1 : num('aH'), color: $('aC').value, x: S.room.w / 2, z: S.room.d / 2, y: 0, rot: 0 };
  if (t.modes) { it.mode = $('aMode').value; it.y = t.dims?.[it.mode]?.y || 0; }
  if (t.y) it.y = Math.max(0, Math.min(t.y, hMax() - it.h - 5));
  if (tapeOn) setTapeMode(false); if (roomOn) setRoomMode(false); if (drawOn) setDraw(false); if (underMode) setUnderMode(null);
  select(null); riders = [];
  placing = { it, shown: false };
  buildItem(it);
  const gg = meshes.get(GHOST);
  gg.traverse(o => {   // 반투명 (재료는 다른 가구와 같이 쓰는 것일 수 있어 복사해서) · 눌러 고르는 대상에서 빠짐
    if (!o.isMesh && !o.isLine) return;
    o.userData.itemId = null;
    if (o.parent === gg.userData.plate) return;
    if (o.material.alphaMap === blobTex) { o.visible = false; return; }   // 바닥 그림자 얼룩은 놓은 뒤에만
    o.material = Array.isArray(o.material) ? o.material.map(m => ghostMat(m)) : ghostMat(o.material);
    o.castShadow = false;
  });
  ghostSync();
  $('aAdd').textContent = '놓을 자리 찍기… (Esc 그만)'; $('aAdd').classList.add('placing');
  setHint();
  toast(touchMQ.matches ? `바닥을 찍으면 그 자리에 ‘${it.name}’을 놓아요` : `‘${it.name}’을 놓을 자리를 찍어 주세요 · R 90°${view === 'walk' ? '' : ' · Q E 15°'} · Esc 그만`);
}
function ghostMat(m) { const c = m.clone(); c.transparent = true; c.opacity = Math.min(c.opacity ?? 1, 0.55); c.depthWrite = false; return c; }
function ghostSync() {
  const pl = placing, g = pl && meshes.get(GHOST); if (!g) return;
  syncItem(pl.it); g.visible = pl.shown;
  const it = pl.it, isBad = outside(it) || partHit(it) || live().some(o => overlap(it, o));
  const p = g.userData.plate, col = isBad ? '#DC2626' : '#2563EB';
  p.visible = true; p.children[0].material.color.set(col); p.children[0].material.opacity = isBad ? 0.3 : 0.2; p.children[1].material.color.set(col);
}
// 마우스(또는 찍은 곳) 바닥 자리로: 옮길 때처럼 격자·벽·가구에 착 붙음
function ghostTo(p) {
  if (!placing || !p) return;
  placing.p = p; place(placing.it, p[0], p[1]); placing.shown = inRoom(p); ghostSync();
}
function ghostTurn(d) { if (!placing) return; turn(placing.it, d, []); if (placing.p) ghostTo(placing.p); else ghostSync(); }
function placeTap() {
  const p = floorHit();
  if (!inRoom(p)) { toast('방 안을 찍어 주세요'); return; }
  ghostTo(p);
  const it = placing.it; endPlace();
  it.id = S.nextId++; S.items.push(it); buildItem(it); $('aName').value = '';
  select(it.id);
}
function endPlace() {
  if (!placing) return;
  dropMesh(GHOST); placing = null;
  $('aAdd').textContent = '넣기'; $('aAdd').classList.remove('placing'); setHint();
}

function select(id) {
  if (id != null) { if (roomOn) setRoomMode(false); pickedTab('items'); }
  clearWallSel();
  const had = selOpen != null || selPart != null, hadT = selOut != null; selId = id; selOpen = null; selPart = null; selOut = null;
  if (had) buildRoom(); else if (hadT) buildOutside();
  $('selPanel').classList.toggle('hidden', !sel()); $('openPanel').classList.add('hidden'); $('partPanel').classList.add('hidden'); $('outPanel').classList.add('hidden'); fillSel(); refresh();
}
function selectOpen(id) { if (id != null && roomOn) setRoomMode(false); clearWallSel(); selId = null; selOpen = id; selPart = null; selOut = null; if (id != null) pickedTab('open'); $('outPanel').classList.add('hidden'); $('selPanel').classList.add('hidden'); $('partPanel').classList.add('hidden'); $('openPanel').classList.toggle('hidden', !selO()); buildRoom(); fillOpen(); refresh(); }
function fillSel(posOnly) {
  const it = sel(); if (!it) return;
  const set = (id, v) => { if (document.activeElement !== $(id)) $(id).value = v; };
  const b = box(it);
  set('sX', fmt(b.x0)); set('sZ', fmt(b.z0)); set('sY', fmt(it.y || 0)); set('sR', fmt(it.rot));
  if (posOnly) return;
  set('sName', it.name); set('sW', fmt(it.w)); set('sD', fmt(it.d)); set('sH', fmt(it.h)); set('sC', it.color);
  $('sH').disabled = isFlat(it);
  const t = TYPES[it.type]; $('sModeRow').classList.toggle('hidden', !t.modes);
  if (t.modes) { if ($('sMode').dataset.t !== it.type) { modeOpts($('sMode'), t); $('sMode').dataset.t = it.type; } set('sMode', it.mode || Object.keys(t.modes)[0]); }
}
$('sMode').onchange = () => edit(it => {
  it.mode = $('sMode').value;
  const dm = TYPES[it.type].dims?.[it.mode]; if (dm) { it.d = dm.d; it.h = dm.h; it.y = dm.y; it.yAuto = false; clampInside(it); }
}, true);
function edit(fn, rebuild) { const it = sel(); if (!it) return; fn(it); if (rebuild) buildItem(it); else syncItem(it); fillSel(); refresh(); }
$('sName').onchange = () => edit(it => it.name = $('sName').value.trim() || TYPES[it.type].name);
for (const k of ['W', 'D', 'H']) $('s' + k).onchange = () => edit(it => { it[k.toLowerCase()] = num('s' + k); clampInside(it); }, true);
$('sC').oninput = () => edit(it => it.color = $('sC').value, true);
$('sX').onchange = () => edit(it => it.x = (parseFloat($('sX').value) || 0) + ext(it).hx);
$('sZ').onchange = () => edit(it => it.z = (parseFloat($('sZ').value) || 0) + ext(it).hz);
$('sY').onchange = () => edit(it => { it.y = Math.max(0, parseFloat($('sY').value) || 0); it.yAuto = false; });
const rotate = (it, deg) => { const rs = ridersOf(it); turn(it, deg, rs); clampWith(it, rs); };
$('sR').onchange = () => edit(it => rotate(it, (parseFloat($('sR').value) || 0) - it.rot));
$('rotL').onclick = () => edit(it => rotate(it, 90));
$('rotR').onclick = () => edit(it => rotate(it, -90));
$('hideBtn').onclick = () => setHidden(sel(), true);
$('showAll').onclick = () => { S.items.forEach(i => { if (i.hidden) { delete i.hidden; syncItem(i); } }); refresh(); };
$('dupBtn').onclick = () => { const it = sel(); if (!it) return; const c = { ...it, id: S.nextId++, name: it.name, y: it.yAuto ? 0 : it.y, yAuto: false }; S.items.push(c); findFree(c); buildItem(c); select(c.id); };
function setHidden(it, on) {
  if (!it) return;
  if (on) it.hidden = true; else delete it.hidden;
  if (on && it.id === selId) select(null);
  syncItem(it); refresh();
  if (on) toast(`${it.name} 숨김 · 목록의 👁로 다시 보여요`);
}
function del() { const it = sel(); if (!it) return; const g = meshes.get(it.id); disposeTree(g); itemsG.remove(g); meshes.delete(it.id); S.items = S.items.filter(o => o !== it); select(null); }
$('delBtn').onclick = del;

function renderList(why) {
  const ul = $('list'); ul.innerHTML = '';
  const nHid = S.items.filter(i => i.hidden).length;
  $('cnt').textContent = `${S.items.length}개` + (nHid ? ` · 숨김 ${nHid}` : '');
  $('showAll').classList.toggle('hidden', !nHid);
  for (const it of S.items) {
    const li = document.createElement('li'); li.className = (it.id === selId ? 'on' : '') + (it.hidden ? ' hid' : '');
    li.innerHTML = `<span class="dot" style="background:${it.color}"></span><span class="nm"></span><span class="dm">${mm(it.w)}×${mm(it.d)}×${mm(it.h)}</span>`;
    li.querySelector('.nm').textContent = it.name;
    if (bad.has(it.id)) { const s = document.createElement('span'); s.className = 'bad'; s.textContent = '!'; s.title = why[it.id]; li.appendChild(s); }
    const eye = document.createElement('button'); eye.type = 'button'; eye.className = 'eye';
    eye.textContent = it.hidden ? '🙈' : '👁'; eye.title = it.hidden ? '다시 보이기' : '숨기기';
    eye.setAttribute('aria-label', `${it.name} ${eye.title}`);
    eye.onclick = e => { e.stopPropagation(); setHidden(it, !it.hidden); };
    li.appendChild(eye);
    li.onclick = () => { if (it.hidden) { setHidden(it, false); select(it.id); } else select(it.id); };
    ul.appendChild(li);
  }
}

// ───────── 문·창문 판 ─────────
const nType = $('nType');
function fillNew() { const t = OPEN[nType.value]; $('nW').value = t.w; $('nH').value = t.h; $('nS').value = t.sill; $('nS').disabled = nType.value !== 'window'; }  // 문·현관문은 넣은 뒤 여는 방향·양문을 고름
nType.onchange = fillNew; fillNew();
$('nAdd').onclick = () => {
  const type = nType.value, wall = $('nWall').value, L = wallLen(wall);
  if (wall[0] === 'p') {  // 칸막이 벽: 그 벽의 문으로
    const pt = S.parts.find(p => 'p' + p.id === wall); if (!pt) return;
    if (type !== 'door') { toast('칸막이 벽에는 문만 넣을 수 있어요 · 창문·베란다는 바깥 벽에'); return; }
    selectPart(pt.id);
    editPart(p => { p.dw = num('nW', 30); p.dh = num('nH', 100); p.dk = 'door'; p.doff = null; });
    toast('칸막이 벽에 문을 달았어요'); return;
  }
  addOpening(wall, type, null, { w: num('nW', 30), h: num('nH', 30), sill: Math.max(0, parseFloat($('nS').value) || 0) });
};
// 벽(방의 변)에 문·창문 넣기: at(벽 시작에서 cm)을 가운데로, 없으면 벽 가운데부터 빈 자리. 바깥 벽의 문은 밖으로 열림
function addOpening(wall, type, at, sz = {}) {
  const e = EDGE[wall]; if (!e) return null;
  const L = e.len, t = OPEN[type], w = Math.min(sz.w ?? t.w, L), c0 = at == null ? L / 2 : at;
  const o = { id: S.nextId++, type, wall, w, h: sz.h ?? t.h, sill: type === 'window' ? (sz.sill ?? t.sill) : 0, off: 0, hinge: 'left',
    swing: type === 'entry' || (DOORISH.includes(type) && exposedAt(e, c0)) ? 'out' : 'in' };
  let best = c0 - w / 2;  // 빈 자리: 원하는 자리부터 바깥쪽으로 찾기 (같은 줄의 맞은편 방 변에 단 것도 피함)
  const line = e.horiz ? e.A[1] : e.A[0], s0 = e.horiz ? e.A[0] : e.A[1];
  const taken = S.openings.map(q => { const f = EDGE[q.wall]; if (!f || f.horiz !== e.horiz || Math.abs((f.horiz ? f.A[1] : f.A[0]) - line) > 1) return null; const b = (f.horiz ? f.A[0] : f.A[1]) + q.off - s0; return [b, b + q.w]; }).filter(Boolean);
  search: for (let d = 0; d <= L; d += 10) for (const off of [c0 - w / 2 - d, c0 - w / 2 + d]) {
    if (off < 0 || off > L - w) continue;
    if (!taken.some(([a, b]) => a < off + w && off < b)) { best = off; break search; }
  }
  o.off = Math.round(clamp(best, 0, L - w)); clampOpening(o); S.openings.push(o); selectOpen(o.id);
  return o;
}
function fillOpen(posOnly) {
  const o = selO(); if (!o) return;
  const set = (id, v) => { if (document.activeElement !== $(id)) $(id).value = v; };
  set('oWall', o.wall); set('oX', fmt(o.off));
  const e = EDGE[o.wall]; $('oXl').textContent = e.horiz ? '벽 왼쪽 끝에서' : '벽 뒤쪽 끝에서';
  if (posOnly) return;
  $('oTitle').textContent = '선택한 ' + OPEN[o.type].name;
  set('oW', fmt(o.w)); set('oH', fmt(o.h)); set('oS', fmt(o.sill)); $('oS').disabled = o.type !== 'window';
  $('oSwingRow').classList.toggle('hidden', !DOORISH.includes(o.type)); set('oSwing', `${o.swing}-${o.hinge}`); $('oDd').checked = !!o.dd;
}
function editOpen(fn) { const o = selO(); if (!o) return; fn(o); clampOpening(o); buildRoom(); fillOpen(); refresh(); }
$('oWall').onchange = () => editOpen(o => (o.wall = $('oWall').value));
$('oX').onchange = () => editOpen(o => (o.off = parseFloat($('oX').value) || 0));
$('oW').onchange = () => editOpen(o => (o.w = num('oW', 30)));
$('oH').onchange = () => editOpen(o => (o.h = num('oH', 30)));
$('oS').onchange = () => editOpen(o => (o.sill = Math.max(0, parseFloat($('oS').value) || 0)));
$('oSwing').onchange = () => editOpen(o => ([o.swing, o.hinge] = $('oSwing').value.split('-')));
$('oDd').onchange = () => editOpen(o => { if ($('oDd').checked) { o.dd = true; o.w = Math.max(o.w, 120); } else delete o.dd; });
function delOpen() { const o = selO(); if (!o) return; S.openings = S.openings.filter(q => q !== o); selOpen = null; $('openPanel').classList.add('hidden'); buildRoom(); refresh(); }
$('oDel').onclick = delOpen;
const OPEN_COLOR = { door: '#d9c3a5', entry: '#4b5058', window: '#9cc9f0', sash: '#cfe2f2', balcony: '#aab3bd' };
function renderOpenList(why) {
  const ul = $('olist'); ul.innerHTML = '';
  for (const o of S.openings) {
    const li = document.createElement('li'); if (o.id === selOpen) li.className = 'on';
    li.innerHTML = `<span class="dot" style="background:${OPEN_COLOR[o.type]}"></span><span class="nm">${OPEN[o.type].name}</span><span class="dm">${EDGE[o.wall] ? EDGE[o.wall].name : ''} · ${mm(o.w)}×${mm(o.h)}</span>`;
    if (badOpen.has(o.id)) { const s = document.createElement('span'); s.className = 'bad'; s.textContent = '!'; s.title = why[o.id]; li.appendChild(s); }
    li.onclick = () => selectOpen(o.id);
    ul.appendChild(li);
  }
}

function fillRoom() {
  const q = selR(), TILE = { bath: 1, toilet: 1, bal: 1, entry: 1 };
  if (q) { $('rH').value = roomH(q); $('rFloor').value = q.floor || (TILE[q.kind] ? 'tile' : S.room.floor); $('rWall').value = roomWall(q); }
  const set = (id, v) => { if (document.activeElement !== $(id)) $(id).value = v; };
  if (q) { set('rName', q.name); set('rType', q.kind); set('rW', q.w); set('rD', q.d); }
  $('rDel').disabled = S.room.rooms.length < 2;
  const kit = q?.kind === 'kitchen', wcK = q?.kind === 'toilet' || q?.kind === 'bath', sh = !!q && (q.kind === 'dress' || q.kind === 'pantry' || kit || wcK);
  $('rShelfRow').classList.toggle('hidden', !sh); $('rShelfNote').classList.toggle('hidden', !sh);
  $('rShelf').textContent = kit ? '벽 따라 주방 가구 두르기' : q?.kind === 'bath' ? '욕실 가구 넣기' : wcK ? '변기·세면대 넣기' : '벽 따라 시스템 선반 두르기';
  $('rShelfNote').textContent = kit ? '가장 긴 벽에 싱크대, 나머지는 아래장, 그 위엔 위장을 둘러요. 트인 쪽·문 앞·창문 앞 위장 자리는 비워요.'
    : q?.kind === 'bath' ? '문에서 먼 벽 구석에 욕조(안 들어가면 샤워부스), 그리고 변기·세면대를 놓아요. 문 열리는 자리와 다른 가구 자리는 피해요.'
    : wcK ? '문 맞은편 벽에 변기, 옆 벽에 세면대를 놓아요. 문 열리는 자리와 다른 가구 자리는 피해요.'
    : '문·창문이 있는 자리는 비우고 나머지 벽에 깊이 400mm로 둘러요.';
  renderRoomList(); fillUnder();
}
// 벽 따라 가구를 둘 자리: 방 네 변을 5cm 칸으로 나눠, 뒤에 벽이 있고 문·창문·다른 가구를 막지 않는 칸만 이어 붙인 구간들
// D 깊이, H 높이, lowWin: 창턱이 이보다 높은 창문 앞은 비우지 않음 (싱크대가 창 밑에 들어감)
function wallRuns(q, D, H, lowWin = 0, solo = false) {  // solo: 변마다 따로 (모서리를 앞 변이 먼저 차지하지 않음, 하나씩 놓는 가구용)
  const STEP = 5;
  const zoneBox = (x0, x1, z0, z1) => ({ type: 'box', x: (x0 + x1) / 2, z: (z0 + z1) / 2, w: x1 - x0, d: z1 - z0, h: 9999, y: 0, rot: 0 });
  const keep = [], wins = [];
  for (const o of S.openings) {
    const z = openZone(o); if (z) { keep.push(z); continue; }
    const g = wallGeo(o.wall); if (!g) continue;  // 창문·밖여닫이 문: 앞 45cm 비움
    const p0 = g.p(o.off), p1 = g.p(o.off + o.w), xs = [p0[0], p1[0], p0[0] + g.n[0] * 45, p1[0] + g.n[0] * 45], zs = [p0[1], p1[1], p0[1] + g.n[1] * 45, p1[1] + g.n[1] * 45];
    const zb = zoneBox(Math.min(...xs), Math.max(...xs), Math.min(...zs), Math.max(...zs));
    if (o.type === 'window') wins.push(zb);
    if (!(o.type === 'window' && lowWin && o.sill >= lowWin)) keep.push(zb);
  }
  for (const pt of S.parts) {
    const z = partZone(pt); if (z) keep.push(z);
    if (pt.dw > 0) {  // 문 구멍 양쪽으로 드나드는 자리
      const a0 = pt.a0 + pt.doff, a1 = a0 + pt.dw, [x0, z0] = pXZ(pt, a0, pt.at - 45), [x1, z1] = pXZ(pt, a1, pt.at + pt.t + 45);
      keep.push(zoneBox(Math.min(x0, x1), Math.max(x0, x1), Math.min(z0, z1), Math.max(z0, z1)));
    }
  }
  // 벽 뒤 확인: 바깥이면 벽(들여쓰기 0), 다른 방이고 트임이 아니면 칸막이 벽(두께 절반 들여씀), 트임이면 벽 없음
  const behind = (x, z, s) => {
    const r2 = S.room.rooms.find(o => o !== q && x > o.x && x < o.x + o.w && z > o.z && z < o.z + o.d);
    if (!r2) return 0;
    const key = jKey(q.id, r2.id); if (S.room.open.includes(key)) return null;
    const pt = S.parts.find(p => p.rj === key); if (!pt) return 5;
    return Math.max(0, s.n > 0 ? pt.at + pt.t - s.c : s.c - pt.at);  // 칸막이가 이 방 안으로 들어온 만큼
  };
  const sides = [
    { horiz: true, c: q.z, n: 1, a0: q.x, a1: q.x + q.w, rot: 0 }, { horiz: true, c: q.z + q.d, n: -1, a0: q.x, a1: q.x + q.w, rot: 180 },
    { horiz: false, c: q.x, n: 1, a0: q.z, a1: q.z + q.d, rot: 90 }, { horiz: false, c: q.x + q.w, n: -1, a0: q.z, a1: q.z + q.d, rot: 270 },
  ];
  // 벽에 붙인 가구 한 칸 (a부터 len만큼, 벽에서 ins 들여 깊이 d)
  const place = (s, a, len, ins, d = D) => {
    const cc = s.c + s.n * (ins + d / 2), ca = a + len / 2;
    return { id: 0, type: 'box', name: '', w: len, d, h: H, color: '#ffffff', x: s.horiz ? ca : cc, z: s.horiz ? cc : ca, y: 0, rot: s.rot };
  };
  const others = live().filter(o => !isFlat(o)), taken = [], runs = [];
  for (const s of sides) {
    const n = Math.floor((s.a1 - s.a0) / STEP + 1e-6), slots = [];
    for (let i = 0; i < n; i++) {
      const a = s.a0 + (i + 0.5) * STEP, [bx_, bz] = s.horiz ? [a, s.c - s.n * 3] : [s.c - s.n * 3, a], ins = behind(bx_, bz, s);
      if (ins == null) { slots.push(null); continue; }
      const t = place(s, s.a0 + i * STEP + 0.3, STEP - 0.6, ins);
      const ok = !outside(t) && !partHit(t) && !keep.some(z => overlap(t, z)) && !others.some(o => overlap(t, o)) && (solo || !taken.some(o => overlap(t, o)));
      slots.push(ok ? ins : null);
    }
    for (let i = 0; i < n;) {
      if (slots[i] == null) { i++; continue; }
      let j = i; while (j < n && slots[j] === slots[i]) j++;
      const a = s.a0 + i * STEP, L = (j === n ? s.a1 : s.a0 + j * STEP) - a;
      if (L >= 30) { runs.push({ s, a, L, ins: slots[i] }); taken.push(place(s, a, L, slots[i])); }  // 모서리에서 다음 변과 겹치지 않게
      i = j;
    }
  }
  return { runs, place, wins, others };
}
// 길이 L을 target 안팎의 같은 폭 칸들로 (max를 넘지 않게)
function splitLen(L, target, max) { const m = Math.max(Math.ceil(L / max - 1e-6), Math.round(L / target), 1); return Array(m).fill(L / m); }
function addWrapped(made) {
  for (const it of made) { it.id = S.nextId++; it.w = Math.round(it.w * 10) / 10; it.x = Math.round(it.x * 10) / 10; it.z = Math.round(it.z * 10) / 10; S.items.push(it); buildItem(it); }
  refresh();
}
// 벽 따라 시스템 선반 두르기 (드레스룸은 옷봉, 팬트리는 선반)
function wrapShelves(q) {
  if (!q) return;
  const D = 40, H = Math.min(210, S.room.h - 5), T = TYPES.syshelf, mode = q.kind === 'dress' ? 'rod' : 'shelf';
  const { runs, place } = wallRuns(q, D, H), made = [];
  for (const r of runs) { let a = r.a; for (const w of splitLen(r.L, 100, 100)) { made.push(Object.assign(place(r.s, a, w, r.ins), { type: 'syshelf', name: T.name, mode, color: T.color })); a += w; } }
  if (!made.length) { toast('선반을 둘 벽이 없어요 · 문·창문·가구가 막고 있어요'); return; }
  addWrapped(made);
  toast(`${q.name}에 시스템 선반 ${made.length}칸을 둘렀어요 · 하나씩 골라 옮기거나 칸 종류를 바꿔요`);
}
// 벽 따라 주방 가구 두르기: 가장 긴 구간 가운데에 싱크대, 나머지는 아래장, 그 위 벽엔 위장 (창문 앞은 비움)
function wrapKitchen(q) {
  if (!q) return;
  const K = TYPES.kcab, low = K.dims.low, up = K.dims.upper, upY = Math.min(up.y, S.room.h - up.h - 5);
  const { runs, place, wins, others } = wallRuns(q, low.d, low.h, low.h + 2), made = [];
  const lowAt = (r, a, w) => Object.assign(place(r.s, a, w, r.ins), { type: 'kcab', name: K.name, mode: 'low', color: K.color });
  const fill = (r, a, L) => { if (L < 30) return; for (const w of splitLen(L, 80, 100)) { made.push(lowAt(r, a, w)); a += w; } };
  const main = runs.filter(r => r.L >= 100).sort((x, y) => y.L - x.L)[0];
  for (const r of runs) {
    if (r !== main) { fill(r, r.a, r.L); continue; }
    let sw = Math.min(TYPES.sink.w, r.L), rest = r.L - sw;
    if (rest < 30) { sw = r.L; rest = 0; }
    const left = rest >= 60 ? rest / 2 : 0;  // 양쪽이 너무 좁으면 남는 자리를 한쪽으로 몰기
    fill(r, r.a, left);
    made.push(Object.assign(place(r.s, r.a + left, sw, r.ins), { type: 'sink', name: TYPES.sink.name, color: TYPES.sink.color }));
    fill(r, r.a + left + sw, rest - left);
  }
  const lows = made.slice();
  for (const b of lows) {  // 위장: 아래 칸과 같은 폭, 벽에 붙여 바닥에서 upY
    const r = runs.find(o => o.s.rot === b.rot && (o.s.horiz ? b.x >= o.a - 0.5 && b.x <= o.a + o.L + 0.5 : b.z >= o.a - 0.5 && b.z <= o.a + o.L + 0.5));
    const s = r.s, a = (s.horiz ? b.x : b.z) - b.w / 2;
    const u = Object.assign(place(s, a, b.w, r.ins, up.d), { type: 'kcab', name: K.name, mode: 'upper', color: K.color, h: up.h, y: upY });
    if (wins.some(z => overlap({ ...u, y: 0, h: 9999 }, z)) || others.some(o => overlap(u, o)) || outside(u)) continue;
    made.push(u);
  }
  if (!made.length) { toast('주방 가구를 둘 벽이 없어요 · 문·창문·가구가 막고 있어요'); return; }
  addWrapped(made);
  toast(`${q.name}에 싱크대·수납장 ${made.length}개를 둘렀어요 · 하나씩 골라 옮기거나 칸 종류를 바꿔요`);
}
// 방 문 가운데 (칸막이 문 → 바깥벽 문 순), 없으면 null
function roomDoorAt(q) {
  for (const pt of S.parts) {
    if (!(pt.dw > 0) || !pt.rj || !String(pt.rj).split('-').includes(String(q.id))) continue;
    return pXZ(pt, pt.a0 + pt.doff + pt.dw / 2, pt.at + pt.t / 2);
  }
  for (const o of S.openings) {
    if (o.type === 'window') continue;
    const g = wallGeo(o.wall); if (!g) continue;
    const [x, z] = g.p(o.off + o.w / 2);
    if (x >= q.x - 20 && x <= q.x + q.w + 20 && z >= q.z - 20 && z <= q.z + q.d + 20) return [x, z];
  }
  return null;
}
// 화장실·욕실: 문 맞은편 벽에 변기, 옆 벽에 세면대
function placeToilet(q) {
  if (!q) return;
  const T = TYPES.wc, Bs = TYPES.basin, dp = roomDoorAt(q) || [q.x + q.w / 2, q.z + q.d + 999];
  const far = s => s.horiz ? Math.abs(dp[1] - s.c) : Math.abs(dp[0] - s.c);
  const made = [], bath = q.kind === 'bath';
  const runsFor = (D, H) => { const o = wallRuns(q, D, H, 0, true); return o.runs.map(r => ({ ...r, place: o.place })); };
  // 구간 안에서 가운데부터 양 끝 쪽으로 자리를 찾아 겹치지 않는 첫 자리 (corner면 방 구석 쪽 끝부터)
  const fit = (r, w, d, h, extra, minW = w, corner = false) => {
    if (r.L < minW) return null;
    w = Math.min(w, r.L);  // 좁은 화장실이면 세면대를 줄여서 (최소 minW)
    const mid = r.a + (r.L - w) / 2, st = r.a, en = r.a + r.L - w;
    const atEnd = Math.abs(r.a + r.L - r.s.a1) < 1, atSt = Math.abs(r.a - r.s.a0) < 1;
    const cands = corner ? (atEnd && !atSt ? [en, st] : [st, en]) : [mid, st, en];
    for (let a = st; a <= en; a += 5) cands.push(a);
    for (const a of cands) {
      const it = Object.assign(r.place(r.s, a, w, r.ins, d), { h, ...extra });
      if (!made.some(m => overlap(it, m))) return it;
    }
    return null;
  };
  // 욕실: 문에서 먼 벽 구석에 욕조, 안 들어가면 샤워부스
  if (bath) {
    const U = TYPES.tub, Sh = TYPES.shower, byFar = (x, y) => far(y.s) - far(x.s) || y.L - x.L;
    let it = null;
    for (const r of runsFor(U.d, U.h).sort(byFar)) if ((it = fit(r, U.w, U.d, U.h, { type: 'tub', name: U.name, color: U.color }, U.w, true))) break;
    if (!it) {
      for (const r of runsFor(Sh.d, Sh.h).sort(byFar)) if ((it = fit(r, Sh.w, Sh.d, Math.min(Sh.h, S.room.h - 5), { type: 'shower', name: Sh.name, color: Sh.color }, Sh.w, true))) break;
      if (it) {  // 옆면이 방 밖(벽)에 닿으면 그쪽 유리는 빼기
        const t = it.rot * Math.PI / 180, side = sx => { const lx = sx * (it.w / 2 + 8); return inRect(q, it.x + lx * Math.cos(t), it.z - lx * Math.sin(t)); };
        it.mode = !side(-1) ? 'left' : !side(1) ? 'right' : 'glass3';
      }
    }
    if (it) made.push(it);
  }
  const wcRuns = runsFor(T.d, T.h).sort((x, y) => far(y.s) - far(x.s) || y.L - x.L);
  let wcSide = null;
  for (const r of wcRuns) { const it = fit(r, T.w, T.d, T.h, { type: 'wc', name: T.name, color: T.color }); if (it) { made.push(it); wcSide = r.s; break; } }
  const bRuns = runsFor(Bs.d, Bs.h)
    .sort((x, y) => ((wcSide && x.s.horiz === wcSide.horiz) - (wcSide && y.s.horiz === wcSide.horiz)) || far(y.s) - far(x.s) || y.L - x.L);  // 옆 벽 먼저
  for (const r of bRuns) { const it = fit(r, Bs.w, Bs.d, Bs.h, { type: 'basin', name: Bs.name, color: Bs.color }, 40); if (it) { made.push(it); break; } }
  if (!made.length) { toast(`${bath ? '욕실 가구' : '변기·세면대'}를 둘 벽이 없어요 · 문·창문·가구가 막고 있어요`); return; }
  addWrapped(made);
  const names = made.map(m => m.name).join('·'), want = bath ? 3 : 2;
  toast(made.length === want ? `${q.name}에 ${names}를 놓았어요 · 골라서 옮기거나 돌려요` : `${q.name}에 ${names}만 놓았어요 · 나머지는 자리가 없어요`);
}
$('rShelf').onclick = () => {
  const q = selR(); if (!q) return;
  if (q.kind === 'kitchen') wrapKitchen(q); else if (q.kind === 'toilet' || q.kind === 'bath') placeToilet(q); else wrapShelves(q);
};
// 고른 방 이름·종류·크기 (크기는 오른쪽·앞쪽 변이 움직임)
$('rName').onchange = () => { const q = selR(); q.name = $('rName').value.trim().slice(0, 20) || q.name; buildRoom(); fillRoom(); refresh(); };
$('rType').onchange = () => { const q = selR(); q.kind = $('rType').value; buildRoom(); fillRoom(); refresh(); };
$('rW').onchange = $('rD').onchange = () => {
  const q = selR(), c = { ...q, w: Math.round(clamp(num('rW', 50), 50, 4000)), d: Math.round(clamp(num('rD', 50), 50, 4000)) };
  const err = roomsOk(S.room.rooms.map(o => (o === q ? c : o)));
  if (err) { toast(err); fillRoom(); return; }
  roomOp(() => { resizeOpenings(q, c); Object.assign(q, c); }, { fit: q });
};
// 천장·바닥·벽 색: 고른 방만 (집 기본값과 같으면 따로 두지 않음)
$('rH').onchange = () => { const q = selR(); q.h = clamp(num('rH', 180), 180, 500); if (q.h === S.room.h) delete q.h; S.openings.forEach(clampOpening); S.parts.forEach(clampPart); buildRoom(); fillRoom(); refresh(); };
$('rDel').onclick = () => removeRoom(selR());
$('rMode').onclick = () => setRoomMode(!roomOn);
$('roomBtn').onclick = () => setRoomMode(!roomOn);
$('rAdd').onclick = () => addRoom($('rKind').value);
$('rFloor').onchange = () => { const q = selR(); q.floor = $('rFloor').value; buildRoom(); refresh(); };
$('rWall').oninput = () => { const q = selR(); q.wall = $('rWall').value; buildRoom(); refresh(); };
$('rAll').onclick = () => {   // 고른 방의 바닥·벽 색·천장을 모든 방에
  const q = selR(), TILEK = ['bath', 'toilet', 'bal', 'entry'];
  for (const o of S.room.rooms) { if (q.wall) o.wall = q.wall; else delete o.wall; if (q.h) o.h = q.h; else delete o.h; if (!TILEK.includes(o.kind)) { if (q.floor) o.floor = q.floor; else delete o.floor; } }
  S.openings.forEach(clampOpening); buildRoom(); fillRoom(); refresh(); toast('모든 방에 같게 했어요 (욕실·베란다·현관 바닥은 그대로)');
};
$('grid').onchange = () => (gridStep = +$('grid').value);
$('magnet').onchange = () => (magnet = $('magnet').checked);
$('resetBtn').onclick = () => { S = exampleState(); selRoom = null; selId = null; selOpen = null; selPart = null; selOut = null; $('outPanel').classList.add('hidden'); $('selPanel').classList.add('hidden'); $('openPanel').classList.add('hidden'); $('partPanel').classList.add('hidden'); clearTapes(); fillRoom(); fillNewPart(); buildRoom(); rebuildAll(); fit3d(); refresh(); };

addEventListener('keydown', e => {
  if (e.key === 'Escape' && !ctxEl.classList.contains('hidden')) { hideCtx(); return; }
  if (/INPUT|SELECT|TEXTAREA/.test(document.activeElement.tagName)) return;
  if ((e.ctrlKey || e.metaKey) && !e.altKey) {
    const k = e.key.toLowerCase();
    if (k === 'z') { e.preventDefault(); if (e.shiftKey) redo(); else undo(); }
    else if (k === 'y') { e.preventDefault(); redo(); }
    else if (k === 'c' && sel()) { e.preventDefault(); copyItem(sel()); }
    else if (k === 'v' && clip && view !== 'walk') { e.preventDefault(); pasteAt(null); }
    else if (k === 'd' && sel()) { e.preventDefault(); $('dupBtn').click(); }
    return;
  }
  // 가구 놓기 중: Esc 그만 · R 90° · Q E 15° (걸어 보기에서는 Q E가 몸 돌리기라 R만)
  if (placing) {
    const k = e.key.toLowerCase();
    if (e.key === 'Escape') { endPlace(); return; }
    if (k === 'r' && !e.repeat) { ghostTurn(90); return; }
    if ((k === 'q' || k === 'e') && view !== 'walk') { ghostTurn(k === 'q' ? 15 : -15); return; }
  }
  if (view === 'walk') {
    // 고른 가구: Esc 그만 고르기 · R 90° 돌리기 · Delete 빼기 (Q·E·방향키는 걷기 그대로)
    if (sel()) {
      const k = e.key.toLowerCase();
      if (e.key === 'Escape') { select(null); return; }
      if (k === 'r' && !e.repeat) { edit(o => rotate(o, 90)); return; }
      if (e.key === 'Delete' || e.key === 'Backspace') { e.preventDefault(); del(); return; }
    }
    if (e.key === 'Escape') { setView('3d'); return; }
    if (e.key.toLowerCase() === 'f' && !e.repeat) { toggleNearDoor(); return; }
    walk.keys.add(e.key.toLowerCase());
    if (/^Arrow| /.test(e.key)) e.preventDefault();
    return;
  }
  if (camKeyDown(e)) return;
  if (drawOn && e.key === 'Escape') { setDraw(false); return; }
  if (underMode && e.key === 'Escape') { setUnderMode(null); return; }
  if (roomOn) {
    if (e.key === 'Escape') setRoomMode(false);
    else if (e.key === 'Delete' || e.key === 'Backspace') { e.preventDefault(); removeRoom(selR()); }
    return;
  }
  if (tapeOn && e.key === 'Escape') { if (tapeCur) { dropTape(tapeCur); tapeCur = null; } else setTapeMode(false); return; }
  if (selT()) {
    const st = e.shiftKey ? 1 : 10, mv = { ArrowLeft: [-st, 0], ArrowRight: [st, 0], ArrowUp: [0, -st], ArrowDown: [0, st] }[e.key];
    if (mv) { e.preventDefault(); editOut(o => { o.x += mv[0]; o.z += mv[1]; }); }
    else if (e.key === 'Delete' || e.key === 'Backspace') { e.preventDefault(); delOut(); }
    else if (e.key === 'Escape') select(null);
    return;
  }
  if (selP()) {
    const st = e.shiftKey ? 1 : (gridStep || 1), mv = !selP().rj && { ArrowLeft: [-st, 0], ArrowRight: [st, 0], ArrowUp: [0, -st], ArrowDown: [0, st] }[e.key];
    if (mv) { e.preventDefault(); editPart(q => { if (q.axis === 'v') { q.at += mv[0]; q.a0 += mv[1]; } else { q.a0 += mv[0]; q.at += mv[1]; } }); }
    else if (e.key === 'Delete' || e.key === 'Backspace') { e.preventDefault(); delPart(); }
    else if (e.key === 'Escape') select(null);
    return;
  }
  if (selO()) {
    const st = e.shiftKey ? 1 : (gridStep || 1), dv = { ArrowLeft: -st, ArrowUp: -st, ArrowRight: st, ArrowDown: st }[e.key];
    if (dv) { e.preventDefault(); editOpen(o => (o.off += dv)); }
    else if (e.key === 'Delete' || e.key === 'Backspace') { e.preventDefault(); delOpen(); }
    else if (e.key === 'Escape') select(null);
    return;
  }
  if (selWall && e.key === 'Escape') { clearWallSel(); return; }
  const it = sel(); if (!it) return;
  const st = e.shiftKey ? 1 : (gridStep || 1);
  const mv = { ArrowLeft: [-st, 0], ArrowRight: [st, 0], ArrowUp: [0, -st], ArrowDown: [0, st] }[e.key];
  if (mv) { e.preventDefault(); edit(o => { o.x += mv[0]; o.z += mv[1]; clampInside(o); }); return; }
  const k = e.key.toLowerCase();
  if (k === 'r') edit(o => rotate(o, 90));
  else if (k === 'q') edit(o => rotate(o, 15));
  else if (k === 'e') edit(o => rotate(o, -15));
  else if (k === 'h' && !e.ctrlKey && !e.metaKey) setHidden(it, true);
  else if (e.key === 'Delete' || e.key === 'Backspace') { e.preventDefault(); del(); }
  else if (e.key === 'Escape') select(null);
});


// ───────── 칸막이 벽 판 ─────────
function partLabels(axis, a, b) { $(a).textContent = axis === 'v' ? '왼쪽 벽에서' : '뒷벽에서'; $(b).textContent = axis === 'v' ? '뒷벽에서' : '왼쪽 벽에서'; }
function fillNewPart() {
  const v = $('pAxis').value === 'v'; partLabels($('pAxis').value, 'pAtL', 'pA0L');
  $('pAt').value = Math.round((v ? S.room.w : S.room.d) / 2 - 5); $('pA0').value = 0; $('pLen').value = v ? S.room.d : S.room.w; $('pDw').value = 0;
}
$('pAxis').onchange = fillNewPart;
$('pAdd').onclick = () => {
  const pt = { id: S.nextId++, axis: $('pAxis').value, at: parseFloat($('pAt').value) || 0, a0: parseFloat($('pA0').value) || 0, len: num('pLen', 20), t: 10, dw: Math.max(0, parseFloat($('pDw').value) || 0), doff: null, dh: 210, dk: 'door' };
  clampPart(pt); S.parts.push(pt); selectPart(pt.id);
};
$('pDraw').onclick = () => setDraw(true);
$('drawBtn').onclick = () => setDraw(!drawOn);
// ───────── 바깥 나무 판 ─────────
// ───────── 바깥 벽 고르기: 누른 자리에 문·창문 달기 ─────────
let selWall = null, hovWall = null, wallSelG = null;   // {key, a}
function clearWallSel() {
  if (!selWall && !hovWall) return;
  selWall = null; hovWall = null; $('wallPanel').classList.add('hidden'); drawWallSel();
}
function selectWall(w) {
  if (roomOn) setRoomMode(false);
  const had = selOpen != null || selPart != null, hadT = selOut != null;
  selId = null; selOpen = null; selPart = null; selOut = null; selWall = w; pickedTab('open');
  for (const id of ['selPanel', 'openPanel', 'partPanel', 'outPanel']) $(id).classList.add('hidden');
  $('wallPanel').classList.remove('hidden');
  if (had) buildRoom(); else { if (hadT) buildOutside(); drawWallSel(); }
  fillWall(); refresh();
}
// 고른 벽(진한 파랑)·마우스 올린 벽(옅은 파랑)을 벽 위에 덧그리고, 누른 자리에 점과 거리
function drawWallSel() {
  if (!wallSelG) { wallSelG = new THREE.Group(); scene.add(wallSelG); }
  disposeTree(wallSelG); wallSelG.clear();
  const list = [[selWall, '#2563EB', 0.55]];
  if (hovWall && !(selWall && selWall.key === hovWall.key)) list.push([hovWall, '#60A5FA', 0.35]);
  for (const [w, col, op] of list) {
    const e = w && EDGE[w.key]; if (!e) continue;
    const H = roomH(e.room) / 100, mat = new THREE.MeshBasicMaterial({ color: col, transparent: true, opacity: op, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 });
    for (const [s0, s1, other] of e.segs) {
      if (other != null) continue;
      const mid = (s0 + s1) / 2, cx = e.A[0] + (e.horiz ? mid : 0) - e.n[0] * WALL_T / 2, cz = e.A[1] + (e.horiz ? 0 : mid) - e.n[1] * WALL_T / 2;
      const m = new THREE.Mesh(new THREE.BoxGeometry((s1 - s0) / 100 + 0.03, H + 0.02, WALL_T / 100 + 0.03), mat);
      m.position.set(SX(cx), H / 2, SZ(cz)); if (!e.horiz) m.rotation.y = Math.PI / 2; m.renderOrder = 6; wallSelG.add(m);
    }
  }
  const e = selWall && EDGE[selWall.key]; if (!e) return;
  const H = roomH(e.room) / 100, a = selWall.a, px = e.A[0] + (e.horiz ? a : 0) - e.n[0] * WALL_T / 2, pz = e.A[1] + (e.horiz ? 0 : a) - e.n[1] * WALL_T / 2;
  for (const [r, col, y] of [[0.11, '#1D4ED8', 0.02], [0.07, '#ffffff', 0.03]]) {
    const d = new THREE.Mesh(new THREE.CylinderGeometry(r, r, 0.01, 32), new THREE.MeshBasicMaterial({ color: col, depthTest: false }));
    d.position.set(SX(px), H + y, SZ(pz)); d.renderOrder = 9; wallSelG.add(d);
  }
  const lb = document.createElement('div'); lb.className = 'wallAt'; lb.textContent = `${e.horiz ? '왼쪽' : '뒤쪽'} 끝에서 ${mm(a)}`;
  const o = new CSS2DObject(lb); o.position.set(SX(px - e.n[0] * 40), H, SZ(pz - e.n[1] * 40)); wallSelG.add(o);
}
function fillWall() {
  const e = selWall && EDGE[selWall.key]; if (!e) return;
  const open = e.segs.filter(s => s[2] == null).reduce((n, [a, b]) => n + b - a, 0), cnt = S.openings.filter(o => o.wall === e.key).length;
  $('wTitle').textContent = e.name;
  $('wInfo').textContent = `바깥 벽 · 길이 ${mm(open)} · 문·창 ${cnt}개`;
  $('wAt').textContent = `누른 자리(${e.horiz ? '왼쪽' : '뒤쪽'} 끝에서 ${mm(selWall.a)})에 달기`;
}
(() => {
  const box = $('wBtns');
  for (const type of ['door', 'entry', 'window', 'sash', 'balcony']) {
    const b = document.createElement('button'); b.type = 'button';
    b.innerHTML = `<i style="background:${OPEN_COLOR[type]}"></i>`; b.append(OPEN[type].name);
    b.onclick = () => {
      if (!selWall) return;
      const w = selWall, o = addOpening(w.key, type, w.a);   // 단 것을 고름 (✥로 옮기기)
      if (o) toast(`${OPEN[type].name}을 달았어요 · ✥로 벽 따라 옮겨요`);
    };
    box.appendChild(b);
  }
})();
function selectOut(id) {
  if (id != null && roomOn) setRoomMode(false);
  clearWallSel();
  const had = selOpen != null || selPart != null;
  selId = null; selOpen = null; selPart = null; selOut = id; if (id != null) pickedTab('out');
  $('selPanel').classList.add('hidden'); $('openPanel').classList.add('hidden'); $('partPanel').classList.add('hidden'); $('outPanel').classList.toggle('hidden', !selT());
  if (had) buildRoom(); else buildOutside();
  fillOut(); refresh();
}
function fillOut() {
  const o = selT(); if (!o) return;
  $('outName').textContent = OUT_NAME[o.kind];
  if (document.activeElement !== $('tS')) $('tS').value = Math.round(o.s * 100);
  $('tSv').textContent = Math.round(o.s * 100) + '%';
}
function delOut() { const o = selT(); if (!o) return; S.outside = S.outside.filter(x => x !== o); selectOut(null); }
function editOut(fn) { const o = selT(); if (!o) return; fn(o); clampOut(o); buildOutside(); fillOut(); refresh(); }
$('tS').oninput = () => editOut(o => (o.s = clamp((+$('tS').value || 100) / 100, 0.3, 2.5)));
$('tRot').onclick = () => editOut(o => (o.rot = norm(o.rot + 45)));
$('tDel').onclick = delOut;
// 새 나무: 방 둘레를 돌며 다른 나무와 안 겹치는 첫 자리
function addOut(kind) {
  ensureOutside();
  const W = S.room.w, D = S.room.d, o = { id: S.nextId++, kind, x: 0, z: 0, s: kind === 'bush' ? 1 : 1.1, rot: Math.round(Math.random() * 360), c: Math.floor(Math.random() * 4) };
  const free = (x, z) => S.outside.every(q => Math.hypot(q.x - x, q.z - z) > (outR(q) + outR(o)) * 0.8);
  let spot = null;
  search: for (const d of [kind === 'bush' ? 60 : 170, 260, 360, 480]) {
    const cand = [];
    for (let a = -60; a <= W + 60; a += 50) cand.push([a, -d]);
    for (let a = -60; a <= D + 60; a += 50) cand.push([-d, a], [W + d, a]);
    for (let a = -60; a <= W + 60; a += 50) cand.push([a, D + d]);
    for (const [x, z] of cand) if (free(x, z)) { spot = [x, z]; break search; }
  }
  [o.x, o.z] = spot || [-300, -300];
  clampOut(o); S.outside.push(o); selectOut(o.id);
  toast(`${OUT_NAME[kind]}를 넣었어요 · ✥를 끌어 옮겨요`);
}
$('addPine').onclick = () => addOut('pine');
$('addRound').onclick = () => addOut('round');
$('addBush').onclick = () => addOut('bush');
$('outClear').onclick = () => { S.outside = []; selectOut(null); toast('바깥 나무·덤불을 모두 지웠어요 · Ctrl+Z로 되돌려요'); };
$('outReset').onclick = () => { S.outside = defaultOutside(); selectOut(null); };

function selectPart(id) {
  if (id != null && roomOn) setRoomMode(false);
  clearWallSel();
  selId = null; selOpen = null; selPart = id; selOut = null; if (id != null) pickedTab('parts');
  $('outPanel').classList.add('hidden'); $('selPanel').classList.add('hidden'); $('openPanel').classList.add('hidden'); $('partPanel').classList.toggle('hidden', !selP());
  buildRoom(); fillPart(); refresh();
}
function fillPart(posOnly) {
  const p = selP(); if (!p) return;
  const set = (id, v) => { if (document.activeElement !== $(id)) $(id).value = v; };
  set('qAxis', p.axis); set('qAt', fmt(p.at)); set('qA0', fmt(p.a0)); partLabels(p.axis, 'qAtL', 'qA0L');
  if (posOnly) return;
  $('qTitle').textContent = p.rj ? partName(p) : '선택한 칸막이 벽';
  for (const id of ['qAxis', 'qAt', 'qA0', 'qLen']) $(id).disabled = !!p.rj;  // 방 사이 벽은 방을 따라감
  $('qRjNote').classList.toggle('hidden', !p.rj); $('qDel').textContent = p.rj ? '벽 없애기 (트임)' : '삭제';
  set('qLen', fmt(p.len)); set('qT', fmt(p.t)); set('qDw', fmt(p.dw)); set('qDo', fmt(p.doff)); set('qDh', fmt(p.dh));
  set('qDk', !p.dw ? 'none' : pLeaf(p) ? (p.dd ? 'door2' : 'door') : 'hole');
  $('qDw').disabled = $('qDo').disabled = $('qDh').disabled = !p.dw;
  const sw = $('qSw'), keep = { dside: p.dside, dlo: p.dlo };
  sw.innerHTML = '';
  for (const [s, lo] of p.dd ? [[1, true], [-1, true]] : [[1, true], [1, false], [-1, true], [-1, false]]) { p.dside = s; p.dlo = lo; sw.add(new Option(partSwingName(p), `${s}|${lo ? 1 : 0}`)); }
  Object.assign(p, keep); sw.value = `${p.dside}|${p.dlo ? 1 : 0}`;
  $('qSwRow').querySelector('label:last-child').classList.toggle('hidden', !pLeaf(p));
}
$('qDk').onchange = () => editPart(p => {
  const k = $('qDk').value;
  if (k === 'none') p.dw = 0; else { if (!p.dw) { p.dw = 90; p.doff = null; } if (k === 'door' || k === 'door2') p.dk = 'door'; else delete p.dk; }
  setDouble(p, k === 'door2');
});
// 양문으로 (폭이 좁으면 120cm까지 넓힘, 가운데 자리는 그대로) / 한쪽 문으로
function setDouble(p, on) {
  if (!on) { delete p.dd; return; }
  p.dk = 'door'; p.dd = true; p.dlo = true;
  if (p.dw < 120) { const c = p.doff + p.dw / 2; p.dw = Math.min(120, p.len - 10); p.doff = c - p.dw / 2; }
}
$('qSw').onchange = () => editPart(p => { const [s, lo] = $('qSw').value.split('|'); p.dside = +s; p.dlo = lo === '1'; });
function editPart(fn) { const p = selP(); if (!p) return; fn(p); clampPart(p); if (p.rj) syncJoints(); buildRoom(); fillPart(); refresh(); }
$('qAxis').onchange = () => editPart(p => { p.axis = $('qAxis').value; const v = p.axis === 'v'; p.len = v ? S.room.d : S.room.w; p.a0 = 0; p.at = (v ? S.room.w : S.room.d) / 2 - p.t / 2; p.doff = null; });
$('qAt').onchange = () => editPart(p => (p.at = parseFloat($('qAt').value) || 0));
$('qA0').onchange = () => editPart(p => (p.a0 = parseFloat($('qA0').value) || 0));
$('qLen').onchange = () => editPart(p => (p.len = num('qLen', 20)));
$('qT').onchange = () => editPart(p => (p.t = num('qT', 5)));
$('qDw').onchange = () => editPart(p => { const was = p.dw; p.dw = Math.max(0, parseFloat($('qDw').value) || 0); if (!was) p.doff = null; });
$('qDo').onchange = () => editPart(p => (p.doff = parseFloat($('qDo').value) || 0));
$('qDh').onchange = () => editPart(p => (p.dh = num('qDh', 100)));
function delPart() {
  const p = selP(); if (!p) return;
  if (p.rj) { selPart = null; $('partPanel').classList.add('hidden'); setJoint(p.rj, 'open'); toast('벽을 없애 트인 곳으로 했어요 · 방 고치기에서 다시 벽으로'); return; }
  S.parts = S.parts.filter(q => q !== p); selPart = null; $('partPanel').classList.add('hidden'); buildRoom(); refresh(); }
$('qDel').onclick = delPart;
function renderPartList() {
  const ul = $('plist'); ul.innerHTML = '';
  S.parts.forEach(p => {
    const li = document.createElement('li'); if (p.id === selPart) li.className = 'on';
    li.innerHTML = `<span class="dot" style="background:${S.room.wall}"></span><span class="nm"></span><span class="dm">${p.axis === 'v' ? '세로' : '가로'} · ${mm(p.len)}mm${p.dw ? ` · ${pLeaf(p) ? '문' : '문 구멍'} ${mm(p.dw)}` : ''}</span>`;
    li.querySelector('.nm').textContent = partName(p);
    if (badPart.has(p.id)) { const s = document.createElement('span'); s.className = 'bad'; s.textContent = '!'; s.title = '문 열리는 자리를 가구가 막음'; li.appendChild(s); }
    li.onclick = () => selectPart(p.id);
    ul.appendChild(li);
  });
}
// 고른 칸막이 벽 위의 손잡이·단추 (CSS2D). 손잡이는 ✥처럼 화면 위치로 누름을 알아냄
const PH = {};
for (const [k, cls, txt, tip] of [['end0', 'knob sq', '', '끌어 벽 길이'], ['end1', 'knob sq', '', '끌어 벽 길이'], ['dl', 'knob dot', '', '끌어 문 폭'], ['dr', 'knob dot', '', '끌어 문 폭'], ['door', 'knob', '⇔', '끌어 문 옮기기']]) {
  const e = document.createElement('div'); e.className = cls; e.textContent = txt; e.title = tip;
  const o = new CSS2DObject(e); o.visible = false; scene.add(o); PH[k] = o;
}
const ptbEl = document.createElement('div'), ptbIn = document.createElement('div'); ptbIn.className = 'ptb'; ptbEl.appendChild(ptbIn);
ptbIn.addEventListener('pointerdown', e => e.stopPropagation());
const ptb = new CSS2DObject(ptbEl); ptb.visible = false; scene.add(ptb);
let ptbSig = '';
const ghostEl = document.createElement('div'); ghostEl.className = 'ghost'; ghostEl.textContent = '+ 여기에 문';
const ghost = new CSS2DObject(ghostEl); ghost.visible = false; scene.add(ghost);
const ptbDock = document.createElement('div'); ptbDock.className = 'ptb-dock hidden'; document.getElementById('view').appendChild(ptbDock);
function hidePartUI() { for (const o of Object.values(PH)) o.visible = false; ptb.visible = false; ptbDock.classList.add('hidden'); ghost.visible = false; }
function pickHandle(e) {
  if (view === 'walk' || selPart == null) return null;
  const pad = e.pointerType === 'mouse' ? 3 : 12;
  for (const [k, o] of Object.entries(PH)) {
    if (!o.visible) continue;
    const r = o.element.getBoundingClientRect();
    if (r.width > 0 && e.clientX >= r.left - pad && e.clientX <= r.right + pad && e.clientY >= r.top - pad && e.clientY <= r.bottom + pad) return k;
  }
  return null;
}
function partTools(pt) {
  const leaf = pLeaf(pt), sig = pt.id + '|' + pt.dw + '|' + leaf + '|' + !!pt.dd; if (sig === ptbSig) return; ptbSig = sig;
  ptbIn.innerHTML = '';
  const b = (t, fn, cls) => { const x = document.createElement('button'); x.type = 'button'; x.textContent = t; if (cls) x.className = cls; x.onclick = e => { e.stopPropagation(); fn(); }; ptbIn.appendChild(x); };
  if (pt.dw > 0) {
    if (leaf) {
      b('⇄ 열리는 쪽', () => editPart(p => (p.dside = -p.dside)));
      if (!pt.dd) b('↕ 경첩', () => editPart(p => (p.dlo = !p.dlo)));
      b(pt.dd ? '한쪽 문' : '양문', () => editPart(p => setDouble(p, !p.dd)));
      b('구멍만', () => editPart(p => delete p.dk));
    }
    else b('문짝 달기', () => editPart(p => (p.dk = 'door')));
    b('문 빼기', () => editPart(p => (p.dw = 0)));
  } else {
    b('+ 문 달기', () => addPartDoorAt(pt, null));
    if (!pt.rj) b('가로·세로', () => { $('qAxis').value = pt.axis === 'v' ? 'h' : 'v'; $('qAxis').onchange(); });
  }
  b(pt.rj ? '벽 없애기 (트임)' : '지우기', delPart, 'danger');
}
// 칸막이 벽 이름: 방 사이 벽은 두 방 이름으로
function partName(p) {
  if (p.rj) { const n = id => (S.room.rooms.find(q => q.id === id) || {}).name || '?', [a, b] = p.rj.split('-').map(Number); return `${n(a)}·${n(b)} 사이 벽`; }
  return `칸막이 벽 ${S.parts.filter(q => !q.rj).indexOf(p) + 1}`;
}
function partDims(pt) {
  const v = pt.axis === 'v', y = 0.02, tk = 0.05, d = pt.dw > 0, d0 = pt.a0 + pt.doff, d1 = d0 + pt.dw, end = pt.a0 + pt.len, cc = pt.at + pt.t / 2;
  const segs = d ? [[pt.a0, d0], [d1, end]] : [[pt.a0, end]], solid = segs.reduce((p, q) => (q[1] - q[0] > p[1] - p[0] ? q : p));
  const m = (solid[0] + solid[1]) / 2;  // 벽 양옆 거리는 문 없는 쪽에서 잼
  const others = [...cutRects(), ...S.parts.filter(q => q !== pt).flatMap(partRects)];
  let lo = 0, hi = v ? S.room.w : S.room.d;
  for (const r of others) {
    const [r0, r1, s0, s1] = v ? [r.x0, r.x1, r.z0, r.z1] : [r.z0, r.z1, r.x0, r.x1];
    if (s0 >= m || s1 <= m) continue;
    if (r1 <= pt.at + 0.5) lo = Math.max(lo, r1);
    if (r0 >= pt.at + pt.t - 0.5) hi = Math.min(hi, r0);
  }
  const P = (a, c) => { const [x, z] = pXZ(pt, a, c); return [SX(x), SZ(z)]; };
  const tA = v ? [tk, 0] : [0, tk], tC = v ? [0, tk] : [tk, 0];  // 끝 눈금: 길이 방향 치수엔 가로지르게, 가로지르는 치수엔 길이 방향으로
  const rj = !!pt.rj;  // 방 사이 벽: 자리·길이는 방을 따라가니 문만 고침
  if (pt.at - lo >= 0.5) setDim(0, P(m, lo), P(m, pt.at), tC, y, pt.at - lo, rj ? null : val => editPart(p => (p.at = lo + val)));
  if (hi - pt.at - pt.t >= 0.5) setDim(1, P(m, pt.at + pt.t), P(m, hi), tC, y, hi - pt.at - pt.t, rj ? null : val => editPart(p => (p.at = hi - p.t - val)));
  // 벽 길이 방향: 문 앞 · 문 폭 · 문 뒤 (문이 열리는 반대쪽에 나란히)
  const ds = d && pLeaf(pt) && pt.dside < 0 ? 1 : -1, cl = cc + ds * (pt.t / 2 + 18);
  if (d) {
    if (pt.doff >= 0.5) setDim(2, P(pt.a0, cl), P(d0, cl), tA, y, pt.doff, val => editPart(p => (p.doff = val)));
    setDim(3, P(d0, cl), P(d1, cl), tA, y, pt.dw, val => editPart(p => (p.dw = Math.max(30, val))));
    if (end - d1 >= 0.5) setDim(4, P(d1, cl), P(end, cl), tA, y, end - d1, val => editPart(p => (p.doff = p.len - p.dw - val)));
  } else setDim(2, P(pt.a0, cl), P(end, cl), tA, y, pt.len, rj ? null : val => editPart(p => (p.len = Math.max(20, val))));
  dimGeo.attributes.position.needsUpdate = true;
  const c = P(m, cc), mv = P(m, cc - ds * (pt.t / 2 + 24));  // ✥는 치수와 반대쪽 벽 옆
  tag.position.set(c[0], S.room.h / 100 + 0.08, c[1]);
  tagTxt.textContent = rj ? partName(pt) : '칸막이 벽';
  tagEl.classList.toggle('bad', badPart.has(pt.id)); tag.visible = true;
  if (!rj) updateMoveBtn(mv[0], 0.02, mv[1]);
  // 손잡이: 벽 양 끝(■), 문 양 끝(●), 문 가운데(⇔)
  const put = (k, a, cc2 = cc) => { const q = P(a, cc2); PH[k].position.set(q[0], 0.02, q[1]); PH[k].visible = !drag || drag.mode === 'ph'; };
  if (!rj) { put('end0', pt.a0); put('end1', end); }
  if (d) { put('dl', d0); put('dr', d1); put('door', (d0 + d1) / 2, cc - ds * (pt.t / 2 + 24)); }  // ⇔는 폭 숫자 반대쪽
  // 단추 줄: 위에서 보기에선 문(없으면 벽 가운데) 옆, 치수 바깥쪽으로 뻗게 안쪽 상자를 밀어 둠
  const ta = d ? (d0 + d1) / 2 : pt.a0 + pt.len / 2;
  const floatBar = view === 'top' && Math.abs(Math.sin(topAng)) < 1e-3 && Math.cos(topAng) > 0;  // 돌려 본 위에서 보기·3D는 화면 아래에 붙임
  if (floatBar) {
    const across = v ? S.room.w : S.room.d, room = s => (s < 0 ? pt.at : across - pt.at - pt.t);
    const ts = room(ds) < 200 && room(-ds) > room(ds) ? -ds : ds;
    const tq = P(ta, cc + ts * (pt.t / 2 + 45)); ptb.position.set(tq[0], 0.02, tq[1]);
    ptbIn.style.transform = v ? `translateX(calc(${ts * 50}% + ${ts * 6}px))` : `translateY(calc(${ts * 50}% + ${ts * 6}px))`;
    ptbIn.classList.toggle('col', v);  // 세로 벽 옆은 단추를 세로로 쌓아 좁게
    if (ptbIn.parentElement !== ptbEl) ptbEl.appendChild(ptbIn);
  } else {  // 3D: 보는 방향에 따라 치수와 겹치니 화면 아래 가운데에 붙여 둠
    ptbIn.classList.remove('col'); ptbIn.style.transform = '';
    if (ptbIn.parentElement !== ptbDock) ptbDock.appendChild(ptbIn);
  }
  partTools(pt); ptb.visible = !drag && floatBar; ptbDock.classList.toggle('hidden', !!drag || floatBar || view === 'walk');
}
// ───────── 방 고치기 (화면에서 방 고르기 · 끌어 옮기기 · ■ 크기 · 새 방 · 바깥 벽 문·창 · 방 사이 벽·문·트임) ─────────
let roomOn = false, selRoom = null;
const selR = () => S.room.rooms.find(q => q.id === selRoom) || S.room.rooms[0];
function rectViz() {  // 바닥 위 네모 표시 (가로·세로 1m짜리를 늘려 씀)
  const g = new THREE.Group();
  const fm = new THREE.MeshBasicMaterial({ color: '#2563EB', transparent: true, opacity: 0.1, depthWrite: false, depthTest: false, side: THREE.DoubleSide });
  const f = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), fm); f.rotation.x = -Math.PI / 2; f.position.set(0.5, 0, 0.5); f.renderOrder = 6;
  const lm = new THREE.LineBasicMaterial({ color: '#2563EB', depthTest: false, transparent: true });
  const l = new THREE.LineLoop(new THREE.BufferGeometry().setFromPoints([[0, 0], [1, 0], [1, 1], [0, 1]].map(([x, z]) => new THREE.Vector3(x, 0, z))), lm); l.renderOrder = 6;
  g.add(f, l); g.visible = false; g.userData.mats = [fm, lm]; scene.add(g); return g;
}
function showRect(g, q, color) { g.position.set(SX(q.x), 0.03, SZ(q.z)); g.scale.set(Math.max(q.w, 1) / 100, 1, Math.max(q.d, 1) / 100); g.userData.mats.forEach(m => m.color.set(color)); g.visible = true; }
const rmSel = rectViz(), rmPrev = rectViz();
const RH = {};
for (const k of ['l', 'r', 't', 'b']) {
  const e = document.createElement('div'); e.className = 'knob sq'; e.title = '끌어 방 크기';
  const o = new CSS2DObject(e); o.visible = false; scene.add(o); RH[k] = o;
}
function updateRoomUI() {
  const q = roomOn && view !== 'walk' ? selR() : null, dragging = drag && (drag.mode === 'rmv' || drag.mode === 'rsz');
  for (const k in RH) RH[k].visible = false;
  if (!q || dragging) { rmSel.visible = false; return; }
  showRect(rmSel, q, '#2563EB');
  const cx = q.x + q.w / 2, cz = q.z + q.d / 2;
  const at = { l: [q.x, cz], r: [q.x + q.w, cz], t: [cx, q.z], b: [cx, q.z + q.d] };
  for (const [k, [x, z]] of Object.entries(at)) { RH[k].position.set(SX(x), 0.03, SZ(z)); RH[k].visible = true; }
}
function pickRoomHandle(e) {
  if (!roomOn || view === 'walk') return null;
  const pad = e.pointerType === 'mouse' ? 3 : 12;
  for (const [k, o] of Object.entries(RH)) {
    if (!o.visible) continue;
    const r = o.element.getBoundingClientRect();
    if (r.width > 0 && e.clientX >= r.left - pad && e.clientX <= r.right + pad && e.clientY >= r.top - pad && e.clientY <= r.bottom + pad) return k;
  }
  return null;
}
const roomAt = p => (p ? S.room.rooms.find(q => inRect(q, p[0], p[1])) || null : null);
function setRoomMode(on) {
  if (on) {
    if (tapeOn) setTapeMode(false); if (drawOn) setDraw(false); if (underMode) setUnderMode(null);
    if (view === 'walk') setView('3d');
    select(null); pickedTab('room');
    if (!S.room.rooms.some(q => q.id === selRoom)) selRoom = S.room.rooms[0].id;
  }
  roomOn = on;
  $('roomBtn').classList.toggle('on', on); $('rMode').classList.toggle('on', on);
  $('rMode').textContent = on ? '✓ 방 고치기 끝내기' : '▦ 화면에서 방 고치기';
  el.style.cursor = ''; buildRoom(); renderRoomList(); setHint();
  if (on) toast('방을 끌어 다른 방 옆에 대면 착 붙어요 · ■로 크기 · 바깥 벽 +로 문·창 · 방 사이 표시로 벽·문·트임');
}
function roomDown(e) {
  const hk = pickRoomHandle(e), q = selR();
  if (hk && q) { ctl().enabled = false; drag = { mode: 'rsz', k: hk, q, id: e.pointerId, cand: null }; el.setPointerCapture(e.pointerId); RH[hk].element.classList.add('on'); return; }
  const p = floorHit(), r = roomAt(p);
  if (!r) return;  // 빈 곳: 화면 돌리기·옮기기
  if (r.id !== selRoom) { selRoom = r.id; fillRoom(); updateRoomUI(); }
  ctl().enabled = false; drag = { mode: 'rmv', q: r, id: e.pointerId, g: p, cand: null }; el.setPointerCapture(e.pointerId);
}
// 끄는 중: 다른 방 벽에 25cm 안이면 착 붙고, 아니면 10cm 단위. 놓기 전까지는 미리 보기만 (빨강 = 놓을 수 없음)
function roomSnap(v, cands, tol) { let b = null, bd = tol; for (const c of cands) if (Math.abs(c - v) < bd) { bd = Math.abs(c - v); b = c; } return b; }
function roomDragMove(p) {
  const q = drag.q, others = S.room.rooms.filter(o => o !== q), tol = 25, g10 = v => Math.round(v / 10) * 10;
  const xs = others.flatMap(o => [o.x, o.x + o.w]), zs = others.flatMap(o => [o.z, o.z + o.d]);
  const c = { ...q };
  if (drag.mode === 'rmv') {
    const fit = (v, size, list) => { const a = roomSnap(v, list, tol), b = roomSnap(v + size, list, tol); if (a == null && b == null) return g10(v); if (b == null || (a != null && Math.abs(a - v) <= Math.abs(b - size - v))) return a; return b - size; };
    c.x = fit(q.x + p[0] - drag.g[0], q.w, xs); c.z = fit(q.z + p[1] - drag.g[1], q.d, zs);
  } else {
    const k = drag.k, horiz = k === 'l' || k === 'r', v = horiz ? p[0] : p[1], s = roomSnap(v, horiz ? xs : zs, tol) ?? g10(v);
    if (k === 'l') { const R = q.x + q.w; c.x = Math.min(s, R - 60); c.w = R - c.x; }
    if (k === 'r') c.w = Math.max(60, s - q.x);
    if (k === 't') { const B = q.z + q.d; c.z = Math.min(s, B - 60); c.d = B - c.z; }
    if (k === 'b') c.d = Math.max(60, s - q.z);
  }
  drag.cand = c; drag.err = roomsOk(S.room.rooms.map(o => (o === q ? c : o)));
  showRect(rmPrev, c, drag.err ? '#DC2626' : '#2563EB'); updateRoomUI();
  tag.position.set(SX(c.x + c.w / 2), 0.3, SZ(c.z + c.d / 2)); tagTxt.textContent = `${q.name} ${mm(c.w)}×${mm(c.d)}` + (drag.err ? ` · ${drag.err}` : '');
  tagEl.classList.toggle('bad', !!drag.err); tag.visible = true;
}
function endRoomDrag(e) {
  const d = drag; drag = null; ctl().enabled = true; rmPrev.visible = false; tag.visible = false;
  Object.values(RH).forEach(o => o.element.classList.remove('on'));
  const tap = downAt && Math.hypot(e.clientX - downAt[0], e.clientY - downAt[1]) < 5, q = d.q, c = d.cand;
  if (tap || !c || (c.x === q.x && c.z === q.z && c.w === q.w && c.d === q.d)) { updateRoomUI(); return; }
  if (d.err) { toast(d.err); updateRoomUI(); return; }
  roomOp(() => {
    if (d.mode === 'rmv') moveRoomContent(q, c.x - q.x, c.z - q.z); else resizeOpenings(q, c);
    Object.assign(q, { x: c.x, z: c.z, w: c.w, d: c.d });
  }, { fit: q });
}
function roomName(kind) {
  const names = new Set(S.room.rooms.map(q => q.name)), base = RK[kind].n;
  if (kind === 'room') { let i = S.room.rooms.filter(q => q.kind === 'room').length + 1; while (names.has('방 ' + i)) i++; return '방 ' + i; }
  if (!names.has(base)) return base;
  let i = 2; while (names.has(base + ' ' + i)) i++; return base + ' ' + i;
}
// 새 방: 집 오른쪽 빈 자리에 따로 만듦 (끌어서 다른 방 옆에 대면 붙음). 바닥·벽 색·천장은 고른 방 것을 이어받음
function addRoom(kind) {
  const K = RK[kind], R = S.room.rooms, base = selR();
  let q = null;
  for (const [x, z] of [[S.room.w + 100, 0], [0, S.room.d + 100], [S.room.w + 100, S.room.d + 100]]) {
    const c = { id: S.nextId, name: roomName(kind), kind, x, z, w: K.w, d: K.d };
    if (base && base.h) c.h = base.h;
    if (base && base.wall) c.wall = base.wall;
    if (!roomsOk([...R, c])) { q = c; break; }
  }
  if (!q) { toast('집이 너무 커서 새 방을 놓을 자리가 없어요 (40m까지)'); return; }
  S.nextId++;
  roomOp(() => { R.push(q); });
  // 문 하나 (현관은 현관문) · 베란다는 샷시창
  const wallKey = 'r' + q.id + 'b';
  addOpening(wallKey, kind === 'entry' ? 'entry' : kind === 'bal' ? 'sash' : 'door', null);
  selRoom = q.id; setRoomMode(true); fillRoom(); updateRoomUI(); camFit();
  toast(`${q.name}을 만들었어요 · 끌어서 다른 방 옆에 대면 착 붙어요`);
}
// 바깥 벽 + 메뉴: 고르면 그 자리에 달고 고른 상태로 (끌어 옮기기·여는 방향은 문·창 탭)
const extPop = document.createElement('div'); extPop.className = 'extpop hidden'; document.getElementById('view').appendChild(extPop);
extPop.addEventListener('pointerdown', ev => ev.stopPropagation());
function extMenu(btn, wall, a) {
  extPop.innerHTML = '';
  for (const type of ['door', 'entry', 'window', 'sash', 'balcony']) {
    const b = document.createElement('button'); b.type = 'button';
    b.innerHTML = `<i style="background:${OPEN_COLOR[type]}"></i>`; b.append(OPEN[type].name);
    b.onclick = () => { extPop.classList.add('hidden'); const o = addOpening(wall, type, a); if (o) toast(`${OPEN[type].name}을 달았어요 · ✥로 벽 따라 옮겨요`); };
    extPop.appendChild(b);
  }
  const r = btn.getBoundingClientRect(), v = $('view').getBoundingClientRect();
  extPop.style.left = Math.min(r.left - v.left, v.width - 140) + 'px'; extPop.style.top = Math.min(r.bottom - v.top + 4, v.height - 200) + 'px';
  extPop.classList.remove('hidden');
}
addEventListener('pointerdown', () => extPop.classList.add('hidden'));
// 방 빼기: 안에 있던 가구·칸막이 벽, 그 방 벽에만 있던 문·창문도 같이
function removeRoom(q) {
  if (!q) return;
  if (S.room.rooms.length < 2) { toast('방이 하나뿐이라 뺄 수 없어요'); return; }
  const rest = S.room.rooms.filter(o => o !== q);
  const its = S.items.filter(it => inRect(q, it.x, it.z));
  if (its.length && !confirm(`'${q.name}'을 빼면 안에 있는 가구 ${its.length}개도 지워져요. 뺄까요?`)) return;
  if (sel() && its.includes(sel())) select(null);
  roomOp(() => {
    S.room.rooms = rest; S.items = S.items.filter(it => !its.includes(it)); S.openings = S.openings.filter(o => !o.wall.startsWith('r' + q.id) || !/^[tblr]$/.test(o.wall.slice(String(q.id).length + 1)));
    S.parts = S.parts.filter(p => { if (p.rj) return true; const [x, z] = pXZ(p, p.a0 + p.len / 2, p.at + p.t / 2); return !inRect(q, x, z); });
  }, { items: true });
  selRoom = S.room.rooms[0].id; fillRoom(); updateRoomUI();
  toast(`${q.name} 뺐어요 · Ctrl+Z로 되돌려요`);
}
// 방 사이: 벽 · 문 · 트임
function setJoint(key, st, dbl) {  // dbl: 양문 (팬트리·드레스룸을 붙일 때)
  const o = S.room.open, i = o.indexOf(key);
  if (st === 'open') { if (i < 0) o.push(key); } else if (i >= 0) o.splice(i, 1);
  syncJoints();
  const pt = S.parts.find(p => p.rj === key);
  if (pt) {
    if (st === 'door') { if (!pt.dw) { pt.dw = Math.min(90, pt.len - 10); pt.doff = null; clampPart(pt); } pt.dk = 'door'; if (dbl) setDouble(pt, true); }
    else if (st === 'wall') pt.dw = 0;
    clampPart(pt);
  }
  if (!S.parts.some(p => p.id === selPart)) { selPart = null; $('partPanel').classList.add('hidden'); }
  buildRoom(); refresh();
}
function roomHover() {
  if (pickRoomHandle(lastMove)) { el.style.cursor = 'pointer'; return; }
  el.style.cursor = roomAt(floorHit()) ? 'move' : '';
}
// 방 판
function renderRoomList() {
  const ul = $('rlist'); ul.innerHTML = '';
  const cur = selR();
  for (const q of S.room.rooms) {
    const li = document.createElement('li'); if (roomOn && q === cur) li.className = 'on';
    li.innerHTML = `<span class="dot" style="background:${RK[q.kind].c}"></span><span class="nm"></span><span class="dm">${mm(q.w)}×${mm(q.d)} · ${(q.w * q.d / 10000).toFixed(1)}㎡</span>`;
    li.querySelector('.nm').textContent = q.name;
    li.onclick = () => { selRoom = q.id; if (!roomOn) setRoomMode(true); fillRoom(); updateRoomUI(); };
    ul.appendChild(li);
  }
  const tot = S.room.rooms.reduce((a, q) => a + q.w * q.d, 0) / 10000;
  $('rTot').textContent = `${tot.toFixed(1)}㎡ · 약 ${(tot / 3.3058).toFixed(1)}평`;
  updTabCounts();
}
let wallSig = '';
function fillWallOpts() {
  const sig = EDGES.map(e => e.key + e.name).join('|') + '#' + S.parts.map(p => p.id + partName(p)).join(','); if (sig === wallSig) return; wallSig = sig;
  for (const id of ['nWall', 'oWall']) {
    const s = $(id), v = s.value; s.innerHTML = ''; for (const e of EDGES) s.add(new Option(e.name, e.key));
    if (id === 'nWall') S.parts.forEach(p => s.add(new Option(partName(p), 'p' + p.id)));  // 칸막이에는 문만
    if (EDGE[v] || [...s.options].some(o => o.value === v)) s.value = v;
  }
}

// ───────── 평면도 그림 따라 그리기 (그림은 서버에 따로, 놓을 자리는 S.room.under {x, z 가운데 cm, w 가로 cm, rot, op, on}) ─────────
let underImg = null, underTex = null, underMesh = null, underMode = null, underA = null, underTape = null;
function loadUnderTex(src) {
  if (underTex) { underTex.dispose(); underTex = null; }
  if (!src) { buildUnder(); return; }
  underTex = new THREE.TextureLoader().load(src, () => buildUnder());
  underTex.colorSpace = THREE.SRGBColorSpace; underTex.anisotropy = renderer.capabilities.getMaxAnisotropy();
}
function buildUnder() {
  if (!underMesh) {
    underMesh = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.MeshBasicMaterial({ transparent: true, depthWrite: false, toneMapped: false }));
    underMesh.rotation.order = 'YXZ'; underMesh.renderOrder = 2; underMesh.visible = false; scene.add(underMesh);
  }
  const u = S.room.under, img = underTex && underTex.image, ok = !!(underImg && u && img && img.width);
  underMesh.userData.ok = ok && u.on !== false;
  if (!ok) return;
  const m = underMesh.material; if (m.map !== underTex) { m.map = underTex; m.needsUpdate = true; }
  m.opacity = u.op;
  const w = u.w / 100; underMesh.scale.set(w, w * img.height / img.width, 1);
  underMesh.rotation.set(-Math.PI / 2, -u.rot * Math.PI / 180, 0);  // 그림 위쪽 = 뒤쪽, rot만큼 시계 방향
  underMesh.position.set(SX(u.x), 0.012, SZ(u.z));
}
function fillUnder() {
  const has = !!underImg, u = S.room.under;
  $('uPick').textContent = has ? '다른 그림으로' : '그림 올리기';
  for (const id of ['uOn', 'uOp', 'uScale', 'uMove', 'uRot', 'uDel']) $(id).disabled = !has || !u;
  if (u) { $('uOn').checked = u.on !== false; if (document.activeElement !== $('uOp')) $('uOp').value = Math.round(u.op * 100); }
  $('uScale').classList.toggle('on', underMode === 's1' || underMode === 's2'); $('uMove').classList.toggle('on', underMode === 'move');
}
function setUnderMode(m) {
  if (m) { if (tapeOn) setTapeMode(false); if (drawOn) setDraw(false); if (roomOn) setRoomMode(false); if (view === 'walk') setView('top'); select(null); }
  underMode = m; underA = null;
  if (underTape) { dropTape(underTape); underTape = null; }
  el.style.cursor = m ? (m === 'move' ? 'move' : 'crosshair') : '';
  fillUnder(); setHint();
}
function underDown(e) {
  if (underMode !== 'move') return;  // 축척 맞추기는 손을 뗄 때 (화면 옮기기와 구분)
  const p = floorHit(), u = S.room.under; if (!p || !u) return;
  ctl().enabled = false; drag = { mode: 'under', id: e.pointerId, g: p, x0: u.x, z0: u.z }; el.setPointerCapture(e.pointerId);
}
function underHover() {
  if (underMode === 's2' && underTape) { const p = floorHit(); if (p) setTape(underTape, underA, [Math.round(p[0]), Math.round(p[1])]); }
}
// 두 점을 찍고 실제 길이를 넣으면 첫 점을 기준으로 그림 크기를 맞춤
function underTap() {
  const p0 = floorHit(); if (!p0) return;
  const p = [Math.round(p0[0]), Math.round(p0[1])];
  if (underMode === 's1') { underA = p; underTape = tapeObj(); setTape(underTape, p, p); underMode = 's2'; setHint(); return; }
  const a = underA, L = Math.hypot(p[0] - a[0], p[1] - a[1]);
  if (L < 5) return;
  setTape(underTape, a, p);
  const v = parseFloat(prompt(`두 점 사이 실제 길이를 넣어 주세요 (mm)\n지금 그림에서는 ${mm(L)} mm예요.`, '') || '') / 10;  // mm → cm
  const u = S.room.under;
  if (v > 0 && u) {
    const f = v / L;
    u.w = Math.round(u.w * f * 10) / 10; u.x = Math.round((a[0] + (u.x - a[0]) * f) * 10) / 10; u.z = Math.round((a[1] + (u.z - a[1]) * f) * 10) / 10;
    buildUnder(); refresh(); toast('축척을 맞췄어요 · 그림 위에 방을 맞춰 놓아 보세요');
  }
  setUnderMode(null);
}
// 그림 파일 → 긴 쪽 2000px 이하 JPEG로 줄여 서버에
function shrinkImage(file) {
  return new Promise((res, rej) => {
    const im = new Image(), url = URL.createObjectURL(file);
    im.onload = () => {
      URL.revokeObjectURL(url);
      const k = Math.min(1, 2000 / Math.max(im.width, im.height)), cv = document.createElement('canvas');
      cv.width = Math.round(im.width * k); cv.height = Math.round(im.height * k);
      const g = cv.getContext('2d'); g.fillStyle = '#fff'; g.fillRect(0, 0, cv.width, cv.height); g.drawImage(im, 0, 0, cv.width, cv.height);
      let out = cv.toDataURL('image/jpeg', 0.85); if (out.length > 2.8e6) out = cv.toDataURL('image/jpeg', 0.6);
      res(out);
    };
    im.onerror = () => { URL.revokeObjectURL(url); rej(new Error('그림을 열 수 없어요')); };
    im.src = url;
  });
}
$('uPick').onclick = () => $('uFile').click();
$('uFile').onchange = async () => {
  const f = $('uFile').files[0]; $('uFile').value = '';
  if (!f || !plan.id) return;
  let img;
  try { img = await shrinkImage(f); } catch (e) { toast(e.message); return; }
  toast('그림 올리는 중…');
  const r = await req(API, { action: 'under', id: plan.id, img });
  if (r.status !== 200) { toast(msgOf(r.data)); return; }
  underImg = img; loadUnderTex(img);
  if (!S.room.under) S.room.under = { x: S.room.w / 2, z: S.room.d / 2, w: Math.max(S.room.w, S.room.d, 600), rot: 0, op: 0.5, on: true };
  else S.room.under.on = true;
  refresh(); if (view !== 'top') setView('top');
  setUnderMode('s1'); toast('그림을 깔았어요 · 길이를 아는 두 점을 차례로 누르면 축척이 맞춰져요');
};
$('uOn').onchange = () => { if (S.room.under) { S.room.under.on = $('uOn').checked; buildUnder(); refresh(); } };
$('uOp').oninput = () => { if (S.room.under) { S.room.under.op = clamp((+$('uOp').value || 50) / 100, 0.05, 1); buildUnder(); refresh(); } };
$('uScale').onclick = () => setUnderMode(underMode === 's1' || underMode === 's2' ? null : 's1');
$('uMove').onclick = () => setUnderMode(underMode === 'move' ? null : 'move');
$('uRot').onclick = () => { const u = S.room.under; if (!u) return; u.rot = (u.rot + 90) % 360; buildUnder(); refresh(); };
$('uDel').onclick = async () => {
  if (!underImg || !confirm('평면도 그림을 뺄까요? 함께 쓰는 사람 모두에게서 빠져요.')) return;
  const r = await req(API, { action: 'under', id: plan.id, img: null });
  if (r.status !== 200) { toast(msgOf(r.data)); return; }
  underImg = null; delete S.room.under; setUnderMode(null); loadUnderTex(null); refresh();
};
$('cZin').onclick = () => camZoom(1.25);
$('cZout').onclick = () => camZoom(1 / 1.25);
$('cFit').onclick = camFit;
$('cRot').onclick = camRot;

// ───────── 줄자 ─────────
let tapeOn = false, tapeCur = null;
const tapes = [];
const tapeMat = new THREE.LineBasicMaterial({ color: '#EA580C', depthTest: false, transparent: true });
function tapeObj() {
  const geo = new THREE.BufferGeometry(); geo.setAttribute('position', new THREE.Float32BufferAttribute(new Float32Array(18), 3));
  const l = new THREE.LineSegments(geo, tapeMat); l.renderOrder = 11; l.frustumCulled = false; scene.add(l);
  const e = document.createElement('div'); e.className = 'tape'; const lb = new CSS2DObject(e); scene.add(lb);
  return { l, lb, e };
}
function dropTape(t) { scene.remove(t.l); t.l.geometry.dispose(); scene.remove(t.lb); t.e.remove(); }
function clearTapes() { tapes.forEach(dropTape); tapes.length = 0; if (tapeCur) { dropTape(tapeCur); tapeCur = null; } $('tapeClr').classList.add('hidden'); }
// 벽·가구·문틀 모서리 선에 10cm 안이면 착 붙고, 아니면 1cm 단위. Shift = 가로·세로로만
function tapeSnap(p, shift, from) {
  const xs = [0, S.room.w], zs = [0, S.room.d];
  for (const r of [...live().filter(o => !isFlat(o)).map(box), ...solids()]) { xs.push(r.x0, r.x1); zs.push(r.z0, r.z1); }
  for (const o of S.openings) { const g = wallGeo(o.wall); if (!g) continue; for (const a of [o.off, o.off + o.w]) { const q = g.p(a); if (g.e.horiz) xs.push(q[0]); else zs.push(q[1]); } }
  const near = (v, arr) => { let b = null, bd = 10; for (const c of arr) if (Math.abs(c - v) < bd) { bd = Math.abs(c - v); b = c; } return b; };
  let x = near(p[0], xs) ?? Math.round(p[0]), z = near(p[1], zs) ?? Math.round(p[1]);
  if (shift && from) { if (Math.abs(x - from[0]) > Math.abs(z - from[1])) z = from[1]; else x = from[0]; }
  return [x, z];
}
function setTape(t, a, b) {
  const y = 0.03, A = [SX(a[0]), SZ(a[1])], B = [SX(b[0]), SZ(b[1])], L = Math.hypot(b[0] - a[0], b[1] - a[1]);
  let ux = 1, uz = 0; if (L > 0.01) { ux = (b[0] - a[0]) / L; uz = (b[1] - a[1]) / L; }
  const px = -uz * 0.07, pz = ux * 0.07;
  const arr = t.l.geometry.attributes.position.array;
  arr.set([A[0], y, A[1], B[0], y, B[1], A[0] - px, y, A[1] - pz, A[0] + px, y, A[1] + pz, B[0] - px, y, B[1] - pz, B[0] + px, y, B[1] + pz]);
  t.l.geometry.attributes.position.needsUpdate = true;
  t.lb.position.set((A[0] + B[0]) / 2, y, (A[1] + B[1]) / 2);
  const dx = Math.abs(b[0] - a[0]), dz = Math.abs(b[1] - a[1]);
  t.e.textContent = L < 0.5 ? '시작점 · 끝점을 누르세요' : `${mm(L)} mm` + (dx > 0.5 && dz > 0.5 ? `  (가로 ${mm(dx)} · 세로 ${mm(dz)})` : '');
}
function tapeClick(e) {
  const p0 = floorHit(); if (!p0) return;
  if (!tapeCur) { const p = tapeSnap(p0); tapeCur = tapeObj(); tapeCur.a = p; setTape(tapeCur, p, p); return; }
  const p = tapeSnap(p0, e.shiftKey, tapeCur.a);
  if (Math.hypot(p[0] - tapeCur.a[0], p[1] - tapeCur.a[1]) < 0.5) return;
  setTape(tapeCur, tapeCur.a, p); tapes.push(tapeCur); tapeCur = null; $('tapeClr').classList.remove('hidden');
}
function setTapeMode(on) {
  if (on && drawOn) setDraw(false);
  if (on && roomOn) setRoomMode(false);
  if (on && underMode) setUnderMode(null);
  tapeOn = on; $('tapeBtn').classList.toggle('on', on);
  if (tapeCur) { dropTape(tapeCur); tapeCur = null; }
  if (on) { if (view === 'walk') setView('3d'); select(null); }
  el.style.cursor = on ? 'crosshair' : ''; setHint();
}

// ───────── 1인칭으로 걸어 보기 ─────────
const walk = { x: 0, z: 0, yaw: 0, pitch: 0, oy: 0, op: 0, keys: new Set(), joy: null, saved: null };   // joy: 조이스틱 {x, y} (-1..1, y는 앞)   // oy·op: 3인칭 카메라만 아바타 둘레로 돌린 만큼
const RAD = 22;  // 몸 반지름 (cm)
const EYE_H = AV_HEIGHT - 0.1;   // m, 1인칭 눈높이 (아바타 키에 맞춤)
function pushBox(lx, lz, hw, hd) {  // 원(몸)을 상자 밖으로
  const qx = clamp(lx, -hw, hw), qz = clamp(lz, -hd, hd), dx = lx - qx, dz = lz - qz, d = Math.hypot(dx, dz);
  if (d >= RAD) return null;
  if (d > 1e-6) return [qx + dx / d * RAD, qz + dz / d * RAD];
  const pen = [hw - lx, lx + hw, hd - lz, lz + hd], i = pen.indexOf(Math.min(...pen));
  return [[hw + RAD, lz], [-hw - RAD, lz], [lx, hd + RAD], [lx, -hd - RAD]][i];
}
// 닫힌 문 자리 (칸막이 벽 · 방 사이 벽의 문): 걸어 보기에서만 벽처럼 막음. 문짝 없는 빈 문 구멍은 그대로 지나감
function closedDoorRects() {
  const rs = [];
  for (const pt of S.parts) {
    const span = (s0, s1) => rs.push(pt.axis === 'v' ? { x0: pt.at, x1: pt.at + pt.t, z0: s0, z1: s1 } : { x0: s0, x1: s1, z0: pt.at, z1: pt.at + pt.t });
    if (pLeaf(pt) && !openDoors.has('p' + pt.id)) span(pt.a0 + pt.doff, pt.a0 + pt.doff + pt.dw);
    for (const r of partOps(pt)) if (DOORISH.includes(r.o.type) && !openDoors.has('o' + r.o.id)) span(r.s0, r.s1);
  }
  return rs;
}
// 열린 문짝 자리: 경첩에서 열리는 쪽으로 벽과 직각으로 선 얇은 판 (두께 LEAF_T). 걸어 보기에서 벽처럼 막음
const LEAF_T = 4, LEAF_IN = 5;   // cm, 문짝 두께 · 문틀만큼 경첩이 안쪽
function openLeafRects() {
  const rs = [];
  // (hx, hz): 경첩 자리(벽 면), (nx, nz): 열리는 쪽, len: 문짝 길이
  const leaf = (hx, hz, nx, nz, len) => {
    const ex = hx + nx * len, ez = hz + nz * len, t = LEAF_T / 2;
    rs.push(nx ? { x0: Math.min(hx, ex), x1: Math.max(hx, ex), z0: hz - t, z1: hz + t } : { x0: hx - t, x1: hx + t, z0: Math.min(hz, ez), z1: Math.max(hz, ez) });
  };
  for (const pt of S.parts) {
    if (!pLeaf(pt) || !openDoors.has('p' + pt.id)) continue;
    const cs = pt.dside > 0 ? pt.at + pt.t : pt.at, [nx, nz] = pXZ(pt, 0, pt.dside), a0 = pt.a0 + pt.doff + LEAF_IN, a1 = pt.a0 + pt.doff + pt.dw - LEAF_IN;
    const hinges = pt.dd ? [a0, a1] : [pt.dlo ? a0 : a1], len = (a1 - a0) / hinges.length;
    for (const a of hinges) { const [hx, hz] = pXZ(pt, a, cs); leaf(hx, hz, nx, nz, len); }
  }
  for (const o of S.openings) {
    if (!DOORISH.includes(o.type) || !openDoors.has('o' + o.id)) continue;
    const g = wallGeo(o.wall); if (!g) continue;
    const out = o.swing === 'out', n = out ? [-g.n[0], -g.n[1]] : g.n, a0 = o.off + LEAF_IN, a1 = o.off + o.w - LEAF_IN;
    const hinges = o.dd ? [a0, a1] : [hingeAtEnd1(o) ? a1 : a0], len = (a1 - a0) / hinges.length;
    for (const a of hinges) { const p = g.p(a); leaf(p[0] - (out ? g.n[0] * WALL_T : 0), p[1] - (out ? g.n[1] * WALL_T : 0), n[0], n[1], len); }
  }
  return rs;
}
// 걸어 보기에서 열고 닫을 수 있는 문: [{key, x, z (문 가운데, cm), w}]
function doorList() {
  const out = [];
  for (const pt of S.parts) if (pLeaf(pt)) { const [x, z] = pXZ(pt, pt.a0 + pt.doff + pt.dw / 2, pt.at + pt.t / 2); out.push({ key: 'p' + pt.id, x, z, w: pt.dw }); }
  for (const o of S.openings) {
    if (!DOORISH.includes(o.type)) continue;
    const g = wallGeo(o.wall); if (!g) continue;
    const [x, z] = g.p(o.off + o.w / 2); out.push({ key: 'o' + o.id, x: x - g.n[0] * WALL_T / 2, z: z - g.n[1] * WALL_T / 2, w: o.w });
  }
  return out;
}
function walkResolve(x, z) {
  const doorRs = view === 'walk' ? [...closedDoorRects(), ...openLeafRects()] : [];
  for (let k = 0; k < 3; k++) {
    x = clamp(x, RAD, S.room.w - RAD); z = clamp(z, RAD, S.room.d - RAD);
    for (const r of [...solids(), ...doorRs]) { const cx = (r.x0 + r.x1) / 2, cz = (r.z0 + r.z1) / 2, q = pushBox(x - cx, z - cz, (r.x1 - r.x0) / 2, (r.z1 - r.z0) / 2); if (q) { x = cx + q[0]; z = cz + q[1]; } }
    for (const it of live()) {
      if (isFlat(it) || isSoft(it) || it.h < 25 || (it.y || 0) > 170) continue;  // 낮은 것(러그)·커튼·머리 위 물건은 통과
      const a = it.rot * Math.PI / 180, c = Math.cos(a), s = Math.sin(a), dx = x - it.x, dz = z - it.z;
      const q = pushBox(dx * c - dz * s, dx * s + dz * c, it.w / 2, it.d / 2);
      if (q) { x = it.x + q[0] * c + q[1] * s; z = it.z - q[0] * s + q[1] * c; }
    }
  }
  return [x, z];
}
// 처음 설 자리: 현관(없으면 문) 안쪽, 방 안을 보며. [x, z(cm), 카메라 yaw]
function spawnPoint() {
  let x = S.room.w / 2, z = S.room.d / 2, yaw = 0;
  const door = S.openings.find(o => o.type === 'entry') || S.openings.find(o => o.type === 'door') || S.openings.find(o => PASS.includes(o.type));
  if (door && EDGE[door.wall]) { const g = wallGeo(door.wall), p = g.p(door.off + door.w / 2); x = p[0] + g.n[0] * 70; z = p[1] + g.n[1] * 70; yaw = Math.atan2(-g.n[0], -g.n[1]); }
  [x, z] = walkResolve(x, z);
  return [x, z, yaw];
}
function enterWalk() {
  walk.saved = { pos: persp.position.clone(), tgt: ctl3.target.clone() };
  const mine = AV && AV.myPos();   // 내 아바타가 서 있는 자리에서 걷기 시작
  const [x, z, yaw] = mine ? [mine.x, mine.z, mine.yaw] : spawnPoint();
  [walk.x, walk.z] = walkResolve(x, z); walk.yaw = yaw; walk.pitch = -0.12; walk.oy = 0; walk.op = 0; walk.zoom = 1; wt.clear(); wt2 = null; walk.keys.clear();
  persp.fov = 70; persp.updateProjectionMatrix(); walkStep(0);
}
function leaveWalk() {
  persp.fov = 40; persp.updateProjectionMatrix(); walk.keys.clear(); joyReset(); setNearDoor(null);
  if (walk.saved) { persp.position.copy(walk.saved.pos); ctl3.target.copy(walk.saved.tgt); ctl3.update(); }
}
const angTo = (a, b) => Math.atan2(Math.sin(b - a), Math.cos(b - a));
function walkStep(dt) {
  const K = walk.keys, on = (...ks) => ks.some(k => K.has(k));
  const f = (on('w', 'arrowup') ? 1 : 0) - (on('s', 'arrowdown') ? 1 : 0);
  const r = (on('d') ? 1 : 0) - (on('a') ? 1 : 0);
  const tv = (on('arrowright', 'e') ? 1 : 0) - (on('arrowleft', 'q') ? 1 : 0);
  walk.yaw -= tv * 1.9 * dt;
  let sp = (K.has('shift') ? 280 : 140) * dt, run = K.has('shift'), follow = true;
  const fx = -Math.sin(walk.yaw), fz = -Math.cos(walk.yaw), rx = Math.cos(walk.yaw), rz = -Math.sin(walk.yaw);
  let mx = fx * f + rx * r, mz = fz * f + rz * r;
  // 조이스틱: 많이 밀수록 빨리, 끝까지 밀면 뜀. 3인칭은 카메라가 보는 쪽 기준으로 그쪽을 향해 몸을 돌려 걸음 (카메라는 그대로)
  const J = walk.joy, jm = J ? Math.min(1, Math.hypot(J.x, J.y)) : 0;
  if (jm > 0.15) {
    run = jm > 0.9; sp = (run ? 280 : 140 * Math.max(0.35, jm / 0.9)) * dt;
    if (AV && AV.isThird()) {
      const cy = walk.yaw + walk.oy;
      mx = -Math.sin(cy) * J.y + Math.cos(cy) * J.x; mz = -Math.cos(cy) * J.y - Math.sin(cy) * J.x;
      walk.yaw += angTo(walk.yaw, Math.atan2(-mx, -mz)) * (1 - Math.exp(-dt * 12));
      walk.oy = angTo(walk.yaw, cy); follow = false;
    } else { mx = fx * J.y + rx * J.x; mz = fz * J.y + rz * J.x; }
  }
  const m = Math.hypot(mx, mz);
  if (m > 0) [walk.x, walk.z] = walkResolve(walk.x + mx / m * sp, walk.z + mz / m * sp);
  if (m > 0 && follow && !(drag && drag.mode === 'orbit')) { const k = Math.exp(-dt * 2.5); walk.oy = Math.atan2(Math.sin(walk.oy), Math.cos(walk.oy)) * k; walk.op *= k; }
  nearDoorStep();
  // 아바타가 있으면 걸음 자리에 서고, 3인칭이면 카메라를 아바타 뒤에 (사이의 벽은 반쯤 비침)
  walk.dt = dt;
  if (AV && AV.walkUpdate(walk, m > 0, run, persp, walls, S.room.h / 100)) return;
  persp.position.set(SX(walk.x), Math.min(EYE_H, S.room.h / 100 - 0.15), SZ(walk.z));   // 1인칭: 아바타 눈높이
  persp.rotation.set(walk.pitch, walk.yaw, 0, 'YXZ');
}
addEventListener('keyup', e => walk.keys.delete(e.key.toLowerCase()));
addEventListener('blur', () => { walk.keys.clear(); joyReset(); });

// ── 조이스틱 (왼쪽 아래 고정): 가운데 손잡이를 끈 만큼 걸음. 놓으면 가운데로
const joyEl = $('joy'), joyKnob = joyEl.querySelector('i');
let joyId = null;
function joyReset() { joyId = null; walk.joy = null; joyEl.classList.remove('on'); joyKnob.style.transform = ''; }
function joyMove(e) {
  const b = joyEl.getBoundingClientRect(), R = b.width * 0.34;
  let dx = e.clientX - (b.left + b.width / 2), dy = e.clientY - (b.top + b.height / 2);
  const d = Math.hypot(dx, dy); if (d > R) { dx *= R / d; dy *= R / d; }
  joyKnob.style.transform = `translate(${dx}px, ${dy}px)`;
  walk.joy = { x: dx / R, y: -dy / R };
}
joyEl.addEventListener('pointerdown', e => {
  e.preventDefault(); e.stopPropagation(); if (joyId != null) return;
  joyId = e.pointerId; joyEl.setPointerCapture(e.pointerId); joyEl.classList.add('on'); joyMove(e);
});
joyEl.addEventListener('pointermove', e => { if (e.pointerId === joyId) joyMove(e); });
for (const ev of ['pointerup', 'pointercancel', 'lostpointercapture']) joyEl.addEventListener(ev, e => { if (e.pointerId === joyId) joyReset(); });
joyEl.addEventListener('contextmenu', e => e.preventDefault());

// ── 문 열기·닫기: 가까이 가면 🚪 버튼 (F 키), 문짝을 눌러도 됨. 닫힌 문은 지나가지 못함
const DOOR_REACH = 110;   // cm, 문 가장자리에서 이만큼 안이면 버튼이 뜸
let nearDoor = null;
function setNearDoor(d) {
  const key = d ? d.key : null, btn = $('doorBtn');
  if (key === (nearDoor && nearDoor.key) && (!key || btn.dataset.open === String(openDoors.has(key)))) return;
  nearDoor = d; btn.classList.toggle('hidden', !d);
  if (d) { const op = openDoors.has(key); btn.dataset.open = String(op); btn.querySelector('span').textContent = op ? '닫기' : '열기'; btn.title = (op ? '문 닫기' : '문 열기') + ' (F)'; }
}
function nearDoorStep() {
  let best = null, bd = Infinity;
  for (const d of doorList()) {
    const dist = Math.hypot(walk.x - d.x, walk.z - d.z) - d.w / 2;
    if (dist < DOOR_REACH && dist < bd) { bd = dist; best = d; }
  }
  setNearDoor(best);
}
// 문 열고 닫기 (mine: 내가 함 → 함께 보는 사람에게 알림). 닫을 때 문 자리에 서 있으면 밖으로 비켜 섬
function setDoor(key, open, mine) {
  if (open === openDoors.has(key)) return;
  if (open) openDoors.add(key); else openDoors.delete(key);
  if (view === 'walk') { [walk.x, walk.z] = walkResolve(walk.x, walk.z); if (nearDoor) setNearDoor({ ...nearDoor }); }
  if (mine && AV) AV.door(key, open);
}
function toggleNearDoor() { if (view === 'walk' && nearDoor) setDoor(nearDoor.key, !openDoors.has(nearDoor.key), true); }
$('doorBtn').addEventListener('pointerdown', e => e.stopPropagation());
$('doorBtn').onclick = e => { e.stopPropagation(); toggleNearDoor(); };
// 매 화면: 문짝을 목표 각도로 천천히
function doorStep(dt) {
  const k = 1 - Math.exp(-dt * 7);
  for (const [key, ps] of doorPivots) {
    const tgt = openDoors.has(key) ? 1 : 0;
    for (const p of ps) {
      const d = p.userData.door; if (Math.abs(d.cur - tgt) < 0.001) { if (d.cur !== tgt) { d.cur = tgt; p.rotation.y = d.ang * tgt; } continue; }
      d.cur += (tgt - d.cur) * k; p.rotation.y = d.ang * d.cur;
    }
  }
}
// 걸어 보기에서 짧게 누름: 누른 곳이 문짝이면 열고 닫음 (가까이 있을 때만)
let walkTap = null;
el.addEventListener('pointerdown', e => { walkTap = view === 'walk' ? { id: e.pointerId, x: e.clientX, y: e.clientY, t: performance.now() } : null; }, true);
el.addEventListener('pointerup', e => {
  const t = walkTap; walkTap = null;
  if (!t || view !== 'walk' || t.id !== e.pointerId || Math.hypot(e.clientX - t.x, e.clientY - t.y) > 10 || performance.now() - t.t > 450) return;
  setNdc(e);
  if (placing) { placeTap(); return; }
  // 누른 곳의 가구 (보이는 것 중 가장 가까운 것): 문보다 앞에 있으면 가구를 고름
  let item = null, itemD = Infinity;
  for (const h of ray.intersectObjects(itemsG.children, true)) if (h.object.userData.itemId) {
    let o = h.object, vis = true; while (o) { if (o.visible === false) vis = false; o = o.parent; }
    if (vis) { item = S.items.find(i => i.id === h.object.userData.itemId) || null; itemD = h.distance; break; }
  }
  const pickIt = () => { if (item) { if (item.id !== selId) select(item.id); } else if (selId != null) select(null); };
  for (const h of ray.intersectObjects(walls, true)) {
    if (h.distance > itemD) break;
    let o = h.object, key = null, wall = null;
    while (o) { if (o.userData.door) key = key || o.userData.door.key; if (walls.includes(o)) wall = o; o = o.parent; }
    if (key) {
      const d = doorList().find(x => x.key === key);
      if (d && Math.hypot(walk.x - d.x, walk.z - d.z) - d.w / 2 < DOOR_REACH * 2) setDoor(key, !openDoors.has(key), true);
      else toast('문에 조금 더 가까이 가 주세요');
      return;
    }
    if (!(wall && wall.userData.fadeOn)) { if (selId != null) select(null); return; }   // 반쯤 비친 벽 너머는 계속 찾음
  }
  pickIt();
});

// ───────── 되돌리기 판 · 화면 안내 ─────────
// 조각이 바뀐 뒤(되돌리기·다른 사람이 고침) 화면 다시 그리기
function afterPieces(keys) {
  if (!keys.length) return;
  const roomish = keys.some(k => !k.startsWith('items:') && !k.startsWith('outside:'));
  if (!S.items.some(i => i.id === selId)) selId = null;
  if (!S.openings.some(o => o.id === selOpen)) selOpen = null;
  if (!S.parts.some(p => p.id === selPart)) selPart = null;
  if (!(S.outside || []).some(o => o.id === selOut)) selOut = null;
  if (!S.room.rooms.some(q => q.id === selRoom)) selRoom = null;
  $('selPanel').classList.toggle('hidden', !sel()); $('openPanel').classList.toggle('hidden', !selO()); $('partPanel').classList.toggle('hidden', !selP()); $('outPanel').classList.toggle('hidden', !selT());
  if (roomish) { fillRoom(); buildRoom(); rebuildAll(); }
  else for (const k of keys) {
    if (!k.startsWith('items:')) continue;
    const id = +k.slice(6), it = S.items.find(i => i.id === id);
    if (it) buildItem(it); else dropMesh(id);
  }
  if (keys.some(k => k.startsWith('outside:'))) buildOutside();
  fillSel(); fillOpen(); fillPart(); fillOut(); refresh(); updUndo();
}
function dropMesh(id) { const g = meshes.get(id); if (g) { disposeTree(g); itemsG.remove(g); meshes.delete(id); } }
// 길게 눌러 메뉴를 열 때: 누르는 순간 시작된 끌기를 없던 일로 (그사이 바뀐 조각만 snap 때로)
function restoreSnap(snap) {
  const old = pieces(JSON.parse(snap)), keys = [];
  for (const [k] of diffOps()[0]) if (pieceOf(S, k) !== (base.get(k) ?? null)) { putPiece(S, k, old.get(k) ?? null); keys.push(k); }
  afterPieces(keys);
}
$('undoBtn').onclick = undo; $('redoBtn').onclick = redo;
$('tapeBtn').onclick = () => setTapeMode(!tapeOn);
$('tapeClr').onclick = clearTapes;
function setHint() {
  $('hint').innerHTML = placing
    ? `<b>${touchMQ.matches ? '바닥 찍기' : '클릭'}</b> 그 자리에 놓기 · <b>R</b> 90°${view === 'walk' ? '' : ' · <b>Q E</b> 15°'} · 벽·가구에 착 붙음 · <b>Esc</b>${view === 'walk' ? '' : '·<b>오른쪽 클릭</b>'} 그만`
    : underMode === 'move'
    ? '<b>끌기</b> 평면도 그림 옮기기 · <b>Esc</b> 그만'
    : underMode
    ? `<b>${underMode === 's1' ? '첫 점' : '둘째 점'} 누르기</b> 그림 위 길이를 아는 두 점 (예: 거실 벽 양 끝) → 실제 길이 넣기 · <b>Esc</b> 그만`
    : roomOn
    ? '<b>방 끌기</b> 옮기기 (다른 방 벽에 착 붙음) · <b>■ 끌기</b> 크기 · <b>+ 문·창</b> 바깥 벽에 달기 · <b>벽·문·트임</b> 누르면 바뀜 · <b>Delete</b> 빼기 · <b>Esc</b> 끝내기'
    : drawOn
    ? '<b>바닥을 누른 채 끌기</b> 칸막이 벽 그리기 (가로·세로로 맞춰짐, 벽 끝에 착 붙음) · <b>Esc</b> 그만'
    : tapeOn
    ?'<b>클릭</b> 시작점 → <b>클릭</b> 끝점 · <b>Shift</b> 가로·세로로만 · 벽·가구 모서리에 착 붙어요 · <b>Esc</b> 그만'
    : view === 'walk'
    ? '<b>W A S D</b>·<b>조이스틱</b> 걷기 (끝까지 밀면 뛰기) · <b>← →</b> 돌기 · <b>F</b>·<b>🚪</b> 문 열기·닫기 · <b>가구 누르기</b> 고르기 → <b>✥ 끌기</b> 옮기기 · <b>↻ 고리 끌기</b> 돌리기 · <b>R</b> 90° · <span class="kbd-only"><b>끌기</b> 카메라 돌리기 · <b>오른쪽 끌기</b></span><span class="touch-only"><b>끌기</b> 방향 · <b>두 손가락 끌기</b> 카메라 돌리기 · <b>오므리기</b> 확대</span><span class="kbd-only"> 둘러보기 · <b>휠</b> 확대</span> · <b>Shift</b> 빨리 · <b>Esc</b> 나가기'
    : view === '3d'
    ? '<b>클릭</b> 고르기 · <b>✥ 끌기</b> 옮기기 · <b>↻ 고리 끌기</b> 돌리기 · <b>R</b> 90° · <b>H</b> 숨기기 · <b>오른쪽 클릭</b> 메뉴<span class="touch-only"> · 끌기 = 화면 이동 · 두 손가락 끌기 = 돌리기</span><span class="kbd-only"> · 빈 곳 끌기 = 화면 이동 · <b>오른쪽 끌기</b> 돌리기 · <b>WASD</b> 이동 <b>QE</b> 돌리기 <b>+−</b> 확대</span>'
    : '<b>클릭</b> 고르기 · <b>✥ 끌기</b> 옮기기 · <b>↻ 고리 끌기</b> 돌리기 · <b>R</b> 90° · <b>H</b> 숨기기 · <b>오른쪽 클릭</b> 메뉴<span class="touch-only"> · 끌기 = 화면 이동</span><span class="kbd-only"> · 빈 곳 끌기 = 화면 이동 · <b>오른쪽 끌기</b> 돌리기 · <b>WASD</b> 이동 <b>QE</b> 돌리기 <b>+−</b> 확대</span>';
}

// ───────── 오른쪽 클릭 메뉴 ─────────
const ctxEl = document.createElement('div'); ctxEl.id = 'ctx'; ctxEl.className = 'hidden'; $('view').appendChild(ctxEl);
const toastEl = document.createElement('div'); toastEl.className = 'toast hidden'; $('view').appendChild(toastEl);
let rcAt = null, clip = null, toastT = 0;
function toast(msg) { toastEl.textContent = msg; toastEl.classList.remove('hidden'); clearTimeout(toastT); toastT = setTimeout(() => toastEl.classList.add('hidden'), 1600); }
function hideCtx() { ctxEl.classList.add('hidden'); }
function showCtx(x, y, items) {
  ctxEl.innerHTML = '';
  for (const m of items) {
    if (m === '-') { ctxEl.appendChild(document.createElement('hr')); continue; }
    if (m.hd) { const d = document.createElement('div'); d.className = 'hd'; d.textContent = m.hd; ctxEl.appendChild(d); continue; }
    const b = document.createElement('button');
    b.innerHTML = `<span></span>${m.k ? `<span class="k">${m.k}</span>` : ''}`; b.firstChild.textContent = m.t;
    if (m.danger) b.classList.add('danger'); b.disabled = !!m.off;
    b.onclick = () => { hideCtx(); m.fn(); };
    ctxEl.appendChild(b);
  }
  ctxEl.classList.remove('hidden');
  const r = $('view').getBoundingClientRect(), w = ctxEl.offsetWidth, h = ctxEl.offsetHeight;
  ctxEl.style.left = Math.max(6, Math.min(x - r.left, r.width - w - 6)) + 'px';
  ctxEl.style.top = Math.max(6, Math.min(y - r.top, r.height - h - 6)) + 'px';
}
function focusField(id) { const f = $(id); showFieldTab(f); f.scrollIntoView({ block: 'center', behavior: 'smooth' }); f.focus({ preventScroll: true }); if (f.select) f.select(); }
function copyItem(it) { clip = { ...it }; toast(`‘${it.name}’ 복사했어요 · Ctrl+V 또는 바닥 오른쪽 클릭으로 붙여넣기`); }
function pasteAt(p) {
  if (!clip) return;
  const c = { ...clip, id: S.nextId++, y: 0, yAuto: false };
  S.items.push(c);
  if (p) place(c, p[0], p[1]); else findFree(c);
  buildItem(c); select(c.id);
}
function addAt(p) {
  const t = TYPES[aType.value];
  const it = { id: S.nextId++, type: aType.value, name: $('aName').value.trim() || t.name, w: num('aW'), d: num('aD'), h: t.flat ? 1 : num('aH'), color: $('aC').value, x: p[0], z: p[1], y: 0, rot: 0 };
  if (t.y) it.y = Math.max(0, Math.min(t.y, hMax() - it.h - 5));
  S.items.push(it); place(it, p[0], p[1]); buildItem(it); $('aName').value = ''; select(it.id);
}
// 가장 가까운 벽(바깥 벽·잘라 낸 자리·칸막이 벽)에 딱 붙이기. 위에 올린 물건도 같이
function toWall(it) {
  const b = box(it), W = S.room.w, D = S.room.d, rs = ridersOf(it);
  const cand = [[-b.x0, 0], [W - b.x1, 0], [0, -b.z0], [0, D - b.z1]];
  for (const r of solids()) {
    if (r.z0 < b.z1 && r.z1 > b.z0) { if (r.x1 <= b.x0 + 0.5) cand.push([r.x1 - b.x0, 0]); if (r.x0 >= b.x1 - 0.5) cand.push([r.x0 - b.x1, 0]); }
    if (r.x0 < b.x1 && r.x1 > b.x0) { if (r.z1 <= b.z0 + 0.5) cand.push([0, r.z1 - b.z0]); if (r.z0 >= b.z1 - 0.5) cand.push([0, r.z0 - b.z1]); }
  }
  const m = cand.sort((p, q) => Math.hypot(...p) - Math.hypot(...q))[0];
  it.x += m[0]; it.z += m[1]; rs.forEach(o => { o.x += m[0]; o.z += m[1]; syncItem(o); });
}
function inRoom(p) {
  return p && p[0] >= 0 && p[0] <= S.room.w && p[1] >= 0 && p[1] <= S.room.d && !cutRects().some(r => p[0] > r.x0 && p[0] < r.x1 && p[1] > r.z0 && p[1] < r.z1);
}
function ctxItems() {
  if (roomOn) {
    const q = roomAt(floorHit());
    if (q) {
      selRoom = q.id; fillRoom(); updateRoomUI();
      const kn = RK[$('rKind').value].n;
      return [{ hd: `${q.name} · ${mm(q.w)}×${mm(q.d)}` },
        { t: '이름·크기 고치기', fn: () => focusField('rName') },
        { t: `새 ${kn} 만들기`, fn: () => addRoom($('rKind').value) },
        '-',
        { t: '방 고치기 끝내기', k: 'Esc', fn: () => setRoomMode(false) },
        { t: '이 방 빼기', k: 'Delete', danger: true, off: S.room.rooms.length < 2, fn: () => removeRoom(q) }];
    }
  }
  const it = pickItem();
  if (it) {
    select(it.id);
    return [{ hd: `${it.name} · ${mm(it.w)}×${mm(it.d)}×${mm(it.h)}` },
      { t: '치수·이름 고치기', fn: () => focusField('sW') },
      { t: '숨기기', k: 'H', fn: () => setHidden(sel(), true) },
      { t: '복제', k: 'Ctrl+D', fn: () => $('dupBtn').click() },
      { t: '복사', k: 'Ctrl+C', fn: () => copyItem(it) },
      '-',
      { t: '↺ 왼쪽으로 90° 돌리기', k: 'R', fn: () => edit(o => rotate(o, 90)) },
      { t: '↻ 오른쪽으로 90° 돌리기', fn: () => edit(o => rotate(o, -90)) },
      { t: '가장 가까운 벽에 붙이기', fn: () => edit(o => toWall(o)) },
      ...((it.y || 0) > 0 ? [{ t: '바닥에 내리기', fn: () => edit(o => { o.y = 0; o.yAuto = false; }) }] : []),
      '-',
      { t: '삭제', k: 'Delete', danger: true, fn: del }];
  }
  const pt = pickPart(), ph = pt && pickPartHit();
  if (pt) {
    selectPart(pt.id);
    return [{ hd: `${pt.rj ? partName(pt) : '칸막이 벽'} · ${mm(pt.len)} mm` },
      { t: '치수 고치기', fn: () => focusField('qLen') },
      ...(pt.dw ? [
        ...(pLeaf(pt) ? [{ t: '열리는 쪽 바꾸기', fn: () => editPart(p => (p.dside = -p.dside)) },
                         ...(pt.dd ? [] : [{ t: '경첩을 반대쪽으로', fn: () => editPart(p => (p.dlo = !p.dlo)) }]),
                         { t: pt.dd ? '한쪽 문으로' : '양문으로', fn: () => editPart(p => setDouble(p, !p.dd)) },
                         { t: '문짝 떼고 구멍만', fn: () => editPart(p => delete p.dk) }]
                      : [{ t: '문짝 달기', fn: () => editPart(p => (p.dk = 'door')) }]),
        { t: '문 빼기 (막힌 벽)', fn: () => editPart(p => (p.dw = 0)) }]
        : [{ t: '여기에 문 달기 (900mm)', fn: () => addPartDoorAt(pt, ph && ph.pt === pt ? ph.a : null) }]),
      ...(pt.rj ? [] : [{ t: '방향 바꾸기 (세로 ↔ 가로)', fn: () => { $('qAxis').value = pt.axis === 'v' ? 'h' : 'v'; $('qAxis').onchange(); } }]),
      '-',
      { t: pt.rj ? '벽 없애기 (트임)' : '삭제', k: 'Delete', danger: true, fn: delPart }];
  }
  const tr = pickOut();
  if (tr) {
    selectOut(tr.id);
    return [{ hd: OUT_NAME[tr.kind] },
      { t: '크기 고치기', fn: () => focusField('tS') },
      { t: '45° 돌리기', fn: () => $('tRot').click() },
      '-',
      { t: '삭제', k: 'Delete', danger: true, fn: delOut }];
  }
  const op = pickOpening();
  if (op) {
    selectOpen(op.id);
    const door = op.type === 'door';
    return [{ hd: `${OPEN[op.type].name} · ${EDGE[op.wall] ? EDGE[op.wall].name : ''}` },
      { t: '치수 고치기', fn: () => focusField('oW') },
      ...(door ? [{ t: '경첩을 반대쪽으로', fn: () => editOpen(o => (o.hinge = o.hinge === 'left' ? 'right' : 'left')) },
                  { t: op.swing === 'in' ? '바깥으로 열리게' : '방 안쪽으로 열리게', fn: () => editOpen(o => (o.swing = o.swing === 'in' ? 'out' : 'in')) }] : []),
      '-',
      { t: '삭제', k: 'Delete', danger: true, fn: delOpen }];
  }
  const p = floorHit(), here = inRoom(p) ? p : null, pending = pendingLocal();
  return [...(here ? [
      { hd: '여기에' },
      { t: `‘${TYPES[aType.value].name}’ 넣기`, fn: () => addAt(here) },
      { t: clip ? `‘${clip.name}’ 붙여넣기` : '붙여넣기', k: 'Ctrl+V', off: !clip, fn: () => pasteAt(here) },
      { t: '칸막이 벽 그리기', fn: () => setDraw(true) },
      { t: '방 만들기·고치기', fn: () => { selRoom = (roomAt(here) || selR()).id; setRoomMode(true); } },
      { t: '여기서 줄자 시작', fn:() => { setTapeMode(true); const q = tapeSnap(here); tapeCur = tapeObj(); tapeCur.a = q; setTape(tapeCur, q, q); } },
      ...(view !== 'walk' ? [{ t: '여기서 걸어 보기', fn: () => { setView('walk'); [walk.x, walk.z] = walkResolve(here[0], here[1]); walkStep(0); } }] : []),
      '-'] : []),
    { t: '되돌리기', k: 'Ctrl+Z', off: !hist.length && !pending, fn: undo },
    { t: '다시 하기', k: 'Ctrl+Y', off: !fut.length || pending, fn: redo },
    '-',
    { t: view === 'top' ? '3D로 보기' : '위에서 보기', fn: () => setView(view === 'top' ? '3d' : 'top') },
    { t: '집이 다 보이게', fn: camFit }];
}
document.addEventListener('pointerdown', e => { if (!ctxEl.contains(e.target)) hideCtx(); }, true);
el.addEventListener('pointerdown', e => { if (e.button === 2) { rcAt = [e.clientX, e.clientY]; topTurnDown(e); } }, true);
el.addEventListener('wheel', hideCtx, { passive: true });
addEventListener('resize', hideCtx);
el.addEventListener('contextmenu', e => {
  e.preventDefault();
  if (Date.now() - lastTouchT < 1500) return;  // 휴대폰 길게 누르기는 아래에서 따로 처리
  if (view === 'walk' || drag) return;
  if (rcAt && Math.hypot(e.clientX - rcAt[0], e.clientY - rcAt[1]) > 5) return;  // 오른쪽으로 끌어 화면을 옮긴 거면 메뉴 없음
  if (placing) { endPlace(); return; }   // 가구 놓기 중 오른쪽 클릭 = 그만
  setNdc(e); showCtx(e.clientX, e.clientY, ctxItems());
});

// ───────── 휴대폰: 길게 누르면 메뉴 ─────────
let lp = null, lpFired = false, lastTouchT = 0;
const lpEl = document.createElement('div'); lpEl.className = 'lp hidden'; $('view').appendChild(lpEl);
function lpCancel() { if (lp) { clearTimeout(lp.t); lp = null; } lpEl.classList.add('hidden'); }
function lpFire() {
  const { x, y, snap } = lp; lpCancel(); lpFired = true; moveEl.classList.remove('on');
  if (drag) {  // 누르는 순간 시작된 끌기는 없던 일로
    const id = drag.id; drag = null; riders = []; ctl().enabled = true;
    try { el.releasePointerCapture(id); } catch (err) {}
    if (JSON.stringify(S) !== snap) restoreSnap(snap);
    rmPrev.visible = false; tag.visible = false; updateRoomUI();
  }
  if (navigator.vibrate) navigator.vibrate(15);
  setNdc({ clientX: x, clientY: y }); showCtx(x, y, ctxItems());
}
el.addEventListener('pointerdown', e => {
  if (e.pointerType !== 'touch') return;
  lastTouchT = Date.now();
  if (lp) { lpCancel(); return; }  // 두 손가락(확대·이동)이면 취소
  if (view === 'walk') return;
  const r = $('view').getBoundingClientRect();
  lpEl.style.left = (e.clientX - r.left) + 'px'; lpEl.style.top = (e.clientY - r.top) + 'px';
  lpEl.classList.remove('hidden'); lpEl.style.animation = 'none'; void lpEl.offsetWidth; lpEl.style.animation = '';
  lp = { x: e.clientX, y: e.clientY, id: e.pointerId, snap: JSON.stringify(S), t: setTimeout(lpFire, 500) };
}, true);
el.addEventListener('pointermove', e => { if (lp && e.pointerId === lp.id && Math.hypot(e.clientX - lp.x, e.clientY - lp.y) > 10) lpCancel(); }, true);
for (const ev of ['pointerup', 'pointercancel']) el.addEventListener(ev, e => { if (lp && e.pointerId === lp.id) lpCancel(); }, true);

// ───────── 서버: 로그인 · 도면 목록 · 자동 저장 ─────────
async function req(url, body) {
  let res;
  try {
    res = await fetch(url, body ? { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }
      : { credentials: 'same-origin', headers: { Accept: 'application/json' } });
  } catch (e) { return { status: 0, data: { message: '연결이 끊겼어요.' } }; }
  let data = {};
  try { data = await res.json(); } catch (e) { /* 본문 없음 */ }
  return { status: res.status, data };
}
const msgOf = d => String((d && d.message) || '처리하지 못했어요.').replace(/^❌\s*/, '');
const storeGet = (k, d) => { try { return localStorage.getItem(k) ?? d; } catch (e) { return d; } };
const storeSet = (k, v) => { try { localStorage.setItem(k, v); } catch (e) { /* 저장 불가 */ } };
const API = '/api/ledger/interior', LAST_PLAN = 'interior_plan';
const plan = { id: null, rev: 0, list: [], busy: false, again: false, conflict: false, retryT: 0, saveT: 0 };
// 함께 고치기: 바뀐 조각을 차례로 보냄 (한 번에 하나씩). 다른 사람이 고친 것은 SSE(interior-avatar.js)로 받아 합침
const CID = Math.random().toString(36).slice(2, 12);   // 이 창의 이름 (내가 보낸 소식을 알아봄)
const sync = {
  dirty: new Set(),     // 기록했지만 아직 안 보낸 조각
  flight: null,         // 보내는 중인 조각 (Set)
  buf: [],              // 보내는 중인 조각에 대해 그사이 온 다른 사람 소식 (답을 받은 뒤 차례를 보고 합침)
  srv: new Set(),       // 서버에 있는 조각 (내가 아는 한) → 없으면 '새로 넣음'(n)으로 보냄
  keyRev: new Map(),    // 조각마다 마지막으로 반영한 rev (늦게 온 옛 소식은 버림)
  t: 0,
};
const isBusy = () => sync.dirty.size > 0 || !!sync.flight;

function setSaveState(kind, text) {
  const e = $('planState'); e.className = 'save-state ' + kind; e.textContent = text;
}
function queueOps(keys) {
  if (!plan.id) return;
  for (const k of keys) sync.dirty.add(k);
  setSaveState('wait', '저장 전');
  clearTimeout(sync.t); sync.t = setTimeout(flushOps, 60);
}
function buildOps(keys) {
  const ops = [];
  for (const k of keys) {
    const v = base.get(k);
    if (k === 'room') { ops.push({ k, v: JSON.parse(v) }); continue; }
    const [c, id] = k.split(':');
    if (v == null) { if (sync.srv.has(k)) ops.push({ k: c, id: +id, v: null }); continue; }   // 넣었다 바로 지운 것은 보낼 것 없음
    ops.push({ k: c, id: +id, v: JSON.parse(v), ...(sync.srv.has(k) ? {} : { n: true }) });
  }
  return ops;
}
async function flushOps() {
  clearTimeout(sync.t);
  if (!plan.id || sync.flight || !sync.dirty.size) return;
  const keys = [...sync.dirty]; sync.dirty.clear();
  const ops = buildOps(keys);
  if (!ops.length) { if (!isBusy()) setSaveState('ok', '저장됨'); return; }
  sync.flight = new Set(keys); setSaveState('wait', '저장 중…');
  const id = plan.id;
  const { status, data } = await req(API, { action: 'edit', id, cid: CID, nextId: S.nextId, ops });
  if (id !== plan.id) { sync.flight = null; return; }
  if (status === 200) {
    plan.rev = Math.max(plan.rev, data.rev);
    for (const [k, nid] of Object.entries(data.remap || {})) renameLocal(k, nid);   // 같은 번호를 다른 사람이 먼저 씀
    for (const o of data.ops) {
      const k = o.k === 'room' ? 'room' : o.k + ':' + o.id;
      sync.keyRev.set(k, data.rev);
      if (o.v == null) sync.srv.delete(k); else sync.srv.add(k);
    }
    S.nextId = Math.max(S.nextId, data.nextId);
    const p = plan.list.find(x => x.id === id); if (p) { p.rev = plan.rev; p.updated_at = data.updated_at; }
    sync.flight = null;
    const buf = sync.buf; sync.buf = []; buf.forEach(m => applyRemote(m));
    if (sync.dirty.size) flushOps(); else setSaveState('ok', '저장됨');
  } else {
    sync.flight = null;
    if (status === 401) { keys.forEach(k => sync.dirty.add(k)); setSaveState('bad', '로그인이 풀렸어요'); showAuth(); }
    else if (status === 400) { setSaveState('bad', msgOf(data)); toast(msgOf(data)); resync(); }   // 받지 않은 것은 서버 것으로 되돌림
    else { keys.forEach(k => sync.dirty.add(k)); setSaveState('bad', '저장 못 함 · 다시 시도할게요'); sync.t = setTimeout(flushOps, 4000); }
    const buf = sync.buf; sync.buf = []; buf.forEach(m => applyRemote(m));
  }
}
// 번호 바꾸기 (두 사람이 동시에 같은 번호로 넣었을 때 내 것을 옮김)
function renameLocal(k, nid) {
  const [c, id0] = k.split(':'), id = +id0, nk = c + ':' + nid;
  const fix = v => { if (v == null) return v; const o = JSON.parse(v); o.id = nid; return JSON.stringify(o); };
  const x = (S[c] || []).find(o => o.id === id); if (x) x.id = nid;
  if (base.has(k)) { base.set(nk, fix(base.get(k))); base.delete(k); }
  for (const list of [hist, fut]) for (const ops of list) for (const o of ops) if (o.k === k) { o.k = nk; o.a = fix(o.a); o.b = fix(o.b); }
  if (sync.dirty.delete(k)) sync.dirty.add(nk);
  if (sync.flight && sync.flight.delete(k)) sync.flight.add(nk);
  S.nextId = Math.max(S.nextId, nid + 1);
  if (c === 'items') { if (selId === id) selId = nid; dropMesh(id); if (x) buildItem(x); }
  else if (c === 'openings' && selOpen === id) selOpen = nid;
  else if (c === 'parts' && selPart === id) selPart = nid;
  else if (c === 'outside' && selOut === id) selOut = nid;
}
// 끄는 것이 다른 사람 손에 지워짐: 끌기를 그만둠
function dragTarget() { return drag && (drag.it || drag.pt || drag.o) || null; }
function cancelDrag() {
  if (!drag) return;
  const id = drag.id; drag = null; riders = []; ctl().enabled = true; moveEl.classList.remove('on');
  try { el.releasePointerCapture(id); } catch (err) { /* 이미 놓음 */ }
}
// 다른 사람이 고친 것 (SSE edit): 내가 고치는 중이거나 아직 안 보낸 조각은 건드리지 않음 (내 것이 나중에 서버에 가서 이김), 지운 것은 늘 따름
function applyRemote(m) {
  if (!plan.id || m.cid === CID) return;
  plan.rev = Math.max(plan.rev, m.rev); S.nextId = Math.max(S.nextId, m.nextId || 0);
  const p = plan.list.find(x => x.id === plan.id); if (p && m.name) { p.updated_by = m.name; p.rev = plan.rev; }
  const changed = [];
  for (const o of m.ops) {
    const k = o.k === 'room' ? 'room' : o.k + ':' + o.id;
    if (sync.flight && sync.flight.has(k)) { sync.buf.push({ ...m, ops: [o] }); continue; }
    if ((sync.keyRev.get(k) || 0) >= m.rev) continue;
    sync.keyRev.set(k, m.rev);
    const v = o.v == null ? null : JSON.stringify(o.v), wasSrv = sync.srv.has(k);
    if (v == null) sync.srv.delete(k); else sync.srv.add(k);
    const mine = pieceOf(S, k), b = base.get(k) ?? null;
    if (v != null && k !== 'room' && !wasSrv && (mine != null || b != null)) {   // 같은 번호로 동시에 넣음: 내 것을 새 번호로
      renameLocal(k, Math.max(S.nextId, (m.nextId || 0))); S.nextId++;
      putPiece(S, k, v); base.set(k, v); changed.push(k); continue;
    }
    if (v == null) {
      const t = dragTarget();
      if (t && k === dragTarget.key(t)) { cancelDrag(); toast(`${m.name || '다른 사람'}님이 지웠어요`); }
      putPiece(S, k, null); base.delete(k); sync.dirty.delete(k);
      for (const list of [hist, fut]) for (let i = list.length - 1; i >= 0; i--) { list[i] = list[i].filter(q => q.k !== k); if (!list[i].length) list.splice(i, 1); }
      changed.push(k); continue;
    }
    if (mine !== b || sync.dirty.has(k)) {
      // 같은 것을 나도 고치는 중: 내가 바꾼 칸(자리·이름 …)만 내 것, 나머지 칸은 그 사람 것으로 (방 전체는 내 것이 이김)
      if (k === 'room' || mine == null || b == null) continue;
      const M = JSON.parse(mine), Bo = JSON.parse(b), V = JSON.parse(v), out = { ...V };
      for (const f of new Set([...Object.keys(M), ...Object.keys(Bo)])) if (JSON.stringify(M[f]) !== JSON.stringify(Bo[f])) { if (f in M) out[f] = M[f]; else delete out[f]; }
      const ms = JSON.stringify(out); if (ms === mine) continue;
      putPiece(S, k, ms); if (!sync.dirty.has(k)) base.set(k, v); changed.push(k); continue;
    }
    putPiece(S, k, v); base.set(k, v); changed.push(k);
  }
  if (changed.length) { afterPieces(changed); renderPlans(); }
}
dragTarget.key = t => (drag.it ? 'items:' : drag.pt ? 'parts:' : (S.outside || []).includes(t) ? 'outside:' : 'openings:') + t.id;
// 서버 것을 다시 받아 맞춤 (연결이 끊겼다 다시 이음 · 누가 도면 전체를 저장함 · 내 것을 서버가 받지 않음). 아직 안 보낸 내 것은 남김
async function resync() {
  const id = plan.id; if (!id) return;
  const { status, data } = await req(`${API}?id=${id}`);
  if (status !== 200 || id !== plan.id) return;
  const srvS = normalize(data.plan.data);
  if (!Array.isArray(srvS.outside)) srvS.outside = JSON.parse(JSON.stringify(S.outside || []));
  const cur = pieces(S), mineKeys = new Set([...sync.dirty, ...(sync.flight || [])]), keep = new Map();
  for (const k of new Set([...cur.keys(), ...base.keys()])) if ((cur.get(k) ?? null) !== (base.get(k) ?? null) || mineKeys.has(k)) keep.set(k, cur.get(k) ?? null);
  const nb = pieces(srvS);
  sync.srv = new Set(nb.keys()); sync.keyRev.clear(); plan.rev = data.plan.rev;
  for (const k of mineKeys) { const v = base.get(k); if (v == null) nb.delete(k); else nb.set(k, v); }
  srvS.nextId = Math.max(srvS.nextId || 1, S.nextId);
  S = srvS; base = nb;
  for (const [k, v] of keep) putPiece(S, k, v);
  plan.list = data.plans; renderPlans();
  afterPieces(['room']); buildOutside(); clearTapes();
}
// 도면 전체 저장 (옛 도면 바꾸기 · 충돌 알림에서 '내 것으로 덮어쓰기'). 다른 사람 화면은 reload 소식을 받고 다시 맞춤
function baseState() {
  const o = { room: JSON.parse(base.get('room')), nextId: S.nextId };
  for (const c of COLLS) o[c] = [];
  for (const [k, v] of base) if (k !== 'room') o[k.split(':')[0]].push(JSON.parse(v));
  return o;
}
async function flushSave(force) {
  clearTimeout(plan.saveT); clearTimeout(plan.retryT);
  if (!plan.id || (plan.conflict && !force)) return;
  if (plan.busy) { plan.again = true; return; }
  plan.busy = true; plan.again = false; setSaveState('wait', '저장 중…');
  const id = plan.id, snap = baseState();
  const { status, data } = await req(API, { action: 'save', id, cid: CID, data: snap, rev: plan.rev, force: !!force });
  plan.busy = false;
  if (id !== plan.id) return;  // 그사이 다른 도면으로 바꿈
  if (status === 200) {
    plan.rev = data.rev; plan.conflict = false; $('conflict').classList.add('hidden');
    sync.srv = new Set(pieces(snap).keys()); sync.keyRev.clear();
    const p = plan.list.find(x => x.id === id); if (p) { p.rev = data.rev; p.updated_at = data.updated_at; }
    if (plan.again) flushSave(); else setSaveState('ok', '저장됨');
  } else if (status === 409) {
    plan.conflict = true; $('conflict').classList.remove('hidden'); setSaveState('bad', '저장 안 됨');
  } else if (status === 401) {
    setSaveState('bad', '로그인이 풀렸어요'); showAuth();
  } else {
    setSaveState('bad', status === 400 ? msgOf(data) : '저장 못 함 · 다시 시도할게요');
    if (status !== 400) plan.retryT = setTimeout(flushSave, 5000);
  }
}
// 바뀐 것을 다 보낼 때까지 기다림 (다른 도면으로 바꾸기 전)
async function flushAll() {
  commit();
  for (let i = 0; i < 50 && plan.id && isBusy(); i++) { if (!sync.flight) await flushOps(); else await new Promise(r => setTimeout(r, 100)); if (sync.t && !sync.flight && sync.dirty.size) { /* 다시 시도 대기 중 */ break; } }
}
// 창을 닫거나 다른 앱으로 넘어갈 때 아직 안 보낸 것을 보냄
function flushOnLeave() {
  if (!plan.id) return;
  commit(); if (!sync.dirty.size) return;
  const ops = buildOps([...sync.dirty]); if (!ops.length) return;
  try { navigator.sendBeacon(API, JSON.stringify({ action: 'edit', id: plan.id, cid: CID, nextId: S.nextId, ops })); sync.dirty.clear(); } catch (e) { /* 못 보냄 */ }
}
addEventListener('pagehide', flushOnLeave);
document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'hidden') { commit(); flushOps(); } });

function showAuth() { $('auth').classList.remove('hidden'); }
async function boot() {
  const { status, data } = await req(API);
  if (status === 401) {
    const token = storeGet('admin_token', '');
    if (token && !boot.triedToken) {
      boot.triedToken = true;
      if ((await req('/api/ledger/session', { action: 'login', password: token })).status === 200) { boot(); return; }
    }
    showAuth(); setSaveState('bad', '로그인 필요'); return;
  }
  if (status === 403) { if (window.siteNav) window.siteNav.denied(); return; }
  if (status !== 200) { setSaveState('bad', status ? '불러오지 못했어요' : '연결이 안 돼요'); return; }
  $('auth').classList.add('hidden');
  plan.list = data.plans;
  if (AV) AV.setMyLook(data.avatar);
  if (!plan.list.length) {
    // 처음: 예시 방을 '우리 집'으로 저장해 둠
    const r = await req(API, { action: 'add', name: '우리 집', data: exampleState() });
    if (r.status !== 200) { setSaveState('bad', msgOf(r.data)); return; }
    plan.list = [r.data.plan];
  }
  const last = +storeGet(LAST_PLAN, 0);
  openPlan((plan.list.find(p => p.id === last) || plan.list[0]).id);
}
async function openPlan(id) {
  if (plan.id) await flushAll();
  setSaveState('wait', '불러오는 중…');
  const { status, data } = await req(`${API}?id=${id}`);
  if (status !== 200) { setSaveState('bad', msgOf(data)); if (status === 404) boot(); return; }
  plan.list = data.plans;
  loadPlan(data.plan);
}
function loadPlan(p) {
  clearTimeout(plan.saveT); clearTimeout(plan.retryT); clearTimeout(sync.t);
  sync.dirty.clear(); sync.flight = null; sync.buf = []; sync.keyRev.clear();
  plan.id = p.id; plan.rev = p.rev; plan.conflict = false; $('conflict').classList.add('hidden');
  storeSet(LAST_PLAN, p.id);
  // 바깥 나무가 없는 옛 도면은 예전에 그리던 자리 그대로 만들어 넣고 바로 저장 (다음부터는 저장된 대로)
  const newOut = !Array.isArray(p.data && p.data.outside);
  if (roomOn) setRoomMode(false); if (underMode) setUnderMode(null);
  const converted = !(p.data && p.data.room && Array.isArray(p.data.room.rooms));
  S = normalize(p.data); ensureOutside(); syncJoints();
  base = pieces(S); sync.srv = new Set(pieces(normalize(JSON.parse(JSON.stringify(p.data)))).keys()); hist.length = 0; fut.length = 0;
  selId = null; selOpen = null; selPart = null; selOut = null; selRoom = null;
  underImg = p.under || null; loadUnderTex(underImg);
  $('selPanel').classList.add('hidden'); $('openPanel').classList.add('hidden'); $('partPanel').classList.add('hidden'); $('outPanel').classList.add('hidden');
  if (view === 'walk') setView('3d');
  clearTapes(); computeEdges(); fillRoom(); fillNewPart(); buildRoom(); rebuildAll(); refresh(); fit3d(); updUndo();
  renderPlans(); setSaveState('ok', '저장됨');
  if (AV) AV.setPlan(p.id);   // 이 도면을 보는 사람들과 함께 보기
  if (newOut || converted) flushSave();  // 옛 도면을 방 목록으로 바꿨으면 바로 저장 (전체)
}
function renderPlans() {
  const s = $('planSel'); s.innerHTML = '';
  for (const p of plan.list) s.add(new Option(p.name, p.id));
  s.value = plan.id;
  const p = plan.list.find(x => x.id === plan.id);
  $('planWho').textContent = p && p.updated_by ? `${p.updated_by} · ${String(p.updated_at).slice(5, 16).replace('-', '/')}` : '';
}
$('planSel').onchange = () => openPlan(+$('planSel').value);
let planMode = null;
function planForm(mode) {
  planMode = mode;
  $('planForm').classList.toggle('hidden', !mode);
  if (!mode) return;
  const p = plan.list.find(x => x.id === plan.id);
  $('planName').value = mode === 'rename' && p ? p.name : '';
  $('planOk').textContent = mode === 'rename' ? '이름 바꾸기' : '새 도면 만들기';
  $('planName').focus();
}
$('planNew').onclick = () => planForm(planMode === 'new' ? null : 'new');
$('planRen').onclick = () => planForm(planMode === 'rename' ? null : 'rename');
$('planCancel').onclick = () => planForm(null);
$('planForm').onsubmit = async e => {
  e.preventDefault();
  const name = $('planName').value.trim(); if (!name) { $('planName').focus(); return; }
  if (planMode === 'rename') {
    const r = await req(API, { action: 'rename', id: plan.id, name });
    if (r.status !== 200) { toast(msgOf(r.data)); return; }
    plan.list.find(x => x.id === plan.id).name = r.data.name; renderPlans();
  } else {
    await flushAll();
    const r = await req(API, { action: 'add', name, data: blankState() });
    if (r.status !== 200) { toast(msgOf(r.data)); return; }
    plan.list.unshift(r.data.plan); loadPlan({ ...r.data.plan, data: blankState() });
  }
  planForm(null);
};
$('planDel').onclick = async () => {
  const p = plan.list.find(x => x.id === plan.id); if (!p) return;
  if (plan.list.length < 2) { toast('도면이 하나뿐이라 지울 수 없어요'); return; }
  if (!confirm(`'${p.name}' 도면을 지울까요? 함께 쓰는 사람 모두에게서 지워지고 되돌릴 수 없어요.`)) return;
  const r = await req(API, { action: 'delete', id: p.id });
  if (r.status !== 200) { toast(msgOf(r.data)); return; }
  clearTimeout(plan.saveT); sync.dirty.clear(); plan.id = null;
  plan.list = plan.list.filter(x => x.id !== p.id); openPlan(plan.list[0].id);
};
// 다른 사람이 먼저 고쳤을 때: 그 사람 것을 불러오거나 내 것으로 덮어씀
$('cfLoad').onclick = () => { plan.conflict = false; sync.dirty.clear(); clearTimeout(plan.saveT); const id = plan.id; plan.id = null; openPlan(id); };
$('cfKeep').onclick = () => { flushSave(true); };
$('loginForm').onsubmit = async e => {
  e.preventDefault();
  const name = $('loginName').value.trim(), password = $('loginPw').value;
  if (!name || !password) { $('authMsg').textContent = '아이디와 비밀번호를 넣어 주세요.'; return; }
  const { status, data } = await req('/api/ledger/session', { action: 'login', name, password });
  if (status !== 200) { $('authMsg').textContent = msgOf(data); return; }
  $('loginPw').value = ''; $('authMsg').textContent = '';
  storeSet('ledger_user', data.user.name);
  if (plan.id) { $('auth').classList.add('hidden'); flushOps(); } else boot();
};

// ───────── 내보내기: 치수 있는 평면도 그림 · 지금 3D 화면 · 인쇄용 평면도 (도면 ⋯ 메뉴) ─────────
// 그림은 미리보기 창에 띄움: 브라우저는 '저장'으로 바로 받고, 앱(웹뷰)은 그림을 길게 눌러 저장
const planName = () => (plan.list.find(x => x.id === plan.id) || {}).name || '도면';
const fileStamp = () => { const d = new Date(), z = n => String(n).padStart(2, '0'); return `${d.getFullYear()}${z(d.getMonth() + 1)}${z(d.getDate())}`; };
function drawPlan(opt = {}) {
  const pr = !!opt.print, rooms = S.room.rooms;
  let x0 = Math.min(...rooms.map(q => q.x)), z0 = Math.min(...rooms.map(q => q.z)), x1 = Math.max(...rooms.map(q => q.x + q.w)), z1 = Math.max(...rooms.map(q => q.z + q.d));
  const W = x1 - x0, D = z1 - z0, k = clamp(2400 / Math.max(W, D), 0.8, 3);   // 1cm = k px
  const pad = 70 * Math.max(1, k / 1.5), head = 64;
  const cv = document.createElement('canvas'); cv.width = Math.round(W * k + pad * 2); cv.height = Math.round(D * k + pad * 2 + head);
  const g = cv.getContext('2d'), X = x => pad + (x - x0) * k, Z = z => head + pad + (z - z0) * k, fs = Math.max(11, Math.round(5.5 * k));
  g.fillStyle = '#fff'; g.fillRect(0, 0, cv.width, cv.height);
  g.fillStyle = '#111'; g.font = `700 ${fs * 1.6}px sans-serif`; g.textBaseline = 'middle';
  g.fillText(planName(), pad, head / 2 + 8);
  g.font = `${fs}px sans-serif`; g.fillStyle = '#666'; g.textAlign = 'right';
  g.fillText(`전체 ${mm(W)} × ${mm(D)} mm · ${new Date().toLocaleDateString('ko-KR')}`, cv.width - pad, head / 2 + 8); g.textAlign = 'left';
  // 방 바닥
  for (const q of rooms) { g.fillStyle = pr ? '#fafafa' : (RK[q.kind] || RK.room).c + '66'; g.fillRect(X(q.x), Z(q.z), q.w * k, q.d * k); }
  // 가구 (위에서 본 네모, 돌린 그대로)
  const flatFirst = live().slice().sort((a, b) => (isFlat(b) ? 1 : 0) - (isFlat(a) ? 1 : 0));
  for (const it of flatFirst) {
    const c = corners(it); g.beginPath(); c.forEach(([x, z], i) => (i ? g.lineTo(X(x), Z(z)) : g.moveTo(X(x), Z(z)))); g.closePath();
    g.fillStyle = pr ? (isFlat(it) ? '#f4f4f4' : '#e9e9e9') : it.color + (isFlat(it) ? '55' : 'bb'); g.fill();
    g.lineWidth = Math.max(1, k * 0.5); g.strokeStyle = pr ? '#444' : '#00000088'; if (isFlat(it)) g.setLineDash([4, 3]); g.stroke(); g.setLineDash([]);
  }
  // 칸막이 벽 · 바깥 벽 · 방 사이 벽 (트인 곳은 빼고)
  g.fillStyle = '#2b2b2b';
  for (const pt of S.parts) for (const r of partRects(pt)) g.fillRect(X(r.x0), Z(r.z0), (r.x1 - r.x0) * k, (r.z1 - r.z0) * k);
  g.lineCap = 'butt'; g.strokeStyle = '#2b2b2b';
  for (const e of EDGES) for (const [s0, s1, id] of e.segs) {
    if (id != null && S.room.open.includes(jKey(e.room.id, id))) continue;
    const off = id != null ? 0 : WALL_T / 2, ax = e.A[0] - e.n[0] * off, az = e.A[1] - e.n[1] * off, ex = id != null ? 0 : WALL_T;
    g.lineWidth = WALL_T * k; g.beginPath();
    if (e.horiz) { g.moveTo(X(ax + s0 - ex), Z(az)); g.lineTo(X(ax + s1 + ex), Z(az)); } else { g.moveTo(X(ax), Z(az + s0 - ex)); g.lineTo(X(ax), Z(az + s1 + ex)); }
    g.stroke();
  }
  // 문·창문: 벽을 비우고 색 선, 문은 열리는 반원
  for (const o of S.openings) {
    const wg = wallGeo(o.wall); if (!wg) continue;
    const e = wg.e, off = WALL_T / 2, sh = [-e.n[0] * off, -e.n[1] * off], a = wg.p(o.off), b = wg.p(o.off + o.w);
    const line = (w, col) => { g.lineWidth = w; g.strokeStyle = col; g.beginPath(); g.moveTo(X(a[0] + sh[0]), Z(a[1] + sh[1])); g.lineTo(X(b[0] + sh[0]), Z(b[1] + sh[1])); g.stroke(); };
    line(WALL_T * k + 2, '#fff');
    if (DOORISH.includes(o.type)) {
      const h = hingeAtEnd1(o) ? b : a, f = hingeAtEnd1(o) ? a : b, sgn = o.swing === 'out' ? -1 : 1, n = [e.n[0] * sgn, e.n[1] * sgn];
      const leaves = o.dd ? [[a, b, o.w / 2], [b, a, o.w / 2]] : [[h, f, o.w]];
      g.lineWidth = Math.max(1, k * 0.6); g.strokeStyle = pr ? '#333' : '#8a5a2b';
      for (const [hp, fp, r] of leaves) {
        const ang0 = Math.atan2(fp[1] - hp[1], fp[0] - hp[0]), ang1 = Math.atan2(n[1], n[0]);
        let d = ang1 - ang0; while (d > Math.PI) d -= 2 * Math.PI; while (d < -Math.PI) d += 2 * Math.PI;
        g.beginPath(); g.moveTo(X(hp[0]), Z(hp[1])); g.lineTo(X(hp[0] + n[0] * r), Z(hp[1] + n[1] * r)); g.stroke();
        g.setLineDash([5, 4]); g.beginPath(); g.arc(X(hp[0]), Z(hp[1]), r * k, ang0, ang0 + d, d < 0); g.stroke(); g.setLineDash([]);
      }
    } else line(Math.max(3, WALL_T * k * 0.45), pr ? '#777' : '#5aa9e6');
  }
  // 가구 이름 · 치수
  g.textAlign = 'center';
  for (const it of live()) {
    const e = ext(it), up = (it.y || 0) > 0 && it.yAuto, small = up || Math.min(e.hx, e.hz) * 2 * k < fs * 2.2;   // 위에 올린 것(TV 등)은 이름만 아래쪽에
    g.fillStyle = '#111'; g.font = `600 ${fs}px sans-serif`; g.fillText(it.name, X(it.x), Z(it.z) + (up ? fs * 1.8 : small ? 0 : -fs * 0.55), Math.max(up ? 80 : 30, e.hx * 2 * k - 4));
    if (!small) { g.font = `${fs * 0.82}px sans-serif`; g.fillStyle = '#444'; g.fillText(`${mm(it.w)}×${mm(it.d)}`, X(it.x), Z(it.z) + fs * 0.6, Math.max(30, e.hx * 2 * k - 4)); }
  }
  // 방 이름 · 안쪽 치수 (방 위쪽 가장자리)
  for (const q of rooms) {
    g.font = `700 ${fs * 1.05}px sans-serif`; g.fillStyle = pr ? '#000' : '#1d3b6a';
    g.fillText(q.name, X(q.x + q.w / 2), Z(q.z) + fs * 1.3, q.w * k - 8);
    g.font = `${fs * 0.85}px sans-serif`; g.fillStyle = pr ? '#333' : '#1d4ed8';
    g.fillText(`${mm(q.w)} × ${mm(q.d)}`, X(q.x + q.w / 2), Z(q.z) + fs * 2.45, q.w * k - 8);
  }
  // 바깥 치수선 (전체 가로 위, 세로 왼쪽) + 방마다 가로를 아래에 한 줄
  g.strokeStyle = pr ? '#000' : '#1d4ed8'; g.fillStyle = g.strokeStyle; g.lineWidth = 1.2; g.font = `600 ${fs}px sans-serif`;
  const dimH = (a, b, y, label) => { g.beginPath(); g.moveTo(X(a), y); g.lineTo(X(b), y); for (const v of [a, b]) { g.moveTo(X(v), y - 6); g.lineTo(X(v), y + 6); } g.stroke(); g.fillText(label, (X(a) + X(b)) / 2, y - fs * 0.7); };
  const dimV = (a, b, x, label) => { g.beginPath(); g.moveTo(x, Z(a)); g.lineTo(x, Z(b)); for (const v of [a, b]) { g.moveTo(x - 6, Z(v)); g.lineTo(x + 6, Z(v)); } g.stroke(); g.save(); g.translate(x - fs * 0.7, (Z(a) + Z(b)) / 2); g.rotate(-Math.PI / 2); g.fillText(label, 0, 0); g.restore(); };
  dimH(x0, x1, Z(z0) - pad * 0.55, `${mm(W)}`); dimV(z0, z1, X(x0) - pad * 0.55, `${mm(D)}`);
  const xs = [...new Set(rooms.flatMap(q => [q.x, q.x + q.w]))].sort((a, b) => a - b);
  if (xs.length > 2) for (let i = 0; i + 1 < xs.length; i++) if (xs[i + 1] - xs[i] > 20) dimH(xs[i], xs[i + 1], Z(z1) + pad * 0.5, mm(xs[i + 1] - xs[i]));
  // 축척 막대 1m
  g.textAlign = 'left'; g.lineWidth = 3; const sy = cv.height - pad * 0.25;
  g.beginPath(); g.moveTo(cv.width - pad - 100 * k, sy); g.lineTo(cv.width - pad, sy); g.stroke();
  g.font = `${fs * 0.85}px sans-serif`; g.fillText('1m', cv.width - pad - 100 * k, sy - fs * 0.8); g.fillText('단위 mm', pad, sy - fs * 0.3);
  return cv;
}
function shot3d() {
  if (view === 'walk' && AV) { /* 걸어 보기 그대로 */ }
  draw();   // 그린 바로 뒤에 읽어야 그림이 남아 있음
  const src = renderer.domElement, cv = document.createElement('canvas');
  cv.width = src.width; cv.height = src.height; cv.getContext('2d').drawImage(src, 0, 0);
  return cv;
}
const expEl = $('expView');
let expUrl = null, expCv = null, expFile = '';
// 앱(웹뷰)은 화면에서 만든 그림(blob)을 저장하지 못함: 서버에 잠깐 올리고 10분짜리 주소를 앱이 '다운로드' 폴더로 받음
const inApp = () => !!window.LedgerApp || /LedgerNotifyApp\//.test(navigator.userAgent);
function showExport(cv, file, title) {
  if (expUrl) URL.revokeObjectURL(expUrl);
  expCv = cv; expFile = file;
  cv.toBlob(b => {
    expUrl = URL.createObjectURL(b);
    $('expImg').src = expUrl; $('expTitle').textContent = title;
    const save = $('expSave'); save.href = expUrl; save.download = file; save.textContent = '저장';
    $('expTip').classList.add('hidden');
    expEl.classList.remove('hidden');
  }, 'image/png');
}
// 앱 버전 (주소창 꼬리 LedgerNotifyApp/1.56 → 1056). 1.55까지는 앱이 이 그림 주소를 받지 않아 저장이 안 됨
const appVer = () => { const m = /LedgerNotifyApp\/(\d+)\.(\d+)/.exec(navigator.userAgent); return m ? +m[1] * 1000 + +m[2] : 0; };
async function saveInApp() {
  const btn = $('expSave'); if (btn.dataset.busy) return;
  const tip = $('expTip');
  if (appVer() && appVer() < 1056) { tip.textContent = '앱을 새 버전(1.56)으로 업데이트하면 사진으로 저장할 수 있어요.'; tip.classList.remove('hidden'); return; }
  btn.dataset.busy = '1'; btn.textContent = '보내는 중…';
  let img = expCv.toDataURL('image/png');
  for (const q of [0.92, 0.8, 0.65]) if (img.length > 3.8e6) img = expCv.toDataURL('image/jpeg', q);   // 서버가 받는 한도(4MB) 안으로: 큰 3D 화면은 jpg로
  const r = await req(API, { action: 'export', img, name: expFile });
  delete btn.dataset.busy; btn.textContent = '저장';
  if (r.status !== 200) { tip.textContent = r.status ? msgOf(r.data) : '연결이 끊겼어요. 잠시 뒤 다시 해 주세요.'; tip.classList.remove('hidden'); return; }
  const abs = new URL(r.data.url, location.href).href, app = window.LedgerApp;
  if (app && typeof app.download === 'function') { app.download(abs); tip.textContent = '휴대폰 \'다운로드\' 폴더에 저장해요. 알림에서 확인할 수 있어요.'; }
  else { location.href = abs; tip.textContent = '앱을 새 버전(1.56)으로 바꾸면 바로 저장돼요. 지금은 브라우저로 받아요.'; }
  tip.classList.remove('hidden');
}
$('expSave').addEventListener('click', e => { if (inApp() && expCv) { e.preventDefault(); saveInApp(); } });
function printPlan() {
  const url = drawPlan({ print: true }).toDataURL('image/png');
  const box = $('printSheet'); box.innerHTML = '';
  const h = document.createElement('h1'); h.textContent = `${planName()} 평면도`;
  const img = document.createElement('img'); img.src = url; img.alt = '평면도';
  const p = document.createElement('p'); p.textContent = `치수 단위 mm · ${new Date().toLocaleString('ko-KR')} · 3D 인테리어`;
  box.append(h, img, p);
  img.onload = () => { document.documentElement.classList.add('printing'); setTimeout(() => { window.print(); document.documentElement.classList.remove('printing'); }, 50); };
}
$('expPlan').onclick = () => { commit(); showExport(drawPlan(), `${planName()}-평면도-${fileStamp()}.png`, '평면도 (치수 포함)'); };
$('exp3d').onclick = () => showExport(shot3d(), `${planName()}-3D-${fileStamp()}.png`, '지금 3D 화면');
$('expPrint').onclick = () => { commit(); printPlan(); };
$('expClose').onclick = () => expEl.classList.add('hidden');
expEl.addEventListener('click', e => { if (e.target === expEl) expEl.classList.add('hidden'); });

// ───────── 휴대폰: 설정 칸 탭 · 높이 3단 (접기 min · 반 half · 크게 full). 처음엔 접힘 ─────────
const side = $('side'), phoneMQ = matchMedia('(max-width: 760px)');
const SHEET = { half: 0.45, full: 0.8 }, SHEET_STEPS = ['min', 'half', 'full'];
// 처음 열 때는 늘 접어 둠 (탭 줄만): 3D 화면을 넓게. 탭을 누르거나 가구·문·벽을 고르면 반으로 올라옴
let sheet = 'min', sideTab = storeGet('interior_tab', 'items'), sheetBefore = null;
const sheetPx = k => k === 'min' ? $('sheetHead').offsetHeight : Math.round($('app').clientHeight * SHEET[k]);
function applySheet() {
  if (!phoneMQ.matches) { side.style.height = ''; side.classList.remove('collapsed'); return; }
  side.classList.toggle('collapsed', sheet === 'min');
  side.style.height = sheetPx(sheet) + 'px';
}
function setSheet(k) { sheet = k; applySheet(); }
function setSideTab(t) {
  if (t === 'plan' && !phoneMQ.matches) t = 'items';  // PC는 도면 탭 대신 맨 위 도면 줄
  if (side.dataset.tab === t) return;
  sideTab = t; side.dataset.tab = t; storeSet('interior_tab', t);
  if (AV) AV.onTab(t);
  document.querySelectorAll('#sheetTabs button').forEach(b => b.classList.toggle('on', b.dataset.t === t));
  $('sideBody').scrollTop = 0;
}
// 3D에서 가구·문·칸막이 벽을 고르면 그 탭으로, 고른 카드(탭 맨 위)가 보이게
function pickedTab(t) { setSideTab(t); if (phoneMQ.matches) { $('sideBody').scrollTop = 0; if (sheet === 'min' && view !== 'walk') setSheet('half'); } }
function showFieldTab(f) {
  const fd = f.closest('.fold'); if (fd) setFold(fd, true);
  const c = f.closest('[data-tab]'); if (!c) return;
  setSideTab(c.dataset.tab); if (phoneMQ.matches && sheet === 'min') setSheet('half');
}
// 걸어 보기 동안은 접어 두고, 끝나면 원래 높이로
function sheetWalk(on) {
  side.dataset.walk = on ? '1' : '';
  if (on) { if (sheetBefore == null) sheetBefore = sheet; setSheet('min'); }
  else if (sheetBefore != null) { const k = sheetBefore; sheetBefore = null; setSheet(k); }
}
document.querySelectorAll('#sheetTabs button').forEach(b => b.addEventListener('click', () => {
  if (sheetDragged) return;
  setSideTab(b.dataset.t); if (sheet === 'min') setSheet('half');
}));
// 손잡이 줄(탭 줄 포함)을 위아래로 끌면 높이가 따라오고, 놓으면 가까운 단으로. 손잡이만 누르면 접기 → 반 → 크게 → 접기
let sheetDrag = null, sheetDragged = false;
$('sheetHead').addEventListener('pointerdown', e => {
  if (!phoneMQ.matches) return;
  sheetDrag = { y: e.clientY, h: side.offsetHeight, grip: !!e.target.closest('#sheetGrip') }; sheetDragged = false;
});
addEventListener('pointermove', e => {
  if (!sheetDrag) return;
  const dy = sheetDrag.y - e.clientY;
  if (!sheetDragged && Math.abs(dy) < 6) return;
  sheetDragged = true; side.classList.add('dragging'); side.classList.remove('collapsed');
  side.style.height = clamp(sheetDrag.h + dy, $('sheetHead').offsetHeight, $('app').clientHeight * 0.9) + 'px';
});
addEventListener('pointerup', () => {
  if (!sheetDrag) return;
  const d = sheetDrag; sheetDrag = null; side.classList.remove('dragging');
  if (sheetDragged) {
    const h = side.offsetHeight;
    setSheet(SHEET_STEPS.reduce((a, k) => Math.abs(sheetPx(k) - h) < Math.abs(sheetPx(a) - h) ? k : a, 'min'));
    setTimeout(() => { sheetDragged = false; }, 0);   // 끌기 끝의 click은 탭을 바꾸지 않음
  } else if (d.grip) setSheet(SHEET_STEPS[(SHEET_STEPS.indexOf(sheet) + 1) % 3]);
});
addEventListener('pointercancel', () => { if (sheetDrag) { sheetDrag = null; sheetDragged = false; side.classList.remove('dragging'); applySheet(); } });
$('sheetGrip').addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); setSheet(SHEET_STEPS[(SHEET_STEPS.indexOf(sheet) + 1) % 3]); } });
phoneMQ.addEventListener('change', () => { applySheet(); if (!phoneMQ.matches && sideTab === 'plan') setSideTab('items'); });
addEventListener('resize', applySheet);
side.dataset.tab = '';
setSideTab(sideTab); applySheet();
// 탭 이름 옆 개수 (PC만 보임)
function updTabCounts() {
  const n = { tcRoom: S.room.rooms.length, tcItems: S.items.length, tcOpen: S.openings.length, tcParts: S.parts.length, tcOut: (S.outside || []).length };
  for (const k in n) $(k).textContent = n[k] || '';
}
// PC: 도면 줄의 ⋯ = 새 도면·이름 바꾸기·지우기·처음 예시로
$('planMore').onclick = () => { const on = $('planBar').classList.toggle('more'); $('planMore').setAttribute('aria-expanded', on); };
// PC: 넣기 칸(가구 넣기·평면도 그림)은 제목만, 눌러서 펼침 (펼침 상태는 기억)
function setFold(c, on) { c.classList.toggle('open', on); storeSet('interior_fold_' + c.id, on ? '1' : ''); }
document.querySelectorAll('.card.fold').forEach(c => {
  c.classList.toggle('open', !!storeGet('interior_fold_' + c.id, ''));
  c.querySelector('h3').addEventListener('click', e => { if (!phoneMQ.matches && e.target.tagName === 'H3') setFold(c, !c.classList.contains('open')); });
});
// PC: 설명 글은 'ⓘ 도움말'을 눌러야 보임 (휴대폰은 늘 보임)
document.querySelectorAll('p.help').forEach(h => {
  const b = document.createElement('button'); b.type = 'button'; b.className = 'help-tg'; b.textContent = 'ⓘ 도움말';
  b.onclick = () => { const on = h.classList.toggle('on'); b.textContent = on ? 'ⓘ 도움말 닫기' : 'ⓘ 도움말'; };
  h.before(b);
});

// ───────── 휴대폰: 손가락 사용법 (처음 한 번만, 이 기기에 기억 · 도면 탭에서 다시 보기) ─────────
const GUIDE_KEY = 'interior_gesture_seen';
function showGuide(on) { $('gesture').classList.toggle('hidden', !on); if (on) $('gOk').focus({ preventScroll: true }); }
$('gOk').onclick = () => { storeSet(GUIDE_KEY, '1'); showGuide(false); };
$('gesture').addEventListener('click', e => { if (e.target.id === 'gesture') $('gOk').click(); });
$('gAgain').onclick = () => showGuide(true);
if ((phoneMQ.matches || matchMedia('(pointer: coarse)').matches) && !storeGet(GUIDE_KEY, '')) setTimeout(() => showGuide(true), 600);

// ───────── YeYe홈 앱 (1.55부터 '인테리어' 탭) ─────────
// 위쪽 머리·바로가기는 앱 탭이 대신. 뒤로 버튼은 열린 것부터 닫고(메뉴·이름 칸·줄자·걸어 보기·고른 것), 닫을 게 없으면 앱이 홈 탭으로
if (window.LedgerApp) document.documentElement.classList.add('in-app');
// 3D 화면은 끌어서 돌리고 옮기므로 앱의 '아래로 끌어 새로고침'은 늘 끔 (nav.js의 appGesture를 덮어씀, nav.js가 먼저 실행됨)
window.appGesture = () => '';
window.ledgerBack = () => {
  if (!expEl.classList.contains('hidden')) { expEl.classList.add('hidden'); return true; }
  if (!$('gesture').classList.contains('hidden')) { $('gOk').click(); return true; }
  if (!ctxEl.classList.contains('hidden')) { hideCtx(); return true; }
  if (planMode) { planForm(null); return true; }
  if (tapeOn) { setTapeMode(false); return true; }
  if (underMode) { setUnderMode(null); return true; }
  if (roomOn) { setRoomMode(false); return true; }
  if (view === 'walk') { if (selId != null) select(null); else setView('3d'); return true; }
  if (selId != null || selOpen != null || selPart != null) { select(null); return true; }
  return false;
};
AV = initAvatars({ scene, SX: v => SX(v), SZ: v => SZ(v), view: () => view, spawn: spawnPoint, resolve: walkResolve, req, toast, el: $,
  // 함께 고치기: 다른 사람이 고친 조각 · 도면 전체 저장 · 다시 이었을 때 놓친 것 맞추기
  onEdit: applyRemote, onReload: m => { if (m.cid !== CID) resync(); },
  onHello: h => { openDoors.clear(); for (const k of h.doors || []) openDoors.add(k); setNearDoor(null); if (plan.id && h.rev !== plan.rev) resync(); },
  onDoor: m => setDoor(m.what, m.open, false) }); AV.onTab(sideTab);
computeEdges(); fillRoom(); fillNewPart(); setView('3d'); applyLook(); buildRoom(); rebuildAll(); refresh(); fit3d(); updUndo(); loop();
boot();
