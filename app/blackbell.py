"""게임 '검은 종'(/games/blackbell/)의 저장: 기사(레벨·장비·기술·금화·창고)와 하던 층, 끝없는 나락의 이번 주 가족 순위.
기기가 아니라 계정에 두어 휴대폰에서 하던 것을 PC에서 이어서 해요. 표는 storage.py(blackbell_saves, blackbell_pit)

- 저장은 한 사람에 하나. 저장할 때마다 순번(seq)이 커지고, 어느 화면(dev)이 저장했는지도 함께 적어요
- 같은 화면이 이어서 보내면 순번이 큰 것을 받고, 다른 화면이면 그 화면이 마지막으로 본 순번(was)이 지금 것과 같을 때만 받아요.
  그래서 뒤늦게 온 옛 저장이나, 다른 기기에서 더 진행한 것을 모르는 저장이 덮어쓰지 못해요
- 싸움은 화면에서 셈하므로 서버는 있을 수 있는 값인지만 봐요 (레벨, 기술 점수, 칸 수, 크기)
- 함께 하기는 blackbell_live.py. 함께 간 나락의 깊이는 저장과 상관없이 blackbell_pals 표에 따로 적어요 (together)
- 나락의 순위는 저장에 담긴 이번 주 기록(week)을 받아 적어요. 지난주에 끊긴 채 하고 늦게 올린 것도 그 주의 기록으로 넣어요"""
import json
from datetime import date, timedelta

from accounts import has_feature_sql
from games import RUN_ID, GameError, _json, week_start
from storage import _db, _now

# 아래 값은 blackbell-rules.js와 같아야 함 (tests/test_games_blackbell.py가 견줌)
FLOORS = ('납골당 1층', '납골당 2층', '납골당 3층', '지하 수로 1층', '지하 수로 2층', '지하 수로 3층', '성채 1층', '성채 2층', '성채 3층', '주조소 1층', '주조소 2층', '주조소 3층')
MAX_LV, BAG, STASH, SHOP, MAX_UP = 60, 25, 36, 6, 5
SLOTS = 8
RANKS = (5, 3, 5, 3, 1, 5, 3, 3, 3, 1, 5, 3, 5, 3, 1)          # 기술 열다섯이 오를 수 있는 단계
FREE = 3                                                         # 처음부터 배운 기술 셋 (점수를 쓰지 않음)
FLASKS = 3                                                       # 물약 주머니를 늘릴 수 있는 횟수
MAX_GOLD = 10 ** 8
SAVE_BYTES = 24000
MAX_DEEP = 999                                                   # 끝없는 나락의 깊이
BLESS = ('haste', 'husk', 'breath', 'edge', 'might', 'ward', 'well', 'wind', 'flask', 'flame')
BLESS_MOST = 3                                                   # 같은 축복이 겹치는 횟수
MAX_TRIAL = 9                                                    # 시련의 단계
FORM_LV = (5, 10, 15)                                            # 기술 갈래가 열리는 레벨
LEGENDS = 60                                                     # 전설 도감에 적힐 수 있는 가짓수 (지금은 31)
# 뒤에 더한 것. 그 전에 저장한 기사에는 없음
LATER = {'deep': 0, 'week': None, 'form': [0, 0, 0], 'bell': 0, 'codex': [], 'top': 0, 'tfar': 1, 'quest': None}


def _int(value, lo, hi):
    return type(value) is int and lo <= value <= hi


def _item(a):
    """장비 하나: [칸, 전설 이름 또는 바탕 번호, 등급, 레벨, 품질, 벼린 단계, 새긴 횟수, 잠금, 능력, 값…]"""
    return (isinstance(a, list) and 8 <= len(a) <= 20 and _int(a[0], 0, SLOTS - 1) and (_int(a[1], 0, 99) or isinstance(a[1], str) and 0 < len(a[1]) <= 12)
            and _int(a[2], 0, 3) and _int(a[3], 1, 200) and _int(a[4], 1, 200) and _int(a[5], 0, MAX_UP))


def _items(rows, most):
    return isinstance(rows, list) and len(rows) <= most and all(_item(a) for a in rows)


def _pit(a, deep):
    """하던 나락의 층: n 깊이, r 지역, q 다음 지역, f 시작한 깊이, b 축복, o 고르지 않은 축복"""
    return (isinstance(a, dict) and _int(a.get('n'), 1, max(1, deep)) and _int(a.get('f'), 1, a['n']) and _int(a.get('r'), 0, 3) and _int(a.get('q'), 0, 3) and _int(a.get('o'), 0, MAX_DEEP)
            and isinstance(a.get('b'), dict) and all(k in BLESS and _int(n, 1, BLESS_MOST) for k, n in a['b'].items()))


def _week(w, h):
    """이번 주 나락의 기록 [월요일, 깊이, 레벨]"""
    try:
        return isinstance(w, list) and len(w) == 3 and isinstance(w[0], str) and len(w[0]) == 10 and date.fromisoformat(w[0]).weekday() == 0 and _int(w[1], 1, h['deep']) and _int(w[2], 1, h['lv'])
    except ValueError:
        return False


def _quest(q):
    """오늘의 의뢰 [날, [[의뢰, 지역, 한 만큼, 받았는지] 셋], 상자를 받았는지]"""
    try:
        return (isinstance(q, list) and len(q) == 3 and isinstance(q[0], str) and len(q[0]) == 10 and bool(date.fromisoformat(q[0])) and _int(q[2], 0, 1) and isinstance(q[1], list) and len(q[1]) == 3
                and all(isinstance(a, list) and len(a) == 4 and isinstance(a[0], str) and 0 < len(a[0]) <= 12 and _int(a[1], 0, 3) and _int(a[2], 0, 1000) and _int(a[3], 0, 1) for a in q[1]))
    except ValueError:
        return False


def _more(h):
    """기술 갈래, 종이 찬 만큼, 전설 도감, 시련, 의뢰"""
    form, codex = h['form'], h['codex']
    return (isinstance(form, list) and len(form) == 3 and all(_int(f, 0, 3) and (not f or h['lv'] >= FORM_LV[f - 1]) for f in form) and _int(h['bell'], 0, 100)
            and isinstance(codex, list) and len(codex) <= LEGENDS and all(isinstance(k, str) and 0 < len(k) <= 12 for k in codex) and len(set(codex)) == len(codex)
            and _int(h['top'], 0, MAX_TRIAL if h['far'] > len(FLOORS) else 0) and _int(h['tfar'], 1, len(FLOORS) + 1) and (h['quest'] is None or _quest(h['quest'])))


def _floor(run, h):
    """하던 여정의 층: 열린 곳인지 (tr은 시련 단계)"""
    t = run.get('tr', 0)
    return _int(t, 0, h['top']) and _int(run.get('d'), 1, min(h['tfar'] if t and t == h['top'] else h['far'], len(FLOORS)))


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
    # 나락과 시련은 마지막 층을 지나야 열림
    h = {**LATER, **h}
    if not _int(h['deep'], 0, MAX_DEEP if h['far'] > len(FLOORS) else 0) or h['week'] is not None and not _week(h['week'], h) or not _more(h):
        return False
    if run is None:
        return True
    return isinstance(run, dict) and (_pit(run['a'], h['deep']) if 'a' in run else _floor(run, h))


def _row(conn, user_id):
    return conn.execute("SELECT * FROM blackbell_saves WHERE user_id = ?", (user_id,)).fetchone()


def _state(row, user_id):
    return {'me': user_id, 'dev': row['dev'] if row else '', 'seq': row['seq'] if row else 0, 'data': _json(row['data']) if row else None}


def _ranking(conn, week):
    """[{id, name, depth, level}] 그 주에 나락에서 가장 깊이 간 사람부터. 같으면 먼저 닿은 사람이 위"""
    return [dict(r) for r in conn.execute(f"""
        SELECT u.id, u.name, p.depth, p.level FROM blackbell_pit p JOIN ledger_users u ON u.id = p.user_id
        WHERE p.week = ? AND {has_feature_sql('u', 'games')} ORDER BY p.depth DESC, p.reached_at, u.id
    """, (week,))]


def _pals(conn, week, user_id):
    """[{names, depth, me}] 그 주에 함께 간 나락에서 가장 깊이 간 사람들부터. 탈퇴하거나 게임 기능이 없어진 사람이 낀 줄은 뺌"""
    names = {r['id']: r['name'] for r in conn.execute(f"SELECT u.id, u.name FROM ledger_users u WHERE {has_feature_sql('u', 'games')}")}
    rows = []
    for r in conn.execute("SELECT who, depth FROM blackbell_pals WHERE week = ? ORDER BY depth DESC, reached_at, who", (week,)):
        who = [int(i) for i in r['who'].split(',')]
        if all(i in names for i in who):
            rows.append({'names': [names[i] for i in who], 'depth': r['depth'], 'me': user_id in who})
    return rows


def together(ids, depth):
    """함께 간 나락에서 새 깊이에 닿음. 같은 사람들끼리는 한 주에 가장 깊은 것 하나만"""
    if len(set(ids)) < 2 or not _int(depth, 1, MAX_DEEP):
        return
    with _db() as conn, conn:
        conn.execute("INSERT INTO blackbell_pals(week, who, depth, reached_at) VALUES(?, ?, ?, ?) "
                     "ON CONFLICT(week, who) DO UPDATE SET depth = excluded.depth, reached_at = excluded.reached_at WHERE excluded.depth > depth",
                     (week_start().date().isoformat(), ','.join(str(i) for i in sorted(set(ids))), depth, _now()))


def _pit_week(conn, user_id):
    start = week_start().date()
    last = _ranking(conn, (start - timedelta(days=7)).isoformat())[:1]
    return {'week': start.isoformat(), 'rows': [{'name': r['name'], 'depth': r['depth'], 'level': r['level'], 'me': r['id'] == user_id} for r in _ranking(conn, start.isoformat())],
            'pals': _pals(conn, start.isoformat(), user_id), 'last': {'name': last[0]['name'], 'depth': last[0]['depth']} if last else None}


def state(user_id):
    """게임 화면이 여는 데 필요한 모두"""
    with _db() as conn:
        return {**_state(_row(conn, user_id), user_id), 'pit': _pit_week(conn, user_id)}


def brief(user_id):
    """게임 목록·대시보드 카드에 쓰는 한 줄 요약: 하던 층, 레벨, 어디까지 갔는지"""
    with _db() as conn:
        row, ranks = _row(conn, user_id), _pit_week(conn, user_id)['rows']
    d = _json(row['data']) if row else {}
    h, run = d.get('h') or {}, d.get('run')
    far, pit = min(h.get('far', 1), len(FLOORS)), run and run.get('a')
    where = pit and {'place': f"나락 깊이 {pit['n']}", 'level': h['lv'], 'floor': pit['n'], 'floors': max(pit['n'], h['deep'])} or run and {'place': FLOORS[run['d'] - 1] + (f", 시련 {run['tr']}" if run.get('tr') else ''), 'level': h['lv'], 'floor': run['d'], 'floors': len(FLOORS)}
    return {'run': where or None, 'rank': next((i + 1 for i, r in enumerate(ranks) if r['me']), None), 'players': len(ranks), 'deep': h.get('deep', 0),
             'best': h.get('lv', 0), 'plays': 1 if row else 0, 'where_to': FLOORS[far - 1], 'cleared': h.get('far', 1) > len(FLOORS)}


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
        week, start = data['h'].get('week'), week_start().date()
        if week and week[0] in (start.isoformat(), (start - timedelta(days=7)).isoformat()):
            conn.execute("INSERT INTO blackbell_pit(user_id, week, depth, level, reached_at) VALUES(?, ?, ?, ?, ?) "
                         "ON CONFLICT(user_id, week) DO UPDATE SET depth = excluded.depth, level = excluded.level, reached_at = excluded.reached_at WHERE excluded.depth > depth", (user_id, *week, _now()))
    return {'stale': False, 'me': user_id}
