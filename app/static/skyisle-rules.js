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

/* ───────── 친구 ───────── 날씨마다 둘. 같은 친구 둘을 겹치면 다음 모습. 셋째 모습은 두 갈래 가운데 하나. from: 이 판이 열리면 함께함 (없으면 판의 team에 처음 나올 때)
   do: ring 둘레 모두 · beam 센 햇살 · drop 퍼지는 물방울 · chain 이어지는 번개 · strike 벼락 한 방 · shot 멀리 한 발 · slash 칼바람
       line 한 줄로 꿰뚫기 · boom 갔다가 돌아오는 부메랑 / 땅으로만 가서 나는 적은 못 맞힘: pool 물웅덩이 · roll 길을 거슬러 구르는 구슬 · hop 뛰어내리기
   r 닿는 거리, cd 쉬는 시간(초), hit 피해 */
const FRIEND = {
    sun: {
        sky: 'sun', cost: 55, say: '가까이 온 먹구름단 모두에게 햇살을 쏘아요', forms: [
            { n: '햇뭉이', pic: 'sun1', do: 'ring', r: 62, cd: 1.15, hit: 9 },
            { n: '햇갈기', pic: 'sun2', do: 'ring', r: 70, cd: 1.1, hit: 21 }],
        ends: [
            { n: '태양왕', pic: 'sun3', do: 'ring', r: 92, cd: 1.05, hit: 48, d: '햇살이 훨씬 넓게 퍼져요' },
            { n: '노을갈기', pic: 'sun4', do: 'beam', r: 112, cd: 1.5, hit: 92, count: 3, burn: .5, d: '멀리 있는 셋을 태워서 3초 동안 더 아프게 해요' }],
    },
    rain: {
        sky: 'rain', cost: 55, say: '물방울이 퍼지며 느리게 만들어요', forms: [
            { n: '빗달팽', pic: 'rain1', do: 'drop', r: 96, cd: 1.35, hit: 10, area: 28, slow: .3 },
            { n: '소낙달팽', pic: 'rain2', do: 'drop', r: 104, cd: 1.3, hit: 23, area: 32, slow: .36 }],
        ends: [
            { n: '폭포달팽', pic: 'rain3', do: 'drop', r: 114, cd: 1.35, hit: 66, area: 56, slow: .4, d: '커다란 물벼락이 한꺼번에 덮쳐요' },
            { n: '이슬달팽', pic: 'rain4', do: 'drop', r: 114, cd: 1.1, hit: 36, area: 42, slow: .6, soak: .3, d: '아주 느려지고, 젖은 동안 30% 더 아파해요' }],
    },
    bolt: {
        sky: 'bolt', cost: 60, say: '번개가 옆으로 이어져요', forms: [
            { n: '찌릿염', pic: 'bolt1', do: 'chain', r: 90, cd: 1.2, hit: 12, count: 2 },
            { n: '번쩍염', pic: 'bolt2', do: 'chain', r: 98, cd: 1.15, hit: 26, count: 3 }],
        ends: [
            { n: '벼락염', pic: 'bolt3', do: 'strike', r: 122, cd: 2.1, hit: 235, stun: .8, d: '벼락 한 방이 아주 세고, 맞으면 잠깐 멈춰요' },
            { n: '우레염', pic: 'bolt4', do: 'chain', r: 108, cd: 1.1, hit: 46, count: 7, d: '번개가 일곱까지 이어져요' }],
    },
    snow: {
        sky: 'snow', heavy: true, cost: 60, say: '멀리 있는 튼튼한 적부터 맞혀요', forms: [
            { n: '눈부엉', pic: 'snow1', do: 'shot', r: 138, cd: 1.9, hit: 27 },
            { n: '서리부엉', pic: 'snow2', do: 'shot', r: 150, cd: 1.8, hit: 60 }],
        ends: [
            { n: '얼음부엉', pic: 'snow3', do: 'shot', r: 168, cd: 1.6, hit: 134, stun: 1.1, every: 3, d: '세 번에 한 번 꽁꽁 얼려요' },
            { n: '눈꽃부엉', pic: 'snow4', do: 'shot', r: 160, cd: 1.6, hit: 104, area: 46, d: '맞은 자리에서 눈꽃이 터져 둘레도 다쳐요' }],
    },
    wind: {
        sky: 'wind', cost: 50, say: '아주 빠르게 칼바람을 날려요', forms: [
            { n: '휘담비', pic: 'wind1', do: 'slash', r: 82, cd: .5, hit: 7.4 },
            { n: '돌개담비', pic: 'wind2', do: 'slash', r: 90, cd: .46, hit: 15.4 }],
        ends: [
            { n: '회오리담비', pic: 'wind3', do: 'slash', r: 98, cd: .42, hit: 30, push: 34, every: 11, d: '가끔 회오리를 일으켜 뒤로 날려 보내요' },
            { n: '산들담비', pic: 'wind4', do: 'slash', r: 98, cd: .5, hit: 25, cheer: .3, d: '가까이 있는 친구들이 30% 빨라져요' }],
    },
    fly: {
        sky: 'bolt', from: 12, cost: 65, say: '번개 구슬이 길을 거슬러 굴러가요', forms: [
            { n: '깜빡반디', pic: 'fly1', do: 'roll', r: 92, cd: 2.2, hit: 17, size: 13, run: 150 },
            { n: '반짝반디', pic: 'fly2', do: 'roll', r: 98, cd: 2.1, hit: 37, size: 15, run: 170 }],
        ends: [
            { n: '천둥반디', pic: 'fly3', do: 'roll', r: 106, cd: 2.2, hit: 92, size: 20, run: 190, burst: 46, d: '커다란 구슬이 끝까지 굴러가서 펑 터져요' },
            { n: '별빛반디', pic: 'fly4', do: 'roll', r: 106, cd: 2.1, hit: 50, size: 15, run: 190, twin: true, stun: .45, d: '별 구슬 둘이 굴러가며 잠깐씩 멈춰 세워요' }],
    },
    quill: {
        sky: 'sun', from: 13, cost: 60, say: '햇살 가시가 한 줄로 꿰뚫어요', forms: [
            { n: '볕도치', pic: 'quill1', do: 'line', r: 100, cd: 1.5, hit: 16, wide: 11 },
            { n: '햇도치', pic: 'quill2', do: 'line', r: 108, cd: 1.45, hit: 35, wide: 12 }],
        ends: [
            { n: '한낮도치', pic: 'quill3', do: 'line', r: 148, cd: 1.5, hit: 98, wide: 15, pierce: true, d: '아주 멀리까지 꿰뚫고, 단단한 껍데기도 소용없어요' },
            { n: '해바라기도치', pic: 'quill4', do: 'line', r: 110, cd: 1.4, hit: 54, wide: 13, rays: 3, d: '햇살 가시가 세 갈래로 퍼져요' }],
    },
    glide: {
        sky: 'wind', from: 15, cost: 55, say: '나뭇잎 부메랑이 갔다가 돌아와요', forms: [
            { n: '살랑다람', pic: 'glide1', do: 'boom', r: 92, cd: 1.3, hit: 8.5 },
            { n: '휘휘다람', pic: 'glide2', do: 'boom', r: 100, cd: 1.25, hit: 18 }],
        ends: [
            { n: '태풍다람', pic: 'glide3', do: 'boom', r: 112, cd: 1.3, hit: 31, rays: 3, d: '부메랑 셋을 한꺼번에 던져요' },
            { n: '보따리다람', pic: 'glide4', do: 'boom', r: 106, cd: 1.15, hit: 34, tip: 2, d: '가까이에서 쓰러진 먹구름단마다 빗방울을 2개 더 모아요' }],
    },
    hare: {
        sky: 'snow', from: 18, cost: 60, say: '쿵 뛰어내려 단단한 껍데기를 깨요', forms: [
            { n: '눈토깽', pic: 'hare1', do: 'hop', r: 80, cd: 2.4, hit: 22, area: 28 },
            { n: '함박토깽', pic: 'hare2', do: 'hop', r: 86, cd: 2.3, hit: 48, area: 32 }],
        ends: [
            { n: '빙하토깽', pic: 'hare3', do: 'hop', r: 92, cd: 2.4, hit: 116, area: 52, stun: .7, d: '아주 넓게 쿵! 맞으면 잠깐 얼어붙어요' },
            { n: '눈보라토깽', pic: 'hare4', do: 'hop', r: 92, cd: 2, hit: 84, area: 42, field: 3, slow: .45, d: '내려앉은 곳에 눈밭이 남아 느려지게 해요' }],
    },
    duck: {
        sky: 'rain', from: 20, cost: 60, say: '길에 물웅덩이를 깔아요', forms: [
            { n: '퐁오리', pic: 'duck1', do: 'pool', r: 88, cd: 2.6, hit: 5, area: 26, last: 3, slow: .15 },
            { n: '비오리', pic: 'duck2', do: 'pool', r: 94, cd: 2.5, hit: 11, area: 30, last: 3.2, slow: .15 }],
        ends: [
            { n: '파도오리', pic: 'duck3', do: 'pool', r: 102, cd: 2.6, hit: 28, area: 42, last: 3.4, slow: .15, push: 20, d: '웅덩이에서 파도가 솟아 뒤로 밀어내요' },
            { n: '안개오리', pic: 'duck4', do: 'pool', r: 102, cd: 2.6, hit: 17, area: 44, last: 5, slow: .35, soak: .25, d: '안개가 오래 남고, 그 안에서는 25% 더 아파해요' }],
    },
};
const KINDS = Object.keys(FRIEND);
const CHEER_R = 92;                                  // 산들담비가 북돋는 거리
const formOf = (k, stage, end) => stage < 2 ? FRIEND[k].forms[stage] : FRIEND[k].ends[end];
const REROLL = 10, BACK = .6;                        // 다시 뽑기 값, 보낼 때 돌려받는 몫
const worth = (k, stage) => Math.round(FRIEND[k].cost * 2 ** stage * BACK);
const skyOf = k => FRIEND[k].sky, hueOf = k => SKY[skyOf(k)].c;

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
    beetle: { n: '방패풍뎅', sky: 'bolt', hp: 1.6, v: 24, pay: 6, bite: 1, h: 42, guard: 4, d: '처음 네 번은 맞아도 끄떡없어요' },
    bat: { n: '회오리박쥐', sky: 'wind', fly: true, hp: .85, v: 38, pay: 4, bite: 1, h: 38, d: '날아다녀서 웅덩이와 구슬, 눈사람을 그냥 지나가요' },
    boar: { n: '천둥멧돼지', sky: 'bolt', boss: true, hp: 25, v: 12, pay: 90, bite: 10, h: 104, d: '발을 구르다가 돌진해요. 그때 멈춰 세우면 그만둬요' },
    ball: { n: '눈덩이굴렁', sky: 'snow', hp: 1.65, v: 17, pay: 6, bite: 2, h: 42, d: '구를수록 빨라지고, 멈춰 세우면 다시 느려져요' },
    jelly: { n: '진눈해파리', sky: 'rain', hp: 1.5, v: 23, pay: 6, bite: 1, h: 46, d: '쓰러지면서 가까운 친구를 꽁꽁 얼려요' },
    mammoth: { n: '눈보라매머드', sky: 'snow', boss: true, hp: 30, v: 11, pay: 110, bite: 10, h: 114, d: '눈보라를 일으켜 친구들을 느리게 해요' },
    mimic: { n: '변덕구름', hp: 1.55, v: 25, pay: 6, bite: 1, h: 42, d: '날씨를 이것저것 바꿔 입어요. 몸에 뜬 날씨를 이기는 친구가 때려야 아파해요' },
    twist: { n: '꼬마태풍', sky: 'wind', hp: 1.35, v: 26, pay: 6, bite: 1, h: 44, d: '둘레의 먹구름단을 휩쓸어 빠르게 해요. 멈춰 세우면 그동안은 괜찮아요' },
    king: { n: '먹구름대왕', boss: true, hp: 38, v: 11.5, pay: 150, bite: 40, h: 122, d: '폭풍의 눈을 가리고, 힘이 줄 때마다 날씨를 바꿔 입어요. 샘에 닿으면 끝이에요' },
};
const CHIEF = { hp: 5, v: .8, pay: 6, bite: 4, z: 1.55 };      // 우두머리: 보통보다 크고 튼튼함

/* ───────── 판 ───────── 무리 하나는 '날씨 적수 적수…'. 날씨 S해 R비 B번개 N눈 W바람,
   적 c심술구름 k찌직벌레 f안개도둑 h우박게 g웅덩이개굴 p땡볕버섯 t겹구름 b방패풍뎅 v회오리박쥐 o눈덩이굴렁 j진눈해파리 m변덕구름 w꼬마태풍, 대장 X폭풍고래 Y장마거북 Z천둥멧돼지 M눈보라매머드 K먹구름대왕. 앞의 !는 우두머리
   hp: 심술구름 한 마리의 힘, up: 무리마다 세지는 만큼, team: 부를 수 있는 친구 (함께할 친구가 다섯을 넘으면 골라서 감), vines·rods: 덩굴·번개 바위의 수, ice: 얼음길, eye: 폭풍의 눈 */
const LETTER = { c: 'cloud', k: 'spark', f: 'fog', h: 'hail', g: 'frog', p: 'parasol', t: 'stack', b: 'beetle', v: 'bat', o: 'ball', j: 'jelly', m: 'mimic', w: 'twist', X: 'whale', Y: 'turtle', Z: 'boar', M: 'mammoth', K: 'king' };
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
    { map: 'm5', n: '번개 오솔길', team: T5, gold: 250, rods: 2, hp: 630, up: 1.125, waves: ['B c14', 'W v6', 'R k18', 'B b4', 'S h8', 'W v8 c6', 'B b6', 'N t5', 'R f10 k8', 'B b6 v6', 'W c10 !b1'] },
    { map: 'm5', n: '보랏빛 벼랑', team: T5, gold: 250, rods: 3, hp: 660, up: 1.125, waves: ['W v8', 'B b5', 'S c14 h3', 'R k22', 'B b6 c6', 'N t6', 'W v12', 'S h9', 'B b8', 'R f10 v6', 'N t5 b4', 'B k16 !v1'] },
    { map: 'm5', n: '벼락 바위 언덕', team: T5, gold: 260, rods: 3, hp: 690, up: 1.125, waves: ['B b6', 'R f12', 'W v10', 'S h9 c6', 'B k24', 'N t7', 'B b9', 'W v12 k8', 'R p7 c8', 'B b8 v6', 'S h10', 'N t6 !b1 !v1'] },
    { map: 'm6', n: '지름길 소동', team: T5, gold: 270, rods: 2, hp: 690, up: 1.12, waves: ['B c14', 'W v9', 'S b6', 'R k22', 'N t6', 'B v8 b4', 'W f12', 'S h10', 'B b9', 'R g12 k6', 'W v14', 'N t6 b4', 'B v8 !b1 !k1'] },
    { map: 'm6', n: '천둥 골짜기', team: T5, gold: 270, rods: 3, hp: 660, up: 1.12, waves: ['W v10', 'B b7', 'R p7', 'S h10', 'B k26', 'N t7', 'W v14', 'B b10', 'R f12 g6', 'S h10 v6', 'N t8', 'B b10 k10', 'W v12 !b2'] },
    { map: 'm6', n: '천둥멧돼지의 산마루', team: T5, gold: 280, rods: 3, hp: 620, up: 1.11, waves: ['B c16', 'W v12', 'B b8', 'S h10', 'R k26', 'N t8', 'B b10 v4', 'W v16', 'R p8 f6', 'S h11', 'B b12', 'N t8 b4', 'W v14 k12', 'R f10 !b1 !v1', 'B b6 Z1'] },
    { map: 'm7', n: '첫눈 들판', team: T5, gold: 380, ice: true, hp: 405, up: 1.11, waves: ['N c16', 'S o4', 'W v10', 'N j7', 'R k24', 'S h10', 'N o8', 'W v12 j4', 'B b10', 'N j10', 'S t8', 'N o8 !j1'] },
    { map: 'm7', n: '얼음 연못', team: T5, gold: 380, ice: true, hp: 400, up: 1.11, waves: ['S o5', 'N j8', 'W f14', 'N h10', 'B k28', 'S o9', 'R j10 g6', 'N t8', 'W v16', 'S o9 h5', 'N j12', 'B b10 c8', 'N o8 !o1'] },
    { map: 'm7', n: '두 갈래 눈길', team: T5, gold: 390, ice: true, hp: 355, up: 1.1, waves: ['N o5', 'R g10', 'S j9', 'W v14', 'N o10 c6', 'B b10', 'S h11', 'N j12 k8', 'R p8 c8', 'W f14 v6', 'N o12', 'S t9', 'R j12 g8', 'N o10 !h1 !j1'] },
    { map: 'm8', n: '고리 얼음길', team: T5, gold: 300, ice: true, hp: 790, up: 1.115, waves: ['N c18', 'S o9', 'N j10', 'W v16', 'B b10', 'N o12', 'R k30', 'S h12', 'N j12 o4', 'W v18', 'N t9', 'S o12', 'R p9 j6', 'N o12 !o2'] },
    { map: 'm8', n: '오로라 골짜기', team: T5, gold: 310, ice: true, hp: 810, up: 1.11, waves: ['S o10', 'W v16', 'N j12', 'B b12', 'R g16', 'N o12 h4', 'W f16', 'S t9', 'N j14', 'B k32', 'N o14', 'R p9 g8', 'W v20', 'S h12 j6', 'N t9 !o1 !j1 !b1'] },
    { map: 'm8', n: '눈보라매머드의 언덕', team: T5, gold: 320, ice: true, hp: 840, up: 1.11, waves: ['N c20', 'S o11', 'W v18', 'N j13', 'B b12', 'R k32', 'N o13 j4', 'S h13', 'W f16 v8', 'N t10', 'B b13 k10', 'R p10 j6', 'N o16', 'S t10 h4', 'W v20 !v1', 'N o8 j6 M1'] },
    { map: 'm9', n: '폭풍의 문', team: T5, gold: 330, eye: true, hp: 1000, up: 1.11, waves: ['W c18', 'B m7', 'S h11', 'W w8 c6', 'R k30', 'N m9', 'W v16', 'S t9', 'B w9 k12', 'R p9', 'N m11 h4', 'W w10 f8', 'S o12', 'B m10 !w1'] },
    { map: 'm9', n: '끊어진 하늘길', team: T5, gold: 330, eye: true, hp: 750, up: 1.11, waves: ['B m9', 'W w8 v6', 'R g16', 'S o11', 'N m11', 'W k34', 'B b12 w3', 'S h12', 'R m12 p3', 'N t9 w3', 'W v18 w4', 'S j13', 'B m14', 'R w12 g8', 'W t8 !m1 !w1'] },
    { map: 'm9', n: '회오리 계단', team: T5, gold: 340, eye: true, hp: 920, up: 1.105, waves: ['W w10', 'N m12', 'S h13', 'B k34 w3', 'R p10 m4', 'W f16 w4', 'N o13', 'S m14', 'B b13 w4', 'R j13', 'W v20 w4', 'N t11', 'S m14 h5', 'B w13 k12', 'R o12 !m2 !w1'] },
    { map: 'm10', n: '소용돌이 섬', team: T5, gold: 350, eye: true, hp: 1350, up: 1.105, waves: ['W c22', 'S m11', 'N w10', 'B h13', 'R k36', 'W m13 w3', 'S o13', 'N j14', 'B b13 w4', 'R p11 g6', 'W v20 w4', 'S m15', 'N t11 w3', 'B f16 m5', 'R h12 !w2 !m1'] },
    { map: 'm10', n: '고요한 한가운데', team: T5, gold: 350, eye: true, hp: 1300, up: 1.105, waves: ['S m12', 'B w11', 'R g18', 'W v20', 'N m14 h4', 'S o14', 'B k36 w4', 'W t11', 'R m15 p3', 'N j15 w4', 'S h15', 'B b15 m4', 'W f18 w5', 'R o14', 'N m16 t3', 'S w14 !m2 !t1'] },
    { map: 'm10', n: '먹구름대왕의 하늘', team: T5, gold: 360, eye: true, hp: 1080, up: 1.1, waves: ['W c24', 'B m13', 'S h14', 'R w12 k10', 'N o14', 'W v22', 'B b14 w4', 'S m15', 'R p12 g8', 'N t11', 'W w14 v6', 'S j16', 'R m17', 'N o14 h6 !o1', 'W t12 w4 !w1', 'B b14 !b1 !m1', 'W m8 w5 K1'] },
];
const REGION = [
    { n: '구름 들판', d: '하늘에 뜬 풀밭이에요. 길이 갈라졌다 다시 만나요.', from: 0, to: 6 },
    { n: '비 오는 숲', d: '비가 자주 와요. 덩굴이 자리를 막고 있어요.', from: 6, to: 12 },
    { n: '번개 봉우리', d: '번개 바위에 선 친구는 30% 빨라져요. 번개 치는 날에는 벼락을 맞아 잠깐 멈추지만, 번개 친구는 더 빨라져요.', from: 12, to: 18 },
    { n: '눈꽃 고원', d: '얼음길에서는 먹구름단이 미끄러져 빨라져요. 해가 뜨면 녹아서 괜찮아요.', from: 18, to: 24 },
    { n: '폭풍의 눈', d: '햇빛이 드는 동그라미 안의 친구는 40% 세져요. 동그라미는 무리마다 옮겨 가고, 다음 자리가 점선으로 보여요.', from: 24, to: 30 },
];
const EYE = { r: 90, more: .4 };                     // 폭풍의 눈: 반지름, 그 안의 친구가 세지는 몫. 자리는 길마다 (skyisle-roads.js의 eyes)
const VINE = 40;                                     // 덩굴을 걷는 값
/* '무리 글' → { sky, list: [{ k, n, chief }] } */
const waveOf = s => { const [w, ...l] = s.split(' '); return { sky: WX[w], list: l.map(x => { const chief = x[0] === '!', y = chief ? x.slice(1) : x; return { k: LETTER[y[0]], n: +y.slice(1), chief }; }) }; };
const foesIn = (S, to = S.waves.length) => [...new Set(S.waves.slice(0, to).flatMap(s => waveOf(s).list.map(o => o.k)))];
const foesOf = stage => foesIn(STAGES[stage]);
const bossOf = stage => foesOf(stage).find(k => FOE[k].boss) || null;

/* ───────── 끝없는 하늘 ───────── 샘이 마를 때까지 몇 무리를 막는지. 주마다 섬과 무리와 선물의 차례가 정해져 있어 온 가족이 같은 하늘에서 겨룸.
   어느 판인지는 숫자(몇째 판) 대신 그 주의 월요일('2026-12-21')로 적음 */
const ENDLESS = { n: '끝없는 하늘', open: 6, long: 200, gift: 5, boss: 10, gold: 260, up: 1.13 };      // open: 이만큼 판을 깨면 열림, long: 무리의 수, gift·boss: 몇 무리마다 선물·대장
const ORDER = ['m4', 'm10', 'm2', 'm6', 'm3', 'm8', 'm5', 'm9', 'm1', 'm7'];      // 주마다 바뀌는 섬의 차례
const LAND = { m1: [250], m2: [195], m3: [165, { vines: 2 }], m4: [260, { vines: 2 }], m5: [245, { rods: 3 }], m6: [290, { rods: 3 }], m7: [150, { ice: true }], m8: [340, { ice: true }], m9: [250, { eye: true }], m10: [390, { eye: true }] };      // [처음 심술구름의 힘, 그 섬의 규칙]
const CROWD = [['c', 0, 1], ['k', 0, 1.7], ['f', 2, .85], ['h', 4, .65], ['t', 6, .5], ['g', 8, .8], ['p', 10, .5], ['b', 12, .7], ['v', 14, .95], ['o', 17, .72], ['j', 19, .75], ['m', 22, .7], ['w', 25, .62]];      // [먹구름단, 몇째 무리부터, 마릿수의 몫]
const isSky = stage => typeof stage === 'string';
const weekNo = week => Math.round((Date.parse(week + 'T00:00:00Z') / 864e5 - 4) / 7);
const lot = seed => () => { seed = Math.imul(seed, 1103515245) + 12345 & 0x7fffffff; return (seed >> 8) % 65536 / 65536; };
const HEAVENS = {};
function heaven(week) {
    if (HEAVENS[week]) return HEAVENS[week];
    const no = weekNo(week), rnd = lot(Math.imul(no, 48271) & 0x7fffffff), any = l => l[Math.floor(rnd() * l.length)], map = ORDER[no % ORDER.length], [hp, more] = LAND[map], waves = [];
    let was = '', sky = '';
    for (let w = 0; w < ENDLESS.long; w++) {
        const l = CROWD.filter(c => c[1] <= w), size = Math.min(26, 6 + w * .55), many = (c, q) => c[0] + Math.max(1, Math.round(size * c[2] * q));
        sky = any(Object.keys(WX).filter(k => k !== sky));
        const fresh = l.find(c => c[1] === w && w), a = fresh || any(l.filter(c => c[0] !== was)), b = any(l.filter(c => c !== a)), n = w + 1;
        was = a[0];
        const list = [];
        if (n % ENDLESS.boss === 0) list.push(many(a, .55), 'XYZMK'[(n / ENDLESS.boss - 1) % 5] + 1);
        else if (n % ENDLESS.gift === 0) list.push(many(a, .7), '!' + any(l.filter(c => c[0] !== 't' && c !== a))[0] + (1 + Math.floor(n / 20)));
        else if (rnd() < .55) list.push(many(a, .72), many(b, .38)); else list.push(many(a, 1.05));
        waves.push([sky, ...list].join(' '));
    }
    return HEAVENS[week] = { endless: true, map, n: ENDLESS.n, team: T5, gold: ENDLESS.gold, hp, up: ENDLESS.up, waves, ...more };
}
const stageOf = stage => isSky(stage) ? heaven(stage) : STAGES[stage];
const powerOf = (stage, w) => { const S = stageOf(stage); return S.hp * S.up ** w; };
/* 다섯 무리마다 받는 선물: 세 줄에서 하나씩 보여 주고 하나를 고름. pic은 건네주는 친구 */
const GIFT = {
    power: { n: '햇살 간식', pic: 'sun1', d: '친구들 힘 +15%' },
    speed: { n: '바람 방울', pic: 'wind4', d: '친구들이 12% 빨라져요' },
    reach: { n: '눈 밝은 유리알', pic: 'snow1', d: '친구들이 10% 더 멀리 닿아요' },
    heal: { n: '무지개 샘물', pic: 'h-spring', d: '샘의 힘 +5 (처음보다 많아질 수도 있어요)' },
    jar: { n: '빗방울 항아리', pic: 'h-jar', d: '빗방울을 듬뿍 받아요' },
    tip: { n: '빗방울 보따리', pic: 'glide4', d: '쓰러뜨릴 때마다 빗방울 +1' },
    slow: { n: '끈끈한 이슬', pic: 'rain4', d: '먹구름단이 6% 느려져요' },
    call: { n: '작은 날씨 종', pic: 'h-bell', d: '날씨 부르기 +2번' },
    hero: { n: '영웅의 노래', pic: 'h-kite', d: '영웅 힘 +60%, 재주를 3초 일찍' },
    chief: { n: '벼락 뿔피리', pic: 'bolt3', d: '우두머리와 대장에게 +35%' },
    ...Object.fromEntries(SKIES.map(k => [k, { n: SKY[k].n + ' 부적', sky: k, d: SKY[k].n + ' 친구들 힘 +30%' }])),
};
const GIFTS = [['power', 'speed', 'reach'], ['heal', 'jar', 'tip', 'slow', 'call'], ['hero', 'chief', ...SKIES]];
const giftsAt = (week, n) => { const rnd = lot(Math.imul(weekNo(week) * 211 + n, 69621) & 0x7fffffff); rnd(); return GIFTS.map(l => l[Math.floor(rnd() * l.length)]); };      // n번째 선물 (1부터)
const rainOf = w => 60 + w * 14;                     // 빗방울 항아리에 든 빗방울


/* ───────── 함께 갈 친구 다섯 ───────── open: 열린 판의 수. 다섯을 넘게 만난 뒤부터는 판마다 골라서 감 */
const TEAM = 5;
const joinOf = k => FRIEND[k].from ?? STAGES.findIndex(s => s.team.includes(k));
const friendsOf = open => KINDS.filter(k => joinOf(k) < open);
/* 그 판에 많이 오는 먹구름단을 이기는 친구부터. 같은 날씨만 몰리지 않게 둘째부터는 조금 덜 침 */
function bestFive(stage, open) {
    const l = friendsOf(open), need = {}, got = [], S = stageOf(stage);
    if (l.length <= TEAM) return S.team;
    for (const s of S.waves.slice(0, 30)) {
        const { sky, list } = waveOf(s);
        need[sky] = (need[sky] || 0) + 3;
        for (const o of list) { const b = FOE[o.k].sky && beater(FOE[o.k].sky); if (b) need[b] = (need[b] || 0) + o.n * FOE[o.k].hp * (o.chief ? CHIEF.hp : 1); }
    }
    const point = k => (need[skyOf(k)] || 0) * (got.some(o => skyOf(o) === skyOf(k)) ? .45 : 1) + (FRIEND[k].from ? .5 : 0);
    while (got.length < TEAM) got.push(l.filter(k => !got.includes(k)).sort((a, b) => point(b) - point(a))[0]);
    return KINDS.filter(k => got.includes(k));
}
/* 고른 다섯을 쓸 수 있으면 그대로, 아니면 알아서 */
function teamFor(stage, open, five) {
    const l = friendsOf(open);
    return l.length > TEAM && Array.isArray(five) && five.length === TEAM && new Set(five).size === TEAM && five.every(k => l.includes(k)) ? KINDS.filter(k => five.includes(k)) : bestFive(stage, open);
}

/* ───────── 섬 가꾸기 ───────── 무지개 조각으로 다섯 곳을 네 단계까지 */
const COST = [50, 110, 200, 320];
const ISLE = {
    spring: { n: '무지개 샘', pic: 'h-spring', up: ['샘의 힘 +3', '샘의 힘 +6', '샘의 힘 +9', '샘의 힘 +12'] },
    jar: { n: '빗물 항아리', pic: 'h-jar', up: ['시작할 때 빗방울 +20', '시작할 때 빗방울 +40', '시작할 때 빗방울 +60', '시작할 때 빗방울 +80'] },
    nest: { n: '친구 둥지', pic: 'h-nest', up: ['친구들 힘 +5%', '친구들 힘 +10%', '친구들 힘 +15%', '친구들 힘 +20%'] },
    kite: { n: '연 공방', pic: 'h-kite', up: ['영웅 힘 +30%, 재주를 더 자주', '영웅 힘 +60%, 재주를 더 자주', '영웅 힘 +90%, 재주를 더 자주', '영웅 힘 +120%, 재주를 더 자주'] },
    bell: { n: '날씨 종', pic: 'h-bell', up: ['날씨 부르기 한 판에 2번', '날씨 부르기 한 판에 3번', '부른 날씨의 친구가 더 세져요', '날씨 부르기 한 판에 4번'] },
};
const NOISLE = { spring: 0, jar: 0, nest: 0, kite: 0, bell: 0 };
const SPRING = 20;
const springOf = isle => SPRING + isle.spring * 3;
const callsOf = isle => [1, 2, 3, 3, 4][isle.bell];
const blessOf = (isle, called) => BLESS + (called && isle.bell >= 3 ? .2 : 0);
/* ───────── 영웅 ───────── from: 이 판이 열리면 함께함. v 걷는 빠르기, r 닿는 거리, many 한 번에 맞히는 수, skill 재주를 쉬는 시간 (hit·skillHit는 그 판 심술구름의 처음 힘에 견준 몫) */
const HEROES = {
    hani: { n: '하늬', from: 0, pic: 'kid', act: 'kid2', v: 92, r: 62, cd: .6, hit: .32, skill: 26, skillR: 84, skillHit: 1.6, lift: 2.2, art: '연 날리기', d: '연을 날려 둘레의 먹구름단을 하늘로 띄워요' },
    uru: { n: '우르', from: 12, pic: 'uru', act: 'uru2', v: 84, r: 74, cd: .95, hit: .22, many: 3, skill: 28, skillR: 112, skillHit: .9, beat: 6, fast: .6, art: '천둥북', d: '북을 울려 둘레의 친구들을 6초 동안 60% 빠르게 해요. 멈춘 친구도 깨워요' },
    sobok: { n: '소복', from: 18, pic: 'sobok', act: 'sobok2', v: 86, r: 104, cd: .85, hit: .38, slow: .25, skill: 30, skillR: 60, skillHit: .8, wall: 5, art: '눈사람', d: '가까운 길에 눈사람을 세워 5초 동안 막아요' },
};
const heroesOf = open => Object.keys(HEROES).filter(k => HEROES[k].from < open);
const skillWait = (isle, who = 'hani') => HEROES[who].skill - isle.kite * 2;

/* ───────── 별·조각·점수 ───────── left: 남은 샘의 몫(0~1), waves: 막아 낸 무리의 수 */
const starsOf = left => left >= .9 ? 3 : left >= .5 ? 2 : 1;
const STAR_PAY = 20;                                 // 처음 딴 별마다
const payOf = (stage, waves, win) => win && !isSky(stage) ? 25 + stage * 4 : waves * 3;
const scoreOf = (stage, waves, left, win) => Math.round((waves * 10 + (win ? 100 + left * 100 : 0)) * (1 + stage * .15));
