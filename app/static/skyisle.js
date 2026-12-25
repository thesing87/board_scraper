// 구름섬 날씨지기: 화면·조작·저장. 규칙표는 skyisle-rules.js, 길과 자리는 skyisle-roads.js, 싸움 셈은 skyisle-sim.js, 그리기는 skyisle-draw.js, 소리는 skyisle-sound.js
// - 하던 판·별·무지개 조각·섬·가족 순위는 계정에 둠 (/api/games/skyisle, 서버 skyisle.py). 하던 판은 이 기기에도 사본을 두어 연결이 끊겨도 잃지 않음
// - YeYe홈 앱: 다른 탭으로 옮기면 window.appTabHidden, 뒤로가기는 window.ledgerBack이 불림. 끌어내려 새로고침은 window.appGesture로 막음
'use strict';

const $ = id => document.getElementById(id);
const app = $('app'), stage = $('stage'), cv = $('cv'), g = cv.getContext('2d'), ov = $('ov'), root = document.documentElement;
const finger = /Android|iPhone|iPad/.test(navigator.userAgent) || /Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1;      // 휴대폰·태블릿. 터치되는 PC는 자판 안내를 봄
const esc = s => String(s).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`), num = n => Number(n).toLocaleString('ko-KR');
const fill = (e, h) => { if (e && e.html !== h) { e.innerHTML = e.html = h; } };      // 바뀐 것만 다시 그림
const josa = (w, a, b) => w + ((w.charCodeAt(w.length - 1) - 44032) % 28 ? a : b);    // 받침이 있으면 a, 없으면 b
const img = k => `<img src="${pic(k)}" alt="" draggable="false">`, cnt = (k, n) => `<span class="cnt">${img(k)}<span>${num(n)}</span></span>`;
const skyTag = (k, bare) => `<span class="sky${bare ? ' bare' : ''}" style="--c:${SKY[k].c}"><i>${img('k-' + k)}</i>${bare ? '' : SKY[k].n}</span>`;
const starRow = (n, cls = 'stars') => `<span class="${cls}" role="img" aria-label="별 ${n}개">${[0, 1, 2].map(i => `<img src="${pic('star')}" alt="" class="${i < n ? 'on' : 'no'}" style="--i:${i}">`).join('')}</span>`;
const store = {
    get(k, d = null) { try { return JSON.parse(localStorage.getItem('skyisle-' + k)) ?? d; } catch (e) { return d; } },
    set(k, v) { try { if (v === null) localStorage.removeItem('skyisle-' + k); else localStorage.setItem('skyisle-' + k, JSON.stringify(v)); } catch (e) { /* 저장이 막힌 곳에서는 그냥 넘어감 */ } },
};
const buzz = ms => { if (finger) try { navigator.vibrate?.(ms); } catch (e) { /* 진동이 없는 기기 */ } };
let mute = store.get('mute', false), still = store.get('still', false);      // 소리 끔, 음악 끔
sound.set(!still && !mute, !mute);

let war = null, live = false, clock = 0, speed = store.get('speed', 1), wide = false, quality = 1, lag = 0, seen = { w: 0, h: 0 };
/* 손에 든 것: 고른 카드(card, k), 끄는 친구(mate, at), 고른 친구(pick), 고른 빈 자리(spot) */
let hand = {};
const bare = () => { hand = { card: -1, k: null, stage: 0, mate: null, at: null, pick: null, spot: null }; };
bare();

/* ───────── 화면 크기 ───────── */
/* 앱은 휴대폰에서 정한 글자 크기만큼 글자를 키움 (CSS의 px도 커짐). 단추의 자리는 정해져 있어 글이 잘리므로, 얼마나 커졌는지 재어 되돌림
   --k: 1할까지는 크게 (보통 글), --t: 키우지 않음 (좁은 단추) */
const letter = document.createElement('i');
letter.id = 'letter';
letter.textContent = '가';
stage.append(letter);
function letters() {
    const z = letter.offsetHeight / 100 || 1;
    stage.style.setProperty('--k', Math.min(1, 1.1 / z).toFixed(3));
    stage.style.setProperty('--t', Math.min(1, 1 / z).toFixed(3));
}
function fit() {
    const W = stage.clientWidth, H = stage.clientHeight;
    if (!W || !H) return;
    letters();
    seen = { w: W, h: H };
    wide = W > H * 1.02 && W >= 560;
    stage.classList.toggle('wide', wide);
    const d = Math.min(2, window.devicePixelRatio || 1) * quality, D = $('dock'), top_ = $('bar').offsetHeight + 34;
    if (live) frameView(cv, W, H, d, wide ? { x: 0, y: 0, w: W - D.offsetWidth, h: H } : { x: 0, y: top_, w: W, h: H - top_ - D.offsetHeight + 14 }, war.S.map);
    if (live) stage.style.setProperty('--dock', (wide ? 0 : D.offsetHeight) + 'px');
    else frameView(cv, W, H, d, { x: 0, y: 0, w: W, h: H }, '');
}
/* 느린 기기에서는 그림을 조금 덜 촘촘하게 */
function adapt(gap) {
    lag = clamp(lag + (gap > 1 / 42 ? 1 : -.7), 0, 90);
    if (lag < 90 || quality < .6) return;
    quality -= .2;
    lag = 0;
    fit();
}

/* ───────── 알림과 덮는 화면 ───────── */
let toastTimer = 0, page = '', shownAt = 0;      // page: 덮은 화면의 이름 pause · over · end · bloom · gift · wx · team · isle · book · rank · help · ask
function toast(s, ms = 1700) {
    const t = $('toast');
    t.textContent = s;
    t.classList.add('on');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => t.classList.remove('on'), ms);
}
const no = s => { sound.no(); toast(s); };
const busy = () => ov.classList.contains('on');
function shut() { page = ''; ov.classList.remove('on'); ov.innerHTML = ''; sound.hush(false); }
function card(name, html) {
    const same = page === name, was = ov.scrollTop;
    page = name;
    if (!same) shownAt = performance.now();
    $('toast').classList.remove('on');
    ov.innerHTML = `<div class="card ${name}${same ? '' : ' pop'}" role="dialog" aria-modal="true" tabindex="-1">${html}</div>`;
    ov.classList.add('on');
    ov.scrollTop = same ? was : 0;
    sound.hush(live);
    if (!finger) (['bloom', 'gift', 'book', 'help', 'wx', 'team'].includes(name) ? ov.firstChild : ov.querySelector('.hot:not(:disabled), button:not(:disabled)') || ov.firstChild).focus({ preventScroll: true });
}
const btn = (act, text, cls = '') => `<button type="button" class="btn ${cls}" data-do="${act}">${text}</button>`;
const foot = (act, text) => `<div class="go2 one">${btn(act, text)}</div>`;      // 긴 화면의 맨 아래 단추. 밀지 않아도 늘 보임

/* ───────── 계정에 저장 ───────── */
const API = '/api/games/skyisle';
/* 이번 주 월요일 '2026-12-21'. 서버에 닿으면 서버가 알려 준 주를 씀 */
const monday = () => { const d = new Date(); d.setDate(d.getDate() - (d.getDay() + 6) % 7); return [d.getFullYear(), d.getMonth() + 1, d.getDate()].map(v => String(v).padStart(2, '0')).join('-'); };
const NEW = { me: 0, shards: 0, isle: NOISLE, stars: STAGES.map(() => 0), open: 1, run: null, best: STAGES.map(() => 0), plays: 0, wins: 0, week: { rows: [], last: null }, sky: { week: monday(), rows: [], last: null, best: 0 } };      // sky: 끝없는 하늘 (이번 주, 순위, 내 최고 무리)
const full = l => STAGES.map((_, i) => l && l[i] || 0);      // 판이 늘기 전에 이 기기에 둔 사본은 짧음
let me = { ...NEW, ...store.get('me', {}) };      // 서버가 준 내 상태. 닿기 전에는 이 기기의 사본
me.stars = full(me.stars); me.best = full(me.best); me.sky = { ...NEW.sky, best: me.sky.best || 0 };
let online = false, ready = false;                // 서버에 닿았는지, 처음 읽기가 끝났는지
let run = null, saved = null;                     // 지금 하는 판과 이어서 할 수 있는 판 {id, seq 저장할 때마다 커지는 순번, data}
let sentAt = 0, seenAt = 0;
async function call(body) {
    const res = await fetch(API, body
        ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), keepalive: true }      // keepalive: 창을 닫아도 마저 보냄
        : { cache: 'no-store', signal: AbortSignal.timeout?.(8000) });
    const data = await res.json();
    if (!res.ok) throw Object.assign(new Error((data.message || '').replace(/^❌ /, '')), { status: res.status });
    return data;
}
function learn(state) {
    me = { ...NEW, ...state };
    online = true;
    store.set('me', { me: me.me, shards: me.shards, isle: me.isle, stars: me.stars, open: me.open, best: me.best, sky: { best: me.sky.best } });
    return state;
}
/* 끝난 판의 결과를 줄에 세우고 차례로 보냄. 닿지 않으면 줄에 남겨 두었다가 다음에 다시 (서버는 같은 판을 한 번만 셈) */
function queue(id, result) { store.set('unsent', [...store.get('unsent', []), { who: me.me, id, result }].slice(-20)); }
async function flush() {
    let got = null;
    for (const x of store.get('unsent', [])) {
        if (me.me && x.who && x.who !== me.me) continue;      // 같은 기기를 쓰는 다른 가족의 것
        try { got = learn(await call({ action: 'finish', run: x.id, result: x.result })); } catch (e) { if (e.status !== 400) throw e; }
        store.set('unsent', store.get('unsent', []).filter(y => y.id !== x.id));
    }
    return got;
}
/* 하던 판 두기: 이 기기에는 바뀔 때마다, 서버에는 15초마다. now면 둘 다 바로 */
function keep(now = false) {
    if (!run || war.phase === 'over') return;
    run.data = war.data();
    run.seq++;
    store.set('run', { who: me.me, ...run });
    if (now || performance.now() - sentAt > 15000) send(run);
}
async function send({ id, seq, data }) {
    sentAt = performance.now();
    try {
        const got = await call({ action: 'save', run: id, seq, data });
        if (got.stale) elsewhere(id, got.state);
    } catch (e) { /* 이 기기에 사본이 있으니 다음에 다시 보냄 */ }
}
function usable(r) {
    const d = r && r.data, S = d && d.v === 1 && (!isSky(d.stage) ? STAGES[d.stage] : /^\d{4}-\d\d-\d\d$/.test(d.stage) && stageOf(d.stage));
    return S && d.w >= 0 && d.w < S.waves.length && Array.isArray(d.team) && Array.isArray(d.open) && Array.isArray(d.cards) && d.cards.every(k => FRIEND[k]) && d.team.every(([k, s, , p]) => FRIEND[k] && s >= 0 && s <= 2 && ROADS[S.map].pads[p]) ? r : null;
}
/* 서버에 더 새로운 것이 있음: 다른 기기에서 그 판을 더 했거나 끝냄 */
function elsewhere(id, state) {
    const mine = [run, saved].find(r => r && r.id === id), there = state.run;
    if (!mine || there && there.id === id && there.seq <= mine.seq) return;      // 내가 보낸 것끼리 순서가 바뀌었을 뿐
    learn(state);
    run = null;
    saved = usable(there);
    store.set('run', null);
    home();
    toast(saved ? '다른 기기에서 더 나아간 판이 있어요' : '이 판은 다른 기기에서 끝났어요', 2600);
}
/* 처음 열 때와 첫 화면으로 돌아왔을 때: 서버 상태를 읽고, 이 기기에 남은 것(못 보낸 결과와 저장)부터 맞춤 */
async function connect() {
    seenAt = performance.now();
    const before = saved;
    try {
        learn(await call());
        await flush();
        if (run) { if (before && run.id === before.id) elsewhere(run.id, me); return; }
        const mine = store.get('run');
        if (mine && (!mine.who || mine.who === me.me)) {
            const there = me.run;
            if (there && there.id !== mine.id) { giveUp(mine); await flush(); }      // 그사이 다른 기기에서 새로 시작함: 이 기기의 판은 여기까지로 기록함
            else if (!there || there.seq < mine.seq) {
                const got = await call({ action: 'save', run: mine.id, seq: mine.seq, data: mine.data }).catch(e => { if (e.status !== 400) throw e; });      // 서버가 받지 않는 판(누구 것인지 모르는 채 남은 사본)은 버림
                if (got) { if (got.stale) learn(got.state); else me.run = mine; }
            }
            store.set('run', null);
        }
        saved = usable(me.run);
    } catch (e) {
        if (e.status === 401 && !window.GUEST) { location.reload(); return; }      // 로그인이 풀림: 서버가 로그인 창으로 보냄
        online = false;
        if (run) return;
        saved = usable(store.get('run')) || usable(me.run);
    }
    ready = true;
    if (!live && page !== 'over') { panel(); if (page === 'isle') isle(); else if (page === 'rank') ranks(); }
}
/* 하던 판을 여기까지로 하고 결과를 줄에 세움 (막아 낸 무리가 없으면 기록할 것이 없음) */
function giveUp(r) {
    const d = r.data;
    if (d && d.w) queue(r.id, { stage: d.stage, waves: d.w, hp: d.hp, win: false, kills: d.kills, secs: d.secs });
    store.set('run', null);
}

/* ───────── 시작하고 돌아오기 ───────── */
let lock = null;
function awake(on) {
    if (!navigator.wakeLock || on === !!lock) return;
    if (on) lock = navigator.wakeLock.request('screen').catch(() => null);
    else { lock.then(l => l && l.release()).catch(() => {}); lock = null; }
}
const HEAVEN = REGION.length;                       // 끝없는 하늘의 자리 (지역 다음)
const placeOf = n => isSky(n) ? HEAVEN : REGION.findIndex(r => n >= r.from && n < r.to);
const songOf = n => isSky(n) ? '5' : n === STAGES.length - 1 ? 'last' : bossOf(n) ? 'boss' : String(placeOf(n) + 1);
const landOf = map => REGION[placeOf(STAGES.findIndex(s => s.map === map))].n;      // 그 섬이 있는 지역의 이름
/* 그 섬의 규칙 [이름, 그림, 글] */
const ruleOf = S => S.rods ? ['rods', 'rod', REGION[2].d] : S.ice ? ['ice', 'k-snow', REGION[3].d] : S.eye ? ['eye', 'k-sun', REGION[4].d] : null;
/* 앞으로 올 무리의 그림을 미리 받음 */
const soon = (S, w, n) => { const l = new Set(foesIn({ waves: S.waves.slice(w, w + n) })); if (l.has('stack') || l.has('king')) l.add('cloud'); if (l.has('turtle')) l.add('frog'); if (l.has('king')) l.add('mimic'); return [...l]; };
/* 그 판에 나오는 그림을 모두 받고 나서 시작 */
function gather({ stage: n, five, who, w }) {
    const S = stageOf(n), foes = soon(S, S.endless ? w : 0, S.endless ? 8 : 99), H = HEROES[who] || HEROES.hani;
    return Promise.all(['m-' + S.map, H.pic, H.act, ...S.vines ? ['vine'] : [], ...S.rods ? ['rod'] : [], ...H.wall ? ['snowman'] : [], ...n === STAGES.length - 1 ? ['end'] : [], 'drop', 'star', ...(five || S.team).flatMap(k => [1, 2, 3, 4].map(i => k + i)), ...foes, ...SKIES.map(k => 'k-' + k)].map(want));
}
async function enter(r) {
    sound.wake();
    shut();
    document.body.classList.remove('ready');
    await gather(r.data);
    if (live) return;
    document.body.classList.add('ready');
    run = r;
    saved = null;
    war = new War(r.data, me.isle, tell);
    live = true;
    bare();
    fx.clear();
    told = {};
    note(null);
    weather.set(war.sky);
    weather.a = 1;
    root.classList.add('playing');
    app.classList.add('play');
    hud();
    fit();
    awake(true);
    sound.music(songOf(war.stage));
    keep(true);
    rule();
    if (window.innerHeight < 480 && finger && !store.get('turned')) { store.set('turned', 1); toast('휴대폰을 세우면 더 크게 보여요', 2600); }
}
/* 고른 다섯과 영웅으로 바로 시작 */
const heroNow = () => { const k = store.get('who', 'hani'); return heroesOf(me.open).includes(k) ? k : 'hani'; };
function begin(n = chosen()) {
    if (saved) { giveUp(saved); saved = null; me.run = null; flush().catch(() => null); }
    enter({ id: Date.now().toString(36) + Math.random().toString(36).slice(2, 10), seq: 0, data: War.fresh(n, me.isle, teamFor(n, me.open, store.get('five')), heroNow()) });
}
/* 고를 것이 있으면 누구와 갈지 먼저 물어봄 */
function depart(n = chosen()) {
    if (friendsOf(me.open).length > TEAM || heroesOf(me.open).length > 1) { pick = { stage: n, five: [...teamFor(n, me.open, store.get('five'))], who: heroNow() }; crew(); }
    else begin(n);
}
function home() {
    shut();
    fx.clear();
    bare();
    live = false;
    war = null;
    awake(false);
    root.classList.remove('playing');
    app.classList.remove('play');
    document.body.classList.add('ready');
    sound.music('home');
    panel();
    fit();
}

/* ───────── 싸움이 알려 준 일 ───────── */
let told = {};      // 이번 판에서 이미 말한 것
const nameOf = m => formOf(m.k, m.stage, m.end ?? 0).n;
function tell(what, o) {
    show(what, o);
    sound.hear(what, o);
    if (what === 'pass') {
        toast(war.S.endless ? `${war.w}무리째 막았어요! 빗방울 +${o}` : `막아 냈어요! 빗방울 ${o}개를 받았어요`);
        keep(true);
        if (war.S.endless) { soon(war.S, war.w, 8).forEach(want); sound.music('5'); }
    }
    else if (what === 'early') { fx.num(war.M.goal[0], war.M.goal[1] - 40, '+' + o, '#3aa0ff', 1.6); }
    else if (what === 'grow') { buzz(20); if (o.stage === 1) toast(`${josa(nameOf(o), '으로', '로')} 진화했어요!`); }
    else if (what === 'bloom') { buzz(30); toast(`${josa(nameOf(o), '으로', '로')} 진화했어요!`); }
    else if (what === 'bite') buzz(60);
    else if (what === 'thunder') toast('천둥에 친구들이 깜짝 놀랐어요!');
    else if (what === 'shell') toast('장마거북이 껍데기에 숨었어요');
    else if (what === 'stamp') toast('천둥멧돼지가 돌진하려고 해요!');
    else if (what === 'blizzard') toast('눈보라에 친구들이 느려졌어요!');
    else if (what === 'dim') toast('먹구름대왕이 햇빛을 가렸어요!');
    else if (what === 'gale') toast('돌풍이 불어 먹구름단이 빨라졌어요!');
    else if (what === 'change') toast(`먹구름대왕이 ${josa(SKY[o.sky].n, '으로', '로')} 갈아입었어요! ${SKY[beater(o.sky)].n} 친구에게 약해요`, 2600);
    else if (what === 'gate') { if (!told.gate) { told.gate = true; toast('먹구름단이 회오리를 타고 건너가요!'); } }
    else if (what === 'rod') { if (!told.rod) { told.rod = true; toast(o.good ? '벼락을 맞은 번개 친구가 신났어요!' : '번개 바위에 벼락이 떨어졌어요!'); } }
    else if (what === 'wave') meet();
    else if (what === 'over') ended(o);
    if (what === 'fell' && o.f.F.boss) sound.roar();
}
/* 처음 만나는 먹구름단이 있으면 알려 줌 */
function meet() {
    const met = store.get('met', []), k = war.wave.list.map(o => o.k).find(x => !met.includes(x));
    if (war.wave.list.some(o => FOE[o.k].boss)) { sound.roar(); if (war.S.endless) sound.music('boss'); }
    if (!k) return;
    store.set('met', [...met, k]);
    const F = FOE[k], b = F.sky && beater(F.sky);
    note(k, `<b>${josa(F.n, '이', '가')} 와요.</b> ${F.d}.${b ? ` ${SKY[b].n} 친구에게 약해요.` : ''}`, 6500);
}
/* 그 지역에 처음 왔을 때 지역의 규칙을 알려 줌 */
function rule() {
    const R = ruleOf(war.S), met = store.get('met', []);
    if (!R || met.includes(R[0])) return;
    store.set('met', [...met, R[0]]);
    note(R[1], R[2], 9000);
}
/* 지도 위의 말풍선. 때가 지나면 사라짐 (ms가 없으면 다른 말이 나올 때까지) */
let noteEnd = 0;
function note(k, html = '', ms = 0) {
    const e = $('say');
    e.classList.toggle('on', !!k);
    noteEnd = k && ms ? performance.now() + ms : 0;
    if (k) { fill(e, `${img(k)}<span>${html}</span>`); stage.style.setProperty('--say', e.offsetHeight + 'px'); }      // 알림은 말풍선 위에
}
/* 첫 판에서 하나씩 알려 줌 */
function guide() {
    if (noteEnd) { if (performance.now() < noteEnd) return; note(null); }
    if (war.stage || me.stars[0]) return;
    const n = war.mates.length, w = war.w, fight = war.phase === 'fight', rich = war.gold >= 50;
    const say_ = hand.card >= 0 ? (n < 2 ? '밝게 빛나는 자리를 누르면 친구가 와요.' : '')
        : !n ? '아래에서 부르고 싶은 친구 카드를 눌러 보세요.'
        : !fight && !w && rich ? '한 친구 더 불러요. 같은 친구 둘을 겹치면 진화해요.'
        : !fight && !w ? '준비됐어요. <b>시작</b>을 눌러 먹구름단을 맞아요.'
        : fight && !w && !told.walk ? `땅을 누르면 ${josa(war.H.n, '이', '가')} 걸어가서 도와줘요. 먹구름단이 오는 길에 세워 보세요.`
        : !fight && w === 1 ? '날씨가 바뀌었어요! 바람 부는 날에는 바람 친구가 더 세져요.'
        : fight && w && !told.kite && war.hero.skill <= 0 && war.foes.length > 2 ? `<b>${josa(war.H.art, '을', '를')}</b> 눌러 보세요. ${war.H.d}.`
        : !fight && w === 2 ? '친구를 끌어서 옮기거나, 눌러서 돌려보낼 수도 있어요.' : '';
    if (say_ !== told.now) { told.now = say_; note(say_ ? war.H.pic : null, say_); }
}

/* ───────── 싸우는 동안 보이는 것 ───────── */
const chip = (o, n) => `<span class="${o.chief ? 'chief' : ''}"><i>${img(o.k)}${FOE[o.k].sky ? skyTag(FOE[o.k].sky, true) : ''}</i>${o.chief ? '우두머리' : ''}${n > 1 ? `x${n}` : ''}</span>`;
let hadGold = 0;
function hud() {
    const w = war, fight = w.phase === 'fight', wave = w.wave, calls = w.callsMax - w.calls;
    fill($('way'), `<b>${w.S.n}</b><span>${w.S.endless ? `무리 ${w.w + 1}<i>${me.sky.best ? `, 최고 ${me.sky.best}` : ''}</i>` : `<i>무리 </i>${Math.min(w.w + 1, w.S.waves.length)} / ${w.S.waves.length}`}</span>`);      // 세운 화면에서는 무리 수만 (b와 i는 넓은 화면에서)
    fill($('spring'), `${img('h-spring')}<span aria-label="샘의 힘">${w.hp}</span>`);
    $('spring').classList.toggle('low', w.hp <= w.max * .3);
    fill($('gold'), `${img('drop')}<span aria-label="빗방울">${num(w.gold)}</span>`);
    if (w.gold > hadGold + 9) { $('gold').classList.remove('up'); void $('gold').offsetWidth; $('gold').classList.add('up'); }
    hadGold = w.gold;
    if (wave) {
        const next = w.S.waves[w.w + 1], B = w.foes.find(f => f.F.boss);
        fill($('fore'), `<span class="sky" style="--c:${SKY[w.sky].c}"><i>${img('k-' + w.sky)}</i>${w.called ? '부른 날씨 ' : ''}${SKY[w.sky].n}</span><span class="foes">${B ? `<span class="chief"><i>${img(B.k)}${B.sky ? skyTag(B.sky, true) : ''}</i>${B.F.n}</span><b class="life" style="--q:${Math.ceil(B.hp / B.most * 50) * 2}%"></b>` : fight ? next ? `다음 ${skyTag(waveOf(next).sky)}${waveOf(next).list.map(o => chip(o, o.n)).join('')}` : '마지막 무리예요' : wave.list.map(o => chip(o, o.n)).join('')}</span>`);
    }
    /* 단추들 */
    const h = w.hero, q = h.skill / w.skillWait, K = $('kite');
    fill(K, `${img(w.H.act)}<span>${h.skill > 0 && fight ? Math.ceil(h.skill) + '초' : w.H.art}</span>`);
    K.style.setProperty('--q', q.toFixed(2));
    K.classList.toggle('full', h.skill <= 0 && fight && w.foes.length > 0);
    K.setAttribute('aria-label', w.H.art);
    fill($('call'), `<span class="five">${['rain', 'sun', 'snow'].map(k => img('k-' + k)).join('')}</span><span>날씨 ${calls}번</span>`);
    $('call').disabled = !calls;
    $('call').setAttribute('aria-label', `날씨 부르기, ${calls}번 남음`);
    fill($('speed'), `<b>x${speed}</b>`);
    $('speed').classList.toggle('on', speed > 1);
    $('speed').setAttribute('aria-label', `빠르기 x${speed}`);
    const left = w.foes.length + w.queue.length, N = $('next'), rest = Math.ceil(w.rest);
    fill(N, fight ? `막는 중<small>남은 먹구름단 ${left}</small>` : w.w ? `다음 무리<small>지금 부르면 빗방울 +${rest}</small>` : '시작');
    N.disabled = fight || w.phase === 'over';
    N.classList.toggle('glow', !fight && !w.w && w.mates.length > 0);
    /* 카드 셋 */
    fill($('cards'), w.cards.map((k, i) => {
        const F = FRIEND[k], pair = w.mates.some(m => m.k === k && !m.stage);
        return `<button type="button" class="cardb${w.gold < F.cost ? ' poor' : ''}${hand.card === i ? ' on' : ''}" style="--c:${hueOf(k)}" data-card="${i}" aria-pressed="${hand.card === i}" aria-label="${F.forms[0].n}, 빗방울 ${F.cost}개">${img(F.forms[0].pic)}${skyTag(F.sky, true)}${pair ? '<em>짝</em>' : ''}<p><b>${F.forms[0].n}</b>${cnt('drop', F.cost)}</p></button>`;
    }).join('') + `<button type="button" class="again" data-do="reroll"><b>다시<br>뽑기</b>${cnt('drop', REROLL)}</button>`);
    /* 고른 친구 */
    const m = hand.pick;
    stage.classList.toggle('picked', !!m);
    if (m) {
        const A = w.form(m);
        fill($('mate'), `${img(A.pic)}<p><b>${A.n}${skyTag(skyOf(m.k))}</b>${m.stage === 2 ? A.d : FRIEND[m.k].say}</p><span class="acts"><button type="button" class="btn" data-do="sell">보내기 ${cnt('drop', worth(m.k, m.stage))}</button><button type="button" class="btn" data-do="unpick">닫기</button></span>`);
    }
}

/* ───────── 누르고 끌기 ───────── */
const why = (k, st, p) => p.vine ? '덩굴을 먼저 걷어야 해요' : p.mate && p.mate.stage === 2 && p.mate.k === k ? '더 진화할 수 없는 친구예요' : p.mate ? '여기에는 다른 친구가 있어요' : '';
function lay(i, pad) {
    const k = war.cards[i], short = FRIEND[k].cost - war.gold;
    if (short > 0) { no(`빗방울이 ${short}개 모자라요`); bare(); return; }
    if (!war.place(i, pad)) { no(why(k, 0, pad)); return; }
    bare();
    keep();
}
function take(i) {
    if (!live || busy() || war.phase === 'over') return;
    const k = war.cards[i], short = FRIEND[k].cost - war.gold;
    if (hand.card === i) { bare(); return; }
    if (short > 0) { no(`빗방울이 ${short}개 모자라요`); return; }
    if (hand.spot) { lay(i, hand.spot); return; }
    bare();
    Object.assign(hand, { card: i, k, stage: 0 });
    sound.tap();
}
function press(x, y) {
    const [X, Y] = toWorld(x, y), pad = padNear(war, X, Y);
    if (war.phase === 'over') return;
    if (hand.card >= 0) { if (pad) lay(hand.card, pad); else bare(); return; }
    if (pad && pad.vine) {
        if (war.clear(pad)) { keep(); toast('덩굴을 걷었어요'); } else no(`빗방울 ${VINE}개가 있으면 덩굴을 걷을 수 있어요`);
        return;
    }
    if (pad) {
        const was = hand;
        bare();
        if (pad.mate) { if (was.pick !== pad.mate) { hand.pick = pad.mate; sound.tap(); } }
        else if (was.spot !== pad) { hand.spot = pad; sound.tap(); if (war.stage || me.stars[0]) toast('여기에 부를 친구를 골라 주세요'); }
        return;
    }
    if (hand.pick || hand.spot) { bare(); return; }
    war.walk(X, Y);
    told.walk = true;
}
const spotAt = e => { const r = cv.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
let touch = null;      // 누르고 있는 손가락 { id, x, y, mate 누른 친구, card 누른 카드, moved }
cv.addEventListener('touchstart', e => { if (live) e.preventDefault(); }, { passive: false });      // 손가락을 휙 뗀 뒤 다음 단추가 한 번 안 눌리는 것을 막음
cv.addEventListener('pointerdown', e => {
    if (!live || e.button || touch) return;
    e.preventDefault();
    sound.wake();
    try { cv.setPointerCapture(e.pointerId); } catch (x) { /* 이미 뗀 손가락 */ }
    const [x, y] = spotAt(e), pad = padNear(war, ...toWorld(x, y));
    touch = { id: e.pointerId, x, y, mate: hand.card < 0 && pad ? pad.mate : null, card: -1, moved: false };
});
$('cards').addEventListener('pointerdown', e => {
    const b = e.target.closest('[data-card]');
    if (!live || !b || e.button || touch) return;
    const [x, y] = spotAt(e);
    touch = { id: e.pointerId, x, y, mate: null, card: +b.dataset.card, moved: false };
    try { $('cards').setPointerCapture(e.pointerId); } catch (x) { /* 이미 뗀 손가락 */ }
});
addEventListener('pointermove', e => {
    if (!touch || e.pointerId !== touch.id || !live) return;
    const [x, y] = spotAt(e);
    if (!touch.moved) {
        if (Math.hypot(x - touch.x, y - touch.y) < 11) return;
        touch.moved = true;
        const { mate: m, card: i } = touch;
        if (m && m.pad && m.pad.mate === m && war.phase !== 'over') { bare(); Object.assign(hand, { mate: m, k: m.k, stage: m.stage }); }
        else if (i >= 0) { const short = FRIEND[war.cards[i]].cost - war.gold; if (short > 0) { no(`빗방울이 ${short}개 모자라요`); touch.card = -2; } else { bare(); Object.assign(hand, { card: i, k: war.cards[i], stage: 0 }); } }
    }
    if (touch.mate && hand.mate || touch.card >= 0) hand.at = [x, y - (finger ? 26 : 0)];      // 손가락에 가리지 않게 조금 위로
});
function lift(e) {
    if (!touch || e.pointerId !== touch.id) return;
    const t = touch, at = hand.at;
    touch = null;
    if (!live) return;
    hand.at = null;
    if (e.type === 'pointercancel') { bare(); return; }
    if (!t.moved) { if (t.card >= 0) take(t.card); else if (t.card === -1) press(t.x, t.y); return; }
    if (hand.mate) {
        const m = hand.mate, pad = at && padNear(war, ...toWorld(...at));
        bare();
        if (!pad || pad === m.pad || m.pad.mate !== m) return;
        if (pad.vine) { no('덩굴을 먼저 걷어야 해요'); return; }
        if (war.drop(m, pad)) keep();
        return;
    }
    if (t.card >= 0) { const pad = at && padNear(war, ...toWorld(...at)); if (pad) lay(t.card, pad); bare(); return; }
    if (t.card === -1) press(...spotAt(e));      // 땅을 민 것은 뗀 곳을 누른 것으로
}
for (const n of ['pointerup', 'pointercancel']) addEventListener(n, lift);
cv.addEventListener('contextmenu', e => e.preventDefault());
$('cards').addEventListener('contextmenu', e => e.preventDefault());

/* ───────── 싸우다 뜨는 화면 ───────── */
function bloom(m) {
    const F = FRIEND[m.k];
    card('bloom', `<h2>${josa(F.forms[1].n, '이', '가')} 진화해요!</h2><p>어떤 모습이 될까요?</p><div class="two">${F.ends.map((e, i) => `<button type="button" class="btn pick" data-end="${i}">${img(e.pic)}<b>${e.n}</b><span>${e.d}</span></button>`).join('')}</div>`);
}
/* 끝없는 하늘: 다섯 무리마다 선물 셋 가운데 하나 */
const giftPic = G => img(G.sky ? 'k-' + G.sky : G.pic);
function gifts(l) {
    card('gift', `<h2>선물이 왔어요!</h2><p>${war.w}무리를 막아 냈어요. 하나를 골라 주세요.</p><div class="gifts">${l.map(k => { const G = GIFT[k], n = war.gift(k); return `<button type="button" class="btn" data-gift="${k}">${giftPic(G)}<span><b>${G.n}${n ? ` <em>${n + 1}개째</em>` : ''}</b>${k === 'jar' ? `빗방울 ${rainOf(war.w)}개를 받아요` : G.d}</span></button>`; }).join('')}</div>`);
}
function skyCard() {
    const left = war.callsMax - war.calls;
    if (left <= 0) { no('이번 판에는 더 부를 수 없어요'); return; }
    card('wx', `<h2>날씨 부르기</h2><p>이번 무리 동안 날씨를 바꿔요. 그 날씨의 친구들이 ${Math.round(blessOf(war.isle, true) * 100 - 100)}% 더 세져요.</p><div class="skies">${SKIES.map(k => `<button type="button" data-sky="${k}" style="--c:${SKY[k].c}"${k === war.sky ? ' disabled' : ''}>${img('k-' + k)}${SKY[k].n}</button>`).join('')}</div><small>이번 판에 ${left}번 부를 수 있어요. 지금은 ${josa(SKY[war.sky].n, '이에요', '예요')}.</small>${btn('close', '그대로 두기')}`);
}
function pause() {
    if (!live || busy() || war.phase === 'over') return;
    keep(true);
    paused();
}
function paused() {
    card('pause', `<h2>잠시 멈춤</h2><p>${war.S.n}, 무리 ${war.w + 1}${war.S.endless ? me.sky.best ? `, 최고 ${me.sky.best}` : '' : ` / ${war.S.waves.length}`}</p>${war.gifts.length ? `<div class="got" aria-label="받은 선물">${Object.keys(GIFT).filter(k => war.gift(k)).map(k => `<span>${giftPic(GIFT[k])}${GIFT[k].n}${war.gift(k) > 1 ? ` x${war.gift(k)}` : ''}</span>`).join('')}</div>` : ''}${btn('close', '계속하기', 'hot')}
        <div class="two">${btn('mute', `소리 ${mute ? '꺼짐' : '켜짐'}`)}${btn('tune', `음악 ${still ? '꺼짐' : '켜짐'}`)}</div>${btn('help', '도움말')}${btn('later', '섬으로 나가기')}<small>나가도 이 무리부터 이어서 할 수 있어요.</small>`);
}
let after = null;      // 마무리 장면을 본 뒤에 보일 결과
function ended(win) {
    const W = war, was = me, sky = W.S.endless, result = W.result(), id = run.id;
    queue(id, result);
    store.set('run', null);
    run = null;
    bare();
    awake(false);
    const sent = flush().then(got => got || Promise.reject()).catch(() => null), left = win ? W.hp / W.max : 0, got_ = win ? starsOf(left) : 0;
    const result_ = async () => {
        if (war !== W) return;
        const t = `${Math.floor(result.secs / 60)}분 ${result.secs % 60}초`;
        if (sky) card('over', `<h2>${result.waves ? `${result.waves}무리를 막아 냈어요!` : '샘이 흐려졌어요'}</h2><p>${result.waves > was.sky.best ? '지금까지 가장 멀리 왔어요!' : `내 최고 기록은 ${was.sky.best}무리예요.`}</p>
            <div class="won" id="won">${img('shard')}<b>+${payOf(W.stage, result.waves, false)}</b></div>
            <dl><div><dt>막은 무리</dt><dd>${result.waves}</dd></div><div><dt>쓰러뜨림</dt><dd>${num(result.kills)}</dd></div><div><dt>걸린 시간</dt><dd>${t}</dd></div></dl>
            <div class="word" id="word">기록을 올리는 중이에요</div><div id="onward"></div><div class="two">${btn('again', '한 번 더')}${btn('isleward', '섬으로')}</div>`);
        else card('over', `<h2>${win ? `${josa(W.S.n, '을', '를')} 지켰어요!` : '샘이 흐려졌어요'}</h2>${win ? starRow(got_, 'big') : `<p>무리 ${result.waves}개를 막아 냈어요. 모은 조각으로 섬을 가꾸면 더 든든해져요.</p>`}
            <div class="won" id="won">${img('shard')}<b>+${payOf(W.stage, result.waves, win) + (win ? Math.max(0, got_ - was.stars[W.stage]) * STAR_PAY : 0)}</b></div>
            <dl><div><dt>점수</dt><dd>${num(scoreOf(W.stage, result.waves, left, win))}</dd></div><div><dt>남은 샘</dt><dd>${result.hp} / ${W.max}</dd></div><div><dt>걸린 시간</dt><dd>${t}</dd></div></dl>
            <div class="word" id="word">기록을 올리는 중이에요</div><div id="onward"></div><div class="two">${btn('again', '한 번 더')}${btn('isleward', '섬으로')}</div>`);
        for (let i = 0; i < got_; i++) setTimeout(() => sound.star(i), 180 + i * 220);
        const word = $('word'), got = await sent;
        if (!word.isConnected) return;
        if (got) saved = usable(got.run);
        const n = W.stage + 1, next = win && !sky && n < STAGES.length && got && got.open > n;
        if (got && got.open > was.open && friendsOf(got.open).length > friendsOf(was.open).length) fresh = friendsOf(got.open).at(-1);
        word.innerHTML = got ? (sky ? [skyRank(got)] : [...news(was, got), standing(got)]).map(s => `<p>${s}</p>`).join('') : '<p>서버에 닿지 않아요. 기록은 연결되면 올릴게요.</p>';
        if (got) $('won').innerHTML = `${img('shard')}<b>+${got.earned}</b>`;
        $('onward').innerHTML = next ? `<button type="button" class="btn hot" data-play="${n}" style="width:100%">다음 판으로: ${STAGES[n].n}</button>` : canGrow() ? btn('grow', '섬 가꾸러 가기', 'hot').replace('data-do', 'style="width:100%" data-do') : '';
    };
    after = result_;
    setTimeout(() => { if (war === W) if (win && W.stage === STAGES.length - 1) scene(); else result_(); }, win ? 1300 : 900);
}
/* 먹구름대왕을 이긴 뒤의 마무리 장면 */
function scene() {
    card('end', `<img class="scene" src="${pic('end')}" alt="맑게 갠 섬에서 하얗게 풀린 구름대왕과 친구들이 함께 웃고 있어요"><h2>먹구름이 걷혔어요!</h2><p>먹구름대왕은 함께 놀 친구가 없어서 심술을 부렸대요. 이제 무지개 아래에서 다 같이 놀아요.</p>${btn('after', live ? '함께 놀기' : '닫기', 'hot')}`);
    sound.hear('bloom');
}
/* 이번 판으로 새로 열린 것 */
function news(was, now) {
    const l = [];
    if (now.open > was.open) {
        const n = now.open - 1, R = REGION.find(r => r.from === n), came = [...friendsOf(now.open).filter(k => joinOf(k) >= was.open).map(k => FRIEND[k].forms[0].n), ...heroesOf(now.open).filter(k => HEROES[k].from >= was.open).map(k => `영웅 ${HEROES[k].n}`)];
        if (came.length) l.push(`<b>${came.length > 1 ? `${josa(came[0], '과', '와')} ${josa(came[1], '이', '가')}` : josa(came[0], '이', '가')}</b> 다음 판부터 함께해요!`);
        if (skyOpen(now) && !skyOpen(was)) l.push('<b>끝없는 하늘</b>이 열렸어요! 몇 무리까지 막을 수 있을까요?');
        if (R) l.push(`새로운 곳, <b>${josa(R.n, '이', '가')}</b> 열렸어요!`);
    }
    if (now.stars.at(-1) && !was.stars.at(-1)) l.push('구름섬에 맑은 하늘이 돌아왔어요. 끝까지 지켜 줘서 고마워요!');
    return l;
}
function skyRank(s) {
    const rows = s.sky.rows, i = rows.findIndex(r => r.me), up = rows[i - 1];
    if (i < 0) return '기록을 올렸어요.';
    if (window.GUEST) return `이번 주 내 기록은 ${rows[i].waves}무리예요.`;
    return up ? `이번 주 가족 <b>${i + 1}위</b>예요. ${up.waves > rows[i].waves ? `${esc(up.name)}까지 ${up.waves - rows[i].waves}무리 남았어요.` : `${esc(josa(up.name, '과', '와'))} 무리 수가 같아요.`}` : '이번 주 가족 <b>1위</b>예요.';
}
function standing(s) {
    const rows = s.week.rows, i = rows.findIndex(r => r.me), up = rows[i - 1];
    if (s.record) return '이 판의 내 최고 기록이에요!';
    if (i < 0) return '기록을 올렸어요.';
    if (window.GUEST) return `이번 주 내 점수는 ${num(rows[i].score)}점이에요.`;      // 손님(game-share.js)에게는 자기 것만 있음
    return up ? `이번 주 가족 <b>${i + 1}위</b>예요. ${esc(up.name)}까지 ${num(up.score - rows[i].score + 1)}점 남았어요.` : '이번 주 가족 <b>1위</b>예요.';
}

/* ───────── 첫 화면 ───────── */
const canGrow = () => Object.keys(ISLE).some(k => me.isle[k] < COST.length && me.shards >= COST[me.isle[k]]);
const skyOpen = (s = me) => s.open > ENDLESS.open;
/* 고른 판의 번호. 끝없는 하늘을 골랐으면 ('sky') 이번 주의 하늘 */
const chosen = () => { const n = store.get('stage', me.open - 1); return n === 'sky' && skyOpen() ? me.sky.week : clamp(+n >= 0 ? +n : me.open - 1, 0, me.open - 1); };
let tab = null;      // 보고 있는 지역 (고르지 않았으면 고른 판의 지역)
const ICON = { book: 'M12 6.6C10 5.2 7.2 4.7 3.5 5v13c3.5-.3 6.4.2 8.5 1.6 2.1-1.4 5-1.9 8.5-1.6V5C16.8 4.7 14 5.2 12 6.6zM12 6.6v13', rank: 'M7.5 4h9v5.5a4.5 4.5 0 0 1-9 0zM7.5 6H4.2c0 2.8 1.2 4.4 3.7 4.8M16.5 6h3.3c0 2.8-1.2 4.4-3.7 4.8M12 14v5M8 20h8', help: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM9.4 9.4a2.6 2.6 0 1 1 3.8 2.5c-.8.4-1.2.9-1.2 1.8M12 17v.1' };
const tile = (act, text) => btn(act, `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${ICON[act]}"/></svg>${text}`);
function panel() {
    const n = chosen(), at = tab ?? placeOf(n), R = REGION[at], d = saved && saved.data, S = stageOf(n), D = d && stageOf(d.stage);
    const lands = [...REGION, ENDLESS];
    fill($('land'), `<b>${lands[at].n}</b><span aria-hidden="true">${lands.map((_, i) => `<i class="${i === at ? 'on' : ''}"></i>`).join('')}</span>`);
    for (const [id, step] of [['land-prev', -1], ['land-next', 1]]) {      // 끝에서 더 가면 반대쪽 끝으로
        const to = (at + step + lands.length) % lands.length;
        $(id).dataset.tab = to;
        $(id).setAttribute('aria-label', `${lands[to].n} 보기`);
    }
    $('map').classList.toggle('sky-on', !R);
    fill($('map'), !R ? heavenCard() : STAGES.slice(R.from, R.to).map((s, i) => {
        const j = R.from + i, open = j < me.open;
        return `<button type="button" class="spot${j === n ? ' on' : ''}${open ? '' : ' shut'}${bossOf(j) ? ' boss' : ''}" data-stage="${j}" aria-pressed="${j === n}">${s.n}${open ? starRow(me.stars[j]) : '<small>잠김</small>'}</button>`;
    }).join(''));
    fill($('leave'), d
        ? `<button type="button" class="btn hot" data-do="resume">이어서 하기<small>${D.n}, 무리 ${d.w + 1}${D.endless ? '' : ` / ${D.waves.length}`}</small></button>${btn('anew', '새로 시작')}`
        : `<button type="button" class="btn hot" data-do="begin"${ready ? '' : ' disabled'}>시작하기<small>${S.endless ? `${S.n}, 몇 무리까지 막을까요?` : `${S.n}, 무리 ${S.waves.length}개`}</small></button>`);
    fill($('row'), `<button type="button" class="btn${canGrow() ? ' glow' : ''}" data-do="isle">${cnt('shard', me.shards)}섬 가꾸기</button>${tile('book', '도감')}${tile('rank', window.GUEST ? '기록' : '순위')}${tile('help', '도움말')}`);
}
/* 끝없는 하늘의 칸: 이번 주의 섬과 순위 */
function heavenCard() {
    if (!skyOpen()) return `<div class="heaven shut"><img src="${pic('t-m10')}" alt=""><p><b>아직 잠겨 있어요</b><span>${josa(STAGES[ENDLESS.open - 1].n, '을', '를')} 지키면 열려요. 샘이 마를 때까지 몇 무리를 막는지 겨루는 곳이에요.</span></p></div>`;
    const S = heaven(me.sky.week), top = me.sky.rows[0], mine = me.sky.rows.find(r => r.me);
    return `<div class="heaven"><img src="${pic('t-' + S.map)}" alt=""><p><b>이번 주는 ${landOf(S.map)}</b><span>샘이 마를 때까지 막아요. ${ENDLESS.gift}무리마다 선물을 받고, ${ENDLESS.boss}무리마다 대장이 와요.</span><span class="marks"><i>이번 주 나 <b>${mine ? mine.waves + '무리' : '아직'}</b></i>${top && !window.GUEST ? `<i>${esc(top.name)} 1위 <b>${top.waves}무리</b></i>` : me.sky.best ? `<i>내 최고 <b>${me.sky.best}무리</b></i>` : ''}</span></p></div>`;
}
/* 누구와 갈까: 영웅 하나와 친구 다섯. 고르는 동안은 pick에 두고 출발할 때 기억함 */
let pick = null, fresh = null;      // fresh: 막 만난 친구 (한 번 '새 친구' 표시)
const FIVES = ['sun', 'rain', 'bolt', 'snow', 'wind'];      // 친구를 늘어놓는 차례. 윗줄이 처음 만난 친구, 아랫줄이 새 친구
function crew() {
    const { stage: n, five, who } = pick, S = stageOf(n), R = ruleOf(S), have = friendsOf(me.open), men = heroesOf(me.open), H = HEROES[who], skies = {};
    for (const w of S.waves.slice(0, 30)) for (const o of waveOf(w).list) if (FOE[o.k].sky) skies[FOE[o.k].sky] = (skies[FOE[o.k].sky] || 0) + o.n * FOE[o.k].hp * (o.chief ? CHIEF.hp : 1);
    const most = Object.keys(skies).sort((a, b) => skies[b] - skies[a]).slice(0, 3);
    const face = k => { const F = FRIEND[k], open = have.includes(k), on = five.includes(k); return `<button type="button" class="mate${on ? ' on' : ''}${open ? '' : ' shut'}" style="--c:${hueOf(k)}" data-mate="${k}" aria-pressed="${on}"${open ? '' : ' disabled'} aria-label="${open ? F.forms[0].n : '아직 못 만난 친구'}">${img(F.forms[0].pic)}${skyTag(F.sky, true)}${open && k === fresh ? '<em>새 친구</em>' : ''}<span>${open ? F.forms[0].n : '아직'}</span></button>`; };
    card('team', `<h2>누구와 갈까요?</h2><p>${S.n}</p><div class="need"><p>많이 와요${most.map(k => skyTag(k)).join('')}</p><p>이기는 친구${most.map(k => skyTag(beater(k), true)).join('')}</p></div>
        ${men.length > 1 ? `<div class="men">${men.map(k => `<button type="button" class="man${k === who ? ' on' : ''}" data-man="${k}" aria-pressed="${k === who}">${img(HEROES[k].pic)}<b>${HEROES[k].n}</b></button>`).join('')}</div><p class="art"><b>${H.art}</b> ${H.d}.</p>` : ''}
        <h3>친구 다섯<span>${five.length} / ${TEAM}</span></h3><div class="mates">${[0, 1].map(i => FIVES.map(k => KINDS.filter(o => skyOf(o) === k)[i]).map(face).join('')).join('')}</div>
        ${R ? `<small class="rule">${img(R[1])}<span>${R[2]}</span></small>` : ''}
        <div class="go2">${btn('close', '닫기')}${btn('auto', '알아서 고르기')}<button type="button" class="btn hot" data-do="depart"${five.length === TEAM ? '' : ' disabled'}>출발</button></div>`);
}
function swap(k) {
    const l = pick.five;
    if (l.includes(k)) pick.five = l.filter(x => x !== k);
    else if (l.length < TEAM) pick.five = [...l, k];
    else {      // 다섯이 차 있으면 같은 날씨의 친구와 바꿈
        const o = l.find(x => skyOf(x) === skyOf(k));
        if (!o) { no('다섯까지예요. 먼저 하나를 빼 주세요'); return; }
        pick.five = l.map(x => x === o ? k : x);
    }
    sound.tap();
    crew();
    ov.querySelector(`[data-mate=${k}]`).focus({ preventScroll: true });
}
const lamps = (n, all) => `<span class="lamps" role="img" aria-label="${all}단계 가운데 ${n}단계">${Array.from({ length: all }, (_, i) => `<i class="${i < n ? 'on' : ''}"></i>`).join('')}</span>`;
function isle() {
    card('isle', `<h2>섬 가꾸기</h2><div class="won small">${img('shard')}<b>${num(me.shards)}</b></div>${Object.entries(ISLE).map(([k, H]) => {
        const l = me.isle[k], cost = COST[l];
        return `<section>${img(H.pic)}<p><b>${H.n}${lamps(l, COST.length)}</b>${l ? `<span>지금 ${H.up[l - 1]}</span>` : ''}${cost ? `<em>가꾸면 ${H.up[l]}</em>` : ''}</p>${cost ? `<button type="button" class="btn${me.shards >= cost ? ' hot' : ''}" data-grow="${k}"${me.shards >= cost ? '' : ' disabled'} aria-label="${H.n} 가꾸기, 무지개 조각 ${cost}개">${cnt('shard', cost)}</button>` : '<span class="full">다 가꿈</span>'}</section>`;
    }).join('')}<small>무지개 조각은 판을 하고 별을 새로 딸 때 모여요.</small>${foot('close', '닫기')}`);
}
async function grow(k, b) {
    b.disabled = true;
    try { learn(await call({ action: 'grow', key: k, level: me.isle[k] })); sound.hear('bloom'); buzz(30); }
    catch (e) { no(e.status ? e.message : '서버에 닿지 않아 가꿀 수 없어요'); }
    panel();
    if (page === 'isle') isle();
}
/* 이기는 날씨 둥근 그림: 화살표 쪽을 이김 */
function wheel() {
    const l = ['sun', 'snow', 'wind', 'bolt', 'rain'], at = (i, r) => [118 + Math.cos(i / 5 * TAU - TAU / 4) * r, 112 + Math.sin(i / 5 * TAU - TAU / 4) * r];
    return `<div class="wheel" role="img" aria-label="해는 눈을, 눈은 바람을, 바람은 번개를, 번개는 비를, 비는 해를 이겨요"><svg viewBox="0 0 236 218">${l.map((_, i) => { const [x, y] = at(i + .3, 84), [X, Y] = at(i + .68, 84), a = Math.atan2(Y - y, X - x); return `<path d="M${x} ${y}L${X} ${Y}M${X + Math.cos(a + 2.5) * 11} ${Y + Math.sin(a + 2.5) * 11}L${X} ${Y}L${X + Math.cos(a - 2.5) * 11} ${Y + Math.sin(a - 2.5) * 11}"/>`; }).join('')}</svg>${l.map((k, i) => { const [x, y] = at(i, 84); return `<span style="left:${x}px;top:${y}px;--c:${SKY[k].d}">${img('k-' + k)}${SKY[k].n}</span>`; }).join('')}</div>`;
}
function book() {
    const first = k => STAGES.findIndex((_, i) => foesOf(i).includes(k)), join = joinOf;
    card('book', `<h2>도감</h2><h3>이기는 날씨</h3>${wheel()}<p>화살표가 가리키는 쪽을 이겨요. 이기는 친구가 때리면 1.5배 아파해요.</p><h3>날씨 친구들</h3>${KINDS.map(k => {
        const F = FRIEND[k], open = join(k) < me.open;
        return `<div class="kin${open ? '' : ' shut'}"><p>${skyTag(F.sky)}${open ? F.say : `${STAGES[join(k)].n}에서 만나요`}</p>${[...F.forms, ...F.ends].map(f => `<div>${img(f.pic)}${open ? f.n : '아직 몰라요'}</div>`).join('')}${open ? `<small>${F.ends.map(e => `${e.n}: ${e.d}`).join('<br>')}</small>` : ''}</div>`;
    }).join('')}<h3>영웅</h3><ul class="mob">${Object.values(HEROES).map(H => { const open = H.from < me.open; return `<li class="${open ? '' : 'shut'}">${img(H.pic)}<p><b>${open ? H.n : '아직 몰라요'}</b>${open ? `${H.art}: ${H.d}` : `${STAGES[H.from].n}에서 만나요`}</p></li>`; }).join('')}</ul>
    <h3>지역</h3><ul class="mob">${REGION.map(R => { const open = R.from < me.open; return `<li class="land${open ? '' : ' shut'}"><p><b>${R.n}</b>${open ? R.d : '아직 못 가 봤어요'}</p></li>`; }).join('')}<li class="land${skyOpen() ? '' : ' shut'}"><p><b>${ENDLESS.n}</b>${skyOpen() ? `샘이 마를 때까지 몇 무리를 막는지 겨뤄요. 주마다 섬이 바뀌고, 그 주에는 온 가족에게 같은 무리와 선물이 와요.` : `${josa(STAGES[ENDLESS.open - 1].n, '을', '를')} 지키면 열려요`}</p></li></ul>${me.stars.at(-1) ? btn('scene', '마지막 장면 다시 보기') : ''}<h3>먹구름단</h3><ul class="mob">${Object.entries(FOE).map(([k, F]) => {
        const open = first(k) < me.open, b = F.sky && beater(F.sky);
        return `<li class="${open ? '' : 'shut'}">${img(k)}<p><b>${open ? F.n : '아직 몰라요'}${open && F.sky ? skyTag(F.sky) : ''}</b>${open ? `${F.d}${b ? `. ${SKY[b].n} 친구에게 약해요` : ''}` : `${STAGES[first(k)].n}에서 나와요`}</p></li>`;
    }).join('')}</ul>${foot('close', '닫기')}`);
}
let board = 'stage';      // 보고 있는 순위: stage 판 점수, sky 끝없는 하늘
function ranks() {
    const { rows, last } = board === 'sky' ? me.sky : me.week, mine = me.best.reduce((a, b) => a + b, 0), none = `<p>${online ? window.GUEST ? '이번 주에는 아직 하지 않았어요.' : '아직 아무도 하지 않았어요. 먼저 해 보세요.' : '서버에 닿지 않아 순위를 볼 수 없어요.'}</p>`;
    const head = `<h2>이번 주 ${window.GUEST ? '내 기록' : '가족 순위'}</h2><div class="two seg" role="group" aria-label="순위 고르기">${[['stage', '판 점수'], ['sky', ENDLESS.n]].map(([k, n]) => `<button type="button" class="${k === board ? 'on' : ''}" data-board="${k}" aria-pressed="${k === board}">${n}</button>`).join('')}</div>`;
    if (board === 'sky') {
        card('rank', `${head}${rows.length ? `<ol>${rows.map((r, i) => `<li class="${r.me ? 'me' : ''}"><b>${i + 1}</b><p><b>${esc(r.name)}</b>먹구름단 ${num(r.kills)}마리</p><strong>${r.waves}무리</strong></li>`).join('')}</ol>` : none}
            ${last && !window.GUEST ? `<p>지난주 1위는 ${esc(last.name)}, ${last.waves}무리였어요.</p>` : ''}${me.sky.best ? `<p>지금까지 내 최고 기록은 ${me.sky.best}무리예요.</p>` : ''}<small>한 번에 가장 많이 막은 무리로 겨뤄요. 월요일마다 섬이 바뀌고 새로 시작해요.</small>${foot('close', '닫기')}`);
        return;
    }
    card('rank', `${head}${rows.length ? `<ol>${rows.map((r, i) => `<li class="${r.me ? 'me' : ''}"><b>${i + 1}</b><p><b>${esc(r.name)}</b>${r.place}, 별 ${r.stars}개</p><strong>${num(r.score)}</strong></li>`).join('')}</ol>` : none}
        ${last && !window.GUEST ? `<p>지난주 1위는 ${esc(last.name)}, ${num(last.score)}점이었어요.</p>` : ''}${mine ? `<p>지금까지 내 최고 점수를 모두 더하면 ${num(mine)}점이에요.</p>` : ''}<small>판마다 가장 높은 점수를 더해요. 월요일마다 새로 시작해요.</small>${foot('close', '닫기')}`);
}
function help() {
    card('help', `<h2>도움말</h2><ul class="steps">
        <li>${img('sun1')}<span>빗방울로 친구를 불러 밝은 자리에 세워요. 친구들은 저절로 싸워요.</span></li>
        <li>${img('sun2')}<span>같은 친구 둘을 겹치면 진화해요. 한 번 더 진화할 때는 두 모습 가운데 하나를 골라요.</span></li>
        <li>${img('k-rain')}<span>무리마다 날씨가 바뀌고, 그 날씨의 친구는 40% 더 세져요. 날씨 부르기로 바꿀 수도 있어요.</span></li>
        <li>${img('kid')}<span>땅을 누르면 영웅이 걸어가요. 영웅마다 재주가 하나씩 있어요. 하늬는 연을 날려 둘레의 먹구름단을 하늘로 띄워요.</span></li>
        <li>${img('h-spring')}<span>먹구름단이 무지개 샘에 들어가면 샘의 힘이 줄어요. 많이 남을수록 별을 더 받아요.</span></li>
        <li>${img('shard')}<span>판이 끝나면 받는 무지개 조각으로 섬을 가꾸면 다음 판이 쉬워져요.</span></li>
        <li>${img('king')}<span>끝없는 하늘에서는 샘이 마를 때까지 몇 무리를 막는지 가족과 겨뤄요. 주마다 섬이 바뀌어요.</span></li></ul>
        <h3>이기는 날씨</h3>${wheel()}${finger ? '' : '<small>자판: 1 2 3 친구 고르기, R 다시 뽑기, 스페이스 다음 무리, Q 영웅 재주, W 날씨 부르기, F 빠르기, Esc 멈춤</small>'}
        ${live ? foot('back', '돌아가기') : `<div class="two">${btn('mute', `소리 ${mute ? '꺼짐' : '켜짐'}`)}${btn('tune', `음악 ${still ? '꺼짐' : '켜짐'}`)}</div>${foot('close', '닫기')}`}`);
}
/* 첫 화면의 그림: 섬 위에서 노는 친구들 */
const SHOW = { p: { w: 832, h: 1472, at: [['sun1', .39, .655, .052], ['rain1', .72, .635, .05], ['snow1', .60, .588, .042], ['bolt1', .27, .625, .046], ['wind1', .57, .675, .054], ['kid', .47, .685, .06]] }, l: { w: 1472, h: 832, at: [['sun1', .32, .755, .105], ['rain1', .60, .73, .1], ['snow1', .52, .625, .085], ['bolt1', .27, .69, .09], ['wind1', .53, .80, .105], ['kid', .42, .815, .12]] } };
function drawHome(t) {
    const W = seen.w, H = seen.h, P = SHOW[wide ? 'l' : 'p'], k = wide ? 'home-l' : 'home-p', im = IMG[k], side = wide ? $('panel').offsetWidth : 0, w = W - side + (wide ? 4 : 0), h = wide ? H : H - $('panel').offsetHeight + 26;
    g.setTransform(view.d, 0, 0, view.d, 0, 0);
    if (!im || !im.ok) { want(k); g.fillStyle = '#8fcdf2'; g.fillRect(0, 0, W, H); return; }
    const s = wide ? Math.max(w / P.w, h / P.h) : Math.max(W / P.w, h / (P.h * .82)), x = (w - P.w * s) * (wide ? .3 : .5), low = clamp(.72 + (h / (P.h * s) - .5) * .4, .72, .82), y = wide ? (h - P.h * s) * .6 : Math.min(0, h - P.h * s * low);      // 짧은 화면은 섬의 아래쪽을 판 뒤로 숨겨서 이름이 친구들을 가리지 않게
    g.imageSmoothingQuality = 'high';
    g.drawImage(im, x, y, P.w * s, P.h * s);
    for (const [who, px, py, ph] of P.at) {
        const X = x + px * P.w * s, Y = y + py * P.h * s, size = ph * P.h * s, i = P.at.findIndex(o => o[0] === who), hop = calm ? 0 : Math.max(0, Math.sin(t * 2.2 + i * 2.4) - .62) * size * .5;
        dot(g, X, Y, size * .34, 'rgba(24, 60, 40, .25)', size * .1);
        put(g, who, X, Y + 2 - hop, size, { sy: 1 + Math.sin(t * 2.6 + i * 1.7) * .02, flip: i % 2 ? -1 : 1 });
    }
}

/* ───────── 단추 ───────── */
const DO = {
    begin() { depart(); }, close: shut, auto() { pick.five = [...bestFive(pick.stage, me.open)]; crew(); },
    depart() { store.set('five', pick.five); store.set('who', pick.who); fresh = null; begin(pick.stage); }, isle, book, help, scene,
    rank() { board = tab === HEAVEN || tab === null && isSky(chosen()) ? 'sky' : 'stage'; ranks(); },
    after() { if (live && after) { const f = after; after = null; f(); } else shut(); },
    resume() { if (saved) enter({ ...saved }); },
    anew() { card('ask', `<h2>새로 시작할까요?</h2><p>하던 판은 여기까지로 하고, 막아 낸 만큼 무지개 조각을 받아요.</p>${btn('yes', '새로 시작하기', 'hot')}${btn('close', '그대로 두기')}`); },
    yes() { if (saved) giveUp(saved); saved = null; me.run = null; flush().catch(() => null).then(() => { if (!live) panel(); }); shut(); panel(); },
    later() { saved = run && run.data ? run : null; run = null; home(); },
    isleward() { home(); connect(); }, grow() { home(); connect(); isle(); },
    again() { const n = war && !war.S.endless ? war.stage : chosen(); home(); if (!saved) begin(n); },
    back() { paused(); },
    mute() { mute = !mute; store.set('mute', mute); quietly('mute'); }, tune() { still = !still; store.set('still', still); quietly('tune'); },
    reroll() { if (!live || war.phase === 'over') return; if (war.reroll()) { bare(); keep(); } else no(`빗방울 ${REROLL}개가 있어야 다시 뽑아요`); },
    sell() { const m = hand.pick; if (!m) return; const n = nameOf(m); bare(); toast(`${josa(n, '을', '를')} 보내고 빗방울 ${war.sell(m)}개를 받았어요`); keep(); },
    unpick: bare,
};
function quietly(k) {
    sound.set(!still && !mute, !mute);
    sound.wake();
    if (page === 'help') help(); else paused();
    ov.querySelector(`[data-do=${k}]`).focus({ preventScroll: true });
}
function start() {
    if (!live || busy() || war.phase !== 'ready') return;
    if (!war.mates.length && !war.w) { no('먼저 친구를 불러 주세요'); return; }
    if (hand.spot) bare();
    if (war.begin()) keep(true);
}
function kite() { if (!live || busy()) return; if (war.kite()) { told.kite = true; buzz(20); } else no(war.phase !== 'fight' ? '먹구름단이 올 때 쓸 수 있어요' : `${Math.ceil(war.hero.skill)}초 뒤에 쓸 수 있어요`); }
function faster() { speed = speed > 1 ? 1 : 2; store.set('speed', speed); sound.tap(); }
document.addEventListener('click', e => {
    const b = e.target.closest('button');
    if (!b || b.disabled) return;
    sound.wake();
    const d = b.dataset;
    if ((d.end || d.gift || d.play || page === 'over' || page === 'end') && performance.now() - shownAt < 380) return;      // 저절로 뜬 화면을 모르고 누른 것
    if (d.do) { sound.tap(); DO[d.do](b); }
    else if (d.gift) { shut(); if (war.take(d.gift)) { buzz(30); toast(`${josa(GIFT[d.gift].n, '을', '를')} 받았어요!`); keep(true); } }
    else if (d.board) { board = d.board; sound.tap(); ranks(); ov.querySelector(`[data-board=${board}]`).focus({ preventScroll: true }); }
    else if (d.end) { shut(); war.choose(+d.end); keep(); }
    else if (d.sky) { shut(); if (war.callSky(d.sky)) { toast(`${josa(SKY[d.sky].n, '을', '를')} 불렀어요!`); keep(); } }
    else if (d.grow) grow(d.grow, b);
    else if (d.play) { const n = +d.play; store.set('stage', n); tab = null; home(); if (!saved) depart(n); }
    else if (d.mate) swap(d.mate);
    else if (d.man) { pick.who = d.man; sound.tap(); crew(); ov.querySelector(`[data-man=${d.man}]`).focus({ preventScroll: true }); }
    else if (d.tab) {
        const was = store.get('stage');
        tab = +d.tab;
        if (tab === HEAVEN) { if (skyOpen() && was !== 'sky') { store.set('was', chosen()); store.set('stage', 'sky'); } }      // 끝없는 하늘은 고르는 판이 따로 없음
        else if (was === 'sky') store.set('stage', store.get('was', me.open - 1));
        sound.tap();
        panel();
    }
    else if (d.stage) {
        const n = +d.stage;
        if (n >= me.open) { no(`${josa(STAGES[n - 1].n, '을', '를')} 먼저 지켜 주세요`); return; }
        store.set('stage', n);
        sound.tap();
        panel();
    } else if (d.card && !e.detail) take(+d.card);      // 자판으로 누름 (손가락과 마우스는 lift가 받음)
});
/* 첫 화면의 판을 옆으로 밀어 지역 넘기기 */
let swipe = null;
$('panel').addEventListener('touchstart', e => { const t = e.touches[0]; swipe = e.touches.length === 1 ? [t.clientX, t.clientY] : null; }, { passive: true });
$('panel').addEventListener('touchend', e => {
    if (!swipe) return;
    const t = e.changedTouches[0], x = t.clientX - swipe[0], y = t.clientY - swipe[1];
    swipe = null;
    if (Math.abs(x) > 45 && Math.abs(x) > Math.abs(y) * 1.8) $(x < 0 ? 'land-next' : 'land-prev').click();
});
$('panel').addEventListener('touchcancel', () => { swipe = null; });
$('stop').onclick = () => { sound.tap(); pause(); };
$('kite').onclick = kite;
$('call').onclick = () => { if (live && !busy()) { sound.tap(); skyCard(); } };
$('speed').onclick = faster;
$('next').onclick = start;
addEventListener('keydown', e => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key === 'Escape') { if (!e.repeat) back(); return; }
    if (busy() || !live || e.repeat) return;
    const k = e.code;
    sound.wake();
    if (/^(Digit|Numpad)[123]$/.test(k)) take(+k.at(-1) - 1);
    else if (k === 'Space') { e.preventDefault(); if (document.activeElement) document.activeElement.blur(); start(); }
    else if (k === 'KeyR') DO.reroll();
    else if (k === 'KeyQ') kite();
    else if (k === 'KeyW') skyCard();
    else if (k === 'KeyF') faster();
    else if (k === 'KeyP') pause();
});

/* 뒤로: 덮은 화면 닫기 → 고른 것 놓기 → 멈춤 → 첫 화면. 첫 화면에서는 false (게임 목록으로) */
function back() {
    if (page === 'bloom') { toast('두 모습 가운데 하나를 골라 주세요'); return true; }
    if (page === 'gift') { toast('선물 하나를 골라 주세요'); return true; }
    if (page === 'end') { DO.after(); return true; }
    if (page === 'over') { DO.isleward(); return true; }
    if (page === 'help' && live) { paused(); return true; }
    if (page) { shut(); return true; }
    if (!live) return false;
    if (hand.card >= 0 || hand.pick || hand.spot) { bare(); return true; }
    pause();
    return true;
}

/* ───────── 다른 앱·탭으로 가거나 창을 닫을 때 ───────── 멈추고 저장 */
let asleep = false;
function leave() {
    if (live && war.phase !== 'over') { keep(true); touch = null; hand.at = null; if (!busy()) paused(); }
    awake(false);
    asleep = true;
    sound.sleep();
}
function wakeUp() {
    if (asleep && live) awake(true);
    asleep = false;
    if (!live && ready && performance.now() - seenAt > 15000) connect();      // 앱은 게임 탭을 열어 둔 채로 두므로 그사이 바뀐 것을 새로 읽음
}
addEventListener('pagehide', leave);
document.addEventListener('visibilitychange', () => { if (document.hidden) leave(); else wakeUp(); });
for (const n of ['pointerdown', 'keydown', 'focus', 'pageshow', 'online']) addEventListener(n, wakeUp, true);
if (window.LedgerApp) root.classList.add('in-app');
window.appTabHidden = leave;
window.appGesture = () => '';
window.ledgerBack = () => { if (page === 'pause') { DO.later(); return true; } return back(); };

/* ───────── 돌리기 ───────── */
let last = 0;
function frame(now) {
    requestAnimationFrame(frame);
    if (document.hidden || asleep) return;
    const gap = (now - last) / 1000, dt = Math.min(.034, gap || 0);
    last = now;
    clock += dt;
    if (!live) { drawHome(clock); return; }
    if (!busy()) {
        for (let i = 0; i < speed; i++) war.step(dt);
        fx.step(dt);
        weather.set(war.sky);
        weather.step(dt);
        if (war.pick) bloom(war.pick);
        else if (war.due) { bare(); hud(); gifts(war.due); }
        if (hand.pick && (!hand.pick.pad || hand.pick.pad.mate !== hand.pick)) bare();
        guide();
        hud();
        if (gap < .5) adapt(gap);
    }
    drawWar(g, war, hand, clock);
}
panel();
fit();
Promise.all([want(wide ? 'home-l' : 'home-p'), ...SHOW.p.at.map(o => want(o[0]))]).then(() => {
    if (!live) document.body.classList.add('ready');
    requestAnimationFrame(frame);
});
sound.music('home');
connect();
new ResizeObserver(() => { if (stage.clientWidth !== seen.w || stage.clientHeight !== seen.h) fit(); }).observe(stage);
new ResizeObserver(() => { if (live) fit(); }).observe($('dock'));
new ResizeObserver(() => stage.style.setProperty('--nav', $('site-top').offsetHeight + 'px')).observe($('site-top'));
