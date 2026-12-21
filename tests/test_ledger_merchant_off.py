"""가게 이름 자동 추천 끄기: 카드사 알림의 사용처가 '네이버페이'처럼 가게가 매번 다른 곳은 한 번 고친 이름이 다른 결제에도 붙어서,
가게별로 자동 추천을 끔 (설정 > 가게 이름의 스위치 = key, 대기함의 '이 가게 자동 추천 끄기' = 결제 id).
끄면: 새 알림은 원래 이름·규칙 분류 그대로, 고쳐도 기억하지 않음, 고를 이름 칩도 없음, 대기 중인 그 가게 결제는 원래 이름으로 되돌림.
기억한 이름은 그대로 두어 다시 켜면 돌아옴. 다른 가게는 그대로. 통째로 지우면 끈 것도 잊음"""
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


def notice(amount, shop, card='하나카드'):
    return f'[{card}] 승인 {amount:,}원 일시불 12/10 12:{next(minute):02d} {shop}'


def by_amount(amount):
    return next(x for x in ledger.inbox(user) if x['amount'] == amount)


def group(original):
    return next((g for g in ledger.merchant_names() if g['original'] == original), None)


# 사용처가 '네이버페이'인 카드사 알림: 한 번 고치면 다음 네이버페이 결제도 그 이름·분류로 들어옴 (끄기 전, 지금까지 그대로)
assert ledger.receive_hook(key, notice(25000, '네이버페이')) == 'saved'
assert by_amount(25000)['merchant'] == '네이버페이' and not by_amount(25000)['auto_name']
ledger.update_item(user, by_amount(25000)['id'], merchant='미림식당', category_id=cats['식비'])
ledger.confirm_item(user, by_amount(25000)['id'])
assert ledger.receive_hook(key, notice(5000, '스타벅스')) == 'saved'
ledger.update_item(user, by_amount(5000)['id'], merchant='스벅', category_id=cats['카페'])
for amount in (13000, 8000):
    assert ledger.receive_hook(key, notice(amount, '네이버페이')) == 'saved'
x = by_amount(13000)
assert (x['merchant'], x['category_id']) == ('미림식당', cats['식비']), x
assert x['auto_name'] and x['original'] == '네이버페이'
assert group('네이버페이')['off'] is False

# 대기함에서 '이 가게 자동 추천 끄기': 대기 중인 네이버페이 결제는 원래 이름으로, 그 이름으로 넣은 분류도 빠짐. 다른 가게는 그대로
k = ledger.set_name_off(user, True, item_id=x['id'])
assert k == '네이버페이'
for amount in (13000, 8000):
    x = by_amount(amount)
    assert (x['merchant'], x['category_id'], x['auto_name'], x['names']) == ('네이버페이', None, False, []), x
assert by_amount(5000)['merchant'] == '스벅'
g = group('네이버페이')
assert g['off'] is True and [n['name'] for n in g['names']] == ['미림식당'], g   # 기억한 이름은 그대로

# 새 알림도 원래 이름 그대로, 고쳐도 기억하지 않음 (다음 알림·대기 중인 결제에 붙지 않음)
assert ledger.receive_hook(key, notice(9000, '네이버페이')) == 'saved'
assert by_amount(9000)['merchant'] == '네이버페이'
ledger.update_item(user, by_amount(9000)['id'], merchant='김밥천국', category_id=cats['식비'])
assert by_amount(8000)['merchant'] == '네이버페이'
ledger.confirm_item(user, by_amount(9000)['id'])
with _db() as conn:
    assert not conn.execute("SELECT 1 FROM ledger_merchant_names WHERE name = '김밥천국'").fetchone()
    r = conn.execute("SELECT memo FROM ledger_entries ORDER BY id DESC LIMIT 1").fetchone()
assert r['memo'] == '김밥천국'          # 이번 결제는 고친 이름으로 기록
# 끈 가게라도 가게 규칙(이름에 든 글자 → 분류)은 그대로
ledger.add_rule('네이버페이', cats['생활'])
assert ledger.receive_hook(key, notice(9100, '네이버페이')) == 'saved'
assert (by_amount(9100)['merchant'], by_amount(9100)['category_id']) == ('네이버페이', cats['생활'])

# 설정 > 가게 이름의 스위치로 다시 켜면: 원래 이름 그대로인 대기 결제에 다시 가장 많이 쓴 이름 (분류는 정해진 게 없을 때만)
assert by_amount(8000)['category_id'] == cats['생활']        # 규칙을 만들 때 대기 결제에도
with _db() as conn:
    conn.execute("UPDATE ledger_inbox SET category_id = NULL WHERE amount = 13000")
    conn.commit()
ledger.set_name_off(user, False, key=g['key'])
assert group('네이버페이')['off'] is False
x = by_amount(8000)
assert (x['merchant'], x['category_id'], x['auto_name']) == ('미림식당', cats['생활'], True), x
assert (by_amount(13000)['merchant'], by_amount(13000)['category_id']) == ('미림식당', cats['식비'])
assert (by_amount(9100)['merchant'], by_amount(9100)['category_id']) == ('미림식당', cats['생활'])
assert ledger.receive_hook(key, notice(9200, '네이버페이')) == 'saved'
assert by_amount(9200)['merchant'] == '미림식당'

# 스위치로 끄기 (key), 없는 가게는 거절
ledger.set_name_off(user, True, key=g['key'])
assert by_amount(9200)['merchant'] == '네이버페이' and group('네이버페이')['off']
try:
    ledger.set_name_off(user, True, key='없는가게')
    raise AssertionError('없는 가게를 끔')
except ledger.LedgerError:
    pass

# 기억한 이름을 다 지워도 끈 가게는 목록에 남아 다시 켤 수 있음, 통째로 지우면 끈 것도 잊음
ledger.delete_merchant_name(g['key'], '미림식당')
g = group('네이버페이')
assert g and g['off'] and g['names'] == [], g
ledger.delete_merchant_name(g['key'])
assert group('네이버페이') is None
with _db() as conn:
    assert not conn.execute("SELECT 1 FROM ledger_merchant_off").fetchone()

# API (/api/ledger/rule): 대기함 버튼은 {id, off}, 설정 스위치는 {key, off}. 답에 key·대기함·가게 이름 목록. 잘못된 요청은 400
import threading, socket, json, urllib.request, urllib.error
import web_server
from common import owner_login
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()


def call(path, body, cookie=''):
    r = urllib.request.Request(f'http://127.0.0.1:{port}' + path, data=json.dumps(body).encode(), method='POST',
                               headers={'Content-Type': 'application/json', 'Cookie': cookie})
    try:
        with urllib.request.urlopen(r) as res:
            return res.status, json.loads(res.read()), res.headers
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b'{}'), e.headers


owner_login()
code, data, h = call('/api/ledger/session', {'action': 'login', 'name': '임기범', 'password': 'Secr3t!'})
assert code == 200, data
me = (h.get('Set-Cookie') or '').split(';')[0]
assert call('/api/ledger/rule', {'action': 'name_off', 'off': True, 'key': 'x'})[0] == 401
assert ledger.receive_hook(key, notice(30000, '네이버페이')) == 'saved'
ledger.update_item(user, by_amount(30000)['id'], merchant='미림식당')
assert ledger.receive_hook(key, notice(31000, '네이버페이')) == 'saved'
assert by_amount(31000)['auto_name']
code, data, _ = call('/api/ledger/rule', {'action': 'name_off', 'id': by_amount(31000)['id'], 'off': True}, me)
assert code == 200 and data['key'] == '네이버페이', data
assert next(x for x in data['items'] if x['amount'] == 31000)['merchant'] == '네이버페이'
assert next(g for g in data['names'] if g['key'] == '네이버페이')['off'] is True
code, data, _ = call('/api/ledger/rule', {'action': 'name_off', 'key': '네이버페이', 'off': False}, me)
assert code == 200 and next(x for x in data['items'] if x['amount'] == 31000)['merchant'] == '미림식당', data
for bad in ({'action': 'name_off', 'key': '네이버페이'}, {'action': 'name_off', 'off': 'yes', 'key': '네이버페이'},
            {'action': 'name_off', 'off': True}, {'action': 'name_off', 'off': True, 'id': 99999}, {'action': 'name_off', 'off': True, 'key': '없는가게'}):
    assert call('/api/ledger/rule', bad, me)[0] == 400, bad
srv.shutdown()

print('OK')
