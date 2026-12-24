"""raw/의 두 벌을 재서 나은 것을 골라 다듬고 게임 폴더에 mp3로: mix.py sub|car|sky [show]
- 음악: 앞뒤의 조용한 곳과 잦아드는 끝을 자르고 크기를 맞춤. 이어 도는 것은 게임이 끝과 처음을 3초 겹쳐서 함
- 효과음: 첫 소리부터 시작하게 자르고, 뒤의 조용한 곳을 자르고 짧게 잦아들게"""
import os, subprocess, sys
import numpy as np
H = os.path.dirname(os.path.abspath(__file__)); G, SHOW, ONLY = sys.argv[1], 'show' in sys.argv, [v for v in sys.argv[2:] if v != 'show']
OUT = f'{H}/../../app/static/' + {'sub': 'submarine', 'car': 'minicar', 'sky': 'skyisle'}[G]; os.makedirs(OUT, exist_ok=True); R = 44100
SNAP = {'sky-drum', 'sky-thud', 'sky-sun', 'sky-drop', 'sky-zap', 'sky-bolt', 'sky-ice', 'sky-wind', 'sky-poof', 'sky-bite', 'sub-bite', 'car-boost', 'car-splash', 'car-toot', 'car-quack'}
LOOP = {'sub-bed', 'sub-hum', 'sub-vent', 'car-engine', 'car-skid'}
LONG = {'sky-sun': .7, 'sky-drop': .5, 'sky-zap': .45, 'sky-bolt': 1.3, 'sky-ice': .6, 'sky-wind': .35, 'sky-gust': 1.5, 'sky-poof': .5, 'sky-bite': .8, 'sky-vine': .8, 'sky-roar': 2.4, 'sky-drum': 1.2, 'sky-thud': .5, 'sky-boar': 1.4, 'sky-cheer': 2.4, 'car-splash': .9, 'car-quack': .5, 'car-toot': 1.6, 'sub-dive': 2.6, 'sub-home': 2.6, 'sub-ping': 2.4, 'sub-hit': 1.3, 'sub-thud': .6, 'sub-creak': 2.2, 'sub-bite': 1.6, 'sub-whale': 6, 'sub-roar': 3.4, 'car-bump': .6, 'car-boost': 1.4, 'car-block': 1, 'car-land': .7, 'car-meow': 1.4, 'car-start': 4, 'car-cheer': 4}

def read(f): return np.frombuffer(subprocess.run(['ffmpeg', '-v', 'error', '-i', f, '-f', 'f32le', '-ac', '2', '-ar', str(R), '-'], capture_output=True, check=True).stdout, 'f4').reshape(-1, 2).copy()
def level(a, sec=.05):
    n = int(R * sec); m = len(a) // n; return 20 * np.log10(np.sqrt((a[:m * n].reshape(m, n, -1) ** 2).mean((1, 2))) + 1e-6)
def bands(a):
    s = np.abs(np.fft.rfft(a.mean(1)[:R * 8] * np.hanning(min(len(a), R * 8)))) ** 2; f = np.fft.rfftfreq(min(len(a), R * 8), 1 / R); return (s * f).sum() / s.sum(), f[s.argmax()]
def cut(a, name, music):
    q = level(a); top = np.percentile(q, 95); on = np.where(q > top - (30 if music else 34))[0]; n = int(R * .05); i, j = on[0], on[-1] + 1
    if music:                                                             # 끝에서 잦아드는 곳은 버림 (2초 평균이 가운데보다 5dB 넘게 작은 곳)
        m = np.convolve(q, np.ones(40) / 40, 'same'); mid = np.median(m); ok = np.where(m > mid - 5)[0]; i, j = max(i, ok[0] - 20), min(j, ok[-1] + 10)
    if name in SNAP: i = max(i, np.where(q > q.max() - 9)[0][0] - 1)            # 천천히 커지는 소리는 큰 곳 바로 앞에서 시작
    a = a[max(0, i * n - (0 if music else R // 200)):j * n]
    if name in LONG: a = a[:int(R * LONG[name])]
    return a
rows, names = [], sorted({f.rsplit('.', 2)[0] for f in os.listdir(H + '/raw') if f.startswith(G + '-') and (not ONLY or f.rsplit('.', 2)[0] in ONLY)})
for name in names:
    music = os.path.exists(f'{H}/raw/{name}.a.mp3'); best = None
    for v in 'ab':
        a = read(f'{H}/raw/{name}.{v}.' + ('mp3' if music else 'flac')); lead = np.argmax(level(a) > level(a).max() - 34) * .05; c = cut(a, name, music); q = level(c, .5 if music or name in LOOP else .05)
        steady = float(np.percentile(q, 90) - np.percentile(q, 10)); clip = float((np.abs(c) > .999).mean()); center, peak = bands(c); side = float(np.abs(c[:, 0] - c[:, 1]).mean() / (np.abs(c).mean() + 1e-9))
        attack = float(q[:max(1, 3 if not music else 4)].max() - q.max())                               # 0에 가까울수록 처음부터 큰 소리
        score = -steady * (1 if music or name in LOOP else .1) - clip * 4000 + (0 if music or name in LOOP else attack * .6) + len(c) / R * (.15 if music else .3)
        print(f'{name}.{v} 처음 비움 {lead:.2f}초, 길이 {len(c) / R:.1f}, 크기 {q.mean():.0f}dB, 고르기 {steady:.1f}, 찢김 {clip:.5f}, 가운데 음 {center:.0f}Hz, 가장 큰 음 {peak:.0f}Hz, 첫소리 {attack:.0f}, 점수 {score:.1f}')
        if best is None or score > best[0]: best = (score, v, c)
    if SHOW: continue
    _, v, c = best
    want = -19 if music else -24 if name in LOOP else -14; q = level(c, .4 if music or name in LOOP else .05); now = 10 * np.log10((10 ** (np.sort(q)[-max(1, len(q) // (1 if music or name in LOOP else 3)):] / 10)).mean())
    c = c * 10 ** ((want - now) / 20); m = np.abs(c).max(); c = c if m < .97 else np.tanh(c / m * 1.4) / np.tanh(1.4) * .97 if m < 2 else c * .97 / m
    if not music and name not in LOOP: n = min(len(c), R // 5); c[-n:] *= np.linspace(1, 0, n)[:, None] ** 1.5
    c[:64] *= np.linspace(0, 1, 64)[:, None]
    file = f'{OUT}/s-' + name.split('-', 1)[1] + '.mp3'
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ac', '2', '-ar', str(R), '-i', '-', '-ac', '2' if music else '1', '-b:a', '88k' if music else '64k', '-map_metadata', '-1', file], input=c.astype('f4').tobytes(), check=True)
    print('  →', v, os.path.basename(file), os.path.getsize(file) // 1024, 'KB')
