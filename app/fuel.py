"""주유비 (/fuel/): 지역·둘레의 싼 주유소와 자주 가는 곳, 변동 기록, 정한 값보다 싸지면 알림. 웹서버 안에서 따로 돎 (web_server.run_api_server)

- 값은 한국석유공사 오피넷의 일반 API (인증키 OPINET_API_KEY). 키 하나로 하루 300번뿐이라 받은 답을 DB(fuel_cache)에 두고 모두 함께 씀.
  사람이 보다가 부르는 것은 PEOPLE_LIMIT번까지, 나머지는 정한 시각의 기록·알림 몫. 넘거나 못 받으면 마지막에 받은 값을 그대로 보임
- 오피넷은 키가 틀려도 오류 대신 빈 목록을 줌 → 한 번도 값을 받은 적이 없으면 화면에 키를 확인하라고 함
- 오피넷 좌표는 KATEC라 위도·경도로 바꿔 씀 (from_katec·to_katec)
- 자주 가는 곳(fuel_spots): 회원마다 MAX_SPOTS개. place는 둘레(1·3·5km)에서 가장 싼 곳, station은 주유소 한 곳,
  region은 시군구나 시도 전체(sigun, 시도는 두 자리)에서 가장 싼 곳. 고치기(update)로 이름·위치·둘레·지역·주유소·알림을, arrange로 순서를 바꿈. place의 자리가 MOVE_M 넘게 옮겨지거나 둘레가 바뀌면 그곳의 변동 기록은 새로 쌓음
- 변동 기록(fuel_history): 하루에 한 줄, 그날 마지막으로 받은 값. scope는 s{자주 가는 곳 id}(둘레 최저가)·u{주유소 id}·r{지역 코드}(지역 최저가)·g{지역 코드}(평균).
  주유소 한 곳의 지난 값을 주는 무료 API가 없어 켠 날부터 쌓임. 둘레·지역에서 본 주유소는 모두 적어 두어 나중에 등록해도 그때부터 있음
- 알림은 정한 시각(SLOTS)에 값을 받은 뒤. 한 번 알리면 값이 다시 정한 값 위로 올라갔다 내려와야 또 알림.
  YeYe홈 앱 알림으로 보내고(user_push.py), 원래 관리자는 앱에 로그인한 휴대폰이 없으면 텔레그램으로
- 지도 그림(OpenStreetMap)은 이 서버가 대신 받아 둠 (tile): 휴대폰·사이트 주소가 지도 서비스에 전해지지 않게
"""
import html
import json
import math
import os
import re
import threading
import time
from datetime import date, datetime, timedelta
from urllib.parse import urlencode

import requests

from config import log_msg, short_err, DDNS_URL, OPINET_API_KEY, OUTPUT_DIR
from storage import _db, _now, _get_meta, _set_meta
import user_prefs
import user_push

API_URL = 'https://www.opinet.co.kr/api/'
TIMEOUT = 15
DAILY_LIMIT = 290           # 하루 300번에서 조금 남김
PEOPLE_LIMIT = 220          # 화면에서 부르는 것은 여기까지 (나머지는 정한 시각의 기록·알림)
PRICE_TTL = 3600            # 값은 한 시간 동안 다시 받지 않음
AUTO_TTL = 1200             # 정한 시각에는 이보다 오래됐으면 새로 받음
AREA_TTL = 30 * 86400
RETRY_TTL = 600             # 못 받았거나 빈 답이면 이만큼 뒤에 다시
SLOTS = ('09:20', '12:20', '16:20', '19:20')   # 날마다 자주 가는 곳을 받아 기록하고 알림을 보내는 시각
SLOT_LATE = 90              # 서버가 꺼져 있다 켜지면 이만큼(분) 늦은 것까지만
KEEP_DAYS = 400
MAX_SPOTS = 8
MAX_NAME = 20
RADII = (1000, 3000, 5000)
MOVE_M = 100                # 자리를 이만큼(m)까지 옮긴 것은 같은 곳으로 봄 (기록을 이어 감). 화면 fuel.js의 MOVE_M과 같게
RANGES = (7, 30, 90, 365)
SPARK_DAYS = 30
PRODS = {'B027': '휘발유', 'D047': '경유', 'B034': '고급휘발유', 'K015': 'LPG'}
AREA = r'\d{2}(?:\d{2})?'     # 지역 코드: 시도 두 자리, 시군구 네 자리 (앞 두 자리가 시도)
ICONS = ('🏠', '🏢', '📍', '⭐')
BRANDS = {'SKE': 'SK', 'GSC': 'GS', 'HDO': 'HD현대', 'SOL': 'S-OIL', 'RTE': '알뜰', 'RTO': '알뜰', 'RTX': '알뜰', 'NHO': '농협알뜰',
          'E1G': 'E1', 'SKG': 'SK가스', 'ETC': '자가상표'}
PREF_KEY = 'fuel'

_lock = threading.RLock()       # 오피넷은 한 번에 하나씩 부름 (같은 것을 두 번 받지 않게)
_mode = threading.local()       # auto: 정한 시각에 도는 일인지


class FuelError(Exception):
    """화면에 그대로 보여 줄 오류"""


def configured():
    return bool(OPINET_API_KEY)


# ==========================================
# 좌표: 오피넷의 KATEC(베셀 타원체, 원점 38°N 128°E) ↔ 위도·경도(WGS84)
# ==========================================
_BESSEL = (6377397.155, 1 / 299.1528128)
_WGS84 = (6378137.0, 1 / 298.257223563)
_LAT0, _LON0, _K0, _FE, _FN = math.radians(38), math.radians(128), 0.9999, 400000.0, 600000.0
_SEC = math.pi / 180 / 3600
_DX, _DY, _DZ, _RX, _RY, _RZ, _M = -115.80, 474.99, 674.11, 1.16 * _SEC, -2.31 * _SEC, -1.63 * _SEC, 1 + 6.43e-6


def _arc(lat, a, e2):
    """적도에서 그 위도까지의 자오선 길이"""
    e4, e6 = e2 * e2, e2 ** 3
    return a * ((1 - e2 / 4 - 3 * e4 / 64 - 5 * e6 / 256) * lat - (3 * e2 / 8 + 3 * e4 / 32 + 45 * e6 / 1024) * math.sin(2 * lat)
                + (15 * e4 / 256 + 45 * e6 / 1024) * math.sin(4 * lat) - (35 * e6 / 3072) * math.sin(6 * lat))


def _to_xyz(lat, lon, ell):
    a, f = ell
    e2 = f * (2 - f)
    n = a / math.sqrt(1 - e2 * math.sin(lat) ** 2)
    return n * math.cos(lat) * math.cos(lon), n * math.cos(lat) * math.sin(lon), n * (1 - e2) * math.sin(lat)


def _from_xyz(x, y, z, ell):
    a, f = ell
    e2, p = f * (2 - f), math.hypot(x, y)
    lat = math.atan2(z, p * (1 - e2))
    for _ in range(6):
        n = a / math.sqrt(1 - e2 * math.sin(lat) ** 2)
        lat = math.atan2(z + e2 * n * math.sin(lat), p)
    return lat, math.atan2(y, x)


def from_katec(x, y):
    """KATEC (x, y) → (위도, 경도)"""
    a, f = _BESSEL
    e2 = f * (2 - f)
    ep2 = e2 / (1 - e2)
    m = _arc(_LAT0, a, e2) + (y - _FN) / _K0
    mu = m / (a * (1 - e2 / 4 - 3 * e2 ** 2 / 64 - 5 * e2 ** 3 / 256))
    e1 = (1 - math.sqrt(1 - e2)) / (1 + math.sqrt(1 - e2))
    p1 = (mu + (3 * e1 / 2 - 27 * e1 ** 3 / 32) * math.sin(2 * mu) + (21 * e1 ** 2 / 16 - 55 * e1 ** 4 / 32) * math.sin(4 * mu)
          + (151 * e1 ** 3 / 96) * math.sin(6 * mu))
    c, t = ep2 * math.cos(p1) ** 2, math.tan(p1) ** 2
    n = a / math.sqrt(1 - e2 * math.sin(p1) ** 2)
    r = a * (1 - e2) / (1 - e2 * math.sin(p1) ** 2) ** 1.5
    d = (x - _FE) / (n * _K0)
    lat = p1 - (n * math.tan(p1) / r) * (d ** 2 / 2 - (5 + 3 * t + 10 * c - 4 * c ** 2 - 9 * ep2) * d ** 4 / 24
                                         + (61 + 90 * t + 298 * c + 45 * t ** 2 - 252 * ep2 - 3 * c ** 2) * d ** 6 / 720)
    lon = _LON0 + (d - (1 + 2 * t + c) * d ** 3 / 6
                   + (5 - 2 * c + 28 * t - 3 * c ** 2 + 8 * ep2 + 24 * t ** 2) * d ** 5 / 120) / math.cos(p1)
    bx, by, bz = _to_xyz(lat, lon, _BESSEL)
    wx = _M * (bx - _RZ * by + _RY * bz) + _DX
    wy = _M * (_RZ * bx + by - _RX * bz) + _DY
    wz = _M * (-_RY * bx + _RX * by + bz) + _DZ
    lat, lon = _from_xyz(wx, wy, wz, _WGS84)
    return math.degrees(lat), math.degrees(lon)


def to_katec(lat, lon):
    """(위도, 경도) → KATEC (x, y)"""
    wx, wy, wz = _to_xyz(math.radians(lat), math.radians(lon), _WGS84)
    tx, ty, tz = (wx - _DX) / _M, (wy - _DY) / _M, (wz - _DZ) / _M
    lat, lon = _from_xyz(tx + _RZ * ty - _RY * tz, -_RZ * tx + ty + _RX * tz, _RY * tx - _RX * ty + tz, _BESSEL)
    a, f = _BESSEL
    e2 = f * (2 - f)
    ep2 = e2 / (1 - e2)
    n = a / math.sqrt(1 - e2 * math.sin(lat) ** 2)
    t, c, d = math.tan(lat) ** 2, ep2 * math.cos(lat) ** 2, (lon - _LON0) * math.cos(lat)
    x = _FE + _K0 * n * (d + (1 - t + c) * d ** 3 / 6 + (5 - 18 * t + t ** 2 + 72 * c - 58 * ep2) * d ** 5 / 120)
    y = _FN + _K0 * (_arc(lat, a, e2) - _arc(_LAT0, a, e2) + n * math.tan(lat) * (
        d ** 2 / 2 + (5 - t + 9 * c + 4 * c ** 2) * d ** 4 / 24 + (61 - 58 * t + t ** 2 + 600 * c - 330 * ep2) * d ** 6 / 720))
    return x, y


def _meters(lat1, lon1, lat2, lon2):
    dy, dx = math.radians(lat2 - lat1), math.radians(lon2 - lon1) * math.cos(math.radians((lat1 + lat2) / 2))
    return 6371000 * math.hypot(dx, dy)


# ==========================================
# 오피넷 부르기 (답은 DB에 두고 함께 씀)
# ==========================================
def calls_today():
    with _db() as conn:
        raw = _get_meta(conn, 'fuel_calls') or ''
    day, _, n = raw.partition(':')
    return int(n) if day == date.today().isoformat() and n.isdigit() else 0


def _cached(key):
    with _db() as conn:
        r = conn.execute("SELECT at, tried, body FROM fuel_cache WHERE key = ?", (key,)).fetchone()
    return (json.loads(r['body']), r['at'], r['tried']) if r else None


def _fresh(old, ttl):
    if not old:
        return False
    rows, at, tried = old
    # 마지막으로 해 본 것이 실패했거나 빈 답이면 조금 뒤에 다시 해 봄
    good = rows and tried == at
    return time.time() - tried < (ttl if good else min(ttl, RETRY_TTL))


def _rows(path, ttl=PRICE_TTL, **params):
    """오피넷 답의 줄들과 받은 때 (rows, at). 새로 못 받으면 마지막에 받은 것, 그것도 없으면 FuelError"""
    if not configured():
        raise FuelError('서버에 오피넷 인증키(OPINET_API_KEY)가 없어요.')
    auto = getattr(_mode, 'auto', False)
    if auto and ttl == PRICE_TTL:
        ttl = AUTO_TTL
    key = path + '?' + urlencode(sorted(params.items()))
    old = _cached(key)
    if _fresh(old, ttl):
        return old[0], old[1]
    with _lock:
        old = _cached(key)          # 기다리는 사이 다른 사람이 받았을 수 있음
        if _fresh(old, ttl):
            return old[0], old[1]
        used = calls_today()
        if used >= (DAILY_LIMIT if auto else PEOPLE_LIMIT):
            if old and old[0]:
                return old[0], old[1]
            raise FuelError('오늘 오피넷에서 받을 수 있는 횟수를 다 썼어요. 내일 다시 봐 주세요.')
        rows, err = [], None
        try:
            res = requests.get(API_URL + path, params={'certkey': OPINET_API_KEY, 'out': 'json', **params}, timeout=TIMEOUT)
            if res.status_code != 200:
                err = f'오피넷이 답하지 않았어요 (HTTP {res.status_code}).'
            else:
                got = (json.loads(res.text).get('RESULT') or {}).get('OIL') or []
                rows = [got] if isinstance(got, dict) else got
        except requests.RequestException as e:
            # 주소에 인증키가 들어 있어 오류 글을 그대로 남기지 않음
            err = f'오피넷에 연결하지 못했어요 ({type(e).__name__}).'
        except (ValueError, AttributeError):
            err = '오피넷의 답을 읽지 못했어요.'
        now = time.time()
        keep = old if old and old[0] and not rows else None     # 빈 답이 와도 받아 둔 값은 지우지 않음
        with _db() as conn, conn:
            _set_meta(conn, 'fuel_calls', f'{date.today().isoformat()}:{used + 1}')
            if rows:
                _set_meta(conn, 'fuel_key_ok', '1')
            if keep:
                conn.execute("UPDATE fuel_cache SET tried = ? WHERE key = ?", (now, key))
            elif not err:
                conn.execute("INSERT INTO fuel_cache(key, at, tried, body) VALUES(?, ?, ?, ?) ON CONFLICT(key) DO UPDATE "
                             "SET at = excluded.at, tried = excluded.tried, body = excluded.body",
                             (key, now, now, json.dumps(rows, ensure_ascii=False)))
        if err:
            log_msg(f'[주유비] {path}: {err}', 'WARN')
        if keep:
            return keep[0], keep[1]
        if err:
            raise FuelError(err)
        return rows, now


def key_ok():
    """오피넷에서 값을 한 번이라도 받아 봤는지 (키가 틀리면 빈 목록만 옴)"""
    with _db() as conn:
        return _get_meta(conn, 'fuel_key_ok') == '1'


def _empty_reason(text):
    return text if key_ok() else '오피넷이 빈 답만 주고 있어요. 인증키(OPINET_API_KEY)가 맞는지 확인해 주세요.'


def _num(v):
    try:
        n = float(str(v).replace(',', '').strip())
        return n if math.isfinite(n) else None
    except (TypeError, ValueError):
        return None


def _price(v):
    n = _num(v)
    return int(round(n)) if n and n > 0 else None


def _text(v):
    return ' '.join(str(v or '').split())


def _shop(v):
    """상호에서 회사 표시를 뺌: 'HD현대오일뱅크㈜직영 가나주유소' → 'HD현대오일뱅크 직영 가나주유소'"""
    v = _text(v)
    return _text(re.sub(r'\(\s*[주유]\s*\)|㈜|주식회사|유한회사', ' ', v)) or v


def _uid(v):
    v = _text(v)
    return v if re.fullmatch(r'[A-Za-z0-9]{4,20}', v) else ''


def _station(r):
    x, y = _num(r.get('GIS_X_COOR')), _num(r.get('GIS_Y_COOR'))
    lat, lon = from_katec(x, y) if x and y else (None, None)
    code = _text(r.get('POLL_DIV_CO') or r.get('POLL_DIV_CD'))      # 안내에는 CD, 실제 답은 CO
    return {'id': _uid(r.get('UNI_ID')), 'name': _shop(r.get('OS_NM')), 'brand': BRANDS.get(code, ''),
            'addr': _text(r.get('NEW_ADR')) or _text(r.get('VAN_ADR')), 'tel': _text(r.get('TEL')), 'sigun': _text(r.get('SIGUNCD')),
            'lat': round(lat, 6) if lat else None, 'lon': round(lon, 6) if lon else None}


INFO = ('name', 'brand', 'addr', 'tel', 'sigun', 'lat', 'lon')


def _known(ids):
    ids = [i for i in dict.fromkeys(ids) if i]
    if not ids:
        return {}
    with _db() as conn:
        return {r['id']: dict(r) for r in conn.execute(
            f"SELECT id, {', '.join(INFO)} FROM fuel_stations WHERE id IN ({','.join('?' * len(ids))})", ids)}


def _merge(stations):
    """받은 주유소에 전에 알아 둔 주소·전화 등을 채우고, 새로 안 것은 적어 둠"""
    known, new = _known([s['id'] for s in stations]), []
    for s in stations:
        k = known.get(s['id'], {})
        for f in INFO:
            s[f] = s.get(f) or k.get(f)
        if any(s[f] != k.get(f) for f in INFO):
            new.append((s['id'], *(s[f] for f in INFO)))
    if new:
        with _db() as conn, conn:
            conn.executemany(f"INSERT INTO fuel_stations(id, {', '.join(INFO)}) VALUES(?{', ?' * len(INFO)}) ON CONFLICT(id) DO UPDATE SET "
                             + ', '.join(f'{f} = excluded.{f}' for f in INFO), new)
    return stations


def _priced(rows):
    """값이 있는 주유소 줄만, 싼 순"""
    out = []
    for r in rows:
        s, p = _station(r), _price(r.get('PRICE'))
        if s['id'] and p:
            out.append({**s, 'price': p, 'dist': round(_num(r.get('DISTANCE')) or 0) or None})
    out.sort(key=lambda s: (s['price'], s['dist'] or 0, s['id']))
    return _merge(out)


def around(lat, lon, radius, prod):
    """둘레의 주유소 싼 순 (목록, 받은 때)"""
    # 100m로 고른 자리로 물어 가까운 곳끼리 답을 함께 쓰고, 거리는 진짜 자리에서 잼
    x, y = to_katec(lat, lon)
    rows, at = _rows('aroundAll.do', x=f'{round(x, -2):.0f}', y=f'{round(y, -2):.0f}', radius=radius, prodcd=prod, sort=1)
    out = _priced(rows)
    for s in out:
        if s['lat']:
            s['dist'] = round(_meters(lat, lon, s['lat'], s['lon']))
    out.sort(key=lambda s: (s['price'], s['dist'] or 0, s['id']))
    _remember([(f"u{s['id']}", prod, s['price'], s['id']) for s in out], at)
    return out, at


def cheapest(sigun, prod):
    """시군구나 시도에서 싼 주유소 20곳까지"""
    rows, at = _rows('lowTop10.do', area=sigun, prodcd=prod, cnt=20)
    out = _priced(rows)
    _remember([(f"u{s['id']}", prod, s['price'], s['id']) for s in out] + [(f'r{sigun}', prod, s['price'], s['id']) for s in out[:1]], at)
    return out, at


def detail(uid):
    """주유소 한 곳: 주소·전화·모든 기름값"""
    rows, at = _rows('detailById.do', id=uid)
    if not rows:
        raise FuelError(_empty_reason('그 주유소를 찾지 못했어요.'))
    r = rows[0]
    s = _merge([_station(r)])[0]
    if s['id'] != uid:
        raise FuelError('그 주유소를 찾지 못했어요.')
    oils = r.get('OIL_PRICE') or []
    prices = {}
    for o in [oils] if isinstance(oils, dict) else oils:
        if _price(o.get('PRICE')) and o.get('PRODCD') in PRODS:
            prices[o['PRODCD']] = _price(o['PRICE'])
    _remember([(f'u{uid}', prod, p, uid) for prod, p in prices.items()], at)
    return {**s, 'prices': prices}, at


def station(uid):
    """순위에서 누른 주유소 한 곳 (주소·전화·모든 기름값)"""
    s, at = detail(_uid(uid) or '-')
    return {'station': s, 'at': at}


def _fill(stations, count=3):
    """둘레 검색은 주소를 주지 않아 앞의 몇 곳만 하나씩 물어 채움 (한 번 알면 다시 묻지 않음)"""
    for s in stations[:count]:
        if not s['addr'] or not s['sigun']:
            try:
                s.update({f: v for f, v in detail(s['id'])[0].items() if f in INFO and v})
            except FuelError:
                return


def average(sigun, prod):
    """시군구나 시도의 평균 {sigun, name, price} (없으면 None)"""
    if not re.fullmatch(AREA, sigun or ''):
        return None
    path, key = ('avgSidoPrice.do', 'SIDO') if len(sigun) == 2 else ('avgSigunPrice.do', 'SIGUN')
    try:
        rows, at = _rows(path, sido=sigun[:2], prodcd=prod)
    except FuelError:
        return None
    for r in rows:
        if _text(r.get(f'{key}CD')) == sigun and _price(r.get('PRICE')):
            p = _price(r['PRICE'])
            _remember([(f'g{sigun}', prod, p, None)], at)
            return {'sigun': sigun, 'name': _text(r.get(f'{key}NM')), 'price': p}
    return None


def areas(sido=None):
    """시도 목록 [{code, name}], sido를 주면 그 시도의 시군구 목록 [{code, name, title}]. title은 그것만 봐도 어디인지 아는 이름 (중구 → 서울 중구).
    시군구 목록의 맨 앞은 시도 전체 (code가 시도의 두 자리)"""
    if sido is not None and not re.fullmatch(r'\d{2}', str(sido)):
        raise FuelError('지역을 다시 골라 주세요.')
    rows, _ = _rows('areaCode.do', ttl=AREA_TTL, **({'area': sido} if sido else {}))
    out = [{'code': _text(r.get('AREA_CD')), 'name': _text(r.get('AREA_NM'))} for r in rows if _text(r.get('AREA_CD'))]
    if not out:
        raise FuelError(_empty_reason('지역 목록을 받지 못했어요. 잠시 뒤 다시 해 주세요.'))
    if sido:
        big = next((a['name'] for a in areas() if a['code'] == sido), '')
        for a in out:
            a['title'] = f"{big} {a['name']}".strip() if re.fullmatch(r'\S+[구군]', a['name']) else a['name']
        if big:
            out.insert(0, {'code': sido, 'name': f'{big} 전체', 'title': f'{big} 전체'})
    return out


def _plain(name):
    return re.sub(r'\s', '', name or '').lower()


def find(query, prod=None, lat=None, lon=None):
    """등록할 주유소 찾기: 지도 둘레 5km에서 이름으로 (이름을 비우면 모두), 그리고 전에 본 주유소. 가까운 순.
    오피넷의 상호 검색(searchByName)은 일반 API 키로는 늘 빈 답이라 쓰지 않음 (2026-12-26에 실제 키로 확인)"""
    q, near, err = _plain(_text(query)), [], None
    here = _point(lat, lon) if lat is not None else None
    if len(q) == 1 or not (q or here):
        raise FuelError('주유소 이름을 두 글자 이상 넣어 주세요.')
    if here:
        try:
            near = around(*here, RADII[-1], _prod(prod))[0]
        except FuelError as e:
            err = e
    out = [s for s in near if q in _plain(s['name'])]
    if q:
        have = {s['id'] for s in out}
        with _db() as conn:
            seen = [dict(r) for r in conn.execute(f"SELECT id, {', '.join(INFO)} FROM fuel_stations") if r['id'] not in have and q in _plain(r['name'])]
        for s in seen:
            s['dist'] = round(_meters(*here, s['lat'], s['lon'])) if here and s['lat'] else None
        out += seen
    if err and not out:
        raise err
    out.sort(key=lambda s: (s['dist'] is None, s['dist'] or 0, s['name'] or ''))
    return [{k: s.get(k) for k in ('id', 'name', 'brand', 'addr', 'lat', 'lon', 'dist')} for s in out[:30]]


# ==========================================
# 변동 기록
# ==========================================
def _remember(items, at):
    """[(scope, prod, price, uni_id)]를 오늘 줄에 적음. 오늘 받은 값일 때만, 바뀐 것만 (읽기만 하고 끝나는 때가 많게)"""
    day = date.today().isoformat()
    if not items or date.fromtimestamp(at).isoformat() != day:
        return
    with _db() as conn:
        have = {(r['scope'], r['prod']): (r['price'], r['uni_id']) for i in range(0, len(items), 200) for r in conn.execute(
            f"SELECT scope, prod, price, uni_id FROM fuel_history WHERE day = ? AND scope IN ({','.join('?' * len(items[i:i + 200]))})",
            (day, *(x[0] for x in items[i:i + 200])))}
        new = [(s, p, day, price, uid) for s, p, price, uid in items if have.get((s, p)) != (price, uid)]
        if new:
            with conn:
                conn.executemany("INSERT INTO fuel_history(scope, prod, day, price, uni_id) VALUES(?, ?, ?, ?, ?) ON CONFLICT(scope, prod, day) "
                                 "DO UPDATE SET price = excluded.price, uni_id = excluded.uni_id", new)


def _points(conn, scope, prod, since):
    """since부터의 [(날, 값, 주유소 이름)]. since에 줄이 없으면 그 앞 마지막 값을 since의 값으로 앞에 붙임"""
    rows = [(r['day'], r['price'], r['name']) for r in conn.execute(
        "SELECT h.day, h.price, s.name FROM fuel_history h LEFT JOIN fuel_stations s ON s.id = h.uni_id "
        "WHERE h.scope = ? AND h.prod = ? AND h.day >= ? ORDER BY h.day", (scope, prod, since))]
    if not rows or rows[0][0] != since:
        r = conn.execute("SELECT h.price, s.name FROM fuel_history h LEFT JOIN fuel_stations s ON s.id = h.uni_id "
                         "WHERE h.scope = ? AND h.prod = ? AND h.day < ? ORDER BY h.day DESC LIMIT 1", (scope, prod, since)).fetchone()
        if r:
            rows.insert(0, (since, r['price'], r['name']))
    return rows


def _scope(spot):
    return {'place': f"s{spot['id']}", 'region': f"r{spot['sigun']}"}.get(spot['kind'], f"u{spot['uni_id']}")


def _diff(conn, scope, prod, price):
    """어제까지의 마지막 값과의 (차이, 그날). 전 기록이 없으면 (None, None)"""
    r = conn.execute("SELECT price, day FROM fuel_history WHERE scope = ? AND prod = ? AND day < ? ORDER BY day DESC LIMIT 1",
                     (scope, prod, date.today().isoformat())).fetchone()
    return (price - r['price'], r['day']) if r and price else (None, None)


def history(user, prod, days, spot_id=None, sigun=None):
    prod, days = _prod(prod), int(days) if str(days).isdigit() and int(days) in RANGES else 30
    since = (date.today() - timedelta(days=days)).isoformat()
    if spot_id is not None:
        spot = _spot(user, spot_id)
        _now_price(spot, prod)      # 오늘 값이 기록에 있게
        scope, sigun = _scope(spot), spot['sigun']
    elif re.fullmatch(AREA, str(sigun or '')):
        spot, scope = None, f'g{sigun}'
    else:
        raise FuelError('없는 곳이에요.')
    avg = average(sigun, prod)
    with _db() as conn:
        points = _points(conn, scope, prod, since)
        first = conn.execute("SELECT MIN(day) FROM fuel_history WHERE scope = ? AND prod = ?", (scope, prod)).fetchone()[0]
        means = _points(conn, f'g{sigun}', prod, since) if spot and sigun else []
    return {'points': [{'day': d, 'price': p, 'name': n or ''} for d, p, n in points], 'avg': [{'day': d, 'price': p} for d, p, _ in means],
            'avg_name': avg['name'] if avg else '', 'since': since, 'today': date.today().isoformat(), 'first': first, 'days': days, 'prod': prod}


# ==========================================
# 자주 가는 곳
# ==========================================
def _prod(prod):
    return prod if prod in PRODS else 'B027'


def spots(user_id):
    with _db() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM fuel_spots WHERE user_id = ? ORDER BY pos, id", (user_id,))]


def _spot(user, spot_id):
    with _db() as conn:
        r = conn.execute("SELECT * FROM fuel_spots WHERE id = ? AND user_id = ?", (spot_id if isinstance(spot_id, int) else -1, user['id'])).fetchone()
    if not r:
        raise FuelError('없는 곳이에요. 화면을 새로 열어 주세요.')
    return dict(r)


def _point(lat, lon):
    lat, lon = _num(lat), _num(lon)
    if lat is None or lon is None or not (33 <= lat <= 39 and 124 <= lon <= 132):
        raise FuelError('우리나라 안의 위치만 볼 수 있어요.')
    return round(lat, 5), round(lon, 5)


def _name(v):
    v = _text(v)[:MAX_NAME]
    if not v:
        raise FuelError('이름을 넣어 주세요.')
    return v


def _target(v):
    n = _price(v)
    if not n or not 300 <= n <= 9999:
        raise FuelError('알림 받을 값을 300~9,999원 사이로 넣어 주세요.')
    return n


def _pick(user, uid, but=None):
    """단골로 고른 주유소. but: 고치는 중인 자주 가는 곳 id (그것 말고 이미 있으면 오류)"""
    uid = _uid(uid)
    if not uid:
        raise FuelError('주유소를 다시 골라 주세요.')
    if any(s['uni_id'] == uid and s['id'] != but for s in spots(user['id'])):
        raise FuelError('이미 등록한 주유소예요.')
    s = _known([uid]).get(uid)
    return s if s and s['sigun'] else detail(uid)[0]


def _area(user, sigun, but=None):
    """등록하려고 고른 지역 (코드, 이름)"""
    sigun = str(sigun or '')
    area = next((a for a in areas(sigun[:2]) if a['code'] == sigun), None) if re.fullmatch(AREA, sigun) else None
    if not area:
        raise FuelError('지역을 다시 골라 주세요.')
    if any(s['kind'] == 'region' and s['sigun'] == sigun and s['id'] != but for s in spots(user['id'])):
        raise FuelError('이미 등록한 지역이에요.')
    return sigun, area['title'][:MAX_NAME]


def add(user, p):
    kind = p.get('kind')
    alert = p.get('alert') is True
    prod, target = _prod(p.get('prod')), _target(p.get('target')) if alert else None
    if len(spots(user['id'])) >= MAX_SPOTS:
        raise FuelError(f'자주 가는 곳은 {MAX_SPOTS}개까지 등록할 수 있어요.')
    if kind == 'station':
        s = _pick(user, p.get('uni_id'))
        row = (user['id'], 'station', s['name'][:40], '⭐', s['lat'], s['lon'], None, s['id'], s['sigun'])
    elif kind == 'region':
        sigun, name = _area(user, p.get('sigun'))
        row = (user['id'], 'region', name, '🗺️', None, None, None, None, sigun)
    elif kind == 'place':
        lat, lon = _point(p.get('lat'), p.get('lon'))
        radius = p.get('radius') if p.get('radius') in RADII else 3000
        row = (user['id'], 'place', _name(p.get('name')), p.get('icon') if p.get('icon') in ICONS else '📍', lat, lon, radius, None, None)
    else:
        raise FuelError('잘못된 요청이에요.')
    with _db() as conn, conn:
        if conn.execute("SELECT COUNT(*) FROM fuel_spots WHERE user_id = ?", (user['id'],)).fetchone()[0] >= MAX_SPOTS:
            raise FuelError(f'자주 가는 곳은 {MAX_SPOTS}개까지 등록할 수 있어요.')
        spot_id = conn.execute("INSERT INTO fuel_spots(user_id, kind, name, icon, lat, lon, radius, uni_id, sigun, alert, prod, target, created_at, pos) "
                               "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, (SELECT COALESCE(MAX(pos), 0) + 1 FROM fuel_spots WHERE user_id = ?))",
                               (*row, int(alert), prod, target, _now(), user['id'])).lastrowid
    return {**overview(user), 'added': spot_id}


def remove(user, spot_id):
    spot = _spot(user, spot_id)
    with _db() as conn, conn:
        conn.execute("DELETE FROM fuel_spots WHERE id = ?", (spot['id'],))
        conn.execute("DELETE FROM fuel_history WHERE scope = ?", (f"s{spot['id']}",))
    return overview(user)


def update(user, spot_id, p):
    """준 것만 고침: 이름, 알림 켜기·끄기와 그 값(기름 종류도 함께), 둘레로 등록한 곳의 위치·둘레·그림, 지역과 단골 주유소를 다른 곳으로"""
    spot = _spot(user, spot_id)
    new, moved = dict(spot), False
    if spot['kind'] == 'station':
        if 'uni_id' in p and p['uni_id'] != spot['uni_id']:
            s = _pick(user, p['uni_id'], spot['id'])
            new.update(uni_id=s['id'], lat=s['lat'], lon=s['lon'], sigun=s['sigun'], name=s['name'][:40])
            moved = True        # 기록은 주유소마다(u)·지역마다(r) 있어 지울 것이 없음
    elif spot['kind'] == 'region':
        if 'sigun' in p and p['sigun'] != spot['sigun']:
            new['sigun'], new['name'] = _area(user, p['sigun'], spot['id'])
            moved = True
    else:
        if 'lat' in p or 'lon' in p:
            new['lat'], new['lon'] = _point(p.get('lat'), p.get('lon'))
        if 'radius' in p:
            if p['radius'] not in RADII:
                raise FuelError('둘레를 다시 골라 주세요.')
            new['radius'] = p['radius']
        if p.get('icon') in ICONS:
            new['icon'] = p['icon']
        moved = new['radius'] != spot['radius'] or _meters(spot['lat'], spot['lon'], new['lat'], new['lon']) > MOVE_M
        if moved:
            new['sigun'] = None
    if 'name' in p and p['name'] != new['name']:        # 상호 그대로면 MAX_NAME보다 길어도 둠
        new['name'] = _name(p['name'])
    alert, prod, target = spot['alert'], spot['prod'], spot['target']
    if 'alert' in p:
        alert = int(p['alert'] is True)
        if alert:
            prod, target = _prod(p.get('prod')), _target(p.get('target'))
    # 정한 값이나 자리가 바뀌면 새로 알릴 수 있게
    same = not moved and (alert, prod, target) == (spot['alert'], spot['prod'], spot['target'])
    new.update(alert=alert, prod=prod, target=target, alerted=spot['alerted'] if same else None)
    with _db() as conn, conn:
        conn.execute("UPDATE fuel_spots SET name = :name, icon = :icon, lat = :lat, lon = :lon, radius = :radius, uni_id = :uni_id, sigun = :sigun, "
                     "alert = :alert, prod = :prod, target = :target, alerted = :alerted WHERE id = :id", new)
        if moved and spot['kind'] == 'place':
            conn.execute("DELETE FROM fuel_history WHERE scope = ?", (_scope(spot),))      # 예전 자리의 최저가와 섞이지 않게
    return overview(user)


def arrange(user, ids):
    """순서 바꾸기. ids는 이 사람의 자주 가는 곳 모두"""
    if not isinstance(ids, list) or not all(type(i) is int for i in ids) or sorted(ids) != sorted(s['id'] for s in spots(user['id'])):
        raise FuelError('자주 가는 곳이 바뀌었어요. 화면을 새로 열어 주세요.')
    with _db() as conn, conn:
        conn.executemany("UPDATE fuel_spots SET pos = ? WHERE id = ? AND user_id = ?", [(n, i, user['id']) for n, i in enumerate(ids, 1)])
    return {'order': ids}


def _region(near):
    """가장 가까운 주유소의 시군구 코드 (평균과 견줄 지역)"""
    first = sorted(near, key=lambda s: s['dist'] or 0)[:1]
    _fill(first, 1)
    return first[0]['sigun'] if first else None


def _now_price(spot, prod):
    """자주 가는 곳의 지금 값: {price, station, dist, at, error}"""
    try:
        if spot['kind'] == 'station':
            s, at = detail(spot['uni_id'])
            price = s['prices'].get(prod)
            return {'price': price, 'station': s['name'], 'brand': s['brand'], 'addr': s['addr'], 'at': at,
                    'error': None if price else f'{PRODS[prod]}는 팔지 않거나 값이 없어요.'}
        if spot['kind'] == 'region':
            near, at = cheapest(spot['sigun'], prod)
            if not near:
                return {'price': None, 'at': at, 'error': _empty_reason(f"이 지역에는 {PRODS[prod]} 값이 없어요.")}
            best = near[0]
            return {'price': best['price'], 'station': best['name'], 'brand': best['brand'], 'addr': best['addr'], 'uni_id': best['id'], 'at': at, 'error': None}
        near, at = around(spot['lat'], spot['lon'], spot['radius'], prod)
        if not near:
            return {'price': None, 'at': at, 'error': _empty_reason(f"둘레에 {PRODS[prod]} 값이 없어요.")}
        if not spot['sigun']:
            spot['sigun'] = _region(near)
            if spot['sigun']:
                with _db() as conn, conn:
                    # 받는 사이 위치를 고쳤으면 건드리지 않음
                    conn.execute("UPDATE fuel_spots SET sigun = ? WHERE id = ? AND lat = ? AND lon = ?", (spot['sigun'], spot['id'], spot['lat'], spot['lon']))
        best = near[0]
        _remember([(_scope(spot), prod, best['price'], best['id'])], at)
        return {'price': best['price'], 'station': best['name'], 'dist': best['dist'], 'uni_id': best['id'], 'at': at, 'error': None}
    except FuelError as e:
        return {'price': None, 'error': str(e)}


def _pref(user_id):
    return _prod((user_prefs.get(user_id, [PREF_KEY]).get(PREF_KEY) or {}).get('prod'))


def overview(user, prod=None):
    """화면 처음: 자주 가는 곳마다 지금 값·어제와의 차이·작은 선. prod를 주면 그 기름을 이 사람의 기본으로 기억함"""
    saved = _pref(user['id'])
    if prod is not None and _prod(prod) != saved:
        saved = _prod(prod)
        user_prefs.put(user['id'], PREF_KEY, {'prod': saved})
    prod, out = saved, []
    if configured():
        since = (date.today() - timedelta(days=SPARK_DAYS)).isoformat()
        for s in spots(user['id']):
            now = _now_price(s, prod)
            with _db() as conn:
                row = {**{k: s[k] for k in ('id', 'kind', 'name', 'icon', 'lat', 'lon', 'radius', 'uni_id', 'sigun', 'alert', 'target')}, 'alert_prod': s['prod'],
                       **{k: now.get(k) for k in ('price', 'station', 'brand', 'addr', 'dist', 'at', 'error')}}
                row['diff'], row['diff_day'] = _diff(conn, _scope(s), prod, now['price'])
                row['spark'] = [p for _, p, _ in _points(conn, _scope(s), prod, since)]
            out.append(row)
    return {'configured': configured(), 'key_ok': key_ok(), 'prod': prod, 'prods': PRODS, 'spots': out, 'max': MAX_SPOTS, 'channel': _channel(user)}


def look(user, p):
    """지도와 순위: {spot} 자주 가는 곳, {sigun} 지역 전체, {lat, lon, radius} 지금 여기"""
    prod, center, radius = _prod(p.get('prod')), None, None
    s = _spot(user, p['spot']) if p.get('spot') is not None else None
    if p.get('sigun') or (s and s['kind'] == 'region'):
        sigun, title = (s['sigun'], s['name']) if s else (str(p['sigun']), '')
        if not re.fullmatch(AREA, sigun):
            raise FuelError('지역을 다시 골라 주세요.')
        found, at = cheapest(sigun, prod)
    else:
        if s:
            (lat, lon), sigun = _point(s['lat'], s['lon']), s['sigun']
            radius, title = s['radius'] or 3000, s['name']
        else:
            lat, lon = _point(p.get('lat'), p.get('lon'))
            radius, sigun, title = p.get('radius') if p.get('radius') in RADII else 3000, None, ''
        center = [lat, lon]
        found, at = around(lat, lon, radius, prod)
        _fill(found)
        sigun = sigun or _region(found)
    return {'stations': found, 'at': at, 'avg': average(sigun, prod), 'center': center, 'radius': radius, 'title': title, 'prod': prod,
            'empty': None if found else _empty_reason(f'여기에는 {PRODS[prod]} 값이 있는 주유소가 없어요.')}


# ==========================================
# 정한 시각에 받아 기록하고 알림
# ==========================================
def _channel(user):
    """알림이 갈 곳: 'push' YeYe홈 앱, 'telegram' 원래 관리자의 텔레그램, 없으면 None"""
    if user_push.ready(user['id']):
        return 'push'
    if user.get('owner'):
        try:
            from notifier import _configured
            return 'telegram' if _configured() else None
        except Exception:
            return None
    return None


def _url():
    base = re.sub(r'/[^/]*\.html?$', '', (DDNS_URL or '').strip().split('#')[0].split('?')[0]).rstrip('/')
    return f'{base}/fuel/' if base.startswith(('http://', 'https://')) else ''


def _send(user, text, key=''):
    channel = _channel(user)
    if channel == 'push':
        return bool(user_push.send(user['id'], text, 'fuel', key=key, label='주유비 알림'))
    if channel == 'telegram':
        from notifier import _send_html
        base = {'parse_mode': 'HTML'}
        if _url():
            base['reply_markup'] = {'inline_keyboard': [[{'text': '⛽ 주유비 보기', 'url': _url()}]]}
        return bool(_send_html(base, text, '주유비 알림'))
    return False


def distance_text(m):
    return f'{m}m' if m < 1000 else f'{m / 1000:.1f}km'


def _day_word(day):
    if day == (date.today() - timedelta(days=1)).isoformat():
        return '어제'
    return f'{int(day[5:7])}/{int(day[8:])}'


def build_alert(spot, now, diff, day):
    e = html.escape
    who = f"{e(spot['name'])} 둘레" if spot['kind'] == 'place' else e(spot['name'])
    parts = [e(now['station'])] if spot['kind'] != 'station' else []
    if now.get('dist'):
        parts.append(distance_text(now['dist']))
    if diff:
        parts.append(f"{_day_word(day)}보다 {abs(diff):,}원 {'내렸어요' if diff < 0 else '올랐어요'}")
    lines = [f"⛽ <b>{who} {PRODS[spot['prod']]}가 {now['price']:,}원이에요</b>"]
    if parts:
        lines.append(' · '.join(parts))
    lines.append(f"정한 값 {spot['target']:,}원보다 싸요")
    return '\n'.join(lines)


def _members():
    """'주유비' 기능이 있는 허락받은 회원 {id: {id, owner}}"""
    import accounts
    with _db() as conn:
        return {r['id']: {'id': r['id'], 'owner': bool(r['is_admin'])} for r in conn.execute(
            f"SELECT u.id, u.is_admin FROM ledger_users u WHERE u.status = 'approved' AND {accounts.has_feature_sql('u', 'fuel')}")}


def refresh(send=None):
    """모든 회원의 자주 가는 곳을 받아 기록하고, 정한 값보다 싸진 곳을 알림. 보낸 글 목록"""
    send, sent, members = send or _send, [], _members()
    _mode.auto = True
    try:
        for user in members.values():
            mine = _pref(user['id'])
            for s in spots(user['id']):
                for prod in dict.fromkeys([mine] + ([s['prod']] if s['alert'] else [])):
                    now = _now_price(s, prod)
                    average(s['sigun'], prod)
                    if not s['alert'] or prod != s['prod'] or not now['price']:
                        continue
                    cheap = now['price'] < s['target']
                    alerted = s['alerted']
                    if cheap and alerted is None:
                        with _db() as conn:
                            text = build_alert(s, now, *_diff(conn, _scope(s), prod, now['price']))
                        if send(user, text, str(s['id'])):
                            sent.append(text)
                            alerted = now['price']
                    elif not cheap:
                        alerted = None
                    if alerted != s['alerted']:
                        # 받는 사이 화면에서 정한 값을 바꿨으면 건드리지 않음
                        with _db() as conn, conn:
                            conn.execute("UPDATE fuel_spots SET alerted = ? WHERE id = ? AND target = ? AND prod = ?", (alerted, s['id'], s['target'], s['prod']))
    finally:
        _mode.auto = False
    return sent


def _slot(now):
    """방금 지난 정한 시각 ('날짜 시:분'). SLOT_LATE분이 넘게 지났으면 None (서버가 밤에 켜져도 밤에 알리지 않게)"""
    from_ = (now - timedelta(minutes=SLOT_LATE)).strftime('%Y-%m-%d %H:%M')
    past = [s for s in (f'{now.date().isoformat()} {t}' for t in SLOTS) if from_ <= s <= now.strftime('%Y-%m-%d %H:%M')]
    return past[-1] if past else None


def tick(now=None, send=None):
    """정한 시각이 지났으면 한 번"""
    slot = _slot(now or datetime.now())
    if not configured() or not slot:
        return None
    with _db() as conn:
        last = _get_meta(conn, 'fuel_slot') or ''
    if last >= slot:
        return None
    with _db() as conn, conn:
        _set_meta(conn, 'fuel_slot', slot)
    if last[:10] != slot[:10]:
        prune()
    return refresh(send)


def prune():
    """오래된 기록·받아 둔 답·지도 그림 지우기 (하루 한 번). 지울 것을 먼저 찾아 짧게 지움"""
    day, old = (date.today() - timedelta(days=KEEP_DAYS)).isoformat(), time.time() - 40 * 86400
    with _db() as conn:
        gone = [(r[0],) for r in conn.execute("SELECT rowid FROM fuel_history WHERE day < ? LIMIT 5000", (day,))]
        keys = [(r[0],) for r in conn.execute("SELECT key FROM fuel_cache WHERE tried < ?", (old,))]
        if gone or keys:
            with conn:
                conn.executemany("DELETE FROM fuel_history WHERE rowid = ?", gone)
                conn.executemany("DELETE FROM fuel_cache WHERE key = ?", keys)
    for folder, _, files in os.walk(TILE_DIR):
        for f in files:
            path = os.path.join(folder, f)
            try:
                if os.path.getmtime(path) < time.time() - 2 * TILE_DAYS * 86400:
                    os.remove(path)
            except OSError:
                pass


def _run():
    while True:
        time.sleep(60)
        try:
            for text in tick() or []:
                log_msg(f"[주유비] 알림: {re.sub('<[^>]+>', '', text.splitlines()[0])}")
        except Exception as e:
            log_msg(f'[주유비] 확인 실패: {short_err(e)}', 'WARN')


def start():
    if not configured():
        log_msg('[주유비] 인증키(OPINET_API_KEY)가 없어 유가 확인을 끔')
        return
    threading.Thread(target=_run, daemon=True).start()
    log_msg(f"[주유비] 시작 (날마다 {', '.join(SLOTS)}에 기록)")


# ==========================================
# 지도 그림 (OpenStreetMap)
# ==========================================
TILE_URL = 'https://tile.openstreetmap.org/{}/{}/{}.png'
TILE_DIR = os.path.join(OUTPUT_DIR, 'fuel_tiles')
TILE_DAYS = 30
TILE_ZOOM = (6, 17)
_tile_gate = threading.BoundedSemaphore(4)


def tile(z, x, y):
    """지도 그림 한 장(PNG). 우리나라 둘레만. 받아 둔 것이 있으면 그것, 없으면 받아 둠. 못 받으면 None"""
    n = 2 ** z
    if not TILE_ZOOM[0] <= z <= TILE_ZOOM[1] or not (0 <= x < n and 0 <= y < n):
        return None
    west, east = x / n * 360 - 180, (x + 1) / n * 360 - 180
    north, south = (math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * v / n)))) for v in (y, y + 1))
    if east < 122 or west > 134 or north < 31 or south > 41:
        return None
    path = os.path.join(TILE_DIR, str(z), str(x), f'{y}.png')
    try:
        fresh = time.time() - os.path.getmtime(path) < TILE_DAYS * 86400
    except OSError:
        fresh = None
    if not fresh:
        try:
            with _tile_gate:
                res = requests.get(TILE_URL.format(z, x, y), timeout=8, headers={'User-Agent': 'HomeFuelMap/1.0'})
            if res.status_code == 200 and res.content[:4] == b'\x89PNG':
                os.makedirs(os.path.dirname(path), exist_ok=True)
                part = f'{path}.{threading.get_ident()}.part'
                with open(part, 'wb') as f:
                    f.write(res.content)
                os.replace(part, path)
                return res.content
        except (requests.RequestException, OSError) as e:
            log_msg(f'[주유비] 지도 그림을 받지 못함: {type(e).__name__}', 'DEBUG')
    if fresh is None:
        return None
    try:
        with open(path, 'rb') as f:
            return f.read()
    except OSError:
        return None
