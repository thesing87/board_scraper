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
    latest = max(mine, key=lambda n: (n['created_at'] or '', n['id'])) if mine else None
    day = latest['pay_on'] if latest and latest['pay_on'] else (pay_date(card, ym).isoformat() if card['pay_day'] else ahead[0])
    man = manual.get((card['id'], ym))
    return {'month': ym, 'pay_date': day,
            'notice': {'amount': latest['amount'], 'at': latest['created_at']} if latest else None,
            'manual': man['amount'] if man else None,
            'amount': man['amount'] if man else latest['amount'] if latest else None}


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
        cid = match_card(all_cards, {'assigned': None, 'card': n['card'], 'source': n['source'], 'raw': n['raw']})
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
