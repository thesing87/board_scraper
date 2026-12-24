"""3D 인테리어 함께 보기 (/interior/): 아바타 꾸미기 · 같은 도면을 보는 사람들의 움직임 · 채팅

- 아바타: 사람마다 하나 (표 interior_avatars). 캐릭터는 로컬 AI로 만든 12명 중 하나 + 머리색
- 함께 보기: 화면이 /api/ledger/interior/live?plan=ID 를 SSE(EventSource)로 열어 두면 그 도면을 보는 사람들의
  들어옴·움직임·나감·꾸밈·채팅을 받음. 내 움직임·채팅은 POST /api/ledger/interior {action: move|chat|avatar}
- 위치·동작은 메모리에만 둠 (서버를 다시 켜면 처음 자리). 마지막 자리는 하루 동안 기억해 다시 들어오면 그 자리
- 앉기·눕기: 동작이 POSED 중 하나이고 앉은 높이 y(cm)를 함께 보냄. 이미 누가 앉은 자리면 받지 않고 {taken: true}
- 채팅은 도면마다 최근 CHAT_KEEP개를 표 interior_chat에 둠. 글은 화면에서 글자로만 그림 (HTML로 넣지 않음)
- 함께 고치기: 바뀐 가구·문·벽만 {action: edit}으로 받아 도면에 합쳐 저장하고(interior.edit) 같은 도면을 보는 모두에게 edit 소식.
  도면 전체를 저장(save)하면 reload 소식 (화면이 서버 것을 다시 받아 합침)
- 잡고 있는 것: {action: hold, what: 'i12'(가구 12) | null, x, z, rot} → 다른 사람 화면에 그 사람 색 테두리·이름표 (메모리에만)
- 열린 문: {action: door, what: 'o12'(벽에 넣은 문 12) | 'p3'(칸막이 벽 3의 문), open: true|false} → 모두에게 door 소식.
  걸어 보기에서 열고 닫는 것이라 도면에는 저장하지 않고 메모리에만 (hello에 doors로 지금 열린 문을 보냄)
"""
import json
import math
import queue
import re
import threading
import time

import interior
from interior import InteriorError, _id, _num
from storage import _db, _now

CHARS = ('knit', 'cardigan', 'hoodie', 'overall', 'pajama', 'grandma', 'sweat', 'shirt', 'grayhood', 'check', 'mustard', 'grandpa')
# 예전 만화 캐릭터로 저장한 모습 → 비슷한 새 캐릭터 (2026-12-24에 바꿈)
OLD_CHARS = {'Character_1_2_2': 'mustard', 'Character_2_1_3': 'check', 'Character_3_2_3': 'hoodie', 'Character_4_1_1': 'grandma',
             'Character_5_2_3': 'grandpa', 'Character_5_3_1': 'grayhood', 'Character_6_2_2': 'shirt', 'Character_8_3_1': 'sweat',
             'Character_9_3_4': 'grandpa', 'Character_9_5_7': 'check', 'Character_10_4_3': 'sweat', 'Character_11_3_1': 'knit',
             'Character_B_1': 'check', 'PoliceMan_A_4_1': 'shirt', 'Character_Z_4': 'pajama', 'Character_Z_9': 'grayhood'}
HAIR_RE = re.compile(r'^#[0-9a-f]{6}$')
POSED = ('sit', 'edge', 'chair', 'lie', 'loll', 'tub', 'floor', 'swing')   # 앉기·눕기 (화면의 interior-pose.js POSES와 같음)
ANIMS = ('idle', 'walk', 'run', 'look', 'stretch', 'jump', 'pose', 'fall') + POSED
SEAT_GAP = 25                  # cm, 앉은 사람끼리 이보다 가까우면 같은 자리
CHAT_LEN = 200                 # 글자
CHAT_KEEP = 200                # 도면마다 남길 채팅 수
CHAT_SEND = 50                 # 들어올 때 보내 주는 지난 채팅 수
CONN_MAX = 60                  # 서버 전체 동시 연결
CONN_PER_USER = 6              # 한 사람이 여는 창
QUEUE_MAX = 300                # 연결마다 못 보낸 소식이 이만큼 쌓이면 끊음 (화면이 받지 못하는 중)
MOVE_GAP = 0.06                # 초, 한 사람의 움직임은 이보다 자주 받지 않음
CHAT_GAP = 0.4
LAST_KEEP = 24 * 3600          # 초, 나간 사람의 마지막 자리 기억
HOLD_RE = re.compile(r'^[iopt]\d{1,10}$')
DOOR_RE = re.compile(r'^[op]\d{1,10}$')     # 문: 벽에 넣은 문(o)·칸막이 벽의 문(p) + 번호
DOOR_MAX = 300                 # 도면마다 기억하는 열린 문 수
DOOR_GAP = 0.15   # 잡은 것: 가구(i)·문(o)·칸막이(p)·나무(t) + 번호
CID_RE = re.compile(r'^[A-Za-z0-9]{1,40}$')  # 화면(창)마다 정한 이름 (내가 보낸 edit 소식을 알아봄)
PING = 10                      # 초, 이만큼 보낼 게 없으면 빈 줄을 보내 끊긴 연결(창 닫음)을 알아챔


def default_look(user):
    return {'char': CHARS[user['id'] % len(CHARS)], 'hair': ''}


def clean_look(v):
    char = v.get('char') if isinstance(v, dict) else None
    char = OLD_CHARS.get(char, char) if isinstance(char, str) else None
    if char not in CHARS:
        raise InteriorError('캐릭터가 올바르지 않아요.')
    hair = v.get('hair', '')
    if hair != '' and (not isinstance(hair, str) or not HAIR_RE.fullmatch(hair.lower())):
        raise InteriorError('머리색이 올바르지 않아요.')
    return {'char': char, 'hair': hair.lower()}


def get_look(user):
    with _db() as conn:
        row = conn.execute("SELECT look FROM interior_avatars WHERE user_id = ?", (user['id'],)).fetchone()
    if row:
        try:
            return clean_look(json.loads(row['look']))
        except (ValueError, InteriorError):
            pass
    return default_look(user)


def _plan_exists(plan_id):
    with _db() as conn:
        return conn.execute("SELECT 1 FROM interior_plans WHERE id = ?", (plan_id,)).fetchone() is not None


def _clean_pos(b):
    pos = {'x': _num(b.get('x'), what='위치'), 'z': _num(b.get('z'), what='위치'),
           'yaw': _num(b.get('yaw', 0), -1000, 1000, '방향')}
    a = b.get('a', 'idle')
    if a not in ANIMS:
        raise InteriorError('동작이 올바르지 않아요.')
    pos['a'] = a
    y = _num(b.get('y', 0), 0, 400, '높이')
    if y:
        pos['y'] = y
    return pos


class Conn:
    def __init__(self, user, plan_id):
        self.user, self.plan = {'id': user['id'], 'name': user['name']}, plan_id
        self.q = queue.Queue(QUEUE_MAX)
        self.dead = False

    def put(self, event, data):
        if self.dead:
            return
        try:
            self.q.put_nowait((event, data))
        except queue.Full:
            self.close()

    def close(self):
        self.dead = True
        try:
            self.q.put_nowait(None)
        except queue.Full:
            pass

    def next(self, timeout):
        """다음 소식 (event, data). 기다려도 없으면 False, 끝내야 하면 None"""
        try:
            return self.q.get(timeout=timeout)
        except queue.Empty:
            return False


class Hub:
    def __init__(self):
        self.lock = threading.Lock()
        self.conns = []                  # Conn
        self.pos = {}                    # (plan, user_id) → {x, z, yaw, a, 앉았으면 y}  (지금 들어와 있는 사람)
        self.last = {}                   # (plan, user_id) → (pos, 나간 시각)
        self.looks = {}                  # user_id → look (들어와 있는 사람)
        self.gap = {}                    # (kind, user_id) → 마지막으로 받은 시각
        self.holds = {}                  # (plan, user_id) → {what, x, z, rot}  (잡고 있는 가구)
        self.doors = {}                  # plan → set('o12', 'p3')  (지금 열린 문)
        self.edit_lock = threading.Lock()   # 고친 차례(rev)대로 소식이 가게 저장과 알림을 함께 묶음

    # ---- 안에서만 (lock을 잡고 부름)
    def _users_in(self, plan_id):
        return {c.user['id']: c.user for c in self.conns if c.plan == plan_id and not c.dead}

    def _person(self, plan_id, user):
        return {'id': user['id'], 'name': user['name'], 'look': self.looks.get(user['id']),
                'pos': self.pos.get((plan_id, user['id']))}

    def _send(self, plan_id, event, data, skip_user=None):
        for c in self.conns:
            if c.plan == plan_id and c.user['id'] != skip_user:
                c.put(event, data)

    def _too_soon(self, kind, user_id, gap):
        now = time.monotonic()
        if now - self.gap.get((kind, user_id), 0) < gap:
            return True
        self.gap[(kind, user_id)] = now
        return False

    def _seat_taken(self, plan_id, user_id, pos):
        """거의 같은 때에 두 사람이 한 자리에 앉는 것 막기: 지금 들어와 있는 다른 사람이 그 자리에 앉아 있는지"""
        return any(p['a'] in POSED and abs(p.get('y', 0) - pos.get('y', 0)) < 30 and math.hypot(p['x'] - pos['x'], p['z'] - pos['z']) < SEAT_GAP
                   for (pl, uid), p in self.pos.items() if pl == plan_id and uid != user_id)

    # ---- 바깥에서 부름
    def join(self, user, plan_id):
        """연결 하나 → (Conn, 처음 보낼 소식 hello)"""
        plan_id = _id(plan_id)
        if not _plan_exists(plan_id):
            raise InteriorError('도면이 없어요.')
        look, chat = get_look(user), recent_chat(plan_id)
        with self.lock:
            self.conns = [c for c in self.conns if not c.dead]
            if len(self.conns) >= CONN_MAX or sum(c.user['id'] == user['id'] for c in self.conns) >= CONN_PER_USER:
                raise InteriorError('함께 보기 연결이 너무 많아요. 다른 창을 닫아 주세요.')
            here = self._users_in(plan_id)
            conn = Conn(user, plan_id)
            self.conns.append(conn)
            self.looks[user['id']] = look
            key = (plan_id, user['id'])
            if user['id'] not in here:
                kept = self.last.pop(key, None)
                if kept and time.time() - kept[1] < LAST_KEEP and not (kept[0]['a'] in POSED and self._seat_taken(plan_id, user['id'], kept[0])):   # 앉아 있던 자리에 그새 다른 사람이 앉았으면 문 앞에서 다시
                    self.pos[key] = kept[0]
                self._send(plan_id, 'join', self._person(plan_id, conn.user), skip_user=user['id'])
            people = [self._person(plan_id, u) for u in self._users_in(plan_id).values()]
            holds = [{'id': uid, **h} for (p, uid), h in self.holds.items() if p == plan_id]
            doors = sorted(self.doors.get(plan_id, ()))
        return conn, {'me': user['id'], 'people': people, 'chat': chat, 'holds': holds, 'doors': doors, 'rev': _plan_rev(plan_id)}

    def leave(self, conn):
        conn.close()
        with self.lock:
            if conn in self.conns:
                self.conns.remove(conn)
            uid, plan_id = conn.user['id'], conn.plan
            if uid in self._users_in(plan_id):
                return          # 같은 사람이 이 도면을 다른 창으로 아직 봄
            key = (plan_id, uid)
            if key in self.pos:
                self.last[key] = (self.pos.pop(key), time.time())
            self.holds.pop(key, None)
            now = time.time()
            for k in [k for k, (_, t) in self.last.items() if now - t > LAST_KEEP]:
                del self.last[k]
            if not any(c.user['id'] == uid for c in self.conns):
                self.looks.pop(uid, None)
            if not self._users_in(plan_id):
                self.doors.pop(plan_id, None)     # 아무도 안 보면 문은 다시 닫힌 채로
            self._send(plan_id, 'leave', {'id': uid})

    def move(self, user, plan_id, b):
        pos = _clean_pos(b)
        with self.lock:
            if user['id'] not in self._users_in(plan_id):
                raise InteriorError('함께 보기에 들어와 있지 않아요.')
            was = self.pos.get((plan_id, user['id'])) or {}
            # 새로 앉을 때만 봄: 둘이 앉은 소파를 옮기면 화면마다 조금씩 늦게 따라와 잠깐 겹쳐 보임
            if pos['a'] in POSED and was.get('a') not in POSED and self._seat_taken(plan_id, user['id'], pos):
                return {'taken': True}
            if self._too_soon('move', user['id'], MOVE_GAP) and pos['a'] == was.get('a'):
                return {}
            self.pos[(plan_id, user['id'])] = pos
            self._send(plan_id, 'move', {'id': user['id'], **pos}, skip_user=user['id'])
        return {}

    def hold(self, user, plan_id, b):
        """잡고 있는 것 알리기: what 'i12' | None(놓음), 끄는 중이면 x·z·rot(cm·도)도"""
        what = b.get('what')
        if what is not None and (not isinstance(what, str) or not HOLD_RE.fullmatch(what)):
            raise InteriorError('잡은 것이 올바르지 않아요.')
        h = {'what': what}
        if what is not None and b.get('x') is not None:
            h.update(x=_num(b.get('x'), what='위치'), z=_num(b.get('z'), what='위치'), rot=_num(b.get('rot', 0), -3600, 3600, '회전'))
        with self.lock:
            if user['id'] not in self._users_in(plan_id):
                raise InteriorError('함께 보기에 들어와 있지 않아요.')
            key = (plan_id, user['id'])
            old = self.holds.get(key)
            if 'x' in h and old and old.get('what') == what and self._too_soon('hold', user['id'], MOVE_GAP):
                return {}
            if what is None:
                if not self.holds.pop(key, None):
                    return {}
            else:
                self.holds[key] = h
            self._send(plan_id, 'hold', {'id': user['id'], **h}, skip_user=user['id'])
        return {}

    def door(self, user, plan_id, b):
        """문 열기·닫기 (걸어 보기): what 'o12' | 'p3', open true|false → 모두에게 door 소식 (보낸 사람 빼고)"""
        what, is_open = b.get('what'), b.get('open')
        if not isinstance(what, str) or not DOOR_RE.fullmatch(what) or not isinstance(is_open, bool):
            raise InteriorError('문이 올바르지 않아요.')
        with self.lock:
            if user['id'] not in self._users_in(plan_id):
                raise InteriorError('함께 보기에 들어와 있지 않아요.')
            if self._too_soon('door', user['id'], DOOR_GAP):
                raise InteriorError('조금 천천히 눌러 주세요.')
            opened = self.doors.setdefault(plan_id, set())
            if is_open == (what in opened):
                return {}
            if is_open:
                if len(opened) >= DOOR_MAX:
                    raise InteriorError('열린 문이 너무 많아요.')
                opened.add(what)
            else:
                opened.discard(what)
            self._send(plan_id, 'door', {'id': user['id'], 'what': what, 'open': is_open}, skip_user=user['id'])
        return {}

    def edit(self, user, plan_id, b):
        """바뀐 것만 저장하고 모두에게 알림 (보낸 사람의 다른 창 포함, 보낸 창은 cid로 알아봄)"""
        cid = b.get('cid')
        if cid is not None and (not isinstance(cid, str) or not CID_RE.fullmatch(cid)):
            raise InteriorError('화면 이름이 올바르지 않아요.')
        with self.edit_lock:
            r = interior.edit(user, plan_id, b.get('ops'), b.get('nextId'))
            with self.lock:
                self._send(plan_id, 'edit', {'uid': user['id'], 'name': user['name'], 'cid': cid, 'rev': r['rev'],
                                             'nextId': r['nextId'], 'ops': r['ops']})
        return r

    def save(self, user, plan_id, data, rev, force, cid=None):
        """도면 전체 저장 (충돌 알림에서 '내 것으로' · 옛 도면 바꾸기) → 모두에게 reload"""
        if cid is not None and (not isinstance(cid, str) or not CID_RE.fullmatch(cid)):
            cid = None
        with self.edit_lock:
            r = interior.save(user, plan_id, data, rev, force)
            with self.lock:
                self._send(plan_id, 'reload', {'uid': user['id'], 'name': user['name'], 'rev': r['rev'], 'cid': cid})
        return r

    def set_look(self, user, look):
        look = clean_look(look)
        with _db() as conn, conn:
            conn.execute("INSERT INTO interior_avatars(user_id, look, updated_at) VALUES(?, ?, ?) "
                         "ON CONFLICT(user_id) DO UPDATE SET look = excluded.look, updated_at = excluded.updated_at",
                         (user['id'], json.dumps(look), _now()))
        with self.lock:
            plans = {c.plan for c in self.conns if c.user['id'] == user['id']}
            if plans:
                self.looks[user['id']] = look
            for p in plans:
                self._send(p, 'look', {'id': user['id'], 'look': look})
        return {'look': look}

    def chat(self, user, plan_id, text):
        if not isinstance(text, str) or not text.strip():
            raise InteriorError('보낼 말을 넣어 주세요.')
        text = ' '.join(text.split())[:CHAT_LEN]
        with self.lock:
            if user['id'] not in self._users_in(plan_id):
                raise InteriorError('함께 보기에 들어와 있지 않아요.')
            if self._too_soon('chat', user['id'], CHAT_GAP):
                raise InteriorError('조금 천천히 보내 주세요.')
        now = _now()
        with _db() as conn, conn:
            cid = conn.execute("INSERT INTO interior_chat(plan_id, user_id, name, text, created_at) VALUES(?, ?, ?, ?, ?)",
                               (plan_id, user['id'], user['name'], text, now)).lastrowid
            conn.execute("""DELETE FROM interior_chat WHERE plan_id = ? AND id NOT IN
                            (SELECT id FROM interior_chat WHERE plan_id = ? ORDER BY id DESC LIMIT ?)""", (plan_id, plan_id, CHAT_KEEP))
        msg = {'id': cid, 'uid': user['id'], 'name': user['name'], 'text': text, 'at': now}
        with self.lock:
            self._send(plan_id, 'chat', msg)
        return {'chat': msg}

    def close_plan(self, plan_id):
        """도면을 지움: 보던 사람들의 연결을 끊음 (화면은 다른 도면을 열며 다시 들어옴)"""
        with self.lock:
            for c in self.conns:
                if c.plan == plan_id:
                    c.close()
            for d in (self.pos, self.last, self.holds):
                for k in [k for k in d if k[0] == plan_id]:
                    del d[k]
            self.doors.pop(plan_id, None)


def _plan_rev(plan_id):
    with _db() as conn:
        row = conn.execute("SELECT rev FROM interior_plans WHERE id = ?", (plan_id,)).fetchone()
    return row['rev'] if row else 0


def recent_chat(plan_id):
    with _db() as conn:
        rows = conn.execute("SELECT * FROM interior_chat WHERE plan_id = ? ORDER BY id DESC LIMIT ?", (plan_id, CHAT_SEND)).fetchall()
    return [{'id': r['id'], 'uid': r['user_id'], 'name': r['name'], 'text': r['text'], 'at': r['created_at']} for r in reversed(rows)]


HUB = Hub()
