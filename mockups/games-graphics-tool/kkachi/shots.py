"""같은 장면을 지금 게임(now)과 새 그림(new)으로 찍어 shots/에. python shots.py now|new [장면 …] (저장소 폴더에서). png는 확인용, webp는 시안의 견주기용"""
import os, sys, io, base64, tempfile, threading, time, socket
R=os.getcwd(); A=R+'/output/art_kkachi/'; what=sys.argv[1]; only=sys.argv[2:]; from PIL import Image
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options
FILL="demo=false;begin();G.seed=11;fs=[];for(const [l,x,y] of [[10,105,420],[9,300,430],[8,250,270],[7,60,250],[6,355,300],[5,150,190],[4,340,205],[3,235,170],[2,90,150],[1,285,175],[0,200,150],[5,365,130],[3,30,140],[2,185,100],[4,300,110]])add(l,x,y);for(let i=0;i<500;i++){for(const f of fs){f.px=f.x;f.py=f.y;f.pa=f.a}step()}events=[];fresh();G.mode='play';G.now=4;G.next=3;G.big=10;G.score=1520;G.danger=0;aim=bird.x=150;hint('');"
SC={'home':(390,844,False,"","",.8),'play':(390,844,False,FILL,"",1.1),'night':(390,844,True,FILL,"",1.1),
    'over':(390,844,False,FILL,"finish();",2.4),'wide':(1366,768,False,FILL,"",1.1),'widehome':(1366,768,False,"","",.8),'widenight':(1366,768,True,FILL,"",1.1),'pause':(390,844,False,FILL,"pause();",.7),'small':(360,640,False,"","",.8),'land':(844,390,False,FILL,"",1)}
o=Options(); [o.add_argument(a) for a in('--headless=new','--window-size=1400,900','--mute-audio','--disable-extensions','--hide-scrollbars')]; o.set_capability('goog:loggingPrefs',{'browser':'ALL'})
if what in ('now','game'):
    sys.path[:0]=[R+'/tests',R+'/app']; import common; os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(),LOG_LEVEL='CRITICAL',TELEGRAM_TOKEN='')
    import storage, web_server, accounts, kkachi
    storage.init_db(); s=socket.socket(); s.bind(('127.0.0.1',0)); port=s.getsockname()[1]; s.close(); B=f'http://127.0.0.1:{port}'
    threading.Thread(target=web_server.ThreadedHTTPServer(('127.0.0.1',port),web_server.KeywordAPIServer).serve_forever,daemon=True).start()
d=Chrome(options=o)
try:
    if what in ('now','game'): common.member_login(d,B,'namu1',['yeye','games'])
    for n in only or SC:
        w,h,night,code,after,t=SC[n]; d.execute_cdp_cmd('Emulation.setDeviceMetricsOverride',dict(width=w,height=h,deviceScaleFactor=2 if w<900 else 1,mobile=w<900))
        d.get(B+'/games/kkachi/' if what in ('now','game') else 'file:///'+R.replace(os.sep,'/')+'/mockups/kkachi-art.html')
        for _ in range(300):
            if d.execute_script("return typeof ready!=='undefined' && ready && !!back"): break
            time.sleep(.1)
        else: print('안 열림',n,d.get_log('browser')[:4]); continue
        d.execute_script("document.documentElement.classList.toggle('theme-dark',arguments[0]);if(document.body)document.body.classList.toggle('theme-dark',arguments[0]);const s=document.createElement('style');s.textContent='#mock,.site-top{display:none!important}.stage{top:0!important}';document.head.append(s)",night); time.sleep(.5)
        if code: d.execute_script(code)
        if after: time.sleep(.3); d.execute_script(after)
        time.sleep(t); im=Image.open(io.BytesIO(base64.b64decode(d.execute_cdp_cmd('Page.captureScreenshot',{'format':'png'})['data']))).convert('RGB'); im.save(f'{A}shots/{what}-{n}.png')
        k=560 if w<900 else 900; im.resize((k,round(k*im.height/im.width)),Image.LANCZOS).save(f'{A}shots/{what}-{n}.webp',quality=82,method=6)
        bad=[e['message'][:200] for e in d.get_log('browser') if e['level']=='SEVERE' and 'favicon' not in e['message']]; print(n,bad[:3] or 'ok',flush=True)
finally: d.quit()
