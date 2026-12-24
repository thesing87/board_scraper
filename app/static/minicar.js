// 거실 그랑프리: 조작, 세 바퀴 달리기, 유령 차, 첫 화면과 덮는 화면들, 저장. 값은 minicar-rules.js, 길은 minicar-tracks.js, 그리기는 minicar-view.js, 소리는 minicar-sound.js, 함께 달리기의 연결은 minicar-live.js
// - 동전·차·메달·최고 기록·가족의 유령은 계정에 둠 (/api/games/minicar, 서버 minicar.py). 끝난 판은 보낼 줄에 세워 두어 연결이 끊겨도 잃지 않음
// - YeYe홈 앱: 다른 탭으로 옮기면 window.appTabHidden, 뒤로가기는 window.ledgerBack이 불림. 끌어내려 새로고침은 window.appGesture로 막음
import { CARS, FIRST, LAPS, MEDALS, PACE, PAY, RECORD, TRACKS, TRY, medalOf, sec } from '/minicar-rules.js';
import { HW, N, clamp, ease, lerp, makeTrack, paceOf, wrap } from '/minicar-tracks.js';
import * as VIEW from '/minicar-view.js';
import { sound } from '/minicar-sound.js';
import { WORDS, follow, heard, live, touch as touching } from '/minicar-live.js';

const $ = id => document.getElementById(id), { sin, cos, min, max, abs, PI, hypot, exp, sign, round } = Math, { V3, cam } = VIEW;
const app = $('app'), stage = $('stage'), cv = $('cv'), root = document.documentElement;
const esc = s => String(s).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`), num = n => Number(n).toLocaleString('ko-KR'), icon = k => VIEW.ART('i-' + k);
const finger = matchMedia('(pointer: coarse)').matches;
const store = {
    get(k, d = null) { try { return JSON.parse(localStorage.getItem('minicar-' + k)) ?? d; } catch (e) { return d; } },
    set(k, v) { try { if (v === null) localStorage.removeItem('minicar-' + k); else localStorage.setItem('minicar-' + k, JSON.stringify(v)); } catch (e) { /* 저장이 막힌 곳에서는 그냥 넘어감 */ } },
};
const opt = { music: true, fx: true, help: true, ...store.get('opt', {}) };

/* ───────── 계정 ───────── */
const API = '/api/games/minicar';
const NEW = { me: 0, coins: 0, cars: ['red'], car: 'red', best: [null, null, null, null], medals: [3, 3, 3, 3], open: 1, runs: [0, 0, 0, 0], races: 0, week: { tracks: [[], [], [], []], total: [], last: null } };
let me = { ...NEW, ...store.get('me', {}) }, online = false, seenAt = 0;      // 서버가 준 내 상태. 닿기 전에는 이 기기의 사본
async function call(body, query = '') {
    const res = await fetch(API + query, body
        ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), keepalive: true }      // keepalive: 창을 닫아도 마저 보냄
        : { cache: 'no-store', signal: AbortSignal.timeout?.(8000) });
    const data = await res.json();
    if (!res.ok) throw Object.assign(new Error((data.message || '').replace(/^❌ /, '')), { status: res.status });
    return data;
}
function learn(s) { me = Object.fromEntries(Object.keys(NEW).map(k => [k, s[k] ?? NEW[k]])); online = true; store.set('me', me); return s; }
/* 끝난 판을 줄에 세우고 차례로 보냄. 닿지 않으면 줄에 남겨 두었다가 다음에 다시 (서버는 같은 판을 한 번만 셈) */
function queue(id, result) { store.set('unsent', [...store.get('unsent', []), { who: me.me, id, result }].slice(-12)); }
let sending = Promise.resolve();
const flush = () => sending = sending.catch(() => { /* 앞의 것은 앞에서 다룸 */ }).then(async () => {
    for (const x of store.get('unsent', [])) {
        if (me.me && x.who && x.who !== me.me) continue;                      // 같은 기기를 쓰는 다른 가족의 것
        try { learn(await call({ action: 'finish', run: x.id, result: x.result })); } catch (e) { if (e.status !== 400) throw e; }
        store.set('unsent', store.get('unsent', []).filter(y => y.id !== x.id)); delete family[x.result.track];
    }
});
async function connect() {
    seenAt = performance.now();
    try { learn(await call()); await flush(); } catch (e) {
        if (e.status === 401 && !window.GUEST) { location.reload(); return; }                  // 로그인이 풀림: 서버가 로그인 창으로 보냄
        online = false;
    }
    if (mode !== 'play') { title(); if (['cars', 'rank'].includes(page)) turn(page); if (mode === 'title') dressMine(); }
    seek();
}
let busy = false;
/* 차 고르기·사기: 동전은 서버가 셈하므로 닿을 때만 */
async function choose(key) {
    if (busy) return; busy = true;
    try { await flush(); learn(await call({ action: 'choose', key })); sound.coin(); dressMine(); } catch (e) { toast(e.status ? e.message : '연결되지 않아 지금은 바꿀 수 없어요'); }
    busy = false; title(); turn(page);
}
/* 그 길에서 가족이 세운 기록 (유령 차). 받아 둔 것은 1분 동안 그대로 씀 */
const family = {};
async function kin(track) {
    const f = family[track]; if (f && performance.now() - f.at < 60000) return f.list;
    try { const list = (await call(null, `?ghosts=${track}`)).ghosts; family[track] = { at: performance.now(), list }; return list; } catch (e) { return f?.list || []; }
}

/* ───────── 달리기의 자리들 ───────── */
const car = { x: 0, z: 0, y: 0, vy: 0, h: 0, vx: 0, vz: 0, v: 0, steer: 0, idx: 0, prog: 0, off: 0, drift: 0, side: 0, charge: 0, boost: 0, air: 0, lost: 0, far: -1e9, stall: 0, jam: 0, safe: 0, tilt: 0, roll: 0, wet: 0, back: 0, home: null, astray: 0 };
let mode = 'title', page = '', here = 0, T = null, clock = 0, start = Infinity;      // here: 고른 길, T: 지금 화면에 있는 길
let laps = [], ghosts = [], trail = [], tape = 0, shake = 0, rank = 1, over = 0, run = null, done = null, frames = [], fps = store.get('fps', 0);
let wearing = 0, wearingTo = -1;
/* 길 i의 방을 화면에 둠 (받는 동안에는 지금 방이 그대로 보임) */
async function wear(i) {
    const turnNo = ++wearing; wearingTo = i; app.classList.add('busy'); $('fail').hidden = true;
    try {
        const t = makeTrack(i); await Promise.all([VIEW.dress(t, () => turnNo === wearing), mine ? null : dressMine()]); if (turnNo !== wearing) return false;
        T = t; tidy(); drawMap(); VIEW.warm(); camSnap = true; app.classList.add('ready');
    } catch (e) { if (turnNo === wearing) $('fail').hidden = false; console.error(e); return false; } finally { if (turnNo === wearing) app.classList.remove('busy'); }
    return true;
}

/* ───────── 건드리면 날아가는 것 ───────── */
const HALF = { block: .5, domino: .5, duck: .43, mug: .42, milk: .5, lemon: .42, soap: .3, bottle: .5 };      // 크기 1일 때 가운데의 높이
let state = [];
function tidy() {
    state = T.things.map(t => ({ p: V3(t.x, (t.up ? t.y : HALF[t.k] * t.s) + T.floorY(t.x, t.z), t.z), v: V3(), q: new VIEW.Quat().setFromAxisAngle(V3(0, 1, 0), t.a), w: V3(), on: false }));
}
const dq = new VIEW.Quat(), ax = V3();
function toys(dt) {
    state.forEach((s, i) => {
        const t = T.things[i], R = HALF[t.k] * t.s;
        if (s.on) {
            s.v.y -= 9.8 * dt * .75; s.p.addScaledVector(s.v, dt); const w = s.w.length(); if (w > .01) { dq.setFromAxisAngle(ax.copy(s.w).divideScalar(w), w * dt); s.q.premultiply(dq); }
            const y = T.floorY(s.p.x, s.p.z) + R; if (s.p.y < y) { s.p.y = y; if (s.v.y < -.35) { s.v.y *= -.32; s.w.multiplyScalar(.6); } else s.v.y = 0; s.v.x *= exp(-dt * 5); s.v.z *= exp(-dt * 5); s.w.multiplyScalar(exp(-dt * 7)); if (hypot(s.v.x, s.v.z) < .04 && w < .6) s.on = false; }
            s.p.x = clamp(s.p.x, -T.RX + R, T.RX - R); s.p.z = clamp(s.p.z, -T.RZ + R, T.RZ - R);
        } else if (t.up && s.p.y > R * 1.5 && state.some((b, j) => j < i && T.things[j].k === t.k && (T.things[j].up || 0) < t.up && hypot(T.things[j].x - t.x, T.things[j].z - t.z) < t.s && (b.on || hypot(b.p.x - T.things[j].x, b.p.z - T.things[j].z) > .03))) { s.on = true; s.w.set((i % 3 - 1) * 3, 0, (i % 2 - .5) * 5); }      // 받치던 것이 빠지면 무너짐
    });
}
function knock(c) {                                                           // 차가 건드린 것을 날림
    let n = 0; const v = hypot(c.vx, c.vz); if (v < .3) return;
    state.forEach((s, i) => {
        const t = T.things[i], r = t.s * .5 + .055, dx = s.p.x - c.x, dz = s.p.z - c.z, d = hypot(dx, dz); if (d > r || abs(s.p.y - c.y - .03) > t.s * .5 + .06) return;
        s.on = true; s.v.set(c.vx * 1.05 + dx / (d + .01) * .5, .35 + v * .22 + Math.random() * .3, c.vz * 1.05 + dz / (d + .01) * .5); s.w.set((Math.random() - .5) * 22, (Math.random() - .5) * 14, (Math.random() - .5) * 22); n++;
    });
    if (n) { c.v *= 1 - min(.12, n * .035); sound.block(); }
}

/* ───────── 출발 ───────── */
const COMPS = [['금메달 유령', 'blue'], ['은메달 유령', 'green'], ['동메달 유령', 'yellow']];
/* 출발선의 i번째 자리. 혼자 달릴 때 서는 자리가 0번이고, 다른 자리도 그보다 앞서지 않음 (기록을 견줄 수 있게) */
const seat = i => T.slot(2 + (i >> 1), i % 2 ? -.1 : .1);
/* 출발선에 세움. others: 가족의 기록 [{name, ms, car, tape, me}] 빠른 차례. mates: 함께 달리면 사람들 [{id, name, car}] 서는 차례대로 (유령은 없음) */
function grid(others = [], mates = null) {
    const m = seat(mates ? mates.findIndex(r => r.id === live.me) : 0), ms = me.best[T.index]?.ms, mineTape = others.find(g => g.me), rest = others.filter(g => !g.me), ahead = rest.filter(g => !ms || g.ms < ms);
    Object.assign(car, { x: m.x, z: m.z, y: T.floorY(m.x, m.z), vy: 0, h: m.h, vx: 0, vz: 0, v: 0, steer: 0, idx: (m.s + N) % N, prog: m.s - T.START, off: 0, drift: 0, charge: 0, boost: 0, air: 0, lost: 0, far: -1e9, stall: 0, jam: 0, safe: 0, tilt: 0, roll: 0, wet: 0, back: 0, home: null, astray: 0 });
    ghosts = COMPS.map(([name, c], i) => { const o = [0, .1, -.1][i], g = T.slot([1, 0, 0][i], [-.1, .1, -.1][i]); return { name, c, medal: i, pace: paceOf(T, g.s, TRACKS[T.index].goal[i]), done: TRACKS[T.index].goal[i], o, off: [-.1, .1, -.1][i], s: g.s, y: 0, vy: 0, v: 0 }; });
    // 가족은 둘까지: 나보다 바로 앞선 사람과 가장 빠른 사람. 그리고 내 최고 기록
    const pick = [...new Set([ahead.at(-1), rest[0]])].filter(Boolean).slice(0, 2);
    if (mates) ghosts = mates.map((r, i) => ({ r, p: seat(i) })).filter(({ r }) => r.id !== live.me).map(({ r, p }) => mate(r, p));
    else for (const g of [...pick, ...(mineTape ? [mineTape] : [])]) ghosts.push({ name: g.me ? '내 최고 기록' : g.name, kin: !g.me, mine: g.me, c: CARS[g.car] ? g.car : 'red', tape: g.tape, done: g.ms / 1000, s: m.s, x: m.x, z: m.z, h: m.h, y: 0, v: 0 });
    laps = []; trail = []; tape = 0; frames = []; over = 0; shake = 0; clock = 0; homeAt = -9; start = Infinity; T.move(0); tidy(); rivals(0);
}
/* 함께 달리는 사람의 차 */
const mate = (r, p) => ({ live: true, kin: true, id: r.id, name: r.name, c: CARS[r.car] ? r.car : 'red', done: Infinity, s: p.s ?? 0, x: p.x, z: p.z, y: T.floorY(p.x, p.z), h: p.h, v: 0, vx: 0, vz: 0, ex: 0, ez: 0, eh: 0, m: null });
let countT = [], starting = false;
/* 3, 2, 1, 출발! wait: 출발까지의 1/1000초 */
function count(wait, go) {
    const n = $('count'); countT.forEach(clearTimeout);
    countT = ['3', '2', '1', '출발!'].map((s, i) => [s, i, wait - (3 - i) * 700]).filter(([, i, at]) => i === 3 || at > -200).map(([s, i, at]) => setTimeout(() => { n.textContent = s; n.className = 'num'; void n.offsetWidth; n.classList.add('on'); sound.beep(i === 3); if (i === 3) go(); }, max(0, at)));
}
/* 처음 달리는 사람에게는 하는 법을 차례로 */
function teach(first) {
    const talk = first ? [[0, finger ? '오른손으로 가속, 왼손으로 돌아요' : '위 화살표로 가속, 좌우 화살표로 돌아요', 3], [4.2, finger ? '브레이크로 늦추고, 멈춘 뒤 계속 밟으면 후진해요' : '아래 화살표로 늦추고, 멈춘 뒤 계속 누르면 후진해요', 4], [9, finger ? '빠른 채로 돌 때는 드리프트를 눌러요' : '빠른 채로 돌 때는 스페이스를 눌러요', 3.5]] : [];
    hints = talk.map(([at, s, long]) => ({ at: start + at, s, long }));
}
async function race() {
    if (starting || busy) return;
    if (here >= me.open) { toast(`${TRACKS[here - 1].name}에서 메달을 따거나 ${TRY}번 끝까지 달리면 열려요`); return; }
    starting = true; sound.wake();
    try {
        const others = kin(here); if (T?.index !== here && !await wear(here)) return;
        const list = await Promise.race([others, new Promise(ok => setTimeout(ok, 2500, family[here]?.list || []))]);      // 연결이 느리면 가족 유령 없이 출발
        if (mine.userData.key !== me.car) await dressMine();
        grid(list); await dressGhosts(); VIEW.warm();
    } catch (e) { console.error(e); toast('차를 받지 못했어요. 다시 눌러 주세요'); return; } finally { starting = false; }
    run = { id: `car-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`, bumps: 0 };
    camSnap = true; show('play'); const first = !me.races; count(2600, () => { start = clock; teach(first); });
}

/* ───────── 함께 달리기 ───────── */
const mates = () => live.room?.members.filter(m => m.id !== live.me) || [], myself = () => live.room?.members.find(m => m.id === live.me), rows = () => { const r = live.room?.race; return r && r.run === (run?.id || done?.live) ? r.rows : null; };
let gathering = false, seated = '';
/* 기다리는 방이 있으면 그 방으로, 없으면 새로 엶 */
async function gather(id) {
    if (gathering || starting || busy) return; gathering = true; sound.wake(); $('stage').classList.add('calling');
    try { await flush().catch(() => { /* 못 보낸 판은 다음에 */ }); await live.enter(id, here); seenLine = live.log.at(-1)?.n || 0; logs(); } catch (e) { if (e.status === 401) location.reload(); toast(e.message || '연결되지 않아 지금은 함께 달릴 수 없어요'); seek(); } finally { gathering = false; $('stage').classList.remove('calling'); }
}
/* 출발선에 모인 자리: 나는 늘 왼쪽 앞, 다른 사람은 온 차례대로 */
function lobbySeat(i) { const a = T.START - 9, [back, off, turn] = [[3, -.085, .12], [3, .085, -.12], [9.5, -.1, .1], [9.5, .1, -.1]][i], p = T.at(a - back); return { x: p.x + p.tz * off, z: p.z - p.tx * off, h: p.h + turn, s: a - back }; }
async function lobby() {
    if (mode !== 'room' || !live.room) return; const r = live.room;
    if (T?.index !== r.track) { if (wearingTo !== r.track) wear(r.track).then(ok => ok && lobby()); roomText(); return; }
    const who = JSON.stringify([r.track, mates().map(m => [m.id, m.car, m.name])]); roomText(); if (who === seated) return; seated = who;
    ghosts = mates().map((m, i) => mate(m, lobbySeat(i + 1))); await dressGhosts();
}
const STATES = { room: '고르는 중', ready: '준비됨', race: '달리는 중' };
function roomText() {
    const r = live.room; if (!r) return; const I = myself(), host = r.members[0]?.id === live.me, R = TRACKS[r.track], ready = I?.state === 'ready', on = T?.index === r.track;
    const arrow = (to, d, name) => host ? `<button type="button" data-road="${to}" aria-label="${name}"${to < 0 || to >= me.open ? ' disabled' : ''}><svg viewBox="0 0 24 24"><path d="${d}"/></svg></button>` : '<i></i>';
    $('road-pick').innerHTML = arrow(r.track - 1, 'M15 5l-7 7 7 7', '앞 길') + `<div><h2>${R.name}</h2><p>${host ? '내가 길을 골라요' : `${esc(r.members[0]?.name || '')}님이 길을 골라요`}</p></div>` + arrow(r.track + 1, 'M9 5l7 7-7 7', '다음 길');
    const all = [I, ...mates()].filter(Boolean); $('who').innerHTML = [0, 1, 2, 3].map(i => { const m = all[i]; return m ? `<li class="${i ? '' : 'me '}${m.state}"><b>${i ? esc(m.name) : '나'}</b><span>${STATES[m.state]}</span></li>` : '<li class="none"><span>빈 자리</span></li>'; }).join('');
    $('room-say').textContent = live.down ? '다시 연결하는 중이에요' : all.length < 2 ? '다른 사람을 기다려요. 게임을 열고 참가를 누르면 여기로 와요.' : all.some(m => m.state === 'race') ? '달리는 사람이 들어오면 함께 출발해요.' : '모두 준비하면 출발해요.';
    const b = $('ready'); b.disabled = !on || live.down; b.textContent = ready ? '준비 취소' : '준비'; b.classList.toggle('off', ready);
}
function toRoom() { if (!live.room) { toTitle(); return; } run = null; done = null; page = ''; over = 0; start = Infinity; seated = ''; others.forEach(VIEW.drop); others = []; ghosts = []; if (T) tidy(); show('room'); lobby(); }
live.on.room = () => {
    if (mode === 'title') { toRoom(); return; }
    if (run?.live) run.rows = rows() || run.rows;
    for (const g of ghosts) { const r = g.live && rows()?.find(x => x.id === g.id); if (!r) continue; if (r.ms !== null) { if (!isFinite(g.done)) g.gone = clock + 2; g.done = r.ms / 1000; } else if (r.state !== 'race') g.out = true; }
    if (mode === 'room') lobby(); else if (page === 'done') turn('done');
};
live.on.move = m => { const g = run?.live && ghosts.find(x => x.id === m[0]); if (g) heard(g, T, m); };
live.on.gone = why => { toast(why); if (page === 'done') turn('done'); if (run?.live || page === 'done') return; toTitle(); };      // 달리던 판은 혼자서라도 끝까지
/* 모두 준비됨: 같은 순간에 출발. 움직이는 것들(기차, 오리)도 모두에게 같은 때 같은 자리에 있도록 시계를 출발에 맞춤 */
const GO = 5;
live.on.start = async s => {
    const go = performance.now() + s.in * 1000, first = !me.races, list = live.room.race.rows; run = { id: s.run, bumps: 0, live: true, go, rows: list };
    try {
        if (T?.index !== s.track && !await wear(s.track)) throw new Error('길을 받지 못함'); if (mine.userData.key !== me.car) await dressMine();
        grid([], list); await dressGhosts(); VIEW.warm();
    } catch (e) { console.error(e); live.tell({ quit: 1 }); toast('차를 받지 못했어요. 다시 준비를 눌러 주세요'); toRoom(); return; }
    if (run?.id !== s.run) return;                                             // 받는 동안 나감
    start = GO; clock = GO + (performance.now() - go) / 1000; camSnap = true; show('play'); teach(first); count(go - performance.now(), () => { /* 출발할 때는 이미 정해져 있음 */ });
};
/* 다른 사람의 차와 닿으면 내 차만 조금 밀려남 (그 사람의 차는 그 사람의 기기가 밈) */
let bumpAt = -9;
function nudge(dt) {
    const c = car, K = CARS[me.car]; if (c.safe > 0 || over || clock < start) return;
    for (const g of ghosts) {
        if (!g.live || g.quiet || g.out || isFinite(g.done)) continue; const b = touching(c, g); if (!b) continue;
        const [nx, nz, m] = b, push = min(m * .5, dt * .9), hit = (c.vx - g.vx) * nx + (c.vz - g.vz) * nz; c.x += nx * push; c.z += nz * push; if (hit >= 0) continue;
        const soft = K.heavy ? .35 : .55, front = -(nx * sin(c.h) + nz * cos(c.h)); c.vx -= nx * hit * soft; c.vz -= nz * hit * soft;
        if (front > .5) c.v *= 1 - min(.3, -hit * .3) * (K.heavy ? .6 : 1); else if (front < -.5) c.v += min(.3, -hit * .3);      // 앞을 들이받으면 느려지고, 뒤에서 받히면 조금 밀려 나감
        if (hit < -.3 && clock - bumpAt > .35) { bumpAt = clock; shake = min(.25, -hit * .12); sound.bump(min(.8, -hit)); navigator.vibrate?.(12); }
    }
}
/* ───────── 함께 달리는 사람과 채팅: 대기방은 차 위의 말풍선, 달리는 동안은 차례 목록의 이름 옆, 결과 화면은 이름 아래. 사라진 말은 지난 대화에 ───────── */
const said = new Map(), bubs = $('bubs'), words = $('words'), spot = V3();      // said: 사람 → {text, until, el 말풍선}
const saying = id => { const s = said.get(id); return s && s.until > performance.now() ? s.text : ''; };
live.on.say = ({ id, say: what }) => {
    const text = typeof what === 'number' ? WORDS[what] : what, stay = mode === 'play' ? 4000 : 6000 + text.length * 60; said.get(id)?.el?.remove(); said.delete(id);
    said.set(id, { text, until: performance.now() + stay }); hudT = 0; told(); setTimeout(told, stay + 50); if (id !== live.me) sound.talk();
};
function told() { for (const q of document.querySelectorAll('#page q')) { const t = saying(+q.dataset.who); q.textContent = t; q.hidden = !t; } }
/* 차마다 바로 위에. 앞차의 말풍선과 겹치면 그 위로 비켜섬 */
function bubbles() {
    if (!said.size) return; const [o, h, r] = [$('room'), document.querySelector('#room .out'), document.querySelector('#room .desk')].map(e => e.getBoundingClientRect()), all = [], roof = h.bottom - o.top + 2, side = r.left - o.left, edge = side < VIEW.W * .2 ? VIEW.W : side;      // edge: 판이 오른쪽에 있으면 그 왼쪽까지
    for (const [id, s] of said) {
        const o = id === live.me ? mine : others[ghosts.findIndex(g => g.id === id)]; if (s.until < performance.now()) { s.el?.remove(); said.delete(id); continue; } if (!o) { s.el?.remove(); s.el = null; continue; }
        if (!s.el) { const e = s.el = document.createElement('div'); e.className = id === live.me ? 'bub me' : 'bub'; e.textContent = s.text; bubs.append(e); s.w = e.offsetWidth / 2; s.h = e.offsetHeight; }
        spot.copy(o.position); spot.y += o.userData.top; spot.project(cam); s.at = (spot.x + 1) / 2 * VIEW.W; s.x = clamp(s.at, s.w + 8, max(s.w + 8, edge - s.w - 8)); s.y = (1 - spot.y) / 2 * VIEW.HH - 14; all.push(s);
    }
    all.sort((a, b) => b.y - a.y).forEach((s, i) => {
        for (const b of all.slice(0, i)) if (abs(b.x - s.x) < b.w + s.w + 4 && s.y > b.y - b.h - 11) s.y = b.y - b.h - 11;
        s.y = max((s.x - s.w < h.right - o.left + 6 ? roof : 8) + s.h, s.y); s.el.style.transform = `translate(${s.x - s.w}px, ${s.y - s.h}px)`; s.el.style.setProperty('--tip', `${clamp(s.at - s.x, 16 - s.w, s.w - 16)}px`);
    });
}
/* 달리는 동안: 고른 말 (PC는 숫자 키도) */
let pickT = 0; words.innerHTML = WORDS.map((w, i) => `<button type="button" tabindex="-1" data-word="${i}">${finger ? '' : `<b>${i + 1}</b>`}${w}</button>`).join('');
function pick(on) { words.hidden = !on; $('talk').classList.toggle('on', on); clearTimeout(pickT); if (on) pickT = setTimeout(pick, 6000, false); }
async function speak(n) { pick(false); const bad = await live.say(n); if (bad) toast(bad); }
words.addEventListener('pointerup', e => { const b = document.elementFromPoint(e.clientX, e.clientY)?.closest('[data-word]'); if (b) speak(+b.dataset.word); });
/* 지난 대화: 적는 칸 위에 최근 두 줄, 누르면 위로 펼쳐짐. 낮은 화면(.low)에서는 두 줄 대신 적는 칸 왼쪽의 단추에 안 본 말의 수. 목록은 방에 있는 동안만(live.log) */
let past = null, seenLine = 0;      // past: 펼친 판, seenLine: 여기까지 봄 (줄의 차례 n)
for (const f of document.querySelectorAll('.chat')) f.insertAdjacentHTML('afterbegin', `<div class="past" hidden><header><b>지난 대화</b><button type="button" data-do="log" aria-label="지난 대화 닫기"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg></button></header><ol></ol></div>
    <button type="button" class="log" data-do="log" aria-expanded="false" hidden><span></span><svg class="up" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 15l6-6 6 6"/></svg><svg class="talk" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 5h16v11H11l-5 4v-4H4zM8.5 10.5h7"/></svg><em hidden></em></button>`);
const chatForm = () => mode === 'room' ? document.querySelector('#room .chat') : page === 'done' && live.room ? $('chat-over') : null;
const line = (l, tag) => l.say === undefined ? `<li class="mark">${l.won === undefined ? `${TRACKS[l.track].name} 달리기` : l.won === live.me ? '내가 1등' : `${esc(l.name)} 1등`}</li>` : `<${tag}${l.id === live.me ? ' class="me"' : ''}><b>${l.id === live.me ? '나' : esc(l.name)}</b>${esc(typeof l.say === 'number' ? WORDS[l.say] : l.say)}</${tag}>`;
function logs(mine = false) {      // mine: 방금 내가 한 말이면 맨 아래로
    const f = chatForm(); if (!f) return; const talk = live.log.filter(l => l.say !== undefined), low = stage.classList.contains('low');
    if (past || !low) seenLine = live.log.at(-1)?.n || 0; const fresh = talk.filter(l => l.n > seenLine && l.id !== live.me).length;
    const b = f.querySelector('.log'), em = b.querySelector('em'); b.hidden = !talk.length; b.firstElementChild.innerHTML = talk.slice(-2).map(l => line(l, 'i')).join(''); em.hidden = !fresh; em.textContent = fresh; b.setAttribute('aria-label', fresh ? `지난 대화 펼치기, 안 본 말 ${fresh}개` : '지난 대화 펼치기');
    if (past) { const o = past.querySelector('ol'), low = o.scrollHeight - o.scrollTop - o.clientHeight < 40; o.innerHTML = live.log.map(l => line(l, 'li')).join(''); if (low || mine) o.scrollTop = 1e6; }      // 위로 올려 읽는 동안에는 그 자리에
    long();
}
live.on.log = () => logs(live.log.at(-1)?.id === live.me);
function unfold(on) {
    if (on && typing && innerWidth > innerHeight) typing.blur();      // 누운 휴대폰은 자판과 펼친 판을 함께 놓을 데가 없음
    if (past) { past.hidden = true; past.parentNode.querySelector('.log').setAttribute('aria-expanded', false); past = null; }
    const f = on && chatForm(); if (!f) return; past = f.querySelector('.past'); past.hidden = false; f.querySelector('.log').setAttribute('aria-expanded', true); logs(); roomy(); past.querySelector('ol').scrollTop = 1e6;
}
/* 펼친 판의 자리: 적는 칸 바로 위에서, 제목 아래까지. 좁으면 제목도 덮고, 누운 휴대폰처럼 위가 거의 없으면 적는 칸 아래로 */
function roomy() {
    if (!past) return; const box = e => e.getBoundingClientRect(), f = past.parentNode, pad = getComputedStyle(f.closest('.pane')), word = box(f.elements.word), s = box(stage), foot = word.top - 8, name = box(document.querySelector('#room .name')), under = mode === 'room' && name.right > box(f).left ? name.bottom + 8 : 0;
    const up = foot - (under && foot - under >= 220 ? under : s.top + parseFloat(pad.paddingTop) - 10), down = s.bottom - parseFloat(pad.paddingBottom) - word.bottom - 8, below = up < 170 && down > up;
    past.style.top = below ? `${word.bottom + 8 - box(f).top}px` : 'auto'; past.style.bottom = below ? 'auto' : `${box(f).bottom - foot}px`; past.style.maxHeight = `${min(420, below ? down : up)}px`;
}
/* 직접 적기: 보낸 뒤에도 자판을 그대로 둠. 못 보내면 적은 말을 돌려놓음 */
stage.addEventListener('submit', async e => { e.preventDefault(); const f = e.target.elements.word, t = f.value.trim(); if (!t) return; f.value = ''; const bad = await live.say(t); if (bad) { toast(bad); f.value ||= t; } });
for (const b of document.querySelectorAll('.chat button')) b.addEventListener('mousedown', e => e.preventDefault());
/* 휴대폰: 적는 동안에는 칸만 자판 바로 위에 둠. 전체화면인 앱처럼 자판이 떴다고 알려 주지 않는 곳에서는 화면의 위쪽으로 올림 */
let typing = null, lift = 0, tall0 = 0, wide0 = 0, since = 0, risen = false;
function keyboard() {
    if (!typing) return; if (innerWidth !== wide0) { typing.blur(); return; }
    const v = window.visualViewport, under = v ? innerHeight - v.offsetTop - v.height : 0; let kb = 0;
    if (under > 100 || tall0 - innerHeight > 100) { risen = true; kb = max(0, under); } else if (risen) { typing.blur(); return; } else if (performance.now() - since > 440) kb = innerHeight * (innerHeight > innerWidth ? .5 : .64);      // 자판이 내려갔으면 그만 적는 것
    lift = kb / innerHeight; stage.style.setProperty('--kb', `${round(kb)}px`); if (page === 'done') setTimeout(() => { $('over').scrollTop = 1e6; }, 60); roomy();
}
stage.addEventListener('focusin', e => { if (!finger || !e.target.matches('.chat input')) return; if (innerWidth > innerHeight) unfold(false); typing = e.target; tall0 = innerHeight; wide0 = innerWidth; since = performance.now(); risen = false; stage.classList.add('typing'); keyboard(); setTimeout(keyboard, 450); });
stage.addEventListener('focusout', () => { if (!typing) return; typing = null; lift = 0; stage.classList.remove('typing'); stage.style.removeProperty('--kb'); roomy(); });
for (const [t, ev] of [[window, 'resize'], [window.visualViewport, 'resize'], [window.visualViewport, 'scroll']]) t?.addEventListener(ev, keyboard);
/* 두 줄을 놓을 높이가 없는 화면. 자판이 창을 줄여도 원래 높이로 봄 */
function lowness() { const h = stage.clientHeight + (typing ? max(0, tall0 - innerHeight) : 0), low = h <= 480 || h < 560 && innerWidth < innerHeight; if (low !== stage.classList.contains('low')) { stage.classList.toggle('low', low); logs(); } roomy(); }
new ResizeObserver(lowness).observe(stage);
/* 첫 화면에서: 함께 달릴 사람을 기다리는 방이 있으면 알려 줌 */
let calls = [];
async function seek() {
    if (mode !== 'title' || document.hidden || away || gathering || window.GUEST) return;      // 손님(game-share.js)은 혼자 달림
    try { calls = await live.waiting(); } catch (e) { calls = []; } if (mode === 'title') called();
}
function called() {
    const r = calls[0], b = $('call'); b.hidden = !r; if (!r) return; const s = JSON.stringify(r); if (b.dataset.is === s) return; b.dataset.is = s;
    b.innerHTML = `<img src="${icon(CARS[r.car] ? r.car : 'red')}" alt=""><span><b>${esc(r.name)}님이 ${r.racing ? '달리고 있어요' : '기다려요'}</b><small>${TRACKS[r.track].name} · ${r.count}명 모임</small></span><button type="button" data-room="${esc(r.id)}">참가</button>`;
}
setInterval(seek, 5000);
let hints = [];
const stopCount = () => { countT.forEach(clearTimeout); countT = []; $('count').classList.remove('on'); };

/* ───────── 매 순간: 내 차 ───────── */
let touch = null, driftOn = false; const pedal = { gas: false, brake: false }, keys = {}, CAR_R = .052, BACK = .9;      // 손가락으로 밟은 발판. BACK: 후진의 가장 빠른 빠르기 (m/초)
function drive(dt) {
    const K = CARS[me.car], c = car, go = clock >= start && !over;
    let st = touch ? touch.x : 0; const kx = (keys.ArrowRight || keys.KeyD ? 1 : 0) - (keys.ArrowLeft || keys.KeyA ? 1 : 0); if (kx) st = kx;
    // 발판: 드리프트 단추는 가속도 함께 밟은 것으로 침. 브레이크가 먼저
    const slide = driftOn || keys.Space || keys.ShiftLeft || keys.ShiftRight, brake = go && !!(pedal.brake || keys.ArrowDown || keys.KeyS), gas = !brake && !!(pedal.gas || slide || keys.ArrowUp || keys.KeyW), want = slide && !brake;
    c.steer = lerp(c.steer, st, ease(kx ? 8 : st ? 16 : 20, dt));      // 놓으면 바로 가운데로
    const onWay = c.off < HW * 1.12, ground = c.air <= 0, wet = ground && T.wet(c.x, c.z);
    if (wet && !c.wet) { sound.splash(); VIEW.dust(c, 14, 3); } c.wet = wet ? .35 : max(0, c.wet - dt);                      // 물에서 나와도 바퀴가 잠깐 젖어 있음
    // 빠르기
    const full = K.top * PACE; let top = full * (c.boost > 0 ? 1.28 : 1) * (onWay ? 1 : .68) * (wet ? .93 : 1) * (1 - abs(c.steer) * (c.drift ? .03 : .085)); if (over) top = .9;
    const acc = c.boost > 0 ? 6 : K.acc * PACE * (1.15 - c.v / full * .6);
    if (!go && !over) c.v = 0;
    else if (brake) { c.boost = 0; c.v = max(0, c.v - 5 * dt); }
    else if (over || gas || c.boost > 0) c.v = c.v < top ? min(top, c.v + acc * dt) : lerp(c.v, top, ease(2.6, dt));
    else c.v = max(0, c.v - (.35 + c.v * .4) * dt);                            // 발을 떼면 천천히 느려짐
    const rolled = c.back > 0; c.back = brake && c.v <= 0 ? min(BACK, c.back + dt * 1.6) : 0;      // 후진: 선 채로 브레이크를 계속 밟으면 뒤로
    // 드리프트: 누르고 있는 동안 힘이 차고, 놓으면 찬 만큼 빨라짐
    if (want && ground && c.v > full * .5 && abs(c.steer) > .22 && !c.drift) { c.drift = 1; c.side = sign(c.steer); c.charge = 0; c.vy = .32; c.air = .01; }
    if (c.drift && (!want || c.v < full * .32)) { if (c.charge > .55) { c.boost = c.charge > 1.25 ? 1.0 : .55; sound.boost(); say(c.charge > 1.25 ? '큰 가속!' : '가속!', .8); } c.drift = 0; c.charge = 0; }
    const rate = K.turn * (c.back ? -c.back / BACK * .6 : clamp(c.v / .6, 0, 1)) * (c.drift ? 1 : lerp(1.1, 1, clamp((c.v - full * .55) / (full * .45), 0, 1))),      // 느릴수록 조금 더 돎. 후진할 때는 진짜 차처럼 꽁무니가 핸들을 돌린 쪽으로
        bend = c.drift ? (c.side * .62 + c.steer * .72) * 1.22 : c.steer; c.h -= bend * rate * dt * (ground ? 1 : .35); if (c.drift && ground) c.charge += dt * (.65 + abs(c.steer) * .5) * (K.charge || 1);
    // 코너 도움: 차 앞머리를 앞쪽 길로 살짝 당김 (설정에서 끔)
    if (opt.help && ground && !c.drift && !c.back && c.off < HW * 2.4) { const p = T.at(c.idx + 5 + c.v * 5), e = wrap(Math.atan2(p.x - c.x, p.z - c.z) - c.h); if (abs(e) < 1.3) c.h += e * 1.5 * clamp(c.v, 0, 1) * (1 - abs(c.steer) * .5) * dt; }
    // 나아가는 쪽은 보는 쪽을 조금 늦게 따라감 (붙는 힘만큼)
    const fx = sin(c.h), fz = cos(c.h), grip = !ground ? .4 : (c.drift ? 3.1 : K.grip * 1.25) * (c.wet ? .4 : 1), sp = rolled ? 0 : hypot(c.vx, c.vz), e = ease(grip, dt), dx = lerp(sp > .05 ? c.vx / sp : fx, fx, e), dz = lerp(sp > .05 ? c.vz / sp : fz, fz, e), dl = hypot(dx, dz) || 1;
    c.vx = dx / dl * c.v; c.vz = dz / dl * c.v; if (c.back) { c.vx = -fx * c.back; c.vz = -fz * c.back; } c.x += c.vx * dt; c.z += c.vz * dt; c.boost = max(0, c.boost - dt);
    // 부딪힘. 움직이는 것에 잠깐 넘게 막히면 1초 남짓 그냥 지나가게 함 (기차나 발에 밀려 끼지 않게)
    c.safe = max(0, c.safe - dt); c.jam = max(0, c.jam - dt * .5);
    if (run?.live) nudge(dt);
    for (let n = 0; n < 2; n++) {
        const b = T.hits(c.x, c.z, c.y, CAR_R, c.safe > 0); if (!b) break;
        const [nx, nz, m, mover, statue] = b; if (mover && (c.jam += dt * 1.5) > .45) { c.jam = 0; c.safe = 1.2; }
        const vn = c.vx * nx + c.vz * nz; c.x += nx * m; c.z += nz * m; if (vn >= 0) continue; if (c.back) { c.back *= .3; continue; }
        const f = abs(vn) / max(c.v, .1); c.vx -= nx * vn * 1.35; c.vz -= nz * vn * 1.35;
        if (f > .18) { c.v *= 1 - f * (K.heavy ? .45 : .72); if (abs(vn) > .5) { shake = min(.5, abs(vn) * .16); (mover === 'ducks' ? sound.quack : mover === 'train' ? sound.toot : statue === 'cat' ? sound.meow : sound.bump)(abs(vn)); navigator.vibrate?.(20); c.drift = 0; if (run) run.bumps++; } }
        c.h += wrap(Math.atan2(c.vx + nx * .25, c.vz + nz * .25) - c.h) * min(1, f * .55);
    }
    // 바닥의 높낮이와 뛰기
    const fy = T.floorY(c.x, c.z), was = c.y;
    if (c.air > 0 || c.y > fy + .004) { c.air += dt; c.vy -= 9.8 * dt * .62; c.y += c.vy * dt; if (c.y <= fy) { if (c.vy < -.55) { shake = max(shake, .14); sound.land(); VIEW.dust(c, 10); } c.y = fy; c.vy = 0; c.air = 0; } }
    else { c.vy = clamp((fy - was) / max(dt, .001), 0, 1.15); c.y = fy; const next = T.floorY(c.x + c.vx * dt * 1.5, c.z + c.vz * dt * 1.5); if (next < fy - .02 && c.vy > .1) { c.air = .01; if (c.vy > .3) sound.whoosh(); } }
    const nose = T.floorY(c.x + fx * .06, c.z + fz * .06), tail = T.floorY(c.x - fx * .06, c.z - fz * .06);
    c.tilt = lerp(c.tilt, c.air > 0 ? clamp(-c.vy * .28, -.35, .3) : -Math.atan2(nose - tail, .12), ease(c.air > 0 ? 5 : 16, dt)); c.roll = lerp(c.roll, bend * c.v * .045, ease(8, dt));
    // 길에서의 자리. 오래 벗어나 있거나 앞으로 못 나가면 길 위로 옮김
    const [k, d] = T.near(c.x, c.z, c.idx, 26); c.idx = (c.idx + k + N) % N; c.prog += k; c.off = d;
    if (go && d > HW * 3) c.lost += gas ? dt : 0; else c.lost = 0; if (!go || !gas || c.prog > c.far) { c.far = c.prog; c.stall = 0; } else c.stall += dt;
    if (c.lost > 2 || c.stall > 3) { place(c.idx, c.prog); say('길 위로 옮겨 드렸어요', 1.6); }
    // 되돌아가기 단추가 데려갈 자리: 마지막으로 길 위에 있던 곳. 길을 벗어났거나 거꾸로 가면 단추가 눈에 띔
    if (!c.home || c.off < HW) c.home = [c.idx, c.prog];
    { const p = T.way[c.idx]; c.astray = go && (c.off > HW * 1.6 || c.v > .3 && c.vx * p.tx + c.vz * p.tz < -.2) ? c.astray + dt : 0; }
    for (const i of T.pads) for (let j = 0; j < 2; j++) { const p = T.at(i + j * 3.5); if (c.air <= 0 && hypot(p.x - c.x, p.z - c.z) < .115 && c.boost < .5) { c.boost = .75; sound.boost(); } }
    knock(c);
    if (c.drift && c.air <= 0 && Math.random() < dt * 60) VIEW.dust(c, 1, c.charge > 1.25 ? 2 : c.charge > .55 ? 1 : 0); if (c.boost > 0 && Math.random() < dt * 70) VIEW.dust(c, 1, 2); if (c.wet && c.v > 1 && Math.random() < dt * 40) VIEW.dust(c, 1, 3);
    if (!go) return;
    if ((tape += dt) > .1) { tape -= .1; trail.push(round(c.x * 1000), round(c.z * 1000), round(c.y * 1000), round(wrap(c.h) * 1000)); }
    const n = Math.floor(c.prog / N); if (n <= laps.length) return;
    const t = clock - start - laps.reduce((a, b) => a + b, 0); laps.push(t);
    if (laps.length >= LAPS) finish(); else { sound.lap(); say(laps.length === LAPS - 1 ? `마지막 바퀴! ${t.toFixed(2)}초` : `한 바퀴 ${t.toFixed(2)}초`, 2); }
}
/* 차를 길의 i번째 칸에 앞을 보게 세움 */
function place(i, prog) { const p = T.way[i]; Object.assign(car, { x: p.x, z: p.z, h: p.h, idx: i, prog, vx: 0, vz: 0, v: .4, y: T.floorY(p.x, p.z), vy: 0, air: 0, off: 0, lost: 0, stall: 0, far: prog, drift: 0, charge: 0, boost: 0, back: 0, astray: 0, safe: 1.5 }); camSnap = true; }
/* 되돌아가기: 길을 벗어난 자리로. 나아간 만큼도 그때로 돌리므로 질러가는 데는 못 씀 */
let homeAt = -9;
function goHome() { if (mode !== 'play' || over || clock < start || !car.home || abs(clock - homeAt) < 1) return; homeAt = clock; place(...car.home); say('길로 되돌아왔어요', 1.2); }
/* 유령 차들: 컴퓨터는 메달의 시간에 꼭 맞춰, 가족과 나는 달린 자취 그대로 */
function rivals(dt) {
    const t = clock - start;
    for (const g of ghosts) {
        if (g.live) { follow(g, T, dt, t); continue; }
        if (g.tape) {
            const q = g.tape, n = q.length / 4, f = clamp(t / .1 - 1, 0, n - 1.001), i = Math.floor(f), k = f - i, a = i * 4, b = a + 4;
            g.x = lerp(q[a], q[b], k) / 1000; g.z = lerp(q[a + 1], q[b + 1], k) / 1000; g.y = lerp(q[a + 2], q[b + 2], k) / 1000; g.h = q[a + 3] / 1000 + wrap((q[b + 3] - q[a + 3]) / 1000) * k; g.v = t > 0 ? 2.3 : 0;
            const [k2] = T.near(g.x, g.z, ((round(g.s) % N) + N) % N, 26); g.s += k2; continue;
        }
        const old = g.s; g.s = g.pace(isFinite(t) ? t : 0); g.v = dt ? (g.s - old) * T.seg / dt : 0;
        const i = Math.floor(g.s), f = g.s - i, p = T.at(i), q = T.at(i + 1); g.off = lerp(g.off, clamp(g.o - p.c * .05, -.16, .16), ease(.9, dt)); g.x = lerp(p.x, q.x, f) + p.tz * g.off; g.z = lerp(p.z, q.z, f) - p.tx * g.off; g.h = p.h + wrap(q.h - p.h) * f + p.c * .10;
        const y = T.floorY(g.x, g.z); if (g.y > y + .004) { g.vy -= 6 * dt; g.y = max(y, g.y + g.vy * dt); } else { g.vy = dt ? clamp((y - g.y) / dt, 0, 1.1) : 0; g.y = y; }
    }
}
/* 세 바퀴를 마침. 서버와 같은 셈을 먼저 이 기기에서 해서 바로 보여 주고, 보낸 뒤 서버 것으로 맞춤 */
function finish() {
    over = clock; const i = T.index, ms = round(laps.reduce((a, b) => a + b, 0) * 1000), lap = round(min(...laps) * 1000), medal = medalOf(i, ms), had = me.best[i], record = !had || ms < had.ms;
    rank = 1 + ghosts.filter(g => g.done * 1000 < ms).length;
    const fresh = [0, 1, 2].filter(m => m >= medal && m < me.medals[i]), medals = me.medals.map((m, k) => k === i ? min(m, medal) : m), best = me.best.map((b, k) => k === i ? { ms: record ? ms : had.ms, lap: min(lap, had?.lap ?? 1e9), car: record ? me.car : had.car } : b);
    const runs = me.runs.map((n, k) => n + (k === i)); let open = 1; while (open < TRACKS.length && (medals[open - 1] < 3 || runs[open - 1] >= TRY)) open++;
    const parts = [[`${medal < 3 ? MEDALS[medal] : '끝까지 달림'}`, PAY[medal], medal], ...fresh.map(m => [`${TRACKS[i].name}에서 처음 딴 ${MEDALS[m]}`, FIRST[m], m]), ...(had && record ? [['내 기록을 앞당김', RECORD, 3]] : [])], pay = parts.reduce((a, p) => a + p[1], 0), gift = !medals.some(Boolean) && !me.cars.includes('gold');
    done = { live: run.live && run.id, me: live.me, crew: run.rows, track: i, ms, laps: [...laps], medal, had, record, parts, pay, opened: open > me.open ? open - 1 : null, gift, rank, rows: [...ghosts.map(g => ({ name: g.name, sec: g.done, car: g.c })), { name: '나', sec: ms / 1000, car: me.car, me: true }].sort((a, b) => a.sec - b.sec) };
    const result = { track: i, ms, lap, car: me.car, tape: trail.slice(0, 5000) };
    me = { ...me, coins: me.coins + pay, medals, best, open, runs, races: me.races + 1, cars: gift ? [...me.cars, 'gold'] : me.cars }; store.set('me', me);
    if (run.live) live.tell({ done: run.id, ms }).then(ok => { if (!ok) setTimeout(() => live.tell({ done: done?.live, ms }), 1500); });      // 닿지 않았으면 한 번 더
    queue(run.id, result); flush().then(() => { if (page !== 'done') turn(page); title(); }).catch(e => { if (e.status === 401 && !window.GUEST) location.reload(); online = false; });
    const f = frames.filter(x => x > 0); if (f.length > 200) { fps = round(1000 / (f.reduce((a, b) => a + b, 0) / f.length)); store.set('fps', fps); }
    if (done.opened !== null) here = done.opened; store.set('here', here);
    sound.done(medal); const n = $('count'); n.textContent = medal < 3 ? `${MEDALS[medal]}!` : '도착!'; n.className = 'num'; void n.offsetWidth; n.classList.add('on');
    setTimeout(() => { if (over && (mode === 'play' || page === 'pause')) { run = null; open_('done'); } }, 1900);
}

/* ───────── 손가락 · 마우스 · 자판 ───────── */
cv.addEventListener('pointerdown', e => { if (mode !== 'play' || touch) return; touch = { id: e.pointerId, x0: e.clientX, y0: e.clientY, x: 0 }; try { cv.setPointerCapture(e.pointerId); } catch (x) { /* 이미 뗀 손가락 */ } stick(); });
cv.addEventListener('pointermove', e => {
    if (!touch || e.pointerId !== touch.id) return; const R = 74; let x = e.clientX - touch.x0;
    if (abs(x) > R) { touch.x0 += x - sign(x) * R; x = sign(x) * R; } touch.x = sign(x) * Math.pow(abs(x) / R, 1.35); stick();      // 멀리 끌면 가운데가 따라옴
});
for (const t of ['pointerup', 'pointercancel']) cv.addEventListener(t, e => { if (touch && e.pointerId === touch.id) { touch = null; stick(); } });
/* 발판과 드리프트: 손가락을 떼지 않고 옆 단추로 미끄러져도 됨. 손가락마다 가장 가까운 단추를 누른 것으로 침 */
const db = $('drift'), bb = $('brake'), pads = $('pads'), held = new Map();
function press() { const on = new Set(held.values()); driftOn = on.has('drift'); pedal.gas = on.has('gas'); pedal.brake = on.has('brake'); for (const b of pads.children) b.classList.toggle('on', on.has(b.id)); }
function onPad(e) {
    let far = 1e9, k = ''; for (const b of pads.children) { const r = b.getBoundingClientRect(), d = hypot(max(0, abs(e.clientX - r.x - r.width / 2) - r.width / 2), max(0, abs(e.clientY - r.y - r.height / 2) - r.height / 2)); if (d < far) { far = d; k = b.id; } }
    if (held.get(e.pointerId) !== k) { held.set(e.pointerId, k); press(); }
}
pads.addEventListener('pointerdown', e => { e.preventDefault(); if (mode !== 'play') return; try { pads.setPointerCapture(e.pointerId); } catch (x) { /* 이미 뗀 손가락 */ } onPad(e); });
pads.addEventListener('pointermove', e => { if (held.has(e.pointerId)) onPad(e); });
for (const t of ['pointerup', 'pointercancel', 'lostpointercapture']) pads.addEventListener(t, e => { if (held.delete(e.pointerId)) press(); });
for (const el of [cv, pads]) { el.addEventListener('touchstart', e => e.preventDefault(), { passive: false }); el.addEventListener('contextmenu', e => e.preventDefault()); }      // 휙 뗀 뒤 다음 단추가 안 눌리는 일을 막음
function stick() { const s = $('stick'); s.classList.toggle('on', !!touch); if (!touch) return; const b = stage.getBoundingClientRect(); s.style.transform = `translate(${touch.x0 - b.left}px,${touch.y0 - b.top}px)`; s.firstElementChild.style.transform = `translateX(${touch.x * 54}px)`; }
/* 되돌아가기와 멈춤: 다른 손가락이 발판을 밟고 있으면 click이 오지 않아 손을 떼는 순간을 씀 */
for (const [b, act] of [[$('home'), goHome], [document.querySelector('#hud [data-do=pause]'), () => { if (held.size || touch) pause(); }], [$('talk'), () => pick(words.hidden)]]) b.addEventListener('pointerup', e => { const r = b.getBoundingClientRect(); if (e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom) act(); });
addEventListener('keydown', e => {
    if (e.target.matches?.('.chat input')) { if (e.code === 'Escape' && !e.isComposing) e.target.blur(); return; }      // 말을 적는 동안
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (mode === 'play' && /^(Arrow|Space)/.test(e.code)) e.preventDefault();
    if (e.repeat) return; keys[e.code] = 1; if (mode === 'play' && run?.live && /^Digit[1-9]$/.test(e.code) && WORDS[e.code[5] - 1]) speak(e.code[5] - 1); if (e.code === 'KeyR') goHome(); if (e.code === 'Escape' && !document.fullscreenElement) back();
});
addEventListener('keyup', e => { delete keys[e.code]; });
const release = () => { for (const k in keys) delete keys[k]; touch = null; stick(); held.clear(); press(); };
addEventListener('blur', release);

/* ───────── 카메라 ───────── */
let mine = null, others = [], camSnap = true, camH = 0, fov = 66; const camP = V3(), camL = V3(), T1 = V3(), T2 = V3();
let dressing = 0;
async function dressMine() { const n = ++dressing, o = await VIEW.makeCar(me.car); if (n !== dressing) { VIEW.drop(o); return; } VIEW.drop(mine); mine = o; VIEW.scene.add(o); }
let dressingAll = 0;
async function dressGhosts() {
    const n = ++dressingAll; others.forEach(VIEW.drop); others = [];
    const list = await Promise.all(ghosts.map(g => VIEW.makeCar(g.c, g.live ? { name: g.name } : { ghost: g.tape ? .42 : .55, name: g.name, tint: g.mine ? '#bfe8ff' : g.kin ? '#d4ffd9' : '' })));
    if (n !== dressingAll) { list.forEach(VIEW.drop); return; }
    others = list; for (const o of list) VIEW.scene.add(o);
}
/* 대기방에서 차들이 놓일 빈 곳: [가운데 x, 가운데 y, 높이] (화면에서의 비율). 차고를 열어 대기방이 가려져 있으면 앞의 값 그대로 */
let hole = [.5, .5, .5];
function gap(tall) {
    const [o, h, r] = [$('room'), $('room-say').parentNode, document.querySelector('#room .desk')].map(e => e.getBoundingClientRect());
    if (r.height) { const top = (h.bottom - o.top) / o.height, low = (r.top - o.top) / o.height; hole = tall || r.left - o.left < o.width * .2 ? [.5, (top + low) / 2, max(.1, low - top)] : [((r.left - o.left) / o.width + (o.height < 480 ? min(.23, (h.right - o.left) / o.width) : .06)) / 2, (1 - lift) / 2, 1 - lift]; }
    return hole;
}
/* 다른 사람의 차가 카메라와 내 차 사이에 들어와 앞을 가리는 만큼 (0 안 가림, 1 한가운데) */
function behind(g) {
    const x = cam.position.x - car.x, z = cam.position.z - car.z, d = hypot(x, z) || 1, dx = g.x - car.x, dz = g.z - car.z;
    return clamp(((dx * x + dz * z) / d - .06) / .07, 0, 1) * clamp((.2 - abs(dx * z - dz * x) / d) / .08, 0, 1);
}
function camera(dt) {
    const tall = VIEW.W < VIEW.HH, lined = mode === 'room' || !run && page === 'cars' && live.room; if (VIEW.view) VIEW.view.bunting.visible = !lined;
    if (lined) {            // 출발선에 모인 차들을 앞에서 봄. 제목과 판 사이의 빈 곳 한가운데에 오게
        const a = T.START - 9, p = lobbySeat(0), f = T.at(a - 3), m = T.at(a - 5), [u, v, free] = gap(tall), d = tall ? clamp(.56 * .42 / free, .56, .78) : clamp(.47 * .6 / free, .47, .95), t = Math.tan((tall ? 62 : 46) * PI / 360); Object.assign(car, { x: p.x, z: p.z, y: T.floorY(p.x, p.z), h: p.h, v: 0, tilt: 0, roll: 0, steer: 0 });
        cam.position.set(f.x + f.tx * d, tall ? .30 : .24, f.z + f.tz * d); T1.set(m.x, .045, m.z); cam.lookAt(T1); cam.rotateX(Math.atan((v - .5) * 2 * t)); cam.rotateY(Math.atan((u - .5) * 2 * t * VIEW.W / VIEW.HH)); VIEW.lens(tall ? 62 : 46); return;
    }
    if (mode === 'title' || !run && page !== 'done') {                        // 첫 화면: 출발선에 선 차를 천천히 둘러봄
        const p = T.at(T.START + 6), a = p.h + PI + 2.35 + sin(clock * .16) * .5, d = tall ? .5 : .46, s = tall ? 0 : .16; Object.assign(car, { x: p.x, z: p.z, y: 0, h: p.h, v: 0, tilt: 0, roll: 0, steer: sin(clock * .5) * .5 });
        cam.position.set(p.x + sin(a) * d, .13 + sin(clock * .21) * .015, p.z + cos(a) * d); T1.set(p.x - cos(a) * s, tall ? .035 : .06, p.z + sin(a) * s); cam.lookAt(T1); VIEW.lens(tall ? 52 : 40); return;
    }
    const c = car, vh = c.v > .15 ? Math.atan2(c.vx, c.vz) : c.h, wantH = c.h + wrap(vh - c.h) * .45; camH = camSnap ? wantH : camH + wrap(wantH - camH) * ease(6.5, dt);
    const back = (tall ? .47 : .43) + c.v * .012 + (c.boost > 0 ? .02 : 0); T1.set(c.x - sin(camH) * back, c.y * .7 + (tall ? .20 : .18), c.z - cos(camH) * back);
    const b = T.hits(T1.x, T1.z, T1.y, .05); if (b && !b[3]) { T1.x += b[0] * b[2]; T1.z += b[1] * b[2]; }      // 가구 속으로 들어가지 않게
    T1.x = clamp(T1.x, -T.RX + .05, T.RX - .05); T1.z = clamp(T1.z, -T.RZ + .05, T.RZ - .05); T1.y = max(T1.y, T.floorY(T1.x, T1.z) + .1);
    T2.set(c.x + sin(camH) * .42, c.y * .8 + .06, c.z + cos(camH) * .42); if (camSnap) { camP.copy(T1); camL.copy(T2); camSnap = false; } else { camP.lerp(T1, ease(13, dt)); camL.lerp(T2, ease(15, dt)); }
    cam.position.copy(camP); if (shake > 0) { shake -= dt; cam.position.x += (Math.random() - .5) * shake * .03; cam.position.y += (Math.random() - .5) * shake * .03; } cam.lookAt(camL);
    fov = lerp(fov, (tall ? 68 : 55) + clamp(c.v - 1.5, 0, 2) * 2 + (c.boost > 0 ? 2 : 0), ease(5, dt)); VIEW.lens(fov);
}

/* ───────── 달리는 동안의 글자 ───────── */
let sayT = 0, toastT = 0, hudT = 0, ordered = '';
function say(s, long) { const e = $('say'); e.textContent = s; e.classList.add('on'); clearTimeout(sayT); sayT = setTimeout(() => e.classList.remove('on'), long * 1000); }
function toast(s) { const e = $('toast'); e.textContent = s; e.classList.add('on'); clearTimeout(toastT); toastT = setTimeout(() => e.classList.remove('on'), 2400); }
function drawMap() { $('road').setAttribute('d', T.way.filter((_, i) => i % 5 === 0).map((p, i) => `${i ? 'L' : 'M'}${(p.x * 10).toFixed(1)} ${(p.z * 10).toFixed(1)}`).join('') + 'Z'); }
function hud(dt) {
    if ((hudT -= dt) > 0) return; hudT = .08;
    if (hints[0]?.at < clock) { const h = hints.shift(); say(h.s, h.long); }
    const t = (over || clock) - start, all = ghosts.length + 1; if (!over) rank = 1 + ghosts.filter(g => g.s - T.START > car.prog).length;
    const line = run?.live && !over ? [...ghosts.filter(g => !g.out), { me: true, name: '나', done: Infinity, s: car.prog + T.START }].sort((a, b) => a.done - b.done || b.s - a.s) : []; if (line.length) rank = 1 + line.findIndex(g => g.me);
    $('rank').textContent = rank; $('of').textContent = `/${all}`; $('lap').textContent = `${min(LAPS, laps.length + 1)}/${LAPS}바퀴`; $('time').textContent = max(0, isFinite(t) ? t : 0).toFixed(1); $('kmh').textContent = round(hypot(car.vx, car.vz) * 3.6 * 15); const rev = car.v <= 0 && clock >= start; if (rev !== bb.classList.contains('rev')) { bb.classList.toggle('rev', rev); bb.textContent = rev ? '후진' : '브레이크'; }
    const box2 = $('dots'); while (box2.childElementCount < all) box2.append(document.createElementNS('http://www.w3.org/2000/svg', 'circle')); while (box2.childElementCount > all) box2.lastChild.remove();
    [...ghosts, car].forEach((g, i) => { const e = box2.children[i], c = i === all - 1; e.setAttribute('cx', (g.x * 10).toFixed(1)); e.setAttribute('cy', (g.z * 10).toFixed(1)); e.setAttribute('r', c ? 3.6 : 2.4); e.setAttribute('class', c ? 'me' : g.kin ? 'kin' : ''); });
    $('order').hidden = !run?.live; const names = line.map((g, i) => { const s = saying(g.me ? live.me : g.id); return `<li${g.me ? ' class="me"' : ''}><span><b class="num">${i + 1}</b>${esc(g.name)}</span>${s ? `<em>${esc(s)}</em>` : ''}</li>`; }).join(''); if (names && names !== ordered) $('order').innerHTML = ordered = names;
    db.style.setProperty('--c', clamp(car.charge / 1.25, 0, 1)); db.classList.toggle('hot', car.charge > .55); $('speed').classList.toggle('on', car.boost > 0); $('home').classList.toggle('on', car.astray > .6);
}

/* ───────── 화면 바꾸기 ───────── */
function show(m) {
    mode = m; stage.dataset.mode = m; stage.querySelector('.chat input:focus')?.blur(); unfold(false); pick(false); $('talk').hidden = !run?.live; root.classList.toggle('playing', m === 'play' || !!run);
    if (m === 'play') { page = ''; last = 0; hudT = 0; } else { release(); if (!run) { stopCount(); hints = []; $('say').classList.remove('on'); } }
    sound.music(run || page === 'done' ? String(TRACKS[(T?.index ?? 0)].song) : 'menu'); sound.hush(m !== 'play' && (!!run || page === 'done')); awake(m === 'play' || m === 'room'); bar(); logs();
}
const goals = i => `<div class="goals">${TRACKS[i].goal.map((g, m) => `<span class="${me.medals[i] <= m ? 'won' : ''}"><i class="medal m${m}"></i>${g}초</span>`).join('')}</div>`;
const josa = (w, a, b) => w + ((w.charCodeAt(w.length - 1) - 0xAC00) % 28 ? a : b);
const canBuy = () => Object.entries(CARS).some(([k, c]) => c.cost && !me.cars.includes(k) && me.coins >= c.cost);
function title() {                                                            // 첫 화면의 글자
    const R = TRACKS[here], open = here < me.open, b = me.best[here]; $('purse').textContent = num(me.coins);
    const got = me.medals.filter(m => m < 3).length; $('hello').textContent = me.races ? `길 네 곳 가운데 ${got}곳에서 메달을 땄어요.` : '장난감 자동차로 우리 집을 세 바퀴 돌아요.';
    const arrow = (to, d, name) => `<button type="button" data-track="${to}" aria-label="${name}"${to < 0 || to >= TRACKS.length ? ' disabled' : ''}><svg viewBox="0 0 24 24"><path d="${d}"/></svg></button>`;
    $('tracks').innerHTML = arrow(here - 1, 'M15 5l-7 7 7 7', '앞 길') + `<div><h2>${R.name}${me.medals[here] < 3 ? `<i class="medal m${me.medals[here]}" role="img" aria-label="${MEDALS[me.medals[here]]}"></i>` : ''}</h2>${open ? `<p>${b ? `내 최고 기록 ${sec(b.ms)}` : R.about}</p>${goals(here)}` : `<p class="lock">${TRACKS[here - 1].name}에서 메달을 하나라도 따면 열려요${me.runs[here - 1] ? `. 메달이 없어도 ${TRY - me.runs[here - 1]}번 더 끝까지 달리면 열려요` : ''}</p>`}</div>` + arrow(here + 1, 'M9 5l7 7-7 7', '다음 길');
    $('go').disabled = !open; $('go').textContent = !open ? '아직 닫혀 있어요' : window.GUEST ? '달리기' : '혼자 달리기'; $('with').hidden = !open || !!window.GUEST; document.querySelector('[data-open=cars]').classList.toggle('new', canBuy());
}
async function look(i) { here = clamp(i, 0, TRACKS.length - 1); title(); if (here < me.open) store.set('here', here); if (T?.index !== here) await wear(here); }      // 닫힌 길도 구경은 할 수 있게
function open_(p) { page = p; show('over'); turn(p); $('over').scrollTop = 0; }
function turn(p) { if (PAGES[p]) $('page').innerHTML = PAGES[p](); const on = p === 'done' && !!done?.live && !!live.room; $('chat-over').hidden = !on; $('over').classList.toggle('talks', on); if (past && !on) unfold(false); told(); logs(); long(); }
const long = () => { const o = $('over'); o.classList.toggle('long', o.scrollHeight > o.clientHeight + 2); };      // 넘칠 때만 아래 단추 뒤를 어둡게
function toTitle() { if (live.room) live.leave(); said.clear(); bubs.replaceChildren(); run = null; done = null; page = ''; over = 0; others.forEach(VIEW.drop); others = []; ghosts = []; start = Infinity; if (T) tidy(); show('title'); title(); if (T?.index !== here) wear(here); seek(); }
function pause() { if (mode === 'play' && run?.live) { if (!over) open_('pause'); } else if (mode === 'play' && !over && clock >= start) open_('pause'); else if (mode === 'play' && !over) toTitle(); }      // 출발 전이면 첫 화면으로
/* 뒤로가기: 달리는 동안에는 멈춤, 덮은 화면은 닫음 */
function back() {
    if (typing) { typing.blur(); return true; }
    if (past) { unfold(false); return true; }
    if (mode === 'play') { pause(); return true; }
    if (page === 'pause') { DO.resume(); return true; }
    if (mode === 'room') { toTitle(); return true; }
    if (mode === 'over') { if (live.room) toRoom(); else toTitle(); return true; }
    return false;
}

/* ───────── 덮는 화면들 ───────── */
let tab = 4;
const head = (t, right = '') => `<div class="head"><h2>${t}</h2>${right}</div>`, purse = () => `<span class="purse num">${num(me.coins)}</span>`;
const foot = () => live.room ? '<div class="row stay"><button type="button" class="go" data-do="lobby">출발선으로</button></div>' : '<div class="row stay"><button type="button" class="go" data-do="race">달리기</button><button type="button" class="line" data-do="title">첫 화면</button></div>';
const toggles = () => `<div class="row"><button type="button" class="line" data-do="music" aria-pressed="${opt.music}">음악 ${opt.music ? '켜짐' : '꺼짐'}</button><button type="button" class="line" data-do="fx" aria-pressed="${opt.fx}">효과음 ${opt.fx ? '켜짐' : '꺼짐'}</button><button type="button" class="line" data-do="help" aria-pressed="${opt.help}">코너 도움 ${opt.help ? '켜짐' : '꺼짐'}</button></div>`;
const bars = c => `<div class="bars">${[['빠르기', (c.top - 2.36) / .4], ['힘', (c.acc - 1.5) / 1.6], ['돌기', (c.turn * c.grip / 9 - 2) / 1.5]].map(([n, v]) => `<span>${n}<i style="--n:${clamp(v, .08, 1).toFixed(2)}"></i></span>`).join('')}</div>`;
/* 함께 달린 결과: 들어온 차례대로, 아직 달리는 사람은 아래에 */
const LATE = { race: '달리는 중', quit: '그만둠', left: '나감', done: '' };
const together = (all, d, at, best) => `${at > 0 ? `<p>나는 ${at + 1}등, ${((d.ms - best.ms) / 1000).toFixed(2)}초 차이였어요.</p>` : ''}<ol class="board">${[...all].sort((a, b) => (a.ms ?? 1e9) - (b.ms ?? 1e9)).map((r, i) => `<li class="${r.id === d.me ? 'me' : ''}"><span class="num">${r.ms === null ? '' : i + 1}</span><img src="${icon(CARS[r.car] ? r.car : 'red')}" alt=""><span>${r.id === d.me ? '나' : esc(r.name)}<q data-who="${r.id}" hidden></q></span><em>${r.ms === null ? LATE[r.state] : sec(r.ms)}</em></li>`).join('')}</ol>`;
const PAGES = {
    pause: () => run?.live ? `${head('잠깐 쉬는 중')}<p>다른 사람은 계속 달리고 있어요.</p>${toggles()}<div class="row stay"><button type="button" class="go" data-do="resume">이어서</button><button type="button" class="line" data-do="quit">그만 달리기</button></div>` : `${head('잠깐 멈췄어요')}${toggles()}<div class="row stay"><button type="button" class="go" data-do="resume">이어서</button><button type="button" class="line" data-do="race">처음부터</button><button type="button" class="line" data-do="title">그만하기</button></div>`,
    set: () => `${head('소리와 조작')}${toggles()}<ul class="how"><li><b>가속과 브레이크</b> ${finger ? '오른쪽 아래 발판을 밟아요. 떼면 천천히 느려져요.' : '위쪽 화살표가 가속, 아래쪽이 브레이크예요 (W, S도 돼요).'}</li><li><b>후진</b> 멈춘 뒤에도 브레이크를 계속 ${finger ? '밟으면' : '누르면'} 뒤로 가요.</li><li><b>되돌아가기</b> 길을 잘못 들면 ${finger ? '' : 'R 키나 '}오른쪽 발판 위의 화살표 단추를 눌러요. 벗어난 자리에서 앞을 보고 다시 출발해요.</li><li><b>돌기</b> ${finger ? '왼손으로 화면을 누른 채 좌우로 끌어요.' : '왼쪽·오른쪽 화살표 키를 누르거나, 마우스를 누른 채 좌우로 끌어요.'} 코너 도움을 켜 두면 차가 길 쪽으로 살짝 따라 돌아요.</li><li><b>드리프트</b> ${finger ? '돌면서 가속 위의 단추를 누르고 있어요.' : '돌면서 스페이스를 누르고 있어요.'} 놓는 순간, 찬 만큼 빨라져요.</li><li><b>발판과 물</b> 주황 화살표를 밟으면 빨라지고, 젖은 바닥에서는 미끄러져요.</li><li><b>메달</b> 정해진 시간 안에 세 바퀴를 돌면 받아요. 메달을 하나라도 따거나 ${TRY}번 끝까지 달리면 다음 길이 열려요.</li><li><b>유령 차</b> 가족이 세운 기록이 함께 달려요. 부딪히지 않아요.</li><li><b>함께 달리기</b> 넷까지 출발선에 모여 같은 때 출발해요. 차끼리 닿으면 조금 밀려나요. 달리는 동안에는 멈출 수 없어요.</li></ul>${fps ? `<p class="small">지난 판에서 이 기기는 1초에 평균 ${fps}장을 그렸어요.</p>` : ''}<div class="row stay"><button type="button" class="go" data-do="title">첫 화면</button></div>`,
    done: () => {
        const d = done, R = TRACKS[d.track], next = d.medal ? R.goal[min(d.medal, 3) - 1] : 0;
        const all = d.live && (d.crew = rows() || d.crew).map(r => r.id === d.me ? { ...r, ms: d.ms, state: 'done' } : r), left = all && all.filter(r => r.ms !== null).sort((a, b) => a.ms - b.ms), best = left?.[0], mineAt = left ? left.findIndex(r => r.id === d.me) : -1;
        const h = all ? (mineAt > 0 ? `${josa(esc(best.name), '이', '가')} 이겼어요!` : all.length > 1 && all.every(r => r.state !== 'race') ? '내가 이겼어요!' : '1등으로 들어왔어요!') : d.medal < 3 ? `${MEDALS[d.medal]}이에요!` : `${d.rank}등으로 들어왔어요`, note = d.had && d.record ? `내 최고 기록을 ${((d.had.ms - d.ms) / 1000).toFixed(2)}초 앞당겼어요.` : d.record ? '첫 기록이에요. 다음 판부터 이 기록이 유령 차로 함께 달려요.' : `내 최고 기록은 ${sec(d.had.ms)}예요.`;
        const news = [d.opened !== null && `${josa(TRACKS[d.opened].name, '이', '가')} 열렸어요!`, d.gift && '네 길에서 금메달을 모두 땄어요! 황금 레이스카를 받았어요'].filter(Boolean);
        return `${head(h)}<p>${note}${d.medal ? ` ${josa(MEDALS[d.medal - 1], '은', '는')} ${next}초 안이에요.` : ''}</p>${news.length ? `<div class="news">${news.map(n => `<p>${n}</p>`).join('')}</div>` : ''}${all ? together(all, d, mineAt, best) : `<ol class="board">${d.rows.map((r, i) => `<li class="${r.me ? 'me' : ''}"><span class="num">${i + 1}</span><img src="${icon(r.car)}" alt=""><span>${esc(r.name)}</span><em>${sec(round(r.sec * 1000))}</em></li>`).join('')}</ol>`}<p class="small">바퀴마다 ${d.laps.map(x => x.toFixed(2)).join(' · ')}초</p><ul class="pay">${d.parts.map(([n, v, m]) => `<li class="fresh"><span>${m < 3 ? `<i class="medal m${m}"></i>` : ''}${n}</span><span class="num">+${v}</span></li>`).join('')}${d.parts.length > 1 ? `<li class="all"><span>받은 동전</span><span class="num">+${num(d.pay)}</span></li>` : ''}</ul>${d.live ? `<div class="row stay">${live.room ? '<button type="button" class="go" data-do="lobby">한 판 더</button>' : ''}<button type="button" class="line" data-do="title">${live.room ? '나가기' : '첫 화면'}</button></div>` : `<div class="row stay"><button type="button" class="go" data-do="${d.opened !== null ? 'race' : 'again'}">${d.opened !== null ? `${TRACKS[d.opened].name} 달리기` : '한 번 더'}</button>${canBuy() ? '<button type="button" class="line" data-open="cars">새 차 사기</button>' : ''}<button type="button" class="line" data-do="title">첫 화면</button></div>`}`;
    },
    cars: () => `${head('차고', purse())}<ul class="fleet">${Object.entries(CARS).map(([k, c]) => {
        const have = me.cars.includes(k), on = me.car === k;
        return `<li class="${on ? 'on' : ''}${have || c.cost ? '' : ' shut'}"><img src="${icon(k)}" alt=""><div><b>${c.name}</b><p>${c.note}</p>${have || c.cost ? bars(c) : ''}</div>${on ? '<button type="button" disabled>타는 중</button>' : have ? `<button type="button" data-car="${k}">타기</button>` : c.cost ? `<button type="button" data-car="${k}"${me.coins < c.cost ? ' disabled' : ''} aria-label="${c.name} ${num(c.cost)}에 사기"><span class="cost">${num(c.cost)}</span></button>` : ''}</li>`;
    }).join('')}</ul>${foot()}`,
    rank: () => {
        const w = me.week, tabs = `<div class="tabs">${['합계', ...TRACKS.map(t => t.name)].map((n, i) => { const v = (i + 4) % 5; return v === 4 && window.GUEST ? '' : `<button type="button" data-tab="${v}" aria-pressed="${v === tab}">${n}</button>`; }).join('')}</div>`, none = `<p>${online ? `이번 주에는 아직 달린 ${window.GUEST ? '적이' : '사람이'} 없어요. 첫 기록을 남겨 보세요.` : '연결되면 순위가 보여요.'}</p>`;
        const list = tab === 4 ? (w.total.length ? `<ol class="board plain">${w.total.map((r, i) => `<li class="${r.me ? 'me' : ''}"><span class="num">${i + 1}</span><span>${esc(r.name)}</span><em>${r.points}점</em></li>`).join('')}</ol><p class="small">길마다 빠른 차례대로 10점, 7점, 5점…을 받아 더해요. 월요일마다 새로 시작해요.</p>` : none) : w.tracks[tab].length ? `<ol class="board">${w.tracks[tab].map((r, i) => `<li class="${r.me ? 'me' : ''}"><span class="num">${i + 1}</span><img src="${icon(CARS[r.car] ? r.car : 'red')}" alt=""><span>${esc(r.name)}</span><em>${sec(r.ms)}</em></li>`).join('')}</ol>` : none;
        return `${head(window.GUEST ? '이번 주 내 기록' : '이번 주 가족 순위')}${tabs}${list}${w.last && !window.GUEST ? `<p class="small">지난주 1등은 ${esc(w.last.name)}, ${w.last.points}점이에요.</p>` : ''}${foot()}`;
    },
};

/* ───────── 단추 ───────── */
const DO = {
    race, pause, title: toTitle, gather() { gather(); }, lobby: toRoom, ready() { live.tell({ ready: myself()?.state !== 'ready' }); }, quit() { live.tell({ quit: 1 }); stopCount(); toRoom(); }, resume() { if (run) show('play'); }, log() { unfold(!past); }, set() { open_('set'); }, retry() { wear(live.room ? live.room.track : here).then(ok => ok && lobby()); },
    again() { here = done.track; race(); }, music() { opt.music = !opt.music; hear(); }, fx() { opt.fx = !opt.fx; hear(); }, help() { opt.help = !opt.help; hear(); },
};
function hear() { store.set('opt', opt); sound.set(opt.music, opt.fx); turn(page); }
stage.addEventListener('click', e => {
    const b = e.target.closest('button'); if (!b || b.disabled) return; const d = b.dataset; sound.wake();
    if (d.do) DO[d.do](); else if (d.open) { tab = window.GUEST ? here : 4; open_(d.open); if (d.open === 'rank') connect(); } else if (d.track) look(+d.track); else if (d.road) live.tell({ track: +d.road }); else if (d.room) gather(d.room); else if (d.tab) { tab = +d.tab; turn('rank'); } else if (d.car) choose(d.car);
});

/* ───────── 떠나고 돌아오기 ───────── */
let lock = null;
function awake(on) {                                                          // 달리는 동안 화면이 꺼지지 않게
    if (!navigator.wakeLock || on === !!lock) return;
    if (on) lock = navigator.wakeLock.request('screen').catch(() => null); else { lock.then(l => l && l.release()).catch(() => { /* 이미 풀림 */ }); lock = null; }
}
let away = false;
function leave() { away = true; if (mode === 'room' && myself()?.state === 'ready') live.tell({ ready: false }); pause(); sound.sleep(); }      // 안 보는 동안 출발하지 않게
function wakeUp() { if (document.hidden) return; if (away) { away = false; sound.wake(); last = 0; } if (mode !== 'play' && performance.now() - seenAt > 60000) connect(); }      // 다른 기기에서 한 것을 맞춤
function bar() { stage.style.setProperty('--mc-bar', `${$('site-top').offsetHeight}px`); }
addEventListener('pagehide', () => { if (live.room) toTitle(); leave(); }); document.addEventListener('visibilitychange', () => { if (document.hidden) leave(); else wakeUp(); });
for (const n of ['focus', 'pageshow', 'online']) addEventListener(n, wakeUp);
addEventListener('pointerdown', () => { if (away) wakeUp(); }, true);
new ResizeObserver(bar).observe($('site-top')); addEventListener('resize', long);
if (window.LedgerApp) root.classList.add('in-app');
window.appTabHidden = leave; window.appGesture = () => ''; window.ledgerBack = back;

/* ───────── 돌리기 ───────── */
let last = 0, slowT = 0, slowN = 0;
function step(dt) {
    clock += dt; T.move(run ? clock : clock + 1000);
    if (mode === 'play' || run?.live && page === 'pause') { drive(dt); rivals(dt); if (run?.live && clock > start - 1) live.send(dt, car, clock - start); sound.run(car.v || car.back, car.drift && car.air <= 0, car.air > .08); } else sound.idle();
    toys(dt); VIEW.puff(dt);
}
function frame(now) {
    requestAnimationFrame(frame); if (!T || VIEW.view?.T !== T || !mine) return;
    const raw = last ? now - last : 16, dt = min(.05, raw / 1000), still = page === 'pause' && !run?.live; last = now;
    if (run?.live && start === GO) {                                          // 함께 달릴 때는 늘 진짜 시계대로. 화면을 덮어 두었다 돌아오면 그동안 차는 서 있던 것으로 침
        const late = GO + (performance.now() - run.go) / 1000 - clock; if (late > .25) clock += late - .25; const d2 = clamp(late, 0, .25), n = Math.ceil(d2 / .02); for (let i = 0; i < n; i++) step(d2 / n);
    } else if (!still) { if (dt > .02) { step(dt / 2); step(dt / 2); } else step(dt); }
    if (mode === 'play' && clock > start && raw < 400) { frames.push(raw); slowT += raw; if (++slowN === 90) { if (slowT / 90 > 21) VIEW.lighter(); slowT = slowN = 0; } }
    if (!still) camera(dt); VIEW.pose(mine, car, still ? 0 : dt, car.v - car.back); mine.visible = !(mode === 'play' && car.safe > 0 && clock * 9 % 1 < .35);      // 그냥 지나가는 동안은 깜빡임
   
    others.forEach((o, i) => { const g = ghosts[i]; if (g?.live) { VIEW.pose(o, g, still ? 0 : dt, g.v, run ? 1 - behind(g) * .72 : 1); o.visible = !g.out && !(g.gone < clock) && !(g.quiet && clock * 5 % 1 < .5); if (g.v > 1 && Math.random() < dt * 40 && (g.boost || g.drift) && !g.air) VIEW.dust(g, 1, g.boost ? 2 : 0); } else if (g) VIEW.pose(o, g, still ? 0 : dt, g.v, min(clamp((hypot(g.x - car.x, g.z - car.z) - .05) / .16, 0, 1), clamp((hypot(g.x - cam.position.x, g.z - cam.position.z) - .14) / .14, 0, 1))); });      // 내 차나 눈앞과 겹치면 비켜 줌
    VIEW.draw(still ? 0 : dt, clock, state); if (mode === 'play') hud(dt); else if (mode === 'room') bubbles();
}

VIEW.open(cv, stage); sound.set(opt.music, opt.fx); sound.music('menu');
here = clamp(store.get('here', 0), 0, me.open - 1); show('title'); title(); connect(); requestAnimationFrame(frame); wear(here);
/* 시험(tests/)에서 씀 */
window.minicar = { live, gather, toRoom, pick, touching, car, keys, pedal, step, race, look, show, open: open_, grid, choose, refresh: connect, VIEW, go() { stopCount(); start = clock; }, play() { run = { id: `car-test-${Date.now().toString(36)}`, bumps: 0 }; show('play'); }, get S() { return { mode, page, here, T, me, laps, ghosts, mine, others, trail, clock, start, over, rank, run, done, state, online, frames }; }, set me(v) { me = v; } };
