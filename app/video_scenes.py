"""
동영상 장면 그림과 책갈피: 재생바를 끌 때의 미리보기, '장면' 칸, 책갈피 그림

장면 그림: 영상을 고르게 나눈 자리(최대 MAX_SCENES장)의 작은 그림을 한 장(장면판 JPEG)으로 붙여 output/video_scenes에 저장
- i번째 칸은 i × step초의 장면 (맨 처음 칸만 검은 화면을 피해 조금 뒤). 화면에서 누르면 바로 그 시각으로 감
- 옆에 .json(장 수·간격·칸 크기)을 함께 둠. .json이 있으면 다 된 것, count가 0이면 만들지 못한 영상
- 한 장마다 ffmpeg를 따로 짧게 돌림 → 메모리를 오래 쥐지 않고 언제든 멈출 수 있음. 뽑다 만 그림은 .part-… 폴더에 남겨 이어서 만듦
  (이 NAS에서 한 장에 480p 0.65초, 1080p 0.5~1.7초)

만드는 때 (변환 작업기 video_worker.scene_filler)
- 재생 화면이 부탁한 영상(video_scene_wants)은 시간과 관계없이 바로, 가장 나중에 부탁한 것부터
- 나머지는 자동 변환 시간(새벽)에 아무도 보지 않을 때 차례로 (즐겨찾기 → 보던 영상 → 최근에 들어온 것)

책갈피: DB video_marks (폰·PC 같음). 그림은 그 시각의 장면을 처음 볼 때 뽑아 저장
"""
import hashlib
import json
import os
import shutil
import struct
import subprocess
import time

from config import OUTPUT_DIR
from storage import _db, _now
import video_convert
import videos

SCENE_DIR = os.path.join(OUTPUT_DIR, 'video_scenes')
MARK_DIR = os.path.join(OUTPUT_DIR, 'video_marks')
MAX_SCENES = 100
# 장면 사이는 이보다 촘촘하지 않게 (초). 짧은 영상은 MIN_SCENES장까지는 더 촘촘히
MIN_STEP = 10
MIN_SCENES = 6
COLS = 10
# 칸의 긴 쪽 (px)
CELL = 240
# 첫 칸은 까만 화면이 많아 이만큼까지 뒤에서 (초)
FIRST_AT = 5
FRAME_TIMEOUT = 25
# 처음부터 이만큼 잇따라 못 뽑으면 포기
GIVE_UP_AFTER = 3
# 만들지 못한 영상을 다시 해 보기까지
RETRY_FAILED_SECONDS = 7 * 24 * 3600
KEEP_SECONDS = 24 * 3600
MAX_MARKS = 200
# 이보다 가까운 곳에 이미 책갈피가 있으면 새로 넣지 않음 (초)
MARK_GAP = 2
_FIT = (f"scale=w='if(gt(dar,1),{CELL},trunc({CELL}*dar/2)*2)':h='if(gt(dar,1),trunc({CELL}/dar/2)*2,{CELL})',setsar=1")


def plan(duration):
    """(장 수, 간격 초)"""
    if not duration or duration <= 0:
        return 0, 0
    count = max(int(duration // MIN_STEP), min(MIN_SCENES, int(duration)), 1)
    count = min(MAX_SCENES, count)
    return count, duration / count


def _base(full):
    """장면판 파일 이름(확장자 빼고). 영상이 바뀌면 다른 이름. 영상을 못 읽으면 None"""
    try:
        st = os.stat(full)
    except OSError:
        return None
    key = hashlib.sha1(f"{full}|s1|{st.st_mtime_ns}|{st.st_size}".encode('utf-8')).hexdigest()
    return os.path.join(SCENE_DIR, key[:2], key)


def _part_dir(base):
    return os.path.join(os.path.dirname(base), '.part-' + os.path.basename(base))


def _read_meta(base):
    try:
        with open(base + '.json', encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def info(rel, full=None):
    """재생 화면용: {'state': 'ready'|'making'|'waiting'|'none'|'failed', ...}"""
    full = full or videos.video_file(rel)
    base = _base(full) if full else None
    if not base:
        return None
    meta = _read_meta(base)
    if meta and meta.get('count'):
        return {'state': 'ready', 'tag': os.path.basename(base)[:12], **meta}
    if meta and time.time() - meta.get('at', 0) < RETRY_FAILED_SECONDS:
        return {'state': 'failed'}
    done = _done_frames(_part_dir(base))
    total = plan((video_convert.probe(rel, full) or {}).get('duration'))[0]
    if wanted(rel):
        return {'state': 'making' if done else 'waiting', 'done': len(done), 'total': total}
    return {'state': 'none', 'done': len(done), 'total': total}


def sheet_file(rel):
    """다 만든 장면판 JPEG 경로 또는 None"""
    full = videos.video_file(rel)
    base = _base(full) if full else None
    meta = _read_meta(base) if base else None
    return base + '.jpg' if meta and meta.get('count') and os.path.isfile(base + '.jpg') else None


# ==========================================
# 부탁 (웹서버가 넣고 변환 작업기가 꺼냄)
# ==========================================
def want(rel):
    with _db() as conn, conn:
        conn.execute("INSERT INTO video_scene_wants(path, asked_at) VALUES(?, ?) "
                     "ON CONFLICT(path) DO UPDATE SET asked_at = excluded.asked_at", (rel, time.time()))


def wanted(rel):
    with _db() as conn:
        return conn.execute("SELECT 1 FROM video_scene_wants WHERE path = ?", (rel,)).fetchone() is not None


def next_want():
    """가장 나중에 부탁한 영상 (지금 보고 있을 것이므로)"""
    with _db() as conn:
        row = conn.execute("SELECT path FROM video_scene_wants ORDER BY asked_at DESC LIMIT 1").fetchone()
    return row['path'] if row else None


def forget_want(rel):
    with _db() as conn, conn:
        conn.execute("DELETE FROM video_scene_wants WHERE path = ?", (rel,))


# ==========================================
# 만들기
# ==========================================
def _done_frames(part):
    try:
        return {int(n[:-4]) for n in os.listdir(part) if n.endswith('.jpg') and n[:-4].isdigit()}
    except OSError:
        return set()


def jpeg_size(path):
    """JPEG의 (너비, 높이). 못 읽으면 None"""
    try:
        with open(path, 'rb') as f:
            data = f.read()
    except OSError:
        return None
    pos = 2
    while pos + 9 < len(data) and data[pos] == 0xFF:
        marker, size = data[pos + 1], struct.unpack('>H', data[pos + 2:pos + 4])[0]
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            height, width = struct.unpack('>HH', data[pos + 5:pos + 9])
            return width, height
        pos += 2 + size
    return None


def _run(cmd, timeout):
    nice = shutil.which('nice')
    try:
        return subprocess.run(([nice, '-n', '10'] if nice and os.name != 'nt' else []) + cmd, stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=timeout, check=False).returncode == 0
    except (subprocess.TimeoutExpired, OSError):
        return False


def grab(source, at, out, scale):
    """source의 at초 장면 하나를 out(JPEG)으로. 됐으면 True"""
    tmp = f'{out}.{os.getpid()}.tmp'
    _run([videos._ffmpeg(), '-hide_banner', '-loglevel', 'error', '-y', '-ss', f'{at:.2f}', '-i', source, '-an', '-sn',
          '-frames:v', '1', '-vf', scale, '-q:v', '4', '-f', 'mjpeg', tmp], FRAME_TIMEOUT)
    try:
        if os.path.getsize(tmp) > 0:
            os.replace(tmp, out)
            return True
    except OSError:
        pass
    _remove(tmp)
    return False


def _remove(path):
    try:
        os.remove(path)
    except OSError:
        pass


def _write_meta(base, meta):
    tmp = f'{base}.json.{os.getpid()}.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(meta, f)
    os.replace(tmp, base + '.json')


def make(rel, keep_going=lambda: True):
    """영상 하나의 장면판을 만듦. 'done'·'failed'·'paused'(keep_going이 False가 됨: 뽑은 그림은 남겨 두고 다음에 이어서)·'skip'"""
    full = videos.video_file(rel)
    base = _base(full) if full else None
    if not base or not videos._ffmpeg():
        return 'skip'
    meta = _read_meta(base)
    if meta and (meta.get('count') or time.time() - meta.get('at', 0) < RETRY_FAILED_SECONDS):
        return 'skip'
    # 변환본이 있으면 그것으로 (재생하는 것과 같고 자리 찾기가 빠름)
    source = video_convert.converted_file(full) or full
    duration = (video_convert.probe(rel, full) or {}).get('duration') or 0
    count, step = plan(duration)
    part = _part_dir(base)
    if not count:
        os.makedirs(os.path.dirname(base), exist_ok=True)
        _write_meta(base, {'count': 0, 'at': time.time()})
        return 'failed'
    os.makedirs(part, exist_ok=True)
    done = _done_frames(part)
    missed = 0
    for i in range(count):
        if i in done:
            continue
        if not keep_going():
            return 'paused'
        at = i * step if i else min(step / 2, FIRST_AT)
        if grab(source, at, os.path.join(part, f'{i:03d}.jpg'), _FIT):
            done.add(i)
        else:
            missed += 1
            if not done and missed >= GIVE_UP_AFTER:
                break
    size = jpeg_size(os.path.join(part, f'{min(done):03d}.jpg')) if done else None
    # 절반도 못 뽑았으면 보여 줄 만하지 않음
    if not size or len(done) * 2 < count or not _join_sheet(part, base, count, done, size):
        _write_meta(base, {'count': 0, 'at': time.time()})
        shutil.rmtree(part, ignore_errors=True)
        return 'failed'
    _write_meta(base, {'count': count, 'step': round(step, 3), 'w': size[0], 'h': size[1], 'cols': COLS})
    shutil.rmtree(part, ignore_errors=True)
    return 'done'


def _join_sheet(part, base, count, done, size):
    """뽑은 그림들을 가로 COLS칸으로 이어 붙임. 못 뽑은 자리는 앞의 그림으로"""
    last = min(done)
    for i in range(count):
        if i in done:
            last = i
        else:
            shutil.copyfile(os.path.join(part, f'{last:03d}.jpg'), os.path.join(part, f'{i:03d}.jpg'))
    rows = (count + COLS - 1) // COLS
    tmp = f'{base}.{os.getpid()}.tmp'
    # 글자·줄 없이 그대로 붙임. 크기가 다른 그림이 섞여도(중간에 화면 크기가 바뀌는 영상) 칸 크기에 맞춤
    ok = _run([videos._ffmpeg(), '-hide_banner', '-loglevel', 'error', '-y', '-framerate', '1', '-start_number', '0',
               '-i', os.path.join(part, '%03d.jpg'), '-vf', f'scale={size[0]}:{size[1]},setsar=1,tile={COLS}x{rows}',
               '-frames:v', '1', '-q:v', '6', '-f', 'mjpeg', tmp], 60)
    if ok and os.path.isfile(tmp) and os.path.getsize(tmp) > 0:
        os.replace(tmp, base + '.jpg')
        return True
    _remove(tmp)
    return False


def missing(skip=()):
    """장면판이 아직 없는 영상의 상대 경로: 즐겨찾기 → 보던 영상 → 최근에 들어온 것. 방금 들어온 영상은 복사 중일 수 있어 미룸"""
    favs = videos.favorite_paths()
    with _db() as conn:
        seen = {r['path'] for r in conn.execute("SELECT path FROM video_progress").fetchall()}
    now, found = time.time(), []
    for rel, full in video_convert._walk_videos():
        if rel in skip:
            continue
        try:
            mtime = os.stat(full).st_mtime
        except OSError:
            continue
        base = _base(full)
        if now - mtime < video_convert.THUMB_SETTLE_SECONDS or not base:
            continue
        meta = _read_meta(base) if os.path.exists(base + '.json') else None
        if meta and (meta.get('count') or now - meta.get('at', 0) < RETRY_FAILED_SECONDS):
            continue
        found.append((0 if rel in favs else 1 if rel in seen else 2, -mtime, rel))
    return [rel for _group, _mtime, rel in sorted(found)]


def cleanup(now=None):
    """영상이 바뀌거나 없어진 장면판과 지운 책갈피의 그림을 지움 (만든 지 하루가 지난 것만). 지운 수"""
    now = now or time.time()
    removed = 0
    keep = {os.path.basename(b) for b in (_base(full) for _rel, full in video_convert._walk_videos()) if b}
    if keep and os.path.isdir(SCENE_DIR):     # 동영상 폴더가 비어 보이면(연결이 끊긴 때 등) 아무것도 지우지 않음
        for top, dirs, files in os.walk(SCENE_DIR):
            for name in [d for d in dirs if d.startswith('.part-') and d[len('.part-'):] not in keep]:
                shutil.rmtree(os.path.join(top, name), ignore_errors=True)
                removed += 1
            dirs[:] = [d for d in dirs if not d.startswith('.part-')]
            removed += _sweep(top, [f for f in files if f.split('.')[0] not in keep], now)
    if os.path.isdir(MARK_DIR):
        with _db() as conn:
            marks = {f"{r['id']}.jpg" for r in conn.execute("SELECT id FROM video_marks").fetchall()}
        removed += _sweep(MARK_DIR, [f for f in os.listdir(MARK_DIR) if f not in marks], now)
    return removed


def _sweep(folder, names, now):
    count = 0
    for name in names:
        path = os.path.join(folder, name)
        try:
            if now - os.path.getmtime(path) < KEEP_SECONDS:
                continue
            os.remove(path)
            count += 1
        except OSError:
            pass
    return count


# ==========================================
# 책갈피
# ==========================================
def marks(rel):
    """영상의 책갈피 [{'id', 'position', 'created_at'}] (앞에서부터)"""
    with _db() as conn:
        rows = conn.execute("SELECT id, position, created_at FROM video_marks WHERE path = ? ORDER BY position", (rel,)).fetchall()
    return [dict(r) for r in rows]


def add_mark(rel, position):
    """책갈피를 넣고 번호를 돌려줌. 바로 옆에 이미 있으면 그 번호, 너무 많으면 None. (번호, 새로 넣었는지)"""
    with _db() as conn, conn:
        near = conn.execute("SELECT id FROM video_marks WHERE path = ? AND ABS(position - ?) < ?", (rel, position, MARK_GAP)).fetchone()
        if near:
            return near['id'], False
        if conn.execute("SELECT COUNT(*) FROM video_marks WHERE path = ?", (rel,)).fetchone()[0] >= MAX_MARKS:
            return None, False
        return conn.execute("INSERT INTO video_marks(path, position, created_at) VALUES(?, ?, ?)", (rel, position, _now())).lastrowid, True


def remove_mark(mark_id):
    with _db() as conn, conn:
        conn.execute("DELETE FROM video_marks WHERE id = ?", (mark_id,))
    _remove(os.path.join(MARK_DIR, f'{mark_id}.jpg'))


def mark_shot(mark_id):
    """책갈피 자리의 장면 JPEG 바이트 또는 None. 처음 볼 때 뽑아 저장"""
    with _db() as conn:
        row = conn.execute("SELECT path, position FROM video_marks WHERE id = ?", (mark_id,)).fetchone()
    full = videos.video_file(row['path']) if row else None
    if not full:
        return None
    out = os.path.join(MARK_DIR, f'{mark_id}.jpg')
    if not os.path.isfile(out):
        if not videos._ffmpeg():
            return None
        os.makedirs(MARK_DIR, exist_ok=True)
        with videos._thumb_lock:
            if not os.path.isfile(out) and not grab(video_convert.converted_file(full) or full, row['position'], out, _FIT):
                return None
    try:
        with open(out, 'rb') as f:
            return f.read()
    except OSError:
        return None
