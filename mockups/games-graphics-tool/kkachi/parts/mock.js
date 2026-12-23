// 시안용 계정: 서버 대신 이 화면 안에서만 답함. 이름과 점수는 보기로 넣은 것
const FAKE = { me: 1, run: null, best: 1840, plays: 6, week: { rows: [
    { name: '엄마', score: 2310, jar: [[10, 110, 420, .3], [9, 300, 430, -.4], [7, 270, 290, .5], [6, 60, 270, -.2], [5, 160, 260, .4], [4, 352, 330, .2], [3, 365, 262, .1]] },
    { name: '나', score: 1840, me: true, jar: [[9, 95, 434, .4], [8, 262, 446, -.5], [7, 336, 334, .3], [6, 190, 330, -.3], [5, 60, 306, .2], [4, 126, 270, .1], [2, 250, 288, .4], [3, 372, 470, .2]] },
    { name: '아빠', score: 1295, jar: [[8, 120, 440, -.6], [7, 264, 456, .4], [6, 346, 380, .2], [5, 60, 340, .1], [4, 190, 350, .2], [1, 250, 380, 0]] }], last: { name: '엄마', score: 2540 } } };
function fake(body) {
    if (body && body.action === 'finish') { const r = body.result, mine = FAKE.week.rows.find(x => x.me); FAKE.plays++; if (r.score > mine.score) { mine.score = FAKE.best = r.score; mine.jar = r.jar; } FAKE.week.rows.sort((a, b) => b.score - a.score); FAKE.run = null; }
    if (body && body.action === 'save') FAKE.run = { id: body.run, seq: body.seq, data: body.data };
    return structuredClone(FAKE);
}
try { for (const k of Object.keys(localStorage)) if (k.startsWith('kkachi-')) localStorage.removeItem(k); } catch (e) { /* 저장이 막힌 곳 */ }
const SOUND = { load() {}, open() {}, music() {}, rest() {}, begin() {}, play: new Proxy({}, { get: () => () => {} }) };     // 시안에는 소리가 없음
