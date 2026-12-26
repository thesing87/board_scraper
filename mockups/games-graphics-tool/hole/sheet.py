"""sheet.py 나올그림 칸수 한칸px 그림… : 그림 여러 장을 한 장으로 (이름을 붙여)"""
import os, sys, time
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options
out, c, px, files = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4:]
h = f'<!DOCTYPE html><meta charset=utf-8><style>body{{margin:0;font:600 13px sans-serif;display:grid;grid-template-columns:repeat({c},{px}px);background:#fff}}div{{position:relative}}img{{width:{px}px;height:{px}px;object-fit:contain;display:block}}b{{position:absolute;left:3px;top:2px;background:#fffc}}</style>' + ''.join(f'<div><img src="file:///{os.path.abspath(f).replace(os.sep, "/")}"><b>{os.path.basename(os.path.dirname(os.path.abspath(f)))}/{os.path.splitext(os.path.basename(f))[0]}</b></div>' for f in files)
p = os.path.abspath(out) + '.html'; open(p, 'w', encoding='utf-8').write(h); o = Options(); [o.add_argument(a) for a in ('--headless=new', '--hide-scrollbars', '--allow-file-access-from-files')]
d = Chrome(options=o)
try:
    d.execute_cdp_cmd('Emulation.setDeviceMetricsOverride', {'width': c * px, 'height': -(-len(files) // c) * px, 'deviceScaleFactor': 1, 'mobile': False}); d.get('file:///' + p.replace(os.sep, '/')); time.sleep(1); d.save_screenshot(out)
finally: d.quit(); os.remove(p)
