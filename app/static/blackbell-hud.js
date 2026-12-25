// 게임 '검은 종'의 화면 위: 구슬과 기술 칸, 종, 할 일과 남은 것, 겨눈 적의 이름표, 걸려 있는 효과, 떨어진 물건의 이름과 점, 한 적에 하나로 더한 피해 수, 길 안내 화살표, 작은 지도와 큰 지도
// 단추를 누르는 일과 창은 blackbell.js, 창의 속은 blackbell-panels.js, 함께하는 사람 칸은 blackbell-mates.js
// 두 모양이 있음: arc(엄지로 누르는 휴대폰·좁은 화면)와 row(PC의 아래 줄). 어느 것인지는 blackbell.js의 fit()이 정함
import { CELL, SKILLS, ACTIVE, TWIST, BLESS, BAG, STASH, MAX_UP, forgeCost, xpNeed, gain } from './blackbell-rules.js';
import { FOES } from './blackbell-sim.js';
import { closed } from './blackbell-map.js';
import { art, RC } from './blackbell-view.js';
import { owed } from './blackbell-daily.js';
import { mates, tint } from './blackbell-mates.js';

const $ = id => document.getElementById(id), { min, max, abs, hypot, round, floor, ceil, sin, cos, atan2, PI } = Math;
const tail = w => (w.charCodeAt(w.length - 1) - 0xAC00) % 28, eul = w => w + (tail(w) ? '을' : '를');
const icon = n => art(`i_${n}.webp`), COUNT = ['', '한', '두', '세', '네', '다섯', '여섯', '일곱', '여덟', '아홉', '열'];
/* 문을 여는 것마다: 할 일, 남은 것의 이름, 큰 지도에 적는 말 */
const WAY = {
    key: ['', '', '열쇠가 있어야 열려요'], seal: ['봉인석을 모두 부수기', '봉인석', '봉인석을 부수면 열려요'], valve: ['수문을 모두 열기', '수문', '물을 빼면 열려요'], bowl: ['꺼진 화로를 모두 켜기', '화로', '화로를 켜면 녹아요'],
    sbell: ['작은 종을 모두 울리기', '작은 종', '작은 종을 울리면 열려요'], chain: ['큰 종을 매단 사슬 끊기', '사슬', '사슬을 끊으면 열려요'], hunt: ['괴물 쓰러뜨리기', '', '괴물을 쓰러뜨리면 열려요'],
};
/* 정예의 특징과, 괴물마다 약한 곳 */
const TRAIT = { fast: '몸이 재빨라요', fire: '지나간 자리가 타요', tough: '몸이 단단해요', volt: '때리면 번개를 흩뿌려요', wet: '물웅덩이를 흘려요', cold: '맞으면 찬 기운이 쌓여요' }, DUTY = { key: '열쇠를 지님', guard: '상자를 지킴', stairs: '계단을 지킴' };
const SWEEP = '크게 휘두르기: 뒤가 비어요', AWAY = '멀리서 싸워요: 바짝 붙으세요';
const WEAK = { skel: SWEEP, ghoul: SWEEP, drown: SWEEP, fknight: SWEEP, bloat: '느려요: 뒤로 돌아가세요', crab: '앞껍데기: 옆이나 뒤에서', wolf: '떼로 덤벼요: 벽을 등지세요', imp: '뛰어 덮치기: 옆으로 피하기', golem: '돌아서는 게 느려요: 뒤에서', cult: AWAY, arch: AWAY, hag: AWAY, farch: AWAY, ringer: AWAY, boss: SWEEP, mother: '물결은 구르기로 넘기', lord: '얼음 가시는 옆으로 피하기', master: '종 물결은 구르기로 넘기' };
const DOOR = { key: '잠긴 문', seal: '봉인된 문', valve: '물에 잠긴 문', bowl: '얼어붙은 문', sbell: '잠긴 문', chain: '닫힌 문', hunt: '닫힌 문' };
/* 지도의 빛깔: 방, 복도, 끝 방, 테두리 */
const LOOK = [['#6b5a40', '#4b3f2d', '#6d3226', '#d9b56a'], ['#5a6549', '#3f4636', '#2f4c42', '#bcc596'], ['#5b6878', '#3e4856', '#34405c', '#c3d4ea'], ['#665750', '#463b36', '#6b3729', '#d9b093']];
const says = q => (q.k === 4 || q.k === 5 ? '+' : '') + Math.round(q.n).toLocaleString('ko-KR');
const PC = [['#ffb06a', 15, 14], ['#fff6e2', 25, 19], ['#ffd23f', 36, 27], ['#ff6a50', 25, 20], ['#ffd66b', 19, 15], ['#8fe07a', 25, 20], ['#b5b0a6', 17, 14]];      // 피해 수: 빛깔, PC의 크기, 휴대폰의 크기

let X = null, c = null, hd = 1, pop = [], flash = 0, big = null, k1 = 1, arc = true, seenAt = '', goalT = '', foeT = '', buffT = '', handyT = '', tagT = 0, tags = {}, mark = null, safeOn = false, E = null, hov = null, slow = 0, wall = null;      // wall: 마을의 이름표가 '오늘의 의뢰'에 가리지 않게
const at = {}, seenTxt = new Map(), ups = new WeakMap();
const txt = (e, v) => { v = String(v); if (seenTxt.get(e) !== v) { seenTxt.set(e, v); e.textContent = v; } };
const cool = (b, k) => { const v = k > 0 ? `conic-gradient(transparent ${round(360 - k * 360)}deg,rgba(0,0,0,.72) 0)` : 'none', i = b.querySelector('i'); if (i.dataset.v !== v) { i.dataset.v = v; i.style.background = v; } };
/* 떨어진 물건의 이름과 색 */
export const called = l => l.key ? '뿔 달린 열쇠' : l.pot ? '물약' : l.it.n, shade = l => l.pot ? '#e08a72' : RC[l.key ? 3 : l.it.rar];
/* 이 장비를 끼면 느는 전투력. 전투력이 바뀌었을 때만 다시 셈 */
const up = it => { const p = X.S.s.power, o = ups.get(it); if (o && o[0] === p) return o[1]; const g = gain(X.hero, it); ups.set(it, [p, g]); return g; };
const seen = (x, z) => { const S = X.S; return !!S.seen[(z / CELL | 0) * S.F.W + (x / CELL | 0)]; };
const goalOf = f => f.elite === 'key';

/* 이름표: 어두운 바탕에 테두리 */
export function plate(c, n, x, y, col, edge, w = c.measureText(n).width + 14, h = 20) { c.fillStyle = 'rgba(8,6,5,.78)'; c.fillRect(x - w / 2, y - h + 5, w, h); if (edge) { c.strokeStyle = edge; c.lineWidth = 1; c.strokeRect(x - w / 2 + .5, y - h + 5.5, w - 1, h - 1); } c.fillStyle = col; c.fillText(n, x, y - h / 2 + 9.5); }
const rim = (t, x, y, col, w = 4) => { c.lineWidth = w; c.strokeStyle = 'rgba(10,4,2,.85)'; c.strokeText(t, x, y); c.fillStyle = col; c.fillText(t, x, y); };

export const hud = {
    /* x: { S, V, hero, run, opt, mouse, tour 걷는 길, atk 공격을 누르고 있는지, open 큰 지도가 열렸는지, mateDoor(), live, spot(r), keyName(n), bagFull() } */
    init(x) {
        X = x; c = $('hud').getContext('2d');
        const q = s => document.querySelector(s);
        E = { hp: q('.orb.hp canvas'), mp: q('.orb.mp canvas'), atk: $('b-atk').querySelector('em'), roll: $('b-roll').querySelector('b'), pot: $('b-pot').querySelector('b'), potI: $('b-pot').querySelector('i'), xp: $('xp').querySelector('i'), xpT: $('xp').querySelector('span'), sk: [0, 1, 2].map(i => $('b-' + i)), skB: [0, 1, 2].map(i => $('b-' + i).querySelector('b')), skI: [0, 1, 2].map(i => $('b-' + i).querySelector('img')), mini: $('map').getContext('2d') };
    },
    fit(w, h, d, k, a) { hd = d; k1 = k; arc = a; const e = $('hud'); e.width = w * d; e.height = h * d; seenAt = goalT = handyT = foeT = ''; },
    /* 새 층 */
    reset() { pop = []; mark = null; seenAt = goalT = foeT = buffT = handyT = ''; tagT = 0; safeOn = false; big = null; hov = null; },
    stale() { seenAt = goalT = ''; },
    hurt() { flash = 1; },
    get take() { return !!handyT && arc && $('b-atk').classList.contains('take'); },
    /* 피해와 얻은 것의 수. k: 0 불, 1 때림, 2 치명타, 3 다침, 4 금화, 5 회복, 6 껍데기. who: 괴물의 번호나 'me' 따위. 잇달아 난 수는 하나로 더함 */
    number(x, y, z, n, k, who) {
        const hit = k < 3 || k === 6, q = who == null ? null : pop.find(q => q.who === who && (hit ? q.hit : q.k === k));
        if (q && q.t < .55 && q.age < 1.3) { q.n += n; q.t = 0; q.puff = 1; if (hit && [0, 2, 3, 0, 0, 0, 1][k] > [0, 2, 3, 0, 0, 0, 1][q.k]) q.k = k; return; }
        if (q) pop.splice(pop.indexOf(q), 1);
        if (pop.length > 40) pop.shift();
        const f = hit && who != null ? X.S.foes.find(f => f.id === who) : null, S = X.S;
        let side = 1;
        if (f) { X.V.xy(S.p.x, 1, S.p.z, at); const a = at.x; X.V.xy(f.x, 1, f.z, at); side = at.x < a ? -1 : 1; if (f.elite && !f.big) mark = f; }
        pop.push({ x, y, z, n, k, who, hit, f, side, t: 0, age: 0, puff: 1 });
    },
    /* 딱 맞춰 구름: 큰 글자와 얻은 것 */
    perfect() { big = { t: 0, kind: 'dodge', slow: !X.S.crew }; },
    toll() { big = { t: 0, kind: 'bell' }; },
    draw,
    map: mini,
    goal,
    chart,
    marks,
};

function draw(dt) {
    const { S, V, hero } = X, p = S.p, s = S.s;
    c.setTransform(hd, 0, 0, hd, 0, 0);
    c.clearRect(0, 0, V.w, V.h);
    c.textAlign = 'center'; c.lineJoin = 'round'; c.globalAlpha = 1;
    if (S.town) people(); else { bars(); loot(); lead(); }
    if (S.crew) mates.draw(c, S, V, plate);
    numbers(dt);
    if (big) feat(dt);
    flash = max(0, flash - dt * 2.4);
    $('hurt').style.opacity = max(flash * .8, p.hp < s.hp * .3 && p.hp > 0 ? .4 + .15 * sin(V.t * 6) : 0);
    $('cold').style.opacity = S.town || p.hp <= 0 ? 0 : p.st === 'ice' ? 1 : max(0, p.chill - 30) / 90;
    slow += ((S.lag > 0 ? 1 : 0) - slow) * min(1, dt * 14); $('slow').style.opacity = slow < .02 ? 0 : slow;
    orb(E.hp, p.hp / s.hp, ['#ff5a3a', '#8e1409', '#3a0604'], 0);
    orb(E.mp, p.mp / s.mp, ['#5a9cff', '#173f9e', '#07133a'], 2);
    txt($('hpn'), ceil(p.hp)); txt($('mpn'), floor(p.mp));
    E.sk.forEach((b, i) => { const k = SKILLS[ACTIVE[i]], hop = i === 2 && S.hopping, no = !hop && (p.mp < k.mp || p.cd[i] > 0); cool(b, hop ? 0 : p.cd[i] / (S.cool(i) || 1)); b.classList.toggle('no', no); b.classList.toggle('hop', hop); txt(E.skB[i], hop ? p.hops : p.cd[i] > 0 ? ceil(p.cd[i]) : ''); });
    cool($('b-roll'), p.rolls > 0 ? 0 : p.roll / 1.15);
    txt(E.roll, S.rollMost > 1 && p.rolls > 1 ? p.rolls : '');
    E.potI.style.transform = `scaleY(${p.potCd / 1.2})`;
    $('b-pot').classList.toggle('no', p.pot < 1);
    txt(E.pot, p.pot);
    const B = $('b-bell'), f = hero.bell, v = String(round(f * 100)); if (B.dataset.v !== v) { B.dataset.v = v; B.style.setProperty('--f', f); B.classList.toggle('full', f >= 1); B.setAttribute('aria-label', `종 울리기, ${v}% 참`); }
    E.xp.style.transform = `scaleX(${min(1, hero.xp / xpNeed(hero.lv))})`;
    txt(E.xpT, `레벨 ${hero.lv} · 다음까지 ${max(1, ceil(100 - 100 * hero.xp / xpNeed(hero.lv)))}%`);
    foe(dt); goal(); buffs(); handy();
    if (!S.town) mini();
}

/* ───────── 마을 ───────── */
const KEYNO = { smith: 1, trader: 2, trunk: 3, down: 4 };
function people() {
    const { S, V, hero: h } = X;
    if ((tagT -= 1) <= 0) { tagT = 30; const n = Object.values(h.gear).filter(it => it && (it.min || it.arm) && (it.up || 0) < MAX_UP && h.gold >= forgeCost(it)).length, d = owed(h); tags = { smith: n ? `벼릴 수 있는 장비 ${n}` : '', trunk: `${h.stash.length} / ${STASH}`, down: '' }; const b = $('b-quest').querySelector('b'); b.hidden = !d; b.textContent = d; 
        // 이름표가 비켜 갈 곳: 오른쪽 위의 단추나 '오늘의 의뢰', 왼쪽 위의 제목
        const r = $(arc ? 'tools' : 'today').getBoundingClientRect(), g = $('goal').getBoundingClientRect();
        wall = { x: r.width ? r.left - 6 : 1e4, y: r.bottom + 44, r: g.right, b: g.bottom + 4 };
    }
    for (const q of S.F.people) {
        V.xy(q.x, q.h || 2.25, q.z, at);
        if (at.x < -90 || at.x > V.w + 90 || at.y < 50 || at.y > V.h - 90 || !arc && at.y > V.h - 190 * k1 && abs(at.x - V.w / 2) < 420 * k1) continue;
        sign(q.k === 'down' ? '던전으로' : q.n, tags[q.k], arc ? 0 : KEYNO[q.k], at.x, at.y, S.who === q);
    }
    if (S.door) { V.xy(S.door.x, 3.1, S.door.z, at); const q = X.mateDoor(), w = q && X.live.who(q.who[0]); c.font = '600 13.5px system-ui'; if (at.on) plate(c, w ? `${w.name}님에게` : X.run ? X.spot(X.run) : '', at.x, at.y, '#bcd8ff', '#5a84c0', undefined, 24); }
}
/* 사람과 물건 위의 이름: 숫자 단추, 이름, 할 수 있는 일 */
function sign(n, more, key, x, y, on) {
    const u = arc ? 1 : max(1, k1), a = 14.5 * u, b = 12.5 * u;
    c.font = `800 ${a}px system-ui`; const w1 = c.measureText(n).width; c.font = `700 ${b}px system-ui`; const w2 = more ? c.measureText(more).width : 0, kw = key ? 24 * u : 0, gap = key ? 8 * u : 0, w = max(w1, w2) + kw + gap + 20 * u, h = (more ? 42 : 29) * u;
    x = max(w / 2 + 4, min((wall && y < wall.y ? min(wall.x, X.V.w - 4) : X.V.w - 4) - w / 2, x)); const l = x - w / 2, t = wall && l < wall.r ? max(wall.b, y - h + 6) : y - h + 6;
    c.fillStyle = 'rgba(12,9,7,.88)'; c.strokeStyle = on ? '#ffd98a' : '#7a6238'; c.lineWidth = 1; c.beginPath(); c.roundRect(l + .5, t + .5, w - 1, h - 1, 6); c.fill(); c.stroke();
    if (key) { const ky = t + h / 2 - 11 * u; c.fillStyle = '#e6d5ab'; c.beginPath(); c.roundRect(l + 8 * u, ky, 24 * u, 22 * u, 4); c.fill(); c.fillStyle = '#241a0c'; c.font = `800 ${13.5 * u}px system-ui`; c.fillText(key, l + 20 * u, ky + 16 * u); }
    c.textAlign = 'left'; const tx = l + 10 * u + kw + gap - (key ? 2 : 0);
    c.font = `800 ${a}px system-ui`; c.fillStyle = on ? '#ffe2a6' : '#f0e4c8'; c.fillText(n, tx, t + 19.5 * u);
    if (more) { c.font = `700 ${b}px system-ui`; c.fillStyle = '#8fe07a'; c.fillText(more, tx, t + 35 * u); }
    c.textAlign = 'center';
}

/* ───────── 괴물의 머리 위 ───────── */
const wide = f => f.elite ? arc ? 66 : 96 : arc ? 40 : 54;
function bars() {
    const { S, V } = X, p = S.p, h = arc ? 5 : 6;
    for (const f of S.foes) if (f.hp > 0 && !f.big && f.st !== 'sleep' && (f.hp < f.max || f.elite) && V.light.at(f.x, f.z) > .3) {
        V.xy(f.x, FOES[f.k].h * f.size + .35, f.z, at);
        if (!at.on) continue;
        const w = wide(f), x = round(at.x), y = round(at.y);
        c.fillStyle = '#000c'; c.fillRect(x - w / 2 - 1, y - 1, w + 2, h + 2); c.fillStyle = '#1c1310'; c.fillRect(x - w / 2, y, w, h);
        c.fillStyle = f.burn > 0 ? '#ff9a3a' : f.elite ? '#ff9240' : '#d8452c'; c.fillRect(x - w / 2, y, w * f.hp / f.max, h);
        if (f.elite && !arc) { c.font = `800 ${15 * max(1, k1)}px system-ui`; rim(f.n, x, y - 6, '#ffb35c'); }
    }
    // 찬 기운: 머리 위의 푸른 막대
    if (p.chill > 12 && p.hp > 0) { V.xy(p.x, 2.45, p.z, at); const k = min(1, p.chill / 100), y = at.y - 2; c.fillStyle = '#000b'; c.fillRect(at.x - 27, y, 54, 7); c.fillStyle = k > .75 && sin(V.t * 14) > 0 ? '#e8f6ff' : '#6fb9ff'; c.fillRect(at.x - 26, y + 1, 52 * k, 5); if (k > .5) { c.font = '700 11.5px system-ui'; rim(p.st === 'ice' ? '얼어붙음' : '찬 기운', at.x, y - 4, '#cfe8ff', 3); } }
}
/* 한 적에 수 하나: 생명력 막대의 옆, 주인공에게서 먼 쪽에. 막대와 이름을 가리지 않음 */
function numbers(dt) {
    const { V } = X;
    for (const q of pop) {
        q.t += dt; q.age += dt; q.puff = max(0, q.puff - dt * 6);
        const T = q.k === 2 ? 1 : .8, k = max(0, (q.t - .3) / (T - .3)), [col, a, b] = PC[q.k], u = arc ? b : a * max(1, k1), z = u * (1 + q.puff * (q.k === 2 ? .35 : .18)), f = q.f;
        if (f && f.hp > 0) { q.x = f.x; q.z = f.z; }
        c.globalAlpha = k > .5 ? max(0, (1 - k) / .5) : 1; c.font = `800 ${z}px system-ui`;
        if (f && !f.big) { V.xy(q.x, FOES[f.k].h * f.size + .35, q.z, at); const w = c.measureText(says(q)).width, m = f.elite && !arc ? max(wide(f), nameW(f)) : wide(f), x = at.x + q.side * (m / 2 + w / 2 + 5); rim(says(q), x, at.y + 7 - k * 16, col); }
        else { V.xy(q.x, q.y + .1 + q.t * .7, q.z, at); rim(says(q), at.x + (f ? q.side * 26 : 0), at.y, col); }
    }
    c.globalAlpha = 1;
    pop = pop.filter(q => q.t < (q.k === 2 ? 1 : .8));
}
const nameW = f => { const w = c.font; c.font = `800 ${15 * max(1, k1)}px system-ui`; const n = c.measureText(f.n).width; c.font = w; return n; };

/* ───────── 떨어진 물건 ─────────
   opt.loot: 0 희귀·전설만 이름, 1 모두 이름, 2 전설만 이름. 이름이 없는 것은 작은 점. 열쇠는 늘 이름. 커서를 올리면 점도 이름으로 */
function loot() {
    const { S, V, mouse, opt } = X, box = [], u = arc ? 1 : max(1, k1), least = [2, 0, 3][opt.loot] ?? 2, L = [];
    let near = null, most = 26;
    for (const l of S.loot) if (!l.gold && l.t > .5 && V.light.at(l.x, l.z) > .2) {
        V.xy(l.x, .45, l.z, at);
        if (!at.on) continue;
        const o = { l, x: at.x, y: at.y, tag: l.key || (l.it ? l.it.rar >= least : opt.loot === 1) };
        L.push(o);
        if (!o.tag && mouse.on && mouse.over) { const d = hypot(mouse.x - o.x, mouse.y - o.y); if (d < most) { most = d; near = o; } }
    }
    if (near) near.tag = true;
    for (const { l, x, y, tag } of L) if (!tag) { const r = arc ? 4.5 : 5 * u; c.globalAlpha = .4; c.fillStyle = shade(l); c.beginPath(); c.arc(x, y, r + 4, 0, 7); c.fill(); c.globalAlpha = 1; c.beginPath(); c.arc(x, y, r, 0, 7); c.fill(); }
    L.filter(o => o.tag).sort((a, b) => (b.l.it ? b.l.it.rar : 4) - (a.l.it ? a.l.it.rar : 4)).forEach(({ l }) => {
        V.xy(l.x, 1.05, l.z, at);
        const best = !l.it || l.it.rar > 2, g = l.it && best ? up(l.it) : 0, n = called(l) + (g > 0 ? ` ▲${g}` : ''), col = shade(l), z = (best ? arc ? 15 : 17 : arc ? 13 : 14.5) * u;
        c.font = `700 ${z}px system-ui`;
        const w = c.measureText(n).width + 16, h = z + 9;
        let y = at.y;
        for (let k = 0; k < 8 && box.some(b => abs(b.x - at.x) < (b.w + w) / 2 && abs(b.y - y) < (b.h + h) / 2 + 1); k++) y -= h + 1;
        box.push({ x: at.x, y, w, h });
        const x = max(w / 2 + 4, min(V.w - w / 2 - 4, at.x));
        c.save(); if (best) { c.shadowColor = col; c.shadowBlur = 14; }
        c.fillStyle = 'rgba(0,0,0,.74)'; c.fillRect(x - w / 2, y - h / 2, w, h); c.restore();
        c.strokeStyle = col; c.lineWidth = best ? 2 : 1; c.strokeRect(x - w / 2, y - h / 2, w, h); c.fillStyle = col; c.fillText(n, x, y + z * .36);
    });
}

/* ───────── 길 안내 ─────────
   지금 할 일에 드는 것 가운데 이미 본 것. 앞에 있을수록 먼저 */
function aims() {
    const { S } = X, F = S.F, K = S.K, p = S.p, L = [], key = S.loot.find(l => l.key);
    if (key) L.push({ x: key.x, z: key.z, n: '떨어진 열쇠' });
    if (S.goal === 0) {
        const f = S.foes.find(f => f.hp > 0 && goalOf(f));
        if (K.way === 'key') { if (f && !key && seen(f.x, f.z)) L.push({ x: f.x, z: f.z, n: f.n }); }
        else F.props.filter(q => q.k === K.way && !q.used && !q.gone && seen(q.x, q.z)).sort((a, b) => hypot(a.x - p.x, a.z - p.z) - hypot(b.x - p.x, b.z - p.z)).forEach(q => L.push({ x: q.x, z: q.z, n: WAY[K.way][1], q }));
    }
    const g = F.gate.length && F.gate.some(([x, y]) => S.seen[y * F.W + x]) ? { x: (F.gate[0][0] + F.gate[1][0] + 1) / 2 * CELL, z: (F.gate[0][1] + F.gate[1][1] + 1) / 2 * CELL } : null, B = S.boss;
    if (!S.open) { if (g) L.push({ ...g, n: DOOR[K.way], gate: 1 }); }
    else if (B && B.hp > 0) { if (seen(B.x, B.z)) L.push({ x: B.x, z: B.z, n: B.n }); else if (g) L.push({ ...g, n: '열린 문', gate: 1 }); }
    if (S.exitAt) L.unshift({ x: S.exitAt.x, z: S.exitAt.z, n: S.exitAt.portal ? '나가는 문' : '계단', exit: 1 });
    return L;
}
function lead() {
    const { S, V } = X, p = S.p, W = V.w, H = V.h, u = max(1, k1), dock = 175 * k1, side = $('side').offsetHeight * k1 + 30;
    if (S.over || p.hp <= 0) return;
    const R = arc ? { l: 18, r: W - 66, t: min(150, H * .22), b: H - (W > H ? 24 : 296) } : { l: 24, r: W - 24, t: 96 * k1, b: H - dock }, inside = q => q.x > R.l + 10 && q.x < R.r - 10 && q.y > R.t - 20 && q.y < R.b;
    for (const q of aims()) {
        V.xy(q.x, 1, q.z, at);
        if (inside(at)) return;                                     // 첫째 것이 보이면 가리키지 않음
        const tx = at.x, ty = at.y; V.xy(p.x, 1, p.z, at);
        const a = atan2(ty - at.y, tx - at.x), C = cos(a), D = sin(a), hit = r => min(C > 0 ? (r - at.x) / C : C < 0 ? (R.l - at.x) / C : 1e9, D > 0 ? (R.b - at.y) / D : D < 0 ? (R.t - at.y) / D : 1e9);
        let k = hit(R.r); if (!arc && at.x + C * k > W - 270 * k1 && at.y + D * k < side) k = hit(W - 280 * k1);
        const x = at.x + C * k, y = at.y + D * k, z = arc ? 11 : 15 * u, far = round(hypot(q.x - p.x, q.z - p.z)), f = arc ? 14 : 17 * u;
        c.save(); c.shadowColor = '#000'; c.shadowBlur = 6; c.translate(x, y); c.rotate(a); c.fillStyle = '#f3c65a'; c.strokeStyle = '#241a0c'; c.lineWidth = 2; c.beginPath(); c.moveTo(z, 0); c.lineTo(-z * .8, -z); c.lineTo(-z * .8, z); c.closePath(); c.stroke(); c.fill(); c.restore();
        const lay = C < -.35 ? 'left' : C > .35 ? 'right' : 'center', ox = lay === 'left' ? z + 9 : lay === 'right' ? -z - 9 : 0, oy = lay === 'center' ? D > 0 ? -z - 24 : z + 18 : 0;
        c.textAlign = lay; const w = (c.font = `800 ${f}px system-ui`, c.measureText(q.n).width), px = lay === 'center' ? max(w / 2 + 6, min(W - w / 2 - 6, x)) : x + ox;
        rim(q.n, px, y + oy, '#f3d99b', 3.5); c.font = `600 ${f - 3}px system-ui`; rim(`${far}걸음`, px, y + oy + f + 2, '#cbbfa9', 3); c.textAlign = 'center';
        return;
    }
}

/* ───────── 딱 맞춰 구름과 종 울리기 ───────── */
const BELL = new Path2D('M32 9c10 0 14 8 15 18 1 12 3 16 8 21H9c5-5 7-9 8-21 1-10 5-18 15-18z'), BAND = new Path2D('M15.5 39h33M9 48h46');
function feat(dt) {
    const { S, V } = X, t = big.t += dt, bell = big.kind === 'bell', T = bell ? 1.1 : 1.35, u = arc ? .74 : max(1, k1);
    if (t > T) { big = null; return; }
    V.xy(S.p.x, 2.6, S.p.z, at);
    if (bell) {
        const z = 2.5 * u * min(1, .55 + t * 4);
        c.save(); c.globalAlpha = min(1, t * 12) * min(1, (T - t) * 3) * .92; c.translate(at.x, at.y - 74 * u - 30 * u); c.rotate(sin(t * 13) * .3 * (1 - t / T)); c.scale(z, z); c.translate(-32, -9);
        const g = c.createLinearGradient(9, 0, 55, 0); for (const [k, v] of [[0, '#6b4a1c'], [.32, '#ffe2a0'], [.5, '#a8762c'], [1, '#4a3010']]) g.addColorStop(k, v);
        c.shadowColor = '#ffb93a'; c.shadowBlur = 34; c.fillStyle = g; c.strokeStyle = '#ffe9b0'; c.lineWidth = 1.6; c.fill(BELL); c.shadowBlur = 0; c.stroke(BELL); c.lineWidth = 2.4; c.stroke(BAND); c.fillStyle = '#ffe9b0'; c.beginPath(); c.arc(32 + sin(t * 13 + 1) * 5, 51, 4, 0, 7); c.fill(); c.restore();
        return;
    }
    const z = (34 + 10 * max(0, 1 - t * 7)) * u, y = at.y - 26 * u - 12 * min(1, t * 3), x = max(130 * u, min(V.w - 130 * u, at.x));
    c.globalAlpha = t > T - .35 ? (T - t) / .35 : min(1, t * 9);
    c.font = `800 ${z}px "Black Bell", serif`; rim('딱 맞게 피함!', x, y, '#cfe6ff', 6);
    const L = [...(big.slow ? ['잠깐 느려짐'] : ['둘레의 적이 느려짐']), '다음 칼 2배', '종 +15%']; c.font = `700 ${14.5 * u}px system-ui`;
    const w = L.map(q => c.measureText(q).width + 20 * u), all = w.reduce((a, b) => a + b + 7, -7); let l = x - all / 2;
    L.forEach((q, i) => { c.fillStyle = 'rgba(8,12,20,.8)'; c.strokeStyle = '#5a84c0'; c.lineWidth = 1; c.beginPath(); c.roundRect(l, y + 12 * u, w[i], 27 * u, 14 * u); c.fill(); c.stroke(); c.fillStyle = i ? '#ffe08a' : '#cfe6ff'; c.fillText(q, l + w[i] / 2, y + 30.5 * u); l += w[i] + 7; });
    c.globalAlpha = 1;
}

/* ───────── 구슬 ───────── */
function orb(cv, k, C, ph) {
    const c = cv.getContext('2d'), Q = cv.width, R = Q / 2, t = X.V.t, y = Q * (1 - max(0, min(1, k)));
    c.clearRect(0, 0, Q, Q); c.save();
    c.beginPath(); c.arc(R, R, R, 0, 7); c.clip();
    c.fillStyle = C[2]; c.fillRect(0, 0, Q, Q);
    const g = c.createLinearGradient(0, y, 0, Q);
    g.addColorStop(0, C[0]); g.addColorStop(.35, C[1]); g.addColorStop(1, C[2]);
    c.fillStyle = g; c.beginPath(); c.moveTo(0, Q);
    for (let x = 0; x <= Q; x += 8) c.lineTo(x, y + sin(x * .05 + t * 2.4 + ph) * 3 + sin(x * .09 - t * 1.7) * 2);
    c.lineTo(Q, Q); c.fill();
    const h = c.createRadialGradient(R * .66, R * .53, 4, R * .79, R * .74, R * .97);
    h.addColorStop(0, 'rgba(255,255,255,.5)'); h.addColorStop(.22, 'rgba(255,255,255,.12)'); h.addColorStop(1, 'rgba(0,0,0,.42)');
    c.fillStyle = h; c.fillRect(0, 0, Q, Q); c.restore();
}

/* ───────── 겨눈 적의 이름표 ─────────
   깨어난 대장이 먼저. 없으면 커서로 가리키거나 방금 때린 정예, 그다음 가까운 정예 */
function target() {
    const { S, V } = X, p = S.p, B = S.boss, ok = f => !!f && f.hp > 0 && !!f.elite && !f.big && f.st !== 'sleep' && hypot(f.x - p.x, f.z - p.z) < 15;
    if (S.town || S.over) return null;
    if (B && B.hp > 0 && B.st !== 'sleep') return B;
    const a = S.in.aim && S.in.aim.f;
    if (ok(a)) return mark = a;
    if (ok(mark) && S.foes.includes(mark)) return mark;
    return mark = S.foes.filter(f => ok(f) && V.light.at(f.x, f.z) > .3).sort((a, b) => hypot(a.x - p.x, a.z - p.z) - hypot(b.x - p.x, b.z - p.z))[0] || null;
}
function foe(dt) {
    const f = target(), e = $('boss');
    if (!f) { if (!e.hidden) { e.hidden = true; foeT = ''; } return; }
    const k = max(0, f.hp / f.max), key = `${f.id},${f.k},${f.n},${ceil(k * 100)},${arc}`;
    f.lag = max(k, (f.lag ?? k) - dt * .25);
    const [u, s] = e.querySelectorAll('u, s');
    u.style.transform = `scaleX(${f.lag})`; s.style.transform = `scaleX(${k})`;
    if (key === foeT) return;
    foeT = key; e.hidden = false;
    e.querySelector('b').textContent = f.n; e.querySelector('em').textContent = `${ceil(k * 100)}%`;
    const L = [DUTY[f.elite], ...(f.mods || []).slice(0, 2).map(m => TRAIT[m]), f.k === 'master' && f.mad ? '' : WEAK[f.k]].filter(Boolean), P = e.querySelector('p');
    const html = (arc ? L.slice(-1) : L).map((t, i) => `<span class="${!arc && !i && DUTY[f.elite] ? 'key' : ''}">${t}</span>`).join('');
    if (P.dataset.v !== html) { P.dataset.v = html; P.innerHTML = html; }
}

/* ───────── 할 일과 남은 것 ───────── */
function goal(o) {
    const { S, hero: h, run } = X, K = S.K, b = S.boss, e = $('goal');
    let html;
    if (S.town) html = `<b>마을</b><p>${X.mateDoor() ? '푸른 문으로 들어가면 동료에게 돌아가요' : run ? '푸른 문으로 들어가면 하던 층으로 돌아가요' : S.F.dawn ? '끝없는 나락과 시련이 열렸어요' : '계단으로 내려가 종소리를 찾으세요'}</p>`;
    else {
        const f = S.goal ? null : S.foes.find(goalOf), n = f ? f.n : '열쇠지기', way = WAY[K.way], hunt = K.way === 'hunt' && !S.open, brief = arc && !o;
        const todo = [K.way !== 'key' ? way[0] : S.loot.some(l => l.key) ? '바닥에 떨어진 열쇠 줍기' : brief ? `${n.split(' ').pop()}에게서 열쇠 되찾기` : `${eul(n)} 쓰러뜨려 열쇠 되찾기`, '열쇠로 잠긴 문 열기', b ? `${eul(b.n)} 쓰러뜨리기` : '', K.end === 'boss' ? '푸른 문으로 나가기' : '계단으로 내려가기'][S.goal];
        const name = K.n + (S.trial ? `, 시련 ${S.trial}` : '') + S.twist.filter(q => TWIST[q] && S.ab).map(q => ', ' + TWIST[q][0]).join(''), [a, z] = hunt ? [min(S.seals, K.need), K.need] : [min(S.kills, S.total), S.total], more = way[1] && !S.open ? `${S.seals} / ${K.need}` : '';
        const got = S.ab ? Object.entries(S.ab.b) : [], blessed = got.length ? `<span class="got">${got.map(([q, n]) => `<i><img src="${art(`b_${q}.webp`)}" alt="${BLESS[q].n}">${n > 1 ? `<u>${n}</u>` : ''}</i>`).join('')}</span>` : '';
        if (brief) html = `<b>${name} · 괴물 ${a} / ${z}</b><p>${todo}${more ? ` (${more})` : ''}</p>${blessed}`;
        else {
            const C = S.F.props.filter(q => q.k === 'chest'), A = S.F.props.filter(q => q.k === 'altar'), left = A.filter(q => !q.used), row = (n, v, c = '') => `<div class="${c}"><span>${n}</span><strong>${v}</strong></div>`;
            html = `<b>${name}</b><p>${todo}</p>${blessed}${row('괴물', `${a} / ${z}`)}<u><i style="width:${z ? 100 * a / z : 0}%"></i></u>${more ? row(way[1], more) : ''}${C.length ? row('상자', `${C.filter(q => q.used || q.gone).length} / ${C.length}`) : ''}${A.length ? row('제단', !left.length ? '다 썼어요' : left.some(q => seen(q.x, q.z)) ? '남아 있음' : '아직 못 봄', left.length ? 'blue' : '') : ''}`;
        }
    }
    if (o) return html;
    if (html !== goalT) { goalT = html; e.innerHTML = html; }
}

/* ───────── 걸려 있는 효과 ───────── */
function buffs() {
    const { S } = X, p = S.p, L = [], add = (i, n, t, c = '') => L.push(`<span class="${c}"><img src="${i}" alt="">${n}${t ? ` <em>${ceil(t)}초</em>` : ''}</span>`);
    if (!S.town && p.hp > 0) {
        safeOn = p.safe > .9 || safeOn && p.safe > 0;
        if (safeOn) add(icon('helm2'), '다치지 않음', p.safe);
        if (p.giant > 0) add(art('k_giant.webp'), '거인의 힘', p.giant);
        if (p.keen > 0) add(art('k_roll.webp'), '다음 칼 2배', p.keen);
        if (p.dark > 0) add(art('k_shadow.webp'), '그림자 걸음', p.dark);
        if (p.rich > 0) add(icon('greed'), '피해 +25%', p.rich);
        if (p.fleet > 0) add(icon('wolf'), '걸음과 칼 +20%', p.fleet);
        if (p.claw > 2) add(icon('glove2'), `칼이 빨라짐 ${p.claw}겹`, 0);
        if (S.brisk) add(icon('boots'), '빠른 걸음 +35%', 0, 'good');
        if (p.numb > 0) add(icon('boots1'), '느려짐', p.numb, 'bad');
        if (S.s.u.has('knell') && S.knell < 12 && S.danger) add(icon('smallbell'), '종소리까지', S.knell);
    }
    const html = L.slice(0, arc ? 3 : 5).join('');
    if (html === buffT) return;
    buffT = html; const e = $('buffs'); e.innerHTML = html; $('ui').style.setProperty('--bf', html ? `${e.offsetHeight + 6}px` : '0px');
}

/* ───────── 줍기 ─────────
   손이 닿는 곳에 장비·물약·열쇠가 있을 때만. 휴대폰은 공격 단추가 줍기로 바뀌고(가까운 적이 없을 때), PC는 가운데 아래에 따로 뜸. 한 번 누르면 하나, 길게 누르면 모두 */
function handy() {
    const { S, hero } = X, p = S.p, L = S.town || S.over || p.hp <= 0 ? [] : S.spoils(), can = L.filter(l => l.it ? hero.bag.length < BAG : !l.pot || p.pot <= S.most), b = $('grab'), A = $('b-atk');
    const calm = arc && can.length && !X.atk && !S.foes.some(f => f.hp > 0 && f.st !== 'sleep' && hypot(f.x - p.x, f.z - p.z) < 6), l = arc ? calm ? can[0] : null : L[0], o = l || (arc ? can[0] || L[0] : null), n = arc ? can.length || L.length : L.length,      // 가방이 꽉 차 못 줍는 것도 작은 단추로는 보임 (누르면 까닭을 알려 줌)
        t = o ? `${o.id},${n},${!!l}` : S.town ? 'town' : '';
    if (t === handyT) return;
    handyT = t;
    b.hidden = !!l && arc || !o;
    A.classList.toggle('take', !!(arc && l));
    txt(E.atk, S.town ? '말 걸기' : '공격');
    if (!o) { b.classList.remove('on'); return; }
    if (l && arc) { const s = A.querySelector('small'); s.textContent = n > 1 ? `모두 ${n}개` : l.key ? '열쇠' : l.pot ? '물약' : called(l).split(' ').pop(); A.setAttribute('aria-label', `줍기, ${called(l)}`); }
    else {
        b.style.setProperty('--c', shade(o));
        b.querySelector('img').src = icon(o.key ? 'key' : o.pot ? 'potion' : o.it.i);
        const [a, more] = b.querySelectorAll('small span');
        a.textContent = called(o); more.textContent = n > 1 ? `외 ${n - 1}개, 길게 누르면 모두` : '';
    }
    X.found();
}

/* ───────── 지도 ─────────
   chart: 층을 45도 돌려 그림. o: { W, H 글자판의 크기, cell 칸의 크기, x·z 가운데에 둘 자리(m), full 표시까지 } way 그릴 길 } → 자리를 글자판의 점으로 바꾸는 to와, 거꾸로 바꾸는 from을 돌려줌 */
function chart(c, { W, H, cell, x, z, u = 1, full, way }) {
    const { S, V } = X, F = S.F, k = cell / Math.SQRT2, ox = W / 2 - (x - z) / CELL * k, oy = H / 2 - (x + z) / CELL * k, P = (a, b) => [(a - b) * k + ox, (a + b) * k + oy], to = (x, z) => P(x / CELL, z / CELL), g = (a, b) => F.g[b * F.W + a], [room, hall, den, edge] = LOOK[S.deep], shut = (a, b) => closed(g(a, b));
    c.setTransform(1, 0, 0, 1, 0, 0); c.clearRect(0, 0, W, H); c.lineCap = 'round'; c.lineJoin = 'round';
    const cells = f => { for (let b = 0; b < F.H; b++) for (let a = 0; a < F.W; a++) if (S.seen[b * F.W + a]) f(a, b); };
    cells((a, b) => {
        const i = b * F.W + a, v = F.lava && F.lava[i], wet = F.pool && F.pool[i] && !(S.dry && F.g[i] !== 9);
        c.fillStyle = c.strokeStyle = v ? F.span[i] ? '#9a8a7c' : S.heat[v] > .4 ? '#e8581c' : '#2c2321' : wet ? '#1f7f78' : F.g[i] === 9 ? den : F.g[i] === 250 ? hall : room;
        const [px, py] = P(a, b); if (px < -cell * 2 || py < -cell * 2 || px > W + cell * 2 || py > H + cell * 2) return;
        c.lineWidth = .8; c.beginPath(); c.moveTo(px, py); c.lineTo(px + k, py + k); c.lineTo(px, py + 2 * k); c.lineTo(px - k, py + k); c.closePath(); c.fill(); c.stroke();
    });
    c.strokeStyle = edge; c.lineWidth = max(1.5, cell / 7); c.beginPath();
    const line = (a, b, d, e) => { c.moveTo(...P(a, b)); c.lineTo(...P(d, e)); };
    cells((a, b) => { if (shut(a, b - 1)) line(a, b, a + 1, b); if (shut(a - 1, b)) line(a, b, a, b + 1); if (shut(a + 1, b)) line(a + 1, b, a + 1, b + 1); if (shut(a, b + 1)) line(a, b + 1, a + 1, b + 1); });
    c.stroke();
    if (!S.open) { c.strokeStyle = '#ff7a3a'; c.lineWidth = max(3, cell / 3); c.beginPath(); for (const [a, b] of F.gate) if (S.seen[b * F.W + a]) { c.moveTo(...P(a + .3, b + .5)); c.lineTo(...P(a + .7, b + .5)); } c.stroke(); }
    // 걸어갈 길
    const T = way ? { way, i: 0 } : X.tour;
    if (T) { c.setLineDash([u * 2, u * 7]); c.lineWidth = u * 3; c.strokeStyle = '#ffe9a8'; c.beginPath(); c.moveTo(...to(S.p.x, S.p.z)); for (let i = T.i; i < T.way.length; i++) c.lineTo(...to(...T.way[i])); c.stroke(); c.setLineDash([]); }
    const dot = (x, z, r, col) => { c.fillStyle = col; c.beginPath(); c.arc(...to(x, z), r * u, 0, 7); c.fill(); }, MARK = { chest: '#ffcf4a', altar: '#5ab0ff', seal: '#b06aff', valve: '#4df0d0', bowl: '#ffa040', sbell: '#ffe08a', chain: '#ffe08a' };
    if (!full) {
        for (const q of F.props) if (MARK[q.k] && !q.used && !q.gone && seen(q.x, q.z)) dot(q.x, q.z, 3.6, MARK[q.k]);
        for (const l of S.loot) if (l.key) dot(l.x, l.z, 4, '#ffb347'); else if (l.it && l.it.rar > 1) dot(l.x, l.z, 2.4, RC[l.it.rar]);
        if (S.exitAt) dot(S.exitAt.x, S.exitAt.z, 5, '#8fc4ff');
    }
    for (const f of S.foes) if (f.hp > 0 && f.st !== 'sleep' && V.light.at(f.x, f.z) > .3) dot(f.x, f.z, f.big ? 6 : f.elite ? 4.4 : 3, f.elite ? '#ff9240' : '#e8452c');
    if (S.crew) for (const m of S.mates.values()) if (S.here(m)) dot(m.x, m.z, 4, tint(m));
    const [mx, my] = to(S.p.x, S.p.z), q = full ? 1.6 : 1;
    c.save(); c.translate(mx, my); c.rotate(PI * 1.25 - S.p.a); c.scale(u * q, u * q); c.shadowColor = '#000'; c.shadowBlur = 4 * u; c.fillStyle = '#fff'; c.beginPath(); c.moveTo(0, -8); c.lineTo(6, 7); c.lineTo(0, 3); c.lineTo(-6, 7); c.closePath(); c.fill(); c.restore();
    return { to, from: (px, py) => { const a = (px - ox) / k, b = (py - oy) / k; return [(b + a) / 2 * CELL, (b - a) / 2 * CELL]; } };
}
function mini() {
    const { S, V } = X, p = S.p, e = E.mini.canvas, w = arc ? 94 : 234, h = arc ? 94 : 176, T = X.tour, key = `${p.x * 3 | 0},${p.z * 3 | 0},${p.a * 5 | 0},${S.open},${S.goal},${S.seals},${V.t * 3 | 0},${T ? T.i : ''}`;
    if (key === seenAt) return;
    seenAt = key;
    const u = min(2, max(1.5, hd)); if (e.width !== w * u) { e.width = w * u; e.height = h * u; }
    chart(E.mini, { W: w * u, H: h * u, cell: (arc ? 7 : 10) * u, x: p.x, z: p.z, u });
}
/* 큰 지도에 적을 것들. 이미 본 것만: 아직 못 본 방은 그대로 비밀 */
function marks() {
    const { S, V } = X, F = S.F, K = S.K, L = [], add = (k, x, z, n, sub, col, ic, go) => L.push({ k, x, z, n, sub, col, ic, go }), pic = n => `<img src="${icon(n)}" alt="">`;
    const g = F.gate.length && F.gate.some(([x, y]) => S.seen[y * F.W + x]) ? [(F.gate[0][0] + F.gate[1][0] + 1) / 2 * CELL, (F.gate[0][1] + F.gate[1][1] + 1) / 2 * CELL] : null, f = S.goal ? null : S.foes.find(f => f.hp > 0 && goalOf(f)), B = S.boss, key = S.loot.find(l => l.key);
    if (S.exitAt) add('exit', S.exitAt.x, S.exitAt.z, S.exitAt.portal ? '나가는 문' : '계단', '이 층이 끝나요', '#8fc4ff', '<svg viewBox="0 0 24 24"><path d="M5 21V8a7 7 0 0 1 14 0v13h-4V9a3 3 0 0 0-6 0v12z"></path></svg>', '나가는 문');
    if (g && !S.open) add('gate', ...g, DOOR[K.way], WAY[K.way][2], '#ff9a5c', '<svg viewBox="0 0 24 24"><path d="M6 10V8a6 6 0 0 1 12 0v2h1.500v11h-15V10zm3 0h6V8a3 3 0 0 0-6 0z"></path></svg>', '문');
    if (key) add('key', key.x, key.z, '떨어진 열쇠', '', '#ffb347', pic('key'), '열쇠'); else if (f && seen(f.x, f.z)) add('foe', f.x, f.z, f.n, '열쇠를 지님', '#ffd23f', pic('key'), f.n);
    if (B && B.hp > 0 && S.open && seen(B.x, B.z)) add('foe', B.x, B.z, B.n, '', '#ff8a5c', `<img src="${art('k_giant.webp')}" alt="">`, B.n);
    for (const q of F.props) if (!q.used && !q.gone && seen(q.x, q.z)) {
        if (q.k === 'chest') add('chest', q.x, q.z, '안 연 상자', '', '#ffcf4a', '<svg viewBox="0 0 24 24" class="ln"><path d="M3 11V8a4 4 0 0 1 4-4h10a4 4 0 0 1 4 4v3zM3 11h18v9H3zM10 9.500h4V14h-4z"></path></svg>', '상자');
        else if (q.k === 'altar') add('altar', q.x, q.z, '쓰지 않은 제단', '생명력과 마나를 채워요', '#8fc4ff', '<svg viewBox="0 0 24 24"><path d="M12 2c4 5 6 7.500 6 11a6 6 0 0 1-12 0c0-2 1-3.500 2.500-5 .3 1.500 1 2.300 2 2.700C10 8 10.500 5 12 2z"></path></svg>', '제단');
        else if (q.k === K.way && !S.open) add('way', q.x, q.z, WAY[K.way][1], '', { seal: '#c08aff', valve: '#4df0d0', bowl: '#ffa040' }[K.way] || '#ffe08a', '<svg viewBox="0 0 24 24"><path d="M12 2l9 10-9 10-9-10z"></path></svg>', WAY[K.way][1]);
    }
    // 두고 온 희귀·전설: 가까이 모인 것은 하나로
    const G = [];
    for (const l of S.loot) if (l.it && l.it.rar > 1 && seen(l.x, l.z)) { const q = G.find(q => hypot(q.x - l.x, q.z - l.z) < 8); if (q) q.L.push(l.it); else G.push({ x: l.x, z: l.z, L: [l.it] }); }
    for (const q of G) { const a = q.L.filter(it => it.rar > 2).length, b = q.L.length - a; add('loot', q.x, q.z, '두고 온 장비', [a && `전설 ${a}`, b && `희귀 ${b}`].filter(Boolean).join(', '), a ? '#ff9240' : '#ffd23f', pic(q.L.sort((a, b) => b.rar - a.rar)[0].i), '장비'); }
    const rooms = new Set(); F.g.forEach((v, i) => { if (v && v < 10 && S.seen[i]) rooms.add(v); });
    return { L, rooms: rooms.size, word: COUNT[rooms.size] || rooms.size };
}
