import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT, DATA_DIR, LIVE_URL, shot_dir, board_admin
import legacy_data
import common
import os, sys, shutil, tempfile, threading, time, json, sqlite3
tmp = tempfile.mkdtemp()
legacy_data.write(tmp)   # 가짜 글과 키워드
os.environ.update(OUTPUT_DIR=tmp, LOG_LEVEL='WARN')
import storage, web_server, config
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

# 1) 새 DB: 예전 카테고리 설정(자동차=동영상만, 야구=꺼짐)을 게시판이 이어받음
storage.init_db()
g = {x['name']: x for x in storage.list_groups()}
print({n: (x['alert'], x['video_alert']) for n, x in g.items()})
assert (g['싼타페']['alert'], g['싼타페']['video_alert']) == (False, True)
assert (g['삼성']['alert'], g['삼성']['video_alert']) == (False, False)

# 2) 이미 쓰던 DB(알림 컬럼 없음)에 컬럼 추가 시에도 이어받음
db = sqlite3.connect(config.DB_FILE)
db.execute("ALTER TABLE keyword_groups DROP COLUMN alert"); db.execute("ALTER TABLE keyword_groups DROP COLUMN video_alert")
db.execute("UPDATE board_config SET alert = 1 WHERE board = 'baseball'"); db.commit()
storage._initialized = False; storage.init_db()
g = {x['name']: x for x in storage.list_groups()}
assert (g['삼성']['alert'], g['삼성']['video_alert']) == (True, False) and g['싼타페']['alert'] is False

# 3) 수집기가 쓰는 알림 대상: 같은 키워드가 두 게시판에 있으면 둘 다 반환
gid, _ = storage.save_group(None, '싼 모음', [{'board': 'car', 'keyword': '싼타페'}, {'board': 'car', 'keyword': '싼하'}])
assert storage.set_group_alert(gid, 'alert', False) == '싼 모음' and storage.set_group_alert(9999, 'alert', True) is None
t = storage.load_alert_targets()
print('targets 싼타페', t[('car', '싼타페')])
assert [x['name'] for x in t[('car', '싼타페')]] == ['싼타페', '싼 모음']

srv = web_server.ThreadedHTTPServer(('127.0.0.1', 18094), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
board_admin()   # 키워드 게시판은 관리자로 봄 (accounts.py)
BASE = 'http://127.0.0.1:18094/board/'
SHOTS = shot_dir('alert_shots')
storage_alert = lambda name: next(x for x in storage.list_groups() if x['name'] == name)['alert']
o = Options()
for a in ['--headless=new', '--window-size=1440,900', '--force-device-scale-factor=1']:
    o.add_argument(a)
d = Chrome(options=o)
board_admin(d, BASE.split('/board/')[0])
js = d.execute_script
try:
    d.get(BASE); time.sleep(2.5)
    # 4) 관리 패널: 게시판별 스위치로 '싼타페' 전체 알림 켜기
    js("localStorage.setItem('admin_token', '" + common.ADMIN_KEY + "'); updateAdminUI(); document.querySelector('.topbar [data-action=\"open-settings\"]').click()"); time.sleep(0.4)
    js("document.querySelector('[data-action=\"settings-tab\"][data-tab=\"alerts\"]').click()"); time.sleep(0.2)
    # 게시판별 줄 (맨 아래 '보관한 글에 새 댓글' 줄은 게시판이 아님)
    rows = js("return [...document.querySelectorAll('#settings-alerts .alert-row:not(.alert-row-saved) .alert-row-name')].map(e => e.textContent)")
    print('alert rows', rows)
    assert rows == [x['name'] for x in storage.list_groups()]
    js(f"""
        document.querySelector('[data-action="toggle-alert"][data-group-id="{g['싼타페']['id']}"][data-type="alert"]').click();""")
    time.sleep(1.2)
    d.save_screenshot(os.path.join(SHOTS, 'settings.png'))
    after = {x['name']: x for x in storage.list_groups()}
    assert after['싼타페']['alert'] is True and after['캐스퍼']['alert'] is False
    # 로그인 키 없이 바꾸면 거부되고(다시 로그인할지 묻는 창은 '취소') 스위치가 원래대로
    js("window.alert = () => {}; window._asked = []; window.confirm = m => (window._asked.push(m), false); localStorage.removeItem('admin_token');"
       f"document.querySelector('[data-action=\"toggle-alert\"][data-group-id=\"{g['캐스퍼']['id']}\"][data-type=\"alert\"]').click();")
    time.sleep(0.5)
    assert js(f"return document.querySelector('[data-action=\"toggle-alert\"][data-group-id=\"{g['캐스퍼']['id']}\"][data-type=\"alert\"]').checked") is False
    assert '다시 로그인' in js("return window._asked.join()") and storage_alert('캐스퍼') is False
    errs = [l for l in d.get_log('browser') if l['level'] == 'SEVERE']
    assert not errs, errs
    print('ALERTS E2E PASSED')
finally:
    d.quit()
