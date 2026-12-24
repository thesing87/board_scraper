"""게임 '거실 그랑프리'의 함께 달리기: 방에 모여 출발선에 서고, 같은 순간에 출발해 서로의 차를 보며 달려요. 기록·동전은 minicar.py

- 화면이 /api/games/minicar/live?room=ID&cid=창 이름 을 SSE(EventSource)로 열어 두면 방의 소식을 받음: hello · room(방의 모습 전체) · start · m(차의 자리) · say(누가 한 말) · mark(지난 대화에 끼는 줄) · bye
- 방은 POST /api/games/minicar/live {action: gather, room, track}로 찾거나 엶. 손님 주소(guests.py)로 들어온 사람은 혼자만 달림
- 보내는 것은 POST /api/games/minicar/live {k: 열쇠, …}: ready · track · m · say · done · quit · leave. 로그인은 들어올 때 한 번만 확인하고
  그때 준 열쇠로 그 사람을 알아봄 (한 사람이 1초에 8번 보내므로, 그때마다 DB를 읽으면 NAS에 무거움)
- 차는 저마다 자기 기기에서 몰고 서버는 자리를 옮겨 주기만 함. 시간도 자기 기기에서 재므로 연결이 느려도 기록은 그대로
- 방과 그 방의 지난 대화(LOG개)는 메모리에만 있음 (모두 나가거나 서버를 다시 켜면 없어짐). 연결이 끊겨도 GRACE초 동안은 자리를 남겨 두어, 다시 이어지면 그대로 달림
- 두 사람 이상이 모두 준비하면 출발. 출발선의 앞자리는 지난 판에 늦게 들어온 사람부터"""
import secrets
import threading
import time

import minicar
from games import GameError
from interior_live import CID_RE, Conn

SEATS = 4                      # 한 방의 사람
ROOMS_MAX = 12                 # 서버 전체의 방 (연결은 많아야 SEATS배)
COUNT = 4.0                    # 초, 모두 준비한 뒤 출발까지 (차를 받아 놓고 3·2·1을 셈)
GRACE = 8                      # 초, 연결이 끊긴 사람의 자리를 남겨 두는 동안
EMPTY = 15                     # 초, 열기만 하고 아무도 들어오지 않은 방을 두는 동안
PING = 4                       # 초, 이만큼 보낼 게 없으면 빈 줄을 보내 끊긴 연결을 알아챔
GAP = 0.05                     # 초, 한 사람의 자리는 이보다 자주 받지 않음
RACES = 200                    # 달린 판을 이만큼 기억함 (아직 안 열린 길을 함께 달린 기록을 받을 때 씀)
MOVE = 13                      # 자리 한 번의 수: 차례, 시간, x, z, y, 보는 쪽, x·z·y로 가는 빠르기, 나아간 칸, 빠르기, 핸들, 표시
WORDS = 6                      # 달리는 동안 고르는 말의 수 (minicar-live.js의 WORDS와 같아야 함)
SAY_MAX, SAY_MOST, SAY_WINDOW = 60, 5, 6      # 한 번에 60자까지, 6초에 다섯 번까지
LOG = 50                       # 방마다 기억하는 지난 대화 (minicar-live.js의 LOG와 같아야 함)
JOINER = '\u200d'              # 그림 글자 여럿을 하나로 잇는 보이지 않는 글자


class Member:
    def __init__(self, user, car, opened):
        self.id, self.name, self.car, self.opened = user['id'], user['name'], car, opened
        self.state = 'room'            # room 모이는 중 · ready 준비됨 · race 달리는 중
        self.said = []                 # 요즘 말한 시각들 (너무 빨리 여러 번 보내는 것을 막음)
        self.enter('')

    def enter(self, cid):
        """새 창으로 들어옴: 열쇠를 새로 줌"""
        self.key, self.cid, self.conn, self.gone, self.seq, self.moved = secrets.token_urlsafe(18), cid, None, 0, -1, 0


class Room:
    def __init__(self, track):
        self.id, self.track, self.made = secrets.token_hex(4), track, time.monotonic()
        self.members = []              # 들어온 차례. 맨 앞이 길을 고르는 사람
        self.race = None               # 지금(또는 바로 앞) 판 {run, track, at, over, rows: [{id, name, car, ms, state}]}
        self.log, self.count = [], 0   # 지난 대화 [{n 차례, id, name, say} · {n, track} 달리기 시작 · {n, won, name} 그 판의 1등]

    def view(self):
        return {'id': self.id, 'track': self.track, 'members': [{'id': m.id, 'name': m.name, 'car': m.car, 'state': m.state} for m in self.members],
                'race': {k: self.race[k] for k in ('run', 'track', 'rows')} if self.race else None}

    def note(self, event, line):
        """지난 대화에 한 줄 더하고 모두에게 알림"""
        self.count += 1
        self.log = [*self.log, {'n': self.count, **line}][-LOG:]      # 새 목록: 들어온 사람에게 준 hello는 잠금 밖에서 보내므로
        self.send(event, self.log[-1])

    def row(self, user_id):
        return next((r for r in self.race['rows'] if r['id'] == user_id), None) if self.race else None

    def send(self, event, data, skip=None, only=None):
        for m in self.members:
            if m.conn and m.id != skip and (only is None or m.state == only):
                m.conn.put(event, data)


class Hub:
    def __init__(self):
        self.lock = threading.RLock()
        self.rooms = {}                # 방 번호 → Room
        self.keys = {}                 # 열쇠 → (Room, Member)
        self.races = {}                # 판 번호 → (길, {사람}) 오래된 것부터

    # ---- 안에서만 (lock을 잡고 부름)
    def _find(self, user_id):
        return next(((r, m) for r in self.rooms.values() for m in r.members if m.id == user_id), (None, None))

    def _news(self, room):
        room.send('room', room.view())

    def _remove(self, room, member, why='left'):
        self.keys.pop(member.key, None)
        if member.conn:
            member.conn.put('bye', {})
            member.conn.close()
        self._stop(room, member, why)
        room.members.remove(member)
        if not room.members:
            self.rooms.pop(room.id, None)
            return
        self._news(room)
        self._try_start(room)          # 준비하지 않던 사람이 나가면 남은 사람끼리

    @staticmethod
    def _stop(room, member, why):
        """달리던 사람이 그만둠 (quit) · 나감 (left)"""
        row = room.row(member.id)
        if member.state == 'race' and row and row['ms'] is None:
            row['state'] = why
            Hub._over(room)
        member.state = 'room'

    @staticmethod
    def _over(room):
        """모두 들어오거나 그만두었으면 지난 대화에 1등을 적음 (한 판에 한 번)"""
        race = room.race
        if race['over'] or any(r['state'] == 'race' for r in race['rows']):
            return
        race['over'] = True
        best = min((r for r in race['rows'] if r['ms'] is not None), key=lambda r: r['ms'], default=None)
        if best:
            room.note('mark', {'won': best['id'], 'name': best['name']})

    def _sweep(self):
        now = time.monotonic()
        for room in list(self.rooms.values()):
            for m in [m for m in room.members if not m.conn and now - m.gone > GRACE]:
                self._remove(room, m)
            if not room.members and now - room.made > EMPTY:
                self.rooms.pop(room.id, None)
            if room.race and now - room.race['at'] > minicar.SLOW / 1000 + COUNT:      # 너무 오래 달리는 판은 끝냄
                late = [m for m in room.members if m.state == 'race']
                for m in late:
                    self._stop(room, m, 'quit')
                if late:
                    self._news(room)

    def _try_start(self, room):
        if len(room.members) < 2 or any(m.state != 'ready' or not m.conn for m in room.members):
            return
        # 지난 판에 늦게 들어온 사람이 앞에 섬 (끝까지 못 간 사람이 가장 앞, 처음 온 사람은 뒤)
        last = {r['id']: r['ms'] or minicar.SLOW + 1 for r in room.race['rows']} if room.race else {}
        order = sorted(room.members, key=lambda m: -last.get(m.id, 0))
        run = 'live-' + secrets.token_hex(8)
        room.race = {'run': run, 'track': room.track, 'at': time.monotonic(), 'over': False,
                     'rows': [{'id': m.id, 'name': m.name, 'car': m.car, 'ms': None, 'state': 'race'} for m in order]}
        self.races[run] = (room.track, {m.id for m in order})
        while len(self.races) > RACES:
            del self.races[next(iter(self.races))]
        for m in room.members:
            m.state, m.seq = 'race', -1
        room.note('mark', {'track': room.track})
        self._news(room)
        room.send('start', {'run': run, 'track': room.track, 'in': COUNT})

    # ---- 들어오고 나가기
    def waiting(self):
        """첫 화면에 보일 자리가 남은 방들"""
        with self.lock:
            self._sweep()
            return [{'id': r.id, 'name': r.members[0].name, 'car': r.members[0].car, 'track': r.track, 'count': len(r.members),
                     'racing': any(m.state == 'race' for m in r.members)} for r in self.rooms.values() if 0 < len(r.members) < SEATS]

    def gather(self, user, room_id, track):
        """들어갈 방 번호. room_id가 없으면 자리가 남은 방으로, 그런 방도 없으면 새 방을 엶"""
        opened = minicar.garage(user['id'])[1]
        with self.lock:
            self._sweep()
            if room_id is None:
                for r in self.rooms.values():
                    if any(m.id == user['id'] for m in r.members) or len(r.members) < SEATS:      # 방금 열어 아직 아무도 없는 방도: 둘이 함께 눌러도 한 방에 모이게
                        return r.id
                if type(track) is not int or not 0 <= track < opened:
                    raise GameError('아직 열리지 않은 길이에요.')
                if len(self.rooms) >= ROOMS_MAX:
                    raise GameError('지금은 방이 너무 많아요. 잠시 뒤에 다시 눌러 주세요.')
                room = Room(track)
                self.rooms[room.id] = room
                return room.id
            self._room(user, room_id)
            return room_id

    def _room(self, user, room_id):
        room = self.rooms.get(room_id) if isinstance(room_id, str) else None
        if not room:
            raise GameError('방이 없어졌어요.')
        if len(room.members) >= SEATS and not any(m.id == user['id'] for m in room.members):
            raise GameError('방이 꽉 찼어요.')
        return room

    def join(self, user, room_id, cid):
        """연결 하나 → (Conn, 처음 보낼 소식 hello). 같은 창이 다시 이으면 달리던 그대로, 다른 창으로 들어오면 앞의 창은 내보냄"""
        if not isinstance(cid, str) or not CID_RE.fullmatch(cid):
            raise GameError('화면 이름이 올바르지 않아요.')
        car, opened = minicar.garage(user['id'])
        with self.lock:
            self._sweep()
            room = self._room(user, room_id)
            was, member = self._find(user['id'])
            if member and was is not room:
                self._remove(was, member)
                member = None
            if member and member.cid != cid:
                self.keys.pop(member.key, None)
                if member.conn:
                    member.conn.put('bye', {})
                    member.conn.close()
                self._stop(room, member, 'quit')
                member.enter(cid)
            elif not member:
                member = Member(user, car, opened)
                member.enter(cid)
                room.members.append(member)
            elif member.conn:
                member.conn.close()
            member.car, member.opened, member.conn = car, opened, Conn(user, room.id)
            self.keys[member.key] = (room, member)
            room.send('room', room.view(), skip=member.id)
            self._try_start(room)          # 준비한 채 끊겼다가 돌아온 사람을 기다리던 방
            return member.conn, {'me': member.id, 'key': member.key, 'room': room.view(), 'log': room.log}

    def drop(self, conn):
        """연결이 끊김: 잠깐은 자리를 남겨 둠"""
        conn.close()
        with self.lock:
            _, m = self._find(conn.user['id'])
            if m and m.conn is conn:
                m.conn, m.gone = None, time.monotonic()

    def tick(self):
        with self.lock:
            self._sweep()

    def note(self, user_id, state):
        """차를 바꾸거나 길이 새로 열림 (minicar.py의 상태)"""
        with self.lock:
            room, m = self._find(user_id)
            if m and (m.car, m.opened) != (state['car'], state['open']):
                m.car, m.opened = state['car'], state['open']
                self._news(room)

    def track_of(self, user_id, run):
        """함께 달린 판이면 그 길 (내게는 아직 안 열린 길이어도 기록을 받음)"""
        with self.lock:
            track, who = self.races.get(run, (None, ())) if isinstance(run, str) else (None, ())
            return track if user_id in who else None

    # ---- 달리는 동안 (열쇠로)
    def act(self, b):
        key = b.get('k')
        with self.lock:
            room, me = self.keys.get(key, (None, None)) if isinstance(key, str) else (None, None)
            if not me:
                raise GameError('방에 들어와 있지 않아요.')
            if 'm' in b:
                self._move(room, me, b['m'])
            elif 'ready' in b:
                if me.state != 'race':
                    me.state = 'ready' if b['ready'] is True else 'room'
                    self._news(room)
                    self._try_start(room)
            elif 'track' in b:
                self._track(room, me, b['track'])
            elif 'say' in b:
                self._say(room, me, b['say'])
            elif 'done' in b:
                self._done(room, me, b['done'], b.get('ms'))
            elif 'quit' in b:
                self._stop(room, me, 'quit')
                self._news(room)
            elif 'leave' in b:
                self._remove(room, me)
            else:
                raise GameError('잘못된 요청입니다.')

    @staticmethod
    def _move(room, me, m):
        if not isinstance(m, list) or len(m) != MOVE or any(type(v) is not int or abs(v) > 10 ** 7 for v in m):
            raise GameError('자리가 올바르지 않아요.')
        now = time.monotonic()
        if me.state != 'race' or m[0] <= me.seq or now - me.moved < GAP:      # 뒤늦게 온 옛 자리는 버림
            return
        me.seq, me.moved = m[0], now
        room.send('m', [me.id, *m], skip=me.id, only='race')

    def _track(self, room, me, track):
        if me is not room.members[0]:
            raise GameError('길은 맨 먼저 온 사람이 골라요.')
        if type(track) is not int or not 0 <= track < me.opened:
            raise GameError('아직 열리지 않은 길이에요.')
        if track == room.track:
            return
        room.track = track
        for m in room.members:
            if m.state == 'ready':
                m.state = 'room'
        self._news(room)

    @staticmethod
    def _say(room, me, what):
        """방에 모인 사람 모두에게(나에게도) 말함. 숫자는 고른 말(minicar-live.js의 WORDS), 글은 직접 적은 말. 방의 지난 대화에만 남음"""
        if type(what) is int:
            if not 0 <= what < WORDS:
                raise GameError('보낼 수 없는 말이에요.')
        elif isinstance(what, str):
            if me.state == 'race':
                raise GameError('달리는 동안에는 고른 말만 보낼 수 있어요.')
            what = ' '.join(''.join(c if c.isprintable() or c == JOINER else ' ' for c in what).split())
            if not what.strip(JOINER) or len(what) > SAY_MAX:
                raise GameError(f'{SAY_MAX}자까지 보낼 수 있어요.')
        else:
            raise GameError('보낼 수 없는 말이에요.')
        now = time.monotonic()
        me.said = [t for t in me.said if now - t < SAY_WINDOW]
        if len(me.said) >= SAY_MOST:
            raise GameError('조금만 천천히 말해 주세요.')
        me.said.append(now)
        room.note('say', {'id': me.id, 'name': me.name, 'say': what})

    def _done(self, room, me, run, ms):
        row = room.row(me.id)
        if not row or room.race['run'] != run or type(ms) is not int or not minicar.FAST <= ms <= minicar.SLOW:
            raise GameError('기록할 수 없는 판이에요.')
        if row['ms'] is None:
            row['ms'], row['state'] = ms, 'done'
            self._over(room)
            if me.state == 'race':
                me.state = 'room'
            self._news(room)


HUB = Hub()


def finish(user_id, run, result):
    """minicar.finish에 더해: 함께 달린 판이면 아직 안 열린 길도 받고, 새로 열린 길을 방에 알림"""
    out = minicar.finish(user_id, run, result, HUB.track_of(user_id, run))
    HUB.note(user_id, out)
    return out


def choose(user_id, key):
    out = minicar.choose(user_id, key)
    HUB.note(user_id, out)
    return out
