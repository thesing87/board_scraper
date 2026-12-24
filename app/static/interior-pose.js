// 3D 인테리어: 앉기·눕기 자세와 가구마다 앉는 자리 (interior-avatar.js·interior.js가 씀)
// - 자세는 뼈가 뻗을 쪽으로 적어 두고(aim), 캐릭터마다 그 뼈대로 그 자리에서 동작(AnimationClip)을 만듦 → 파일을 새로 받지 않고 열두 명에게 그대로 맞음
// - 몸 기준 좌표: 앞 -z · 위 y · 왼쪽 -x (캐릭터가 보는 쪽이 -z). 자리의 원점은 엉덩이가 닿는 곳이고 높이 y(cm)는 아바타 전체를 올린 값
import * as THREE from '/vendor/three/three.module.min.js';
import { clone as cloneSkinned } from '/vendor/three/addons/utils/SkeletonUtils.js';

const TW = 72;   // 손등이 위로 오게 팔뚝을 돌리는 만큼 (도)
const sym = L => Object.fromEntries(Object.entries(L).flatMap(([k, v]) => [[k + 'L', v], [k + 'R', [-v[0], v[1], v[2], -(v[3] || 0)]]]));
// hip: 앉은 바닥에서 엉덩이 뼈까지 (키 1 기준) · down: 허벅지가 앞으로 내려가도 되는 기울기(없으면 aim 그대로) · tip: 몸 전체를 뒤로 눕히는 각도
// tag: 이름표 높이 · look: 카메라가 보는 높이 (키 1 기준, 엉덩이 자리에서) · eye: 1인칭 눈 [뒤로, 위로] · turn: 고개를 천천히 돌리는 각도
const sitAim = { UpperLeg: [-.13, -.05, -1], Leg: [-.02, -1, -.1], Foot: [-.05, -.62, -1] };
export const POSES = {
  sit: { hip: .075, down: .16, tag: .57, look: .36, eye: [.03, .47], turn: 13, rot: { Hips: [10, 0, 0], Chest: [4, 0, 0], Neck: [-8, 0, 0], Head: [-5, 0, 0] },
    aim: sym({ ...sitAim, Arm: [-.36, -1, -.28], ForeArm: [.16, -.42, -1, TW], Hand: [.1, -.12, -1, TW] }) },
  edge: { hip: .075, down: .6, tag: .57, look: .36, eye: [.03, .47], turn: 13, rot: { Hips: [4, 0, 0], Chest: [2, 0, 0], Neck: [-4, 0, 0], Head: [-1, 0, 0] },
    aim: sym({ ...sitAim, Leg: [-.02, -1, .04], Arm: [-.36, -1, -.24], ForeArm: [.16, -.5, -1, TW], Hand: [.1, -.3, -1, TW] }) },
  chair: { hip: .075, down: .2, tag: .57, look: .36, eye: [0, .47], turn: 11, rot: { Hips: [2, 0, 0], Chest: [-2, 0, 0], Head: [2, 0, 0] },
    aim: sym({ UpperLeg: [-.12, -.05, -1], Leg: [0, -1, .08], Foot: [-.05, -.62, -1], Arm: [-.3, -1, -.3], ForeArm: [.2, -.3, -1, TW], Hand: [.1, -.15, -1, TW] }) },
  lie: { hip: .075, tip: 90, tag: .16, look: .1, eye: [.42, .14], turn: 7, rot: { Torso: [-2, 0, 0], Chest: [-5, 0, 0], Neck: [-11, 0, 0], Head: [-5, 0, 0] },
    aim: { ...sym({ UpperLeg: [-.07, -1, -.02], Leg: [-.02, -1, .02], Foot: [-.25, -.75, -1] }), ArmL: [-.42, -1, .05], ForeArmL: [.62, -.62, -.42], HandL: [1, -.25, -.1], ArmR: [.42, -1, .05], ForeArmR: [-.5, -.75, -.42], HandR: [-1, -.3, -.1] } },
  loll: { hip: .075, tip: 90, tag: .36, look: .14, eye: [.36, .27], turn: 8, rot: { Hips: [-6, 0, 0], Torso: [-10, 0, 0], Chest: [-14, 0, 0], Neck: [-14, 0, 0], Head: [-6, 0, 0] },
    aim: { UpperLegL: [-.05, -1, -.95], LegL: [0, -1, .85], FootL: [-.05, -1, -.8], UpperLegR: [.05, -1, -.06], LegR: [-.02, -1, .03], FootR: [.2, -.75, -1],
      ArmL: [-.45, -1, -.12], ForeArmL: [.7, -.4, -.5], HandL: [1, -.2, -.05], ArmR: [.4, -1, -.1], ForeArmR: [-.6, -.6, -.5], HandR: [-1, -.2, -.05] } },
  tub: { hip: .115, tag: .54, look: .3, eye: [.16, .42], turn: 8, rot: { Hips: [32, 0, 0], Chest: [4, 0, 0], Neck: [-14, 0, 0], Head: [-10, 0, 0] },
    aim: sym({ UpperLeg: [-.1, .42, -1], Leg: [.02, -.62, -1], Foot: [-.05, .2, -1], Arm: [-.42, -.75, -.2], ForeArm: [.1, -.1, -1, TW], Hand: [.1, -.3, -1, TW] }) },
  swing: { hip: .075, down: .1, tag: .57, look: .5, eye: [.02, .47], turn: 6, rot: { Hips: [3, 0, 0], Chest: [0, 0, 0], Neck: [-3, 0, 0] },
    aim: sym({ UpperLeg: [-.05, -.05, -1], Leg: [0, -1, -.35], Foot: [-.05, -.75, -1], Arm: [-.34, -.62, -.62], ForeArm: [-.1, .82, .58], Hand: [.12, 1, .05] }) },
  floor: { hip: .11, tag: .6, look: .34, eye: [0, .47], turn: 14, rot: { Hips: [6, 0, 0], Chest: [-4, 0, 0], Head: [2, 0, 0] },
    aim: { ...sym({ UpperLeg: [-.95, -.14, -.75], Arm: [-.42, -1, -.25], ForeArm: [-.25, -.42, -1, TW], Hand: [.1, -.4, -1, TW] }), LegL: [1, -.12, -.12], LegR: [-1, -.2, -.42], FootL: [.6, -.5, -.4], FootR: [-.6, -.5, -.5] } },
};
// 그네 각도 (앞으로가 +). 시계로 정해 함께 보는 화면끼리 같이 흔들림
export const swingAt = (x, z) => 0.34 * Math.sin(Date.now() / 1000 * 2.37 + ((x * 7 + z * 3) % 6.28));
export const SWING_L = 1.75;   // m, 매단 곳에서 앉는 판까지
export const isPosed = a => Object.hasOwn(POSES, a);

const ORDER = ['Hips', 'Torso', 'Chest', 'Neck', 'Head', ...['L', 'R'].flatMap(s => ['Shoulder', 'Arm', 'ForeArm', 'Hand'].map(n => n + s)), ...['L', 'R'].flatMap(s => ['UpperLeg', 'Leg', 'Foot', 'Toes'].map(n => n + s))];
const KID = { Arm: 'ForeArm', ForeArm: 'Hand', UpperLeg: 'Leg', Leg: 'Foot', Foot: 'Toes' };
const D = Math.PI / 180, X = new THREE.Vector3(1, 0, 0);
// 처음 뼈대(A자로 선 모습)의 뼈마다 부모 기준 자리와 방향
function restOf(src) {
  if (src.userData.rest) return src.userData.rest;
  const m = cloneSkinned(src); m.traverse(o => { if (o.isSkinnedMesh) o.skeleton.pose(); });
  const R = {}; for (const n of ORDER) { const b = m.getObjectByName(n); if (b) R[n] = { p: b.position.clone(), q: b.quaternion.clone(), up: ORDER.includes(b.parent.name) ? b.parent.name : null }; }
  return src.userData.rest = R;
}
// 자세 하나의 뼈 방향(부모 기준). breath -1..1 숨, turn -1..1 고개
function strike(R, P, thigh, breath, turn) {
  const W = {}, out = {}, q = new THREE.Quaternion(), e = new THREE.Euler(), a = new THREE.Vector3(), t = new THREE.Vector3();
  for (const n of ORDER) {
    const r = R[n]; if (!r) continue;
    const up = r.up ? W[r.up] : new THREE.Quaternion(), l = r.q.clone(), add = [...(P.rot[n] || [0, 0, 0])];
    if (n === 'Chest') add[0] += breath * 1.1; if (n === 'Neck') add[1] += turn * P.turn * .45; if (n === 'Head') { add[0] -= breath * .7; add[1] += turn * P.turn * .55; }
    if (add[0] || add[1] || add[2]) l.premultiply(q.setFromEuler(e.set(add[0] * D, add[1] * D, add[2] * D, 'YXZ')));
    const w = up.clone().multiply(l), side = n.slice(-1), bone = n.slice(0, -1); let d = P.aim[n];
    if (d && bone === 'UpperLeg' && thigh != null) d = [d[0], -thigh, d[2]];
    if (d) {
      const kid = R[KID[bone] + side]; if (kid) a.copy(kid.p).normalize(); else a.set(side === 'L' ? -1 : 1, 0, 0);   // 손은 뻗은 쪽이 팔과 같음
      a.applyQuaternion(w); t.set(d[0], d[1], d[2]).normalize(); w.premultiply(q.setFromUnitVectors(a, t)); if (d[3]) w.premultiply(q.setFromAxisAngle(t, d[3] * D));
      l.copy(up).invert().multiply(w);
    }
    W[n] = w; out[n] = l;
  }
  return out;
}
// 그 캐릭터의 앉기·눕기 동작 (9초를 되풀이: 숨 쉬고 고개를 천천히 돌림). y: 앉은 높이(cm), tall: 키(m) — 발이 바닥에 닿게 허벅지 기울기를 맞춤
const KEYS = 18, SEC = 9;
export function poseClip(src, a, y, tall) {
  const P = POSES[a], R = restOf(src); let thigh = null;
  if (P.down != null) {
    const s = 'L', foot = R['Foot' + s].p.length(), leg = R['Leg' + s].p.length(), ankle = R.Hips.p.y + R['UpperLeg' + s].p.y - foot - leg;
    thigh = THREE.MathUtils.clamp((y / 100 / tall + P.hip + R['UpperLeg' + s].p.y - foot - ankle) / leg, -.45, P.down); thigh /= Math.sqrt(1 - thigh * thigh);
  }
  const names = ORDER.filter(n => R[n]), vals = Object.fromEntries(names.map(n => [n, []])), times = [], tip = new THREE.Quaternion().setFromAxisAngle(X, (P.tip || 0) * D);
  for (let i = 0; i <= KEYS; i++) {
    const t = i / KEYS * Math.PI * 2, L = strike(R, P, thigh, Math.sin(t * 2), Math.sin(t) * .7 + Math.sin(t * 2 + 1) * .3 - Math.sin(1) * .3);
    if (P.tip) L.Hips.premultiply(tip);
    times.push(i / KEYS * SEC); for (const n of names) vals[n].push(L[n].x, L[n].y, L[n].z, L[n].w);
  }
  const tracks = names.map(n => new THREE.QuaternionKeyframeTrack(n + '.quaternion', times, vals[n]));
  tracks.push(new THREE.VectorKeyframeTrack('Hips.position', [0], [R.Hips.p.x, P.hip, 0]));
  return new THREE.AnimationClip(a + '@' + y, SEC, tracks);
}

// ───────── 가구마다 앉는 자리 ─────────
// 가구 기준 좌표(cm): 가로 x, 앞이 +z. face: 몸이 보는 쪽 [x, z]. a: 자세, kind: 'sit' 앉기 | 'lie' 눕기 단추
// y: 앉는 높이를 정해 둔 것(cm), 없으면 가구 겉면을 위에서 재어 씀. side: 걸터앉는 변 (그 앞이 비어 있어야 함)
const FRONT = [0, 1];
const row = (w, arm, each) => { const n = Math.max(1, Math.floor((w - arm * 2) / each)), s = (w - arm * 2) / n; return Array.from({ length: n }, (_, i) => -w / 2 + arm + s * (i + .5)); };
const SEATS = {
  sofa: (w, d, h, tall) => [...row(w, 18, 58).map(x => ({ kind: 'sit', a: 'sit', x, z: Math.max(d / 2 - 30, -d / 2 + 26), face: FRONT })),
    ...(w >= 165 ? [{ kind: 'lie', a: 'loll', x: Math.min(-w / 2 + 24 + tall * 49, w / 2 - tall * 40), z: Math.max(d / 2 - 32, -d / 2 + 24), face: [1, 0], whole: true }] : [])],
  chair: (w, d) => [{ kind: 'sit', a: 'chair', x: 0, z: Math.min(3, d / 2 - 20), face: FRONT }],
  bed: (w, d, h, tall) => {
    const z = Math.min(-d / 2 + 20 + tall * 49, d / 2 - 30), xs = w >= 130 ? [-w / 4, w / 4] : [0], in_ = Math.min(14, w / 4);
    return [...xs.map(x => ({ kind: 'lie', a: 'lie', x, z, face: FRONT })), ...[-1, 1].flatMap(s => [-.12, .22].map(k => ({ kind: 'sit', a: 'edge', x: s * (w / 2 - in_), z: d * k, face: [s, 0], side: [s, 0] }))),
      { kind: 'sit', a: 'edge', x: 0, z: d / 2 - 14, face: FRONT, side: FRONT }];
  },
  wc: (w, d) => [{ kind: 'sit', a: 'chair', x: 0, z: d * .06, face: FRONT, icon: '🚽' }],
  tub: (w, d, h) => (w >= 110 ? [{ kind: 'sit', a: 'tub', x: -w / 2 + 50, z: 0, y: Math.min(12, h * .25), face: [1, 0], icon: '🛁', name: '몸 담그기' }] : []),
  vanity: (w, d) => [{ kind: 'sit', a: 'chair', x: 0, z: d / 2 + 14, y: 44, face: [0, -1], icon: '💄', stool: true }],
  rug: () => [{ kind: 'sit', a: 'floor', any: true, y: 1, icon: '🧘', name: '바닥에 앉기' }],
};
const ICON = { sofa: '🛋️', chair: '🪑', bed: '🛏️' };
export const canSeat = it => Object.hasOwn(SEATS, it.type) && !it.hidden && (it.y || 0) < 30;
// 도면 좌표로: [{ key, kind, a, x, z, yaw, … }]. at: 러그처럼 아무 데나 앉는 것은 서 있는 자리
export function seatsOf(it, tall, at) {
  const r = it.rot * D, c = Math.cos(r), s = Math.sin(r), world = (x, z) => [x * c + z * s, -x * s + z * c];
  return SEATS[it.type](it.w, it.d, it.h, tall).flatMap((o, i) => {
    const q = { ...o, item: it.id, key: `i${it.id}:${i}`, icon: o.icon || (o.kind === 'lie' ? '😴' : ICON[it.type]), name: o.name || (o.kind === 'lie' ? '눕기' : '앉기') };
    if (o.any) {   // 러그 위 (가장자리에서 조금 안쪽)
      if (!at) return [];
      const dx = at.x - it.x, dz = at.z - it.z, lx = dx * c - dz * s, lz = dx * s + dz * c;
      return Math.abs(lx) < it.w / 2 - 5 && Math.abs(lz) < it.d / 2 - 5 ? [{ ...q, item: null, key: 'floor', x: at.x, z: at.z, yaw: at.yaw }] : [];
    }
    const [x, z] = world(o.x, o.z), [fx, fz] = world(...o.face);
    return [{ ...q, x: it.x + x, z: it.z + z, yaw: Math.atan2(-fx, -fz), ...(o.side ? { step: [it.x + x + fx * 44, it.z + z + fz * 44] } : {}) }];
  });
}
