"""3D 인테리어 API (interior.py, /api/ledger/interior): 가계부 로그인이 있어야 하고, 도면은 가계부 식구 모두가 함께 씀.
저장할 때 rev가 다르면(그사이 다른 사람이 고침) 409, force면 덮어씀. 화면에 그대로 그리는 값(색·종류·벽 이름)은 정해진 모양만.
three.js는 /vendor/three/ 아래 .js만 내보냄"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import copy, tempfile, threading, socket, json, urllib.request, urllib.error
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', ADMIN_PASSWORD='Secr3t!', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, ledger, interior

storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{port}'
API = '/api/ledger/interior'


def call(path, body=None, cookie=''):
    r = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None,
                               method='POST' if body is not None else 'GET',
                               headers={'Content-Type': 'application/json', 'Cookie': cookie})
    try:
        with urllib.request.urlopen(r) as res:
            return res.status, json.loads(res.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b'{}')


def status(path):
    try:
        with urllib.request.urlopen(BASE + path) as res:
            return res.status
    except urllib.error.HTTPError as e:
        return e.code


def login(name, password):
    r = urllib.request.Request(BASE + '/api/ledger/session', data=json.dumps({'action': 'login', 'name': name, 'password': password}).encode(),
                               method='POST', headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(r) as res:
        return (res.headers.get('Set-Cookie') or '').split(';')[0]


PLAN = {
    'room': {'w': 400, 'd': 350, 'h': 240, 'floor': 'oak', 'wall': '#F3EDE4', 'shape': 'L', 'cut': {'pos': 'fr', 'w': 150, 'd': 120, 'off': None}},
    'nextId': 4,
    'openings': [{'id': 1, 'type': 'door', 'wall': 'front2', 'off': 10, 'w': 90, 'h': 210, 'sill': 0, 'hinge': 'left', 'swing': 'in'}],
    'items': [{'id': 2, 'type': 'tv', 'name': '  TV 55인치 ', 'w': 123, 'd': 25, 'h': 78, 'color': '#2a2d33', 'x': 15, 'z': 250, 'y': 45, 'rot': 90,
               'yAuto': True, 'extra': 'x'}],
    'parts': [{'id': 3, 'axis': 'v', 'at': 200, 'a0': 0, 'len': 150, 't': 10, 'dw': 80, 'doff': None, 'dh': 210}],
}

# ---- 로그인 없으면 거절, 페이지·three.js는 열림, 그 밖의 파일은 안 내보냄
assert call(API)[0] == 401 and call(API, {'action': 'add', 'name': 'x', 'data': PLAN})[0] == 401
assert status('/interior/') == 200 and status('/interior.js') == 200
assert status('/vendor/three/three.module.min.js') == 200 and status('/vendor/three/addons/controls/OrbitControls.js') == 200
for bad in ('/vendor/three/LICENSE', '/vendor/three/../../web_server.py', '/vendor/three/%2e%2e/x.js', '/vendor/other.js'):
    assert status(bad) == 404, bad
# 실사풍 그림·모델: 화면이 부르는 이름마다 파일이 있고(카드 그림·재질·모델), 그 폴더 밖은 못 엶
import re as _re
_static = lambda n: open(os.path.join(common.ROOT, 'app', 'static', n), encoding='utf-8').read()
_main, _art, _shape = _static('interior.js'), _static('interior-art.js'), _static('interior-furniture.js')
types = _re.findall(r'^  (\w+):\s+\{ name:', _main[_main.index('const TYPES = {'):_main.index('function exampleState')], _re.M)
models = _re.findall(r'(\w+): \{ size:', _art)
tiles = _re.findall(r'(\w+): \[([\d.]+), ([\d.]+)\]', _art[_art.index('const TILE'):_art.index('// kind 무늬')])
assert len(types) == 32 and len(models) >= 9 and len(tiles) >= 10, (len(types), models, tiles)
for t in types:
    assert _re.search(rf'^  {t}\(g, w, d, h, c', _shape, _re.M), f'{t} 모양 없음'
files = [f't_{t}.webp' for t in types + ['pine', 'round', 'bush']] + [f'{m}{e}' for m in models for e in ('.glb', '_c.webp', '_m.webp', '_n.webp')]
files += [f'{n}.webp' for n, _, _ in tiles] + [f'{n}_n.webp' for n, _, k in tiles if float(k)] + ['models.json', 'books.json', 'books.webp', 'pano.webp', 'pano_s.webp', 'leaf.webp', 'spray.webp', 'tv.webp', 'fronts.webp']
files += [f'{n}.webp' for n in _re.findall(r"face\(g, '(\w+)'", _shape)]
parts = _re.findall(r"ART\.parts\('(\w+)'\)", _shape)   # 부품을 조립하는 가구 (서랍장)
assert parts == ['dresser'], parts
files += [f'{n}.glb' for n in parts]
for f in files:
    assert status('/interior/' + f) == 200, f
unused = set(os.listdir(os.path.join(common.ROOT, 'app', 'static', 'interior'))) - set(files)
assert not unused, f'안 쓰는 파일: {unused}'
with urllib.request.urlopen(BASE + '/interior/t_bed.webp?v=1') as res:
    assert res.headers['Content-Type'] == 'image/webp' and 'max-age=2592000' in res.headers['Cache-Control']
assert status('/interior-art.js') == 200 and status('/interior-furniture.js') == 200
for bad in ('/interior/nope.webp', '/interior/../interior.js', '/interior/%2e%2e/interior.js', '/interior/bed.py'):
    assert status(bad) == 404, bad

from common import owner_login
owner_login()   # 원래 관리자 비밀번호를 정함 (관리자 암호는 없어요)
admin = login('임기범', 'Secr3t!')
ledger.signup('예예', 'pw1234')
ledger.approve(next(p['id'] for p in ledger.people()['pending'] if p['name'] == '예예'))
yeye = login('예예', 'pw1234')

# ---- 만들기: 모르는 칸은 빼고, 이름은 다듬고, 색은 소문자로
st, r = call(API, {'action': 'add', 'name': ' 우리 집 ', 'data': PLAN}, admin)
assert st == 200 and r['plan']['name'] == '우리 집' and r['plan']['rev'] == 1, r
pid = r['plan']['id']
st, r = call(f'{API}?id={pid}', cookie=yeye)   # 다른 식구도 봄
assert st == 200 and [p['name'] for p in r['plans']] == ['우리 집'], r
data = r['plan']['data']
assert data['room']['wall'] == '#f3ede4' and data['items'][0]['name'] == 'TV 55인치' and 'extra' not in data['items'][0]
assert data['items'][0]['yAuto'] is True and data['openings'][0]['wall'] == 'front2' and data['parts'][0]['doff'] is None

# ---- 저장: rev가 맞으면 저장, 다르면 409, force면 덮어씀
data['room']['w'] = 420
st, r = call(API, {'action': 'save', 'id': pid, 'data': data, 'rev': 1}, yeye)
assert st == 200 and r['rev'] == 2, r
data['room']['w'] = 500
assert call(API, {'action': 'save', 'id': pid, 'data': data, 'rev': 1}, admin)[0] == 409
assert interior.get(pid)['data']['room']['w'] == 420
st, r = call(API, {'action': 'save', 'id': pid, 'data': data, 'rev': 1, 'force': True}, admin)
assert st == 200 and r['rev'] == 3 and interior.get(pid)['data']['room']['w'] == 500
st, r = call(API, cookie=yeye)
assert r['plans'][0]['updated_by'] == '임기범' and r['plans'][0]['rev'] == 3

# ---- 화면에 그대로 그리는 값은 정해진 모양만
def rejected(mutate):
    d = copy.deepcopy(PLAN)
    mutate(d)
    return call(API, {'action': 'save', 'id': pid, 'data': d, 'rev': 3}, admin)[0] == 400

assert rejected(lambda d: d['items'][0].update(color='red;background:url(x)'))
assert rejected(lambda d: d['room'].update(wall='"><img src=x onerror=alert(1)>'))
assert rejected(lambda d: d['items'][0].update(type='__proto__'))
assert rejected(lambda d: d['openings'][0].update(wall='<b>'))
assert rejected(lambda d: d['items'][0].update(w=float('inf')) or d)   # json.dumps → Infinity
assert rejected(lambda d: d['items'][0].update(x=True))
assert rejected(lambda d: d['items'].append(dict(d['items'][0])))     # 같은 번호 두 번
assert rejected(lambda d: d.update(items=[d['items'][0]] * (interior.ITEMS_MAX + 1)))
assert rejected(lambda d: d.update(room='x'))
assert interior.get(pid)['rev'] == 3
# 이름은 40자로 자름, nextId는 쓰인 번호보다 크게
d = copy.deepcopy(PLAN); d['items'][0]['name'] = '가' * 60; d['nextId'] = 1
assert call(API, {'action': 'save', 'id': pid, 'data': d, 'rev': 3}, admin)[0] == 200
saved = interior.get(pid)['data']
assert len(saved['items'][0]['name']) == interior.ITEM_NAME_MAX and saved['nextId'] == 4
# 숨김은 true일 때만 남김
d = copy.deepcopy(PLAN); d['items'][0]['hidden'] = True; d['items'].append(dict(d['items'][0], id=99, hidden='yes'))
assert call(API, {'action': 'save', 'id': pid, 'data': d, 'rev': 4}, admin)[0] == 200
saved = interior.get(pid)['data']
assert saved['items'][0]['hidden'] is True and 'hidden' not in saved['items'][1]
# 바깥 나무: 없으면 없는 채로, 있으면 모양 검사
assert 'outside' not in saved
d = copy.deepcopy(PLAN); d['outside'] = [{'id': 50, 'kind': 'pine', 'x': -200, 'z': -300.5, 's': 1.2, 'rot': 30, 'c': 2, 'extra': 1}]
assert call(API, {'action': 'save', 'id': pid, 'data': d, 'rev': 5}, admin)[0] == 200
saved = interior.get(pid)['data']
assert saved['outside'] == [{'id': 50, 'kind': 'pine', 'x': -200, 'z': -300.5, 's': 1.2, 'rot': 30, 'c': 2}] and saved['nextId'] == 51
d['outside'] = []
assert call(API, {'action': 'save', 'id': pid, 'data': d, 'rev': 6}, admin)[0] == 200 and interior.get(pid)['data']['outside'] == []
for bad in ({'kind': 'oak'}, {'s': 9}, {'c': 7}, {'id': d['items'][0]['id']}, {'x': '1'}):
    d['outside'] = [dict({'id': 60, 'kind': 'bush', 'x': 0, 'z': 0}, **bad)]
    assert call(API, {'action': 'save', 'id': pid, 'data': d, 'rev': 7}, admin)[0] == 400, bad

# ---- 여러 방: 방 목록·트인 곳·평면도 그림 자리, 칸막이 문짝·방 사이 벽 표시는 그대로 남김
d = copy.deepcopy(PLAN)
d['room']['rooms'] = [{'id': 70, 'name': ' 거실 ', 'kind': 'room', 'x': 0, 'z': 0, 'w': 400, 'd': 350, 'extra': 1},
                      {'id': 71, 'name': '복도', 'kind': 'hall', 'x': 400, 'z': 0, 'w': 120, 'd': 350},
                      {'id': 72, 'name': '현관', 'kind': 'entry', 'x': 400, 'z': 350, 'w': 160, 'd': 140},
                      {'id': 73, 'name': '팬트리', 'kind': 'pantry', 'x': 0, 'z': 350, 'w': 120, 'd': 150},
                      {'id': 74, 'name': '드레스룸', 'kind': 'dress', 'x': 120, 'z': 350, 'w': 200, 'd': 180}]
d['room']['rooms'].append({'id': 77, 'name': '주방', 'kind': 'kitchen', 'x': 320, 'z': 490, 'w': 300, 'd': 250})
d['room']['rooms'].append({'id': 82, 'name': '화장실', 'kind': 'toilet', 'x': 620, 'z': 490, 'w': 150, 'd': 120})
d['items'] = [dict(d['items'][0], id=75, type='syshelf', mode='rod'), dict(d['items'][0], id=76, type='syshelf', mode='<x>'),
              dict(d['items'][0], id=78, type='kcab', mode='upper'), dict(d['items'][0], id=79, type='sink'), dict(d['items'][0], id=81, type='island'),
              dict(d['items'][0], id=83, type='wc'), dict(d['items'][0], id=84, type='basin'),
              dict(d['items'][0], id=85, type='shower', mode='left'), dict(d['items'][0], id=86, type='tub')]
d['room']['open'] = ['70-71', '70-71']
d['room']['under'] = {'x': 200, 'z': 175, 'w': 820.5, 'rot': 90, 'op': 0.4, 'on': False}
d['parts'][0].update(dk='door', dside=-1, dlo=False, rj='70-71', dd=True)
d['parts'].append({'id': 80, 'axis': 'h', 'at': 100, 'a0': 0, 'len': 200, 'dk': 'x', 'dside': 5, 'rj': '<b>'})
assert call(API, {'action': 'save', 'id': pid, 'data': d, 'rev': 7}, admin)[0] == 200
saved = interior.get(pid)['data']
assert saved['room']['rooms'][0] == {'id': 70, 'name': '거실', 'kind': 'room', 'x': 0, 'z': 0, 'w': 400, 'd': 350}
assert saved['room']['open'] == ['70-71'] and saved['room']['under'] == {'x': 200, 'z': 175, 'w': 820.5, 'rot': 90, 'op': 0.4, 'on': False}
p0, p1 = saved['parts']
assert p0['dk'] == 'door' and p0['dside'] == -1 and p0['dlo'] is False and p0['rj'] == '70-71' and p0['dd'] is True
assert [(i['type'], i.get('mode')) for i in saved['items']] == [('syshelf', 'rod'), ('syshelf', None), ('kcab', 'upper'), ('sink', None), ('island', None), ('wc', None), ('basin', None), ('shower', 'left'), ('tub', None)]
assert saved['room']['rooms'][-1]['kind'] == 'toilet'
assert 'dk' not in p1 and p1['dside'] == 1 and p1['dlo'] is True and 'rj' not in p1
assert saved['nextId'] == 87
for bad in (lambda r: r.update(rooms=[]), lambda r: r['rooms'][0].update(kind='pool'), lambda r: r['rooms'][0].update(w=10),
            lambda r: r['rooms'].append(dict(r['rooms'][0])), lambda r: r.update(open=['1-2; drop']), lambda r: r['under'].update(rot=45)):
    dd = copy.deepcopy(d); bad(dd['room'])
    assert call(API, {'action': 'save', 'id': pid, 'data': dd, 'rev': 8}, admin)[0] == 400
# ---- 방마다 따로: 바닥·벽 색·천장, 문·창문은 방의 변(r번호+tblr)에, 현관문·샷시창·양문
d2 = copy.deepcopy(d)
d2['room']['rooms'][0].update(floor='tile', wall='#ABCDEF', h=260)
d2['room']['rooms'][1].update(floor='marble')
d2['openings'] = [{'id': 90, 'type': 'entry', 'wall': 'r72b', 'off': 30, 'w': 100, 'h': 210, 'swing': 'out', 'dd': True},
                  {'id': 91, 'type': 'sash', 'wall': 'r70t', 'off': 50, 'w': 240, 'h': 220, 'dd': 'x'}]
assert call(API, {'action': 'save', 'id': pid, 'data': d2, 'rev': 8}, admin)[0] == 200
saved = interior.get(pid)['data']
r0, r1 = saved['room']['rooms'][:2]
assert (r0['floor'], r0['wall'], r0['h']) == ('tile', '#abcdef', 260) and not {'floor', 'wall', 'h'} & set(r1)
o0, o1 = saved['openings']
assert (o0['type'], o0['wall'], o0['dd']) == ('entry', 'r72b', True) and (o1['type'], o1['wall']) == ('sash', 'r70t') and 'dd' not in o1
for bad in (lambda x: x['room']['rooms'][0].update(wall='red'), lambda x: x['room']['rooms'][0].update(h=20),
            lambda x: x['openings'][0].update(wall='r72x'), lambda x: x['openings'][0].update(wall='rr1t'), lambda x: x['openings'][0].update(type='gate')):
    dd = copy.deepcopy(d2); bad(dd)
    assert call(API, {'action': 'save', 'id': pid, 'data': dd, 'rev': 9}, admin)[0] == 400
# 벽 두께: 집 전체 값과 따로 정한 벽이 저장되고(전체 저장·함께 고치기 모두), 옛 도면엔 안 생기고, 이상한 벽 이름·두께는 거절
assert not {'wt', 'wx'} & set(interior.get(pid)['data']['room'])
rm = copy.deepcopy(interior.get(pid)['data']['room']); rm.update(wt={'out': 20, 'in': 12.5, 'x': 1}, wx={'r70t': 30, '70-72': 5})
st, r = call(API, {'action': 'edit', 'id': pid, 'ops': [{'k': 'room', 'v': rm}]}, yeye)
assert st == 200, r
got = interior.get(pid)['data']['room']
assert got['wt'] == {'out': 20, 'in': 12.5} and got['wx'] == {'r70t': 30, '70-72': 5}, got
for bad in ({'wt': {'out': 4}}, {'wt': {'in': 41}}, {'wt': {'out': '20'}}, {'wx': {'r70x': 20}}, {'wx': {'70-72': 100}}, {'wx': {'<b>': 20}}):
    assert call(API, {'action': 'edit', 'id': pid, 'ops': [{'k': 'room', 'v': {**rm, **bad}}]}, yeye)[0] == 400, bad
assert interior.get(pid)['data']['room'] == got
# 평면도 그림: data URL만, 도면과 함께 내려오고, 빼면 없어짐
IMG = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=='
assert call(f'{API}?id={pid}', cookie=yeye)[1]['plan']['under'] is None
assert call(API, {'action': 'under', 'id': pid, 'img': IMG}, yeye)[0] == 200
assert call(f'{API}?id={pid}', cookie=admin)[1]['plan']['under'] == IMG
for bad in ('javascript:alert(1)', 'data:image/svg+xml;base64,PHN2Zz4=', 'data:image/png;base64,' + 'A' * (interior.UNDER_BYTES_MAX + 1), 123):
    assert call(API, {'action': 'under', 'id': pid, 'img': bad}, yeye)[0] == 400
assert call(API, {'action': 'under', 'id': 99999, 'img': IMG}, yeye)[0] == 400
assert call(API, {'action': 'under', 'id': pid, 'img': None}, yeye)[0] == 200 and interior.get(pid)['under'] is None
assert call(API, {'action': 'under', 'id': pid, 'img': IMG}, yeye)[0] == 200

# ---- 도면 복사: 저장된 그대로(평면도 그림까지) 새 도면이 되고, 한쪽을 고쳐도 다른 쪽은 그대로. 채팅은 베끼지 않음
with storage._db() as conn, conn:
    conn.execute("INSERT INTO interior_chat(plan_id, user_id, name, text, created_at) VALUES(?, 1, '임기범', '안녕', '2026-12-24 10:00:00')", (pid,))
assert call(API, {'action': 'copy', 'id': pid, 'name': '2안'})[0] == 401
src = interior.get(pid)
st, r = call(API, {'action': 'copy', 'id': pid, 'name': ' 우리 집 2안 '}, yeye)
assert st == 200 and (r['plan']['name'], r['plan']['rev']) == ('우리 집 2안', 1) and r['plan']['id'] != pid, r
pid2 = r['plan']['id']; got = interior.get(pid2)
assert got['data'] == src['data'] and got['under'] == IMG and interior.get(pid) == src
with storage._db() as conn:
    assert conn.execute("SELECT COUNT(*) FROM interior_chat WHERE plan_id = ?", (pid2,)).fetchone()[0] == 0
dd = copy.deepcopy(got['data']); dd['items'] = []
assert call(API, {'action': 'save', 'id': pid2, 'data': dd, 'rev': 1}, admin)[0] == 200
assert call(API, {'action': 'under', 'id': pid2, 'img': None}, admin)[0] == 200
assert interior.get(pid) == src and src['data']['items']
for b in ({'id': 99999, 'name': 'x'}, {'id': 'x', 'name': 'x'}, {'id': pid, 'name': ' '}, {'id': pid}):
    assert call(API, {'action': 'copy', **b}, yeye)[0] == 400, b
n, interior.PLANS_MAX = interior.PLANS_MAX, 2
assert call(API, {'action': 'copy', 'id': pid, 'name': '3안'}, yeye)[0] == 400 and len(interior.plans()) == 2   # 도면 수 상한
interior.PLANS_MAX = n
assert call(API, {'action': 'delete', 'id': pid2}, yeye)[0] == 200

# ---- 이름 바꾸기 · 지우기 · 잘못된 요청
assert call(API, {'action': 'rename', 'id': pid, 'name': '안방'}, yeye) == (200, {'success': True, 'name': '안방'})
assert call(API, {'action': 'rename', 'id': pid, 'name': '  '}, yeye)[0] == 400
assert call(API, {'action': 'nope'}, yeye)[0] == 400
assert call(API, {'action': 'save', 'id': 'x', 'data': PLAN, 'rev': 1}, yeye)[0] == 400
assert call(API, {'action': 'delete', 'id': pid}, yeye)[0] == 200
assert call(f'{API}?id={pid}', cookie=yeye)[0] == 404 and call(API, cookie=yeye)[1]['plans'] == []
with storage._db() as conn:   # 지운 도면의 그림도 같이 지움
    assert conn.execute("SELECT COUNT(*) FROM interior_unders").fetchone()[0] == 0
assert call(API, {'action': 'save', 'id': pid, 'data': PLAN, 'rev': 1}, yeye)[0] == 400
# 가전·생활 가구 (세탁기·건조기·에어컨·커튼·화장대·아기 침대 …)도 저장
NEW_TYPES = ('washer', 'dryer', 'acwall', 'acstand', 'curtain', 'vanity', 'babybed', 'coffee', 'dresser', 'shoecab')
assert all(t in interior.ITEM_TYPES for t in NEW_TYPES)
pid9 = call(API, {'action': 'add', 'name': '가전', 'data': d}, admin)[1]['plan']['id']
cur = interior.get(pid9)
d2 = copy.deepcopy(cur['data'])
d2['items'] = [dict(d2['items'][0], id=200 + i, type=t) for i, t in enumerate(NEW_TYPES)]
assert call(API, {'action': 'save', 'id': pid9, 'data': d2, 'rev': cur['rev']}, admin)[0] == 200
assert [i['type'] for i in interior.get(pid9)['data']['items']] == list(NEW_TYPES)
assert call(API, {'action': 'save', 'id': pid9, 'data': dict(d2, items=[dict(d2['items'][0], type='aircon')]), 'rev': cur['rev'] + 1}, admin)[0] == 400
# 기둥: 높이·색은 저장하지 않고(화면이 방을 보고 정함), 둥근 기둥은 mode로
pil = {'id': 300, 'type': 'pillar', 'name': '기둥 1', 'w': 30, 'd': 30, 'x': 15, 'z': 15, 'y': 0, 'rot': 0}
cur = interior.get(pid9)
d3 = dict(cur['data'], items=[pil, dict(pil, id=301, name='기둥 2', x=200, mode='round', h=999, color='nope')])
assert call(API, {'action': 'save', 'id': pid9, 'data': d3, 'rev': cur['rev']}, admin)[0] == 200
assert interior.get(pid9)['data']['items'] == [pil, dict(pil, id=301, name='기둥 2', x=200, mode='round')]
st, r = call(API, {'action': 'edit', 'id': pid9, 'ops': [{'k': 'items', 'id': 300, 'v': dict(pil, w=50)}, {'k': 'items', 'id': 302, 'v': dict(pil, id=302), 'n': True}]}, yeye)
assert st == 200 and [i['w'] for i in interior.get(pid9)['data']['items']] == [50, 30, 30], r
assert call(API, {'action': 'edit', 'id': pid9, 'ops': [{'k': 'items', 'id': 300, 'v': dict(pil, w=0)}]}, yeye)[0] == 400
assert "TYPES.pillar = {" in _main
# 내보낸 그림: 앱이 받을 10분짜리 열쇠 주소 (로그인 없이 그 주소로만), png·jpeg만
import base64 as _b64
PNG = 'data:image/png;base64,' + _b64.b64encode(b'\x89PNG\r\n\x1a\n' + b'0' * 100).decode()
st, r = call(API, {'action': 'export', 'img': PNG, 'name': '우리 집/평면도.png'}, admin)
assert st == 200 and r['url'].startswith('/api/ledger/interior-dl/') and r['url'].endswith('.png'), r
with urllib.request.urlopen(BASE + r['url']) as res:   # 쿠키 없이
    assert res.status == 200 and res.headers['Content-Type'] == 'image/png' and res.read().startswith(b'\x89PNG')
    assert "filename*=UTF-8''" in res.headers['Content-Disposition'] and '%2F' not in res.headers['Content-Disposition']
for bad in ('x', 'data:image/png;base64,AAAA', 'data:image/gif;base64,R0lGOD', 'data:text/html;base64,PGI+', None):
    assert call(API, {'action': 'export', 'img': bad, 'name': 'a'}, admin)[0] == 400, bad
assert call(API, {'action': 'export', 'img': PNG, 'name': 'a'})[0] == 401
for path in ('/api/ledger/interior-dl/' + 'A' * 24 + '.png', r['url'][:-4] + '.jpg'):
    try:
        urllib.request.urlopen(BASE + path); raise AssertionError(path)
    except urllib.error.HTTPError as e:
        assert e.code == 410, (path, e.code)
interior._exports[r['url'].split('/')[-1][:-4]] = interior._exports[r['url'].split('/')[-1][:-4]][:3] + (0,)   # 10분 지남
try:
    urllib.request.urlopen(BASE + r['url']); raise AssertionError('지난 주소')
except urllib.error.HTTPError as e:
    assert e.code == 410
print('test_interior OK')
