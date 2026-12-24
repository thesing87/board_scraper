// 게임 '거실 그랑프리'의 소리: 길마다 배경음악과 효과음(로컬 AI로 만든 mp3), 음 높이가 바뀌는 짧은 소리는 합성음.
// 화면을 한 번 누른 뒤부터 남. 받지 못한 소리는 없는 대로 넘어감
const URL_OF = n => `/minicar/s-${n}.mp3?v=1`, LOUD = { bump: .75, block: .6, land: .5, boost: .5, splash: .6, quack: .7, toot: .5, meow: .8, cheer: .7 };
let ac = null, out = null, song = null, fx = null, engine = null, skid = null, now = null, wanted = null, off = { music: false, fx: false };
const got = {}, lately = {};

const load = n => got[n] ||= fetch(URL_OF(n)).then(r => { if (!r.ok) throw Error(r.status); return r.arrayBuffer(); }).then(b => ac.decodeAudioData(b)).catch(() => { delete got[n]; return null; });
const gain = (v, to) => { const g = ac.createGain(); g.gain.value = v; g.connect(to); return g; };
const slide = (g, v, sec = .4) => { g.gain.cancelScheduledValues(ac.currentTime); g.gain.setTargetAtTime(v, ac.currentTime, sec / 3); };

/* 끊기지 않게 이어 도는 소리 (엔진·미끄러짐): 끝을 처음에 겹쳐 섞은 한 토막을 되풀이. 빠르기를 바꾸면 음 높이가 바뀜 */
async function spin(n) {
    const b = await load(n); if (!b) return null;
    const cross = Math.floor(b.sampleRate * Math.min(.35, b.duration / 4)), long = b.length - cross, c = ac.createBuffer(1, long, b.sampleRate), from = b.getChannelData(0), to = c.getChannelData(0);
    for (let i = 0; i < long; i++) { const k = i < cross ? i / cross : 1; to[i] = i < cross ? from[i] * Math.sqrt(k) + from[long + i] * Math.sqrt(1 - k) : from[i]; }
    const s = ac.createBufferSource(), g = gain(0, out); s.buffer = c; s.loop = true; s.connect(g); s.start(); return { s, g };
}

/* 배경음악: 한 번에 하나. 바뀔 때는 앞의 것이 잦아들고, 곡의 끝과 처음을 3초 겹쳐 이음 */
async function play(n) {
    wanted = n; if (!ac || now?.n === n) return;
    const b = await load(n); if (!b || wanted !== n || now?.n === n) return;
    if (now) { const old = now; old.stop = true; slide(old.g, 0, 1.2); setTimeout(() => old.g.disconnect(), 4000); }
    const me = now = { n, g: gain(0, song), stop: false }, cross = 3; slide(me.g, 1, 1.2);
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
async function once(n, rate = 1, v = 1, gap = .09) {
    if (!ac || off.fx || ac.currentTime - (lately[n] ?? -9) < gap) return;          // 같은 소리가 한꺼번에 겹치지 않게
    lately[n] = ac.currentTime; const b = await load(n); if (!b || ac.state !== 'running') return;
    const s = ac.createBufferSource(); s.buffer = b; s.playbackRate.value = rate; s.connect(gain((LOUD[n] || 1) * v, fx)); s.start();
}
function tone(f0, f1, t, v, type = 'sine', wait = 0) {
    if (!ac || off.fx) return;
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
        spin('engine').then(x => { engine = x; }); spin('skid').then(x => { skid = x; }); for (const n of ['bump', 'block', 'land', 'boost']) load(n);
        if (wanted) play(wanted);
    },
    sleep() { if (ac) ac.suspend(); },
    music: play,
    /* 음악·효과음 켜고 끄기 */
    set(music, effects) { off = { music: !music, fx: !effects }; if (!ac) return; slide(song, music ? .42 : 0); if (!effects) this.idle(); },
    /* 멈춤·결과 화면에서는 음악을 작게, 엔진은 끔 */
    hush(q) { if (!ac) return; if (!off.music) slide(song, q ? .2 : .42); if (q) this.idle(); },
    idle() { for (const x of [engine, skid]) if (x) slide(x.g, 0, .2); },
    /* 달리는 동안 매 순간: 빠르기(m/초), 미끄러지는 중인지, 떠 있는지 */
    run(v, drift, air) {
        if (!ac || off.fx) return; const n = ac.currentTime;
        if (engine) { engine.s.playbackRate.setTargetAtTime(.62 + v * .24 + (air ? .22 : 0), n, .07); engine.g.gain.setTargetAtTime(.07 + v * .045, n, .08); }
        if (skid) { skid.g.gain.setTargetAtTime(drift ? .22 : 0, n, .05); skid.s.playbackRate.setTargetAtTime(.9 + v * .08, n, .1); }
    },
    beep(go) { tone(go ? 1046 : 523, go ? 1046 : 523, go ? .5 : .18, .16, 'square'); },
    talk() { tone(620, 880, .1, .08); },
    boost() { once('boost', 1, 1, .3); }, bump(v) { once('bump', .9 + Math.random() * .25, Math.min(1, .3 + v * .4)); }, land() { once('land', .95 + Math.random() * .15); }, whoosh() { tone(300, 620, .3, .07); },
    block() { once('block', .95 + Math.random() * .3, 1, .22); }, splash() { once('splash', .95 + Math.random() * .2, 1, .4); }, quack() { once('quack', 1 + Math.random() * .2, 1, .5); }, toot() { once('toot', 1, 1, 1.5); }, meow() { once('meow', 1, 1, 4); },
    lap() { [659, 880].forEach((f, i) => tone(f, f, .2, .14, 'triangle', i * .1)); }, coin() { tone(990, 990, .1, .14, 'triangle'); tone(1320, 1320, .3, .14, 'triangle', .08); },
    /* 도착: 메달 0 금 · 1 은 · 2 동 · 3 없음 */
    done(medal) { if (medal < 3) once('cheer'); (medal === 0 ? [523, 659, 784, 1046, 1318] : medal < 3 ? [523, 659, 784, 1046] : [523, 587, 659]).forEach((f, i) => tone(f, f, .34, .15, 'triangle', i * .12)); },
};
