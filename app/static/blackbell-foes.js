// 게임 '검은 종'의 괴물: 세기 표, 정예, 움직임과 공격. Sim에 붙여 씀 (blackbell-sim.js의 Object.assign). 화면을 모름
import { rng } from './blackbell-rules.js';
const { PI, hypot, atan2, sin, cos, abs, max, min, round, random } = Math, TAU = PI * 2;
export const turn = (a, b) => { const d = (b - a) % TAU; return d > PI ? d - TAU : d < -PI ? d + TAU : d; };
// 괴물 세기: near는 첫 방에서 가장 가까운 방, far는 가장 먼 방에서 곱하는 값. up·hit는 한 층 내려갈 때마다 느는 생명력과 피해, up2·hit2는 넷째 층부터 거기에 더 곱해지는 만큼 (장비가 좋아지는 빠르기를 따라가게)
export const TUNE = { hp: 2.65, dmg: 2.25, boss: 2.1, near: .62, far: 1.12, up: .75, hit: .7, up2: .16, hit2: .2 };
export const growth = depth => { const n = depth - 1, m = max(0, depth - 3); return [(1 + TUNE.up * n) * (1 + TUNE.up2 * m), (1 + TUNE.hit * n) * (1 + TUNE.hit2 * m)]; };
/* 나락의 깊이 n이 여정의 몇째 층과 같은 세기인지, 거기에 더 곱하는 값 */
export const PIT = { from: 10, step: .4, hp: 1.03, dmg: 1.022, warden: .42, boss: .7 };
export const pitTier = n => PIT.from + PIT.step * n;
/* 괴물: 생명력, 피해, 빠르기, 몸 굵기, 닿는 거리, 힘 모으는 시간, 때린 뒤 쉬는 시간, 경험치, 키, 쓰는 모형
   far: 멀리서 싸움, act: 그때 하는 일, swim: 물속에서의 빠르기, chill: 맞으면 쌓이는 찬 기운, hot: 불에서 난 괴물, wide: 휘두르는 너비, sweep: 대장이 크게 휘두르는 거리, boss: 대장 */
export const FOES = {
    skel: { n: '해골 병사', hp: 36, dmg: 8, sp: 2.7, r: .5, reach: 1.7, wind: .5, rest: .75, xp: 9, h: 1.75, body: 'skel' },
    ghoul: { n: '구울', hp: 27, dmg: 7, sp: 4.3, r: .5, reach: 1.6, wind: .34, rest: .55, xp: 8, h: 1.6, body: 'ghoul' },
    cult: { n: '이단 사제', hp: 26, dmg: 10, sp: 2.5, r: .45, reach: 8, wind: .7, rest: 1.5, xp: 11, h: 1.8, body: 'cult', far: 1, act: 'cast' },
    arch: { n: '해골 궁수', hp: 25, dmg: 9, sp: 2.6, r: .45, reach: 9, wind: .8, rest: 1.5, xp: 11, h: 1.75, body: 'skel', far: 1, act: 'shoot' },
    bloat: { n: '부푼 구울', hp: 62, dmg: 12, sp: 2.1, r: .72, reach: 1.8, wind: .6, rest: .9, xp: 14, h: 1.6, body: 'ghoul', size: 1.42 },
    boss: { n: '뿔 달린 도살자', hp: 980, dmg: 24, sp: 3.1, r: 1.15, reach: 3.3, wind: .85, rest: .8, xp: 220, h: 3.6, body: 'boss', boss: 1, sweep: 4.6 },
    drown: { n: '물에 잠긴 병사', hp: 50, dmg: 10, sp: 2.2, r: .55, reach: 1.9, wind: .6, rest: .8, xp: 12, h: 1.85, body: 'drown', swim: 1.8 },
    crab: { n: '창백한 게', hp: 32, dmg: 9, sp: 4.5, r: .8, reach: 1.7, wind: .42, rest: .9, xp: 10, h: 1.05, body: 'crab', swim: 1.25 },
    hag: { n: '물풀 마녀', hp: 30, dmg: 10, sp: 2.4, r: .45, reach: 9, wind: .75, rest: 1.5, xp: 13, h: 1.85, body: 'hag', swim: 1.2, far: 1, act: 'jet' },
    mother: { n: '수로의 어미 게', hp: 1050, dmg: 23, sp: 2.9, r: 1.9, reach: 3.6, wind: .85, rest: .8, xp: 260, h: 4, body: 'mother', swim: 1, boss: 1, sweep: 5.4, call: 'crab' },
    fknight: { n: '서리 기사', hp: 52, dmg: 12, sp: 2.4, r: .55, reach: 2.7, wind: .85, rest: 1.15, xp: 14, h: 1.95, body: 'fknight', chill: 24, wide: 1.5 },
    wolf: { n: '얼음 늑대', hp: 22, dmg: 7, sp: 5.6, r: .5, reach: 1.6, wind: .36, rest: .6, xp: 7, h: 1.15, body: 'wolf', chill: 6 },
    farch: { n: '서리 궁수', hp: 29, dmg: 9, sp: 2.8, r: .45, reach: 9.6, wind: .85, rest: 1.5, xp: 13, h: 1.85, body: 'farch', far: 1, act: 'shoot' },
    lord: { n: '서리 성주', hp: 1120, dmg: 25, sp: 3.2, r: 1.1, reach: 3.4, wind: .85, rest: .8, xp: 300, h: 3.5, body: 'lord', boss: 1, sweep: 4.9, chill: 20, call: 'wolf' },
    imp: { n: '잿불 악마', hp: 33, dmg: 9.5, sp: 4.4, r: .5, reach: 1.7, wind: .46, rest: .75, xp: 11, h: 1.8, body: 'imp', hot: 1 },
    ringer: { n: '종지기 사제', hp: 34, dmg: 8, sp: 2.5, r: .45, reach: 8.6, wind: .8, rest: 1.6, xp: 15, h: 1.9, body: 'ringer', far: 1, act: 'cast', hot: 1 },
    golem: { n: '쇳물 골렘', hp: 104, dmg: 13.5, sp: 1.8, r: .85, reach: 2.9, wind: 1, rest: 1.4, xp: 24, h: 2.4, body: 'golem', wide: 1.2, hot: 1 },
    master: { n: '검은 종의 주인', hp: 1120, dmg: 21, sp: 3, r: 1.2, reach: 3.6, wind: .9, rest: .8, xp: 380, h: 4.1, body: 'master', boss: 1, sweep: 5.2, call: 'imp', hot: 1 },
};
export const MODS = { fast: '재빠른', fire: '불타는', tough: '단단한', volt: '되쏘는', wet: '물 흘리는', cold: '얼리는' };
// 정예: 생명력 곱, 몸 크기, 피해 곱, 경험치 곱
const ELITE = { key: [7, 1.35, 1.45, 5], guard: [5.5, 1.3, 1.45, 5], champ: [5, 1.24, 1.3, 4], stairs: [20, 1.72, 1.5, 9] };
const KIN = ['skel', 'drown', 'wolf', 'imp'];                                       // 지역마다 불려 나오는 괴물

export const brain = {
    made(f, i, up, hit) {
        const k = FOES[f.k], e = f.elite && ELITE[f.elite], M = this.extra(f, i), way = k.boss ? 1 : TUNE.near + (TUNE.far - TUNE.near) * (f.hard ?? 1);
        const n = !e ? k.n : f.elite === 'key' ? this.K.keeper[0] : f.elite === 'guard' ? '상자지기' : f.elite === 'stairs' ? this.K.guard[0] : `${M.map(m => MODS[m]).join(' ')} ${k.n}`;
        const q = { id: i, k: f.k, x: f.x, z: f.z, a: random() * TAU, st: 'sleep', t: 0, r: k.r * (e ? 1.25 : 1), size: (e ? e[1] : .94 + random() * .12) * (k.size || 1), elite: f.elite || '', mods: M, n, room: f.room, sp: k.sp * (.92 + random() * .16) * (M.includes('fast') ? 1.32 : 1) * (this.twist.includes('swift') ? 1.25 : 1), wait: random() * .4, rage: 0, stun: 0, burn: 0, slow: 0, weak: 0, kx: 0, kz: 0, flash: 0, side: random() < .5 ? 1 : -1, act: '', next: 0, call: 0 };
        q.big = !!k.boss || f.elite === 'stairs';
        q.max = q.hp = round(k.hp * up * way * TUNE.hp * (e ? e[0] : k.boss ? TUNE.boss : 1) * (this.ab && q.big ? k.boss ? PIT.boss : PIT.warden : 1));
        q.dmg = k.dmg * hit * way * TUNE.dmg * (e ? e[2] : 1);
        q.xp = k.xp * (1 + .3 * (this.tier - 1)) * (e ? e[3] : 1) * this.gain;
        return q;
    },
    /* 특징. 시련에서는 정예에게 더 붙음 (모두의 기기에서 같도록 씨앗으로 정함) */
    extra(f, i) {
        const M = [...f.mods || []];
        if (!this.T || !f.elite || f.elite === 'stairs') return M;
        const r = rng(this.seed ^ Math.imul(i + 1, 7919)), L = Object.keys(MODS).filter(k => !M.includes(k));
        for (let n = this.T.more; n > 0; n--) M.push(L.splice(r() * L.length | 0, 1)[0]);
        return M;
    },
    wake(f) {
        if (f.st !== 'sleep') return;
        f.st = 'chase'; f.t = 0; f.wait = .1 + random() * .3;
        if (f.big) { this.say('boss', { n: f.n, k: f.k }); this.goal = max(this.goal, 2); }
        for (const g of this.foes) if (g.st === 'sleep' && g.room === f.room && hypot(g.x - f.x, g.z - f.z) < 7) { if (g.big) this.wake(g); else { g.st = 'chase'; g.wait = .15 + random() * .6; } }
        this.say('wake', { k: f.k, elite: f.elite, n: f.n });
    },
    foe(f, dt) {
        if (f.st === 'dead') { f.t += dt; f.kx *= .9; f.kz *= .9; return; }
        // p는 겨누는 사람, me는 이 기기의 기사 (혼자면 같음). 다른 사람이 맞았는지는 그 사람의 기기가 봄 (blackbell-crew.js)
        const p = this.prey(f), me = this.p, K = FOES[f.k], dx = p.x - f.x, dz = p.z - f.z, d = hypot(dx, dz), a = atan2(dx, dz), wet = this.wet(f.x, f.z), slow = (f.slow > 0 ? .5 : 1) * (wet ? K.swim || .75 : 1) * (f.rage > 0 ? 1.28 : 1);
        f.flash = max(0, f.flash - dt * 6); f.t += dt; f.v = 0; f.slow = max(0, f.slow - dt); f.weak = max(0, f.weak - dt); f.rage = max(0, f.rage - dt); f.ice = max(0, (f.ice || 0) - dt);
        if (abs(f.kx) + abs(f.kz) > .05) { this.push(f, f.kx * dt, f.kz * dt); const q = Math.exp(-9 * dt); f.kx *= q; f.kz *= q; }
        if (f.burn > -1) { f.burn -= dt * (wet ? 3 : 1); if (f.burn > 0 && (f.bt = (f.bt || 0) - dt) <= 0) { f.bt = .5; const n = max(1, round(f.burnBy)); f.hp -= n; this.say('burn', { x: f.x, z: f.z, y: K.h * f.size, n, k: f.k, id: f.id }); if (f.hp <= 0) return this.kill(f, f.a + PI); } }
        if (f.st === 'sleep') { if (p.st !== 'dead' && d < (f.big ? 10 : 9.5) && this.clear(f.x, f.z, p.x, p.z)) this.wake(f); return; }
        if (f.st === 'rise') { if (f.t > .9) { f.st = 'chase'; f.wait = .1; f.stun = 0; } return; }
        if (f.stun > 0) { f.stun -= dt; return; }
        if (p.st === 'dead') { f.st = 'idle'; return; }
        if (f.st === 'idle') f.st = 'chase';                              // 쓰러졌던 사람이 다시 일어남
        const fast = f.mods.includes('fast'), hasty = (fast ? .75 : 1) * (f.rage > 0 ? .8 : 1);
        if ((f.mods.includes('fire') || f.mods.includes('wet')) && (f.trail = (f.trail || 0) - dt) <= 0) { f.trail = .55; if (f.mods.includes('wet')) this.cast('puddle', f.x, f.z, 1.1, 3.4); else this.cast('flame', { x: f.x, z: f.z, r: .9, dur: 3, dmg: f.dmg * .4 }); }
        if (f.st === 'wind') {
            const fix = f.act === 'spikes' || f.act === 'dash' && f.t >= f.dur * .6;
            if (!fix) f.a += turn(f.a, a) * min(1, dt * (f.big ? 1.6 : f.k === 'crab' ? 2.6 : f.k === 'golem' ? 1.5 : 5) * (f.t < f.dur * .6 ? 1 : .15));
            if (f.t >= f.dur) { f.st = 'hit'; f.t = 0; this.strike(f, d); }
            return;
        }
        if (f.st === 'hit') {
            if (f.act === 'dash') { const q = this.push(f, sin(f.a) * 13 * dt, cos(f.a) * 13 * dt); if (!f.got && hypot(me.x - f.x, me.z - f.z) < f.r + 1) f.got = this.hurt(f.dmg * 1.1, f.a, { push: 1.6, from: f }); if (f.t > .62 || q && f.t > .15) { f.st = 'rest'; f.t = 0; f.dur = 1; if (q) this.say('crash', { x: f.x, z: f.z }); } }
            else if (f.act === 'pounce') {                                       // 잿불 악마: 표시한 자리로 뛰어 덮침
                const q = min(dt, max(0, .4 - f.t + dt)) / .4; this.push(f, f.jx * q, f.jz * q);
                if (f.t >= .4) { this.say('pounce', { x: f.x, z: f.z }); this.cast('area', f.id, f.x, f.z, a, 1.5 + p.r * .7, 0, f.dmg * 1.15, .7, 1); f.st = 'rest'; f.t = 0; f.dur = K.rest * (.9 + random() * .5); f.next = 2 + random() * 1.8; }
            }
            else if (f.act === 'bite') { this.push(f, sin(f.a) * 11 * dt, cos(f.a) * 11 * dt); if (!f.got && hypot(me.x - f.x, me.z - f.z) < f.r + me.r + .5) f.got = this.hurt(f.dmg, f.a, { from: f }); if (f.t > .3) { f.st = 'rest'; f.t = 0; f.dur = K.rest * (.8 + random() * .6); f.next = .7 + random() * 1.1; f.side = random() < .5 ? 1 : -1; } }
            else if (f.t > .3) { f.st = 'rest'; f.t = 0; f.dur = K.rest * (.8 + random() * .5) * (fast ? .7 : 1); }
            return;
        }
        if (f.st === 'rest') { f.a += turn(f.a, a) * min(1, dt * (f.k === 'crab' ? 1.6 : f.k === 'golem' ? .9 : 3)); if (f.t > f.dur) f.st = 'chase'; else if (!['ghoul', 'crab', 'wolf', 'imp'].includes(f.k) || f.big) return; }
        if ((f.wait -= dt) > 0) return;
        const see = d < 14 && this.clear(f.x, f.z, p.x, p.z), gap = d - f.r - p.r, start = (act, dur) => { f.st = 'wind'; f.t = 0; f.dur = dur * hasty; f.act = act; f.a += f.k === 'crab' ? turn(f.a, a) * .6 : turn(f.a, a); f.got = false; };
        if (f.big) return this.bossDo(f, dt, d, a, see, slow);
        let go = null, side = 0;
        if (K.far) {
            if (see && d < K.reach && d > 2 && f.st === 'chase') { const n = f.turnNo = (f.turnNo || 0) + 1; start(f.k === 'hag' && n % 3 === 0 ? 'pour' : f.k === 'ringer' && this.flock(f).length ? 'ring' : K.act, K.wind); this.say(K.act === 'shoot' ? 'draw' : 'chant', { x: f.x, z: f.z, k: f.k }); return; }
            if (see && d < 4.2) go = [-dx, -dz]; else if (!see || d > K.reach - 1) go = see ? [dx, dz] : this.downhill(f);
        } else if (f.k === 'wolf') {
            // 늑대 떼: 둘씩만 덤비고 나머지는 둘레를 돎
            const now = this.foes.filter(g => g.k === 'wolf' && g !== f && g.hp > 0 && (g.st === 'wind' || g.st === 'hit')).length;
            f.next -= dt;
            if (see && gap < 3 && gap > .2 && f.next <= 0 && now < 2 && f.st === 'chase') { start('bite', K.wind); return; }
            const k = (d - 3.7) * .9; go = see && d < 5 ? [dz / d * f.side + dx / d * k, -dx / d * f.side + dz / d * k] : see ? [dx, dz] : this.downhill(f);
        } else {
            if (f.k === 'imp') {
                f.next -= dt;
                if (see && d > 2.7 && d < 6.8 && f.next <= 0 && f.st === 'chase') { start('pounce', .55); let q = 1; while (q > .2 && this.block(f.x + dx * q, f.z + dz * q)) q -= .1; f.jx = dx * q; f.jz = dz * q; this.omen(f, { k: 'ring', x: f.x + f.jx, z: f.z + f.jz, a: 0, r: 1.5, dur: f.dur + .4 }, 1); return; }
            }
            if (gap < K.reach - 1 && f.st === 'chase') { start('slash', K.wind * (f.elite ? 1.15 : 1)); if (K.wide) this.omen(f, { k: 'fan', dur: f.dur, x: f.x, z: f.z, a: f.a, r: K.reach * (f.elite ? 1.2 : 1) + .4, w: K.wide, cold: K.hot ? 0 : 1 }); return; }
            go = f.st === 'rest' ? [dz * f.side - dx * .4, -dx * f.side - dz * .4] : see ? [dx, dz] : this.downhill(f);
            if (f.k === 'crab' && d > 2.8) side = f.side * 1.25;                  // 게는 옆으로 걸음
        }
        if (go) { const q = hypot(...go) || 1, v = f.sp * slow * (f.st === 'rest' ? .6 : 1); f.a += turn(f.a, atan2(...go) + side) * min(1, dt * (f.k === 'crab' ? 5 : f.k === 'golem' ? 2.2 : 9)); if (this.push(f, go[0] / q * v * dt, go[1] / q * v * dt) && f.k === 'wolf' && random() < dt * 4) f.side *= -1; f.v = v; }
        else f.a += turn(f.a, a) * min(1, dt * 6);
        if (f.elite === 'key' && !f.call && f.hp < f.max * .55) { f.call = 1; this.call(f, 3); }
    },
    strike(f, d) {
        const p = this.prey(f), K = FOES[f.k], low = f.hp < f.max * .5, shot = (o, x) => this.cast('fling', { k: 'bolt', x: f.x + sin(f.a + o) * .6, z: f.z + cos(f.a + o) * .6, a: f.a + o, sp: 7.6, r: .3, life: 2.4, dmg: f.dmg, ...x });
        // 휘두른 자리: R 닿는 거리, w 너비(0이면 둥글게), out이면 바깥으로 밀림
        const hit = (R, w, k, push, out) => this.cast('area', f.id, f.x, f.z, f.a, R, w, f.dmg * k, push, out);
        if (f.act === 'cast') { for (const o of f.elite ? [-.28, 0, .28] : [0]) shot(o, { ...(f.big ? { sp: 8.6 } : {}), ...(K.hot ? { hot: 1 } : {}) }); this.say('bolt', { x: f.x, z: f.z, hot: K.hot }); return; }
        if (f.act === 'ring') { for (const g of this.flock(f)) g.rage = 7; this.say('hand', { x: f.x, z: f.z }); return; }                       // 종지기 사제: 둘레의 괴물이 빠르고 단단해짐
        if (f.act === 'pounce') { this.say('leapt', { x: f.x, z: f.z }); return; }
        if (f.act === 'jet') { for (const o of f.elite ? [-.26, 0, .26] : [0]) shot(o, { k: 'jet', sp: 9.4, r: .34, life: 1.3 }); this.say('jet', { x: f.x, z: f.z }); return; }
        if (f.act === 'pour') { this.cast('gush', p.x, p.z, f.dmg * 1.1, 1.9); return; }
        if (f.act === 'shoot') { const ice = f.k === 'farch'; for (const o of f.elite ? [-.16, 0, .16] : [0]) shot(o, { k: 'arrow', sp: ice ? 12.5 : 13.5, r: .22, life: 1.1, ice }); this.say('arrow', { x: f.x, z: f.z }); return; }
        if (f.act === 'bite') { this.say('claw', { k: f.k, x: f.x, z: f.z }); return; }
        if (f.act === 'slash') { this.say('claw', { k: f.k, x: f.x, z: f.z }); if (f.k === 'golem') this.cast('pour', f.x + sin(f.a) * 2.1, f.z + cos(f.a) * 2.1, f.dmg * .4, 1.4, 4); hit(K.reach * (f.elite ? 1.2 : 1) * (K.size || 1) + .55, K.wide || 1.1, 1, 0, 0); return; }
        const R = K.sweep || 3.6;
        if (f.act === 'cleave') { this.say('crash', { x: f.x + sin(f.a) * R * .5, z: f.z + cos(f.a) * R * .5, k: f.k }); hit(R, 1.05, 1.15, 1.2, 0); }
        if (f.act === 'quake') { this.say('quake', { x: f.x, z: f.z }); hit(3.6 + p.r, 0, 1.3, 1.8, 1); const n = low ? 14 : 10; for (let i = 0; i < n; i++) shot(i / n * TAU, { x: f.x + sin(i / n * TAU + f.a) * 1.6, z: f.z + cos(i / n * TAU + f.a) * 1.6, sp: 5.4, r: .32, life: 2.6, dmg: f.dmg * .45 }); }
        if (f.act === 'nova') { this.say('bolt', { x: f.x, z: f.z }); this.say('quake', { x: f.x, z: f.z, soft: 1 }); const n = low ? 16 : 11; for (let i = 0; i < n; i++) shot(i / n * TAU, { sp: 4.6, r: .32, life: 3, dmg: f.dmg * .7, k: f.k === 'hag' ? 'jet' : 'bolt' }); }
        if (f.act === 'dash') { f.got = false; this.say('dash', { x: f.x, z: f.z }); }
        // 어미 게: 등의 종이 울리면 물결이 둥글게 퍼짐 (다칠수록 여러 번). 구르거나 뛰어서 넘음
        if (f.act === 'toll') for (let i = 0; i < (f.hp < f.max * .33 ? 3 : f.hp < f.max * .7 ? 2 : 1); i++) this.after(i * .85, () => { if (f.hp <= 0) return; this.cast('surge', { x: f.x, z: f.z, r: f.r, v: 6, most: 14, dmg: f.dmg * .7 }); this.say('toll', { x: f.x, z: f.z }); });
        if (f.act === 'spit') for (let i = 0; i < (low ? 5 : 3); i++) { const o = i ? 1.6 + random() * 2.6 : 0, w = random() * TAU, x = p.x + sin(w) * o, z = p.z + cos(w) * o; if (!this.block(x, z)) this.cast('gush', x, z, f.dmg * .8, 1.7); }
        // 쇳물 골렘 층지기: 두 주먹으로 바닥을 내리쳐 둘레에 쇳물을 튀김
        if (f.act === 'melt') { this.say('quake', { x: f.x, z: f.z }); hit(3.4 + p.r, 0, 1.25, 1.6, 1); for (let i = 0; i < 6; i++) this.cast('pour', f.x + sin(i / 6 * TAU + f.a) * 3.4, f.z + cos(i / 6 * TAU + f.a) * 3.4, f.dmg * .35, 1.3, 4.5); }
        // 검은 종의 주인: 종을 내리치면 물결이 퍼지고 용암 줄기가 바뀜. 종을 휘둘러 하늘로 던진 쇳물은 바닥 여기저기에 떨어짐
        if (f.act === 'knoll') { this.say('knoll', { x: f.x, z: f.z }); hit(3.4 + p.r, 0, 1.3, 1.8, 1); this.turnLava(); for (let i = 0; i < (low ? 2 : 1); i++) this.after(i * .8, () => { if (f.hp <= 0) return; this.cast('surge', { x: f.x, z: f.z, r: f.r + .6, v: low ? 7 : 6.2, most: 14, dmg: f.dmg * .55, hot: 1 }); if (i) this.say('toll', { x: f.x, z: f.z, hot: 1 }); }); }
        if (f.act === 'hail') for (let i = 0; i < (low ? 7 : 5); i++) this.after(i * .16, () => { const o = i % 3 ? 1.4 + random() * 3 : 0, w = random() * TAU, x = p.x + sin(w) * o, z = p.z + cos(w) * o; if (!this.block(x, z)) this.cast('erupt', x, z, f.dmg * .72, 1.5); });
        // 서리 성주: 내려찍은 쪽으로 얼음 가시가 줄지어 솟음
        if (f.act === 'spikes') { this.say('crash', { x: f.x + sin(f.a) * 2, z: f.z + cos(f.a) * 2, k: f.k }); for (const w of f.rows) this.cast('row', f.x + sin(w) * 1.2, f.z + cos(w) * 1.2, w, 11, { dmg: f.dmg * .76 }); }
    },
    /* 바닥에서 물이 솟음: 둥근 표시가 뜨고 0.95초 뒤에 터지며 웅덩이가 남음 */
    gush(x, z, dmg, r) {
        this.marks.push({ k: 'ring', x, z, a: 0, r, t: 0, dur: .95, water: 1 });
        this.later.push([.95, () => { const p = this.p; this.say('splash', { x, z, r }); if (hypot(p.x - x, p.z - z) < r + p.r * .6) this.hurt(dmg, atan2(p.x - x, p.z - z), { push: .8 }); this.puddle(x, z, r, 6); }]);
    },
    /* 바닥에서 불길이 솟음: 둥근 표시가 뜨고 0.95초 뒤에 터지며 불이 남음 */
    erupt(x, z, dmg, r) {
        this.marks.push({ k: 'ring', x, z, a: 0, r, t: 0, dur: .95 });
        this.later.push([.95, () => { const p = this.p; this.say('erupt', { x, z, r }); if (hypot(p.x - x, p.z - z) < r + p.r * .6) this.hurt(dmg, atan2(p.x - x, p.z - z), { push: .6 }); this.pour(x, z, dmg * .4, r * .8, 2.6); }]);
    },
    /* 바닥에 고인 쇳물과 불 */
    pour(x, z, dmg, r, dur) { if (this.block(x, z)) return; if (this.blaze.length > 16) this.blaze.shift(); this.blaze.push({ x, z, r, t: 0, dur, tick: 0, dmg }); },
    /* 종지기 사제가 북돋을 괴물 */
    flock(f) { return this.foes.filter(g => g !== f && g.hp > 0 && !g.big && g.k !== 'ringer' && g.rage < 1.5 && g.st !== 'sleep' && g.st !== 'rise' && hypot(g.x - f.x, g.z - f.z) < 9); },
    puddle(x, z, r, dur) { if (this.wets.length > 13) this.wets.shift(); this.wets.push({ x, z, r, t: 0, dur }); },
    call(f, n) {
        const kin = f.k && FOES[f.k].call || KIN[this.K.r];
        this.say('call', { x: f.x, z: f.z, k: f.k });
        for (let i = 0; i < n; i++) {
            const a = i / n * TAU + random(), o = f.k ? f.r + 1.8 : 2.6, e = { x: f.x + sin(a) * o, z: f.z + cos(a) * o, r: .5 };
            if (this.block(e.x, e.z)) { e.x = f.x + sin(a) * .8; e.z = f.z + cos(a) * .8; }
            this.fit(e);
            const id = this.foes.length;
            this.born(id, kin, e.x, e.z, f.room, .3);
            if (this.crew) this.out.push(['born', id, kin, round(e.x * 100) / 100, round(e.z * 100) / 100, f.room, .3]);
            this.say('rise', { x: e.x, z: e.z });
        }
    },
    /* 대장과 계단지기: 예고를 보이고 큰 동작을 함 */
    bossDo(f, dt, d, a, see, slow) {
        if (f.st !== 'chase') return;
        const K = FOES[f.k], boss = !!K.boss, low = f.hp < f.max * .5, fast = low ? .8 : 1, cold = K.chill ? 1 : 0, sweep = K.sweep || 3.6, still = ['quake', 'nova', 'toll', 'melt', 'knoll'];
        const go = (act, dur, ...mark) => { f.st = 'wind'; f.t = 0; f.dur = dur * fast; f.act = act; f.a = still.includes(act) ? f.a : a; for (const m of mark) this.omen(f, { dur: f.dur, x: f.x, z: f.z, a: f.a, cold, ...m }); this.say('wind', { act }); };
        if (f.k === 'master' && low && !f.mad) { f.mad = 1; f.wait = 1.2; this.say('helm', { x: f.x, z: f.z }); this.say('roar', { x: f.x, z: f.z, k: f.k }); return; }                 // 머리에 쓴 종이 깨짐
        if (f.call < 2 && f.hp < f.max * (f.call ? .33 : .66)) { f.call++; f.wait = 1.1; this.say('roar', { x: f.x, z: f.z, k: f.k }); this.call(f, 3 + (this.depth === 3) + this.mates.size); return; }
        f.next -= dt;
        const n = f.turnNo || 0, did = () => { f.turnNo = n + 1; };
        const spikes = many => { f.rows = many.map(o => a + o); go('spikes', .95, ...f.rows.map(w => ({ k: 'line', a: w, r: 11, w: .8 }))); };
        if (K.far) {
            if (see && d < 10 && f.next <= 0) { did(); f.next = low ? 1.2 : 1.7; return f.k === 'cult' ? n % 3 === 2 ? go('nova', 1, { k: 'ring', r: 2.2 }) : go('cast', .62) : n % 4 === 3 ? go('nova', 1, { k: 'ring', r: 2.2 }) : n % 2 ? go('spit', .8) : go('jet', .62); }
        } else if (f.k === 'mother') {
            if (see && d < 5) { did(); return n % 3 === 2 ? go('toll', 1.05, { k: 'ring', r: 2.6 }) : go('cleave', .82, { k: 'fan', r: sweep, w: 1.05 }); }
            if (see && f.next <= 0) { did(); f.next = low ? 2.4 : 3.6; return n % 3 === 0 ? go('toll', 1.05, { k: 'ring', r: 2.6 }) : n % 3 === 1 ? go('spit', .9) : go('dash', .85, { k: 'line', r: 9, w: 1.9 }); }
        } else if (f.k === 'lord') {
            if (see && d < 4.4) { did(); return n % 3 === 2 ? spikes(low ? [-.9, -.45, 0, .45, .9] : [-.5, 0, .5]) : go('cleave', .8, { k: 'fan', r: sweep, w: 1.05 }); }
            if (see && d > 5 && f.next <= 0) { did(); f.next = low ? 2.4 : 3.8; return n % 2 ? go('dash', .8, { k: 'line', r: 8.4, w: 1.25 }) : spikes(low ? [-.3, 0, .3] : [0]); }
        } else if (f.k === 'master') {
            if (see && d < 4.8) { did(); return n % 3 === 1 ? go('knoll', 1.05, { k: 'ring', r: 3.4 }) : go('cleave', .85, { k: 'fan', r: sweep, w: 1.05 }); }
            if (see && f.next <= 0) { did(); f.next = low ? 2.2 : 3.4; return n % 3 === 0 ? go('knoll', 1.05, { k: 'ring', r: 3.4 }) : n % 3 === 1 ? go('hail', .9) : go('dash', .85, { k: 'line', r: 9, w: 1.35 }); }
        } else if (f.k === 'golem' && see && d < 3.6 && n % 3 === 2) { did(); return go('melt', 1.1, { k: 'ring', r: 3.4 });
        } else {
            if (see && d < (boss ? 4.3 : 3.2)) { did(); if (boss && n % 3 === 2) return go('quake', 1.05, { k: 'ring', r: 3.6 }); return go('cleave', boss ? .82 : f.k === 'golem' ? .9 : .66, { k: 'fan', r: sweep, w: 1.05 }); }
            if (see && d > 5 && f.next <= 0) { f.next = low ? 3.4 : 5.2; return go('dash', .8, { k: 'line', r: 8.4, w: boss ? 1.25 : .9 }); }
        }
        const near = K.far && see && d < 5, q = near ? [-sin(a), -cos(a)] : K.far && see && d < 7.5 ? [cos(a) * f.side, -sin(a) * f.side] : see ? [sin(a), cos(a)] : this.downhill(f);
        if (q) { const l = hypot(...q) || 1, v = f.sp * slow * (low ? 1.2 : 1) * (boss ? 1 : .85); f.a += turn(f.a, near ? a : atan2(...q)) * min(1, dt * 4); if (this.push(f, q[0] / l * v * dt, q[1] / l * v * dt) && K.far && random() < dt * 3) f.side *= -1; f.v = v; }
    },
    apart() {
        const p = this.p, own = !this.guest, L = this.foes.filter(f => f.hp > 0 && f.st !== 'sleep'), pals = this.crew && own ? this.alive().filter(m => m !== p) : [];
        for (let i = 0; i < L.length; i++) {
            const a = L[i];
            if (own) for (let j = i + 1; j < L.length; j++) { const b = L[j], dx = b.x - a.x, dz = b.z - a.z, m = (a.r + b.r) * .92, d = hypot(dx, dz); if (d < m && d > 1e-4) { const q = (m - d) / d / 2, wa = a.big ? 0 : b.big ? 2 : 1, wb = 2 - wa; this.push(a, -dx * q * wa, -dz * q * wa); this.push(b, dx * q * wb, dz * q * wb); } }
            if (p.st !== 'roll' && p.st !== 'leap') { const dx = p.x - a.x, dz = p.z - a.z, m = a.r + p.r * .8, d = hypot(dx, dz); if (d < m && d > 1e-4) { const q = (m - d) / d; this.push(p, dx * q * (a.big ? 1 : .35), dz * q * (a.big ? 1 : .35)); if (!a.big && own) this.push(a, -dx * q * .65, -dz * q * .65); } }
            for (const m of pals) if (!a.big && m.st !== 'roll' && m.st !== 'leap') { const dx = m.x - a.x, dz = m.z - a.z, w = a.r + m.r * .8, d = hypot(dx, dz); if (d < w && d > 1e-4) this.push(a, -dx * (w - d) / d * .65, -dz * (w - d) / d * .65); }
        }
    },
};
