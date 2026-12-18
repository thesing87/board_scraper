"""가계부 할부: 직접 넣기(2~36개월, 지출만), 고칠 때 할부 칸을 빼면 그대로, '할부 나눠 보기'(split)로 달마다 나눈 몫
(나머지는 첫 달, 말일, 해 넘김, 지난달 비교·월별 합계·기간 보기), 결제 알림의 할부 개월 읽기(대기함 표시·확정하면 할부 기록),
엑셀 할부 칸, 휴대폰 변경 알림 글"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import tempfile, threading, socket, json, urllib.request, urllib.error
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, ledger, ledger_push
from ledger_parse import installment_months

# ==== 알림 글의 할부 개월
for text, want in [('[삼성카드] 5,600원 일시불 11/25 12:41 스타벅스', 1), ('신한카드 승인 1,200,000원 할부 3개월 11/24 하이마트', 3),
                   ('KB국민카드1234승인 임*범 900,000원 06개월 11/24 21:03 쿠팡', 6), ('현대카드 승인 300,000원 3개월할부', 3),
                   ('(결제) 350,000원 하이마트 / 신용(할부03,5*2*) / 11.28 13:53', 3), ('롯데카드 승인 500,000원 할부(12) 애플', 12),
                   ('무이자3개월 120,000원', 3), ('승인 13,900원 쿠팡', 1), ('할부 1개월', 1), ('할부 40개월', 1)]:
    assert installment_months(text) == want, (text, installment_months(text))
assert ledger.installment_parts(100000, 3) == [33334, 33333, 33333] and ledger.installment_parts(90000, 3) == [30000] * 3
assert sum(ledger.installment_parts(1234567, 7)) == 1234567 and ledger.installment_parts(5000, 1) == [5000]

# ==== 서버
storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{port}'


def call(path, body=None, cookie=''):
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(BASE + path, data=data, method='POST' if data is not None else 'GET',
                               headers={'Content-Type': 'application/json', 'Cookie': cookie})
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


common.owner_login()
admin = login('임기범', 'Secr3t!')


def state(q):
    code, d = call(f'/api/ledger/state?{q}', cookie=admin)
    assert code == 200, d
    return d


def rows(d):
    return [(e['memo'], e['used_on'], e['amount'], (e.get('inst') or {}).get('no')) for e in d['entries']]


def add(amount, used_on, memo, installments=None, cat=None):
    body = {'action': 'add', 'amount': amount, 'used_on': used_on, 'category_id': cat or FOOD, 'memo': memo}
    if installments is not None:
        body['installments'] = installments
    code, d = call('/api/ledger/entry', body, cookie=admin)
    return code, d


st = state('month=2026-11')
assert st['has_installments'] is False and st['split'] is False
FOOD = next(c['id'] for c in st['categories'] if c['name'] == '식비')
PAY = next(c['id'] for c in st['categories'] if c['kind'] == 'income')

# ==== 직접 넣기: 지출만, 2~36개월, 개월보다 금액이 커야
code, d = add(100000, '2026-11-30', 'TV', 3)
assert code == 200, d
TV = d['id']
assert add(5000, '2026-12-02', '커피')[0] == 200
assert add(1200000, '2026-12-31', '노트북', 12)[0] == 200
code, d = add(3000000, '2026-11-10', '월급', 6, PAY)
assert code == 200
assert next(e for e in state('month=2026-11')['entries'] if e['memo'] == '월급')['installments'] == 1   # 수입은 일시불로
code, d = add(1000, '2026-11-01', 'x', 37)
assert code == 400 and '36개월' in json.dumps(d, ensure_ascii=False), d
code, d = add(2, '2026-11-01', 'x', 3)
assert code == 400 and '금액' in json.dumps(d, ensure_ascii=False), d
code, d = add(1000, '2026-11-01', 'x', '3')
assert code == 400, d

# ==== 나눠 보지 않으면 결제한 날에 전체 금액 (할부 개월만 표시)
st = state('month=2026-11')
assert st['has_installments'] is True and st['split'] is False
tv = next(e for e in st['entries'] if e['memo'] == 'TV')
assert tv['amount'] == 100000 and tv['installments'] == 3 and 'inst' not in tv
assert [r for r in rows(state('month=2026-12')) if r[0] != '커피'] == [('노트북', '2026-12-31', 1200000, None)]

# ==== 나눠 보기: 결제한 달부터 매달 같은 날(없으면 말일), 나머지는 첫 달, 해 넘김
assert rows(state('month=2026-11&split=1')) == [('TV', '2026-11-30', 33334, 1), ('월급', '2026-11-10', 3000000, None)]
d12 = state('month=2026-12&split=1')
assert d12['split'] is True
assert rows(d12) == [('노트북', '2026-12-31', 100000, 1), ('TV', '2026-12-30', 33333, 2), ('커피', '2026-12-02', 5000, None)], rows(d12)
assert sorted((e['used_on'], e['amount']) for e in d12['prev']['entries']) == [('2026-11-10', 3000000), ('2026-11-30', 33334)]
inst = next(e for e in d12['entries'] if e['memo'] == 'TV')['inst']
assert inst == {'no': 2, 'of': 3, 'amount': 100000, 'used_on': '2026-11-30'}, inst
assert rows(state('month=2027-01&split=1')) == [('노트북', '2027-01-31', 100000, 2), ('TV', '2027-01-30', 33333, 3)]
assert rows(state('month=2027-02&split=1')) == [('노트북', '2027-02-28', 100000, 3)]          # 2월은 말일
assert rows(state('month=2027-11&split=1')) == [('노트북', '2027-11-30', 100000, 12)]
assert rows(state('month=2027-12&split=1')) == []
# 기간 보기: 한 기록의 여러 몫이 함께
rng = rows(state('from=2026-11-01&to=2027-01-31&split=1'))
assert [r for r in rng if r[0] == 'TV'] == [('TV', '2027-01-30', 33333, 3), ('TV', '2026-12-30', 33333, 2), ('TV', '2026-11-30', 33334, 1)], rng

# ==== 월별 합계 (달력 > 월별)
def year(y, split):
    code, d = call(f'/api/ledger/year?year={y}{"&split=1" if split else ""}', cookie=admin)
    assert code == 200
    return {(t['month'], t['kind']): t['total'] for t in d['totals']}
assert year(2026, False) == {('2026-11', 'expense'): 100000, ('2026-11', 'income'): 3000000, ('2026-12', 'expense'): 1205000}
assert year(2026, True) == {('2026-11', 'expense'): 33334, ('2026-11', 'income'): 3000000, ('2026-12', 'expense'): 138333}
y27 = year(2027, True)
assert y27[('2027-01', 'expense')] == 133333 and y27[('2027-11', 'expense')] == 100000 and len(y27) == 11, y27

# ==== 고치기: 할부 칸을 빼면 그대로 (예전 화면·앱), 1이면 일시불로, 바꾸면 이력에
assert call('/api/ledger/entry', {'action': 'edit', 'id': TV, 'amount': 120000, 'used_on': '2026-11-30', 'category_id': FOOD, 'memo': 'TV'},
            cookie=admin)[0] == 200
tv = next(e for e in state('month=2026-11')['entries'] if e['memo'] == 'TV')
assert tv['amount'] == 120000 and tv['installments'] == 3
assert call('/api/ledger/entry', {'action': 'edit', 'id': TV, 'amount': 120000, 'used_on': '2026-11-30', 'category_id': FOOD, 'memo': 'TV',
                                  'installments': 1}, cookie=admin)[0] == 200
assert rows(state('month=2026-12&split=1'))[1:] == [('커피', '2026-12-02', 5000, None)]
code, h = call(f'/api/ledger/history?entry={TV}', cookie=admin)
assert code == 200 and h['history'][0]['after']['installments'] == 1, h

# ==== 찾기·엑셀: 원래 기록(전체 금액)과 할부 개월
code, found = call('/api/ledger/search?q=' + urllib.parse.quote('노트북'), cookie=admin)
assert code == 200 and found['entries'][0]['amount'] == 1200000 and found['entries'][0]['installments'] == 12, found
import zipfile, io
_, data = ledger.export_xlsx('2026-12-01', '2026-12-31')
sheet = zipfile.ZipFile(io.BytesIO(data)).read('xl/worksheets/sheet1.xml').decode()
assert '12개월' in sheet and '할부' in sheet

# ==== 휴대폰 변경 알림 글
line = ledger_push._line(None, {'used_on': '2026-12-31', 'category': '식비', 'kind': 'expense', 'amount': 1200000, 'memo': '노트북', 'installments': 12})
assert '12개월 할부' in line, line
b = {'used_on': '2026-11-30', 'category': '식비', 'kind': 'expense', 'amount': 120000, 'memo': 'TV'}
assert ledger_push._line(b, {**b, 'installments': 1}) is None          # 예전 기록(할부 칸 없음) = 일시불
assert '일시불 → 3개월 할부' in ledger_push._line(b, {**b, 'installments': 3})

# ==== 결제 알림: 대기함에 할부 표시, 확정하면 할부 기록 (분류를 고른 뒤)
me = {'id': next(m['id'] for m in state('month=2026-11')['members'] if m['admin']), 'name': '임기범', 'admin': True}
key = ledger.create_hook_key(me)
assert ledger.receive_hook(key, '[신한카드] 승인 임*범 600,000원 할부 6개월 11/20 15:00 하이마트') in ('saved', 'sent')
assert ledger.receive_hook(key, '[신한카드] 승인 임*범 8,800원 일시불 11/24 12:30 국밥집') in ('saved', 'sent')
items = {x['merchant']: x for x in ledger.inbox(me)}
assert items['하이마트']['installments'] == 6 and items['국밥집']['installments'] == 1, items
for x in items.values():
    ledger.update_item(me, x['id'], category_id=FOOD)
    ledger.confirm_item(me, x['id'])
got = {e['memo']: e for e in state('month=2026-11')['entries']}
assert got['하이마트']['installments'] == 6 and got['하이마트']['amount'] == 600000 and got['국밥집']['installments'] == 1
assert ('하이마트', '2027-04-20', 100000, 6) in rows(state('month=2027-04&split=1'))
# 확정 답에 같이 오는 화면 기록도 나눠 보기 그대로
assert ledger.receive_hook(key, '[신한카드] 승인 임*범 300,000원 할부 3개월 11/21 15:00 가구점') in ('saved', 'sent')
x = next(x for x in ledger.inbox(me) if x['merchant'] == '가구점')
ledger.update_item(me, x['id'], category_id=FOOD)
code, d = call('/api/ledger/inbox', {'action': 'confirm', 'id': x['id'], 'view': {'month': '2026-12', 'split': True}}, cookie=admin)
assert code == 200 and ('가구점', '2026-12-21', 100000, 2) in rows(d['state']), d

srv.shutdown()
print('OK test_ledger_installments')
