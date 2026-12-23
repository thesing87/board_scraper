"""헤드리스 크롬(그래픽카드 켬)으로 시안을 열어 찍기: from cam import open_page, shot"""
import base64, time
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
def open_page(url, w=390, h=844, scale=2, touch=True):
    o = Options()
    for a in ('--headless=new', '--use-angle=d3d11', '--enable-gpu', '--ignore-gpu-blocklist', f'--window-size={w + 40},{h + 160}', '--autoplay-policy=no-user-gesture-required', '--mute-audio'): o.add_argument(a)
    o.set_capability('goog:loggingPrefs', {'browser': 'ALL'})
    d = webdriver.Chrome(options=o); d.set_script_timeout(60)
    d.execute_cdp_cmd('Emulation.setDeviceMetricsOverride', dict(width=w, height=h, deviceScaleFactor=scale, mobile=touch))
    if touch: d.execute_cdp_cmd('Emulation.setTouchEmulationEnabled', dict(enabled=True, maxTouchPoints=5))
    d.get(url); return d
def ready(d, sec=40):
    t = time.time()
    while time.time() - t < sec:
        if d.execute_script('return document.body.classList.contains("ready") && !!window.__sub || !!window.__car'): return round(time.time() - t, 1)
        time.sleep(.2)
    print('안 열림', logs(d)); return None
def logs(d): return [x['message'][:400] for x in d.get_log('browser') if x['level'] in ('SEVERE', 'WARNING')]
def shot(d, path): open(path, 'wb').write(base64.b64decode(d.execute_cdp_cmd('Page.captureScreenshot', dict(format='jpeg', quality=88))['data']))
def finger(d, kind, x=0, y=0): d.execute_cdp_cmd('Input.dispatchTouchEvent', dict(type=kind, touchPoints=[] if kind == 'touchEnd' else [dict(x=x, y=y)]))
