"""게임 '꿀꺽 구멍'(/games/hole/)의 기록: 판마다 최고 점수와 별, 이번 주 가족 순위.
기기가 아니라 계정에 두어 휴대폰의 기록이 PC에도 보여요. 표는 storage.py(hole_scores)

- 끝난 판마다 번호(run)가 있어서 한 판은 한 번만 받아요 (연결이 끊겨 다시 보내도). 한 판이 2분이라 하던 판은 저장하지 않아요
- 점수는 그 판에 놓인 물건을 모두 더한 것(TOTAL)을 넘을 수 없고, 다 삼켰을 때만 2분보다 일찍 끝날 수 있어요
- 순위는 점수가 높은 차례, 같으면 일찍 끝낸 차례. 합계는 네 판의 이번 주 최고 점수를 더한 것"""
from datetime import timedelta

from accounts import has_feature_sql
from games import RUN_ID, GameError, _number, week_start
from storage import _db, _now

# 아래 값은 hole-stages.js·hole.js와 같아야 함 (TIME과 이름은 tests/test_games_hole.py, 총점과 물건 수는 실제로 띄우는 tests/e2e_hole.py가 견줌)
STAGES = ('거실', '부엌', '마당', '동네')
TOTAL = (15010, 14740, 17155, 18845)       # 그 판의 물건을 모두 삼키면 받는 점수
THINGS = (213, 228, 217, 196)              # 그 판에 놓인 물건 (고양이와 강아지는 빼고)
TIME = 120                                 # 한 판 (초)
FASTEST = 20                               # 다 삼키는 데 적어도 이만큼은 걸림
STARS = 3


def _whole(value, hi, lo=0):
    return int(_number(value, lo, hi))


def percent(stage, score):
    """그 판을 얼마나 비웠는지. 버림이라 100은 다 삼켰을 때만 (화면도 같음)"""
    return score * 100 // TOTAL[stage]


def settle(result):
    """화면이 보낸 판을 있을 수 있는 값으로 맞춘 것: {stage, score, stars, eaten, secs}"""
    stage = result.get('stage')
    if type(stage) is not int or not 0 <= stage < len(STAGES):
        raise GameError('기록할 수 없는 판이에요.')
    score = _whole(result.get('score'), TOTAL[stage]) // 5 * 5        # 물건의 점수는 모두 5의 배수
    return {'stage': stage, 'score': score, 'stars': _whole(result.get('stars'), STARS), 'eaten': _whole(result.get('eaten'), THINGS[stage]),
            'secs': _whole(result.get('secs'), TIME, FASTEST) if score == TOTAL[stage] else TIME}


# ==========================================
# 이번 주 가족 순위 (월요일부터)
# ==========================================
def _ranking(conn, start):
    """([판마다 [{id, name, score, secs}] 위에서부터], 합계 [{id, name, score}] 위에서부터)"""
    rows = conn.execute(f"""
        SELECT u.id, u.name, s.stage, s.score, s.secs
        FROM (SELECT *, ROW_NUMBER() OVER (PARTITION BY user_id, stage ORDER BY score DESC, secs, id) AS nth
              FROM hole_scores WHERE score > 0 AND created_at >= ? AND created_at < ?) s
        JOIN ledger_users u ON u.id = s.user_id
        WHERE s.nth = 1 AND {has_feature_sql('u', 'games')}
        ORDER BY s.score DESC, s.secs, s.id
    """, (start.strftime('%Y-%m-%d %H:%M:%S'), (start + timedelta(days=7)).strftime('%Y-%m-%d %H:%M:%S'))).fetchall()
    stages, total = [[] for _ in STAGES], {}
    for r in rows:
        stages[r['stage']].append(dict(r))
        t = total.setdefault(r['id'], {'id': r['id'], 'name': r['name'], 'score': 0, 'secs': 0})
        t['score'] += r['score']
        t['secs'] += r['secs']
    return stages, sorted(total.values(), key=lambda t: (-t['score'], t['secs'], t['id']))


def _week(conn, user_id):
    start = week_start()
    stages, total = _ranking(conn, start)
    last = _ranking(conn, start - timedelta(days=7))[1][:1]
    return {'stages': [[{'name': r['name'], 'score': r['score'], 'pct': percent(i, r['score']), 'secs': r['secs'], 'me': r['id'] == user_id} for r in one] for i, one in enumerate(stages)],
            'total': [{'name': t['name'], 'score': t['score'], 'me': t['id'] == user_id} for t in total],
            'last': {'name': last[0]['name'], 'score': last[0]['score']} if last else None}


# ==========================================
# 화면이 읽는 것
# ==========================================
def _state(conn, user_id):
    rows = {r['stage']: r for r in conn.execute("SELECT stage, COUNT(*) AS plays, MAX(score) AS score, MAX(stars) AS stars FROM hole_scores WHERE user_id = ? GROUP BY stage", (user_id,))}
    each = [rows.get(i) for i in range(len(STAGES))]
    return {'me': user_id, 'best': [percent(i, r['score']) if r else 0 for i, r in enumerate(each)], 'stars': [r['stars'] if r else 0 for r in each],
            'plays': [r['plays'] if r else 0 for r in each], 'week': _week(conn, user_id)}


def state(user_id):
    """게임 화면이 여는 데 필요한 모두"""
    with _db() as conn:
        return _state(conn, user_id)


def brief(user_id):
    """게임 목록·대시보드 카드에 쓰는 한 줄 요약: 마지막에 한 판과 그 판의 최고 %, 이번 주 순위, 모은 별"""
    with _db() as conn:
        s = _state(conn, user_id)
        last = conn.execute("SELECT stage FROM hole_scores WHERE user_id = ? ORDER BY id DESC LIMIT 1", (user_id,)).fetchone()
    at = last['stage'] if last else 0
    rank = next((i + 1 for i, r in enumerate(s['week']['total']) if r['me']), None)
    return {'run': None, 'rank': rank, 'players': len(s['week']['total']), 'best': sum(s['stars']), 'most': STARS * len(STAGES),
            'plays': sum(s['plays']), 'where_to': STAGES[at], 'pct': s['best'][at]}


# ==========================================
# 끝난 판
# ==========================================
def finish(user_id, run_id, result):
    """끝난 판을 기록함. 같은 판을 다시 보내면 아무것도 더하지 않음.
    돌려주는 값은 지금 상태에 더해 {'again': 이미 받은 판, 'record': 그 판의 내 새 기록}"""
    if not isinstance(run_id, str) or not RUN_ID.fullmatch(run_id) or not isinstance(result, dict):
        raise GameError('기록할 수 없는 판이에요.')
    r = settle(result)
    with _db() as conn, conn:
        again = conn.execute("SELECT 1 FROM hole_scores WHERE user_id = ? AND run_id = ?", (user_id, run_id)).fetchone() is not None
        best = conn.execute("SELECT MAX(score) FROM hole_scores WHERE user_id = ? AND stage = ?", (user_id, r['stage'])).fetchone()[0]
        if not again:
            conn.execute("INSERT INTO hole_scores(user_id, run_id, stage, score, stars, eaten, secs, created_at) VALUES(?, ?, ?, ?, ?, ?, ?, ?)",
                         (user_id, run_id, r['stage'], r['score'], r['stars'], r['eaten'], r['secs'], _now()))
        return {**_state(conn, user_id), 'again': again, 'record': not again and r['score'] > (best or 0)}
