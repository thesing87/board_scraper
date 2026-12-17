"""충전기 빈자리 알림 (ev_charger): 공공데이터 API를 가짜로 두고 확인
- 찾기: 이름·주소 낱말로 거름, 충전소별로 묶음 · 등록: 처음 상태만 기억하고 알림 없음, 같은 충전기 두 번·5대 넘게는 거절
- 3 → 2 (충전중 → 충전대기)면 알림 켠 충전기만 '비었어요' · 충전 완료 후 꽂혀 있는(3 유지) 동안은 알림 없음
- 3 → 1(통신이상) → 2 도 비었어요 · 통신이상은 한 번 알림 · '한 번만'이면 알린 뒤 저절로 꺼짐
- 알림 끈 충전기는 10분마다만, 켠 충전기는 2분마다 · 잇달아 못 받으면 5번째에 한 번 · 강원·전북 새 코드로 없으면 예전 코드로"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import tempfile
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', EV_CHARGER_API_KEY='test-key',
                  DDNS_URL='https://example.test')
import storage, ev_charger

storage.init_db()

# 가짜 API: 시군구 코드 → 충전기 목록
REGION = {
    '11680': [
        {'statId': 'ME000001', 'chgerId': '01', 'statNm': '역삼 이마트 충전소', 'addr': '서울 강남구 역삼동 1', 'chgerType': '04', 'output': '100', 'stat': '3', 'nowTsdt': '20261217100000', 'busiNm': '이브이시스', 'busiCall': '1577-1556', 'location': '지하 1층', 'useTime': '10:00 ~ 22:00', 'limitYn': 'Y', 'limitDetail': '고객 전용'},
        {'statId': 'ME000001', 'chgerId': '02', 'statNm': '역삼 이마트 충전소', 'addr': '서울 강남구 역삼동 1', 'chgerType': '04', 'output': '100', 'stat': '2', 'busiNm': '이브이시스', 'busiCall': '1577-1556', 'location': '지하 1층', 'useTime': '10:00 ~ 22:00', 'limitYn': 'Y', 'limitDetail': '고객 전용'},
        {'statId': 'ME000002', 'chgerId': '01', 'statNm': '삼성 공영주차장', 'addr': '서울 강남구 삼성동 9', 'chgerType': '02', 'output': '7', 'stat': '2'},
    ],
    '42110': [{'statId': 'GW000001', 'chgerId': '01', 'statNm': '춘천시청', 'addr': '강원 춘천시', 'chgerType': '04', 'output': '50', 'stat': '2'}],
}
calls = []
fail = {'on': False}

class Res:
    def __init__(self, data, status=200):
        self.status_code, self._data, self.text = status, data, ''
    def json(self):
        return self._data

def get(url, params, timeout):
    calls.append(params)
    if fail['on']:
        return Res(None, 500)
    items = [dict(i) for i in REGION.get(params['zscode'], [])]
    if params.get('statId'):
        items = [i for i in items if i['statId'] == params['statId']]
    return Res({'resultCode': '00', 'totalCount': len(items), 'items': {'item': items}})

def set_stat(stat_id, chger_id, stat):
    for i in REGION['11680']:
        if i['statId'] == stat_id and i['chgerId'] == chger_id:
            i['stat'] = stat

sent = []
send = lambda text: sent.append(text) or True
import time
T = [time.time()]   # 등록할 때 지금 시각으로 '확인함'을 남기므로 같은 시계에서 시작
def tick(advance=120):
    T[0] += advance
    before = len(sent)
    ev_charger.tick(now_ts=T[0], send=send, get=get)
    return sent[before:]

# ---- 찾기
st = ev_charger.find('11680', '이마트 역삼', get=get)
assert [s['stat_id'] for s in st] == ['ME000001'] and [c['chger_id'] for c in st[0]['chargers']] == ['01', '02'], st
assert st[0]['chargers'][0]['type'] == 'DC콤보'
assert (st[0]['busi'], st[0]['busi_call'], st[0]['location'], st[0]['use_time'], st[0]['limit']) == ('이브이시스', '1577-1556', '지하 1층', '10:00 ~ 22:00', '고객 전용'), st[0]
assert ev_charger.find('11680', '공영', get=get)[0]['busi'] == '' and ev_charger.find('11680', '공영', get=get)[0]['limit'] == ''
assert ev_charger.find('11680', '공영', get=get)[0]['name'] == '삼성 공영주차장'
for bad in (('1168', '이마트'), ('11680', '이')):
    try:
        ev_charger.find(*bad, get=get); raise AssertionError(bad)
    except ev_charger.ChargerError:
        pass
# 강원(51)은 API가 예전 코드(42)를 쓰면 한 번 더
assert ev_charger.find('51110', '춘천', get=get)[0]['stat_id'] == 'GW000001'
print('찾기 OK')

# ---- 등록
ov = ev_charger.add('ME000001', '1', '11680', get=get)
w = ov['watches'][0]
assert w['busi'] == '이브이시스' and w['code'] == 'ME000001-01' and w['location'] == '지하 1층'
assert w['id'] == 'ME000001-01' and w['stat'] == '3' and w['on'] is False and w['once'] is True and w['name'] == '역삼 이마트 충전소', w
for args in (('ME000001', '01', '11680'), ('ME000009', '01', '11680'), ('ME 1', '01', '11680')):
    try:
        ev_charger.add(*args, get=get); raise AssertionError(args)
    except ev_charger.ChargerError:
        pass
print('등록 OK')

# ---- 알림 꺼 두면 10분마다만 받고, 비어도 알리지 않음
calls.clear()
assert tick(120) == [] and not calls, '알림 끈 충전기는 2분 만에 다시 안 받음'
set_stat('ME000001', '01', '2')
assert tick(600) == [] and calls, '꺼 둔 충전기는 비어도 알림 없음'
assert ev_charger.overview()['watches'][0]['stat'] == '2'

# ---- 알림 켜고: 충전 → 충전 끝나도 꽂혀 있음(3 유지) → 뽑음(2)
set_stat('ME000001', '01', '3')
ev_charger.update('ME000001-01', {'on': True, 'once': False})
assert tick(1) == [], '켜자마자 받지만 3이라 알림 없음'
assert ev_charger.overview()['watches'][0]['stat'] == '3'
calls.clear()
assert tick(60) == [] and not calls, '2분이 안 됐으면 안 받음'
assert tick(120) == [] and calls, '충전 완료 후 꽂혀 있으면 알림 없음'
set_stat('ME000001', '01', '2')
out = tick(120)
assert len(out) == 1 and '비었어요' in out[0] and '역삼 이마트 충전소 01번' in out[0] and '📍 서울 강남구 역삼동 1 (지하 1층)' in out[0], out
assert '🏢 이브이시스 · ☎ 1577-1556 · ID ME000001-01' in out[0] and '🕘 이용 시간 10:00 ~ 22:00' in out[0] and '⛔ 고객 전용' in out[0], out
assert tick(120) == [], '계속 비어 있으면 다시 알리지 않음'
assert ev_charger.overview()['watches'][0]['freed_at']
print('빈자리 알림 OK')

# ---- 3 → 1(통신이상) → 2: 통신이상 한 번, 그다음 비었어요
set_stat('ME000001', '01', '3'); tick(120)
set_stat('ME000001', '01', '1')
out = tick(120)
assert len(out) == 1 and '통신이상' in out[0], out
assert tick(120) == []
set_stat('ME000001', '01', '2')
out = tick(120)
assert len(out) == 1 and '비었어요' in out[0], out
print('통신이상 사이 OK')

# ---- 한 번만: 알리고 나면 꺼짐
ev_charger.update('ME000001-01', {'once': True})
set_stat('ME000001', '01', '3'); tick(120)
set_stat('ME000001', '01', '2')
out = tick(120)
assert len(out) == 1 and '한 번만' in out[0], out
assert ev_charger.overview()['watches'][0]['on'] is False
set_stat('ME000001', '01', '3'); tick(600); set_stat('ME000001', '01', '2')
assert tick(600) == [], '꺼진 뒤에는 알림 없음'
print('한 번만 OK')

# ---- 못 받으면: 5번째에 한 번, 다시 받으면 오류 지움
ev_charger.update('ME000001-01', {'on': True})
fail['on'] = True
outs = [tick(120) for _ in range(7)]
assert [len(o) for o in outs] == [0, 0, 0, 0, 1, 0, 0], outs
assert ev_charger.overview()['watches'][0]['error']
fail['on'] = False
tick(120)
assert not ev_charger.overview()['watches'][0]['error']
print('연결 오류 OK')

# ---- 여러 충전기: 같은 시군구는 한 번에, 5대까지, 지우기·잘못된 설정
calls.clear()
ev_charger.add('ME000001', '02', '11680', get=get)
ev_charger.add('ME000002', '01', '11680', get=get)
ev_charger.update('ME000001-02', {'on': True}); ev_charger.update('ME000002-01', {'on': True})
calls.clear()
tick(120)
assert len(calls) == 1 and 'statId' not in calls[0], calls
for bad in ({'on': 'yes'}, {'color': True}, {}):
    try:
        ev_charger.update('ME000001-02', bad); raise AssertionError(bad)
    except ev_charger.ChargerError:
        pass
ov = ev_charger.remove('ME000002-01')
assert [w['id'] for w in ov['watches']] == ['ME000001-01', 'ME000001-02']
assert 'ME000002-01' not in ev_charger.states()
print('여러 충전기 OK')

# ---- 충전소 전체: 충전기를 모두 따로 보고 한 대라도 3 → 2면 알림 (몇 번·빈 대수), 한 번만이면 꺼짐
ev_charger.remove('ME000001-01'); ev_charger.remove('ME000001-02')
set_stat('ME000001', '01', '3'); set_stat('ME000001', '02', '2')
ov = ev_charger.add('ME000001', 'all', '11680', get=get)
w = ov['watches'][0]
assert w['id'] == 'ME000001-all' and w['kind'] == 'station' and (w['free'], w['busy'], w['total']) == (1, 1, 2) and w['stat'] == '2', w
assert w['type'] == 'DC콤보 2', w['type']
# 충전소 전체 안의 충전기 하나씩: 번호·상태·종류·출력·설치 위치·ID
rows = w['chargers']
assert [(r['chger_id'], r['stat'], r['type'], r['output'], r['location'], r['code']) for r in rows] == [
    ('01', '3', 'DC콤보', '100', '지하 1층', 'ME000001-01'), ('02', '2', 'DC콤보', '100', '지하 1층', 'ME000001-02')], rows
# 예전에 등록해 충전기별 정보(units)가 없어도 상태는 보이고, 다음 확인 때 채워짐
ws = ev_charger.watches(); ws[0].pop('units'); ev_charger._store(ev_charger.WATCH_KEY, ws)
assert [(r['chger_id'], r['type']) for r in ev_charger.overview()['watches'][0]['chargers']] == [('01', ''), ('02', '')]
tick(600)
assert ev_charger.overview()['watches'][0]['chargers'][1]['type'] == 'DC콤보'
try:
    ev_charger.add('ME000001', '', '11680', get=get); raise AssertionError('같은 충전소 전체 두 번')
except ev_charger.ChargerError:
    pass
ev_charger.add('ME000001', '01', '11680', get=get)   # 전체와 한 대는 따로 등록 가능
ev_charger.remove('ME000001-01')
ev_charger.update('ME000001-all', {'on': True, 'once': True})
set_stat('ME000001', '02', '3')
assert tick(1) == [], '모두 사용 중이 되어도 알림 없음'
assert ev_charger.overview()['watches'][0]['stat'] == '3'
set_stat('ME000001', '01', '1')
assert tick(120) == [], '충전소 전체는 통신이상 알림을 보내지 않음'
set_stat('ME000001', '01', '2')
out = tick(120)
assert len(out) == 1 and '01번' in out[0] and '1/2대' in out[0] and '한 번만' in out[0], out
assert '☎ 1577-1556 · ID ME000001\n' in out[0] and '이브이시스' in out[0] and '(지하 1층)' in out[0], out
assert ev_charger.overview()['watches'][0]['on'] is False
for bad in (('ME000001', 'x', '11680'), ('ME000009', 'all', '11680')):
    try:
        ev_charger.add(*bad, get=get); raise AssertionError(bad)
    except ev_charger.ChargerError:
        pass
print('충전소 전체 OK')

# ---- 예전에 등록해 업체 등이 없는 것은 다음 확인 때 채워짐
ws = ev_charger.watches()
for k in ev_charger.INFO_KEYS:
    ws[0].pop(k, None)
ev_charger._store(ev_charger.WATCH_KEY, ws)
assert ev_charger.overview()['watches'][0]['busi'] == ''
tick(600)
assert ev_charger.watches()[0]['busi'] == '이브이시스' and ev_charger.watches()[0]['use_time'] == '10:00 ~ 22:00'
print('부가 정보 채우기 OK')
# ---- 인증키가 없으면 아무것도 안 함
ev_charger.EV_CHARGER_API_KEY = ''
calls.clear()
assert ev_charger.tick(now_ts=T[0] + 10000, send=send, get=get) == [] and not calls
assert ev_charger.overview()['configured'] is False
print('모두 OK')
