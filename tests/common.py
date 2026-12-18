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


def _exact_viewport():
    """화면 테스트가 정한 크기(--window-size, set_window_size)를 페이지 안쪽 크기(innerWidth·innerHeight)로 정확히 맞춤.
    크롬 155까지 헤드리스 창은 창 크기 = 페이지 크기였지만, 158부터는 보통 창처럼 창 너비가 534보다 좁아지지 않고
    (페이지 너비 최소 512) 창 테두리 몫(약 154px)이 높이에서 빠져, 휴대폰 크기(390×844, 360×640) 검사가 엉뚱한 크기로 돌았음.
    그래서 창 크기를 바꿀 때마다 개발자 도구의 화면 크기 흉내(Emulation.setDeviceMetricsOverride)로 페이지 크기를 고정함.
    배율(deviceScaleFactor 0 = 그대로)·터치(mobile False)는 건드리지 않음. 모든 화면 테스트가 크롬을 띄우기 전에 이 파일을 불러오므로 여기서 한 번 감쌈.
    실제 창도 테두리 몫만큼 키움: 흉내 낸 크기가 실제 창 안쪽보다 크면 그 아래(창 밖) 단추를 누른 클릭이 사라짐"""
    try:
        from selenium.webdriver.chrome.webdriver import WebDriver
    except ImportError:
        return
    if getattr(WebDriver, '_exact_viewport', False):
        return
    original_init, original_set = WebDriver.__init__, WebDriver.set_window_size

    def set_viewport(driver, width, height, handle='current'):
        width, height = int(width), int(height)
        dx, dy = driver._window_frame
        original_set(driver, width + dx, height + dy, handle)
        driver.execute_cdp_cmd('Emulation.setDeviceMetricsOverride',
                               {'width': width, 'height': height, 'deviceScaleFactor': 0, 'mobile': False})

    def __init__(self, *args, **kwargs):
        original_init(self, *args, **kwargs)
        # 창 테두리 몫 (크롬 155까지 헤드리스는 0, 158은 약 22×154). 흉내를 켜기 전에 한 번 잼
        self._window_frame = tuple(max(0, v) for v in self.execute_script(
            'return [outerWidth - innerWidth, outerHeight - innerHeight]'))
        options = kwargs.get('options') or next((a for a in args if hasattr(a, 'arguments')), None)
        size = next((a.split('=', 1)[1] for a in getattr(options, 'arguments', []) if a.startswith('--window-size=')), None)
        if size:
            set_viewport(self, *size.split(','))

    def set_window_size(self, width, height, windowHandle='current'):
        set_viewport(self, width, height, windowHandle)

    WebDriver.__init__, WebDriver.set_window_size, WebDriver._exact_viewport = __init__, set_window_size, True


_exact_viewport()

def shot_dir(name):
    path = os.path.join(TESTS_DIR, '_shots', name)
    os.makedirs(path, exist_ok=True)
    return path

OWNER_PASSWORD = 'Secr3t!'


ADMIN_KEY = ''   # 마지막으로 로그인한 관리자 로그인 값 (board_admin·owner_login이 채움)


def owner_login(password=OWNER_PASSWORD):
    """관리자 암호는 없어서, 원래 관리자(아이디 OWNER_LOGIN_ID, 기본 thesing87)로 로그인한 값을 돌려줌.
    비밀번호가 아직 password가 아니면 그때만 정함 (정하면 이전 로그인이 모두 끊기므로, 같은 시험에서 여러 번 불러도 앞 값이 살아 있게).
    이 값이 관리자 로그인 키(화면의 localStorage admin_token, 관리 요청의 password 자리, board_session·ledger_session 쿠키 값)예요.
    서버를 같은 프로세스에서 띄운 시험이 씀 (storage.init_db 뒤에)"""
    global ADMIN_KEY
    import accounts
    from config import OWNER_LOGIN_ID
    try:
        token, _ = accounts.login(OWNER_LOGIN_ID, password)
    except Exception:
        accounts.set_owner_password(password)
        token, _ = accounts.login(OWNER_LOGIN_ID, password)
    ADMIN_KEY = token
    return token


def admin_device(driver, base):
    """크롬을 관리자 기기로: 관리자로 로그인한 쿠키 둘(board_session, YeYe홈 /api/ledger/*의 ledger_session)을 넣고 로그인 값을 돌려줌
    (화면의 localStorage admin_token에 넣어 씀). 예전엔 admin_token(관리자 암호 키)만 있으면 YeYe홈 화면이 저절로 로그인했지만,
    이제는 아이디 로그인 쿠키가 있어야 해요"""
    token = ADMIN_KEY or owner_login()
    driver.execute_cdp_cmd('Network.enable', {})
    driver.execute_cdp_cmd('Network.setCookie', {'name': 'board_session', 'value': token, 'url': base, 'path': '/'})
    driver.execute_cdp_cmd('Network.setCookie', {'name': 'ledger_session', 'value': token, 'url': base.rstrip('/') + '/api/ledger/',
                                                 'path': '/api/ledger/'})
    return token


def member_login(driver=None, base=None, login_id='member1', features=(), password='pw1234', ledger=True):
    """관리자가 아닌 회원(허락받음, features만 켬)으로 로그인한 값을 돌려줌. driver를 주면 그 크롬에 로그인 쿠키 둘을 넣음.
    예전엔 '관리자 키 없는 기기'를 관리자 암호 키를 빼서 흉내 냈지만, 이제 관리자 쿠키만 있어도 관리자라서 회원으로 따로 로그인해요.
    ledger=False면 YeYe홈(/api/ledger/*) 쿠키는 넣지 않음 (가계부 화면의 로그인 창을 시험할 때)"""
    import accounts
    try:
        token, user = accounts.login(login_id, password)
    except Exception:
        accounts.signup(login_id, login_id, password)
        with accounts._db() as conn:
            uid = conn.execute("SELECT id FROM ledger_users WHERE login_id = ?", (login_id,)).fetchone()['id']
        accounts.approve(uid)
        accounts.set_features(uid, list(features))
        token, user = accounts.login(login_id, password)
    if driver is not None:
        driver.execute_cdp_cmd('Network.enable', {})
        driver.execute_cdp_cmd('Network.setCookie', {'name': 'board_session', 'value': token, 'url': base, 'path': '/'})
        if ledger:
            driver.execute_cdp_cmd('Network.setCookie', {'name': 'ledger_session', 'value': token,
                                                         'url': base.rstrip('/') + '/api/ledger/', 'path': '/api/ledger/'})
    return token


def board_admin(driver=None, base=None):
    """키워드 게시판은 관리자·허락받은 사람만 볼 수 있으므로(accounts.py), 관리자로 보는 시험은 관리자로 로그인한 쿠키를 미리 넣어 둠.
    urllib 요청에는 모두 쿠키 머리글을, 크롬(driver)에는 base 주소의 쿠키를 (페이지를 열기 전에도 넣을 수 있게 CDP로).
    로그인 값을 돌려줌 (관리 요청의 password 자리에 씀)"""
    import urllib.request
    token = owner_login()
    opener = urllib.request.build_opener()
    opener.addheaders = [('Cookie', f'board_session={token}; ledger_session={token}')]
    urllib.request.install_opener(opener)
    if driver is not None:
        driver.execute_cdp_cmd('Network.enable', {})
        driver.execute_cdp_cmd('Network.setCookie', {'name': 'board_session', 'value': token, 'url': base, 'path': '/'})
    return token
