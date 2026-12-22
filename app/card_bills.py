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
- 청구서 알림 규칙 (card_bill_rules, 카드 설정 > 청구서 알림 알아보기): 진짜 알림에서 고른 낱말이 모두 든 알림을 청구서로
  (띄어쓰기·대소문자 무시, 낱말이 많은 규칙이 먼저). 금액은 고른 'N원' 자리, 카드는 고른 카드 또는 알림 속 카드 이름.
  내 규칙이 기본 낱말(ledger_parse.parse_bill)보다 먼저이고, 기본 낱말은 끌 수 있음 (card_bill_prefs.builtin).
  저장하면 지난 PICK_DAYS일의 못 읽은 알림 중 맞는 것을 청구서 알림으로 옮김 (결제로 읽은 알림은 그대로)
- cards.bill_start·bill_lag (예전 '이용 기간')는 남아 있지만 쓰지 않음
"""
import calendar
import json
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
    """{banks, bills: 카드마다 다음 결제분, unset: 결제일도 청구서도 없는 카드 수, loose: 카드에 안 붙은 최근 청구서 알림 수,
    builtin: 기본 낱말로도 알아보는지, rules: 내 청구서 알림 규칙}"""
    today = today or date.today()
    with _db() as conn:
        banks = _banks(conn, user['id'])
        all_cards = cards._cards(conn, user['id'])
        notices = [dict(r) for r in conn.execute("SELECT * FROM card_bill_notices WHERE user_id = ? ORDER BY id", (user['id'],))]
        manual = {(r['card_id'], r['month']): {'amount': r['amount'], 'set_at': r['set_at']}
                  for r in conn.execute("""SELECT m.* FROM card_bill_manual m JOIN cards c ON c.id = m.card_id WHERE c.user_id = ?""", (user['id'],))}
        rule_list = {'builtin': builtin_on(conn, user['id']), 'rules': [_rule_out(r, all_cards) for r in _rules(conn, user['id'])]}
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
    return {'banks': banks, 'bills': out, 'unset': unset, 'loose': loose, **rule_list}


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
        my_rules = _rules(conn, user['id'])
    target = state(user, today)
    bill = next((b for b in target['bills'] if b['card'] == card_id), None)
    items = []
    for kind, ref, raw, source, card_name, at in rows:
        if not everything and match_card([card], {'assigned': None, 'card': card_name, 'source': source, 'raw': raw}) != card_id:
            continue
        rule = rule_hit(my_rules, raw)
        b = (rule and bill_by_rule(rule, raw, card['name'])) or parse_bill(raw, card_hint=card['name'])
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


# ==========================================
# 청구서 알림 규칙 (카드 설정 > 청구서 알림 알아보기): 고른 낱말이 모두 든 알림을 청구서로
# ==========================================
RULES_MAX = 30
RULE_WORDS_MAX = 8
RULE_WORD_MAX = 30
RULE_SAMPLE_MAX = 500
RULE_TEST_SHOW = 5


def _norm(text):
    """띄어쓰기 무시·대소문자 무시 (가계부 보내기 규칙 ledger._send_norm과 같음)"""
    return ''.join(str(text or '').split()).casefold()


def _rules(conn, user_id):
    out = []
    for r in conn.execute("SELECT * FROM card_bill_rules WHERE user_id = ? ORDER BY id", (user_id,)):
        d = dict(r)
        try:
            d['words'] = [w for w in json.loads(d['words'] or '[]') if isinstance(w, str)]
        except ValueError:
            d['words'] = []
        out.append(d)
    return out


def builtin_on(conn, user_id):
    r = conn.execute("SELECT builtin FROM card_bill_prefs WHERE user_id = ?", (user_id,)).fetchone()
    return bool(r['builtin']) if r else True


def rule_hit(rules, text):
    """이 글에 맞는 규칙 (고른 낱말이 모두 들어 있음): 낱말이 많은 규칙이 먼저, 같으면 나중에 만든 것. 없으면 None"""
    norm = _norm(text)
    hits = [r for r in rules if r['words'] and all(_norm(w) and _norm(w) in norm for w in r['words'])]
    return max(hits, key=lambda r: (len(r['words']), r['id'])) if hits else None


def _nth_amount(text, nth):
    from ledger_parse import AMOUNT_RE
    found = list(AMOUNT_RE.finditer(text or ''))
    return int(found[nth - 1].group(1).replace(',', '')) if 0 < nth <= len(found) else 0


def bill_by_rule(rule, text, card_hint='', now=None):
    """규칙에 맞은 글 → {amount, card, pay_on, card_id} (금액을 못 읽으면 None). 카드 이름은 없어도 됨 (고른 사람이 청구서라고 정했으니)"""
    from ledger_parse import AMOUNT_RE, BILL_LABEL_RE, _bill_day, _card, _clean_text
    now = now or datetime.now()
    text = _clean_text(text)
    amount = _nth_amount(text, rule['amount_nth'])
    if not amount:
        m = BILL_LABEL_RE.search(text) or AMOUNT_RE.search(text)
        amount = int(m.group(1).replace(',', '')) if m else 0
    if amount <= 0:
        return None
    return {'amount': amount, 'card': _card(text) or card_hint, 'pay_on': _bill_day(text, now), 'card_id': rule['card_id']}


def detect(conn, user_id, text, card_hint='', now=None):
    """받은 알림이 청구서인지: (청구서 {amount, card, pay_on, card_id}, 맞은 규칙) — 내 규칙 먼저, 그다음 기본 낱말 (꺼 두지 않았으면).
    청구서가 아니면 (None, None)"""
    from ledger_parse import parse_bill
    rule = rule_hit(_rules(conn, user_id), text)
    if rule:
        b = bill_by_rule(rule, text, card_hint, now)
        if b:
            return b, rule
    if builtin_on(conn, user_id):
        b = parse_bill(text, now, card_hint)
        if b:
            return {**b, 'card_id': None}, None
    return None, None


def _rule_out(r, all_cards):
    card = next((c for c in all_cards if c['id'] == r['card_id']), None)
    return {'id': r['id'], 'words': r['words'], 'amount_nth': r['amount_nth'], 'card_id': card['id'] if card else None,
            'card_name': card['name'] if card else None, 'sample': r['sample'], 'hits': r['hits'], 'last_hit': r['last_hit']}


def rules(user):
    """{builtin, rules: [{id, words, amount_nth, card_id, card_name, sample, hits, last_hit}]}"""
    with _db() as conn:
        all_cards = cards._cards(conn, user['id'])
        return {'builtin': builtin_on(conn, user['id']), 'rules': [_rule_out(r, all_cards) for r in _rules(conn, user['id'])]}


def _rule_values(conn, user, b):
    words = b.get('words')
    if not isinstance(words, list) or not words:
        raise CardError('알아볼 낱말을 하나 이상 골라 주세요.')
    if len(words) > RULE_WORDS_MAX:
        raise CardError(f'낱말은 {RULE_WORDS_MAX}개까지 고를 수 있어요.')
    clean = []
    for w in words:
        if not isinstance(w, str) or not w.strip() or len(w) > RULE_WORD_MAX:
            raise CardError('낱말이 올바르지 않아요.')
        w = ' '.join(w.split())
        if _norm(w) not in (_norm(x) for x in clean):
            clean.append(w)
    nth = b.get('amount_nth', 0)
    if type(nth) is not int or not 0 <= nth <= 20:
        raise CardError('금액 자리가 올바르지 않아요.')
    card_id = b.get('card_id')
    if card_id is not None:
        cards._own_card(conn, user, card_id)
    sample = b.get('sample') or ''
    if not isinstance(sample, str):
        raise CardError('본보기 알림이 올바르지 않아요.')
    return clean, nth, card_id, sample[:RULE_SAMPLE_MAX]


def _past(conn, user_id, since):
    """규칙을 맞춰 볼 지난 알림 (고르기와 같은 곳·같은 기간): [(kind, ref, raw, source, card, at)]"""
    return _pick_rows(conn, user_id, since)


def test_rule(user, b, today=None):
    """규칙을 저장하기 전에: 최근 PICK_DAYS일 알림 중 몇 개가 맞는지
    {total, hits, pay_hits: 그중 결제로 읽은 알림 수 (저장하면 이런 결제 알림도 청구서가 됨), samples: [{text, at, amount}]}"""
    today = today or date.today()
    since = date.fromordinal(today.toordinal() - PICK_DAYS).isoformat()
    with _db() as conn:
        words, nth, card_id, _ = _rule_values(conn, user, {**b, 'sample': ''})
        rows = _past(conn, user['id'], since)
    rule = {'id': 0, 'words': words, 'amount_nth': nth, 'card_id': card_id}
    hits = [row for row in rows if rule_hit([rule], row[2])]
    samples = []
    for kind, ref, raw, source, card, at in hits[:RULE_TEST_SHOW]:
        got = bill_by_rule(rule, raw)
        samples.append({'text': raw[:200], 'at': at, 'amount': got['amount'] if got else 0})
    return {'total': len(rows), 'hits': len(hits), 'pay_hits': sum(1 for row in hits if row[0] == 'pay'), 'samples': samples}


def rule_samples(user, today=None):
    """규칙을 만들 본보기로 고를 최근 PICK_DAYS일 알림 {items: [{text, source, at, bill_like}]}: 청구서 같은 글이 먼저"""
    from ledger_parse import parse_bill
    today = today or date.today()
    since = date.fromordinal(today.toordinal() - PICK_DAYS).isoformat()
    with _db() as conn:
        rows = _pick_rows(conn, user['id'], since)
        my_rules = _rules(conn, user['id'])
    items = [{'text': raw[:RULE_SAMPLE_MAX], 'source': source, 'at': at,
              'bill_like': bool(rule_hit(my_rules, raw) or parse_bill(raw, card_hint=card or source or '-') or _bill_like(raw))}
             for kind, ref, raw, source, card, at in rows]
    items.sort(key=lambda x: (x['bill_like'], x['at'] or ''), reverse=True)
    return {'items': items[:PICK_MAX]}


def _apply_past(conn, user_id, rule, since):
    """지난 PICK_DAYS일의 못 읽은 알림(ledger_unread) 중 이 규칙에 맞는 것을 청구서 알림으로 옮김 → 옮긴 수.
    결제로 읽은 알림(가계부 대기함·카드 결제)은 그대로 둠"""
    moved = 0
    for r in conn.execute("SELECT * FROM ledger_unread WHERE user_id = ? AND created_at >= ?", (user_id, since)).fetchall():
        if not rule_hit([rule], r['raw']):
            continue
        received = _received(dict(r))
        b = bill_by_rule(rule, r['raw'], _card_hint(r['source']), datetime.combine(received, datetime.min.time()))
        if not b:
            continue
        if not conn.execute("SELECT 1 FROM card_bill_notices WHERE user_id = ? AND raw = ? AND picked = 0", (user_id, r['raw'])).fetchone():
            conn.execute("""INSERT INTO card_bill_notices(user_id, amount, card, source, raw, pay_on, created_at, card_id, picked)
                            VALUES(?, ?, ?, ?, ?, ?, ?, ?, 0)""",
                         (user_id, b['amount'], b['card'], r['source'] or '', r['raw'][:500],
                          b['pay_on'], r['created_at'], b['card_id']))
            moved += 1
        conn.execute("DELETE FROM ledger_unread WHERE id = ?", (r['id'],))
    return moved


def _card_hint(source):
    import ledger
    return ledger._card_of_source(source or '')


def save_rule(user, rule_id, b, today=None):
    """규칙 더하기(rule_id None)·고치기 → {id, moved: 지난 알림 중 청구서로 옮긴 수}"""
    today = today or date.today()
    since = date.fromordinal(today.toordinal() - PICK_DAYS).isoformat()
    with _db() as conn, conn:
        words, nth, card_id, sample = _rule_values(conn, user, b)
        if rule_id is None:
            if conn.execute("SELECT COUNT(*) FROM card_bill_rules WHERE user_id = ?", (user['id'],)).fetchone()[0] >= RULES_MAX:
                raise CardError(f'규칙은 {RULES_MAX}개까지예요.')
            rule_id = conn.execute("""INSERT INTO card_bill_rules(user_id, words, amount_nth, card_id, sample, created_at)
                                      VALUES(?, ?, ?, ?, ?, ?)""",
                                   (user['id'], json.dumps(words, ensure_ascii=False), nth, card_id, sample, _now())).lastrowid
        else:
            if type(rule_id) is not int or not conn.execute("SELECT 1 FROM card_bill_rules WHERE id = ? AND user_id = ?",
                                                            (rule_id, user['id'])).fetchone():
                raise CardError('없는 규칙이에요.')
            conn.execute("UPDATE card_bill_rules SET words = ?, amount_nth = ?, card_id = ?, sample = ? WHERE id = ?",
                         (json.dumps(words, ensure_ascii=False), nth, card_id, sample or
                          conn.execute("SELECT sample FROM card_bill_rules WHERE id = ?", (rule_id,)).fetchone()[0], rule_id))
        moved = _apply_past(conn, user['id'], {'id': rule_id, 'words': words, 'amount_nth': nth, 'card_id': card_id}, since)
    return {'id': rule_id, 'moved': moved}


def delete_rule(user, rule_id):
    with _db() as conn, conn:
        if type(rule_id) is not int or not conn.execute("SELECT 1 FROM card_bill_rules WHERE id = ? AND user_id = ?",
                                                        (rule_id, user['id'])).fetchone():
            raise CardError('없는 규칙이에요.')
        conn.execute("DELETE FROM card_bill_rules WHERE id = ?", (rule_id,))


def set_builtin(user, on):
    if not isinstance(on, bool):
        raise CardError('잘못된 요청입니다.')
    with _db() as conn, conn:
        conn.execute("""INSERT INTO card_bill_prefs(user_id, builtin) VALUES(?, ?)
                        ON CONFLICT(user_id) DO UPDATE SET builtin = excluded.builtin""", (user['id'], int(on)))
