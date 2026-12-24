// 배낭 기사: 규칙표. 물건·합치기·괴물·방·마을·깊이의 숫자만 모아 둠 (싸움은 bagknight-play.js, 가방은 bagknight-bag.js, 화면·소리·저장은 bagknight.js)
// - 마을 값(COST)·성(CASTLE)·점수(scoreOf)·방 수는 서버(app/bagknight.py)에도 있음. 바꾸면 함께 바꾸기 (tests/test_games_bagknight.py가 견줌)
// - 난이도는 tests/sim_bagknight.py로 여러 판을 저절로 돌려 보며 맞춤
'use strict';

/* 정해 둔 씨앗으로 늘 같은 순서가 나오는 난수: 이어서 할 때 같은 방이 나오게 */
function rng(seed) {
    let a = seed >>> 0;
    return () => {
        a = a + 0x6D2B79F5 | 0;
        let t = Math.imul(a ^ a >>> 15, 1 | a);
        t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
        return ((t ^ t >>> 14) >>> 0) / 4294967296;
    };
}

/* ───────── 물건 ───────── n 이름, d 설명, t 문에 보이는 종류. 무기는 hit 피해, cd 간격(초), do 쓰는 법, r 닿는 거리 */
const THING = {
    sword: { n: '기사의 검', d: '가까운 적을 빠르게 베어요', t: 'arm', hit: 10, cd: .62, do: 'slash', r: 40 },
    dagger: { n: '날쌘 단검', d: '짧지만 아주 빠르게 베어요', t: 'arm', hit: 5.5, cd: .3, do: 'slash', r: 33 },
    axe: { n: '쌍날 도끼', d: '둘레를 크게 휩쓸어요. 느리지만 아파요', t: 'arm', hit: 22, cd: 1.6, do: 'spin', r: 50 },
    spear: { n: '기사의 창', d: '앞에 있는 적을 한 줄로 꿰뚫어요', t: 'arm', hit: 15, cd: .95, do: 'thrust', r: 78 },
    bow: { n: '사냥꾼의 활', d: '멀리 있는 적에게 화살을 쏴요', t: 'arm', hit: 10, cd: 1, do: 'arrow', r: 190 },
    staff: { n: '불꽃 지팡이', d: '터지는 불덩이를 날려요', t: 'arm', hit: 17, cd: 2, do: 'orb', r: 170 },
    flame: { n: '화염검', d: '크게 베고, 맞은 적이 불타요', hit: 16, cd: .56, do: 'slash', r: 48, burn: 1 },
    fang: { n: '독사 단검', d: '벨 때마다 독이 쌓여요', hit: 8.5, cd: .28, do: 'slash', r: 36, venom: 1 },
    thunder: { n: '천둥 도끼', d: '크게 휩쓸고, 번개가 옆의 적에게 튀어요', hit: 32, cd: 1.45, do: 'spin', r: 57, storm: 1 },
    frost: { n: '서리 창', d: '길게 꿰뚫고, 맞은 적이 느려져요', hit: 23, cd: .86, do: 'thrust', r: 90, ice: 1 },
    icebow: { n: '얼음 활', d: '화살 세 발을 쏘고, 맞은 적이 느려져요', hit: 9, cd: .95, do: 'arrow', r: 200, ice: 1, many: 3 },
    bolt: { n: '번개 지팡이', d: '적 넷에게 번개가 이어져요', hit: 18, cd: 1.4, do: 'bolt', r: 170 },
    stone: { n: '숫돌', d: '붙어 있는 무기의 피해가 30% 늘어요', t: 'rune', aura: 1 },
    fire: { n: '불의 룬', d: '붙어 있는 무기에 맞은 적이 불타요', t: 'rune', aura: 1 },
    ice: { n: '얼음 룬', d: '붙어 있는 무기에 맞은 적이 느려져요', t: 'rune', aura: 1 },
    storm: { n: '번개 룬', d: '붙어 있는 무기의 피해가 옆의 적에게도 튀어요', t: 'rune', aura: 1 },
    venom: { n: '독의 룬', d: '붙어 있는 무기에 맞을 때마다 독이 쌓여요', t: 'rune', aura: 1 },
    shield: { n: '왕국의 방패', d: '7초마다 한 번 공격을 막아 줘요', t: 'gear' },
    boots: { n: '바람 장화', d: '더 빨리 걷고 더 자주 굴러요', t: 'gear' },
    potion: { n: '붉은 물약', d: '하트가 둘 이하가 되면 저절로 마셔 둘을 채워요', t: 'gear' },
    ruby: { n: '생명의 루비', d: '하트가 하나 늘어요', t: 'gear' },
    glove: { n: '힘의 장갑', d: '모든 무기의 피해가 12% 늘어요', t: 'gear' },
    glass: { n: '마법 모래시계', d: '모든 무기가 9% 더 자주 나가요', t: 'gear' },
    clover: { n: '행운의 클로버', d: '괴물이 보석을 30% 더 떨어뜨려요', t: 'gear' },
};
/* 가방에서 차지하는 칸 [가로, 세로] */
const GEAR = {
    sword: [1, 2], flame: [1, 2], dagger: [1, 1], fang: [1, 1], axe: [2, 2], thunder: [2, 2], spear: [1, 3], frost: [1, 3], bow: [1, 3], icebow: [1, 3], staff: [1, 3], bolt: [1, 3],
    stone: [1, 1], fire: [1, 1], ice: [1, 1], storm: [1, 1], venom: [1, 1], shield: [2, 2], boots: [1, 1], potion: [1, 1], ruby: [1, 1], glove: [1, 1], glass: [1, 1], clover: [1, 1],
};
/* 붙여 두면 새 무기가 되는 짝 [무기, 룬, 새 무기]. 같은 물건 둘을 붙이면 별이 하나 붙음(둘까지) */
const MIX = [['sword', 'fire', 'flame'], ['dagger', 'venom', 'fang'], ['axe', 'storm', 'thunder'], ['spear', 'ice', 'frost'], ['bow', 'ice', 'icebow'], ['staff', 'storm', 'bolt']];
const STAR = [1, 1.7, 2.8];                       // 별마다 무기 피해
const BOOST = { stone: [.3, .55, .9], glove: [.12, .22, .36], glass: [.09, .17, .27], clover: [.3, .6, 1], shield: [7, 5, 3.5], boots: [20, 32, 44], potion: [2, 4, 9], ruby: [1, 2, 3] };      // 별마다 도움의 크기
const STARRED = {                                 // 별이 붙은 도움 물건의 설명
    stone: ['붙어 있는 무기의 피해가 55% 늘어요', '붙어 있는 무기의 피해가 90% 늘어요'], glove: ['모든 무기의 피해가 22% 늘어요', '모든 무기의 피해가 36% 늘어요'], glass: ['모든 무기가 17% 더 자주 나가요', '모든 무기가 27% 더 자주 나가요'],
    clover: ['괴물이 보석을 60% 더 떨어뜨려요', '괴물이 보석을 두 배로 떨어뜨려요'], shield: ['5초마다 한 번 공격을 막아 줘요', '3.5초마다 한 번 공격을 막아 줘요'], potion: ['하트가 둘 이하가 되면 저절로 마셔 넷을 채워요', '하트가 둘 이하가 되면 저절로 마셔 모두 채워요'], ruby: ['하트가 둘 늘어요', '하트가 셋 늘어요'],
};
const describe = o => o.s && STARRED[o.k] ? STARRED[o.k][o.s - 1] : THING[o.k].d + (o.s && THING[o.k].hit ? `. 별 ${o.s}개라 피해 ${STAR[o.s]}배` : o.s && THING[o.k].aura ? `. 별 ${o.s}개라 ${o.s + 1}배 세요` : '');

/* ───────── 주인공 ───────── need: 한 번이라도 이겨야 하는 대장 수 */
const HERO = {
    boy: { n: '배낭 소년', d: '검을 들고 떠나요. 무엇이든 고르게 잘해요', arm: 'sword', hp: 5, v: 114, roll: .9, need: 0 },
    helm: { n: '투구 기사', d: '도끼를 들고 떠나요. 하트가 둘 많고 조금 느려요', arm: 'axe', hp: 7, v: 106, roll: 1, need: 1, how: '임금 슬라임을 이기면 함께해요' },
    girl: { n: '꽁지머리 소녀', d: '활을 들고 떠나요. 하트가 하나 적고 아주 날래요', arm: 'bow', hp: 4, v: 128, roll: .7, need: 2, how: '수정 골렘을 이기면 함께해요' },
};

/* ───────── 필살기 ───────── 때릴수록 차고, 다 차면 단추로 씀. t 걸리는 시간, walk 그동안의 걸음 빠르기, r 닿는 거리, hit 한 번에 '내 무기들이 1초에 주는 피해'의 몇 배, many 몇 번 */
const ULT = {
    boy: { n: '회오리 베기', d: '빙글빙글 돌며 둘레의 적을 모두 베어요', pic: 'whirl', walk: 1.1, t: 1.7, r: 68, hit: .42, many: 10 },
    helm: { n: '땅 치기', d: '높이 뛰어올라 땅을 쳐요. 둘레의 적이 어질어질해져요', pic: 'quake', walk: .8, t: .85, r: 125, hit: 3.6, many: 1 },
    girl: { n: '화살비', d: '적들의 머리 위로 화살이 쏟아져요', pic: 'rain', walk: .35, t: .55, r: 27, hit: .24, many: 28 },
};
const FURY = { mob: .085, big: .3, boss: 2.2, dodge: .35 };      // 그 괴물의 체력을 다 깎는 동안 차는 만큼(1이면 가득), 맞기 직전에 굴렀을 때 차는 만큼

/* ───────── 마을 ───────── 보석으로 집을 다섯 단계까지 고침 */
const COST = [20, 50, 110, 200, 350];
const HOME = {
    smith: { n: '대장간', up: ['모든 무기 피해 +10%, 날쌘 단검이 나와요', '모든 무기 피해 +20%, 독의 룬이 나와요', '모든 무기 피해 +30%, 기사의 창이 나와요', '모든 무기 피해 +45%', '모든 무기 피해 +60%'] },
    herb: { n: '약방', up: ['하트 +1', '하트 +1, 힘의 장갑이 나와요', '하트 +2', '하트 +2, 생명의 루비를 들고 떠나요', '하트 +3, 생명의 루비를 들고 떠나요'] },
    pack: { n: '가방 공방', up: ['가방 가로 5칸, 세로 4칸', '가방 5×4칸, 행운의 클로버가 나와요', '가방 가로 5칸, 세로 5칸', '가방 5×5칸, 마법 모래시계가 나와요', '가방 가로 6칸, 세로 5칸'] },
};
const OPENS = { dagger: ['smith', 1], venom: ['smith', 2], spear: ['smith', 3], glove: ['herb', 2], clover: ['pack', 2], glass: ['pack', 4] };      // 집을 고쳐야 나오는 물건
const CASTLE = [500, 2000, 6000];                 // 온 가족이 모은 보석이 이만큼이면 성이 한 단계씩 고쳐짐
const CASTLE_UP = ['괴물이 보석을 10% 더 떨어뜨려요', '전리품을 네 개 가운데서 골라요', '모두 하트가 하나 늘어요'];
const castleAt = sum => CASTLE.filter(n => sum >= n).length;
function powerOf(home, castle) {
    const { smith = 0, herb = 0, pack = 0 } = home;
    return { dmg: [0, .1, .2, .3, .45, .6][smith], hp: [0, 1, 1, 2, 2, 3][herb] + (castle > 2 ? 1 : 0), ruby: herb >= 4, cols: [4, 5, 5, 5, 5, 6][pack], rows: [4, 4, 4, 5, 5, 5][pack], gem: castle > 0 ? .1 : 0, wares: castle > 1 ? 4 : 3 };
}
const opened = (k, home) => !OPENS[k] || (home[OPENS[k][0]] || 0) >= OPENS[k][1];

/* ───────── 괴물 ───────── hp 체력, r 반지름, v 빠르기, gem 보석, kb 밀리는 정도, ch 가슴 높이(맞히는 곳), col 터질 때 색 */
const FOE = {
    slime: { hp: 26, r: 11, v: 0, gem: 1, kb: 1, ch: 13, col: ['#3fc84a', '#8cf07a', '#e4ffd0'] },
    bat: { hp: 18, r: 8, v: 66, gem: 1, kb: 1, ch: 20, up: 14, col: ['#8348c4', '#b07be6'] },
    goblin: { hp: 48, r: 10, v: 46, gem: 1, kb: 1, ch: 13, col: ['#6ccf2f', '#a8ef5a', '#9a5a2c'] },
    beetle: { hp: 58, r: 13, v: 34, gem: 2, kb: .5, ch: 12, col: ['#2f5aa8', '#59c8f5', '#dffaff'] },
    shroom: { hp: 44, r: 11, v: 0, gem: 1, kb: 0, ch: 13, col: ['#d8392c', '#fbeccb'] },
    imp: { hp: 40, r: 9, v: 58, gem: 2, kb: 1, ch: 26, up: 12, col: ['#8f55d8', '#c79bff', '#ffb43a'] },
    bones: { hp: 62, r: 10, v: 40, gem: 2, kb: .6, ch: 13, col: ['#d9c9ac', '#f5ead0', '#fff'] },
    king: { n: '임금 슬라임', boss: 1, hp: 950, r: 30, v: 0, gem: 12, kb: 0, ch: 34, top: 66, col: ['#3fc84a', '#8cf07a', '#e4ffd0', '#ffd23e'] },
    golem: { n: '수정 골렘', boss: 1, hp: 5500, r: 31, v: 30, gem: 18, kb: 0, ch: 44, top: 100, col: ['#4a5a8c', '#59c8f5', '#dffaff', '#fff'] },
    dragon: { n: '붉은 용', boss: 1, hp: 14500, r: 36, v: 36, gem: 30, kb: 0, ch: 42, top: 128, col: ['#d8392c', '#f26a3e', '#f0ae0b', '#f9e130', '#fff'] },
};
const LETTER = { s: 'slime', b: 'bat', g: 'goblin', t: 'beetle', m: 'shroom', i: 'imp', k: 'bones', 1: 'king', 2: 'golem', 3: 'dragon' };      // 대문자는 큰 괴물
const RULE = { inv: 1.4, breath: 190, burst: [128, 150], cool: [.9, .45], big: [2.6, 1.3], heal: { room: 1, rest: 3, boss: 2 } };      // 맞은 뒤 안 맞는 시간, 용의 불덩이 빠르기와 쉬는 시간, 큰 괴물의 체력과 크기, 방을 깨면 차는 하트

/* ───────── 방 ───────── 지역마다 방 셋과 대장 하나. 방마다 괴물 무리는 여러 가지 가운데 하나.
   hp·speed는 그 지역 괴물의 체력과 빠르기(배), rush는 몇 마리 남았을 때 다음 무리가 나오는지 */
const ROOMS = 12;
const REGION = [
    { mood: 'forest', n: '잊힌 숲 유적', s: '숲', boss: '1', hp: 1.2, speed: 1, rush: 0, waves: [
        [['ss', 'ssb', 'sb'], ['sb', 'ssb', 'bb'], ['bb', 'sbs', 'ss']],
        [['ssbb', 'gss', 'gb'], ['sbbb', 'sgs', 'gg'], ['gsb', 'ssbbs', 'gs']],
        [['gsbb', 'sgbbs', 'gg'], ['ggs', 'gsbbb', 'ggb'], ['ssbbs', 'ggs', 'ggbb']]] },
    { mood: 'crystal', n: '수정 동굴', s: '동굴', boss: '2', hp: 4, speed: 1.12, rush: 1, waves: [
        [['tbb', 'tgbb', 'tg'], ['mbb', 'tmbg', 'tt'], ['gtb', 'ggbb', 'tmb']],
        [['tmb', 'ggtb', 'mmbb'], ['gmbb', 'ttb', 'tmg'], ['tgbb', 'gmms', 'ttg']],
        [['tmbb', 'ttgb', 'mmgb'], ['ggmt', 'tmgbb', 'tttb'], ['ttbb', 'mgtbb', 'ttmg']]] },
    { mood: 'ember', n: '불의 성', s: '성', boss: '3', hp: 10.5, speed: 1.25, rush: 2, waves: [
        [['ibb', 'kibb', 'kki'], ['kgg', 'iibb', 'kig'], ['kib', 'kggbb', 'iik']],
        [['kkib', 'iikg', 'kkbb'], ['iigg', 'kkibb', 'kkii'], ['kgii', 'kimbb', 'kkgg']],
        [['kkbb', 'iikkb', 'kkgg'], ['kigg', 'kkiib', 'kktt'], ['ggkib', 'kikgb', 'kkii']]] },
];
const PILLARS = [[[.24, .42], [.77, .66]], [[.5, .44], [.18, .74]], [[.26, .5], [.74, .5]], [[.3, .32], [.72, .36], [.5, .7]], [[.5, .5]]];      // 기둥 자리 (바닥에 대한 비율)
const stageOf = n => ({ region: Math.floor(n / 4), step: n % 4, boss: n % 4 === 3 });
/* n번째 방(0부터)의 생김새. 씨앗이 같으면 늘 같음 */
function planOf(seed, n, depth) {
    const { region, step, boss } = stageOf(n), G = REGION[region], r = rng(seed + n * 7919), one = l => l[Math.floor(r() * l.length)];
    if (boss) return { region, step, boss, mood: region === 2 ? 'lair' : G.mood, pillars: [], waves: [G.boss] };
    const waves = [...one(G.waves[step])], kinds = [...new Set(G.waves.flat(2).join(''))];
    if (depth > 4) for (let i = 0; i < waves.length; i++) waves[i] += one(kinds);                                   // 깊어질수록 한 마리씩 더
    if (depth > 2 && step === 2 || depth > 6) waves[waves.length - 1] = waves[waves.length - 1].replace(/^./, c => c.toUpperCase());      // 큰 괴물
    return { region, step, boss, mood: G.mood, pillars: one(PILLARS), waves };
}
const placeOf = n => { const { region, step, boss } = stageOf(n); return boss ? FOE[LETTER[REGION[region].boss]].n : `${REGION[region].n} ${step + 1}번째 방`; };

/* ───────── 깊이 ───────── 붉은 용을 이기면 한 단계 더 깊은 곳이 열림 */
const DEPTHS = 10;
const deep = d => ({ hp: 1 + (d - 1) * .25, speed: 1 + (d - 1) * .03, gem: 1 + (d - 1) * .25 });
const DEPTH_SAY = ['처음 모습 그대로예요', '괴물이 더 튼튼해요', '큰 괴물이 나타나요', '괴물이 더 빨라요', '괴물이 더 많이 몰려와요', '괴물이 더 튼튼해요', '큰 괴물이 방마다 나와요', '방을 깨도 하트가 저절로 차지 않아요', '괴물이 더 빨라요', '가장 깊은 곳이에요'];

/* 문에 보이는 보상 */
const PRIZE = { arm: ['sword', '무기'], rune: ['fire', '룬'], gear: ['shield', '도움 물건'], rest: ['heart', '하트 셋'], gem: ['gem', '보석'], boss: ['skull', '대장'] };

/* 점수. rooms 지나온 방(대장 방 포함), bosses 이긴 대장 */
function scoreOf({ depth, rooms, bosses, kills, secs, win }) {
    return Math.round((rooms * 100 + bosses * 400 + kills * 5 + (win ? 1000 + Math.max(0, 900 - secs) : 0)) * (1 + (depth - 1) * .5));
}
