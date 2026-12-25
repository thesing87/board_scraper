// 여럿이 함께 하는 싸움을 잰다: Sim 여럿을 늦은 연결(LAG 초)로 이어 로봇이 층을 끝까지 감
// node net.mjs <사람 수> <층, 13부터는 나락 1층> <판 수> [실력] . LAG=.12 DROP=초 (주인이 그때 나감) LATE=초 (마지막 사람이 그때 들어옴)
import { Sim } from '../../app/static/blackbell-sim.js'; import { stance, seen, wash } from '../../app/static/blackbell-crew.js';
import { freshHero, makeItem, rng } from '../../app/static/blackbell-rules.js'; import { Bot, shop } from './bot.js';
if (process.env.NOREV) globalThis.NOREV = 1;
const [N, D, G, K = .6] = process.argv.slice(2).map(Number), LAG = +(process.env.LAG || .12), DROP = +(process.env.DROP || 0), LATE = +(process.env.LATE || 0), DT = 1 / 30, BUILD = ['blade', 'fire', 'steel', 'blade'];
/* 그 층쯤에 어울리는 기사 */
const HERO = d => { const h = freshHero(), r = rng(d * 31 + G); h.lv = Math.min(30, 1 + Math.round(d * 1.9)); h.far = Math.min(12, d); for (const slot of ['weapon', 'shield', 'helm', 'armor', 'glove', 'boots', 'ring', 'amulet']) { const it = makeItem(r, Math.max(1, h.lv), { slot, rar: 1 + (r() < .5), deep: Math.min(3, (d - 1) / 3 | 0) }); if (it && it.slot) h.gear[it.slot] = it; } h.gold = d * 120; shop(h, r, h.lv); return h; };
export function play(n, d, seed, k = .6, o = {}) {
  const pit = d > 12 ? { n: d - 12, r: (d - 13) % 4, q: 1, f: d - 12, b: {}, o: 0, k: 0, t: 0, co: 1 } : null, P = [], wire = []; let now = 0, host = 0, gone = false, bytes = 0, sends = 0, msgs = 0, worst = 0;
  const join = i => { const s = new Sim(HERO(d), pit ? { pit: structuredClone(pit), seed } : { depth: d, seed, own: i > 0 }); s.me = i; s.g = 'g'; P[i] = { i, s, b: new Bot(s, k, BUILD[i]), n: 0, at: now + i * .03, in: true, end: '', got: false }; band(); if (i !== host) wire.push([now + LAG, host, i, 'need']); };
  const band = () => { for (const p of P) if (p && p.in) p.s.band(P.filter(q => q && q.in && q !== p).map(q => ({ id: q.i, name: 'P' + q.i, g: 'g', host: q.i === host })), p.i === host); };
  const late = o.late || LATE, drop = o.drop || DROP; for (let i = 0; i < (late ? n - 1 : n); i++) join(i);
  while (now < 900) {
    now += DT; if (late && !P[n - 1] && now > late) join(n - 1);
    if (drop && !gone && now > drop && n > 1 && !P[host].end) { gone = true; P[host].in = false; host = P.findIndex(p => p && p.in); band(); }
    for (let i = 0; i < wire.length; i++) if (wire[i][0] <= now) { const [, to, from, t] = wire.splice(i--, 1)[0], p = P[to]; if (!p.in) continue; if (t === 'need') { wire.push([now + LAG, from, to, { full: JSON.stringify(p.s.full()) }]); continue; } if (t.full) { p.s.sync(wash(JSON.parse(t.full)), !p.got); p.got = true; continue; } const m = p.s.mates.get(from); if (!m) continue; const q = wash(JSON.parse(t)); seen(m, q.p); p.s.hear(m, q); }
    let done = 0; for (const p of P) { if (!p || !p.in) { done++; continue; } if (p.end && p.last) { done++; continue; }
      const s = p.s; if (p.end) { p.last = true; p.at = 0; } else { p.b.step(DT); s.step(DT); } for (const v of s.ev) { if (v.e === 'exit' || v.e === 'lose') p.end = v.e; if (v.e === 'downed' && !v.by) p.down = (p.down || 0) + 1; if (v.e === 'risen' && !v.by) p.up = (p.up || 0) + 1; if (v.e === 'boss' && !p.boss) p.boss = now; if (v.e === 'way' && !p.way) p.way = now; } s.ev.length = 0;
      if (process.env.SEE && now > 890 && now < 890.04) console.log(p.i, s.p.st, s.p.hp | 0, s.p.x.toFixed(1), s.p.z.toFixed(1), 'up', s.p.up, 'in', JSON.stringify(s.in), s.foes.filter(f => f.hp > 0).map(f => [f.id, f.k, f.st, f.x.toFixed(1), f.z.toFixed(1), f.room].join()).join(' '), 'way', s.K.way, p.b.lost, p.b.jam, JSON.stringify(s.snap().u || 0), 'alive', s.alive().length);
      if (now >= p.at) { p.at = now + .1; p.n++; const t = JSON.stringify({ n: p.n, p: stance(s.p, s.s, s.vel), ...(p.got || p.i === host ? s.parcel(p.n) : {}) }); bytes += t.length; sends++; worst = Math.max(worst, t.length); for (const q of P) if (q && q.in && q !== p) { msgs++; const at = Math.max(q.from?.[p.i] || 0, now + LAG * (.7 + Math.random() * .6)); (q.from ||= {})[p.i] = at + 1e-6; wire.push([at, q.i, p.i, t]); wire.sort((a, b) => a[0] - b[0]); } }
    }
    if (done === P.length && P.length === n) break;
  }
  return { P, now, host, kb: bytes / sends, worst };
}
if (process.argv[1].endsWith('net.mjs')) {
  const T = [], bad = [], down = [], wins = []; let kb = 0, worst = 0;
  for (let g = 0; g < G; g++) {
    const R = play(N, D, g * 313 + 7, K), L = R.P.filter(p => p && p.in), S = L.map(p => p.s), same = f => new Set(S.map(f)).size === 1; kb = Math.max(kb, R.kb); worst = Math.max(worst, R.worst);
    const ends = L.map(p => p.end || '시간').join('/'); if (!L.every(p => p.end === L[0].end) || !L[0].end) bad.push(`판${g} 끝이 다름 ${ends} t${R.now | 0} 목표 ${S.map(s => s.goal)} 봉인 ${S.map(s => s.seals)}/${S[0].K.need} 문 ${S.map(s => +s.open)} 열쇠 ${S.map(s => +s.key)} 남은 괴물 ${S.map(s => s.foes.filter(f => f.hp > 0).length)}`);
    if (!same(s => s.foes.length)) bad.push(`판${g} 괴물 수 ${S.map(s => s.foes.length)}`); else if (!same(s => s.foes.map(f => +(f.hp > 0)).join(''))) bad.push(`판${g} 쓰러진 괴물이 다름 ${S.map(s => s.foes.filter(f => f.hp > 0).map(f => f.id + f.k).join(' ')).join(' | ')}`);
    if (!same(s => s.goal) || !same(s => s.seals)) bad.push(`판${g} 목표 ${S.map(s => s.goal)} 봉인 ${S.map(s => s.seals)}`);
    if (L[0].end === 'exit') { wins.push(1); T.push(R.now); } down.push(L.map(p => `${p.down || 0}`).join(''));
    if (process.env.V) console.log(g, ends, R.now | 0, '초, 대장', ((L[0].way || 0) - (L[0].boss || 0)) | 0, '초, 쓰러짐', L.map(p => `${p.down || 0}(${p.up || 0})`).join(' '), '경험치', S.map(s => Math.round(s.h.xp)).join(), '레벨', S.map(s => s.h.lv).join(), '주운 것', S.map(s => s.found.length).join());
  }
  console.log(`${N}명 ${D}층 실력 ${K}: 이김 ${wins.length}/${G}, 평균 ${T.length ? Math.round(T.reduce((a, b) => a + b, 0) / T.length) : '-'}초, 쓰러짐 ${down.join(' ')}, 한 묶음 평균 ${kb | 0} 가장 큼 ${worst}${bad.length ? '\n  ' + bad.slice(0, 6).join('\n  ') : ''}`);
}
