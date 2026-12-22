"""올린 노래 녹음을 저절로 정리: 곡 나누기 → 곡 사이 빼 두기 → 전에 부른 곡이면 제목 넣기 (계산은 karaoke_split).

1. split: 녹음을 받아 m4a로 바꾼 뒤 '정리 중'인 동안 (karaoke.process). 곡 경계와 빼낸 구간을 넣음. 원본 파일은 그대로라 언제든 되살릴 수 있음
   - 사람이 누른 자리는 지킴: 예전 앱(1.70까지)은 '다음 곡' 자리 모두, 새 앱(1.71부터)은 '여기서 나누기'를 누른 자리(by=hand)만.
     새 앱이 녹음하면서 저절로 나눈 자리는 여기서 전체를 보고 다시 나눔. '아직 안 끝났어요'를 누른 자리(joins)는 나누지 않음
   - 녹음하면서 쓴 제목은 가장 많이 겹치는 곡으로 옮김
2. titles: 빠른 음정(karaoke_pitch)이 끝나면. 제목 없는 곡을 그 사람이 전에 부른 곡들과 견줘 같은 곡이면 제목을 넣음
   휴대폰이 앞부분만 듣고 넣은 제목(named=auto)은 여기서 곡 전체로 다시 확인
3. 그래도 모르는 곡(처음 부른 곡)만, 원래 관리자의 녹음이면 Gemini에 제목을 물음 (karaoke_ai.ask_new). 바로 넣지 않고 화면에 짐작으로 보임:
   2026-12-22에 재 보니 40%만 맞는데 거의 다 '확신'이라고 답해서

- 이미 있던 녹음은 건드리지 않음 ({id}.split.json이 있는 것만). 못 나누면(ffmpeg·numpy 없음, 오류) 예전처럼 Gemini가 듣고 나눔
- output/karaoke/{id}.rec.json: 앱이 보낸 것 {songs: [{at, title, by, named}], joins: [초]}
- output/karaoke/{id}.split.json: {ver, duration, found: 저절로 나눈 곳 수, wait: 제목을 아직 안 맞혔음, named: 저절로 넣은 제목 수}
"""
import base64
import json
import os
import threading
import time

import karaoke
import karaoke_split
from config import log_msg, short_err
from storage import _db

VER = 1
LABELS = {'lead': '노래 시작 전', 'gap': '곡 사이', 'tail': '노래 끝난 뒤'}
REFS_MAX = 400              # 휴대폰에 보내는 견줄 곡 수
REFS_SAME = 3               #   같은 제목은 최근 것 이만큼만
_refs_lock = threading.Lock()
_refs_cache = {}            # (파일, 고친 때, 시작, 끝, 빼낸 구간) → slim 줄


def rec_path(session_id):
    return os.path.join(karaoke.DIR, f'{int(session_id)}.rec.json')


def split_path(session_id):
    return os.path.join(karaoke.DIR, f'{int(session_id)}.split.json')


def _read(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _write(path, data):
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, separators=(',', ':'))
    os.replace(tmp, path)


def remove(session_id):
    for p in (rec_path(session_id), split_path(session_id)):
        try:
            os.remove(p)
        except OSError:
            pass


def keep(session_id, params):
    """앱이 다 올리며 보낸 것(finish) 중 새 앱(auto)의 누른 자리·제목을 적어 둠"""
    if not params.get('auto'):
        return
    songs = []
    for s in (params.get('songs') if isinstance(params.get('songs'), list) else [])[:karaoke.SONGS_MAX]:
        if isinstance(s, dict):
            songs.append({'at': karaoke._seconds(s.get('at', 0)), 'title': karaoke._title(s.get('title'), karaoke.SONG_TITLE_MAX),
                          'by': 'hand' if s.get('by') == 'hand' else 'auto', 'named': 'auto' if s.get('named') == 'auto' else 'hand'})
    joins = [karaoke._seconds(j) for j in (params.get('joins') if isinstance(params.get('joins'), list) else [])[:karaoke.SONGS_MAX]]
    _write(rec_path(session_id), {'songs': sorted(songs, key=lambda s: s['at']), 'joins': joins})


# ==========================================
# 1. 곡 나누기
# ==========================================
def _move_titles(old, starts, duration):
    """전의 곡들 [{at, title, named}] → 새 곡(starts)마다 (제목, 휴대폰이 넣은 제목인지). 가장 많이 겹치는 곡으로, 손으로 쓴 제목 먼저"""
    out = [('', False)] * len(starts)
    ends = starts[1:] + [duration]
    for hand in (True, False):
        for k, s in enumerate(old):
            if not s['title'] or (s.get('named') != 'auto') != hand:
                continue
            a, b = s['at'], old[k + 1]['at'] if k + 1 < len(old) else duration
            i = max(range(len(starts)), key=lambda i: min(b, ends[i]) - max(a, starts[i]))
            if not out[i][0]:
                out[i] = (s['title'], not hand)
    return out


def split(session_id, src, duration):
    """준비 중인 녹음을 나눔. 나눴거나 나눌 것이 없으면 True, 못 하면 False (예전 방식으로)"""
    if (_read(split_path(session_id)) or {}).get('duration') == duration:
        return True    # 나눈 뒤 준비가 끝나기 전에 서버가 다시 켜짐
    ffmpeg = karaoke._ffmpeg()
    try:
        import numpy  # noqa: F401
    except ImportError:
        return False
    if not ffmpeg or not src or not os.path.isfile(src) or duration <= 0:
        return False
    try:
        t0 = time.time()
        songs_sql = "SELECT id, start, title FROM karaoke_songs WHERE session_id = ? ORDER BY start"
        with _db() as conn:
            before = [tuple(r) for r in conn.execute(songs_sql, (session_id,))]
        rec = _read(rec_path(session_id))
        old = rec['songs'] if rec else [{'at': start, 'title': title, 'by': 'hand'} for _, start, title in before]
        if not old:
            old = [{'at': 0.0, 'title': '', 'by': 'auto'}]
        old[0]['at'] = 0.0
        marks = [s['at'] for s in old[1:] if s['by'] == 'hand']
        if duration < karaoke_split.MIN_SECONDS:
            p = {'starts': sorted({0.0, *marks}), 'cuts': [], 'found': 0}
        else:
            level = karaoke_split.levels(ffmpeg, src)
            if len(level) * karaoke_split.STEP < duration * 0.5:
                raise ValueError(f'소리를 {len(level) * karaoke_split.STEP:.0f}초만 읽음')
            p = karaoke_split.plan(level, duration, marks, rec['joins'] if rec else ())
        starts = [s for s in p['starts'] if s == 0 or s < duration - karaoke.MIN_SONG_SECONDS]
        titles = _move_titles(old, starts, duration)
        with _db() as conn, conn:
            if [tuple(r) for r in conn.execute(songs_sql, (session_id,))] != before or karaoke._cuts(conn, session_id):
                raise ValueError('그 사이 사람이 고침')
            conn.execute("DELETE FROM karaoke_songs WHERE session_id = ?", (session_id,))
            conn.executemany("INSERT INTO karaoke_songs(session_id, start, title) VALUES(?, ?, ?)",
                             [(session_id, at, t) for at, (t, _) in zip(starts, titles)])
            for a, b, kind in p['cuts']:
                karaoke._add_cut(conn, session_id, a, min(b, duration), LABELS[kind])
        _write(split_path(session_id), {'ver': VER, 'duration': duration, 'found': p['found'], 'wait': True,
                                        'guess': [at for at, (t, auto) in zip(starts, titles) if t and auto]})
        log_msg(f"[노래] 저절로 나누기 {session_id}: {len(starts)}곡 (누른 자리 {len(marks)} · 찾은 자리 {p['found']}), 뺀 곳 {len(p['cuts'])}, "
                f"{time.time() - t0:.0f}초")
        return True
    except Exception as e:
        log_msg(f"[노래] 저절로 나누기 {session_id} 실패: {short_err(e)}", "WARN")
        return False


# ==========================================
# 2. 제목 맞히기
# ==========================================
def _pitch(paths):
    """있는 것 중 가장 정확한 음정: 메인PC → NAS 다시 계산 → 빠른 계산. (경로, 자료)"""
    import karaoke_pitch
    for path in paths:
        data = karaoke_pitch.read(path)
        if data and data.get('v'):
            return path, data
    return None, None


def _slim(path, data, start, end, cuts):
    """음정 줄의 [start, end) (빼낸 구간은 목소리 없음으로) → slim 줄. 맨 앞이 빼낸 구간이면 그 뒤부터"""
    step = data.get('step') or 0.05
    seg = karaoke.segments(start, end, cuts)
    if not seg:
        return b''
    key = (path, os.path.getmtime(path), start, end, tuple(seg))
    with _refs_lock:
        if key in _refs_cache:
            return _refs_cache[key]
    v, out, base = data['v'], [], seg[0][0]
    for a, b in seg:
        out += [0] * (int((a - base) / step) - len(out))
        out += v[int(a / step):int(b / step)]
    b = karaoke_split.slim(out, step)
    with _refs_lock:
        if len(_refs_cache) > 3000:
            _refs_cache.clear()
        _refs_cache[key] = b
    return b


def refs(conn, user_id, skip=None):
    """그 사람이 부른 제목 있는 곡들 (최근부터) [(제목, slim)]. 원래 관리자는 폴더 녹음도"""
    owner = user_id in karaoke._owner_ids(conn)
    cond, args = karaoke._mine({'id': user_id, 'owner': owner})
    out = []
    for s in conn.execute(f"SELECT s.id, s.kind, s.duration FROM karaoke_sessions s WHERE s.status = 'ready' AND {cond} "
                          "ORDER BY s.started_at DESC, s.id DESC", args).fetchall():
        if s['id'] == skip:
            continue
        folder = s['kind'] == 'folder'
        cuts = [] if folder else karaoke._cuts(conn, s['id'])
        whole = (None, None) if folder else None
        for g in reversed(karaoke._songs(conn, s['id'], s['duration'], cuts)):
            if not g['title']:
                continue
            if folder:
                path, data = _pitch([f(g['id']) for f in (karaoke.song_pitch_hq_path, karaoke.song_pitch_sep_path, karaoke.song_pitch_path)])
                a, b = 0.0, g['end'] - g['start']
            else:
                if whole is None:
                    whole = _pitch([f(s['id']) for f in (karaoke.pitch_hq_path, karaoke.pitch_sep_path, karaoke.pitch_path)])
                path, data = whole
                a, b = g['start'], g['end']
            if not data:
                continue
            r = _slim(path, data, a, b, cuts)
            if karaoke_split.voiced(r) >= karaoke_split.VOICED:
                out.append((g['title'], r))
    return out


def phone_refs(user):
    """휴대폰이 녹음하면서 제목을 맞힐 때 견줄 곡들 {step, lo, per, songs: [{t: 제목, v: base64(slim)}]}"""
    with _db() as conn:
        found = refs(conn, user['id'])
    seen, out = {}, []
    for title, r in found:
        k = karaoke._norm(title)
        seen[k] = seen.get(k, 0) + 1
        if seen[k] <= REFS_SAME:
            out.append({'t': title, 'v': base64.b64encode(r).decode()})
        if len(out) >= REFS_MAX:
            break
    return {'step': karaoke_split.SLIM, 'lo': karaoke_split.BYTE_LO, 'per': karaoke_split.BYTE_PER, 'songs': out}


def titles(session_id):
    """나눈 녹음의 제목 없는 곡에 전에 부른 곡 제목을 넣고, 모르는 곡은 Gemini에 물음. 이미 했으면 아무것도 안 함"""
    info = _read(split_path(session_id))
    if not info or not info.get('wait'):
        return
    t0 = time.time()
    with _db() as conn:
        r = conn.execute("SELECT * FROM karaoke_sessions WHERE id = ? AND kind = 'app' AND status = 'ready'", (session_id,)).fetchone()
        if not r:
            return
        cuts = karaoke._cuts(conn, session_id)
        items = karaoke._songs(conn, session_id, r['duration'], cuts)
        known = refs(conn, r['user_id'], skip=session_id)
        mine = r['user_id'] in karaoke._owner_ids(conn)
    guess = info.get('guess') or []
    path, data = _pitch([f(session_id) for f in (karaoke.pitch_hq_path, karaoke.pitch_sep_path, karaoke.pitch_path)])
    named = 0
    if data and known:
        for g in items:
            phone = any(abs(g['start'] - at) < 0.05 for at in guess)   # 휴대폰이 앞부분만 듣고 넣은 제목
            if g['title'] and not phone:
                continue
            title, p = karaoke_split.best(_slim(path, data, g['start'], g['end'], cuts), known, pause=lambda: time.sleep(0.005))
            if p < karaoke_split.SAME or title == g['title']:
                continue
            with _db() as conn, conn:   # 견주는 사이 사람이 쓴 제목은 그대로
                named += conn.execute("UPDATE karaoke_songs SET title = ? WHERE id = ? AND title = ?", (title, g['id'], g['title'])).rowcount
    info.update(wait=False, named=named)
    info.pop('guess', None)
    _write(split_path(session_id), info)
    if named:
        karaoke._queue_work(session_id, 'export')
    with _db() as conn:
        items = karaoke._songs(conn, session_id, r['duration'], cuts)
    left = [k for k, g in enumerate(items) if not g['title']]
    log_msg(f"[노래] 제목 맞히기 {session_id}: 전에 부른 곡 {named}곡, 모르는 곡 {len(left)}곡 (견줄 곡 {len(known)}), {time.time() - t0:.0f}초")
    if left and mine:
        import karaoke_ai
        karaoke_ai.ask_new(session_id, items, cuts, left)


def waiting():
    """나누기만 하고 제목을 아직 안 맞힌 녹음 (그 사이 서버가 다시 켜짐)"""
    out = []
    for name in os.listdir(karaoke.DIR) if os.path.isdir(karaoke.DIR) else []:
        if name.endswith('.split.json') and name.split('.')[0].isdigit() and (_read(os.path.join(karaoke.DIR, name)) or {}).get('wait'):
            out.append(int(name.split('.')[0]))
    return out


def view(session_id):
    """화면에: 저절로 나눈 녹음이면 {found, wait}, 아니면 None"""
    info = _read(split_path(session_id))
    return {'found': info.get('found', 0), 'wait': bool(info.get('wait'))} if info else None
