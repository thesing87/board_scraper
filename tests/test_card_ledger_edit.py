"""가계부와 카드는 따로: 대기함에서 가게 이름·금액·날짜를 고쳐도 카드 결제는 알림 글 그대로 (이름을 바꾸면 혜택 가맹점과
안 맞아 혜택이 빠지던 것). 확정한 뒤에도, '이 내용으로' 고른 알림도 그 글 그대로. 예전에 고친 값이 들어간 결제는 한 번 되돌림"""
import common  # noqa
import os, tempfile
from datetime import date
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL')
import storage, ledger, cards

storage.init_db()
ledger.signup('지은', 'pw1234'); ledger.approve(ledger.people()['pending'][0]['id'])
user = ledger.people()['members'][-1]
uid = user['id']
key = ledger.create_hook_key(user)
today = date.today()
md, day = f'{today.month}/{today.day}', today.isoformat()
yesterday = date.fromordinal(today.toordinal() - 1).isoformat()
cid = cards.add_card(user, {'name': '삼성카드', 'aliases': ['삼성카드'], 'basis': 'this', 'start_day': 1, 'skip_benefit': True,
                            'tiers': [{'amount': 300000, 'note': ''}],
                            'benefits': [{'name': '스타벅스 10%', 'min': 0, 'shops': ['스타벅스'], 'rate': 10, 'limit': 10000}]})


def receive(text):
    res, item = ledger.receive_hook_detail(key, text)
    assert res == 'saved', res
    return item['inbox_id']


def card_pay(inbox_id):
    with storage._db() as conn:
        return dict(conn.execute("SELECT amount, merchant, used_on, used_time FROM card_payments WHERE inbox_id = ?", (inbox_id,)).fetchone())


def benefit():
    c = next(c for c in cards.state(user)['cards'] if c['id'] == cid)
    return next(b for b in c['summary']['benefits'] if b['name'] == '스타벅스 10%')


# ---- 이름·금액·날짜를 고쳐도 카드 결제는 알림 글 그대로, 혜택도 그대로
a = receive(f'[삼성카드] 지*님 {md} 12:01 20,000원 일시불 스타벅스 강남점')
assert card_pay(a) == {'amount': 20000, 'merchant': '스타벅스 강남점', 'used_on': day, 'used_time': '12:01'}, card_pay(a)
assert benefit()['discount'] == 2000, benefit()
ledger.update_item(user, a, merchant='팀 커피', amount=5000, used_on=yesterday)
with storage._db() as conn:
    row = conn.execute("SELECT amount, merchant, used_on FROM ledger_inbox WHERE id = ?", (a,)).fetchone()
assert tuple(row) == (5000, '팀 커피', yesterday), tuple(row)          # 가계부 대기함은 고친 대로
assert card_pay(a) == {'amount': 20000, 'merchant': '스타벅스 강남점', 'used_on': day, 'used_time': '12:01'}, card_pay(a)
assert benefit()['discount'] == 2000, benefit()

# ---- 확정해도 그대로 (가계부 기록은 고친 이름·금액)
cat = ledger.add_category('식비', '#ff8800')
ledger.update_item(user, a, category_id=cat)
ledger.confirm_item(user, a)
with storage._db() as conn:
    entry = conn.execute("SELECT amount, memo FROM ledger_entries WHERE user_id = ? ORDER BY id DESC", (uid,)).fetchone()
assert tuple(entry) == (5000, '팀 커피'), tuple(entry)
assert card_pay(a) == {'amount': 20000, 'merchant': '스타벅스 강남점', 'used_on': day, 'used_time': '12:01'}, card_pay(a)
assert benefit()['discount'] == 2000, benefit()

# ---- 예전에 고친 값이 들어간 결제(확정해 대기함에 없는 것, 대기함에 있는 것)는 한 번 되돌림
b = receive(f'[삼성카드] 지*님 {md} 12:02 10,000원 일시불 스타벅스 역삼점')
with storage._db() as conn, conn:
    conn.execute("UPDATE ledger_inbox SET merchant = '커피' WHERE id = ?", (b,))
    conn.execute("UPDATE card_payments SET merchant = '커피', amount = 3000 WHERE inbox_id IN (?, ?)", (a, b))
assert benefit()['discount'] == 0, benefit()
with storage._db() as conn, conn:
    cards.restore_notice_content(conn)
assert card_pay(a)['merchant'] == '스타벅스 강남점' and card_pay(a)['amount'] == 20000, card_pay(a)
assert card_pay(b)['merchant'] == '스타벅스 역삼점' and card_pay(b)['amount'] == 10000, card_pay(b)
assert benefit()['discount'] == 3000, benefit()

# ---- 글을 못 읽는 줄은 줄에 있는 그대로
with storage._db() as conn, conn:
    cid2 = conn.execute("""INSERT INTO ledger_inbox(user_id, raw, amount, merchant, card, used_on, used_time, is_cancel, created_at)
                           VALUES(?, '알 수 없는 글', 7000, '김밥천국', '삼성카드', ?, '09:00', 0, ?)""", (uid, day, storage._now())).lastrowid
    cards.sync_user(conn, uid)
assert card_pay(cid2) == {'amount': 7000, 'merchant': '김밥천국', 'used_on': day, 'used_time': '09:00'}, card_pay(cid2)

# ---- 알림 읽기를 고친 뒤 (현대카드): 대기함 이름은 예전 이름이 새 이름으로 끝날 때만, 카드 결제는 모두 다시 읽음
h = receive(f'현대카드 임기범 님, 현대 네이버 승인 2,000원 일시불, {md} 8:31 발트페이먼츠 누적404,790원')
assert card_pay(h)['merchant'] == '발트페이먼츠', card_pay(h)
with storage._db() as conn, conn:
    conn.execute("UPDATE ledger_inbox SET merchant = '임기범 , 네이버 , 발트페이먼츠' WHERE id = ?", (h,))
    conn.execute("UPDATE card_payments SET merchant = '임기범 , 네이버 , 발트페이먼츠' WHERE inbox_id = ?", (h,))
    cards.reread_inbox_merchants(conn)
    cards.restore_notice_content(conn)
    names = dict(conn.execute("SELECT id, merchant FROM ledger_inbox WHERE id IN (?, ?)", (h, b)).fetchall())
assert names == {h: '발트페이먼츠', b: '커피'}, names      # 사람이 고친 이름('커피')은 그대로
assert card_pay(h)['merchant'] == '발트페이먼츠', card_pay(h)

print('카드·가계부 따로 OK')
