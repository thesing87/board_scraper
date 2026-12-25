// 게임 '검은 종'의 규칙: 장비, 전설의 힘, 기술 나무, 능력 셈, 값. 화면을 모르는 순수한 코드
// 지도는 blackbell-map.js, 싸움은 blackbell-sim.js, 괴물은 blackbell-foes.js, 오늘의 의뢰는 blackbell-daily.js, 화면은 blackbell-view.js, 창과 조작은 blackbell.js. 서버(blackbell.py)도 아래의 큰 수(MAX_LV, BAG, STASH, 단계)를 함께 봄
export const CELL = 2;                                   // 한 칸 2m
export const MAX_LV = 60, BAG = 25, STASH = 36, MAX_UP = 5;
export const RAR = ['일반', '마법', '희귀', '전설'];
export const rng = seed => () => { seed = seed + 0x6D2B79F5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
export const pick = (r, a) => a[r() * a.length | 0], clamp = (v, a, b) => v < a ? a : v > b ? b : v;

/* ───────── 여정 ─────────
   end: 층의 끝. stairs는 계단지기(guard)를 쓰러뜨리고 내려감, boss는 대장
   way: 문을 여는 법. key 열쇠지기(keeper)에게서 열쇠, seal 봉인석 부수기, valve 수문 돌려 물 빼기, bowl 꺼진 화로에 불 붙이기, sbell 작은 종 울리기, chain 큰 종을 매단 사슬 끊기 (need개). hunt는 나락에서만: 괴물을 need마리
   하던 층은 씨앗만 저장하므로, 이미 배포한 층은 rooms·way를 바꾸지 말 것 */
export const REGIONS = [
    { k: 'crypt', n: '납골당', boss: '뿔 달린 도살자', say: '해골과 구울, 이단 사제가 잠들지 못하는 곳' },
    { k: 'water', n: '잠긴 지하 수로', boss: '수로의 어미 게', say: '물속에서는 느려지고 불이 약해져요' },
    { k: 'ice', n: '얼어붙은 성채', boss: '서리 성주', say: '찬 기운이 쌓이면 얼어붙어요. 화로 곁에서 녹이세요' },
    { k: 'forge', n: '검은 종 주조소', boss: '검은 종의 주인', say: '용암 줄기가 뜨거워졌다 식었다 해요. 식은 길로 건너세요' },
];
export const FLOORS = [
    { r: 0, n: '납골당 1층', way: 'key', end: 'stairs', rooms: 7, guard: ['무덤 파는 고르단', 'ghoul'], keeper: ['종지기 그렘', 'skel'] },
    { r: 0, n: '납골당 2층', way: 'seal', need: 3, end: 'stairs', rooms: 7, guard: ['사제장 모르간', 'cult'] },
    { r: 0, n: '납골당 3층', way: 'key', end: 'boss', rooms: 8, keeper: ['문지기 오스릭', 'skel'] },
    { r: 1, n: '지하 수로 1층', way: 'valve', need: 2, end: 'stairs', rooms: 7, guard: ['물지기 두르간', 'drown'] },
    { r: 1, n: '지하 수로 2층', way: 'key', end: 'stairs', rooms: 7, guard: ['늪 할멈 이르마', 'hag'], keeper: ['사슬지기 볼렌', 'drown'] },
    { r: 1, n: '지하 수로 3층', way: 'valve', need: 3, end: 'boss', rooms: 8 },
    { r: 2, n: '성채 1층', way: 'bowl', need: 3, end: 'stairs', rooms: 7, guard: ['흰 이빨 스카르', 'wolf'] },
    { r: 2, n: '성채 2층', way: 'key', end: 'stairs', rooms: 7, guard: ['서리 대장 하르곤', 'fknight'], keeper: ['성문지기 발드', 'fknight'] },
    { r: 2, n: '성채 3층', way: 'bowl', need: 3, end: 'boss', rooms: 8 },
    { r: 3, n: '주조소 1층', way: 'sbell', need: 3, end: 'stairs', rooms: 7, guard: ['쇳물 붓는 브루노', 'golem'] },
    { r: 3, n: '주조소 2층', way: 'key', end: 'stairs', rooms: 7, guard: ['두 뿔 카즈란', 'imp'], keeper: ['종지기 사제장 에드몬', 'ringer'] },
    { r: 3, n: '주조소 3층', way: 'chain', need: 3, end: 'boss', rooms: 8 },
];

/* ───────── 시련 ─────────
   마지막 층을 지나면 여정을 더 센 괴물로 다시 내려감. h.top은 열린 가장 높은 단계, h.tfar는 그 단계에서 열린 층 (그 아래 단계는 모든 층이 열려 있음)
   tier: 첫 층부터 여정의 끝자락만큼 셈. 거기에 hp·dmg를 곱함. gain 경험치와 금화, luck 전설이 나올 확률, more 정예에게 더 붙는 특징, swift 모두 재빠름 */
export const MAX_TRIAL = 9, TRIAL = { from: 12.5, step: .2 };
export const trialOf = t => ({ tier: d => TRIAL.from + TRIAL.step * (d - 1), hp: 1 + .3 * t, dmg: 1 + .2 * t, gain: 1 + .3 * t, luck: 1 + t / 3, more: t >= 6 ? 2 : t >= 2 ? 1 : 0, swift: t >= 4 });
/* 그 단계에서 열린 층 (0이면 단계가 잠김) */
export const openTo = (h, t) => t ? t < h.top ? FLOORS.length : t === h.top ? Math.min(h.tfar, FLOORS.length) : 0 : Math.min(h.far, FLOORS.length);
/* 층을 지남: 다음 층이나 다음 단계를 엶. 아직 안 열린 층을 동료와 깨면 한 층만 더 열림 */
export function passed(h, d, t) {
    const end = FLOORS.length + 1;
    if (!t) { h.far = Math.max(h.far, Math.min(h.far, d) + 1); if (h.far >= end) h.top = Math.max(h.top, 1); return; }
    if (t !== h.top) return;
    h.tfar = Math.max(h.tfar, Math.min(h.tfar, d) + 1);
    if (h.tfar >= end && h.top < MAX_TRIAL) { h.top++; h.tfar = 1; }
}

/* ───────── 끝없는 나락 ─────────
   작은 층을 쓰러질 때까지 계속 내려감. 층마다 네 지역 가운데 하나(r)가 나오고, 다섯 층마다 그 지역의 대장이 지킴
   판의 모양 ab: { n 깊이, r 지역, q 다음 층의 지역, f 시작한 깊이, b 받은 축복, o 아직 고르지 않은 축복, k 쓰러뜨린 괴물, t 걸린 시간, hp·mp·pot 가지고 내려온 것, z 불새를 썼는지 } */
const WARDEN = [['ghoul', 'skel', 'cult'], ['drown', 'hag'], ['wolf', 'fknight'], ['golem', 'imp']];
export const isDeep = n => n % 5 === 0;                                                                              // 대장이 지키는 깊이
export const pitFloor = ab => ({ r: ab.r, n: `나락 깊이 ${ab.n}`, way: 'hunt', need: 0, end: isDeep(ab.n) ? 'boss' : 'stairs', rooms: isDeep(ab.n) ? 3 : 4, size: 32, pit: ab.n, guard: ['깊이지기', WARDEN[ab.r][ab.n % WARDEN[ab.r].length]] });
/* 다음 층의 지역: 지금과 다른 곳 */
export const nextLand = (r, now) => { const q = r() * 3 | 0; return q < now ? q : q + 1; };
/* 깊이 10부터 층마다 하나, 25부터 둘씩 붙는 규칙 */
export const TWIST = { snow: ['눈보라', '눈보라가 불어 찬 기운이 쌓여요'], blaze: ['솟는 불길', '발밑에서 불길이 솟아요. 바닥을 보세요'], swift: ['재빠른 괴물', '괴물이 모두 재빨라요'] };
export const twistsOf = (seed, n, r) => { if (n < 10) return []; const g = rng(seed ^ 0x3c6e), L = Object.keys(TWIST).filter(k => !(k === 'snow' && r === 2)), out = []; for (let i = n < 25 ? 1 : 2; i > 0; i--) out.push(L.splice(g() * L.length | 0, 1)[0]); return out; };
/* 대장을 쓰러뜨릴 때마다 셋 가운데 하나를 고르는 축복. 이번 판에만 쓰고, 같은 것은 세 번까지 겹침 */
export const BLESS_MOST = 3;
export const BLESS = {
    haste: { n: '서두르는 피', say: '칼이 20% 빨라져요' }, husk: { n: '종소리 껍질', say: '맞으면 셋에 한 번 둘레를 밀쳐 내요' }, breath: { n: '깊은 숨', say: '층을 내려갈 때 잃은 생명력을 절반 되찾아요' },
    edge: { n: '매서운 눈', say: '치명타 확률이 12% 늘어요' }, might: { n: '거센 주먹', say: '피해가 20% 늘어요' }, ward: { n: '돌탑의 가호', say: '받는 피해가 15% 줄어요' },
    well: { n: '마르지 않는 샘', say: '마나가 두 배로 빨리 차요' }, wind: { n: '바람 걸음', say: '걸음이 15% 빨라져요' }, flask: { n: '넉넉한 병', say: '물약을 하나 더 지니고, 더 자주 생겨요' }, flame: { n: '불붙은 칼', say: '칼로 때리면 넷에 한 번 적이 불타요' },
};
/* 고를 셋 */
export const offer = (r, b) => { const L = Object.keys(BLESS).filter(k => (b[k] || 0) < BLESS_MOST), out = []; while (out.length < 3 && L.length) out.push(L.splice(r() * L.length | 0, 1)[0]); return out; };
/* 축복을 능력에 더함 */
export function blessed(s, b) {
    const n = k => b[k] || 0;
    s.as *= 1 + .2 * n('haste'); s.cc = Math.min(.9, s.cc + .12 * n('edge')); s.min *= 1 + .2 * n('might'); s.max *= 1 + .2 * n('might');
    s.cut = 1 - (1 - s.cut) * .85 ** n('ward'); s.mpr *= 1 + n('well'); s.ms *= 1 + .15 * n('wind');
    return s;
}
/* 오늘 (한국 시각) */
export const today = (t = Date.now()) => new Date(t + 9 * 3600e3).toISOString().slice(0, 10);
/* 이번 주 월요일 (한국 시각). 서버의 주간 순위와 같은 날 */
export const monday = (t = Date.now()) => { const d = new Date(t + 9 * 3600e3); d.setUTCDate(d.getUTCDate() - (d.getUTCDay() + 6) % 7); return d.toISOString().slice(0, 10); };

/* ───────── 장비 ───────── */
export const SLOTS = { weapon: '무기', shield: '방패', helm: '투구', armor: '갑옷', glove: '장갑', boots: '장화', ring: '반지', amulet: '목걸이' };
const SLOT = Object.keys(SLOTS);
// 이름, 그림, (무기) 공격력·빠르기·닿는 거리·손에 든 모습, (방어구) 방어도. lv는 그 레벨부터 나옴. 저장에 순서를 쓰므로 새것은 늘 뒤에 더할 것
const BASE = {
    weapon: [
        { kind: 'sword', n: '장검', i: 'sword1', look: 'sword', d: [9, 14], sp: 1, reach: 2.4 }, { kind: 'axe', n: '전투 도끼', i: 'axe1', look: 'axe', d: [11, 18], sp: .86, reach: 2.7 }, { kind: 'hammer', n: '전쟁 망치', i: 'hammer1', look: 'hammer', d: [14, 21], sp: .74, reach: 2.4 },
        { kind: 'sword', n: '기사의 검', i: 'sword2', look: 'sword', d: [11, 16], sp: 1, reach: 2.5, lv: 4 }, { kind: 'axe', n: '큰도끼', i: 'axe', look: 'axe', d: [13, 22], sp: .86, reach: 2.8, lv: 4 }, { kind: 'sword', n: '낡은 장검', i: 'sword1', look: 'sword', d: [7, 11], sp: 1, reach: 2.4, lv: 99 }],
    shield: [{ n: '나무 방패', i: 'shield1', a: 14 }, { n: '사자 방패', i: 'shield', a: 22, lv: 4 }],
    helm: [{ n: '쇠모자', i: 'helm1', a: 10 }, { n: '뿔투구', i: 'helm', a: 16, lv: 4 }],
    armor: [{ n: '가죽 갑옷', i: 'armor1', a: 18 }, { n: '쇠가슴받이', i: 'armor', a: 28, lv: 4 }],
    glove: [{ n: '가죽 장갑', i: 'glove1', a: 7 }, { n: '쇠장갑', i: 'glove', a: 11, lv: 4 }],
    boots: [{ n: '가죽 장화', i: 'boots1', a: 7 }, { n: '쇠장화', i: 'boots', a: 11, lv: 4 }],
    ring: [{ n: '은반지', i: 'ring1' }, { n: '홍옥 반지', i: 'ring', lv: 3 }],
    amulet: [{ n: '청동 목걸이', i: 'amulet1' }, { n: '푸른 목걸이', i: 'amulet', lv: 3 }],
};
// 능력: [이름, 뒤에 붙는 말, 1레벨의 낮은 값, 높은 값, 레벨마다 커지는 비율, 앞에 붙는 이름]
export const AFF = {
    ed: ['공격력', '%', 8, 18, .05, '날선'], as: ['공격 속도', '%', 5, 11, .02, '재빠른'], cc: ['치명타 확률', '%', 3, 7, .02, '매서운'], cd: ['치명타 피해', '%', 12, 26, .04, '무자비한'], fire: ['불 피해', '', 2, 5, .2, '불타는'],
    hp: ['생명력', '', 12, 26, .16, '굳건한'], hpr: ['초당 생명력', '', 1, 2, .15, '아무는'], arm: ['방어도', '', 6, 13, .16, '단단한'], mp: ['마나', '', 8, 16, .08, '깊은'], mpr: ['마나 회복', '%', 10, 24, .04, '맑은'],
    ms: ['이동 속도', '%', 5, 10, .01, '날랜'], loh: ['처치하면 생명력', '', 2, 4, .16, '굶주린'], gf: ['금화', '%', 15, 40, .04, '욕심 많은'], s0: ['회오리 베기 피해', '%', 10, 22, .04, '휘도는'], s1: ['불꽃 가르기 피해', '%', 10, 22, .04, '타오르는'], s2: ['도약 강타 피해', '%', 10, 22, .04, '내리찍는'],
    bd: ['불타는 적에게 피해', '%', 8, 18, .03, '그을린'], th: ['때린 적에게 되돌림', '', 4, 8, .2, '가시 돋친'],
};
const POOL = {
    weapon: 'ed as cc cd fire loh s0 s1 s2 bd', shield: 'hp arm hpr mp s2 th', helm: 'hp arm cc mpr s0', armor: 'hp arm hpr loh mp th', glove: 'ed as cc cd arm', boots: 'ms hp arm mpr', ring: 'ed cc cd fire loh gf mpr bd', amulet: 's0 s1 s2 cd mp hp ed bd',
};
// 전설: 싸우는 법이 달라지는 힘. 셈은 blackbell-sim.js. r은 그 지역부터 나옴 (REGIONS의 차례)
export const UNIQ = {
    ember: { slot: 'weapon', n: '잿불의 장검', i: 'sword', look: 'ember', kind: 'sword', d: [13, 19], sp: 1.04, reach: 2.6, aff: ['fire', 's0', 'as'], say: '회오리 베기가 지나간 자리에 불길이 남아요' },
    bell: { slot: 'weapon', n: '종탑의 망치', i: 'hammer2', look: 'hammer', kind: 'hammer', d: [18, 26], sp: .78, reach: 2.6, aff: ['s2', 'cd', 'ed'], say: '도약 강타 뒤에 종소리가 한 번 더 내리쳐요' },
    butcher: { slot: 'weapon', n: '도살자의 큰도끼', i: 'axe', look: 'axe', kind: 'axe', d: [15, 25], sp: .9, reach: 3, aff: ['cc', 'cd', 'loh'], say: '치명타가 둘레의 적에게도 절반만큼 튀어요' },
    frost: { slot: 'weapon', n: '서리 송곳니', i: 'frost', look: 'frost', kind: 'sword', d: [12, 18], sp: 1.08, reach: 2.6, aff: ['as', 'cc', 'ed'], say: '베인 적이 2초 동안 느려져요. 느려진 적에게는 치명타가 더 잘 나요' },
    mace: { slot: 'weapon', n: '새벽별 철퇴', i: 'mace', look: 'mace', kind: 'hammer', d: [17, 24], sp: .82, reach: 2.5, aff: ['ed', 'loh', 'cd'], say: '네 번째로 때릴 때마다 둘레에 빛이 터져요' },
    scythe: { slot: 'weapon', n: '까마귀 큰낫', i: 'scythe', look: 'scythe', kind: 'axe', d: [15, 23], sp: .94, reach: 3.1, aff: ['s0', 'as', 'cc'], say: '회오리 베기가 훨씬 넓게 돌아요' },
    crow: { slot: 'boots', n: '까마귀 장화', i: 'boots2', a: 14, aff: ['ms', 'hp', 'mpr'], say: '구르면 지나온 자리의 적을 베어요' },
    ghost: { slot: 'boots', n: '망령의 장화', i: 'ghost', a: 13, aff: ['ms', 'arm', 'hp'], say: '구르기를 두 번 이어서 할 수 있어요' },
    skull: { slot: 'ring', n: '핏빛 해골 반지', i: 'ring2', aff: ['ed', 'loh', 'cc'], say: '적을 쓰러뜨리면 생명력을 4% 되찾아요' },
    twin: { slot: 'ring', n: '쌍둥이 뱀 반지', i: 'twin', aff: ['mpr', 'cd', 'cc'], say: '기술을 쓸 때 넷에 한 번은 마나가 들지 않아요' },
    greed: { slot: 'ring', n: '욕심쟁이 반지', i: 'greed', aff: ['gf', 'ed', 'loh'], say: '금화를 주우면 4초 동안 피해가 25% 늘어요' },
    eye: { slot: 'amulet', n: '호박 눈 목걸이', i: 'amulet2', aff: ['s1', 'mp', 'cd'], say: '불꽃 가르기가 적을 뚫고 되돌아와요' },
    moon: { slot: 'amulet', n: '초승달 목걸이', i: 'moon', aff: ['hp', 'mp', 's2'], say: '물약을 마시면 둘레의 적이 2초 동안 얼어붙어요' },
    knell: { slot: 'amulet', n: '작은 검은 종', i: 'smallbell', aff: ['ed', 's2', 'hp'], say: '싸우는 동안 12초마다 종이 울려 둘레를 내리쳐요' },
    crack: { slot: 'shield', n: '금이 간 방패', i: 'shield2', a: 28, aff: ['hp', 'arm', 'hpr'], say: '맞으면 다섯에 한 번 불꽃이 터져요' },
    mirror: { slot: 'shield', n: '거울 방패', i: 'mirror', a: 26, aff: ['hp', 'mp', 'arm'], say: '날아온 화살과 구슬을 절반은 되돌려 보내요' },
    dome: { slot: 'helm', n: '대성당의 투구', i: 'helm2', a: 20, aff: ['hp', 'arm', 'cc'], say: '물약을 마시면 3초 동안 다치지 않아요' },
    antler: { slot: 'helm', n: '사슴뿔 투구', i: 'antler', a: 18, aff: ['mpr', 'cc', 'hp'], say: '마나가 절반 넘게 있으면 피해가 20% 늘어요' },
    claw: { slot: 'glove', n: '까마귀 발톱', i: 'glove2', a: 14, aff: ['as', 'cc', 'ed'], say: '때릴 때마다 빨라져요 (열 번까지, 한 번에 3%)' },
    forge: { slot: 'glove', n: '용광로 장갑', i: 'forge', a: 14, aff: ['ed', 'cd', 'as'], say: '칼로 때리면 넷에 한 번 적이 불타요. 불타는 적에게 피해가 30% 늘어요' },
    black: { slot: 'armor', n: '검은 맹세 갑옷', i: 'armor2', a: 36, aff: ['hp', 'arm', 'loh'], say: '생명력이 셋에 하나 아래면 받는 피해가 절반이에요' },
    thorn: { slot: 'armor', n: '가시나무 갑옷', i: 'thorn', a: 33, aff: ['hp', 'th', 'arm'], say: '때린 적이 방어도만큼 되돌려 받아요' },
    trident: { r: 1, slot: 'weapon', n: '밀물의 삼지창', i: 'trident', look: 'trident', kind: 'sword', d: [15, 22], sp: .98, reach: 3.1, aff: ['as', 's1', 'ed'], say: '세 번째 칼마다 물결이 밀려 나가 적을 꿰뚫고 밀쳐요' },
    shell: { r: 1, slot: 'shield', n: '게딱지 방패', i: 'shell', a: 29, aff: ['arm', 'hp', 'th'], say: '걷지 않고 버티는 동안 받는 피해가 30% 줄어요' },
    pearl: { r: 1, slot: 'ring', n: '깊은 물의 진주', i: 'pearl', aff: ['mpr', 'ed', 'cc'], say: '기술을 쓸 때마다 둘레에 물결이 터져 적이 느려져요' },
    rime: { r: 2, slot: 'weapon', n: '성주의 얼음 대검', i: 'rime', look: 'icesw', kind: 'axe', d: [20, 31], sp: .76, reach: 3.1, aff: ['ed', 's2', 'cd'], say: '도약 강타를 내리찍으면 앞으로 얼음 가시가 줄지어 솟아요' },
    wolf: { r: 2, slot: 'boots', n: '흰 늑대 장화', i: 'wolf', a: 15, aff: ['ms', 'hp', 'arm'], say: '구른 뒤 3초 동안 걸음과 칼이 20% 빨라져요' },
    hearth: { r: 2, slot: 'amulet', n: '꺼지지 않는 불씨', i: 'hearth', aff: ['bd', 'hp', 's1'], say: '찬 기운이 쌓이지 않고, 가까이 온 적이 조금씩 불타요' },
    clap: { r: 3, slot: 'weapon', n: '주인의 종추', i: 'clap', look: 'clap', kind: 'hammer', d: [23, 34], sp: .78, reach: 2.7, aff: ['cc', 'cd', 'ed'], say: '치명타가 나면 종이 울려 둘레의 적이 잠시 멎어요' },
    step: { r: 3, slot: 'boots', n: '잿불 걸음', i: 'step', a: 16, aff: ['ms', 'arm', 'hp'], say: '용암과 바닥의 불에 다치지 않고, 그 위에 서 있으면 피해가 30% 늘어요' },
    molten: { r: 3, slot: 'armor', n: '쇳물 심장', i: 'molten', a: 38, aff: ['hp', 'arm', 'th'], say: '열 번 맞을 때마다 쇳물이 터져 둘레를 태우고 생명력을 8% 되찾아요' },
};
let nextId = 1;
const fresh = () => nextId++;
const roll = (r, k, lv, top = 0) => { const [, , a, b, g] = AFF[k]; return Math.max(1, Math.round((a + (b - a) * (top + (1 - top) * r())) * (1 + g * (lv - 1)))); };
const baseOf = it => it.u ? UNIQ[it.u] : BASE[it.slot][it.b];
/* 저장한 것(slot·b 또는 u·lv·q·aff)에서 이름·그림·공격력을 채움 */
function dress(it) {
    const b = baseOf(it), g = (1 + .15 * (it.lv - 1)) * it.q / 100;
    it.n = (it.aff.length && !it.u ? AFF[it.aff[0][0]][5] + ' ' : '') + b.n;
    it.i = b.i;
    if (b.d) Object.assign(it, { min: Math.round(b.d[0] * g), max: Math.round(b.d[1] * g), sp: b.sp, reach: b.reach, look: b.look, kind: b.kind });
    if (b.a) it.arm = Math.round(b.a * g);
    return it;
}
/* deep: 지금 있는 지역. 그 지역의 전설이 더 자주 나옴. own: 꼭 그 지역의 전설로. luck: 전설이 나올 확률에 곱하는 값 */
export function makeItem(r, lv, { rar, slot, uniq, most = 3, deep = 0, own = 0, luck = 1 } = {}) {
    if (rar == null) { const q = r(); rar = Math.min(most, q < .02 * luck ? 3 : q < .17 ? 2 : q < .62 ? 1 : 0); }
    if (rar === 3 && !uniq) {
        const all = Object.keys(UNIQ).filter(k => (!slot || UNIQ[k].slot === slot) && (UNIQ[k].r || 0) <= deep), here = deep ? all.filter(k => UNIQ[k].r === deep) : [];
        uniq = pick(r, here.length && (own || r() < .35) ? here : all);
    }
    if (uniq) return dress({ id: fresh(), slot: UNIQ[uniq].slot, u: uniq, b: 0, rar: 3, lv, q: 100, up: 0, re: 0, aff: UNIQ[uniq].aff.map(k => [k, roll(r, k, lv, .5)]) });
    slot = slot || pick(r, ['weapon', 'weapon', 'weapon', 'shield', 'helm', 'armor', 'glove', 'boots', 'ring', 'amulet']);
    if (!rar && (slot === 'ring' || slot === 'amulet')) rar = 1;                    // 장신구는 능력이 없으면 쓸모가 없음
    const can = BASE[slot].map((b, i) => i).filter(i => (BASE[slot][i].lv || 1) <= Math.min(lv, 98)), b = pick(r, can), keys = POOL[slot].split(' '), aff = [];
    for (let n = [0, 1 + (r() < .5), 3 + (r() < .35)][rar]; n > 0 && keys.length; n--) { const k = keys.splice(r() * keys.length | 0, 1)[0]; aff.push([k, roll(r, k, lv)]); }
    return dress({ id: fresh(), slot, b, rar, lv, q: Math.round(92 + 16 * r()), up: 0, re: 0, aff });
}
/* 저장하는 모양: [칸, 전설 이름 또는 바탕 번호, 등급, 레벨, 품질, 벼린 단계, 새긴 횟수, 잠금, 능력, 값, 능력, 값…] */
export const pack = it => it ? [SLOT.indexOf(it.slot), it.u || it.b, it.rar, it.lv, it.q, it.up, it.re, it.lock ? 1 : 0, ...it.aff.flat()] : 0;
export function unpack(a) {
    if (!Array.isArray(a)) return null;
    const [s, b, rar, lv, q, up, re, lock, ...f] = a, slot = SLOT[s], u = typeof b === 'string' ? b : '', aff = [];
    for (let i = 0; i + 1 < f.length; i += 2) if (AFF[f[i]]) aff.push([f[i], f[i + 1]]);
    if (!slot || (u ? !UNIQ[u] : !BASE[slot][b])) return null;
    return dress({ id: fresh(), slot, u, b: u ? 0 : b, rar, lv, q, up, re, lock: !!lock, aff });
}
export const startGear = () => ({ weapon: dress({ id: fresh(), slot: 'weapon', b: 5, rar: 0, lv: 1, q: 100, up: 0, re: 0, aff: [] }) });
export const upped = (v, it) => Math.round(v * (1 + .08 * (it.up || 0)));

/* ───────── 값 ───────── */
export const priceOf = it => Math.round((4 + it.lv * 3) * [1, 2.5, 6, 18][it.rar] * (1 + .5 * (it.up || 0)));      // 상인에게 팔 때
export const breakOf = it => Math.max(1, Math.round(priceOf(it) * .4));                                              // 던전에서 부술 때
export const costOf = it => Math.round((14 + it.lv * 9) * [1, 2.6, 6.5, 24][it.rar]);                                // 상인에게서 살 때
export const forgeCost = it => Math.round((25 + it.lv * 10) * (1 + (it.up || 0)) * [1, 1.2, 1.6, 2][it.rar]);
export const carveCost = it => Math.round((40 + it.lv * 14) * (1 + .4 * (it.re || 0)) * [1, 1, 1.4, 2][it.rar]);
export const luckCost = lv => 60 + lv * 25;                                                                          // 수수께끼 장비
export const FLASK = [150, 450, 1200];                                                                               // 물약 주머니 늘리기
export const resetCost = lv => 40 * lv;                                                                              // 기술 다시 찍기
/* 능력 하나를 다른 것으로 다시 새김 (이미 붙은 것과 겹치지 않게) */
export function carve(r, it, i) {
    const has = it.aff.map(a => a[0]), keys = POOL[it.slot].split(' ').filter(k => !has.includes(k));
    if (!it.aff[i] || !keys.length) return;
    const k = pick(r, keys);
    it.aff[i] = [k, roll(r, k, it.lv, it.u ? .5 : .15)];
    it.re = (it.re || 0) + 1;
    dress(it);
}
/* 상인의 물건 여섯. 층을 나설 때마다 새로 */
export const makeShop = (r, lv) => ['weapon', 'armor', ...Array.from({ length: 4 }, () => undefined)].map((slot, i) => makeItem(r, lv, { slot, rar: r() < (i === 5 ? .7 : .22) ? 2 : 1 }));
/* 수수께끼 장비: 무엇이 나올지 모름 */
export const makeLuck = (r, lv, deep = 0) => { const q = r(); return makeItem(r, lv, { rar: q < .06 ? 3 : q < .4 ? 2 : 1, deep }); };

/* ───────── 기술 나무 ─────────
   세 갈래에 다섯씩. need는 그 갈래에 찍은 점수가 이만큼일 때 열림. at(단계)는 그 단계의 힘을 적은 글 */
const pc = v => `${Math.round(v * 100)}%`;
export const SKILLS = [
    { k: 'spin', n: '회오리 베기', max: 5, mp: 18, cd: 0, say: '돌면서 둘레의 적을 거듭 베어요', at: r => `한 번에 공격력의 ${pc(POW.spin(r))}${r >= 3 ? ', 더 오래 돌아요' : ''}` },
    { k: 'pull', n: '빨아들이기', max: 3, say: '회오리가 둘레의 적을 가운데로 끌어당겨요', at: r => `끄는 힘 ${['', '약함', '보통', '강함'][r]}, 회오리 피해 +${r * 8}%` },
    { k: 'heat', n: '싸움의 열기', max: 5, say: '칼이 빨라지고 급소를 잘 찾아요', at: r => `공격 속도 +${r * 4}%, 치명타 확률 +${r * 3}%` },
    { k: 'shadow', n: '그림자 걸음', max: 3, say: '구른 뒤 2초 안의 첫 칼이 매서워져요', at: r => `첫 칼의 피해 ${1.5 + r * .5}배` },
    { k: 'storm', n: '칼날 폭풍', max: 1, top: 1, say: '회오리가 끝나면 칼날이 떨어져 나가 혼자 돌며 적을 쫓아요', at: () => '4초 동안, 회오리 피해의 60%' },
    { k: 'wave', n: '불꽃 가르기', max: 5, mp: 14, cd: 0, say: '앞으로 불꽃 칼날을 날려 적을 꿰뚫어요', at: r => `공격력의 ${pc(POW.wave(r))}${r >= 2 ? ', 맞은 적이 3초 동안 불타요' : ''}` },
    { k: 'spread', n: '번지는 불', max: 3, say: '불타던 적이 쓰러지면 둘레로 불이 옮겨붙어요', at: r => `${(2.4 + r * .6).toFixed(1)}m 안으로, 불타는 피해 +${r * 20}%` },
    { k: 'tri', n: '세 갈래 불', max: 3, say: '불꽃 칼날이 세 갈래로 나가요', at: r => `한 갈래의 피해 ${45 + r * 15}%` },
    { k: 'cinder', n: '불씨 갑옷', max: 3, say: '나를 때린 적이 불타요', at: r => `불타는 적에게 받는 피해 -${r * 8}%` },
    { k: 'phoenix', n: '불새', max: 1, top: 1, say: '쓰러져도 불새가 되어 되살아나요', at: () => '층마다 한 번, 생명력의 절반으로' },
    { k: 'leap', n: '도약 강타', max: 5, mp: 10, cd: 6, say: '뛰어올라 내리찍어요. 둘레의 적이 잠시 못 움직여요', at: r => `공격력의 ${pc(POW.leap(r))}${r >= 3 ? ', 더 자주 뛰어요' : ''}` },
    { k: 'quake', n: '땅울림', max: 3, say: '떨어진 자리가 갈라져 적이 느려지고 다쳐요', at: r => `${2 + r * .5}초 동안, 0.5초마다 공격력의 ${20 + r * 10}%` },
    { k: 'skin', n: '강철 피부', max: 5, say: '몸이 단단해져요', at: r => `생명력과 방어도 +${r * 6}%` },
    { k: 'shout', n: '싸움 함성', max: 3, say: '뛰어내리며 지르는 소리에 둘레의 적이 움츠러들어요', at: r => `5초 동안 주는 피해 -${8 + r * 7}%, 받는 피해 +${8 + r * 7}%` },
    { k: 'giant', n: '거인의 힘', max: 1, top: 1, say: '적 스물다섯을 쓰러뜨릴 때마다 거인이 돼요', at: () => '8초 동안 피해 +40%, 받는 피해 -30%' },
];
/* 싸우는 기술 셋의 갈래 (ACTIVE의 차례). 레벨이 되면 하나씩 열리고, 싸우지 않을 때 언제든 바꿈. 고르지 않으면 본디 모습. 셈은 blackbell-sim.js
   i·f: 그림과 그 빛깔(css filter) */
export const FORM_LV = [5, 10, 15];
export const FORMS = [
    [{ n: '강철 회오리', i: 'spin', f: 'grayscale(.9) brightness(1.25) contrast(1.1)', say: '도는 동안 받는 피해가 40% 줄고 날아온 화살을 튕겨 내요' }, { n: '불 회오리', i: 'spin', f: 'saturate(1.7) hue-rotate(-14deg)', say: '베인 적이 3초 동안 불타요. 번지는 불과 이어져요' }, { n: '멈추지 않는 회오리', i: 'storm', f: '', say: '누르고 있는 동안 계속 돌아요. 걸음은 조금 느려지고 마나가 줄어들어요' }],
    [{ n: '큰 불덩이', i: 'wave', f: 'saturate(1.5)', say: '느리게 날아가 크게 터져요' }, { n: '불기둥', i: 'phoenix', f: '', say: '고른 자리에 불기둥이 솟아요' }, { n: '불꽃 걸음', i: 'tri', f: '', say: '구르면 지나온 자리가 타올라요' }],
    [{ n: '지진', i: 'quake', f: '', say: '앞으로 땅이 길게 갈라져요' }, { n: '세 번 뛰기', i: 'leap', f: 'hue-rotate(160deg)', say: '2초 안에 두 번 더 뛸 수 있어요' }, { n: '사슬 낚아채기', i: 'pull', f: 'grayscale(.8) brightness(1.2)', say: '멀리 있는 적을 끌어와 내리쳐요' }],
];
/* 지금 쓰는 갈래: 0이면 본디 모습, 1~3 */
export const formOf = (h, i) => { const f = h.form[i]; return f && h.lv >= FORM_LV[f - 1] ? f : 0; };
export const BRANCH = ['칼바람', '불꽃', '강철'], NEED = [0, 2, 4, 6, 9];
export const SK = Object.fromEntries(SKILLS.map((s, i) => [s.k, i])), ACTIVE = [SK.spin, SK.wave, SK.leap];
export const POW = { spin: r => .75 * (1 + .2 * (r - 1)), wave: r => 1.7 * (1 + .2 * (r - 1)), leap: r => 2.6 * (1 + .2 * (r - 1)) };
export const newRank = () => SKILLS.map((_, i) => ACTIVE.includes(i) ? 1 : 0);
export const spent = rank => rank.reduce((a, b) => a + b, 0) - 3;                       // 처음부터 있는 셋은 빼고
export const leftOf = h => h.lv - 1 - spent(h.rank);
export const inBranch = (rank, b) => rank.slice(b * 5, b * 5 + 5).reduce((a, c) => a + c, 0);
/* 찍을 수 있는지: '' 됨, 'max' 다 찍음, 'sp' 점수 없음, 'need' 갈래 점수가 모자람 */
export function canRank(h, i) {
    if (h.rank[i] >= SKILLS[i].max) return 'max';
    if (inBranch(h.rank, i / 5 | 0) < NEED[i % 5]) return 'need';
    return leftOf(h) < 1 ? 'sp' : '';
}
export const xpNeed = lv => Math.round(lv < 12 ? 60 * Math.pow(1.38, lv - 1) : 60 * Math.pow(1.38, 11) * Math.pow(1.2, lv - 12));

/* ───────── 주인공 ───────── */
export const freshHero = () => ({ lv: 1, xp: 0, gold: 0, rank: newRank(), gear: startGear(), bag: [], stash: [], far: 1, flask: 0, shop: [], tips: {}, kills: 0, wins: 0, deep: 0, week: null, form: [0, 0, 0], bell: 0, codex: [], top: 0, tfar: 1, quest: null });
/* ───────── 전설 도감 ─────────
   한 번이라도 손에 넣은 전설 h.codex. 다섯 가지마다 생명력과 공격력이 2%씩 늘어남 */
export const SET = 5, SET_UP = .02, setsOf = h => Math.floor(h.codex.length / SET);
export const note = (h, it) => { if (!it.u || h.codex.includes(it.u)) return false; h.codex.push(it.u); return true; };
export function statsOf(h) {
    const s = { ed: 0, as: 0, cc: 5, cd: 50, fire: 0, hp: 0, hpr: .6, arm: 8, mp: 0, mpr: 0, ms: 0, loh: 0, gf: 0, s0: 0, s1: 0, s2: 0, bd: 0, th: 0 }, u = new Set(), w = h.gear.weapon, R = h.rank;
    for (const it of Object.values(h.gear)) if (it) { for (const [k, v] of it.aff) s[k] += v; if (it.arm) s.arm += upped(it.arm, it); if (it.u) u.add(it.u); }
    const lv = h.lv, st = R[SK.skin] * .06, heat = R[SK.heat], book = 1 + SET_UP * setsOf(h), grow = (1 + .07 * (lv - 1)) * book;
    const o = { u, look: w ? w.look : 'sword', kind: w ? w.kind : 'sword', reach: w ? w.reach : 2.2 };
    o.min = (w ? upped(w.min, w) : 3) * grow * (1 + s.ed / 100) + s.fire;
    o.max = (w ? upped(w.max, w) : 5) * grow * (1 + s.ed / 100) + s.fire;
    o.as = (w ? w.sp : 1) * (1 + (s.as + heat * 4) / 100);
    o.cc = Math.min(75, s.cc + heat * 3) / 100;
    o.cd = 1 + s.cd / 100;
    o.hp = Math.round((120 + 12 * (lv - 1) + s.hp) * (1 + st) * book);
    o.arm = Math.round(s.arm * (1 + st));
    o.hpr = s.hpr; o.mp = 60 + 4 * (lv - 1) + s.mp; o.mpr = 3.2 * (1 + s.mpr / 100);
    o.ms = 4.7 * (1 + Math.min(40, s.ms) / 100); o.loh = s.loh; o.gf = 1 + s.gf / 100; o.bd = 1 + s.bd / 100; o.th = s.th;
    o.cut = o.arm / (o.arm + 70 + 14 * lv);
    o.sk = [0, 1, 2].map(i => 1 + s['s' + i] / 100);
    // 전투력: 때리는 힘과 버티는 힘을 하나로 (장비를 견줄 때 씀)
    const dps = (o.min + o.max) / 2 * o.as * (1 + o.cc * (o.cd - 1)) * (1 + (s.s0 + s.s1 + s.s2) / 100 * .25) * (1 + s.bd / 100 * .3) * (1 + u.size * .06), ehp = o.hp / (1 - o.cut) * (1 + (s.loh + s.hpr * 3) / 100) * (1 + s.ms / 220) * (1 + s.th / 260);
    o.dps = dps;
    o.power = Math.round(Math.sqrt(dps * ehp) * 1.4 + s.mp * .15 + s.mpr * .12);
    return o;
}
/* 이 장비로 바꾸면 전투력이 얼마나 달라지는지 */
export const gain = (h, it) => statsOf({ ...h, gear: { ...h.gear, [it.slot]: it } }).power - statsOf(h).power;

/* ───────── 저장하는 모양 (서버 blackbell.py가 같은 이름을 봄) ─────────
   deep: 나락에서 내려가 본 가장 깊은 곳, week: [그 주의 월요일, 그 주에 가장 깊이 간 곳, 그때 레벨]
   form: 기술 갈래, bell: 종이 찬 만큼(저장은 0~100), codex: 전설 도감, top·tfar: 시련, quest: [날, [[의뢰, 지역, 한 만큼, 받았는지]…], 상자를 받았는지] */
export const packHero = h => ({ v: 1, lv: h.lv, xp: Math.round(h.xp), gold: h.gold, rank: h.rank, gear: Object.fromEntries(Object.entries(h.gear).filter(([, it]) => it).map(([k, it]) => [k, pack(it)])), bag: h.bag.map(pack), stash: h.stash.map(pack), shop: h.shop.map(pack), far: h.far, flask: h.flask, tips: h.tips, kills: h.kills, wins: h.wins, deep: h.deep, week: h.week, form: h.form, bell: Math.round(h.bell * 100), codex: h.codex, top: h.top, tfar: h.tfar, quest: h.quest && [h.quest.d, h.quest.q, h.quest.box] });
export function unpackHero(d) {
    if (!d || d.v !== 1 || !Array.isArray(d.rank)) return null;
    const list = a => (Array.isArray(a) ? a : []).map(unpack).filter(Boolean), gear = {};
    for (const [k, a] of Object.entries(d.gear || {})) { const it = unpack(a); if (it && it.slot === k) gear[k] = it; }
    const far = d.far || 1, h = { ...freshHero(), lv: d.lv, xp: d.xp, gold: d.gold, rank: SKILLS.map((_, i) => d.rank[i] || 0), gear, bag: list(d.bag), stash: list(d.stash), shop: list(d.shop), far, flask: d.flask || 0, tips: d.tips || {}, kills: d.kills || 0, wins: d.wins || 0, deep: d.deep || 0, week: Array.isArray(d.week) ? d.week : null,
        form: [0, 1, 2].map(i => Array.isArray(d.form) && FORMS[i][d.form[i] - 1] ? d.form[i] : 0), bell: (d.bell || 0) / 100, codex: (Array.isArray(d.codex) ? d.codex : []).filter(k => UNIQ[k]), top: Math.max(d.top || 0, far > FLOORS.length ? 1 : 0), tfar: d.tfar || 1, quest: Array.isArray(d.quest) ? { d: d.quest[0], q: d.quest[1], box: d.quest[2] } : null };
    for (const it of [...Object.values(gear), ...h.bag, ...h.stash]) note(h, it);      // 도감이 생기기 전에 얻은 것
    return h;
}
