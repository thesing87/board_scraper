// 게임 '검은 종'의 큰 창들: 가방(무엇이 좋아지고 나빠지는지 견주기), 기술과 갈래, 여정과 시련, 전설 도감, 오늘의 의뢰, 큰 지도
// 창을 열고 닫는 틀과 마을 사람의 창(대장장이·상인·창고·나락)은 blackbell.js, 규칙은 blackbell-rules.js와 blackbell-daily.js, 지도 그림은 blackbell-hud.js
// 넓은 화면(X.wide)에서는 1500x824로 짜고 창에 맞춰 통째로 줄이거나 늘림(--w). 좁은 화면에서는 같은 글을 세로로 쌓음
import { SLOTS, RAR, AFF, UNIQ, SKILLS, ACTIVE, BRANCH, NEED, REGIONS, FLOORS, BAG, MAX_TRIAL, SET, FORM_LV, FORMS, formOf, trialOf, openTo, statsOf, gain, canRank, leftOf, spent, newRank, inBranch, resetCost, priceOf, breakOf, upped } from './blackbell-rules.js';
import { QUESTS, enough, saying, reward, allDone, claim } from './blackbell-daily.js';
import { art } from './blackbell-view.js';
import { hud } from './blackbell-hud.js';
import { safe, tint } from './blackbell-mates.js';

const $ = id => document.getElementById(id), { min, max, round, floor, hypot, random } = Math, LAST = FLOORS.length;
const icon = n => art(`i_${n}.webp`), sign = i => art(`k_${SKILLS[i].k}.webp`), num = n => n.toLocaleString('ko-KR');
const LOCK = '<svg class="lk" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 10V8a6 6 0 0 1 12 0v2h1.500v11h-15V10zm3 0h6V8a3 3 0 0 0-6 0z"></path></svg>';
let X = null, card = null;

export const panels = {
    /* x: blackbell.js가 건네는 것들 (그 파일 끝의 X) */
    init(x) {
        X = x; card = $('panel').firstElementChild;
        card.addEventListener('contextmenu', e => { const b = X.tab === 'bag' && e.target.closest('[data-i]'); if (b) { const it = shown[b.dataset.i]; it.lock = !it.lock; X.snd.play('tick'); X.put(); bag(); } });
        const A = $('atlas');
        A.addEventListener('pointerdown', grip); A.addEventListener('pointermove', pull); for (const n of ['pointerup', 'pointercancel']) A.addEventListener(n, drop);
    },
    bag, skills, journey, codex, quests, today, atlas, sight, pit: () => X.pit(),
    /* 여정 창이 다음에 열릴 때 가리킬 층을 다시 정함 */
    forget() { at = null; },
};

/* ───────── 가방 ─────────
   고른 장비(X.sel)를 끼면 달라지는 것만 나란히 보여 줌. 마우스를 올리면 고르지 않아도 바로 견줌 */
const KIND = { all: ['모두', () => true], weapon: ['무기', k => k === 'weapon'], armor: ['방어구', k => ['shield', 'helm', 'armor', 'glove', 'boots'].includes(k)], jewel: ['장신구', k => k === 'ring' || k === 'amulet'] };
const SORT = { good: ['좋은 것부터', (a, b) => up(b) - up(a) || b.rar - a.rar || b.lv - a.lv], last: ['새것부터', (a, b) => X.hero.bag.indexOf(b) - X.hero.bag.indexOf(a)], kind: ['종류별로', (a, b) => ORDER.indexOf(a.slot) - ORDER.indexOf(b.slot) || b.rar - a.rar || b.lv - a.lv] }, ORDER = Object.keys(SLOTS);
const DOLL = ['weapon', 'glove', 'ring', 'boots', 'helm', 'amulet', 'armor', 'shield'];
let kind = 'all', shown = [], gains = new Map();
const up = it => { if (!gains.has(it)) gains.set(it, gain(X.hero, it)); return max(0, gains.get(it)); };
/* 견줄 것: [이름, 값, 적는 법, 달라졌다고 볼 만한 차이] */
const pct = v => `${round(v * 100)}%`, plus = v => v ? `+${round(v * 100)}%` : '0', whole = v => num(round(v)), one = v => (round(v * 10) / 10).toFixed(1);
const ROWS = [['초당 피해', s => s.dps, whole, .5], ['치명타 확률', s => s.cc, pct, .005], ['치명타 피해', s => s.cd, pct, .005], ['생명력', s => s.hp, whole, .5], ['피해 줄임', s => s.cut, pct, .005], ['공격 속도', s => s.as, v => v.toFixed(2), .005], ['이동 속도', s => s.ms, one, .05], ['처치하면 생명력', s => s.loh, whole, .5], ['초당 생명력', s => s.hpr, one, .05], ['마나', s => s.mp, whole, .5], ['마나 회복', s => s.mpr, one, .05],
    ['회오리 피해', s => s.sk[0] - 1, plus, .005], ['불꽃 피해', s => s.sk[1] - 1, plus, .005], ['도약 피해', s => s.sk[2] - 1, plus, .005], ['불타는 적에게', s => s.bd - 1, plus, .005], ['때린 적에게 되돌림', s => s.th, whole, .5], ['금화', s => s.gf - 1, plus, .005], ['칼이 닿는 거리', s => s.reach, v => `${v.toFixed(1)}m`, .05]];
function changes(it) {
    const h = X.hero, a = statsOf(h), b = statsOf({ ...h, gear: { ...h.gear, [it.slot]: it } });
    return ROWS.map(([n, f, say, e]) => { const x = f(a), y = f(b), d = y - x; if (Math.abs(d) < e) return null; const g = say(Math.abs(d)).replace('+', ''); return { n, x: say(x), y: say(y), d: `${d > 0 ? '+' : '-'}${g}`, up: d > 0 }; }).filter(Boolean).sort((p, q) => q.up - p.up);
}
const own = it => [it.min && `공격력 ${upped(it.min, it)}~${upped(it.max, it)}`, it.arm && `방어도 ${upped(it.arm, it)}`, ...it.aff.map(([k, v]) => `${AFF[k][0]} +${v}${AFF[k][1]}`)].filter(Boolean);
/* 장비 하나를 자세히. look: 마우스를 올려 잠깐 보는 중 */
function weigh(it, look) {
    const h = X.hero, S = X.S, g = h.gear[it.slot], worn = g === it, d = worn ? 0 : gain(h, it), L = worn ? [] : changes(it), worth = S.town ? priceOf(it) : breakOf(it), verb = S.town ? '팔기' : '부수기', sure = !look && X.sure === it;
    const head = `<div class="who"><span class="slot r${it.rar}"><img src="${icon(it.i)}" alt=""></span><div><h3 class="c${it.rar}">${it.n}${it.up ? ` +${it.up}` : ''}</h3><p>${RAR[it.rar]} ${SLOTS[it.slot]}, ${it.lv}레벨${worn ? ', 끼고 있어요' : ''}</p></div>${X.wide ? '' : '<button type="button" class="back" data-back>내 기사</button>'}</div>${it.u ? `<p class="might">${UNIQ[it.u].say}</p>` : ''}`;
    if (worn) return `${head}<ul>${own(it).map(t => `<li>${t}</li>`).join('')}</ul><p class="lost">마을의 대장장이가 더 세게 벼려 줘요</p>`;
    return `${head}<div class="rows">${L.length ? `<div class="th"><span></span><span>지금</span><i></i><span>끼면</span><span></span></div>${L.slice(0, 9).map(r => `<div><span>${r.n}</span><b>${r.x}</b><i>→</i><b>${r.y}</b><b class="${r.up ? 'u' : 'd'}">${r.d}</b></div>`).join('')}` : `<p class="lost">${g ? '지금 낀 것과 힘이 같아요' : '달라지는 것이 없어요'}</p>`}</div>${g && g.u ? `<p class="lost"><b>잃는 힘</b> ${UNIQ[g.u].say} (${g.n})</p>` : ''}
<div class="go">${X.button('w', `끼기 ${d ? `<b class="${d > 0 ? 'u' : 'd'}">${d > 0 ? '▲' : '▼'}${num(Math.abs(d))}</b>` : ''}`)}${X.button('s', sure ? `정말 ${verb}` : `${verb} ${num(worth)}`, sure ? 'hot' : 'dim', it.lock)}${X.button('l', it.lock ? '풀기' : '잠그기', 'dim')}</div>`;
}
const cell = (it, i) => `<button type="button" class="slot r${it.rar} ${it === X.sel ? 'on' : ''}" data-i="${i}" aria-label="${it.n}${up(it) ? `, 전투력 ${up(it)} 늘어남` : ''}"><img src="${icon(it.i)}" alt="">${up(it) ? '<i>▲</i>' : ''}${it.up ? `<u>+${it.up}</u>` : ''}${it.lock ? LOCK : ''}</button>`;
function bag() {
    const h = X.hero, S = X.S, s = S.s, g = h.gear, fits = q => KIND[kind][1](q.slot), many = k => h.bag.filter(q => KIND[k][1](q.slot)).length, J = X.junk(), verb = S.town ? '팔기' : '부수기';
    gains = new Map();
    if (X.sel && g[X.sel.slot] !== X.sel && !h.bag.includes(X.sel)) X.sel = null;
    shown = h.bag.filter(fits).sort((SORT[X.opt.sort] || SORT.good)[1]);
    // 넓은 화면은 견주는 칸이 늘 보이므로 가장 좋은 것부터 고름. 좁은 화면은 내 기사부터
    if (!X.sel && X.wide) X.sel = shown[0] || g.weapon || null;
    const it = X.sel, worth = q => S.town ? priceOf(q) : breakOf(q);
    X.open('bag', `${X.top_('가방', 1)}<div class="sack ${it ? 'sel' : ''}">
<div class="doll"><canvas aria-hidden="true"></canvas>${DOLL.map(k => `<div class="${k}">${X.slot(g[k], { n: '', at: g[k] ? `data-g="${k}"` : 'disabled' })}<small>${SLOTS[k]}</small></div>`).join('')}</div>
<div class="nums">${[['생명력', num(s.hp)], ['초당 피해', num(round(s.dps))], ['피해 줄임', pct(s.cut)], ['치명타', pct(s.cc)], ['이동 속도', one(s.ms)], ['전투력', `<b class="pw">${num(s.power)}</b>`]].map(([a, b]) => `<div>${a}<b>${b}</b></div>`).join('')}</div>
<div class="pack"><div class="tabs">${Object.entries(KIND).map(([k, [n]]) => `<button type="button" data-f="${k}" aria-pressed="${k === kind}">${n} ${many(k)}</button>`).join('')}</div>
<div class="bag">${shown.map(cell).join('')}${'<span class="slot"></span>'.repeat(max(0, BAG - shown.length))}</div>
<div class="go">${X.button('o', `${(SORT[X.opt.sort] || SORT.good)[0]} ▾`, 'dim')}${J.length ? X.button('j', `약한 ${J.length}개 ${verb} +${num(J.reduce((a, q) => a + worth(q), 0))}`, 'dim') : ''}${X.button('book', `전설 도감 ${h.codex.length}/${Object.keys(UNIQ).length}`, 'dim')}</div>
${X.TOUCH ? '' : '<p class="note">마우스를 올리면 오른쪽에서 바로 비교<br>두 번 누르면 끼기, 오른쪽 단추로 잠그기</p>'}</div>
<div class="weigh ${it ? `e${it.rar}` : ''}">${it ? weigh(it) : ''}</div></div>`, 'big');
    knight();
    const use = (q, stay) => { const i = h.bag.indexOf(q); if (i < 0) return; const n = shown.indexOf(q); X.wear(q); X.sure = null; gains = new Map(); X.sel = !X.wide ? null : stay ? q : h.bag.filter(fits).sort((SORT[X.opt.sort] || SORT.good)[1])[max(0, min(n, h.bag.length - 1))] || q; bag(); };      // stay: 방금 낀 것을 그대로 보임
    const acts = () => {
        X.on('[data-w]', () => use(X.sel));
        X.on('[data-s]', () => { const it = X.sel; if (it.rar > 1 && X.sure !== it) { X.sure = it; bag(); return; } X.sell([it]); bag(); });
        X.on('[data-l]', () => { X.sel.lock = !X.sel.lock; X.sure = null; X.put(); bag(); });
        X.on('[data-back]', () => { X.sel = X.sure = null; bag(); });
    };
    acts();
    X.on('[data-g]', d => { X.sel = g[d.g]; X.sure = null; bag(); });
    X.on('[data-i]', (d, b, e) => { const q = shown[d.i], w = X.twice(q, e, w => use(w, true)); if (w && h.bag.includes(w)) { use(w, true); return; } X.sel = q; X.sure = null; bag(); });
    X.on('[data-f]', d => { kind = d.f; X.sure = null; X.snd.play('tick'); bag(); });
    X.on('[data-o]', () => { const L = Object.keys(SORT); X.opt.sort = L[(L.indexOf(X.opt.sort in SORT ? X.opt.sort : 'good') + 1) % L.length]; X.keep(); X.snd.play('tick'); bag(); });
    X.on('[data-j]', () => { X.sell(J); bag(); });
    X.on('[data-book]', () => codex('bag'));
    if (X.wide && !X.TOUCH) {
        const W = card.querySelector('.weigh'), look = q => { if (W.dataset.n === q.n + q.lv + shown.indexOf(q)) return; W.dataset.n = q.n + q.lv + shown.indexOf(q); W.className = `weigh e${q.rar}`; W.innerHTML = weigh(q, q !== X.sel); if (q === X.sel) acts(); };
        // 창을 새로 그리면 가만히 있는 마우스 밑의 장비가 바뀌므로, 정말 움직였을 때만 견줌
        let at = null;
        card.querySelector('.bag').onpointermove = e => { const b = e.target.closest('[data-i]'); at ||= [e.clientX, e.clientY]; if (e.pointerType === 'mouse' && b && Math.hypot(e.clientX - at[0], e.clientY - at[1]) > 3) look(shown[b.dataset.i]); };
        card.querySelector('.bag').onpointerleave = () => { if (X.sel) look(X.sel); };
    }
}
/* 내 기사의 모습을 한 장 그려 넣음 */
let posed = null;
function knight() {
    const cv = card.querySelector('.doll canvas'), h = X.hero;
    if (!cv.offsetWidth) return;
    const w = cv.width = 470, t = cv.height = round(470 * cv.offsetHeight / cv.offsetWidth), k = [h.gear.weapon && h.gear.weapon.look, h.gear.shield && h.gear.shield.i, w, t].join();
    if (!posed || posed.k !== k) { posed = { k, c: document.createElement('canvas') }; posed.c.width = w; posed.c.height = t; X.V.portrait(posed.c); }
    cv.getContext('2d').drawImage(posed.c, 0, 0);
}

/* ───────── 기술과 갈래 ───────── */
let pickAt = 0;
function skills(i) {
    if (Number.isInteger(i)) pickAt = i;
    i = pickAt;
    const h = X.hero, S = X.S, l = leftOf(h), k = SKILLS[i], r = h.rank[i], why = canRank(h, i), a = ACTIVE.indexOf(i), busy = !S.town && S.danger, reset = spent(h.rank) > 0 && resetCost(h.lv);
    const node = (q, i) => { const r = h.rank[i], c = canRank(h, i), f = ACTIVE.includes(i) && formOf(h, ACTIVE.indexOf(i)), F = f && FORMS[ACTIVE.indexOf(i)][f - 1]; return `<button type="button" class="node ${q.top ? 'top' : ''} ${r ? 'has' : ''} ${!c ? 'can' : ''} ${i === pickAt ? 'on' : ''}" data-k="${i}" aria-label="${q.n} ${r}단계"><span class="ic"><img src="${F ? art(`k_${F.i}.webp`) : sign(i)}" ${F && F.f ? `style="filter:${F.f}"` : ''} alt=""></span><b>${q.n}</b><span class="pips">${Array.from({ length: q.max }, (_, n) => `<i class="${n < r ? 'f' : ''}"></i>`).join('')}</span></button>`; };
    // 지금 → 다음: 앞머리가 같으면 달라지는 값만
    const now = r ? k.at(r) : '', next = r < k.max ? k.at(r + 1) : '', cut = now && next ? [...now].findIndex((c, n) => c !== next[n]) : -1, from = cut > 0 ? now.lastIndexOf(' ', cut) + 1 : 0;
    let end = 0; while (cut >= 0 && end < next.length - cut && now.at(-1 - end) === next.at(-1 - end)) end++;      // 뒤의 같은 말도 뺌
    const rest = next.slice(from), only = rest.slice(0, rest.length - end + rest.slice(rest.length - end).search(/[, ]|$/));
    const step = now && next && from > 0 ? `${now} <i>→</i> <b>${only}</b>` : now && next ? `${now} <i>→</i> <b>${next}</b>` : next ? `배우면 <b>${next}</b>` : now;
    const forms = a < 0 ? '' : `<h4>갈래 고르기</h4><div class="forms">${FORMS[a].map((f, n) => { const shut = h.lv < FORM_LV[n], on = formOf(h, a) === n + 1; return `<button type="button" class="${on ? 'on' : ''} ${shut ? 'shut' : ''}" data-form="${n + 1}" aria-pressed="${on}" ${shut || busy ? 'disabled' : ''}><span class="ic"><img src="${art(`k_${f.i}.webp`)}" ${f.f ? `style="filter:${f.f}"` : ''} alt=""></span><span class="tx"><b>${f.n}</b><span>${f.say}</span></span><em>${shut ? `${FORM_LV[n]}레벨에 열려요` : on ? '쓰는 중' : '고를 수 있음'}</em></button>`; }).join('')}</div>`;
    X.open('skill', `${X.top_('기술', false, `<span class="pts">남은 점수 <b>${l}</b></span><span class="tip">${busy ? '갈래는 싸우는 동안에는 바꿀 수 없어요' : '갈래는 싸우지 않을 때 언제든 바꿔요'}</span>`)}<div class="craft"><div class="tree">${BRANCH.map((n, a) => `<div class="limb"><h3>${n}<small>${inBranch(h.rank, a)}점</small></h3>${SKILLS.slice(a * 5, a * 5 + 5).map((q, j) => node(q, a * 5 + j)).join('')}</div>`).join('')}</div>
<div class="about"><div class="rise"><div><h3>${k.n}${k.max > 1 ? ` <small>${r} / ${k.max}</small>` : ''}</h3><p>${k.say}${k.mp ? ` (마나 ${k.mp}${k.cd ? `, ${k.cd}초마다` : ''})` : ''}</p><p class="step">${step}</p>${why === 'need' ? `<p class="need">${BRANCH[i / 5 | 0]} 갈래에 ${NEED[i % 5]}점을 찍으면 열려요</p>` : ''}</div>${X.button('up', why === 'max' ? '다 배웠어요' : r ? '한 단계 올리기' : '배우기', '', why)}</div>${forms}
<div class="foot">${!X.TOUCH && a >= 0 ? `<p class="bind">단축키 <b>${X.keysOf(a)}</b><button type="button" data-bind>바꾸기</button></p>` : ''}${S.town && reset ? X.button('reset', `기술 다시 찍기, 금화 ${num(reset)}`, 'dim', h.gold < reset) : ''}</div></div></div>`, 'big');
    X.on('[data-k]', d => skills(+d.k));
    X.on('[data-bind]', () => { X.binds('skill'); X.listen(a); });
    X.on('[data-up]', () => { h.rank[i]++; S.stat(); X.snd.play('equip', 1, .8); X.refresh(); X.put(); skills(); });
    X.on('[data-form]', d => { if (!S.town && S.danger) { skills(); return; } h.form[a] = h.form[a] === +d.form ? 0 : +d.form; S.p.hops = 0; X.snd.play('equip', 1, 1.2); X.refresh(); X.put(); skills(); });
    X.on('[data-reset]', () => X.ask('기술을 다시 찍을까요?', `찍은 점수 ${spent(h.rank)}점을 모두 돌려받아요. 금화 ${num(reset)}이 들어요.`, [['다시 찍기', () => { h.gold -= reset; h.rank = newRank(); S.stat(); X.snd.play('level', .6); X.refresh(); X.put(true); skills(); }], ['그만두기', () => skills(), 'dim']]));
}

/* ───────── 여정과 시련 ─────────
   at: 고른 층 { t 시련 단계, d 층 }. 처음에는 하던 층이나 다음에 갈 층 */
let at = null;
const near = t => openTo(X.hero, t) || 1, SHORT = ['납골당', '지하 수로', '성채', '주조소'], soilOf = d => FLOORS[d - 1].r, ro = w => w + ((/\d$/.test(w) ? '036'.includes(w.at(-1)) : ![0, 8].includes((w.charCodeAt(w.length - 1) - 0xAC00) % 28)) ? '으로' : '로');
function journey(to) {
    const h = X.hero, run = X.run, live = X.live, free = h.far > LAST;
    if (to) at = to;
    if (!at) at = run && !run.a ? { t: run.tr || 0, d: run.d } : free ? { t: h.top, d: near(h.top) } : { t: 0, d: near(0) };
    const { t, d } = at, most = openTo(h, t), T = trialOf(t), gone = t ? t < h.top ? LAST : h.tfar - 1 : min(h.far - 1, LAST), here = run && !run.a && (run.tr || 0) === t ? run.d : 0, land = soilOf(d), R = REGIONS[land], many = t > 4 || h.top > 4;
    const crowd = d => { const c = live.up && live.crews.find(c => !c.a && c.d === d && (c.tr || 0) === t), w = c && live.who(c.who[0]); return w ? safe(w.name) + (c.who.length > 1 ? ` 외 ${c.who.length - 1}` : '') : ''; };
    const step = n => `<button type="button" data-t="${n}" aria-pressed="${n === t}" ${n && !openTo(h, n) ? 'disabled' : ''}>${n ? `시련 ${n}` : '보통'}<small>${n < h.top || !n && free ? '지나감' : n > h.top || n && !free ? '잠김' : n === MAX_TRIAL && h.tfar > LAST ? '지나감' : '도전 중'}</small></button>`;
    const word = ['', '', '정예가 특징을 하나 더 지녀요', '정예가 특징을 하나 더 지녀요', '정예가 특징을 하나 더 지니고, 모두 재빨라요', '정예가 특징을 하나 더 지니고, 모두 재빨라요'][t] ?? '정예가 특징을 둘 더 지니고, 모두 재빨라요', odds = T.luck, often = odds === 2 ? '두 배' : odds === 3 ? '세 배' : odds === 4 ? '네 배' : `${round(odds * 10) / 10}배`;
    X.open('journey', `${X.top_(`여정${free ? ' <small>시련 단계</small>' : ''}`)}${free ? `<div class="steps">${[0, 1, 2, 3, 4].map(step).join('')}${many ? [5, 6, 7, 8, 9].map(step).join('') : ''}</div>` : ''}
${t ? `<div class="odds"><div><b class="d">괴물이 세져요</b><p>생명력 +${round(T.hp * 100 - 100)}%, 피해 +${round(T.dmg * 100 - 100)}%${word ? `<br>${word}` : ''}</p></div><div><b class="u">더 많이 얻어요</b><p>경험치·금화 +${round(T.gain * 100 - 100)}%<br>전설이 ${often}로 자주 나와요</p></div></div>` : `<div class="odds one"><div><b>${R.n}</b><p>${R.say}<br>대장은 ${R.boss}</p></div></div>`}
<div class="lands">${REGIONS.map((q, i) => { const n = max(0, min(3, gone - i * 3)), shut = most < i * 3 + 1; return `<button type="button" data-r="${i}" class="${i === land ? 'on' : ''}" ${shut ? 'disabled' : ''}><img src="${art(`r_${q.k}.webp`)}" alt=""><span>${SHORT[i]}<small class="${n === 3 ? 'u' : ''}">${n} / 3층</small></span></button>`; }).join('')}</div>
<div class="floors">${[1, 2, 3].map(n => { const v = land * 3 + n, w = crowd(v); return `<button type="button" data-d="${v}" aria-pressed="${v === d}" ${v > most ? 'disabled' : ''}>${n}층<small>${w ? `<span class="mate">${w}</span>` : v === here ? '하던 층' : v <= gone ? '지나감' : v <= most ? '새로' : '잠김'}</small></button>`; }).join('')}</div>
<div class="go">${X.button('go', here === d ? `${FLOORS[d - 1].n}${t ? `, 시련 ${t}` : ''} 이어 하기` : `${ro(FLOORS[d - 1].n + (t ? `, 시련 ${t}` : ''))} 내려가기`)}${here === d ? X.button('n', '새로 들어가기', 'dim') : ''}</div>
<div class="go gap">${free ? X.button('p', run && run.a ? `${X.spot(run)} 이어 하기` : `끝없는 나락${h.deep ? `<small>깊이 ${h.deep}까지</small>` : ''}`, 'dim') : ''}${X.button('book', `전설 도감<small>${h.codex.length} / ${Object.keys(UNIQ).length}</small>`, 'dim')}</div>`, 'trip');
    X.on('[data-t]', q => { X.snd.play('tick'); journey({ t: +q.t, d: near(+q.t) }); });
    X.on('[data-r]', q => { X.snd.play('tick'); journey({ t, d: min(most, max(q.r * 3 + 1, min(q.r * 3 + 3, gone + 1))) }); });
    X.on('[data-d]', q => { X.snd.play('tick'); journey({ t, d: +q.d }); });
    X.on('[data-p]', () => X.pit());
    X.on('[data-book]', () => codex('journey'));
    X.on('[data-go]', () => X.descend(d, t));
    X.on('[data-n]', () => X.descend(d, t, true));
}

/* ───────── 전설 도감 ───────── */
const ALL = Object.keys(UNIQ);
let leaf = '';
function codex(from = '') {
    const h = X.hero, L = [...ALL].sort((a, b) => ORDER.indexOf(UNIQ[a].slot) - ORDER.indexOf(UNIQ[b].slot)), k = leaf && UNIQ[leaf] ? leaf : L.find(k => !h.codex.includes(k)) || L[0], q = UNIQ[k], got = h.codex.includes(k), sets = floor(h.codex.length / SET);
    X.open('codex', `${X.top_('전설 도감', false, `<b class="tally_">${h.codex.length} / ${ALL.length}</b>`)}<div class="book">${L.map(n => `<button type="button" class="slot ${h.codex.includes(n) ? 'r3' : 'none'} ${n === k ? 'on' : ''}" data-k="${n}" aria-label="${h.codex.includes(n) ? UNIQ[n].n : `아직 못 찾은 ${SLOTS[UNIQ[n].slot]}`}"><img src="${icon(UNIQ[n].i)}" alt=""></button>`).join('')}</div>
<div class="leaf"><span class="slot ${got ? 'r3' : 'none'}"><img src="${icon(q.i)}" alt=""></span><div><h3 class="${got ? 'c3' : ''}">${got ? q.n : `아직 못 찾은 ${SLOTS[q.slot]}`}</h3><p>${got ? q.say : q.r ? `${REGIONS[q.r].n}부터 나와요` : '모든 곳에서 나와요'}</p></div></div>
<p class="note">다섯 가지를 모을 때마다 생명력 +2%, 공격력 +2%${sets ? `<br>지금 <b>+${sets * 2}%</b>` : ''}</p>${from ? `<div class="go gap">${X.button('back', from === 'bag' ? '가방으로' : '여정으로', 'dim')}</div>` : ''}`, 'trip');
    X.on('[data-k]', d => { leaf = d.k; X.snd.play('tick'); codex(from); });
    X.on('[data-back]', () => from === 'bag' ? bag() : journey());
}

/* ───────── 오늘의 의뢰 ─────────
   PC의 마을에서는 오른쪽 위에 늘 보이고(today), 휴대폰은 단추로 창을 엶(quests) */
let won = {};      // 방금 받은 장비 (창에 가려 알림이 안 보이므로 그 자리에 이름을 적음)
function list() {
    const h = X.hero, Q = h.quest;
    if (!Q) return '';
    if (won.d !== Q.d || won.h !== h) won = { d: Q.d, h };
    const what = i => won[i] ? `<b class="c${won[i].rar}">${won[i].n}</b>` : '';
    return Q.q.map((q, i) => { const n = QUESTS[q[0]].n, full = enough(q); return `<div class="job ${q[3] ? 'done' : ''}"><p>${saying(q)}</p><span class="bar"><i class="${full ? 'u' : ''}" style="width:${100 * q[2] / n}%"></i></span><div><em>${what(i) || reward(h, i)}</em>${q[3] ? '<b>받았어요</b>' : full ? `<button type="button" class="btn" data-claim="${i}">받기</button>` : `<b>${q[2]} / ${n}</b>`}</div></div>`; }).join('') + `<div class="job box">${allDone(h) && !Q.box && Q.q.every(q => q[3]) ? '<button type="button" class="btn" data-claim="3">전설 상자 열기</button>' : Q.box ? `전설 상자를 열었어요. ${what(3)}${won[3] ? '<br>' : ''}내일 새 의뢰가 와요` : '셋을 다 하면 <b class="c3">전설 상자</b> 하나'}</div>`;
}
function take(i, again) {
    const h = X.hero;
    if (i % 2 && h.bag.length >= BAG) { X.toast('가방이 꽉 찼어요. 자리를 비우고 받으세요'); return; }
    const got = claim(h, i, random, X.level());
    if (!got) return;
    if (got.it) { won[i] = got.it; X.S.keep(got.it); X.snd.play(got.it.rar > 2 ? 'legend' : 'chest'); if (again) X.flush(); } else { X.snd.play('gold'); X.toast(`금화 ${num(got.gold)}을 받았어요`); }
    X.put(true); X.refresh(); today(); if (again) again();
}
function today() {
    const E = $('today'), html = X.S && X.S.town && X.hero.quest ? `<h3>오늘의 의뢰<small>자정에 바뀜</small></h3>${list()}` : '';
    if (E.dataset.v === html) return;
    E.dataset.v = html; E.innerHTML = html;
    for (const b of E.querySelectorAll('[data-claim]')) b.onclick = () => take(+b.dataset.claim);
}
function quests() {
    X.open('quest', `${X.top_('오늘의 의뢰', false, '<span class="pts">자정에 바뀜</span>')}<div class="jobs">${list()}</div>`);
    X.on('[data-claim]', d => take(+d.claim, quests));
}

/* ───────── 큰 지도 ─────────
   본 곳을 누르면 거기까지 걸어감. 끌면 지도가 움직임. 못 본 방은 그대로 비밀 */
const M = { x: 0, z: 0, cell: 20, back: null, hold: null, best: null, t: 0 };
function atlas() {
    const S = X.S, F = S.F, A = $('atlas'), W = innerWidth, H = innerHeight, arc = X.arc;
    let a0 = 1e9, a1 = -1e9, b0 = 1e9, b1 = -1e9;
    for (let y = 0; y < F.H; y++) for (let x = 0; x < F.W; x++) if (S.seen[y * F.W + x]) { a0 = min(a0, x - y - 1); a1 = max(a1, x - y + 1); b0 = min(b0, x + y); b1 = max(b1, x + y + 2); }
    // 제목, 할 일, 아래 줄을 뺀 빈 자리에 맞춤 [왼쪽, 위, 오른쪽, 아래]
    const [l, t, r, o] = !arc ? [60, 92, 336, 122] : H < 500 ? [250, 44, 20, 20] : [18, 118, 18, 146];
    const k = min((W - l - r) / (a1 - a0), (H - t - o) / (b1 - b0)) * Math.SQRT2;
    M.cell = max(arc ? 6 : 11, min(arc ? 20 : 26, k));
    const u = (a0 + a1) / 2, v = (b0 + b1) / 2, c = M.cell / Math.SQRT2, half = (a1 - a0) / 2 * c;
    if (k >= M.cell) {      // 한 칸이 2m라 (u+v)/2칸 = u+v m
        const x = arc ? (l - r) / 2 : min(0, W / 2 - r - half), y = (t - o) / 2;
        M.x = v + u - (x + y) / c; M.z = v - u - (y - x) / c;
    } else { M.x = S.p.x; M.z = S.p.z; }
    X.openMap();
    A.hidden = false;
    A.innerHTML = `<canvas></canvas><div class="pins"></div><div class="nm"><h2>${S.K.n}${S.trial ? `, 시련 ${S.trial}` : ''}</h2><p></p></div>${arc ? '<button type="button" class="x" data-x aria-label="닫기">×</button>' : '<div class="todo"></div>'}<div class="bot"><button type="button" class="btn" data-walk hidden></button><p>본 곳을 누르면 거기까지 걸어가요.${arc ? '<br>' : ' '}적을 만나면 멈춰요</p>${X.TOUCH ? '' : '<button type="button" class="off" data-x><span class="key">Tab</span>닫기</button>'}</div>`;
    for (const b of A.querySelectorAll('[data-x]')) b.onclick = () => X.shut();
    A.querySelector('[data-walk]').onclick = () => { const q = M.best; if (q) X.travel(q.way, q.go, 1); };
    M.best = null; M.key = '';
    sight();
}
/* 지도를 다시 그림 (여는 때, 끌 때, 함께 하는 동안은 가끔) */
function sight(soon) {
    const S = X.S, A = $('atlas'), cv = A.firstElementChild, W = innerWidth, H = innerHeight, u = min(2, devicePixelRatio || 1), { L, rooms, word } = hud.marks();
    if (soon && performance.now() - M.t < 160) return;
    M.t = performance.now();
    if (cv.width !== round(W * u) || cv.height !== round(H * u)) { cv.width = round(W * u); cv.height = round(H * u); }
    // 처음 가리킬 곳: 아직 챙기지 않은 것 가운데 갈 수 있는 첫째
    const key = L.map(q => q.k + (q.x | 0)).join();
    if (key !== M.key) { M.key = key; M.best = null; for (const k of ['key', 'chest', 'loot', 'way', 'exit', 'altar', 'gate']) { const q = L.filter(q => q.k === k).sort((a, b) => hypot(a.x - S.p.x, a.z - S.p.z) - hypot(b.x - S.p.x, b.z - S.p.z))[0], way = q && S.course(q.x, q.z); if (way && way.length > 2) { M.best = { ...q, way }; break; } } }
    const { to, from } = hud.chart(cv.getContext('2d'), { W: cv.width, H: cv.height, cell: M.cell * u, x: M.x, z: M.z, u: X.arc ? u : u * 1.6, full: true, way: M.best && M.best.way });
    M.back = (x, y) => from(x * u, y * u);
    A.querySelector('.nm p').textContent = `방 ${word} 곳을 둘러봤어요${X.arc ? `, 괴물 ${min(S.kills, S.total)} / ${S.total}` : ''}`;
    const G = A.querySelector('.todo'); if (G) G.innerHTML = hud.goal(1);
    // 이름표가 서로 겹치면 아래로, 그래도 겹치면 이름을 감춤
    const box = [...A.querySelectorAll('.nm, .todo, .bot, .x')].map(e => { const r = e.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2, r.width, r.height]; }), s = X.arc ? 34 : 46, wide = q => max(q.n.length * (X.arc ? 14 : 19), (q.sub || '').length * (X.arc ? 12 : 15)), hits = (x, y, w, h) => box.some(b => Math.abs(b[0] - x) < (b[2] + w) / 2 && Math.abs(b[1] - y) < (b[3] + h) / 2);
    const spots = L.map(q => { const [x, y] = to(q.x, q.z); box.push([x / u, y / u, s, s]); return { q, x: x / u, y: y / u }; });
    A.querySelector('.pins').innerHTML = spots.map(({ q, x, y }, i) => { const h = (q.sub ? 2.2 : 1.25) * (X.arc ? 16 : 21), w = wide(q), side = [-(s / 2 + h / 2 + 3), s / 2 + h / 2 + 3].find(d => !hits(x, y + d, w, h)); if (side != null) box.push([x, y + side, w, h]); return `<button type="button" data-pin="${i}" class="${q.k}" style="left:${x}px;top:${y}px;--c:${q.col}" aria-label="${q.n}${q.sub ? `, ${q.sub}` : ''}">${q.ic}</button>${side == null ? '' : `<p style="left:${x}px;top:${y + side}px;color:${q.col}">${q.n}${q.sub ? `<small>${q.sub}</small>` : ''}</p>`}`; }).join('') + (S.crew ? [...S.mates.values()].filter(m => S.here(m)).map(m => { const [x, y] = to(m.x, m.z); return `<p style="left:${x / u}px;top:${y / u - 18}px;color:${tint(m)}">${safe(m.name)}</p>`; }).join('') : '');
    M.pins = L;
    const b = A.querySelector('[data-walk]'); b.hidden = !M.best; if (M.best) b.textContent = `${M.best.go}까지 걸어가기`;
}
/* 큰 지도 아래 줄의 안내 글을 잠깐 바꿈 */
function say(t) { const e = $('atlas').querySelector('.bot p'); e.textContent = t; e.style.color = '#ffcf77'; X.snd.play('tick'); }
function grip(e) { if (e.target.closest('button:not([data-pin])')) return; M.hold = { id: e.pointerId, x: e.clientX, y: e.clientY, mx: M.x, mz: M.z, far: 0, pin: e.target.closest('[data-pin]') }; try { $('atlas').setPointerCapture(e.pointerId); } catch { /* 이미 떨어진 손가락 */ } }
function pull(e) {
    const q = M.hold;
    if (!q || e.pointerId !== q.id) return;
    const dx = e.clientX - q.x, dy = e.clientY - q.y, k = M.cell / Math.SQRT2;
    q.far = max(q.far, hypot(dx, dy));
    if (q.far < 9) return;
    M.x = q.mx - (dx + dy) / k; M.z = q.mz - (dy - dx) / k;      // 돌려 그린 지도라 가로로 끌면 두 축이 함께 움직임
    sight();
}
function drop(e) {
    const q = M.hold;
    if (!q || e.pointerId !== q.id) return;
    M.hold = null;
    if (e.type === 'pointercancel' || q.far >= 9) return;
    const S = X.S, m = q.pin && M.pins[q.pin.dataset.pin], [x, z] = m ? [m.x, m.z] : M.back(e.clientX, e.clientY), way = S.course(x, z);
    if (!way) { if (m) say('아직 그리로 가는 길을 못 찾았어요'); return; }
    X.travel(way, m ? m.go : '', m ? 1 : 0);
}
