// 납골당 시안의 규칙: 장비, 능력 셈, 층 만들기. 화면을 모르는 순수한 코드 (자동으로 노는 시험이 함께 씀)
export const CELL = 2;                                   // 한 칸 2m
export const RAR = ['일반', '마법', '희귀', '전설'];
export const rng = seed => () => { seed = seed + 0x6D2B79F5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
const pick = (r, a) => a[r() * a.length | 0], clamp = (v, a, b) => v < a ? a : v > b ? b : v;

// ── 장비 ─────────────────────────────────────────────
export const SLOTS = { weapon: '무기', shield: '방패', helm: '투구', armor: '갑옷', glove: '장갑', boots: '장화', ring: '반지', amulet: '목걸이' };
// 이름, 그림, (무기) 공격력·빠르기·닿는 거리·손에 든 모습, (방어구) 방어도. 뒤로 갈수록 깊은 곳에서 나옴
const BASE = {
  weapon: [
    { kind: 'sword', n: '장검', i: 'sword1', look: 'sword', d: [9, 14], sp: 1, reach: 2.4 }, { kind: 'axe', n: '전투 도끼', i: 'axe1', look: 'axe', d: [11, 18], sp: .86, reach: 2.7 }, { kind: 'hammer', n: '전쟁 망치', i: 'hammer1', look: 'hammer', d: [14, 21], sp: .74, reach: 2.4 },
    { kind: 'sword', n: '기사의 검', i: 'sword2', look: 'sword', d: [11, 16], sp: 1, reach: 2.5, lv: 4 }, { kind: 'axe', n: '큰도끼', i: 'axe', look: 'axe', d: [13, 22], sp: .86, reach: 2.8, lv: 4 }],
  shield: [{ n: '나무 방패', i: 'shield1', a: 14 }, { n: '사자 방패', i: 'shield', a: 22, lv: 4 }],
  helm: [{ n: '쇠모자', i: 'helm1', a: 10 }, { n: '뿔투구', i: 'helm', a: 16, lv: 4 }],
  armor: [{ n: '가죽 갑옷', i: 'armor1', a: 18 }, { n: '쇠가슴받이', i: 'armor', a: 28, lv: 4 }],
  glove: [{ n: '가죽 장갑', i: 'glove1', a: 7 }, { n: '쇠장갑', i: 'glove', a: 11, lv: 4 }],
  boots: [{ n: '가죽 장화', i: 'boots1', a: 7 }, { n: '쇠장화', i: 'boots', a: 11, lv: 4 }],
  ring: [{ n: '은반지', i: 'ring1' }, { n: '홍옥 반지', i: 'ring', lv: 3 }],
  amulet: [{ n: '청동 목걸이', i: 'amulet1' }, { n: '푸른 목걸이', i: 'amulet', lv: 3 }],
};
// 능력: [이름, 뒤에 붙는 말, 1레벨의 낮은 값, 높은 값, 레벨마다 커지는 비율, 앞에 붙는 이름]
export const AFF = {
  ed: ['공격력', '%', 8, 18, .05, '날선'], as: ['공격 속도', '%', 5, 11, .02, '재빠른'], cc: ['치명타 확률', '%', 3, 7, .02, '매서운'], cd: ['치명타 피해', '%', 12, 26, .04, '무자비한'], fire: ['불 피해', '', 2, 5, .2, '불타는'],
  hp: ['생명력', '', 12, 26, .16, '굳건한'], hpr: ['초당 생명력', '', 1, 2, .15, '아무는'], arm: ['방어도', '', 6, 13, .16, '단단한'], mp: ['마나', '', 8, 16, .08, '깊은'], mpr: ['마나 회복', '%', 10, 24, .04, '맑은'],
  ms: ['이동 속도', '%', 5, 10, .01, '날랜'], loh: ['처치하면 생명력', '', 2, 4, .16, '굶주린'], gf: ['금화', '%', 15, 40, .04, '욕심 많은'], s0: ['회오리 베기 피해', '%', 10, 22, .04, '휘도는'], s1: ['불꽃 가르기 피해', '%', 10, 22, .04, '타오르는'], s2: ['도약 강타 피해', '%', 10, 22, .04, '내리찍는'],
};
const POOL = {
  weapon: 'ed as cc cd fire loh s0 s1 s2', shield: 'hp arm hpr mp s2', helm: 'hp arm cc mpr s0', armor: 'hp arm hpr loh mp', glove: 'ed as cc cd arm', boots: 'ms hp arm mpr', ring: 'ed cc cd fire loh gf mpr', amulet: 's0 s1 s2 cd mp hp ed',
};
// 전설: 기술이 달라지는 특별한 힘
export const UNIQ = {
  ember: { slot: 'weapon', n: '잿불의 장검', i: 'sword', look: 'ember', kind: 'sword', d: [13, 19], sp: 1.04, reach: 2.6, aff: ['fire', 's0', 'as'], say: '회오리 베기가 지나간 자리에 불길이 남아요' },
  bell: { slot: 'weapon', n: '종탑의 망치', i: 'hammer2', look: 'hammer', kind: 'hammer', d: [18, 26], sp: .78, reach: 2.6, aff: ['s2', 'cd', 'ed'], say: '도약 강타 뒤에 종소리가 한 번 더 내리쳐요' },
  butcher: { slot: 'weapon', n: '도살자의 큰도끼', i: 'axe', look: 'axe', kind: 'axe', d: [15, 25], sp: .9, reach: 3, aff: ['cc', 'cd', 'loh'], say: '치명타가 둘레의 적에게도 절반만큼 튀어요' },
  crow: { slot: 'boots', n: '까마귀 장화', i: 'boots2', a: 14, aff: ['ms', 'hp', 'mpr'], say: '구르면 지나온 자리의 적을 베어요' },
  skull: { slot: 'ring', n: '핏빛 해골 반지', i: 'ring2', aff: ['ed', 'loh', 'cc'], say: '적을 쓰러뜨리면 생명력을 4% 되찾아요' },
  eye: { slot: 'amulet', n: '호박 눈 목걸이', i: 'amulet2', aff: ['s1', 'mp', 'cd'], say: '불꽃 가르기가 세 갈래로 나가요' },
  crack: { slot: 'shield', n: '금이 간 방패', i: 'shield2', a: 28, aff: ['hp', 'arm', 'hpr'], say: '맞으면 다섯에 한 번 불꽃이 터져요' },
  dome: { slot: 'helm', n: '대성당의 투구', i: 'helm2', a: 20, aff: ['hp', 'arm', 'cc'], say: '물약을 마시면 3초 동안 다치지 않아요' },
  claw: { slot: 'glove', n: '까마귀 발톱', i: 'glove2', a: 14, aff: ['as', 'cc', 'ed'], say: '때릴 때마다 빨라져요 (열 번까지, 한 번에 3%)' },
  black: { slot: 'armor', n: '검은 맹세 갑옷', i: 'armor2', a: 36, aff: ['hp', 'arm', 'loh'], say: '생명력이 셋에 하나 아래면 받는 피해가 절반이에요' },
};
let nextId = 1;
export const newId = n => { if (n) nextId = Math.max(nextId, n + 1); return nextId++; };
const roll = (r, k, lv, top = 0) => { const [, , a, b, g] = AFF[k]; return Math.max(1, Math.round((a + (b - a) * (top + (1 - top) * r())) * (1 + g * (lv - 1)))); };

export function makeItem(r, lv, { rar, slot, uniq } = {}) {
  if (rar == null) { const q = r(); rar = q < .02 ? 3 : q < .17 ? 2 : q < .62 ? 1 : 0; }
  if (rar === 3 && !uniq) uniq = pick(r, Object.keys(UNIQ).filter(k => !slot || UNIQ[k].slot === slot));
  if (uniq) {
    const u = UNIQ[uniq], it = { id: newId(), slot: u.slot, u: uniq, n: u.n, i: u.i, rar: 3, lv, aff: u.aff.map(k => [k, roll(r, k, lv, .5)]) };
    return dress(it, u, lv, 1);
  }
  slot = slot || pick(r, ['weapon', 'weapon', 'weapon', 'shield', 'helm', 'armor', 'glove', 'boots', 'ring', 'amulet']);
  if (!rar && (slot === 'ring' || slot === 'amulet')) rar = 1;                    // 장신구는 능력이 없으면 쓸모가 없음
  const b = pick(r, BASE[slot].filter(x => (x.lv || 1) <= lv)), keys = POOL[slot].split(' '), aff = [];
  for (let n = [0, 1 + (r() < .5), 3 + (r() < .35)][rar]; n > 0 && keys.length; n--) { const k = keys.splice(r() * keys.length | 0, 1)[0]; aff.push([k, roll(r, k, lv)]); }
  const it = { id: newId(), slot, n: (aff.length ? AFF[aff[0][0]][5] + ' ' : '') + b.n, i: b.i, rar, lv, aff };
  return dress(it, b, lv, .92 + .16 * r());
}
function dress(it, b, lv, q) {
  const g = 1 + .15 * (lv - 1);
  if (b.d) Object.assign(it, { min: Math.round(b.d[0] * g * q), max: Math.round(b.d[1] * g * q), sp: b.sp, reach: b.reach, look: b.look, kind: b.kind });
  if (b.a) it.arm = Math.round(b.a * g * q);
  return it;
}
export const startGear = () => ({ weapon: { id: newId(), slot: 'weapon', n: '낡은 장검', i: 'sword1', rar: 0, lv: 1, aff: [], min: 7, max: 11, sp: 1, reach: 2.4, look: 'sword', kind: 'sword' } });
export const priceOf = it => Math.round((4 + it.lv * 3) * [1, 2.5, 6, 18][it.rar]);
export const forgeCost = it => Math.round((25 + it.lv * 10) * (1 + (it.up || 0)) * [1, 1.2, 1.6, 2][it.rar]);
const upped = (v, it) => Math.round(v * (1 + .08 * (it.up || 0)));

// ── 주인공의 능력 ─────────────────────────────────────
export const SKILLS = [
  { n: '회오리 베기', mp: 18, cd: 0, say: '돌면서 둘레의 적을 거듭 베어요. 도는 동안 움직일 수 있어요', at3: '도는 시간이 길어져요', mul: .75 },
  { n: '불꽃 가르기', mp: 14, cd: 0, say: '앞으로 불꽃 칼날을 날려 적을 꿰뚫어요', at3: '맞은 적이 한동안 불타요', mul: 1.7 },
  { n: '도약 강타', mp: 10, cd: 6, say: '뛰어올라 내리찍어요. 둘레의 적이 잠시 못 움직여요', at3: '떨어진 자리에 불길이 남아요', mul: 2.6 },
  { n: '강철 피부', passive: 1, say: '생명력과 방어도가 단계마다 8% 늘어요' },
  { n: '싸움의 열기', passive: 1, say: '공격 속도와 치명타 확률이 단계마다 4% 늘어요' },
];
export const MAX_RANK = 5;
export const xpNeed = lv => Math.round(55 * Math.pow(1.42, lv - 1));
export function statsOf(h) {
  const s = { ed: 0, as: 0, cc: 5, cd: 50, fire: 0, hp: 0, hpr: .6, arm: 8, mp: 0, mpr: 0, ms: 0, loh: 0, gf: 0, s0: 0, s1: 0, s2: 0 }, u = new Set(), w = h.gear.weapon;
  for (const it of Object.values(h.gear)) if (it) { it.aff.forEach(([k, v]) => { s[k] += v; }); if (it.arm) s.arm += upped(it.arm, it); if (it.u) u.add(it.u); }
  const lv = h.lv, st = h.rank[3] * .08, heat = h.rank[4] * 4, grow = 1 + .07 * (lv - 1);
  const o = { u, look: w ? w.look : 'sword', kind: w ? w.kind : 'sword', shield: !!h.gear.shield, reach: w ? w.reach : 2.2 };
  o.min = (w ? upped(w.min, w) : 3) * grow * (1 + s.ed / 100) + s.fire; o.max = (w ? upped(w.max, w) : 5) * grow * (1 + s.ed / 100) + s.fire;
  o.as = (w ? w.sp : 1) * (1 + (s.as + heat) / 100); o.cc = Math.min(75, s.cc + heat) / 100; o.cd = 1 + s.cd / 100;
  o.hp = Math.round((120 + 12 * (lv - 1) + s.hp) * (1 + st)); o.arm = Math.round(s.arm * (1 + st)); o.hpr = s.hpr; o.mp = 60 + 4 * (lv - 1) + s.mp; o.mpr = 3.2 * (1 + s.mpr / 100);
  o.ms = 4.7 * (1 + Math.min(40, s.ms) / 100); o.loh = s.loh; o.gf = 1 + s.gf / 100; o.fire = s.fire; o.cut = o.arm / (o.arm + 70 + 14 * lv); o.sk = [0, 1, 2].map(i => 1 + s['s' + i] / 100);
  // 전투력: 때리는 힘과 버티는 힘을 하나로 (장비를 견줄 때 씀)
  const dps = (o.min + o.max) / 2 * o.as * (1 + o.cc * (o.cd - 1)) * (1 + (s.s0 + s.s1 + s.s2) / 100 * .25) * (1 + u.size * .06), ehp = o.hp / (1 - o.cut) * (1 + (s.loh + s.hpr * 3) / 100) * (1 + s.ms / 220);
  o.power = Math.round(Math.sqrt(dps * ehp) * 1.4 + s.mp * .15 + s.mpr * .12);
  return o;
}
// 이 장비로 바꾸면 전투력이 얼마나 달라지는지
export const gain = (h, it) => statsOf({ ...h, gear: { ...h.gear, [it.slot]: it } }).power - statsOf(h).power;

// ── 층 만들기 ─────────────────────────────────────────
// 카메라는 +x·+z 쪽에서 내려다봄. 그래서 바닥의 -x·-z 쪽 벽(먼 벽)은 높고, 앞을 가리는 가까운 벽은 낮음
export function makeFloor(seed, depth = 1) {
  for (let k = 0; k < 400; k++) { const f = tryFloor(rng(seed * 7919 + k * 104729), depth); if (f) { f.seed = seed; f.depth = depth; return f; } }
  throw new Error('층을 만들지 못함');
}
function tryFloor(r, depth) {
  const W = 46, H = 46, g = new Uint8Array(W * H), rooms = [], at = (x, y) => y * W + x, R = (a, b) => a + (r() * (b - a + 1) | 0);
  const clash = (q, m) => rooms.some(o => q.x < o.x + o.w + m && q.x + q.w + m > o.x && q.y < o.y + o.h + m && q.y + q.h + m > o.y);
  const fill = (x0, y0, w, h, v) => { for (let y = y0; y < y0 + h; y++) for (let x = x0; x < x0 + w; x++) if (!g[at(x, y)]) g[at(x, y)] = v; };
  for (let t = 0; t < 260 && rooms.length < 8; t++) { const w = R(4, 7), h = R(4, 7), q = { x: R(2, W - w - 3), y: R(2, H - h - 3), w, h }; if (!clash(q, 2)) rooms.push(q); }
  if (rooms.length < 8) return null;
  let boss = null; for (let t = 0; t < 200 && !boss; t++) { const q = { x: R(2, W - 13), y: R(2, H - 13), w: 10, h: 10 }; if (!clash(q, 3)) boss = q; }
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
  // 첫 방은 대장에게서 가장 먼 방, 열쇠지기는 첫 방에서 먼 방
  const byBoss = rooms.slice().sort((a, b) => far(b, boss) - far(a, boss)), start = byBoss[0], rest = rooms.filter(q => q !== start).sort((a, b) => far(b, start) - far(a, start));
  rest.forEach((q, i) => { q.hard = 1 - i / (rest.length - 1); }); start.role = 'start'; rest[r() * 2 | 0].role = 'key'; const free = rest.filter(q => !q.role); pick(r, free).role = 'chest'; pick(r, free.filter(q => !q.role)).role = 'altar'; rooms.push(boss); boss.role = 'boss';
  const F = { W, H, g, rooms, gate, start: mid(start).map(v => v * CELL), props: [], lights: [], foes: [] }, open = (x, y) => x >= 0 && y >= 0 && x < W && y < H && g[at(x, y)] > 0;
  const inHall = (x, y) => [[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1], [-1, -1], [1, -1], [-1, 1]].some(([a, b]) => open(x + a, y + b) && g[at(x + a, y + b)] === 250);
  const taken = new Set(), put = (k, x, z, rad, o = {}) => { F.props.push({ k, x, z, r: rad, a: 0, ...o }); };
  const C = v => (v + .5) * CELL;
  // 벽에 거는 횃불: 먼 벽(-z, -x 쪽)에만. 화면에 보이는 벽이라서
  for (const q of rooms) {
    const n = q.boss ? 4 : 3;
    for (let x = q.x + 1; x < q.x + q.w - 1; x += n) if (!open(x, q.y - 1)) F.lights.push({ k: 'torch', x: C(x), z: q.y * CELL + .28, y: 1.9, a: 0, c: 0 });
    for (let y = q.y + 1; y < q.y + q.h - 1; y += n) if (!open(q.x - 1, y)) F.lights.push({ k: 'torch', x: q.x * CELL + .28, z: C(y), y: 1.9, a: Math.PI / 2, c: 0 });
    const spots = []; for (let y = q.y; y < q.y + q.h; y++) for (let x = q.x; x < q.x + q.w; x++) if (!inHall(x, y)) spots.push([x, y]);
    const edge = spots.filter(([x, y]) => x === q.x || y === q.y || x === q.x + q.w - 1 || y === q.y + q.h - 1), use = l => { for (let i = 0; i < 12; i++) { const s = pick(r, l); if (s && !taken.has(s + '')) { taken.add(s + ''); return s; } } return null; };
    if (q.boss) {
      for (const [a, b] of [[2, 2], [7, 2], [2, 7], [7, 7]]) { put('pillar', C(q.x + a), C(q.y + b), .72); taken.add([q.x + a, q.y + b] + ''); }
      for (const [a, b] of [[4.5, .6], [.6, 4.5]]) { const x = (q.x + a + .5) * CELL, z = (q.y + b) * CELL; put('statue', x, z, .8, { a: a > b ? 0 : Math.PI / 2 }); }
      for (const [a, b] of [[1, 1], [8, 1], [1, 8]]) { const x = C(q.x + a), z = C(q.y + b); put('brazier', x, z, .5); F.lights.push({ k: 'coal', x, z, y: 1.1, c: 1 }); }
      continue;
    }
    if (q.w >= 6 && q.h >= 6) for (const [a, b] of [[1, 1], [q.w - 2, 1], [1, q.h - 2], [q.w - 2, q.h - 2]]) if (!inHall(q.x + a, q.y + b)) { put('pillar', C(q.x + a), C(q.y + b), .62); taken.add([q.x + a, q.y + b] + ''); }
    if (q.role === 'chest') { put('chest', C(mid(q)[0]) - 1, C(mid(q)[1]) - 1, .75, { a: Math.PI / 4 }); taken.add(mid(q) + ''); }
    if (q.role === 'altar') { put('altar', C(mid(q)[0]) - 1, C(mid(q)[1]) - 1, .85, { a: Math.PI / 4 }); F.lights.push({ k: 'altar', x: C(mid(q)[0]) - 1, z: C(mid(q)[1]) - 1, y: 1.2, c: 2 }); taken.add(mid(q) + ''); }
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
  let n = 0;
  for (const q of rest) {
    n++; const big = Math.min(8, 3 + (q.w * q.h > 30 ? 2 : 1) + (depth > 1 ? 1 : 0) + (r() * 2 | 0)), kind = q.role === 'altar' ? 'skel' : pick(r, ['mix', 'skel', 'ghoul', 'mix']);
    for (let i = 0; i < big - (q.role ? 1 : 0); i++) spawn(q, kind === 'skel' ? (i === 3 ? 'cult' : 'skel') : kind === 'ghoul' ? 'ghoul' : i % 3 === 1 ? 'ghoul' : i % 3 === 2 && i < 6 ? 'cult' : 'skel');
    if (q.role === 'key') spawn(q, 'skel', { elite: 'key' }); if (q.role === 'chest') spawn(q, r() < .5 ? 'cult' : 'ghoul', { elite: 'guard' });
  }
  F.foes.push({ k: 'boss', x: (boss.x + 5) * CELL, z: (boss.y + 5) * CELL, room: 9 });
  F.rooms.forEach(q => { q.id = q.id || 9; }); F.total = F.foes.length;
  return F;
}
export { clamp, pick };
