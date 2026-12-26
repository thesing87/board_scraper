"""Claude 연결 (app/claude_link.py): 로그인 안내 문서 → 등록 → 허락 → 키 → 도구 부르기를 진짜 HTTP로. 가짜 PC(fake_pc.py)를 씀"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import base64, hashlib, json, re, secrets, socket, tempfile, threading, time
from http.client import HTTPConnection
from urllib.parse import parse_qs, quote, urlencode, urlparse
SITE = 'https://home.example.test'
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', DDNS_URL=SITE + '/index.html')
import accounts, claude_files, claude_link, localai, storage, web_server
from fake_pc import FakePC, KEY, JPG, PNG, agent, box_glb

storage.init_db()
OWNER = common.owner_login()
MEMBER = common.member_login(login_id='member1', features=['board'])


def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


PORT, PC_PORT = free_port(), free_port()
srv = web_server.ThreadedHTTPServer(('127.0.0.1', PORT), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
localai.WAKE_EVERY, localai.STATUS_CACHE = 0.05, 0
localai.pair({'host': '127.0.0.1', 'port': PC_PORT, 'mac': 'aabbcc001122', 'key': KEY})
pc = FakePC(PC_PORT)
pc.on()


def http(method, path, body=None, cookie=None, **headers):
    conn = HTTPConnection('127.0.0.1', PORT, timeout=20)
    head = {k.replace('_', '-'): v for k, v in headers.items()}
    if cookie:
        head['Cookie'] = f'board_session={cookie}'
    if isinstance(body, dict) and head.get('Content-Type') != 'application/json':
        body = urlencode(body)
        head['Content-Type'] = 'application/x-www-form-urlencoded'
    elif isinstance(body, dict):
        body = json.dumps(body)
    conn.request(method, path, body, head)
    r = conn.getresponse()
    data = r.read()
    conn.close()
    return r, data


J = {'Content_Type': 'application/json'}

# ---- 안내 문서와 401
r, data = http('POST', '/mcp', {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize'}, **J)
assert r.status == 401 and f'resource_metadata="{SITE}/.well-known/oauth-protected-resource/mcp"' in r.getheader('WWW-Authenticate')
for path in ('/.well-known/oauth-protected-resource/mcp', '/.well-known/oauth-protected-resource'):
    r, data = http('GET', path)
    assert r.status == 200 and json.loads(data)['resource'] == SITE + '/mcp' and json.loads(data)['authorization_servers'] == [SITE]
meta = json.loads(http('GET', '/.well-known/oauth-authorization-server')[1])
assert meta['issuer'] == SITE and meta['code_challenge_methods_supported'] == ['S256'] and meta['token_endpoint_auth_methods_supported'] == ['none']
assert http('GET', '/mcp')[0].status == 405

# ---- 등록: Claude의 주소와 이 기기만. 비슷한 주소는 모두 거절
CLAUDE = 'https://claude.ai/api/mcp/auth_callback'
for bad in (['https://evil.test/cb'], ['https://claude.ai.evil.test/api/mcp/auth_callback'], ['http://localhost.evil.test/callback'],
            ['http://localhost@evil.test/callback'], ['https://claude.ai/api/mcp/auth_callback?x=1'], ['javascript:alert(1)'],
            ['http://192.168.0.5/callback'], [CLAUDE, 'https://evil.test/cb'], [], 'x', None):
    r, data = http('POST', '/oauth/register', {'client_name': 'x', 'redirect_uris': bad}, **J)
    assert r.status == 400 and json.loads(data)['error'] == 'invalid_redirect_uri', bad
r, data = http('POST', '/oauth/register', {'client_name': 'Claude', 'redirect_uris': [CLAUDE]}, **J)
CLIENT = json.loads(data)['client_id']
assert r.status == 201 and json.loads(data)['token_endpoint_auth_method'] == 'none'
CODE_CLIENT = json.loads(http('POST', '/oauth/register', {'client_name': 'Claude Code', 'redirect_uris': ['http://localhost:51234/callback']}, **J)[1])['client_id']


def ask(client=CLIENT, uri=CLAUDE, verifier=None, **more):
    """허락 요청 → (응답, 검증 값)"""
    verifier = verifier or secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
    q = {'response_type': 'code', 'client_id': client, 'redirect_uri': uri, 'state': 'st&=1', 'code_challenge': challenge,
         'code_challenge_method': 'S256', 'resource': SITE + '/mcp', 'scope': 'localai', **more}
    return http('GET', '/oauth/authorize?' + urlencode({k: v for k, v in q.items() if v is not None}))[0], verifier


# ---- 허락 요청: 믿을 수 없는 곳으로는 보내지 않고, 다른 잘못은 Claude에 오류로 돌려줌
for bad in ({'uri': 'https://evil.test/cb'}, {'client': 'zzz'}, {'client': CLIENT[:-1] + ('0' if CLIENT[-1] != '0' else '1')},
            {'uri': 'http://localhost:1/callback'}, {'client': CODE_CLIENT, 'uri': 'http://localhost:9/other'}):
    r, _ = ask(**bad)
    assert r.status in (400, 401) and not r.getheader('Location'), bad
for more, code in (({'code_challenge_method': 'plain'}, 'invalid_request'), ({'code_challenge': None}, 'invalid_request'),
                   ({'response_type': 'token'}, 'unsupported_response_type'), ({'resource': 'https://evil.test/mcp'}, 'invalid_target')):
    r, _ = ask(**more)
    to = r.getheader('Location')
    assert r.status == 303 and to.startswith(CLAUDE + '?') and parse_qs(urlparse(to).query)['error'] == [code], (more, to)
    assert parse_qs(urlparse(to).query)['state'] == ['st&=1']


def consent(client=CLIENT, uri=CLAUDE, answer='yes', cookie=OWNER):
    """허락까지 → (돌아갈 주소, 검증 값)"""
    r, verifier = ask(client, uri)
    go = r.getheader('Location')
    assert r.status == 303 and re.fullmatch(r'/oauth/go/[0-9a-f]{32}', go), go
    r, page = http('GET', go, cookie=cookie)
    assert r.status == 200, r.status
    check = re.search(r'name="check" value="([0-9a-f]+)"', page.decode())[1]
    r, _ = http('POST', go, {'check': check, 'answer': answer}, cookie=cookie)
    assert r.status == 303
    return r.getheader('Location'), verifier


# 로그인 전이면 로그인 창으로(로그인하면 돌아옴), 회원이면 거절
go = ask()[0].getheader('Location')
r, _ = http('GET', go)
assert r.status == 303 and r.getheader('Location') == '/board/?next=' + go.replace('/', '%2F').replace('%2F', '/')
assert re.fullmatch(r'/[a-z0-9_\/-]*', go)                             # app-admin.js gateNext가 받는 모양
assert http('GET', go, cookie=MEMBER)[0].status == 403
r, page = http('GET', go, cookie=OWNER)
csp = r.getheader('Content-Security-Policy')
assert "form-action 'self' https://claude.ai" in csp and "frame-ancestors 'none'" in csp and "default-src 'none'" in csp
assert 'claude.ai' in page.decode() and '<script' not in page.decode()
# 화면의 서명이 없거나 회원이 누르면 안 됨 (다른 사이트가 몰래 누르기)
assert http('POST', go, {'answer': 'yes'}, cookie=OWNER)[0].status == 403
assert http('POST', go, {'answer': 'yes', 'check': 'x'}, cookie=MEMBER)[0].status == 403
assert http('POST', go, {'answer': 'yes'})[0].status == 403
to, _ = consent(answer='no')
assert parse_qs(urlparse(to).query)['error'] == ['access_denied'] and 'code' not in parse_qs(urlparse(to).query)
assert http('GET', '/oauth/go/' + '0' * 32, cookie=OWNER)[0].status == 410
# 등록 이름에 든 태그는 글자로
odd = json.loads(http('POST', '/oauth/register', {'client_name': '<b>x</b>', 'redirect_uris': [CLAUDE]}, **J)[1])['client_id']
assert '<b>x' not in http('GET', ask(odd)[0].getheader('Location'), cookie=OWNER)[1].decode()


# ---- 코드 → 키
def token(**form):
    r, data = http('POST', '/oauth/token', form)
    return r.status, json.loads(data)


def redeem(to, verifier, client=CLIENT, uri=CLAUDE, **more):
    code = parse_qs(urlparse(to).query)['code'][0]
    return token(**{'grant_type': 'authorization_code', 'code': code, 'client_id': client, 'redirect_uri': uri, 'code_verifier': verifier, **more})


to, verifier = consent()
assert parse_qs(urlparse(to).query)['iss'] == [SITE] and to.startswith(CLAUDE + '?')
assert redeem(to, 'x' * 50) == (400, {'error': 'invalid_grant', 'error_description': 'The code is invalid or expired.'})
assert redeem(to, verifier)[0] == 400                                  # 한 번 틀린 코드는 버림
to, verifier = consent()
assert redeem(to, verifier, client=CODE_CLIENT)[0] == 400              # 다른 앱이 가로챈 코드
to, verifier = consent()
status, keys = redeem(to, verifier, resource=SITE + '/mcp')
assert status == 200 and keys['token_type'] == 'Bearer' and keys['expires_in'] == 3600
assert redeem(to, verifier)[0] == 400                                  # 같은 코드 다시 쓰기
with storage._db() as conn:
    saved = json.dumps([dict(r) for r in conn.execute("SELECT * FROM claude_links")])
assert keys['access_token'] not in saved and keys['refresh_token'] not in saved
# Claude Code: 켤 때마다 포트가 달라도 됨
to, verifier = consent(CODE_CLIENT, 'http://localhost:60001/callback')
assert to.startswith('http://localhost:60001/callback?')
status, code_keys = redeem(to, verifier, CODE_CLIENT, 'http://localhost:60001/callback')
assert status == 200


# ---- 도구
def mcp(method, params=None, key=None, **headers):
    r, data = http('POST', '/mcp', {'jsonrpc': '2.0', 'id': 7, 'method': method, 'params': params or {}}, Authorization='Bearer ' + (key or keys['access_token']), **J, **headers)
    return r.status, json.loads(data) if data else None


def use(name, **args):
    status, got = mcp('tools/call', {'name': name, 'arguments': args})
    assert status == 200, got
    return got['result']


status, got = mcp('initialize', {'protocolVersion': '2025-06-18', 'capabilities': {}, 'clientInfo': {'name': 'x', 'version': '1'}})
assert status == 200 and got['id'] == 7 and got['result']['protocolVersion'] == '2025-06-18' and 'tools' in got['result']['capabilities']
assert mcp('initialize', {'protocolVersion': '1999-01-01'})[1]['result']['protocolVersion'] == claude_link.PROTOCOLS[0]
r, data = http('POST', '/mcp', {'jsonrpc': '2.0', 'method': 'notifications/initialized'}, Authorization='Bearer ' + keys['access_token'], **J)
assert r.status == 202 and not data
tools = mcp('tools/list')[1]['result']['tools']
for t in tools:
    a = t['annotations']
    assert len(t['name']) <= 64 and t['title'] and (a['readOnlyHint'] or 'destructiveHint' in a) and t['inputSchema']['type'] == 'object', t
assert {t['name'] for t in tools if t['annotations']['readOnlyHint']} == {'get_status', 'get_result', 'get_files', 'check_upload'}
assert mcp('nope')[1]['error']['code'] == -32601 and mcp('tools/call', {'name': 'nope'})[1]['error']['code'] == -32602
assert http('POST', '/mcp', '{bad', Authorization='Bearer ' + keys['access_token'], **J)[0].status == 400

assert use('chat', prompt='안녕')['content'][0]['text'] == '받은 말: 안녕'
assert pc.specs[-1]['tools'] is False and len(pc.specs[-1]['messages']) == 1    # 지난 질문은 보내지 않음
assert use('chat', prompt='둘째', system='짧게')['content'][0]['text'] == '받은 말: 둘째' and pc.specs[-1]['system'] == '짧게'
drew = use('generate_image', prompt='a cat', shape='landscape')
assert drew['content'][1] == {'type': 'image', 'data': base64.b64encode(JPG).decode(), 'mimeType': 'image/jpeg'} and pc.specs[-1]['shape'] == 'landscape'
job = int(re.search(r'job_id (\d+)', drew['content'][0]['text'])[1])
assert f'{SITE}/ai/#m{job}' in drew['content'][0]['text']
assert not use('edit_image', job_id=job, prompt='night')['isError'] and pc.specs[-1]['images']
for args, why in (({}, 'Missing'), ({'prompt': 1}, 'must be'), ({'prompt': 'x', 'shape': 'round'}, 'one of'), ({'prompt': 'x', 'zz': 1}, 'Unknown')):
    got = use('generate_image', **args)
    assert got['isError'] and why in got['content'][0]['text'], got
assert use('edit_image', job_id=999999, prompt='x')['isError'] and use('get_result', job_id=999999)['isError']
sung = use('generate_music', prompt='winter song', lyrics='[Verse 1]\nla', seconds=40)
assert 'Music ready' in sung['content'][0]['text'] and 'Lyrics:\n[Verse 1]\nla' in sung['content'][0]['text'] and pc.specs[-1]['seconds'] == 40
heard = use('generate_sound_effect', prompt='rain')
assert 'Sound effect ready' in heard['content'][0]['text'] and len(heard['content']) == 1 and '/ai/#m' in heard['content'][0]['text']
assert use('generate_music', prompt='x', seconds=999)['isError'] and use('edit_image', job_id=int(re.search(r'job_id (\d+)', heard['content'][0]['text'])[1]), prompt='x')['isError']
# 3D: 앞서 만든 그림으로, 글로, 3D 결과로 다시. 네 방향 그림 한 장을 함께 돌려줌
solid = use('generate_3d_model', job_id=job, detail='fast')
assert '3D model ready' in solid['content'][0]['text'] and '10 cm' in solid['content'][0]['text'] and 'leaning by 11 degrees' in solid['content'][0]['text'] and '.blend' in solid['content'][0]['text'] and solid['content'][1]['mimeType'] == 'image/jpeg', solid
assert (pc.specs[-1]['kind'], pc.specs[-1]['detail'], len(pc.specs[-1]['images'])) == ('model', 'fast', 1) and claude_link.PRINT_CM * 10 == agent.PRINT_MM
assert not use('generate_3d_model', job_id=int(re.search(r'job_id (\d+)', solid['content'][0]['text'])[1]))['isError'] and len(pc.specs[-1]['images']) == 1
assert not use('generate_3d_model', prompt='a turtle')['isError'] and pc.specs[-1]['images'] == [] and pc.specs[-1]['detail'] == 'fine'
flat = use('generate_3d_model', prompt='a leaning tower', upright=False)
assert pc.specs[-1]['upright'] is False and 'leaning by' not in flat['content'][0]['text'] and use('generate_3d_model', prompt='x', upright='no')['isError']
# 3D 부품 나누기: 찾은 것을 번호와 그림으로 보여 준 뒤, 고른 번호만 따로 만듦. 고칠 말은 앞의 결과에 이어서
number = lambda got: int(re.search(r'job_id (\d+)', got['content'][0]['text'])[1])
found = use('find_3d_parts', prompt='a dwarf with a backpack', detail='fast')
assert not found['isError'] and '1. 배낭 (backpack, back)' in found['content'][0]['text'] and '2. 등불 (lantern, waist left)' in found['content'][0]['text'] and found['content'][1]['type'] == 'image', found
assert (pc.specs[-1]['kind'], pc.specs[-1]['detail'], pc.specs[-1]['images']) == ('parts', 'fast', [])
assert not use('find_3d_parts', job_id=job)['isError'] and len(pc.specs[-1]['images']) == 1 and pc.specs[-1]['prompt'] == ''
fixed = use('find_3d_parts', job_id=number(found), prompt='배낭은 빼 줘')
assert pc.specs[-1]['said'] == '배낭은 빼 줘' and '1. 등불' in fixed['content'][0]['text'] and '배낭' not in fixed['content'][0]['text']
whole = use('generate_3d_model', job_id=number(found), parts='2, 1')
assert not whole['isError'] and 'body, 배낭, 등불, attached to a skeleton' in whole['content'][0]['text'] and [p['name'] for p in pc.specs[-1]['parts']] == ['배낭', '등불'], whole
assert not use('generate_3d_model', job_id=number(found))['isError'] and pc.specs[-1].get('parts') is None and len(pc.specs[-1]['images']) == 1      # 나누지 않고
stone = use('find_3d_parts', prompt='돌멩이')
assert 'No separate objects' in stone['content'][0]['text'] and not stone['isError']
for args in (dict(job_id=number(found), parts='3'), dict(job_id=number(found), parts='x'), dict(parts='1'), dict(job_id=job, parts='1'), dict(job_id=number(found), parts='')):
    assert use('generate_3d_model', **args)['isError'], args
assert use('find_3d_parts')['isError'] and use('find_3d_parts', job_id=999999)['isError']
assert use('generate_3d_model')['isError'] and use('generate_3d_model', prompt='x', detail='max')['isError'] and use('generate_3d_model', job_id=999999)['isError']
# 도트: 네 장 → 고른 캐릭터의 오른쪽·왼쪽 → 나머지 방향 → 한 방향만 다시
hero = use('generate_pixel_art', what='hero', prompt='a tiny knight')
assert not hero['isError'] and '4 versions' in hero['content'][0]['text'] and 'animate_pixel_walk' in hero['content'][0]['text'] and hero['content'][1]['type'] == 'image', hero
assert (pc.specs[-1]['kind'], pc.specs[-1]['what'], pc.specs[-1]['images']) == ('dots', 'hero', [])
thing = use('generate_pixel_art', what='item', job_id=job)              # 앞서 만든 그림을 도트로 (글은 없어도 됨)
assert not thing['isError'] and 'animate' not in thing['content'][0]['text'] and len(pc.specs[-1]['images']) == 1 and pc.specs[-1]['prompt'] == ''
for args in ({}, {'what': 'dragon', 'prompt': 'x'}, {'what': 'item'}, {'what': 'item', 'job_id': 999999}):
    assert use('generate_pixel_art', **args)['isError'], args
walk = use('animate_pixel_walk', job_id=number(hero), pick=2)
assert not walk['isError'] and ': right, left.' in walk['content'][0]['text'] and 'other directions' in walk['content'][0]['text'] and walk['content'][1]['type'] == 'image', walk
assert pc.specs[-1]['kind'] == 'walk' and pc.specs[-1]['rest'] is False and base64.b64decode(pc.specs[-1]['images'][0]) == JPG + bytes([2])
full = use('animate_pixel_walk', job_id=number(walk))
assert not full['isError'] and pc.specs[-1]['rest'] is True and 'back-left' in full['content'][0]['text'] and 'other directions' not in full['content'][0]['text']
assert use('animate_pixel_walk', job_id=number(full))['isError'] and 'All eight' in use('animate_pixel_walk', job_id=number(full))['content'][0]['text']
assert not use('animate_pixel_walk', job_id=number(full), redo='back')['isError'] and pc.specs[-1]['again']['view'] == 'back'
for args in ({'job_id': number(hero)}, {'job_id': number(hero), 'pick': 5}, {'job_id': number(thing), 'pick': 1}, {'job_id': job, 'pick': 1}, {'job_id': number(full), 'redo': 'up'}, {'job_id': number(hero), 'pick': 1, 'redo': 'back'}):
    assert use('animate_pixel_walk', **args)['isError'], args


# ---- 원본 받기: 로그인 없이 받는 15분짜리 주소
def files(job_id):
    """get_files → {이름: 사이트 안 주소}"""
    got = use('get_files', job_id=job_id)
    assert not got['isError'], got
    return {re.match(r'- (\S+)', line)[1]: line.rsplit(SITE, 1)[1] for line in got['content'][0]['text'].split('\n')[1:]}


gone = lambda path: http('GET', path)[0].status == 410
made = files(job)
assert list(made) == ['image.png'] and 'curl -f' in use('get_files', job_id=job)['content'][0]['text'], made
r, data = http('GET', made['image.png'])
assert r.status == 200 and data == PNG and r.getheader('Content-Type') == 'image/png' and f"local-ai-{job}-image.png" in r.getheader('Content-Disposition')
assert list(files(number(heard))) == ['sound.mp3'] and list(files(number(solid))) == ['model.glb', 'model.blend', 'model.stl', 'views.jpg']
assert set(files(number(whole))) == {'model.glb', 'model.blend', 'model.stl', 'parts.zip', 'views.jpg'} and set(files(number(found))) == {'part1.jpg', 'part2.jpg'}
assert len(files(number(hero))) == 12 and 'dot2_48.png' in files(number(hero)) and not any(n.startswith('raw') for n in files(number(hero)))
sheet = [x for x in use('get_files', job_id=number(full))['content'][0]['text'].split('\n') if x.startswith('- sheet.png')][0]
assert 'rows from the top: front, front-right, right' in sheet and len(files(number(full))) == 17
said = number({'content': [{'text': f"job_id {[m for m in localai.thread(accounts.user_for_token(OWNER)['id'], localai.threads(accounts.user_for_token(OWNER)['id'])[0]['id'])['messages'] if m['mode'] == 'chat' and m['role'] == 'assistant'][0]['id']}"}]})
assert use('get_files', job_id=said)['isError'] and use('get_files', job_id=999999)['isError']
# 다른 이름·다른 작업·고친 시각·고친 서명은 안 됨
link = made['image.png']
ticket = link.split('/')[3]
parts = ticket.split('-')
for bad in (link.replace('image.png', 'nope.png'), link.replace('image.png', '..%2Fbox.json'), '/ai/get/x/image.png', '/ai/get/', '/ai/get/' + ticket, link.replace(ticket, ticket[:-1] + ('0' if ticket[-1] != '0' else '1')),
            link.replace(ticket, '-'.join([parts[0], parts[1], str(number(hero)), parts[3]])), link.replace(ticket, '-'.join([parts[0], str(int(parts[1]) + 9), *parts[2:]])), link.replace('/ai/get/', '/ai/send/')):
    assert gone(bad), bad
late = claude_link._ticket('get', int(parts[0]), int(time.time()) - 1, job)
assert gone(f'/ai/get/{late}/image.png') and '시간이 지난' in http('GET', f'/ai/get/{late}/image.png')[1].decode()


# ---- 내 파일 보내기: 로그인 없이 쓰는 10분짜리 주소로 사진과 문서를 모아 보내고, 도구에 upload_id로 넘김
def box():
    got = use('get_upload_link')
    text = got['content'][0]['text']
    path = re.search('sent them: ' + re.escape(SITE) + r'(/ai/send/\S+)$', text, re.M)[1]
    assert not got['isError'] and f'{SITE}{path}/"' in text, text
    return re.search(r'upload_id: (\w+)', text)[1], path


def put(path, name, body, **headers):
    r, data = http('PUT', f'{path}/{quote(name) if isinstance(name, str) else quote(name)}', body, **headers)
    return r.status, json.loads(data)


up, path = box()
assert 'Nothing has arrived' in use('check_upload', upload_id=up)['content'][0]['text'] and use('edit_image', upload_id=up, prompt='x')['isError']
r, page = http('GET', path)
assert r.status == 200 and '&quot;state&quot;: &quot;open&quot;' in page.decode() and "script-src 'self'" in r.getheader('Content-Security-Policy')
assert http('GET', '/ai-send.js')[0].status == 200 and http('POST', path)[0].status == 400       # 아무것도 안 보내고 닫기
photo_a, photo_b = JPG + b'A', PNG + b'B'
assert put(path, '고양이 사진.jpg', photo_a) == (200, {'success': True, 'file': {'kind': 'photo', 'name': '고양이 사진.jpg', 'size': len(photo_a)}})
assert put(path, '둘째.png'.encode('cp949'), photo_b)[1]['file']['name'] == '둘째.png'            # 한글 Windows의 curl
assert put(path, '../회의록.txt', '겨울 여행은 강릉으로 정했다.'.encode())[1]['file'] == {'kind': 'doc', 'name': '회의록.txt', 'size': len('겨울 여행은 강릉으로 정했다.'.encode())}
for name, body, why in (('x.heic', b'\0\0\0\x18ftypheic', 'JPG·PNG·WEBP'), ('x.exe', b'MZ\0\0', ''), ('x.txt', b'', '빈 파일'), ('x.pdf', b'not a pdf', 'x.pdf')):
    status, got = put(path, name, body)
    assert status == 400 and why in got['message'], (name, got)
seen = use('check_upload', upload_id=up)
assert 'Photo 1: 고양이 사진.jpg' in seen['content'][0]['text'] and 'Photo 2: 둘째.png' in seen['content'][0]['text'] and 'Document: 회의록.txt' in seen['content'][0]['text'] and 'still open' in seen['content'][0]['text']
assert [c['mimeType'] for c in seen['content'] if c['type'] == 'image'] == ['image/jpeg', 'image/png']
# 닫기 전에 새로 고친 화면은 이미 보낸 것을 앎. 닫으면 더 받지 않음
assert '고양이 사진.jpg' in http('GET', path)[1].decode()
r, data = http('POST', path)
assert r.status == 200 and json.loads(data)['count'] == 3 and '&quot;state&quot;: &quot;sent&quot;' in http('GET', path)[1].decode()
assert put(path, 'c.jpg', JPG)[0] == 400 and http('POST', path)[0].status == 400 and 'still open' not in use('check_upload', upload_id=up)['content'][0]['text']
sent = lambda: [base64.b64decode(p) for p in pc.specs[-1]['images']]
assert not use('edit_image', upload_id=up, prompt='night')['isError'] and sent() == [photo_a, photo_b]
assert not use('edit_image', upload_id=up, photo=2, job_id=job, prompt='put it here')['isError'] and sent() == [PNG, photo_b]
assert not use('generate_3d_model', upload_id=up, photo=1)['isError'] and sent() == [photo_a]
assert not use('generate_video', upload_id=up, photo=2, prompt='snow')['isError'] and sent() == [photo_b]
assert not use('find_3d_parts', upload_id=up, photo=1)['isError'] and sent() == [photo_a]
assert not use('generate_pixel_art', upload_id=up, photo=1, what='hero')['isError'] and sent() == [photo_a]
for tool, args in (('generate_video', {'prompt': 'x'}), ('generate_3d_model', {}), ('generate_pixel_art', {'what': 'item'}), ('edit_image', {'prompt': 'x', 'photo': 3}), ('edit_image', {'prompt': 'x', 'photo': 0}), ('generate_3d_model', {'photo': 1, 'job_id': job})):
    assert use(tool, upload_id=up, **args)['isError'], (tool, args)
assert use('edit_image', prompt='x')['isError'] and use('edit_image', prompt='x', upload_id='0' * 12)['isError'] and use('check_upload', upload_id='../../etc')['isError']
for _ in range(2):                                                    # 같은 문서를 여러 번 물어도 됨
    told = use('chat', prompt='어디로 가?', upload_id=up)
    assert not told['isError'] and '겨울 여행은 강릉으로' in pc.specs[-1]['messages'][-1]['content'] and len(pc.specs[-1]['messages'][-1]['images']) == 2, told
# 도구가 쓰면 화면에서 닫지 않아도 닫힘. 자리와 크기
up2, path2 = box()
for i in range(3):
    assert put(path2, f'{i}.jpg', JPG)[0] == 200
assert '3장까지' in put(path2, '4.jpg', JPG)[1]['message'] and put(path2, 'a.md', b'# hi')[0] == 200
assert '사진이 없어요' not in use('edit_image', upload_id=up2, prompt='x')['content'][0]['text'] and put(path2, 'b.md', b'# hi')[0] == 400
up3, path3 = box()
claude_files.MAX_PHOTO_BYTES, claude_files.MAX_PHOTOS_BYTES, kept = 3000, 4000, (claude_files.MAX_PHOTO_BYTES, claude_files.MAX_PHOTOS_BYTES)
assert '한 장에' in put(path3, 'big.jpg', JPG + bytes(3000))[1]['message'] and put(path3, 'a.jpg', JPG + bytes(2000))[0] == 200 and '모두 더해' in put(path3, 'b.jpg', JPG + bytes(2300))[1]['message']
claude_files.MAX_PHOTO_BYTES, claude_files.MAX_PHOTOS_BYTES = kept
assert (kept[1] + 2) // 3 * 4 < agent.MAX_BODY - 1024 * 1024           # base64로 바꿔도 PC가 한 번에 받는 크기
conn = HTTPConnection('127.0.0.1', PORT, timeout=20)                   # 너무 큰 파일은 받지 않고 거절
conn.putrequest('PUT', path3 + '/huge.pdf'); conn.putheader('Content-Length', str(200 * 1024 * 1024)); conn.endheaders()
assert conn.getresponse().status == 400
conn.close()
# 한꺼번에 보내도 자리를 넘지 않음
up4, path4 = box()
came = []
crowd = [threading.Thread(target=lambda i=i: came.append(put(path4, f'{i}.jpg', JPG)[0])) for i in range(8)]
[t.start() for t in crowd]; [t.join() for t in crowd]
assert sorted(came) == [200] * 3 + [400] * 5, came
leftover = [n for _, _, names in os.walk(localai.FILES_DIR) for n in names if n.startswith('in-') or n.endswith('.new')]
assert not leftover, leftover
# 시간이 지난 주소, 서명을 고친 주소, 다른 방식
late_box = claude_files._read(up4)
claude_files._write(up4, {**late_box, 'closed': False, 'until': int(time.time()) - 1, 'photos': []})
assert put(path4, 'a.jpg', JPG) == (400, {'success': False, 'message': '시간이 지난 주소예요.'}) and '&quot;state&quot;: &quot;late&quot;' in http('GET', path4)[1].decode()
flip = lambda p: p[:-1] + ('0' if p[-1] != '0' else '1')
assert http('GET', flip(path3))[0].status == 410 and put(flip(path3), 'a.jpg', JPG)[0] == 410 and http('POST', flip(path3))[0].status == 410
assert http('PUT', '/api/ai', 'x')[0].status == 404 and http('PUT', '/ai/get/' + ticket + '/image.png', 'x')[0].status == 404
# 하루가 지나면 상자와 문서를 지움. 한꺼번에 너무 많이 만들지 못함
claude_files.MAX_BOXES, most = 4, claude_files.MAX_BOXES
assert use('get_upload_link')['isError']
claude_files.MAX_BOXES = most
localai.clean_staged(older=-1)
assert use('check_upload', upload_id=up)['isError'] and not [n for n in os.listdir(localai.FILES_DIR) if n.startswith('up-')]
up5, path5 = box()
assert put(path5, 'mine.jpg', JPG)[0] == 200

# ---- 블렌더: 스위치는 대시보드(관리자)에서만. 켜면 코드로 만들고, 이어 고치고, 그림으로 뽑음
BOX = "bpy.ops.mesh.primitive_cube_add()"
assert 'switched off' in use('get_status')['content'][0]['text']
off = use('run_in_blender', script=BOX, title='나무 의자')
assert off['isError'] and '꺼져 있어요' in off['content'][0]['text'] and 'Only the user' in off['content'][0]['text']
assert http('POST', '/api/ai', {'action': 'blender', 'on': True}, cookie=MEMBER, **J)[0].status == 403 and http('POST', '/api/ai', {'action': 'blender'}, cookie=OWNER, **J)[0].status == 400
r, data = http('POST', '/api/ai', {'action': 'blender', 'on': True}, cookie=OWNER, **J)
assert r.status == 200 and json.loads(data)['status']['blender'] == {'on': True, 'problem': ''} and 'Blender jobs: on' in use('get_status')['content'][0]['text']
assert use('run_in_blender', script=BOX)['isError'] and use('run_in_blender', script=BOX, title='x', job_id=job)['isError']      # 제목 없음, 장면이 아닌 결과
got = use('run_in_blender', script=BOX, title='나무 의자')
text = got['content'][0]['text']
scene = int(re.search(r'job_id (\d+)', text)[1])
assert not got['isError'] and all(part in text for part in ('0.44 x 0.42 x 0.9 m', '1,234 faces', '- seat: 0.44 x 0.42 x 0.04 at (0, 0, 0.44)', '- leg: 0.04 x 0.04 x 0.42 at (0.2, -0.19, 0.21) (x4)', 'printed:\n다리 4 개', '.blend, .glb, .stl', f'{SITE}/ai/#m{scene}')), text
assert got['content'][1]['mimeType'] == 'image/jpeg'
listed = use('get_files', job_id=scene)['content'][0]['text']
assert re.findall(r'^- (\S+) ', listed, re.M) == ['model.blend', 'model.glb', 'model.stl', 'hero.jpg', 'out1-turn.gif'] and 'saved by the script' in listed, listed
wrong = use('run_in_blender', script='틀림', title='방석', job_id=scene)
failed = int(re.search(r'job (\d+) failed', wrong['content'][0]['text'])[1])
assert wrong['isError'] and 'line 2: 틀림' in wrong['content'][0]['text'] and f'job_id {failed}: it starts from the same scene' in wrong['content'][0]['text'], wrong
r, data = http('POST', '/api/ai', {'action': 'script', 'id': failed}, cookie=OWNER, **J)
assert r.status == 200 and json.loads(data)['script'] == '틀림'
assert http('POST', '/api/ai', {'action': 'script', 'id': failed}, cookie=MEMBER, **J)[0].status == 403 and http('POST', '/api/ai', {'action': 'script', 'id': job}, cookie=OWNER, **J)[0].status == 400
assert 'Picture ready' in use('render_blender_scene', job_id=scene, view='left', focus='seat')['content'][0]['text'] and pc.specs[-1]['view']['turn'] == -90
assert use('render_blender_scene', job_id=scene, view='under')['isError'] and use('render_blender_scene', job_id=scene, zoom=1)['isError'] and use('render_blender_scene', job_id=job)['isError']
assert not use('edit_image', job_id=scene, prompt='paint it')['isError'] and sent() == [JPG]              # 비스듬히 본 모습을 그림으로
model = int(re.search(r'job_id (\d+)', use('generate_3d_model', job_id=job)['content'][0]['text'])[1])
assert not use('run_in_blender', script=BOX, title='받침대', job_id=model)['isError'] and pc.came == [b'BLENDER']      # AI가 만든 3D를 이어서
# 3D 파일 보내기: 이름만 3D인 것은 거절. 사진·문서와 자리가 따로
up6, path6 = box()
GLB = b'glTF' + bytes(100)
assert put(path6, '등불 v2.glb', GLB) == (200, {'success': True, 'file': {'kind': 'model', 'name': '등불 v2.glb', 'size': 104}})
for name, body, why in (('x.glb', b'nope', 'GLB 파일이'), ('x.blend', b'nope', 'BLEND 파일이'), ('x.fbx', b'; FBX 7.4', '바이너리'), ('x.stl', b'  ', 'STL 파일이')):
    status, told = put(path6, name, body)
    assert status == 400 and why in told['message'], (name, told)
assert put(path6, 'a.blend', b'\x28\xb5\x2f\xfd1')[0] == 200 and put(path6, 'b.obj', b'v 0 0 0')[0] == 200 and '3D 파일은 3개까지' in put(path6, 'c.stl', b'solid')[1]['message'] and put(path6, 'a.jpg', JPG)[0] == 200
assert '3D file: 등불 v2.glb' in use('check_upload', upload_id=up6)['content'][0]['text'] and '등불 v2.glb' in http('GET', path6)[1].decode()
assert not use('run_in_blender', script=BOX, title='모으기', upload_id=up6)['isError']
assert pc.specs[-1]['files'] == [{'name': '등불 v2', 'ext': '.glb'}, {'name': 'a', 'ext': '.blend'}, {'name': 'b', 'ext': '.obj'}] and pc.came == [GLB, b'\x28\xb5\x2f\xfd1', b'v 0 0 0'] and put(path6, 'd.md', b'# hi')[0] == 400
# 3D 고치기: 받은 GLB와 큰 원본, 앞의 결과에서 이어서, 재기만, 틀린 부탁
up8, path8 = box()
assert put(path8, 'car.glb', GLB)[0] == 200 and put(path8, 'car big.GLB', GLB + b'big')[0] == 200
assert 'source' in use('repair_3d_model', upload_id=up8)['content'][0]['text'] and use('repair_3d_model', upload_id=up8, source='nope.glb')['isError'] and use('repair_3d_model')['isError']
got = use('repair_3d_model', upload_id=up8, source='car big.glb', faces=4000)
text = got['content'][0]['text']
assert not got['isError'] and all(p in text for p in ('Repaired', '5.76 -> 1.07', '4,190 faces (before 3,502)', '지금 5.76', 'job_id')) and 'No high-detail' not in text, text
assert 'AI가 본 흠' in text and 'could not look' not in text
assert got['content'][1]['mimeType'] == 'image/jpeg' and pc.came == [GLB, GLB + b'big'] and pc.specs[-1]['fix'] == {'faces': 4000, 'kind': None, 'check': False} and pc.specs[-1]['label'] == 'car'
repaired = int(re.search(r'job_id (\d+)', text)[1])
assert 'before (top)' in use('get_files', job_id=repaired)['content'][0]['text'] and 'Blender scene ready' in use('run_in_blender', script=BOX, title='바퀴', job_id=repaired)['content'][0]['text'] and pc.came == [b'BLENDER']
got = use('repair_3d_model', job_id=repaired, check=True)['content'][0]['text']
assert 'could not look' in got and 'Checked only' in got and 'No high-detail' in got and pc.came == [box_glb()], got
assert use('repair_3d_model', job_id=job)['isError'] and use('repair_3d_model', job_id=repaired, faces=5)['isError'] and use('repair_3d_model', upload_id=up6)['isError']
up9, path9 = box()
assert put(path9, 'man.glb', b'glTF bones')[0] == 200
got = use('repair_3d_model', upload_id=up9)
assert got['isError'] and '뼈대' in got['content'][0]['text'] and 'original is unchanged' in got['content'][0]['text'], got
up7, path7 = box()
assert put(path7, 'b.obj', b'v 0 0 0')[0] == 200 and json.loads(http('POST', path7)[1])['count'] == 1
assert '3D 파일은 run_in_blender' in use('chat', prompt='x', upload_id=up7)['content'][0]['text'] and '3D 파일은 run_in_blender' in use('edit_image', prompt='x', upload_id=up7)['content'][0]['text'] and use('run_in_blender', script=BOX, title='x', upload_id=up5)['isError']

# 오래 걸리면 번호를 주고, get_result로 이어서 받음
claude_link.WAIT_SECONDS = 0.3
pc.hold.clear()
got = use('generate_video', prompt='snow', job_id=job)
assert 'Still running' in got['content'][0]['text'] and not got['isError']
slow = int(re.search(r'job_id (\d+)', got['content'][0]['text'])[1])
assert 'Still running' in use('get_result', job_id=slow)['content'][0]['text']
pc.hold.set()
claude_link.WAIT_SECONDS = 8
assert 'Video ready' in use('get_result', job_id=slow)['content'][0]['text']
# Claude가 부른 것은 대시보드의 한 대화에 모임
owner_id = accounts.user_for_token(OWNER)['id']
assert [t['title'] for t in localai.threads(owner_id)] == [localai.CLAUDE_TITLE]

# 전원
assert 'AI: on' in use('get_status')['content'][0]['text']
pc.user_active = True
assert 'using the PC screen right now' in use('get_status')['content'][0]['text']
use('stop_ai')
time.sleep(.2)
assert 'AI: on' in use('start_ai')['content'][0]['text']
assert use('turn_off_pc')['isError'] and use('turn_off_pc', mode='reboot')['isError'] and not pc.powers
assert 'going to sleep' in use('turn_off_pc', mode='sleep')['content'][0]['text'] and pc.powers == ['sleep']
pc.off()
localai._state['leaving_until'] = 0
assert use('get_status')['content'][0]['text'] == 'PC: asleep' and use('stop_ai')['isError']
localai.send_wake = pc.on
assert 'PC: on' in use('turn_on_pc')['content'][0]['text']
# 답은 PC가 보이자마자 오고 켜는 일은 뒤에서 조금 더 돎: 끝나기 전에 PC를 끄면 그 일이 다시 켜 버리므로 기다림
for t in [t for t in threading.enumerate() if '(go)' in t.name]:
    t.join(20)
# 외출 모드: 켜면 상태에 한 줄, 자는 중에도. 예전 관리 프로그램이면 아직 안 된다고
localai.set_away(True, 5)
assert 'Away mode: on. The PC goes to sleep after 5 min' in use('get_status')['content'][0]['text']
pc.off()
assert use('get_status')['content'][0]['text'].startswith('PC: asleep\nAway mode: on. ')
pc.on()
with pc.old():
    assert 'Away mode: on, but not working yet' in use('get_status')['content'][0]['text']
localai.set_away(False)
assert 'Away' not in use('get_status')['content'][0]['text']
r, data = http('POST', '/api/ai', {'action': 'away', 'on': True, 'minutes': 10}, cookie=OWNER, **J)
assert r.status == 200 and json.loads(data)['status']['away'] == {'on': True, 'minutes': 10, 'problem': ''}, data
for bad in ({'on': True, 'minutes': 7}, {'on': 'yes'}, {}):
    assert http('POST', '/api/ai', {'action': 'away', **bad}, cookie=OWNER, **J)[0].status == 400
assert http('POST', '/api/ai', {'action': 'away', 'on': False}, cookie=MEMBER, **J)[0].status == 403
assert http('POST', '/api/ai', {'action': 'away', 'on': False}, cookie=OWNER, **J)[0].status == 200 and not localai.away()['on']

# ---- 접근: 다른 사이트의 브라우저, 틀린 키, 사이트의 다른 기능
assert mcp('ping', Origin='https://evil.test')[0] == 403 and mcp('ping', Origin='https://claude.ai')[0] == 200
assert mcp('ping', key='lai_x')[0] == 401 and mcp('ping', key=OWNER)[0] == 401 and mcp('ping', key=keys['refresh_token'])[0] == 401
r, _ = http('POST', '/api/ai', {'action': 'status'}, Authorization='Bearer ' + keys['access_token'], **J)
assert r.status == 401                                                 # 접근 키로는 /mcp만
assert http('POST', '/mcp', {'jsonrpc': '2.0', 'id': 1, 'method': 'ping'}, cookie=OWNER, **J)[0].status == 401      # 로그인 쿠키로는 /mcp를 못 부름
for cookie, code in ((None, 401), (MEMBER, 403), (OWNER, 200)):
    assert http('POST', '/api/ai', {'action': 'status'}, cookie=cookie, **J)[0].status == code
    assert http('GET', f'/api/ai/file/{job}/image.png', cookie=cookie)[0].status == code
    assert http('GET', '/ai/', cookie=cookie)[0].status == {401: 302, 403: 403, 200: 200}[code] or cookie is None
assert http('GET', f'/api/ai/file/{job}/..%2Fx.png', cookie=OWNER)[0].status == 404



def files_of(key):
    """그 연결로 받은 그림의 주소"""
    text = mcp('tools/call', {'name': 'get_files', 'arguments': {'job_id': job}}, key=key)[1]['result']['content'][0]['text']
    return text.rsplit(SITE, 1)[1]


# ---- 갱신: 새 키로 바뀌고 옛 접근 키는 못 씀. 바로 앞 갱신 키는 잠깐 동안만, 오래된 것을 쓰면 연결을 끊음
refresh = lambda key, client=CLIENT: token(grant_type='refresh_token', refresh_token=key, client_id=client)
assert refresh(keys['refresh_token'], CODE_CLIENT)[0] == 400 and refresh('lar_x')[0] == 400
old = keys
status, keys = refresh(old['refresh_token'])
assert status == 200 and mcp('ping')[0] == 200 and mcp('ping', key=old['access_token'])[0] == 401
status, keys = refresh(old['refresh_token'])                           # 답을 못 받은 Claude가 다시 물음
assert status == 200 and mcp('ping')[0] == 200
with storage._db() as conn, conn:
    conn.execute("UPDATE claude_links SET refreshed_at = refreshed_at - 1000")
assert refresh(old['refresh_token'])[0] == 400 and mcp('ping')[0] == 401 and refresh(keys['refresh_token'])[0] == 400
# 시간이 지난 접근 키
assert mcp('ping', key=code_keys['access_token'])[0] == 200
with storage._db() as conn, conn:
    conn.execute("UPDATE claude_links SET access_until = 1")
assert mcp('ping', key=code_keys['access_token'])[0] == 401
status, code_keys = refresh(code_keys['refresh_token'], CODE_CLIENT)
assert status == 200

# ---- 끊기: 화면에서, 비밀번호를 바꿨을 때
r, data = http('POST', '/api/ai', {'action': 'links'}, cookie=OWNER, **J)
listed = json.loads(data)
assert listed['url'] == SITE + '/mcp' and [(x['name'], x['host']) for x in listed['links']] == [('Claude Code', '이 기기')], listed
own_files = files_of(code_keys['access_token'])
assert http('GET', own_files)[0].status == 200 and gone(made['image.png'])      # 끊긴 연결(위에서 옛 갱신 키를 쓴 것)의 주소는 못 씀
assert http('GET', path5)[0].status == 410 and put(path5, 'a.jpg', JPG)[0] == 410
http('POST', '/api/ai', {'action': 'unlink', 'id': listed['links'][0]['id']}, cookie=OWNER, **J)
assert gone(own_files)
assert mcp('ping', key=code_keys['access_token'])[0] == 401 and refresh(code_keys['refresh_token'], CODE_CLIENT)[0] == 400
status, keys = redeem(*consent())
assert mcp('ping')[0] == 200
accounts.set_owner_password('N3wSecr3t!')
assert mcp('ping')[0] == 401 and refresh(keys['refresh_token'])[0] == 400

# ---- 관리자 권한을 받은 회원도 쓸 수 있고, 권한을 빼면 바로 끊김
uid = accounts.user_for_token(MEMBER)['id']
accounts.set_manager(uid, True)
status, keys = redeem(*consent(cookie=MEMBER))
assert mcp('ping')[0] == 200 and use('get_result', job_id=job)['isError'] and use('get_files', job_id=job)['isError'] and use('check_upload', upload_id=up5)['isError']     # 다른 관리자의 결과와 파일은 못 봄
accounts.set_manager(uid, False)
assert mcp('ping')[0] == 401 and refresh(keys['refresh_token'])[0] == 400
print('Claude 연결: 등록·허락·키·도구·도트·블렌더·파일 주고받기·끊기 모두 통과')
