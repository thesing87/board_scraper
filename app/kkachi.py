"""게임 '까치네 과일청'(/games/kkachi/)의 기록: 담던 병, 다 담은 병, 이번 주 가족 선반.
기기가 아니라 계정에 두어 휴대폰에서 담던 병을 PC에서 이어서 담아요. 표는 storage.py(kkachi_saves, kkachi_scores)

- 병마다 번호(run)와 저장할 때마다 커지는 순번(seq)이 있는 것은 서고의 밤(games.py)과 같아요:
  한 병의 점수는 한 번만 받고, 뒤늦게 온 옛 순번은 받지 않아요
- 점수는 만든 과일 수로 서버가 다시 셈해요. 있을 수 없는 수(작은 것 둘 없이 만든 큰 과일)는 있을 수 있는 만큼만 받아요
- 다 담은 병에는 병에 남은 과일의 자리(jar)도 함께 두어, 가족 선반에 그 병을 그대로 그려요"""
import json
from datetime import timedelta

from accounts import has_feature_sql
from games import RUN_ID, GameError, _json, _number, week_start
from storage import _db, _now

# 아래 값은 kkachi-sim.js와 같아야 함 (test_games_kkachi.py가 견줌)
FRUITS = ('앵두', '블루베리', '딸기', '귤', '자두', '사과', '배', '복숭아', '참외', '멜론', '수박')
TOP = len(FRUITS) - 1
PICKED = 5                    # 까치가 물어 오는 것은 작은 다섯 가지
PUNCH = 100                   # 수박 두 통이 만나 화채가 되면
CHAIN = 5                     # 연달아 합쳐질 때마다 커지는 덤
WIDE, DEEP = 400, 520         # 병 안쪽 크기

MAX_RUN_JSON = 12000          # 담던 병 JSON 최대 글자 수
MAX_SECS, MAX_DROPS, MAX_JAR = 24 * 3600, 20000, 90


def _whole(value, hi, lo=0):
    return int(_number(value, lo, hi))


# ==========================================
# 끝난 병 셈하기
# ==========================================
def tally(result):
    """화면이 보낸 결과를 있을 수 있는 값으로 맞추고 점수를 셈함: {score, big, merges, chain, drops, secs}"""
    drops = _whole(result.get('drops'), MAX_DROPS)
    sent = result.get('made')
    if not isinstance(sent, list) or len(sent) != TOP + 1:
        sent = [0] * (TOP + 1)
    made = [0]
    for size in range(1, TOP + 1):     # 과일 하나는 한 단계 작은 것 둘로 만들어짐
        made.append(_whole(sent[size], (made[size - 1] + (drops if size <= PICKED else 0)) // 2))
    punch = _whole(result.get('punch'), made[TOP] // 2)
    merges = sum(made) + punch
    chain = _whole(result.get('long'), merges, min(1, merges))
    bonus = _whole(result.get('bonus'), merges * max(0, chain - 1) * CHAIN / 2)     # n번 이어지면 덤은 0부터 (n-1)×5까지라, 하나에 평균 (n-1)×2.5
    score = sum(n * size * (size + 1) // 2 for size, n in enumerate(made)) + punch * PUNCH + bonus
    big = max([size for size, n in enumerate(made) if n], default=0)
    return {'score': score, 'big': max(big, _whole(result.get('big'), PICKED - 1 if drops else 0)),
            'merges': merges, 'chain': chain, 'drops': drops, 'secs': _whole(result.get('secs'), MAX_SECS)}


def _jar(raw):
    """선반에 그릴 병 속 과일 [[종류, x, y, 각도], …]. 모양이 맞는 것만"""
    out = []
    for f in raw if isinstance(raw, list) else []:
        if isinstance(f, list) and len(f) == 4 and type(f[0]) is int and 0 <= f[0] <= TOP and len(out) < MAX_JAR:
            out.append([f[0], _whole(f[1], WIDE), _whole(f[2], DEEP), round(_number(f[3], -7, 7), 1)])
    return out


# ==========================================
# 이번 주 가족 선반 (월요일부터, 저마다 가장 잘 담은 병)
# ==========================================
def _ranking(conn, start):
    """[{id, name, score, big, jar}] 점수가 같으면 먼저 담은 사람이 위"""
    # MAX()와 함께 고른 나머지 칸은 점수가 가장 높은 그 줄의 값 (SQLite)
    rows = conn.execute(f"""
        SELECT u.id, u.name, MAX(s.score) AS score, s.big, s.jar
        FROM kkachi_scores s JOIN ledger_users u ON u.id = s.user_id
        WHERE s.score > 0 AND s.created_at >= ? AND s.created_at < ? AND {has_feature_sql('u', 'games')}
        GROUP BY u.id ORDER BY score DESC, s.created_at, u.id
    """, (start.strftime('%Y-%m-%d %H:%M:%S'), (start + timedelta(days=7)).strftime('%Y-%m-%d %H:%M:%S'))).fetchall()
    return [dict(r) for r in rows]


def _week(conn, user_id):
    start = week_start()
    rows = [{'name': r['name'], 'score': r['score'], 'big': r['big'], 'jar': json.loads(r['jar']), 'me': r['id'] == user_id} for r in _ranking(conn, start)]
    last = _ranking(conn, start - timedelta(days=7))[:1]
    return {'rows': rows, 'last': {'name': last[0]['name'], 'score': last[0]['score']} if last else None}


# ==========================================
# 화면이 읽는 것
# ==========================================
def _state(conn, user_id):
    row = conn.execute("SELECT * FROM kkachi_saves WHERE user_id = ?", (user_id,)).fetchone()
    total = conn.execute("SELECT COUNT(*) AS plays, MAX(score) AS best FROM kkachi_scores WHERE user_id = ?", (user_id,)).fetchone()
    run = {'id': row['run_id'], 'seq': row['run_seq'], 'data': _json(row['run_json'])} if row and row['run_id'] else None
    return {'me': user_id, 'run': run, 'best': total['best'] or 0, 'plays': total['plays'], 'week': _week(conn, user_id)}


def state(user_id):
    """게임 화면이 여는 데 필요한 모두"""
    with _db() as conn:
        return _state(conn, user_id)


def brief(user_id):
    """게임 목록·대시보드·홈 카드에 쓰는 한 줄 요약: 담던 병(점수, 가장 큰 과일), 이번 주 순위, 최고 점수"""
    s = state(user_id)
    run = None
    if s['run']:
        data = s['run']['data']
        inside = [f[0] for f in data.get('f') or [] if isinstance(f, list) and f and type(f[0]) is int]
        big = _whole(max([_number(data.get('big'), 0, TOP), *inside]), TOP)
        run = {'score': _whole(data.get('score'), 10**7), 'big': big, 'fruit': FRUITS[big]}
    rank = next((i + 1 for i, r in enumerate(s['week']['rows']) if r['me']), None)
    return {'run': run, 'rank': rank, 'players': len(s['week']['rows']), 'best': s['best']}


# ==========================================
# 저장·끝내기
# ==========================================
def _done(conn, user_id, run_id):
    return conn.execute("SELECT 1 FROM kkachi_scores WHERE user_id = ? AND run_id = ?", (user_id, run_id)).fetchone() is not None


def save(user_id, run_id, seq, data):
    """담던 병 두기. 이미 끝난 병이거나 더 새로 저장한 것이 있으면 두지 않고 {'stale': True, 'state': 지금 상태}"""
    if not isinstance(run_id, str) or not RUN_ID.fullmatch(run_id) or type(seq) is not int or not 0 < seq < 10**6:
        raise GameError('저장할 수 없는 병이에요.')
    if not isinstance(data, dict) or data.get('v') != 1 or not isinstance(data.get('f'), list):
        raise GameError('저장할 수 없는 병이에요.')
    raw = json.dumps(data, ensure_ascii=False, separators=(',', ':'))
    if len(raw) > MAX_RUN_JSON:
        raise GameError('저장할 내용이 너무 커요.')
    with _db() as conn, conn:
        row = conn.execute("SELECT run_id, run_seq FROM kkachi_saves WHERE user_id = ?", (user_id,)).fetchone()
        if _done(conn, user_id, run_id) or (row and row['run_id'] == run_id and row['run_seq'] >= seq):
            return {'stale': True, 'state': _state(conn, user_id)}
        conn.execute("INSERT INTO kkachi_saves(user_id, run_id, run_seq, run_json, updated_at) VALUES(?, ?, ?, ?, ?) "
                     "ON CONFLICT(user_id) DO UPDATE SET run_id = excluded.run_id, run_seq = excluded.run_seq, run_json = excluded.run_json, updated_at = excluded.updated_at",
                     (user_id, run_id, seq, raw, _now()))
    return {'stale': False}


def finish(user_id, run_id, result):
    """끝난 병을 기록하고 담던 병을 비움. 같은 병을 다시 보내면 아무것도 더하지 않음.
    돌려주는 값은 지금 상태에 더해 {'score', 'again': 이미 받은 병, 'record': 내 새 기록}"""
    if not isinstance(run_id, str) or not RUN_ID.fullmatch(run_id) or not isinstance(result, dict):
        raise GameError('기록할 수 없는 병이에요.')
    t = tally(result)
    with _db() as conn, conn:
        again = _done(conn, user_id, run_id)
        best = conn.execute("SELECT MAX(score) FROM kkachi_scores WHERE user_id = ?", (user_id,)).fetchone()[0]
        if not again:
            conn.execute("INSERT INTO kkachi_scores(user_id, run_id, score, big, merges, chain, drops, secs, jar, created_at) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                         (user_id, run_id, t['score'], t['big'], t['merges'], t['chain'], t['drops'], t['secs'],
                          json.dumps(_jar(result.get('jar')), separators=(',', ':')), _now()))
        conn.execute("UPDATE kkachi_saves SET run_id = NULL, run_seq = 0, run_json = NULL, updated_at = ? WHERE user_id = ? AND run_id = ?", (_now(), user_id, run_id))
        return {**_state(conn, user_id), 'score': t['score'], 'again': again, 'record': not again and t['score'] > (best or 0)}
