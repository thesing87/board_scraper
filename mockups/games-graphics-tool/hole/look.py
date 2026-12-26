"""물건을 앞·옆·뒤·아래에서 찍음 (게임과 거의 같은 조명) → output/art_hole_ai/cmp/<나올이름>.png
python -X utf8 look.py 나올이름 이름[=파일]…     파일은 output/art_hole_ai 안의 자리. 없으면 다듬은 것(fix), 그것도 없으면 glb. 예: look.py dog 전=before/dog.glb 후=glb/dog.glb @dog"""
import http.server, os, sys, threading, time
from urllib.parse import quote
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); import order
R = os.path.abspath(os.path.join(HERE, '..', '..', '..')); A = os.path.join(R, 'output', 'art_hole_ai'); os.makedirs(A + '/cmp', exist_ok=True)


class H(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, '.js': 'text/javascript', '.glb': 'model/gltf-binary'}
    def translate_path(self, p): p = p.split('?')[0].lstrip('/'); return os.path.join(A, p[3:]) if p.startswith('ai/') else os.path.join(HERE, p) if p.startswith(('node_modules/', 'look.html')) else os.path.join(R, 'app', 'static', p)
    def log_message(self, *a): pass


out, *names = sys.argv[1:]; px = 300; k = []
for n in names:
    if n.startswith('px='): px = int(n[3:]); continue
    ko, _, f = n.partition('='); f, _, who = f.partition('@'); who = who or ko; f = f or (f'fix/{who}/{who}.glb' if os.path.exists(f'{A}/fix/{who}/{who}.glb') else f'glb/{who}.glb'); k.append(f'{ko}:{f}:{order.look(who)[1] if who in order.MORE else .6}')
s = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H); threading.Thread(target=s.serve_forever, daemon=True).start(); o = Options(); [o.add_argument(a) for a in ('--headless=new', '--mute-audio', '--use-angle=d3d11', '--enable-gpu', '--ignore-gpu-blocklist', '--hide-scrollbars')]; o.set_capability('goog:loggingPrefs', {'browser': 'ALL'}); d = Chrome(options=o)
try:
    d.get(f'http://127.0.0.1:{s.server_port}/look.html?px={px}&k=' + quote(','.join(k))); end = time.time() + 50
    while d.title != 'ok' and time.time() < end: time.sleep(.1)
    w, h = d.execute_script('return [document.body.offsetWidth, document.body.offsetHeight]'); d.execute_cdp_cmd('Emulation.setDeviceMetricsOverride', {'width': w, 'height': h, 'deviceScaleFactor': 1, 'mobile': False}); time.sleep(.2); d.save_screenshot(f'{A}/cmp/{out}.png'); print(out, w, h, d.title, [l['message'][:160] for l in d.get_log('browser') if l['level'] == 'SEVERE'])
finally: d.quit()
