"""통장별 카드값 (/cards/ 맨 위 '다음에 빠질 카드값' 상자): 카드마다 결제 통장·결제일·이용 기간을 정하면
휴대폰이 읽은 카드 결제 알림(card_payments)으로 다음 결제일에 빠질 카드값을 어림하고 통장별로 모음.
표는 storage.py 스키마(card_banks · card_bill_manual · cards.bank_id/pay_day/bill_start/bill_lag).

- 통장 (card_banks): 사람마다 이름·색만 (계좌 번호·잔액은 두지 않음). 지우면 그 통장을 고른 카드는 '통장 안 정함'
- 결제일 (pay_day, 0이면 안 셈): 그 달에 그날이 없으면 말일
- 이용 기간: 결제 달보다 bill_lag달(1 전달 · 2 전전달) 앞의 bill_start일부터 한 달 [시작, 다음 시작).
  bill_start가 0이면 결제일로 어림 (default_cycle): 결제일 14일 이후는 전달 (결제일−13)일부터, 그 앞은 전전달 (결제일+17)일부터
  (결제일 14일 → 전달 1일~말일, 1일 → 전전달 18일~전달 17일). 카드사마다 달라서 명세서와 다르면 카드 설정에서 고침
- 금액 = 그 기간 결제 합 (취소는 뺌, 실적에서 뺀 결제·가계부에서 버린 결제도 카드값이라 셈) − 그 기간 카드사 할인 알림
  + 지난 할부의 이번 달 몫. 할부는 알림 글의 개월(ledger_parse.installment_months)로 나눠 첫 결제 달부터 달마다 한 몫 (나머지는 첫 달)
- 명세서 금액 맞추기 (card_bill_manual, 카드·결제 달마다): 넣으면 알림으로 센 금액 대신 그 금액
- 보이는 결제 달: 오늘이 결제일을 지났으면 다음 달, 아니면 이번 달 (결제일 당일은 그날)
"""
import calendar
import re
from datetime import date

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


def _months_between(a, b):
    """a달에서 b달까지 몇 달 (YYYY-MM)"""
    return (int(b[:4]) - int(a[:4])) * 12 + int(b[5:7]) - int(a[5:7])


def default_cycle(pay_day):
    """결제일로 어림한 이용 기간 (시작일, 몇 달 전부터)"""
    if pay_day >= 14:
        return pay_day - 13, 1
    return pay_day + 17, 2


def cycle(card):
    """(시작일, 몇 달 전부터, 어림인지)"""
    if card['bill_start']:
        return card['bill_start'], card['bill_lag'], False
    s, lag = default_cycle(card['pay_day'])
    return s, lag, True


def bill_range(card, ym):
    """ym달 결제분의 이용 기간 [start, end) (date)"""
    s, lag, _ = cycle(card)
    first = _shift_month(ym, -lag)
    return _day(first, s), _day(_shift_month(first, 1), s)


def bill_month_of(card, day):
    """그날 쓴 결제가 처음 청구되는 결제 달"""
    _, lag, _ = cycle(card)
    ym = _shift_month(day.strftime('%Y-%m'), lag)
    start, end = bill_range(card, ym)
    if day < start:
        return _shift_month(ym, -1)
    if day >= end:
        return _shift_month(ym, 1)
    return ym


def pay_date(card, ym):
    return _day(ym, card['pay_day'])


def next_month(card, today):
    """오늘 보일 결제 달: 결제일이 지났으면 다음 달"""
    ym = today.strftime('%Y-%m')
    return ym if today <= pay_date(card, ym) else _shift_month(ym, 1)


def _months(p):
    from ledger_parse import installment_months
    return installment_months(p['raw'])


def bill(card, pays, ym, manual=None, today=None):
    """그 카드의 ym달 결제분: 금액과 내역. pays는 이 카드에 붙은 결제 (card_payments 행)"""
    start, end = bill_range(card, ym)
    s, e = start.isoformat(), end.isoformat()
    lump = inst = count = inst_count = 0
    for p in pays:
        try:
            first = bill_month_of(card, date.fromisoformat(p['used_on']))
        except ValueError:
            continue
        n, k = _months(p), _months_between(first, ym)
        if not 0 <= k < n:
            continue
        amount = p['amount'] // n + (p['amount'] % n if k == 0 else 0)
        amount = -amount if p['is_cancel'] else amount
        if n == 1:
            lump += amount
            count += 1
        else:
            inst += amount
            inst_count += 1
            if k == 0:
                count += 1
    # 그 기간에 온 카드사 할인 알림 (결제일 할인·청구 할인): 카드값에서 뺌
    disc = sum(n['amount'] for n in card.get('notices', []) if s <= (n['used_on'] or '') < e)
    est = lump + inst - disc
    today = today or date.today()
    return {'month': ym, 'pay_date': pay_date(card, ym).isoformat(), 'start': s, 'end': (date.fromordinal(end.toordinal() - 1)).isoformat(),
            'lump': lump, 'installments': inst, 'installment_count': inst_count, 'discount': disc, 'count': count,
            'estimate': est, 'manual': manual['amount'] if manual else None,
            'amount': manual['amount'] if manual else est, 'open': today < end}


def _banks(conn, user_id):
    return [dict(r) for r in conn.execute("SELECT id, name, color FROM card_banks WHERE user_id = ? ORDER BY position, id", (user_id,))]


def state(user, today=None):
    """{banks, bills: 결제일을 정한 카드마다 다음 결제분, unset: 결제일을 안 정한 카드 수}"""
    today = today or date.today()
    with _db() as conn:
        banks = _banks(conn, user['id'])
        all_cards = cards._cards(conn, user['id'])
        pays = cards._pays(conn, user['id'])
        manual = {}
        for r in conn.execute("""SELECT m.* FROM card_bill_manual m JOIN cards c ON c.id = m.card_id WHERE c.user_id = ?""", (user['id'],)):
            manual[(r['card_id'], r['month'])] = {'amount': r['amount'], 'set_at': r['set_at']}
    by_card = {c['id']: [] for c in all_cards}
    for p in pays:
        cid = match_card(all_cards, p)
        if cid:
            by_card[cid].append(p)
    out = []
    for c in all_cards:
        if not c['pay_day']:
            continue
        ym = next_month(c, today)
        s, lag, auto = cycle(c)
        out.append({'card': c['id'], 'name': c['name'], 'color': c['color'],
                    'bank_id': c['bank_id'] if any(b['id'] == c['bank_id'] for b in banks) else None,
                    'bill_start': s, 'bill_lag': lag, 'bill_auto': auto,
                    **bill(c, by_card[c['id']], ym, manual.get((c['id'], ym)), today)})
    return {'banks': banks, 'bills': out, 'unset': sum(1 for c in all_cards if not c['pay_day'])}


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
    """그 카드의 month(결제 달) 명세서 청구 금액 (None이면 지우고 알림대로)"""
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
