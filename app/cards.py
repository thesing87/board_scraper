"""카드 실적 (/cards/, YeYe홈 앱의 '카드' 탭): 휴대폰이 읽은 카드 결제 알림으로 카드마다 그 달 쓴 금액과 실적을 셈.
표는 storage.py 스키마(cards·card_payments·card_settings)에 있고 같은 DB 파일을 씀.

- 사람마다 따로: 가계부 계정마다 카드 목록·실적·설정이 따로이고, 내 휴대폰에서 읽은 결제만 내 카드에 셈 (관리자도 남의 것은 못 봄)
- 결제는 가계부 확인 대기함에 들어오는 알림 (ledger_inbox)을 card_payments에 옮겨 둠 (sync_user). 확정해서 대기함에서 지워져도 남고,
  가계부에서 버려도(discarded) 실적에는 그대로 셈 (가족카드처럼 내 소비가 아니어도 카드 실적에는 듦, 빼려면 결제마다 excluded).
  같은 결제로 묶인 알림은 대표 알림 하나
- 카드에 붙이기: 카드마다 '알림에서 이 카드로 볼 이름'(aliases). 먼저 알림의 카드 이름·보낸 곳에서, 없으면 알림 글 전체에서 찾고,
  카드 순서대로 처음 맞는 카드. 결제마다 직접 다른 카드로 옮기거나(assigned, 0이면 카드 없음) 실적에서 빼거나 넣을 수 있음(excluded)
- 실적 기간: 매달 start_day일부터 한 달. basis 'prev'(전월 실적: 이번 기간 실적이 다음 달 혜택) · 'this'(이번 달 실적)
- 실적 목표: 한 카드에 실적 구간 tiers [{amount, note}]와 혜택 benefits [{name, icon, min, shops, rate, fixed, limit}]를 함께 둠.
  목표 금액은 구간 금액과 혜택마다 필요한 실적을 모두 모은 것 (예전 mode 'amount'·'benefit' 칸은 남아 있지만 쓰지 않음)
- 혜택의 할인 가게: 가게 이름에 든 글자(shops) 또는 모든 가게(all). 직접 뺀 결제·실적에서 뺄 가게 결제는 어느 혜택이든 할인도 안 셈
  (그 결제에 온 카드사 할인 알림도, perf_dropped·counted_notices). 다만 뺄 가게가 할인 가게 혜택의 가게와 겹치면 그 혜택 할인은 셈
  ('혜택 가게는 실적에서 빼기'를 뺄 가게로 적어 둔 카드), '할인받은 결제 빼기'로 빠진 결제도 그대로 할인을 셈
- 혜택의 최소 결제금액 (min_pay, 0이면 없음): 결제 한 번이 이보다 적으면 그 혜택의 할인으로 세지 않음 (어림·월 한도·
  '할인받은 결제 빼기' 모두). 카드사 할인 알림이 온 결제는 실제로 받은 할인이라 그대로 셈. 결제 목록에는 below_min.
  저장값이 아니라 볼 때마다 결제 기록으로 다시 세므로 조건을 바꾸면 지난 기간도 바로 다시 계산됨
- 단계가 나뉜 혜택 (할인 대상이 같거나 숫자를 뺀 이름이 같은 혜택, _benefit_groups): 채운 단계 중 필요한 실적이 가장 높은 것만
  shown (못 채웠으면 가장 낮은 것, 못 채워도 세는 카드는 맨 위). 할인 가게를 비운 단계는 같은 묶음의 것을 씀
- 전월 실적을 못 채워도 혜택 세기 (count_always, 전월 실적 카드만): 지난 기간 실적과 상관없이 이번 기간 할인·남은 한도를 셈
- 실적 = 결제 합 − 취소(minus_cancel) − 실적에서 뺄 가게(excludes)·혜택 가게와 할인 알림이 온 결제(skip_benefit, '할인받은 결제 빼기')
  − 실적에서 뺄 묶음(exclude_words)이 든 결제. 뺄 묶음은 가게 이름이 아니라 결제 알림 글 전체(raw)에서 찾고 (띄어쓰기·대소문자 무시)
  가계부 알림 형식처럼 낱말 묶음: '…'(GAP)으로 나뉜 덩어리가 알림 글에 차례대로 모두 있어야 맞음 ('해외 승인 … AMAZON.COM')
  뺄 가게처럼 할인도 세지 않음 (혜택 가게와 겹쳐도). 결제마다 직접 넣거나 뺀 것(excluded)이 먼저
  다만 할인 가게를 정한 혜택의 월 한도를 그 결제 전에 이미 다 채웠으면 (할인을 못 받는 결제라) 실적으로 셈 (_over_limit_ids)
- 한도를 다 쓴 뒤 할인율 (after_rate, 받은 할인 한도 혜택만): 삼성카드처럼 3%로 한도를 다 쓰면 같은 가게에서 1%로 한도 없이 계속
  할인. 받은 할인이 결제금액의 한도 뒤 할인율에 더 가까운 알림(1%)이 오면 앱이 센 한도가 남아 있어도 카드사 기준으로 한도를 다 쓴
  것으로 봄 (after_notice: 그 결제부터 한도 뒤, 그 할인은 한도 뒤 할인). 한도 뒤 결제는 할인 알림이 와도 실적으로 세고, 그 할인은 한도와 따로 after_discount (합계·홈·할인 받음 알림에 듦).
  알림이 안 온 한도 뒤 결제는 그 할인율로 어림
- 혜택 월 한도의 기준 (limit_by): 'discount'(받은 할인, 처음 값) · 'spend'(이용금액, 스타벅스처럼 '이용금액 3만 원까지 30%').
  이용금액 한도면 할인 가게 이용금액(취소는 뺌)을 한도까지 쌓아 그 할인율만큼이 할인이고, 직접 넣는 값도 이용금액.
  요약(summary)의 limit는 최대 할인(한도 × 할인율)이라 합계·홈·알림은 그대로, 이용금액은 spend·spend_limit
- 직접 넣은 사용금액 (card_manual, 카드·실적 기간마다): 카드사 앱 금액처럼 '넣은 때까지 쓴 금액'. 그 기간 실적은 넣은 금액 + 넣은 뒤에
  들어온(created_at) 결제의 실적이고, 넣기 전에 들어온 결제는 넣은 금액에 들어 있는 것으로 보고 더하지 않음. 지우면 알림대로
- 직접 넣은 받은 할인 (card_benefit_manual, 카드·실적 기간·혜택 이름마다): 같은 방식으로 넣은 할인 + 넣은 뒤 결제로 어림한 할인 (한도까지)
- 카드사 할인 알림 (card_discounts, 가계부에는 안 들어감): 카드는 결제처럼 aliases로, 혜택은 이용처가 할인 가게에 맞는 혜택 묶음
  (가게를 정한 혜택 먼저, 없으면 모든 가게 혜택)에 붙임. 그 혜택의 받은 할인 = 알림 금액 + 알림이 안 온 결제로 어림한 할인 (한도까지).
  알림과 같은 결제(결제금액이 같고 날짜가 NOTICE_MATCH_DAYS일 안, 결제금액이 없으면 가게 이름)는 어림하지 않아 두 번 세지 않음.
  알림이 하나라도 온 혜택은 고정 할인을 어림하지 않음. 받은 할인 직접 넣기가 있으면 넣은 뒤에 온 알림만 더함.
  알림은 실제로 받은 할인이라 실적이 모자란 혜택에도 셈. 어느 혜택에도 안 맞는 알림은 카드에서 정한 이름(other_label, 비우면
  '그 밖에 받은 할인') 아래 이용처별로 (other_discount · other_groups)
  알림이 오기 전까지는 할인율로 어림하고, 알림이 뒤늦게 오면 그 결제는 알림 금액으로 바뀜. 할인 알림이 한 번이라도 온 카드(notice_card)는
  어림한 결제에 '알림 기다리는 중'(AWAIT_DAYS일 안) · '알림 안 옴' 표시 (pay_awaits). cards.notice_only 칸은 더 쓰지 않음
- 할인 받음 알림: 카드사 할인 알림이 오면 바로 내 휴대폰에 (설정 discount로 끄기. 휴대폰의 '가계부 변경 알림'과 상관없음, to_phones).
  '💸 삼성카드 1,800원 할인 받음 / 스타벅스 6,000원 결제 · 스타벅스 30% / 이번 달 받은 할인 6,300 / 10,000원 · 3,700원 남음'.
  카드 목록의 실적·할인 줄은 카드마다 가장 최근 결제 하나 기준 (payments[].perf·discount·discount_id·est_discount). recent_discount는 3일 안에 온 가장 최근 할인 알림
- 어림 할인 (pay_estimates): 할인 알림이 안 온 결제는 지금 받는 혜택의 할인율·월 한도로 어림해 결제마다 est_discount
  (하나카드처럼 할인 알림이 없는 카드도 목록·카드 화면에 'N원 할인 예상', 주황)
- 실적 마감 알림: 마감 DEADLINE_DAYS일 전부터 DEADLINE_HOUR시 넘어, 다음 실적까지 DEADLINE_LEFT원 이하 남은 카드를 내 휴대폰에
  한 번 (기간마다 카드마다 한 번, card_deadline_sent). 설정 deadline으로 끄기, 휴대폰은 할인 받음 알림과 같음
- 예전 '카드 혜택 한도'(/card/, 삼성카드 메일) 기록은 card_benefits 등에 그대로 두고 더 쓰지 않음
"""
import json
import re
import threading
import time
from datetime import date, datetime, timedelta

from config import log_msg, short_err
from storage import _db, _now

NAME_MAX = 20
ALIAS_MAX = 20
ALIASES_MAX = 8
CARDS_MAX = 20
TIERS_MAX = 8
BENEFITS_MAX = 12
SHOPS_MAX = 12
WORD_MAX = 60              # 실적에서 뺄 묶음 한 묶음의 글자 수
GAP = '…'                  # 실적에서 뺄 묶음 묶음에서 떨어진 낱말 사이 ('해외 … AMAZON.COM')
NOTE_MAX = 80
AMOUNT_MAX = 10 ** 9
RECENT_NAMES_DAYS = 90
COLORS = ('#1D3A8A', '#0F6E56', '#A32D2D', '#534AB7', '#B45309', '#111827', '#D4537E', '#378ADD')
COLOR_RE = re.compile(r'^#[0-9a-fA-F]{6}$')
MONTH_RE = re.compile(r'^\d{4}-\d{2}$')
NOTICE_MATCH_DAYS = 1      # 할인 알림과 결제 알림의 날짜가 이만큼 달라도 같은 결제로
TEST_WORD = '가계부 연결 시험'   # ledger.TEST_NOTICE ('시험 알림 보내기')는 세지 않음
SETTINGS = ('line', 'goal', 'home', 'deadline', 'discount')   # 결제 알림에 실적 한 줄 · 실적 채움 알림 · 홈 카드 · 실적 마감 알림 · 할인 받음 알림
DEADLINE_DAYS = 3          # 마감 며칠 전부터 알릴지 (마지막 날이 0일 전)
DEADLINE_LEFT = 100000     # 다음 실적까지 이만큼 이하 남았을 때만
DEADLINE_HOUR = 9          # 이 시각이 지나면 보냄
DEADLINE_CHECK_SECONDS = 60
DEADLINE_LABEL = '카드 실적 마감 알림'
RECENT_DISCOUNT_DAYS = 3   # 카드 목록에 '받은 할인' 줄을 보일 기간 (알림이 온 때부터)
DISCOUNT_LABEL = '카드 할인 받음 알림'
OTHER_LABEL = '그 밖에 받은 할인'   # 혜택에 안 맞는 할인 알림을 모을 이름 (카드에서 바꿀 수 있음)
AWAIT_DAYS = 2             # 할인 알림이 오는 카드에서 어림한 결제는 이만큼 '알림 기다리는 중', 지나면 '알림 안 옴'


class CardError(ValueError):
    """사용자에게 그대로 보여 줄 거절 이유"""


def _key(s):
    """견줄 글자: 띄어쓰기를 빼고 대소문자 무시"""
    return ''.join(str(s or '').split()).casefold()


def _won(n):
    return f'{n:,}원'


def _short(n):
    """30만 · 1.5만 · 8,000 (구간 표시용)"""
    if n >= 10000 and n % 1000 == 0:
        v = n / 10000
        return f'{v:g}만'
    return f'{n:,}'


# ==========================================
# 대기함 → 카드 결제 옮기기
# ==========================================
def _notice_content(row):
    """알림 글 자체의 {amount, merchant, used_on, time}. 가계부에서 고친 금액·가게·날짜는 카드에 쓰지 않음
    (가게 이름을 바꾸면 혜택 가맹점과 안 맞아 혜택이 빠지던 것). 글을 못 읽으면 줄에 있는 그대로"""
    from ledger_parse import parse
    try:
        now = datetime.strptime(row['created_at'], '%Y-%m-%d %H:%M:%S')
    except (TypeError, ValueError):
        now = None
    parsed = parse(row['raw'], now) if row['raw'] else None
    if not parsed:
        return {'amount': row['amount'], 'merchant': row['merchant'], 'used_on': row['used_on'], 'time': row['used_time'] or ''}
    return {'amount': parsed['amount'], 'merchant': parsed['merchant'] or row['merchant'], 'used_on': parsed['used_on'],
            'time': parsed['time'] or row['used_time'] or ''}


def sync_user(conn, user_id):
    """그 사람의 대기함(대표 알림)을 card_payments에 맞춤. 묶여 대표가 아니게 된 알림의 결제는 지움.
    금액·가게·날짜·시각은 알림 글 그대로 ('이 내용으로' 고른 알림이 있으면 그 글) — 가계부에서 고친 것과 따로.
    대기함에서 확정해 지운 결제는 마지막 내용 그대로 남음 (그래서 확정 전에 불러야 함)"""
    rows = conn.execute("SELECT * FROM ledger_inbox WHERE user_id = ? ORDER BY id", (user_id,)).fetchall()
    kids = {}
    for r in rows:
        if r['merged_into'] is not None:
            kids.setdefault(r['merged_into'], []).append(r)
    for r in rows:
        # 다른 사람이 보내 준 결제는 보낸 사람의 카드 결제 (보낸 사람 쪽은 버린 알림으로 남아 실적에 그대로 셈)
        if r['merged_into'] is not None or r['sent_by'] is not None:
            conn.execute("DELETE FROM card_payments WHERE inbox_id = ?", (r['id'],))
            continue
        group = [r] + kids.get(r['id'], [])
        raw = '\n'.join(g['raw'] for g in group)
        if TEST_WORD in raw:
            continue
        source = ' · '.join(dict.fromkeys(g['source'] for g in group if g['source']))
        own = _notice_content(next((g for g in group if g['id'] == r['based_on']), r))
        conn.execute("""INSERT INTO card_payments(user_id, inbox_id, amount, merchant, card, source, raw, used_on, used_time, is_cancel,
                                                  discarded, created_at)
                        VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(inbox_id) DO UPDATE SET amount = excluded.amount, merchant = excluded.merchant, card = excluded.card,
                            source = excluded.source, raw = excluded.raw, used_on = excluded.used_on, used_time = excluded.used_time,
                            is_cancel = excluded.is_cancel, discarded = excluded.discarded""",
                     (user_id, r['id'], own['amount'], own['merchant'], r['card'], source[:100], raw[:1000], own['used_on'], own['time'],
                      r['is_cancel'], 1 if r['discarded_at'] else 0, r['created_at']))


def sync_all(conn):
    """처음 한 번: 지금 대기함에 있는 결제를 모두 옮김 (그전에 확정한 결제는 대기함에 없어 셀 수 없음)"""
    for r in conn.execute("SELECT DISTINCT user_id FROM ledger_inbox").fetchall():
        sync_user(conn, r['user_id'])


def restore_notice_content(conn):
    """한 번: 가계부에서 고친 금액·가게·날짜가 들어가 있던 카드 결제를 알림 글 그대로 되돌림.
    대기함에 있는 결제는 sync_all로, 확정해 대기함에서 지워진 결제는 남겨 둔 글(묶인 알림 글이 이어 붙음)을 다시 읽어서"""
    sync_all(conn)
    for p in conn.execute("""SELECT * FROM card_payments p WHERE NOT EXISTS(SELECT 1 FROM ledger_inbox i WHERE i.id = p.inbox_id)
                             AND raw != ''""").fetchall():
        own = _notice_content(p)
        conn.execute("UPDATE card_payments SET amount = ?, merchant = ?, used_on = ?, used_time = ? WHERE id = ?",
                     (own['amount'], own['merchant'], own['used_on'], own['time'], p['id']))


def reread_inbox_merchants(conn):
    """한 번: 알림 읽기를 고친 뒤 확인 대기함의 가게 이름을 새로 읽은 이름으로 ('임기범 , 네이버 , 발트페이먼츠' → '발트페이먼츠').
    예전 이름이 새 이름으로 끝날 때(군더더기가 앞에 붙었던 것)와 가족카드 조각('가족1234')일 때만 — 사람이 고친 이름은 그대로"""
    from ledger_parse import parse
    for r in conn.execute("SELECT * FROM ledger_inbox WHERE based_on IS NULL AND raw != ''").fetchall():
        try:
            now = datetime.strptime(r['created_at'], '%Y-%m-%d %H:%M:%S')
        except (TypeError, ValueError):
            now = None
        parsed = parse(r['raw'], now)
        new = parsed and parsed['merchant']
        # 삼성 가족카드의 '가족1234'·'가족카드 1234'처럼 카드 조각이 가게로 읽혔던 것도
        if new and new != r['merchant'] and ((r['merchant'] or '').endswith(new) or re.fullmatch(r'가족\s*(?:카드)?\s*\d*', r['merchant'] or '')):
            conn.execute("UPDATE ledger_inbox SET merchant = ? WHERE id = ?", (new, r['id']))


# ==========================================
# 카드 · 실적 계산
# ==========================================
def _card_dict(r):
    return {'id': r['id'], 'name': r['name'], 'color': r['color'], 'aliases': json.loads(r['aliases'] or '[]'),
            'basis': r['basis'], 'start_day': r['start_day'], 'mode': r['mode'],
            'tiers': json.loads(r['tiers'] or '[]'), 'benefits': json.loads(r['benefits'] or '[]'),
            'excludes': json.loads(r['excludes'] or '[]'), 'exclude_words': json.loads(r['exclude_words'] or '[]'), 'minus_cancel': bool(r['minus_cancel']), 'skip_benefit': bool(r['skip_benefit']),
            'count_always': bool(r['count_always']), 'other_label': r['other_label'] or '',
            # 카드값 결제 (card_bills.py): 결제 통장 · 결제일(0 안 정함) · 이용 기간 시작일(0 결제일로 어림) · 몇 달 전부터
            'bank_id': r['bank_id'], 'pay_day': r['pay_day'] or 0, 'bill_start': r['bill_start'] or 0, 'bill_lag': r['bill_lag'] or 1}


def _cards(conn, user_id):
    cards = [_card_dict(r) for r in conn.execute("SELECT * FROM cards WHERE user_id = ? ORDER BY position, id", (user_id,))]
    manual = {}
    for r in conn.execute("SELECT m.* FROM card_manual m JOIN cards c ON c.id = m.card_id WHERE c.user_id = ?", (user_id,)):
        manual.setdefault(r['card_id'], {})[r['period']] = {'amount': r['amount'], 'set_at': r['set_at']}
    disc = {}
    for r in conn.execute("SELECT m.* FROM card_benefit_manual m JOIN cards c ON c.id = m.card_id WHERE c.user_id = ?", (user_id,)):
        disc.setdefault(r['card_id'], {}).setdefault(r['period'], {})[r['name']] = {'amount': r['amount'], 'set_at': r['set_at']}
    for c in cards:
        c['manual'] = manual.get(c['id'], {})
        c['benefit_manual'] = disc.get(c['id'], {})
        c['notices'] = []
    for r in conn.execute("SELECT * FROM card_discounts WHERE user_id = ? ORDER BY used_on, id", (user_id,)):
        n = dict(r)
        cid = match_card(cards, {'assigned': None, 'card': n['card'], 'source': n['source'], 'raw': n['raw']})
        if cid:
            next(c for c in cards if c['id'] == cid)['notices'].append(n)
    for c in cards:
        c['notice_card'] = bool(c['notices'])   # 할인 알림이 온 적 있는 카드: 어림한 결제에 '알림 기다리는 중'
    return cards


def match_card(cards, pay):
    """결제가 붙는 카드 id (없으면 None). 직접 고른 카드가 먼저 (0이면 카드 없음)"""
    if pay['assigned'] is not None:
        return pay['assigned'] if any(c['id'] == pay['assigned'] for c in cards) else None
    head = _key(f"{pay['card']} {pay['source']}")
    for text in (head, _key(pay['raw'])):
        for c in cards:
            if any(_key(a) and _key(a) in text for a in c['aliases']):
                return c['id']
    return None


def _shop_hit(merchant, shops):
    m = _key(merchant)
    return bool(m) and any(_key(s) and _key(s) in m for s in shops)


def _pay_enough(benefit, pay):
    """결제금액이 혜택의 최소 결제금액(min_pay) 이상인지. 금액이 없는 것(할인 알림을 혜택에 붙일 때)은 따지지 않음"""
    amount = pay['amount'] if 'amount' in pay.keys() else None
    return not benefit.get('min_pay') or amount is None or amount >= benefit['min_pay']


def _benefit_hit(card, benefit, pay):
    """그 혜택의 할인을 받는 결제인지. 실적에서 빠진 결제(perf_dropped)는 어느 혜택이든 아님, 모든 가게 혜택은 그 밖에 모두.
    최소 결제금액(min_pay)보다 적은 결제는 아님"""
    if not _pay_enough(benefit, pay) or perf_dropped(card, pay):
        return False
    if not benefit.get('all'):
        return _shop_hit(pay['merchant'], benefit.get('shops', []))
    # 모든 가게 혜택은 뺄 가게를 늘 뺌 (혜택 가게와 겹친 뺄 가게는 그 가게 혜택으로만 셈)
    return pay['excluded'] is not None or not _shop_hit(pay['merchant'], card['excludes'])


def _drop_shop(card, merchant):
    """실적에서 뺄 가게(excludes)라 할인도 안 세는 이용처인지. 할인 가게를 정한 혜택의 가게와 겹치면 아님
    ('스타벅스 할인은 실적에서 빼기'처럼 혜택 가게를 뺄 가게에 넣어 둔 카드는 할인을 그대로 셈)"""
    return _shop_hit(merchant, card['excludes']) and not any(
        not b.get('all') and _shop_hit(merchant, b.get('shops', [])) for b in card['benefits'])


def exclude_word(card, pay):
    """결제 알림 글(raw)에 든 '실적에서 뺄 묶음' (처음 맞는 것, 없으면 None)"""
    words = card.get('exclude_words') or []
    raw = pay['raw'] if words and 'raw' in pay.keys() else ''
    text = _key(raw)
    return next((w for w in words if _word_hit(text, w)), None) if text else None


def _word_hit(text, word):
    """낱말 묶음의 덩어리('…'로 나눔)가 text(_key한 알림 글)에 차례대로 모두 있는지"""
    parts = [_key(p) for p in word.split(GAP)]
    parts = [p for p in parts if p]
    pos = 0
    for p in parts:
        at = text.find(p, pos)
        if at < 0:
            return False
        pos = at + len(p)
    return bool(parts)


def _clean_word(v):
    """실적에서 뺄 묶음 묶음 다듬기: '...'도 '…'로, 덩어리마다 띄어쓰기 정리, 빈 덩어리는 버림"""
    parts = [' '.join(p.split()) for p in str(v or '').replace('...', GAP).split(GAP)]
    return f' {GAP} '.join(p for p in parts if p)


def perf_dropped(card, pay):
    """실적에서 빠져 할인도 세지 않는 결제인지: 직접 뺀 결제, 또는 직접 넣지 않았고 혜택 가게가 아닌 뺄 가게 결제(_drop_shop).
    '할인받은 결제 빼기'로 빠진 결제는 할인을 받아서 빠진 것이라 아님"""
    if pay['excluded'] is not None:
        return bool(pay['excluded'])
    return _drop_shop(card, pay['merchant']) or exclude_word(card, pay) is not None


def counted_notices(card, pays):
    """할인으로 세는 카드사 할인 알림: 실적에서 빠진 결제(perf_dropped)에 온 알림과, 맞는 결제가 없는데 이용처가
    실적에서 뺄 가게인 알림은 뺌. pays는 이 카드에 붙은 결제"""
    notices = card.get('notices', [])
    matched = pay_notices(card, pays)
    by = {p['id']: p for p in pays}
    got = {n['id'] for n in matched.values()}
    drop = {n['id'] for i, n in matched.items() if perf_dropped(card, by[i])}
    drop |= {n['id'] for n in notices if n['id'] not in got and _drop_shop(card, n['merchant'])}
    return [n for n in notices if n['id'] not in drop]


def _same_benefit(a, b):
    """단계만 다른 같은 혜택인지: 할인 대상이 같음. 한쪽이라도 대상을 비웠으면 숫자를 뺀 이름이 같음"""
    ta, tb = ('*' if x.get('all') else frozenset(_key(s) for s in x.get('shops', [])) for x in (a, b))
    if ta and tb:
        return ta == tb
    na, nb = (re.sub(r'[\W_]+', '', re.sub(r'\d[\d.,]*\s*(만|천)?\s*원?', '', x['name'])) for x in (a, b))
    return bool(na) and na == nb


def _benefit_groups(benefits):
    """단계가 나뉜 혜택끼리 묶은 번호 목록들"""
    groups = []
    for i, b in enumerate(benefits):
        hit = [g for g in groups if any(_same_benefit(benefits[j], b) for j in g)]
        groups = [g for g in groups if g not in hit] + [sum(hit, []) + [i]]
    return groups


def auto_excluded(card, pay):
    """설정으로 실적에서 빠지는 결제인지 (뺄 가게 · '할인받은 결제 빼기'면 혜택 가게 결제와 카드사 할인 알림이 온 결제).
    혜택 가게 결제라도 그 혜택의 최소 결제금액보다 적으면 할인을 못 받으니 실적"""
    if _shop_hit(pay['merchant'], card['excludes']) or exclude_word(card, pay) is not None:
        return True
    return card['skip_benefit'] and (any(not b.get('all') and b.get('shops') and _benefit_hit(card, b, pay) for b in card['benefits'])
                                     or got_discount(card, pay))


def got_discount(card, pay):
    """그 결제에 카드사 할인 알림이 왔는지 (결제금액이 같고 날짜가 가까운 알림, _notice_match)"""
    return any(_notice_match(n, pay) for n in card.get('notices', []))


def is_excluded(card, pay, over=()):
    """실적에서 빠지는 결제인지: 직접 빼거나 넣은 것이 먼저, 혜택 한도를 다 채운 뒤의 결제(over)는 실적으로"""
    if pay['excluded'] is not None:
        return bool(pay['excluded'])
    return pay['id'] not in over and auto_excluded(card, pay)


def _shift_month(month, n):
    y, m = int(month[:4]), int(month[5:7]) + n
    y, m = y + (m - 1) // 12, (m - 1) % 12 + 1
    return f'{y:04d}-{m:02d}'


def period(card, month):
    """그 달(YYYY-MM)의 실적 기간 [start, end) (date)"""
    d = card['start_day']
    start = date(int(month[:4]), int(month[5:7]), d)
    nxt = _shift_month(month, 1)
    return start, date(int(nxt[:4]), int(nxt[5:7]), d)


def month_of(card, day):
    """그날이 들어가는 실적 기간의 달"""
    month = day.strftime('%Y-%m')
    return month if day.day >= card['start_day'] else _shift_month(month, -1)


def _signed(card, pay):
    """실적에 더하는 금액 (취소는 빼기, minus_cancel이 꺼져 있으면 취소는 0)"""
    if pay['is_cancel']:
        return -pay['amount'] if card['minus_cancel'] else 0
    return pay['amount']


def _period_pays(card, pays, month):
    start, end = period(card, month)
    s, e = start.isoformat(), end.isoformat()
    return [p for p in pays if s <= p['used_on'] < e]


def manual_of(card, month):
    """그 달 기간에 직접 넣은 사용금액 {amount, set_at} 또는 None"""
    return card.get('manual', {}).get(period(card, month)[0].isoformat())


def in_manual(manual, pay):
    """넣은 금액에 이미 들어 있는 결제 (넣기 전에 들어온 결제)"""
    return bool(manual) and (pay['created_at'] or '') <= manual['set_at']


def perf_of(card, pays, month, over_limit=True):
    """그 달 기간의 (쓴 금액, 실적에서 뺀 금액, 실적). pays는 이 카드에 붙은 결제.
    직접 넣은 금액이 있으면 그 금액(실적 그대로)에서 시작해 넣은 뒤에 들어온 결제만 더함.
    over_limit이 False면 혜택 한도를 넘은 결제도 설정대로 뺌 (이번 달 실적 카드에서 한도 계산이 실적을 다시 부르지 않게)"""
    over = _over_limit_ids(card, pays, month) if over_limit else set()
    manual = manual_of(card, month)
    used = perf = manual['amount'] if manual else 0
    excl = 0
    for p in _period_pays(card, pays, month):
        if in_manual(manual, p):
            continue
        used += -p['amount'] if p['is_cancel'] else p['amount']
        v = _signed(card, p)
        if is_excluded(card, p, over):
            excl += v
        else:
            perf += v
    return used, excl, max(0, perf)


def _perf(card, pays, month):
    return perf_of(card, pays, month)[2]


def _goals(card):
    """실적 목표 금액들 (작은 것부터, 0 뺌): 실적 구간 금액과 혜택마다 필요한 실적"""
    return sorted({t['amount'] for t in card['tiers'] if t['amount'] > 0} | {b['min'] for b in card['benefits'] if b.get('min', 0) > 0})


def _steps(card, active_perf, always):
    """혜택 묶음마다 지금 받는 단계 [(묶음 번호, 혜택)] (summary의 shown과 같음, 가게를 비운 단계는 묶음의 가게를 채움)"""
    benefits = [dict(b) for b in card['benefits']]
    out = []
    for k, g in enumerate(_benefit_groups(benefits)):
        mins = [benefits[i].get('min', 0) for i in g]
        ok = mins if always else [m for m in mins if m <= active_perf]
        top = max(ok) if ok else min(mins)
        src = next((benefits[i] for i in g if benefits[i].get('all') or benefits[i].get('shops')), None)
        i = next(i for i in g if benefits[i].get('min', 0) == top)
        b = benefits[i]
        if src and not b.get('all') and not b.get('shops'):
            b.update(shops=src.get('shops', []), all=bool(src.get('all')))
        out.append((k, b, bool(ok)))
    return out


def _over_limit_ids(card, pays, month):
    """그 달 기간에 설정으로 실적에서 빠지는 혜택 가게 결제 중, 맞는 혜택(할인 가게를 정한 것)의 월 한도를 그 결제 전에 이미
    다 채운 결제 id들. 한도는 받은 할인 직접 넣기 + 할인 알림 + 어림한 할인을 결제 순서대로 쌓아 봄.
    맞는 혜택 중 하나라도 한도가 없거나 아직 남았으면 그대로 뺌. 한도를 넘기는 결제(할인을 조금이라도 받은 결제)도 그대로 뺌"""
    mine = _period_pays(card, pays, month)
    cand = [p for p in mine if p['excluded'] is None and auto_excluded(card, p)]
    shop_bens = [b for b in card['benefits'] if not b.get('all')]
    if not cand or not shop_bens:
        return set()
    always = card['basis'] == 'prev' and bool(card.get('count_always'))
    if always:
        active_perf = 0
    elif card['basis'] == 'prev':
        active_perf = _perf(card, pays, _shift_month(month, -1))
    else:
        active_perf = perf_of(card, pays, month, over_limit=False)[2]
    key = _ev_key
    period_notices = _period_pays(card, counted_notices(card, pays), month)
    full, after_over = {}, set()
    for _, b, active in _steps(card, active_perf, always):
        if b.get('all') or not b.get('shops'):
            continue
        hit = {p['id'] for p in cand if _benefit_hit(card, b, p)}
        if not hit:
            continue
        mine_over = set()
        if b.get('limit') and active:
            dm = discount_manual_of(card, month, b['name'])
            notices = [n for n in period_notices
                       if _shop_hit(n['merchant'], b['shops']) and not (dm and (n['created_at'] or '') <= dm['set_at'])]
            total, fixed_left, used = (dm['amount'] if dm else 0), bool(b.get('fixed')) and not notices, set()
            events = [('pay', p) for p in mine if _benefit_hit(card, b, p) and not in_manual(dm, p)]
            pay_notice = {}
            for kind, p in events:
                n = next((n for n in notices if id(n) not in used and _notice_match(n, p)), None)
                if n:
                    used.add(id(n))
                    pay_notice[p['id']] = n['amount']
            events += [('notice', n) for n in notices if id(n) not in used]
            # 이용금액 한도면 할인 대신 이용금액을 쌓음 (넣은 값도 이용금액, 결제를 못 찾은 알림은 그 결제금액)
            spend = spend_limited(b)
            for kind, x in sorted(events, key=lambda e: key(e[1])):
                if kind == 'notice':
                    # 한도 뒤 할인율로 온 알림(삼성카드 1%): 카드사 기준으로 한도를 다 씀
                    if not spend and after_notice(b, x['amount'], x['pay_amount']):
                        total = max(total, b['limit'])
                        continue
                    total += (x['pay_amount'] or 0) if spend else x['amount']
                    continue
                if not spend and x['id'] in pay_notice and after_notice(b, pay_notice[x['id']], x['amount']):
                    total = max(total, b['limit'])   # 이 결제부터 한도 뒤 (그래서 실적)
                if x['is_cancel'] and spend:
                    total = max(0, total - x['amount'])
                    continue
                if total >= b['limit']:
                    if x['id'] in hit:
                        mine_over.add(x['id'])
                    if spend:
                        total += x['amount']   # 한도를 넘은 결제도 이용금액에는 듦 (뒤에 취소가 와도 한도 위)
                    continue
                if x['is_cancel']:
                    continue
                if spend:
                    total += x['amount']
                elif x['id'] in pay_notice:
                    total += pay_notice[x['id']]
                else:
                    total += int(x['amount'] * b.get('rate', 0) / 100)
                    if fixed_left:
                        total, fixed_left = total + b['fixed'], False
        if after_rate(b):
            after_over |= mine_over
        # 결제마다 맞는 혜택 모두의 한도가 찬 것만 (한도가 없거나 남은 혜택이 하나라도 있으면 뺌)
        for i in hit:
            full[i] = full.get(i, True) and i in mine_over
    # 할인 알림이 온 결제는 할인을 받은 것이라 한도를 다 쓴 결제가 아님.
    # 다만 한도 뒤 할인율이 있는 혜택이면 그 알림은 한도 뒤 할인(삼성카드 1%)이라 실적에 셈
    return {i for i, v in full.items() if v} - {p['id'] for p in cand if got_discount(card, p) and p['id'] not in after_over}


def discount_manual_of(card, month, name):
    """그 달 기간에 그 혜택으로 받은 할인을 직접 넣은 값 {amount, set_at} 또는 None"""
    return card.get('benefit_manual', {}).get(period(card, month)[0].isoformat(), {}).get(name)


def _notice_match(notice, pay):
    """할인 알림이 그 결제의 할인인지: 결제금액이 같고 날짜가 NOTICE_MATCH_DAYS일 안 (알림에 결제금액이 없으면 가게 이름이 겹침)"""
    if pay['is_cancel']:
        return False
    try:
        gap = abs((date.fromisoformat(notice['used_on']) - date.fromisoformat(pay['used_on'])).days)
    except (TypeError, ValueError):
        return False
    if gap > NOTICE_MATCH_DAYS:
        return False
    if notice['pay_amount']:
        return notice['pay_amount'] == pay['amount']
    a, b = _key(notice['merchant']), _key(pay['merchant'])
    return bool(a and b) and (a in b or b in a)


def _discount(card, benefit, pays, month, manual=None, notices=(), estimate=True):
    """(받은 할인, 혜택 가게 결제 수, 센 할인 알림 수, 어림한 결제 수, 이용금액 또는 None, 한도 뒤 할인).
    할인 알림 금액 + 알림이 안 온 혜택 가게 결제로 어림한 할인 (한도까지).
    직접 넣은 받은 할인(manual)이 있으면 그 금액 + 넣은 뒤에 온 알림·결제 (고정 할인은 넣기 전 결제가 없고 알림이 없을 때만).
    estimate가 False(실적이 모자란 혜택)면 어림하지 않고 넣은 할인과 알림만"""
    hits = [p for p in _period_pays(card, pays, month) if _benefit_hit(card, benefit, p)]
    after = [p for p in hits if not in_manual(manual, p)]
    before = [p for p in hits if in_manual(manual, p)]
    got = [n for n in notices if not (manual and (n['created_at'] or '') <= manual['set_at'])]
    matched, loose = {}, []
    for n in got:
        p = next((p for p in after if p['id'] not in matched and _notice_match(n, p)), None)
        if p:
            matched[p['id']] = n['amount']
        else:
            loose.append(n)
    est = [p for p in after if p['id'] not in matched] if estimate else []
    n_est = sum(1 for p in est if not p['is_cancel'])
    fixed = benefit.get('fixed', 0) if (benefit.get('fixed') and not got and any(not p['is_cancel'] for p in est)
                                        and not any(not p['is_cancel'] for p in before)) else 0
    if spend_limited(benefit):
        # 이용금액 한도: 넣은 이용금액 + 넣은 뒤 결제(알림이 온 결제 포함) + 결제를 못 찾은 알림의 결제금액. 할인 = 한도 안 이용금액 × 할인율
        counted = est + [p for p in after if p['id'] in matched]
        spend = (manual['amount'] if manual else 0) + sum((-1 if p['is_cancel'] else 1) * p['amount'] for p in counted)
        spend = max(0, spend + sum(n['pay_amount'] or 0 for n in loose))
        base = min(spend, benefit['limit']) if benefit.get('limit') else spend
        return int(base * benefit.get('rate', 0) / 100) + fixed, len(hits), len(got), n_est, spend, 0
    if after_rate(benefit):
        acc, extra = _after_walk(benefit, (manual['amount'] if manual else 0) + fixed,
                                 [('pay', p) for p in est] + [('notice', {**dict(p), 'amount': matched[p['id']], 'pay_amount': p['amount']}) for p in after if p['id'] in matched]
                                 + [('notice', n) for n in loose])
        return acc, len(hits), len(got), n_est, None, extra
    total = sum((-1 if p['is_cancel'] else 1) * p['amount'] for p in est) * benefit.get('rate', 0) / 100 + fixed
    total = max(0, (manual['amount'] if manual else 0) + sum(n['amount'] for n in got) + int(total))
    return (min(total, benefit['limit']) if benefit.get('limit') else total), len(hits), len(got), n_est, None, 0


def _after_walk(benefit, start, events):
    """한도 뒤 할인율이 있는 혜택: 일어난 순서로 할인을 쌓아 (한도까지 받은 할인, 한도 뒤 할인).
    알림은 받은 금액 그대로 (한도를 넘친 부분은 한도 뒤로, 한도 뒤 할인율로 온 알림은 한도를 다 채우고 모두 한도 뒤로), 알림이 안 온 결제는 할인율로 어림하고 한도를 넘는 결제 금액은 한도 뒤 할인율로.
    취소는 한도 뒤 할인이 있으면 거기서, 없으면 한도 안 할인에서 뺌"""
    limit, rate, ar = benefit['limit'], benefit.get('rate', 0), after_rate(benefit)
    acc, extra = min(start, limit), max(0, start - limit)
    for kind, x in sorted(events, key=lambda e: _ev_key(e[1])):
        if kind == 'notice':
            # 한도 뒤 할인율로 온 알림(1%): 카드사가 한도를 다 썼다는 뜻 → 한도는 다 찬 것으로, 그 할인은 한도 뒤로
            if after_notice(benefit, x['amount'], x.get('pay_amount')):
                acc, extra = limit, extra + x['amount']
                continue
            acc += x['amount']
            if acc > limit:
                extra, acc = extra + acc - limit, limit
            continue
        amt = x['amount']
        if x['is_cancel']:
            if extra:
                extra = max(0, extra - int(amt * ar / 100))
            else:
                acc = max(0, acc - int(amt * rate / 100))
            continue
        d = int(amt * rate / 100)
        room = limit - acc
        if d <= room:
            acc += d
            continue
        over_amt = amt if room <= 0 or not d else amt * (d - room) / d
        acc = limit
        extra += int(over_amt * ar / 100)
    return acc, extra


def _after_rate(x):
    """저장할 한도 뒤 할인율: 받은 할인 한도가 있는 혜택만 (아니면 0)"""
    v = x.get('after_rate', 0) or 0
    if type(v) not in (int, float) or not 0 <= v <= 100:
        raise CardError('한도 뒤 할인율은 0~100%예요.')
    return v if x.get('limit') and x.get('limit_by') != 'spend' else 0


def after_rate(benefit):
    """한도를 다 쓴 뒤 계속 받는 할인율 (받은 할인 한도가 있는 혜택만, 없으면 0)"""
    return (benefit.get('after_rate') or 0) if benefit.get('limit') and not spend_limited(benefit) else 0


def after_notice(benefit, amount, pay_amount):
    """할인 알림이 한도 뒤 할인(삼성카드 3% 한도를 다 쓴 뒤 1%)인지: 받은 할인이 결제금액의 할인율보다 한도 뒤 할인율에 가까움.
    카드사가 한도 뒤 할인율로 할인했다는 것은 그 혜택 한도를 다 썼다는 뜻이라, 앱이 센 한도가 남아 있어도 다 쓴 것으로 봄.
    결제금액을 모르거나 한도 뒤 할인율이 없거나 할인율보다 높으면 아님"""
    ar, rate = after_rate(benefit), benefit.get('rate', 0) or 0
    if not ar or not pay_amount or not amount or ar >= rate:
        return False
    pct = amount * 100 / pay_amount
    return abs(pct - ar) < abs(pct - rate)


def _ev_key(x):
    """결제·할인 알림을 일어난 순서로"""
    return (x['used_on'] or '', (x['used_time'] if 'used_time' in x.keys() else '') or '', x['id'])


def spend_limited(benefit):
    """월 한도가 이용금액 한도인 혜택인지 (아니면 받은 할인 한도)"""
    return benefit.get('limit_by') == 'spend'


def max_discount(benefit):
    """혜택 설정의 월 최대 할인 (한도가 없으면 0): 이용금액 한도면 한도 × 할인율"""
    if not benefit.get('limit'):
        return 0
    return int(benefit['limit'] * benefit.get('rate', 0) / 100) + benefit.get('fixed', 0) if spend_limited(benefit) else benefit['limit']


def summary(card, pays, month, today):
    """카드 한 장의 그 달 실적 요약"""
    used, excl, perf = perf_of(card, pays, month)
    start, end = period(card, month)
    prev = _perf(card, pays, _shift_month(month, -1))
    goals = _goals(card)
    nxt = next((g for g in goals if g > perf), None)
    manual = manual_of(card, month)
    if manual:
        after = [p for p in _period_pays(card, pays, month) if not in_manual(manual, p)]
        manual = {**manual, 'after_count': len(after), 'after_perf': perf - manual['amount'],
                  'alert_perf': perf_of({**card, 'manual': {}}, pays, month)[2]}
    out = {'month': month, 'start': start.isoformat(), 'end': (end - timedelta(days=1)).isoformat(), 'manual': manual,
           'used': used, 'excluded': excl, 'perf': perf, 'prev_perf': prev, 'count': len(_period_pays(card, pays, month)),
           'goals': goals, 'reached': [g for g in goals if g <= perf], 'next': nxt, 'left': (nxt - perf) if nxt else 0,
           'top': goals[-1] if goals else 0, 'days_left': max(0, (end - today).days) if start <= today < end else None}
    # 지금 받는 혜택의 기준 실적: 전월 실적이면 지난 기간, 이번 달 실적이면 이번 기간
    active_perf = prev if card['basis'] == 'prev' else perf
    out['tiers'] = [{**t, 'met': perf >= t['amount'], 'active': active_perf >= t['amount']}
                    for t in sorted(card['tiers'], key=lambda t: t['amount'])]
    out['benefits'] = []
    benefits = [dict(b) for b in card['benefits']]
    shown = set()
    always = card['basis'] == 'prev' and bool(card.get('count_always'))
    groups = _benefit_groups(benefits)
    for g in groups:
        mins = [benefits[i].get('min', 0) for i in g]
        ok = mins if always else [m for m in mins if m <= active_perf]
        top = max(ok) if ok else min(mins)
        shown.update(i for i in g if benefits[i].get('min', 0) == top)
        # 할인 가게를 비운 단계는 같은 묶음의 할인 대상을 씀
        src = next((benefits[i] for i in g if benefits[i].get('all') or benefits[i].get('shops')), None)
        for i in g:
            if src and not benefits[i].get('all') and not benefits[i].get('shops'):
                benefits[i].update(shops=src.get('shops', []), all=bool(src.get('all')))
    # 할인 알림을 혜택 묶음에: 가게를 정한 혜택 먼저, 없으면 모든 가게 혜택, 그래도 없으면 기타 할인
    notices = {}
    other = []
    for n in _period_pays(card, counted_notices(card, pays), month):
        pay = {'merchant': n['merchant'], 'excluded': None}
        gi = next((k for all_shops in (False, True) for k, g in enumerate(groups)
                   if any(bool(benefits[i].get('all')) == all_shops and _benefit_hit(card, benefits[i], pay) for i in g)), None)
        (notices.setdefault(gi, []) if gi is not None else other).append(n)
    group_of = {i: k for k, g in enumerate(groups) for i in g}
    for i, b in enumerate(benefits):
        # 전월 실적 카드에서 '못 채워도 혜택 세기'를 켜면 지난 기간 실적과 상관없이 셈
        active = active_perf >= b.get('min', 0) or always
        dm = discount_manual_of(card, month, b['name'])
        mine = notices.get(group_of[i], [])
        # 직접 넣은 할인·할인 알림은 받은 것이므로 실적과 상관없이 셈 (실적이 모자라면 어림은 안 함)
        est, hits, n_notice, n_est, spend, extra = _discount(card, b, pays, month, None, mine, active)
        alert_spend = spend
        if dm:
            got, _, n_notice, n_est, spend, extra = _discount(card, b, pays, month, dm, mine, active)
        else:
            got = est
        # 이용금액 한도 혜택: limit는 다른 혜택처럼 최대 할인 (합계·홈·알림이 그대로 쓰게), 이용금액과 그 한도는 spend·spend_limit
        lim = ({'limit': max_discount(b), 'spend': spend, 'spend_limit': b.get('limit', 0), 'alert_spend': alert_spend}
               if spend_limited(b) else {'spend': None})
        out['benefits'].append({**b, **lim, 'met': perf >= b.get('min', 0), 'left': max(0, b.get('min', 0) - perf),
                                'active': active, 'discount': got, 'shown': i in shown,
                                'countable': bool(dm or mine or ((b.get('all') or b.get('shops')) and (b.get('rate') or b.get('fixed')))),
                                'hits': hits, 'manual': dm, 'notices': n_notice, 'estimated': n_est, 'alert_discount': est,
                                'after_rate': after_rate(b), 'after_discount': extra})
    out['other_discount'] = sum(n['amount'] for n in other)
    out['other_count'] = len(other)
    # 혜택에 안 맞는 할인 알림은 이용처 이름별로 (많이 받은 것부터), 제목은 카드에서 정한 이름
    by = {}
    for n in other:
        name = ' '.join((n['merchant'] or '').split()) or '이용처 없음'
        g = by.setdefault(name, {'merchant': name, 'amount': 0, 'count': 0})
        g['amount'] += n['amount']
        g['count'] += 1
    out['other_groups'] = sorted(by.values(), key=lambda g: -g['amount'])
    out['other_label'] = other_label(card)
    out['notice_card'] = bool(card.get('notice_card'))
    return out


def other_label(card):
    """혜택에 안 맞는 할인 알림을 모을 이름 (비우면 OTHER_LABEL)"""
    return card.get('other_label') or OTHER_LABEL


def _md(day):
    return f'{day.month}/{day.day}'


def days_to_end(s):
    """이번 기간 마지막 날까지 남은 날 (마지막 날이면 0, 이번 기간이 아니면 None)"""
    return None if s['days_left'] is None else s['days_left'] - 1


def goal_benefits(card, goal):
    """그 실적을 채우면 받는 것 [이름]: 그 실적이 필요한 혜택 이름. 그런 혜택이 없을 때만 그 금액 구간의 메모
    (구간 메모에 혜택을 다시 적어 둔 카드에서 같은 혜택이 두 번 나오지 않게)"""
    names = [b['name'] for b in card['benefits'] if b.get('min', 0) == goal]
    names = names or [t['note'] for t in card['tiers'] if t['amount'] == goal and t['note']]
    return list(dict.fromkeys(names))


def goal_note(card, goal):
    """goal_benefits를 한 줄로"""
    return ' · '.join(goal_benefits(card, goal))


def pay_estimates(card, s, pays, notice_disc, early=None):
    """할인 알림이 안 온 결제마다 혜택 설정(할인율·월 한도)으로 어림한 할인 {결제 id: 할인 금액}.
    지금 받는 혜택(요약의 보이는 단계, 실적을 채운 것)만, 가게를 정한 혜택 먼저 (할인 알림을 혜택에 붙일 때와 같이).
    한도는 직접 넣은 할인 + 앞선 결제의 할인 알림·어림을 결제 순서대로 쌓아 봄. 취소는 어림하지 않음.
    받은 할인을 직접 넣기 전에 들어온 결제도 어림을 보이되, 그 한도는 그 결제들끼리만 셈 (넣은 금액에 이미 들어 있으므로).
    하나카드처럼 카드사가 할인 알림을 보내지 않는 카드도 목록·카드 화면에 할인이 보이게.
    early(set)를 주면 넣은 할인에 이미 든 결제 id를 담음 (알림 기다리는 표시를 안 붙이게)"""
    shown = [b for b in s['benefits'] if b['shown'] and b['active']]
    used = {b['name']: (b['manual'] or {}).get('amount', 0) for b in shown}
    # 넣은 할인에 이미 든 결제(넣기 전 결제)도 결제마다 어림은 보임: 한도는 그 결제들끼리만 쌓아 봄 (넣은 금액이 이미 그 할인을 셈)
    before = {b['name']: 0 for b in shown}
    out = {}
    for p in sorted(pays, key=lambda p: (p['used_on'], p['used_time'] or '', p['id'])):
        b = next((b for all_shops in (False, True) for b in shown
                  if bool(b.get('all')) == all_shops and _benefit_hit(card, b, p)), None)
        if not b:
            continue
        if in_manual(b['manual'], p) and early is not None:
            early.add(p['id'])
        acc = before if in_manual(b['manual'], p) else used
        if spend_limited(b):
            # 이용금액 한도: 이용금액을 쌓고, 한도 안에 든 부분만 할인율로 (알림이 온 결제도 이용금액에는 듦)
            room = max(0, b['spend_limit'] - acc[b['name']]) if b['spend_limit'] else p['amount']
            if p['is_cancel']:
                acc[b['name']] = max(0, acc[b['name']] - p['amount'])
                continue
            acc[b['name']] += p['amount']
            est = int(min(p['amount'], room) * b.get('rate', 0) / 100)
            if est > 0 and p['id'] not in notice_disc:
                out[p['id']] = est
            continue
        if p['id'] in notice_disc:
            # 한도 뒤 할인율로 온 알림(1%)이면 한도를 다 쓴 것으로 (뒤 결제는 한도 뒤 할인율로 어림)
            if b.get('limit') and after_notice(b, notice_disc[p['id']], p['amount']):
                acc[b['name']] = max(acc[b['name']], b['limit'])
            else:
                acc[b['name']] += notice_disc[p['id']]
            continue
        if p['is_cancel'] or not b.get('rate'):
            continue
        est = int(p['amount'] * b['rate'] / 100)
        if b.get('limit'):
            room = max(0, b['limit'] - acc[b['name']])
            # 한도를 넘는 결제 금액은 한도 뒤 할인율로 (삼성카드 3% 한도 뒤 1%)
            over = 0 if est <= room or not b.get('after_rate') else int((p['amount'] if not room else p['amount'] * (est - room) / est) * b['after_rate'] / 100)
            acc[b['name']] += min(est, room)
            est = min(est, room) + over
        else:
            acc[b['name']] += est
        if est > 0:
            out[p['id']] = est
    return out


def pay_awaits(card, pays, est, today):
    """할인 알림이 오는 카드(notice_card)에서 알림 대신 어림한 결제 {결제 id: 'wait'(AWAIT_DAYS일 안) · 'none'(지남)}.
    알림이 뒤늦게 오면 그 결제는 알림 금액으로 바뀌고 표시도 사라짐"""
    if not card.get('notice_card'):
        return {}
    since = (today - timedelta(days=AWAIT_DAYS)).isoformat()
    return {p['id']: 'wait' if p['used_on'] >= since else 'none' for p in pays if p['id'] in est}


def pay_below_min(card, s, pays, skip=()):
    """지금 받는 혜택의 할인 가게 결제인데 최소 결제금액보다 적어 할인을 못 받는 결제 {결제 id: 최소 결제금액}.
    취소와 skip(할인 알림이 왔거나 다른 혜택으로 어림한 결제)은 뺌"""
    shown = [b for b in s['benefits'] if b['shown'] and b['active'] and b.get('min_pay')]
    out = {}
    for p in pays:
        if p['is_cancel'] or p['id'] in skip:
            continue
        b = next((b for b in shown if not _pay_enough(b, p) and _benefit_hit(card, {**b, 'min_pay': 0}, p)), None)
        if b:
            out[p['id']] = b['min_pay']
    return out


def pay_no_discount(card, s, pays, skip=(), below=None):
    """할인 알림도 어림도 없는 결제(skip 밖)마다 할인이 없는 까닭 {결제 id: {'why', 'value'}} (카드 목록의 '할인 없음 (…)' 줄).
    why: cancel 취소 · no_benefit 혜택 없는 카드 · not_shop 할인 가게 아님 · excluded 모든 가게 혜택인데 실적에서 뺀 결제 ·
    perf 혜택 가게지만 실적을 못 채움 (value 필요한 실적) · min_pay 최소 결제금액보다 적음 (value 그 금액, pay_below_min) ·
    limit 이번 달 할인 한도를 다 씀 · none 그 밖 (정액 혜택 등)"""
    below = below or {}
    return {p['id']: _why_no_discount(card, s['benefits'], p, below.get(p['id'])) for p in pays if p['id'] not in skip}


def _why_no_discount(card, bens, pay, min_pay):
    if pay['is_cancel']:
        return {'why': 'cancel', 'value': None}
    if not bens:
        return {'why': 'no_benefit', 'value': None}
    shop = [b for b in bens if not b.get('all') and b.get('shops') and _shop_hit(pay['merchant'], b['shops'])]
    alls = [b for b in bens if b.get('all')]
    if not shop and not alls:
        return {'why': 'not_shop', 'value': None}
    cands = shop + [b for b in alls if _benefit_hit(card, {**b, 'min_pay': 0}, pay)]
    if perf_dropped(card, pay) or not cands:
        return {'why': 'excluded', 'value': None}
    live = [b for b in cands if b['shown'] and b['active']]
    if not live:
        return {'why': 'perf', 'value': min(b.get('min', 0) for b in cands)}
    if min_pay:
        return {'why': 'min_pay', 'value': min_pay}
    # 할인율 혜택에 맞는데 어림이 없으면 한도가 남지 않은 것 (pay_estimates와 같은 기준)
    if any(b.get('rate') and b.get('limit') and int(pay['amount'] * b['rate'] / 100) > 0 and _benefit_hit(card, b, pay) for b in live):
        return {'why': 'limit', 'value': None}
    return {'why': 'none', 'value': None}


def pay_notices(card, pays):
    """결제마다 그 결제에 온 카드사 할인 알림 {결제 id: 알림} (알림 하나는 결제 하나에만, 먼저 한 결제부터)"""
    notices, used, out = card.get('notices', []), set(), {}
    for p in sorted(pays, key=lambda p: (p['used_on'], p['used_time'] or '', p['id'])):
        n = next((n for n in notices if n['id'] not in used and _notice_match(n, p)), None)
        if n:
            used.add(n['id'])
            out[p['id']] = n
    return out


def pay_discounts(card, pays):
    """결제마다 그 결제에 온 카드사 할인 알림의 할인 {결제 id: 할인 금액} (pay_notices)"""
    return {i: n['amount'] for i, n in pay_notices(card, pays).items()}


def _pay_dict(p):
    return {k: p[k] for k in ('id', 'amount', 'merchant', 'card', 'source', 'raw', 'used_on', 'used_time', 'assigned', 'excluded')} | {
        'cancel': bool(p['is_cancel']), 'pending': p['inbox_id'] is not None and p['in_inbox']}


def _pays(conn, user_id):
    # 가계부에서 버린 결제도 실적에 셈 ('확인 대기'로는 안 보임)
    return conn.execute("""SELECT p.*, EXISTS(SELECT 1 FROM ledger_inbox i WHERE i.id = p.inbox_id AND i.discarded_at IS NULL) AS in_inbox
                           FROM card_payments p WHERE p.user_id = ? ORDER BY p.used_on DESC, p.used_time DESC, p.id DESC""",
                        (user_id,)).fetchall()


def _settings(conn, user_id):
    r = conn.execute("SELECT * FROM card_settings WHERE user_id = ?", (user_id,)).fetchone()
    return {k: bool(r[k]) if r else True for k in SETTINGS}


def settings(user):
    """그 사람의 카드 알림·홈 카드 스위치 {line, goal, home, deadline, discount}"""
    with _db() as conn:
        return _settings(conn, user['id'])


def _current(cards, pays, today):
    """[(카드, 오늘이 든 실적 기간의 요약)]"""
    out = []
    for c in cards:
        mine = [p for p in pays if match_card(cards, p) == c['id']]
        out.append((c, summary(c, mine, month_of(c, today), today)))
    return out


def state(user, month=None):
    """카드 탭: 내 카드마다 그 달 실적과 결제, 카드에 붙지 않은 결제, 알림에 나온 카드 이름, 설정"""
    today = date.today()
    if month and not MONTH_RE.fullmatch(month):
        raise CardError('달이 올바르지 않아요.')
    with _db() as conn:
        cards = _cards(conn, user['id'])
        pays = _pays(conn, user['id'])
        settings = _settings(conn, user['id'])
        since = (today - timedelta(days=RECENT_NAMES_DAYS)).isoformat()
        names = [r['card'] for r in conn.execute("""SELECT card, MAX(used_on) AS last FROM card_payments
                                                    WHERE user_id = ? AND card != '' AND used_on >= ? GROUP BY card ORDER BY last DESC""",
                                                 (user['id'], since))]
    month = month or today.strftime('%Y-%m')
    by_card = {c['id']: [] for c in cards}
    loose = []
    for p in pays:
        cid = match_card(cards, p)
        (by_card[cid] if cid else loose).append(p)
    out = []
    current = month == today.strftime('%Y-%m')
    for c in cards:
        # 기간이 1일에 시작하지 않는 카드는 오늘이 든 기간을 '이번 달'로
        m = month if not current else month_of(c, today)
        s = summary(c, by_card[c['id']], m, today)
        man = manual_of(c, m)
        over = _over_limit_ids(c, by_card[c['id']], m)
        mine = _period_pays(c, by_card[c['id']], m)
        # 실적에서 빠진 결제에 온 할인 알림은 그 결제의 할인으로도 안 보임 (counted_notices)
        notice_of = {i: n for i, n in pay_notices(c, mine).items() if not perf_dropped(c, next(p for p in mine if p['id'] == i))}
        disc = {i: n['amount'] for i, n in notice_of.items()}
        early = set()
        est = pay_estimates(c, s, mine, disc, early)
        wait = pay_awaits(c, mine, {i: v for i, v in est.items() if i not in early}, today)
        below = pay_below_min(c, s, mine, set(disc) | set(est))
        no_disc = pay_no_discount(c, s, mine, set(disc) | set(est), below)
        # perf: 그 결제가 실적에 더한 금액 (빠지면 0, 넣은 금액에 든 결제도 0) · discount: 그 결제에 온 할인 알림의 할인 (없으면 None),
        # discount_id: 그 할인 알림 id (목록의 '새로' 표시)
        # no_discount: 할인 알림도 어림도 없는 결제의 할인 없는 까닭 {why, value} (pay_no_discount, 있으면 그 밖은 None)
        # est_discount: 할인 알림이 없는 결제를 혜택 설정으로 어림한 할인 (없으면 None)
        out.append({**c, 'summary': s, 'recent_discount': recent_discount(c, today) if current else None, 'payments': [_pay_dict(p) | {'auto_excluded': auto_excluded(c, p) and p['id'] not in over,
                                                                     'exclude_word': exclude_word(c, p),
                                                                     'over_limit': p['id'] in over, 'in_manual': in_manual(man, p),
                                                                     'perf': 0 if in_manual(man, p) or is_excluded(c, p, over) else _signed(c, p),
                                                                     'discount': disc.get(p['id']), 'discount_id': notice_of[p['id']]['id'] if p['id'] in notice_of else None,
                                                                     'est_discount': est.get(p['id']),
                                                                     'await_notice': wait.get(p['id']), 'below_min': below.get(p['id']),
                                                                     'no_discount': no_disc.get(p['id'])}
                                                    for p in mine]})
    first, last = f'{month}-01', f'{_shift_month(month, 1)}-01'
    return {'month': month, 'today': today.isoformat(), 'cards': out, 'settings': settings, 'card_names': names, 'colors': list(COLORS),
            'loose': [_pay_dict(p) for p in loose if first <= p['used_on'] < last]}


def _home_benefits(s):
    """홈에 보일 혜택 한도: 단계가 나뉜 혜택은 해당하는 단계만, 월 한도가 있고 할인을 셀 수 있는(할인 가게와 할인, 또는 직접 넣은 할인) 혜택만.
    active가 False면 실적이 모자라 지금 못 받는 혜택.
    한도는 카드 탭과 같게: 이용금액 한도 혜택(스타벅스 '이용금액 3만 원까지 30%')은 이용금액 / 이용 한도 (spend True),
    그 밖에는 받은 할인 / 할인 한도. used는 한도에 쓴 양, discount는 어느 쪽이든 받은 할인"""
    out = []
    for b in s['benefits']:
        if not (b['shown'] and b.get('limit') and b['countable']):
            continue
        sp = b.get('spend') is not None
        limit, used = (b['spend_limit'], b['spend']) if sp else (b['limit'], b['discount'])
        out.append({'name': b['name'], 'limit': limit, 'used': used, 'discount': b['discount'], 'left': max(0, limit - used),
                    'spend': sp, 'after_rate': b.get('after_rate', 0), 'after_discount': b.get('after_discount', 0), 'active': bool(b['active'] or b['manual'] or b.get('notices'))})
    return out


def home(user):
    """홈 탭 카드: 실적을 정한 카드마다 이번 기간 실적·남은 금액, 막대 눈금(goals)·목표를 하나라도 채웠는지(reached)와
    혜택별 남은 한도 (홈 카드를 껐거나 카드가 없으면 None)"""
    today = date.today()
    with _db() as conn:
        if not _settings(conn, user['id'])['home']:
            return None
        cards = _cards(conn, user['id'])
        if not cards:
            return None
        pays = _pays(conn, user['id'])
    items = []
    for c in cards:
        mine = [p for p in pays if match_card(cards, p) == c['id']]
        s = summary(c, mine, month_of(c, today), today)
        items.append({'id': c['id'], 'name': c['name'], 'color': c['color'], 'perf': s['perf'], 'next': s['next'], 'left': s['left'],
                      'top': s['top'], 'goals': s['goals'], 'reached': bool(s['reached']),
                      'done': bool(s['goals']) and s['next'] is None, 'benefits': _home_benefits(s)})
    return {'cards': items}


# ==========================================
# 결제 알림에 붙일 실적 한 줄 (앱 1.54부터 금액 인식 알림에)
# ==========================================
def notice_line(user_id, inbox_id):
    """대기함에 넣은 결제의 카드 실적: {card, line, ratio, reached} 또는 None (카드에 안 붙었거나 끔).
    reached: 이 결제로 새로 채운 목표가 있으면 '🎉 …' (실적 채움 알림을 껐으면 '')"""
    today = date.today()
    with _db() as conn:
        settings = _settings(conn, user_id)
        if not settings['line'] and not settings['goal']:
            return None
        cards = _cards(conn, user_id)
        if not cards:
            return None
        pays = _pays(conn, user_id)
    pay = next((p for p in pays if p['inbox_id'] == inbox_id), None)
    if not pay:
        return None
    cid = match_card(cards, pay)
    if not cid:
        return None
    card = next(c for c in cards if c['id'] == cid)
    mine = [p for p in pays if match_card(cards, p) == cid]
    try:
        month = month_of(card, date.fromisoformat(pay['used_on']))
    except ValueError:
        return None
    s = summary(card, mine, month, today)
    before = _perf(card, [p for p in mine if p['id'] != pay['id']], month)
    label = '이번 달' if month == month_of(card, today) else f'{int(month[5:])}월'
    if not s['goals']:
        line = f"{card['name']} · {label} {_won(s['perf'])}"
    elif s['next'] is None:
        line = f"{card['name']} · {label} {_won(s['perf'])} — 실적 모두 채움 ✓"
    else:
        line = f"{card['name']} · {label} {_won(s['perf'])} — {_short(s['next'])}까지 {_won(s['left'])}"
    new = [g for g in s['goals'] if before < g <= s['perf']]
    reached = ''
    if new and settings['goal']:
        rest = f" · 다음 {_short(s['next'])}까지 {_won(s['left'])}" if s['next'] else ''
        reached = f"🎉 {card['name']} {label} 실적 {_short(new[-1])}원 채움{rest}"
    ratio = min(1.0, s['perf'] / s['next']) if s['next'] else (1.0 if s['goals'] else 0.0)
    return {'card': card['name'], 'line': line if settings['line'] else '', 'ratio': round(ratio, 3), 'reached': reached}


# ==========================================
# 고치기
# ==========================================
def _text(v, limit, what):
    s = ' '.join(str(v or '').split())
    if len(s) > limit:
        raise CardError(f'{what}은(는) {limit}자까지예요.')
    return s


def _amount(v, what='금액'):
    if type(v) is not int or not 0 <= v <= AMOUNT_MAX:
        raise CardError(f'{what}을 숫자로 넣어 주세요.')
    return v


def _words(v, limit, what, size=ALIAS_MAX, clean=None):
    if not isinstance(v, list):
        raise CardError(f'{what}이 올바르지 않아요.')
    out = []
    for w in v:
        w = _text(clean(w) if clean else w, size, what)
        if w and w not in out:
            out.append(w)
    if len(out) > limit:
        raise CardError(f'{what}은 {limit}개까지예요.')
    return out


def _clean(b):
    """카드 설정 본문 → 저장할 값 (틀리면 CardError)"""
    name = _text(b.get('name'), NAME_MAX, '카드 이름')
    if not name:
        raise CardError('카드 이름을 넣어 주세요.')
    color = b.get('color') or COLORS[0]
    if not isinstance(color, str) or not COLOR_RE.fullmatch(color):
        raise CardError('색이 올바르지 않아요.')
    aliases = _words(b.get('aliases', []), ALIASES_MAX, '알림 속 카드 이름')
    if not aliases:
        raise CardError('결제 알림 속 카드 이름을 하나 이상 넣어 주세요.')
    basis = b.get('basis', 'prev')
    start_day = b.get('start_day', 1)
    if basis not in ('prev', 'this') or b.get('mode', 'amount') not in ('amount', 'benefit'):
        raise CardError('잘못된 요청입니다.')
    if type(start_day) is not int or not 1 <= start_day <= 28:
        raise CardError('실적 기간 시작일은 1~28일이에요.')
    tiers = []
    for t in b.get('tiers') or []:
        if not isinstance(t, dict):
            raise CardError('구간이 올바르지 않아요.')
        amount = _amount(t.get('amount'), '구간 금액')
        if amount <= 0:
            raise CardError('구간 금액을 넣어 주세요.')
        tiers.append({'amount': amount, 'note': _text(t.get('note'), NOTE_MAX, '구간 혜택')})
    if len(tiers) > TIERS_MAX:
        raise CardError(f'구간은 {TIERS_MAX}개까지예요.')
    if len({t['amount'] for t in tiers}) != len(tiers):
        raise CardError('같은 금액의 구간이 있어요.')
    benefits = []
    for x in b.get('benefits') or []:
        if not isinstance(x, dict):
            raise CardError('혜택이 올바르지 않아요.')
        bname = _text(x.get('name'), NAME_MAX, '혜택 이름')
        if not bname:
            raise CardError('혜택 이름을 넣어 주세요.')
        rate = x.get('rate', 0)
        if type(rate) not in (int, float) or not 0 <= rate <= 100:
            raise CardError('할인율은 0~100%예요.')
        benefits.append({'name': bname, 'icon': _text(x.get('icon'), 4, '아이콘'), 'min': _amount(x.get('min', 0), '필요한 실적'),
                         'shops': _words(x.get('shops', []), SHOPS_MAX, '할인 가게'), 'all': x.get('all') is True, 'rate': rate,
                         'min_pay': _amount(x.get('min_pay', 0), '최소 결제금액'),
                         'fixed': _amount(x.get('fixed', 0), '할인 금액'), 'limit': _amount(x.get('limit', 0), '월 한도'),
                         'limit_by': 'spend' if x.get('limit_by') == 'spend' else 'discount',
                         'after_rate': _after_rate(x),
                         'note': _text(x.get('note'), NOTE_MAX, '메모')})
    if len(benefits) > BENEFITS_MAX:
        raise CardError(f'혜택은 {BENEFITS_MAX}개까지예요.')
    if len({x['name'] for x in benefits}) != len(benefits):
        raise CardError('같은 이름의 혜택이 있어요.')
    # 예전 mode 칸: 이제 구간과 혜택을 함께 쓰므로 들어온 값과 상관없이 혜택만 있으면 'benefit', 아니면 'amount'로 남김
    mode = 'benefit' if benefits and not tiers else 'amount'
    # 전월 실적을 못 채워도 혜택 세기: 칸이 없는 요청(예전 화면)이면 저장된 값을 그대로 둠
    extra = {'count_always': 1 if b['count_always'] is True else 0} if 'count_always' in b else {}
    # 혜택에 안 맞는 알림을 모을 이름: 칸이 없는 요청이면 그대로 둠
    if 'other_label' in b:
        extra['other_label'] = _text(b['other_label'], NAME_MAX, '모을 이름')
    # 실적에서 뺄 묶음: 칸이 없는 요청(예전 화면)이면 그대로 둠
    if 'exclude_words' in b:
        extra['exclude_words'] = json.dumps(_words(b['exclude_words'], SHOPS_MAX, '실적에서 뺄 묶음', WORD_MAX, _clean_word), ensure_ascii=False)
    # 카드값 결제 (card_bills.py): 칸이 없는 요청(예전 화면)이면 그대로 둠. 통장이 내 것인지는 add_card·edit_card에서
    if 'pay_day' in b:
        pay_day, start, lag, bank = b.get('pay_day') or 0, b.get('bill_start') or 0, b.get('bill_lag') or 1, b.get('bank_id')
        if type(pay_day) is not int or not 0 <= pay_day <= 31:
            raise CardError('결제일은 1~31일이에요.')
        if type(start) is not int or not 0 <= start <= 31:
            raise CardError('이용 기간 시작일은 1~31일이에요.')
        if lag not in (1, 2):
            raise CardError('잘못된 요청입니다.')
        if bank is not None and type(bank) is not int:
            raise CardError('잘못된 요청입니다.')
        extra.update(pay_day=pay_day, bill_start=start, bill_lag=lag, bank_id=bank)
    return {**extra, 'name': name, 'color': color, 'aliases': json.dumps(aliases, ensure_ascii=False), 'basis': basis, 'start_day': start_day,
            'mode': mode, 'tiers': json.dumps(sorted(tiers, key=lambda t: t['amount']), ensure_ascii=False),
            'benefits': json.dumps(benefits, ensure_ascii=False),
            'excludes': json.dumps(_words(b.get('excludes', []), SHOPS_MAX, '실적에서 뺄 가게'), ensure_ascii=False),
            'minus_cancel': 0 if b.get('minus_cancel') is False else 1, 'skip_benefit': 1 if b.get('skip_benefit') is True else 0}


def _own_card(conn, user, card_id):
    if type(card_id) is not int or not conn.execute("SELECT 1 FROM cards WHERE id = ? AND user_id = ?", (card_id, user['id'])).fetchone():
        raise CardError('없는 카드예요.')


def _own_bank(conn, user, v):
    if v.get('bank_id') is not None and not conn.execute("SELECT 1 FROM card_banks WHERE id = ? AND user_id = ?",
                                                         (v['bank_id'], user['id'])).fetchone():
        raise CardError('없는 통장이에요. 다시 열어 주세요.')


def add_card(user, b):
    v = _clean(b)
    with _db() as conn, conn:
        _own_bank(conn, user, v)
        if conn.execute("SELECT COUNT(*) FROM cards WHERE user_id = ?", (user['id'],)).fetchone()[0] >= CARDS_MAX:
            raise CardError(f'카드는 {CARDS_MAX}장까지예요.')
        pos = conn.execute("SELECT COALESCE(MAX(position), -1) + 1 FROM cards WHERE user_id = ?", (user['id'],)).fetchone()[0]
        now = _now()
        cols = ', '.join(v)
        return conn.execute(f"INSERT INTO cards(user_id, {cols}, position, created_at, updated_at) VALUES(?, {', '.join('?' * len(v))}, ?, ?, ?)",
                            (user['id'], *v.values(), pos, now, now)).lastrowid


def edit_card(user, card_id, b):
    v = _clean(b)
    with _db() as conn, conn:
        _own_card(conn, user, card_id)
        _own_bank(conn, user, v)
        sets = ', '.join(f'{k} = ?' for k in v)
        conn.execute(f"UPDATE cards SET {sets}, updated_at = ? WHERE id = ?", (*v.values(), _now(), card_id))


def delete_card(user, card_id):
    with _db() as conn, conn:
        _own_card(conn, user, card_id)
        conn.execute("DELETE FROM cards WHERE id = ?", (card_id,))
        conn.execute("UPDATE card_payments SET assigned = NULL WHERE user_id = ? AND assigned = ?", (user['id'], card_id))


def reorder(user, ids):
    if not isinstance(ids, list) or not all(type(i) is int for i in ids):
        raise CardError('잘못된 요청입니다.')
    with _db() as conn, conn:
        mine = {r['id'] for r in conn.execute("SELECT id FROM cards WHERE user_id = ?", (user['id'],))}
        if set(ids) != mine or len(ids) != len(mine):
            raise CardError('카드 목록이 바뀌었어요. 다시 열어 주세요.')
        for pos, cid in enumerate(ids):
            conn.execute("UPDATE cards SET position = ? WHERE id = ?", (pos, cid))


def _own_pay(conn, user, pay_id):
    if type(pay_id) is not int or not conn.execute("SELECT 1 FROM card_payments WHERE id = ? AND user_id = ?",
                                                  (pay_id, user['id'])).fetchone():
        raise CardError('없는 결제예요.')


def assign(user, pay_id, card_id):
    """결제를 다른 카드로 (card_id: 카드 id · 0 카드 없음 · None 알림 이름대로)"""
    with _db() as conn, conn:
        _own_pay(conn, user, pay_id)
        if card_id not in (None, 0):
            _own_card(conn, user, card_id)
        conn.execute("UPDATE card_payments SET assigned = ? WHERE id = ?", (card_id, pay_id))


def set_excluded(user, pay_id, excluded):
    """실적에서 빼기(True)·넣기(False)·설정대로(None)"""
    if excluded not in (True, False, None):
        raise CardError('잘못된 요청입니다.')
    with _db() as conn, conn:
        _own_pay(conn, user, pay_id)
        conn.execute("UPDATE card_payments SET excluded = ? WHERE id = ?", (None if excluded is None else int(excluded), pay_id))


def add_exclude_word(user, card_id, word):
    """결제 알림 글에서 고른 낱말 묶음을 그 카드의 '실적에서 뺄 묶음'에 더함 (이미 있으면 그대로)"""
    w = _text(_clean_word(word), WORD_MAX, '실적에서 뺄 묶음') if isinstance(word, str) else ''
    if not w:
        raise CardError('뺄 낱말을 골라 주세요.')
    with _db() as conn, conn:
        _own_card(conn, user, card_id)
        words = json.loads(conn.execute("SELECT exclude_words FROM cards WHERE id = ?", (card_id,)).fetchone()[0] or '[]')
        if any(_key(x) == _key(w) for x in words):
            return
        if len(words) >= SHOPS_MAX:
            raise CardError(f'실적에서 뺄 묶음은 {SHOPS_MAX}개까지예요.')
        conn.execute("UPDATE cards SET exclude_words = ?, updated_at = ? WHERE id = ?",
                     (json.dumps(words + [w], ensure_ascii=False), _now(), card_id))


KEEP = object()   # set_manual: 쓴 금액은 그대로 두기


def set_manual(user, card_id, month, amount=KEEP, discounts=None):
    """그 카드의 그 달(YYYY-MM) 실적 기간에 지금까지 쓴 금액(amount)과 혜택마다 받은 할인(discounts {혜택 이름: 금액})을 직접 넣기.
    None이면 지우고 알림대로, amount KEEP·discounts에 없는 혜택은 그대로"""
    if not isinstance(month, str) or not MONTH_RE.fullmatch(month) or not 1 <= int(month[5:]) <= 12:
        raise CardError('달이 올바르지 않아요.')
    if amount is not KEEP and amount is not None:
        _amount(amount, '쓴 금액')
    if discounts is not None:
        if not isinstance(discounts, dict) or len(discounts) > BENEFITS_MAX:
            raise CardError('잘못된 요청입니다.')
        for v in discounts.values():
            if v is not None:
                _amount(v, '받은 할인')
    if amount is KEEP and not discounts:
        raise CardError('잘못된 요청입니다.')
    with _db() as conn, conn:
        _own_card(conn, user, card_id)
        card = next(c for c in _cards(conn, user['id']) if c['id'] == card_id)
        start = period(card, month)[0].isoformat()
        if start > date.today().isoformat():
            raise CardError('아직 시작하지 않은 기간이에요.')
        names = {b['name'] for b in card['benefits']}
        for name, v in (discounts or {}).items():
            # 지우기는 지금 설정에 없는 이름도 (이름을 바꾸기 전에 넣은 할인)
            if v is not None and name not in names:
                raise CardError('없는 혜택이에요. 다시 열어 주세요.')
        now = _now()
        if amount is None:
            conn.execute("DELETE FROM card_manual WHERE card_id = ? AND period = ?", (card_id, start))
        elif amount is not KEEP:
            conn.execute("""INSERT INTO card_manual(card_id, period, amount, set_at) VALUES(?, ?, ?, ?)
                            ON CONFLICT(card_id, period) DO UPDATE SET amount = excluded.amount, set_at = excluded.set_at""",
                         (card_id, start, amount, now))
        for name, v in (discounts or {}).items():
            if v is None:
                conn.execute("DELETE FROM card_benefit_manual WHERE card_id = ? AND period = ? AND name = ?", (card_id, start, name))
            else:
                conn.execute("""INSERT INTO card_benefit_manual(card_id, period, name, amount, set_at) VALUES(?, ?, ?, ?, ?)
                                ON CONFLICT(card_id, period, name) DO UPDATE SET amount = excluded.amount, set_at = excluded.set_at""",
                             (card_id, start, name, v, now))


def set_settings(user, b):
    with _db() as conn, conn:
        cur = _settings(conn, user['id'])
        new = {k: (b[k] is True) if k in b else cur[k] for k in SETTINGS}
        conn.execute("""INSERT INTO card_settings(user_id, line, goal, home, deadline, discount) VALUES(?, ?, ?, ?, ?, ?)
                        ON CONFLICT(user_id) DO UPDATE SET line = excluded.line, goal = excluded.goal, home = excluded.home,
                                                           deadline = excluded.deadline, discount = excluded.discount""",
                     (user['id'], int(new['line']), int(new['goal']), int(new['home']), int(new['deadline']), int(new['discount'])))
    return {'settings': new}


# ==========================================
# 할인 받음 알림 (휴대폰, FCM) · 카드 목록의 '받은 할인' 줄
# ==========================================
def recent_discount(card, today):
    """카드 목록에 보일 가장 최근 할인 알림 (RECENT_DISCOUNT_DAYS일 안에 온 것) 또는 None"""
    since = (today - timedelta(days=RECENT_DISCOUNT_DAYS - 1)).isoformat()
    recent = [n for n in card.get('notices', []) if (n['created_at'] or '')[:10] >= since]
    if not recent:
        return None
    n = max(recent, key=lambda n: (n['created_at'] or '', n['id']))
    return {'id': n['id'], 'amount': n['amount'], 'merchant': n['merchant'], 'used_on': n['used_on'],
            'time': n['used_time'] or (n['created_at'] or '')[11:16], 'created_at': n['created_at']}


def _notice_benefit(card, s, notice):
    """할인 알림이 붙은 혜택 (요약의 보이는 단계, summary와 같이 가게를 정한 혜택 먼저) 또는 None (기타 할인)"""
    pay = {'merchant': notice['merchant'], 'excluded': None}
    shown = [b for b in s['benefits'] if b['shown']]
    for all_shops in (False, True):
        hit = next((b for b in shown if bool(b.get('all')) == all_shops and _benefit_hit(card, b, pay)), None)
        if hit:
            return hit
    return None


def _pct(v):
    return f'{v:g}'


def discount_message(user_id, discount_id, today=None):
    """할인 받음 알림 {title, body} (설정을 껐거나 알림이 없으면 None)"""
    today = today or date.today()
    with _db() as conn:
        if not _settings(conn, user_id)['discount']:
            return None
        n = conn.execute("SELECT * FROM card_discounts WHERE id = ? AND user_id = ?", (discount_id, user_id)).fetchone()
        if not n:
            return None
        n = dict(n)
        cards = _cards(conn, user_id)
        pays = _pays(conn, user_id)
    paid = f" {_won(n['pay_amount'])} 결제" if n['pay_amount'] else ''
    cid = match_card(cards, {'assigned': None, 'card': n['card'], 'source': n['source'], 'raw': n['raw']})
    card = next((c for c in cards if c['id'] == cid), None)
    if not card:
        name = n['card'] or n['source']
        return {'title': f"💸 {name + ' ' if name else ''}{_won(n['amount'])} 할인 받음", 'body': f"{n['merchant'] or '할인'}{paid}"}
    try:
        month = month_of(card, date.fromisoformat(n['used_on']))
    except ValueError:
        month = month_of(card, today)
    mine = [p for p in pays if match_card(cards, p) == cid]
    s = summary(card, mine, month, today)
    label = '이번 달' if month == month_of(card, today) else f'{int(month[5:])}월'
    b = _notice_benefit(card, s, n)
    head = f"{n['merchant'] or '할인'}{paid}"
    if b and b.get('limit') and b.get('after_rate') and b['discount'] >= b['limit']:
        line = f"{label} 받은 할인 {b['discount']:,} / {_won(b['limit'])} · 한도 다 씀 · {_pct(b['after_rate'])}% 할인 중 (+{_won(b['after_discount'])})"
    elif b and b.get('limit'):
        left = max(0, b['limit'] - b['discount'])
        rest = f"{_won(left)} 남음" if left else '한도 다 채움'
        line = f"{label} 받은 할인 {b['discount']:,} / {_won(b['limit'])} · {rest}"
    elif b:
        line = f"{label} 받은 할인 {_won(b['discount'])}"
    else:
        line = f"{label} {s['other_label']} {_won(s['other_discount'])}"
    return {'title': f"💸 {card['name']} {_won(n['amount'])} 할인 받음",
            'body': f"{head} · {b['name'] if b else s['other_label']}\n{line}"}


def to_phones(message, phones):
    """카드 알림 하나 {title, body}를 휴대폰 [(토큰, 가계부 변경 알림을 켰는지)]에 맞춰 [{title, body, tokens, channel, data}]로.
    켠 휴대폰: 가계부 알림 칸(ledger_change), 누르면 가계부. 끈 휴대폰: 회원 알림 칸(user_alert), 누르면 홈
    (가계부 알림을 끈 앱은 앞에 떠 있을 때 온 'ledger' 종류를 버리고, 'charger' 종류는 스위치와 상관없이 띄움: DutyPush.java)"""
    on, off = (sorted({t for t, ledger in phones if ledger is want}) for want in (True, False))
    return ([{**message, 'tokens': on, 'channel': 'ledger_change', 'data': {'kind': 'ledger'}}] if on else []) + (
        [{**message, 'tokens': off, 'channel': 'user_alert', 'data': {'kind': 'charger'}}] if off else [])


def discount_due(user_id, discount_id, today=None):
    """보낼 할인 받음 알림 [{title, body, tokens, channel, data}]: 그 사람의 휴대폰에"""
    import duty_push   # duty_push → ledger → cards 순서로 불러서 여기서
    with _db() as conn:
        phones = [(t, ledger) for t, uid, ledger in duty_push.card_recipients(conn) if uid == user_id]
    if not phones:
        return []
    m = discount_message(user_id, discount_id, today)
    return to_phones(m, phones) if m else []


def discount_push(user_id, discount_id):
    """할인 알림을 받은 때 (ledger.receive_hook_detail): 따로 스레드에서 보냄 (연결 주소 답을 늦추지 않게)"""
    def run():
        import duty_push
        try:
            duty_push.send(discount_due(user_id, discount_id), DISCOUNT_LABEL)
        except Exception as e:
            log_msg(f"[{DISCOUNT_LABEL}] 오류: {short_err(e)}", "ERROR")
    threading.Thread(target=run, daemon=True, name='card-discount-push').start()


# ==========================================
# 실적 마감 알림 (휴대폰, FCM)
# ==========================================
def deadline_message(items):
    """마감 알림 하나 {title, body}: [(카드, 요약)] (마감 가까운 것부터)"""
    if len(items) == 1:
        c, s = items[0]
        d = days_to_end(s)
        title = '💳 카드 실적 오늘 마감' if d == 0 else f'💳 카드 실적 마감 {d}일 전'
        end = date.fromisoformat(s['end'])
        return {'title': title, 'body': f"{c['name']} · {_short(s['next'])}까지 {_won(s['left'])} 남음 ({_md(end)}까지)"}
    lines = [f"{c['name']} · {'오늘 마감' if days_to_end(s) == 0 else f'D-{days_to_end(s)}'} · {_short(s['next'])}까지 {_won(s['left'])}"
             for c, s in items]
    return {'title': '💳 카드 실적 마감이 다가와요', 'body': '\n'.join(lines)}


def deadline_due(now=None):
    """보낼 마감 알림 [{title, body, tokens, channel, data}]. 마감 DEADLINE_DAYS일 전부터, DEADLINE_HOUR시가 지나고,
    다음 실적까지 DEADLINE_LEFT원 이하 남은 카드. 휴대폰이 있는 사람만, 돌려준 것은 보낸 것으로 기억함 (기간마다 한 번)"""
    import duty_push   # duty_push → ledger → cards 순서로 불러서 여기서
    now = now or datetime.now()
    if now.hour < DEADLINE_HOUR:
        return []
    today = now.date()
    messages = []
    with _db() as conn, conn:
        phones = {}
        for t, uid, ledger in duty_push.card_recipients(conn):
            phones.setdefault(uid, []).append((t, ledger))
        for uid in sorted(phones):
            if not _settings(conn, uid)['deadline']:
                continue
            cards = _cards(conn, uid)
            if not cards:
                continue
            due = []
            for c, s in _current(cards, _pays(conn, uid), today):
                d = days_to_end(s)
                if not s['next'] or d is None or d > DEADLINE_DAYS or not 0 < s['left'] <= DEADLINE_LEFT:
                    continue
                if conn.execute("SELECT 1 FROM card_deadline_sent WHERE card_id = ? AND period = ?", (c['id'], s['start'])).fetchone():
                    continue
                due.append((c, s))
            if not due:
                continue
            for c, s in due:
                conn.execute("INSERT OR IGNORE INTO card_deadline_sent(card_id, period, sent_at) VALUES(?, ?, ?)", (c['id'], s['start'], _now()))
            due.sort(key=lambda x: (days_to_end(x[1]), x[1]['left']))
            messages += to_phones(deadline_message(due), phones[uid])
    return messages


def _deadline_loop():
    import duty_push
    while True:
        time.sleep(DEADLINE_CHECK_SECONDS)
        try:
            duty_push.send(deadline_due(), DEADLINE_LABEL)
        except Exception as e:
            log_msg(f"[{DEADLINE_LABEL}] 오류: {short_err(e)}", "ERROR")


def start():
    """웹서버가 켜질 때 한 번 (실적 마감 알림을 살피는 스레드)"""
    threading.Thread(target=_deadline_loop, daemon=True, name='card-deadline').start()
