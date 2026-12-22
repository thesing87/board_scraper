"""게임 '배낭 기사'(/games/bagknight/)의 기록: 하던 모험, 모은 보석과 고친 마을, 이번 주 가족 순위, 온 가족이 함께 고치는 성.
기기가 아니라 계정에 두어 휴대폰에서 하던 모험을 PC에서 이어서 해요. 표는 storage.py(bagknight_saves, bagknight_scores)

- 모험마다 번호(run)와 저장할 때마다 커지는 순번(seq)이 있는 것은 서고의 밤(games.py)과 같아요:
  한 모험의 점수와 보석은 한 번만 받고, 뒤늦게 온 옛 순번은 받지 않아요
- 점수는 서버가 다시 셈하고, 있을 수 없는 값(방 수보다 많은 대장, 아직 안 열린 깊이)은 있을 수 있는 만큼만 받아요
- 새 주인공과 더 깊은 곳은 끝난 모험의 기록에서 셈해요 (따로 저장하지 않음)"""
import json
from datetime import timedelta

from accounts import has_feature_sql
from games import RUN_ID, GameError, _json, _number, week_start
from storage import _db, _now

# 아래 값은 bagknight-rules.js와 같아야 함 (tests/test_games_bagknight.py가 견줌)
ROOMS, BOSSES, DEPTHS = 12, 3, 10
COST = (20, 50, 110, 200, 350)                  # 집을 한 단계 고치는 보석
HOUSES = ('smith', 'herb', 'pack')
HEROES = {'boy': 0, 'helm': 1, 'girl': 2}      # 한 번이라도 이겨야 하는 대장 수
CASTLE = (500, 2000, 6000)                     # 온 가족이 모은 보석이 이만큼이면 성이 한 단계씩
PLACES = ('잊힌 숲 유적', '수정 동굴', '불의 성')

MAX_RUN_JSON = 12000                           # 하던 모험 JSON 최대 글자 수
MAX_SECS, MAX_KILLS = 6 * 3600, 3000
GEMS_A_ROOM = 160                              # 방 하나에서 나올 수 있는 보석보다 넉넉하게 (깊이 1)


def _whole(value, hi, lo=0):
    return int(_number(value, lo, hi))


def score_of(depth, rooms, bosses, kills, secs, win):
    """점수 (bagknight-rules.js의 scoreOf와 같은 식)"""
    base = rooms * 100 + bosses * 400 + kills * 5 + (1000 + max(0, 900 - secs) if win else 0)
    return int(base * (1 + (depth - 1) * .5) + .5)


def place_of(rooms):
    """지나온 방 수 → 어디까지 갔는지"""
    if rooms >= ROOMS:
        return '붉은 용을 이김'
    return PLACES[rooms // 4] + (' 대장' if rooms % 4 == 3 else f' {rooms % 4 + 1}번째 방')


# ==========================================
# 이번 주 가족 순위와 온 가족의 성
# ==========================================
def _ranking(conn, start):
    """[{id, name, score, depth, rooms, win, who}] 그 주에 가장 잘한 모험끼리. 점수가 같으면 먼저 한 사람이 위"""
    # MAX()와 함께 고른 나머지 칸은 점수가 가장 높은 그 줄의 값 (SQLite)
    rows = conn.execute(f"""
        SELECT u.id, u.name, MAX(s.score) AS score, s.depth, s.rooms, s.win, s.who
        FROM bagknight_scores s JOIN ledger_users u ON u.id = s.user_id
        WHERE s.score > 0 AND s.created_at >= ? AND s.created_at < ? AND {has_feature_sql('u', 'games')}
        GROUP BY u.id ORDER BY score DESC, s.created_at, u.id
    """, (start.strftime('%Y-%m-%d %H:%M:%S'), (start + timedelta(days=7)).strftime('%Y-%m-%d %H:%M:%S'))).fetchall()
    return [dict(r) for r in rows]


def _week(conn, user_id):
    start = week_start()
    rows = [{'name': r['name'], 'score': r['score'], 'depth': r['depth'], 'place': place_of(r['rooms']), 'win': bool(r['win']), 'who': r['who'], 'me': r['id'] == user_id}
            for r in _ranking(conn, start)]
    last = _ranking(conn, start - timedelta(days=7))[:1]
    return {'rows': rows, 'last': {'name': last[0]['name'], 'score': last[0]['score']} if last else None}


def _castle(conn, user_id):
    """온 가족이 지금까지 가져온 보석 (마을을 고치느라 쓴 것도 셈)"""
    row = conn.execute(f"""
        SELECT COALESCE(SUM(s.gems), 0) AS total, COALESCE(SUM(CASE WHEN s.user_id = ? THEN s.gems END), 0) AS mine
        FROM bagknight_scores s JOIN ledger_users u ON u.id = s.user_id WHERE {has_feature_sql('u', 'games')}
    """, (user_id,)).fetchone()
    return {'sum': row['total'], 'mine': row['mine']}


# ==========================================
# 화면이 읽는 것
# ==========================================
def _row(conn, user_id):
    """그 사람의 줄 (없으면 만들어서)"""
    conn.execute("INSERT OR IGNORE INTO bagknight_saves(user_id, updated_at) VALUES(?, ?)", (user_id, _now()))
    return conn.execute("SELECT * FROM bagknight_saves WHERE user_id = ?", (user_id,)).fetchone()


def _home(row):
    raw = _json(row['home']) if row else {}
    return {k: _whole(raw.get(k), len(COST)) for k in HOUSES}


def _reach(conn, user_id):
    """(이긴 대장 수의 최고, 갈 수 있는 가장 깊은 곳)"""
    row = conn.execute("SELECT MAX(bosses) AS bosses, MAX(CASE WHEN win = 1 THEN depth END) AS won FROM bagknight_scores WHERE user_id = ?", (user_id,)).fetchone()
    return row['bosses'] or 0, min(DEPTHS, (row['won'] or 0) + 1)


def _state(conn, user_id):
    row = conn.execute("SELECT * FROM bagknight_saves WHERE user_id = ?", (user_id,)).fetchone()
    best = conn.execute("SELECT score, depth, rooms, win FROM bagknight_scores WHERE user_id = ? ORDER BY score DESC LIMIT 1", (user_id,)).fetchone()
    total = conn.execute("SELECT COUNT(*) AS plays, COALESCE(SUM(win), 0) AS wins FROM bagknight_scores WHERE user_id = ?", (user_id,)).fetchone()
    bosses, depth = _reach(conn, user_id)
    run = {'id': row['run_id'], 'seq': row['run_seq'], 'data': _json(row['run_json'])} if row and row['run_id'] else None
    return {'me': user_id, 'gems': row['gems'] if row else 0, 'home': _home(row), 'bosses': bosses, 'depth': depth, 'run': run,
            'best': {'score': best['score'], 'depth': best['depth'], 'place': place_of(best['rooms'])} if best else None,
            'plays': total['plays'], 'wins': total['wins'], 'castle': _castle(conn, user_id), 'week': _week(conn, user_id)}


def state(user_id):
    """게임 화면이 여는 데 필요한 모두"""
    with _db() as conn:
        return _state(conn, user_id)


def brief(user_id):
    """게임 목록·대시보드·홈 카드에 쓰는 한 줄 요약: 하던 모험(어디, 깊이), 이번 주 순위, 최고 점수"""
    s = state(user_id)
    run = None
    if s['run']:
        data = s['run']['data']
        n = _whole(data.get('n'), ROOMS - 1)
        run = {'place': place_of(n), 'room': n, 'depth': _whole(data.get('depth'), DEPTHS, 1)}
    rank = next((i + 1 for i, r in enumerate(s['week']['rows']) if r['me']), None)
    return {'run': run, 'rank': rank, 'players': len(s['week']['rows']), 'best': s['best']['score'] if s['best'] else None, 'wins': s['wins'], 'gems': s['gems']}


# ==========================================
# 저장·끝내기·마을 고치기
# ==========================================
def _done(conn, user_id, run_id):
    return conn.execute("SELECT 1 FROM bagknight_scores WHERE user_id = ? AND run_id = ?", (user_id, run_id)).fetchone() is not None


def save(user_id, run_id, seq, data):
    """하던 모험 두기. 이미 끝난 모험이거나 더 새로 저장한 것이 있으면 두지 않고 {'stale': True, 'state': 지금 상태}"""
    if not isinstance(run_id, str) or not RUN_ID.fullmatch(run_id) or type(seq) is not int or not 0 < seq < 10**6:
        raise GameError('저장할 수 없는 모험이에요.')
    if not isinstance(data, dict) or data.get('v') != 1 or not isinstance(data.get('items'), list) or not data['items'] or data.get('who') not in tuple(HEROES):
        raise GameError('저장할 수 없는 모험이에요.')
    raw = json.dumps(data, ensure_ascii=False, separators=(',', ':'))
    if len(raw) > MAX_RUN_JSON:
        raise GameError('저장할 내용이 너무 커요.')
    with _db() as conn, conn:
        row = _row(conn, user_id)
        if _done(conn, user_id, run_id) or (row['run_id'] == run_id and row['run_seq'] >= seq):
            return {'stale': True, 'state': _state(conn, user_id)}
        conn.execute("UPDATE bagknight_saves SET run_id = ?, run_seq = ?, run_json = ?, updated_at = ? WHERE user_id = ?", (run_id, seq, raw, _now(), user_id))
    return {'stale': False}


def settle(result, beaten, deepest):
    """화면이 보낸 결과에서 있을 수 있는 만큼만 받은 것. beaten: 전에 이긴 대장 수의 최고, deepest: 갈 수 있는 가장 깊은 곳"""
    depth, rooms = _whole(result.get('depth'), deepest, 1), _whole(result.get('rooms'), ROOMS)
    win = result.get('win') is True and rooms == ROOMS
    out = {'depth': depth, 'rooms': rooms, 'bosses': _whole(result.get('bosses'), BOSSES if win else min(rooms // 4, BOSSES - 1)),
           'kills': _whole(result.get('kills'), min(MAX_KILLS, (rooms + 1) * 80)), 'secs': _whole(result.get('secs'), MAX_SECS), 'win': win}
    who = result.get('who') if result.get('who') in tuple(HEROES) else 'boy'
    return {**out, 'score': score_of(**out), 'gems': _whole(result.get('gems'), int((rooms + 1) * GEMS_A_ROOM * (1 + (depth - 1) * .25))),
            'who': who if HEROES[who] <= beaten else 'boy'}


def finish(user_id, run_id, result):
    """끝난 모험의 점수와 보석을 받고 하던 모험을 비움. 같은 모험을 다시 보내면 아무것도 더하지 않음.
    돌려주는 값은 지금 상태에 더해 {'earned': 받은 보석, 'score', 'again': 이미 받은 모험, 'record': 내 새 기록}"""
    if not isinstance(run_id, str) or not RUN_ID.fullmatch(run_id) or not isinstance(result, dict):
        raise GameError('기록할 수 없는 모험이에요.')
    with _db() as conn, conn:
        row = _row(conn, user_id)
        again = _done(conn, user_id, run_id)
        r = settle(result, *_reach(conn, user_id))
        gems, score = r['gems'], r['score']
        best = conn.execute("SELECT MAX(score) FROM bagknight_scores WHERE user_id = ?", (user_id,)).fetchone()[0]
        if not again:
            conn.execute("INSERT INTO bagknight_scores(user_id, run_id, score, depth, rooms, bosses, kills, secs, win, gems, who, created_at) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                         (user_id, run_id, score, r['depth'], r['rooms'], r['bosses'], r['kills'], r['secs'], int(r['win']), gems, r['who'], _now()))
            conn.execute("UPDATE bagknight_saves SET gems = gems + ?, updated_at = ? WHERE user_id = ?", (gems, _now(), user_id))
        if row['run_id'] == run_id:
            conn.execute("UPDATE bagknight_saves SET run_id = NULL, run_seq = 0, run_json = NULL WHERE user_id = ?", (user_id,))
        return {**_state(conn, user_id), 'earned': 0 if again else gems, 'score': score, 'again': again, 'record': not again and score > (best or 0)}


def fix(user_id, key, level):
    """보석으로 집을 한 단계 고침. level은 화면이 본 지금 단계 (두 번 눌리거나 다른 기기에서 이미 고쳤으면 더 쓰지 않게)"""
    if key not in HOUSES:
        raise GameError('고칠 수 없는 집이에요.')
    with _db() as conn, conn:
        row = _row(conn, user_id)
        home = _home(row)
        now = home[key]
        if now != level:
            return _state(conn, user_id)
        if now >= len(COST):
            raise GameError('이미 다 고쳤어요.')
        if row['gems'] < COST[now]:
            raise GameError('보석이 모자라요.')
        home[key] = now + 1
        conn.execute("UPDATE bagknight_saves SET gems = gems - ?, home = ?, updated_at = ? WHERE user_id = ?", (COST[now], json.dumps(home), _now(), user_id))
        return _state(conn, user_id)
