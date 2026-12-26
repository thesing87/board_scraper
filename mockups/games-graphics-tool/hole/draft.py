"""밑그림 다시 찍기: node build.mjs --out ../../../output/art_hole_ai/bin 으로 구운 코드 모델을 흰 바탕에 찍음 → output/art_hole_ai/draft/<이름>.png (1024)
draft.py 이름[@도는각:높이각]…     각은 라디안. 없으면 order.py의 VIEW. 이름이 없으면 112개 모두
draft.py --icon 모델폴더 [이름…]    게임 모델(m-*.bin)을 비치는 바탕에 찍어 목표와 판 고르기에 쓰는 app/static/hole/i-<이름>.webp (112). 이름이 없으면 지금 있는 아이콘 모두"""
import base64, glob, http.server, os, sys, threading, time
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); import order; ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..')); W, S = f'{ROOT}/output/art_hole_ai', f'{ROOT}/app/static/hole'
a = sys.argv[1:]; FROM = os.path.abspath(a.pop(a.index('--icon') + 1)) if '--icon' in a else None; names = [n for n in a if n != '--icon'] or ([os.path.basename(f)[2:-5] for f in sorted(glob.glob(f'{S}/i-*.webp'))] if FROM else list(order.MORE))


class H(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, '.js': 'text/javascript'}

    def translate_path(self, p):
        p = p.split('?')[0].lstrip('/')
        if p.startswith('models-in-game/'): return f'{FROM}/{p[15:]}'
        return next((q for q in (f'{HERE}/{p}', f'{W}/{p}', f'{ROOT}/app/static/{p}') if os.path.isfile(q)), f'{HERE}/{p}')

    def log_message(self, *a): pass


s = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H); threading.Thread(target=s.serve_forever, daemon=True).start(); os.makedirs(f'{W}/draft', exist_ok=True)
o = Options()
for a in ['--headless=new', '--use-angle=d3d11', '--enable-gpu', '--ignore-gpu-blocklist', '--hide-scrollbars', '--window-size=1100,1100']: o.add_argument(a)
d = Chrome(options=o); d.set_script_timeout(60)
try:
    d.get(f'http://127.0.0.1:{s.server_port}/{'icon' if FROM else 'draft'}.html'); end = time.time() + 60
    while d.title != 'ok' and time.time() < end: time.sleep(.1)
    for n in names:
        k, _, a = n.partition('@'); a = [float(v) for v in a.split(':')] if a else order.look(k)
        u = d.execute_async_script("const r = arguments[arguments.length - 1]; window.shot(arguments[0], arguments[1], arguments[2]).then(r, e => r('!' + e))", k, *a)
        if u[0] == '!': print('실패', k, u[:200]); continue
        open(f'{S}/i-{k}.webp' if FROM else f'{W}/draft/{k}.png', 'wb').write(base64.b64decode(u.split(',')[1]))
finally: d.quit()
