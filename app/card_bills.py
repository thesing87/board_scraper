"""통장별 카드값 (/cards/ 맨 위 '다음에 빠질 카드값' 상자): 카드사 청구서 알림에 적힌 금액을 카드마다 다음 결제분 카드값으로 쓰고
카드마다 정한 결제 통장별로 모음. 결제 알림으로 직접 세지는 않음 (청구서 알림이 아직 안 온 카드는 '청구서 기다리는 중').
표는 storage.py 스키마(card_banks · card_bill_notices · card_bill_manual · cards.bank_id/pay_day).

- 청구서 알림 (card_bill_notices, ledger_parse.parse_bill → ledger._store_bill): 가계부 대기함에는 넣지 않음.
  카드는 결제 알림처럼 카드 설정의 '알림 속 카드 이름'(aliases)으로 붙임 (cards.match_card)
- 결제 달: 글에 결제일이 있으면 그 달, 없으면 알림이 온 날 다음에 오는 그 카드의 결제일 달 (next_month)
- 보이는 결제분: 결제일을 정한 카드는 오늘이 결제일을 지났으면 다음 달, 아니면 이번 달 (결제일 당일은 그날).
  결제일을 안 정한 카드는 글에 적힌 결제일이 오늘이나 그 뒤인 청구서 알림이 있을 때만 (가장 가까운 결제일)
- 금액: 그 결제분에 온 가장 최근 청구서 알림 금액. 직접 넣은 청구 금액(card_bill_manual)이 있으면 그것. 둘 다 없으면 None
- 결제일: 글에 적힌 결제일이 있으면 그 날짜, 없으면 카드의 결제일 (그 달에 그날이 없으면 말일)
- 통장 (card_banks): 사람마다 이름·색만 (계좌 번호·잔액은 두지 않음). 지우면 그 통장을 고른 카드는 '통장 안 정함'
- 지난 알림에서 청구서 고르기 (맨 위 상자의 카드 줄을 누르면): 최근 PICK_DAYS일 알림 중 그 카드 이름이 든 것
  (못 읽은 알림 ledger_unread · 결제로 읽은 알림 card_payments · 청구서 알림 card_bill_notices), 청구서 같은 글이 먼저.
  고르면 그 글을 그 카드의 이번 결제분 청구서로 card_bill_notices에 새로 넣음 (card_id · picked, 결제일은 그 결제분 결제일).
  고른 것은 같은 결제분에 온 청구서 알림보다 먼저. 고르기 취소는 그 결제분에 고른 것을 지움 (원래 알림은 그대로)
- cards.bill_start·bill_lag (예전 '이용 기간')는 남아 있지만 쓰지 않음
"""
import calendar
import re
from datetime import date, datetime

import cards
from cards import CardError, _amount, _text, match_card, _shift_month
from storage import _db, _now

BANKS_MAX = 10
BANK_NAME_MAX = 20
BANK_COLORS = ('#B45309', '#0F6E56', '#1D3A8A', '#A32D2D', '#534AB7', '#378ADD', '#D4537E', '#111827')
PICK_DAYS = 30        # 지난 알림에서 고르기: 이만큼 지난 알림까지 (못 읽은 알림은 서버에 30일만 남음)
PICK_MAX = 40
MONTH_RE = re.compile(r'^\d{4}-(0[1-9]|1[0-2])$')


def _day(ym, d):
    """ym 달의 d일 (그 달에 없으면 말일)"""
    y, m = int(ym[:4]), int(ym[5:7])
    return date(y, m, min(d, calendar.monthrange(y, m)[1]))


def pay_date(card, ym):
    return _day(ym, card['pay_day'])


def next_month(card, day):
    """그날 다음에 오는 (그날 포함) 그 카드 결제일의 달"""
    ym = day.strftime('%Y-%m')
    return ym if day <= pay_date(card, ym) else _shift_month(ym, 1)


def _received(n):
    try:
        return datetime.strptime(n['created_at'][:10], '%Y-%m-%d').date()
    except (TypeError, ValueError):
        return date.today()


def notice_month(card, n):
    """청구서 알림이 가리키는 결제 달 (모르면 None)"""
    if n['pay_on']:
        return n['pay_on'][:7]
    return next_month(card, _received(n)) if card['pay_day'] else None


def bill_of(card, notices, manual, today):
    """그 카드의 다음 결제분 {month, pay_date, amount(모르면 None), notice, manual} 또는 None (결제일도 청구서도 없음)"""
    if card['pay_day']:
        ym = next_month(card, today)
    else:
        ahead = sorted(n['pay_on'] for n in notices if n['pay_on'] and n['pay_on'] >= today.isoformat())
        if not ahead:
            return None
        ym = ahead[0][:7]
    mine = [n for n in notices if notice_month(card, n) == ym]
    # 지난 알림에서 고른 것이 먼저, 그다음 가장 최근 알림
    latest = max(mine, key=lambda n: (n.get('picked') or 0, n['created_at'] or '', n['id'])) if mine else None
    day = latest['pay_on'] if latest and latest['pay_on'] else (pay_date(card, ym).isoformat() if card['pay_day'] else ahead[0])
    man = manual.get((card['id'], ym))
    return {'month': ym, 'pay_date': day,
            'notice': {'amount': latest['amount'], 'at': latest['created_at'], 'picked': bool(latest.get('picked'))} if latest else None,
            'manual': man['amount'] if man else None,
            'amount': man['amount'] if man else latest['amount'] if latest else None}


def _notice_card(all_cards, n):
    """청구서 알림이 붙는 카드 id: 고른 것은 고른 카드, 아니면 알림 속 카드 이름 (없으면 None)"""
    if n.get('card_id'):
        return n['card_id'] if any(c['id'] == n['card_id'] for c in all_cards) else None
    return match_card(all_cards, {'assigned': None, 'card': n['card'], 'source': n['source'], 'raw': n['raw']})


def _banks(conn, user_id):
    return [dict(r) for r in conn.execute("SELECT id, name, color FROM card_banks WHERE user_id = ? ORDER BY position, id", (user_id,))]


def state(user, today=None):
    """{banks, bills: 카드마다 다음 결제분, unset: 결제일도 청구서도 없는 카드 수, loose: 카드에 안 붙은 최근 청구서 알림 수}"""
    today = today or date.today()
    with _db() as conn:
        banks = _banks(conn, user['id'])
        all_cards = cards._cards(conn, user['id'])
        notices = [dict(r) for r in conn.execute("SELECT * FROM card_bill_notices WHERE user_id = ? ORDER BY id", (user['id'],))]
        manual = {(r['card_id'], r['month']): {'amount': r['amount'], 'set_at': r['set_at']}
                  for r in conn.execute("""SELECT m.* FROM card_bill_manual m JOIN cards c ON c.id = m.card_id WHERE c.user_id = ?""", (user['id'],))}
    by_card = {c['id']: [] for c in all_cards}
    loose = 0
    since = date.fromordinal(today.toordinal() - 45).isoformat()
    for n in notices:
        cid = _notice_card(all_cards, n)
        if cid:
            by_card[cid].append(n)
        elif (n['created_at'] or '') >= since:
            loose += 1
    out, unset = [], 0
    for c in all_cards:
        b = bill_of(c, by_card[c['id']], manual, today)
        if not b:
            unset += 1
            continue
        out.append({'card': c['id'], 'name': c['name'], 'color': c['color'],
                    'bank_id': c['bank_id'] if any(x['id'] == c['bank_id'] for x in banks) else None, **b})
    return {'banks': banks, 'bills': out, 'unset': unset, 'loose': loose}


# ==========================================
# 고치기
# ==========================================
def _bank_values(b):
    name = _text(b.get('name'), BANK_NAME_MAX, '통장 이름')
    if not name:
        raise CardError('통장 이름을 넣어 주세요.')
    color = b.get('color') or BANK_COLORS[0]
    if not isinstance(color, str) or not cards.COLOR_RE.fullmatch(color):
        raise CardError('색이 올바르지 않아요.')
    return name, color


def _own_bank(conn, user, bank_id):
    if type(bank_id) is not int or not conn.execute("SELECT 1 FROM card_banks WHERE id = ? AND user_id = ?", (bank_id, user['id'])).fetchone():
        raise CardError('없는 통장이에요.')


def add_bank(user, b):
    with _db() as conn, conn:
        n = conn.execute("SELECT COUNT(*) FROM card_banks WHERE user_id = ?", (user['id'],)).fetchone()[0]
        if n >= BANKS_MAX:
            raise CardError(f'통장은 {BANKS_MAX}개까지예요.')
        if not b.get('color'):
            b = {**b, 'color': BANK_COLORS[n % len(BANK_COLORS)]}
        name, color = _bank_values(b)
        if conn.execute("SELECT 1 FROM card_banks WHERE user_id = ? AND name = ?", (user['id'], name)).fetchone():
            raise CardError('같은 이름의 통장이 있어요.')
        pos = conn.execute("SELECT COALESCE(MAX(position), -1) + 1 FROM card_banks WHERE user_id = ?", (user['id'],)).fetchone()[0]
        return conn.execute("INSERT INTO card_banks(user_id, name, color, position, created_at) VALUES(?, ?, ?, ?, ?)",
                            (user['id'], name, color, pos, _now())).lastrowid


def edit_bank(user, bank_id, b):
    name, color = _bank_values(b)
    with _db() as conn, conn:
        _own_bank(conn, user, bank_id)
        if conn.execute("SELECT 1 FROM card_banks WHERE user_id = ? AND name = ? AND id != ?", (user['id'], name, bank_id)).fetchone():
            raise CardError('같은 이름의 통장이 있어요.')
        conn.execute("UPDATE card_banks SET name = ?, color = ? WHERE id = ?", (name, color, bank_id))


def delete_bank(user, bank_id):
    with _db() as conn, conn:
        _own_bank(conn, user, bank_id)
        conn.execute("UPDATE cards SET bank_id = NULL WHERE user_id = ? AND bank_id = ?", (user['id'], bank_id))
        conn.execute("DELETE FROM card_banks WHERE id = ?", (bank_id,))


def set_bill_manual(user, card_id, month, amount):
    """그 카드의 month(결제 달) 청구 금액 직접 넣기 (None이면 지우고 청구서 알림대로)"""
    if not isinstance(month, str) or not MONTH_RE.fullmatch(month):
        raise CardError('달이 올바르지 않아요.')
    if amount is not None:
        _amount(amount, '청구 금액')
    with _db() as conn, conn:
        cards._own_card(conn, user, card_id)
        if amount is None:
            conn.execute("DELETE FROM card_bill_manual WHERE card_id = ? AND month = ?", (card_id, month))
        else:
            conn.execute("""INSERT INTO card_bill_manual(card_id, month, amount, set_at) VALUES(?, ?, ?, ?)
                            ON CONFLICT(card_id, month) DO UPDATE SET amount = excluded.amount, set_at = excluded.set_at""",
                         (card_id, month, amount, _now()))


# ==========================================
# 지난 알림에서 청구서 고르기
# ==========================================
def _first_amount(text):
    from ledger_parse import AMOUNT_RE
    m = AMOUNT_RE.search(text or '')
    return int(m.group(1).replace(',', '')) if m else 0


def _bill_like(text):
    from ledger_parse import BILL_WORDS
    return any(w in (text or '') for w in BILL_WORDS)


def _pick_rows(conn, user_id, since):
    """고를 수 있는 지난 알림 [(kind, ref, raw, source, card, at)] — 같은 글은 한 번 (최근 것)"""
    rows = []
    for r in conn.execute("SELECT id, raw, source, created_at FROM ledger_unread WHERE user_id = ? AND created_at >= ?", (user_id, since)):
        rows.append(('unread', r['id'], r['raw'], r['source'], '', r['created_at']))
    for r in conn.execute("SELECT id, raw, source, card, created_at FROM card_payments WHERE user_id = ? AND created_at >= ? AND raw != ''", (user_id, since)):
        rows.append(('pay', r['id'], r['raw'], r['source'], r['card'], r['created_at']))
    for r in conn.execute("SELECT id, raw, source, card, created_at FROM card_bill_notices WHERE user_id = ? AND picked = 0 AND created_at >= ?",
                          (user_id, since)):
        rows.append(('bill', r['id'], r['raw'], r['source'], r['card'], r['created_at']))
    seen, out = set(), []
    for row in sorted(rows, key=lambda x: x[5] or '', reverse=True):
        if row[2] in seen:
            continue
        seen.add(row[2])
        out.append(row)
    return out


def _own_bill_card(conn, user, card_id):
    cards._own_card(conn, user, card_id)
    return next(c for c in cards._cards(conn, user['id']) if c['id'] == card_id)


def candidates(user, card_id, everything=False, today=None):
    """그 카드의 이번 결제분으로 고를 지난 알림: {bill: 이번 결제분, items: [{kind, ref, text, source, at, amount, bill_like}]}.
    everything이 아니면 그 카드 이름이 든 알림만. 청구서 같은 글이 먼저, 그다음 최근 순"""
    from ledger_parse import parse_bill
    today = today or date.today()
    since = date.fromordinal(today.toordinal() - PICK_DAYS).isoformat()
    with _db() as conn:
        card = _own_bill_card(conn, user, card_id)
        all_cards = cards._cards(conn, user['id'])
        rows = _pick_rows(conn, user['id'], since)
    target = state(user, today)
    bill = next((b for b in target['bills'] if b['card'] == card_id), None)
    items = []
    for kind, ref, raw, source, card_name, at in rows:
        if not everything and match_card([card], {'assigned': None, 'card': card_name, 'source': source, 'raw': raw}) != card_id:
            continue
        b = parse_bill(raw, card_hint=card['name'])
        items.append({'kind': kind, 'ref': ref, 'text': raw[:300], 'source': source, 'at': at,
                      'amount': b['amount'] if b else _first_amount(raw), 'bill_like': bool(b) or _bill_like(raw)})
    items.sort(key=lambda x: (x['bill_like'], x['at'] or ''), reverse=True)
    return {'bill': bill, 'items': items[:PICK_MAX], 'all': bool(everything), 'others': len(all_cards) > 1}


def pick(user, card_id, kind, ref, amount=None, today=None):
    """고른 지난 알림을 그 카드의 이번 결제분 청구서로. amount가 있으면 그 금액 (글에서 읽은 금액 대신)"""
    from ledger_parse import parse_bill
    today = today or date.today()
    table = {'unread': 'ledger_unread', 'pay': 'card_payments', 'bill': 'card_bill_notices'}.get(kind)
    if not table or type(ref) is not int:
        raise CardError('잘못된 요청입니다.')
    if amount is not None:
        _amount(amount, '청구 금액')
    with _db() as conn, conn:
        card = _own_bill_card(conn, user, card_id)
        row = conn.execute(f"SELECT * FROM {table} WHERE id = ? AND user_id = ?", (ref, user['id'])).fetchone()
        if not row:
            raise CardError('없는 알림이에요. 다시 열어 주세요.')
        raw = row['raw']
        b = parse_bill(raw, card_hint=card['name'])
        value = amount if amount is not None else (b['amount'] if b else _first_amount(raw))
        if not value:
            raise CardError('이 알림에서 금액을 못 읽었어요. 금액을 넣어 주세요.')
        all_cards = cards._cards(conn, user['id'])
        notices = [dict(r) for r in conn.execute("SELECT * FROM card_bill_notices WHERE user_id = ?", (user['id'],))]
        mine = [n for n in notices if _notice_card(all_cards, n) == card_id]
        target = bill_of(card, mine, {}, today)
        if not target:
            raise CardError('결제일을 먼저 정해 주세요.')
        # 그 결제분에 고른 것은 하나만
        for n in mine:
            if n['picked'] and notice_month(card, n) == target['month']:
                conn.execute("DELETE FROM card_bill_notices WHERE id = ?", (n['id'],))
        conn.execute("""INSERT INTO card_bill_notices(user_id, amount, card, source, raw, pay_on, created_at, card_id, picked)
                        VALUES(?, ?, ?, ?, ?, ?, ?, ?, 1)""",
                     (user['id'], value, (b and b['card']) or (row['card'] if 'card' in row.keys() else ''), row['source'] or '', raw[:500],
                      target['pay_date'], row['created_at'] or _now(), card_id))
    return {'amount': value, 'month': target['month']}


def unpick(user, card_id, today=None):
    """그 카드의 이번 결제분에 고른 청구서를 지움 (원래 알림은 그대로)"""
    today = today or date.today()
    with _db() as conn, conn:
        card = _own_bill_card(conn, user, card_id)
        all_cards = cards._cards(conn, user['id'])
        notices = [dict(r) for r in conn.execute("SELECT * FROM card_bill_notices WHERE user_id = ?", (user['id'],))]
        mine = [n for n in notices if _notice_card(all_cards, n) == card_id]
        target = bill_of(card, mine, {}, today)
        for n in mine:
            if target and n['picked'] and notice_month(card, n) == target['month']:
                conn.execute("DELETE FROM card_bill_notices WHERE id = ?", (n['id'],))
