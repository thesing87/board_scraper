// 소리: 효과음은 받아 두고 겹쳐 냄, 음악 둘은 부드럽게 바꿈
const FX = { swing: .34, hit: .5, crit: .62, bones: .5, growl: .4, die: .45, fire: .5, spin: .5, slam: .75, roll: .45, hurt: .5, gold: .4, drop: .5, legend: .8, equip: .55, potion: .6, level: .7, roar: .85, chest: .6, gate: .7, bell: .7 };
export class Snd {
  constructor(o) { this.o = o; this.b = {}; this.last = {}; this.music = ''; }
  // 첫 손짓 때 켜야 소리가 남
  wake() {
    if (this.c) { if (this.c.state === 'suspended') this.c.resume(); return; } const A = window.AudioContext || window.webkitAudioContext; if (!A) return; const c = this.c = new A(); this.out = c.createGain(); this.mus = c.createGain(); const k = c.createDynamicsCompressor(); this.out.connect(k); this.mus.connect(k); k.connect(c.destination); this.set();
    for (const n of Object.keys(FX)) fetch(`s/${n}.mp3`).then(r => r.ok ? r.arrayBuffer() : null).then(b => b && c.decodeAudioData(b)).then(b => { this.b[n] = b; }).catch(() => {});
  }
  set() { if (!this.c) return; const t = this.c.currentTime; this.out.gain.setTargetAtTime(this.o.snd ? .9 : 0, t, .05); this.mus.gain.setTargetAtTime(this.o.mus ? .42 : 0, t, .2); }
  play(n, v = 1, rate = 1, gap = .045) { const c = this.c, b = this.b[n]; if (!c || !b || !this.o.snd || c.state !== 'running') return; const t = c.currentTime; if (t - (this.last[n] || -9) < gap) return; this.last[n] = t; const s = c.createBufferSource(), g = c.createGain(); s.buffer = b; s.playbackRate.value = rate * (.94 + Math.random() * .12); g.gain.value = FX[n] * v; s.connect(g); g.connect(this.out); s.start(); }
  song(n) { if (this.music === n) return; this.music = n; const old = this.el; if (old) { const g = old.g; g.gain.setTargetAtTime(0, this.c.currentTime, .5); setTimeout(() => { old.pause(); old.src = ''; }, 2500); this.el = null; } if (!n || !this.c) { this.music = this.c ? n : ''; return; } const e = new Audio(`s/${n}.mp3`); e.loop = true; e.g = this.c.createGain(); e.g.gain.value = 0; this.c.createMediaElementSource(e).connect(e.g); e.g.connect(this.mus); e.g.gain.setTargetAtTime(1, this.c.currentTime + .2, .8); e.play().catch(() => {}); this.el = e; }
  hush(on) { if (!this.c) return; if (on) this.c.suspend(); else this.c.resume(); }
}
