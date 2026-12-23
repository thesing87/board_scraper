"""카드와 아이콘이 나오는 화면(게임 목록·대시보드·YeYe홈)을 찍음"""
import os, sys, tempfile, threading, socket, time, io, base64
R=os.getcwd(); sys.path[:0]=[R+'/tests',R+'/app']; import common; os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(),LOG_LEVEL='CRITICAL',TELEGRAM_TOKEN='')
import storage, web_server
from PIL import Image
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options
storage.init_db(); s=socket.socket(); s.bind(('127.0.0.1',0)); port=s.getsockname()[1]; s.close(); B=f'http://127.0.0.1:{port}'
threading.Thread(target=web_server.ThreadedHTTPServer(('127.0.0.1',port),web_server.KeywordAPIServer).serve_forever,daemon=True).start()
o=Options(); [o.add_argument(a) for a in('--headless=new','--window-size=1300,900','--disable-extensions','--hide-scrollbars')]; d=Chrome(options=o)
try:
    common.member_login(d,B,'namu1',['yeye','games']); d.execute_cdp_cmd('Emulation.setDeviceMetricsOverride',dict(width=390,height=844,deviceScaleFactor=1.5,mobile=True)); out=Image.new('RGB',(3*600,1266),'white')
    for i,p in enumerate(('/games/','/','/yeye/')):
        d.get(B+p); time.sleep(1.5); print(p,d.execute_script("const e=[...document.querySelectorAll('img')].filter(i=>i.src.includes('/kkachi/')); if(e[0]) e[0].scrollIntoView({block:'center'}); return e.map(i=>[i.src.split('/').pop(),i.naturalWidth])")); time.sleep(.5)
        out.paste(Image.open(io.BytesIO(base64.b64decode(d.execute_cdp_cmd('Page.captureScreenshot',{'format':'png'})['data']))).convert('RGB'),(i*600,0))
    out.save(R+'/output/art_kkachi/shots/lists.jpg',quality=85)
finally: d.quit()
