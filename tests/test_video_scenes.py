"""동영상 장면 그림·책갈피(video_scenes.py): 장 수·간격, 부탁 순서, (ffmpeg가 있으면) 실제로 만들어 붙이기·멈췄다 이어서·
못 만드는 영상·정리, 책갈피 넣기·겹침·빼기·그림, 주소(로그인·잘못된 요청)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
from common import TESTS_DIR
import tempfile, shutil, json, threading, socket, time, urllib.request, urllib.error, urllib.parse

FIX = os.environ.get('VIDEO_FIXTURES') or os.path.join(TESTS_DIR, 'fixtures', 'videos')
VIDEOS = tempfile.mkdtemp()
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', VIDEOS_DIR=VIDEOS)
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, videos, video_convert as vc, video_scenes as vs, video_worker, web_server

storage.init_db()
FFMPEG = shutil.which('ffmpeg')
for n in ('a.mp4', 'b.mp4', 'c.mp4', 'd.mp4'):
    shutil.copy(os.path.join(FIX, 's.mp4'), os.path.join(VIDEOS, n))
shutil.copy(os.path.join(FIX, 's.avi'), os.path.join(VIDEOS, 'e.avi'))
open(os.path.join(VIDEOS, 'broken.mp4'), 'wb').write(b'not a video' * 1000)
old = time.time() - 3600
for i, n in enumerate(('a.mp4', 'b.mp4', 'c.mp4', 'd.mp4', 'e.avi', 'broken.mp4')):
    os.utime(os.path.join(VIDEOS, n), (old - i, old - i))

# ---- 장 수·간격: 10초보다 촘촘하지 않게, 짧은 영상은 6장까지, 길어도 100장
assert vs.plan(0) == (0, 0) and vs.plan(None) == (0, 0)
assert vs.plan(0.5) == (1, 0.5) and vs.plan(4) == (4, 1.0) and vs.plan(40) == (6, 40 / 6)
assert vs.plan(600) == (60, 10.0) and vs.plan(1440) == (100, 14.4) and vs.plan(4 * 3600)[0] == 100

# ---- 부탁: 가장 나중에 부탁한 것부터, 다시 부탁하면 맨 앞으로
assert vs.next_want() is None
for p in ('a.mp4', 'b.mp4', 'a.mp4'):
    vs.want(p)
    time.sleep(.02)
assert vs.next_want() == 'a.mp4' and vs.wanted('b.mp4') and not vs.wanted('c.mp4')
vs.forget_want('a.mp4')
assert vs.next_want() == 'b.mp4'
vs.forget_want('b.mp4')

# ---- 새벽 차례: 즐겨찾기 → 보던 영상 → 최근에 들어온 것, 방금 들어온 영상은 미룸
videos.set_favorite('d.mp4', True)
videos.save_progress('c.mp4', 5, 40)
assert vs.missing() == ['d.mp4', 'c.mp4', 'a.mp4', 'b.mp4', 'e.avi', 'broken.mp4'], vs.missing()
assert vs.missing({'d.mp4'})[0] == 'c.mp4'
os.utime(os.path.join(VIDEOS, 'b.mp4'))
assert 'b.mp4' not in vs.missing()
os.utime(os.path.join(VIDEOS, 'b.mp4'), (old, old))

# ---- 새벽 만들기를 쉬는 때: 시간 밖, 누가 보는 중, 화면 변환 중
real_time = vc.auto_time
vc.auto_time = lambda now=None: True
assert video_worker.quiet_night()
vc.mark_playing()
assert not video_worker.quiet_night()
storage.set_meta(vc.PLAY_META, '0')
with storage._db() as conn, conn:
    conn.execute("INSERT INTO video_jobs(path, state, kind, created_at, updated_at) VALUES('x', 'running', 'transcode', '', '')")
assert vc.transcoding() and not video_worker.quiet_night()
with storage._db() as conn, conn:
    conn.execute("DELETE FROM video_jobs")
vc.auto_time = lambda now=None: False
assert not video_worker.quiet_night()
vc.auto_time = real_time

# ---- 책갈피: 앞에서부터, 바로 옆에는 겹쳐 넣지 않음, 빼기
first, added = vs.add_mark('a.mp4', 30.0)
assert added and vs.add_mark('a.mp4', 31.0) == (first, False)
second, added = vs.add_mark('a.mp4', 12.5)
assert added and [m['position'] for m in vs.marks('a.mp4')] == [12.5, 30.0] and vs.marks('b.mp4') == []
vs.MAX_MARKS = 2
assert vs.add_mark('a.mp4', 5.0) == (None, False)
vs.MAX_MARKS = 200

# ---- 주소
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
cookie = ''

def req(path, body=None, raw=False):
    r = urllib.request.Request(f'http://127.0.0.1:{port}{path}', data=json.dumps(body).encode() if body is not None else None,
                               headers={'Content-Type': 'application/json', 'Cookie': cookie})
    try:
        with urllib.request.urlopen(r) as res:
            data = res.read()
            return res.status, (data if raw else json.loads(data)), res.headers
    except urllib.error.HTTPError as e:
        data = e.read()
        return e.code, (data if raw or not data else json.loads(data)), e.headers

for p in ('/api/videos/scenes?p=a.mp4', '/api/videos/scene-sheet?p=a.mp4', '/api/videos/marks?p=a.mp4', f'/api/videos/mark-shot?id={first}'):
    assert req(p)[0] == 401, p
assert req('/api/videos/mark', {'action': 'add', 'path': 'a.mp4', 'position': 3})[0] == 401
cookie = 'board_session=' + common.owner_login()
code, body, _ = req('/api/videos/scenes?p=a.mp4')
assert code == 200 and body['state'] == 'none' and vs.next_want() is None, body
assert req('/api/videos/scenes?p=a.mp4&want=1')[1]['state'] == 'waiting' and vs.next_want() == 'a.mp4'
vs.forget_want('a.mp4')
assert req('/api/videos/scenes?p=' + urllib.parse.quote('../x.mp4'))[0] == 404 and req('/api/videos/scene-sheet?p=a.mp4', raw=True)[0] == 404
code, body, _ = req('/api/videos/mark', {'action': 'add', 'path': 'b.mp4', 'position': 7.26})
assert code == 200 and body['added'] and [m['position'] for m in body['marks']] == [7.3], body
assert req('/api/videos/mark', {'action': 'add', 'path': 'b.mp4', 'position': 7})[1]['added'] is False
assert req('/api/videos/mark', {'action': 'remove', 'path': 'b.mp4', 'id': body['id']})[1]['marks'] == []
for bad in ({'action': 'add', 'path': 'b.mp4', 'position': -1}, {'action': 'add', 'path': 'b.mp4', 'position': '3'}, {'action': 'add', 'path': 3, 'position': 1},
            {'action': 'x', 'path': 'b.mp4'}, {'action': 'remove', 'path': 'b.mp4', 'id': '1'}, {'action': 'add', 'path': 'b.mp4', 'position': True}):
    assert req('/api/videos/mark', bad)[0] == 400, bad
assert req('/api/videos/mark', {'action': 'add', 'path': '../a.mp4', 'position': 1})[0] == 404
for bad in ('', 'x', '99999', '-1', '²'):
    assert req('/api/videos/mark-shot?id=' + urllib.parse.quote(bad), raw=True)[0] == 404, bad
print('OK 부탁·책갈피·주소')

if FFMPEG:
    # ---- 만들기: 멈췄다가 이어서, 다 되면 한 장으로 붙고 뽑던 폴더는 없어짐
    turns = iter([True, True, False])
    assert vs.make('a.mp4', lambda: next(turns)) == 'paused'
    part = vs._part_dir(vs._base(os.path.join(VIDEOS, 'a.mp4')))
    assert vs._done_frames(part) == {0, 1} and vs.info('a.mp4')['done'] == 2 and vs.info('a.mp4')['total'] == 6
    grabbed = []
    real_grab = vs.grab
    vs.grab = lambda source, at, out, scale: grabbed.append(round(at, 1)) or real_grab(source, at, out, scale)
    assert vs.make('a.mp4') == 'done' and len(grabbed) == 4, grabbed
    assert abs(grabbed[0] - 2 * 40 / 6) < .5, grabbed
    vs.grab = real_grab
    got = vs.info('a.mp4')
    assert got['state'] == 'ready' and got['count'] == 6 and got['cols'] == 10 and (got['w'], got['h']) == (240, 180), got
    sheet = vs.sheet_file('a.mp4')
    assert vs.jpeg_size(sheet) == (2400, 180) and not os.path.exists(part), vs.jpeg_size(sheet)
    assert vs.make('a.mp4') == 'skip' and 'a.mp4' not in vs.missing()
    code, data, h = req('/api/videos/scene-sheet?p=a.mp4', raw=True)
    assert code == 200 and data == open(sheet, 'rb').read() and h['Content-Type'] == 'image/jpeg'
    # 브라우저가 못 여는 영상(DivX)도 원본에서 바로
    assert vs.make('e.avi') == 'done'
    # 깨진 영상: 한 번 해 보고 일주일 동안 다시 하지 않음
    assert vs.make('broken.mp4') == 'failed' and vs.info('broken.mp4') == {'state': 'failed'} and 'broken.mp4' not in vs.missing()
    assert vs.make('broken.mp4') == 'skip'
    # 책갈피 그림: 처음 볼 때 뽑아 두고, 빼면 그림도 지움
    code, data, _ = req(f'/api/videos/mark-shot?id={first}', raw=True)
    shot = os.path.join(vs.MARK_DIR, f'{first}.jpg')
    assert code == 200 and data[:2] == b'\xff\xd8' and vs.jpeg_size(shot) == (240, 180)
    vs.remove_mark(first)
    assert not os.path.exists(shot) and [m['id'] for m in vs.marks('a.mp4')] == [second]
    # 정리: 영상이 바뀌면 옛 장면판을 지움 (만든 지 하루가 지난 것만)
    os.utime(os.path.join(VIDEOS, 'a.mp4'), (old - 100, old - 100))
    assert vs.info('a.mp4')['state'] == 'none' and vs.cleanup() == 0 and os.path.exists(sheet)
    assert vs.cleanup(time.time() + 2 * 86400) == 2 and not os.path.exists(sheet)
    assert vs.info('e.avi')['state'] == 'ready'
    # 작업기: 부탁받은 영상을 저절로 만듦
    video_worker.SCENE_POLL_SECONDS = .1
    vs.want('c.mp4')
    threading.Thread(target=video_worker.scene_filler, daemon=True).start()
    for _ in range(200):
        if vs.info('c.mp4')['state'] == 'ready' and not vs.wanted('c.mp4'):
            break
        time.sleep(.1)
    assert vs.info('c.mp4')['state'] == 'ready' and not vs.wanted('c.mp4')
    print('OK 실제 만들기')
srv.shutdown()
print('OK')
