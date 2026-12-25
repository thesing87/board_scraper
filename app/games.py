"""게임 '서고의 밤'(/games/seogo/)의 기록: 하던 판, 금화와 키운 힘, 해금, 이번 주 가족 순위.
기기가 아니라 계정에 두어 휴대폰에서 하던 판을 PC에서 이어서 해요. 표는 storage.py(seogo_saves, seogo_scores)

- 판마다 번호(run)가 있어서 한 판의 점수와 금화는 한 번만 받아요 (연결이 끊겨 다시 보내거나 두 기기에서 같은 판을 끝내도)
- 하던 판은 저장할 때마다 순번(seq)이 커지고, 뒤늦게 온 옛 순번은 받지 않아요 (다른 기기에서 더 진행한 판을 덮어쓰지 않게)
- 점수는 서버가 다시 셈하고, 순위에는 키운 힘과 밤참 가방 없이 한 판만 올라가요. 순위는 스테이지마다 따로예요
- 스테이지·캐릭터·재주·무기·물건은 끝난 판의 기록이 도전(LOCKS)을 채우면 열리고, 금화를 내면 바로 열려요
- 깊은 밤은 스테이지마다 앞 단계에서 새벽을 맞으면 다음 단계가 열려요. 단계만큼 점수와 금화를 더 받아요
- 끝없는 밤은 이긴 판을 같은 번호로 더 이어 간 것이에요. 버틴 시간과 그동안의 금화만 그 판에 더하고, 순위도 시간으로 따로 겨뤄요
- 밤참 가방에 산 준비물은 다음 한 판이 가져가고, 산 옷은 계속 입을 수 있어요"""
import json
import re
from datetime import datetime, timedelta

from accounts import has_feature_sql
from storage import _db, _now

RUN_SECS = 600                # 한 판 10분 (seogo-sim.js의 RUN)
MAX_RUN_JSON = 24000          # 하던 판 JSON 최대 글자 수
MAX_KILLS, MAX_LEVEL, BOSSES, MAX_CHESTS = 30000, 200, 3, 60
MAX_GOLD = 12                 # 1초에 모을 수 있는 금화 (금화를 두 배로 받는 캐릭터와 복주머니까지)
MAX_OVER = 7200               # 끝없는 밤에 버틴 것으로 치는 가장 긴 시간 (초)
DEEP, PAY, HONOR = 5, 20, 10  # 깊은 밤의 단계 수, 한 단계마다 더 받는 금화와 점수 % (seogo-deep.js의 DEEP·PAY·HONOR)
RUN_ID = re.compile(r'[A-Za-z0-9_-]{8,40}')

# 금화로 키우는 힘: 단계마다 값. 이름과 실제 효과는 seogo-sim.js의 POWER
SHOP = {
    'hp': (100, 200, 300, 400, 500), 'atk': (120, 240, 360, 480, 600), 'cd': (200, 400, 600), 'spd': (150, 300, 450), 'pick': (80, 160, 240),
    'xp': (200, 400, 600), 'gold': (100, 250, 400), 'roll': (150, 350), 'life': (900,),
}

# 밤참 가방: 준비물의 값. 이름과 실제 효과는 seogo-deep.js의 KIT
KIT, KITS = {'rice': 90, 'luck': 120, 'book': 150, 'relic': 400}, 2
# 옷: (입는 캐릭터, 값). 값이 없는 것은 깊은 밤 5단계에서 새벽을 맞으면 받음. 이름과 그림은 seogo.js의 COATS
COATS = {'han': ('lib', 1200), 'snow': ('lib', 1500), 'star': ('lib', None), 'rain': ('post', 1000), 'gat': ('guard', 1000), 'tiger': ('imp', 1000), 'suit': ('printer', 1000), 'rainbow': ('rabbit', 1000)}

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


def score_of(secs, kills, level, bosses, win, deep=0):
    """점수 (seogo-sim.js의 score와 같은 식)"""
    return (secs * 10 + kills * 2 + level * 50 + bosses * 1500 + (3000 if win else 0)) * (100 + deep * HONOR) // 100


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


def _score(conn, user_id, run_id):
    """그 판의 기록 (아직 안 끝났으면 None)"""
    return conn.execute("SELECT * FROM seogo_scores WHERE user_id = ? AND run_id = ?", (user_id, run_id)).fetchone()


# ==========================================
# 해금
# ==========================================
def _stats(conn, user_id):
    """끝난 판 모두에서 셈한 기록 (LOCKS가 견주는 값). 한 번 늘어난 값은 줄지 않으므로 열린 것이 다시 잠기지 않음"""
    by_stage = ', '.join(f"COALESCE(SUM(win AND stage = '{s}'), 0) AS win_{s}, COALESCE(SUM(beat AND stage = '{s}'), 0) AS beat_{s}" for s in STAGES)
    return dict(conn.execute(f"""
        SELECT COUNT(*) AS plays, COALESCE(SUM(kills), 0) AS kills, COALESCE(MAX(kills), 0) AS most, COALESCE(MAX(level), 0) AS level,
               COALESCE(SUM(bosses), 0) AS bosses, COALESCE(SUM(gold), 0) AS gold, COALESCE(SUM(chests), 0) AS chests,
               COALESCE(SUM(evos), 0) AS evos, COALESCE(MAX(evos), 0) AS evos_best, COALESCE(MAX(CASE WHEN win THEN deep END), 0) AS deep_best,
               COALESCE(MAX(CASE WHEN stage = 'yard' THEN secs END), 0) AS secs_yard, COALESCE(MAX(CASE WHEN hero = 'imp' THEN secs END), 0) AS secs_imp, {by_stage}
        FROM seogo_scores WHERE user_id = ?""", (user_id,)).fetchone())


def _locks(conn, user_id, row):
    """{이름: {need 채울 만큼, have 지금까지, gold 바로 여는 값, open 열렸는지}}"""
    stats, bought = _stats(conn, user_id), _json(row['opened']) if row else {}
    return {k: {'need': need, 'have': min(stats[stat], need), 'gold': gold, 'open': k in bought or stats[stat] >= need}
            for k, (stat, need, gold) in LOCKS.items()}


def _deep(conn, user_id):
    """{스테이지: 새벽을 맞은 가장 깊은 단계 (보통 밤은 0, 아직 못 이겼으면 -1)}. 그다음 단계까지 할 수 있음"""
    won = dict(conn.execute("SELECT stage, MAX(deep) FROM seogo_scores WHERE user_id = ? AND win = 1 GROUP BY stage", (user_id,)).fetchall())
    return {stage: won.get(stage, -1) for stage in STAGES}


# ==========================================
# 밤참 가방과 옷장
# ==========================================
def _closet(row):
    """{kit 가방에 든 것, used 준비물을 챙겨 간 판 번호들, coats 산 옷, wear {캐릭터: 입은 옷}}. 모르는 이름은 빼고"""
    raw = _json(row['closet']) if row else {}
    known = lambda key, names: [k for k in (raw.get(key) if isinstance(raw.get(key), list) else []) if isinstance(k, str) and (names is None or k in names)]
    wear = raw.get('wear') if isinstance(raw.get('wear'), dict) else {}
    return {'kit': known('kit', KIT), 'used': known('used', None), 'coats': known('coats', COATS), 'wear': {h: c for h, c in wear.items() if c in COATS and COATS[c][0] == h}}


def _unpack(conn, user_id, row, run_id, kit):
    """그 판이 가방에서 가져간 준비물을 뺌. 같은 판은 한 번만 (저장할 때마다, 그리고 끝낼 때도 오므로)"""
    bag = _closet(row)
    if not isinstance(kit, list) or not kit or run_id in bag['used']:
        return
    bag['kit'] = [k for k in bag['kit'] if k not in kit]
    bag['used'] = [*bag['used'], run_id][-6:]
    _put_closet(conn, user_id, bag)


def _put_closet(conn, user_id, bag, price=0):
    conn.execute("UPDATE seogo_saves SET gold = gold - ?, closet = ?, updated_at = ? WHERE user_id = ?", (price, json.dumps(bag), _now(), user_id))


# ==========================================
# 이번 주 가족 순위 (월요일부터, 스테이지마다, 키운 힘과 밤참 가방 없이 한 판만)
# ==========================================
def week_start(now=None):
    now = now or datetime.now()
    return (now - timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)


def _ranking(conn, start, by='score'):
    """{스테이지: [{id, name, score, secs, win, deep, over}]} 그 주에 가장 잘한 판끼리. 같으면 먼저 세운 사람이 위. by: 'score' 점수, 'over' 끝없는 밤에 버틴 시간"""
    end = start + timedelta(days=7)
    # MAX()와 함께 고른 나머지 칸은 점수가 가장 높은 그 줄의 값 (SQLite)
    rows = conn.execute(f"""
        SELECT s.stage, u.id, u.name, MAX(s.{by}) AS top, s.score, s.secs, s.win, s.deep, s.over
        FROM seogo_scores s JOIN ledger_users u ON u.id = s.user_id
        WHERE s.ranked = 1 AND s.{by} > 0 AND s.created_at >= ? AND s.created_at < ? AND {has_feature_sql('u', 'games')}
        GROUP BY s.stage, u.id ORDER BY top DESC, s.created_at, u.id
    """, (start.strftime('%Y-%m-%d %H:%M:%S'), end.strftime('%Y-%m-%d %H:%M:%S'))).fetchall()
    return {stage: [dict(r) for r in rows if r['stage'] == stage] for stage in STAGES}


def _week(conn, user_id):
    """{스테이지: {rows 이번 주 순위, last 지난주 1등, over 끝없는 밤의 순위 (버틴 초로)}}"""
    start = week_start()
    now, last, over = _ranking(conn, start), _ranking(conn, start - timedelta(days=7)), _ranking(conn, start, 'over')
    week = {stage: {'rows': [{'name': r['name'], 'score': r['score'], 'secs': r['secs'], 'win': bool(r['win']), 'deep': r['deep'], 'me': r['id'] == user_id} for r in now[stage]],
                    'last': {'name': last[stage][0]['name'], 'score': last[stage][0]['score']} if last[stage] else None,
                    'over': [{'name': r['name'], 'over': r['over'], 'me': r['id'] == user_id} for r in over[stage]]} for stage in STAGES}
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
            'plays': total['plays'], 'wins': total['wins'], 'week': _week(conn, user_id), 'locks': _locks(conn, user_id, row),
            'deep': _deep(conn, user_id), 'bag': _bag(conn, user_id, row)}


def _bag(conn, user_id, row):
    """가방과 옷장: {kit 챙긴 것, wear {캐릭터: 입은 옷}, prices 준비물의 값, coats {옷: {hero 입는 캐릭터, gold 값 (없으면 도전으로), have 가지고 있는지}}}"""
    bag, best = _closet(row), _stats(conn, user_id)['deep_best']
    coats = {k: {'hero': hero, 'gold': gold, 'have': k in bag['coats'] or (gold is None and best >= DEEP)} for k, (hero, gold) in COATS.items()}
    return {'kit': bag['kit'], 'wear': {h: c for h, c in bag['wear'].items() if coats[c]['have']}, 'prices': KIT, 'coats': coats}


def state(user_id):
    """게임 화면이 여는 데 필요한 모두"""
    with _db() as conn:
        return _state(conn, user_id)


def brief(user_id):
    """게임 목록·대시보드·홈 카드에 쓰는 한 줄 요약: 하던 판(레벨, 새벽까지 남은 초, 끝없는 밤이면 넘긴 초), 이번 주 순위(마지막으로 겨룬 스테이지), 최고 점수"""
    with _db() as conn:
        s = _state(conn, user_id)
        last = conn.execute("SELECT stage FROM seogo_scores WHERE user_id = ? AND ranked = 1 ORDER BY id DESC LIMIT 1", (user_id,)).fetchone()
    data = s['run']['data'] if s['run'] else None
    stage = _name(last and last['stage'], STAGES)
    rows = s['week'][stage]['rows']
    rank = next((i + 1 for i, r in enumerate(rows) if r['me']), None)
    run = {'level': data.get('lv', 1), 'left': max(0, round(RUN_SECS - _number(data.get('t'))))} if data else None
    if run and data.get('endless'):
        run['over'] = int(_number(data.get('t'), RUN_SECS, RUN_SECS + MAX_OVER)) - RUN_SECS
    return {'run': run,
            'rank': rank, 'where': STAGES[stage], 'players': len(rows), 'best': s['best']['score'] if s['best'] else None, 'wins': s['wins'], 'gold': s['gold']}


def _number(value, lo=0, hi=RUN_SECS):
    return min(max(value, lo), hi) if isinstance(value, (int, float)) and not isinstance(value, bool) and value == value else lo


# ==========================================
# 저장·끝내기·키우기·가방·옷장
# ==========================================
def save(user_id, run_id, seq, data):
    """하던 판 담아 두기. 이미 끝난 판이거나 더 새로 저장한 것이 있으면 담지 않고 {'stale': True, 'state': 지금 상태}.
    끝난 판이라도 이긴 뒤 끝없는 밤으로 이어 간 것이면 그 기록이 올 때까지 담음"""
    if not isinstance(run_id, str) or not RUN_ID.fullmatch(run_id) or type(seq) is not int or not 0 < seq < 10**6:
        raise GameError('저장할 수 없는 판이에요.')
    if not isinstance(data, dict) or data.get('v') != 1 or not isinstance(data.get('w'), list) or not data['w']:
        raise GameError('저장할 수 없는 판이에요.')
    raw = json.dumps(data, ensure_ascii=False, separators=(',', ':'))
    if len(raw) > MAX_RUN_JSON:
        raise GameError('저장할 내용이 너무 커요.')
    with _db() as conn, conn:
        row = _row(conn, user_id)
        done = _score(conn, user_id, run_id)
        if (done and not (data.get('endless') and done['win'] and not done['over'])) or (row['run_id'] == run_id and row['run_seq'] >= seq):
            return {'stale': True, 'state': _state(conn, user_id)}
        _unpack(conn, user_id, row, run_id, data.get('kit'))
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
    deep = int(_number(result.get('deep'), 0, DEEP))
    kit = result.get('kit')
    ranked = result.get('ranked') is True and not kit
    stage, hero = _name(result.get('stage'), STAGES), _name(result.get('hero'), HEROES)
    beat = result.get('beat') is True and bosses > 0     # 그 스테이지의 마지막 보스를 잠재웠는지
    evos, chests = int(_number(result.get('evos'), 0, 5)), int(_number(result.get('chests'), 0, MAX_CHESTS))
    with _db() as conn, conn:
        row = _row(conn, user_id)
        done = _score(conn, user_id, run_id)
        again = done is not None
        locks = _locks(conn, user_id, row)
        if any(not locks.get(k, {'open': True})['open'] for k in (f'stage.{stage}', f'hero.{hero}')):     # 아직 못 여는 곳에서 한 판: 순위와 해금에는 치지 않음
            stage, hero, ranked, beat, deep = 'lib', 'lib', False, False, 0
        if not again and deep > _deep(conn, user_id)[stage] + 1:     # 아직 못 여는 깊이
            deep, ranked = 0, False
        gold = int(_number(result.get('gold'), 0, (100 + secs * MAX_GOLD) * (100 + deep * PAY) // 100))     # 한 판에 모을 수 있는 만큼까지만
        score = done['score'] if again else score_of(secs, kills, level, bosses, win, deep)
        best = conn.execute("SELECT MAX(score) FROM seogo_scores WHERE user_id = ? AND stage = ?", (user_id, stage)).fetchone()[0]
        if not again:
            conn.execute("INSERT INTO seogo_scores(user_id, run_id, score, secs, kills, level, bosses, win, ranked, gold, stage, hero, beat, evos, chests, deep, created_at) "
                         "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                         (user_id, run_id, score, secs, kills, level, bosses, int(win), int(ranked), gold, stage, hero, int(beat), evos, chests, deep, _now()))
            _unpack(conn, user_id, row, run_id, kit)
            conn.execute("UPDATE seogo_saves SET gold = gold + ?, updated_at = ? WHERE user_id = ?", (gold, _now(), user_id))
        if row['run_id'] == run_id and not _json(row['run_json']).get('endless'):     # 결과보다 먼저 온 끝없는 밤의 저장은 남겨 둠
            conn.execute("UPDATE seogo_saves SET run_id = NULL, run_seq = 0, run_json = NULL WHERE user_id = ?", (user_id,))
        return {**_state(conn, user_id), 'earned': 0 if again else gold, 'score': score, 'again': again,
                'record': not again and (best is None or score > best)}


def over(user_id, run_id, result):
    """끝없는 밤이 끝남: 이긴 판의 기록에 버틴 시간과 그동안 모은 금화를 더하고 하던 판을 비움. 같은 판은 한 번만.
    돌려주는 값은 지금 상태에 더해 {'earned', 'over': 버틴 초, 'again', 'record': 그 스테이지에서 내가 가장 오래 버팀}"""
    if not isinstance(run_id, str) or not RUN_ID.fullmatch(run_id) or not isinstance(result, dict):
        raise GameError('기록할 수 없는 판이에요.')
    with _db() as conn, conn:
        row, done = _row(conn, user_id), _score(conn, user_id, run_id)
        if not done or not done['win']:
            raise GameError('새벽을 맞은 판만 이어서 버틸 수 있어요.')
        again = done['over'] > 0
        secs = done['over'] if again else max(1, int(_number(result.get('secs'), 0, MAX_OVER)))
        gold = 0 if again else int(_number(result.get('gold'), 0, secs * MAX_GOLD * (100 + done['deep'] * PAY) // 100))
        best = conn.execute("SELECT MAX(over) FROM seogo_scores WHERE user_id = ? AND stage = ? AND run_id != ?", (user_id, done['stage'], run_id)).fetchone()[0]
        if not again:
            conn.execute("UPDATE seogo_scores SET over = ?, gold = gold + ? WHERE id = ?", (secs, gold, done['id']))
            conn.execute("UPDATE seogo_saves SET gold = gold + ?, updated_at = ? WHERE user_id = ?", (gold, _now(), user_id))
        if row['run_id'] == run_id:
            conn.execute("UPDATE seogo_saves SET run_id = NULL, run_seq = 0, run_json = NULL WHERE user_id = ?", (user_id,))
        return {**_state(conn, user_id), 'earned': gold, 'over': secs, 'again': again, 'record': not again and secs > (best or 0)}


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


def stow(user_id, key):
    """금화를 내고 준비물을 가방에 챙김. 이미 챙겼으면 (두 번 눌렀거나 다른 기기에서) 금화를 받지 않음"""
    price = KIT.get(key) if isinstance(key, str) else None
    if not price:
        raise GameError('챙길 수 없는 것이에요.')
    with _db() as conn, conn:
        row = _row(conn, user_id)
        bag = _closet(row)
        if key in bag['kit']:
            return _state(conn, user_id)
        if len(bag['kit']) >= KITS:
            raise GameError('가방에는 둘까지만 들어가요.')
        if row['gold'] < price:
            raise GameError('금화가 모자라요.')
        bag['kit'].append(key)
        _put_closet(conn, user_id, bag, price)
        return _state(conn, user_id)


def wear(user_id, key):
    """옷을 입음. 아직 없는 옷이면 금화를 내고 삼. key가 캐릭터 이름이면 처음 옷으로 갈아입음"""
    if not isinstance(key, str) or key not in COATS and key not in HEROES:
        raise GameError('입을 수 없는 옷이에요.')
    with _db() as conn, conn:
        row = _row(conn, user_id)
        bag, price = _closet(row), 0
        if key in HEROES:
            bag['wear'].pop(key, None)
        else:
            hero, gold = COATS[key]
            if not _bag(conn, user_id, row)['coats'][key]['have']:
                if gold is None:
                    raise GameError('깊은 밤 5단계에서 새벽을 맞으면 받아요.')
                if row['gold'] < gold:
                    raise GameError('금화가 모자라요.')
                price = gold
                bag['coats'].append(key)
            bag['wear'][hero] = key
        _put_closet(conn, user_id, bag, price)
        return _state(conn, user_id)
