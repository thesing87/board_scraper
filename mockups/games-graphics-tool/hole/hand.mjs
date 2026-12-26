// 로컬 AI가 끝내 못 만든 사물을 코드 모양(models/)으로 직접 만듦: 1) 여기서 자세한 모양과 가벼운 모양을 적고 2) hand.py(블렌더)가 로컬 AI 그림을 입혀 구움
// node hand.mjs plate,pool      → output/art_hole_ai/hand/<이름>.json
import fs from 'node:fs'; import path from 'node:path'; import { fileURLToPath } from 'node:url'; import { MeshoptSimplifier as Simp } from 'meshoptimizer';
globalThis.PAINTED = true; const { MODELS } = await import('./models/models.js'), { SIZE } = await import('./models/sizes.js'); Simp.useExperimentalFeatures = true; await Simp.ready;
const out = path.join(path.dirname(fileURLToPath(import.meta.url)), '../../../output/art_hole_ai/hand'), FACES = { plate: 5000, pool: 9000, tv: 9000 }; fs.mkdirSync(out, { recursive: true });
for (const k of process.argv[2].split(',')) {
  const K = MODELS[k]().fit(SIZE[k]).shade({ rays: 96 }), n = K.P.length / 3, P = new Float32Array(K.P), at = new Float32Array(n * 6); for (let i = 0; i < n; i++) for (let q = 0; q < 3; q++) { at[i * 6 + q] = K.N[i * 3 + q]; at[i * 6 + 3 + q] = Math.sqrt(K.C[i * 3 + q]); }
  let I = new Uint32Array(K.I); const was = I.length / 3, want = FACES[k] || 5000; for (const e of [.002, .004, .008, .015, .03]) { if (I.length / 3 <= want * 1.05) break; I = Simp.simplifyWithAttributes(I, P, 3, at, 6, [.35, .35, .35, .25, .25, .25], null, want * 3, e, [])[0]; }
  fs.writeFileSync(path.join(out, k + '.json'), JSON.stringify({ P: K.P.map(v => +v.toFixed(5)), N: K.N.map(v => +v.toFixed(4)), C: K.C.map(v => +v.toFixed(4)), S: K.S, I: K.I, L: [...I] })); console.log(k, was, '→', I.length / 3, '면');
}
