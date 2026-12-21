"""노래 녹음의 목소리 음정 (karaoke.py가 씀): 녹음을 0.05초마다 '무슨 음을 냈나'로 바꿔 {id}.pitch.json에 둠.

- 계산은 NAS 뒤 작업(karaoke._pitch_loop)에서 녹음이 들어올 때 한 번. 화면은 곡 구간만 받아 그래프·지금 음·음역을 보여 줌
- 방법: YIN (de Cheveigné & Kawahara 2002). ffmpeg로 8kHz 한 채널로 풀어 흘려 읽으며 60초씩 numpy로 계산 (메모리 적게)
- 노래방 녹음이라 반주도 같이 들어감: 소리가 작은 곳·음이 또렷하지 않은 곳·0.2초도 안 되는 튀는 음은 '음 없음'으로 비움.
  0.2초 이하로 끊긴 곳은 앞뒤 음이 가까우면 이어 줌 (그래프 선이 잘게 끊기지 않게)
- 저장: {'step': 0.05, 'ver': VER, 'v': [음 × 10 (MIDI, 라4 = 690), 0 = 음 없음, ...]}. 실패하면 {'step', 'ver', 'v': [], 'fail': true}
- numpy는 계산할 때만 씀 (없으면 available()이 False → 화면은 음정 칸을 숨김). 곡 구간 자르기·음역 요약은 numpy 없이
"""
import json
import os
import subprocess
import warnings

RATE = 8000                 # 풀어 읽는 표본 수 (목소리 기본음은 1kHz 아래라 충분)
HOP = 400                   # 0.05초
STEP = HOP / RATE
W = 320                     # 비교 창 0.04초
FMIN, FMAX = 70.0, 1000.0   # 찾는 음 범위 (낮은 도#2 ~ 높은 시5 언저리)
TAU_MIN = int(RATE / FMAX)
TAU_MAX = int(RATE / FMIN) + 1
FRAME = W + TAU_MAX         # 한 칸에 필요한 표본
THRESH = 0.15               # YIN 문턱: 이보다 작은 첫 골짜기
CLEAR = 0.4                 # 고른 골짜기가 이보다 깊어야 '음이 또렷함' (반주가 섞인 노래방 녹음 42번으로 맞춤: 0.22면 15%만 잡혀 선이 끊김)
QUIET = 0.12                # 녹음에서 큰 소리(상위 5%)의 이만큼도 안 되면 '조용함'
MIN_RUN = 4                 # 이만큼(0.2초) 안 이어지는 음은 튄 것으로 봄
GAP = 4                     # 이만큼(0.2초) 이하로 끊긴 곳은 앞뒤 음이 GAP_JUMP 안이면 이어 줌
GAP_JUMP = 15               # 반음 1.5개 (음 × 10)
CHUNK = 1200                # 한 번에 계산하는 칸 수 (60초)
SUMMARY_MIN = 40            # 음역 요약에 필요한 음 칸 (2초)
VER = 2                     # 계산 기준을 바꾸면 올림 → 웹서버 시작 때 다른 판으로 계산한 파일은 다시 계산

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
def _frames(np, x, n):
    """x의 앞 n칸 → (MIDI 음(못 찾으면 nan), 또렷함(작을수록 또렷), 소리 크기)"""
    view = np.lib.stride_tricks.sliding_window_view(x[:(n - 1) * HOP + FRAME], FRAME)[::HOP][:n]
    base = view[:, :W]
    d = np.zeros((n, TAU_MAX + 1), dtype=np.float32)
    for tau in range(1, TAU_MAX + 1):
        diff = base - view[:, tau:tau + W]
        d[:, tau] = np.einsum('ij,ij->i', diff, diff)
    # 누적 평균으로 나눈 차이 (CMNDF)
    cum = np.cumsum(d[:, 1:], axis=1)
    cm = np.ones_like(d)
    cm[:, 1:] = d[:, 1:] * np.arange(1, TAU_MAX + 1, dtype=np.float32) / np.maximum(cum, 1e-9)
    rows = np.arange(n)
    part = cm[:, TAU_MIN:TAU_MAX]
    below = part < THRESH
    first = np.where(below.any(axis=1), below.argmax(axis=1), part.argmin(axis=1)) + TAU_MIN
    for _ in range(TAU_MAX):   # 골짜기 바닥까지 (문턱 아래로 들어간 뒤 더 내려가는 동안)
        nxt = np.minimum(first + 1, TAU_MAX - 1)
        go = cm[rows, nxt] < cm[rows, first]
        if not go.any():
            break
        first = np.where(go, nxt, first)
    # 이웃 세 점으로 골짜기 바닥을 더 곱게
    a, b, c = cm[rows, first - 1], cm[rows, first], cm[rows, np.minimum(first + 1, TAU_MAX)]
    den = a - 2 * b + c
    shift = np.where(np.abs(den) > 1e-9, 0.5 * (a - c) / np.where(np.abs(den) > 1e-9, den, 1), 0)
    tau = first + np.clip(shift, -1, 1)
    with np.errstate(divide='ignore', invalid='ignore'):
        midi = 69 + 12 * np.log2(RATE / tau / 440.0)
    rms = np.sqrt(np.mean(base.astype(np.float64) ** 2, axis=1))
    return midi, b, rms


def _clean(np, midi, clear, rms):
    """조용한 곳·또렷하지 않은 곳·튀는 음을 지우고 살짝 고르게 → 저장할 정수 목록"""
    if not len(midi):
        return []
    loud = np.percentile(rms, 95) if len(rms) else 0
    ok = (clear < CLEAR) & (rms >= QUIET * loud) & np.isfinite(midi) & (loud > 0)
    v = np.where(ok, midi, np.nan)
    # 5칸 가운데값 (한두 칸 옥타브 튐을 누름). 음 없는 칸은 그대로
    pad = np.concatenate([[np.nan] * 2, v, [np.nan] * 2])
    win = np.lib.stride_tricks.sliding_window_view(pad, 5)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', RuntimeWarning)   # 모두 nan인 창
        med = np.nanmedian(win, axis=1)
    v = np.where(np.isnan(v), np.nan, med)
    out = [0 if np.isnan(x) else int(round(x * 10)) for x in v]
    # 짧게 이어진 음 덩어리(앞뒤가 음 없음이거나 반음 3개 넘게 뛰는 곳으로 나눔)는 지움
    i, n = 0, len(out)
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


def analyze(samples):
    """8kHz 한 채널 표본(-1~1 float) → 저장할 정수 목록 (시험·짧은 것용, 한 번에)"""
    import numpy as np
    x = np.asarray(samples, dtype=np.float32)
    n = (len(x) - FRAME) // HOP + 1 if len(x) >= FRAME else 0
    if n <= 0:
        return []
    parts = [_frames(np, x[k * HOP:], min(CHUNK, n - k)) for k in range(0, n, CHUNK)]
    return _clean(np, *(np.concatenate(p) for p in zip(*parts)))


def compute(ffmpeg, src, dst):
    """src 녹음 → dst(.pitch.json). ffmpeg로 풀어 흘려 읽음. 실패하면 fail 표시를 남김 (같은 녹음을 되풀이해 붙잡지 않게)"""
    import numpy as np
    proc = subprocess.Popen([ffmpeg, '-hide_banner', '-nostdin', '-v', 'error', '-i', src, '-ac', '1', '-ar', str(RATE),
                             '-f', 's16le', '-'], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    got, buf = [], np.zeros(0, dtype=np.float32)
    try:
        while True:
            data = proc.stdout.read(CHUNK * HOP * 2)
            if data:
                buf = np.concatenate([buf, np.frombuffer(data[:len(data) // 2 * 2], dtype='<i2').astype(np.float32) / 32768.0])
            n = (len(buf) - FRAME) // HOP + 1 if len(buf) >= FRAME else 0
            if n and (n >= CHUNK or not data):
                n = min(n, CHUNK)
                got.append(_frames(np, buf, n))
                buf = buf[n * HOP:]
                continue
            if not data:
                break
    finally:
        proc.stdout.close()
        proc.wait(timeout=60)
    v = _clean(np, *(np.concatenate(p) for p in zip(*got))) if got else []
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
# 곡 구간 (numpy 없이)
# ==========================================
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
