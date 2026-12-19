"""노래 녹음 API (karaoke.py, /api/ledger/karaoke): 가계부 관리자만. 휴대폰이 조각조각 올리기(이어 올리기·자리 틀림 409)
→ finish(곡 경계 정리) → 뒤에서 준비(ffmpeg가 없으면 .aac 그대로) → 목록·곡·파일(Range)·제목·즐겨찾기·경계 옮기기·나누기·합치기
→ 10분 열쇠 주소 → 지우기 · 오래된 올리다 만 녹음 정리"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import tempfile, threading, socket, json, time, urllib.request, urllib.error, urllib.parse
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', ADMIN_PASSWORD='Secr3t!', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, ledger, karaoke

karaoke._ffmpeg = lambda: None   # 이 시험은 ffmpeg 없이 (있으면 m4a·파형까지는 NAS에서 확인)
storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{port}'


def call(path, body=None, cookie='', raw=None, headers=None):
    data = raw if raw is not None else json.dumps(body).encode() if body is not None else None
    h = {'Content-Type': 'application/octet-stream' if raw is not None else 'application/json', 'Cookie': cookie, **(headers or {})}
    r = urllib.request.Request(BASE + path, data=data, method='POST' if data is not None else 'GET', headers=h)
    try:
        with urllib.request.urlopen(r) as res:
            out = res.read()
            return res.status, (json.loads(out) if res.headers.get('Content-Type', '').startswith('application/json') else out), res.headers
    except urllib.error.HTTPError as e:
        out = e.read()
        try:
            return e.code, json.loads(out), e.headers
        except ValueError:
            return e.code, out, e.headers


def login(name, password):
    r = urllib.request.Request(BASE + '/api/ledger/session', data=json.dumps({'action': 'login', 'name': name, 'password': password}).encode(),
                               method='POST', headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(r) as res:
        return (res.headers.get('Set-Cookie') or '').split(';')[0]


# ---- 로그인 없으면 401, 관리자가 아니면 403, 페이지는 열림
assert call('/api/ledger/karaoke')[0] == 401 and call('/api/ledger/karaoke', {'action': 'begin'})[0] == 401
with urllib.request.urlopen(BASE + '/karaoke/') as res:
    assert res.status == 200 and '노래' in res.read().decode()
from common import owner_login
owner_login()   # 원래 관리자 비밀번호를 정함 (관리자 암호는 없어요)
admin = login('임기범', 'Secr3t!')
ledger.signup('예예', 'pw1234')
ledger.approve(next(p['id'] for p in ledger.people()['pending'] if p['name'] == '예예'))
yeye = login('예예', 'pw1234')
assert call('/api/ledger/karaoke', cookie=yeye)[0] == 403
assert call('/api/ledger/karaoke', {'action': 'begin'}, yeye)[0] == 403
assert call('/api/ledger/karaoke-upload?client=abcdefgh1&offset=0', cookie=yeye, raw=b'x')[0] == 403
st, data, _ = call('/api/ledger/karaoke', cookie=admin)
assert st == 200 and data['sessions'] == [] and data['favorites'] == [], data

# ---- 올리기: begin → 조각 → 끊김 뒤 이어서 → 자리 틀림은 409와 받은 수
audio = bytes(range(256)) * 4000      # 1,024,000바이트 (가짜 녹음)
CL = 'rec-20261203-2104'
assert call('/api/ledger/karaoke', {'action': 'begin', 'client': 'bad id!', 'started_at': '2026-12-03 21:04'}, admin)[0] == 400
assert call('/api/ledger/karaoke', {'action': 'begin', 'client': CL, 'started_at': '어제'}, admin)[0] == 400
st, b, _ = call('/api/ledger/karaoke', {'action': 'begin', 'client': CL, 'started_at': '2026-12-03 21:04:31', 'title': '  코인노래방   홍대 '}, admin)
assert st == 200 and b['received'] == 0 and b['status'] == 'uploading', b
sid = b['id']
st, b, _ = call(f'/api/ledger/karaoke-upload?client={CL}&offset=0', cookie=admin, raw=audio[:400000])
assert st == 200 and b['received'] == 400000, b
st, b, _ = call(f'/api/ledger/karaoke-upload?client={CL}&offset=0', cookie=admin, raw=audio[:1000])   # 같은 조각을 다시 (답을 못 받았던 것)
assert st == 409 and b['received'] == 400000, b
# 다시 begin하면 같은 녹음, 받은 수부터
st, b, _ = call('/api/ledger/karaoke', {'action': 'begin', 'client': CL, 'started_at': '2026-12-03 21:04'}, admin)
assert b['id'] == sid and b['received'] == 400000
# 다 받기 전 finish는 거절, 올리는 중인 녹음은 목록에 없음
assert call('/api/ledger/karaoke', {'action': 'finish', 'client': CL, 'size': len(audio), 'duration': 64}, admin)[0] == 400
assert call('/api/ledger/karaoke', cookie=admin)[1]['sessions'] == []
assert call(f'/api/ledger/karaoke/session?id={sid}', cookie=admin)[0] == 400
st, b, _ = call(f'/api/ledger/karaoke-upload?client={CL}&offset=400000', cookie=admin, raw=audio[400000:])
assert st == 200 and b['received'] == len(audio)
# 곡 경계: 순서 섞임·너무 가까운 것·끝을 넘는 것 정리, 첫 곡은 0초
songs = [{'at': 30.2, 'title': 'Hype Boy'}, {'at': 0.4, 'title': '밤양갱'}, {'at': 30.6, 'title': ''}, {'at': 12, 'title': ''}, {'at': 63.5, 'title': '끝'}]
st, b, _ = call('/api/ledger/karaoke', {'action': 'finish', 'client': CL, 'size': len(audio), 'duration': 64, 'songs': songs}, admin)
assert st == 200 and b['id'] == sid, b
# 답을 못 받은 휴대폰이 다시 보내도 괜찮음
assert call('/api/ledger/karaoke', {'action': 'finish', 'client': CL, 'size': len(audio), 'duration': 64, 'songs': songs}, admin)[0] == 200
for _ in range(50):
    if storage and call(f'/api/ledger/karaoke/session?id={sid}', cookie=admin)[1]['session']['status'] == 'ready':
        break
    time.sleep(.1)
st, s, _ = call(f'/api/ledger/karaoke/session?id={sid}', cookie=admin)
assert st == 200 and s['session']['status'] == 'ready' and s['session']['ext'] == 'aac' and s['session']['title'] == '코인노래방 홍대', s
assert s['session']['started_at'] == '2026-12-03 21:04' and s['session']['duration'] == 64 and s['session']['size'] == len(audio)
assert [(i['n'], i['start'], i['end'], i['title']) for i in s['items']] == [(1, 0, 12, '밤양갱'), (2, 12, 30.2, ''), (3, 30.2, 64, 'Hype Boy')], s['items']
assert not os.path.exists(karaoke.part_path(CL)) and os.path.isfile(karaoke.audio_path(sid, 'aac'))
lst = call('/api/ledger/karaoke', cookie=admin)[1]
assert [(x['id'], x['songs'], x['favorites']) for x in lst['sessions']] == [(sid, 3, 0)] and lst['ffmpeg'] is False
# 목록 줄의 곡 칩: 녹음 안 모든 곡을 부른 순서대로 (제목 없는 곡은 '')
assert [(t['id'], t['t'], t['f']) for t in lst['sessions'][0]['titles']] == [(i['id'], i['title'], False) for i in s['items']], lst['sessions'][0]
assert call(f'/api/ledger/karaoke/peaks?id={sid}', cookie=admin)[1] == {'step': 0.5, 'peaks': []}

# ---- 파일: 전체·Range, 관리자만
st, body, h = call(f'/api/ledger/karaoke/audio/{sid}', cookie=admin)
assert st == 200 and body == audio and h['Content-Type'] == 'audio/aac' and h['Accept-Ranges'] == 'bytes'
st, body, h = call(f'/api/ledger/karaoke/audio/{sid}', cookie=admin, headers={'Range': 'bytes=1000-1999'})
assert st == 206 and body == audio[1000:2000] and h['Content-Range'] == f'bytes 1000-1999/{len(audio)}'
assert call(f'/api/ledger/karaoke/audio/{sid}', cookie=yeye)[0] == 403
assert call('/api/ledger/karaoke/audio/999', cookie=admin)[0] == 404

# ---- 고치기: 녹음 이름 · 곡 제목 · 즐겨찾기 · 경계 옮기기 · 나누기 · 합치기
ids = [i['id'] for i in s['items']]
act = lambda **kw: call('/api/ledger/karaoke', kw, admin)
st, s, _ = act(action='rename', id=sid, title='회식 2차')
assert st == 200 and s['session']['title'] == '회식 2차'
st, s, _ = act(action='song-title', song=ids[1], title='  좋은   날 ')
assert s['items'][1]['title'] == '좋은 날'
st, s, _ = act(action='song-fav', song=ids[2], on=True)
assert s['items'][2]['favorite'] is True
fav = call('/api/ledger/karaoke', cookie=admin)[1]['favorites']
assert [(f['id'], f['n'], f['title'], f['start'], f['end'], f['session_title']) for f in fav] == [(ids[2], 3, 'Hype Boy', 30.2, 64, '회식 2차')], fav
assert call('/api/ledger/karaoke', cookie=admin)[1]['sessions'][0]['favorites'] == 1
assert act(action='song-start', song=ids[0], start=3)[0] == 400                 # 첫 곡은 못 옮김
assert act(action='song-start', song=ids[1], start=30)[0] == 400                # 다음 곡 경계에 너무 가까움
st, s, _ = act(action='song-start', song=ids[1], start=14.5)
assert [i['start'] for i in s['items']] == [0, 14.5, 30.2] and s['items'][0]['end'] == 14.5
assert act(action='split', id=sid, at=14.9)[0] == 400                           # 경계와 너무 가까움
st, s, _ = act(action='split', id=sid, at=45)
assert [(i['n'], i['start'], i['title']) for i in s['items']] == [(1, 0, '밤양갱'), (2, 14.5, '좋은 날'), (3, 30.2, 'Hype Boy'), (4, 45, '')]
new_id = s['items'][3]['id']
st, s, _ = act(action='song-title', song=new_id, title='앵콜')
st, s, _ = act(action='merge', song=new_id)                                    # 앞 곡에 제목이 있으니 앞 곡 제목
assert [(i['start'], i['end'], i['title'], i['favorite']) for i in s['items']][2] == (30.2, 64, 'Hype Boy', True)
assert act(action='merge', song=ids[0])[0] == 400
st, s, _ = act(action='song-title', song=ids[1], title='')
st, s, _ = act(action='merge', song=ids[1])                                     # 경계를 없애도 첫 곡 제목은 그대로
assert [(i['n'], i['start'], i['title']) for i in s['items']] == [(1, 0, '밤양갱'), (2, 30.2, 'Hype Boy')]
assert act(action='song-title', song=99999, title='x')[0] == 400 and act(action='nope', song=ids[0])[0] == 400

# ---- 빼낸 구간: 곡 길이에서 빠짐, 겹치면 하나로, 고치기·되살리기, 곡 전체 빼기, 되돌리기(restore)
st, s, _ = act(action='cut-add', id=sid, start=10, end=20, label='잡담')
assert st == 200 and [(c['start'], c['end'], c['label']) for c in s['cuts']] == [(10, 20, '잡담')], s
assert [(i['start'], i['end'], i['length']) for i in s['items']] == [(0, 30.2, 20.2), (30.2, 64, 33.8)]
assert s['session']['cut'] == 10
st, s, _ = act(action='cut-add', id=sid, start=18, end=25)                      # 겹침 → 10~25 하나로, 이름은 있던 것
assert [(c['start'], c['end'], c['label']) for c in s['cuts']] == [(10, 25, '잡담')]
cut_id = s['cuts'][0]['id']
assert act(action='cut-add', id=sid, start=5, end=5.2)[0] == 400               # 너무 짧음
st, s, _ = act(action='cut-update', cut=cut_id, start=12, end=22, label='마이크 테스트')
assert [(c['start'], c['end'], c['label']) for c in s['cuts']] == [(12, 22, '마이크 테스트')]
assert call('/api/ledger/karaoke', cookie=admin)[1]['sessions'][0]['cut'] == 10
assert call('/api/ledger/karaoke', cookie=admin)[1]['favorites'][0]['length'] == 33.8
before = {'items': [{'id': i['id'], 'start': i['start'], 'title': i['title'], 'favorite': i['favorite']} for i in s['items']],
          'cuts': [{'start': c['start'], 'end': c['end'], 'label': c['label']} for c in s['cuts']]}
st, s, _ = act(action='cut-remove', cut=s['cuts'][0]['id'])                    # 되살리기
assert s['cuts'] == [] and s['session']['cut'] == 0
st, s, _ = act(action='split', id=sid, at=50)
st, s, _ = act(action='song-title', song=s['items'][2]['id'], title='앵콜')
st, s, _ = act(action='song-remove', song=s['items'][1]['id'])                 # 가운데 곡 빼기: 30.2~50 빼고 경계 없앰
assert [(i['start'], i['end'], i['title'], i['length']) for i in s['items']] == [(0, 50, '밤양갱', 30.2), (50, 64, '앵콜', 14)], s['items']
assert [(c['start'], c['end']) for c in s['cuts']] == [(30.2, 50)]
first = s['items'][0]['id']
st, s, _ = act(action='song-remove', song=first)                               # 첫 곡 빼기: 다음 곡이 첫 곡 자리로
assert [(i['id'], i['start'], i['title']) for i in s['items']] == [(first, 0, '앵콜')] and [(c['start'], c['end']) for c in s['cuts']] == [(0, 50)]
assert act(action='song-remove', song=first)[0] == 400                         # 하나뿐
st, s, _ = act(action='restore', id=sid, **before)                             # 되돌리기: 고치기 전 그대로 (곡 번호도)
assert [(i['id'], i['start'], i['title'], i['favorite']) for i in s['items']] == [(b['id'], b['start'], b['title'], b['favorite']) for b in before['items']]
assert [(c['start'], c['end'], c['label']) for c in s['cuts']] == [(12, 22, '마이크 테스트')]
assert act(action='restore', id=sid, items=[], cuts=[])[0] == 400
assert s['recent'] == ['Hype Boy', '밤양갱'], s['recent']                        # 최근에 부른 곡 (최근 녹음·뒤 곡부터)
# 노래 찾기: 곡 제목·녹음 이름, 대소문자·띄어쓰기는 가리지 않음, 관리자만
st, f, _ = call('/api/ledger/karaoke/search?q=' + urllib.parse.quote('hypeb OY'), cookie=admin)
assert st == 200 and [g['title'] for g in f['songs']] == ['Hype Boy'] and f['sessions'] == [], f
st, f, _ = call('/api/ledger/karaoke/search?q=' + urllib.parse.quote('밤 양'), cookie=admin)
assert [(g['session_id'], g['n'], g['title'], g['length'], g['favorite']) for g in f['songs']] == [(sid, 1, '밤양갱', 20.2, False)]   # 길이는 뺀 구간 빼고, f
st, f, _ = call('/api/ledger/karaoke/search?q=' + urllib.parse.quote('회식'), cookie=admin)
assert [x['id'] for x in f['sessions']] == [sid] and f['sessions'][0]['songs'] >= 1, f
f = call('/api/ledger/karaoke/search?q=%20', cookie=admin)[1]
assert f['songs'] == [] and f['sessions'] == [] and f['q'] == '', f
assert call('/api/ledger/karaoke/search?q=zzz', cookie=admin)[1]['songs'] == []
assert call('/api/ledger/karaoke/search?q=a', cookie=yeye)[0] == 403
# 전체 랜덤 재생 후보: 준비된 녹음의 곡 (빼낸 구간을 뺀 길이 3초 넘는 것)
lst = call('/api/ledger/karaoke', cookie=admin)[1]
assert {(x['s'], x['t']) for x in lst['songs'] if x['s'] == sid} == {(sid, g['title']) for g in s['items']}, lst['songs']
assert all(set(x) == {'id', 's', 't', 'f'} for x in lst['songs'])
# 조용한 구간 추천: 위 10% 큰 소리의 1/5 아래로 20초 넘게 (앞뒤 1초 남김), 이미 뺀 곳과 겹치면 뺌
loud = [80] * 100
pk = {'step': 0.5, 'peaks': loud + [5] * 60 + loud + [2] * 30 + loud + [4] * 50}
assert karaoke.suggestions(pk, []) == [{'start': 51.0, 'end': 79.0}, {'start': 196.0, 'end': 219.0}], karaoke.suggestions(pk, [])
assert karaoke.suggestions(pk, [{'start': 60, 'end': 70}]) == [{'start': 196.0, 'end': 219.0}]
assert karaoke.segments(0, 10, [{'start': 2, 'end': 3}, {'start': 2.5, 'end': 4}, {'start': 9, 'end': 12}]) == [(0, 2), (4, 9)]

# ---- 열쇠 주소: 녹음 전체는 바로, 곡은 ffmpeg가 없으면 이유
st, b, _ = act(action='link', id=sid)
assert st == 200 and b['url'].startswith('/api/ledger/karaoke-dl/'), b
st, body, h = call(b['url'])                                                    # 쿠키 없이
assert st == 200 and body == audio and 'attachment' in h['Content-Disposition'] and '%ED%9A%8C%EC%8B%9D' in h['Content-Disposition'], h['Content-Disposition']
st, b2, _ = act(action='link', song=ids[2])
assert st == 400 and 'ffmpeg' in b2['message'], b2
assert call('/api/ledger/karaoke-dl/' + 'x' * 24)[0] == 410
key = b['url'].rsplit('/', 1)[1]
assert karaoke.link_target(key) == ('session', sid) and karaoke.link_target(key, time.time() + 601) is None
assert call('/api/ledger/karaoke', {'action': 'link', 'id': sid}, yeye)[0] == 403

# ---- 지우기: 파일·곡까지
st, b, _ = act(action='delete', id=sid)
assert st == 200 and b['sessions'] == [] and b['favorites'] == []
assert not os.path.exists(karaoke.audio_path(sid, 'aac'))
assert call(f'/api/ledger/karaoke/session?id={sid}', cookie=admin)[0] == 404   # 없는 녹음

# ---- 오래 아무것도 안 온 올리다 만 녹음은 정리
call('/api/ledger/karaoke', {'action': 'begin', 'client': 'old-upload-1', 'started_at': '2026-11-01 20:00'}, admin)
call('/api/ledger/karaoke-upload?client=old-upload-1&offset=0', cookie=admin, raw=b'abc')
call('/api/ledger/karaoke', {'action': 'begin', 'client': 'new-upload-1', 'started_at': '2026-12-03 20:00'}, admin)
with storage._db() as conn, conn:
    conn.execute("UPDATE karaoke_sessions SET updated_at = '2026-11-01 21:00:00' WHERE client_id = 'old-upload-1'")
karaoke.cleanup()
with storage._db() as conn:
    left = [r['client_id'] for r in conn.execute("SELECT client_id FROM karaoke_sessions")]
assert left == ['new-upload-1'] and not os.path.exists(karaoke.part_path('old-upload-1')), left

# ---- 파형 계산 (ffmpeg 출력 대신 가짜 표본)
import array, subprocess
class FakeProc:
    def __init__(self, data):
        import io
        self.stdout = io.BytesIO(data)
    def wait(self, timeout=None):
        return 0
samples = array.array('h', [100] * 2000 + [-2000] * 2000 + [500] * 1000).tobytes()
real_popen = subprocess.Popen
subprocess.Popen = lambda *a, **k: FakeProc(samples)
try:
    assert karaoke.compute_peaks('ffmpeg', 'x') == [5, 100, 25], karaoke.compute_peaks('ffmpeg', 'x')
finally:
    subprocess.Popen = real_popen
print('노래 녹음 API 통과')
