// 게임 '검은 종': 조작, 마을과 층 오가기, 마을 사람의 창(대장장이·상인·창고·나락)과 멈춤·끝, 저장
// - 싸우는 동안 화면 위에 보이는 것은 blackbell-hud.js, 가방·기술·여정·도감·의뢰·큰 지도는 blackbell-panels.js, 오늘의 의뢰는 blackbell-daily.js
// - 규칙은 blackbell-rules.js, 지도는 blackbell-map.js, 싸움은 blackbell-sim.js, 그리기는 blackbell-view.js와 그 짝들, 소리는 blackbell-sound.js
// - 함께 하기: 연결은 blackbell-live.js, 싸움을 맞추는 일은 blackbell-crew.js, 사람 칸과 말하기는 blackbell-mates.js. 여기서는 마을과 층을 함께 오감
// - 기사와 하던 층은 계정에 둠 (/api/games/blackbell, 서버 blackbell.py). 이 기기에도 사본을 두어 연결이 끊겨도 잃지 않음
import { SLOTS, RAR, AFF, UNIQ, SKILLS, SK, ACTIVE, REGIONS, FLOORS, BAG, STASH, MAX_UP, FLASK, TWIST, BLESS, MAX_TRIAL, isDeep, nextLand, openTo, offer, monday, freshHero, packHero, unpackHero, statsOf, gain, leftOf, makeShop, makeLuck, luckCost, costOf, priceOf, forgeCost, carveCost, carve, upped } from './blackbell-rules.js';
import { QUESTS, saying, renew } from './blackbell-daily.js';
import { Sim, FOES } from './blackbell-sim.js';
import { View, loadArt, art, RC } from './blackbell-view.js';
import { Sound } from './blackbell-sound.js';
import { live } from './blackbell-live.js';
import { mates, safe, tint } from './blackbell-mates.js';
import { hud } from './blackbell-hud.js';
import { panels } from './blackbell-panels.js';

const $ = id => document.getElementById(id), { min, max, abs, hypot, round, floor, atan2, random, PI } = Math;
const root = document.documentElement, stage = $('stage'), cv = $('cv');
const num = n => n.toLocaleString('ko-KR'), tail = w => (w.charCodeAt(w.length - 1) - 0xAC00) % 28, eul = w => w + (tail(w) ? '을' : '를'), iga = w => w + (tail(w) ? '이' : '가'), eun = w => w + ((/\d$/.test(w) ? '013678'.includes(w.at(-1)) : tail(w)) ? '은' : '는');
const icon = n => art(`i_${n}.webp`), sign = i => art(`k_${SKILLS[i].k}.webp`), pause_ = s => new Promise(r => setTimeout(r, s * 1000));
const TOUCH = matchMedia('(pointer: coarse)').matches, LAST = FLOORS.length, land = d => FLOORS[d - 1].r, SONG = ['crypt', 'water', 'ice', 'forge'];
// 하던 곳 r: 여정의 층이면 d(1부터)와 시련 단계 tr, 나락이면 d는 0이고 a가 판의 모양
const fine = r => !!r && (!!r.a || !!FLOORS[r.d - 1]), titled = (d, t) => FLOORS[d - 1].n + (t ? `, 시련 ${t}` : ''), spot = r => r.a ? `나락 깊이 ${r.a.n}` : titled(r.d, r.tr), soil = r => r.a ? r.a.r : land(r.d);
stage.classList.toggle('touch', TOUCH);
const store = {
    get(k, d) { try { return JSON.parse(localStorage.getItem('blackbell-' + k)) ?? d; } catch { return d; } },
    set(k, v) { try { localStorage.setItem('blackbell-' + k, JSON.stringify(v)); } catch { /* 저장할 수 없는 기기 */ } },
};
const opt = { snd: true, mus: true, q: 0, co: true, loot: 0, sort: 'good', ...store.get('opt', {}) }, keep = () => store.set('opt', opt), snd = new Sound(opt);

/* 단축키: 기술 셋·구르기·물약·종 울리기·새 장비 끼기(DEEDS)의 자판 단추 opt.keys(e.code)와, 마우스 오른쪽 단추로 할 일 opt.right(DEEDS의 순번에서 RIGHTS까지, -1이면 없음). 효과음처럼 이 기기에만 둠.
   TAKEN: 다른 일에 쓰고 있어 고를 수 없는 단추. keyName이 빈 글이면 쓸 수 없는 단추 (F5처럼 브라우저가 쓰는 것) */
const DEEDS = [...ACTIVE.map(i => SKILLS[i].n), '구르기', '물약', '종 울리기', '새 장비 끼기'], RIGHTS = 6, KEYS = ['Digit1', 'Digit2', 'Digit3', 'Space', 'KeyQ', 'KeyR', 'KeyG'];
const TAKEN = Object.fromEntries(Object.entries({ 걷기: 'KeyW KeyA KeyS KeyD ArrowUp ArrowDown ArrowLeft ArrowRight', 베기: 'KeyJ', '제자리에서 베기': 'ShiftLeft ShiftRight', '줍기와 말 걸기': 'KeyE KeyF', 가방: 'KeyI KeyB KeyC', 기술: 'KeyK', 지도: 'KeyM Tab', '마을로 가기': 'KeyT', '동료에게 말하기': 'Enter' }).flatMap(([n, l]) => l.split(' ').map(c => [c, n])));
const SIGNS = { Space: '띄어쓰기', Minus: '-', Equal: '=', BracketLeft: '[', BracketRight: ']', Semicolon: ';', Quote: "'", Comma: ',', Period: '.', Slash: '/', Backslash: '\\', Backquote: '`' };
const keyName = c => SIGNS[c] || (/^(Key[A-Z]|Digit\d)$/.test(c) ? c.at(-1) : /^Numpad\d$/.test(c) ? `숫자판 ${c.at(-1)}` : ''), keysOf = i => keyName(opt.keys[i]) + (opt.right === i ? ', 우클릭' : '');
if (Array.isArray(opt.keys)) for (let i = opt.keys.length; i > 4 && i < KEYS.length; i++) opt.keys.push([KEYS[i], 'KeyR', 'KeyG', 'KeyV', 'KeyX', 'KeyZ', 'KeyH'].find(c => !opt.keys.includes(c)));      // 종 울리기가 없던 때에 고른 단축키
if (!Array.isArray(opt.keys) || opt.keys.length !== KEYS.length || new Set(opt.keys).size !== KEYS.length || !opt.keys.every(c => keyName(c) && !TAKEN[c])) opt.keys = [...KEYS];
if (!Number.isInteger(opt.right) || opt.right < -1 || opt.right >= RIGHTS) opt.right = 1;

// S: 지금 층(또는 마을)의 싸움, V: 화면, hero: 내 기사, run: 마을에 있는 동안 멈춰 둔 층
let S = null, V = null, hero = freshHero(), run = null, mode = 'title', tab = '', stop = false, over = false, moving = false, tour = null;      // tour: 큰 지도에서 고른 곳까지 알아서 걷는 길 { way, name, i }

/* ───────── 저장 ─────────
   사본 doc: { me 누구 것, seq 내가 저장한 순번, sent 서버가 마지막으로 받은(또는 내가 받아 온) 순번, data, by 어느 창 } */
const API = '/api/games/blackbell', id = () => Array.from(crypto.getRandomValues(new Uint8Array(9)), v => v.toString(36).padStart(2, '0')).join('').slice(0, 16);
const DEV = store.get('dev', '') || (d => { store.set('dev', d); return d; })(id()), TAB = id();
let doc = store.get('v1', null), online = false, sending = false, again = false, seenAt = 0, clash = null, lent = false;
async function call(body) {
    const res = await fetch(API, body
        ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), keepalive: true }      // keepalive: 창을 닫아도 마저 보냄
        : { cache: 'no-store', signal: AbortSignal.timeout?.(8000) });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw Object.assign(new Error(data.message || res.status), { status: res.status });
    return data;
}
const lost = e => { online = false; if (e.status === 401 && !window.GUEST) location.reload(); };        // 로그인이 풀림: 서버가 로그인 창으로 보냄
const fresh = me => ({ me, seq: 0, sent: 0, data: null, by: TAB }), dirty = () => doc && doc.seq > doc.sent;
const take = s => { doc = { me: s.me, seq: s.seq, sent: s.seq, data: s.data, by: TAB }; store.set('v1', doc); };
/* 지금 모습을 사본에 적음. send면 서버에도 */
function put(send) {
    if (mode !== 'play' || lent || clash || S && S.ab && S.over === 'win') return;            // 나락의 다음 층으로 가는 사이에는 적지 않음 (끊기면 앞 층의 끝에서 이어짐)
    const now = S && !S.town && !S.over && !borrowed() ? S.data() : S && (S.town || borrowed()) ? run : null;      // 따라간 층과 함께 간 나락은 적지 않고, 멈춰 둔 내 층을 그대로 둠
    doc ||= fresh(0);
    doc.seq++;
    doc.by = TAB;
    doc.data = { v: 1, h: packHero(hero), run: now, at: now && !S.town && !borrowed() ? 'floor' : 'town' };
    badge();
    store.set('v1', doc);
    if (send) push();
}
async function push() {
    if (sending) { again = true; return; }
    if (!dirty() || !doc.data) return;
    sending = true;
    again = false;
    const seq = doc.seq, who = doc;
    try {
        const r = await call({ action: 'save', dev: DEV, seq, was: doc.sent, data: doc.data });
        online = true;
        if (r.stale && !(r.state.dev === DEV && r.state.seq === seq)) differ(r.state); else if (doc === who) { doc.sent = seq; if (r.me) doc.me = r.me; store.set('v1', doc); }
    } catch (e) { lost(e); }
    sending = false;
    if (again) push();
}
/* 서버의 것과 이 기기의 사본을 맞춤 */
async function connect() {
    seenAt = performance.now();
    let s;
    try { s = await call(); online = true; } catch (e) { lost(e); return; }
    if (doc && doc.me && s.me && doc.me !== s.me) doc = null;                                          // 같은 기기를 쓰는 다른 사람의 것
    if (!s.data) { doc ||= fresh(s.me); doc.sent = 0; doc.me = s.me; if (dirty()) push(); return; }
    if (!doc || !doc.data || !dirty()) { if (!doc || s.seq !== doc.sent || s.dev !== DEV) { if (mode === 'play' && doc) differ(s); else take(s); } return; }
    if (doc.sent === s.seq || s.dev === DEV && doc.seq > s.seq) { doc.me = s.me; push(); } else if (s.dev === DEV && doc.seq === s.seq) { doc.sent = s.seq; store.set('v1', doc); } else differ(s);
}
/* 다른 기기에서 더 진행한 것이 있음: 어느 것으로 할지 물음 */
function differ(s) { if (!s || !s.data) return; clash = s; if (mode === 'play') { if (S) S.in.atk = false; choose(); } else home(); }
const brief = d => { const h = d && d.h || {}, r = d && d.run; return `레벨 ${h.lv || 1}, ${fine(r) ? spot(r) + ' 하던 중' : h.top > 1 ? `시련 ${h.top}` : h.deep ? `나락 깊이 ${h.deep}까지` : `${FLOORS[min(h.far || 1, LAST) - 1].n}까지`}`; };
function choose() {
    const s = clash;
    // 창을 닫을 때 지금 것을 저장하므로(shut), 고른 다음에는 닫기부터 하고 clash를 풀어야 덮어쓰지 않음
    ask('다른 기기에서 한 기록이 있어요', `<div class="tally" style="grid-template-columns:1fr 1fr"><div>다른 기기<b style="font-size:15px">${brief(s.data)}</b></div><div>이 기기<b style="font-size:15px">${brief(doc && doc.data)}</b></div></div>하나를 고르면 다른 하나는 사라져요.`, [
        ['다른 기기 것으로', () => { shut(); clash = null; take(s); if (mode === 'play') begin(); else home(); }],
        ['이 기기 것으로', () => { shut(); clash = null; doc.sent = s.seq; doc.seq = max(doc.seq, s.seq) + 1; doc.me = s.me; store.set('v1', doc); push(); if (mode !== 'play') home(); }, 'dim'],
    ], true);
}
// 같은 브라우저의 다른 창에서 하기 시작함: 여기서는 멈춤
addEventListener('storage', e => {
    if (e.key !== 'blackbell-v1' || !e.newValue || lent) return;
    let d = null;
    try { d = JSON.parse(e.newValue); } catch { return; }
    if (!d || d.by === TAB) return;
    if (mode !== 'play') { doc = d; home(); return; }
    lent = true;
    ask('다른 창에서 하고 있어요', '두 창에서 함께 하면 기록이 엇갈려서 여기는 멈췄어요.', [['여기서 이어 하기', () => location.reload()]], true);
});

/* ───────── 첫 화면 ───────── */
function show(m) { mode = m; stage.dataset.mode = m; root.classList.toggle('playing', m === 'play'); $('title').hidden = m === 'play'; $('ui').hidden = m !== 'play'; awake(m === 'play'); }
function home() {
    if (mode === 'play') { put(true); show('title'); snd.song(''); live.close(true); band(); mates.quiet(); }
    const d = doc && doc.data;
    $('go').innerHTML = d ? `이어 하기<small>${brief(d)}</small>` : '시작하기';
    $('fresh').hidden = !d;
    $('how').textContent = TOUCH ? '왼쪽을 끌어 움직이고, 오른쪽 단추로 싸워요' : '바닥을 누르면 걸어가고, 괴물을 누르면 베어요. W A S D로 걸어도 돼요';
    if (clash && ready) choose();
}
/* 사본에서 기사를 꺼내 시작함 */
function begin() {
    const d = doc && doc.data;
    hero = unpackHero(d && d.h) || freshHero();
    run = d && fine(d.run) ? d.run : null;
    clash = null;
    show('play');
    S = null;
    back = '';
    if (opt.co) live.open();
    panels.forget();
    if (d && d.at === 'floor' && run) { if (V.A.has[soil(run)]) enter({ run }); else fade(() => enter({ run }), soil(run)); } else town();
}
$('go').onclick = () => { snd.wake(); begin(); };
$('fresh').onclick = () => ask('처음부터 새로 할까요?', `${brief(doc.data)}인 기사가 사라져요. 되돌릴 수 없어요.`, [['지우고 새로 하기', () => { snd.wake(); shut(); doc.data = null; begin(); put(true); }, 'hot'], ['그만두기', shut, 'dim']]);
const muted = () => { const m = !opt.snd && !opt.mus; $('ear').setAttribute('aria-pressed', m); $('ear').setAttribute('aria-label', m ? '소리 켜기' : '소리 끄기'); };
$('ear').onclick = () => { opt.snd = opt.mus = !opt.snd && !opt.mus; snd.set(); keep(); muted(); };
muted();

/* ───────── 마을과 층 ───────── */
const place = d => FLOORS[d - 1].n, level = () => max(1, min(hero.far, LAST) * 2 - 1 + (hero.lv >> 1));
function set(sim) {
    S = sim;
    V.setFloor(S);
    over = false; acc = 0; sel = null; met = null; dest = want = tour = null; mouse.tap = 0; grabT = 0;
    hud.reset();
    wipe();
    panels.forget();
    for (const q of finds.splice(0)) q.e.remove();
    stage.classList.toggle('town', S.town);
    stage.classList.toggle('dawn', !!S.F.dawn);
    seat();
    for (const t of [...$('toast').children]) t.remove();
    dawnOf();
    refresh();
}
/* 할 일을 적는 자리: PC의 던전에서는 지도 아래, 나머지는 왼쪽 위 */
function seat() { const g = $('goal'), side = !arc && !!S && !S.town, to = $(side ? 'side' : 'top'); if (g.parentNode !== to) to[side ? 'append' : 'prepend'](g); }
/* 날이 바뀌었으면 새 의뢰로 */
function dawnOf() { const n = renew(hero); if (n) setTimeout(() => toast(`어제 마친 의뢰의 금화 ${num(n)}을 받았어요`, 5000), 1200); }
function town(at, from) {
    if (!hero.shop.length) hero.shop = makeShop(random, level());
    back = from || '';
    part();
    set(new Sim(hero, { town: true }));
    band(); gateway();
    if (at) { S.p.x = 24.6; S.p.z = 27; S.p.a = PI * .8; V.at.set(S.p.x, 0, S.p.z); }
    tune();
    say('마을', from ? '푸른 문으로 들어가면 동료에게 돌아가요' : run ? '푸른 문으로 들어가면 하던 층으로 돌아가요' : S.F.dawn ? '긴 밤이 지나고 새벽이 왔어요' : '모닥불 곁에서 숨을 돌려요', 2.2);
    hint('town', TOUCH ? '왼쪽을 끌어 걸어 다녀요. 사람 곁에 서면 창이 열려요' : '바닥을 눌러 걸어 다녀요. 사람을 누르면 다가가 말을 걸어요', 2.6);
    put(true);
    // 다음에 갈 지역의 자료를 미리 받아 둠
    setTimeout(() => ahead(land(min(hero.far, LAST))), 2500);
}
const ahead = r => { if (!V.A.has[r]) V.A.need(r).catch(() => { /* 갈 때 다시 받음 */ }); };
const tune = () => snd.song(S.town ? S.F.dawn ? 'dawn' : 'town' : S.ab ? 'abyss' : SONG[S.deep]);
/* o: { depth } 새 층, { run } 하던 층, { pit } 나락의 층. visit: 동료가 연 층에 따라옴. c: 서버가 준 일행 (혼자 하거나 연결이 없으면 없음) */
function enter(o, c) {
    set(new Sim(hero, o));
    S.visit = !!o.visit;
    S.lone = !!o.visit;
    if (!borrowed()) run = null;
    back = '';
    live.at = c ? c.id : '';
    S.g = S.ab ? S.ab.n : 0;
    band();
    for (const i of wants) answer(i);
    wants.clear();
    if (o.run && o.run.back) S.door = null;
    tune();
    const f = S.K, a = S.ab;
    if (a) say(f.n, o.run ? '하던 곳에서 이어서 해요' : S.twist.map(k => TWIST[k][1]).join('<br>') || (isDeep(a.n) ? `${iga(REGIONS[a.r].boss)} 기다리고 있어요` : '괴물을 쓰러뜨리면 아래로 내려가는 문이 열려요'), 2.6);
    else say(f.n, o.run ? '하던 곳에서 이어서 해요' : f.end === 'boss' ? ['가장 깊은 방에서 쇠사슬 소리가 나요', '깊은 물속에서 종소리가 울려요', '왕좌의 방에서 얼음 갈라지는 소리가 나요', '커다란 종이 문 위에 매달려 있어요. 사슬 셋을 끊으세요'][f.r] : { seal: '봉인석 셋이 문을 붙들고 있어요', valve: '수문을 열어 물을 빼면 문이 열려요', bowl: '화로에 불을 붙이면 얼어붙은 문이 녹아요', sbell: '작은 종을 울릴 때마다 용암 줄기가 하나씩 식어요' }[f.way] || '종소리를 따라 내려왔어요', 2.6);
    hint('move', TOUCH ? '왼쪽을 끌어 움직이고, 칼 단추를 누르고 있으면 베어요' : '바닥을 한 번 누르면 그곳까지 걸어가고, 괴물을 누르면 쓰러질 때까지 베어요', 3.2);
    if (f.r === 1) hint('water', '물속에서는 걸음이 느려지고 불이 약해져요', 3.2);
    if (S.icy) hint('cold', '찬 기운이 가득 차면 얼어붙어요. 불 곁에서 녹이세요', 3.2);
    if (f.r === 3) hint('lava', f.way === 'sbell' ? '붉게 흐르는 용암을 밟으면 다쳐요. 쇠다리로 건너세요' : '용암 줄기는 번갈아 뜨거워져요. 검게 식은 쪽으로 건너세요', 3.2);
    if (f.way === 'sbell') hint('sbell', '작은 종은 칼로 쳐서 울려요', 9);
    if (f.way === 'valve') hint('valve', '수문 곁에 서 있으면 바퀴가 돌아가요', 9);
    if (f.way === 'bowl') hint('bowl', '꺼진 화로 곁에 서 있으면 불이 붙어요', 9);
    if (a) setTimeout(ahead, 3000, a.q); else if (S.depth < LAST && f.end === 'boss') setTimeout(ahead, 6000, land(S.depth + 1));
    put(true);
    if (a && a.o > 0) blessing();
}

/* ───────── 함께 하기 ─────────
   던전에 들어가면 서버에 일행이 생기고(혼자면 한 명), 다른 사람은 언제든 그 층에 들어올 수 있음. 괴물은 일행의 주인 기기가 움직임 */
let back = '', got = null, downAt = 0, shown = '', calls = null;      // back: 방금 두고 온 일행 (마을의 푸른 문으로 돌아감), got: 층의 모습을 기다리는 중이면 받을 곳
const wants = new Set(), borrowed = () => !!S && !S.town && (S.visit || !!(S.ab && S.ab.co));
/* 내 기사의 모습을 알림 (바뀌었을 때만) */
function badge() {
    if (!live.up) return;
    const c = { lv: hero.lv, look: hero.gear.weapon ? hero.gear.weapon.look : 'sword', shield: hero.gear.shield ? hero.gear.shield.i : '', far: hero.far }, k = JSON.stringify(c);
    if (k !== shown) { shown = k; live.tell({ card: c }); }
}
/* 지금 같은 곳에 있는 사람을 싸움에 알림 */
function band() {
    if (!S) return;
    S.me = live.me;
    const me = live.mine, c = live.crew(live.at) || me && !S.town && live.crews.find(q => q.id === me.crew && q.s === S.seed);
    if (c) live.at = c.id;
    const L = live.up && (S.town || c) ? live.near().map(({ id, name, hue, lv, look, shield, away }) => ({ id, name, hue, lv, look, shield, away, host: !!c && c.host === id })) : live.up || !live.me ? [] : null;
    if (!L) return;                                                                 // 잠깐 끊김: 그대로 둠 (오래가면 loop에서 혼자로)
    const was = S.guest;
    S.band(L, S.town || !c || c.host === live.me);
    if (S.guest && !was) { S.ready = false; if (!got) { live.asked(); live.tell({ need: 1 }); } }
}
/* 마을의 푸른 문: 동료에게, 없으면 하던 층으로 */
const mateDoor = () => { const c = back && live.up && live.crew(back); return c && !c.shut && c.who.length < 4 ? c : null; };
function gateway() { if (S && S.town) S.door = mateDoor() || run ? { x: 23.4, z: 28 } : null; }
/* 일행에서 나옴. 바로 앞에 알린 일이 다 간 뒤에 */
function part() { const id = live.at; live.at = ''; if (id && live.up) live.tell({ out: 1 }); }
function settle() { const id = live.at, s = S; S.from = id; S.pals = [...S.mates.keys()]; if (!id) return; const t = performance.now(), f = () => { if (live.at !== id || S !== s) return; if ((s.out.length || live.busy()) && performance.now() - t < 2000) setTimeout(f, 60); else { s.band([], true); part(); mates.panel(); } }; setTimeout(f, 250); }
/* 층으로 내려가며 서버에 일행을 엶. 방금까지 함께 있던 사람이 먼저 내려갔으면 그 일행으로 감 */
function dive(o, from = '') {
    const r = o.run ? soil(o.run) : o.pit ? o.pit.r : land(o.depth), a = o.run ? o.run.a : o.pit;
    if (!live.up) { fade(() => enter(o), r); return; }
    const s = o.run ? o.run.s : o.seed ??= random() * 1e9 | 0;
    let c = null;
    fade(() => enter(o, c), r, async () => {
        const q = await live.ask({ go: { ...(a ? { a: { n: a.n, r: a.r, q: a.q, f: a.f } } : { d: o.run ? o.run.d : o.depth, tr: (o.run ? o.run.tr : o.trial) || 0 }), s, shut: !!a && !a.co, ask: true, from } }, 2500).catch(() => null);
        if (!q) return null;
        if (!q.host) return seek(q.crew.id);
        c = q.crew;
        return null;
    });
}
/* 일행을 찾아가 들어감: 그 지역의 자료를 받고, 들어가서, 지금 층의 모습을 통째로 받음 */
async function seek(id) {
    const soilOf = c => c.a ? c.a.r : land(c.d), gone = () => { throw new Error('벌써 끝난 모험이에요'); };
    let c = live.crew(id) || gone();
    await V.A.need(soilOf(c));
    const full = new Promise(ok => { got = ok; setTimeout(ok, 5000, null); });
    live.asked();
    try { c = (await live.ask({ join: id })).crew; await V.A.need(soilOf(c)); const f = await full; c = live.crew(id) || c; if (!V.A.has[soilOf(c)]) await V.A.need(soilOf(c)); return { r: soilOf(c), f: () => {
        enter({ ...(c.a ? { pit: { ...c.a, b: {}, o: (c.a.n - 1) / 5 | 0, k: 0, t: 0, co: 1 } } : { depth: c.d, trial: c.tr || 0 }), seed: c.s, own: true, visit: true }, c);
        if (f && f.g === S.g) { S.sync(f, true); S.lone = false; }
    } }; } finally { got = null; }
}
/* 함께 하러 감 */
function meet(id) {
    if (moving || !live.up) return;
    wipe();
    snd.play('gate', .8);
    fade(null, 0, () => seek(id));
}
/* 연결이 새로 이어짐: 하던 층을 일행으로 다시 알림 (함께 있던 사람끼리는 다시 만남) */
function regroup() {
    if (!S || S.town || S.over || moving) return;
    const s = S, a = S.ab, go = from => live.ask({ go: { ...(a ? { a: { n: a.n, r: a.r, q: a.q, f: a.f } } : { d: S.depth, tr: S.trial }), s: S.seed, shut: !!a && !a.co, from } });
    // 끊긴 사이 동료가 새 층을 열었으면 그리로 묶이지 않고, 하던 층을 이어서 함
    go(live.at).then(q => q.crew.s === s.seed ? q : go('')).then(q => { if (S === s) { live.at = q.crew.id; band(); mates.panel(); } }).catch(() => { /* 혼자 이어서 함 */ });
}
/* 마을에 있는데 서버는 던전에 있는 줄 알 때 (가다가 그림을 못 받은 때): 나왔다고 알림 */
function tidy() { if (S && S.town && !moving && live.up && live.mine && live.mine.crew) live.tell({ out: 1 }); }
function answer(id) { if (S && S.crew && !S.guest && !S.over) live.tell({ full: { ...S.full(), g: S.g }, to: id }); }
live.on = {
    folk(how) {
        if (!live.up) { downAt ||= performance.now(); return; }
        downAt = 0;
        if (how === 'hello') { shown = ''; badge(); regroup(); }
        if (how === 'again' && S && S.guest) { S.ready = false; live.tell({ need: 1 }); }
        band(); gateway(); tidy(); mates.panel();
    },
    call(d) { if (moving) calls = d; else mates.call(d); },                          // 장면이 바뀌는 중이면 도착한 뒤에 물어봄
    say: d => mates.said(d),
    need(id) { if (moving) wants.add(id); else answer(id); },
    full(id, f) { if (got) got(f); else if (S && S.guest && id === live.at && f.g === S.g) { S.sync(f, S.lone); S.lone = false; } },
    gone() { band(); mates.panel(); if (mode === 'play' && !lent) toast('다른 창에서 함께 하기에 들어가서, 여기서는 혼자 이어서 해요', 5000); },
};
mates.init({ S: () => S, go: meet, free: () => !!S && !moving && live.up && (S.town || over) && tab !== 'ask', far: c => openTo(hero, c.tr || 0), toast: t => toast(t), chime: k => snd.play(k ? 'bell' : 'tick', k ? .5 : 1, k ? 1.3 : 1) });

/* 나락에서 깊이 n에 닿음: 내 최고 기록과 이번 주 기록 */
function reach(n) {
    const w = monday(), h = hero;
    h.deep = max(h.deep, n);
    if (!h.week || h.week[0] < w || h.week[0] === w && h.week[1] < n) h.week = [w, n, h.lv];
}
/* 깊이 n부터 나락을 새로 시작함. co: 함께 (저장하지 않고, 순위도 따로). 이미 쓰러뜨린 대장만큼 축복을 고르고 들어감 */
function plunge(n, co) {
    const r = random() * 4 | 0, a = { n, r, q: nextLand(random, r), f: n, b: {}, o: (n - 1) / 5 | 0, k: 0, t: 0, ...(co ? { co: 1 } : {}) };
    if (!co) { run = null; if (n === 1) reach(1); }
    snd.play('fall', .5, .8);
    dive({ pit: a }, S && S.from);
}
/* 나락의 층을 끝냄: 바로 다음 층으로 */
function deeper(next) {
    const a = S.down(), seed = next ? next.s : random() * 1e9 | 0, id = live.at, o = { pit: a, seed, own: S.crew, visit: S.visit };
    if (next) Object.assign(a, { n: next.n, r: next.r, q: next.q });
    S.over = 'win';
    over = true;
    if (!a.co) reach(a.n);
    snd.play('bell', .7, .8);
    fade(() => { enter(o, id && (live.crew(id) || { id })); S.lone = false; }, a.r, id && live.up && !S.guest ? async () => { await pause_(.15); await live.ask({ stage: { n: a.n, r: a.r, q: a.q, s: seed } }, 2500).catch(() => { /* 끊김: 다시 이어질 때 맞춰짐 */ }); return null; } : null);
}
/* 어두워졌다가 다음 곳으로. r은 가는 지역: 처음 가는 곳이면 그 자료를 다 받을 때까지 기다림 */
async function fade(f, r = 0, first) {
    if (moving) return;
    moving = true;
    mates.quiet(); mates.talk(false);
    const E = $('fade'), b = E.firstElementChild;
    let ok = true;
    E.classList.add('on');
    const need = async () => { const name = `${REGIONS[r].n}로 내려가고 있어요`; b.textContent = V.A.has[r] ? '' : name; await V.A.need(r, (a, n) => { b.textContent = `${name} ${floor(100 * a / n)}%`; }).catch(e => { console.error(e); ok = false; }); };
    const wait = pause_(.32);
    // first: 들어가기 앞서 서버에 알리는 일. 갈 곳의 자료를 다 받은 뒤에 함 (못 받으면 마을에 남으므로). {f, r}을 돌려주면 그리로 감 (동료를 찾아갈 때)
    if (f) await need(); else b.textContent = '동료에게 가고 있어요';
    if (first && ok) try { const q = await first(); if (q) { ({ f, r } = q); await need(); } } catch (e) { f = null; toast(safe(e.message)); }
    await wait;
    b.textContent = '';
    if (mode === 'play') {
        if (ok && f) f(); else if (!S || !S.town) town();
        if (!ok) toast('그림을 받지 못했어요. 연결을 확인하고 다시 해 주세요', 5000);
    }
    if (V && S) V.frame(0);
    await pause_(.08);
    $('fade').classList.remove('on');
    moving = false;
    for (const i of wants) answer(i);
    wants.clear();
    tidy();
    mates.panel();
    if (calls) { const d = calls; calls = null; mates.call(d); }
}
/* 던전에서 마을로: 푸른 문을 열고 들어감 */
async function goTown() {
    if (!S || S.town || S.over || S.door || moving) return;
    if (S.p.st === 'dead') { const keep = borrowed(); if (S.crew) fade(() => { if (!keep) { run = null; hero.shop = makeShop(random, level()); } town(); }); return; }      // 일으켜 주기를 기다리지 않고 마을에서 일어남
    if (S.danger) { toast('괴물이 가까이 있어서 문을 열 수 없어요'); return; }
    const s = S, p = S.p;
    s.door = { x: p.x, z: p.z };
    p.safe = 2;
    snd.play('bell', .6, 1.2);
    await pause_(.9);
    if (S !== s || s.over || mode !== 'play') return;
    fade(() => { if (!borrowed()) run = s.data(); town(true, s.crew ? live.at : ''); });
}
/* 층을 끝냄(이기거나 짐): 하던 층은 사라지고 상인의 물건이 바뀜 */
function done(how) {
    S.over = how;
    over = true;
    if (!borrowed()) run = null;
    settle();
    hero.shop = makeShop(random, level());
    put(true);
}

/* ───────── 조작 ─────────
   컴퓨터에서는 마우스만으로도, 자판과 함께로도 함. 마우스만: 바닥을 누르면 그곳까지 걸어가고(벽은 돌아서) 괴물을 누르면 다가가 쓰러질 때까지 벰.
   자판과 함께: W A S D로 걸으면서 왼쪽 단추로 커서 쪽을 벰. 기술과 구르기도 커서 쪽으로 나감. 다른 동작을 하는 중에 누른 기술은 want에 잠깐 두었다가 이어서 함
   mouse: on 마우스를 쓰는 중, over 커서가 게임 그림 위에 있음, left·right 지금 눌린 단추, down 왼쪽 단추로 게임을 누르는 중, foe 괴물을 눌러 시작함, cast 오른쪽 단추로 opt.right를 하는 중, t 누른 때, tap 짧게 눌러도 이때까지는 벰
   dest: 갈 곳 { x, z, near, who } 또는 { f 괴물 } 또는 { q 부술 물건 }, wasd: 마지막으로 자판으로 걸었음 */
const keys = {}, stick = { id: null, x: 0, y: 0, dx: 0, dy: 0 }, mouse = { on: false, over: false, left: false, right: false, down: false, foe: false, cast: false, x: 0, y: 0, t: 0, tap: 0 };
let atk = false, dest = null, want = null, wasd = false, whirl = false, grabT = 0;      // whirl: 회오리 단추를 누르고 있음, grabT: 줍기를 누른 때
const K = { KeyW: [0, -1], KeyS: [0, 1], KeyA: [-1, 0], KeyD: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1], ArrowLeft: [-1, 0], ArrowRight: [1, 0] };
const busy = () => mode !== 'play' || stop || !S || over || moving;
const cast = i => { if (!busy()) { tour = null; if (i === 3) S.roll(); else S.skill(i); } }, ask_ = i => { if (!busy()) { tour = null; want = { i, t: S.t + .35 }; } }, act = i => { if (i === 4) drink(); else if (i === 5) toll(); else if (i === 6) puton(); else if (i >= 0) ask_(i); };      // i: DEEDS의 순번
const toll = () => { if (!busy() && !S.town && S.ring()) tour = null; };
cv.addEventListener('touchstart', e => e.preventDefault(), { passive: false });               // 휙 뗀 뒤 크롬이 다음 단추 누름을 삼키지 않게
stage.addEventListener('contextmenu', e => { e.preventDefault(); if (tab === 'keys' && catching >= 0 && catching < RIGHTS) setRight(catching); });
document.addEventListener('gesturestart', e => e.preventDefault());
addEventListener('keydown', e => {
    if (tab === 'keys' && (catching >= 0 || e.repeat) && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); if (!e.repeat) caught(e.code); return; }      // 단축키 창에서 단추를 고르는 중. 꾹 누른 것이 고른 칸을 다시 누르지 않게 함
    if (e.ctrlKey || e.metaKey || e.altKey || e.repeat && !K[e.code] || e.target.tagName === 'INPUT' && e.target.type === 'text') return;
    if (e.code === 'Enter' && mode === 'play' && !tab && S && S.crew && $('talk').hidden) { e.preventDefault(); mates.talk(true); let_go(); if (S.town) $('talk').querySelector('input').focus(); return; }
    if (e.code === 'Escape') { if (tab) { if (mode === 'title' || !fixed) close(); } else if (mode === 'play') pause(); return; }
    if (mode !== 'play') return;
    keys[e.code] = true;
    if (tab === 'map' && (e.code === 'KeyM' || e.code === 'Tab')) { e.preventDefault(); return shut(); }
    if (e.code === 'KeyI' || e.code === 'KeyB' || e.code === 'KeyC') return tab === 'bag' ? close() : !tab || tab === 'skill' ? bag() : 0;
    if (e.code === 'KeyK') return tab === 'skill' ? close() : !tab || tab === 'bag' ? skills() : 0;
    if (stop) return;
    if (S && S.town && /^Digit[1-4]$/.test(e.code)) return way(WAYS[e.code.at(-1) - 1]);
    const deed = opt.keys.indexOf(e.code);
    if (K[e.code] || deed >= 0 || e.code === 'Space' || e.code === 'Tab') e.preventDefault();
    if (K[e.code]) wasd = true;
    if (e.code === 'KeyJ' || e.code.startsWith('Arrow')) mouse.on = false;      // 자판만 쓰는 사람: 커서가 아니라 가까운 적에게
    if (e.code === 'KeyM' || e.code === 'Tab') big();
    if (e.code === 'Escape' || K[e.code]) tour = null;
    if (e.code === 'KeyT') goTown();
    if (e.code === 'KeyE' || e.code === 'KeyF') { if (S.town) talk(); else grab(); }
    if (deed >= 0) act(deed);
});
addEventListener('keyup', e => { keys[e.code] = false; if (e.code === 'KeyE' || e.code === 'KeyF') grabT = 0; });
const drop = () => { stick.id = null; stick.dx = stick.dy = 0; $('stick').hidden = true; }, let_go = () => { for (const k in keys) keys[k] = false; mouse.down = mouse.cast = atk = whirl = false; dest = want = null; grabT = 0; drop(); };
addEventListener('blur', let_go);
const knob = $('stick'), knobAt = () => { knob.style.left = stick.x + 'px'; knob.style.top = stick.y + 'px'; };
cv.addEventListener('pointerdown', e => {
    if (busy()) return;
    snd.wake();
    if (e.pointerType === 'mouse') return;      // buttons()에서 봄
    mouse.on = false;
    if (e.clientX <= innerWidth * .6) lean(e);
});
/* 손가락을 댄 자리에 조이스틱을 엶. card: 새 장비 알림 위에서 시작함 (끌지 않고 떼면 바로 낌) */
function lean(e, card = null) {
    if (stick.id !== null) return;
    tour = null;
    Object.assign(stick, { id: e.pointerId, x: e.clientX, y: e.clientY, dx: 0, dy: 0, far: 0, card });
    knob.hidden = false;
    knobAt();
    knob.firstElementChild.style.transform = '';
    try { cv.setPointerCapture(e.pointerId); } catch { /* 이미 떨어진 손가락 */ }
}
/* 마우스 단추. 하나를 누른 채 다른 단추를 누르거나 떼면 pointerdown·pointerup이 오지 않고 pointermove로 옴 */
function buttons(e) {
    if (e.pointerType !== 'mouse') return;
    const l = !!(e.buttons & 1), r = !!(e.buttons & 2);
    mouse.x = e.clientX; mouse.y = e.clientY; mouse.over = e.target === cv;
    if (l || r || e.movementX || e.movementY) mouse.on = true;
    if (l !== mouse.left) { mouse.left = l; if (!l) release(); else if (mouse.over && !busy()) press(); }
    if (r !== mouse.right) { mouse.right = r; mouse.cast = r && mouse.over && !busy(); if (mouse.cast) act(opt.right); }
}
for (const n of ['pointerdown', 'pointermove', 'pointerup', 'pointercancel']) addEventListener(n, buttons, true);
addEventListener('pointermove', e => {
    if (e.pointerId !== stick.id) return;
    let x = e.clientX - stick.x, y = e.clientY - stick.y;
    const d = hypot(x, y), R = 48;
    stick.far = max(stick.far, d);
    if (d > R) { const k = (d - R) / d; stick.x += x * k * .9; stick.y += y * k * .9; knobAt(); x *= R / d; y *= R / d; }
    stick.dx = x / R; stick.dy = y / R;
    knob.firstElementChild.style.transform = `translate(${x}px,${y}px)`;
});
for (const n of ['pointerup', 'pointercancel']) addEventListener(n, e => { if (e.pointerId !== stick.id) return; const q = stick.far < 10 && n === 'pointerup' && stick.card; drop(); if (q) puton(q); });
function hold(b, f, up) {
    b.addEventListener('touchstart', e => e.preventDefault(), { passive: false });
    b.addEventListener('pointerdown', e => { e.preventDefault(); e.stopPropagation(); snd.wake(); b.classList.add('on'); try { b.setPointerCapture(e.pointerId); } catch { /* 이미 떨어진 손가락 */ } f(); });
    for (const n of ['pointerup', 'pointercancel', 'lostpointercapture']) b.addEventListener(n, () => { b.classList.remove('on'); if (up) up(); });
}
const drink = () => { if (busy() || S.town) return; if (!S.potion() && S.p.pot < 1) toast('물약이 없어요. 괴물 열둘을 쓰러뜨릴 때마다 하나씩 생겨요'); };
hold($('b-atk'), () => { if (S && S.town) talk(); else if (hud.take) grab(); else { atk = true; tour = null; } }, () => { atk = false; grabT = 0; });
hold($('b-roll'), () => cast(3));
[0, 1, 2].forEach(i => hold($('b-' + i), () => { cast(i); if (!i) whirl = true; }, () => { if (!i) whirl = false; }));
hold($('b-pot'), drink);
hold($('b-bell'), toll);
/* 줍기: 누르면 하나, 누르고 있으면 손이 닿는 것을 모두 */
const grab = () => { if (busy()) return; S.grab(); grabT = performance.now(); };
function grabbing() { const b = $('b-atk'), k = grabT ? min(1, (performance.now() - grabT) / 450) : 0; if (k >= 1) { grabT = 0; if (!busy()) S.grabAll(); } if (+b.dataset.h !== k) { b.dataset.h = k; b.style.setProperty('--h', k < 1 ? k : 0); } }
hold($('grab'), grab, () => { grabT = 0; });
$('b-bag').onclick = () => { if (!busy()) bag(); };
$('b-skill').onclick = () => { if (!busy()) skills(); };
$('hold').onclick = () => pause();
$('home').onclick = () => { if (!busy()) goTown(); };
const big = () => { if (busy()) return; if (S.town) journey(); else panels.atlas(); };
$('mapb').onclick = $('b-map').onclick = big;
$('b-quest').onclick = () => { if (!busy()) panels.quests(); };
/* 마을에서 바로 가기: 그 사람 앞에 서서 창을 엶 */
const WAYS = ['smith', 'trader', 'trunk', 'down'];
function way(k) {
    const q = !busy() && S.town && S.F.people.find(q => q.k === k);
    if (!q) return;
    let_go();
    Object.assign(S.p, { x: q.at[0], z: q.at[1], a: atan2(q.x - q.at[0], q.z - q.at[1]), st: 'idle' });
    V.at.set(S.p.x, 0, S.p.z);
    met = S.who = q;
    snd.play('tick');
    TALK[k]();
    drawn = false;
}
for (const b of $('ways').children) b.onclick = () => way(b.dataset.go);
/* 큰 지도에서 고른 곳까지 알아서 걸음. 적을 만나거나 손을 대면 멈춤 */
function travel(path, name) {
    shut();
    if (!path || S.town || S.over) return;
    if (S.danger) { toast('적이 가까이 있어서 걸어갈 수 없어요'); return; }
    tour = { way: path, name: name || '', i: 0, t: S.t };
    hud.stale();
}
function guide() {
    const p = S.p, T = tour, W = T.way, last = W.length - 1, off = i => hypot(W[i][0] - p.x, W[i][1] - p.z);
    for (let i = min(last, T.i + 9); i >= T.i; i--) if (off(i) < 1.9) { if (i > T.i) { T.i = i; T.t = S.t; } break; }
    if (off(last) < .7 || S.t - T.t > 4) { if (off(last) > 2.5) toast('길이 막혀서 멈췄어요'); tour = dest = null; hud.stale(); return; }
    const i = min(last, T.i + 6);
    if (!dest || dest.step !== i) dest = { x: W[i][0], z: W[i][1], near: i === last ? .5 : 1, step: i };
}

const G = { x: 0, z: 0 };
/* 화면의 점이 가리키는 바닥 */
function ground(px, py) { const c = V.cam, v = V.tmp.set(px / V.w * 2 - 1, 1 - py / V.h * 2, .5).unproject(c).sub(c.position), k = -c.position.y / v.y; G.x = c.position.x + v.x * k; G.z = c.position.z + v.z * k; return G; }
const walking = () => { for (const k in K) if (keys[k]) return true; return hypot(stick.dx, stick.dy) >= .14; }, still_ = () => keys.ShiftLeft || keys.ShiftRight;
/* 커서에서 그 자리에 선 것까지(m). h는 키: 발밑이 아니라 몸이나 머리를 눌러도 되게 */
function gap(x, z, h) {
    const a = V.xy(x, 0, z), b = V.xy(x, h, z), c = V.xy(x + Math.SQRT1_2, 0, z - Math.SQRT1_2), dx = b.x - a.x, dy = b.y - a.y, k = max(0, min(1, ((mouse.x - a.x) * dx + (mouse.y - a.y) * dy) / (dx * dx + dy * dy || 1)));
    return hypot(mouse.x - a.x - dx * k, mouse.y - a.y - dy * k) / (hypot(c.x - a.x, c.y - a.y) || 1);
}
/* 커서가 가리키는 것 */
function point() {
    const g = ground(mouse.x, mouse.y), x = g.x, z = g.z;
    if (S.town) {
        const q = S.F.people.find(q => gap(q.x, q.z, q.h || 2.25) < .9), d = S.door;
        return q ? { x: q.at[0], z: q.at[1], near: .3, who: q } : d && gap(d.x, d.z, 2.6) < 1 ? { x: d.x, z: d.z, near: .3 } : { x, z, near: .3 };
    }
    let f = null, most = 1;
    for (const v of S.foes) if (v.hp > 0 && V.light.at(v.x, v.z) > .15) { const d = gap(v.x, v.z, FOES[v.k].h * v.size) / (v.r + .5); if (d < most) { most = d; f = v; } }
    if (f) return { f };
    const q = S.F.props.find(q => q.hp && !q.gone && gap(q.x, q.z, q.k === 'urn' ? .6 : 1.3) < q.r + .15);
    if (q) return { q };
    const l = S.loot.find(l => !l.gold && gap(l.x, l.z, 1.1) < .6) || S.exitAt && hypot(S.exitAt.x - x, S.exitAt.z - z) < 1.8 && S.exitAt;
    return l ? { x: l.x, z: l.z, near: .3 } : { x, z, near: .3 };
}
function press() {
    tour = null;
    Object.assign(mouse, { down: true, t: performance.now(), foe: false });
    dest = null;
    const o = point();
    if (o.who && o.who === S.who) { talk(); return; }
    mouse.foe = !!o.f;
    if (steer(o)) mouse.tap = S.t + .25;
}
/* 짧게 눌렀으면 하던 대로 끝까지, 길게 누르고 있었으면 떼는 대로 멈춤 */
function release() { if (mouse.down && performance.now() - mouse.t > 350 && dest && !dest.who) dest = null; mouse.down = false; }
/* 왼쪽 단추로 가리킨 것에 따라 갈 곳을 정함. 제자리에서(또는 걸으면서) 커서 쪽을 벨 것이면 true */
function steer(o = point()) {
    const p = S.p;
    if (walking() || !S.town && (still_() || wasd && !o.f && !o.q && S.danger)) { dest = null; return !S.town; }
    if (mouse.foe) {                                                                        // 괴물을 누른 채로 있으면 그 괴물을, 쓰러지면 곁의 괴물을 이어서
        if (dest && dest.f && dest.f.hp > 0) return false;
        const far = f => hypot(f.x - p.x, f.z - p.z) - f.r, f = o.f || S.foes.filter(f => f.hp > 0 && f.st !== 'sleep' && far(f) < S.s.reach + 2 && S.clear(p.x, p.z, f.x, f.z)).sort((a, b) => far(a) - far(b))[0];
        if (f) { dest = { f }; return false; }
        mouse.foe = false;
    }
    if (o.f || o.q) { if (!dest || dest.f !== o.f || dest.q !== o.q) dest = o; return false; }
    wasd = false;
    if (dest && dest.near) { if (hypot(dest.x - o.x, dest.z - o.z) > .05) Object.assign(dest, o); } else dest = o;
    return false;
}
/* 그 자리 쪽으로 걸음. 벽과 관과 용암은 돌아감. 더 갈 곳이 없으면 true */
function walk(x, z, near) {
    const p = S.p, I = S.in, d = dest, hold = mouse.down && performance.now() - mouse.t > 350;
    if (hypot(x - p.x, z - p.z) <= near) return true;
    if (d.direct || !(d.at > S.t) || hypot(d.tx - x, d.tz - z) > .6) {
        d.way = S.trail(x, z, hold ? hypot(x - p.x, z - p.z) * 1.8 + 2 : undefined);        // 누른 채로 끌고 다닐 때는 멀리 돌아가지 않음
        Object.assign(d, { direct: d.way.length === 1 && d.way[0][0] === x && d.way[0][1] === z, at: S.t + .3, tx: x, tz: z });
    }
    while (d.way.length && hypot(d.way[0][0] - p.x, d.way[0][1] - p.z) < .25) d.way.shift();
    if (!d.way.length) return true;
    if (p.st !== 'run' || !(hypot(p.x - d.px, p.z - d.pz) < .25)) { d.px = p.x; d.pz = p.z; d.since = S.t; } else if (S.t - d.since > .8) return true;      // 제자리걸음
    const [u, v] = d.way[0], l = hypot(u - p.x, v - p.z);
    I.x = (u - p.x) / l; I.z = (v - p.z) / l;
    return false;
}
/* 정한 곳으로 가거나, 닿는 곳에 있으면 벰(true) */
function follow() {
    const p = S.p, I = S.in, o = dest.f || dest.q;
    if (!o) { if (walk(dest.x, dest.z, dest.near)) dest = null; return false; }
    if (dest.f ? o.hp <= 0 : o.gone || !o.hp) { dest = null; return false; }
    const far = hypot(o.x - p.x, o.z - p.z), r = dest.f ? S.s.reach - .25 + o.r : S.s.reach + (o.k === 'urn' ? -.1 : .2);
    if (far <= r && S.clear(p.x, p.z, o.x, o.z)) { I.aim = { x: o.x, z: o.z, f: dest.f }; return true; }
    walk(o.x, o.z, 0);
    return false;
}
/* 눌러 둔 기술. 했거나 할 수 없는 것이면 true, 아직이면 잠깐 뒤에 다시 */
function perform(i, free) {
    const p = S.p, I = S.in, A = I.aim;
    if (i < 3) { const ok = S.skill(i); if (ok && i === 2 && !(dest && dest.f)) dest = null; return ok || S.ev.some(v => v.e === 'nomana'); }
    if (p.st === 'ice') { S.roll(); return true; }
    const x = I.x, z = I.z;
    if (free && A) { const l = hypot(A.x - p.x, A.z - p.z) || 1; I.x = (A.x - p.x) / l; I.z = (A.z - p.z) / l; }      // 걷는 중이 아니면 커서 쪽으로 구름
    if (S.roll()) { dest = null; return true; }
    I.x = x; I.z = z;
    return false;
}
function input() {
    const I = S.in, p = S.p, go = walking();
    let x = stick.dx, y = stick.dy, a = atk || keys.KeyJ;
    for (const k in K) if (keys[k]) { x += K[k][0]; y += K[k][1]; }
    const l = hypot(x, y);
    if (l > 1) { x /= l; y /= l; }
    if (l < .14) x = y = 0;
    I.x = (x + y) * Math.SQRT1_2; I.z = (y - x) * Math.SQRT1_2;
    I.aim = null;
    I.spin = whirl || !!keys[opt.keys[0]] || mouse.cast && opt.right === 0;
    if (mouse.down ? steer() : S.t < mouse.tap) a = true;
    if (go || a) dest = tour = null;
    if (tour) { if (S.danger) { tour = dest = null; hud.stale(); toast('적을 만나서 멈췄어요'); } else guide(); }
    if (mouse.on && mouse.over && !S.town) { const o = point(), g = o.f || ground(mouse.x, mouse.y); I.aim = { x: g.x, z: g.z, f: o.f }; }
    const aim = I.aim;
    if (dest && follow()) a = true;
    I.atk = !!a;
    // 기술은 쫓던 괴물이 아니라 커서가 가리키는 쪽으로
    const held = [0, 1, 2].filter(i => keys[opt.keys[i]] || mouse.cast && opt.right === i);
    if (want || held.length) {
        const was = I.aim;
        I.aim = aim;
        if (want) { if (perform(want.i, !go) || S.t > want.t) want = null; }
        else for (const i of held) if (p.cd[i] <= 0 && p.mp >= SKILLS[ACTIVE[i]].mp) perform(i);
        I.aim = was;
    }
}

/* ───────── 마을 사람 ───────── */
let met = null, still = 0;
const TALK = { smith: () => smith(), trader: () => trader(), trunk: () => trunk(), down: () => journey(), abyss: () => pit() };
const bag = () => panels.bag(), skills = i => panels.skills(i), journey = () => panels.journey();
function talk() { if (busy() || !S.town || !S.who) return; met = S.who; let_go(); snd.play('tick'); TALK[S.who.k](); }
/* 곁에 멈춰 서면 창이 저절로 열림. 창을 닫은 뒤에는 멀어졌다가 다시 와야 */
function visit(dt) {
    const w = S.who, I = S.in;
    $('b-atk').classList.toggle('near', !!w);
    if (!w) met = null;
    still = w && w !== met && !I.x && !I.z ? still + dt : 0;
    if (still > .16) { still = 0; talk(); return; }
    if (S.door && hypot(S.door.x - S.p.x, S.door.z - S.p.z) < 1) { const c = mateDoor(); if (c) { S.door = null; meet(c.id); } else if (run) { snd.play('bell', .5, 1.3); dive({ run }); } else S.door = null; }
}

/* ───────── 한 장마다 ───────── */
let panelT = 0, last = 0, ms = 16, slowT = 0, acc = 0, slowmo = 0, freeze = 0, saveT = 0, drawn = false, ready = false, away = false;
const LEV = [1, .8, .65];
function light(q) { opt.q = q; V.sun.castShadow = q < 2; V.quality(LEV[q]); }
function loop(t) {
    requestAnimationFrame(loop);
    const raw = t - last, dt = min(.05, raw / 1000 || .016);
    last = t;
    if (mode !== 'play' || document.hidden || away || !S || window.__hold) return;
    if (raw < 200 && !stop) watch(raw);
    if (downAt && S.crew && t - downAt > 4000) { S.band([], true); mates.panel(); if (!S.town) toast('연결이 끊겨서 혼자 이어서 해요'); }
    step(dt);
    live.beat(S, t);
    if (S.crew || t - panelT > 500) { panelT = t; mates.panel(); }
}
function step(dt) {
    const co = S.crew, halt = stop && !co || over && S.over === 'win';                      // 함께 하는 동안에는 창을 열어도 세상이 멈추지 않음
    if (halt && !S.town) { if (!drawn) { V.frame(0); draw(0); drawn = true; } return; }      // 던전에서 창을 연 동안은 한 장만 그려 둠
    drawn = false;
    if (!halt) {
        let d = dt;
        if (co) { freeze = slowmo = 0; if (tab === 'bless') S.p.safe = max(S.p.safe, .4); }
        if (freeze > 0) { freeze -= dt; d *= .12; }
        if (slowmo > 0) { slowmo -= dt; d *= .35; }
        if (moving || stop) { S.in.x = S.in.z = 0; S.in.atk = S.in.spin = false; } else input();
        grabbing();
        acc += d;
        let n = 0;
        while (acc >= 1 / 60 && n++ < 4) { acc -= 1 / 60; S.step(1 / 60); events(); if (stop && !S.crew || S.over) break; }
        if (n >= 4) acc = 0;
        if (S.town && !moving && !stop) visit(dt);
        if ((saveT += dt) > 15) { saveT = 0; dawnOf(); if (!S.over) put(true); }
        dt = d;
    }
    V.frame(dt);
    draw(dt);
    if (S.over === 'lose' && !over) { done('lose'); const s = S; setTimeout(() => { if (S === s && mode === 'play') endCard(); }, 1500); }
}
/* 느린 기기에서는 그림을 조금 거칠게 */
function watch(r) { ms += (r - ms) * .04; if (ms > 23) { slowT += r; if (slowT > 2500 && opt.q < 2) { light(opt.q + 1); keep(); slowT = 0; ms = 16; } } else slowT = 0; }
/* 화면의 모양: arc는 엄지로 누르는 휴대폰과 좁은 창, 나머지는 PC의 아래 줄. PC에서는 창의 크기에 맞춰 줄이거나 키움(--k) */
let arc = TOUCH;
function fit() {
    const W = innerWidth, H = innerHeight, half = W / 2 / 758, f = min(half, H / 820);
    arc = TOUCH || W < 660;
    const k = arc ? 1 : f > 1 ? min(1.3, 1 + (f - 1) * .5) : max(.66, f);
    stage.classList.toggle('arc', arc); stage.classList.toggle('row', !arc); stage.classList.toggle('tight', !arc && half < .72); stage.classList.toggle('quiet', !arc && W < 1000);
    stage.style.setProperty('--k', k.toFixed(3));
    hud.fit(W, H, min(devicePixelRatio || 1, 2), k, arc);
    seat();
    if (V) V.size();
    drawn = false;
    if (tab === 'map') panels.atlas(); else if (tab === 'bag') bag(); else if (tab === 'skill') skills();
}
addEventListener('resize', fit);
/* 화면 위 글자. nag: 같은 알림을 잇달아 띄우지 않게, sayT: 큰 글자가 남은 시간 */
let nag = 0, sayT = 0;
const number = (x, y, z, n, k, who) => hud.number(x, y, z, n, k, who);
function draw(dt) {
    nag = max(0, nag - dt);
    hud.draw(dt);
    if (tab === 'map') panels.sight(true);
    if (sayT > 0 && (sayT -= dt) <= 0) $('say').classList.remove('on');
}

const near = v => v.x == null ? 1 : max(.15, 1 - hypot(v.x - S.p.x, v.z - S.p.z) / 16);
// 괴물마다 [소리, 빠르기]: 깨어날 때, 쓰러질 때, 할퀼 때
const WOKE = { skel: ['growl', 1.3], arch: ['growl', 1.3], cult: ['growl', .8], bloat: ['growl', .7], drown: ['gurgle', 1], crab: ['click', 1], hag: ['gurgle', 1.5], fknight: ['clang', .6], farch: ['growl', 1.15], wolf: ['snarl', 1], imp: ['imp', 1], ringer: ['hand', .8], golem: ['golem', 1] };
const FELL = { skel: ['bones', 1], arch: ['bones', 1], drown: ['gurgle', .7], crab: ['shell', .6], hag: ['die', 1.35], fknight: ['clang', .5], farch: ['die', 1.15], wolf: ['snarl', .6], imp: ['imp', .7], ringer: ['die', .85], golem: ['golem', .7] };
const CLAW = { crab: ['click', 1.1], wolf: ['snarl', 1.2], drown: ['swing', .75], fknight: ['swing', .7], golem: ['slam', 1.2], imp: ['swing', 1.25] };
const DOOR = { key: '', seal: '봉인이 풀려 잠긴 문이 열렸어요', valve: '물이 빠지면서 잠긴 문이 열렸어요', bowl: '불기운에 얼어붙은 문이 녹았어요', sbell: '용암이 식고 잠긴 문이 열렸어요', chain: '큰 종이 떨어져 문을 부쉈어요', hunt: '아래로 내려가는 문이 열렸어요' };
const SHUT = { key: () => S.loot.some(l => l.key) ? '잠긴 문이에요. 바닥에 떨어진 열쇠를 주워 오세요' : `잠긴 문이에요. ${iga(S.foes.find(f => f.elite === 'key').n)} 열쇠를 가지고 있어요`, seal: n => `봉인된 문이에요. 봉인석을 ${n}개 더 부수세요`, valve: n => `물에 잠긴 문이에요. 수문을 ${n}개 더 여세요`, bowl: n => `얼어붙은 문이에요. 화로를 ${n}개 더 켜세요`, sbell: n => `잠긴 문이에요. 작은 종을 ${n}개 더 울리세요`, chain: n => `닫힌 문이에요. 큰 종을 매단 사슬을 ${n}개 더 끊으세요`, hunt: n => `닫힌 문이에요. 괴물을 ${n}마리 더 쓰러뜨리세요` };
const WARN = { boss: '바닥이 붉어지면 구르기로 피하세요', mother: '종이 울리면 물결이 퍼져요. 구르기로 넘으세요', lord: '내려찍은 쪽으로 얼음 가시가 솟아요. 옆으로 피하세요', wolf: '떼로 번갈아 덤벼요. 벽을 등지고 싸우세요', master: '종을 내리치면 물결이 퍼지고 용암 줄기가 바뀌어요', golem: '몸을 돌리는 것이 느려요. 뒤로 돌아가서 베세요', imp: '표시한 자리로 뛰어 덮쳐요. 옆으로 피하세요' };
const left = (n, a, b) => toast(S.K.need > n ? `${a}. ${S.K.need - n}개 남았어요` : b), cry = (t, v, d, k = 1) => { const [n, r] = t[v.k] || d; snd.play(n, k * near(v), r); };
/* 일어난 일 → 소리와 글자 */
const HEAR = {
    swing: () => snd.play('swing', 1, S.s.kind === 'sword' ? 1.05 : .82), spin: () => snd.play('spin'), wave: () => snd.play('fire'), leap: () => snd.play('swing', 1, .7), slam: () => snd.play('slam'), bell: () => snd.play('bell'), roll: () => snd.play('roll'),
    burn: v => number(v.x, v.y + .1, v.z, v.n, 0, v.id), catch: () => snd.play('fire', .4, 1.4, .12), storm: () => snd.play('spin', .7, 1.2), shout: () => snd.play('roar', .5, 1.5), dawn: () => snd.play('level', .4, 1.5), frost: () => snd.play('frost'), ting: () => snd.play('clang', .8, 1.5),
    giant: () => { snd.play('roar', .6, 1.2); toast('거인의 힘이 깨어났어요'); }, phoenix: () => { snd.play('level', .8, .8); snd.play('fire'); toast('불새가 되어 되살아났어요'); }, gas: v => snd.play('slam', .6 * near(v), 1.4), chip: () => snd.play('clang', .7, .6),
    hit(v) { if (v.hard) { snd.play('shell'); hint('shell', '게의 앞껍데기는 단단해요. 옆이나 뒤에서 베세요', .1); } else snd.play(v.crit ? 'crit' : 'hit', 1, v.k === 'skel' || v.k === 'arch' ? 1.1 : .85); if (V.light.at(v.x, v.z) > .1) number(v.x, v.y + .3, v.z, v.n, v.hard ? 6 : v.crit ? 2 : 1, v.id); if (v.crit) freeze = max(freeze, .045); },
    die(v) { const bossy = FOES[v.k].boss || v.elite === 'stairs'; cry(FELL, v, ['die', 1]); if (bossy) { snd.play('die', 1, .55); slowmo = .8; tune(); } },
    hurt(v) { snd.play('hurt'); number(S.p.x, 2, S.p.z, v.n, 3, 'me'); hud.hurt(); if (tab === 'map') shut(); if (v.big && TOUCH && navigator.vibrate) try { navigator.vibrate(30); } catch { /* 떨림이 없는 기기 */ } },
    urn: () => snd.play('bones', .5, 1.5), chest: () => snd.play('chest'), altar() { snd.play('level', .7, .8); toast('푸른 불의 제단이 생명력과 마나를 채워 줬어요'); },
    toss: v => { if (v.rar === 3) snd.play('legend'); else if (v.rar >= 0 || v.key) snd.play('drop', .7); }, gold(v) { snd.play('gold', .8); number(S.p.x, 2.1, S.p.z, v.n, 4, 'me'); },
    take: v => took(v.it), full: () => toast('가방이 꽉 찼어요. 가방에서 부수거나 마을에서 팔 수 있어요'), brim: () => toast('물약을 더 들 수 없어요'), pot: () => snd.play('potion', .6, 1.3), potion(v) { snd.play('potion'); number(S.p.x, 2, S.p.z, v.n, 5, 'me'); },
    nomana() { if (nag <= 0) { nag = 1.4; toast('마나가 모자라요. 칼로 베면 마나가 차요'); } },
    level(v) { snd.play('level'); say(`레벨 ${v.lv}`, '기술 점수를 하나 얻었어요', 1.8); refresh(); put(true); },
    key() { snd.play('legend', .7, 1.2); say('뿔 달린 열쇠', '잠긴 문을 열 수 있어요', 2.2); }, gate() { snd.play('gate'); if (DOOR[S.K.way]) toast(DOOR[S.K.way]); }, locked: () => toast(SHUT[S.K.way](S.K.need - S.seals)),
    wake(v) { if (!FOES[v.k].boss) { const [n, r] = WOKE[v.k] || ['growl', 1]; snd.play(n, .7, r, .5); if (v.k === 'wolf') snd.play('howl', .7, 1, 6); } if (v.elite === 'guard') toast('상자지기가 상자를 지키고 있어요'); else if (v.elite === 'key' || v.elite === 'champ') toast(`${iga(v.n)} 나타났어요${v.elite === 'key' ? '. 열쇠를 가지고 있어요' : ''}`); },
    boss(v) { snd.play('roar', 1, { boss: 1, mother: .75, lord: .9, master: .65 }[v.k] || 1.2); if (v.k === 'mother') snd.play('toll', .8); if (v.k === 'wolf') snd.play('howl', 1, .8); snd.song('boss'); say(v.n, WARN[v.k] || WARN.boss, 2.6); },
    roar: () => snd.play('roar', .8, 1.1), wind: v => { if (v.act !== 'dash') snd.play('growl', .8, .55, .3); }, crash: () => snd.play('slam', .8, 1.15), quake: v => snd.play('slam', v.soft ? .5 : 1, v.soft ? 1.3 : .85), dash: () => snd.play('growl', 1, .6, .1),
    splash: v => snd.play('splash', near(v)), jet: v => snd.play('jet', near(v)), surf: () => snd.play('surf'), toll: v => snd.play('toll', near(v), 1, .3), hold: v => snd.play('clang', .3, v.p.k === 'bowl' ? .9 : .45, .5),
    iced() { snd.play('iced'); hint('iced', TOUCH ? '얼어붙었어요! 구르기 단추를 두드리면 빨리 풀려요' : `얼어붙었어요! ${keyName(opt.keys[3])} 단추를 두드리면 빨리 풀려요`, .05); }, crack: () => snd.play('crack'), ice: v => snd.play('ice1', near(v), 1, .07),
    valve(v) { snd.play('valve'); left(v.n, '수문을 열었어요', '마지막 수문을 열었어요'); put(true); }, bowl(v) { snd.play('bowl'); left(v.n, '화로에 불이 붙었어요', '화로가 모두 타올랐어요'); put(true); },
    chant: v => v.k === 'hag' ? snd.play('gurgle', .5 * near(v), 1.5, .2) : snd.play('fire', .3 * near(v), .6, .2), bolt: v => snd.play('fire', .5 * near(v), 1.3), claw: v => cry(CLAW, v, ['swing', .9], .6), arrow: v => snd.play('arrow', near(v)), rise: () => snd.play('bones', .5, .8, .2), burst: () => snd.play('fire', .8, .8),
    call: () => { if (S.deep === 2) snd.play('howl', .9, 1.1); say(['일어나라, 내 종들아', '물에서 무리가 기어 올라와요', '늑대 떼가 몰려와요', '쇳물에서 악마들이 튀어나와요'][S.deep], '', 1.4); }, seal(v) { snd.play('seal'); left(v.n, '봉인석을 부쉈어요', '마지막 봉인석을 부쉈어요'); },
    chime(v) { snd.play('chime'); hero.tips.sbell = 1; left(v.n, '작은 종이 울려 용암 줄기 하나가 식었어요', '마지막 종이 울렸어요'); put(true); }, chain(v) { snd.play('snap'); left(v.n, '사슬을 끊었어요', '마지막 사슬을 끊었어요'); put(true); }, fall: () => V.later(.38, () => snd.play('fall')),
    flow: () => snd.play('sizzle', .5, .7), sear() { snd.play('sizzle'); hint('sear', '뜨거운 용암이에요. 쇠다리나 검게 식은 쪽으로 건너세요', .05); }, leapt: v => snd.play('imp', near(v), 1.1), pounce: v => snd.play('slam', .45 * near(v), 1.5), boom: v => snd.play('boom', near(v)), erupt: v => snd.play('boom', .55 * near(v), 1.35, .08),
    hand(v) { snd.play('hand', near(v)); hint('ringer', '종지기 사제가 종을 울리면 다른 괴물이 세져요. 먼저 쓰러뜨리세요', .4); }, knoll() { snd.play('toll', 1, .8); snd.play('slam'); }, helm() { snd.play('fall', .9, 1.3); say('머리에 쓴 종이 깨졌어요', '더 빠르고 사나워져요', 2); }, melted: () => snd.play('boom', .9, .8), husk: () => snd.play('bell', .5, 1.5),
    way(v) { snd.play('legend', .6, .8); if (S.ab) toast(v.boss ? '푸른 문이 열렸어요. 들어가면 축복을 고르고 더 깊이 내려가요' : '계단을 막던 불이 꺼졌어요. 더 깊이 내려갈 수 있어요', 5000); else toast(v.boss ? '푸른 문이 열렸어요. 들어가면 이 층이 끝나요' : '계단을 막던 불이 꺼졌어요. 내려갈 수 있어요', 5000); put(true); },
    exit(v) { if (S.ab) return deeper(v.next); done('win'); snd.play('bell', .8); endCard(); },
    belled() { snd.play('bell', .4, 1.5); hint('bell', TOUCH ? '검은 종이 가득 찼어요. 종 단추를 누르면 둘레의 적을 한꺼번에 때리고 잠깐 멈춰 세워요' : `검은 종이 가득 찼어요. ${keyName(opt.keys[5])}를 누르면 둘레의 적을 한꺼번에 때리고 잠깐 멈춰 세워요`, .1); },
    nobell() { if (nag <= 0) { nag = 1.4; toast('종이 아직 덜 찼어요. 괴물을 쓰러뜨리면 차올라요'); } },
    ring() { snd.play('toll', 1, .75); snd.play('bell', 1, .7); hud.toll(); freeze = max(freeze, .06); if (TOUCH && navigator.vibrate) try { navigator.vibrate(60); } catch { /* 떨림이 없는 기기 */ } },
    perfect() { snd.play('chime', .8, 1.5); hud.perfect(); }, pillar: v => snd.play('fire', near(v), .75, .08), blast: v => snd.play('boom', .8 * near(v), 1.1), rift: v => snd.play('crack', .6 * near(v), .8, .06), hook: () => snd.play('clang', .6, 1.4),
    quest(v) { snd.play('level', .5, 1.4); toast(`의뢰를 마쳤어요. ${saying(hero.quest.q[v.i])}`, 5000, { c: '#8fe07a' }); refresh(); put(true); },
    codex(v) { toast(`전설 도감에 ${eul(v.it.n)} 적었어요${v.set ? '. 생명력과 공격력이 2% 늘었어요' : ''}`, 5000, { c: RC[3] }); put(true); },
    downed() { snd.play('die', .8, 1.2); let_go(); say('쓰러졌어요', '동료가 곁에 3초 서 있으면 일어나요', 999); },
    risen(v) { snd.play('level', .7); say('다시 일어났어요', `${safe(v.n)}님이 일으켜 줬어요`, 2); },
};
/* 동료에게 일어난 일의 소리와 글자 */
const PAL = {
    swing: v => snd.play('swing', .45 * near(v)), wave: v => snd.play('fire', .5 * near(v)), leap: v => snd.play('swing', .5 * near(v), .7), slam: v => snd.play('slam', .6 * near(v)), bell: v => snd.play('bell', .5 * near(v)), storm: v => snd.play('spin', .4 * near(v), 1.2), shout: v => snd.play('roar', .3 * near(v), 1.5),
    ring: v => { snd.play('toll', .6 * near(v), .75); snd.play('bell', .6 * near(v), .7); }, perfect: v => snd.play('chime', .3 * near(v), 1.5), pillar: v => snd.play('fire', .5 * near(v), .75, .08), blast: v => snd.play('boom', .5 * near(v), 1.1), rift: v => snd.play('crack', .3 * near(v), .8, .06), hook: v => snd.play('clang', .3 * near(v), 1.4),
    frost: v => snd.play('frost', .5 * near(v)), phoenix: v => snd.play('fire', .7 * near(v)), iced: v => snd.play('iced', .5 * near(v)), ting: v => snd.play('clang', .4 * near(v), 1.5), level(v) { snd.play('level', .4); toast(`<div><b style="color:${tint(v.by)}">${safe(v.by.name)}</b>님의 레벨이 올랐어요</div>`); },
    downed(v) { snd.play('die', .7, 1.2); toast(`<div><b style="color:${tint(v.by)}">${safe(v.by.name)}</b>님이 쓰러졌어요. 곁에 서서 일으켜 주세요</div>`, 5000); },
};
function events() {
    const s = S;
    for (const v of S.ev.splice(0)) {
        const q = V.fx.shake, f = (v.by ? PAL : HEAR)[v.e];
        V.on(v);
        if (v.by) V.fx.shake = max(q, min(V.fx.shake, .15));
        if (f) f(v);
        if (S !== s) return;
    }
}

/* ───────── 알림 ───────── */
function say(a, b, t) { $('say').innerHTML = `<b>${a}</b><span>${b}</span>`; $('say').classList.add('on'); sayT = t; }
/* 처음 한 번만 보이는 도움말 */
function hint(k, t, d) { if (hero.tips[k]) return; hero.tips[k] = 1; const s = S; setTimeout(() => { if (mode === 'play' && S === s) toast(t, 6500); }, d * 1000); }
function toast(t, d = 3200, o = {}) {
    const T = $('toast'), e = document.createElement('div');
    e.innerHTML = o.html || t;
    if (o.c) e.style.setProperty('--c', o.c);
    T.append(e);
    while (T.children.length > 3) T.firstChild.remove();
    setTimeout(() => e.remove(), d);
}
/* 방금 주운 더 센 장비: 누르거나(PC는 G) 해서 싸우다가도 바로 낌 */
const finds = [];
function find(it, d) {
    const e = document.createElement('button'), q = { it, e };
    e.type = 'button'; e.style.setProperty('--c', RC[it.rar]); e.setAttribute('aria-label', `${it.n}, 전투력 ${d} 늘어남, 바로 끼기`);
    e.innerHTML = `<img src="${icon(it.i)}" alt=""><span><b>${it.n}</b><small><em>▲${d}</em> ${TOUCH ? '눌러서 끼기' : '바로 끼기'}<kbd>${keyName(opt.keys[6])}</kbd></small></span>`;
    e.addEventListener('touchstart', v => v.preventDefault(), { passive: false });
    e.addEventListener('pointerdown', v => { if (v.pointerType !== 'mouse') { v.preventDefault(); if (busy()) return; mouse.on = false; lean(v, q); } });
    e.onclick = () => puton(q);
    finds.push(q); $('find').append(e);
    while (finds.length > 2) lose(finds[0]);
    setTimeout(lose, 9000, q);
}
function lose(q) { const i = finds.indexOf(q); if (i >= 0) { finds.splice(i, 1); q.e.remove(); } }
function puton(q = finds.at(-1)) { if (!q || mode !== 'play' || over || moving) return; lose(q); if (hero.bag.includes(q.it)) { wear(q.it); toast(`${eul(q.it.n)} 꼈어요`, 2200, { c: RC[q.it.rar] }); } }
function took(it) {
    const d = gain(hero, it);
    snd.play('equip', .5, 1.2);
    if (d > 0) find(it, d); else toast('', 2600, { c: RC[it.rar], html: `<img src="${icon(it.i)}" alt=""><span>${it.n}</span>` });
    refresh();
    if (d > 0) hint('gear', TOUCH ? '더 센 장비는 알림을 눌러 바로 낄 수 있어요' : `더 센 장비는 ${keyName(opt.keys[6])}를 눌러 바로 낄 수 있어요`, .6);
    if (hero.bag.length > BAG - 4) hint('full', '가방이 거의 찼어요. 집 모양 단추로 마을에 가서 팔 수 있어요', 1.5);
    if (it.rar > 2) put(true);
}
function refresh() {
    const n = hero.bag.filter(it => gain(hero, it) > 0).length, b = $('b-bag').querySelector('b'), k = $('b-skill').querySelector('b'), l = leftOf(hero);
    b.hidden = !n; b.textContent = n;
    k.hidden = l < 1; k.textContent = l;
    for (const q of [...finds]) if (!hero.bag.includes(q.it) || gain(hero, q.it) <= 0) lose(q);
    panels.today();
}
function wear(it) { S.wear(it); V.dress(); snd.play('equip'); refresh(); put(); }

/* ───────── 창 ───────── */
const P = $('panel'), card = P.firstElementChild;
let sel = null, fixed = false, sure = null;            // sel: 고른 장비, fixed: 단추로만 닫히는 창, sure: 한 번 더 눌러야 하는 것
function open(t, html, c = '') {
    const same = tab === t && !P.hidden, top = same && t === 'bag' && !wide() ? card.getBoundingClientRect().top : null;
    const big = c === 'big' && wide();
    tab = t; stop = true; fixed = false;
    unmap();
    let_go();
    card.className = `card ${c}${big ? ' wide' : ''}`;
    if (big) card.style.setProperty('--w', min((innerWidth - 40) / 1500, (innerHeight - 30) / 824).toFixed(4));
    card.innerHTML = html;
    card.style.transform = '';
    if (top !== null) { const r = card.getBoundingClientRect(), y = min(top - r.top, innerHeight - 8 - r.bottom); if (abs(y) > .5) card.style.transform = `translateY(${y}px)`; }      // 고른 장비에 따라 창 높이가 달라져도 칸은 제자리에 (두 번 누르기가 빗나가지 않게)
    if (!same) { P.hidden = false; card.scrollTop = 0; card.focus({ preventScroll: true }); }
    for (const b of card.querySelectorAll('[data-x]')) b.onclick = close;
}
const wide = () => innerWidth >= 1000 && innerHeight >= 620, unmap = () => { $('atlas').hidden = true; stage.classList.remove('mapping'); };
function shut() { unmap(); P.hidden = true; tab = ''; stop = false; sel = sure = null; fixed = false; if (mode === 'play') put(); }
/* 층이 끝난 뒤에 연 창을 닫으면 끝 창으로 돌아감 (갈 길이 사라지지 않게) */
function close() { if (tab === 'keys') { if (from === 'skill') skills(); else { shut(); pause(); } } else if (mode === 'play' && over) { sel = null; put(); endCard(); } else shut(); }
P.addEventListener('pointerdown', e => { if (e.target === P && tab && !fixed) close(); });
addEventListener('resize', () => { card.style.transform = ''; });
const on = (q, f) => { for (const b of card.querySelectorAll(q)) b.onclick = e => f(b.dataset, b, e); };
const top_ = (t, gold, more = '') => `<div class="hd"><h2>${t}</h2>${more}${gold ? `<span class="gold">금화 <b>${num(hero.gold)}</b></span>` : ''}<button type="button" class="x" data-x aria-label="닫기"><i>Esc</i><b>×</b></button></div>`;
/* 물음 창. acts: [[글, 할 일, 모양]] */
function ask(t, text, acts, only) {
    open('ask', `<div class="end"><h2>${t}</h2><p>${text}</p><div class="go">${acts.map(([n, , c], i) => `<button type="button" class="btn ${c || ''}" data-a="${i}">${n}</button>`).join('')}</div></div>`);
    fixed = !!only;
    on('[data-a]', d => acts[d.a][1]());
}
const slot = (it, o = {}) => `<button type="button" class="slot ${it ? 'r' + it.rar : ''} ${it && it === sel ? 'on' : ''}" ${o.at || ''} aria-label="${it ? it.n : o.n || '빈 칸'}">${it ? `<img src="${icon(it.i)}" alt="">${o.up ? '<i>▲</i>' : ''}${it.up ? `<u>+${it.up}</u>` : it.lock ? '<u>잠금</u>' : ''}` : `<small>${o.n || ''}</small>`}</button>`;
const cells = (list, n, at) => Array.from({ length: n }, (_, i) => slot(list[i], { up: list[i] && gain(hero, list[i]) > 0, at: list[i] ? `data-${at}="${i}"` : 'disabled' })).join('');
const affix = ([k, v]) => `${AFF[k][0]} +${v}${AFF[k][1]}`;
const base = it => (it.min ? `<li>공격력 <b>${upped(it.min, it)}~${upped(it.max, it)}</b></li><li>${it.sp >= 1 ? '빠름' : it.sp > .8 ? '보통 빠르기' : '느림'}</li>` : '') + (it.arm ? `<li>방어도 <b>${upped(it.arm, it)}</b></li>` : '');
const lines = it => `<ul>${base(it)}${it.aff.map(a => `<li class="c1">${affix(a)}</li>`).join('')}${it.u ? `<li class="w">${UNIQ[it.u].say}</li>` : ''}</ul>`;
/* 장비 하나를 자세히. acts는 아래 단추 */
function about(it, acts, more = '') {
    if (!it) return `<div class="info"><div class="sub">장비를 누르면 여기에 자세히 보여요</div></div>`;
    const g = hero.gear[it.slot], worn = g === it, d = worn ? 0 : gain(hero, it);
    return `<div class="info"><h3 class="c${it.rar}">${it.n}${it.up ? ` +${it.up}` : ''}</h3><div class="sub">${RAR[it.rar]} ${SLOTS[it.slot]}, ${it.lv}레벨${worn ? ', 끼고 있어요' : `, 전투력 <b class="${d < 0 ? 'dn' : ''}">${d > 0 ? '+' : ''}${d}</b>`}</div>${more || lines(it)}${!worn && g ? `<div class="sub">지금 낀 것: <span class="c${g.rar}">${g.n}${g.up ? ` +${g.up}` : ''}</span></div>` : ''}<div class="go">${acts}</div></div>`;
}
const button = (at, t, c = '', off) => `<button type="button" class="btn ${c}" data-${at} ${off ? 'disabled' : ''}>${t}</button>`;
/* 약한 일반·마법 장비 */
const junk = () => hero.bag.filter(q => q.rar < 2 && !q.lock && gain(hero, q) <= 0);
const sell = list => { let n = 0; for (const it of list) n += S.sell(it); snd.play('gold'); sel = sure = null; refresh(); put(); return n; };

/* 장비를 잇달아 두 번 눌렀으면 그 장비. 누를 때마다 창을 새로 그려서 dblclick이 오지 않으므로 직접 봄. 첫 번째에 창이 조금 밀려도 같은 자리를 눌렀으면 같은 장비 */
let tapped = null;
function twice(it, e, go) {
    const o = tapped, t = performance.now();
    tapped = null;
    if (o && t - o.t < 500 && (o.it === it || hypot(e.clientX - o.x, e.clientY - o.y) < 12)) return o.it;
    tapped = { it, t, x: e.clientX, y: e.clientY, go };
    return null;
}
/* 첫 번째에 창이 밀려 두 번째가 다른 단추(팔기 같은 것)에 닿아도 그 단추가 아니라 같은 장비를 누른 것으로 침 */
card.addEventListener('click', e => {
    const o = tapped;
    if (!o || !o.go || performance.now() - o.t > 500 || hypot(e.clientX - o.x, e.clientY - o.y) >= 12 || e.target.closest('[data-i]')) return;
    e.stopPropagation(); tapped = null; o.go(o.it);
}, true);
/* 단축키 창 (컴퓨터에서만). back: 닫으면 돌아갈 창, catching: 단추를 누르기를 기다리는 칸 (-1이면 없음) */
const MOUSE = '<svg viewBox="0 0 12 16" aria-hidden="true"><path d="M6 1v6h5V6a5 5 0 0 0-5-5z" fill="currentColor"></path><rect x="1" y="1" width="10" height="14" rx="5" fill="none" stroke="currentColor" stroke-width="1.4"></rect></svg>';
let catching = -1, from = '';
function binds(back = '') {
    from = back; catching = -1;
    open('keys', `${top_('단축키')}<p class="note">칸을 누른 뒤, 쓰고 싶은 단추를 누르세요</p><div class="two"><div class="binds">${DEEDS.map((n, i) => `<div><img src="${i < 3 ? sign(ACTIVE[i]) : i === 3 ? art('k_roll.webp') : icon(['potion', 'smallbell', 'armor'][i - 4])}" alt=""><span>${n}</span><button type="button" data-b="${i}"></button></div>`).join('')}</div>
<div><p class="rb">${MOUSE} 마우스 오른쪽 단추</p><div class="picks">${[...DEEDS.slice(0, RIGHTS), '쓰지 않음'].map((n, i) => `<button type="button" data-r="${i < RIGHTS ? i : -1}">${n}</button>`).join('')}</div><p class="tell" aria-live="polite"></p><div class="go">${button('w', '처음대로 되돌리기', 'dim')}</div></div></div>`);
    on('[data-b]', d => listen(+d.b));
    on('[data-r]', d => setRight(+d.r));
    on('[data-w]', () => { opt.keys = [...KEYS]; opt.right = 1; bound('처음 단축키로 되돌렸어요'); });
    drawBinds('');
}
function drawBinds(t) {
    fixed = catching >= 0;      // 고르는 중에는 창 밖을 눌러도 닫히지 않게
    for (const b of card.querySelectorAll('[data-b]')) { const i = +b.dataset.b, me = i === catching; b.classList.toggle('on', me); b.textContent = me ? '누르세요' : keyName(opt.keys[i]); b.setAttribute('aria-label', `${DEEDS[i]} 단축키, ${b.textContent}`); }
    for (const b of card.querySelectorAll('[data-r]')) b.setAttribute('aria-pressed', +b.dataset.r === opt.right);
    card.querySelector('.tell').textContent = t;
}
const listen = i => { catching = i; drawBinds(`${DEEDS[i]}에 쓸 단추를 누르세요. Esc를 누르면 그만둬요`); };
const bound = t => { catching = -1; keep(); tags(); snd.play('tick'); drawBinds(t); };
const setRight = i => { opt.right = i; bound(i < 0 ? '우클릭에는 아무것도 나가지 않아요' : i === 5 ? '우클릭하면 종을 울려요' : i === 4 ? '우클릭하면 물약을 마셔요' : i === 3 ? '우클릭하면 굴러요' : `우클릭하면 ${iga(DEEDS[i])} 나가요`); };
/* 고르는 중에 누른 단추. 다른 칸에서 쓰던 것이면 서로 바꿈 */
function caught(c) {
    const i = catching, n = keyName(c), j = opt.keys.indexOf(c);
    if (c === 'Escape') { catching = -1; return drawBinds(''); }
    if (TAKEN[c]) return drawBinds(`${n || (c.startsWith('Arrow') ? '화살표' : c.replace(/(Left|Right)$/, ''))} 단추는 ${TAKEN[c]}에 쓰고 있어요. 다른 단추를 눌러 주세요`);
    if (!n) return drawBinds('이 단추는 쓸 수 없어요. 글자나 숫자 단추를 눌러 주세요');
    if (j >= 0) opt.keys[j] = opt.keys[i];
    opt.keys[i] = c;
    bound(j >= 0 && j !== i ? `${DEEDS[i]}에 ${n}, ${DEEDS[j]}에 ${keyName(opt.keys[j])}. 서로 바꿨어요` : `${DEEDS[i]}에 ${n} 단추를 정했어요`);
}
/* 게임 화면의 기술 단추에 지금 단축키를 적음 */
function tags() { ['b-0', 'b-1', 'b-2', 'b-roll', 'b-pot', 'b-bell'].map($).forEach((b, i) => { b.querySelector('em').innerHTML = keyName(opt.keys[i]) + (opt.right === i ? MOUSE : ''); }); }

/* 대장장이: 벼리기와 능력 다시 새기기 */
function smith() {
    const h = hero, g = h.gear, all = [...Object.values(g), ...h.bag];
    if (!sel || !all.includes(sel)) sel = g.weapon || all[0] || null;
    const it = sel, cost = it ? forgeCost(it) : 0, cut = it ? carveCost(it) : 0, full = it && (it.up || 0) >= MAX_UP, plain = it && !it.min && !it.arm;
    const more = it && `<ul>${base(it)}${it.u ? `<li class="w">${UNIQ[it.u].say}</li>` : ''}</ul>${it.aff.length ? `<div class="sub">능력을 누르면 다른 능력으로 다시 새겨요. 무엇이 나올지는 몰라요</div><div class="carve">${it.aff.map((a, i) => `<button type="button" data-c="${i}" ${h.gold < cut ? 'disabled' : ''}><span>${affix(a)}</span><span>금화 ${num(cut)}</span></button>`).join('')}</div>` : ''}`;
    open('smith', `${top_('대장장이 도윤', 1)}<div class="two"><div><div class="gear">${Object.keys(SLOTS).map(k => slot(g[k], { n: SLOTS[k], at: g[k] ? `data-g="${k}"` : 'disabled' })).join('')}</div><div class="bag">${cells(h.bag, BAG, 'i')}</div></div>${about(it, it ? button('f', full ? '끝까지 벼렸어요' : plain ? '장신구는 벼릴 수 없어요' : `벼리기 ${it.up || 0}/${MAX_UP}<small>8% 더 세져요, 금화 ${num(cost)}</small>`, '', full || plain || h.gold < cost) : '', more)}</div>`);
    on('[data-g]', d => { sel = g[d.g]; smith(); });
    on('[data-i]', d => { sel = h.bag[d.i]; smith(); });
    on('[data-f]', () => { h.gold -= cost; it.up = (it.up || 0) + 1; S.stat(); snd.play('clang', 1.6); snd.play('crit', .5, 1.3); refresh(); put(true); smith(); });
    on('[data-c]', d => { h.gold -= cut; carve(random, it, +d.c); S.stat(); snd.play('clang', 1.4, 1.2); snd.play('level', .3, 1.4); refresh(); put(true); smith(); });
}

/* 상인: 사기와 팔기 */
let shopTab = 'buy';
function trader() {
    const h = hero, buy = shopTab === 'buy', list = buy ? h.shop : h.bag, lk = luckCost(h.lv), fl = FLASK[h.flask], J = junk(), room = h.bag.length < BAG;
    if (sel && !list.includes(sel) && !(buy && h.bag.includes(sel))) sel = null;
    if (!sel) sel = list[0] || null;
    const it = sel, mine = it && h.bag.includes(it), cost = it ? costOf(it) : 0;
    open('trader', `${top_('상인 미루', 1)}<div class="tabs"><button type="button" data-t="buy" aria-pressed="${buy}">사기</button><button type="button" data-t="sell" aria-pressed="${!buy}">팔기</button></div><div class="two"><div>${buy
        ? `<div class="goods">${h.shop.map((q, i) => `<div class="${h.gold < costOf(q) ? 'poor' : ''}">${slot(q, { up: gain(h, q) > 0, at: `data-i="${i}"` })}<span>${num(costOf(q))}</span></div>`).join('') || '<p class="note" style="grid-column:1/-1">다 팔렸어요. 한 층을 마치고 오면 새 물건이 있어요</p>'}</div>
<div class="extra"><div class="row"><img src="${icon('ring2')}" alt=""><p>수수께끼 장비<span>무엇이 나올지 몰라요. 드물게 전설도 나와요</span></p>${button('luck', num(lk), '', h.gold < lk || !room)}</div><div class="row"><img src="${icon('potion')}" alt=""><p>물약 주머니 ${3 + h.flask}개<span>${fl ? '층마다 물약을 하나 더 가지고 들어가요' : '더 늘릴 수 없어요'}</span></p>${fl ? button('flask', num(fl), '', h.gold < fl) : ''}</div></div>`
        : `<div class="bag">${cells(h.bag, BAG, 'i')}</div>${J.length > 1 ? `<div class="go gap">${button('j', `약한 일반·마법 장비 ${J.length}개 팔기 +${num(J.reduce((a, q) => a + priceOf(q), 0))}`, 'dim')}</div>` : ''}`}</div>
${about(it, !it ? '' : mine ? button('w', '끼기', '', false) + button('s', sure === it ? '정말 팔기' : `팔기 +${num(priceOf(it))}`, sure === it ? 'hot' : 'dim', it.lock) : button('b', room ? `사기<small>금화 ${num(cost)}</small>` : '가방이 꽉 찼어요', '', h.gold < cost || !room))}</div>`);
    on('[data-t]', d => { shopTab = d.t; sel = sure = null; snd.play('tick'); trader(); });
    on('[data-i]', d => { sel = list[d.i]; sure = null; trader(); });
    on('[data-b]', () => { h.gold -= cost; h.shop.splice(h.shop.indexOf(it), 1); h.bag.push(it); snd.play('gold'); refresh(); put(true); trader(); });
    on('[data-s]', () => { if (it.rar > 1 && sure !== it) { sure = it; trader(); return; } sell([it]); trader(); });
    on('[data-w]', () => { wear(it); sel = it; if (!buy) sel = null; trader(); });
    on('[data-j]', () => { sell(J); trader(); });
    on('[data-luck]', () => { h.gold -= lk; const q = makeLuck(random, level()); h.bag.push(q); sel = q; snd.play(q.rar > 2 ? 'legend' : 'drop'); refresh(); put(true); trader(); });
    on('[data-flask]', () => { h.gold -= fl; h.flask++; S.p.pot = S.most; snd.play('potion'); put(true); trader(); });
}

/* 창고: 누르면 고르고, 고른 것을 한 번 더 누르면 바로 옮김 */
function trunk() {
    const h = hero;
    if (sel && !h.stash.includes(sel) && !h.bag.includes(sel)) sel = null;
    const it = sel, inside = it && h.stash.includes(it), full = inside ? h.bag.length >= BAG : h.stash.length >= STASH;
    open('trunk', `${top_('창고')}<div class="two"><div><div class="cap" style="margin-top:0"><span>창고</span><span>${h.stash.length}/${STASH}</span></div><div class="bag nine">${cells(h.stash, STASH, 'o')}</div><div class="cap"><span>가방</span><span>${h.bag.length}/${BAG}</span></div><div class="bag nine">${cells(h.bag, BAG, 'i')}</div></div>${about(it, it ? button('m', full ? inside ? '가방이 꽉 찼어요' : '창고가 꽉 찼어요' : inside ? '가방으로 꺼내기' : '창고에 맡기기', '', full) + (inside ? '' : button('w', '끼기', 'dim')) : '')}</div>`);
    const move = q => { const a = h.stash.includes(q) ? h.stash : h.bag, b = a === h.bag ? h.stash : h.bag; if (b.length >= (b === h.bag ? BAG : STASH)) return; a.splice(a.indexOf(q), 1); b.push(q); snd.play('equip', .7); refresh(); put(); };
    const tap = list => (d => { const q = list[d.o ?? d.i]; if (q === sel) { move(q); sel = null; } else sel = q; trunk(); });
    on('[data-o]', tap(h.stash));
    on('[data-i]', tap(h.bag));
    on('[data-m]', () => { move(it); sel = null; trunk(); });
    on('[data-w]', () => { wear(it); sel = null; trunk(); });
}

/* 여정에서 고른 층으로 내려감. t: 시련 단계, anew: 하던 층이 있어도 새로 */
function descend(n, t, anew) {
    const r = run, same = !!r && !r.a && r.d === n && (r.tr || 0) === t, name = titled(n, t), o = { depth: n, trial: t }, go = o => { shut(); dive(o); snd.play('gate', .8); };
    const c = live.up && live.crews.find(c => !c.a && c.d === n && (c.tr || 0) === t && c.who.length < 4 && !c.who.includes(live.me)), w = c && live.who(c.who[0]);
    if (w) ask(name, `${safe(w.name)}님이 이 층에 있어요.`, [['함께 하기', () => { shut(); meet(c.id); }], [same && !anew ? '하던 층 이어 하기' : '따로 들어가기', () => go(same && !anew ? { run: r } : o), 'dim']]);
    else if (same && !anew) go({ run: r });
    else if (r) ask(`${same ? '이 층을 새로 할까요?' : `${name}, 새로 내려갈까요?`}`, `하던 ${eun(spot(r))} 사라져요.`, [['새로 들어가기', () => go(o)], ['그만두기', () => journey(), 'dim']]);
    else go(o);
}

/* 끝없는 나락: 이번 주 가족 순위와, 어디서부터 내려갈지 */
let ranks = null;
let together = false;                                 // 나락 창에서 '함께'를 고름
function pit() {
    if (!live.up) together = false;
    const h = hero, w = h.week && h.week[0] === monday() ? h.week[1] : 0, top = max(0, floor((h.deep - 1) / 5)) * 5 + 1, from = [...new Set([1, max(1, top - 5), top])], co = together, r = !co && run && run.a ? run : null, down = co ? live.crews.filter(c => c.a && !c.shut && c.who.length < 4) : [], R = ranks && ranks.week === monday() ? ranks : null;
    const rows = co ? R && R.pals && R.pals.length ? `<div class="rk">${R.pals.slice(0, 6).map((q, i) => `<div class="${q.me ? 'me' : ''}"><i>${i + 1}</i><span>${safe(q.names.join(', '))}</span><em>깊이 ${q.depth}</em></div>`).join('')}</div>` : '<p class="note">이번 주에는 아직 함께 내려간 사람이 없어요</p>' : R ? R.rows.length ? `<div class="rk">${R.rows.slice(0, 6).map((q, i) => `<div class="${q.me ? 'me' : ''}"><i>${i + 1}</i><span>${safe(q.name)}<small>레벨 ${q.level}</small></span><em>깊이 ${q.depth}</em></div>`).join('')}</div>` : '<p class="note">이번 주에는 아직 아무도 내려가지 않았어요</p>' : `<p class="note">${w ? `이번 주 내 기록은 깊이 ${w}예요` : '이번 주에는 아직 내려가지 않았어요'}</p>`;
    open('pit', `${top_('끝없는 나락')}<div class="hole" style="background-image:url(${art('r_abyss.webp')})"><span>${h.deep ? `내 가장 깊은 곳 <b>깊이 ${h.deep}</b>` : '쓰러질 때까지 계속 내려가요. 다섯 층마다 대장이 기다려요'}</span></div>
${live.up ? `<div class="tabs"><button type="button" data-t="" aria-pressed="${!co}">혼자</button><button type="button" data-t="1" aria-pressed="${co}">함께</button></div>` : ''}${R ? `<div class="cap"><span>이번 주 가족 순위${co ? ', 함께' : ''}</span><span>월요일마다 새로</span></div>` : ''}${rows}${!co && R && R.last ? `<p class="note">지난주 1등은 ${safe(R.last.name)}, 깊이 ${R.last.depth}</p>` : ''}
<div class="go gap">${r ? button('r', `${spot(r)}<small>이어 하기</small>`) : ''}${down.map(c => { const w = live.who(c.who[0]); return w ? button(`j="${c.id}"`, `${safe(w.name)}님과 함께 하기<small>깊이 ${c.a.n}</small>`) : ''; }).join('')}${from.map(n => button(`f="${n}"`, `깊이 ${n}부터${n > 1 ? `<small>축복 ${(n - 1) / 5}개</small>` : ''}`, r || down.length || n < top ? 'dim' : '')).join('')}</div><p class="note gap">${co ? '마을에 있는 가족에게 함께 가자고 물어봐요. 중간에 그만두면 이어서 할 수 없어요' : '쓰러져도 레벨과 주운 장비는 그대로예요. 축복은 이번 한 번만 이어져요'}</p>`);
    on('[data-t]', d => { together = !!d.t; snd.play('tick'); pit(); });
    on('[data-j]', d => { shut(); meet(d.j); });
    on('[data-r]', () => { shut(); dive({ run: r }); snd.play('gate', .8); });
    on('[data-f]', d => { const go = () => { shut(); plunge(+d.f, co); }; if (run && !co) ask(`깊이 ${d.f}부터 내려갈까요?`, `하던 ${eun(spot(run))} 사라져요.`, [['새로 내려가기', go], ['그만두기', () => pit(), 'dim']]); else go(); });
    if (!window.GUEST && performance.now() - rankAt > 4000) { rankAt = performance.now(); (dirty() ? push() : Promise.resolve()).then(() => call()).then(s => { online = true; ranks = s.pit || null; if (tab === 'pit') pit(); }).catch(lost); }
}
let rankAt = -9e9;
/* 축복 고르기: 나락의 대장을 쓰러뜨릴 때마다 하나 */
function blessing() {
    const a = S.ab, s = S, L = S.offer ||= offer(random, a.b);
    if (!L.length) { a.o = 0; return; }
    open('bless', `<div class="hd"><h2>축복 하나를 고르세요</h2>${a.o > 1 ? `<span class="gold">남은 축복 <b>${a.o}</b></span>` : ''}</div><div class="pick">${L.map(k => `<button type="button" data-k="${k}"><img src="${art(`b_${k}.webp`)}" alt=""><p><b>${BLESS[k].n}</b><span>${BLESS[k].say}${a.b[k] ? `. 지금 ${a.b[k]}겹` : ''}</span></p></button>`).join('')}</div>`);
    fixed = true;
    on('[data-k]', d => {
        if (S !== s || !s.offer) return;
        a.b[d.k] = (a.b[d.k] || 0) + 1; a.o--; s.offer = null;
        s.stat();
        if (d.k === 'flask') s.p.pot = min(s.most, s.p.pot + 1);
        snd.play('bless');
        if (a.o > 0) { put(); blessing(); } else { shut(); put(true); }
    });
}

function pause() {
    if (mode !== 'play' || tab || over || moving || !S) return;
    open('pause', `${top_('잠깐 멈춤')}<div class="opts"><label>효과음<input type="checkbox" data-o="snd" ${opt.snd ? 'checked' : ''}></label><label>음악<input type="checkbox" data-o="mus" ${opt.mus ? 'checked' : ''}></label><label>가벼운 그림 (느릴 때)<input type="checkbox" data-o="q" ${opt.q ? 'checked' : ''}></label>${window.GUEST ? '' : `<label>가족과 함께 하기<input type="checkbox" data-o="co" ${opt.co ? 'checked' : ''}></label>`}<div class="opt">떨어진 장비의 이름<span>${['희귀부터', '모두', '전설만'].map((n, i) => `<button type="button" data-l="${i}" aria-pressed="${i === opt.loot}">${n}</button>`).join('')}</span></div></div>${TOUCH ? '' : `<p class="keys"><b>왼쪽 단추</b> 바닥은 걷기, 괴물은 베기. ${opt.right < 0 ? '' : `<b>오른쪽 단추</b> ${DEEDS[opt.right]}. `}<b>W A S D</b> 걷기, 걸으면서 왼쪽 단추로 커서 쪽을 베기. <b>Shift</b>를 누른 채 왼쪽 단추는 제자리에서 베기. <b>${opt.keys.slice(0, 3).map(keyName).join(' ')}</b> 기술, <b>${keyName(opt.keys[3])}</b> 구르기, <b>${keyName(opt.keys[4])}</b> 물약, <b>${keyName(opt.keys[5])}</b> 종 울리기, <b>E</b> 줍기·말 걸기 (길게 누르면 모두 줍기), <b>${keyName(opt.keys[6])}</b> 새 장비 바로 끼기, <b>I</b> 가방, <b>K</b> 기술, <b>Tab</b> 지도, <b>T</b> 마을로, <b>Enter</b> 동료에게 말하기</p><div class="go">${button('bind', '단축키 바꾸기', 'dim')}</div>`}${S.crew && !S.town ? '<p class="note gap">함께 하는 동안에는 창을 열어도 싸움이 멈추지 않아요</p>' : ''}${online ? '' : '<p class="note gap">지금은 이 기기에만 저장하고 있어요. 연결되면 계정에도 올려요.</p>'}<div class="go gap">${button('x', '이어 하기')}</div><div class="go gap">${S.town ? '' : button('t', '마을로', 'dim') + (S.ab || S.crew || S.visit ? '' : button('n', '이 층 새로', 'dim'))}${button('q', '처음 화면으로', 'dim')}</div>`);
    for (const b of card.querySelectorAll('[data-o]')) b.onchange = () => { const k = b.dataset.o; if (k === 'q') light(b.checked ? 1 : 0); else if (k === 'co') { opt.co = b.checked; if (opt.co) live.open(); else { live.close(true); live.me = 0; band(); gateway(); mates.panel(); } } else { opt[k] = b.checked; snd.set(); } keep(); muted(); };
    on('[data-bind]', () => binds());
    on('[data-l]', d => { opt.loot = +d.l; keep(); for (const b of card.querySelectorAll('[data-l]')) b.setAttribute('aria-pressed', +b.dataset.l === opt.loot); });
    on('[data-t]', () => { shut(); goTown(); });
    on('[data-n]', () => { const d = S.depth, t = S.trial; ask('이 층을 새로 할까요?', '층의 모양과 괴물이 새로 바뀌어요. 레벨과 장비는 그대로예요.', [['새로 하기', () => { shut(); dive({ depth: d, trial: t }); }], ['그만두기', shut, 'dim']]); });
    on('[data-q]', () => { shut(); home(); });
}
function endCard() {
    if (S.ab) return fallen();
    const win = S.over === 'win', t = S.t, d = S.depth, tr = S.trial, more = win && d < LAST, best = [...S.found].sort((a, b) => b.rar - a.rar).slice(0, 8);
    const beat = win && S.K.end === 'boss', next = win && !more ? tr ? tr < MAX_TRIAL ? `시련 ${tr}의 끝까지 왔어요. 시련 ${tr + 1}이 기다려요` : '마지막 시련까지 모두 지나왔어요' : '검은 종이 깨지고 마을에 새벽이 밝았어요. 여정에 시련 단계가, 종이 있던 자리에는 끝없는 나락이 열렸어요' : beat && tr ? '종소리가 더 깊은 곳에서 들려와요' : beat ? `${iga(REGIONS[S.deep + 1].n)} 열렸어요. 마을의 여정에서 언제든 다시 갈 수 있어요` : win ? '종소리가 더 깊은 곳에서 들려와요' : '레벨과 장비는 그대로예요. 층은 새로 바뀌어요';
    open('end', `<div class="end">${win && !more ? `<img class="dawn" src="${art('dawn.webp')}" alt="부서진 종 사이로 해가 떠오르는 성당">` : ''}<h2>${win ? beat ? `${eul(REGIONS[S.deep].boss)} 쓰러뜨렸어요` : `${eul(titled(d, tr))} 지나왔어요` : '쓰러졌어요'}</h2><p>${next}</p><div class="tally"><div><b>${floor(t / 60)}:${String(floor(t % 60)).padStart(2, '0')}</b>걸린 시간</div><div><b>${S.kills}</b>쓰러뜨린 괴물</div><div><b>${num(S.s.power)}</b>전투력</div></div>${best.length ? `<div class="finds">${best.map(it => `<div class="slot r${it.rar}"><img src="${icon(it.i)}" alt="${it.n}"></div>`).join('')}</div>` : ''}<div class="go">${more ? button('n', `${place(d + 1)}으로`) : win ? '' : button('n', '이 층 다시')}${button('m', win ? '마을로' : '마을에서 일어나기', win && !more ? '' : 'dim')}</div><div class="go gap">${button('b', '가방 보기', 'dim')}${leftOf(hero) > 0 ? button('k', `기술 찍기 (${leftOf(hero)})`, 'dim') : ''}</div></div>`);
    fixed = true;
    const to = win ? d + 1 : d, from = S.from, pals = S.pals || [];
    on('[data-n]', () => {
        const c = live.up && live.crews.find(c => !c.a && c.d === to && (c.tr || 0) === tr && c.who.length < 4 && c.who.some(i => pals.includes(i)));      // 함께 있던 사람이 먼저 내려갔으면 그리로
        if (c) { meet(c.id); return; }
        if (to > openTo(hero, tr)) { toast('아직 열리지 않은 층이에요. 동료가 먼저 내려가면 따라갈 수 있어요', 5000); return; }
        wipe();
        dive({ depth: to, trial: tr }, from);
    });
    on('[data-m]', () => quit(() => town()));
    on('[data-b]', () => bag());
    on('[data-k]', () => skills());
}
const wipe = () => { unmap(); P.hidden = true; tab = ''; stop = false; sel = null; }, quit = (f, r) => { over = false; wipe(); fade(f, r); };
/* 나락에서 쓰러짐 */
function fallen() {
    const a = S.ab, t = a.t + S.t, best = [...S.found].sort((x, y) => y.rar - x.rar).slice(0, 8);
    open('end', `<div class="end"><h2>나락 깊이 ${a.n}에서 쓰러졌어요</h2><p>${!a.co && a.n >= hero.deep && a.n > 1 ? '지금까지 가장 깊이 내려왔어요. ' : ''}레벨과 주운 장비는 그대로예요</p><div class="tally"><div><b>${floor(t / 60)}:${String(floor(t % 60)).padStart(2, '0')}</b>걸린 시간</div><div><b>${a.k + S.kills}</b>쓰러뜨린 괴물</div><div><b>${hero.deep}</b>내 가장 깊은 곳</div></div>${best.length ? `<div class="finds">${best.map(it => `<div class="slot r${it.rar}"><img src="${icon(it.i)}" alt="${it.n}"></div>`).join('')}</div>` : ''}<div class="go">${button('p', '다시 내려가기')}${button('m', '마을에서 일어나기', 'dim')}</div><div class="go gap">${button('b', '가방 보기', 'dim')}${leftOf(hero) > 0 ? button('k', `기술 찍기 (${leftOf(hero)})`, 'dim') : ''}</div></div>`);
    fixed = true;
    on('[data-p]', () => quit(() => { const from = S.from; town(); S.from = from; pit(); }));
    on('[data-m]', () => quit(() => town()));
    on('[data-b]', () => bag());
    on('[data-k]', () => skills());
}

/* ───────── 화면이 가려질 때와 돌아올 때 ───────── */
let lock = null;
function awake(yes) {                                                                   // 하는 동안 화면이 꺼지지 않게
    if (!navigator.wakeLock || yes === !!lock) return;
    if (yes) lock = navigator.wakeLock.request('screen').catch(() => null); else { lock.then(l => l && l.release()).catch(() => { /* 이미 풀림 */ }); lock = null; }
}
function leave() { if (away) return; away = true; put(true); if (live.up) live.tell({ away: true }); if (mode === 'play' && !tab && S && !S.town && !S.crew) pause(); let_go(); snd.hush(true); if (lock) awake(false); }
function wakeUp() {
    if (document.hidden) return;
    if (away) { away = false; last = 0; if (live.up) live.tell({ away: false }); snd.hush(false); awake(mode === 'play'); }
    if (performance.now() - seenAt > 30000 && !clash && !lent) connect().then(() => { if (mode === 'title') home(); });      // 다른 기기에서 한 것을 맞춤
}
document.addEventListener('visibilitychange', () => { if (document.hidden) leave(); else wakeUp(); });
addEventListener('pagehide', e => { leave(); if (!e.persisted) live.close(true); });
for (const n of ['focus', 'pageshow', 'online']) addEventListener(n, wakeUp);
addEventListener('pointerdown', () => { if (away) wakeUp(); }, true);
// 휴대폰이 오래 쉬거나 그래픽이 끊기면 그림이 하얗게 멈춤: 저장해 두고 다시 엶
cv.addEventListener('webglcontextlost', () => {
    stage.classList.add('lost');
    if (mode === 'play' && !clash && !lent) put(true);
    const again = () => location.reload();
    if (document.hidden) document.addEventListener('visibilitychange', again, { once: true }); else ask('그림이 멈췄어요', '하던 곳은 저장해 두었어요. 다시 열면 이어서 할 수 있어요.', [['다시 열기', again]], true);
});
if (window.LedgerApp) root.classList.add('in-app');
window.appTabHidden = leave;
window.appGesture = () => '';
window.ledgerBack = () => { if (tab) { if (!fixed) close(); return true; } if (mode === 'play') { pause(); return true; } return false; };
const topBar = $('site-top'), fitTop = () => stage.style.setProperty('--bar', `${topBar.offsetHeight}px`);      // 브라우저에서는 위쪽 바 아래부터
new ResizeObserver(fitTop).observe(topBar);
new ResizeObserver(() => stage.style.setProperty('--tb', `${$('top').offsetHeight}px`)).observe($('top'));                 // 알림은 왼쪽 위 칸 아래에
fitTop();

/* ───────── 시작 ───────── */
async function load() {
    $('err').hidden = true;
    const asked = connect();
    try {
        const A = await loadArt((a, b) => { $('load').firstElementChild.style.width = 100 * a / b + '%'; });
        V = new View(cv, A);
        V.say = (k, d) => snd.play(k, max(.05, 1 - d / 14));
        light(opt.q);
    } catch (e) { console.error(e); $('err').hidden = false; return; }
    await Promise.race([asked, pause_(4)]);
    ready = true;
    $('load').hidden = true;
    $('start').hidden = false;
    stage.classList.add('ready');
    home();
    requestAnimationFrame(loop);
}
$('retry').onclick = load;
hud.init({ get S() { return S; }, get V() { return V; }, get hero() { return hero; }, get run() { return run; }, get tour() { return tour; }, get atk() { return atk; }, opt, mouse, live, mateDoor, spot, found: () => hint('grab', TOUCH ? '장비와 물약은 가까이 가서 줍기 단추를 눌러요. 길게 누르면 모두 주워요' : '장비와 물약은 가까이 가서 E를 눌러요. 길게 누르면 모두 주워요', .1) });
panels.init({
    get S() { return S; }, get V() { return V; }, get hero() { return hero; }, get run() { return run; }, get tab() { return tab; }, get arc() { return arc; }, get wide() { return wide(); }, get sel() { return sel; }, set sel(v) { sel = v; }, get sure() { return sure; }, set sure(v) { sure = v; },
    opt, TOUCH, snd, live, open, shut, on, ask, top_, slot, button, junk, sell, wear, twice, refresh, put, keep, toast, keysOf, binds, listen, spot, level, travel, descend, pit, flush: events, openMap() { tab = 'map'; stop = true; fixed = false; P.hidden = true; stage.classList.add('mapping'); let_go(); },
});
fit();
tags();
load();

// 시험(tests/)에서 씀
window.blackbell = {
    hud, panels, way, travel, descend, act, puton, finds, QUESTS, get tour() { return tour; }, get arc() { return arc; },
    live, mates, meet, dive, band, deeper, snd, step, begin, home, town, enter, goTown, bag, skills, binds, smith, trader, trunk, journey, pit, plunge, pause, put, push, connect, statsOf,
    get S() { return S; }, get V() { return V; }, get hero() { return hero; }, get run() { return run; }, get mode() { return mode; }, get tab() { return tab; }, get doc() { return doc; }, get ready() { return ready; }, get stop() { return stop; }, get opt() { return opt; }, get ms() { return ms; }, get online() { return online; }, SK,
};
