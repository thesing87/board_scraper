// 구름섬 날씨지기: 소리. 배경음악 여덟과 효과음(로컬 AI로 만든 mp3, mockups/games-3d-tool/minicar-full/sound.py·mix.py의 sky), 가락은 합성음
// 화면을 한 번 누른 뒤부터 남. 받지 못한 소리는 없는 대로 넘어감
'use strict';

const sound = (() => {
    const LOUD = { sun: .3, drop: .32, zap: .3, bolt: .5, ice: .3, wind: .16, gust: .6, poof: .32, bite: .7, vine: .6, roar: .8, cheer: .6, drum: .8, thud: .5, boar: .8 };
    const got = {}, lately = {};
    let ac = null, out = null, song = null, fx = null, now = null, wanted = null, off = { music: false, fx: false }, low = false;
    const load = n => got[n] ||= fetch(`/skyisle/s-${n}.mp3?v=1`).then(r => { if (!r.ok) throw Error(r.status); return r.arrayBuffer(); }).then(b => ac.decodeAudioData(b)).catch(() => { delete got[n]; return null; });
    const gain = (v, to) => { const g = ac.createGain(); g.gain.value = v; g.connect(to); return g; };
    const slide = (g, v, sec = .4) => { g.gain.cancelScheduledValues(ac.currentTime); g.gain.setTargetAtTime(v, ac.currentTime, sec / 3); };
    const level = () => off.music ? 0 : low ? .16 : .34;

    /* 배경음악: 한 번에 하나. 바뀔 때는 앞의 것이 잦아들고, 곡의 끝과 처음을 3초 겹쳐 이음 */
    async function play(n) {
        wanted = n;
        if (!ac || off.music || now && now.n === n) return;
        const b = await load(n);
        if (!b || wanted !== n || off.music || now && now.n === n) return;
        if (now) { const old = now; old.stop = true; slide(old.g, 0, 1.2); setTimeout(() => old.g.disconnect(), 4000); }
        const me = now = { n, g: gain(0, song), stop: false }, cross = 3;
        slide(me.g, 1, 1.2);
        let at = ac.currentTime + .05;
        const next = () => {
            if (me.stop) return;
            const s = ac.createBufferSource(), v = gain(0, me.g), long = b.duration;
            s.buffer = b;
            s.connect(v);
            v.gain.setValueAtTime(0, at); v.gain.linearRampToValueAtTime(1, at + cross * .6); v.gain.setValueAtTime(1, at + long - cross); v.gain.linearRampToValueAtTime(0, at + long);
            s.start(at);
            at += long - cross;
            setTimeout(function wait() { if (me.stop) { try { s.stop(); } catch (e) { /* 이미 끝남 */ } return; } if (ac.currentTime > at - 3) next(); else setTimeout(wait, 900); }, 900);
        };
        next();
    }
    /* 효과음 하나. 같은 소리가 한꺼번에 겹치지 않게 gap초마다 */
    async function once(n, rate = 1, v = 1, gap = .09) {
        if (!ac || off.fx || ac.currentTime - (lately[n] ?? -9) < gap) return;
        lately[n] = ac.currentTime;
        const b = await load(n);
        if (!b || ac.state !== 'running') return;
        const s = ac.createBufferSource();
        s.buffer = b;
        s.playbackRate.value = rate * (.94 + Math.random() * .12);
        s.connect(gain((LOUD[n] || .5) * v, fx));
        s.start();
    }
    function tone(f0, f1, t, v, type = 'triangle', wait = 0) {
        if (!ac || off.fx) return;
        const o = ac.createOscillator(), g = gain(0, fx), n = ac.currentTime + wait;
        o.type = type;
        o.frequency.setValueAtTime(f0, n); o.frequency.exponentialRampToValueAtTime(f1, n + t);
        g.gain.setValueAtTime(0, n); g.gain.linearRampToValueAtTime(v, n + .012); g.gain.exponentialRampToValueAtTime(.0008, n + t);
        o.connect(g); o.start(n); o.stop(n + t + .05);
    }
    const tune = (l, t, v, gap, type) => l.forEach((f, i) => tone(f, f, t, v, type, i * gap));
    const SHOT = { ring: ['sun', .12], beam: ['sun', .2], chain: ['zap', .13], strike: ['bolt', .3], line: ['sun', .14], roll: ['zap', .2], boom: ['wind', .16] };
    const HEAR = {
        cast({ m, A }) { const q = SHOT[A.do]; if (q) once(q[0], 1.12 - m.stage * .1, .75 + m.stage * .18, q[1]); },
        land({ A, m, gust }) { if (gust) once('gust', 1.25, .5, .5); else if (A.do === 'slash') once('wind', 1.1 - m.stage * .06, .8 + m.stage * .2, .14); else if (A.do === 'hop') once('thud', 1.2 - m.stage * .12, .7 + m.stage * .2, .1); else once(A.do === 'drop' || A.do === 'pool' ? 'drop' : 'ice', 1.1 - m.stage * .1, .8 + m.stage * .2, .1); },
        fell({ f }) { once('poof', f.F.boss ? .6 : f.chief ? .8 : 1.1, f.F.boss || f.chief ? 1.8 : 1, .07); if (f.F.boss) once('bolt', .8, 1.2); },
        come() { tone(420, 640, .1, .16); tone(640, 960, .12, .12, 'triangle', .07); }, move() { tone(520, 420, .09, .12); },
        grow() { tune([523, 659, 784, 1047], .22, .13, .07); }, bloom() { tune([523, 659, 784, 1047, 1319, 1568], .3, .14, .08); once('cheer', 1.1, .5); },
        sell() { tune([784, 587], .14, .12, .08); }, clear() { once('vine'); }, reroll() { tune([700, 880, 760], .06, .09, .04, 'square'); }, early() { tune([988, 1319], .12, .1, .06); },
        sky() { tune([880, 1175, 1480, 1760], .5, .1, .09); }, wave() { tune([392, 523], .22, .13, .13); }, pass() { tune([659, 784, 1047], .2, .12, .09); },
        bite() { once('bite', 1, 1, .2); tone(240, 90, .3, .2, 'sawtooth'); }, kite() { once('gust', 1, 1, .5); }, drum() { once('drum', 1, 1.2, .5); tone(150, 60, .35, .3, 'sine'); tone(150, 60, .35, .3, 'sine', .28); }, wall() { once('thud', .8, 1.5); tune([784, 1047], .16, .1, .08); }, melt() { once('drop', .7, .8); }, guard() { tone(1500, 900, .06, .05, 'square'); }, burst(o) { if (o.A.burst) once('bolt', 1.5, .45, .2); },
        chill() { once('ice', .7, 1.4, .2); }, rod() { once('bolt', 1.2, .8, .5); }, stamp() { once('boar', 1, 1, 2); }, blizzard() { once('gust', .6, 1.6, 2); }, thunder() { once('bolt', .9, 1); }, shell() { once('roar', 1.3, .6, 2); }, hatch() { once('drop', .7, 1.4); }, swing() { once('wind', 1.3, .7, .2); },
        gate() { once('gust', 1.5, .35, .5); }, dim() { once('roar', .75, 1, 2); }, gale() { once('gust', .7, 1.6, 2); }, change() { once('bolt', .7, 1.2, 1); once('roar', .9, 1, 2); }, 'clear-eye'() { tune([784, 1047, 1319], .3, .08, .08); }, gift() { tune([659, 784, 988, 1319, 1568], .3, .13, .07); once('cheer', 1.2, .4, 1); },
        over(win) { if (win) { once('cheer', 1, 1.2, 1); tune([523, 659, 784, 1047, 784, 1047, 1319], .32, .15, .12); } else tune([392, 330, 294, 220], .4, .16, .2); },
    };
    return {
        /* 처음 누를 때 켬 */
        wake() {
            if (ac) { if (ac.state === 'suspended' && !document.hidden) ac.resume(); return; }
            try { ac = new (window.AudioContext || window.webkitAudioContext)(); } catch (e) { return; }
            const press = ac.createDynamicsCompressor();      // 여럿이 겹쳐도 찢어지지 않게
            press.connect(ac.destination);
            out = gain(1, press); song = gain(level(), out); fx = gain(.9, out);
            if (!off.fx) for (const n of ['sun', 'drop', 'wind', 'zap', 'ice', 'poof']) load(n);
            if (wanted) play(wanted);
        },
        sleep() { if (ac) ac.suspend(); },
        music: play,
        set(music, effects) { off = { music: !music, fx: !effects }; if (!ac) return; slide(song, level()); if (music && wanted) play(wanted); },
        hush(q) { low = q; if (ac) slide(song, level()); },      // 덮은 화면에서는 음악을 작게
        hear(what, o) { if (ac && !off.fx && HEAR[what]) HEAR[what](o); },
        roar() { once('roar', 1, 1, 3); }, tap() { tone(620, 760, .06, .1); }, no() { tone(200, 150, .14, .14, 'square'); }, star(i) { tone(784 * 1.26 ** i, 784 * 1.26 ** i, .35, .16); },
    };
})();
