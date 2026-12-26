// 밑그림 모델의 겉에서 고르게 고른 점 → output/art_hole_ai/points/<이름>.f32 (turn.py가 로컬 AI 모델의 방향을 맞출 때 견줌). node points.mjs [이름,이름]
import fs from 'node:fs'; import path from 'node:path'; import { fileURLToPath } from 'node:url'; import { MODELS } from './models/models.js'; import { SIZE } from './models/sizes.js';
const out = path.join(path.dirname(fileURLToPath(import.meta.url)), '../../../output/art_hole_ai/points'), N = 6000; fs.mkdirSync(out, { recursive: true }); let seed = 7; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
for (const k of process.argv[2] ? process.argv[2].split(',') : Object.keys(SIZE)) {
  const K = MODELS[k]().fit(SIZE[k]), P = K.P, I = K.I, sum = []; let t = 0; const at = i => [P[i * 3], P[i * 3 + 1], P[i * 3 + 2]];
  for (let i = 0; i < I.length; i += 3) { const [a, b, c] = [at(I[i]), at(I[i + 1]), at(I[i + 2])], u = b.map((v, q) => v - a[q]), w = c.map((v, q) => v - a[q]); sum.push(t += Math.hypot(u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0])); }
  const o = new Float32Array(N * 3); for (let n = 0; n < N; n++) { const r = rnd() * t; let lo = 0, hi = sum.length - 1; while (lo < hi) { const m = lo + hi >> 1; if (sum[m] < r) lo = m + 1; else hi = m; } let x = rnd(), y = rnd(); if (x + y > 1) { x = 1 - x; y = 1 - y; } const [a, b, c] = [at(I[lo * 3]), at(I[lo * 3 + 1]), at(I[lo * 3 + 2])]; for (let q = 0; q < 3; q++) o[n * 3 + q] = a[q] + (b[q] - a[q]) * x + (c[q] - a[q]) * y; }
  fs.writeFileSync(path.join(out, k + '.f32'), Buffer.from(o.buffer));
}
