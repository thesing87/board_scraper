"""길을 위에서 본 그림과 잰 값: map.py → g_map.png"""
from g import *
size(1500, 1200, False, 1); d.get(BASE + '/games/'); time.sleep(.3)
r = d.execute_async_script("""const done = arguments[0]; (async () => { const { makeTrack, HW, N, paceOf } = await import('/minicar-tracks.js'), out = [];
document.body.innerHTML = ''; const c = document.createElement('canvas'); c.width = 1500; c.height = 1200; c.style.cssText = 'position:fixed;inset:0;z-index:9999'; document.body.append(c); const x = c.getContext('2d'); x.fillStyle = '#fff'; x.fillRect(0, 0, 1500, 1200);
for (let i = 0; i < 4; i++) { const T = makeTrack(i), S = 78; x.save(); x.translate(375 + i % 2 * 750, 300 + (i >> 1) * 600); x.scale(S, S); x.lineWidth = .02; x.strokeStyle = '#000'; x.strokeRect(-T.RX, -T.RZ, T.RX * 2, T.RZ * 2);
 for (const g of T.rugs) { x.fillStyle = '#e8f5e0'; x.fillRect(g.x - g.w / 2, g.z - g.d / 2, g.w, g.d); }
 x.strokeStyle = '#ddd'; x.lineWidth = HW * 2; x.beginPath(); T.way.forEach((p, k) => x[k ? 'lineTo' : 'moveTo'](p.x, p.z)); x.closePath(); x.stroke();
 for (const [k, fx, fz, w, dd, , a, , up = 0] of T.furn) { x.save(); x.translate(fx, fz); x.rotate(-a); x.strokeStyle = up ? '#bbb' : '#a63'; x.lineWidth = .02; x.strokeRect(-w / 2, -dd / 2, w, dd); x.fillStyle = '#a63'; x.font = '.17px sans-serif'; x.fillText(k, -w / 2 + .03, .05); x.restore(); }
 x.fillStyle = '#c00'; for (const [a, b, q] of T.round) { x.beginPath(); x.arc(a, b, q, 0, 7); x.fill(); } x.fillStyle = 'rgba(200,0,0,.25)'; for (const [a, b, w, dd, t] of T.square) { x.save(); x.translate(a, b); x.rotate(-t); x.fillRect(-w / 2, -dd / 2, w, dd); x.restore(); }
 x.fillStyle = 'rgba(0,120,255,.4)'; for (const [a, b, q, s, t] of T.puddles) { x.beginPath(); x.ellipse(a, b, q, s, -t, 0, 7); x.fill(); }
 for (const q of T.ramps) { x.save(); x.translate(q.x, q.z); x.rotate(-q.h); x.fillStyle = 'rgba(255,160,0,.6)'; x.fillRect(-q.w / 2, -q.len / 2, q.w, q.len); x.restore(); }
 x.fillStyle = '#f0a'; for (const q of T.pads) { const p = T.at(q); x.beginPath(); x.arc(p.x, p.z, .07, 0, 7); x.fill(); } x.fillStyle = '#080'; for (const q of T.things) { x.beginPath(); x.arc(q.x, q.z, q.s / 2, 0, 7); x.fill(); }
 for (let t = 0; t < 30; t += .25) { T.move(t); for (const l of T.now) for (const o of l) { x.fillStyle = 'rgba(120,0,200,.12)'; x.beginPath(); x.arc(o.x, o.z, o.r, 0, 7); x.fill(); } } T.move(0);
 const s = T.at(T.START); x.fillStyle = '#000'; x.beginPath(); x.arc(s.x, s.z, .1, 0, 7); x.fill(); x.lineWidth = .04; x.strokeStyle = '#000'; x.beginPath(); x.moveTo(s.x, s.z); x.lineTo(s.x + s.tx * .5, s.z + s.tz * .5); x.stroke(); x.restore();
 // 재기: 길 가운데에서 가장 가까운 것까지(반 폭을 뺌), 가장 급한 굽이, 길끼리의 거리
 T.move(-1e9); let tight = [9], bend = [0], self = [9]; const still = { ...T };
 const free = (px, pz) => { let m = 9; for (const [a, b, q] of T.round) m = Math.min(m, Math.hypot(px - a, pz - b) - q); for (const [a, b, w, dd, t] of T.square) { const dx = px - a, dz = pz - b, lx = Math.abs(dx * Math.cos(t) - dz * Math.sin(t)) - w / 2, lz = Math.abs(dx * Math.sin(t) + dz * Math.cos(t)) - dd / 2; m = Math.min(m, Math.hypot(Math.max(lx, 0), Math.max(lz, 0)) + Math.min(0, Math.max(lx, lz))); } return Math.min(m, T.RX - Math.abs(px), T.RZ - Math.abs(pz)); };
 const near = []; T.way.forEach((p, k) => { const f = free(p.x, p.z) - HW; if (f < tight[0]) tight = [f, p.x, p.z]; if (f < .02) near.push([+p.x.toFixed(1), +p.z.toFixed(1), +f.toFixed(2)]); if (Math.abs(p.c) > Math.abs(bend[0])) bend = [p.c, p.x, p.z]; T.way.forEach((q, m) => { const g = Math.min(Math.abs(k - m), N - Math.abs(k - m)); if (g * T.seg < 1.2) return; const e = Math.hypot(p.x - q.x, p.z - q.z); if (e < self[0]) self = [e, p.x, p.z]; }); });
 const f = v => v.map(n => +n.toFixed(2)), t0 = performance.now(), pace = paceOf(T, T.slot(1, 0).s, 42); out.push({ 길: i, 길이: +T.LONG.toFixed(1), 여유: f(tight), 좁은곳: near.filter((_, k) => k % 6 === 0).slice(0, 12), 굽이: f(bend), 길사이: f(self), 유령: [T.START + 3 * N - pace(42)].map(n => +n.toFixed(2)), ms: Math.round(performance.now() - t0) }); }
done(out); })().catch(e => done(String(e.stack)))""")
for x in r if isinstance(r, list) else [r]: print(json.dumps(x, ensure_ascii=False) if isinstance(x, dict) else x)
shot('map'); print(logs()); bye()
