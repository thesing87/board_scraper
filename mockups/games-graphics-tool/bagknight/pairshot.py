"""같은 장면을 지금 게임(now)과 새 그림(new)으로 찍어 shots/에. python pairshot.py now|new (저장소 폴더에서)"""
import os, sys, io, base64, tempfile, threading, time, socket
R=os.getcwd(); A=R+'/output/art_bagknight/'; what=sys.argv[1]; from PIL import Image
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options
o=Options(); [o.add_argument(a) for a in('--headless=new','--window-size=1300,1000','--mute-audio','--disable-extensions')]
if what=='now':
    sys.path[:0]=[R+'/tests',R+'/app']; import common; os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(),LOG_LEVEL='CRITICAL',TELEGRAM_TOKEN='')
    import storage, web_server, accounts, bagknight
    storage.init_db(); s=socket.socket(); s.bind(('127.0.0.1',0)); port=s.getsockname()[1]; s.close(); B=f'http://127.0.0.1:{port}'
    threading.Thread(target=web_server.ThreadedHTTPServer(('127.0.0.1',port),web_server.KeywordAPIServer).serve_forever,daemon=True).start()
d=Chrome(options=o)
try:
    if what=='now': common.member_login(d,B,'namu1',['yeye','games'])
    d.execute_cdp_cmd('Emulation.setDeviceMetricsOverride',dict(width=390,height=844,deviceScaleFactor=2,mobile=True))
    d.get(B+'/games/bagknight/' if what=='now' else 'file:///C:/Users/thesi/board_scraper/mockups/bagknight-art.html')
    for _ in range(100):
        if d.execute_script("return typeof ready!=='undefined' && ready && document.body.classList.contains('ready')"): break
        time.sleep(.1)
    d.execute_script("const s=document.createElement('style');s.textContent='#mock,.site-top{display:none!important}.stage{top:0!important}#toast{display:none}';document.head.append(s)"); time.sleep(.4)
    for sc in open(A+'pair.txt',encoding='utf-8').read().split('\n---\n'):
        code,tag=sc.rsplit('//',1); n,t=tag.split(); d.execute_script(code); time.sleep(float(t)); im=Image.open(io.BytesIO(base64.b64decode(d.execute_cdp_cmd('Page.captureScreenshot',{'format':'png'})['data']))).convert('RGB'); im.resize((546,round(546*im.height/im.width)),Image.LANCZOS).save(f'{A}shots/{what}-{n}.webp',quality=80,method=6)
finally: d.quit()
