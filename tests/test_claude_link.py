"""Claude 연결 (app/claude_link.py): 로그인 안내 문서 → 등록 → 허락 → 키 → 도구 부르기를 진짜 HTTP로. 가짜 PC(fake_pc.py)를 씀"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import base64, hashlib, json, re, secrets, socket, tempfile, threading, time
from http.client import HTTPConnection
from urllib.parse import parse_qs, urlencode, urlparse
SITE = 'https://home.example.test'
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', DDNS_URL=SITE + '/index.html')
import accounts, claude_link, localai, storage, web_server
from fake_pc import FakePC, KEY, JPG, agent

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
assert {t['name'] for t in tools if t['annotations']['readOnlyHint']} == {'get_status', 'get_result'}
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
http('POST', '/api/ai', {'action': 'unlink', 'id': listed['links'][0]['id']}, cookie=OWNER, **J)
assert mcp('ping', key=code_keys['access_token'])[0] == 401 and refresh(code_keys['refresh_token'], CODE_CLIENT)[0] == 400
status, keys = redeem(*consent())
assert mcp('ping')[0] == 200
accounts.set_owner_password('N3wSecr3t!')
assert mcp('ping')[0] == 401 and refresh(keys['refresh_token'])[0] == 400

# ---- 관리자 권한을 받은 회원도 쓸 수 있고, 권한을 빼면 바로 끊김
uid = accounts.user_for_token(MEMBER)['id']
accounts.set_manager(uid, True)
status, keys = redeem(*consent(cookie=MEMBER))
assert mcp('ping')[0] == 200 and use('get_result', job_id=job)['isError']     # 다른 관리자의 결과는 못 봄
accounts.set_manager(uid, False)
assert mcp('ping')[0] == 401 and refresh(keys['refresh_token'])[0] == 400
print('Claude 연결: 등록·허락·키·도구·끊기 모두 통과')
