// 자동으로 노는 로봇: 난이도를 재고, 층이 끝까지 이어지는지 확인함. skill 0 서툰 ~ 1 잘하는
import { CELL, BAG, FORM_LV, gain, SK, canRank, leftOf, forgeCost, makeShop, costOf } from '../../app/static/blackbell-rules.js';
import { closed } from '../../app/static/blackbell-map.js';
const { hypot, atan2, sin, cos } = Math;
export class Bot {
  /* path: 기술을 찍는 차례 (blade 칼바람, fire 불꽃, steel 강철) */
  /* form: 기술 갈래 셋 [회오리, 불꽃, 도약]. 레벨이 되면 고름 */
  constructor(s, skill = .5, build = 'blade', form = null) { this.build = build; this.form = form; this.s = s; this.k = skill; this.think = 0; this.path = null; this.stuck = 0; this.last = [0, 0]; }
  goal() {
    const s = this.s, F = s.F, l = s.loot.find(q => q.t > 1 && (q.it || q.key) && s.h.bag.length < BAG); if (l) return [l.x, l.z];
    const hurt = s.p.hp < s.s.hp * .5, al = F.props.find(p => p.k === 'altar' && !p.used); if (hurt && al && s.p.pot < 1) return [al.x, al.z, 2];
    if (s.exitAt) { if (hypot(s.p.x - s.exitAt.x, s.p.z - s.exitAt.z) < 2 && !s.away && s.t % 6 < 3 && !(s.crew && s.t % 30 > 8)) return [s.exitAt.x + 3, s.exitAt.z + 4]; return [s.exitAt.x, s.exitAt.z]; }
    const near = (a, b) => hypot(a.x - s.p.x, a.z - s.p.z) - hypot(b.x - s.p.x, b.z - s.p.z), live = s.foes.filter(f => f.hp > 0 && f.room !== 9), ch = F.props.find(p => p.k === 'chest' && !p.used), seal = F.props.filter(p => ['seal', 'chain', 'sbell'].includes(p.k) && !p.gone && !p.used).sort(near)[0], work = !s.open && F.props.filter(p => ['valve', 'bowl'].includes(p.k) && !p.used).sort(near)[0];
    if (work && work.turn > 0 && work.on) return [work.x, work.z, 1.2]; if (s.p.chill > 70) { const f = F.lights.filter(l => l.k === 'coal' && s.seen[(l.z / CELL | 0) * F.W + (l.x / CELL | 0)]).sort(near)[0]; if (f && hypot(f.x - s.p.x, f.z - s.p.z) < 14) return [f.x, f.z, 1.5]; }
    if (live.length && !((s.key || s.open) && this.k > .9)) { live.sort(near); return [live[0].x, live[0].z]; }
    if (ch) return [ch.x, ch.z, 1.8]; if (work) return [work.x, work.z, 1.2]; if (seal) { this.hit = seal; return [seal.x, seal.z]; } const g = s.open && s.boss.hp > 0 ? s.boss : { x: (F.gate[0][0] + .5) * CELL, z: (F.gate[0][1] + .5) * CELL }; return [g.x, g.z];
  }
  /* 가는 길에 뜨거운 용암이 있는지 */
  hot(x0, z0, x1, z1) { const s = this.s; if (!s.F.lava) return false; const n = Math.ceil(hypot(x1 - x0, z1 - z0) / .5); for (let i = 1; i <= n; i++) if (s.molten(x0 + (x1 - x0) * i / n, z0 + (z1 - z0) * i / n)) return true; return false; }
  walk(to) { return this.path0(to, true) || this.path0(to, false); }
  path0([x, z], shy) {
    const s = this.s, F = s.F, W0 = F.W, lava = c => shy && s.molten((c % W0 + .5) * CELL, ((c / W0 | 0) + .5) * CELL), see = (x, z) => s.clear(s.p.x, s.p.z, x, z) && !(shy && this.hot(s.p.x, s.p.z, x, z)), a = (s.p.z / CELL | 0) * F.W + (s.p.x / CELL | 0), b = (z / CELL | 0) * F.W + (x / CELL | 0); if (see(x, z)) return [x - s.p.x, z - s.p.z];
    const from = new Int32Array(F.W * F.H).fill(-1), q = [b]; from[b] = b;
    for (let i = 0; i < q.length && from[a] < 0; i++) { const c = q[i], cx = c % F.W, cy = c / F.W | 0; for (const [u, v] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) { const n = (cy + v) * F.W + cx + u; if (from[n] < 0 && !closed(F.g[n]) && (n === a || !lava(n))) { from[n] = c; q.push(n); } } }
    if (from[a] < 0) return null; let c = a; for (let i = 0; i < 3; i++) { const n = from[c]; if (n === b || !see((n % F.W + .5) * CELL, ((n / F.W | 0) + .5) * CELL)) { if (!i) c = n; break; } c = n; }
    return [(c % F.W + .5) * CELL - s.p.x, ((c / F.W | 0) + .5) * CELL - s.p.z];
  }
  step(dt) {
    const s = this.s, p = s.p, I = s.in;
    // 기둥에 정면으로 붙어 제자리면 잠깐 옆으로 비켜 감
    if (this.side > 0) { this.side -= dt; I.atk = false; I.x = this.sx; I.z = this.sz; return; }
    if ((this.wt = (this.wt || 0) + dt) > .7) { if (p.st === 'run' && hypot(p.x - this.last[0], p.z - this.last[1]) < .35) { const a = atan2(I.x, I.z) + (Math.random() < .5 ? 1.5 : -1.5); this.sx = sin(a); this.sz = cos(a); this.side = .55; } this.last = [p.x, p.z]; this.wt = 0; }
    s.grab();      // 곁에 떨어진 것은 바로 주움
    if ((this.think -= dt) > 0) return; this.think = .24 - .16 * this.k;
    const h = s.h; for (const it of h.bag.slice()) { if (gain(h, it) > 0) s.wear(it); else s.sell(it); }
    const order = { blade: ['spin', 'spin', 'pull', 'spin', 'heat', 'heat', 'shadow', 'heat', 'storm', 'spin'], fire: ['wave', 'spread', 'wave', 'tri', 'tri', 'cinder', 'wave', 'tri', 'phoenix'], steel: ['leap', 'quake', 'leap', 'skin', 'skin', 'shout', 'skin', 'quake', 'giant'] }[this.build];
    while (leftOf(h) > 0) { const i = [...order, ...Object.keys(SK)].map(k => SK[k]).find(j => !canRank(h, j) && (h.rank[j] < order.filter(k => SK[k] === j).length + 1 || !order.some(k => !canRank(h, SK[k])))); if (i == null) break; h.rank[i]++; s.stat(); }
    // 뜨거운 용암 위면 가장 가까운 식은 곳으로
    if (s.molten(p.x, p.z) && !s.s.u.has('step')) { let best = null; for (let i = 0; i < 16; i++) for (const d of [.8, 1.6, 2.4]) { const x = p.x + sin(i / 16 * 6.283) * d, z = p.z + cos(i / 16 * 6.283) * d; if (!s.block(x, z) && !s.molten(x, z) && (!best || d < best[2])) best = [x, z, d]; } if (best) { I.atk = false; I.x = (best[0] - p.x) / best[2]; I.z = (best[1] - p.z) / best[2]; return; } }
    if (this.form) this.form.forEach((f, i) => { if (f && h.lv >= FORM_LV[f - 1]) h.form[i] = f; });
    const near = s.foes.filter(f => f.hp > 0 && f.st !== 'sleep' && hypot(f.x - p.x, f.z - p.z) < 9 && s.clear(p.x, p.z, f.x, f.z)), close = near.filter(f => hypot(f.x - p.x, f.z - p.z) < 3.6 + f.r); I.atk = false; I.spin = close.length > 0 && p.mp > 8;
    if (h.bell >= 1 && !this.nobell && (near.length >= 4 || near.some(f => f.big || f.elite) || p.hp < s.s.hp * .4 && near.length) && Math.random() < .3 + .5 * this.k) s.ring();
    if (p.hp < s.s.hp * (.3 + .2 * this.k)) s.potion();
    if (p.st === 'ice') { if (Math.random() < .3 + this.k * .6) s.roll(); return; }
    // 위험하면 구르기: 잘할수록 자주 알아챔
    const w0 = s.surges.find(q => !q.hit && hypot(p.x - q.x, p.z - q.z) - q.r > 0 && hypot(p.x - q.x, p.z - q.z) - q.r < 1.6); if (w0 && Math.random() < .25 + .6 * this.k) { I.x = w0.x - p.x; I.z = w0.z - p.z; if (s.roll()) return; }
    const m = s.marks.find(m => m.t > m.dur * .45 && hypot(p.x - (m.f || m).x, p.z - (m.f || m).z) < 5), b = s.shots.find(q => q.k !== 'wave' && !q.mine && hypot(q.x - p.x, q.z - p.z) < 2.2);
    if ((m || b) && Math.random() < .12 + .7 * this.k) { const q = m ? m.f || m : b, a = atan2(p.x - q.x, p.z - q.z) + (m && m.k !== 'line' ? 0 : 1.4); I.x = sin(a); I.z = cos(a); if (s.roll()) return; }
    if (near.length) {
      if (close.length >= 2 - (this.k > .3 ? 0 : 0) && Math.random() < .5 + this.k * .5 && s.skill(0)) return; if ((near.length >= 2 || this.build === 'steel') && Math.random() < .2 + this.k * .5 && s.skill(2)) return; if (near.length && Math.random() < (this.build === 'fire' ? .6 : .1 + .25 * this.k) && s.skill(1)) return;
      const f = near.sort((a, b) => hypot(a.x - p.x, a.z - p.z) - hypot(b.x - p.x, b.z - p.z))[0], d = hypot(f.x - p.x, f.z - p.z) - f.r; I.atk = d < s.s.reach; if (d > s.s.reach - .3) { I.x = f.x - p.x; I.z = f.z - p.z; const l = hypot(I.x, I.z); I.x /= l; I.z /= l; if (this.hot(p.x, p.z, p.x + I.x * 1.4, p.z + I.z * 1.4)) { const w = this.path0([f.x, f.z], true); if (w) { const q = hypot(...w) || 1; I.x = w[0] / q; I.z = w[1] / q; } else { I.x = I.z = 0; } } } else I.x = I.z = 0; return;
    }
    const down = s.crew && !globalThis.NOREV && [...s.mates.values()].find(m => m.st === 'dead' && s.here(m)); if (down && hypot(down.x - p.x, down.z - p.z) < 1.3) { I.x = I.z = 0; return; }      // 쓰러진 동료 곁에 서 있기
    this.hit = null; const g = down ? [down.x, down.z] : this.goal(), w = this.walk(g); if (g[2] && hypot(g[0] - p.x, g[1] - p.z) < g[2] + .6) { I.x = I.z = 0; this.wait = (this.wait || 0) + 1; if (this.wait < 60) return; this.wait = 0; } if (this.hit && hypot(this.hit.x - p.x, this.hit.z - p.z) < s.s.reach + .2) { I.x = I.z = 0; I.atk = true; return; } if (!w) { I.x = I.z = 0; this.lost = true; return; } const l = hypot(...w) || 1; I.x = w[0] / l; I.z = w[1] / l;
    if (hypot(p.x - this.last[0], p.z - this.last[1]) < .05) { if (++this.stuck > 4) { const a = Math.random() * 6.3; I.x = sin(a); I.z = cos(a); this.think = .4; if (this.stuck > 40) this.jam = true; I.atk = Math.random() < .5; } } else this.stuck = 0; this.last = [p.x, p.z];
  }
}
/* 마을에 들러 하는 일: 끼고 있는 것을 벼리고 좋은 것을 삼 */
export function shop(h, r, lv) {
  for (const it of makeShop(r, lv)) if (h.gold >= costOf(it) && gain(h, it) > 8) { h.gold -= costOf(it); h.gear[it.slot] = it; }
  for (let i = 0; i < 40; i++) { const it = Object.values(h.gear).filter(g => (g.min || g.arm) && g.up < 5 && forgeCost(g) <= h.gold).sort((a, b) => forgeCost(a) - forgeCost(b))[0]; if (!it) break; h.gold -= forgeCost(it); it.up++; }
}
