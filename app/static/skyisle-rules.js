// 구름섬 날씨지기: 규칙표 (화면을 만지지 않음). 싸움은 skyisle-sim.js, 길과 자리는 skyisle-roads.js
// 길이의 한 칸은 지도 그림의 두 점 (지도는 384×832칸). 별·조각·점수를 셈하는 값은 서버 skyisle.py와 같아야 함 (tests/test_games_skyisle.py가 견줌)
'use strict';

/* ───────── 날씨(기운) 다섯 ───────── 해 > 눈 > 바람 > 번개 > 비 > 해 */
const SKY = {
    sun: { n: '해', c: '#f08a24', d: '#b95a06', beat: 'snow' },
    snow: { n: '눈', c: '#4fa9dd', d: '#1f6f9e', beat: 'wind' },
    wind: { n: '바람', c: '#35a97c', d: '#14704c', beat: 'bolt' },
    bolt: { n: '번개', c: '#d9a400', d: '#8a6500', beat: 'rain' },
    rain: { n: '비', c: '#3f7fdc', d: '#1c4f9f', beat: 'sun' },
};
const SKIES = Object.keys(SKY);
const STRONG = 1.5, WEAK = .7, BLESS = 1.4;      // 이기는 기운, 지는 기운, 오늘 날씨의 친구
const versus = (a, b) => !a || !b ? 1 : SKY[a].beat === b ? STRONG : SKY[b].beat === a ? WEAK : 1;
const beater = k => SKIES.find(s => SKY[s].beat === k) || null;

/* ───────── 친구 ───────── 같은 친구 둘을 겹치면 다음 모습. 셋째 모습은 두 갈래 가운데 하나
   do: ring 둘레 모두 · beam 센 햇살 · drop 퍼지는 물방울 · chain 이어지는 번개 · strike 벼락 한 방 · shot 멀리 한 발 · slash 칼바람
   r 닿는 거리, cd 쉬는 시간(초), hit 피해 */
const FRIEND = {
    sun: {
        cost: 55, say: '가까이 온 먹구름단 모두에게 햇살을 쏘아요', forms: [
            { n: '햇뭉이', pic: 'sun1', do: 'ring', r: 62, cd: 1.15, hit: 9 },
            { n: '햇갈기', pic: 'sun2', do: 'ring', r: 70, cd: 1.1, hit: 21 }],
        ends: [
            { n: '태양왕', pic: 'sun3', do: 'ring', r: 92, cd: 1.05, hit: 48, d: '햇살이 훨씬 넓게 퍼져요' },
            { n: '노을갈기', pic: 'sun4', do: 'beam', r: 112, cd: 1.5, hit: 92, count: 3, burn: .5, d: '멀리 있는 셋을 태워서 3초 동안 더 아프게 해요' }],
    },
    rain: {
        cost: 55, say: '물방울이 퍼지며 느리게 만들어요', forms: [
            { n: '빗달팽', pic: 'rain1', do: 'drop', r: 96, cd: 1.35, hit: 10, area: 28, slow: .3 },
            { n: '소낙달팽', pic: 'rain2', do: 'drop', r: 104, cd: 1.3, hit: 23, area: 32, slow: .36 }],
        ends: [
            { n: '폭포달팽', pic: 'rain3', do: 'drop', r: 114, cd: 1.35, hit: 66, area: 56, slow: .4, d: '커다란 물벼락이 한꺼번에 덮쳐요' },
            { n: '이슬달팽', pic: 'rain4', do: 'drop', r: 114, cd: 1.1, hit: 36, area: 42, slow: .6, soak: .3, d: '아주 느려지고, 젖은 동안 30% 더 아파해요' }],
    },
    bolt: {
        cost: 60, say: '번개가 옆으로 이어져요', forms: [
            { n: '찌릿염', pic: 'bolt1', do: 'chain', r: 90, cd: 1.2, hit: 12, count: 2 },
            { n: '번쩍염', pic: 'bolt2', do: 'chain', r: 98, cd: 1.15, hit: 26, count: 3 }],
        ends: [
            { n: '벼락염', pic: 'bolt3', do: 'strike', r: 122, cd: 2.1, hit: 235, stun: .8, d: '벼락 한 방이 아주 세고, 맞으면 잠깐 멈춰요' },
            { n: '우레염', pic: 'bolt4', do: 'chain', r: 108, cd: 1.1, hit: 46, count: 7, d: '번개가 일곱까지 이어져요' }],
    },
    snow: {
        cost: 60, say: '멀리 있는 튼튼한 적부터 맞혀요', forms: [
            { n: '눈부엉', pic: 'snow1', do: 'shot', r: 138, cd: 1.9, hit: 27 },
            { n: '서리부엉', pic: 'snow2', do: 'shot', r: 150, cd: 1.8, hit: 60 }],
        ends: [
            { n: '얼음부엉', pic: 'snow3', do: 'shot', r: 168, cd: 1.6, hit: 134, stun: 1.1, every: 3, d: '세 번에 한 번 꽁꽁 얼려요' },
            { n: '눈꽃부엉', pic: 'snow4', do: 'shot', r: 160, cd: 1.6, hit: 104, area: 46, d: '맞은 자리에서 눈꽃이 터져 둘레도 다쳐요' }],
    },
    wind: {
        cost: 50, say: '아주 빠르게 칼바람을 날려요', forms: [
            { n: '휘담비', pic: 'wind1', do: 'slash', r: 82, cd: .5, hit: 7.4 },
            { n: '돌개담비', pic: 'wind2', do: 'slash', r: 90, cd: .46, hit: 15.4 }],
        ends: [
            { n: '회오리담비', pic: 'wind3', do: 'slash', r: 98, cd: .42, hit: 30, push: 34, every: 11, d: '가끔 회오리를 일으켜 뒤로 날려 보내요' },
            { n: '산들담비', pic: 'wind4', do: 'slash', r: 98, cd: .5, hit: 25, cheer: .3, d: '가까이 있는 친구들이 30% 빨라져요' }],
    },
};
const KINDS = Object.keys(FRIEND);
const CHEER_R = 92;                                  // 산들담비가 북돋는 거리
const formOf = (k, stage, end) => stage < 2 ? FRIEND[k].forms[stage] : FRIEND[k].ends[end];
const REROLL = 10, BACK = .6;                        // 다시 뽑기 값, 보낼 때 돌려받는 몫
const worth = (k, stage) => Math.round(FRIEND[k].cost * 2 ** stage * BACK);

/* ───────── 먹구름단 ───────── hp·v(1초에 가는 칸)·pay(빗방울)·bite(샘을 다치게 하는 만큼)·h(키) */
const FOE = {
    cloud: { n: '심술구름', hp: 1, v: 27, pay: 4, bite: 1, h: 36, d: '느릿느릿 걸어와요' },
    spark: { n: '찌직벌레', sky: 'bolt', hp: .5, v: 50, pay: 3, bite: 1, h: 29, d: '작고 아주 빨라요' },
    fog: { n: '안개도둑', sky: 'wind', hp: 1.15, v: 28, pay: 5, bite: 1, h: 42, d: '가끔 안개가 되어 맞지 않아요' },
    hail: { n: '우박게', sky: 'snow', hp: 2.1, v: 20, pay: 7, bite: 2, h: 40, armor: .3, d: '껍데기가 단단해서 약한 공격은 튕겨요' },
    frog: { n: '웅덩이개굴', sky: 'rain', hp: 1.15, v: 0, pay: 5, bite: 1, h: 38, d: '껑충껑충 뛰어와요' },
    parasol: { n: '땡볕버섯', sky: 'sun', hp: 1.7, v: 22, pay: 7, bite: 1, h: 45, d: '둘레의 먹구름단을 낫게 해요' },
    stack: { n: '겹구름', hp: 2.7, v: 19, pay: 6, bite: 2, h: 58, d: '쓰러지면 심술구름 셋으로 갈라져요' },
    whale: { n: '폭풍고래', sky: 'bolt', boss: true, hp: 20, v: 13, pay: 60, bite: 10, h: 104, d: '천둥을 울려 친구들을 깜짝 놀라게 해요' },
    turtle: { n: '장마거북', sky: 'rain', boss: true, hp: 26, v: 12, pay: 80, bite: 10, h: 104, d: '껍데기에 숨었다가 웅덩이개굴을 불러요' },
};
const CHIEF = { hp: 5, v: .8, pay: 6, bite: 4, z: 1.55 };      // 우두머리: 보통보다 크고 튼튼함

/* ───────── 판 ───────── 무리 하나는 '날씨 적수 적수…'. 날씨 S해 R비 B번개 N눈 W바람,
   적 c심술구름 k찌직벌레 f안개도둑 h우박게 g웅덩이개굴 p땡볕버섯 t겹구름 X폭풍고래 Y장마거북, 대문자 앞의 !는 우두머리
   hp: 심술구름 한 마리의 힘, up: 무리마다 세지는 만큼, team: 부를 수 있는 친구 */
const LETTER = { c: 'cloud', k: 'spark', f: 'fog', h: 'hail', g: 'frog', p: 'parasol', t: 'stack', X: 'whale', Y: 'turtle' };
const WX = { S: 'sun', R: 'rain', B: 'bolt', N: 'snow', W: 'wind' };
const T3 = ['sun', 'rain', 'wind'], T4 = [...T3, 'bolt'], T5 = [...T4, 'snow'];
const STAGES = [
    { map: 'm1', n: '첫 바람 언덕', team: T3, gold: 170, hp: 84, up: 1.15, waves: ['S c5', 'W c7', 'R c5 k4', 'S c8 k4', 'W k10', 'R c8 !c1'] },
    { map: 'm1', n: '꽃구름 길', team: T4, gold: 170, hp: 120, up: 1.15, waves: ['W c7', 'R k8', 'B c6 f3', 'S f6', 'W c8 k6', 'B f5 k6', 'R c8 !f1'] },
    { map: 'm1', n: '우박 고개', team: T5, gold: 180, hp: 165, up: 1.155, waves: ['S c8', 'N c4 h2', 'B k12', 'W f6 c4', 'S h5', 'R c8 k8', 'N f5 h3', 'S c6 !h1'] },
    { map: 'm2', n: '풍차 마을', team: T5, gold: 200, hp: 215, up: 1.15, waves: ['W c10', 'R k12', 'S h5', 'B f8', 'N c8 t1', 'R k10 c6', 'S h4 f5', 'W t3 k6', 'B c8 !k2'] },
    { map: 'm2', n: '갈림길 소동', team: T5, gold: 200, hp: 240, up: 1.15, waves: ['B c10 k4', 'S h6', 'W f8', 'R t3', 'N k16', 'S h5 c6', 'B f8 k6', 'R t4', 'W h5 f5', 'N t2 !h1 !f1'] },
    { map: 'm2', n: '폭풍고래의 밤', team: T5, gold: 210, hp: 262, up: 1.14, waves: ['R c12', 'S h6 k6', 'B f10', 'W k18', 'N t4', 'R c10 h4', 'S h8', 'B f8 t2', 'W k14 !k2', 'N t4 h4', 'R f8 k10', 'W c6 X1'] },
    { map: 'm3', n: '빗소리 숲길', team: T5, gold: 220, vines: 2, hp: 262, up: 1.125, waves: ['R c10', 'B g6', 'R k14', 'S h6', 'B g8 c5', 'R f9', 'N t4', 'B g8 k8', 'S h6 f5', 'R g6 !g1'] },
    { map: 'm3', n: '우산잎 그늘', team: T5, gold: 220, vines: 2, hp: 290, up: 1.12, waves: ['R g7', 'S c8 h3', 'R p4 c6', 'B k16', 'N t4', 'R p5 g5', 'W f10', 'S h8', 'R p5 t2', 'B g10', 'R p4 !t1'] },
    { map: 'm3', n: '버섯 등불', team: T5, gold: 230, vines: 3, hp: 300, up: 1.112, waves: ['B g8', 'R p5', 'S h7', 'W k15', 'R p5 f5', 'N t5', 'B g10 k6', 'R p6 h4', 'W f12', 'S h6 t3', 'B g12', 'R c8 p3 !p1'] },
    { map: 'm4', n: '폭포 가는 길', team: T5, gold: 240, vines: 2, hp: 455, up: 1.135, waves: ['R c14', 'W k18', 'B g10', 'S h8', 'R p7', 'N t6', 'W f12', 'R p5 g8', 'S h8 c8', 'B k22', 'R t5 p4', 'N h6 !h2'] },
    { map: 'm4', n: '젖은 돌계단', team: T5, gold: 240, vines: 3, hp: 450, up: 1.13, waves: ['B g9', 'S h8', 'R p7 c6', 'W f12', 'N t6', 'B k24', 'R p8', 'S h9 g5', 'W f12 k8', 'R t7', 'B g14', 'S h8 p5', 'N t5 !t1 !f2'] },
    { map: 'm4', n: '장마거북의 연못', team: T5, gold: 250, vines: 3, hp: 490, up: 1.125, waves: ['R c16', 'B g10', 'S h9', 'W k24', 'R p8', 'N t7', 'W f14', 'B g12 k8', 'S h10', 'R p8 t3', 'W k20 !k3', 'N t8', 'B f12 g8', 'S h8 p3 !p1', 'R g8 Y1'] },
];
const REGION = [
    { n: '구름 들판', d: '하늘에 뜬 풀밭이에요. 길이 갈라졌다 다시 만나요.', from: 0, to: 6 },
    { n: '비 오는 숲', d: '비가 자주 와요. 덩굴이 자리를 막고 있어요.', from: 6, to: 12 },
];
const SOON = ['번개 봉우리', '눈꽃 고원', '폭풍의 눈'];
const VINE = 40;                                     // 덩굴을 걷는 값
/* '무리 글' → { sky, list: [{ k, n, chief }] } */
const waveOf = s => { const [w, ...l] = s.split(' '); return { sky: WX[w], list: l.map(x => { const chief = x[0] === '!', y = chief ? x.slice(1) : x; return { k: LETTER[y[0]], n: +y.slice(1), chief }; }) }; };
const powerOf = (stage, w) => STAGES[stage].hp * STAGES[stage].up ** w;

/* ───────── 섬 가꾸기 ───────── 무지개 조각으로 넷을 네 단계까지 */
const COST = [50, 110, 200, 320];
const ISLE = {
    spring: { n: '무지개 샘', pic: 'h-spring', up: ['샘의 힘 +3', '샘의 힘 +6', '샘의 힘 +9', '샘의 힘 +12'] },
    jar: { n: '빗물 항아리', pic: 'h-jar', up: ['시작할 때 빗방울 +20', '시작할 때 빗방울 +40', '시작할 때 빗방울 +60', '시작할 때 빗방울 +80'] },
    nest: { n: '친구 둥지', pic: 'h-nest', up: ['친구들 힘 +5%', '친구들 힘 +10%', '친구들 힘 +15%', '친구들 힘 +20%'] },
    kite: { n: '연 공방', pic: 'h-kite', up: ['하늬 힘 +30%, 연을 더 자주', '하늬 힘 +60%, 연을 더 자주', '하늬 힘 +90%, 연을 더 자주', '하늬 힘 +120%, 연을 더 자주'] },
    bell: { n: '날씨 종', pic: 'h-bell', up: ['날씨 부르기 한 판에 2번', '날씨 부르기 한 판에 3번', '부른 날씨의 친구가 더 세져요', '날씨 부르기 한 판에 4번'] },
};
const NOISLE = { spring: 0, jar: 0, nest: 0, kite: 0, bell: 0 };
const SPRING = 20;
const springOf = isle => SPRING + isle.spring * 3;
const callsOf = isle => [1, 2, 3, 3, 4][isle.bell];
const blessOf = (isle, called) => BLESS + (called && isle.bell >= 3 ? .2 : 0);
const HERO = { v: 92, r: 62, cd: .6, hit: .32, skill: 26, skillR: 84, skillHit: 1.6, lift: 2.2 };      // 하늬 (hit·skillHit는 그 판 심술구름의 처음 힘에 견준 몫)
const skillWait = isle => HERO.skill - isle.kite * 2;

/* ───────── 별·조각·점수 ───────── left: 남은 샘의 몫(0~1), waves: 막아 낸 무리의 수 */
const starsOf = left => left >= .9 ? 3 : left >= .5 ? 2 : 1;
const STAR_PAY = 20;                                 // 처음 딴 별마다
const payOf = (stage, waves, win) => win ? 25 + stage * 4 : waves * 3;
const scoreOf = (stage, waves, left, win) => Math.round((waves * 10 + (win ? 100 + left * 100 : 0)) * (1 + stage * .15));
