"""테스트 공용 경로.

- 대부분의 테스트는 로컬 output/ 폴더의 예전 JSON 데이터(board_data_backup.json, keywords_config.json,
  board_config.json; git에는 올리지 않음)를 임시 폴더로 복사해 새 DB를 만든 뒤 시험함
- 일부 테스트는 실제 사이트(LIVE_URL)의 글을 받아 사용 (인터넷·NAS 필요)
- 화면 테스트는 셀레늄 + 로컬 크롬, 스크린샷은 tests/_shots/ 아래에 저장 (git 제외)
"""
import os
import sys

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TESTS_DIR)
APP_DIR = os.path.join(ROOT, 'app')
DATA_DIR = os.path.join(ROOT, 'output')
LIVE_URL = 'https://thesing87.synology.me'   # 서버의 DDNS_URL과 같은 곳 (예전 iptime 주소는 이제 이 사이트가 아님)

if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

def shot_dir(name):
    path = os.path.join(TESTS_DIR, '_shots', name)
    os.makedirs(path, exist_ok=True)
    return path

def board_admin(driver=None, base=None):
    """키워드 게시판은 관리자·허락받은 사람만 볼 수 있으므로(board_access.py), 관리자로 보는 시험은 관리자 쿠키를 미리 넣어 둠.
    urllib 요청에는 모두 쿠키 머리글을, 크롬(driver)에는 base 주소의 쿠키를 (페이지를 열기 전에도 넣을 수 있게 CDP로).
    쿠키 값은 서버의 관리자 로그인 키(web_server.ADMIN_TOKEN)와 같은 식으로 ADMIN_PASSWORD에서 만듦 (서버를 따로 띄운 시험도 쓰게)"""
    import hmac
    import urllib.request
    token = hmac.new(os.environ.get('ADMIN_PASSWORD', '').encode('utf-8'), b'dashboard-admin-login-v1', 'sha256').hexdigest()
    opener = urllib.request.build_opener()
    opener.addheaders = [('Cookie', f'board_session={token}')]
    urllib.request.install_opener(opener)
    if driver is not None:
        driver.execute_cdp_cmd('Network.enable', {})
        driver.execute_cdp_cmd('Network.setCookie', {'name': 'board_session', 'value': token, 'url': base, 'path': '/'})
