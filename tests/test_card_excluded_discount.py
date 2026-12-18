"""실적에서 빠진 결제는 할인에서도 빠짐 (cards.perf_dropped · counted_notices):
할인 가게 혜택에서도 직접 뺀 결제·실적에서 뺄 가게 결제는 어림·받은 할인·한도에 안 들고, 그 결제에 온 카드사 할인 알림도 안 셈.
'할인받은 결제 빼기'로 빠진 결제는 그대로 할인을 셈"""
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


def put(alias, amount, shop, hhmm, excluded=None):
    with storage._db() as conn, conn:
        return conn.execute("""INSERT INTO card_payments(user_id, amount, merchant, card, source, raw, used_on, used_time, is_cancel, excluded, created_at)
            VALUES(?, ?, ?, ?, '', 'x', ?, ?, 0, ?, ?)""", (uid, amount, shop, alias, day, hhmm, excluded, storage._now())).lastrowid


def notice(alias, amount, pay_amount, shop):
    with storage._db() as conn, conn:
        conn.execute("""INSERT INTO card_discounts(user_id, amount, pay_amount, merchant, card, source, raw, used_on, created_at)
            VALUES(?, ?, ?, ?, ?, '', 'n', ?, ?)""", (uid, amount, pay_amount, shop, alias, day, storage._now()))


def look(cid):
    c = next(c for c in cards.state(user)['cards'] if c['id'] == cid)
    return c['summary'], {p['id']: p for p in c['payments']}


# ---- 할인 가게 혜택 + 모든 가게 혜택: 직접 뺀 결제(알림 옴) · 뺄 가게(상품권) 결제는 할인 없음,
#      뺄 가게지만 직접 실적에 넣은 결제·보통 결제는 할인
shop = card('삼성 iD', '삼성카드', [{'name': '스타벅스 10%', 'min': 0, 'shops': ['스타벅스'], 'rate': 10, 'limit': 50000},
                                   {'name': '1% 적립', 'min': 0, 'all': True, 'shops': [], 'rate': 1}],
            excludes=['상품권'])
ok = put('삼성카드', 10000, '스타벅스 강남', '09:00')
off = put('삼성카드', 20000, '스타벅스 역삼', '10:00', excluded=1)
notice('삼성카드', 2000, 20000, '스타벅스 역삼')
gift = put('삼성카드', 30000, '컬쳐랜드 상품권', '11:00')
back_in = put('삼성카드', 40000, '해피머니 상품권', '12:00', excluded=0)   # 뺄 가게지만 직접 실적에 넣은 결제
s, by = look(shop)
star, one = s['benefits']
assert by[ok]['est_discount'] == 1000, by[ok]
assert by[off]['discount'] is None and by[off]['est_discount'] is None, by[off]
assert by[off]['no_discount'] == {'why': 'excluded', 'value': None}, by[off]
assert by[gift]['est_discount'] is None and by[gift]['no_discount'] == {'why': 'excluded', 'value': None}, by[gift]
assert by[back_in]['est_discount'] == 400, by[back_in]
assert star['discount'] == 1000 and star['notices'] == 0, star
assert one['discount'] == 500, one   # 스타벅스 10,000원의 1% + 직접 넣은 상품권 40,000원의 1% (뺀 결제·뺄 가게는 안 셈)
assert s['other_discount'] == 0, s['other_discount']

# ---- 결제를 못 찾은 알림이라도 이용처가 뺄 가게면 안 셈 (기타 할인으로도 안 감)
notice('삼성카드', 700, 70000, '문화상품권 판교')
s, _ = look(shop)
assert s['benefits'][0]['discount'] == 1000 and s['other_discount'] == 0, (s['benefits'][0], s['other_discount'])

# ---- 뺄 가게가 할인 가게 혜택의 가게와 겹치면 (혜택 가게는 실적에서 빼기) 할인은 그대로 셈, 실적에서는 빠짐
same = card('신한 Deep', '신한카드', [{'name': '스타벅스 30%', 'min': 0, 'shops': ['스타벅스'], 'rate': 30, 'limit': 3000}],
            excludes=['스타벅스'])
sb = put('신한카드', 5000, '스타벅스_주문', '09:00')
notice('신한카드', 1500, 5000, '스타벅스_주문')
s, by = look(same)
assert by[sb]['perf'] == 0 and by[sb]['discount'] == 1500, by[sb]
assert s['benefits'][0]['discount'] == 1500 and s['benefits'][0]['notices'] == 1, s['benefits'][0]

# ---- '할인받은 결제 빼기': 실적에서는 빠져도 할인은 셈
skip = card('현대 M', '현대카드', [{'name': '쿠팡 5%', 'min': 0, 'shops': ['쿠팡'], 'rate': 5, 'limit': 10000}], skip_benefit=True)
cp = put('현대카드', 20000, '쿠팡', '09:00')
s, by = look(skip)
assert by[cp]['perf'] == 0 and by[cp]['est_discount'] == 1000, by[cp]
assert s['benefits'][0]['discount'] == 1000, s['benefits'][0]

print('실적 제외 결제는 할인도 제외 OK')
