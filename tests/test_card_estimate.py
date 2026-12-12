"""어림 할인 (cards.pay_estimates): 할인 알림이 안 오는 카드(하나카드)의 결제마다 혜택 설정으로 어림한 할인.
할인율·월 한도, 가게를 정한 혜택 먼저, 할인 알림이 온 결제는 어림 대신 받은 할인, 취소는 어림 안 함, 실적이 모자란 혜택은 어림 안 함"""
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
cid = cards.add_card(user, {'notice_only': False, 'name': '하나 원더', 'aliases': ['하나카드'], 'basis': 'this', 'start_day': 1,
                            'benefits': [{'name': '편의점 10%', 'min': 0, 'shops': ['지에스25'], 'rate': 10, 'limit': 1500},
                                         {'name': '모든 가게 1%', 'min': 0, 'all': True, 'rate': 1},
                                         {'name': '배달 20%', 'min': 300000, 'shops': ['위대한상상'], 'rate': 20}]})


def pay(amount, merchant, hhmm, cancel=0):
    with storage._db() as conn, conn:
        return conn.execute("""INSERT INTO card_payments(user_id, amount, merchant, card, source, raw, used_on, used_time, is_cancel, created_at)
            VALUES(?, ?, ?, '하나카드', '하나Pay', 'x', ?, ?, ?, ?)""", (uid, amount, merchant, day, hhmm, cancel, storage._now())).lastrowid


gs1 = pay(8900, '지에스25칠산화성점', '10:00')
gs2 = pay(9000, '지에스25칠산화성점', '11:00')
mart = pay(40810, '(주)이마트칠성점', '12:00')
yo = pay(15000, '주식회사위대한상상', '13:00')
back = pay(9000, '지에스25칠산화성점', '14:00', cancel=1)
c = next(c for c in cards.state(user)['cards'] if c['id'] == cid)
by = {p['id']: p for p in c['payments']}
assert by[gs1]['est_discount'] == 890, by[gs1]
assert by[gs2]['est_discount'] == 610, by[gs2]        # 한도 1,500원까지
assert by[mart]['est_discount'] == 408, by[mart]      # 모든 가게 1%
assert by[yo]['est_discount'] == 150, by[yo]          # 배달 20%는 실적이 모자라 모든 가게 1%
assert by[back]['est_discount'] is None, by[back]     # 취소는 어림 안 함
assert all(p['discount'] is None for p in c['payments'])

# 할인 알림이 온 결제는 어림 대신 받은 할인 (그만큼 한도도 씀)
with storage._db() as conn, conn:
    conn.execute("""INSERT INTO card_discounts(user_id, amount, pay_amount, merchant, card, source, raw, used_on, used_time, created_at)
        VALUES(?, 1000, 8900, '지에스25', '하나카드', '', 'n', ?, '10:00', ?)""", (uid, day, storage._now()))
c = next(c for c in cards.state(user)['cards'] if c['id'] == cid)
by = {p['id']: p for p in c['payments']}
assert by[gs1]['discount'] == 1000 and by[gs1]['est_discount'] is None, by[gs1]
assert by[gs2]['est_discount'] == 500, by[gs2]

# 받은 할인을 직접 넣기 전에 들어온 결제도 어림은 보임 (한도는 넣은 금액과 따로, 그 결제들끼리만)
cards.set_manual(user, cid, cards.month_of({'start_day': 1}, today), discounts={'편의점 10%': 1500})
c = next(c for c in cards.state(user)['cards'] if c['id'] == cid)
by = {p['id']: p for p in c['payments']}
assert by[gs1]['discount'] == 1000, by[gs1]
assert by[gs2]['est_discount'] == 500, by[gs2]        # 넣은 1,500원과 따로, 넣기 전 결제끼리 한도 1,500원
assert by[mart]['est_discount'] == 408, by[mart]
gs3 = pay(9000, '지에스25칠산화성점', '15:00')         # 넣은 뒤 결제: 넣은 1,500원이 한도를 다 씀
c = next(c for c in cards.state(user)['cards'] if c['id'] == cid)
assert next(p for p in c['payments'] if p['id'] == gs3)['est_discount'] is None
print('카드 어림 할인 OK')
