"""노래 녹음 AI 정리 (karaoke_ai.py): 조각 나누기·시간 읽기·조각 답 합치기·곡마다 제목 다시 묻기(가사·검색, 검색 못 하면 없이)·
제안(빼기·나누기·제목 후보)·적용(하나·다른 후보·직접 쓴 제목·모두: 짐작과 바꾸기는 빼고)·제목만 다시 찾기·
한도(429)에 걸리면 받은 조각은 남기고 다시 누르면 남은 조각부터·올리면 저절로 듣고 적용·예전 결과 파일·폴더 녹음·키 없음. Gemini와 ffmpeg는 가짜 (인터넷 안 씀)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import tempfile, time
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', GEMINI_API_KEY='test-key', GEMINI_MODEL='gemini-test-flash')
import storage, karaoke, karaoke_ai, gemini

storage.init_db()
os.makedirs(karaoke.DIR, exist_ok=True)
karaoke._ffmpeg = lambda: '/bin/ffmpeg'          # 있는 것처럼 (실제로는 부르지 않음)
karaoke_ai.CHUNK_WAIT_SECONDS = 0
karaoke_ai.TITLE_WAIT_SECONDS = 0

# ---- 조각 나누기: 20분씩 30초 겹침, 마지막 1분 미만은 앞 조각에 붙임
assert karaoke_ai.chunks(100) == [(0.0, 100.0)]
assert karaoke_ai.chunks(1230) == [(0.0, 1230.0)]
assert karaoke_ai.chunks(3000) == [(0.0, 1200.0), (1170.0, 1200.0), (2340.0, 660.0)], karaoke_ai.chunks(3000)
# ---- 시간 읽기
assert karaoke_ai.parse_clock('03:25') == 205 and karaoke_ai.parse_clock('1:02:03') == 3723
assert karaoke_ai.parse_clock('12.5') == 12.5 and karaoke_ai.parse_clock(7) == 7.0 and karaoke_ai.parse_clock('곧') is None

# ---- 합치기: 조각 경계에 걸친 곡은 하나로(제목은 있는 것), 20초 미만은 버림, 앞뒤 1.5초 여유
m = karaoke_ai.merge([(0, [{'start': 10, 'end': 200, 'title': ''}, {'start': 1100, 'end': 1200, 'title': ''}, {'start': 500, 'end': 510, 'title': '흥얼'}]),
                      (1170, [{'start': 0, 'end': 150, 'title': '밤양갱'}])], 1400)
assert m == [{'start': 8.5, 'end': 201.5, 'title': ''}, {'start': 1098.5, 'end': 1321.5, 'title': '밤양갱'}], m
# 여유 때문에 겹치면 가운데서 나눔
m = karaoke_ai.merge([(0, [{'start': 0, 'end': 100, 'title': 'a'}, {'start': 101, 'end': 200, 'title': 'b'}])], 200)
assert m[0]['end'] == m[1]['start'] == 100.5 and m[0]['start'] == 0 and m[1]['end'] == 200, m


def make_session(duration, songs, kind='app'):
    with storage._db() as conn, conn:
        cur = conn.execute("INSERT INTO karaoke_sessions(client_id, user_id, title, started_at, duration, size, status, ext, created_at, updated_at, kind) "
                           "VALUES(?, 1, '', '2026-12-14 20:00', ?, 10, 'ready', 'm4a', 'x', 'x', ?)", (f'client{duration}{kind}{len(songs)}', duration, kind))
        sid = cur.lastrowid
        conn.executemany("INSERT INTO karaoke_songs(session_id, start, title) VALUES(?, ?, ?)", [(sid, a, t) for a, t in songs])
    with open(karaoke.audio_path(sid, 'm4a'), 'wb') as f:
        f.write(b'audio')
    return sid


# ---- 녹음 50분: 휴대폰에서 '다음 곡'을 한 번 누름(600초). AI는 곡 셋을 찾음 (셋째 곡은 경계가 없음)
sid = make_session(3000, [(0, ''), (600, '')])
asked = []
replies = {
    0: {'songs': [{'start': '00:30', 'end': '04:30', 'title': '좋니'}, {'start': '10:20', 'end': '14:00', 'title': ''}]},
    1170: {'songs': []},
    2340: {'songs': [{'start': '01:00', 'end': '05:00', 'title': '밤양갱'}]},
}
karaoke_ai.chunk_audio = lambda src, start, length: f'{start}'.encode()
limit_once = {'on': False}
# 곡마다 제목 (곡 시작 자리로 가림): 첫 곡은 확신, 둘째 곡은 짐작, 셋째 곡은 비슷함
title_replies = {
    28.5: {'lyrics': '좋니  좋으니\n너의 그 마음', 'candidates': [{'title': '좋니', 'artist': '윤종신', 'sure': 'high'},
                                                          {'title': '오르막길', 'artist': '윤종신', 'sure': 'low'}, {'title': '좋니', 'artist': 'x', 'sure': 'low'}]},
    618.5: {'lyrics': '', 'candidates': [{'title': '모르는 곡', 'artist': '', 'sure': 'low'}]},
    2398.5: {'lyrics': '밤양갱', 'candidates': [{'title': '밤양갱', 'artist': '비비', 'sure': 'mid'}]},
}
titled = []
no_search = {'on': True}


def fake_generate(prompt, schema, temperature=0.2, media=None, timeout=None, search=False, max_models=None):
    start = float(media[0][1].decode())
    assert media[0][0] == 'audio/aac' and '노래방' in prompt
    if schema is karaoke_ai.TITLE_SCHEMA:
        assert timeout == karaoke_ai.TITLE_TIMEOUT and '받아써' in prompt and max_models == (1 if search else None)
        start = round(start - karaoke_ai.TITLE_SKIP_SECONDS, 2)   # 곡 시작 자리로 가림 (긴 곡은 앞 20초를 건너뛰고 보냄)
        if search and no_search['on']:
            raise gemini.GeminiError('응답 400: Tool use with a response mime type is unsupported')
        assert ('구글 검색' in prompt) == search
        titled.append((start, search, '최근에 부른 곡' in prompt))
        return title_replies[start], 'gemini-test-flash'
    assert timeout[1] <= karaoke_ai.ANSWER_WAIT_MAX and not search
    if limit_once['on'] and start == 1170:
        limit_once['on'] = False
        raise gemini.GeminiError('한도 초과 (429)')
    asked.append(start)
    return replies[int(start)], 'gemini-test-flash'


gemini.generate_json = fake_generate


def wait_done(sid):
    for _ in range(300):
        if sid not in karaoke_ai._running:
            return
        time.sleep(0.02)
    raise AssertionError('끝나지 않음')


v = karaoke.session(sid)['ai']
assert v == {'status': 'none'}, v
try:
    karaoke.act({'name': 't', 'id': 1}, {'action': 'ai-start', 'id': sid, 'titles': True})
    raise AssertionError('곡을 찾기 전에는 제목만 다시 찾기 거절')
except karaoke.KaraokeError:
    pass

# 둘째 조각에서 한도 → 오류, 첫 조각 답은 남음
limit_once['on'] = True
karaoke_ai._running.add(sid)
karaoke_ai._write(sid, {'status': 'running', 'duration': 3000, 'chunks': {}, 'done': 0, 'total': 3})
karaoke_ai.run(sid)
karaoke_ai._running.discard(sid)
v = karaoke.session(sid)['ai']
assert v['status'] == 'error' and '한도' in v['error'] and v['done'] == 1 and asked == [0.0], (v, asked)

# 다시 누르면 남은 조각부터 → 곡마다 제목 (검색+JSON이 안 되는 모델 → 검색 없이, 그 뒤로도 검색 없이)
with storage._db() as conn, conn:   # 최근에 부른 곡 힌트
    conn.execute("UPDATE karaoke_songs SET title = '예전 곡' WHERE id = (SELECT MIN(id) FROM karaoke_songs WHERE session_id != ?)", (sid,))
other = make_session(400, [(0, '예전 곡')])
karaoke.act({'name': 't', 'id': 1}, {'action': 'ai-start', 'id': sid})
wait_done(sid)
assert asked == [0.0, 1170.0, 2340.0], asked
assert titled == [(28.5, False, True), (618.5, False, True), (2398.5, False, True)], titled
assert karaoke_ai._search['on'] is False
data = karaoke.session(sid)
v = data['ai']
assert v['status'] == 'done' and v['songs'] == 3 and v['by_song'] and v['phase'] == 'titles', v
# 빼기: 처음~28.5, 4:31.5~10:18.5, 14:01.5~39:58.5(2398.5), 44:01.5~끝
assert v['cuts'] == [{'start': 0.0, 'end': 28.5}, {'start': 271.5, 'end': 618.5}, {'start': 841.5, 'end': 2398.5}, {"start": 2641.5, "end": 3000.0}], v['cuts']
# 나누기: 둘째 곡(618.5)은 600에 이미 경계가 있어 빼고, 셋째 곡(2398.5)만 (제목은 곡마다 물은 것)
assert v['splits'] == [{'at': 2398.5, 'title': '밤양갱'}], v['splits']
# 제목: 첫 곡 '좋니'(확신, 다른 후보 하나 · 같은 제목 후보는 하나로) · 둘째 곡 '모르는 곡'(짐작)
ids = [g['id'] for g in data['items']]
assert v['titles'] == [
    {'k': 0, 'song': ids[0], 'n': 1, 'now': '', 'title': '좋니', 'artist': '윤종신', 'sure': 'high', 'lyrics': '좋니 좋으니 너의 그 마음',
     'alts': [{'title': '오르막길', 'artist': '윤종신', 'sure': 'low'}]},
    {'k': 1, 'song': ids[1], 'n': 2, 'now': '', 'title': '모르는 곡', 'artist': '', 'sure': 'low', 'lyrics': '', 'alts': []}], v['titles']

# ---- 하나 적용: 첫 빼기 → 나머지 제안에서 빠짐
data = karaoke.act({'name': 't', 'id': 1}, {'action': 'ai-apply', 'id': sid, 'kind': 'cuts', 'i': 0})
assert [(c['start'], c['end'], c['label']) for c in data['cuts']] == [(0.0, 28.5, karaoke_ai.LABEL)]
assert len(data['ai']['cuts']) == 3
# 이미 빼낸 구간과 일부 겹치면 남은 부분만 제안
karaoke.act({'name': 't', 'id': 1}, {'action': 'cut-add', 'id': sid, 'start': 300, 'end': 400})
v = karaoke.session(sid)['ai']
assert v['cuts'][0] == {'start': 271.5, 'end': 300.0} and v['cuts'][1] == {'start': 400.0, 'end': 618.5}, v['cuts']
# 바뀐 번호로 오면 거절 · 빈 제목 거절
for bad in ({'kind': 'splits', 'i': 5}, {'kind': 'titles', 'i': 0, 'title': '  '}):
    try:
        karaoke.act({'name': 't', 'id': 1}, {'action': 'ai-apply', 'id': sid, **bad})
        raise AssertionError('거절해야 함')
    except karaoke.KaraokeError:
        pass

# ---- 모두 적용: 빼기·나누기·확신 있는 제목만 (짐작 '모르는 곡'은 남음)
data = karaoke.act({'name': 't', 'id': 1}, {'action': 'ai-apply', 'id': sid})
assert [g['start'] for g in data['items']] == [0, 600, 2398.5] and [g['title'] for g in data['items']] == ['좋니', '', '밤양갱'], data['items']
v = data['ai']
assert v['status'] == 'done' and not v['cuts'] and not v['splits'] and [t['title'] for t in v['titles']] == ['모르는 곡'], v
# 남은 노래 길이 = 세 곡 (여유 포함)
assert round(sum(g['length'] for g in data['items']), 1) == round((271.5 - 28.5) + (841.5 - 618.5) + (2641.5 - 2398.5), 1), data['items']
# 짐작 제목은 직접 쓴 제목으로
data = karaoke.act({'name': 't', 'id': 1}, {'action': 'ai-apply', 'id': sid, 'kind': 'titles', 'i': 0, 'title': ' 내  노래 '})
assert [g['title'] for g in data['items']] == ['좋니', '내 노래', '밤양갱'] and not data['ai']['titles'], data['ai']
# 사람이 직접 고친 제목은 AI가 바꾸자고 하지 않음 (그 곡을 ↻ 다시 찾기로 물었을 때만 바꾸기) · 모두 적용도 그대로
karaoke.act({'name': 't', 'id': 1}, {'action': 'song-title', 'song': ids[0], 'title': '내 제목'})
v = karaoke.session(sid)['ai']
assert v['titles'] == [] and {'k': 0, 'n': 1, 'title': '내 제목'} in v['others'], v
data = karaoke.act({'name': 't', 'id': 1}, {'action': 'ai-apply', 'id': sid})
assert data['items'][0]['title'] == '내 제목'

# ---- 제목만 다시 찾기: 조각은 다시 묻지 않고 곡마다 제목만 (검색을 다시 쓸 수 있게 되었으면 검색으로)
karaoke_ai._search['on'] = True
no_search['on'] = False
titled.clear()
karaoke.act({'name': 't', 'id': 1}, {'action': 'ai-start', 'id': sid, 'titles': True})
wait_done(sid)
assert asked == [0.0, 1170.0, 2340.0] and [t[:2] for t in titled] == [(28.5, True), (618.5, True), (2398.5, True)], (asked, titled)
assert karaoke.session(sid)['ai']['status'] == 'done'

# ---- 빼기 제안: 안 빼기(치우기)·되살리기·범위를 골라 빼기 (남긴 부분은 다시 제안하지 않음) · 곡 하나 제목 다시 찾기
sr = make_session(1000, [(0, '')])
karaoke_ai._write(sr, {'status': 'done', 'duration': 1000, 'chunks': {}, 'songs': [{'start': 100, 'end': 300, 'title': ''}, {'start': 400, 'end': 600, 'title': ''}],
                       'titles': {'0': {'lyrics': '', 'candidates': [{'title': 'A곡', 'artist': '', 'sure': 'high'}]}, '1': {'lyrics': '', 'candidates': []}}})
span = lambda v: [(c['start'], c['end']) for c in v['cuts']]
v = karaoke.session(sr)['ai']
assert span(v) == [(0, 100), (300, 400), (600, 1000)] and [t['k'] for t in v['titles']] == [0] and v['others'] == [], v
v = karaoke.act({'name': 't', 'id': 1}, {'action': 'ai-skip', 'id': sr, 'i': 0})['ai']
assert span(v) == [(300, 400), (600, 1000)], v
v = karaoke.act({'name': 't', 'id': 1}, {'action': 'ai-skip', 'id': sr, 'start': 0, 'end': 100, 'back': True})['ai']
assert span(v) == [(0, 100), (300, 400), (600, 1000)], v
data = karaoke.act({'name': 't', 'id': 1}, {'action': 'ai-apply', 'id': sr, 'kind': 'cuts', 'i': 2, 'start': 650, 'end': 950, 'label': '잡담'})
assert [(c['start'], c['end'], c['label']) for c in data['cuts']] == [(650, 950, '잡담')] and span(data['ai']) == [(0, 100), (300, 400)], data
try:
    karaoke.act({'name': 't', 'id': 1}, {'action': 'ai-apply', 'id': sr, 'kind': 'cuts', 'i': 0, 'start': 50, 'end': 50.2})
    raise AssertionError('너무 짧으면 거절')
except karaoke.KaraokeError:
    pass
# 첫 곡 제목을 넣은 뒤 하나만 다시: 앞서 준 'A곡'은 틀린 답으로 알려 빼고 → 'B곡'을 바꾸기로 제안
karaoke.act({'name': 't', 'id': 1}, {'action': 'ai-apply', 'id': sr, 'kind': 'titles', 'i': 0})
v = karaoke.session(sr)['ai']
assert v['titles'] == [] and v['others'] == [{'k': 0, 'n': 1, 'title': 'A곡'}], v
title_replies[100.0] = {'lyrics': '비 가사', 'candidates': [{'title': 'A곡', 'artist': '', 'sure': 'high'}, {'title': 'B곡', 'artist': '가수', 'sure': 'high'}]}
prompts = []
real_fake = gemini.generate_json
gemini.generate_json = lambda prompt, *a, **k: (prompts.append(prompt), real_fake(prompt, *a, **k))[1]
karaoke.act({'name': 't', 'id': 1}, {'action': 'ai-title', 'id': sr, 'k': 0})
wait_done(sr)
gemini.generate_json = real_fake
assert len(prompts) == 1 and 'A곡(으)로 답했는데 틀렸다고' in prompts[0], prompts
v = karaoke.session(sr)['ai']
assert v.get('asking') is None and [(t['now'], t['title'], t['artist']) for t in v['titles']] == [('A곡', 'B곡', '가수')], v
# 실패하면 이유를 남김
title_replies.pop(100.0)
karaoke.act({'name': 't', 'id': 1}, {'action': 'ai-title', 'id': sr, 'k': 0})
wait_done(sr)
assert '제목을 찾지 못했어요' in karaoke.session(sr)['ai']['title_error']
try:
    karaoke.act({'name': 't', 'id': 1}, {'action': 'ai-title', 'id': sr, 'k': 9})
    raise AssertionError('없는 곡은 거절')
except karaoke.KaraokeError:
    pass

# ---- 검색 한도(429)에 걸리면 그 곡부터 검색 없이, 한도가 풀릴 때까지 검색 안 씀 · 다른 한도면 어떤 한도인지 오류 글에
search_quota = [{'model': 'm', 'what': '검색 하루 요청 수', 'value': '500', 'retry': None, 'search': True, 'day': True, 'id': 'x'}]
title_replies[100.0] = {'lyrics': '', 'candidates': [{'title': 'C곡', 'artist': '', 'sure': 'high'}]}
seen = []
def search_limited(prompt, schema, temperature=0.2, media=None, timeout=None, search=False, max_models=None):
    seen.append(search)
    if search:
        raise gemini.GeminiError('한도 초과 (429): ' + gemini.quota_text(search_quota), search_quota)
    return real_fake(prompt, schema, temperature, media, timeout, search, max_models)
gemini.generate_json = search_limited
karaoke_ai._search.update(on=True, until=0)
karaoke.act({'name': 't', 'id': 1}, {'action': 'ai-title', 'id': sr, 'k': 0})
wait_done(sr)
assert seen == [True, False] and not karaoke_ai.search_ok() and karaoke_ai._search['until'] > time.time() + 60, (seen, karaoke_ai._search)
assert 'title_error' not in karaoke.session(sr)['ai']
seen.clear()
karaoke.act({'name': 't', 'id': 1}, {'action': 'ai-title', 'id': sr, 'k': 0})
wait_done(sr)
assert seen == [False], seen    # 풀릴 때까지 검색 안 씀
# 어떤 한도인지 알려 주지 않는 429도 검색 쪽이면 잠깐(SEARCH_PAUSE_SECONDS) 검색 안 씀 (곡마다 실패할 검색부터 묻지 않게)
karaoke_ai._search.update(on=True, until=0)
seen.clear()
def unknown_limited(prompt, schema, temperature=0.2, media=None, timeout=None, search=False, max_models=None):
    seen.append(search)
    if search:
        raise gemini.GeminiError('한도 초과 (429)')
    return real_fake(prompt, schema, temperature, media, timeout, search, max_models)
gemini.generate_json = unknown_limited
karaoke.act({'name': 't', 'id': 1}, {'action': 'ai-title', 'id': sr, 'k': 0})
wait_done(sr)
assert seen == [True, False] and not karaoke_ai.search_ok(), (seen, karaoke_ai._search)
assert time.time() + karaoke_ai.SEARCH_PAUSE_SECONDS - 5 < karaoke_ai._search['until'] < time.time() + karaoke_ai.SEARCH_PAUSE_SECONDS + 5
assert 'title_error' not in karaoke.session(sr)['ai']
# 1분 요청 수 한도(검색과 상관없음) → 오류 글에 어떤 한도인지
rpm = [{'model': 'gemini-3.6-flash', 'what': '1분 요청 수', 'value': '10', 'retry': 33.0, 'search': False, 'day': False, 'id': 'y'}]
def rpm_limited(*a, **k):
    raise gemini.GeminiError('한도 초과 (429): ' + gemini.quota_text(rpm), rpm)
gemini.generate_json = rpm_limited
karaoke.act({'name': 't', 'id': 1}, {'action': 'ai-title', 'id': sr, 'k': 0})
wait_done(sr)
assert karaoke.session(sr)['ai']['title_error'] == '무료 한도에 걸렸어요 · 1분 요청 수 (한도 10) — gemini-3.6-flash · 약 34초 뒤 다시 돼요. 풀린 뒤 다시 눌러 주세요.', karaoke.session(sr)['ai']
gemini.generate_json = real_fake
karaoke_ai._search.update(on=True, until=0)

# ---- 제목 물을 때 보내는 부분: 긴 곡은 앞 20초 건너뛰고 90초 · 짧은 곡은 덜 건너뜀 / 기다리는 시간은 조각 길이에 맞춰
assert karaoke_ai.title_clip({'start': 100, 'end': 400}) == (120, 90)
assert karaoke_ai.title_clip({'start': 100, 'end': 200}) == (110, 90)
assert karaoke_ai.title_clip({'start': 100, 'end': 150}) == (100, 50)
assert karaoke_ai.answer_timeout(190) == (10, 79) and karaoke_ai.answer_timeout(1200) == (10, 180) and karaoke_ai.answer_timeout(3600) == (10, 180)

# ---- 곡마다 제목을 묻기 전의 결과 파일: 처음 답의 제목을 짐작으로, '제목 다시 찾기' 권함
old = make_session(300, [(0, '')])
karaoke_ai._write(old, {'status': 'done', 'duration': 300, 'songs': [{'start': 10, 'end': 250, 'title': 'Love'}], 'chunks': {}})
v = karaoke.session(old)['ai']
assert not v['by_song'] and [(t['title'], t['sure']) for t in v['titles']] == [('Love', 'low')], v
data = karaoke.act({'name': 't', 'id': 1}, {'action': 'ai-apply', 'id': old})
assert data['items'][0]['title'] == '' and len(data['cuts']) == 2, data

# ---- 서버가 다시 켜져 '듣는 중'인 채 멈춘 것은 오류로 보임
sid2 = make_session(500, [(0, '')])
karaoke_ai._write(sid2, {'status': 'running', 'duration': 500, 'chunks': {}, 'done': 0, 'total': 1})
v = karaoke.session(sid2)['ai']
assert v['status'] == 'error' and '멈췄' in v['error'], v

# ---- 폴더 녹음은 안 됨 · 지우면 AI 파일도 지움
sid3 = make_session(500, [(0, '')], kind='folder')
assert 'ai' not in karaoke.session(sid3)
try:
    karaoke.act({'name': 't', 'id': 1}, {'action': 'ai-start', 'id': sid3})
    raise AssertionError('거절해야 함')
except karaoke.KaraokeError:
    pass
karaoke.act({'name': 't', 'id': 1}, {'action': 'delete', 'id': sid2})
assert not os.path.exists(karaoke_ai.ai_path(sid2))

# ---- 소리로 나누지 못한 녹음은 준비되자마자 저절로 듣고 빼기·나누기까지 적용 (제목은 짐작으로만 보여 줌) · 다른 녹음을 듣는 중이면 기다렸다가 차례로
karaoke_ai._search.update(on=True, until=0)
s_auto = make_session(310, [(0, '')])
s_manual = make_session(320, [(0, '')])
karaoke_ai._running.add(999999)                 # 다른 녹음을 듣는 중
karaoke_ai.auto_start(s_auto)
assert karaoke_ai._waiting == [s_auto] and not os.path.exists(karaoke_ai.ai_path(s_auto)), karaoke_ai._waiting
karaoke_ai._running.discard(999999)
karaoke_ai._running.add(s_manual)
karaoke_ai._write(s_manual, {'status': 'running', 'duration': 320, 'chunks': {}, 'done': 0, 'total': 1})
karaoke_ai._run(s_manual)                       # 직접 누른 것은 끝나도 적용하지 않음 → 끝나면 기다리던 녹음 차례
wait_done(s_auto)
assert karaoke_ai._waiting == []
d = karaoke.session(s_auto)
assert [(c['start'], c['end']) for c in d['cuts']] == [(0.0, 28.5), (271.5, 310.0)], d['cuts']
assert [g['title'] for g in d['items']] == [''] and [t['title'] for t in d['ai']['titles']] == ['좋니'], d
assert d['ai']['status'] == 'done' and d['ai']['cuts'] == [] and 'auto' not in karaoke_ai._read(s_auto), d['ai']
d = karaoke.session(s_manual)
assert d['cuts'] == [] and d['ai']['cuts'] and [g['title'] for g in d['items']] == [''], d
# 저절로 듣다 실패해 다시 누르면 이어 듣고, 끝나면 역시 적용
s_retry = make_session(330, [(0, '')])
karaoke_ai._write(s_retry, {'status': 'error', 'duration': 330, 'chunks': {}, 'done': 0, 'total': 1, 'auto': True})
karaoke.act({'name': 't', 'id': 1}, {'action': 'ai-start', 'id': s_retry})
wait_done(s_retry)
assert len(karaoke.session(s_retry)['cuts']) == 2
# ---- 소리로 나눈 녹음(karaoke_auto): 모르는 곡의 제목만 묻고 답은 넣지 않음. 듣는 중이면 기다리고, 멈췄으면 이어서
s_new = make_session(330, [(0, '아는 곡'), (150, '')])
cut_new = [{'start': 0.0, 'end': 28.5, 'label': '노래 시작 전'}]
with storage._db() as conn, conn:
    karaoke._add_cut(conn, s_new, 0.0, 28.5, '노래 시작 전')
    items = karaoke._songs(conn, s_new, 330)
    cuts_new = karaoke._cuts(conn, s_new)
title_replies[150.0] = {'lyrics': '모르는 노래', 'candidates': [{'title': '새 노래', 'artist': '가수', 'sure': 'high'}]}
n_asked, n_titled = len(asked), len(titled)
karaoke_ai._running.add(999999)
karaoke_ai.ask_new(s_new, items, cuts_new, [1])
assert karaoke_ai._waiting == [s_new] and karaoke.session(s_new)['ai']['status'] == 'running', karaoke.session(s_new)['ai']
karaoke_ai._run(999999, True)                   # 듣던 것이 끝나면(여기서는 없는 녹음이라 바로 실패) 차례가 옴
wait_done(s_new)
d = karaoke.session(s_new)
assert len(asked) == n_asked and len(titled) == n_titled + 1 and titled[-1][0] == 150.0, titled   # 모르는 곡 하나만 물음
assert [g['title'] for g in d['items']] == ['아는 곡', ''] and d['ai']['status'] == 'done', d
assert [(t['n'], t['title']) for t in d['ai']['titles']] == [(2, '새 노래')] and d['ai']['cuts'] == [] and d['ai']['splits'] == [], d['ai']
data = karaoke_ai._read(s_new)
data.update(status='running')
data['titles'].pop('1')
karaoke_ai._write(s_new, data)
assert karaoke.session(s_new)['ai']['status'] == 'error'    # 서버가 다시 켜져 멈춤 → 다시 누르면 남은 곡만
karaoke.act({'name': 't', 'id': 1}, {'action': 'ai-start', 'id': s_new})
wait_done(s_new)
assert len(asked) == n_asked and len(titled) == n_titled + 2 and karaoke.session(s_new)['ai']['titles'][0]['title'] == '새 노래'
# 끄면 저절로 듣지 않음
karaoke_ai.AUTO = False
s_off = make_session(340, [(0, '')])
karaoke_ai.auto_start(s_off)
assert not os.path.exists(karaoke_ai.ai_path(s_off))
karaoke_ai.AUTO = True

# ---- 키가 없으면 화면에 안 보이고 시작도 거절
gemini.GEMINI_API_KEY = ''
assert karaoke.session(sid)['ai'] is None
try:
    karaoke.act({'name': 't', 'id': 1}, {'action': 'ai-start', 'id': sid, 'again': True})
    raise AssertionError('거절해야 함')
except karaoke.KaraokeError as e:
    assert 'Gemini' in str(e)

print('OK test_karaoke_ai')
