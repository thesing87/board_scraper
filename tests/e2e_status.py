import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import DATA_DIR, shot_dir, board_admin
import common
import shutil, tempfile, threading, time
tmp = tempfile.mkdtemp()
for f in ['board_data_backup.json', 'keywords_config.json', 'board_config.json']:
    shutil.copy(os.path.join(DATA_DIR, f), tmp)
os.environ.update(OUTPUT_DIR=tmp, LOG_LEVEL='WARN')
import storage, web_server, runtime_status, config
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

storage.init_db()
# 이 프로세스가 수집기 역할 (실제 수집기도 시작할 때 호출, fmkorea-scraper.main)
runtime_status.start_writer()
now = runtime_status.now()
runtime_status.update(cycles=12, chrome_started_at=now, chrome_restarts=1, next_check_at=now,
                      last_cycle={'finished_at': now, 'seconds': 64, 'new': 2, 'updated': 3, 'deleted': 0, 'errors': 1},
                      last_backup={'at': now, 'file': 'board-20261027.db'}, last_prune={'at': now, 'deleted': 4})
config.log_msg('[오류] 자동차/싼하 목록 조회 실패: timeout <b>x</b>', 'WARN')
srv = web_server.ThreadedHTTPServer(('127.0.0.1', 18102), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
board_admin()   # 키워드 게시판은 관리자로 봄 (accounts.py)
SHOTS = shot_dir('status')
o = Options()
for a in ['--headless=new', '--window-size=1440,1000']:
    o.add_argument(a)
d = Chrome(options=o)
board_admin(d, 'http://127.0.0.1:18102')
js = d.execute_script
try:
    d.get('http://127.0.0.1:18102/board/'); time.sleep(2.5)
    js("localStorage.setItem('admin_token', '" + common.ADMIN_KEY + "'); updateAdminUI(); document.querySelector('.topbar [data-action=\"open-settings\"]').click()")
    js("document.querySelector('[data-action=\"settings-tab\"][data-tab=\"status\"]').click()"); time.sleep(1)
    rows = js("return [...document.querySelectorAll('#settings-status .status-row')].map(r => r.textContent.replace(/\\s+/g, ' ').trim())")
    print('\n'.join(rows))
    text = ' | '.join(rows)
    assert '정상 수집 중' in text and '64초' in text and '새 글 2, 갱신 3, 오류 1' in text and '주기 12회' in text
    assert 'board-20261027.db' in text and '4건 정리' in text and '수집 연결' in text and '갱신 1회' in text
    # 오류 메시지의 태그는 글자로 표시 (HTML로 해석하지 않음)
    assert '<b>x</b>' in text and not js("return !!document.querySelector('#settings-status b')")
    # 차단 의심 상태 + 새로고침 버튼
    runtime_status.update(block_streak=2)
    js("document.querySelector('[data-action=\"refresh-status\"]').click()"); time.sleep(1)
    assert '차단 의심 · 연속 2회' in js("return document.getElementById('settings-status').textContent")
    card = d.find_element('id', 'settings-status')
    js("arguments[0].scrollIntoView({block: 'center'})", card); time.sleep(0.3)
    d.save_screenshot(os.path.join(SHOTS, 'status.png'))
    errs = [l for l in d.get_log('browser') if l['level'] == 'SEVERE']
    assert not errs, errs
    print('STATUS E2E PASSED')
finally:
    d.quit()
