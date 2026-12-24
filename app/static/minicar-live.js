// 거실 그랑프리 함께 달리기: 방에 들어가 소식을 받고(SSE), 내 차의 자리를 보내고, 다른 사람의 차가 지금 있을 자리를 셈함. 화면은 minicar.js, 서버는 minicar_live.py
// - 차는 저마다 자기 기기에서 몲. 소식은 늘 조금 늦게 오므로, 받은 자리에서 그 뒤로 흐른 시간만큼 길을 따라 앞으로 내다봄
import { HW, N, clamp, lerp, wrap } from '/minicar-tracks.js';

const API = '/api/games/minicar', { min, max, abs, hypot, exp, round, sin, cos } = Math;
const SEND = .125;      // 초, 자리를 보내는 사이
const AHEAD = .6;       // 초, 이보다 오래된 자리는 더 내다보지 않음
const QUIET = 1.6;      // 초, 이만큼 소식이 없으면 흐리게 하고 부딪히지 않음
const cid = Array.from(crypto.getRandomValues(new Uint8Array(10)), b => b.toString(36)).join('').slice(0, 16);      // 이 창의 이름 (다시 이을 때 알아봄)
const post = (path, body, more) => fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), ...more });

/* 달리는 동안 고르는 말. 수를 바꾸면 minicar_live.py의 WORDS도 함께 */
export const WORDS = ['빨리 와!', '기다려!', '잘한다!', '아깝다!', '미안!', '비켜 줘!'];
const LOG = 50;         // 기억하는 지난 대화. 수를 바꾸면 minicar_live.py의 LOG도 함께
let es = null, key = '', wait = 0, seq = 0, flying = 0;
const keep = line => { live.log = [...live.log, line].slice(-LOG); live.on.log(); };
export const live = {
    me: 0, room: null, down: false,      // room: 서버가 준 방의 모습 {id, track, members, race}. 들어와 있지 않으면 null
    log: [],                             // 이 방의 지난 대화 [{n 차례, id, name, say} · {n, track} 달리기 시작 · {n, won, name} 그 판의 1등]
    on: { room() {}, start() {}, move() {}, say() {}, log() {}, gone() {} },
    /* 함께 달릴 사람을 기다리는 방들 */
    async waiting() { const res = await fetch(`${API}?rooms=1`, { cache: 'no-cache', signal: AbortSignal.timeout?.(6000) }); return res.ok ? (await res.json()).rooms : []; },
    /* 방에 들어감. id가 없으면 기다리는 방으로, 그런 방도 없으면 track으로 새 방을 엶 */
    async enter(id, track) {
        live.leave(); const res = await post(`${API}/live`, { action: 'gather', room: id || null, track }), data = await res.json();
        if (!res.ok) throw Object.assign(new Error((data.message || '').replace(/^❌ /, '')), { status: res.status });
        await new Promise((ok, no) => {
            const s = es = new EventSource(`${API}/live?room=${encodeURIComponent(data.room)}&cid=${cid}`), hear = (name, act) => s.addEventListener(name, e => { if (es === s) act(JSON.parse(e.data)); });
            const late = setTimeout(() => { if (es === s && !live.room) { live.shut(); no(new Error('')); } }, 9000);
            hear('hello', h => { clearTimeout(late); live.me = h.me; key = h.key; live.room = h.room; live.log = h.log; live.down = false; ok(); live.on.room(); live.on.log(); });
            hear('room', r => { live.room = r; live.on.room(); });
            hear('start', r => { seq = 0; live.on.start(r); });
            hear('m', m => live.on.move(m));
            hear('say', s => { keep(s); live.on.say(s); });
            hear('mark', keep);
            hear('bye', () => { live.shut(); live.on.gone('다른 창에서 함께 달리기를 열었어요'); });
            s.onerror = () => { if (es !== s) return; live.down = true; if (s.readyState === EventSource.CLOSED) { clearTimeout(late); const was = live.room; live.shut(); if (was) live.on.gone('방과 연결이 끊어졌어요'); else no(new Error('')); } else if (live.room) live.on.room(); };
        });
    },
    shut() { es?.close(); es = null; key = ''; live.room = null; live.log = []; live.down = false; },
    leave() { if (key) post(`${API}/live`, { k: key, leave: 1 }, { keepalive: true }).catch(() => { /* 연결이 끊기면 서버가 알아챔 */ }); live.shut(); },
    /* 방에 알림: {ready} · {track} · {done, ms} · {quit} */
    async tell(body) { if (!key) return; try { const res = await post(`${API}/live`, { k: key, ...body }); if (!res.ok) throw new Error(((await res.json()).message || '').replace(/^❌ /, '')); return true; } catch (e) { return false; } },
    /* 방에 모인 사람 모두에게 말함: 글, 또는 고른 말(WORDS)의 번호. 보냈으면 빈 글, 못 보냈으면 그 까닭 */
    async say(what) {
        if (!key) return '방과 연결이 끊어졌어요';
        try { const res = await post(`${API}/live`, { k: key, say: what }); return res.ok ? '' : ((await res.json()).message || '보내지 못했어요').replace(/^❌ /, ''); } catch (e) { return '연결되지 않아 보내지 못했어요'; }
    },
    /* 달리는 동안 내 차의 자리를 1초에 여덟 번. 앞에 보낸 것이 밀려 있으면 이번은 건너뜀 */
    send(dt, c, t) {
        if (!key || (wait -= dt) > 0 || flying > 2) return; wait = SEND; flying++;
        const k = v => round(v * 1000), m = [++seq, k(t), k(c.x), k(c.z), k(c.y), k(wrap(c.h)), k(c.vx), k(c.vz), k(c.air > 0 ? c.vy : 0), c.prog, k(c.v - c.back), k(c.steer), (c.air > 0 ? 1 : 0) | (c.drift ? 2 : 0) | (c.boost > 0 ? 4 : 0)];
        post(`${API}/live`, { k: key, m }).catch(() => { /* 다음 것을 보냄 */ }).finally(() => { flying--; });
    },
};

/* ───────── 다른 사람의 차 ───────── */
/* 받은 자리를 차 g에 적어 둠 */
export function heard(g, T, [, n, t, x, z, y, h, vx, vz, vy, prog, v, steer, flags]) {
    if (g.m && n <= g.m.n) return; const p = T.at(T.START + prog), X = x / 1000, Z = z / 1000;
    g.m = { n, t: t / 1000, x: X, z: Z, y: y / 1000, h: h / 1000, vx: vx / 1000, vz: vz / 1000, vy: vy / 1000, v: v / 1000, steer: steer / 1000, air: flags & 1, drift: flags & 2, boost: flags & 4, at: performance.now(),
        s: T.START + prog + ((X - p.x) * p.tx + (Z - p.z) * p.tz) / T.seg, side: (X - p.x) * p.tz - (Z - p.z) * p.tx, along: (vx * p.tx + vz * p.tz) / 1000, h0: p.h }; g.fresh = true;
}
const way = (T, s) => { const i = Math.floor(s), f = s - i, p = T.at(i), q = T.at(i + 1); return { x: lerp(p.x, q.x, f), z: lerp(p.z, q.z, f), tx: lerp(p.tx, q.tx, f), tz: lerp(p.tz, q.tz, f), h: p.h + wrap(q.h - p.h) * f }; };
/* 그 차가 지금(내 시계로 t초) 있을 자리로 옮김. 새 소식과 어긋난 만큼은 조금씩 좁혀 튀지 않게 */
export function follow(g, T, dt, t) {
    const m = g.m; if (!m) return; const old = (performance.now() - m.at) / 1000, age = clamp(max(t - m.t, old), 0, AHEAD); g.quiet = old > QUIET;
    let x, z, h; const s = m.s + m.along * age / T.seg;
    if (abs(m.side) < HW * 1.5 && m.along > .3) { const p = way(T, s); x = p.x + p.tz * m.side; z = p.z - p.tx * m.side; h = m.h + wrap(p.h - m.h0); }      // 길 위에서는 굽은 길을 따라
    else { x = m.x + m.vx * age; z = m.z + m.vz * age; h = m.h; }
    if (g.fresh) { g.fresh = false; g.ex = g.x - x; g.ez = g.z - z; g.eh = wrap(g.h - h); if (hypot(g.ex, g.ez) > .8) g.ex = g.ez = g.eh = 0; }
    const k = exp(-dt * 7); g.ex *= k; g.ez *= k; g.eh *= k; const X = g.x, Z = g.z; g.x = x + g.ex; g.z = z + g.ez; g.h = h + g.eh; g.s = s;
    if (dt) { g.vx = clamp((g.x - X) / dt, -4, 4); g.vz = clamp((g.z - Z) / dt, -4, 4); }
    const floor = T.floorY(g.x, g.z), y = m.air ? max(floor, m.y + m.vy * age - 3.04 * age * age) : floor, near = 1 - exp(-dt * 18), fx = sin(g.h) * .06, fz = cos(g.h) * .06;
    g.y = max(floor, lerp(g.y, y, near)); const up = g.y > floor + .006; g.v = m.v; g.steer = lerp(g.steer || 0, m.steer, near); g.drift = m.drift; g.boost = m.boost; g.air = up;
    g.tilt = lerp(g.tilt || 0, up ? clamp(-m.vy * .28, -.35, .3) : -Math.atan2(T.floorY(g.x + fx, g.z + fz) - T.floorY(g.x - fx, g.z - fz), .12), near);
}
/* 내 차 c가 다른 사람의 차 g와 닿았으면 [밀려날 방향 x, z, 깊이]. 차가 길쭉하므로 앞뒤 두 동그라미로 봄 */
export function touch(c, g, R = .092, L = .04) {
    if (hypot(c.x - g.x, c.z - g.z) > R + L * 2 || abs(c.y - g.y) > .07) return null; let best = null;
    for (const i of [-L, L]) for (const j of [-L, L]) { const dx = c.x + sin(c.h) * i - g.x - sin(g.h) * j, dz = c.z + cos(c.h) * i - g.z - cos(g.h) * j, d = hypot(dx, dz), m = R - d; if (m > 0 && (!best || m > best[2])) best = d > 1e-4 ? [dx / d, dz / d, m] : [cos(c.h), -sin(c.h), m]; }
    return best;
}
