// 마우스로 누른 곳까지 걸어가는 길(Sim.trail)이 막히지 않는지: 층마다 아무 데나 눌러 걸려 봄. node trail.mjs <깊이 시작> <깊이 끝> <층마다 씨앗 수>
import { Sim } from '../../app/static/blackbell-sim.js'; import { CELL, freshHero } from '../../app/static/blackbell-rules.js';
const [from, to, n] = process.argv.slice(2).map(Number), { hypot, random } = Math; let all = 0, ok = 0, slow = 0, sum = 0, calls = 0, wall = 0; const bad = [];
for (let dep = from; dep <= to; dep++) for (let sd = 1; sd <= (dep ? n : 1); sd++) {
  const h = freshHero(); h.far = 13; const S = dep ? new Sim(h, { depth: dep, seed: sd }) : new Sim(h, { town: true }), F = S.F, p = S.p; S.foes = []; S.boss = null; S.seen.fill(1); S.open = true;
  for (let k = 0; k < 12; k++) {
    let x, z, t = 0; do { x = p.x + (random() - .5) * 26; z = p.z + (random() - .5) * 26; } while (++t < 400 && (x < 1 || z < 1 || x > F.W * CELL - 1 || z > F.H * CELL - 1 || !S.pass(x, z) || dep && !F.on(x, z)));
    if (t >= 400) continue; if (k % 4 === 3) { wall++; x = p.x + 9; z = p.z + 9; }      // 넷에 하나는 벽이든 어디든
    all++; let way = [], at = -1, i = 0, done = false; const x0 = p.x, z0 = p.z;
    for (; i < 60 * 25 && !done; i++) {
      if (S.t > at) { const q = performance.now(); way = S.trail(x, z); const ms = performance.now() - q; sum += ms; calls++; slow = Math.max(slow, calls > 20 ? ms : 0); at = S.t + .3; }
      while (way.length && hypot(way[0][0] - p.x, way[0][1] - p.z) < .25) way.shift(); if (!way.length || hypot(x - p.x, z - p.z) < .3) { done = true; break; }
      const l = hypot(way[0][0] - p.x, way[0][1] - p.z); S.in.x = (way[0][0] - p.x) / l; S.in.z = (way[0][1] - p.z) / l; p.safe = 9; p.hp = S.s.hp; S.over = null; S.step(1 / 60); S.ev.length = 0;
    }
    if (done && (k % 4 === 3 || hypot(x - p.x, z - p.z) < .6)) ok++; else bad.push(`깊이 ${dep} 씨앗 ${sd}: (${x0.toFixed(1)}, ${z0.toFixed(1)}) → (${x.toFixed(1)}, ${z.toFixed(1)}) 에서 (${p.x.toFixed(1)}, ${p.z.toFixed(1)})에 멈춤${done ? ' 길이 끝남' : ''}`);
  }
}
console.log(`깊이 ${from}~${to}: ${all}번 가운데 ${ok}번 도착 (아무 데나 누른 것 ${wall}), 길 찾기 평균 ${(sum / calls).toFixed(2)}ms 가장 오래 ${slow.toFixed(1)}ms`); for (const b of bad.slice(0, 8)) console.log('  ' + b);
