"""거실 그랑프리 함께 달리기의 서버 (minicar_live.py, /api/games/minicar/live): 방 찾기·열기, 모두 준비하면 출발, 자리 전달(뒤늦은 것은 버림), 결과,
길 고르기는 맨 먼저 온 사람만, 나가기·끊김·다른 창, 아직 안 열린 길을 함께 달린 기록 받기, 권한과 이상한 값 막기, 채팅과 지난 대화"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import json, re, tempfile, threading, socket, time, http.client
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, accounts, minicar, minicar_live
from storage import _db

storage.init_db()
minicar_live.COUNT, minicar_live.PING, minicar_live.GRACE, minicar_live.GAP = .2, .1, .6, 0
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
threading.Thread(target=web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer).serve_forever, daemon=True).start()
HUB = minicar_live.HUB


def ask(method, path, token=None, body=None):
    c = http_client(); c.request(method, path, json.dumps(body) if body is not None else None, {'Content-Type': 'application/json', **({'Cookie': f'board_session={token}'} if token else {})})
    r = c.getresponse(); return r.status, json.loads(r.read().decode('utf-8'))


def http_client():
    return http.client.HTTPConnection('127.0.0.1', port, timeout=10)


class Player:
    """브라우저 창 하나: 소식을 받아 쌓아 둠"""
    def __init__(self, login_id, name=None):
        self.token = common.member_login(login_id=login_id, features=['yeye', 'games']); self.user = accounts.user_for_token(self.token); self.id = self.user['id']; self.news = []; self.key = ''

    def gather(self, room=None, track=0):
        return ask('POST', '/api/games/minicar/live', self.token, {'action': 'gather', 'room': room, 'track': track})

    def listen(self, room, cid):
        self.conn = http_client(); self.conn.request('GET', f'/api/games/minicar/live?room={room}&cid={cid}', headers={'Cookie': f'board_session={self.token}'})
        self.sock = self.conn.sock; res = self.conn.getresponse()
        if res.status != 200:
            return res.status, json.loads(res.read().decode('utf-8'))
        self.news = news = []; threading.Thread(target=self._read, args=(res, news), daemon=True).start()
        self.key = self.wait('hello')['key']; return 200, news[0][1]

    @staticmethod
    def _read(res, news):
        event = ''
        try:
            while line := res.fp.readline():
                if line.startswith(b'event: '): event = line[7:].strip().decode()
                elif line.startswith(b'data: '): news.append((event, json.loads(line[6:])))
        except (OSError, ValueError, AttributeError):
            pass
        news.append(('closed', None))

    def enter(self, cid='win1', room=None, track=0):
        status, out = self.gather(room, track); assert status == 200, out
        return self.listen(out['room'], cid)[1]

    def tell(self, **body):
        return ask('POST', '/api/games/minicar/live', None, {'k': self.key, **body})

    def wait(self, event, ok=lambda x: True, sec=4):
        end = time.time() + sec
        while time.time() < end:
            for e, x in reversed(self.news):
                if e == event and ok(x): return x
            time.sleep(.01)
        raise AssertionError((event, self.news[-3:]))

    def room(self, ok=lambda x: True):
        """마지막으로 들은 방의 모습이 ok가 될 때까지"""
        end = time.time() + 4
        while time.time() < end:
            now = next((x if e == 'room' else x['room'] for e, x in reversed(self.news) if e in ('room', 'hello')), None)
            if now and ok(now): return now
            time.sleep(.01)
        raise AssertionError(now)

    def drop(self):
        self.sock.shutdown(socket.SHUT_RDWR)


states = lambda r: {m['name']: m['state'] for m in r['members']}
mom, dad, kid, gran, uncle = (Player(x) for x in ('mom1', 'dad1', 'kid1', 'gran1', 'uncle1'))
move = lambda n, **k: [n, n * 125, 100, 200, 0, 0, 1000, 0, 0, n, 1000, 0, 0]

# 1) 로그인·권한
guest = common.member_login(login_id='guest1', features=['yeye'])
for token, want in ((None, 401), (guest, 403)):
    assert ask('GET', '/api/games/minicar?rooms=1', token)[0] == ask('GET', '/api/games/minicar/live?room=x&cid=a', token)[0] == ask('POST', '/api/games/minicar/live', token, {'action': 'gather'})[0] == want
for bad in ({}, {'k': 'x'}, {'k': None, 'ready': True}, {'k': ['a'], 'm': move(1)}):
    assert ask('POST', '/api/games/minicar/live', None, bad)[0] == 400

# 2) 방 열기와 찾기: 아직 안 열린 길로는 못 엶. 다음 사람은 방을 고르지 않아도 기다리는 방으로 (둘이 함께 눌러도 한 방)
assert ask('GET', '/api/games/minicar?rooms=1', mom.token)[1]['rooms'] == [] and mom.gather(track=1)[0] == 400 and mom.gather(track='0')[0] == 400 and mom.gather(room='nope')[0] == 400
a, b = mom.gather()[1]['room'], dad.gather()[1]['room']; assert a == b and ask('GET', '/api/games/minicar?rooms=1', kid.token)[1]['rooms'] == []      # 아직 아무도 들어오지 않은 방은 보이지 않음
assert mom.listen(a, '../x')[0] == 400
h = mom.enter(); assert h['me'] == mom.id and h['room']['members'] == [{'id': mom.id, 'name': 'mom1', 'car': 'red', 'state': 'room'}] and h['room']['race'] is None
assert ask('GET', '/api/games/minicar?rooms=1', dad.token)[1]['rooms'] == [{'id': a, 'name': 'mom1', 'car': 'red', 'track': 0, 'count': 1, 'racing': False}]
mom.tell(ready=True); mom.room(lambda r: states(r) == {'mom1': 'ready'}); time.sleep(.1); assert not [e for e, _ in mom.news if e == 'start']      # 혼자서는 출발하지 않음
assert [m['name'] for m in dad.enter()['room']['members']] == ['mom1', 'dad1']

# 3) 길 고르기: 맨 먼저 온 사람이, 자기에게 열린 길만. 바꾸면 준비가 풀림
with _db() as c, c:
    c.execute("INSERT INTO minicar_runs(user_id, run_id, track, ms, lap, medal, pay, car, created_at) VALUES(?, 'run-aaaa', 0, 60000, 20000, 2, 0, 'red', ?)", (mom.id, storage._now()))
assert dad.tell(track=0)[0] == 400 and mom.tell(track=1)[0] == 400 and mom.tell(track=True)[0] == 400
HUB.note(mom.id, minicar.state(mom.id)); assert mom.tell(track=1)[0] == 200 and mom.tell(track=2)[0] == 400
r = dad.room(lambda r: r['track'] == 1); assert states(r) == {'mom1': 'room', 'dad1': 'room'}
with _db() as c, c:
    minicar._row(c, dad.id); c.execute('UPDATE minicar_saves SET coins = 500 WHERE user_id = ?', (dad.id,))
ask('POST', '/api/games/minicar', dad.token, {'action': 'choose', 'key': 'blue'}); mom.room(lambda r: r['members'][1]['car'] == 'blue')      # 차를 바꾸면 모두에게

# 4) 모두 준비하면 함께 출발. 자리는 달리는 다른 사람에게만, 뒤늦은 것은 버림
mom.tell(ready=True); dad.tell(ready=True); s, s2 = mom.wait('start'), dad.wait('start'); assert s == s2 and s['track'] == 1 and s['in'] == .2 and s['run'].startswith('live-')
assert states(mom.room()) == {'mom1': 'race', 'dad1': 'race'} and mom.tell(ready=True)[0] == 200 and states(mom.room())['mom1'] == 'race'
for n in (1, 3, 2, 3, 4):
    assert mom.tell(m=move(n))[0] == 200
dad.wait('m', lambda x: x[1] == 4); assert [x[1] for e, x in dad.news if e == 'm'] == [1, 3, 4] and dad.wait('m')[0] == mom.id and not [x for e, x in mom.news if e == 'm']
for bad in ([1], None, 'x', move(5)[:-1] + [1.5], move(5)[:-1] + [True], move(5)[:-1] + [10 ** 8], move(5) + [0]):
    assert mom.tell(m=bad)[0] == 400, bad

# 5) 달리는 동안 온 사람은 기다림. 결과: 이상한 시간·다른 판은 받지 않고, 한 번 낸 시간은 바뀌지 않음
kid.enter(); assert states(kid.room()) == {'mom1': 'race', 'dad1': 'race', 'kid1': 'room'} and ask('GET', '/api/games/minicar?rooms=1', gran.token)[1]['rooms'][0]['racing'] is True
kid.tell(m=move(1)); kid.tell(ready=True)
for bad in ({'done': 'live-0', 'ms': 50000}, {'done': s['run'], 'ms': 1000}, {'done': s['run'], 'ms': '50000'}, {'done': s['run']}):
    assert mom.tell(**bad)[0] == 400
assert kid.tell(done=s['run'], ms=50000)[0] == 400                 # 함께 달리지 않은 사람
mom.tell(done=s['run'], ms=52000); mom.tell(done=s['run'], ms=30000); dad.tell(done=s['run'], ms=51000)
r = kid.room(lambda r: all(x['ms'] for x in r['race']['rows'])); assert {x['name']: (x['ms'], x['state']) for x in r['race']['rows']} == {'mom1': (52000, 'done'), 'dad1': (51000, 'done')}

# 6) 아빠에게는 아직 안 열린 부엌이지만 함께 달린 판이라 기록과 동전을 받음. 다른 사람의 판 번호로는 못 받음
result = {'track': 1, 'ms': 51000, 'lap': 17000, 'car': 'blue', 'tape': [0, 0, 0, 0] * 20}; save = lambda p, run: ask('POST', '/api/games/minicar', p.token, {'action': 'finish', 'run': run, 'result': result})
assert save(kid, s['run'])[0] == 400 and save(dad, 'live-00000000')[0] == 400
status, out = save(dad, s['run']); assert status == 200 and out['medals'] == [3, 1, 3, 3] and out['open'] == 1 and out['coins'] > 200, out
assert save(dad, s['run'])[1]['again'] is True

# 7) 다음 판: 셋이 준비하면 출발. 늦게 들어온 사람이 앞자리, 처음 온 사람은 맨 뒤
mom.tell(ready=True); dad.tell(ready=True); r = kid.wait('start', lambda x: x['run'] != s['run']); assert [x['name'] for x in kid.room()['race']['rows']] == ['mom1', 'dad1', 'kid1']
kid.tell(quit=1); r = mom.room(lambda r: states(r)['kid1'] == 'room'); assert [x['state'] for x in r['race']['rows']] == ['race', 'race', 'quit']

# 8) 연결이 잠깐 끊긴 사람: 같은 창으로 돌아오면 달리던 그대로. 돌아오지 않으면 나간 것으로
key = dad.key; dad.drop(); time.sleep(.3); h = dad.listen(kid.room()['id'], 'win1')[1]; assert dad.key == key and states(h['room'])['dad1'] == 'race'
dad.tell(m=move(9)); mom.wait('m', lambda x: x[0] == dad.id and x[1] == 9)
dad.drop(); r = mom.room(lambda r: 'dad1' not in states(r)); assert [x['state'] for x in r['race']['rows']] == ['race', 'left', 'quit'] and dad.tell(m=move(10))[0] == 400

# 9) 다른 창으로 들어오면 앞의 창은 내보냄. 나가면 맨 앞 사람이 바뀌고, 남은 사람이 모두 준비였으면 출발
old = mom.news; h = mom.enter(cid='win2'); time.sleep(.1); assert ('bye', {}) in old and old[-1][0] == 'closed' and states(h['room']) == {'mom1': 'room', 'kid1': 'room'}
gran.enter(); kid.tell(ready=True); gran.tell(ready=True); time.sleep(.1); assert not [e for e, _ in gran.news if e == 'start']
mom.tell(leave=1); gran.wait('start'); r = gran.room(); assert [m['name'] for m in r['members']] == ['kid1', 'gran1'] and gran.tell(track=0)[0] == 400

# 10) 자리는 넷까지. 모두 나가면 방이 없어짐
mom.enter(); dad.enter(); assert len(dad.room()['members']) == 4 and ask('GET', '/api/games/minicar?rooms=1', uncle.token)[1]['rooms'] == []
status, out = uncle.gather(room=r['id']); assert status == 400 and '꽉' in out['message'] and uncle.gather()[1]['room'] != r['id'] and uncle.listen(r['id'], 'a')[0] == 400
for p in (mom, dad, kid, gran):
    p.tell(leave=1)
assert r['id'] not in HUB.rooms and not HUB.keys and mom.gather(room=r['id'])[0] == 400

# 11) 열기만 한 방과 너무 오래 달리는 판은 스스로 정리됨
minicar_live.EMPTY = 0; time.sleep(.02); HUB.tick(); assert not HUB.rooms; minicar_live.EMPTY = 15
mom.enter(); dad.enter(); mom.tell(ready=True); dad.tell(ready=True); mom.wait('start'); next(iter(HUB.rooms.values())).race['at'] -= 700
r = mom.room(lambda r: states(r) == {'mom1': 'room', 'dad1': 'room'}); assert [x['state'] for x in r['race']['rows']] == ['quit', 'quit']
assert [x for x in next(iter(HUB.rooms.values())).log if 'track' in x] and not [x for x in next(iter(HUB.rooms.values())).log if 'won' in x]      # 아무도 끝까지 못 간 판에는 1등이 없음

# 12) 채팅: 모인 사람 모두에게(나에게도), 다른 방에는 안 감. 달리는 동안에는 고른 말만. 빈 말·긴 말·너무 잦은 말은 받지 않음
says = lambda p: [x['say'] for e, x in p.news if e == 'say']
def quiet():
    for r in HUB.rooms.values():
        for m in r.members: m.said = []
HUB.rooms['other'] = far = minicar_live.Room(0); far.id = 'other'; uncle.listen('other', 'u')
assert mom.tell(say='  오늘은\n내가\t이긴다 ')[0] == 200 and {k: v for k, v in dad.wait('say').items() if k != 'n'} == {'id': mom.id, 'name': 'mom1', 'say': '오늘은 내가 이긴다'} and mom.wait('say')['say'] == '오늘은 내가 이긴다'
for bad in ('', '   ', '\u200d', '가' * 61, None, True, 1.5, ['a'], {'a': 1}, -1, 6):
    assert mom.tell(say=bad)[0] == 400, bad
for good in ('가' * 60, '<b>굵게</b>', '👨\u200d👩\u200d👧 좋아', '\ud83d 반쪽', '거꾸로\u202e글'):
    quiet(); assert mom.tell(say=good)[0] == 200, good
time.sleep(.1); assert not says(uncle) and says(dad)[1:] == ['가' * 60, '<b>굵게</b>', '👨\u200d👩\u200d👧 좋아', '반쪽', '거꾸로 글'], says(dad)
quiet(); assert [mom.tell(say=0)[0] for _ in range(7)] == [200] * 5 + [400] * 2 and '천천히' in mom.tell(say=0)[1]['message'] and dad.tell(say=5)[0] == 200      # 저마다 따로 셈
quiet(); mom.news.clear(); mom.tell(ready=True); dad.tell(ready=True); mom.wait('start'); status, out = dad.tell(say='직접 적은 말'); assert status == 400 and '고른 말' in out['message']
assert dad.tell(say=2)[0] == 200 and {k: v for k, v in mom.wait('say').items() if k in ('id', 'say')} == {'id': dad.id, 'say': 2}
kid.enter(); assert kid.tell(say='구경 왔어')[0] == 200 and mom.wait('say', lambda x: x['id'] == kid.id)['say'] == '구경 왔어'      # 기다리는 사람은 적어 보낼 수 있음
gone = kid.key; kid.tell(leave=1); assert ask('POST', '/api/games/minicar/live', None, {'k': gone, 'say': '나갔는데'})[0] == 400

# 13) 지난 대화: 들어온 사람은(다시 이어져도) 앞에 한 말을 받음. 출발과 1등도 한 줄씩. 최근 LOG개만, 모두 나가면 없어짐
run = mom.room()['race']['run']; mom.tell(done=run, ms=52000); time.sleep(.1); assert not [x for e, x in mom.news if e == 'mark' and 'won' in x]; dad.tell(done=run, ms=51000); mom.tell(done=run, ms=30000)
won = mom.wait('mark', lambda x: 'won' in x); assert (won['won'], won['name']) == (dad.id, 'dad1')
log = kid.enter()['log']; bare = [{k: v for k, v in x.items() if k not in ('n', 'id')} for x in log]; assert bare[-4:] == [{'track': 0}, {'name': 'dad1', 'say': 2}, {'name': 'kid1', 'say': '구경 왔어'}, {'won': dad.id, 'name': 'dad1'}], bare[-5:]
assert [x['n'] for x in log] == list(range(log[0]['n'], log[0]['n'] + len(log))) and {'name': 'mom1', 'say': '오늘은 내가 이긴다'} in bare
quiet(); dad.drop(); time.sleep(.2); mom.tell(say='끊긴 사이에 한 말'); assert dad.listen(mom.room()['id'], 'win1')[1]['log'][-1]['say'] == '끊긴 사이에 한 말'
minicar_live.LOG = 3; quiet(); [mom.tell(say=f'{i}') for i in range(5)]; assert [x['say'] for x in gran.enter()['log']] == ['2', '3', '4']; minicar_live.LOG = 50
for p in (mom, dad, kid, gran): p.tell(leave=1)
assert mom.enter()['log'] == []
assert re.search(r'const LOG = (\d+);', open(os.path.join(common.ROOT, 'app/static/minicar-live.js'), encoding='utf-8').read()).group(1) == str(minicar_live.LOG)

words = re.search(r"export const WORDS = \[(.*?)\];", open(os.path.join(common.ROOT, 'app/static/minicar-live.js'), encoding='utf-8').read()).group(1); assert len(re.findall(r"'[^']+'", words)) == minicar_live.WORDS
assert set(re.findall(r'maxlength="(\d+)"', open(os.path.join(common.ROOT, 'app/static/minicar.html'), encoding='utf-8').read())) == {str(minicar_live.SAY_MAX)}

print('OK test_games_minicar_live', flush=True)
os._exit(0)
