"""노래 녹음 목소리 음정 (karaoke_pitch.py · karaoke.pitch · /api/ledger/karaoke/pitch):
사인파로 음 찾기(라4·도4·옥타브)·조용한 곳·튀는 음 지우기 → 음역 요약 → 곡 구간만 자르기(빼낸 구간은 요약에서 뺌)
→ 계산 전·실패 상태 → 다른 회원·없는 곡 거절 → 녹음 지우면 음정 파일도"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import tempfile, threading, socket, json, urllib.request, urllib.error
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import numpy as np
import storage, web_server, ledger, karaoke, karaoke_pitch as kp

# ---- 음 찾기: 배음 있는 사인파 + 잡음
R = kp.RATE
rng = np.random.default_rng(1)


def tone(f, sec, amp=.4):
    t = np.arange(int(R * sec)) / R
    return amp * (np.sin(2 * np.pi * f * t) + .5 * np.sin(4 * np.pi * f * t) + .25 * np.sin(6 * np.pi * f * t))


x = np.concatenate([tone(440, 1), np.zeros(R // 2), tone(261.63, 1), tone(880, 1), tone(110, 1), np.zeros(R // 2)])
v = kp.analyze(x + rng.normal(0, .01, len(x)))
at = lambda sec: v[int(sec / kp.STEP)]
assert abs(len(v) - len(x) / R / kp.STEP) <= 3, len(v)
assert at(0.5) == 690 and at(1.25) == 0 and abs(at(2.0) - 600) <= 1 and abs(at(3.0) - 810) <= 2 and abs(at(4.0) - 450) <= 1, [at(t) for t in (.5, 1.25, 2, 3, 4)]
assert at(4.8) == 0   # 끝의 조용한 곳
# 0.1초짜리 튀는 음은 지움, 아주 작은 소리(큰 소리의 12% 아래)도 지움
y = np.concatenate([tone(440, 1), np.zeros(R // 4), tone(600, .1), np.zeros(R // 4), tone(330, 1, amp=.02), tone(440, 1)])
w = kp.analyze(y)
assert not any(w[int(1.05 / kp.STEP):int(2.5 / kp.STEP)]), w[20:50]
assert w[int(3.0 / kp.STEP)] == 690
assert kp.analyze(np.zeros(100)) == []
# 0.15초 끊긴 같은 음은 이어 줌, 0.15초 끊긴 먼 음(반음 2개 넘게)이나 0.5초 끊긴 곳은 그대로
z = kp.analyze(np.concatenate([tone(440, 1), np.zeros(int(R * .15)), tone(440, 1), np.zeros(int(R * .15)), tone(523.25, 1), np.zeros(R // 2), tone(523.25, 1)]))
gaps = lambda u: [i for i in range(1, len(u) - 1) if not u[i] and u[i - 1]]
assert len(gaps(z)) == 2, (gaps(z), z)
assert all(x == 690 for x in z[int(.5 / kp.STEP):int(1.6 / kp.STEP)]), z[10:32]
# 1초 이하로 옆 음보다 한 옥타브 낮게 잡힌 덩어리는 옮김 (말끝), 길거나 옆 음이 멀면 그대로
o = [620] * 20 + [500] * 6 + [0] * 3 + [630] * 20
kp._octave(o)
assert o[20:26] == [620] * 6 and o[26:29] == [0] * 3, o
o = [0] * 3 + [540] * 5 + [0] * 2 + [660] * 10
kp._octave(o)
assert o[3:8] == [660] * 5, o
o = [620] * 20 + [500] * 25 + [620] * 20          # 1초 넘게 이어지면 진짜 낸 음으로 봄
kp._octave(o)
assert o[20:45] == [500] * 25
o = [620] * 20 + [0] * 10 + [500] * 6 + [0] * 10 + [630] * 20  # 앞뒤 음과 0.5초씩 떨어져 있음
kp._octave(o)
assert o[30:36] == [500] * 6
o = [620] * 3 + [500] * 6                           # 옆 덩어리가 더 짧으면 그쪽을 믿지 않음
kp._octave(o)
assert o[3:] == [500] * 6
assert kp.VER == 6


# 2~3kHz가 센 목소리 (휴대폰 마이크·노래 소리: 기본음·홀수 배음이 약함, 저음 손실) — 배음 8개만 세면 한 옥타브 위가 이겼음 (판 6: 아래 음 확인)
def bright(m, sec, seed=0):
    r = np.random.default_rng(seed)
    t = np.arange(int(R * sec)) / R
    f0 = 440 * 2 ** ((m - 69) / 12)
    ph = np.cumsum(2 * np.pi * f0 * 2 ** (0.3 * np.sin(2 * np.pi * 5.5 * t) / 12) / R)
    out = 0
    for h in range(1, int(7800 / f0)):
        f = h * f0
        a = (f / 500) ** -0.8 if f > 500 else 1.0
        a *= (1 + 6 * np.exp(-((f - 2800) / 900) ** 2)) * (f / 200) ** 2 / np.sqrt(1 + (f / 200) ** 4)
        a *= .3 if h == 1 else .25 if h % 2 else 1
        out = out + a * np.sin(h * ph + r.uniform(0, 6))
    return .1 * out / np.sqrt(np.mean(out ** 2))


for m in (45, 48, 52, 55):   # 라2 · 도3 · 미3 · 솔3
    b = kp.analyze(np.concatenate([bright(m, 2), np.zeros(R // 2)]) + rng.normal(0, .002, int(R * 2.5)))
    got = [q for q in b[5:35] if q]
    assert len(got) > 25 and all(abs(q - m * 10) <= 3 for q in got), (m, sorted(set(got)))
# 음 이름 · 음역 요약 (드물게 튄 음은 빼고, 2초 안 되면 없음)
assert [kp.note_name(m) for m in (60, 69, 61, 47, 81)] == ['도4', '라4', '도#4', '시2', '라5']
assert kp.summary([640] * 30 + [690] * 50 + [600] * 20 + [900]) == {'lo': '도4', 'hi': '라4', 'top': '라4', 'lo_m': 60, 'hi_m': 69}
assert kp.summary([690] * 39 + [0] * 100) is None
# ---- 화면에 보낼 때 튀는 음·외딴 점 지우기 (tidy)
A, Q = [600] * 20, [0] * 20
src = A + [720] + A
assert kp.tidy(src) == A + [600] + A and src[20] == 720                    # 노래 한가운데 튄 한 칸은 지우고 곧게 이음, 받은 목록은 그대로
assert kp.tidy(A + [480] * 6 + Q + A) == A + [0] * 6 + Q + A               # 끝에 붙어 0.3초 아래로 떨어진 것도
assert kp.tidy(A + [720] * 7 + A) == A + [720] * 7 + A                     # 0.3초 넘게 낸 음은 진짜
assert kp.tidy(A + [645] * 3 + A) == A + [645] * 3 + A                     # 반음 5개 안쪽은 진짜
assert kp.tidy([600] * 20 + [660] * 4 + [700] * 20) == [600] * 20 + [660] * 4 + [700] * 20   # 한쪽과 가까우면 올라가는 길에 지나간 음
assert kp.tidy(A + Q + [610] * 5 + Q + A) == A + Q + [0] * 5 + Q + A       # 조용한 곳에 혼자 난 0.25초 점
assert kp.tidy(A + Q + [610] * 6 + Q + A) == A + Q + [610] * 6 + Q + A     # 그보다 길면 그대로
assert kp.tidy(A + [0] * 3 + [610] * 3 + Q) == A + [0] * 3 + [610] * 3 + Q # 노래에서 0.2초 안이면 이어 부른 것
assert kp.tidy(Q + [610] * 3) == Q + [0] * 3 and kp.tidy([]) == [] and kp.tidy(Q) == Q

# ---- 곡 음정 주소
storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{port}'


def call(path, body=None, cookie=''):
    r = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None,
                               method='POST' if body is not None else 'GET', headers={'Content-Type': 'application/json', 'Cookie': cookie})
    try:
        with urllib.request.urlopen(r) as res:
            return res.status, json.loads(res.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def login(name, password):
    r = urllib.request.Request(BASE + '/api/ledger/session', data=json.dumps({'action': 'login', 'name': name, 'password': password}).encode(),
                               method='POST', headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(r) as res:
        return (res.headers.get('Set-Cookie') or '').split(';')[0]


from common import owner_login
owner_login()
admin = login('임기범', 'Secr3t!')
ledger.people()
with storage._db() as conn:
    me = {'id': conn.execute("SELECT id FROM ledger_users WHERE name = '임기범'").fetchone()['id'], 'name': '임기범'}
karaoke._ffmpeg = lambda: None
CL = 'rec-20261221-2000-pt'
karaoke.begin(me, {'client': CL, 'started_at': '2026-12-21 20:00'})
os.makedirs(karaoke.DIR, exist_ok=True)
with open(karaoke.part_path(CL), 'wb') as f:
    f.write(b'x' * 1000)
sid = karaoke.finish(me, {'client': CL, 'size': 1000, 'duration': 30, 'songs': [{'at': 0, 'title': '첫 곡'}, {'at': 10, 'title': '둘째'}]})['id']
import time
for _ in range(50):
    if karaoke.session(sid)['session']['status'] == 'ready':
        break
    time.sleep(.1)
g1, g2 = [g['id'] for g in karaoke.session(sid)['items']]

# 계산 전: ffmpeg가 없으면 'off'(화면은 숨김), 있으면 'wait'
assert call(f'/api/ledger/karaoke/pitch?id={g2}', cookie=admin) == (200, {'state': 'off'})
karaoke._ffmpeg = lambda: 'ffmpeg'
assert call(f'/api/ledger/karaoke/pitch?id={g2}', cookie=admin)[1] == {'state': 'wait'}
# 계산된 파일 (0.05초마다 600칸 = 30초): 둘째 곡(10초~)은 미4 → 솔4, 15~17초는 빼낸 구간이고 거기는 라5
vals = [600] * 200 + [640] * 100 + [810] * 40 + [670] * 260
kp.write(karaoke.pitch_path(sid), {'step': 0.05, 'v': vals})
st, p = call(f'/api/ledger/karaoke/pitch?id={g2}', cookie=admin)
assert st == 200 and p['state'] == 'ready' and p['start'] == 10.0 and p['step'] == 0.05 and p['v'] == vals[200:], (p['start'], len(p['v']))
assert p['sum']['hi'] == '라5' and p['sum']['lo'] == '미4'
with storage._db() as conn, conn:
    conn.execute("INSERT INTO karaoke_cuts (session_id, start, end, label) VALUES (?, 15, 17, '')", (sid,))
p = call(f'/api/ledger/karaoke/pitch?id={g2}', cookie=admin)[1]
assert p['sum'] == {'lo': '미4', 'hi': '솔4', 'top': '솔4', 'lo_m': 64, 'hi_m': 67}, p['sum']   # 빼낸 구간의 라5는 요약에서 빠짐
assert len(p['v']) == 400   # 그래프용 점은 그대로 (화면이 건너뜀)
p = call(f'/api/ledger/karaoke/pitch?id={g1}', cookie=admin)[1]
assert p['start'] == 0 and len(p['v']) == 201 and p['sum']['top'] == '도4'
# 튀는 음은 지워서 주고 저장된 파일은 그대로. 곡 끝에 0.25초만 걸친 음은 다음 곡까지 이어진 것이라 남김
spiky = [600] * 195 + [660] * 40 + [960] * 2 + [660] * 63 + [0] * 300
kp.write(karaoke.pitch_path(sid), {'step': 0.05, 'v': spiky})
assert call(f'/api/ledger/karaoke/pitch?id={g1}', cookie=admin)[1]['v'] == spiky[:201]
p = call(f'/api/ledger/karaoke/pitch?id={g2}', cookie=admin)[1]
assert p['v'] == [660] * 100 + [0] * 300 and p['sum']['hi'] == '파#4', p
assert kp.read(karaoke.pitch_path(sid))['v'] == spiky
# 실패한 계산 → 'none'
kp.write(karaoke.pitch_path(sid), {'step': 0.05, 'v': [], 'fail': True})
assert call(f'/api/ledger/karaoke/pitch?id={g2}', cookie=admin)[1] == {'state': 'none'}
# 로그인 없으면 401, 다른 회원은 403 ('노래' 기능 없음), 없는 곡은 404
ledger.signup('예예', 'pw1234')
ledger.approve(next(x['id'] for x in ledger.people()['pending'] if x['name'] == '예예'))
assert call(f'/api/ledger/karaoke/pitch?id={g2}', cookie=login('예예', 'pw1234'))[0] == 403
assert call(f'/api/ledger/karaoke/pitch?id={g2}')[0] == 401
assert call('/api/ledger/karaoke/pitch?id=99999', cookie=admin)[0] == 404

# ---- 작업 줄: numpy가 있고 ffmpeg가 있으면 음정 계산 (가짜 compute)
done = []
real = kp.compute
kp.compute = lambda ff, src, dst: done.append((src, dst)) or 0
try:
    karaoke.compute_pitch('session', sid)
finally:
    kp.compute = real
assert done == [(karaoke.audio_path(sid, 'aac'), karaoke.pitch_path(sid))], done

# ---- 예전 기준(ver 없음·다른 판)으로 계산한 파일은 시작 때 다시
assert kp.stale(karaoke.pitch_path(sid)) and kp.stale('/없는/파일.json')
kp.write(karaoke.pitch_path(sid), {'step': 0.05, 'ver': kp.VER, 'v': vals})
assert not kp.stale(karaoke.pitch_path(sid))
# ---- 이 PC의 정밀 계산 (karaoke_hq): 할 일 목록 → 파일 받기 → 올리기(검사) → 화면은 정밀 파일을 먼저
import io, karaoke_hq
assert karaoke.session(sid)['session']['status'] == 'ready'
assert [x for x in karaoke_hq.todo(1) if x['kind'] == 'session' and x['id'] == sid] == [
    {'kind': 'session', 'id': sid, 'duration': 30, 'name': '2026-12-21 20:00'}], karaoke_hq.todo(1)
real_out = sys.stdout
sys.stdout = io.TextIOWrapper(io.BytesIO(), encoding='utf-8')
try:
    assert karaoke_hq.main(['cat', 'session', str(sid)]) == 0
    sys.stdout.flush()
    got = sys.stdout.buffer.getvalue()
finally:
    sys.stdout = real_out
assert got == b'x' * 1000
assert karaoke_hq.main(['cat', 'session', '99999']) == 1 and karaoke_hq.main(['nope']) == 2
hq_vals = [610] * 200 + [650] * 400
for bad in ({'step': 0.1, 'ver': 1, 'v': hq_vals}, {'step': 0.05, 'ver': '1', 'v': hq_vals}, {'step': 0.05, 'ver': 1, 'v': []},
            {'step': 0.05, 'ver': 1, 'v': [610, 'x']}, {'step': 0.05, 'ver': 1, 'v': [610, -1]}, {'step': 0.05, 'ver': 1, 'v': [5000]},
            {'step': 0.05, 'ver': 1, 'v': [610, True]}, {'step': 0.05, 'ver': 1, 'v': [610] * 1100}, [1, 2]):
    try:
        karaoke_hq.put('session', sid, bad)
        raise AssertionError(f'받으면 안 됨: {str(bad)[:60]}')
    except ValueError:
        pass
try:
    karaoke_hq.put('session', 99999, {'step': 0.05, 'ver': 1, 'v': hq_vals})
    raise AssertionError('없는 녹음')
except ValueError:
    pass
assert not os.path.exists(karaoke.pitch_hq_path(sid))
p = call(f'/api/ledger/karaoke/pitch?id={g2}', cookie=admin)[1]
assert p['hq'] is False and p['v'] == vals[200:]
karaoke_hq.put('session', sid, {'step': 0.05, 'ver': 1, 'v': hq_vals})
assert kp.read(karaoke.pitch_hq_path(sid)) == {'step': 0.05, 'ver': 1, 'by': 'pc', 'v': hq_vals}
p = call(f'/api/ledger/karaoke/pitch?id={g2}', cookie=admin)[1]
assert p['hq'] is True and p['v'] == hq_vals[200:] and p['sum']['hi'] == '파4', (p['hq'], p['sum'])
assert not [x for x in karaoke_hq.todo(1) if x['id'] == sid] and [x for x in karaoke_hq.todo(2) if x['id'] == sid]   # 판이 바뀌면 다시
assert not kp.stale(karaoke.pitch_path(sid))   # NAS 빠른 계산 파일은 따로 (정밀 파일이 덮어쓰지 않음)
# ---- 녹음을 지우면 음정 파일도 (정밀 파일까지)
assert os.path.isfile(karaoke.pitch_path(sid))
karaoke.act(me, {'action': 'delete', 'id': sid})
assert not os.path.exists(karaoke.pitch_path(sid)) and not os.path.exists(karaoke.pitch_hq_path(sid))
print('노래 음정 통과')
