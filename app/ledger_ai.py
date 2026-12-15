"""가계부 AI 분류 추천: 확인 대기함에서 처음 보는 가게를 Gemini에 물어 분류·까닭·메모를 받아 둠 (ledger_ai_guess)

- 묻는 가게: 대기 중인 결제 중 분류가 없고(규칙 없음) 지난 기록의 추천도 없는 가게. 같은 가게(rule_key)는 한 번만 묻고 답을 저장.
  답이 없는 가게(Gemini도 모름)·사람이 고치지 않은 답은 지출 분류가 새로 생기면 다시 물을 수 있음
- 보내는 것: 가게 이름과 지출 분류 이름뿐 (알림 글·금액·카드·사람 이름은 보내지 않음).
  무료 등급은 보낸 내용이 구글 학습에 쓰일 수 있어 설정 화면에 적어 둠
- 언제: 결제 알림이 대기함에 들어오거나 가게 이름을 고치면 kick() → 몇 초 모았다가 한 번에 (따로 스레드).
  웹서버의 10분 주기에도 run(). 실패하면 FAIL_WAIT_SECONDS 동안은 다시 묻지 않음
- 화면 표시·확정은 ledger.py (_ai_for·_ai_guess·_ai_confirmed). 우선순위는 규칙 > 지난 기록 > AI
"""
import json
import threading
import time
from datetime import datetime

import gemini
import ledger
from config import log_msg, short_err
from ledger_parse import rule_key
from storage import _db, _now, _get_meta, _set_meta

ASK_MAX = 30                 # 한 번에 묻는 가게 수
KICK_WAIT_SECONDS = 3        # 알림이 잇달아 오면 모아서 한 번에
FAIL_WAIT_SECONDS = 30 * 60  # 실패(한도 초과 등) 뒤 쉬는 시간
REASON_MAX = 40
MEMO_MAX = 20
STATUS_KEY = 'ledger_ai_status'
UNKNOWN = '모름'

PROMPT = """너는 한국 가계부 앱의 지출 분류 도우미야. 카드 결제 알림에 찍힌 가맹점 이름마다 아래 분류 중 가장 알맞은 하나를 골라 줘.

분류: {cats}

규칙:
- category는 위 분류 이름 중 하나를 글자 그대로. 어떤 가게인지 전혀 짐작이 안 되면 "{unknown}".
- reason은 어떤 가게인지 한 줄 (25자 안, 예: "배달의민족 운영사 (음식 배달)", "커피 전문점").
- memo는 가계부 메모로 쓸, 사람이 알아보기 쉬운 가게·서비스 이름 (15자 안). 법인 이름이면 흔히 부르는 서비스 이름으로
  (예: "(주)우아한형제들" → "배달의민족", "KICC-블루보틀성수" → "블루보틀 성수"). 이미 알아보기 쉬우면 받은 이름 그대로.
- merchant는 받은 가맹점 이름을 글자 그대로 돌려줘.

가맹점:
"""
SCHEMA = {
    'type': 'ARRAY',
    'items': {
        'type': 'OBJECT',
        'properties': {
            'merchant': {'type': 'STRING'},
            'category': {'type': 'STRING'},
            'reason': {'type': 'STRING'},
            'memo': {'type': 'STRING'},
        },
        'required': ['merchant', 'category', 'reason', 'memo'],
    },
}

_lock = threading.Lock()
_kick = {'timer': None, 'failed_at': 0.0}


def _clip(text, n):
    return ' '.join(str(text or '').split())[:n]


def _expense_cats(conn):
    return conn.execute("SELECT id, name, created_at FROM ledger_categories WHERE kind = 'expense' ORDER BY position, id").fetchall()


def pending(conn):
    """물어볼 가게 이름들 (대기함에 보인 이름, 가게 글자가 같으면 하나만). 최대 ASK_MAX"""
    cats = _expense_cats(conn)
    if not cats:
        return []
    newest_cat = max(c['created_at'] for c in cats)
    history = ledger._history_map(conn)
    out, seen = [], set()
    for r in conn.execute("""SELECT * FROM ledger_inbox WHERE discarded_at IS NULL AND merged_into IS NULL AND is_cancel = 0
                             AND category_id IS NULL ORDER BY id DESC"""):
        key = rule_key(r['merchant'])
        if len(key) < 2 or key in seen or ledger._suggest(history, r):
            continue
        seen.add(key)
        g = conn.execute("""SELECT g.reason, g.asked_at, c.kind FROM ledger_ai_guess g LEFT JOIN ledger_categories c ON c.id = g.category_id
                            WHERE g.key = ?""", (key,)).fetchone()
        # 쓸 수 있는 답(지출 분류)이 있으면 묻지 않음 (사람이 고친 답 포함). '모름'이었던 가게는 분류가 새로 생긴 뒤에만 다시.
        # 답의 분류가 지워졌거나 수입 분류가 됐으면 다시
        if g and (g['kind'] == 'expense' or (not g['reason'] and g['asked_at'] >= newest_cat)):
            continue
        out.append(_clip(r['merchant'], 60))
        if len(out) >= ASK_MAX:
            break
    return out


def build_prompt(merchants, cat_names):
    return PROMPT.format(cats=', '.join(cat_names), unknown=UNKNOWN) + '\n'.join(f'{i}. {m}' for i, m in enumerate(merchants, 1))


def save_answers(conn, merchants, answers, model_name):
    """답을 ledger_ai_guess에. 분류 이름이 목록에 없거나 '모름'이면 분류 없이 (다시 묻지 않게). 분류를 정한 가게 수"""
    if not isinstance(answers, list):
        raise gemini.GeminiError('답이 목록이 아님')
    by_name = {c['name']: c['id'] for c in _expense_cats(conn)}
    by_merchant = {rule_key(a.get('merchant')): a for a in answers if isinstance(a, dict)}
    now, added = _now(), 0
    for i, m in enumerate(merchants):
        key = rule_key(m)
        # 이름을 바꿔 적어 보내는 일이 있어, 같은 가게가 없으면 같은 순서의 답을 씀
        a = by_merchant.get(key) or (answers[i] if i < len(answers) and isinstance(answers[i], dict) else None)
        if not a:
            continue
        cat = by_name.get(_clip(a.get('category'), 20))
        memo = _clip(a.get('memo'), MEMO_MAX)
        conn.execute("""INSERT INTO ledger_ai_guess(key, merchant, category_id, reason, memo, model, asked_at, updated_at)
                        VALUES(?, ?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(key) DO UPDATE SET merchant = excluded.merchant, category_id = excluded.category_id,
                            reason = excluded.reason, memo = excluded.memo, model = excluded.model,
                            asked_at = excluded.asked_at, updated_at = excluded.updated_at, by_user = 0
                        WHERE ledger_ai_guess.by_user = 0 OR NOT EXISTS (SELECT 1 FROM ledger_categories c
                            WHERE c.id = ledger_ai_guess.category_id AND c.kind = 'expense')""",
                     (key, m, cat, _clip(a.get('reason'), REASON_MAX) if cat else '', memo if cat else '', model_name, now, now))
        added += 1 if cat else 0
    return added


def _set_status(conn, **kw):
    _set_meta(conn, STATUS_KEY, json.dumps({'at': _now(), **kw}, ensure_ascii=False))


def run(force=False):
    """물어볼 가게가 있으면 Gemini에 한 번 물어 저장. 분류를 정한 가게 수 (끄거나 쉴 때·물을 것 없으면 0)"""
    if not _lock.acquire(blocking=False):
        return 0
    try:
        with _db() as conn:
            if not ledger.ai_settings(conn)['on']:
                return 0
            merchants = pending(conn)
            names = [c['name'] for c in _expense_cats(conn)]
        if not merchants:
            return 0
        if not force and time.time() - _kick['failed_at'] < FAIL_WAIT_SECONDS:
            return 0
        try:
            answers, model_name = gemini.generate_json(build_prompt(merchants, names), SCHEMA)
            with _db() as conn, conn:
                added = save_answers(conn, merchants, answers, model_name)
                _set_status(conn, asked=len(merchants), added=added, model=model_name, error='')
        except Exception as e:
            _kick['failed_at'] = time.time()
            with _db() as conn, conn:
                _set_status(conn, asked=len(merchants), added=0, model='', error=short_err(e))
            log_msg(f"[가계부] AI 분류 추천 실패: {short_err(e)}", "WARN")
            return 0
        log_msg(f"[가계부] AI 분류 추천 {added}/{len(merchants)}곳")
        return added
    finally:
        _lock.release()


def kick():
    """몇 초 뒤 run() (그 사이에 또 오면 한 번으로)"""
    if not gemini.configured():
        return
    t = _kick['timer']
    if t and t.is_alive():
        return
    t = threading.Timer(KICK_WAIT_SECONDS, _run_quiet)
    t.daemon = True
    _kick['timer'] = t
    t.start()


def _run_quiet():
    try:
        run()
    except Exception as e:
        log_msg(f"[가계부] AI 분류 추천 오류: {short_err(e)}", "WARN")


def info():
    """설정 화면용: 설정 + 기록 {today(오늘 물어본 가게), saved(답이 있는 가게), accepted, changed, last{at, error, model}}"""
    today = datetime.now().strftime('%Y-%m-%d')
    with _db() as conn:
        out = ledger.ai_settings(conn)
        r = conn.execute("""SELECT SUM(asked_at >= ?) AS today, SUM(category_id IS NOT NULL) AS saved,
                                   COALESCE(SUM(accepted), 0) AS accepted, COALESCE(SUM(changed), 0) AS changed FROM ledger_ai_guess""",
                         (today,)).fetchone()
        try:
            last = json.loads(_get_meta(conn, STATUS_KEY) or 'null')
        except ValueError:
            last = None
    out.update(today=r['today'] or 0, saved=r['saved'] or 0, accepted=r['accepted'], changed=r['changed'], last=last)
    return out


def set_options(on=None, memo=None):
    """관리자 설정: 분류 추천·메모 추천 켜고 끄기. 켜면 바로 한 번 물어봄"""
    with _db() as conn, conn:
        if on is not None:
            _set_meta(conn, ledger.AI_ON_KEY, 1 if on else 0)
        if memo is not None:
            _set_meta(conn, ledger.AI_MEMO_KEY, 1 if memo else 0)
    if on:
        kick()
