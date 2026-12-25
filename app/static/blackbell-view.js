// 게임 '검은 종'의 화면: 카메라, 주인공을 따르는 빛, 캐릭터, 떨어진 물건, 싸움에서 일어난 일을 효과로
import * as T from '/vendor/three/three.module.min.js';
import { FOES } from './blackbell-sim.js';
import { Light, U, lit } from './blackbell-light.js';
import { Stage } from './blackbell-stage.js';
import { Kind, Actor, unpack } from './blackbell-actor.js';
import { Fx, R } from './blackbell-fx.js';
import { HUES } from './blackbell-crew.js';
const { PI, sin, cos, min, max, abs, hypot, random, exp } = Math, TAU = PI * 2;
export const RC = ['#c9c2b4', '#6f9dff', '#ffd23f', '#ff8a2a'], RGB = [[.7, .68, .62], [.3, .5, 1], [1, .78, .2], [1, .42, .08]];
/* 그림의 주소. 30일 동안 저장되므로 그림을 바꾸면 VER를 올릴 것 */
export const VER = 3, art = n => `/blackbell/${n.replaceAll('_', '-')}?v=${VER}`;
// 지역마다 따로 받는 자료: 0은 처음에(마을과 납골당), 1(지하 수로)·2(성채)·3(주조소)은 그 지역에 갈 때
const KINDS = [{ knight: 1.92, skel: 1.8, ghoul: 1.72, cult: 1.86, boss: 3.5, smith: 1.86, trader: 1.72 }, { drown: 1.9, crab: 1.05, hag: 1.86, mother: 4.3 }, { fknight: 2, wolf: 1.2, farch: 1.86, lord: 3.6 }, { imp: 1.95, ringer: 1.94, golem: 2.5, master: 4.1 }];
const GLOW = ['boss', 'cult', 'hag', 'mother', 'lord', 'wolf', 'crab', 'imp', 'ringer', 'golem', 'master'], FIRE = [1, .5, .16], BONE = [.72, .66, .52], ASH = [.16, .15, .15], VIO = [.75, .25, 1], TEAL = [.2, .95, .85], ICE = [.6, .85, 1.25], SHELL = [.62, .56, .46], RIME = [.62, .74, .86], DUST = [.32, .29, .26], ROCK = [.17, .15, .145], IRON = [.2, .18, .17];
// 지역마다의 하늘빛: 위에서 내리는 빛의 색과 세기, 주인공을 따르는 빛의 색과 세기
const AIR = [[0x6f8cd8, .5, 0xf3ecff, 30], [0x5fb0b4, .6, 0xeafbf4, 30], [0x8fb0f0, .72, 0xe4eeff, 23], [0xc98a72, .5, 0xffefe2, 27]], TOWN = [0x6f8cd8, 1.1, 0xc9d8ff, 23], DAWN = [0xffd2a0, 3.4, 0xffdcae, 52];
const WEAPON = { sword: ['w_sword', 1.18], axe: ['w_axe', 1.15], hammer: ['w_hammer', 1.08], ember: ['w_ember', 1.3], rust: ['w_rust', 1.05], cleaver: ['w_cleaver', 1.75], frost: ['w_frost', 1.26], mace: ['w_mace', 1.08], scythe: ['w_scythe', 1.62], smith: ['w_smith', .62], bow: ['w_bow', 1.35], trident: ['w_trident', 1.8], icesw: ['w_icesw', 1.36], halb: ['w_halb', 2.15], staff: ['w_staff', 1.75], flail: ['w_flail', 2.7], clap: ['w_clap', 1.2], hbell: ['w_hbell', .52] };
// 괴물이 드는 것: [손, 무기, 길이], 겉모습, 한 걸음(걷기 한 바퀴)에 나아가는 거리, 다칠 때 튀는 조각
const ARMS = { arch: ['left', 'bow'], farch: ['left', 'bow'], skel: ['weapon', 'rust'], boss: ['weapon', 'cleaver', 2.5], drown: ['weapon', 'trident'], hag: ['weapon', 'staff'], fknight: ['weapon', 'halb'], lord: ['weapon', 'icesw', 2.7], ringer: ['weapon', 'hbell'], master: ['weapon', 'flail'] };
const SKIN = { boss: [3.2, .5], cult: [5, .8], hag: [4, .8], mother: [3, .6], lord: [3, .42], wolf: [3, .8], crab: [2, .5], fknight: [1, .45], drown: [1, .5], imp: [4, .6], ringer: [5, .8], golem: [2.4, .7], master: [3.6, .42] };
const STRIDE = { ghoul: 2.7, boss: 3.4, drown: 1.7, hag: 1.6, crab: .92, mother: 2.6, wolf: 1.9, lord: 3.4, imp: 3, ringer: 1.6, golem: 2.3, master: 3.7 }, BITS = { skel: BONE, arch: BONE, crab: SHELL, mother: SHELL, fknight: RIME, farch: RIME, lord: RIME, golem: ROCK, master: IRON };
const ACT = { cleave: 'cleave', quake: 'quake', toll: 'quake', spikes: 'quake', spit: 'spit', dash: 'dash', shoot: 'shoot', knoll: 'quake', hail: 'whirl' }, SMALL = { shoot: 'shoot', pounce: 'leap', ring: 'ring', melt: 'quake' }, bossy = k => !!FOES[k].boss;
const MOD = { fast: 0x9fc8ff, fire: 0xff9a66, tough: 0xd8c49a, volt: 0xb9a2ff, wet: 0x7fe0d0, cold: 0x9fd0ff };

/* 처음 것만 받고, 나머지 지역은 A.need(지역)으로. 받다가 끊기면 다음에 다시 받음 */
export async function loadArt(tick) {
  const A = { prop: {}, kind: {}, held: {}, mat: {}, packs: [], has: [], tex: [[], [], [], []] };
  A.need = (r, tick) => A.packs[r] ||= pack(A, r, tick).then(() => { A.has[r] = true; }).catch(e => { A.packs[r] = null; throw e; });
  /* 다른 지역의 그림을 그래픽 메모리에서 내림 (다시 쓰면 저절로 올라감) */
  A.rest = r => A.tex.forEach((L, i) => { if (i && i !== r) for (const t of L) t.dispose(); });
  await A.need(0, tick); return A;
}
async function pack(A, r, tick) {
  const tl = new T.TextureLoader(), W = T.MirroredRepeatWrapping; let done = 0, all = 0;
  const step = p => { all++; return p.then(v => { tick && tick(++done, all); return v; }); };
  const tex = (u, c = true, wrap = null, flip = false) => step(tl.loadAsync(art(u)).then(t => { if (c) t.colorSpace = T.SRGBColorSpace; t.flipY = flip; t.anisotropy = 4; if (wrap) t.wrapS = t.wrapT = wrap; A.tex[r].push(t); return t; })), js = u => step(fetch(art(u)).then(r => { if (!r.ok) throw new Error(u); return r.json(); }));
  const M = (o, l) => lit(new T.MeshStandardMaterial({ metalness: 0, ...o }), l), n2 = v => new T.Vector2(v, v), two = n => Promise.all([tex(n + '.webp', 1, W, true), tex(n + '_n.webp', 0, W, true)]);
  // 바닥, 대장 방의 바닥, 벽, 벽 장식의 재질
  const land = (async () => {
    if (!r) {
      const [[fl, fn], [bo, bn], [wa, wn], [ya, yn], [ea, en]] = await Promise.all(['floor', 'boss', 'wall', 'yard', 'earth'].map(two));
      A.mat.floor = M({ map: fl, normalMap: fn, normalScale: n2(1.1), roughness: .62 }, { off: 0, spec: .9, grain: 1 }); A.mat.boss = M({ map: bo, normalMap: bn, normalScale: n2(.7), roughness: .42 }, { off: 0, spec: 1.2, grain: 1 }); A.mat.trim = M({ color: 0x3f3b39, roughness: .8, vertexColors: true }, { wall: true, cut: true, spec: .7, grain: 2 }); A.mat.wall = M({ map: wa, normalMap: wn, normalScale: n2(1.3), roughness: .8, vertexColors: true }, { wall: true, cut: true, spec: .6 }); A.mat.yard = M({ map: ya, normalMap: yn, normalScale: n2(.9), roughness: .7 }, { off: 0, spec: .8, grain: 1 }); A.mat.earth = M({ map: ea, normalMap: en, normalScale: n2(1), roughness: .9 }, { off: 0, spec: .4, grain: 1 }); A.mat.iron = M({ color: 0x4a4440, roughness: .45 }, { spec: 1.4 });
      return;
    }
    const w = r === 1, f = r === 3, [[fl, fn], [bo, bn], [wa, wn], crust] = await Promise.all([...['floor', 'boss', 'wall'].map(n => two(' wif'[r] + n)), f ? tex('crust.webp', 1, T.RepeatWrapping) : null]); if (f) A.crust = crust;
    A.mat['floor' + r] = M({ map: fl, normalMap: fn, normalScale: n2(1.1), roughness: w ? .5 : .66, color: w ? 0xffffff : f ? 0xd8cfc8 : 0xb9bec8 }, { off: 0, spec: 1, grain: 1, land: r }); A.mat['boss' + r] = M({ map: bo, normalMap: bn, normalScale: n2(.7), roughness: w ? .42 : .34 }, { off: 0, spec: 1.2, grain: 1, land: w || f ? 0 : 2 });
    A.mat['cap' + r] = M({ map: fl, normalMap: fn, normalScale: n2(1.1), roughness: .7, vertexColors: true }, { wall: true, cut: true, spec: .6, land: r });
    A.mat['wall' + r] = M({ map: wa, normalMap: wn, normalScale: n2(1.3), roughness: w ? .66 : .8, vertexColors: true }, { wall: true, cut: true, spec: .7, land: r }); A.mat['trim' + r] = M({ color: w ? 0x3d3f33 : f ? 0x3a3330 : 0x4b525e, roughness: .8, vertexColors: true }, { wall: true, cut: true, spec: .7, grain: 2, land: r });
  })();
  const props = js(`props${r || ''}.json`).then(P => { const same = {}, once = (k, ...o) => same[k] ||= tex(k, ...o); return Promise.all(Object.entries(P).map(async ([k, j]) => { const f = k === 'wheel' ? 'valve' : k, g = unpack(j), [map, nm, em] = await Promise.all([once(f + '.webp'), j.n ? once(f + '_n.webp', 0) : null, k === 'w_ember' || j.e ? tex(k + '_e.webp') : null]), hand = /^[ws]_/.test(k), ice = ['spike', 'w_icesw'].includes(k);
    const m = M({ map, normalMap: nm, roughness: hand || ice ? .3 : .72, ...(em ? { emissive: 0xffffff, emissiveMap: em, emissiveIntensity: j.e || 2.6 } : ice ? { emissive: 0x2f6fae, emissiveMap: map, emissiveIntensity: .8 } : k === 'shroom' ? { emissive: 0x4fe0b0, emissiveMap: map, emissiveIntensity: 1.1 } : {}) }, { cut: ['pillar', 'statue', 'mossp', 'icep', 'ironp', 'frozen', 'banner'].includes(k), spec: hand || ice ? 1.5 : .8, fill: r && !hand ? 1 : 0 }); (hand ? A.held : A.prop)[k] = { geo: g, mat: m }; })); });
  await Promise.all([land, props, ...Object.entries(KINDS[r]).map(async ([k, h]) => { const [j, map, n, e] = await Promise.all([js(`c_${k}.json`), tex(`c_${k}.webp`), tex(`c_${k}_n.webp`, 0), GLOW.includes(k) ? tex(`c_${k}_e.webp`) : null]); A.kind[k] = new Kind(k, j, { map, n, e }, h); })]);
}

export class View {
  constructor(cv, art) {
    this.A = art; const r = this.r = new T.WebGLRenderer({ canvas: cv, antialias: true, powerPreference: 'high-performance' }); r.toneMapping = T.ACESFilmicToneMapping; r.toneMappingExposure = 1.12; r.shadowMap.enabled = true; r.shadowMap.type = T.PCFShadowMap; r.setClearColor(0x040406);
    this.sc = new T.Scene(); this.cam = new T.PerspectiveCamera(36, 1, 2, 70); this.sc.add(this.hemi = new T.HemisphereLight(0x6f8cd8, 0x20242e, .5));
    const s = this.sun = new T.SpotLight(0xf3ecff, 30, 15, 1.16, .6, 1.15); s.castShadow = true; s.shadow.mapSize.set(1024, 1024); s.shadow.camera.near = .8; s.shadow.camera.far = 14; s.shadow.bias = -.002; s.shadow.normalBias = .03; s.shadow.radius = 2.5; this.sc.add(s, s.target);
    this.fx = new Fx(this.sc); this.hero = new Actor(art.kind.knight, { roughness: .4 }); this.sc.add(this.hero.root); this.look = ''; this.pool = {}; this.folk = []; this.foes = new Map(); this.items = []; this.icons = {}; this.tl = new T.TextureLoader();
    this.at = new T.Vector3(); this.q = 1; this.slow = 0; this.t = 0; this.me = { A: this.hero }; this.pals = new Map(); this.kick = new T.Vector3(); this.hot = 0; this.quality(1); this.tmp = new T.Vector3(); this.lootBits();
  }
  quality(q) { this.q = q; this.r.setPixelRatio(min(devicePixelRatio || 1, 2) * q); this.size(); }
  size() { const w = innerWidth, h = innerHeight; this.w = w; this.h = h; this.r.setSize(w, h, false); const a = w / h, c = this.cam; c.aspect = a; const tall = a < .8; c.fov = tall ? 45 : a < 1.3 ? 40 : 34; const t = Math.tan(c.fov * PI / 360); this.dist = max(tall ? 4.5 / (t * a) : 0, 5.6 / t); this.dist = min(this.dist, 26); c.updateProjectionMatrix(); if (this.fx) { this.fx.glow.px.value = this.fx.dust.px.value = h * this.r.getPixelRatio() / 2 / t; if (this.stage && this.stage.snow) this.stage.snow.material.uniforms.uPx.value = this.fx.glow.px.value; } }
  setFloor(sim) {
    if (this.stage) { this.sc.remove(this.stage.root); this.stage.free(); this.light.free(); } for (const [, a] of this.foes) this.back(a); this.foes.clear(); for (const i of this.items) i.free = true;
    this.fx.clear(); this.wait = []; this.me = { A: this.hero }; for (const w of this.pals.values()) { w.x = w.z = w.a = undefined; w.look = ''; } for (const a of this.folk) { this.sc.remove(a.root); a.free(); } this.folk = []; this.sim = sim; const r = sim.deep; this.A.rest(r); const dawn = !!sim.F.dawn, [sky, high, sun, low] = sim.F.town ? dawn ? DAWN : TOWN : AIR[r]; this.hemi.color.set(sky); this.hemi.groundColor.set(dawn ? 0x5c4636 : 0x20242e); this.hemi.intensity = high; this.sun.color.set(sun); this.sun.intensity = low; U.uFog.value.set(...(dawn ? FOG : [0, 0, 0])); this.r.setClearColor(dawn ? FOGC : 0x040406); this.fell = null; this.light = new Light(sim.F); this.stage = new Stage(sim.F, this.A, r, sim.icy ? 'snow' : r === 3 ? 'ash' : dawn ? 'mote' : ''); this.stage.heavy = !!sim.K && sim.K.way === 'chain' && !sim.open; if (this.stage.snow) this.stage.snow.material.uniforms.uPx.value = this.fx.glow.px.value; if (sim.dry && this.stage.pond) this.stage.pond.visible = false; this.sc.add(this.stage.root); const p = sim.p; this.at.set(p.x, 0, p.z); this.dead = 0; this.dress(); if (sim.F.town) this.people(); for (let i = 0; i < 30; i++) this.light.see(p.x, p.z, .1, false);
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
  dress() { const h = this.sim.h, w = h.gear.weapon, s = h.gear.shield, k = (w ? w.look : 'sword') + '|' + (s ? s.i : ''); if (k === this.look) return; this.look = k; this.arm(this.hero, w ? w.look : 'sword', s ? s.i : ''); this.hot = w && w.look === 'ember' ? 1 : 0; this.icy = w && w.look === 'icesw' ? 1 : 0; }
  arm(A, look, shield) { const W = WEAPON[look] || WEAPON.sword, g = this.A.held[W[0]] || this.A.held.w_rust; A.give('weapon', g.geo, g.mat, W[1]); const sh = shield && this.A.held[shield === 'shield1' ? 's_round' : 's_kite']; A.give('arm', sh && sh.geo, sh && sh.mat, shield === 'shield1' ? .74 : .95); }
  /* 하나뿐인 효과(회오리의 고리, 얼음덩이)를 동료 몫으로 하나 더 */
  copy(m) { const q = new T.Mesh(m.geometry, m.material.clone()); if (m.material.uniforms) q.material.uniforms.uT = U.uT; q.scale.copy(m.scale); q.frustumCulled = false; q.renderOrder = m.renderOrder; q.visible = false; this.sc.add(q); return q; }
  foe(f) {
    let a; const body = FOES[f.k].body; a = (this.pool[f.k] ||= []).pop(); if (!a) { const [glow, rough] = SKIN[f.k] || [1, .75]; a = new Actor(this.A.kind[body], { emissiveIntensity: glow, roughness: rough }); a.key = f.k; if (ARMS[f.k]) { const [at, n, l] = ARMS[f.k], [w, s] = WEAPON[n], g = this.A.held[w]; if (g) a.give(at, g.geo, g.mat, l || s); } this.sc.add(a.root); }
    a.first = true; a.w = 1; const hh = this.A.kind[body].h * f.size, fat = f.k === 'bloat' ? 1.22 : 1; a.root.scale.set(hh * fat, hh, hh * fat); a.ph = random(); a.u.uFlash.value = a.u.uGone.value = 0; a.tint = f.mods.length ? MOD[f.mods[0]] : f.k === 'wolf' ? 0xffffff : f.elite ? 0xffc9a0 : f.k === 'bloat' ? 0xc4dc9a : f.k === 'arch' ? 0xd8d4e8 : 0xffffff; a.u.uTint.value.set(a.tint); a.cold = false; a.deadT = 0; a.v = 0; this.foes.set(f.id, a); return a;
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
    const F = this.fx, p = v.by || this.sim.p, s = v.by ? v.by.s : this.sim.s, hot = v.by ? s.look === 'ember' : this.hot, blade = hot ? [1, .45, .1] : s.look === 'frost' || s.look === 'icesw' ? [.3, .7, 1.2] : s.look === 'trident' ? [.2, .85, .8] : s.look === 'clap' ? [1, .66, .24] : [.55, .62, .78], deep = this.sim.deep, near = (x, z) => this.light.at(x, z) > .12;
    switch (v.e) {
      case 'swing': this.later(p.dur * .24, () => p.st === 'cut' && F.slash(p.x + sin(p.a) * .2, 1.05, p.z + cos(p.a) * .2, p.a, s.reach + .25, p.dur * .42, v.dark ? [.7, .3, 1.3] : blade, !p.flip, s.kind === 'hammer' ? .5 : .16, hot)); break;
      case 'wave': F.lamp(p.x, 1, p.z, 6, [3, 1.2, .3], .35); break;
      case 'leap': F.puff(p.x, .1, p.z, 7, [.3, .27, .24], .7, .3); break;
      case 'slam': F.shock(p.x, p.z, 3.5, .5); F.shock(p.x, p.z, 2.2, .35, [1, .8, .5]); F.lamp(p.x, 1, p.z, 8, [4, 2, .7], .5); F.sparks(p.x, .2, p.z, 34, FIRE, 6, null, 3); F.puff(p.x, .15, p.z, 16, [.32, .29, .26], 1.1, .4, 3.2); F.chips(p.x, .3, p.z, 16, [.3, .28, .27], null, 4.5); F.shake = max(F.shake, .55); break;
      case 'bell': F.shock(v.x, v.z, v.r || 4.3, .6, v.r ? [1, .72, .28] : [.4, .6, 1]); F.lamp(v.x, 1, v.z, 8, v.r ? [3.4, 2, .7] : [1, 1.8, 4], .5); F.shake = max(F.shake, .35); break;
      case 'roll': F.puff(v.x, .1, v.z, 5, [.3, .27, .24], .6, .28); break;
      case 'hit': if (!near(v.x, v.z)) break; if (v.hard) { F.sparks(v.x, v.y * .6, v.z, 6, [.9, .92, 1], 3, v.a + PI); F.chips(v.x, v.y * .6, v.z, 2, SHELL, v.a + PI, 2); break; } F.sparks(v.x, v.y * .6, v.z, v.crit ? 16 : 7, v.crit ? [1, .75, .3] : FIRE, v.crit ? 6 : 4, v.a); if (BITS[v.k]) F.chips(v.x, v.y * .6, v.z, v.crit ? 7 : 3, BITS[v.k], v.a); else F.puff(v.x, v.y * .55, v.z, 2, v.k === 'boss' ? [.9, .3, .08] : ASH, .45, .4, 1.6); if (v.crit) { F.lamp(v.x, 1.2, v.z, 4, [2.4, 1.2, .4], .18); F.shake = max(F.shake, .16); } break;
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
      case 'chain': this.stage.smash(v.p); F.chips(v.x, 1.4, v.z, 26, IRON, null, 4.6); F.sparks(v.x, 1.4, v.z, 34, [1, .75, .35], 6.5, null, 4); F.puff(v.x, .3, v.z, 8, DUST, 1, .4, 2.4); F.shock(v.x, v.z, 4.6, .7, [.8, .32, .07]); F.lamp(v.x, 1.4, v.z, 9, [4.4, 2.2, .7], .8); F.shake = max(F.shake, .5); break;
      case 'chime': this.jolt = { p: v.p, t: .9 }; F.shock(v.x, v.z, 6, 1, [.8, .36, .09]); this.later(.16, () => F.shock(v.x, v.z, 8.5, 1.1, [.8, .32, .07])); F.lamp(v.x, 1.6, v.z, 11, [4.6, 2.8, 1], 1.2); F.sparks(v.x, 1.4, v.z, 22, [1, .8, .4], 4.4, null, 3); F.shake = max(F.shake, .3); break;
      case 'fall': this.drop(v.x, v.z); break;
      case 'hand': F.shock(v.x, v.z, 8, .8, [.34, .2, .05]); F.shock(v.x, v.z, 4, .5, [.4, .28, .1]); F.lamp(v.x, 2, v.z, 6, [1.6, .9, .3], .6); break;
      case 'leapt': F.puff(v.x, .1, v.z, 5, DUST, .7, .35, 1.6); break;
      case 'pounce': F.shock(v.x, v.z, 1.9, .35, [.8, .24, .04]); F.puff(v.x, .1, v.z, 7, DUST, .8, .35, 2); F.sparks(v.x, .3, v.z, 10, FIRE, 3.6); break;
      case 'boom': F.shock(v.x, v.z, v.r * 1.15, .45, [.8, .26, .04]); F.lamp(v.x, 1, v.z, 8, [6, 2.4, .5], .5); for (let i = 0; i < 26; i++) { const a = random() * TAU, d = random() * v.r * .7; F.ember(v.x + sin(a) * d, R(0, 1.4), v.z + cos(a) * d, FIRE, .22); } F.puff(v.x, .3, v.z, 8, ASH, 1.2, .5, 2.6); F.shake = max(F.shake, .28); break;
      case 'erupt': F.lamp(v.x, .9, v.z, 7, [5, 1.9, .4], .5); this.spout(v.x, v.z, v.r); F.shake = max(F.shake, .18); break;
      case 'husk': F.shock(v.x, v.z, 3.4, .45, [.7, .5, .22]); F.lamp(v.x, 1.1, v.z, 6, [2.6, 2, .9], .3); break;
      case 'melted': F.shock(v.x, v.z, 3.8, .55, [.8, .26, .04]); F.lamp(v.x, 1.1, v.z, 9, [6, 2.4, .5], .6); this.spout(v.x, v.z, 2.6); F.shake = max(F.shake, .35); break;
      case 'sear': F.sparks(p.x, .2, p.z, 7, FIRE, 2.4, null, 3); F.lamp(p.x, .5, p.z, 4, [3, 1, .2], .25); break;
      case 'knoll': F.shock(v.x, v.z, 4.4, .55, [.8, .3, .06]); F.lamp(v.x, 1.4, v.z, 13, [6.4, 3, .8], .8); F.sparks(v.x, .3, v.z, 26, [1, .75, .35], 6, null, 4); F.puff(v.x, .15, v.z, 16, DUST, 1.3, .42, 4); F.chips(v.x, .3, v.z, 14, ROCK, null, 5); F.shake = 1; break;
      case 'helm': { const y = 3.6; F.chips(v.x, y, v.z, 40, IRON, null, 5); F.sparks(v.x, y, v.z, 50, [1, .75, .35], 7, null, 4); F.lamp(v.x, y, v.z, 14, [7, 4, 1.4], 1.4); F.shock(v.x, v.z, 8, 1.1, [.8, .34, .08]); F.shake = 1; break; }
      case 'way': { const e = this.sim.exitAt; F.shock(e.x, e.z, 4, .9, [.3, .65, 1.1]); F.lamp(e.x, 1.2, e.z, 9, [1, 2.4, 5], 1.2); break; }
      case 'draw': break;
      case 'die': if (!near(v.x, v.z)) break; if (BITS[v.k]) F.chips(v.x, .7, v.z, 12, BITS[v.k], null, 3.4); F.puff(v.x, .7, v.z, 5, ASH, .9, .42, 1.3); if (bossy(v.k) || v.elite === 'stairs') { F.shake = 1; F.lamp(v.x, 2, v.z, 14, [6, 2.4, .6], 1.6); F.shock(v.x, v.z, 7, 1); F.sparks(v.x, 1.6, v.z, 60, FIRE, 8, null, 5); } break;
      case 'hurt': F.sparks(v.x, 1.1, v.z, 6, [1, .8, .55], 3.5, v.a); F.shake = max(F.shake, v.big ? .5 : .2); this.hurtT = 1; break;
      case 'burst': F.shock(v.x, v.z, v.r, .4); F.lamp(v.x, 1, v.z, 6, [3, 1.2, .3], .35); break;
      case 'urn': this.stage.smash(v.p); F.chips(v.p.x, .35, v.p.z, 13, [.42, .27, .18], null, 3); F.puff(v.p.x, .2, v.p.z, 4, [.34, .28, .22], .6, .35); break;
      case 'chest': this.chest = { p: v.p, t: 0 }; F.lamp(v.p.x, .8, v.p.z, 6, [3, 2, .6], 1.4); F.sparks(v.p.x, .7, v.p.z, 26, [1, .8, .3], 3, null, 4); break;
      case 'altar': F.shock(p.x, p.z, 2.6, .8, [.3, .7, 1]); F.lamp(p.x, 1, p.z, 7, [.8, 2, 4], 1.2); for (let i = 0; i < 26; i++) F.ember(p.x + R(-.8, .8), R(0, 1), p.z + R(-.8, .8), [.35, .7, 1], .13); break;
      case 'potion': for (let i = 0; i < 16; i++) F.ember(p.x + R(-.5, .5), R(0, 1.2), p.z + R(-.5, .5), [1, .16, .12], .13); break;
      case 'level': F.shock(p.x, p.z, 3.4, .9, [1, .8, .35]); F.lamp(p.x, 1.4, p.z, 9, [4, 3, 1.2], 1.4); for (let i = 0; i < 40; i++) F.ember(p.x + R(-.9, .9), R(0, 1.8), p.z + R(-.9, .9), [1, .8, .35], .15); break;
      case 'gate': F.puff((this.stage.gate.position.x), .1, this.stage.gate.position.z, 14, [.32, .29, .26], 1, .4, 2); F.shake = max(F.shake, .4); break;
      case 'chant': F.lamp(v.x, 1.7, v.z, 4, v.k === 'hag' ? [.3, 1.5, 1.3] : v.k === 'ringer' ? [1.9, 1, .25] : [1.2, .3, 1.6], .7); break;
      case 'bolt': F.lamp(v.x, 1.2, v.z, 4, v.hot ? [2.2, .9, .2] : [1.5, .4, 2], .25); break;
      case 'fizz': if (v.k === 'jet') { F.sparks(v.x, .9, v.z, 12, TEAL, 2.8); F.puff(v.x, .7, v.z, 3, [.3, .5, .5], .5, .3); } else F.sparks(v.x, .9, v.z, v.k === 'arrow' ? 4 : 8, v.k === 'arrow' ? deep === 2 ? ICE : FIRE : deep === 3 ? FIRE : VIO, 2.4); break;
      case 'splash': F.shock(v.x, v.z, v.r + .6, .5, [.2, .85, .85]); F.lamp(v.x, 1, v.z, 6, [.6, 2.6, 2.6], .4); this.spray(v.x, v.z, 34, v.r * .5, 5.2); F.shake = max(F.shake, .2); break;
      case 'jet': F.lamp(v.x, 1.2, v.z, 4, [.4, 1.8, 1.8], .25); F.sparks(v.x, 1.1, v.z, 8, TEAL, 2.4); break;
      case 'surf': F.lamp(v.x, 1, v.z, 6, [.5, 2, 2.6], .35); this.spray(v.x, v.z, 16, .5, 3.4); break;
      case 'toll': if (v.hot) { F.shock(v.x, v.z, 5, .7, [.7, .26, .05]); F.lamp(v.x, 2.6, v.z, 13, [4.6, 2.4, .8], .8); F.shake = max(F.shake, .4); break; } F.shock(v.x, v.z, 5, .7, [.4, .95, .9]); F.lamp(v.x, 2.6, v.z, 13, [1.2, 3.4, 3], .8); this.spray(v.x, v.z, 30, 2, 5); F.shake = max(F.shake, .55); break;
      case 'valve': this.jolt = { p: v.p, t: .3 }; F.shock(v.x, v.z, 4.4, .8, [.2, .9, .8]); F.lamp(v.x, 1.2, v.z, 9, [.8, 3.2, 2.8], 1.2); this.spray(v.x, v.z, 26, .7, 4.6); F.sparks(v.x, 1, v.z, 14, [1, .7, .3], 3.4); F.shake = max(F.shake, .35); break;
      case 'bowl': this.light.add({ k: 'bowl', x: v.x, z: v.z, y: 1.6 }); F.shock(v.x, v.z, 4.6, .9, [1, .55, .18]); F.lamp(v.x, 1.5, v.z, 12, [6, 2.6, .7], 1.3); for (let i = 0; i < 44; i++) F.ember(v.x + R(-.5, .5), R(.8, 2), v.z + R(-.5, .5), FIRE, .17); F.shake = max(F.shake, .25); break;
      case 'iced': F.lamp(v.x, 1.1, v.z, 6, [1, 2.2, 4], .5); F.shock(v.x, v.z, 2.2, .4, [.5, .85, 1.3]); F.sparks(v.x, 1, v.z, 22, ICE, 3.4); break;
      case 'crack': F.chips(v.x, 1, v.z, 5, [.6, .78, .95], null, 2.4); F.sparks(v.x, 1, v.z, 5, ICE, 2.4); break;
      case 'ice': F.puff(v.x, .2, v.z, 3, [.6, .7, .82], .7, .4, 1.6); F.sparks(v.x, .4, v.z, 7, ICE, 2.8, null, 3); F.lamp(v.x, .8, v.z, 5, [.8, 1.7, 3], .3); F.shake = max(F.shake, .14); break;
      case 'crash': F.sparks(v.x, .2, v.z, 14, v.k === 'lord' ? ICE : FIRE, 4.5, null, 3); F.puff(v.x, .1, v.z, 8, [.32, .29, .26], .9, .4, 2.4); F.shake = max(F.shake, .4); break;
      case 'quake': F.shock(v.x, v.z, 4.2, .55, deep === 1 ? [.2, .9, .8] : [1, .35, .1]); F.lamp(v.x, 1, v.z, 10, deep === 1 ? [1, 3.6, 3.2] : [5, 1.6, .4], .6); F.puff(v.x, .15, v.z, 18, [.32, .29, .26], 1.3, .42, 4); F.chips(v.x, .3, v.z, 16, [.28, .26, .25], null, 5); F.shake = .9; break;
      case 'dash': F.puff(v.x, .1, v.z, 8, [.32, .29, .26], 1, .4, 2); break;
      case 'roar': F.shake = max(F.shake, .7); F.shock(v.x, v.z, 6, .9, [[.9, .25, .08], [.2, .8, .75], [.5, .8, 1.3], [1, .55, .14]][deep]); break;
      case 'rise': F.puff(v.x, .1, v.z, 6, [.3, .27, .24], .8, .4); F.chips(v.x, .1, v.z, 6, [.3, .28, .26], null, 2); F.lamp(v.x, .6, v.z, 3.4, [1.2, .4, .12], .8); break;
      case 'boss': F.shake = max(F.shake, .5); break;
      // 검은 종 울리기: 금빛 고리 셋이 화면 가득 퍼짐
      case 'ring': { const [x, z] = [v.x, v.z]; [1, .7, .45].forEach((k, i) => this.later(i * .17 + .02, () => F.shock(x, z, v.r || 13, .95, [.95 * k, .62 * k, .2 * k], 3.2))); F.lamp(x, 1.8, z, 18, [4.6, 2.9, .9], 1.1); F.sparks(x, 1.2, z, 40, [1, .8, .35], 9, null, 4); for (let i = 0; i < 54; i++) { const a = i / 54 * TAU, d = R(1, 3); F.glow.add(x + sin(a) * d, R(.1, .8), z + cos(a) * d, sin(a) * R(5, 11), R(.4, 2), cos(a) * R(5, 11), R(.5, 1), R(.14, .28), [1, .72, .25], .9, 1.5, 1.6); } F.puff(x, .1, z, 12, DUST, 1, .4, 6); F.shake = max(F.shake, .75); break; }
      case 'perfect': F.shock(v.x, v.z, 2.6, .4, [.35, .65, 1.2]); F.lamp(v.x, 1.1, v.z, 6, [1, 2, 3.6], .4); F.sparks(v.x, 1, v.z, 14, ICE, 4.4); break;
      case 'pillar': F.shock(v.x, v.z, v.r + .5, .4, [.9, .34, .06]); F.lamp(v.x, 1.6, v.z, 10, [7, 2.8, .6], .6); for (let i = 0; i < 46; i++) { const a = random() * TAU, d = R(0, v.r * .55); F.glow.add(v.x + sin(a) * d, R(0, .6), v.z + cos(a) * d, 0, R(4, 10), 0, R(.35, .7), R(.2, .5), random() < .35 ? [1, .8, .35] : FIRE, 1, -2, 1); } F.shake = max(F.shake, .28); break;
      case 'blast': F.shock(v.x, v.z, v.r * 1.15, .5, [.95, .36, .07]); F.shock(v.x, v.z, v.r * .7, .35, [1, .7, .3]); F.lamp(v.x, 1.2, v.z, 11, [8, 3.2, .7], .6); for (let i = 0; i < 44; i++) { const a = random() * TAU, d = random() * v.r * .75; F.ember(v.x + sin(a) * d, R(0, 1.8), v.z + cos(a) * d, FIRE, .26); } F.puff(v.x, .3, v.z, 10, ASH, 1.3, .5, 3); F.shake = max(F.shake, .42); break;
      case 'rift': F.chips(v.x, .2, v.z, 6, ROCK, null, 3.6); F.puff(v.x, .1, v.z, 3, DUST, .8, .35, 1.8); F.lamp(v.x, .6, v.z, 4, [2.6, 1.1, .3], .3); F.shake = max(F.shake, .34); break;
      case 'hook': for (const f of v.L || []) { const n = 16; for (let i = 1; i < n; i++) { const k = i / n; this.later(k * .05, () => F.glow.add(v.x + (f.x - v.x) * k, 1 + sin(k * PI) * .25, v.z + (f.z - v.z) * k, 0, 0, 0, .34, i % 2 ? .22 : .14, [.95, .85, .6], 1)); } F.sparks(f.x, 1, f.z, 8, [1, .85, .5], 3); } break;
    }
  }
  /* 물보라 */
  spray(x, z, n, r, up) { for (let i = 0; i < n; i++) { const a = random() * TAU, d = random() * r, v = R(.4, 1.8); this.fx.glow.add(x + sin(a) * d, R(0, .3), z + cos(a) * d, sin(a) * v, R(.4, 1) * up, cos(a) * v, R(.45, .85), R(.08, .2), [.32, .8, .82], .8, 11, .6); } }
  /* 솟구치는 쇳물 */
  spout(x, z, r) { for (let i = 0; i < 30; i++) { const a = random() * TAU, d = random() * r * .6, v = R(.3, 1.6); this.fx.glow.add(x + sin(a) * d, R(0, .3), z + cos(a) * d, sin(a) * v, R(2.4, 6), cos(a) * v, R(.4, .85), R(.1, .24), random() < .4 ? [1, .8, .3] : FIRE, 1, 10, .8); } }
  /* 사슬을 다 끊으면 큰 종이 떨어져 문을 부숨 */
  drop(x, z) {
    const g = this.A.prop.sbell; if (!g || !this.stage) return; const m = new T.Mesh(g.geo, g.mat); m.scale.setScalar(2.1); m.position.set(x, 9, z); m.castShadow = true; m.frustumCulled = false; this.stage.root.add(m); this.fell = { m, x, z, t: 0 };
  }
  falling(dt) {
    const q = this.fell, F = this.fx; if (!q) return; q.t += dt; const k = q.t / .4; if (k < 1) { q.m.position.y = 9 * (1 - k * k); return; }
    this.fell = null; this.stage.root.remove(q.m); this.stage.crush(); F.shake = 1.2; F.shock(q.x, q.z, 8, 1, [.8, .36, .09]); F.lamp(q.x, 1.6, q.z, 14, [6, 3.6, 1.4], 1); F.sparks(q.x, .5, q.z, 50, [1, .75, .35], 8, null, 5); F.puff(q.x, .3, q.z, 26, DUST, 1.6, .5, 4.4); F.chips(q.x, 1.2, q.z, 60, IRON, null, 6);
  }
  later(t, f) { (this.wait ||= []).push([t, f]); }
  // ── 한 장 ──
  frame(dt, alpha = 1) {
    const S = this.sim, p = S.p, F = this.fx, t = this.t += dt; U.uT.value = t; if (this.wait) this.wait = this.wait.filter(w => (w[0] -= dt) > 0 || (w[1](), false));
    this.light.see(p.x, p.z, dt, S.open); this.stage.step(dt, S.open, !!S.exitAt, S); this.gates(dt); this.falling(dt); this.simmer(dt); if (S.town) this.folks(dt); if (this.jolt) { this.jolt.t -= dt; this.stage.jolt(this.jolt.p, max(0, this.jolt.t)); if (this.jolt.t <= 0) this.jolt = null; } this.player(dt); for (const f of S.foes) this.beast(f, dt); this.loot(dt);
    // 날아가는 것
    let w = 0, ar = 0; for (const s of S.shots) if (s.k === 'arrow') { const m = F.arrows[ar++]; if (m) { m.visible = this.light.at(s.x, s.z) > .05; m.position.set(s.x, 1.05, s.z); m.rotation.y = s.a; if (s.ice && m.visible) { F.glow.add(s.x, 1.05, s.z, 0, 0, 0, .06, .5, [.3, .6, 1.1], .8); if (random() < dt * 40) F.glow.add(s.x, 1.05, s.z, R(-.3, .3), R(-.1, .3), R(-.3, .3), .5, .12, ICE, .8); } } } else if (s.k === 'wave') { const m = F.waves[w++]; if (m) { m.visible = true; m.position.set(s.x - sin(s.a) * .9, .85, s.z - cos(s.a) * .9); m.rotation.set(0, s.a, 0); m.material = s.tide ? F.tideM : F.fireM; if (random() < dt * 40) { if (s.tide) F.glow.add(s.x + R(-.6, .6), R(.3, 1), s.z + R(-.6, .6), 0, R(.5, 1.6), 0, .5, .13, TEAL, .8, 6); else F.ember(s.x + R(-.6, .6), R(.4, 1), s.z + R(-.6, .6), FIRE, .12); } } } else if (s.k === 'jet') { F.glow.add(s.x, .95, s.z, 0, 0, 0, .07, 1, [.12, .6, .62], .9); F.glow.add(s.x, .95, s.z, 0, 0, 0, .06, .44, [.75, 1, 1], 1); for (let i = 0; i < 2; i++) if (random() < dt * 50) F.glow.add(s.x - sin(s.a) * R(0, .5), .95, s.z - cos(s.a) * R(0, .5), R(-.4, .4), R(-.2, .8), R(-.4, .4), .45, .2, TEAL, .7, 5); } else if (s.k === 'orb') { const q = 1.5 + sin(t * 30) * .15; F.glow.add(s.x, 1, s.z, 0, 0, 0, .06, q * 1.5, [1, .34, .06], .9); F.glow.add(s.x, 1, s.z, 0, 0, 0, .05, q * .7, [1, .85, .45], 1); for (let i = 0; i < 3; i++) if (random() < dt * 60) F.ember(s.x + R(-.5, .5), R(.5, 1.5), s.z + R(-.5, .5), FIRE, R(.12, .24)); } else { const c = s.hot ? FIRE : VIO; F.glow.add(s.x, .95, s.z, 0, 0, 0, .07, 1.0, [c[0] * .8, c[1] * .8, c[2]], .9); F.glow.add(s.x, .95, s.z, 0, 0, 0, .06, .42, s.hot ? [1, .92, .6] : [1, .85, 1], 1); if (random() < dt * 26) F.glow.add(s.x, .95, s.z, R(-.4, .4), R(-.2, .5), R(-.4, .4), .4, .22, c, .7); }
    for (; w < F.waves.length; w++) F.waves[w].visible = false; for (; ar < F.arrows.length; ar++) F.arrows[ar].visible = false; F.blades.forEach((m, i) => { const q = S.storms[i]; m.visible = !!q; if (!q) return; m.position.set(q.x, .9, q.z); m.rotation.y = q.t * 15; m.scale.setScalar(q.r); m.material.uniforms.uA.value = .85 * min(1, q.t * 5) * min(1, (q.dur - q.t) * 3); m.material.uniforms.uC.value.setRGB(.9, .62, .3); if (random() < dt * 30) F.sparks(q.x + sin(q.t * 15) * q.r * .7, .8, q.z + cos(q.t * 15) * q.r * .7, 1, FIRE, 2.4); }); if (this.chest) { this.chest.t += dt * 2.4; this.stage.bump(this.chest.p, this.chest.t); if (this.chest.t > 1) this.chest = null; }
    if (this.icy && p.st !== 'dead' && random() < dt * 9) { const v = this.tip(.3 + random() * .6); F.glow.add(v.x, v.y, v.z, R(-.1, .1), R(-.5, -.1), R(-.1, .1), .8, .09, ICE, .8); }
    if (this.hot && p.st !== 'dead' && random() < dt * 16) { const v = this.tip(.35 + random() * .6); F.ember(v.x, v.y, v.z, FIRE, .07); }
    F.step(dt, S); this.camera(dt); this.r.render(this.sc, this.cam);
  }
  /* 용암: 줄기마다의 열을 재질에 알리고, 뜨거운 줄기에서 불티와 방울이 튐 */
  simmer(dt) {
    const S = this.sim, L = this.stage.hotCells; if (!L) return; U.uHeat.value.set(S.heat[1], S.heat[2], S.heat[3], S.heat[4]);
    for (let i = 0; i < 3; i++) if (random() < dt * 22) { const [x, z, v] = L[random() * L.length | 0]; if (S.heat[v] < .5 || this.light.at(x, z) < .1) continue; if (random() < .3) for (let k = 0; k < 6; k++) this.fx.glow.add(x + R(-.2, .2), .02, z + R(-.2, .2), R(-.7, .7), R(1.4, 3.2), R(-.7, .7), R(.4, .7), .13, [1, .6, .15], 1, 9); else this.fx.ember(x + R(-1, 1), .05, z + R(-1, 1), FIRE, .11); }
  }
  tip(k) { const v = this.tmp.set(0, k * 1.2 / this.A.kind.knight.h, 0); return this.hero.hold.localToWorld(v); }
  player(dt) { this.body(this.me, this.sim.p, this.sim.s, dt); if (this.sim.mates.size || this.pals.size) this.friends(dt); }
  /* 동료의 기사들: 받은 모습대로. 어두워 보이지 않는 곳이나 소식이 끊긴 사람은 숨김 */
  friends(dt) {
    const S = this.sim; for (const [id, w] of this.pals) if (!S.mates.has(id)) { this.sc.remove(w.A.root); w.A.free(); for (const m of [w.ring, w.block]) if (m) { this.sc.remove(m); m.material.dispose(); } this.pals.delete(id); }
    for (const m of S.mates.values()) {
      const see = m.tx !== undefined && (S.town || S.here(m) && this.light.at(m.x, m.z) > .04); let w = this.pals.get(m.id); if (!w) { if (!see) continue; w = { A: new Actor(this.A.kind.knight, { roughness: .4 }), look: '' }; this.sc.add(w.A.root); this.pals.set(m.id, w); }
      if (!see) { w.A.root.visible = false; for (const o of [w.ring, w.block]) if (o) o.visible = false; w.x = undefined; continue; } if (w.hue !== m.hue) { w.hue = m.hue; w.A.mat.map = this.cape(m.hue); }
      const k = m.look + '|' + m.shield; if (k !== w.look) { w.look = k; this.arm(w.A, m.look, m.shield); } this.body(w, m, m.s, dt);
    }
  }
  /* 망토 색만 바꾼 기사의 그림 (붉은 점의 색상만 돌림). 색마다 한 번 만들어 둠 */
  cape(i) {
    return (this.capes ||= {})[i] ||= (() => {
      const m0 = this.A.kind.knight.tex.map, im = m0.image, c = document.createElement('canvas'), w = c.width = im.width, h = c.height = im.height, x = c.getContext('2d', { willReadFrequently: true }); x.drawImage(im, 0, 0); const D = x.getImageData(0, 0, w, h), d = D.data, to = HUES[i % HUES.length][1] / 60;
      for (let p = 0; p < d.length; p += 4) { const r = d[p], g = d[p + 1], b = d[p + 2], lo = min(g, b); if (r <= 34 || r <= max(g, b) * 1.55) continue; const C = r - lo, q = 1 - abs(to % 2 - 1), v = [[1, q, 0], [q, 1, 0], [0, 1, q], [0, q, 1], [q, 0, 1], [1, 0, q]][to | 0]; d[p] = lo + C * v[0]; d[p + 1] = lo + C * v[1]; d[p + 2] = lo + C * v[2]; }
      x.putImageData(D, 0, 0); const t = new m0.constructor(c); for (const k of ['colorSpace', 'flipY', 'anisotropy', 'wrapS', 'wrapT', 'minFilter', 'magFilter', 'generateMipmaps', 'channel']) t[k] = m0[k]; t.needsUpdate = true; return t;
    })();
  }
  /* 기사 하나를 한 장. w: 이 기사의 몸과 바로 앞 장의 모습 (this.me는 나), p: 싸움 속의 모습 */
  body(w, p, s, dt) {
    const A = w.A, mine = w === this.me, st = p.st; const vx = (p.x - (w.x ?? p.x)) / max(dt, .001), vz = (p.z - (w.z ?? p.z)) / max(dt, .001), v = hypot(vx, vz); w.x = p.x; w.z = p.z; w.sv = (w.sv || 0) + (min(v, 9) - (w.sv || 0)) * min(1, dt * 12); let y = 0, a = p.a, k = p.t / p.dur, lift = min(1, w.sv / 6), free = 1;
    const da = ((p.a - (w.a ?? p.a) + PI * 3) % TAU) - PI; w.a = p.a; w.va = (w.va || 0) + (da / max(dt, .001) - (w.va || 0)) * min(1, dt * 10);
    if (st !== 'dead') w.dead = 0;
    if (st === 'run') { w.pt = (w.pt || 0) + dt * (mine ? s.ms : max(1.5, w.sv)) / 3.05; A.pose('run', w.pt, dt, .13); } else if (st === 'idle') { w.pt = 0; A.pose('idle', t2(this.t), dt, .18); }
    else if (st === 'cut') A.pose(p.flip ? 'cut' : 'cut2', k, dt, .07); else if (st === 'spin') { A.pose('spin', k * 2, dt, .08); a = p.a + p.t * TAU * 2.55; lift = .9; } else if (st === 'wave') A.pose('wave', k, dt, .07);
    else if (st === 'leap') { A.pose('jump', k, dt, .06); y = sin(min(1, k) * PI) * 2.1; lift = .8 - k * .3; } else if (st === 'land') A.pose('slam', k, dt, .03); else if (st === 'roll') { A.pose('roll', k, dt, .05); free = .15; } else if (st === 'ice') { free = 0; if (w.st !== 'ice') A.pose('idle', t2(this.t), dt, .1); } else if (st === 'dead') { w.dead = (w.dead || 0) + dt; A.pose('down', w.dead / .95, dt, .1); free = .2; }
    const big = p.giant > 0 ? 1 + .28 * min(1, p.giant * 3) * min(1, (8 - p.giant) * 5) : 1; A.root.scale.setScalar(this.A.kind.knight.h * big); if (p.giant > 0 && random() < dt * 22) this.fx.ember(p.x + R(-.6, .6), R(0, 2), p.z + R(-.6, .6), [1, .6, .2], .15); if (p.dark > 0 && random() < dt * 24) this.fx.glow.add(p.x + R(-.4, .4), R(.1, 1.5), p.z + R(-.4, .4), 0, .5, 0, .5, .16, [.5, .2, 1], .8); if (p.rich > 0 && random() < dt * 12) this.fx.ember(p.x + R(-.4, .4), R(.2, 1.6), p.z + R(-.4, .4), [1, .8, .2], .1); if (p.safe > .5 && st !== 'roll') this.fx.glow.add(p.x, 1, p.z, 0, 0, 0, .05, 2.6, [.25, .4, .7], .28);
    // 물길에서는 허리 아래가 잠기고 걸을 때 물이 튐
    const low = this.stage.low(p.x, p.z), F = this.fx; w.dip = (w.dip || 0) + (low - (w.dip || 0)) * min(1, dt * 14); if (st !== 'leap') y += w.dip; if (this.sim.wet(p.x, p.z) && st !== 'leap' && w.sv > 1 && random() < dt * 26) F.glow.add(p.x + R(-.3, .3), .02, p.z + R(-.3, .3), R(-.9, .9), R(1, 2.6), R(-.9, .9), .45, .13, [.35, .85, .85], .7, 9);
    // 얼어붙은 몸: 얼음덩이에 싸였다가 깨짐
    const B = mine ? F.block : st === 'ice' ? w.block ||= this.copy(F.block) : w.block; if (st === 'ice') { B.visible = true; B.position.set(p.x, y + .98, p.z); B.rotation.y = 1.3; } else if (B && B.visible) { B.visible = false; F.chips(p.x, 1, p.z, 22, [.6, .78, .95], null, 4); F.sparks(p.x, 1, p.z, 14, ICE, 4); F.lamp(p.x, 1, p.z, 5, [.8, 1.8, 3.2], .3); } w.st = st;
    const c = st === 'ice' ? .8 : min(.45, max(0, p.chill - 25) / 160); A.u.uTint.value.setRGB(1 - .5 * c, 1 - .16 * c, 1 + .25 * c); if (p.chill > 60 && random() < dt * 9) F.glow.add(p.x + R(-.35, .35), R(.4, 1.8), p.z + R(-.35, .35), 0, -.35, 0, .8, .09, ICE, .8); if (p.fleet > 0 && random() < dt * 20) F.glow.add(p.x + R(-.3, .3), R(.1, .7), p.z + R(-.3, .3), 0, .3, 0, .4, .12, [.7, .85, 1.1], .7);
    A.root.position.set(p.x, y, p.z); A.root.rotation.y = a; if (st !== 'ice') A.wind(dt, lift, max(-1, min(1, -w.va * .12)), this.t, free); A.u.uFlash.value = p.hurt * .55; A.root.visible = true;
    const ring = mine ? F.ring : st === 'spin' ? w.ring ||= this.copy(F.ring) : w.ring; if (st === 'spin') { ring.visible = true; ring.position.set(p.x, .95, p.z); ring.rotation.y = a + 1.2; ring.scale.setScalar((p.wide || s.reach) + .15); ring.material.uniforms.uA.value = min(1, p.t * 7) * min(1, (p.dur - p.t) * 6); ring.material.uniforms.uC.value.setRGB(1, .42, .1); if (random() < dt * 60) this.fx.sparks(p.x + sin(a) * s.reach * .8, .9, p.z + cos(a) * s.reach * .8, 1, FIRE, 3, a + 1.5); } else if (ring) ring.visible = false;
  }
  beast(f, dt) {
    let a = this.foes.get(f.id); if (a && a.key !== f.k) { this.back(a); this.foes.delete(f.id); a = null; } const vis = this.light.at(f.x, f.z), gone = f.st === 'dead' && a && a.deadT > 2.6; if (gone || f.st === 'dead' && !a) { if (a) { this.back(a); this.foes.delete(f.id); } return; } if (!a) { if (vis < .04) return; a = this.foe(f); }
    if (vis < .03 && f.st !== 'dead') { a.root.visible = false; if (vis === 0 && f.st === 'sleep') { this.back(a); this.foes.delete(f.id); } return; } a.root.visible = true;
    const g = bossy(f.k), body = FOES[f.k].body; if ((f.ice > 0) !== a.cold) { a.cold = f.ice > 0; a.u.uTint.value.set(a.cold ? 0x7fc4ff : a.tint); } a.v += ((f.v || 0) - a.v) * min(1, dt * 12); a.ph += dt * (a.v > .3 ? a.v / ((STRIDE[body] || 1.9) * f.size) * (f.k === 'crab' && f.side > 0 ? -1 : 1) : .42); let y = this.stage.low(f.x, f.z);
    const act = g ? ACT[f.act] || 'cleave' : SMALL[f.act] || 'hit';
    if (f.st === 'dead') { a.deadT += dt; const c = g ? 1.5 : .6; a.pose('down', a.deadT / c, dt, .06); const w = g ? 1.7 : 1.05; a.u.uGone.value = max(0, (a.deadT - w) / 1.1); if (a.deadT > w && a.deadT < w + .9 && random() < dt * (g ? 90 : 26)) this.fx.ember(f.x + R(-.6, .6) * (g ? 2 : 1), R(.05, .5), f.z + R(-.6, .6) * (g ? 2 : 1), FIRE, .09); }
    else if (f.st === 'rise') { const q = min(1, f.t / .9); a.pose('down', 1 - q, dt, .01); y -= .5 * (1 - q); }
    else if (f.stun > 0) { if (!a.cold) a.pose('idle', a.ph * 2.5, dt, .1); }
    else if (g && f.call && f.wait > .15 && f.st === 'chase') a.pose('roar', 1 - f.wait / 1.1, dt, .12);
    else if (f.st === 'wind') { if (f.act === 'dash') a.pose(g ? 'roar' : 'walk', g ? .1 + f.t / f.dur * .25 : .2, dt, .12); else a.pose(act, f.t / f.dur * .5, dt, .1); }
    else if (f.st === 'hit') { if (f.act === 'dash') a.pose(g ? 'dash' : 'walk', this.t * 2.6, dt, .08); else if (act === 'leap') { a.pose(act, .5 + min(1, f.t / .4) * .3, dt, .05); y += sin(min(1, f.t / .4) * PI) * 1.5; } else a.pose(act, .5 + f.t / .3 * .22, dt, .05); }
    else if (f.st === 'rest' && f.t < f.dur * .55 && a.v < .3) a.pose(f.act === 'dash' ? 'idle' : act, .72 + f.t / f.dur * .5, dt, .1);
    else if (a.v > .3) a.pose('walk', a.ph, dt, .15); else a.pose('idle', a.ph, dt, .2);
    if (a.c1 >= 0 && f.st !== 'dead') a.wind(dt, min(1, a.v / 6) + (f.st === 'hit' ? .3 : 0), 0, this.t + a.ph, .8);
    if (y < -.1 && a.v > .5 && random() < dt * 12) this.fx.glow.add(f.x + R(-.3, .3), .02, f.z + R(-.3, .3), R(-.8, .8), R(.8, 2.2), R(-.8, .8), .4, .12, [.3, .8, .8], .6, 9);
    a.root.position.set(f.x, y, f.z); a.root.rotation.y = f.a; a.u.uFlash.value = f.flash * (f.st === 'dead' ? max(0, 1 - a.deadT * 6) : 1); if (f.stun > 0 && !a.cold) a.root.rotation.z = sin(this.t * 22) * .05; else a.root.rotation.z = 0;
    if (f.act === 'dash' && !g && f.st === 'hit' && random() < dt * 40) this.fx.puff(f.x, .1, f.z, 1, [.32, .29, .26], .8, .35, 1); if (f.k === 'ringer' && f.st === 'wind') { const b = f.act === 'ring' ? a.hold.localToWorld(this.tmp.set(0, .4 / a.K.h, 0)) : a.bones[a.K.names.indexOf('hand.L')].getWorldPosition(this.tmp); this.fx.glow.add(b.x, b.y, b.z, 0, .2, 0, .07, .16 + f.t / f.dur * .4, [1, .55, .16], .5); }
    if (f.k === 'master' && f.st !== 'dead' && random() < dt * (f.st === 'wind' ? 46 : 12)) { const b = a.hold.localToWorld(this.tmp.set(0, 2.3 / a.K.h, 0)); this.fx.ember(b.x + R(-.4, .4), b.y + R(-.3, .3), b.z + R(-.4, .4), FIRE, .15); }
    if (f.k === 'master' && f.mad && f.st !== 'dead') { const b = a.bones[a.K.names.indexOf('head')].getWorldPosition(this.tmp); this.fx.glow.add(b.x, b.y + .3, b.z, 0, 0, 0, .05, 1.7 + sin(this.t * 9) * .15, [1, .5, .12], .5); if (random() < dt * 40) this.fx.ember(b.x + R(-.3, .3), b.y + R(.1, .7), b.z + R(-.3, .3), [1, .7, .25], .2); }
    if (f.rage > 0 && f.st !== 'dead' && random() < dt * 22) { const q = random() * TAU; this.fx.glow.add(f.x + sin(q) * .7 * f.size, .1, f.z + cos(q) * .7 * f.size, 0, R(1.2, 2.6), 0, .5, .13, [1, .7, .2], .9); }
    if ((f.k === 'imp' || f.k === 'golem') && f.st !== 'dead' && random() < dt * 5) this.fx.ember(f.x + R(-.4, .4), R(.6, 1.8), f.z + R(-.4, .4), FIRE, .09);
    if ((f.k === 'cult' || f.k === 'hag') && f.st === 'wind') { const h = f.k === 'hag', b = h ? a.hold.localToWorld(this.tmp.set(0, .92 / a.K.h, 0)) : a.bones[a.K.names.indexOf('hand.R')].getWorldPosition(this.tmp); this.fx.glow.add(b.x, b.y + (h ? 0 : .12), b.z, 0, .2, 0, .09, .25 + f.t / f.dur * .7, h ? TEAL : VIO, .8); }
    if (f.burn > 0 && random() < dt * 14) this.fx.ember(f.x + R(-.3, .3), R(.4, 1.5), f.z + R(-.3, .3), FIRE, .14); if (g && f.hp < f.max * .5 && f.st !== 'dead' && random() < dt * 14) this.fx.ember(f.x + R(-1, 1), R(.5, 3), f.z + R(-1, 1), [FIRE, TEAL, ICE, FIRE][this.sim.deep], .13);
    if (f.elite && f.st !== 'dead' && random() < dt * 6) this.fx.ember(f.x + R(-.4, .4), R(.2, 1.6), f.z + R(-.4, .4), f.mods.includes('volt') ? [.7, .4, 1] : f.mods.includes('fast') ? [.5, .8, 1.1] : f.mods.includes('wet') ? TEAL : f.mods.includes('cold') ? ICE : [1, .55, .2], .11); if (f.weak > 0 && f.st !== 'dead' && random() < dt * 5) this.fx.glow.add(f.x + R(-.3, .3), FOES[f.k].h * f.size, f.z + R(-.3, .3), 0, -.6, 0, .6, .12, [.9, .7, .3], .7);
  }
  /* 푸른 문: 마을과 던전을 잇는 문, 대장이 쓰러진 자리의 나가는 문 */
  gates(dt) { const S = this.sim, L = [S.door, S.exitAt && S.exitAt.portal ? S.exitAt : null]; this.fx.doors.forEach((m, i) => { const d = L[i]; m.visible = !!d; if (!d) { m.k = 0; return; } m.k = min(1, (m.k || 0) + dt * 1.8); m.material.uniforms.uA.value = m.k; m.position.set(d.x, .02, d.z); if (random() < dt * 16) this.fx.glow.add(d.x + R(-.6, .6), R(.1, 2.4), d.z + R(-.6, .6), 0, R(.2, .7), 0, .9, .1, [.4, .7, 1.2], .9); }); }
  camera(dt) {
    const p = this.sim.p, c = this.cam, k = 1 - exp(-dt * 7), look = this.h > this.w ? .9 : .4; this.at.x += (p.x - this.at.x) * k; this.at.z += (p.z - this.at.z) * k; const el = .92, yaw = PI / 4, q = this.fx.shake ** 2 * .35, D = this.dist * (this.zoom || 1), sx = (random() - .5) * q, sy = (random() - .5) * q;
    U.uCam.value.set(sin(yaw) * cos(el), sin(el), cos(yaw) * cos(el)); c.position.set(this.at.x + U.uCam.value.x * D + sx, look + U.uCam.value.y * D + sy, this.at.z + U.uCam.value.z * D - sx); c.lookAt(this.at.x + sx, look + sy, this.at.z - sx); if (this.h > this.w) c.setViewOffset(this.w, this.h, 0, this.h * .045, this.w, this.h); else c.clearViewOffset(); c.updateMatrixWorld(); U.uEye.value.set(p.x, .9, p.z);
    this.sun.position.set(p.x + .5, 4.9, p.z + .5); this.sun.target.position.set(p.x, 0, p.z); this.sun.target.updateMatrixWorld();
  }
  /* 가방의 '내 기사': 지금 차림으로 선 모습을 c에 한 장 그림. 같은 화면판의 구석에 그려 옮긴 뒤 세상을 다시 그림 */
  portrait(c) {
    const r = this.r, A = this.hero, k = this.q * min(devicePixelRatio || 1, 2), w = min(this.w, c.width / k), h = min(this.h, c.height / k), hid = [], cam = this.face ||= new T.PerspectiveCamera(22, 1, .5, 30), p = A.root.position, y0 = p.y, a = A.root.rotation.y, bg = r.getClearColor(new T.Color()), sun = this.sun.intensity, sky = this.hemi.intensity, g = A.u.uTint.value.clone(), fog = U.uFog.value.toArray(), sc = A.root.scale.x;
    if (this.sim.p.st !== 'dead') { this.dress(); A.pose('idle', .12, 9, .01); A.wind(.3, 0, 0, 1, 1); } for (const o of this.sc.children) if (!o.isLight && o !== A.root && o !== this.sun.target && o.visible) { o.visible = false; hid.push(o); }
    const see = A.root.visible; A.root.visible = true; p.y = 0; A.root.scale.setScalar(this.A.kind.knight.h); A.u.uTint.value.setRGB(1.12, 1.08, 1.02); A.u.uFlash.value = 0; this.sun.intensity = max(34, sun * 1.25); this.hemi.intensity = max(1.4, sky * 1.6); U.uFog.value.set(0, 0, 0);
    cam.aspect = w / h; cam.fov = 21; cam.updateProjectionMatrix(); const d = 7.4, q = a + .45; cam.position.set(p.x + sin(q) * d, 1.6, p.z + cos(q) * d); cam.lookAt(p.x, .98, p.z); r.setClearColor(0x0d0a08); r.setScissorTest(true); r.setScissor(0, 0, w, h); r.setViewport(0, 0, w, h); r.render(this.sc, cam);
    const el = r.domElement, pw = Math.floor(w * r.getPixelRatio()), ph = Math.floor(h * r.getPixelRatio()); c.getContext('2d').drawImage(el, 0, el.height - ph, pw, ph, 0, 0, c.width, c.height);
    r.setScissorTest(false); r.setViewport(0, 0, this.w, this.h); r.setClearColor(bg); for (const o of hid) o.visible = true; A.root.visible = see; p.y = y0; A.root.scale.setScalar(sc); A.u.uTint.value.copy(g); this.sun.intensity = sun; this.hemi.intensity = sky; U.uFog.value.set(...fog); r.render(this.sc, this.cam);
  }
  // 세상의 자리 → 화면 자리
  xy(x, y, z, o = {}) { const v = this.tmp.set(x, y, z).project(this.cam); o.x = (v.x + 1) / 2 * this.w; o.y = (1 - v.y) / 2 * this.h; o.on = v.z < 1 && abs(v.x) < 1.1 && abs(v.y) < 1.1; return o; }
}
const t2 = t => t / 3.2;
// 새벽 마을의 먼 빛 (재질에 넣는 값과, 아무것도 없는 곳의 화면 색)
const FOG = [.34, .2, .125], FOGC = 0x9a7c63;
