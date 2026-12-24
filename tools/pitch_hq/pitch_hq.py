"""노래 음정 정밀 계산 — 이 PC가 맡음 (NAS 쪽은 app/karaoke_hq.py).

NAS(Celeron J3355, 메모리 1.8GB)의 빠른 계산(karaoke_pitch)은 노래방 반주 음을 목소리로 읽어서, 이 PC(GPU)가 녹음마다 한 번
목소리만 뽑고 그 목소리의 음을 찾아 NAS에 올림.

판 2 (2026-12-24): 분리 AI 다섯 · 음 찾기 AI 넷을 견줘 고른 짝 (output/pitch_eval/결과.md)
- 음은 kim(Kim Mel-Band Roformer, melband.py)으로 뽑은 목소리에서 RMVPE로 찾고, RMVPE가 놓친 칸만 FCPE로 채움
- 노래하는지는 Demucs(htdemucs_ft)와 kim의 목소리가 둘 다 클 때만. kim만 쓰면 간주의 악기를 목소리로 착각한 녹음이 있었음 (29번 간주의 70%)
- 반음의 절반 안으로 맞힌 비율, 판 1(Demucs + RMVPE) → 판 2: 합성 목소리 96.2 → 97.7%, 작은 합성 목소리 90.4 → 93.0%,
  진짜 목소리를 다른 간주에 얹은 것 94.8 → 96.8%, 그것을 작게 90.4 → 93.4%. 10.7분 녹음에 51초 → 83초
- 직접 들어 만든 정답 8곡(빠른 계산 73%, 판 1 96.3%, 판 2 94.7%)은 초안을 Demucs 목소리로 만들어 판 1 쪽에 유리하므로 분리 AI를 견주는 데 쓰지 말 것

계산
- ffmpeg로 44.1kHz 한 채널로 풀어 Demucs(CHUNK초씩, 앞뒤 CTX초 겹쳐)와 kim(8초씩 겹쳐)으로 따로 목소리를 뽑음
- kim 목소리를 16kHz로 줄여 RMVPE (0.01초마다 음, 세기 0.03 아래는 없음), 음이 없는 칸은 FCPE의 음으로 (세기 0.006 아래는 없음)
- 목소리 있음: 음이 있고, 두 목소리의 0.1초 크기가 모두 녹음 전체 큰 쪽(상위 5%)보다 VOICE_DB 안일 때
  (반주를 지운 뒤에도 남는 숨소리·에코 꼬리·악기를 음으로 그리지 않게)
- 0.05초 칸으로 맞춤 → GAP칸 이하로 끊긴 곳은 앞뒤 음이 가까우면 이어 줌 (MIN_RUN칸 안 되는 음 지우기는 1 = 안 함)
  정답 세트로 고름 (녹음 전체로 계산해 구간만 채점): 0.05초 칸 3칸 가운데값은 비브라토·미끄러지는 음을 반음 가까이 바꿔 5%p 잃고,
  0.15초 안 되는 음 지우기는 진짜 짧은 음만 지워 1.6%p 잃어서 둘 다 뺌 (반주를 지워서 튀는 음이 거의 없음) → 96.0%, 헛음 0%
- 저장 꼴은 NAS 빠른 계산과 같음: {'step': 0.05, 'ver': VER, 'v': [음 × 10 (MIDI, 라4 = 690), 0 = 음 없음]}

NAS와 주고받기: ssh(~/.ssh/config의 nas) → 컨테이너 안 karaoke_hq.py (todo · cat · put). 집 밖이라 NAS에 안 닿으면 그냥 끝냄.
새 녹음은 NAS(app/karaoke_pc.py)가 PC의 관리 프로그램(pc_agent/agent.py)에 맡겨 저절로 계산됨 (--only). 손으로는 판을 올려 모두 다시 할 때

실행 (처음 한 번 tools/pitch_hq/setup.ps1):
  .\\tools\\pitch_hq\\run.ps1                 할 일 모두 계산해 올림
  .\\tools\\pitch_hq\\run.ps1 --list          할 일만 보기
  .\\tools\\pitch_hq\\run.ps1 --only session:50,song:12   그것만 (이미 했어도 다시). 하나라도 실패하면 종료 코드 1
  .\\tools\\pitch_hq\\run.ps1 --file a.m4a    파일 하나 계산해 a.pitch.hq.json으로 (올리지 않음, 시험용)
"""
import argparse
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import time

import numpy as np

VER = 2                     # 계산 방법·기준을 바꾸면 올림 → 다음 실행 때 모든 녹음을 다시 계산
STEP = 0.05
SR = 44100                  # Demucs
CHUNK, CTX = 300, 5         # 한 번에 목소리를 뽑는 길이·앞뒤 겹침 (초)
RM_SR, RM_HOP, RM_TH = 16000, 160, 0.03
FC_TH, FC_PIECE = 0.006, 60 # FCPE 세기 문턱 · 한 번에 넣는 길이 (초, 앞뒤 1초 겹쳐)
VOICE_DB = -32              # 목소리 크기 문턱 (녹음 상위 5% 대비 dB)
MIN_RUN = 1                 # 이만큼 안 되는 음은 지움 (1 = 안 지움, 위 설명)
GAP, GAP_JUMP = 2, 15       # 0.1초 이하로 끊긴 곳은 앞뒤 음이 반음 1.5개 안이면 이어 줌
HERE = os.path.dirname(os.path.abspath(__file__))
MODEL = os.path.join(HERE, 'models', 'rmvpe.onnx')
KIM = os.path.join(HERE, 'models', 'kim.ckpt')
REMOTE = 'sudo -n /usr/local/bin/docker exec -i fmkorea-web python /app/app/karaoke_hq.py'


def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


# ==========================================
# 계산
# ==========================================
def decode(path):
    """ffmpeg → 44.1kHz 한 채널 float32"""
    out = subprocess.run(['ffmpeg', '-hide_banner', '-nostdin', '-v', 'error', '-i', path, '-ac', '1', '-ar', str(SR), '-f', 'f32le', '-'],
                         capture_output=True, check=True)
    return np.frombuffer(out.stdout, dtype='<f4').copy()


class Engine:
    def __init__(self):
        import librosa
        import onnxruntime as ort
        import torch
        import torchfcpe
        from demucs.pretrained import get_model
        import melband
        self.torch = torch
        self.dev = 'cuda' if torch.cuda.is_available() else 'cpu'
        self.demucs = get_model('htdemucs_ft').eval().to(self.dev)
        self.voc = self.demucs.sources.index('vocals')
        self.kim = melband.Kim(KIM, self.dev)
        with contextlib.redirect_stdout(io.StringIO()):                  # 꾸러미가 찍는 안내 글이 로그에 섞이지 않게
            self.fc = torchfcpe.spawn_bundled_infer_model(device=self.dev)   # 모델은 꾸러미 안에 들어 있음
        o = ort.SessionOptions()
        o.log_severity_level = 3
        self.rm = ort.InferenceSession(MODEL, o, providers=['CPUExecutionProvider'])
        self.mel = librosa.filters.mel(sr=RM_SR, n_fft=1024, n_mels=128, fmin=30, fmax=8000, htk=True)
        self.cents = np.pad(20 * np.arange(360) + 1997.3794084376191, (4, 4))
        log(f"준비: Demucs · kim · FCPE({self.dev}) · RMVPE(CPU)")

    def vocals(self, x):
        """44.1kHz 한 채널 → Demucs로 뽑은 목소리 (같은 길이). CHUNK초씩, 앞뒤 CTX초는 겹쳐 계산하고 버림"""
        from demucs.apply import apply_model
        torch = self.torch
        out = np.zeros_like(x)
        n, c, ctx = len(x), CHUNK * SR, CTX * SR
        for a in range(0, n, c):
            lo, hi = max(0, a - ctx), min(n, a + c + ctx)
            seg = torch.tensor(np.stack([x[lo:hi], x[lo:hi]]))
            mean, std = seg.mean(), seg.std() + 1e-8
            with torch.no_grad():
                y = apply_model(self.demucs, ((seg - mean) / std)[None], shifts=1, split=True, overlap=0.25, device=self.dev)[0]
            v = (y[self.voc] * std + mean).mean(0).cpu().numpy()
            out[a:min(n, a + c)] = v[a - lo:a - lo + min(c, n - a)]
        return out

    def rmvpe(self, v16):
        """16kHz 목소리 → 0.01초마다 MIDI (0 = 없음). 5분씩 나눠서 (메모리)"""
        import librosa
        out = []
        piece = 300 * RM_SR
        for a in range(0, len(v16), piece):
            seg = v16[a:a + piece]
            spec = np.abs(librosa.stft(seg, n_fft=1024, hop_length=RM_HOP, win_length=1024, window='hann', center=True))
            mel = np.log(np.maximum(self.mel @ spec, 1e-5)).astype(np.float32)
            frames = mel.shape[1] if a + piece >= len(v16) else piece // RM_HOP
            mel = mel[:, :max(frames, 1)]
            pad = 32 * ((mel.shape[1] - 1) // 32 + 1) - mel.shape[1]
            hidden = self.rm.run(None, {self.rm.get_inputs()[0].name: np.pad(mel, ((0, 0), (0, pad)))[None]})[0][0][:mel.shape[1]]
            center = hidden.argmax(axis=1)
            idx = center[:, None] + np.arange(9)[None, :]
            w = np.take_along_axis(np.pad(hidden, ((0, 0), (4, 4))), idx, axis=1)
            cents = (w * self.cents[idx]).sum(1) / np.maximum(w.sum(1), 1e-9)
            cents[hidden.max(axis=1) <= RM_TH] = 0
            f0 = np.where(cents > 0, 10 * 2 ** (cents / 1200), 0)
            out.append(np.where(f0 > 0, 69 + 12 * np.log2(np.maximum(f0, 1e-9) / 440), 0))
        return np.concatenate(out) if out else np.zeros(0)

    def fcpe(self, v16):
        """16kHz 목소리 → 0.01초마다 MIDI (0 = 없음). FC_PIECE초씩, 앞뒤 1초는 겹쳐 계산하고 버림"""
        torch = self.torch
        out, piece = [], FC_PIECE * RM_SR
        for a in range(0, len(v16), piece):
            lo, hi = max(0, a - RM_SR), min(len(v16), a + piece + RM_SR)
            seg = torch.from_numpy(v16[lo:hi].copy())[None, :, None].to(self.dev)
            with torch.no_grad(), contextlib.redirect_stdout(io.StringIO()):   # 소리가 1을 살짝 넘으면 찍는 글을 막음 (결과와 상관없음)
                f0 = self.fc.infer(seg, sr=RM_SR, decoder_mode='local_argmax', threshold=FC_TH)[0, :, 0].cpu().numpy()
            s = (a - lo) // RM_HOP
            f0 = f0[s:s + piece // RM_HOP] if a + piece < len(v16) else f0[s:]
            out.append(np.where(f0 >= 33, 69 + 12 * np.log2(np.maximum(f0, 1e-9) / 440), 0))
        return np.concatenate(out) if out else np.zeros(0)

    def analyze(self, x):
        """44.1kHz 한 채널 → 저장할 정수 목록 (0.05초마다)"""
        import librosa
        n = int(len(x) / SR / STEP)
        if not n:
            return []
        lead = self.kim.vocals(x)
        db = np.minimum(voice_db(self.vocals(x), n), voice_db(lead, n))
        v16 = librosa.resample(lead, orig_sr=SR, target_sr=RM_SR).astype(np.float32)
        return finish(fill(self.rmvpe(v16), self.fcpe(v16)), db, n)


def fill(midi, spare):
    """midi에 음이 없는 칸만 spare로 (둘 다 0.01초마다, 길이가 몇 칸 달라도 됨)"""
    k = min(len(midi), len(spare))
    out = midi.copy()
    out[:k] = np.where(midi[:k] > 0, midi[:k], spare[:k])
    return out


def voice_db(voc, n):
    """0.05초 칸마다 둘레 0.1초 목소리 크기 (녹음 상위 5% 대비 dB)"""
    hop = int(SR * STEP)
    pad = np.pad(voc, (hop, hop * 2))
    sq = np.concatenate([[0.0], np.cumsum(pad.astype(np.float64) ** 2)])
    idx = np.arange(n) * hop
    rms = np.sqrt((sq[idx + 2 * hop] - sq[idx]) / (2 * hop))
    ref = max(np.percentile(rms, 95), 1e-9) if n else 1.0
    return 20 * np.log10(np.maximum(rms, 1e-9) / ref)


def finish(midi, db, n):
    """찾은 음(0.01초마다) + 목소리 크기(0.05초 칸) → 저장할 정수 목록"""
    if not n:
        return []
    t = (np.arange(n) * STEP / (RM_HOP / RM_SR)).round().astype(int).clip(0, max(len(midi) - 1, 0))
    m = midi[t] if len(midi) else np.zeros(n)
    m = np.where((m > 0) & (db >= VOICE_DB), m, 0)
    out = [int(round(x * 10)) if x > 0 else 0 for x in m]
    # 짧은 음 덩어리 지우기 (음 없음이나 반음 3개 넘게 뛰는 곳으로 나눔)
    i = 0
    while i < n:
        if not out[i]:
            i += 1
            continue
        j = i + 1
        while j < n and out[j] and abs(out[j] - out[j - 1]) <= 30:
            j += 1
        if j - i < MIN_RUN:
            out[i:j] = [0] * (j - i)
        i = j
    # 짧게 끊긴 곳 잇기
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


# ==========================================
# NAS와 주고받기 (ssh)
# ==========================================
def remote(host, args, data=None, timeout=600):
    return subprocess.run(['ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=5', '-o', 'LogLevel=ERROR', host, f'{REMOTE} {args}'],
                          input=data, capture_output=True, timeout=timeout)


def todo(host):
    r = remote(host, f'todo {VER}', timeout=120)
    if r.returncode != 0:
        raise RuntimeError(f"할 일 목록을 못 받음 (ssh {r.returncode}): {r.stderr.decode('utf-8', 'replace').strip()[-300:]}")
    return json.loads(r.stdout.decode('utf-8').strip().splitlines()[-1])


def fetch(host, item, path):
    r = remote(host, f"cat {item['kind']} {item['id']}", timeout=1800)
    if r.returncode != 0 or not r.stdout:
        raise RuntimeError(f"파일을 못 받음: {r.stderr.decode('utf-8', 'replace').strip()[-300:]}")
    with open(path, 'wb') as f:
        f.write(r.stdout)
    return len(r.stdout)


def upload(host, item, v):
    body = json.dumps({'step': STEP, 'ver': VER, 'v': v}, separators=(',', ':')).encode()
    r = remote(host, f"put {item['kind']} {item['id']}", data=body, timeout=300)
    if r.returncode != 0 or b'ok' not in r.stdout:
        raise RuntimeError(f"올리기 실패: {r.stderr.decode('utf-8', 'replace').strip()[-300:]}")


def picked(text):
    """'session:50,song:12' → 할 일 목록"""
    out = []
    for part in text.split(','):
        kind, _, num = part.strip().partition(':')
        if kind not in ('session', 'song') or not num.isdigit():
            raise argparse.ArgumentTypeError(f'session:번호나 song:번호로 적어 주세요: {part}')
        out.append({'kind': kind, 'id': int(num)})
    return out


def summary(v):
    on = sum(1 for x in v if x)
    return f"{len(v) * STEP / 60:.1f}분 중 목소리 {on * STEP / 60:.1f}분"


def main():
    ap = argparse.ArgumentParser(description='노래 음정 정밀 계산 (이 PC → NAS)')
    ap.add_argument('--host', default='nas', help='ssh 별칭 (기본 nas)')
    ap.add_argument('--list', action='store_true', help='할 일만 보기')
    ap.add_argument('--only', type=picked, help='이것만 계산 (예: session:50,song:12)')
    ap.add_argument('--file', help='파일 하나만 계산해 옆에 .pitch.hq.json으로 (올리지 않음)')
    a = ap.parse_args()
    for path in (MODEL, KIM):
        if not os.path.isfile(path):
            sys.exit(f'모델이 없어요: {path} (tools/pitch_hq/setup.ps1을 먼저)')
    if a.file:
        eng = Engine()
        t0 = time.time()
        v = eng.analyze(decode(a.file))
        dst = os.path.splitext(a.file)[0] + '.pitch.hq.json'
        with open(dst, 'w', encoding='utf-8') as f:
            json.dump({'step': STEP, 'ver': VER, 'v': v}, f, separators=(',', ':'))
        log(f"{dst}: {summary(v)}, {time.time() - t0:.0f}초")
        return
    try:
        items = a.only or todo(a.host)
    except (RuntimeError, subprocess.TimeoutExpired, ValueError) as e:
        log(f"NAS에 닿지 않아 끝냄: {e}")
        return
    log(f"정밀 계산할 것 {len(items)}개 (계산 판 {VER})")
    for it in items:
        dur = f"{it['duration'] / 60:.0f}분" if it.get('duration') else ''
        print(f"  {it['kind']} {it['id']} {dur} {it.get('name', '')}")
    if a.list or not items:
        return
    eng = Engine()
    ok = 0
    with tempfile.TemporaryDirectory(prefix='pitch_hq_') as tmp:
        for k, it in enumerate(items, 1):
            name = f"{it['kind']} {it['id']}"
            try:
                t0 = time.time()
                path = os.path.join(tmp, 'src.bin')
                size = fetch(a.host, it, path)
                x = decode(path)
                os.remove(path)
                t1 = time.time()
                v = eng.analyze(x)
                t2 = time.time()
                upload(a.host, it, v)
                ok += 1
                log(f"[{k}/{len(items)}] {name}: {summary(v)} · 받기 {size / 2**20:.0f}MB {t1 - t0:.0f}초 · 계산 {t2 - t1:.0f}초 · 올림")
            except Exception as e:   # 하나가 안 돼도 다음 것은 계속
                log(f"[{k}/{len(items)}] {name} 실패: {e}")
    log(f"끝: {ok}/{len(items)}개 올림")
    if a.only and ok < len(items):
        sys.exit(1)


if __name__ == '__main__':
    main()
