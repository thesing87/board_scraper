"""게임 '구름섬 날씨지기'(/games/skyisle/)의 기록: 판마다 딴 별, 무지개 조각, 섬 가꾸기, 하던 판, 이번 주 가족 순위.
기기가 아니라 계정에 두어 휴대폰에서 하던 판을 PC에서 이어서 해요. 표는 storage.py(skyisle_saves, skyisle_scores)

- 판마다 번호(run)가 있어서 한 판의 조각은 한 번만 받아요 (연결이 끊겨 다시 보내도)
- 별·조각·점수는 화면이 보낸 결과로 서버가 다시 셈하고, 있을 수 없는 판(아직 안 열린 판, 너무 많은 샘)은 받지 않아요
- 다음 판은 앞 판을 이겨야 열려요 (따로 저장하지 않고 끝난 판의 기록에서 셈함)"""
import json
from datetime import timedelta

from accounts import has_feature_sql
from games import RUN_ID, GameError, _json, _number, week_start
from storage import _db, _now

# 아래 값은 skyisle-rules.js와 같아야 함 (tests/test_games_skyisle.py가 견줌)
STAGES = (('첫 바람 언덕', 6), ('꽃구름 길', 7), ('우박 고개', 8), ('풍차 마을', 9), ('갈림길 소동', 10), ('폭풍고래의 밤', 12),
          ('빗소리 숲길', 10), ('우산잎 그늘', 11), ('버섯 등불', 12), ('폭포 가는 길', 12), ('젖은 돌계단', 13), ('장마거북의 연못', 15),
          ('번개 오솔길', 11), ('보랏빛 벼랑', 12), ('벼락 바위 언덕', 12), ('지름길 소동', 13), ('천둥 골짜기', 13), ('천둥멧돼지의 산마루', 15),
          ('첫눈 들판', 12), ('얼음 연못', 13), ('두 갈래 눈길', 14), ('고리 얼음길', 14), ('오로라 골짜기', 15), ('눈보라매머드의 언덕', 16))      # 이름, 무리의 수
ISLE = ('spring', 'jar', 'nest', 'kite', 'bell')
COST = (50, 110, 200, 320)
SPRING = 20                                    # 처음 샘의 힘. 무지개 샘을 가꿀 때마다 +3
STAR_PAY = 20
FAST = 4                                       # 무리 하나를 막는 데 걸리는 가장 짧은 시간(초)
SAVE_BYTES = 6000


def _whole(value, hi, lo=0):
    return int(_number(value, lo, hi))


def stars_of(left):
    return 3 if left >= .9 else 2 if left >= .5 else 1


def pay_of(stage, waves, win):
    return 25 + stage * 4 if win else waves * 3


def score_of(stage, waves, left, win):
    """점수 (skyisle-rules.js의 scoreOf와 같은 식)"""
    return int((waves * 10 + (100 + left * 100 if win else 0)) * (1 + stage * .15) + .5)


# ==========================================
# 이번 주 가족 순위 (월요일부터): 판마다 가장 높은 점수를 더함
# ==========================================
def _ranking(conn, start):
    """[{id, name, score, stage, stars}] 점수가 같으면 먼저 한 사람이 위. stage는 그 주에 이긴 가장 먼 판"""
    rows = conn.execute(f"""
        SELECT id, name, SUM(score) AS score, MAX(far) AS far, SUM(stars) AS stars, MAX(at) AS at FROM (
            SELECT u.id, u.name, s.stage, MAX(s.score) AS score, MAX(s.stars) AS stars, MAX(CASE WHEN s.win = 1 THEN s.stage ELSE -1 END) AS far, MAX(s.created_at) AS at
            FROM skyisle_scores s JOIN ledger_users u ON u.id = s.user_id
            WHERE s.score > 0 AND s.created_at >= ? AND s.created_at < ? AND {has_feature_sql('u', 'games')}
            GROUP BY u.id, s.stage)
        GROUP BY id ORDER BY score DESC, at, id
    """, (start.strftime('%Y-%m-%d %H:%M:%S'), (start + timedelta(days=7)).strftime('%Y-%m-%d %H:%M:%S'))).fetchall()
    return [dict(r) for r in rows]


def _week(conn, user_id):
    start = week_start()
    rows = [{'name': r['name'], 'score': r['score'], 'stars': r['stars'], 'place': STAGES[r['far']][0] if r['far'] >= 0 else STAGES[0][0], 'me': r['id'] == user_id} for r in _ranking(conn, start)]
    last = _ranking(conn, start - timedelta(days=7))[:1]
    return {'rows': rows, 'last': {'name': last[0]['name'], 'score': last[0]['score']} if last else None}


# ==========================================
# 화면이 읽는 것
# ==========================================
def _row(conn, user_id):
    """그 사람의 줄 (없으면 만들어서)"""
    conn.execute("INSERT OR IGNORE INTO skyisle_saves(user_id, updated_at) VALUES(?, ?)", (user_id, _now()))
    return conn.execute("SELECT * FROM skyisle_saves WHERE user_id = ?", (user_id,)).fetchone()


def _isle(row):
    raw = _json(row['isle']) if row else {}
    return {k: _whole(raw.get(k), len(COST)) for k in ISLE}


def _stars(conn, user_id):
    """[판마다 딴 별의 최고]"""
    rows = dict(conn.execute("SELECT stage, MAX(stars) FROM skyisle_scores WHERE user_id = ? GROUP BY stage", (user_id,)).fetchall())
    return [rows.get(i, 0) for i in range(len(STAGES))]


def _open(stars):
    """열린 판의 수 (1~모두): 앞에서부터 차례로 이긴 만큼 다음 판까지"""
    n = 0
    while n < len(STAGES) - 1 and stars[n]:
        n += 1
    return n + 1


def _state(conn, user_id):
    row = conn.execute("SELECT * FROM skyisle_saves WHERE user_id = ?", (user_id,)).fetchone()
    stars = _stars(conn, user_id)
    total = conn.execute("SELECT COUNT(*) AS plays, COALESCE(SUM(win), 0) AS wins FROM skyisle_scores WHERE user_id = ?", (user_id,)).fetchone()
    best = dict(conn.execute("SELECT stage, MAX(score) FROM skyisle_scores WHERE user_id = ? GROUP BY stage", (user_id,)).fetchall())
    run = {'id': row['run_id'], 'seq': row['run_seq'], 'data': _json(row['run_json'])} if row and row['run_id'] else None
    return {'me': user_id, 'shards': row['shards'] if row else 0, 'isle': _isle(row), 'stars': stars, 'open': _open(stars), 'run': run,
            'best': [best.get(i, 0) for i in range(len(STAGES))], 'plays': total['plays'], 'wins': total['wins'], 'week': _week(conn, user_id)}


def state(user_id):
    """게임 화면이 여는 데 필요한 모두"""
    with _db() as conn:
        return _state(conn, user_id)


def brief(user_id):
    """게임 목록·대시보드·홈 카드에 쓰는 한 줄 요약: 하던 판, 이번 주 순위, 모은 별"""
    s = state(user_id)
    run = None
    if s['run']:
        data = s['run']['data']
        name, waves = STAGES[_whole(data.get('stage'), len(STAGES) - 1)]
        run = {'place': name, 'wave': _whole(data.get('w'), waves - 1) + 1, 'waves': waves}
    rank = next((i + 1 for i, r in enumerate(s['week']['rows']) if r['me']), None)
    return {'run': run, 'rank': rank, 'players': len(s['week']['rows']), 'best': sum(s['stars']) or None, 'most': len(STAGES) * 3, 'plays': s['plays'],
            'where_to': STAGES[s['open'] - 1][0], 'shards': s['shards']}


# ==========================================
# 저장·끝내기·섬 가꾸기
# ==========================================
def _done(conn, user_id, run_id):
    return conn.execute("SELECT 1 FROM skyisle_scores WHERE user_id = ? AND run_id = ?", (user_id, run_id)).fetchone() is not None


def save(user_id, run_id, seq, data):
    """하던 판 두기. 이미 끝난 판이거나 더 새로 저장한 것이 있으면 두지 않고 {'stale': True, 'state': 지금 상태}"""
    if not isinstance(run_id, str) or not RUN_ID.fullmatch(run_id) or type(seq) is not int or not 0 < seq < 10 ** 9 or not isinstance(data, dict):
        raise GameError('저장할 수 없는 판이에요.')
    text = json.dumps(data, ensure_ascii=False, separators=(',', ':'))
    if data.get('v') != 1 or type(data.get('stage')) is not int or not isinstance(data.get('team'), list) or len(text.encode('utf-8')) > SAVE_BYTES:
        raise GameError('저장할 수 없는 판이에요.')
    with _db() as conn, conn:
        row = _row(conn, user_id)
        if not 0 <= data['stage'] < _open(_stars(conn, user_id)):
            raise GameError('아직 열리지 않은 판이에요.')
        if _done(conn, user_id, run_id) or (row['run_id'] == run_id and row['run_seq'] >= seq):
            return {'stale': True, 'state': _state(conn, user_id)}
        conn.execute("UPDATE skyisle_saves SET run_id = ?, run_seq = ?, run_json = ?, updated_at = ? WHERE user_id = ?", (run_id, seq, text, _now(), user_id))
        return {'stale': False}


def finish(user_id, run_id, result):
    """끝난 판의 별과 무지개 조각을 받음. 같은 판을 다시 보내면 아무것도 더하지 않음.
    돌려주는 값은 지금 상태에 더해 {'earned': 받은 조각, 'got': 이번 판의 별, 'fresh': 처음 딴 별의 수, 'score', 'record': 그 판의 내 새 기록, 'opened': 이번에 열린 판, 'again': 이미 받은 판}"""
    if not isinstance(run_id, str) or not RUN_ID.fullmatch(run_id) or not isinstance(result, dict):
        raise GameError('기록할 수 없는 판이에요.')
    with _db() as conn, conn:
        row = _row(conn, user_id)
        stars = _stars(conn, user_id)
        opened = _open(stars)
        stage = result.get('stage')
        if type(stage) is not int or not 0 <= stage < opened:
            raise GameError('기록할 수 없는 판이에요.')
        total = STAGES[stage][1]
        waves, secs = _whole(result.get('waves'), total), _whole(result.get('secs'), 24 * 3600)
        most = SPRING + _isle(row)['spring'] * 3
        hp = _whole(result.get('hp'), most)
        win = result.get('win') is True and waves == total and hp > 0
        if waves * FAST > secs:
            raise GameError('기록할 수 없는 판이에요.')
        left = hp / most if win else 0
        got, score = stars_of(left) if win else 0, score_of(stage, waves, left, win)
        again = _done(conn, user_id, run_id)
        fresh = 0 if again else max(0, got - stars[stage])
        earned = 0 if again else pay_of(stage, waves, win) + fresh * STAR_PAY
        best = conn.execute("SELECT MAX(score) FROM skyisle_scores WHERE user_id = ? AND stage = ?", (user_id, stage)).fetchone()[0]
        if not again:
            conn.execute("INSERT INTO skyisle_scores(user_id, run_id, stage, score, stars, waves, win, kills, secs, shards, created_at) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                         (user_id, run_id, stage, score, got, waves, int(win), _whole(result.get('kills'), 100000), secs, earned, _now()))
            conn.execute("UPDATE skyisle_saves SET shards = shards + ?, updated_at = ? WHERE user_id = ?", (earned, _now(), user_id))
        if row['run_id'] == run_id:
            conn.execute("UPDATE skyisle_saves SET run_id = NULL, run_seq = 0, run_json = NULL WHERE user_id = ?", (user_id,))
        now = _state(conn, user_id)
        return {**now, 'earned': earned, 'got': got, 'fresh': fresh, 'score': score, 'record': not again and best is not None and score > best,
                'opened': now['open'] - 1 if now['open'] > opened else None, 'again': again}


def grow(user_id, key, level):
    """무지개 조각으로 섬을 한 단계 가꿈. level은 화면이 본 지금 단계 (두 번 눌리거나 다른 기기에서 이미 가꿨으면 더 쓰지 않게)"""
    if not isinstance(key, str) or key not in ISLE:
        raise GameError('가꿀 수 없는 곳이에요.')
    with _db() as conn, conn:
        row = _row(conn, user_id)
        isle = _isle(row)
        now = isle[key]
        if now != level:
            return _state(conn, user_id)
        if now >= len(COST):
            raise GameError('이미 다 가꿨어요.')
        if row['shards'] < COST[now]:
            raise GameError('무지개 조각이 모자라요.')
        isle[key] = now + 1
        conn.execute("UPDATE skyisle_saves SET shards = shards - ?, isle = ?, updated_at = ? WHERE user_id = ?", (COST[now], json.dumps(isle), _now(), user_id))
        return _state(conn, user_id)
