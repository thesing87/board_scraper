"""시험용 가짜 오피넷: fuel.requests.get을 바꿔 끼움 (인터넷 없이). 주유소 이름·주소·값은 모두 지어낸 것.
값은 PRICE[(주유소 id, 기름)]을 고쳐 바꾸고, calls에 부른 주소가 쌓임"""
import json
import struct
import zlib

import fuel

HOME = (37.2516, 127.0714)      # 영통역 (공개된 곳)
AREAS = {None: [('01', '서울'), ('02', '경기')], '01': [('0113', '강남구')], '02': [('0201', '수원시 장안구'), ('0204', '수원시 영통구')]}
# id: (이름, 상표, 주소, 북쪽 m, 동쪽 m)
STATIONS = {
    'A0000001': ('가나주유소', 'RTE', '경기 수원시 영통구 예시로 101 (예시동)', 300, -650),
    'A0000002': ('마바주유소', 'SOL', '경기 수원시 영통구 예시대로 55', 250, 1000),
    'A0000003': ('다라셀프주유소', 'GSC', '경기 수원시 영통구 예시로 12', -900, 1100),
    'A0000004': ('사아주유소', 'SKE', '경기 수원시 영통구 예시북로 8', -800, -1750),
    'A0000005': ('자차주유소', 'HDO', '경기 수원시 영통구 예시동로 77', -2250, 300),
    'A0000006': ('카타주유소', 'SKE', '경기 수원시 영통구 예시서로 3', 2400, -450),
    'A0000007': ('파하주유소', 'NHO', '경기 수원시 영통구 예시중로 41', 420, -500),
}
BASE_PRICE = {'B027': [1589, 1604, 1612, 1619, 1635, 1655, 1661], 'D047': [1489, 1499, 1512, 1518, 1530, 1548, 1550], 'B034': [1850, None, 1899, None, None, 1920, None],
              'K015': [None] * 7}
PRICE, AVERAGE, calls = {}, {}, []
state = {'down': False, 'empty': False}


def reset():
    PRICE.clear()
    PRICE.update({(uid, prod): p for prod, ps in BASE_PRICE.items() for uid, p in zip(STATIONS, ps) if p})
    AVERAGE.clear()
    AVERAGE.update({'B027': 1648.31, 'D047': 1540.02, 'B034': 1890.5})
    state.update(down=False, empty=False)
    calls.clear()


def place(uid):
    north, east = STATIONS[uid][3:]
    x, y = fuel.to_katec(*HOME)
    return x + east, y + north


class Answer:
    def __init__(self, body, status=200, content=b''):
        self.status_code, self.text, self.content = status, body, content


def png(color=(226, 232, 224)):
    row = b'\0' + bytes(color) * 256
    chunk = lambda k, d: struct.pack('>I', len(d)) + k + d + struct.pack('>I', zlib.crc32(k + d))
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 256, 256, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(row * 256)) + chunk(b'IEND', b'')


def get(url, params=None, timeout=None, headers=None):
    if 'openstreetmap' in url:
        calls.append(url)
        return Answer('', 200, png())
    path, p = url.rsplit('/', 1)[-1], dict(params or {})
    calls.append((path, {k: v for k, v in p.items() if k not in ('certkey', 'out')}))
    if state['down']:
        raise fuel.requests.ConnectionError(f"주소에 든 키가 새면 안 됨 {p.get('certkey')}")
    rows = [] if state['empty'] else answer(path, p)
    return Answer('\n\n  ' + json.dumps({'RESULT': {'OIL': rows}}, ensure_ascii=False) + '\n')


def answer(path, p):
    def row(uid, prod=None):
        name, brand, addr, *_ = STATIONS[uid]
        x, y = place(uid)
        return {'UNI_ID': uid, 'POLL_DIV_CO': brand, 'OS_NM': '(주) ' + name if uid == 'A0000005' else name, 'GIS_X_COOR': x, 'GIS_Y_COOR': y, **({'PRICE': PRICE.get((uid, prod))} if prod else {})}
    if path == 'areaCode.do':
        return [{'AREA_CD': c, 'AREA_NM': n} for c, n in AREAS.get(p.get('area'), [])]
    if path == 'aroundAll.do':
        x, y = float(p['x']), float(p['y'])
        far = {uid: ((place(uid)[0] - x) ** 2 + (place(uid)[1] - y) ** 2) ** .5 for uid in STATIONS}
        return [{**row(uid, p['prodcd']), 'DISTANCE': round(d, 1)} for uid, d in far.items() if d <= p['radius'] and (uid, p['prodcd']) in PRICE]
    if path == 'lowTop10.do':
        got = [uid for uid in {'0204': STATIONS, '02': STATIONS, '0113': ['A0000002', 'A0000006']}.get(p['area'], []) if (uid, p['prodcd']) in PRICE]
        return [{**row(uid, p['prodcd']), 'NEW_ADR': STATIONS[uid][2], 'VAN_ADR': ''} for uid in got]
    if path == 'detailById.do':
        if p['id'] not in STATIONS:
            return []
        return [{**row(p['id']), 'NEW_ADR': STATIONS[p['id']][2], 'TEL': '031-000-' + p['id'][-4:], 'SIGUNCD': '0204',
                 'OIL_PRICE': [{'PRODCD': prod, 'PRICE': price} for (uid, prod), price in PRICE.items() if uid == p['id']]}]
    if path == 'avgSigunPrice.do':
        return [{'SIGUNCD': '0204', 'SIGUNNM': '수원시 영통구', 'PRODCD': p['prodcd'], 'PRICE': AVERAGE[p['prodcd']]}] if p['prodcd'] in AVERAGE else []
    if path == 'avgSidoPrice.do':
        return [{'SIDOCD': '02', 'SIDONM': '경기', 'PRODCD': p['prodcd'], 'PRICE': AVERAGE[p['prodcd']] + 20, 'DIFF': -0.9}] if p['sido'] == '02' and p['prodcd'] in AVERAGE else []
    raise AssertionError(path)


def install():
    reset()
    fuel.OPINET_API_KEY = 'test-key'
    fuel.requests = type('FakeRequests', (), {'get': staticmethod(get), 'RequestException': fuel.requests.RequestException, 'ConnectionError': fuel.requests.ConnectionError})
