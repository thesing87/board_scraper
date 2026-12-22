"""노래 녹음의 목소리 음정 (karaoke.py가 씀): 녹음을 0.05초마다 '무슨 음을 냈나'로 바꿔 {id}.pitch.json에 둠.

- 계산은 NAS 뒤 작업(karaoke._pitch_loop)에서 녹음이 들어올 때 한 번. 화면은 곡 구간만 받아 그래프·지금 음·음역을 보여 줌
- 노래방 녹음은 반주(특히 낮은 베이스)가 같이 들어가서, 가장 또렷한 주기를 찾는 YIN은 목소리 대신 반주 베이스를 잡았음 (42번 녹음).
  그래서 소리 그림(스펙트럼)에서 '배음을 가장 크게 모으는 음'을 찾음 (배음 합치기, harmonic summation):
  · ffmpeg로 16kHz 한 채널로 풀어 흘려 읽으며 30초씩: 0.128초 창 FFT → 세기를 제곱근으로 줄이고(큰 소리가 다 가져가지 않게)
    200Hz 아래(반주 베이스)는 줄여 둠 → 솔2~도6 후보마다 1~8배 배음 세기 합 (사이 자리에 소리가 있으면 뺌: 한 옥타브 아래로 잘못 잡지 않게)
  · 아래 음 확인 (판 6): 봉우리마다 한 옥타브 아래(f/2)·옥타브+5도 아래(f/3) 음의 '새 배음 자리'(그 봉우리의 배음이 아닌 곳, 2.5kHz 아래)
    중 60% 이상에서 반 칸 사이 자리보다 SUB_TH배 넘게 센 소리가 있고 아래 음의 배음 합도 SUB_SAL배 넘으면 아래 음으로 바꿈 (세기는 원래 봉우리 것).
    자리마다 세는 것은 음이 바뀌는 순간 두 음이 겹친 칸(라3+미4는 라2의 배음처럼 보임)을 아래 음으로 읽지 않으려고.
    배음을 8개까지만 세니 2~3kHz가 센 목소리에서 배음이 더 높이까지 닿는 한 옥타브 위(도3 → 도4)·옥타브+5도 위가 이겼음 (음정 연습과 같은 계산)
  · 칸마다 봉우리 6개 → 녹음 전체를 비터비로 이음 (음이 뛰면 벌점, 반음 4개부터는 같음: 반주로 잠깐 건너가지 않게)
  · 목소리 있음: 고른 음의 배음 세기가 녹음의 큰 쪽(상위 10%)의 ON배를 넘으면 시작, OFF배 아래로 내려가면 끝 (녹음 크기와 무관하게)
  · 소리가 작은 곳·0.2초도 안 되는 튀는 음은 비우고, 0.3초 이하로 끊긴 곳은 앞뒤 음이 가까우면 이어 줌
  · 1초 이하로 바로 옆 음보다 한 옥타브 낮게(높게) 잡힌 덩어리는 한 옥타브 옮김 (말끝에서 목소리가 잦아들 때 한 옥타브 아래를 잡음)
- 저장: {'step': 0.05, 'ver': VER, 'v': [음 × 10 (MIDI, 라4 = 690), 0 = 음 없음, ...]}. 실패하면 {'step', 'ver', 'v': [], 'fail': true}
- 화면에 보낼 때(karaoke.pitch) 튀는 음과 외딴 점을 지움 (tidy). 저장된 파일은 그대로라 기준을 바꿔도 다시 계산하지 않음
- numpy는 계산할 때만 씀 (없으면 available()이 False → 화면은 음정 칸을 숨김). 곡 구간 자르기·튀는 음 지우기·음역 요약은 numpy 없이
"""
import json
import os
import subprocess
import warnings

RATE = 16000                # 풀어 읽는 표본 수
HOP = 800                   # 0.05초
STEP = HOP / RATE
N = 2048                    # FFT 창 (0.128초)
PAD = 8192                  # 0을 채워 FFT (칸 1.95Hz)
LO, HI, RES = 43, 84, 10    # 찾는 음 MIDI 솔2(98Hz) ~ 도6(1047Hz), 반음당 10칸
HARM = 8                    # 모으는 배음 수
DECAY = 0.85                # 배음마다 무게를 이만큼씩 줄임
INTER = 0.5                 # 배음 사이(반 배음 자리) 소리를 이만큼 뺌
LOWCUT = 200                # 이 아래(반주 베이스)는 줄여서 셈 (100Hz에서 0, 200Hz부터 그대로. 낮은 목소리는 배음으로 찾음)
PEAKS = 6                   # 칸마다 남기는 후보 수
JUMP = 0.35                 # 비터비 벌점 (반음 하나 뛸 때, 로그 세기 단위)
JUMP_CAP = 4                # 반음 이만큼 넘게 뛰어도 벌점은 같음 (진짜로 멀리 뛰는 음을 한 옥타브 아래로 붙잡지 않게)
SUB_STEPS = (120, 190)      # 아래 음 확인: 한 옥타브·옥타브+5도 아래 (칸)
SUB_Q, SUB_FMAX = 11, 2500  # 볼 배음 수·높이 (Hz)
SUB_TH, SUB_SAL = 2, 0.6    # 새 배음 자리 60% 이상이 반 칸 사이 자리의 이만큼 넘게 세고, 아래 음 배음 합이 원래의 이만큼 넘으면
ON, OFF = 0.5, 0.30         # 목소리 시작·유지: 녹음 상위 10% 배음 세기의 이만큼
                            # (유지 0.38 → 0.30: 노래방 녹음 3개에서 끊긴 칸의 대부분이 0.31~0.42라 1초 이하 끊김이 절반 이하로)
QUIET = 0.12                # 녹음에서 큰 소리(상위 5%)의 이만큼도 안 되면 '조용함'
MIN_RUN = 4                 # 이만큼(0.2초) 안 이어지는 음은 튄 것으로 봄
GAP = 6                     # 이만큼(0.3초) 이하로 끊긴 곳은 앞뒤 음이 GAP_JUMP 안이면 이어 줌
GAP_JUMP = 15               # 반음 1.5개 (음 × 10)
OCT_RUN = 20                # 이만큼(1초) 이하 덩어리가 옆 음과 한 옥타브(반음 11~13개) 차이면 옥타브 옮김
CHUNK = 600                 # 한 번에 계산하는 칸 수 (30초)
SUMMARY_MIN = 40            # 음역 요약에 필요한 음 칸 (2초)
# 화면에 보낼 때 튀는 음·외딴 점 지우기 (tidy). 칸 수는 0.05초 칸
SPIKE = 6                   # 이만큼(0.3초) 이하로 짧고
SPIKE_FAR = 50              # 앞뒤 노래보다 이만큼(반음 5개) 이상 떨어진 음은 튄 것
SPIKE_NEAR = 20             # 앞뒤 노래는 이만큼(1초) 안에 있는 것만 봄
SPIKE_LOOK = 10             # 앞뒤 노래의 음: 가까운 쪽 이만큼(0.5초)의 가운데값
DOT, DOT_QUIET = 5, 4       # 이어진 소리 전체가 0.25초 이하이고 앞뒤가 0.2초 이상 비었으면 외딴 점
TIDY_PAD = 40               # 곡 구간을 자를 때 앞뒤로 이만큼(2초) 더 보고 지움 (곡 끝에 걸친 음을 짧다고 보지 않게)
VER = 6                     # 계산 방법·기준을 바꾸면 올림 → 웹서버 시작 때 다른 판으로 계산한 파일은 다시 계산

NAMES = ['도', '도#', '레', '레#', '미', '파', '파#', '솔', '솔#', '라', '라#', '시']


def available():
    try:
        import numpy  # noqa: F401
        return True
    except ImportError:
        return False


def note_name(midi):
    m = int(round(midi))
    return f'{NAMES[m % 12]}{m // 12 - 1}'


# ==========================================
# 계산 (numpy)
# ==========================================
def _setup(np):
    grid = np.arange(LO * RES, HI * RES + 1) / RES
    f0 = 440 * 2 ** ((grid - 69) / 12)
    fq = np.fft.rfftfreq(PAD, 1 / RATE)
    weight = (np.clip((fq - LOWCUT / 2) / (LOWCUT / 2), 0, 1) * (fq < 5000)).astype(np.float32)
    per_bin = RATE / PAD
    harm = [(np.floor(f0 * h / per_bin).astype(int), np.floor(f0 * (h - 0.5) / per_bin).astype(int)) for h in range(1, HARM + 1)]
    # 아래 음 확인: 칸마다 새 배음 자리·반 칸 사이 자리의 FFT 칸 (SUB_Q × 칸)과 쓸지 여부 (f/2면 홀수 배, f/3이면 3의 배수 아닌 배)
    sub = []
    q = np.arange(1, SUB_Q + 1)[:, None]
    for div in (2, 3):
        use = (q % div != 0) & (q * f0[None, :] < SUB_FMAX)
        sub.append((np.floor(q * f0 / per_bin).astype(int), np.floor((q + 0.5) * f0 / per_bin).astype(int), use))
    return {'grid': grid, 'weight': weight, 'harm': harm, 'sub': sub, 'win': np.hanning(N).astype(np.float32)}


def _lower(np, k, mag, sal, idx, val):
    """봉우리 칸 번호(n×PEAKS) → 아래 음 확인을 거친 칸 번호 (아래 음이 아니면 그대로)"""
    rows = np.arange(len(idx))[:, None]
    out = idx.astype(int)
    done = ~np.isfinite(val)
    for step, (pb, hb, use) in zip(SUB_STEPS, k['sub']):
        j = out - step
        ok = ~done & (j >= 0)
        jj = np.where(ok, j, 0)
        r = rows[None]
        b, h, u = pb[:, jj], hb[:, jj], use[:, jj]       # SUB_Q × n × PEAKS
        strong = np.maximum(mag[r, b], mag[r, b + 1]) > SUB_TH * np.maximum(mag[r, h], mag[r, h + 1])
        cnt = u.sum(axis=0)
        hit = ok & (cnt > 0) & ((strong & u).sum(axis=0) * 5 >= cnt * 3) & (sal[rows, jj] > SUB_SAL * sal[rows, out])
        out = np.where(hit, j, out)
        done |= hit
    return out


def _frames(np, x, n, k):
    """x의 앞 n칸 → (후보 음 칸 번호 n×PEAKS, 그 배음 세기 n×PEAKS, 소리 크기 n)"""
    view = np.lib.stride_tricks.sliding_window_view(x[:(n - 1) * HOP + N], N)[::HOP][:n]
    rms = np.sqrt(np.mean(view.astype(np.float64) ** 2, axis=1))
    mag = np.sqrt(np.abs(np.fft.rfft(view * k['win'], PAD, axis=1))).astype(np.float32) * k['weight']
    top = mag.shape[1] - 2
    sal = np.zeros((n, len(k['grid'])), dtype=np.float32)
    for h, (b, bi) in enumerate(k['harm']):
        ok = b < top
        if not ok.any():
            break
        bb, ii = b[ok], bi[ok]
        sal[:, ok] += DECAY ** h * (np.maximum(mag[:, bb], mag[:, bb + 1]) - INTER * np.maximum(mag[:, ii], mag[:, ii + 1]))
    # 봉우리(양옆보다 큰 칸)만 남겨 큰 것 PEAKS개
    peak = np.full_like(sal, -np.inf)
    inner = (sal[:, 1:-1] >= sal[:, :-2]) & (sal[:, 1:-1] >= sal[:, 2:])
    peak[:, 1:-1] = np.where(inner, sal[:, 1:-1], -np.inf)
    idx = np.argpartition(-peak, PEAKS - 1, axis=1)[:, :PEAKS]
    val = np.take_along_axis(peak, idx, axis=1)
    return _lower(np, k, mag, sal, idx, val).astype(np.int16), val, rms


def _viterbi(np, idx, val, grid):
    """칸마다 후보 중 하나를 골라 녹음 전체를 이음 → (고른 칸 번호, 그 배음 세기)"""
    n = len(idx)
    if not n:
        return np.zeros(0, dtype=int), np.zeros(0)
    logv = np.log(np.maximum(val, 1e-3))
    note = grid[idx.astype(int)]
    back = np.zeros((n, PEAKS), dtype=np.int8)
    score = logv[0].copy()
    for t in range(1, n):
        tot = score[None, :] - JUMP * np.minimum(np.abs(note[t][:, None] - note[t - 1][None, :]), JUMP_CAP)
        b = tot.argmax(axis=1)
        back[t] = b
        score = tot[np.arange(PEAKS), b] + logv[t]
    path = np.zeros(n, dtype=int)
    path[-1] = int(score.argmax())
    for t in range(n - 1, 0, -1):
        path[t - 1] = back[t, path[t]]
    rows = np.arange(n)
    return idx[rows, path].astype(int), val[rows, path]


def _clean(np, grid, pick, sal, rms):
    """고른 음 → 목소리 있는 곳만 남기고 살짝 고르게 → 저장할 정수 목록"""
    n = len(pick)
    if not n:
        return []
    loud = np.percentile(rms, 95)
    ok = np.isfinite(sal) & (rms >= QUIET * loud) & (loud > 0)
    strong = np.percentile(sal[ok], 90) if ok.any() else 0
    midi = grid[pick]
    v = np.full(n, np.nan)
    on = False
    for t in range(n):   # 시작은 높게, 유지는 낮게 (말끝·자음에서 잘게 끊기지 않게)
        on = bool(ok[t]) and strong > 0 and sal[t] >= (OFF if on else ON) * strong
        if on:
            v[t] = midi[t]
    # 5칸 가운데값 (한두 칸 튐을 누름). 음 없는 칸은 그대로
    pad = np.concatenate([[np.nan] * 2, v, [np.nan] * 2])
    win = np.lib.stride_tricks.sliding_window_view(pad, 5)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', RuntimeWarning)   # 모두 nan인 창
        med = np.nanmedian(win, axis=1)
    v = np.where(np.isnan(v), np.nan, med)
    out = [0 if np.isnan(x) else int(round(x * 10)) for x in v]
    # 짧게 이어진 음 덩어리(앞뒤가 음 없음이거나 반음 3개 넘게 뛰는 곳으로 나눔)는 지움
    i = 0
    while i < n:
        if not out[i]:
            i += 1
            continue
        j = i + 1
        while j < n and out[j] and abs(out[j] - out[j - 1]) <= 30:
            j += 1
        if j - i < MIN_RUN:
            for k in range(i, j):
                out[k] = 0
        i = j
    _octave(out)
    # 짧게 끊긴 곳 잇기 (앞뒤 음 사이를 곧게)
    i = 0
    while i < n:
        if out[i]:
            i += 1
            continue
        j = i
        while j < n and not out[j]:
            j += 1
        if i > 0 and j < n and j - i <= GAP and abs(out[j] - out[i - 1]) <= GAP_JUMP:
            for k in range(i, j):
                out[k] = round(out[i - 1] + (out[j] - out[i - 1]) * (k - i + 1) / (j - i + 1))
        i = j
    return out


def _runs(out):
    """음 덩어리 [시작, 끝) 목록 (음 없음이나 반음 3개 넘게 뛰는 곳으로 나눔)"""
    runs, i, n = [], 0, len(out)
    while i < n:
        if not out[i]:
            i += 1
            continue
        j = i + 1
        while j < n and out[j] and abs(out[j] - out[j - 1]) <= 30:
            j += 1
        runs.append([i, j])
        i = j
    return runs


def _octave(out):
    """OCT_RUN 이하 덩어리가 바로 옆(GAP 칸 안) 더 긴 덩어리와 한 옥타브 차이면 그쪽으로 옮김 (out을 고침).
    앞에서부터 고치므로 옮긴 덩어리가 다음 덩어리의 기준이 됨. 앞 덩어리를 먼저 보고 없으면 뒤 덩어리"""
    runs = _runs(out)
    mid = lambda a: sorted(a)[len(a) // 2]
    for r, (i, j) in enumerate(runs):
        if j - i > OCT_RUN:
            continue
        m = mid(out[i:j])
        near = []
        if r and i - runs[r - 1][1] <= GAP and runs[r - 1][1] - runs[r - 1][0] >= j - i:
            near.append(mid(out[max(runs[r - 1][0], runs[r - 1][1] - 10):runs[r - 1][1]]))
        if r + 1 < len(runs) and runs[r + 1][0] - j <= GAP and runs[r + 1][1] - runs[r + 1][0] >= j - i:
            near.append(mid(out[runs[r + 1][0]:min(runs[r + 1][1], runs[r + 1][0] + 10)]))
        for p in near:
            if 110 <= abs(p - m) <= 130:
                d = 120 if p > m else -120
                for k in range(i, j):
                    out[k] += d
                break


def _finish(np, k, parts):
    idx, val, rms = (np.concatenate(p) for p in zip(*parts))
    pick, sal = _viterbi(np, idx, val, k['grid'])
    return _clean(np, k['grid'], pick, sal, rms)


def analyze(samples):
    """16kHz 한 채널 표본(-1~1 float) → 저장할 정수 목록 (시험·짧은 것용, 한 번에)"""
    import numpy as np
    x = np.asarray(samples, dtype=np.float32)
    n = (len(x) - N) // HOP + 1 if len(x) >= N else 0
    if n <= 0:
        return []
    k = _setup(np)
    return _finish(np, k, [_frames(np, x[s * HOP:], min(CHUNK, n - s), k) for s in range(0, n, CHUNK)])


def compute(ffmpeg, src, dst):
    """src 녹음 → dst(.pitch.json). ffmpeg로 풀어 흘려 읽음. 실패하면 fail 표시를 남김 (같은 녹음을 되풀이해 붙잡지 않게)"""
    import numpy as np
    k = _setup(np)
    proc = subprocess.Popen([ffmpeg, '-hide_banner', '-nostdin', '-v', 'error', '-i', src, '-ac', '1', '-ar', str(RATE),
                             '-f', 's16le', '-'], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    got, buf = [], np.zeros(0, dtype=np.float32)
    try:
        while True:
            data = proc.stdout.read(CHUNK * HOP * 2)
            if data:
                buf = np.concatenate([buf, np.frombuffer(data[:len(data) // 2 * 2], dtype='<i2').astype(np.float32) / 32768.0])
            n = (len(buf) - N) // HOP + 1 if len(buf) >= N else 0
            if n and (n >= CHUNK or not data):
                n = min(n, CHUNK)
                got.append(_frames(np, buf, n, k))
                buf = buf[n * HOP:]
                continue
            if not data:
                break
    finally:
        proc.stdout.close()
        proc.wait(timeout=60)
    v = _finish(np, k, got) if got else []
    write(dst, {'step': STEP, 'ver': VER, 'v': v} if proc.returncode == 0 else {'step': STEP, 'ver': VER, 'v': [], 'fail': True})
    return len(v)


def write(dst, data):
    with open(dst + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(data, f, separators=(',', ':'))
    os.replace(dst + '.tmp', dst)


def stale(path):
    """아직 없거나 다른 계산 기준(VER)으로 만든 파일이면 True"""
    data = read(path)
    return not data or data.get('ver') != VER


def read(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


# ==========================================
# 화면에 보낼 때: 튀는 음 지우기·음역 요약 (numpy 없이)
# ==========================================
def tidy(values):
    """음 × 10 목록 → 튀는 음과 외딴 점을 0으로 지운 새 목록 (화면용).
    - 튀는 음: SPIKE칸 이하인 덩어리가 가까운 앞뒤 노래(SPIKE칸보다 긴 덩어리) 모두에서 SPIKE_FAR 이상 떨어짐.
      한쪽이라도 가까우면 진짜로 뛰어 오르내린 음으로 보고 남김. 앞뒤가 바로 붙어 있고 음이 가까우면 곧게 이음
    - 외딴 점: 앞뒤가 조용한데 혼자 짧게 난 소리
    왜: 정밀 계산에도 음이 시작·끝나는 순간 0.05초쯤 멀리 뛰는 값이 있어 세로줄로 보였음. 앱 녹음 18개(2.8시간)에서
    0.05초 사이 반음 7개 이상 뛰는 줄 1,252 → 346개, 지워지는 음 1.8% (2026-12-22)"""
    v, n = list(values), len(values)
    runs = _runs(v)
    songs = [r for r in runs if r[1] - r[0] > SPIKE]
    mid = lambda a: sorted(a)[len(a) // 2]
    spikes, s = [], 0
    for i, j in runs:
        if j - i > SPIKE:
            s += 1                                  # songs[s - 1]: 바로 앞 노래, songs[s]: 바로 뒤 노래
            continue
        near = []
        if s and i - songs[s - 1][1] <= SPIKE_NEAR:
            a, b = songs[s - 1]
            near.append(mid(v[max(a, b - SPIKE_LOOK):b]))
        if s < len(songs) and songs[s][0] - j <= SPIKE_NEAR:
            a, b = songs[s]
            near.append(mid(v[a:min(b, a + SPIKE_LOOK)]))
        if near and all(abs(mid(v[i:j]) - x) >= SPIKE_FAR for x in near):
            spikes.append((i, j))
    for i, j in spikes:
        v[i:j] = [0] * (j - i)
    # 외딴 점 (튀는 음을 지운 뒤에 봄)
    sounds, i = [], 0
    while i < n:
        j = i
        while j < n and v[j]:
            j += 1
        if j > i:
            sounds.append((i, j))
        i = j + 1
    for k, (i, j) in enumerate(sounds):
        if j - i <= DOT and (not k or i - sounds[k - 1][1] >= DOT_QUIET) and (k + 1 == len(sounds) or sounds[k + 1][0] - j >= DOT_QUIET):
            v[i:j] = [0] * (j - i)
    for i, j in spikes:
        if 0 < i and j < n and v[i - 1] and v[j] and abs(v[j] - v[i - 1]) <= GAP_JUMP:
            a, b = v[i - 1], v[j]
            v[i:j] = [round(a + (b - a) * (k + 1) / (j - i + 1)) for k in range(j - i)]
    return v


def summary(values):
    """곡에서 낸 음들(정수 목록, 0 빼고) → {'lo', 'hi', 'top'} 음 이름 (드물게 튄 음은 빼고) 또는 None"""
    notes = sorted(round(x / 10) for x in values if x)
    if len(notes) < SUMMARY_MIN:
        return None
    lo, hi = notes[int(len(notes) * 0.03)], notes[min(len(notes) - 1, int(len(notes) * 0.97))]
    count = {}
    for m in notes:
        count[m] = count.get(m, 0) + 1
    top = max(count, key=lambda m: (count[m], -m))
    return {'lo': note_name(lo), 'hi': note_name(hi), 'top': note_name(top), 'lo_m': lo, 'hi_m': hi}
