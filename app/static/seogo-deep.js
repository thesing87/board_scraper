// 서고의 밤: 깊은 밤(단계), 보스의 등장과 둘째 모습, 끝없는 밤, 밤참 가방의 규칙. seogo-sim.js의 한 걸음(step)이 부름. 그리기는 seogo-draw.js, 고르는 화면은 seogo.js
// - 깊은 밤: 새벽을 맞은 스테이지를 한 단계씩 어렵게. 앞 단계의 규칙은 그대로 남고 하나씩 더 붙음 (열린 단계는 서버 games.py가 셈)
// - 둘째 모습: 체력이 절반이 되면 모습이 바뀌고 새 공격이 하나 늘어남. 마지막 보스는 언제나, 앞의 두 보스는 깊은 밤 2단계부터
// - 끝없는 밤: 새벽을 맞은 판을 그대로 이어 쓰러질 때까지. 10분까지의 점수와 금화는 이미 받은 뒤라 버틴 시간만 겨룸
'use strict';

/* ───────── 깊은 밤 ───────── */
const DEEP = [
    { n: '보통 밤', d: '처음부터 있던 밤이에요' },
    { n: '단단한 밤', d: '적이 25% 더 단단해요' },
    { n: '변신하는 밤', d: '앞의 두 보스도 둘째 모습이 돼요' },
    { n: '서두르는 밤', d: '적이 15% 빨라요' },
    { n: '목마른 밤', d: '차를 마셔도 절반만 차요' },
    { n: '그믐밤', d: '골렘이 둘씩 나와요' },
];
const deeper = n => G.deep >= n;
const PAY = 20, HONOR = 10;     // 한 단계마다 더 받는 금화와 점수 (%). 점수는 서버 games.py의 score_of와 같아야 함

/* ───────── 밤참 가방: 한 판에 쓰고 없어지는 준비물 (값은 서버 games.py) ───────── */
const KIT = {
    rice: { n: '주먹밥', ic: 'kRice', d: '쓰러질 뻔하면 한 번, 체력을 40% 채워요' },
    luck: { n: '행운의 카드', ic: 'kLuck', d: '이 판에서 다시 뽑기를 3번 더 해요' },
    book: { n: '두툼한 책가방', ic: 'kBook', d: '3레벨로 시작해요' },
    relic: { n: '낡은 유물 상자', ic: 'kRelic', d: '유물 하나를 고르고 시작해요' },
};
const KITS = 2;     // 한 판에 챙기는 수
/* 새 판을 시작할 때 준비물을 씀 */
function stock(kit) {
    G.kit = [...kit];
    if (kit.includes('rice')) G.rice = 1;
    if (kit.includes('luck')) G.roll += 3;
    if (kit.includes('book')) { G.lv = 3; G.need = needFor(3); G.pend += 2; }
    if (kit.includes('relic')) { G.due++; G.wait = .5; }
}
const holds = () => HOLDS + (G.kit.includes('relic') ? 1 : 0);     // 이 판에 가질 수 있는 유물
/* 주먹밥: 쓰러질 만큼 다쳤을 때 한 번 */
function nibble() {
    if (!G.rice) return false;
    G.rice = 0;
    G.hp = G.m.max * .4;
    G.inv = 1.6;
    G.hit = 0;
    G.pulse = .4;
    say.toast('주먹밥을 먹고 기운을 차렸어요');
    say.sound('heal');
    return true;
}

/* ───────── 보스의 등장과 둘째 모습 ───────── */
/* hello 깨어날 때 하는 말, n·art 둘째 모습의 이름과 그림, turn 바뀔 때 크게 보이는 말, tip 새 공격을 피하는 법 */
const SECOND = {
    queen: { hello: '책장을 몽땅 갉아 먹을 거예요', n: '여왕나방', art: 'queen2', turn: '날개가 돋았어요', tip: '날개 가루의 벌어진 틈으로 피하세요' },
    candle: { hello: '서고를 활활 태우러 왔어요', n: '푸른 불 도깨비', art: 'candle2', turn: '불꽃이 푸르게 변했어요', tip: '불 고리의 끊긴 곳에 서세요' },
    boss: { hello: '빌려 간 책을 돌려받으러 왔어요', n: '가면이 깨진 사서', art: 'boss2', turn: '가면이 깨졌어요', tip: '먹물 팔을 조심하세요' },
    snowman: { hello: '안마당을 꽁꽁 얼려 버릴 거예요', n: '얼음 갑옷 대장', art: 'snowman2', turn: '얼음 갑옷을 둘렀어요', tip: '얼음 기둥이 열린 쪽으로 나가세요' },
    presser: { hello: '무엇이든 납작하게 찍어 낼 거예요', n: '달아오른 인쇄기', art: 'presser2', turn: '쇳덩이가 달아올랐어요', tip: '식은 줄로 옮겨 서세요' },
    fox: { hello: '달이 지기 전에 홀려 버릴 거예요', n: '구미호', art: 'fox2', turn: '꼬리가 아홉이 됐어요', tip: '그림자가 있는 여우가 진짜예요' },
};
const RANK = ['', '첫째 보스', '둘째 보스', '마지막 보스'];
const named = e => e.two ? SECOND[e.k].n : e.b.n;
const lords = () => foes.a.filter(e => e.b.boss && !e.dead);     // 지금 있는 보스들 (끝없는 밤에는 둘까지)

/* 잠깐 멈추고 크게 보여 줌. 그동안은 아무도 움직이거나 다치지 않고, 화면을 누르면 바로 끝남 (seogo.js) */
const SCENE = 1.7;
function present(small, name, word, art, flash) {
    if (G.bot) return;
    G.scene = { small, name, word, art, flash, t: 0 };
    say.scene(G.scene);
}
function showing(dt) {
    if ((G.scene.t += dt) >= SCENE) { G.scene = null; say.scene(null); }
    fade(dt);
}
const turns = e => e.b.boss && !e.two && e.hp < e.mh * .5 && (e.b.boss === 3 || deeper(2));
/* 체력이 절반이 됨: 날아오던 것을 거두고 모습을 바꿈 */
function turn(e) {
    e.two = 1;
    e.hp = e.mh * .5;     // 한 방에 많이 깎여도 둘째 모습은 절반부터
    e.st = 0;
    e.tm = .7;
    e.act = 0;
    e.stun = 0;
    quell();
    burst(e.x, e.y, 150, e.b.c);
    G.shake = 12;
    G.inv = Math.max(G.inv, 1);
    for (const o of near(G.x, G.y, 120)) if (!o.b.boss) { const [x, y] = push(o, G.x, G.y, 420); o.kx += x; o.ky += y; }
    say.sound('boss');
    const S = SECOND[e.k];
    present('둘째 모습', S.turn, S.tip, [S.art], true);
}
/* 날아오는 것과 바닥에 곧 터질 것을 모두 거둠 */
function quell() { blots.clear(); traps.clear(); zones.clear(); }

/* ───────── 둘째 모습의 새 공격 ───────── */
/* 바닥에 잠깐 남는 것. k: ice 얼음 기둥, row 달아오른 줄. w초 동안 알린 뒤 l초 동안 닿으면 다침. tall: 세로로 난 줄 */
const zones = new Pool;
function zone(k, x, y, r, w, l, d, by, tall = false) {
    const z = zones.get();
    z.k = k; z.x = x; z.y = y; z.r = r; z.w = w; z.l = l; z.d = d; z.by = by; z.tall = tall; z.t = 0; z.o = Math.random() < .5 ? -1 : 1;
}
const inside = (z, x, y, m = 0) => z.k === 'row' ? Math.abs(z.tall ? x - z.x : y - z.y) < z.r + m : hyp(z.x - x, z.y - y) < z.r + m;
function moveZones(dt) {
    for (let i = zones.a.length - 1; i >= 0; i--) {
        const z = zones.a[i], was = z.t;
        z.t += dt;
        if (z.t > z.w + z.l) { zones.cut(i); continue; }
        if (z.t < z.w) continue;
        if (was < z.w) say.sound(z.k === 'ice' ? 'bell' : 'fire');
        if (inside(z, G.x, G.y, z.k === 'ice' ? 5 : 0)) { hurt(z.d * bite(G.t), z.by); if (G.mode !== 'play') return; }
    }
}
/* n번에 나누어 gap초마다 씀. go(e, a, i, by): a 나에게 가는 쪽, i 몇째 */
const VOLLEY = {
    /* 날개 가루: 부채꼴 세 겹. 겹마다 벌어진 틈이 다른 데 있음 */
    queen: { n: 3, gap: .62, go(e, a, i, by) { e.gap = i ? clamp(e.gap + pick([-3, 3]), 3, 9) : pick([4, 8]); for (let j = 0; j < 13; j++) if (Math.abs(j - e.gap) > 1) blot(e.x, e.y, a + (j - 6) * .18, 120, 10, by); say.sound('swish'); } },
    /* 불 고리: 퍼져 나가고 한쪽이 끊겨 있음 */
    candle: { n: 2, gap: 1.25, go(e, a, i, by) { const o = a + rnd(.35, 1) * pick([-1, 1]); for (let j = 0; j < 34; j++) { const b = j / 34 * TAU; if (Math.abs(Math.atan2(Math.sin(b - o), Math.cos(b - o))) > .44) blot(e.x, e.y - 10, b, 106, 10, by, 'blue'); } say.sound('fire'); } },
    /* 먹물 팔: 두 줄로 차례차례 솟음. 줄이 나 있는 자리를 벗어나면 됨 */
    boss: {
        n: 2, gap: 1.5,
        go(e, a, i, by) {
            const c = Math.cos(a), s = Math.sin(a), far = hyp(G.x - e.x, G.y - e.y) + 130, turned = i ? -1 : 1;
            for (const side of [-1, 1]) for (let j = 1; j <= 8; j++) { const p = far * j / 8, q = side * turned * (92 - 116 * j / 8); trap(e.x + c * p - s * q, e.y + s * p + c * q, 33, .7 + j * .1, 15, by, 'arm'); }
            say.sound('warn');
        },
    },
    /* 얼음 기둥: 나를 둘러싸고 한쪽만 열려 있음. 잠시 뒤 안쪽이 터짐 */
    snowman: {
        n: 1, gap: .6,
        go(e, a, i, by) {
            const o = rnd(TAU), x = G.x, y = G.y;
            for (let j = 0; j < 14; j++) { const b = o + j / 14 * TAU; if (j > 2) zone('ice', x + Math.cos(b) * 124, y + Math.sin(b) * 124, 21, .8, 2.3, 13, by); }
            trap(x, y, 96, 2.3, 17, by, 'frost');
            say.sound('warn');
        },
    },
    /* 달아오른 바닥: 한 줄 걸러 뜨겁고, 다음에는 뒤바뀜 */
    presser: {
        n: 2, gap: 2.1,
        go(e, a, i, by) {
            const W = 84;
            if (!i) { e.gx = G.x; e.gy = G.y; e.tall = Math.random() < .5; }
            for (let k = -9; k <= 9; k++) if ((k + i & 1) === 0) zone('row', e.gx + k * W, e.gy + k * W, W / 2 - 5, 1.15, .8, 14, by, e.tall);
            say.sound('warn');
        },
    },
    /* 분신 둘과 함께 둘러싸고 차례로 여우불을 쏨. 분신은 닿아도 맞혀도 아무 일 없음 */
    fox: { n: 6, gap: .72, go(e, a, i, by) { const [x, y] = i % 3 ? shades(e)[i % 3 - 1] : [e.x, e.y], b = Math.atan2(G.y - y, G.x - x); for (let j = 0; j < 4; j++) blot(x, y, b + (j - 1.5) * .4, 112, 10, by, 'wisp'); say.sound('fire'); } },
};
/* 구미호의 분신 자리: 나를 가운데 두고 진짜와 삼각형을 이룸 */
const shades = e => [1, 2].map(k => { const a = Math.atan2(e.y - G.y, e.x - G.x) + k * TAU / 3, r = hyp(e.x - G.x, e.y - G.y); return [G.x + Math.cos(a) * r, G.y + Math.sin(a) * r]; });
/* 다음 행동을 고를 때: 둘째 모습이면 세 번에 한 번 새 공격을 시작함 */
function special(e) {
    if (!e.two || e.act++ % 3) return false;
    e.st = 4;
    e.num = 0;
    e.life = .45;     // 잠깐 멈춰 서서 알림
    say.sound('big');
    return true;
}
function casting(e, dt, dx, dy) {
    const C = VOLLEY[e.k];
    mvx = mvy = 0;
    if (e.k === 'fox') {     // 나를 돌며 다가섬
        const a = Math.atan2(-dy, -dx) + .5 * dt, k = Math.min(1, dt * 4);
        e.x += (G.x + Math.cos(a) * 185 - e.x) * k;
        e.y += (G.y + Math.sin(a) * 185 - e.y) * k;
    }
    if ((e.life -= dt) > 0) return;
    if (e.num >= C.n) { e.st = 0; e.tm = 1.1; return; }
    C.go(e, Math.atan2(dy, dx), e.num++, SECOND[e.k].n);
    e.life = C.gap;
}

/* ───────── 끝없는 밤 ───────── */
const GRIM = 1.28;     // 1분마다 이만큼씩 곱해 단단해지고 아파짐 (시간이 갈수록 단단해지는 tough에 더해. 아무리 세져도 언젠가는 쓰러지게)
const beyond = () => Math.max(0, G.t - RUN);     // 새벽을 넘겨 버틴 시간
const grim = () => G.endless ? GRIM ** Math.floor(beyond() / 60) : 1;
/* 2분마다 되풀이하는 일 (모양은 EVENTS와 같음). lord: 보스가 둘째 모습으로 깨어남 */
const ROUND = 120, HOURS = [[5, 'lord'], [26, 'bats', 30], [38, 'gift', 'tea'], [50, 'golem'], [62, 'ring', 40], [74, 'gift', 'magnet'], [84, 'bats', 34], [94, 'golem'], [104, 'gift', 'tea'], [113, 'gift', 'eraser']];
/* 새벽을 맞은 판을 그대로 이어 감 */
function onward() {
    Object.assign(G, { endless: true, mode: 'play', end: 0, base: G.gold, rounds: 0, ee: 0, boss: null, quest: null, late: null, door: false, curse: 0, inv: 2.5, sp: 1.2, by: '' });
    foes.clear();
    quell();
    G.hp = G.m.max;
    say.toast('끝없는 밤: 쓰러질 때까지 버텨요');
}
function nightfall(dt) {
    const s = beyond(), at = n => Math.floor(n / HOURS.length) * ROUND + HOURS[n % HOURS.length][0];
    if (s >= 60 && Math.floor(s / 60) > Math.floor((s - dt) / 60)) say.toast(`끝없는 밤 ${Math.floor(s / 60)}분: 적이 더 세졌어요`);
    while (s >= at(G.ee)) { const e = HOURS[G.ee++ % HOURS.length]; if (e[1] === 'lord') enthrone(); else happen(e); }
}
/* 처음 세 번은 하나씩, 그다음부터는 둘씩. 앞의 보스가 남아 있어도 물러가지 않음 */
function enthrone() {
    const i = G.rounds++, three = ['queen', 'candle', STAGES[G.stage].boss], who = i < 3 ? [three[i]] : [three[i % 3], three[(i + 1) % 3]];
    who.forEach((k, n) => {
        const e = wake(k, 0, { join: true, quiet: true });
        if (!e) return;
        e.two = 1;
        e.hp = e.mh = 26000 * (1 + i * .35) * STAGES[G.stage].hard * (deeper(1) ? 1.25 : 1) / who.length ** .5;
        e.x += who.length > 1 ? (n ? 110 : -110) : 0;
    });
    const S = who.map(k => SECOND[k]);
    say.sound('boss');
    present(`끝없는 밤, ${i + 1}번째 보스`, S.length > 1 ? `${josa(S[0].n, '과', '와')} ${S[1].n}` : S[0].n, S.length > 1 ? '둘이 함께 깨어났어요' : S[0].tip, S.map(s => s.art), false);
}
/* 이어서 버티는 동안 모은 금화 (10분까지의 것은 이미 받음) */
const spoils = () => Math.max(0, Math.round((G.gold - G.base + Math.floor(beyond() / 6) * G.m.gold) * (100 + G.deep * PAY) / 100));

/* ───────── 담아 두기 ───────── */
function packDeep() {
    return {
        deep: G.deep, kit: [...G.kit], rice: G.rice,
        lords: lords().map(e => [e.k, Math.round(e.hp), Math.round(e.mh), e.two ? 1 : 0]),
        ...(G.endless ? { endless: 1, base: near1(G.base), rounds: G.rounds, ee: G.ee } : {}),
    };
}
/* 깊은 밤이 생기기 전에 담은 판에는 이 칸들이 없음. 깨진 값이면 false */
function unpackDeep(s) {
    const { deep = 0, kit = [], rice = 0, endless = 0, base = 0, rounds = 0, ee = 0 } = s;
    if (!Number.isInteger(deep) || !DEEP[deep] || !Array.isArray(kit) || kit.length > KITS || kit.some(k => !Object.hasOwn(KIT, k)) || [base, rounds, ee].some(v => !Number.isFinite(v))) return false;
    if (s.lords && (!Array.isArray(s.lords) || s.lords.some(l => !Array.isArray(l) || !Object.hasOwn(SECOND, l[0]) || !(l[1] > 0) || !(l[2] > 0)))) return false;
    Object.assign(G, { deep, kit: [...kit], rice, endless: !!endless, base, rounds, ee });
    return true;
}
/* 남은 보스를 되살림. 예전에 담은 판은 하나뿐이고 [이름, 체력]만 있음 */
function recall(s) {
    const list = s.lords || (s.boss ? [[s.boss[0], s.boss[1], 0, 0]] : []);
    list.forEach(([k, hp, mh, two], i) => {
        const e = wake(k, hp, { join: i > 0, quiet: true });
        if (!e) return;
        if (mh) e.mh = mh;
        e.two = two;
        e.x = G.x + (list.length > 1 ? (i ? 120 : -120) : 0);
        e.y = G.y - 230;
    });
}
