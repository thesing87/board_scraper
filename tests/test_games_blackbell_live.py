"""검은 종 함께 하기의 서버 (blackbell_live.py, /api/games/blackbell/live): 마을에 들어오기, 내려가며 묻기, 함께 가기·나오기, 움직임 옮겨 주기(뒤늦은 것은 버림),
괴물을 움직이는 주인 바꾸기, 층의 모습을 통째로 받기, 함께 간 나락의 순위, 말하기, 끊김·다른 창, 권한과 이상한 값 막기"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import json, tempfile, threading, socket, time, http.client
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, accounts, blackbell, blackbell_live
from storage import _db

storage.init_db()
blackbell_live.PING, blackbell_live.GRACE, blackbell_live.QUIET = .1, .8, .5
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
threading.Thread(target=web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer).serve_forever, daemon=True).start()
HUB, API = blackbell_live.HUB, '/api/games/blackbell/live'


def ask(method, path, token=None, body=None):
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=10)
    c.request(method, path, json.dumps(body) if body is not None else None, {'Content-Type': 'application/json', **({'Cookie': f'board_session={token}'} if token else {})})
    r = c.getresponse(); return r.status, json.loads(r.read().decode('utf-8'))


class Player:
    """브라우저 창 하나: 소식을 받아 쌓아 둠"""
    def __init__(self, login_id):
        self.token = common.member_login(login_id=login_id, features=['yeye', 'games']); self.user = accounts.user_for_token(self.token); self.id = self.user['id']; self.name = self.user['name']; self.news = []; self.key = ''; self.n = 0

    def listen(self, cid='win1'):
        c = http.client.HTTPConnection('127.0.0.1', port, timeout=10); c.request('GET', f'{API}?cid={cid}', headers={'Cookie': f'board_session={self.token}'})
        self.sock = c.sock; res = c.getresponse()
        if res.status != 200:
            return res.status, json.loads(res.read().decode('utf-8'))
        self.news = news = []; threading.Thread(target=self._read, args=(res, news), daemon=True).start()
        hello = self.wait('hello'); self.key = hello['key']; return 200, hello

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

    def tell(self, **body):
        return ask('POST', API, None, {'k': self.key, **body})

    def ok(self, **body):
        status, out = self.tell(**body); assert status == 200, out
        return out

    def bad(self, word, **body):
        status, out = self.tell(**body); assert status == 400 and word in out['message'], (status, out)

    def wait(self, event, ok=lambda x: True, sec=4):
        end = time.time() + sec
        while time.time() < end:
            for e, x in reversed(self.news):
                if e == event and ok(x): return x
            time.sleep(.01)
        raise AssertionError((event, self.news[-3:]))

    def town(self, ok=lambda x: True):
        """마지막으로 들은 마을의 모습이 ok가 될 때까지"""
        end, now = time.time() + 4, None
        while time.time() < end:
            now = next((x for e, x in reversed(self.news) if e in ('folk', 'hello')), None)
            if now and ok(now): return now
            time.sleep(.01)
        raise AssertionError(now)

    def move(self, **more):
        self.n += 1; return self.ok(n=self.n, p=[self.n] + [0] * 14, **more)

    def count(self, event): return sum(e == event for e, _ in self.news)

    def drop(self): self.sock.shutdown(socket.SHUT_RDWR)


mom, dad, kid, gran, uncle = (Player(x) for x in ('mom1', 'dad1', 'kid1', 'gran1', 'uncle1'))
crew_of = lambda v, p: next((c for c in v['crews'] if p.id in c['who']), {})

# 1) 권한: 로그인하지 않았거나 게임 기능이 없으면 못 들어옴, 열쇠가 없으면 아무 일도 못 함
assert ask('GET', f'{API}?cid=w1')[0] == 401
no = common.member_login(login_id='nogame', features=['yeye']); assert ask('GET', f'{API}?cid=w1', no)[0] == 403
assert mom.listen('')[0] == 400 and mom.listen('a%20b')[0] == 400
for k in ('', 'x' * 24, None, 5): assert ask('POST', API, mom.token, {'k': k, 'out': 1})[0] == 400

# 2) 마을: 들어오면 서로 보이고 망토 색이 다름, 움직임을 옮겨 줌
status, hello = mom.listen(); assert status == 200 and hello['me'] == mom.id and hello['crews'] == [] and [q['name'] for q in hello['folk']] == [mom.name]
_, hello = dad.listen(); assert len(hello['folk']) == 2 and len({q['hue'] for q in hello['folk']}) == 2
mom.town(lambda v: len(v['folk']) == 2)
mom.move(c='', g=0); who, d = dad.wait('t'); assert who == mom.id and d['p'][0] == 1 and 'e' not in d
mom.ok(card={'lv': 12, 'look': 'ember', 'shield': 'shield1', 'far': 5}); dad.town(lambda v: v['folk'][0]['lv'] == 12 and v['folk'][0]['look'] == 'ember')
for c in ({'lv': 0, 'look': 'a', 'shield': '', 'far': 1}, {'lv': 1, 'look': '<b>', 'shield': '', 'far': 1}, {'lv': 1, 'look': 'a', 'far': 1}, {'lv': True, 'look': 'a', 'shield': '', 'far': 1}, 5): mom.bad('모습', card=c)

# 3) 내려가며 묻기 → 함께 가기 → 주인에게 층의 모습을 달라고 함 → 온 사람에게만 감
out = mom.ok(go={'d': 4, 's': 77, 'ask': True}); assert out['host'] and out['crew']['who'] == [mom.id]; C = out['crew']['id']
assert dad.wait('call') == {'crew': C, 'id': mom.id, 'name': mom.name, 'd': 4, 'tr': 0, 'n': 0} and mom.count('call') == 0
out = dad.ok(join=C); assert not out['host'] and out['crew']['who'] == [mom.id, dad.id] and out['crew']['host'] == mom.id and out['crew']['s'] == 77
assert mom.wait('need') == {'id': dad.id}
mom.ok(full={'g': 0, 'hello': 1}, to=dad.id); assert dad.wait('full') == {'crew': C, 'full': {'g': 0, 'hello': 1}}
dad.ok(full={'x': 1}, to=mom.id); time.sleep(.1); assert mom.count('full') == 0          # 주인이 아닌 사람은 보낼 수 없음

# 4) 던전의 움직임: 괴물(w)은 주인 것만, o는 주인에게만. 겹친 차례와 다른 곳의 것은 버림
kid.listen(); kid.ok(join=C)
mom.move(c=C, g=0, e=[['a']], w={'f': [1]}, o=[9]); _, d = dad.wait('t', lambda x: x[0] == mom.id and 'w' in x[1]); assert d['e'] == [['a']] and 'o' not in d
dad.move(c=C, g=0, e=[], w={'f': [2]}, o=[['hit', 3, 10]]); _, d = mom.wait('t', lambda x: x[0] == dad.id and 'o' in x[1]); assert d['o'] == [['hit', 3, 10]] and 'w' not in d
_, d = kid.wait('t', lambda x: x[0] == dad.id); assert 'o' not in d and 'w' not in d
have = mom.count('t'); dad.ok(n=dad.n, p=[0] * 15, c=C); dad.ok(n=dad.n + 1, p=[0] * 15, c='없는곳'); dad.n += 1; time.sleep(.15); assert mom.count('t') == have
for b in ({'n': -1, 'p': [0] * 15}, {'n': 99, 'p': [0] * 14}, {'n': 99, 'p': [0.5] * 15}, {'n': 99, 'p': [10 ** 9] * 15}, {'n': 99}, {'n': 'a', 'p': [0] * 15}): dad.bad('자리', **b)

# 5) 네 명까지, 마을에 있는 사람에게는 던전의 움직임이 가지 않음
gran.listen(); uncle.listen(); gran.ok(join=C); uncle.bad('4명', join=C); uncle.bad('끝난', join='zz'); uncle.bad('끝난', join=5)
gran.ok(out=1); have = uncle.count('t'); mom.move(c=C, g=0); time.sleep(.1); assert uncle.count('t') == have

# 6) 주인이 나가거나 조용하거나 화면을 가리면 다음 사람이 주인
dad.ok(away=True); mom.ok(out=1); v = kid.town(lambda v: crew_of(v, kid).get('host') == kid.id); assert crew_of(v, kid)['who'] == [dad.id, kid.id]      # 화면을 가린 아빠는 건너뜀
dad.ok(away=False); time.sleep(.6); dad.move(c=C, g=0); dad.town(lambda v: crew_of(v, dad).get('host') == dad.id)                                       # 아이가 조용함
kid.ok(out=1); dad.ok(out=1); mom.town(lambda v: v['crews'] == [])

# 7) 다음 층: 누가 먼저 눌러도 같은 곳으로 모임. 다른 층을 고르면 따로
out = mom.ok(go={'d': 5, 's': 1}); A = out['crew']['id']; dad.ok(join=A); mom.ok(out=1); dad.ok(out=1)
B = dad.ok(go={'d': 6, 's': 2, 'from': A})['crew']['id']; out = mom.ok(go={'d': 6, 's': 3, 'from': A}); assert out['crew']['id'] == B and out['crew']['s'] == 2 and not out['host']
assert kid.ok(go={'d': 7, 's': 3, 'from': A})['crew']['id'] != B; kid.ok(out=1)
assert kid.ok(go={'d': 6, 's': 3, 'tr': 1, 'from': A})['crew']['id'] != B; kid.ok(out=1)      # 같은 층이라도 시련의 단계가 다르면 따로
for g in ({'d': 0, 's': 1}, {'d': 13, 's': 1}, {'d': 1, 's': 1, 'tr': 10}, {'d': 1, 's': 1, 'tr': -1}, {'d': 1, 's': 1, 'tr': '1'}, {'a': {'n': 3, 'r': 1, 'q': 1, 'f': 1}, 's': 1, 'tr': 1}, {'d': 1}, {'d': 1, 's': -1}, {'a': {'n': 0, 'r': 0, 'q': 1, 'f': 1}, 's': 1}, {'a': {'n': 3, 'r': 4, 'q': 1, 'f': 1}, 's': 1}, {'a': {'n': 3, 'r': 1, 'q': 1, 'f': 4}, 's': 1}, 5): kid.bad('없는 곳', go=g)
mom.ok(out=1); dad.ok(out=1)

# 8) 나락: 혼자 간 곳에는 못 들어가고 묻지도 않음. 함께 가면 다음 깊이마다 순위에 남음 (혼자는 안 남음)
pit = lambda n, f=1: {'n': n, 'r': 1, 'q': 2, 'f': f}
have = dad.count('call'); S = mom.ok(go={'a': pit(1), 's': 5, 'shut': True, 'ask': True})['crew']['id']; dad.bad('혼자', join=S); assert dad.count('call') == have; mom.ok(out=1)
P = mom.ok(go={'a': pit(1), 's': 5, 'ask': True})['crew']['id']; assert dad.wait('call', lambda x: x['n'] == 1)['crew'] == P
mom.ok(stage={**pit(2), 's': 6}); rows = lambda p: ask('GET', '/api/games/blackbell', p.token)[1]['pit']
assert rows(mom)['pals'] == []                                                        # 아직 혼자
dad.ok(join=P); dad.bad('다음 깊이', stage={**pit(3), 's': 7}); mom.bad('다음 깊이', stage={**pit(9), 's': 7}); out = mom.ok(stage={**pit(3), 's': 7}); assert out['crew']['a'] == pit(3) and out['crew']['s'] == 7
assert rows(mom)['pals'] == [{'names': [n for _, n in sorted([(mom.id, mom.name), (dad.id, dad.name)])], 'depth': 3, 'me': True}] and rows(kid)['pals'][0]['me'] is False and rows(mom)['rows'] == []
blackbell.together([dad.id, mom.id], 2); assert rows(mom)['pals'][0]['depth'] == 3; blackbell.together([mom.id, kid.id, dad.id], 5); assert [r['depth'] for r in rows(kid)['pals']] == [5, 3]
blackbell.together([mom.id, mom.id], 50); blackbell.together([mom.id, kid.id], 0); assert len(rows(kid)['pals']) == 2
with _db() as conn, conn: conn.execute("INSERT INTO blackbell_pals VALUES('2020-01-06', ?, 40, 'x')", (f'{mom.id},{dad.id}',))
assert len(rows(mom)['pals']) == 2
mom.ok(out=1); dad.ok(out=1)

# 9) 말하기: 같은 곳에 있는 사람에게만, 던전에서는 고른 말만, 너무 많이는 못 함
mom.ok(say='  안녕\n하세요  '); assert dad.wait('say') == {'id': mom.id, 'name': mom.name, 'say': '안녕 하세요'}; mom.wait('say')
for w in ('', '   ', 'a' * 61, 8, -1, True, None, ['a']): mom.bad('말' if type(w) is not str else '60자', say=w)
Q = dad.ok(go={'d': 1, 's': 1})['crew']['id']; dad.bad('고른 말', say='글'); have = mom.count('say'); dad.ok(say=2); dad.wait('say', lambda x: x['say'] == 2); time.sleep(.1); assert mom.count('say') == have; dad.ok(out=1)
for _ in range(4): mom.ok(say=1)
mom.bad('천천히', say=1)

# 10) 끊겼다가 같은 창으로 다시 이으면 하던 그대로, 오래 끊기면 나감, 다른 창으로 들어오면 앞의 창을 내보냄
R = mom.ok(go={'d': 2, 's': 9})['crew']['id']; dad.ok(join=R); key = mom.key; mom.drop(); dad.town(lambda v: crew_of(v, dad).get('host') == dad.id and next(q for q in v['folk'] if q['id'] == mom.id)['away'])
_, hello = mom.listen(); assert mom.key == key and crew_of(hello, mom)['id'] == R
mom.drop(); dad.town(lambda v: all(q['id'] != mom.id for q in v['folk'])); mom.bad('들어와 있지', out=1)
_, hello = mom.listen('win2'); assert crew_of(hello, mom) == {}
old = mom.news; mom.listen('win3'); end = time.time() + 3
while ('closed', None) not in old and time.time() < end: time.sleep(.02)
assert any(e == 'bye' for e, _ in old) and ('closed', None) in old
mom.ok(bye=1); dad.town(lambda v: all(q['id'] != mom.id for q in v['folk']))

# 11) 너무 잦으면 막음 (1초에 40번), 모르는 일은 거절
time.sleep(1.1)
hit = [dad.tell(out=1)[0] for _ in range(60)]; assert hit.count(200) == 40 and hit.count(400) == 20, hit
time.sleep(1.1); dad.bad('잘못된', nothing=1)
for p in (dad, kid, gran, uncle): p.ok(bye=1)
assert HUB.folk == [] and HUB.keys == {} and HUB.crews == {}
print('검은 종 함께 하기 서버 시험 통과')
