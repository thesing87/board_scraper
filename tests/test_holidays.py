"""공휴일 (holidays.py): 공공데이터포털 특일 정보 응답 읽기, 해마다 통째로 바꿔 저장(받은 것이 없으면 그대로),
짧은 이름, 근무표 응답(duty.state)의 holidays — 그 달과 오늘부터 나흘"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import tempfile
from datetime import date
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', HOLIDAY_API_KEY='k', TELEGRAM_TOKEN='')
import storage, holidays, duty

storage.init_db()


def item(d, name, hol='Y'):
    return f'<item><dateKind>01</dateKind><dateName>{name}</dateName><isHoliday>{hol}</isHoliday><locdate>{d}</locdate><seq>1</seq></item>'


def resp(*items):
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><response><header><resultCode>00</resultCode>'
            f'<resultMsg>NORMAL SERVICE.</resultMsg></header><body><items>{"".join(items)}</items><totalCount>{len(items)}</totalCount></body></response>')


# ---- 응답 읽기: 쉬는 날(Y)만, 같은 날 둘이면 '·', 같은 이름이 두 번이면 한 번
got = holidays.parse(resp(item('20260924', '추석'), item('20260925', '추석'), item('20260302', '대체공휴일(삼일절)'),
                          item('20260715', '제헌절', 'N'), item('20270505', '어린이날'), item('20270505', '부처님오신날'),
                          item('20270505', '어린이날')))
assert got == {'2026-09-24': '추석', '2026-09-25': '추석', '2026-03-02': '대체공휴일(삼일절)', '2027-05-05': '어린이날·부처님오신날'}, got
assert holidays.parse(resp()) == {}
for bad in ('<OpenAPI_ServiceResponse><cmmMsgHeader><returnAuthMsg>SERVICE_KEY_IS_NOT_REGISTERED_ERROR</returnAuthMsg></cmmMsgHeader></OpenAPI_ServiceResponse>',
            '<response><header><resultCode>22</resultCode><resultMsg>LIMITED</resultMsg></header></response>', 'not xml'):
    try:
        holidays.parse(bad)
        raise AssertionError(bad)
    except holidays.HolidayApiError:
        pass

# ---- 짧은 이름
assert [holidays.short_name(n) for n in ('대체공휴일(삼일절)', '1월1일', '기독탄신일', '추석', '어린이날·부처님오신날')] == \
    ['대체휴일', '신정', '성탄절', '추석', '어린이날']

# ---- 저장: 그해를 통째로 바꿈, 받은 것이 없으면(아직 안 올라온 해) 그대로, 같으면 바뀐 것 없음
assert holidays.save_year(2026, {'2026-09-24': '추석', '2026-09-25': '추석', '2026-12-25': '기독탄신일'}) == 3
assert holidays.save_year(2026, {'2026-09-24': '추석', '2026-09-25': '추석', '2026-12-25': '기독탄신일'}) == 0
assert holidays.save_year(2027, {'2027-01-01': '1월1일'}) == 1
assert holidays.save_year(2026, {}) == 0 and len(holidays.between('2026-01-01', '2026-12-31')) == 3
# 임시공휴일이 새로 생기고 하나가 빠짐 → 그해만 바뀌고 다른 해는 그대로
assert holidays.save_year(2026, {'2026-09-24': '추석', '2026-09-25': '추석', '2026-12-25': '기독탄신일', '2026-12-28': '임시공휴일'}) == 1
assert holidays.save_year(2026, {'2026-09-24': '추석', '2026-12-25': '기독탄신일', '2026-12-28': '임시공휴일'}) == 1
assert holidays.between('2026-09-01', '2026-09-30') == {'2026-09-24': '추석'}
assert holidays.between('2026-12-25', '2027-01-01') == {'2026-12-25': '기독탄신일', '2026-12-28': '임시공휴일', '2027-01-01': '1월1일'}

# ---- 받기: 지난해·올해·내년, 그해 것만 (fetch를 바꿔 끼움)
calls = []
def fake_fetch(year):
    calls.append(year)
    return {2026: {'2026-03-01': '삼일절'}, 2027: {}, 2025: {'2025-10-06': '추석'}}[year]
real_fetch, holidays.fetch_year = holidays.fetch_year, fake_fetch
assert holidays.sync_once(date(2026, 5, 1)) > 0 and calls == [2025, 2026, 2027]
holidays.fetch_year = real_fetch
assert holidays.between('2026-01-01', '2026-12-31') == {'2026-03-01': '삼일절'}
assert holidays.between('2027-01-01', '2027-12-31') == {'2027-01-01': '1월1일'}   # 내년은 받은 것이 없어 그대로

# ---- 근무표 응답: 그 달 + 오늘부터 나흘 (다음 달로 넘어가는 날 포함), 이름과 짧은 이름
holidays.save_year(2026, {'2026-11-30': '가짜', '2026-12-01': '대체공휴일(가짜)', '2026-12-25': '기독탄신일'})
st = duty.state('2026-11', today=date(2026, 11, 29))
assert st['holidays'] == {'2026-11-30': {'name': '가짜', 'short': '가짜'}, '2026-12-01': {'name': '대체공휴일(가짜)', 'short': '대체휴일'}}, st['holidays']
st = duty.state('2026-12', today=date(2026, 11, 29))
assert set(st['holidays']) == {'2026-11-30', '2026-12-01', '2026-12-25'} and st['holidays']['2026-12-25']['short'] == '성탄절'
assert duty.state('2026-07', today=date(2026, 7, 1))['holidays'] == {}

# ---- 키가 없으면 시작하지 않음
holidays.HOLIDAY_API_KEY = ''
assert holidays.start() is False
print('OK')
