"""할인 알림도 어림도 없는 결제의 할인 없는 까닭 (cards.pay_no_discount → payments[].no_discount, 카드 목록의 '할인 없음 (…)' 줄):
취소 · 혜택 없는 카드 · 할인 가게 아님 · 실적 제외 결제(모든 가게 혜택) · 실적 못 채움 · 최소 결제금액 · 한도 다 씀 · 그 밖"""
import common  # noqa
import os, tempfile
from datetime import date
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL')
import storage, ledger, cards

storage.init_db()
ledger.signup('지은', 'pw1234'); ledger.approve(ledger.people()['pending'][0]['id'])
user = ledger.people()['members'][-1]
uid = user['id']
day = date.today().isoformat()
cards.discount_push = lambda *a: None


def card(name, alias, benefits, **kw):
    return cards.add_card(user, {'name': name, 'aliases': [alias], 'basis': 'this', 'start_day': 1, 'benefits': benefits, **kw})


def put(alias, amount, shop, hhmm, cancel=0, excluded=None):
    with storage._db() as conn, conn:
        return conn.execute("""INSERT INTO card_payments(user_id, amount, merchant, card, source, raw, used_on, used_time, is_cancel, excluded, created_at)
            VALUES(?, ?, ?, ?, '', 'x', ?, ?, ?, ?, ?)""", (uid, amount, shop, alias, day, hhmm, cancel, excluded, storage._now())).lastrowid


def why(cid):
    c = next(c for c in cards.state(user)['cards'] if c['id'] == cid)
    return {p['id']: p['no_discount'] for p in c['payments']}, {p['id']: p for p in c['payments']}


# ---- 혜택 없는 카드
plain = card('현대 무혜택', '현대카드', [], tiers=[{'amount': 300000, 'note': ''}])
a = put('현대카드', 10000, '이마트', '09:00')
w, _ = why(plain)
assert w[a] == {'why': 'no_benefit', 'value': None}, w

# ---- 가게 혜택: 할인 가게 아님 · 취소 · 실적 못 채움 · 한도 다 씀 · 할인 받은 결제는 None
shop = card('삼성 iD', '삼성카드', [{'name': '스타벅스 30%', 'min': 0, 'shops': ['스타벅스'], 'rate': 30, 'limit': 3000},
                                   {'name': '쿠팡 10%', 'min': 300000, 'shops': ['쿠팡'], 'rate': 10, 'limit': 10000}])
mart = put('삼성카드', 20000, '이마트 역삼', '09:00')
back = put('삼성카드', 6000, '스타벅스 강남', '09:30', cancel=1)
coupang = put('삼성카드', 20000, '쿠팡', '10:00')
star1 = put('삼성카드', 10000, '스타벅스 강남', '11:00')     # 3,000원 할인으로 한도 다 씀
star2 = put('삼성카드', 5000, '스타벅스 역삼', '12:00')
w, by = why(shop)
assert w[mart] == {'why': 'not_shop', 'value': None}, w[mart]
assert w[back] == {'why': 'cancel', 'value': None}, w[back]
assert w[coupang] == {'why': 'perf', 'value': 300000}, w[coupang]
assert by[star1]['est_discount'] == 3000 and w[star1] is None, (by[star1], w[star1])
assert by[star2]['est_discount'] is None and w[star2] == {'why': 'limit', 'value': None}, (by[star2], w[star2])

# ---- 모든 가게 혜택: 최소 결제금액 · 실적에서 뺀 결제 · 뺄 가게
alls = card('하나 원더', '하나카드', [{'name': '10% 할인', 'min': 0, 'all': True, 'shops': [], 'rate': 10, 'limit': 15000, 'min_pay': 10000}],
            excludes=['상품권'])
cu = put('하나카드', 5400, '씨유(CU)센트럴도원점', '09:09')
off = put('하나카드', 20000, '김밥천국', '10:00', excluded=1)
gift = put('하나카드', 50000, '컬쳐랜드 상품권', '11:00')
big = put('하나카드', 20000, '이마트', '12:00')
w, by = why(alls)
assert w[cu] == {'why': 'min_pay', 'value': 10000}, w[cu]
assert w[off] == {'why': 'excluded', 'value': None} and w[gift] == {'why': 'excluded', 'value': None}, (w[off], w[gift])
assert by[big]['est_discount'] == 2000 and w[big] is None, w[big]

# ---- 정액 혜택(할인율 없음)처럼 어림하지 않는 혜택 가게 결제는 그 밖
fixed = card('롯데 통신', '롯데카드', [{'name': '통신비', 'min': 0, 'shops': ['SK통신료'], 'fixed': 10000}])
sk = put('롯데카드', 73340, 'SK통신료', '09:13')
w, _ = why(fixed)
assert w[sk] == {'why': 'none', 'value': None}, w[sk]

print('할인 없는 까닭 OK')
