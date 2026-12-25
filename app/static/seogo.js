// 서고의 밤: 화면·소리·조작·저장. 규칙은 seogo-sim.js와 seogo-quest.js(사건과 유물)·seogo-deep.js(깊은 밤과 보스), 그림은 seogo-art.js와 seogo-art2~4.js, 그리기는 seogo-draw.js
// - 하던 판·금화·키운 힘·해금·깊은 밤·가방·옷·순위는 계정에 둠 (/api/games/seogo, 서버 games.py). 하던 판은 이 기기에도 사본을 두어 연결이 끊겨도 잃지 않음
// - YeYe홈 앱: 다른 탭으로 옮기면 window.appTabHidden, 뒤로가기는 window.ledgerBack이 불림. 끌어내려 새로고침은 window.appGesture로 막음
'use strict';

/* ───────── 이 기기에 두는 것: 소리 끔, 키운 힘과 가방 쓰기, 고른 스테이지·캐릭터·재주·깊은 밤 단계, 열린 것과 그 가운데 본 것, 이긴 단계와 입은 옷, 하던 판 사본, 아직 못 보낸 결과 ───────── */
const store = {
    get(k, d = null) { try { return JSON.parse(localStorage.getItem('seogo-' + k)) ?? d; } catch (e) { return d; } },
    set(k, v) {
        try { if (v === null) localStorage.removeItem('seogo-' + k); else localStorage.setItem('seogo-' + k, JSON.stringify(v)); } catch (e) { /* 저장이 막힌 곳에서는 그냥 넘어감 */ }
    },
};

/* ───────── 소리 (화면을 한 번 누른 뒤부터, 모두 합성음. 배경음악은 seogo-music.js) ───────── */
let AC = null, master = null, noise = null;     // 소리 장치, 전체 크기, 잡음 한 토막
let muted = store.get('mute', false);
const heard = {};                               // 소리마다 마지막으로 난 시각
function audio() {
    if (AC) { if (AC.state === 'suspended') AC.resume(); return; }
    try {
        AC = new (window.AudioContext || window.webkitAudioContext)();
        master = AC.createGain();
        master.gain.value = muted ? 0 : .55;
        master.connect(AC.createDynamicsCompressor()).connect(AC.destination);
        noise = AC.createBuffer(1, AC.sampleRate * .6, AC.sampleRate);
        const d = noise.getChannelData(0);
        for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
        const low = AC.createGain();
        low.gain.value = .5;     // 효과음보다 작게
        low.connect(master);
        MUSIC.open(AC, low, lite, '/seogo-music.js');
    } catch (e) { AC = null; }
}
/* 높이 f에서 to까지 d초 동안 나는 음 */
function tone(f, d, type = 'triangle', v = .15, to = f, at = 0) {
    const t = AC.currentTime + at, o = AC.createOscillator(), g = AC.createGain();
    o.type = type;
    o.frequency.setValueAtTime(f, t);
    if (to !== f) o.frequency.exponentialRampToValueAtTime(to, t + d);
    g.gain.setValueAtTime(.0001, t);
    g.gain.linearRampToValueAtTime(v, t + .006);
    g.gain.exponentialRampToValueAtTime(.0006, t + d);
    o.connect(g).connect(master);
    o.start(t);
    o.stop(t + d + .03);
}
/* 쉭 하는 잡음 */
function hiss(d, f, v, to = f, at = 0) {
    const t = AC.currentTime + at, s = AC.createBufferSource(), b = AC.createBiquadFilter(), g = AC.createGain();
    s.buffer = noise;
    b.type = 'bandpass';
    b.Q.value = .9;
    b.frequency.setValueAtTime(f, t);
    b.frequency.exponentialRampToValueAtTime(to, t + d);
    g.gain.setValueAtTime(v, t);
    g.gain.exponentialRampToValueAtTime(.0006, t + d);
    s.connect(b).connect(g).connect(master);
    s.start(t, Math.random() * .2, d + .03);
}
const key = m => 440 * 2 ** ((m - 69) / 12);     // 미디 번호 → 높이
const tune = (notes, d, type, v, gap) => { const up = MUSIC.shift(G.stage); notes.forEach((m, i) => tone(key(m + up), d, type, v, undefined, i * gap)); };     // 라단조로 적은 음을 스테이지의 조로 옮김
/* 같은 소리가 겹쳐 시끄럽지 않게 둔 사이 (초) */
const GAP = { hit: .06, pop: .05, coin: .05, quill: .09, jet: .09, type: .12, plane: .15, slam: .07, hurt: .1, blot: .1, fire: .12, warn: .5, swish: .1, splash: .08, boom: .08, cat: .12, roar: .4, bell: .15, star: .09 };
const SOUND = {
    hit() { tone(230, .045, 'square', .022, 130); },
    pop() { tone(300 + rnd(90), .1, 'triangle', .085, 95); },
    gem() { climb.got = true; },     // 소리는 바가 찬 만큼 gems1이 냄
    coin() { tune([88, 93], .11, 'square', .028, .06); },
    quill() { hiss(.07, 2600, .1, 4200); },
    jet() { hiss(.06, 1500, .05, 2600); },
    plane() { hiss(.2, 900, .12, 2600); },
    type() { tone(1250, .03, 'square', .03, 700); hiss(.03, 3200, .05); },
    slam() { tone(150, .16, 'sine', .3, 48); hiss(.08, 500, .16, 200); },
    slamBig() { tone(120, .34, 'sine', .45, 34); hiss(.2, 420, .3, 120); },
    splash() { tone(320, .13, 'sine', .11, 120); hiss(.12, 620, .08, 260); },
    swish() { hiss(.13, 1700, .13, 560); },
    boom() { tone(140, .2, 'sine', .22, 48); hiss(.16, 480, .18, 140); },
    cat() { hiss(.06, 3800, .08, 2100); },
    roar() { tone(150, .26, 'sawtooth', .07, 82); hiss(.2, 420, .1, 190); },
    blot() { tone(260, .16, 'sine', .12, 90); },
    fire() { hiss(.14, 760, .09, 300); },
    warn() { tone(620, .1, 'square', .04); tone(620, .1, 'square', .04, undefined, .16); },
    hurt() { tone(200, .16, 'sawtooth', .12, 80); hiss(.1, 800, .14, 300); },
    heal() { tune([72, 76, 79], .16, 'sine', .12, .06); },
    wipe() { hiss(.45, 700, .3, 4200); },
    level() { tune([69, 72, 76, 81], .22, 'triangle', .13, .07); },
    pick() { tune([77, 84], .13, 'triangle', .13, .06); },
    evolve() { tune([65, 72, 77, 81, 84, 89], .5, 'triangle', .14, .075); },
    big() { tone(82, .5, 'sawtooth', .13, 60); hiss(.4, 200, .2, 90); },
    boss() { tune([50, 51, 44], .7, 'sawtooth', .13, .24); hiss(.9, 180, .25, 80); },
    win() { tune([74, 78, 81, 86], .3, 'triangle', .14, .09); },
    bell() { tune([81], .7, 'sine', .1, 0); tune([93], .45, 'sine', .04, 0); },
    quest() { tune([74, 81, 78, 86], .32, 'triangle', .12, .1); },
    star() { tune([90 + rnd(6) | 0], .12, 'sine', .05, 0); },
    slow() { tone(520, .5, 'sine', .13, 130); hiss(.5, 1400, .08, 300); },
    dawn() { tune([62, 66, 69, 74, 78, 81], 1.5, 'sine', .11, .17); },
    lose() { tune([69, 65, 62, 57], .5, 'triangle', .14, .19); },
};
function sound(k) {
    if (!AC || muted) return;
    const now = AC.currentTime;
    if (now - (heard[k] ?? -9) < (GAP[k] || 0)) return;
    heard[k] = now;
    SOUND[k]();
}
/* 배경음악(seogo-music.js): 판을 하는 동안 흐르고, 카드를 고르는 동안에는 작고 먹먹하게, 멈추거나 끝나면 잦아듦 */
function music() {
    if (!AC || muted || AC.state !== 'running') return;
    const inRun = !G.bot && (G.mode === 'play' && page === 'play' || G.mode === 'level' && page === 'level');
    if (inRun) MUSIC.play({ stage: G.stage, boss: !!G.boss, part: G.t < 100 ? 0 : G.t < 270 ? 1 : 2, hush: page === 'level' });
    else { MUSIC.rest(); if (page === 'home') MUSIC.tune(); }
}
/* 조각 소리: 경험치바가 찬 만큼 높은 음. 바가 조금씩 차면 같은 음이 작게 이어지다 한 칸씩 오르고,
   한꺼번에 많이 차면 사이 음을 빠르게 훑고 올라감. 레벨이 오르면 다시 낮은 음부터 */
const climb = { step: -1, lv: 0, stage: '', got: false, at: 0, notes: [] };
function gems1() {
    if (!AC || muted || G.mode !== 'play' || G.bot) return;
    if (climb.lv !== G.lv || climb.stage !== G.stage) Object.assign(climb, { step: -1, lv: G.lv, stage: G.stage, notes: MUSIC.scale(G.stage) });
    const top = climb.notes.length - 1, goal = Math.min(top, Math.floor(G.xp / G.need * (top + 1))), now = AC.currentTime;
    if (!climb.got && climb.step >= goal || now - climb.at < .045) return;
    if (climb.step < 0 && !climb.got) return;     // 새 레벨에서는 처음 하나를 주운 때부터
    const up = goal > climb.step;
    if (up) climb.step = climb.step < 0 ? goal : climb.step + Math.ceil((goal - climb.step) / 3);
    else if (now - climb.at < .07) return;
    climb.got = false;
    climb.at = now;
    const f = key(climb.notes[climb.step]);
    tone(f, .15, 'sine', up ? .12 : .07);
    tone(f * 2, .08, 'sine', up ? .03 : .014);
}

/* ───────── 계정에 저장 ───────── */
const API = '/api/games/seogo';
let me = null;          // 서버가 준 내 상태 {me 회원 번호, gold, power, shop, run, best, plays, wins, week 스테이지마다 순위, locks 해금, deep 스테이지마다 이긴 깊은 밤 단계, bag 가방과 옷장}. 닿지 않으면 null
let ready = false;      // 처음 읽기가 끝났는지
let run = null;         // 지금 하는 판 {id 판 번호, seq 저장할 때마다 커지는 순번, data 담은 내용}
let held = null;        // 이어서 할 수 있는 판 (모양은 run과 같음)
let keptAt = 0, sentAt = 0;     // 이 기기에 담은 때(판 안의 시각), 서버에 보낸 때
async function call(body) {
    const res = await fetch(API, body
        ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), keepalive: true }     // keepalive: 창을 닫아도 마저 보냄
        : { cache: 'no-store', signal: AbortSignal.timeout?.(8000) });
    const data = await res.json();
    if (!res.ok) throw Object.assign(new Error(data.message || ''), { status: res.status });
    return data;
}
const who = () => me ? me.me : store.get('who', 0);
/* 끝난 판의 결과를 줄에 세우고 차례로 보냄. 닿지 않으면 줄에 남겨 두었다가 다음에 다시 (서버는 같은 판을 한 번만 셈) */
const queue = (id, result, over = false) => store.set('unsent', [...store.get('unsent', []), { who: who(), id, result, ...(over ? { over } : {}) }].slice(-20));     // over: 끝없는 밤의 결과 (그 판의 이긴 결과 뒤에 섬)
async function flush() {
    let out = null;
    for (const x of store.get('unsent', [])) {
        if (me && x.who && x.who !== me.me) continue;     // 같은 기기를 쓰는 다른 가족의 것
        try { out = me = await call({ action: x.over ? 'over' : 'finish', run: x.id, result: x.result }); } catch (e) { if (e.status !== 400) throw e; }
        store.set('unsent', store.get('unsent', []).filter(y => y.id !== x.id || !!y.over !== !!x.over));
    }
    return out;
}
const result = win => ({ secs: Math.floor(Math.min(G.t, RUN)), kills: G.kills, level: G.lv, bosses: G.down, win, gold: purse(win), ranked: fair(),
    stage: G.stage, hero: G.hero, beat: G.beat, evos: G.w.filter(w => w.e).length, chests: G.boxes, deep: G.deep, kit: [...G.kit] });
const fair = () => !Object.values(G.power).some(Boolean) && !G.kit.length;     // 순위에 올라가는 판인지: 키운 힘도 준비물도 없이
const overtime = () => ({ secs: Math.floor(beyond()), gold: spoils() });        // 끝없는 밤의 결과

/* 하던 판 담아 두기: 이 기기에는 5초마다, 서버에는 15초마다. now면 둘 다 바로 */
function keep(now = false) {
    if (!run || G.bot || !['play', 'level', 'pause'].includes(G.mode)) return;
    keptAt = G.t;
    run.data = pack(G.mode === 'level' && deck === 'card' ? cards : null);     // 유물은 G.offer로, 상인은 사건으로 남음
    run.seq++;
    store.set('run', { who: who(), ...run });
    if (now || performance.now() - sentAt > 15000) send(run);
}
async function send({ id, seq, data }) {
    sentAt = performance.now();
    try {
        const out = await call({ action: 'save', run: id, seq, data });
        if (out.stale) elsewhere(id, out.state);
    } catch (e) { /* 이 기기에 사본이 있으니 다음에 다시 보냄 */ }
}
/* 서버에 더 새로운 것이 있음: 다른 기기에서 그 판을 더 했거나 끝냄 */
function elsewhere(id, state) {
    const mine = [run, held].find(r => r && r.id === id), there = state.run;
    if (!mine || (there && there.id === id && there.seq <= mine.seq)) return;     // 내가 보낸 것끼리 순서가 바뀌었을 뿐
    me = state;
    held = there;
    run = null;
    store.set('run', null);
    if (page === 'home' || app.classList.contains('playing')) {
        notice = there ? '다른 기기에서 더 진행한 판이 있어요' : '이 판은 다른 기기에서 끝났어요';
        home();
    }
}
/* 처음 열 때와 처음 화면으로 돌아왔을 때: 서버 상태를 읽고, 이 기기에 남은 것(못 보낸 결과와 저장)부터 맞춤 */
let seenAt = 0;
async function connect() {
    seenAt = performance.now();
    const before = held;
    try {
        me = await call();
        await flush();
        if (run) {     // 기다리는 사이에 이어서 하기 시작함: 다른 기기에서 더 했거나 끝낸 판인지만 봄
            if (before && run.id === before.id) elsewhere(run.id, me);
            return;
        }
        const mine = store.get('run');
        if (mine && (!mine.who || mine.who === me.me)) {
            const there = me.run;
            if (there && there.id !== mine.id) {     // 그사이 다른 기기에서 새 판을 시작함: 이 기기의 판은 끝난 것으로 보내 점수와 금화를 받음
                giveUp(mine);
                await flush();
            } else if (!there || there.seq < mine.seq) {
                const out = await call({ action: 'save', run: mine.id, seq: mine.seq, data: mine.data });
                me = out.stale ? out.state : { ...me, run: mine };
            }
            store.set('run', null);
        }
        store.set('who', me.me);
        held = me.run;
    } catch (e) {
        if (e.status === 401 && !window.GUEST) { location.reload(); return; }     // 로그인이 풀림: 서버가 로그인 창으로 보냄
        if (run) return;
        held = store.get('run') || (me && me.run);
    }
    ready = true;
    if (page === 'home') home();
}
/* 이어서 하지 않을 판을 끝난 것으로 줄에 세움 */
function giveUp(r) {
    if (unpack(r.data)) { if (G.endless) queue(r.id, overtime(), true); else queue(r.id, result(false)); }
    store.set('run', null);
    demo();
}

/* ───────── 해금: 도전을 채우면 열리고, 금화를 내면 바로 열림 ───────── */
/* 갈래.이름 → 여는 도전. 채울 만큼과 값, 지금까지 채운 만큼은 서버(games.py의 LOCKS)가 줌. 이름·그림·설명은 규칙(seogo-sim.js)의 것 */
const LOCKS = {
    'stage.yard': '큰 서고에서 새벽 맞기', 'stage.press': '눈 내린 안마당에서 새벽 맞기', 'stage.sky': '지하 인쇄소에서 새벽 맞기',
    'hero.post': '적을 모두 5,000마리 쓰러뜨리기', 'hero.guard': '한 판에서 레벨 30 되기', 'hero.imp': '보스를 모두 10번 잠재우기', 'hero.printer': '무쇠 인쇄기 잠재우기', 'hero.rabbit': '옥상 천문대에서 새벽 맞기',
    'skill.roll': '세 판 하기', 'skill.wind': '한 판에서 레벨 20 되기', 'skill.clock': '먹물 사서 잠재우기', 'skill.twin': '그믐달 여우 잠재우기',
    'weapon.scissors': '무기 하나 진화시키기', 'weapon.needle': '한 판에서 3,000마리 쓰러뜨리기', 'weapon.bell': '눈 내린 안마당에서 5분 버티기', 'weapon.club': '꼬마 도깨비로 5분 버티기',
    'item.charm': '상자 20개 열기', 'item.scroll': '한 판에서 무기 셋 진화시키기', 'item.pouch': '금화를 모두 3,000닢 모으기',
};
const GROUP = { stage: '스테이지', hero: '캐릭터', skill: '재주', weapon: '무기', item: '물건' };
const ITEM = { charm: { n: '붉은 부적', d: '8초 동안 모든 공격이 두 배로 세져요' }, scroll: { n: '금빛 두루마리', d: '바로 레벨이 하나 올라요' }, pouch: { n: '복주머니', d: '금화가 한꺼번에 쏟아져요' } };
/* 고르기 화면에 나오는 것 모두 {id 갈래.이름, g 갈래, k 이름, n·d·ic 이름·설명·그림, by 여는 도전 (처음부터 있던 것은 없음)} */
const THINGS = ['stage.lib', 'hero.lib', ...Object.keys(LOCKS)].map(id => {
    const [g, k] = id.split('.'), v = { stage: STAGES, hero: HERO, skill: SKILL, weapon: WEAP, item: ITEM }[g][k];
    return { id, g, k, n: v.n, d: g === 'weapon' ? v.d[0] : v.d, ic: v.ic || v.art || k, by: LOCKS[id] };
});
/* 열린 것. 서버에 닿지 않으면 마지막으로 본 것 */
const opens = () => me ? Object.keys(LOCKS).filter(id => me.locks[id].open) : store.get('open', []);
const isOpen = id => !LOCKS[id] || opens().includes(id);
/* 깊은 밤: 그 스테이지에서 새벽을 맞은 가장 깊은 단계 (보통 밤은 0, 아직이면 -1)와 지금 할 수 있는 가장 깊은 단계 */
const won = at => (me ? me.deep : store.get('nights', {}))[at] ?? -1;
const reach = at => Math.min(DEEP.length - 1, won(at) + 1);
/* 갈아입는 옷: {n 이름, h 입는 캐릭터, art 그림}. 값과 가지고 있는지는 서버(games.py의 COATS)가 줌 */
const COATS = {
    han: { n: '설빔', h: 'lib', art: 'cHan' }, snow: { n: '눈밭 솜옷', h: 'lib', art: 'cSnow' }, star: { n: '별밤 외투', h: 'lib', art: 'cStar' },
    rain: { n: '노란 비옷', h: 'post', art: 'cRain' }, gat: { n: '두루마기와 갓', h: 'guard', art: 'cGat' }, tiger: { n: '호랑이 잠옷', h: 'imp', art: 'cTiger' },
    suit: { n: '초록 양복', h: 'printer', art: 'cSuit' }, rainbow: { n: '색동 한복', h: 'rabbit', art: 'cRainbow' },
};
/* 그 캐릭터가 입은 옷의 그림 이름 (처음 옷이면 '') */
const dressed = hero => { const c = COATS[(me ? me.bag.wear : store.get('wear', {}))[hero]]; return c && c.h === hero ? c.art : ''; };
/* 다음 판에 쓸 것. 재주는 고르지 않았으면 먼저 열린 것 */
function chosen() {
    const c = store.get('chosen', {}), ok = (g, k) => THINGS.some(o => o.g === g && o.k === k) && isOpen(`${g}.${k}`);
    const at = ok('stage', c.stage) ? c.stage : 'lib', hero = ok('hero', c.hero) ? c.hero : 'lib';
    return { stage: at, hero, skill: ok('skill', c.skill) ? c.skill : Object.keys(SKILL).find(k => ok('skill', k)) || '', deep: Math.max(0, Math.min(reach(at), store.get('deep', {})[at] || 0)), coat: dressed(hero) };
}
/* 아직 고르기 화면에서 보지 않은 열린 것 */
const unseen = () => { const seen = store.get('seen', []); return opens().filter(id => !seen.includes(id)); };

/* ───────── 화면 위 글자 ───────── */
const TOUCH = /Android|iPhone|iPad/.test(navigator.userAgent) || (/Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1);     // 휴대폰·태블릿 (아이패드는 맥이라고 알림). 터치되는 PC는 키보드 안내를 봄
/* 휴대폰·태블릿의 막대: fix 왼쪽 아래에 고정, any 누른 곳에 나타남. 멈춤 화면과 처음 화면에서 고르고 이 기기가 기억함 */
const HOLD = { fix: ['왼쪽 아래 고정', '왼쪽 아래 <br>고정'], any: ['누른 곳에 나타남', '누른 곳에 <br>나타남'] };
let hold = store.get('hold', 'fix') === 'any' ? 'any' : 'fix';
function setHold(k) {
    hold = k;
    store.set('hold', k);
    sound('pick');
}
const ov = $('ov'), was = {};
const esc = s => String(s).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const num = n => Math.round(n).toLocaleString('ko-KR');
const clock = s => { s = Math.max(0, Math.ceil(s)); return `${s / 60 | 0}:${String(s % 60).padStart(2, '0')}`; };
const pic = k => `<img src="${icon(k)}" alt="">`;
const each = (...list) => list.map(t => `<i class="one">${t}</i>`).join(' ');     // 줄이 넘치면 문장 사이에서 바뀌게
const coins = n => `<span class="gold">${pic('coin')}${num(n)}</span>`;
const pips = (n, max) => `<span class="pips">${'<i class="on"></i>'.repeat(n)}${'<i></i>'.repeat(max - n)}</span>`;
/* 바뀐 것만 고침 */
const text = (id, v) => { if (was[id] !== v) { was[id] = v; $(id).textContent = v; } };
const wide = (id, v) => { v = Math.round(clamp(v, 0, 1) * 500) / 500; if (was[id] !== v) { was[id] = v; $(id).style.transform = `scaleX(${v})`; } };
const flag = (el, name, v) => { const k = name + el.id; if (was[k] !== v) { was[k] = v; el.classList.toggle(name, v); } };
/* 지금 든 무기(위 줄)와 도구(아래 줄) */
const slots = () => [
    ...G.w.map(w => `<span class="${w.e ? 'evo' : ''}">${pic(w.e ? WEAP[w.k].ei : WEAP[w.k].ic)}${w.e ? '' : pips(w.l, TOP)}</span>`),
    ...Array(SLOTS - G.w.length).fill('<span></span>'),
    ...Object.keys(G.tl).map(k => `<span class="tool">${pic(k)}${pips(G.tl[k], TOOL[k].max)}</span>`),
    ...G.rel.map((k, i) => `<span class="relic${i ? '' : ' first'}">${pic(RELIC[k].ic)}</span>`),
].join('');
let hudAt = 0, dirty = true;     // dirty: 멈춰 있어도 한 번은 다시 그림
function hud() {
    const now = performance.now();
    if (now - hudAt < 90 && !dirty) return;     // 글자는 1초에 열 번이면 충분
    hudAt = now;
    flag(stage, 'low', G.mode === 'play' && !G.bot && G.hp / G.m.max < .3);
    flag(stage, 'dawning', G.mode === 'dawn');
    flag($('scene'), 'on', page === 'play' && !!G.scene && !G.bot);
    const S = page === 'play' && !G.bot && SKILL[G.skill];     // 재주 단추: 다시 쓸 수 있을 때까지 어둡게 돌아감
    flag($('skill-box'), 'on', !!S);
    flag($('pad'), 'on', TOUCH && page === 'play' && !G.bot && (hold === 'fix' || joy.on));
    if (S) {
        if (was.use !== G.skill) { was.use = G.skill; $('use-pic').src = icon(S.ic); $('use').setAttribute('aria-label', `재주: ${S.n}`); }
        const left = Math.max(0, G.scd);
        $('use').style.setProperty('--p', `${Math.round(left / S.cd * 360)}deg`);
        flag($('use'), 'wait', left > 0);
        text('use-left', left > 0 ? String(Math.ceil(left)) : '');
    }
    if (G.bot === 'show') return;
    wide('xp', G.xp / G.need);
    text('lv', `레벨 ${G.lv}`);
    text('until', G.endless ? '끝없는 밤' : '새벽까지');
    text('time', G.endless ? clock(Math.floor(beyond())) : clock(RUN - G.t));
    text('kills', `${num(G.kills)}마리`);
    text('gold', num(G.gold));
    const L = lords(), all = k => L.reduce((s, e) => s + Math.max(0, e[k]), 0), aim = L.length ? { n: L.length > 2 ? `${named(L[0])} 외 ${L.length - 1}` : L.length > 1 ? `${josa(named(L[0]), '과', '와')} ${named(L[1])}` : named(L[0]), left: '', part: all('hp') / all('mh'), c: '' } : goal();     // 보스의 체력(끝없는 밤에는 둘이 함께)이나 지금 사건
    flag($('boss'), 'on', !!aim);
    if (aim) {
        text('boss-name', aim.n);
        text('boss-left', aim.left);
        wide('boss-hp', aim.part);
        if (was.aim !== aim.c) { was.aim = aim.c; $('boss-hp').style.background = aim.c; }
    }
    const sig = G.w.map(w => w.k + w.l + w.e).join() + JSON.stringify(G.tl) + G.rel;
    if (was.slots !== sig) { was.slots = sig; $('slots').innerHTML = slots(); }
}
/* 보스가 깨어나거나 모습을 바꿀 때 크게 보여 줌. s: {small 작은 글, name, word, art 그림 이름들, flash 모습이 바뀌는 장면} */
const RAYS = `<svg viewBox="-100 -100 200 200" preserveAspectRatio="xMidYMid slice" aria-hidden="true">${Array.from({ length: 18 }, (_, i) => `<path d="M0 0${[0, .13].map(a => `L${(Math.cos(i / 18 * TAU + a) * 190).toFixed(1)} ${(Math.sin(i / 18 * TAU + a) * 190).toFixed(1)}`).join('')}z"/>`).join('')}</svg>`;
function scene(s) {
    const box = $('scene');
    dirty = true;
    if (!s) return;
    const who = s.art[0].replace(/2$/, ''), W = stage.clientWidth, H = stage.clientHeight, dpr = Math.min(3, window.devicePixelRatio || 1);
    box.className = box.className.replace(/ ?\b(flash|long)\b/g, '') + (s.flash ? ' flash' : '') + (s.name.length > 8 ? ' long' : '');
    box.style.setProperty('--tint', s.flash ? `rgba(${AURA[who]}, .8)` : `color-mix(in srgb, ${s.art[0] === who ? MOB[who].c : `rgb(${AURA[who]})`} 40%, #160c20)`);
    box.innerHTML = `${s.flash ? RAYS : ''}<div class="figs"></div><div class="said"><small>${s.small}</small><b>${s.name}</b><span>${s.word}</span></div>`;
    for (const k of s.art) {
        const { w, h } = ART[k], tall = Math.min(H * .54, W * (s.art.length > 1 ? .56 : s.flash ? .92 : .72) * h / w), v = poster(k, Math.min(4.6, tall * dpr / h));
        v.style.height = `${Math.round(tall)}px`;
        box.querySelector('.figs').append(v);
    }
}
let toastT = 0;
function toast(t) {
    $('toast').textContent = t;
    $('toast').classList.add('on');
    clearTimeout(toastT);
    toastT = setTimeout(() => $('toast').classList.remove('on'), 2300);
}

/* ───────── 덮는 화면 ───────── */
let page = '';           // home · pick · deep · shop · book · play · level · pause · ask · over
let front = '';          // 지금 그려 둔 처음 화면
let notice = '';         // 처음 화면에 보여 줄 말. 서버 답이 늦게 와서 처음 화면을 다시 그려도 남아 있고, 다른 화면으로 가거나 판을 시작하면 비움
function show(name, html, inRun = name === 'level' || name === 'pause') {
    page = name;
    if (name !== 'home') notice = '';
    ov.className = 'ov on ' + name;
    ov.innerHTML = html;
    ov.scrollTop = 0;
    if (name !== 'pick') view.lift = 0;
    app.classList.toggle('playing', inRun);
    app.classList.remove('fighting');
    joy.on = false;
    dirty = true;
    if (name !== 'level') awake(false);
}
/* 덮은 것을 걷고 판으로 */
function fight() {
    page = 'play';
    ov.className = 'ov';
    ov.innerHTML = '';
    app.classList.add('playing', 'fighting');
    dirty = true;
    awake(true);
}
/* 하는 동안 화면이 꺼지지 않게 (브라우저만. 앱은 노래 탭에서만 켜 둘 수 있음) */
let lock = null;
function awake(on) {
    if (!navigator.wakeLock || on === !!lock) return;
    if (on) lock = navigator.wakeLock.request('screen').catch(() => null);
    else { lock.then(l => l && l.release()).catch(() => {}); lock = null; }
}

/* 처음 화면에서는 판을 비워 둠 (뒤에는 고른 스테이지의 그림이 보임: seogo.css의 .home) */
const demo = () => reset('show', {}, chosen());
const grown = () => !!me && Object.values(me.power).some(Boolean);
const packed = () => me ? me.bag.kit : [];                        // 가방에 챙긴 준비물
const powered = () => (grown() || packed().length > 0) && store.get('power', true);     // 새 판에 키운 힘과 준비물을 쓸지
const OURS = window.GUEST ? '내 기록' : '가족 순위';           // 손님(game-share.js)에게는 자기 것만 있음
let board = 'score';     // 순위에서 보는 것: score 점수, over 끝없는 밤에 버틴 시간 (그 스테이지에서 누가 버틴 뒤에만)
function rank() {
    const at = chosen().stage, over = me ? me.week[at].over : [], long = board === 'over' && over.length > 0;
    const title = `<h3>이번 주 ${OURS}${over.length ? `<span class="ways" role="group" aria-label="순위에서 볼 것">${[['score', '점수'], ['over', '끝없는 밤']].map(([k, n]) => `<button type="button" data-board="${k}" aria-pressed="${(k === 'over') === long}">${n}</button>`).join('')}</span>` : `<small>${STAGES[at].n}, 일요일 밤까지</small>`}</h3>`;
    if (!ready) return `<section class="rank">${title}<p>불러오는 중이에요</p></section>`;
    if (!me) return `<section class="rank">${title}<p>지금은 서버에 닿지 않아요. 기록은 이 기기에 두었다가 연결되면 올릴게요.</p></section>`;
    const { last } = me.week[at], rows = long ? over : me.week[at].rows, mine = rows.findIndex(r => r.me);
    const row = (r, i) => `<li class="${r.me ? 'mine' : ''}"><i>${i + 1}</i><b>${esc(r.name)}</b><small>${long ? '' : r.deep ? `깊은 밤 ${r.deep}` : r.win ? '새벽까지' : clock(r.secs)}</small><span>${long ? clock(r.over) : num(r.score)}</span></li>`;
    const list = rows.slice(0, 3).map(row).join('') + (mine > 2 ? row(rows[mine], mine) : '');
    return `<section class="rank">${title}${rows.length ? `<ol>${list}</ol>` : `<p>아직 ${window.GUEST ? '' : '아무도 '}없어요. 첫 기록을 남겨 보세요.</p>`}${last && !window.GUEST && !long ? `<p>지난주 1등은 ${esc(last.name)}, ${num(last.score)}점</p>` : ''}</section>`;
}
/* 이긴 만큼 켜진 달 다섯 */
const moons = at => won(at) < 0 ? '' : `<span class="moons" aria-label="깊은 밤 ${won(at)}단계까지 이김">${DEEP.slice(1).map((_, i) => `<img src="${icon('deepMoon')}" alt="" class="${i < won(at) ? 'lit' : ''}">`).join('')}</span>`;
const nightName = n => n ? `깊은 밤 ${n}단계` : '보통 밤';
const LOCK = () => `<img class="lock" src="${icon('lock')}" alt="잠김">`;
function home() {
    if (!G || G.bot !== 'show' || page === 'pick') demo();
    run = null;
    if (me) { store.set('open', opens()); store.set('nights', me.deep); store.set('wear', me.bag.wear); }
    after = null;
    const d = held && held.data, now = chosen(), S = STAGES[now.stage], K = SKILL[now.skill], fresh = unseen().length;
    const choice = (g, im, name, more = '') => `<button type="button" class="choice" data-tab="${g}" ${me ? '' : 'disabled'}>${im}<span><small>${GROUP[g]}</small><b>${name}</b>${more}</span></button>`;
    const choices = !ready ? '' : `<div class="choices">${choice('stage', pic(S.ic), S.n, moons(now.stage))}${choice('hero', pic(now.coat || HERO[now.hero].art), HERO[now.hero].n)}${choice('skill', K ? pic(K.ic) : LOCK(), K ? K.n : '아직 없어요')}</div>${reach(now.stage) ? `<button type="button" class="nightline ${now.deep ? 'on' : ''}" data-do="deep">${pic('deepMoon')}<span><b>${nightName(now.deep)}</b><small>${now.deep ? `금화 ${now.deep * PAY}% 더, ${DEEP[now.deep].d}` : `깊은 밤 ${reach(now.stage)}단계까지 열렸어요`}</small></span><em>바꾸기</em></button>` : ''}`;
    const using = [grown() && '키운 힘', packed().length && '밤참 가방'].filter(Boolean).join('과 ');
    const html = `<div class="box">
        <div class="title">${window.GAME_BACK}<img class="logo" src="${artUrl('logo')}" width="1033" height="365" alt="서고의 밤"></div>
        <canvas class="cast" aria-hidden="true"></canvas>
        <div class="go">
            ${notice ? `<p class="word">${notice}</p>` : ''}
            ${!ready ? '<button type="button" class="btn main" disabled>불러오는 중</button>'
        : d ? `<button type="button" class="btn main" data-do="resume">이어서 하기<small>${d.stage && d.stage !== 'lib' && STAGES[d.stage] ? `${STAGES[d.stage].n}, ` : ''}레벨 ${num(d.lv)}, ${d.endless ? `끝없는 밤 ${clock(Math.floor(d.t - RUN))}` : `새벽까지 ${clock(RUN - d.t)}`}</small></button>${choices}<button type="button" class="btn" data-do="again">새로 시작</button>`
            : `${choices}<button type="button" class="btn main" data-do="begin">시작하기</button>`}
            ${using ? `<button type="button" class="switch" role="switch" aria-checked="${powered()}" data-do="power"><b>${d ? '새 판에 ' : ''}${using} 쓰기${packed().length ? `<span class="kit">${packed().map(k => pic(KIT[k].ic)).join('')}</span>` : ''}</b><small>${powered() ? `이 판은 ${OURS}에 안 올라가요` : `끄고 한 판은 ${OURS}에 올라가요`}</small><i></i></button>` : ''}
            ${TOUCH ? `<button type="button" class="holdline" data-do="hold">스틱 <b>${HOLD[hold][0]}</b><em>바꾸기</em></button>` : ''}
            ${!me || !me.plays ? `<p class="how">${each(TOUCH ? '스틱으로 움직이고,' : '방향키나 W A S D로, 또는 누른 채 끌어서 움직여요.', '공격은 저절로 나가요.')}</p>` : ''}
        </div>
        <div class="side">${rank()}<div class="pair three">
            <button type="button" class="btn" data-do="shop" ${me ? '' : 'disabled'}>금화 쓰기</button><button type="button" class="btn" data-do="pick" ${me ? '' : 'disabled'}>해금 ${fresh ? `<span class="count">새로 ${fresh}</span>` : me ? `<span class="count">${opens().length}/${Object.keys(LOCKS).length}</span>` : ''}</button><button type="button" class="btn" data-do="book">도감</button></div></div>
    </div>`;
    if (page === 'home' && front === html) return;     // 달라진 것이 없으면 그대로 둠 (누르던 단추가 바뀌지 않게)
    front = html;
    const end = now.stage === 'lib' ? '' : '-' + now.stage;
    stage.style.setProperty('--sg-hall', `url("${artUrl('hall' + end)}")`);
    stage.style.setProperty('--sg-hall-w', `url("${artUrl('hall' + end + '-w')}")`);
    show('home', html);
    castOn(ov.querySelector('.cast'), now.stage, now.hero, now.coat);
}

/* ───────── 깊은 밤 고르기 ───────── */
let night = 0;     // 보고 있는 단계
function deepPage(pickIt = chosen().deep) {
    const top = page === 'deep' ? ov.scrollTop : 0, at = chosen().stage, best = won(at);
    night = pickIt;
    show('deep', `<div class="box"><header class="head"><button type="button" data-do="home">‹ 처음으로</button><h2>깊은 밤</h2>${me ? coins(me.gold) : ''}</header>
        <p class="note">${STAGES[at].n}에서 이기면 다음 단계가 열려요. <br>앞 단계의 규칙은 그대로 남고 하나씩 더 붙어요.</p>
        <ul class="nights">${DEEP.map((n, i) => { const shut = i > reach(at); return `<li class="${shut ? 'shut' : ''}"><button type="button" data-deep="${i}" aria-pressed="${i === night}" ${shut ? 'disabled' : ''}><span class="moon ${i ? '' : 'plain'}">${pic('deepMoon')}<i>${i || ''}</i></span>
            <span class="say"><b>${i ? `${i}. ` : ''}${n.n}</b><small>${n.d}</small>${i ? `<small class="more2">금화 ${i * PAY}%, 점수 ${i * HONOR}% 더</small>` : ''}</span>${shut ? LOCK() : i === night ? '<em>고름</em>' : i <= best ? '<em class="beat">이김</em>' : '<em class="open">열림</em>'}</button></li>`; }).join('')}</ul>
        <div class="stay"><button type="button" class="btn main" data-do="takeNight">${night ? `${night}단계로 하기` : '보통 밤으로 하기'}</button></div></div>`);
    ov.scrollTop = top;
}

/* ───────── 고르기·해금: 위에는 고른 것이 도는 모습, 아래에는 목록 ───────── */
let peek = null, evolved = false, tab = 'stage', news = [];     // 보고 있는 것, 진화한 모습으로 볼지, 열어 둔 갈래, 새로 열려 표시할 것
const wield = k => { const { n } = WEAP[HERO[k].w]; return n + (/[펜종]$/.test(n) ? '으로' : '로'); };
/* 그것이 잘 보이게 저절로 도는 판 */
function parade() {
    const o = peek, now = { ...chosen(), deep: 0, ...(o.g === 'stage' || o.g === 'hero' || o.g === 'skill' ? { [o.g]: o.k } : {}) };
    now.coat = dressed(now.hero);
    reset('show', {}, now);
    G.t = o.g === 'stage' ? 230 : 66;
    G.next = 1.6;
    G.demo = { stage: 40, weapon: 64, hero: 40, skill: 70, item: 46 }[o.g];
    G.need = 1e12;
    G.w.length = 0;
    for (const [k, l] of { weapon: [[o.k, TOP]], skill: [['quill', 3], ['orbit', 2]] }[o.g] || [[HERO[now.hero].w, 4], ...(o.g === 'hero' ? [] : [['orbit', 4]])]) if (!weapon(k)) { arm(k); G.w[G.w.length - 1].l = l; }
    if (o.g === 'weapon') G.w[0].e = evolved;
    for (let i = G.demo * .7 | 0; i > 0; i--) { const a = rnd(TAU), r = rnd(110, 330); spawn(kind(200), G.x + Math.cos(a) * r, G.y + Math.sin(a) * r * 1.2).age = rnd(0, 6); }
    if (o.g === 'stage') { G.boss = spawn(STAGES[o.k].boss, G.x + 92, G.y - 46); G.boss.hp = G.boss.mh = 9e5; G.boss.tm = 1.6; }
    regrid();
    showT = giftT = 0;
}
let showT = 0, giftT = 0;     // 보여 주기 시작한 뒤 흐른 시간, 물건을 놓은 뒤 흐른 시간
function paradeStep(dt) {
    if ((showT += dt) > 90) { parade(); return; }
    if (peek.g === 'skill' && G.scd <= 0) { useSkill(); G.scd = { roll: 2.2, wind: 3.4, clock: 6, twin: 8.5 }[peek.k]; }
    if (peek.g === 'item' && !items.length && (giftT -= dt) < 0) { const a = rnd(TAU); gift(peek.k, G.x + Math.cos(a) * 95, G.y + Math.sin(a) * 80); giftT = 4.5; }
}
/* 주인공을 위쪽 빈 곳 가운데에 */
function lift() {
    const box = stage.getBoundingClientRect(), r = ov.querySelector('.peek').getBoundingClientRect();
    view.lift = (box.height - (r.top + r.bottom - 2 * box.top) - 34) / 2 * view.h / box.height;
}
function row(o, now = chosen()) {
    const got = isOpen(o.id), l = got || me.locks[o.id], amount = v => o.id === 'weapon.bell' || o.id === 'weapon.club' ? clock(v) : num(v);
    return `<li><button type="button" class="thing ${got ? '' : 'shut'} ${peek === o ? 'on' : ''}" data-see="${o.id}" aria-pressed="${peek === o}"><span class="face">${pic(o.ic)}${got ? '' : LOCK()}</span>
        <span class="say"><b>${o.n}${now[o.g] === o.k ? '<em>고름</em>' : news.includes(o.id) ? '<em>새로 열림</em>' : ''}</b>${got ? `<small>${o.d}</small>` : `<small>${o.by}</small><span class="meter"><i style="width:${l.have / l.need * 100}%"></i></span>`}</span>${got || l.need === 1 ? '' : `<span class="far">${amount(l.have)}<br>/ ${amount(l.need)}</span>`}</button></li>`;
}
function about(o) {
    if (o.g === 'stage') { const s = STAGES[o.k]; return o.k === 'lib' ? '책벌레 여왕, 촛대 도깨비, 먹물 사서가 깨어나요' : `새 적 ${s.foes.map(k => MOB[k].n).join(', ')} · 마지막 보스 ${MOB[s.boss].n}`; }
    if (o.g === 'hero') return `${wield(o.k)} 시작해요`;
    if (o.g === 'skill') return `${SKILL[o.k].cd}초마다 쓸 수 있어요`;
    if (o.g === 'weapon') return evolved ? WEAP[o.k].ed : `짝 도구 ${TOOL[WEAP[o.k].pair].n}: ${TOOL[WEAP[o.k].pair].d}`;
    return '적이 떨어뜨리거나 시간이 되면 나타나요';
}
function pickPage(word = '') {
    const old = page === 'pick' ? ov.querySelector('.list').scrollTop : 0, o = peek, got = isOpen(o.id), W = o.g === 'weapon' && WEAP[o.k], now = chosen(), all = Object.keys(LOCKS);
    const price = got || me.locks[o.id].gold, foot = !got ? `<button type="button" class="btn main" data-do="unlock" ${me.gold < price ? 'disabled' : ''}>${me.gold < price ? `금화 ${num(price)}닢이면 바로 열려요` : `바로 열기${coins(price)}`}</button>`
        : !(o.g in now) ? `<p>${W ? '레벨업 때 나와요' : '판에서 나와요'}</p>`
            : now[o.g] === o.k ? '<button type="button" class="btn main" data-do="home">이대로 하기</button>' : `<button type="button" class="btn main" data-do="take">${{ stage: '여기서 하기', hero: '이 캐릭터로 하기', skill: '이 재주 쓰기' }[o.g]}</button>`;
    show('pick', `<div class="peek"><div class="line"><button type="button" class="chip" data-do="home">‹ 처음으로</button><span class="chip">${coins(me.gold)}</span></div>
            <div class="about"><h2>${W && evolved ? W.en : o.n}</h2>${W && evolved ? '' : `<p>${o.d}</p>`}<p class="more1">${word || about(o)}</p></div>
            ${W ? `<div class="duo" role="group" aria-label="보여 줄 모습"><button type="button" data-evo="0" aria-pressed="${!evolved}">5레벨</button><button type="button" data-evo="1" aria-pressed="${evolved}">진화</button></div>` : ''}</div>
        <div class="sheet"><div class="tabs" role="tablist">${Object.entries(GROUP).map(([g, n]) => { const list = all.filter(id => id.startsWith(g + '.')); return `<button type="button" role="tab" aria-selected="${tab === g}" data-tab="${g}">${n}<small>${list.filter(isOpen).length}/${list.length}</small></button>`; }).join('')}</div>
            <ul class="list">${THINGS.filter(x => x.g === tab).map(x => row(x, now)).join('')}</ul>
            <div class="foot">${foot}</div></div>`);
    ov.querySelector('.list').scrollTop = old;
    lift();
}
function see(o) {
    if (page !== 'pick') { news = unseen(); store.set('seen', opens()); }
    peek = o;
    tab = o.g;
    evolved = false;
    parade();
    pickPage();
    ov.querySelector('.thing.on').scrollIntoView({ block: 'nearest' });
}
/* 갈래를 열면 지금 고른 것부터, 고르는 것이 아니면 아직 잠긴 것부터 */
function openTab(g) {
    if (!me) { home(); return; }
    const list = THINGS.filter(o => o.g === g), now = chosen();
    see(list.find(o => o.k === now[g]) || list.find(o => !isOpen(o.id)) || list[0]);
}
let opening = false;
async function unlock() {
    if (opening) return;
    opening = true;
    const o = peek;
    let word = '';
    try { me = await call({ action: 'unlock', key: o.id }); sound('evolve'); } catch (e) { word = e.status ? esc(e.message) : '서버에 닿지 않아요. 잠시 뒤에 다시 눌러 주세요.'; }
    opening = false;
    if (page !== 'pick') return;
    if (!word) store.set('seen', opens());
    pickPage(word);
    if (!word && peek === o) ov.querySelector('.thing.on').classList.add('pop');
}

/* ───────── 판 시작·이어 하기 ───────── */
function enter() {
    audio();
    notice = '';
    fresh();
    was.slots = '';
    climb.lv = -1;
    MUSIC.begin();
    keptAt = G.t;
    moved = 0;
    fight();
}
function begin() {
    run = { id: Date.now().toString(36) + Math.random().toString(36).slice(2, 10), seq: 0, data: null };
    held = null;
    const kit = powered() ? packed() : [];
    reset(false, powered() ? me.power : {}, { ...chosen(), open: opens().filter(id => /^(weapon|item)\./.test(id)).map(id => id.split('.')[1]) });
    stock(kit);
    if (kit.length) me = { ...me, bag: { ...me.bag, kit: [] } };     // 준비물은 이 판이 가져감 (서버는 첫 저장을 받고 뺌)
    enter();
    keep(true);
    $('hint').innerHTML = each(...[TOUCH ? (hold === 'fix' ? '왼쪽 아래 스틱을 움직여 보세요' : '아무 데나 누른 채 끌어 보세요') : '방향키나 W A S D로, 또는 누른 채 끌어서 움직여요', G.skill && (TOUCH ? '재주는 오른쪽 아래 단추예요' : '재주는 스페이스 키예요')].filter(Boolean).map(s => s + (G.skill ? '.' : '')));
    $('hint').classList.add('on');
}
function resume() {
    if (!held || !unpack(held.data)) { held = null; notice = '하던 판을 열 수 없어요. 새로 시작해 주세요'; home(); return; }
    run = held;
    held = null;
    G.coat = dressed(G.hero);
    enter();
    if (run.data.cards) { G.mode = 'level'; openLevel(run.data.cards); }     // 고르던 카드는 그대로
    else if (G.offer) { G.mode = 'level'; openRelic(); }
    keep(true);     // 다른 기기에서 더 했거나 끝낸 판이면 바로 알게
}
/* 저장해 두고 처음 화면으로 */
function later() {
    if (G.mode === 'level') keep(true);
    held = run;
    home();
}

/* ───────── 레벨업: 셋 중 하나 ───────── */
let cards = [], openAt = 0, fromChest = false;
let deck = '';     // 고르는 것: card 레벨업과 상자 · relic 유물 · shop 상인의 물건
const has = k => !!G.tl[k];
function cardOf(o, i) {
    let im, name, tag = '', txt, hint = '';
    if (o.t === 'tea') [im, name, txt] = ['tea', '따뜻한 차', '체력을 40 회복해요'];
    else if (o.t === 'm') [im, name, txt] = [MORE[o.k].ic, MORE[o.k].n, MORE[o.k].d];
    else if (o.t === 't') {
        const T = TOOL[o.k], l = G.tl[o.k] || 0, p = partner(o.k), w = weapon(p);
        [im, name, tag, txt] = [o.k, T.n, l ? `레벨 ${l + 1}` : '새 도구', T.d];
        if (w && !w.e) hint = `${pic(WEAP[p].ic)}<span>${WEAP[p].n}의 짝이에요</span>`;
    } else {
        const W = WEAP[o.k], w = weapon(o.k), l = w ? w.l : 0, mate = TOOL[W.pair].n;
        if (o.t === 'e') {
            [im, name, tag, txt] = [W.ei, W.en, '진화', W.ed];
            hint = `${pic(W.ic)}${pic(W.pair)}<span>${josa(W.n, '과', '와')} ${josa(mate, '이', '가')} 만났어요</span>`;
        } else {
            [im, name, tag, txt] = [W.ic, W.n, l ? `레벨 ${l + 1}` : '새 무기', W.d[l]];
            hint = `${pic(W.pair)}<span>${has(W.pair) ? `${mate} 있음 · 5레벨 뒤 진화` : `짝 도구: ${mate}`}</span>`;
        }
    }
    return `<button type="button" class="card ${o.t === 'e' ? 'evo' : ''}" data-card="${i}"><span class="pic">${pic(im)}</span>
        <span class="tx"><span class="nm"><b>${name}</b>${tag ? `<em>${tag}</em>` : ''}</span><span>${txt}</span>${hint ? `<small>${hint}</small>` : ''}</span></button>`;
}
const canRoll = () => G.roll > 0 && !owns('sand');
/* 유물: 보스를 잠재운 뒤 셋 중 하나 (고를 셋은 G.offer) */
function openRelic() {
    deck = 'relic';
    openAt = performance.now();
    sound('evolve');
    show('level', `<div class="box"><h2>${G.down ? `${MOB[G.down > 1 ? 'candle' : 'queen'].n}의 유물` : '낡은 유물 상자'}</h2><p class="sub">${each('하나를 고르면', '이 판이 끝날 때까지 가요')}</p>
        <div class="cards">${G.offer.map((k, i) => `<button type="button" class="card evo" data-card="${i}"><span class="pic">${pic(RELIC[k].ic)}</span>
            <span class="tx"><span class="nm"><b>${RELIC[k].n}</b><em>${RELIC[k].way}</em></span><span>${RELIC[k].d}</span><span class="bad">${RELIC[k].bad}</span></span></button>`).join('')}</div>
        <div class="have"><div class="slots">${slots()}</div></div></div>`);
    keep();
}
/* 떠돌이 상인: 셋 중 하나를 사거나 그냥 보냄 */
let seller = '';
function openShop() {
    deck = 'shop';
    openAt = performance.now();
    sound('coin');
    seller = seller || portrait('merchant', 132);
    show('level', `<div class="box"><div class="seller"><img src="${seller}" alt=""><div><h2>떠돌이 상인</h2><p>하나만 팔고 떠나요</p><p class="gold">${pic('coin')}이 판에서 모은 금화 ${num(Math.floor(G.gold))}닢</p></div></div>
        <div class="cards">${Object.values(GOODS).map((o, i) => `<button type="button" class="card" data-card="${i}" ${G.gold < o.cost ? 'disabled' : ''}><span class="pic">${pic(o.ic)}</span>
            <span class="tx"><span class="nm"><b>${o.n}</b></span><span>${o.d()}</span><small class="cost">${pic('coin')}<b>${o.cost}닢</b>${G.gold < o.cost ? '모자라요' : ''}</small></span></button>`).join('')}</div>
        <button type="button" class="btn" data-do="pass">안 살래요</button></div>`);
    keep();
}
/* 고른 뒤 판으로 */
function back2run(tune) {
    G.mode = 'play';
    fight();
    sound(tune);
}
/* list: 이어서 할 때 고르던 카드. again: 다시 뽑기 */
function openLevel(list = null, again = false) {
    if (!again) {
        fromChest = G.chests > 0 && !list;
        if (fromChest) G.chests--;
        sound('level');
    }
    cards = list || choices();
    deck = 'card';
    openAt = performance.now();
    show('level', `<div class="box"><h2>${fromChest ? '상자를 열었어요' : '레벨이 올랐어요'}</h2><p class="sub">하나를 고르세요${TOUCH ? '' : ' (1·2·3)'}</p>
        <div class="cards">${cards.map(cardOf).join('')}</div>
        <button type="button" class="btn" data-do="roll" ${canRoll() ? '' : 'disabled'}>다시 뽑기 · ${owns('sand') ? '모래시계가 깨져 못 써요' : G.roll ? `${G.roll}번 남음` : '다 썼어요'}</button>
        <div class="have"><div class="slots">${slots()}</div></div></div>`);
    keep();
}
function choose(i) {
    if (G.mode !== 'level' || performance.now() - openAt < (deck === 'card' ? 280 : 450)) return;     // 움직이던 손가락에 잘못 눌리지 않게
    if (deck === 'relic') {
        const k = G.offer[i];
        if (!k) return;
        wear(k);
        back2run('evolve');
        toast(`${RELIC[k].n}: ${RELIC[k].way}`);
        return;
    }
    if (deck === 'shop') {
        const k = Object.keys(GOODS)[i];
        if (!k || !sell(k)) return;
        back2run('pick');
        toast(`${josa(GOODS[k].n, '을', '를')} 샀어요`);
        return;
    }
    const o = cards[i];
    if (!o) return;
    take(o);
    cards = [];
    G.mode = 'play';
    fight();
    if (o.t === 'e') { sound('evolve'); toast(`${WEAP[o.k].en} 완성`); G.shake = 8; } else sound('pick');
}

/* ───────── 멈춤 ───────── */
/* 무기 + 짝 도구 → 진화. live면 이 판에서 가진 것을 밝게 */
function combo(k, live) {
    const W = WEAP[k], w = live && weapon(k), on = v => !live || v ? 'own' : '', shut = !live && W.shut && !isOpen(`weapon.${k}`);
    return `<li class="${w && w.e ? 'done' : ''}"><span class="${on(w)}">${pic(W.ic)}<b>${W.n}</b>${w ? `<small>${w.e ? '진화함' : `레벨 ${w.l}`}</small>` : shut ? '<small>잠김</small>' : ''}</span><i>+</i>
        <span class="${on(live && has(W.pair))}">${pic(W.pair)}<b>${TOOL[W.pair].n}</b></span><i>→</i><span class="${on(w && w.e)}">${pic(W.ei)}<b>${W.en}</b></span></li>`;
}
function pause() {
    if (G.mode !== 'play' || G.bot) return;
    G.mode = 'pause';
    keep(true);
    paused();
}
const holdPic = k => `<svg viewBox="0 0 34 46" aria-hidden="true"><rect x="2" y="2" width="30" height="42" rx="5"/>${k === 'fix' ? '<circle cx="11" cy="34" r="6.5"/><circle class="k" cx="11" cy="34" r="2.8"/>' : '<circle cx="21" cy="19" r="6.5" stroke-dasharray="2.6 2.4"/><circle class="k" cx="21" cy="19" r="2.8"/>'}</svg>`;
function paused() {
    const mine = G.w.map(w => w.k), rest = WK.filter(k => !mine.includes(k) && offered(k));
    show('pause', `<div class="box"><h2>잠시 멈춤</h2><p class="sub">무기를 5레벨까지 올리고 짝 도구를 가지면 진화해요</p>
        ${G.rel.length ? `<ul class="rel">${G.rel.map(k => `<li>${pic(RELIC[k].ic)}<span><b>${RELIC[k].n}</b><small>${RELIC[k].d}</small><small class="bad">${RELIC[k].bad}</small></span></li>`).join('')}</ul>` : ''}
        <ul class="combo">${mine.map(k => combo(k, true)).join('')}</ul>
        <div class="two"><details class="more"><summary>다른 조합 보기</summary><ul class="combo">${rest.map(k => combo(k, true)).join('')}</ul></details>
        ${TOUCH ? `<section class="hold"><h3 id="hold-name">스틱</h3><div role="group" aria-labelledby="hold-name">${Object.keys(HOLD).map(k => `<button type="button" data-hold="${k}" aria-pressed="${hold === k}">${holdPic(k)}<span>${HOLD[k][1]}</span></button>`).join('')}</div></section>` : ''}</div>
        <div class="acts"><button type="button" class="btn main" data-do="go">계속하기</button>
        <div class="pair"><button type="button" class="btn" data-do="later">저장하고 나가기</button><button type="button" class="btn" data-do="stop">여기서 끝내기</button></div></div></div>`);
}
function go() {
    if (G.mode !== 'pause') return;
    G.mode = 'play';
    G.inv = Math.max(G.inv, .6);
    fight();
}
/* 되묻기. yes를 누르면 act, 취소는 back */
let answer = null;
function ask(title, body, yes, act, back) {
    answer = { act, back };
    show('ask', `<div class="box"><h2>${title}</h2><p class="sub">${body}</p><button type="button" class="btn main" data-do="yes">${yes}</button><div class="pair"><button type="button" class="btn" data-do="no">취소</button></div></div>`,
        app.classList.contains('playing'));
}

/* ───────── 결과 ───────── */
/* 피해를 준 것의 [그림, 이름]: 무기나 유물 */
const dealt = k => RELIC[k] ? [RELIC[k].ic, RELIC[k].n] : weapon(k) && weapon(k).e ? [WEAP[k].ei, WEAP[k].en] : [WEAP[k].ic, WEAP[k].n];
/* 순위에 대한 한 줄 */
function standing(out) {
    const at = STAGES[G.stage].n, rows = out.week[G.stage].rows, i = rows.findIndex(r => r.me), mine = rows[i], up = rows[i - 1];
    if (!mine) return '';
    if (window.GUEST) return mine.score > out.score ? `이번 주 내 최고는 ${num(mine.score)}점이에요` : `${at}에서 이번 주 내 최고 기록이에요`;
    if (mine.score > out.score) return each(`${at}에서 이번 주 가족 <b>${i + 1}위</b>예요.`, `이번 주 내 최고는 ${num(mine.score)}점이에요`);
    return up ? each(`${at}에서 이번 주 가족 <b>${i + 1}위</b>예요.`, `${esc(up.name)}까지 ${num(up.score - mine.score + 1)}점 남았어요`) : `${at}에서 이번 주 가족 <b>1위</b>예요`;
}
/* 이 판으로 새로 열린 것과, 다음에 열릴 것 둘 */
let movedAt = -1e9;     // 위쪽에 '새로 열렸어요'가 끼어들어 단추가 밀린 때
function newly(before, nights, star) {
    const fresh = THINGS.filter(o => o.by && isOpen(o.id) && !before.includes(o.id)), now = won(G.stage);
    const gifts = fresh.map(o => ({ see: o.id, ic: o.ic, g: GROUP[o.g], n: o.n, by: o.by }));
    if (now > (nights[G.stage] ?? -1) && now < DEEP.length - 1) gifts.push({ ic: 'deepMoon', g: `${STAGES[G.stage].n}의 깊은 밤 ${now + 1}단계`, n: DEEP[now + 1].n, by: DEEP[now + 1].d });
    if (!star && me.bag.coats.star.have) gifts.push({ ic: COATS.star.art, g: '옷', n: COATS.star.n, by: '깊은 밤 5단계에서 새벽을 맞았어요' });
    if (gifts.length) {
        const box = document.createElement('section');
        box.className = 'fresh';
        box.innerHTML = `<h3>새로 열렸어요</h3>${gifts.map(o => { const tag = o.see && !after ? 'button' : 'div'; return `<${tag} ${tag === 'button' ? `type="button" data-see="${o.see}"` : ''} class="gift"><span class="ray"></span>${pic(o.ic)}<span><small>${o.g}</small><b>${o.n}</b><span>${o.by}</span></span></${tag}>`; }).join('')}`;     // 이긴 판의 결과에서는 누르지 못하게 (다른 화면으로 가면 끝없는 밤을 못 이어 가므로. 처음 화면의 해금에 '새로'로 남음)
        ov.querySelector('.sum').before(box);
        ov.scrollTop = 0;
        movedAt = performance.now();
        if (!after) store.set('seen', [...store.get('seen', []), ...fresh.map(o => o.id)]);
        sound('evolve');
    }
    const far = o => me.locks[o.id].have / me.locks[o.id].need, soon = THINGS.filter(o => o.by && !isOpen(o.id) && far(o) > 0).sort((a, b) => far(b) - far(a)).slice(0, 2);
    if (soon.length) $('soon').innerHTML = `<h3>곧 열려요</h3><ul class="list">${soon.map(o => row(o)).join('')}</ul>`;
}
/* 이긴 판을 끝없는 밤으로 이어 감. 새 판이 아니라 같은 판이라 판 번호도 그대로 */
let after = null;     // 이어 갈 수 있는 이긴 판 {id, seq} (결과 화면을 보는 동안만)
function goOn() {
    if (!after || G.mode !== 'over') return;
    run = { ...after, data: null };
    after = null;
    onward();
    enter();
    keep(true);
}
const hurts = list => `<ul class="dmg">${list.map(([k, v]) => `<li>${pic(dealt(k)[0])}<span>${dealt(k)[1]}</span><i><u style="width:${Math.max(2, v / list[0][1] * 100)}%"></u></i><b>${num(v)}</b></li>`).join('')}</ul>`;
const strongest = () => Object.entries(G.dmg).sort((a, b) => b[1] - a[1]).slice(0, 5);
const total = rows => `<dl class="sum">${rows.map(([n, v]) => `<div><dt>${n}</dt><dd>${v}</dd></div>`).join('')}</dl>`;
const MORE_RUN = `<button type="button" class="btn main" data-do="begin">한 판 더</button><div class="pair"><button type="button" class="btn" data-do="shop" id="to-shop">금화 쓰기</button><button type="button" class="btn" data-do="home">처음 화면</button></div>`;
/* 끝없는 밤이 끝남 */
async function farewell(quit) {
    const { id } = run, res = overtime(), ranked = fair();
    run = null;
    store.set('run', null);
    queue(id, res, true);
    sound('lose');
    show('over', `<div class="box twin"><div><h2>끝없는 밤 ${clock(res.secs)}</h2><p class="sub">${quit ? '여기서 마쳤어요' : each(`${G.by}에게 당했어요.`, '새벽을 넘겨서도 잘 버텼어요')}</p>
        ${total([['더 버틴 시간', clock(res.secs)], ['처치', num(G.kills)], ['레벨', G.lv], ['잠재운 보스', G.down]])}
        <div class="gain" id="gain"><span class="gold">${pic('coin')}금화 ${num(res.gold)}닢</span><span>기록을 올리는 중이에요</span></div></div>
        <div>${hurts(strongest())}${MORE_RUN}</div></div>`);
    const box = $('gain');
    let out = null;
    try { out = await flush(); } catch (e) { /* 줄에 남아 있어 다음에 다시 보냄 */ }
    if (!box.isConnected) return;
    $('to-shop').disabled = !me;
    if (!out) { box.lastElementChild.innerHTML = each('서버에 닿지 않아요.', '기록은 연결되면 올릴게요'); return; }
    const rows = out.week[G.stage].over, i = rows.findIndex(r => r.me), at = STAGES[G.stage].n;
    box.innerHTML = `<span class="gold">${pic('coin')}금화 ${num(out.again ? res.gold : out.earned)}닢을 더 받아 모두 ${num(out.gold)}닢</span>${out.record ? '<span><b>내 가장 긴 밤</b>을 새로 세웠어요</span>' : ''}
        <span>${!ranked ? `키운 힘이나 준비물을 쓴 판이라 ${window.GUEST ? '내 기록' : '순위'}에는 안 올라가요` : i < 0 ? '' : window.GUEST ? `이번 주 ${at}에서 가장 오래 버틴 시간은 ${clock(rows[i].over)}이에요` : `${at}의 끝없는 밤에서 이번 주 가족 <b>${i + 1}위</b>예요`}</span>`;
}
async function finish(win, quit = false) {
    if (G.bench || !run) return;
    if (G.endless) { farewell(quit); return; }
    const { id } = run, before = opens(), nights = { ...(me && me.deep) }, star = !!me && me.bag.coats.star.have, known = !!me, res = result(win), points = score(win);
    after = win ? { id, seq: run.seq } : null;
    run = null;
    store.set('run', null);
    queue(id, res);
    sound(win ? 'win' : 'lose');
    const left = clock(RUN - G.t);
    const why = win ? (G.down === BOSSES ? '보스 셋을 모두 잠재우고 새벽을 맞았어요' : each('무사히 버텼어요.', '다음에는 보스도 모두 잠재워 보세요'))
        : quit ? `새벽까지 ${left} 남기고 마쳤어요` : each(`${G.by}에게 당했어요.`, `새벽까지 ${left} 남았어요`);
    show('over', `<div class="box twin"><div><h2>${win ? '새벽이 왔어요' : quit ? '여기서 마쳤어요' : '쓰러졌어요'}</h2><p class="sub">${why}</p>
        ${total([['버틴 시간', clock(res.secs)], ['처치', num(G.kills)], ['레벨', G.lv], ['점수', num(points)]])}
        <div class="gain" id="gain"><span class="gold">${pic('coin')}금화 ${num(res.gold)}닢</span><span>기록을 올리는 중이에요</span></div></div>
        <div>${win ? `<div class="longer">${pic('endless')}<div><b>끝없는 밤</b><p>지금 무기 그대로 더 버텨요. 쓰러져도 받은 것은 그대로예요.</p></div></div>
            <button type="button" class="btn main" data-do="goOn">계속 버티기</button><div class="pair"><button type="button" class="btn" data-do="home">여기서 돌아가기</button></div>${hurts(strongest())}` : hurts(strongest()) + MORE_RUN}<section class="soon" id="soon"></section></div></div>`);
    const box = $('gain');
    let out = null;
    try { out = await flush(); } catch (e) { /* 줄에 남아 있어 다음에 다시 보냄 */ }
    if (!box.isConnected) return;     // 그사이 다른 화면으로 넘어감
    if (!win) $('to-shop').disabled = !me;
    if (!out) { box.lastElementChild.innerHTML = each('서버에 닿지 않아요.', '기록은 연결되면 올릴게요'); return; }
    box.innerHTML = `<span class="gold">${pic('coin')}금화 ${num(out.again ? res.gold : out.earned)}닢을 받아 모두 ${num(out.gold)}닢</span>${out.record ? '<span><b>내 최고 점수</b>를 새로 세웠어요</span>' : ''}
        <span>${res.ranked ? standing(out) : `${G.kit.length ? '준비물' : '키운 힘'}을 쓴 판이라 ${window.GUEST ? '내 기록' : '순위'}에는 안 올라가요`}</span>`;
    if (known) newly(before, nights, star);
}

/* ───────── 금화 쓰기: 힘 키우기 · 밤참 가방 · 옷장 ───────── */
const COUNTER = { power: '힘 키우기', bag: '밤참 가방', coat: '옷장' };
let counter = 'power';
const looks = {};     // 옷장에 보이는 모습 (한 번만 구움)
const look = k => looks[k] = looks[k] || portrait(k, 128);
/* 밤참 가방: 다음 한 판에만 쓰는 준비물 */
function bagRows() {
    const { kit, prices } = me.bag;
    return `<ul class="powers kits">${Object.entries(KIT).map(([k, o]) => `<li class="${kit.includes(k) ? 'got' : ''}">${pic(o.ic)}<div><b>${o.n}</b><small>${o.d}</small></div>${kit.includes(k) ? '<em>챙겼어요</em>'
        : `<button type="button" data-stow="${k}" aria-label="${o.n} 챙기기, 금화 ${prices[k]}닢" ${me.gold < prices[k] || kit.length >= KITS ? 'disabled' : ''}>${pic('coin')}${num(prices[k])}</button>`}</li>`).join('')}</ul>`;
}
/* 옷장: 캐릭터마다 처음 옷과 갈아입을 옷 */
function coatRows() {
    const { coats, wear } = me.bag;
    const card = (k, art, n, on, foot) => `<div class="coat ${on ? 'on' : ''}"><img src="${look(art)}" alt=""><b>${n}</b>${on ? '<em>입고 있어요</em>' : foot}</div>`, put = k => `<button type="button" data-wear="${k}">입기</button>`;
    return Object.entries(HERO).map(([h, H]) => {
        const shut = !isOpen(`hero.${h}`), mine = Object.entries(COATS).filter(([, c]) => c.h === h);
        return `<h3>${H.n}${shut ? '<small>아직 잠긴 캐릭터예요</small>' : ''}</h3><div class="coats ${shut ? 'shut' : ''}">${card(h, H.art, h === 'lib' ? '빨간 외투' : '처음 옷', !wear[h] && !shut, shut ? '' : put(h))}${mine.map(([k, c]) => {
            const { gold, have } = coats[k];
            return card(k, c.art, c.n, wear[h] === k, shut ? '' : have ? put(k) : gold === null ? '<span class="need">깊은 밤 5단계를 이기면</span>' : `<button type="button" class="buy" data-wear="${k}" aria-label="${c.n} 사서 입기, 금화 ${gold}닢" ${me.gold < gold ? 'disabled' : ''}>${pic('coin')}${num(gold)}</button>`);
        }).join('')}</div>`;
    }).join('');
}
function shop(top = 0, focus = '', word = '') {
    if (!me) { home(); return; }
    const row = ([k, p]) => {
        const prices = me.shop[k], l = me.power[k] || 0, cost = prices[l];
        return `<li>${pic(p.ic)}<div><b>${p.n}</b><small>${p.d}</small>${pips(l, prices.length)}</div>${cost === undefined ? '<button type="button" disabled>다 키움</button>'
            : `<button type="button" data-buy="${k}" aria-label="${p.n} 키우기, 금화 ${cost}닢" ${me.gold < cost ? 'disabled' : ''}>${pic('coin')}${num(cost)}</button>`}</li>`;
    };
    show('shop', `<div class="box"><header class="head"><button type="button" data-do="home">‹ 처음으로</button><h2>금화 쓰기</h2>${coins(me.gold)}</header>
        <div class="counter" role="tablist">${Object.entries(COUNTER).map(([k, n]) => `<button type="button" role="tab" data-counter="${k}" aria-selected="${counter === k}">${n}</button>`).join('')}</div>
        <p class="note">${word || {
        power: '한 단계 키울 때마다 적힌 만큼 늘어요. 키운 힘은 처음 화면에서 켜고 끌 수 있고, ' + (window.GUEST ? '이번 주 내 기록에는 키운 힘 없이 한 판만 올라가요.' : '가족 순위는 키운 힘 없이 한 판으로 겨뤄요.'),
        bag: `다음 한 판에만 쓰는 준비물이에요. 둘까지 챙겨요. <br>챙긴 판은 ${OURS}에 안 올라가요.`,
        coat: '모습만 바뀌고 세지지는 않아요. <br>한 번 사면 계속 입을 수 있어요.',
    }[counter]}</p>
        ${counter === 'bag' ? bagRows() : counter === 'coat' ? coatRows() : `<ul class="powers">${Object.entries(POWER).map(row).join('')}</ul>`}</div>`);
    ov.scrollTop = top;
    if (focus) ov.querySelector(focus)?.focus({ preventScroll: true });
}
let buying = false;
/* what: buy 힘 키우기, stow 가방에 챙기기, wear 옷 사거나 입기 */
async function buy(what, k) {
    if (buying) return;
    buying = true;
    let word = '';
    try {
        me = await call({ action: what, key: k, ...(what === 'buy' ? { level: me.power[k] || 0 } : {}) });
        if (what !== 'wear') store.set('power', true);     // 키우거나 챙겼으면 바로 쓰게 켜 둠
        sound('pick');
    } catch (e) { word = e.status ? esc(e.message) : '서버에 닿지 않아요. 잠시 뒤에 다시 눌러 주세요.'; }
    buying = false;
    if (page === 'shop') shop(ov.scrollTop, `[data-${what}="${k}"]`, word);
}

/* ───────── 도감 ───────── */
const FOES = {
    worm: '느리지만 끝없이 몰려와요', bat: '무리 지어 화면을 가로질러요', ink: '쓰러지면 둘로 갈라져요', mimic: '웅크렸다가 껑충 뛰어 물어요', crane: '붉은 선을 보인 뒤 그쪽으로 돌진해요',
    scribe: '멀찍이 서서 먹물을 쏴요', ember: '다가와 부풀다가 터져요. 그 전에 쓰러뜨리세요', ghost: '밀려나지 않고, 오래 둘수록 빨라져요', golem: '아주 단단해요. 쓰러뜨리면 상자가 나와요',
    snow: '안마당에 나와요. 굴러올수록 커지고 빨라져요', icicle: '안마당에 나와요. 껑충 뛰어오고, 깨지면 조각이 튀어요', gear: '인쇄소에 나와요. 붉은 선을 보인 뒤 멀리 굴러가요', soldier: '인쇄소에 나와요. 줄지어 곧게 지나가요',
    comet: '천문대에 나와요. 크게 휘며 달려들어요', shade: '천문대에 나와요. 내가 움직이는 쪽과 거꾸로 움직여요',
    queen: '3분에 깨어나요. 새끼를 부르고 돌진해요', candle: '6분에 깨어나요. 발밑에 불기둥을 피워요', boss: '큰 서고의 마지막 보스예요. 먹물을 뿌리며 사라졌다 나타나요',
    snowman: '안마당의 마지막 보스예요. 눈덩이를 던지고 눈보라를 불러요', presser: '인쇄소의 마지막 보스예요. 땅을 줄지어 내려찍고 활자를 뿌려요', fox: '천문대의 마지막 보스예요. 여우불을 소용돌이로 뿌리고 별똥별을 떨어뜨려요',
};
function book() {
    const thing = (im, n, d) => `<li>${pic(im)}<div><b>${n}</b><span>${d}</span></div></li>`;
    show('book', `<div class="box"><header class="head"><button type="button" data-do="home">‹ 처음으로</button><h2>도감</h2></header>
        <h3>무기와 진화</h3><p class="note">무기 다섯, 도구 다섯까지 들 수 있어요. 무기를 5레벨까지 올리고 짝 도구를 가지면 다음 레벨업이나 상자에서 진화해요.</p>
        <ul class="combo">${WK.map(k => combo(k)).join('')}</ul>
        <h3>도구</h3><ul class="things">${Object.entries(TOOL).map(([k, t]) => thing(k, t.n, t.d)).join('')}</ul>
        <h3>판 안의 사건</h3><p class="note">여섯 가지 가운데 넷이 판마다 다른 차례로 나와요. 하고 싶을 때만 하면 돼요.</p><ul class="things">${Object.values(QUEST).map(q => thing(q.ic, q.n, q.d)).join('')}</ul>
        <h3>보스가 주는 유물</h3><p class="note">3분과 6분의 보스를 잠재우면 셋 가운데 하나를 골라요. 그 판이 끝날 때까지 가요.</p><ul class="things">${Object.values(RELIC).map(r => thing(r.ic, r.n, `${r.d}. <span class="bad">${r.bad}</span>`)).join('')}</ul>
        <h3>깊은 밤</h3><p class="note">새벽을 맞은 스테이지는 한 단계씩 더 어렵게 할 수 있어요. 규칙은 쌓이고, 한 단계마다 금화를 ${PAY}%, 점수를 ${HONOR}% 더 받아요. 이긴 판은 끝없는 밤으로 이어서 더 버틸 수도 있어요.</p><ul class="things">${DEEP.slice(1).map((n, i) => thing('deepMoon', `${i + 1}단계 ${n.n}`, n.d)).join('')}</ul>
        <h3>보스의 둘째 모습</h3><p class="note">마지막 보스는 체력이 절반이 되면 모습이 바뀌고 새 공격을 해요. 앞의 두 보스는 깊은 밤 2단계부터 바뀌어요.</p><ul class="things">${Object.entries(SECOND).map(([k, s]) => thing(s.art, s.n, `${MOB[k].n}의 둘째 모습이에요. ${s.tip}`)).join('')}</ul>
        <h3>나오는 적</h3><ul class="things">${Object.entries(FOES).map(([k, d]) => thing(k, MOB[k].n, d)).join('')}</ul>
        <button type="button" class="btn" data-do="bench">이 기기에서 부드러운지 재기 (10초)</button></div>`);
}

/* ───────── 속도 재기: 적 300마리와 무기 넷을 한꺼번에 그림 ───────── */
let laps = [];
function bench() {
    reset(true);
    G.bench = true;
    G.w.length = 0;
    for (const k of ['orbit', 'lamp', 'type', 'quill']) { arm(k); G.w[G.w.length - 1].l = TOP; }
    laps = [];
    enter();
    toast('적 300마리로 재는 중이에요');
}
function benchEnd() {
    G.mode = 'over';
    const fps = list => Math.round(1000 * list.length / list.reduce((a, b) => a + b, 0));
    const avg = fps(laps), low = fps(laps.sort((a, b) => b - a).slice(0, Math.ceil(laps.length / 20))), ok = avg >= 50 && low >= 25;     // low: 가장 느린 20분의 1의 평균
    show('over', `<div class="box"><h2>${ok ? '부드럽게 돌아요' : '조금 끊겨요'}</h2><p class="sub">${ok ? '이 기기에서는 적이 가장 많을 때도 괜찮아요' : '하는 동안 화질을 저절로 낮춰 맞출게요'}</p>
        <dl class="sum"><div><dt>평균</dt><dd>${avg}<small>fps</small></dd></div><div><dt>느릴 때</dt><dd>${low}<small>fps</small></dd></div><div><dt>적</dt><dd>300</dd></div><div><dt>화질</dt><dd>${Math.round(quality * 100)}<small>%</small></dd></div></dl>
        <p class="gain">평균 50, 느릴 때 25를 넘으면 부드러운 편이에요</p><button type="button" class="btn main" data-do="home">처음 화면</button><div class="pair"><button type="button" class="btn" data-do="bench">다시 재기</button></div></div>`);
}

/* ───────── 조작 ───────── */
Object.assign(say, {
    toast(t) { if (!G.bot) toast(t); },
    sound(k) { if (!G.bot) sound(k); },
    open() { openLevel(); },
    relic() { openRelic(); },
    shop() { openShop(); },
    scene,
    end(win) { finish(win); },
    buzz(ms) { if (TOUCH && !G.bot) try { navigator.vibrate(ms); } catch (e) { /* 진동이 없는 기기 */ } },
});
const DO = {
    begin, resume, later, go, bench, home, book, unlock, goOn,
    deep() { deepPage(); },
    takeNight() { store.set('deep', { ...store.get('deep', {}), [chosen().stage]: night }); sound('pick'); home(); },
    pick() { openTab(tab); },
    take() { store.set('chosen', { ...chosen(), [peek.g]: peek.k }); sound('pick'); home(); },
    shop() { shop(); },
    again() { ask('새로 시작할까요?', '하던 판은 여기서 끝나고, 지금까지의 기록과 금화를 받아요.', '새로 시작', () => { giveUp(held); begin(); flush().catch(() => {}); }, home); },
    stop() { ask('여기서 끝낼까요?', '이 판은 더 이어서 할 수 없고, 지금까지의 기록과 금화를 받아요.', '끝내기', () => finish(false, true), paused); },
    yes() { answer.act(); },
    reload() { location.reload(); },
    no() { answer.back(); },
    power() { store.set('power', !powered()); home(); ov.querySelector('.switch').focus({ preventScroll: true }); },
    hold() { setHold(hold === 'fix' ? 'any' : 'fix'); home(); ov.querySelector('.holdline').focus({ preventScroll: true }); },
    pass() { if (performance.now() - openAt > 280) { sell(); back2run('pick'); } },
    roll() { if (deck === 'card' && canRoll() && performance.now() - openAt > 280) { G.roll--; sound('pick'); openLevel(null, true); } },
};
ov.addEventListener('click', e => {
    const b = e.target.closest('button');
    if (!b || performance.now() - movedAt < 350) return;
    audio();
    if (b.dataset.tab) openTab(b.dataset.tab);
    else if (b.dataset.see) see(THINGS.find(o => o.id === b.dataset.see));
    else if (b.dataset.evo) { evolved = b.dataset.evo === '1'; parade(); pickPage(); }
    else if (b.dataset.card) choose(+b.dataset.card);
    else if (b.dataset.buy) buy('buy', b.dataset.buy);
    else if (b.dataset.stow) buy('stow', b.dataset.stow);
    else if (b.dataset.wear) buy('wear', b.dataset.wear);
    else if (b.dataset.counter) { counter = b.dataset.counter; shop(0, `[data-counter="${counter}"]`); }
    else if (b.dataset.board) { board = b.dataset.board; home(); }
    else if (b.dataset.deep) deepPage(+b.dataset.deep);
    else if (b.dataset.hold) { setHold(b.dataset.hold); for (const x of ov.querySelectorAll('[data-hold]')) x.setAttribute('aria-pressed', x === b); }
    else if (b.dataset.do) DO[b.dataset.do]();
});
/* 재주 단추: 막대를 잡은 손가락과 함께 눌리게 누르는 순간에 */
function spell() {
    if (page !== 'play' || G.bot || !useSkill()) return;
    say.buzz(12);
    $('use').classList.add('used');
    setTimeout(() => $('use').classList.remove('used'), 260);
}
$('use').addEventListener('pointerdown', e => { e.preventDefault(); audio(); spell(); });
$('use').addEventListener('contextmenu', e => e.preventDefault());
$('pause').addEventListener('click', pause);
function voice() {
    flag(app, 'mute', muted);
    $('mute').setAttribute('aria-label', muted ? '소리 켜기' : '소리 끄기');
    if (master) master.gain.value = muted ? 0 : .55;
}
$('mute').addEventListener('click', () => { muted = !muted; store.set('mute', muted); audio(); voice(); });

/* 휴대폰·태블릿에서 고정한 막대(hold가 fix): 왼쪽 아래(#pad)의 둘레를 누르면 막대 가운데에서 손가락 쪽으로 감. 다른 곳은 눌러도 움직이지 않음
   누른 곳에 나타나는 막대(any)와 PC의 마우스: 누른 곳이 막대의 가운데가 되고, 멀리 끌면 가운데가 따라옴 */
const fixed = () => TOUCH && hold === 'fix';
const STICK = 52, NEAR = 140, KNOB = 36;     // 마우스 막대의 반지름, 고정한 막대의 가운데에서 위·오른쪽으로 눌러도 되는 데까지, 손잡이가 움직이는 데까지
const spot = e => { const r = stage.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
/* 보스를 크게 보여 주는 동안 누르면 바로 넘어감. 스틱을 잡으려고 누른 것이면 스틱도 잡음 */
function skip() {
    if (!G.scene || G.scene.t < .35) return;     // 나오자마자 눌린 것은 스틱을 옮기던 손가락
    G.scene = null;
    scene(null);
}
$('scene').addEventListener('pointerdown', e => { skip(); grab(e); });
$('scene').addEventListener('contextmenu', e => e.preventDefault());
cv.addEventListener('pointerdown', grab);
function grab(e) {
    if (G.mode !== 'play' || G.bot || joy.on) return;
    e.preventDefault();
    audio();
    const [x, y] = spot(e);
    [joy.x0, joy.y0] = [x, y];
    if (fixed()) {
        const r = $('pad').getBoundingClientRect();
        [joy.x0, joy.y0] = spot({ clientX: r.x + r.width / 2, clientY: r.y + r.height / 2 });
        if (x > joy.x0 + NEAR || y < joy.y0 - NEAR) return;
    }
    [joy.x, joy.y] = [x, y];
    joy.on = true;
    joy.id = e.pointerId;
    try { cv.setPointerCapture(e.pointerId); } catch (err) { /* 이미 뗀 손가락 */ }
}
cv.addEventListener('pointermove', e => {
    if (!joy.on || e.pointerId !== joy.id) return;
    [joy.x, joy.y] = spot(e);
    if (fixed()) return;
    const dx = joy.x - joy.x0, dy = joy.y - joy.y0, d = hyp(dx, dy);
    if (d > STICK) { joy.x0 = joy.x - dx / d * STICK; joy.y0 = joy.y - dy / d * STICK; }
});
for (const name of ['pointerup', 'pointercancel', 'lostpointercapture']) cv.addEventListener(name, e => { if (e.pointerId === joy.id) joy.on = false; });
cv.addEventListener('contextmenu', e => e.preventDefault());
/* 손잡이를 손가락 쪽으로. 누른 곳에 나타나는 막대는 자리도 옮김 */
let knobAt = '', padAt = '';
function knob() {
    const to = hold === 'fix' ? '' : `translate(${joy.x0.toFixed(1)}px, ${joy.y0.toFixed(1)}px)`;
    if (to !== padAt) {
        padAt = to;
        $('pad').style.transform = to;
        flag($('pad'), 'free', !!to);
    }
    const dx = joy.on ? joy.x - joy.x0 : 0, dy = joy.on ? joy.y - joy.y0 : 0, k = Math.min(1, KNOB / (hyp(dx, dy) || 1)), at = `translate(${(dx * k).toFixed(1)}px, ${(dy * k).toFixed(1)}px)`;
    if (at + joy.on === knobAt) return;
    knobAt = at + joy.on;
    $('pad').firstElementChild.style.transform = at;
    flag($('pad'), 'held', joy.on);
}
cv.addEventListener('touchstart', e => e.preventDefault(), { passive: false });     // 손가락을 휙 뗀 것을 크롬이 던지기로 여기면 바로 다음 단추 누름을 삼킴

const keys = new Set();
const WAY = { KeyA: [-1, 0], ArrowLeft: [-1, 0], KeyD: [1, 0], ArrowRight: [1, 0], KeyW: [0, -1], ArrowUp: [0, -1], KeyS: [0, 1], ArrowDown: [0, 1] };
addEventListener('keydown', e => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const c = e.code;
    if (WAY[c] && G.mode === 'play' && !G.bot) { keys.add(c); e.preventDefault(); audio(); return; }
    if (page === 'play' && G.scene && (c === 'Space' || c === 'Enter')) { e.preventDefault(); if (!e.repeat) skip(); return; }
    if (c === 'Space' && page === 'play') { e.preventDefault(); audio(); if (!e.repeat) spell(); return; }
    if (e.repeat) return;
    if (page === 'level') {
        const i = ['Digit1', 'Digit2', 'Digit3', 'Numpad1', 'Numpad2', 'Numpad3'].indexOf(c);
        if (i >= 0) choose(i % 3);
        else if (c === 'KeyR') DO.roll();
        else if (c === 'Escape' && deck === 'shop') DO.pass();
        else if (WAY[c]) {     // 방향키로 카드를 옮겨 다니고 Enter로 고름
            const list = [...ov.querySelectorAll('.card:not(:disabled)')], at = list.indexOf(document.activeElement), to = at < 0 ? 0 : (at + WAY[c][0] + WAY[c][1] + list.length) % list.length;
            list[to]?.focus();
            e.preventDefault();
        }
    } else if (c === 'KeyP' || c === 'Escape') {
        if (page === 'play') pause(); else if (page === 'pause') go(); else if (page === 'ask') DO.no(); else if (['shop', 'book', 'pick', 'deep'].includes(page)) home();
    }
});
addEventListener('keyup', e => keys.delete(e.code));

/* 다른 앱·탭으로 가거나 창을 닫을 때: 멈추고 저장 */
let asleep = false;
function leave() {
    pause();
    if (G.mode === 'level') keep(true);
    awake(false);
    asleep = true;
    keys.clear();
    joy.on = false;
    if (AC) AC.suspend();
}
/* 돌아왔을 때. 앱은 게임 탭을 열어 둔 채로 두므로 그사이 바뀐 순위와 하던 판을 새로 읽음 */
const wakeUp = () => {
    asleep = false;
    if (page === 'home' && ready && performance.now() - seenAt > 15000) connect();
};
addEventListener('blur', () => { keys.clear(); joy.on = false; pause(); });
addEventListener('pagehide', leave);
document.addEventListener('visibilitychange', () => { if (document.hidden) leave(); else wakeUp(); });
for (const name of ['pointerdown', 'keydown', 'focus', 'pageshow', 'online']) addEventListener(name, wakeUp, true);
/* YeYe홈 앱 */
if (window.LedgerApp) document.documentElement.classList.add('in-app');
window.appTabHidden = leave;
window.appGesture = () => '';
window.ledgerBack = () => {
    if (page === 'home' || page === 'lost' || !page) return false;     // 게임 목록으로
    if (page === 'play') { if (G.bot) home(); else pause(); }
    else if (page === 'level' || page === 'pause') later();
    else if (page === 'ask') DO.no();
    else home();
    return true;
};

/* 누른 방향을 규칙에 넘김 */
let moved = 0;     // 이 판에서 움직인 시간 (1초 움직이면 안내를 치움)
function steer(dt) {
    if (G.bot) return;
    let x = 0, y = 0;
    for (const k of keys) { x += WAY[k][0]; y += WAY[k][1]; }
    if (x && y) { x *= .7071; y *= .7071; }
    else if (!x && !y && joy.on) {
        const dx = joy.x - joy.x0, dy = joy.y - joy.y0, d = hyp(dx, dy);
        if (d > 6) { x = dx / d * Math.min(1, d / 30); y = dy / d * Math.min(1, d / 30); }
    }
    G.ix = x;
    G.iy = y;
    if ((x || y) && moved < 1 && (moved += dt) >= 1) $('hint').classList.remove('on');
}

/* ───────── 돌리기 ───────── */
let last = 0, fpsT = 0, fpsN = 0;
let sum = 0, cnt = 0, quick = 0, slow = 0;     // 빠르기 재기: 잰 시간, 장면 수, 100Hz가 넘는 화면에서만 나오는 짧은 장면 수, 잇따라 느렸던 횟수
let half = false, tried = 0, settled = false;     // 한 장면 걸러 그리기, 해상도를 낮추기 전 빠르기, 해상도는 다 맞췄는지
/* 판마다 처음부터 다시 맞춤 */
function fresh() {
    sum = cnt = quick = slow = tried = 0;
    half = settled = lite = false;
    if (quality < 1) { quality = 1; resize(); }
}
/* 느린 기기에 맞추기. 0.9초씩 재어 두 번 잇따라 느리면 하나씩: 120Hz 화면이면 한 장면 걸러 그림 (들쭉날쭉한 것보다 고른 60이 나음)
   → 그릴 것을 줄임 → 해상도를 낮춤 (낮춰도 빨라지지 않으면 되돌림) */
function adapt(ms) {
    sum += ms;
    cnt++;
    if (ms < 9.5) quick++;
    if (sum < 900) return;
    const avg = sum / cnt, fast = quick > cnt * .2;
    sum = cnt = quick = 0;
    if (tried) {
        if (avg > tried * .93) { quality = Math.min(1, quality + .2); settled = true; resize(); }
        tried = 0;
        return;
    }
    slow = avg > (fast ? 10 : 18.5) ? slow + 1 : 0;
    if (slow < 2) return;
    slow = 0;
    if (fast) half = true;
    else if (!lite) lite = true;
    else if (avg > 21 && !settled && quality > .61) { tried = avg; quality = Math.round((quality - .2) * 10) / 10; resize(); }
}
function frame(now) {
    requestAnimationFrame(frame);
    if (half && now - last < 12) return;
    const ms = now - last;
    last = now;
    if (document.hidden || ms <= 0 || !ATLAS) return;
    music();
    const live = ['play', 'down', 'dawn'].includes(G.mode) && (G.bot !== 'show' || page === 'pick');     // 처음 화면과 그 옆 화면에서는 판이 돌지 않음 (고르기 화면은 보여 주는 판이 돎)
    if (!live && !dirty) return;
    if (live) {
        if (ms < 200 && (!G.bench || G.t > 3)) { adapt(ms); if (G.bench) laps.push(ms); }
        const dt = Math.min(.05, ms / 1000), n = dt > .024 ? 2 : 1;
        steer(dt);
        for (let i = 0; i < n; i++) step(dt / n);
        if (page === 'pick') paradeStep(dt);
        if (G.mode === 'play' && !G.bot) { gems1(); if (G.t - keptAt > 5) keep(); }
        if (G.bench) {
            fpsT += ms;
            fpsN++;
            if (fpsT > 500) { text('fps', `${Math.round(fpsN * 1000 / fpsT)} fps`); fpsT = fpsN = 0; }
            if (G.t >= 10.5 && G.mode === 'play') { text('fps', ''); benchEnd(); }
        }
    }
    draw();
    hud();
    if (TOUCH) knob();
    dirty = false;
}

/* 그림을 받은 뒤에 열음. 못 받으면(연결이 끊김) 다시 받을 단추를 보임 */
const later1 = window.requestIdleCallback || (f => setTimeout(f, 60)), names = Object.keys(ART).filter(k => !['rug', 'key', ...DECOS].includes(k));
demo();
loaded.then(() => {
    $('coin').src = icon('coin');
    voice();
    resize();
    home();
    connect();
    new ResizeObserver(() => {
        resize();
        dirty = true;
        if (page === 'pick') lift();
        if (page === 'home') castOn(ov.querySelector('.cast'), chosen().stage, chosen().hero, chosen().coat);
    }).observe(stage);
    new ResizeObserver(() => { stage.style.setProperty('--sg-head', $('site-top').offsetHeight + 'px'); dirty = true; }).observe($('site-top'));     // 위쪽 바 높이만큼 덮는 화면을 내림
    requestAnimationFrame(frame);
    /* 단추에 쓸 작은 그림을 한가할 때 미리 만들어 둠 (첫 레벨업에서 멈칫하지 않게) */
    (function warm() { const k = names.shift(); if (k) { icon(k); later1(warm); } })();
}, () => {
    show('lost', '<div class="box"><h2>그림을 받지 못했어요</h2><p class="sub">인터넷 연결을 확인하고 다시 받아 주세요.</p><button type="button" class="btn main" data-do="reload">다시 받기</button></div>');
});
