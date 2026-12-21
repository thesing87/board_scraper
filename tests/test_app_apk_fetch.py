"""GitHub이 빌드한 YeYe홈 앱 받아 올리기 (deploy/app_apk.py fetch, NAS의 auto_update.sh가 5분마다 부름)
- APK 서명 블록(v2)에서 서명한 인증서를 읽어 원래 키인지 확인 (다른 키·서명 블록 없음은 거절)
- 결과물 중 main에서 돈 우리 작업의 것만 고름 (포크의 끌어오기 요청·지난 것·다른 가지·다른 이름은 무시)
- 서버 것보다 새 버전일 때만 받음, 받을 때 GitHub 밖(파일 저장소)으로는 토큰을 보내지 않음
- 다른 작업·실패한 작업이 만든 결과물, 원래 키가 아닌 APK는 올리지 않음
인터넷 없이 가짜 GitHub 응답으로 시험"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import io, json, tempfile, zipfile, importlib.util
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL')
import ledger_app

spec = importlib.util.spec_from_file_location('app_apk', os.path.join(common.ROOT, 'deploy', 'app_apk.py'))
app_apk = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app_apk)

APK = open(os.path.join(common.TESTS_DIR, 'fixtures', 'ledger-notify-1.0.apk'), 'rb').read()   # 원래 키로 서명한 1.0(1)
OTHER_KEY = APK.replace(b'Ledger Notify', b'Ledger Notifx')                                     # 인증서가 바뀐 것
NO_SIG = APK.replace(b'APK Sig Block 42', b'APK Sig Block 00')
TOKEN = 'github_pat_' + 'A1b2' * 10


def expect_error(fn, *args, has=''):
    try:
        fn(*args)
    except ledger_app.AppFileError as e:
        assert has in str(e), str(e)
        return str(e)
    raise AssertionError('거절하지 않음')


# ---- 서명 블록에서 인증서 읽기
assert ledger_app.signer_certs(APK) == [ledger_app.RELEASE_CERT]
ledger_app.check_release_signed(APK)
assert ledger_app.signer_certs(OTHER_KEY) != [ledger_app.RELEASE_CERT]
expect_error(ledger_app.check_release_signed, OTHER_KEY, has='원래 키')
for bad in (NO_SIG, b'', b'PK\x05\x06' + b'\0' * 18, APK[:len(APK) // 2]):
    expect_error(ledger_app.signer_certs, bad, has='서명')


# ---- 가짜 GitHub
def zipped(data, name='ledger-notify.apk'):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr(name, data)
    return buf.getvalue()


def artifact(aid, name, run_id, branch='main', fork=False, expired=False, created='2026-12-21T10:00:00Z'):
    return {'id': aid, 'name': name, 'expired': expired, 'created_at': created,
            'archive_download_url': f'https://api.github.com/repos/{app_apk.REPO}/actions/artifacts/{aid}/zip',
            'workflow_run': {'id': run_id, 'repository_id': 1, 'head_repository_id': 2 if fork else 1, 'head_branch': branch}}


class FakeGitHub:
    def __init__(self):
        self.calls = []
        self.artifacts = []
        self.runs = {}
        self.blobs = {}
        self.status = 200

    def run(self, run_id, path=app_apk.WORKFLOW, event='push', conclusion='success', repo=app_apk.REPO):
        self.runs[run_id] = {'id': run_id, 'path': path, 'event': event, 'head_branch': 'main', 'conclusion': conclusion,
                             'head_repository': {'full_name': repo}}

    def __call__(self, url, token=None, raw=False):
        self.calls.append((url, token))
        if self.status != 200:
            return self.status, b''
        api = app_apk.API + f'/repos/{app_apk.REPO}/actions/'
        if url == api + 'artifacts?per_page=100':
            return 200, json.dumps({'artifacts': self.artifacts}).encode()
        if url.startswith(api + 'runs/'):
            run = self.runs.get(int(url.rsplit('/', 1)[1]))
            return (200, json.dumps(run).encode()) if run else (404, b'')
        if url.startswith(api + 'artifacts/') and url.endswith('/zip'):
            aid = int(url.split('/')[-2])
            return 302, f'https://blob.example/{aid}?sig=x'
        if url.startswith('https://blob.example/'):
            assert token is None, '파일 저장소에 토큰을 보냄'
            return 200, self.blobs[int(url.split('/')[-1].split('?')[0])]
        return 404, b''


gh = FakeGitHub()

# 토큰 파일이 비었거나 이상하면 GitHub에 묻지도 않음
expect_error(app_apk.fetch, '', gh, has='.apk_token')
expect_error(app_apk.fetch, 'abc def', gh, has='.apk_token')
assert gh.calls == []

# 받을 것이 없음
assert app_apk.fetch(TOKEN + '\n', gh) == {'skip': 'GitHub에 받을 앱이 없음'}

# 포크의 끌어오기 요청·다른 가지·지난 것·다른 이름은 버전이 높아도 고르지 않음
gh.artifacts = [
    artifact(10, 'yeye-apk-99', 900, fork=True),
    artifact(11, 'yeye-apk-98', 901, branch='feature'),
    artifact(12, 'yeye-apk-97', 902, expired=True),
    artifact(13, 'something-else-96', 903),
    artifact(14, 'yeye-apk-1', 100),
]
code, art = app_apk.latest_artifact(TOKEN, gh)
assert (code, art['id']) == (1, 14), (code, art['id'])

# 결과물을 만든 작업이 다른 작업이거나 실패했으면 받지 않음
gh.blobs[14] = zipped(APK)
for kw in ({'path': '.github/workflows/other.yml'}, {'conclusion': 'failure'}, {'event': 'pull_request'}, {'repo': 'someone/fork'}):
    gh.run(100, **kw)
    expect_error(app_apk.fetch, TOKEN, gh, has='main의 앱 빌드 작업')
assert ledger_app.info() is None

# 원래 키가 아닌 APK는 올리지 않음
gh.run(100, path=app_apk.WORKFLOW + '@refs/heads/main')
gh.blobs[14] = zipped(OTHER_KEY)
expect_error(app_apk.fetch, TOKEN, gh, has='원래 키')
gh.blobs[14] = zipped(b'not an apk', 'x.txt')
expect_error(app_apk.fetch, TOKEN, gh, has='하나가 아니에요')
assert ledger_app.info() is None

# 제대로 된 것 → 받아서 올림. 토큰은 GitHub API에만
gh.blobs[14] = zipped(APK)
gh.calls.clear()
res = app_apk.fetch(TOKEN, gh)
assert res['ok'] and res['versionCode'] == 1 and res['versionName'] == '1.0' and res['uploaded_by'] == '자동 배포(GitHub)', res
assert ledger_app.info()['versionCode'] == 1
with open(ledger_app.APK_FILE, 'rb') as f:
    assert f.read() == APK
for url, token in gh.calls:
    assert (token == TOKEN) == url.startswith(app_apk.API), (url, token)
assert any(url.startswith('https://blob.example/') for url, _ in gh.calls)

# 다음 확인: 이미 같은 버전이면 내려받지 않음
gh.calls.clear()
assert app_apk.fetch(TOKEN, gh) == {'skip': '서버에 이미 1.0(1)'}
assert len(gh.calls) == 1, gh.calls

# GitHub이 토큰을 거절하면 알아볼 수 있게
gh.status = 401
expect_error(app_apk.fetch, TOKEN, gh, has='토큰이 맞지 않아요')
gh.status = 403
expect_error(app_apk.fetch, TOKEN, gh, has='Actions 읽기 권한')

# ---- 실제 _http: 옮겨 가라는 답은 따라가지 않고 주소를 돌려줌 (토큰이 다른 곳으로 따라가지 않게)
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
seen = []


class H(BaseHTTPRequestHandler):
    def do_GET(self):
        seen.append((self.path, self.headers.get('Authorization')))
        if self.path == '/move':
            self.send_response(302)
            self.send_header('Location', 'http://127.0.0.1:%d/file' % self.server.server_port)
            self.end_headers()
        elif self.path == '/file':
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'APKDATA')
        else:
            self.send_response(401)
            self.end_headers()

    def log_message(self, *a):
        pass


srv = HTTPServer(('127.0.0.1', 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
base = 'http://127.0.0.1:%d' % srv.server_port
assert app_apk._http(base + '/move', TOKEN, raw=True) == (302, base + '/file')
assert seen == [('/move', 'Bearer ' + TOKEN)], seen
assert app_apk._http(base + '/file', raw=True) == (200, b'APKDATA')
assert seen[-1] == ('/file', None)
assert app_apk._http(base + '/nope', TOKEN) == (401, b'')
srv.shutdown()

print('OK: GitHub 빌드 앱 받기 (서명 확인·결과물 고르기·토큰 범위)')
