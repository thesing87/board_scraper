"""정식 게임을 시험 서버로 띄워 보는 틀. from g import *  → d, js, shot(name), wait(cond), touch, S()"""
import os, sys, tempfile, threading, time, socket, json
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(HERE + '/../..'); sys.path.insert(0, ROOT + '/tests')
import common
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
for n in [k for k in os.environ if k.startswith('KEYWORDS_')]: os.environ[n] = ''
import storage, web_server, accounts, submarine
from storage import _db
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options
storage.init_db()
with socket.socket() as s: s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer); threading.Thread(target=srv.serve_forever, daemon=True).start()
o = Options()
for a in ['--headless=new', '--window-size=390,844', '--mute-audio', '--screen-info={1600x1200}', '--use-angle=d3d11', '--enable-gpu', '--ignore-gpu-blocklist', '--autoplay-policy=no-user-gesture-required']: o.add_argument(a)
o.set_capability('goog:loggingPrefs', {'browser': 'ALL'})
d = Chrome(options=o); me = accounts.user_for_token(common.member_login(d, BASE, 'namu1', ['yeye', 'games']))['id']
js, cdp = d.execute_script, d.execute_cdp_cmd
def wait(cond, sec=20):
    end = time.time() + sec
    while time.time() < end:
        if js('return ' + cond): return
        time.sleep(.05)
    raise AssertionError('기다려도 안 됨: ' + cond + ' ' + str(logs()))
def logs(): return [e['message'][:600] for e in d.get_log('browser') if e['level'] == 'SEVERE' and 'favicon' not in e['message']]
def size(w, h, mobile=True): cdp('Emulation.setDeviceMetricsOverride', dict(width=w, height=h, deviceScaleFactor=2, mobile=mobile)); cdp('Emulation.setTouchEmulationEnabled', dict(enabled=mobile, maxTouchPoints=5))
def shot(name): d.save_screenshot(f'{HERE}/g_{name}.png')
def touch(kind, *p): cdp('Input.dispatchTouchEvent', dict(type=kind, touchPoints=[dict(x=x, y=y, id=i) for i, (x, y) in enumerate(p)]))
def rich(coins=0, legends=0, **lv):
    """단계와 열린 바다를 손으로"""
    with _db() as c, c:
        submarine._row(c, me); c.execute('UPDATE submarine_saves SET coins=?, levels=? WHERE user_id=?', (coins, json.dumps(lv), me))
        for i in range(legends): c.execute("INSERT OR IGNORE INTO submarine_dives(user_id, run_id, pay, sea, depth, secs, safe, legend, sub, items, created_at) VALUES(?, ?, 10, ?, 50, 60, 1, 1, 'yellow', '[]', ?)", (me, f'run-fake-{i}', i, storage._now()))
def open_game(wait_ready=True):
    d.get(BASE + '/games/submarine/')
    if wait_ready: wait("document.getElementById('app').classList.contains('ready')", 30); time.sleep(1)
def view(x, y, z, tx, ty, tz, name):
    """카메라를 그 자리에 두고 한 장"""
    js('submarine.__cam = arguments[0]', [x, y, z, tx, ty, tz]); time.sleep(.4); shot(name)
