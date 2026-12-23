// 게임 '심해 잠수정'의 소리: 바다마다 배경음악과 효과음(로컬 AI로 만든 mp3), 음 높이가 바뀌는 짧은 소리는 합성음.
// 화면을 한 번 누른 뒤부터 남. 받지 못한 소리는 없는 대로 넘어감
const URL_OF = n => `/submarine/s-${n}.mp3?v=1`, LOUD = { dive: .7, home: .7, ping: .5, hit: .9, thud: .7, creak: .8, bite: .9, whale: .75, roar: .9 };
let ac = null, out = null, song = null, fx = null, bed = null, hum = null, vent = null, now = null, wanted = null, off = { music: false, fx: false }, quiet = false;
const got = {};

const load = n => got[n] ||= fetch(URL_OF(n)).then(r => { if (!r.ok) throw Error(r.status); return r.arrayBuffer(); }).then(b => ac.decodeAudioData(b)).catch(() => { delete got[n]; return null; });
const gain = (v, to) => { const g = ac.createGain(); g.gain.value = v; g.connect(to); return g; };
const slide = (g, v, sec = .4) => { g.gain.cancelScheduledValues(ac.currentTime); g.gain.setTargetAtTime(v, ac.currentTime, sec / 3); };

/* 끊기지 않게 이어 도는 소리 (바다 소리·엔진·물기둥): 끝과 처음을 겹쳐 이음 */
async function loop(n, g, cross = .8) {
    const b = await load(n); if (!b) return;
    let at = ac.currentTime + .05;
    const next = () => {
        const s = ac.createBufferSource(), v = gain(0, g), long = b.duration; s.buffer = b; s.connect(v);
        v.gain.setValueAtTime(0, at); v.gain.linearRampToValueAtTime(1, at + cross); v.gain.setValueAtTime(1, at + long - cross); v.gain.linearRampToValueAtTime(0, at + long);
        s.start(at); s.onended = () => v.disconnect(); at += long - cross;
        setTimeout(function wait() { if (ac.currentTime > at - 2) next(); else setTimeout(wait, 700); }, 700);
    };
    next();
}

/* 배경음악: 한 번에 하나. 바뀔 때는 앞의 것이 잦아들고, 곡의 끝과 처음을 3초 겹쳐 이음 */
async function play(n) {
    wanted = n; if (!ac || now?.n === n) return;
    const b = await load(n); if (!b || wanted !== n || now?.n === n) return;
    if (now) { const old = now; old.stop = true; slide(old.g, 0, 1.2); setTimeout(() => old.g.disconnect(), 4000); }
    const me = now = { n, g: gain(0, song), stop: false }, cross = 3; slide(me.g, 1, 1.5);
    let at = ac.currentTime + .05;
    const next = () => {
        if (me.stop) return;
        const s = ac.createBufferSource(), v = gain(0, me.g), long = b.duration; s.buffer = b; s.connect(v);
        v.gain.setValueAtTime(0, at); v.gain.linearRampToValueAtTime(1, at + cross * .6); v.gain.setValueAtTime(1, at + long - cross); v.gain.linearRampToValueAtTime(0, at + long);
        s.start(at); at += long - cross;
        setTimeout(function wait() { if (me.stop) { try { s.stop(); } catch (e) { /* 이미 끝남 */ } return; } if (ac.currentTime > at - 3) next(); else setTimeout(wait, 900); }, 900);
    };
    next();
}

async function once(n, rate = 1, v = 1) {
    if (!ac || off.fx || quiet) return;
    const b = await load(n); if (!b || ac.state !== 'running') return;
    const s = ac.createBufferSource(); s.buffer = b; s.playbackRate.value = rate; s.connect(gain((LOUD[n] || 1) * v, fx)); s.start();
}
function tone(f0, f1, t, v, type = 'sine', wait = 0) {
    if (!ac || off.fx || quiet) return;
    const o = ac.createOscillator(), g = gain(0, fx), n = ac.currentTime + wait; o.type = type;
    o.frequency.setValueAtTime(f0, n); o.frequency.exponentialRampToValueAtTime(f1, n + t);
    g.gain.setValueAtTime(0, n); g.gain.linearRampToValueAtTime(v, n + .012); g.gain.exponentialRampToValueAtTime(.0008, n + t); o.connect(g); o.start(n); o.stop(n + t + .05);
}

export const sound = {
    /* 처음 누를 때 켬 */
    wake() {
        if (ac) { if (ac.state === 'suspended' && !document.hidden) ac.resume(); return; }
        try { ac = new (window.AudioContext || window.webkitAudioContext)(); } catch (e) { return; }
        const press = ac.createDynamicsCompressor(); press.connect(ac.destination);      // 여럿이 겹쳐도 찢어지지 않게
        out = gain(1, press); song = gain(off.music ? 0 : .42, out); fx = gain(.8, out);
        bed = gain(0, out); hum = gain(0, out); vent = gain(0, out);
        loop('bed', bed, 1.5); loop('hum', hum); for (const n of ['ping', 'hit', 'thud', 'dive', 'home']) load(n);
        if (wanted) play(wanted);
    },
    sleep() { if (ac) ac.suspend(); },
    music: play,
    /* 음악·효과음 켜고 끄기 */
    set(music, effects) { off = { music: !music, fx: !effects }; if (!ac) return; slide(song, music ? .42 : 0); if (!effects) for (const g of [bed, hum, vent]) slide(g, 0); },
    /* 멈춤·결과 화면에서는 음악을 작게 하고 물소리를 낮춤 */
    hush(q) { quiet = false; if (!ac) return; if (!off.music) slide(song, q ? .2 : .42); if (q) for (const g of [bed, hum, vent]) slide(g, 0); },
    /* 잠수하는 동안 매 순간: 엔진 세기, 깊이(0~1), 물기둥까지의 거리 */
    sea(go, deep, hot) { if (!ac || off.fx) return; bed.gain.setTargetAtTime(.35 + deep * .25, ac.currentTime, .5); hum.gain.setTargetAtTime(.05 + go * .16, ac.currentTime, .15); vent.gain.setTargetAtTime(hot < 26 ? (1 - hot / 26) * .6 : 0, ac.currentTime, .2); },
    fire() { if (ac && !vent.on) { vent.on = true; loop('vent', vent); } },
    dive() { once('dive'); }, home() { once('home'); }, ping() { once('ping'); }, hit() { once('hit'); }, thud() { once('thud', .9 + Math.random() * .3); }, creak() { once('creak'); },
    bite() { once('bite'); }, whale(v = 1) { once('whale', 1, v); }, roar(v = 1) { once('roar', 1, v); },
    /* 건짐: 값질수록 높고 길게. rank 0 물고기, 1 보물, 2 상자, 3 전설 */
    get(rank) { const b = [500, 560, 660, 784][rank]; [1, 1.25, 1.5, ...(rank > 1 ? [2] : []), ...(rank > 2 ? [2.5, 3] : [])].forEach((m, i) => tone(b * m, b * m, .3 + rank * .08, .15, 'triangle', i * .07)); },
    low() { tone(880, 880, .12, .1, 'square'); tone(880, 880, .12, .1, 'square', .2); },
    coin() { tone(990, 990, .1, .14, 'triangle'); tone(1320, 1320, .3, .14, 'triangle', .08); },
    done(ok) { (ok ? [392, 494, 587, 784] : [330, 294, 247]).forEach((f, i) => tone(f, f, .5, .14, 'triangle', .35 + i * .11)); },
    grand() { [523, 659, 784, 1047, 1319, 1568].forEach((f, i) => tone(f, f, .9, .12, 'triangle', .3 + i * .1)); },
};
