// 게임 '심해 잠수정'의 규칙 값: 바다, 건지는 것, 키우는 것, 잠수정.
// 값(pay·cost·bag·hull·need·page)은 서버 app/submarine.py와 같아야 함 (tests/test_games_submarine.py가 견줌)

/* 바다 네 곳. base: 그 바다의 맨 위 깊이(m), 화면에 보이는 깊이는 base + 바다 안에서 내려간 만큼. hull: 들어가는 데 필요한 선체 단계.
   legend: 건져 오면 다음 바다가 열리는 보물, big: 음파로 만나는 큰 생물, page: 도감 한 쪽을 다 채우면 받는 돈 */
export const SEAS = [
    { id: 'reef', name: '산호 바다', base: 0, hull: 0, legend: 'mask', big: 'turtle', page: 300, about: '햇빛이 드는 얕은 바다. 난파선 너머 해구에 황금 가면이 있어요' },
    { id: 'city', name: '가라앉은 도시', base: 200, hull: 3, legend: 'crown', big: 'whale', page: 1500, about: '바다가 삼킨 옛 도시. 궁전 문 아래에 왕의 왕관이 있어요' },
    { id: 'fire', name: '불꽃 골짜기', base: 900, hull: 5, legend: 'heart', big: 'gsquid', page: 5000, about: '뜨거운 물기둥이 솟는 골짜기. 끝에서 불의 심장이 타올라요' },
    { id: 'bone', name: '고래 무덤', base: 3000, hull: 7, legend: 'star', big: 'levi', page: 15000, about: '빛나는 것만 보이는 심해. 바다용이 바다의 별을 지켜요' },
];

/* 건지는 것. sea: 사는 바다, len: 크기(m), pay: 값. 물고기는 떼마다 n마리씩 schools무리, lo~hi는 사는 깊이(바다 안에서), v는 빠르기, cm은 도감에 적는 크기의 범위 */
export const KINDS = {
    clown: { sea: 0, name: '흰동가리', pay: 8, len: 1.0, n: 10, schools: 3, lo: 11, hi: 26, v: 2.4, cm: [7, 13] },
    tang: { sea: 0, name: '블루탱', pay: 12, len: 1.15, n: 9, schools: 3, lo: 16, hi: 36, v: 3.1, cm: [15, 31] },
    puffer: { sea: 0, name: '복어', pay: 22, len: 1.3, n: 4, schools: 3, lo: 24, hi: 44, v: 1.7, cm: [20, 48] },
    vase: { sea: 0, name: '옛 항아리', pay: 35, len: 1.7 },
    chest: { sea: 0, name: '보물 상자', pay: 90, len: 2.1 },
    mask: { sea: 0, name: '황금 가면', pay: 300, len: 2.6 },

    seahorse: { sea: 1, name: '해마', pay: 30, len: 1.3, n: 8, schools: 3, lo: 14, hi: 34, v: 1.5, flat: true, cm: [12, 30] },
    octo: { sea: 1, name: '문어', pay: 45, len: 1.9, n: 5, schools: 3, lo: 20, hi: 48, v: 3.4, cm: [40, 120] },
    mola: { sea: 1, name: '개복치', pay: 70, len: 2.4, n: 3, schools: 3, lo: 26, hi: 58, v: 1.6, cm: [120, 330] },
    bust: { sea: 1, name: '대리석 흉상', pay: 110, len: 1.8 },
    chest2: { sea: 1, name: '도시의 보물 상자', pay: 260, len: 2.1, as: 'chest' },
    crown: { sea: 1, name: '왕의 왕관', pay: 900, len: 2.4 },

    firefly: { sea: 2, name: '불똥꼴뚜기', pay: 80, len: 1.1, n: 10, schools: 3, lo: 16, hi: 40, v: 3.2, glow: '#58c8ff', cm: [4, 8] },
    nautilus: { sea: 2, name: '앵무조개', pay: 120, len: 1.4, n: 5, schools: 3, lo: 22, hi: 52, v: 1.6, cm: [12, 27] },
    angler: { sea: 2, name: '아귀', pay: 180, len: 1.9, n: 3, schools: 3, lo: 32, hi: 62, v: 1.8, glow: '#9fe8ff', cm: [18, 110] },
    geode: { sea: 2, name: '수정 바위', pay: 300, len: 1.7 },
    chest3: { sea: 2, name: '그을린 보물 상자', pay: 700, len: 2.1, as: 'chest' },
    heart: { sea: 2, name: '불의 심장', pay: 2400, len: 2.4 },

    isopod: { sea: 3, name: '대왕등각류', pay: 200, len: 1.5, n: 6, schools: 3, lo: 18, hi: 52, v: 1.1, low: true, flat: true, cm: [19, 50] },
    dumbo: { sea: 3, name: '덤보문어', pay: 300, len: 1.6, n: 4, schools: 3, lo: 22, hi: 56, v: 1.5, flat: true, glow: '#ff9fd0', cm: [20, 60] },
    gulper: { sea: 3, name: '풍선장어', pay: 450, len: 2.6, n: 2, schools: 4, lo: 30, hi: 62, v: 2.6, glow: '#ff7fae', cm: [60, 100] },
    clam: { sea: 3, name: '진주 대왕조개', pay: 750, len: 1.9 },
    chest4: { sea: 3, name: '심해의 보물 상자', pay: 1700, len: 2.1, as: 'chest' },
    star: { sea: 3, name: '바다의 별', pay: 6000, len: 2.4 },
};
export const inSea = i => Object.keys(KINDS).filter(k => KINDS[k].sea === i);

/* 큰 생물: 음파가 닿으면 도감에 적힘. angry면 쫓아와서 물고(산소 bite초), 음파에 놀라 달아남 */
export const BIGS = {
    turtle: { name: '바다거북', len: 3.4, v: 2.2, say: '바다거북을 만났어요!' },
    whale: { name: '긴수염고래', len: 26, v: 3.2, say: '긴수염고래를 만났어요!' },
    gsquid: { name: '대왕오징어', len: 15, v: 8.2, angry: true, see: 17, bite: 14, say: '대왕오징어를 만났어요!', near: '대왕오징어예요! 톡 눌러 음파로 쫓아요', hit: '대왕오징어가 휘감았어요!' },
    levi: { name: '바다용', len: 24, v: 9.2, angry: true, see: 22, bite: 18, say: '전설의 바다용을 만났어요!', near: '바다용이 깨어났어요! 음파로 쫓아요', hit: '바다용이 들이받았어요!' },
    shark: { name: '백상아리', len: 6.4, v: 7.7, angry: true, see: 15, bite: 12, near: '상어예요! 톡 눌러 음파로 쫓아요', hit: '상어에게 물렸어요!' },
    hammer: { name: '귀상어', len: 7, v: 8.2, angry: true, see: 15, bite: 13, near: '귀상어예요! 톡 눌러 음파로 쫓아요', hit: '귀상어에게 물렸어요!' },
};

/* 키우는 것: 단계마다 값(v)과 다음 단계로 올리는 돈(cost). sea: 그 단계를 사려면 열려 있어야 하는 바다 */
export const UP = {
    air: { name: '산소통', v: [75, 84, 93, 102, 111, 121, 130], cost: [90, 280, 900, 2000, 6500, 20000], say: v => `${v}초` },
    hull: { name: '선체', v: [32, 48, 72, 235, 272, 935, 972, 3035, 3072], cost: [150, 450, 1100, 3000, 6500, 14000, 18000, 45000], sea: [0, 0, 0, 1, 1, 2, 2, 3, 3], say: v => `${v.toLocaleString('ko-KR')}m까지` },
    engine: { name: '엔진', v: [7, 7.8, 8.6, 9.3, 10, 10.6], cost: [100, 300, 1100, 5000, 16000], say: v => `${v.toFixed(1)}m/초` },
    bag: { name: '짐칸', v: [6, 7, 8, 9, 10, 11, 12], cost: [80, 250, 850, 2000, 6000, 20000], say: v => `${v}칸` },
};

/* 잠수정: 산소·엔진·짐칸에 더하고 곱함. sea: 살 수 있게 되는 바다, all: 전설의 보물 넷을 모두 건져야 살 수 있음 */
export const SUBS = {
    yellow: { name: '노랑이호', art: 'subf', cost: 0, sea: 0, air: 0, engine: 1, bag: 0, about: '두루두루 고른 첫 잠수정' },
    manta: { name: '가오리호', art: 'sub2', cost: 5000, sea: 1, air: -5, engine: 1.18, bag: -1, about: '가장 빠르지만 짐칸이 한 칸 적어요' },
    whale: { name: '고래호', art: 'sub3', cost: 16000, sea: 2, air: 0, engine: .92, bag: 3, about: '느긋하지만 짐칸이 세 칸 많아요' },
    brass: { name: '노틸러스호', art: 'sub4', cost: 120000, sea: 3, all: true, air: 15, engine: 1.08, bag: 1, about: '전설의 보물 넷을 모두 건진 선장의 배' },
};

export const RARE = { vase: 8, bust: 8, geode: 7, clam: 7, chest: 3, chest2: 3, chest3: 3, chest4: 3, mask: 1, crown: 1, heart: 1, star: 1 };     // 한 번 잠수에서 건질 수 있는 가장 많은 수 (물고기는 짐칸만큼)
export const sum = items => items.reduce((a, [k]) => a + KINDS[k].pay, 0);
