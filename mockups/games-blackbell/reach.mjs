// 사람이 모든 곳에 갈 수 있는지: 진짜 부딪힘 크기로 0.2m 칸마다 채워 봄. node reach.mjs <깊이> <씨앗 시작> <개수>
import { closed } from '../../app/static/blackbell-map.js';
import { Sim } from '../../app/static/blackbell-sim.js'; import { CELL, freshHero } from '../../app/static/blackbell-rules.js';
const [dep, from, n] = process.argv.slice(2).map(Number), G = .2; let bad = 0, foes = 0;
for (let sd = from; sd < from + n; sd++) {
  const h = freshHero(); const S = new Sim(h, { depth: dep, seed: sd }), F = S.F, r = S.p.r || .45, W = Math.ceil(F.W * CELL / G), H = Math.ceil(F.H * CELL / G), no = new Uint8Array(W * H);
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) { const X = (x + .5) * G, Z = (y + .5) * G; for (const [a, b] of [[r, 0], [-r, 0], [0, r], [0, -r], [0, 0]]) { const cx = (X + a) / CELL | 0, cy = (Z + b) / CELL | 0; if (cx < 0 || cy < 0 || cx >= F.W || cy >= F.H || closed(F.g[cy * F.W + cx])) { no[y * W + x] = 1; break; } } }
  for (const p of F.props) if (!p.flat && !p.hp) { const m = p.r + r * .8, k = Math.ceil(m / G), cx = p.x / G | 0, cy = p.z / G | 0; for (let y = cy - k; y <= cy + k; y++) for (let x = cx - k; x <= cx + k; x++) if (x >= 0 && y >= 0 && x < W && y < H && Math.hypot((x + .5) * G - p.x, (y + .5) * G - p.z) < m) no[y * W + x] = 1; }
  const seen = new Uint8Array(W * H), q = [(S.p.z / G | 0) * W + (S.p.x / G | 0)], start = no[q[0]]; seen[q[0]] = 1; for (let i = 0; i < q.length; i++) for (const v of [1, -1, W, -W]) { const c = q[i] + v; if (!seen[c] && !no[c]) { seen[c] = 1; q.push(c); } }
  const can = (x, z, d) => { const k = Math.ceil(d / G), cx = x / G | 0, cy = z / G | 0; for (let y = cy - k; y <= cy + k; y++) for (let x2 = cx - k; x2 <= cx + k; x2++) if (seen[y * W + x2] && Math.hypot((x2 + .5) * G - x, (y + .5) * G - z) <= d) return true; return false; };
  const E = []; if (start) E.push('시작 자리가 막힘'); for (const f of S.foes) { foes++; if (!can(f.x, f.z, 1)) E.push(f.k + (f.elite ? '(' + f.elite + ')' : '')); } for (const p of F.props) if ((p.k === 'chest' || p.k === 'altar' || p.k === 'seal') && !can(p.x, p.z, p.r + .9)) E.push(p.k); for (const [x, y] of F.gate) if (!can((x + .5) * CELL, (y + .5) * CELL, .8)) E.push('문');
  if (E.length) { bad++; console.log(`  씨앗 ${sd}: 못 가는 곳 ${E.join(', ')}`); }
}
console.log(`깊이 ${dep}: ${n}층, 괴물 ${foes}마리 가운데 막힌 층 ${bad}`);
