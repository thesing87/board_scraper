"""전체 주소(/play/all/…)를 대화방에 붙였을 때 보이는 그림 app/static/games/share.jpg를 만듦: 게임마다의 share.jpg를 3칸씩 모음.
게임이 늘면 아래 순서에 더하고 다시 돌림 (아홉 개가 넘으면 앞의 아홉 개). 그림을 바꾸면 guests.py의 share.jpg?v= 번호도 올림
    python mockups/games-share/collage.py"""
import base64, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'tests'))
import common
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

ORDER = ['kkachi', 'bagknight', 'submarine', 'minicar', 'hole', 'skyisle', 'seogo', 'sudoku', 'blackbell']
STATIC = os.path.join(ROOT, 'app', 'static')
tile = lambda g: '<img src="data:image/jpeg;base64,' + base64.b64encode(open(os.path.join(STATIC, g, 'share.jpg'), 'rb').read()).decode() + '">'
HTML = f"""<!DOCTYPE html><meta charset="utf-8"><style>body{{margin:0;width:1200px;height:630px;box-sizing:border-box;padding:12px;background:#FFD43B;display:grid;grid-template:repeat(3,1fr)/repeat(3,1fr);gap:12px}}
img{{width:100%;height:100%;min-height:0;object-fit:cover;border-radius:18px;display:block}}</style>{''.join(map(tile, ORDER[:9]))}"""
o = Options()
for a in ('--headless=new', '--window-size=1200,630', '--hide-scrollbars'):
    o.add_argument(a)
d = Chrome(options=o)
try:
    d.get('about:blank')
    d.execute_script('document.open(); document.write(arguments[0]); document.close()', HTML)
    while not d.execute_script("return document.images.length === 9 && [...document.images].every(i => i.complete && i.naturalWidth)"):
        time.sleep(.05)
    shot = d.execute_cdp_cmd('Page.captureScreenshot', {'format': 'jpeg', 'quality': 86, 'clip': {'x': 0, 'y': 0, 'width': 1200, 'height': 630, 'scale': 1}})
    os.makedirs(os.path.join(STATIC, 'games'), exist_ok=True)
    with open(os.path.join(STATIC, 'games', 'share.jpg'), 'wb') as f:
        f.write(base64.b64decode(shot['data']))
finally:
    d.quit()
