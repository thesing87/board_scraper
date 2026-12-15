"""노래 녹음 AI 정리 (편집 화면의 'AI로 노래 부분 찾기'): Gemini가 녹음을 듣고 노래 부른 구간을 찾아 줌 → 빼낼 구간·곡 경계·곡 제목 제안.

- 앱 녹음(kind='app')만. 원본을 ffmpeg로 20분씩 (앞뒤 30초 겹쳐) 모노 16kHz AAC 32kbps로 바꿔 Gemini에 바로 넣어 보냄
  (20분이 약 5MB·4만 토큰). 무료 한도(1분에 넣는 토큰)에 걸리지 않게 조각 사이 CHUNK_WAIT_SECONDS 쉼
- 녹음(목소리)이 구글 학습에 쓰일 수 있는 무료 키로 보내도 된다고 정함 (2026-12-15)
- 답: 조각마다 곡 [{start, end, title}] (조각 시작부터 MM:SS). 한 곡 = 첫 소절부터 마지막 소절까지 (간주 포함, 전주·후주·멘트 빼고)
  → 녹음 시간으로 옮기고 겹친 것은 하나로 → 앞뒤 MARGIN_SECONDS 넉넉히 (Gemini 시간이 1~2초 틀릴 수 있어서)
- 결과는 output/karaoke/{id}.ai.json (조각별 답도 저장: 한도에 걸려 멈추면 다시 눌렀을 때 남은 조각부터)
- 제안은 볼 때마다 지금 곡·빼낸 구간과 견줘 만듦 (view): 곡 밖 구간 → 빼기, 곡이 바뀌는 자리에 경계가 없으면 → 나누기,
  제목 없는 곡에 Gemini가 알아들은 제목 → 제목. 적용은 apply (전부 또는 하나), 되돌리기는 화면의 restore
- 한 번에 한 녹음만 (따로 스레드)
"""
import json
import os
import re
import subprocess
import threading
import time

import gemini
import karaoke
from config import log_msg, short_err
from storage import _db

CHUNK_SECONDS = 20 * 60
OVERLAP_SECONDS = 30
CHUNK_WAIT_SECONDS = 70        # 조각 사이 쉼 (무료 등급 1분 토큰 한도)
ANSWER_TIMEOUT = (10, 240)     # 20분 소리를 듣고 답하는 데 걸리는 시간
MARGIN_SECONDS = 1.5           # 곡 앞뒤로 남기는 여유
MIN_CUT_SECONDS = 3.0          # 이보다 짧은 빈 구간은 빼자고 하지 않음
MIN_SONG_SECONDS = 20.0        # 이보다 짧은 '곡'은 무시 (흥얼거림 등)
BOUNDARY_NEAR_SECONDS = 8.0    # 이만큼 안에 이미 경계가 있으면 나누기 제안 안 함
STALE_SECONDS = 2 * 3600       # 이만큼 넘게 '듣는 중'이면 멈춘 것으로
LABEL = 'AI: 노래 아님'

PROMPT = """이 소리는 노래방에서 휴대폰으로 녹음한 것의 한 조각이야 (길이 {length}).
사람이 노래를 부른 구간을 모두 찾아 줘.
- 한 곡은 첫 소절을 부르기 시작한 때부터 마지막 소절을 마친 때까지 하나로 (곡 중간의 간주는 곡에 넣어)
- 반주만 나오는 전주·후주, 말소리·잡담, 박수·환호, 노래방 기계 안내 소리, 조용한 부분은 곡에 넣지 마
- 조각의 처음이나 끝에 걸쳐 잘린 곡도 넣어
- 시간은 이 조각의 처음부터 MM:SS (1시간 넘으면 H:MM:SS)
- 무슨 곡인지 알아들으면 title에 곡 제목만 (가수 이름 없이), 모르면 빈 글자
- 노래가 하나도 없으면 빈 목록"""

SCHEMA = {
    'type': 'OBJECT',
    'properties': {'songs': {'type': 'ARRAY', 'items': {
        'type': 'OBJECT',
        'properties': {'start': {'type': 'STRING'}, 'end': {'type': 'STRING'}, 'title': {'type': 'STRING'}},
        'required': ['start', 'end'],
    }}},
    'required': ['songs'],
}

_lock = threading.Lock()
_running = set()


def ai_path(session_id):
    return os.path.join(karaoke.DIR, f'{int(session_id)}.ai.json')


def _read(session_id):
    try:
        with open(ai_path(session_id), encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _write(session_id, data):
    tmp = ai_path(session_id) + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, separators=(',', ':'))
    os.replace(tmp, ai_path(session_id))


def remove(session_id):
    try:
        os.remove(ai_path(session_id))
    except OSError:
        pass


def chunks(duration):
    """[(시작, 길이)]: CHUNK_SECONDS씩, 앞 조각과 OVERLAP_SECONDS 겹침. 마지막 조각이 너무 짧으면 앞 조각에 붙임"""
    out, pos = [], 0.0
    while pos < duration:
        length = min(CHUNK_SECONDS, duration - pos)
        if duration - (pos + length) < 60:
            length = duration - pos
        out.append((round(pos, 2), round(length, 2)))
        pos += length - OVERLAP_SECONDS
        if pos + OVERLAP_SECONDS >= duration:
            break
    return out


def parse_clock(text):
    """'MM:SS' · 'H:MM:SS' · 'SS.s' → 초. 못 읽으면 None"""
    if isinstance(text, (int, float)):
        return float(text)
    m = re.fullmatch(r'\s*(?:(\d+):)?(\d+):(\d+(?:\.\d+)?)\s*|\s*(\d+(?:\.\d+)?)\s*', str(text or ''))
    if not m:
        return None
    if m.group(4) is not None:
        return float(m.group(4))
    return int(m.group(1) or 0) * 3600 + int(m.group(2)) * 60 + float(m.group(3))


def _clock(sec):
    sec = int(sec)
    return f'{sec // 3600}:{sec % 3600 // 60:02d}:{sec % 60:02d}' if sec >= 3600 else f'{sec // 60}:{sec % 60:02d}'


def chunk_audio(src, start, length):
    """원본의 [start, start+length]를 모노 16kHz AAC(ADTS) 32kbps 바이트로. 실패하면 KaraokeError"""
    ffmpeg = karaoke._ffmpeg()
    if not ffmpeg:
        raise karaoke.KaraokeError('서버에 ffmpeg가 없어요.')
    done = subprocess.run([ffmpeg, '-hide_banner', '-nostdin', '-v', 'error', '-ss', f'{start:.2f}', '-t', f'{length:.2f}', '-i', src,
                           '-vn', '-ac', '1', '-ar', '16000', '-c:a', 'aac', '-b:a', '32k', '-f', 'adts', '-'],
                          capture_output=True, timeout=600)
    if done.returncode != 0 or not done.stdout:
        raise karaoke.KaraokeError('녹음을 AI용으로 바꾸지 못했어요.')
    return done.stdout


def ask(audio, length):
    """조각 하나 → [{start, end, title}] (조각 기준 초). (곡들, 모델)"""
    data, model = gemini.generate_json(PROMPT.format(length=_clock(length)), SCHEMA, temperature=0.1,
                                       media=[('audio/aac', audio)], timeout=ANSWER_TIMEOUT)
    out = []
    for s in (data.get('songs') if isinstance(data, dict) else None) or []:
        if not isinstance(s, dict):
            continue
        a, b = parse_clock(s.get('start')), parse_clock(s.get('end'))
        if a is None or b is None:
            continue
        a, b = max(0.0, a), min(length, b)
        if b - a < 1:
            continue
        title = re.sub(r'\s+', ' ', str(s.get('title') or '')).strip()[:karaoke.SONG_TITLE_MAX]
        out.append({'start': round(a, 1), 'end': round(b, 1), 'title': title})
    return out, model


def merge(parts, duration):
    """조각별 답 [(조각 시작, 곡들)] → 녹음 시간의 곡들 (겹치는 것은 하나로, 제목은 있는 것), 짧은 것 빼고 앞뒤 여유"""
    songs = sorted(({'start': off + s['start'], 'end': off + s['end'], 'title': s.get('title', '')} for off, got in parts for s in got),
                   key=lambda s: s['start'])
    out = []
    for s in songs:
        if out and s['start'] < out[-1]['end']:
            last = out[-1]
            last['end'] = max(last['end'], s['end'])
            last['title'] = last['title'] or s['title']
            continue
        out.append(dict(s))
    res = []
    for s in out:
        if s['end'] - s['start'] < MIN_SONG_SECONDS:
            continue
        res.append({'start': round(max(0.0, s['start'] - MARGIN_SECONDS), 1), 'end': round(min(duration, s['end'] + MARGIN_SECONDS), 1),
                    'title': s['title']})
    # 여유를 둔 탓에 겹치면 가운데서 나눔
    for a, b in zip(res, res[1:]):
        if a['end'] > b['start']:
            mid = round((a['end'] + b['start']) / 2, 1)
            a['end'], b['start'] = mid, mid
    return res


# ==========================================
# 듣기 (따로 스레드)
# ==========================================
def start(session_id, again=False):
    """AI 정리 시작 (이미 하는 중이면 그대로). again이면 저장된 조각 답을 버리고 처음부터"""
    if not gemini.configured():
        raise karaoke.KaraokeError('서버에 Gemini API 키가 없어요.')
    if not karaoke._ffmpeg():
        raise karaoke.KaraokeError('서버에 ffmpeg가 없어 AI에 보낼 수 없어요.')
    with _db() as conn:
        r = karaoke._session(conn, session_id)
    if r['kind'] != 'app':
        raise karaoke.KaraokeError(karaoke.FOLDER_ONLY)
    if r['status'] != 'ready' or not karaoke.audio_file(r['id']):
        raise karaoke.KaraokeError('녹음이 아직 준비되지 않았어요.')
    sid = r['id']
    with _lock:
        if sid in _running:
            return
        if _running:
            raise karaoke.KaraokeError('다른 녹음을 AI가 듣는 중이에요. 끝나면 다시 눌러 주세요.')
        _running.add(sid)
    old = _read(sid) or {}
    keep = old.get('chunks') if not again and old.get('duration') == r['duration'] else None
    _write(sid, {'status': 'running', 'duration': r['duration'], 'chunks': keep or {}, 'started': time.time(),
                 'done': len(keep or {}), 'total': len(chunks(r['duration']))})
    threading.Thread(target=_run, args=(sid,), name=f'karaoke-ai-{sid}', daemon=True).start()


def _run(sid):
    try:
        run(sid)
    finally:
        with _lock:
            _running.discard(sid)


def run(sid):
    """조각마다 묻고 저장 → 다 되면 곡 목록. 실패하면 status=error (받은 조각은 남김)"""
    data = _read(sid) or {}
    try:
        with _db() as conn:
            r = karaoke._session(conn, sid)
        src = karaoke.audio_file(sid)
        if not src:
            raise karaoke.KaraokeError('녹음 파일이 없어요.')
        plan = chunks(r['duration'])
        got = data.get('chunks') or {}
        asked = 0
        for i, (off, length) in enumerate(plan):
            if str(i) in got:
                continue
            if asked:
                time.sleep(CHUNK_WAIT_SECONDS)
            songs, model = ask(chunk_audio(src[0], off, length), length)
            asked += 1
            got[str(i)] = {'at': off, 'songs': songs}
            data.update(chunks=got, done=len(got), total=len(plan), model=model)
            _write(sid, data)
        data.update(status='done', songs=merge([(c['at'], c['songs']) for c in got.values()], r['duration']), finished=time.time())
        data.pop('error', None)
        _write(sid, data)
        log_msg(f"[노래] AI 정리 {sid}: {len(data['songs'])}곡 ({len(plan)}조각, {data.get('model', '')})")
    except Exception as e:
        msg = str(e) if isinstance(e, (karaoke.KaraokeError, gemini.GeminiError)) else short_err(e)
        data.update(status='error', error=('무료 한도에 걸렸어요. 몇 분 뒤 다시 누르면 남은 부분부터 들어요.' if '429' in msg else f'AI가 듣지 못했어요 ({msg[:80]})'))
        _write(sid, data)
        log_msg(f"[노래] AI 정리 {sid} 실패: {msg}", "WARN")


# ==========================================
# 제안 (볼 때마다 지금 상태와 견줘)
# ==========================================
def proposals(songs, items, cuts, duration):
    """AI 곡들 → {cuts: [{start, end}], splits: [{at, title}], titles: [{song, n, title}]}"""
    keep = [(s['start'], s['end']) for s in songs]
    out_cuts = []
    pos = 0.0
    for a, b in keep + [(duration, duration)]:
        if a - pos >= MIN_CUT_SECONDS:
            # 이미 빼낸 곳을 뺀 나머지 중 충분히 긴 것만
            for x, y in karaoke.segments(pos, a, cuts):
                if y - x >= MIN_CUT_SECONDS:
                    out_cuts.append({'start': round(x, 1), 'end': round(y, 1)})
        pos = max(pos, b)
    starts = [g['start'] for g in items]
    splits = []
    for k, s in enumerate(songs):
        if k == 0:
            continue
        gap_from = songs[k - 1]['end']
        if any(gap_from - BOUNDARY_NEAR_SECONDS <= t <= s['start'] + BOUNDARY_NEAR_SECONDS for t in starts):
            continue
        if s['start'] >= duration - karaoke.MIN_SONG_SECONDS:
            continue
        splits.append({'at': s['start'], 'title': s['title']})
    titles = []
    named = set()
    for s in songs:
        if not s['title'] or any(abs(x['at'] - s['start']) < 0.05 for x in splits):
            continue   # 나누기 제안에 제목이 같이 감
        mid = (s['start'] + s['end']) / 2
        g = next((g for g in items if g['start'] <= mid < g['end']), None)
        if g and not g['title'] and g['id'] not in named:
            named.add(g['id'])
            titles.append({'song': g['id'], 'n': g['n'], 'title': s['title']})
    return {'cuts': out_cuts, 'splits': splits, 'titles': titles}


def view(session_id, items, cuts, duration):
    """화면에 보낼 것. Gemini 키가 없으면 None"""
    if not gemini.configured():
        return None
    data = _read(session_id)
    if not data:
        return {'status': 'none'}
    status = data.get('status')
    if status == 'running' and session_id not in _running:
        status = 'error'
        data['error'] = '듣다가 멈췄어요 (서버가 다시 켜짐). 다시 누르면 남은 부분부터 들어요.'
    out = {'status': status, 'done': data.get('done', 0), 'total': data.get('total', 0)}
    if status == 'error':
        out['error'] = data.get('error', '')
    if status == 'done':
        if data.get('duration') != duration:
            return {'status': 'none'}
        songs = data.get('songs') or []
        out['songs'] = len(songs)
        out.update(proposals(songs, items, cuts, duration))
    return out


def apply(session_id, kind=None, index=None):
    """제안 적용: kind 없으면 모두, 있으면 그 종류의 index번째 하나"""
    with _db() as conn:
        r = karaoke._session(conn, session_id)
        if r['kind'] != 'app':
            raise karaoke.KaraokeError(karaoke.FOLDER_ONLY)
        cuts = karaoke._cuts(conn, r['id'])
        items = karaoke._songs(conn, r['id'], r['duration'], cuts)
    v = view(r['id'], items, cuts, r['duration'])
    if not v or v.get('status') != 'done':
        raise karaoke.KaraokeError('적용할 AI 제안이 없어요.')
    pick = {k: v[k] for k in ('cuts', 'splits', 'titles')}
    if kind is not None:
        if kind not in pick or not isinstance(index, int) or not 0 <= index < len(pick[kind]):
            raise karaoke.KaraokeError('이미 바뀌었어요. 화면을 다시 열어 주세요.')
        pick = {k: (pick[k][index:index + 1] if k == kind else []) for k in pick}
    with _db() as conn, conn:
        for c in pick['cuts']:
            karaoke._add_cut(conn, r['id'], c['start'], c['end'], LABEL)
        for s in pick['splits']:
            starts = [x['start'] for x in conn.execute("SELECT start FROM karaoke_songs WHERE session_id = ?", (r['id'],))]
            if any(abs(s['at'] - t) < karaoke.MIN_SONG_SECONDS for t in starts):
                continue
            conn.execute("INSERT INTO karaoke_songs(session_id, start, title) VALUES(?, ?, ?)", (r['id'], s['at'], s['title']))
        for t in pick['titles']:
            conn.execute("UPDATE karaoke_songs SET title = ? WHERE id = ? AND session_id = ? AND title = ''", (t['title'], t['song'], r['id']))
    return karaoke.session(r['id'])
