"""인테리어 함께 보기 (interior_live.py): 아바타 꾸밈 저장, /api/ledger/interior/live(SSE)로 같은 도면을 보는 사람의
들어옴·움직임·꾸밈·채팅·나감을 받음. 로그인이 있어야 하고, 들어와 있지 않으면 움직임·채팅을 받지 않음. 아바타 파일은 /avatar/ 아래 GLB·WebP만"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import tempfile, threading, socket, json, queue, re, http.client, urllib.request, urllib.error, time
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', ADMIN_PASSWORD='Secr3t!', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, ledger, interior, interior_live
interior_live.PING = 0.3   # 끊긴 연결을 빨리 알아채게

storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{port}'
API = '/api/ledger/interior'


def call(path, body=None, cookie=''):
    r = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None,
                               method='POST' if body is not None else 'GET',
                               headers={'Content-Type': 'application/json', 'Cookie': cookie})
    try:
        with urllib.request.urlopen(r) as res:
            return res.status, json.loads(res.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b'{}')


def status(path):
    try:
        with urllib.request.urlopen(BASE + path) as res:
            return res.status, res.headers.get('Content-Type'), len(res.read())
    except urllib.error.HTTPError as e:
        return e.code, None, 0


def login(name, password):
    r = urllib.request.Request(BASE + '/api/ledger/session', data=json.dumps({'action': 'login', 'name': name, 'password': password}).encode(),
                               method='POST', headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(r) as res:
        return (res.headers.get('Set-Cookie') or '').split(';')[0]


class Live:
    """SSE 연결 하나: 받은 소식을 (event, data)로 줄 세움"""
    def __init__(self, plan_id, cookie):
        self.c = http.client.HTTPConnection('127.0.0.1', port, timeout=10)
        self.c.request('GET', f'{API}/live?plan={plan_id}', headers={'Cookie': cookie})
        self.sock = self.c.sock
        self.res = self.c.getresponse()
        self.q = queue.Queue()
        if self.res.status == 200:
            threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        ev, data = None, None
        try:
            for raw in self.res:
                line = raw.decode('utf-8').rstrip('\n')
                if line.startswith('event: '):
                    ev = line[7:]
                elif line.startswith('data: '):
                    data = json.loads(line[6:])
                elif line == '' and ev:
                    self.q.put((ev, data))
                    ev, data = None, None
        except (OSError, ValueError):
            pass

    def get(self, want):
        """want 소식이 올 때까지 (다른 소식은 건너뜀)"""
        end = time.time() + 5
        while time.time() < end:
            ev, data = self.q.get(timeout=end - time.time())
            if ev == want:
                return data
        raise AssertionError(f'{want} 소식이 안 옴')

    def close(self):
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass          # 서버가 먼저 끊음
        self.sock.close()


# ---- 아바타 파일: /avatar/ 아래 캐릭터·동작·그림만, 오래 보관
st, ct, n = status('/avatar/knit.glb')
assert st == 200 and ct == 'model/gltf-binary' and n > 10000
assert status('/avatar/moves.glb')[0] == 200
for name in interior_live.CHARS:
    assert status(f'/avatar/{name}.glb')[0] == 200, name
    assert status(f'/avatar/{name}_run.glb')[0] == 200, name   # 걷기·뛰기 동작 (없으면 아바타가 안 나옴)
    raw = open(os.path.join(os.path.dirname(web_server.__file__), 'static', 'avatar', f'{name}_run.glb'), 'rb').read()
    assert {a['name'] for a in json.loads(raw[20:20 + int.from_bytes(raw[12:16], 'little')])['animations']} == {'Walk_A', 'Runing_A'}, name
    for k in ('c', 'n', 'h', 't'):   # 색 · 요철 · 머리카락 자리 · 얼굴 그림
        assert status(f'/avatar/{name}_{k}.webp')[:2] == (200, 'image/webp'), (name, k)
for bad in ('/avatar/nope.glb', '/avatar/../web_server.py', '/avatar/%2e%2e/x.glb', '/avatar/knit.js', '/avatar/README.md'):
    assert status(bad)[0] == 404, bad
# 화면이 아는 캐릭터와 서버가 받는 캐릭터가 같음
js = open(os.path.join(os.path.dirname(interior_live.__file__), 'static', 'interior-avatar.js'), encoding='utf-8').read()
assert tuple(re.findall(r"^  (\w+): \['", js[js.index('const WHO = {'):js.index('export const CHARS')], re.M)) == interior_live.CHARS
assert status('/vendor/three/addons/loaders/GLTFLoader.js')[0] == 200 and status('/vendor/three/addons/utils/SkeletonUtils.js')[0] == 200

# ---- 로그인 없으면 거절
assert call(f'{API}/live?plan=1')[0] == 401
assert call(API, {'action': 'avatar', 'look': {'char': 'knit', 'hair': ''}})[0] == 401

from common import owner_login
owner_login()   # 원래 관리자 비밀번호를 정함 (관리자 암호는 없어요)
admin = login('임기범', 'Secr3t!')
ledger.signup('예예', 'pw1234')
ledger.approve(next(p['id'] for p in ledger.people()['pending'] if p['name'] == '예예'))
yeye = login('예예', 'pw1234')
PLAN = {'room': {'w': 400, 'd': 350, 'h': 240, 'floor': 'oak', 'wall': '#f3ede4', 'shape': 'rect', 'cut': {'pos': 'fr', 'w': 150, 'd': 120, 'off': None}},
        'nextId': 1, 'openings': [], 'items': [], 'parts': []}
pid = call(API, {'action': 'add', 'name': '우리 집', 'data': PLAN}, admin)[1]['plan']['id']

# ---- 아바타: 처음엔 정해 준 일상 캐릭터, 고르면 저장, 정해진 캐릭터·색만
look = call(API, cookie=yeye)[1]['avatar']
assert look['char'] in interior_live.CHARS and look['hair'] == '', look
st, r = call(API, {'action': 'avatar', 'look': {'char': 'shirt', 'hair': '#AA3300'}}, yeye)
assert st == 200 and r['look'] == {'char': 'shirt', 'hair': '#aa3300'}, r
assert call(API, cookie=yeye)[1]['avatar'] == {'char': 'shirt', 'hair': '#aa3300'}
for bad in ({'char': '../x', 'hair': ''}, {'char': 'knit', 'hair': 'red'}, {'char': 'knit', 'hair': '#12345'},
            {'char': 'knit', 'hair': 3}, 'x', None):
    assert call(API, {'action': 'avatar', 'look': bad}, yeye)[0] == 400, bad

# 예전 만화 캐릭터로 저장해 둔 모습은 비슷한 새 캐릭터로 (머리색은 그대로)
assert set(interior_live.OLD_CHARS.values()) <= set(interior_live.CHARS)
from storage import _db
with _db() as conn, conn:
    conn.execute("UPDATE interior_avatars SET look = ?", (json.dumps({'char': 'Character_4_1_1', 'hair': '#5b7fd6'}),))
assert call(API, cookie=yeye)[1]['avatar'] == {'char': 'grandma', 'hair': '#5b7fd6'}
assert call(API, {'action': 'avatar', 'look': {'char': 'PoliceMan_A_4_1', 'hair': '#AA3300'}}, yeye)[1]['look'] == {'char': 'shirt', 'hair': '#aa3300'}

# ---- 들어와 있지 않으면 움직임·채팅 안 받음, 없는 도면은 거절
assert call(API, {'action': 'move', 'id': pid, 'x': 10, 'z': 10, 'yaw': 0, 'a': 'idle'}, yeye)[0] == 400
assert call(API, {'action': 'chat', 'id': pid, 'text': '안녕'}, yeye)[0] == 400
assert call(f'{API}/live?plan=9999', cookie=yeye)[0] == 400 and call(f'{API}/live?plan=x', cookie=yeye)[0] == 400

# ---- 함께 보기: 예예가 들어오고, 기범이 들어오면 서로 보임
a = Live(pid, yeye)
assert a.res.status == 200 and a.res.getheader('Content-Type').startswith('text/event-stream')
h = a.get('hello')
assert h['me'] == ledger.user_for_token(yeye.split('=', 1)[1])['id'] and [p['name'] for p in h['people']] == ['예예'] and h['chat'] == []
assert call(API, {'action': 'move', 'id': pid, 'x': 120, 'z': 80.5, 'yaw': 1.2, 'a': 'walk'}, yeye)[0] == 200
b = Live(pid, admin)
h = b.get('hello')
people = {p['name']: p for p in h['people']}
assert set(people) == {'예예', '임기범'} and people['예예']['pos'] == {'x': 120, 'z': 80.5, 'yaw': 1.2, 'a': 'walk'}
assert people['예예']['look']['char'] == 'shirt'
j = a.get('join')
assert j['name'] == '임기범' and j['pos'] is None

# 움직임: 다른 사람에게만, 틀린 값은 거절
assert call(API, {'action': 'move', 'id': pid, 'x': 200, 'z': 100, 'yaw': -0.5, 'a': 'run'}, admin)[0] == 200
m = a.get('move')
assert (m['x'], m['z'], m['a']) == (200, 100, 'run')
for bad in ({'x': 'a', 'z': 1}, {'x': 1, 'z': 1, 'a': 'dance'}, {'x': 1e9, 'z': 1}, {'x': True, 'z': 1}):
    assert call(API, {'action': 'move', 'id': pid, **bad}, admin)[0] == 400, bad

# 앉기·눕기: 앉은 높이 y도 함께 (서 있으면 안 붙음), 누가 앉은 자리에는 못 앉고 옆자리는 됨. 일어나면 비고, 그새 뺏긴 자리로는 다시 못 들어옴
time.sleep(0.1)
aid, yid = (ledger.user_for_token(c.split('=', 1)[1])['id'] for c in (admin, yeye))
sit = lambda who, x, z=100, **k: call(API, {'action': 'move', 'id': pid, 'x': x, 'z': z, 'yaw': 0, 'a': 'sit', 'y': 42, **k}, who)
assert sit(admin, 200) == (200, {'ok': True}) or 'taken' not in sit(admin, 200)[1]
m = a.get('move')
assert (m['a'], m['y'], m['x']) == ('sit', 42, 200), m
assert sit(yeye, 212, 108)[1]['taken'] is True and interior_live.HUB.pos[(pid, yid)]['a'] == 'walk'
assert 'taken' not in sit(yeye, 260)[1] and interior_live.HUB.pos[(pid, yid)] == {'x': 260, 'z': 100, 'yaw': 0, 'a': 'sit', 'y': 42}
time.sleep(0.1)
assert 'taken' not in sit(yeye, 215)[1] and interior_live.HUB.pos[(pid, yid)]['x'] == 215   # 앉은 채 소파가 옮겨져 따라가는 것은 잠깐 겹쳐도 됨
assert 'taken' not in call(API, {'action': 'move', 'id': pid, 'x': 210, 'z': 100, 'yaw': 0, 'a': 'idle'}, yeye)[1]   # 서 있는 것은 상관없음
for bad in ({'y': -1}, {'y': 9999}, {'y': 'a'}, {'a': 'sleep'}):
    assert sit(admin, 200, **bad)[0] == 400, bad
with interior_live.HUB.lock:   # 앉은 채 나갔던 사람이 돌아올 때 쓰는 확인
    assert interior_live.HUB._seat_taken(pid, 777, {'x': 201, 'z': 100, 'yaw': 0, 'a': 'loll', 'y': 42}) and not interior_live.HUB._seat_taken(pid, aid, {'x': 201, 'z': 100, 'yaw': 0, 'a': 'loll', 'y': 42})
time.sleep(0.1)
assert call(API, {'action': 'move', 'id': pid, 'x': 200, 'z': 100, 'yaw': -0.5, 'a': 'run'}, admin)[0] == 200 and 'y' not in interior_live.HUB.pos[(pid, aid)]
assert 'taken' not in sit(yeye, 212, 108)[1] and interior_live.HUB.pos[(pid, yid)]['x'] == 212   # 비었으니 앉음
# 화면의 자세 이름과 서버의 이름이 같은지
assert set(re.findall(r'^  (\w+): \{ hip:', open(os.path.join(common.APP_DIR, 'static', 'interior-pose.js'), encoding='utf-8').read(), re.M)) == set(interior_live.POSED)

# 꾸밈을 바꾸면 들어와 있는 사람에게 알림
time.sleep(0.1)
assert call(API, {'action': 'avatar', 'look': {'char': 'grandpa', 'hair': ''}}, admin)[0] == 200
assert a.get('look')['look']['char'] == 'grandpa'

# 채팅: 모두에게(보낸 사람 포함), 공백은 하나로·길이 제한, 빈 말은 거절, 너무 빨리 보내면 거절
st, r = call(API, {'action': 'chat', 'id': pid, 'text': '  소파는   여기 <b>어때</b>  '}, admin)
assert st == 200 and r['chat']['text'] == '소파는 여기 <b>어때</b>', r
assert a.get('chat')['text'] == '소파는 여기 <b>어때</b>' and b.get('chat')['name'] == '임기범'
assert call(API, {'action': 'chat', 'id': pid, 'text': '또'}, admin)[0] == 400       # 0.4초 안에 또
time.sleep(0.5)
assert call(API, {'action': 'chat', 'id': pid, 'text': '   '}, admin)[0] == 400
st, r = call(API, {'action': 'chat', 'id': pid, 'text': '가' * 500}, yeye)
assert st == 200 and len(r['chat']['text']) == interior_live.CHAT_LEN
# 다시 들어오면 지난 채팅을 받음
c = Live(pid, yeye)
assert [x['name'] for x in c.get('hello')['chat']] == ['임기범', '예예']
c.close()

# 나감: 같은 사람의 다른 창이 남아 있으면 나가지 않음, 마지막 창이 닫히면 leave
time.sleep(0.3)
assert call(API, {'action': 'move', 'id': pid, 'x': 50, 'z': 60, 'yaw': 0, 'a': 'idle'}, yeye)[0] == 200
a.close()
assert b.get('leave')['id'] == ledger.user_for_token(yeye.split('=', 1)[1])['id']
assert call(API, {'action': 'move', 'id': pid, 'x': 50, 'z': 60, 'yaw': 0, 'a': 'idle'}, yeye)[0] == 400
# 다시 들어오면 마지막 자리
a = Live(pid, yeye)
me = next(p for p in a.get('hello')['people'] if p['name'] == '예예')
assert (me['pos']['x'], me['pos']['z']) == (50, 60), me

# ---- 함께 고치기: 바뀐 것만 보내면 도면에 합쳐 저장하고, 보는 사람 모두에게 edit 소식 (보낸 창은 cid로 알아봄)
yid = ledger.user_for_token(yeye.split('=', 1)[1])['id']
rev0 = call(f'{API}?id={pid}', cookie=admin)[1]['plan']['rev']
assert me is not None and a.q is not None
SOFA = {'id': 5, 'type': 'sofa', 'name': '소파', 'w': 200, 'd': 88, 'h': 80, 'color': '#D98F6A', 'x': 100, 'z': 100, 'y': 0, 'rot': 0}
st, r = call(API, {'action': 'edit', 'id': pid, 'cid': 'abc1', 'nextId': 6, 'ops': [{'k': 'items', 'id': 5, 'v': SOFA, 'n': True}]}, yeye)
assert st == 200 and r['rev'] == rev0 + 1 and r['remap'] == {} and r['nextId'] == 6, r
assert r['ops'][0]['v']['color'] == '#d98f6a'          # 서버가 다듬은 값
e = b.get('edit')
assert e['uid'] == yid and e['cid'] == 'abc1' and e['rev'] == rev0 + 1 and e['ops'][0]['k'] == 'items' and e['ops'][0]['id'] == 5, e
assert a.get('edit')['cid'] == 'abc1'                  # 보낸 사람에게도 (다른 창이 받게)
# 동시에 같은 번호로 넣으면 늦은 쪽에 새 번호
LAMP = {**SOFA, 'type': 'lamp', 'name': '스탠드', 'w': 40, 'd': 40, 'h': 160}
st, r = call(API, {'action': 'edit', 'id': pid, 'nextId': 6, 'ops': [{'k': 'items', 'id': 5, 'v': LAMP, 'n': True}]}, admin)
assert st == 200 and r['remap'] == {'items:5': 6} and r['ops'][0]['id'] == 6 and r['nextId'] == 7, r
# 서로 다른 것을 고치면 둘 다 남음 (rev를 보지 않음 → 충돌 알림 없음)
call(API, {'action': 'edit', 'id': pid, 'ops': [{'k': 'items', 'id': 5, 'v': {**SOFA, 'x': 150}}]}, yeye)
call(API, {'action': 'edit', 'id': pid, 'ops': [{'k': 'items', 'id': 6, 'v': {**LAMP, 'id': 6, 'z': 200}}]}, admin)
items = {i['id']: i for i in call(f'{API}?id={pid}', cookie=admin)[1]['plan']['data']['items']}
assert items[5]['x'] == 150 and items[6]['z'] == 200 and items[5]['type'] == 'sofa', items
# 지운 것을 다른 사람이 고치면 버림 (지운 쪽이 이김), 방 전체 바꾸기
st, r = call(API, {'action': 'edit', 'id': pid, 'ops': [{'k': 'items', 'id': 6, 'v': None}]}, yeye)
assert st == 200 and r['ops'] == [{'k': 'items', 'id': 6, 'v': None}], r
call(API, {'action': 'edit', 'id': pid, 'ops': [{'k': 'items', 'id': 6, 'v': {**LAMP, 'id': 6, 'x': 300}}]}, admin)
room = {**PLAN['room'], 'w': 420}
st, r = call(API, {'action': 'edit', 'id': pid, 'ops': [{'k': 'room', 'v': room}]}, admin)
assert st == 200 and r['ops'][0]['v']['w'] == 420
got = call(f'{API}?id={pid}', cookie=admin)[1]['plan']
assert [i['id'] for i in got['data']['items']] == [5] and got['data']['room']['w'] == 420 and got['rev'] == r['rev'], got
# 틀린 것은 거절하고 저장하지 않음
for bad in ([], 'x', [{'k': 'nope', 'id': 1, 'v': {}}], [{'k': 'items', 'id': 7, 'v': {**SOFA, 'type': 'rocket'}, 'n': True}],
            [{'k': 'room', 'v': None}], [{'k': 'items', 'id': -1, 'v': None}], [{'k': 'items', 'id': 5, 'v': 3}]):
    assert call(API, {'action': 'edit', 'id': pid, 'ops': bad}, admin)[0] == 400, bad
assert call(API, {'action': 'edit', 'id': pid, 'cid': '<x>', 'ops': [{'k': 'items', 'id': 5, 'v': None}]}, admin)[0] == 400
assert call(f'{API}?id={pid}', cookie=admin)[1]['plan']['rev'] == r['rev']
assert call(API, {'action': 'edit', 'id': 9999, 'ops': [{'k': 'room', 'v': room}]}, admin)[0] == 400
assert call(API, {'action': 'edit', 'id': pid, 'ops': [{'k': 'room', 'v': room}]})[0] == 401
# 도면 전체 저장(덮어쓰기)은 reload 소식
cur = call(f'{API}?id={pid}', cookie=admin)[1]['plan']
st, r = call(API, {'action': 'save', 'id': pid, 'data': cur['data'], 'rev': cur['rev']}, admin)
assert st == 200 and a.get('reload')['rev'] == r['rev']

# ---- 잡고 있는 가구: 다른 사람에게만, 들어오는 사람은 hello로, 나가면 놓음
time.sleep(0.1)
assert call(API, {'action': 'hold', 'id': pid, 'what': 'i5'}, yeye)[0] == 200
hd = b.get('hold')
assert hd == {'id': yid, 'what': 'i5'}, hd
time.sleep(0.1)
assert call(API, {'action': 'hold', 'id': pid, 'what': 'i5', 'x': 120, 'z': 90, 'rot': 90}, yeye)[0] == 200
hd = b.get('hold')
assert (hd['x'], hd['z'], hd['rot']) == (120, 90, 90), hd
for bad in ({'what': 'x5'}, {'what': 'i'}, {'what': 5}, {'what': 'i5', 'x': 'a', 'z': 1}):
    assert call(API, {'action': 'hold', 'id': pid, **bad}, yeye)[0] == 400, bad
c = Live(pid, admin)
h = c.get('hello')
assert h['holds'] == [{'id': yid, 'what': 'i5', 'x': 120, 'z': 90, 'rot': 90}] and h['rev'] == r['rev'], h
c.close()
assert call(API, {'action': 'hold', 'id': pid, 'what': None}, yeye)[0] == 200
assert b.get('hold') == {'id': yid, 'what': None}
assert call(API, {'action': 'hold', 'id': pid, 'what': 'i5'}, yeye)[0] == 200
b.get('hold')
assert call(API, {'action': 'hold', 'id': pid, 'what': 'i5'})[0] == 401
assert call(API, {'action': 'hold', 'id': 9999, 'what': 'i5'}, yeye)[0] == 400
a.close()
b.get('leave')
assert not any(k[1] == yid for k in interior_live.HUB.holds)
a = Live(pid, yeye)
assert a.get('hello')['holds'] == []

# ---- 걸어 보기 문: 연 문은 다른 사람에게 door 소식, 들어오는 사람은 hello의 doors로, 모두 나가면 다시 닫힘
assert call(API, {'action': 'door', 'id': pid, 'what': 'p3', 'open': True}, yeye)[0] == 200
assert b.get('door') == {'id': yid, 'what': 'p3', 'open': True}
time.sleep(0.2)
assert call(API, {'action': 'door', 'id': pid, 'what': 'o9', 'open': True}, admin)[0] == 200
assert a.get('door')['what'] == 'o9'
for bad in ({'what': 'i5', 'open': True}, {'what': 'p', 'open': True}, {'what': 'p3', 'open': 1}, {'what': 3, 'open': True}):
    assert call(API, {'action': 'door', 'id': pid, **bad}, yeye)[0] == 400, bad
c = Live(pid, admin)
assert c.get('hello')['doors'] == ['o9', 'p3']
c.close()
time.sleep(0.2)
assert call(API, {'action': 'door', 'id': pid, 'what': 'o9', 'open': False}, yeye)[0] == 200
assert b.get('door') == {'id': yid, 'what': 'o9', 'open': False}
assert interior_live.HUB.doors[pid] == {'p3'}
assert call(API, {'action': 'door', 'id': pid, 'what': 'p3', 'open': True})[0] == 401
assert call(API, {'action': 'door', 'id': 9999, 'what': 'p3', 'open': True}, yeye)[0] == 400

# 채팅은 도면마다 최근 것만 남김
with storage._db() as conn, conn:
    conn.executemany("INSERT INTO interior_chat(plan_id, user_id, name, text, created_at) VALUES(?, 1, 'x', 't', '2026')", [(pid,)] * 250)
time.sleep(0.5)
assert call(API, {'action': 'chat', 'id': pid, 'text': '끝'}, yeye)[0] == 200
with storage._db() as conn:
    assert conn.execute("SELECT COUNT(*) FROM interior_chat WHERE plan_id = ?", (pid,)).fetchone()[0] == interior_live.CHAT_KEEP

# 도면을 지우면 연결이 끊기고 채팅도 지움
pid2 = call(API, {'action': 'add', 'name': '둘째', 'data': PLAN}, admin)[1]['plan']['id']
assert call(API, {'action': 'delete', 'id': pid}, admin)[0] == 200
end = time.time() + 5
while time.time() < end and any(c.plan == pid for c in interior_live.HUB.conns):
    time.sleep(0.05)
assert not any(c.plan == pid for c in interior_live.HUB.conns)
with storage._db() as conn:
    assert conn.execute("SELECT COUNT(*) FROM interior_chat").fetchone()[0] == 0
b.close()
print('test_interior_live OK')
