"""주식 (/stocks/, '주식' 기능을 받은 회원): 토스증권 보유 주식과 다른 증권사에 있는 주식(직접 넣은 것)을 한 화면에 모아 봄

- 회원마다 따로: 직접 넣은 종목(stock_manual.user_id)·관심 종목·자산 추이(stock_history)·어림·알림 설정(stock_alerts.py).
  user를 받는 함수는 user가 None이면 원래 관리자 것 (예전에 부르던 대로)
- 토스증권 보유 주식·예수금·거래 내역은 원래 관리자 본인의 계좌라 원래 관리자에게만 보임.
  다른 회원은 종목을 직접 넣고, 현재가·전날 종가·차트·종목 찾기만 같은 토스 API로 받음

- 토스증권 Open API (https://openapi.tossinvest.com, .env의 TOSS_CLIENT_ID·TOSS_CLIENT_SECRET)로 **조회만** 함.
  주문·정정·취소 API는 이 파일에서 부르지 않음 (토스증권에는 모의투자 환경이 없어 주문이 곧 실제 주문)
- 토큰은 클라이언트마다 하나만 유효하고(새로 받으면 예전 것은 바로 무효) 하루짜리라, 받아 둔 것을 만료 5분 전까지 씀.
  만료·무효(401)면 한 번만 새로 받아 다시 부름. 너무 자주 부르면(429) Retry-After만큼 쉬고 한 번 더
- 직접 넣은 종목(stock_manual): 증권사·종목·수량·평균 단가·메모만 저장하고, 현재가·전날 종가·차트는 토스 API에서 받음
- 돈은 거래 통화(KRW·USD) 그대로 두고, 합계·비교용으로 원화 환산(value_krw 등)을 같이 줌. 환율은 토스 매매기준율(midRate)
- 조회 결과는 잠깐씩 기억함 (잔고 30초, 현재가 30초, 환율 1분, 차트 10분, 전체 종목 목록 하루 — 파일에도 둠)
"""
import json
import os
import re
import threading
import time
from datetime import datetime, timedelta, timezone

import requests
from config import log_msg, short_err, OUTPUT_DIR, TOSS_CLIENT_ID, TOSS_CLIENT_SECRET
from storage import _db, _now, _get_meta, _set_meta

API = 'https://openapi.tossinvest.com'
TIMEOUT = 15
TOKEN_MARGIN = 300               # 토큰 만료 이만큼(초) 전에 새로 받음
HOLDINGS_TTL = 20               # 화면이 장 중에 30초마다 새로 고침 → 그때마다 새 값이 되게 그보다 짧게
PRICES_TTL = 20
CALENDAR_TTL = 600              # 장 운영 시간 (휴장일 포함)
RATE_TTL = 60
PREV_TTL = 600                   # 직접 넣은 종목의 전날 종가
CANDLES_TTL = 600
TX_TTL = 300                     # 거래 내역
NAMES_TTL = 86400                # 종목 이름(한글)
UNIVERSE_TTL = 86400             # 전체 종목 목록 (종목 찾기)
UNIVERSE_FILE = os.path.join(OUTPUT_DIR, 'stocks_universe.json')
MARKETS = ('KOSPI', 'KOSDAQ', 'KR_ETC', 'NASDAQ', 'NYSE', 'AMEX', 'US_ETC')
KR_MARKETS = ('KOSPI', 'KOSDAQ', 'KR_ETC')
MARKET_LABEL = {'KOSPI': '코스피', 'KOSDAQ': '코스닥', 'KR_ETC': '국내', 'NASDAQ': '나스닥', 'NYSE': '뉴욕', 'AMEX': '아멕스', 'US_ETC': '미국'}
SYMBOL_RE = re.compile(r'^[A-Za-z0-9.\-]{1,20}$')
BROKER_MAX = 20
MEMO_MAX = 30
QTY_MAX = 10 ** 9
PRICE_MAX = 10 ** 10
SEARCH_LIMIT = 20
TX_PAGES = 5                     # 거래 내역은 최근 것부터 100건씩 이만큼까지
# 차트 기간: (봉 단위, 봉 수). 1일은 분봉을 이어 받아 마지막 거래 시간대만
RANGES = {'1d': ('1m', 600), '1w': ('1d', 6), '1m': ('1d', 23), '3m': ('1d', 66), '1y': ('1d', 250), 'all': ('1d', 2000)}
CHART_POINTS = 300               # 화면에 보낼 점 수 (넘으면 고르게 솎음)
EST_DAYS = 365                   # 자산 추이: 첫 기록 전 이만큼을 어림
EST_META = 'stock_history_est_until'
EST_RETRY = 600                  # 어림을 못 만들었으면 이만큼(초) 뒤 다시
MOVERS = 3                       # 자산 추이 하루의 오른·내린 종목 수
KST = timezone(timedelta(hours=9))


class StockError(ValueError):
    """사용자에게 그대로 보여 줄 수 있는 거절 이유"""


class TossError(Exception):
    def __init__(self, status, code, message):
        super().__init__(f'{status} {code} {message}')
        self.status, self.code, self.message = status, code, message


def configured():
    return bool(TOSS_CLIENT_ID and TOSS_CLIENT_SECRET)


# ==========================================
# 토스증권 API 부르기
# ==========================================
_token = {'value': None, 'until': 0.0}
_token_lock = threading.Lock()
_cache = {}
_cache_lock = threading.Lock()
_session = requests.Session()


def _get_token(force=False):
    with _token_lock:
        if not force and _token['value'] and time.time() < _token['until']:
            return _token['value']
        r = _session.post(API + '/oauth2/token', timeout=TIMEOUT, data={
            'grant_type': 'client_credentials', 'client_id': TOSS_CLIENT_ID, 'client_secret': TOSS_CLIENT_SECRET})
        if r.status_code != 200:
            raise _error_of(r)
        data = r.json()
        _token['value'] = data['access_token']
        _token['until'] = time.time() + max(60, int(data.get('expires_in') or 3600) - TOKEN_MARGIN)
        return _token['value']


def _error_of(r):
    try:
        err = r.json().get('error') or {}
    except ValueError:
        err = {}
    return TossError(r.status_code, err.get('code') or '', err.get('message') or '')


def _call(path, params=None, account=False):
    """GET 한 번. result를 돌려줌. 계좌·자산 API는 account=True (계좌 번호 헤더)"""
    if not configured():
        raise StockError('토스증권 API 키가 아직 없어요.')
    headers = {'Accept': 'application/json'}
    if account:
        headers['X-Tossinvest-Account'] = str(_account_seq())
    renew = False
    for attempt in range(3):
        headers['Authorization'] = 'Bearer ' + _get_token(force=renew)
        r = _session.get(API + path, params=params, headers=headers, timeout=TIMEOUT)
        if r.status_code == 200:
            return r.json().get('result')
        if r.status_code == 429 and attempt < 2:
            try:
                wait = float(r.headers.get('Retry-After') or 1)
            except ValueError:
                wait = 1.0
            time.sleep(min(3.0, max(0.2, wait)))
            continue
        if r.status_code == 401 and not renew:
            # 만료·무효(다른 곳에서 새 토큰을 받음): 한 번만 새로 받아 다시
            renew = True
            continue
        break
    raise _error_of(r)


_account = {'seq': None}


def _account_seq():
    if _account['seq'] is None:
        accounts = _call('/api/v1/accounts') or []
        brokerage = [a for a in accounts if a.get('accountType') == 'BROKERAGE'] or accounts
        if not brokerage:
            raise StockError('토스증권 계좌를 찾지 못했어요.')
        _account['seq'] = brokerage[0]['accountSeq']
    return _account['seq']


def _cached(key, ttl, fn):
    now = time.time()
    with _cache_lock:
        hit = _cache.get(key)
        if hit and now - hit[0] < ttl:
            return hit[1]
    value = fn()
    with _cache_lock:
        _cache[key] = (now, value)
    return value


def clear_cache():
    with _cache_lock:
        _cache.clear()


def explain(err):
    """토스 오류를 화면에 보일 말로"""
    if isinstance(err, StockError):
        return str(err)
    if isinstance(err, TossError):
        if err.status == 403:
            return '토스증권이 이 서버의 요청을 막았어요. 허용 IP에 NAS 공인 IP가 있는지 확인해 주세요.'
        if err.status == 401:
            return '토스증권 API 키가 맞지 않아요. 설정의 키를 확인해 주세요.'
        if err.status == 429:
            return '토스증권에 요청이 너무 많아요. 잠시 뒤 다시 해 주세요.'
        return f'토스증권 응답 오류 ({err.status}{" " + err.code if err.code else ""})'
    return '토스증권에 연결하지 못했어요.'


def _num(v, default=0.0):
    try:
        return float(v) if v is not None and v != '' else default
    except (TypeError, ValueError):
        return default


# ==========================================
# 시세
# ==========================================
def usd_krw():
    def fetch():
        r = _call('/api/v1/exchange-rate', {'baseCurrency': 'USD', 'quoteCurrency': 'KRW'})
        return _num(r.get('midRate')) or _num(r.get('rate'))
    return _cached('rate', RATE_TTL, fetch)


def prices(symbols):
    """{심볼: 현재가} (거래 통화)"""
    symbols = sorted(set(symbols))
    if not symbols:
        return {}
    def fetch():
        out = {}
        for i in range(0, len(symbols), 200):
            for p in _call('/api/v1/prices', {'symbols': ','.join(symbols[i:i + 200])}) or []:
                out[p['symbol']] = _num(p.get('lastPrice'), None)
        return out
    return _cached(('prices', tuple(symbols)), PRICES_TTL, fetch)


def prev_close(symbol):
    """전 거래일 종가 (오늘 봉이 있으면 그 앞 봉, 장이 쉬는 날이면 마지막 봉의 앞 봉 → 마지막 거래일의 등락)"""
    def fetch():
        res = _call('/api/v1/candles', {'symbol': symbol, 'interval': '1d', 'count': 2}) or {}
        candles = res.get('candles') or []
        return _num(candles[1].get('closePrice'), None) if len(candles) > 1 else None
    return _cached(('prev', symbol), PREV_TTL, fetch)


def market_open(now=None):
    """지금 정규장이 열려 있는지 {'KR': bool, 'US': bool}. 토스 장 운영 정보(휴장일 반영)로, 못 받으면 평일 고정 시간으로 어림
    (국내 9:00~15:30, 미국 23:30~6:00 KST — 서머타임이면 실제는 한 시간 이르지만 어림일 뿐)"""
    now = now or datetime.now().astimezone()
    out = {}
    for country in ('KR', 'US'):
        try:
            out[country] = any(start <= now < end for start, end in sessions(country, now))
        except Exception as e:
            log_msg(f"[주식] 장 운영 정보 조회 실패 ({country}): {short_err(e)}", "DEBUG")
            out[country] = _rough_open(now, country)
    return out


def sessions(country, now=None):
    """토스 장 운영 정보의 정규장 [(시작, 끝)] — 전 영업일·오늘 (미국은 자정을 넘으므로 전날 것도 봐야 함). 휴장일은 빠짐"""
    now = now or datetime.now().astimezone()
    cal = _cached(('calendar', country, now.strftime('%Y-%m-%d %H')), CALENDAR_TTL,
                  lambda: _call(f'/api/v1/market-calendar/{country}') or {})
    out = []
    for day in (cal.get('previousBusinessDay'), cal.get('today')):
        session = _regular(day, country)
        if session:
            out.append(session)
    return out


def _regular(day, country):
    """그날의 정규장 (시작, 끝). 국내는 통합 모드의 regularMarket, 미국은 regularMarket. 없으면 None"""
    if not day:
        return None
    session = ((day.get('integrated') or {}).get('regularMarket') if country == 'KR' else day.get('regularMarket')) or None
    try:
        return datetime.fromisoformat(session['startTime']), datetime.fromisoformat(session['endTime'])
    except (KeyError, TypeError, ValueError):
        return None


def _in_session(now, day, country):
    session = _regular(day, country)
    return bool(session) and session[0] <= now < session[1]


def _rough_open(now, country):
    kst = now.astimezone(KST)
    minutes = kst.hour * 60 + kst.minute
    if country == 'KR':
        return kst.weekday() < 5 and 9 * 60 <= minutes < 15 * 60 + 30
    # 미국: 한국 시각 월~금 23:30부터 다음 날 6:00까지 (화~토 새벽)
    return (kst.weekday() < 5 and minutes >= 23 * 60 + 30) or (1 <= kst.weekday() <= 5 and minutes < 6 * 60)


def quote(symbol):
    """추가 창에서 고른 종목의 현재가 (평가금액 미리 보기)"""
    symbol = str(symbol or '').strip().upper()
    if not SYMBOL_RE.fullmatch(symbol):
        raise StockError('잘못된 종목이에요.')
    return {'symbol': symbol, 'price': prices([symbol]).get(symbol)}


def stock_info(symbols):
    """{심볼: 종목 기본 정보} (한글 이름·시장·통화)"""
    symbols = sorted(set(symbols))
    if not symbols:
        return {}
    def fetch():
        out = {}
        for i in range(0, len(symbols), 200):
            for s in _call('/api/v1/stocks', {'symbols': ','.join(symbols[i:i + 200])}) or []:
                out[s['symbol']] = s
        return out
    return _cached(('info', tuple(symbols)), NAMES_TTL, fetch)


# ==========================================
# 종목 찾기 (전체 종목 목록, 하루 한 번)
# ==========================================
_universe = {'at': 0.0, 'items': None}
_universe_lock = threading.Lock()


def _load_universe():
    with _universe_lock:
        if _universe['items'] is not None and time.time() - _universe['at'] < UNIVERSE_TTL:
            return _universe['items']
        try:
            with open(UNIVERSE_FILE, encoding='utf-8') as f:
                saved = json.load(f)
            if time.time() - saved['at'] < UNIVERSE_TTL and saved.get('items'):
                _universe.update(saved)
                return _universe['items']
        except (OSError, ValueError, KeyError):
            pass
        items = []
        for i, market in enumerate(MARKETS):
            if i:
                time.sleep(1.05)   # 이 API는 초당 1회까지
            try:
                rows = _call('/api/v1/stocks/all', {'market': market}) or []
            except TossError as e:
                log_msg(f"[주식] 종목 목록 받기 실패 ({market}): {short_err(e)}", "WARN")
                continue
            cur = 'KRW' if market in KR_MARKETS else 'USD'
            items += [{'symbol': r['symbol'], 'name': r.get('name') or r['symbol'], 'market': market, 'currency': cur,
                       'type': r.get('securityType') or ''} for r in rows if r.get('symbol')]
        if not items:
            raise StockError('종목 목록을 받지 못했어요. 잠시 뒤 다시 해 주세요.')
        _universe.update(at=time.time(), items=items)
        try:
            tmp = UNIVERSE_FILE + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(_universe, f, ensure_ascii=False)
            os.replace(tmp, UNIVERSE_FILE)
        except OSError as e:
            log_msg(f"[주식] 종목 목록 저장 실패: {short_err(e)}", "WARN")
        return items


def _norm(text):
    return re.sub(r'\s+', '', str(text or '')).casefold()


def search(q):
    q = _norm(q)[:30]
    if not q:
        _load_universe()
        return []
    scored = []
    for it in _load_universe():
        name, sym = _norm(it['name']), it['symbol'].casefold()
        if sym == q:
            rank = 0
        elif name == q:
            rank = 1
        elif name.startswith(q) or sym.startswith(q):
            rank = 2
        elif q in name:
            rank = 3
        else:
            continue
        # 같은 순위면 보통 주식·ETF 먼저, 이름이 짧은 것 먼저 (우선주·파생 상품이 뒤로)
        scored.append((rank, it['type'] not in ('STOCK', 'ETF', 'FOREIGN_STOCK', 'FOREIGN_ETF'), len(it['name']), it['name'], it))
    scored.sort(key=lambda x: x[:4])
    return [{**s[4], 'market_label': MARKET_LABEL.get(s[4]['market'], s[4]['market'])} for s in scored[:SEARCH_LIMIT]]


# ==========================================
# 주인 (회원마다)
# ==========================================
def is_owner(user):
    """원래 관리자(토스 계좌 주인)인지. None은 원래 관리자"""
    return user is None or bool(user.get('owner'))


def user_id(user):
    """주식 주인 id (None이면 원래 관리자)"""
    if user is not None:
        return user['id']
    from ledger import _ensure_admin
    with _db() as conn, conn:
        return _ensure_admin(conn)


def meta_key(base, user):
    """회원마다 따로 두는 meta 키. 원래 관리자는 예전 키 그대로 (옮기지 않아도 되게)"""
    return base if is_owner(user) else f"{base}:{user['id']}"


# ==========================================
# 직접 넣은 종목
# ==========================================
def manual_rows(user=None):
    uid = user_id(user)
    with _db() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM stock_manual WHERE user_id = ? ORDER BY id", (uid,))]


def _clean_manual(params):
    broker = ' '.join(str(params.get('broker') or '').split())
    if not broker or len(broker) > BROKER_MAX:
        raise StockError(f'증권사 이름을 1~{BROKER_MAX}자로 넣어 주세요.')
    qty, avg = params.get('quantity'), params.get('avg_price')
    if isinstance(qty, bool) or not isinstance(qty, (int, float)) or not 0 < qty <= QTY_MAX:
        raise StockError('수량을 넣어 주세요.')
    if isinstance(avg, bool) or not isinstance(avg, (int, float)) or not 0 < avg <= PRICE_MAX:
        raise StockError('평균 단가를 넣어 주세요.')
    memo = ' '.join(str(params.get('memo') or '').split())
    if len(memo) > MEMO_MAX:
        raise StockError(f'메모는 {MEMO_MAX}자까지 넣을 수 있어요.')
    return broker, float(qty), float(avg), memo


def manual_add(params, user=None):
    broker, qty, avg, memo = _clean_manual(params)
    symbol = str(params.get('symbol') or '').strip().upper()
    if not SYMBOL_RE.fullmatch(symbol):
        raise StockError('종목을 골라 주세요.')
    info = stock_info([symbol]).get(symbol)
    if not info:
        raise StockError('토스증권에서 찾을 수 없는 종목이에요.')
    with _db() as conn, conn:
        new_id = conn.execute(
            "INSERT INTO stock_manual(user_id, broker, symbol, name, market, currency, quantity, avg_price, memo, created_at, updated_at) "
            "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (user_id(user), broker, symbol, info.get('name') or symbol, info.get('market') or '', info.get('currency') or 'KRW', qty, avg, memo,
             _now(), _now())).lastrowid
    return {'id': new_id}


def manual_update(params, user=None):
    item = params.get('id')
    broker, qty, avg, memo = _clean_manual(params)
    uid = user_id(user)
    with _db() as conn, conn:
        changed = conn.execute("UPDATE stock_manual SET broker = ?, quantity = ?, avg_price = ?, memo = ?, updated_at = ? WHERE id = ? AND user_id = ?",
                               (broker, qty, avg, memo, _now(), item if type(item) is int else -1, uid)).rowcount
    if not changed:
        raise StockError('없는 종목이에요. 새로 고친 뒤 다시 해 주세요.')
    return {}


def manual_delete(params, user=None):
    item = params.get('id')
    uid = user_id(user)
    with _db() as conn, conn:
        changed = conn.execute("DELETE FROM stock_manual WHERE id = ? AND user_id = ?", (item if type(item) is int else -1, uid)).rowcount
    if not changed:
        raise StockError('없는 종목이에요.')
    return {}


# ==========================================
# 관심 종목 (회원마다)
# ==========================================
WATCH_MAX = 50
SPARK_POINTS = 24


def _watch_rows(user_id):
    with _db() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM stock_watch WHERE user_id = ? ORDER BY pos, id", (user_id,))]


def watch_all():
    """모든 관리자의 관심 종목 (같은 종목은 하나) — 급등락 알림용 [{symbol, name, currency, market}]"""
    with _db() as conn:
        rows = conn.execute("SELECT symbol, MIN(name) AS name, MIN(currency) AS currency, MIN(market) AS market FROM stock_watch GROUP BY symbol").fetchall()
    return [dict(r) for r in rows]


def _symbol(params):
    symbol = str(params.get('symbol') or '').strip().upper()
    if not SYMBOL_RE.fullmatch(symbol):
        raise StockError('종목을 골라 주세요.')
    return symbol


def watch_add(user, params):
    symbol = _symbol(params)
    rows = _watch_rows(user['id'])
    if any(r['symbol'] == symbol for r in rows):
        return {'symbols': [r['symbol'] for r in rows]}
    if len(rows) >= WATCH_MAX:
        raise StockError(f'관심 종목은 {WATCH_MAX}개까지 넣을 수 있어요.')
    info = stock_info([symbol]).get(symbol)
    if not info:
        raise StockError('토스증권에서 찾을 수 없는 종목이에요.')
    with _db() as conn, conn:
        conn.execute("INSERT OR IGNORE INTO stock_watch(user_id, symbol, name, market, currency, pos, created_at) VALUES(?, ?, ?, ?, ?, ?, ?)",
                     (user['id'], symbol, info.get('name') or symbol, info.get('market') or '', info.get('currency') or 'KRW',
                      max([r['pos'] for r in rows], default=-1) + 1, _now()))
    return {'symbols': [r['symbol'] for r in _watch_rows(user['id'])]}


def watch_remove(user, params):
    symbol = _symbol(params)
    with _db() as conn, conn:
        conn.execute("DELETE FROM stock_watch WHERE user_id = ? AND symbol = ?", (user['id'], symbol))
    return {'symbols': [r['symbol'] for r in _watch_rows(user['id'])]}


def watch_order(user, params):
    """symbols 순서대로 (목록에 없는 것은 뒤에 그대로)"""
    order = params.get('symbols')
    if not isinstance(order, list):
        raise StockError('잘못된 요청입니다.')
    order = [str(s).strip().upper() for s in order][:WATCH_MAX * 2]
    rows = _watch_rows(user['id'])
    rank = {s: n for n, s in enumerate(order)}
    rows.sort(key=lambda r: (rank.get(r['symbol'], len(order)), r['pos']))
    with _db() as conn, conn:
        conn.executemany("UPDATE stock_watch SET pos = ? WHERE id = ?", [(n, r['id']) for n, r in enumerate(rows)])
    return {'symbols': [r['symbol'] for r in rows]}


def _spark(symbol):
    """최근 한 달 종가 (작은 그래프)"""
    pts = [p[1] for p in candles(symbol, '1m')['points']]
    if len(pts) > SPARK_POINTS:
        step = len(pts) / SPARK_POINTS
        pts = [pts[int(i * step)] for i in range(SPARK_POINTS - 1)] + [pts[-1]]
    return pts


def watch_list(user):
    """관심 탭: [{symbol, name, market, market_label, currency, country, price, prev, change, day_rate, spark}] (정한 순서)"""
    rows = _watch_rows(user['id'])
    out = {'items': [], 'errors': [], 'market_open': {'KR': False, 'US': False}}
    if not rows:
        return out
    now_prices = {}
    if configured():
        try:
            now_prices = prices([r['symbol'] for r in rows])
        except Exception as e:
            out['errors'].append(explain(e))
        try:
            out['market_open'] = market_open()
        except Exception as e:
            log_msg(f"[주식] 장 운영 정보 조회 실패: {short_err(e)}", "DEBUG")
    for r in rows:
        price, prev, spark = now_prices.get(r['symbol']), None, []
        if configured():
            try:
                prev = prev_close(r['symbol'])
            except Exception as e:
                log_msg(f"[주식] 전날 종가 조회 실패 ({r['symbol']}): {short_err(e)}", "DEBUG")
            try:
                spark = _spark(r['symbol'])
            except Exception as e:
                log_msg(f"[주식] 관심 종목 그래프 조회 실패 ({r['symbol']}): {short_err(e)}", "DEBUG")
        out['items'].append({
            'symbol': r['symbol'], 'name': r['name'], 'market': r['market'], 'market_label': MARKET_LABEL.get(r['market'], r['market']),
            'currency': r['currency'], 'country': 'US' if r['currency'] == 'USD' else 'KR',
            'price': price, 'prev': prev, 'change': price - prev if price and prev else None,
            'day_rate': (price - prev) / prev if price and prev else None, 'spark': spark})
    return out


def watch_detail(symbol):
    """갖고 있지 않은 종목의 상세: 현재가·전날 종가·오늘 시가·고가·저가·52주 최고/최저"""
    symbol = _symbol({'symbol': symbol})
    info = stock_info([symbol]).get(symbol)
    if not info:
        raise StockError('토스증권에서 찾을 수 없는 종목이에요.')
    price = prices([symbol]).get(symbol)
    prev = None
    try:
        prev = prev_close(symbol)
    except Exception as e:
        log_msg(f"[주식] 전날 종가 조회 실패 ({symbol}): {short_err(e)}", "DEBUG")

    def fetch():
        res = _call('/api/v1/candles', {'symbol': symbol, 'interval': '1d', 'count': 200}) or {}
        return res.get('candles') or []
    days = _cached(('year', symbol), CANDLES_TTL, fetch)
    today = days[0] if days else {}
    highs = [v for v in (_num(c.get('highPrice'), None) for c in days) if v]
    lows = [v for v in (_num(c.get('lowPrice'), None) for c in days) if v]
    market = info.get('market') or ''
    return {'symbol': symbol, 'name': info.get('name') or symbol, 'market': market, 'market_label': MARKET_LABEL.get(market, market),
            'currency': info.get('currency') or 'KRW', 'country': 'US' if info.get('currency') == 'USD' else 'KR',
            'price': price, 'prev': prev, 'change': price - prev if price and prev else None,
            'day_rate': (price - prev) / prev if price and prev else None,
            'open': _num(today.get('openPrice'), None), 'high': _num(today.get('highPrice'), None), 'low': _num(today.get('lowPrice'), None),
            'high52': max(highs) if highs else None, 'low52': min(lows) if lows else None}


def search_with_prices(q):
    """종목 찾기 + 현재가 (관심 탭 찾기 칸)"""
    items = search(q)
    if items and configured():
        try:
            now = prices([i['symbol'] for i in items])
            items = [{**i, 'price': now.get(i['symbol'])} for i in items]
        except Exception as e:
            log_msg(f"[주식] 찾기 현재가 조회 실패: {short_err(e)}", "DEBUG")
    return items


# ==========================================
# 모아 보기
# ==========================================
def _toss_holdings():
    return _cached('holdings', HOLDINGS_TTL, lambda: _call('/api/v1/holdings', account=True) or {})


def _toss_cash():
    def fetch():
        out = {}
        for cur in ('KRW', 'USD'):
            try:
                out[cur] = _num((_call('/api/v1/buying-power', {'currency': cur}, account=True) or {}).get('cashBuyingPower'))
            except TossError as e:
                log_msg(f"[주식] 예수금 조회 실패 ({cur}): {short_err(e)}", "DEBUG")
        return out
    return _cached('cash', HOLDINGS_TTL, fetch)


def _finish(item, rate):
    """한 종목의 원화 환산·비율 채우기 (value·purchase·pl·day는 거래 통화)"""
    fx = rate if item['currency'] == 'USD' else 1.0
    item['value_krw'] = item['value'] * fx
    item['purchase_krw'] = item['purchase'] * fx
    item['pl_krw'] = item['value_krw'] - item['purchase_krw']
    item['pl_rate'] = item['pl_krw'] / item['purchase_krw'] if item['purchase_krw'] else 0.0
    item['day_krw'] = item['day'] * fx if item['day'] is not None else None
    return item


def state(user=None):
    """주식 화면 전체: 종목(토스·직접 입력), 합계, 예수금(토스), 환율, 오류. 토스 계좌는 원래 관리자만 (toss: 토스 계좌를 보는지)"""
    toss = is_owner(user)
    out = {'configured': configured(), 'items': [], 'errors': [], 'cash': None, 'rate': None, 'market_open': {'KR': False, 'US': False},
           'toss': toss, 'updated_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
    rows = manual_rows(user)
    if not configured():
        # 키가 없으면 직접 넣은 것만 평균 단가로 (현재가 없음)
        out['items'] = [_finish(_manual_item(r, None, None), 1.0) for r in rows]
        out['totals'] = _totals(out['items'])
        return out
    rate = None
    try:
        rate = usd_krw()
    except Exception as e:
        out['errors'].append(explain(e))
    out['rate'] = rate
    # 화면이 정규장이 열린 동안만 30초마다 새로 고침
    out['market_open'] = market_open()
    fx = rate or 0.0
    # 토스증권 (원래 관리자 본인 계좌)
    try:
        h = _toss_holdings() if toss else {}
        names = {}
        try:
            names = {k: v.get('name') for k, v in stock_info([i['symbol'] for i in h.get('items') or []]).items()}
        except Exception as e:
            log_msg(f"[주식] 종목 이름 조회 실패: {short_err(e)}", "DEBUG")
        for it in h.get('items') or []:
            last = _num(it.get('lastPrice'), None)
            mv, pl, day = it.get('marketValue') or {}, it.get('profitLoss') or {}, it.get('dailyProfitLoss') or {}
            # 오늘 등락률(= 주가 등락률)은 전날 종가로 — 직접 넣은 종목·상세 화면과 같은 기준이고, 오늘 사고판 수량에 흔들리지 않음.
            # 토스 일간 손익(dailyProfitLoss)은 기준가가 정규장 종가와 조금 다를 수 있음 (삼성전자 179,100 vs 종가 179,400 — 장 마감 뒤 거래 종가로 보임)
            # 손익률(dailyProfitLoss.rate)은 '오늘 손익 ÷ 투자 원금'이라 등락률이 아님. 전날 종가를 못 받으면 어제 평가금액 대비로 어림
            # 오늘 손익 금액은 토스 값 그대로 (오늘 산 주식까지 반영된 실제 손익)
            value, day_amount = _num(mv.get('amount')), _num(day.get('amount'))
            prev = None
            try:
                prev = prev_close(it['symbol']) if last else None
            except Exception as e:
                log_msg(f"[주식] 전날 종가 조회 실패 ({it['symbol']}): {short_err(e)}", "DEBUG")
            day_rate = (last - prev) / prev if prev else day_amount / (value - day_amount) if value - day_amount else 0.0
            out['items'].append(_finish({
                'key': 'toss-' + it['symbol'], 'source': 'toss', 'broker': '토스증권', 'id': None,
                'symbol': it['symbol'], 'name': names.get(it['symbol']) or it.get('name') or it['symbol'],
                'country': it.get('marketCountry') or ('US' if it.get('currency') == 'USD' else 'KR'),
                'currency': it.get('currency') or 'KRW', 'quantity': _num(it.get('quantity')),
                'price': last, 'avg_price': _num(it.get('averagePurchasePrice')),
                'value': value, 'purchase': _num(mv.get('purchaseAmount')),
                'day': day_amount, 'day_rate': day_rate, 'memo': '',
            }, fx))
        out['cash'] = _toss_cash() if toss else None
    except Exception as e:
        log_msg(f"[주식] 토스증권 잔고 조회 실패: {short_err(e)}", "WARN")
        out['errors'].append(explain(e))
    # 직접 넣은 것: 현재가·전날 종가를 토스에서
    if rows:
        try:
            now_prices = prices([r['symbol'] for r in rows])
        except Exception as e:
            out['errors'].append(explain(e))
            now_prices = {}
        for r in rows:
            prev = None
            try:
                prev = prev_close(r['symbol'])
            except Exception as e:
                log_msg(f"[주식] 전날 종가 조회 실패 ({r['symbol']}): {short_err(e)}", "DEBUG")
            out['items'].append(_finish(_manual_item(r, now_prices.get(r['symbol']), prev), fx if r['currency'] == 'USD' else 1.0))
    out['totals'] = _totals(out['items'])
    return out


def _manual_item(r, last, prev):
    price = last if last else None
    value = r['quantity'] * (price if price else r['avg_price'])
    day = r['quantity'] * (price - prev) if price and prev else None
    return {'key': f"m-{r['id']}", 'source': 'manual', 'broker': r['broker'], 'id': r['id'], 'symbol': r['symbol'], 'name': r['name'],
            'country': 'US' if r['currency'] == 'USD' else 'KR', 'market': r['market'], 'currency': r['currency'],
            'quantity': r['quantity'], 'price': price, 'avg_price': r['avg_price'],
            'value': value, 'purchase': r['quantity'] * r['avg_price'],
            'day': day, 'day_rate': (price - prev) / prev if price and prev else None, 'memo': r['memo']}


def _totals(items):
    value = sum(i['value_krw'] for i in items)
    purchase = sum(i['purchase_krw'] for i in items)
    day = sum(i['day_krw'] for i in items if i['day_krw'] is not None)
    before = value - day
    return {'value': value, 'purchase': purchase, 'pl': value - purchase, 'pl_rate': (value - purchase) / purchase if purchase else 0.0,
            'day': day, 'day_rate': day / before if before else 0.0, 'count': len(items)}


def record_history(s, now=None, user=None):
    """자산 추이: 오늘(한국 날짜) 줄을 지금 값으로 저장 (그날 마지막 값이 남음). 종목이 없거나 오류가 있으면 남기지 않음
    (잔고를 못 받은 날 0원으로 남지 않게). 주식 알림 작업이 토스를 확인할 때마다(장 중 1분마다·아침 8시·장 마감) 부름"""
    if not s.get('configured') or s.get('errors') or not s.get('items'):
        return False
    uid = user_id(user)
    now = (now or datetime.now().astimezone()).astimezone(KST)
    t = s['totals']
    items = [{'key': i['key'], 'name': i['name'], 'value': round(i['value_krw']), 'pl': round(i['pl_krw'])} for i in s['items']]
    cash = (s.get('cash') or {}).get('KRW')
    with _db() as conn, conn:
        conn.execute("INSERT INTO stock_history(user_id, day, value, purchase, pl, day_pl, cash, rate, items_json, updated_at) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                     "ON CONFLICT(user_id, day) DO UPDATE SET value = excluded.value, purchase = excluded.purchase, pl = excluded.pl, "
                     "day_pl = excluded.day_pl, cash = excluded.cash, rate = excluded.rate, items_json = excluded.items_json, updated_at = excluded.updated_at",
                     (uid, now.strftime('%Y-%m-%d'), round(t['value']), round(t['purchase']), round(t['pl']), round(t['day']), cash, s.get('rate'),
                      json.dumps(items, ensure_ascii=False), _now()))
    return True


def history(days=3660, user=None):
    """자산 추이 [{day, value, purchase, pl, day_pl, cash}] (오래된 것부터)"""
    since = (datetime.now(KST) - timedelta(days=days)).strftime('%Y-%m-%d')
    uid = user_id(user)
    with _db() as conn:
        return [dict(r) for r in conn.execute("SELECT day, value, purchase, pl, day_pl, cash FROM stock_history WHERE user_id = ? AND day >= ? ORDER BY day",
                                              (uid, since))]


def _daily_closes(symbol, since):
    """일봉 종가 {시장 날짜 'YYYY-MM-DD': 종가} (since 날부터)"""
    got, before = [], None
    while True:
        params = {'symbol': symbol, 'interval': '1d', 'count': 200}
        if before:
            params['before'] = before
        res = _call('/api/v1/candles', params) or {}
        page = res.get('candles') or []
        got += page
        before = res.get('nextBefore')
        if not page or not before or str(page[-1].get('timestamp') or '')[:10] < since:
            break
    out = {}
    for c in got:
        day, close = str(c.get('timestamp') or '')[:10], _num(c.get('closePrice'), None)
        if day >= since and close:
            out[day] = close
    return out


def estimate_history(s, until, user=None):
    """기록 전 어림: until(첫 기록 날, 한국 날짜) 전 EST_DAYS일을 지금 보유 수량 × 그날 종가로. 원금은 지금 그대로(그동안 사고판 적 없다고 봄),
    원화 환산은 지금 환율. 한국 날짜 D의 값 = 국내 D 종가 + 미국 D-1(미국 날짜) 종가 — 자산 추이 기록처럼 그날 끝(미국장은 새벽에 끝남) 기준.
    종가가 있는 날만 한 줄 (주말·휴장일은 없음). 현재가가 없는 종목은 평균 단가 그대로"""
    end = datetime.strptime(until, '%Y-%m-%d')
    start = (end - timedelta(days=EST_DAYS)).strftime('%Y-%m-%d')
    since = (end - timedelta(days=EST_DAYS + 10)).strftime('%Y-%m-%d')   # 첫날 앞 종가도 (그 전날과 비교하게)
    series = []
    for i in s['items']:
        if i['price'] is None or not i['quantity']:
            series.append((i, {}))
            continue
        closes = _daily_closes(i['symbol'], since)
        if i['country'] == 'US':
            closes = {(datetime.strptime(d, '%Y-%m-%d') + timedelta(days=1)).strftime('%Y-%m-%d'): v for d, v in closes.items()}
        series.append((i, closes))
    days = sorted({d for _, c in series for d in c if d < until})
    last = {}
    rows = []
    for d in days:
        for n, (_, c) in enumerate(series):
            if d in c:
                last[n] = c[d]
        if d < start:
            continue
        items, value = [], 0.0
        for n, (i, c) in enumerate(series):
            fx = i['value_krw'] / i['value'] if i['value'] else 1.0
            # 종가가 아직 없는 날(상장 전 등)은 지금 값 그대로
            v = i['quantity'] * last[n] * fx if n in last else i['value_krw']
            value += v
            items.append({'key': i['key'], 'name': i['name'], 'value': round(v), 'pl': round(v - i['purchase_krw'])})
        purchase = sum(i['purchase_krw'] for i in s['items'])
        rows.append((d, round(value), round(purchase), round(value - purchase), json.dumps(items, ensure_ascii=False)))
    uid = user_id(user)
    with _db() as conn, conn:
        conn.execute("DELETE FROM stock_history_est WHERE user_id = ?", (uid,))
        conn.executemany("INSERT INTO stock_history_est(user_id, day, value, purchase, pl, items_json) VALUES(?, ?, ?, ?, ?, ?)",
                         [(uid, *r) for r in rows])
        _set_meta(conn, meta_key(EST_META, user), until)
    return len(rows)


_est_failed = {}   # 주인 id → 마지막으로 어림에 실패한 때


def _ensure_estimate(until, user=None):
    """어림이 아직 없으면 (첫 기록 날이 바뀌었으면) 만듦. 토스를 못 받으면 잠시 뒤 다시"""
    uid = user_id(user)
    with _db() as conn:
        done = _get_meta(conn, meta_key(EST_META, user))
    if done == until or time.time() - _est_failed.get(uid, 0.0) < EST_RETRY:
        return
    try:
        s = state(user)
        if s['errors'] or not s['items']:
            raise TossError(0, 'state', '; '.join(s['errors']) or '종목 없음')
        n = estimate_history(s, until, user)
        log_msg(f"[주식] 자산 추이 어림 {n}일 ({until} 전)", "INFO")
    except Exception as e:
        _est_failed[uid] = time.time()
        log_msg(f"[주식] 자산 추이 어림 실패: {short_err(e)}", "WARN")


def _movers(items, prev):
    """그날 종목별 등락 (전날과의 수익 차이 ÷ 전날 평가). 같은 이름은 합침. ([[이름, 등락]] 오른 것, 내린 것)"""
    before = {}
    for p in prev:
        before[p['key']] = p
    by_name = {}
    for i in items:
        p = before.get(i['key'])
        if not p or not p['value']:
            continue
        g = by_name.setdefault(i['name'], [0.0, 0.0])
        g[0] += i['pl'] - p['pl']
        g[1] += p['value']
    rates = sorted(((name, d / v) for name, (d, v) in by_name.items() if v), key=lambda x: -x[1])
    ups = [[n, round(r, 5)] for n, r in rates if round(r * 1000) > 0][:MOVERS]
    downs = [[n, round(r, 5)] for n, r in reversed(rates) if round(r * 1000) < 0][:MOVERS]
    return ups, downs


def history_view(now=None, user=None):
    """자산 추이 화면: 하루 한 줄 [{day, value, purchase, pl, dpl, est, up, down}] (오래된 것부터).
    첫 기록 전은 어림(est). 하루 손익(dpl) = 그날 총 수익 − 앞 줄 총 수익 (사고판 돈은 원금과 함께 움직여 빠짐)"""
    now = (now or datetime.now().astimezone()).astimezone(KST)
    uid = user_id(user)
    with _db() as conn:
        real = [dict(r) for r in conn.execute("SELECT day, value, purchase, pl, items_json FROM stock_history WHERE user_id = ? ORDER BY day", (uid,))]
    first = real[0]['day'] if real else now.strftime('%Y-%m-%d')
    if configured():
        _ensure_estimate(first, user)
    with _db() as conn:
        est = [dict(r) for r in conn.execute("SELECT day, value, purchase, pl, items_json FROM stock_history_est WHERE user_id = ? AND day < ? ORDER BY day",
                                             (uid, first))]
    out, prev = [], None
    for r, is_est in [(r, True) for r in est] + [(r, False) for r in real]:
        try:
            items = json.loads(r['items_json'] or '[]')
        except ValueError:
            items = []
        row = {'day': r['day'], 'value': round(r['value']), 'purchase': round(r['purchase']), 'pl': round(r['pl']), 'est': is_est,
               'dpl': None, 'up': [], 'down': []}
        if prev:
            row['dpl'] = row['pl'] - prev[0]['pl']
            row['up'], row['down'] = _movers(items, prev[1])
        out.append(row)
        prev = (row, items)
    return {'days': out, 'record_start': first if real else None}


def summary(user=None):
    """YeYe홈 카드: 합계만"""
    s = state(user)
    return {'configured': s['configured'], 'totals': s['totals'], 'errors': s['errors'][:1], 'updated_at': s['updated_at']}


# ==========================================
# 종목 하나 (상세 화면)
# ==========================================
def detail(key, user=None):
    s = state(user)
    item = next((i for i in s['items'] if i['key'] == key), None)
    if not item:
        raise StockError('보유 목록에 없는 종목이에요.')
    info = {}
    try:
        info = stock_info([item['symbol']]).get(item['symbol']) or {}
    except Exception as e:
        log_msg(f"[주식] 종목 정보 조회 실패: {short_err(e)}", "DEBUG")
    prev = None
    try:
        prev = prev_close(item['symbol'])
    except Exception as e:
        log_msg(f"[주식] 전날 종가 조회 실패: {short_err(e)}", "DEBUG")
    market = info.get('market') or item.get('market') or ''
    total = s['totals']['value']
    out = {'item': item, 'rate': s['rate'], 'prev_close': prev, 'market': market, 'market_label': MARKET_LABEL.get(market, market),
           'weight': item['value_krw'] / total if total else 0.0,
           'rank': sorted((i['value_krw'] for i in s['items']), reverse=True).index(item['value_krw']) + 1, 'count': len(s['items']),
           'transactions': [], 'updated_at': s['updated_at']}
    if item['source'] == 'toss':
        try:
            out['transactions'] = _transactions(item['symbol'])
        except Exception as e:
            log_msg(f"[주식] 거래 내역 조회 실패: {short_err(e)}", "WARN")
            out['tx_error'] = explain(e)
    return out


def _transactions(symbol):
    def fetch():
        found, cursor = [], None
        for _ in range(TX_PAGES):
            params = {'transactionTypes': 'BUY,SELL', 'limit': 100}
            if cursor:
                params['cursor'] = cursor
            res = _call('/api/v1/transactions', params, account=True) or {}
            found += res.get('transactions') or []
            cursor = res.get('nextCursor')
            if not res.get('hasNext') or not cursor:
                break
        return found
    rows = _cached('transactions', TX_TTL, fetch)
    return [{'type': t['transactionType'], 'date': t.get('settlementDate'), 'quantity': _num(t.get('quantity')),
             'price': _num(t.get('filledPrice'), None), 'amount': _num(t.get('amount'), None), 'currency': t.get('currency'),
             'settled': bool(t.get('settled')), 'canceled': bool(t.get('isCancellation'))}
            for t in rows if t.get('symbol') == symbol and t.get('transactionType') in ('BUY', 'SELL')]


def candles(symbol, rng):
    """차트 점 [[시각, 종가]] (오래된 것부터)"""
    symbol = str(symbol or '').strip().upper()
    if not SYMBOL_RE.fullmatch(symbol):
        raise StockError('잘못된 종목이에요.')
    if rng not in RANGES:
        rng = '3m'
    interval, want = RANGES[rng]

    def fetch():
        got, before = [], None
        while len(got) < want:
            params = {'symbol': symbol, 'interval': interval, 'count': min(200, want - len(got))}
            if before:
                params['before'] = before
            res = _call('/api/v1/candles', params) or {}
            page = res.get('candles') or []
            got += page
            before = res.get('nextBefore')
            if not page or not before:
                break
        if interval == '1m':
            got = _last_session(got)
        pts = [[c['timestamp'], _num(c.get('closePrice'))] for c in reversed(got)]
        if len(pts) > CHART_POINTS:
            step = len(pts) / CHART_POINTS
            pts = [pts[int(i * step)] for i in range(CHART_POINTS - 1)] + [pts[-1]]
        return {'points': pts, 'currency': (got[0].get('currency') if got else None), 'interval': interval}
    return _cached(('candles', symbol, rng), CANDLES_TTL, fetch)


def _last_session(rows):
    """분봉(최신순)에서 마지막 거래 시간대만: 봉 사이가 2시간 넘게 비면 거기서 끊음"""
    out, prev = [], None
    for c in rows:
        try:
            t = datetime.fromisoformat(c['timestamp'])
        except (KeyError, ValueError):
            continue
        if prev is not None and prev - t > timedelta(hours=2):
            break
        out.append(c)
        prev = t
    return out
