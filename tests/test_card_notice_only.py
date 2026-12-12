"""할인은 카드사 알림으로만 세기 (cards.notice_only): 할인 알림이 한 번이라도 온 카드는 처음부터 켬.
켜면 할인율로 어림하지 않고 알림 금액(+ 직접 넣은 할인)만, 알림이 안 온 혜택 결제는 '할인 알림 기다리는 중'.
혜택에 안 맞는 알림은 카드에서 정한 이름(비우면 '그 밖에 받은 할인') 아래 이용처별로"""
import common  # noqa
import os, tempfile
from datetime import date, timedelta
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL')
import storage, ledger, cards

storage.init_db()
ledger.signup('지은', 'pw1234'); ledger.approve(ledger.people()['pending'][0]['id'])
user = ledger.people()['members'][-1]
uid = user['id']
today = date.today()
day = today.isoformat()
body = {'name': '삼성카드', 'aliases': ['삼성카드'], 'basis': 'this', 'start_day': 1, 'skip_benefit': True,
        'benefits': [{'name': '쿠팡 3%', 'min': 0, 'shops': ['쿠팡'], 'rate': 3, 'limit': 10000},
                     {'name': '스타벅스 30%', 'min': 0, 'shops': ['스타벅스'], 'rate': 30, 'limit': 30000, 'limit_by': 'spend'}]}
cid = cards.add_card(user, body)


def pay(amount, merchant, used_on=day, hhmm='10:00'):
    with storage._db() as conn, conn:
        return conn.execute("""INSERT INTO card_payments(user_id, amount, merchant, card, source, raw, used_on, used_time, is_cancel, created_at)
            VALUES(?, ?, ?, '삼성카드', '삼성카드', 'x', ?, ?, 0, ?)""", (uid, amount, merchant, used_on, hhmm, storage._now())).lastrowid


def notice(amount, pay_amount, merchant):
    with storage._db() as conn, conn:
        conn.execute("""INSERT INTO card_discounts(user_id, amount, pay_amount, merchant, card, source, raw, used_on, used_time, created_at)
            VALUES(?, ?, ?, ?, '삼성카드', '', 'n', ?, '10:00', ?)""", (uid, amount, pay_amount, merchant, day, storage._now()))


def get():
    c = next(c for c in cards.state(user)['cards'] if c['id'] == cid)
    return c, {b['name']: b for b in c['summary']['benefits']}, {p['id']: p for p in c['payments']}


cp = pay(10880, '쿠팡')
sb = pay(3600, '스타벅스_주문')
# 할인 알림이 아직 없으면 지금처럼 어림
c, bens, by = get()
assert c['notice_only'] is False and by[cp]['est_discount'] == 326 and by[sb]['est_discount'] == 1080, (c['notice_only'], by[cp], by[sb])

# 할인 알림이 한 번 오면 알림으로만: 쿠팡은 알림 금액, 스타벅스는 알림이 없어 할인 0 (이용금액 막대는 결제로)
notice(326, 10880, '나이스정보통신(주)[쿠팡]')
c, bens, by = get()
assert c['notice_only'] is True and c['summary']['notice_only'] is True
assert bens['쿠팡 3%']['discount'] == 326 and bens['쿠팡 3%']['estimated'] == 0, bens['쿠팡 3%']
assert bens['스타벅스 30%']['discount'] == 0 and bens['스타벅스 30%']['spend'] == 3600, bens['스타벅스 30%']
assert by[cp]['discount'] == 326 and by[cp]['await_notice'] is None, by[cp]
assert by[sb]['est_discount'] is None and by[sb]['await_notice'] == 'wait', by[sb]
old = pay(5000, '스타벅스', (today - timedelta(days=3)).isoformat()) if today.day > 3 else None
if old:
    assert get()[2][old]['await_notice'] == 'none'

# 스타벅스 알림이 오면 알림 금액 그대로 (30% 계산과 달라도)
notice(1000, 3600, '스타벅스')
c, bens, by = get()
assert bens['스타벅스 30%']['discount'] == 1000 and by[sb]['discount'] == 1000 and by[sb]['await_notice'] is None, (bens['스타벅스 30%'], by[sb])

# 혜택에 안 맞는 알림은 이용처별로, 이름은 비우면 '그 밖에 받은 할인'
notice(1200, 40000, '네이버페이')
notice(300, 10000, '네이버페이')
notice(122, 6100, 'GS25역삼')
s = get()[0]['summary']
assert s['other_label'] == '그 밖에 받은 할인' and s['other_discount'] == 1622, s['other_label']
assert s['other_groups'] == [{'merchant': '네이버페이', 'amount': 1500, 'count': 2}, {'merchant': 'GS25역삼', 'amount': 122, 'count': 1}], s['other_groups']

# 카드에서 이름을 정하고, 알림으로만 세기를 끄면 다시 어림
cards.edit_card(user, cid, {**body, 'notice_only': False, 'other_label': '네이버·기타 할인'})
c, bens, by = get()
assert c['notice_only'] is False and c['summary']['other_label'] == '네이버·기타 할인'
assert by[sb]['await_notice'] is None
cards.edit_card(user, cid, {**body, 'notice_only': True})
c = get()[0]
assert c['notice_only'] is True and c['other_label'] == '네이버·기타 할인'   # 칸이 없는 요청은 이름을 그대로 둠

# 혜택마다 할인 세기를 '할인율로' (스타벅스처럼 알림이 안 오는 혜택): 카드는 알림으로만 세도 그 혜택은 어림
rate = {**body, 'notice_only': True, 'benefits': [body['benefits'][0], {**body['benefits'][1], 'count_by': 'rate'}]}
cards.edit_card(user, cid, rate)
assert [b['count_by'] for b in next(c for c in cards.state(user)['cards'] if c['id'] == cid)['benefits']] == ['notice', 'rate']
sb2 = pay(11000, '스타벅스 강남')   # 10,000원은 위 네이버 알림(결제금액 10,000원)과 같은 결제로 보여서 피함
c, bens, by = get()
assert by[sb2]['est_discount'] == 3300 and by[sb2]['await_notice'] is None, by[sb2]
assert bens['스타벅스 30%']['estimated'] >= 1 and bens['스타벅스 30%']['discount'] >= 3300, bens['스타벅스 30%']
cp2 = pay(20000, '쿠팡')
assert get()[2][cp2]['est_discount'] is None and get()[2][cp2]['await_notice'] == 'wait'   # 쿠팡은 그대로 알림대로
print('카드 알림으로만 세기 OK')
