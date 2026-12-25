"""게임 '검은 종'의 함께 하기: 마을에서 서로를 보고, 한 던전에 함께 내려가요. 저장과 혼자 간 나락의 순위는 blackbell.py

- 화면이 /api/games/blackbell/live?cid=창 이름 을 SSE(EventSource)로 열어 두면 소식을 받음: hello · folk(누가 어디 있는지 전체) · t(다른 사람의 움직임) · call(함께 가자고 함) · need · full · say · bye
- 보내는 것은 POST /api/games/blackbell/live {k: 열쇠, …}: n(움직임) · go · join · out · stage · need · full · card · say · away · bye.
  로그인은 SSE를 열 때 한 번만 확인하고 그때 준 열쇠로 그 사람을 알아봄 (한 사람이 1초에 열 번쯤 보내므로, 그때마다 DB를 읽으면 NAS에 무거움)
- 던전에 들어간 사람은 모두 일행(Crew)에 있음. 처음에는 혼자이고, 다른 사람이 언제든 들어올 수 있음 (SEATS명까지). 손님 주소로 들어온 사람은 여기에 오지 않고 혼자 함
- 괴물은 일행의 주인(host) 한 사람의 기기가 움직이고 서버는 옮겨 주기만 함 (blackbell-crew.js). 주인이 나가거나 QUIET초 조용하면 다음 사람이 주인이 됨
- 뒤늦게 온 사람(need)에게는 주인이 지금 층의 모습(full)을 통째로 보내 줌
- 모두 메모리에만 있음. 함께 간 나락의 깊이만 blackbell_pals 표에 남음. 연결이 끊겨도 GRACE초 동안은 자리를 남겨 둠"""
import re
import secrets
import threading
import time

import blackbell
from games import GameError
from interior_live import CID_RE, Conn

SEATS = 4                      # 한 일행의 사람
VILLAGE = 12                   # 마을 전체의 사람 (연결의 수)
GRACE = 8                      # 초, 연결이 끊긴 사람의 자리를 남겨 두는 동안
QUIET = 2.5                    # 초, 주인이 이만큼 조용하면 다음 사람이 주인이 됨
PING = 4                       # 초, 이만큼 보낼 게 없으면 빈 줄을 보내 끊긴 연결을 알아챔
RUSH = 40                      # 한 사람이 1초에 보낼 수 있는 수
HUES = 6                       # 망토 색의 수 (blackbell-crew.js의 HUES와 같아야 함)
STANCE = 15                    # 움직임 한 번의 수 (blackbell-crew.js의 stance)
WORDS = 8                      # 고르는 말의 수 (blackbell-mates.js의 WORDS와 같아야 함)
SAY_MAX, SAY_MOST, SAY_WINDOW = 60, 5, 6      # 한 번에 60자까지, 6초에 다섯 번까지
LOOK_RE = re.compile(r'[a-z0-9_]{0,16}')
JOINER = '\u200d'              # 그림 글자 여럿을 하나로 잇는 보이지 않는 글자
_int = blackbell._int


class Member:
    def __init__(self, user, hue):
        self.id, self.name, self.hue = user['id'], user['name'], hue
        self.card = {'lv': 1, 'look': 'sword', 'shield': '', 'far': 1}
        self.crew, self.away, self.said, self.sent = None, False, [], []
        self.enter('')

    def enter(self, cid):
        """새 창으로 들어옴: 열쇠를 새로 줌"""
        self.key, self.cid, self.conn, self.gone, self.seq, self.heard, self.last = secrets.token_urlsafe(18), cid, None, 0, -1, time.monotonic(), None


class Crew:
    """함께 있는 층 하나. d: 층(1~12), tr: 시련 단계(0은 보통), a: 나락이면 {n 깊이, r 지역, q 다음 지역, f 시작한 깊이}, s: 씨앗 (층의 모습은 씨앗으로 저마다 만듦)"""
    def __init__(self, d, a, s, shut, tr=0):
        self.id, self.d, self.a, self.s, self.shut, self.tr = secrets.token_hex(4), d, a, s, shut, tr
        self.members, self.host, self.next, self.made = [], None, None, time.monotonic()

    def view(self):
        return {'id': self.id, 'd': self.d, 'tr': self.tr, 'a': self.a, 's': self.s, 'shut': self.shut, 'host': self.host.id if self.host else 0, 'who': [m.id for m in self.members]}


class Hub:
    def __init__(self):
        self.lock = threading.RLock()
        self.folk = []                 # 들어온 차례
        self.keys = {}                 # 열쇠 → Member
        self.crews = {}                # 번호 → Crew
        self.old = {}                  # 끝난 일행의 번호 → 이어서 간 일행 (다 함께 '다음 층'을 눌러도 한곳으로 모이게)
        self.swept = 0

    # ---- 안에서만 (lock을 잡고 부름)
    def view(self):
        return {'folk': [{'id': m.id, 'name': m.name, 'hue': m.hue, 'crew': m.crew.id if m.crew else '', 'away': m.away or not m.conn, **m.card} for m in self.folk],
                'crews': [c.view() for c in self.crews.values()]}

    def _news(self, skip=None):
        view = self.view()
        for m in self.folk:
            if m.conn and m is not skip:
                m.conn.put('folk', view)

    def _leave(self, m):
        """일행에서 나와 마을로"""
        crew, m.crew, m.last = m.crew, None, None
        if not crew:
            return
        crew.members.remove(m)
        if not crew.members:
            self.crews.pop(crew.id, None)
        elif crew.host is m:
            self._host(crew)

    @staticmethod
    def _host(crew, never=None):
        """괴물을 움직일 사람을 정함: 연결되어 있고 화면을 보고 있는 사람부터, 먼저 온 차례로"""
        ok = [m for m in crew.members if m is not never]
        crew.host = next((m for m in ok if m.conn and not m.away), None) or next((m for m in ok if m.conn), None) or (ok or crew.members)[0]
        crew.host.heard = time.monotonic()

    def _remove(self, m):
        self.keys.pop(m.key, None)
        if m.conn:
            m.conn.put('bye', {})
            m.conn.close()
        self._leave(m)
        self.folk.remove(m)

    def _sweep(self, force=False):
        now = time.monotonic()
        if not force and now - self.swept < 1:
            return
        self.swept = now
        late = [m for m in self.folk if not m.conn and now - m.gone > GRACE]
        for m in late:
            self._remove(m)
        if late:
            self._news()

    def _watch(self, crew):
        """주인이 조용하면 바꿈. 혼자일 때는 아무것도 보내지 않으므로 보지 않음"""
        if len(crew.members) > 1 and time.monotonic() - crew.host.heard > QUIET and any(m is not crew.host and m.conn and not m.away for m in crew.members):
            self._host(crew, crew.host)
            self._news()

    # ---- 들어오고 나가기
    def join(self, user, cid):
        """연결 하나 → (Conn, 처음 보낼 소식 hello). 같은 창이 다시 이으면 하던 그대로, 다른 창으로 들어오면 앞의 창은 내보냄"""
        if not isinstance(cid, str) or not CID_RE.fullmatch(cid):
            raise GameError('화면 이름이 올바르지 않아요.')
        with self.lock:
            self._sweep(True)
            m = next((m for m in self.folk if m.id == user['id']), None)
            if m and m.cid != cid:
                self._remove(m)
                m = None
            if not m:
                if len(self.folk) >= VILLAGE:
                    raise GameError('마을에 사람이 너무 많아요.')
                used = [p.hue for p in self.folk]
                m = Member(user, min(range(HUES), key=lambda h: (used.count(h), h)))
                m.enter(cid)
                self.folk.append(m)
                self.keys[m.key] = m
            elif m.conn:
                m.conn.close()
            m.conn, m.heard = Conn(user, 0), time.monotonic()
            self._news(skip=m)
            return m.conn, {'me': m.id, 'key': m.key, **self.view()}

    def drop(self, conn):
        """연결이 끊김: 잠깐은 자리를 남겨 둠"""
        conn.close()
        with self.lock:
            m = next((m for m in self.folk if m.conn is conn), None)
            if m:
                m.conn, m.gone = None, time.monotonic()
                if m.crew and m.crew.host is m and len(m.crew.members) > 1:
                    self._host(m.crew)
                self._news()

    def tick(self):
        with self.lock:
            self._sweep()

    # ---- 열쇠로 하는 일
    def act(self, b):
        key = b.get('k')
        with self.lock:
            me = self.keys.get(key) if isinstance(key, str) else None
            if not me:
                raise GameError('마을에 들어와 있지 않아요.')
            now = time.monotonic()
            me.sent = [t for t in me.sent if now - t < 1]
            if len(me.sent) >= RUSH:
                raise GameError('조금만 천천히 보내 주세요.')
            me.sent.append(now)
            me.heard = now
            self._sweep()
            if 'n' in b:
                self._move(me, b)
            elif 'go' in b:
                return self._go(me, b['go'])
            elif 'join' in b:
                return self._join(me, b['join'])
            elif 'out' in b:
                if me.crew:
                    self._leave(me)
                    self._news()
            elif 'stage' in b:
                return self._stage(me, b['stage'])
            elif 'need' in b:
                self._need(me)
            elif 'full' in b:
                self._full(me, b['full'], b.get('to'))
            elif 'card' in b:
                self._card(me, b['card'])
            elif 'say' in b:
                self._say(me, b['say'])
            elif 'away' in b:
                me.away = b['away'] is True
                if me.away and me.crew and me.crew.host is me and len(me.crew.members) > 1:
                    self._host(me.crew, me)
                self._news()
            elif 'bye' in b:
                self._remove(me)
                self._news()
            else:
                raise GameError('잘못된 요청입니다.')
        return {}

    def _move(self, me, b):
        """움직임 한 묶음 {n 차례, c 일행, g 나락의 깊이, p 내 기사, e 모두에게, w 괴물(주인만), o 주인에게}. 같은 곳에 있는 사람에게 옮겨 줌"""
        n, p = b['n'], b.get('p')
        if not _int(n, 0, 10 ** 9) or not isinstance(p, list) or len(p) != STANCE or any(type(v) is not int or abs(v) > 10 ** 7 for v in p):
            raise GameError('자리가 올바르지 않아요.')
        if n <= me.seq:                                      # 답을 못 받아 다시 보낸 것
            return
        me.seq = n
        crew, here = me.crew, b.get('c') or ''
        if here != (crew.id if crew else ''):                # 다른 곳에 있을 때 보낸 것
            return
        g = b.get('g') if _int(b.get('g'), 0, blackbell.MAX_DEEP) else 0
        base = {'n': n, 'g': g, 'p': p}
        if not crew:
            me.last = base
            for m in self.folk:
                if m is not me and not m.crew and m.conn:
                    m.conn.put('t', [me.id, base])
            return
        self._watch(crew)
        if isinstance(b.get('e'), list):
            base['e'] = b['e'][:200]
        for m in crew.members:
            if m is me or not m.conn:
                continue
            if m is crew.host:
                m.conn.put('t', [me.id, {**base, 'o': b['o'][:200]} if isinstance(b.get('o'), list) else base])
            else:
                m.conn.put('t', [me.id, {**base, 'w': b['w']} if me is crew.host and isinstance(b.get('w'), dict) else base])

    @staticmethod
    def _place(b):
        """내려갈 곳 (층, 나락, 씨앗)"""
        d, a, s = b.get('d'), b.get('a'), b.get('s')
        if not _int(s, 0, 2 ** 31):
            raise GameError('내려갈 수 없는 곳이에요.')
        if a is not None:
            if not isinstance(a, dict) or not _int(a.get('n'), 1, blackbell.MAX_DEEP) or not _int(a.get('f'), 1, a['n']) or not _int(a.get('r'), 0, 3) or not _int(a.get('q'), 0, 3):
                raise GameError('내려갈 수 없는 곳이에요.')
            return 0, {k: a[k] for k in ('n', 'r', 'q', 'f')}, s
        if not _int(d, 1, len(blackbell.FLOORS)):
            raise GameError('내려갈 수 없는 곳이에요.')
        return d, None, s

    def _go(self, me, b):
        """층으로 내려감. ask면 마을에 있는 사람에게 함께 가자고 물음. from: 방금까지 함께 있던 일행 (누가 먼저 내려갔으면 그리로)"""
        if not isinstance(b, dict):
            raise GameError('내려갈 수 없는 곳이에요.')
        d, a, s = self._place(b)
        tr = b.get('tr', 0)
        if not _int(tr, 0, 0 if a else blackbell.MAX_TRIAL):
            raise GameError('내려갈 수 없는 곳이에요.')
        was = b.get('from') if isinstance(b.get('from'), str) else ''
        same = self.crews.get(self.old.get(was, '')) if was else None
        if same and me not in same.members and not same.shut and len(same.members) < SEATS and same.d == d and same.tr == tr and bool(same.a) == bool(a):
            return self._join(me, same.id)
        self._leave(me)
        crew = Crew(d, a, s, b.get('shut') is True, tr)
        self.crews[crew.id] = crew
        crew.members.append(me)
        crew.host, me.crew, me.last = me, crew, None
        if was and not crew.shut:
            self.old[was] = crew.id
            while len(self.old) > 100:
                del self.old[next(iter(self.old))]
        self._news()
        if b.get('ask') is True and not crew.shut:
            for m in self.folk:
                if m is not me and m.conn and not m.away and not m.crew:
                    m.conn.put('call', {'crew': crew.id, 'id': me.id, 'name': me.name, 'd': d, 'tr': tr, 'n': a['n'] if a else 0})
        return {'crew': crew.view(), 'host': True}

    def _join(self, me, crew_id):
        crew = self.crews.get(crew_id) if isinstance(crew_id, str) else None
        if not crew:
            raise GameError('벌써 끝난 모험이에요.')
        if me in crew.members:
            return {'crew': crew.view(), 'host': crew.host is me}
        if crew.shut:
            raise GameError('혼자 내려간 나락이에요.')
        if len(crew.members) >= SEATS:
            raise GameError(f'한 번에 {SEATS}명까지 함께 할 수 있어요.')
        self._leave(me)
        crew.members.append(me)
        me.crew = crew
        crew.host.heard = time.monotonic()                   # 혼자 있던 주인은 그동안 아무것도 보내지 않았음
        self._news()
        self._need(me)
        return {'crew': crew.view(), 'host': False}

    @staticmethod
    def _need(me):
        crew = me.crew
        if crew and crew.host is not me and crew.host.conn:
            crew.host.conn.put('need', {'id': me.id})

    @staticmethod
    def _full(me, full, to):
        crew = me.crew
        if not crew or crew.host is not me or not isinstance(full, dict):
            return
        m = next((m for m in crew.members if m.id == to and m is not me), None)
        if m and m.conn:
            m.conn.put('full', {'crew': crew.id, 'full': full})

    def _stage(self, me, b):
        """함께 간 나락에서 다음 깊이로 (주인이 알림). 둘 이상이면 함께 간 깊이로 남김"""
        crew = me.crew
        if not crew or not crew.a or crew.host is not me or not isinstance(b, dict):
            raise GameError('다음 깊이로 갈 수 없어요.')
        _, a, s = self._place({'a': {**b, 'f': crew.a['f']}, 's': b.get('s')})
        if a['n'] != crew.a['n'] + 1:
            raise GameError('다음 깊이로 갈 수 없어요.')
        crew.a, crew.s = a, s
        if len(crew.members) > 1:
            blackbell.together([m.id for m in crew.members], a['n'])
        self._news()
        return {'crew': crew.view()}

    def _card(self, me, c):
        if not isinstance(c, dict) or not _int(c.get('lv'), 1, blackbell.MAX_LV) or not _int(c.get('far'), 1, len(blackbell.FLOORS) + 1) or any(not isinstance(c.get(k), str) or not LOOK_RE.fullmatch(c[k]) for k in ('look', 'shield')):
            raise GameError('기사의 모습이 올바르지 않아요.')
        card = {k: c[k] for k in ('lv', 'look', 'shield', 'far')}
        if card != me.card:
            me.card = card
            self._news()

    def _say(self, me, what):
        """같은 곳(마을이나 그 일행)에 있는 모두에게, 나에게도. 숫자는 고른 말, 글은 직접 적은 말(마을에서만). 남기지 않음"""
        if type(what) is int:
            if not 0 <= what < WORDS:
                raise GameError('보낼 수 없는 말이에요.')
        elif isinstance(what, str):
            if me.crew:
                raise GameError('던전에서는 고른 말만 보낼 수 있어요.')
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
        for m in self.folk:
            if m.conn and m.crew is me.crew:
                m.conn.put('say', {'id': me.id, 'name': me.name, 'say': what})


HUB = Hub()
