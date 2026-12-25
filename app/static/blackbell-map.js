// 게임 '검은 종'의 지도: 던전의 층(씨앗마다 다름)과 마을. 화면을 모르는 순수한 코드
// 칸의 값: 0 벽, 1~8 방, 9 끝 방(대장·계단), 250 복도, 200 보이기만 하는 땅, 201 아래로 내려가는 구덩이
// 카메라는 +x·+z 쪽에서 내려다봄. 그래서 바닥의 -x·-z 쪽 벽(먼 벽)은 높고, 앞을 가리는 가까운 벽은 낮음
// 물길이 있는 층은 F.pool(칸마다 1)에 물이 든 칸을 적음
// 용암이 있는 층은 F.lava(칸마다 줄기 번호 1~4)와 F.span(쇠다리가 놓인 칸, 1이면 x 쪽으로 2면 z 쪽으로 건넘). 줄기 3·4는 대장의 방(계단 방은 4만). 어느 줄기가 뜨거운지는 blackbell-sim.js
import { CELL, FLOORS, rng, pick } from './blackbell-rules.js';

export const closed = v => !v || v === 200 || v === 201;

/* kind: 나락의 층(pitFloor)이면 그 정보, 아니면 깊이의 층 */
export function makeFloor(seed, depth = 1, kind = FLOORS[depth - 1]) {
  for (let k = 0; k < 600; k++) { const f = tryFloor(rng(seed * 7919 + k * 104729), kind.pit ? 3 : depth, kind); if (f && whole(f)) { f.seed = seed; f.depth = depth; return f; } }
  throw new Error('층을 만들지 못함');
}
/* 모든 곳에 걸어갈 수 있는지: 주인공 굵기로 0.25m 칸마다 채워 봄. 못 가는 괴물은 빼고, 꼭 가야 할 곳이 막혔으면 이 층은 버림 */
function whole(F) {
  const G = .25, r = .47, W = F.W * CELL / G, H = F.H * CELL / G, no = new Uint8Array(W * H), hyp = Math.hypot, wall = (x, z) => closed(F.g[(z / CELL | 0) * F.W + (x / CELL | 0)]);
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) { const X = (x + .5) * G, Z = (y + .5) * G; if (wall(X, Z) || wall(X + r, Z) || wall(X - r, Z) || wall(X, Z + r) || wall(X, Z - r)) no[y * W + x] = 1; }
  for (const p of F.props) if (!p.flat && !(p.hp && p.k === 'urn')) { const m = p.r + r * .8, k = Math.ceil(m / G), cx = p.x / G | 0, cy = p.z / G | 0; for (let y = cy - k; y <= cy + k; y++) for (let x = cx - k; x <= cx + k; x++) if (x >= 0 && y >= 0 && x < W && y < H && hyp((x + .5) * G - p.x, (y + .5) * G - p.z) < m) no[y * W + x] = 1; }
  const seen = new Uint8Array(W * H), q = [((F.start[1] + 1) / G | 0) * W + ((F.start[0] + 1) / G | 0)]; if (no[q[0]]) return false; seen[q[0]] = 1;
  for (let i = 0; i < q.length; i++) for (const v of [1, -1, W, -W]) { const c = q[i] + v; if (!seen[c] && !no[c]) { seen[c] = 1; q.push(c); } }
  const can = (x, z, d) => { const k = Math.ceil(d / G), cx = x / G | 0, cy = z / G | 0; for (let y = cy - k; y <= cy + k; y++) for (let a = cx - k; a <= cx + k; a++) if (seen[y * W + a] && hyp((a + .5) * G - x, (y + .5) * G - z) <= d) return true; return false; };
  F.on = (x, z) => can(x, z, .45);      // 걸어서 닿는 자리인지 (끼인 주인공과 떨어진 물건이 봄)
  F.foes = F.foes.filter(f => f.elite && f.elite !== 'champ' || f.k === 'boss' || f.boss || can(f.x, f.z, .6)); F.total = F.foes.length;
  return F.foes.every(f => can(f.x, f.z, .8)) && F.props.every(p => !['chest', 'altar', 'seal', 'valve', 'bowl', 'sbell', 'chain'].includes(p.k) || can(p.x, p.z, p.r + .8)) && F.gate.every(([x, y]) => can((x + .5) * CELL, (y + .5) * CELL, .6)) && (!F.down || can(F.down.x, F.down.z, .9));
}
function tryFloor(r, depth, kind) {
  const last = kind.end === 'boss', BIG = last ? 10 : 7;
  const W = kind.size || 46, H = W, g = new Uint8Array(W * H), rooms = [], at = (x, y) => y * W + x, R = (a, b) => a + (r() * (b - a + 1) | 0);
  const clash = (q, m) => rooms.some(o => q.x < o.x + o.w + m && q.x + q.w + m > o.x && q.y < o.y + o.h + m && q.y + q.h + m > o.y);
  const fill = (x0, y0, w, h, v) => { for (let y = y0; y < y0 + h; y++) for (let x = x0; x < x0 + w; x++) if (!g[at(x, y)]) g[at(x, y)] = v; };
  for (let t = 0; t < 260 && rooms.length < kind.rooms; t++) { const w = R(4, 7), h = R(4, 7), q = { x: R(2, W - w - 3), y: R(2, H - h - 3), w, h }; if (!clash(q, 2)) rooms.push(q); }
  if (rooms.length < kind.rooms) return null;
  let boss = null; for (let t = 0; t < 200 && !boss; t++) { const q = { x: R(2, W - BIG - 3), y: R(2, H - BIG - 3), w: BIG, h: BIG }; if (!clash(q, 3)) boss = q; }
  if (!boss) return null;
  const mid = q => [q.x + (q.w >> 1), q.y + (q.h >> 1)], far = (a, b) => { const [x, y] = mid(a), [u, v] = mid(b); return Math.abs(x - u) + Math.abs(y - v); };
  rooms.forEach((q, i) => { q.id = i + 1; fill(q.x, q.y, q.w, q.h, q.id); });
  const near = (x, y, m) => x >= boss.x - m && x < boss.x + boss.w + m && y >= boss.y - m && y < boss.y + boss.h + m;
  let ok = true;
  // 두 칸 너비의 복도 (250번부터는 복도). 대장의 방 둘레는 지나지 못함
  const hall = (a, b, free) => {
    const [x0, y0] = mid(a), [x1, y1] = mid(b), flip = r() < .5, path = [];
    const go = (p0, p1, q, hor) => { for (let p = Math.min(p0, p1); p <= Math.max(p0, p1) + 1; p++) for (const o of [0, 1]) path.push(hor ? [p, q + o] : [q + o, p]); };
    if (flip) { go(x0, x1, y0, true); go(y0, y1, x1, false); } else { go(y0, y1, x0, false); go(x0, x1, y1, true); }
    for (const [x, y] of path) { if (x < 1 || y < 1 || x > W - 2 || y > H - 2 || !free && near(x, y, 2)) { ok = false; return; } if (!g[at(x, y)]) g[at(x, y)] = 250; }
  };
  const inn = [rooms[0]], out = rooms.slice(1), links = [];
  while (out.length) { let best = null; for (const a of inn) for (const b of out) { const d = far(a, b); if (!best || d < best[0]) best = [d, a, b]; } links.push([best[1], best[2]]); inn.push(best[2]); out.splice(out.indexOf(best[2]), 1); }
  for (let i = 0; i < 2; i++) { const a = pick(r, rooms), b = pick(r, rooms); if (a !== b && far(a, b) < 26) links.push([a, b]); }
  links.forEach(([a, b]) => ok && hall(a, b)); if (!ok) return null;
  // 대장의 방은 문 하나로만
  boss.id = 9; boss.boss = true; const door = rooms.slice().sort((a, b) => far(a, boss) - far(b, boss))[0]; fill(boss.x, boss.y, boss.w, boss.h, 9); hall(door, boss, true); if (!ok) return null;
  const gate = [];
  for (let y = boss.y - 1; y <= boss.y + boss.h; y++) for (let x = boss.x - 1; x <= boss.x + boss.w; x++) if (!(x >= boss.x && x < boss.x + boss.w && y >= boss.y && y < boss.y + boss.h) && g[at(x, y)]) gate.push([x, y]);
  if (gate.length !== 2 || Math.abs(gate[0][0] - gate[1][0]) + Math.abs(gate[0][1] - gate[1][1]) !== 1) return null;
  if (!last && gate[0][1] < boss.y) return null;      // 문이 계단 구덩이 쪽으로 나면 막힘
  // 첫 방은 대장에게서 가장 먼 방, 열쇠지기는 첫 방에서 먼 방
  const byBoss = rooms.slice().sort((a, b) => far(b, boss) - far(a, boss)), start = byBoss[0], rest = rooms.filter(q => q !== start).sort((a, b) => far(b, start) - far(a, start));
  rest.forEach((q, i) => { q.hard = 1 - i / (rest.length - 1); }); start.role = 'start'; if (kind.way === 'key') rest[r() * 2 | 0].role = 'key';
  const free = () => rest.filter(q => !q.role);
  if (kind.pit) { if (last) rest[0].role = 'altar'; else if (r() < .45) pick(r, rest).role = 'chest'; else if (r() < .35) pick(r, rest).role = 'altar'; } else { pick(r, free()).role = 'chest'; pick(r, free()).role = 'altar'; }
  if (kind.need) for (let i = 0; i < kind.need; i++) pick(r, free()).role = kind.way; rooms.push(boss); boss.role = kind.end;
  const F = { W, H, g, rooms, gate, way: kind.way, end: kind.end, start: mid(start).map(v => v * CELL), props: [], lights: [], foes: [] }, open = (x, y) => x >= 0 && y >= 0 && x < W && y < H && g[at(x, y)] > 0;
  const inHall = (x, y) => [[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1], [-1, -1], [1, -1], [-1, 1]].some(([a, b]) => open(x + a, y + b) && g[at(x + a, y + b)] === 250);
  const taken = new Set(), put = (k, x, z, rad, o = {}) => { F.props.push({ k, x, z, r: rad, a: 0, ...o }); };
  const C = v => (v + .5) * CELL;
  if (kind.r) { deep({ F, r, R, rooms, rest, kind, depth, boss, last, mid, inHall, put, C }); return F; }
  // 벽에 거는 횃불: 먼 벽(-z, -x 쪽)에만. 화면에 보이는 벽이라서
  for (const q of rooms) {
    const n = q.boss ? 4 : 3;
    for (let x = q.x + 1; x < q.x + q.w - 1; x += n) if (!open(x, q.y - 1)) F.lights.push({ k: 'torch', x: C(x), z: q.y * CELL + .28, y: 1.9, a: 0, c: 0 });
    for (let y = q.y + 1; y < q.y + q.h - 1; y += n) if (!open(q.x - 1, y)) F.lights.push({ k: 'torch', x: q.x * CELL + .28, z: C(y), y: 1.9, a: Math.PI / 2, c: 0 });
    const spots = []; for (let y = q.y; y < q.y + q.h; y++) for (let x = q.x; x < q.x + q.w; x++) if (!inHall(x, y)) spots.push([x, y]);
    const edge = spots.filter(([x, y]) => x === q.x || y === q.y || x === q.x + q.w - 1 || y === q.y + q.h - 1), use = l => { for (let i = 0; i < 12; i++) { const s = pick(r, l); if (s && !taken.has(s + '')) { taken.add(s + ''); return s; } } return null; };
    if (q.boss && !last) {
      // 계단 방: 먼 벽으로 내려가는 구덩이. 앞은 비워 둠
      const x = q.x + 2, y = q.y; for (let b = 0; b < 3; b++) for (let a = 0; a < 2; a++) g[at(x + a, y + b)] = 201; F.pit = { x: x * CELL, z: y * CELL, w: 2 * CELL, l: 3 * CELL }; F.down = { x: (x + 1) * CELL, z: (y + 3) * CELL + .5 };
      F.lights = F.lights.filter(l => !(l.k === 'torch' && Math.abs(l.x - F.down.x) < 2.2 && Math.abs(l.z - y * CELL) < 1)); F.lights.push({ k: 'deep', x: F.down.x, z: (y + 1.2) * CELL, y: -.6, c: 2 });
      for (const [a, b] of [[1, 5], [5, 5], [5, 1]]) put('pillar', C(q.x + a), C(q.y + b), .62); for (const [a, b] of [[1, 3], [4.6, 3]]) { const x = C(q.x + a), z = C(q.y + b); put('brazier', x, z, .5); F.lights.push({ k: 'coal', x, z, y: 1.1, c: 1 }); }
      put('statue', C(q.x + 5) + .3, C(q.y) - .3, .55); put('coffin', C(q.x) - .1, C(q.y + 5), .85);
      continue;
    }
    if (q.boss) {
      for (const [a, b] of [[2, 2], [7, 2], [2, 7], [7, 7]]) { put('pillar', C(q.x + a), C(q.y + b), .72); taken.add([q.x + a, q.y + b] + ''); }
      for (const [a, b] of [[4.5, .6], [.6, 4.5]]) { const x = (q.x + a + .5) * CELL, z = (q.y + b) * CELL; put('statue', x, z, .8, { a: a > b ? 0 : Math.PI / 2 }); }
      for (const [a, b] of [[1, 1], [8, 1], [1, 8]]) { const x = C(q.x + a), z = C(q.y + b); put('brazier', x, z, .5); F.lights.push({ k: 'coal', x, z, y: 1.1, c: 1 }); }
      continue;
    }
    if (q.w >= 6 && q.h >= 6) for (const [a, b] of [[1, 1], [q.w - 2, 1], [1, q.h - 2], [q.w - 2, q.h - 2]]) if (!inHall(q.x + a, q.y + b)) { put('pillar', C(q.x + a), C(q.y + b), .62); taken.add([q.x + a, q.y + b] + ''); }
    if (q.role === 'chest') { put('chest', C(mid(q)[0]) - 1, C(mid(q)[1]) - 1, .75, { a: Math.PI / 4 }); taken.add(mid(q) + ''); }
    if (q.role === 'altar') { put('altar', C(mid(q)[0]) - 1, C(mid(q)[1]) - 1, .85, { a: Math.PI / 4 }); F.lights.push({ k: 'altar', x: C(mid(q)[0]) - 1, z: C(mid(q)[1]) - 1, y: 1.2, c: 2 }); taken.add(mid(q) + ''); }
    if (q.role === 'seal') { const x = C(mid(q)[0]) - 1, z = C(mid(q)[1]) - 1; put('seal', x, z, .62, { a: Math.PI / 4, hp: 4 }); F.lights.push({ k: 'seal', x, z, y: 1.2, c: 4, p: F.props.length - 1 }); taken.add(mid(q) + ''); }
    const far0 = edge.filter(([x, y]) => x === q.x || y === q.y);
    for (let i = R(1, 2); i > 0; i--) { const s = use(far0); if (s) { const w = s[0] === q.x; put('coffin', C(s[0]) - (w ? .1 : 0), C(s[1]) - (w ? 0 : .1), .85, { a: w ? 0 : Math.PI / 2 }); } }
    if (r() < .5) { const s = use(far0); if (s) put('statue', C(s[0]) - .3, C(s[1]) - .3, .55, { a: s[0] === q.x ? Math.PI / 2 : 0 }); }
    for (let i = R(1, 2); i > 0; i--) { const s = use(edge); if (s) { const x = C(s[0]) + (r() - .5) * .6, z = C(s[1]) + (r() - .5) * .6; put('candles', x, z, .3, { a: r() * 6, flat: 1 }); F.lights.push({ k: 'candle', x, z, y: .5, c: 3 }); } }
    for (let i = R(1, 3); i > 0; i--) { const s = use(edge); if (s) for (let j = R(1, 3); j > 0; j--) put('urn', C(s[0]) + (r() - .5) * 1.2, C(s[1]) + (r() - .5) * 1.2, .34, { a: r() * 6, hp: 1 }); }
    if (r() < .55) { const s = use(edge); if (s) put('rubble', C(s[0]), C(s[1]), .7, { a: r() * 6 }); }
    if (!q.role && r() < .4) { const s = use(spots); if (s) { put('brazier', C(s[0]), C(s[1]), .5); F.lights.push({ k: 'coal', x: C(s[0]), z: C(s[1]), y: 1.1, c: 1 }); } }
  }
  // 괴물 무리
  const clear = (x, z, m) => F.props.every(p => p.flat || Math.hypot(p.x - x, p.z - z) > p.r + m);
  const spawn = (q, k, o) => { for (let i = 0; i < 40; i++) { const x = (q.x + .7 + r() * (q.w - 1.4)) * CELL, z = (q.y + .7 + r() * (q.h - 1.4)) * CELL; if (clear(x, z, .6) && F.foes.every(f => Math.hypot(f.x - x, f.z - z) > .9)) { F.foes.push({ k, x, z, room: q.id, hard: q.hard, ...o }); return; } } };
  let n = 0; const odd = depth > 1, champs = depth > 1 ? 2 : 1;
  for (const q of rest) {
    n++; const big = Math.min(8, 3 + (q.w * q.h > 30 ? 2 : 1) + (depth > 1 ? 1 : 0) + (r() * 2 | 0)), kind = q.role === 'altar' ? 'skel' : pick(r, ['mix', 'skel', 'ghoul', 'mix']);
    for (let i = 0; i < big - (q.role ? 1 : 0); i++) spawn(q, kind === 'skel' ? (i === 3 ? 'cult' : odd && i % 3 === 1 ? 'arch' : 'skel') : kind === 'ghoul' ? (odd && i % 4 === 2 ? 'bloat' : 'ghoul') : i % 3 === 1 ? 'ghoul' : i % 3 === 2 && i < 6 ? (odd && i > 3 ? 'arch' : 'cult') : 'skel');
    if (q.role === 'key') spawn(q, 'skel', { elite: 'key' }); if (q.role === 'chest') spawn(q, r() < .5 ? 'cult' : 'ghoul', { elite: 'guard' });
  }
  // 정예: 이름 앞에 붙은 힘을 하나둘 지님
  const plain = rest.filter(q => !q.role || q.role === 'seal' || q.role === 'altar').sort((a, b) => b.hard - a.hard);
  for (let i = 0; i < champs && plain[i]; i++) { const m = ['fast', 'fire', 'tough', 'volt'], mods = []; for (let k = 0; k < (depth > 2 && !i ? 2 : 1); k++) mods.push(m.splice(r() * m.length | 0, 1)[0]); spawn(plain[i], pick(r, ['skel', 'ghoul', 'skel']), { elite: 'champ', mods }); }
  if (last) F.foes.push({ k: 'boss', x: (boss.x + 5) * CELL, z: (boss.y + 5) * CELL, room: 9 });
  else { F.foes.push({ k: kind.guard[1], x: F.down.x + 1, z: F.down.z + 3, room: 9, elite: 'stairs', hard: 1 }); for (const [a, b] of [[-2.6, 4], [4, 4.4], [1.4, 5.4]]) { const x = F.down.x + a, z = F.down.z + b; if (clear(x, z, .5)) F.foes.push({ k: kind.guard[1] === 'cult' ? 'skel' : 'ghoul', x, z, room: 9, hard: 1 }); } }
  F.rooms.forEach(q => { q.id = q.id || 9; }); F.total = F.foes.length;
  return F;
}

/* ───────── 지하 수로(1)·성채(2)·주조소(3)의 층: 물길·버섯·수문 / 눈·얼음·화로 / 용암·쇠다리·종과 그곳의 괴물 ───────── */
function deep({ F, r, R, rooms, rest, kind, depth, boss, last, mid, inHall, put, C }) {
  const ice = kind.r === 2, hot = kind.r === 3, { W, H, g } = F, at = (x, y) => y * W + x, open = (x, y) => x >= 0 && y >= 0 && x < W && y < H && g[at(x, y)] > 0, lamp = (k, x, z, y, o) => F.lights.push({ k, x, z, y, c: 0, ...o });
  const [PILLAR, STATUE, SIDE] = ice ? ['icep', 'frozen', 'spike'] : hot ? ['ironp', 'crackb', 'ingot'] : ['mossp', 'coral', 'coral'], pool = F[hot ? 'lava' : 'pool'] = new Uint8Array(W * H), span = hot && (F.span = new Uint8Array(W * H)), byGate = (x, y) => F.gate.some(([a, b]) => Math.abs(a - x) + Math.abs(b - y) < 3), fire = (x, z) => { put('brazier', x, z, .5); lamp('coal', x, z, 1.1, { c: 1 }); };
  for (const q of rooms) {
    const x1 = q.x + q.w - 1, y1 = q.y + q.h - 1, m = mid(q), taken = new Set(), busy = (x, y) => taken.has(x + ',' + y), hold = (x, y) => taken.add(x + ',' + y), cells = [];
    for (let y = q.y; y <= y1; y++) for (let x = q.x; x <= x1; x++) if (!inHall(x, y)) cells.push([x, y]);
    const use = l => { for (let i = 0; i < 12 && l.length; i++) { const s = pick(r, l); if (!busy(...s) && !pool[at(...s)]) { hold(...s); return s; } } return null; };
    const n = ice || q.boss ? 4 : 5; for (let x = q.x + 1; x < x1; x += n) if (!open(x, q.y - 1)) lamp('torch', C(x), q.y * CELL + .28, 1.9, { a: 0 }); for (let y = q.y + 1; y < y1; y += n) if (!open(q.x - 1, y)) lamp('torch', q.x * CELL + .28, C(y), 1.9, { a: Math.PI / 2 });
    if (ice) lamp('moon', C(m[0]) - .5, C(m[1]) - .5, 4.4);
    // 꼭 있어야 하는 것
    if (q.boss && !last) {
      const x = q.x + 2, y = q.y; for (let b = 0; b < 3; b++) for (let a = 0; a < 2; a++) g[at(x + a, y + b)] = 201; F.pit = { x: x * CELL, z: y * CELL, w: 2 * CELL, l: 3 * CELL }; F.down = { x: (x + 1) * CELL, z: (y + 3) * CELL + .5 };
      F.lights = F.lights.filter(l => !(l.k === 'torch' && Math.abs(l.x - F.down.x) < 2.2 && Math.abs(l.z - y * CELL) < 1)); lamp('deep', F.down.x, (y + 1.2) * CELL, -.6);
      for (const [a, b] of [[1, 5], [5, 5], [5, 1]]) { put(PILLAR, C(q.x + a), C(q.y + b), .62); hold(q.x + a, q.y + b); } fire(C(q.x + 1), C(q.y + 3)); fire(C(q.x + 4.6), C(q.y + 3)); put(STATUE, C(q.x + 5) + .3, C(q.y) - .3, .6);
      for (let b = 0; b < 6; b++) for (let a = 0; a < 7; a++) if (a < 6 && a > 0 && b < 5) hold(q.x + a, q.y + b);
    } else if (q.boss) {
      for (const [a, b] of [[2, 2], [7, 2], [2, 7], [7, 7]]) { put(PILLAR, C(q.x + a), C(q.y + b), .72); hold(q.x + a, q.y + b); }
      for (const [a, b] of ice ? [[1, 1], [8, 1], [1, 8], [8, 8]] : [[1, 1], [8, 1], [1, 8]]) { fire(C(q.x + a), C(q.y + b)); hold(q.x + a, q.y + b); }
      if (ice) { for (const [a, b] of [[3.6, .1], [5.4, .1]]) put('banner', C(q.x + a), C(q.y + b), .45); for (const [a, b] of [[.1, 3.6], [.1, 5.4]]) put('banner', C(q.x + a), C(q.y + b), .45, { a: Math.PI / 2 }); }
    } else {
      if (q.w >= 6 && q.h >= 6) for (const [a, b] of [[1, 1], [q.w - 2, 1], [1, q.h - 2], [q.w - 2, q.h - 2]]) if (!inHall(q.x + a, q.y + b)) { put(PILLAR, C(q.x + a), C(q.y + b), .62); hold(q.x + a, q.y + b); }
      const x = C(m[0]) - 1, z = C(m[1]) - 1, o = { a: Math.PI / 4 }; if (['chest', 'altar', 'valve', 'bowl', 'sbell', 'chain'].includes(q.role)) { put(q.role, x, z, { chest: .75, altar: .85, valve: .8, bowl: .75, sbell: .9, chain: .95 }[q.role], q.role === 'sbell' ? { ...o, hp: 1 } : q.role === 'chain' ? { ...o, hp: 4 } : o); if (q.role === 'altar') lamp('altar', x, z, 1.2); }
      if (q.role || q === rooms[0]) for (const [a, b] of [[0, 0], [-1, 0], [0, -1], [-1, -1]]) hold(m[0] + a, m[1] + b);
      if (q.role === 'start') for (let b = -1; b < 2; b++) for (let a = -1; a < 2; a++) hold(m[0] + a, m[1] + b);
    }
    // 물길: 방의 가장자리를 따라 한두 칸 너비로. 드나드는 곳은 다리처럼 비움
    if (hot) flows(q, m, taken, cells);
    else if (!ice) {
      const sides = q.boss ? [0, 1, 2, 3] : [0, 1, 2, 3].sort(() => r() - .5).slice(0, q.w * q.h > 29 || r() < .45 ? 2 : 1);
      for (const s of sides) { const wide = !q.boss && (s & 1 ? q.w : q.h) > 5 && r() < .55 ? 2 : 1, long = s & 1 ? q.h : q.w, a0 = q.boss ? 2 : r() * 2 | 0, a1 = long - 1 - (q.boss ? 2 : r() * 2 | 0); for (let i = a0; i <= a1; i++) for (let k = 0; k < wide; k++) { const [x, y] = [[q.x + i, q.y + k], [q.x + k, q.y + i], [q.x + i, y1 - k], [x1 - k, q.y + i]][s]; if (!busy(x, y) && !inHall(x, y) && !byGate(x, y) && g[at(x, y)] === q.id) pool[at(x, y)] = 1; } }
      for (const [x, y] of cells) if (pool[at(x, y)] && ![[1, 0], [-1, 0], [0, 1], [0, -1]].some(([a, b]) => pool[at(x + a, y + b)])) pool[at(x, y)] = 0;
      const wet = cells.filter(([x, y]) => pool[at(x, y)]); for (const [x, y] of wet) if (!((x + y) % 2)) lamp('pool', C(x), C(y), .5);
      if (!q.boss && wet.length > 3 && r() < .4) { const [x, y] = pick(r, wet); put('boat', C(x), C(y), .9, { a: r() * 6 }); }
      const bank = cells.filter(([x, y]) => !pool[at(x, y)] && [[1, 0], [-1, 0], [0, 1], [0, -1]].some(([a, b]) => pool[at(x + a, y + b)] || !open(x + a, y + b)));
      for (let i = q.boss ? 4 : R(1, 3); i > 0; i--) { const s = use(bank); if (s) { const x = C(s[0]) + (r() - .5) * .9, z = C(s[1]) + (r() - .5) * .9; put('shroom', x, z, .42, { a: r() * 6, s: .75 + r() * .5 }); lamp('shroom', x, z, .8); } }
    }
    if (q.boss) continue;
    const edge = cells.filter(([x, y]) => x === q.x || y === q.y || x === x1 || y === y1), far = edge.filter(([x, y]) => x === q.x || y === q.y);
    if (ice) for (let i = R(1, 2); i > 0; i--) { const s = use(far); if (s) { const w = s[0] === q.x && s[1] !== q.y; put('banner', C(s[0]) - (w ? .55 : 0), C(s[1]) - (w ? 0 : .55), .4, { a: w ? Math.PI / 2 : 0 }); } }
    if (r() < .5) { const s = use(far); if (s) put(STATUE, C(s[0]) - .3, C(s[1]) - .3, .6, { a: ice ? s[0] === q.x ? Math.PI / 2 : 0 : r() * 6 }); }
    if (hot) {
      if (r() < .6) { const l = far.filter(([x, y]) => (y === q.y) !== (x === q.x) && !busy(x, y) && !pool[at(x, y)]), s = use(l); if (s) { const w = s[0] === q.x, x = C(s[0]) - (w ? .1 : 0), z = C(s[1]) - (w ? 0 : .1); put('kiln', x, z, 1.05, { a: w ? Math.PI / 2 : 0 }); lamp('kiln', x + (w ? 1.15 : 0), z + (w ? 0 : 1.15), .8); } }
      for (let i = R(1, 2); i > 0; i--) { const s = use(edge); if (s) put(pick(r, ['mould', 'ore', SIDE]), C(s[0]), C(s[1]), .8, { a: r() * 6, s: .85 + r() * .3 }); }
    }
    if (ice) for (let i = R(1, 2); i > 0; i--) { const s = use(edge); if (s) put(r() < .5 ? SIDE : 'snow', C(s[0]), C(s[1]), .7, { a: r() * 6, s: .8 + r() * .4 }); }
    for (let i = R(1, 3); i > 0; i--) { const s = use(edge); if (s) for (let j = R(1, 3); j > 0; j--) put('urn', C(s[0]) + (r() - .5) * 1.2, C(s[1]) + (r() - .5) * 1.2, .34, { a: r() * 6, hp: 1 }); }
    if (r() < .4) { const s = use(edge); if (s) put('rubble', C(s[0]), C(s[1]), .7, { a: r() * 6 }); }
    if (q.role !== 'bowl' && r() < (ice ? .75 : .25)) { const s = use(cells); if (s) fire(C(s[0]), C(s[1])); }
  }
  // 괴물 무리: 방마다 어울리는 떼
  const clear = (x, z, m) => F.props.every(p => p.flat || Math.hypot(p.x - x, p.z - z) > p.r + m), spawn = (q, k, o) => { for (let i = 0; i < 40; i++) { const x = (q.x + .7 + r() * (q.w - 1.4)) * CELL, z = (q.y + .7 + r() * (q.h - 1.4)) * CELL; if (clear(x, z, .7) && F.foes.every(f => Math.hypot(f.x - x, f.z - z) > 1.1)) { F.foes.push({ k, x, z, room: q.id, hard: q.hard, ...o }); return; } } };
  const PACK = hot ? { mix: ['imp', 'ringer', 'golem', 'imp', 'imp', 'ringer', 'imp'], one: ['imp', 'imp', 'imp', 'ringer', 'imp', 'imp'], two: ['golem', 'imp', 'ringer', 'golem', 'imp'] } : ice ? { mix: ['fknight', 'wolf', 'farch', 'wolf', 'fknight', 'farch', 'wolf'], one: ['wolf', 'wolf', 'wolf', 'wolf', 'wolf', 'farch'], two: ['fknight', 'farch', 'fknight', 'farch', 'fknight'] } : { mix: ['drown', 'crab', 'hag', 'drown', 'crab', 'drown', 'hag'], one: ['crab', 'crab', 'crab', 'crab', 'hag', 'crab'], two: ['drown', 'drown', 'hag', 'drown', 'drown', 'drown'] };
  for (const q of rest) {
    const L = PACK[pick(r, ['mix', 'one', 'two', 'mix'])], big = Math.min(L.length, 4 + (q.w * q.h > 30 ? 1 : 0) + (r() * 2 | 0)) - (q.role ? 1 : 0); for (let i = 0; i < big; i++) spawn(q, L[i]);
    if (q.role === 'key') spawn(q, kind.keeper[1], { elite: 'key' }); if (q.role === 'chest') spawn(q, pick(r, ice ? ['fknight', 'farch'] : hot ? ['golem', 'imp'] : ['drown', 'crab']), { elite: 'guard' });
  }
  const plain = rest.filter(q => !['key', 'chest'].includes(q.role)).sort((a, b) => b.hard - a.hard);
  for (let i = 0; i < (kind.pit ? 1 : 2) && plain[i]; i++) { const m = ['fast', ice ? 'cold' : hot ? 'fire' : 'wet', 'tough', 'volt'], mods = []; for (let k = 0; k < 2 - i; k++) mods.push(m.splice(r() * m.length | 0, 1)[0]); spawn(plain[i], pick(r, ice ? ['fknight', 'wolf', 'farch'] : hot ? ['imp', 'golem', 'ringer'] : ['drown', 'crab', 'hag']), { elite: 'champ', mods }); }
  if (last) F.foes.push({ k: ice ? 'lord' : hot ? 'master' : 'mother', boss: 1, x: (boss.x + 5) * CELL, z: (boss.y + 5) * CELL, room: 9 });
  else { F.foes.push({ k: kind.guard[1], x: F.down.x + 1, z: F.down.z + 3, room: 9, elite: 'stairs', hard: 1 }); for (const [a, b] of [[-2.6, 4], [4, 4.4], [1.4, 5.4]]) { const x = F.down.x + a, z = F.down.z + b; if (clear(x, z, .5)) F.foes.push({ k: ice ? 'wolf' : hot ? 'imp' : 'crab', x, z, room: 9, hard: 1 }); } }
  F.rooms.forEach(q => { q.id = q.id || 9; }); F.total = F.foes.length;

  /* 용암 줄기: 방을 가로질러 흐름. 드나드는 곳에는 쇠다리가 놓임
     작은 종의 층은 방마다 한 줄기(다리 하나), 다른 층은 한 줄기의 반씩 번갈아 뜨거워져서 늘 식은 쪽으로 건널 수 있음 */
  function flows(q, m, taken, cells) {
    const L = pool, x1 = q.x + q.w - 1, y1 = q.y + q.h - 1, core = (x, y) => (q.role || q === rooms[0]) && x >= m[0] - 1 && x <= m[0] && y >= m[1] - 1 && y <= m[1], keep = (x, y) => taken.add(x + ',' + y);
    if (q.boss && last) {                                                              // 대장의 방: 가로 두 줄(3)과 세로 두 줄(4). 가운데는 늘 비어 있음
      for (let i = 0; i < q.w; i++) if (i !== 4 && i !== 5) for (const k of [3, 6]) for (const [x, y, v] of [[q.x + k, q.y + i, 4], [q.x + i, q.y + k, 3]]) if (!byGate(x, y) && !inHall(x, y)) { L[at(x, y)] = v; keep(x, y); }
      return;
    }
    if (q.boss) { for (let i = 0; i < 7; i++) for (const [x, y] of [[x1, q.y + i], [q.x + i, y1]]) if (!byGate(x, y) && !inHall(x, y) && !taken.has(x + ',' + y)) { L[at(x, y)] = 4; keep(x, y); } return; }
    if (q.role === 'start') return;
    const line = hor => { const out = []; for (let k = 1; k < (hor ? q.h : q.w) - 1; k++) { let ok = true; for (let i = 0; i < (hor ? q.w : q.h); i++) if (core(hor ? q.x + i : q.x + k, hor ? q.y + k : q.y + i)) ok = false; if (ok) out.push(k); } return out; };
    let hor = r() < .5, ks = line(hor); if (!ks.length) { hor = !hor; ks = line(hor); } if (!ks.length) return;
    const k = pick(r, ks), n = hor ? q.w : q.h, own = 1 + (q.id - 1) % 3, turns = kind.way !== 'sbell', cut = turns ? R(2, n - 2) : -1, first = r() < .5 ? 1 : 2, spots = [];
    for (let i = 0; i < n; i++) { const x = hor ? q.x + i : q.x + k, y = hor ? q.y + k : q.y + i, c = at(x, y); L[c] = turns ? (i < cut ? first : 3 - first) : own; if (inHall(x, y)) span[c] = hor ? 2 : 1; else if (!taken.has(x + ',' + y)) spots.push(c); keep(x, y); }
    if (!turns && spots.length && !cells.some(([x, y]) => span[at(x, y)])) span[pick(r, spots)] = hor ? 2 : 1;
  }
}

/* ───────── 마을: 무너진 대성당의 마당. 가운데 모닥불, 왼쪽 대장장이, 오른쪽 상인, 뒤로 납골당으로 내려가는 계단 ───────── */
/* free: 마지막 대장을 쓰러뜨린 뒤. 새벽이 밝고(dawn), 나락으로 내려가는 구멍이 열림 */
export function makeTown(free) {
  const W = 26, H = 26, g = new Uint8Array(W * H), F = { town: true, W, H, g, rooms: [], gate: [], props: [], lights: [], foes: [], start: [24.4, 24.4], total: 0 }, put = (k, x, z, r, o = {}) => { F.props.push({ k, x, z, r, a: 0, ...o }); };
  for (let y = 8; y < 24; y++) for (let x = 8; x < 24; x++) g[y * W + x] = x < 16 && y < 16 ? 1 : 200;
  for (const [x, y] of [[8, 8], [9, 8], [8, 9], [9, 9]]) g[y * W + x] = 201;
  F.pit = { x: 16, z: 16, w: 4, l: 4 }; F.down = { x: 18, z: 20.7 };
  F.rails = [[32, 16, 32.5, 21.4], [32, 25.6, 32.5, 32.5], [16, 32, 20.6, 32.5], [26.2, 32, 32.5, 32.5]];                 // 가까운 쪽은 낮은 난간 (사이는 트인 곳)
  put('fire', 23, 23, .95); F.lights.push({ k: 'fire', x: 23, z: 23, y: 1, c: 0 }); F.lights.push({ k: 'deep', x: 18, z: 18, y: -.5, c: 2 });
  put('forge', 17.4, 26.6, 1.15, { a: 1.35 }); F.lights.push({ k: 'coal', x: 18.6, z: 26.4, y: .7, c: 1, flat: 1 }); put('anvil', 20.3, 26.9, .55, { a: .5 }); put('rack', 17.2, 23.4, .8, { a: 1.5 }); put('barrel', 17.1, 29, .42); put('barrel', 18, 29.5, .42, { a: 2 }); put('crate', 17.2, 30.6, .5, { a: .4 });
  put('wagon', 27.4, 17.9, 1.55, { a: 0, l: 1 }); put('stall', 26.6, 21, .85, { a: .35 }); put('crate', 30.3, 17.2, .5, { a: .3 }); put('crate', 30.9, 18.3, .5, { a: 1 }); put('barrel', 23.7, 17.1, .42);
  put('trunk', 29.3, 24.6, .9, { a: -1.1 }); put('tent', 20.4, 30.4, 1.5, { a: 2.2 }); put('tent', 30.4, 28.6, 1.5, { a: 3.9 });
  for (const [x, z] of [[21.6, 17.2], [30.8, 21.6], [17.2, 21.6], [24.6, 30.9]]) { put('lamp', x, z, .22); F.lights.push({ k: 'lamp', x: x + .35, z: z + .1, y: 2.1, c: 0, flat: 1 }); }
  for (const [x, z, a, s] of [[35, 18, .3, 1], [37, 21, -.2, .9], [35.4, 24, .1, 1.1], [38, 26, .5, 1], [35, 29.4, -.4, .95], [18, 35.2, 1.2, 1], [21.4, 37, 1.5, .9], [25, 35.4, 1.3, 1.1], [28.6, 37.4, 1.7, 1], [33.4, 35.6, .8, 1]]) put('grave', x, z, .4, { a, s });
  for (const [x, z, a, s] of [[39, 17.4, 1, 1], [36.6, 34.6, 2.4, 1.15], [17.6, 39, 4, 1.05]]) put('tree', x, z, .5, { a, s });
  for (const [x, z] of [[33.6, 22.6], [23.4, 33.8]]) put('rubble', x, z, .7, { a: x });
  F.people = [{ k: 'smith', n: '대장장이 도윤', x: 19.3, z: 25.7, a: .75, at: [20.6, 25] }, { k: 'trader', n: '상인 미루', x: 25.5, z: 19.6, a: .7, at: [25.1, 21.4] }, { k: 'trunk', n: '창고', x: 29.3, z: 24.6, a: 0, at: [27.8, 25], h: 1.5 }, { k: 'down', n: '아래로', x: 18, z: 19.6, a: 0, at: [18, 20.9], h: 1.9 }];
  put('person', 19.3, 25.7, .45); put('person', 25.5, 19.6, .45);
  if (free) { F.dawn = true; put('pit', 27.2, 28.9, 1.25); F.lights.push({ k: 'abyss', x: 27.2, z: 28.9, y: 1.1, c: 2 }); F.people.push({ k: 'abyss', n: '끝없는 나락', x: 27.2, z: 28.9, a: 0, at: [26.3, 27.2], h: 1.7 }); }
  return F;
}
