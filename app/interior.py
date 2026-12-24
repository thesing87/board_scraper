"""3D 인테리어 (/interior/): 방 크기를 넣어 방을 만들고 가구를 치수대로 넣어 끌어서 배치하는 도면. 표는 storage.py의 interior_plans

- 가계부 계정으로 로그인한 사람 모두가 같은 도면들을 함께 보고 고침 (우리 집 도면을 식구가 같이 꾸밈)
- 도면 하나 = 방들(방마다 크기·바닥·벽 색·천장) + 가구 + 문·현관문·창문·샷시창·베란다 입구(방의 변에 붙음) + 칸막이 벽. 화면이 그대로 JSON으로 보내고 여기서 모양을 검사해 저장
- 화면이 고칠 때마다 자동 저장. rev(고친 차례)를 함께 보내, 그사이 다른 사람이 먼저 고쳤으면 덮어쓰지 않고 알림 (InteriorConflict)
- 이름·색·종류처럼 화면에 그대로 그리는 값은 정해진 모양만 받음 (다른 사람이 넣은 값이 화면에서 코드로 실행되지 않게)
"""
import base64
import json
import math
import re
import secrets
import threading
import time

from storage import _db, _now

NAME_MAX = 30
PLANS_MAX = 30
ITEMS_MAX = 400
OPENINGS_MAX = 80
PARTS_MAX = 60
OUTSIDE_MAX = 200
OUTSIDE_KINDS = ('pine', 'round', 'bush')
DATA_BYTES_MAX = 400 * 1024
ITEM_NAME_MAX = 40
SIZE_MAX = 5000          # cm, 가구·방 한 변의 상한 (50m)
POS_MAX = 10000          # cm, 위치의 절댓값 상한
COLOR_RE = re.compile(r'^#[0-9a-fA-F]{6}$')
# 벽: 옛 도면은 집 둘레 n번째 벽(back2 …), 지금은 방 번호+변 (r13t: 13번 방의 뒤(t)·앞(b)·왼(l)·오른(r) 변)
EDGE_RE = re.compile(r'^((back|front|left|right)\d{0,2}|r\d{1,10}[tblr])$')
ITEM_TYPES = ('bed', 'sofa', 'desk', 'table', 'chair', 'wardrobe', 'shelf', 'tvstand', 'tv', 'fridge', 'plant', 'lamp', 'box', 'rug', 'syshelf', 'sink', 'kcab', 'island', 'wc', 'basin', 'shower', 'tub',
              'washer', 'dryer', 'acwall', 'acstand', 'curtain', 'vanity', 'babybed', 'coffee', 'dresser', 'shoecab', 'pillar')
ITEM_MODES = ('shelf', 'rod', 'mix', 'low', 'upper', 'tall', 'left', 'right', 'glass3', 'round')
OPENING_TYPES = ('door', 'window', 'balcony', 'sash', 'entry')
FLOORS = ('oak', 'light', 'tile')
SHAPES = ('rect', 'L', 'U')
CUT_POS = ('fr', 'fl', 'br', 'bl', 'front', 'back', 'left', 'right')
ROOMS_MAX = 40
ROOM_NAME_MAX = 20
ROOM_KINDS = ('room', 'hall', 'bath', 'bal', 'entry', 'pantry', 'dress', 'kitchen', 'living', 'toilet')
JOINT_RE = re.compile(r'^\d{1,10}-\d{1,10}$')
WALL_KEY_RE = re.compile(r'^(r\d{1,10}[tblr]|\d{1,10}-\d{1,10})$')   # 두께를 따로 정한 벽: 방의 변(바깥 벽) 또는 두 방 사이
WALL_T_MIN, WALL_T_MAX = 5, 40   # cm
# 평면도 그림 (따라 그리기용 밑그림): 도면 JSON과 따로 저장 (고칠 때마다 다시 보내지 않게)
UNDER_BYTES_MAX = 3 * 1024 * 1024
UNDER_RE = re.compile(r'^data:image/(jpeg|png|webp);base64,[A-Za-z0-9+/]+={0,2}$')


# 내보낸 그림 받기 (앱 웹뷰는 화면에서 만든 그림을 저장하지 못해, 서버에 잠깐 두고 10분짜리 열쇠 주소로 받게 함)
EXPORT_BYTES_MAX = 6 * 1024 * 1024
EXPORT_SECONDS = 600
EXPORT_KEEP = 20                     # 한꺼번에 두는 그림 수 (넘으면 오래된 것부터 버림)
EXPORT_RE = re.compile(r'^data:image/(png|jpeg);base64,([A-Za-z0-9+/]+={0,2})$')
EXPORT_NAME_BAD = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
_exports = {}                        # 열쇠 → (그림, 종류, 파일 이름, 끝나는 시각)
_exports_lock = threading.Lock()


class InteriorError(ValueError):
    """사용자에게 그대로 보여 줄 수 있는 거절 이유"""


class InteriorConflict(InteriorError):
    """그사이 다른 사람이 먼저 고침"""


def _num(v, lo=-POS_MAX, hi=POS_MAX, what='값'):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise InteriorError(f'{what}이 올바르지 않아요.')
    if v < lo or v > hi:
        raise InteriorError(f'{what}이 너무 크거나 작아요.')
    return round(float(v), 2) if v != int(v) else int(v)


def _opt_num(v, lo=-POS_MAX, hi=POS_MAX, what='값'):
    return None if v is None else _num(v, lo, hi, what)


def _color(v):
    if not isinstance(v, str) or not COLOR_RE.fullmatch(v):
        raise InteriorError('색이 올바르지 않아요.')
    return v.lower()


def _pick(v, choices, what):
    if v not in choices:
        raise InteriorError(f'{what}이 올바르지 않아요.')
    return v


def _id(v):
    if isinstance(v, bool) or not isinstance(v, int) or v < 0 or v > 10 ** 9:
        raise InteriorError('번호가 올바르지 않아요.')
    return v


def _list(v, limit, what):
    if not isinstance(v, list):
        raise InteriorError(f'{what} 목록이 올바르지 않아요.')
    if len(v) > limit:
        raise InteriorError(f'{what}은 {limit}개까지 넣을 수 있어요.')
    return [x if isinstance(x, dict) else {} for x in v]


def clean_data(d):
    """화면이 보낸 도면 → 정해진 모양만 남긴 dict. 틀리면 InteriorError"""
    if not isinstance(d, dict) or not isinstance(d.get('room'), dict):
        raise InteriorError('도면이 올바르지 않아요.')
    r = d['room']
    cut = r.get('cut') if isinstance(r.get('cut'), dict) else {}
    room = {
        'w': _num(r.get('w'), 50, SIZE_MAX, '방 가로'), 'd': _num(r.get('d'), 50, SIZE_MAX, '방 세로'), 'h': _num(r.get('h'), 100, 1000, '천장 높이'),
        'floor': _pick(r.get('floor', 'oak'), FLOORS, '바닥'), 'wall': _color(r.get('wall', '#f3ede4')),
        'shape': _pick(r.get('shape', 'rect'), SHAPES, '방 모양'),
        'cut': {'pos': _pick(cut.get('pos', 'fr'), CUT_POS, '잘라낼 곳'), 'w': _num(cut.get('w', 150), 0, SIZE_MAX, '잘라낼 가로'),
                'd': _num(cut.get('d', 120), 0, SIZE_MAX, '잘라낼 세로'), 'off': _opt_num(cut.get('off'), what='홈 위치')},
    }
    # 여러 방·복도: 방마다 네모(cm). 없으면(옛 도면) 화면이 shape·cut으로 만들어 씀
    if 'rooms' in r:
        rooms = []
        for q in _list(r.get('rooms'), ROOMS_MAX, '방'):
            name = q.get('name')
            if not isinstance(name, str):
                raise InteriorError('방 이름이 올바르지 않아요.')
            rooms.append({'id': _id(q.get('id')), 'name': name.strip()[:ROOM_NAME_MAX] or '방', 'kind': _pick(q.get('kind', 'room'), ROOM_KINDS, '방 종류'),
                          'x': _num(q.get('x'), what='방 위치'), 'z': _num(q.get('z'), what='방 위치'),
                          'w': _num(q.get('w'), 50, SIZE_MAX, '방 가로'), 'd': _num(q.get('d'), 50, SIZE_MAX, '방 세로'),
                          # 방마다 따로: 바닥·벽 색·천장 높이 (없으면 집 기본값)
                          **({'floor': q['floor']} if q.get('floor') in FLOORS else {}),
                          **({'wall': _color(q['wall'])} if q.get('wall') is not None else {}),
                          **({'h': _num(q['h'], 100, 1000, '천장 높이')} if q.get('h') is not None else {})})
        if not rooms:
            raise InteriorError('방이 하나는 있어야 해요.')
        if len({q['id'] for q in rooms}) != len(rooms):
            raise InteriorError('같은 방 번호가 두 번 있어요.')
        room['rooms'] = rooms
    if 'open' in r:   # 벽 없이 트인 방 사이 ('작은 번호-큰 번호')
        op = r.get('open')
        if not isinstance(op, list) or len(op) > 400 or not all(isinstance(k, str) and JOINT_RE.fullmatch(k) for k in op):
            raise InteriorError('트인 곳 목록이 올바르지 않아요.')
        room['open'] = list(dict.fromkeys(op))
    # 벽 두께(cm): 집 전체 wt {out 바깥 벽, in 방 사이 벽}, 따로 정한 벽 wx {벽: 두께}. 없으면(옛 도면) 화면이 12로 봄
    if isinstance(r.get('wt'), dict):
        wt = {k: _num(r['wt'][k], WALL_T_MIN, WALL_T_MAX, '벽 두께') for k in ('out', 'in') if r['wt'].get(k) is not None}
        if wt:
            room['wt'] = wt
    if isinstance(r.get('wx'), dict) and r['wx']:
        if len(r['wx']) > 600 or not all(isinstance(k, str) and WALL_KEY_RE.fullmatch(k) for k in r['wx']):
            raise InteriorError('따로 정한 벽 목록이 올바르지 않아요.')
        room['wx'] = {k: _num(v, WALL_T_MIN, WALL_T_MAX, '벽 두께') for k, v in r['wx'].items()}
    if isinstance(r.get('under'), dict):   # 평면도 그림 놓을 자리: 가운데(cm)·가로 폭(cm)·돌림(90° 단위)·진하기
        u = r['under']
        room['under'] = {'x': _num(u.get('x', 0), what='그림 위치'), 'z': _num(u.get('z', 0), what='그림 위치'), 'w': _num(u.get('w', 500), 10, POS_MAX, '그림 크기'),
                         'rot': _pick(u.get('rot', 0), (0, 90, 180, 270), '그림 방향'), 'op': _num(u.get('op', 0.5), 0.05, 1, '그림 진하기'),
                         'on': u.get('on') is not False}
    items = []
    for it in _list(d.get('items', []), ITEMS_MAX, '가구'):
        name = it.get('name')
        if not isinstance(name, str):
            raise InteriorError('가구 이름이 올바르지 않아요.')
        # 기둥: 높이·색은 저장하지 않음 (화면이 선 자리 방의 천장·벽 색으로 그림)
        look = {} if it.get('type') == 'pillar' else {'h': _num(it.get('h'), 0.1, SIZE_MAX, '가구 크기'), 'color': _color(it.get('color'))}
        items.append({
            'id': _id(it.get('id')), 'type': _pick(it.get('type'), ITEM_TYPES, '가구 종류'), 'name': name.strip()[:ITEM_NAME_MAX],
            'w': _num(it.get('w'), 0.1, SIZE_MAX, '가구 크기'), 'd': _num(it.get('d'), 0.1, SIZE_MAX, '가구 크기'), **look,
            'x': _num(it.get('x'), what='위치'), 'z': _num(it.get('z'), what='위치'), 'y': _num(it.get('y', 0), what='높이'),
            'rot': _num(it.get('rot', 0), -3600, 3600, '회전'), **({'yAuto': True} if it.get('yAuto') is True else {}),
            **({'hidden': True} if it.get('hidden') is True else {}),
            **({'mode': it['mode']} if it.get('mode') in ITEM_MODES else {}),  # 시스템 선반 칸: 선반·옷봉·선반+옷봉
        })
    openings = []
    for o in _list(d.get('openings', []), OPENINGS_MAX, '문·창문'):
        wall = o.get('wall')
        if not isinstance(wall, str) or not EDGE_RE.fullmatch(wall):
            raise InteriorError('문·창문의 벽이 올바르지 않아요.')
        openings.append({
            'id': _id(o.get('id')), 'type': _pick(o.get('type'), OPENING_TYPES, '문·창문 종류'), 'wall': wall,
            'off': _num(o.get('off'), what='문 위치'), 'w': _num(o.get('w'), 1, SIZE_MAX, '문 폭'), 'h': _num(o.get('h'), 1, 1000, '문 높이'),
            'sill': _num(o.get('sill', 0), 0, 1000, '창문 높이'), 'hinge': _pick(o.get('hinge', 'left'), ('left', 'right'), '경첩'),
            'swing': _pick(o.get('swing', 'in'), ('in', 'out'), '여는 방향'),
            **({'dd': True} if o.get('dd') is True else {}),   # 양문
        })
    parts = []
    for p in _list(d.get('parts', []), PARTS_MAX, '칸막이 벽'):
        parts.append({
            'id': _id(p.get('id')), 'axis': _pick(p.get('axis'), ('v', 'h'), '칸막이 방향'),
            'at': _num(p.get('at'), what='칸막이 위치'), 'a0': _num(p.get('a0'), what='칸막이 위치'), 'len': _num(p.get('len'), 1, SIZE_MAX, '칸막이 길이'),
            't': _num(p.get('t', 10), 1, 100, '칸막이 두께'), 'dw': _num(p.get('dw', 0), 0, SIZE_MAX, '문 구멍 폭'),
            'doff': _opt_num(p.get('doff'), what='문 구멍 위치'), 'dh': _num(p.get('dh', 210), 0, 1000, '문 높이'),
            # 문짝(dk)·양문(dd)·열리는 쪽(dside)·경첩(dlo), 방 사이 벽이면 그 두 방(rj)
            **({'dk': 'door'} if p.get('dk') == 'door' else {}), **({'dd': True} if p.get('dd') is True else {}),
            'dside': -1 if p.get('dside') == -1 else 1, 'dlo': p.get('dlo') is not False,
            **({'rj': p['rj']} if isinstance(p.get('rj'), str) and JOINT_RE.fullmatch(p['rj']) else {}),
        })
    # 바깥 나무·덤불: 없으면(옛 도면) 화면이 기본 풍경을 만들어 넣으므로, 빈 목록과 구분해 그대로 둠
    outside = None
    if 'outside' in d:
        outside = []
        for o in _list(d.get('outside'), OUTSIDE_MAX, '바깥 나무'):
            c = o.get('c', 0)
            outside.append({
                'id': _id(o.get('id')), 'kind': _pick(o.get('kind'), OUTSIDE_KINDS, '나무 종류'),
                'x': _num(o.get('x'), what='나무 위치'), 'z': _num(o.get('z'), what='나무 위치'),
                's': _num(o.get('s', 1), 0.2, 4, '나무 크기'), 'rot': _num(o.get('rot', 0), -3600, 3600, '나무 방향'),
                'c': _pick(c, (0, 1, 2, 3), '나무 색'),
            })
    ids = [x['id'] for x in items + openings + parts + (outside or [])]
    if len(set(ids)) != len(ids):
        raise InteriorError('같은 번호가 두 번 있어요.')
    ids += [q['id'] for q in room.get('rooms', [])]
    next_id = d.get('nextId')
    next_id = max([_id(next_id) if next_id is not None else 1, *[i + 1 for i in ids]])
    out = {'room': room, 'nextId': next_id, 'openings': openings, 'items': items, 'parts': parts}
    if outside is not None:
        out['outside'] = outside
    return out


def _name(v):
    if not isinstance(v, str) or not v.strip():
        raise InteriorError('도면 이름을 넣어 주세요.')
    return v.strip()[:NAME_MAX]


def _dump(data):
    s = json.dumps(clean_data(data), ensure_ascii=False, separators=(',', ':'))
    if len(s.encode('utf-8')) > DATA_BYTES_MAX:
        raise InteriorError('도면이 너무 커요.')
    return s


def _summary(row):
    return {'id': row['id'], 'name': row['name'], 'rev': row['rev'], 'updated_at': row['updated_at'], 'updated_by': row['updated_name']}


_LIST_SQL = """SELECT p.*, u.name AS updated_name FROM interior_plans p LEFT JOIN ledger_users u ON u.id = p.updated_by"""


def plans():
    """도면 목록 (최근에 고친 것부터)"""
    with _db() as conn:
        return [_summary(r) for r in conn.execute(_LIST_SQL + " ORDER BY p.updated_at DESC, p.id DESC")]


def get(plan_id):
    """도면 하나 (data 포함). 없으면 InteriorError"""
    with _db() as conn:
        row = conn.execute(_LIST_SQL + " WHERE p.id = ?", (_id(plan_id),)).fetchone()
        under = conn.execute("SELECT img FROM interior_unders WHERE plan_id = ?", (plan_id,)).fetchone() if row else None
    if not row:
        raise InteriorError('도면이 없어요. 다른 사람이 지웠을 수 있어요.')
    return {**_summary(row), 'data': json.loads(row['data']), 'under': under['img'] if under else None}


def set_under(user, plan_id, img):
    """평면도 그림 올리기(data: URL, jpeg·png·webp) · 빼기(img None)"""
    if img is not None and (not isinstance(img, str) or len(img) > UNDER_BYTES_MAX or not UNDER_RE.fullmatch(img)):
        raise InteriorError('그림이 너무 크거나 올바르지 않아요.')
    with _db() as conn, conn:
        if not conn.execute("SELECT 1 FROM interior_plans WHERE id = ?", (_id(plan_id),)).fetchone():
            raise InteriorError('도면이 없어요.')
        if img is None:
            conn.execute("DELETE FROM interior_unders WHERE plan_id = ?", (plan_id,))
        else:
            conn.execute("INSERT INTO interior_unders(plan_id, img, updated_at) VALUES(?, ?, ?) "
                         "ON CONFLICT(plan_id) DO UPDATE SET img = excluded.img, updated_at = excluded.updated_at", (plan_id, img, _now()))
    return {}


def add(user, name, data):
    """새 도면 → 요약"""
    name, s, now = _name(name), _dump(data), _now()
    with _db() as conn, conn:
        if conn.execute("SELECT COUNT(*) FROM interior_plans").fetchone()[0] >= PLANS_MAX:
            raise InteriorError(f'도면은 {PLANS_MAX}개까지 만들 수 있어요.')
        plan_id = conn.execute("""INSERT INTO interior_plans(name, data, rev, created_by, updated_by, created_at, updated_at)
                                  VALUES(?, ?, 1, ?, ?, ?, ?)""", (name, s, user['id'], user['id'], now, now)).lastrowid
    return {'id': plan_id, 'name': name, 'rev': 1, 'updated_at': now, 'updated_by': user['name']}


def copy(user, plan_id, name):
    """도면을 그대로 베낀 새 도면 (밑에 깐 평면도 그림까지, 채팅은 빼고) → 요약. 배치를 '1안·2안'으로 견줄 때"""
    name, now = _name(name), _now()
    with _db() as conn, conn:
        row = conn.execute("SELECT data FROM interior_plans WHERE id = ?", (_id(plan_id),)).fetchone()
        if not row:
            raise InteriorError('도면이 없어요. 다른 사람이 지웠을 수 있어요.')
        if conn.execute("SELECT COUNT(*) FROM interior_plans").fetchone()[0] >= PLANS_MAX:
            raise InteriorError(f'도면은 {PLANS_MAX}개까지 만들 수 있어요.')
        new_id = conn.execute("""INSERT INTO interior_plans(name, data, rev, created_by, updated_by, created_at, updated_at)
                                 VALUES(?, ?, 1, ?, ?, ?, ?)""", (name, row['data'], user['id'], user['id'], now, now)).lastrowid
        conn.execute("INSERT INTO interior_unders(plan_id, img, updated_at) SELECT ?, img, ? FROM interior_unders WHERE plan_id = ?", (new_id, now, plan_id))
    return {'id': new_id, 'name': name, 'rev': 1, 'updated_at': now, 'updated_by': user['name']}


def save(user, plan_id, data, rev, force=False):
    """도면 고치기. rev가 지금 것과 다르면(그사이 다른 사람이 고침) force가 아니면 InteriorConflict → 새 rev"""
    s, now = _dump(data), _now()
    with _db() as conn, conn:
        row = conn.execute("SELECT rev FROM interior_plans WHERE id = ?", (_id(plan_id),)).fetchone()
        if not row:
            raise InteriorError('도면이 없어요. 다른 사람이 지웠을 수 있어요.')
        if not force and row['rev'] != rev:
            raise InteriorConflict('다른 사람이 이 도면을 먼저 고쳤어요.')
        conn.execute("UPDATE interior_plans SET data = ?, rev = rev + 1, updated_by = ?, updated_at = ? WHERE id = ?",
                     (s, user['id'], now, plan_id))
    return {'rev': row['rev'] + 1, 'updated_at': now}


EDIT_COLLS = ('items', 'openings', 'parts', 'outside')
EDIT_OPS_MAX = 1000


def edit(user, plan_id, ops, next_id=None):
    """함께 고치기: 바뀐 것만 도면에 합쳐 저장 → {rev, nextId, ops(서버가 다듬은 값), remap}

    ops: [{k: 'room', v: 방 전체} | {k: items·openings·parts·outside, id, v: 새 값 | None(지움), n: True(새로 넣음)}]
    - 다른 사람이 그사이 다른 것을 고쳤어도 덮어쓰지 않음 (rev를 보지 않음, 고친 것만 바꿈)
    - 새로 넣은 번호가 이미 있으면(두 사람이 동시에 넣음) 새 번호를 주고 remap {'items:12': 15}으로 알림
    - 다른 사람이 지운 것을 고친 것(n 없음)은 버림 (지운 쪽이 이김)
    """
    if not isinstance(ops, list) or not ops or len(ops) > EDIT_OPS_MAX:
        raise InteriorError('고친 내용이 올바르지 않아요.')
    now = _now()
    with _db() as conn, conn:
        row = conn.execute("SELECT data, rev FROM interior_plans WHERE id = ?", (_id(plan_id),)).fetchone()
        if not row:
            raise InteriorError('도면이 없어요. 다른 사람이 지웠을 수 있어요.')
        d = json.loads(row['data'])
        all_ids = [x.get('id') for k in EDIT_COLLS for x in d.get(k) or [] if isinstance(x, dict)]
        all_ids += [q.get('id') for q in (d.get('room') or {}).get('rooms') or [] if isinstance(q, dict)]
        nid = max([d.get('nextId') or 1, *[i + 1 for i in all_ids if isinstance(i, int)]])
        if next_id is not None:
            nid = max(nid, _id(next_id))
        remap, touched = {}, []
        for op in ops:
            if not isinstance(op, dict):
                raise InteriorError('고친 내용이 올바르지 않아요.')
            k, v = op.get('k'), op.get('v')
            if k == 'room':
                if not isinstance(v, dict):
                    raise InteriorError('방이 올바르지 않아요.')
                d['room'] = v
                for q in v.get('rooms') or []:
                    if isinstance(q, dict) and isinstance(q.get('id'), int) and not isinstance(q.get('id'), bool):
                        nid = max(nid, q['id'] + 1)
                touched.append(('room', None))
                continue
            if k not in EDIT_COLLS:
                raise InteriorError('고친 내용이 올바르지 않아요.')
            i = _id(op.get('id'))
            lst = d.get(k)
            if not isinstance(lst, list):
                lst = d[k] = []
            idx = next((n for n, x in enumerate(lst) if isinstance(x, dict) and x.get('id') == i), None)
            if v is None:
                if idx is not None:
                    del lst[idx]
                touched.append((k, i))
                continue
            if not isinstance(v, dict):
                raise InteriorError('고친 내용이 올바르지 않아요.')
            if op.get('n') is True:
                used = {x.get('id') for c in EDIT_COLLS for x in d.get(c) or [] if isinstance(x, dict)}
                if i in used:
                    remap[f'{k}:{i}'] = nid
                    i = nid
                lst.append({**v, 'id': i})
                nid = max(nid, i + 1)
            elif idx is None:
                continue          # 그사이 다른 사람이 지움
            else:
                lst[idx] = {**v, 'id': i}
            touched.append((k, i))
        d['nextId'] = nid
        clean = clean_data(d)
        s = json.dumps(clean, ensure_ascii=False, separators=(',', ':'))
        if len(s.encode('utf-8')) > DATA_BYTES_MAX:
            raise InteriorError('도면이 너무 커요.')
        conn.execute("UPDATE interior_plans SET data = ?, rev = rev + 1, updated_by = ?, updated_at = ? WHERE id = ?",
                     (s, user['id'], now, plan_id))
    out, seen = [], set()
    for k, i in reversed(touched):        # 같은 것을 여러 번 고쳤으면 마지막 값 하나만
        if (k, i) in seen:
            continue
        seen.add((k, i))
        if k == 'room':
            out.append({'k': 'room', 'v': clean['room']})
        else:
            v = next((x for x in clean.get(k) or [] if x['id'] == i), None)
            out.append({'k': k, 'id': i, 'v': v})
    return {'rev': row['rev'] + 1, 'updated_at': now, 'nextId': clean['nextId'], 'ops': out[::-1], 'remap': remap}


def make_export(user, img, name):
    """내보낸 그림(data: URL, png·jpeg)을 10분 동안 둠 → {url}. 주소의 열쇠가 곧 허락 (앱이 바깥에서 받아 로그인 쿠키가 없음)"""
    m = EXPORT_RE.fullmatch(img) if isinstance(img, str) and len(img) < EXPORT_BYTES_MAX * 4 // 3 + 100 else None
    if not m:
        raise InteriorError('그림이 너무 크거나 올바르지 않아요.')
    data = base64.b64decode(m.group(2))
    sig = b'\x89PNG\r\n\x1a\n' if m.group(1) == 'png' else b'\xff\xd8\xff'
    if len(data) > EXPORT_BYTES_MAX or not data.startswith(sig):
        raise InteriorError('그림이 너무 크거나 올바르지 않아요.')
    ext = 'png' if m.group(1) == 'png' else 'jpg'
    base = EXPORT_NAME_BAD.sub('', name if isinstance(name, str) else '').strip().rsplit('.', 1)[0][:60] or '인테리어'
    key, now = secrets.token_urlsafe(18), time.time()
    with _exports_lock:
        for k in [k for k, v in _exports.items() if v[3] < now]:
            del _exports[k]
        while len(_exports) >= EXPORT_KEEP:
            del _exports[min(_exports, key=lambda k: _exports[k][3])]
        _exports[key] = (data, m.group(1), f'{base}.{ext}', now + EXPORT_SECONDS)
    return {'url': f'/api/ledger/interior-dl/{key}.{ext}'}


def export_file(key):
    """열쇠 → (그림, 'png'|'jpeg', 파일 이름), 지났거나 없으면 None"""
    with _exports_lock:
        v = _exports.get(key)
    if not v or v[3] < time.time():
        return None
    return v[0], v[1], v[2]


def rename(user, plan_id, name):
    name = _name(name)
    with _db() as conn, conn:
        if not conn.execute("UPDATE interior_plans SET name = ? WHERE id = ?", (name, _id(plan_id))).rowcount:
            raise InteriorError('도면이 없어요.')
    return {'name': name}


def delete(user, plan_id):
    with _db() as conn, conn:
        conn.execute("DELETE FROM interior_plans WHERE id = ?", (_id(plan_id),))
        conn.execute("DELETE FROM interior_unders WHERE plan_id = ?", (plan_id,))
        conn.execute("DELETE FROM interior_chat WHERE plan_id = ?", (plan_id,))
    return {}
