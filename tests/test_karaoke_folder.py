"""노래 녹음 × NAS music/녹음 폴더 (karaoke.py scan·export): 폴더의 '날짜 제목' 파일을 날짜별 녹음으로 묶어 보이고 곡 파일로 재생,
제목을 고치면 파일 이름도, 곡 나누기·빼기·지우기는 막음, 즐겨찾기는 다시 훑어도 그대로, 없어진 파일은 빠짐.
앱으로 녹음한 것은 곡마다 '날짜 제목.m4a'를 폴더에 만들고(export) 고치면 다시·없어진 곡은 지움, 이 파일들은 폴더 녹음으로 다시 묶지 않음.
이 PC에는 ffmpeg가 없어 길이·파형·자르기는 가짜로"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import tempfile, threading, socket, json, time, urllib.request, urllib.error
MUSIC = tempfile.mkdtemp()
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', ADMIN_PASSWORD='Secr3t!', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범',
                  KARAOKE_MUSIC_DIR=MUSIC)
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, ledger, karaoke

# ---- ffmpeg 대신: 길이 = 파일 크기/1000초, 파형 = 길이만큼 50, 자르기 = 조각 목록을 글로 씀
karaoke._ffmpeg = lambda: 'ffmpeg'
karaoke._probe_duration = lambda ffmpeg, path: os.path.getsize(path) / 1000
karaoke.compute_peaks = lambda ffmpeg, path: [50] * int(os.path.getsize(path) / 1000 / 0.5)
cuts_made = []


def fake_cut(ffmpeg, src, parts, dst):
    cuts_made.append((os.path.basename(dst), [tuple(p) for p in parts]))
    with open(dst, 'w', encoding='utf-8') as f:
        f.write(json.dumps(parts))


karaoke._cut_file = fake_cut
queued = []
karaoke._queue_work = lambda num, kind='process': queued.append((kind, num))   # 뒤에서 할 일은 시험이 직접

storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{port}'


def call(path, body=None, cookie='', raw=None, headers=None):
    data = raw if raw is not None else json.dumps(body).encode() if body is not None else None
    h = {'Content-Type': 'application/json', 'Cookie': cookie, **(headers or {})}
    r = urllib.request.Request(BASE + path, data=data, method='POST' if data is not None else 'GET', headers=h)
    try:
        with urllib.request.urlopen(r) as res:
            out = res.read()
            return res.status, (json.loads(out) if res.headers.get('Content-Type', '').startswith('application/json') else out)
    except urllib.error.HTTPError as e:
        out = e.read()
        try:
            return e.code, json.loads(out)
        except ValueError:
            return e.code, out


def login(name, password):
    r = urllib.request.Request(BASE + '/api/ledger/session', data=json.dumps({'action': 'login', 'name': name, 'password': password}).encode(),
                               method='POST', headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(r) as res:
        return (res.headers.get('Set-Cookie') or '').split(';')[0]


from common import owner_login
owner_login()   # 원래 관리자 비밀번호를 정함 (관리자 암호는 없어요)
admin = login('임기범', 'Secr3t!')
act = lambda **kw: call('/api/ledger/karaoke', kw, admin)


def put(name, seconds, mtime):
    p = os.path.join(MUSIC, name)
    with open(p, 'wb') as f:
        f.write(b'x' * int(seconds * 1000))
    os.utime(p, (mtime, mtime))
    return p


t0 = time.mktime(time.strptime('2026-10-06 21:28', '%Y-%m-%d %H:%M'))
put('2026-10-06 거짓말1.m4a', 30, t0)
put('2026-10-06 rain.m4a', 40, t0 + 900)
put('2026-10-06 jsbar.m4a', 20, t0 + 600)           # 시각 순서: 거짓말1 → jsbar → rain
put('2026-09-28 심.m4a', 25, t0 - 8 * 86400)
put('음성 메모.m4a', 10, time.mktime(time.strptime('2026-08-14 19:41', '%Y-%m-%d %H:%M')))   # 날짜 없는 이름 → 파일 시각의 날짜
put('notes.txt', 1, t0)
put('.숨김.m4a', 5, t0)
os.makedirs(os.path.join(MUSIC, '@eaDir'))

# ---- 훑기: 날짜별 녹음, 곡은 시각 순서, 곡 길이·시작은 이어서
karaoke.scan()
st = call('/api/ledger/karaoke', cookie=admin)[1]
folders = [(x['started_at'], x['kind'], x['songs'], x['duration']) for x in st['sessions']]
assert folders == [('2026-10-06 21:28', 'folder', 3, 90), ('2026-09-28 21:28', 'folder', 1, 25), ('2026-08-14 19:41', 'folder', 1, 10)], folders
sid = st['sessions'][0]['id']
s = call(f'/api/ledger/karaoke/session?id={sid}', cookie=admin)[1]
assert s['session']['kind'] == 'folder'
assert [(i['n'], i['title'], i['start'], i['end'], i['length']) for i in s['items']] == [(1, '거짓말1', 0, 30, 30), (2, 'jsbar', 30, 50, 20), (3, 'rain', 50, 90, 40)], s['items']
ids = [i['id'] for i in s['items']]
assert s['items'][0]['src'] == f'/api/ledger/karaoke/file/{ids[0]}'
assert sorted(k for k, _ in queued) == ['peaks'] * 5
# 곡 파일 재생 (Range 되게), 관리자만
st_, body = call(f'/api/ledger/karaoke/file/{ids[1]}', cookie=admin)
assert st_ == 200 and len(body) == 20000
st_, body = call(f'/api/ledger/karaoke/file/{ids[1]}', cookie=admin, headers={'Range': 'bytes=0-9'})
assert st_ == 206 and body == b'x' * 10
assert call(f'/api/ledger/karaoke/file/{ids[1]}')[0] == 401
assert call('/api/ledger/karaoke/file/99999', cookie=admin)[0] == 404
# 파형: 곡마다 계산한 것을 이어 붙임 (아직 없는 곡은 0)
karaoke.song_peaks(ids[0]); karaoke.song_peaks(ids[2])
p = call(f'/api/ledger/karaoke/peaks?id={sid}', cookie=admin)[1]['peaks']
assert len(p) == 180 and p[:60] == [50] * 60 and p[60:100] == [0] * 40 and p[100:] == [50] * 80

# ---- 제목을 고치면 파일 이름도, 빈 제목·같은 이름은 거절, 즐겨찾기는 다시 훑어도 그대로
st_, s = act(action='song-title', song=ids[2], title='레인')
assert st_ == 200 and s['items'][2]['title'] == '레인' and os.path.exists(os.path.join(MUSIC, '2026-10-06 레인.m4a')) and not os.path.exists(os.path.join(MUSIC, '2026-10-06 rain.m4a'))
assert act(action='song-title', song=ids[2], title='')[0] == 400
assert act(action='song-title', song=ids[2], title='jsbar')[1]['message'] == '❌ 같은 이름의 파일이 이미 있어요.'
assert act(action='song-fav', song=ids[2], on=True)[0] == 200
assert act(action='rename', id=sid, title='회식')[1]['session']['title'] == '회식'
karaoke.scan()
s = call(f'/api/ledger/karaoke/session?id={sid}', cookie=admin)[1]
assert [(i['id'], i['title'], i['favorite']) for i in s['items']] == [(ids[0], '거짓말1', False), (ids[1], 'jsbar', False), (ids[2], '레인', True)]
assert s['session']['title'] == '회식'
# 곡 나누기·빼기·지우기·전체 내려받기는 막음
for kw in [dict(action='split', id=sid, at=10), dict(action='cut-add', id=sid, start=1, end=5), dict(action='song-start', song=ids[1], start=33),
           dict(action='merge', song=ids[1]), dict(action='song-remove', song=ids[1]), dict(action='restore', id=sid, items=[{'id': ids[0], 'start': 0}], cuts=[])]:
    st_, b = act(**kw)
    assert st_ == 400 and '폴더' in b['message'], (kw, b)
st_, b = act(action='delete', id=sid)
assert st_ == 400 and 'music/녹음' in b['message'] and os.path.exists(os.path.join(MUSIC, '2026-10-06 jsbar.m4a'))
assert act(action='link', id=sid)[0] == 400
st_, b = act(action='link', song=ids[1])                       # 곡은 파일 그대로 내려받기
assert st_ == 200
st_, body = call(b['url'])
assert st_ == 200 and len(body) == 20000

# ---- 파일이 없어지면 곡이 빠지고, 날짜의 파일이 모두 없어지면 녹음도
os.remove(os.path.join(MUSIC, '2026-10-06 jsbar.m4a'))
os.remove(os.path.join(MUSIC, '2026-09-28 심.m4a'))
karaoke.scan()
st = call('/api/ledger/karaoke', cookie=admin)[1]
assert [(x['started_at'], x['songs'], x['duration']) for x in st['sessions']] == [('2026-10-06 21:28', 2, 70), ('2026-08-14 19:41', 1, 10)]
s = call(f'/api/ledger/karaoke/session?id={sid}', cookie=admin)[1]
assert [(i['title'], i['start']) for i in s['items']] == [('거짓말1', 0), ('레인', 30)]
# 최근에 부른 곡 칩에도 폴더 곡 제목
assert set(s['recent']) >= {'거짓말1', '레인'}

# ==========================================
# 앱 녹음 → 폴더에 곡마다 파일 (export)
# ==========================================
CL = 'rec-20261203-2104-ab12'
act(action='begin', client=CL, started_at='2026-12-03 21:04:31')
call(f'/api/ledger/karaoke-upload?client={CL}&offset=0', cookie=admin, raw=b'a' * 1000, headers={'Content-Type': 'application/octet-stream'})
st_, b = act(action='finish', client=CL, size=1000, duration=64, songs=[{'at': 0, 'title': '밤양갱'}, {'at': 12, 'title': ''}, {'at': 30.2, 'title': 'Hype Boy'}])
app_sid = b['id']
assert ('process', app_sid) in queued
with storage._db() as conn, conn:
    conn.execute("UPDATE karaoke_sessions SET status = 'ready' WHERE id = ?", (app_sid,))
karaoke.export(app_sid)
names = lambda: sorted(n for n in os.listdir(MUSIC) if n.startswith('2026-12-03'))
assert names() == sorted(['2026-12-03 Hype Boy.m4a', '2026-12-03 밤양갱.m4a', '2026-12-03 노래 210412.m4a']), names()   # 제목 없는 곡은 '노래 시작 시각'
assert sorted(cuts_made) == sorted([('2026-12-03 밤양갱.m4a', [(0, 12)]), ('2026-12-03 노래 210412.m4a', [(12, 30.2)]), ('2026-12-03 Hype Boy.m4a', [(30.2, 64)])]), cuts_made
# 다시 해도 바뀐 것이 없으면 그대로
cuts_made.clear(); karaoke.export(app_sid)
assert cuts_made == []
# 앱이 만든 곡 파일은 폴더 녹음으로 다시 묶지 않음
karaoke.scan()
assert [x['kind'] for x in call('/api/ledger/karaoke', cookie=admin)[1]['sessions']] == ['app', 'folder', 'folder']
# 고치면 다시: 제목 → 이름 바뀜(옛 파일 지움), 빼낸 구간 → 같은 이름으로 다시, 곡 빼기 → 그 파일 지움
queued.clear()
app_ids = [i['id'] for i in karaoke.session(app_sid)['items']]
act(action='song-title', song=app_ids[1], title='좋은 날')
assert ('export', app_sid) in queued
karaoke.export(app_sid)
assert names() == sorted(['2026-12-03 Hype Boy.m4a', '2026-12-03 밤양갱.m4a', '2026-12-03 좋은 날.m4a']), names()
cuts_made.clear()
act(action='cut-add', id=app_sid, start=40, end=50); karaoke.export(app_sid)
assert cuts_made == [('2026-12-03 Hype Boy.m4a', [(30.2, 40), (50, 64)])], cuts_made
act(action='song-remove', song=app_ids[1]); karaoke.export(app_sid)
assert names() == sorted(['2026-12-03 Hype Boy.m4a', '2026-12-03 밤양갱.m4a']), names()
# 폴더에 같은 이름의 다른 파일이 있으면 (2)
put('2026-12-03 앵콜.m4a', 5, t0)
act(action='song-title', song=app_ids[2], title='앵콜'); karaoke.export(app_sid)
assert names() == sorted(['2026-12-03 밤양갱.m4a', '2026-12-03 앵콜.m4a', '2026-12-03 앵콜 (2).m4a']), names()
assert open(os.path.join(MUSIC, '2026-12-03 앵콜.m4a'), 'rb').read() == b'x' * 5000     # 원래 있던 파일은 그대로
# 녹음을 지우면 폴더의 곡 파일도
act(action='delete', id=app_sid); karaoke.export(app_sid)
assert names() == ['2026-12-03 앵콜.m4a'], names()
with storage._db() as conn:
    assert conn.execute("SELECT COUNT(*) FROM karaoke_exports").fetchone()[0] == 0
print('노래 녹음 폴더 통과')
