"""게임 '심해 잠수정'(/games/submarine/)의 기록: 모은 돈, 키운 잠수정, 열린 바다, 도감, 이번 주 가족 순위.
기기가 아니라 계정에 두어 휴대폰에서 키운 잠수정을 PC에서 이어서 몰아요. 표는 storage.py(submarine_saves, submarine_dives)

- 잠수마다 번호(run)가 있어서 한 번의 값은 한 번만 받아요 (연결이 끊겨 다시 보내도). 한 번이 2분 안팎이라 하던 잠수는 따로 저장하지 않아요
- 건진 것의 값은 서버가 셈하고, 있을 수 없는 것(아직 안 열린 바다, 짐칸보다 많은 짐)은 있을 수 있는 만큼만 받아요
- 다음 바다는 앞 바다의 전설의 보물(LEGENDS)을 배까지 가져온 잠수가 있으면 열려요 (따로 저장하지 않고 잠수 기록에서 셈함)"""
import json
from datetime import timedelta

from accounts import has_feature_sql
from games import RUN_ID, GameError, _json, _number, week_start
from storage import _db, _now

# 아래 값은 submarine-rules.js와 같아야 함 (tests/test_games_submarine.py가 견줌)
SEAS = ('산호 바다', '가라앉은 도시', '불꽃 골짜기', '고래 무덤')
BASE = (0, 200, 900, 3000)                     # 그 바다의 맨 위 깊이(m)
DEEP = 80                                      # 한 바다 안에서 더 내려갈 수 있는 깊이보다 넉넉하게
LEGENDS = ('mask', 'crown', 'heart', 'star')   # 건져 오면 다음 바다가 열리는 보물
BIGS = ('turtle', 'whale', 'gsquid', 'levi')   # 바다마다 하나씩 사는 큰 생물 (음파로 만나면 도감에 적힘)
PAGES = (300, 1500, 5000, 15000)               # 도감 한 쪽(그 바다의 것 모두와 큰 생물)을 다 채우면 받는 돈
PAY = (
    {'clown': 8, 'tang': 12, 'puffer': 22, 'vase': 35, 'chest': 90, 'mask': 300},
    {'seahorse': 30, 'octo': 45, 'mola': 70, 'bust': 110, 'chest2': 260, 'crown': 900},
    {'firefly': 80, 'nautilus': 120, 'angler': 180, 'geode': 300, 'chest3': 700, 'heart': 2400},
    {'isopod': 200, 'dumbo': 300, 'gulper': 450, 'clam': 750, 'chest4': 1700, 'star': 6000},
)
RARE = {'vase': 8, 'bust': 8, 'geode': 7, 'clam': 7, 'chest': 3, 'chest2': 3, 'chest3': 3, 'chest4': 3, 'mask': 1, 'crown': 1, 'heart': 1, 'star': 1}
AIR = (75, 84, 93, 102, 111, 121, 130)
BAG = (6, 7, 8, 9, 10, 11, 12)
COST = {'air': (90, 280, 900, 2000, 6500, 20000), 'hull': (150, 450, 1100, 3000, 6500, 14000, 18000, 45000),
        'engine': (100, 300, 1100, 5000, 16000), 'bag': (80, 250, 850, 2000, 6000, 20000)}
HULL_SEA = (0, 0, 0, 1, 1, 2, 2, 3, 3)          # 선체의 그 단계를 사려면 열려 있어야 하는 바다
ENTER = (0, 3, 5, 7)                            # 그 바다에 들어가는 데 필요한 선체 단계
# 잠수정: 값, 살 수 있게 되는 바다, 짐칸에 더하는 칸, 산소에 더하는 초
SUBS = {'yellow': (0, 0, 0, 0), 'manta': (5000, 1, -1, -5), 'whale': (16000, 2, 3, 0), 'brass': (120000, 3, 1, 15)}
ALL_LEGENDS = ('brass',)                        # 전설의 보물 넷을 모두 건져야 살 수 있는 것


def _whole(value, hi, lo=0):
    return int(_number(value, lo, hi))


# ==========================================
# 이번 주 가족 순위 (월요일부터, 한 번 잠수로 번 값)
# ==========================================
def _ranking(conn, start):
    """[{id, name, pay, sea, depth, sub}] 그 주에 한 번에 가장 많이 번 잠수끼리. 값이 같으면 먼저 한 사람이 위"""
    # MAX()와 함께 고른 나머지 칸은 값이 가장 큰 그 줄의 값 (SQLite)
    rows = conn.execute(f"""
        SELECT u.id, u.name, MAX(d.pay) AS pay, d.sea, d.depth, d.sub
        FROM submarine_dives d JOIN ledger_users u ON u.id = d.user_id
        WHERE d.pay > 0 AND d.created_at >= ? AND d.created_at < ? AND {has_feature_sql('u', 'games')}
        GROUP BY u.id ORDER BY pay DESC, d.created_at, u.id
    """, (start.strftime('%Y-%m-%d %H:%M:%S'), (start + timedelta(days=7)).strftime('%Y-%m-%d %H:%M:%S'))).fetchall()
    return [dict(r) for r in rows]


def _week(conn, user_id):
    start = week_start()
    rows = [{'name': r['name'], 'pay': r['pay'], 'sea': SEAS[r['sea']], 'depth': r['depth'], 'sub': r['sub'], 'me': r['id'] == user_id} for r in _ranking(conn, start)]
    last = _ranking(conn, start - timedelta(days=7))[:1]
    return {'rows': rows, 'last': {'name': last[0]['name'], 'pay': last[0]['pay']} if last else None}


# ==========================================
# 화면이 읽는 것
# ==========================================
def _row(conn, user_id):
    """그 사람의 줄 (없으면 만들어서)"""
    conn.execute("INSERT OR IGNORE INTO submarine_saves(user_id, updated_at) VALUES(?, ?)", (user_id, _now()))
    return conn.execute("SELECT * FROM submarine_saves WHERE user_id = ?", (user_id,)).fetchone()


def _levels(row):
    raw = _json(row['levels']) if row else {}
    return {k: _whole(raw.get(k), len(cost)) for k, cost in COST.items()}


def _subs(row):
    raw = _json(row['subs']) if row else {}
    return ['yellow', *(k for k in SUBS if k != 'yellow' and k in raw)]


def _legends(conn, user_id):
    """[바다마다 전설의 보물을 가져온 적이 있는지]"""
    won = {r['sea'] for r in conn.execute("SELECT DISTINCT sea FROM submarine_dives WHERE user_id = ? AND legend = 1", (user_id,))}
    return [i in won for i in range(len(SEAS))]


def _open(legends):
    """열린 바다의 수 (1~4): 앞 바다의 보물을 차례로 건진 만큼"""
    n = 0
    while n < len(SEAS) - 1 and legends[n]:
        n += 1
    return n + 1


def _state(conn, user_id):
    row = conn.execute("SELECT * FROM submarine_saves WHERE user_id = ?", (user_id,)).fetchone()
    best = conn.execute("SELECT pay, sea, depth FROM submarine_dives WHERE user_id = ? ORDER BY pay DESC LIMIT 1", (user_id,)).fetchone()
    total = conn.execute("SELECT COUNT(*) AS dives, COALESCE(MAX(depth), 0) AS deepest FROM submarine_dives WHERE user_id = ?", (user_id,)).fetchone()
    legends, subs = _legends(conn, user_id), _subs(row)
    return {'me': user_id, 'coins': row['coins'] if row else 0, 'levels': _levels(row), 'subs': subs, 'sub': row['sub'] if row and row['sub'] in subs else 'yellow',
            'found': _json(row['found']) if row else {}, 'legends': legends, 'seas': _open(legends), 'dives': total['dives'], 'deepest': total['deepest'],
            'best': {'pay': best['pay'], 'sea': SEAS[best['sea']]} if best and best['pay'] else None, 'week': _week(conn, user_id)}


def state(user_id):
    """게임 화면이 여는 데 필요한 모두"""
    with _db() as conn:
        return _state(conn, user_id)


def brief(user_id):
    """게임 목록·대시보드 카드에 쓰는 한 줄 요약: 어디까지 열었는지, 이번 주 순위, 한 번에 가장 많이 번 값"""
    s = state(user_id)
    rank = next((i + 1 for i, r in enumerate(s['week']['rows']) if r['me']), None)
    return {'run': None, 'rank': rank, 'players': len(s['week']['rows']), 'best': s['best']['pay'] if s['best'] else None, 'dives': s['dives'],
            'where_to': SEAS[s['seas'] - 1], 'seas': s['seas'], 'legends': sum(s['legends']), 'coins': s['coins']}


# ==========================================
# 끝난 잠수·키우기·새 잠수정
# ==========================================
def settle(result, seas, levels, subs):
    """화면이 보낸 잠수에서 있을 수 있는 만큼만 받은 것. items는 [[이름, 크기 0~100]]"""
    sea = _whole(result.get('sea'), seas - 1)
    while ENTER[sea] > levels['hull']:                        # 선체가 못 버티는 바다
        sea -= 1
    sub = result.get('sub') if result.get('sub') in subs else 'yellow'
    items, count = [], {}
    for one in result.get('items') if isinstance(result.get('items'), list) else []:
        if not (isinstance(one, list) and len(one) == 2 and isinstance(one[0], str) and one[0] in PAY[sea]):
            continue
        k = one[0]
        if len(items) >= BAG[levels['bag']] + SUBS[sub][2] or count.get(k, 0) >= RARE.get(k, 99):
            continue
        count[k] = count.get(k, 0) + 1
        items.append([k, _whole(one[1], 100)])
    safe = result.get('safe') is True
    return {'sea': sea, 'sub': sub, 'items': items, 'safe': safe, 'pay': sum(PAY[sea][k] for k, _ in items), 'legend': safe and LEGENDS[sea] in count,
            'met': result.get('met') is True, 'depth': _whole(result.get('depth'), BASE[sea] + DEEP, BASE[sea]),
            'secs': _whole(result.get('secs'), AIR[levels['air']] + SUBS[sub][3] + 5)}


def finish(user_id, run_id, result):
    """끝난 잠수의 값을 받고 도감을 채움. 같은 잠수를 다시 보내면 아무것도 더하지 않음.
    돌려주는 값은 지금 상태에 더해 {'earned': 받은 값, 'fresh': 처음 건진 것의 이름들, 'page': 이번에 다 채운 도감 쪽의 상금, 'opened': 이번에 열린 바다, 'record': 내 새 기록, 'again': 이미 받은 잠수}"""
    if not isinstance(run_id, str) or not RUN_ID.fullmatch(run_id) or not isinstance(result, dict):
        raise GameError('기록할 수 없는 잠수예요.')
    with _db() as conn, conn:
        row = _row(conn, user_id)
        if conn.execute("SELECT 1 FROM submarine_dives WHERE user_id = ? AND run_id = ?", (user_id, run_id)).fetchone():
            return {**_state(conn, user_id), 'earned': 0, 'fresh': [], 'page': 0, 'opened': None, 'record': False, 'again': True}
        before = _open(_legends(conn, user_id))
        r = settle(result, before, _levels(row), _subs(row))
        best = conn.execute("SELECT MAX(pay) FROM submarine_dives WHERE user_id = ?", (user_id,)).fetchone()[0]
        conn.execute("INSERT INTO submarine_dives(user_id, run_id, pay, sea, depth, secs, safe, legend, sub, items, created_at) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                     (user_id, run_id, r['pay'], r['sea'], r['depth'], r['secs'], int(r['safe']), int(r['legend']), r['sub'], json.dumps(r['items']), _now()))
        # 도감: 이름마다 [건진 수, 가장 큰 크기 0~100]. 큰 생물은 [만난 수, 0]
        found, fresh = _json(row['found']), []
        full = set(PAY[r['sea']]) | {BIGS[r['sea']]}
        had = full <= set(found)
        for k, size in [*r['items'], *([[BIGS[r['sea']], 0]] if r['met'] else [])]:
            n, top = found.get(k) or (0, 0)
            if not n:
                fresh.append(k)
            found[k] = [n + 1, max(top, size)]
        page = PAGES[r['sea']] if not had and full <= set(found) else 0
        conn.execute("UPDATE submarine_saves SET coins = coins + ?, found = ?, updated_at = ? WHERE user_id = ?", (r['pay'] + page, json.dumps(found), _now(), user_id))
        now = _state(conn, user_id)
        return {**now, 'earned': r['pay'], 'fresh': fresh, 'page': page, 'opened': now['seas'] - 1 if now['seas'] > before else None,
                'record': r['pay'] > (best or 0), 'again': False}


def upgrade(user_id, key, level):
    """돈을 내고 한 단계 키움. level은 화면이 본 지금 단계 (두 번 눌리거나 다른 기기에서 이미 키웠으면 더 사지 않게)"""
    cost = COST.get(key) if isinstance(key, str) else None
    if not cost:
        raise GameError('키울 수 없는 것이에요.')
    with _db() as conn, conn:
        row = _row(conn, user_id)
        levels = _levels(row)
        now = levels[key]
        if now != level:
            return _state(conn, user_id)
        if now >= len(cost):
            raise GameError('이미 끝까지 키웠어요.')
        if key == 'hull' and HULL_SEA[now + 1] >= _open(_legends(conn, user_id)):
            raise GameError('다음 바다가 열려야 더 튼튼하게 할 수 있어요.')
        if row['coins'] < cost[now]:
            raise GameError('돈이 모자라요.')
        levels[key] = now + 1
        conn.execute("UPDATE submarine_saves SET coins = coins - ?, levels = ?, updated_at = ? WHERE user_id = ?", (cost[now], json.dumps(levels), _now(), user_id))
        return _state(conn, user_id)


def choose(user_id, key):
    """탈 잠수정을 고름. 아직 없는 것이면 돈을 내고 사서 고름"""
    if not isinstance(key, str) or key not in SUBS:
        raise GameError('탈 수 없는 잠수정이에요.')
    price, sea, *_ = SUBS[key]
    with _db() as conn, conn:
        row = _row(conn, user_id)
        mine = _subs(row)
        if key not in mine:
            legends = _legends(conn, user_id)
            if sea >= _open(legends) or key in ALL_LEGENDS and not all(legends):
                raise GameError('아직 살 수 없는 잠수정이에요.')
            if row['coins'] < price:
                raise GameError('돈이 모자라요.')
            conn.execute("UPDATE submarine_saves SET coins = coins - ?, subs = ? WHERE user_id = ?",
                         (price, json.dumps({**_json(row['subs']), key: _now()}), user_id))
        conn.execute("UPDATE submarine_saves SET sub = ?, updated_at = ? WHERE user_id = ?", (key, _now(), user_id))
        return _state(conn, user_id)
