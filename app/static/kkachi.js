// 까치네 과일청: 화면·소리·조작·저장. 규칙은 kkachi-sim.js, 그림은 kkachi-art.js, 그리기는 kkachi-draw.js
// - 담던 병·기록·가족 선반은 계정에 둠 (/api/games/kkachi, 서버 kkachi.py). 담던 병은 이 기기에도 사본을 두어 연결이 끊겨도 잃지 않음
// - YeYe홈 앱: 다른 탭으로 옮기면 window.appTabHidden, 뒤로가기는 window.ledgerBack이 불림. 끌어내려 새로고침은 window.appGesture로 막음
'use strict';

/* ───────── 이 기기에 두는 것: 소리·음악 끔, 담던 병 사본, 아직 못 보낸 결과, 최고 점수 사본 ───────── */
const store = {
    get(k, d = null) { try { return JSON.parse(localStorage.getItem('kkachi-' + k)) ?? d; } catch (e) { return d; } },
    set(k, v) { try { if (v === null) localStorage.removeItem('kkachi-' + k); else localStorage.setItem('kkachi-' + k, JSON.stringify(v)); } catch (e) { /* 저장이 막힌 곳에서는 그냥 넘어감 */ } },
};
const app = $('app'), stage = $('stage'), ov = $('ov');
const TOUCH = /Android|iPhone|iPad/.test(navigator.userAgent) || (/Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1);     // 휴대폰·태블릿 (아이패드는 맥이라고 알림). 터치되는 PC는 키보드 안내를 봄
let page = '';               // home · play · pause · ask · end(끝난 뒤 잠깐) · over
let demo = true;             // 처음 화면에서 까치가 혼자 담는 중
let falling = null;          // 방금 떨어뜨린 과일 (다른 과일이 쳐다봄)

/* ───────── 소리 (화면을 한 번 누른 뒤부터, 모두 합성음) ───────── */
let AC = null, out = null, noise = null, quiet = store.get('mute', false), still = store.get('still', false);     // 소리 장치, 전체 크기, 잡음 한 토막, 소리 끔, 음악 끔
function audio() {
    if (AC) { if (AC.state === 'suspended') AC.resume(); return; }
    try {
        AC = new (window.AudioContext || window.webkitAudioContext)();
        out = AC.createGain();
        out.gain.value = quiet ? 0 : 1;
        out.connect(AC.createDynamicsCompressor()).connect(AC.destination);
        noise = AC.createBuffer(1, AC.sampleRate * .5, AC.sampleRate);
        const d = noise.getChannelData(0);
        for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
    } catch (e) { AC = null; }
}
/* 높이 f에서 to까지 d초 동안 나는 음 */
function tone(f, d, type, v, to = f, at = 0) {
    const t = AC.currentTime + at, o = AC.createOscillator(), g = AC.createGain();
    o.type = type;
    o.frequency.setValueAtTime(f, t);
    if (to !== f) o.frequency.exponentialRampToValueAtTime(to, t + d);
    g.gain.setValueAtTime(.0001, t);
    g.gain.linearRampToValueAtTime(v, t + .005);
    g.gain.exponentialRampToValueAtTime(.0005, t + d);
    o.connect(g).connect(out);
    o.start(t);
    o.stop(t + d + .03);
}
/* 쉭 하는 잡음 */
function hiss(d, f, v, to = f, at = 0) {
    const t = AC.currentTime + at, s = AC.createBufferSource(), b = AC.createBiquadFilter(), g = AC.createGain();
    s.buffer = noise;
    b.type = 'bandpass';
    b.Q.value = 1.1;
    b.frequency.setValueAtTime(f, t);
    b.frequency.exponentialRampToValueAtTime(to, t + d);
    g.gain.setValueAtTime(v, t);
    g.gain.exponentialRampToValueAtTime(.0005, t + d);
    s.connect(b).connect(g).connect(out);
    s.start(t, Math.random() * .2, d + .03);
}
const key = m => 440 * 2 ** ((m - 69) / 12);     // 미디 번호 → 높이
const FIVE = [0, 2, 4, 7, 9], scale = n => 60 + FIVE[n % 5] + 12 * (n / 5 | 0);     // 다섯 음 음계
const heard = {};            // 소리마다 마지막으로 난 시각
const SOUND = {
    drop() { tone(520, .09, 'sine', .1, 300); },
    hit(l, v) { const p = Math.min(1, v / 900); tone(300 - l * 19, .07 + l * .008, 'sine', .05 + .16 * p, (300 - l * 19) * .55); hiss(.03, 1500 - l * 90, .05 * p); },     // 클수록 낮고 묵직하게
    merge(l, n) { const m = scale(n + 3); tone(key(m), .17, 'triangle', .15); tone(key(m + 12), .1, 'sine', .07, undefined, .02); tone(190 - l * 9, .11, 'sine', .2, 420 - l * 22); hiss(.07, 1300, .09, 2600); if (l > 6) tone(key(m - 24), .4, 'triangle', .2); },     // 이어질수록 한 음씩 올라감
    big() { [0, 2, 4, 5, 7].forEach((k, i) => tone(key(scale(k + 5)), .5, 'triangle', .12, undefined, i * .075)); },
    call() { for (let i = 0; i < 4; i++) { hiss(.045, 2300, .2, 1700, i * .075); tone(980, .045, 'square', .025, 700, i * .075); } },     // 깍깍
    shake() { for (let i = 0; i < 6; i++) hiss(.09, i % 2 ? 900 : 1500, .12, 600, i * .15); },
    warn() { tone(330, .1, 'square', .035); tone(330, .1, 'square', .035, undefined, .15); },
    over() { [9, 7, 5, 3].forEach((k, i) => tone(key(scale(k)), .45, 'triangle', .14, undefined, i * .17)); },
    lid() { tone(170, .16, 'sine', .35, 70); hiss(.08, 700, .2, 300); },
    pick() { tone(key(76), .1, 'triangle', .1); },
};
const GAP = { hit: .035, warn: .75 };     // 같은 소리가 겹쳐 시끄럽지 않게 둔 사이 (초)
function sound(k, ...a) {
    if (!AC || quiet || demo) return;
    const now = AC.currentTime;
    if (now - (heard[k] ?? -9) < (GAP[k] || 0)) return;
    heard[k] = now;
    SOUND[k](...a);
}
/* 배경 음악: 줄을 뜯는 소리로 느긋한 다섯 음 가락. 네 마디가 돌고, 가끔 쉼 */
const TUNE = [[0, 4, 7, 4, 5, 4, 2, 4], [2, 5, 7, 5, 9, 7, 5, 4], [0, 4, 5, 7, 5, 4, 2, 0], [2, 4, 2, 0, 2, -1, 0, -1]], ROOT = [0, 3, 4, 0];
let beat = 0, note = 0;
function music() {
    if (!AC || quiet || still || AC.state !== 'running') return;
    if (beat < AC.currentTime) beat = AC.currentTime + .1;
    while (beat < AC.currentTime + .2) {
        const bar = (note >> 3) % 4, i = note & 7, at = beat - AC.currentTime, m = TUNE[bar][i];
        if (i % 4 === 0) tone(key(scale(ROOT[bar]) - 12), .9, 'triangle', .07, undefined, at);
        if (m >= 0 && !((note >> 5) % 3 === 2 && i % 2)) { tone(key(scale(m) + 12), .55, 'triangle', .035, undefined, at); tone(key(scale(m) + 24), .2, 'sine', .015, undefined, at); }
        note++;
        beat += i % 2 ? .2 : .3;
    }
}
const buzz = ms => { if (TOUCH && !demo) try { navigator.vibrate?.(ms); } catch (e) { /* 진동이 없는 기기 */ } };

/* ───────── 계정에 저장 ───────── */
const API = '/api/games/kkachi';
let me = null;               // 서버가 준 내 상태 {me 회원 번호, run, best, plays, week}. 닿지 않으면 null
let ready = false;           // 처음 읽기가 끝났는지
let run = null;              // 지금 담는 병 {id 병 번호, seq 저장할 때마다 커지는 순번, data 담은 내용}
let held = null;             // 이어서 담을 수 있는 병 (모양은 run과 같음)
let sentAt = 0;              // 서버에 보낸 때
async function call(body) {
    const res = await fetch(API, body
        ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), keepalive: true }     // keepalive: 창을 닫아도 마저 보냄
        : { cache: 'no-store', signal: AbortSignal.timeout?.(8000) });
    const data = await res.json();
    if (!res.ok) throw Object.assign(new Error(data.message || ''), { status: res.status });
    return data;
}
const who = () => me ? me.me : store.get('who', 0);
const best = () => { const b = store.get('best'); return Math.max(me ? me.best : 0, b && b.who === who() ? b.score : 0); };
/* 끝난 병의 결과를 줄에 세우고 차례로 보냄. 닿지 않으면 줄에 남겨 두었다가 다음에 다시 (서버는 같은 병을 한 번만 셈) */
function queue(id, result) {
    store.set('unsent', [...store.get('unsent', []), { who: who(), id, result }].slice(-20));
    if (result.score > best()) store.set('best', { who: who(), score: result.score });
}
async function flush() {
    let got = null;
    for (const x of store.get('unsent', [])) {
        if (me && x.who && x.who !== me.me) continue;     // 같은 기기를 쓰는 다른 가족의 것
        try { got = me = await call({ action: 'finish', run: x.id, result: x.result }); } catch (e) { if (e.status !== 400) throw e; }
        store.set('unsent', store.get('unsent', []).filter(y => y.id !== x.id));
    }
    return got;
}
/* 담던 병 두기: 이 기기에는 한 알 떨어뜨릴 때마다, 서버에는 15초마다. now면 둘 다 바로 */
function keep(now = false) {
    if (!run || demo || G.mode !== 'play' || !G.drops) return;
    run.data = pack();
    run.seq++;
    store.set('run', { who: who(), ...run });
    if (now || performance.now() - sentAt > 15000) send(run);
}
async function send({ id, seq, data }) {
    sentAt = performance.now();
    try {
        const got = await call({ action: 'save', run: id, seq, data });
        if (got.stale) elsewhere(id, got.state);
    } catch (e) { /* 이 기기에 사본이 있으니 다음에 다시 보냄 */ }
}
const usable = r => r && fits(r.data) ? r : null;     // 이어서 담을 수 있는 것만
/* 서버에 더 새로운 것이 있음: 다른 기기에서 그 병을 더 담았거나 끝냄 */
function elsewhere(id, state) {
    const mine = [run, held].find(r => r && r.id === id), there = state.run;
    if (!mine || (there && there.id === id && there.seq <= mine.seq)) return;     // 내가 보낸 것끼리 순서가 바뀌었을 뿐
    me = state;
    held = usable(there);
    store.set('run', null);
    notice = held ? '다른 기기에서 더 담은 병이 있어요' : '이 병은 다른 기기에서 다 담았어요';
    home();
}
/* 처음 열 때와 처음 화면으로 돌아왔을 때: 서버 상태를 읽고, 이 기기에 남은 것(못 보낸 결과와 저장)부터 맞춤 */
let seenAt = 0;
async function connect() {
    seenAt = performance.now();
    const before = held;
    try {
        me = await call();
        await flush();
        if (run) {     // 기다리는 사이에 이어서 담기 시작함: 다른 기기에서 더 담았거나 끝낸 병인지만 봄
            if (before && run.id === before.id) elsewhere(run.id, me);
            return;
        }
        const mine = store.get('run');
        if (mine && (!mine.who || mine.who === me.me)) {
            const there = me.run;
            if (there && there.id !== mine.id) {     // 그사이 다른 기기에서 새 병을 시작함: 이 기기의 병은 여기까지로 기록함
                giveUp(mine);
                await flush();
            } else if (!there || there.seq < mine.seq) {
                const got = await call({ action: 'save', run: mine.id, seq: mine.seq, data: mine.data });
                me = got.stale ? got.state : { ...me, run: mine };
            }
            store.set('run', null);
        }
        store.set('who', me.me);
        held = usable(me.run);
    } catch (e) {
        if (e.status === 401) { location.reload(); return; }     // 로그인이 풀림: 서버가 로그인 창으로 보냄
        if (run) return;
        held = usable(store.get('run')) || usable(me && me.run);
    }
    ready = true;
    if (page === 'home') home();
}
/* 지금 판에 있는 병을 여기까지로 하고 결과를 줄에 세움 (한 번도 못 합쳤으면 기록할 것이 없음) */
function seal(id) {
    if (G.score) queue(id, result());
    store.set('run', null);
}
/* 이어서 담지 않을 병 */
function giveUp(r) {
    if (unpack(r.data)) seal(r.id);
    showcase();
}

/* ───────── 화면 맞추기 ───────── 까치가 날 자리(위)와 바닥 두께까지 셈해 병이 들어갈 자리를 정함 */
const HEAD = 158, WING = 190, FOOT = 22;     // WING: 큰 과일을 물고 날개를 폈을 때까지. 위에 점수 줄이 있는 세로 화면은 날개가 그쪽으로 조금 나가도 되어 HEAD
const wideNow = () => view.w > view.h * 1.15;
const roof = () => $('site-top').offsetHeight;     // 위쪽 바 (하는 동안과 앱에서는 0)
function fit(x, y, w, h, head, low) {     // 이 네모 안에 병을 놓음. low면 아래에 붙임
    const s = Math.max(.2, Math.min((w - 12) / (W + 26), h / (head + H + FOOT), 1.5));
    return { s, x: x + (w - W * s) / 2, y: (low ? y + h - (H + FOOT) * s : y + (h - (head + H + FOOT) * s) / 2 + head * s) };
}
function spotPlay() {
    const top = $('hud').offsetTop;     // 화면 위의 파인 곳
    return wideNow() ? fit(0, 6, view.w, view.h - 12, WING) : fit(0, top + 34, view.w, view.h - top - 34 - $('foot').offsetHeight, HEAD, true);
}
function spotHome() {
    const t = $('title')?.getBoundingClientRect(), p = $('panel')?.getBoundingClientRect();
    if (!t) return spotPlay();
    if (wideNow()) return fit(t.right, roof() + 6, view.w - t.right, view.h - roof() - 12, WING);
    return fit(0, t.bottom, view.w, p.top - t.bottom - 6, WING);
}
const spot = () => page === 'home' ? spotHome() : spotPlay();
function measure() { view.w = stage.clientWidth; view.h = stage.clientHeight; view.d = Math.min(window.devicePixelRatio || 1, 2.5); }
function resize() {
    measure();
    if (!view.w || !view.h) return;
    cv.width = Math.round(view.w * view.d);
    cv.height = Math.round(view.h * view.d);
    if (page === 'home') home();     // 넓은 화면과 좁은 화면은 제목이 다름
    Object.assign(view, spot());
    want = null;
    bakeAll(Math.max(spotPlay().s, view.s) * view.d);
    back = scene(view);
    backWas = null;
    fade = 1;
}
/* 처음 화면 ↔ 하는 화면: 병이 스르르 커지고 풍경은 겹쳐 바뀜 */
function glide() {
    if (!back) return;
    want = spot();
    backWas = back;
    back = scene(want);
    fade = 0;
}
/* 처음 화면의 판이 길어지거나 짧아졌으면 병을 옮김 */
function settle() {
    if (page !== 'home' || !back) return;
    const now = want || view, to = spotHome();
    if (Math.abs(to.x - now.x) + Math.abs(to.y - now.y) > 2) glide();
}

/* ───────── 위에 보이는 것 ───────── */
const esc = s => String(s).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const num = n => Math.round(n).toLocaleString('ko-KR');
const each = (...list) => list.map(t => `<i class="one">${t}</i>`).join(' ');     // 줄이 넘치면 문장 사이에서 바뀌게
const pic = (l, size, mood) => `<img src="${icon(l, size, mood)}" alt="">`;
let shown = 0, was = {};     // 올라가는 중인 점수, 지금 써 둔 글자
const text = (id, v) => { if (was[id] !== v) { was[id] = v; $(id).textContent = v; } };
function hud() {
    if (demo) return;
    if (shown !== G.score) shown = Math.abs(G.score - shown) < 2 ? G.score : shown + (G.score - shown) * .22;
    text('score', num(shown));
    text('best', `최고 ${num(Math.max(was.top, G.score))}`);
    if (was.next !== G.next) { was.next = G.next; $('next').src = icon(G.next, 120); $('next').alt = FRUIT[G.next].n; }
    if (was.shakes !== G.shakes) { was.shakes = G.shakes; $('shake').disabled = !G.shakes; $('shakes').textContent = G.shakes; $('shake').setAttribute('aria-label', G.shakes ? `병 흔들기, ${G.shakes}번 남음` : '병 흔들기를 다 썼어요'); }
    if (was.big !== G.big) { was.big = G.big; [...$('order').children].forEach((li, l) => li.classList.toggle('got', l < ODDS.length || l <= G.big)); }
}
let hintT = 0;
function hint(t, sec = 4) {
    $('hint').textContent = t;
    $('hint').classList.toggle('on', !!t);
    clearTimeout(hintT);
    if (t) hintT = setTimeout(() => $('hint').classList.remove('on'), sec * 1000);
}

/* 판에서 일어난 일을 그림과 소리로 */
function happen(e) {
    if (e.e === 'hit') {
        for (const f of [e.a, e.b]) if (f) {
            if (e.v > 220) { f.jt = clockT; f.jq = Math.min(.13, e.v / 9000 + .02); f.ja = Math.atan2(e.ny, e.nx); }
            f.woke = clockT;
        }
        if (e.b === falling || e.a === falling || e.v > 260) sound('hit', (e.a && e.a.l > e.b.l ? e.a : e.b).l, e.v);
    } else if (e.e === 'merge') {
        const { l, x, y, f, chain } = e, r = FRUIT[Math.min(l, TOP)].r;
        splash(x, y, l, 9 + l * 2, r * .86);
        pop(x, y - r * .2, `+${num(e.gain)}`, 20 + Math.min(l, 10) * 2.6, '#fff', 1);
        if (chain > 1) pop(W / 2, 40, `${chain}번 연달아!`, 26 + Math.min(chain, 8) * 3, '#ffd83d', 1.1, 'chain');
        if (f) { f.joy = clockT + 1; f.woke = clockT; f.px = f.x; f.py = f.y; f.pa = f.a; }
        sound('merge', l, chain);
        buzz(l > 6 ? 30 : 9);
        if (l > 6 || chain > 3) feel('joy', 1.1);
        if (l === TOP) { sound('big'); sound('call'); pop(W / 2, 110, '수박이다!', 50, '#ff6a5c', 1.7); slow = .7; }
        if (l > TOP) { sound('big'); splash(W / 2, y, 5, 60, 90); splash(W / 2, y, 8, 40, 60); pop(W / 2, 110, '화채 완성!', 54, '#ff6a5c', 2); slow = .8; }
        if (!demo && G.merges === 1 && !store.get('knew')) { store.set('knew', true); hint('합쳐졌어요! 수박까지 키워 보세요'); }
    } else if (e.e === 'over') {
        if (demo) showcase();
        else finish();
    }
}

/* ───────── 처음 화면 ───────── */
/* 뒤에서 까치가 혼자 담고 있는 병: [종류, x, y, 각도] */
const START = [[8, 196.8, 448, -2.64], [6, 321, 466.6, -1.11], [7, 63.2, 457.9, -1.41], [0, 263.4, 505, -1.57], [0, 321.1, 398.1, .51], [3, 368, 395.3, .43], [2, 374, 337.6, -.26], [6, 273.6, 348.8, .34], [1, 336.6, 310.9, -.13], [1, 380, 292.1, .57], [4, 116.3, 373.1, -3.38], [3, 32, 369.3, -1.47], [2, 71.8, 327.1, .13], [0, 218.9, 307.6, -.82]];
let plan = null;             // 떨어뜨릴 곳과 때
function showcase() {
    reset(Math.random() * 2 ** 31);
    for (const [l, x, y, a] of START) Object.assign(add(l, x, y), { a, t: 1 });
    fresh();
}
/* 같은 과일 위를 고르고, 없으면 낮은 곳을 고름 */
function helper() {
    const l = G.now;
    let top = -1e9, best = W / 2;
    for (let i = 0; i <= 26; i++) {
        const x = inside(i / 26 * W, l), { y, on } = landing(x, l);
        let v = y / H * 40 + Math.random() * 3 - x / W * (l > 2 ? 7 : -5);
        if (on) v += on.l === l ? 60 : on.l === l + 1 ? 12 : on.l < l ? -9 * (l - on.l) : 0;
        if (v > top) { top = v; best = x; }
    }
    return best;
}
function alone(dt) {
    if (G.wait > 0) return;
    if (!plan) plan = { x: helper(), at: clockT + .5 + Math.random() * .35 };
    aim += (plan.x - aim) * (1 - Math.exp(-9 * dt));
    if (clockT > plan.at) { falling = drop(plan.x); plan = null; if (G.danger > 1 || G.drops > 230) showcase(); }
}
/* 새로 연 병: 그림에 딸린 것들을 비움 */
function fresh() {
    for (const f of fs) { f.px = f.x; f.py = f.y; f.pa = f.a; f.woke = clockT - f.id % 9; }
    bits = [];
    rings = [];
    pops = [];
    falling = plan = null;
    queued = false;
    was = { top: best() };
    shown = G.score;
    aim = bird.x = Math.min(W - 60, Math.max(60, bird.x));
}
/* 손으로 그린 제목: '일'의 ㅇ은 귤, '청'의 ㅇ은 자른 수박. 세로 화면은 한 줄, 넓은 화면은 두 줄 */
function logo() {
    const one = !wideNow(), a = one ? '' : 'translate(34 0) scale(.78)', b = one ? 'translate(354 0)' : 'translate(0 92)';
    return $('logo').innerHTML.replace('BOX', one ? '-14 -13 676 128' : '-8 -10 324 206').replace('AAA', a).replaceAll('BBB', b);
}
const url = v => v.toDataURL('image/png');
const jars = {};             // 선반에 놓인 병 그림
const jarOf = list => jars[JSON.stringify(list)] ||= url(jarPic(list, 92));
/* 이번 주 가족 선반: 저마다 가장 잘 담은 병. 넷까지 놓고, 내가 그 밖이면 셋과 나 */
function shelf() {
    const title = '<h3>이번 주 가족 선반<small>일요일 밤까지</small></h3>', say = t => `<section class="shelf">${title}<p>${t}</p></section>`;
    if (!ready) return say('불러오는 중이에요');
    if (!me) return say('지금은 서버에 닿지 않아요. 기록은 이 기기에 두었다가 연결되면 올릴게요.');
    const { rows, last } = me.week, list = rows.map((r, i) => ({ ...r, at: i + 1 }));
    if (!list.some(r => r.me)) list.push({ me: true });
    const mine = list.findIndex(r => r.me), few = mine > 3 ? [...list.slice(0, 3), list[mine]] : list.slice(0, 4);
    const jar = r => `<li class="${r.me ? 'me' : ''}">${r.at ? `<img src="${jarOf(r.jar)}" alt="">` : `<span class="none">${pic(0, 60, 'sleep')}</span>`}<b>${r.at ? `${r.at}위 ` : ''}${r.me ? '나' : esc(r.name)}</b><span>${r.at ? `${num(r.score)}점` : '아직 없어요'}</span></li>`;
    return `<section class="shelf">${title}<ol style="--n:${few.length}">${few.map(jar).join('')}</ol>${last ? `<p>지난주 1등은 ${esc(last.name)}, ${num(last.score)}점</p>` : ''}</section>`;
}
let front = '';              // 지금 그려 둔 처음 화면
let notice = '';             // 처음 화면에 한 번 보여 줄 말
function home() {
    run = null;
    if (!demo || !fs.length) { demo = true; showcase(); }
    const d = held && held.data;
    const html = `<header id="title"><a class="to-list" href="/games/">‹ 게임</a>${logo()}<p>같은 과일끼리 닿으면 더 큰 과일이 돼요</p></header>
        <div id="panel">${notice ? `<p class="word">${notice}</p>` : ''}
        ${!ready ? '<button type="button" class="main" disabled>불러오는 중</button>'
        : d ? `<button type="button" class="main" data-do="resume">이어서 담기<small>${num(d.score)}점, 가장 큰 과일은 ${FRUIT[Math.max(d.big, ...d.f.map(f => f[0]))].n}</small></button><button type="button" data-do="anew">새로 시작</button>`
            : '<button type="button" class="main" data-do="begin">시작하기</button>'}
        ${shelf()}</div>`;
    if (page === 'home' && front === html) return;     // 달라진 것이 없으면 그대로 둠 (누르던 단추가 바뀌지 않게)
    const came = page !== 'home';
    front = html;
    show('home', html);
    notice = '';
    if (came) glide(); else settle();
}

/* ───────── 덮는 화면 ───────── */
function show(name, html) {
    page = name;
    ov.className = name;
    ov.innerHTML = html;
    ov.scrollTop = 0;
    app.classList.toggle('playing', name !== 'home' && name !== 'lost');
    hint('');
    awake(name === 'play');
}
/* 하는 동안 화면이 꺼지지 않게 (브라우저만. 앱은 노래 탭에서만 켜 둘 수 있음) */
let lock = null;
function awake(on) {
    if (!navigator.wakeLock || on === !!lock) return;
    if (on) lock = navigator.wakeLock.request('screen').catch(() => null);
    else { lock.then(l => l && l.release()).catch(() => {}); lock = null; }
}
function enter() {
    audio();
    demo = false;
    show('play', '');
    glide();
    fresh();
    feel('joy', .7);
    sound('call');
}
function begin() {
    run = { id: Date.now().toString(36) + Math.random().toString(36).slice(2, 10), seq: 0, data: null };
    held = null;
    reset(Math.random() * 2 ** 31);
    enter();
    hint(TOUCH ? '손가락으로 자리를 잡고, 떼면 떨어져요' : '마우스로 자리를 잡고 누르세요. 방향키와 스페이스도 돼요', 6);
}
function resume() {
    if (!held) return;
    run = held;
    held = null;
    unpack(run.data);
    enter();
    keep(true);     // 다른 기기에서 더 담았거나 끝낸 병이면 바로 알게
}
function pause() {
    if (page !== 'play') return;
    keep(true);
    paused();
}
function paused() {
    show('pause', `<div class="card"><h2>잠시 멈춤</h2><button type="button" class="main" data-do="go">계속하기</button>
        <div class="two"><button type="button" data-do="mute" aria-pressed="${!quiet}">소리 ${quiet ? '꺼짐' : '켜짐'}</button><button type="button" data-do="tune" aria-pressed="${!still}">음악 ${still ? '꺼짐' : '켜짐'}</button></div>
        <div class="two"><button type="button" data-do="again">새로 시작</button><button type="button" data-do="later">처음 화면</button></div><p>처음 화면으로 나가도 이 병은 그대로 있어요.</p></div>`);
}
/* 순위에 대한 한 줄 */
function standing(score) {
    const rows = me.week.rows, i = rows.findIndex(r => r.me), mine = rows[i], up = rows[i - 1];
    if (!mine) return '기록을 올렸어요';
    if (mine.score > score) return each(`이번 주 가족 <b>${i + 1}위</b>예요.`, `이번 주 내 최고는 ${num(mine.score)}점이에요`);
    return up ? each(`이번 주 가족 <b>${i + 1}위</b>예요.`, `${esc(up.name)}까지 ${num(up.score - mine.score + 1)}점 남았어요`) : '이번 주 가족 <b>1위</b>예요';
}
function finish() {
    const end = result(), before = best(), left = fs.filter(spilt), d = new Date();
    seal(run.id);
    run = null;
    page = 'end';
    awake(false);
    sound('over');
    const sent = flush().then(got => got || Promise.reject()).catch(() => null);
    setTimeout(async () => {
        if (page !== 'end') return;     // 그사이 다른 화면으로 넘어감
        sound('lid');
        show('over', `<div class="card result"><h2>${before && end.score > before ? '최고 기록이에요!' : '병이 가득 찼어요'}</h2><p>${left.length ? '넘친 과일은 까치밥으로 남겨 둘게요.' : '잘 담았어요.'}</p>
            <div class="jar"><img src="${url(jarPic(end.jar, 190, [`${num(end.score)}점`, `까치네 과일청 · ${d.getMonth() + 1}월 ${d.getDate()}일`]))}" alt="다 담은 병, ${num(end.score)}점">${left.length ? `<span class="left">${left.slice(0, 2).map(f => pic(f.l, 96, 'joy')).join('')}</span>` : ''}</div>
            <dl><div><dt>가장 큰 과일</dt><dd>${pic(end.big, 64)}${FRUIT[end.big].n}</dd></div><div><dt>합친 횟수</dt><dd>${num(G.merges)}번</dd></div><div><dt>연달아 합치기</dt><dd>${G.long > 1 ? `${G.long}번까지` : '없음'}</dd></div></dl>
            <p class="word" id="standing">기록을 올리는 중이에요</p>
            <button type="button" class="main" data-do="begin">한 병 더</button><button type="button" data-do="home">처음 화면</button></div>`);
        const box = $('standing'), got = await sent;
        if (got && page === 'over') held = usable(got.run);     // 그사이 다른 기기에서 담기 시작한 병이 있으면 처음 화면에서 이어 담게
        if (box.isConnected) box.innerHTML = !end.score ? '합친 과일이 없어 기록은 남기지 않았어요' : got ? standing(end.score) : each('서버에 닿지 않아요.', '기록은 연결되면 올릴게요');
    }, 1500);
}

/* ───────── 조작 ───────── */
const DO = {
    begin, resume, home,
    reload() { location.reload(); },
    go() { show('play', ''); },
    /* 처음 화면의 새로 시작: 한 번 더 눌러야 */
    anew(b) { if (b.dataset.sure) { giveUp(held); begin(); flush().catch(() => {}); } else { b.dataset.sure = 1; b.innerHTML = '한 번 더 누르면 새로 시작해요<small>담던 병은 지금 점수로 기록에 남겨요</small>'; settle(); } },
    again() { show('ask', '<div class="card"><h2>새로 시작할까요?</h2><p>담던 병은 여기까지로 하고, 지금 점수를 기록에 남겨요.</p><button type="button" class="main" data-do="yes">새로 시작</button><button type="button" data-do="go">계속하기</button></div>'); },
    yes() { seal(run.id); begin(); flush().catch(() => {}); },
    later() { held = run && run.data ? run : null; home(); },
    mute() { quiet = !quiet; store.set('mute', quiet); audio(); if (out) out.gain.value = quiet ? 0 : 1; paused(); ov.querySelector('[data-do=mute]').focus({ preventScroll: true }); },
    tune() { still = !still; store.set('still', still); paused(); ov.querySelector('[data-do=tune]').focus({ preventScroll: true }); },
};
ov.addEventListener('click', e => {
    const b = e.target.closest('button');
    if (!b || !b.dataset.do) return;
    audio();
    sound('pick');
    DO[b.dataset.do](b);
});
$('pause').addEventListener('click', pause);
$('shake').addEventListener('click', e => {
    if (e.detail) $('shake').blur();     // 눌러서 흔든 뒤 스페이스로 떨어뜨릴 수 있게
    if (page !== 'play' || !shake()) return;
    sound('shake');
    buzz(120);
    for (const f of fs) f.woke = clockT;
});
/* 물고 있는 과일을 놓음. 조금 일찍 놓았으면 준비되는 대로 */
let queued = false, finger = null, saveAt = 0;     // finger: 누르고 있는 손가락
function release() {
    if (page !== 'play' || G.mode !== 'play') return;
    if (G.wait > 0) { queued = G.wait < .4; return; }
    bird.x = inside(aim, G.now);
    falling = drop(aim);
    sound('drop');
    hint('');
    saveAt = clockT + .6;
}
const toX = e => Math.min(W, Math.max(0, (e.clientX - cv.getBoundingClientRect().left - view.x) / view.s));
cv.addEventListener('pointerdown', e => {
    if (page !== 'play' || e.button || finger !== null) return;
    e.preventDefault();
    audio();
    finger = e.pointerId;
    aim = toX(e);
    try { cv.setPointerCapture(e.pointerId); } catch (err) { /* 이미 뗀 손가락 */ }
});
cv.addEventListener('pointermove', e => { if (page === 'play' && (finger === e.pointerId || finger === null && e.pointerType === 'mouse')) aim = toX(e); });
cv.addEventListener('pointerup', e => { if (finger !== e.pointerId) return; finger = null; aim = toX(e); release(); });
cv.addEventListener('pointercancel', e => { if (finger === e.pointerId) finger = null; });
cv.addEventListener('contextmenu', e => e.preventDefault());
const keys = new Set(), WAY = { ArrowLeft: -1, KeyA: -1, ArrowRight: 1, KeyD: 1 };
addEventListener('keydown', e => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const c = e.code;
    if (page === 'play') {
        if (WAY[c]) { keys.add(c); e.preventDefault(); }
        else if (e.repeat) return;
        else if (c === 'ArrowDown' || c === 'Space' && document.activeElement?.tagName !== 'BUTTON') { audio(); release(); e.preventDefault(); }
        else if (c === 'KeyS') $('shake').click();
        else if (c === 'KeyP' || c === 'Escape') pause();
    } else if ((page === 'pause' || page === 'ask') && !e.repeat && (c === 'KeyP' || c === 'Escape')) DO.go();
});
addEventListener('keyup', e => keys.delete(e.code));

/* 다른 앱·탭으로 가거나 창을 닫을 때: 멈추고 저장 */
let asleep = false;
function leave() {
    pause();
    awake(false);
    asleep = true;
    keys.clear();
    finger = null;
    if (AC) AC.suspend();
}
/* 돌아왔을 때. 앱은 게임 탭을 열어 둔 채로 두므로 그사이 바뀐 선반과 담던 병을 새로 읽음 */
function wakeUp() {
    asleep = false;
    if (page === 'home' && ready && performance.now() - seenAt > 15000) connect();
}
addEventListener('blur', () => { keys.clear(); finger = null; });
addEventListener('pagehide', leave);
document.addEventListener('visibilitychange', () => { if (document.hidden) leave(); else wakeUp(); });
for (const name of ['pointerdown', 'keydown', 'focus', 'pageshow', 'online']) addEventListener(name, wakeUp, true);
/* YeYe홈 앱 */
if (window.LedgerApp) document.documentElement.classList.add('in-app');
window.appTabHidden = leave;
window.appGesture = () => '';
window.ledgerBack = () => {
    if (page === 'home' || page === 'lost' || !page) return false;     // 게임 목록으로
    if (page === 'play') pause();
    else if (page === 'pause') DO.later();
    else if (page === 'ask') paused();
    else home();
    return true;
};

/* ───────── 돌리기 ───────── 규칙은 늘 1/60초씩, 그림은 화면이 도는 만큼 */
let last = 0, spare = 0, slow = 0, warned = false;     // 앞 장면 시각, 아직 셈하지 않은 시간, 느리게 보여 줄 시간(수박), 넘친다고 알렸는지
function frame(now) {
    requestAnimationFrame(frame);
    if (document.hidden || asleep || !back || now - last < (page === 'home' ? 12 : page === 'play' || page === 'end' ? 0 : 30)) return;     // 덮은 화면 뒤에서는 띄엄띄엄 그림
    const dt = Math.min(.05, (now - last) / 1000), live = page === 'home' || page === 'play';
    last = now;
    if (live) {
        if (demo) alone(dt);
        const way = [...keys].reduce((s, k) => s + WAY[k], 0);
        if (way && !demo) aim = inside(inside(aim, G.now) + Math.sign(way) * 380 * dt, G.now);
        slow = Math.max(0, slow - dt);
        spare += dt * (slow > 0 ? .45 : 1);
        while (spare >= DT) {
            for (const f of fs) { f.px = f.x; f.py = f.y; f.pa = f.a; }
            step();
            for (const f of fs) if (f.px === undefined) { f.px = f.x; f.py = f.y; f.pa = f.a; f.woke = clockT; }
            spare -= DT;
            for (const e of [...events]) happen(e);
        }
        if (queued && G.wait <= 0) { queued = false; release(); }
        if (saveAt && clockT > saveAt) { saveAt = 0; keep(); }
        if (G.danger > .6) { sound('warn'); if (!warned && !demo) { warned = true; hint('넘치려고 해요! 3초가 지나면 끝나요', 3); } } else if (!G.danger) warned = false;
        if (page === 'play') music();
    }
    draw(live ? spare / DT : 1, dt);
    hud();
}
/* 사이트의 밝은·어두운 화면 (nav.js) */
function theme() {
    const now = document.documentElement.classList.contains('theme-dark');
    if (now === dark) return;
    dark = now;
    repaint();
}
const repaint = () => { if (back) back = scene(want || view); };     // 낮밤이 바뀌거나 풍경 그림이 왔을 때
new MutationObserver(theme).observe(document.documentElement, { attributes: true, attributeFilter: ['class'] });

/* 그림을 받은 뒤에 열음. 못 받으면(연결이 끊김) 다시 받을 단추를 보임 */
const lost = () => show('lost', '<div class="card"><h2>그림을 받지 못했어요</h2><p>인터넷 연결을 확인하고 다시 받아 주세요.</p><button type="button" class="main" data-do="reload">다시 받기</button></div>');
theme();
measure();
picture('sheet').then(i => {
    SHEET = i;
    return scenery().wait;
}).then(() => {
    $('order').innerHTML = FRUIT.map((f, l) => `<li style="--n:${l}" title="${f.n}">${pic(l, 96)}</li>`).join('');
    home();
    resize();
    connect();
    new ResizeObserver(() => { if (stage.clientWidth !== view.w || stage.clientHeight !== view.h) resize(); }).observe(stage);
    new ResizeObserver(() => { stage.style.setProperty('--kk-head', roof() + 'px'); settle(); }).observe($('site-top'));     // 위쪽 바 높이만큼 덮는 화면을 내림
    requestAnimationFrame(frame);
}, lost);
