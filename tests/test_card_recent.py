"""카드 결제마다 실적에 더한 금액(perf)과 그 결제에 온 할인 알림의 할인(discount) (cards.state · pay_discounts):
카드 목록의 '최근 실적' 줄과 카드 하나 맨 위 '최근 받은 실적·혜택' 3건이 이 값을 씀"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import tempfile
from datetime import date
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', ADMIN_PASSWORD='Secr3t!', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, ledger, cards

storage.init_db()
ledger.signup('지은', 'pw1234')
ledger.approve(ledger.people()['pending'][0]['id'])
me = next(p for p in ledger.people()['members'] if p['name'] == '지은')
user = {'id': me['id'], 'name': '지은'}
cards.discount_push = lambda *a: None
cid = cards.add_card(user, {'name': '삼성 iD', 'aliases': ['삼성카드'], 'basis': 'this', 'start_day': 1, 'excludes': ['상품권'],
                       'benefits': [{'name': '스타벅스 30%', 'min': 0, 'shops': ['스타벅스'], 'rate': 30, 'limit': 10000}]})
day = date.today().isoformat()


def put(amount, shop, time, cancel=0):
    with storage._db() as conn, conn:
        return conn.execute("""INSERT INTO card_payments(user_id, amount, merchant, card, source, raw, used_on, used_time, is_cancel, created_at)
                               VALUES(?, ?, ?, '삼성카드', '', ?, ?, ?, ?, ?)""",
                            (user['id'], amount, shop, f'삼성카드 {amount}원 {shop}', day, time, cancel, storage._now())).lastrowid


def notice(amount, pay, shop):
    with storage._db() as conn, conn:
        conn.execute("""INSERT INTO card_discounts(user_id, amount, pay_amount, merchant, card, source, raw, used_on, created_at)
                        VALUES(?, ?, ?, ?, '삼성카드', '', ?, ?, ?)""", (user['id'], amount, pay, shop, f'{shop} 할인', day, storage._now()))


star = put(6000, '스타벅스 강남', '09:10')
gift = put(50000, '컬쳐랜드 상품권', '10:00')
mart = put(23000, '이마트 역삼', '14:32')
back = put(23000, '이마트 역삼', '15:00', cancel=1)
notice(1800, 6000, '스타벅스')

st = cards.state(user)
card = next(c for c in st['cards'] if c['name'] == '삼성 iD')
by = {p['id']: p for p in card['payments']}
assert [p['id'] for p in card['payments'][:3]] == [back, mart, gift], [p['id'] for p in card['payments']]
assert by[star]['perf'] == 6000 and by[star]['discount'] == 1800, by[star]
assert by[star]['discount_id'] and by[mart]['discount_id'] is None, (by[star], by[mart])     # 목록 '새로' 표시용 할인 알림 id
assert by[gift]['perf'] == 0 and by[gift]['discount'] is None, by[gift]          # 실적에서 뺄 가게
assert by[mart]['perf'] == 23000 and by[mart]['discount'] is None, by[mart]
assert by[back]['perf'] == -23000 and by[back]['discount'] is None, by[back]     # 취소는 빼기
# 할인 알림 하나는 결제 하나에만
star2 = put(6000, '스타벅스 역삼', '16:00')
by = {p['id']: p for p in next(c for c in cards.state(user)['cards'] if c['name'] == '삼성 iD')['payments']}
assert by[star]['discount'] == 1800 and by[star2]['discount'] is None, (by[star], by[star2])
print('카드 최근 실적·할인 OK')
