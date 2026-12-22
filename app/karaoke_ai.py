"""노래 녹음 AI 정리 (편집 화면의 'AI로 노래 부분 찾기'): Gemini가 녹음을 듣고 노래 부른 구간을 찾아 줌 → 빼낼 구간·곡 경계·곡 제목 제안.

- 앱 녹음(kind='app')만. 원본을 ffmpeg로 20분씩 (앞뒤 30초 겹쳐) 모노 16kHz AAC 32kbps로 바꿔 Gemini에 바로 넣어 보냄
  (20분이 약 5MB·4만 토큰). 무료 한도(1분에 넣는 토큰)에 걸리지 않게 조각 사이 CHUNK_WAIT_SECONDS 쉼
- 녹음(목소리)이 구글 학습에 쓰일 수 있는 무료 키로 보내도 된다고 정함 (2026-12-15)
- 답: 조각마다 곡 [{start, end, title}] (조각 시작부터 MM:SS). 한 곡 = 첫 소절부터 마지막 소절까지 (간주 포함, 전주·후주·멘트 빼고)
  → 녹음 시간으로 옮기고 겹친 것은 하나로 → 앞뒤 MARGIN_SECONDS 넉넉히 (Gemini 시간이 1~2초 틀릴 수 있어서)
- 결과는 output/karaoke/{id}.ai.json (조각별 답도 저장: 한도에 걸려 멈추면 다시 눌렀을 때 남은 조각부터)
- 제목은 곡을 찾은 뒤 곡마다 따로 다시 물음 (조각째 들려주며 함께 물으면 2026-12-15 첫 녹음에서 6곡 중 2곡만 맞았음):
  그 곡의 앞 20초 뒤부터 90초만 잘라 보내 가사를 받아쓰게 하고 구글 검색으로 찾게 함 → 후보 3개(제목·가수·확신)와 들린 가사.
  최근에 부른 곡 제목을 힌트로. 모델이 검색과 JSON 답을 함께 못 하면(400) 검색 없이 (서버가 켜져 있는 동안 기억).
  검색 한도(429)에 걸리면 그 곡부터 검색 없이 이어서, 한도가 풀릴 때까지 검색 안 씀 (하루 한도면 미국 서부 자정까지)
- 한도에 걸리면 어떤 한도인지(gemini.quota_text) 화면 오류 글과 기록에 남김
- 제안은 볼 때마다 지금 곡·빼낸 구간과 견줘 만듦 (view): 곡 밖 구간 → 빼기, 곡이 바뀌는 자리에 경계가 없으면 → 나누기,
  곡 제목 → 비어 있으면 넣기. 제목이 이미 있으면 그 곡을 '↻ 다시 찾기'로 물었을 때만 바꾸기 (모두 적용에는 안 넣음,
  직접 고친 제목을 AI가 바꾸자고 하지 않게). 적용은 apply (전부 또는 하나), 되돌리기는 화면의 restore
- 빼기 제안은 범위를 직접 골라 뺄 수 있고(apply start·end) '안 빼기'(skip)로 치울 수 있음: 둘 다 그 제안 범위를 handled에 적어
  남겨 둔 부분이 다시 제안으로 뜨지 않게 함 (unskip으로 되살림)
- 제목은 곡 하나씩 다시 물을 수 있음 (retitle): 앞서 준 후보는 '틀린 답'으로 알려 다른 곡을 찾게 함 (wrong)
- 한 번에 한 녹음만 (따로 스레드)
- 올린 녹음은 소리로 나누고 전에 부른 곡 제목을 넣은 뒤(karaoke_auto), 처음 부른 곡의 제목만 여기에 물음(ask_new). 답은 바로 넣지 않고 짐작으로 보여 줌
  (2026-12-22에 재 보니 40%만 맞는데 거의 다 '확신 high'로 답함)
- 소리로 나누지 못한 녹음만 예전처럼 준비가 끝나자마자 저절로 듣고(auto_start), 다 들으면 빼기·나누기까지 적용 (제목은 짐작으로만).
  다른 녹음을 듣는 중이면 줄 세워 두었다가 차례로. 실패해서 다시 누르면 이어 듣고 끝나면 역시 적용. KARAOKE_AI_AUTO=0이면 끔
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
ANSWER_WAIT_BASE = 60          # 조각을 듣고 답하길 기다리는 시간: 기본 + 소리 길이 비례, 최대 ANSWER_WAIT_MAX
ANSWER_WAIT_PER_MINUTE = 6     #   (한 모델이 늦으면 다음 모델로 넘어가므로 너무 길게 기다리지 않음. 3분 → 78초, 20분 → 180초)
ANSWER_WAIT_MAX = 180
MARGIN_SECONDS = 1.5           # 곡 앞뒤로 남기는 여유
MIN_CUT_SECONDS = 3.0          # 이보다 짧은 빈 구간은 빼자고 하지 않음
MIN_SONG_SECONDS = 20.0        # 이보다 짧은 '곡'은 무시 (흥얼거림 등)
BOUNDARY_NEAR_SECONDS = 8.0    # 이만큼 안에 이미 경계가 있으면 나누기 제안 안 함
STALE_SECONDS = 2 * 3600       # 이만큼 넘게 '듣는 중'이면 멈춘 것으로
LABEL = 'AI: 노래 아님'
TITLE_CLIP_MAX = 90            # 제목 물을 때 보내는 길이 (가사 두세 줄이면 충분, 짧을수록 답이 빠름)
TITLE_SKIP_SECONDS = 20        # 곡 앞부분은 건너뛰고 (여유·전주 끝자락), 곡이 짧으면 덜 건너뜀
TITLE_WAIT_SECONDS = 6         # 곡 사이 쉼 (무료 등급 1분 요청 수)
TITLE_TIMEOUT = (10, 90)
SEARCH_PAUSE_SECONDS = 600     # 검색이 한도에 걸렸는데 어떤 한도인지 모르면 이만큼 검색 안 씀
HINTS_MAX = 40
ARTIST_MAX = 40
SURE = ('high', 'mid', 'low')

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

TITLE_PROMPT = """이 소리는 노래방에서 휴대폰으로 녹음한 노래 한 곡이야 (반주와 함께 부름, 음정이 틀릴 수 있음).
1. 또렷하게 들리는 가사를 두세 줄 그대로 받아써 (lyrics, 한 줄로 이어서)
2. {how}
3. 후보를 가장 그럴듯한 것부터 최대 3개: title(곡 제목만), artist(원곡 가수), sure
   (high: 받아쓴 가사가 그 곡 가사와 맞음 / mid: 비슷함 / low: 짐작)
4. 가사가 들리지 않고 모르겠으면 candidates는 빈 목록"""
HOW_SEARCH = '받아쓴 가사로 구글 검색을 해서 무슨 곡인지 찾아 (가사 검색 결과를 믿어, 멜로디 짐작보다)'
HOW_PLAIN = '받아쓴 가사로 무슨 곡인지 찾아 (네가 아는 곡 가사와 견줘, 멜로디 짐작보다)'
HINT_TEXT = "\n참고: 이 사람이 최근에 부른 곡 — {titles} (이 안에 없을 수도 있음)"
WRONG_TEXT = "\n이 곡을 앞서 {titles}(으)로 답했는데 틀렸다고 해. 그 곡들은 빼고 다시 찾아 줘"

TITLE_SCHEMA = {
    'type': 'OBJECT',
    'properties': {
        'lyrics': {'type': 'STRING'},
        'candidates': {'type': 'ARRAY', 'items': {
            'type': 'OBJECT',
            'properties': {'title': {'type': 'STRING'}, 'artist': {'type': 'STRING'}, 'sure': {'type': 'STRING', 'enum': list(SURE)}},
            'required': ['title', 'sure'],
        }},
    },
    'required': ['candidates'],
}

_lock = threading.Lock()
_running = set()
_waiting = []   # 올리자마자 들을 녹음 (다른 녹음을 듣는 중이라 기다림)
AUTO = os.environ.get('KARAOKE_AI_AUTO', '1').strip().lower() not in ('0', 'false', 'no', 'off', '')
_search = {'on': True, 'until': 0.0}   # on: 모델이 검색+JSON을 함께 함 · until: 검색 한도가 풀리는 때


def search_ok():
    return _search['on'] and time.time() >= _search['until']


def _search_wait(quotas):
    """검색 한도에 걸렸을 때 쉬는 시간(초): 하루 한도면 다음 미국 서부 자정(08:00 UTC, 여름엔 한 시간 일찍 풀려도 넉넉히), 아니면 알려 준 만큼"""
    if any(q['day'] for q in quotas):
        now = time.time()
        return (8 * 3600 - now % 86400) % 86400 or 86400
    return max([q['retry'] for q in quotas if q['retry']] or [60]) + 1


def fail_text(e, msg, again):
    """실패 → 화면 글. 한도(429)면 어떤 한도인지"""
    if '429' in msg:
        detail = gemini.quota_text(getattr(e, 'quotas', []))
        return f"무료 한도에 걸렸어요{f' · {detail}' if detail else ''}. {again}"
    return None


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


def answer_timeout(length):
    """조각 길이(초) → requests timeout (연결, 답)"""
    return (10, min(ANSWER_WAIT_MAX, ANSWER_WAIT_BASE + int(length / 60 * ANSWER_WAIT_PER_MINUTE)))


def title_clip(song):
    """곡 → 제목 물을 때 보낼 (시작, 길이): 앞 TITLE_SKIP_SECONDS를 건너뛰고 TITLE_CLIP_MAX만큼 (곡이 짧으면 덜 건너뜀)"""
    length = song['end'] - song['start']
    skip = min(TITLE_SKIP_SECONDS, max(0.0, length - TITLE_CLIP_MAX))
    return round(song['start'] + skip, 2), round(min(length - skip, TITLE_CLIP_MAX), 2)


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
                                       media=[('audio/aac', audio)], timeout=answer_timeout(length))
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


def _norm(text):
    return re.sub(r'[\s\W_]+', '', (text or '').lower())


def ask_title(audio, hints, wrong=None):
    """곡 하나 → {lyrics, candidates: [{title, artist, sure}]}. 검색과 JSON을 함께 못 하는 모델이면 검색 없이.
    wrong: 앞서 준 (틀렸다는) 제목들 → 빼고 다시"""
    hint = HINT_TEXT.format(titles=', '.join(hints)) if hints else ''
    if wrong:
        hint += WRONG_TEXT.format(titles=', '.join(wrong))
    for search in ((True, False) if search_ok() else (False,)):
        try:
            # 검색은 한도에 잘 걸려서 첫 모델에만 묻고, 안 되면 바로 검색 없이 (모델마다 실패를 기다리지 않게)
            data, _ = gemini.generate_json(TITLE_PROMPT.format(how=HOW_SEARCH if search else HOW_PLAIN) + hint, TITLE_SCHEMA,
                                           temperature=0.4 if wrong else 0.1, media=[('audio/aac', audio)], timeout=TITLE_TIMEOUT, search=search,
                                           max_models=1 if search else None)
            break
        except gemini.GeminiError as e:
            if search and '응답 400' in str(e):
                _search['on'] = False
                log_msg(f"[노래] AI 제목: 검색과 JSON 답을 함께 못 함 → 검색 없이 ({str(e)[:80]})", "WARN")
                continue
            if search and '429' in str(e) and (not e.quotas or any(q['search'] for q in e.quotas)):
                # 검색 한도 (또는 무엇인지 모름) → 검색 없이 이 곡부터. 검색 한도면 풀릴 때까지, 모르면 SEARCH_PAUSE_SECONDS 검색 안 씀
                # (모를 때도 쉬지 않으면 곡마다 실패할 검색부터 물어 곡당 1분 넘게 늦어짐, 2026-12-16 녹음 39)
                wait = _search_wait(e.quotas) if any(q['search'] for q in e.quotas) else SEARCH_PAUSE_SECONDS
                _search['until'] = time.time() + wait
                log_msg(f"[노래] AI 제목: {e} → 검색 없이", "WARN")
                continue
            raise
    data = data if isinstance(data, dict) else {}
    out, seen = [], set()
    for c in data.get('candidates') or []:
        if not isinstance(c, dict):
            continue
        title = re.sub(r'\s+', ' ', str(c.get('title') or '')).strip()[:karaoke.SONG_TITLE_MAX]
        if not title or _norm(title) in seen or _norm(title) in {_norm(w) for w in wrong or ()}:
            continue
        seen.add(_norm(title))
        out.append({'title': title, 'artist': re.sub(r'\s+', ' ', str(c.get('artist') or '')).strip()[:ARTIST_MAX],
                    'sure': c.get('sure') if c.get('sure') in SURE else 'low'})
        if len(out) >= 3:
            break
    lyrics = re.sub(r'\s+', ' ', str(data.get('lyrics') or '')).strip()[:120]
    return {'lyrics': lyrics, 'candidates': out}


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
def auto_start(session_id):
    """녹음이 준비되면 (karaoke.process): 저절로 듣고 끝나면 모두 적용. 다른 녹음을 듣는 중이면 기다렸다가"""
    if not AUTO or not gemini.configured() or not karaoke._ffmpeg():
        return
    try:
        start(session_id, auto=True)
        log_msg(f"[노래] AI 정리 {session_id}: 올린 녹음 저절로 듣기 시작")
    except karaoke.KaraokeError as e:
        if '다른 녹음' in str(e):
            with _lock:
                if session_id not in _waiting:
                    _waiting.append(session_id)
            log_msg(f"[노래] AI 정리 {session_id}: 다른 녹음을 듣는 중이라 기다림")
        else:
            log_msg(f"[노래] AI 정리 {session_id}: 저절로 듣지 않음 ({e})")


def ask_new(session_id, items, cuts, left):
    """소리로 나눈 녹음(karaoke_auto)에서 처음 부른 곡(items의 left번째)의 제목만 물어 둠. 다른 녹음을 듣는 중이면 기다렸다가"""
    if not AUTO or not gemini.configured() or not karaoke._ffmpeg():
        return
    songs = []
    for g in items:
        seg = karaoke.segments(g['start'], g['end'], cuts) or [(g['start'], g['end'])]
        songs.append({'start': round(seg[0][0], 1), 'end': round(seg[-1][1], 1), 'title': ''})
    with _db() as conn:
        duration = karaoke._session(conn, session_id)['duration']
    # 아는 곡은 물은 것으로 해 둠 (답 없음)
    known = {str(k): {'lyrics': '', 'candidates': []} for k in range(len(songs)) if k not in left}
    _write(session_id, {'status': 'running', 'phase': 'titles', 'split': True, 'duration': duration, 'chunks': {}, 'songs': songs,
                        'titles': known, 'done': len(known), 'total': len(songs), 'started': time.time()})
    with _lock:
        if _running:
            if session_id not in _waiting:
                _waiting.append(session_id)
            return
        _running.add(session_id)
    _spawn(session_id, True)


def _spawn(sid, titles_only):
    threading.Thread(target=_run, args=(sid, titles_only), name=f'karaoke-ai-{sid}', daemon=True).start()


def start(session_id, again=False, titles_only=False, auto=False):
    """AI 정리 시작 (이미 하는 중이면 그대로). again: 저장된 답을 버리고 처음부터 · titles_only: 찾은 곡은 두고 제목만 다시
    auto: 다 들으면 모두 적용 (올리자마자 저절로 들을 때. 그 뒤 이어 들어도 아직 적용 전이면 그대로)"""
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
    old = _read(sid) or {}
    same = old.get('duration') == r['duration']
    if titles_only and not (same and old.get('songs')):
        raise karaoke.KaraokeError('먼저 AI로 노래 부분을 찾아 주세요.')
    with _lock:
        if sid in _running:
            return
        if _running:
            raise karaoke.KaraokeError('다른 녹음을 AI가 듣는 중이에요. 끝나면 다시 눌러 주세요.')
        _running.add(sid)
    if titles_only:
        data = {**old, 'status': 'running', 'phase': 'titles', 'titles': {}, 'done': 0, 'total': len(old['songs'])}
    elif old.get('split') and same and not again:
        # 처음 부른 곡 제목만 묻다가 멈춘 것: 남은 곡부터
        titles_only = True
        data = {**old, 'status': 'running', 'phase': 'titles'}
    else:
        keep = not again and same
        data = {'status': 'running', 'phase': 'songs', 'duration': r['duration'], 'chunks': (old.get('chunks') if keep else None) or {},
                'songs': old.get('songs') if keep else None, 'titles': (old.get('titles') if keep else None) or {}}
        if auto or (keep and old.get('auto')):
            data['auto'] = True
        data.update(done=len(data['chunks']), total=len(chunks(r['duration'])))
    data.pop('error', None)
    data['started'] = time.time()
    _write(sid, data)
    _spawn(sid, titles_only)


def _run(sid, titles_only=False):
    try:
        run(sid, titles_only)
    finally:
        with _lock:
            _running.discard(sid)
            nxt = _waiting.pop(0) if _waiting else None
            split = nxt is not None and bool((_read(nxt) or {}).get('split'))   # 소리로 나눈 녹음: 모르는 곡 제목만
            if split:
                _running.add(nxt)
        if split:
            _spawn(nxt, True)
        elif nxt is not None:
            auto_start(nxt)


def run(sid, titles_only=False):
    """조각마다 묻고 저장 → 곡 목록 → 곡마다 제목. 실패하면 status=error (받은 답은 남겨 다음에 이어서)"""
    data = _read(sid) or {}
    try:
        with _db() as conn:
            r = karaoke._session(conn, sid)
            hints = karaoke.recent_titles(conn, HINTS_MAX)
        src = karaoke.audio_file(sid)
        if not src:
            raise karaoke.KaraokeError('녹음 파일이 없어요.')
        if not titles_only:
            plan = chunks(r['duration'])
            got = data.get('chunks') or {}
            asked = 0
            for i, (off, length) in enumerate(plan):
                if str(i) in got:
                    continue
                if asked:
                    time.sleep(CHUNK_WAIT_SECONDS)
                t0 = time.time()
                found, model = ask(chunk_audio(src[0], off, length), length)
                log_msg(f"[노래] AI 곡 찾기 {sid} 조각 {i + 1}/{len(plan)}: {len(found)}곡, {time.time() - t0:.0f}초 ({model})")
                asked += 1
                got[str(i)] = {'at': off, 'songs': found}
                data.update(chunks=got, done=len(got), total=len(plan), model=model)
                _write(sid, data)
            songs = merge([(c['at'], c['songs']) for c in got.values()], r['duration'])
            if songs != data.get('songs'):
                data['titles'] = {}   # 곡이 바뀌면 제목도 다시
            data['songs'] = songs
        songs = data.get('songs') or []
        titles = data.get('titles') or {}
        data.update(phase='titles', titles=titles, done=sum(str(i) in titles for i in range(len(songs))), total=len(songs))
        _write(sid, data)
        asked = 0
        for i, s in enumerate(songs):
            if str(i) in titles:
                continue
            if asked:
                time.sleep(TITLE_WAIT_SECONDS)
            t0 = time.time()
            titles[str(i)] = ask_title(chunk_audio(src[0], *title_clip(s)), hints)
            log_msg(f"[노래] AI 제목 {sid} {i + 1}/{len(songs)}번째 곡: {[c['title'] for c in titles[str(i)]['candidates']]}, {time.time() - t0:.0f}초")
            asked += 1
            data.update(titles=titles, done=data['done'] + 1)
            _write(sid, data)
        data.update(status='done', finished=time.time())
        data.pop('error', None)
        _write(sid, data)
        named = sum(bool(t['candidates']) for t in titles.values())
        log_msg(f"[노래] AI 정리 {sid}: {len(songs)}곡, 제목 후보 {named}곡 ({data.get('model', '')}, 검색 {'씀' if search_ok() else '못 씀'})")
        if data.pop('auto', None):
            _write(sid, data)
            _auto_apply(sid)
    except Exception as e:
        msg = str(e) if isinstance(e, (karaoke.KaraokeError, gemini.GeminiError)) else short_err(e)
        data.update(status='error', error=fail_text(e, msg, '몇 분 뒤 다시 누르면 남은 부분부터 들어요.') or f'AI가 듣지 못했어요 ({msg[:80]})')
        _write(sid, data)
        log_msg(f"[노래] AI 정리 {sid} 실패: {msg}", "WARN")


def _auto_apply(sid):
    """저절로 들은 녹음: 빼기·나누기만 적용 (제목은 화면에서 사람이 고름) → 폴더의 곡 파일도 다시"""
    try:
        with _db() as conn:
            r = karaoke._session(conn, sid)
            cuts = karaoke._cuts(conn, sid)
            items = karaoke._songs(conn, sid, r['duration'], cuts)
        v = view(sid, items, cuts, r['duration']) or {}
        n = (len(v.get('cuts') or []), len(v.get('splits') or []))
        if any(n):
            apply(sid, titles=False)
            karaoke._queue_work(sid, 'export')
        log_msg(f"[노래] AI 정리 {sid}: 저절로 적용 (빼기 {n[0]} · 나누기 {n[1]})")
    except Exception as e:
        log_msg(f"[노래] AI 정리 {sid}: 저절로 적용 못 함 ({short_err(e)})", "WARN")


def retitle(session_id, k):
    """AI 곡 k의 제목만 다시 (뒤에서). 앞서 준 후보는 틀린 답으로"""
    if not gemini.configured():
        raise karaoke.KaraokeError('서버에 Gemini API 키가 없어요.')
    if not karaoke._ffmpeg():
        raise karaoke.KaraokeError('서버에 ffmpeg가 없어 AI에 보낼 수 없어요.')
    with _db() as conn:
        r = karaoke._session(conn, session_id)
    sid = r['id']
    data = _read(sid) or {}
    songs = data.get('songs') or []
    if data.get('status') != 'done' or data.get('duration') != r['duration'] or not isinstance(k, int) or not 0 <= k < len(songs):
        raise karaoke.KaraokeError('이미 바뀌었어요. 화면을 다시 열어 주세요.')
    with _lock:
        if sid in _running:
            return
        if _running:
            raise karaoke.KaraokeError('다른 녹음을 AI가 듣는 중이에요. 끝나면 다시 눌러 주세요.')
        _running.add(sid)
    data['asking'] = k
    data.pop('title_error', None)
    _write(sid, data)
    threading.Thread(target=_retitle_run, args=(sid, k), name=f'karaoke-ai-title-{sid}', daemon=True).start()


def _retitle_run(sid, k):
    try:
        data = _read(sid) or {}
        s = data['songs'][k]
        old = _title_info(k, s, data.get('titles'))
        wrong = (data.get('wrong') or {}).get(str(k), []) + [c['title'] for c in old['candidates']]
        wrong = list(dict.fromkeys(wrong))[-12:]
        with _db() as conn:
            hints = karaoke.recent_titles(conn, HINTS_MAX)
        src = karaoke.audio_file(sid)
        if not src:
            raise karaoke.KaraokeError('녹음 파일이 없어요.')
        got = ask_title(chunk_audio(src[0], *title_clip(s)), hints, wrong)
        data = _read(sid) or {}
        data.setdefault('titles', {})[str(k)] = got
        data.setdefault('wrong', {})[str(k)] = wrong
        log_msg(f"[노래] AI 제목 다시 {sid} {k}번째 곡: {[c['title'] for c in got['candidates']]} (틀린 답 {len(wrong)}개)")
    except Exception as e:
        msg = str(e) if isinstance(e, (karaoke.KaraokeError, gemini.GeminiError)) else short_err(e)
        data = _read(sid) or {}
        data['title_error'] = fail_text(e, msg, '풀린 뒤 다시 눌러 주세요.') or f'제목을 찾지 못했어요 ({msg[:80]})'
        log_msg(f"[노래] AI 제목 다시 {sid} 실패: {msg}", "WARN")
    finally:
        data.pop('asking', None)
        _write(sid, data)
        with _lock:
            _running.discard(sid)


def skip(session_id, index, unskip=None):
    """빼기 제안 치우기 (안 빼기): 그 범위를 handled에. unskip=(start, end)면 되살림"""
    with _db() as conn:
        r = karaoke._session(conn, session_id)
        cuts = karaoke._cuts(conn, r['id'])
        items = karaoke._songs(conn, r['id'], r['duration'], cuts)
    data = _read(r['id']) or {}
    if data.get('status') != 'done':
        raise karaoke.KaraokeError('AI 제안이 없어요.')
    handled = data.get('handled') or []
    if unskip is not None:
        a, b = unskip
        handled = [h for h in handled if not (abs(h[0] - a) < 0.05 and abs(h[1] - b) < 0.05)]
    else:
        v = view(r['id'], items, cuts, r['duration'])
        if not isinstance(index, int) or not 0 <= index < len(v.get('cuts') or []):
            raise karaoke.KaraokeError('이미 바뀌었어요. 화면을 다시 열어 주세요.')
        c = v['cuts'][index]
        handled.append([c['start'], c['end']])
    data['handled'] = handled
    _write(r['id'], data)
    return karaoke.session(r['id'])


# ==========================================
# 제안 (볼 때마다 지금 상태와 견줘)
# ==========================================
def _title_info(k, s, titles):
    """곡 k의 제목 답 {lyrics, candidates}. 곡마다 묻기 전의 결과 파일은 처음 답의 제목을 '짐작'으로"""
    t = (titles or {}).get(str(k))
    if t:
        return t
    return {'lyrics': '', 'candidates': [{'title': s['title'], 'artist': '', 'sure': 'low'}] if s.get('title') else []}


def proposals(songs, items, cuts, duration, titles=None, handled=None, wrong=None):
    """AI 곡들 → {cuts: [{start, end}], splits: [{at, title}],
    titles: [{k: AI 곡 번호, song, n, now, title, artist, sure, lyrics, alts: [{title, artist, sure}]}],
    others: [{k, n, title}] 제목 제안이 없는 AI 곡 (하나씩 다시 찾기용)}. handled: 직접 고르거나 치운 빼기 범위"""
    handled = handled or []
    keep = [(s['start'], s['end']) for s in songs]
    out_cuts = []
    pos = 0.0
    for a, b in keep + [(duration, duration)]:
        if a - pos >= MIN_CUT_SECONDS:
            # 이미 빼낸 곳을 뺀 나머지 중 충분히 긴 것만
            for x, y in karaoke.segments(pos, a, cuts):
                if y - x >= MIN_CUT_SECONDS and not any(h[0] < y and h[1] > x for h in handled):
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
        top = (_title_info(k, s, titles)['candidates'] or [None])[0]
        splits.append({'at': s['start'], 'title': top['title'] if top and top['sure'] != 'low' else ''})
    out_titles, others = [], []
    named = set()
    for k, s in enumerate(songs):
        if any(abs(x['at'] - s['start']) < 0.05 for x in splits):
            continue   # 나누기 제안에 제목이 같이 감
        mid = (s['start'] + s['end']) / 2
        g = next((g for g in items if g['start'] <= mid < g['end']), None)
        if not g or g['id'] in named:
            continue
        named.add(g['id'])
        info = _title_info(k, s, titles)
        cands = info['candidates']
        now = g['title']
        asked = str(k) in (wrong or {})   # 사람이 이 곡만 다시 찾으라고 함
        if not cands or (now and (not asked or any(_norm(c['title']) == _norm(now) for c in cands) or cands[0]['sure'] == 'low')):
            # 후보가 없거나, 제목이 이미 있는데 다시 찾으라고 하지 않았거나(직접 고친 제목은 그대로), 이미 후보 중 하나,
            # 또는 짐작으로 사람이 쓴 제목을 바꾸자고 하지 않음 → 다시 찾기만
            others.append({'k': k, 'n': g['n'], 'title': now})
            continue
        out_titles.append({'k': k, 'song': g['id'], 'n': g['n'], 'now': now, **cands[0], 'lyrics': info['lyrics'], 'alts': cands[1:]})
    return {'cuts': out_cuts, 'splits': splits, 'titles': out_titles, 'others': others}


def view(session_id, items, cuts, duration):
    """화면에 보낼 것. Gemini 키가 없으면 None"""
    if not gemini.configured():
        return None
    data = _read(session_id)
    if not data:
        return {'status': 'none'}
    status = data.get('status')
    if status == 'running' and session_id not in _running and session_id not in _waiting:
        status = 'error'
        data['error'] = '듣다가 멈췄어요 (서버가 다시 켜짐). 다시 누르면 남은 부분부터 들어요.'
    out = {'status': status, 'phase': data.get('phase', 'songs'), 'done': data.get('done', 0), 'total': data.get('total', 0)}
    if status == 'error':
        out['error'] = data.get('error', '')
        out['has_songs'] = bool(data.get('songs')) and data.get('duration') == duration
    if status == 'done':
        if data.get('duration') != duration:
            return {'status': 'none'}
        songs = data.get('songs') or []
        out['songs'] = len(songs)
        out['by_song'] = bool(data.get('titles'))   # 곡마다 제목을 물었는지 (아니면 '제목 다시 찾기'를 권함)
        out.update(proposals(songs, items, cuts, duration, data.get('titles'), data.get('handled'), data.get('wrong')))
        if data.get('asking') is not None and session_id in _running:
            out['asking'] = data['asking']
        if data.get('title_error'):
            out['title_error'] = data['title_error']
    return out


def auto_title(t):
    """모두 적용에 넣는 제목: 빈 곡에 확신 high·mid"""
    return not t['now'] and t['sure'] in ('high', 'mid')


def apply(session_id, kind=None, index=None, title=None, span=None, label=None, titles=True):
    """제안 적용: kind 없으면 모두, 있으면 그 종류의 index번째 하나 (제목은 title로 다른 후보·직접 쓴 것,
    빼기는 span=(start, end)로 직접 고른 범위 → 그 제안은 handled). titles=False면 제목은 빼고"""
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
        if kind == 'titles' and title is not None:
            pick['titles'][0] = {**pick['titles'][0], 'title': karaoke._title(title, karaoke.SONG_TITLE_MAX)}
            if not pick['titles'][0]['title']:
                raise karaoke.KaraokeError('제목을 써 주세요.')
        if kind == 'cuts' and span is not None:
            a, b = span
            b = min(b, r['duration'])
            if b - a < 0.5:
                raise karaoke.KaraokeError('뺄 구간이 너무 짧아요.')
            orig = pick['cuts'][0]
            pick['cuts'] = [{'start': a, 'end': b}]
            data = _read(r['id']) or {}
            data['handled'] = (data.get('handled') or []) + [[orig['start'], orig['end']]]
            _write(r['id'], data)
    else:
        pick['titles'] = [t for t in pick['titles'] if titles and auto_title(t)]
        if not titles:
            pick['splits'] = [{**s, 'title': ''} for s in pick['splits']]
    with _db() as conn, conn:
        for c in pick['cuts']:
            karaoke._add_cut(conn, r['id'], c['start'], c['end'], label if label is not None else LABEL)
        for s in pick['splits']:
            starts = [x['start'] for x in conn.execute("SELECT start FROM karaoke_songs WHERE session_id = ?", (r['id'],))]
            if any(abs(s['at'] - t) < karaoke.MIN_SONG_SECONDS for t in starts):
                continue
            conn.execute("INSERT INTO karaoke_songs(session_id, start, title) VALUES(?, ?, ?)", (r['id'], s['at'], s['title']))
        for t in pick['titles']:
            conn.execute("UPDATE karaoke_songs SET title = ? WHERE id = ? AND session_id = ?", (t['title'], t['song'], r['id']))
    return karaoke.session(r['id'])
