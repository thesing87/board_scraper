// 3D 인테리어 (/interior/): 서버 interior.py (/api/ledger/interior, 가계부 로그인). three.js는 /vendor/three/ (importmap 없이 주소로)
// - 방(크기·ㄱ자·ㄷ자·바닥·벽 색) · 가구(치수 넣기, 끌어서 배치, 자석·격자) · 문·창문·베란다 입구 · 칸막이 벽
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
};

function exampleState() {
  return {
    room: { w: 400, d: 350, h: 240, floor: 'oak', wall: '#f3ede4', shape: 'rect', cut: { pos: 'fr', w: 150, d: 120, off: null } },
    parts: [],
    nextId: 13,
    openings: [
      { id: 9, type: 'door', wall: 'front', off: 110, w: 90, h: 210, sill: 0, hinge: 'left', swing: 'in' },
      { id: 10, type: 'window', wall: 'back', off: 190, w: 120, h: 110, sill: 110 },
      { id: 11, type: 'balcony', wall: 'right', off: 150, w: 180, h: 220, sill: 0 },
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
    room: { w: 400, d: 350, h: 240, floor: 'oak', wall: '#f3ede4', shape: 'rect', cut: { pos: 'fr', w: 150, d: 120, off: null } },
    parts: [], nextId: 2, items: [],
    openings: [{ id: 1, type: 'door', wall: 'front', off: 110, w: 90, h: 210, sill: 0, hinge: 'left', swing: 'in' }],
  };
}
function normalize(d) {
  if (!d || !d.room || !Array.isArray(d.items)) d = blankState();
  if (!Array.isArray(d.openings)) d.openings = [];
  if (!Array.isArray(d.parts)) d.parts = [];
  if (!d.room.shape) d.room.shape = 'rect';
  if (!d.room.cut) d.room.cut = { pos: 'fr', w: 150, d: 120, off: null };
  d.items = d.items.filter(i => TYPES[i.type]);
  return d;
}
// 처음 서버에서 도면을 받기 전까지는 예시 방을 그려 둠 (받으면 loadPlan으로 바꿈)
let S = exampleState();
let saveT = 0;
// ───────── 되돌리기 · 다시 하기 (바뀐 게 0.25초 멈추면 한 단계로 기록, 끄는 중엔 기다림) ─────────
const hist = [], fut = [];
let lastSnap = JSON.stringify(S);
function save() { clearTimeout(saveT); saveT = setTimeout(commit, 250); }
function commit() {
  clearTimeout(saveT);
  if (drag) { saveT = setTimeout(commit, 250); return; }
  const s = JSON.stringify(S); if (s === lastSnap) return;
  hist.push(lastSnap); if (hist.length > 200) hist.shift(); fut.length = 0;
  lastSnap = s; queueSave(); updUndo();
}
function updUndo() { const u = document.getElementById('undoBtn'), r = document.getElementById('redoBtn'); u.disabled = !hist.length; r.disabled = !fut.length; }
function undo() { if (drag) return; commit(); if (!hist.length) return; fut.push(lastSnap); restore(hist.pop()); }
function redo() { if (drag) return; commit(); if (!fut.length) return; hist.push(lastSnap); restore(fut.pop()); }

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
function overlap(a, b) {
  if (isFlat(a) || isFlat(b) || !vOverlap(a, b)) return false;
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
function cutRects() {
  const r = S.room, c = r.cut; if (!c || !r.shape || r.shape === 'rect') return [];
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
// 벽 목록: 가로 벽은 왼쪽 끝(A)→오른쪽 끝(B), 세로 벽은 뒤(A)→앞(B). n = 방 안쪽 방향
const WALL_BASE = { back: '뒷벽', front: '앞벽', left: '왼쪽 벽', right: '오른쪽 벽' };
let EDGES = [], EDGE = {};
function computeEdges() {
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
    arr.forEach((e, i) => { e.key = i ? t + (i + 1) : t; e.name = WALL_BASE[t] + (arr.length > 1 ? ` ${i + 1}` : ''); });
  }
  EDGES = list; EDGE = Object.fromEntries(list.map(e => [e.key, e]));
}
const along = (p, e) => (e.horiz ? p[0] - e.A[0] : p[1] - e.A[1]);
function segDist(p, e) { const a = clamp(along(p, e), 0, e.len); return Math.hypot(p[0] - (e.A[0] + (e.horiz ? a : 0)), p[1] - (e.A[1] + (e.horiz ? 0 : a))); }
// 방 모양이 바뀐 뒤: 문·창문은 원래 자리에서 가장 가까운 (같은 방향) 벽으로
function rebuildShape() {
  const old = S.openings.map(o => { const e = EDGE[o.wall]; if (!e) return null; const g = wallGeo(o.wall); return { p: g.p(o.off + o.w / 2), t: e.type }; });
  computeEdges();
  S.openings.forEach((o, i) => {
    const m = old[i];
    if (!m) { o.wall = EDGES[0].key; clampOpening(o); return; }
    let best = EDGES[0], bd = Infinity;
    for (const e of EDGES) { const d = segDist(m.p, e) + (e.type === m.t ? 0 : 1000); if (d < bd) { bd = d; best = e; } }
    o.wall = best.key; o.off = along(m.p, best) - o.w / 2; clampOpening(o);
  });
}
// 칸막이 벽이 차지하는 자리 (문 구멍은 비움)
function partRects(pt) {
  const rs = [], segs = pt.dw > 0 ? [[pt.a0, pt.a0 + pt.doff], [pt.a0 + pt.doff + pt.dw, pt.a0 + pt.len]] : [[pt.a0, pt.a0 + pt.len]];
  for (const [s, e] of segs) if (e - s > 0.5) rs.push(pt.axis === 'v' ? { x0: pt.at, x1: pt.at + pt.t, z0: s, z1: e } : { x0: s, x1: e, z0: pt.at, z1: pt.at + pt.t });
  return rs;
}
function clampPart(pt) {
  const v = pt.axis === 'v', span = v ? S.room.d : S.room.w, across = v ? S.room.w : S.room.d;
  pt.t = clamp(pt.t || 10, 5, 40); pt.len = clamp(pt.len, 20, span); pt.a0 = clamp(pt.a0, 0, span - pt.len); pt.at = clamp(pt.at, 0, across - pt.t);
  pt.dw = clamp(pt.dw || 0, 0, pt.len - 10); if (pt.dw > 0 && pt.dw < 30) pt.dw = Math.min(30, pt.len - 10);
  if (pt.doff == null || isNaN(pt.doff)) pt.doff = (pt.len - pt.dw) / 2;
  pt.doff = clamp(pt.doff, 0, pt.len - pt.dw); pt.dh = clamp(pt.dh || 210, 100, S.room.h);
  // 문짝: dk 'door'면 달림(없으면 빈 문 구멍), dside 1이면 at이 커지는 쪽(오른쪽·앞쪽 칸)으로 열림, dlo면 경첩이 벽 시작 끝 쪽
  if (pt.dside !== -1) pt.dside = 1; pt.dlo = pt.dlo !== false;
  if (pt.dk !== 'door') delete pt.dk;
}
// 칸막이 벽 좌표: a = 벽 길이 방향, c = 벽을 가로지르는 방향 (세로 벽이면 a=z, c=x)
const pXZ = (pt, a, c) => (pt.axis === 'v' ? [c, a] : [a, c]);
const pAC = (pt, p) => (pt.axis === 'v' ? [p[1], p[0]] : [p[0], p[1]]);
const pSpan = pt => (pt.axis === 'v' ? S.room.d : S.room.w);
const pLeaf = pt => pt.dw > 0 && pt.dk === 'door';
// 칸막이 문이 열리는 자리 (가구가 막으면 안 되는 자리)
function partZone(pt) {
  if (!pLeaf(pt)) return null;
  const a0 = pt.a0 + pt.doff, a1 = a0 + pt.dw, cs = pt.dside > 0 ? pt.at + pt.t : pt.at, c1 = cs + pt.dside * pt.dw;
  const [x0, z0] = pXZ(pt, a0, Math.min(cs, c1)), [x1, z1] = pXZ(pt, a1, Math.max(cs, c1));
  return { type: 'box', x: (x0 + x1) / 2, z: (z0 + z1) / 2, w: x1 - x0, d: z1 - z0, h: 9999, y: 0, rot: 0 };
}
// 열리는 방향 이름: 세로 벽은 왼쪽·오른쪽 칸, 가로 벽은 뒤쪽·앞쪽 칸
function partSwingName(pt) {
  const v = pt.axis === 'v';
  return `${pt.dside > 0 ? (v ? '오른쪽' : '앞쪽') : (v ? '왼쪽' : '뒤쪽')} 칸으로 · 경첩 ${pt.dlo ? (v ? '뒤쪽' : '왼쪽') : (v ? '앞쪽' : '오른쪽')}`;
}
const rectItem = r => ({ type: 'box', x: (r.x0 + r.x1) / 2, z: (r.z0 + r.z1) / 2, w: r.x1 - r.x0, d: r.z1 - r.z0, h: 9999, y: 0, rot: 0 });
const solids = () => [...cutRects(), ...S.parts.flatMap(partRects)];
const hitRect = (it, r) => sat(corners(it), corners(rectItem(r)));
const partHit = it => !isFlat(it) && S.parts.flatMap(partRects).some(r => hitRect(it, r));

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
  $('outCnt').textContent = `${S.outside.length}개`;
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
  window:  { name: '창문',       w: 120, h: 120, sill: 90 },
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
  if (o.type === 'window' || (o.type === 'door' && o.swing === 'out')) return null;
  const dep = o.type === 'door' ? o.w : 60, g = wallGeo(o.wall); if (!g) return null;
  const p0 = g.p(o.off), p1 = g.p(o.off + o.w), xs = [p0[0], p1[0], p0[0] + g.n[0] * dep, p1[0] + g.n[0] * dep], zs = [p0[1], p1[1], p0[1] + g.n[1] * dep, p1[1] + g.n[1] * dep];
  const x0 = Math.min(...xs), x1 = Math.max(...xs), z0 = Math.min(...zs), z1 = Math.max(...zs);
  return { type: 'box', x: (x0 + x1) / 2, z: (z0 + z1) / 2, w: x1 - x0, d: z1 - z0, h: 9999, y: 0, rot: 0 };
}
function clampOpening(o) {
  if (!EDGE[o.wall]) o.wall = EDGES[0].key;
  const L = wallLen(o.wall);
  o.w = clamp(o.w, 30, L); o.off = clamp(o.off, 0, L - o.w);
  o.sill = o.type === 'window' ? clamp(o.sill, 0, S.room.h - 30) : 0;
  o.h = clamp(o.h, 30, S.room.h - o.sill);
}
const glassM = new THREE.MeshStandardMaterial({ color: '#cfe8ff', transparent: true, opacity: 0.3, roughness: 0.03, metalness: 0.3, depthWrite: false, emissive: '#dff2ff', emissiveIntensity: 0.12 });
function buildOpening(g, p, t, ins) {
  const o = p.o, w = p.x1 - p.x0, h = p.tp - p.b, cx = (p.x0 + p.x1) / 2, fw = 0.045, fd = t + 0.02, on = o.id === selOpen;
  const metalFrame = o.type === 'balcony';
  const frameM = new THREE.MeshStandardMaterial({ color: metalFrame ? '#e3e7eb' : '#fbfaf7', roughness: metalFrame ? 0.35 : 0.6, metalness: metalFrame ? 0.5 : 0,
    emissive: on ? '#2563EB' : '#000000', emissiveIntensity: on ? 0.45 : 0 });
  const ob = (ww, hh, dd, mat, x, y, z, glass) => { const m = bx(g, ww, hh, dd, mat, x, y, z); m.userData.openId = o.id; m.castShadow = !glass; m.receiveShadow = !glass; return m; };
  ob(fw, h, fd, frameM, p.x0 + fw / 2, p.b + h / 2, 0);
  ob(fw, h, fd, frameM, p.x1 - fw / 2, p.b + h / 2, 0);
  ob(w, fw, fd, frameM, cx, p.tp - fw / 2, 0);
  if (o.type === 'door') {
    const e1 = hingeAtEnd1(o), lz = (o.swing === 'out' ? -ins : ins) * (t / 2 - 0.025);
    ob(w - 2 * fw - 0.008, h - fw - 0.01, 0.04, M('#d9c3a5', 0.6), cx, (h - fw) / 2, lz);
    const hx = e1 ? p.x0 + fw + 0.08 : p.x1 - fw - 0.08, metal = M('#b9bfc6', 0.3, 0.85);
    for (const s of [-1, 1]) ob(0.12, 0.02, 0.02, metal, hx + (e1 ? 0.04 : -0.04), 1.0, lz + s * 0.035);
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
let walls = [], gridG = null, roomLabels = [], zoneMats = {};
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
  disposeTree(roomG); roomG.clear(); walls = []; roomLabels = [];
  const W = S.room.w / 100, D = S.room.d / 100, H = S.room.h / 100, t = 0.12;
  computeEdges();
  const sx = SX, sz = SZ;
  const fgeo = new THREE.ShapeGeometry(new THREE.Shape(roomPoly().map(([x, z]) => new THREE.Vector2(sx(x), -sz(z)))));
  const ft = floorTex(S.room.floor); ft.tex.repeat.set(1 / ft.size, 1 / ft.size);
  ceilM = new THREE.Mesh(fgeo, new THREE.MeshStandardMaterial({ color: '#f7f4ee', roughness: 1, side: THREE.BackSide }));  // 천장: 걸어 보기에서만
  ceilM.rotation.x = -Math.PI / 2; ceilM.position.y = H; ceilM.visible = view === 'walk'; roomG.add(ceilM);
  const floor = new THREE.Mesh(fgeo, new THREE.MeshPhysicalMaterial({ map: ft.tex, roughness: ft.rough, clearcoat: 0.55, clearcoatRoughness: 0.28 }));
  floor.rotation.x = -Math.PI / 2; floor.receiveShadow = true; roomG.add(floor);
  grassTex.repeat.set(30, 30);
  const ground = new THREE.Mesh(new THREE.PlaneGeometry(80, 80), new THREE.MeshStandardMaterial({ map: grassTex, roughness: 1 }));
  ground.rotation.x = -Math.PI / 2; ground.position.y = -0.003; ground.receiveShadow = true; ground.userData.ground = true; roomG.add(ground);
  const wm = new THREE.MeshStandardMaterial({ color: S.room.wall, roughness: 0.95 });
  const cap = M('#5e554c', 0.9), bbM = M('#fbfaf6', 0.6);
  const defs = {};
  for (const e of EDGES) {  // 벽은 방 바깥쪽으로 두께 t. 볼록한 모서리는 가로 벽을 t만큼 늘려 메움
    const len = e.len / 100, d = { base: -len / 2, inner: len, n: [-e.n[0], -e.n[1]] };
    if (e.horiz) Object.assign(d, { x: sx((e.A[0] + e.B[0]) / 2), z: sz(e.A[1]) - e.n[1] * t / 2, ry: 0, ins: e.n[1], a0: -len / 2 - (e.cA ? t : 0), len: len + (e.cA ? t : 0) + (e.cB ? t : 0) });
    else Object.assign(d, { x: sx(e.A[0]) - e.n[0] * t / 2, z: sz((e.A[1] + e.B[1]) / 2), ry: -Math.PI / 2, ins: -e.n[0], a0: -len / 2, len });
    defs[e.key] = d;
  }
  for (const [k, d] of Object.entries(defs)) {
    const g = new THREE.Group(); g.position.set(d.x, 0, d.z); g.rotation.y = d.ry;
    const e = EDGE[k], onBox = e.horiz ? (e.A[1] < 0.5 || e.A[1] > S.room.d - 0.5) : (e.A[0] < 0.5 || e.A[0] > S.room.w - 0.5);
    g.userData = { n: d.n, cur: wallCur[k] ?? 1, key: k, inner: !onBox }; g.scale.y = wallCur[k] ?? 1;
    const ops = S.openings.filter(o => o.wall === k).map(o => ({ o, x0: d.base + o.off / 100, x1: d.base + (o.off + o.w) / 100, b: o.sill / 100, tp: Math.min(H, (o.sill + o.h) / 100) })).sort((p, q) => p.x0 - q.x0);
    const piece = (x0, x1, y0, y1, lintel) => {
      if (x1 - x0 < 0.001 || y1 - y0 < 0.001) return;
      const top = y1 >= H - 1e-6 ? cap : wm;
      const m = new THREE.Mesh(new THREE.BoxGeometry(x1 - x0, y1 - y0, t), [wm, wm, top, wm, wm, wm]);
      m.position.set((x0 + x1) / 2, (y0 + y1) / 2, 0); m.castShadow = m.receiveShadow = true;
      if (lintel) m.userData.lintel = true;
      g.add(m);
    };
    let cur = d.a0;
    for (const p of ops) {
      piece(cur, Math.max(cur, p.x0), 0, H);
      piece(p.x0, p.x1, p.tp, H, true); piece(p.x0, p.x1, 0, p.b);
      cur = Math.max(cur, p.x1); buildOpening(g, p, t, d.ins);
    }
    piece(cur, d.a0 + d.len, 0, H);
    // 걸레받이: 문·베란다 입구 자리는 비움
    let bcur = d.base;
    const gaps = ops.filter(p => p.o.type !== 'window').map(p => [p.x0, p.x1]);
    gaps.push([d.base + d.inner, d.base + d.inner]);
    for (const [g0, g1] of gaps) {
      if (g0 - bcur > 0.001) { const m = bx(g, g0 - bcur, 0.08, 0.016, bbM, (bcur + g0) / 2, 0.04, d.ins * (t / 2 + 0.008)); m.receiveShadow = true; }
      bcur = Math.max(bcur, g1);
    }
    walls.push(g); roomG.add(g);
  }
  // 칸막이 벽 (문 구멍엔 문틀만)
  for (const pt of S.parts) {
    const g = new THREE.Group(), T = pt.t / 100, len = pt.len / 100, mid = pt.a0 + pt.len / 2, key = 'p' + pt.id;
    const pm = pt.id === selPart ? new THREE.MeshStandardMaterial({ color: S.room.wall, roughness: 0.95, emissive: '#2563EB', emissiveIntensity: 0.3 }) : wm;
    if (pt.axis === 'h') g.position.set(sx(mid), 0, sz(pt.at + pt.t / 2));
    else { g.position.set(sx(pt.at + pt.t / 2), 0, sz(mid)); g.rotation.y = -Math.PI / 2; }
    g.userData = { n: [0, 0], cur: wallCur[key] ?? 1, key, inner: true, part: true }; g.scale.y = g.userData.cur;
    const piece = (x0, x1, y0, y1, lintel) => {
      if (x1 - x0 < 0.001 || y1 - y0 < 0.001) return;
      const m = new THREE.Mesh(new THREE.BoxGeometry(x1 - x0, y1 - y0, T), [pm, pm, y1 >= H - 1e-6 ? cap : pm, pm, pm, pm]);
      m.position.set((x0 + x1) / 2, (y0 + y1) / 2, 0); m.castShadow = m.receiveShadow = true; if (lintel) m.userData.lintel = true; g.add(m);
    };
    const b0 = -len / 2;
    if (pt.dw > 0) {
      const d0 = b0 + pt.doff / 100, d1 = d0 + pt.dw / 100, dh = Math.min(H, pt.dh / 100);
      piece(b0, d0, 0, H); piece(d0, d1, dh, H, true); piece(d1, -b0, 0, H);
      buildOpening(g, { o: { id: -1, type: 'arch' }, x0: d0, x1: d1, b: 0, tp: dh }, T, 1);
      if (pLeaf(pt)) {  // 문짝: 닫힌 채 열리는 쪽 면에 붙여 그림 (세로 벽은 돌려 놓아 그룹의 +z가 방의 -x)
        const fw = 0.045, w = d1 - d0, lz = (pt.axis === 'h' ? 1 : -1) * pt.dside * (T / 2 - 0.025), metal = M('#b9bfc6', 0.3, 0.85);
        bx(g, w - 2 * fw - 0.008, dh - fw - 0.01, 0.04, M('#d9c3a5', 0.6), (d0 + d1) / 2, (dh - fw) / 2, lz).castShadow = true;
        const hx = pt.dlo ? d1 - fw - 0.12 : d0 + fw + 0.12;
        for (const s of [-1, 1]) bx(g, 0.12, 0.02, 0.02, metal, hx, 1.0, lz + s * 0.035);
      }
    } else piece(b0, -b0, 0, H);
    g.traverse(m => { if (m.isMesh) { delete m.userData.openId; m.userData.partId = pt.id; } });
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
    if (o.type === 'door') {
      const e1 = hingeAtEnd1(o), hp = wg.p(e1 ? o.off + o.w : o.off), lp = wg.p(e1 ? o.off : o.off + o.w);
      const u = [(lp[0] - hp[0]) / o.w, (lp[1] - hp[1]) / o.w], r = o.w, arc = [];
      for (let i = 0; i <= 24; i++) { const a = i / 24 * Math.PI / 2; arc.push([hp[0] + r * (Math.cos(a) * u[0] + Math.sin(a) * n[0]), hp[1] + r * (Math.cos(a) * u[1] + Math.sin(a) * n[1])]); }
      fillPts = []; for (let i = 0; i < 24; i++) fillPts.push(hp, arc[i], arc[i + 1]);
      linePts = []; for (let i = 0; i < 24; i++) linePts.push(arc[i], arc[i + 1]);
      linePts.push(hp, arc[24]);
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
    const ha = pt.a0 + pt.doff + (pt.dlo ? 0 : pt.dw), dir = pt.dlo ? 1 : -1, cs = pt.dside > 0 ? pt.at + pt.t : pt.at, r = pt.dw;
    const hp = pXZ(pt, ha, cs), arc = [];
    for (let i = 0; i <= 24; i++) { const a = i / 24 * Math.PI / 2; arc.push(pXZ(pt, ha + dir * r * Math.cos(a), cs + pt.dside * r * Math.sin(a))); }
    const fillPts = [], linePts = [];
    for (let i = 0; i < 24; i++) { fillPts.push(hp, arc[i], arc[i + 1]); linePts.push(arc[i], arc[i + 1]); }
    linePts.push(hp, arc[24]);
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
    for (let x = 0; x <= W + 1e-6; x += step) for (const [a, b] of segs(0, D, cuts.filter(c => x > c[0] + 1e-6 && x < c[1] - 1e-6).map(c => [c[2], c[3]]))) pts.push(x - W / 2, 0, a - D / 2, x - W / 2, 0, b - D / 2);
    for (let z = 0; z <= D + 1e-6; z += step) for (const [a, b] of segs(0, W, cuts.filter(c => z > c[2] + 1e-6 && z < c[3] - 1e-6).map(c => [c[0], c[1]]))) pts.push(a - W / 2, 0, z - D / 2, b - W / 2, 0, z - D / 2);
    const geo = new THREE.BufferGeometry(); geo.setAttribute('position', new THREE.Float32BufferAttribute(pts, 3));
    const l = new THREE.LineSegments(geo, new THREE.LineBasicMaterial({ color: '#1f2a44', transparent: true, opacity: op, depthWrite: false }));
    l.position.y = 0.003; gridG.add(l);
  }
  roomG.add(gridG);
  // 방 치수 글씨
  const lb = (text, x, z) => { const e = document.createElement('div'); e.className = 'roomlb'; e.textContent = text; const o = new CSS2DObject(e); o.position.set(x, 0, z); roomG.add(o); roomLabels.push(o); };
  lb(`가로 ${S.room.w} cm`, 0, -D / 2 - t - 0.22);
  lb(`세로 ${S.room.d} cm`, -W / 2 - t - 0.45, 0);
  // 그림자 범위
  const R = Math.max(W, D) / 2 + 1;
  buildOutside();
  // 기본 그래픽은 해가 뒤쪽 창으로 들어오게 (방 안에 햇살 무늬)
  sun.position.set(-R * 0.55, R * 2.0 + 2.5, -R * 1.25);
  sun.target.position.set(0, 0, 0);
  Object.assign(sun.shadow.camera, { left: -R * 2.4, right: R * 2.4, top: R * 2.4, bottom: -R * 2.4, near: 0.5, far: R * 8 + 14 });
  sun.shadow.camera.updateProjectionMatrix();
  fitTop(); fillWallOpts();
}

// ───────── 가구 메시 ─────────
const meshes = new Map();
function toScene(it) { return [(it.x - S.room.w / 2) / 100, (it.y || 0) / 100, (it.z - S.room.d / 2) / 100]; }
function buildItem(it) {
  const old = meshes.get(it.id);
  if (old) { disposeTree(old); itemsG.remove(old); }
  const g = new THREE.Group(), w = it.w / 100, d = it.d / 100, h = Math.max(it.h, 0.5) / 100;
  B[it.type](g, w, d, h, new THREE.Color(it.color), it.id);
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
  const inp = document.createElement('input'); inp.type = 'number'; inp.step = 'any'; inp.value = parseFloat(e.textContent) || 0;
  e.textContent = ''; e.appendChild(inp); dimEditing = e; inp.focus(); inp.select();
  let done = false;
  const finish = ok => {
    if (done) return; done = true; dimEditing = null;
    const v = parseFloat(inp.value);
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
  dimText(i, fmt(gap) + ' cm'); l.element.classList.toggle('near', !!near); l.visible = true;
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
  if (!moveLb.visible || curKey() == null || view === 'walk') return false;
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
      bad.add(a.id); why[a.id] = why[a.id] || (o.type === 'door' ? '문 열리는 자리를 막음' : '베란다 드나드는 자리를 막음');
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
  updateDims(); updateGizmo(); renderList(why); renderPartList(); save();
}

// ───────── 끌어서 옮기기 · 돌리기 ─────────
const ray = new THREE.Raycaster(), ndc = new THREE.Vector2(), floorPlane = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0), hitV = new THREE.Vector3();
let drag = null, riders = [], downAt = null;
const el = renderer.domElement;
ray.params.Line.threshold = 0.02;
function setNdc(e) { const r = el.getBoundingClientRect(); ndc.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1); ray.setFromCamera(ndc, cam()); }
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
  const k = it ? 'i' + it.id : op ? 'o' + op.id : pp ? 'p' + pp.id : pickOut() ? 't' : null;
  // 고른 막힌 칸막이 벽 위: 누르면 문이 생길 자리를 미리 보여 줌
  const ph = pp && pp.id === selPart && !pp.dw ? pickPartHit() : null;
  if (ph && ph.pt === pp) {
    const a = clamp(ph.a, pp.a0 + 45, pp.a0 + pp.len - 45), [x, z] = pXZ(pp, a, pp.at + pp.t / 2);
    ghost.position.set(SX(x), Math.min(1.2, S.room.h / 200), SZ(z)); ghost.visible = true;
  } else ghost.visible = false;
  el.style.cursor = g ? 'grab' : ph ? 'copy' : k ? 'pointer' : '';
}
function pickGizmo() { return gizmo.visible && ray.intersectObjects(gzParts, false).length > 0; }
function hoverGizmo(on) { gzMat.opacity = on ? 1 : 0.75; knobEl.classList.toggle('on', on); }

// 화면을 누르고 있는 동안은 이름표를 흐리게: 손가락·마우스 아래 뒤 사물이 보이게
el.addEventListener('pointerdown', () => tagEl.classList.add('faded'), true);
for (const ev of ['pointerup', 'pointercancel']) el.addEventListener(ev, () => tagEl.classList.remove('faded'));
el.addEventListener('pointerdown', e => {
  if (drag || (e.pointerType === 'mouse' && e.button !== 0)) return;
  setNdc(e);
  downAt = [e.clientX, e.clientY];
  if (view === 'walk') { drag = { mode: 'look', id: e.pointerId, x: e.clientX, y: e.clientY }; el.setPointerCapture(e.pointerId); el.style.cursor = 'grabbing'; return; }
  if (tapeOn) return;
  if (drawOn) { startDraw(e); return; }
  const hk = pickHandle(e);
  if (hk) { startHandle(e, hk); return; }
  if (pickMoveBtn(e)) { startMove(e); return; }
  if (pickGizmo()) {
    const it = sel(), p = floorHit(); if (!p) return;
    ctl().enabled = false; riders = ridersOf(it);
    drag = { mode: 'rot', it, id: e.pointerId, a0: Math.atan2(p[0] - it.x, p[1] - it.z), r0: it.rot };
    el.setPointerCapture(e.pointerId); el.style.cursor = 'grabbing'; hoverGizmo(true);
    return;
  }
  // 그 밖에는 아무것도 하지 않음: 화면 돌리기·이동이 되고, 손을 떼면(누르기) 고름 (endDrag)
});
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
  if (on) { if (tapeOn) setTapeMode(false); if (view === 'walk') setView('3d'); select(null); toast('바닥에서 끌어 칸막이 벽을 그려요 · Esc 그만'); }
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
  if (!ok) { S.parts = S.parts.filter(q => q !== pt); selPart = null; buildRoom(); refresh(); toast('40cm보다 길게 끌어야 벽이 생겨요'); return; }
  setDraw(false); selectPart(pt.id); toast('벽을 세웠어요 · 벽을 한 번 더 누르면 그 자리에 문');
}
function moveTo(rx, rz) {
  drag.last = [rx, rz];
  place(drag.it, rx, rz);
  for (const [o, x, z] of drag.rs) { o.x = x + drag.it.x - drag.sx; o.z = z + drag.it.z - drag.sz; syncItem(o); }
  syncItem(drag.it); refresh(); fillSel(true);
}
let lastMove = null;
el.addEventListener('pointermove', e => {
  setNdc(e); lastMove = e;
  if (!drag) {
    if (view === 'walk') { el.style.cursor = 'grab'; return; }
    if (drawOn) { el.style.cursor = 'crosshair'; ghost.visible = false; return; }
    if (tapeOn) {
      el.style.cursor = 'crosshair';
      if (tapeCur) { const p = floorHit(); if (p) setTape(tapeCur, tapeCur.a, tapeSnap(p, e.shiftKey, tapeCur.a)); }
      return;
    }
    updateHover(); return;
  }
  if (e.pointerId !== drag.id) return;
  if (drag.mode === 'look') {
    walk.yaw -= (e.clientX - drag.x) * 0.0045; walk.pitch = clamp(walk.pitch - (e.clientY - drag.y) * 0.0045, -1.2, 1.2);
    drag.x = e.clientX; drag.y = e.clientY; return;
  }
  const p = floorHit(); if (!p) return;
  if (drag.mode === 'ph') { moveHandle(p); return; }
  if (drag.mode === 'draw') { moveDraw(p); return; }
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
});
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
  if (lpFired) { lpFired = false; downAt = null; return; }  // 길게 눌러 메뉴를 연 손가락을 뗀 것
  if (drag && e.pointerId === drag.id) {
    if (drag.mode === 'look') { drag = null; downAt = null; el.style.cursor = 'grab'; return; }
    if (drag.mode === 'draw') { endDraw(); downAt = null; return; }
    if (drag.mode === 'ph') { Object.values(PH).forEach(o => o.element.classList.remove('on')); ptbSig = ''; }
    if (drag.mode === 'rot') { clampWith(drag.it, riders); syncItem(drag.it); }
    drag = null; riders = []; ctl().enabled = true; el.style.cursor = 'grab'; moveEl.classList.remove('on'); refresh(); fillSel();
  } else if (downAt && !drag && Math.hypot(e.clientX - downAt[0], e.clientY - downAt[1]) < 5) {
    setNdc(e);
    if (tapeOn) tapeClick(e);
    else if (!pickGizmo()) {
      const it = pickItem(), op = !it && pickOpening(), pp = !it && !op && pickPart();
      if (it) { if (it.id !== selId) select(it.id); }
      else if (op) { if (op.id !== selOpen) selectOpen(op.id); }
      else if (pp) {
        if (pp.id !== selPart) selectPart(pp.id);
        else if (!pp.dw) { const h = pickPartHit(); addPartDoorAt(pp, h && h.pt === pp ? h.a : null); }  // 고른 막힌 벽을 한 번 더 누르면 그 자리에 문
      }
      else { const tr = pickOut(); if (tr) { if (tr.id !== selOut) selectOut(tr.id); } else select(null); }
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
ctl3.mouseButtons = { LEFT: THREE.MOUSE.ROTATE, MIDDLE: THREE.MOUSE.DOLLY, RIGHT: THREE.MOUSE.PAN };
const ctlT = new OrbitControls(ortho, el);
ctlT.enableRotate = false; ctlT.screenSpacePanning = true; ctlT.minZoom = 0.4; ctlT.maxZoom = 8;
ctlT.mouseButtons = { LEFT: THREE.MOUSE.PAN, MIDDLE: THREE.MOUSE.DOLLY, RIGHT: THREE.MOUSE.PAN };
ctlT.touches = { ONE: THREE.TOUCH.PAN, TWO: THREE.TOUCH.DOLLY_PAN };
ctlT.enabled = false;
let view = '3d';
const noCtl = { enabled: false, update() {} };
const cam = () => (view === 'top' ? ortho : persp), ctl = () => (view === '3d' ? ctl3 : view === 'top' ? ctlT : noCtl);
function fit3d() {
  const R = Math.max(S.room.w, S.room.d) / 100 * Math.max(1, 1.2 / aspect);
  persp.position.set(R * 0.7, R * 1.2 + 1.6, R * 1.45); ctl3.target.set(0, 0.2, 0); ctl3.update();
}
let aspect = 1;
function fitTop() {
  const W = S.room.w / 100 + 1.3, D = S.room.d / 100 + 1.3, hh = Math.max(D, W / aspect) / 2 * 1.08;
  Object.assign(ortho, { left: -hh * aspect, right: hh * aspect, top: hh, bottom: -hh });
  ortho.updateProjectionMatrix();
}
function setView(v) {
  if (view === 'walk' && v !== 'walk') leaveWalk();
  const enter = v === 'walk' && view !== 'walk';
  view = v; ctl3.enabled = v === '3d'; ctlT.enabled = v === 'top';
  if (enter) { if (tapeOn) setTapeMode(false); select(null); enterWalk(); }
  if ((v === 'walk') !== (side.dataset.walk === '1')) sheetWalk(v === 'walk');
  applyLook();
  document.querySelectorAll('[data-view]').forEach(b => b.classList.toggle('on', b.dataset.view === v));
  $('walkPad').classList.toggle('hidden', v !== 'walk');
  setHint(); if (selPart != null) updateDims();
}
document.querySelectorAll('[data-view]').forEach(b => b.onclick = () => setView(b.dataset.view));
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
  ctl().update();
  if (view === 'walk') walkStep(dt);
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
  roomLabels.forEach(o => (o.visible = view === 'top'));
  draw(); labelR.render(scene, cam());
}

// ───────── 왼쪽 판 ─────────
const $ = id => document.getElementById(id);
const aType = $('aType');
for (const [k, t] of Object.entries(TYPES)) aType.add(new Option(t.name, k));
function fillAdd() { const t = TYPES[aType.value]; $('aW').value = t.w; $('aD').value = t.d; $('aH').value = t.h; $('aC').value = t.color; $('aH').disabled = !!t.flat; }
aType.onchange = fillAdd; fillAdd();
const num = (id, min = 1) => Math.max(min, parseFloat($(id).value) || min);
$('aAdd').onclick = () => {
  const t = TYPES[aType.value];
  const it = { id: S.nextId++, type: aType.value, name: $('aName').value.trim() || t.name, w: num('aW'), d: num('aD'), h: t.flat ? 1 : num('aH'), color: $('aC').value, x: 0, z: 0, y: 0, rot: 0 };
  S.items.push(it); findFree(it); buildItem(it); $('aName').value = '';
  select(it.id);
};

function select(id) {
  if (id != null) pickedTab('items');
  const had = selOpen != null || selPart != null, hadT = selOut != null; selId = id; selOpen = null; selPart = null; selOut = null;
  if (had) buildRoom(); else if (hadT) buildOutside();
  $('selPanel').classList.toggle('hidden', !sel()); $('openPanel').classList.add('hidden'); $('partPanel').classList.add('hidden'); $('outPanel').classList.add('hidden'); fillSel(); refresh();
}
function selectOpen(id) { selId = null; selOpen = id; selPart = null; selOut = null; if (id != null) pickedTab('open'); $('outPanel').classList.add('hidden'); $('selPanel').classList.add('hidden'); $('partPanel').classList.add('hidden'); $('openPanel').classList.toggle('hidden', !selO()); buildRoom(); fillOpen(); refresh(); }
function fillSel(posOnly) {
  const it = sel(); if (!it) return;
  const set = (id, v) => { if (document.activeElement !== $(id)) $(id).value = v; };
  const b = box(it);
  set('sX', fmt(b.x0)); set('sZ', fmt(b.z0)); set('sY', fmt(it.y || 0)); set('sR', fmt(it.rot));
  if (posOnly) return;
  set('sName', it.name); set('sW', fmt(it.w)); set('sD', fmt(it.d)); set('sH', fmt(it.h)); set('sC', it.color);
  $('sH').disabled = isFlat(it);
}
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
    li.innerHTML = `<span class="dot" style="background:${it.color}"></span><span class="nm"></span><span class="dm">${fmt(it.w)}×${fmt(it.d)}×${fmt(it.h)}</span>`;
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
function fillNew() { const t = OPEN[nType.value]; $('nW').value = t.w; $('nH').value = t.h; $('nS').value = t.sill; $('nS').disabled = nType.value !== 'window'; }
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
  const o = { id: S.nextId++, type, wall, w: Math.min(num('nW', 30), L), h: num('nH', 30), sill: type === 'window' ? Math.max(0, parseFloat($('nS').value) || 0) : 0, off: 0, hinge: 'left', swing: 'in' };
  let best = (L - o.w) / 2;  // 빈 자리: 벽 가운데부터 바깥쪽으로 찾기
  search: for (let d = 0; d <= L; d += 10) for (const off of [(L - o.w) / 2 - d, (L - o.w) / 2 + d]) {
    if (off < 0 || off > L - o.w) continue;
    if (!S.openings.some(q => q.wall === wall && q.off < off + o.w && off < q.off + q.w)) { best = off; break search; }
  }
  o.off = Math.round(best); clampOpening(o); S.openings.push(o); selectOpen(o.id);
};
function fillOpen(posOnly) {
  const o = selO(); if (!o) return;
  const set = (id, v) => { if (document.activeElement !== $(id)) $(id).value = v; };
  set('oWall', o.wall); set('oX', fmt(o.off));
  const e = EDGE[o.wall]; $('oXl').textContent = e.horiz ? (e.A[0] < 0.5 ? '왼쪽 벽에서' : '벽 왼쪽 끝에서') : (e.A[1] < 0.5 ? '뒷벽에서' : '벽 뒤쪽 끝에서');
  if (posOnly) return;
  $('oTitle').textContent = '선택한 ' + OPEN[o.type].name;
  set('oW', fmt(o.w)); set('oH', fmt(o.h)); set('oS', fmt(o.sill)); $('oS').disabled = o.type !== 'window';
  $('oSwingRow').classList.toggle('hidden', o.type !== 'door'); set('oSwing', `${o.swing}-${o.hinge}`);
}
function editOpen(fn) { const o = selO(); if (!o) return; fn(o); clampOpening(o); buildRoom(); fillOpen(); refresh(); }
$('oWall').onchange = () => editOpen(o => (o.wall = $('oWall').value));
$('oX').onchange = () => editOpen(o => (o.off = parseFloat($('oX').value) || 0));
$('oW').onchange = () => editOpen(o => (o.w = num('oW', 30)));
$('oH').onchange = () => editOpen(o => (o.h = num('oH', 30)));
$('oS').onchange = () => editOpen(o => (o.sill = Math.max(0, parseFloat($('oS').value) || 0)));
$('oSwing').onchange = () => editOpen(o => ([o.swing, o.hinge] = $('oSwing').value.split('-')));
function delOpen() { const o = selO(); if (!o) return; S.openings = S.openings.filter(q => q !== o); selOpen = null; $('openPanel').classList.add('hidden'); buildRoom(); refresh(); }
$('oDel').onclick = delOpen;
const OPEN_COLOR = { door: '#d9c3a5', window: '#9cc9f0', balcony: '#aab3bd' };
function renderOpenList(why) {
  const ul = $('olist'); ul.innerHTML = '';
  for (const o of S.openings) {
    const li = document.createElement('li'); if (o.id === selOpen) li.className = 'on';
    li.innerHTML = `<span class="dot" style="background:${OPEN_COLOR[o.type]}"></span><span class="nm">${OPEN[o.type].name}</span><span class="dm">${EDGE[o.wall] ? EDGE[o.wall].name : ''} · ${fmt(o.w)}×${fmt(o.h)}</span>`;
    if (badOpen.has(o.id)) { const s = document.createElement('span'); s.className = 'bad'; s.textContent = '!'; s.title = why[o.id]; li.appendChild(s); }
    li.onclick = () => selectOpen(o.id);
    ul.appendChild(li);
  }
}

function fillRoom() {
  $('rW').value = S.room.w; $('rD').value = S.room.d; $('rH').value = S.room.h; $('rFloor').value = S.room.floor; $('rWall').value = S.room.wall;
  const c = S.room.cut; $('rShape').value = S.room.shape || 'rect'; fillCutUI(c.pos);
  $('rCw').value = c.w; $('rCd').value = c.d; $('rCo').value = c.off ?? '';
}
function applyRoom() {
  const off = $('rCo').value.trim();
  S.room = { ...S.room, w: clamp(num('rW', 100), 100, 2000), d: clamp(num('rD', 100), 100, 2000), h: clamp(num('rH', 180), 180, 500), floor: $('rFloor').value, wall: $('rWall').value,
    shape: $('rShape').value, cut: { pos: $('rCut').value || S.room.cut.pos, w: num('rCw', 30), d: num('rCd', 30), off: off === '' ? null : parseFloat(off) } };
  rebuildShape(); S.parts.forEach(clampPart);
  S.items.forEach(it => { clampInside(it); syncItem(it); });
  clearTapes(); buildRoom(); S.items.forEach(syncItem); fillRoom(); fillNewPart(); fit3d(); refresh();
}
$('rApply').onclick = applyRoom;
$('rShape').onchange = () => { fillCutUI(); applyRoom(); };
$('rCut').onchange = $('rCw').onchange = $('rCd').onchange = $('rCo').onchange = applyRoom;
$('rFloor').onchange = $('rWall').oninput = () => { S.room.floor = $('rFloor').value; S.room.wall = $('rWall').value; buildRoom(); refresh(); };
$('grid').onchange = () => (gridStep = +$('grid').value);
$('magnet').onchange = () => (magnet = $('magnet').checked);
$('resetBtn').onclick = () => { S = exampleState(); selId = null; selOpen = null; selPart = null; selOut = null; $('outPanel').classList.add('hidden'); $('selPanel').classList.add('hidden'); $('openPanel').classList.add('hidden'); $('partPanel').classList.add('hidden'); clearTapes(); fillRoom(); fillNewPart(); buildRoom(); rebuildAll(); fit3d(); refresh(); };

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
  if (view === 'walk') {
    if (e.key === 'Escape') { setView('3d'); return; }
    walk.keys.add(e.key.toLowerCase());
    if (/^Arrow| /.test(e.key)) e.preventDefault();
    return;
  }
  if (drawOn && e.key === 'Escape') { setDraw(false); return; }
  if (tapeOn && e.key === 'Escape') { if (tapeCur) { dropTape(tapeCur); tapeCur = null; } else setTapeMode(false); return; }
  if (selT()) {
    const st = e.shiftKey ? 1 : 10, mv = { ArrowLeft: [-st, 0], ArrowRight: [st, 0], ArrowUp: [0, -st], ArrowDown: [0, st] }[e.key];
    if (mv) { e.preventDefault(); editOut(o => { o.x += mv[0]; o.z += mv[1]; }); }
    else if (e.key === 'Delete' || e.key === 'Backspace') { e.preventDefault(); delOut(); }
    else if (e.key === 'Escape') select(null);
    return;
  }
  if (selP()) {
    const st = e.shiftKey ? 1 : (gridStep || 1), mv = { ArrowLeft: [-st, 0], ArrowRight: [st, 0], ArrowUp: [0, -st], ArrowDown: [0, st] }[e.key];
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
  $('pAt').value = Math.round((v ? S.room.w : S.room.d) / 2 - 5); $('pA0').value = 0; $('pLen').value = v ? S.room.d : S.room.w; $('pDw').value = 90;
}
$('pAxis').onchange = fillNewPart;
$('pAdd').onclick = () => {
  const pt = { id: S.nextId++, axis: $('pAxis').value, at: parseFloat($('pAt').value) || 0, a0: parseFloat($('pA0').value) || 0, len: num('pLen', 20), t: 10, dw: Math.max(0, parseFloat($('pDw').value) || 0), doff: null, dh: 210, dk: 'door' };
  clampPart(pt); S.parts.push(pt); selectPart(pt.id);
};
$('pDraw').onclick = () => setDraw(true);
$('drawBtn').onclick = () => setDraw(!drawOn);
// ───────── 바깥 나무 판 ─────────
function selectOut(id) {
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
  selId = null; selOpen = null; selPart = id; selOut = null; if (id != null) pickedTab('parts');
  $('outPanel').classList.add('hidden'); $('selPanel').classList.add('hidden'); $('openPanel').classList.add('hidden'); $('partPanel').classList.toggle('hidden', !selP());
  buildRoom(); fillPart(); refresh();
}
function fillPart(posOnly) {
  const p = selP(); if (!p) return;
  const set = (id, v) => { if (document.activeElement !== $(id)) $(id).value = v; };
  set('qAxis', p.axis); set('qAt', fmt(p.at)); set('qA0', fmt(p.a0)); partLabels(p.axis, 'qAtL', 'qA0L');
  if (posOnly) return;
  set('qLen', fmt(p.len)); set('qT', fmt(p.t)); set('qDw', fmt(p.dw)); set('qDo', fmt(p.doff)); set('qDh', fmt(p.dh));
  set('qDk', !p.dw ? 'none' : pLeaf(p) ? 'door' : 'hole');
  $('qDw').disabled = $('qDo').disabled = $('qDh').disabled = !p.dw;
  const sw = $('qSw'), keep = { dside: p.dside, dlo: p.dlo };
  sw.innerHTML = '';
  for (const [s, lo] of [[1, true], [1, false], [-1, true], [-1, false]]) { p.dside = s; p.dlo = lo; sw.add(new Option(partSwingName(p), `${s}|${lo ? 1 : 0}`)); }
  Object.assign(p, keep); sw.value = `${p.dside}|${p.dlo ? 1 : 0}`;
  $('qSwRow').querySelector('label:last-child').classList.toggle('hidden', !pLeaf(p));
}
$('qDk').onchange = () => editPart(p => {
  const k = $('qDk').value;
  if (k === 'none') p.dw = 0; else { if (!p.dw) { p.dw = 90; p.doff = null; } if (k === 'door') p.dk = 'door'; else delete p.dk; }
});
$('qSw').onchange = () => editPart(p => { const [s, lo] = $('qSw').value.split('|'); p.dside = +s; p.dlo = lo === '1'; });
function editPart(fn) { const p = selP(); if (!p) return; fn(p); clampPart(p); buildRoom(); fillPart(); refresh(); }
$('qAxis').onchange = () => editPart(p => { p.axis = $('qAxis').value; const v = p.axis === 'v'; p.len = v ? S.room.d : S.room.w; p.a0 = 0; p.at = (v ? S.room.w : S.room.d) / 2 - p.t / 2; p.doff = null; });
$('qAt').onchange = () => editPart(p => (p.at = parseFloat($('qAt').value) || 0));
$('qA0').onchange = () => editPart(p => (p.a0 = parseFloat($('qA0').value) || 0));
$('qLen').onchange = () => editPart(p => (p.len = num('qLen', 20)));
$('qT').onchange = () => editPart(p => (p.t = num('qT', 5)));
$('qDw').onchange = () => editPart(p => { const was = p.dw; p.dw = Math.max(0, parseFloat($('qDw').value) || 0); if (!was) p.doff = null; });
$('qDo').onchange = () => editPart(p => (p.doff = parseFloat($('qDo').value) || 0));
$('qDh').onchange = () => editPart(p => (p.dh = num('qDh', 100)));
function delPart() { const p = selP(); if (!p) return; S.parts = S.parts.filter(q => q !== p); selPart = null; $('partPanel').classList.add('hidden'); buildRoom(); refresh(); }
$('qDel').onclick = delPart;
function renderPartList() {
  const ul = $('plist'); ul.innerHTML = '';
  S.parts.forEach((p, i) => {
    const li = document.createElement('li'); if (p.id === selPart) li.className = 'on';
    li.innerHTML = `<span class="dot" style="background:${S.room.wall}"></span><span class="nm">칸막이 벽 ${i + 1}</span><span class="dm">${p.axis === 'v' ? '세로' : '가로'} · ${fmt(p.len)}cm${p.dw ? ` · ${pLeaf(p) ? '문' : '문 구멍'} ${fmt(p.dw)}` : ''}</span>`;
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
  const leaf = pLeaf(pt), sig = pt.id + '|' + pt.dw + '|' + leaf; if (sig === ptbSig) return; ptbSig = sig;
  ptbIn.innerHTML = '';
  const b = (t, fn, cls) => { const x = document.createElement('button'); x.type = 'button'; x.textContent = t; if (cls) x.className = cls; x.onclick = e => { e.stopPropagation(); fn(); }; ptbIn.appendChild(x); };
  if (pt.dw > 0) {
    if (leaf) { b('⇄ 열리는 쪽', () => editPart(p => (p.dside = -p.dside))); b('↕ 경첩', () => editPart(p => (p.dlo = !p.dlo))); b('구멍만', () => editPart(p => delete p.dk)); }
    else b('문짝 달기', () => editPart(p => (p.dk = 'door')));
    b('문 빼기', () => editPart(p => (p.dw = 0)));
  } else {
    b('+ 문 달기', () => addPartDoorAt(pt, null));
    b('가로·세로', () => { $('qAxis').value = pt.axis === 'v' ? 'h' : 'v'; $('qAxis').onchange(); });
  }
  b('지우기', delPart, 'danger');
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
  if (pt.at - lo >= 0.5) setDim(0, P(m, lo), P(m, pt.at), tC, y, pt.at - lo, val => editPart(p => (p.at = lo + val)));
  if (hi - pt.at - pt.t >= 0.5) setDim(1, P(m, pt.at + pt.t), P(m, hi), tC, y, hi - pt.at - pt.t, val => editPart(p => (p.at = hi - p.t - val)));
  // 벽 길이 방향: 문 앞 · 문 폭 · 문 뒤 (문이 열리는 반대쪽에 나란히)
  const ds = d && pLeaf(pt) && pt.dside < 0 ? 1 : -1, cl = cc + ds * (pt.t / 2 + 18);
  if (d) {
    if (pt.doff >= 0.5) setDim(2, P(pt.a0, cl), P(d0, cl), tA, y, pt.doff, val => editPart(p => (p.doff = val)));
    setDim(3, P(d0, cl), P(d1, cl), tA, y, pt.dw, val => editPart(p => (p.dw = Math.max(30, val))));
    if (end - d1 >= 0.5) setDim(4, P(d1, cl), P(end, cl), tA, y, end - d1, val => editPart(p => (p.doff = p.len - p.dw - val)));
  } else setDim(2, P(pt.a0, cl), P(end, cl), tA, y, pt.len, val => editPart(p => (p.len = Math.max(20, val))));
  dimGeo.attributes.position.needsUpdate = true;
  const c = P(m, cc), mv = P(m, cc - ds * (pt.t / 2 + 24));  // ✥는 치수와 반대쪽 벽 옆
  tag.position.set(c[0], S.room.h / 100 + 0.08, c[1]);
  tagTxt.textContent = '칸막이 벽';
  tagEl.classList.toggle('bad', badPart.has(pt.id)); tag.visible = true;
  updateMoveBtn(mv[0], 0.02, mv[1]);
  // 손잡이: 벽 양 끝(■), 문 양 끝(●), 문 가운데(⇔)
  const put = (k, a, cc2 = cc) => { const q = P(a, cc2); PH[k].position.set(q[0], 0.02, q[1]); PH[k].visible = !drag || drag.mode === 'ph'; };
  put('end0', pt.a0); put('end1', end);
  if (d) { put('dl', d0); put('dr', d1); put('door', (d0 + d1) / 2, cc - ds * (pt.t / 2 + 24)); }  // ⇔는 폭 숫자 반대쪽
  // 단추 줄: 위에서 보기에선 문(없으면 벽 가운데) 옆, 치수 바깥쪽으로 뻗게 안쪽 상자를 밀어 둠
  const ta = d ? (d0 + d1) / 2 : pt.a0 + pt.len / 2;
  if (view === 'top') {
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
  partTools(pt); ptb.visible = !drag && view === 'top'; ptbDock.classList.toggle('hidden', !!drag || view !== '3d');
}
// 방 모양 판
const CUTS = { L: [['fr', '앞-오른쪽 모서리'], ['fl', '앞-왼쪽 모서리'], ['br', '뒤-오른쪽 모서리'], ['bl', '뒤-왼쪽 모서리']],
               U: [['front', '앞벽 쪽'], ['back', '뒷벽 쪽'], ['left', '왼쪽 벽 쪽'], ['right', '오른쪽 벽 쪽']] };
function fillCutUI(want) {
  const sh = $('rShape').value, s = $('rCut');
  $('rCutL').classList.toggle('hidden', sh === 'rect'); $('rCutRow').classList.toggle('hidden', sh === 'rect');
  if (sh === 'rect') return;
  const cur = want || s.value; s.innerHTML = '';
  for (const [v, t] of CUTS[sh]) s.add(new Option(t, v));
  s.value = CUTS[sh].some(c => c[0] === cur) ? cur : CUTS[sh][0][0];
  $('rCwL').textContent = sh === 'L' ? '잘라낼 가로' : '홈 폭'; $('rCdL').textContent = sh === 'L' ? '잘라낼 세로' : '홈 깊이';
  $('rCoL').classList.toggle('hidden', sh !== 'U');
}
let wallSig = '';
function fillWallOpts() {
  const sig = EDGES.map(e => e.key + e.name).join('|') + '#' + S.parts.map(p => p.id).join(','); if (sig === wallSig) return; wallSig = sig;
  for (const id of ['nWall', 'oWall']) {
    const s = $(id), v = s.value; s.innerHTML = ''; for (const e of EDGES) s.add(new Option(e.name, e.key));
    if (id === 'nWall') S.parts.forEach((p, i) => s.add(new Option(`칸막이 벽 ${i + 1}`, 'p' + p.id)));  // 칸막이에는 문만
    if (EDGE[v] || [...s.options].some(o => o.value === v)) s.value = v;
  }
}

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
  t.e.textContent = L < 0.5 ? '시작점 · 끝점을 누르세요' : `${fmt(L)} cm` + (dx > 0.5 && dz > 0.5 ? `  (가로 ${fmt(dx)} · 세로 ${fmt(dz)})` : '');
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
  tapeOn = on; $('tapeBtn').classList.toggle('on', on);
  if (tapeCur) { dropTape(tapeCur); tapeCur = null; }
  if (on) { if (view === 'walk') setView('3d'); select(null); }
  el.style.cursor = on ? 'crosshair' : ''; setHint();
}

// ───────── 1인칭으로 걸어 보기 ─────────
const walk = { x: 0, z: 0, yaw: 0, pitch: 0, keys: new Set(), pad: {}, saved: null };
const RAD = 22;  // 몸 반지름 (cm)
function pushBox(lx, lz, hw, hd) {  // 원(몸)을 상자 밖으로
  const qx = clamp(lx, -hw, hw), qz = clamp(lz, -hd, hd), dx = lx - qx, dz = lz - qz, d = Math.hypot(dx, dz);
  if (d >= RAD) return null;
  if (d > 1e-6) return [qx + dx / d * RAD, qz + dz / d * RAD];
  const pen = [hw - lx, lx + hw, hd - lz, lz + hd], i = pen.indexOf(Math.min(...pen));
  return [[hw + RAD, lz], [-hw - RAD, lz], [lx, hd + RAD], [lx, -hd - RAD]][i];
}
function walkResolve(x, z) {
  for (let k = 0; k < 3; k++) {
    x = clamp(x, RAD, S.room.w - RAD); z = clamp(z, RAD, S.room.d - RAD);
    for (const r of solids()) { const cx = (r.x0 + r.x1) / 2, cz = (r.z0 + r.z1) / 2, q = pushBox(x - cx, z - cz, (r.x1 - r.x0) / 2, (r.z1 - r.z0) / 2); if (q) { x = cx + q[0]; z = cz + q[1]; } }
    for (const it of live()) {
      if (isFlat(it) || it.h < 25 || (it.y || 0) > 170) continue;  // 낮은 것(러그)·머리 위 물건은 통과
      const a = it.rot * Math.PI / 180, c = Math.cos(a), s = Math.sin(a), dx = x - it.x, dz = z - it.z;
      const q = pushBox(dx * c - dz * s, dx * s + dz * c, it.w / 2, it.d / 2);
      if (q) { x = it.x + q[0] * c + q[1] * s; z = it.z - q[0] * s + q[1] * c; }
    }
  }
  return [x, z];
}
function enterWalk() {
  walk.saved = { pos: persp.position.clone(), tgt: ctl3.target.clone() };
  let x = S.room.w / 2, z = S.room.d / 2, yaw = 0;
  const door = S.openings.find(o => o.type === 'door') || S.openings.find(o => o.type === 'balcony');
  if (door && EDGE[door.wall]) { const g = wallGeo(door.wall), p = g.p(door.off + door.w / 2); x = p[0] + g.n[0] * 70; z = p[1] + g.n[1] * 70; yaw = Math.atan2(-g.n[0], -g.n[1]); }
  [walk.x, walk.z] = walkResolve(x, z); walk.yaw = yaw; walk.pitch = -0.12; walk.keys.clear();
  persp.fov = 70; persp.updateProjectionMatrix(); walkStep(0);
}
function leaveWalk() {
  persp.fov = 40; persp.updateProjectionMatrix(); walk.keys.clear(); walk.pad = {};
  if (walk.saved) { persp.position.copy(walk.saved.pos); ctl3.target.copy(walk.saved.tgt); ctl3.update(); }
}
function walkStep(dt) {
  const K = walk.keys, P = walk.pad, on = (...ks) => ks.some(k => K.has(k));
  const f = (on('w', 'arrowup') || P.f ? 1 : 0) - (on('s', 'arrowdown') || P.b ? 1 : 0);
  const r = (on('d') ? 1 : 0) - (on('a') ? 1 : 0);
  const tv = (on('arrowright', 'e') || P.tr ? 1 : 0) - (on('arrowleft', 'q') || P.tl ? 1 : 0);
  walk.yaw -= tv * 1.9 * dt;
  const sp = (K.has('shift') ? 280 : 140) * dt, fx = -Math.sin(walk.yaw), fz = -Math.cos(walk.yaw), rx = Math.cos(walk.yaw), rz = -Math.sin(walk.yaw);
  const mx = fx * f + rx * r, mz = fz * f + rz * r, m = Math.hypot(mx, mz);
  if (m > 0) [walk.x, walk.z] = walkResolve(walk.x + mx / m * sp, walk.z + mz / m * sp);
  persp.position.set(SX(walk.x), Math.min(1.6, S.room.h / 100 - 0.15), SZ(walk.z));
  persp.rotation.set(walk.pitch, walk.yaw, 0, 'YXZ');
}
addEventListener('keyup', e => walk.keys.delete(e.key.toLowerCase()));
addEventListener('blur', () => { walk.keys.clear(); walk.pad = {}; });
document.querySelectorAll('#walkPad [data-k]').forEach(b => {
  const k = b.dataset.k, up = () => (walk.pad[k] = 0);
  b.addEventListener('pointerdown', e => { e.preventDefault(); walk.pad[k] = 1; b.setPointerCapture(e.pointerId); });
  b.addEventListener('pointerup', up); b.addEventListener('pointercancel', up);
});

// ───────── 되돌리기 판 · 화면 안내 ─────────
function restore(s) {
  S = JSON.parse(s); lastSnap = s; queueSave();
  if (!S.items.some(i => i.id === selId)) selId = null;
  if (!S.openings.some(o => o.id === selOpen)) selOpen = null;
  if (!S.parts.some(p => p.id === selPart)) selPart = null;
  if (!(S.outside || []).some(o => o.id === selOut)) selOut = null;
  $('selPanel').classList.toggle('hidden', !sel()); $('openPanel').classList.toggle('hidden', !selO()); $('partPanel').classList.toggle('hidden', !selP()); $('outPanel').classList.toggle('hidden', !selT());
  clearTapes(); fillRoom(); buildRoom(); rebuildAll(); fillSel(); fillOpen(); fillPart(); fillOut(); refresh(); updUndo();
}
$('undoBtn').onclick = undo; $('redoBtn').onclick = redo;
$('tapeBtn').onclick = () => setTapeMode(!tapeOn);
$('tapeClr').onclick = clearTapes;
function setHint() {
  $('hint').innerHTML = drawOn
    ? '<b>바닥을 누른 채 끌기</b> 칸막이 벽 그리기 (가로·세로로 맞춰짐, 벽 끝에 착 붙음) · <b>Esc</b> 그만'
    : tapeOn
    ?'<b>클릭</b> 시작점 → <b>클릭</b> 끝점 · <b>Shift</b> 가로·세로로만 · 벽·가구 모서리에 착 붙어요 · <b>Esc</b> 그만'
    : view === 'walk'
    ? '<b>W A S D</b> 걷기 · <b>← →</b> 돌기 · <b>끌기</b> 둘러보기 · <b>Shift</b> 빨리 · <b>Esc</b> 나가기'
    : view === '3d'
    ? '<b>클릭</b> 고르기 · <b>✥ 끌기</b> 옮기기 · <b>↻ 고리 끌기</b> 돌리기 · <b>R</b> 90° · <b>H</b> 숨기기 · <b>Ctrl+Z</b> 되돌리기 · <b>오른쪽 클릭</b> 메뉴 · 끌기 = 화면 돌리기'
    : '<b>클릭</b> 고르기 · <b>✥ 끌기</b> 옮기기 · <b>↻ 고리 끌기</b> 돌리기 · <b>R</b> 90° · <b>H</b> 숨기기 · <b>Ctrl+Z</b> 되돌리기 · <b>오른쪽 클릭</b> 메뉴 · 끌기 = 화면 이동';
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
  const it = pickItem();
  if (it) {
    select(it.id);
    return [{ hd: `${it.name} · ${fmt(it.w)}×${fmt(it.d)}×${fmt(it.h)}` },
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
    return [{ hd: `칸막이 벽 · ${fmt(pt.len)} cm` },
      { t: '치수 고치기', fn: () => focusField('qLen') },
      ...(pt.dw ? [
        ...(pLeaf(pt) ? [{ t: '열리는 쪽 바꾸기', fn: () => editPart(p => (p.dside = -p.dside)) },
                         { t: '경첩을 반대쪽으로', fn: () => editPart(p => (p.dlo = !p.dlo)) },
                         { t: '문짝 떼고 구멍만', fn: () => editPart(p => delete p.dk) }]
                      : [{ t: '문짝 달기', fn: () => editPart(p => (p.dk = 'door')) }]),
        { t: '문 빼기 (막힌 벽)', fn: () => editPart(p => (p.dw = 0)) }]
        : [{ t: '여기에 문 달기 (90cm)', fn: () => addPartDoorAt(pt, ph && ph.pt === pt ? ph.a : null) }]),
      { t: '방향 바꾸기 (세로 ↔ 가로)', fn: () => { $('qAxis').value = pt.axis === 'v' ? 'h' : 'v'; $('qAxis').onchange(); } },
      '-',
      { t: '삭제', k: 'Delete', danger: true, fn: delPart }];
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
  const p = floorHit(), here = inRoom(p) ? p : null, pending = JSON.stringify(S) !== lastSnap;
  return [...(here ? [
      { hd: '여기에' },
      { t: `‘${TYPES[aType.value].name}’ 넣기`, fn: () => addAt(here) },
      { t: clip ? `‘${clip.name}’ 붙여넣기` : '붙여넣기', k: 'Ctrl+V', off: !clip, fn: () => pasteAt(here) },
      { t: '칸막이 벽 그리기', fn: () => setDraw(true) },
      { t: '여기서 줄자 시작', fn:() => { setTapeMode(true); const q = tapeSnap(here); tapeCur = tapeObj(); tapeCur.a = q; setTape(tapeCur, q, q); } },
      ...(view !== 'walk' ? [{ t: '여기서 걸어 보기', fn: () => { setView('walk'); [walk.x, walk.z] = walkResolve(here[0], here[1]); walkStep(0); } }] : []),
      '-'] : []),
    { t: '되돌리기', k: 'Ctrl+Z', off: !hist.length && !pending, fn: undo },
    { t: '다시 하기', k: 'Ctrl+Y', off: !fut.length || pending, fn: redo },
    '-',
    { t: view === 'top' ? '3D로 보기' : '위에서 보기', fn: () => setView(view === 'top' ? '3d' : 'top') },
    { t: '방이 다 보이게', fn: () => { if (view === 'top') { ortho.zoom = 1; ortho.position.set(0, 30, 0); ctlT.target.set(0, 0, 0); ortho.updateProjectionMatrix(); ctlT.update(); } else fit3d(); } }];
}
document.addEventListener('pointerdown', e => { if (!ctxEl.contains(e.target)) hideCtx(); }, true);
el.addEventListener('pointerdown', e => { if (e.button === 2) rcAt = [e.clientX, e.clientY]; }, true);
el.addEventListener('wheel', hideCtx, { passive: true });
addEventListener('resize', hideCtx);
el.addEventListener('contextmenu', e => {
  e.preventDefault();
  if (Date.now() - lastTouchT < 1500) return;  // 휴대폰 길게 누르기는 아래에서 따로 처리
  if (view === 'walk' || drag) return;
  if (rcAt && Math.hypot(e.clientX - rcAt[0], e.clientY - rcAt[1]) > 5) return;  // 오른쪽으로 끌어 화면을 옮긴 거면 메뉴 없음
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
    if (JSON.stringify(S) !== snap) restore(snap);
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
const plan = { id: null, rev: 0, list: [], busy: false, again: false, conflict: false, dirty: false, retryT: 0, saveT: 0 };

function setSaveState(kind, text) {
  const e = $('planState'); e.className = 'save-state ' + kind; e.textContent = text;
}
// 고친 뒤 0.8초 멈추면 저장. 저장 중에 또 고치면 끝난 뒤 한 번 더
function queueSave() {
  if (!plan.id || plan.conflict) return;
  plan.dirty = true; setSaveState('wait', '저장 전');
  clearTimeout(plan.saveT); plan.saveT = setTimeout(flushSave, 800);
}
async function flushSave(force) {
  clearTimeout(plan.saveT); clearTimeout(plan.retryT);
  if (!plan.id || (plan.conflict && !force)) return;
  if (plan.busy) { plan.again = true; return; }
  plan.busy = true; plan.again = false; setSaveState('wait', '저장 중…');
  const id = plan.id, snap = lastSnap;
  const { status, data } = await req(API, { action: 'save', id, data: JSON.parse(snap), rev: plan.rev, force: !!force });
  plan.busy = false;
  if (id !== plan.id) return;  // 그사이 다른 도면으로 바꿈
  if (status === 200) {
    plan.rev = data.rev; plan.conflict = false; $('conflict').classList.add('hidden');
    const p = plan.list.find(x => x.id === id); if (p) { p.rev = data.rev; p.updated_at = data.updated_at; }
    if (plan.again || snap !== lastSnap) flushSave(); else { plan.dirty = false; setSaveState('ok', '저장됨'); }
  } else if (status === 409) {
    plan.conflict = true; $('conflict').classList.remove('hidden'); setSaveState('bad', '저장 안 됨');
  } else if (status === 401) {
    setSaveState('bad', '로그인이 풀렸어요'); showAuth();
  } else {
    setSaveState('bad', status === 400 ? msgOf(data) : '저장 못 함 · 다시 시도할게요');
    if (status !== 400) plan.retryT = setTimeout(flushSave, 5000);
  }
}
// 창을 닫거나 다른 앱으로 넘어갈 때 아직 안 보낸 것을 보냄
function flushOnLeave() {
  if (!plan.id || plan.conflict) return;
  commit(); if (!plan.dirty) return;
  try { navigator.sendBeacon(API, JSON.stringify({ action: 'save', id: plan.id, data: JSON.parse(lastSnap), rev: plan.rev })); } catch (e) { /* 못 보냄 */ }
}
addEventListener('pagehide', flushOnLeave);
document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'hidden') { commit(); if (plan.dirty) flushSave(); } });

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
  if (status !== 200) { setSaveState('bad', status ? '불러오지 못했어요' : '연결이 안 돼요'); return; }
  $('auth').classList.add('hidden');
  plan.list = data.plans;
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
  if (plan.id) { commit(); if (plan.dirty) await flushSave(); }
  setSaveState('wait', '불러오는 중…');
  const { status, data } = await req(`${API}?id=${id}`);
  if (status !== 200) { setSaveState('bad', msgOf(data)); if (status === 404) boot(); return; }
  plan.list = data.plans;
  loadPlan(data.plan);
}
function loadPlan(p) {
  clearTimeout(plan.saveT); clearTimeout(plan.retryT); plan.dirty = false;
  plan.id = p.id; plan.rev = p.rev; plan.conflict = false; $('conflict').classList.add('hidden');
  storeSet(LAST_PLAN, p.id);
  // 바깥 나무가 없는 옛 도면은 예전에 그리던 자리 그대로 만들어 넣고 바로 저장 (다음부터는 저장된 대로)
  const newOut = !Array.isArray(p.data && p.data.outside);
  S = normalize(p.data); ensureOutside(); lastSnap = JSON.stringify(S); hist.length = 0; fut.length = 0;
  selId = null; selOpen = null; selPart = null; selOut = null;
  $('selPanel').classList.add('hidden'); $('openPanel').classList.add('hidden'); $('partPanel').classList.add('hidden'); $('outPanel').classList.add('hidden');
  if (view === 'walk') setView('3d');
  clearTapes(); computeEdges(); fillRoom(); fillNewPart(); buildRoom(); rebuildAll(); refresh(); fit3d(); updUndo();
  renderPlans(); setSaveState('ok', '저장됨');
  if (newOut) queueSave();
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
    commit(); if (plan.dirty) await flushSave();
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
  clearTimeout(plan.saveT); plan.dirty = false; plan.id = null;
  plan.list = plan.list.filter(x => x.id !== p.id); openPlan(plan.list[0].id);
};
// 다른 사람이 먼저 고쳤을 때: 그 사람 것을 불러오거나 내 것으로 덮어씀
$('cfLoad').onclick = () => { plan.conflict = false; plan.dirty = false; clearTimeout(plan.saveT); openPlan(plan.id); };
$('cfKeep').onclick = () => { flushSave(true); };
$('loginForm').onsubmit = async e => {
  e.preventDefault();
  const name = $('loginName').value.trim(), password = $('loginPw').value;
  if (!name || !password) { $('authMsg').textContent = '이름과 비밀번호를 넣어 주세요.'; return; }
  const { status, data } = await req('/api/ledger/session', { action: 'login', name, password });
  if (status !== 200) { $('authMsg').textContent = msgOf(data); return; }
  $('loginPw').value = ''; $('authMsg').textContent = '';
  storeSet('ledger_user', data.user.name);
  if (plan.id) { $('auth').classList.add('hidden'); flushSave(); } else boot();
};

// ───────── 휴대폰: 설정 칸 탭 · 높이 3단 (접기 min · 반 half · 크게 full, 이 기기에 기억) ─────────
const side = $('side'), phoneMQ = matchMedia('(max-width: 760px)');
const SHEET = { half: 0.45, full: 0.8 }, SHEET_STEPS = ['min', 'half', 'full'];
let sheet = storeGet('interior_sheet', 'half'), sideTab = storeGet('interior_tab', 'items'), sheetBefore = null;
if (!SHEET_STEPS.includes(sheet)) sheet = 'half';
const sheetPx = k => k === 'min' ? $('sheetHead').offsetHeight : Math.round($('app').clientHeight * SHEET[k]);
function applySheet() {
  if (!phoneMQ.matches) { side.style.height = ''; side.classList.remove('collapsed'); return; }
  side.classList.toggle('collapsed', sheet === 'min');
  side.style.height = sheetPx(sheet) + 'px';
}
function setSheet(k, remember = true) { sheet = k; if (remember) storeSet('interior_sheet', k); applySheet(); }
function setSideTab(t) {
  if (side.dataset.tab === t) return;
  sideTab = t; side.dataset.tab = t; storeSet('interior_tab', t);
  document.querySelectorAll('#sheetTabs button').forEach(b => b.classList.toggle('on', b.dataset.t === t));
  $('sideBody').scrollTop = 0;
}
// 3D에서 가구·문·칸막이 벽을 고르면 그 탭으로, 고른 카드(탭 맨 위)가 보이게
function pickedTab(t) { setSideTab(t); if (phoneMQ.matches) $('sideBody').scrollTop = 0; }
function showFieldTab(f) {
  const c = f.closest('[data-tab]'); if (!c) return;
  setSideTab(c.dataset.tab); if (phoneMQ.matches && sheet === 'min') setSheet('half');
}
// 걸어 보기 동안은 접어 두고, 끝나면 원래 높이로
function sheetWalk(on) {
  side.dataset.walk = on ? '1' : '';
  if (on) { if (sheetBefore == null) sheetBefore = sheet; setSheet('min', false); }
  else if (sheetBefore != null) { const k = sheetBefore; sheetBefore = null; setSheet(k, false); }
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
phoneMQ.addEventListener('change', applySheet);
addEventListener('resize', applySheet);
side.dataset.tab = '';
setSideTab(sideTab); applySheet();

// ───────── YeYe홈 앱 (1.55부터 '인테리어' 탭) ─────────
// 위쪽 머리·바로가기는 앱 탭이 대신. 뒤로 버튼은 열린 것부터 닫고(메뉴·이름 칸·줄자·걸어 보기·고른 것), 닫을 게 없으면 앱이 홈 탭으로
if (window.LedgerApp) document.documentElement.classList.add('in-app');
// 3D 화면은 끌어서 돌리고 옮기므로 앱의 '아래로 끌어 새로고침'은 늘 끔 (nav.js의 appGesture를 덮어씀, nav.js가 먼저 실행됨)
window.appGesture = () => '';
window.ledgerBack = () => {
  if (!ctxEl.classList.contains('hidden')) { hideCtx(); return true; }
  if (planMode) { planForm(null); return true; }
  if (tapeOn) { setTapeMode(false); return true; }
  if (view === 'walk') { setView('3d'); return true; }
  if (selId != null || selOpen != null || selPart != null) { select(null); return true; }
  return false;
};
computeEdges(); fillRoom(); fillNewPart(); setView('3d'); applyLook(); buildRoom(); rebuildAll(); refresh(); fit3d(); updUndo(); loop();
boot();
