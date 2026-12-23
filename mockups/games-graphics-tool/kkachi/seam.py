"""단추 그림의 이음새: 화면 배율마다 '시작하기'와 '흔들기'를 제 화소로 찍어 모음"""
import os, sys, tempfile, threading, socket, time, io, base64
R=os.getcwd(); sys.path[:0]=[R+'/tests',R+'/app']; import common; os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(),LOG_LEVEL='CRITICAL',TELEGRAM_TOKEN='')
import storage, web_server
from PIL import Image
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options
storage.init_db(); s=socket.socket(); s.bind(('127.0.0.1',0)); port=s.getsockname()[1]; s.close(); B=f'http://127.0.0.1:{port}'
threading.Thread(target=web_server.ThreadedHTTPServer(('127.0.0.1',port),web_server.KeywordAPIServer).serve_forever,daemon=True).start()
o=Options(); [o.add_argument(a) for a in('--headless=new','--window-size=1300,900','--mute-audio','--disable-extensions','--hide-scrollbars')]; d=Chrome(options=o); js=d.execute_script
def grab(sel,k):
    r=js("const r=document.querySelector(arguments[0]).getBoundingClientRect();return [r.x,r.y,r.right,r.bottom]",sel); im=Image.open(io.BytesIO(base64.b64decode(d.execute_cdp_cmd('Page.captureScreenshot',{'format':'png'})['data']))).convert('RGB'); return im.crop([round(v*k) for v in (r[0]-6,r[1]-6,r[2]+6,r[3]+8)])
try:
    common.member_login(d,B,'namu1',['yeye','games']); out=Image.new('RGB',(1500,1150),'white'); y=0
    for w,k in ((390,1.75),(412,2.625),(360,3),(384,2.8125)):
        d.execute_cdp_cmd('Emulation.setDeviceMetricsOverride',dict(width=w,height=820,deviceScaleFactor=k,mobile=True)); d.get(B+'/games/kkachi/')
        for _ in range(100):
            if js("return typeof ready!=='undefined' && ready && !!back"): break
            time.sleep(.1)
        time.sleep(.4); a=grab('#ov .main',k); js("begin()"); time.sleep(.8); b=grab('#shake',k); out.paste(a,(0,y)); out.paste(b,(1200,y)); print(k,a.size,b.size); y+=max(a.height,b.height)+10
    out.save(R+'/output/art_kkachi/shots/seam.png')
finally: d.quit()
