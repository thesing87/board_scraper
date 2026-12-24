"""노래 음정 정밀 분석을 집 PC에 맡기기 (app/karaoke_pc.py ↔ pc_agent/agent.py): 새 것부터 하나씩, PC가 꺼져 있으면 깨우지 않고 켜질 때 밀린 것을,
다른 일을 하거나 그래픽 카드가 바쁘면 기다림 · 실패는 세 번까지, 도중에 꺼진 것·취소·지운 녹음은 실패가 아님 · 분석이 어디까지 됐나(karaoke.analysis)
· 관리 프로그램이 도구를 부르는 명령과 한가한지 보기 · 도구의 --only. 가짜 PC(fake_pc.py)를 쓰므로 AI나 이 PC의 전원은 건드리지 않음"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import json, socket, subprocess, tempfile, threading, time
MUSIC = tempfile.mkdtemp()
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', KARAOKE_MUSIC_DIR=MUSIC)
import karaoke, karaoke_hq, karaoke_pc as pc, karaoke_pitch as kp, karaoke_sep, localai, storage
import fake_pc
from fake_pc import FakePC, KEY, agent

real = {k: getattr(agent, k) for k in ('pitch_command', 'pitch_free', 'make_pitch')}      # FakePC가 바꾸기 전의 진짜
storage.init_db()
os.makedirs(karaoke.DIR, exist_ok=True)
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    PORT = s.getsockname()[1]
localai.STATUS_CACHE, pc.WATCH, pc.LOST_SECONDS = 0, .02, .6
waked = []
localai.send_wake = lambda: waked.append(1)


def app_song(num, status='ready'):
    with storage._db() as c, c:
        c.execute("INSERT INTO karaoke_sessions (id, client_id, user_id, kind, status, ext, duration, started_at, created_at, updated_at) VALUES (?, ?, 1, 'app', ?, 'm4a', 30, '2026-12-24 20:00', '', '')",
                  (num, f'rec-{num}', status))
    open(karaoke.audio_path(num, 'm4a'), 'wb').write(b'x')


def hq(kind, num):
    karaoke_hq.put(kind, num, {'step': .05, 'ver': 2, 'v': [600] * 600})


for n in (1, 2, 3):
    app_song(n)
app_song(4, 'processing')                                                                      # 아직 정리 중인 것은 맡기지 않음
hq('session', 2)
with storage._db() as c, c:                                                                     # 폴더 곡
    c.execute("INSERT INTO karaoke_sessions (id, client_id, user_id, kind, status, duration, started_at, created_at, updated_at) VALUES (9, 'folder', 1, 'folder', 'ready', 30, '2026-12-01 20:00', '', '')")
    c.execute("INSERT INTO karaoke_songs (id, session_id, start, title, file, dur) VALUES (70, 9, 0, '가', 'a.m4a', 30)")
open(os.path.join(MUSIC, 'a.m4a'), 'wb').write(b'x')
done = []


def work(item):
    kind, num = item.split(':')
    done.append(item)
    hq(kind, int(num))


# ---- 짝짓기 전이거나, 꺼져 있거나, 정밀 분석을 모르는(준비 안 된) PC면 아무것도 하지 않음. 깨우지도 않음
home = FakePC(PORT)
assert pc.next_item() == ('session', 3) and pc.turn() is False
localai.pair({'host': '127.0.0.1', 'port': PORT, 'mac': 'AA-BB-CC-DD-EE-FF', 'key': KEY})
assert pc.turn() is False and not waked
home.on()
assert localai.status()['pitch'] == {'free': False} and pc.turn() is False and not home.specs
home.pitch = work
status = agent.Agent.status
agent.Agent.status = lambda a: {k: v for k, v in status(a).items() if k != 'pitch'}               # 옛 관리 프로그램 (버전 10)
assert pc.turn() is False and not home.specs
agent.Agent.status = status

# ---- 그래픽 카드가 바쁘거나(게임) 다른 AI 일을 하는 중이면 기다림
home.gpu_free = False
assert pc.turn() is False and not home.specs
home.gpu_free = True
home.hold.clear()
localai.call('POST', '/jobs', {'id': 'c' * 32, 'kind': 'chat', 'messages': [{'role': 'user', 'content': '안녕'}]})
time.sleep(.1)
assert localai.status()['pitch'] == {'free': False} and pc.turn() is False
home.hold.set()
for _ in range(100):
    if not localai.status()['busy']:
        break
    time.sleep(.02)
home.agent.engines.stop()                                                                       # 대화가 켠 AI

# ---- 한가하면 새 것부터 하나씩: 앱 녹음 3 → 1 → 폴더 곡. 이미 한 2와 정리 중인 4는 빼고. AI는 켜지 않음
assert pc.turn() and pc.turn() and pc.turn() and pc.turn() is False
assert done == ['session:3', 'session:1', 'song:70'] and home.agent.engines.state == 'off' and not waked
assert kp.read(karaoke.pitch_hq_path(3))['by'] == 'pc' and karaoke.analysis('session', 3) == karaoke.analysis('song', 70) == 'pc'

# ---- 도중에 PC가 꺼짐: 실패로 치지 않고, 다시 켜지면 이어서 (관리 프로그램은 하던 일을 잊음)
app_song(5)
home.hold.clear()
t = threading.Thread(target=lambda: done.append(pc.turn()))
t.start()
for _ in range(100):
    if home.specs and home.specs[-1].get('item') == 'session:5':
        break
    time.sleep(.02)
home.off()
t.join(10)
assert done[-1] is False and pc._failed == {} and pc.next_item() == ('session', 5)
home.agent.jobs.cancel_all()
while home.agent.jobs.busy():
    time.sleep(.02)
home.hold.set()
home.boot()
home.on()
assert pc.turn() and karaoke.analysis('session', 5) == 'pc' and not waked

# ---- 실패: 세 번까지만, 그동안 다른 녹음도 못 하게 막지는 않음. 새 녹음은 그대로 맡김
app_song(6)
def broken(item):
    if item == 'session:6':
        raise RuntimeError('ssh')
    work(item)
home.pitch = broken
for n in (1, 2, 3):
    assert pc.turn() is False and pc._failed == {('session', 6): n}
assert pc.next_item() is None
app_song(7)
assert pc.turn() and karaoke.analysis('session', 7) == 'pc' and pc.next_item() is None
# 했다고 하는데 결과가 안 온 것도 실패. 맡긴 사이 지운 녹음은 아님
app_song(8)
home.pitch = lambda item: None
assert pc.turn() is False and pc._failed[('session', 8)] == 1
def gone(item):
    with storage._db() as c, c:
        c.execute('DELETE FROM karaoke_sessions WHERE id = 8')
home.pitch = gone
assert pc.turn() is False and pc._failed[('session', 8)] == 1 and pc.next_item() is None

# ---- 새 녹음이 준비되면 1분을 기다리지 않고 곧바로
home.pitch, pc.EVERY = work, 30
pc.start()
time.sleep(.3)
app_song(20)
available, kp.available = kp.available, lambda: False
karaoke._queue_pitch(20)
for _ in range(150):
    if os.path.isfile(karaoke.pitch_hq_path(20)):
        break
    time.sleep(.02)
assert karaoke.analysis('session', 20) == 'pc'
kp.available = available

# ---- 어디까지 됐나: 아무것도 없음 → 빠른 계산 → NAS가 하는 중(표시만 있는 파일) → NAS 끝 → PC 끝. 그만둔 것과 뒤에서 할 모델이 없는 것은 빠른 계산이 끝
ffmpeg, ready = karaoke._ffmpeg, karaoke_sep.ready
karaoke._ffmpeg, karaoke_sep.ready, kp.available = lambda: None, lambda *a: True, lambda: True
see = lambda: karaoke.analysis('session', 30)
sep = lambda **k: kp.write(karaoke.pitch_sep_path(30), {'step': .05, 'ver': 1, **k})
assert see() is None
karaoke._ffmpeg = lambda: 'ffmpeg'
assert see() == 'run'
kp.write(karaoke.pitch_path(30), {'step': .05, 'ver': 6, 'v': [600] * 600})
assert see() == 'run'
karaoke_sep.ready = lambda *a: False
assert see() == 'nas'
karaoke_sep.ready = lambda *a: True
sep(v=[], **{'try': 1}); assert see() == 'run'
sep(v=[], fail=True); assert see() == 'nas'
sep(v=[600] * 20); assert see() == 'nas'                                                       # 1초짜리 녹음
sep(v=[600] * 6000); assert see() == 'nas'
kp.write(karaoke.pitch_hq_path(30), {'step': .05, 'ver': 2, 'by': 'pc', 'v': [600] * 600}); assert see() == 'pc'
karaoke._ffmpeg, karaoke_sep.ready, kp.available = ffmpeg, ready, available

# ---- 관리 프로그램: 도구가 다 있어야 명령이 나옴 · 한가한지 · 잘못된 번호는 거절 · 도구가 실패하면 오류
home.off()
repo = tempfile.mkdtemp()
assert real['pitch_command']('') is None and real['pitch_command'](repo) is None
for p in ('.venv-pitch/Scripts/python.exe', 'tools/pitch_hq/pitch_hq.py'):
    os.makedirs(os.path.dirname(os.path.join(repo, p)))
    open(os.path.join(repo, p), 'w').close()
assert real['pitch_command'](repo)[1:] == ['-X', 'utf8', '-W', 'ignore', os.path.join(repo, 'tools', 'pitch_hq', 'pitch_hq.py')]


class On:
    on = False
    def touch(self): pass


gpu = {}
agent.read_gpu = lambda: gpu
free = lambda used, load, on=False: (gpu.update(used=used, total=16303, load=load), setattr(On, 'on', on), real['pitch_free'](On()))[-1]
assert free(1300, 5) and free(1300, None) and not free(1300, 60) and not free(12000, 5) and free(12000, 5, on=True) and not free(12000, 60, on=True)
gpu.update(used=None, total=None, load=None)
assert real['pitch_free'](On())
job = agent.Job({'id': 'd' * 32, 'kind': 'pitch'})
agent.make_room = lambda job, need: None
script = os.path.join(repo, 'fake.py')
open(script, 'w').write("import sys; print(sys.argv[1:]); sys.exit(0 if sys.argv[2] == 'song:12' else 1)")
agent.pitch_command = lambda repo: [sys.executable, script]
real['make_pitch'](job, On(), repo, 'song:12')
assert open(os.path.join(job.dir, 'log.txt')).read().strip() == "['--only', 'song:12']"
for bad, kind in (('song:13', RuntimeError), ('song:12; rm', agent.Refused), ('all', agent.Refused), (None, agent.Refused)):
    try:
        real['make_pitch'](job, On(), repo, bad)
    except kind:
        continue
    raise AssertionError(bad)

# ---- 도구의 --only: 적은 것만 (NAS에 할 일을 묻지 않음), 하나라도 실패하면 종료 코드 1
import importlib.util
import types
spec = importlib.util.spec_from_file_location('pitch_hq', os.path.join(common.ROOT, 'tools', 'pitch_hq', 'pitch_hq.py'))
try:
    spec.loader.exec_module(hqtool := importlib.util.module_from_spec(spec))
except ModuleNotFoundError:
    hqtool = None                                                                              # numpy가 없는 PC
if hqtool:
    up = []
    hqtool.MODEL = hqtool.KIM = script
    hqtool.todo = lambda host: 1 / 0
    hqtool.Engine = lambda: types.SimpleNamespace(analyze=lambda x: [600])
    hqtool.fetch, hqtool.decode, hqtool.log = lambda host, it, path: open(path, 'wb').write(b'x'), lambda path: [0], lambda m: None
    hqtool.upload = lambda host, it, v: up.append((it['kind'], it['id'])) if it['id'] != 13 else 1 / 0
    for text, code in (('session:50,song:12', 0), ('song:13,session:51', 1), ('all', 2)):
        sys.argv = ['pitch_hq.py', '--only', text]
        try:
            hqtool.main()
            got = 0
        except SystemExit as e:
            got = e.code
        assert got == code, (text, got)
    assert up == [('session', 50), ('song', 12), ('session', 51)], up
print('노래 음정 PC에 맡기기 통과')
