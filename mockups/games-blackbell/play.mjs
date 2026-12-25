// 처음부터 마지막 층까지 이어서 놀아 봄: node play.mjs <실력 0~1> <길 blade|fire|steel> <판 수>. T='{"hp":2.4}'로 세기를 바꿔 봄
import { TUNE, Sim } from '../../app/static/blackbell-sim.js'; import { FLOORS, freshHero, rng, packHero, unpackHero, statsOf } from '../../app/static/blackbell-rules.js'; import { Bot, shop } from './bot.js';
if (process.env.T) Object.assign(TUNE, JSON.parse(process.env.T));
const [sk, build, n, from = 1] = process.argv.slice(2), rows = FLOORS.map(() => ({ t: [], lv: [], die: 0, pw: [], odd: [], hp: [], big: [] })), gold = []; let bytes = 0;
for (let g = 0; g < +n; g++) {
  let h = freshHero(); const r = rng(g * 77 + 5);
  for (let d = 1; d <= FLOORS.length; d++) for (let go = 0; ; go++) {
    const s = new Sim(h, { depth: d, seed: g * 1000 + d * 37 + go * 7 + +from }), b = new Bot(s, +sk, build), R = rows[d - 1]; let out = '', wake = 0;
    while (!out) { b.step(1 / 30); s.step(1 / 30); for (const v of s.ev) { if (v.e === 'exit') out = 'win'; if (v.e === 'lose') out = 'lose'; if (v.e === 'boss') wake = s.t; if (v.e === 'way') R.big.push(Math.round(s.t - wake)); } s.ev.length = 0; if (s.t > 900 || b.jam) out = b.jam ? '막힘' : '시간'; }
    if (out === 'win') { R.t.push(Math.round(s.t)); R.lv.push(h.lv); R.pw.push(s.s.power); } else if (out === 'lose') R.die++; else R.odd.push(`${out} 씨앗${s.seed} 목표${s.goal} ${s.kills}/${s.total}`);
    shop(h, r, s.lvl); bytes = Math.max(bytes, JSON.stringify(packHero(h)).length + JSON.stringify(s.data()).length); if (out === 'win' || go > 5) break;
  }
  const a = JSON.stringify(packHero(h)), q = unpackHero(JSON.parse(a)); if (JSON.stringify(packHero(q)) !== a || statsOf(q).power !== statsOf(h).power) console.log('저장이 어긋남'); gold.push(h.gold);
}
const av = a => a.length ? Math.round(a.reduce((x, y) => x + y, 0) / a.length) : '-';
rows.forEach((R, i) => console.log(`실력 ${sk} ${build} ${i + 1}층: ${av(R.t)}초(${Math.min(...R.t)}~${Math.max(...R.t)}) 대장 ${av(R.big)}초 레벨 ${av(R.lv)} 전투력 ${av(R.pw)} 쓰러짐 ${R.die}/${n} ${R.odd.join(', ')}`)); console.log('  저장 크기', bytes, '남은 금화', av(gold));
