"""노래 음정을 NAS에서 더 정확하게: 목소리 분리(Spleeter) + 음 찾기(RMVPE). fmkorea-pitch 컨테이너의 pitch_worker.py가 부름.

- 왜: 노래방 녹음은 반주가 크게 들어가서 빠른 계산(karaoke_pitch)은 반주 음을 목소리로 읽음. 메인PC의 정밀 계산(tools/pitch_hq)은
  PC를 켜서 돌려야 하므로, 그 전에도 쓸 만한 결과가 나오게 NAS가 할 수 있는 만큼 가벼운 모델로 계산해 둠
- 메인PC 결과와 비교 (2026-12-22, 앱 녹음 3개에서 20초씩 24곳, NAS에서 잼). 음이 맞은 비율 / 목소리 없는 곳에 음을 그린 비율:
  빠른 계산 54% / 28% · RMVPE만 77% / 31% · Spleeter + RMVPE 84% / 6%. 1시간 녹음에 약 50분 (Celeron J3355)
  더 무거운 분리(UVR-MDX-NET Voc_FT)는 6초 소리에 3분 넘게 걸려 못 씀. 원음과 분리한 목소리의 결과를 합치는 것은 거의 이득이 없었음
- 파일: output/karaoke/{녹음 id}.pitch.sep.json · song-{곡 id}.pitch.sep.json (빠른 계산과 같은 꼴에 'by': 'nas').
  화면(karaoke.pitch)은 메인PC 것 → 이것 → 빠른 계산 순서로 씀

계산 (메모리 한도 640MB 안에서: 분리와 음 찾기를 따로 도는 프로세스로 나누고, 녹음은 조금씩 흘려 읽음)
- separate: ffmpeg로 44.1kHz 한 채널 → STFT(4096, 1024칸씩) → 512칸(11.9초)마다 Spleeter의 목소리·반주 세기 → 목소리² / (목소리² + 반주²)만큼만 남김
  → 16kHz로 줄여 임시 파일에. 0.05초 칸마다 목소리 크기도 남김
- notes: 20초씩(앞뒤 1.5초 겹쳐) RMVPE → 목소리가 녹음 큰 쪽(상위 5%)보다 VOICE_DB 안인 칸만 음으로 → 0.1초 이하로 끊긴 곳 잇기.
  세기 문턱·크기 문턱·잇기는 tools/pitch_hq와 같은 값 (정답 세트로 고른 것)

모델 (output/pitch_models, 약 440MB. git에는 없음): 처음 한 번 인터넷이 되는 웹서버 컨테이너에서 받음
  sudo docker exec fmkorea-web python /app/app/karaoke_sep.py download
- RMVPE는 그대로 열면 메모리를 700MB 넘게 써서 죽음 → 받을 때 숫자를 따로 둔 꼴(rmvpe.ext.onnx + .data)로 옮겨 적어 두고
  파일에서 바로 읽음(mmap). 옮긴 뒤에는 원본을 지움
"""
import hashlib
import mmap
import os
import shutil
import subprocess
import sys

from config import OUTPUT_DIR
import karaoke_pitch

VER = 1                     # 계산 방법·기준을 바꾸면 올림 → 작업기가 예전 판으로 계산한 것을 다시 계산
STEP = 0.05
SR = 44100
CELL = int(SR * STEP)       # 0.05초
# 분리 (Spleeter 2stems)
FFT, HOP = 4096, 1024
BLOCK, BINS = 512, 1024     # 모델이 한 번에 보는 칸 수 · 주파수 수 (11kHz까지, 그 위는 버림)
UNIT = 2                    # 이만큼의 묶음(23.8초)마다 소리 크기를 LEVEL로 맞춰 모델에 넣음 (결과는 원래 크기로)
LEVEL = 0.1
# 음 찾기 (RMVPE)
RM_SR, RM_HOP, RM_FFT, RM_TH = 16000, 160, 1024, 0.03
PER = 5                     # 0.05초 한 칸에 RMVPE 칸(0.01초)이 몇 개인지
CHUNK, CTX = 2000, 150      # 한 번에 보는 길이·앞뒤 겹침 (0.01초 칸)
VOICE_DB = -32              # 목소리 크기 문턱 (녹음 상위 5% 대비 dB)
GAP, GAP_JUMP = 2, 15       # 0.1초 이하로 끊긴 곳은 앞뒤 음이 반음 1.5개 안이면 이어 줌

MODEL_DIR = os.path.join(OUTPUT_DIR, 'pitch_models')
RMVPE_SRC, RMVPE = 'rmvpe.onnx', 'rmvpe.ext.onnx'      # 받은 것 · 숫자를 rmvpe.ext.onnx.data로 옮긴 것
VOCALS, ACCOMP = 'vocals.onnx', 'accompaniment.onnx'
DOWNLOADS = {
    RMVPE_SRC: ('https://huggingface.co/lj1995/VoiceConversionWebUI/resolve/main/rmvpe.onnx',
                '5370e71ac80af8b4b7c793d27efd51fd8bf962de3a7ede0766dac0befa3660fd'),
    'spleeter.tar.bz2': ('https://github.com/k2-fsa/sherpa-onnx/releases/download/source-separation-models/sherpa-onnx-spleeter-2stems.tar.bz2',
                         'e26401d9c1801f43c0229731d78d32c2e80085e3aceedeb25f29d2de5fa68ca2'),
}


# ==========================================
# 모델 파일
# ==========================================
def model_path(name):
    return os.path.join(MODEL_DIR, name)


def ready(*names):
    """모델 파일이 다 있는지 (names: 그중 일부만)"""
    return all(os.path.isfile(model_path(n)) for n in names or (VOCALS, ACCOMP, RMVPE + '.data', RMVPE))


def download():
    """없는 모델만 받아 sha256을 확인하고 제자리에 둠. 인터넷이 되는 곳(웹서버 컨테이너)에서"""
    import tarfile
    import requests
    os.makedirs(MODEL_DIR, exist_ok=True)

    def get(name):
        url, want = DOWNLOADS[name]
        part, h = model_path(name + '.part'), hashlib.sha256()
        with requests.get(url, stream=True, timeout=60) as r, open(part, 'wb') as f:
            r.raise_for_status()
            for data in r.iter_content(1 << 20):
                f.write(data)
                h.update(data)
        if h.hexdigest() != want:
            os.remove(part)
            raise RuntimeError(f'{name}: 받은 파일이 예상과 달라요 (sha256 {h.hexdigest()})')
        os.replace(part, model_path(name))
        print(f'{name}: 받음 ({os.path.getsize(model_path(name)) / 2**20:.0f}MB, sha256 맞음)', flush=True)

    if not ready(VOCALS, ACCOMP):
        tar = 'spleeter.tar.bz2'
        get(tar)
        with tarfile.open(model_path(tar), 'r:bz2') as t:
            for name in (VOCALS, ACCOMP):          # 압축 안의 이 두 파일만, 정한 이름으로
                with t.extractfile('sherpa-onnx-spleeter-2stems/' + name) as src, open(model_path(name + '.part'), 'wb') as dst:
                    shutil.copyfileobj(src, dst)
                os.replace(model_path(name + '.part'), model_path(name))
        os.remove(model_path(tar))
    if not ready(RMVPE + '.data', RMVPE):
        get(RMVPE_SRC)
        externalize(model_path(RMVPE_SRC), model_path(RMVPE))
        os.remove(model_path(RMVPE_SRC))
    print('모델 준비됨', flush=True)


def _varint(buf, pos):
    n = shift = 0
    while True:
        byte = buf[pos]
        pos += 1
        n |= (byte & 0x7f) << shift
        if byte < 0x80:
            return n, pos
        shift += 7


def _fields(buf, pos, end):
    """protobuf 묶음 안의 칸마다 (번호, 시작, 값 시작, 끝)"""
    while pos < end:
        start = pos
        key, pos = _varint(buf, pos)
        kind = key & 7
        if kind == 0:
            stop = _varint(buf, pos)[1]
        elif kind == 2:
            size, pos = _varint(buf, pos)
            stop = pos + size
        elif kind in (1, 5):
            stop = pos + (8 if kind == 1 else 4)
        else:
            raise ValueError(f'모르는 protobuf 꼴 {kind}')
        if stop > end:
            raise ValueError('protobuf 묶음이 중간에 끊김')
        yield key >> 3, start, pos, stop
        pos = stop


def _number(n):
    out = bytearray()
    while n > 0x7f:
        out.append(n & 0x7f | 0x80)
        n >>= 7
    return bytes(out + bytes([n]))


def _field(num, data):
    return _number(num << 3 | 2) + _number(len(data)) + data


def externalize(src, dst):
    """ONNX 파일의 큰 숫자 덩어리(1KB 넘는 initializer)를 dst + '.data'로 옮겨 적고 모델에는 자리만 남김 (ONNX external data).
    이렇게 두면 실행기가 숫자를 메모리에 올리지 않고 파일에서 바로 읽음. 파일을 흘려 읽고 쓰므로 메모리를 거의 안 씀
    (실행기로 바꿔 저장하면 800MB를 써서 NAS 전체가 느려졌음). 번호는 onnx.proto: 모델.graph 7, graph.initializer 5, tensor.raw_data 9"""
    name = os.path.basename(dst) + '.data'
    with open(src, 'rb') as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m, open(dst + '.data.part', 'wb') as data:
        model = []
        for num, start, pos, stop in _fields(m, 0, len(m)):
            if num != 7:
                model.append(m[start:stop])
                continue
            graph = []
            for num2, start2, pos2, stop2 in _fields(m, pos, stop):
                raw = next(((p, e) for n, _, p, e in _fields(m, pos2, stop2) if n == 9 and e - p > 1024), None) if num2 == 5 else None
                if not raw:
                    graph.append(m[start2:stop2])
                    continue
                data.write(bytes(-data.tell() % 4096))          # 파일에서 바로 읽으려면 4096의 배수 자리에
                at = data.tell()
                for k in range(raw[0], raw[1], 1 << 20):
                    data.write(m[k:min(k + (1 << 20), raw[1])])
                tensor = [m[s:e] for n, s, _, e in _fields(m, pos2, stop2) if n != 9]
                for key, value in (('location', name), ('offset', str(at)), ('length', str(raw[1] - raw[0]))):
                    tensor.append(_field(13, _field(1, key.encode()) + _field(2, value.encode())))
                tensor.append(_number(14 << 3) + _number(1))     # data_location = EXTERNAL
                graph.append(_field(5, b''.join(tensor)))
            model.append(_field(7, b''.join(graph)))
    with open(dst + '.part', 'wb') as out:
        out.write(b''.join(model))
    os.replace(dst + '.data.part', dst + '.data')
    os.replace(dst + '.part', dst)


def _session(path, plain=False):
    """plain: 모델을 다듬지 않고 숫자를 파일에서 바로 읽음 (externalize한 것, 메모리를 덜 씀)"""
    import onnxruntime as ort
    o = ort.SessionOptions()
    o.log_severity_level = 3
    o.intra_op_num_threads, o.inter_op_num_threads = os.cpu_count() or 2, 1
    o.enable_cpu_mem_arena = o.enable_mem_pattern = False       # 쓴 메모리를 쥐고 있지 않게
    if plain:
        o.graph_optimization_level = ort.GraphOptimizationLevel.ORT_DISABLE_ALL
        o.add_session_config_entry('session.disable_prepacking', '1')
    return ort.InferenceSession(path, o, providers=['CPUExecutionProvider'])


def check():
    """RMVPE에 라3(220Hz) 소리를 넣어 라3으로 읽는지. 아니면 오류 (모델이 잘못됐는데 녹음마다 실패로 적히지 않게 먼저 봄)"""
    import numpy as np
    t = np.arange(2 * RM_SR) / RM_SR
    x = sum(0.2 / k * np.sin(2 * np.pi * 220 * k * t) for k in range(1, 9)).astype(np.float32)
    h = _hidden(np, _session(model_path(RMVPE), plain=True), _mel_filter(np), _hann(np, RM_FFT), np.pad(x, RM_FFT // 2), 200)
    midi = _midi(np, h[50:150])
    if not np.all(np.abs(midi - 57) < 0.5):
        raise RuntimeError(f'모델이 라3을 {np.median(midi):.1f}(MIDI)로 읽음')


# ==========================================
# 목소리 분리
# ==========================================
def _hann(np, n):
    return (0.5 - 0.5 * np.cos(2 * np.pi * np.arange(n) / n)).astype(np.float32)


def split(blocks, vocals, accomp):
    """44.1kHz 한 채널 소리 조각들(길이는 제각각) → 목소리만 남긴 조각들 (모두 이으면 길이가 같음).
    vocals·accomp: 소리 세기 (2, 1, BLOCK, BINS) → 그중 목소리·반주의 세기 (같은 꼴)"""
    import numpy as np
    w = _hann(np, FFT)
    want = (BLOCK * UNIT - 1) * HOP + FFT
    x, tail = np.zeros(FFT // 2, np.float32), np.zeros(FFT - HOP, np.float32)
    blocks, end = iter(blocks), False
    total, sent, skip = 0, 0, FFT // 2            # 받은 표본 수 · 내보낸 표본 수 · 앞에 채운 0
    while True:
        got = [x]
        have = len(x)
        while not end and have < want:
            b = next(blocks, None)
            if b is None:
                end, b = True, np.zeros(FFT, np.float32)
            else:
                total += len(b)
            got.append(b)
            have += len(b)
        x = np.concatenate(got)
        t = min((len(x) - FFT) // HOP + 1, BLOCK * UNIT) if len(x) >= FFT else 0
        if t <= 0 or sent >= total and end:
            return
        spec = np.fft.rfft(np.lib.stride_tricks.sliding_window_view(x[:(t - 1) * HOP + FFT], FFT)[::HOP] * w, axis=1)
        gain = LEVEL / max(float(np.sqrt(np.mean(np.square(x[:t * HOP])))), 1e-6)
        mag = (np.abs(spec[:, :BINS]) * gain).astype(np.float32)
        for a in range(0, t, BLOCK):
            m = mag[a:a + BLOCK]
            q = np.broadcast_to(np.pad(m, ((0, BLOCK - len(m)), (0, 0))), (2, 1, BLOCK, BINS)).copy()
            v, o = (f(q).mean(axis=0)[0][:len(m)] ** 2 for f in (vocals, accomp))
            spec[a:a + BLOCK, :BINS] *= (v + 5e-11) / (v + o + 1e-10)
        spec[:, BINS:] = 0
        y = np.fft.irfft(spec, n=FFT, axis=1).astype(np.float32) * w
        out = np.zeros(t * HOP + FFT - HOP, np.float32)
        out[:FFT - HOP] = tail
        for i in range(t):
            out[i * HOP:i * HOP + FFT] += y[i]
        out, tail, x = out[:t * HOP] / 1.5, out[t * HOP:], x[t * HOP:]      # 1.5: 창² 네 개를 겹쳐 더한 값
        cut = min(skip, len(out))
        out, skip = out[cut:][:total - sent], skip - cut
        sent += len(out)
        if len(out):
            yield out


class Loudness:
    """목소리 조각을 받아 0.05초 칸마다 둘레 0.1초(그 칸과 앞 칸) 크기를 냄"""
    def __init__(self):
        self.rest, self.sums = None, []

    def add(self, y):
        import numpy as np
        sq = np.square(y, dtype=np.float64)
        sq = sq if self.rest is None else np.concatenate([self.rest, sq])
        k = len(sq) // CELL
        self.sums.append(sq[:k * CELL].reshape(k, CELL).sum(axis=1))
        self.rest = sq[k * CELL:]

    def rms(self):
        import numpy as np
        e = np.concatenate(self.sums) if self.sums else np.zeros(0)
        return np.sqrt((e + np.concatenate([[0.0], e[:-1]])[:len(e)]) / (2 * CELL))


def separate(src, work):
    """src 녹음 → work.f32 (16kHz 목소리) · work.npy (0.05초 칸마다 목소리 크기)"""
    import numpy as np
    models = [_session(model_path(n)) for n in (VOCALS, ACCOMP)]
    run = [lambda q, s=s, name=s.get_inputs()[0].name: s.run(None, {name: q})[0] for s in models]
    base = ['ffmpeg', '-hide_banner', '-v', 'error']
    dec = subprocess.Popen(base + ['-nostdin', '-i', src, '-ac', '1', '-ar', str(SR), '-f', 'f32le', '-'],
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    enc = subprocess.Popen(base + ['-y', '-f', 'f32le', '-ar', str(SR), '-ac', '1', '-i', '-', '-ar', str(RM_SR), '-f', 'f32le', work + '.f32'],
                           stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)

    def blocks():
        while data := dec.stdout.read(SR * 4 * 4):
            yield np.frombuffer(data[:len(data) // 4 * 4], dtype='<f4')

    loud = Loudness()
    for y in split(blocks(), *run):
        enc.stdin.write(y.astype('<f4').tobytes())
        loud.add(y)
    enc.stdin.close()
    if dec.wait() or enc.wait():
        raise RuntimeError(f'ffmpeg 실패 (풀기 {dec.returncode} · 줄이기 {enc.wait()})')
    np.save(work + '.npy', loud.rms())


# ==========================================
# 음 찾기
# ==========================================
def _mel_filter(np):
    """librosa.filters.mel(sr=16000, n_fft=1024, n_mels=128, fmin=30, fmax=8000, htk=True)과 같은 값 (RMVPE가 배운 입력)"""
    f = np.linspace(0, RM_SR / 2, RM_FFT // 2 + 1)
    edge = 700 * (10 ** (np.linspace(np.log10(1 + 30 / 700), np.log10(1 + 8000 / 700), 130)) - 1)
    d, r = np.diff(edge), edge[:, None] - f[None, :]
    w = np.maximum(0, np.minimum(-r[:-2] / d[:-1, None], r[2:] / d[1:, None]))
    return (w * (2 / (edge[2:] - edge[:-2]))[:, None]).astype(np.float32)


def _hidden(np, sess, mel, w, x, n):
    """16kHz 소리(첫 칸 가운데보다 RM_FFT/2 앞에서 시작) → n칸(0.01초)의 음마다 세기 (n, 360)"""
    fr = np.lib.stride_tricks.sliding_window_view(x, RM_FFT)[:(n - 1) * RM_HOP + 1:RM_HOP] * w
    m = np.log(np.maximum(mel @ np.abs(np.fft.rfft(fr, axis=1)).T, 1e-5)).astype(np.float32)
    return sess.run(None, {sess.get_inputs()[0].name: np.pad(m, ((0, 0), (0, -n % 32)))[None]})[0][0][:n]


def _midi(np, h):
    """음마다 세기 → 가장 센 음 둘레 9칸의 무게 평균 (MIDI). 세기가 RM_TH 아래면 0"""
    cents = np.pad(20 * np.arange(360) + 1997.3794084376191, (4, 4))
    idx = h.argmax(axis=1)[:, None] + np.arange(9)[None, :]
    w = np.take_along_axis(np.pad(h, ((0, 0), (4, 4))), idx, axis=1)
    c = (w * cents[idx]).sum(axis=1) / np.maximum(w.sum(axis=1), 1e-9)
    return np.where(h.max(axis=1) > RM_TH, 69 + 12 * np.log2(10 * 2 ** (c / 1200) / 440), 0)


def find_notes(sess, voice, rms):
    """16kHz 목소리 + 0.05초 칸마다 크기 → 저장할 정수 목록 (음 × 10, 0 = 음 없음)"""
    import numpy as np
    n = len(rms)
    if not n or not rms.max() > 0:
        return [0] * n
    loud = rms >= max(np.percentile(rms, 95), 1e-9) * 10 ** (VOICE_DB / 20)
    mel, w, half = _mel_filter(np), _hann(np, RM_FFT), RM_FFT // 2
    midi = np.zeros(n)
    for a in range(0, n * PER, CHUNK):
        b = min(a + CHUNK, n * PER)
        if not loud[a // PER:b // PER].any():      # 목소리가 없는 곳은 계산하지 않음 (어차피 지움)
            continue
        lo, hi = max(0, a - CTX), min(n * PER, b + CTX)
        s, e = lo * RM_HOP - half, (hi - 1) * RM_HOP + half
        x = np.asarray(voice[max(s, 0):max(e, 0)], dtype=np.float32)
        x = np.pad(x, (max(-s, 0), 0))
        x = np.pad(x, (0, e - s - len(x)))
        midi[a // PER:b // PER] = _midi(np, _hidden(np, sess, mel, w, x, hi - lo)[a - lo:b - lo:PER])
    return join([int(round(m * 10)) if ok and m > 0 else 0 for m, ok in zip(midi, loud)])


def join(v):
    """짧게 끊긴 곳은 앞뒤 음이 가까우면 이어 줌"""
    i, n = 0, len(v)
    while i < n:
        if v[i]:
            i += 1
            continue
        j = i
        while j < n and not v[j]:
            j += 1
        if 0 < i and j < n and j - i <= GAP and abs(v[j] - v[i - 1]) <= GAP_JUMP:
            a, b = v[i - 1], v[j]
            for k in range(i, j):
                v[k] = round(a + (b - a) * (k - i + 1) / (j - i + 1))
        i = j
    return v


def notes(work, dst):
    """separate가 남긴 두 파일 → dst (음정 파일)"""
    import numpy as np
    rms = np.load(work + '.npy')
    voice = np.memmap(work + '.f32', dtype='<f4', mode='r') if os.path.getsize(work + '.f32') else np.zeros(0, np.float32)
    v = find_notes(_session(model_path(RMVPE), plain=True), voice, rms)
    karaoke_pitch.write(dst, {'step': STEP, 'ver': VER, 'by': 'nas', 'v': v})


def main(argv):
    jobs = {'download': (download, 0), 'check': (check, 0), 'separate': (separate, 2), 'notes': (notes, 2)}
    job, count = jobs.get(argv[0] if argv else '', (None, 0))
    if not job or len(argv) != count + 1:
        print(__doc__, file=sys.stderr)
        return 2
    if argv[0] != 'download':
        # 다른 일에 늘 양보하고, NAS 메모리가 모자라면 이 프로세스부터 끝나게
        if hasattr(os, 'nice'):
            os.nice(19)
        try:
            with open('/proc/self/oom_score_adj', 'w') as f:
                f.write('1000')
        except OSError:
            pass
    job(*argv[1:])
    sys.stdout.flush()
    os._exit(0)       # 큰 모델을 하나씩 정리하느라 끝날 때 오래 걸리지 않게 (파일은 다 썼음)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
