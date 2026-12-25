// 배낭 기사: 화면·소리·조작·저장. 규칙표는 bagknight-rules.js, 가방은 bagknight-bag.js, 싸움은 bagknight-play.js·bagknight-skill.js·bagknight-arms.js, 지도와 사건 방은 bagknight-map.js, 그리기는 bagknight-draw.js·bagknight-scene.js, 그림 자리표는 bagknight-art.js
// - 하던 모험·보석·마을·가족 순위는 계정에 둠 (/api/games/bagknight, 서버 bagknight.py). 하던 모험은 이 기기에도 사본을 두어 연결이 끊겨도 잃지 않음
// - YeYe홈 앱: 다른 탭으로 옮기면 window.appTabHidden, 뒤로가기는 window.ledgerBack이 불림. 끌어내려 새로고침은 window.appGesture로 막음
'use strict';
const app = $('app'), stage = $('stage'), cv = $('cv'), g = cv.getContext('2d'), ov = $('ov');
const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
const finger = /Android|iPhone|iPad/.test(navigator.userAgent) || /Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1;      // 휴대폰·태블릿. 터치되는 PC는 키보드 안내를 봄
const rnd = (a = 1, b) => b === undefined ? Math.random() * a : a + Math.random() * (b - a), pickOne = l => l[Math.floor(Math.random() * l.length)];
function shuffle(l) {
    l = [...l];
    for (let i = l.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [l[i], l[j]] = [l[j], l[i]]; }
    return l;
}
const esc = s => String(s).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`), num = n => Number(n).toLocaleString('ko-KR');
const fill = (e, h) => { if (e && e.html !== h) { e.innerHTML = e.html = h; } };      // 바뀐 것만 다시 그림
const img = k => `<img src="${file('i-' + k)}" alt="" draggable="false">`, gems = n => `<span class="gem">${img('gem')}<span>${num(n)}</span></span>`;
const stars = n => n ? `<span class="stars" aria-label="별 ${n}개">${'<i></i>'.repeat(n)}</span>` : '';
const store = {
    get(k, d = null) { try { return JSON.parse(localStorage.getItem('bagknight-' + k)) ?? d; } catch (e) { return d; } },
    set(k, v) { try { if (v === null) localStorage.removeItem('bagknight-' + k); else localStorage.setItem('bagknight-' + k, JSON.stringify(v)); } catch (e) { /* 저장이 막힌 곳에서는 그냥 넘어감 */ } },
};

/* ───────── 소리 (화면을 한 번 누른 뒤부터, 모두 합성음) ───────── */
let AC = null, out = null, quiet = store.get('mute', false), still = store.get('still', false);      // 소리 장치, 전체 크기, 소리 끔, 음악 끔
function audio() {
    if (AC) { if (AC.state === 'suspended') AC.resume(); return; }
    try {
        AC = new (window.AudioContext || window.webkitAudioContext)();
        out = AC.createGain();
        out.gain.value = quiet ? 0 : 1;
        out.connect(AC.createDynamicsCompressor()).connect(AC.destination);
    } catch (e) { AC = null; }
}
/* 높이 f에서 to까지 d초 동안 나는 음 */
function beep(f, d = .08, type = 'square', v = .04, to = f, at = 0) {
    if (!AC || quiet) return;
    const t = AC.currentTime + at, o = AC.createOscillator(), a = AC.createGain();
    o.type = type;
    o.frequency.setValueAtTime(f, t);
    if (to !== f) o.frequency.exponentialRampToValueAtTime(Math.max(20, to), t + d);
    a.gain.setValueAtTime(.0001, t);
    a.gain.linearRampToValueAtTime(v, t + .004);
    a.gain.exponentialRampToValueAtTime(.0006, t + d);
    o.connect(a).connect(out);
    o.start(t);
    o.stop(t + d + .02);
}
const run_ = (l, d, type, v, gap) => l.forEach((f, i) => beep(f, d, type, v, f, i * gap));
const SFX = {
    slash() { beep(620, .07, 'triangle', .035, 240); }, spin() { beep(300, .16, 'sawtooth', .03, 120); }, arrow() { beep(900, .06, 'triangle', .03, 420); }, orb() { beep(240, .18, 'triangle', .05, 520); },
    zap() { beep(1500, .07, 'square', .025, 300); beep(900, .1, 'sawtooth', .02, 200, .04); }, hit() { beep(210, .08, 'square', .04, 70); }, big() { beep(140, .2, 'sawtooth', .06, 40); beep(90, .25, 'square', .05, 30); },
    hurt() { beep(300, .22, 'sawtooth', .05, 80); }, roll() { beep(260, .13, 'triangle', .05, 620); }, down() { beep(480, .25, 'square', .035, 60); }, tap() { beep(700, .04, 'square', .025); }, no() { beep(160, .12, 'square', .03, 120); }, put() { beep(420, .06, 'triangle', .05, 300); }, guard() { beep(900, .09, 'triangle', .06, 1400); },
    take() { run_([660, 880, 1175], .09, 'square', .03, .06); }, fuse() { run_([440, 554, 659, 880, 1109], .16, 'triangle', .05, .07); }, heal() { run_([520, 660, 780], .1, 'triangle', .05, .05); },
    ready() { run_([784, 988, 1319], .12, 'triangle', .05, .06); }, neat() { beep(1200, .16, 'triangle', .06, 2100); beep(600, .2, 'square', .02, 1500, .03); },
    thud() { beep(130, .16, 'square', .06, 45); beep(320, .08, 'triangle', .04, 90); }, rang() { beep(420, .2, 'triangle', .035, 820); }, snow() { beep(1700, .22, 'triangle', .025, 900); beep(2300, .18, 'triangle', .016, 1300, .05); }, bell() { beep(1320, .3, 'triangle', .035, 1310); },
    whirl() { beep(200, .5, 'sawtooth', .05, 900); beep(900, .6, 'triangle', .04, 300, .2); }, quake() { beep(180, .35, 'triangle', .07, 900); }, rain() { for (let i = 0; i < 5; i++) beep(700 + i * 90, .12, 'triangle', .035, 1500, .22 + i * .03); },
    win() { run_([523, 659, 784, 1047, 784, 1047], .14, 'square', .035, .1); }, lose() { run_([392, 330, 262, 196], .2, 'triangle', .06, .15); }, roar() { beep(120, .7, 'sawtooth', .07, 48); beep(75, .8, 'square', .05, 40, .05); },
};
/* 배경 음악: 네 마디 화음 위에 뜯는 소리와 가락. 곳마다 음계·빠르기가 다름 */
const MAJOR = [0, 2, 4, 5, 7, 9, 11], MINOR = [0, 2, 3, 5, 7, 8, 10];
const SONG = {
    home: { root: 60, scale: MAJOR, beat: .27, bars: [0, 4, 5, 3], tune: [4, -9, 2, 4, 5, -9, 4, 2, 6, -9, 4, 6, 8, 7, 6, 4, 7, -9, 5, 7, 9, -9, 7, 5, 8, 7, 5, 3, 4, -9, -9, -9] },
    forest: { root: 62, scale: MAJOR, beat: .2, bars: [0, 3, 5, 4], tune: [0, 2, 4, -9, 4, 5, 4, 2, 3, 5, 7, -9, 5, 3, 5, 7, 9, -9, 7, 5, 7, 5, 4, 5, 4, -9, 6, 4, 8, -9, 6, 4] },
    crystal: { root: 57, scale: MINOR, beat: .23, bars: [0, 5, 2, 6], tune: [7, -9, -9, 4, -9, 2, 4, -9, 9, -9, -9, 7, -9, 5, 4, -9, 6, -9, -9, 4, -9, 2, 4, 6, 8, -9, 6, -9, 4, -9, -9, -9] },
    ember: { root: 55, scale: MINOR, beat: .18, bars: [0, 0, 5, 6], tune: [0, 0, 2, 4, -9, 4, 2, 0, 4, 4, 5, 7, -9, 5, 4, 2, 5, 5, 7, 9, -9, 7, 5, 4, 6, 8, 6, 4, 8, -9, 6, -9] },
    boss: { root: 52, scale: MINOR, beat: .145, bars: [0, 6, 5, 4], tune: [7, -9, 7, 6, 7, -9, 4, -9, 6, -9, 6, 5, 6, -9, 3, -9, 5, -9, 5, 4, 5, -9, 2, -9, 4, 6, 8, 6, 11, -9, 8, -9] },
};
let song = '', note = 0, due = 0;
function tune(k) { if (song === k) return; song = k; note = 0; due = 0; }
function music() {
    const S = SONG[song];
    if (!S || !AC || quiet || still || AC.state !== 'running') return;
    if (due < AC.currentTime) due = AC.currentTime + .08;
    const pitch = d => 440 * 2 ** ((S.root + S.scale[(d % 7 + 7) % 7] + 12 * Math.floor(d / 7) - 69) / 12);
    while (due < AC.currentTime + .25) {
        const bar = S.bars[Math.floor(note / 8) % 4], i = note % 8, at = due - AC.currentTime, m = S.tune[note % 32], loop = Math.floor(note / 32) % 4;
        if (i % 4 === 0 || song === 'boss' && i % 2 === 0) beep(pitch(bar) / 4, S.beat * 2.6, 'triangle', .07, undefined, at);
        beep(pitch(bar + [0, 2, 4, 2, 7, 4, 2, 4][i]) / 2, S.beat * 1.5, 'triangle', .022, undefined, at);
        if (m > -9 && loop !== 3) beep(pitch(m), S.beat * 1.8, loop === 2 ? 'triangle' : 'square', loop === 2 ? .03 : .012, undefined, at);
        note++;
        due += S.beat;
    }
}
const buzz = ms => { if (finger) try { navigator.vibrate?.(ms); } catch (e) { /* 진동이 없는 기기 */ } };

/* ───────── 효과 ───────── 튀는 조각, 연기, 떠오르는 숫자, 흔들림 */
const fx = {
    bits: [], nums: [], shake: 0,
    clear() { this.bits = []; this.nums = []; this.shake = 0; },
    burst(x, y, f, n = 8, v = 80) {
        for (let i = 0; i < n && this.bits.length < 220; i++) {
            const a = rnd(TAU), q = rnd(v * .3, v), t = rnd(.25, .6);
            this.bits.push({ x, y, vx: Math.cos(a) * q, vy: Math.sin(a) * q - 20, t, T: t, f: pickOne(f), s: rnd(1.8, 3.8), g: 150 });
        }
    },
    puff(x, y, f, n = 4) { for (let i = 0; i < n; i++) { const t = rnd(.25, .5); this.bits.push({ x: x + rnd(-8, 8), y: y + rnd(-3, 3), vx: rnd(-16, 16), vy: rnd(-22, -5), t, T: t, f, s: rnd(3, 5.5), g: 0, soft: true }); } },
    spark(x, y, f) { this.bits.push({ x, y, vx: 0, vy: -28, t: .35, T: .35, f, s: 3, g: 0 }); },
    num(x, y, v, f = '#fff', k = 1) { if (this.nums.length < 60) this.nums.push({ x: x + rnd(-6, 6), y, v, f, k, t: .7 }); },
    quake(v) { if (!calm) this.shake = Math.max(this.shake, v); },
    step(dt) {
        for (const o of this.bits) { o.t -= dt; o.vy += o.g * dt; o.x += o.vx * dt; o.y += o.vy * dt; }
        for (const o of this.nums) { o.t -= dt; o.y -= (o.t > .45 ? 58 : 12) * dt; }
        this.bits = this.bits.filter(o => o.t > 0);
        this.nums = this.nums.filter(o => o.t > 0);
        this.shake = Math.max(0, this.shake - dt * 14);
    },
    draw(c) {
        for (const o of this.bits) {
            const k = o.t / o.T;
            if (o.soft) { c.globalAlpha = .6 * k; disc(c, o.x, o.y, o.s * (1.5 - k * .5), o.f); c.globalAlpha = 1; } else disc(c, o.x, o.y, o.s * Math.min(1, k * 1.6), o.f);
        }
    },
    words(c) {
        for (const o of this.nums) { const p = clamp((.7 - o.t) / .1, 0, 1); c.globalAlpha = clamp(o.t * 5, 0, 1); say(c, o.v, o.x, o.y, (o.k > 1 ? 21 : 14) * (1.35 - p * .35), o.f); }
        c.globalAlpha = 1;
    },
};

/* ───────── 화면 크기 ───────── 안에서는 휴대폰 점 하나 크기로 셈하고, 그릴 때 실제 점 수만큼 키움 */
let VW = 360, VH = 780, unit = 1, wide = false, live = false, clock = 0;      // unit: 그림판 한 칸이 화면 몇 px, live: 모험하는 중
const seen = { w: 0, h: 0, d: 0 };
function fit() {
    const w = stage.clientWidth, h = stage.clientHeight, d = Math.min(4, window.devicePixelRatio || 1);
    if (!w || !h) return;
    Object.assign(seen, { w, h, d });
    stage.style.setProperty('--nav', $('site-top').offsetHeight + 'px');      // 위쪽 바만큼 비켜서
    wide = w >= h && w >= 700;
    unit = Math.max(1, Math.round(w >= h ? h * d / 440 : Math.min(w * d / 350, h * d / 480))) / d;
    VW = Math.ceil(w / unit);
    VH = Math.ceil(h / unit);
    const rs = unit * Math.min(d, 2.5) * quality;
    if (rs !== RS) { RS = rs; CUT.clear(); }
    cv.width = Math.round(VW * RS);
    cv.height = Math.round(VH * RS);
    cv.style.width = VW * unit + 'px';
    cv.style.height = VH * unit + 'px';
    if (live) play.fit(); else town.fit();
    if (pack.open) pack.fit();
    if (page === 'map') chartcard();
}
/* 느린 기기에서는 그림을 조금 덜 촘촘하게 */
let quality = 1, lag = 0;
function adapt(gap) {
    lag = clamp(lag + (gap > 1 / 42 ? 1 : -.7), 0, 90);
    if (lag < 90 || quality < .6) return;
    quality -= .2;
    lag = 0;
    fit();
}

/* ───────── 하는 동안 보이는 것 ───────── */
let hintTimer = 0;
function hint(on) {
    const e = $('how');
    clearTimeout(hintTimer);
    e.classList.toggle('off', !on);
    if (on) hintTimer = setTimeout(() => hint(false), 7500);
}
let toastTimer = 0;
function toast(s, ms = 1900) {
    const t = $('toast');
    t.textContent = s;
    t.classList.add('on');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => t.classList.remove('on'), ms);
}
const hud = {
    bars: [], shield: null,
    arms() {
        const l = pack.mine(), one = (o, cls) => `<span class="${cls}" data-a="${o.id}"><i></i>${img(o.k)}${stars(o.s)}</span>`;
        fill($('arms'), l.filter(o => THING[o.k].hit).map(o => one(o, 'arm')).join('') + l.filter(o => o.k === 'shield' || o.k === 'potion').map(o => one(o, o.k)).join(''));
        this.bars = play.arms.map(a => $('arms').querySelector(`[data-a="${a.id}"] i`));
        this.shield = $('arms').querySelector('.shield i');
    },
    relics(l) { fill($('relics'), l.map(k => `<span class="${RELIC[k].hide ? 'off' : ''}">${img(RELIC[k].was || k)}</span>`).join('')); },
    cool(i, q) { const b = this.bars[i]; if (b) b.style.transform = `scaleY(${q.toFixed(2)})`; },
    guard(q) { if (this.shield) this.shield.style.transform = `scaleY(${q.toFixed(2)})`; },
    roll(wait) { if (this.wait !== wait) { this.wait = wait; $('roll').classList.toggle('wait', wait); } },
    /* 필살기 단추: 찬 만큼 테두리가 돎 */
    skill(who, q) { const U = ULT[who]; fill($('ult'), `${img(U.pic)}<span>${U.n}</span>`); $('ult').setAttribute('aria-label', `필살기 ${U.n}`); this.rage = -1; this.fury(q); },
    fury(q) { const n = Math.floor(q * 50) / 50; if (this.rage === n) return; this.rage = n; $('ult').style.setProperty('--q', n); $('ult').classList.toggle('full', n >= 1); },
    gem(n) { fill($('gem'), `${img('gem')}<span>${num(Math.floor(n))}</span>`); },
    hp(h) { const k = `${h.hp}/${h.max}`; if (this.life !== k) { this.life = k; $('hp').setAttribute('aria-label', `하트 ${h.hp}개`); fill($('hp'), Array.from({ length: h.max }, (_, i) => `<i class="${i < h.hp ? '' : 'no'}">${img('heart')}</i>`).join('')); } },
    way() {
        const { region, step } = play.plan;
        fill($('way'), `<b>${play.depth > 1 ? `깊이 ${play.depth}, ` : ''}${REGION[region].s}</b>${[0, 1, 2, 3].map(i => `<i class="${i < step ? 'done' : i === step ? 'now' : ''}${i === 3 ? ' boss' : ''}"></i>`).join('')}`);
        this.gem(play.gem);
    },
};

/* ───────── 덮는 화면 ───────── */
const busy = () => ov.classList.contains('on') || pack.open;
let page = '', shownAt = 0;  // 덮은 화면의 이름: fix · book · rank · pause · ask · over · gift · map · shop · forge · spring, 나타난 때
function shut() { page = ''; ov.classList.remove('on'); ov.innerHTML = ''; }
function card(name, html) {
    const same = page === name, top = ov.scrollTop;
    page = name;
    if (!same) shownAt = performance.now();
    if (!ROAD.includes(name)) $('toast').classList.remove('on');
    ov.innerHTML = `<div class="card ${name}${same ? '' : ' pop'}" role="dialog" aria-modal="true" tabindex="-1">${html}</div>`;
    ov.classList.add('on');
    ov.scrollTop = same ? top : 0;
    const f = !finger && (CALM.includes(name) ? ov.firstChild : ov.querySelector('.hot:not(:disabled), button:not(:disabled)'));      // 사건 방에서는 단추를 미리 고르지 않음: 구르며 다가가다 스페이스로 눌리지 않게
    if (f) f.focus({ preventScroll: true });
}
function fadeTo(fn) { $('fade').classList.add('on'); setTimeout(() => { fn(); $('fade').classList.remove('on'); }, calm ? 0 : 200); }

/* ───────── 계정에 저장 ───────── */
const API = '/api/games/bagknight';
const NEW = { me: 0, gems: 0, home: { smith: 0, herb: 0, pack: 0 }, bosses: 0, depth: 1, run: null, best: null, plays: 0, wins: 0, castle: { sum: 0, mine: 0 }, week: { rows: [], last: null } };
let me = { ...NEW, ...store.get('me', {}) };      // 서버가 준 내 상태. 닿기 전에는 이 기기의 사본
let online = false, ready = false;                // 서버에 닿았는지, 처음 읽기가 끝났는지
let run = null, saved = null;                     // 지금 하는 모험과 이어서 할 수 있는 모험 {id, seq 저장할 때마다 커지는 순번, data}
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
    store.set('me', { me: me.me, gems: me.gems, home: me.home, bosses: me.bosses, depth: me.depth, castle: me.castle, best: me.best });
    return state;
}
/* 끝난 모험의 결과를 줄에 세우고 차례로 보냄. 닿지 않으면 줄에 남겨 두었다가 다음에 다시 (서버는 같은 모험을 한 번만 셈) */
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
/* 하던 모험 두기: 이 기기에는 바뀔 때마다, 서버에는 15초마다. now면 둘 다 바로 */
function keep(now = false) {
    if (!run || play.ended) return;
    run.data = play.data();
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
const usable = r => r && r.data && r.data.v === 1 && Array.isArray(r.data.items) && r.data.items.length && r.data.items.every(o => THING[o[0]]) && HERO[r.data.who] ? r : null;
/* 서버에 더 새로운 것이 있음: 다른 기기에서 그 모험을 더 했거나 끝냄 */
function elsewhere(id, state) {
    const mine = [run, saved].find(r => r && r.id === id), there = state.run;
    if (!mine || there && there.id === id && there.seq <= mine.seq) return;      // 내가 보낸 것끼리 순서가 바뀌었을 뿐
    learn(state);
    run = null;
    saved = usable(there);
    store.set('run', null);
    home();
    toast(saved ? '다른 기기에서 더 나아간 모험이 있어요' : '이 모험은 다른 기기에서 끝났어요', 2600);
}
/* 처음 열 때와 마을로 돌아왔을 때: 서버 상태를 읽고, 이 기기에 남은 것(못 보낸 결과와 저장)부터 맞춤 */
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
            if (there && there.id !== mine.id) { giveUp(mine); await flush(); }      // 그사이 다른 기기에서 새로 떠남: 이 기기의 모험은 여기까지로 기록함
            else if (!there || there.seq < mine.seq) {
                const got = await call({ action: 'save', run: mine.id, seq: mine.seq, data: mine.data });
                if (got.stale) learn(got.state); else me.run = mine;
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
    if (!live && page !== 'over') { panel(); if (page === 'fix') fixing(); else if (page === 'rank') ranks(); }
}
/* 하던 모험을 여기까지로 하고 결과를 줄에 세움 (방을 하나도 못 깼고 잡은 괴물도 없으면 기록할 것이 없음) */
function giveUp(r) {
    const d = r.data;
    if (d && (d.kills || d.rooms)) queue(r.id, { depth: d.depth, rooms: d.rooms, bosses: d.bosses, kills: d.kills, secs: d.secs, who: d.who, win: false, gems: Math.floor(d.gem) });
    store.set('run', null);
}

/* ───────── 떠나고 돌아오기 ───────── */
let lock = null;
function awake(on) {
    if (!navigator.wakeLock || on === !!lock) return;
    if (on) lock = navigator.wakeLock.request('screen').catch(() => null);
    else { lock.then(l => l && l.release()).catch(() => {}); lock = null; }
}
function enter(r) {
    audio();
    shut();
    pack.close();
    run = r;
    saved = null;
    live = true;
    document.documentElement.classList.add('playing');
    app.classList.add('play');
    if (stage.clientWidth !== seen.w || stage.clientHeight !== seen.h) fit();
    awake(true);
    play.start(r.data, me.home, castleAt(me.castle.sum));
}
function begin() {
    const who = chosen(), depth = Math.min(store.get('depth', me.depth), me.depth);
    enter({ id: Date.now().toString(36) + Math.random().toString(36).slice(2, 10), seq: 0, data: play.fresh(who, depth, me.home, castleAt(me.castle.sum)) });
}
function home() {
    shut();
    pack.close();
    fx.clear();
    live = false;
    awake(false);
    document.documentElement.classList.remove('playing');
    app.classList.remove('play');
    tune('home');
    panel();
    fit();
}
/* 대장의 유물 고르기 (play.altar가 부름). 하나를 골라야 닫힘 */
function gift(l) {
    card('gift', `<h2>유물을 하나 골라요</h2><p>${play.plan.boss ? '대장이 지키던 보물이에요.' : '깊은 곳으로 떠나는 선물이에요.'} 이번 모험 동안 함께해요.</p>${l.map(k => `<button type="button" class="btn pick" data-relic="${k}">${img(k)}<span><b>${RELIC[k].n}</b>${RELIC[k].d}</span></button>`).join('')}`);
}
/* ───────── 갈림길 지도와 사건 방 (bagknight-map.js가 부름) ───────── */
const ROAD = ['map', 'shop', 'forge', 'spring'];      // 모험하다 저절로 뜨는 화면. 닫으면 싸움판이 다시 띄움
let chart = null;
/* 지도: 아래에서 위로 올라감. 눕힌 휴대폰에서는 왼쪽에서 오른쪽으로 */
function chartcard(m = chart) {
    chart = m;
    const { region, step, rows, trail, ways } = m, side = stage.clientWidth > stage.clientHeight && stage.clientHeight < 620, lead = rows[0].length > 1 ? 1 : 0, n = rows.length - 1 + lead;
    const at = (r, i) => { const u = 9 + (r + lead) / n * 80, v = 50 + (r < 0 ? 0 : i - (rows[r].length - 1) / 2) * 33; return side ? [u, v] : [v, 100 - u]; };
    const wire = (r, i, j, cls) => { const [x, y] = at(r, i), [X, Y] = at(r + 1, j); return `<line class="${cls}" x1="${x}%" y1="${y}%" x2="${X}%" y2="${Y}%"/>`; };
    const lines = [], on = (r, i) => r < 0 || trail[r] === i;      // 지나온 길은 굵게, 지금 갈 수 있는 길은 금빛
    for (let r = -lead; r < rows.length - 1; r++) (r < 0 ? [0] : rows[r].map((_, i) => i)).forEach(i => {
        for (const j of r < 0 ? rows[0].map((_, k) => k) : roads(rows, r, i)) lines.push([r === step - 1 && on(r, i) && ways.includes(j) ? 2 : on(r, i) && trail[r + 1] === j ? 1 : 0, r, i, j]);
    });
    const node = (r, i) => {
        const k = rows[r][i], [pic, name, say] = KIND[k], [x, y] = at(r, i), open = r === step && ways.includes(i), past = r < step && trail[r] === i, title = k === 'boss' ? FOE[LETTER[REGION[region].boss]].n : name;
        return `<button type="button" class="node ${k}${open ? ' open' : past ? ' past' : ''}" style="left:${x}%;top:${y}%" data-go="${i}"${open ? '' : ' disabled'} aria-label="${title}${open ? `, ${say}` : past ? ', 지나온 곳' : ''}"><i>${img(pic)}</i><b>${title}</b>${open ? `<small>${say}</small>` : ''}</button>`;
    };
    const start = lead ? at(-1, 0) : null;
    card('map', `<h2>갈림길 지도</h2><p>${REGION[region].n}, 어느 길로 갈까요?</p><div class="chart" style="height:${side ? clamp(stage.clientHeight - 150, 190, 330) : clamp(stage.clientHeight - 260, 330, 480)}px"><svg aria-hidden="true">${lines.sort((p, q) => p[0] - q[0]).map(([c, r, i, j]) => wire(r, i, j, ['', 'past', 'open'][c])).join('')}</svg>${start ? `<span class="node past" style="left:${start[0]}%;top:${start[1]}%"><i>${img('bag')}</i><b>들머리</b></span>` : ''}${rows.map((l, r) => l.map((_, i) => node(r, i)).join('')).join('')}</div>
        <div class="two"><button type="button" class="btn" data-do="sort">가방 정리</button><button type="button" class="btn" data-do="rest">잠시 멈춤</button></div>`);
    ov.firstChild.classList.toggle('side', side);
}
const host = (pic, say) => `<div class="host"><img src="${file('i-' + pic)}" alt=""><p>${say}</p></div>`;
function shopcard(stock, gem) {
    const sold = stock.some(q => q[3]);
    card('shop', `<h2>떠돌이 상인</h2>${host('shopman', sold ? '고마워! 더 필요한 건 없니?' : '어서 와! 이번 모험에서 모은 보석이면 뭐든 살 수 있어.')}<div class="won small">${img('gem')}<b>${num(Math.floor(gem))}</b></div><ul>${stock.map(([k, s, cost, done], i) => {
        const star = k === 'star', none = star && !play.dull().length;
        return `<li><span>${star ? '<span class="stars"><i></i></span>' : img(k)}</span><p><b>${star ? '별 붙이기' : THING[k].n + stars(s)}</b>${star ? '가진 물건 하나에 별을 하나 붙여요' : describe({ k, s })}</p>${done ? '<em>샀어요</em>' : `<button type="button" class="btn hot" data-buy="${i}"${gem < cost || none ? ' disabled' : ''} aria-label="${star ? '별 붙이기' : THING[k].n} 사기, 보석 ${cost}개">${gems(cost)}</button>`}</li>`;
    }).join('')}</ul><button type="button" class="btn" data-do="pass">${sold ? '다시 길을 떠나기' : '그냥 지나가기'}</button>`);
}
/* 별을 붙일 물건 고르기. cost가 있으면 상인에게서, 없으면 대장간에서 */
function forgecard(l, cost) {
    card('forge', `<h2>${cost ? '별 붙이기' : '대장간'}</h2>${host(cost ? 'shopman' : 'forge', !l.length ? '더 붙일 수 있는 물건이 없어요.' : cost ? `어느 물건에 붙일까? 보석 ${num(cost)}개야.` : '불이 아직 뜨거워요. 물건 하나를 두드려 별을 하나 붙여요.')}<div class="tray">${l.map(o => `<button type="button" class="btn" data-star="${o.id}" aria-label="${THING[o.k].n}에 별 붙이기">${img(o.k)}${stars(o.s)}<span>${THING[o.k].n}</span></button>`).join('')}</div><button type="button" class="btn" data-do="${cost ? 'on' : 'pass'}">${cost ? '돌아가기' : '그냥 지나가기'}</button>`);
}
function springcard() {
    const h = play.hero, full = h.hp >= h.max;
    card('spring', `<h2>요정 샘</h2>${host('fountain', '맑은 물이 반짝여요. 한 모금만 마실 수 있어요.')}<button type="button" class="btn pick" data-drink="full"${full ? ' disabled' : ''}>${img('potion')}<span><b>하트 모두 채우기</b>${full ? '하트가 이미 가득해요' : `지금 ${h.max}개 가운데 ${h.hp}개예요`}</span></button><button type="button" class="btn pick" data-drink="more">${img('ruby')}<span><b>하트 하나 늘리기</b>이번 모험 동안 ${h.max + 1}개가 돼요</span></button>`);
}
function pause() {
    if (!live || busy() || play.ended) return;
    keep(true);
    paused();
}
function paused() {
    card('pause', `<h2>잠시 멈춤</h2><p>${placeOf(play.n)}</p>${play.relics.length ? `<ul class="kept">${play.relics.map(k => `<li>${img(RELIC[k].was || k)}<p><b>${RELIC[k].n}</b>${RELIC[k].d}</p></li>`).join('')}</ul>` : ''}<button type="button" class="btn hot" data-do="on">계속하기</button>
        <div class="two"><button type="button" class="btn" data-do="mute" aria-pressed="${!quiet}">소리 ${quiet ? '꺼짐' : '켜짐'}</button><button type="button" class="btn" data-do="tune" aria-pressed="${!still}">음악 ${still ? '꺼짐' : '켜짐'}</button></div>
        <button type="button" class="btn" data-do="later">마을로 나가기</button><small>나가도 이 방부터 이어서 할 수 있어요.</small>`);
}
/* 모험이 끝남 (play.finish가 부름) */
function ended(win, result, place) {
    const was = me, h = play.hero;
    queue(run.id, result);
    store.set('run', null);
    run = null;
    awake(false);
    if (win) SFX.win(); else SFX.lose();
    const sent = flush().then(got => got || Promise.reject()).catch(() => null);
    setTimeout(async () => {
        if (!live || play.hero !== h) return;
        const t = `${Math.floor(result.secs / 60)}분 ${result.secs % 60}초`;
        card('over', `<h2>${win ? '붉은 용을 이겼어요!' : '여기서 쓰러졌어요'}</h2><img class="pose" src="${file('b-' + result.who)}" alt=""><p>${win ? '마을에 큰 잔치가 열렸어요.' : `${place}까지 왔어요. 모은 보석은 사라지지 않아요.`}</p>
            <div class="won">${img('gem')}<b>+${num(result.gems)}</b></div>
            <dl><div><dt>점수</dt><dd>${num(scoreOf(result))}</dd></div><div><dt>잡은 괴물</dt><dd>${num(result.kills)}마리</dd></div><div><dt>걸린 시간</dt><dd>${t}</dd></div></dl>
            <div class="word" id="word">기록을 올리는 중이에요</div>
            <button type="button" class="btn hot" data-do="town">마을로</button><button type="button" class="btn" data-do="again">한 번 더</button>`);
        const word = $('word'), got = await sent;
        if (!word.isConnected) return;
        if (got) saved = usable(got.run);
        word.innerHTML = got ? [...news(was, got), standing(got)].map(s => `<p>${s}</p>`).join('') : '<p>서버에 닿지 않아요. 기록은 연결되면 올릴게요.</p>';
        const rich = got && Object.keys(HOME).some(k => got.home[k] < COST.length && got.gems >= COST[got.home[k]]);
        if (rich) ov.querySelector('[data-do=town]').textContent = '마을 고치러 가기';
    }, win ? 1900 : 1100);
}
/* 이번 모험으로 새로 열린 것 */
function news(was, now) {
    const l = [];
    for (const k in HERO) if (HERO[k].need > was.bosses && HERO[k].need <= now.bosses) l.push(`<b>${HERO[k].n}</b>가 함께하기로 했어요!`);
    if (now.depth > was.depth) l.push(`이제 <b>깊이 ${now.depth}</b>까지 갈 수 있어요. 더 어렵고 보석이 더 많아요.`);
    if (castleAt(now.castle.sum) > castleAt(was.castle.sum)) l.push(`${window.GUEST ? '' : '온 가족의 '}성이 한 단계 고쳐졌어요!`);
    return l;
}
function standing(s) {
    const rows = s.week.rows, i = rows.findIndex(r => r.me), up = rows[i - 1];
    if (s.record && s.plays > 1) return '내 최고 기록이에요!';
    if (i < 0) return '기록을 올렸어요.';
    if (window.GUEST) return `이번 주 내 최고는 ${num(rows[i].score)}점이에요.`;      // 손님(game-share.js)에게는 자기 것만 있음
    return up ? `이번 주 가족 <b>${i + 1}위</b>예요. ${esc(up.name)}까지 ${num(up.score - rows[i].score + 1)}점 남았어요.` : '이번 주 가족 <b>1위</b>예요.';
}

/* ───────── 마을 ───────── */
const chosen = () => { const w = store.get('hero', 'boy'); return HERO[w] && HERO[w].need <= me.bosses ? w : 'boy'; };
const canFix = () => Object.keys(HOME).some(k => me.home[k] < COST.length && me.gems >= COST[me.home[k]]);
function panel() {
    const who = chosen(), depth = Math.min(store.get('depth', me.depth), me.depth), d = saved && saved.data;
    if ($('idol').dataset.who !== who) { $('idol').dataset.who = who; $('idol').src = file('b-' + who); }
    fill($('leave'), d
        ? `<button type="button" class="btn hot" data-do="resume">이어서 하기<small>${HERO[d.who].n}, ${placeOf(d.n)}${d.depth > 1 ? `, 깊이 ${d.depth}` : ''}</small></button><button type="button" class="btn" data-do="anew">새로 떠나기</button>`
        : `<button type="button" class="btn hot" data-do="begin"${ready ? '' : ' disabled'}>모험 떠나기</button>`);
    fill($('deep'), me.depth > 1 ? `<button type="button" class="btn" data-do="up" aria-label="얕게"${depth < 2 ? ' disabled' : ''}>−</button><span><b>깊이 ${depth}</b><small>${DEPTH_SAY[depth - 1]}</small></span><button type="button" class="btn" data-do="down" aria-label="깊게"${depth >= me.depth ? ' disabled' : ''}>+</button>` : '');
    fill($('picker'), Object.entries(HERO).map(([k, H]) => {
        const open = H.need <= me.bosses;
        return `<button type="button" class="${k === who ? 'on' : ''}${open ? '' : ' shut'}" data-who="${k}" aria-pressed="${k === who}"><img src="${file('f-' + k)}" alt=""><span>${open ? H.n : '잠김'}</span></button>`;
    }).join(''));
    fill($('row'), `<button type="button" class="btn${canFix() ? ' glow' : ''}" data-do="fix">마을 고치기${gems(me.gems)}</button><button type="button" class="btn" data-do="book">도감</button><button type="button" class="btn" data-do="rank">${window.GUEST ? '기록' : '순위'}</button>`);
    if (!live) town.fit();
}
const level = k => Math.min(2, Math.ceil(me.home[k] / 2));      // 집 그림: 무너짐(0) → 고침(1~2단계) → 멋짐(3단계부터)
const lamps = (n, all) => `<span class="lamps" aria-label="${all}단계 가운데 ${n}단계">${Array.from({ length: all }, (_, i) => `<i class="${i < n ? 'on' : ''}"></i>`).join('')}</span>`;
function fixing() {
    const c = castleAt(me.castle.sum), goal = CASTLE[c], from = c ? CASTLE[c - 1] : 0;
    card('fix', `<h2>마을 고치기</h2><div class="won small">${img('gem')}<b>${num(me.gems)}</b></div>${Object.entries(HOME).map(([k, H]) => {
        const l = me.home[k], cost = COST[l];
        return `<section><img src="${file(`h-${k}${level(k)}`)}" alt=""><b>${H.n}${lamps(l, COST.length)}</b><small>${l ? `지금: ${H.up[l - 1]}` : '무너져 있어요'}${cost ? `<br><em>고치면: ${H.up[l]}</em>` : ''}</small>${cost ? `<button type="button" class="btn${me.gems >= cost ? ' hot' : ''}" data-fix="${k}"${me.gems >= cost ? '' : ' disabled'} aria-label="${H.n} 고치기, 보석 ${cost}개">${gems(cost)}</button>` : '<span class="full">다 고침</span>'}</section>`;
    }).join('')}
        <section class="castle"><b>${window.GUEST ? '' : '온 가족의 '}성${lamps(c, CASTLE.length)}</b><small>${window.GUEST ? '' : '가족이 '}모험에서 가져온 보석이 저절로 쌓여요. 마을을 고치는 데 쓴 것도 세요.${goal ? `<br><em>${num(goal)}개가 되면: ${CASTLE_UP[c]}</em>` : ''}</small>
        <div class="bar" role="img" aria-label="보석 ${num(me.castle.sum)}개"><i style="width:${goal ? clamp((me.castle.sum - from) / (goal - from) * 100, 3, 100) : 100}%"></i><span>${num(me.castle.sum)}${goal ? ` / ${num(goal)}` : ''}</span></div></section>
        <button type="button" class="btn" data-do="close">닫기</button>`);
}
function book() {
    const lock_ = k => { const [h, l] = OPENS[k]; return `${HOME[h].n}을 ${l}단계까지 고치면 나와요`; };
    const row = k => opened(k, me.home) ? `<li><span>${img(k)}</span><p><b>${THING[k].n}</b>${THING[k].d}</p></li>` : `<li class="shut"><span>${img(k)}</span><p><b>아직 몰라요</b>${lock_(k)}</p></li>`;
    const of = t => Object.keys(THING).filter(k => THING[k].t === t).map(row).join('');
    card('book', `<h2>물건 도감</h2><h3>붙이면 새 무기가 돼요</h3><ul class="mix">${MIX.map(([a, b, r]) => { const open = opened(a, me.home) && opened(b, me.home); return `<li class="${open ? '' : 'shut'}"><span>${img(a)}</span>+<span>${img(b)}</span>=<span>${img(r)}</span><p><b>${open ? THING[r].n : '아직 몰라요'}</b>${open ? THING[r].d : `${THING[a].n}을 찾아야 해요`}</p></li>`; }).join('')}</ul>
        <p class="tip">같은 물건 둘을 붙이면 별이 하나 붙어요. 별은 둘까지예요.</p><h3>무기</h3><ul>${of('arm')}</ul><h3>대장의 유물</h3><p class="tip">대장을 이기면 셋 가운데 하나를 골라요.</p><ul>${Object.keys(RELIC).filter(k => !RELIC[k].hide).map(k => `<li><span>${img(k)}</span><p><b>${RELIC[k].n}</b>${RELIC[k].d}</p></li>`).join('')}</ul><h3>갈림길에서 만나는 곳</h3><ul>${[['shop', '이번 모험에서 모은 보석으로 물건을 사요. 쓴 만큼 마을로 가져갈 보석이 줄어요'], ['forge', '물건 하나에 별을 하나 붙여 줘요'], ['spring', '하트를 모두 채우거나 하트를 하나 늘려요'], ['elite', '크고 튼튼한 괴물이 나와요. 이기면 별 붙은 전리품을 줘요']].map(([k, d]) => `<li><span>${img(KIND[k][0])}</span><p><b>${KIND[k][1]}</b>${d}</p></li>`).join('')}</ul><h3>숫돌과 룬</h3><ul>${of('rune')}</ul><h3>도움 물건</h3><ul>${of('gear')}</ul><button type="button" class="btn" data-do="close">닫기</button>`);
}
function ranks() {
    const { rows, last } = me.week;
    card('rank', `<h2>이번 주 ${window.GUEST ? '내 기록' : '가족 순위'}</h2>${rows.length ? `<ol>${rows.map((r, i) => `<li class="${r.me ? 'me' : ''}"><b>${i + 1}</b><img src="${file('f-' + r.who)}" alt=""><p><b>${esc(r.name)}</b>${r.depth > 1 ? `깊이 ${r.depth}, ` : ''}${r.place}</p><strong>${num(r.score)}</strong></li>`).join('')}</ol>` : `<p>${online ? window.GUEST ? '이번 주에는 아직 떠나지 않았어요.' : '아직 아무도 떠나지 않았어요. 먼저 떠나 보세요.' : '서버에 닿지 않아 순위를 볼 수 없어요.'}</p>`}
        ${last && !window.GUEST ? `<p>지난주 1위는 ${esc(last.name)}, ${num(last.score)}점이었어요.</p>` : ''}${me.best ? `<p>내 최고 점수는 ${num(me.best.score)}점이에요.</p>` : ''}<small>월요일마다 새로 시작해요.</small><button type="button" class="btn" data-do="close">닫기</button>`);
}
/* 마을 그림. 집 자리는 그림에 대한 비율(ART.town)로 잡음 */
const town = {
    fit() {
        const P = $('panel'), head = live ? 0 : $('site-top').offsetHeight / unit;
        const W = this.W = VW - (wide ? Math.ceil(P.offsetWidth / unit) : 0), H = this.H = VH - (wide ? 0 : Math.ceil(P.offsetHeight / unit) - 24), T = this.T = ART.town[wide ? 'l' : 'p'], y0 = head * .5;
        this.s = Math.max(W / T.w, (H - y0) / T.h);
        this.x = (W - T.w * this.s) / 2;
        this.y = Math.max(H - T.h * this.s, y0 + Math.min(0, H - y0 - T.h * this.s) * T.top);
        this.y = Math.min(this.y, y0);
        this.z = clamp(Math.min(W / 390, H / 470), .6, 1.5);
        const mid = this.y + T.h * this.s * .5;                          // 아래가 판에 가리면 언덕 위의 것들을 그만큼 위로 모음
        this.squash = Math.min(1, (H - 34 - mid) / (T.h * this.s * (Math.max(...Object.values(T.at).map(p => p[1])) - .5)));
    },
    pic() {
        const f = this.T.pic[castleAt(me.castle.sum)];
        if (ROOMPIC[f] === undefined) wantRoom([f]);
        return ROOMPIC[f];
    },
    draw(c) {
        cast.need(chosen());
        const { T, W, z, s } = this, t = clock, m = this.pic(), at = ([x, y]) => [this.x + T.w * s * x, this.y + T.h * s * (.5 + (y - .5) * this.squash)];
        c.setTransform(RS, 0, 0, RS, 0, 0);
        const sky = c.createLinearGradient(0, 0, 0, VH);
        sky.addColorStop(0, '#2f9df4'); sky.addColorStop(.4, '#bfe9ff'); sky.addColorStop(.5, '#7ecb4e'); sky.addColorStop(1, '#5fb53c');
        c.fillStyle = sky;
        c.fillRect(0, 0, VW, VH);
        if (!m) return;
        c.imageSmoothingQuality = 'high';
        c.drawImage(m, this.x, this.y, T.w * s, T.h * s);
        const l = Object.keys(HOME).map(k => {
            const [x, y] = at([lerp(T.low[k], T.at[k][0], clamp((this.squash - .15) / .6, 0, 1)), T.at[k][1]]), n = level(k);      // 낮은 화면에서는 옆으로 나란히
            return [y, () => {
                disc(c, x, y - 24 * z, 58 * z, 'rgba(12, 40, 24, .3)', 25 * z);
                put(c, k + n, x, y, { z });
                if (n && k === 'smith') for (let i = 0; i < 4; i++) { const q = (t * .28 + i / 4) % 1; c.globalAlpha = (1 - q) * .75; disc(c, x - 25 * z + Math.sin(q * 5 + i) * 4 + q * 7, y - 106 * z - q * 30, (3 + q * 6) * z, '#fff'); }
                c.globalAlpha = 1;
            }];
        });
        /* 고른 주인공이 성까지 난 길을 오르내림. 멀어질수록 작아짐 */
        const P = T.path.map(at), n = P.length - 1, p = t * .16, u = (.5 - Math.cos(p) / 2) * n, i = Math.min(n - 1, Math.floor(u)), rest = Math.abs(Math.sin(p)) < .16;
        const x = lerp(P[i][0], P[i + 1][0], u - i), y = lerp(P[i][1], P[i + 1][1], u - i), k = lerp(.62, 1.4, clamp(u / n, 0, 1)) * z;
        if (!rest) this.side = (P[i + 1][0] - P[i][0]) * Math.sin(p) >= 0 ? 1 : -1;
        l.push([y, () => { c.save(); c.translate(x, y); c.scale(k, k); disc(c, 0, 1, 13, 'rgba(12, 40, 24, .34)', 4.4); hero(c, chosen(), 0, 0, rest ? 'idle' : 'walk', rest ? t : t * 9.5, sideAn(this.side !== -1), HERO[chosen()].arm, { rs: RS * k }); c.restore(); }]);
        l.sort((a, b) => a[0] - b[0]);
        for (const o of l) o[1]();
        for (let i = 0; i < 9; i++) {      // 반딧불
            const X = W * (.06 + i * .11) + Math.sin(t * .5 + i * 2) * 16, Y = this.y + T.h * s * (.46 + i * .37 % .36) + Math.sin(t * .9 + i) * 9, f = .5 + Math.sin(t * 1.8 + i * 1.7) * .5;
            glow(c, X, Y, 9 * z, '#ffe27a', f * .8); disc(c, X, Y, 1.2 * z, `rgba(255, 250, 205, ${f})`);
        }
    },
};

/* ───────── 단추 ───────── */
const DO = {
    begin, close: shut, on: shut,
    resume() { if (saved) { const r = saved; enter({ ...r, seq: r.seq }); } },
    anew() { card('ask', '<h2>새로 떠날까요?</h2><p>하던 모험은 여기까지로 하고, 모은 보석을 받아요.</p><button type="button" class="btn hot" data-do="yes">새로 떠나기</button><button type="button" class="btn" data-do="close">그대로 두기</button>'); },
    async yes(b) {
        b.disabled = true;
        if (saved) giveUp(saved);
        saved = null;
        me.run = null;
        await Promise.race([flush().catch(() => null), new Promise(r => setTimeout(r, 2500))]);      // 모은 보석과 새로 열린 것을 받고 나서
        begin();
    },
    up() { store.set('depth', Math.max(1, Math.min(store.get('depth', me.depth), me.depth) - 1)); panel(); },
    down() { store.set('depth', Math.min(me.depth, Math.min(store.get('depth', me.depth), me.depth) + 1)); panel(); },
    fix: fixing, book, rank: ranks,
    later() { saved = run && run.data ? run : null; run = null; home(); },
    sort() { shut(); play.bag(null); }, rest() { keep(true); paused(); }, pass() { shut(); play.pass(); },
    town() { home(); connect(); if (canFix()) fixing(); },
    again() { home(); if (saved) return; begin(); },
    mute() { quiet = !quiet; store.set('mute', quiet); audio(); if (out) out.gain.value = quiet ? 0 : 1; paused(); ov.querySelector('[data-do=mute]').focus({ preventScroll: true }); },
    tune() { still = !still; store.set('still', still); paused(); ov.querySelector('[data-do=tune]').focus({ preventScroll: true }); },
};
async function repair(k, b) {
    b.disabled = true;
    try { learn(await call({ action: 'fix', key: k, level: me.home[k] })); SFX.fuse(); buzz(30); }
    catch (e) { SFX.no(); toast(e.status ? e.message : '서버에 닿지 않아 고칠 수 없어요'); }
    panel();
    if (page === 'fix') fixing();
}
document.addEventListener('click', e => {
    const b = e.target.closest('button');
    if (!b || b.disabled) return;
    audio();
    const d = b.dataset;
    if ((d.go || d.relic || d.buy || d.star || d.drink || d.do === 'pass') && performance.now() - shownAt < 220) return;      // 저절로 뜬 화면을 모르고 누른 것
    if (b.dataset.do) { SFX.tap(); DO[b.dataset.do](b); }
    else if (d.relic) { shut(); play.bless(d.relic); }
    else if (d.go) { shut(); play.go(+d.go); }
    else if (d.buy) { shut(); play.buy(+d.buy); }
    else if (d.star) { shut(); play.temper(+d.star); }
    else if (d.drink) { shut(); play.drink(d.drink); }
    else if (b.dataset.fix) repair(b.dataset.fix, b);
    else if (b.dataset.who) {
        const H = HERO[b.dataset.who];
        if (H.need > me.bosses) { SFX.no(); toast(H.how); return; }
        store.set('hero', b.dataset.who);
        SFX.take();
        toast(`${H.d}. 필살기는 ${ULT[b.dataset.who].n}`, 3200);
        panel();
    }
});
$('stop').onclick = () => { SFX.tap(); pause(); };
$('bagb').onclick = () => play.peek();
$('roll').onpointerdown = e => { e.preventDefault(); play.dash(); };
$('roll').onclick = e => { if (!e.detail) play.dash(); };
$('ult').onpointerdown = e => { e.preventDefault(); play.skill(); };
$('ult').onclick = e => { if (!e.detail) play.skill(); };
fill($('how'), finger ? '화면을 밀면 움직여요.<br>무기는 저절로 나가요.<br>맞기 직전에 구르면 필살기가 크게 차요.' : '방향키나 WASD로 움직이고 스페이스로 굴러요.<br>무기는 저절로 나가고, 필살기는 E로 써요.');
fill($('bagb'), img('bag'));
fill($('roll'), `${img('boots')}구르기`);

/* ───────── 손가락·마우스·자판 ───────── */
const spot = e => { const r = cv.getBoundingClientRect(); return [(e.clientX - r.left) / unit, (e.clientY - r.top) / unit]; };
cv.addEventListener('touchstart', e => { if (live) e.preventDefault(); }, { passive: false });      // 손가락을 휙 뗀 뒤 다음 단추가 한 번 안 눌리는 것을 막음
cv.addEventListener('pointerdown', e => {
    if (!live || e.button) return;
    e.preventDefault();
    audio();
    try { cv.setPointerCapture(e.pointerId); } catch (x) { /* 이미 뗀 손가락 */ }
    play.down(...spot(e), e.pointerId);
});
cv.addEventListener('pointermove', e => { if (live) play.move(...spot(e), e.pointerId); });
for (const n of ['pointerup', 'pointercancel']) cv.addEventListener(n, e => play.up(e.pointerId));
cv.addEventListener('contextmenu', e => e.preventDefault());
const held = {};
addEventListener('keydown', e => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    audio();
    if (e.key === 'Escape') { if (!e.repeat) back(); return; }
    if (pack.open) { if (e.code === 'KeyR') { pack.press(); e.preventDefault(); } return; }
    if (busy() && /^Arrow/.test(e.code) && (ROAD.includes(page) || page === 'gift')) {      // 고르는 화면에서는 방향키로 옮겨 다님
        const l = [...ov.querySelectorAll('button:not(:disabled)')], i = l.indexOf(document.activeElement);
        l[(i + (/Right|Down/.test(e.code) ? 1 : l.length - 1)) % l.length].focus();
        e.preventDefault();
    }
    if (busy() || !live) return;
    held[e.code] = true;
    if (['Space', 'ShiftLeft', 'ShiftRight', 'KeyK'].includes(e.code)) { if (!e.repeat) play.dash(); e.preventDefault(); }
    else if (e.code.startsWith('Arrow')) e.preventDefault();
    else if (e.code === 'KeyE' || e.code === 'KeyJ') { if (!e.repeat) play.skill(); }
    else if (e.code === 'KeyB') play.peek();
    else if (e.code === 'KeyP') pause();
});
addEventListener('keyup', e => { held[e.code] = false; });

/* 뒤로: 덮은 화면 닫기 → 멈춤 → 마을. 마을에서는 false (게임 목록으로) */
function back() {
    if (pack.open) { toast(pack.wares ? '전리품을 고르고 아래 단추를 눌러 주세요' : '아래 단추로 가방을 닫아 주세요'); return true; }
    if (page === 'gift') { toast('유물을 하나 골라 주세요'); return true; }
    if (page === 'pause') { if (live) shut(); return true; }
    if (ROAD.includes(page)) { DO.rest(); return true; }
    if (page === 'over') { DO.town(); return true; }
    if (page) { shut(); return true; }
    if (live) { pause(); return true; }
    return false;
}

/* ───────── 다른 앱·탭으로 가거나 창을 닫을 때 ───────── 멈추고 저장 */
let asleep = false;
function leave() {
    if (live && !play.ended) { keep(true); if (!busy()) paused(); }
    awake(false);
    asleep = true;
    for (const k in held) held[k] = false;
    play.stick = null;
    if (AC) AC.suspend();
}
function wakeUp() {
    if (asleep && live) awake(true);
    asleep = false;
    if (!live && ready && performance.now() - seenAt > 15000) connect();      // 앱은 게임 탭을 열어 둔 채로 두므로 그사이 바뀐 것을 새로 읽음
}
addEventListener('blur', () => { for (const k in held) held[k] = false; play.stick = null; });
addEventListener('pagehide', leave);
document.addEventListener('visibilitychange', () => { if (document.hidden) leave(); else wakeUp(); });
for (const n of ['pointerdown', 'keydown', 'focus', 'pageshow', 'online']) addEventListener(n, wakeUp, true);
if (window.LedgerApp) document.documentElement.classList.add('in-app');
window.appTabHidden = leave;
window.appGesture = () => '';
window.ledgerBack = () => { if (page === 'pause') { DO.later(); return true; } return back(); };

/* ───────── 돌리기 ───────── */
let last = 0;
let late = 0;      // 이 방의 그림을 기다린 시간
function frame(now) {
    requestAnimationFrame(frame);
    if (document.hidden || asleep) return;
    const gap = (now - last) / 1000, dt = Math.min(.034, gap || 0);
    last = now;
    clock += dt;
    if (live) {
        const ok = play.ready();
        if (!busy()) { if (ok) play.step(dt); fx.step(dt); if (ok && gap < .5) adapt(gap); }
        if (!pack.open) play.draw(g);
        late = ok ? 0 : late + dt;
        if (late > .35) { g.setTransform(RS, 0, 0, RS, 0, 0); say(g, '그림을 받는 중…', VW / 2, VH / 2, 15, '#fff'); }      // 느린 길에서만 보임
    } else town.draw(g);
    music();
}
tune('home');
panel();
fit();
loaded.then(() => {
    document.body.classList.add('ready');
    requestAnimationFrame(frame);
    wantRoom(roomPic('forest', { w: clamp(VW - 44, 410, 560), h: clamp(VH - WALL - 200, 290, 540) }));      // 첫 방 그림을 미리
});
connect();
new ResizeObserver(() => { if (stage.clientWidth !== seen.w || stage.clientHeight !== seen.h) fit(); }).observe(stage);
new ResizeObserver(() => { if (!live) town.fit(); }).observe($('panel'));
new ResizeObserver(() => { stage.style.setProperty('--nav', $('site-top').offsetHeight + 'px'); if (!live) town.fit(); }).observe($('site-top'));
