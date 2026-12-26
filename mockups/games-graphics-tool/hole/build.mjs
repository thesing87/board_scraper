// 꿀꺽 구멍의 모델을 코드(models/*.js)에서 구워 m-<이름>.bin으로 묶음. 읽는 쪽은 app/static/hole-model.js
//   npm install                                    (처음 한 번. three, meshoptimizer)
//   node build.mjs                                 모두 구워 app/static/hole/에
//   node build.mjs apple,ball --out 폴더 --rays 12   몇 개만, 빠르게 확인용으로
// 하나에 세 단계가 들어감: 가까이(0), 중간(1), 멀리(2). 꼭짓점은 같이 쓰고 면 목록만 따로
import { Worker, isMainThread, parentPort, workerData } from 'node:worker_threads';
import { cpus } from 'node:os'; import { gzipSync } from 'node:zlib'; import fs from 'node:fs'; import path from 'node:path'; import { fileURLToPath } from 'node:url';
import { MeshoptSimplifier as Simp, MeshoptEncoder as Enc } from 'meshoptimizer';
import { MODELS } from './models/models.js'; import { SIZE } from './models/sizes.js';
const { round, max, min, abs, sqrt } = Math, HERE = path.dirname(fileURLToPath(import.meta.url));

const zig = v => v < 0 ? -v * 2 - 1 : v * 2;
function planes(list, n, w) {                                                             // 이웃과의 차이를 낮은 바이트·높은 바이트로 나눠 담음 (gzip이 잘 줄이게)
  const out = []; for (let c = 0; c < w; c++) { const lo = new Uint8Array(n), hi = new Uint8Array(n); let was = 0; for (let i = 0; i < n; i++) { const v = list[i * w + c], z = zig(v - was); if (z > 65535) throw Error('차이가 너무 큼'); lo[i] = z & 255; hi[i] = z >> 8; was = v; } out.push(lo, hi); } return out;
}
function bytesOf(list, n, w) { const out = []; for (let c = 0; c < w; c++) { const a = new Uint8Array(n); let was = 0; for (let i = 0; i < n; i++) { const v = list[i * w + c]; a[i] = (v - was) & 255; was = v; } out.push(a); } return out; }
function faces(idx, n) { const lo = new Uint8Array(n), hi = new Uint8Array(n); let top = 0; for (let i = 0; i < n; i++) { const z = zig(top - idx[i]); lo[i] = z & 255; hi[i] = z >> 8; top = max(top, idx[i] + 1); } return [lo, hi]; }

export function pack(K) {
  // 1. 값을 정수로 줄이고 같은 꼭짓점을 합침
  const n0 = K.P.length / 3, key = new Map(), to = new Uint32Array(n0), P = [], N = [], C = [], S = [], G = [], FP = [], FA = [];
  for (let i = 0; i < n0; i++) {
    const a = i * 3, b = i * 4, p = [0, 1, 2].map(k => round(K.P[a + k] * 16000)), l = abs(K.N[a]) + abs(K.N[a + 1]) + abs(K.N[a + 2]) || 1; let x = K.N[a] / l, y = K.N[a + 1] / l; if (K.N[a + 2] < 0) [x, y] = [(1 - abs(y)) * (x < 0 ? -1 : 1), (1 - abs(x)) * (y < 0 ? -1 : 1)];
    const n = [round(x * 1000), round(y * 1000)], c = [0, 1, 2].map(k => round(sqrt(min(1, max(0, K.C[a + k]))) * 255)), s = [round(min(1, max(0, K.S[b])) * 255), round(K.S[b + 1] * 255), K.S[b + 2]], g = K.S[b + 2] ? [0, 1, 2].map(k => max(-32767, min(32767, round(K.L[a + k] * K.S[b + 3] * 128)))) : [0, 0, 0];
    const id = [...p, ...n, ...c, ...s, ...g].join(); let v = key.get(id); if (v === undefined) { v = key.size; key.set(id, v); P.push(...p); N.push(...n); C.push(...c); S.push(...s); G.push(...g); FP.push(K.P[a], K.P[a + 1], K.P[a + 2]); FA.push(K.N[a], K.N[a + 1], K.N[a + 2], c[0] / 255, c[1] / 255, c[2] / 255); } to[i] = v;
  }
  let I = []; for (let t = 0; t < K.I.length; t += 3) { const [a, b, c] = [to[K.I[t]], to[K.I[t + 1]], to[K.I[t + 2]]]; if (a !== b && b !== c && a !== c) I.push(a, b, c); }
  // 2. 보이지 않을 만큼만 다듬은 0단계와, 줄인 1·2단계
  const pos = new Float32Array(FP), at = new Float32Array(FA), wt = [.35, .35, .35, .8, .8, .8], less = (idx, target, err, flags) => Simp.simplifyWithAttributes(idx, pos, 3, at, 6, wt, null, max(12, round(target / 3) * 3), err, flags)[0];
  const full = new Uint32Array(I), L0 = less(full, full.length * .3, .0009, []), thin = (idx, target, errs) => { let l = idx; for (const e of errs) { l = less(l, target, e, ['Prune']); if (l.length <= target * 1.15) break; } return l; };
  const L1 = thin(L0, min(L0.length * .30, 3 * 5200), [.012, .02, .03]), L2 = thin(L1, min(L1.length * .30, 3 * 900), [.05, .08, .12, .18, .26]);
  // 3. 가까운 것끼리 차례를 바꿈
  const all = new Uint32Array(L0.length + L1.length + L2.length); all.set(L0); all.set(L1, L0.length); all.set(L2, L0.length + L1.length); const near = L0.slice(), [remap] = Enc.reorderMesh(near, true, true), nv = max(...[0].concat([...new Set(near)].length)), far = [L1, L2].map(l => { const q = l.map(v => remap[v]); if (q.some(v => v === 0xffffffff)) throw Error('없는 꼭짓점'); return q; });
  for (const q of far) { const own = q.slice(), [m, k] = Enc.reorderMesh(own, true, false), back = new Uint32Array(k); m.forEach((v, i) => { if (v !== 0xffffffff) back[v] = i; }); for (let i = 0; i < q.length; i++) q[i] = back[own[i]]; }
  const pick = (A, w) => { const o = new Array(nv * w); for (let v = 0; v < remap.length; v++) if (remap[v] !== 0xffffffff) for (let k = 0; k < w; k++) o[remap[v] * w + k] = A[v * w + k]; return o; };
  const grain = pick(G, 3), hasG = grain.some(v => v), head = new Uint32Array([1, nv, near.length, far[0].length, far[1].length, hasG ? 1 : 0]);
  if (nv > 65535) throw Error('꼭짓점이 너무 많음 ' + nv);
  const parts = [new Uint8Array(head.buffer), ...planes(pick(P, 3), nv, 3), ...planes(pick(N, 2), nv, 2), ...bytesOf(pick(C, 3), nv, 3), ...bytesOf(pick(S, 3), nv, 3), ...(hasG ? planes(grain, nv, 3) : []), ...[near, ...far].flatMap(l => faces(l, l.length))];
  return { bin: gzipSync(Buffer.concat(parts.map(p => Buffer.from(p.buffer, p.byteOffset, p.byteLength))), { level: 9 }), nv, tris: [K.I.length, near.length, far[0].length, far[1].length].map(v => v / 3) };
}

if (isMainThread) {
  const arg = process.argv.slice(2), opt = (k, d) => { const i = arg.indexOf('--' + k); return i < 0 ? d : arg.splice(i, 2)[1]; }, out = path.resolve(opt('out', path.join(HERE, '../../../app/static/hole'))), rays = +opt('rays', 64), names = arg[0] ? arg[0].split(',') : Object.keys(SIZE), row = [], t0 = Date.now();
  fs.mkdirSync(out, { recursive: true }); let left = 0, bad = 0, q = [...names]; const heavy = ['house', 'house2', 'bakery', 'cafe', 'vend', 'fire', 'tower', 'plant', 'bush']; q.sort((a, b) => heavy.includes(b) - heavy.includes(a));
  await new Promise(done => { for (let i = 0; i < min(q.length, max(2, cpus().length - 4)); i++) { left++; const w = new Worker(new URL(import.meta.url), { workerData: { out, rays } }), feed = () => { const n = q.shift(); if (n) w.postMessage(n); else { w.terminate(); if (!--left) done(); } }; w.on('message', m => { if (m.ready) return feed(); if (m.err) { bad++; console.error('✗', m.name, m.err); } else row.push(m); feed(); }); w.on('error', e => { bad++; console.error(e); if (!--left) done(); }); } });
  row.sort((a, b) => names.indexOf(a.name) - names.indexOf(b.name)); for (const r of row) console.log(r.name.padEnd(9), String(r.kb).padStart(4) + 'KB', r.tris.join(' → ').padEnd(30), '늘림', r.bend.join(' '), r.ms + 'ms'); console.log(`${row.length}개, ${round(row.reduce((s, r) => s + r.kb, 0))}KB, ${((Date.now() - t0) / 1000).toFixed(1)}초${bad ? `, 실패 ${bad}` : ''}`); process.exitCode = bad ? 1 : 0;
} else {
  Simp.useExperimentalFeatures = true; await Simp.ready; await Enc.ready;
  parentPort.on('message', name => { const t = Date.now(); try { if (!MODELS[name]) throw Error('모델 없음'); const K = MODELS[name]().fit(SIZE[name]).shade({ rays: workerData.rays }), r = pack(K); fs.writeFileSync(path.join(workerData.out, `m-${name}.bin`), r.bin); parentPort.postMessage({ name, kb: round(r.bin.length / 1024), tris: r.tris, bend: K.bend, ms: Date.now() - t }); } catch (e) { parentPort.postMessage({ name, err: e.stack.split('\n').slice(0, 4).join('\n') }); } }); parentPort.postMessage({ ready: 1 });
}
