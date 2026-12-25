// 로봇이 갇히는 층 찾기: node stuck.mjs <깊이> <씨앗 시작> <개수> — 갇힌 자리와 남은 괴물까지 길이 있는지
import { Sim, freshHero } from './sim.js'; import { Bot } from './bot.js'; import { CELL } from './rules.js';
const [dep, from, n] = process.argv.slice(2).map(Number); let bad = 0;
for (let sd = from; sd < from + n; sd++) {
  const h = freshHero(); h.depth = dep; const S = new Sim(h, sd), b = new Bot(S, .8), F = S.F; let last = 0, k = 0, i = 0; for (; i < 60 * 300 && !S.over; i++) { b.step(1 / 60); S.step(1 / 60); S.ev.length = 0; if (S.kills !== k || S.goal > 1) { k = S.kills; last = S.t; } if (S.t - last > 60) break; }
  if (S.over) continue; bad++; const p = S.p, id = (x, z) => (z / CELL | 0) * F.W + (x / CELL | 0), D = new Int32Array(F.W * F.H).fill(-1), q = [id(p.x, p.z)]; D[q[0]] = 0; for (let j = 0; j < q.length; j++) { const c = q[j]; for (const v of [1, -1, F.W, -F.W]) if (F.g[c + v] && D[c + v] < 0) { D[c + v] = D[c] + 1; q.push(c + v); } }
  const g = b.goal(), near = F.props.filter(o => Math.hypot(o.x - p.x, o.z - p.z) < 2.2).map(o => `${o.k}${o.gone ? '(부서짐)' : ''} ${Math.hypot(o.x - p.x, o.z - p.z).toFixed(1)}`), live = S.foes.filter(f => f.hp > 0 && f.k !== 'boss'); console.log(`씨앗 ${sd}: ${S.t.toFixed(0)}초 잡음 ${S.kills} 자리 ${p.x.toFixed(1)},${p.z.toFixed(1)} 상태 ${p.st} → 갈 곳 ${g.map(v => v.toFixed(1))} 길 ${D[id(g[0], g[1])]}칸, 남은 괴물 ${live.length} 못 가는 괴물 ${live.filter(f => D[id(f.x, f.z)] < 0).length}, 가방 ${h.bag.length}, 곁 [${near}]`);
}
console.log(`깊이 ${dep}: ${n}층 가운데 ${bad}층에서 멈춤`);
