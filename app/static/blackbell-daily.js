// 게임 '검은 종'의 오늘의 의뢰: 날마다 세 가지. 한국 시각 자정에 바뀜. 화면을 모르는 순수한 코드 (창은 blackbell-panels.js, 세는 곳은 blackbell-sim.js)
// h.quest: { d 날, q: [[의뢰, 지역, 한 만큼, 받았는지] 셋], box 셋을 다 하고 받는 상자를 받았는지 }
import { REGIONS, FLOORS, today, rng, pick, makeItem } from './blackbell-rules.js';

/* n: 해야 하는 수, best: 한 번에 가장 많이 한 수를 봄, land: 지역을 하나 정함, when: 고를 수 있는 기사인지 */
export const QUESTS = {
    elite: { n: 3, land: 1, say: r => `${REGIONS[r].n}에서 정예 셋 쓰러뜨리기` },
    kill: { n: 80, say: () => '괴물 여든 마리 쓰러뜨리기' },
    burn: { n: 30, say: () => '불타는 적 서른 쓰러뜨리기' },
    chest: { n: 2, say: () => '보물 상자 둘 열기' },
    boss: { n: 1, say: () => '지역의 대장 쓰러뜨리기', when: h => h.far > 3 },
    dry: { n: 1, say: () => '물약을 마시지 않고 한 층 지나기' },
    fast: { n: 1, say: () => '한 층을 4분 안에 지나기' },
    rare: { n: 4, say: () => '희귀나 전설 장비 넷 줍기' },
    pit: { n: 3, say: () => '나락에서 세 층 내려가기', when: h => h.far > FLOORS.length },
    trial: { n: 1, say: () => '시련에서 한 층 지나기', when: h => h.top > 0 },
    ring: { n: 5, best: 1, say: () => '종을 울려 한 번에 다섯 쓰러뜨리기' },
    dodge: { n: 8, say: () => '적의 공격을 딱 맞춰 여덟 번 구르기' },
    slam: { n: 3, best: 1, say: () => '도약 강타 한 번에 셋 쓰러뜨리기' },
};
// 첫째는 사냥, 둘째는 평소와 다르게 지나기, 셋째는 재주
const SETS = [['elite', 'elite', 'kill', 'burn', 'chest', 'boss'], ['dry', 'fast', 'rare', 'pit', 'trial'], ['ring', 'dodge', 'slam']];
export const enough = q => q[2] >= QUESTS[q[0]].n;
export const saying = q => QUESTS[q[0]].say(q[1]);
/* 보상: 첫째와 셋째는 금화, 둘째는 희귀 장비 */
export const purse = (h, i) => Math.round((100 + 26 * h.lv) * [1, .8, .67][i] / 50) * 50;
export const reward = (h, i) => i === 1 ? '희귀 장비 하나' : `금화 ${purse(h, i).toLocaleString('ko-KR')}`;

/* 날이 바뀌었으면 새 의뢰로. 어제 다 하고 받지 않은 것이 있으면 금화로 바꾸어 그 값을 돌려줌 */
export function renew(h, day = today()) {
    if (h.quest && h.quest.d === day && h.quest.q.length === 3 && h.quest.q.every(q => QUESTS[q[0]])) return 0;
    const old = h.quest, due = old ? old.q.reduce((n, q, i) => n + (QUESTS[q[0]] && enough(q) && !q[3] ? purse(h, i) : 0), 0) + (old.q.length === 3 && old.q.every(q => QUESTS[q[0]] && enough(q)) && !old.box ? purse(h, 0) * 3 : 0) : 0;
    const r = rng([...day].reduce((n, c) => Math.imul(n, 31) + c.charCodeAt(0) | 0, 7)), most = Math.min(3, FLOORS[Math.min(h.far, FLOORS.length) - 1].r);
    for (let i = 0; i < 5; i++) r();
    h.quest = { d: day, q: SETS.map(L => { const k = pick(r, L.filter(k => !QUESTS[k].when || QUESTS[k].when(h))), at = r(); return [k, QUESTS[k].land ? at * (most + 1) | 0 : 0, 0, 0]; }), box: 0 };
    h.gold += due;
    return due;
}
/* 의뢰에 맞는 일을 함. 방금 다 한 의뢰의 순번들을 돌려줌 */
export function tally(h, k, n = 1, land = 0) {
    const out = [];
    if (h.quest) h.quest.q.forEach((q, i) => { const Q = QUESTS[q[0]]; if (!Q || q[0] !== k || enough(q) || Q.land && q[1] !== land) return; q[2] = Math.min(Q.n, Q.best ? Math.max(q[2], n) : q[2] + n); if (enough(q)) out.push(i); });
    return out;
}
export const allDone = h => !!h.quest && h.quest.q.every(enough);
/* 받을 것이 몇 개 있는지 (단추의 빨간 수) */
export const owed = h => h.quest ? h.quest.q.filter(q => enough(q) && !q[3]).length + (allDone(h) && h.quest.q.every(q => q[3]) && !h.quest.box ? 1 : 0) : 0;
/* i번째 의뢰의 보상을 받음. i가 3이면 셋을 다 한 상자. { gold } 또는 { it } (장비를 가방에 넣는 일은 부른 쪽에서) */
export function claim(h, i, r, lv) {
    const Q = h.quest, deep = FLOORS[Math.min(h.far, FLOORS.length) - 1].r;
    if (i === 3) { if (!allDone(h) || Q.box) return null; Q.box = 1; return { it: makeItem(r, lv, { rar: 3, deep }) }; }
    const q = Q.q[i];
    if (!q || !enough(q) || q[3]) return null;
    q[3] = 1;
    if (i === 1) return { it: makeItem(r, lv, { rar: 2 }) };
    const gold = purse(h, i);
    h.gold += gold;
    return { gold };
}
