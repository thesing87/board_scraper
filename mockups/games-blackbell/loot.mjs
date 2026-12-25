// 떨어진 장비를 사람이 모두 주울 수 있는지, 주인공이 틈에 끼어 갇히는 일이 있는지: 로봇이 40초 동안 여러 층을 놀며 잼. node loot.mjs <씨앗 시작>
import { Sim } from '../../app/static/blackbell-sim.js'; import { freshHero, rng, CELL, FLOORS } from '../../app/static/blackbell-rules.js'; import { closed } from '../../app/static/blackbell-map.js'; import { Bot, shop } from './bot.js';
const base = +process.argv[2], G = .2, LIMIT = 40000, t0 = Date.now();
function grid(S) {
  const F = S.F, r = S.p.r || .45, W = Math.ceil(F.W * CELL / G), H = Math.ceil(F.H * CELL / G), no = new Uint8Array(W * H);
  const gate = (x, y) => !S.open && F.gate.some(g => g[0] === x && g[1] === y);
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) { const X = (x + .5) * G, Z = (y + .5) * G; for (const [a, b] of [[r, 0], [-r, 0], [0, r], [0, -r], [0, 0]]) { const cx = (X + a) / CELL | 0, cy = (Z + b) / CELL | 0; if (cx < 0 || cy < 0 || cx >= F.W || cy >= F.H || closed(F.g[cy * F.W + cx]) || gate(cx, cy)) { no[y * W + x] = 1; break; } } }
  for (const p of F.props) if (!p.flat && !p.hp && !p.gone) { const m = p.r + r * .8, k = Math.ceil(m / G), cx = p.x / G | 0, cy = p.z / G | 0; for (let y = cy - k; y <= cy + k; y++) for (let x = cx - k; x <= cx + k; x++) if (x >= 0 && y >= 0 && x < W && y < H && Math.hypot((x + .5) * G - p.x, (y + .5) * G - p.z) < m - .1) no[y * W + x] = 1; }
  return { no, W, H };
}
function fill(S, x0, z0) {
  const { no, W, H } = grid(S), seen = new Uint8Array(W * H), q = []; const cx = x0 / G | 0, cy = z0 / G | 0;
  for (let y = cy - 2; y <= cy + 2; y++) for (let x = cx - 2; x <= cx + 2; x++) if (!no[y * W + x]) { seen[y * W + x] = 1; q.push(y * W + x); }
  for (let i = 0; i < q.length; i++) for (const v of [1, -1, W, -W]) { const c = q[i] + v; if (!seen[c] && !no[c]) { seen[c] = 1; q.push(c); } }
  return { n: q.length, can: (x, z, d) => { const k = Math.ceil(d / G), ax = x / G | 0, ay = z / G | 0; let best = 99; for (let y = ay - k; y <= ay + k; y++) for (let x2 = ax - k; x2 <= ax + k; x2++) if (seen[y * W + x2]) best = Math.min(best, Math.hypot((x2 + .5) * G - x, (y + .5) * G - z)); return best <= d ? best : 0; } };
}
let floors = 0, items = 0, far = 0, jam = 0, real = 0, trap = 0, freed = 0;
for (let g = base; Date.now() - t0 < LIMIT; g++) { const h = freshHero(), r = rng(g);
  for (let d = 1; d <= FLOORS.length && Date.now() - t0 < LIMIT; d++) { const s = new Sim(h, { depth: d, seed: g * 31 + d }), b = new Bot(s, .5, ['blade', 'fire', 'steel'][g % 3]); let out = ''; floors++;
    const got = [], raw = s.toss.bind(s); s.toss = (x, z, o) => { raw(x, z, o); const q = s.loot.at(-1); if (o.it || o.key) got.push([q.tx, q.tz, o.it ? o.it.rar : 'key']); };
    while (!out) { b.step(1 / 30); s.step(1 / 30); for (const v of s.ev) if (v.e === 'exit' || v.e === 'lose') out = v.e; s.ev.length = 0; if (s.t > 420) out = 'jam'; }
    freed += s.freed || 0; if (s.freed) console.log('되돌림', '층', d, '씨앗', s.seed, s.freed, '번, 옮긴 거리', s.jump.toFixed(2));
    const was = s.open; s.open = true; const A = fill(s, s.F.start ? s.F.start.x ?? s.p.x : s.p.x, s.F.start ? s.F.start.z ?? s.p.z : s.p.z); s.open = was;
    for (const [x, z, k] of got) { items++; if (!A.can(x, z, 1.05)) { far++; console.log('못 줍는 물건', '층', d, '씨앗', s.seed, x.toFixed(1), z.toFixed(1), k); } }
    if (out === 'jam') { jam++;
      const P = s.p, x0 = P.x, z0 = P.z; let esc = 0; for (let k = 0; k < 8; k++) { P.x = x0; P.z = z0; s.fit(P); const a = k * Math.PI / 4; for (let i = 0; i < 60; i++) { s.in.x = Math.sin(a); s.in.z = Math.cos(a); s.in.atk = false; P.hp = s.s.hp; s.step(1 / 30); } if (Math.hypot(P.x - x0, P.z - z0) > 2) esc++; } P.x = x0; P.z = z0; if (!esc) trap++; console.log('빠져나갈 방향', esc, '/ 8'); const B = fill(s, s.p.x, s.p.z), t = b.goal(), ok = B.can(t[0], t[1], 1.3); if (!ok || B.n < 4000) { real++; } console.log(ok ? '로봇만 멈춤' : '정말 막힘', '층', d, '씨앗', s.seed, 'goal', s.goal, 'open', s.open, 'key', !!s.key, '넓이', B.n, '/', A.n, '나', s.p.x.toFixed(1), s.p.z.toFixed(1), '목적지', t.map(v => +v.toFixed(1)).join(' '), '거리', ok && ok.toFixed(2), '가까운 소품', JSON.stringify(s.F.props.filter(p => !p.flat && !p.gone).map(p => [p.k, +Math.hypot(p.x - s.p.x, p.z - s.p.z).toFixed(2), +p.r.toFixed(2)]).sort((a, c) => a[1] - c[1]).slice(0, 3))); }
    shop(h, r, s.lvl); if (out === 'lose') break; } }
console.log('층', floors, '물건', items, '못 줍는', far, '로봇 멈춤', jam, '목적지에 못 감', real, '갇힘', trap, '되돌림', freed);
