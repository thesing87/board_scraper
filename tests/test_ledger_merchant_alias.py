"""가게 이름 바꾸기: 대기함에서 가게 이름을 고치면 기억해 두고, 같은 가게 알림이 다시 오면 고친 이름으로 바로 들어옴.
대기 중인 같은 가게 결제도 바로 고친 이름으로 (따로 다른 이름으로 고친 결제는 그대로), 원래 이름으로 되돌리면 잊음,
확정하면 메모도 고친 이름, 같은 결제의 다른 곳 알림이 묶여도 고친 이름 그대로. AI 분류 추천은 없어짐"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import tempfile
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', ADMIN_PASSWORD='Secr3t!', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, ledger
from storage import _db

storage.init_db()
ME = next(p['id'] for p in ledger.people()['members'] if p['name'] == '임기범')
user = {'id': ME, 'name': '임기범', 'admin': True}
key = ledger.create_hook_key(user)


def notice(amount, shop, hhmm='12:00', card='신한카드'):
    return f'[{card}] 승인 {amount:,}원 일시불 12/10 {hhmm} {shop}'


def inbox():
    return ledger.inbox(user)


assert not hasattr(ledger, 'ai_settings')
with _db() as conn:
    assert not conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'ledger_ai_guess'").fetchone()

# 처음 온 알림은 원래 이름 그대로, 같은 가게 결제 둘
assert ledger.receive_hook(key, notice(5000, '(주)우아한형제들', '12:00')) == 'saved'
assert ledger.receive_hook(key, notice(7000, '(주)우아한형제들', '12:10')) == 'saved'
assert ledger.receive_hook(key, notice(3000, 'GS25 역삼점', '12:20')) == 'saved'
items = inbox()
assert [x['merchant'] for x in items] == ['GS25 역삼점', '우아한형제들', '우아한형제들'], items
assert all('ai' not in x for x in items)

# 하나를 고치면 기억하고, 대기 중인 같은 가게 결제도 바로 고친 이름으로 (다른 가게는 그대로)
first = items[2]
ledger.update_item(user, first['id'], merchant='배달의민족')
assert [x['merchant'] for x in inbox()] == ['GS25 역삼점', '배달의민족', '배달의민족']

# 새로 온 알림은 바로 고친 이름 (띄어쓰기·(주)가 달라도 같은 가게)
assert ledger.receive_hook(key, notice(9000, '우아한 형제들', '13:00')) == 'saved'
assert inbox()[0]['merchant'] == '배달의민족', inbox()[0]

# 확정하면 메모도 고친 이름
cats = {c['name']: c['id'] for c in ledger.state('2026-12')['categories']}
ledger.update_item(user, inbox()[0]['id'], category_id=cats['식비'])
ledger.confirm_item(user, inbox()[0]['id'])
with _db() as conn:
    assert conn.execute("SELECT memo FROM ledger_entries ORDER BY id DESC LIMIT 1").fetchone()['memo'] == '배달의민족'

# 하나만 다른 이름으로 다시 고치면: 기억도 새 이름으로, 앞서 기억한 이름인 결제도 새 이름으로
ids = [x['id'] for x in inbox() if x['merchant'] == '배달의민족']
assert len(ids) == 2
ledger.update_item(user, ids[0], merchant='배민')
assert sorted(x['merchant'] for x in inbox()) == ['GS25 역삼점', '배민', '배민']
assert ledger.receive_hook(key, notice(11000, '(주)우아한형제들', '14:00')) == 'saved'
assert inbox()[0]['merchant'] == '배민'

# 대기 중에 직접 다른 이름으로 고친 결제는 다른 가게 이름을 고쳐도 그대로
gs = next(x for x in inbox() if x['merchant'] == 'GS25 역삼점')
assert ledger.receive_hook(key, notice(4000, 'GS25 역삼점', '15:00')) == 'saved'
ledger.update_item(user, gs['id'], merchant='편의점 (회사 앞)')
assert sorted(x['merchant'] for x in inbox() if x['amount'] in (3000, 4000)) == ['편의점 (회사 앞)', '편의점 (회사 앞)']
assert sorted(x['merchant'] for x in inbox() if x['amount'] in (7000, 11000)) == ['배민', '배민']
assert ledger.receive_hook(key, notice(4500, 'GS25 역삼점', '15:10')) == 'saved'
assert inbox()[0]['merchant'] == '편의점 (회사 앞)'

# 원래 이름으로 되돌리면 잊음
ledger.update_item(user, inbox()[0]['id'], merchant='GS25 역삼점')
assert ledger.receive_hook(key, notice(4600, 'GS25 역삼점', '15:20')) == 'saved'
assert inbox()[0]['merchant'] == 'GS25 역삼점'

# 같은 결제의 다른 곳 알림(카드사가 뒤에 옴)이 묶여도 고친 이름 그대로
assert ledger.receive_hook(key, '네이버페이\n카페온화에서 6,800원 결제되었습니다. (결제 수단: 카드 간편결제)') == 'saved'
pay = inbox()[0]
assert pay['merchant'] == '카페온화', pay
ledger.update_item(user, pay['id'], merchant='동네 카페')
assert ledger.receive_hook(key, notice(6800, '카페온화(주)', '15:30')) == 'merged'
assert next(x for x in inbox() if x['id'] == pay['id'])['merchant'] == '동네 카페'
# 나중에 따로 온 카드사 알림만도 고친 이름 ('카페온화'와 '카페온화(주)'는 같은 가게)
assert ledger.receive_hook(key, notice(5200, '카페온화(주)', '16:00')) == 'saved'
assert inbox()[0]['merchant'] == '동네 카페'

print('OK')
