"""주식 (stocks.py, /api/ledger/stocks): 가계부 관리자만, 토스증권 API는 가짜로 바꿔 시험
- 토스 보유 주식 + 직접 넣은 종목(현재가·전날 종가는 토스) → 원화 환산·합계·오늘 등락
- 직접 입력 더하기·고치기·지우기와 거절, 종목 찾기, 차트(1일은 마지막 거래 시간대만, 많으면 솎음), 상세(거래 내역은 그 종목만)
- 토큰: 받아 둔 것을 다시 쓰고, 401이면 한 번만 새로 받음 · 429는 쉬고 다시 · 403은 허용 IP 안내"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import tempfile, threading, socket, json, urllib.request, urllib.error
from datetime import datetime, timedelta
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', ADMIN_PASSWORD='Secr3t!', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범',
                  TOSS_CLIENT_ID='', TOSS_CLIENT_SECRET='')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, ledger, stocks

storage.init_db()
import time, types
stocks.time = types.SimpleNamespace(time=time.time, sleep=lambda s: None)   # 429·종목 목록 간격은 기다리지 않음 (stocks.py 안에서만)
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{port}'


def call(path, body=None, cookie=''):
    r = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None,
                               method='POST' if body is not None else 'GET',
                               headers={'Content-Type': 'application/json', 'Cookie': cookie})
    try:
        with urllib.request.urlopen(r) as res:
            return res.status, json.loads(res.read())
    except urllib.error.HTTPError as e:
        data = e.read()
        return e.code, (json.loads(data) if data else {})


def login(name, password):
    r = urllib.request.Request(BASE + '/api/ledger/session', data=json.dumps({'action': 'login', 'name': name, 'password': password}).encode(),
                               method='POST', headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(r) as res:
        return (res.headers.get('Set-Cookie') or '').split(';')[0]


# ---- 가짜 토스증권
class Res:
    def __init__(self, status, body, headers=None):
        self.status_code, self._body, self.headers = status, body, headers or {}

    def json(self):
        return self._body


ok = lambda result: Res(200, {'result': result})
err = lambda status, code: Res(status, {'error': {'requestId': 'x', 'code': code, 'message': ''}})
now = datetime.now().astimezone()
minute_candles = [{'timestamp': (now - timedelta(minutes=i)).isoformat(), 'closePrice': str(100 + i % 7), 'currency': 'KRW'} for i in range(150)] \
    + [{'timestamp': (now - timedelta(hours=20, minutes=i)).isoformat(), 'closePrice': '90', 'currency': 'KRW'} for i in range(50)]
TOSS = {
    'holdings': {'items': [
        {'symbol': '005930', 'name': '삼성전자', 'marketCountry': 'KR', 'currency': 'KRW', 'quantity': '12', 'lastPrice': '72400',
         'averagePurchasePrice': '68000', 'marketValue': {'purchaseAmount': '816000', 'amount': '868800'},
         'profitLoss': {'amount': '52800', 'rate': '0.0647'}, 'dailyProfitLoss': {'amount': '-7000', 'rate': '-0.0080'}},
        {'symbol': 'AAPL', 'name': 'Apple Inc.', 'marketCountry': 'US', 'currency': 'USD', 'quantity': '5', 'lastPrice': '231.40',
         'averagePurchasePrice': '198', 'marketValue': {'purchaseAmount': '990', 'amount': '1157'},
         'profitLoss': {'amount': '167', 'rate': '0.1687'}, 'dailyProfitLoss': {'amount': '6.9', 'rate': '0.0060'}}]},
    'info': {'005930': {'symbol': '005930', 'name': '삼성전자', 'market': 'KOSPI', 'currency': 'KRW'},
             'AAPL': {'symbol': 'AAPL', 'name': '애플', 'market': 'NASDAQ', 'currency': 'USD'},
             '035720': {'symbol': '035720', 'name': '카카오', 'market': 'KOSPI', 'currency': 'KRW'}},
    'prices': {'035720': '38900', 'AAPL': '231.40'},
    'prev': {'035720': '38440', 'AAPL': '230.02', '005930': '73000'},
    'universe': {'KOSPI': [{'symbol': '035720', 'name': '카카오', 'securityType': 'STOCK'}, {'symbol': '005930', 'name': '삼성전자', 'securityType': 'STOCK'},
                           {'symbol': '005935', 'name': '삼성전자우', 'securityType': 'STOCK'}],
                 'NASDAQ': [{'symbol': 'AAPL', 'name': '애플', 'securityType': 'STOCK'}]},
    'tx': [{'transactionType': 'BUY', 'symbol': 'AAPL', 'currency': 'USD', 'quantity': '2', 'filledPrice': '205.10', 'amount': '410.20',
            'settlementDate': '2026-10-14', 'settled': True, 'isCancellation': False},
           {'transactionType': 'BUY', 'symbol': '005930', 'currency': 'KRW', 'quantity': '12', 'filledPrice': '68000', 'amount': '816000',
            'settlementDate': '2026-09-01', 'settled': True, 'isCancellation': False},
           {'transactionType': 'DIVIDEND', 'symbol': 'AAPL', 'currency': 'USD', 'quantity': None, 'filledPrice': None, 'amount': '1.2',
            'settlementDate': '2026-08-15', 'settled': True, 'isCancellation': False}],
}
log = []
fake = {'tokens': 0, 'valid': None, 'fail_next': None}


class Session:
    def post(self, url, data=None, timeout=None):
        assert url.endswith('/oauth2/token') and data['grant_type'] == 'client_credentials' and data['client_id'] == 'cid'
        fake['tokens'] += 1
        fake['valid'] = f"t{fake['tokens']}"
        return Res(200, {'access_token': fake['valid'], 'token_type': 'Bearer', 'expires_in': 86400})

    def get(self, url, params=None, headers=None, timeout=None):
        path = url.split('openapi.tossinvest.com')[1]
        params = params or {}
        log.append((path, dict(params)))
        assert '/orders' not in path and '/conditional-orders' not in path   # 주문 API는 부르지 않음
        if fake['fail_next']:
            r, fake['fail_next'] = fake['fail_next'], None
            return r
        if headers.get('Authorization') != 'Bearer ' + str(fake['valid']):
            return err(401, 'token-revoked')
        acct = headers.get('X-Tossinvest-Account')
        if path == '/api/v1/accounts':
            return ok([{'accountNo': '1', 'accountSeq': 7, 'accountType': 'BROKERAGE'}])
        if path in ('/api/v1/holdings', '/api/v1/buying-power', '/api/v1/transactions'):
            assert acct == '7', (path, acct)
        if path == '/api/v1/holdings':
            return ok(TOSS['holdings'])
        if path == '/api/v1/buying-power':
            return ok({'currency': params['currency'], 'cashBuyingPower': '132400' if params['currency'] == 'KRW' else '0'})
        if path == '/api/v1/exchange-rate':
            return ok({'rate': '1395', 'midRate': '1390'})
        if path == '/api/v1/stocks':
            return ok([TOSS['info'][s] for s in params['symbols'].split(',') if s in TOSS['info']])
        if path == '/api/v1/prices':
            return ok([{'symbol': s, 'lastPrice': TOSS['prices'][s], 'currency': 'KRW'} for s in params['symbols'].split(',') if s in TOSS['prices']])
        if path == '/api/v1/candles':
            if params['interval'] == '1d' and params['count'] == 2:
                p = TOSS['prev'].get(params['symbol'])
                return ok({'candles': [{'closePrice': '1'}, {'closePrice': p}] if p else [], 'nextBefore': None})
            if params['interval'] == '1m':
                start = 0 if 'before' not in params else int(params['before'])
                page = minute_candles[start:start + params['count']]
                return ok({'candles': page, 'nextBefore': str(start + len(page)) if start + len(page) < len(minute_candles) else None})
            days = [{'timestamp': (now - timedelta(days=i)).isoformat(), 'closePrice': str(200 + i), 'currency': 'USD'} for i in range(1200)]
            start = int(params.get('before') or 0)
            page = days[start:start + params['count']]
            return ok({'candles': page, 'nextBefore': str(start + len(page)) if start + len(page) < len(days) else None})
        if path == '/api/v1/stocks/all':
            return ok(TOSS['universe'].get(params['market'], []))
        if path == '/api/v1/market-calendar/KR':   # 국내는 지금 정규장 중
            reg = {'startTime': (now - timedelta(hours=1)).isoformat(), 'endTime': (now + timedelta(hours=1)).isoformat()}
            return ok({'today': {'date': now.date().isoformat(), 'integrated': {'regularMarket': reg}}, 'previousBusinessDay': None})
        if path == '/api/v1/market-calendar/US':   # 미국은 휴장
            return ok({'today': {'date': now.date().isoformat(), 'regularMarket': None}, 'previousBusinessDay': {'regularMarket': {
                'startTime': (now - timedelta(days=1, hours=2)).isoformat(), 'endTime': (now - timedelta(days=1)).isoformat()}}})
        if path == '/api/v1/transactions':
            assert params['transactionTypes'] == 'BUY,SELL'
            return ok({'transactions': TOSS['tx'], 'nextCursor': None, 'hasNext': False})
        raise AssertionError(path)


stocks._session = Session()

# ---- 로그인 없으면 401, 관리자가 아니면 403, 페이지는 열림
assert call('/api/ledger/stocks')[0] == 401 and call('/api/ledger/stocks', {'action': 'add'})[0] == 401
with urllib.request.urlopen(BASE + '/stocks/') as res:
    assert res.status == 200 and '주식' in res.read().decode()
from common import owner_login
owner_login()   # 원래 관리자 비밀번호를 정함 (관리자 암호는 없어요)
admin = login('임기범', 'Secr3t!')
ledger.signup('지은', 'pw1234')
ledger.approve(next(p['id'] for p in ledger.people()['pending'] if p['name'] == '지은'))
member = login('지은', 'pw1234')
assert call('/api/ledger/stocks', cookie=member)[0] == 403 and call('/api/ledger/stocks/summary', cookie=member)[0] == 403
assert call('/api/ledger/stocks', {'action': 'delete', 'id': 1}, member)[0] == 403

# ---- 키가 없으면: 설정 안내, 토스를 부르지 않음, 직접 넣기도 거절(현재가·종목 확인을 못 함)
code, r = call('/api/ledger/stocks', cookie=admin)
assert code == 200 and r['configured'] is False and r['items'] == [] and not log, r
code, r = call('/api/ledger/stocks', {'action': 'add', 'broker': '키움증권', 'symbol': '035720', 'quantity': 20, 'avg_price': 48000}, admin)
assert code == 400 and 'API 키' in r['message'], r
assert call('/api/ledger/stocks/summary', cookie=admin)[1]['configured'] is False

stocks.TOSS_CLIENT_ID, stocks.TOSS_CLIENT_SECRET = 'cid', 'secret'

# ---- 직접 넣기: 거절 이유, 잘 넣으면 이름·시장·통화는 토스에서
bad = [({'broker': '', 'symbol': '035720', 'quantity': 1, 'avg_price': 1}, '증권사'), ({'broker': '키움증권', 'symbol': '', 'quantity': 1, 'avg_price': 1}, '종목'),
       ({'broker': '키움증권', 'symbol': '035720', 'quantity': 0, 'avg_price': 1}, '수량'), ({'broker': '키움증권', 'symbol': '035720', 'quantity': 1, 'avg_price': '1'}, '평균 단가'),
       ({'broker': '키움증권', 'symbol': 'ZZZZ', 'quantity': 1, 'avg_price': 1}, '찾을 수 없는'), ({'broker': '키움증권', 'symbol': '035720', 'quantity': True, 'avg_price': 1}, '수량'),
       ({'broker': '키움증권', 'symbol': '035720', 'quantity': 1, 'avg_price': 1, 'memo': 'x' * 31}, '메모')]
for body, word in bad:
    code, r = call('/api/ledger/stocks', {'action': 'add', **body}, admin)
    assert code == 400 and word in r['message'], (body, r)
assert call('/api/ledger/stocks', {'action': 'nope'}, admin)[0] == 400
code, r = call('/api/ledger/stocks', {'action': 'add', 'broker': ' 키움증권 ', 'symbol': '035720', 'quantity': 20, 'avg_price': 48000, 'memo': 'ISA 계좌'}, admin)
assert code == 200, r
kakao = r['id']
row = stocks.manual_rows()[0]
assert (row['broker'], row['name'], row['market'], row['currency'], row['quantity'], row['avg_price'], row['memo']) == ('키움증권', '카카오', 'KOSPI', 'KRW', 20, 48000, 'ISA 계좌')
assert fake['tokens'] == 1

# ---- 모아 보기: 토스 2종목 + 직접 1종목, 원화 환산(매매기준율 1390), 예수금, 합계
code, r = call('/api/ledger/stocks?refresh=1', cookie=admin)
assert code == 200 and r['configured'] and r['rate'] == 1390 and not r['errors'], r
items = {i['key']: i for i in r['items']}
assert set(items) == {'toss-005930', 'toss-AAPL', f'm-{kakao}'}
apple, sam, kk = items['toss-AAPL'], items['toss-005930'], items[f'm-{kakao}']
assert apple['name'] == '애플' and apple['broker'] == '토스증권' and apple['currency'] == 'USD'   # 한글 이름은 종목 정보에서
assert round(apple['value_krw']) == round(1157 * 1390) and round(apple['pl_krw']) == round(167 * 1390) and round(apple['day_krw'], 1) == round(6.9 * 1390, 1)
assert sam['value_krw'] == 868800 and sam['day_krw'] == -7000 and abs(sam['pl_rate'] - 52800 / 816000) < 1e-9
# 오늘 등락률은 토스의 dailyProfitLoss.rate(원금 대비)도, 일간 손익(기준가가 종가와 다를 수 있음)도 아니라 전날 종가 대비 (= 주가 등락률).
# 오늘 손익 금액은 토스 값 그대로
assert abs(sam['day_rate'] - (72400 - 73000) / 73000) < 1e-12 and abs(apple['day_rate'] - (231.40 - 230.02) / 230.02) < 1e-12
assert sam['day_krw'] == -7000
# 전날 종가를 못 받으면 어제 평가금액(평가금액 − 오늘 손익) 대비로 어림
_prev = TOSS['prev'].pop('005930'); stocks.clear_cache()
assert abs(next(i for i in stocks.state()['items'] if i['key'] == 'toss-005930')['day_rate'] - (-7000 / (868800 + 7000))) < 1e-12
TOSS['prev']['005930'] = _prev; stocks.clear_cache(); stocks.state()   # 아래 '기억한 것' 시험을 위해 다시 채워 둠
assert kk['source'] == 'manual' and kk['price'] == 38900 and kk['value_krw'] == 778000 and kk['pl_krw'] == -182000
assert kk['day_krw'] == 20 * (38900 - 38440) and abs(kk['day_rate'] - (38900 - 38440) / 38440) < 1e-9
t = r['totals']
assert round(t['value']) == round(868800 + 1157 * 1390 + 778000) and round(t['pl']) == round(52800 + 167 * 1390 - 182000) and t['count'] == 3
assert abs(t['day'] - (-7000 + 6.9 * 1390 + 9200)) < 1e-6 and abs(t['day_rate'] - t['day'] / (t['value'] - t['day'])) < 1e-12
assert r['cash'] == {'KRW': 132400, 'USD': 0}
assert r['market_open'] == {'KR': True, 'US': False}, r['market_open']   # 화면은 열린 장의 종목이 있으면 30초마다 새로

# ---- 장 운영 정보를 못 받으면 평일 고정 시간으로 어림 (국내 9:00~15:30, 미국 23:30~다음 날 6:00 KST)
K = stocks.KST
rough = lambda *a: (stocks._rough_open(datetime(*a, tzinfo=K), 'KR'), stocks._rough_open(datetime(*a, tzinfo=K), 'US'))
assert rough(2026, 11, 30, 10, 0) == (True, False)      # 월 10:00
assert rough(2026, 11, 30, 15, 30) == (False, False)    # 월 15:30 (끝)
assert rough(2026, 11, 30, 23, 40) == (False, True)     # 월 23:40
assert rough(2026, 12, 5, 3, 0) == (False, True)        # 토 3:00 (미국 금요일 장)
assert rough(2026, 12, 6, 23, 40) == (False, False)     # 일 23:40
assert rough(2026, 11, 30, 3, 0) == (False, False)      # 월 3:00 (미국 일요일)
assert not stocks._in_session(datetime.now().astimezone(), {'integrated': None}, 'KR')
assert fake['tokens'] == 1 and [p for p, _ in log].count('/api/v1/accounts') == 1   # 토큰·계좌는 받아 둔 것

# ---- 잠깐은 기억한 것으로 (잔고를 다시 부르지 않음), refresh=1이면 새로
n = len(log)
call('/api/ledger/stocks', cookie=admin)
assert len(log) == n
call('/api/ledger/stocks?refresh=1', cookie=admin)
assert len(log) > n

# ---- YeYe홈 카드용 합계
code, s = call('/api/ledger/stocks/summary', cookie=admin)
assert code == 200 and s['configured'] and round(s['totals']['value']) == round(t['value']) and 'items' not in s

# ---- 고치기·지우기
code, r = call('/api/ledger/stocks', {'action': 'update', 'id': kakao, 'broker': '미래에셋증권', 'quantity': 25.5, 'avg_price': 47000, 'memo': ''}, admin)
assert code == 200, r
row = stocks.manual_rows()[0]
assert (row['broker'], row['quantity'], row['avg_price'], row['memo'], row['symbol']) == ('미래에셋증권', 25.5, 47000, '', '035720')
assert call('/api/ledger/stocks', {'action': 'update', 'id': 999, 'broker': 'x', 'quantity': 1, 'avg_price': 1}, admin)[0] == 400
assert call('/api/ledger/stocks', {'action': 'update', 'id': str(kakao), 'broker': 'x', 'quantity': 1, 'avg_price': 1}, admin)[0] == 400

# ---- 상세: 거래 내역은 그 종목의 매수·매도만, 비중·순위, 직접 넣은 것은 거래 내역 없음
code, dt = call('/api/ledger/stocks/detail?key=toss-AAPL&refresh=1', cookie=admin)
assert code == 200 and dt['market_label'] == '나스닥' and dt['prev_close'] == 230.02, dt
assert [(x['type'], x['quantity'], x['price'], x['date']) for x in dt['transactions']] == [('BUY', 2, 205.1, '2026-10-14')]
assert dt['count'] == 3 and dt['rank'] == 1 and 0 < dt['weight'] < 1
code, dt = call(f'/api/ledger/stocks/detail?key=m-{kakao}', cookie=admin)
assert code == 200 and dt['transactions'] == [] and dt['item']['broker'] == '미래에셋증권'
assert call('/api/ledger/stocks/detail?key=toss-ZZZ', cookie=admin)[0] == 400

# ---- 차트: 오래된 것부터, 1일은 마지막 거래 시간대(2시간 넘게 빈 곳 앞)만, 전체는 솎아서 300점
code, c = call('/api/ledger/stocks/candles?symbol=005930&range=1d', cookie=admin)
assert code == 200 and len(c['points']) == 150 and c['points'][0][0] < c['points'][-1][0], len(c['points'])
code, c = call('/api/ledger/stocks/candles?symbol=AAPL&range=3m', cookie=admin)
assert code == 200 and len(c['points']) == 66 and c['points'][-1][1] == 200 and c['currency'] == 'USD'
code, c = call('/api/ledger/stocks/candles?symbol=AAPL&range=all', cookie=admin)
assert code == 200 and len(c['points']) == stocks.CHART_POINTS and c['points'][-1][1] == 200 and c['points'][0][1] == 1399
assert call('/api/ledger/stocks/candles?symbol=../x&range=1d', cookie=admin)[0] == 400

# ---- 종목 찾기: 코드·이름, 보통주가 우선주보다 앞, 시장 이름, 목록은 파일에 둬서 다시 받지 않음
code, f = call('/api/ledger/stocks/search?q=' + urllib.parse.quote('삼성'), cookie=admin)
assert code == 200 and [x['symbol'] for x in f['items']] == ['005930', '005935'] and f['items'][0]['market_label'] == '코스피', f
assert [x['symbol'] for x in call('/api/ledger/stocks/search?q=aapl', cookie=admin)[1]['items']] == ['AAPL']
assert call('/api/ledger/stocks/search?q=aapl', cookie=admin)[1]['items'][0]['currency'] == 'USD'
assert os.path.exists(stocks.UNIVERSE_FILE)
n = [p for p, _ in log].count('/api/v1/stocks/all')
stocks._universe.update(at=0.0, items=None)    # 메모리를 비워도 파일에서
call('/api/ledger/stocks/search?q=' + urllib.parse.quote('카카오'), cookie=admin)
assert [p for p, _ in log].count('/api/v1/stocks/all') == n
code, q = call('/api/ledger/stocks/quote?symbol=035720', cookie=admin)
assert code == 200 and q['price'] == 38900

# ---- 자산 추이: 첫 기록 전 1년은 지금 수량 × 그날 종가로 어림(한 번만 만들어 둠), 하루 손익은 앞 줄과의 총 수익 차이, 그날 오른·내린 종목
stocks.clear_cache()
today = datetime.now(stocks.KST).strftime('%Y-%m-%d')
assert stocks.record_history(stocks.state())
code, h = call('/api/ledger/stocks/history', cookie=admin)
assert code == 200 and h['record_start'] == today, h.get('record_start')
days_ = h['days']
est = [d for d in days_ if d['est']]
assert len(est) == stocks.EST_DAYS and not days_[-1]['est'] and days_[-1]['day'] == today, (len(est), days_[-1])
assert all(d['day'] < today for d in est) and [d['day'] for d in days_] == sorted(d['day'] for d in days_)
assert days_[0]['dpl'] is None and all(d['dpl'] == d['pl'] - p['pl'] for p, d in zip(days_, days_[1:]))
assert len({d['purchase'] for d in est}) == 1   # 원금은 그대로
# 가짜 종가는 하루 지날 때마다 1씩 내려감(오늘 200, 어제 201…) → 어림 구간은 날마다 모두 내림
assert all(d['dpl'] < 0 and d['down'] and not d['up'] for d in est[1:]), est[1]
assert est[-1]['down'][0][0] in ('삼성전자', '애플', '카카오'), est[-1]
n = [p for p, _ in log].count('/api/v1/candles')
assert call('/api/ledger/stocks/history', cookie=admin)[1]['days'] == days_
assert [p for p, _ in log].count('/api/v1/candles') == n                  # 어림은 다시 만들지 않음

# ---- 토큰이 무효가 되면(다른 곳에서 새로 받음) 한 번만 새로 받아 다시 · 429는 쉬고 다시 · 403은 허용 IP 안내
stocks.clear_cache()
fake['valid'] = 'other'
code, r = call('/api/ledger/stocks', cookie=admin)
assert code == 200 and not r['errors'] and fake['tokens'] == 2, (r, fake)
stocks.clear_cache()
fake['fail_next'] = Res(429, {'error': {'code': 'too-many-requests'}}, {'Retry-After': '1'})
code, r = call('/api/ledger/stocks', cookie=admin)
assert code == 200 and not r['errors'], r
stocks.clear_cache()
fake['fail_next'] = err(403, 'forbidden-ip')
code, r = call('/api/ledger/stocks', cookie=admin)
assert code == 200 and any('허용 IP' in e for e in r['errors']), r
stocks.clear_cache()
fake['fail_next'] = err(403, 'forbidden-ip')
code, r = call('/api/ledger/stocks/candles?symbol=AAPL&range=1y', cookie=admin)
assert code == 502 and '허용 IP' in r['message'], r

# ---- 관심 종목: 관리자마다, 넣기·빼기·순서, 현재가·전날 종가·등락률·작은 그래프. 회원은 못 씀
stocks.clear_cache()
TOSS['info']['NVDA'] = {'symbol': 'NVDA', 'name': '엔비디아', 'market': 'NASDAQ', 'currency': 'USD'}
TOSS['prices']['NVDA'], TOSS['prev']['NVDA'] = '138.25', '139.70'
assert call('/api/ledger/stocks/watch', cookie=member)[0] == 403
assert call('/api/ledger/stocks', {'action': 'watch-add', 'symbol': 'NVDA'}, member)[0] == 403
assert call('/api/ledger/stocks/watch', cookie=admin)[1]['items'] == []
for body, word in [({'symbol': ''}, '종목'), ({'symbol': 'ZZZZ'}, '찾을 수 없는'), ({'symbol': 'a b'}, '종목')]:
    code, r = call('/api/ledger/stocks', {'action': 'watch-add', **body}, admin)
    assert code == 400 and word in r['message'], (body, r)
for sym in ('NVDA', '035720', 'nvda'):   # 같은 종목은 한 번만 (소문자도)
    code, r = call('/api/ledger/stocks', {'action': 'watch-add', 'symbol': sym}, admin)
    assert code == 200, r
assert r['symbols'] == ['NVDA', '035720'], r
code, w = call('/api/ledger/stocks/watch', cookie=admin)
assert code == 200 and [i['symbol'] for i in w['items']] == ['NVDA', '035720'], w
nv = w['items'][0]
assert nv['name'] == '엔비디아' and nv['country'] == 'US' and nv['market_label'] == '나스닥' and nv['price'] == 138.25 and nv['prev'] == 139.70, nv
assert abs(nv['day_rate'] - (138.25 - 139.70) / 139.70) < 1e-9 and len(nv['spark']) >= 2, nv
assert call('/api/ledger/stocks', {'action': 'watch-order', 'symbols': ['035720', 'NVDA']}, admin)[1]['symbols'] == ['035720', 'NVDA']
assert call('/api/ledger/stocks', {'action': 'watch-order', 'symbols': 'x'}, admin)[0] == 400
assert [i['symbol'] for i in call('/api/ledger/stocks/watch', cookie=admin)[1]['items']] == ['035720', 'NVDA']
assert {w['symbol'] for w in stocks.watch_all()} == {'035720', 'NVDA'}
# 다른 관리자(지은을 관리자로)는 자기 관심 종목만
with storage._db() as conn, conn:
    conn.execute("UPDATE ledger_users SET is_admin = 1 WHERE name = '지은'")
assert call('/api/ledger/stocks/watch', cookie=member)[1]['items'] == []
call('/api/ledger/stocks', {'action': 'watch-add', 'symbol': 'NVDA'}, member)
assert [w['symbol'] for w in stocks.watch_all()].count('NVDA') == 1      # 알림용은 같은 종목 하나
with storage._db() as conn, conn:
    conn.execute("UPDATE ledger_users SET is_admin = 0 WHERE name = '지은'")
# 상세 (갖고 있지 않은 종목): 현재가·전날 종가·52주
code, dd = call('/api/ledger/stocks/watch/detail?symbol=NVDA', cookie=admin)
assert code == 200 and dd['name'] == '엔비디아' and dd['price'] == 138.25 and dd['prev'] == 139.70 and dd['currency'] == 'USD', dd
assert call('/api/ledger/stocks/watch/detail?symbol=ZZZZ', cookie=admin)[0] == 400
# 찾기 + 현재가 (관심 탭)
code, r = call('/api/ledger/stocks/search?price=1&q=' + urllib.request.quote('카카오'), cookie=admin)
assert code == 200 and r['items'][0]['symbol'] == '035720' and r['items'][0]['price'] == 38900, r
assert call('/api/ledger/stocks', {'action': 'watch-remove', 'symbol': 'NVDA'}, admin)[1]['symbols'] == ['035720']

# ---- 알림 설정: 처음 값, 바꾼 칸만 저장, 잘못된 값은 거절 (회원은 못 바꿈)
import stock_alerts, stock_market
code, s = call('/api/ledger/stocks/settings', cookie=admin)
assert code == 200 and s['alerts'] == stock_alerts.DEFAULTS and s['telegram'] is False, s
assert call('/api/ledger/stocks', {'action': 'settings', 'alerts': {'on': False}}, member)[0] == 403
code, r = call('/api/ledger/stocks', {'action': 'settings', 'alerts': {'move_levels': [10, 3], 'morning_hour': 7, 'quiet': True}}, admin)
assert code == 200 and r['alerts']['move_levels'] == [3, 10] and r['alerts']['morning_hour'] == 7 and r['alerts']['quiet'], r
assert stock_alerts.settings()['move_levels'] == [3, 10] and stock_alerts.settings()['watch_levels'] == [5, 10]
for change in ({'move_levels': []}, {'move_levels': [3, 5, 10]}, {'move_levels': [4]}, {'total_levels': [5]}, {'morning_hour': 6},
               {'on': 1}, {'nope': True}, {'quiet_from': 24}, {'quiet_from': 7}):
    assert call('/api/ledger/stocks', {'action': 'settings', 'alerts': change}, admin)[0] == 400, change
assert call('/api/ledger/stocks', {'action': 'settings', 'alerts': 'x'}, admin)[0] == 400
code, r = call('/api/ledger/stocks', {'action': 'test-alert'}, admin)
assert code == 400 and '텔레그램' in r['message'], r
stock_alerts.save_settings({'alerts': dict(stock_alerts.DEFAULTS)})

# ---- 시장 지표 (네이버 증권 시세, 가짜): 여섯 개, 내림은 −, 못 받은 것은 그 칸만 '못 받았어요', 지표 차트 (미국 지수는 1일 없음)
NAVER = {
    'm.stock.naver.com/api/index/KOSPI/basic': {'closePrice': '5,309.55', 'compareToPreviousClosePrice': '88.38', 'fluctuationsRatio': '1.69',
                                                'compareToPreviousPrice': {'name': 'RISING'}, 'marketStatus': 'OPEN', 'localTradedAt': '2026-12-01T13:22:39+09:00'},
    'm.stock.naver.com/api/index/KOSDAQ/basic': {'closePrice': '739.78', 'compareToPreviousClosePrice': '3.23', 'fluctuationsRatio': '0.44',
                                                 'compareToPreviousPrice': {'name': 'FALLING'}, 'marketStatus': 'OPEN'},
    'api.stock.naver.com/index/.IXIC/basic': {'closePrice': '24,479.21', 'compareToPreviousClosePrice': '349.71', 'fluctuationsRatio': '1.45',
                                              'compareToPreviousPrice': {'name': 'RISING'}, 'marketStatus': 'CLOSE'},
    'productDetail:FX_USDKRW': {'result': {'closePrice': '1,324.50', 'fluctuations': '-2.50', 'fluctuationsRatio': '-0.19',
                                           'fluctuationsType': {'name': 'FALLING'}, 'marketStatus': 'OPEN'}},
    'productDetail:FX_JPYKRW': {'result': {'closePrice': '829.45', 'fluctuations': '-1.90', 'fluctuationsRatio': '-0.23',
                                           'fluctuationsType': {'name': 'FALLING'}, 'marketStatus': 'OPEN'}},
}
naver_log = []


def naver_get(url, params=None):
    naver_log.append(url)
    params = params or {}
    if 'productDetail' in url:
        return NAVER['productDetail:' + params['reutersCode']]
    if 'pricesByPeriod' in url:
        return {'result': {'priceInfos': [{'localDate': f'202611{d:02d}', 'closePrice': 1300 + d} for d in range(1, 29)]}}
    if url.endswith('/day'):
        return [{'localDate': f'202611{d:02d}', 'closePrice': 5000 + d} for d in range(1, 29)]
    if url.endswith('/minute'):
        return [{'localDateTime': f'20261130{h:02d}0000', 'currentPrice': 5200 + h} for h in (9, 10)] \
            + [{'localDateTime': f'20261201{h:02d}{m:02d}00', 'currentPrice': 5300 + m} for h in (9, 10) for m in range(0, 60, 10)]
    key = url.split('://')[1]
    if key not in NAVER:
        raise stock_market.requests.HTTPError('404')   # S&P 500은 못 받음
    return NAVER[key]


stock_market._get = naver_get
stock_market.clear_cache()
code, m = call('/api/ledger/stocks/markets', cookie=admin)
assert code == 200 and [i['id'] for i in m['items']] == ['KOSPI', 'KOSDAQ', 'USDKRW', 'IXIC', 'INX', 'JPYKRW'], m
by = {i['id']: i for i in m['items']}
assert by['KOSPI']['price'] == 5309.55 and by['KOSPI']['change'] == 88.38 and abs(by['KOSPI']['rate'] - 0.0169) < 1e-9 and by['KOSPI']['open'], by['KOSPI']
assert by['KOSDAQ']['change'] == -3.23 and by['KOSDAQ']['rate'] < 0 and by['USDKRW']['change'] == -2.5 and by['USDKRW']['kind'] == 'fx'
assert not by['IXIC']['open'] and by['INX']['price'] is None and by['INX']['error'] and len(by['KOSPI']['spark']) == 28
n = len(naver_log)
call('/api/ledger/stocks/markets', cookie=admin)
assert len(naver_log) == n + 1          # 1분 안에는 다시 안 받음 (못 받은 S&P 500만 다시)
code, c = call('/api/ledger/stocks/market?id=KOSPI&range=1d', cookie=admin)
assert code == 200 and c['range'] == '1d' and len(c['points']) == 12 and c['points'][0][0].startswith('2026-12-01T09:00'), c   # 마지막 거래일만
code, c = call('/api/ledger/stocks/market?id=IXIC&range=1d', cookie=admin)
assert code == 200 and c['range'] == '3m' and '1d' not in c['ranges'] and c['points'], c
code, c = call('/api/ledger/stocks/market?id=USDKRW&range=1y', cookie=admin)
assert code == 200 and c['points'][0] == ['2026-11-01T00:00:00+09:00', 1301], c
assert call('/api/ledger/stocks/market?id=NOPE&range=1d', cookie=admin)[0] == 400
assert call('/api/ledger/stocks/markets', cookie=member)[0] == 403

# ---- 지우기
assert call('/api/ledger/stocks', {'action': 'delete', 'id': kakao}, admin)[0] == 200 and stocks.manual_rows() == []
assert call('/api/ledger/stocks', {'action': 'delete', 'id': kakao}, admin)[0] == 400
print('STOCKS OK')
