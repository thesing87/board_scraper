// 게임 '거실 그랑프리'의 값: 길, 차, 동전. 서버 minicar.py와 같아야 함 (tests/test_games_minicar.py가 견줌)
export const LAPS = 3;
/* 길. goal: 금·은·동 메달의 시간(초). 컴퓨터 유령 셋이 꼭 이 시간에 들어옴. 앞 길에서 메달을 하나라도 따거나 TRY번 끝까지 달리면 다음 길이 열림 */
export const TRY = 5;
export const TRACKS = [
    { id: 'living', name: '거실', goal: [40, 44, 52], about: '소파와 식탁 다리 사이. 그림책 점프대에서 날아올라요', song: 1 },
    { id: 'kitchen', name: '부엌', goal: [39, 43.5, 51], about: '바닥에 물이 고여 미끄러워요. 걸어 다니는 발도 조심해요', song: 2 },
    { id: 'kids', name: '아이 방', goal: [40, 45, 54], about: '책상 밑과 놀이 매트를 지나요. 장난감 기차가 길을 건너요', song: 3 },
    { id: 'bath', name: '욕실', goal: [37, 42, 50], about: '타일이 흠뻑 젖었어요. 오리 가족이 뒤뚱뒤뚱 지나가요', song: 4 },
];
export const MEDALS = ['금메달', '은메달', '동메달'];
/* 차. top 가장 빠르기(m/초), acc 힘, turn 돌기, grip 붙는 힘, charge 드리프트 힘이 차는 빠르기, heavy 부딪혀도 덜 느려짐 */
export const CARS = {
    red: { name: '빨간 로드스터', cost: 0, note: '빠르지만 잘 미끄러져요', top: 2.62, acc: 2.1, turn: 3.05, grip: 7.4 },
    blue: { name: '파란 랠리카', cost: 300, note: '굽은 길이 편해요', top: 2.53, acc: 2.4, turn: 3.45, grip: 9.0 },
    yellow: { name: '노란 승합차', cost: 500, note: '묵직해서 부딪혀도 덜 느려져요', top: 2.56, acc: 2.1, turn: 3.15, grip: 8.4, heavy: 1 },
    green: { name: '초록 트럭', cost: 800, note: '출발과 다시 속도 내기가 빨라요', top: 2.52, acc: 3.1, turn: 3.2, grip: 8.6 },
    police: { name: '경찰차', cost: 1200, note: '빠르기와 돌기를 고루 갖췄어요', top: 2.62, acc: 2.5, turn: 3.25, grip: 8.4 },
    ice: { name: '아이스크림차', cost: 1700, note: '드리프트 힘이 훨씬 빨리 차요', top: 2.54, acc: 2.6, turn: 3.35, grip: 8.0, charge: 1.45 },
    fire: { name: '소방차', cost: 2300, note: '가장 빠르고 묵직하지만 천천히 돌아요', top: 2.72, acc: 2.0, turn: 3.0, grip: 8.4, heavy: 1 },
    gold: { name: '황금 레이스카', cost: 0, gift: 1, note: '네 길에서 금메달을 모두 따면 받아요', top: 2.74, acc: 2.6, turn: 3.25, grip: 8.8 },
};
/* 모든 차의 빠르기와 힘에 곱함: 돌기 쉽게 천천히 달리게 (메달 시간은 .86 무렵에 맞춘 것이라 지금은 따기 어려움. 바꾸면 tests/sim_minicar.py로 다시 잼) */
export const PACE = .65;
/* 한 판에 받는 동전: [금, 은, 동, 메달 없음]. 그 길에서 처음 딴 메달마다 FIRST, 내 기록을 앞당기면 RECORD */
export const PAY = [100, 70, 45, 25], FIRST = [400, 200, 100], RECORD = 30;
/* 이번 주 순위 점수: 길마다 가장 빠른 사람부터 */
export const POINTS = [10, 7, 5, 4, 3, 2, 1];
export const medalOf = (track, ms) => { const i = TRACKS[track].goal.findIndex(g => ms <= g * 1000); return i < 0 ? 3 : i; };      // 0 금, 1 은, 2 동, 3 없음
export const sec = ms => { const s = ms / 1000; return s >= 60 ? `${Math.floor(s / 60)}분 ${(s % 60).toFixed(2).padStart(5, '0')}초` : `${s.toFixed(2)}초`; };
