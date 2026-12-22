"""가계부 변경 알림 (FCM): 누가 가계부 기록을 넣거나·고치거나·지우면(결제 알림 대기함 확정 포함), 고친 사람을 뺀
모든 사람의 휴대폰 앱(YeYe홈 1.14부터, '가계부 변경 알림'을 켠 휴대폰)에 알림을 보냄.

- 기록이 바뀔 때마다 ledger.py가 ledger_changes에 그때의 기록(전·후)을 남김
- '모두 확정'처럼 잇달아 여럿을 바꾸는 일이 있어 근무표 알림(duty_push.py)처럼 마지막으로 바꾼 뒤 QUIET_SECONDS 동안
  조용하면 고친 사람마다 알림 하나로 모음. 같은 기록을 여러 번 바꾸면 처음과 마지막만 보고, 넣었다가 지운 것·되돌린 것은 뺌
- 보낸 곳까지는 meta의 ledger_push_cursor(ledger_changes.id)로 기억함. 처음에는 예전 변경을 알리지 않고 지금부터
- ledger_changes는 고치기 창의 '수정 이력'에도 써서 지우지 않음. 사진만 바뀐 것은 알리지 않음 (FIELDS만 비교)
- 휴대폰 토큰·FCM 보내기는 duty_push.py의 것을 같이 씀
- inbox_done: 확인 대기함에서 확정·버린 결제는 그 사람 휴대폰에 데이터 알림을 보내 금액 인식 알림을 지우게 함 (앱 1.53부터)
- inbox_sent: 대기함의 결제를 다른 사람에게 보내면(ledger.send_item) 받은 사람 휴대폰에 '결제를 보냈어요' 알림
- inbox_shared: 같이 보내기 규칙으로 결제를 두 사람 대기함에 넣으면 받은 사람 휴대폰에 '결제가 같이 왔어요' 알림
"""
import json
import threading
import time
from datetime import date, datetime, timedelta

from config import log_msg, short_err
from storage import _db, _get_meta, _set_meta
import duty_push

QUIET_SECONDS = 30
CHECK_SECONDS = 10
LINES_SHOWN = 8
CHANNEL = 'ledger_change'   # 앱의 알림 채널 (DutyPush.java와 같게)
WEEKDAYS = '월화수목금토일'
LABEL = '가계부 알림'


def _day(used_on):
    d = date.fromisoformat(used_on)
    return f"{d.month}/{d.day}({WEEKDAYS[d.weekday()]})"


def _won(e):
    return f"{'+' if e.get('kind') == 'income' else ''}{e['amount']:,}원"


FIELDS = ('amount', 'used_on', 'category', 'kind', 'memo')


def _line(before, after):
    """바뀐 기록 한 줄 ('등록 11/24(화) 식비 12,000원 · 스타벅스', '수정 11/23(월) 교통 3,000원 → 4,500원').
    넣었다가 지웠거나 되돌려 바뀐 것이 없으면 None"""
    if before is None and after is None:
        return None
    if before is None or after is None:
        e = after or before
        memo = f" · {e['memo']}" if e.get('memo') else ''
        inst = f" ({e['installments']}개월 할부)" if (e.get('installments') or 1) > 1 else ''
        return f"{'등록' if before is None else '삭제'} {_day(e['used_on'])} {e['category']} {_won(e)}{inst}{memo}"
    inst = lambda e: e.get('installments') or 1   # 예전 기록(할부 칸 전)은 일시불
    inst_text = lambda n: f'{n}개월 할부' if n > 1 else '일시불'
    if all(before.get(k) == after.get(k) for k in FIELDS) and inst(before) == inst(after):
        return None
    change = lambda b, a: a if a == b else f"{b} → {a}"
    parts = [change(_day(before['used_on']), _day(after['used_on'])), change(before['category'], after['category']),
             change(_won(before), _won(after))]
    memo_b, memo_a = before.get('memo') or '', after.get('memo') or ''
    if memo_a != memo_b:
        parts.append(f"· {memo_b or '메모 없음'} → {memo_a or '메모 없음'}")
    elif memo_a:
        parts.append(f"· {memo_a}")
    if inst(before) != inst(after):
        parts.append(f"· {inst_text(inst(before))} → {inst_text(inst(after))}")
    return '수정 ' + ' '.join(parts)


def collect(now=None):
    """보낼 알림 [{'title', 'body', 'tokens', 'channel', 'data'}]. 아직 고치는 중이면(QUIET_SECONDS 안) 빈 목록.
    돌려준 것까지 보낸 것으로 기억함"""
    now = now or datetime.now()
    quiet = (now - timedelta(seconds=QUIET_SECONDS)).strftime('%Y-%m-%d %H:%M:%S')
    with _db() as conn, conn:
        cursor = _get_meta(conn, 'ledger_push_cursor')
        last_id = conn.execute("SELECT COALESCE(MAX(id), 0) FROM ledger_changes").fetchone()[0]
        if cursor is None:
            _set_meta(conn, 'ledger_push_cursor', last_id)
            return []
        cursor = int(cursor)
        if last_id <= cursor:
            if last_id < cursor:
                _set_meta(conn, 'ledger_push_cursor', last_id)
            return []
        rows = conn.execute("""SELECT c.id, c.entry_id, c.user_id, c.before, c.after, c.changed_at, COALESCE(u.name, '') AS who
                               FROM ledger_changes c LEFT JOIN ledger_users u ON u.id = c.user_id
                               WHERE c.id > ? ORDER BY c.id""", (cursor,)).fetchall()
        if max(r['changed_at'] for r in rows) > quiet:
            return []
        _set_meta(conn, 'ledger_push_cursor', last_id)
        tokens = duty_push.recipients(conn, 'ledger')
    groups = {}
    for r in rows:
        g = groups.setdefault(r['user_id'], {'who': r['who'], 'entries': {}})
        load = lambda v: json.loads(v) if v else None
        if r['entry_id'] not in g['entries']:
            g['entries'][r['entry_id']] = [load(r['before']), None]
        g['entries'][r['entry_id']][1] = load(r['after'])
    messages = []
    for user_id, g in groups.items():
        lines = [line for line in (_line(*v) for v in g['entries'].values()) if line]
        to = [t for t, uid in tokens if uid != user_id]
        if not lines or not to:
            continue
        shown = lines[:LINES_SHOWN] + ([f"외 {len(lines) - LINES_SHOWN}건"] if len(lines) > LINES_SHOWN else [])
        messages.append({'title': f"가계부 · {g['who'] or '?'}님", 'body': '\n'.join(shown), 'tokens': to,
                         'channel': CHANNEL, 'data': {'kind': 'ledger'}})
    return messages


INBOX_LABEL = '대기함 알림 지우기'


def _phones(user_id):
    """그 사람이 로그인한 휴대폰 토큰 모두 (알림 설정과 상관없이)"""
    with _db() as conn:
        return sorted({r[0] for r in conn.execute(
            """SELECT t.token FROM duty_push_tokens t JOIN ledger_sessions s ON s.token_hash = t.session_hash
               WHERE s.user_id = ?""", (user_id,))})


def inbox_done(user_id, inbox_ids):
    """확인 대기함에서 확정·버린 결제(묶인 알림 포함 id들): 그 사람의 휴대폰 모두에 소리 없는 데이터 알림
    {kind: 'inbox', ids: '12,13'}을 보내 앱(1.53부터)이 그 결제에 띄운 금액 인식 알림을 지우게 함.
    알림 설정(근무표·가계부·메모)과 상관없이 토큰을 등록한 휴대폰이면. 예전 앱은 모르는 kind라 무시함.
    보내기는 따로 스레드에서 (확정 답을 늦추지 않게)"""
    ids = sorted({int(i) for i in inbox_ids or () if i})
    if not ids:
        return
    tokens = _phones(user_id)
    if tokens:
        _fire([{'title': '', 'body': '', 'tokens': tokens, 'data_only': True,
                'data': {'kind': 'inbox', 'ids': ','.join(map(str, ids))}}])


SENT_LABEL = '대기함 결제 보내기'


def sent_message(sender, item):
    """받은 사람에게 갈 알림 내용 {title, body} ('가계부 · 민수님이 결제를 보냈어요' / '12/16(수) 08:12 스타벅스 4,500원 · 하나카드' …)"""
    amount = f"{'취소 ' if item.get('is_cancel') else ''}{item['amount']:,}원"
    head = ' '.join(x for x in (_day(item['used_on']), item.get('used_time') or '', item.get('merchant') or '가게 이름 없음', amount) if x)
    card = f" · {item['card']}" if item.get('card') else ''
    return {'title': f"가계부 · {sender}님이 결제를 보냈어요", 'body': f"{head}{card}\n확인할 결제에서 확정해 주세요"}


def inbox_sent(sender, to_id, item):
    """대기함 결제를 받은 사람(to_id)의 휴대폰 모두에 알림 (가계부 알림 채널, 누르면 가계부). 휴대폰이 없으면 보내지 않음"""
    tokens = _phones(to_id)
    if tokens:
        _fire([{**sent_message(sender, item), 'tokens': tokens, 'channel': CHANNEL, 'data': {'kind': 'ledger'}}], SENT_LABEL)


def shared_message(sender, item):
    """같이 보내기로 받은 사람에게 갈 알림 내용 ('가계부 · 기범님 결제가 같이 왔어요' / '12/22(화) 09:14 이마트 48,200원 · 하나카드' …)"""
    amount = f"{'취소 ' if item.get('is_cancel') else ''}{item['amount']:,}원"
    head = ' '.join(x for x in (_day(item['used_on']), item.get('used_time') or '', item.get('merchant') or '가게 이름 없음', amount) if x)
    card = f" · {item['card']}" if item.get('card') else ''
    return {'title': f"가계부 · {sender}님 결제가 같이 왔어요", 'body': f"{head}{card}\n둘 중 먼저 확정한 사람 것으로 적어요"}


def inbox_shared(sender, to_id, item):
    """같이 보내기 규칙으로 대기함에 같이 넣은 결제: 받은 사람(to_id)의 휴대폰 모두에 (가계부 알림 채널, 누르면 가계부)"""
    tokens = _phones(to_id)
    if tokens:
        _fire([{**shared_message(sender, item), 'tokens': tokens, 'channel': CHANNEL, 'data': {'kind': 'ledger'}}], SENT_LABEL)


def forwarded_message(to_name, item):
    """바로 보내기 규칙으로 결제를 보낸 사람(카드 주인)에게 갈 알림 내용 ('가계부 · 윤현지님에게 보냈어요' / '12/17(목) 13:36 연월 16,000원 · 삼성카드')"""
    amount = f"{'취소 ' if item.get('is_cancel') else ''}{item['amount']:,}원"
    head = ' '.join(x for x in (_day(item['used_on']), item.get('used_time') or '', item.get('merchant') or '가게 이름 없음', amount) if x)
    card = f" · {item['card']}" if item.get('card') else ''
    return {'title': f"가계부 · {to_name}님에게 보냈어요", 'body': f"{head}{card}"}


def inbox_forwarded(to_name, user_id, item):
    """바로 보내기 규칙에 맞는 알림을 받는 순간 to_name에게 보냈음을 카드 주인(user_id)의 휴대폰 모두에 (금액 인식 알림 대신)"""
    tokens = _phones(user_id)
    if tokens:
        _fire([{**forwarded_message(to_name, item), 'tokens': tokens, 'channel': CHANNEL, 'data': {'kind': 'ledger'}}], SENT_LABEL)


def _fire(messages, label=INBOX_LABEL):
    def run():
        try:
            duty_push.send(messages, label)
        except Exception as e:
            log_msg(f"[{label}] 오류: {short_err(e)}", "ERROR")
    threading.Thread(target=run, daemon=True, name='inbox-push').start()


def _loop():
    while True:
        time.sleep(CHECK_SECONDS)
        try:
            duty_push.send(collect(), LABEL)
        except Exception as e:
            log_msg(f"[{LABEL}] 오류: {short_err(e)}", "ERROR")


def start():
    """웹서버가 켜질 때 한 번"""
    threading.Thread(target=_loop, daemon=True, name='ledger-push').start()
