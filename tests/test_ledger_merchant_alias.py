"""가게 이름 바꾸기: 대기함에서 가게 이름을 고치면 분류와 함께 기억해 두고, 같은 가게 알림이 다시 오면 그 이름·분류로 바로 들어옴.
고친 이름이 여럿이면 가장 많이 확정한 이름·분류를 미리 넣고(같으면 마지막으로 쓴 것), 대기함에 names(고를 이름들, 원래 이름도)를 붙임.
대기 중인 같은 가게 결제도 바로 고친 이름으로, 원래 이름으로 되돌리면(확정 전) 잊음, 확정하면 메모도 고친 이름,
같은 결제의 다른 곳 알림이 묶여도 고친 이름 그대로, 예전 표(ledger_merchant_alias)는 옮겨 옴. AI 분류 추천은 없어짐"""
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
cats = {c['name']: c['id'] for c in ledger.state('2026-12')['categories']}
minute = iter(range(10, 60))


def notice(amount, shop, card='신한카드'):
    return f'[{card}] 승인 {amount:,}원 일시불 12/10 12:{next(minute):02d} {shop}'


def inbox():
    return ledger.inbox(user)


def by_amount(amount):
    return next(x for x in inbox() if x['amount'] == amount)


def memo_of_last():
    with _db() as conn:
        r = conn.execute("SELECT memo, category_id FROM ledger_entries ORDER BY id DESC LIMIT 1").fetchone()
    return r['memo'], r['category_id']


assert not hasattr(ledger, 'ai_settings')
with _db() as conn:
    assert not conn.execute("SELECT 1 FROM sqlite_master WHERE name IN ('ledger_ai_guess', 'ledger_merchant_alias')").fetchone()

# 처음 온 알림은 원래 이름 그대로 ('(주)'는 알림 읽을 때 빠짐), 같은 가게 결제 둘
assert ledger.receive_hook(key, notice(5000, '(주)우아한형제들')) == 'saved'
assert ledger.receive_hook(key, notice(7000, '(주)우아한형제들')) == 'saved'
assert ledger.receive_hook(key, notice(3000, 'GS25 역삼점')) == 'saved'
assert sorted(x['merchant'] for x in inbox()) == ['GS25 역삼점', '우아한형제들', '우아한형제들']
assert all('ai' not in x and x['names'] == [] for x in inbox())

# 하나를 고치면 기억하고, 대기 중인 같은 가게 결제도 바로 고친 이름으로 (다른 가게는 그대로). 고친 이름이 하나면 고를 칩은 없음
ledger.update_item(user, by_amount(5000)['id'], merchant='배달의민족', category_id=cats['식비'])
assert by_amount(7000)['merchant'] == '배달의민족' and by_amount(7000)['category_id'] == cats['식비']
assert by_amount(3000)['merchant'] == 'GS25 역삼점'
assert by_amount(7000)['names'] == []

# 새로 온 알림은 바로 고친 이름과 분류 (띄어쓰기·(주)가 달라도 같은 가게)
assert ledger.receive_hook(key, notice(9000, '우아한 형제들')) == 'saved'
assert (by_amount(9000)['merchant'], by_amount(9000)['category_id']) == ('배달의민족', cats['식비'])

# 확정하면 메모도 고친 이름 (배달의민족 2번 확정)
ledger.confirm_item(user, by_amount(5000)['id'])
assert memo_of_last() == ('배달의민족', cats['식비'])
ledger.confirm_item(user, by_amount(9000)['id'])

# 다른 이름·분류로 고치면 그것도 기억: 고친 이름이 둘이 되어 칩(names)이 나옴 — 많이 확정한 순, 원래 이름은 끝에
ledger.update_item(user, by_amount(7000)['id'], merchant='배민커피', category_id=cats['카페'])
names = by_amount(7000)['names']
assert [(n['name'], n['category_id'], n['original']) for n in names] == [
    ('배달의민족', cats['식비'], False), ('배민커피', cats['카페'], False), ('우아한형제들', None, True)], names
assert names[0]['uses'] == 2
ledger.confirm_item(user, by_amount(7000)['id'])
assert memo_of_last() == ('배민커피', cats['카페'])

# 새 알림은 가장 많이 확정한 이름·분류 (배달의민족 2번 > 배민커피 1번), 칩에서 다른 이름을 고르면 이름·분류가 함께
assert ledger.receive_hook(key, notice(8000, '우아한형제들')) == 'saved'
x = by_amount(8000)
assert (x['merchant'], x['category_id']) == ('배달의민족', cats['식비'])
assert [n['name'] for n in x['names']] == ['배달의민족', '배민커피', '우아한형제들']
ledger.update_item(user, x['id'], merchant='배민커피', category_id=cats['카페'])     # 칩 누름 (화면이 이름·분류를 함께 보냄)
assert (by_amount(8000)['merchant'], by_amount(8000)['category_id']) == ('배민커피', cats['카페'])
ledger.confirm_item(user, by_amount(8000)['id'])
# 배민커피도 2번: 같으면 마지막으로 쓴 것
assert ledger.receive_hook(key, notice(8100, '우아한형제들')) == 'saved'
assert (by_amount(8100)['merchant'], by_amount(8100)['category_id']) == ('배민커피', cats['카페'])

# 원래 이름으로 확정하는 일이 더 많아지면 이름을 바꾸지 않음 (원래 이름 칩도 횟수를 셈)
ledger.update_item(user, by_amount(8100)['id'], merchant='우아한형제들', category_id=cats['생활'])
ledger.confirm_item(user, by_amount(8100)['id'])
for amount in (8200, 8300):
    assert ledger.receive_hook(key, notice(amount, '우아한형제들')) == 'saved'
    x = by_amount(amount)
    ledger.update_item(user, x['id'], merchant='우아한형제들', category_id=cats['생활'])
    ledger.confirm_item(user, x['id'])
assert ledger.receive_hook(key, notice(8400, '우아한형제들')) == 'saved'
x = by_amount(8400)
assert (x['merchant'], x['category_id']) == ('우아한형제들', cats['생활']), x
assert x['names'][0] == {'name': '우아한형제들', 'category_id': cats['생활'], 'uses': 3, 'original': True}, x['names']
ledger.discard_item(user, x['id'])

# 분류만 바꿔도 그 이름의 분류로 기억 (바꾼 적 있는 가게)
assert ledger.receive_hook(key, notice(4000, 'GS25 역삼점')) == 'saved'
ledger.update_item(user, by_amount(4000)['id'], category_id=cats['생활'])     # 바꾼 적 없는 가게: 적지 않음
with _db() as conn:
    assert not conn.execute("SELECT 1 FROM ledger_merchant_names WHERE key = 'gs25역삼점'").fetchone()
ledger.update_item(user, by_amount(4000)['id'], merchant='편의점')
assert by_amount(3000)['merchant'] == '편의점'          # 대기 중인 같은 가게도
ledger.update_item(user, by_amount(3000)['id'], category_id=cats['식비'])
assert ledger.receive_hook(key, notice(4500, 'GS25 역삼점')) == 'saved'
assert (by_amount(4500)['merchant'], by_amount(4500)['category_id']) == ('편의점', cats['식비'])

# 확정 전에 원래 이름으로 되돌리면 잊음 (한 번도 확정하지 않은 이름)
assert ledger.receive_hook(key, notice(6000, '김밥천국 성수점')) == 'saved'
ledger.update_item(user, by_amount(6000)['id'], merchant='김밥')
ledger.update_item(user, by_amount(6000)['id'], merchant='김밥천국 성수점')
assert ledger.receive_hook(key, notice(6100, '김밥천국 성수점')) == 'saved'
assert by_amount(6100)['merchant'] == '김밥천국 성수점'

# 같은 결제의 다른 곳 알림(카드사가 뒤에 옴)이 묶여도 고친 이름 그대로
assert ledger.receive_hook(key, '네이버페이\n카페온화에서 6,800원 결제되었습니다. (결제 수단: 카드 간편결제)') == 'saved'
pay = by_amount(6800)
assert pay['merchant'] == '카페온화', pay
ledger.update_item(user, pay['id'], merchant='동네 카페', category_id=cats['카페'])
assert ledger.receive_hook(key, notice(6800, '카페온화(주)')) == 'merged'
assert by_amount(6800)['merchant'] == '동네 카페'
# 나중에 따로 온 카드사 알림만도 고친 이름·분류 ('카페온화'와 '카페온화(주)'는 같은 가게)
assert ledger.receive_hook(key, notice(5200, '카페온화(주)')) == 'saved'
assert (by_amount(5200)['merchant'], by_amount(5200)['category_id']) == ('동네 카페', cats['카페'])

# 예전 표(이름 하나만 기억)는 한 번 확정한 이름으로 옮겨 옴
with _db() as conn:
    conn.execute("CREATE TABLE ledger_merchant_alias (key TEXT PRIMARY KEY, original TEXT NOT NULL, name TEXT NOT NULL, updated_at TEXT NOT NULL)")
    conn.execute("INSERT INTO ledger_merchant_alias VALUES('이마트성수점', '이마트 성수점', '장보기', '2026-12-01 00:00:00')")
    conn.commit()
storage._initialized = False     # 서버를 다시 켤 때처럼
storage.init_db()
with _db() as conn:
    assert not conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'ledger_merchant_alias'").fetchone()
assert ledger.receive_hook(key, notice(12000, '이마트 성수점')) == 'saved'
assert by_amount(12000)['merchant'] == '장보기'

# 설정 > 가게 이름: 가게별 목록 (원래 이름 제목, 많이 확정한 순), 하나 지우기·통째로 지우기
groups = {g['original']: g for g in ledger.merchant_names()}
assert set(groups) == {'우아한형제들', 'GS25 역삼점', '카페온화', '이마트 성수점'}, list(groups)
woo = groups['우아한형제들']
assert [(n['name'], n['uses'], n['original']) for n in woo['names']] == [
    ('우아한형제들', 3, True), ('배민커피', 2, False), ('배달의민족', 2, False)], woo['names']
assert groups['카페온화']['names'][0]['category_id'] == cats['카페']
ledger.delete_merchant_name(woo['key'], '배민커피')
assert [n['name'] for n in {g['original']: g for g in ledger.merchant_names()}['우아한형제들']['names']] == ['우아한형제들', '배달의민족']
# 고친 이름이 모두 없어지면 원래 이름 줄도 지워 가게가 목록에서 빠짐
ledger.delete_merchant_name(woo['key'], '배달의민족')
assert '우아한형제들' not in {g['original'] for g in ledger.merchant_names()}
cafe = {g['original']: g for g in ledger.merchant_names()}['카페온화']
ledger.delete_merchant_name(cafe['key'])
assert '카페온화' not in {g['original'] for g in ledger.merchant_names()}
assert ledger.receive_hook(key, notice(5300, '카페온화')) == 'saved'
assert by_amount(5300)['merchant'] == '카페온화'      # 지운 뒤로는 바꾸지 않음
try:
    ledger.delete_merchant_name(cafe['key'])
    raise AssertionError('없는 가게를 지움')
except ledger.LedgerError:
    pass

print('OK')
