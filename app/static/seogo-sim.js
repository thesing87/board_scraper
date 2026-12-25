// 서고의 밤: 규칙. 화면과 소리를 모르는 계산만 있어서 자동 시험(tests/sim_seogo.py)으로 여러 판을 빠르게 돌려 볼 수 있음.
// 판 안의 사건과 유물은 seogo-quest.js, 깊은 밤과 보스의 둘째 모습은 seogo-deep.js, 그림은 seogo-art.js·seogo-art2.js·seogo-art3.js, 그리기는 seogo-draw.js, 화면·조작·저장은 seogo.js
'use strict';

const TAU = Math.PI * 2;
const hyp = (x, y) => Math.sqrt(x * x + y * y);   // Math.hypot보다 훨씬 빠름
const rnd = (a = 1, b) => b === undefined ? Math.random() * a : a + Math.random() * (b - a);
const pick = list => list[Math.random() * list.length | 0];
const clamp = (v, lo, hi) => v < lo ? lo : v > hi ? hi : v;

/* ───────── 무기·도구·적 (숫자는 자동 시험으로 맞춤) ───────── */
const RUN = 600;     // 한 판 10분 (초)
const SLOTS = 5;     // 무기 다섯, 도구 다섯까지
const TOP = 5;       // 무기 최고 레벨 (짝 도구가 있으면 그다음은 진화)

/* n 이름, ic 그림, pair 짝 도구, en·ei·ed 진화한 이름·그림·설명, d 레벨마다 설명, s 레벨마다 숫자, e 진화했을 때 숫자. shut: 해금해야 나오는 무기 */
const WEAP = {
    quill: {   // [피해, 개수, 간격, 꿰뚫는 수]
        n: '깃펜', ic: 'quill', pair: 'coffee', en: '만년필 폭풍', ei: 'penE', ed: '잉크 줄기가 쉬지 않고 쏟아져요',
        d: ['가장 가까운 적에게 깃펜을 날려요', '깃펜을 하나 더 날려요', '피해가 커지고 적 하나를 꿰뚫어요', '깃펜을 하나 더 날려요', '피해가 커지고 더 자주 날려요'],
        s: [[14, 1, .7, 0], [14, 2, .7, 0], [22, 2, .66, 1], [22, 3, .64, 1], [32, 4, .55, 1]], e: [44, 1, .08, 3],
    },
    orbit: {   // [피해, 권 수, 도는 시간, 쉬는 시간, 거리, 빠르기]
        n: '도는 책', ic: 'book', pair: 'mark', en: '백과사전 고리', ei: 'tomeE', ed: '두꺼운 책들이 쉬지 않고 돌아요',
        d: ['책 두 권이 둘레를 돌며 적을 밀쳐 내요', '한 권 늘고 더 오래 돌아요', '피해가 커져요', '한 권 늘고 더 빨리 돌아요', '한 권 늘고 피해가 커져요'],
        s: [[18, 2, 3.2, 2.2, 60, 3.2], [18, 3, 3.6, 2, 62, 3.3], [28, 3, 4.1, 1.7, 66, 3.4], [28, 4, 4.4, 1.6, 70, 3.8], [34, 5, 4.6, 1.5, 74, 3.9]], e: [52, 6, 9, 0, 88, 4.1],
    },
    lamp: {   // [피해, 반지름, 간격]
        n: '등불', ic: 'lampI', pair: 'glass', en: '보름달', ei: 'moonE', ed: '넓은 달빛 안에서 적이 느려져요',
        d: ['가까이 온 적이 빛에 데어요', '빛이 넓어져요', '피해가 커져요', '빛이 더 넓어져요', '더 넓고 뜨거워져요'],
        s: [[9, 62, .5], [10, 72, .48], [15, 76, .46], [17, 88, .44], [22, 98, .42]], e: [28, 138, .4],
    },
    plane: {   // [피해, 개수, 간격, 크기]
        n: '종이비행기', ic: 'plane', pair: 'shoes', en: '종이 용', ei: 'paperDragon', ed: '종이 용이 적을 쫓아다녀요',
        d: ['날아갔다 돌아오며 모두 꿰뚫어요', '하나 더 날려요', '피해가 커지고 몸집이 커져요', '하나 더 날려요', '하나 더 날리고 더 세져요'],
        s: [[13, 1, 1.9, 1], [13, 2, 1.85, 1], [20, 2, 1.7, 1.15], [20, 3, 1.6, 1.15], [28, 4, 1.45, 1.3]], e: [84],
    },
    stamp: {   // [피해, 개수, 간격, 반지름]
        n: '도장', ic: 'stampF', pair: 'coat', en: '큰 관인', ei: 'sealE', ed: '가장 붐비는 곳을 크게 찍어 멈춰 세워요',
        d: ['적이 있는 곳에 도장을 쾅 찍어요', '한 번 더 찍어요', '피해가 커지고 넓어져요', '한 번 더 찍어요', '훨씬 세게 찍어요'],
        s: [[26, 1, 1.9, 48], [26, 2, 1.9, 48], [38, 2, 1.75, 58], [38, 3, 1.65, 58], [52, 3, 1.45, 64]], e: [150, 1, 2, 120],
    },
    type: {   // [피해, 개수, 간격]
        n: '활자', ic: 'type0', pair: 'clip', en: '인쇄기', ei: 'pressE', ed: '활자가 소용돌이치며 계속 나가요',
        d: ['활자 다섯 개를 사방으로 튕겨요', '활자가 두 개 늘어요', '피해가 커져요', '활자가 세 개 늘어요', '피해가 커지고 더 자주 튕겨요'],
        s: [[15, 5, 1.35], [16, 7, 1.25], [32, 7, 1.15], [32, 10, 1.1], [44, 12, 1]], e: [42, 3, .09],
    },
    pot: {   // [피해(0.4초마다), 병 수, 간격, 반지름, 남는 시간]
        n: '잉크병', ic: 'pot', pair: 'sand', en: '먹물 늪', ei: 'swampE', ed: '넓은 늪이 적을 붙잡고 오래 남아요',
        d: ['병을 던져 먹물 웅덩이를 만들어요', '한 병 더 던져요', '웅덩이가 넓어지고 더 아파요', '한 병 더 던져요', '웅덩이가 훨씬 넓고 아파져요'],
        s: [[6, 1, 2.6, 42, 2.6], [6, 2, 2.6, 44, 2.8], [8, 2, 2.5, 50, 3], [8, 3, 2.4, 54, 3.2], [10, 3, 2.2, 60, 3.4]], e: [14, 3, 2.1, 86, 4.6],
    },
    ruler: {   // [피해, 휘두르는 수, 간격, 길이]
        n: '긴 자', ic: 'ruler', pair: 'pencil', en: '큰 컴퍼스', ei: 'compassE', ed: '한 바퀴를 크게 돌며 모두 베어요',
        d: ['가까운 적 쪽으로 크게 휘둘러요', '뒤쪽도 한 번 휘둘러요', '길어지고 피해가 커져요', '더 자주 휘둘러요', '훨씬 길고 세져요'],
        s: [[17, 1, 1.3, 86], [18, 2, 1.3, 88], [32, 2, 1.2, 98], [34, 2, .95, 102], [50, 2, .85, 116]], e: [64, 1, .8, 158],
    },
    mail: {   // [피해, 통 수, 간격, 터지는 반지름]
        n: '편지', ic: 'mail', pair: 'wax', en: '특급 소포', ei: 'parcel', ed: '쫓아가서 크게 터지는 소포를 보내요',
        d: ['적을 끝까지 쫓아가는 편지를 보내요', '한 통 더 보내요', '피해가 커지고 닿으면 터져요', '한 통 더 보내요', '더 세고 크게 터져요'],
        s: [[24, 1, .7, 0], [24, 2, .85, 0], [34, 2, .95, 38], [34, 3, 1.05, 40], [44, 4, 1.05, 46]], e: [50, 4, 1, 84],
    },
    cat: {   // [피해, 덮치는 수, 쉬는 시간, 크기]
        n: '서고 고양이', ic: 'cat', pair: 'milk', en: '서고 호랑이', ei: 'tiger', ed: '고양이가 호랑이로 자라 쉬지 않고 덮쳐요',
        d: ['고양이가 적에게 달려들어 할퀴어요', '한 번 더 덮쳐요', '더 아프게 할퀴어요', '두 번 더 덮쳐요', '더 세고 덜 쉬어요'],
        s: [[13, 3, 1.8, 19], [14, 4, 1.7, 19], [24, 4, 1.5, 21], [25, 6, 1.4, 21], [40, 7, 1.1, 23]], e: [58, 1, 0, 40],
    },
    scissors: {   // [피해, 개수, 간격, 남는 시간, 크기]
        n: '튕기는 가위', shut: true, ic: 'scissors', pair: 'stone', en: '쌍둥이 재단가위', ei: 'scissorsE', ed: '커다란 가위 둘이 쉬지 않고 화면을 누벼요',
        d: ['화면 가장자리에서 튕기며 날아다녀요', '하나 더 던져요', '피해가 커지고 더 오래 날아요', '하나 더 던져요', '훨씬 크고 세져요'],
        s: [[14, 1, 3.4, 3.2, 1], [14, 2, 3.4, 3.4, 1], [22, 2, 3.2, 4, 1.1], [23, 3, 3.1, 4.2, 1.1], [34, 3, 2.9, 4.6, 1.3]], e: [135, 2, 0, 9, 2],
    },
    needle: {   // [피해, 꿰는 수, 간격, 다음 적까지 거리]
        n: '바늘과 실', shut: true, ic: 'needle', pair: 'thimble', en: '별자리 자수', ei: 'needleE', ed: '적을 별자리처럼 길게 꿰고 매듭마다 터뜨려요',
        d: ['가까운 적 셋을 실로 이어 꿰어요', '두 마리 더 꿰어요', '피해가 커지고 멀리까지 꿰어요', '두 마리 더 꿰어요', '더 세고 더 자주 꿰어요'],
        s: [[19, 3, 1.15, 110], [20, 5, 1.1, 115], [33, 5, 1, 135], [34, 7, .95, 140], [48, 9, .8, 155]], e: [60, 13, .7, 180],
    },
    bell: {   // [피해, 울리는 수, 간격, 퍼지는 거리]
        n: '처마 종', shut: true, ic: 'bell', pair: 'tassel', en: '새벽종', ei: 'bellE', ed: '종소리가 닿은 적은 멈칫하고, 적이 쏜 것은 사라져요',
        d: ['종소리가 둥글게 퍼지며 적을 밀쳐 내요', '더 멀리 퍼져요', '피해가 커져요', '한 번 울릴 때 두 번 퍼져요', '더 세고 더 자주 울려요'],
        s: [[8, 1, 2.2, 125], [11, 1, 2.1, 150], [20, 1, 2, 160], [20, 2, 2, 170], [22, 2, 1.7, 185]], e: [31, 2, 1.4, 250],
    },
    club: {   // [피해, 쿵 하는 수, 간격, 넓이]
        n: '도깨비방망이', shut: true, ic: 'club', pair: 'yeop', en: '금 나와라 뚝딱', ei: 'clubE', ed: '사방을 내려치고, 쓰러진 적이 가끔 금화를 떨어뜨려요',
        d: ['적이 있는 쪽 땅을 쿵쿵 내려쳐요', '한 번 더 내려쳐요', '피해가 커지고 넓어져요', '한 번 더 내려쳐요', '훨씬 세게 내려쳐요'],
        s: [[21, 2, 1.55, 38], [22, 3, 1.55, 38], [35, 3, 1.45, 46], [36, 4, 1.4, 48], [54, 4, 1.25, 54]], e: [84, 7, 1.15, 60],
    },
};
const WK = Object.keys(WEAP);

const TOOL = {
    coffee: { n: '커피', max: 3, d: '공격이 9% 더 자주 나가요' },
    mark: { n: '책갈피', max: 2, d: '날리고 찍고 도는 것이 하나씩 늘어요' },
    glass: { n: '돋보기', max: 3, d: '공격 범위가 12% 넓어져요' },
    shoes: { n: '덧신', max: 3, d: '걸음이 9% 빨라져요' },
    coat: { n: '외투', max: 3, d: '최대 체력이 20 늘고 덜 아파요' },
    clip: { n: '자석 클립', max: 3, d: '더 멀리 있는 조각도 끌어와요' },
    sand: { n: '모래시계', max: 3, d: '적이 6% 느려지고 웅덩이가 오래 남아요' },
    pencil: { n: '빨간 연필', max: 3, d: '8% 확률로 두 배로 아프게 때려요' },
    wax: { n: '밀랍 봉인', max: 3, d: '모든 공격이 10% 세져요' },
    milk: { n: '따뜻한 우유', max: 3, d: '체력이 저절로 조금씩 차요' },
    stone: { n: '숫돌', max: 3, d: '보스와 골렘을 12% 더 아프게 때려요' },
    thimble: { n: '골무', max: 3, d: '한 번씩 맞는 것을 막아 줘요. 키울수록 자주 막아요' },
    tassel: { n: '방울끈', max: 3, d: '적이 쏜 것이 20% 느리게 날아와요' },
    yeop: { n: '엽전 꾸러미', max: 3, d: '금화를 15% 더 받고, 금화를 주우면 체력이 차요' },
};
/* 무기와 도구를 다 키운 뒤에 나오는 끝없는 강화 */
const MORE = {
    atk: { n: '힘 모으기', ic: 'wax', d: '모든 공격이 4% 세져요' },
    hp: { n: '든든한 밥', ic: 'milk', d: '최대 체력이 8 늘고 그만큼 회복해요' },
    gold: { n: '금화 주머니', ic: 'bag', d: '금화 15닢을 받아요' },
};

/* hp 체력, v 빠르기, r 몸집, dmg 닿으면 아픈 정도, xp 조각, c 튀는 색, m 무게(밀려나는 정도) */
const MOB = {
    worm: { n: '책벌레', hp: 10, v: 47, r: 13, dmg: 5, xp: 1, c: '#a3d44a', m: 1 },
    bat: { n: '먼지 박쥐', hp: 6, v: 122, r: 12, dmg: 5, xp: 1, c: '#b9a6e0', m: .6 },
    ink: { n: '잉크 방울', hp: 22, v: 56, r: 14, dmg: 6, xp: 2, c: '#3d8ff0', m: 1.1 },
    inkS: { n: '잉크 방울', art: 'ink', sc: .62, hp: 8, v: 80, r: 9, dmg: 4, xp: 1, c: '#3d8ff0', m: .5 },
    crane: { n: '종이 학', hp: 20, v: 72, r: 14, dmg: 10, xp: 3, c: '#fffaf0', m: .9 },
    mimic: { n: '덥석 책', hp: 34, v: 40, r: 15, dmg: 9, xp: 3, c: '#c2437f', m: 1.6 },
    scribe: { n: '유령 서기', hp: 26, v: 60, r: 14, dmg: 6, xp: 4, c: '#2f9c8f', m: 1 },
    ember: { n: '불씨', hp: 20, v: 88, r: 13, dmg: 15, xp: 3, c: '#ff8a3d', m: .8 },
    ghost: { n: '먼지 유령', hp: 40, v: 52, r: 15, dmg: 8, xp: 4, c: '#c4cde8', m: 1 },
    snow: { n: '눈덩이', hp: 24, v: 50, r: 13, dmg: 7, xp: 2, c: '#e9f4ff', m: 1.2 },
    icicle: { n: '고드름', hp: 22, v: 66, r: 13, dmg: 8, xp: 3, c: '#7fdcff', m: .9 },
    gear: { n: '톱니 벌레', hp: 32, v: 58, r: 16, dmg: 11, xp: 3, c: '#e0a83a', m: 2.2 },
    soldier: { n: '활자 병정', hp: 36, v: 54, r: 14, dmg: 8, xp: 3, c: '#c6d2ea', m: 1.6 },
    comet: { n: '별똥이', hp: 20, v: 104, r: 13, dmg: 8, xp: 3, c: '#ffd84f', m: .7 },
    shade: { n: '그림자 사서', hp: 40, v: 62, r: 14, dmg: 10, xp: 4, c: '#8f7bf0', m: 1 },
    gold: { n: '황금 책벌레', art: 'goldworm', hp: 90, v: 126, r: 20, dmg: 0, xp: 0, c: '#ffd24a', m: 3 },     // 사건 '황금 책벌레 쫓기'에만
    golem: { n: '잉크 골렘', hp: 330, v: 40, r: 30, dmg: 13, xp: 0, c: '#5a52b8', m: 9 },
    queen: { n: '책벌레 여왕', hp: 3000, v: 46, r: 42, dmg: 14, xp: 0, c: '#b2d646', m: 40, boss: 1 },
    candle: { n: '촛대 도깨비', hp: 11000, v: 44, r: 40, dmg: 16, xp: 0, c: '#e2553b', m: 40, boss: 2 },
    boss: { n: '먹물 사서', hp: 30000, v: 48, r: 40, dmg: 18, xp: 0, c: '#57428a', m: 40, boss: 3 },
    snowman: { n: '눈사람 대장', hp: 30000, v: 46, r: 46, dmg: 18, xp: 0, c: '#e9f4ff', m: 40, boss: 3 },
    presser: { n: '무쇠 인쇄기', hp: 30000, v: 36, r: 50, dmg: 20, xp: 0, c: '#94a3c6', m: 60, boss: 3 },
    fox: { n: '그믐달 여우', hp: 30000, v: 60, r: 42, dmg: 20, xp: 0, c: '#8b7bea', m: 40, boss: 3 },
};
const BOSSES = 3;     // 한 판에 깨어나는 보스 (3분 책벌레 여왕, 6분 촛대 도깨비, 그다음은 스테이지마다 다름)

/* 시각마다 일어나는 일 [초, 무엇, 얼마나]. quest는 이 판의 몇째 사건인지 (seogo-quest.js). 하던 판이 몇째까지 했는지로 이어지므로 줄을 끼우거나 빼지 않기 */
const EVENTS = [
    [18, 'bats', 7], [40, 'bats', 9], [58, 'golem'], [72, 'gift', 'tea'], [86, 'bats', 12], [95, 'quest', 0], [116, 'golem'], [128, 'gift', 'magnet'], [140, 'bats', 14], [154, 'gift', 'tea'], [165, 'ring', 22],
    [180, 'queen'],
    [212, 'golem'], [222, 'gift', 'magnet'], [236, 'bats', 18], [250, 'quest', 1], [262, 'gift', 'tea'], [272, 'golem'], [286, 'bats', 20], [300, 'gift', 'eraser'], [312, 'quest', 2], [326, 'golem'], [340, 'gift', 'tea'], [350, 'gift', 'magnet'],
    [360, 'candle'],
    [396, 'golem'], [404, 'gift', 'tea'], [418, 'bats', 24], [436, 'quest', 3], [444, 'gift', 'eraser'], [452, 'golem'], [466, 'gift', 'magnet'], [476, 'bats', 28], [488, 'ring', 36], [498, 'golem'], [506, 'gift', 'tea'],
    [514, 'boss'],
    [536, 'bats', 28], [548, 'gift', 'tea'], [558, 'gift', 'magnet'], [568, 'ring', 40], [580, 'gift', 'eraser'],
];
/* 여기에 더해지는 일: 넷째 칸이 있으면 그 스테이지에서만, 없으면 그 물건을 해금했을 때만 */
const EXTRA = [
    [80, 'march', 5, 'press'], [150, 'gift', 'charm'], [172, 'march', 6, 'press'], [205, 'gift', 'pouch'], [230, 'gift', 'scroll'], [256, 'march', 7, 'press'], [330, 'gift', 'charm'], [345, 'march', 7, 'press'],
    [400, 'gift', 'pouch'], [424, 'march', 8, 'press'], [440, 'gift', 'scroll'], [480, 'gift', 'charm'], [492, 'march', 8, 'press'], [540, 'gift', 'pouch'], [562, 'march', 9, 'press'],
];
/* 몰려오는 적: 나오기 시작하는 시각, 섞이는 비율이 다 차는 데 걸리는 시간, 다 찼을 때 비율. 남는 몫은 책벌레 */
const MIX = [['ink', 50, 90, .22], ['mimic', 105, 90, .12], ['crane', 150, 90, .1], ['scribe', 225, 120, .07], ['ember', 280, 120, .1], ['ghost', 380, 120, .16]];

/* 금화로 키우는 힘: 단계마다 늘어나는 정도 (값과 최고 단계는 서버 games.py) */
const POWER = {
    hp: { n: '튼튼한 몸', ic: 'coat', d: '최대 체력 +10' },
    atk: { n: '날카로운 펜촉', ic: 'quill', d: '모든 공격 +4%' },
    cd: { n: '빠른 손', ic: 'coffee', d: '공격 간격 −3%' },
    spd: { n: '가벼운 발', ic: 'shoes', d: '걸음 +3%' },
    pick: { n: '긴 팔', ic: 'clip', d: '줍는 거리 +20%' },
    xp: { n: '밝은 눈', ic: 'glass', d: '경험치 +5%' },
    gold: { n: '금화 냄새', ic: 'coin', d: '금화 +15%' },
    roll: { n: '한 번 더', ic: 'mark', d: '다시 뽑기 +1' },
    life: { n: '고양이 목숨', ic: 'cat', d: '쓰러졌다 일어나기 +1' },
};

/* 캐릭터: art 그림, w 처음 무기, spd 걸음 배, max 최대 체력에 더함, gold 금화 배, add 날리고 찍는 것에 더함, cd 공격 간격 배, dodge 저절로 피하는 간격(초) */
const HERO = {
    lib: { n: '견습 사서', art: 'hero', w: 'quill', d: '두루 무난해요' },
    post: { n: '우체부', art: 'post', w: 'mail', d: '걸음이 15% 빠르고, 체력은 5 적어요', spd: 1.15, max: -5 },
    guard: { n: '순찰 할아버지', art: 'guard', w: 'lamp', d: '체력이 35 많고, 걸음은 6% 느려요', spd: .94, max: 35 },
    imp: { n: '꼬마 도깨비', art: 'imp', w: 'club', d: '금화를 두 배로 받고, 체력이 5 많아요', gold: 2, max: 5 },
    printer: { n: '인쇄공', art: 'printer', w: 'type', d: '날리고 찍는 것이 하나 많고, 공격은 20% 뜸해요', add: 1, cd: 1.2 },
    rabbit: { n: '달토끼', art: 'rabbit', w: 'bell', d: '20초마다 한 번, 맞을 것을 깡충 피해요', dodge: 20 },
};
/* 재주: 단추를 눌러 쓰는 것. cd 다시 쓸 때까지(초) */
const SKILL = {
    roll: { n: '구르기', ic: 'sRoll', cd: 7, d: '가던 쪽으로 빠르게 굴러요. 구르는 동안은 안 다쳐요' },
    wind: { n: '책장 바람', ic: 'sWind', cd: 16, d: '둘레의 적을 멀리 날려 보내고, 날아오던 것도 지워요' },
    clock: { n: '시간 멈춤', ic: 'sClock', cd: 34, d: '3초 동안 적이 모두 멈춰요. 보스도 멈춰요' },
    twin: { n: '분신', ic: 'sTwin', cd: 30, d: '6초 동안 그림자가 곁에서 똑같이 공격해요' },
};

/* ───────── 상태 ───────── */
/* 수백 개씩 생겼다 사라지는 것은 버리지 않고 다시 씀 (쓰레기 모으기로 화면이 끊기지 않게) */
class Pool {
    constructor() { this.a = []; this.spare = []; }
    get() { const o = this.spare.pop() || {}; this.a.push(o); return o; }
    cut(i) { const a = this.a, o = a[i], last = a.pop(); if (i < a.length) a[i] = last; this.spare.push(o); }
    clear() { while (this.a.length) this.spare.push(this.a.pop()); }
}
const foes = new Pool, bolts = new Pool, gems = new Pool, blots = new Pool;     // 적 · 날아가는 내 공격 · 조각과 금화 · 적이 쏜 것
const drops = new Pool, pools = new Pool, cuts = new Pool, traps = new Pool;    // 떨어지는 도장과 잉크병 · 먹물 웅덩이 · 휘두르거나 터진 자리 · 곧 터질 자리
const bits = new Pool, nums = new Pool, marks = new Pool;                       // 튀는 조각 · 피해 숫자 · 바닥 자국
let items = [];                                                                 // 바닥에 놓인 물건 (차·자석·지우개·상자)
const view = { w: 410, h: 760, z: 1, lift: 0 };                                 // 보이는 넓이(게임 안의 길이)와 배율: seogo-draw.js가 채움. lift: 주인공을 가운데보다 위에 보일 때
/* 화면 쪽이 채움. 자동 시험 때는 아무 일도 하지 않음 */
const say = { toast() {}, sound() {}, open() {}, relic() {}, shop() {}, scene() {}, end() {}, buzz() {} };
let G;                        // 지금 판
let lite = false;             // 느린 기기에서 그릴 것을 줄임 (피해 숫자 · 튀는 조각 · 바닥 자국 · 흩어진 조각)

/* bot: true면 저절로 움직임, 'show'면 고르기 화면 뒤에서 도는 판 (쓰러지지 않음). power: 금화로 키운 힘 {hp: 2, …}
   고른 것: stage 스테이지, hero 캐릭터, skill 재주('' 없음), open 해금한 무기와 물건, deep 깊은 밤 단계, coat 입은 옷('' 처음 옷, 모습만 바뀜) */
function reset(bot = false, power = {}, { stage = 'lib', hero = 'lib', skill = '', open = [], deep = 0, coat = '' } = {}) {
    for (const p of [foes, bolts, gems, blots, drops, pools, cuts, traps, zones, bits, nums, marks, fires]) p.clear();
    items = [];
    head.fill(-1);   // 격자를 비워 두지 않으면 첫 걸음에 0번 칸을 끝없이 맴돎
    G = {
        mode: 'play', bot, bench: false, t: 0, end: 0,                                 // mode: play · level(고르는 중) · pause · down(쓰러짐) · dawn(새벽) · over
        x: 0, y: 0, ix: 0, iy: 0, face: 1, walk: 0,                                    // 자리, 누른 방향, 보는 쪽
        hp: 100, inv: 0, hit: 0, life: 1 + (power.life || 0), by: '',                  // 체력, 안 다치는 시간, 다시 일어날 수 있는 횟수, 마지막에 때린 적
        lv: 1, xp: 0, need: needFor(1), pend: 0, chests: 0, roll: 2 + (power.roll || 0),   // 레벨, 고를 차례가 남은 수, 그중 상자, 다시 뽑기
        w: [], tl: {}, more: { atk: 0, hp: 0 }, power,                                 // 무기, 도구, 끝없는 강화, 금화로 키운 힘
        kills: 0, gold: 0, down: 0, dmg: {},                                           // 처치, 금화, 잠재운 보스 수, 무기마다 준 피해
        ev: 0, sp: 0, boss: null, uid: 0, odd: 0, dragon: null, cat: null,
        shake: 0, wipe: 0, pulse: 0, think: 0, clumsy: false,
        stage, hero, skill, open, boxes: 0, beat: false,                               // 고른 것, 연 상자 수, 마지막 보스를 잠재웠는지
        scd: 0, dash: 0, dx: 1, dy: 0, freeze: 0, twin: 0, buff: 0, hop: 0,            // 재주를 다시 쓸 때까지, 구르는·멈춘·분신이 있는·공격이 두 배인·깡충 뛰는 시간
        next: 6, gust: 0, gdir: 1, dodged: -99, guarded: -99, luck: false, demo: 0,    // 스테이지의 다음 일, 눈보라와 그 쪽, 달토끼와 골무가 막은 시각, 금화 방망이, 보여 주기 판의 적 수
        plan: draft(), late: null, quest: null, feats: 0, curse: 0, baby: null, door: false, brew: 0, forge: '',     // 사건: 이 판에 나올 넷, 미뤄 둔 것, 지금 것, 해낸 수, 금지된 책이 펼쳐진 시간, 따라다니는 아기 유령, 상인 앞인지, 상인에게 산 차와 숫돌
        rel: [], due: 0, wait: 0, offer: null, still: 0, fx: 0, fy: 0, lag: 0, lagAt: -99,                     // 유물: 가진 것, 고를 차례가 남은 수, 고를 때까지, 고르던 셋, 멈춰 선 시간, 마지막 불길 자리, 느려진 시간
        deep, coat, kit: [], rice: 0, scene: null, endless: false, base: 0, rounds: 0, ee: 0,                     // 깊은 밤 단계, 옷, 챙긴 준비물, 남은 주먹밥, 보스를 크게 보여 주는 중, 끝없는 밤과 그때까지의 금화·보스 차례·일 차례
    };
    calc();
    arm(HERO[hero].w);
}
const arm = k => G.w.push({ k, l: 1, e: false, cd: .3, a: 0, on: 0, vis: 0, p: 0, r: 0, n: 0 });
const weapon = k => G.w.find(w => w.k === k);
const stat = w => w.e ? WEAP[w.k].e : WEAP[w.k].s[w.l - 1];

/* 도구·강화·키운 힘을 합친 값 */
function calc() {
    const l = k => G.tl[k] || 0, p = k => G.power[k] || 0, h = HERO[G.hero], was = G.m ? G.m.max : 0;
    G.m = {
        cd: (1 - .09 * l('coffee')) * (1 - .03 * p('cd')) * (h.cd || 1),
        n: l('mark') + (h.add || 0),
        area: 1 + .12 * l('glass'),
        spd: 148 * (1 + .09 * l('shoes') + .03 * p('spd')) * (h.spd || 1),
        max: 100 + (h.max || 0) + 20 * l('coat') + 10 * p('hp') + 8 * G.more.hp + 15 * G.brew,
        arm: l('coat'),
        reach: 48 * (1 + .4 * l('clip') + .2 * p('pick')),
        xp: 1 + .06 * l('clip') + .05 * p('xp'),
        slow: 1 - .06 * l('sand'),
        dur: 1 + .15 * l('sand'),
        crit: .08 * l('pencil'),
        dmg: 1 + .1 * l('wax') + .04 * p('atk') + .04 * G.more.atk,
        regen: .25 * l('milk'),
        gold: (1 + .15 * p('gold')) * (1 + .15 * l('yeop')) * (h.gold || 1),
    };
    boons(G.m);
    if (G.t === 0 && !G.w.length) G.hp = G.m.max;
    else if (G.m.max > was) G.hp += G.m.max - was;
    else G.hp = Math.min(G.hp, G.m.max);
}
const needFor = l => Math.round(5 + (l - 1) * 4.6 + (l - 1) ** 2 * .72);

/* ───────── 가까운 적 찾기: 48칸 격자에 나눠 담음 (적 300마리에서도 가볍게) ───────── */
const CELL = 48, head = new Int16Array(4096), next = new Int16Array(700), found = [];
const slot = (cx, cy) => (cx & 63) | ((cy & 63) << 6);
function regrid() {
    head.fill(-1);
    for (let i = 0; i < foes.a.length; i++) {
        const e = foes.a[i], k = slot(Math.floor(e.x / CELL), Math.floor(e.y / CELL));
        next[i] = head[k];
        head[k] = i;
    }
}
/* 원에 닿은 적들. 돌려주는 배열은 다음에 부를 때 다시 쓰이므로 겹쳐 부르지 않기 */
function near(x, y, r) {
    found.length = 0;
    const R = r + 42;
    const x0 = Math.floor((x - R) / CELL), x1 = Math.floor((x + R) / CELL), y0 = Math.floor((y - R) / CELL), y1 = Math.floor((y + R) / CELL);
    for (let cy = y0; cy <= y1; cy++) for (let cx = x0; cx <= x1; cx++) for (let i = head[slot(cx, cy)]; i >= 0; i = next[i]) {
        const e = foes.a[i];
        if (!e || e.dead) continue;
        const dx = e.x - x, dy = e.y - y, q = r + e.r;
        if (dx * dx + dy * dy < q * q) found.push(e);
    }
    return found;
}
/* 화면 안에서 나와 가까운 순서로 n마리 */
function closest(n, max = 420) {
    const out = [];
    for (const e of foes.a) {
        if (e.dead || Math.abs(e.x - G.x) > view.w / 2 + 10 || Math.abs(e.y - G.y) > view.h / 2 + 10) continue;
        const d = hyp(e.x - G.x, e.y - G.y) - e.r;
        if (d > max) continue;
        let i = out.length;
        while (i > 0 && out[i - 1].dd > d) i--;
        if (i < n) { e.dd = d; out.splice(i, 0, e); if (out.length > n) out.pop(); }
    }
    return out;
}

/* ───────── 적이 나오는 때 ───────── */
/* 3분대(첫 보스)에 고비가 몰리지 않고 뒤로 갈수록 오르게 맞춤: 5분을 넘긴 판도 여섯에 하나는 새벽 전에 쓰러짐 (tests/sim_seogo.py show로 확인) */
const tough = t => { const m = t / 60; return 1 + m * .3 + m ** 2 * .03 + m ** 3 * .041; };     // 시간이 갈수록 단단해짐
const bite = t => (1 + t / 60 * .03 + (t / 60) ** 2 * .004) * (1 + (STAGES[G.stage].hard - 1) * .4) * (.5 + grim() * .5);     // 시간이 갈수록 아파짐
const crowd = t => Math.min(230, 12 + t * .32 + Math.max(0, t - 240) * .24) * (G.boss ? [.35, .55, .7][G.boss.b.boss - 1] : 1);     // 한꺼번에 나와 있는 수. 보스가 있으면 줄임 (첫 보스 때 가장 많이)
const FIRST = 10;     // 시작하자마자 둘레에서 다가오는 책벌레

/* 화면 바로 밖 아무 데나. 걷고 있으면 절반은 걷는 쪽에서 (한쪽으로 달아나기만 해서는 못 버티게) */
function place(e, m = 40) {
    const w = view.w / 2 + m, h = view.h / 2 + m;
    if (hyp(G.ix, G.iy) > .3 && Math.random() < .5) {
        const a = Math.atan2(G.iy, G.ix) + rnd(-.75, .75), c = Math.cos(a), s = Math.sin(a);
        const k = Math.min(w / Math.max(1e-3, Math.abs(c)), h / Math.max(1e-3, Math.abs(s)));
        e.x = G.x + c * k;
        e.y = G.y + s * k;
        return;
    }
    const p = rnd(2 * (w + h));
    const [x, y] = p < w ? [rnd(-w, w), -h] : p < 2 * w ? [rnd(-w, w), h] : p < 2 * w + h ? [-w, rnd(-h, h)] : [w, rnd(-h, h)];
    e.x = G.x + x;
    e.y = G.y + y;
}
function spawn(k, x, y) {
    if (foes.a.length > 560) return null;
    const b = MOB[k], e = foes.get();
    e.k = k; e.b = b; e.id = ++G.uid; e.r = b.r;
    e.hp = e.mh = b.hp * (b.boss ? 1 : tough(G.t) * grim()) * STAGES[G.stage].hard * (deeper(1) ? 1.25 : 1);
    e.grow = 1;
    e.v = b.v * (b.boss ? 1 : rnd(.9, 1.12) * (1 + G.t / 1800) * (deeper(3) ? 1.15 : 1));
    e.fl = 0; e.kx = e.ky = 0; e.slow = 0; e.stun = 0; e.dead = e.gone = false; e.dd = 0;     // 맞아서 하얘진 시간, 밀려나는 빠르기, 느려진·멈춘 시간
    e.st = 0; e.tm = rnd(.6, 1.8); e.ph = rnd(TAU); e.dir = 1; e.vx = e.vy = 0; e.ax = e.ay = 0; e.life = 9; e.age = 0; e.cy = 0; e.two = 0; e.act = 0;     // two: 둘째 모습인지, act: 그 뒤로 고른 행동 수
    if (e.c) e.c.fill(0); else e.c = [0, 0, 0, 0, 0, 0];     // 무기마다 다시 때릴 수 있는 시각
    if (x === undefined) place(e); else { e.x = x; e.y = y; }
    return e;
}
function happen([, what, n]) {
    if (what === 'bats') {
        const a = rnd(TAU), R = hyp(view.w, view.h) / 2 + 60;
        for (let i = 0; i < n; i++) {
            const e = spawn('bat', G.x + Math.cos(a) * R + rnd(-90, 90), G.y + Math.sin(a) * R + rnd(-90, 90));
            if (!e) return;
            const g = Math.atan2(G.y - e.y, G.x - e.x) + rnd(-.12, .12);
            e.vx = Math.cos(g) * e.v;
            e.vy = Math.sin(g) * e.v;
            e.life = Math.max(9, 2 * R / e.v + 1);     // 화면을 다 가로지를 때까지
        }
        say.toast('먼지 박쥐 떼가 날아와요');
    } else if (what === 'ring') {
        surround(n);
        say.toast('둘러싸였어요! 한쪽을 뚫으세요');
    } else if (what === 'golem') {
        spawn('golem');
        if (deeper(5)) spawn('golem');
        say.toast(deeper(5) ? '잉크 골렘 둘: 모두 쓰러뜨리면 상자를 떨어뜨려요' : '잉크 골렘: 쓰러뜨리면 상자를 떨어뜨려요');
        say.sound('big');
    } else if (what === 'march') {
        march(n);
        say.toast('활자 병정이 줄지어 지나가요');
    } else if (what === 'gift') gift(n);
    else if (what === 'quest') G.late = n;     // 보스가 있으면 끝난 뒤에 시작함
    else wake(what === 'boss' ? STAGES[G.stage].boss : what);
}
/* 둘레를 에워싸고 다가옴 */
function surround(n) {
    const R = Math.min(view.w, view.h) / 2 + 70, other = G.t > 400 ? 'ghost' : STAGES[G.stage].foes[1];
    for (let i = 0; i < n; i++) {
        const a = i / n * TAU, e = spawn(G.t > 200 && i % 3 === 0 ? other : 'worm', G.x + Math.cos(a) * R, G.y + Math.sin(a) * R);
        if (e) e.v *= .8;
    }
}
/* 보스가 깨어남. 앞 보스가 아직 있으면 물러감 (join이면 함께 있음: 끝없는 밤). quiet: 등장 장면 없이 (이어서 할 때) */
function wake(k, hp, { join = false, quiet = false } = {}) {
    if (G.boss && !join) { for (const o of lords()) o.dead = o.gone = true; quell(); }
    if (G.quest) endQuest(false, true);
    const e = spawn(k, G.x, G.y - view.h / 2 - 90);
    if (!e) return null;
    if (hp) e.hp = hp;
    e.tm = 2.4;
    if (!join || !G.boss) G.boss = e;
    if (quiet) return e;
    say.sound('boss');
    present(RANK[e.b.boss], e.b.n, SECOND[k].hello, [e.k], false);
    return e;
}
const josa = (w, a, b) => w + ((w.charCodeAt(w.length - 1) - 44032) % 28 ? a : b);   // 받침이 있으면 a
function gift(k, x, y) {
    const a = rnd(TAU), r = Math.min(view.w, view.h) * .36;
    items.push({ k, x: x ?? G.x + Math.cos(a) * r, y: y ?? G.y + Math.sin(a) * r, t: 0 });
}
function kind(t) {
    let r = Math.random();
    for (const [k, from, ramp, share] of STAGES[G.stage].mix) {
        if (t < from) continue;
        r -= share * Math.min(1, .3 + (t - from) / ramp * .7);
        if (r < 0) return k === 'scribe' && G.scribes > 6 ? 'worm' : k;   // 멀리서 쏘는 적은 한꺼번에 일곱까지만
    }
    return 'worm';
}
function wave(dt) {
    STAGES[G.stage].tick(dt);
    if (G.endless) nightfall(dt);
    else if (!G.demo) {
        if (!G.ev && G.t <= dt) for (let i = 0; i < FIRST; i++) { const a = (i + rnd(.8)) / FIRST * TAU, r = rnd(230, 330); spawn('worm', G.x + Math.cos(a) * r, G.y + Math.sin(a) * r); }     // 화면 끝에서 걸어오면 10초 넘게 비어 있어서
        while (G.ev < EVENTS.length && G.t >= EVENTS[G.ev][0]) happen(EVENTS[G.ev++]);
        for (const e of EXTRA) if (G.t >= e[0] && G.t - dt < e[0] && (e[3] ? e[3] === G.stage : G.open.includes(e[2]))) happen(e);
    }
    G.sp -= dt;
    if (G.sp > 0) return;
    G.sp = .24;
    G.scribes = 0;
    for (const e of foes.a) if (e.k === 'scribe') G.scribes++;
    const twice = G.curse > 0 ? 2 : 1;     // 금지된 책이 펼쳐진 동안
    let n = Math.min((G.demo || Math.min(300, crowd(G.t) * twice)) - foes.a.length, (.75 + G.t / 125) * twice);
    while (n-- > 0) spawn(kind(G.t));
}

/* ───────── 스테이지 ─────────
   boss 마지막 보스, foes 거기에만 나오는 적 둘, hard 적이 단단한 정도, mix 섞이는 적 (모양은 MIX와 같음), tick 바닥 장치 */
const STAGES = {
    lib: { n: '큰 서고', ic: 'stLib', boss: 'boss', d: '바닥 장치가 없는 처음 스테이지예요', foes: ['worm', 'ink'], hard: 1, mix: MIX, tick() {} },
    yard: {
        n: '눈 내린 안마당', ic: 'stYard', boss: 'snowman', d: '눈보라가 불면 한쪽으로 밀려요', foes: ['snow', 'icicle'], hard: 1,
        mix: [['snow', 0, 120, .24], ['icicle', 90, 120, .11], ['crane', 200, 90, .06], ['scribe', 240, 120, .05], ['ghost', 380, 120, .14]],
        tick(dt) {
            if (G.gust > 0) { G.gust -= dt; const p = Math.min(1, G.gust, 5 - G.gust) * 58 * G.gdir; G.x += p * dt; for (const e of foes.a) if (!e.b.boss) e.x += p * .8 * dt; for (const g of gems.a) g.x += p * .5 * dt; }
            else if ((G.next -= dt) < 0) { G.next = rnd(12, 20); gust(); }
        },
    },
    press: {
        n: '지하 인쇄소', ic: 'stPress', boss: 'presser', d: '바닥에서 뜨거운 김이 솟아요. 적도 함께 데어요', foes: ['gear', 'soldier'], hard: 1.27,
        mix: [['soldier', 0, 120, .22], ['gear', 85, 110, .11], ['mimic', 130, 90, .1], ['ember', 280, 120, .08], ['ghost', 380, 120, .12]],
        tick(dt) {
            if ((G.next -= dt) > 0) return;
            G.next = rnd(3.2, 5);
            for (let i = 0; i < 3; i++) trap(G.x + (i ? rnd(-160, 160) : G.ix * 90), G.y + (i ? rnd(-220, 220) : G.iy * 90), 46, 1.25 + i * .15, 13, '뜨거운 김', 'steam');
        },
    },
    sky: {
        n: '옥상 천문대', ic: 'stSky', boss: 'fox', d: '별똥별이 떨어져요. 떨어진 자리에 큰 조각이 남아요', foes: ['comet', 'shade'], hard: 1.5,
        mix: [['comet', 15, 90, .2], ['shade', 70, 120, .16], ['crane', 170, 90, .08], ['scribe', 240, 120, .05], ['ghost', 380, 120, .12]],
        tick(dt) { if ((G.next -= dt) > 0) return; G.next = rnd(2.4, 4.2); fall(G.x + rnd(-150, 150), G.y + rnd(-200, 200), 1.5); },
    },
};
function gust() { if (G.gust > 0) return; G.gust = 5; G.gdir = Math.random() < .5 ? -1 : 1; say.toast('눈보라가 불어요. 반대쪽으로 버티세요'); say.sound('wipe'); }
function fall(x, y, wait) { trap(x, y, 44, wait, 15, '별똥별', 'star'); }

/* ───────── 적의 움직임 ───────── */
function blot(x, y, a, v, d, by, k = 'blot') {
    if (blots.a.length > 160) return;
    const b = blots.get();
    v *= 1 - .2 * (G.tl.tassel || 0);
    b.k = k; b.x = x; b.y = y; b.vx = Math.cos(a) * v; b.vy = Math.sin(a) * v; b.d = d * bite(G.t); b.by = by; b.t = 0;
}
/* k: steam 뜨거운 김, star 별똥별, arm 먹물 팔, frost 얼음, 없으면 불기둥 */
function trap(x, y, r, wait, d, by, k = '') {
    const z = traps.get();
    z.x = x; z.y = y; z.r = r; z.t = z.w = wait; z.d = d; z.by = by; z.k = k;
}
let mvx = 0, mvy = 0;     // 지금 움직이는 적의 빠르기 (아래 함수들이 고침)

/* 종이 학: 붉은 선을 보인 뒤 그쪽으로 돌진 */
function craneMove(e, dt, dx, dy, d) {
    e.tm -= dt;
    if (e.st === 0) { if (e.tm < 0 && d < 230 && d > 50) { e.st = 1; e.tm = .7; } }
    else if (e.st === 1) {
        mvx = mvy = 0;
        if (e.tm > .22) { e.ax = dx / d; e.ay = dy / d; }
        if (e.tm < 0) { e.st = 2; e.tm = .7; }
    } else {
        mvx = e.ax * 310;
        mvy = e.ay * 310;
        if (e.tm < 0) { e.st = 0; e.tm = rnd(1.3, 2.4); }
    }
}
/* 덥석 책: 웅크렸다가 입을 벌리고 껑충 뜀 */
function mimicMove(e, dt, dx, dy, d) {
    e.tm -= dt;
    if (e.st === 0) {
        mvx = mvy = 0;
        if (e.tm < 0) { const a = Math.atan2(dy, dx) + rnd(-.25, .25); e.ax = Math.cos(a); e.ay = Math.sin(a); e.st = 1; e.tm = .42; }
    } else {
        mvx = e.ax * 235;
        mvy = e.ay * 235;
        if (e.tm < 0) { e.st = 0; e.tm = rnd(.5, .95); }
    }
}
/* 유령 서기: 멀찍이 서서 먹물을 쏨 */
function scribeMove(e, dt, dx, dy, d) {
    if (d < 150) { mvx = -mvx; mvy = -mvy; } else if (d < 215) { mvx = dy / d * e.v * .5 * e.cy; mvy = -dx / d * e.v * .5 * e.cy; }
    if (!e.cy) e.cy = Math.random() < .5 ? 1 : -1;
    e.tm -= dt;
    if (e.tm > 0 || d > 300) return;
    const a = Math.atan2(dy, dx);
    if (G.t > 420) for (const o of [-.22, .22]) blot(e.x, e.y, a + o, 128, 7, e.b.n);
    else blot(e.x, e.y, a, 132, 7, e.b.n);
    e.tm = rnd(3, 4.4);
    say.sound('blot');
}
/* 불씨: 가까이 오면 멈춰서 부풀다가 터짐. 그 전에 쓰러뜨리면 터지지 않음 */
const FUSE = .8, BLAST = 62;
function emberMove(e, dt, dx, dy, d) {
    if (e.st === 0) { if (d < 54) { e.st = 1; e.tm = FUSE; } return; }
    mvx = mvy = 0;
    if ((e.tm -= dt) > 0) return;
    e.dead = e.gone = true;
    burst(e.x, e.y, BLAST, '#ff8a3d');
    if (d < BLAST + 6) hurt(e.b.dmg * bite(G.t), e.b.n);
    for (const o of near(e.x, e.y, BLAST)) if (o !== e) hit(o, 30 * tough(G.t), ...push(o, e.x, e.y, 200), 'ember', true);
}
/* 보스 셋: tm이 다 되면 다음 행동을 고름 */
function bossMove(e, dt, dx, dy, d) {
    if (e.st === 4) { casting(e, dt, dx, dy); return; }
    const rage = e.hp < e.mh * .45 ? .72 : 1;     // 체력이 절반 아래면 더 서두름
    if (e.st === 1) {                             // 겨눔: 붉은 선
        mvx = mvy = 0;
        if (e.tm > .3) { e.ax = dx / d; e.ay = dy / d; }
    } else if (e.st === 2) { mvx = e.ax * 350; mvy = e.ay * 350; }     // 돌진
    else if (e.st === 3) {                        // 촛대 도깨비: 돌면서 불을 뿌림
        mvx *= .25;
        mvy *= .25;
        if ((e.life -= dt) < 0) { e.life = .13; e.ph2 = (e.ph2 || 0) + .47; for (let i = 0; i < 2; i++) blot(e.x, e.y - 20, e.ph2 + i * Math.PI, 118, 10, e.b.n, 'fire'); say.sound('fire'); }
    } else if (d < 120) { mvx *= .5; mvy *= .5; }
    if ((e.tm -= dt) > 0) return;
    if (e.st === 1) { e.st = 2; e.tm = .95; say.sound('plane'); return; }
    e.st = 0;
    if (special(e)) return;
    const turn = e.cy++;
    if (e.k === 'queen') {
        if (turn % 3 === 0) { e.st = 1; e.tm = .95; return; }
        if (turn % 3 === 1) { for (let i = 0; i < 8; i++) spawn('worm', e.x + rnd(-60, 60), e.y + rnd(-30, 60)); e.tm = 1.5 * rage; say.sound('pop'); return; }
        ring(e, 11, 98, 9);
        e.tm = 1.9 * rage;
    } else if (e.k === 'candle') {
        if (turn % 3 === 0) {     // 발밑에 불기둥 예고
            for (let i = 0, n = rage < 1 ? 7 : 5; i < n; i++) trap(G.x + (i ? rnd(-115, 115) : 0), G.y + (i ? rnd(-115, 115) : 0), 44, .95 + i * .13, 15, e.b.n);
            e.tm = 2.3 * rage;
            say.sound('warn');
        } else if (turn % 3 === 1) { e.st = 3; e.life = 0; e.tm = 2.4; } else { for (let i = 0; i < 4; i++) spawn('ember', e.x + rnd(-60, 60), e.y + rnd(-20, 50)); e.tm = 1.7 * rage; }
    } else {
        if (turn % 4 === 0) { ring(e, rage < 1 ? 19 : 14, 108, 10); e.tm = 2.1 * rage; }
        else if (turn % 4 === 1) { const a = Math.atan2(dy, dx); for (let i = -2; i <= 2; i++) blot(e.x, e.y, a + i * .24, 152, 10, e.b.n); e.tm = 1.7 * rage; say.sound('blot'); }
        else if (turn % 4 === 2) { for (let i = 0; i < 5; i++) spawn('inkS', e.x + rnd(-50, 50), e.y + rnd(20, 60)); e.tm = 1.4 * rage; }
        else {                    // 먹물로 사라졌다가 다른 쪽에서 나타남
            burst(e.x, e.y, 70, '#57428a');
            const a = rnd(TAU);
            e.x = G.x + Math.cos(a) * 210;
            e.y = G.y + Math.sin(a) * 210;
            burst(e.x, e.y, 70, '#57428a');
            e.tm = .9;
        }
    }
}
function ring(e, n, v, d) {
    const o = rnd(TAU);
    for (let i = 0; i < n; i++) blot(e.x, e.y, o + i / n * TAU, v, d, e.b.n);
    say.sound('blot');
}
const MOVE = {     // 해금한 스테이지의 적이 움직이는 법 (moveFoes가 부름)
    /* 눈덩이: 굴러올수록 커짐 */
    snow(e) { e.grow = 1 + Math.min(.95, e.age * .075); e.r = 13 * e.grow; mvx *= 1 + e.age * .012; mvy *= 1 + e.age * .012; },
    /* 고드름: 껑충껑충 */
    icicle(e, dt, dx, dy, d) { mimicMove(e, dt * 1.25, dx, dy, d); if (e.st) { mvx *= .72; mvy *= .72; } },
    /* 톱니 벌레: 붉은 선을 보인 뒤 멀리 굴러감 */
    gear(e, dt, dx, dy, d) { craneMove(e, dt, dx, dy, d); if (e.st === 2) { mvx *= .9; mvy *= .9; } },
    /* 활자 병정: 줄지어 나온 병정은 곧게 지나감 */
    soldier(e, dt) { if (!e.vx && !e.vy) return; mvx = e.vx; mvy = e.vy; if ((e.life -= dt) < 0) e.vx = e.vy = 0; },
    /* 별똥이: 크게 휘며 달려듦 */
    comet(e, dt, dx, dy, d) { const a = Math.atan2(dy, dx) + Math.sin(e.age * 3.2 + e.id) * (d > 60 ? 1.15 : .2); mvx = Math.cos(a) * e.v * 1.25; mvy = Math.sin(a) * e.v * 1.25; },
    /* 그림자 사서: 내가 움직이는 쪽과 거꾸로 */
    shade() { mvx = mvx * .62 - G.ix * G.m.spd * .62; mvy = mvy * .62 - G.iy * G.m.spd * .62; },
    snowman(e, dt, dx, dy, d) {
        if (!bossWalk(e, dt, dx, dy, d)) return;
        const rage = e.hp < e.mh * .45 ? .72 : 1, turn = e.cy++ % 4, a = Math.atan2(dy, dx);
        if (turn === 0) { for (let i = -3; i <= 3; i++) blot(e.x, e.y - 10, a + i * .2, 138 + Math.abs(i) * 8, 10, e.b.n, 'ball'); e.tm = 1.8 * rage; say.sound('swish'); }
        else if (turn === 1) { for (let i = 0; i < 5; i++) spawn('snow', e.x + rnd(-70, 70), e.y + rnd(0, 60)); e.tm = 1.6 * rage; say.sound('pop'); }
        else if (turn === 2) { e.st = 1; e.tm = .95; }
        else { gust(); e.tm = 2.2 * rage; }
    },
    presser(e, dt, dx, dy, d) {
        if (!bossWalk(e, dt, dx, dy, d)) return;
        const rage = e.hp < e.mh * .45 ? .72 : 1, turn = e.cy++ % 3, a = Math.atan2(dy, dx);
        if (turn === 0) { for (let i = 1; i <= 6; i++) for (const s of rage < 1 ? [-.38, 0, .38] : [0]) trap(e.x + Math.cos(a + s) * i * 62, e.y + Math.sin(a + s) * i * 62, 40, .8 + i * .12, 16, e.b.n); e.tm = 2.3 * rage; say.sound('warn'); }
        else if (turn === 1) { const o = rnd(TAU); for (let i = 0; i < 16; i++) blot(e.x, e.y, o + i / 16 * TAU, i % 2 ? 96 : 132, 10, e.b.n, 'type' + i % 8); e.tm = 2 * rage; say.sound('type'); }
        else { march(6, e.x, e.y); e.tm = 2 * rage; }
    },
    fox(e, dt, dx, dy, d) {
        if (e.st === 3) { mvx *= .2; mvy *= .2; if ((e.life -= dt) < 0) { e.life = .1; e.ph2 = (e.ph2 || 0) + .36; for (let i = 0; i < 3; i++) blot(e.x, e.y, e.ph2 + i * TAU / 3, 112, 10, e.b.n, 'wisp'); say.sound('fire'); } }
        if (!bossWalk(e, dt, dx, dy, d)) return;
        const rage = e.hp < e.mh * .45 ? .72 : 1, turn = e.cy++ % 4;
        if (turn === 0) { e.st = 3; e.life = 0; e.tm = 2.2; }
        else if (turn === 1) { burst(e.x, e.y, 80, '#8b7bea'); const a = rnd(TAU); e.x = G.x + Math.cos(a) * 200; e.y = G.y + Math.sin(a) * 200; burst(e.x, e.y, 80, '#8b7bea'); e.tm = .8; }
        else if (turn === 2) { e.st = 1; e.tm = .95; }
        else { for (let i = 0; i < 5; i++) fall(G.x + rnd(-130, 130), G.y + rnd(-130, 130), .9 + i * .16); e.tm = 2 * rage; }
    },
};
/* 새 보스가 같이 쓰는 것: 겨눔 → 돌진. 다음 행동을 고를 때가 되면 true */
function bossWalk(e, dt, dx, dy, d) {
    if (e.st === 4) { casting(e, dt, dx, dy); return false; }
    if (e.st === 1) { mvx = mvy = 0; if (e.tm > .3) { e.ax = dx / d; e.ay = dy / d; } }
    else if (e.st === 2) { mvx = e.ax * 340; mvy = e.ay * 340; }
    else if (d < 120) { mvx *= .5; mvy *= .5; }
    if ((e.tm -= dt) > 0) return false;
    if (e.st === 1) { e.st = 2; e.tm = .95; say.sound('plane'); return false; }
    e.st = 0;
    return !special(e);
}
/* 활자 병정이 줄지어 지나감 */
function march(n, x, y) {
    const a = x === undefined ? pick([0, Math.PI, Math.PI / 2, -Math.PI / 2]) : Math.atan2(G.y - y, G.x - x), c = Math.cos(a), s = Math.sin(a), R = x === undefined ? hyp(view.w, view.h) / 2 : 0;
    const x0 = x ?? G.x - c * R, y0 = y ?? G.y - s * R;
    for (let i = 0; i < n; i++) for (const side of [-1, 1]) {
        const e = spawn('soldier', x0 - c * i * 34 - s * side * 20, y0 - s * i * 34 + c * side * 20);
        if (e) { e.vx = c * 92; e.vy = s * 92; e.life = Math.max(7, (R + 200) / 92); }     // 나를 지나 조금 더 갈 때까지
    }
}

function moveFoes(dt) {
    const list = foes.a, far = hyp(view.w, view.h) / 2 + 150, ease = Math.exp(-7 * dt);
    for (let i = 0; i < list.length; i++) {
        const e = list[i];
        if (e.dead) continue;
        const dx = G.x - e.x, dy = G.y - e.y, d = hyp(dx, dy) || 1;
        e.ph += dt * (5 + e.b.v * .04);
        e.age += dt;
        if (e.fl > 0) e.fl -= dt;
        if (e.slow > 0) e.slow -= dt;
        if (e.stun > 0) e.stun -= dt;
        mvx = dx / d * e.v;
        mvy = dy / d * e.v;
        if (e.stun <= 0) {
            if (e.k === 'bat') {
                mvx = e.vx + Math.cos(e.ph * .8) * 24;
                mvy = e.vy + Math.sin(e.ph * .8) * 24;
                e.life -= dt;
                if (e.life < 0 || (d > far + 60 && e.life < 6)) e.dead = e.gone = true;
            } else if (e.k === 'crane') craneMove(e, dt, dx, dy, d);
            else if (e.k === 'mimic') mimicMove(e, dt, dx, dy, d);
            else if (e.k === 'scribe') scribeMove(e, dt, dx, dy, d);
            else if (e.k === 'ember') emberMove(e, dt, dx, dy, d);
            else if (e.k === 'ghost') { const k = 1 + Math.min(1, e.age * .05); mvx = mvx * k + dy / d * Math.sin(e.ph * .5) * 26; mvy = mvy * k - dx / d * Math.sin(e.ph * .5) * 26; }
            else if (MOVE[e.k]) MOVE[e.k](e, dt, dx, dy, d);
            else if (e.b.boss) bossMove(e, dt, dx, dy, d);
        } else mvx = mvy = 0;
        const k = (e.slow > 0 ? .62 : 1) * G.m.slow;
        e.x += (mvx * k + e.kx) * dt;
        e.y += (mvy * k + e.ky) * dt;
        e.kx *= ease;
        e.ky *= ease;
        if (Math.abs(mvx) > 4) e.dir = mvx > 0 ? 1 : -1; else if (e.k === 'scribe' || e.st === 1 || e.st === 4) e.dir = dx > 0 ? 1 : -1;
        if (d > far && e.k !== 'bat' && !e.b.boss) place(e);
        else if (e.b.boss && d > far + 120) { e.x = G.x + (e.x - G.x) * .8; e.y = G.y + (e.y - G.y) * .8; }
        if (e.k === 'gold') { if (d < e.r + 14 && !e.dead) die(e); continue; }     // 닿으면 잡힘
        if (d < e.r + 9 && e.stun <= 0 && !e.dead && e.k !== 'ember') hurt(e.b.dmg * bite(G.t), e.b.n);
        if (G.mode !== 'play') return;
    }
    regrid();
    G.odd ^= 1;
    for (let i = G.odd; i < list.length; i += 2) {     // 겹치지 않게 서로 밀어냄 (번갈아 절반씩)
        const e = list[i];
        if (loose(e)) continue;
        const cx = Math.floor(e.x / CELL), cy = Math.floor(e.y / CELL);
        for (let k = 0; k < 5; k++) for (let j = k ? head[slot(cx + (k === 1 ? 1 : k - 3), cy + (k > 1 ? 1 : 0))] : next[i]; j >= 0; j = next[j]) {
            const o = list[j];
            if (loose(o)) continue;
            const dx = o.x - e.x, dy = o.y - e.y, m = (e.r + o.r) * .84, d2 = dx * dx + dy * dy;
            if (d2 >= m * m || d2 < 1e-4) continue;
            const d = Math.sqrt(d2), p = (m - d) * .62 / d, w = o.b.m / (e.b.m + o.b.m);
            e.x -= dx * p * w;
            e.y -= dy * p * w;
            o.x += dx * p * (1 - w);
            o.y += dy * p * (1 - w);
        }
    }
}
const loose = e => e.k === 'bat' || e.k === 'ghost' || e.k === 'gold' || ((e.k === 'crane' || e.k === 'gear') && e.st === 2) || (e.b.boss && e.st === 2);     // 다른 적을 뚫고 다니는 적

/* ───────── 때리고 맞기 ───────── */
const push = (e, x, y, f) => { const d = hyp(e.x - x, e.y - y) || 1; return [(e.x - x) / d * f, (e.y - y) / d * f]; };
function hit(e, dmg, kx, ky, src, quiet) {
    if (e.dead) return;
    const mine = !!(WEAP[src] || RELIC[src]);     // 지우개와 불씨가 터진 것은 내 공격으로 치지 않음
    let big = false;
    if (mine) {
        dmg *= rnd(.9, 1.12) * G.m.dmg * wealth() * (src === G.forge ? 1.25 : 1) * (G.buff > 0 ? 2 : 1) * (e.b.m > 5 ? 1 + .12 * (G.tl.stone || 0) : 1);
        if (G.m.crit && Math.random() < G.m.crit) { dmg *= 2; big = true; }
        G.dmg[src] = (G.dmg[src] || 0) + Math.min(dmg, e.hp);
    }
    e.hp -= dmg;
    e.fl = .09;
    if (e.k !== 'ghost') { const m = Math.max(1, e.b.m); e.kx += kx / m; e.ky += ky / m; }
    if (mine && nums.a.length < (lite ? 8 : 20)) {
        const n = nums.get();
        n.x = e.x + rnd(-6, 6); n.y = e.y - e.r - 6; n.v = Math.max(1, Math.round(dmg)); n.t = 0; n.big = big;
    }
    if (!quiet) say.sound('hit');
    if (turns(e)) turn(e);
    if (e.hp <= 0) die(e);
}
function die(e) {
    e.dead = true;
    e.gone = false;
    G.kills++;
    say.sound('pop');
    const heavy = e.b.m > 5;
    for (let i = 0, n = heavy ? 26 : 5; i < n && bits.a.length < (lite ? 30 : 120); i++) puff(e.x, e.y, e.b.c, heavy ? 190 : 95);
    const s = mark('splat', e.x, e.y + e.r * .5, 5, e.r / 13, rnd(TAU));
    s.c = e.b.c;
    if (e.k === 'ink') for (const side of [-1, 1]) { const o = spawn('inkS', e.x + side * 9, e.y); if (o) { o.kx = side * 120; o.ky = rnd(-60, 60); } }
    else if (e.k === 'icicle') { const o = rnd(TAU); for (let i = 0; i < 4; i++) blot(e.x, e.y, o + i * TAU / 4, 92, 6, e.b.n, 'shard'); }
    if (G.luck && Math.random() < .12) gem(e.x, e.y, 1, true);     // 금 나와라 뚝딱
    if (e.k === 'gold') for (let i = 0; i < 12; i++) gem(e.x + rnd(-44, 44), e.y + rnd(-44, 44), 5, true);
    else if (e.k === 'golem' && deeper(5) && foes.a.some(o => o.k === 'golem' && !o.dead)) G.shake = 6;     // 그믐밤: 상자는 둘 가운데 나중에 쓰러진 것만
    else if (e.k === 'golem') {
        gift('chest', e.x, e.y);
        G.shake = 6;
        for (let i = 0; i < 6; i++) gem(e.x + rnd(-34, 34), e.y + rnd(-34, 34), 5 + Math.floor(G.t / 90));
        for (let i = 0; i < 4; i++) gem(e.x + rnd(-34, 34), e.y + rnd(-34, 34), 2, true);
    } else if (e.b.boss) {
        G.boss = lords()[0] || null;
        G.down++;
        if (e.b.boss === 3) G.beat = true;
        else if (G.rel.length + G.due < holds()) { G.due++; G.wait = 1.1; }     // 유물 고르기는 쓰러지는 모습을 보인 뒤에
        if (!G.boss) quell();
        G.shake = 12;
        gift('chest', e.x, e.y);
        for (let i = 0; i < 14; i++) gem(e.x + rnd(-70, 70), e.y + rnd(-70, 70), 10 * e.b.boss);
        for (let i = 0; i < 10; i++) gem(e.x + rnd(-70, 70), e.y + rnd(-70, 70), 3, true);
        say.toast(`${josa(named(e), '을', '를')} 잠재웠어요`);
        say.sound('win');
    } else {
        crumb(e.x, e.y, e.b.xp);
        if (Math.random() < .012) gem(e.x + rnd(-8, 8), e.y + rnd(-8, 8), 2, true);
        if (Math.random() < .003 && G.hp < G.m.max * .6) gift('tea', e.x, e.y);
        if (Math.random() < .0005) { const k = pick(Object.keys(USE)); if (G.open.includes(k)) gift(k, e.x, e.y); }
    }
}
function puff(x, y, c, v) {
    const p = bits.get(), a = rnd(TAU), s = rnd(.3, 1) * v;
    p.x = x; p.y = y; p.vx = Math.cos(a) * s; p.vy = Math.sin(a) * s; p.t = 0; p.l = rnd(.25, .5); p.c = c; p.s = rnd(2, 5);
}
function mark(k, x, y, l, s, o) {
    if (marks.a.length > (lite ? 12 : 32)) marks.cut(0);
    const m = marks.get();
    m.k = k; m.x = x; m.y = y; m.t = 0; m.l = l; m.s = s; m.o = o; m.c = '';
    return m;
}
/* 터진 자리: 둥글게 퍼지는 고리와 튀는 조각 */
function burst(x, y, r, c) {
    const q = cuts.get();
    q.k = 'boom'; q.x = x; q.y = y; q.r = r; q.c = c; q.t = 0; q.w = .28;
    for (let i = 0; i < 9 && bits.a.length < (lite ? 30 : 120); i++) puff(x, y, c, 170);
    say.sound('boom');
}
/* 작은 적이 남긴 조각: 가까이 놓인 것이 있으면 거기에 합침 (바닥이 조각으로 뒤덮여 적의 공격이 안 보이지 않게). 보스와 골렘이 쏟는 것은 그대로 흩어짐 */
const JOIN = 44;
function crumb(x, y, v) {
    for (const g of gems.a) if (!g.coin && !g.p && Math.abs(g.x - x) < JOIN && Math.abs(g.y - y) < JOIN) { g.v += v; return; }
    gem(x, y, v);
}
function gem(x, y, v, coin = false) {
    if (gems.a.length > (lite ? 110 : 230)) {     // 너무 많으면 있던 조각에 합침
        const o = pick(gems.a);
        if (o.coin === coin) { o.v += v; return; }
        if (gems.a.length > 300) return;
    }
    const g = gems.get();
    g.x = x; g.y = y; g.v = v; g.coin = coin; g.p = 0; g.t = rnd(TAU);
}
function hurt(d, by) {
    if (G.inv > 0 || G.bench || G.mode !== 'play' || G.dash > 0 || G.freeze > 0) return;
    const h = HERO[G.hero];
    if (h.dodge && G.t - G.dodged > h.dodge) { G.dodged = G.t; G.inv = 1; G.hop = .4; say.toast('깡충! 피했어요'); say.sound('plane'); return; }
    if (G.tl.thimble && G.t - G.guarded > 30 - 5 * G.tl.thimble) { G.guarded = G.t; G.inv = .9; burst(G.x, G.y, 40, '#ff8db0'); return; }     // 골무가 막아 줌
    if (G.bot === 'show') { G.inv = .5; return; }
    d = Math.max(1, Math.round(d) - G.m.arm);
    G.hp -= d;
    G.inv = .6;
    G.hit = .6;
    G.shake = Math.max(G.shake, 5);
    G.by = by;
    say.sound('hurt');
    say.buzz(25);
    if (owns('thorn')) spikes();
    if (G.hp > 0 || nibble()) return;
    if (G.life > 0) {     // 다시 일어남: 화면의 작은 적을 지우고 체력 절반
        G.life--;
        G.hp = G.m.max * .5;
        G.inv = 2.5;
        G.hit = 0;
        G.pulse = .4;
        G.wipe = .5;
        G.shake = 10;
        blots.clear();
        say.toast('한 번 더 일어났어요');
        say.sound('heal');
        wipe(.1);
        return;
    }
    G.hp = 0;
    G.mode = 'down';
    G.end = 1.3;
    for (let i = 0; i < 24; i++) puff(G.x, G.y, '#e9523f', 160);
}
/* 화면 안의 적을 지움. 골렘은 절반, 보스는 share만큼만 닳음 */
function wipe(share) {
    for (const e of foes.a) {
        if (Math.abs(e.x - G.x) > view.w / 2 + 20 || Math.abs(e.y - G.y) > view.h / 2 + 20) continue;
        hit(e, e.b.boss ? e.mh * share : e.k === 'golem' ? e.mh * .5 : 1e6, 0, 0, 'eraser', true);
    }
}

/* ───────── 무기 ───────── */
function shot(k, a, v, d, pierce, life, r, sc = 1) {
    const s = bolts.get();
    s.k = k; s.a = a; s.d = d; s.pi = pierce; s.l = life; s.r = r; s.sc = sc; s.t = 0; s.to = null; s.tid = 0; s.br = 0; s.twin = false;
    s.x = G.x + Math.cos(a) * 10;
    s.y = G.y - 4 + Math.sin(a) * 10;
    s.vx = Math.cos(a) * v;
    s.vy = Math.sin(a) * v;
    if (s.h) s.h.length = 0; else s.h = [];     // 이미 맞힌 적
    return s;
}
/* 가진 무기를 모두 씀 */
function fire(dt) {
    dt *= pace();
    for (const w of G.w) {
        const n = bolts.a.length;
        FIRE[w.k](w, stat(w), dt);
        if (owns('mirror')) reflect(n);
    }
}
const FIRE = {
    quill(w, s, dt) {
        if ((w.cd -= dt) > 0) return;
        const n = s[1] + G.m.n, list = closest(n);
        if (!list.length) { w.cd = .1; return; }
        w.cd = s[2] * G.m.cd;
        for (let i = 0; i < n; i++) {
            const e = list[i % list.length];
            const a = Math.atan2(e.y - G.y, e.x - G.x) + (w.e ? rnd(-.13, .13) : i >= list.length ? rnd(-.25, .25) : 0);
            shot(w.e ? 'drop' : 'quill', a, w.e ? 560 : 470, s[0], s[3], 1.1, 9 * G.m.area, G.m.area);
        }
        say.sound(w.e ? 'jet' : 'quill');
    },
    orbit(w, s, dt) {
        if (w.e) w.on = 1;
        else if (w.on > 0) { if ((w.on -= dt) <= 0) w.cd = s[3] * G.m.cd; }
        else if ((w.cd -= dt) <= 0) w.on = s[2] * G.m.dur;
        w.vis += ((w.on > 0 ? 1 : 0) - w.vis) * Math.min(1, dt * 8);
        w.a += s[5] * dt;
        w.r = s[4] * G.m.area * w.vis;
        const n = w.n = s[1] + G.m.n;
        if (w.vis < .35) return;
        for (let i = 0; i < n; i++) {
            const a = w.a + i * TAU / n;
            for (const e of near(G.x + Math.cos(a) * w.r, G.y + Math.sin(a) * w.r, (w.e ? 17 : 13) * G.m.area)) {
                if (G.t < e.c[1]) continue;
                e.c[1] = G.t + .42;
                hit(e, s[0], ...push(e, G.x, G.y, 210), 'orbit');
            }
        }
    },
    lamp(w, s, dt) {
        w.r = s[1] * G.m.area;
        w.p *= Math.exp(-6 * dt);
        if ((w.cd -= dt) > 0) return;
        w.cd = s[2] * G.m.cd;
        w.p = 1;
        for (const e of near(G.x, G.y, w.r)) {
            if (w.e) e.slow = .6;
            hit(e, s[0], ...push(e, G.x, G.y, 26), 'lamp', true);
        }
    },
    plane(w, s, dt) {
        if (w.e) { dragon(s, dt); return; }
        if ((w.cd -= dt) > 0) return;
        w.cd = s[2] * G.m.cd;
        const n = s[1] + G.m.n, list = closest(n);
        for (let i = 0; i < n; i++) {
            const e = list[i], a = e ? Math.atan2(e.y - G.y, e.x - G.x) : rnd(TAU);
            shot('plane', a, 430, s[0], 999, 4, 14 * s[3] * G.m.area, s[3] * G.m.area);
        }
        say.sound('plane');
    },
    stamp(w, s, dt) {
        if ((w.cd -= dt) > 0) return;
        const list = closest(60, 380);
        if (!list.length) { w.cd = .2; return; }
        w.cd = s[2] * G.m.cd;
        const n = (w.e ? 1 : s[1]) + (G.m.n > 1 ? 1 : 0);
        for (let i = 0; i < n; i++) {
            let e = pick(list);
            if (w.e) for (let j = 0, best = -1; j < 10; j++) { const o = pick(list), c = near(o.x, o.y, s[3] * .8).length; if (c > best) { best = c; e = o; } }     // 가장 붐비는 곳
            const z = drops.get();
            z.k = 'stamp'; z.x = e.x; z.y = e.y; z.d = s[0]; z.r = s[3] * G.m.area; z.t = .42 + i * .13; z.w = .42; z.e = w.e;
        }
    },
    type(w, s, dt) {
        if ((w.cd -= dt) > 0) return;
        w.cd = s[2] * G.m.cd;
        if (w.e) {
            const n = s[1] + (G.m.n > 1 ? 1 : 0);
            w.a += .34;
            for (let i = 0; i < n; i++) letter(w.a + i * TAU / n, s[0], 1.15);
            if (Math.random() < .3) say.sound('type');
            return;
        }
        const n = s[1] + G.m.n * 2, o = rnd(TAU);
        for (let i = 0; i < n; i++) letter(o + i / n * TAU, s[0], .85);
        say.sound('type');
    },
    pot(w, s, dt) {
        if ((w.cd -= dt) > 0) return;
        const list = closest(16, 300);
        if (!list.length) { w.cd = .2; return; }
        w.cd = s[2] * G.m.cd;
        for (let i = 0, n = s[1] + G.m.n; i < n; i++) {
            const e = pick(list), z = drops.get();
            z.k = 'pot'; z.x0 = G.x; z.y0 = G.y; z.x = e.x + rnd(-14, 14); z.y = e.y + rnd(-14, 14); z.d = s[0]; z.r = s[3] * G.m.area;
            z.dur = s[4] * G.m.dur; z.t = z.w = .5 + i * .09; z.e = w.e;
        }
        say.sound('quill');
    },
    ruler(w, s, dt) {
        if ((w.cd -= dt) > 0) return;
        const r = s[3] * G.m.area, e = closest(1, r + 30)[0];
        if (!e) { w.cd = .1; return; }
        w.cd = s[2] * G.m.cd;
        const a = Math.atan2(e.y - G.y, e.x - G.x), n = s[1] + (G.m.n > 1 ? 1 : 0);
        for (let i = 0; i < n; i++) {
            const q = cuts.get();
            q.k = w.e ? 'compass' : 'ruler'; q.x = G.x; q.y = G.y; q.r = r; q.d = s[0]; q.t = w.e ? 0 : -i * .12; q.w = w.e ? .46 : .2; q.done = false; q.c = '';
            q.a = a + (w.e ? i * Math.PI : i * TAU / Math.max(2, n));
            q.half = w.e ? 0 : 1.05;
        }
        say.sound('swish');
    },
    mail(w, s, dt) {
        if ((w.cd -= dt) > 0) return;
        const list = closest(14, 460);
        if (!list.length) { w.cd = .2; return; }
        w.cd = s[2] * G.m.cd;
        for (let i = 0, n = s[1] + G.m.n; i < n; i++) {
            const e = pick(list), b = shot(w.e ? 'parcel' : 'mail', rnd(TAU), 190, s[0], 0, 3.4, 11 * G.m.area, G.m.area);
            b.to = e; b.tid = e.id; b.br = s[3] * G.m.area;
        }
        say.sound('plane');
    },
    cat(w, s, dt) { cat(w, s, dt); },
    scissors(w, s, dt) {
        const n = s[1] + (w.e ? (G.m.n > 1 ? 1 : 0) : G.m.n);
        if (w.e) { let have = 0; for (const b of bolts.a) if (b.k === 'scissors' && !b.twin) have++; if (have >= n) return; } else { if ((w.cd -= dt) > 0) return; w.cd = s[2] * G.m.cd; }
        const list = closest(n);
        for (let i = 0; i < (w.e ? 1 : n); i++) { const e = list[i]; shot('scissors', e ? Math.atan2(e.y - G.y, e.x - G.x) + rnd(-.2, .2) : rnd(TAU), w.e ? 300 : 330, s[0], 9999, s[3] * G.m.dur, 17 * s[4] * G.m.area, s[4] * G.m.area).e = w.e; }     // e: 금빛으로 그림
        say.sound('swish');
    },
    needle(w, s, dt) {
        if ((w.cd -= dt) > 0) return;
        let e = closest(1, 330)[0];
        if (!e) { w.cd = .12; return; }
        w.cd = s[2] * G.m.cd;
        const pts = [[G.x, G.y - 4]], got = [];
        for (let i = 0, n = s[1] + G.m.n; i < n && e; i++) {
            got.push(e);
            pts.push([e.x, e.y]);
            let best = null, bd = 1e9;
            for (const o of near(e.x, e.y, s[3] * G.m.area)) { if (got.includes(o)) continue; const d = hyp(o.x - e.x, o.y - e.y); if (d < bd) { bd = d; best = o; } }
            e = best;
        }
        const q = cuts.get();
        q.k = 'thread'; q.x = G.x; q.y = G.y; q.r = 0; q.t = 0; q.w = w.e ? .5 : .34; q.c = w.e ? '#ffe9a8' : '#ff6a5a'; q.pts = pts; q.e = w.e;
        for (const o of got) { hit(o, s[0], 0, 0, 'needle', true); if (w.e) for (const p of near(o.x, o.y, 34).slice()) if (p !== o) hit(p, s[0] * .4, 0, 0, 'needle', true); }
        say.sound('cat');
    },
    bell(w, s, dt) {
        if ((w.cd -= dt) > 0) return;
        w.cd = s[2] * G.m.cd;
        for (let i = 0; i < s[1] + (G.m.n > 1 ? 1 : 0); i++) { const q = cuts.get(); q.k = 'bell'; q.x = G.x; q.y = G.y; q.r = s[3] * G.m.area; q.d = s[0]; q.t = -i * .22; q.w = .62; q.c = w.e ? '#ffe9a8' : '#aef3dc'; q.e = w.e; q.got = new Set; }
        say.sound('bell');
    },
    club(w, s, dt) {
        if ((w.cd -= dt) > 0) return;
        const e = closest(1, 260)[0];
        if (!e) { w.cd = .1; return; }
        w.cd = s[2] * G.m.cd;
        const a = Math.atan2(e.y - G.y, e.x - G.x), n = s[1] + G.m.n;
        for (let i = 0; i < n; i++) {
            const z = drops.get(), b = w.e ? a + i / n * TAU : a, far = w.e ? 74 : 44 + i * 46;
            z.k = 'club'; z.x = G.x + Math.cos(b) * far; z.y = G.y + Math.sin(b) * far; z.d = s[0]; z.r = s[3] * G.m.area; z.t = .3 + i * (w.e ? .05 : .11); z.w = .3; z.e = w.e;
        }
    },
};
function letter(a, d, life) {
    const s = shot('type', a, 235, d, 1, life, 10 * G.m.area, G.m.area);
    s.g = Math.random() * 8 | 0;
}
/* 종이 용: 가까운 적 쪽으로 몸을 틀며 날고, 몸통에 닿은 적도 다침 */
function dragon(s, dt) {
    const D = G.dragon || (G.dragon = { x: G.x, y: G.y, a: 0, tr: [], t: 0 });
    D.t += dt;
    let gx = G.x, gy = G.y;
    if (hyp(D.x - G.x, D.y - G.y) < 230) {
        let best = 1e9;
        for (const e of foes.a) {
            if (e.dead) continue;
            const d = hyp(e.x - D.x, e.y - D.y) + hyp(e.x - G.x, e.y - G.y) * .5;
            if (d < best && d > 40) { best = d; gx = e.x; gy = e.y; }
        }
    }
    let turn = Math.atan2(gy - D.y, gx - D.x) - D.a;
    turn = Math.atan2(Math.sin(turn), Math.cos(turn));
    D.a += clamp(turn, -4.2 * dt, 4.2 * dt) + Math.sin(D.t * 7) * .02;
    D.x += Math.cos(D.a) * 300 * dt;
    D.y += Math.sin(D.a) * 300 * dt;
    D.tr.unshift([D.x, D.y, D.a]);
    if (D.tr.length > 90) D.tr.length = 90;
    for (let i = 0; i < 9 + G.m.n * 2; i++) {
        const p = dragonAt(i);
        if (!p) break;
        for (const e of near(p[0], p[1], (i ? 13 : 20) * G.m.area)) {
            if (G.t < e.c[3]) continue;
            e.c[3] = G.t + .38 * G.m.cd;
            hit(e, s[0], ...push(e, p[0], p[1], 90), 'plane');
        }
    }
}
/* 용의 몸 i번째 마디가 있는 곳 (머리가 지나온 길을 따라감) */
function dragonAt(i) {
    const tr = G.dragon.tr;
    let left = i * 21 + (i ? 10 : 0);
    for (let k = 1; k < tr.length; k++) { left -= hyp(tr[k][0] - tr[k - 1][0], tr[k][1] - tr[k - 1][1]); if (left <= 0) return tr[k]; }
    return i ? null : tr[0];
}
/* 서고 고양이: 적을 골라 뚫고 지나가며 할퀴고, 정한 만큼 덮치면 곁으로 돌아와 쉼. 호랑이는 쉬지 않음 */
function cat(w, s, dt) {
    const p = G.cat || (G.cat = { x: G.x - 30, y: G.y + 10, left: 0, rest: .5, run: 0, dir: 1, ph: 0, vx: 0, vy: 0 });
    const speed = w.e ? 560 : 500;
    p.ph += dt;
    if (p.run <= 0) {
        if (p.left <= 0 && !w.e) {     // 곁에서 쉼
            const dx = G.x - G.face * 30 - p.x, dy = G.y + 12 - p.y, d = hyp(dx, dy), v = Math.min(d * 5, 300);
            p.moving = d > 8;
            if (p.moving) { p.x += dx / d * v * dt; p.y += dy / d * v * dt; p.dir = dx > 0 ? 1 : -1; }
            if ((p.rest -= dt) > 0) return;
            p.left = s[1] + G.m.n;
        }
        const list = closest(12, 260);
        if (!list.length) { p.left = w.e ? 0 : Math.max(1, p.left); p.x += (G.x - p.x) * Math.min(1, dt * 3); p.y += (G.y - p.y) * Math.min(1, dt * 3); p.moving = false; return; }
        let e = pick(list);
        for (let j = 0, best = -1; j < 4; j++) { const o = pick(list), c = near(o.x, o.y, 50).length; if (c > best) { best = c; e = o; } }
        const dx = e.x - p.x, dy = e.y - p.y, d = hyp(dx, dy) || 1;
        p.vx = dx / d * speed;
        p.vy = dy / d * speed;
        p.run = (d + 34) / speed;
        p.dir = dx > 0 ? 1 : -1;
        p.left--;
        say.sound(w.e ? 'roar' : 'cat');
    }
    p.moving = true;
    p.run -= dt;
    p.x += p.vx * dt;
    p.y += p.vy * dt;
    for (const e of near(p.x, p.y, s[3] * G.m.area)) {
        if (G.t < e.c[4]) continue;
        e.c[4] = G.t + .3;
        if (w.e && e.b.m < 5) e.stun = .3;
        hit(e, s[0], p.vx * .3, p.vy * .3, 'cat');
    }
    if (p.run <= 0 && p.left <= 0) p.rest = s[2] * G.m.cd;
}

/* 가위: 화면 가장자리에서 튕김 */
function bounce(s) {
    const X = view.w / 2 - 14, Y = view.h / 2 - 14, dx = s.x - G.x, dy = s.y - G.y;
    if (Math.abs(dx) > X && dx * s.vx > 0) { s.vx = -s.vx; s.x = G.x + Math.sign(dx) * X; }
    if (Math.abs(dy) > Y && dy * s.vy > 0) { s.vy = -s.vy; s.y = G.y + Math.sign(dy) * Y; }
    s.a = Math.atan2(s.vy, s.vx);
}
/* 실과 종소리: 휘두른 자리(cuts) 가운데 해금 무기의 것 (moveCuts가 부름) */
const CUT = {
    thread() {},
    arm() {},
    bell(q) {
        q.x = G.x;
        q.y = G.y;
        const r = q.r * Math.min(1, q.t / q.w * 1.1);
        for (const e of near(q.x, q.y, r).slice()) { if (q.got.has(e.id)) continue; q.got.add(e.id); if (q.e && !e.b.boss) e.stun = .45; hit(e, q.d, ...push(e, q.x, q.y, 230), 'bell', true); }
        if (q.e) for (let i = blots.a.length - 1; i >= 0; i--) if (hyp(blots.a[i].x - q.x, blots.a[i].y - q.y) < r) blots.cut(i);
    },
};
/* 방망이가 내려친 자리 (moveDrops가 부름) */
function thump(z) {
    G.luck = !!z.e;
    for (const e of near(z.x, z.y, z.r).slice()) hit(e, z.d, ...push(e, z.x, z.y, 200), 'club', true);
    G.luck = false;
    burst(z.x, z.y, z.r, z.e ? '#ffd24a' : '#e0ae74');
    G.shake = Math.max(G.shake, 2.6);
    say.sound('slam');
}
/* 김과 별똥별이 떨어지고 먹물 팔이 솟은 자리 (moveShots가 부름). 김과 별똥별에는 적도 함께 다침 */
function landed(z) {
    if (z.k === 'steam' || z.k === 'star') for (const o of near(z.x, z.y, z.r)) hit(o, (o.b.boss ? 200 : 34) * tough(G.t), ...push(o, z.x, z.y, 180), 'ember', true);
    if (z.k === 'star') gem(z.x, z.y, 10);
    if (z.k === 'arm') { const q = cuts.get(); q.k = 'arm'; q.x = z.x; q.y = z.y; q.r = z.r; q.c = z.x > G.x ? -1 : 1; q.t = 0; q.w = .55; }     // 솟은 팔 (모습만)
}

/* ───────── 날아가고 떨어지고 번지는 것 ───────── */
function moveShots(dt) {
    for (let i = bolts.a.length - 1; i >= 0; i--) {
        const s = bolts.a[i];
        s.t += dt;
        let end = s.t > s.l;
        if (s.k === 'plane') {     // 나갔다가 0.5초 뒤부터 돌아옴
            if (s.t < .5) { const f = Math.exp(-2.6 * dt); s.vx *= f; s.vy *= f; } else {
                const dx = G.x - s.x, dy = G.y - s.y, d = hyp(dx, dy) || 1, v = Math.min(560, 160 + (s.t - .5) * 900), k = Math.min(1, dt * 9);
                s.vx += (dx / d * v - s.vx) * k;
                s.vy += (dy / d * v - s.vy) * k;
                if (d < 20) end = true;
            }
            s.a = Math.atan2(s.vy, s.vx);
        } else if (s.k === 'scissors') bounce(s);
        else if (s.to) seek(s, dt);
        s.x += s.vx * dt;
        s.y += s.vy * dt;
        if (!end) end = strike(s);
        if (end) bolts.cut(i);
    }
    moveDrops(dt);
    movePools(dt);
    moveCuts(dt);
    const slow = lag();     // 깨진 모래시계
    for (let i = traps.a.length - 1; i >= 0; i--) {
        const z = traps.a[i];
        if (!z || (z.t -= dt * slow) > 0) continue;
        const hot = hyp(z.x - G.x, z.y - G.y) < z.r + 4, { d, by } = z;
        burst(z.x, z.y, z.r, { steam: '#ffe0c8', star: '#ffe14f', arm: '#57428a', frost: '#bfeaff' }[z.k] || '#ff8a3d');
        landed(z);
        mark('burn', z.x, z.y, 2.4, z.r / 46, rnd(TAU));
        traps.cut(i);
        if (hot) hurt(d * bite(G.t), by);     // 다시 일어나면 목록이 통째로 비워질 수 있어 맨 뒤에
    }
    for (let i = blots.a.length - 1; i >= 0; i--) {
        const b = blots.a[i];
        if (!b) continue;
        b.t += dt * slow;
        b.x += b.vx * dt * slow;
        b.y += b.vy * dt * slow;
        const touch = hyp(b.x - G.x, b.y - G.y) < 15, { d, by } = b;
        if (touch || b.t > 6) blots.cut(i);
        if (touch) hurt(d, by);
    }
}
/* 편지: 받을 적이 사라지면 가까운 다른 적에게 */
function seek(s, dt) {
    if (s.to.dead || s.to.id !== s.tid) {
        let best = null, bd = 1e9;
        for (const e of near(s.x, s.y, 150)) { const d = hyp(e.x - s.x, e.y - s.y); if (d < bd) { bd = d; best = e; } }
        if (!best && foes.a.length) best = pick(foes.a);
        if (!best || best.dead) return;
        s.to = best;
        s.tid = best.id;
    }
    const dx = s.to.x - s.x, dy = s.to.y - s.y, d = hyp(dx, dy) || 1, v = Math.min(430, 190 + s.t * 420), k = Math.min(1, dt * (4 + s.t * 5));
    s.vx += (dx / d * v - s.vx) * k;
    s.vy += (dy / d * v - s.vy) * k;
    s.a = Math.atan2(s.vy, s.vx);
}
const FROM = { drop: 'quill', parcel: 'mail', knife: 'thorn' };     // 날아가는 것의 이름이 무기나 유물과 다른 것
/* 날아가던 것이 적에게 닿음 → 다 쓰였으면 true */
function strike(s) {
    for (const e of near(s.x, s.y, s.r)) {
        if (s.k === 'plane') { if (G.t < e.c[3]) continue; e.c[3] = G.t + .3; }
        else if (s.k === 'scissors') { if (G.t < e.c[0]) continue; e.c[0] = G.t + .35; }
        else { if (s.h.includes(e.id)) continue; s.h.push(e.id); }
        const src = FROM[s.k] || s.k;
        if (s.br) {     // 터지는 편지: 둘레까지 함께
            burst(s.x, s.y, s.br, s.k === 'parcel' ? '#ffb765' : '#fff3da');
            for (const o of near(s.x, s.y, s.br)) hit(o, s.d, ...push(o, s.x, s.y, 130), src, true);
            return true;
        }
        hit(e, s.d, s.vx * .22, s.vy * .22, src);
        if (s.pi-- <= 0) return true;
    }
    return false;
}
function moveDrops(dt) {
    for (let i = drops.a.length - 1; i >= 0; i--) {
        const z = drops.a[i];
        if ((z.t -= dt) > 0) continue;
        if (z.k === 'pot') {
            if (pools.a.length > 16) pools.cut(0);
            const p = pools.get();
            p.x = z.x; p.y = z.y; p.r = z.r; p.d = z.d; p.l = z.dur; p.t = 0; p.tick = 0; p.e = z.e; p.o = rnd(TAU);
            for (let j = 0; j < 6 && bits.a.length < 170; j++) puff(z.x, z.y, '#4a55c8', 120);
            say.sound('splash');
        } else if (z.k === 'club') thump(z);
        else {
            for (const e of near(z.x, z.y, z.r)) {
                if (z.e && !e.b.boss) e.stun = .9;
                hit(e, z.d, ...push(e, z.x, z.y, 170), 'stamp', true);
            }
            mark('mark', z.x, z.y, 1.6, z.r / 46, rnd(-.25, .25));
            G.shake = Math.max(G.shake, z.e ? 9 : 3.4);
            say.sound(z.e ? 'slamBig' : 'slam');
        }
        drops.cut(i);
    }
}
function movePools(dt) {
    for (let i = pools.a.length - 1; i >= 0; i--) {
        const p = pools.a[i];
        p.t += dt;
        if (p.t > p.l) { pools.cut(i); continue; }
        if ((p.tick -= dt) > 0) continue;
        p.tick = .4;
        for (const e of near(p.x, p.y, p.r * .92)) {
            if (p.e) e.slow = .7;
            hit(e, p.d, 0, 0, 'pot', true);
        }
    }
}
function moveCuts(dt) {
    for (let i = cuts.a.length - 1; i >= 0; i--) {
        const q = cuts.a[i], was = q.t;
        q.t += dt;
        if (q.t > q.w) { cuts.cut(i); continue; }
        if (q.k === 'boom' || q.t < 0) continue;
        if (CUT[q.k]) { CUT[q.k](q); continue; }
        q.x = G.x;
        q.y = G.y;
        if (q.k === 'ruler') {
            if (q.done) continue;
            q.done = true;
            for (const e of near(G.x, G.y, q.r)) {
                let da = Math.atan2(e.y - G.y, e.x - G.x) - q.a;
                da = Math.abs(Math.atan2(Math.sin(da), Math.cos(da)));
                if (da < q.half || hyp(e.x - G.x, e.y - G.y) < e.r + 16) hit(e, q.d, ...push(e, G.x, G.y, 240), 'ruler');
            }
        } else {     // 컴퍼스: 다리가 지나간 자리의 적만
            const a0 = q.a + Math.max(0, was) / q.w * TAU, span = (q.t - Math.max(0, was)) / q.w * TAU;
            for (const e of near(G.x, G.y, q.r)) {
                const da = (((Math.atan2(e.y - G.y, e.x - G.x) - a0) % TAU) + TAU) % TAU;
                if (da < span) hit(e, q.d, ...push(e, G.x, G.y, 200), 'ruler');
            }
        }
    }
}

/* ───────── 줍기·레벨 ───────── */
function loot(dt) {
    if (G.m.regen && G.hp < G.m.max) G.hp = Math.min(G.m.max, G.hp + G.m.regen * dt);
    for (let i = gems.a.length - 1; i >= 0; i--) {
        const g = gems.a[i], dx = G.x - g.x, dy = G.y - g.y, d = hyp(dx, dy);
        if (!g.p && d >= G.m.reach) continue;
        g.p = Math.min(620, (g.p || 60) + 900 * dt);
        const m = Math.min(d, g.p * dt);
        if (d > 1) { g.x += dx / d * m; g.y += dy / d * m; }
        if (d >= 16) continue;
        if (g.coin) { G.gold += g.v * G.m.gold; if (G.tl.yeop) G.hp = Math.min(G.m.max, G.hp + .5 * G.tl.yeop); say.sound('coin'); } else { gain(g.v); say.sound('gem'); if (owns('star')) toss(); }
        gems.cut(i);
    }
    for (let i = items.length - 1; i >= 0; i--) {
        const o = items[i];
        o.t += dt;
        if (hyp(G.x - o.x, G.y - o.y) > 28) continue;
        items.splice(i, 1);
        if (o.k === 'tea') { sip(35); say.toast(`따뜻한 차: 체력 ${sips(35)} 회복`); say.sound('heal'); }
        else if (o.k === 'magnet') { for (const g of gems.a) g.p = g.p || 60; say.toast('흩어진 조각을 모두 끌어와요'); say.sound('heal'); }
        else if (o.k === 'eraser') { G.wipe = .5; say.toast('지우개: 화면의 적을 싹 지웠어요'); say.sound('wipe'); wipe(.05); }
        else if (USE[o.k]) USE[o.k]();
        else { G.pend++; G.chests++; G.boxes++; G.gold += 15 * G.m.gold; say.sound('heal'); }
    }
}
const USE = {     // 해금해야 나오는 물건
    charm() { G.buff = 8; say.toast('붉은 부적: 8초 동안 공격이 두 배'); say.sound('evolve'); },
    scroll() { gain((G.need - G.xp) / G.m.xp + .01); say.toast('금빛 두루마리: 레벨이 하나 올라요'); say.sound('heal'); },
    pouch() { for (let i = 0; i < 16; i++) gem(G.x + rnd(-90, 90), G.y + rnd(-90, 90), 2, true); say.toast('복주머니: 금화가 쏟아져요'); say.sound('coin'); },
};
function gain(v) {
    G.xp += v * G.m.xp * (G.curse > 0 ? 2 : 1);
    while (G.xp >= G.need) { G.xp -= G.need; G.lv++; G.need = needFor(G.lv); G.pend++; }
}
/* 레벨업에 나올 수 있는 무기인지: 처음부터 있던 것, 해금한 것, 캐릭터가 들고 시작한 것 */
const offered = k => !WEAP[k].shut || G.open.includes(k) || !!weapon(k);
const partner = k => WK.find(w => WEAP[w].pair === k);     // 그 도구의 짝 무기
/* 고를 것 셋: w 무기 · t 도구 · e 진화 · m 끝없는 강화 · tea 차 */
function choices() {
    const out = [], bag = [], tools = Object.keys(G.tl).length, pairs = new Set(G.w.map(w => WEAP[w.k].pair));
    for (const w of G.w) {
        if (w.e) continue;
        if (w.l < TOP) bag.push([{ t: 'w', k: w.k }, 3]);
        else if (G.tl[WEAP[w.k].pair]) out.push({ t: 'e', k: w.k });
    }
    if (G.w.length < SLOTS) for (const k of WK) if (!weapon(k) && offered(k)) bag.push([{ t: 'w', k }, 1.1]);
    for (const k in TOOL) {
        const l = G.tl[k] || 0;
        if (l >= TOOL[k].max || (!l && tools >= SLOTS) || !offered(partner(k))) continue;
        bag.push([{ t: 't', k }, !l && pairs.has(k) ? 2.8 : l ? 1.3 : .8]);
    }
    out.length = Math.min(out.length, 2);
    while (out.length < 3 && bag.length) {
        let r = rnd(bag.reduce((sum, b) => sum + b[1], 0)), i = 0;
        while (i < bag.length - 1 && (r -= bag[i][1]) > 0) i++;
        out.push(bag.splice(i, 1)[0][0]);
    }
    const rest = [{ t: 'm', k: 'atk' }, G.hp < G.m.max * .6 ? { t: 'tea' } : { t: 'm', k: 'hp' }, { t: 'm', k: 'gold' }];
    while (out.length < 3) out.push(rest.shift());
    return out;
}
function take(o) {
    if (o.t === 'w') { const w = weapon(o.k); if (w) w.l++; else arm(o.k); }
    else if (o.t === 'e') { const w = weapon(o.k); w.e = true; w.cd = 0; }
    else if (o.t === 't') G.tl[o.k] = (G.tl[o.k] || 0) + 1;
    else if (o.t === 'tea') sip(40);
    else if (o.k === 'gold') G.gold += 15 * G.m.gold;
    else G.more[o.k]++;
    calc();
    breathe();
}
/* 고른 뒤 한숨 돌리기: 잠깐 안 다치고, 고르는 동안 다가온 적을 조금 밀어냄 */
function breathe() {
    G.inv = Math.max(G.inv, .7);
    G.pulse = .4;
    for (const e of near(G.x, G.y, 92)) { const [x, y] = push(e, G.x, G.y, 260); e.kx += x; e.ky += y; }
}

/* ───────── 재주 ───────── */
function useSkill() {
    const S = SKILL[G.skill];
    if (!S || G.mode !== 'play' || G.scd > 0) return false;
    G.scd = S.cd;
    if (G.skill === 'roll') { const m = hyp(G.ix, G.iy); G.dash = .3; G.dx = m > .1 ? G.ix / m : G.face; G.dy = m > .1 ? G.iy / m : 0; say.sound('swish'); }
    else if (G.skill === 'wind') {
        for (const e of near(G.x, G.y, 250).slice()) { const [x, y] = push(e, G.x, G.y, e.b.boss ? 2600 : 900); e.kx += x; e.ky += y; if (!e.b.boss) e.stun = Math.max(e.stun, .7); }
        blots.clear();
        const q = cuts.get(); q.k = 'boom'; q.x = G.x; q.y = G.y; q.r = 250; q.c = '#bfeaff'; q.t = 0; q.w = .5;
        say.sound('wipe');
    } else if (G.skill === 'clock') { G.freeze = 3; blots.clear(); say.sound('dawn'); }
    else { G.twin = 6; burst(G.x, G.y, 60, '#8f7bf0'); say.sound('evolve'); }
    return true;
}
/* 재주와 부적이 이어지는 동안 */
function skills(dt) {
    for (const k of ['scd', 'freeze', 'twin', 'buff', 'hop']) if (G[k] > 0) G[k] -= dt;
    if (G.dash > 0) { G.dash -= dt; G.x += G.dx * 560 * dt; G.y += G.dy * 560 * dt; G.inv = Math.max(G.inv, .15); }
    if (G.freeze > 0) for (const e of foes.a) e.stun = Math.max(e.stun, dt * 3);
    if (G.twin > 0) fire(dt);
}

/* ───────── 저절로 하는 사람 (시작 화면·자동 시험): 적에게서 멀어지며 조각을 주움 ───────── */
const smart = list => list.find(o => o.t === 'e')
    || list.find(o => o.t === 't' && !G.tl[o.k] && G.w.some(w => WEAP[w.k].pair === o.k && w.l > 1))
    || list.find(o => o.t === 'w' && weapon(o.k) && weapon(o.k).l > 1) || list.find(o => o.t === 'w') || list.find(o => o.t === 'tea') || list[0];
function robot(dt) {
    if (G.bench) { G.ix = Math.cos(G.t * .5); G.iy = Math.sin(G.t * .5); return; }
    if ((G.think -= dt) > 0) return;
    G.think = G.clumsy ? .34 : .09;
    if (G.skill && G.scd <= 0 && !G.demo && near(G.x, G.y, 80).length > 6) useSkill();
    if (G.clumsy && Math.random() < .16) { const a = rnd(TAU); G.ix = Math.cos(a); G.iy = Math.sin(a); return; }
    const v = G.m.spd, want = [];
    for (const o of items) want.push([o.x, o.y, o.k === 'chest' ? 14 : 9]);
    const goal = aims().sort((a, b) => away(a) - away(b))[0];
    if (goal) want.push([...goal, (50 + away(goal)) * .16]);     // 사건은 멀어도 마음먹고 감
    for (const g of gems.a) if (!g.p && Math.abs(g.x - G.x) < 330 && Math.abs(g.y - G.y) < 330) { want.push([g.x, g.y, Math.min(6, g.v)]); if (want.length > 60) break; }
    let best = -1e9, bx = 0, by = 0;
    for (let i = 0; i <= 16; i++) {     // 열여섯 방향과 제자리를 견줘 가장 나은 쪽으로
        const ux = i < 16 ? Math.cos(i / 16 * TAU) : 0, uy = i < 16 ? Math.sin(i / 16 * TAU) : 0;
        let s = (ux * G.ix + uy * G.iy) * .1;
        for (const [t, w] of [[.22, 2.2], [.55, 1.2], [1, .5]]) {
            const px = G.x + ux * v * t, py = G.y + uy * v * t;
            for (const e of near(px, py, 66)) { const d = hyp(e.x - px, e.y - py) - e.r - 9 - e.v * t * .45; s -= w * (e.b.dmg / 6) * Math.max(0, 1 - d / 44) ** 2; }
            for (const b of blots.a) { const d = hyp(b.x + b.vx * t - px, b.y + b.vy * t - py); if (d < 40) s -= w * 2 * (1 - d / 40); }
            for (const z of traps.a) { const d = hyp(z.x - px, z.y - py); if (d < z.r + 20) s -= w * 2.5; }
            for (const z of zones.a) if (inside(z, px, py, 14)) s -= w * 2.5;
        }
        for (const [x, y, val] of want) { const d0 = hyp(x - G.x, y - G.y), d1 = hyp(x - G.x - ux * v * .4, y - G.y - uy * v * .4); s += (d0 - d1) / (v * .4) * val * 14 / (50 + d0); }
        if (s > best) { best = s; bx = ux; by = uy; }
    }
    G.ix = bx;
    G.iy = by;
}

/* ───────── 한 걸음 ───────── */
function step(dt) {
    if (G.mode === 'down' || G.mode === 'dawn') { closing(dt); return; }
    if (G.scene) { showing(dt); return; }
    G.t += dt;
    for (const k of ['inv', 'hit', 'pulse', 'wipe']) if (G[k] > 0) G[k] -= dt;
    if (G.bot) robot(dt);
    skills(dt);
    const m = hyp(G.ix, G.iy);
    if (m > .08) {
        const v = G.m.spd * Math.min(1, m);
        G.x += G.ix / m * v * dt;
        G.y += G.iy / m * v * dt;
        G.walk += dt * v * .06;
        if (Math.abs(G.ix) > .12) G.face = G.ix > 0 ? 1 : -1;
        G.still = 0;
    } else { G.walk = 0; G.still += dt; }
    if (G.bench) benchFill(); else wave(dt);
    moveFoes(dt * lag());
    if (G.mode !== 'play') { sweep(); return; }
    fire(dt);
    moveShots(dt);
    if (G.mode !== 'play') return;
    extras(dt);
    loot(dt);
    sweep();
    fade(dt);
    if (!G.bench && !G.endless && G.t >= RUN) {
        if (G.bot === 'show') return;
        G.t = RUN;
        G.mode = 'dawn';
        G.end = 2.4;
        quell();
        say.sound('dawn');
        return;
    }
    if (pausing(dt)) return;
    if (G.pend > 0) {
        G.pend--;
        if (G.bot) { if (G.chests > 0) G.chests--; take((G.policy || smart)(choices())); } else { G.mode = 'level'; say.open(); }
    }
}
/* 쓰러지거나 새벽이 온 뒤의 짧은 마무리 */
function closing(dt) {
    G.end -= dt;
    if (G.mode === 'dawn') {
        for (const e of foes.a) if (!e.dead && hyp(e.x - G.x, e.y - G.y) < (2.4 - G.end) * 420) {
            e.dead = e.gone = true;
            for (let i = 0; i < 3 && bits.a.length < 260; i++) puff(e.x, e.y, '#ffe9a8', 80);
        }
        sweep();
    }
    fade(dt);
    if (G.end > 0) return;
    const win = G.mode === 'dawn';
    G.mode = 'over';
    say.end(win);
}
function sweep() { for (let i = foes.a.length - 1; i >= 0; i--) if (foes.a[i].dead) foes.cut(i); }
function fade(dt) {
    G.shake *= Math.exp(-9 * dt);
    const ease = Math.exp(-4 * dt);
    for (let i = bits.a.length - 1; i >= 0; i--) {
        const p = bits.a[i];
        p.t += dt;
        if (p.t > p.l) { bits.cut(i); continue; }
        p.x += p.vx * dt;
        p.y += p.vy * dt;
        p.vx *= ease;
        p.vy *= ease;
    }
    for (let i = nums.a.length - 1; i >= 0; i--) { const n = nums.a[i]; n.t += dt; n.y -= 34 * dt; if (n.t > .5) nums.cut(i); }
    for (let i = marks.a.length - 1; i >= 0; i--) { const s = marks.a[i]; s.t += dt; if (s.t > s.l) marks.cut(i); }
}
/* 속도 재기: 적 300마리를 늘 채워 둠 */
function benchFill() {
    while (foes.a.length < 300) {
        const e = spawn(pick(['worm', 'ink', 'crane', 'bat', 'mimic', 'ghost', 'worm', 'ink']));
        e.hp = e.mh = 90;
        if (e.k === 'bat') { e.vx = rnd(-90, 90); e.vy = rnd(-90, 90); e.x = G.x + rnd(-view.w / 2, view.w / 2); e.y = G.y + rnd(-view.h / 2, view.h / 2); }
    }
}

/* ───────── 점수와 금화 (서버 games.py가 같은 식으로 다시 셈) ───────── */
const score = win => Math.floor((Math.floor(Math.min(G.t, RUN)) * 10 + G.kills * 2 + G.lv * 50 + G.down * 1500 + (win ? 3000 : 0)) * (100 + G.deep * HONOR) / 100);
const purse = win => Math.round((G.gold + (Math.floor(Math.min(G.t, RUN) / 6) + (win ? 100 : 0)) * G.m.gold) * (100 + G.deep * PAY) / 100);

/* ───────── 하던 판 담아 두기 ─────────
   시각·무기·도구·체력처럼 꼭 필요한 것만 담음. 몰려오던 작은 적은 이어서 할 때 같은 수만큼 다시 나옴 (골렘과 보스는 남은 체력까지 그대로) */
const near1 = v => Math.round(v * 10) / 10;
function pack(cards) {
    const list = [...gems.a].sort((a, b) => b.v - a.v), keep = list.slice(0, 60);
    const left = list.slice(60).reduce((sum, g) => sum + (g.coin ? 0 : g.v), 0);
    return {
        v: 1, t: near1(G.t), hp: near1(G.hp), lv: G.lv, xp: near1(G.xp), life: G.life, roll: G.roll, kills: G.kills, gold: near1(G.gold), down: G.down, ev: G.ev,
        pend: G.pend, chests: G.chests, cards: cards && cards.length ? cards : null,
        w: G.w.map(w => [w.k, w.l, w.e ? 1 : 0]), tl: { ...G.tl }, more: { ...G.more }, power: { ...G.power },
        stage: G.stage, hero: G.hero, skill: G.skill, scd: near1(Math.max(0, G.scd)), open: [...G.open], boxes: G.boxes, beat: G.beat ? 1 : 0,
        dmg: Object.fromEntries(Object.entries(G.dmg).map(([k, v]) => [k, Math.round(v)])),
        golem: foes.a.filter(e => e.k === 'golem' && !e.dead).map(e => Math.round(e.hp)),
        items: items.map(o => [o.k, Math.round(o.x - G.x), Math.round(o.y - G.y)]),
        gems: keep.map(g => [Math.round(g.x - G.x), Math.round(g.y - G.y), g.v, g.coin ? 1 : 0]), left: Math.round(left),
        ...packMore(), ...packDeep(),
    };
}
/* 담아 둔 판을 되살림. 모르는 무기나 깨진 값이면 false */
function unpack(s) {
    if (!s || s.v !== 1 || ['t', 'hp', 'lv', 'xp', 'life', 'roll', 'kills', 'gold', 'down', 'ev', 'pend', 'chests'].some(k => !Number.isFinite(s[k]))) return false;
    if (!Array.isArray(s.w) || !s.w.length || s.w.length > SLOTS || s.w.some(w => !WEAP[w[0]]) || Object.keys(s.tl || {}).some(k => !TOOL[k]) || (s.boss && !MOB[s.boss[0]])) return false;
    const { stage = 'lib', hero = 'lib', skill = '', open = [] } = s;     // 해금이 생기기 전에 담은 판에는 없음
    if (!STAGES[stage] || !HERO[hero] || (skill && !SKILL[skill]) || !Array.isArray(open)) return false;
    reset(false, s.power || {}, { stage, hero, skill, open });
    Object.assign(G, { t: s.t, lv: s.lv, xp: s.xp, need: needFor(s.lv), life: s.life, roll: s.roll, kills: s.kills, gold: s.gold, down: s.down, ev: s.ev, pend: s.pend, chests: s.chests, tl: { ...s.tl }, dmg: { ...s.dmg }, scd: s.scd || 0, boxes: s.boxes || 0, beat: s.beat === undefined ? s.down >= BOSSES : !!s.beat });
    Object.assign(G.more, s.more);
    G.w.length = 0;
    for (const [k, l, e] of s.w) { arm(k); Object.assign(G.w[G.w.length - 1], { l, e: !!e }); }
    if (!unpackDeep(s) || !unpackMore(s)) return false;
    calc();
    G.hp = clamp(s.hp, 1, G.m.max);
    recall(s);
    for (const hp of s.golem || []) { const e = spawn('golem'); if (e) e.hp = Math.min(e.mh, hp); }
    for (let n = crowd(G.t) * .8 | 0; n > 0; n--) spawn(kind(G.t));
    for (const [k, x, y] of s.items || []) items.push({ k, x, y, t: 0 });
    for (const [x, y, v, coin] of s.gems || []) gem(x, y, v, !!coin);
    if (s.left) gem(40, 0, s.left);
    regrid();
    G.inv = 2;
    return true;
}
