"""배포할 때 YeYe홈 앱(APK)을 서버에 올림 (웹 컨테이너 안에서 실행: docker exec -i fmkorea-web python /app/deploy/app_apk.py ...)

  python app_apk.py info            올라가 있는 앱 정보 (없으면 null)
  python app_apk.py save < x.apk    표준 입력의 APK를 웹의 관리자 올리기와 같은 확인(패키지·낮은 버전 거절)을 거쳐 바꿔 끼움
                                    → {ok, versionName, versionCode, ...} 또는 {error}   (PC의 deploy.ps1이 씀)
  python app_apk.py fetch < 토큰    GitHub이 빌드한 앱(.github/workflows/android-apk.yml의 결과물)이 서버 것보다 새 버전이면
                                    받아서 원래 키 서명을 확인하고 바꿔 끼움 → {ok, ...} 또는 {skip} 또는 {error}
                                    (NAS의 auto_update.sh가 5분마다 씀. 토큰은 이 저장소의 Actions 읽기 권한만 준 GitHub 토큰)

답은 모두 JSON 한 줄. info·save는 한글을 이스케이프해 PC 쪽 콘솔 글자표와 상관없이 읽히게,
fetch는 NAS 기록(auto_update.log)에 그대로 남으므로 한글 그대로.
save의 서명 확인은 PC의 deploy.ps1이 apksigner로 먼저 함 (원래 키가 아니면 여기까지 오지 않음)
"""
import io
import json
import re
import sys
import urllib.error
import urllib.request
import zipfile

sys.path.insert(0, '/app/app')
import ledger_app  # noqa: E402

REPO = 'thesing87/board_scraper'
WORKFLOW = '.github/workflows/android-apk.yml'
ARTIFACT_PREFIX = 'yeye-apk-'          # 결과물 이름: yeye-apk-<versionCode>
API = 'https://api.github.com'
TIMEOUT = 60
MAX_ZIP = ledger_app.MAX_BYTES + 10 * 1024 * 1024
REDIRECTS = (301, 302, 303, 307, 308)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _http(url, token=None, raw=False):
    """GET → (상태, 본문 또는 옮겨 갈 주소). 토큰은 GitHub에만 보냄
    (결과물 내려받기는 파일 저장소로 옮겨 가므로 따라가지 않고 주소를 돌려줌)"""
    headers = {'User-Agent': 'yeye-home-auto-update', 'X-GitHub-Api-Version': '2022-11-28'}
    if not raw:
        headers['Accept'] = 'application/vnd.github+json'
    if token:
        headers['Authorization'] = f'Bearer {token}'
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(urllib.request.Request(url, headers=headers), timeout=TIMEOUT) as res:
            return res.status, res.read(MAX_ZIP + 1)
    except urllib.error.HTTPError as e:
        if e.code in REDIRECTS:
            return e.code, e.headers.get('Location', '')
        return e.code, b''


def _api(path, token, http):
    code, body = http(API + path, token)
    if code == 401:
        raise ledger_app.AppFileError('GitHub 토큰이 맞지 않아요 (만료됐거나 잘못 붙여 넣음).')
    if code in (403, 404):
        raise ledger_app.AppFileError(f'GitHub이 거절했어요 ({code}). 토큰에 이 저장소의 Actions 읽기 권한이 있는지 확인해 주세요.')
    if code != 200:
        raise ledger_app.AppFileError(f'GitHub에 묻지 못했어요 ({code}).')
    return json.loads(body)


def latest_artifact(token, http=_http):
    """main에서 돈 빌드 작업의 결과물 중 버전이 가장 높은 것 → (versionCode, artifact) 또는 None.
    다른 저장소(포크)의 끌어오기 요청이 같은 이름으로 만든 결과물은 고르지 않음"""
    arts = _api(f'/repos/{REPO}/actions/artifacts?per_page=100', token, http).get('artifacts') or []
    found = []
    for a in arts:
        m = re.fullmatch(re.escape(ARTIFACT_PREFIX) + r'(\d+)', a.get('name') or '')
        run = a.get('workflow_run') or {}
        if not m or a.get('expired') or run.get('head_branch') != 'main' \
                or not run.get('id') or run.get('head_repository_id') != run.get('repository_id'):
            continue
        found.append((int(m.group(1)), a.get('created_at') or '', a))
    if not found:
        return None
    code, _, art = max(found, key=lambda f: (f[0], f[1]))
    return code, art


def fetch(token, http=_http):
    token = (token or '').strip()
    if not re.fullmatch(r'[A-Za-z0-9_]{20,255}', token):
        raise ledger_app.AppFileError('GitHub 토큰 파일(.apk_token)이 비었거나 모양이 이상해요.')
    latest = latest_artifact(token, http)
    if not latest:
        return {'skip': 'GitHub에 받을 앱이 없음'}
    code, art = latest
    old = ledger_app.info()
    if old and code <= old['versionCode']:
        return {'skip': f'서버에 이미 {old["versionName"]}({old["versionCode"]})'}

    # 결과물을 만든 작업이 정말 이 저장소 main의 앱 빌드 작업인지 한 번 더 확인
    run = _api(f'/repos/{REPO}/actions/runs/{int(art["workflow_run"]["id"])}', token, http)
    if (run.get('path') or '').split('@')[0] != WORKFLOW or run.get('head_branch') != 'main' \
            or run.get('event') not in ('push', 'workflow_dispatch') or run.get('conclusion') != 'success' \
            or (run.get('head_repository') or {}).get('full_name') != REPO:
        raise ledger_app.AppFileError(f'{art.get("name")}은 main의 앱 빌드 작업이 만든 것이 아니어서 받지 않았어요.')

    status, where = http(art['archive_download_url'], token, raw=True)
    if status in REDIRECTS and where:
        status, body = http(where, raw=True)      # 옮겨 간 곳(파일 저장소)에는 토큰을 보내지 않음
    else:
        body = where
    if status != 200 or not body:
        raise ledger_app.AppFileError(f'GitHub에서 앱 파일을 받지 못했어요 ({status}).')
    if len(body) > MAX_ZIP:
        raise ledger_app.AppFileError('받은 파일이 너무 커요.')
    try:
        with zipfile.ZipFile(io.BytesIO(body)) as z:
            apks = [n for n in z.namelist() if n.lower().endswith('.apk')]
            if len(apks) != 1:
                raise ledger_app.AppFileError('받은 묶음에 앱 파일이 하나가 아니에요.')
            if z.getinfo(apks[0]).file_size > ledger_app.MAX_BYTES:
                raise ledger_app.AppFileError('받은 앱 파일이 너무 커요.')
            data = z.read(apks[0])
    except zipfile.BadZipFile:
        raise ledger_app.AppFileError('받은 묶음을 풀지 못했어요.')

    ledger_app.check_release_signed(data)
    new = ledger_app.save(data, '자동 배포(GitHub)')
    if new['versionCode'] != code:
        new['note'] = f'결과물 이름은 {code}인데 앱 버전은 {new["versionCode"]}'
    return {'ok': True, **new}


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'info':
        print(json.dumps(ledger_app.info()))
    elif cmd == 'save':
        try:
            new = ledger_app.save(sys.stdin.buffer.read(), '배포(PC)')
        except ledger_app.AppFileError as e:
            print(json.dumps({'error': str(e)}))
            sys.exit(2)
        print(json.dumps({'ok': True, **new}))
    elif cmd == 'fetch':
        try:
            res = fetch(sys.stdin.read(4096))
        except ledger_app.AppFileError as e:
            print(json.dumps({'error': str(e)}, ensure_ascii=False))
            sys.exit(2)
        except (OSError, ValueError) as e:
            print(json.dumps({'error': f'GitHub에 연결하지 못했어요 ({type(e).__name__})'}, ensure_ascii=False))
            sys.exit(2)
        print(json.dumps(res, ensure_ascii=False))
    else:
        print(__doc__)
        sys.exit(1)


if __name__ == '__main__':
    main()
