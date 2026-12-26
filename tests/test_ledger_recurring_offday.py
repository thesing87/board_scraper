"""가계부 반복 결제의 '쉬는 날이면 다음 평일에'와 나가는 시간: 주말·공휴일·연휴를 건너 첫 평일 날짜로, 정한 시각부터, 한 달에 한 번만,
말일이면 다음 달로, 임시공휴일이 새로 정해지면 따라감, 끄면 그날 그대로, 멈췄다 다시 시작, 결제 알림과 견주기, 예전 DB에서 옮기기"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import tempfile, threading, socket, json, urllib.request, urllib.error
import datetime as dt
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, ledger, holidays

# 오늘과 지금 시각을 정해 둠
NOW = [dt.date(2026, 12, 26), '10:00']


class FakeDate(dt.date):
    @classmethod
    def today(cls):
        return NOW[0]


ledger.date = FakeDate
ledger._clock = lambda: NOW[1]
D = dt.date
at = lambda y, m, d, clock='23:59': NOW.__setitem__(slice(None), [D(y, m, d), clock])

storage.init_db()
# 2027년: 신정(금), 설날 연휴(토·일·월 + 대체 화), 삼일절(월)
holidays.save_year(2027, {'2027-01-01': '1월1일', '2027-02-06': '설날', '2027-02-07': '설날', '2027-02-08': '설날',
                          '2027-02-09': '대체공휴일(설날)', '2027-03-01': '삼일절'})

# ==== 날 계산
with storage._db() as conn:
    off = holidays.since(conn, '2026-12-01')
assert list(off)[0] == '2027-01-01' and len(off) == 6
assert holidays.between('2027-02-07', '2027-02-09') == {'2027-02-07': '설날', '2027-02-08': '설날', '2027-02-09': '대체공휴일(설날)'}
pay = lambda y, m, d, skip=1: ledger._pay_day(D(y, m, d), skip, off).isoformat()
assert pay(2027, 1, 1) == '2027-01-04'       # 금 신정 → 토·일 → 월
assert pay(2027, 1, 10) == '2027-01-11'      # 일 → 월
assert pay(2027, 1, 25) == '2027-01-25'      # 월 그대로
assert pay(2027, 2, 6) == '2027-02-10'       # 연휴 나흘 → 수
assert pay(2027, 2, 28) == '2027-03-02'      # 일 → 삼일절(월) → 화
assert pay(2027, 1, 1, 0) == '2027-01-01'    # 끄면 그대로

with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
COOKIE = f'ledger_session={common.owner_login()}'


def call(path, body=None):
    r = urllib.request.Request(f'http://127.0.0.1:{port}{path}', data=json.dumps(body).encode() if body is not None else None,
                               headers={'Content-Type': 'application/json', 'Cookie': COOKIE})
    try:
        with urllib.request.urlopen(r) as res:
            return res.status, json.loads(res.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b'{}')


def state(month):
    code, d = call(f'/api/ledger/state?month={month}')
    assert code == 200, d
    return d


cats = {c['name']: c['id'] for c in state('2026-12')['categories']}


def add(memo, day, used_on='2026-12-26', cat='생활', amount=10000, **kw):
    code, r = call('/api/ledger/entry', {'action': 'add', 'amount': amount, 'used_on': used_on, 'category_id': cats[cat], 'memo': memo, 'repeat_day': day, **kw})
    assert code == 200, r
    return rec(memo)


rec = lambda memo: next(r for r in ledger.recurring_list() if r['memo'] == memo)
def made(memo):
    """그 반복이 넣은 기록 날짜 (처음 직접 넣은 것은 빼고)"""
    with storage._db() as conn:
        return [r[0] for r in conn.execute("SELECT used_on FROM ledger_entries WHERE recurring_id = ? ORDER BY id", (rec(memo)['id'],))][1:]


# ==== 만들기: 시각·쉬는 날 규칙과 함께, 목록에 실제로 나갈 날(pay_on)
r = add('월세', 1, repeat_at='09:00', repeat_skip=True)
assert (r['day'], r['at'], r['skip_off'], r['next_on'], r['pay_on']) == (1, '09:00', 1, '2027-01-01', '2027-01-04'), r
r = add('월급', 1, cat='급여', repeat_at='06:30', repeat_skip=False)
assert (r['at'], r['skip_off'], r['pay_on']) == ('06:30', 0, '2027-01-01'), r
r = add('예전 화면', 2)        # 새 칸을 모르는 예전 화면이 보낸 것: 예전처럼 0시, 그날 그대로
assert (r['at'], r['skip_off'], r['pay_on']) == ('00:00', 0, '2027-01-02'), r
assert state('2026-12')['holidays']['2027-01-01'] == '신정' and state('2026-12')['holidays']['2027-02-09'] == '대체휴일'
n = len(ledger.recurring_list())
for bad in ({'repeat_at': '24:00'}, {'repeat_at': '9:00'}, {'repeat_at': ''}, {'repeat_at': 900}, {'repeat_at': '09:00\n'}, {'repeat_skip': 'yes'}, {'repeat_skip': 1}):
    code, d = call('/api/ledger/entry', {'action': 'add', 'amount': 1, 'used_on': '2026-12-26', 'category_id': cats['생활'], 'memo': 'x', 'repeat_day': 1, **bad})
    assert code == 400, (bad, d)
assert len(ledger.recurring_list()) == n and not [e for e in state('2026-12')['entries'] if e['memo'] == 'x']

# ==== 그날이 쉬는 날이면 기다렸다가 첫 평일의 정한 시각부터, 그 평일 날짜로 한 번만
at(2027, 1, 1, '06:29'); assert ledger.run_recurring() == 0
at(2027, 1, 1, '06:30'); assert ledger.run_recurring() == 1 and made('월급') == ['2027-01-01']
at(2027, 1, 3); ledger.run_recurring(); assert made('예전 화면') == ['2027-01-02'] and made('월세') == []
assert rec('월세')['next_on'] == '2027-01-01' and rec('월세')['pay_on'] == '2027-01-04'   # 기다리는 동안에도 '다음 1/4'
at(2027, 1, 4, '08:59'); assert ledger.run_recurring() == 0
at(2027, 1, 4, '09:00'); assert ledger.run_recurring() == 1 and ledger.run_recurring() == 0
assert made('월세') == ['2027-01-04']
assert (rec('월세')['next_on'], rec('월세')['pay_on']) == ('2027-02-01', '2027-02-01')     # 다음 달은 다시 1일부터

# ==== 말일: 1/31(일) → 2/1, 다음은 2/28(일) → 삼일절 → 3/2. 달마다 한 번
add('관리비', 31, used_on='2027-01-04', repeat_at='10:00', repeat_skip=True)
at(2027, 1, 31); assert ledger.run_recurring() == 0
at(2027, 2, 1); ledger.run_recurring()
assert made('관리비') == ['2027-02-01'] and (rec('관리비')['next_on'], rec('관리비')['pay_on']) == ('2027-02-28', '2027-03-02')

# ==== 임시공휴일이 새로 정해지면 미뤄 둔 날도 따라가고, 시간·규칙 고치기 (안 보낸 칸은 그대로)
add('보험', 8, used_on='2027-02-01', repeat_at='07:00', repeat_skip=True, amount=55000)
assert rec('보험')['pay_on'] == '2027-02-10'
with storage._db() as conn, conn:
    conn.execute("INSERT INTO holidays(day, name) VALUES('2027-02-10', '임시공휴일')")
assert rec('보험')['pay_on'] == '2027-02-11'
edit = lambda memo, **kw: call('/api/ledger/recurring', {'action': 'edit', 'id': rec(memo)['id'], 'amount': rec(memo)['amount'], 'day': rec(memo)['day'],
                                                         'category_id': rec(memo)['category_id'], 'memo': memo, **kw})
assert edit('보험')[0] == 200 and (rec('보험')['at'], rec('보험')['skip_off']) == ('07:00', 1)
assert edit('보험', at='25:00')[0] == 400 and edit('보험', skip_off='x')[0] == 400 and rec('보험')['at'] == '07:00'
# 결제 알림: 매월 8일이지만 연휴 뒤 2/11에 나갈 것과 견줌 (8일에서 사흘 넘게 떨어진 2/12 알림도)
with storage._db() as conn:
    assert ledger._recurring_match(conn, {'amount': 55000, 'used_on': '2027-02-12'}) == {'memo': '보험', 'used_on': '2027-02-11', 'done': False, 'diff': 0}
    assert ledger._recurring_match(conn, {'amount': 55000, 'used_on': '2027-02-07'}) is None
at(2027, 2, 9, '12:00'); ledger.run_recurring(); assert made('보험') == []
# 규칙을 끄면 그날(2/8)이 이미 지났으니 그 날짜로 바로
code, d = edit('보험', at='08:00', skip_off=False)
assert code == 200 and made('보험') == ['2027-02-08'] and rec('보험')['next_on'] == '2027-03-08' and rec('보험')['at'] == '08:00', d

# ==== 멈췄다 다시 시작: 기다리던 것은 그대로 이어지고, 넣을 날이 지난 달은 채우지 않음
act = lambda memo, a: call('/api/ledger/recurring', {'action': a, 'id': rec(memo)['id']})
add('학원', 6, used_on='2027-02-05', repeat_at='09:00', repeat_skip=True)      # 3/6(토) → 3/8
at(2027, 2, 9, '12:00')
with storage._db() as conn, conn:
    conn.execute("UPDATE ledger_recurring SET next_on = '2027-02-06' WHERE memo = '학원'")   # 2/6 → 2/11
act('학원', 'pause'); act('학원', 'resume')
assert rec('학원')['next_on'] == '2027-02-06' and rec('학원')['pay_on'] == '2027-02-11' and made('학원') == []
act('학원', 'pause'); at(2027, 6, 7, '08:00'); act('학원', 'resume')           # 6/6(일) → 오늘 6/7, 09:00 전
assert (rec('학원')['next_on'], rec('학원')['pay_on']) == ('2027-06-06', '2027-06-07') and made('학원') == []
at(2027, 6, 7, '09:00'); ledger.run_recurring(); assert made('학원') == ['2027-06-07']

# ==== 서버가 꺼져 있던 달도 저마다의 평일로 (위에서 6/7까지 월세가 채워짐: 2/1, 3/2, 4/1, 5/3, 6/1)
assert made('월세') == ['2027-01-04', '2027-02-01', '2027-03-02', '2027-04-01', '2027-05-03', '2027-06-01'], made('월세')
srv.shutdown()

# ==== 예전 DB(칸이 없던 때)에서 옮기기: 0시, 지출만 켬. 두 번 불러도 사용자가 끈 것은 그대로
with storage._db() as conn:
    conn.execute("ALTER TABLE ledger_recurring DROP COLUMN at")
    conn.execute("ALTER TABLE ledger_recurring DROP COLUMN skip_off")
    conn.commit()
    storage._add_missing_columns(conn); conn.commit()
    got = {r['memo']: (r['at'], r['skip_off']) for r in conn.execute("SELECT memo, at, skip_off FROM ledger_recurring")}
    assert got['월세'] == ('00:00', 1) and got['월급'] == ('00:00', 0) and got['예전 화면'] == ('00:00', 1), got
    conn.execute("UPDATE ledger_recurring SET skip_off = 0 WHERE memo = '월세'"); conn.commit()
    storage._add_missing_columns(conn); conn.commit()
    assert conn.execute("SELECT skip_off FROM ledger_recurring WHERE memo = '월세'").fetchone()[0] == 0
print('OK')
