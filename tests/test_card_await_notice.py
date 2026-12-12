"""할인 알림이 오기 전까지는 할인율로 어림하고, 알림이 뒤늦게 오면 그 결제는 알림 금액으로.
할인 알림이 한 번이라도 온 카드(notice_card)는 어림한 결제에 '알림 기다리는 중'(AWAIT_DAYS일 안) · '알림 안 옴'.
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
# 할인 알림이 온 적 없는 카드: 어림만, 기다리는 표시 없음
c, bens, by = get()
assert c['notice_card'] is False and by[cp]['est_discount'] == 326 and by[cp]['await_notice'] is None, by[cp]
assert by[sb]['est_discount'] == 1080 and by[sb]['await_notice'] is None, by[sb]

# 쿠팡 알림이 오면 그 결제는 알림 금액, 알림이 없는 스타벅스는 계속 어림 + '알림 기다리는 중'
notice(300, 10880, '나이스정보통신(주)[쿠팡]')
c, bens, by = get()
assert c['notice_card'] is True and c['summary']['notice_card'] is True
assert by[cp]['discount'] == 300 and by[cp]['est_discount'] is None and by[cp]['await_notice'] is None, by[cp]
assert bens['쿠팡 3%']['discount'] == 300 and bens['쿠팡 3%']['estimated'] == 0, bens['쿠팡 3%']
assert by[sb]['est_discount'] == 1080 and by[sb]['await_notice'] == 'wait', by[sb]
assert bens['스타벅스 30%']['discount'] == 1080 and bens['스타벅스 30%']['spend'] == 3600, bens['스타벅스 30%']
if today.day > 3:   # 이틀이 지나도 알림이 없으면 '알림 안 옴' (어림은 그대로)
    old = pay(5000, '쿠팡', (today - timedelta(days=3)).isoformat())
    p = get()[2][old]
    assert p['est_discount'] == 150 and p['await_notice'] == 'none', p

# 스타벅스 알림이 뒤늦게 오면 그 결제는 알림 금액으로 (어림 대신)
notice(1000, 3600, '스타벅스')
c, bens, by = get()
assert by[sb]['discount'] == 1000 and by[sb]['est_discount'] is None and by[sb]['await_notice'] is None, by[sb]
assert bens['스타벅스 30%']['spend'] == 3600 and bens['스타벅스 30%']['estimated'] == 0, bens['스타벅스 30%']

# 받은 할인을 직접 넣은 뒤엔 넣기 전 결제에 기다리는 표시를 안 붙임
sb2 = pay(11000, '스타벅스 강남')
assert get()[2][sb2]['await_notice'] == 'wait'
cards.set_manual(user, cid, day[:7], discounts={'스타벅스 30%': 14600})   # 이용금액 14,600원 (결제와 같은 때라 넣은 금액에 듦)
p = get()[2][sb2]
assert p['in_manual'] is False and p['est_discount'] == 3300 and p['await_notice'] is None, p

# 혜택에 안 맞는 알림은 이용처별로, 이름은 비우면 '그 밖에 받은 할인'
notice(1200, 40000, '네이버페이')
notice(300, 10000, '네이버페이')
notice(122, 6100, 'GS25역삼')
s = get()[0]['summary']
assert s['other_label'] == '그 밖에 받은 할인' and s['other_discount'] == 1622, s['other_label']
assert s['other_groups'] == [{'merchant': '네이버페이', 'amount': 1500, 'count': 2}, {'merchant': 'GS25역삼', 'amount': 122, 'count': 1}], s['other_groups']
cards.edit_card(user, cid, {**body, 'other_label': '네이버·기타 할인'})
assert get()[0]['summary']['other_label'] == '네이버·기타 할인'
cards.edit_card(user, cid, body)
assert get()[0]['other_label'] == '네이버·기타 할인'   # 칸이 없는 요청은 이름을 그대로 둠
print('카드 알림 기다리기 OK')
