"""이용금액 한도 혜택 (limit_by 'spend', 스타벅스 '이용금액 3만 원까지 30%'):
이용금액(취소는 뺌)을 한도까지 쌓아 할인율만큼이 할인. 요약의 limit는 최대 할인, spend·spend_limit는 이용금액.
결제마다 어림은 한도 안에 든 부분만, 직접 넣는 값은 이용금액, 이용 한도를 다 쓴 뒤 결제는 실적으로"""
import common  # noqa
import os, tempfile
from datetime import date
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL')
import storage, ledger, cards

storage.init_db()
ledger.signup('지은', 'pw1234'); ledger.approve(ledger.people()['pending'][0]['id'])
user = ledger.people()['members'][-1]
uid = user['id']
today = date.today()
day = today.isoformat()
month = cards.month_of({'start_day': 1}, today)
cid = cards.add_card(user, {'name': '삼성카드', 'aliases': ['삼성카드'], 'basis': 'this', 'start_day': 1, 'skip_benefit': True,
                            'tiers': [{'amount': 1000000, 'note': ''}],
                            'benefits': [{'name': '스타벅스 30%', 'min': 0, 'shops': ['스타벅스'], 'rate': 30, 'limit': 30000, 'limit_by': 'spend'},
                                         {'name': '쿠팡 3%', 'min': 0, 'shops': ['쿠팡'], 'rate': 3, 'limit': 5000}]})
stored = next(c for c in cards.state(user)['cards'] if c['id'] == cid)
assert stored['benefits'][0]['limit_by'] == 'spend' and stored['benefits'][1]['limit_by'] == 'discount', stored['benefits']


def pay(amount, merchant, hhmm, cancel=0):
    with storage._db() as conn, conn:
        return conn.execute("""INSERT INTO card_payments(user_id, amount, merchant, card, source, raw, used_on, used_time, is_cancel, created_at)
            VALUES(?, ?, ?, '삼성카드', '삼성카드', 'x', ?, ?, ?, ?)""", (uid, amount, merchant, day, hhmm, cancel, storage._now())).lastrowid


def get():
    c = next(c for c in cards.state(user)['cards'] if c['id'] == cid)
    return c, {b['name']: b for b in c['summary']['benefits']}, {p['id']: p for p in c['payments']}


a = pay(12000, '스타벅스_주문', '09:00')
b = pay(14000, '스타벅스 강남점', '10:00')
c, bens, by = get()
sb = bens['스타벅스 30%']
assert sb['spend'] == 26000 and sb['spend_limit'] == 30000 and sb['limit'] == 9000, sb
assert sb['discount'] == 7800, sb                        # 26,000 × 30%
assert bens['쿠팡 3%']['spend'] is None and bens['쿠팡 3%']['limit'] == 5000
assert by[a]['est_discount'] == 3600 and by[b]['est_discount'] == 4200, (by[a], by[b])

# 한도를 넘기는 결제는 한도 안에 든 4,000원만 할인, 할인 합계는 최대 9,000원
x = pay(6000, '스타벅스', '11:00')
c, bens, by = get()
assert bens['스타벅스 30%']['spend'] == 32000 and bens['스타벅스 30%']['discount'] == 9000, bens['스타벅스 30%']
assert by[x]['est_discount'] == 1200, by[x]
assert not by[x]['over_limit'] and by[x]['perf'] == 0     # 할인을 조금이라도 받은 결제는 그대로 실적에서 뺌

# 이용 한도를 다 쓴 뒤 결제는 할인 없이 실적으로
y = pay(5000, '스타벅스', '12:00')
c, bens, by = get()
assert by[y]['est_discount'] is None and by[y]['over_limit'] and by[y]['perf'] == 5000, by[y]

# 취소는 이용금액에서 빠짐: 그 뒤 결제는 한도 안에 든 만큼 다시 할인 (취소 전 결제 y는 그대로 한도 넘음)
pay(6000, '스타벅스', '13:00', cancel=1)
z = pay(10000, '스타벅스', '14:00')
c, bens, by = get()
sb = bens['스타벅스 30%']
assert sb['spend'] == 41000 and sb['discount'] == 9000, sb        # 한도를 넘은 결제도 이용금액에는 듦
assert by[z]['est_discount'] is None and by[z]['over_limit'], by[z]   # 취소 뒤에도 31,000원이라 한도 위

# 직접 넣는 값은 이용금액: 15,300원 넣으면 할인 4,590원, 넣기 전 결제는 넣은 값에 든 것으로 (결제 줄 어림은 그대로 보임)
cards.set_manual(user, cid, month, discounts={'스타벅스 30%': 15300})
c, bens, by = get()
sb = bens['스타벅스 30%']
assert sb['spend'] == 15300 and sb['discount'] == 4590 and sb['alert_spend'] == 41000, sb
assert by[a]['est_discount'] == 3600, by[a]
after = pay(20000, '스타벅스', '15:00')
with storage._db() as conn, conn:   # 넣은 때와 같은 초에 들어오면 넣은 값에 든 것으로 보므로 1초 뒤로
    conn.execute("UPDATE card_payments SET created_at = '9999-12-31 00:00:00' WHERE id = ?", (after,))
c, bens, by = get()
sb = bens['스타벅스 30%']
assert sb['spend'] == 35300 and sb['discount'] == 9000, sb
assert by[after]['est_discount'] == 4410 and not by[after]['over_limit'], by[after]   # 한도까지 남은 14,700원 × 30%

# 홈 화면 혜택 한도도 카드 탭처럼 이용금액 / 이용 한도 (3만 원), 받은 할인은 discount로
h = next(x for x in cards.home(user)['cards'] if x['id'] == cid)
hb = next(x for x in h['benefits'] if x['name'] == '스타벅스 30%')
assert hb['spend'] and hb['limit'] == 30000 and hb['used'] == 35300 and hb['left'] == 0 and hb['discount'] == 9000, hb

# 예전 혜택(limit_by 없음)은 할인 금액 한도
assert cards.spend_limited({'limit': 1}) is False and cards.max_discount({'limit': 5000, 'rate': 3}) == 5000
print('카드 이용금액 한도 OK')
