// 수정 도구(tools/mesh_fix)가 흠을 고치고 면을 줄인 로컬 AI 모델(fix/<이름>/<이름>.glb)을 게임이 읽는 파일 하나(app/static/hole/m-<이름>.bin)로 바꿈
// 하는 일은 형식뿐: turn.json의 각도로 돌려 게임의 상자(sizes.js)에 맞추고, 멀리서 쓸 가벼운 모양 둘을 더하고, 그림을 webp로
// node pack.mjs [이름,이름] [--in 폴더] [--out 폴더]     읽는 쪽은 app/static/hole-model.js
import fs from 'node:fs'; import path from 'node:path'; import { fileURLToPath } from 'node:url'; import { gzipSync } from 'node:zlib';
import sharp from 'sharp'; import { MeshoptEncoder as Enc, MeshoptSimplifier as Simp } from 'meshoptimizer'; import { SIZE } from './models/sizes.js'; import { createRequire } from 'node:module'; const { generateTangents } = createRequire(import.meta.url)('mikktspace');
const HERE = path.dirname(fileURLToPath(import.meta.url)), { round, min, max, abs, hypot } = Math, arg = process.argv.slice(2), opt = (k, d) => { const i = arg.indexOf('--' + k); return i < 0 ? d : arg.splice(i, 2)[1]; };
const from = path.resolve(opt('in', path.join(HERE, '../../../output/art_hole_ai/fix'))), out = path.resolve(opt('out', path.join(HERE, '../../../app/static/hole'))), TURN = JSON.parse(fs.readFileSync(path.join(HERE, '../../../output/art_hole_ai/turn.json')));
const LONG = Object.fromEntries([...fs.readFileSync(path.join(HERE, '../../../app/static/hole-stages.js'), 'utf8').matchAll(/(\w+): \['[^']+', ([\d.]+)/g)].map(m => [m[1], +m[2]]));      // 게임 속 길이(m): 큰 물건은 그림도 크게

function read(file) {
  const b = fs.readFileSync(file), n = b.readUInt32LE(12), j = JSON.parse(b.subarray(20, 20 + n)), bin = b.subarray(28 + n), T = { 5120: Int8Array, 5121: Uint8Array, 5122: Int16Array, 5123: Uint16Array, 5125: Uint32Array, 5126: Float32Array }, W = { SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4 };
  const get = i => { const a = j.accessors[i], v = j.bufferViews[a.bufferView], w = W[a.type], A = T[a.componentType], z = A.BYTES_PER_ELEMENT, step = v.byteStride || w * z, at = (v.byteOffset || 0) + (a.byteOffset || 0), o = new A(a.count * w), s = new A(1), sb = Buffer.from(s.buffer); for (let q = 0; q < a.count; q++) for (let k = 0; k < w; k++) { bin.copy(sb, 0, at + q * step + k * z, at + q * step + (k + 1) * z); o[q * w + k] = s[0]; } return o; };
  if (j.meshes.length !== 1 || j.meshes[0].primitives.length !== 1) throw Error('겉면이 여럿'); const p = j.meshes[0].primitives[0], node = j.nodes.find(q => q.mesh === 0), mesh = { p: get(p.attributes.POSITION), n: get(p.attributes.NORMAL), u: get(p.attributes.TEXCOORD_0), i: new Uint32Array(get(p.indices)) };
  if (node.rotation || node.scale || node.matrix) throw Error('자세가 따로 적혀 있음');
  const m = j.materials[p.material], img = t => { const v = j.bufferViews[j.images[j.textures[t.index].source ?? j.textures[t.index].extensions.EXT_texture_webp.source].bufferView]; return bin.subarray(v.byteOffset || 0, (v.byteOffset || 0) + v.byteLength); };
  return { mesh, color: img(m.pbrMetallicRoughness.baseColorTexture), metal: img(m.pbrMetallicRoughness.metallicRoughnessTexture), bumps: img(m.normalTexture) };
}

// 정면을 보게 돌리고 상자에 꼭 맞춤 (바닥 가운데가 원점). 방향(법선)은 늘린 만큼 거꾸로
function place(M, R, size) {
  const n = M.p.length / 3, P = new Float32Array(n * 3), N = new Float32Array(n * 3), lo = [9e9, 9e9, 9e9], hi = [-9e9, -9e9, -9e9], mul = (A, i, r) => R[r][0] * A[i] + R[r][1] * A[i + 1] + R[r][2] * A[i + 2];
  for (let i = 0; i < n * 3; i += 3) for (let r = 0; r < 3; r++) { const v = P[i + r] = mul(M.p, i, r); lo[r] = min(lo[r], v); hi[r] = max(hi[r], v); }
  const k = [0, 1, 2].map(r => size[r] / (hi[r] - lo[r])), o = [(lo[0] + hi[0]) / 2, lo[1], (lo[2] + hi[2]) / 2]; for (let i = 0; i < n * 3; i += 3) { const q = [0, 1, 2].map(r => mul(M.n, i, r) / k[r]), l = hypot(...q) || 1; for (let r = 0; r < 3; r++) { P[i + r] = (P[i + r] - o[r]) * k[r]; N[i + r] = q[r] / l; } } return { ...M, p: P, n: N, stretch: max(...k) / min(...k) };
}
// 멀리서 쓸 모양: 같은 그림을 쓰도록 꼭짓점의 그림 자리와 방향을 지키며 줄임. Permissive: 그림이 갈라진 금을 넘어서도 합침 (많이 어긋나면 덜)
function thin(M, faces, errs) {
  const n = M.p.length / 3, at = new Float32Array(n * 5), want = round(faces) * 3; for (let i = 0; i < n; i++) { at.set(M.n.subarray(i * 3, i * 3 + 3), i * 5); at.set(M.u.subarray(i * 2, i * 2 + 2), i * 5 + 3); }
  let l = M.i; for (const e of errs) { if (l.length <= want * 1.15) break; l = Simp.simplifyWithAttributes(l, M.p, 3, at, 5, [.25, .25, .25, .5, .5], null, want, e, ['Permissive', 'Prune'])[0]; } return { ...M, i: l };
}
// 요철 그림이 기대는 방향(접선): 블렌더가 구울 때와 같은 셈(MikkTSpace)이라야 세모난 얼룩이 없음. 줄인 모양은 줄인 뒤에 다시 셈
function lean(M) {
  const n = M.i.length, P = new Float32Array(n * 3), N = new Float32Array(n * 3), U = new Float32Array(n * 2); M.i.forEach((v, i) => { for (let k = 0; k < 3; k++) { P[i * 3 + k] = M.p[v * 3 + k]; N[i * 3 + k] = M.n[v * 3 + k]; } U[i * 2] = M.u[v * 2]; U[i * 2 + 1] = M.u[v * 2 + 1]; });
  const T = generateTangents(P, N, U); for (let i = 3; i < T.length; i += 4) T[i] *= -1; return { p: P, n: N, u: U, t: T, i: Uint32Array.from({ length: n }, (_, i) => i) };
}

// 이웃한 값의 차이를 낮은 바이트·높은 바이트로 나누면 gzip이 잘 줄임
// 다음 꼭짓점을 이미 나온 것으로 짐작: 같은 세모의 두 점과 그 변을 나눠 쓰는 앞 세모의 맞은편 점 (평행사변형). 어긋난 만큼만 적으면 짧아짐. pack.mjs와 hole-model.js가 같아야 함
function guess(I, n) {
  const g = new Int32Array(n * 3).fill(-1); let top = 0; for (let t = 0; t < I.length; t += 3) for (let k = 0; k < 3; k++) {
    const v = I[t + k]; if (v < top) continue; top = v + 1; const a = I[t + (k + 1) % 3], b = I[t + (k + 2) % 3], A = a < v, B = b < v; let c = -1;
    if (A && B) for (let s = t - 3; s >= 0 && s > t - 60; s -= 3) { const x = I[s], y = I[s + 1], z = I[s + 2]; if ((x === a || y === a || z === a) && (x === b || y === b || z === b)) { c = x + y + z - a - b; break; } }
    g[v * 3] = A ? a : B ? b : v - 1; g[v * 3 + 1] = A && B ? b : -1; g[v * 3 + 2] = c;
  } return g;
}
const near = (A, w, k, g, v) => { const a = g[v * 3], b = g[v * 3 + 1], c = g[v * 3 + 2]; return a < 0 ? 0 : b < 0 ? A[a * w + k] : c < 0 ? A[a * w + k] + A[b * w + k] >> 1 : A[a * w + k] + A[b * w + k] - A[c * w + k]; };
// 접선은 법선에 수직이라 각도 하나면 됨 (한 바퀴를 128로)
function side(x, y, z) { const s = z < 0 ? -1 : 1, a = -1 / (s + z), b = x * y * a; return [1 + s * x * x * a, s * b, -s * x, b, s + y * y * a, -y]; }
const open = (a, b) => { let x = a / 127, y = b / 127; const z = 1 - Math.abs(x) - Math.abs(y); if (z < 0) { const q = x; x = (1 - Math.abs(y)) * (x < 0 ? -1 : 1); y = (1 - Math.abs(q)) * (y < 0 ? -1 : 1); } const l = Math.hypot(x, y, z); return [x / l, y / l, z / l]; };
const zig = v => (v < 0 ? -v * 2 - 1 : v * 2);
function shape(L) {
  const key = new Map(), P = [], N = [], U = [], T = [], to = []; for (let i = 0; i < L.p.length / 3; i++) {
    const p = [0, 1, 2].map(k => round(L.p[i * 3 + k] * 4000)), n = [0, 1, 2].map(k => L.n[i * 3 + k]), l = abs(n[0]) + abs(n[1]) + abs(n[2]) || 1; let x = n[0] / l, y = n[1] / l; if (n[2] < 0) [x, y] = [(1 - abs(y)) * (x < 0 ? -1 : 1), (1 - abs(x)) * (y < 0 ? -1 : 1)];
    const o = [round(x * 127), round(y * 127)], u = [0, 1].map(k => min(4095, max(0, round(L.u[i * 2 + k] * 4095)))), q = side(...open(...o)), t = [0, 1, 2].map(k => L.t[i * 4 + k]), a = Math.atan2(t[0] * q[3] + t[1] * q[4] + t[2] * q[5], t[0] * q[0] + t[1] * q[1] + t[2] * q[2]);
    const turn = round(a / Math.PI * 64) & 127, id = [...p, ...o, ...u, turn >> 3, L.t[i * 4 + 3] < 0].join(); let v = key.get(id); if (v === undefined) { v = key.size; key.set(id, v); P.push(...p); N.push(...o); U.push(...u); T.push(turn, L.t[i * 4 + 3] < 0 ? 1 : 0); } to.push(v); }
  let I = []; for (let t = 0; t < L.i.length; t += 3) { const [a, b, c] = [to[L.i[t]], to[L.i[t + 1]], to[L.i[t + 2]]]; if (a !== b && b !== c && a !== c) I.push(a, b, c); } I = new Uint32Array(I); const [map, nv] = Enc.reorderMesh(I, true, true); if (nv > 65535) throw Error('꼭짓점이 너무 많음 ' + nv);
  const pick = (A, w) => { const o = new Array(nv * w); map.forEach((v, i) => { if (v !== 0xffffffff) for (let k = 0; k < w; k++) o[v * w + k] = A[i * w + k]; }); return o; }, lo = Buffer.alloc(I.length), hi = Buffer.alloc(I.length); let top = 0; I.forEach((v, i) => { const z = zig(top - v); lo[i] = z & 255; hi[i] = z >> 8; if (v >= top) top = v + 1; });
  const g = guess(I, nv), wide = (A, w) => { const o = []; for (let k = 0; k < w; k++) { const a = Buffer.alloc(nv), b = Buffer.alloc(nv); for (let v = 0; v < nv; v++) { const z = zig(A[v * w + k] - near(A, w, k, g, v)); a[v] = z & 255; b[v] = z >> 8; } o.push(a, b); } return o; };
  const t = pick(T, 2), turn = Buffer.alloc(nv); for (let v = 0; v < nv; v++) { const a = g[v * 3]; turn[v] = (t[v * 2] - (a < 0 ? 0 : t[a * 2]) & 127) | (t[v * 2 + 1] ^ (a < 0 ? 0 : t[a * 2 + 1])) << 7; }
  return { nv, ni: I.length, parts: [lo, hi, ...wide(pick(P, 3), 3), ...wide(pick(N, 2), 2), ...wide(pick(U, 2), 2), turn] };
}

Simp.useExperimentalFeatures = true; await Simp.ready; await Enc.ready; fs.mkdirSync(out, { recursive: true }); const names = arg[0] ? arg[0].split(',') : Object.keys(SIZE).filter(k => fs.existsSync(path.join(from, k, k + '.glb'))); let sum = 0, bad = 0; const MOST = 13000;      // 잎이나 사다리처럼 촘촘해 다듬은 뒤에도 면이 많은 것은 여기까지만
for (const k of names) try {
  const G = read(path.join(from, k, k + '.glb')), long = LONG[k], side = long >= .4 ? 1024 : 512, M1 = place(G.mesh, TURN[k].R, SIZE[k]), M0 = M1.i.length > MOST * 3 ? thin(M1, MOST, [.002, .004, .008]) : M1, full = M0.i.length / 3, S = [M0, thin(M0, min(2800, full * .33), [.01, .02, .035]), thin(M0, min(900, full * .12), [.03, .05, .08, .12, .2])].map(lean).map(shape);
  const geo = gzipSync(Buffer.concat([Buffer.from(new Uint32Array(S.flatMap(s => [s.nv, s.ni])).buffer), ...S.flatMap(s => s.parts)]), { level: 9 });
  const pics = await Promise.all([sharp(G.color).resize(side).webp({ quality: 70, effort: 6, smartSubsample: true }).toBuffer(), sharp(G.bumps).resize(side / 2).webp({ quality: 64, effort: 6, smartSubsample: true }).toBuffer(), sharp(G.metal).resize(side / 4).webp({ quality: 70, effort: 6 }).toBuffer()]);
  const all = [geo, ...pics], file = Buffer.concat([Buffer.from(new Uint32Array([3, ...all.map(b => b.length)]).buffer), ...all]); fs.writeFileSync(path.join(out, `m-${k}.bin`), file); sum += file.length;
  console.log(k.padEnd(9), S.map(s => s.ni / 3).join('·'), side + 'px', all.map(b => round(b.length / 1024)).join('+') + 'KB', M0.stretch > 1.25 ? '많이 늘림 ' + M0.stretch.toFixed(2) : '');
} catch (e) { bad++; console.error('✗', k, e.message); }
console.log(names.length - bad, '개', round(sum / 1024) + 'KB', bad ? '실패 ' + bad : ''); process.exitCode = bad ? 1 : 0;
