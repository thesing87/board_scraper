"""같은 노래를 부른 예전 녹음과 음정 겹쳐 보기 (듣기 화면): 예전 녹음의 음정을 이번 녹음의 시간·키에 맞춰서 줌.

- 같은 노래 = 제목이 같은 곡. 띄어쓰기·기호·괄호 안과 끝에 붙은 숫자는 안 봄 (폴더 녹음은 '밤양갱4'처럼 부른 횟수를 붙여 둔 것이 많음).
  잘못 묶여도 아래 '맞추기'에서 걸러짐. 그 사람이 볼 수 있는 녹음 중 이 곡보다 먼저 부른 것만, 최근부터
- 맞추기: 0.25초 줄로 앞뒤 40초까지 밀어 보고(karaoke_split.match) 그 둘레를 0.05초씩 다시 맞춤.
  0.6반음 안에 드는 비율이 SAME(0.35)을 못 넘으면 뺌 (다른 반주·다른 편곡, 제목이 틀린 곡, 너무 짧은 녹음)
- 2026-12-24에 NAS의 197곡으로 재 보니: 전에 부른 적 있는 98곡 중 86곡에서 하나 넘게 맞고, 네 번 넘게 맞은 것은 22곡.
  키 차이는 거의 늘 0이고, 한 번 맞추면 곡 끝까지 0.05초쯤밖에 안 밀림. NAS에서 곡마다 0.1~0.4초 (서버를 켜고 맨 처음만 1초쯤)
- 평소 음(예전 여러 번에서 가장 많이 낸 음)과 다르게 부른 곳은 화면이 셈 (karaoke.js '예전 녹음과 겹쳐 보기')
- 시간은 모두 '곡 안 시간'(빼낸 구간을 뺀): 화면의 effOf와 같음
"""
import base64
import os
import re
import threading
import time

import karaoke
import karaoke_split
from config import log_msg
from storage import _db

TAKES = 10          # 겹치는 예전 녹음 수 (최근부터)
TRIES = 14          #   맞춰 보는 수
FINE = 10           # 0.25초로 맞춘 자리의 앞뒤 0.5초를 0.05초씩 다시 (칸)
_lock = threading.Lock()
_work = threading.Lock()    # 맞추기는 한 번에 하나만 (NAS가 느려지지 않게)
_lines = {}                 # (파일, 고친 때, 조각들) → (0.05초 음정 줄, slim 줄)
_pairs = {}                 # (이번 곡, 예전 곡) → (비율, 밀기, 키, 화면에 보낼 줄) 또는 None(안 맞음)


def _keep(cache, key, value, limit):
    with _lock:
        if len(cache) >= limit:
            for k in list(cache)[:limit // 4]:   # 오래된 것부터
                del cache[k]
        cache[key] = value
    return value


def _line(song):
    """곡 하나의 음정 줄 (빼낸 구간을 빼고 이은 것, 반음, 0 = 음 없음)과 slim 줄. (열쇠, 줄, slim) 또는 None"""
    import numpy as np
    import karaoke_pitch
    folder, num = song['folder'], song['id'] if song['folder'] else song['sid']
    names = (karaoke.song_pitch_hq_path, karaoke.song_pitch_sep_path, karaoke.song_pitch_path) if folder else \
        (karaoke.pitch_hq_path, karaoke.pitch_sep_path, karaoke.pitch_path)
    for path in (f(num) for f in names):
        try:
            key = (path, os.path.getmtime(path), tuple(song['segs']))
        except OSError:
            continue
        with _lock:
            got = _lines.get(key)
        if got is None:
            data = karaoke_pitch.read(path)
            if not data or not data.get('v') or abs((data.get('step') or karaoke_pitch.STEP) - karaoke_pitch.STEP) > 1e-6:
                continue   # 아직 하는 중이거나 그만둔 것
            v, out = data['v'], []
            for a, b in song['segs']:
                a, b = max(0, round(a / karaoke_pitch.STEP)), round(b / karaoke_pitch.STEP)
                pad = min(a, karaoke_pitch.TIDY_PAD)
                part = karaoke_pitch.tidy(v[a - pad:b + karaoke_pitch.TIDY_PAD])[pad:pad + b - a]   # 화면에 보이는 음정(karaoke.pitch)과 같게
                out += part + [0] * (b - a - len(part))
            got = _keep(_lines, key, (np.asarray(out, np.float32) / 10, karaoke_split.slim(out, karaoke_pitch.STEP)), 120)
        return (key, *got)
    return None


def _fine(np, q, r, lag, key):
    """0.05초 칸으로 다시 맞춤 → (비율, 밀기 칸): q의 k칸 = r의 (k - 밀기)칸"""
    best = (0.0, lag)
    for m in range(lag - FINE, lag + FINE + 1):
        a, b = max(0, m), min(len(q), len(r) + m)
        if b - a < 1:
            continue
        x, y = q[a:b], r[a - m:b - m]
        ok = (x > 0) & (y > 0)
        n = int(ok.sum())
        if n >= karaoke_split.OVERLAP * 5:
            p = float((np.abs(x - y - key)[ok] <= karaoke_split.NEAR + 1e-4).sum()) / n
            if p > best[0] + 1e-9:
                best = (p, m)
    return best


def _pack(np, x):
    """음정 줄 → 바이트 하나씩 (0.2반음 칸, 0 = 음 없음)을 base64로. slim과 같은 칸"""
    b = np.clip(np.rint((x - karaoke_split.BYTE_LO) * karaoke_split.BYTE_PER) + 1, 1, 255)
    return base64.b64encode(np.where(x > 0, b, 0).astype(np.uint8).tobytes()).decode()


def _pair(q, r):
    """이번 곡(q)에 예전 곡(r)을 맞춤 → (비율, 밀기 칸, 키, 화면에 보낼 줄) 또는 None"""
    import numpy as np
    key = (q[0], r[0])
    with _lock:
        if key in _pairs:
            return _pairs[key]
    p, lag, shift = karaoke_split.match(q[2], r[2])
    if p < karaoke_split.SAME:
        return _keep(_pairs, key, None, 800)
    per = round(karaoke_split.SLIM / 0.05)
    _, lag = _fine(np, q[1], r[1], lag * per, shift)
    out = np.zeros(len(q[1]), np.float32)
    a, b = max(0, lag), min(len(out), len(r[1]) + lag)
    x = r[1][a - lag:b - lag]
    out[a:b] = np.where(x > 0, x + shift, 0)
    return _keep(_pairs, key, (p, lag, shift, _pack(np, out)), 800)


def _name(title):
    """같은 노래인지 볼 제목: '소나기 (Live)4' → '소나기'. 숫자뿐인 제목은 그대로"""
    t = re.sub(r'[\W_]+', '', re.sub(r'\(.*?\)|\[.*?\]', '', title.lower()))
    return re.sub(r'\d+$', '', t) or t or karaoke._norm(title)


def _songs(conn, user, title):
    """그 사람이 부른 같은 제목의 곡들 (부른 순서). segs: 그 소리 파일 안의 시각으로 들려줄 조각들"""
    cond, args = karaoke._mine(user)
    want, out = _name(title), []
    rows = conn.execute("SELECT g.id, g.title, g.session_id AS sid, s.kind, s.duration, s.started_at FROM karaoke_songs g "
                        f"JOIN karaoke_sessions s ON s.id = g.session_id WHERE s.status = 'ready' AND g.title != '' AND {cond} "
                        "ORDER BY s.started_at, s.id, g.start", args).fetchall()
    for r in rows:
        if _name(r['title']) != want:
            continue
        cuts = karaoke._cuts(conn, r['sid'])
        g = next(x for x in karaoke._songs(conn, r['sid'], r['duration'], cuts) if x['id'] == r['id'])
        folder = r['kind'] == 'folder'
        segs = karaoke.segments(g['start'], g['end'], cuts)
        if folder:   # 곡마다 파일이 따로: 그 파일 안 시각으로
            segs = [(a - g['start'], b - g['start']) for a, b in segs]
        if segs:
            out.append({'id': r['id'], 'sid': r['sid'], 'at': r['started_at'], 'folder': folder, 'segs': [(round(a, 2), round(b, 2)) for a, b in segs],
                        'src': g.get('src') or f"/api/ledger/karaoke/audio/{r['sid']}"})
    return out


def past(song_id, user=None):
    """{'step', 'lo', 'per', 'takes': [{id, at: 부른 때, src·segs: 소리와 그 안의 조각들, lag: 초(이번 곡 시간 = 예전 곡 시간 + lag), key: 반음, fit: 비율,
    v: 이번 곡 시간으로 옮긴 음정 (0.05초마다 바이트 하나, base64)}]}  최근 것부터. 없으면 takes가 빔"""
    from karaoke_pitch import STEP
    out = {'step': STEP, 'lo': karaoke_split.BYTE_LO, 'per': karaoke_split.BYTE_PER, 'takes': []}
    with _db() as conn:
        g = conn.execute("SELECT title FROM karaoke_songs WHERE id = ?", (int(song_id),)).fetchone()
        if not g:
            raise karaoke.KaraokeError('없는 곡이에요.')
        songs = _songs(conn, user, g['title']) if g['title'] else []
    at = next((k for k, s in enumerate(songs) if s['id'] == int(song_id)), 0)
    if not at:
        return out
    try:
        import numpy  # noqa: F401
    except ImportError:
        return out
    t0, tried = time.time(), 0
    with _work:
        q = _line(songs[at])
        for s in reversed(songs[max(0, at - TRIES):at]) if q else ():
            r = _line(s)
            got = _pair(q, r) if r else None
            tried += 1
            if got:
                p, lag, key, v = got
                out['takes'].append({'id': s['id'], 'at': s['at'], 'src': s['src'], 'segs': s['segs'], 'lag': round(lag * STEP, 2), 'key': key, 'fit': round(p, 2), 'v': v})
                if len(out['takes']) >= TAKES:
                    break
    if time.time() - t0 > 3:
        log_msg(f"[노래] 예전 녹음과 맞추기 {song_id}: {tried}번 견줘 {len(out['takes'])}번 맞음, {time.time() - t0:.1f}초")
    return out
