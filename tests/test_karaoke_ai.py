"""노래 녹음 AI 정리 (karaoke_ai.py): 조각 나누기·시간 읽기·조각 답 합치기·제안(빼기·나누기·제목)·적용(하나·모두)·
한도(429)에 걸리면 받은 조각은 남기고 다시 누르면 남은 조각부터·폴더 녹음·키 없음. Gemini와 ffmpeg는 가짜 (인터넷 안 씀)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import tempfile
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', GEMINI_API_KEY='test-key', GEMINI_MODEL='gemini-test-flash')
import storage, karaoke, karaoke_ai, gemini

storage.init_db()
os.makedirs(karaoke.DIR, exist_ok=True)
karaoke._ffmpeg = lambda: '/bin/ffmpeg'          # 있는 것처럼 (실제로는 부르지 않음)
karaoke_ai.CHUNK_WAIT_SECONDS = 0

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


def fake_generate(prompt, schema, temperature=0.2, media=None, timeout=None):
    start = float(media[0][1].decode())
    assert media[0][0] == 'audio/aac' and timeout == karaoke_ai.ANSWER_TIMEOUT and '노래방' in prompt
    if limit_once['on'] and start == 1170:
        limit_once['on'] = False
        raise gemini.GeminiError('한도 초과 (429)')
    asked.append(start)
    return replies[int(start)], 'gemini-test-flash'


gemini.generate_json = fake_generate

v = karaoke.session(sid)['ai']
assert v == {'status': 'none'}, v

# 둘째 조각에서 한도 → 오류, 첫 조각 답은 남음
limit_once['on'] = True
karaoke_ai._running.add(sid)
karaoke_ai._write(sid, {'status': 'running', 'duration': 3000, 'chunks': {}, 'done': 0, 'total': 3})
karaoke_ai.run(sid)
karaoke_ai._running.discard(sid)
v = karaoke.session(sid)['ai']
assert v['status'] == 'error' and '한도' in v['error'] and v['done'] == 1 and asked == [0.0], (v, asked)

# 다시 누르면 남은 조각부터 (start는 스레드로: 끝날 때까지 기다림)
karaoke.act({'name': 't'}, {'action': 'ai-start', 'id': sid})
for _ in range(200):
    if sid not in karaoke_ai._running:
        break
    import time; time.sleep(0.02)
assert asked == [0.0, 1170.0, 2340.0], asked
data = karaoke.session(sid)
v = data['ai']
assert v['status'] == 'done' and v['songs'] == 3, v
# 빼기: 처음~28.5, 4:31.5~10:18.5, 14:01.5~40:58.5(2398.5), 44:01.5~끝
assert v['cuts'] == [{'start': 0.0, 'end': 28.5}, {'start': 271.5, 'end': 618.5}, {'start': 841.5, 'end': 2398.5}, {"start": 2641.5, "end": 3000.0}], v['cuts']
# 나누기: 둘째 곡(618.5)은 600에 이미 경계가 있어 빼고, 셋째 곡(2398.5)만 (제목 같이)
assert v['splits'] == [{'at': 2398.5, 'title': '밤양갱'}], v['splits']
# 제목: 첫 곡 '좋니' (둘째 곡은 제목을 모름)
assert v['titles'] == [{'song': data['items'][0]['id'], 'n': 1, 'title': '좋니'}], v['titles']

# ---- 하나 적용: 첫 빼기 → 나머지 제안에서 빠짐
data = karaoke.act({'name': 't'}, {'action': 'ai-apply', 'id': sid, 'kind': 'cuts', 'i': 0})
assert [(c['start'], c['end'], c['label']) for c in data['cuts']] == [(0.0, 28.5, karaoke_ai.LABEL)]
assert len(data['ai']['cuts']) == 3
# 이미 빼낸 구간과 일부 겹치면 남은 부분만 제안
karaoke.act({'name': 't'}, {'action': 'cut-add', 'id': sid, 'start': 300, 'end': 400})
v = karaoke.session(sid)['ai']
assert v['cuts'][0] == {'start': 271.5, 'end': 300.0} and v['cuts'][1] == {'start': 400.0, 'end': 618.5}, v['cuts']
# 바뀐 번호로 오면 거절
try:
    karaoke.act({'name': 't'}, {'action': 'ai-apply', 'id': sid, 'kind': 'splits', 'i': 5})
    raise AssertionError('거절해야 함')
except karaoke.KaraokeError:
    pass

# ---- 모두 적용: 빼기·나누기·제목 → 제안 없음
data = karaoke.act({'name': 't'}, {'action': 'ai-apply', 'id': sid})
assert [g['start'] for g in data['items']] == [0, 600, 2398.5] and [g['title'] for g in data['items']] == ['좋니', '', '밤양갱'], data['items']
assert data['ai']['status'] == 'done' and not data['ai']['cuts'] and not data['ai']['splits'] and not data['ai']['titles'], data['ai']
# 남은 노래 길이 = 세 곡 (여유 포함)
assert round(sum(g['length'] for g in data['items']), 1) == round((271.5 - 28.5) + (841.5 - 618.5) + (2641.5 - 2398.5), 1), data['items']
# 사람이 쓴 제목은 AI가 덮지 않음
karaoke.act({'name': 't'}, {'action': 'song-title', 'song': data['items'][0]['id'], 'title': '내 제목'})
assert karaoke.session(sid)['items'][0]['title'] == '내 제목' and not karaoke.session(sid)['ai']['titles']

# ---- 서버가 다시 켜져 '듣는 중'인 채 멈춘 것은 오류로 보임
sid2 = make_session(500, [(0, '')])
karaoke_ai._write(sid2, {'status': 'running', 'duration': 500, 'chunks': {}, 'done': 0, 'total': 1})
v = karaoke.session(sid2)['ai']
assert v['status'] == 'error' and '멈췄' in v['error'], v

# ---- 폴더 녹음은 안 됨 · 지우면 AI 파일도 지움
sid3 = make_session(500, [(0, '')], kind='folder')
assert 'ai' not in karaoke.session(sid3)
try:
    karaoke.act({'name': 't'}, {'action': 'ai-start', 'id': sid3})
    raise AssertionError('거절해야 함')
except karaoke.KaraokeError:
    pass
karaoke.act({'name': 't'}, {'action': 'delete', 'id': sid2})
assert not os.path.exists(karaoke_ai.ai_path(sid2))

# ---- 키가 없으면 화면에 안 보이고 시작도 거절
gemini.GEMINI_API_KEY = ''
assert karaoke.session(sid)['ai'] is None
try:
    karaoke.act({'name': 't'}, {'action': 'ai-start', 'id': sid, 'again': True})
    raise AssertionError('거절해야 함')
except karaoke.KaraokeError as e:
    assert 'Gemini' in str(e)

print('OK test_karaoke_ai')
