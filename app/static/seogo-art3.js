// 서고의 밤: 판 안의 사건과 유물의 그림 자리표. 그림은 seogo/sheet3.webp 한 장에 모여 있음 (칸의 뜻은 seogo-art.js와 같음)
// 그림을 바꾸면 묶는 도구(mockups/games-graphics-tool/unlock/pack_event.py)가 이 파일을 새로 씀
'use strict';

const ART3_V = '7fd3a7b1';     // 그림이 바뀌면 달라지는 판 번호
/* more: 2 셋째 묶음에 있음. star 별 항아리에서 튀는 별, flame 여우불이 남긴 불길, r로 시작하는 것은 유물 */
Object.assign(ART, {
    pillar: {w: 62.1, h: 66.0, at: [[0, 406, 224, 238]], more: 2, foot: 29.9, wide: 55.9},
    lost: {w: 47.1, h: 58.0, at: [[488, 406, 170, 209]], more: 2},
    goldworm: {w: 71.7, h: 62.0, at: [[227, 406, 258, 223]], more: 2, foot: 27.4, wide: 64.5, hot: 0.86},
    baby: {w: 39.8, h: 48.0, at: [[258, 647, 143, 173]], more: 2},
    lantern: {w: 99.9, h: 104.0, at: [[318, 0, 360, 374]], more: 2, foot: 47.0, wide: 89.9},
    cursed: {w: 58.9, h: 70.0, at: [[681, 0, 212, 252]], more: 2},
    merchant: {w: 74.9, h: 96.0, at: [[0, 0, 315, 403]], more: 2, foot: 44.3, wide: 67.4},
    flame: {w: 26.6, h: 36.0, at: [[0, 834, 106, 144]], more: 2},
    star: {w: 31.2, h: 30.0, at: [[305, 834, 125, 120]], more: 2},
    rHeart: {w: 46.1, h: 50.0, at: [[404, 647, 157, 170]], more: 2},
    rMoon: {w: 68.9, h: 50.0, at: [[564, 647, 234, 170]], more: 2},
    rFox: {w: 41.1, h: 52.0, at: [[115, 647, 140, 177]], more: 2},
    rStar: {w: 40.7, h: 54.0, at: [[661, 406, 138, 184]], more: 2},
    rMirror: {w: 56.8, h: 42.0, at: [[109, 834, 193, 143]], more: 2},
    rThorn: {w: 32.0, h: 54.0, at: [[802, 406, 109, 184]], more: 2},
    rSand: {w: 33.0, h: 54.0, at: [[0, 647, 112, 184]], more: 2},
    rLedger: {w: 47.2, h: 50.0, at: [[801, 647, 160, 170]], more: 2},
});
