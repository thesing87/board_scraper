"""공휴일: 공공데이터포털 '한국천문연구원_특일 정보'(getRestDeInfo)에서 받아 DB(holidays 표)에 저장. 근무표 달력(duty.py)과
가계부 반복 결제의 '쉬는 날이면 다음 평일에'(ledger.py)가 읽음.

- 웹서버 안에서 하루에 한 번 지난해·올해·내년을 다시 받음 (임시공휴일이 새로 정해지면 따라옴)
- 화면은 DB만 읽으므로 API가 멈춰도 마지막으로 받은 것은 그대로. 아직 안 올라온 해는 비어 있음
- 인증키: .env의 HOLIDAY_API_KEY, 없으면 APT_API_KEY (공공데이터포털 키는 계정마다 하나라 같은 키로 됨. 특일 정보 활용 신청은 따로)
"""
import threading
import time
import xml.etree.ElementTree as ET
from datetime import date
from urllib.parse import unquote

import requests
from config import log_msg, short_err, HOLIDAY_API_KEY
from storage import _db, _now, _set_meta

API_URL = 'https://apis.data.go.kr/B090041/openapi/service/SpcdeInfoService/getRestDeInfo'
REQUEST_TIMEOUT = 20
SYNC_SECONDS = 24 * 3600
RETRY_SECONDS = 3600          # 실패하면 한 시간 뒤 다시
# 달력 칸에 쓰는 짧은 이름 (API 이름 그대로는 칸에 안 들어가거나 낯선 것)
SHORT = {'1월1일': '신정', '기독탄신일': '성탄절'}


class HolidayApiError(Exception):
    """API가 오류를 돌려줌 (인증키·활용 신청·한도 등)"""


def configured():
    return bool(HOLIDAY_API_KEY)


def _service_key():
    # 포털의 '인코딩된 키'를 넣어도 한 번 더 인코딩되지 않게 원래 값으로
    return unquote(HOLIDAY_API_KEY) if '%' in HOLIDAY_API_KEY else HOLIDAY_API_KEY


def parse(xml_text):
    """API 응답(XML)에서 쉬는 날 {'YYYY-MM-DD': 이름}. 같은 날 둘이면 '·'로 이음. 오류 응답이면 HolidayApiError"""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as e:
        raise HolidayApiError(f'응답을 읽을 수 없음: {short_err(e)}')
    if root.tag == 'OpenAPI_ServiceResponse':
        raise HolidayApiError(root.findtext('.//returnAuthMsg') or root.findtext('.//errMsg') or '알 수 없는 오류')
    code = (root.findtext('.//header/resultCode') or '').strip()
    if code not in ('00', '000'):
        raise HolidayApiError(f"{code} {(root.findtext('.//header/resultMsg') or '').strip()}")
    out = {}
    for item in root.iter('item'):
        if (item.findtext('isHoliday') or '').strip() != 'Y':
            continue
        d, name = (item.findtext('locdate') or '').strip(), (item.findtext('dateName') or '').strip()
        if len(d) != 8 or not d.isdigit() or not name:
            continue
        day = f'{d[:4]}-{d[4:6]}-{d[6:]}'
        if name not in out.get(day, '').split('·'):
            out[day] = f'{out[day]}·{name}' if day in out else name
    return out


def fetch_year(year):
    r = requests.get(API_URL, params={'ServiceKey': _service_key(), 'solYear': str(year), 'numOfRows': '100'}, timeout=REQUEST_TIMEOUT)
    r.raise_for_status()
    return {d: n for d, n in parse(r.text).items() if d.startswith(f'{year}-')}


def save_year(year, days):
    """그해 공휴일을 받은 것으로 바꿈. 받은 것이 없으면(아직 안 올라온 해) 있던 것을 그대로 둠. 바뀐 날 수를 돌려줌"""
    if not days:
        return 0
    with _db() as conn, conn:
        old = {r['day']: r['name'] for r in conn.execute("SELECT day, name FROM holidays WHERE day LIKE ?", (f'{year}-%',))}
        if old == days:
            return 0
        conn.execute("DELETE FROM holidays WHERE day LIKE ?", (f'{year}-%',))
        conn.executemany("INSERT INTO holidays(day, name) VALUES(?, ?)", sorted(days.items()))
        _set_meta(conn, f'holidays_synced_{year}', _now())
    return len(set(old.items()) ^ set(days.items()))


def sync_once(today=None):
    y = (today or date.today()).year
    changed = 0
    for year in (y - 1, y, y + 1):
        changed += save_year(year, fetch_year(year))
    return changed


def between(first, last):
    """first~last(포함, 'YYYY-MM-DD') 사이 공휴일 {날짜: 이름}"""
    with _db() as conn:
        return {d: n for d, n in since(conn, first).items() if d <= last}


def since(conn, first):
    """first('YYYY-MM-DD')부터 받아 둔 끝까지의 공휴일 {날짜: 이름} (이미 연 DB로)"""
    return {r['day']: r['name'] for r in conn.execute("SELECT day, name FROM holidays WHERE day >= ? ORDER BY day", (first,))}


def short_name(name):
    """달력 칸에 쓸 짧은 이름: '대체공휴일(삼일절)' → '대체휴일', '1월1일' → '신정'"""
    first = name.split('·')[0]
    if first.startswith('대체공휴일'):
        return '대체휴일'
    return SHORT.get(first, first)


def _run():
    while True:
        try:
            changed = sync_once()
            if changed:
                log_msg(f"[공휴일] 공휴일 {changed}건 바뀜")
            wait = SYNC_SECONDS
        except Exception as e:
            log_msg(f"[공휴일] 받기 실패: {short_err(e)}", "WARN")
            wait = RETRY_SECONDS
        time.sleep(wait)


def start():
    if not configured():
        log_msg("[공휴일] HOLIDAY_API_KEY·APT_API_KEY 미설정 - 공휴일 안 받음", "DEBUG")
        return False
    threading.Thread(target=_run, daemon=True, name='holidays').start()
    return True
