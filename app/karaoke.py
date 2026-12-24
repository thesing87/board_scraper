"""노래 녹음 (/karaoke/, YeYe홈 앱의 '노래' 탭): 노래방에서 휴대폰으로 녹음한 것을 NAS에 모아 듣기. '노래' 기능을 받은 회원마다.

- 회원마다 자기 녹음만 봄 (karaoke_sessions.user_id). 폴더에서 읽은 녹음(kind='folder')은 원래 관리자 것.
  user를 받는 함수는 user가 None이면 모두 (시험·관리용). 남의 녹음·곡·구간을 가리키면 '없는 녹음'으로 거절 (check)
- 원래 관리자의 곡 파일은 music/녹음 바로 아래, 다른 회원은 music/녹음/<이름>/ 아래 (폴더 읽기는 바로 아래만 보므로 섞이지 않음)

- 휴대폰(앱 1.42부터)이 한 번 갈 때(세션) 처음부터 끝까지 끊지 않고 녹음. '다음 곡'을 누르면 곡이 바뀐 자리(초)만 표시
- 녹음 파일은 AAC(ADTS, .aac): 녹음 중 앱이 죽어도 그때까지는 들을 수 있는 형식. 끝나면 휴대폰이 조각조각 올림
  begin(client_id) → 받은 바이트 수부터 karaoke-upload?client=&offset= 로 이어 붙임 → finish(크기·길이·곡 경계)
- 다 받으면 따로 스레드에서 ffmpeg로 m4a로 다시 감쌈(다시 압축하지 않음, -c copy → 건너뛰기가 정확함)·길이·파형(0.5초마다 0~100).
  ffmpeg가 없으면 .aac 그대로, 파형 없이. 이때 소리로 곡을 나누고 곡 사이를 빼 두며, 음정이 나오면 전에 부른 곡 제목을 넣음 (karaoke_auto)
- 곡은 경계(start)만 저장하고 파일은 자르지 않음 (경계를 고쳐도 바로). 곡 내려받기·공유 때만 ffmpeg로 잘라 cut/에 잠깐 둠
- 앱 안에서 내려받기는 바깥 브라우저가 받으므로(로그인 쿠키 없음) 10분짜리 열쇠 주소(link)로
- NAS music/녹음 폴더 (KARAOKE_MUSIC_DIR, 컨테이너에 쓰기로 연결):
  · 앱으로 녹음한 것은 원본 한 덩어리를 작업 폴더(output/karaoke)에 두고, 곡마다 '날짜 제목.m4a'를 이 폴더에 만들어 둠 (export).
    곡 제목·경계·빼낸 구간을 고치면 그 곡 파일을 다시 만들고, 없어진 곡의 파일은 지움 (karaoke_exports)
  · 폴더에 원래 있던(또는 직접 넣은) 파일은 '날짜 제목' 이름으로 날짜별로 묶어 kind='folder' 녹음으로 보임 (scan, 10분마다).
    곡마다 파일이 따로라 재생은 곡 파일로, 곡 나누기·빼기는 없음. 곡 제목을 고치면 파일 이름도 바꿈. 지우기는 앱에서 하지 않음
- 표는 storage.py 스키마(karaoke_sessions·karaoke_songs·karaoke_cuts·karaoke_exports)
"""
import array
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import threading
import time
from datetime import datetime

from config import OUTPUT_DIR, log_msg, short_err
from storage import _db, _now

DIR = os.path.join(OUTPUT_DIR, 'karaoke')
CUT_DIR = os.path.join(DIR, 'cut')
CLIENT_RE = re.compile(r'^[A-Za-z0-9_-]{8,40}$')
STARTED_RE = re.compile(r'^\d{4}-\d{2}-\d{2} \d{2}:\d{2}(:\d{2})?$')
TITLE_MAX = 40
SONG_TITLE_MAX = 60
SONGS_MAX = 300
MIN_SONG_SECONDS = 1.0
CHUNK_MAX = 16 * 1024 * 1024          # 한 번에 받는 조각
FILE_MAX = 3 * 1024 * 1024 * 1024     # 녹음 하나 (128kbps면 50시간 넘게)
PEAK_STEP = 0.5                       # 파형 한 칸 (초)
PEAK_RATE = 4000                      # 파형 계산용으로 낮춘 표본 수
LINK_SECONDS = 600
CUT_KEEP_SECONDS = 24 * 3600
STALE_UPLOAD_DAYS = 14                # 이만큼 아무것도 안 온 올리다 만 녹음은 지움
TYPES = {'m4a': 'audio/mp4', 'aac': 'audio/aac', 'mp3': 'audio/mpeg', 'wav': 'audio/wav', 'ogg': 'audio/ogg', 'flac': 'audio/flac'}
MUSIC_DIR = os.environ.get('KARAOKE_MUSIC_DIR', '')     # NAS music/녹음 (비어 있으면 폴더 기능 없음)
SCAN_SECONDS = 600
FOLDER_NAME_RE = re.compile(r'^(\d{4}-\d{2}-\d{2})\s*(.*)$')
FOLDER_ONLY = '폴더에서 가져온 녹음은 곡마다 파일이 따로라 곡 나누기·빼기를 할 수 없어요.'


class KaraokeError(ValueError):
    """화면에 그대로 보일 거절 이유"""


def _ffmpeg():
    return shutil.which('ffmpeg')


# ==========================================
# 누구의 녹음인지
# ==========================================
def _mine(user, alias='s'):
    """그 사람이 볼 수 있는 녹음 (SQL 조건, 값). user None은 모두. 원래 관리자는 폴더 녹음도"""
    if user is None:
        return '1 = 1', ()
    if user.get('owner'):
        return f"({alias}.user_id = ? OR {alias}.kind = 'folder')", (user['id'],)
    return f"{alias}.user_id = ?", (user['id'],)


def can_see(user, session_id):
    """그 사람이 이 녹음을 볼 수 있는지"""
    cond, args = _mine(user)
    with _db() as conn:
        return bool(conn.execute(f"SELECT 1 FROM karaoke_sessions s WHERE s.id = ? AND {cond}", (int(session_id), *args)).fetchone())


def check(user, session_id=None, song_id=None, cut_id=None):
    """남의 녹음(곡·구간)이면 KaraokeError. 찾은 녹음 id를 돌려줌"""
    try:
        with _db() as conn:
            if song_id is not None:
                row = conn.execute("SELECT session_id FROM karaoke_songs WHERE id = ?", (int(song_id),)).fetchone()
                session_id = row['session_id'] if row else None
            elif cut_id is not None:
                row = conn.execute("SELECT session_id FROM karaoke_cuts WHERE id = ?", (int(cut_id),)).fetchone()
                session_id = row['session_id'] if row else None
    except (TypeError, ValueError):
        raise KaraokeError('잘못된 요청이에요.')
    try:
        ok = session_id is not None and can_see(user, session_id)
    except (TypeError, ValueError):
        raise KaraokeError('잘못된 요청이에요.')
    if not ok:
        raise KaraokeError('없는 녹음이에요.' if song_id is None and cut_id is None else '없는 곡이에요.' if cut_id is None else '없는 구간이에요.')
    return int(session_id)


def _owner_ids(conn):
    return {r[0] for r in conn.execute("SELECT id FROM ledger_users WHERE is_admin = 1")}


def _export_dir(conn, user_id):
    """곡 파일을 둘 music/녹음 안의 하위 폴더 ('' = 바로 아래, 원래 관리자)"""
    if not user_id or user_id in _owner_ids(conn):
        return ''
    row = conn.execute("SELECT name FROM ledger_users WHERE id = ?", (user_id,)).fetchone()
    return _safe_name(row['name'] if row else f'회원{user_id}') + '/'


def part_path(client_id):
    return os.path.join(DIR, f'{client_id}.part')


def audio_path(session_id, ext):
    return os.path.join(DIR, f'{int(session_id)}.{ext}')


def peaks_path(session_id):
    return os.path.join(DIR, f'{int(session_id)}.peaks.json')


def song_peaks_path(song_id):
    return os.path.join(DIR, f'song-{int(song_id)}.peaks.json')


def pitch_path(session_id):
    return os.path.join(DIR, f'{int(session_id)}.pitch.json')


def song_pitch_path(song_id):
    return os.path.join(DIR, f'song-{int(song_id)}.pitch.json')


def pitch_hq_path(session_id):
    """이 PC가 정밀 계산해 올린 음정 (karaoke_hq). 있으면 화면은 이것을"""
    return os.path.join(DIR, f'{int(session_id)}.pitch.hq.json')


def song_pitch_hq_path(song_id):
    return os.path.join(DIR, f'song-{int(song_id)}.pitch.hq.json')


def pitch_sep_path(session_id):
    """NAS가 뒤에서 다시 계산한 음정 (karaoke_sep, pitch_worker). 메인PC 것이 없으면 화면은 이것을"""
    return os.path.join(DIR, f'{int(session_id)}.pitch.sep.json')


def song_pitch_sep_path(song_id):
    return os.path.join(DIR, f'song-{int(song_id)}.pitch.sep.json')


def music_path(name):
    return os.path.join(MUSIC_DIR, name)


def _safe_name(text):
    return re.sub(r'\s+', ' ', re.sub(r'[\\/:*?"<>|\x00-\x1f]+', '_', text)).strip().strip('.') or '노래'


def content_type(ext):
    return TYPES.get(ext, 'application/octet-stream')


def _title(value, limit):
    if value is None:
        return ''
    if not isinstance(value, str):
        raise KaraokeError('이름이 올바르지 않아요.')
    return re.sub(r'\s+', ' ', value).strip()[:limit]


def _seconds(value):
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise KaraokeError('시간이 올바르지 않아요.')
    if v != v or v < 0 or v > 7 * 24 * 3600:
        raise KaraokeError('시간이 올바르지 않아요.')
    return round(v, 2)


def _session(conn, session_id):
    row = conn.execute("SELECT * FROM karaoke_sessions WHERE id = ?", (int(session_id),)).fetchone()
    if not row:
        raise KaraokeError('없는 녹음이에요.')
    return row


# ==========================================
# 올리기 (휴대폰 → NAS)
# ==========================================
def _received(client_id, row):
    if row and row['status'] != 'uploading':
        return row['size']
    p = part_path(client_id)
    return os.path.getsize(p) if os.path.isfile(p) else 0


def begin(user, params):
    """{client, started_at, title} 올리기 시작 (또는 이어 올리기): 서버가 이미 받은 바이트 수"""
    client = params.get('client')
    if not isinstance(client, str) or not CLIENT_RE.fullmatch(client):
        raise KaraokeError('녹음 이름이 올바르지 않아요.')
    started = params.get('started_at')
    if not isinstance(started, str) or not STARTED_RE.fullmatch(started):
        raise KaraokeError('녹음 시각이 올바르지 않아요.')
    os.makedirs(DIR, exist_ok=True)
    with _db() as conn, conn:
        row = conn.execute("SELECT * FROM karaoke_sessions WHERE client_id = ?", (client,)).fetchone()
        if not row:
            now = _now()
            conn.execute("INSERT INTO karaoke_sessions(client_id, user_id, title, started_at, created_at, updated_at) VALUES(?, ?, ?, ?, ?, ?)",
                         (client, user['id'], _title(params.get('title'), TITLE_MAX), started[:16], now, now))
            row = conn.execute("SELECT * FROM karaoke_sessions WHERE client_id = ?", (client,)).fetchone()
    if row['user_id'] != user['id']:
        raise KaraokeError('녹음 이름이 올바르지 않아요.')   # 다른 사람이 시작한 녹음
    return {'id': row['id'], 'status': row['status'], 'received': _received(client, row)}


def owns_client(user, client):
    """이 녹음 이름(휴대폰이 만든 client_id)으로 그 사람이 올리기를 시작했는지"""
    with _db() as conn:
        row = conn.execute("SELECT user_id FROM karaoke_sessions WHERE client_id = ?", (str(client or ''),)).fetchone()
    return bool(row) and row['user_id'] == user['id']


def write_chunk(client, offset, length, read):
    """조각 하나를 .part 끝에 이어 붙임. offset이 지금 받은 크기와 다르면 (False, 받은 크기) — 휴대폰이 거기서부터 다시.
    read(n): 요청 본문에서 n바이트까지 읽는 함수"""
    if not isinstance(client, str) or not CLIENT_RE.fullmatch(client):
        raise KaraokeError('녹음 이름이 올바르지 않아요.')
    if not 0 < length <= CHUNK_MAX:
        raise KaraokeError('조각 크기가 올바르지 않아요.')
    with _db() as conn:
        row = conn.execute("SELECT * FROM karaoke_sessions WHERE client_id = ?", (client,)).fetchone()
    if not row:
        raise KaraokeError('먼저 올리기를 시작해 주세요.')
    path = part_path(client)
    have = row['size'] if row['status'] != 'uploading' else os.path.getsize(path) if os.path.isfile(path) else 0
    if row['status'] != 'uploading' or offset != have:
        # 본문은 읽어 버림 (안 읽고 답하면 휴대폰은 보내다 끊겨 409를 못 봄)
        left = length
        while left > 0:
            chunk = read(min(256 * 1024, left))
            if not chunk:
                break
            left -= len(chunk)
        return False, have
    if have + length > FILE_MAX:
        raise KaraokeError('녹음 파일이 너무 커요.')
    left = length
    with open(path, 'ab') as f:
        while left > 0:
            chunk = read(min(256 * 1024, left))
            if not chunk:
                break
            f.write(chunk)
            left -= len(chunk)
        if left:
            # 끝까지 못 받은 조각은 버림 (다음에 이 자리부터 다시)
            f.truncate(have)
    if left:
        raise KaraokeError('조각을 끝까지 받지 못했어요.')
    with _db() as conn, conn:
        conn.execute("UPDATE karaoke_sessions SET updated_at = ? WHERE id = ?", (_now(), row['id']))
    return True, have + length


def _clean_songs(songs, duration):
    """[{at, title}] → 정렬·첫 곡은 0초·너무 가까운 경계는 하나로"""
    out = []
    for s in (songs if isinstance(songs, list) else [])[:SONGS_MAX]:
        if not isinstance(s, dict):
            continue
        at = _seconds(s.get('at', 0))
        if duration and at >= duration - MIN_SONG_SECONDS:
            continue
        out.append((at, _title(s.get('title'), SONG_TITLE_MAX)))
    out.sort(key=lambda x: x[0])
    merged = []
    for at, title in out:
        if merged and at - merged[-1][0] < MIN_SONG_SECONDS:
            if title and not merged[-1][1]:
                merged[-1] = (merged[-1][0], title)
            continue
        merged.append((at, title))
    if not merged or merged[0][0] > 0:
        if merged and merged[0][0] < MIN_SONG_SECONDS:
            merged[0] = (0.0, merged[0][1])
        else:
            merged.insert(0, (0.0, ''))
    return merged


def finish(user, params):
    """{client, size, duration, songs: [{at, title}], title} 다 올림: 크기가 맞으면 곡 경계를 저장하고 뒤에서 m4a로·파형"""
    client = params.get('client')
    if not isinstance(client, str) or not CLIENT_RE.fullmatch(client):
        raise KaraokeError('녹음 이름이 올바르지 않아요.')
    with _db() as conn:
        row = conn.execute("SELECT * FROM karaoke_sessions WHERE client_id = ?", (client,)).fetchone()
    if not row or row['user_id'] != user['id']:
        raise KaraokeError('먼저 올리기를 시작해 주세요.')
    if row['status'] != 'uploading':
        return {'id': row['id'], 'status': row['status']}   # 휴대폰이 답을 못 받고 다시 보냄
    size = params.get('size')
    path = part_path(client)
    have = os.path.getsize(path) if os.path.isfile(path) else 0
    if not isinstance(size, int) or size <= 0 or size != have:
        raise KaraokeError(f'아직 다 받지 못했어요. ({have}/{size})')
    duration = _seconds(params.get('duration', 0))
    songs = _clean_songs(params.get('songs'), duration)
    title = _title(params.get('title'), TITLE_MAX) if 'title' in params else row['title']
    import karaoke_auto
    os.makedirs(DIR, exist_ok=True)
    karaoke_auto.keep(row['id'], params)   # 새 앱(1.71부터): 누른 자리·녹음하며 쓴 제목
    final = audio_path(row['id'], 'aac')
    os.replace(path, final)
    with _db() as conn, conn:
        conn.execute("DELETE FROM karaoke_songs WHERE session_id = ?", (row['id'],))
        conn.executemany("INSERT INTO karaoke_songs(session_id, start, title) VALUES(?, ?, ?)",
                         [(row['id'], at, t) for at, t in songs])
        conn.execute("UPDATE karaoke_sessions SET status = 'processing', ext = 'aac', size = ?, duration = ?, title = ?, updated_at = ? WHERE id = ?",
                     (size, duration, title, _now(), row['id']))
    log_msg(f"[노래] 녹음 받음: {row['id']} {size}바이트 {duration:.0f}초 {len(songs)}곡 by {user['name']}")
    _queue_work(row['id'])
    return {'id': row['id'], 'status': 'processing'}


# ==========================================
# 뒤에서: m4a로 감싸기·길이·파형
# ==========================================
_work_lock = threading.Lock()
_work_queue = []
_work_event = threading.Event()
_worker = None


def _queue_work(session_id, kind='process'):
    """뒤에서 할 일: process(m4a·파형) · export(폴더에 곡 파일) · peaks(폴더 곡 파형) · scan(폴더 훑기)"""
    global _worker
    item = (kind, session_id)
    with _work_lock:
        if item not in _work_queue:
            _work_queue.append(item)
        if _worker is None or not _worker.is_alive():
            _worker = threading.Thread(target=_work_loop, name='karaoke', daemon=True)
            _worker.start()
    _work_event.set()


def _work_loop():
    while True:
        with _work_lock:
            item = _work_queue.pop(0) if _work_queue else None
            if item is None:
                _work_event.clear()
        if item is None:
            # 할 일이 없으면 10분마다 폴더를 다시 훑음 (폴더가 있을 때만)
            if not _work_event.wait(SCAN_SECONDS) and MUSIC_DIR:
                _queue_work(0, 'scan')
            continue
        kind, num = item
        try:
            if kind == 'process':
                process(num)
                _queue_work(num, 'export')
                _queue_pitch(num)
            elif kind == 'export':
                export(num)
            elif kind == 'peaks':
                song_peaks(num)
                _queue_pitch(num, 'song')
            elif kind == 'scan':
                scan()
        except Exception as e:
            log_msg(f"[노래] {kind} {num} 실패: {short_err(e)}", "WARN")
            if kind == 'process':
                with _db() as conn, conn:
                    conn.execute("UPDATE karaoke_sessions SET status = 'ready' WHERE id = ? AND status = 'processing'", (num,))


# ---- 목소리 음정 (karaoke_pitch): 녹음 처리·내보내기를 막지 않게 따로 한 줄로
_pitch_queue, _pitch_lock, _pitch_event, _pitch_worker = [], threading.Lock(), threading.Event(), None


pitch_wanted = threading.Event()     # 새로 분석할 것이 생김: 집 PC에 맡기는 쪽(karaoke_pc)이 기다림


def _queue_pitch(num, kind='session'):
    global _pitch_worker
    import karaoke_pitch
    pitch_wanted.set()
    if not karaoke_pitch.available():
        return
    with _pitch_lock:
        if (kind, num) not in _pitch_queue:
            _pitch_queue.append((kind, num))
        if _pitch_worker is None or not _pitch_worker.is_alive():
            _pitch_worker = threading.Thread(target=_pitch_loop, name='karaoke-pitch', daemon=True)
            _pitch_worker.start()
    _pitch_event.set()


def _pitch_loop():
    while True:
        with _pitch_lock:
            item = _pitch_queue.pop(0) if _pitch_queue else None
            if item is None:
                _pitch_event.clear()
        if item is None:
            _pitch_event.wait()
            continue
        try:
            compute_pitch(*item)
        except Exception as e:
            log_msg(f"[노래] 음정 {item} 실패: {short_err(e)}", "WARN")
        if item[0] == 'session':
            _name_songs(item[1])


def _name_songs(num):
    """저절로 나눈 녹음이면 전에 부른 곡 제목 넣기 (음정이 나온 뒤 한 번)"""
    import karaoke_auto
    try:
        karaoke_auto.titles(num)
    except Exception as e:
        log_msg(f"[노래] 제목 맞히기 {num} 실패: {short_err(e)}", "WARN")


def compute_pitch(kind, num):
    """녹음 하나(session) 또는 폴더 곡 하나(song)의 음정 파일"""
    import karaoke_pitch
    ffmpeg = _ffmpeg()
    if not ffmpeg:
        return
    with _db() as conn:
        if kind == 'song':
            g = conn.execute("SELECT file FROM karaoke_songs WHERE id = ?", (int(num),)).fetchone()
            src, dst = (music_path(g['file']) if g and g['file'] and MUSIC_DIR else ''), song_pitch_path(num)
        else:
            r = conn.execute("SELECT ext, status FROM karaoke_sessions WHERE id = ? AND kind = 'app'", (int(num),)).fetchone()
            src, dst = (audio_path(num, r['ext']) if r and r['status'] == 'ready' else ''), pitch_path(num)
    if not src or not os.path.isfile(src):
        return
    os.makedirs(DIR, exist_ok=True)
    t0 = time.time()
    n = karaoke_pitch.compute(ffmpeg, src, dst)
    log_msg(f"[노래] 음정 {kind} {num}: {n}칸, {time.time() - t0:.0f}초")


def _probe_duration(ffmpeg, path):
    out = subprocess.run([ffmpeg, '-hide_banner', '-nostdin', '-i', path], capture_output=True, text=True,
                         encoding='utf-8', errors='replace', timeout=60)
    m = re.search(r'Duration: (\d+):(\d+):(\d+(?:\.\d+)?)', out.stderr or '')
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else 0.0


def compute_peaks(ffmpeg, path):
    """0.5초마다 가장 큰 소리 (0~100, 가장 큰 곳이 100). 파일을 낮은 표본 수로 풀어 흘려 읽음 (메모리 적게)"""
    proc = subprocess.Popen([ffmpeg, '-hide_banner', '-nostdin', '-v', 'error', '-i', path, '-ac', '1', '-ar', str(PEAK_RATE),
                             '-f', 's16le', '-'], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    step = int(PEAK_RATE * PEAK_STEP) * 2   # 바이트
    peaks, buf = [], b''
    try:
        while True:
            data = proc.stdout.read(step * 64)
            if not data:
                break
            buf += data
            while len(buf) >= step:
                a = array.array('h', buf[:step])
                peaks.append(max(max(a), -min(a)))
                buf = buf[step:]
        if len(buf) >= 2:
            a = array.array('h', buf[:len(buf) // 2 * 2])
            peaks.append(max(max(a), -min(a)))
    finally:
        proc.stdout.close()
        proc.wait(timeout=60)
    top = max(peaks) if peaks else 0
    return [round(p * 100 / top) for p in peaks] if top else [0] * len(peaks)


def process(session_id):
    """받은 .aac → m4a (faststart), 진짜 길이, 파형, 소리로 곡 나누기. ffmpeg가 없거나 실패하면 .aac 그대로"""
    with _db() as conn:
        row = _session(conn, session_id)
    src = audio_path(session_id, row['ext'])
    ffmpeg = _ffmpeg()
    ext, duration = row['ext'], row['duration']
    if ffmpeg and os.path.isfile(src):
        if row['ext'] == 'aac':
            dst = audio_path(session_id, 'm4a')
            tmp = dst + '.tmp.m4a'
            done = subprocess.run([ffmpeg, '-hide_banner', '-nostdin', '-v', 'error', '-y', '-i', src, '-c', 'copy',
                                   '-movflags', '+faststart', tmp], capture_output=True, timeout=1800)
            if done.returncode == 0 and os.path.getsize(tmp) > 0:
                os.replace(tmp, dst)
                os.remove(src)
                src, ext = dst, 'm4a'
            else:
                log_msg(f"[노래] m4a로 감싸지 못함 {session_id}: {(done.stderr or b'').decode('utf-8', 'replace')[-200:]}", "WARN")
                if os.path.exists(tmp):
                    os.remove(tmp)
        real = _probe_duration(ffmpeg, src)
        if real > 0:
            duration = round(real, 2)
        peaks = compute_peaks(ffmpeg, src)
        with open(peaks_path(session_id) + '.tmp', 'w', encoding='utf-8') as f:
            json.dump({'step': PEAK_STEP, 'peaks': peaks}, f, separators=(',', ':'))
        os.replace(peaks_path(session_id) + '.tmp', peaks_path(session_id))
    import karaoke_auto
    done = row['kind'] == 'app' and karaoke_auto.split(session_id, src, duration)
    with _db() as conn, conn:
        conn.execute("UPDATE karaoke_sessions SET status = 'ready', ext = ?, duration = ?, size = ?, updated_at = ? WHERE id = ?",
                     (ext, duration, os.path.getsize(src) if os.path.isfile(src) else row['size'], _now(), session_id))
        # 휴대폰이 알던 길이보다 짧으면 끝을 넘는 경계는 뺌 (첫 곡은 그대로)
        conn.execute("DELETE FROM karaoke_songs WHERE session_id = ? AND start > 0 AND start >= ?", (session_id, duration - MIN_SONG_SECONDS))
    log_msg(f"[노래] 녹음 {session_id} 준비됨 ({ext}, {duration:.0f}초)")
    if done:
        return   # 제목은 음정이 나온 뒤 (_name_songs)
    # 소리로 나누지 못했으면 AI가 듣고 자르기 (karaoke_ai가 이 모듈을 씀).
    # 무료 Gemini로 목소리를 보내도 된다고 정한 것은 원래 관리자 녹음뿐이라, 다른 회원은 편집 화면에서 직접 눌렀을 때만
    with _db() as conn:
        mine = row['user_id'] in _owner_ids(conn)
    if row['kind'] == 'app' and mine:
        import karaoke_ai
        karaoke_ai.auto_start(session_id)


# ==========================================
# NAS music/녹음 폴더
# ==========================================
def _cut_file(ffmpeg, src, parts, dst):
    """원본의 조각들(빼낸 구간을 뺀)을 이어 dst로 (다시 압축하지 않음). 실패하면 KaraokeError"""
    tmp = os.path.join(os.path.dirname(dst), '.' + os.path.basename(dst) + '.tmp.m4a')   # 점으로 시작: 폴더 훑기에서 빠짐
    listing = None
    if len(parts) == 1:
        cmd = [ffmpeg, '-hide_banner', '-nostdin', '-v', 'error', '-y', '-ss', f"{parts[0][0]:.2f}", '-to', f"{parts[0][1]:.2f}",
               '-i', src, '-c', 'copy', '-movflags', '+faststart', tmp]
    else:
        listing = tmp + '.txt'
        path = src.replace("'", "'\\''")
        with open(listing, 'w', encoding='utf-8') as f:
            for a, b in parts:
                f.write(f"file '{path}'\ninpoint {a:.2f}\noutpoint {b:.2f}\n")
        cmd = [ffmpeg, '-hide_banner', '-nostdin', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', listing,
               '-c', 'copy', '-movflags', '+faststart', tmp]
    try:
        done = subprocess.run(cmd, capture_output=True, timeout=300)
    finally:
        if listing and os.path.exists(listing):
            os.remove(listing)
    if done.returncode != 0 or not os.path.isfile(tmp):
        if os.path.exists(tmp):
            os.remove(tmp)
        raise KaraokeError('곡을 자르지 못했어요.')
    os.replace(tmp, dst)


def _song_clock(started_at, offset):
    """곡이 시작한 시각 HHMMSS (제목 없는 곡의 파일 이름)"""
    try:
        t = datetime.strptime(started_at[:16], '%Y-%m-%d %H:%M').timestamp() + offset
        return datetime.fromtimestamp(t).strftime('%H%M%S')
    except ValueError:
        return '000000'


def export(session_id):
    """앱 녹음을 곡마다 music/녹음/'날짜 제목.m4a'로. 바뀐 곡만 다시 만들고 없어진 곡의 파일은 지움"""
    if not MUSIC_DIR or not os.path.isdir(MUSIC_DIR):
        return
    ffmpeg = _ffmpeg()
    with _db() as conn:
        r = conn.execute("SELECT * FROM karaoke_sessions WHERE id = ?", (int(session_id),)).fetchone()
        old = {x['song_id']: dict(x) for x in conn.execute("SELECT * FROM karaoke_exports WHERE session_id = ?", (int(session_id),))}
        if not r or r['kind'] != 'app' or r['status'] != 'ready':
            want = []
        else:
            cuts = _cuts(conn, r['id'])
            want = _songs(conn, r['id'], r['duration'], cuts)
            for g in want:
                g['parts'] = segments(g['start'], g['end'], cuts)
        sub = _export_dir(conn, r['user_id']) if r else ''
    src = audio_file(session_id) if want else None
    if want and (not src or not ffmpeg):
        return   # ffmpeg가 없거나 원본이 없으면 그대로 둠 (다음에 다시)
    date = r['started_at'][:10] if r else ''
    keep = set()
    taken = {e['file'] for e in old.values()}
    for g in want:
        if not g['parts']:
            continue   # 모두 빼낸 곡: 파일 없음
        base = sub + _safe_name(f"{date} {g['title'] or '노래 ' + _song_clock(r['started_at'], g['start'])}")
        key = hashlib.sha1(('|'.join(f'{a:.2f}-{b:.2f}' for a, b in g['parts']) + '|' + src[0]).encode()).hexdigest()[:16]
        e = old.get(g['id'])
        name = e['file'] if e and e['file'].rsplit('.', 1)[0] in (base,) or (e and re.fullmatch(re.escape(base) + r' \(\d+\)\.m4a', e['file'])) else None
        if not name:
            # 새 이름: 폴더에 같은 이름의 다른 파일이 있으면 (2), (3)…
            name, k = f'{base}.m4a', 2
            while (os.path.exists(music_path(name)) or name in taken) and not (e and e['file'] == name):
                name, k = f'{base} ({k}).m4a', k + 1
        keep.add(g['id'])
        if e and e['file'] == name and e['key'] == key and os.path.isfile(music_path(name)):
            continue
        if sub:
            os.makedirs(os.path.dirname(music_path(name)), exist_ok=True)
        _cut_file(ffmpeg, src[0], g['parts'], music_path(name))
        if e and e['file'] != name and os.path.isfile(music_path(e['file'])):
            os.remove(music_path(e['file']))
        taken.add(name)
        with _db() as conn, conn:
            conn.execute("INSERT INTO karaoke_exports(song_id, session_id, file, key) VALUES(?, ?, ?, ?) "
                         "ON CONFLICT(song_id) DO UPDATE SET file = excluded.file, key = excluded.key, session_id = excluded.session_id",
                         (g['id'], int(session_id), name, key))
    for song_id, e in old.items():
        if song_id in keep:
            continue
        try:
            os.remove(music_path(e['file']))
        except OSError:
            pass
        with _db() as conn, conn:
            conn.execute("DELETE FROM karaoke_exports WHERE song_id = ?", (song_id,))


def _probe(path):
    ffmpeg = _ffmpeg()
    return round(_probe_duration(ffmpeg, path), 2) if ffmpeg else 0.0


def scan():
    """music/녹음의 파일(앱이 만든 곡 파일은 빼고)을 '날짜 제목' 이름의 날짜별로 묶어 kind='folder' 녹음으로.
    새 파일·바뀐 파일은 길이를 읽고 파형을 맡김, 없어진 파일의 곡·빈 녹음은 지움. 즐겨찾기는 파일 이름으로 이어짐"""
    if not MUSIC_DIR or not os.path.isdir(MUSIC_DIR):
        return
    with _db() as conn:
        exported = {r['file'] for r in conn.execute("SELECT file FROM karaoke_exports")}
        known = {r['file']: dict(r) for r in conn.execute(
            "SELECT g.* FROM karaoke_songs g JOIN karaoke_sessions s ON s.id = g.session_id WHERE s.kind = 'folder'")}
    groups = {}
    for name in os.listdir(MUSIC_DIR):
        full = music_path(name)
        ext = name.rsplit('.', 1)[-1].lower() if '.' in name else ''
        if name.startswith(('.', '@', '#')) or name in exported or ext not in TYPES or not os.path.isfile(full):
            continue
        st = os.stat(full)
        stem = name.rsplit('.', 1)[0]
        m = FOLDER_NAME_RE.match(stem)
        date, title = (m.group(1), m.group(2).strip()) if m else (datetime.fromtimestamp(st.st_mtime).strftime('%Y-%m-%d'), stem)
        groups.setdefault(date, []).append({'file': name, 'title': title[:SONG_TITLE_MAX], 'mtime': st.st_mtime,
                                            'fkey': f'{st.st_size}:{int(st.st_mtime)}'})
    now = _now()
    seen_sessions = set()
    for date, files in groups.items():
        files.sort(key=lambda f: (f['mtime'], f['file']))
        first = datetime.fromtimestamp(files[0]['mtime'])
        started = f"{date} {first.strftime('%H:%M') if first.strftime('%Y-%m-%d') == date else '00:00'}"
        for f in files:
            k = known.get(f['file'])
            f['dur'] = k['dur'] if k and k['fkey'] == f['fkey'] and k['dur'] > 0 else _probe(music_path(f['file']))
        client = f'folder-{date}'
        with _db() as conn, conn:
            row = conn.execute("SELECT * FROM karaoke_sessions WHERE client_id = ?", (client,)).fetchone()
            if not row:
                conn.execute("INSERT INTO karaoke_sessions(client_id, user_id, title, started_at, status, ext, kind, created_at, updated_at) "
                             "VALUES(?, 0, '', ?, 'ready', '', 'folder', ?, ?)", (client, started, now, now))
                row = conn.execute("SELECT * FROM karaoke_sessions WHERE client_id = ?", (client,)).fetchone()
            sid = row['id']
            seen_sessions.add(sid)
            have = {r['file']: dict(r) for r in conn.execute("SELECT * FROM karaoke_songs WHERE session_id = ?", (sid,))}
            pos, total, size = 0.0, 0.0, 0
            for f in files:
                h = have.pop(f['file'], None)
                if h:
                    conn.execute("UPDATE karaoke_songs SET start = ?, dur = ?, fkey = ?, title = ? WHERE id = ?",
                                 (round(pos, 2), f['dur'], f['fkey'], f['title'], h['id']))
                    if h['fkey'] != f['fkey']:
                        _queue_work(h['id'], 'peaks')
                else:
                    gid = conn.execute("INSERT INTO karaoke_songs(session_id, start, title, file, dur, fkey) VALUES(?, ?, ?, ?, ?, ?)",
                                       (sid, round(pos, 2), f['title'], f['file'], f['dur'], f['fkey'])).lastrowid
                    _queue_work(gid, 'peaks')
                pos += f['dur']
                size += int(f['fkey'].split(':')[0])
            for h in have.values():
                conn.execute("DELETE FROM karaoke_songs WHERE id = ?", (h['id'],))
            conn.execute("UPDATE karaoke_sessions SET started_at = ?, duration = ?, size = ?, updated_at = ? WHERE id = ?",
                         (started, round(pos, 2), size, now, sid))
    with _db() as conn, conn:
        for r in conn.execute("SELECT id FROM karaoke_sessions WHERE kind = 'folder'").fetchall():
            if r['id'] not in seen_sessions:
                conn.execute("DELETE FROM karaoke_songs WHERE session_id = ?", (r['id'],))
                conn.execute("DELETE FROM karaoke_sessions WHERE id = ?", (r['id'],))
    _scan_state['at'] = time.time()


_scan_state = {'at': 0.0}


def song_peaks(song_id):
    """폴더 곡 하나의 파형 (song-ID.peaks.json)"""
    ffmpeg = _ffmpeg()
    with _db() as conn:
        g = conn.execute("SELECT * FROM karaoke_songs WHERE id = ?", (int(song_id),)).fetchone()
    if not ffmpeg or not g or not g['file'] or not os.path.isfile(music_path(g['file'])):
        return
    os.makedirs(DIR, exist_ok=True)
    data = compute_peaks(ffmpeg, music_path(g['file']))
    with open(song_peaks_path(song_id) + '.tmp', 'w', encoding='utf-8') as f:
        json.dump({'step': PEAK_STEP, 'peaks': data}, f, separators=(',', ':'))
    os.replace(song_peaks_path(song_id) + '.tmp', song_peaks_path(song_id))


def folder_file(song_id):
    """폴더 곡의 파일 (경로, 확장자) 또는 None"""
    with _db() as conn:
        g = conn.execute("SELECT g.file FROM karaoke_songs g JOIN karaoke_sessions s ON s.id = g.session_id "
                         "WHERE g.id = ? AND s.kind = 'folder'", (int(song_id),)).fetchone()
    if not g or not g['file'] or not MUSIC_DIR:
        return None
    p = music_path(g['file'])
    return (p, g['file'].rsplit('.', 1)[-1].lower()) if os.path.isfile(p) else None


def start():
    """웹서버 시작 때: 처리하다 멈춘 녹음을 다시, 올리다 만 지 오래된 녹음과 지난 자른 파일 정리"""
    def run():
        try:
            with _db() as conn:
                pending = [r['id'] for r in conn.execute("SELECT id FROM karaoke_sessions WHERE status = 'processing'")]
            for sid in pending:
                _queue_work(sid)
            cleanup()
            if MUSIC_DIR:
                _queue_work(0, 'scan')
                # 폴더에 아직 곡 파일을 안 만든 앱 녹음 (폴더를 연결하기 전에 받은 것 등)
                with _db() as conn:
                    for r in conn.execute("SELECT id FROM karaoke_sessions WHERE kind = 'app' AND status = 'ready'"):
                        _queue_work(r['id'], 'export')
            # 음정을 아직 계산하지 않았거나 예전 기준으로 계산한 녹음·폴더 곡
            import karaoke_pitch
            with _db() as conn:
                todo = [('session', r['id']) for r in conn.execute("SELECT id FROM karaoke_sessions WHERE kind = 'app' AND status = 'ready' ORDER BY id DESC")
                        if karaoke_pitch.stale(pitch_path(r['id']))]
                todo += [('song', r['id']) for r in conn.execute("SELECT g.id FROM karaoke_songs g JOIN karaoke_sessions s ON s.id = g.session_id "
                                                                    "WHERE s.kind = 'folder' AND g.file != '' ORDER BY g.id DESC")
                         if karaoke_pitch.stale(song_pitch_path(r['id']))]
            # 나누기만 하고 제목을 맞히기 전에 서버가 다시 켜진 녹음 (음정을 다시 계산할 것은 그 뒤에 저절로)
            import karaoke_auto
            for sid in karaoke_auto.waiting():
                if ('session', sid) not in todo:
                    todo.insert(0, ('session', sid))
            for kind, num in todo:
                _queue_pitch(num, kind)
        except Exception as e:
            log_msg(f"[노래] 시작 정리 실패: {short_err(e)}", "WARN")
    threading.Thread(target=run, name='karaoke-start', daemon=True).start()


def cleanup(now=None):
    now = now or time.time()
    if os.path.isdir(CUT_DIR):
        for name in os.listdir(CUT_DIR):
            p = os.path.join(CUT_DIR, name)
            try:
                if now - os.path.getmtime(p) > CUT_KEEP_SECONDS:
                    os.remove(p)
            except OSError:
                pass
    limit = datetime.fromtimestamp(now - STALE_UPLOAD_DAYS * 86400).strftime('%Y-%m-%d %H:%M:%S')
    with _db() as conn, conn:
        stale = conn.execute("SELECT id, client_id FROM karaoke_sessions WHERE status = 'uploading' AND updated_at < ?", (limit,)).fetchall()
        for r in stale:
            conn.execute("DELETE FROM karaoke_sessions WHERE id = ?", (r['id'],))
            conn.execute("DELETE FROM karaoke_songs WHERE session_id = ?", (r['id'],))
    for r in stale:
        try:
            os.remove(part_path(r['client_id']))
        except OSError:
            pass


# ==========================================
# 보기
# ==========================================
def _cuts(conn, session_id):
    return [{'id': r['id'], 'start': r['start'], 'end': r['end'], 'label': r['label']}
            for r in conn.execute("SELECT * FROM karaoke_cuts WHERE session_id = ? ORDER BY start", (session_id,))]


def segments(start, end, cuts):
    """[start, end]에서 빼낸 구간을 뺀 남은 조각들 [(a, b), ...]"""
    out, pos = [], start
    for c in sorted(cuts, key=lambda c: c['start']):
        if c['end'] <= pos or c['start'] >= end:
            continue
        if c['start'] > pos:
            out.append((pos, c['start']))
        pos = max(pos, c['end'])
    if pos < end:
        out.append((pos, end))
    return out


def _length(start, end, cuts):
    return round(sum(b - a for a, b in segments(start, end, cuts)), 2)


def _songs(conn, session_id, duration, cuts=None):
    cuts = _cuts(conn, session_id) if cuts is None else cuts
    rows = conn.execute("SELECT id, start, title, favorite, file FROM karaoke_songs WHERE session_id = ? ORDER BY start", (session_id,)).fetchall()
    folder = bool(rows) and bool(rows[0]['file'])
    out = []
    for i, r in enumerate(rows):
        end = rows[i + 1]['start'] if i + 1 < len(rows) else duration
        item = {'id': r['id'], 'n': i + 1, 'start': r['start'], 'end': end, 'length': _length(r['start'], end, cuts),
                'title': r['title'], 'favorite': bool(r['favorite'])}
        if folder:
            item['src'] = f"/api/ledger/karaoke/file/{r['id']}"   # 폴더 곡: 곡마다 파일
        out.append(item)
    return out


def _brief(conn, r):
    counts = conn.execute("SELECT COUNT(*) AS n, SUM(favorite) AS f FROM karaoke_songs WHERE session_id = ?", (r['id'],)).fetchone()
    cut = round(r['duration'] - _length(0, r['duration'], _cuts(conn, r['id'])), 2)
    # 목록 줄에 곡 칩으로 보여줄 곡들 (부른 순서): {id, t: 제목('' = 제목 없음), f: ★}
    titles = [{'id': g['id'], 't': g['title'] or '', 'f': bool(g['favorite'])} for g in conn.execute(
        "SELECT id, title, favorite FROM karaoke_songs WHERE session_id = ? ORDER BY start", (r['id'],))]
    # 음정 분석이 어디까지 됐나 (폴더 녹음은 곡마다 따로라 가장 덜 된 곡)
    got = [analysis('song', g['id']) for g in titles] if r['kind'] == 'folder' else [analysis('session', r['id'])]
    done = next((k for k in (None, 'run', 'nas', 'pc') if k in got), None) if r['status'] == 'ready' else None
    return {'id': r['id'], 'title': r['title'], 'started_at': r['started_at'], 'duration': r['duration'], 'size': r['size'],
            'status': r['status'], 'pitch': done, 'songs': counts['n'] or 0, 'favorites': counts['f'] or 0, 'cut': cut, 'kind': r['kind'],
            'titles': titles}


SUGGEST_MIN_SECONDS = 20


def suggestions(peak_data, cuts, songs=None):
    """조용한 구간 추천: 파형이 녹음의 큰 소리(위 10%)의 1/5보다 작은 채로 20초 넘게 이어진 곳 (앞뒤 1초는 남김).
    이미 빼낸 구간과 겹치면 뺌"""
    p, step = peak_data.get('peaks') or [], peak_data.get('step') or PEAK_STEP
    if len(p) < SUGGEST_MIN_SECONDS / step:
        return []
    loud = sorted(p)[int(len(p) * 0.9)]
    limit = max(3, loud * 0.2)
    out, run = [], None
    for i, v in enumerate(p + [limit + 1]):
        if v <= limit:
            run = i if run is None else run
        elif run is not None:
            a, b = run * step + 1, i * step - 1
            if b - a >= SUGGEST_MIN_SECONDS - 2 and not any(c['start'] < b and c['end'] > a for c in cuts):
                out.append({'start': round(a, 1), 'end': round(b, 1)})
            run = None
    return out


def recent_titles(conn, limit=12, user=None):
    """최근에 부른 곡 제목 (편집 화면 칩): 그 사람의 최근 녹음부터, 같은 제목은 한 번"""
    seen, out = set(), []
    cond, args = _mine(user)
    for r in conn.execute(f"""SELECT g.title FROM karaoke_songs g JOIN karaoke_sessions s ON s.id = g.session_id
                              WHERE g.title != '' AND {cond} ORDER BY s.started_at DESC, g.start DESC LIMIT 500""", args):
        key = r['title'].lower()
        if key not in seen:
            seen.add(key)
            out.append(r['title'])
            if len(out) >= limit:
                break
    return out


SHUFFLE_MIN_SECONDS = 3


def state(user=None):
    """목록: 그 사람의 녹음(최근부터, 올리는 중인 것은 빼고)·즐겨찾기 곡. 폴더를 훑은 지 1분이 지났으면 뒤에서 다시"""
    cond, args = _mine(user)
    if MUSIC_DIR and time.time() - _scan_state['at'] > 60:
        _scan_state['at'] = time.time()
        _queue_work(0, 'scan')
    with _db() as conn:
        sessions = [_brief(conn, r) for r in conn.execute(
            f"SELECT * FROM karaoke_sessions s WHERE status != 'uploading' AND {cond} ORDER BY started_at DESC, id DESC", args)]
        favs = []
        for r in conn.execute(f"""SELECT g.id, g.session_id, g.start, g.title, s.title AS s_title, s.started_at, s.duration
                                  FROM karaoke_songs g JOIN karaoke_sessions s ON s.id = g.session_id
                                  WHERE g.favorite = 1 AND s.status != 'uploading' AND {cond} ORDER BY g.fav_at DESC, g.id DESC""", args):
            nxt = conn.execute("SELECT MIN(start) FROM karaoke_songs WHERE session_id = ? AND start > ?", (r['session_id'], r['start'])).fetchone()[0]
            n = conn.execute("SELECT COUNT(*) FROM karaoke_songs WHERE session_id = ? AND start <= ?", (r['session_id'], r['start'])).fetchone()[0]
            end = nxt if nxt is not None else r['duration']
            favs.append({'id': r['id'], 'session_id': r['session_id'], 'n': n, 'title': r['title'], 'start': r['start'], 'end': end,
                         'length': _length(r['start'], end, _cuts(conn, r['session_id'])),
                         'session_title': r['s_title'], 'started_at': r['started_at']})
        # 전체 랜덤 재생 후보: 준비된 녹음의 곡 (빼낸 구간을 뺀 길이가 3초 넘는 것) — {id, s: 녹음, t: 제목, f: ★}
        songs_all = []
        for r in conn.execute(f"SELECT id, duration FROM karaoke_sessions s WHERE status = 'ready' AND {cond} ORDER BY started_at DESC, id DESC", args):
            songs_all += [{'id': g['id'], 's': r['id'], 't': g['title'], 'f': g['favorite']}
                          for g in _songs(conn, r['id'], r['duration']) if g['length'] > SHUFFLE_MIN_SECONDS]
    return {'sessions': sessions, 'favorites': favs, 'songs': songs_all, 'ffmpeg': bool(_ffmpeg())}


SEARCH_LIMIT = 100


def _norm(text):
    """찾기용: 대소문자·띄어쓰기를 가리지 않음"""
    return ''.join((text or '').lower().split())


def search(q, user=None):
    """노래 찾기: 그 사람의 곡 제목(앱·폴더 녹음 모두)과 녹음 이름. 최근 녹음부터, 곡은 100개까지"""
    cond, args = _mine(user)
    key = _norm(q)[:40]
    if not key:
        return {'q': '', 'songs': [], 'sessions': [], 'more': False}
    songs, sessions, more = [], [], False
    with _db() as conn:
        for r in conn.execute(f"SELECT * FROM karaoke_sessions s WHERE status != 'uploading' AND {cond} ORDER BY started_at DESC, id DESC", args):
            if key in _norm(r['title']):
                sessions.append(_brief(conn, r))
            if more:
                continue
            titles = conn.execute("SELECT title FROM karaoke_songs WHERE session_id = ? AND title != ''", (r['id'],)).fetchall()
            if not any(key in _norm(t['title']) for t in titles):
                continue
            for g in _songs(conn, r['id'], r['duration']):
                if key not in _norm(g['title']):
                    continue
                if len(songs) >= SEARCH_LIMIT:
                    more = True
                    break
                songs.append({'id': g['id'], 'session_id': r['id'], 'n': g['n'], 'title': g['title'], 'length': g['length'],
                              'favorite': g['favorite'], 'session_title': r['title'], 'started_at': r['started_at'], 'kind': r['kind']})
    return {'q': q, 'songs': songs, 'sessions': sessions, 'more': more}


def session(session_id, user=None):
    with _db() as conn:
        r = _session(conn, session_id)
        if r['status'] == 'uploading':
            raise KaraokeError('아직 올리는 중이에요.')
        cuts = _cuts(conn, r['id'])
        items = _songs(conn, r['id'], r['duration'], cuts)
        out = {'session': {**_brief(conn, r), 'ext': r['ext']}, 'items': items, 'cuts': cuts,
               'suggest': suggestions(peaks(r['id']), cuts), 'recent': recent_titles(conn, user=user)}
    if r['kind'] == 'app' and r['status'] == 'ready':
        import karaoke_ai   # AI 정리 (karaoke_ai가 이 모듈을 씀)
        out['ai'] = karaoke_ai.view(r['id'], items, cuts, r['duration'])
        import karaoke_auto
        out['auto'] = karaoke_auto.view(r['id'])   # 저절로 나눈 녹음인지
    return out


def _read_peaks(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def peaks(session_id):
    """녹음의 파형. 폴더 녹음은 곡마다 파형을 이어 붙임 (아직 없는 곡은 0, 곡 길이에 맞춰 자르거나 채움)"""
    with _db() as conn:
        r = conn.execute("SELECT kind FROM karaoke_sessions WHERE id = ?", (int(session_id),)).fetchone()
        songs = [dict(g) for g in conn.execute("SELECT id, dur FROM karaoke_songs WHERE session_id = ? ORDER BY start", (int(session_id),))] \
            if r and r['kind'] == 'folder' else None
    if songs is None:
        return _read_peaks(peaks_path(session_id)) or {'step': PEAK_STEP, 'peaks': []}
    out = []
    for g in songs:
        n = int(round(g['dur'] / PEAK_STEP))
        p = (_read_peaks(song_peaks_path(g['id'])) or {}).get('peaks') or []
        out += (p + [0] * n)[:n]
    return {'step': PEAK_STEP, 'peaks': out if any(out) else []}


def analysis(kind, num):
    """음정 분석이 어디까지 됐나: 'pc' 집 PC의 정밀 분석 · 'nas' NAS의 간이 분석 · 'run' 아직 하는 중 · None 이 서버에서는 못 함.
    화면은 NAS가 뒤에서 하는 분석(karaoke_sep)이 끝나기 전에는 빠른 계산(karaoke_pitch)을 보이고, 그동안은 '하는 중'"""
    import karaoke_pitch
    import karaoke_sep
    hq, sep, quick = (f(num) for f in ((song_pitch_hq_path, song_pitch_sep_path, song_pitch_path) if kind == 'song' else
                                       (pitch_hq_path, pitch_sep_path, pitch_path)))
    if os.path.isfile(hq):
        return 'pc'
    try:
        size = os.path.getsize(sep)
    except OSError:
        size = 0
    data = karaoke_pitch.read(sep) if 0 < size < 500 else None     # 짧은 파일은 하는 중·그만둠 표시일 수 있음 (pitch_worker._mark)
    if size >= 500 or data and (data.get('v') or data.get('fail')):
        return 'nas'
    if os.path.isfile(quick):
        return 'run' if size or karaoke_sep.ready() else 'nas'     # 뒤에서 할 모델이 없으면 빠른 계산이 끝
    return 'run' if karaoke_pitch.available() and _ffmpeg() else None


def pitch(song_id):
    """곡 하나의 음정: {'state': 'ready'|'wait'|'off'|'none', 'step', 'start'(녹음 안 시각, v[0]의 자리), 'v', 'sum'(음역), 'by'(analysis)}.
    빼낸 구간도 v에는 그대로 있음 (화면이 건너뜀). 음역 요약은 빼낸 구간을 빼고.
    짧게 튄 음과 외딴 점은 지워서 줌 (karaoke_pitch.tidy, 저장된 파일은 그대로)"""
    import karaoke_pitch
    with _db() as conn:
        g = conn.execute("SELECT g.id, g.start, g.session_id, s.kind, s.status, s.duration FROM karaoke_songs g "
                         "JOIN karaoke_sessions s ON s.id = g.session_id WHERE g.id = ?", (int(song_id),)).fetchone()
        if not g:
            raise KaraokeError('없는 곡이에요.')
        nxt = conn.execute("SELECT MIN(start) AS t FROM karaoke_songs WHERE session_id = ? AND start > ?", (g['session_id'], g['start'])).fetchone()
        cuts = _cuts(conn, g['session_id'])
    end = nxt['t'] if nxt and nxt['t'] is not None else g['duration']
    folder = g['kind'] == 'folder'
    # 메인PC의 정밀 계산(karaoke_hq) → NAS가 뒤에서 다시 한 계산(karaoke_sep) → NAS가 바로 한 빠른 계산 중 있는 것
    num = g['id'] if folder else g['session_id']
    hq = karaoke_pitch.read(song_pitch_hq_path(num) if folder else pitch_hq_path(num))
    sep = karaoke_pitch.read(song_pitch_sep_path(num) if folder else pitch_sep_path(num))
    data = next((d for d in (hq, sep) if d and d.get('v')), None) or karaoke_pitch.read(song_pitch_path(num) if folder else pitch_path(num))
    if not data:
        return {'state': 'wait' if karaoke_pitch.available() and _ffmpeg() else 'off'}
    step, v = data.get('step') or karaoke_pitch.STEP, data.get('v') or []
    if data.get('fail') or not v:
        return {'state': 'none'}
    base = g['start'] if folder else 0.0          # v[0]이 녹음 안 어느 시각인지 (폴더 곡은 곡 파일이 따로)
    a = max(0, int((g['start'] - base) / step))
    b = min(len(v), int((end - base) / step) + 1)
    pad = min(a, karaoke_pitch.TIDY_PAD)
    part = karaoke_pitch.tidy(v[a - pad:b + karaoke_pitch.TIDY_PAD])[pad:pad + max(0, b - a)]   # 튀는 음·외딴 점은 지우고 보냄
    kept = [x for k, x in enumerate(part) if not any(c['start'] <= base + (a + k) * step < c['end'] for c in cuts)]
    return {'state': 'ready', 'step': step, 'start': round(base + a * step, 3), 'v': part, 'sum': karaoke_pitch.summary(kept),
            'hq': data is hq, 'by': analysis('song' if folder else 'session', num)}


def audio_file(session_id):
    """(경로, 형식) 또는 None"""
    with _db() as conn:
        r = conn.execute("SELECT * FROM karaoke_sessions WHERE id = ?", (int(session_id),)).fetchone()
    if not r or r['status'] == 'uploading':
        return None
    p = audio_path(r['id'], r['ext'])
    return (p, r['ext']) if os.path.isfile(p) else None


def _file_name(started_at, title, song=None):
    base = title or f"{int(started_at[5:7])}월 {int(started_at[8:10])}일 녹음"
    if song:
        base = f"{base} {song['n']:02d} {song['title'] or '곡'}"
    return re.sub(r'[\\/:*?"<>|]+', '_', base).strip() or 'karaoke'


def song_file(song_id):
    """곡 하나를 잘라 둔 파일 (경로, 받을 이름). ffmpeg가 없으면 KaraokeError. 폴더 곡은 그 파일 그대로"""
    found = folder_file(song_id)
    if found:
        return found[0], os.path.basename(found[0])
    with _db() as conn:
        g = conn.execute("SELECT * FROM karaoke_songs WHERE id = ?", (int(song_id),)).fetchone()
        if not g:
            raise KaraokeError('없는 곡이에요.')
        r = _session(conn, g['session_id'])
        cuts = _cuts(conn, r['id'])
        song = next(s for s in _songs(conn, r['id'], r['duration'], cuts) if s['id'] == g['id'])
    parts = segments(song['start'], song['end'], cuts)
    if not parts:
        raise KaraokeError('이 곡은 모두 빼낸 구간이에요.')
    src = audio_file(r['id'])
    if not src:
        raise KaraokeError('녹음 파일이 없어요.')
    ffmpeg = _ffmpeg()
    if not ffmpeg:
        raise KaraokeError('서버에 ffmpeg가 없어 곡을 자를 수 없어요.')
    os.makedirs(CUT_DIR, exist_ok=True)
    key = '_'.join(f'{a:.2f}-{b:.2f}' for a, b in parts)
    dst = os.path.join(CUT_DIR, f"{g['id']}_{hashlib.sha1(key.encode()).hexdigest()[:12]}.m4a")
    if not os.path.isfile(dst):
        _cut_file(ffmpeg, src[0], parts, dst)   # 빼낸 구간을 건너뛰고 이어 붙임 (다시 압축하지 않음)
    return dst, _file_name(r['started_at'], r['title'], song) + '.m4a'


# ---- 바깥 브라우저용 10분 열쇠 주소
_links = {}
_links_lock = threading.Lock()


def make_link(kind, item_id, now=None):
    now = now or time.time()
    key = secrets.token_urlsafe(18)
    with _links_lock:
        for k in [k for k, v in _links.items() if v[2] < now]:
            del _links[k]
        _links[key] = (kind, int(item_id), now + LINK_SECONDS)
    return key


def link_target(key, now=None):
    with _links_lock:
        v = _links.get(key)
    if not v or v[2] < (now or time.time()):
        return None
    return v[0], v[1]


def session_download_name(session_id):
    with _db() as conn:
        r = _session(conn, session_id)
    return _file_name(r['started_at'], r['title']) + '.' + r['ext']


# ==========================================
# 고치기
# ==========================================
def act(user, params):
    """{action: rename|song-title|song-fav|song-start|split|merge|delete|link, ...}. 앱 녹음을 고치면 폴더의 곡 파일도 다시.
    남의 녹음·곡·구간이면 거절 (begin·finish는 자기 녹음 이름으로만)"""
    action = params.get('action') if isinstance(params, dict) else None
    if action not in ('begin', 'finish'):
        if params.get('song') is not None and action != 'restore':
            check(user, song_id=params.get('song'))
        elif params.get('cut') is not None and action in ('cut-update', 'cut-remove'):
            check(user, cut_id=params.get('cut'))
        else:
            check(user, session_id=params.get('id'))
    out = _act(user, params)
    sid = out.get('session', {}).get('id') if isinstance(out, dict) else None
    if sid and out['session'].get('kind') == 'app' and params.get('action') not in ('link', 'song-fav', 'rename', 'ai-start', 'ai-skip', 'ai-title'):
        _queue_work(sid, 'export')
    return out


def _folder_guard(conn, sid, action):
    r = _session(conn, sid)
    if r['kind'] == 'folder' and action not in ('rename', 'song-title', 'song-fav', 'link'):
        raise KaraokeError(FOLDER_ONLY if action != 'delete' else '폴더에서 가져온 녹음은 앱에서 지우지 않아요. 파일은 NAS의 music/녹음 폴더에서 지워 주세요.')
    return r


def _rename_folder_file(conn, g, title):
    """폴더 곡 제목 = 파일 이름 ('날짜 제목.확장자')"""
    if not title:
        raise KaraokeError('폴더 곡은 제목(파일 이름)이 있어야 해요.')
    old = g['file']
    stem, ext = old.rsplit('.', 1)
    m = FOLDER_NAME_RE.match(stem)
    date = m.group(1) if m else None
    new = _safe_name(f'{date} {title}' if date else title) + '.' + ext
    if new == old:
        return
    if os.path.exists(music_path(new)):
        raise KaraokeError('같은 이름의 파일이 이미 있어요.')
    os.rename(music_path(old), music_path(new))
    conn.execute("UPDATE karaoke_songs SET file = ? WHERE id = ?", (new, g['id']))


def _act(user, params):
    action = params.get('action')
    if action == 'begin':
        return begin(user, params)
    if action == 'finish':
        return finish(user, params)
    if action == 'link':
        if params.get('song'):
            song_file(params['song'])   # 미리 잘라 둠 (안 되면 여기서 이유)
            return {'url': f"/api/ledger/karaoke-dl/{make_link('song', params['song'])}"}
        with _db() as conn:
            if _session(conn, _int(params.get('id')))['kind'] == 'folder':
                raise KaraokeError('폴더 녹음은 곡마다 내려받아 주세요.')
        if not audio_file(_int(params.get('id'))):
            raise KaraokeError('녹음 파일이 없어요.')
        return {'url': f"/api/ledger/karaoke-dl/{make_link('session', params['id'])}"}
    if action == 'rename':
        sid = _int(params.get('id'))
        with _db() as conn, conn:
            _session(conn, sid)
            conn.execute("UPDATE karaoke_sessions SET title = ?, updated_at = ? WHERE id = ?", (_title(params.get('title'), TITLE_MAX), _now(), sid))
        return session(sid, user)
    if action == 'delete':
        sid = _int(params.get('id'))
        with _db() as conn, conn:
            r = _folder_guard(conn, sid, action)
            song_ids = [x['id'] for x in conn.execute("SELECT id FROM karaoke_songs WHERE session_id = ?", (sid,))]
            conn.execute("DELETE FROM karaoke_songs WHERE session_id = ?", (sid,))
            conn.execute("DELETE FROM karaoke_cuts WHERE session_id = ?", (sid,))
            conn.execute("DELETE FROM karaoke_sessions WHERE id = ?", (sid,))
        for p in {audio_path(sid, 'aac'), audio_path(sid, 'm4a'), audio_path(sid, r['ext']), peaks_path(sid), pitch_path(sid), pitch_hq_path(sid), pitch_sep_path(sid),
                  part_path(r['client_id'])}:
            try:
                os.remove(p)
            except OSError:
                pass
        _remove_cuts(song_ids)
        import karaoke_ai
        karaoke_ai.remove(sid)
        import karaoke_auto
        karaoke_auto.remove(sid)
        _queue_work(sid, 'export')   # 폴더에 만든 곡 파일도 지움 (녹음이 없으면 모두)
        log_msg(f"[노래] 녹음 지움: {sid} by {user['name']}")
        return state(user)
    if action in ('cut-add', 'cut-update', 'cut-remove', 'restore'):
        return _cut_act(action, params, user)
    if action in ('ai-start', 'ai-apply', 'ai-skip', 'ai-title'):
        # AI 정리: ai-start {id, again?, titles?} (뒤에서 듣기 시작, titles면 제목만 다시)
        #          · ai-apply {id, kind?: cuts|splits|titles, i?, title?, start?, end?, label?}
        #            (제안 적용, 제목은 다른 후보·직접 쓴 것, 빼기는 직접 고른 범위)
        #          · ai-skip {id, i} 빼기 제안 치우기 · {id, start, end, back: true} 되살리기 · ai-title {id, k} 곡 하나 제목 다시
        import karaoke_ai
        sid = _int(params.get('id'))
        if action == 'ai-start':
            karaoke_ai.start(sid, bool(params.get('again')), bool(params.get('titles')))
            return session(sid, user)
        if action == 'ai-title':
            karaoke_ai.retitle(sid, _int(params.get('k')))
            return session(sid, user)
        if action == 'ai-skip':
            if params.get('back'):
                return karaoke_ai.skip(sid, None, (_seconds(params.get('start')), _seconds(params.get('end'))))
            return karaoke_ai.skip(sid, _int(params.get('i')))
        kind = params.get('kind')
        span = (_seconds(params.get('start')), _seconds(params.get('end'))) if kind == 'cuts' and 'start' in params else None
        return karaoke_ai.apply(sid, kind, _int(params.get('i')) if kind is not None else None,
                                params.get('title') if kind == 'titles' else None, span,
                                _title(params.get('label'), CUT_LABEL_MAX) if span and 'label' in params else None)
    if action == 'split':
        # 지금 재생 위치(at)에서 새 곡 시작
        sid, at = _int(params.get('id')), _seconds(params.get('at'))
        with _db() as conn, conn:
            r = _folder_guard(conn, sid, action)
            starts = [x['start'] for x in conn.execute("SELECT start FROM karaoke_songs WHERE session_id = ?", (sid,))]
            if at >= r['duration'] - MIN_SONG_SECONDS or any(abs(at - s) < MIN_SONG_SECONDS for s in starts):
                raise KaraokeError('곡 경계와 너무 가까워요.')
            conn.execute("INSERT INTO karaoke_songs(session_id, start, title) VALUES(?, ?, '')", (sid, at))
        return session(sid, user)
    # 곡 하나
    gid = _int(params.get('song'))
    with _db() as conn, conn:
        g = conn.execute("SELECT * FROM karaoke_songs WHERE id = ?", (gid,)).fetchone()
        if not g:
            raise KaraokeError('없는 곡이에요.')
        sid = g['session_id']
        r = _folder_guard(conn, sid, action)
        if action == 'song-title':
            title = _title(params.get('title'), SONG_TITLE_MAX)
            if r['kind'] == 'folder':
                _rename_folder_file(conn, g, title)
            conn.execute("UPDATE karaoke_songs SET title = ? WHERE id = ?", (title, gid))
        elif action == 'song-fav':
            on = bool(params.get('on'))
            conn.execute("UPDATE karaoke_songs SET favorite = ?, fav_at = ? WHERE id = ?", (int(on), _now() if on else None, gid))
        elif action == 'song-start':
            # 곡 시작 자리 옮기기 (첫 곡은 늘 0초). 앞뒤 곡 경계 사이에서만
            if g['start'] == 0:
                raise KaraokeError('첫 곡의 시작은 옮길 수 없어요.')
            at = _seconds(params.get('start'))
            prev = conn.execute("SELECT MAX(start) FROM karaoke_songs WHERE session_id = ? AND start < ?", (sid, g['start'])).fetchone()[0] or 0
            nxt = conn.execute("SELECT MIN(start) FROM karaoke_songs WHERE session_id = ? AND start > ?", (sid, g['start'])).fetchone()[0]
            if at - prev < MIN_SONG_SECONDS or at > (nxt if nxt is not None else r['duration']) - MIN_SONG_SECONDS:
                raise KaraokeError('앞뒤 곡 사이에서만 옮길 수 있어요.')
            conn.execute("UPDATE karaoke_songs SET start = ? WHERE id = ?", (at, gid))
        elif action == 'song-remove':
            # 곡 전체를 빼낸 구간으로 (노래가 아니었을 때): 그 범위를 빼고 경계는 없앰. 첫 곡이면 다음 곡이 첫 곡 자리를 이어받음
            rows = conn.execute("SELECT * FROM karaoke_songs WHERE session_id = ? ORDER BY start", (sid,)).fetchall()
            if len(rows) < 2:
                raise KaraokeError('곡이 하나뿐이라 뺄 수 없어요. 구간 빼기를 써 주세요.')
            i = next(k for k, x in enumerate(rows) if x['id'] == gid)
            end = rows[i + 1]['start'] if i + 1 < len(rows) else r['duration']
            _add_cut(conn, sid, g['start'], end, _title(params.get('label'), CUT_LABEL_MAX))
            if i == 0:
                nxt = rows[1]
                conn.execute("UPDATE karaoke_songs SET title = ?, favorite = ?, fav_at = ? WHERE id = ?",
                             (nxt['title'], nxt['favorite'], nxt['fav_at'], gid))
                conn.execute("DELETE FROM karaoke_songs WHERE id = ?", (nxt['id'],))
            else:
                conn.execute("DELETE FROM karaoke_songs WHERE id = ?", (gid,))
        elif action == 'merge':
            # 이 곡을 앞 곡에 붙임 (경계를 없앰). 제목은 앞 곡 것, 앞 곡에 제목이 없으면 이 곡 것
            if g['start'] == 0:
                raise KaraokeError('첫 곡은 앞 곡이 없어요.')
            prev = conn.execute("SELECT * FROM karaoke_songs WHERE session_id = ? AND start < ? ORDER BY start DESC LIMIT 1", (sid, g['start'])).fetchone()
            if prev and not prev['title'] and g['title']:
                conn.execute("UPDATE karaoke_songs SET title = ? WHERE id = ?", (g['title'], prev['id']))
            if prev and g['favorite'] and not prev['favorite']:
                conn.execute("UPDATE karaoke_songs SET favorite = 1, fav_at = ? WHERE id = ?", (g['fav_at'] or _now(), prev['id']))
            conn.execute("DELETE FROM karaoke_songs WHERE id = ?", (gid,))
        else:
            raise KaraokeError('알 수 없는 요청이에요.')
    return session(sid, user)


CUT_LABEL_MAX = 20


def _add_cut(conn, sid, start, end, label):
    """빼낸 구간 더하기: 겹치거나 맞닿은 구간은 하나로 (이름은 있는 것)"""
    for c in conn.execute("SELECT * FROM karaoke_cuts WHERE session_id = ? AND start <= ? AND end >= ?", (sid, end, start)).fetchall():
        start, end = min(start, c['start']), max(end, c['end'])
        label = label or c['label']
        conn.execute("DELETE FROM karaoke_cuts WHERE id = ?", (c['id'],))
    conn.execute("INSERT INTO karaoke_cuts(session_id, start, end, label) VALUES(?, ?, ?, ?)", (sid, start, end, label))


def _range(r, params):
    start, end = _seconds(params.get('start')), _seconds(params.get('end'))
    end = min(end, r['duration'])
    if end - start < 0.5:
        raise KaraokeError('뺄 구간이 너무 짧아요.')
    return start, end


def _cut_act(action, params, user=None):
    """빼낸 구간: cut-add {id, start, end, label} · cut-update {cut, start, end, label} · cut-remove {cut} (되살리기)
    · restore {id, items: [{id, start, title, favorite}], cuts: [{start, end, label}]} (되돌리기: 고치기 전 그대로)"""
    with _db() as conn, conn:
        if action == 'cut-add':
            sid = _int(params.get('id'))
            r = _folder_guard(conn, sid, action)
            start, end = _range(r, params)
            _add_cut(conn, sid, start, end, _title(params.get('label'), CUT_LABEL_MAX))
        elif action == 'restore':
            sid = _int(params.get('id'))
            r = _folder_guard(conn, sid, action)
            items, cuts = params.get('items'), params.get('cuts')
            if not isinstance(items, list) or not items or not isinstance(cuts, list) or len(items) > SONGS_MAX or len(cuts) > SONGS_MAX:
                raise KaraokeError('되돌리지 못했어요.')
            fav = {x['id']: x['fav_at'] for x in conn.execute("SELECT id, fav_at FROM karaoke_songs WHERE session_id = ?", (sid,))}
            other = {x['id'] for x in conn.execute("SELECT id FROM karaoke_songs WHERE session_id != ?", (sid,))}
            conn.execute("DELETE FROM karaoke_songs WHERE session_id = ?", (sid,))
            conn.execute("DELETE FROM karaoke_cuts WHERE session_id = ?", (sid,))
            used = set()
            for it in items:
                if not isinstance(it, dict):
                    continue
                keep = it.get('id') if isinstance(it.get('id'), int) and it.get('id') not in other and it.get('id') not in used else None
                used.add(keep)
                on = bool(it.get('favorite'))
                conn.execute("INSERT INTO karaoke_songs(id, session_id, start, title, favorite, fav_at) VALUES(?, ?, ?, ?, ?, ?)",
                             (keep, sid, _seconds(it.get('start', 0)), _title(it.get('title'), SONG_TITLE_MAX), int(on),
                              (fav.get(keep) or _now()) if on else None))
            if not conn.execute("SELECT 1 FROM karaoke_songs WHERE session_id = ? AND start = 0", (sid,)).fetchone():
                conn.execute("UPDATE karaoke_songs SET start = 0 WHERE id = (SELECT id FROM karaoke_songs WHERE session_id = ? ORDER BY start LIMIT 1)", (sid,))
            for c in cuts:
                if isinstance(c, dict):
                    a, b = _range(r, c)
                    _add_cut(conn, sid, a, b, _title(c.get('label'), CUT_LABEL_MAX))
        else:
            cid = _int(params.get('cut'))
            c = conn.execute("SELECT * FROM karaoke_cuts WHERE id = ?", (cid,)).fetchone()
            if not c:
                raise KaraokeError('없는 구간이에요.')
            sid = c['session_id']
            r = _session(conn, sid)
            conn.execute("DELETE FROM karaoke_cuts WHERE id = ?", (cid,))
            if action == 'cut-update':
                start, end = _range(r, params)
                _add_cut(conn, sid, start, end, _title(params.get('label', c['label']), CUT_LABEL_MAX))
    return session(sid, user)


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        raise KaraokeError('잘못된 요청이에요.')


def _remove_cuts(song_ids):
    if not os.path.isdir(CUT_DIR):
        return
    prefixes = tuple(f'{i}_' for i in song_ids)
    for name in os.listdir(CUT_DIR):
        if prefixes and name.startswith(prefixes):
            try:
                os.remove(os.path.join(CUT_DIR, name))
            except OSError:
                pass
