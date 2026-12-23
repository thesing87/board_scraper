"""게임 '서고의 밤'(/games/seogo/)의 기록: 하던 판, 금화와 키운 힘, 해금, 이번 주 가족 순위.
기기가 아니라 계정에 두어 휴대폰에서 하던 판을 PC에서 이어서 해요. 표는 storage.py(seogo_saves, seogo_scores)

- 판마다 번호(run)가 있어서 한 판의 점수와 금화는 한 번만 받아요 (연결이 끊겨 다시 보내거나 두 기기에서 같은 판을 끝내도)
- 하던 판은 저장할 때마다 순번(seq)이 커지고, 뒤늦게 온 옛 순번은 받지 않아요 (다른 기기에서 더 진행한 판을 덮어쓰지 않게)
- 점수는 서버가 다시 셈하고, 순위에는 키운 힘 없이 한 판만 올라가요. 순위는 스테이지마다 따로예요
- 스테이지·캐릭터·재주·무기·물건은 끝난 판의 기록이 도전(LOCKS)을 채우면 열리고, 금화를 내면 바로 열려요"""
import json
import re
from datetime import datetime, timedelta

from accounts import has_feature_sql
from storage import _db, _now

RUN_SECS = 600                # 한 판 10분 (seogo-sim.js의 RUN)
MAX_RUN_JSON = 24000          # 하던 판 JSON 최대 글자 수
MAX_KILLS, MAX_LEVEL, BOSSES, MAX_CHESTS = 30000, 200, 3, 60
MAX_GOLD = 12                 # 1초에 모을 수 있는 금화 (금화를 두 배로 받는 캐릭터와 복주머니까지)
RUN_ID = re.compile(r'[A-Za-z0-9_-]{8,40}')

# 금화로 키우는 힘: 단계마다 값. 이름과 실제 효과는 seogo-sim.js의 POWER
SHOP = {
    'hp': (100, 200, 300, 400, 500), 'atk': (120, 240, 360, 480, 600), 'cd': (200, 400, 600), 'spd': (150, 300, 450), 'pick': (80, 160, 240),
    'xp': (200, 400, 600), 'gold': (100, 250, 400), 'roll': (150, 350), 'life': (900,),
}

# 스테이지: 카드에 쓰는 짧은 이름 (화면의 이름과 내용은 seogo-sim.js의 STAGES)
STAGES = {'lib': '큰 서고', 'yard': '안마당', 'press': '인쇄소', 'sky': '천문대'}
HEROES = ('lib', 'post', 'guard', 'imp', 'printer', 'rabbit')
# 도전을 채우거나 금화를 내면 열리는 것: 이름 (갈래.이름) → (기록 이름, 채울 만큼, 바로 여는 값). 기록은 _stats, 화면에 쓰는 말은 seogo.js의 LOCKS
LOCKS = {
    'stage.yard': ('win_lib', 1, 800), 'stage.press': ('win_yard', 1, 1500), 'stage.sky': ('win_press', 1, 2500),
    'hero.post': ('kills', 5000, 300), 'hero.guard': ('level', 30, 500), 'hero.imp': ('bosses', 10, 900),
    'hero.printer': ('beat_press', 1, 1500), 'hero.rabbit': ('win_sky', 1, 2500),
    'skill.roll': ('plays', 3, 100), 'skill.wind': ('level', 20, 300), 'skill.clock': ('beat_lib', 1, 900), 'skill.twin': ('beat_sky', 1, 1800),
    'weapon.scissors': ('evos', 1, 200), 'weapon.needle': ('most', 3000, 300), 'weapon.bell': ('secs_yard', 300, 500), 'weapon.club': ('secs_imp', 300, 700),
    'item.charm': ('chests', 20, 300), 'item.scroll': ('evos_best', 3, 600), 'item.pouch': ('gold', 3000, 600),
}


class GameError(ValueError):
    """화면에 그대로 보일 거절 이유"""


def score_of(secs, kills, level, bosses, win):
    """점수 (seogo-sim.js의 score와 같은 식)"""
    return secs * 10 + kills * 2 + level * 50 + bosses * 1500 + (3000 if win else 0)


def _json(raw):
    try:
        value = json.loads(raw or '{}')
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def _name(value, names):
    """화면이 보낸 이름이 아는 것이면 그대로, 아니면 처음부터 있던 것"""
    return value if isinstance(value, str) and value in names else 'lib'


def _row(conn, user_id):
    """그 사람의 줄 (없으면 만들어서)"""
    conn.execute("INSERT OR IGNORE INTO seogo_saves(user_id, updated_at) VALUES(?, ?)", (user_id, _now()))
    return conn.execute("SELECT * FROM seogo_saves WHERE user_id = ?", (user_id,)).fetchone()


def _done(conn, user_id, run_id):
    return conn.execute("SELECT 1 FROM seogo_scores WHERE user_id = ? AND run_id = ?", (user_id, run_id)).fetchone() is not None


# ==========================================
# 해금
# ==========================================
def _stats(conn, user_id):
    """끝난 판 모두에서 셈한 기록 (LOCKS가 견주는 값). 한 번 늘어난 값은 줄지 않으므로 열린 것이 다시 잠기지 않음"""
    by_stage = ', '.join(f"COALESCE(SUM(win AND stage = '{s}'), 0) AS win_{s}, COALESCE(SUM(beat AND stage = '{s}'), 0) AS beat_{s}" for s in STAGES)
    return dict(conn.execute(f"""
        SELECT COUNT(*) AS plays, COALESCE(SUM(kills), 0) AS kills, COALESCE(MAX(kills), 0) AS most, COALESCE(MAX(level), 0) AS level,
               COALESCE(SUM(bosses), 0) AS bosses, COALESCE(SUM(gold), 0) AS gold, COALESCE(SUM(chests), 0) AS chests,
               COALESCE(SUM(evos), 0) AS evos, COALESCE(MAX(evos), 0) AS evos_best,
               COALESCE(MAX(CASE WHEN stage = 'yard' THEN secs END), 0) AS secs_yard, COALESCE(MAX(CASE WHEN hero = 'imp' THEN secs END), 0) AS secs_imp, {by_stage}
        FROM seogo_scores WHERE user_id = ?""", (user_id,)).fetchone())


def _locks(conn, user_id, row):
    """{이름: {need 채울 만큼, have 지금까지, gold 바로 여는 값, open 열렸는지}}"""
    stats, bought = _stats(conn, user_id), _json(row['opened']) if row else {}
    return {k: {'need': need, 'have': min(stats[stat], need), 'gold': gold, 'open': k in bought or stats[stat] >= need}
            for k, (stat, need, gold) in LOCKS.items()}


# ==========================================
# 이번 주 가족 순위 (월요일부터, 스테이지마다, 키운 힘 없이 한 판만)
# ==========================================
def week_start(now=None):
    now = now or datetime.now()
    return (now - timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)


def _ranking(conn, start):
    """{스테이지: [{id, name, score, secs, win}]} 그 주에 가장 잘한 판끼리. 점수가 같으면 먼저 세운 사람이 위"""
    end = start + timedelta(days=7)
    # MAX()와 함께 고른 나머지 칸은 점수가 가장 높은 그 줄의 값 (SQLite)
    rows = conn.execute(f"""
        SELECT s.stage, u.id, u.name, MAX(s.score) AS score, s.secs, s.win
        FROM seogo_scores s JOIN ledger_users u ON u.id = s.user_id
        WHERE s.ranked = 1 AND s.created_at >= ? AND s.created_at < ? AND {has_feature_sql('u', 'games')}
        GROUP BY s.stage, u.id ORDER BY score DESC, s.created_at, u.id
    """, (start.strftime('%Y-%m-%d %H:%M:%S'), end.strftime('%Y-%m-%d %H:%M:%S'))).fetchall()
    return {stage: [dict(r) for r in rows if r['stage'] == stage] for stage in STAGES}


def _week(conn, user_id):
    """{스테이지: {rows 이번 주 순위, last 지난주 1등}}"""
    start = week_start()
    now, last = _ranking(conn, start), _ranking(conn, start - timedelta(days=7))
    week = {stage: {'rows': [{'name': r['name'], 'score': r['score'], 'secs': r['secs'], 'win': bool(r['win']), 'me': r['id'] == user_id} for r in now[stage]],
                    'last': {'name': last[stage][0]['name'], 'score': last[stage][0]['score']} if last[stage] else None} for stage in STAGES}
    return {**week, **week['lib']}     # 스테이지가 하나이던 때의 화면을 아직 열어 둔 기기는 rows와 last를 바로 읽음


# ==========================================
# 화면이 읽는 것
# ==========================================
def _state(conn, user_id):
    row = conn.execute("SELECT * FROM seogo_saves WHERE user_id = ?", (user_id,)).fetchone()
    best = conn.execute("SELECT score, secs, win FROM seogo_scores WHERE user_id = ? ORDER BY score DESC LIMIT 1", (user_id,)).fetchone()
    total = conn.execute("SELECT COUNT(*) AS plays, COALESCE(SUM(win), 0) AS wins FROM seogo_scores WHERE user_id = ?", (user_id,)).fetchone()
    run = None
    if row and row['run_id']:
        run = {'id': row['run_id'], 'seq': row['run_seq'], 'data': _json(row['run_json'])}
    return {'me': user_id, 'gold': row['gold'] if row else 0, 'power': _json(row['power']) if row else {}, 'shop': SHOP, 'run': run,
            'best': {'score': best['score'], 'secs': best['secs'], 'win': bool(best['win'])} if best else None,
            'plays': total['plays'], 'wins': total['wins'], 'week': _week(conn, user_id), 'locks': _locks(conn, user_id, row)}


def state(user_id):
    """게임 화면이 여는 데 필요한 모두"""
    with _db() as conn:
        return _state(conn, user_id)


def brief(user_id):
    """게임 목록·대시보드·홈 카드에 쓰는 한 줄 요약: 하던 판(레벨, 새벽까지 남은 초), 이번 주 순위(마지막으로 겨룬 스테이지), 최고 점수"""
    with _db() as conn:
        s = _state(conn, user_id)
        last = conn.execute("SELECT stage FROM seogo_scores WHERE user_id = ? AND ranked = 1 ORDER BY id DESC LIMIT 1", (user_id,)).fetchone()
    data = s['run']['data'] if s['run'] else None
    stage = _name(last and last['stage'], STAGES)
    rows = s['week'][stage]['rows']
    rank = next((i + 1 for i, r in enumerate(rows) if r['me']), None)
    return {'run': {'level': data.get('lv', 1), 'left': max(0, round(RUN_SECS - _number(data.get('t'))))} if data else None,
            'rank': rank, 'where': STAGES[stage], 'players': len(rows), 'best': s['best']['score'] if s['best'] else None, 'wins': s['wins'], 'gold': s['gold']}


def _number(value, lo=0, hi=RUN_SECS):
    return min(max(value, lo), hi) if isinstance(value, (int, float)) and not isinstance(value, bool) and value == value else lo


# ==========================================
# 저장·끝내기·키우기
# ==========================================
def save(user_id, run_id, seq, data):
    """하던 판 담아 두기. 이미 끝난 판이거나 더 새로 저장한 것이 있으면 담지 않고 {'stale': True, 'state': 지금 상태}"""
    if not isinstance(run_id, str) or not RUN_ID.fullmatch(run_id) or type(seq) is not int or not 0 < seq < 10**6:
        raise GameError('저장할 수 없는 판이에요.')
    if not isinstance(data, dict) or data.get('v') != 1 or not isinstance(data.get('w'), list) or not data['w']:
        raise GameError('저장할 수 없는 판이에요.')
    raw = json.dumps(data, ensure_ascii=False, separators=(',', ':'))
    if len(raw) > MAX_RUN_JSON:
        raise GameError('저장할 내용이 너무 커요.')
    with _db() as conn, conn:
        row = _row(conn, user_id)
        if _done(conn, user_id, run_id) or (row['run_id'] == run_id and row['run_seq'] >= seq):
            return {'stale': True, 'state': _state(conn, user_id)}
        conn.execute("UPDATE seogo_saves SET run_id = ?, run_seq = ?, run_json = ?, updated_at = ? WHERE user_id = ?",
                     (run_id, seq, raw, _now(), user_id))
    return {'stale': False}


def finish(user_id, run_id, result):
    """끝난 판의 점수와 금화를 받고 하던 판을 비움. 같은 판을 다시 보내면 아무것도 더하지 않음.
    돌려주는 값은 지금 상태에 더해 {'earned': 받은 금화, 'score', 'again': 이미 받은 판, 'record': 그 스테이지에서 내 새 기록}"""
    if not isinstance(run_id, str) or not RUN_ID.fullmatch(run_id) or not isinstance(result, dict):
        raise GameError('기록할 수 없는 판이에요.')
    secs, kills, level = int(_number(result.get('secs'))), int(_number(result.get('kills'), 0, MAX_KILLS)), int(_number(result.get('level'), 1, MAX_LEVEL))
    bosses = int(_number(result.get('bosses'), 0, BOSSES))
    win = result.get('win') is True and secs >= RUN_SECS
    gold = int(_number(result.get('gold'), 0, 100 + secs * MAX_GOLD))     # 한 판에 모을 수 있는 만큼까지만
    ranked = result.get('ranked') is True
    stage, hero = _name(result.get('stage'), STAGES), _name(result.get('hero'), HEROES)
    beat = result.get('beat') is True and bosses > 0     # 그 스테이지의 마지막 보스를 잠재웠는지
    evos, chests = int(_number(result.get('evos'), 0, 5)), int(_number(result.get('chests'), 0, MAX_CHESTS))
    score = score_of(secs, kills, level, bosses, win)
    with _db() as conn, conn:
        row = _row(conn, user_id)
        again = _done(conn, user_id, run_id)
        locks = _locks(conn, user_id, row)
        if any(not locks.get(k, {'open': True})['open'] for k in (f'stage.{stage}', f'hero.{hero}')):     # 아직 못 여는 곳에서 한 판: 순위와 해금에는 치지 않음
            stage, hero, ranked, beat = 'lib', 'lib', False, False
        best = conn.execute("SELECT MAX(score) FROM seogo_scores WHERE user_id = ? AND stage = ?", (user_id, stage)).fetchone()[0]
        if not again:
            conn.execute("INSERT INTO seogo_scores(user_id, run_id, score, secs, kills, level, bosses, win, ranked, gold, stage, hero, beat, evos, chests, created_at) "
                         "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                         (user_id, run_id, score, secs, kills, level, bosses, int(win), int(ranked), gold, stage, hero, int(beat), evos, chests, _now()))
            conn.execute("UPDATE seogo_saves SET gold = gold + ?, updated_at = ? WHERE user_id = ?", (gold, _now(), user_id))
        if row['run_id'] == run_id:
            conn.execute("UPDATE seogo_saves SET run_id = NULL, run_seq = 0, run_json = NULL WHERE user_id = ?", (user_id,))
        return {**_state(conn, user_id), 'earned': 0 if again else gold, 'score': score, 'again': again,
                'record': not again and (best is None or score > best)}


def buy(user_id, key, level):
    """금화로 힘을 한 단계 키움. level은 화면이 본 지금 단계 (두 번 눌리거나 다른 기기에서 이미 키웠으면 더 사지 않게)"""
    prices = SHOP.get(key) if isinstance(key, str) else None
    if not prices:
        raise GameError('키울 수 없는 힘이에요.')
    with _db() as conn, conn:
        row = _row(conn, user_id)
        power = _json(row['power'])
        now = int(_number(power.get(key), 0, len(prices)))
        if now != level:
            return _state(conn, user_id)
        if now >= len(prices):
            raise GameError('이미 끝까지 키웠어요.')
        if row['gold'] < prices[now]:
            raise GameError('금화가 모자라요.')
        power[key] = now + 1
        conn.execute("UPDATE seogo_saves SET gold = gold - ?, power = ?, updated_at = ? WHERE user_id = ?",
                     (prices[now], json.dumps(power), _now(), user_id))
        return _state(conn, user_id)


def unlock(user_id, key):
    """금화를 내고 바로 엶. 이미 열려 있으면 (두 번 눌렀거나 다른 기기에서 열었거나 그사이 도전을 채웠거나) 금화를 받지 않음"""
    lock = LOCKS.get(key) if isinstance(key, str) else None
    if not lock:
        raise GameError('열 수 없는 것이에요.')
    price = lock[2]
    with _db() as conn, conn:
        row = _row(conn, user_id)
        if _locks(conn, user_id, row)[key]['open']:
            return _state(conn, user_id)
        if row['gold'] < price:
            raise GameError('금화가 모자라요.')
        opened = {**_json(row['opened']), key: _now()}
        conn.execute("UPDATE seogo_saves SET gold = gold - ?, opened = ?, updated_at = ? WHERE user_id = ?", (price, json.dumps(opened), _now(), user_id))
        return _state(conn, user_id)
