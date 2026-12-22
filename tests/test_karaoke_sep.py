"""NAS가 뒤에서 하는 노래 음정 계산 (karaoke_sep.py · pitch_worker.py · karaoke.pitch의 순서):
목소리 분리(흘려 읽기·길이·크기) · 음 찾기(조각 잇기·문턱) · 할 일 고르기 · 실패·꺼짐·지운 녹음 처리 · 배포 설정. 모델·ffmpeg는 가짜로"""
import os, re, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), KARAOKE_MUSIC_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import numpy as np
import storage, karaoke, karaoke_pitch as kp, karaoke_sep as ks, pitch_worker as pw

# ---- 분리: 모두 목소리라고 하면 소리가 그대로(11kHz 위만 빠져 뚝 끊기는 양 끝은 조금 다름), 모두 반주라고 하면 조용함. 조각 크기·묶음 경계와 무관하게 길이·모양이 같음
rng = np.random.default_rng(3)
t = np.arange(int(ks.SR * 31.3)) / ks.SR                  # 묶음(23.8초) 하나를 넘는 길이
x = (0.2 * np.sin(2 * np.pi * 220 * t) + 0.1 * np.sin(2 * np.pi * 1500 * t) * np.minimum(t / 20, 1)).astype(np.float32)
same, none = (lambda q: q), (lambda q: np.zeros_like(q))
shapes = []


def cut(x, sizes):
    i = 0
    while i < len(x):
        n = int(sizes())
        yield x[i:i + n]
        i += n


def run_split(x, v, a, sizes=lambda: 50000):
    out = list(ks.split(cut(x, sizes), v, a))
    return np.concatenate(out) if out else np.zeros(0)


y = run_split(x, lambda q: shapes.append(q.shape) or q, none)
assert set(shapes) == {(2, 1, ks.BLOCK, ks.BINS)}, set(shapes)
assert len(y) == len(x) and np.abs(y - x)[3000:-300].max() < 2e-3, (len(y), len(x), np.abs(y - x)[3000:-300].max())
z = run_split(x, same, none, lambda: rng.integers(1, 90000))
assert len(z) == len(x) and np.abs(z - y).max() < 1e-5
assert np.abs(run_split(x, none, same)).max() < 1e-3
half = run_split(x, same, same)                           # 세기가 같으면 반씩
assert np.abs(half - x / 2)[3000:-300].max() < 2e-3
for n in (0, 1, 500, 2205, 4096, 5000, (ks.BLOCK * ks.UNIT) * ks.HOP, (ks.BLOCK * ks.UNIT) * ks.HOP + 1):
    assert len(run_split(x[:n], same, none)) == n, n
# 모델에 넣는 크기는 녹음 크기와 무관하게 맞춤
peak = []
for g in (1, 0.01):
    seen = []
    run_split(x[:ks.SR * 5] * g, lambda q: seen.append(q.max()) or q, none)
    peak.append(max(seen))
assert abs(peak[0] / peak[1] - 1) < 1e-3, peak

# ---- 0.05초 칸마다 크기: 조각 크기와 무관, 그 칸과 앞 칸 0.1초의 크기 (메인PC의 voice_db와 같은 자리)
loud = ks.Loudness()
for b in cut(x, lambda: 7777):
    loud.add(b)
r = loud.rms()
sq = np.concatenate([np.zeros(ks.CELL), x.astype(np.float64) ** 2])
want = [np.sqrt(sq[i * ks.CELL:(i + 2) * ks.CELL].mean()) for i in range(len(x) // ks.CELL)]
assert len(r) == len(want) and np.allclose(r, want, rtol=1e-6)
assert len(ks.Loudness().rms()) == 0


# ---- 음 찾기: 가짜 RMVPE — 소리 그림에서 가장 센 곳의 음을 그대로 냄 (조각 자리가 어긋나면 음이 밀려서 드러남)
class In:
    name = 'input'


mel = ks._mel_filter(np)
assert mel.shape == (128, 513) and mel.min() >= 0 and (mel.sum(axis=1) > 0).sum() > 110
center = (mel * np.linspace(0, 8000, 513)).sum(axis=1) / np.maximum(mel.sum(axis=1), 1e-9)
calls = []


class Rmvpe:
    def get_inputs(self):
        return [In]

    def run(self, _, feed):
        m = feed['input']
        assert m.shape[:2] == (1, 128) and m.shape[2] % 32 == 0 and m.dtype == np.float32, (m.shape, m.dtype)
        calls.append(m.shape[2])
        f = center[m[0].argmax(axis=0)]
        h = np.zeros((1, m.shape[2], 360), np.float32)
        bins = np.clip(np.round((1200 * np.log2(np.maximum(f, 40) / 10) - 1997.38) / 20), 0, 359).astype(int)
        h[0, np.arange(m.shape[2]), bins] = np.where(m[0].max(axis=0) > -8, 0.9, 0.01)
        return [h]


def tone(f, sec, amp=0.3):
    return (amp * np.sin(2 * np.pi * f * np.arange(int(ks.RM_SR * sec)) / ks.RM_SR)).astype(np.float32)


def cells(v16):          # 16kHz 소리의 0.05초 칸 크기
    c = ks.RM_SR // 20
    e = (v16[:len(v16) // c * c].reshape(-1, c).astype(np.float64) ** 2).sum(axis=1)
    return np.sqrt((e + np.concatenate([[0], e[:-1]])) / (2 * c))


# 1000Hz 25초 · 쉼 45초 · 1500Hz 9초: 경계가 제자리(±1칸), 쉬는 곳 한가운데 조각은 계산하지 않음
voice = np.concatenate([tone(1000, 25), np.zeros(45 * ks.RM_SR, np.float32), tone(1500, 9)])
v = ks.find_notes(Rmvpe(), voice, cells(voice))
assert len(v) == 79 * 20 and all(isinstance(k, int) for k in v[:50])
on = np.flatnonzero(v)
assert on[0] <= 1 and abs(on[on < 800].max() - 500) <= 2 and abs(on[on > 800].min() - 1400) <= 2 and on[-1] >= 79 * 20 - 2, (on[0], on[on < 800].max(), on[on > 800].min())
assert len(calls) == 3, calls                             # 20초 조각 4개 중 목소리가 없는 40~60초는 건너뜀
assert max(calls) <= ks.CHUNK + 2 * ks.CTX + 32
mid = lambda f: 10 * (69 + 12 * np.log2(f / 440))
assert abs(np.median(v[100:400]) - mid(1000)) < 8 and abs(np.median(v[1420:1560]) - mid(1500)) < 8
# 작은 소리(큰 소리보다 32dB 넘게 작음)는 음으로 그리지 않음, 조용한 녹음 전체가 작은 것은 괜찮음
quiet = np.concatenate([tone(1000, 5), tone(1500, 5, amp=0.3 * 10 ** (-40 / 20))])
w = ks.find_notes(Rmvpe(), quiet, cells(quiet))
assert all(w[2:98]) and not any(w[103:])
assert ks.find_notes(Rmvpe(), np.zeros(16000, np.float32), np.zeros(20)) == [0] * 20 and ks.find_notes(Rmvpe(), np.zeros(0), np.zeros(0)) == []
# 짧게 끊긴 곳 잇기: 2칸·반음 1.5개까지만, 처음과 끝은 그대로
assert ks.join([0, 600, 0, 0, 606, 0]) == [0, 600, 602, 604, 606, 0]
assert ks.join([600, 0, 0, 0, 600]) == [600, 0, 0, 0, 600] and ks.join([600, 0, 620]) == [600, 0, 620]
# 문턱·잇기는 메인PC 계산과 같은 값 (바꾸면 둘 다)
pc = open(os.path.join(ROOT, 'tools', 'pitch_hq', 'pitch_hq.py'), encoding='utf-8').read()
assert f'VOICE_DB = {ks.VOICE_DB} ' in pc and f'GAP, GAP_JUMP = {ks.GAP}, {ks.GAP_JUMP} ' in pc and f'RM_SR, RM_HOP, RM_TH = {ks.RM_SR}, {ks.RM_HOP}, {ks.RM_TH}' in pc
assert ks.DOWNLOADS[ks.RMVPE_SRC][1] in open(os.path.join(ROOT, 'tools', 'pitch_hq', 'setup.ps1'), encoding='utf-8-sig').read()

# ---- 작업기: 할 일 고르기
storage.init_db()
os.makedirs(karaoke.DIR, exist_ok=True)


def add(num, status='ready', kind='app', duration=60):
    with storage._db() as conn, conn:
        conn.execute("INSERT INTO karaoke_sessions (id, client_id, user_id, started_at, duration, ext, status, kind, title, created_at, updated_at) "
                     "VALUES (?, ?, 1, '2026-12-22 10:00', ?, 'm4a', ?, ?, '', '', '')", (num, f'client-{num:04d}', duration, status, kind))
        conn.execute("INSERT INTO karaoke_songs (id, session_id, start, title, file) VALUES (?, ?, 0, '곡', ?)",
                     (num * 10, num, f'{num}.m4a' if kind == 'folder' else ''))
    with open(karaoke.music_path(f'{num}.m4a') if kind == 'folder' else karaoke.audio_path(num, 'm4a'), 'wb') as f:
        f.write(b'x' * 100)


add(1), add(2), add(3, status='processing'), add(4, kind='folder', duration=0), add(5)
kp.write(karaoke.pitch_hq_path(5), {'step': 0.05, 'ver': 1, 'by': 'pc', 'v': [600]})   # 메인PC가 한 것은 하지 않음
job = lambda: (pw.next_job() or (None, None))[:2]
assert pw.next_job() == ('session', 2, karaoke.audio_path(2, 'm4a'), 60)                # 새 것부터

real_child = pw._child
steps = []


def child(*args, timeout=None):
    """가짜 계산: notes가 결과 파일을 씀"""
    steps.append((args[0], timeout))
    assert os.path.isdir(pw.WORK_DIR)
    if args[0] == 'notes':
        kp.write(args[2], {'step': 0.05, 'ver': ks.VER, 'by': 'nas', 'v': [600] * 100 + [0] * 20})


pw._child = child
sep = karaoke.pitch_sep_path
assert pw.run(*pw.next_job()) is True and [s[0] for s in steps] == ['separate', 'notes'] and all(s[1] >= 1800 for s in steps)
assert kp.read(sep(2))['by'] == 'nas' and not os.path.exists(pw.WORK_DIR)
assert job() == ('session', 1)
# 실패: 세 번 하고 그만둠, 다음 녹음으로
def broken(*args, timeout=None):
    raise RuntimeError('메모리 부족')
pw._child = broken
for k in (1, 2):
    assert pw.run(*pw.next_job()) is False and kp.read(sep(1))['try'] == k and job() == ('session', 1), k
assert pw.run(*pw.next_job()) is False and kp.read(sep(1)).get('fail') is True and job() == ('song', 40)
# 배포로 꺼짐: 실패로 치지 않고 임시 파일도 지움
def stopped(*args, timeout=None):
    raise SystemExit(0)
pw._child = stopped
try:
    pw.run(*pw.next_job())
    raise AssertionError('꺼짐이 묻힘')
except SystemExit:
    pass
assert kp.read(karaoke.song_pitch_sep_path(40)) == {'step': 0.05, 'ver': ks.VER, 'v': [], 'try': 0} and not os.path.exists(pw.WORK_DIR)
assert job() == ('song', 40)
pw._child = child
assert pw.run(*pw.next_job()) is True and pw.next_job() is None
# 작업기까지 갑자기 꺼지기를 되풀이하면(표시만 남음) 그만둠
add(6)
kp.write(sep(6), {'step': 0.05, 'ver': ks.VER, 'v': [], 'try': pw.TRIES})
assert pw.next_job() is None and kp.read(sep(6))['fail'] is True
# 계산하는 사이 녹음을 지우면 결과를 남기지 않음 (지운 번호를 다른 녹음이 쓸 수 있음)
add(7)
def gone(*args, timeout=None):
    child(*args, timeout=timeout)
    if args[0] == 'separate':
        with storage._db() as conn, conn:
            conn.execute("DELETE FROM karaoke_sessions WHERE id = 7")
            conn.execute("DELETE FROM karaoke_songs WHERE session_id = 7")
        os.remove(karaoke.audio_path(7, 'm4a')), os.remove(sep(7))
pw._child = gone
assert pw.run(*pw.next_job()) is False and not os.path.exists(sep(7)) and pw.next_job() is None
add(7)
pw._child = child
assert job() == ('session', 7) and pw.run(*pw.next_job()) is True
# 계산 판이 바뀌면 다시 (작업기는 새 판으로 다시 시작하므로 기억은 비어 있음)
kp.write(sep(7), {'step': 0.05, 'ver': ks.VER - 1, 'by': 'nas', 'v': [600]})
pw._finished.clear()
assert job() == ('session', 7)
assert pw.run(*pw.next_job()) is True and pw.next_job() is None

# ---- 따로 띄운 계산이 실패하면 오류 글의 끝 줄이 나오고, 모르는 명령은 2로 끝남
pw._child = real_child
for args, want in ((('nope',), ''), (('notes', os.path.join(karaoke.DIR, '없음'), os.path.join(karaoke.DIR, 'x.json')), 'FileNotFoundError')):
    try:
        pw._child(*args, timeout=60)
        raise AssertionError('실패해야 함')
    except RuntimeError as e:
        assert want in str(e), e
# ---- 모델 파일: 큰 숫자 덩어리만 옆 파일로 옮기고 나머지는 한 바이트도 바뀌지 않음
num = lambda n, v: ks._number(n << 3) + ks._number(v)
big = [rng.integers(0, 256, n, dtype=np.uint8).tobytes() for n in (5000, 3 << 20, 1025)]
small = num(1, 4) + num(2, 1) + ks._field(8, b's') + ks._field(9, b'z' * 1024)
tensor = lambda name, raw: num(1, len(raw) // 4) + num(2, 1) + ks._field(8, name) + ks._field(9, raw)
node = ks._field(1, ks._field(1, b'in') + ks._field(4, b'Conv') + ks._number(15 << 3 | 5) + b'1234' + ks._number(16 << 3 | 1) + b'12345678')
graph = node + ks._field(5, tensor(b'a', big[0])) + ks._field(5, small) + ks._field(5, tensor(b'b', big[1])) + ks._field(2, b'g') + ks._field(5, tensor(b'c', big[2]))
os.makedirs(ks.MODEL_DIR)
src, dst = ks.model_path('m.onnx'), ks.model_path('m.ext.onnx')
with open(src, 'wb') as f:
    f.write(num(1, 300) + ks._field(7, graph) + ks._field(8, ks._field(1, b'')))
ks.externalize(src, dst)
out, moved = open(dst, 'rb').read(), open(dst + '.data', 'rb').read()
top = {n: out[p:e] for n, _, p, e in ks._fields(out, 0, len(out))}
assert sorted(top) == [1, 7, 8] and out.startswith(num(1, 300)) and out.endswith(ks._field(8, ks._field(1, b'')))
g = top[7]
inits = [g[p:e] for n, _, p, e in ks._fields(g, 0, len(g)) if n == 5]
assert g.startswith(node) and ks._field(2, b'g') in g and inits[1] == small and len(out) < 2000
for part, name, raw in ((inits[0], b'a', big[0]), (inits[2], b'b', big[1]), (inits[3], b'c', big[2])):
    got = [(n, part[p:e]) for n, _, p, e in ks._fields(part, 0, len(part))]
    assert part.startswith(num(1, len(raw) // 4) + num(2, 1) + ks._field(8, name)) and not [1 for n, _ in got if n == 9]
    where = {}
    for n, entry in got:
        if n == 13:
            key, value = [entry[p:e].decode() for _, _, p, e in ks._fields(entry, 0, len(entry))]
            where[key] = value
    assert got[-1] == (14, b'\x01') and where['location'] == 'm.ext.onnx.data' and int(where['offset']) % 4096 == 0
    assert moved[int(where['offset']):int(where['offset']) + int(where['length'])] == raw
for bad in (b'\x3a\x7f\x00', b'\x0b\x00'):                 # 끊긴 파일·모르는 꼴이면 오류, 반쯤 만든 모델을 남기지 않음
    with open(src, 'wb') as f:
        f.write(bad)
    try:
        ks.externalize(src, ks.model_path('bad.onnx'))
        raise AssertionError('오류여야 함')
    except ValueError:
        assert not os.path.exists(ks.model_path('bad.onnx'))
assert not ks.ready()
for n in (ks.VOCALS, ks.ACCOMP, ks.RMVPE):
    open(ks.model_path(n), 'wb').close()
assert not ks.ready() and ks.ready(ks.VOCALS, ks.ACCOMP)
open(ks.model_path(ks.RMVPE + '.data'), 'wb').close()
assert ks.ready()


# ---- 작업기 돌기: 모델이 없으면 쉼(안내 한 번) → 있으면 첫 계산 전에 한 번 확인 → 확인에 실패하면 녹음을 실패로 적지 않음
def loop(child_, ready, rounds):
    waits, said = [], []
    def nap(sec):
        waits.append(sec)
        if len(waits) >= rounds:
            raise SystemExit(0)
    keep = pw._child, ks.ready, pw.time.sleep, pw.log_msg, pw.signal.signal
    pw._child, ks.ready, pw.time.sleep, pw.log_msg, pw.signal.signal = child_, lambda: ready, nap, lambda m, *_: said.append(m), lambda *_: None
    try:
        pw.main()
    except SystemExit:
        pass
    finally:
        pw._child, ks.ready, pw.time.sleep, pw.log_msg, pw.signal.signal = keep
    return waits, said


kp.write(sep(7), {'step': 0.05, 'ver': 0, 'v': []})
pw._finished.clear()
waits, said = loop(child, False, 3)
assert waits == [pw.ERROR_WAIT_SECONDS] * 3 and sum('download' in m for m in said) == 1
def wrong(*args, timeout=None):
    raise RuntimeError('모델이 라3을 45.0(MIDI)로 읽음')
waits, said = loop(wrong, True, 2)
assert waits == [pw.ERROR_WAIT_SECONDS] * 2 and any('라3' in m for m in said) and kp.read(sep(7)) == {'step': 0.05, 'ver': 0, 'v': []}
steps.clear()
def with_check(*args, timeout=None):
    steps.append((args[0], timeout)) if args[0] == 'check' else child(*args, timeout=timeout)
add(8)
waits, said = loop(with_check, True, 1)
assert [s[0] for s in steps] == ['check', 'separate', 'notes', 'separate', 'notes'] and waits == [pw.POLL_SECONDS], (steps, waits)
assert pw.next_job() is None

# ---- 화면이 쓰는 순서: 메인PC → NAS가 다시 한 것 → 빠른 계산. 계산 중·실패한 것은 건너뜀
kp.write(karaoke.pitch_path(2), {'step': 0.05, 'ver': kp.VER, 'v': [500] * 1200})
note = lambda song: karaoke.pitch(song).get('v', [None])[0]
kp.write(sep(2), {'step': 0.05, 'ver': ks.VER, 'v': [], 'try': 1})
assert note(20) == 500
kp.write(sep(2), {'step': 0.05, 'ver': ks.VER, 'v': [], 'fail': True})
assert note(20) == 500
kp.write(sep(2), {'step': 0.05, 'ver': ks.VER, 'by': 'nas', 'v': [600] * 1200})
assert note(20) == 600 and karaoke.pitch(20)['hq'] is False
os.remove(karaoke.pitch_path(2))
assert note(20) == 600                                    # 빠른 계산이 아직이어도
kp.write(karaoke.pitch_hq_path(2), {'step': 0.05, 'ver': 1, 'by': 'pc', 'v': [700] * 1200})
assert note(20) == 700 and karaoke.pitch(20)['hq'] is True
# 폴더 곡도
kp.write(karaoke.song_pitch_sep_path(40), {'step': 0.05, 'ver': ks.VER, 'by': 'nas', 'v': [610] * 1200})
with storage._db() as conn, conn:
    conn.execute("UPDATE karaoke_sessions SET duration = 60 WHERE id = 4")
assert note(40) == 610
# 녹음을 지우면 이 파일도
karaoke.act({'id': 1, 'name': '시험', 'owner': True}, {'action': 'delete', 'id': 2})
assert not os.path.exists(sep(2)) and not os.path.exists(karaoke.pitch_hq_path(2))

# ---- 배포: 컨테이너가 있고, 재시작 목록에도 있고, 메모리 한도·인터넷 없음·읽기 전용
text = open(os.path.join(ROOT, 'docker-compose.yml'), encoding='utf-8').read().replace('\r\n', '\n')
part = text.split('\n  fmkorea-pitch:\n')[1]
for need in ('app/pitch_worker.py', 'network_mode: none', 'memory: 640M', '/music_rec:ro', '.:/app:ro', 'cpu_shares: 64', 'init: true'):
    assert need in part, need
services = re.findall(r'^  (fmkorea-[a-z]+):$', text, re.M)
listed = re.search(r"SERVICES='([^']+)'", open(os.path.join(ROOT, 'deploy', 'deploy_remote.sh'), encoding='utf-8').read()).group(1).split()
assert sorted(services) == sorted(listed), (services, listed)
assert re.search(r'^onnxruntime==', open(os.path.join(ROOT, 'requirements.txt'), encoding='utf-8').read(), re.M)
print('NAS 노래 음정 통과')
