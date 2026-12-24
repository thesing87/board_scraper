// 심해 잠수정: 조작, 한 번의 잠수, 기지의 화면들, 저장. 값은 submarine-rules.js, 지형은 submarine-sea.js, 그리기는 submarine-view.js, 소리는 submarine-sound.js
// - 돈·키운 단계·잠수정·도감·가족 순위는 계정에 둠 (/api/games/submarine, 서버 submarine.py). 끝난 잠수는 보낼 줄에 세워 두어 연결이 끊겨도 잃지 않음
// - YeYe홈 앱: 다른 탭으로 옮기면 window.appTabHidden, 뒤로가기는 window.ledgerBack이 불림. 끌어내려 새로고침은 window.appGesture로 막음
import { BIGS, KINDS, SEAS, SUBS, UP, inSea, sum } from '/submarine-rules.js';
import { clamp, lerp, makeSea } from '/submarine-sea.js';
import * as VIEW from '/submarine-view.js';
import { sound } from '/submarine-sound.js';

const $ = id => document.getElementById(id), { sin, cos, min, max, abs, PI, hypot, exp, round } = Math, { V3, cam, U } = VIEW;
const app = $('app'), stage = $('stage'), cv = $('cv'), root = document.documentElement;
const esc = s => String(s).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`), num = n => Number(n).toLocaleString('ko-KR');
const icon = k => VIEW.ART('i-' + (SUBS[k] && k !== 'whale' ? SUBS[k].art : KINDS[k]?.as || k)), subIcon = k => VIEW.ART('i-' + SUBS[k].art);
const finger = matchMedia('(pointer: coarse)').matches;
const store = {
    get(k, d = null) { try { return JSON.parse(localStorage.getItem('submarine-' + k)) ?? d; } catch (e) { return d; } },
    set(k, v) { try { if (v === null) localStorage.removeItem('submarine-' + k); else localStorage.setItem('submarine-' + k, JSON.stringify(v)); } catch (e) { /* 저장이 막힌 곳에서는 그냥 넘어감 */ } },
};
const opt = { music: true, fx: true, help: true, drive: 'drag', ...store.get('opt', {}) };      // help: 건지기 도움, drive: 조종 방식. 왼손으로 끌어 drag는 앞·뒤와 돌기, rise는 떠오르기·가라앉기와 돌기. point는 마우스로 가리키는 곳으로 (PC만)
if (opt.drive === 'keys') opt.drive = 'rise';                                  // 잠깐 있던 '방향키로 몰기'를 고른 기기
if (finger && opt.drive === 'point') opt.drive = 'drag';
if (!finger && opt.drive === 'drag' && !store.get('picked')) opt.drive = 'point';      // PC의 처음 값. 전에 저장된 drag는 고른 것인지 알 수 없어, 방식을 직접 고른 적(picked)이 없으면 point로

/* ───────── 계정 ───────── */
const API = '/api/games/submarine';
const NEW = { me: 0, coins: 0, levels: { air: 0, hull: 0, engine: 0, bag: 0 }, subs: ['yellow'], sub: 'yellow', found: {}, legends: [false, false, false, false], seas: 1, dives: 0, deepest: 0, best: null, week: { rows: [], last: null } };
let me = { ...NEW, ...store.get('me', {}) }, online = false, seenAt = 0;      // 서버가 준 내 상태. 닿기 전에는 이 기기의 사본
async function call(body) {
    const res = await fetch(API, body
        ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), keepalive: true }      // keepalive: 창을 닫아도 마저 보냄
        : { cache: 'no-store', signal: AbortSignal.timeout?.(8000) });
    const data = await res.json();
    if (!res.ok) throw Object.assign(new Error((data.message || '').replace(/^❌ /, '')), { status: res.status });
    return data;
}
function learn(s) {
    me = Object.fromEntries(Object.keys(NEW).map(k => [k, s[k] ?? NEW[k]])); online = true; store.set('me', me);
    return s;
}
/* 끝난 잠수를 줄에 세우고 차례로 보냄. 닿지 않으면 줄에 남겨 두었다가 다음에 다시 (서버는 같은 잠수를 한 번만 셈) */
function queue(id, result) { store.set('unsent', [...store.get('unsent', []), { who: me.me, id, result }].slice(-20)); }
let sending = Promise.resolve();
const flush = () => sending = sending.catch(() => { /* 앞의 것은 앞에서 다룸 */ }).then(async () => {
    for (const x of store.get('unsent', [])) {
        if (me.me && x.who && x.who !== me.me) continue;                      // 같은 기기를 쓰는 다른 가족의 것
        try { learn(await call({ action: 'finish', run: x.id, result: x.result })); } catch (e) { if (e.status !== 400) throw e; }
        store.set('unsent', store.get('unsent', []).filter(y => y.id !== x.id));
    }
});
async function connect() {
    seenAt = performance.now();
    try { learn(await call()); await flush(); } catch (e) {
        if (e.status === 401 && !window.GUEST) { location.reload(); return; }                  // 로그인이 풀림: 서버가 로그인 창으로 보냄
        online = false;
    }
    if (mode !== 'play') { port(); aboard(); if (['shop', 'subs', 'book', 'rank'].includes(page)) turn(page); }
}
/* 키우기·잠수정 사기: 서버가 돈을 셈하므로 닿을 때만 */
let busy = false;
async function buy(body) {
    if (busy) return; busy = true;
    try { await flush(); learn(await call(body)); sound.coin(); } catch (e) { toast(e.status ? e.message : '연결되지 않아 지금은 바꿀 수 없어요'); }
    busy = false; port(); turn(page);
}

const stat = k => { const v = UP[k].v[me.levels[k]], s = SUBS[me.sub]; return k === 'air' ? v + s.air : k === 'engine' ? v * s.engine : k === 'bag' ? v + s.bag : v; };
const canEnter = i => i < me.seas && me.levels.hull >= SEAS[i].hull;

/* ───────── 한 번의 잠수 ───────── */
const sub = { p: V3(0, -5, -4), v: V3(), yaw: 0, pitch: 0, roll: 0, go: 0, turn: 0 }, nose = V3(0, 0, -1), T1 = V3(), T2 = V3(), rel = V3(), camP = V3(0, -4, 6), camL = V3(0, -5, -6);
let mode = 'port', page = '', here = 0, sea = null, seas = [];                // here: 기지에서 보고 있는 바다, sea: 지금 그려진 바다
let fish = [], loot = [], jelly = [], bigs = [], bag = [], run = null;        // bag: [[이름, 크기 0~100]], run: {id, met, secs}
let air = 75, aimed = null, hold = 0, left = false, ping = 9, pingAt = 9, shake = 0, deepest = 0, told = {}, sinceHit = 9, hot = 0, fps = store.get('fps', 0);
/* 글자와 수로 된 자리를 움직일 수 있게 */
function wake(live) {
    fish = live.fish; loot = live.loot; jelly = live.jelly; bigs = live.bigs;
    for (const f of fish) { f.p = V3(f.school.home.x + f.o[0], f.school.home.y, f.school.home.z + f.o[2]); f.v = V3(1, 0, 0); f.gone = 0; }
    for (const o of loot) { o.p = V3(o.x, o.y, o.z); o.gone = 0; }
    for (const j of jelly) { j.p = V3(j.x, j.y, j.z); j.hurt = 0; }
    for (const b of bigs) { b.p = V3(b.home[0] + cos(b.a) * b.wide, b.home[1], b.home[2] + sin(b.a) * b.wide); b.v = V3(0, 0, 1); b.mad = b.rest = 0; }
}
let wearing = 0;
const aboard = () => { if (sea && !run && VIEW.view && VIEW.view.subKey !== me.sub) VIEW.board(me.sub); };      // 다른 기기에서 바꿔 탄 잠수정도 첫 화면에 보이게
/* 바다 i의 옷을 입힘 (그림을 받는 동안에는 지금 바다가 그대로 보임) */
async function wear(i) {
    const turnNo = ++wearing; app.classList.add('busy'); $('fail').hidden = true;
    try {
        const s = seas[i] ||= makeSea(i), live = s.live(me.dives + 1);
        await VIEW.dress(s, live, me.sub, () => turnNo === wearing);
        if (turnNo !== wearing) return false;
        sea = s; wake(live); aboard(); app.classList.add('ready');
    } catch (e) { if (turnNo === wearing) $('fail').hidden = false; console.error(e); return false; } finally { if (turnNo === wearing) app.classList.remove('busy'); }
    return true;
}
async function dive() {
    if (mode === 'play' || busy) return;
    if (!canEnter(here)) { toast(here < me.seas ? '선체를 더 키워야 들어갈 수 있어요' : '아직 열리지 않은 바다예요'); return; }
    sound.wake();
    if (sea?.index !== here) { if (!await wear(here)) return; } else { const live = sea.live(me.dives + 1); wake(live); VIEW.lay(live); }
    if (VIEW.view.subKey !== me.sub) await VIEW.board(me.sub);
    run = { id: `sub-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`, met: false, secs: 0 };
    Object.assign(sub, { yaw: 0, pitch: -.1, roll: 0, go: 0, turn: 0 }); sub.p.set(0, here ? -8 : -4.2, -3); sub.v.set(0, 0, 0); camP.set(0, sub.p.y + 2.5, 6); camL.set(0, sub.p.y, -9);
    air = stat('air'); bag = []; aimed = null; hold = 0; left = false; ping = pingAt = 9; shake = 0; frames = []; deepest = 0; sinceHit = 9; hot = 0; told = {};
    show('play'); sound.dive(); if (here === 2) sound.fire();
    if (teach(!me.dives)) { if (!me.dives) later(16, '물고기와 보물에 다가가면 저절로 건져요', 4); }
    else if (!finger && opt.drive === 'rise' && !store.get('picked') && !store.get('point-told')) { store.set('point-told', 1); say('마우스로 가리키는 곳으로 가는 방식도 있어요. 잠깐 멈추면 바꿀 수 있어요', 5); }
    else if (opt.drive === 'drag' && store.get('drive-told') !== 2) { store.set('drive-told', 2); say('끌어서 위아래로 가는 방식도 있어요. 잠깐 멈추면 바꿀 수 있어요', 5); }
    else say(limitOf() < 66 ? `${num(stat('hull'))}m까지 내려갈 수 있어요` : `${SEAS[here].name}로 내려가요`, 3);
}
/* 조종 방식마다 처음 몰 때 한 번 알려 줌 */
function teach(again) {
    const two = opt.drive === 'rise', point = opt.drive === 'point', k = point ? 'hands-point' : two ? 'hands-rise' : 'hands'; if (store.get(k) && !again) return false;
    store.set(k, 1); hints = [];
    if (point) { say('가고 싶은 곳을 마우스로 누르고 있으면 그리로 가요', 5); later(6, 'E로 똑바로 떠오르고 Q로 가라앉아요', 4); }
    else if (two) { say(finger ? '오른손 단추로 앞뒤로 가요' : 'W로 앞으로, S로 뒤로 가요', 5); later(6, finger ? '왼손으로 끌어 돌고, 떠오르고 가라앉아요' : '화살표 키로 돌고, 떠오르고 가라앉아요', 4); }
    else { say(finger ? '왼손으로 끌어 앞으로 가고 돌아요' : '화살표 키로 앞뒤로 가고 돌아요', 5); later(6, finger ? '오른손 단추로 떠오르고 가라앉아요' : 'E로 떠오르고 Q로 가라앉아요', 4); }
    later(11, `${finger ? '음파 단추를' : point ? '스페이스나 마우스 오른쪽 단추를' : '스페이스를'} 누르면 보물 자리가 보여요`, 4); return true;
}
const limitOf = () => stat('hull') - SEAS[sea.index].base;                    // 바다 안에서 버티는 깊이
let hints = []; const later = (sec, s, long) => hints.push({ at: clock + sec, s, long });
function hurt(n, why) { air = max(0, air - n); shake = .5; sinceHit = 0; say(`${why} 산소 -${n}`, 2, true); navigator.vibrate?.(60); }
/* 짐칸이 가득 차면 더 값진 것만 건지고, 가장 싼 것을 놓아줌 (산소가 닿는 데까지 더 좋은 것을 찾을 까닭이 생김) */
const full = () => bag.length >= stat('bag');
const least = () => full() ? KINDS[bag[cheap()][0]].pay : 0;                  // 이보다 값진 것만 건짐
const cheap = () => bag.reduce((a, b, i) => KINDS[b[0]].pay < KINDS[bag[a][0]].pay ? i : a, 0);
function gain(o) {
    const K = KINDS[o.k], legend = o.k === SEAS[sea.index].legend, out = full() ? bag.splice(cheap(), 1)[0] : null;
    bag.push([o.k, o.size]); o.gone = .001; VIEW.blow(sub.p, 8, 1, .15); sound.get(legend ? 3 : /^chest/.test(o.k) ? 2 : K.n ? 0 : 1); navigator.vibrate?.(legend ? [30, 50, 90] : 18); drawBag(true);
    const first = !me.found[o.k] && bag.filter(b => b[0] === o.k).length === 1;
    if (legend) say(`${K.name}! ${sea.index ? '기지' : '배'}까지 무사히 올라가요`, 4); else if (out) say(`${withObj(KINDS[out[0]].name)} 놓아주고 ${K.name} +${num(K.pay)}`, 1.6); else if (full()) say('짐칸이 가득 찼어요. 이제 더 값진 것만 바꿔 담아요', 3); else say(`${first ? '새로 찾은 ' : ''}${K.name} +${num(K.pay)}`, first ? 2 : 1.2);
}
function sonar() {
    if (mode !== 'play' || pingAt < 5) return;
    pingAt = ping = 0; VIEW.ping.at(sub.p); sound.ping();
    for (const b of bigs) {
        const B = BIGS[b.k], d = b.p.distanceTo(sub.p) - B.len * .4;
        if (d < 30 && b.k === SEAS[sea.index].big && !run.met) { run.met = true; say(B.say + (me.found[b.k] ? '' : ' 도감에 적었어요'), 3); if (b.k === 'whale') sound.whale(); }
        if (B.angry && d < 15) { b.mad = 0; b.rest = 7; if (run.met && b.k === SEAS[sea.index].big && told.fled) say(`${B.name}가 놀라 달아나요`, 1.6); else if (b.k !== SEAS[sea.index].big) say(`${B.name}가 놀라 달아나요`, 1.6); told.fled = true; }
    }
}
/* 잠수가 끝남: 돌아왔으면 모두, 구조되면 짐의 반만. 서버와 같은 셈을 먼저 이 기기에서 해서 바로 보여 주고, 보낸 뒤 서버 것으로 맞춤 */
function end(safe) {
    const S = SEAS[sea.index], lost = safe ? 0 : bag.length - Math.ceil(bag.length / 2), items = bag.slice(0, bag.length - lost), pay = sum(items), legend = safe && items.some(b => b[0] === S.legend);
    const result = { sea: sea.index, sub: me.sub, items, safe, met: run.met, depth: round(S.base + deepest), secs: round(run.secs) };
    const all = [...inSea(sea.index), S.big], had = all.every(k => me.found[k]), fresh = [], found = { ...me.found };
    for (const [k, size] of [...items, ...(run.met ? [[S.big, 0]] : [])]) { if (!found[k]) fresh.push(k); found[k] = [(found[k]?.[0] || 0) + 1, max(found[k]?.[1] || 0, size)]; }
    const full = !had && all.every(k => found[k]) ? S.page : 0, legends = me.legends.map((v, i) => v || legend && i === sea.index), before = me.seas; let open = 1; while (open < SEAS.length && legends[open - 1]) open++;
    done = { sea: sea.index, items, lost, safe, pay, fresh, page: full, first: legend && !me.legends[sea.index], opened: open > before ? open - 1 : null, record: me.best && pay > me.best.pay, deep: result.depth };
    me = { ...me, coins: me.coins + pay + full, found, legends, seas: open, dives: me.dives + 1, deepest: max(me.deepest, result.depth), best: pay > (me.best?.pay || 0) ? { pay, sea: S.name } : me.best }; store.set('me', me);
    queue(run.id, result); flush().then(() => { if (page === 'shop') turn(page); port(); }).catch(e => { if (e.status === 401 && !window.GUEST) location.reload(); online = false; });
    const f = frames.filter(x => x > 0); if (f.length > 200) { fps = round(1000 / (f.reduce((a, b) => a + b, 0) / f.length)); store.set('fps', fps); }
    if (done.opened !== null) here = done.opened; store.set('here', here);
    run = null; sound.home(); if (legend) sound.grand(); else sound.done(safe);
    open_('done');
}
let done = null, frames = [];

/* ───────── 손가락 · 마우스 · 자판 ─────────
   왼손은 화면 아무 데나 끌고, 오른손은 단추. 끄는 만큼 빨라짐
   끌어서 앞뒤(drag): 끌어서 앞·뒤·돌기, 단추는 떠오르기·가라앉기·음파 (자판은 화살표나 WASD, E·Q, 스페이스)
   끌어서 위아래(rise): 끌어서 떠오르기·가라앉기·돌기, 단추는 앞으로·뒤로·음파 (자판은 화살표, W·S, 스페이스)
   마우스로 가리키기(point, PC만): 왼쪽 단추나 W를 누르고 있으면 커서 쪽으로, S 뒤로, E·Q 떠오르기·가라앉기, A·D 돌기, 스페이스나 오른쪽 단추 음파. 화살표만으로도 몰 수 있음 */
let touch = null; const keys = {}, pad = { up: false, down: false, fore: false, aft: false };
/* 마우스로 가리키기: 커서 자리 (화면 가운데가 0, 끝이 1. y는 위가 +). go: 왼쪽 단추를 누르고 있음, on: 지금 그쪽으로 가는 중. 단추 둘을 함께 누르면 pointerdown은 처음 한 번만 오므로 buttons를 봄 */
const cur = { id: null, x: 0, y: 0, go: false, on: false };
function cursor(e) {
    if (cur.id !== null && e.pointerId !== cur.id) return;
    const b = stage.getBoundingClientRect(); cur.x = clamp((e.clientX - b.left) / b.width * 2 - 1, -1, 1); cur.y = clamp(1 - (e.clientY - b.top) / b.height * 2, -1, 1); cur.go = cur.id !== null && !!(e.buttons & 1);
}
addEventListener('pointermove', cursor, true);
for (const t of ['pointerup', 'pointercancel']) addEventListener(t, e => { if (e.pointerId === cur.id) { cur.id = null; cur.go = false; } }, true);
cv.addEventListener('mousedown', e => { if (e.button === 2 && opt.drive === 'point') sonar(); });
cv.addEventListener('pointerdown', e => {
    if (mode === 'play' && opt.drive === 'point') { if (cur.id === null) { cur.id = e.pointerId; cursor(e); try { cv.setPointerCapture(e.pointerId); } catch (x) { /* 이미 뗀 손가락 */ } } return; }
    if (mode !== 'play' || touch) return;
    touch = { id: e.pointerId, x0: e.clientX, y0: e.clientY, x: 0, y: 0 };
    try { cv.setPointerCapture(e.pointerId); } catch (x) { /* 이미 뗀 손가락 */ }
    stick();
});
cv.addEventListener('pointermove', e => {
    if (!touch || e.pointerId !== touch.id) return;
    const R = 74, d0 = hypot(e.clientX - touch.x0, e.clientY - touch.y0); let x = e.clientX - touch.x0, y = e.clientY - touch.y0;
    if (d0 > R) { touch.x0 += x * (1 - R / d0); touch.y0 += y * (1 - R / d0); x *= R / d0; y *= R / d0; }      // 멀리 끌면 가운데가 따라옴
    touch.x = x / R; touch.y = y / R; stick();
});
for (const t of ['pointerup', 'pointercancel']) cv.addEventListener(t, e => { if (touch && e.pointerId === touch.id) { touch = null; stick(); } });
/* 오른손 단추: 가장 가까운 단추를 누른 것으로 침. 위아래 두 단추는 손가락을 떼지 않고 미끄러져 바꿔도 됨. 음파는 누르는 순간 한 번 */
const pads = $('pads'), held = new Map(), shown = () => [...pads.children].filter(b => b.offsetWidth); pads.classList.toggle('keyed', !finger);      // keyed: 단추에 자판 이름도 적음
function press() { const on = new Set(held.values()); for (const k in pad) pad[k] = on.has(k); for (const b of pads.children) b.classList.toggle('on', on.has(b.id)); }
function onPad(e, from) {
    let far = 1e9, k = ''; for (const b of from) { const r = b.getBoundingClientRect(), d = hypot(max(0, abs(e.clientX - r.x - r.width / 2) - r.width / 2), max(0, abs(e.clientY - r.y - r.height / 2) - r.height / 2)); if (d < far) { far = d; k = b.id; } }
    if (held.get(e.pointerId) !== k) { held.set(e.pointerId, k); press(); if (k === 'sonar') sonar(); }
}
pads.addEventListener('pointerdown', e => { e.preventDefault(); if (mode !== 'play') return; try { pads.setPointerCapture(e.pointerId); } catch (x) { /* 이미 뗀 손가락 */ } onPad(e, shown()); });
pads.addEventListener('pointermove', e => { if (held.has(e.pointerId) && held.get(e.pointerId) !== 'sonar') onPad(e, shown().filter(b => b.id !== 'sonar')); });
for (const t of ['pointerup', 'pointercancel', 'lostpointercapture']) pads.addEventListener(t, e => { if (held.delete(e.pointerId)) press(); });
for (const el of [cv, pads]) { el.addEventListener('touchstart', e => e.preventDefault(), { passive: false }); el.addEventListener('contextmenu', e => e.preventDefault()); }      // 휙 뗀 뒤 다음 단추가 안 눌리는 일을 막음
/* 멈춤: 다른 손가락이 화면을 누르고 있으면 click이 오지 않아 손을 떼는 순간을 씀 */
{ const b = document.querySelector('#hud [data-do=pause]'); b.addEventListener('pointerup', e => { const r = b.getBoundingClientRect(); if ((held.size || touch) && e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom) pause(); }); }
function stick() {
    const s = $('stick'); s.classList.toggle('on', !!touch); if (!touch) return;
    const b = stage.getBoundingClientRect(); s.style.transform = `translate(${touch.x0 - b.left}px,${touch.y0 - b.top}px)`; s.firstElementChild.style.transform = `translate(${touch.x * 40}px,${touch.y * 40}px)`;
}
addEventListener('keydown', e => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (mode === 'play' && /^(Arrow|Space)/.test(e.code)) e.preventDefault();
    if (e.repeat) return;
    keys[e.code] = 1;
    if (e.code === 'Space') sonar();
    if (e.code === 'Escape' && !document.fullscreenElement) back();
});
addEventListener('keyup', e => { delete keys[e.code]; });
const release = () => { for (const k in keys) delete keys[k]; held.clear(); press(); touch = cur.id = null; cur.go = cur.on = false; stick(); };
addEventListener('blur', release);

/* ───────── 매 순간 ───────── */
const RISE = .7, BACK = .5;                                                    // 떠오르고 가라앉는 빠르기와 뒤로 가는 빠르기 (앞으로 가는 빠르기에 견주어)
const MORE = .2;                                                               // 끌어서 위아래(rise): 끝까지 끌면 위아래와 돌기가 이만큼 더 빠름. 조금 끌 때는 거의 같게
const wrap = a => a - 2 * PI * round(a / 2 / PI);
/* 마우스로 가리키기: 커서를 지나는 선이 카메라에서 22m 나아간 자리(잠수정 앞 14m쯤)로 감. 옆으로 벗어난 만큼 빨리 돌고, 많이 돌 때는 늦춰 빙빙 돌지 않게. 위아래는 그 자리로 곧게 가는 빠르기.
   커서가 잠수정 몸 위에 있으면 곧바로 앞으로 (잠수정은 화면 가운데보다 조금 아래에 있어, 그대로 두면 가라앉음) */
const way = V3(0, 0, -1), dead = a => Math.sign(a) * max(0, abs(a) - .035);     // way: 잠수정에서 커서 쪽, dead: 가운데 2도는 곧바로 앞으로
function heading() {
    const h = Math.tan(cam.fov * PI / 360); T1.copy(camL).sub(camP).normalize(); T2.set(-T1.z, 0, T1.x).normalize(); rel.crossVectors(T2, T1);      // 카메라의 앞, 오른쪽, 위
    way.copy(sub.p).sub(camP); const z = way.dot(T1), off = z > 1 ? hypot(cur.x * h * cam.aspect - way.dot(T2) / z, cur.y * h - way.dot(rel) / z) * z / 1.15 : 9, k = clamp(off / .6 - .7, 0, 1);      // off: 커서가 잠수정 가운데에서 벗어난 만큼 (1이면 몸의 가장자리)
    way.copy(T1).addScaledVector(T2, cur.x * h * cam.aspect).addScaledVector(rel, cur.y * h).normalize().multiplyScalar(22).add(camP).sub(sub.p).normalize();
    const side = wrap(Math.atan2(-way.x, -way.z) - sub.yaw), tilt = way.y / hypot(way.x, way.z), go = min(1, RISE / abs(tilt)) * clamp(1.25 - abs(side) * .8, .35, 1);
    return { x: -clamp(dead(side) * k * 2.4 / 1.75, -1, 1), go, rise: clamp(dead(tilt) * k * go / RISE, -1, 1) };
}
/* 건지기 도움이 볼 것: 앞쪽 10m 안의 가장 가까운 것. 쫓기거나 돌아갈 산소가 빠듯하면 늦추지 않음 */
function ahead(way, wide) {                                                    // way: 앞으로 볼 쪽, wide: 그쪽에서 얼마나 벗어난 것까지 볼지 (cos)
    if (!opt.help || air < 14 + max(hypot(sub.p.x, sub.p.z), -sub.p.y / RISE) / stat('engine') * 1.2 || bigs.some(b => b.mad > 0)) return null;
    if (aimed && !aimed.gone) return aimed;
    let best = null, bd = 10; const over = least(), low = -limitOf() - 1;
    for (const list of [fish, loot]) for (const o of list) { if (o.gone || o.p.y < low || KINDS[o.k].pay <= over) continue; rel.copy(o.p).sub(sub.p); const d = rel.length(); if (d < bd && rel.dot(way) > d * wide) { bd = d; best = o; } }
    return best;
}
function steer(dt, t) {
    const two = opt.drive === 'rise', point = opt.drive === 'point', key = (a, b) => keys[a] || keys[b] ? 1 : 0, kx = key('ArrowRight', 'KeyD') - key('ArrowLeft', 'KeyA'), ky = two ? key('KeyS') - key('KeyW') : point ? max(key('ArrowDown', 'KeyS'), pad.aft ? 1 : 0) - key('ArrowUp') : key('ArrowDown', 'KeyS') - key('ArrowUp', 'KeyW');
    const hand = two ? { x: kx || (touch ? touch.x : 0), y: ky || pad.aft - pad.fore } : kx || ky || !touch ? { x: kx, y: ky } : touch;
    const curve = (v, k) => Math.sign(v) * Math.pow(max(0, abs(v) - .1) / .9, k), ease = k => 1 - exp(-dt * k), more = v => two ? v * (1 + MORE * abs(v)) : v;      // 가운데 가까이는 비워 두어, 앞으로 밀 때 옆으로 새지 않게
    let x = curve(hand.x, 1.35), go = -curve(hand.y, 1.1); const tap = max(pad.up ? 1 : 0, key('KeyE', two && 'ArrowUp')) - max(pad.down ? 1 : 0, key('KeyQ', two && 'ArrowDown')), top = stat('engine'); let rise = tap || (two && touch ? -curve(touch.y, 1.35) : 0);
    cur.on = point && ky <= 0 && (cur.go || !!keys.KeyW); if (cur.on) { const to = heading(); go = to.go; if (!kx) x = to.x; if (!tap) rise = to.rise; }      // A·D와 E·Q를 함께 누르면 그쪽이 먼저, 뒤로를 누르면 커서를 따라가지 않음
    let slow = 1, pull = 0, lift = 0; const o = go > 0 || rise ? cur.on ? ahead(way, .8) : ahead(nose, .6) : null;      // 도움: 가까울수록 늦추고, 앞으로 가는 동안 그쪽으로 조금 돌리고 높이를 맞춤
    if (o) { rel.copy(o.p).sub(sub.p); const f = clamp(go * 2, 0, 1); slow = min(1, max(4.2, rel.length() * .9 - .3) / top); pull = clamp(wrap(Math.atan2(-rel.x, -rel.z) - sub.yaw), -.6, .6) * 1.3 * f * (1 - abs(x) * .7); lift = clamp(rel.y * 1.2, -3.5, 3.5) * f * (1 - abs(rise)); }
    sub.turn = lerp(sub.turn, -more(x) * 1.75 + pull, ease(6)); sub.yaw += sub.turn * dt; sub.pitch = lerp(sub.pitch, rise * .42 + lift * .08, ease(3.6)); sub.roll = lerp(sub.roll, sub.turn * .26, ease(4)); sub.go = lerp(sub.go, (go > 0 ? go : go * BACK) * slow, ease(go ? 3 : 3.6));
    nose.set(-sin(sub.yaw) * cos(sub.pitch), sin(sub.pitch), -cos(sub.yaw) * cos(sub.pitch)); T1.set(-sin(sub.yaw), 0, -cos(sub.yaw)).multiplyScalar(top * sub.go); T1.y = more(rise) * top * RISE * slow + lift;
    if (abs(sub.go) > .06) {                                                  // 앞에 언덕이 있으면 저절로 넘어감 (가라앉는 중이면 바닥에 더 붙어서)
        const s = Math.sign(sub.go), hill = max(...[3, 7].map(k => sea.floorAt(sub.p.x - sin(sub.yaw) * k * s, sub.p.z - cos(sub.yaw) * k * s))) + (rise < -.3 ? 1.4 : 2.2) - sub.p.y; if (hill > 0) T1.y = max(T1.y, min(hill * 1.8, top * .95));
    }
    sub.v.lerp(T1, ease(3.4)); sub.p.addScaledVector(sub.v, dt);
    const b = sea.hit(sub.p, 1.15); if (b > .06 && sinceHit > 1) { sinceHit = .4; shake = max(shake, .18); sound.thud(); }
    if (sub.p.y > -1.6) { sub.p.y = -1.6; sub.v.y = min(0, sub.v.y); }
    const deep = -sub.p.y, over = deep - limitOf(); deepest = max(deepest, deep); sinceHit += dt; run.secs += dt;
    air -= dt * (over > 0 ? 3.5 : 1);
    if (over > 0) { sub.p.y += min(over, 3) * dt * 1.2; if (!(told.deep > t)) { told.deep = t + 4; say('선체가 삐걱거려요! 더 깊은 곳은 선체를 키운 뒤에', 3, true); sound.creak(); shake = max(shake, .25); } }
    // 뜨거운 물기둥: 위로 밀려나고 산소가 줄어듦
    let near = 99; hot = max(0, hot - dt);
    for (const h of sea.vents) {
        const d = hypot(sub.p.x - h.x, sub.p.z - h.z), up = sub.p.y - h.y; near = min(near, hypot(d, max(0, up - h.h, -up)));
        if (d < h.r + 1.3 && up > -1 && up < h.h) { sub.v.y += 30 * dt * (1 - up / h.h / 1.4); if (!hot) { hot = 1.6; hurt(6, '뜨거운 물기둥이에요!'); sound.hit(); } }
    }
    sound.sea(max(abs(sub.go), abs(rise) * .6), clamp(deep / 66, 0, 1), near);
    const far = hypot(sub.p.x, sub.p.z); if (far > 13 || deep > 14) left = true;
    if (left && far < 5.4 && deep < (sea.index ? 11 : 6.5)) { end(true); return false; }
    if (air <= 0) { end(false); return false; }
    if (air < 20 && !(told.low <= air)) { told.low = max(0, air - 5); if (air > 16) say(`산소가 얼마 남지 않았어요. ${sea.index ? '기지' : '배'}로 돌아가요`, 2, true); sound.low(); }
    if (hints[0]?.at < clock) { const h = hints.shift(); say(h.s, h.long); }
    if (sub.go > .3 && Math.random() < dt * 14 * sub.go) VIEW.blow(T1.copy(nose).multiplyScalar(-1.9).add(sub.p), 1);
    return true;
}
/* 기지에서: 잠수정이 천천히 떠 있고 카메라가 옆에서 봄 */
function rest(dt, t) {
    const y = sea.index ? -12 : -11; sub.p.set(0, y + sin(t * .7) * .25, -16); sub.yaw = .5; sub.pitch = .05; sub.roll = sin(t * .6) * .05; sub.go = .35; sub.v.set(0, 0, 0); nose.set(-sin(.5), 0, -cos(.5));
    if (Math.random() < dt * 5) VIEW.blow(T1.copy(nose).multiplyScalar(-1.9).add(sub.p), 1);
    const tall = VIEW.W < VIEW.HH, a = 2.62 + sin(t * .11) * .28, d = tall ? 8.6 : 6.9;
    camP.set(sub.p.x + sin(a) * d, y + .8 + sin(t * .2) * .4, sub.p.z + cos(a) * d); camL.set(sub.p.x + (tall ? 0 : 2.6), sub.p.y + (tall ? -.5 : .2), sub.p.z);
}
function follow(dt) {                                                         // 카메라: 잠수정 뒤를 조금 늦게 따라감
    const back = VIEW.W < VIEW.HH ? 8.6 : 7.4; T1.set(sin(sub.yaw), 0, cos(sub.yaw)).multiplyScalar(back * cos(sub.pitch * .55)).add(sub.p); T1.y += 2.5 - sin(sub.pitch) * back * .62; T1.y = clamp(T1.y, sea.floorAt(T1.x, T1.z) + 1.1, -.7); sea.clearView(sub.p, T1);
    camP.lerp(T1, 1 - exp(-dt * 5)); camP.y = max(camP.y, sea.floorAt(camP.x, camP.z) + .7); T2.copy(nose).multiplyScalar(7).add(sub.p); T2.y += .5; camL.lerp(T2, 1 - exp(-dt * 7));
}
function swim(dt, t) {
    const play = mode === 'play';
    for (const f of fish) {
        const K = KINDS[f.k];
        if (f.gone) { if (f.gone < 1) { f.gone = min(1, f.gone + dt * 3); f.p.lerp(sub.p, f.gone * .5); } continue; }
        const s = f.school, a = t * .16 + s.a, h = s.home; T1.set(h.x + sin(a) * 8, h.y + sin(a * 1.7) * 1.2, h.z + cos(a * .8) * 8);
        T2.set(sin(t * .5 + f.t) * 1.2 + f.o[0], sin(t * .7 + f.t * 2) * .6 + f.o[1], cos(t * .45 + f.t) * 1.2 + f.o[2]).add(T1).sub(f.p); if (K.low) T2.y = 0;
        const want = min(1, T2.length() / 3); T2.normalize().multiplyScalar(K.v * (.45 + want * .7));
        if (play) { rel.copy(f.p).sub(sub.p); const d = rel.length(); if (d < 6) T2.addScaledVector(rel, (6 - d) * .16 * K.v / max(d, .5)); }      // 다가가면 조금 달아남
        f.v.lerp(T2, 1 - exp(-dt * 2)); f.p.addScaledVector(f.v, dt);
        const y = sea.floorAt(f.p.x, f.p.z) + (K.low ? .3 : max(1, K.len * .6)); if (f.p.y < y || K.low) f.p.y = y; if (f.p.y > -2) f.p.y = -2;
    }
    for (const o of loot) if (o.gone && o.gone < 1) o.gone = min(1, o.gone + dt * 2.6);
    for (const j of jelly) j.p.y = j.y + sin(t * .4 + j.t) * 1.3;
    for (const b of bigs) if (!play || !BIGS[b.k].angry) patrol(b, dt, t);
}
const girth = b => b.k === 'levi' ? 2 : b.k === 'whale' ? 2.6 : 1.4;
function patrol(b, dt, t) {
    const v = BIGS[b.k].v * (BIGS[b.k].angry ? .47 : 1), a = t * v / b.wide * .95 + b.a;
    T1.set(b.home[0] + cos(a) * b.wide, b.home[1] + sin(a * 2) * 2, b.home[2] + sin(a) * b.wide).sub(b.p).clampLength(0, v);
    b.v.lerp(T1, 1 - exp(-dt * 1.4)); b.p.addScaledVector(b.v, dt); sea.hit(b.p, girth(b));
}
function foes(dt, t) {
    for (const b of bigs) {
        const B = BIGS[b.k]; if (!B.angry) continue;
        const roof = sea.index ? -12 : -20, d = b.p.distanceTo(sub.p); b.rest = max(0, b.rest - dt);
        if (b.rest > 0) { T1.copy(b.p).sub(sub.p).normalize().multiplyScalar(d < 24 ? 7 : 2.5); T1.y *= .3; b.v.lerp(T1, 1 - exp(-dt * 2)); b.p.addScaledVector(b.v, dt); sea.hit(b.p, girth(b)); if (b.p.y > roof) b.p.y = roof; continue; }
        if (b.mad <= 0 && d < B.see && sub.p.y < roof) { b.mad = 6; say(B.near, 2.2, true); sound.roar(b.k === 'levi' || b.k === 'gsquid' ? 1 : .6); }
        if (b.mad > 0) {
            b.mad -= dt; T1.copy(sub.p).sub(b.p).normalize().multiplyScalar(B.v); b.v.lerp(T1, 1 - exp(-dt * 2.2)); b.p.addScaledVector(b.v, dt); sea.hit(b.p, girth(b)); if (b.mad <= 0) b.rest = 4;
            T2.copy(b.v).normalize(); T1.copy(T2).multiplyScalar(B.len * .4).add(b.p);      // 입의 자리
            if (T1.distanceTo(sub.p) < 2.4 || d < 2.6) {
                b.mad = 0; b.rest = 6; sub.v.addScaledVector(T2, 9); hurt(B.bite, B.hit); sound.bite();
                const last = bag.at(-1); if (last && last[0] !== SEAS[sea.index].legend) { bag.pop(); drawBag(); }      // 짐 하나를 떨어뜨림 (전설의 보물은 빼고)
            }
        } else patrol(b, dt, t);
    }
    for (const j of jelly) { j.hurt = max(0, j.hurt - dt); if (!j.hurt && j.p.distanceTo(sub.p) < 1.1 + j.s * .42) { j.hurt = 2; T1.copy(sub.p).sub(j.p).normalize(); sub.v.addScaledVector(T1, 6); hurt(6, '해파리에 쏘였어요!'); sound.hit(); } }
}
function catching(dt) {
    let best = null, bd = 1e9; const over = least();
    {
        for (const o of loot) { if (o.gone || KINDS[o.k].pay <= over) continue; const d = o.p.distanceTo(sub.p); if (d < 4.6 && d - 3 < bd) { bd = d - 3; best = o; } }
        for (const f of fish) { if (f.gone || KINDS[f.k].pay <= over) continue; rel.copy(f.p).sub(sub.p); const d = rel.length(); if (d < 6.2 && rel.dot(nose) > d * .5 && d < bd) { bd = d; best = f; } }
        if (aimed && aimed !== best && !aimed.gone && KINDS[aimed.k].pay > over) { rel.copy(aimed.p).sub(sub.p); const d = rel.length(); if (d < 7 && (!aimed.school || rel.dot(nose) > d * .3)) best = aimed; }      // 노리던 것을 쉽게 놓지 않음
    }
    if (best !== aimed) { aimed = best; hold = 0; }
    if (!best) return;
    hold += dt / (best.school ? .75 : .6); if (hold >= 1) { gain(best); aimed = null; hold = 0; }
}

/* ───────── 잠수하는 동안의 글자와 표시 ───────── */
let sayT = 0, toastT = 0, hudT = 0;
function say(s, sec, bad) { const e = $('say'); e.textContent = s; e.classList.toggle('bad', !!bad); e.classList.add('on'); clearTimeout(sayT); sayT = setTimeout(() => e.classList.remove('on'), sec * 1000); }
function toast(s) { const e = $('toast'); e.textContent = s; e.classList.add('on'); clearTimeout(toastT); toastT = setTimeout(() => e.classList.remove('on'), 2400); }
function drawBag(pop) { $('bag').innerHTML = Array.from({ length: max(stat('bag'), bag.length) }, (_, i) => `<span${pop && i === bag.length - 1 ? ' class="pop"' : ''}>${bag[i] ? `<img src="${icon(bag[i][0])}" alt="${KINDS[bag[i][0]].name}">` : ''}</span>`).join(''); }
const marks = Array.from({ length: 6 }, () => { const e = document.createElement('div'); e.className = 'mark'; e.innerHTML = '<i></i><b></b>'; $('hud').append(e); return e; });
function hud(dt) {
    const R = $('ring'), at = aimed && mode === 'play' && VIEW.onScreen(aimed.p);
    R.classList.toggle('on', !!at); if (at) { R.style.transform = `translate(${at.x}px,${at.y}px)`; R.querySelector('circle:last-child').style.strokeDashoffset = 157 * (1 - min(1, hold)); }
    if (opt.drive === 'point') {                                              // 가는 동안 커서에 고리를, 잠수정에서 커서까지 점선을 그림
        const s = $('stick'), on = cur.on && mode === 'play', from = on && VIEW.onScreen(sub.p); s.classList.toggle('on', on);
        if (on) { const x = (cur.x + 1) / 2 * VIEW.W, y = (1 - cur.y) / 2 * VIEW.HH, dx = from ? from.x - x : 0, dy = from ? from.y - y : 0; s.style.transform = `translate(${x}px,${y}px)`; s.firstElementChild.style.cssText = `width:${max(0, hypot(dx, dy) - 125)}px;transform:rotate(${Math.atan2(dy, dx)}rad) translateX(32px)`; }
    }
    const seen = ping < 7 && mode === 'play' ? loot.filter(o => !o.gone && o !== aimed && o.p.distanceTo(sub.p) < min(52, ping * 24)).sort((a, b) => a.p.distanceTo(sub.p) - b.p.distanceTo(sub.p)).slice(0, 6) : [];
    marks.forEach((e, i) => {
        const o = seen[i], q = o && VIEW.onScreen(o.p); e.classList.toggle('on', !!q); if (!q) return;
        e.classList.toggle('legend', o.k === SEAS[sea.index].legend); e.style.transform = `translate(${clamp(q.x, 26, VIEW.W - 26)}px,${clamp(q.y, 120, VIEW.HH - 60)}px)`; e.style.opacity = clamp(7 - ping, 0, 1); e.lastChild.textContent = `${round(o.p.distanceTo(sub.p))}m`;
    });
    if (mode !== 'play' || (hudT -= dt) > 0) return; hudT = .1;
    const deep = -sub.p.y, limit = limitOf(), base = SEAS[sea.index].base;
    $('air').style.transform = `scaleX(${clamp(air / stat('air'), 0, 1)})`; $('airn').textContent = Math.ceil(air); $('hud').classList.toggle('low', air < 20); $('hurt').classList.toggle('on', sinceHit < .5 && shake > .2 || deep > limit);
    $('deep').textContent = num(round(base + deep)); $('limit').textContent = limit < 70 ? `/ ${num(stat('hull'))}m` : ''; $('needle').style.top = `${clamp(deep / 72, 0, 1) * 100}%`; $('lim').style.top = `${min(1, limit / 72) * 100}%`; $('lim').hidden = limit >= 70;
    $('arrow').style.transform = `rotate(${Math.atan2(-sub.p.x, sub.p.z) + sub.yaw}rad)`; $('dist').textContent = `${round(hypot(sub.p.x, sub.p.z, sub.p.y + (sea.index ? 6 : 0)))}m`; $('sonar').classList.toggle('wait', pingAt < 5); $('sonar').style.setProperty('--c', min(1, pingAt / 5));
}

/* ───────── 화면 바꾸기 ───────── */
function show(m) {
    mode = m; stage.dataset.mode = m; root.classList.toggle('playing', m === 'play' || m === 'over' && !!run); stage.classList.toggle('diving', m === 'over' && !!run);
    if (m === 'play') { page = ''; last = 0; hudT = 0; drawBag(); $('homen').textContent = here ? '기지' : '배'; } else { release(); for (const e of marks) e.classList.remove('on'); $('ring').classList.remove('on'); if (!run) { hints = []; $('say').classList.remove('on'); $('hurt').classList.remove('on'); } }
    sound.music(m === 'play' || run ? String((sea?.index ?? 0) + 1) : 'port'); sound.hush(m !== 'play' && (!!run || page === 'done')); awake(m === 'play'); bar();
}
function port() {                                                             // 기지의 글자
    const S = SEAS[here], open = here < me.seas, strong = me.levels.hull >= S.hull;
    $('purse').textContent = num(me.coins);
    const n = Object.keys(me.found).length, total = Object.keys(KINDS).length + SEAS.length;
    $('hello').textContent = me.dives ? `${num(me.dives)}번 잠수했고 도감은 ${n}/${total}이에요.` : '산소가 떨어지기 전에 보물을 건져 돌아와요.';
    const arrow = (to, d, name) => `<button type="button" data-sea="${to}" aria-label="${name}"${to < 0 || to >= SEAS.length ? ' disabled' : ''}><svg viewBox="0 0 24 24"><path d="${d}"/></svg></button>`;
    $('seas').innerHTML = arrow(here - 1, 'M15 5l-7 7 7 7', '앞 바다') + `<div><h2>${S.name}<small>${num(S.base)}~${num(S.base + 66)}m</small></h2>${open ? strong ? `<p>${S.about}</p>` : `<p class="lock">선체를 ${num(UP.hull.v[S.hull])}m까지 키우면 들어갈 수 있어요</p>` : `<p class="lock">${SEAS[here - 1].name}에서 ${withObj(KINDS[SEAS[here - 1].legend].name)} 건지면 열려요</p>`}</div>` + arrow(here + 1, 'M9 5l7 7-7 7', '다음 바다');
    $('go').disabled = !canEnter(here); $('go').textContent = canEnter(here) ? '잠수하기' : open ? '선체를 키워요' : '아직 닫혀 있어요';
    document.querySelector('[data-open=shop]').classList.toggle('new', Object.keys(UP).some(canUp));
}
const withObj = w => w + ((w.charCodeAt(w.length - 1) - 0xAC00) % 28 ? '을' : '를');
const canUp = k => { const l = me.levels[k], u = UP[k]; return l < u.cost.length && me.coins >= u.cost[l] && (!u.sea || u.sea[l + 1] < me.seas); };
async function look(i) {                                                      // 다른 바다를 봄. 열린 바다면 그 바다가 보이게
    here = clamp(i, 0, SEAS.length - 1); port();
    if (here < me.seas && sea?.index !== here) { store.set('here', here); await wear(here); }
}
function open_(p) { page = p; show('over'); turn(p); $('over').scrollTop = 0; }
function turn(p) { if (PAGES[p]) $('page').innerHTML = PAGES[p](); long(); }
const long = () => { const o = $('over'); o.classList.toggle('long', o.scrollHeight > o.clientHeight + 2); };      // 넘칠 때만 아래 단추 뒤를 어둡게
function toPort() { run = null; page = ''; show('port'); port(); if (sea?.index !== here && here < me.seas) wear(here); }
function pause() { if (mode === 'play') open_('pause'); }
/* 뒤로가기: 잠수하는 동안에는 멈춤, 덮은 화면은 닫음 */
function back() {
    if (mode === 'play') { pause(); return true; }
    if (page === 'pause') { DO.resume(); return true; }
    if (mode === 'over') { toPort(); return true; }
    return false;
}

/* ───────── 덮는 화면들 ───────── */
let tab = 0;
const head = (t, right = '') => `<div class="head"><h2>${t}</h2>${right}</div>`, purse = () => `<span class="purse num">${num(me.coins)}</span>`;
const foot = '<div class="row stay"><button type="button" class="go" data-do="dive">잠수하기</button><button type="button" class="line" data-do="port">기지로</button></div>';
const cm = (k, size) => { const [a, b] = KINDS[k].cm; return `${round(lerp(a, b, size / 100))}cm`; };
const toggles = () => `<div class="row"><button type="button" class="line" data-do="music" aria-pressed="${opt.music}">음악 ${opt.music ? '켜짐' : '꺼짐'}</button><button type="button" class="line" data-do="fx" aria-pressed="${opt.fx}">효과음 ${opt.fx ? '켜짐' : '꺼짐'}</button><button type="button" class="line" data-do="help" aria-pressed="${opt.help}">건지기 도움 ${opt.help ? '켜짐' : '꺼짐'}</button></div>`;
/* 조종 방식 고르기: 작은 그림은 왼손과 오른손이 쓰는 것 */
const spot = '<circle cx="117" cy="23" r="13"/><circle cx="117" cy="53" r="13"/>', line = 'fill="none" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"';
const stickArt = inside => `<circle class="rim" cx="38" cy="38" r="29" stroke-width="2"/><circle class="lit" cx="38" cy="38" r="8"/>${inside}`, ways = (x, a, b) => `<text class="lit" x="${x}" y="${a}">앞</text><text class="lit" x="${x}" y="${b}">뒤</text>`;
const DRIVES = [
    ...finger ? [] : [['point', '마우스로 가리키기', '누르고 있으면 커서 쪽으로<br>E·Q로 위아래', `<circle class="lit" cx="34" cy="50" r="11"/><path ${line} stroke-dasharray=".1 7.5" d="M52 45L85 34"/><circle class="rim" cx="109" cy="27" r="17" stroke-width="2.5"/><path class="lit" d="M106 20v22l5.5-5 3.6 8 3.8-1.7-3.6-7.9h7.5z"/>`]],
    ['drag', '끌어서 앞뒤', finger ? '왼손은 앞뒤와 돌기<br>오른손은 위아래' : '화살표로 앞뒤와 돌기<br>E·Q로 위아래', `${stickArt(ways(38, 24.3, 60.3))}${spot}<path ${line} d="M111 26l6-6 6 6M111 50l6 6 6-6"/>`],
    ['rise', '끌어서 위아래', finger ? '왼손은 위아래와 돌기<br>오른손은 앞뒤' : '화살표로 위아래와 돌기<br>W·S로 앞뒤', `${stickArt(`<path ${line} d="M32 23l6-6 6 6M32 53l6 6 6-6"/>`)}${spot}${ways(117, 27.3, 57.3)}`],
];
const drives = () => `<div class="drive${finger ? '' : ' three'}"><h3>조종 방식</h3>${DRIVES.map(([k, name, about, art]) => `<button type="button" data-drive-to="${k}" aria-pressed="${opt.drive === k}"><svg viewBox="0 0 150 76" aria-hidden="true">${art}</svg><span><b>${name}</b><small>${about}</small></span></button>`).join('')}</div>`;
const how = () => opt.drive === 'point'
    ? `<li><b>가기</b> 가고 싶은 곳에서 마우스 왼쪽 단추를 누르고 있으면 그리로 가고, 떼면 멈춰요. W를 눌러도 커서 쪽으로 가요. 커서가 가운데에 가까우면 천천히 돌아요. S로 뒤로 가요.</li><li><b>떠오르고 가라앉기</b> 커서를 위나 아래에 두면 가면서 오르내려요. 제자리에서는 E로 떠오르고 Q로 가라앉아요.</li><li><b>자판만 쓰기</b> 화살표 키로 앞뒤로 가고 돌아요. A와 D로도 돌아요.</li>`
    : opt.drive === 'rise'
    ? `<li><b>앞뒤로 가기</b> ${finger ? '오른손으로 앞으로·뒤로 단추를 눌러요.' : 'W로 앞으로, S로 뒤로 가요.'} 떼면 멈춰요.</li><li><b>돌고 떠오르고 가라앉기</b> ${finger ? '왼손으로 화면을 끌어요. 위는 떠오르기, 아래는 가라앉기, 옆은 돌기예요. 조금만 끌면 천천히 움직이고, 떼면 멈춰요.' : '화살표 키를 눌러요. 위는 떠오르기, 아래는 가라앉기, 옆은 돌기예요. 마우스로 화면을 끌어도 돼요.'}</li>`
    : `<li><b>앞뒤로 가고 돌기</b> ${finger ? '왼손으로 화면을 끌어요. 위는 앞으로, 아래는 뒤로, 옆은 돌기예요. 조금만 끌면 천천히 가고, 떼면 멈춰요.' : '화살표 키나 WASD를 눌러요. 마우스로 화면을 끌어도 돼요.'}</li><li><b>떠오르고 가라앉기</b> ${finger ? '오른손으로 위아래 화살표 단추를 눌러요.' : 'E로 떠오르고 Q로 가라앉아요.'}</li>`;
const PAGES = {
    pause: () => `${head('잠깐 멈췄어요')}<p>지금 올라가면 짐의 반을 바다에 두고 구조돼요.</p>${drives()}${toggles()}<div class="row stay"><button type="button" class="go" data-do="resume">이어서</button><button type="button" class="line" data-do="giveup">그만하고 올라가기</button></div>`,
    set: () => `${head('소리와 조작')}${drives()}${toggles()}<ul class="how">${how()}<li><b>음파</b> ${finger ? '음파 단추를 눌러요.' : opt.drive === 'point' ? '스페이스나 마우스 오른쪽 단추를 눌러요.' : '스페이스를 눌러요.'} 보물 자리가 보이고, 사나운 생물이 달아나요.</li><li><b>건지기</b> 물고기와 보물에 가까이 가면 저절로 건져요. 건지기 도움을 켜면 가까이에서 저절로 느려지고 그쪽으로 조금 돌아요. 짐칸이 가득 차면 더 값진 것과 바꿔 담아요.</li><li><b>돌아오기</b> 산소가 떨어지기 전에 노란 빛기둥으로 올라와요. 늦으면 짐의 반을 잃어요.</li></ul>${fps ? `<p class="small">지난 잠수에서 이 기기는 1초에 평균 ${fps}장을 그렸어요.</p>` : ''}<div class="row stay"><button type="button" class="go" data-do="port">기지로</button></div>`,
    done: () => {
        const d = done, S = SEAS[d.sea], count = {}; for (const [k, size] of d.items) { const c = count[k] ||= { n: 0, top: 0 }; c.n++; c.top = max(c.top, size); }
        const news = [d.opened !== null && `${SEAS[d.opened].name}${josa(SEAS[d.opened].name)} 열렸어요! ${me.levels.hull < SEAS[d.opened].hull ? '선체를 키우면 들어갈 수 있어요' : ''}`, d.first && d.sea === 3 && '전설의 보물 넷을 모두 건졌어요! 노틸러스호를 살 수 있어요', d.page && `${S.name} 도감을 다 채워 ${num(d.page)}을 더 받았어요`, d.record && `한 번 잠수로 번 값이 가장 커요`].filter(Boolean);
        const title = d.first ? `${withObj(KINDS[S.legend].name)} 건졌어요!` : d.safe ? '무사히 돌아왔어요' : '산소가 떨어져 구조됐어요';
        const list = Object.entries(count).map(([k, c]) => `<li><img src="${icon(k)}" alt=""><b>${KINDS[k].name}${d.fresh.includes(k) ? '<em>처음</em>' : ''}</b><span>${c.n}개, ${num(c.n * KINDS[k].pay)}</span></li>`).join('') + d.fresh.filter(k => BIGS[k]).map(k => `<li><img src="${icon(k)}" alt=""><b>${BIGS[k].name}<em>처음</em></b><span>도감에 적음</span></li>`).join('');
        return `${head(title)}<p>${d.lost ? `짐 ${d.lost}개를 바다에 두고 왔어요. ` : ''}${S.name} ${num(d.deep)}m까지 내려갔어요.</p>${list ? `<ul class="haul">${list}</ul>` : ''}<div class="sum"><span>번 값</span><span class="num">${d.pay ? '+' + num(d.pay) : '빈손이에요'}</span></div>${news.length ? `<div class="news">${news.map(n => `<p>${n}</p>`).join('')}</div>` : ''}<div class="row stay"><button type="button" class="go" data-open="shop">잠수정 키우기</button><button type="button" class="line" data-do="dive">바로 잠수</button><button type="button" class="line" data-do="port">기지로</button></div>`;
    },
    shop: () => `${head('잠수정 키우기', purse())}<div class="shop">${Object.entries(UP).map(([k, u]) => {
        const l = me.levels[k], end = l >= u.cost.length, shut = !end && u.sea && u.sea[l + 1] >= me.seas;
        return `<button type="button" data-up="${k}"${end || shut || me.coins < u.cost[l] ? ' disabled' : ''}><b>${u.name}</b><span>${end ? u.say(u.v[l]) : `${u.say(u.v[l])} → ${u.say(u.v[l + 1])}`}</span><i style="--n:${l / u.cost.length}"></i>${end ? '<span>끝까지 키웠어요</span>' : shut ? '<span>다음 바다가 열리면 키울 수 있어요</span>' : `<span class="cost">${num(u.cost[l])}</span>`}</button>`;
    }).join('')}</div>${me.sub === 'yellow' ? '' : `<p class="small">적힌 값은 잠수정마다 더해지는 것을 뺀 값이에요.</p>`}${foot}`,
    subs: () => `${head('잠수정', purse())}<ul class="fleet">${Object.entries(SUBS).map(([k, s]) => {
        const mine = me.subs.includes(k), can = s.sea < me.seas && (!s.all || me.legends.every(Boolean)), why = s.all ? '전설의 보물 넷을 모두 건지면 살 수 있어요' : `${SEAS[s.sea].name}${josa(SEAS[s.sea].name)} 열리면 살 수 있어요`;
        return `<li class="${me.sub === k ? 'on' : ''}${mine || can ? '' : ' shut'}"><img src="${subIcon(k)}" alt=""><div><b>${s.name}</b><p>${mine || can ? s.about : why}</p></div>${me.sub === k ? '<button type="button" disabled>타는 중</button>' : mine ? `<button type="button" data-sub="${k}">타기</button>` : can ? `<button type="button" data-sub="${k}"${me.coins < s.cost ? ' disabled' : ''}><span class="cost">${num(s.cost)}</span></button>` : ''}</li>`;
    }).join('')}</ul>${foot}`,
    book: () => {
        const S = SEAS[tab], ks = [...inSea(tab), S.big], n = ks.filter(k => me.found[k]).length;
        return `${head('도감')}<div class="tabs">${SEAS.map((s, i) => `<button type="button" data-tab="${i}" aria-pressed="${i === tab}">${s.name}</button>`).join('')}</div><p class="small">${n === ks.length ? '이 바다의 도감을 다 채웠어요.' : `${ks.length}가지 가운데 ${n}가지를 찾았어요. 모두 찾으면 ${num(S.page)}을 받아요.`}</p><ul class="book">${ks.map(k => {
            const f = me.found[k], big = BIGS[k], K = KINDS[k];
            return `<li class="${f ? '' : 'none'}"><img src="${icon(k)}" alt="" loading="lazy"><b>${f ? (big || K).name : '아직 몰라요'}</b><span>${f ? big ? `${f[0]}번 만남` : `${num(f[0])}개, 하나에 ${num(K.pay)}` : big ? '음파로 만나요' : K.n ? `${num(S.base + K.lo)}m부터 살아요` : '바닥에 있어요'}</span>${f && K?.cm ? `<span>가장 큰 것 ${cm(k, f[1])}</span>` : ''}</li>`;
        }).join('')}</ul>${foot}`;
    },
    rank: () => {
        const w = me.week;
        return `${head(window.GUEST ? '이번 주 내 기록' : '이번 주 가족 순위')}<p class="small">한 번 잠수로 번 값이에요. 월요일마다 새로 시작해요.</p>${w.rows.length ? `<ol class="board">${w.rows.map((r, i) => `<li class="${r.me ? 'me' : ''}"><b class="num">${i + 1}</b><div>${esc(r.name)}<span>${r.sea} ${num(r.depth)}m, ${SUBS[r.sub]?.name || ''}</span></div><b class="num">${num(r.pay)}</b></li>`).join('')}</ol>` : `<p>${online ? `이번 주에는 아직 잠수한 ${window.GUEST ? '적이' : '사람이'} 없어요. 첫 기록을 남겨 보세요.` : '연결되면 순위가 보여요.'}</p>`}${w.last && !window.GUEST ? `<p class="small">지난주 1등은 ${esc(w.last.name)}, ${num(w.last.pay)}이에요.</p>` : ''}${me.best ? `<p class="small">내 최고 기록은 ${me.best.sea}에서 번 ${num(me.best.pay)}이에요.</p>` : ''}${foot}`;
    },
};
const josa = w => (w.charCodeAt(w.length - 1) - 0xAC00) % 28 ? '이' : '가';

/* ───────── 단추 ───────── */
const DO = {
    dive, pause, port: toPort, resume() { if (run) { show('play'); teach(); } }, giveup() { if (run) end(false); }, set() { open_('set'); },
    retry() { wear(here < me.seas ? here : 0); },
    music() { opt.music = !opt.music; hear(); }, fx() { opt.fx = !opt.fx; hear(); }, help() { opt.help = !opt.help; hear(); },
};
function drive(k) { opt.drive = k; stage.dataset.drive = k; }
function hear() { store.set('opt', opt); sound.set(opt.music, opt.fx); turn(page); }
stage.addEventListener('click', e => {
    const b = e.target.closest('button'); if (!b || b.disabled) return;
    const d = b.dataset; sound.wake();
    if (d.do) DO[d.do]();
    else if (d.open) { if (d.open === 'book') tab = here; open_(d.open); if (d.open === 'rank') connect(); }
    else if (d.driveTo) { drive(d.driveTo); store.set('drive-told', 2); store.set('picked', 1); hear(); }
    else if (d.sea) look(+d.sea);
    else if (d.tab) { tab = +d.tab; turn('book'); }
    else if (d.up) buy({ action: 'upgrade', key: d.up, level: me.levels[d.up] });
    else if (d.sub) buy({ action: 'choose', key: d.sub }).then(aboard);
});

/* ───────── 떠나고 돌아오기 ───────── */
let lock = null;
function awake(on) {                                                          // 잠수하는 동안 화면이 꺼지지 않게
    if (!navigator.wakeLock || on === !!lock) return;
    if (on) lock = navigator.wakeLock.request('screen').catch(() => null);
    else { lock.then(l => l && l.release()).catch(() => { /* 이미 풀림 */ }); lock = null; }
}
let away = false;
function leave() { away = true; pause(); sound.sleep(); }
function wakeUp() {
    if (document.hidden) return;
    if (away) { away = false; sound.wake(); last = 0; }
    if (mode !== 'play' && performance.now() - seenAt > 60000) connect();     // 다른 기기에서 한 것을 맞춤
}
function bar() { stage.style.setProperty('--sm-bar', `${$('site-top').offsetHeight}px`); }
addEventListener('pagehide', leave);
document.addEventListener('visibilitychange', () => { if (document.hidden) leave(); else wakeUp(); });
for (const n of ['focus', 'pageshow', 'online']) addEventListener(n, wakeUp);
addEventListener('pointerdown', () => { if (away) wakeUp(); }, true);
new ResizeObserver(bar).observe($('site-top')); addEventListener('resize', long);
if (window.LedgerApp) root.classList.add('in-app');
window.appTabHidden = leave;
window.appGesture = () => '';
window.ledgerBack = back;

/* ───────── 돌리기 ───────── */
let last = 0, clock = 0, slowT = 0, slowN = 0;
function tick(dt, t) {
    if (mode === 'play') { if (!steer(dt, t)) return; catching(dt); foes(dt, t); } else rest(dt, t);
    swim(dt, t);
    pingAt += dt; if (ping < 9) { ping += dt; VIEW.ping.spread(ping * 24, max(0, 1 - ping / 2.4)); }
    if (mode === 'play') follow(dt);
}
function frame(now) {
    requestAnimationFrame(frame);
    if (!sea || !VIEW.view || VIEW.view.sea !== sea) return;
    const raw = last ? now - last : 16, dt = min(.05, raw / 1000); last = now;
    if (mode !== 'over') { clock += dt; tick(dt, clock); } else { clock += dt * .25; swim(dt * .25, clock); }      // 덮은 화면 뒤에서는 느리게
    if (mode === 'play' && raw < 400) { frames.push(raw); slowT += raw; if (++slowN === 90) { if (slowT / 90 > 21) VIEW.lighter(); slowT = slowN = 0; } }
    cam.position.copy(camP); if (shake > 0) { shake -= dt; cam.position.x += (Math.random() - .5) * shake * .7; cam.position.y += (Math.random() - .5) * shake * .7; } cam.lookAt(camL);
    VIEW.draw(dt, clock, { fish, bigs, jelly, loot, sub, nose, title: mode === 'port' || !run, deep: -sub.p.y });
    hud(dt);
}

VIEW.open(cv, stage); drive(opt.drive); sound.set(opt.music, opt.fx); sound.music('port');
here = clamp(store.get('here', 0), 0, me.seas - 1); show('port'); port(); connect();
wear(here).then(ok => { if (ok) requestAnimationFrame(frame); else { const wait = setInterval(() => { if (sea) { clearInterval(wait); requestAnimationFrame(frame); } }, 400); } });
/* 시험(tests/)에서 씀 */
window.submarine = { sub, keys, pad, cur, opt, stat, tick, end, dive, show, open: open_, sonar, wear, look, VIEW, nose, camP, camL, get S() { return { mode, page, here, sea, fish, loot, jelly, bigs, bag, run, air, left, me, online, frames, clock, ping, limit: sea && limitOf() }; }, set air(v) { air = v; }, set touch(v) { touch = v; }, refresh: connect };
