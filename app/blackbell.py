"""게임 '검은 종'(/games/blackbell/)의 저장: 기사(레벨·장비·기술·금화·창고)와 하던 층.
기기가 아니라 계정에 두어 휴대폰에서 하던 것을 PC에서 이어서 해요. 표는 storage.py(blackbell_saves)

- 저장은 한 사람에 하나. 저장할 때마다 순번(seq)이 커지고, 어느 화면(dev)이 저장했는지도 함께 적어요
- 같은 화면이 이어서 보내면 순번이 큰 것을 받고, 다른 화면이면 그 화면이 마지막으로 본 순번(was)이 지금 것과 같을 때만 받아요.
  그래서 뒤늦게 온 옛 저장이나, 다른 기기에서 더 진행한 것을 모르는 저장이 덮어쓰지 못해요
- 싸움은 화면에서 셈하므로 서버는 있을 수 있는 값인지만 봐요 (레벨, 기술 점수, 칸 수, 크기)"""
import json

from games import RUN_ID, GameError, _json
from storage import _db, _now

# 아래 값은 blackbell-rules.js와 같아야 함 (tests/test_games_blackbell.py가 견줌)
FLOORS = ('납골당 1층', '납골당 2층', '납골당 3층', '지하 수로 1층', '지하 수로 2층', '지하 수로 3층', '성채 1층', '성채 2층', '성채 3층')
MAX_LV, BAG, STASH, SHOP, MAX_UP = 60, 18, 36, 6, 5
SLOTS = 8
RANKS = (5, 3, 5, 3, 1, 5, 3, 3, 3, 1, 5, 3, 5, 3, 1)          # 기술 열다섯이 오를 수 있는 단계
FREE = 3                                                         # 처음부터 배운 기술 셋 (점수를 쓰지 않음)
FLASKS = 3                                                       # 물약 주머니를 늘릴 수 있는 횟수
MAX_GOLD = 10 ** 8
SAVE_BYTES = 24000


def _int(value, lo, hi):
    return type(value) is int and lo <= value <= hi


def _item(a):
    """장비 하나: [칸, 전설 이름 또는 바탕 번호, 등급, 레벨, 품질, 벼린 단계, 새긴 횟수, 잠금, 능력, 값…]"""
    return (isinstance(a, list) and 8 <= len(a) <= 20 and _int(a[0], 0, SLOTS - 1) and (_int(a[1], 0, 99) or isinstance(a[1], str) and 0 < len(a[1]) <= 12)
            and _int(a[2], 0, 3) and _int(a[3], 1, 200) and _int(a[4], 1, 200) and _int(a[5], 0, MAX_UP))


def _items(rows, most):
    return isinstance(rows, list) and len(rows) <= most and all(_item(a) for a in rows)


def fits(data):
    """있을 수 있는 저장인지"""
    h, run = data.get('h'), data.get('run')
    if data.get('v') != 1 or data.get('at') not in ('town', 'floor') or not isinstance(h, dict):
        return False
    rank = h.get('rank')
    if not _int(h.get('lv'), 1, MAX_LV) or not _int(h.get('gold'), 0, MAX_GOLD) or not _int(h.get('xp'), 0, 10 ** 9):
        return False
    if not isinstance(rank, list) or len(rank) != len(RANKS) or not all(_int(r, 0, m) for r, m in zip(rank, RANKS)) or sum(rank) - FREE > h['lv'] - 1:
        return False
    if not isinstance(h.get('gear'), dict) or not _items(list(h['gear'].values()), SLOTS) or not _items(h.get('bag'), BAG) or not _items(h.get('stash'), STASH) or not _items(h.get('shop'), SHOP):
        return False
    if not _int(h.get('far'), 1, len(FLOORS) + 1) or not _int(h.get('flask'), 0, FLASKS) or not _int(h.get('kills'), 0, 10 ** 8) or not _int(h.get('wins'), 0, 10 ** 6):
        return False
    return run is None or isinstance(run, dict) and _int(run.get('d'), 1, min(h['far'], len(FLOORS)))


def _row(conn, user_id):
    return conn.execute("SELECT * FROM blackbell_saves WHERE user_id = ?", (user_id,)).fetchone()


def _state(row, user_id):
    return {'me': user_id, 'dev': row['dev'] if row else '', 'seq': row['seq'] if row else 0, 'data': _json(row['data']) if row else None}


def state(user_id):
    """게임 화면이 여는 데 필요한 모두"""
    with _db() as conn:
        return _state(_row(conn, user_id), user_id)


def brief(user_id):
    """게임 목록·대시보드 카드에 쓰는 한 줄 요약: 하던 층, 레벨, 어디까지 갔는지"""
    with _db() as conn:
        row = _row(conn, user_id)
    d = _json(row['data']) if row else {}
    h, run = d.get('h') or {}, d.get('run')
    far = min(h.get('far', 1), len(FLOORS))
    return {'run': {'place': FLOORS[run['d'] - 1], 'level': h['lv'], 'floor': run['d'], 'floors': len(FLOORS)} if run else None,
            'rank': None, 'players': 0, 'best': h.get('lv', 0), 'plays': 1 if row else 0, 'where_to': FLOORS[far - 1], 'cleared': h.get('far', 1) > len(FLOORS)}


def save(user_id, dev, seq, was, data):
    """지금 상태 두기. 다른 화면에서 더 진행한 것이 있으면 두지 않고 {'stale': True, 'state': 지금 저장된 것}"""
    if not isinstance(dev, str) or not RUN_ID.fullmatch(dev) or not _int(seq, 1, 10 ** 9) or not _int(was, 0, 10 ** 9) or not isinstance(data, dict):
        raise GameError('저장할 수 없는 기록이에요.')
    text = json.dumps(data, ensure_ascii=False, separators=(',', ':'))
    if len(text.encode('utf-8')) > SAVE_BYTES or not fits(data):
        raise GameError('저장할 수 없는 기록이에요.')
    with _db() as conn, conn:
        row = _row(conn, user_id)
        if row and not (seq > row['seq'] and (row['dev'] == dev or row['seq'] == was)):
            return {'stale': True, 'state': _state(row, user_id)}
        conn.execute("INSERT INTO blackbell_saves(user_id, seq, dev, data, updated_at) VALUES(?, ?, ?, ?, ?) "
                     "ON CONFLICT(user_id) DO UPDATE SET seq = excluded.seq, dev = excluded.dev, data = excluded.data, updated_at = excluded.updated_at", (user_id, seq, dev, text, _now()))
    return {'stale': False, 'me': user_id}
