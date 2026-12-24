"""노래 녹음 저절로 나누기: 소리만으로 곡과 곡 사이를 찾고, 전에 부른 곡이면 음정으로 제목을 맞힘 (밖으로 아무것도 안 보냄).

곡 나누기 (split·plan)
- 곡이 끝나면 700Hz 위 소리만 10~24dB 떨어짐. 저음(60~250Hz)은 옆방 소리 때문에 거의 안 떨어져서 전체 크기로는 놓침
  → 0.5초마다 700~7500Hz 세기(dB, levels)만 봄. 앞뒤 4초 가운데값이 노래할 때보다 15dB 넘게 낮은 채 6초를 넘기면 곡 사이
- 노래할 때 크기(기준)는 녹음마다 따로: 가운데값이 12dB를 넘는 동안의 가운데값
- 곡이 60초보다 짧아지는 나누기는 약한 골짜기부터 버림 (노래 중 조용한 간주)
- 2026-12-22 시험: 여러 곡짜리 녹음 6개(32곡)의 곡 수가 모두 맞음. 녹음을 하나씩 빼고 시험해 곡 사이 27곳 중 25곳, 잘못 0.
  한 곡짜리 녹음 151개 중 3개를 잘못 나눔
- 사람이 누른 자리(marks)는 그대로 지킴: 누른 자리 가까이에 찾은 사이가 있으면 경계는 누른 자리, 사이는 빼 두기만.
  '아직 안 끝났어요'를 누른 자리(joins)의 사이는 나누지도 빼지도 않음

제목 맞히기 (slim·fit·best)
- 음정 줄을 0.25초 가운데값으로 줄여, 그 전에 부른 곡들과 앞뒤 40초까지 밀고 키 차이(반음 정수)를 맞춰 견줌.
  둘 다 목소리가 있는 자리 중 0.6반음 안에 드는 비율이 SAME을 넘으면 같은 곡
- 2026-12-23 시험 (여기서 나눈 곡 그대로, 빠른 음정으로): 전에 부른 25곡 중 24곡 맞음, 틀리게 넣은 것 0
- 견줄 줄은 곡마다 바이트 하나씩(0.2반음 칸, 0 = 목소리 없음)으로 줄여 휴대폰에도 보냄 (녹음하면서 제목 맞히기)

휴대폰의 실시간 나누기(앱 1.71부터, SongSplit.java)는 앞의 소리만 보므로 방법이 조금 다름. 올린 뒤 여기서 전체를 보고 다시 나눔
"""
import subprocess

RATE = 16000
N = 1024                    # FFT 창 (0.064초)
HOP = 500
PER = 16                    # 0.5초 한 칸에 FFT 몇 개
STEP = PER * HOP / RATE     # 0.5초
LOW, HIGH = 700, 7500       # 보는 소리 높이 (Hz)
CHUNK_SECONDS = 30

SMOOTH = 8                  # 가운데값 창 (칸, 4초)
DROP = 15.0                 # 노래할 때보다 이만큼(dB) 낮으면 '조용함'
GAP_SECONDS = 6.0           # 이만큼 넘게 이어져야 곡 사이
JOIN_SECONDS = 6.0          # 조용한 곳 둘 사이의 소리가 이보다 짧으면 하나로 (점수 소리·안내 말)
SONG_SECONDS = 60.0         # 곡은 적어도 이만큼
PRIOR = 28.0                # 노래할 때 크기의 보통값 (소리가 너무 적어 못 잴 때)
EDGE_SECONDS = 20.0         # 맨 앞 이 안에서 시작한 조용한 곳은 '첫 곡 기다림'
MIN_SECONDS = 90.0          # 이보다 짧은 녹음은 나누지 않음
KEEP_BEFORE = 1.0           # 빼 둘 때 앞 곡 끝에 남기는 여유
KEEP_AFTER = 4.0            #   새 곡 앞에 남기는 여유 (전주가 조용하게 시작하는 곡이 있어 넉넉히)
CUT_SECONDS = 3.0           # 이보다 짧으면 빼지 않음
MARK_BEFORE, MARK_AFTER = 15.0, 45.0   # 누른 자리가 사이 앞 15초 ~ 뒤 45초 안이면 그 사이를 누른 것 (늦게 누름)
JOIN_NEAR = 12.0

SLIM = 0.25                 # 제목 맞히기 칸 (초)
LAGS = 160                  # 앞뒤로 미는 칸 (40초)
OVERLAP = 120               # 둘 다 목소리가 있는 칸이 이만큼(30초)은 겹쳐야 견줌
VOICED = 160                # 견줄 곡에 목소리가 있는 칸이 이만큼(40초)은 있어야
NEAR = 0.6                  # 반음
SAME = 0.35                 # 이만큼 맞으면 같은 곡 (시험에서 다른 곡은 0.31까지, 같은 곡은 대개 0.38 위)
BYTE_LO, BYTE_PER = 36.0, 5   # 바이트 1 = 도2, 한 칸 0.2반음
KEYS = 40


# ==========================================
# 소리 세기
# ==========================================
def _window(np):
    f = np.fft.rfftfreq(N, 1 / RATE)
    return np.hanning(N).astype(np.float32), (f >= LOW) & (f < HIGH)


def _levels(np, x, win, band):
    """x: (칸 수 × 8000 + 여유) 표본 → 0.5초 칸마다 700~7500Hz 세기 (dB)"""
    n = (len(x) - N) // HOP + 1
    k = n // PER
    fr = np.lib.stride_tricks.as_strided(x, (k * PER, N), (x.strides[0] * HOP, x.strides[0]))
    p = np.abs(np.fft.rfft(fr * win, axis=1)[:, band]) ** 2
    return 10 * np.log10(p.sum(1).reshape(k, PER).mean(1) + 1e-9)


def levels(ffmpeg, src):
    """녹음 파일 → 0.5초마다 700Hz 위 소리 세기 [dB]. 30초씩 흘려 읽음 (메모리 적게)"""
    import numpy as np
    win, band = _window(np)
    proc = subprocess.Popen([ffmpeg, '-hide_banner', '-nostdin', '-v', 'error', '-threads', '1', '-i', src, '-ac', '1', '-ar', str(RATE),
                             '-f', 's16le', '-'], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    out, tail, left = [], np.zeros(0, np.float32), b''
    try:
        while True:
            data = proc.stdout.read(RATE * 2 * CHUNK_SECONDS)
            if not data:
                break
            data = left + data
            left = data[len(data) // 2 * 2:]
            x = np.concatenate([tail, np.frombuffer(data[:len(data) // 2 * 2], '<i2').astype(np.float32) / 32768])
            k = (len(x) - (N - HOP)) // (PER * HOP)
            if k <= 0:
                tail = x
                continue
            use = k * PER * HOP
            out.append(_levels(np, x[:use + N - HOP], win, band))
            tail = x[use:]
    finally:
        proc.stdout.close()
        proc.wait(timeout=60)
    return np.round(np.concatenate(out), 1).tolist() if out else []


# ==========================================
# 곡 나누기
# ==========================================
def split(level):
    """0.5초마다 세기 → ((맨 앞 조용한 곳 시작, 첫 곡 시작), [(사이 시작, 새 곡 시작)], 마지막 곡 끝) 초"""
    import numpy as np
    x = np.asarray(level, float)
    n = len(x)
    if n < SMOOTH:
        return (0.0, 0.0), [], n * STEP
    pad = np.concatenate([np.full(SMOOTH // 2, x[0]), x, np.full(SMOOTH - 1 - SMOOTH // 2, x[-1])])
    m = np.median(np.lib.stride_tricks.sliding_window_view(pad, SMOOTH), axis=1)
    loud = m[m > PRIOR - 16]
    ref = float(np.median(loud)) if len(loud) > 60 else PRIOR
    low = m < ref - DROP
    runs, i = [], 0
    while i < n:
        if not low[i]:
            i += 1
            continue
        j = i
        while j < n and low[j]:
            j += 1
        depth = float(ref - m[i:j].min())
        if runs and (i - runs[-1][1]) * STEP < JOIN_SECONDS:
            runs[-1] = [runs[-1][0], j, max(depth, runs[-1][2])]
        else:
            runs.append([i, j, depth])
        i = j
    quiet, lead, tail, mid = 0, 0, n, []
    for a, b, depth in runs:
        if a <= EDGE_SECONDS / STEP and (b - a) * STEP >= CUT_SECONDS:
            quiet, lead = a, b                             # 첫 곡을 고르는 동안
        elif b >= n - 2:
            tail = a                                       # 마지막 곡이 끝난 뒤
        elif (b - a) * STEP >= GAP_SECONDS:
            mid.append((a, b, depth * min(1, (b - a) * STEP / 15)))
    while mid:
        edge = [lead] + [t for a, b, _ in mid for t in (a, b)] + [tail]
        short = [k // 2 for k in range(0, len(edge), 2) if (edge[k + 1] - edge[k]) * STEP < SONG_SECONDS]
        if not short:
            break
        near = {j for k in short for j in (k - 1, k) if 0 <= j < len(mid)}
        mid.pop(min(near, key=lambda j: mid[j][2]))
    return (quiet * STEP, lead * STEP), [(a * STEP, b * STEP) for a, b, _ in mid], tail * STEP


def plan(level, duration, marks=(), joins=()):
    """세기 + 사람이 누른 자리 → {'starts': 곡 시작들 (첫 곡은 0), 'cuts': [(시작, 끝, 'lead'|'gap'|'tail')], 'found': 저절로 나눈 곳 수}"""
    (quiet, lead), gaps, tail = split(level)
    gaps = [g for g in gaps if not any(g[0] - JOIN_NEAR <= j <= g[1] + JOIN_NEAR for j in joins)]
    marks = sorted(m for m in marks if 0 < m < duration)
    starts, cuts, taken = {0.0}, [], set()
    for m in marks:
        starts.add(round(m, 1))
        near = [k for k, (a, b) in enumerate(gaps) if k not in taken and a - MARK_BEFORE <= m <= b + MARK_AFTER]
        if near:
            taken.add(min(near, key=lambda k: max(gaps[k][0] - m, m - gaps[k][1], 0)))
    found = 0
    for k, (a, b) in enumerate(gaps):
        if k not in taken:
            starts.add(round(b - KEEP_AFTER, 1))
            found += 1
        cuts.append((a + KEEP_BEFORE, b - KEEP_AFTER, 'gap'))
    first = min([m for m in marks] + [a for a, _ in gaps] + [duration])
    if lead and lead < first:
        cuts.append((quiet + KEEP_BEFORE if quiet > 5 else 0.0, lead - KEEP_AFTER, 'lead'))   # 앞에 소리가 있었으면 그 소리는 남김
    if tail < duration:
        cuts.append((tail + KEEP_BEFORE, duration, 'tail'))
    cuts = [(round(a, 1), round(b, 1) if kind != 'tail' else b, kind) for a, b, kind in cuts if b - a >= CUT_SECONDS]
    return {'starts': sorted(starts), 'cuts': sorted(cuts), 'found': found}


# ==========================================
# 제목 맞히기
# ==========================================
def slim(values, step=0.05):
    """음 × 10 줄 (0 = 음 없음) → 0.25초마다 바이트 하나 (0.2반음 칸, 0 = 목소리가 절반도 없음)"""
    import numpy as np
    k = max(1, round(SLIM / step))
    n = len(values) // k
    if not n:
        return b''
    a = np.sort(np.asarray(values[:n * k], float).reshape(n, k), axis=1)      # 음 없음(0)이 앞으로
    voiced = (a > 0).sum(1)
    mid = a[np.arange(n), np.minimum(k - 1, k - voiced + voiced // 2)]   # 음이 있는 것들의 가운데값
    b = np.clip(np.rint((mid - BYTE_LO * 10) * BYTE_PER / 10) + 1, 1, 255)   # 앱 SongMatch.slim과 똑같이
    return np.where(voiced * 2 >= k, b, 0).astype(np.uint8).tobytes()


def _notes(np, b):
    a = np.frombuffer(b, np.uint8).astype(np.float32)
    return np.where(a > 0, (a - 1) / BYTE_PER, np.nan)


def voiced(b):
    return len(b) - b.count(0)


def fit(q, r):
    """slim 줄 둘이 가장 잘 맞을 때 0.6반음 안에 드는 비율 (0~1). r을 앞뒤 40초 밀고 키 차이를 맞춤"""
    return match(q, r)[0]


def match(q, r):
    """slim 줄 둘을 가장 잘 맞춤 → (비율, 밀기, 키): q의 k칸 = r의 (k - 밀기)칸, q의 음 = r의 음 + 키(반음). 못 견주면 (0, 0, 0)"""
    import numpy as np
    q, r = _notes(np, q), _notes(np, r)
    keep = np.nonzero(~np.isnan(q))[0]                                        # 목소리 있는 칸만
    if len(keep) < OVERLAP:
        return 0.0, 0, 0
    wide = np.full(len(q) + 2 * LAGS, np.nan, np.float32)
    m = min(len(r), len(q) + LAGS)
    wide[LAGS:LAGS + m] = r[:m]
    lag = np.arange(2 * LAGS + 1)
    d = q[keep][None, :] - wide[lag[:, None] + keep[None, :]]                 # 줄마다 다른 밀기
    ok = ~np.isnan(d)
    n = ok.sum(1)
    if n.max() < OVERLAP:
        return 0.0, 0, 0
    d = np.where(ok, d, 0)
    key = np.clip(np.round(d), -KEYS, KEYS).astype(np.int64) + KEYS
    size = 2 * KEYS + 1
    count = np.bincount((lag[:, None] * size + key)[ok], minlength=len(lag) * size).reshape(len(lag), size)
    shift = count.argmax(1) - KEYS
    hit = ((np.abs(d - shift[:, None]) <= NEAR + 1e-4) & ok).sum(1)
    p = np.where(n >= OVERLAP, hit / np.maximum(n, 1), 0)
    k = int(p.argmax())
    return float(p[k]), LAGS - k, int(shift[k])


def best(q, songs, pause=None):
    """q(slim)와 가장 잘 맞는 곡: songs = [(제목, slim)] → (제목, 비율). 없으면 ('', 0). pause: 하나 견줄 때마다 부름 (다른 일에 양보)"""
    top = ('', 0.0)
    for title, r in songs:
        p = fit(q, r)
        if p > top[1]:
            top = (title, p)
        if pause:
            pause()
    return top
