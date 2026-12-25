import re
S='../../mockups/games-crypt/'
def load(n): return open(S+n,encoding='utf8').read()
def reps(s,L):
    for a,b in L:
        assert s.count(a)==1,(s.count(a),a[:110]); s=s.replace(a,b)
    return s
def save(n,s): open(n,'w',encoding='utf8',newline='\n').write(s); print(n,len(s))
T3="'/vendor/three/three.module.min.js'"
# ── 빛
s=reps(load('light.js'),[("'./three.module.min.js'",T3),("'./rules.js'","'./blackbell-rules.js'"),
 ("candle: [[1, .58, .26], .95, 4.4] };","candle: [[1, .58, .26], .95, 4.4],\n  deep: [[.3, .55, 1], 1.9, 6.5], fire: [[1, .5, .2], 3.6, 12], lamp: [[1, .62, .3], 1.9, 7.5] };      // 봉인석(seal)은 부서지면 꺼져야 해서 움직이는 불빛으로 (blackbell-fx.js)"),
 ("const [c, pow, R] = KIND[l.k],","if (!KIND[l.k]) continue; const [c, pow, R] = KIND[l.k],"),
 ("    this.phase = 0; this.wasOpen = false;","    // 마을은 하늘 아래라 다 보임. 먼 곳만 어둠에 잠김\n    if (F.town) { for (let j = 0; j < H; j++) for (let i = 0; i < W; i++) { const x = (i + .5) * S, z = (j + .5) * S, d = hypot(max(0, x - 30), max(0, z - 30)), k = j * W + i, q = max(0, min(1, (15 - d) / 13)); if (solid[k]) continue; now0(this, k, q * q * (3 - 2 * q)); } this.vis.needsUpdate = true; }\n    this.phase = 0; this.wasOpen = false;"),
 ("export class Light {","const now0 = (L, k, v) => { L.now[k] = L.mem[k] = v; L.v8[k] = v * 255; };\n\nexport class Light {"),
 ("  see(x, z, dt, open) {\n","  see(x, z, dt, open) {\n    if (this.F.town) return;\n"),
 ("`crypt${","`blackbell${")])
save('blackbell-light.js',s)
# ── 캐릭터
s=reps(load('actor.js'),[("'./three.module.min.js'",T3),("'./light.js'","'./blackbell-light.js'"),
 ("this.all = [...this.bones, this.hold];","// 왼손에 드는 것(활): 팔을 앞으로 뻗으면 곧게 섬\n    this.left = new T.Group(); this.left.position.set(-K.grip[0], K.grip[1], K.grip[2]); this.left.rotation.y = Math.PI / 2; this.bones[K.names.indexOf('hand.L')].add(this.left);\n    this.all = [...this.bones, this.hold];"),
 ("const at = which === 'weapon' ? this.hold : this.arm;","const at = which === 'weapon' ? this.hold : which === 'left' ? this.left : this.arm;")])
save('blackbell-actor.js',s)
# ── 방
s=reps(load('stage.js'),[("'./three.module.min.js'",T3),("'./rules.js'","'./blackbell-rules.js'"),("'./light.js'","'./blackbell-light.js'"),
 ("const fl = new Mesher(), bo = new Mesher(), br = F.rooms.find(q => q.boss);","const fl = new Mesher(), bo = new Mesher(), out = new Mesher(), br = F.end === 'boss' && F.rooms.find(q => q.boss);"),
 ("if (open(x, y)) { const boss = F.g[y * F.W + x] === 9,","if (open(x, y) && F.g[y * F.W + x] !== 201) { const v = F.g[y * F.W + x], boss = br && v === 9,"),
 ("k = boss ? .1 : .235,","k = boss ? .1 : F.town ? (v === 200 ? .13 : .17) : .235,"),
 ("(boss ? bo : fl).quad(","(boss ? bo : v === 200 ? out : fl).quad("),
 ("add(fl.geo(), A.mat.floor, false); add(bo.geo(), A.mat.boss, false); add(wall.geo(), A.mat.wall, false); add(trim.geo(), A.mat.trim, false);",
  """this.pit(F, wall, trim);
    for (const [x0, z0, x1, z1] of F.rails || []) { const s = [0, 0]; trim.box(x0, 0, z0, x1, .72, z1, s, .82, 'xyzXZ'); trim.box(x0 - .07, .72, z0 - .07, x1 + .07, .86, z1 + .07, s, 1, 'xyzXZ'); for (const [x, z] of [[x0, z0], [x1 - .5, z1 - .5]]) { trim.box(x - .08, 0, z - .08, x + .58, 1.12, z + .58, s, .9, 'xyzXZ'); trim.box(x - .15, 1.12, z - .15, x + .65, 1.26, z + .65, s, 1, 'xyzXZ'); } }
    if (fl.i.length) add(fl.geo(), F.town ? A.mat.yard : A.mat.floor, false); if (bo.i.length) add(bo.geo(), A.mat.boss, false); if (out.i.length) add(out.geo(), A.mat.earth, false); add(wall.geo(), A.mat.wall, false); add(trim.geo(), A.mat.trim, false);"""),
 ("const by = {}; for (const p of F.props) (by[p.k] ||= []).push(p);","const by = {}; for (const p of F.props) if (!p.gone) (by[p.k] ||= []).push(p); // 하던 층을 이을 때 이미 부서진 것은 빼고\n   "),
 (": k === 'urn' ? .85 + (i * 7 % 5) * .08 : 1;",": k === 'urn' ? .85 + (i * 7 % 5) * .08 : p.s || 1;"),
 ("    const [g0, g1] = F.gate, mx","    if (F.gate.length) this.bars(F, A, add);\n    // 불꽃과 빛무리\n    const cold = l => l.k === 'altar' || l.k === 'deep' ? 1 : 0, fire = F.lights.filter(l => l.k !== 'seal').map((l, i) => l.k === 'torch' ? [l.x + sin(l.a) * .16, l.y + .06, l.z + cos(l.a) * .16, .62, i, 0] : l.k === 'coal' ? [l.x, l.flat ? .72 : 1.0, l.z, l.flat ? .55 : 1.0, i, 0] : l.k === 'altar' ? [l.x, 1.05, l.z, .85, i, 1] : l.k === 'fire' ? [l.x, .3, l.z, 1.55, i, 0] : l.k === 'lamp' ? [l.x, l.y - .1, l.z, .26, i, 0] : l.k === 'deep' ? [l.x, -1.4, l.z, .9, i, 1] : [l.x, .42, l.z, .3, i, cold(l)]);\n    this.root.add(this.flame = flames(fire, this.junk));\n    // 계단을 막은 푸른 불: 계단지기가 쓰러지면 꺼짐\n    if (F.pit && !F.town) { this.root.add(this.ward = flames(Array.from({ length: 7 }, (_, i) => [F.pit.x + .35 + i * .55, .02, F.pit.z + F.pit.l + .1, .8 + (i % 2) * .16, i + 60, 1]), this.junk)); }\n  }\n  /* 아래로 내려가는 계단: 앞에서 뒤(-z)로 내려감 */\n  pit(F, wall, trim) {\n    if (!F.pit) return;\n    const { x, z, w, l } = F.pit, n = 9, D = 3, s = [0, 0], lip = .22;\n    for (let i = 0; i < n; i++) { const y = -(i + 1) * D / n, z1 = z + l - i * l / n, z0 = z1 - l / n, c = max(.08, 1 - i / n); trim.quad([[x, y, z1], [x + w, y, z1], [x + w, y, z0], [x, y, z0]], [0, 1, 0], [[x * .235, z1 * .235], [(x + w) * .235, z1 * .235], [(x + w) * .235, z0 * .235], [x * .235, z0 * .235]], [c, c, c * .75, c * .75], s); }\n    const k = .235, dark = [.06, .5, .95, .95], W = (P, nn, uv, c) => wall.quad(P, nn, uv, c, s);\n    W([[x, -D, z], [x, -D, z + l], [x, 0, z + l], [x, 0, z]], [1, 0, 0], [[-z * k, -D * k], [-(z + l) * k, -D * k], [-(z + l) * k, 0], [-z * k, 0]], [.05, .3, .95, .8]); W([[x, -D, z], [x + w, -D, z], [x + w, 0, z], [x, 0, z]], [0, 0, 1], [[x * k, -D * k], [(x + w) * k, -D * k], [(x + w) * k, 0], [x * k, 0]], [dark[0], dark[0], .75, .75]);\n    trim.box(x - lip, 0, z, x, .34, z + l + .1, s, .95, 'xyzXZ'); trim.box(x + w, 0, z, x + w + lip, .34, z + l + .1, s, .95, 'xyzXZ'); for (const a of [x - .34, x + w - .06]) { trim.box(a, 0, z + l - .1, a + .4, .8, z + l + .3, s, .95, 'xyzXZ'); trim.box(a - .06, .8, z + l - .16, a + .46, .92, z + l + .36, s, 1, 'xyzXZ'); }\n  }\n  /* 쇠창살 문 */\n  bars(F, A, add) {\n    const [g0, g1] = F.gate, mx"),
 ("    // 쇠창살 문\n","")])
i=s.index("    // 불꽃과 빛무리\n    const fire = F.lights.map("); j=s.index("  }\n  smash(p)"); s=s[:i]+s[j:]
s=reps(s,[("step(dt, open) { if (open &&","step(dt, open, way) { if (this.ward) { this.ward.visible = !way; } if (open && this.gate &&"),
 ("  // 상자 뚜껑이","  /* 물건 위에서 살짝 떨림 (봉인석이 맞았을 때) */\n  jolt(p, t) { const [o, i] = p.at || []; if (!o) return; const { M, Q, Y, P, S } = this.tmp, s = p.s || 1; o.setMatrixAt(i, M.compose(P.set(p.x + sin(t * 90) * .05 * t, 0, p.z + sin(t * 70) * .05 * t), Q.setFromAxisAngle(Y, p.a), S.set(s, s, s))); o.instanceMatrix.needsUpdate = true; }\n  // 상자 뚜껑이")])
save('blackbell-stage.js',s)
