import re
S='../../mockups/games-crypt/'
def load(n): return open(S+n,encoding='utf8').read()
def reps(s,L):
    for a,b in L:
        assert s.count(a)==1,(s.count(a),a[:110]); s=s.replace(a,b)
    return s
def save(n,s): open(n,'w',encoding='utf8',newline='\n').write(s); print(n,len(s))
T3="'/vendor/three/three.module.min.js'"
s=reps(load('fx.js'),[("'./three.module.min.js'",T3),("'./light.js'","'./blackbell-light.js'"),("'./stage.js'","'./blackbell-stage.js'"),
 ("this.glow = new Dust(520, true); this.dust = new Dust(260, false);","this.glow = new Dust(640, true); this.dust = new Dust(280, false);"),
 # 갈라진 땅(5), 서리(6) 바닥 무늬
 ("a * a, 1.); return; }\ngl_FragColor","a * a, 1.); return; }\ngl_FragColor") if False else ("else { if (r > 1.) discard; float f = n2(vP * 3.4","else if (uK > 4.5) { if (r > 1.) discard; float an = atan(vP.x, vP.y), c = 9.; for (int i = 0; i < 7; i++) { float b = float(i) * .8976 + .5 * sin(float(i) * 2.3), w = abs(sin((an - b) * .5 + .16 * n2(vec2(r * 7., float(i) * 5.)) - .08)) * r; c = min(c, w); } float e = smoothstep(.07 * (1.1 - r), 0., c) + .35 * smoothstep(.25, 0., c) * (1. - r); a = e * uQ * smoothstep(1., .6, r); gl_FragColor = vec4(uC * a * (.8 + .4 * g), 1.); return; }\nelse { if (r > 1.) discard; float f = n2(vP * 3.4"),
 ("Array.from({ length: 14 }, () => { const m = new T.Mesh(pg, mk())","Array.from({ length: 24 }, () => { const m = new T.Mesh(pg, mk())"),
 ("  slash(x, y, z, a, r,","  /* 정식 게임에서 더한 것: 떠도는 칼날, 화살, 푸른 문 */\n  more() {\n    this.blades = [0, 1].map(() => { const m = new T.Mesh(this.ring.geometry, this.ring.material.clone()); m.material.uniforms.uT = U.uT; m.visible = false; m.frustumCulled = false; m.renderOrder = 6; this.sc.add(m); return m; });\n    const a = new T.CylinderGeometry(.022, .022, .95, 5).rotateX(PI / 2), b = new T.ConeGeometry(.06, .2, 5).rotateX(PI / 2).translate(0, 0, .55), mat = new T.MeshBasicMaterial({ color: 0xd8c7a0 }), tip = new T.MeshBasicMaterial({ color: 0xff9a4a });\n    this.arrows = Array.from({ length: 12 }, () => { const o = new T.Group(); o.add(new T.Mesh(a, mat), new T.Mesh(b, tip)); o.visible = false; this.sc.add(o); return o; });\n    const dg = new T.PlaneGeometry(2, 3).translate(0, 1.5, 0); this.doors = [0, 1].map(() => { const m = new T.Mesh(dg, new T.ShaderMaterial({ ...ADD, side: T.DoubleSide, uniforms: { uT: U.uT, uA: { value: 0 } }, vertexShader: 'varying vec2 vU; void main() { vU = uv * 2. - 1.; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }',\n      fragmentShader: `varying vec2 vU; uniform float uT, uA; ${NOISE} void main() { vec2 p = vU; p.x *= 1.02; float r = length(p) / max(uA, .01), an = atan(p.y, p.x), n = n2(vec2(an * 2. + uT * .8, r * 4. - uT * 1.6)) * .6 + n2(vec2(an * 5. - uT, r * 9. - uT * 3.)) * .4; if (r > 1.) discard; float rim = smoothstep(.62, .9, r + n * .16) * smoothstep(1., .92, r), in_ = (1. - r) * .5 + n * .55 * smoothstep(1., .2, r); gl_FragColor = vec4(vec3(.12, .42, 1.) * in_ * 1.1 + vec3(.55, .85, 1.) * rim * 1.7, 1.); }` })); m.visible = false; m.frustumCulled = false; m.renderOrder = 5; m.rotation.y = PI / 4; this.sc.add(m); return m; });\n  }\n  slash(x, y, z, a, r,"),
 ("(f.dur - f.t) * 2), [1, .5, .1]);","(f.dur - f.t) * 2), f.k === 'crack' ? [1.5, .62, .16] : [1, .5, .1]);\n    for (const f of sim.blaze) flat(4, f.x, f.z, f.x * 5, f.r * 1.1, 1, min(1, f.t * 3) * min(1, (f.dur - f.t) * 2), [1, .4, .1]);\n    const now = sim.t; sim.F.lights.forEach(l => { if (l.k !== 'seal' || sim.F.props[l.p].gone) return; if (Math.hypot(l.x - sim.p.x, l.z - sim.p.z) < 16) { flat(1, l.x, l.z, 0, 1.5 + .06 * sin(now * 2), 1, 0, [.55, .22, 1]); this.lamps.push({ x: l.x, y: 1.3, z: l.z, r: 7, col: [1.5 + .3 * sin(now * 3), .55, 2.8], t: 0, d: 1e-4 }); if (random() < dt * 9) this.glow.add(l.x + R(-.5, .5), R(.2, 1.4), l.z + R(-.5, .5), 0, R(.3, .8), 0, 1.1, .12, [.7, .3, 1], .9); } });"),
 ("for (const f of sim.fires) flat(4,","for (const f of sim.fires) flat(f.k === 'crack' ? 5 : 4,"),
 ("m.k === 'line' ? m.w / m.r : m.w || 1, m.t / m.dur, [1, .2, .05]);","m.k === 'line' ? m.w / m.r : m.w || 1, m.t / m.dur, m.gas ? [.45, .9, .12] : [1, .2, .05]);"),
 ("    this.lamps = this.lamps.filter(l => (l.t += dt) < l.d); const L = this.lamps.map(l => { const q = 1 - l.t / l.d;","    const L = this.lamps.map(l => { const q = 1 - l.t / l.d;"),
 ("return [l.x, l.y, l.z, l.r, l.col.map(v => v * q * q)]; });","return [l.x, l.y, l.z, l.r, l.col.map(v => v * q * q)]; }); this.lamps = this.lamps.filter(l => (l.t += dt) < l.d);"),
 ("s.k === 'wave' ? [3.2, 1.3, .3] : s.big ? [2, .6, .15] : [1.3, .35, 1.5]]);","s.k === 'wave' ? [3.2, 1.3, .3] : s.k === 'arrow' ? [.5, .3, .15] : [1.3, .35, 1.5]]); for (const q of sim.storms) L.push([q.x, .9, q.z, 4.5, [1.6, .8, .3]]); for (const d of this.doors) if (d.visible) L.push([d.position.x, 1.4, d.position.z, 6, [.5, 1.3, 2.8]]);"),
])
s=s.replace("    const pg = new T.PlaneGeometry(2, 2).rotateX(-PI / 2),","    this.more();\n    const pg = new T.PlaneGeometry(2, 2).rotateX(-PI / 2),",1)
save('blackbell-fx.js',s)

s=reps(load('view.js'),[("'./three.module.min.js'",T3),("import { CELL, RAR } from './rules.js';\n",""),("'./sim.js'","'./blackbell-sim.js'"),("'./light.js'","'./blackbell-light.js'"),("'./stage.js'","'./blackbell-stage.js'"),("'./actor.js'","'./blackbell-actor.js'"),("'./fx.js'","'./blackbell-fx.js'"),
 ("// 화면: 카메라,","// 게임 '검은 종'의 화면: 카메라,"),
 ("const KINDS = { knight: 1.92, skel: 1.8, ghoul: 1.72, cult: 1.86, boss: 3.5 },","/* 그림의 주소. 30일 동안 저장되므로 그림을 바꾸면 VER를 올릴 것 */\nexport const VER = 1, art = n => `/blackbell/${n.replaceAll('_', '-')}?v=${VER}`;\nconst KINDS = { knight: 1.92, skel: 1.8, ghoul: 1.72, cult: 1.86, boss: 3.5, smith: 1.86, trader: 1.72 }, GLOW = ['boss', 'cult'],"),
 ("cleaver: ['w_cleaver', 1.75] };","cleaver: ['w_cleaver', 1.75], frost: ['w_frost', 1.26], mace: ['w_mace', 1.08], scythe: ['w_scythe', 1.62], smith: ['w_smith', .62], bow: ['w_bow', 1.35] };\nconst MOD = { fast: 0x9fc8ff, fire: 0xff9a66, tough: 0xd8c49a, volt: 0xb9a2ff };"),
 ("tl.loadAsync('a/' + u)","tl.loadAsync(art(u))"),("fetch('a/' + u).then(r => r.json())","fetch(art(u)).then(r => { if (!r.ok) throw new Error(u); return r.json(); })"),
 ("[props, fl, fn, bo, bn, wa, wn] =","[props, fl, fn, bo, bn, wa, wn, ya, yn, ea, en] ="),("tex('wall_n.webp', 0, W, true)]);","tex('wall_n.webp', 0, W, true), tex('yard.webp', 1, W, true), tex('yard_n.webp', 0, W, true), tex('earth.webp', 1, W, true), tex('earth_n.webp', 0, W, true)]);"),
 ("A.mat.iron = M(","A.mat.yard = M({ map: ya, normalMap: yn, normalScale: n2(.9), roughness: .7 }, { off: 0, spec: .8, grain: 1 }); A.mat.earth = M({ map: ea, normalMap: en, normalScale: n2(1), roughness: .9 }, { off: 0, spec: .4, grain: 1 }); A.mat.iron = M("),
 ("['boss', 'cult'].includes(k) ? tex(","GLOW.includes(k) ? tex("),
 ("this.pool = { skel: [], ghoul: [], cult: [], boss: [] };","this.pool = {}; this.folk = [];"),
 ("this.sim = sim; this.light","this.fx.clear(); this.wait = []; this.lx = this.lz = this.la = null; this.lx = undefined; this.lz = undefined; this.la = undefined; for (const a of this.folk) { this.sc.remove(a.root); a.free(); } this.folk = []; this.sim = sim; this.hemi.intensity = sim.F.town ? 1.5 : .5; this.sun.color.set(sim.F.town ? 0xc9d8ff : 0xf3ecff); this.light"),
 ("this.dress(); for (let i = 0; i < 30; i++)","this.dress(); if (sim.F.town) this.people(); for (let i = 0; i < 30; i++)"),
 ("  back(a) {","""  /* 마을 사람: 대장장이는 망치질, 상인은 손짓 */
  people() { for (const q of this.sim.F.people) if (this.A.kind[q.k]) { const a = new Actor(this.A.kind[q.k], { roughness: .7 }); a.root.position.set(q.x, 0, q.z); a.root.rotation.y = q.a; a.ph = random(); a.q0 = q; if (q.k === 'smith') { const [n, s] = WEAPON.smith, g = this.A.held[n]; if (g) a.give('weapon', g.geo, g.mat, s); } this.sc.add(a.root); this.folk.push(a); } }
  folks(dt) {
    const p = this.sim.p; for (const a of this.folk) { const q = a.q0, d = hypot(p.x - q.x, p.z - q.z), near = d < 3.4, to = near ? Math.atan2(p.x - q.x, p.z - q.z) : q.a; let e = (to - a.root.rotation.y + PI * 3) % TAU - PI; a.root.rotation.y += e * min(1, dt * 4); a.ph += dt;
      if (q.k === 'smith') { if (near) a.pose('idle', a.ph / 3, dt, .4); else { const t = a.ph / 2.3; a.pose('work', t, dt, .4); const k = t % 1, hit = [.02, .46].some(h => k >= h && (a.k0 ?? 0) < h); a.k0 = k; if (hit) { this.fx.sparks(20.2, .95, 26.8, 12, FIRE, 3.2, null, 3); this.fx.lamp(20.2, 1.2, 26.8, 4, [2.2, 1, .3], .25); this.say && this.say('clang', d); } } }
      else a.pose(near ? 'talk' : 'idle', a.ph / (near ? 3.6 : 4), dt, .5); a.root.visible = true; }
  }
  back(a) {"""),
 ("this.pool[a.K.name].push(a); }","this.pool[a.key].push(a); }"),
 ("s.i === 'shield1' ? 's_round' : 's_kite'","s.i === 'shield1' ? 's_round' : 's_kite'"),
 ("a = this.pool[f.k].pop(); if (!a) { a = new Actor(this.A.kind[f.k],","const body = FOES[f.k].body; a = (this.pool[f.k] ||= []).pop(); if (!a) { a = new Actor(this.A.kind[body],"),
 (": { roughness: .75 }); if (",": { roughness: .75 }); a.key = f.k; if (f.k === 'arch') { const [n, s] = WEAPON.bow, g = this.A.held[n]; if (g) a.give('left', g.geo, g.mat, s); } if ("),
 ("a.root.scale.setScalar(this.A.kind[f.k].h * f.size);","const hh = this.A.kind[body].h * f.size, fat = f.k === 'bloat' ? 1.22 : 1; a.root.scale.set(hh * fat, hh, hh * fat);"),
 ("a.u.uTint.value.set(f.elite ? 0xffc9a0 : 0xffffff);","a.tint = f.mods.length ? MOD[f.mods[0]] : f.elite ? 0xffc9a0 : f.k === 'bloat' ? 0xc4dc9a : f.k === 'arch' ? 0xd8d4e8 : 0xffffff; a.u.uTint.value.set(a.tint); a.cold = false;"),
 ("this.tl.load(`a/i_${n}.webp`)","this.tl.load(art(`i_${n}.webp`))"),
 ("blade = hot ? [1, .45, .1] : [.55, .62, .78],","blade = hot ? [1, .45, .1] : s.look === 'frost' ? [.3, .7, 1.2] : [.55, .62, .78],"),
 ("p.dur * .42, blade, !p.flip,","p.dur * .42, v.dark ? [.7, .3, 1.3] : blade, !p.flip,"),
 ("case 'burn': F.sparks(v.x, v.y * .5, v.z, 3, FIRE, 1.4, null, 2); break;","""case 'burn': F.sparks(v.x, v.y * .5, v.z, 3, FIRE, 1.4, null, 2); break;
      case 'catch': for (let i = 0; i < 9; i++) { const k = i / 9; F.ember(v.fx + (v.x - v.fx) * k, .8 + sin(k * PI) * .6, v.fz + (v.z - v.fz) * k, FIRE, .16); } break;
      case 'storm': F.shock(v.x, v.z, 2.6, .4, [.9, .7, .4]); break;
      case 'shout': F.shock(v.x, v.z, 5.5, .7, [1, .72, .3]); break;
      case 'dawn': F.shock(v.x, v.z, 3.2, .4, [1, .92, .6]); F.lamp(v.x, 1.2, v.z, 6, [3, 2.6, 1.6], .3); break;
      case 'frost': F.shock(v.x, v.z, v.r, .6, [.4, .8, 1.2]); F.lamp(v.x, 1, v.z, 8, [.8, 2, 4], .6); for (let i = 0; i < 30; i++) { const a = random() * TAU, d = R(.5, v.r); F.glow.add(v.x + sin(a) * d, R(.1, 1.2), v.z + cos(a) * d, 0, R(-.2, .4), 0, R(.6, 1.2), .13, [.6, .85, 1.2], 1); } break;
      case 'ting': F.sparks(v.x, 1.1, v.z, 12, [.7, .85, 1.2], 4); F.lamp(v.x, 1.1, v.z, 4, [1.4, 1.8, 2.6], .2); break;
      case 'giant': F.shock(v.x, v.z, 4, .7, [1, .6, .2]); F.shake = max(F.shake, .4); F.lamp(v.x, 1.4, v.z, 9, [4, 2, .8], .9); break;
      case 'phoenix': F.shock(v.x, v.z, 5.4, .9, [1, .5, .12]); F.shake = .6; F.lamp(v.x, 1.6, v.z, 13, [7, 3, .8], 1.4); for (let i = 0; i < 70; i++) { const a = random() * TAU, d = R(0, 1.8); F.ember(v.x + sin(a) * d, R(0, 2.6), v.z + cos(a) * d, FIRE, .2); } break;
      case 'gas': F.puff(v.x, .5, v.z, 26, [.3, .5, .12], 1.5, .5, 4); F.shock(v.x, v.z, v.r, .45, [.4, .9, .15]); F.lamp(v.x, 1, v.z, 6, [1, 2.4, .4], .5); F.shake = max(F.shake, .25); break;
      case 'chip': this.jolt = { p: v.p, t: .3 }; F.chips(v.x, .9, v.z, 8, [.3, .28, .34], null, 3); F.sparks(v.x, 1, v.z, 8, VIO, 3.4); break;
      case 'seal': this.stage.smash(v.p); F.chips(v.x, .8, v.z, 26, [.3, .28, .34], null, 4.5); F.puff(v.x, .3, v.z, 12, [.3, .24, .36], 1.1, .42, 2.6); F.shock(v.x, v.z, 5, .8, [.65, .28, 1]); F.lamp(v.x, 1.2, v.z, 10, [3, 1, 5], 1); F.sparks(v.x, 1, v.z, 30, VIO, 6, null, 4); F.shake = max(F.shake, .5); break;
      case 'way': { const e = this.sim.exitAt; F.shock(e.x, e.z, 4, .9, [.3, .65, 1.1]); F.lamp(e.x, 1.2, e.z, 9, [1, 2.4, 5], 1.2); break; }
      case 'draw': break;"""),
 ("if (v.k === 'boss') { F.shake = 1;","if (v.k === 'boss' || v.elite === 'stairs') { F.shake = 1;"),
 ("    this.light.see(p.x, p.z, dt, S.open); this.stage.step(dt, S.open);","    this.light.see(p.x, p.z, dt, S.open); this.stage.step(dt, S.open, !!S.exitAt); this.gates(dt); if (S.town) this.folks(dt); if (this.jolt) { this.jolt.t -= dt; this.stage.jolt(this.jolt.p, max(0, this.jolt.t)); if (this.jolt.t <= 0) this.jolt = null; }"),
 ("let w = 0; for (const s of S.shots) if (s.k === 'wave') {","let w = 0, ar = 0; for (const s of S.shots) if (s.k === 'arrow') { const m = F.arrows[ar++]; if (m) { m.visible = this.light.at(s.x, s.z) > .05; m.position.set(s.x, 1.05, s.z); m.rotation.y = s.a; } } else if (s.k === 'wave') {"),
 ("F.waves[w].visible = false;","F.waves[w].visible = false; for (; ar < F.arrows.length; ar++) F.arrows[ar].visible = false; F.blades.forEach((m, i) => { const q = S.storms[i]; m.visible = !!q; if (!q) return; m.position.set(q.x, .9, q.z); m.rotation.y = q.t * 15; m.scale.setScalar(q.r); m.material.uniforms.uA.value = .85 * min(1, q.t * 5) * min(1, (q.dur - q.t) * 3); m.material.uniforms.uC.value.setRGB(.9, .62, .3); if (random() < dt * 30) F.sparks(q.x + sin(q.t * 15) * q.r * .7, .8, q.z + cos(q.t * 15) * q.r * .7, 1, FIRE, 2.4); });"),
 ("A.root.position.set(p.x, y, p.z);","const big = p.giant > 0 ? 1 + .28 * min(1, p.giant * 3) * min(1, (8 - p.giant) * 5) : 1; A.root.scale.setScalar(this.A.kind.knight.h * big); if (p.giant > 0 && random() < dt * 22) this.fx.ember(p.x + R(-.6, .6), R(0, 2), p.z + R(-.6, .6), [1, .6, .2], .15); if (p.dark > 0 && random() < dt * 24) this.fx.glow.add(p.x + R(-.4, .4), R(.1, 1.5), p.z + R(-.4, .4), 0, .5, 0, .5, .16, [.5, .2, 1], .8); if (p.rich > 0 && random() < dt * 12) this.fx.ember(p.x + R(-.4, .4), R(.2, 1.6), p.z + R(-.4, .4), [1, .8, .2], .1); if (p.safe > .5 && st !== 'roll') this.fx.glow.add(p.x, 1, p.z, 0, 0, 0, .05, 2.6, [.25, .4, .7], .28);\n    A.root.position.set(p.x, y, p.z);"),
 ("ring.scale.setScalar(s.reach + .3);","ring.scale.setScalar((p.wide || s.reach) + .15);"),
 ("const g = f.k === 'boss', sp = FOES[f.k].sp;","const g = f.k === 'boss', body = FOES[f.k].body; if ((f.ice > 0) !== a.cold) { a.cold = f.ice > 0; a.u.uTint.value.set(a.cold ? 0x7fc4ff : a.tint); }"),
 ("f.k === 'ghoul' ? 2.7 : 1.9) : .42);","body === 'ghoul' ? 2.7 * f.size : 1.9 * f.size) : .42);"),
 (": 'hit';",": f.act === 'shoot' ? 'shoot' : 'hit';"),
 ("    else if (f.stun > 0) { a.pose('idle', a.ph * 2.5, dt, .1); }","    else if (f.stun > 0) { if (!a.cold) a.pose('idle', a.ph * 2.5, dt, .1); }"),
 ("if (f.act === 'dash') a.pose('roar', .1 + f.t / f.dur * .25, dt, .12); else a.pose(act,","if (f.act === 'dash') a.pose(g ? 'roar' : 'walk', g ? .1 + f.t / f.dur * .25 : .2, dt, .12); else a.pose(act,"),
 ("if (f.act === 'dash') a.pose('dash', this.t * 2.6, dt, .08);","if (f.act === 'dash') a.pose(g ? 'dash' : 'walk', this.t * 2.6, dt, .08);"),
 ("if (f.stun > 0) a.root.rotation.z","if (f.stun > 0 && !a.cold) a.root.rotation.z"),
 ("if (f.k === 'cult' && f.st === 'wind') {","if (f.act === 'dash' && !g && f.st === 'hit' && random() < dt * 40) this.fx.puff(f.x, .1, f.z, 1, [.32, .29, .26], .8, .35, 1); if (f.k === 'cult' && f.st === 'wind') {"),
 ("if (f.elite && f.st !== 'dead' && random() < dt * 5) this.fx.ember(f.x + R(-.4, .4), R(.2, 1.6), f.z + R(-.4, .4), [1, .55, .2], .1);","if (f.elite && f.st !== 'dead' && random() < dt * 6) this.fx.ember(f.x + R(-.4, .4), R(.2, 1.6), f.z + R(-.4, .4), f.mods.includes('volt') ? [.7, .4, 1] : f.mods.includes('fast') ? [.5, .8, 1.1] : [1, .55, .2], .11); if (f.weak > 0 && f.st !== 'dead' && random() < dt * 5) this.fx.glow.add(f.x + R(-.3, .3), FOES[f.k].h * f.size, f.z + R(-.3, .3), 0, -.6, 0, .6, .12, [.9, .7, .3], .7);"),
 ("  camera(dt) {","  /* 푸른 문: 마을과 던전을 잇는 문, 대장이 쓰러진 자리의 나가는 문 */\n  gates(dt) { const S = this.sim, L = [S.door, S.exitAt && S.exitAt.portal ? S.exitAt : null]; this.fx.doors.forEach((m, i) => { const d = L[i]; m.visible = !!d; if (!d) { m.k = 0; return; } m.k = min(1, (m.k || 0) + dt * 1.8); m.material.uniforms.uA.value = m.k; m.position.set(d.x, .02, d.z); if (random() < dt * 16) this.fx.glow.add(d.x + R(-.6, .6), R(.1, 2.4), d.z + R(-.6, .6), 0, R(.2, .7), 0, .9, .1, [.4, .7, 1.2], .9); }); }\n  camera(dt) {"),
])
save('blackbell-view.js',s)
f=open('blackbell-fx.js',encoding='utf8').read()
f=reps(f,[("  lamp(x, y, z, r, col, dur) {","  /* 층이 바뀔 때 남은 효과를 지움 */\n  clear() { this.lamps = []; this.rings = []; this.shake = 0; for (const d of [this.glow, this.dust]) { d.D.fill(0); d.S.fill(0); d.step(0); } for (const q of this.arcs) q.m.visible = false; for (const m of [...this.beams, ...this.waves, ...this.blades, ...this.arrows, ...this.doors, this.ring]) m.visible = false; }\n  lamp(x, y, z, r, col, dur) {")]); save('blackbell-fx.js',f)
