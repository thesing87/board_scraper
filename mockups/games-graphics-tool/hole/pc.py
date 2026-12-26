"""집 PC의 로컬 AI에 일을 맡기는 도구. 이 저장소가 있는 PC에 로컬 AI가 없을 때, 사이트의 Claude 연결(app/claude_link.py, /mcp)로 부름.

pc.py login            허락 화면으로 가는 주소를 이 PC에 열어 두고 기다림 (사람이 관리자로 로그인해 '허락'을 누름)
pc.py call <도구> {…}  도구 하나를 부르고 끝날 때까지 기다림 (그림이 오면 --save 파일)
받은 열쇠는 LOCALAI_KEY 파일에만 둠 (깃 밖). 다 쓰면 사이트의 로컬 AI 화면 > Claude 연결에서 끊을 수 있음"""
import base64, hashlib, http.client, json, os, re, secrets, sys, threading, time, urllib.error, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..'))
KEY, PORT = os.environ.get('LOCALAI_KEY') or os.path.join(ROOT, 'output', 'local-ai-key.json'), 8613
_lock = threading.Lock()


def site():
    """사이트 주소. 공개 저장소이니 여기 적지 않음: LOCALAI_SITE 환경 변수나 .env의 DDNS_URL"""
    text, env = os.environ.get('LOCALAI_SITE', ''), os.path.join(ROOT, '.env')
    if not text and os.path.exists(env):
        with open(env, encoding='utf-8') as f: text = (re.search(r'^DDNS_URL=\s*"?([^"\s]+)', f.read(), re.M) or [0, ''])[1]
    if not text: sys.exit('사이트 주소를 모름: 저장소 맨 위 폴더의 .env에 DDNS_URL=https://사이트주소 한 줄을 적을 것')
    return f'https://{urllib.parse.urlparse(text).netloc}'


def post(path, data, form=False, headers=None, timeout=90):
    body = urllib.parse.urlencode(data).encode() if form else json.dumps(data).encode()
    r = urllib.request.Request(site() + path, body, {'Content-Type': 'application/x-www-form-urlencoded' if form else 'application/json', 'Accept': 'application/json', **(headers or {})})
    with urllib.request.urlopen(r, timeout=timeout) as x:
        d = x.read()
    return json.loads(d) if d else None


def keep(reply, client):
    tmp = KEY + '.new'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump({'client': client, 'access': reply['access_token'], 'refresh': reply['refresh_token'], 'until': time.time() + reply['expires_in'] - 120}, f)
    os.replace(tmp, KEY)


def login():
    os.makedirs(os.path.dirname(KEY), exist_ok=True)
    back = f'http://127.0.0.1:{PORT}/callback'
    client = post('/oauth/register', {'client_name': 'Claude Code (꿀꺽 구멍 모델)', 'redirect_uris': [back], 'grant_types': ['authorization_code', 'refresh_token'], 'response_types': ['code'], 'token_endpoint_auth_method': 'none'})['client_id']
    tries, done = {}, threading.Event()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass

        def page(self, text, status=200, go=None):
            self.send_response(303 if go else status)
            if go: self.send_header('Location', go)
            self.send_header('Content-Type', 'text/html; charset=utf-8'); self.end_headers()
            self.wfile.write(f'<!DOCTYPE html><meta charset="utf-8"><title>로컬 AI 연결</title><body style="font:18px system-ui;padding:60px 20px;text-align:center">{text}'.encode())

        def do_GET(self):
            u = urllib.parse.urlparse(self.path); q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
            if self.headers.get('Host') != f'127.0.0.1:{PORT}': return self.page('잘못된 주소예요.', 400)
            if u.path == '/':                                 # 누를 때마다 새 요청 (사이트는 15분만 기다림)
                state, proof = secrets.token_urlsafe(24), secrets.token_urlsafe(48)
                tries[state] = proof
                mark = base64.urlsafe_b64encode(hashlib.sha256(proof.encode()).digest()).decode().rstrip('=')
                return self.page('', go=site() + '/oauth/authorize?' + urllib.parse.urlencode({'response_type': 'code', 'client_id': client, 'redirect_uri': back, 'state': state,
                                 'code_challenge': mark, 'code_challenge_method': 'S256', 'scope': 'localai', 'resource': site() + '/mcp'}))
            if u.path != '/callback': return self.page('없는 주소예요.', 404)
            proof = tries.pop(q.get('state'), None)
            if not proof or q.get('iss') != site(): return self.page('오래된 화면이에요. 주소를 다시 열어 주세요.', 400)
            if 'code' not in q: return self.page('허락하지 않으셨어요. 이 창을 닫아도 돼요.')
            keep(post('/oauth/token', {'grant_type': 'authorization_code', 'code': q['code'], 'code_verifier': proof, 'client_id': client, 'redirect_uri': back, 'resource': site() + '/mcp'}, True), client)
            self.page('연결됐어요. 이 창을 닫아도 돼요.'); done.set()
    s = ThreadingHTTPServer(('127.0.0.1', PORT), H); threading.Thread(target=s.serve_forever, daemon=True).start()
    print(f'http://127.0.0.1:{PORT}/ 를 열어 허락을 기다림', flush=True)
    ok = done.wait(6 * 3600); time.sleep(1); s.shutdown()
    print('허락받음' if ok else '시간이 지남', flush=True); return ok


def access():
    with _lock:
        with open(KEY, encoding='utf-8') as f: k = json.load(f)
        if k['until'] < time.time():
            keep(post('/oauth/token', {'grant_type': 'refresh_token', 'refresh_token': k['refresh'], 'client_id': k['client']}, True), k['client'])
            with open(KEY, encoding='utf-8') as f: k = json.load(f)
        return k['access']


def ready():
    """맡기기 전에 주소와 허락이 있는지 봄: 없으면 기다리지 않고 바로 알림"""
    where = site()
    if not os.path.exists(KEY): sys.exit(f'이 PC는 아직 연결되지 않음: python -X utf8 pc.py login 을 돌리고 http://127.0.0.1:{PORT}/ 를 열어 사이트 관리자로 허락할 것')
    return where


class Cut(Exception):
    """맡기는 중에 사이트가 끊김 (배포로 다시 켜질 때 1~2분). 맡겨졌는지 알 수 없어 저절로 다시 보내지 않고, 다시 열린 뒤에 알림"""


def call(tool, **args):
    """도구를 한 번 부름 → (글, 그림 바이트들, 오류인지). 읽기만 하는 도구는 사이트가 돌아올 때까지 15분 기다림"""
    end = time.time() + 900
    while True:
        try:
            r = post('/mcp', {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': tool, 'arguments': args}}, headers={'Authorization': 'Bearer ' + access(), 'MCP-Protocol-Version': '2025-11-25'})
            break
        except (OSError, http.client.HTTPException, json.JSONDecodeError) as e:
            if isinstance(e, urllib.error.HTTPError) and e.code < 500 or time.time() > end: raise
            if tool not in ('get_status', 'get_result', 'get_files', 'get_upload_link'): time.sleep(10); call('get_status'); raise Cut(str(e)) from e
            time.sleep(10)
    if 'error' in r: raise RuntimeError(r['error'])
    c = r['result']['content']
    return '\n'.join(x['text'] for x in c if x['type'] == 'text'), [base64.b64decode(x['data']) for x in c if x['type'] == 'image'], r['result']['isError']


def number(text):
    m = re.search(r'job_id (\d+)|Job (\d+)', text); return int(m[1] or m[2]) if m else None


def finish(got):
    """'Still running'이면 끝날 때까지"""
    while got[0].startswith('Still running'): got = call('get_result', job_id=number(got[0]))
    return got


if __name__ == '__main__':
    if sys.argv[1] == 'login': sys.exit(0 if login() else 1)
    text, pics, bad = finish(call(sys.argv[2], **json.loads(sys.argv[3] if len(sys.argv) > 3 and not sys.argv[3].startswith('--') else '{}')))
    print(text)
    if '--save' in sys.argv and pics: open(sys.argv[sys.argv.index('--save') + 1], 'wb').write(pics[0])
    sys.exit(1 if bad else 0)
