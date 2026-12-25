// 까치네 과일청: 규칙 (화면·저장은 kkachi.js, 소리는 kkachi-sound.js, 그림은 kkachi-art.js, 그리기는 kkachi-draw.js)
// - 병 안쪽은 가로 0~W, 세로 0(테두리)~H(바닥). 화면과 상관없이 1/60초씩 똑같이 나아가서, 씨앗과 떨어뜨린 자리가 같으면 어느 기기에서나 결과가 같음
// - 화면이 없어도 돌아감: tests/sim_kkachi.py가 이 파일만 불러 저절로 여러 판을 해 봄
// - 과일 이름·점수·병 크기는 서버(app/kkachi.py)에도 있음. 바꾸면 함께 바꾸기
'use strict';

const W = 400, H = 520, CORNER = 64;
/* 작은 것부터 */
const FRUIT = [['앵두', 15], ['블루베리', 20], ['딸기', 26], ['귤', 32], ['자두', 38], ['사과', 45.5], ['배', 53.5], ['복숭아', 62], ['참외', 72], ['멜론', 83], ['수박', 96]].map(([n, r]) => ({ n, r }));
const TOP = FRUIT.length - 1;
const ODDS = [26, 24, 20, 17, 13];       // 까치가 물어 오는 것은 작은 다섯 가지. 나올 비율
const worth = l => l * (l + 1) / 2;     // l번째 과일을 만들면 받는 점수: 1, 3, 6, 10, … 55
const PUNCH = 100;                      // 수박 두 통이 만나 화채가 되면
const extra = n => 5 * (n - 1);         // 한 번 떨어뜨려 n번째로 이어서 합쳐지면 더 받는 점수: 0, 5, 10, 15, …
const LIMIT = 3;                        // 테두리 위로 넘친 채 이만큼(초) 지나면 끝
const REST = .5;                        // 다음 과일을 떨어뜨리기까지
const SHAKES = 2;                       // 새 병을 열 때 병을 흔들 수 있는 횟수
const GAUGE = 20;                       // 연달아 합쳐 게이지를 이만큼 채우면 흔들기 한 번을 더 받음
const STOCK = 3;                        // 흔들기를 모아 둘 수 있는 횟수. 꽉 찼으면 게이지는 가득 찬 채로 기다렸다가 하나를 쓰면 바로 채워 줌
const honey = n => n - 1;               // 이어서 n번째로 합쳐지면 차는 칸: 0, 1, 2, 3, …
const STIR = 2.5;                       // 병을 흔들고 이만큼(초)은 합쳐져도 게이지가 차지 않음 (흔들기로 흔들기를 버는 일이 끝없이 이어지지 않게)

const DT = 1 / 60, SUB = 8, h = DT / SUB;
const GRAV = 2000, GRIP = .3, BOUNCE = .16, SLOW = .2, ROLL = 1.5, HEFT = 1.5;      // 떨어지는 힘, 문지르는 힘, 튀는 정도, 느려지는 정도, 구름이 멎는 정도, 클수록 무거운 정도
const GROW = .13, LOCK = .14;           // 합쳐진 과일이 다 커지는 시간, 다시 합쳐질 수 있기까지 (연달아 합쳐지는 것이 눈에 보이게)
/* 겹친 만큼을 부드럽게 밀어내는 정도 (단단한 용수철) */
const OM = Math.PI * 2 * 60, A1 = 20 + h * OM, A2 = h * OM * A1, SOFT = 1 / (1 + A2), FIRM = A2 * SOFT, BIAS = OM / A1, PUSH = 500;

/* 이 판: mode play·over, seed 난수 씨앗, t 지난 시간, score 점수, bonus 그중 이어서 받은 덤, wait 다음 과일까지, drops 떨어뜨린 수, merges 합친 수,
   chain 지금 이어진 수, long 가장 길게 이은 수, big 만든 가장 큰 과일, punch 화채, shakes 남은 흔들기, gauge 게이지에 찬 칸, stir 이때까지는 게이지가 차지 않음, shake 흔들리는 중, danger 넘친 채 지난 시간, made 과일마다 만든 수, now·next 물고 있는 것과 다음 것 */
const G = { mode: 'home' };
let fs = [];                 // 병 안의 과일 {id, l 종류, x, y, a 각도, vx, vy, w 도는 빠르기, r 지금 반지름, R 다 컸을 때, t 나이, o 넘친 채 지난 시간}
let cs = [], pairs = new Map(), tick = 0;     // 닿은 곳, 짝마다 하나씩 두고 다시 쓰는 것, 걸음 번호
let events = [];             // 이번 걸음에 일어난 일 (그림과 소리가 씀)

function dice() {            // 0~1 난수. 씨앗을 판에 담아 두어 이어서 해도 순서가 같음
    G.seed = G.seed + 0x6D2B79F5 | 0;
    let t = Math.imul(G.seed ^ G.seed >>> 15, 1 | G.seed);
    t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
    return ((t ^ t >>> 14) >>> 0) / 4294967296;
}
function draw1() {
    let k = dice() * ODDS.reduce((a, b) => a + b), l = 0;
    while (l < ODDS.length - 1 && (k -= ODDS[l]) >= 0) l++;
    return l;
}
function weigh(f, r) { f.r = r; f.im = 1000 / r ** HEFT; f.ii = 2 * f.im / (r * r); }
function add(l, x, y, r = FRUIT[l].r) {
    const f = { id: ++G.id, l, x, y, a: 0, vx: 0, vy: 0, w: 0, r, R: FRUIT[l].r, r0: r, t: 0, o: 0, born: false, hit: 0 };
    weigh(f, r);
    fs.push(f);
    return f;
}
function reset(seed) {
    Object.assign(G, { mode: 'play', seed: seed | 0, id: 0, t: 0, score: 0, bonus: 0, wait: 0, drops: 0, merges: 0, chain: 0, chainAt: -9, long: 0, big: 0, punch: 0, shakes: SHAKES, gauge: 0, stir: 0, shake: 0, danger: 0, made: Array(TOP + 1).fill(0) });
    fs = [];
    cs = [];
    pairs.clear();
    events = [];
    G.now = draw1();
    G.next = draw1();
}
const inside = (x, l) => Math.min(W - FRUIT[l].r - .5, Math.max(FRUIT[l].r + .5, x));
/* 물고 있던 과일을 놓음 */
function drop(x) {
    if (G.mode !== 'play' || G.wait > 0) return null;
    const l = G.now, f = add(l, inside(x + (dice() - .5) * .6, l), -16 - FRUIT[l].r);
    f.vy = 260;
    f.a = (dice() - .5) * .5;
    G.wait = REST;
    G.drops++;
    G.now = G.next;
    G.next = draw1();
    G.chain = 0;
    return f;
}
function shake() {
    if (G.mode !== 'play' || !G.shakes || G.shake > 0) return false;
    G.shakes--;
    G.shake = .9;
    G.stir = G.t + STIR;
    return true;
}
/* 게이지가 가득 찼으면 흔들기 하나로 바꿈. 남은 칸은 다음으로 넘어감 */
function refill() {
    if (G.gauge < GAUGE || G.shakes >= STOCK) return;
    G.gauge -= GAUGE;
    G.shakes++;
    events.push({ e: 'earn' });
}

/* ── 부딪힘 ── a가 없으면 병(0 왼쪽 벽, 1 오른쪽 벽, 2 바닥, 3·4 둥근 모서리). (nx, ny)는 b가 밀려나는 쪽, s는 벌어진 틈 */
function place(c) {
    const a = c.a, b = c.b;
    if (a) {
        const dx = b.x - a.x, dy = b.y - a.y, d = Math.sqrt(dx * dx + dy * dy) || 1e-6;
        c.nx = dx / d; c.ny = dy / d; c.s = d - a.r - b.r;
    } else if (c.k === 0) c.s = b.x - b.r;
    else if (c.k === 1) c.s = W - b.x - b.r;
    else if (c.k === 2) c.s = H - b.y - b.r;
    else {
        const cx = c.k === 3 ? CORNER : W - CORNER, dx = cx - b.x, dy = H - CORNER - b.y;
        if ((c.k === 3 ? dx : -dx) <= 0 || dy >= 0) { c.s = 1e3; return; }
        const d = Math.sqrt(dx * dx + dy * dy) || 1e-6;
        c.nx = dx / d; c.ny = dy / d; c.s = CORNER - b.r - d;
    }
}
function push(c, jn, jt) {
    const { a, b, nx, ny } = c, x = jn * nx - jt * ny, y = jn * ny + jt * nx;
    b.vx += x * b.im; b.vy += y * b.im; b.w -= jt * b.ii * b.r;
    if (a) { a.vx -= x * a.im; a.vy -= y * a.im; a.w -= jt * a.ii * a.r; }
}
function solve(c, firm) {
    const { a, b, nx, ny } = c;
    let vx = b.vx, vy = b.vy, spin = b.w * b.r;
    if (a) { vx -= a.vx; vy -= a.vy; spin += a.w * a.r; }
    /* 문지르는 힘 */
    const most = GRIP * c.jn, jt = Math.min(most, Math.max(-most, c.jt - c.mt * (vy * nx - vx * ny - spin)));
    push(c, 0, jt - c.jt);
    c.jt = jt;
    /* 미는 힘 */
    vx = b.vx; vy = b.vy;
    if (a) { vx -= a.vx; vy -= a.vy; }
    let bias = 0, k = 1, soft = 0;
    if (c.s > 0) bias = c.s / h;
    else if (firm) { bias = Math.max(BIAS * c.s, -PUSH); k = FIRM; soft = SOFT; }
    const jn = Math.max(0, c.jn - c.mn * k * (vx * nx + vy * ny + bias) - soft * c.jn);
    push(c, jn - c.jn, 0);
    c.jn = jn;
    if (jn > c.top) c.top = jn;
}
const WALL = [[1, 0], [-1, 0], [0, -1], [0, 0], [0, 0]];
/* 닿을 만큼 가까운 짝. 한 번 만든 것은 떨어질 때까지 다시 써서, 지난번에 밀던 힘부터 이어 가 쌓인 과일이 떨지 않음 */
function touch(a, b, k) {
    const key = a ? a.id * 65536 + b.id : -(b.id * 8 + k + 1);
    let c = pairs.get(key);
    if (!c) { pairs.set(key, c = { key, a, b, k, nx: a ? 0 : WALL[k][0], ny: a ? 0 : WALL[k][1], s: 0, jn: 0, jt: 0, mn: 0, mt: 0, v0: 0, top: 0, fresh: true, on: 0 }); }
    c.fresh = !c.jn;
    c.top = 0;
    c.on = tick;
    place(c);
    c.mn = 1 / (b.im + (a ? a.im : 0));
    c.mt = 1 / (b.im + b.r * b.r * b.ii + (a ? a.im + a.r * a.r * a.ii : 0));
    c.v0 = (b.vx - (a ? a.vx : 0)) * c.nx + (b.vy - (a ? a.vy : 0)) * c.ny;
    cs.push(c);
}
function collide() {
    cs.length = 0;
    tick++;
    for (let i = 0; i < fs.length; i++) {
        const b = fs[i];
        b.far = 3 + (Math.abs(b.vx) + Math.abs(b.vy)) * DT;
        for (let j = 0; j < i; j++) {
            const a = fs[j], dx = b.x - a.x, dy = b.y - a.y, d = a.r + b.r + b.far + a.far;
            if (dx * dx + dy * dy < d * d) { if (a.id < b.id) touch(a, b, 0); else touch(b, a, 0); }
        }
    }
    for (const f of fs) {     // 병은 나중에 풀어서 벽이 이기게
        if (f.x - f.r < f.far) touch(null, f, 0);
        if (W - f.x - f.r < f.far) touch(null, f, 1);
        if (H - f.y - f.r < f.far) touch(null, f, 2);
        if (f.r < CORNER && f.y > H - CORNER - f.far) {
            if (f.x < CORNER + f.far) touch(null, f, 3);
            else if (f.x > W - CORNER - f.far) touch(null, f, 4);
        }
    }
    for (const c of pairs.values()) if (c.on !== tick) pairs.delete(c.key);
}

/* 1/60초 나아감 */
function step() {
    events.length = 0;
    if (G.mode !== 'play') return;
    G.t += DT;
    if (G.wait > 0) G.wait -= DT;
    for (const f of fs) {
        f.t += DT;
        if (f.r < f.R) weigh(f, Math.min(f.R, f.r + (f.R - f.r0) * DT / GROW));
    }
    if (G.shake > 0) {     // 흔들기: 0.15초마다 좌우로 번갈아 밀고 조금씩 띄움
        const before = Math.ceil(G.shake / .15);
        G.shake -= DT;
        if (Math.ceil(G.shake / .15) !== before) {
            const way = before % 2 ? 1 : -1;
            for (const f of fs) { const k = 1.25 - f.R / 200; f.vx += way * (190 + 150 * dice()) * k; f.vy -= (170 + 200 * dice()) * k; f.w += (dice() - .5) * 8; }
        }
    }
    collide();
    for (let i = 0; i < SUB; i++) {
        const a = 1 / (1 + h * SLOW), b = 1 / (1 + h * ROLL);
        for (const f of fs) { f.vx *= a; f.vy = (f.vy + GRAV * h) * a; f.w *= b; }
        for (const c of cs) { place(c); if (c.jn || c.jt) push(c, c.jn, c.jt); }
        for (const c of cs) solve(c, true);
        for (const f of fs) { f.x += f.vx * h; f.y += f.vy * h; f.a += f.w * h; }
        for (const c of cs) { place(c); solve(c, false); }
    }
    for (const c of cs) {
        if (c.v0 > -130 || !c.top) continue;
        const { a, b } = c, v = (b.vx - (a ? a.vx : 0)) * c.nx + (b.vy - (a ? a.vy : 0)) * c.ny;
        const jn = Math.max(0, c.jn - c.mn * (v + BOUNCE * c.v0));
        push(c, jn - c.jn, 0);
        c.jn = jn;
        if (c.fresh) events.push({ e: 'hit', v: -c.v0, a, b, nx: c.nx, ny: c.ny });
    }
    merge();
    refill();
    watch();
}

/* 같은 과일끼리 닿으면 하나로 */
function merge() {
    const same = cs.filter(c => c.a && c.a.l === c.b.l && c.s < .6 && !(c.a.born && c.a.t < LOCK) && !(c.b.born && c.b.t < LOCK)).sort((p, q) => p.s - q.s || p.key - q.key);
    const gone = new Set();
    for (const { a, b } of same) {
        if (gone.has(a) || gone.has(b)) continue;
        gone.add(a).add(b);
        const l = a.l + 1, x = (a.x + b.x) / 2, y = (a.y + b.y) / 2;
        let made = null;
        G.merges++;
        G.chain = G.t - G.chainAt < 1.1 && G.chain ? G.chain + 1 : 1;
        G.chainAt = G.t;
        G.long = Math.max(G.long, G.chain);
        const gain = (l > TOP ? PUNCH : worth(l)) + extra(G.chain);
        G.score += gain;
        G.bonus += extra(G.chain);
        const drip = G.t < G.stir ? 0 : Math.min(honey(G.chain), G.shakes < STOCK ? 99 : Math.max(0, GAUGE - G.gauge));     // 이번에 게이지로 들어간 칸
        G.gauge += drip;
        if (l > TOP) G.punch++;
        else {
            const f = add(l, x, y, a.R);
            Object.assign(f, { born: true, a: (a.a + b.a) / 2, vx: (a.vx + b.vx) / 2, vy: (a.vy + b.vy) / 2, w: (a.w + b.w) / 2 });
            f.r0 = a.R;
            G.made[l]++;
            G.big = Math.max(G.big, l);
            made = f;
        }
        events.push({ e: 'merge', l, x, y, gain, chain: G.chain, drip, a, b, f: made });
    }
    if (gone.size) fs = fs.filter(f => !gone.has(f));
}

/* 테두리 위로 넘쳤는지 */
const spilt = f => f.y - f.r < -1;
function watch() {
    let most = 0;
    for (const f of fs) {
        const out = spilt(f) && f.t > .7 && G.shake <= 0;
        f.o = out ? f.o + DT : Math.max(0, f.o - DT * 3);
        if (f.o > most) most = f.o;
    }
    G.danger = most;
    if (most >= LIMIT) { G.mode = 'over'; events.push({ e: 'over' }); }
}

/* x에서 떨어뜨리면 처음 닿을 자리 (안내선) */
function landing(x, l) {
    const r = FRUIT[l].r;
    let y = H - r, on = null;
    for (const [cx, side] of [[CORNER, x < CORNER], [W - CORNER, x > W - CORNER]]) if (side && r < CORNER) y = Math.min(y, H - CORNER + Math.sqrt(Math.max(0, (CORNER - r) ** 2 - (x - cx) ** 2)));
    for (const f of fs) {
        const dx = f.x - x, d = r + f.r;
        if (Math.abs(dx) >= d) continue;
        const at = f.y - Math.sqrt(d * d - dx * dx);
        if (at < y && f.y > -r) { y = at; on = f; }
    }
    return { y, on };
}

/* 하던 병 담기·되살리기 */
const KEEP = ['seed', 't', 'score', 'bonus', 'now', 'next', 'drops', 'merges', 'long', 'big', 'punch', 'shakes', 'gauge', 'made'];
const MOST = 120;                       // 담아 둘 수 있는 과일 수 (병에는 많아야 예순쯤 들어감)
const tidy = v => Math.round(v * 100) / 100;
function pack() {
    return { v: 1, ...Object.fromEntries(KEEP.map(k => [k, G[k]])), t: tidy(G.t), f: fs.slice(0, MOST).map(f => [f.l, f.x, f.y, f.a % (Math.PI * 2), f.vx, f.vy, f.w, f.o].map(tidy)) };
}
/* 담아 둔 것이 이 규칙으로 열 수 있는 모양인지. 게이지가 생기기 전(2026-12-25)에 담던 병에는 gauge가 없음 */
function fits(d) {
    const ok = v => typeof v === 'number' && isFinite(v);
    return !!d && d.v === 1 && KEEP.every(k => k === 'made' || ok(d[k]) || k === 'gauge' && d[k] === undefined) && d.now in ODDS && d.next in ODDS && Array.isArray(d.made) && d.made.length === TOP + 1 && d.made.every(ok)
        && Array.isArray(d.f) && d.f.length <= MOST && d.f.every(f => Array.isArray(f) && f.length === 8 && f.every(ok) && f[0] in FRUIT && f[1] > -1 && f[1] < W + 1 && f[2] < H + 1);
}
function unpack(d) {
    if (!fits(d)) return false;
    reset(d.seed);
    for (const k of KEEP) G[k] = Array.isArray(d[k]) ? [...d[k]] : d[k] ?? 0;
    for (const [l, x, y, a, vx, vy, w, o] of d.f) Object.assign(add(l, x, y), { a, vx, vy, w, o, t: 1 });
    return true;
}

/* 끝난 병의 결과 (서버로 보냄). 점수는 서버가 made·punch·bonus로 다시 셈함. jar: 테두리 아래에 남은 과일 [종류, x, y, 각도] */
function result() {
    return {
        score: G.score, made: [...G.made], punch: G.punch, bonus: G.bonus, long: G.long, big: Math.max(G.big, ...fs.map(f => f.l)), drops: G.drops, secs: Math.round(G.t),
        jar: fs.filter(f => !spilt(f)).map(f => [f.l, Math.round(f.x), Math.round(f.y), Math.round(f.a % (Math.PI * 2) * 10) / 10]),
    };
}
