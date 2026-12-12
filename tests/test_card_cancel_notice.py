"""카톡(알림톡)으로 오는 짧은 삼성카드 취소 알림 '[삼성카드]1655취소 / 11/20 쿠팡 / -22,800원':
'승인·결제' 낱말 없이 카드사 이름과 '취소'만 있어 카드 대금 출금으로 보고 버리던 것 → 결제 취소로 읽음.
취소는 알림에 적힌 날짜(원래 결제한 날)의 실적 기간에서 빼고, 가계부 대기함에서는 그 결제 기록을 찾아 지움"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import tempfile, threading, socket, json, urllib.request, urllib.error
from datetime import date, datetime, timedelta
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', ADMIN_PASSWORD='Secr3t!', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, ledger
from ledger_parse import parse

# ==== 알림 글 읽기 (받은 그대로의 글, 카톡 제목 '삼성카드'가 앞에 붙은 글)
NOW = datetime(2026, 12, 12, 9, 8)
USER_TEXT = '[삼성카드]1655취소\n11/20 쿠팡\n-22,800원'
want = {'amount': 22800, 'merchant': '쿠팡', 'card': '삼성카드', 'used_on': '2026-11-20', 'time': '09:08', 'cancel': True}
assert parse(USER_TEXT, NOW) == want, parse(USER_TEXT, NOW)
assert parse('삼성카드\n' + USER_TEXT, NOW) == want
assert parse('[삼성카드]1655취소 11/20 쿠팡 -22,800원', NOW) == want
# 카드 대금·입출금 알림은 그대로 결제 알림이 아님 (취소 낱말이 없거나 '출금'이 있으면)
assert parse('545,743원 삼성카드 입출금(1234)\r\n11.23 20:14 잔액  10,000원', NOW) is None
assert parse('MG새마을금고\n[출금] 754,433원 1234-5678-****-2 잔액 37,190원 11/23 21:51 하나카드', NOW) is None
assert parse('[삼성카드]홍*동님 11월 결제금액 976,118원 11/23출금완료', NOW) is None

# ==== 서버: 결제 → 확정 → 취소 알림 → 카드 실적에서 빠지고 대기함에서 기록을 찾음
storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{port}'


def call(path, body=None, cookie=''):
    r = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None,
                               method='POST' if body is not None else 'GET', headers={'Content-Type': 'application/json', 'Cookie': cookie})
    try:
        with urllib.request.urlopen(r) as res:
            return res.status, json.loads(res.read())
    except urllib.error.HTTPError as e:
        d = e.read()
        return e.code, (json.loads(d) if d else {})


def login(name, password):
    r = urllib.request.Request(BASE + '/api/ledger/session', data=json.dumps({'action': 'login', 'name': name, 'password': password}).encode(),
                               method='POST', headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(r) as res:
        return (res.headers.get('Set-Cookie') or '').split(';')[0]


ledger.signup('지은', 'pw1234')
ledger.approve(next(p['id'] for p in ledger.people()['pending'] if p['name'] == '지은'))
jieun = login('지은', 'pw1234')
hook = call('/api/ledger/hook-key', {'action': 'create'}, cookie=jieun)[1]['url'][len(BASE):]
code, r = call('/api/ledger/cards', {'action': 'add', 'name': '삼성 taptap', 'aliases': ['삼성카드'], 'basis': 'prev', 'start_day': 1,
                                     'tiers': [{'amount': 300000, 'note': ''}]}, jieun)
assert code == 200, r
samsung = r['id']

today = date.today()
day = today - timedelta(days=40)               # 지난 실적 기간에 한 결제를 이번 달에 취소
md = f'{day.month}/{day.day}'
month, this_month = day.strftime('%Y-%m'), today.strftime('%Y-%m')


def perf(m):
    code, d = call(f'/api/ledger/cards?month={m}', cookie=jieun)
    assert code == 200, d
    return next(c for c in d['cards'] if c['id'] == samsung)['summary']['perf']


code, reply = call(hook, {'text': f'[삼성카드]1655승인 지*님\n22,800원 일시불\n{md} 13:05 쿠팡', 'app': '삼성카드'})
assert code == 200 and reply['result'] == 'saved', reply
code, reply = call(hook, {'text': f'[삼성카드]1655승인 지*님\n50,000원 일시불\n{today.month}/{today.day} 08:00 이마트', 'app': '삼성카드'})
assert code == 200 and reply['result'] == 'saved', reply
cats = {c['name']: c['id'] for c in call('/api/ledger/state', cookie=jieun)[1]['categories']}
assert call('/api/ledger/rule', {'action': 'add', 'pattern': '쿠팡', 'category_id': cats['식비']}, cookie=jieun)[0] == 200
code, data = call('/api/ledger/inbox', {'action': 'confirm_all'}, cookie=jieun)      # 쿠팡 결제가 가계부 기록으로
assert code == 200 and data['confirmed'] == 1, data
assert perf(month) == 22800 and perf(this_month) == 50000

# 카톡 알림: 앱이 보내는 글은 제목(보낸 사람 '삼성카드') + 본문
code, reply = call(hook, {'text': f'삼성카드\n[삼성카드]1655취소\n{md} 쿠팡\n-22,800원', 'app': '카카오톡'})
assert code == 200 and reply['result'] == 'saved', reply
item = reply['item']
assert (item['amount'], item['merchant'], item['card'], item['cancel'], item['category']) == (22800, '쿠팡', '삼성카드', True, None), item
assert perf(month) == 0 and perf(this_month) == 50000, (perf(month), perf(this_month))   # 원래 결제한 기간에서 빠짐
pays = next(c for c in call(f'/api/ledger/cards?month={month}', cookie=jieun)[1]['cards'] if c['id'] == samsung)['payments']
assert any(p['cancel'] and p['amount'] == 22800 for p in pays), pays
# 가계부 대기함: 지울 쿠팡 기록을 찾아 둠, 확정하면 기록이 지워짐
items = call('/api/ledger/inbox', cookie=jieun)[1]['items']
cancel = next(x for x in items if x['cancel'])
assert cancel['match'] and cancel['match']['used_on'] == day.isoformat(), cancel
assert call('/api/ledger/inbox', {'action': 'confirm', 'id': cancel['id']}, cookie=jieun)[0] == 200
entries = call(f'/api/ledger/state?month={month}', cookie=jieun)[1]['entries']
assert not any(e['memo'] == '쿠팡' and e['amount'] == 22800 for e in entries), entries
print('OK')
