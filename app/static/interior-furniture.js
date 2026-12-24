// 3D 인테리어의 가구 32종 모양 (interior.js가 씀). 치수 m, 앞면 = +z, 바닥 중심 = 원점
// 통짜 가구는 로컬 AI(소파·침대·화분·옷)나 Blender(의자·변기·화장대)로 만든 모델, 서랍장은 Blender로 만든 부품을 조립, 칸이 치수대로 나뉘는 가구(옷장·주방장·선반 등)는 여기서 짜고 AI 재질을 입힘 (interior-art.js)
import * as THREE from '/vendor/three/three.module.min.js';
import { RoundedBoxGeometry } from '/vendor/three/addons/geometries/RoundedBoxGeometry.js';
import * as ART from '/interior-art.js';

export const M = (color, rough = 0.8, metal = 0) => new THREE.MeshStandardMaterial({ color, roughness: rough, metalness: metal });
export const shade = (c, l) => new THREE.Color(c).offsetHSL(0, 0, l);
export function rng(seed) { let s = (seed >>> 0) || 1; return () => (s = (Math.imul(s, 1664525) + 1013904223) >>> 0) / 4294967296; }
export function rb(g, w, h, d, mat, x, y, z, r = 0.02) {
  w = Math.max(w, 0.002); h = Math.max(h, 0.002); d = Math.max(d, 0.002);
  const rr = Math.max(0.0005, Math.min(r, w / 2 - 0.0005, h / 2 - 0.0005, d / 2 - 0.0005));
  const m = new THREE.Mesh(ART.spread(new RoundedBoxGeometry(w, h, d, rr < 0.006 ? 1 : 3, rr), mat, x, y, z), mat);
  m.position.set(x, y, z); g.add(m); return m;
}
export function bx(g, w, h, d, mat, x, y, z) {
  const m = new THREE.Mesh(ART.spread(new THREE.BoxGeometry(w, h, d), mat, x, y, z), mat); m.position.set(x, y, z); g.add(m); return m;
}
export function cyl(g, r0, r1, h, mat, x, y, z, n = 20) { const m = new THREE.Mesh(new THREE.CylinderGeometry(r0, r1, h, n), mat); m.position.set(x, y, z); g.add(m); return m; }
function tube(g, pts, r, mat, n = 24) { const m = new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts.map(p => new THREE.Vector3(...p))), n, r, 10), mat); g.add(m); return m; }

// ───────── 재질 ─────────
// 갈색 계열을 고르면 나뭇결, 그 밖의 색은 매끈한 도장
export const isWood = c => { const h = {}; new THREE.Color(c).getHSL(h, THREE.SRGBColorSpace); return h.h > 0.03 && h.h < 0.15 && h.s > 0.2 && h.l < 0.8; };
export const wood = (c, r = 0.55, k = 1) => ART.skin('wood', c, r, k);
const furn = (c, r = 0.55) => (isWood(c) ? wood(c, r) : M(c, r));
const cloth = (c, k = 1) => ART.skin('cloth', c, 0.95, k);
const stone = () => ART.skin('stone', '#f4f2ee', 0.22);
const chrome = () => M('#d3d7dc', 0.15, 0.9), steel = (c = '#a7adb5') => M(c, 0.3, 0.85);

// 모델로 그림. 아직 못 받았으면 그동안 같은 크기의 흐린 상자 (다 받으면 interior.js가 다시 그림)
function soon(g, w, h, d, c) {
  const b = rb(g, w, h, d, M(c, 0.9), 0, h / 2, 0, Math.min(w, h, d) * 0.18); b.material.transparent = true; b.material.opacity = 0.35; b.material.depthWrite = false; b.userData.noShadow = true;
}
function put(g, name, w, h, d, c) { const m = ART.model(name, w, h, d, c); if (m) g.add(m); else soon(g, w, h, d, c); return m; }
// 앞판(문·서랍)들: 사이를 띄워 그림자 틈이 생기게. knob(가운데 x, y, 폭, 높이, 열, 줄)
function fronts(g, w, d, h, y0, cols, rows, mat, knob) {
  const gap = 0.004, pw = w / cols, ph = h / rows;
  for (let i = 0; i < cols; i++) for (let k = 0; k < rows; k++) {
    const x = -w / 2 + pw * (i + 0.5), y = y0 + ph * (k + 0.5);
    rb(g, pw - gap, ph - gap, 0.02, mat, x, y, d / 2 - 0.009, 0.003); knob?.(x, y, pw, ph, i, k);
  }
}
const legs4 = (g, x, z, h, r0, r1, mat) => { for (const sx of [-1, 1]) for (const sz of [-1, 1]) cyl(g, r0, r1, h, mat, sx * x, h / 2, sz * z, 16); };
const CLOTHES = ['#2f3b52', '#e9e2d4', '#8a8f96', '#7b6a58', '#a9b8a2', '#c9a68a', '#43464d', '#a8666a', '#dfe5ea', '#6d7f8f'];

// 도기 빚기: 모서리가 둥근 네모 테를 차례로 이어 그릇 모양을 만듦. rings: [안으로 들어간 만큼, 높이, 모서리 반지름, 앞뒤로 밀기]
function loft(g, w, d, rings, mat, x = 0, y = 0, z = 0) {
  const N = 64, pos = [], idx = [];
  rings.forEach(([inset, ry, rad, dz = 0], k) => {
    const a = Math.max(0.002, w / 2 - inset), b = Math.max(0.002, d / 2 - inset), q = Math.min(rad, a - 0.001, b - 0.001);
    for (let i = 0; i < N; i++) {
      const c = Math.floor(i / 16), t = (c + (i % 16) / 15) * Math.PI / 2, sx = c === 0 || c === 3 ? 1 : -1, sz = c < 2 ? 1 : -1;
      pos.push(sx * (a - q) + Math.cos(t) * q, ry, sz * (b - q) + Math.sin(t) * q + dz);
      if (k) { const u = (k - 1) * N + i, v = (k - 1) * N + (i + 1) % N; idx.push(u, u + N, v, v, u + N, v + N); }
    }
  });
  const c = pos.length / 3, last = rings[rings.length - 1]; pos.push(0, last[1], last[3] || 0);
  for (let i = 0; i < N; i++) idx.push(c - N + i, c, c - N + (i + 1) % N);
  const geo = new THREE.BufferGeometry(); geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); geo.setAttribute('uv', new THREE.Float32BufferAttribute(new Float32Array(pos.length / 3 * 2), 2)); geo.setIndex(idx); geo.computeVertexNormals();
  const m = new THREE.Mesh(geo, mat); m.position.set(x, y, z); g.add(m); return m;
}
// 가전 앞면: 똑바른 몸통에 정면 그림을 붙임. inset [좌우, 위아래]: 그림이 몸통 가장자리에서 들어간 비율
function face(g, name, w, h, d, c, inset, z = d / 2 + 0.0008) {
  const m = new THREE.Mesh(new THREE.PlaneGeometry(w * (1 - 2 * inset[0]), h * (1 - 2 * inset[1])), new THREE.MeshStandardMaterial({ map: ART.tex(name), color: c, roughness: 0.35 }));
  m.position.set(0, h / 2, z); g.add(m); return m;
}
// 드럼 문: 앞면 그림의 문 자리에 도드라진 테와 비치는 유리 (가운데 높이 cy·반지름 rx·ry m)
function drum(g, cx, cy, rx, ry, z, ring) {
  const t = new THREE.Mesh(new THREE.TorusGeometry(1, 0.045, 10, 56), ring); t.scale.set(rx, ry, 0.35); t.position.set(cx, cy, z); g.add(t);
  const dome = new THREE.Mesh(new THREE.SphereGeometry(1, 40, 10, 0, Math.PI * 2, 0, 0.5), new THREE.MeshStandardMaterial({ color: '#0c0e11', roughness: 0.03, metalness: 0.2, transparent: true, opacity: 0.22, depthWrite: false }));
  dome.rotation.x = Math.PI / 2; dome.scale.set(rx * 2, 0.2, ry * 2); dome.position.set(cx, cy, z - 0.17); dome.userData.noShadow = true; g.add(dome);
}

// 벽 거울 (가운데 높이 y, 뒷면 z)
function mirror(g, w, h, y, z) {
  rb(g, w + 0.024, h + 0.024, 0.018, steel('#b9bcc0'), 0, y, z + 0.009, 0.008);
  const m = rb(g, w, h, 0.006, M('#eef3f6', 0.05, 0.9), 0, y, z + 0.019, 0.003); m.material.envMapIntensity = 1.5; m.material.emissive.set('#9fb0b8'); m.material.emissiveIntensity = 0.32;
}

// 등나무 바구니: 위가 트인 네 벽과 두툼한 테
function basket(g, w, h, d, x, y) {
  const mat = ART.skin('wicker', '#ffffff', 0.85), t = 0.014;
  for (const s of [-1, 1]) { rb(g, w, h - 0.01, t, mat, x, y + h / 2, s * (d / 2 - t / 2), 0.006); rb(g, t, h - 0.01, d - t, mat, x + s * (w / 2 - t / 2), y + h / 2, 0, 0.006); }
  bx(g, w - t, 0.01, d - t, mat, x, y + 0.012, 0);
  for (const s of [-1, 1]) { rb(g, w + 0.008, 0.02, 0.022, mat, x, y + h - 0.01, s * (d / 2 - t / 2), 0.01); rb(g, 0.022, 0.02, d, mat, x + s * (w / 2 - t / 2), y + h - 0.01, 0, 0.01); }
}

export const B = {
  bed(g, w, d, h, c) { put(g, 'bed', w, h, d, c); },
  sofa(g, w, d, h, c) { put(g, 'sofa', w, h, d, c); },
  chair(g, w, d, h, c) { put(g, 'chair', w, h, d, c); },
  plant(g, w, d, h, c) { put(g, 'plant', w, h, d, c); },
  lamp(g, w, d, h, c) {
    // 둥근 받침 + 가는 기둥 + 천 갓 (빛이 비쳐 갓이 환함)
    const met = M('#25272b', 0.35, 0.7), r = Math.min(w, d) / 2, sh = Math.min(0.3, h * 0.22), y = h - sh, br = Math.min(0.14, r * 0.75);
    const lathe = (pts, mat, y0) => { const m = new THREE.Mesh(new THREE.LatheGeometry(pts.map(p => new THREE.Vector2(...p)), 48), mat); m.position.y = y0; g.add(m); return m; };
    lathe([[0, 0], [br, 0], [br, 0.012], [br - 0.006, 0.02], [0.02, 0.026], [0.012, 0.05], [0.009, 0.06]], met, 0); cyl(g, 0.009, 0.009, h - 0.09, met, 0, h / 2, 0, 14);
    const cl = cloth(c, 0.7); cl.side = THREE.DoubleSide; cl.emissive.set(c).lerp(new THREE.Color('#ffd9a0'), 0.5); cl.emissiveIntensity = 0.42; cl.emissiveMap = cl.map;
    const shade1 = lathe([[r, 0], [r * 0.86, sh]], cl, y), uv = shade1.geometry.attributes.uv; for (let i = 0; i < uv.count; i++) uv.setXY(i, uv.getX(i) * 6, uv.getY(i) * 1.4); shade1.userData.noShadow = true;
    for (const [rr, yy] of [[r, y], [r * 0.86, h]]) { const t = new THREE.Mesh(new THREE.TorusGeometry(rr, 0.003, 8, 56), M(shade(c, -0.15), 0.8)); t.rotation.x = Math.PI / 2; t.position.y = yy; t.userData.noShadow = true; g.add(t); }
    for (const a of [0, 1, 2]) { const s = cyl(g, 0.002, 0.002, r * 0.86, met, Math.cos(a * 2.094) * r * 0.43, h - 0.03, Math.sin(a * 2.094) * r * 0.43, 6); s.rotation.set(0, -a * 2.094, Math.PI / 2); }
    const bulb = new THREE.Mesh(new THREE.SphereGeometry(0.035, 20, 14), new THREE.MeshStandardMaterial({ color: '#fff3dc', emissive: '#ffd9a0', emissiveIntensity: 1.6 })); bulb.position.y = y + sh * 0.5; bulb.userData.noShadow = true; g.add(bulb);
    const l = new THREE.PointLight('#ffc07a', 3.2, 5, 1.6); l.position.y = h * 0.86; g.add(l);
  },
  table(g, w, d, h, c) {
    const top = furn(c, 0.5), leg = furn(c, 0.6), t = Math.min(0.032, h * 0.1), ix = w / 2 - 0.07, iz = d / 2 - 0.07, ay = h - t - 0.026;
    rb(g, w, t, d, top, 0, h - t / 2, 0, 0.012);
    for (const s of [-1, 1]) { rb(g, w - 0.16, 0.05, 0.02, leg, 0, ay, s * iz, 0.004); rb(g, 0.02, 0.05, d - 0.16, leg, s * ix, ay, 0, 0.004); }
    legs4(g, ix, iz, h - t, 0.026, 0.016, leg);
  },
  // 책상: 탁자 + 오른쪽 서랍
  desk(g, w, d, h, c) {
    B.table(g, w, d, h, c); const dw = Math.min(0.42, w * 0.33), dx = w / 2 - 0.1 - dw / 2, t = Math.min(0.032, h * 0.1);
    rb(g, dw, 0.12, d - 0.1, furn(c, 0.5), dx, h - t - 0.062, 0, 0.006); rb(g, 0.1, 0.012, 0.018, steel(), dx, h - t - 0.05, d / 2 - 0.046, 0.005);
  },
  coffee(g, w, d, h, c) { B.table(g, w, d, h, c); },
  wardrobe(g, w, d, h, c) {
    const n = w > 1.5 ? 4 : w > 0.75 ? 2 : 1, body = furn(c, 0.6), bar = steel('#8d8578'), hl = Math.min(0.42, h * 0.3);
    rb(g, w, h - 0.06, d - 0.022, furn(shade(c, -0.05), 0.65), 0, 0.06 + (h - 0.06) / 2, -0.011, 0.004);
    bx(g, w - 0.04, 0.06, d - 0.08, M('#4a443d', 0.8), 0, 0.03, -0.02);
    fronts(g, w - 0.006, d, h - 0.07, 0.063, n, 1, body, (x, y, pw, ph, i) => rb(g, 0.014, hl, 0.022, bar, x + (n === 1 || i % 2 === 0 ? 1 : -1) * (pw / 2 - 0.035), h * 0.52, d / 2 + 0.012, 0.005));
  },
  shoecab(g, w, d, h, c) { B.wardrobe(g, w, d, h, c); },
  // 서랍장: Blender로 빚은 앞판·손잡이·다리를 치수대로 조립 (넓으면 두 줄, 높으면 칸이 늘고 아래 서랍일수록 깊음)
  dresser(g, w, d, h, c) {
    const P = ART.parts('dresser'); if (!P) return soon(g, w, h, d, c);
    const lg = Math.min(0.13, h * 0.16), t = Math.min(0.022, w * 0.1, h * 0.08), tt = Math.min(0.026, h * 0.1), o = Math.min(0.008, w * 0.02), D = Math.max(d - 0.022, d * 0.6), z0 = -0.004, body = furn(c, 0.55), y0 = lg, y1 = h - tt, cols = w > 0.9 ? 2 : 1, n = Math.max(1, Math.round((h - lg) / 0.22));
    rb(g, w, tt, d - 0.016, body, 0, h - tt / 2, -0.003, 0.008);
    for (const s of [-1, 1]) rb(g, t, y1 - y0, D, body, s * (w / 2 - o - t / 2), (y0 + y1) / 2, z0, 0.003);
    const iw = w - 2 * o - 2 * t, zf = z0 + D / 2 - 0.002;   // zf: 앞판의 앞면
    rb(g, iw, t, D - 0.004, body, 0, y0 + t / 2, z0, 0.003); bx(g, iw, y1 - y0 - t, 0.012, body, 0, (y0 + t + y1) / 2, z0 - D / 2 + 0.01);
    bx(g, iw, y1 - y0 - t, Math.max(D - 0.05, D * 0.4), M('#2f2a24', 0.95), 0, (y0 + t + y1) / 2, z0);
    if (cols === 2) rb(g, t, y1 - y0 - t, D - 0.006, body, 0, (y0 + t + y1) / 2, z0, 0.003);
    const face = furn(c, 0.5), knobs = M('#b98f4f', 0.3, 1), all = y1 - y0 - t, gap = Math.min(0.005, all / n * 0.1), cw = (iw - (cols - 1) * t) / cols, fw = cw - Math.min(0.006, cw * 0.1), sum = n + 0.12 * n * (n - 1) / 2; face.vertexColors = true; face.userData.shade = true;
    for (let k = 0, y = y1; k < n; k++) {
      const fh = all * (1 + 0.12 * k) / sum, cy = y - fh / 2; y -= fh;
      for (let i = 0; i < cols; i++) {
        const x = (i - (cols - 1) / 2) * (cw + t), m = new THREE.Mesh(ART.spread(ART.fit(P.front, fw, fh - gap, 0.07), face, x, cy, zf), face); m.position.set(x, cy, zf); g.add(m);
        for (const s of fw > 0.5 ? [-1, 1] : [0]) { const b = new THREE.Mesh(P.knob, knobs); b.position.set(x + s * fw * 0.27, cy, zf - 0.0075); g.add(b); }
      }
    }
    const leg = wood('#c1915f', 0.5), k = lg / 0.13;
    for (const s of [-1, 1]) rb(g, w - 0.1, 0.028, 0.03, leg, 0, y0 - 0.012, z0 + s * (D / 2 - 0.05), 0.004);
    for (const sx of [-1, 1]) for (const sz of [-1, 1]) for (const [q, mat] of [[P.leg, leg], [P.foot, knobs]]) { const m = new THREE.Mesh(q, mat); m.scale.set(sx, k, sz); m.position.set(sx * Math.max(w / 2 - 0.075, w * 0.3), lg, z0 + sz * Math.max(D / 2 - 0.06, D * 0.3)); g.add(m); }
  },
  tvstand(g, w, d, h, c) {
    const lg = Math.min(0.12, h * 0.28), n = w > 1.2 ? 4 : 2, body = furn(c, 0.5), bh = h - lg, slot = steel('#4a4238');
    rb(g, w, bh, d - 0.02, body, 0, lg + bh / 2, -0.01, 0.008);
    fronts(g, w - 0.04, d, bh - 0.04, lg + 0.02, n, 1, body, (x, y, pw) => rb(g, Math.min(0.12, pw * 0.4), 0.01, 0.012, slot, x, y + bh / 2 - 0.055, d / 2 + 0.006, 0.004));
    legs4(g, w / 2 - 0.1, d / 2 - 0.07, lg, 0.02, 0.012, furn(shade(c, -0.08), 0.6));
  },
  shelf(g, w, d, h, c, id) {
    const t = 0.022, mat = furn(c, 0.55), R = rng(id * 97 + 13), n = Math.max(2, Math.round(h / 0.36)), iw = w - 2 * t, step = (h - t) / n;
    for (const s of [-1, 1]) rb(g, t, h, d, mat, s * (w / 2 - t / 2), h / 2, 0, 0.004);
    bx(g, iw, h, 0.008, furn(shade(c, -0.08), 0.8), 0, h / 2, -d / 2 + 0.004);
    for (let i = 0; i <= n; i++) rb(g, iw, t, d - 0.004, mat, 0, t / 2 + i * step, 0, 0.003);
    if (!ART.bookList()) return;
    const spine = new THREE.MeshStandardMaterial({ map: ART.tex('books'), roughness: 0.8 }), paper = M('#ece4d2', 0.8);
    for (let i = 0; i < n; i++) {
      const gap = step - t, y0 = t + i * step; let x = -iw / 2 + 0.012, k = Math.floor(R() * 40);
      while (x < iw / 2 - 0.05) {
        if (R() < 0.05) {   // 책 사이 빈자리에 작은 화병·상자
          const s = 0.055 + R() * 0.03, pot = R() < 0.5, hue = Math.floor(R() * 3); if (x + s * 2.6 > iw / 2) break;
          if (pot) cyl(g, s * 0.55, s * 0.8, gap * 0.45, M(['#e9e2d6', '#c98f6b', '#8fa39a'][hue], 0.6), x + s * 1.3, y0 + gap * 0.225, 0.01, 24);
          else rb(g, s * 2.1, gap * 0.4, d * 0.6, cloth(['#d9cdb8', '#a7a294', '#b8b2a6'][hue]), x + s * 1.3, y0 + gap * 0.2, 0.01, 0.01);
          x += s * 2.6; continue;
        }
        const bh = gap * (0.66 + R() * 0.24), bd = Math.min(d * 0.72, 0.2), b = ART.book(k++, bh); if (x + b.w > iw / 2) break;
        const z = d / 2 - bd / 2 - 0.035 - R() * 0.012, cx = x + b.w / 2, cy = y0 + bh / 2;
        bx(g, b.w, bh, bd, M(b.tone, 0.8), cx, cy, z); bx(g, b.w - 0.004, 0.002, bd - 0.006, paper, cx, y0 + bh, z);
        const f = new THREE.PlaneGeometry(b.w, bh), uv = f.attributes.uv, [u0, v0, u1, v1] = b.uv;
        for (let q = 0; q < 4; q++) uv.setXY(q, u0 + uv.getX(q) * (u1 - u0), v0 + uv.getY(q) * (v1 - v0));
        const m = new THREE.Mesh(f, spine); m.position.set(cx, cy, z + bd / 2 + 0.0008); g.add(m); x += b.w + 0.0015;
      }
    }
  },
  // 시스템 선반: 기둥 + 선반, 칸 종류(it.mode)에 따라 선반 / 옷봉(옷) / 위 선반+옷봉+아래 선반
  syshelf(g, w, d, h, c, id, it) {
    const mode = it?.mode || 'shelf', R = rng(id * 131 + 7), t = 0.02, iw = w - 0.03, post = M('#3a3d42', 0.4, 0.6), board = furn(c, 0.6);
    for (const sx of [-1, 1]) for (const sz of [-1, 1]) rb(g, 0.022, h, 0.022, post, sx * (w / 2 - 0.011), h / 2, sz * (d / 2 - 0.011), 0.003);
    const shelfAt = y => rb(g, iw, t, d - 0.01, board, 0, y, 0, 0.004);
    const add = (name, ww, hh, dd, col, x, y, turn = 0) => { const m = ART.model(name, ww, hh, dd, new THREE.Color(col)); if (m) { m.position.set(x, y, 0); m.rotation.y = turn; g.add(m); } };
    const goods = (y0, gap) => {   // 선반 위: 개어 둔 옷 · 바구니 · 천 상자
      let x = -iw / 2 + 0.03; const dd = Math.min(d * 0.82, 0.34);
      while (x < iw / 2 - 0.2) {
        const kind = R(), bw = Math.min(kind < 0.45 ? 0.27 + R() * 0.05 : 0.3 + R() * 0.08, iw / 2 - x - 0.02);
        if (kind < 0.45) add('fold', bw, Math.min(gap * 0.7, 0.13 + R() * 0.12), dd, CLOTHES[Math.floor(R() * CLOTHES.length)], x + bw / 2, y0);
        else if (kind < 0.75) basket(g, bw, Math.min(gap * 0.75, 0.22), dd, x + bw / 2, y0);
        else { const bh = Math.min(gap * 0.75, 0.2 + R() * 0.06); rb(g, bw, bh, dd, cloth(['#cfc5b4', '#a9aaa8', '#8b9aa3'][Math.floor(R() * 3)]), x + bw / 2, y0 + bh / 2, 0, 0.012); rb(g, 0.07, 0.035, 0.004, M('#f4efe5', 0.8), x + bw / 2, y0 + bh * 0.62, dd / 2 + 0.002, 0.003); }
        x += bw + 0.03 + R() * 0.05;
      }
    };
    const clothes = (y, len) => {   // 옷봉과 걸린 옷 (옷은 봉과 직각으로)
      cyl(g, 0.012, 0.012, iw, steel(), 0, y, 0, 14).rotation.z = Math.PI / 2;
      let x = -iw / 2 + 0.07;
      while (x < iw / 2 - 0.06) {
        if (R() < 0.1) { x += 0.07; continue; }
        const long = len > 0.95 && R() < 0.4, name = long ? 'coat' : 'shirt', l = Math.min(len, long ? 1.08 : 0.76 + R() * 0.06);
        add(name, Math.min(d * 0.98, 0.5), l, 0.085, CLOTHES[Math.floor(R() * CLOTHES.length)], x, y + 0.035 - l, Math.PI / 2 + (R() - 0.5) * 0.12);
        x += 0.075 + R() * 0.03;
      }
    };
    if (mode === 'rod') {
      shelfAt(h - t / 2); shelfAt(0.08); clothes(h - 0.1, Math.min(1.1, h - 0.3)); if (h > 1.8) goods(0.08 + t / 2, 0.3);
    } else if (mode === 'mix') {
      const mid = Math.max(0.5, h * 0.42);
      shelfAt(h - t / 2); shelfAt(mid); shelfAt(0.08);
      clothes(h - 0.1, Math.min(0.9, h - 0.1 - mid - 0.06)); goods(0.08 + t / 2, mid - 0.08 - t);
    } else {
      const n = Math.max(2, Math.round(h / 0.42)), step = (h - 0.08 - t / 2) / n;
      for (let i = 0; i <= n; i++) shelfAt(0.08 + i * step);
      for (let i = 0; i < n; i++) goods(0.08 + i * step + t / 2, step - t);
    }
  },
  // 주방 아래장 몸통 (걸레받이·문짝·손잡이). hole [x0, x1, z0, z1]: 상판에 뚫을 개수대 자리, top false면 상판은 따로
  kbase(g, w, d, h, c, top = true, hole = null) {
    const kick = Math.min(0.1, h * 0.15), tt = top ? 0.03 : 0, n = Math.max(1, Math.round(w / 0.45)), bh = h - kick - tt, side = M(shade(c, -0.06), 0.6), bar = steel('#8d8f93');
    bx(g, w - 0.01, kick, d - 0.1, M('#4a4743', 0.8), 0, kick / 2, -0.04);
    if (hole) {   // 속이 빈 몸통 (개수대가 들어감)
      for (const s of [-1, 1]) bx(g, 0.02, bh, d - 0.045, side, s * (w / 2 - 0.012), kick + bh / 2, -0.022);
      bx(g, w - 0.004, bh, 0.01, side, 0, kick + bh / 2, -d / 2 + 0.006);
    } else rb(g, w - 0.004, bh, d - 0.045, side, 0, kick + bh / 2, -0.022, 0.003);
    fronts(g, w - 0.004, d - 0.025, bh, kick, n, 1, furn(c, 0.42), (x, y, pw) => rb(g, Math.min(0.2, pw - 0.1), 0.01, 0.018, bar, x, h - tt - 0.05, d / 2 - 0.008, 0.004));
    if (!top) return;
    const slab = stone(), y = h - tt / 2;
    if (!hole) { rb(g, w, tt, d, slab, 0, y, 0, 0.004); return; }
    const [x0, x1, z0, z1] = hole;
    bx(g, x0 + w / 2, tt, d, slab, (x0 - w / 2) / 2, y, 0); bx(g, w / 2 - x1, tt, d, slab, (x1 + w / 2) / 2, y, 0);
    bx(g, x1 - x0, tt, z0 + d / 2, slab, (x0 + x1) / 2, y, (z0 - d / 2) / 2); bx(g, x1 - x0, tt, d / 2 - z1, slab, (x0 + x1) / 2, y, (z1 + d / 2) / 2);
  },
  sink(g, w, d, h, c) {
    const sw = Math.min(0.75, w * 0.42), sx = -w / 2 + Math.max(0.08, w * 0.08) + sw / 2, bz = d * 0.29, z = 0.03, deep = Math.min(0.18, h * 0.3);   // 개수대는 왼쪽, 쿡탑은 오른쪽
    B.kbase(g, w, d, h, c, true, [sx - sw / 2, sx + sw / 2, z - bz, z + bz]);
    const st = M('#c3c8ce', 0.3, 0.8), y = h - 0.004 - deep / 2;
    for (const s of [-1, 1]) { bx(g, 0.008, deep, bz * 2, st, sx + s * (sw / 2 - 0.004), y, z); bx(g, sw, deep, 0.008, st, sx, y, z + s * (bz - 0.004)); }
    bx(g, sw, 0.008, bz * 2, st, sx, h - deep, z); cyl(g, 0.045, 0.045, 0.006, M('#7f868d', 0.3, 0.8), sx, h - deep + 0.007, z);
    const ch = chrome(), fz = -d / 2 + 0.055;   // 거위목 수전
    cyl(g, 0.024, 0.026, 0.05, ch, sx, h + 0.025, fz); tube(g, [[sx, h, fz], [sx, h + 0.24, fz], [sx, h + 0.32, fz + 0.06], [sx, h + 0.32, fz + 0.13], [sx, h + 0.24, fz + 0.18]], 0.012, ch);
    rb(g, 0.012, 0.012, 0.07, ch, sx + 0.035, h + 0.05, fz + 0.02, 0.004);
    const cw = Math.min(0.6, w - sw - 0.25);
    if (cw > 0.35) {   // 인덕션
      const cx = w / 2 - Math.max(0.08, w * 0.06) - cw / 2, k = cw / 0.6, line = M('#8b8f94', 0.5);
      rb(g, cw, 0.008, Math.min(d * 0.85, 0.52), M('#141517', 0.08, 0.1), cx, h + 0.004, 0.01, 0.003);
      for (const [ox, oz, r] of [[-0.14, -0.1, 0.1], [0.15, -0.11, 0.07], [-0.14, 0.12, 0.07], [0.15, 0.1, 0.1]]) { const ring = new THREE.Mesh(new THREE.RingGeometry(r * k - 0.003, r * k, 40), line); ring.rotation.x = -Math.PI / 2; ring.position.set(cx + ox * k, h + 0.0088, oz * (d / 0.6)); g.add(ring); }
    }
  },
  kcab(g, w, d, h, c, id, it) {
    const mode = it?.mode || 'low'; if (mode === 'low') { B.kbase(g, w, d, h, c); return; }
    const n = Math.max(1, Math.round(w / 0.45)), bar = steel('#8d8f93'), hl = Math.min(0.16, h * 0.2);
    rb(g, w - 0.004, h, d - 0.02, M(shade(c, -0.06), 0.6), 0, h / 2, -0.01, 0.003);
    fronts(g, w - 0.004, d, h, 0, n, mode === 'tall' ? 2 : 1, furn(c, 0.42), (x, y, pw, ph, i, k) => rb(g, 0.01, hl, 0.018, bar, x + pw * 0.36, mode === 'upper' ? hl * 0.75 : y + (k ? -1 : 1) * ph * 0.3, d / 2 + 0.01, 0.004));
  },
  island(g, w, d, h, c) {
    const over = Math.min(0.3, d * 0.35), bd = d - over, sub = new THREE.Group(); g.add(sub);   // 뒤쪽(-z)은 수납장, 앞쪽(+z)은 상판만 튀어나와 의자 자리
    B.kbase(sub, w - 0.02, bd, h - 0.04, c, false); sub.rotation.y = Math.PI; sub.position.z = -d / 2 + bd / 2;
    rb(g, w, 0.04, d, stone(), 0, h - 0.02, 0, 0.005);
  },
  wc(g, w, d, h, c) {   // 밑동 둘레는 받침으로 깔끔하게
    if (put(g, 'wc', w, h, d, c)) loft(g, w * 0.76, d * 0.86, [[0.004, 0, w * 0.3], [0, 0.006, w * 0.3], [0, 0.022, w * 0.3], [0.006, 0.03, w * 0.3], [0.012, 0.034, w * 0.3], [0.014, 0.078, w * 0.3], [0.022, 0.088, w * 0.28], [0.06, 0.09, w * 0.24]], M(c, 0.15), 0, 0, -d * 0.06);
  },
  // 세면대: 하부장 위에 파인 도기 세면대, 거위목 수전, 벽(-z)에 거울
  basin(g, w, d, h, c) {
    const top = Math.min(0.12, h * 0.2), n = w > 0.5 ? 2 : 1, kick = Math.min(0.08, h * 0.12), ch = chrome(), bar = steel('#8d8f93'), y0 = h - top, bh = y0 - kick, rim = Math.min(0.035, w * 0.08), dz = 0.03;
    bx(g, w - 0.03, kick, d - 0.09, M('#4a4743', 0.8), 0, kick / 2, -0.03); rb(g, w - 0.02, bh, d - 0.045, furn(shade(c, -0.05), 0.6), 0, kick + bh / 2, -0.018, 0.003);
    fronts(g, w - 0.02, d - 0.02, bh, kick, n, 1, furn(c, 0.45), (x, y, pw, ph, i) => rb(g, 0.01, 0.13, 0.016, bar, x + (n === 1 || i === 0 ? 1 : -1) * (pw / 2 - 0.03), y0 - 0.12, d / 2 - 0.002, 0.004));
    loft(g, w, d, [[0.012, 0, 0.012], [0.002, 0.008, 0.016], [0, top - 0.012, 0.018], [0.004, top - 0.003, 0.016], [0.012, top, 0.014], [rim, top, 0.07, dz], [rim + 0.008, top - 0.006, 0.07, dz], [rim + 0.03, top * 0.35, 0.09, dz], [rim + 0.07, top * 0.14, 0.09, dz], [Math.min(w, d) * 0.4, top * 0.1, 0.05, dz]], M('#fdfdfb', 0.12), 0, y0);
    cyl(g, 0.02, 0.02, 0.004, ch, 0, y0 + top * 0.1 + 0.004, dz, 20);
    const z = -d / 2 + 0.045; cyl(g, 0.022, 0.024, 0.03, ch, 0, h + 0.012, z); tube(g, [[0, h, z], [0, h + 0.13, z], [0, h + 0.17, z + 0.045], [0, h + 0.145, z + 0.1]], 0.011, ch); rb(g, 0.05, 0.01, 0.012, ch, 0.03, h + 0.055, z, 0.004);
    mirror(g, Math.max(0.3, w - 0.06), 0.62, h + 0.62, -d / 2);
  },
  // 샤워부스: 낮은 받침, 유리 칸막이(벽 쪽 빼고), 뒤 벽에 샤워기
  shower(g, w, d, h, c, id, it) {
    const mode = it?.mode || 'glass3', ch = chrome(), th = 0.05, gh = h - th, gy = th + gh / 2, top = Math.min(h - 0.06, 2.0);
    const glass = new THREE.MeshStandardMaterial({ color: '#dff0f5', transparent: true, opacity: 0.16, roughness: 0.04, metalness: 0.1, depthWrite: false });
    rb(g, w, th, d, ART.skin('stone', c, 0.35), 0, th / 2, 0, 0.012); cyl(g, 0.045, 0.045, 0.004, ch, 0, th + 0.002, 0, 24);
    const pane = (x, z, ww, dd) => { bx(g, ww, gh, dd, glass, x, gy, z).userData.noShadow = true; bx(g, Math.max(ww, 0.022), 0.022, Math.max(dd, 0.022), ch, x, h - 0.011, z); bx(g, Math.max(ww, 0.016), 0.014, Math.max(dd, 0.016), ch, x, th + 0.007, z); };
    pane(0, d / 2 - 0.004, w, 0.008);
    if (mode !== 'left') pane(-w / 2 + 0.004, 0, 0.008, d);
    if (mode !== 'right') pane(w / 2 - 0.004, 0, 0.008, d);
    bx(g, 0.006, gh, 0.012, ch, 0, gy, d / 2 - 0.004);                                            // 문 이음
    tube(g, [[0.06, 0.92, d / 2], [0.06, 0.93, d / 2 + 0.035], [0.06, 1.17, d / 2 + 0.035], [0.06, 1.18, d / 2]], 0.007, ch, 20);   // 손잡이
    const z = -d / 2 + 0.035;
    cyl(g, 0.011, 0.011, top - 0.95, ch, 0, (top + 0.95) / 2, z, 14); tube(g, [[0, top, z], [0, top + 0.03, z + 0.05], [0, top + 0.03, z + 0.2], [0, top, z + 0.24]], 0.01, ch);
    cyl(g, 0.02, 0.115, 0.02, ch, 0, top - 0.012, z + 0.24, 32);                                  // 해바라기 샤워기
    rb(g, 0.28, 0.035, 0.04, ch, 0, 1.0, z + 0.005, 0.012); for (const s of [-1, 1]) cyl(g, 0.024, 0.024, 0.045, ch, s * 0.15, 1.0, z + 0.005, 20).rotation.z = Math.PI / 2;
    cyl(g, 0.018, 0.022, 0.1, ch, 0.03, 1.5, z + 0.06, 18).rotation.x = -0.7; tube(g, [[0.03, 1.45, z + 0.04], [0.09, 1.2, z + 0.05], [0.08, 0.8, z + 0.05], [0.02, 0.85, z + 0.03], [0, 0.98, z + 0.02]], 0.006, ch, 32);
  },
  // 욕조: 두툼한 테와 둥글게 파인 속, 벽(-z) 쪽 한 끝에 수전
  tub(g, w, d, h, c) {
    const rim = Math.min(0.075, d * 0.11), lo = Math.min(0.12, h * 0.25), ch = chrome(), x = w / 2 - Math.min(0.3, w * 0.2), z = -d / 2 + rim * 0.55;
    loft(g, w, d, [[0.02, 0, 0.03], [0.02, h - 0.07, 0.03], [0.004, h - 0.055, 0.04], [0, h - 0.04, 0.04], [0, h - 0.012, 0.04], [0.004, h - 0.003, 0.04], [0.014, h, 0.04], [rim, h, 0.12], [rim + 0.012, h - 0.008, 0.12], [rim + 0.03, h * 0.6, 0.13], [rim + 0.055, lo + 0.05, 0.14], [rim + 0.1, lo + 0.008, 0.13], [d * 0.36, lo, 0.08]], M(c, 0.12));
    cyl(g, 0.03, 0.03, 0.004, ch, w / 2 - rim - 0.28, lo + 0.004, 0, 24);
    cyl(g, 0.02, 0.024, 0.04, ch, x, h + 0.02, z); tube(g, [[x, h, z], [x, h + 0.12, z], [x, h + 0.16, z + 0.05], [x, h + 0.13, z + 0.12]], 0.013, ch); rb(g, 0.012, 0.05, 0.012, ch, x + 0.04, h + 0.045, z, 0.004);
  },
  tv(g, w, d, h, c) {
    const sd = Math.min(d, 0.035), foot = Math.min(0.07, h * 0.1), met = M('#2c3036', 0.35, 0.7), sh = h - foot;
    for (const s of [-1, 1]) for (const k of [-1, 1]) { const f = rb(g, 0.022, foot + 0.02, 0.016, met, s * w * 0.34, foot / 2, k * Math.min(d, 0.22) * 0.25, 0.005); f.rotation.x = k * -0.75; }
    rb(g, w, sh, sd, M(c, 0.35, 0.3), 0, foot + sh / 2, 0, 0.006); rb(g, w * 0.6, sh * 0.45, 0.03, M(shade(c, -0.03), 0.6), 0, foot + sh * 0.35, -sd / 2 - 0.01, 0.01);
    const scr = new THREE.Mesh(new THREE.PlaneGeometry(w - 0.014, sh - 0.02), new THREE.MeshStandardMaterial({ color: '#05070a', roughness: 0.1, metalness: 0.3, emissive: '#ffffff', emissiveMap: ART.tex('tv', true, '#26364a'), emissiveIntensity: 0.85 }));
    scr.position.set(0, foot + sh / 2 + 0.003, sd / 2 + 0.0012); g.add(scr);
  },
  washer(g, w, d, h, c) {
    rb(g, w, h - 0.015, d - 0.02, M(c, 0.35), 0, 0.015 + (h - 0.015) / 2, -0.01, 0.014); bx(g, w - 0.06, 0.02, d - 0.1, M('#33373c', 0.7), 0, 0.01, -0.01);
    face(g, 'f_washer', w, h, d, c, [0.03, 0.022], d / 2 - 0.0195); drum(g, 0, h * 0.525, w * 0.408, h * 0.292, d / 2 - 0.018, chrome());
  },
  dryer(g, w, d, h, c) {
    rb(g, w, h - 0.015, d - 0.02, M(c, 0.35), 0, 0.015 + (h - 0.015) / 2, -0.01, 0.014); bx(g, w - 0.06, 0.02, d - 0.1, M('#33373c', 0.7), 0, 0.01, -0.01);
    face(g, 'f_dryer', w, h, d, c, [0.03, 0.025], d / 2 - 0.0195); drum(g, w * 0.02, h * 0.53, w * 0.36, h * 0.276, d / 2 - 0.018, M(c, 0.3));
  },
  // 벽걸이 에어컨: 옆모습(둥근 앞면)을 가로로 뽑아낸 몸통, 아래 바람 날개와 틈
  acwall(g, w, d, h, c) {
    const s = new THREE.Shape(), b = -d / 2 + 0.006, f = d / 2 - 0.006; s.moveTo(b, h * 0.06); s.lineTo(d * 0.12, 0.006); s.quadraticCurveTo(d * 0.36, h * 0.03, d * 0.42, h * 0.16);
    s.bezierCurveTo(f, h * 0.34, f, h * 0.7, d * 0.42, h * 0.9); s.quadraticCurveTo(d * 0.38, h - 0.006, d * 0.26, h - 0.006); s.lineTo(b, h - 0.006); s.closePath();
    const geo = new THREE.ExtrudeGeometry(s, { depth: w - 0.02, bevelThickness: 0.01, bevelSize: 0.006, bevelSegments: 3, curveSegments: 14 }), m = new THREE.Mesh(geo, M(c, 0.3)); m.rotation.y = -Math.PI / 2; m.position.x = w / 2 - 0.01; g.add(m);
    const flap = (ww, hh, dd, mat, y, z, a) => { const q = rb(g, ww, hh, dd, mat, 0, y, z, 0.004); q.rotation.x = a; };
    flap(w - 0.1, 0.012, d * 0.34, M('#23272c', 0.7), h * 0.075, d * 0.31, -0.62); flap(w - 0.12, 0.007, d * 0.27, M(c, 0.35), h * 0.055, d * 0.33, -0.62);
    bx(g, w - 0.012, 0.0025, 0.004, M(shade(c, -0.25), 0.7), 0, h * 0.27, d * 0.462); rb(g, 0.045, 0.012, 0.003, M('#2f8fd6', 0.3), w / 2 - 0.11, h * 0.5, d / 2 - 0.0105, 0.001);
  },
  acstand(g, w, d, h, c) {
    const r = Math.min(0.045, w * 0.1); rb(g, w - 0.02, 0.03, d - 0.02, M(shade(c, -0.15), 0.5), 0, 0.015, 0, 0.01);
    rb(g, w, h - 0.02, d, M(c, 0.35), 0, 0.02 + (h - 0.02) / 2, 0, r); face(g, 'f_acstand', w, h, d, c, [0.1, 0.024]);
  },
  vanity(g, w, d, h, c) { put(g, 'vanity', w, h, d, c); },
  // 커튼: 위 봉 + 물결 주름
  curtain(g, w, d, h, c) {
    const rod = steel('#8d8f93'), ch = h - 0.05, n = Math.max(3, Math.round(w / 0.13)), amp = Math.min(0.045, d * 0.32);
    cyl(g, 0.012, 0.012, w + 0.08, rod, 0, h - 0.02, 0, 12).rotation.z = Math.PI / 2;
    for (const s of [-1, 1]) { const b = new THREE.Mesh(new THREE.SphereGeometry(0.022, 16, 12), rod); b.position.set(s * (w / 2 + 0.05), h - 0.02, 0); g.add(b); }
    const geo = new THREE.PlaneGeometry(w, ch, n * 10, 12), P = geo.attributes.position, uv = geo.attributes.uv, s = ART.tileOf('cloth');
    for (let i = 0; i < P.count; i++) {
      const x = P.getX(i), t = 0.5 - P.getY(i) / ch;
      P.setZ(i, Math.sin((x / w + 0.5) * n * Math.PI * 2) * amp * (0.75 + t * 0.35) + Math.sin(x * 9 + t * 2) * 0.006 * t); uv.setXY(i, x * 1.4 / s, P.getY(i) / s);
    }
    geo.computeVertexNormals(); const m = cloth(c, 0.8); m.side = THREE.DoubleSide;
    const q = new THREE.Mesh(geo, m); q.position.y = ch / 2; g.add(q);
  },
  // 아기 침대: 네 기둥 + 둘레 살 + 매트·이불·베개
  babybed(g, w, d, h, c) {
    const mat = isWood(c) ? wood(c, 0.6) : wood(c, 0.6, 0.6), post = 0.04, mh = h * 0.35, sp = 0.075, bar = (x, z, L) => cyl(g, 0.008, 0.008, L, mat, x, mh + L / 2, z, 10);
    for (const sx of [-1, 1]) for (const sz of [-1, 1]) rb(g, post, h, post, mat, sx * (w / 2 - post / 2), h / 2, sz * (d / 2 - post / 2), 0.012);
    bx(g, w - 0.06, 0.03, d - 0.06, mat, 0, mh - 0.015, 0);
    rb(g, w - 0.07, 0.1, d - 0.07, cloth('#fbfaf7', 0.5), 0, mh + 0.05, 0, 0.03); rb(g, 0.24, 0.05, Math.min(0.34, d * 0.55), cloth('#ffffff', 0.5), -w / 2 + 0.22, mh + 0.115, 0, 0.024);
    rb(g, (w - 0.08) * 0.52, 0.035, d - 0.075, cloth('#cfd9d3', 1), w * 0.2, mh + 0.112, 0, 0.016);
    for (const s of [-1, 1]) {
      for (const y of [mh, h - 0.03]) { rb(g, w - post, 0.03, 0.025, mat, 0, y, s * (d / 2 - post / 2), 0.006); rb(g, 0.025, 0.03, d - post, mat, s * (w / 2 - post / 2), y, 0, 0.006); }
      const nx = Math.max(1, Math.floor((w - 2 * post) / sp)), nz = Math.max(1, Math.floor((d - 2 * post) / sp));
      for (let i = 1; i < nx; i++) bar(-w / 2 + post + i * (w - 2 * post) / nx, s * (d / 2 - post / 2), h - mh - 0.03);
      for (let i = 1; i < nz; i++) bar(s * (w / 2 - post / 2), -d / 2 + post + i * (d - 2 * post) / nz, h - mh - 0.03);
    }
  },
  // 냉장고: 넓으면 위아래 네 짝, 좁으면 위아래 두 짝. 문 사이 틈과 안으로 파인 손잡이
  fridge(g, w, d, h, c) {
    const body = M(shade(c, -0.12), 0.45, 0.4), door = M(c, 0.34, 0.45), dark = M('#24272b', 0.6), n = w > 0.7 ? 2 : 1, y1 = h * 0.42, gap = 0.006, dt = 0.05, z = d / 2 - dt / 2;
    rb(g, w - 0.008, h - 0.03, d - dt - 0.008, body, 0, 0.03 + (h - 0.03) / 2, -dt / 2 - 0.004, 0.008); bx(g, w - 0.05, 0.03, d - 0.12, dark, 0, 0.015, -0.03);
    bx(g, w - 0.03, h - 0.06, 0.012, dark, 0, 0.03 + (h - 0.05) / 2, d / 2 - dt - 0.002);
    for (let i = 0; i < n; i++) {
      const pw = w / n, x = -w / 2 + pw * (i + 0.5), s = n === 1 ? -1 : i ? -1 : 1;   // 손잡이는 가운데 쪽
      rb(g, pw - gap, y1 - 0.05 - gap, dt, door, x, 0.05 + (y1 - 0.05) / 2, z, 0.012); rb(g, pw - gap, h - y1 - gap, dt, door, x, y1 + (h - y1) / 2, z, 0.012);
      for (const [y, L] of [[y1 - 0.17, 0.2], [y1 + 0.2, 0.26]]) rb(g, 0.018, L, 0.006, dark, x + s * (pw / 2 - 0.022), y, d / 2 + 0.0005, 0.003);
    }
  },
  box(g, w, d, h, c) {
    const t = Math.min(0.02, h * 0.2);
    rb(g, w, h - t, d, furn(c, 0.6), 0, (h - t) / 2, 0, 0.012); rb(g, w, t - 0.003, d, furn(shade(c, 0.02), 0.55), 0, h - t / 2 + 0.0015, 0, 0.008);
  },
  rug(g, w, d, h, c) {
    const pile = ART.skin('rug', c, 1), edge = M(shade(c, -0.1), 1);
    rb(g, w, 0.012, d, edge, 0, 0.006, 0, 0.005);
    const m = new THREE.Mesh(new THREE.PlaneGeometry(w - 0.008, d - 0.008), pile); m.rotation.x = -Math.PI / 2; m.position.y = 0.0135; g.add(m);
  },
};
