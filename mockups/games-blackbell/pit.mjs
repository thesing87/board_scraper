// 끝없는 나락을 쓰러질 때까지 내려가 봄: node pit.mjs <실력 0~1> <길> <판 수> [기사 번호]. 여정을 한 번 끝낸 기사로 시작하고, 판마다 주운 것을 끼고 다시 감
import { PIT, Sim } from '../../app/static/blackbell-sim.js'; import { FLOORS, freshHero, rng, offer, BLESS } from '../../app/static/blackbell-rules.js'; import { Bot, shop } from './bot.js';
if (process.env.P) Object.assign(PIT, JSON.parse(process.env.P));
const [sk, build, n, id = 0] = process.argv.slice(2), h = freshHero(), r = rng(+id * 77 + 5), out = [];
for (let d = 1; d <= FLOORS.length; d++) for (let go = 0; go < 6; go++) { const s = new Sim(h, { depth: d, seed: +id * 1000 + d * 37 + go * 7 + 1 }), b = new Bot(s, +sk, build); let o = ''; while (!o) { b.step(1 / 30); s.step(1 / 30); for (const v of s.ev) if (v.e === 'exit' || v.e === 'lose') o = v.e; s.ev.length = 0; if (s.t > 900) o = 'x'; } shop(h, r, s.lvl); if (o === 'exit') break; }
const lv0 = h.lv; let top = 0;
for (let g = 0; g < +n; g++) {
  let a = { n: 1, r: 0, q: 1, f: 1, b: {}, o: 0, k: 0, t: 0 }, end = '', rows = [];
  while (!end) {
    const s = new Sim(h, { pit: a, seed: +id * 100 + g * 1000 + a.n * 13 }), b = new Bot(s, +sk, build); let o = '';
    while (!o) { b.step(1 / 30); s.step(1 / 30); for (const v of s.ev) if (v.e === 'exit' || v.e === 'lose') o = v.e; s.ev.length = 0; if (s.t > 600) o = '시간'; }
    rows.push(Math.round(s.t)); if (o !== 'exit') { end = o + (s.twist.length ? '(' + s.twist.join() + ')' : ''); a.t += Math.round(s.t); break; }
    a = s.down(); while (a.o > 0) { const L = offer(r, a.b); if (L.length) a.b[L[r() * L.length | 0]] = (a.b[L[0]] || 0) + 1; a.o--; } if (a.n > 80) end = '끝까지';
  }
  top = Math.max(top, a.n); out.push(`깊이 ${a.n}(${end}, ${Math.round(a.t / 60)}분, 층 ${Math.round(rows.reduce((x, y) => x + y, 0) / rows.length)}초, 지역 ${a.r})`); shop(h, r, 30);
}
console.log(`실력 ${sk} ${build} 레벨 ${lv0}→${h.lv}: ${out.join(' / ')}`);
