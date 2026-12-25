"""Claude 연결 (/mcp): claude.ai(웹·휴대폰·데스크톱)와 Claude Code가 로컬 AI(localai.py)를 도구로 부르게 해요.

Claude의 '커스텀 커넥터' 규격(MCP Streamable HTTP + OAuth 2.1)을 따라요:
1. Claude가 /mcp를 부르면 401과 함께 로그인 안내 주소를 받고, /oauth/register로 자기를 알림
2. 사람이 이 사이트에 관리자로 로그인해 '허락'을 누르면 (/oauth/authorize → /oauth/go/{번호}) 한 번 쓰는 코드를 받아 감
3. 코드를 접근 키(1시간)와 갱신 키로 바꿈 (/oauth/token, PKCE). 갱신 키는 쓸 때마다 새것으로 바뀜

지키는 것
- 코드를 돌려보내는 곳은 Claude의 주소와 이 기기(Claude Code)만 (CALLBACKS·_loopback). 다른 사이트로는 보내지 않음
- 키는 DB에 sha256만. 관리자 권한을 빼거나 비밀번호를 바꾸거나 /ai/에서 '연결 끊기'를 누르면 바로 못 씀
- 접근 키로는 /mcp만 쓸 수 있음 (사이트의 다른 기능은 로그인 쿠키만 받음)
- 파일은 로그인 대신 서명한 주소로 주고받음 (claude_files.py): 만든 것 하나를 15분 동안 받는 주소(/ai/get/), 사진과 문서를 10분 동안 한 번 보내는
  주소(/ai/send/). 그 연결을 끊거나 비밀번호를 바꾸면 남은 주소도 바로 못 씀
"""
import base64
import binascii
import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time
from datetime import datetime, timedelta
from html import escape
from urllib.parse import quote, urlencode, urlparse

import accounts
import claude_files
import localai
import localai_blender
from config import log_msg, short_err
from storage import _db, _get_meta, _now

PROTOCOLS = ('2025-11-25', '2025-06-18', '2025-03-26')
SCOPE = 'localai'
CALLBACKS = ('https://claude.ai/api/mcp/auth_callback', 'https://claude.com/api/mcp/auth_callback')
LOOPBACK_HOSTS = ('localhost', '127.0.0.1', '::1')
ACCESS_SECONDS = 3600
IDLE_DAYS = 180
CODE_SECONDS = 300
PENDING_SECONDS = 900
PENDING_MAX = 200
GET_SECONDS = 900             # 만든 파일을 받는 주소를 쓸 수 있는 시간
SHOW_BYTES = 700 * 1024       # check_upload가 Claude에게 보여 주는 사진을 모두 더한 크기
RETRY_SECONDS = 120           # 갱신 답을 못 받은 Claude가 바로 앞 갱신 키로 다시 물어도 되는 시간
WAIT_SECONDS = 45             # NAS의 역방향 프록시가 60초에 끊으므로 그 전에 답하고, 덜 됐으면 get_result로 이어서
PRINT_CM = 10                 # STL의 가장 긴 쪽 (pc_agent/agent.py의 PRINT_MM)
TILTED = 'It came out leaning by {} degrees and was stood upright; if the lean was wanted, call generate_3d_model again with upright false. '
ID_RE = re.compile(r'[0-9a-f]{32}')

_lock = threading.Lock()
_pending, _codes = {}, {}     # 허락을 기다리는 요청 {번호: …}, 아직 바꾸지 않은 코드 {sha256: …}


class OAuthError(Exception):
    def __init__(self, code, why, status=400):
        super().__init__(why)
        self.code, self.why, self.status = code, why, status


class Gone(Exception):
    """더 쓸 수 없는 파일 주소. 글은 사용자에게 그대로 보여 줌"""


def _sha(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def _secret():
    """등록 번호와 허락 화면에 서명하는 값 (처음 한 번 만듦)"""
    with _db() as conn:
        got = _get_meta(conn, 'claude_link_secret')
        if not got:
            with conn:
                conn.execute("INSERT OR IGNORE INTO meta(key, value) VALUES('claude_link_secret', ?)", (secrets.token_hex(32),))
            got = _get_meta(conn, 'claude_link_secret')
    return got.encode()


def _sign(*parts):
    return hmac.new(_secret(), '\n'.join(parts).encode('utf-8'), hashlib.sha256).hexdigest()[:40]


# ==========================================
# 안내 문서 (Claude가 로그인 방법을 찾는 곳)
# ==========================================
def resource_metadata(base):
    return {'resource': base + '/mcp', 'authorization_servers': [base], 'scopes_supported': [SCOPE],
            'bearer_methods_supported': ['header'], 'resource_name': '내 PC의 로컬 AI'}


def server_metadata(base):
    return {'issuer': base, 'authorization_endpoint': base + '/oauth/authorize', 'token_endpoint': base + '/oauth/token',
            'registration_endpoint': base + '/oauth/register', 'scopes_supported': [SCOPE], 'response_types_supported': ['code'],
            'grant_types_supported': ['authorization_code', 'refresh_token'], 'code_challenge_methods_supported': ['S256'],
            'token_endpoint_auth_methods_supported': ['none'], 'authorization_response_iss_parameter_supported': True}


# ==========================================
# 등록: 돌려보낼 주소가 Claude의 것일 때만. 서버에 쌓아 두지 않고 내용과 서명을 번호에 담음
# ==========================================
def _loopback(uri):
    """이 기기에서 도는 Claude Code의 주소면 포트를 뺀 모양, 아니면 None (포트는 켤 때마다 달라서 견주지 않음, RFC 8252)"""
    try:
        u = urlparse(uri)
        port_ok = u.port is None or u.port > 0
    except ValueError:
        return None
    if u.scheme != 'http' or u.hostname not in LOOPBACK_HOSTS or u.username or u.password or not port_ok or u.query or u.fragment or u.params:
        return None
    return f'http://{u.hostname}{u.path}' if re.fullmatch(r'(?:/[A-Za-z0-9_-]+){1,4}', u.path) else None


def _callback(uri):
    """받아 주는 주소면 견줄 모양, 아니면 None"""
    if not isinstance(uri, str) or len(uri) > 300:
        return None
    return uri if uri in CALLBACKS else _loopback(uri)


def register(body):
    uris = body.get('redirect_uris')
    if not isinstance(uris, list) or not 1 <= len(uris) <= 5 or any(_callback(u) is None for u in uris):
        raise OAuthError('invalid_redirect_uri', 'Only Claude callback URLs are accepted.')
    name = ' '.join(str(body.get('client_name') or 'Claude').split())[:40]
    packed = base64.urlsafe_b64encode(json.dumps({'r': uris, 'n': name}, ensure_ascii=False).encode()).decode().rstrip('=')
    return {'client_id': f"{packed}.{_sign('client', packed)}", 'client_id_issued_at': int(time.time()), 'client_name': name,
            'redirect_uris': uris, 'grant_types': ['authorization_code', 'refresh_token'], 'response_types': ['code'],
            'token_endpoint_auth_method': 'none', 'scope': SCOPE}


def _client(client_id):
    packed, _, sign = str(client_id or '').partition('.')
    if not packed or len(packed) > 3000 or not hmac.compare_digest(sign.encode(), _sign('client', packed).encode()):
        raise OAuthError('invalid_client', 'Unknown client.', 401)
    try:
        return json.loads(base64.urlsafe_b64decode(packed + '=' * (-len(packed) % 4)))
    except (ValueError, binascii.Error):
        raise OAuthError('invalid_client', 'Unknown client.', 401) from None


# ==========================================
# 허락 받기
# ==========================================
def _add(uri, **params):
    return uri + '?' + urlencode({k: v for k, v in params.items() if v})


def authorize(q, base):
    """Claude가 보낸 허락 요청을 확인하고 번호를 붙여 둠. 돌려보낼 주소를 믿을 수 없으면 OAuthError (그 주소로 보내지 않음),
    그 밖의 잘못은 {'redirect': 오류를 담은 Claude 주소}, 맞으면 {'id': 번호}"""
    client = _client(q.get('client_id'))
    uri = q.get('redirect_uri')
    shape = _callback(uri)
    if shape is None or shape not in [_callback(u) for u in client['r']]:
        raise OAuthError('invalid_request', 'redirect_uri does not match.')
    state = str(q.get('state') or '')[:2000]

    def refuse(code):
        return {'redirect': _add(uri, error=code, state=state, iss=base)}
    if q.get('response_type') != 'code':
        return refuse('unsupported_response_type')
    if q.get('code_challenge_method') != 'S256' or not re.fullmatch(r'[A-Za-z0-9_-]{43}', q.get('code_challenge') or ''):
        return refuse('invalid_request')
    if q.get('resource') and q['resource'].rstrip('/') not in (base + '/mcp', base):
        return refuse('invalid_target')
    number = secrets.token_hex(16)
    with _lock:
        now = time.time()
        for k in [k for k, p in _pending.items() if p['until'] < now]:
            del _pending[k]
        while len(_pending) >= PENDING_MAX:
            del _pending[next(iter(_pending))]
        _pending[number] = {'until': now + PENDING_SECONDS, 'client_id': q['client_id'], 'name': client['n'], 'uri': uri, 'state': state,
                            'challenge': q['code_challenge'], 'base': base}
    return {'id': number}


def pending(number):
    with _lock:
        p = _pending.get(number)
    return p if p and p['until'] > time.time() else None


def consent_page(number, p, session, name):
    """허락 화면 (HTML). session: 로그인 쿠키 값 (다른 사이트가 몰래 누르지 못하게 서명에 넣음)"""
    host = urlparse(p['uri']).hostname
    where = '이 기기에서 실행 중인 프로그램 (Claude Code)' if host in LOOPBACK_HOSTS else host
    return f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex"><title>Claude 연결 허락</title>
<style>:root{{color-scheme:light dark;--bg:#F4F5F7;--card:#fff;--text:#111827;--muted:#525A66;--line:#E5E7EB;--go:#2563EB}}
@media(prefers-color-scheme:dark){{:root{{--bg:#0F1115;--card:#181B21;--text:#E8EAED;--muted:#9BA3B0;--line:#2C313A}}}}
*{{box-sizing:border-box}}body{{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;padding:20px;background:var(--bg);color:var(--text);
font:15px/1.6 'Noto Sans KR',system-ui,-apple-system,'Apple SD Gothic Neo','Malgun Gothic',sans-serif}}
main{{width:100%;max-width:420px;background:var(--card);border:1px solid var(--line);border-radius:16px;padding:26px 24px}}
h1{{margin:0 0 12px;font-size:19px}}p{{margin:0 0 12px}}ul{{margin:0 0 14px;padding-left:20px}}
dl{{margin:0 0 14px;padding:12px 14px;border:1px solid var(--line);border-radius:10px;font-size:13.5px}}dt{{color:var(--muted)}}dd{{margin:0 0 6px;font-weight:700;overflow-wrap:anywhere}}dd:last-child{{margin:0}}
.note{{color:var(--muted);font-size:13px}}form{{display:flex;gap:8px;margin-top:18px}}
button{{flex:1;height:46px;border-radius:10px;border:1px solid var(--line);background:transparent;color:inherit;font:inherit;font-weight:700;cursor:pointer}}
button.go{{background:var(--go);border-color:var(--go);color:#fff}}</style></head>
<body><main><h1>Claude가 내 PC의 로컬 AI를 쓰도록 허락할까요?</h1>
<p>허락하면 이 Claude가 할 수 있는 일:</p>
<ul><li>집 PC 켜기 · 절전 · 종료</li><li>로컬 AI 켜기 · 끄기</li><li>대화 · 그림 · 영상 · 소리 · 3D · 도트 만들기</li><li>만든 파일을 받는 주소와, 사진 · 문서를 보내는 주소 만들기</li></ul>
<dl><dt>돌아갈 곳</dt><dd>{escape(where)}</dd><dt>로그인한 사람</dt><dd>{escape(name)}</dd></dl>
<p class="note">방금 직접 Claude에서 '연결'을 누른 것이 아니면 거절해 주세요. 허락한 뒤에도 대시보드의 로컬 AI 화면에서 끊을 수 있어요.</p>
<form method="post" action="/oauth/go/{number}"><input type="hidden" name="check" value="{_sign('consent', number, session)}">
<button name="answer" value="no">거절</button><button class="go" name="answer" value="yes">허락</button></form></main></body></html>"""


def consent_csp(p):
    """허락 화면의 보안 정책: 스크립트 없음, 답을 보낸 뒤 그 Claude 주소로만 넘어감"""
    u = urlparse(p['uri'])
    return ("default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'; "
            f"form-action 'self' {u.scheme}://{u.netloc}")


def decide(number, session, user_id, form):
    """허락 화면의 답 → 돌아갈 주소"""
    if not hmac.compare_digest(str(form.get('check') or '').encode(), _sign('consent', number, session).encode()):
        raise OAuthError('access_denied', '화면이 오래됐어요. Claude에서 연결을 다시 눌러 주세요.', 403)
    with _lock:
        p = _pending.pop(number, None)
    if not p or p['until'] < time.time():
        raise OAuthError('access_denied', '시간이 지났어요. Claude에서 연결을 다시 눌러 주세요.', 410)
    if form.get('answer') != 'yes':
        return _add(p['uri'], error='access_denied', state=p['state'], iss=p['base'])
    code = secrets.token_urlsafe(32)
    with _lock:
        now = time.time()
        for k in [k for k, c in _codes.items() if c['until'] < now]:
            del _codes[k]
        _codes[_sha(code)] = {**p, 'until': now + CODE_SECONDS, 'user_id': user_id}
    log_msg(f"[Claude 연결] 허락함: {p['name']} ({urlparse(p['uri']).hostname})")
    return _add(p['uri'], code=code, state=p['state'], iss=p['base'])


# ==========================================
# 키 주고받기
# ==========================================
def _user_row(conn, user_id):
    row = conn.execute("SELECT * FROM ledger_users WHERE id = ?", (user_id,)).fetchone()
    return row if row and row['status'] == 'approved' and (row['is_admin'] or row['is_manager']) else None


def _mark(row):
    return _sha('pw:' + (row['pw_hash'] or ''))


def _keys():
    access, refresh = 'lai_' + secrets.token_urlsafe(32), 'lar_' + secrets.token_urlsafe(32)
    return access, refresh, {'access_token': access, 'token_type': 'Bearer', 'expires_in': ACCESS_SECONDS, 'refresh_token': refresh, 'scope': SCOPE}


def token(form):
    """/oauth/token: 코드 → 키, 갱신 키 → 새 키"""
    _client(form.get('client_id'))
    if form.get('grant_type') == 'authorization_code':
        return _from_code(form)
    if form.get('grant_type') == 'refresh_token':
        return _from_refresh(form)
    raise OAuthError('unsupported_grant_type', 'Use authorization_code or refresh_token.')


def _from_code(form):
    with _lock:
        c = _codes.pop(_sha(form.get('code') or ''), None)     # 맞든 틀리든 한 번만
    verifier = form.get('code_verifier') or ''
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
    if (not c or c['until'] < time.time() or c['client_id'] != form.get('client_id') or c['uri'] != form.get('redirect_uri')
            or not 43 <= len(verifier) <= 128 or not hmac.compare_digest(challenge, c['challenge'])):
        raise OAuthError('invalid_grant', 'The code is invalid or expired.')
    if form.get('resource') and form['resource'].rstrip('/') not in (c['base'] + '/mcp', c['base']):
        raise OAuthError('invalid_target', 'Unknown resource.')
    access, refresh, reply = _keys()
    now, stamp = int(time.time()), _now()
    with _db() as conn, conn:
        user = _user_row(conn, c['user_id'])
        if not user:
            raise OAuthError('invalid_grant', 'The user is no longer allowed.')
        conn.execute("""INSERT INTO claude_links(user_id, client_id, client_name, host, pw_mark, access_hash, access_until, refresh_hash,
                                                 refreshed_at, created_at, last_used) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                     (user['id'], _sha(c['client_id']), c['name'], urlparse(c['uri']).hostname, _mark(user), _sha(access), now + ACCESS_SECONDS,
                      _sha(refresh), now, stamp, stamp))
    return reply


def _from_refresh(form):
    given, now = _sha(form.get('refresh_token') or ''), int(time.time())
    access, refresh, reply = _keys()
    with _db() as conn, conn:
        conn.execute("BEGIN IMMEDIATE")                        # 같은 키로 동시에 물어도 하나씩
        link = conn.execute("SELECT * FROM claude_links WHERE refresh_hash = ? OR old_refresh = ?", (given, given)).fetchone()
        if link and link['client_id'] == _sha(form.get('client_id') or '') and _link_user(conn, link):
            if link['refresh_hash'] == given or now - link['refreshed_at'] <= RETRY_SECONDS:
                conn.execute("""UPDATE claude_links SET access_hash = ?, access_until = ?, refresh_hash = ?, old_refresh = ?, refreshed_at = ?, last_used = ?
                                WHERE id = ?""", (_sha(access), now + ACCESS_SECONDS, _sha(refresh), given, now, _now(), link['id']))
                return reply
            # 이미 바꾼 옛 키를 한참 뒤에 누가 다시 씀: 새어 나갔을 수 있으므로 연결을 끊음
            conn.execute("DELETE FROM claude_links WHERE id = ?", (link['id'],))
            log_msg(f"[Claude 연결] 옛 갱신 키가 다시 쓰여 연결을 끊음: {link['client_name']}", "WARN")
    raise OAuthError('invalid_grant', 'The refresh token is no longer valid.')


def _link_user(conn, link):
    """그 연결을 허락한 사람 (아직 관리자이고, 비밀번호가 그대로이고, 오래 비워 두지 않았을 때)"""
    row = _user_row(conn, link['user_id'])
    old = (datetime.now() - timedelta(days=IDLE_DAYS)).strftime('%Y-%m-%d %H:%M:%S')
    return row if row and hmac.compare_digest(_mark(row), link['pw_mark']) and link['last_used'] >= old else None


def user_for(header):
    """'Bearer 키' → 그 사람 (accounts.public_user에 이 연결의 번호 link_id를 더함), 못 쓰는 키면 None"""
    kind, _, key = (header or '').partition(' ')
    if kind.lower() != 'bearer' or not key.startswith('lai_') or len(key) > 200:
        return None
    with _db() as conn:
        link = conn.execute("SELECT * FROM claude_links WHERE access_hash = ?", (_sha(key),)).fetchone()
        if not link or link['access_until'] < time.time():
            return None
        row = _link_user(conn, link)
        if not row:
            return None
        if link['last_used'][:16] != _now()[:16]:
            with conn:
                conn.execute("UPDATE claude_links SET last_used = ? WHERE id = ?", (_now(), link['id']))
        return {**accounts.public_user(conn, row), 'link_id': link['id']}


def links(user_id):
    with _db() as conn:
        rows = conn.execute("SELECT * FROM claude_links WHERE user_id = ? ORDER BY last_used DESC", (user_id,)).fetchall()
        return [{'id': r['id'], 'name': r['client_name'], 'host': '이 기기' if r['host'] in LOOPBACK_HOSTS else r['host'],
                 'created_at': r['created_at'], 'last_used': r['last_used']} for r in rows if _link_user(conn, r)]


def unlink(user_id, link_id):
    with _db() as conn, conn:
        conn.execute("DELETE FROM claude_links WHERE id = ? AND user_id = ?", (link_id, user_id))


# ==========================================
# 파일을 주고받는 주소: 번호들과 서명만 담고 서버에 따로 적어 두지 않음
# ==========================================
def _ticket(kind, *numbers):
    body = '-'.join(str(n) for n in numbers)
    return f'{body}-{_sign(kind, body)}'


def _open_ticket(kind, ticket):
    """서명이 맞고 그 연결이 아직 살아 있으면 (허락한 사람 id, 나머지 번호들). 첫 번호는 늘 연결 번호"""
    body, _, sign = ticket.rpartition('-')
    if not hmac.compare_digest(sign.encode(), _sign(kind, body).encode()):
        raise Gone('주소가 올바르지 않아요. Claude에게 주소를 다시 만들어 달라고 해 주세요.')
    link_id, *numbers = body.split('-')
    with _db() as conn:
        link = conn.execute("SELECT * FROM claude_links WHERE id = ?", (int(link_id),)).fetchone()
        row = _link_user(conn, link) if link else None
    if not row:
        raise Gone('Claude 연결을 끊어서 더 쓸 수 없는 주소예요.')
    return row['id'], numbers


def download(ticket, name):
    """받기 주소 → (경로, 형식, 받을 때의 이름)"""
    user_id, (until, message_id) = _open_ticket('get', ticket)
    if int(until) < time.time():
        raise Gone('시간이 지난 주소예요. Claude에게 주소를 다시 만들어 달라고 해 주세요.')
    found = localai.file_path(user_id, int(message_id), name)
    if not found:
        raise Gone('지워졌거나 없는 파일이에요.')
    return found[0], found[1], f'local-ai-{message_id}-{name}'


def send_box(ticket):
    """보내기 주소 → 상자 번호 (claude_files)"""
    return _open_ticket('send', ticket)[1][0]


# ==========================================
# MCP: 도구 목록과 부르기
# ==========================================
INSTRUCTIONS = (
    "These tools run on the user's own home PC. The PC and its AI are normally off to save power. chat and the tools that make something "
    "switch on whatever they need by themselves, so do not call turn_on_pc or start_ai first. Waking the PC can take up to "
    "3 minutes. Each call returns within about 45 seconds: when the result says the job is still running, call get_result with its job_id "
    "until it is done. The AI switches itself off after 30 idle minutes (sooner in away mode, and the PC then goes to sleep too). Every result is also kept on the user's dashboard; give them the link. "
    "Results come back as small previews: get_files gives the original files, to save where you work or for the user to download. To use the user's own photo, document or 3D file, "
    "call get_upload_link and pass its upload_id on.")


def _tool(name, title, description, /, read=False, destructive=False, required=(), **props):
    return {'name': name, 'title': title, 'description': description,
            'inputSchema': {'type': 'object', 'properties': props, 'required': list(required), 'additionalProperties': False},
            'annotations': {'title': title, 'readOnlyHint': read, 'destructiveHint': destructive, 'openWorldHint': False}}


_JOB = {'type': 'integer', 'description': 'job_id from an earlier result'}
_UPLOAD = {'type': 'string', 'description': "upload_id from get_upload_link: use the user's own photo"}
_PHOTO = {'type': 'integer', 'description': 'With upload_id: which photo, counted from 1. Leave out when only one was sent'}
_SHAPE = {'type': 'string', 'enum': list(localai.SHAPES), 'default': 'square'}
TOOLS = [
    _tool('get_status', 'PC와 AI 상태 보기', "Whether the home PC and its local AI are on, GPU memory in use, and whether someone is using the PC now.", read=True),
    _tool('turn_on_pc', 'PC 켜기', 'Wakes the home PC over the network without starting the AI. Takes from a few seconds (sleep) to about 2 minutes (shut down).'),
    _tool('start_ai', '로컬 AI 켜기', 'Starts the local AI (waking the PC if needed) without giving it a job. Uses GPU memory until it is stopped or idle for 30 minutes.'),
    _tool('stop_ai', '로컬 AI 끄기', 'Stops the local AI and frees GPU memory. The PC stays on. Cancels jobs that are still running.', destructive=True),
    _tool('turn_off_pc', 'PC 끄기', 'Puts the home PC to sleep, or shuts it down. Only when the user asked for it. Check get_status first: if someone is using the '
          'PC, tell the user and ask before going on. Prefer sleep, which keeps open windows and wakes quickly.', destructive=True, required=('mode',),
          mode={'type': 'string', 'enum': ['sleep', 'shutdown']}),
    _tool('chat', '로컬 AI에게 묻기', 'Asks the local language model (Gemma, 12B) one question and returns its answer. It does not see this conversation, so put everything it needs in the prompt.',
          required=('prompt',), prompt={'type': 'string', 'maxLength': localai.MAX_TEXT}, system={'type': 'string', 'description': 'Optional instructions for the model'},
          upload_id={'type': 'string', 'description': 'upload_id from get_upload_link: the model reads all photos and documents that were sent. Of a very long document it reads the parts that match the prompt'}),
    _tool('generate_image', '그림 만들기', 'Draws a picture on the home PC (FLUX). Returns a preview and a job_id that edit_image and generate_video accept.', required=('prompt',),
          prompt={'type': 'string', 'description': 'Detailed description, best in English', 'maxLength': localai.MAX_TEXT}, shape=_SHAPE),
    _tool('edit_image', '그림 고치기', "Changes a picture made earlier with these tools (job_id) or the user's own photo (upload_id). Up to 3 pictures can be combined: the one from job_id "
          'comes first, then the photos in the order they were sent.', required=('prompt',), job_id=_JOB, upload_id=_UPLOAD, photo=_PHOTO,
          prompt={'type': 'string', 'description': 'What to change, best in English', 'maxLength': localai.MAX_TEXT}),
    _tool('generate_video', '영상 만들기', 'Makes a 5 second video on the home PC (Wan). Takes a few minutes. Give job_id to start from a picture made earlier, or upload_id to start from the user\'s own photo.', required=('prompt',),
          prompt={'type': 'string', 'description': 'Detailed description of the scene and motion, best in English', 'maxLength': localai.MAX_TEXT}, job_id=_JOB, upload_id=_UPLOAD, photo=_PHOTO),
    _tool('generate_music', '음악 만들기', 'Makes a song with singing or instrumental music on the home PC (ACE Music). Takes about a minute. You cannot hear the result; the user '
          'plays it on the dashboard.', required=('prompt',),
          prompt={'type': 'string', 'description': 'Genre, mood, tempo, key, instruments and, for a song, the voice and its language. Best in English. No lyrics here.',
                  'maxLength': localai.MAX_SOUND_TEXT},
          lyrics={'type': 'string', 'description': 'For a song: the lyrics, with [Verse 1], [Chorus] and [Outro] on their own lines, about one short line per 7 seconds. '
                  'Empty string for instrumental music. Leave out to let the local model decide and write them.', 'maxLength': localai.MAX_LYRICS},
          seconds={'type': 'integer', 'description': 'Longest length in seconds. The music may end earlier.', 'minimum': localai.SOUNDS['music'][0],
                   'maximum': localai.SOUNDS['music'][1], 'default': 60}),
    _tool('generate_sound_effect', '효과음 만들기', 'Makes a sound effect or ambient sound on the home PC (Stable Audio), not music or speech. Takes some seconds. You cannot hear the '
          'result; the user plays it on the dashboard.', required=('prompt',),
          prompt={'type': 'string', 'description': 'What is heard, where and how close, best in English', 'maxLength': localai.MAX_SOUND_TEXT},
          seconds={'type': 'integer', 'description': 'Longest length in seconds. Silence at the end is cut.', 'minimum': localai.SOUNDS['sfx'][0],
                   'maximum': localai.SOUNDS['sfx'][1], 'default': 10}),
    _tool('generate_3d_model', '3D 모델 만들기', 'Makes a 3D model of one object or character on the home PC (Pixal3D). Give job_id to turn a picture made earlier into 3D, upload_id for the user\'s own photo, or a '
          'prompt to draw a picture first and turn that into 3D. Takes 2 to 4 minutes. Returns four views; the user can turn the model and download it (GLB, .blend for '
          'Blender, and STL for 3D printing) on the dashboard. The shape is a plausible guess, not exact dimensions. To try again, call it with the job_id of the 3D result.',
          prompt={'type': 'string', 'description': 'What to make, best in English: the subject, pose, materials and colours. Ignored when a picture is given.', 'maxLength': localai.MAX_TEXT}, job_id=_JOB, upload_id=_UPLOAD, photo=_PHOTO,
          detail={'type': 'string', 'enum': list(localai.DETAILS), 'default': localai.DETAILS[0], 'description': 'fine takes about 3 minutes, fast about 2'},
          upright={'type': 'boolean', 'default': True, 'description': 'Stands a model that came out tilted (from a photo taken from above) on its flat base. false keeps the pose, for a subject that leans on purpose'},
          parts={'type': 'string', 'maxLength': 20, 'description': 'Only with the job_id of find_3d_parts: the numbers of the objects to build separately, such as "1,3". The body and each object are built on their own, '
                 'a skeleton is added and the objects are attached to it. Takes about 5 minutes and 1 to 2 more per object. detail and upright come from find_3d_parts then.'}),
    _tool('find_3d_parts', '3D 부품 나누기', 'First step for a 3D character whose backpack, weapon, shield, lantern or hat should be separate pieces that can be moved or taken off. Finds the objects the character '
          'carries in a picture and draws each one alone. Takes about a minute. Returns the numbered list and the drawings, in the same order. Show them to the user, then call generate_3d_model with this job_id and parts. '
          'To change the list or a drawing, call this again with the job_id of its result and the change in prompt, such as "make the backpack brown leather" or "leave out the goggles".',
          prompt={'type': 'string', 'description': 'What character to draw first, best in English. With the job_id of an earlier find_3d_parts: the change, at most %d characters.' % localai.MAX_CHANGE, 'maxLength': localai.MAX_TEXT}, job_id=_JOB, upload_id=_UPLOAD, photo=_PHOTO,
          detail={'type': 'string', 'enum': list(localai.DETAILS), 'default': localai.DETAILS[0], 'description': 'How fine the body will be built'},
          upright={'type': 'boolean', 'default': True, 'description': 'Stands a body that came out tilted on its feet'}),
    _tool('generate_pixel_art', '도트 만들기', 'Makes pixel art on the home PC: four versions of one item or character, each as a transparent PNG at 32, 48 and 64 pixels, all in the same fixed palette. Takes about '
          'a minute. Give a prompt, or job_id or upload_id to redraw a picture as pixel art. Show the four to the user and let them choose; get_files gives the PNG files.', required=('what',),
          what={'type': 'string', 'enum': list(localai.DOT_KINDS), 'description': 'item: one object. hero: a character standing and facing the viewer, which animate_pixel_walk can make walk'},
          prompt={'type': 'string', 'description': 'What to draw, best in English. No style words are needed. With a picture: optional, what to change', 'maxLength': localai.MAX_TEXT}, job_id=_JOB, upload_id=_UPLOAD, photo=_PHOTO),
    _tool('animate_pixel_walk', '도트 걷게 하기', 'Makes a pixel art character walk: 8 frames of 64x64 pixels per direction, as a sprite sheet and GIFs. First call it with the job_id of a generate_pixel_art hero and pick: '
          'that makes right and left in about 3 minutes. Then, with the job_id of that walk: without redo it adds the other six directions (about 10 minutes), with redo it makes only that direction again (about 3 minutes).',
          required=('job_id',), job_id=_JOB, pick={'type': 'integer', 'description': 'With the job_id of the pixel art: which version, 1 to 4'},
          redo={'type': 'string', 'enum': list(localai.WALK_AGAIN), 'description': 'With the job_id of a walk: the direction to make again. Its mirrored side changes with it'}),
    _tool('run_in_blender', '블렌더로 만들기·고치기', "Runs your Python script in Blender 5.3 on the home PC, to build a 3D scene or change one. Without job_id it starts from an empty scene (metres, Z up). With the job_id of an earlier "
          "result, also one of generate_3d_model, it opens that scene and the script changes it. Use this for exact shapes and sizes; use generate_3d_model for organic things such as creatures. When the script ends, the scene is "
          "saved for you as .blend, .glb and .stl and shown from the front corner and four sides in neutral light, usually within 20 to 60 seconds. So do not save, export or render in the script. "
          "What the script prints comes back, and so do the visible objects with their sizes, or the error with its line number. "
          "Tips: the front faces -Y; name objects clearly, so that later scripts can find them; name a ground plane 'floor' to keep it out of the framing; put each change in a new call instead of building everything again. "
          'The script is locked in: no internet, no access to the files of the PC, 10 minutes and 12 GB of memory at most.', required=('script', 'title'),
          script={'type': 'string', 'maxLength': localai_blender.MAX_SCRIPT, 'description': 'Python for Blender 5.3 (bpy), as one complete script. Already defined: bpy, mathutils, Vector, math, np (numpy), FILES (paths of the 3D files from upload_id, '
                  'which are already in the scene, each in a collection with the name of its file) and OUT (a folder: up to 6 png, jpg, webp, gif, mp4, glb, stl, blend, fbx or obj files that the script saves there are returned too)'},
          title={'type': 'string', 'maxLength': localai_blender.MAX_TITLE, 'description': "Shown to the user on the dashboard, a few words in the user's language. First call: the name of the thing, such as 나무 의자. Later calls: what changes, such as 다리 8cm 늘림"},
          job_id={'type': 'integer', 'description': 'job_id of the scene to change. With the job_id of a failed run_in_blender it starts again from the scene that one started from'},
          upload_id={'type': 'string', 'description': "upload_id from get_upload_link: puts the user's own .blend, .glb, .fbx, .obj or .stl files into the scene before the script runs"}),
    _tool('repair_3d_model', '3D 모델 고치기', "Finds and repairs defects of one GLB model on the home PC with a ready-made tool: small holes, floating bits and inside-out parts. Prefer it to writing a repair script for run_in_blender: it needs no code. "
          "With the high-detail original (source) it also rebuilds the shape and its textures from that, which removes dark blotches, torn surfaces and lost detail; without source it cannot do that. With faces and no source it makes the model lighter. "
          'It measures before and after and keeps the old model unless the new one is clearly better. The original file is never changed. The local vision model also looks at the pictures and lists the defects it sees, but it can be wrong. The picture shows before (top) and after (bottom): look at it before you tell the user that it is fixed. '
          'Usually takes 1 to 4 minutes. Models with bones or animation, and textures in separate files, are not supported.',
          job_id={'type': 'integer', 'description': 'job_id of the 3D model to repair, from generate_3d_model, run_in_blender or repair_3d_model'},
          upload_id={'type': 'string', 'description': 'upload_id from get_upload_link, with the .glb to repair and, if there is one, its high-detail original'},
          source={'type': 'string', 'description': 'File name of the high-detail original among the uploaded files. Needed when two files were sent'},
          faces={'type': 'integer', 'description': 'Number of faces to aim for. Without it: a little more than the model has now', 'minimum': localai_blender.FIX_FACES[0], 'maximum': localai_blender.FIX_FACES[1]},
          kind={'type': 'string', 'enum': list(localai_blender.FIX_KINDS), 'description': 'cloth for thin layers such as clothes, solid for the rest. Found out by itself when left out'},
          check={'type': 'boolean', 'default': False, 'description': 'Only measure, change nothing'},
          title={'type': 'string', 'maxLength': localai_blender.MAX_TITLE, 'description': "Shown to the user on the dashboard, a few words in the user's language"}),
    _tool('render_blender_scene', '블렌더 그림 뽑기', 'Renders one picture of a 3D scene on the home PC (Blender Cycles) without changing the scene: from run_in_blender or generate_3d_model. Use it to check a detail, or for a finished picture. Takes 10 to 60 seconds. '
          'The result is a picture that edit_image and generate_video accept.', required=('job_id',), job_id=_JOB,
          view={'type': 'string', 'enum': list(localai_blender.VIEWS), 'default': 'corner', 'description': "Where to look from. corner is the front, a little from the right and above. left and right are the viewer's. camera uses the active camera of the scene"},
          turn={'type': 'integer', 'description': 'Instead of view: degrees around the scene, 0 for the front, 90 for the right (+X), 180 for the back', 'minimum': -360, 'maximum': 360},
          up={'type': 'integer', 'description': 'Instead of view: degrees above the horizon', 'minimum': -89, 'maximum': 89},
          focus={'type': 'string', 'maxLength': localai_blender.MAX_FOCUS, 'description': 'Frame only the objects with this in their name'},
          zoom={'type': 'integer', 'description': 'Percent. 200 shows the middle twice as large', 'minimum': 20, 'maximum': 2000, 'default': 100},
          light={'type': 'string', 'enum': list(localai_blender.LIGHTS), 'default': 'studio', 'description': 'studio: neutral light that shows the colours as they are. scene: the lights and the world of the scene'},
          shape=_SHAPE, quality={'type': 'string', 'enum': list(localai_blender.QUALITIES), 'default': 'fast', 'description': 'fast: 1024 pixels, to check. fine: 1920 pixels with little noise, for a finished picture'},
          transparent={'type': 'boolean', 'default': False, 'description': 'Transparent background'}),
    _tool('get_files', '원본 파일 받기', 'Lists the original files of a finished job with a download link for each. The links work for 15 minutes without a login. If you can run commands, use them to save the files where the user '
          'wants them; otherwise give the user the links. Anyone who has a link can download the file, so put them nowhere else.', read=True, required=('job_id',), job_id=_JOB),
    _tool('get_upload_link', '파일 보낼 주소 만들기', "Makes a one-time address for sending the user's own photos, documents and 3D files to the home PC, and an upload_id for the other tools. If the files are on a computer where you can run "
          'commands, send them yourself; otherwise the user opens the address and chooses them. It works for 10 minutes and closes as soon as the files are used.'),
    _tool('check_upload', '보낸 파일 확인하기', 'Shows which photos, documents and 3D files have arrived for an upload_id. Photos are numbered for the photo argument, and shown when they are small enough.', read=True,
          required=('upload_id',), upload_id={'type': 'string', 'description': 'upload_id from get_upload_link'}),
    _tool('get_result', '맡긴 일 결과 보기', 'Waits up to 45 seconds for a job and returns its result, or says that it is still running.', read=True, required=('job_id',), job_id=_JOB),
    _tool('cancel_job', '맡긴 일 취소', 'Cancels a job that is still running.', destructive=True, required=('job_id',), job_id=_JOB),
]
_BY_NAME = {t['name']: t for t in TOOLS}


def _check(spec, args):
    """도구 값 확인 (Claude에게 돌려줄 이유 또는 None)"""
    props = spec['inputSchema']['properties']
    for name in spec['inputSchema']['required']:
        if name not in args:
            return f'Missing argument: {name}'
    for name, value in args.items():
        rule = props.get(name)
        if not rule:
            return f'Unknown argument: {name}'
        if rule['type'] == 'integer' and type(value) is not int or rule['type'] == 'string' and not isinstance(value, str) or rule['type'] == 'boolean' and type(value) is not bool:
            return f"{name} must be a {rule['type']}"
        if 'enum' in rule and value not in rule['enum']:
            return f"{name} must be one of: {', '.join(rule['enum'])}"
    return None


def _text(text, error=False):
    return {'content': [{'type': 'text', 'text': text}], 'isError': error}


def _result(user, job_id, base):
    got = localai.wait(user['id'], job_id, WAIT_SECONDS)
    link = f'{base}/ai/#m{job_id}'
    if got['state'] == 'waiting':
        return _text(f"Still running (job_id {job_id}): {got['step']}. Call get_result with this job_id to keep waiting.")
    if got['state'] == 'cancelled':
        return _text(f'Job {job_id} was cancelled.', True)
    if (got['made'] or {}).get('repair') and got['state'] == 'error':
        return _text(f"Repair job {job_id} failed: {got['error']}" + (f"\n\n{got['text']}" if got['text'] else '') + '\n\nThe original is unchanged.', True)
    if got['mode'] == 'blender' and got['state'] == 'error':
        return _text(f"Blender job {job_id} failed: {got['error']}" + (f"\n\n{got['text']}" if got['text'] else '')
                     + (f"\n\nNo scene was saved; earlier results are unchanged. To try again, call run_in_blender with the whole corrected script and job_id {job_id}: it starts from the same scene as this one did. Files from upload_id have to be given again."
                        if (got['made'] or {}).get('kind') == 'blender' else ''), True)
    if got['state'] == 'error':
        return _text(f"Job {job_id} failed: {got['error']}", True)
    if not got['made']:
        return _text(got['text'] or '(empty answer)')
    if got['made']['kind'] in localai.SOUNDS:
        lyrics = got['made'].get('lyrics')
        return _text(f"{'Music' if got['made']['kind'] == 'music' else 'Sound effect'} ready (job_id {job_id}). The user can play and download it on the dashboard (login needed): {link}"
                     + (f'\n\nLyrics:\n{lyrics}' if lyrics else ''))
    video = got['made']['kind'] == 'video'
    if got['made']['kind'] == 'dots':
        out = _text(f"Pixel art ready (job_id {job_id}). The picture shows {got['made']['count']} versions, enlarged: 1 and 2 in the top row, 3 and 4 below. "
                    f"{'After the user chooses one, animate_pixel_walk with this job_id and pick makes it walk. ' if got['made']['what'] == 'hero' else ''}"
                    f"get_files gives the transparent PNG files. The user can also compare the sizes on the dashboard (login needed): {link}")
    elif got['made']['kind'] == 'walk':
        views = got['made']['views']
        out = _text(f"Walk ready (job_id {job_id}): {', '.join(views)}. The picture shows one direction per row, in this order. get_files gives the sprite sheet and a GIF per direction. "
                    f"{'' if len(views) == 8 else 'Call animate_pixel_walk with this job_id for the other directions. '}"
                    f"The user can watch it on the dashboard (login needed): {link}")
    elif got['made']['kind'] == 'parts':
        found = got['made']['parts']
        if not found:
            return _text(f'No separate objects were found (job_id {job_id}). Call find_3d_parts again with this job_id and name the object in prompt, or use generate_3d_model with this job_id to build it in one piece.')
        out = _text(f'Parts found (job_id {job_id}). The picture shows them in this order:\n' + '\n'.join(f"{i}. {p['name']} ({p['thing']}, {p['place'].replace('_', ' ')}): {p['look']}" for i, p in enumerate(found, 1))
                    + f"\nNothing is built yet. After the user agrees, call generate_3d_model with job_id {job_id} and parts. The user can also choose on the dashboard (login needed): {link}")
    elif got['made']['kind'] == 'model':
        built = got['made'].get('pieces')
        out = _text(f"3D model ready (job_id {job_id}). The picture shows it from the front, its left side (top row), the back and its right side (bottom row). "
                    f"{TILTED.format(round(got['made']['tilt'])) if got['made'].get('tilt', 0) >= 1 else ''}"
                    f"{'Built from separate pieces: body, ' + ', '.join(built) + (', attached to a skeleton. ' if got['made'].get('bones') else '. ') if built else ''}"
                    f"The user can turn it and download it as GLB, {'.blend ' if 'model.blend' in got['files'] else ''}or STL (longest side {PRINT_CM} cm) on the dashboard (login needed): {link}")
    elif got['made'].get('fix'):
        out = _text(_fix_text(got, job_id, link))
    elif got['made']['kind'] == 'blender':
        out = _text(_scene_text(got, job_id, link))
    else:
        out = _text(f"{'Video' if video else 'Picture'} ready (job_id {job_id}). "
                    f"{'This is its first frame. ' if video else ''}get_files gives the original. It is also on the user's dashboard (login needed): {link}")
    found = localai.file_path(user['id'], job_id, 'small.jpg')
    if found:
        with open(found[0], 'rb') as f:
            out['content'].append({'type': 'image', 'data': base64.b64encode(f.read()).decode(), 'mimeType': 'image/jpeg'})
    return out


def _fix_text(got, job_id, link):
    """3D 고치기: 바꿨는지, 흠 점수, 도구가 한 말"""
    fix = got['made']['fix']
    head = (f"Checked only, nothing was changed (job_id {job_id}). Defect score {fix['before']:g} (lower is better, 0 is clean)." if fix['check'] else
            f"Repaired (job_id {job_id}). Defect score {fix['before']:g} -> {fix['after']:g} (lower is better), {got['made']['faces']:,} faces (before {fix['faces']:,}). The picture shows before (top) and after (bottom)." if fix['changed'] else
            f"No version was clearly better, so the model was left as it is (job_id {job_id}). Defect score {fix['before']:g} (lower is better).")
    source = {'none': ' No high-detail original was given, so only holes, floating bits and inside-out parts could be repaired.', 'used': '',
              'unusable': ' The file given as source is a different model or could not be aligned, so it was not used.'}[fix['source']]
    eye = {None: '', True: " The local vision model looked at the pictures; what it saw is in the report under 'AI가 본 흠'. It misses thin cracks and sometimes names defects that are not there, so check them in the picture.",
           False: ' The local vision model could not look this time (reason in the report), so check the picture yourself.'}[fix.get('eye')]
    return (head + source + eye + f"\n\nReport of the tool (Korean):\n{got['text']}\n\nget_files gives {'the repaired' if fix['changed'] else 'the unchanged'} model.glb. run_in_blender with this job_id changes it further. "
            f"The user can turn it and download it on the dashboard (login needed): {link}")


def _scene_text(got, job_id, link):
    """블렌더로 만든 장면: 크기, 물체들, 코드가 한 말"""
    made = got['made']
    shape = lambda v: ' x '.join(f'{n:g}' for n in v)
    things = [f"- {o['name']}: {shape(o['size'])} at ({', '.join(f'{n:g}' for n in o['at'])})" + (f" (x{o['count']})" if o['count'] > 1 else '') for o in made.get('objects', ())]
    more = made.get('count', 0) - len(things)
    kinds = [k for k in ('blend', 'glb', 'stl') if f'model.{k}' in got['files']]
    return (f"Blender scene ready (job_id {job_id}). The picture shows it from the front corner (large), then from the front and the left (top row), the back and the right (bottom row).\n"
            f"Size {shape(made.get('size', ()))} m (X x Y x Z), {made.get('faces', 0):,} faces.\nVisible objects, size and centre in metres:\n" + '\n'.join(things) + (f'\n- and {more} more' if more > 0 else '')
            + (f"\n\nThe script printed:\n{got['text']}" if got['text'] else '')
            + f"\n\nTo change it, call run_in_blender with this job_id. render_blender_scene shows it from any angle. get_files gives {', '.join('.' + k for k in kinds)}."
            + ('' if 'glb' in kinds else ' It has too many faces or a problem that kept .glb from being made.')
            + f" The user can turn it and download it on the dashboard (login needed): {link}")


def _source_picture(user, job_id):
    """앞서 만든 그림 (원본이 붙일 수 있는 크기를 넘으면 미리보기). 3D는 그것을 만든 그림, 블렌더는 비스듬히 본 모습"""
    for name in ('image.png', 'preview.jpg', 'source.jpg', 'hero.jpg'):
        found = localai.file_path(user['id'], job_id, name)
        if found and os.path.getsize(found[0]) <= localai.MAX_PICTURE_BYTES:
            with open(found[0], 'rb') as f:
                return f.read()
    raise localai.LocalAIError('이 job_id에는 그림이 없어요.')


def _pictures(user, args, one=False):
    """그 도구에 쓸 그림들: 앞서 만든 그림(job_id), 받은 사진(upload_id, photo). one: 한 장만 쓰는 도구"""
    out = [_source_picture(user, args['job_id'])] if 'job_id' in args else []
    if 'upload_id' in args:
        out += claude_files.photos(user['id'], args['upload_id'], args.get('photo'))
    if one and len(out) > 1:
        raise localai.LocalAIError('그림 한 장만 쓸 수 있어요. job_id와 upload_id 가운데 하나만 주고, 받은 사진이 여러 장이면 photo로 번호를 골라 주세요.')
    return out


def _size(n):
    return f'{n / 1024 / 1024:.1f} MB' if n >= 1024 * 1024 else f'{max(1, round(n / 1024))} KB'


def _files_text(user, job_id, base):
    got = localai.message(user['id'], job_id)
    if got['state'] == 'waiting':
        return _text(f'Job {job_id} is still running. Call get_result first.')
    files = claude_files.listing(user['id'], job_id)
    if not files:
        return _text(f'Job {job_id} has no files.', True)
    where = f"{base}/ai/get/{_ticket('get', user['link_id'], int(time.time()) + GET_SECONDS, job_id)}"
    return _text(f'Files of job {job_id}. The links work for {GET_SECONDS // 60} minutes; call get_files again for new ones. To save one: curl -f -o NAME "LINK" (curl.exe in Windows PowerShell).\n'
                 + '\n'.join(f'- {name} ({about}, {_size(size)}): {where}/{name}' for name, about, size in files))


def _upload_text(user, base):
    box_id = claude_files.open_box(user['id'])
    link = f"{base}/ai/send/{_ticket('send', user['link_id'], box_id)}"
    mb = lambda n: n // 1024 // 1024
    return _text(f'upload_id: {box_id}\nThe address takes up to {localai.MAX_PICTURES} photos (JPG, PNG or WEBP, {mb(claude_files.MAX_PHOTO_BYTES)} MB each, {mb(claude_files.MAX_PHOTOS_BYTES)} MB together) and {localai.MAX_DOCS} documents '
                 f'({mb(claude_files.MAX_FILE_BYTES)} MB each; PDF, Word, Excel, PowerPoint, HWP, text) and {claude_files.MAX_MODELS} 3D files for run_in_blender and repair_3d_model ({mb(claude_files.MAX_MODEL_BYTES)} MB each; .blend, .glb, .fbx, .obj, .stl) for {claude_files.SEND_SECONDS // 60} minutes.\n'
                 f'If you can run commands where the files are, send each file with this command (keep the slash at the end of the address; curl.exe in Windows PowerShell):\ncurl -sS --fail-with-body -T "FILE" "{link}/"\n'
                 f'Otherwise give the user this link to choose the files, and wait until they say that they sent them: {link}\nThen call check_upload, or pass upload_id to another tool.')


def _arrived(user, box_id):
    got = claude_files.look(user['id'], box_id)
    if not got['files']:
        return _text('Nothing has arrived yet.' + ('' if got['state'] == 'open' else ' The address no longer works: call get_upload_link for a new one.'))
    out = _text('\n'.join([f"Photo {i}: {p['name']} ({_size(p['size'])})" for i, p in enumerate(got['photos'], 1)]
                          + [f"Document: {d['name']} ({_size(d['size'])}{'' if d['read']['all'] else '; long, so the local model reads the parts that match the question'})" for d in got['docs']]
                          + [f"3D file: {f['name']} ({_size(f['size'])}), for run_in_blender or repair_3d_model" for f in got['models']]
                          + (['The address is still open, so more files may come.'] if got['state'] == 'open' else [])))
    room = SHOW_BYTES
    for i, (p, path) in enumerate(zip(got['photos'], got['paths']), 1):
        if p['size'] <= room:
            room -= p['size']
            with open(path, 'rb') as f:
                out['content'] += [{'type': 'text', 'text': f'Photo {i}:'}, {'type': 'image', 'data': base64.b64encode(f.read()).decode(), 'mimeType': localai.FILE_TYPES[os.path.splitext(path)[1]]}]
    return out


def _status_text():
    s = localai.status(True)
    if not s['paired']:
        return 'The PC has not been paired with the dashboard yet.'
    pc = {'on': 'on', 'off': {'sleep': 'asleep', 'shutdown': 'shut down'}.get(s['power'], 'off'), 'waking': 'waking up', 'leaving': 'turning off'}[s['pc']]
    away = s['away']
    mode = '' if not away['on'] else f"Away mode: on, but not working yet ({away['problem']})" if away['problem'] else (
        f"Away mode: on. The PC goes to sleep after {away['minutes']} min unused and is woken automatically when you give it a job.")
    if s['pc'] != 'on' or s.get('problem'):
        return f"PC: {pc}" + (f" ({s['problem']})" if s.get('problem') else '') + (f'\n{mode}' if mode else '')
    gpu = s['gpu']
    left = s['ai'].get('off_in')
    return '\n'.join(filter(None, (
        'PC: on', f"AI: {s['ai']['state']}" + (f', switches off in {left // 60 + 1} min if unused' if left is not None else ''), mode,
        f"Blender jobs: {'on' if s['blender']['on'] else 'switched off (only the user can turn them on, on the dashboard)'}" + (f", but not working yet ({s['blender']['problem']})" if s['blender']['problem'] else ''),
        'A job is running.' if s['busy'] else '', f"GPU memory: {gpu['used'] / 1024:.1f} of {gpu['total'] / 1024:.1f} GB" if gpu['total'] else '',
        'Someone is signed in and using the PC screen right now.' if s['user_active'] else 'Nobody is using the PC screen.')))


def _call(user, name, args, base):
    ask = lambda mode, **k: _result(user, localai.ask(user['id'], mode, args.get('prompt', ''), source='claude', alone=True, **k)['message_id'], base)
    if name == 'get_status':
        return _text(_status_text())
    if name in ('turn_on_pc', 'start_ai'):
        with_ai = name == 'start_ai'
        localai.power_on(with_ai)
        until = time.time() + WAIT_SECONDS
        while time.time() < until:
            s = localai.status(True)
            if s['pc'] == 'on' and (not with_ai or s.get('ai', {}).get('state') == 'on'):
                return _text(_status_text())
            time.sleep(1)
        return _text('Still starting. Check again with get_status in a moment.\n' + _status_text())
    if name == 'stop_ai':
        localai.ai_off()
        return _text('The AI is stopping. The PC stays on.')
    if name == 'turn_off_pc':
        localai.power_off(args['mode'])
        return _text('The PC is going to sleep.' if args['mode'] == 'sleep' else 'The PC is shutting down. Unsaved windows can hold it up.')
    if name == 'get_files':
        return _files_text(user, args['job_id'], base)
    if name == 'get_upload_link':
        return _upload_text(user, base)
    if name == 'check_upload':
        return _arrived(user, args['upload_id'])
    if name == 'chat':
        pictures, docs = claude_files.for_chat(user['id'], args['upload_id']) if 'upload_id' in args else ((), ())
        return ask('chat', system=args.get('system'), pictures=pictures, docs=docs)
    if name == 'generate_image':
        return ask('image', shape=args.get('shape'))
    if name == 'edit_image':
        if 'job_id' not in args and 'upload_id' not in args:
            return _text('Give job_id or upload_id.', True)
        return ask('edit', pictures=_pictures(user, args))
    if name == 'generate_video':
        return ask('video', pictures=_pictures(user, args, True))
    if name == 'generate_music':
        return ask('music', lyrics=args.get('lyrics'), seconds=args.get('seconds'))
    if name == 'generate_sound_effect':
        return ask('sfx', seconds=args.get('seconds'))
    if name == 'find_3d_parts':
        options = {'detail': args.get('detail'), 'upright': args.get('upright', True)}
        if 'job_id' not in args:
            return ask('parts', pictures=_pictures(user, args, True), **options)
        if (localai.message(user['id'], args['job_id'])['made'] or {}).get('kind') == 'parts':
            return ask('parts', from_id=args['job_id'])
        args.pop('prompt', None)
        return ask('parts', pictures=_pictures(user, args, True), **options)
    if name == 'generate_3d_model' and 'parts' in args:
        if 'job_id' not in args or not re.fullmatch(r'\s*\d\s*(,\s*\d\s*)*', args['parts']):
            raise localai.LocalAIError('parts에는 find_3d_parts의 job_id와 "1,3" 같은 번호가 필요해요.')
        return ask('model', from_id=args['job_id'], picks=[int(n) for n in args['parts'].split(',')])
    if name == 'generate_3d_model':
        return ask('model', pictures=_pictures(user, args, True), detail=args.get('detail'), upright=args.get('upright', True))
    if name == 'generate_pixel_art':
        return ask('dots', what=args['what'], pictures=_pictures(user, args, True))
    if name == 'animate_pixel_walk':
        made = localai.message(user['id'], args['job_id'])['made'] or {}
        if made.get('kind') == 'walk' and 'redo' not in args and len(made.get('views', ())) == 8:
            return _text('All eight directions are already there. Use redo to make one of them again, or the job_id of the pixel art and pick for another version.', True)
        return ask('walk', from_id=args['job_id'], pick=args.get('pick'), view=args.get('redo'))
    if name == 'run_in_blender':
        files = claude_files.models(user['id'], args['upload_id']) if 'upload_id' in args else ()
        return _result(user, localai_blender.make(user['id'], args['script'], args['title'], args.get('job_id'), files)['message_id'], base)
    if name == 'repair_3d_model':
        files = claude_files.models(user['id'], args['upload_id']) if 'upload_id' in args else ()
        options = {k: args[k] for k in ('title', 'source', 'faces', 'kind', 'check') if k in args}
        return _result(user, localai_blender.fix(user['id'], from_id=args.get('job_id'), files=files, **options)['message_id'], base)
    if name == 'render_blender_scene':
        look = {k: args[k] for k in ('turn', 'up', 'zoom', 'focus', 'light', 'shape', 'quality', 'transparent') if k in args}
        return _result(user, localai_blender.picture(user['id'], args['job_id'], args.get('view', 'corner'), **look)['message_id'], base)
    if name == 'cancel_job':
        localai.cancel(user['id'], args['job_id'])
        return _text('Cancelled.')
    return _result(user, args['job_id'], base)


def handle(user, msg, base):
    """JSON-RPC 요청 하나 → 답 (알림이면 None)"""
    if not isinstance(msg, dict) or msg.get('jsonrpc') != '2.0' or not isinstance(msg.get('method'), str):
        return {'jsonrpc': '2.0', 'id': None, 'error': {'code': -32600, 'message': 'Invalid request'}}
    if 'id' not in msg:
        return None
    method, params = msg['method'], msg.get('params') if isinstance(msg.get('params'), dict) else {}
    answer = lambda result: {'jsonrpc': '2.0', 'id': msg['id'], 'result': result}
    fail = lambda code, why: {'jsonrpc': '2.0', 'id': msg['id'], 'error': {'code': code, 'message': why}}
    if method == 'initialize':
        wanted = params.get('protocolVersion')
        return answer({'protocolVersion': wanted if wanted in PROTOCOLS else PROTOCOLS[0], 'capabilities': {'tools': {}},
                       'serverInfo': {'name': 'yeye-local-ai', 'title': '내 PC의 로컬 AI', 'version': '1.0.0'}, 'instructions': INSTRUCTIONS})
    if method == 'ping':
        return answer({})
    if method == 'tools/list':
        return answer({'tools': TOOLS})
    if method != 'tools/call':
        return fail(-32601, 'Method not found')
    name, args = params.get('name'), params.get('arguments') or {}
    if name not in _BY_NAME or not isinstance(args, dict):
        return fail(-32602, 'Unknown tool')
    wrong = _check(_BY_NAME[name], args)
    if wrong:
        return answer(_text(wrong, True))
    log_msg(f"[Claude 연결] {user['login_id']}: {name}")
    try:
        return answer(_call(user, name, args, base))
    except (localai.LocalAIError, localai.PCDown) as e:
        return answer(_text(str(e) if isinstance(e, localai.LocalAIError) else 'The PC did not answer.', True))
    except Exception as e:
        log_msg(f"[Claude 연결] {name} 오류: {short_err(e)}", "ERROR")
        return answer(_text('The dashboard could not handle this call.', True))


def challenge(base, bad):
    """401과 함께 보내는 머리글: 로그인 안내 문서가 있는 곳"""
    return (f'Bearer resource_metadata="{base}/.well-known/oauth-protected-resource/mcp", scope="{SCOPE}"'
            + (', error="invalid_token"' if bad else ''))


def origin_ok(origin, base):
    """브라우저가 보낸 요청이면 Claude나 이 사이트에서 온 것만 (Claude 서버·Claude Code는 이 머리글을 보내지 않음)"""
    if not origin or origin == base:
        return True
    try:
        u = urlparse(origin)
        host = u.hostname or ''
    except ValueError:
        return False
    return host in LOOPBACK_HOSTS or u.scheme == 'https' and (host in ('claude.ai', 'claude.com') or host.endswith(('.claude.ai', '.claude.com', '.anthropic.com')))


def error_page(why, title='연결하지 못했어요'):
    return ('<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<title>{title}</title></head><body style="font-family:system-ui,sans-serif;padding:40px 20px;text-align:center">'
            f'<h1 style="font-size:19px">{title}</h1><p>{escape(why)}</p></body></html>')


def login_path(number):
    return '/board/?next=' + quote(f'/oauth/go/{number}')
