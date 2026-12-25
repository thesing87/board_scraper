// 배낭 기사: 살아 움직이는 것들(주인공 셋, 괴물 일곱, 대장 셋)을 그리기. 3D로 만들어 다섯 방향에서 찍은 그림을 한 장씩 넘김
// - 그림 묶음은 캐릭터마다 따로라서 쓸 때 받고, 지역이 바뀌면 지난 괴물은 놓아줌. 자리표(CAST)는 bagknight-reel.js
'use strict';
/* ───────── 방향 ───────── 화면에서의 각도(0 오른쪽, 90도 아래) → [찍은 방향, 뒤집기]. 찍은 방향은 0 앞(아래), 45, 90 오른쪽, 135, 180 뒤(위) */
function wayOf(an) {
    const d = ((Math.round((90 - an * 180 / Math.PI) / 45) * 45) % 360 + 360) % 360;
    return d > 180 ? [360 - d, true] : [d, false];
}
const apart = (a, b) => Math.atan2(Math.sin(b - a), Math.cos(b - a));      // a에서 b로 돌 각도
/* 여덟 방향 가운데 하나로. 두 방향의 사이에서 왔다 갔다 하지 않게 조금 넘어가야 바꿈 */
const facing = (now, want) => now === undefined || Math.abs(apart(now, want)) > .52 ? Math.round(want / (TAU / 8)) * TAU / 8 : now;
const sideAn = right => right ? Math.PI / 4 : Math.PI * 3 / 4;

/* ───────── 그림 묶음 ───────── */
const REEL = {};
const cast = {
    ok: k => !!REEL[k] && !REEL[k].wait,
    get: f => fetch(`/bagknight/${f}.webp?v=${CAST.v}`).then(r => { if (!r.ok) throw Error(f); return r.blob(); }),
    /* 곧 쓸 것은 받아만 둠(브라우저가 간직함). 풀면 하나에 5~37MB라 이 방에 쓸 것만 풀어 둠 */
    warmed: new Set(),
    warm(l) {
        for (const k of l) if (!REEL[k] && !this.warmed.has(k)) { this.warmed.add(k); for (const f of CAST[k].f) this.get(f).catch(() => this.warmed.delete(k)); }
    },
    /* 받아서 바로 그릴 수 있게 풀어 둠. 두 번 실패하면 그림 없이(그림자만) 이어서 하고, 다음 방에서 다시 받음 */
    need(k) {
        if (REEL[k]) return;
        const q = REEL[k] = { wait: true, pic: [] };
        const get = f => this.get(f).then(b => createImageBitmap(b));
        Promise.all(CAST[k].f.map(f => get(f).catch(() => new Promise(ok => setTimeout(ok, 700)).then(() => get(f))).catch(() => null))).then(l => { q.pic = l; q.wait = false; q.bad = l.includes(null); });
    },
    /* 이것들만 남기고 놓아줌 */
    only(l) {
        for (const k in REEL) if (!REEL[k].wait && (REEL[k].bad || !l.includes(k))) { for (const m of REEL[k].pic) if (m) m.close(); delete REEL[k]; }
        for (const k of l) this.need(k);
    },
};
const highOf = k => CAST[k].h;

/* 한 장 찾기. act 동작, an 바라보는 각도, f 진행(0~1, 되풀이하는 동작은 넘쳐도 됨) → { q 자리, flip } */
function cel(k, act, an, f) {
    const C = CAST[k], [n, loop, dirs, at] = C.a[act], [d, turned] = wayOf(an), w = dirs.indexOf(d);
    const i = loop ? ((Math.floor(f * n) % n) + n) % n : clamp(Math.floor(f * n), 0, n - 1);
    return { q: C.t[at + Math.max(0, w) * n + i], flip: w < 0 ? Math.cos(an) < 0 : turned };      // 한 방향만 찍은 동작은 왼쪽·오른쪽만
}
let white = null;
/* 한 장 찍기. x, y는 발 자리. o: hold 손에 든 무기, aim 무기가 향할 화면의 각도, tail 무기가 지나온 각도들, fire 손에 든 불의 크기, white 흰빛, al 투명, z 크기, sx·sy 늘임, rs 실제 점 수 */
function shoot(c, k, { q, flip }, x, y, o = {}) {
    const C = CAST[k], s = C.s * (o.z || 1), [n, X, Y, W, H, fx0, fy0, hx0, hy0, an0, len, front] = q;
    let m = REEL[k] && REEL[k].pic[n], sx = X, sy = Y;
    if (!m) return;
    if (o.white) {      // 맞은 순간: 하얗게 칠한 한 장을 잠깐 만들어 씀
        if (!white || white.width < W || white.height < H) white = sheetOf(Math.max(W, white ? white.width : 0), Math.max(H, white ? white.height : 0));
        const p = white.getContext('2d');
        p.globalCompositeOperation = 'copy';
        p.drawImage(m, X, Y, W, H, 0, 0, W, H);
        p.globalCompositeOperation = 'source-atop';
        p.fillStyle = `rgba(255, 255, 255, ${o.white * .88})`;
        p.fillRect(0, 0, W, H);
        m = white;
        sx = sy = 0;
    }
    const body = () => c.drawImage(m, sx, sy, W, H, -fx0 * s, -fy0 * s, W * s, H * s), hx = (hx0 - fx0) * s, hy = (hy0 - fy0) * s;
    c.save();
    c.translate(x, y);
    if (o.al !== undefined) c.globalAlpha *= o.al;
    c.scale((flip ? -1 : 1) * (o.sx || 1), o.sy || 1);
    c.imageSmoothingQuality = 'high';
    if (!o.hold || hx0 === undefined) body();
    else {
        const L = o.aim === undefined ? Math.max(.55, len / 100) : 1, an = o.aim === undefined ? an0 / 100 : flip ? Math.PI - o.aim : o.aim;
        const arm = (a, al) => { c.save(); if (al) c.globalAlpha *= al; c.translate(hx, hy); c.rotate(a); c.scale(1, L); wield(c, o.hold, 0, 0, 0, o.rs); c.restore(); };
        const all = () => { (o.tail || []).forEach((t, i) => arm(t, .38 - i * .1)); arm(an); };
        if (!front) all();      // 몸 뒤로 간 무기는 몸에 가림
        body();
        if (front) {            // 무기를 얹은 다음 주먹만 다시 덧그려 쥔 것처럼 보임
            all();
            c.beginPath();
            c.arc(hx, hy, 3.4, 0, TAU);
            c.clip();
            body();
        }
    }
    if (o.fire) flame(c, hx, hy + 3, clock, FIRE, o.fire);
    c.restore();
}

/* ───────── 주인공 ───────── act: idle walk swing spin whirl aim thrust hurt cast jump slam down. f는 동작의 진행(0~1)이나 걸음 수(walk)·지난 시간(idle), face 바라보는 각도.
   o: go 움직이는 중의 걸음 수(달리면서 때림), aim 활을 겨눌 각도, land 막 구르고 난 뒤(1 → 0), white 흰빛, rs 실제 점 수 */
const STEP = 5.5;            // 이만큼 걸으면 달리기 한 바퀴
function hero(c, who, x, y, act = 'idle', f = 0, face = Math.PI / 4, hold = null, o = {}) {
    const land = o.land || 0, look = { hold, white: o.white, rs: o.rs, sx: 1 + land * .1, sy: 1 - land * .13 }, left = Math.cos(face) < 0;
    let k = act, u = f, an = face;
    if (act === 'walk') { k = 'run'; u = f / STEP; }
    else if (act === 'idle') { if (land > .4) { k = 'slam'; u = .5; } else u = f * .55; }
    else if (act === 'swing') k = o.go ? 'cutrun' : 'cut';
    else if (act === 'spin') { const q = clamp((f - .1) / .75, 0, 1); an = face + glide(q) * TAU; y -= Math.sin(q * Math.PI) * 7; }
    else if (act === 'whirl') { k = 'spin'; u = 0; }
    else if (act === 'aim' && o.go) { k = 'aimrun'; u = o.go / STEP; }
    else if (act === 'jump') y -= Math.sin(clamp(f, 0, 1) * 1.9) * 54;
    const C = cel(who, k, an, u);
    if (k === 'cut' || k === 'cutrun') { const n = CAST[who].a[k][0], i = Math.floor(f * n); if (i > 2 && i < n * .7) look.tail = [1, 2, 3].map(j => cel(who, k, an, (i - j * .6 + .5) / n).q[9] / 100); }
    if (hold && isBow(hold)) look.aim = act === 'aim' ? o.aim ?? face : left ? Math.PI - .5 : .5;      // 활은 겨누는 쪽으로
    if (k === 'down') look.hold = null;
    shoot(c, who, C, x, y, look);
}
/* 구르기: 한 바퀴 돎. ghost면 지나간 자리에 남는 그림자 */
const tumble = (c, who, x, y, f, face, ghost) => shoot(c, who, cel(who, 'roll', face, f), x, y - Math.sin(f * Math.PI) * 5, ghost ? { white: .55, al: ghost } : {});

/* ───────── 괴물 ───────── 지금 하는 짓(st)과 남은 시간(t) → [동작, 진행, 바라볼 각도(없으면 e.look), 손에 든 불] */
const past = (t, T) => clamp(1 - t / T, 0, 1);
const PLAYS = {
    bat: e => ['fly', e.ph * 3.2],
    slime: e => e.st === 'set' ? ['hop', .3 * past(e.t, .4)] : e.st === 'fly' ? ['hop', .32 + .5 * past(e.t, .5)] : e.thud > 0 ? ['hop', .84 + .15 * past(e.thud, .2)] : ['idle', e.ph * 1.1],
    goblin: e => e.st === 'set' ? ['hit', .42 * ease(past(e.t, .65))] : e.st === 'run' ? ['hit', .42 + .33 * past(e.t, .42)] : e.st === 'rest' ? e.t > .5 ? ['hit', .75 + .24 * past(e.t - .5, .35)] : ['idle', e.ph] : ['walk', e.ph * 1.7],
    beetle: e => e.st === 'set' ? ['charge', e.ph * 1.3] : e.st === 'run' ? ['charge', e.ph * 3.6] : e.st === 'rest' ? ['idle', e.ph * .8] : ['walk', e.ph * 1.5],
    shroom: e => e.st === 'set' ? ['puff', .5 * past(e.t, .6)] : e.st === 'go' && e.t > 1.8 ? ['puff', .5 + .49 * past(e.t - 1.8, .4)] : ['idle', e.ph * .8],
    imp: e => e.st === 'set' ? ['throw', .5 * past(e.t, .55), undefined, .3 + .6 * past(e.t, .55)] : e.st === 'rest' ? ['throw', .5 + .49 * past(e.t, .35)] : ['fly', e.ph * 2.4],
    bones: e => e.st === 'set' ? ['slash', .5 * ease(past(e.t, .6)), sideAn(e.right)] : e.st === 'rest' ? e.t > .25 ? ['slash', .5 + .49 * past(e.t - .25, .45), sideAn(e.right)] : ['idle', e.ph * .7] : ['walk', e.ph * 1.4],
    king: e => e.st === 'set' ? ['hop', .3 * ease(past(e.t, e.mad ? .45 : .62))] : e.st === 'fly' ? ['hop', .32 + .5 * past(e.t, .74)] : e.st === 'dizzy' ? ['dizzy', e.ph, sideAn(e.right)] : e.thud > 0 ? ['hop', .84 + .15 * past(e.thud, .2)] : ['idle', e.ph * .9],
    golem: e => {
        const q = past(e.t, .75);
        return e.st === 'raise' ? ['smash', .5 * ease(past(e.t, e.mad ? .62 : .82))] : e.st === 'smash' ? ['smash', q < .1 ? .5 + q * 1.3 : lerp(.63, .99, (q - .1) / .9)] : e.st === 'rain' ? ['smash', .36 + .07 * Math.sin(e.ph * 9)]
            : e.st === 'aim' ? ['dash', e.ph * .9] : e.st === 'dash' ? ['dash', e.ph * 2.3] : e.st === 'dizzy' ? ['dizzy', e.ph * .8, sideAn(e.right)] : e.st === 'rest' ? ['idle', e.ph * .5] : ['walk', e.ph * 1.1];
    },
    dragon: e => {
        const s = sideAn(e.right);
        return e.st === 'aim' ? ['breath', .45 * ease(past(e.t, e.mad ? .65 : .85)), s] : e.st === 'breath' ? ['breath', .48 + .4 * past(e.t, 1.1), s] : e.st === 'rain' ? ['breath', .3 + .1 * Math.sin(e.ph * 8), s]
            : e.st === 'up' || e.st === 'air' || e.st === 'fall' ? ['fly', e.ph * 2.2, s] : e.st === 'dizzy' ? ['dizzy', e.ph * .8, s] : e.st === 'rest' ? ['idle', e.ph * .5] : ['walk', e.ph];
    },
};
function mob(c, e, x, y, o = {}) {
    const [act, f, an, fire] = e.held > 0 ? ['idle' in CAST[e.k].a ? 'idle' : 'fly', e.ph * .3] : PLAYS[e.k](e);
    shoot(c, e.k, cel(e.k, act, an ?? e.look ?? sideAn(e.right), f), x, y, { ...o, fire });
}
/* 쓰러지는 모습. right는 바라보는 쪽 */
const dying = (c, k, x, y, f, right, o) => shoot(c, k, cel(k, 'down', sideAn(right), f), x, y, o);
