"""정식 거실 그랑프리를 시험 서버로 띄워 보는 틀. from g import *"""
import os, sys, tempfile, threading, time, socket, json
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(HERE + '/../..'); sys.path.insert(0, ROOT + '/tests')
import common
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
for n in [k for k in os.environ if k.startswith('KEYWORDS_')]: os.environ[n] = ''
import storage, web_server, accounts, minicar
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options
db = storage._db; storage.init_db()
with socket.socket() as s: s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer); threading.Thread(target=srv.serve_forever, daemon=True).start()
o = Options()
for a in ['--headless=new', '--window-size=390,844', '--mute-audio', '--screen-info={1600x1200}', '--use-angle=d3d11', '--enable-gpu', '--disable-direct-composition', '--ignore-gpu-blocklist', '--autoplay-policy=no-user-gesture-required']: o.add_argument(a)
for a in os.environ.get('EXTRA', '').split(): o.add_argument(a)
o.set_capability('goog:loggingPrefs', {'browser': 'ALL'})
d = Chrome(options=o); me = accounts.user_for_token(common.member_login(d, BASE, 'namu1', ['yeye', 'games']))['id']; d.set_script_timeout(90)
js, cdp = d.execute_script, d.execute_cdp_cmd
def logs(): return [e['message'][:600] for e in d.get_log('browser') if e['level'] == 'SEVERE' and 'favicon' not in e['message'] and 'vibrate' not in e['message']]
def wait(cond, sec=20):
    end = time.time() + sec
    while time.time() < end:
        if js('return ' + cond): return
        time.sleep(.05)
    raise AssertionError('기다려도 안 됨: ' + cond + ' ' + str(logs()))
def size(w, h, mobile=True, dpr=2): cdp('Emulation.setDeviceMetricsOverride', dict(width=w, height=h, deviceScaleFactor=dpr, mobile=mobile)); cdp('Emulation.setTouchEmulationEnabled', dict(enabled=mobile, maxTouchPoints=5))
def shot(name): d.save_screenshot(f'{HERE}/g_{name}.png')
def touch(kind, *p): cdp('Input.dispatchTouchEvent', dict(type=kind, touchPoints=[dict(x=x, y=y, id=i) for i, (x, y) in enumerate(p)]))
def rich(coins=0, open=1, cars=(), car='red', ms=45000):
    with db() as c, c:
        minicar._row(c, me); c.execute('UPDATE minicar_saves SET coins=?, cars=?, car=? WHERE user_id=?', (coins, json.dumps({k: 1 for k in cars}), car, me))
        for i in range(open - 1): c.execute("INSERT OR IGNORE INTO minicar_runs(user_id, run_id, track, ms, lap, medal, pay, car, created_at) VALUES(?, ?, ?, ?, 15000, 2, 0, 'red', ?)", (me, f'run-fake-{i}', i, ms, storage._now()))
def open_game():
    d.get(BASE + '/games/minicar/'); wait("document.getElementById('app').classList.contains('ready')", 30); time.sleep(.8)
def montage(out, height, names):
    import subprocess; subprocess.run([ROOT + '/output/art_tool/venv/Scripts/python.exe', ROOT + '/output/art_submarine/mos.py', out, str(height), *names], cwd=HERE)
def bye(): sys.stdout.flush(); d.quit(); os._exit(0)
