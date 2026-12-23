// 시안용 계정: 서버 대신 이 화면 안에서만 답함. 숫자와 이름은 보기로 넣은 것
const FAKE = { me: 1, gems: 640, home: { smith: 3, herb: 1, pack: 2 }, bosses: 3, depth: 2, run: null, best: { score: 8420 }, plays: 6, wins: 1, castle: { sum: 6400, mine: 1200 }, week: { rows: [{ name: '아빠', who: 'helm', depth: 1, place: '붉은 용', score: 9120 }, { name: '나', who: 'boy', depth: 1, place: '불의 성 2번째 방', score: 6230, me: true }, { name: '동생', who: 'girl', depth: 1, place: '수정 골렘', score: 4880 }], last: { name: '동생', score: 10340 } } };
function fake(body) {
    const S = structuredClone(FAKE);
    if (!body) return S;
    if (body.action === 'save') return { ok: true };
    if (body.action === 'finish') { const r = body.result; FAKE.gems += r.gems; FAKE.castle.sum += r.gems; FAKE.plays++; const mine = FAKE.week.rows.find(x => x.me), s = scoreOf(r); if (s > mine.score) mine.score = s; FAKE.week.rows.sort((a, b) => b.score - a.score); return { ...structuredClone(FAKE), record: s > 8420 }; }
    if (body.action === 'fix') { const l = FAKE.home[body.key]; FAKE.gems -= COST[l]; FAKE.castle.sum += COST[l]; FAKE.home[body.key]++; return structuredClone(FAKE); }
    return S;
}
try { for (const k of Object.keys(localStorage)) if (k.startsWith('bagknight-')) localStorage.removeItem(k); } catch (e) { /* 저장이 막힌 곳 */ }
