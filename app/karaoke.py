"""노래 녹음 (/karaoke/, YeYe홈 앱의 '노래' 탭): 노래방에서 휴대폰으로 녹음한 것을 NAS에 모아 듣기. 가계부 관리자만.

- 휴대폰(앱 1.42부터)이 한 번 갈 때(세션) 처음부터 끝까지 끊지 않고 녹음. '다음 곡'을 누르면 곡이 바뀐 자리(초)만 표시
- 녹음 파일은 AAC(ADTS, .aac): 녹음 중 앱이 죽어도 그때까지는 들을 수 있는 형식. 끝나면 휴대폰이 조각조각 올림
  begin(client_id) → 받은 바이트 수부터 karaoke-upload?client=&offset= 로 이어 붙임 → finish(크기·길이·곡 경계)
- 다 받으면 따로 스레드에서 ffmpeg로 m4a로 다시 감쌈(다시 압축하지 않음, -c copy → 건너뛰기가 정확함)·길이·파형(0.5초마다 0~100).
  ffmpeg가 없으면 .aac 그대로, 파형 없이
- 곡은 경계(start)만 저장하고 파일은 자르지 않음 (경계를 고쳐도 바로). 곡 내려받기·공유 때만 ffmpeg로 잘라 cut/에 잠깐 둠
- 앱 안에서 내려받기는 바깥 브라우저가 받으므로(로그인 쿠키 없음) 10분짜리 열쇠 주소(link)로
- 표는 storage.py 스키마(karaoke_sessions·karaoke_songs)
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
TYPES = {'m4a': 'audio/mp4', 'aac': 'audio/aac'}


class KaraokeError(ValueError):
    """화면에 그대로 보일 거절 이유"""


def _ffmpeg():
    return shutil.which('ffmpeg')


def part_path(client_id):
    return os.path.join(DIR, f'{client_id}.part')


def audio_path(session_id, ext):
    return os.path.join(DIR, f'{int(session_id)}.{ext}')


def peaks_path(session_id):
    return os.path.join(DIR, f'{int(session_id)}.peaks.json')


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
    return {'id': row['id'], 'status': row['status'], 'received': _received(client, row)}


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
    if not row:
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


def _queue_work(session_id):
    global _worker
    with _work_lock:
        if session_id not in _work_queue:
            _work_queue.append(session_id)
        if _worker is None or not _worker.is_alive():
            _worker = threading.Thread(target=_work_loop, name='karaoke', daemon=True)
            _worker.start()
    _work_event.set()


def _work_loop():
    while True:
        with _work_lock:
            session_id = _work_queue.pop(0) if _work_queue else None
            if session_id is None:
                _work_event.clear()
        if session_id is None:
            if not _work_event.wait(3600):
                return
            continue
        try:
            process(session_id)
        except Exception as e:
            log_msg(f"[노래] 녹음 {session_id} 처리 실패: {short_err(e)}", "WARN")
            with _db() as conn, conn:
                conn.execute("UPDATE karaoke_sessions SET status = 'ready' WHERE id = ? AND status = 'processing'", (session_id,))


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
    """받은 .aac → m4a (faststart), 진짜 길이, 파형. ffmpeg가 없거나 실패하면 .aac 그대로"""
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
    with _db() as conn, conn:
        conn.execute("UPDATE karaoke_sessions SET status = 'ready', ext = ?, duration = ?, size = ?, updated_at = ? WHERE id = ?",
                     (ext, duration, os.path.getsize(src) if os.path.isfile(src) else row['size'], _now(), session_id))
        # 휴대폰이 알던 길이보다 짧으면 끝을 넘는 경계는 뺌 (첫 곡은 그대로)
        conn.execute("DELETE FROM karaoke_songs WHERE session_id = ? AND start > 0 AND start >= ?", (session_id, duration - MIN_SONG_SECONDS))
    log_msg(f"[노래] 녹음 {session_id} 준비됨 ({ext}, {duration:.0f}초)")


def start():
    """웹서버 시작 때: 처리하다 멈춘 녹음을 다시, 올리다 만 지 오래된 녹음과 지난 자른 파일 정리"""
    def run():
        try:
            with _db() as conn:
                pending = [r['id'] for r in conn.execute("SELECT id FROM karaoke_sessions WHERE status = 'processing'")]
            for sid in pending:
                _queue_work(sid)
            cleanup()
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
    rows = conn.execute("SELECT id, start, title, favorite FROM karaoke_songs WHERE session_id = ? ORDER BY start", (session_id,)).fetchall()
    out = []
    for i, r in enumerate(rows):
        end = rows[i + 1]['start'] if i + 1 < len(rows) else duration
        out.append({'id': r['id'], 'n': i + 1, 'start': r['start'], 'end': end, 'length': _length(r['start'], end, cuts),
                    'title': r['title'], 'favorite': bool(r['favorite'])})
    return out


def _brief(conn, r):
    counts = conn.execute("SELECT COUNT(*) AS n, SUM(favorite) AS f FROM karaoke_songs WHERE session_id = ?", (r['id'],)).fetchone()
    cut = round(r['duration'] - _length(0, r['duration'], _cuts(conn, r['id'])), 2)
    return {'id': r['id'], 'title': r['title'], 'started_at': r['started_at'], 'duration': r['duration'], 'size': r['size'],
            'status': r['status'], 'songs': counts['n'] or 0, 'favorites': counts['f'] or 0, 'cut': cut}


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


def recent_titles(conn, limit=12):
    """최근에 부른 곡 제목 (편집 화면 칩): 최근 녹음부터, 같은 제목은 한 번"""
    seen, out = set(), []
    for r in conn.execute("""SELECT g.title FROM karaoke_songs g JOIN karaoke_sessions s ON s.id = g.session_id
                             WHERE g.title != '' ORDER BY s.started_at DESC, g.start DESC LIMIT 500"""):
        key = r['title'].lower()
        if key not in seen:
            seen.add(key)
            out.append(r['title'])
            if len(out) >= limit:
                break
    return out


def state():
    """목록: 녹음(최근부터, 올리는 중인 것은 빼고)·즐겨찾기 곡"""
    with _db() as conn:
        sessions = [_brief(conn, r) for r in conn.execute(
            "SELECT * FROM karaoke_sessions WHERE status != 'uploading' ORDER BY started_at DESC, id DESC")]
        favs = []
        for r in conn.execute("""SELECT g.id, g.session_id, g.start, g.title, s.title AS s_title, s.started_at, s.duration
                                 FROM karaoke_songs g JOIN karaoke_sessions s ON s.id = g.session_id
                                 WHERE g.favorite = 1 AND s.status != 'uploading' ORDER BY g.fav_at DESC, g.id DESC"""):
            nxt = conn.execute("SELECT MIN(start) FROM karaoke_songs WHERE session_id = ? AND start > ?", (r['session_id'], r['start'])).fetchone()[0]
            n = conn.execute("SELECT COUNT(*) FROM karaoke_songs WHERE session_id = ? AND start <= ?", (r['session_id'], r['start'])).fetchone()[0]
            end = nxt if nxt is not None else r['duration']
            favs.append({'id': r['id'], 'session_id': r['session_id'], 'n': n, 'title': r['title'], 'start': r['start'], 'end': end,
                         'length': _length(r['start'], end, _cuts(conn, r['session_id'])),
                         'session_title': r['s_title'], 'started_at': r['started_at']})
    return {'sessions': sessions, 'favorites': favs, 'ffmpeg': bool(_ffmpeg())}


def session(session_id):
    with _db() as conn:
        r = _session(conn, session_id)
        if r['status'] == 'uploading':
            raise KaraokeError('아직 올리는 중이에요.')
        cuts = _cuts(conn, r['id'])
        return {'session': {**_brief(conn, r), 'ext': r['ext']}, 'items': _songs(conn, r['id'], r['duration'], cuts), 'cuts': cuts,
                'suggest': suggestions(peaks(r['id']), cuts), 'recent': recent_titles(conn)}


def peaks(session_id):
    try:
        with open(peaks_path(session_id), encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {'step': PEAK_STEP, 'peaks': []}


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
    """곡 하나를 잘라 둔 파일 (경로, 받을 이름). ffmpeg가 없으면 KaraokeError"""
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
        tmp = dst + '.tmp.m4a'
        listing = None
        if len(parts) == 1:
            cmd = [ffmpeg, '-hide_banner', '-nostdin', '-v', 'error', '-y', '-ss', f"{parts[0][0]:.2f}", '-to', f"{parts[0][1]:.2f}",
                   '-i', src[0], '-c', 'copy', '-movflags', '+faststart', tmp]
        else:
            # 빼낸 구간을 건너뛰고 이어 붙임 (같은 파일의 여러 조각, 다시 압축하지 않음)
            listing = dst + '.txt'
            path = src[0].replace("'", "'\\''")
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
            raise KaraokeError('곡을 자르지 못했어요.')
        os.replace(tmp, dst)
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
    """{action: rename|song-title|song-fav|song-start|split|merge|delete|link, ...}"""
    action = params.get('action')
    if action == 'begin':
        return begin(user, params)
    if action == 'finish':
        return finish(user, params)
    if action == 'link':
        if params.get('song'):
            song_file(params['song'])   # 미리 잘라 둠 (안 되면 여기서 이유)
            return {'url': f"/api/ledger/karaoke-dl/{make_link('song', params['song'])}"}
        if not audio_file(_int(params.get('id'))):
            raise KaraokeError('녹음 파일이 없어요.')
        return {'url': f"/api/ledger/karaoke-dl/{make_link('session', params['id'])}"}
    if action == 'rename':
        sid = _int(params.get('id'))
        with _db() as conn, conn:
            _session(conn, sid)
            conn.execute("UPDATE karaoke_sessions SET title = ?, updated_at = ? WHERE id = ?", (_title(params.get('title'), TITLE_MAX), _now(), sid))
        return session(sid)
    if action == 'delete':
        sid = _int(params.get('id'))
        with _db() as conn, conn:
            r = _session(conn, sid)
            song_ids = [x['id'] for x in conn.execute("SELECT id FROM karaoke_songs WHERE session_id = ?", (sid,))]
            conn.execute("DELETE FROM karaoke_songs WHERE session_id = ?", (sid,))
            conn.execute("DELETE FROM karaoke_cuts WHERE session_id = ?", (sid,))
            conn.execute("DELETE FROM karaoke_sessions WHERE id = ?", (sid,))
        for p in {audio_path(sid, 'aac'), audio_path(sid, 'm4a'), audio_path(sid, r['ext']), peaks_path(sid), part_path(r['client_id'])}:
            try:
                os.remove(p)
            except OSError:
                pass
        _remove_cuts(song_ids)
        log_msg(f"[노래] 녹음 지움: {sid} by {user['name']}")
        return state()
    if action in ('cut-add', 'cut-update', 'cut-remove', 'restore'):
        return _cut_act(action, params)
    if action == 'split':
        # 지금 재생 위치(at)에서 새 곡 시작
        sid, at = _int(params.get('id')), _seconds(params.get('at'))
        with _db() as conn, conn:
            r = _session(conn, sid)
            starts = [x['start'] for x in conn.execute("SELECT start FROM karaoke_songs WHERE session_id = ?", (sid,))]
            if at >= r['duration'] - MIN_SONG_SECONDS or any(abs(at - s) < MIN_SONG_SECONDS for s in starts):
                raise KaraokeError('곡 경계와 너무 가까워요.')
            conn.execute("INSERT INTO karaoke_songs(session_id, start, title) VALUES(?, ?, '')", (sid, at))
        return session(sid)
    # 곡 하나
    gid = _int(params.get('song'))
    with _db() as conn, conn:
        g = conn.execute("SELECT * FROM karaoke_songs WHERE id = ?", (gid,)).fetchone()
        if not g:
            raise KaraokeError('없는 곡이에요.')
        sid = g['session_id']
        r = _session(conn, sid)
        if action == 'song-title':
            conn.execute("UPDATE karaoke_songs SET title = ? WHERE id = ?", (_title(params.get('title'), SONG_TITLE_MAX), gid))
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
    return session(sid)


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


def _cut_act(action, params):
    """빼낸 구간: cut-add {id, start, end, label} · cut-update {cut, start, end, label} · cut-remove {cut} (되살리기)
    · restore {id, items: [{id, start, title, favorite}], cuts: [{start, end, label}]} (되돌리기: 고치기 전 그대로)"""
    with _db() as conn, conn:
        if action == 'cut-add':
            sid = _int(params.get('id'))
            r = _session(conn, sid)
            start, end = _range(r, params)
            _add_cut(conn, sid, start, end, _title(params.get('label'), CUT_LABEL_MAX))
        elif action == 'restore':
            sid = _int(params.get('id'))
            r = _session(conn, sid)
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
    return session(sid)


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
