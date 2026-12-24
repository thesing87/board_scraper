"""게임 '거실 그랑프리'(/games/minicar/)의 기록: 동전, 모은 차, 길마다 메달과 최고 기록, 가족의 유령 차, 이번 주 가족 순위.
기기가 아니라 계정에 두어 휴대폰에서 모은 차를 PC에서 이어서 타요. 표는 storage.py(minicar_saves, minicar_runs, minicar_tapes)

- 판마다 번호(run)가 있어서 한 판의 동전은 한 번만 받아요 (연결이 끊겨 다시 보내도). 끝까지 달린 판만 보내요
- 동전과 메달은 시간으로 서버가 셈하고, 있을 수 없는 판(아직 안 열린 길, 너무 빠른 시간)은 받지 않아요
- 다음 길은 앞 길에서 메달을 하나라도 따거나 TRY번 끝까지 달리면 열려요 (따로 저장하지 않고 달린 기록에서 셈함)
- 길마다 가장 빠른 판은 달린 자취(tape)도 두어, 가족이 그 길을 달릴 때 유령 차로 함께 달려요
- 같은 시간에 방에 모여 함께 달리는 것은 minicar_live.py (끝난 판은 여기로 똑같이 옴)"""
import json
from datetime import timedelta

from accounts import has_feature_sql
from games import RUN_ID, GameError, _json, _number, week_start
from storage import _db, _now

# 아래 값은 minicar-rules.js와 같아야 함 (tests/test_games_minicar.py가 견줌)
TRACKS = ('거실', '부엌', '아이 방', '욕실')
GOAL = ((50, 54, 63), (47, 51.5, 60), (50, 54.5, 64), (46, 50, 59))       # 금·은·동 메달의 시간(초)
CARS = {'red': 0, 'blue': 300, 'yellow': 500, 'green': 800, 'police': 1200, 'ice': 1700, 'fire': 2300, 'gold': 0}
TRY = 5                                        # 메달이 없어도 이만큼 끝까지 달리면 다음 길이 열림
GIFT = 'gold'                                  # 네 길에서 금메달을 모두 따면 받는 차
PAY = (100, 70, 45, 25)                        # 한 판에 받는 동전 (금, 은, 동, 메달 없음)
FIRST = (400, 200, 100)                        # 그 길에서 처음 딴 메달마다
RECORD = 30                                    # 내 기록을 앞당기면
POINTS = (10, 7, 5, 4, 3, 2, 1)                # 이번 주 순위 점수 (길마다 가장 빠른 사람부터)
FAST, SLOW = 20000, 600000                     # 세 바퀴에 있을 수 있는 시간(1/1000초)
TAPE = 4 * 1250                                # 자취의 가장 긴 길이 (0.1초마다 네 수, 125초)


def medal_of(track, ms):
    """0 금 · 1 은 · 2 동 · 3 없음"""
    return next((i for i, goal in enumerate(GOAL[track]) if ms <= goal * 1000), 3)


# ==========================================
# 이번 주 가족 순위 (월요일부터): 길마다 빠른 차례대로 점수를 받아 더함
# ==========================================
def _ranking(conn, start):
    """([길마다 [{id, name, ms, car}]], [{id, name, points}]) 그 주의 기록으로. 시간이 같으면 먼저 달린 사람이 위"""
    # MIN()과 함께 고른 나머지 칸은 값이 가장 작은 그 줄의 값 (SQLite)
    rows = conn.execute(f"""
        SELECT u.id, u.name, r.track, MIN(r.ms) AS ms, r.car, r.id AS run
        FROM minicar_runs r JOIN ledger_users u ON u.id = r.user_id
        WHERE r.created_at >= ? AND r.created_at < ? AND {has_feature_sql('u', 'games')}
        GROUP BY u.id, r.track ORDER BY r.track, ms, run
    """, (start.strftime('%Y-%m-%d %H:%M:%S'), (start + timedelta(days=7)).strftime('%Y-%m-%d %H:%M:%S'))).fetchall()
    tracks = [[dict(r) for r in rows if r['track'] == i] for i in range(len(TRACKS))]
    total = {}
    for one in tracks:
        for place, r in enumerate(one):
            t = total.setdefault(r['id'], {'id': r['id'], 'name': r['name'], 'points': 0, 'ms': 0})
            t['points'] += POINTS[min(place, len(POINTS) - 1)]
            t['ms'] += r['ms']
    return tracks, sorted(total.values(), key=lambda t: (-t['points'], t['ms'], t['id']))


def _week(conn, user_id):
    start = week_start()
    tracks, total = _ranking(conn, start)
    last = _ranking(conn, start - timedelta(days=7))[1][:1]
    return {'tracks': [[{'name': r['name'], 'ms': r['ms'], 'car': r['car'], 'me': r['id'] == user_id} for r in one] for one in tracks],
            'total': [{'name': t['name'], 'points': t['points'], 'me': t['id'] == user_id} for t in total],
            'last': {'name': last[0]['name'], 'points': last[0]['points']} if last else None}


# ==========================================
# 화면이 읽는 것
# ==========================================
def _row(conn, user_id):
    """그 사람의 줄 (없으면 만들어서)"""
    conn.execute("INSERT OR IGNORE INTO minicar_saves(user_id, updated_at) VALUES(?, ?)", (user_id, _now()))
    return conn.execute("SELECT * FROM minicar_saves WHERE user_id = ?", (user_id,)).fetchone()


def _best(conn, user_id):
    """[길마다 {ms, lap, car} 또는 None] 가장 빠른 판. lap은 그 길에서 가장 빠른 한 바퀴"""
    rows = {r['track']: r for r in conn.execute("SELECT track, MIN(ms) AS ms, car FROM minicar_runs WHERE user_id = ? GROUP BY track", (user_id,))}
    laps = {r['track']: r['lap'] for r in conn.execute("SELECT track, MIN(lap) AS lap FROM minicar_runs WHERE user_id = ? GROUP BY track", (user_id,))}
    return [{'ms': rows[i]['ms'], 'lap': laps[i], 'car': rows[i]['car']} if i in rows else None for i in range(len(TRACKS))]


def _medals(best):
    return [medal_of(i, b['ms']) if b else 3 for i, b in enumerate(best)]


def _runs(conn, user_id):
    """[길마다 끝까지 달린 판의 수]"""
    rows = dict(conn.execute("SELECT track, COUNT(*) FROM minicar_runs WHERE user_id = ? GROUP BY track", (user_id,)).fetchall())
    return [rows.get(i, 0) for i in range(len(TRACKS))]


def _open(medals, runs):
    """열린 길의 수 (1~4): 앞 길에서 차례로 메달을 땄거나 충분히 달린 만큼"""
    n = 0
    while n < len(TRACKS) - 1 and (medals[n] < 3 or runs[n] >= TRY):
        n += 1
    return n + 1


def _cars(row, medals):
    raw = _json(row['cars']) if row else {}
    return [k for k in CARS if k == 'red' or k in raw or (k == GIFT and not any(medals))]


def _state(conn, user_id):
    row = conn.execute("SELECT * FROM minicar_saves WHERE user_id = ?", (user_id,)).fetchone()
    best = _best(conn, user_id)
    medals = _medals(best)
    cars, runs = _cars(row, medals), _runs(conn, user_id)
    return {'me': user_id, 'coins': row['coins'] if row else 0, 'cars': cars, 'car': row['car'] if row and row['car'] in cars else 'red',
            'best': best, 'medals': medals, 'open': _open(medals, runs), 'runs': runs,
            'races': sum(runs), 'week': _week(conn, user_id)}


def state(user_id):
    """게임 화면이 여는 데 필요한 모두 (가족의 자취는 길마다 ghosts로 따로)"""
    with _db() as conn:
        return _state(conn, user_id)


def garage(user_id):
    """(타는 차, 열린 길의 수) 함께 달리는 방에 들어올 때 씀"""
    s = state(user_id)
    return s['car'], s['open']


def brief(user_id):
    """게임 목록·대시보드 카드에 쓰는 한 줄 요약: 어디까지 열었는지, 모은 차와 메달, 이번 주 순위"""
    s = state(user_id)
    rank = next((i + 1 for i, r in enumerate(s['week']['total']) if r['me']), None)
    return {'run': None, 'rank': rank, 'players': len(s['week']['total']), 'best': sum(m < 3 for m in s['medals']) or None, 'golds': s['medals'].count(0),
            'races': s['races'], 'open': s['open'], 'where_to': TRACKS[s['open'] - 1], 'cars': len(s['cars']), 'coins': s['coins']}


def ghosts(user_id, track):
    """그 길에서 게임을 볼 수 있는 가족이 세운 가장 빠른 판의 자취, 빠른 차례대로 (나도 들어 있음)"""
    track = int(track) if str(track) in ('0', '1', '2', '3') else 0
    with _db() as conn:
        rows = conn.execute(f"""
            SELECT u.id, u.name, t.ms, t.car, t.tape FROM minicar_tapes t JOIN ledger_users u ON u.id = t.user_id
            WHERE t.track = ? AND {has_feature_sql('u', 'games')} ORDER BY t.ms, t.created_at
        """, (track,)).fetchall()
    return {'track': track, 'ghosts': [{'name': r['name'], 'ms': r['ms'], 'car': r['car'], 'tape': json.loads(r['tape']), 'me': r['id'] == user_id} for r in rows]}


# ==========================================
# 끝난 판·차 사기
# ==========================================
def _tape(raw):
    """화면이 보낸 자취가 쓸 수 있는 모양이면 그대로, 아니면 None"""
    if isinstance(raw, list) and 40 <= len(raw) <= TAPE and len(raw) % 4 == 0 and all(type(v) is int and abs(v) <= 9999 for v in raw):
        return raw
    return None


def finish(user_id, run_id, result, together=None):
    """끝까지 달린 판의 동전을 받고, 내 가장 빠른 판이면 자취를 남김. 같은 판을 다시 보내면 아무것도 더하지 않음.
    together: 함께 달린 판이면 그 길. 다른 사람이 고른 길은 내게 아직 안 열렸어도 받음.
    돌려주는 값은 지금 상태에 더해 {'earned': 받은 동전, 'medal': 이번 판의 메달, 'fresh': [처음 딴 메달], 'record': 내 새 기록, 'opened': 이번에 열린 길, 'gift': 이번에 받은 차, 'again': 이미 받은 판}"""
    if not isinstance(run_id, str) or not RUN_ID.fullmatch(run_id) or not isinstance(result, dict):
        raise GameError('기록할 수 없는 판이에요.')
    with _db() as conn, conn:
        row = _row(conn, user_id)
        if conn.execute("SELECT 1 FROM minicar_runs WHERE user_id = ? AND run_id = ?", (user_id, run_id)).fetchone():
            return {**_state(conn, user_id), 'earned': 0, 'medal': 3, 'fresh': [], 'record': False, 'opened': None, 'gift': None, 'again': True}
        best = _best(conn, user_id)
        medals = _medals(best)
        opened = _open(medals, _runs(conn, user_id))
        track, ms = result.get('track'), result.get('ms')
        if type(track) is not int or not (0 <= track < opened or track == together) or type(ms) is not int or not FAST <= ms <= SLOW:
            raise GameError('기록할 수 없는 판이에요.')
        cars = _cars(row, medals)
        car = result.get('car') if result.get('car') in cars else 'red'
        lap = int(_number(result.get('lap'), ms // 9, ms // 3 + 1))
        medal, had = medal_of(track, ms), best[track]
        fresh = list(range(medal, medals[track]))                        # 금메달을 바로 따면 은·동의 상도 함께
        record = not had or ms < had['ms']
        pay = PAY[medal] + sum(FIRST[i] for i in fresh) + (RECORD if had and record else 0)
        conn.execute("INSERT INTO minicar_runs(user_id, run_id, track, ms, lap, medal, pay, car, created_at) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)",
                     (user_id, run_id, track, ms, lap, medal, pay, car, _now()))
        conn.execute("UPDATE minicar_saves SET coins = coins + ?, updated_at = ? WHERE user_id = ?", (pay, _now(), user_id))
        tape = _tape(result.get('tape'))
        if record and tape:
            conn.execute("INSERT OR REPLACE INTO minicar_tapes(user_id, track, ms, car, tape, created_at) VALUES(?, ?, ?, ?, ?, ?)",
                         (user_id, track, ms, car, json.dumps(tape, separators=(',', ':')), _now()))
        now = _state(conn, user_id)
        return {**now, 'earned': pay, 'medal': medal, 'fresh': fresh, 'record': bool(record), 'opened': now['open'] - 1 if now['open'] > opened else None,
                'gift': next((k for k in now['cars'] if k not in cars), None), 'again': False}


def choose(user_id, key):
    """탈 차를 고름. 아직 없는 것이면 동전을 내고 사서 고름"""
    if not isinstance(key, str) or key not in CARS:
        raise GameError('탈 수 없는 차예요.')
    with _db() as conn, conn:
        row = _row(conn, user_id)
        if key not in _cars(row, _medals(_best(conn, user_id))):
            if key == GIFT:
                raise GameError('네 길에서 금메달을 모두 따면 받을 수 있어요.')
            if row['coins'] < CARS[key]:
                raise GameError('동전이 모자라요.')
            conn.execute("UPDATE minicar_saves SET coins = coins - ?, cars = ? WHERE user_id = ?", (CARS[key], json.dumps({**_json(row['cars']), key: _now()}), user_id))
        conn.execute("UPDATE minicar_saves SET car = ?, updated_at = ? WHERE user_id = ?", (key, _now(), user_id))
        return _state(conn, user_id)
