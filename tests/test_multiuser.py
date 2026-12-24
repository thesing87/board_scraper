"""여러 회원이 예전 관리자 전용 기능(주식·노래·충전기·NAS 상태·유지비 저장 조건)을 각자 쓰기
- 기능을 받지 않은 회원은 403, 받으면 자기 것만 (남의 것은 보이지도 고치지도 못함), 관리자는 늘
- 주식: 토스 계좌는 원래 관리자에게만, 회원은 직접 넣은 종목·자기 자산 추이·자기 알림 설정
- 예전 DB(주인 없는 주식 표·유지비 조건)는 원래 관리자 것으로 옮김
- 대시보드 배치·유지비 입력값은 계정에 (/api/prefs)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import tempfile, threading, socket, json, sqlite3, urllib.request, urllib.error
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='관리자',
                  TOSS_CLIENT_ID='', TOSS_CLIENT_SECRET='', EV_CHARGER_API_KEY='test-key', KARAOKE_MUSIC_DIR='')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import config

# ---- 예전 모양 DB: 주인 칸 없는 주식 표·유지비 조건 (init_db가 원래 관리자 것으로 옮겨야 함)
os.makedirs(os.path.dirname(config.DB_FILE) or '.', exist_ok=True)
with sqlite3.connect(config.DB_FILE) as old:
    old.executescript("""
        CREATE TABLE stock_history (day TEXT PRIMARY KEY, value REAL NOT NULL, purchase REAL NOT NULL, pl REAL NOT NULL, day_pl REAL NOT NULL,
                                    cash REAL, rate REAL, items_json TEXT NOT NULL, updated_at TEXT NOT NULL);
        CREATE TABLE stock_history_est (day TEXT PRIMARY KEY, value REAL NOT NULL, purchase REAL NOT NULL, pl REAL NOT NULL, items_json TEXT NOT NULL);
        CREATE TABLE stock_manual (id INTEGER PRIMARY KEY AUTOINCREMENT, broker TEXT NOT NULL, symbol TEXT NOT NULL, name TEXT NOT NULL,
                                   market TEXT NOT NULL DEFAULT '', currency TEXT NOT NULL, quantity REAL NOT NULL, avg_price REAL NOT NULL,
                                   memo TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
        CREATE TABLE ev_presets (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, values_json TEXT NOT NULL, created_at TEXT NOT NULL);
        INSERT INTO stock_history VALUES('2026-12-01', 1000, 900, 100, 10, 0, 1390, '[]', 'x');
        INSERT INTO stock_history_est VALUES('2026-11-01', 800, 900, -100, '[]');
        INSERT INTO stock_manual(broker, symbol, name, currency, quantity, avg_price, created_at, updated_at)
            VALUES('키움증권', '035720', '카카오', 'KRW', 10, 40000, 'x', 'x');
        INSERT INTO ev_presets(name, values_json, created_at) VALUES('예전 조건', '{}', 'x');
    """)

import storage, web_server, accounts, stocks, stock_alerts, karaoke, ev_charger, ev_store, user_prefs
from common import owner_login

storage.init_db()
owner_login()
with storage._db() as conn:
    OWNER = conn.execute("SELECT id FROM ledger_users WHERE is_admin = 1").fetchone()['id']
    assert [r['user_id'] for r in conn.execute("SELECT user_id FROM stock_history")] == [OWNER]
    assert [r['user_id'] for r in conn.execute("SELECT user_id FROM stock_history_est")] == [OWNER]
    assert [r['user_id'] for r in conn.execute("SELECT user_id FROM stock_manual")] == [OWNER]
    assert [r['user_id'] for r in conn.execute("SELECT user_id FROM ev_presets")] == [OWNER]
storage._initialized = False
storage.init_db()   # 두 번 불러도 그대로
print('예전 DB 옮기기 OK')

with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{port}'


def call(path, body=None, token=''):
    cookie = f'board_session={token}; ledger_session={token}' if token else ''
    r = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None,
                               method='POST' if body is not None else 'GET',
                               headers={'Content-Type': 'application/json', 'Cookie': cookie})
    try:
        with urllib.request.urlopen(r) as res:
            return res.status, json.loads(res.read())
    except urllib.error.HTTPError as e:
        data = e.read()
        try:
            return e.code, (json.loads(data) if data else {})
        except ValueError:
            return e.code, {}


def member(login_id, features):
    accounts.signup(login_id, login_id, 'pw1234')
    with storage._db() as conn:
        uid = conn.execute("SELECT id FROM ledger_users WHERE login_id = ?", (login_id,)).fetchone()['id']
    accounts.approve(uid)
    accounts.set_features(uid, list(features))
    return accounts.login(login_id, 'pw1234')[0], uid


ADMIN = owner_login()
ALL = ['stocks', 'karaoke', 'charger', 'nas', 'ev']
A, A_ID = member('alice1', ALL)
B, B_ID = member('bobby1', ALL)
N, N_ID = member('nobody1', [])
assert {'stocks', 'karaoke', 'charger', 'nas'} <= set(accounts.FEATURE_KEYS)

# ---- 기능이 없으면 403
assert call('/api/ledger/stocks', token=N)[0] == 403
assert call('/api/ledger/karaoke', token=N)[0] == 403
assert call('/api/ev-charger', {'action': 'list'}, N)[0] == 403
assert call('/api/system', {}, N)[0] == 403
assert call('/api/ev', {'action': 'list'}, N)[0] == 403
assert call('/api/system', {})[0] == 401                        # 로그인 전
assert call('/api/system', {}, A)[0] == 200                     # 'NAS 상태'를 받은 회원
assert call('/api/system', {}, ADMIN)[0] == 200
print('기능 확인 OK')

# ---- 주식: 회원마다 자기 종목, 토스 계좌는 원래 관리자만
INFO = {'035720': {'name': '카카오', 'market': 'KOSPI', 'currency': 'KRW'}, '005930': {'name': '삼성전자', 'market': 'KOSPI', 'currency': 'KRW'}}
stocks.configured = lambda: True
stocks.stock_info = lambda syms: {s: INFO[s] for s in syms if s in INFO}
stocks.usd_krw = lambda: 1390.0
stocks.market_open = lambda now=None: {'KR': False, 'US': False}
stocks.prices = lambda syms: {s: 50000.0 for s in syms}
stocks.prev_close = lambda s: 49000.0
toss_calls = []
stocks._toss_holdings = lambda: toss_calls.append(1) or {'items': [{'symbol': '005930', 'name': '삼성전자', 'marketCountry': 'KR', 'currency': 'KRW',
                                                                    'quantity': '1', 'lastPrice': '70000', 'averagePurchasePrice': '60000',
                                                                    'marketValue': {'purchaseAmount': '60000', 'amount': '70000'},
                                                                    'dailyProfitLoss': {'amount': '0'}}]}
stocks._toss_cash = lambda: {'KRW': 1000.0}
st, a_state = call('/api/ledger/stocks', token=A)
assert st == 200 and a_state['items'] == [] and a_state['toss'] is False and a_state['cash'] is None and not toss_calls, a_state
st, o_state = call('/api/ledger/stocks', token=ADMIN)
assert st == 200 and {i['source'] for i in o_state['items']} == {'toss', 'manual'} and o_state['toss'] is True
assert call('/api/ledger/stocks', {'action': 'add', 'broker': 'KB증권', 'symbol': '035720', 'quantity': 3, 'avg_price': 45000}, A)[0] == 200
a_items = call('/api/ledger/stocks', token=A)[1]['items']
assert [(i['broker'], i['quantity']) for i in a_items] == [('KB증권', 3)]
assert call('/api/ledger/stocks', token=B)[1]['items'] == []
assert [i['broker'] for i in call('/api/ledger/stocks', token=ADMIN)[1]['items'] if i['source'] == 'manual'] == ['키움증권']
# 남의 종목은 고치거나 지울 수 없음
a_id = a_items[0]['id']
assert call('/api/ledger/stocks', {'action': 'delete', 'id': a_id}, B)[0] == 400
assert call('/api/ledger/stocks', {'action': 'update', 'id': a_id, 'broker': 'X', 'quantity': 1, 'avg_price': 1}, B)[0] == 400
assert call('/api/ledger/stocks', token=A)[1]['items'][0]['quantity'] == 3
# 자산 추이도 회원마다
assert stocks.record_history(stocks.state({'id': A_ID, 'owner': False}), user={'id': A_ID, 'owner': False})
assert [r['value'] for r in stocks.history(user={'id': A_ID, 'owner': False})] == [150000]
assert [r['day'] for r in stocks.history()] == ['2026-12-01']        # 원래 관리자 것은 그대로
# 알림 설정도 회원마다, 알림은 회원은 앱으로 (텔레그램 아님)
assert call('/api/ledger/stocks', {'action': 'settings', 'alerts': {'morning_hour': 9}}, A)[0] == 200
assert call('/api/ledger/stocks/settings', token=A)[1]['alerts']['morning_hour'] == 9
assert call('/api/ledger/stocks/settings', token=B)[1]['alerts']['morning_hour'] == 8
assert call('/api/ledger/stocks/settings', token=A)[1]['channel'] == 'push'
assert call('/api/ledger/stocks/settings', token=ADMIN)[1]['channel'] == 'telegram'
st, b = call('/api/ledger/stocks', {'action': 'test-alert'}, A)
assert st == 400 and '휴대폰' in b['message'], b                    # 앱에 로그인한 휴대폰이 없음
assert {u['id'] for u in stock_alerts.stock_users()} == {OWNER, A_ID}   # 종목 없는 회원은 확인하지 않음
print('주식 OK')

# ---- 노래: 자기 녹음만
with storage._db() as conn, conn:
    def rec(uid, client, kind='app'):
        sid = conn.execute("INSERT INTO karaoke_sessions(client_id, user_id, title, started_at, duration, size, status, ext, kind, created_at, updated_at) "
                           "VALUES(?, ?, ?, '2026-12-14 20:00', 100, 10, 'ready', 'm4a', ?, 'x', 'x')", (client, uid, client, kind)).lastrowid
        gid = conn.execute("INSERT INTO karaoke_songs(session_id, start, title) VALUES(?, 0, ?)", (sid, client + ' 곡')).lastrowid
        return sid, gid
    sa, ga = rec(A_ID, 'alice-rec1')
    sb, gb = rec(B_ID, 'bobby-rec1')
    sf, gf = rec(0, 'folder-2026-12-01', 'folder')
ids = lambda t: {s['id'] for s in call('/api/ledger/karaoke', token=t)[1]['sessions']}
assert ids(A) == {sa} and ids(B) == {sb} and ids(ADMIN) == {sf}      # 폴더 녹음은 원래 관리자 것
assert call(f'/api/ledger/karaoke/session?id={sb}', token=A)[0] == 404
assert call(f'/api/ledger/karaoke/session?id={sa}', token=A)[0] == 200
assert call(f'/api/ledger/karaoke/audio/{sb}', token=A)[0] == 404
assert call('/api/ledger/karaoke', {'action': 'rename', 'id': sb, 'title': '바꿈'}, A)[0] == 400
assert call('/api/ledger/karaoke', {'action': 'song-title', 'song': gb, 'title': '바꿈'}, A)[0] == 400
assert call('/api/ledger/karaoke', {'action': 'delete', 'id': sb}, A)[0] == 400
assert call(f'/api/ledger/karaoke/session?id={sb}', token=B)[1]['session']['title'] == 'bobby-rec1'
assert call('/api/ledger/karaoke/search?q=rec1', token=A)[1]['sessions'][0]['id'] == sa
assert len(call('/api/ledger/karaoke/search?q=rec1', token=A)[1]['sessions']) == 1
# 남이 시작한 녹음 이름으로는 이어 올리지 못함
assert call('/api/ledger/karaoke', {'action': 'begin', 'client': 'shared-client1', 'started_at': '2026-12-14 20:00'}, A)[0] == 200
assert call('/api/ledger/karaoke', {'action': 'begin', 'client': 'shared-client1', 'started_at': '2026-12-14 20:00'}, B)[0] == 400
r = urllib.request.Request(BASE + '/api/ledger/karaoke-upload?client=shared-client1&offset=0', data=b'abc', method='POST',
                           headers={'Cookie': f'ledger_session={B}', 'Content-Type': 'application/octet-stream'})
try:
    urllib.request.urlopen(r)
    raise AssertionError('남의 녹음에 올림')
except urllib.error.HTTPError as e:
    assert e.code == 400
print('노래 OK')

# ---- 충전기: 등록은 사람마다, 같은 충전기를 여럿이 등록해도 따로
class Res:
    status_code = 200
    text = ''

    def json(self):
        return {'resultCode': '00', 'totalCount': 1, 'items': {'item': [
            {'statId': 'ST01', 'chgerId': '01', 'statNm': '우리 아파트', 'addr': '어딘가', 'chgerType': '02', 'stat': '3'}]}}


fake_get = lambda *a, **k: Res()
ev_charger.add('ST01', '01', '11110', get=fake_get, user=None)                                  # 원래 관리자
ev_charger.add('ST01', '01', '11110', get=fake_get, user={'id': A_ID, 'owner': False})
mine = lambda t: [w['id'] for w in call('/api/ev-charger', {'action': 'list'}, t)[1]['watches']]
assert mine(ADMIN) == ['ST01-01'] and mine(A) == [f'u{A_ID}-ST01-01'] and mine(B) == []
assert call('/api/ev-charger', {'action': 'delete', 'id': f'u{A_ID}-ST01-01'}, B)[0] == 400
assert call('/api/ev-charger', {'action': 'set', 'id': 'ST01-01', 'on': True}, A)[0] == 400
assert call('/api/ev-charger', {'action': 'set', 'id': f'u{A_ID}-ST01-01', 'on': True}, A)[0] == 200
assert call('/api/ev-charger', {'action': 'list'}, A)[1]['channel'] == 'push'
# 빈자리 알림: 원래 관리자는 텔레그램, 회원은 앱으로 (각자 자기 등록만)
ev_charger._store(ev_charger.WATCH_KEY, [dict(w, on=True) for w in ev_charger.watches()])
pushed, tg = [], []
ev_charger._push = lambda uid: (lambda text: pushed.append((uid, text)) or True)
ev_charger._default_send = lambda text: tg.append(text) or True
Res.json = lambda self: {'resultCode': '00', 'totalCount': 1, 'items': {'item': [
    {'statId': 'ST01', 'chgerId': '01', 'statNm': '우리 아파트', 'addr': '어딘가', 'chgerType': '02', 'stat': '2'}]}}
ev_charger.tick(now_ts=10 ** 10, get=fake_get)
assert len(tg) == 1 and [u for u, _ in pushed] == [A_ID], (tg, pushed)
# 기능을 빼면 그 회원 알림은 멈춤
accounts.set_features(A_ID, [f for f in ALL if f != 'charger'])
assert call('/api/ev-charger', {'action': 'list'}, A)[0] == 403
accounts.set_features(A_ID, ALL)
print('충전기 OK')

# ---- 유지비 저장 조건: 회원마다
assert [p['name'] for p in call('/api/ev', {'action': 'list'}, ADMIN)[1]['presets']] == ['예전 조건']
assert call('/api/ev', {'action': 'list'}, A)[1]['presets'] == []
vals = {'dist': 1500, 'evEffIn': 5.0, 'evLoss': 10, 'evPrice': 300, 'iceEff': 12, 'icePrice': 1700}
st, b = call('/api/ev', {'action': 'add', 'name': '내 차', 'values': vals}, A)
assert st == 200, b
a_preset = call('/api/ev', {'action': 'list'}, A)[1]['presets'][0]['id']
assert call('/api/ev', {'action': 'delete', 'id': a_preset}, B)[0] == 400
assert call('/api/ev', {'action': 'list'}, B)[1]['presets'] == []
print('유지비 조건 OK')

# ---- 화면 설정 (대시보드 배치·유지비 입력값): 계정마다
layout = [{'id': 'card-stocks', 'w': 6, 'h': None}]
assert call('/api/prefs', {'action': 'set', 'key': 'dashboard_layout', 'value': layout}, A)[0] == 200
assert call('/api/prefs', {'action': 'get'}, A)[1]['prefs'] == {'dashboard_layout': layout}
assert call('/api/prefs', {'action': 'get'}, B)[1]['prefs'] == {}
assert call('/api/prefs', {'action': 'set', 'key': 'evice', 'value': {'dist': 900}}, B)[0] == 200
assert call('/api/prefs', {'action': 'get', 'keys': ['evice']}, B)[1]['prefs'] == {'evice': {'dist': 900}}
assert call('/api/prefs', {'action': 'set', 'key': 'games_order', 'value': ['skyisle', 'sudoku']}, B)[0] == 200
assert call('/api/prefs', {'action': 'get', 'keys': ['games_order']}, B)[1]['prefs'] == {'games_order': ['skyisle', 'sudoku']}
assert call('/api/prefs', {'action': 'get', 'keys': ['games_order']}, A)[1]['prefs'] == {}
assert call('/api/prefs', {'action': 'set', 'key': 'nope', 'value': {}}, A)[0] == 400
assert call('/api/prefs', {'action': 'set', 'key': 'evice', 'value': 'x' * 10}, A)[0] == 400
assert call('/api/prefs', {'action': 'get'})[0] == 401
assert call('/api/prefs', {'action': 'get'}, N)[0] == 200                      # 기능 없이도 자기 설정은
print('화면 설정 OK')

print('모두 OK')
srv.shutdown()
