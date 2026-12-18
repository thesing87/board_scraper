"""가계부 원하는 기간 보기·엑셀로 내보내기: state(from, to)는 양 끝 포함·거꾸로면 바꿈·너무 길면 달로,
엑셀 받기 주소는 로그인한 사람만 만들고 받기는 주소(열쇠)만으로, 사람·구분 거르기, 내역·분류별 시트 내용과 숫자 칸"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import tempfile, threading, socket, json, io, zipfile, re, urllib.request, urllib.error
from urllib.parse import unquote
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', ADMIN_PASSWORD='Secr3t!', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, ledger

storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{port}'


def raw(path, body=None, cookie=''):
    r = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None,
                               method='POST' if body is not None else 'GET',
                               headers={'Content-Type': 'application/json', 'Cookie': cookie})
    try:
        with urllib.request.urlopen(r) as res:
            return res.status, res.read(), res.headers
    except urllib.error.HTTPError as e:
        return e.code, e.read(), e.headers


def call(path, body=None, cookie=''):
    code, data, h = raw(path, body, cookie)
    return code, (json.loads(data) if data else {}), h


from common import owner_login
owner_login()   # 원래 관리자 비밀번호를 정함 (관리자 암호는 없어요)
code, data, h = call('/api/ledger/session', {'action': 'login', 'name': '임기범', 'password': 'Secr3t!'})
assert code == 200, data
admin = (h.get('Set-Cookie') or '').split(';')[0]
me = data['user']
st = ledger.state('')
food = next(c['id'] for c in st['categories'] if c['name'] == '식비')
cafe = next(c['id'] for c in st['categories'] if c['name'] == '카페')
pay = next(c['id'] for c in st['categories'] if c['name'] == '급여')
ledger.signup('지은', 'pw12')
jieun = next(p['id'] for p in ledger.people()['pending'] if p['name'] == '지은')
ledger.approve(jieun)
ledger.add_entry(me, 12000, '2026-08-31', food, '범위 밖')
ledger.add_entry(me, 32000, '2026-09-01', food, '첫날 장보기')
ledger.add_entry({'id': jieun}, 5000, '2026-10-15', cafe, '라떼, "따뜻하게" <샷>')
ledger.add_entry(me, 3000000, '2026-10-25', pay, '')
ledger.add_entry(me, 8000, '2026-11-29', cafe, '끝날')
ledger.add_entry(me, 9999, '2026-11-30', cafe, '범위 밖')

# ---- 기간으로 불러오기: 양 끝 포함, 거꾸로 줘도 됨, 지난달 비교는 없음
code, data, _ = call('/api/ledger/state?from=2026-09-01&to=2026-11-29', cookie=admin)
assert code == 200 and data['range'] == {'from': '2026-09-01', 'to': '2026-11-29'}
assert sorted(e['memo'] for e in data['entries']) == sorted(['첫날 장보기', '라떼, "따뜻하게" <샷>', '', '끝날']), data['entries']
assert data['entries'][0]['used_on'] == '2026-11-29' and data['prev']['entries'] == []
assert ledger.state('', '2026-11-29', '2026-09-01')['range'] == {'from': '2026-09-01', 'to': '2026-11-29'}
# 날짜가 아니거나 10년보다 길면 그 달 보기로
assert ledger.state('2026-10', 'abc', '2026-11-29')['range'] is None
assert ledger.state('2026-10', '2010-01-01', '2026-11-29')['range'] is None
assert ledger.state('2026-10')['month'] == '2026-10' and len(ledger.state('2026-10')['entries']) == 2

# ---- 엑셀 받기 주소: 로그인해야 만들 수 있음, 잘못된 기간은 거절
assert call('/api/ledger/export', {'from': '2026-09-01', 'to': '2026-11-29'})[0] == 401
code, data, _ = call('/api/ledger/export', {'from': 'x', 'to': '2026-11-29'}, cookie=admin)
assert code == 400 and '기간' in data['message']
code, data, _ = call('/api/ledger/export', {'from': '2026-09-01', 'to': '2026-11-29', 'who': 0, 'type': 'all'}, cookie=admin)
assert code == 200 and re.fullmatch(r'/api/ledger/export/[A-Za-z0-9_-]+\.xlsx', data['url']), data


def sheet_rows(xlsx, n):
    """시트 n의 줄마다 [(칸 위치, 값, 모양 번호)]"""
    with zipfile.ZipFile(io.BytesIO(xlsx)) as z:
        assert z.testzip() is None
        xml = z.read(f'xl/worksheets/sheet{n}.xml').decode('utf-8')
    rows = []
    for row in re.findall(r'<row r="\d+">(.*?)</row>', xml):
        cells = []
        for ref, style, t, inner in re.findall(r'<c r="([A-Z]+)\d+" s="(\d+)"(?: t="(\w+)")?(?:/>|>(.*?)</c>)', row):
            v = re.search(r'<t[^>]*>(.*?)</t>', inner) if t == 'inlineStr' else re.search(r'<v>(.*?)</v>', inner)
            val = v.group(1) if v else None
            cells.append((ref, val if t else (float(val) if val else None), int(style)))
        rows.append(cells)
    return rows


# 받기는 로그인 없이 주소만으로 (앱에서는 바깥 브라우저가 받음), 여러 번 받아도 됨
for _ in range(2):
    code, body, h = raw(data['url'])
    assert code == 200 and h['Content-Type'] == 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
assert unquote(h['Content-Disposition'].split("''", 1)[1]) == '가계부_2026-09-01_2026-11-29.xlsx'
with zipfile.ZipFile(io.BytesIO(body)) as z:
    wb = z.read('xl/workbook.xml').decode('utf-8')
assert '<sheet name="내역"' in wb and '<sheet name="분류별"' in wb
rows = sheet_rows(body, 1)
assert [c[1] for c in rows[0]] == ['날짜', '구분', '분류', '금액', '메모', '쓴 사람', '반복', '할부']
data_rows = rows[1:5]
# 날짜는 엑셀 날짜(숫자 + 날짜 모양), 금액은 숫자 칸(#,##0), 최근 것부터
from datetime import date
assert data_rows[0][0] == ('A', float((date(2026, 11, 29) - date(1899, 12, 30)).days), 5)
assert data_rows[-1][0][1] == float((date(2026, 9, 1) - date(1899, 12, 30)).days)
assert [r[3][1] for r in data_rows] == [8000.0, 3000000.0, 5000.0, 32000.0] and data_rows[0][3][2] == 2
assert data_rows[2][4][1] == '라떼, &quot;따뜻하게&quot; &lt;샷&gt;' or data_rows[2][4][1] == '라떼, "따뜻하게" &lt;샷&gt;'
assert data_rows[2][5][1] == '지은' and data_rows[1][1][1] == '수입'
summary = {r[0][1]: r[1][1] for r in ([c for c in row if c[0] in 'CD'] for row in rows[5:]) if len(r) == 2}
assert summary['지출 합계'] == 45000.0 and summary['수입 합계'] == 3000000.0 and summary['남음 (수입 − 지출)'] == 2955000.0, summary
cats = sheet_rows(body, 2)
assert [c[1] for c in cats[0]] == ['구분', '분류', '건수', '합계', '비율']
assert [(r[1][1], r[2][1], r[3][1]) for r in cats[1:]] == [('식비', 1.0, 32000.0), ('카페', 2.0, 13000.0), ('급여', 1.0, 3000000.0)]
assert abs(cats[1][4][1] - round(32000 / 45000, 4)) < 1e-9 and cats[1][4][2] == 4

# ---- 사람·구분 거르기 그대로, 파일 이름에도
code, data, _ = call('/api/ledger/export', {'from': '2026-09-01', 'to': '2026-11-29', 'who': jieun, 'type': 'expense'}, cookie=admin)
code, body, h = raw(data['url'])
assert unquote(h['Content-Disposition'].split("''", 1)[1]) == '가계부_2026-09-01_2026-11-29_지은_지출.xlsx'
rows = sheet_rows(body, 1)
assert len([r for r in rows[1:] if r and r[0][0] == 'A']) == 1
labels = [c[1] for row in rows for c in row if c[0] == 'C']
assert '지출 합계' in labels and '수입 합계' not in labels and '사람' in labels

# ---- 하루만, 기록이 없어도 파일은 만들어짐
code, data, _ = call('/api/ledger/export', {'from': '2026-01-05', 'to': '2026-01-05'}, cookie=admin)
code, body, h = raw(data['url'])
assert code == 200 and unquote(h['Content-Disposition'].split("''", 1)[1]) == '가계부_2026-01-05.xlsx'
assert len(sheet_rows(body, 2)) == 1

# ---- 모르는 열쇠·지난 주소는 410
assert raw('/api/ledger/export/' + 'A' * 24 + '.xlsx')[0] == 410
token = data['url'].split('/')[-1][:-5]
ledger._exports[token]['until'] = 0
assert raw(data['url'])[0] == 410

srv.shutdown()
print('가계부 기간 보기·엑셀 내보내기 OK')
