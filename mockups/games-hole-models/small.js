// 작은 물건: 딸기, 도넛, 도토리, 파인애플, 카메라, 토스터
import { Kit, Skin, cut, FRONT, BACK, LEFT, RIGHT, TOP, TAU, V, lerp, clamp, step, col, mix, rng, noise, golden, mat, metal, cloth, wood, glass, fillet, rrect, circle, star, heart, soft, sheet, lathe, ball, box, slab, tube, pill, torus, leaf } from './kit.js';
const { sin, cos, PI, hypot, min, max, abs, sqrt, atan2 } = Math;

export function berry() {
  const K = new Kit(), R = rng(7), N = 44, body = t => [.455 * sin(PI * clamp(t) ** 1.28) ** .60, lerp(-.60, .42, t) - .05 * step(.86, 1, t)];
  const seeds = []; for (let i = 0; i < N; i++) { const t = .10 + .76 * (i + .5) / N, a = i * 2.399963 + .1, tt = sqrt(t) * .93; seeds.push([tt, a]); }
  const at = (t, a) => { const [r, y] = body(t), w = 1 + .025 * sin(a * 3 + 1) * t; return V(cos(a) * r * w, y, sin(a) * r * w); }, nor = (t, a) => at(t, a + .01).sub(at(t, a - .01)).cross(at(min(.995, t + .01), a).sub(at(t - .01, a))).normalize().multiplyScalar(-1);
  const pts = seeds.map(s => at(...s));
  K.at(0, 0, 0, () => {
    const skin = sheet(34, 24, (u, v) => { const t = clamp((1 - cos(v * PI)) / 2, 0, 1) * .55 + v * .45, p = at(clamp(t, 0, 1), u * TAU); let d = 9; for (const q of pts) d = min(d, p.distanceTo(q)); return p.multiplyScalar(1 - .045 * (1 - step(.0, .062, d))); }, { wrapU: true });
    K.add(skin, mat(p => { let d = 9; for (const q of pts) d = min(d, p.distanceTo(q)); const c = mix(mix('#c80f22', '#f0253a', step(-.5, .1, p.y)), '#ff9a86', step(.30, .43, p.y) * .75); return mix(c, '#a80a1c', (1 - step(.02, .07, d)) * .55); }, .16));
    seeds.forEach(([t, a], i) => { const n = nor(t, a), p = at(t, a).addScaledVector(n, -.012); K.aim(p, n, () => K.at(0, 0, 0, () => K.add(ball(.018, .014, .029, 6), mat(i % 3 ? '#ffd76a' : '#f5b93c', .35)), {}), 0); });
    for (let i = 0; i < 8; i++) { const a = i / 8 * TAU + R() * .25, l = .33 + R() * .08; K.at(cos(a) * .02, .385, sin(a) * .02, () => K.add(leaf(l, .185, { bend: .42 + R() * .30, fold: .42, n: 6, t: .026, wide: .40 }), mat(p => mix('#2b8229', '#63b534', step(0, .8, p.x / l) * .8 + abs(p.z) * 2), .38)), { ry: -a, rz: .18 }); }
    for (let i = 0; i < 6; i++) { const a = i / 6 * TAU + .3; K.at(0, .405, 0, () => K.add(leaf(.21, .12, { bend: -.35, fold: .35, n: 5, t: .016 }), mat('#78c040', .4)), { ry: -a, rz: .45 }); }
    K.add(tube([[0, .36, 0], [.01, .47, .01], [.06, .57, .02]], t => .032 - .006 * t + (t > .9 ? .010 : 0), { n: 8, s: 8 }), mat(p => mix('#5fae35', '#b5dd74', step(.5, .62, p.y)), .45));
  }, { rz: .62, rx: .42 });
  return K;
}

export function donut() {
  const K = new Kit(), R = rng(21), A = .335, B = .165, edge = th => -.02 + .22 * sin(th * 5 + .4) + .12 * sin(th * 8 + 2) + .06 * sin(th * 13), wob = a => 1 + .02 * sin(a * 3 + 1);
  const P = (th, ph, r) => { const y = sin(ph) * r * (sin(ph) < 0 ? .86 : .96); return [cos(th) * (A * wob(th) + cos(ph) * r), y, sin(th) * (A * wob(th) + cos(ph) * r)]; };      // ph 0 바깥, PI/2 위, PI 안쪽
  K.add(sheet(24, 44, (u, v) => P(v * TAU, u * TAU, B), { wrapU: true, wrapV: true }), mat(p => { const y = p.y / B, r = noise(p.x * 9, 3, p.z * 9) * .09; return mix(mix('#b9651f', '#e9a24b', step(-.95, -.25, y)), '#ffe2a6', (1 - step(.03, .26, abs(y + .10 + r))) * .9); }, .62, { k: 4, f: 34 }));
  const ice = (u, v) => { const th = v * TAU, lo = -edge(th) * 1.0, hi = PI + .28 + .16 * sin(th * 6 + 1), t = u, ph = lerp(lo, hi, t), lip = min(1, sin(clamp(t * 9, 0, 1) * PI / 2)) * min(1, sin(clamp((1 - t) * 9, 0, 1) * PI / 2)), puff = 1 + .28 * (1 - step(.05, .22, min(t, 1 - t))) * lip; return P(th, ph, B - .010 + .032 * lip * puff); };
  K.add(sheet(22, 84, ice, { wrapV: true, open: true }), mat(p => mix('#ff6fa8', '#ff9cc6', step(.02, .17, p.y)), .1));
  const C = ['#ffffff', '#ffd83d', '#5cc8ff', '#7be07b', '#8c6bff', '#ff4f5e']; for (let i = 0; i < 58; i++) { const th = i * 2.399963 + R() * .3, ph = PI * (.5 + (R() - .5) * .98), q = V(...P(th, ph, B + .026)), n = V(cos(th) * cos(ph), sin(ph), sin(th) * cos(ph)); K.aim(q, n, () => K.add(pill(.040, .0115, 6), mat(C[i % 6], .22)), R() * TAU); }
  return K;
}

export function acorn() {
  const K = new Kit(), R = rng(5);
  K.at(0, 0, 0, () => {
    K.add(lathe(fillet([[0, -.52], [.022, -.50, .01], [.04, -.45, .03], [.20, -.36, .12], [.315, -.14, .3], [.335, .08, .2], [.30, .20]], false, 6), 32, { crease: 0 }), mat(p => { const a = atan2(p.z, p.x), s = noise(cos(a) * 7, p.y * .7, sin(a) * 7) * .5 + .5; return mix(mix('#8a4313', '#d98a3c', step(-.5, .1, p.y)), '#f2b566', s * .32 * step(-.48, -.1, p.y)); }, .13));
    const cap = t => { const a = t * PI / 2; return [cos(a) * .405, .06 + sin(a) * .30]; };                                     // 깍정이: 비늘을 기와처럼 겹침
    K.add(lathe([[.30, .10], [.36, .045], [.398, .055], ...Array.from({ length: 9 }, (_, i) => cap((i + .5) / 9)), [0, .36]], 32, { crease: 60 }), mat('#5e3514', .7));
    K.add(ball(.10, .035, .10, 12), mat('#7d4a1e', .6), 0, .345, 0); const rows = 6; for (let j = 0; j < rows; j++) { const t = .03 + j / rows * .90, [r, y] = cap(t), n = max(6, Math.round(r * 44)), nx = cos(t * PI / 2) * .3, ny = sin(t * PI / 2) * .405, l = hypot(nx, ny); for (let i = 0; i < n; i++) { const a = (i + (j % 2) * .5) / n * TAU, N = V(cos(a) * nx / l, ny / l, sin(a) * nx / l), T = V(-cos(a) * ny / l, nx / l, -sin(a) * ny / l), w = r * TAU / n; K.at(0, 0, 0, () => { const c = mix('#6a3a16', '#94602c', R() * .7), g = ball(.5, .5, .5, 7); K.aim(V(cos(a) * r, y, sin(a) * r).addScaledVector(T, .012), N.clone().addScaledVector(T, -.35), () => K.at(0, .002, 0, () => K.add(g, mat(p => mix(c, '#d9a660', step(.12, .5, -p.z) * .0 + step(.05, .5, p.y) * .45), .55)), { s: [w * 1.14, .075, w * 1.3] }), 0); }); } }
    K.add(tube([[0, .34, 0], [.01, .42, 0], [.05, .50, .01]], t => .040 - .012 * t + (t > .85 ? .012 : 0), { n: 8, s: 9 }), mat(p => mix('#6b3e18', '#a8743a', step(.4, .5, p.y)), .7));
  }, { rz: -.20, rx: -.34 });
  return K;
}

export function pine() {
  const K = new Kit(), R = rng(3), N = 118, prof = t => { const y = lerp(0, .60, t), k = sin(clamp(.10 + t * .86) * PI) ** .42; return [.315 * k, y]; };
  K.add(lathe([[0, 0], ...Array.from({ length: 15 }, (_, i) => prof(i / 14)), [0, .60]], 28, { crease: 0 }), mat(p => mix('#9c5a10', '#c98518', p.y * 1.6), .6));
  for (let i = 0; i < N; i++) {                                                                // 눈: 나선으로 돌아가며 박힌 마름모
    const t = (i + .5) / N * .97 + .015, [r, y] = prof(t), a = i * 2.399963, [r2, y2] = prof(min(1, t + .01)), [r1, y1] = prof(max(0, t - .01)), tx = r2 - r1, ty = y2 - y1, l = hypot(tx, ty) || 1, n = V(cos(a) * ty / l, -tx / l, sin(a) * ty / l), s = .062 * (.72 + .4 * sin(t * PI)), g = R() * .3;
    K.aim(V(cos(a) * r, y, sin(a) * r), n, () => { K.add(lathe([[s * 1.10, -.012], [s * 1.02, .008], [s * .72, .024], [s * .34, .029], [0, .026]], 6, { crease: 24 }), mat(p => mix(mix('#c26a10', '#ffb21f', step(-.012, .012, p.y)), '#ffe173', step(.018, .03, p.y) * (.55 + g)), .32)); K.add(lathe([[.013, .022], [.009, .036], [.002, .058]], 5), mat(p => mix('#7a8f2a', '#6b3d12', step(.03, .055, p.y)), .5), 0, 0, 0, { rx: .0 }); }, a + i);
  }
  const G = ['#2f8a3c', '#43a648', '#5dbb52', '#87d060']; for (let j = 0; j < 5; j++) { const n = [11, 10, 8, 6, 4][j]; for (let i = 0; i < n; i++) { const a = (i + j * .5) / n * TAU + R() * .14, up = [.42, .78, 1.05, 1.28, 1.44][j], l = [.25, .30, .33, .35, .36][j] * (.92 + R() * .16); K.at(cos(a) * .035, .585 + j * .012, sin(a) * .035, () => K.add(leaf(l, .085, { bend: [.62, .46, .34, .2, .08][j], fold: .55, n: 7, t: .014, wide: .22, tip: 1.3 }), mat(p => mix(col(G[min(3, j)]).clone().multiplyScalar(.75), G[min(3, j + (i % 2 ? 0 : 1))], step(0, .5, p.x / l) + abs(p.z) * 4), .34)), { ry: -a, rz: up }); } }
  return K;
}

export function camera() {
  const K = new Kit(), W = 1, H = .70, D = .48, pink = '#ff9fc0', cream = '#fff4e4', mint = '#7fdccb';
  const body = box(W, H, D, .13, { a: 5, m: 5, warp: (x, y, z) => [x, y, z + (z > 0 ? .05 * (1 - (x / .5) ** 2) * (1 - (y / .36) ** 2) : 0)] }); K.at(0, H / 2, 0, () => {
    { const [lo, hi] = cut(body, 1, .165); K.add(lo, mat(pink, .28)); K.add(hi, mat(cream, .28)); } const S = new Skin(body), F = FRONT(), B = BACK();
    for (const [f, w] of [[F, .36], [B, .36]]) K.add(S.line(f, [[-w - .1, .168], [w + .1, .168]], .008), mat('#e8dccb', .4)); K.add(S.line(F, rrect(.86, .40, .08).map(p => [p[0], p[1] - .075]), .0055, { closed: true }), mat('#f27fa8', .4));
    // 렌즈: 통 세 겹, 톱니 고리, 유리
    K.at(-.06, -.055, .275, () => { K.add(lathe([[.262, -.06], [.262, .015], [.25, .03], [.225, .034]], 44), mat(cream, .25)); K.add(lathe(fillet([[.222, -.02], [.222, .10, .012], [.19, .10, .012], [.19, .02]], false, 3), 44), mat('#ff7fab', .28)); for (let i = 0; i < 40; i++) { const a = i / 40 * TAU; K.add(box(.012, .055, .014, .004, { a: 1 }), mat('#ff97bb', .3), cos(a) * .223, .055, sin(a) * .223, { ry: -a }); }
      K.add(lathe(fillet([[.188, .05], [.188, .145, .01], [.168, .145, .01], [.150, .085], [.118, .075]], false, 3), 44), metal('#f4f6fa', .16)); K.add(lathe([[.150, .088], [.132, .080], [.118, .070], [.0, .062]], 36), mat('#1b2036', .3)); K.add(lathe([[.108, .070], [.106, .078], [.07, .094], [.035, .102], [0, .104]], 32, { crease: 60 }), glass('#16294a')); K.add(torus(.112, .006, 32, 6), metal('#ffd36b', .2), 0, .078, 0); K.add(ball(.026, .006, .018, 10), mat('#ffffff', .05), -.040, .102, -.040); K.add(ball(.011, .004, .009, 8), mat('#cfe6ff', .05), .034, .100, .036); }, { rx: PI / 2 });
    // 플래시, 뷰파인더, 표시등, 이름표
    K.at(.335, .225, .232, () => { K.add(slab(rrect(.19, .125, .03), .05, .012), metal('#eef2f8', .2)); K.add(slab(rrect(.155, .09, .018), .012, .003), mat('#fffbe6', .08), 0, 0, .025); for (let i = -4; i <= 4; i++) K.add(box(.006, .08, .008, .003, { a: 1 }), mat('#ffe7a0', .2), i * .017, 0, .031); });
    K.at(-.30, .235, .232, () => { K.add(slab(rrect(.14, .105, .03), .05, .012), mat(mint, .25)); K.add(slab(rrect(.10, .066, .018), .012, .004), glass('#1c3550'), 0, 0, .025); K.add(ball(.014, .008, .005, 8), mat('#ffffff', .05), -.026, .014, .031); });
    K.add(ball(.017, .017, .012, 12), mat('#ff4a4a', .1), .12, .245, .240); for (const [g, m, x] of [[slab(star(.040), .020, .006), metal('#ffd45e', .22), .365], [slab(heart(.030), .018, .005), mat('#ff4f86', .2), .275]]) { const h = S.at(F, x, -.215, .004); K.add(g, m, h.p.x, h.p.y, h.p.z); }
    // 윗면: 셔터, 필름 틈, 다이얼
    K.at(-.30, .345, 0, () => { K.add(lathe(fillet([[.085, 0], [.085, .022, .008], [.062, .026]], false, 3), 28), metal('#eef2f8', .2)); K.add(lathe(fillet([[.058, .01], [.058, .058, .016], [0, .062]], false, 4), 26), mat('#ff5c86', .16)); });
    K.at(.29, .345, .03, () => { K.add(lathe(fillet([[.072, 0], [.072, .04, .008], [0, .043]], false, 3), 30), mat(mint, .3)); for (let i = 0; i < 20; i++) { const a = i / 20 * TAU; K.add(box(.01, .032, .012, .003, { a: 1 }), mat('#6accba', .35), cos(a) * .072, .02, sin(a) * .072, { ry: -a }); } K.add(box(.008, .006, .045, .003, { a: 1 }), mat('#ffffff', .3), 0, .045, -.024); });
    K.add(box(.40, .012, .055, .006), mat('#4b3f55', .7), 0, .349, -.045); K.add(box(.36, .035, .012, .004), mat('#ffffff', .35), 0, .352, -.045); K.add(slab(rrect(.13, .04, .012), .03, .006), metal('#dfe5ee', .22), 0, .352, .09, { rx: -PI / 2 });
    // 뒤: 화면과 단추, 옆: 고리와 끈
    K.at(0, -.05, -.245, () => { K.add(slab(rrect(.46, .32, .04), .03, .01), mat(cream, .3), .1, .02, 0); K.add(slab(rrect(.38, .24, .02), .012, .003), glass('#23344e'), .1, .02, -.014); for (let i = 0; i < 3; i++) K.add(lathe([[.028, 0], [.028, .012], [0, .016]], 16), mat(['#7fdccb', '#ffd45e', '#ff7fab'][i], .25), -.27, .11 - i * .09, -.004, { rx: -PI / 2 }); });
    K.twin(() => K.add(torus(.034, .010, 18, 7), metal('#eef2f8', .2), .505, .17, 0, { rz: PI / 2, rx: 0 }));
    K.add(tube([[.51, .17, .0], [.545, .10, .04], [.55, -.10, .08], [.54, -.24, .13], [.50, -.318, .20], [.42, -.333, .28], [.44, -.336, .35], [.53, -.336, .33], [.56, -.325, .22], [.555, -.18, .09], [.545, .06, .02], [.51, .16, -.01]], .0125, { n: 60, s: 7 }), cloth('#59c9b6', 90));
  }); return K;
}

export function toaster() {
  const K = new Kit(), mint = '#7fe0b8', W = .70, L = .92, H = .56;
  const taper = (x, y, z) => { const t = clamp((y + H / 2) / H), k = 1 - .10 * t ** 2; return [x * k, y, z * (1 - .05 * t ** 2)]; }, body = box(W, H, L, .15, { a: 5, m: 5, warp: taper });
  for (const x of [-1, 1]) for (const z of [-1, 1]) K.add(lathe(fillet([[0, 0], [.042, 0, .01], [.05, .05, .01], [.05, .08]], false, 3), 16), mat('#4a4f63', .6), x * .20, 0, z * .33);
  K.at(0, .07, 0, () => K.add(box(W + .022, .070, L + .022, .022, { a: 3, m: 4 }), metal('#f2f5fa', .14), 0, .030, 0));
  K.at(0, .012 + H / 2, 0, () => {
    K.add(body, mat(p => mix('#54c79a', mint, step(-.28, .05, p.y)), .16)); const S = new Skin(body), F = FRONT(), T = TOP(), Rr = RIGHT(), Lf = LEFT();
    K.add(S.line(T, rrect(.50, .74, .09).map(p => p), .010, { closed: true, s: 6 }), metal('#f4f7fb', .15)); K.add(S.patch(T, rrect(.485, .725, .085, 5), { lift: .004 }), metal('#e3e9f0', .24));
    for (const x of [-.115, .115]) {                                                            // 빵 넣는 틈과 구운 빵
      K.at(x, H / 2, 0, () => { K.add(slab(rrect(.125, .60, .03), .028, .008, { holes: [rrect(.088, .56, .015)] }), metal('#ffffff', .12), 0, .006, 0, { rx: -PI / 2 }); K.add(box(.086, .02, .555, .004), mat('#3a2a2c', .9), 0, -.028, 0); for (let i = -4; i <= 4; i++) K.add(box(.09, .006, .006, .002, { a: 1 }), metal('#cfd6df', .3), 0, -.006, i * .062); });
      const bread = fillet([[-.215, -.22, .03], [.215, -.22, .03], [.215, .07, .04], [.262, .12, .05], [.245, .215, .10], [0, .255, .4], [-.245, .215, .10], [-.262, .12, .05], [-.215, .07, .04]], true, 4); K.at(x, H / 2 + (x < 0 ? .105 : .075), 0, () => { K.add(slab(bread, .066, .020, { n: 3 }), mat('#b0601f', .6, { k: 4, f: 40 })); for (const s of [-1, 1]) K.add(slab(bread.map(p => [p[0] * .86, p[1] * .86]), .010, .004), mat(p => mix('#ffdf9e', '#e8a552', clamp(hypot(p.x / .22, p.y / .21) ** 3 * .8 + noise(p.x * 14, p.y * 14, x) * .22)), .7, { k: 4, f: 34 }), 0, 0, s * .031); }, { ry: PI / 2, rx: 0 });
    }
    // 앞: 손잡이 홈, 다이얼, 불 들어오는 단추
    K.at(0, 0, L / 2 - .012, () => {
      K.add(slab(rrect(.062, .34, .03), .02, .006), metal('#eef2f7', .18), -.12, .02, .002, { rx: -.03 }); K.add(slab(rrect(.024, .29, .012), .012, .002), mat('#33303f', .8), -.12, .02, .012, { rx: -.03 }); K.at(-.12, .105, .035, () => { K.add(box(.030, .034, .06, .01), metal('#e8edf3', .2)); K.add(box(.150, .058, .055, .024, { a: 4 }), mat('#ff7a6b', .2), 0, 0, .045); K.add(box(.10, .008, .008, .003, { a: 1 }), mat('#ffb0a5', .3), 0, .008, .073); K.add(box(.10, .008, .008, .003, { a: 1 }), mat('#ffb0a5', .3), 0, -.010, .073); });
      K.at(.105, -.075, .006, () => { K.add(lathe(fillet([[.098, 0], [.098, .014, .006], [.08, .016]], false, 3), 36), metal('#f2f5fa', .15), 0, 0, 0, { rx: PI / 2 }); K.add(lathe(fillet([[.074, .004], [.070, .05, .012], [0, .053]], false, 4), 32), mat('#fff6e6', .25), 0, 0, 0, { rx: PI / 2 }); K.add(box(.014, .055, .014, .005), mat('#ff7a6b', .25), .022, .022, .052, { rz: -.8 }); for (let i = 0; i < 7; i++) { const a = -2.2 + i * .73; K.add(ball(.0075, .0075, .005, 7), mat(i < 5 ? '#ff9d5c' : '#ff5d5d', .3), sin(a) * .115, cos(a) * .115, .004); } });
      for (let i = 0; i < 3; i++) K.at(.035 + i * .07, .12, .006, () => { K.add(lathe(fillet([[.027, 0], [.027, .012, .004], [0, .014]], false, 3), 18), metal('#f2f5fa', .18), 0, 0, 0, { rx: PI / 2 }); K.add(ball(.018, .018, .009, 12), mat(['#ffd84a', '#ff9d5c', '#ff5d6e'][i], .08), 0, 0, .014); });
    });
    for (const f of [Rr, Lf]) { K.add(S.line(f, rrect(.60, .26, .08), .0055, { closed: true }), mat('#58c79c', .4)); for (let i = -2; i <= 2; i++) K.add(S.line(f, [[-.17, i * .034 - .0], [.17, i * .034]], .0065), mat('#4fbd93', .45)); }
    K.add(slab(rrect(.30, .06, .02), .012, .004), metal('#eef2f7', .2), 0, -.16, -L / 2 - .002); K.add(tube([[.15, -.20, -.45], [.17, -.29, -.50], [.24, -.34, -.51], [.30, -.336, -.44], [.31, -.336, -.34]], .014, { n: 24, s: 7 }), mat('#5a5f74', .55));
  }); return K;
}
