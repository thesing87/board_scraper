// 게임 '검은 종'의 소리: 효과음은 받아 두고 겹쳐 냄, 음악(마을·지역마다 하나·대장)은 부드럽게 바꿈
// 효과음: 이름 → 크기. 뒤에 [쓰는 파일, 빠르기]가 있으면 있는 소리를 바꿔 씀
const FX = {
    swing: [.34], hit: [.5], crit: [.62], bones: [.5], growl: [.4], die: [.45], fire: [.5], spin: [.5], slam: [.75], roll: [.45], hurt: [.5], gold: [.4], drop: [.5], legend: [.8], equip: [.55], potion: [.6], level: [.7], roar: [.85],
    chest: [.6], gate: [.7], bell: [.7], clang: [.42], arrow: [.45], frost: [.6], seal: [.7], tick: [.22, 'equip', 1.7],
    splash: [.5], jet: [.42], surf: [.5], toll: [.85], valve: [.7], bowl: [.7], iced: [.7], ice1: [.5], crack: [.5], howl: [.45], snarl: [.42], shell: [.4], click: [.35], gurgle: [.42],
    chime: [.7], snap: [.65], fall: [.85], sizzle: [.4], imp: [.42], golem: [.5], boom: [.55], hand: [.5], bless: [.6],
};
const V = 1, url = n => `/blackbell/${n}.mp3?v=${V}`;

export class Sound {
    /* o: { snd, mus } 켜고 끈 것 (blackbell.js의 opt) */
    constructor(o) { this.o = o; this.b = {}; this.last = {}; this.want = ''; this.now = ''; }
    /* 첫 손짓 때 켜야 소리가 남 */
    wake() {
        if (this.c) { if (this.c.state === 'suspended' && !document.hidden) this.c.resume(); return; }
        const A = window.AudioContext || window.webkitAudioContext;
        if (!A) return;
        const c = this.c = new A(), k = c.createDynamicsCompressor();
        this.out = c.createGain(); this.mus = c.createGain();
        this.out.connect(k); this.mus.connect(k); k.connect(c.destination);
        this.set();
        for (const n of new Set(Object.entries(FX).map(([n, f]) => f[1] || n))) fetch(url(n)).then(r => r.ok ? r.arrayBuffer() : null).then(b => b && c.decodeAudioData(b)).then(b => { this.b[n] = b; }).catch(() => { /* 그 소리만 없이 */ });
        this.song(this.want);
    }
    set() {
        if (!this.c) return;
        const t = this.c.currentTime;
        this.out.gain.setTargetAtTime(this.o.snd ? .9 : 0, t, .05);
        this.mus.gain.setTargetAtTime(this.o.mus ? .42 : 0, t, .2);
    }
    play(n, v = 1, rate = 1, gap = .045) {
        const c = this.c, f = FX[n], b = f && this.b[f[1] || n];
        if (!c || !b || !this.o.snd || c.state !== 'running') return;
        const t = c.currentTime;
        if (t - (this.last[n] || -9) < gap) return;
        this.last[n] = t;
        const s = c.createBufferSource(), g = c.createGain();
        s.buffer = b;
        s.playbackRate.value = rate * (f[2] || 1) * (.94 + Math.random() * .12);
        g.gain.value = f[0] * v;
        s.connect(g); g.connect(this.out); s.start();
    }
    song(n) {
        this.want = n;
        if (!this.c || this.now === n) return;
        this.now = n;
        const t = this.c.currentTime, old = this.el;
        if (old) { old.g.gain.setTargetAtTime(0, t, .5); setTimeout(() => { old.pause(); old.removeAttribute('src'); }, 2500); this.el = null; }
        if (!n) return;
        const e = new Audio(url(n));
        e.loop = true;
        e.g = this.c.createGain();
        e.g.gain.value = 0;
        this.c.createMediaElementSource(e).connect(e.g);
        e.g.connect(this.mus);
        e.g.gain.setTargetAtTime(1, t + .2, .8);
        e.play().catch(() => { /* 아직 손짓이 없음 */ });
        this.el = e;
    }
    /* 화면이 가려지면 멈추고, 돌아오면 이음 */
    hush(on) { if (!this.c) return; if (on) { this.c.suspend(); if (this.el) this.el.pause(); } else { this.c.resume(); if (this.el) this.el.play().catch(() => { /* 다음 손짓에 */ }); } }
}
