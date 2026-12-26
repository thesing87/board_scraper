"""주유비 (fuel.py): 좌표 변환, 하루 횟수·보관, 둘레·지역 순위, 자주 가는 곳, 변동 기록, 알림. 인터넷 없이 (fake_opinet)"""
import os, pathlib, sys, tempfile, time
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.stdout.reconfigure(encoding='utf-8')
import common
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', OPINET_API_KEY='')
from datetime import date, datetime, timedelta
import storage
storage.init_db()
import accounts, fuel, user_push
import fake_opinet as fake


def raises(fn, part):
    try:
        fn()
    except fuel.FuelError as e:
        assert part in str(e), e
        return str(e)
    raise AssertionError(f'오류가 나야 함: {part}')


def called(path=None):
    return [c for c in fake.calls if isinstance(c, tuple) and (path is None or c[0] == path)]


def age(seconds):
    """받아 둔 답을 그만큼 오래된 것으로"""
    with storage._db() as conn, conn:
        conn.execute("UPDATE fuel_cache SET at = at - ?, tried = tried - ?", (seconds, seconds))


def member(name, features=('fuel',)):
    common.member_login(login_id=name, features=list(features))
    with storage._db() as conn:
        return {'id': conn.execute("SELECT id FROM ledger_users WHERE login_id = ?", (name,)).fetchone()[0], 'owner': False}


# 좌표: 지도(OpenStreetMap)에 있는 실제 주유소 자리와 30m 안, 되돌리면 그대로
for x, y, lat, lon in [(314996.159, 544938.50758, 37.5027, 127.03629), (314681.8, 545833.6, 37.51073, 127.03264)]:
    assert fuel._meters(*fuel.from_katec(x, y), lat, lon) < 30
for lat in (33.2, 35.9, 38.5):
    for lon in (125.1, 128.0, 130.9):
        assert fuel._meters(lat, lon, *fuel.from_katec(*fuel.to_katec(lat, lon))) < .1
print('COORD OK')

# 키가 없으면 안내만, 부르지 않음
A = member('driver1')
assert not fuel.configured() and fuel.overview(A)['configured'] is False and fuel.tick() is None
raises(lambda: fuel.areas(), 'OPINET_API_KEY')

fake.install()
# 키가 틀리면 빈 목록만 옴 → 키를 보라고 함
fake.state['empty'] = True
raises(lambda: fuel.areas(), '인증키')
assert '인증키' in fuel.look(A, {'lat': 37.25, 'lon': 127.07, 'prod': 'B027'})['empty']
fake.reset()
with storage._db() as conn, conn:
    conn.execute("DELETE FROM fuel_cache")
print('KEY OK')

# 지역: 싼 순, 평균, 주소
assert [a['title'] for a in fuel.areas('02') + fuel.areas('01')] == ['경기 전체', '수원시 장안구', '수원시 영통구', '서울 전체', '서울 강남구']
assert fuel.areas()[1] == {'code': '02', 'name': '경기'} and fuel.areas('02')[2]['name'] == '수원시 영통구'
got = fuel.look(A, {'sigun': '0204', 'prod': 'B027'})
assert [s['price'] for s in got['stations']] == sorted(fake.BASE_PRICE['B027']) and got['center'] is None
assert got['avg'] == {'sigun': '0204', 'name': '수원시 영통구', 'price': 1648}
first = got['stations'][0]
assert (first['name'], first['brand'], first['addr']) == ('가나주유소', '알뜰', '경기 수원시 영통구 예시로 101 (예시동)'), first
raises(lambda: fuel.look(A, {'sigun': "02' OR", 'prod': 'B027'}), '지역')
raises(lambda: fuel.look(A, {'lat': 48.8, 'lon': 2.3}), '우리나라')

# 둘레: 거리, 반경 밖은 없음, 같은 것을 다시 보면 부르지 않음
got = fuel.look(A, {'lat': fake.HOME[0], 'lon': fake.HOME[1], 'radius': 1000, 'prod': 'B027'})
assert [s['name'] for s in got['stations']] == ['가나주유소', '파하주유소'] and abs(got['stations'][0]['dist'] - 716) < 5, got['stations']
n = len(called())
fuel.look(A, {'lat': fake.HOME[0], 'lon': fake.HOME[1], 'radius': 1000, 'prod': 'B027'})
assert len(called()) == n and fuel.calls_today() == n + 2     # 키가 틀렸을 때의 두 번
print('LOOK OK')

# 받지 못하면 마지막 값을 그대로, 조금 뒤에 다시. 오류 글에 키가 없음
age(4000)
fake.state['down'] = True
old = fuel.cheapest('0204', 'B027')
assert old[0][0]['price'] == 1589 and time.time() - old[1] > 3900
n = len(called())
fuel.cheapest('0204', 'B027')
assert len(called()) == n, '실패한 뒤 바로 또 부르지 않음'
assert 'test-key' not in raises(lambda: fuel.cheapest('0113', 'B027'), '연결하지 못했어요')
fake.state['down'] = False
age(700)
assert time.time() - fuel.cheapest('0204', 'B027')[1] < 5
# 하루 횟수를 다 쓰면 부르지 않음 (정한 시각의 몫은 남김)
with storage._db() as conn, conn:
    storage._set_meta(conn, 'fuel_calls', f'{date.today().isoformat()}:{fuel.PEOPLE_LIMIT}')
n = len(called())
raises(lambda: fuel.cheapest('0113', 'D047'), '횟수')
age(4000)
assert fuel.cheapest('0204', 'B027')[0] and len(called()) == n
fuel._mode.auto = True
fuel.cheapest('0204', 'B027')
fuel._mode.auto = False
assert len(called()) == n + 1
with storage._db() as conn, conn:
    storage._set_meta(conn, 'fuel_calls', '2020-01-01:290')
assert fuel.calls_today() == 0
print('LIMIT OK')

# 자주 가는 곳
place = {'kind': 'place', 'name': '집', 'icon': '🏠', 'lat': fake.HOME[0], 'lon': fake.HOME[1], 'radius': 3000, 'prod': 'B027'}
raises(lambda: fuel.add(A, {**place, 'name': '  '}), '이름')
raises(lambda: fuel.add(A, {**place, 'alert': True, 'target': '12'}), '300')
home = fuel.add(A, {**place, 'alert': True, 'target': '1,580'})
s = home['spots'][0]
assert home['added'] == s['id'] and (s['price'], s['station'], s['sigun'], s['target']) == (1589, '가나주유소', '0204', 1580), s
assert s['diff'] is None and s['spark'] == [1589]
fav = fuel.add(A, {'kind': 'station', 'uni_id': 'A0000003', 'prod': 'B027'})['spots'][1]
assert (fav['name'], fav['price'], fav['kind']) == ('다라셀프주유소', 1612, 'station')
raises(lambda: fuel.add(A, {'kind': 'station', 'uni_id': 'A0000003'}), '이미')
raises(lambda: fuel.add(A, {'kind': 'station', 'uni_id': 'ZZZZ9999'}), '찾지 못했어요')
assert [x['name'] for x in fuel.find('셀프')] == ['다라셀프주유소']
raises(lambda: fuel.find('가'), '두 글자')
raises(lambda: fuel.find(''), '두 글자')
# 지도 둘레에서 찾기: 띄어쓰기는 상관없음, 이름을 비우면 모두 가까운 순, 상호의 (주)는 뺌
at = dict(prod='B027', lat=fake.HOME[0], lon=fake.HOME[1])
assert [x['name'] for x in fuel.find('다라 셀프', **at)] == ['다라셀프주유소']
near = fuel.find('', **at)
assert len(near) == 7 and [x['dist'] for x in near] == sorted(x['dist'] for x in near) and '자차주유소' in [x['name'] for x in near], near
# 먼 곳을 보고 있으면 둘레에는 없어도 전에 본 곳은 이름으로 나옴, 이름이 없으면 빈 목록
far = dict(at, lat=35.1, lon=129.0)
assert fuel.find('', **far) == [] and [x['name'] for x in fuel.find('자차', **far)] == ['자차주유소'] and fuel.find('자차', **far)[0]['dist'] > 200000
# 오피넷이 안 되면 전에 본 곳만, 그것도 없으면 오류
fake.state['down'] = True
assert [x['name'] for x in fuel.find('자차', 'D047', 36.0, 128.0)] == ['자차주유소']
raises(lambda: fuel.find('없는이름', 'D047', 36.0, 128.0), '연결하지 못했어요')
fake.state['down'] = False
# 남의 것은 보이지도, 고치지도 못함
B = member('driver2')
assert fuel.overview(B)['spots'] == []
for fn in (lambda: fuel.remove(B, s['id']), lambda: fuel.update(B, s['id'], {'name': 'x'}), lambda: fuel.history(B, 'B027', 30, s['id']), lambda: fuel.look(B, {'spot': s['id']})):
    raises(fn, '없는 곳')
for i in range(fuel.MAX_SPOTS - 2):
    fuel.add(A, {**place, 'name': f'곳{i}'})
raises(lambda: fuel.add(A, place), '8개')
raises(lambda: fuel.add(A, {'kind': 'region', 'sigun': '0204'}), '8개')
for x in fuel.spots(A['id'])[2:]:
    fuel.remove(A, x['id'])
# 고치기: 준 것만 바뀜. 가까이 옮긴 것은 기록을 이어 가고, 멀리 옮기거나 둘레를 바꾸면 그곳의 기록은 오늘부터
def seen(spot_id):
    with storage._db() as conn:
        return [r[0] for r in conn.execute("SELECT day FROM fuel_history WHERE scope = ? ORDER BY day", (f's{spot_id}',))]


yesterday, now = (date.today() - timedelta(days=1)).isoformat(), date.today().isoformat()
def past():
    with storage._db() as conn, conn:
        conn.execute("INSERT OR REPLACE INTO fuel_history VALUES(?, 'B027', ?, 1500, NULL)", (f"s{s['id']}", yesterday))
        conn.execute("UPDATE fuel_spots SET alerted = 1500 WHERE id = ?", (s['id'],))


past()
got = fuel.update(A, s['id'], {'name': '우리집', 'icon': '📍', 'lat': fake.HOME[0] + .0005, 'lon': fake.HOME[1], 'radius': 3000})['spots'][0]
assert (got['name'], got['icon'], got['lat'], got['alert'], got['target']) == ('우리집', '📍', round(fake.HOME[0] + .0005, 5), 1, 1580), got
assert seen(s['id']) == [yesterday, now] and got['diff'] is not None and fuel.spots(A['id'])[0]['alerted'] == 1500, '55m는 같은 곳'
got = fuel.update(A, s['id'], {'radius': 1000})['spots'][0]
assert got['radius'] == 1000 and seen(s['id']) == [now] and got['diff'] is None and fuel.spots(A['id'])[0]['alerted'] is None, '둘레가 바뀜'
past()
far_lat, far_lon = fuel.from_katec(*fake.place('A0000005'))
got = fuel.update(A, s['id'], {'lat': far_lat, 'lon': far_lon})['spots'][0]
assert (got['station'], got['price'], got['sigun']) == ('자차주유소', 1635, '0204') and seen(s['id']) == [now], got
for bad, word in (({'radius': 2000}, '둘레'), ({'lat': 48.8, 'lon': 2.3}, '우리나라'), ({'lat': 37.2}, '우리나라'), ({'name': ' '}, '이름')):
    raises(lambda: fuel.update(A, s['id'], bad), word)
assert fuel.update(A, s['id'], {'uni_id': 'A0000002', 'kind': 'station'})['spots'][0]['kind'] == 'place', '둘레로 등록한 곳은 주유소로 바뀌지 않음'
fuel.update(A, s['id'], {'name': '집', 'icon': '🏠', 'lat': fake.HOME[0], 'lon': fake.HOME[1], 'radius': 3000})
# 단골을 다른 주유소로: 이름을 주지 않으면 그 주유소 이름, 주면 그 이름. 이미 있는 곳으로는 안 됨. 주유소마다의 기록은 남음
got = fuel.update(A, fav['id'], {'uni_id': 'A0000004'})['spots'][1]
assert (got['name'], got['uni_id'], got['price'], got['brand']) == ('사아주유소', 'A0000004', 1619, 'SK'), got
got = fuel.update(A, fav['id'], {'uni_id': 'A0000002', 'name': '회사 앞', 'lat': 33.5, 'radius': 9})['spots'][1]
assert (got['name'], got['station'], got['radius']) == ('회사 앞', '마바주유소', None) and got['lat'] > 37, got
other = fuel.add(A, {'kind': 'station', 'uni_id': 'A0000003', 'prod': 'B027'})['added']
raises(lambda: fuel.update(A, fav['id'], {'uni_id': 'A0000003'}), '이미')
raises(lambda: fuel.update(A, fav['id'], {'uni_id': '??'}), '다시 골라')
with storage._db() as conn:
    assert conn.execute("SELECT COUNT(DISTINCT scope) FROM fuel_history WHERE scope IN ('uA0000003', 'uA0000004')").fetchone()[0] == 2
# 순서: 바꾼 대로 나오고, 새로 등록한 곳은 맨 뒤. 모자라거나 남의 것이 섞이면 안 됨
ids = [other, s['id'], fav['id']]
assert fuel.arrange(A, ids) == {'order': ids} and [x['id'] for x in fuel.overview(A)['spots']] == ids
last = fuel.add(A, {**place, 'name': '끝'})['added']
assert [x['id'] for x in fuel.spots(A['id'])] == [*ids, last]
for bad in (ids, [*ids, ids[0]], [*ids, last, 999], [*ids, str(last)], [*ids[1:], last, True], None, 'x'):
    raises(lambda: fuel.arrange(A, bad), '새로 열어')
raises(lambda: fuel.arrange(B, [*ids, last]), '새로 열어')
fuel.remove(A, last); fuel.remove(A, other)
fuel.arrange(A, [s['id'], fav['id']])
fuel.update(A, fav['id'], {'uni_id': 'A0000003', 'name': '다라셀프주유소'})
print('EDIT OK')

# 지역 등록: 그 시군구의 최저가. 순위·기록은 그 지역 것이고, 같은 지역은 한 번만
region = fuel.add(A, {'kind': 'region', 'sigun': '0204', 'prod': 'B027'})
rid, got = region['added'], region['spots'][-1]
assert (got['kind'], got['name'], got['icon'], got['price'], got['station'], got['addr'], got['spark']) == \
       ('region', '수원시 영통구', '🗺️', 1589, '가나주유소', '경기 수원시 영통구 예시로 101 (예시동)', [1589]), got
raises(lambda: fuel.add(A, {'kind': 'region', 'sigun': '0204'}), '이미 등록한 지역')
for bad in ('0299', '9901', '99', '2', '020',  '', None, "02' OR", 204, ['0204']):
    raises(lambda: fuel.add(A, {'kind': 'region', 'sigun': bad}), '지역')
seen_by = fuel.look(A, {'spot': rid, 'prod': 'B027'})
assert (seen_by['center'], seen_by['title'], len(seen_by['stations']), seen_by['avg']['price']) == (None, '수원시 영통구', 7, 1648)
raises(lambda: fuel.look(B, {'spot': rid}), '없는 곳')
with storage._db() as conn, conn:
    conn.execute("INSERT INTO fuel_history VALUES('r0204', 'B027', ?, 1601, 'A0000002')", (yesterday,))
h = fuel.history(A, 'B027', 30, rid)
assert [(p['price'], p['name']) for p in h['points']] == [(1601, '마바주유소'), (1589, '가나주유소')] and h['avg_name'] == '수원시 영통구', h
assert fuel.overview(A)['spots'][-1]['diff'] == -12
# 알림: 지역 이름과 주유소 이름
fuel.update(A, rid, {'alert': True, 'prod': 'B027', 'target': 1590})
told = []
assert len(fuel.refresh(lambda u, text, key: told.append(text) or True)) == 1
assert user_push.plain(told[0])[0] == '⛽ 수원시 영통구 휘발유가 1,589원이에요' and '가나주유소' in user_push.plain(told[0])[1], told
assert next(x for x in fuel.spots(A['id']) if x['id'] == rid)['alerted'] == 1589
# 다른 지역으로: 이름도 따라 바뀌고(주면 그 이름), 새로 알릴 수 있게. 예전 지역의 기록은 남음
got = fuel.update(A, rid, {'sigun': '0113'})['spots'][-1]
assert (got['name'], got['price'], got['station'], got['diff']) == ('서울 강남구', 1604, '마바주유소', None), got
assert next(x for x in fuel.spots(A['id']) if x['id'] == rid)['alerted'] is None
second = fuel.add(A, {'kind': 'region', 'sigun': '0204'})['added']
raises(lambda: fuel.update(A, rid, {'sigun': '0204'}), '이미 등록한 지역')
raises(lambda: fuel.update(A, rid, {'sigun': '0299'}), '지역')
assert fuel.update(A, rid, {'sigun': '0113', 'name': '회사 동네', 'lat': 37.5, 'uni_id': 'A0000001'})['spots'][-2]['name'] == '회사 동네'
assert fuel.overview(A, 'K015')['spots'][-1]['error'] == '이 지역에는 LPG 값이 없어요.'
fuel.overview(A, 'B027')
fuel.remove(A, second); fuel.remove(A, rid)
with storage._db() as conn:
    assert conn.execute("SELECT COUNT(*) FROM fuel_history WHERE scope = 'r0204' AND prod = 'B027'").fetchone()[0] == 2
# 시도 전체: 코드가 두 자리. 최저가·평균·기록이 모두 그 시도 것이고, 그 안의 시군구와 따로 등록됨
got = fuel.look(A, {'sigun': '02', 'prod': 'B027'})
assert len(got['stations']) == 7 and got['avg'] == {'sigun': '02', 'name': '경기', 'price': 1668} and got['center'] is None, got['avg']
sido = fuel.add(A, {'kind': 'region', 'sigun': '02', 'prod': 'B027'})['added']
both = fuel.add(A, {'kind': 'region', 'sigun': '0204', 'prod': 'B027'})
assert [(x['name'], x['sigun'], x['price']) for x in both['spots'][-2:]] == [('경기 전체', '02', 1589), ('수원시 영통구', '0204', 1589)]
raises(lambda: fuel.add(A, {'kind': 'region', 'sigun': '02'}), '이미 등록한 지역')
h = fuel.history(A, 'B027', 30, sido)
assert [p['price'] for p in h['points']] == [1589] and h['avg_name'] == '경기' and [p['price'] for p in h['avg']] == [1668], h
assert fuel.history(A, 'B027', 30, None, '02')['points'][0]['price'] == 1668
assert fuel.update(A, sido, {'sigun': '01'})['spots'][-2]['name'] == '서울 전체'
fuel.remove(A, sido); fuel.remove(A, both['added'])
print('REGION OK')
# 고른 기름을 기억함
assert fuel.overview(A, 'D047')['spots'][0]['price'] == 1489 and fuel.overview(A)['prod'] == 'D047'
lpg = fuel.overview(A, 'K015')['spots']
assert lpg[0]['price'] is None and 'LPG' in lpg[0]['error'] and 'LPG' in lpg[1]['error']
fuel.overview(A, 'B027')
print('SPOTS OK')

# 변동 기록: 지난 값을 넣고 그날들이 나오는지, 기간 앞의 마지막 값이 첫 점이 됨
today = date.today()
ago = lambda n: (today - timedelta(days=n)).isoformat()
with storage._db() as conn, conn:
    for n, price, uid in [(45, 1640, 'A0000002'), (20, 1601, 'A0000002'), (1, 1593, 'A0000001')]:
        conn.execute("INSERT INTO fuel_history VALUES(?, 'B027', ?, ?, ?)", (f"s{s['id']}", ago(n), price, uid))
    conn.execute("INSERT INTO fuel_history VALUES('g0204', 'B027', ?, 1660, NULL)", (ago(10),))
h = fuel.history(A, 'B027', 30, s['id'])
assert [(p['day'], p['price']) for p in h['points']] == [(ago(30), 1640), (ago(20), 1601), (ago(1), 1593), (ago(0), 1589)], h['points']
assert h['points'][-1]['name'] == '가나주유소' and h['first'] == ago(45) and [p['price'] for p in h['avg']] == [1660, 1648] and h['avg_name'] == '수원시 영통구'
assert len(fuel.history(A, 'B027', 7, s['id'])['points']) == 3 and fuel.history(A, 'B027', '12', s['id'])['days'] == 30
row = fuel.overview(A)['spots'][0]
assert (row['diff'], row['diff_day'], row['spark']) == (-4, ago(1), [1640, 1601, 1593, 1589]), row
print('HISTORY OK')

# 알림: 정한 값보다 싸지면 한 번, 다시 비싸졌다 싸지면 또. 정한 시각에만
sent = []
send = lambda user, text, key: sent.append((user['id'], text)) or True
at = lambda t: datetime.fromisoformat(f'{ago(0)} {t}')
assert fuel._slot(at('09:19')) is None and fuel._slot(at('09:20')) == f'{ago(0)} 09:20' and fuel._slot(at('23:10')) is None
assert fuel.tick(at('09:20'), send) == [] and fuel.tick(at('09:40'), send) is None, '아직 비쌈 / 같은 시각은 한 번만'
fake.PRICE['A0000001', 'B027'] = 1575
age(1300)
got = fuel.tick(at('12:21'), send)
assert len(got) == 1 and sent[0][0] == A['id'], got
title, body = user_push.plain(got[0])
assert title == '⛽ 집 둘레 휘발유가 1,575원이에요' and '가나주유소' in body and '어제보다 18원 내렸어요' in body and '1,580원보다 싸요' in body, (title, body)
age(1300)
assert fuel.tick(at('16:21'), send) == []
fake.PRICE['A0000001', 'B027'] = 1580
age(1300)
assert fuel.tick(at('19:21'), send) == [], '정한 값과 같으면 싼 것이 아님'
fake.PRICE['A0000001', 'B027'] = 1570
age(1300)
assert len(fuel.refresh(send)) == 1
# 보내지 못했으면 다음에 다시, 기능이 꺼지면 보내지 않음
fuel.update(A, s['id'], {'alert': True, 'prod': 'B027', 'target': 1590})
assert fuel.refresh(lambda *a: False) == [] and len(fuel.refresh(send)) == 1
fuel.update(A, s['id'], {'alert': True, 'prod': 'B027', 'target': 1591})
accounts.set_features(A['id'], ['ev'])
assert fuel.refresh(send) == []
accounts.set_features(A['id'], ['fuel'])
fuel.update(A, s['id'], {'alert': False})
assert fuel.refresh(send) == [] and fuel.spots(A['id'])[0]['alert'] == 0
# 받을 휴대폰이 없는 회원에게는 보낼 곳이 없음
assert fuel._channel(A) is None and fuel._send(A, 'x') is False
print('ALERT OK')

# 지우면 그곳의 기록도 지워짐 (주유소 한 곳의 기록은 남음), 오래된 것 정리
fuel.remove(A, s['id'])
with storage._db() as conn, conn:
    assert not conn.execute("SELECT 1 FROM fuel_history WHERE scope = ?", (f"s{s['id']}",)).fetchone()
    assert conn.execute("SELECT 1 FROM fuel_history WHERE scope = 'uA0000001'").fetchone()
    conn.execute("INSERT INTO fuel_history VALUES('uA0000001', 'B027', ?, 1500, NULL)", (ago(fuel.KEEP_DAYS + 1),))
# 지도 그림: 우리나라 둘레만, 한 번 받으면 다시 받지 않음
fake.calls.clear()
assert fuel.tile(12, 3493, 1590)[:4] == b'\x89PNG' and fuel.tile(12, 3493, 1590) and len(fake.calls) == 1, fake.calls
assert fuel.tile(12, 0, 0) is None and fuel.tile(3, 6, 3) is None and fuel.tile(19, 1, 1) is None and fuel.tile(12, 99999, 1) is None and len(fake.calls) == 1
f = next(pathlib.Path(fuel.TILE_DIR).rglob('*.png'))
os.utime(f, (1, 1))
fuel.prune()
assert not f.exists()
with storage._db() as conn:
    assert not conn.execute("SELECT 1 FROM fuel_history WHERE day < ?", (ago(fuel.KEEP_DAYS),)).fetchone()
print('CLEAN OK')
print('ALL OK')
