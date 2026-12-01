"""시장 지표 (주식 화면 맨 위 줄): 코스피·코스닥·원/달러·나스닥·S&P 500·원/100엔

- 토스증권 Open API에는 지수 시세가 없어 네이버 증권 공개 시세를 씀 (조회만, 개인 정보는 보내지 않음)
- 현재 값은 1분, 작은 그래프(최근 한 달 종가)·상세 차트는 10분씩 기억. 못 받으면 마지막으로 받은 값을 그대로 (stale 표시)
- 환율은 하나은행 고시 값(네이버). 원화 환산에 쓰는 토스 매매기준율과 조금 다를 수 있음
"""
import threading
import time
from datetime import datetime, timedelta, timezone

import requests
from config import log_msg, short_err

KST = timezone(timedelta(hours=9))
TIMEOUT = 10
QUOTE_TTL = 60
SPARK_TTL = 600
CHART_TTL = 600
SPARK_DAYS = 31
CHART_POINTS = 300
HEADERS = {'User-Agent': 'Mozilla/5.0', 'Accept': 'application/json'}
# kind: kr(국내 지수) · us(미국 지수) · fx(환율)
INDICATORS = [
    {'id': 'KOSPI', 'name': '코스피', 'kind': 'kr', 'code': 'KOSPI'},
    {'id': 'KOSDAQ', 'name': '코스닥', 'kind': 'kr', 'code': 'KOSDAQ'},
    {'id': 'USDKRW', 'name': '원/달러', 'kind': 'fx', 'code': 'FX_USDKRW'},
    {'id': 'IXIC', 'name': '나스닥', 'kind': 'us', 'code': '.IXIC'},
    {'id': 'INX', 'name': 'S&P 500', 'kind': 'us', 'code': '.INX'},
    {'id': 'JPYKRW', 'name': '원/100엔', 'kind': 'fx', 'code': 'FX_JPYKRW'},
]
BY_ID = {i['id']: i for i in INDICATORS}
RANGES = {'1d': 1, '1w': 7, '1m': 31, '3m': 92, '1y': 366, 'all': 3653}
FX_SCRIPT = {'1d': 'day', '1w': 'areaMonth', '1m': 'areaMonth', '3m': 'areaMonthThree', '1y': 'areaYear', 'all': 'areaYearTen'}
FALLING = ('FALLING', 'LOWER_LIMIT')

_session = requests.Session()
_cache = {}
_lock = threading.Lock()


class MarketError(ValueError):
    """화면에 그대로 보일 수 있는 이유"""


def _get(url, params=None):
    r = _session.get(url, params=params, headers=HEADERS, timeout=TIMEOUT)
    r.raise_for_status()
    return r.json()


def _cached(key, ttl, fn):
    """기억한 값이 ttl 안이면 그것, 아니면 새로. 새로 받다 실패하면 예전 값(있으면)을 (값, True)로"""
    now = time.time()
    with _lock:
        hit = _cache.get(key)
    if hit and now - hit[0] < ttl:
        return hit[1], False
    try:
        value = fn()
    except Exception:
        if hit:
            return hit[1], True
        raise
    with _lock:
        _cache[key] = (now, value)
    return value, False


def clear_cache():
    with _lock:
        _cache.clear()


def _num(v):
    try:
        return float(str(v).replace(',', ''))
    except (TypeError, ValueError):
        return None


def _signed(v, falling):
    n = _num(v)
    return None if n is None else -abs(n) if falling else n


def _quote(ind):
    if ind['kind'] == 'fx':
        d = (_get('https://m.stock.naver.com/front-api/marketIndex/productDetail',
                  {'category': 'exchange', 'reutersCode': ind['code']}) or {}).get('result') or {}
        falling = (d.get('fluctuationsType') or {}).get('name') in FALLING
        change, rate = d.get('fluctuations'), d.get('fluctuationsRatio')
    else:
        url = (f"https://m.stock.naver.com/api/index/{ind['code']}/basic" if ind['kind'] == 'kr'
               else f"https://api.stock.naver.com/index/{ind['code']}/basic")
        d = _get(url) or {}
        falling = (d.get('compareToPreviousPrice') or {}).get('name') in FALLING
        change, rate = d.get('compareToPreviousClosePrice'), d.get('fluctuationsRatio')
    price = _num(d.get('closePrice'))
    if price is None:
        raise MarketError('값이 없어요')
    rate = _signed(rate, falling)
    return {'price': price, 'change': _signed(change, falling), 'rate': rate / 100 if rate is not None else None,
            'open': d.get('marketStatus') == 'OPEN', 'at': d.get('localTradedAt')}


def _day_series(ind, days):
    """일봉 종가 [[ISO 날짜, 값]] (오래된 것부터)"""
    end = datetime.now(KST)
    start = end - timedelta(days=days)
    area = 'domestic' if ind['kind'] == 'kr' else 'foreign'
    rows = _get(f"https://api.stock.naver.com/chart/{area}/index/{ind['code']}/day",
                {'startDateTime': start.strftime('%Y%m%d0000'), 'endDateTime': end.strftime('%Y%m%d2359')}) or []
    return [[_iso(r.get('localDate')), _num(r.get('closePrice'))] for r in rows if _num(r.get('closePrice')) is not None]


def _fx_series(ind, rng):
    res = (_get('https://m.stock.naver.com/front-api/chart/pricesByPeriod',
                {'reutersCode': ind['code'], 'category': 'exchange', 'chartInfoType': 'marketindex',
                 'scriptChartType': FX_SCRIPT[rng]}) or {}).get('result') or {}
    out = []
    for r in res.get('priceInfos') or []:
        t = r.get('localDateTime') or r.get('localDate')
        v = _num(r.get('currentPrice') if r.get('currentPrice') is not None else r.get('closePrice'))
        if t and v is not None:
            out.append([_iso(t), v])
    if rng == '1w' and out:
        since = (datetime.now(KST) - timedelta(days=7)).isoformat()
        out = [p for p in out if p[0] >= since]
    return out


def _kr_minutes(ind):
    """국내 지수 1일: 최근 5일 분봉 중 마지막 거래일 것만"""
    end = datetime.now(KST)
    rows = _get(f"https://api.stock.naver.com/chart/domestic/index/{ind['code']}/minute",
                {'startDateTime': (end - timedelta(days=5)).strftime('%Y%m%d0000'), 'endDateTime': end.strftime('%Y%m%d2359')}) or []
    pts = [[_iso(r.get('localDateTime')), _num(r.get('currentPrice'))] for r in rows if _num(r.get('currentPrice')) is not None]
    if not pts:
        return []
    last_day = pts[-1][0][:10]
    return [p for p in pts if p[0][:10] == last_day]


def _iso(s):
    """'20261201' · '20261201090000' → ISO (한국 시각)"""
    s = str(s or '')
    try:
        if len(s) >= 14:
            return datetime.strptime(s[:14], '%Y%m%d%H%M%S').replace(tzinfo=KST).isoformat()
        return datetime.strptime(s[:8], '%Y%m%d').replace(tzinfo=KST).isoformat()
    except ValueError:
        return s


def _thin(pts, n):
    if len(pts) <= n:
        return pts
    step = len(pts) / n
    return [pts[int(i * step)] for i in range(n - 1)] + [pts[-1]]


def _spark(ind):
    def fetch():
        pts = _fx_series(ind, '1m') if ind['kind'] == 'fx' else _day_series(ind, SPARK_DAYS)
        return [round(v, 4) for _, v in _thin(pts, 40)]
    return _cached(('spark', ind['id']), SPARK_TTL, fetch)[0]


def markets():
    """시장 지표 줄: [{id, name, kind, price, change, rate, open, at, spark, stale, error}] (INDICATORS 순서)"""
    out = []
    for ind in INDICATORS:
        row = {'id': ind['id'], 'name': ind['name'], 'kind': ind['kind'], 'price': None, 'change': None, 'rate': None,
               'open': False, 'at': None, 'spark': [], 'stale': False, 'error': ''}
        try:
            q, stale = _cached(('quote', ind['id']), QUOTE_TTL, lambda ind=ind: _quote(ind))
            row.update(q, stale=stale)
        except Exception as e:
            log_msg(f"[시장 지표] {ind['name']} 받기 실패: {short_err(e)}", "WARN")
            row['error'] = '못 받았어요'
        try:
            row['spark'] = _spark(ind)
        except Exception as e:
            log_msg(f"[시장 지표] {ind['name']} 그래프 받기 실패: {short_err(e)}", "DEBUG")
        out.append(row)
    return {'items': out, 'updated_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S')}


def candles(ind_id, rng):
    """지표 상세 차트 {points: [[ISO, 값]], ranges: [쓸 수 있는 기간]}. 미국 지수는 분봉이 없어 1일이 없음"""
    ind = BY_ID.get(str(ind_id or ''))
    if not ind:
        raise MarketError('없는 지표예요.')
    ranges = [r for r in RANGES if not (r == '1d' and ind['kind'] == 'us')]
    if rng not in ranges:
        rng = '3m'

    def fetch():
        if ind['kind'] == 'fx':
            pts = _fx_series(ind, rng)
        elif rng == '1d':
            pts = _kr_minutes(ind)
        else:
            pts = _day_series(ind, RANGES[rng])
        return _thin(pts, CHART_POINTS)
    try:
        pts, stale = _cached(('chart', ind['id'], rng), CHART_TTL, fetch)
    except Exception as e:
        log_msg(f"[시장 지표] {ind['name']} 차트 받기 실패: {short_err(e)}", "WARN")
        raise MarketError('차트를 받지 못했어요. 잠시 뒤 다시 해 주세요.')
    return {'id': ind['id'], 'name': ind['name'], 'kind': ind['kind'], 'range': rng, 'ranges': ranges, 'points': pts, 'stale': stale}
