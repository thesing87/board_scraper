// 게임 '검은 종'의 화면: 카메라, 주인공을 따르는 빛, 캐릭터, 떨어진 물건, 싸움에서 일어난 일을 효과로
import * as T from '/vendor/three/three.module.min.js';
import { FOES } from './blackbell-sim.js';
import { Light, U, lit } from './blackbell-light.js';
import { Stage } from './blackbell-stage.js';
import { Kind, Actor, unpack } from './blackbell-actor.js';
import { Fx, R } from './blackbell-fx.js';
const { PI, sin, cos, min, max, abs, hypot, random, exp } = Math, TAU = PI * 2;
export const RC = ['#c9c2b4', '#6f9dff', '#ffd23f', '#ff8a2a'], RGB = [[.7, .68, .62], [.3, .5, 1], [1, .78, .2], [1, .42, .08]];
/* 그림의 주소. 30일 동안 저장되므로 그림을 바꾸면 VER를 올릴 것 */
export const VER = 1, art = n => `/blackbell/${n.replaceAll('_', '-')}?v=${VER}`;
const KINDS = { knight: 1.92, skel: 1.8, ghoul: 1.72, cult: 1.86, boss: 3.5, smith: 1.86, trader: 1.72 }, GLOW = ['boss', 'cult'], FIRE = [1, .5, .16], BONE = [.72, .66, .52], ASH = [.16, .15, .15], VIO = [.75, .25, 1];
const WEAPON = { sword: ['w_sword', 1.18], axe: ['w_axe', 1.15], hammer: ['w_hammer', 1.08], ember: ['w_ember', 1.3], rust: ['w_rust', 1.05], cleaver: ['w_cleaver', 1.75], frost: ['w_frost', 1.26], mace: ['w_mace', 1.08], scythe: ['w_scythe', 1.62], smith: ['w_smith', .62], bow: ['w_bow', 1.35] };
const MOD = { fast: 0x9fc8ff, fire: 0xff9a66, tough: 0xd8c49a, volt: 0xb9a2ff };

export async function loadArt(tick) {
  const tl = new T.TextureLoader(), A = { prop: {}, kind: {}, held: {}, mat: {}, icon: {} }; let done = 0, all = 0;
  const step = p => { all++; return p.then(v => { tick && tick(++done, all); return v; }); };
  const tex = (u, c = true, wrap = null, flip = false) => step(tl.loadAsync(art(u)).then(t => { if (c) t.colorSpace = T.SRGBColorSpace; t.flipY = flip; t.anisotropy = 4; if (wrap) t.wrapS = t.wrapT = wrap; return t; })), js = u => step(fetch(art(u)).then(r => { if (!r.ok) throw new Error(u); return r.json(); }));
  const W = T.MirroredRepeatWrapping, [props, fl, fn, bo, bn, wa, wn, ya, yn, ea, en] = await Promise.all([js('props.json'), tex('floor.webp', 1, W, true), tex('floor_n.webp', 0, W, true), tex('boss.webp', 1, W, true), tex('boss_n.webp', 0, W, true), tex('wall.webp', 1, W, true), tex('wall_n.webp', 0, W, true), tex('yard.webp', 1, W, true), tex('yard_n.webp', 0, W, true), tex('earth.webp', 1, W, true), tex('earth_n.webp', 0, W, true)]);
  const M = (o, l) => lit(new T.MeshStandardMaterial({ metalness: 0, ...o }), l), n2 = v => new T.Vector2(v, v);
  A.mat.floor = M({ map: fl, normalMap: fn, normalScale: n2(1.1), roughness: .62 }, { off: 0, spec: .9, grain: 1 }); A.mat.boss = M({ map: bo, normalMap: bn, normalScale: n2(.7), roughness: .42 }, { off: 0, spec: 1.2, grain: 1 }); A.mat.trim = M({ color: 0x3f3b39, roughness: .8, vertexColors: true }, { wall: true, cut: true, spec: .7, grain: 2 }); A.mat.wall = M({ map: wa, normalMap: wn, normalScale: n2(1.3), roughness: .8, vertexColors: true }, { wall: true, cut: true, spec: .6 }); A.mat.yard = M({ map: ya, normalMap: yn, normalScale: n2(.9), roughness: .7 }, { off: 0, spec: .8, grain: 1 }); A.mat.earth = M({ map: ea, normalMap: en, normalScale: n2(1), roughness: .9 }, { off: 0, spec: .4, grain: 1 }); A.mat.iron = M({ color: 0x4a4440, roughness: .45 }, { spec: 1.4 });
  await Promise.all([...Object.entries(props).map(async ([k, j]) => { const g = unpack(j), [map, nm, em] = await Promise.all([tex(k + '.webp'), j.n ? tex(k + '_n.webp', 0) : null, k === 'w_ember' ? tex(k + '_e.webp') : null]), m = M({ map, normalMap: nm, roughness: /^[ws]_/.test(k) ? .38 : .72, ...(k === 'w_ember' ? { emissive: 0xffffff, emissiveMap: em, emissiveIntensity: 2.6 } : {}) }, { cut: ['pillar', 'statue'].includes(k), spec: /^[ws]_/.test(k) ? 1.5 : .8 }); (/^[ws]_/.test(k) ? A.held : A.prop)[k] = { geo: g, mat: m }; }),
    ...Object.entries(KINDS).map(async ([k, h]) => { const [j, map, n, e] = await Promise.all([js(`c_${k}.json`), tex(`c_${k}.webp`), tex(`c_${k}_n.webp`, 0), GLOW.includes(k) ? tex(`c_${k}_e.webp`) : null]); A.kind[k] = new Kind(k, j, { map, n, e }, h); })]);
  return A;
}

export class View {
  constructor(cv, art) {
    this.A = art; const r = this.r = new T.WebGLRenderer({ canvas: cv, antialias: true, powerPreference: 'high-performance' }); r.toneMapping = T.ACESFilmicToneMapping; r.toneMappingExposure = 1.12; r.shadowMap.enabled = true; r.shadowMap.type = T.PCFShadowMap; r.setClearColor(0x040406);
    this.sc = new T.Scene(); this.cam = new T.PerspectiveCamera(36, 1, 2, 70); this.sc.add(this.hemi = new T.HemisphereLight(0x6f8cd8, 0x20242e, .5));
    const s = this.sun = new T.SpotLight(0xf3ecff, 30, 15, 1.16, .6, 1.15); s.castShadow = true; s.shadow.mapSize.set(1024, 1024); s.shadow.camera.near = .8; s.shadow.camera.far = 14; s.shadow.bias = -.002; s.shadow.normalBias = .03; s.shadow.radius = 2.5; this.sc.add(s, s.target);
    this.fx = new Fx(this.sc); this.hero = new Actor(art.kind.knight, { roughness: .4 }); this.sc.add(this.hero.root); this.look = ''; this.pool = {}; this.folk = []; this.foes = new Map(); this.items = []; this.icons = {}; this.tl = new T.TextureLoader();
    this.at = new T.Vector3(); this.q = 1; this.slow = 0; this.t = 0; this.pt = 0; this.dead = 0; this.kick = new T.Vector3(); this.hot = 0; this.quality(1); this.tmp = new T.Vector3(); this.lootBits();
  }
  quality(q) { this.q = q; this.r.setPixelRatio(min(devicePixelRatio || 1, 2) * q); this.size(); }
  size() { const w = innerWidth, h = innerHeight; this.w = w; this.h = h; this.r.setSize(w, h, false); const a = w / h, c = this.cam; c.aspect = a; const tall = a < .8; c.fov = tall ? 45 : a < 1.3 ? 40 : 34; const t = Math.tan(c.fov * PI / 360); this.dist = max(tall ? 4.5 / (t * a) : 0, 5.6 / t); this.dist = min(this.dist, 26); c.updateProjectionMatrix(); this.fx && (this.fx.glow.px.value = this.fx.dust.px.value = h * this.r.getPixelRatio() / 2 / t); }
  setFloor(sim) {
    if (this.stage) { this.sc.remove(this.stage.root); this.stage.free(); this.light.free(); } for (const [, a] of this.foes) this.back(a); this.foes.clear(); for (const i of this.items) i.free = true;
    this.fx.clear(); this.wait = []; this.lx = this.lz = this.la = null; this.lx = undefined; this.lz = undefined; this.la = undefined; for (const a of this.folk) { this.sc.remove(a.root); a.free(); } this.folk = []; this.sim = sim; this.hemi.intensity = sim.F.town ? 1.1 : .5; this.sun.intensity = sim.F.town ? 23 : 30; this.sun.color.set(sim.F.town ? 0xc9d8ff : 0xf3ecff); this.light = new Light(sim.F); this.stage = new Stage(sim.F, this.A); this.sc.add(this.stage.root); const p = sim.p; this.at.set(p.x, 0, p.z); this.dead = 0; this.dress(); if (sim.F.town) this.people(); for (let i = 0; i < 30; i++) this.light.see(p.x, p.z, .1, false);
  }
  /* 마을 사람: 대장장이는 망치질, 상인은 손짓 */
  people() { for (const q of this.sim.F.people) if (this.A.kind[q.k]) { const a = new Actor(this.A.kind[q.k], { roughness: .7 }); a.root.position.set(q.x, 0, q.z); a.root.rotation.y = q.a; a.ph = random(); a.q0 = q; if (q.k === 'smith') { const [n, s] = WEAPON.smith, g = this.A.held[n]; if (g) a.give('weapon', g.geo, g.mat, s); } this.sc.add(a.root); this.folk.push(a); } }
  folks(dt) {
    const p = this.sim.p; for (const a of this.folk) { const q = a.q0, d = hypot(p.x - q.x, p.z - q.z), near = d < 3.4, to = near ? Math.atan2(p.x - q.x, p.z - q.z) : q.a; let e = (to - a.root.rotation.y + PI * 3) % TAU - PI; a.root.rotation.y += e * min(1, dt * 4); a.ph += dt;
      if (q.k === 'smith') { if (near) a.pose('idle', a.ph / 3, dt, .4); else { const t = a.ph / 2.3; a.pose('work', t, dt, .4); const k = t % 1, hit = [.02, .46].some(h => k >= h && (a.k0 ?? 0) < h); a.k0 = k; if (hit) { this.fx.sparks(20.2, .95, 26.8, 12, FIRE, 3.2, null, 3); this.fx.lamp(20.2, 1.2, 26.8, 4, [2.2, 1, .3], .25); this.say && this.say('clang', d); } } }
      else a.pose(near ? 'talk' : 'idle', a.ph / (near ? 3.6 : 4), dt, .5); a.root.visible = true; }
  }
  back(a) { a.root.visible = false; a.u.uGone.value = 0; this.pool[a.key].push(a); }
  // 손에 든 것과 방패
  dress() { const h = this.sim.h, w = h.gear.weapon, s = h.gear.shield, k = (w ? w.look : 'sword') + '|' + (s ? s.i : ''); if (k === this.look) return; this.look = k; const W = WEAPON[w ? w.look : 'sword'], g = this.A.held[W[0]] || this.A.held.w_rust; this.hero.give('weapon', g.geo, g.mat, W[1]); const sh = s && this.A.held[s.i === 'shield1' ? 's_round' : 's_kite']; this.hero.give('arm', sh && sh.geo, sh && sh.mat, s && s.i === 'shield1' ? .74 : .95); this.hot = w && w.look === 'ember' ? 1 : 0; }
  foe(f) {
    let a = this.foes.get(f.id); if (a) return a; const body = FOES[f.k].body; a = (this.pool[f.k] ||= []).pop(); if (!a) { a = new Actor(this.A.kind[body], f.k === 'boss' ? { emissiveIntensity: 3.2, roughness: .5 } : f.k === 'cult' ? { emissiveIntensity: 5, roughness: .8 } : { roughness: .75 }); a.key = f.k; if (f.k === 'arch') { const [n, s] = WEAPON.bow, g = this.A.held[n]; if (g) a.give('left', g.geo, g.mat, s); } if (f.k === 'skel' || f.k === 'boss') { const W = WEAPON[f.k === 'boss' ? 'cleaver' : 'rust'], g = this.A.held[W[0]]; a.give('weapon', g.geo, g.mat, f.k === 'boss' ? 2.5 : W[1]); } this.sc.add(a.root); }
    a.first = true; a.w = 1; const hh = this.A.kind[body].h * f.size, fat = f.k === 'bloat' ? 1.22 : 1; a.root.scale.set(hh * fat, hh, hh * fat); a.ph = random(); a.u.uFlash.value = a.u.uGone.value = 0; a.tint = f.mods.length ? MOD[f.mods[0]] : f.elite ? 0xffc9a0 : f.k === 'bloat' ? 0xc4dc9a : f.k === 'arch' ? 0xd8d4e8 : 0xffffff; a.u.uTint.value.set(a.tint); a.cold = false; a.deadT = 0; a.v = 0; this.foes.set(f.id, a); return a;
  }
  // ── 떨어진 물건 ──
  lootBits() {
    const g = new T.CylinderGeometry(.075, .075, .022, 10), p = [], n = []; const v = new T.Vector3(), m = new T.Matrix4(), q = new T.Quaternion(); const pos = [], nor = [], idx = []; let b = 0;
    for (let i = 0; i < 9; i++) { q.setFromEuler(new T.Euler(R(-.35, .35), R(0, 6), R(-.35, .35))); m.compose(v.set(i ? cos(i * 2.4) * .06 * Math.sqrt(i) * 1.1 : 0, .03 + (i < 3 ? .05 : 0) + i * .003, i ? sin(i * 2.4) * .066 * Math.sqrt(i) : 0), q, new T.Vector3(1, 1, 1)); const c = g.clone().applyMatrix4(m), P = c.attributes.position, N = c.attributes.normal; for (let k = 0; k < P.count; k++) { pos.push(P.getX(k), P.getY(k), P.getZ(k)); nor.push(N.getX(k), N.getY(k), N.getZ(k)); } for (const k of c.index.array) idx.push(k + b); b += P.count; }
    this.goldG = new T.BufferGeometry(); this.goldG.setAttribute('position', new T.Float32BufferAttribute(pos, 3)); this.goldG.setAttribute('normal', new T.Float32BufferAttribute(nor, 3)); this.goldG.setIndex(idx); this.goldM = lit(new T.MeshStandardMaterial({ color: 0xd8921c, roughness: .4, emissive: 0x3a1c00, emissiveIntensity: .5 }), { spec: 1.2 });
    this.iconG = new T.PlaneGeometry(.78, .78);
  }
  icon(n) { return this.icons[n] ||= (() => { const t = this.tl.load(art(`i_${n}.webp`)); t.colorSpace = T.SRGBColorSpace; return new T.MeshBasicMaterial({ map: t, transparent: true, alphaTest: .25, side: T.DoubleSide, toneMapped: false }); })(); }
  loot(dt) {
    const L = this.sim.loot, seen = new Set(L); for (const i of this.items) if (!i.free && !seen.has(i.l)) { i.free = true; i.o.visible = false; if (i.beam) i.beam.visible = false; i.beam = null; }
    for (const l of L) {
      let i = this.items.find(q => !q.free && q.l === l); if (!i) { i = this.items.find(q => q.free); if (!i) { i = { o: new T.Mesh(this.iconG, this.goldM) }; i.o.frustumCulled = false; this.sc.add(i.o); this.items.push(i); } i.free = false; i.l = l; i.spin = random() * 6; const n = l.key ? 'key' : l.pot ? 'potion' : l.it ? l.it.i : ''; i.flat = !n; i.o.geometry = n ? this.iconG : this.goldG; i.o.material = n ? this.icon(n) : this.goldM; i.o.castShadow = !n; i.o.scale.setScalar(n ? 1 : 1); i.o.rotation.set(0, i.spin, 0); i.rar = l.key ? 3 : l.it ? l.it.rar : -1; i.beam = null; if (i.rar >= 2) { i.beam = this.fx.beams.find(b => !b.visible) || null; if (i.beam) { i.beam.material.uniforms.uC.value.setRGB(...RGB[i.rar].map(v => v * (i.rar > 2 ? 1.5 : .8))); i.beam.visible = true; } } }
      const vis = this.light.at(l.x, l.z); i.o.visible = vis > .15; if (i.flat) { i.o.position.set(l.x, (l.y || 0) + .0, l.z); } else { i.o.position.set(l.x, (l.y || 0) + .5 + sin(this.t * 2.4 + i.spin) * .05, l.z); i.o.quaternion.copy(this.cam.quaternion); if (l.y > 0) i.o.rotateZ(l.t * 14); }
      if (i.beam) { i.beam.visible = vis > .15 && !(l.y > 0); i.beam.position.set(l.x, 0, l.z); const g = min(1, (l.t - .55) * 3); i.beam.scale.set(1.4, (i.rar > 2 ? 5 : 2.6) * max(.01, g), 1.4); if (i.rar > 2 && random() < dt * 14) this.fx.ember(l.x + R(-.3, .3), .2, l.z + R(-.3, .3), RGB[3], .08); }
    }
  }
  // ── 싸움에서 일어난 일 → 효과 ──
  on(v) {
    const F = this.fx, p = this.sim.p, s = this.sim.s, hot = this.hot, blade = hot ? [1, .45, .1] : s.look === 'frost' ? [.3, .7, 1.2] : [.55, .62, .78], near = (x, z) => this.light.at(x, z) > .12;
    switch (v.e) {
      case 'swing': this.later(p.dur * .24, () => p.st === 'cut' && F.slash(p.x + sin(p.a) * .2, 1.05, p.z + cos(p.a) * .2, p.a, s.reach + .25, p.dur * .42, v.dark ? [.7, .3, 1.3] : blade, !p.flip, s.kind === 'hammer' ? .5 : .16, hot)); break;
      case 'wave': F.lamp(p.x, 1, p.z, 6, [3, 1.2, .3], .35); break;
      case 'leap': F.puff(p.x, .1, p.z, 7, [.3, .27, .24], .7, .3); break;
      case 'slam': F.shock(p.x, p.z, 3.5, .5); F.shock(p.x, p.z, 2.2, .35, [1, .8, .5]); F.lamp(p.x, 1, p.z, 8, [4, 2, .7], .5); F.sparks(p.x, .2, p.z, 34, FIRE, 6, null, 3); F.puff(p.x, .15, p.z, 16, [.32, .29, .26], 1.1, .4, 3.2); F.chips(p.x, .3, p.z, 16, [.3, .28, .27], null, 4.5); F.shake = max(F.shake, .55); break;
      case 'bell': F.shock(v.x, v.z, 4.3, .6, [.4, .6, 1]); F.lamp(v.x, 1, v.z, 8, [1, 1.8, 4], .5); F.shake = max(F.shake, .35); break;
      case 'roll': F.puff(v.x, .1, v.z, 5, [.3, .27, .24], .6, .28); break;
      case 'hit': if (!near(v.x, v.z)) break; F.sparks(v.x, v.y * .6, v.z, v.crit ? 16 : 7, v.crit ? [1, .75, .3] : FIRE, v.crit ? 6 : 4, v.a); if (v.k === 'skel') F.chips(v.x, v.y * .6, v.z, v.crit ? 7 : 3, BONE, v.a); else F.puff(v.x, v.y * .55, v.z, 2, v.k === 'boss' ? [.9, .3, .08] : ASH, .45, .4, 1.6); if (v.crit) { F.lamp(v.x, 1.2, v.z, 4, [2.4, 1.2, .4], .18); F.shake = max(F.shake, .16); } break;
      case 'burn': F.sparks(v.x, v.y * .5, v.z, 3, FIRE, 1.4, null, 2); break;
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
      case 'draw': break;
      case 'die': if (!near(v.x, v.z)) break; if (v.k === 'skel') F.chips(v.x, .9, v.z, 12, BONE, null, 3.4); F.puff(v.x, .7, v.z, 5, ASH, .9, .42, 1.3); if (v.k === 'boss' || v.elite === 'stairs') { F.shake = 1; F.lamp(v.x, 2, v.z, 14, [6, 2.4, .6], 1.6); F.shock(v.x, v.z, 7, 1); F.sparks(v.x, 1.6, v.z, 60, FIRE, 8, null, 5); } break;
      case 'hurt': F.sparks(v.x, 1.1, v.z, 6, [1, .8, .55], 3.5, v.a); F.shake = max(F.shake, v.big ? .5 : .2); this.hurtT = 1; break;
      case 'burst': F.shock(v.x, v.z, v.r, .4); F.lamp(v.x, 1, v.z, 6, [3, 1.2, .3], .35); break;
      case 'urn': this.stage.smash(v.p); F.chips(v.p.x, .35, v.p.z, 13, [.42, .27, .18], null, 3); F.puff(v.p.x, .2, v.p.z, 4, [.34, .28, .22], .6, .35); break;
      case 'chest': this.chest = { p: v.p, t: 0 }; F.lamp(v.p.x, .8, v.p.z, 6, [3, 2, .6], 1.4); F.sparks(v.p.x, .7, v.p.z, 26, [1, .8, .3], 3, null, 4); break;
      case 'altar': F.shock(p.x, p.z, 2.6, .8, [.3, .7, 1]); F.lamp(p.x, 1, p.z, 7, [.8, 2, 4], 1.2); for (let i = 0; i < 26; i++) F.ember(p.x + R(-.8, .8), R(0, 1), p.z + R(-.8, .8), [.35, .7, 1], .13); break;
      case 'potion': for (let i = 0; i < 16; i++) F.ember(p.x + R(-.5, .5), R(0, 1.2), p.z + R(-.5, .5), [1, .16, .12], .13); break;
      case 'level': F.shock(p.x, p.z, 3.4, .9, [1, .8, .35]); F.lamp(p.x, 1.4, p.z, 9, [4, 3, 1.2], 1.4); for (let i = 0; i < 40; i++) F.ember(p.x + R(-.9, .9), R(0, 1.8), p.z + R(-.9, .9), [1, .8, .35], .15); break;
      case 'gate': F.puff((this.stage.gate.position.x), .1, this.stage.gate.position.z, 14, [.32, .29, .26], 1, .4, 2); F.shake = max(F.shake, .4); break;
      case 'chant': F.lamp(v.x, 1.7, v.z, 4, [1.2, .3, 1.6], .7); break;
      case 'bolt': F.lamp(v.x, 1.2, v.z, 4, [1.5, .4, 2], .25); break;
      case 'fizz': F.sparks(v.x, .9, v.z, 8, VIO, 2.4); break;
      case 'crash': F.sparks(v.x, .2, v.z, 14, FIRE, 4.5, null, 3); F.puff(v.x, .1, v.z, 8, [.32, .29, .26], .9, .4, 2.4); F.shake = max(F.shake, .4); break;
      case 'quake': F.shock(v.x, v.z, 4.2, .55, [1, .35, .1]); F.lamp(v.x, 1, v.z, 10, [5, 1.6, .4], .6); F.puff(v.x, .15, v.z, 18, [.32, .29, .26], 1.3, .42, 4); F.chips(v.x, .3, v.z, 16, [.28, .26, .25], null, 5); F.shake = .9; break;
      case 'dash': F.puff(v.x, .1, v.z, 8, [.32, .29, .26], 1, .4, 2); break;
      case 'roar': F.shake = max(F.shake, .7); F.shock(v.x, v.z, 6, .9, [.9, .25, .08]); break;
      case 'rise': F.puff(v.x, .1, v.z, 6, [.3, .27, .24], .8, .4); F.chips(v.x, .1, v.z, 6, [.3, .28, .26], null, 2); F.lamp(v.x, .6, v.z, 3.4, [1.2, .4, .12], .8); break;
      case 'boss': F.shake = max(F.shake, .5); break;
    }
  }
  later(t, f) { (this.wait ||= []).push([t, f]); }
  // ── 한 장 ──
  frame(dt, alpha = 1) {
    const S = this.sim, p = S.p, F = this.fx, t = this.t += dt; U.uT.value = t; if (this.wait) this.wait = this.wait.filter(w => (w[0] -= dt) > 0 || (w[1](), false));
    this.light.see(p.x, p.z, dt, S.open); this.stage.step(dt, S.open, !!S.exitAt); this.gates(dt); if (S.town) this.folks(dt); if (this.jolt) { this.jolt.t -= dt; this.stage.jolt(this.jolt.p, max(0, this.jolt.t)); if (this.jolt.t <= 0) this.jolt = null; } this.player(dt); for (const f of S.foes) this.beast(f, dt); this.loot(dt);
    // 날아가는 것
    let w = 0, ar = 0; for (const s of S.shots) if (s.k === 'arrow') { const m = F.arrows[ar++]; if (m) { m.visible = this.light.at(s.x, s.z) > .05; m.position.set(s.x, 1.05, s.z); m.rotation.y = s.a; } } else if (s.k === 'wave') { const m = F.waves[w++]; if (m) { m.visible = true; m.position.set(s.x - sin(s.a) * .9, .85, s.z - cos(s.a) * .9); m.rotation.set(0, s.a, 0); if (random() < dt * 40) F.ember(s.x + R(-.6, .6), R(.4, 1), s.z + R(-.6, .6), FIRE, .12); } } else { const c = VIO; F.glow.add(s.x, .95, s.z, 0, 0, 0, .07, 1.0, [c[0] * .8, c[1] * .8, c[2]], .9); F.glow.add(s.x, .95, s.z, 0, 0, 0, .06, .42, [1, .85, 1], 1); if (random() < dt * 26) F.glow.add(s.x, .95, s.z, R(-.4, .4), R(-.2, .5), R(-.4, .4), .4, .22, c, .7); }
    for (; w < F.waves.length; w++) F.waves[w].visible = false; for (; ar < F.arrows.length; ar++) F.arrows[ar].visible = false; F.blades.forEach((m, i) => { const q = S.storms[i]; m.visible = !!q; if (!q) return; m.position.set(q.x, .9, q.z); m.rotation.y = q.t * 15; m.scale.setScalar(q.r); m.material.uniforms.uA.value = .85 * min(1, q.t * 5) * min(1, (q.dur - q.t) * 3); m.material.uniforms.uC.value.setRGB(.9, .62, .3); if (random() < dt * 30) F.sparks(q.x + sin(q.t * 15) * q.r * .7, .8, q.z + cos(q.t * 15) * q.r * .7, 1, FIRE, 2.4); }); if (this.chest) { this.chest.t += dt * 2.4; this.stage.bump(this.chest.p, this.chest.t); if (this.chest.t > 1) this.chest = null; }
    if (this.hot && p.st !== 'dead' && random() < dt * 16) { const v = this.tip(.35 + random() * .6); F.ember(v.x, v.y, v.z, FIRE, .07); }
    F.step(dt, S); this.camera(dt); this.r.render(this.sc, this.cam);
  }
  tip(k) { const v = this.tmp.set(0, k * 1.2 / this.A.kind.knight.h, 0); return this.hero.hold.localToWorld(v); }
  player(dt) {
    const p = this.sim.p, s = this.sim.s, A = this.hero, st = p.st; const vx = (p.x - (this.lx ?? p.x)) / max(dt, .001), vz = (p.z - (this.lz ?? p.z)) / max(dt, .001), v = hypot(vx, vz); this.lx = p.x; this.lz = p.z; this.sv = (this.sv || 0) + (min(v, 9) - (this.sv || 0)) * min(1, dt * 12); let y = 0, a = p.a, k = p.t / p.dur, lift = min(1, this.sv / 6), free = 1;
    const da = ((p.a - (this.la ?? p.a) + PI * 3) % TAU) - PI; this.la = p.a; this.va = (this.va || 0) + (da / max(dt, .001) - (this.va || 0)) * min(1, dt * 10);
    if (st === 'run') { this.pt += dt * s.ms / 3.05; A.pose('run', this.pt, dt, .13); } else if (st === 'idle') { this.pt = 0; A.pose('idle', t2(this.t), dt, .18); }
    else if (st === 'cut') A.pose(p.flip ? 'cut' : 'cut2', k, dt, .07); else if (st === 'spin') { A.pose('spin', k * 2, dt, .08); a = p.a + p.t * TAU * 2.55; lift = .9; } else if (st === 'wave') A.pose('wave', k, dt, .07);
    else if (st === 'leap') { A.pose('jump', k, dt, .06); y = sin(min(1, k) * PI) * 2.1; lift = .8 - k * .3; } else if (st === 'land') A.pose('slam', k, dt, .03); else if (st === 'roll') { A.pose('roll', k, dt, .05); free = .15; } else if (st === 'dead') { this.dead += dt; A.pose('down', this.dead / .95, dt, .1); free = .2; }
    const big = p.giant > 0 ? 1 + .28 * min(1, p.giant * 3) * min(1, (8 - p.giant) * 5) : 1; A.root.scale.setScalar(this.A.kind.knight.h * big); if (p.giant > 0 && random() < dt * 22) this.fx.ember(p.x + R(-.6, .6), R(0, 2), p.z + R(-.6, .6), [1, .6, .2], .15); if (p.dark > 0 && random() < dt * 24) this.fx.glow.add(p.x + R(-.4, .4), R(.1, 1.5), p.z + R(-.4, .4), 0, .5, 0, .5, .16, [.5, .2, 1], .8); if (p.rich > 0 && random() < dt * 12) this.fx.ember(p.x + R(-.4, .4), R(.2, 1.6), p.z + R(-.4, .4), [1, .8, .2], .1); if (p.safe > .5 && st !== 'roll') this.fx.glow.add(p.x, 1, p.z, 0, 0, 0, .05, 2.6, [.25, .4, .7], .28);
    A.root.position.set(p.x, y, p.z); A.root.rotation.y = a; A.wind(dt, lift, max(-1, min(1, -this.va * .12)), this.t, free); A.u.uFlash.value = p.hurt * .55; A.root.visible = true;
    const ring = this.fx.ring; if (st === 'spin') { ring.visible = true; ring.position.set(p.x, .95, p.z); ring.rotation.y = a + 1.2; ring.scale.setScalar((p.wide || s.reach) + .15); ring.material.uniforms.uA.value = min(1, p.t * 7) * min(1, (p.dur - p.t) * 6); ring.material.uniforms.uC.value.setRGB(1, .42, .1); if (random() < dt * 60) this.fx.sparks(p.x + sin(a) * s.reach * .8, .9, p.z + cos(a) * s.reach * .8, 1, FIRE, 3, a + 1.5); } else ring.visible = false;
  }
  beast(f, dt) {
    let a = this.foes.get(f.id); const vis = this.light.at(f.x, f.z), gone = f.st === 'dead' && a && a.deadT > 2.6; if (gone || f.st === 'dead' && !a) { if (a) { this.back(a); this.foes.delete(f.id); } return; } if (!a) { if (vis < .04) return; a = this.foe(f); }
    if (vis < .03 && f.st !== 'dead') { a.root.visible = false; if (vis === 0 && f.st === 'sleep') { this.back(a); this.foes.delete(f.id); } return; } a.root.visible = true;
    const g = f.k === 'boss', body = FOES[f.k].body; if ((f.ice > 0) !== a.cold) { a.cold = f.ice > 0; a.u.uTint.value.set(a.cold ? 0x7fc4ff : a.tint); } a.v += ((f.v || 0) - a.v) * min(1, dt * 12); a.ph += dt * (a.v > .3 ? a.v / (g ? 3.4 : body === 'ghoul' ? 2.7 * f.size : 1.9 * f.size) : .42); let y = 0;
    const act = g ? { cleave: 'cleave', quake: 'quake', dash: 'dash' }[f.act] || 'cleave' : f.act === 'shoot' ? 'shoot' : 'hit';
    if (f.st === 'dead') { a.deadT += dt; const c = f.k === 'boss' ? 1.5 : .6; a.pose('down', a.deadT / c, dt, .06); const w = g ? 1.7 : 1.05; a.u.uGone.value = max(0, (a.deadT - w) / 1.1); if (a.deadT > w && a.deadT < w + .9 && random() < dt * (g ? 90 : 26)) this.fx.ember(f.x + R(-.6, .6) * (g ? 2 : 1), R(.05, .5), f.z + R(-.6, .6) * (g ? 2 : 1), FIRE, .09); }
    else if (f.st === 'rise') { const q = min(1, f.t / .9); a.pose('down', 1 - q, dt, .01); y = -.5 * (1 - q); }
    else if (f.stun > 0) { if (!a.cold) a.pose('idle', a.ph * 2.5, dt, .1); }
    else if (g && f.call && f.wait > .15 && f.st === 'chase') a.pose('roar', 1 - f.wait / 1.1, dt, .12);
    else if (f.st === 'wind') { if (f.act === 'dash') a.pose(g ? 'roar' : 'walk', g ? .1 + f.t / f.dur * .25 : .2, dt, .12); else a.pose(act, f.t / f.dur * .5, dt, .1); }
    else if (f.st === 'hit') { if (f.act === 'dash') a.pose(g ? 'dash' : 'walk', this.t * 2.6, dt, .08); else a.pose(act, .5 + f.t / .3 * .22, dt, .05); }
    else if (f.st === 'rest' && f.t < f.dur * .55 && a.v < .3) a.pose(f.act === 'dash' ? 'idle' : act, .72 + f.t / f.dur * .5, dt, .1);
    else if (a.v > .3) a.pose('walk', a.ph, dt, .15); else a.pose('idle', a.ph, dt, .2);
    a.root.position.set(f.x, y, f.z); a.root.rotation.y = f.a; a.u.uFlash.value = f.flash * (f.st === 'dead' ? max(0, 1 - a.deadT * 6) : 1); if (f.stun > 0 && !a.cold) a.root.rotation.z = sin(this.t * 22) * .05; else a.root.rotation.z = 0;
    if (f.act === 'dash' && !g && f.st === 'hit' && random() < dt * 40) this.fx.puff(f.x, .1, f.z, 1, [.32, .29, .26], .8, .35, 1); if (f.k === 'cult' && f.st === 'wind') { const b = a.bones[a.K.names.indexOf('hand.R')].getWorldPosition(this.tmp); this.fx.glow.add(b.x, b.y + .12, b.z, 0, .2, 0, .09, .25 + f.t / f.dur * .7, VIO, .8); }
    if (f.burn > 0 && random() < dt * 14) this.fx.ember(f.x + R(-.3, .3), R(.4, 1.5), f.z + R(-.3, .3), FIRE, .14); if (g && f.hp < f.max * .5 && f.st !== 'dead' && random() < dt * 14) this.fx.ember(f.x + R(-1, 1), R(.5, 3), f.z + R(-1, 1), FIRE, .13);
    if (f.elite && f.st !== 'dead' && random() < dt * 6) this.fx.ember(f.x + R(-.4, .4), R(.2, 1.6), f.z + R(-.4, .4), f.mods.includes('volt') ? [.7, .4, 1] : f.mods.includes('fast') ? [.5, .8, 1.1] : [1, .55, .2], .11); if (f.weak > 0 && f.st !== 'dead' && random() < dt * 5) this.fx.glow.add(f.x + R(-.3, .3), FOES[f.k].h * f.size, f.z + R(-.3, .3), 0, -.6, 0, .6, .12, [.9, .7, .3], .7);
  }
  /* 푸른 문: 마을과 던전을 잇는 문, 대장이 쓰러진 자리의 나가는 문 */
  gates(dt) { const S = this.sim, L = [S.door, S.exitAt && S.exitAt.portal ? S.exitAt : null]; this.fx.doors.forEach((m, i) => { const d = L[i]; m.visible = !!d; if (!d) { m.k = 0; return; } m.k = min(1, (m.k || 0) + dt * 1.8); m.material.uniforms.uA.value = m.k; m.position.set(d.x, .02, d.z); if (random() < dt * 16) this.fx.glow.add(d.x + R(-.6, .6), R(.1, 2.4), d.z + R(-.6, .6), 0, R(.2, .7), 0, .9, .1, [.4, .7, 1.2], .9); }); }
  camera(dt) {
    const p = this.sim.p, c = this.cam, k = 1 - exp(-dt * 7), look = this.h > this.w ? .9 : .4; this.at.x += (p.x - this.at.x) * k; this.at.z += (p.z - this.at.z) * k; const el = .92, yaw = PI / 4, q = this.fx.shake ** 2 * .35, D = this.dist * (this.zoom || 1), sx = (random() - .5) * q, sy = (random() - .5) * q;
    U.uCam.value.set(sin(yaw) * cos(el), sin(el), cos(yaw) * cos(el)); c.position.set(this.at.x + U.uCam.value.x * D + sx, look + U.uCam.value.y * D + sy, this.at.z + U.uCam.value.z * D - sx); c.lookAt(this.at.x + sx, look + sy, this.at.z - sx); if (this.h > this.w) c.setViewOffset(this.w, this.h, 0, this.h * .045, this.w, this.h); else c.clearViewOffset(); c.updateMatrixWorld(); U.uEye.value.set(p.x, .9, p.z);
    this.sun.position.set(p.x + .5, 4.9, p.z + .5); this.sun.target.position.set(p.x, 0, p.z); this.sun.target.updateMatrixWorld();
  }
  // 세상의 자리 → 화면 자리
  xy(x, y, z, o = {}) { const v = this.tmp.set(x, y, z).project(this.cam); o.x = (v.x + 1) / 2 * this.w; o.y = (1 - v.y) / 2 * this.h; o.on = v.z < 1 && abs(v.x) < 1.1 && abs(v.y) < 1.1; return o; }
}
const t2 = t => t / 3.2;
