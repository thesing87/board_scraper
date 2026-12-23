"""시안 확인: play(손가락으로 떨어뜨리기·멈춤·견주기 단추), look(철과 낮밤 여덟 장), speed new|now(한 장면 그리는 시간). 저장소 폴더에서"""
import os, sys, io, base64, time, tempfile, threading, socket
R=os.getcwd(); A=R+'/output/art_kkachi/'; what=sys.argv[1]; now='now' in sys.argv; from PIL import Image
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options
o=Options(); [o.add_argument(a) for a in('--headless=new','--window-size=1400,900','--mute-audio','--disable-extensions','--hide-scrollbars')]; o.set_capability('goog:loggingPrefs',{'browser':'ALL'})
if now:
    sys.path[:0]=[R+'/tests',R+'/app']; import common; os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(),LOG_LEVEL='CRITICAL',TELEGRAM_TOKEN='')
    import storage, web_server
    storage.init_db(); s=socket.socket(); s.bind(('127.0.0.1',0)); port=s.getsockname()[1]; s.close(); B=f'http://127.0.0.1:{port}'
    threading.Thread(target=web_server.ThreadedHTTPServer(('127.0.0.1',port),web_server.KeywordAPIServer).serve_forever,daemon=True).start()
d=Chrome(options=o); js=d.execute_script; cdp=d.execute_cdp_cmd
def shot(): return Image.open(io.BytesIO(base64.b64decode(cdp('Page.captureScreenshot',{'format':'png'})['data']))).convert('RGB')
def tap(sel):
    x,y=js("const r=document.querySelector(arguments[0]).getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]",sel); touch(x,y); time.sleep(.25)
def touch(x,y,x2=None):
    cdp('Input.dispatchTouchEvent',{'type':'touchStart','touchPoints':[{'x':x,'y':y}]})
    if x2 is not None: cdp('Input.dispatchTouchEvent',{'type':'touchMove','touchPoints':[{'x':x2,'y':y}]})
    cdp('Input.dispatchTouchEvent',{'type':'touchEnd','touchPoints':[]})
try:
    if now: common.member_login(d,B,'namu1',['yeye','games'])
    cdp('Emulation.setDeviceMetricsOverride',dict(width=390,height=844,deviceScaleFactor=2.5 if what=='speed' else 2,mobile=True)); cdp('Emulation.setTouchEmulationEnabled',{'enabled':True})
    d.get(B+'/games/kkachi/' if now else 'file:///'+R.replace(os.sep,'/')+'/mockups/kkachi-art.html')
    for _ in range(300):
        if js("return typeof ready!=='undefined' && ready && !!back"): break
        time.sleep(.1)
    if what=='press':
        tap('#ov .main'); time.sleep(1.2); r=js("const r=document.querySelector('#shake').getBoundingClientRect(), e=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);window.got=[];for(const k of ['pointerdown','pointerup','pointercancel','click'])document.addEventListener(k,e=>got.push(k+' '+(e.target.id||e.target.tagName)),true);return [r.x,r.y,r.width,r.height,e.outerHTML.slice(0,60),innerWidth,innerHeight]"); print(r)
        tap('#shake'); time.sleep(.5); print('남은 흔들기',js('return [G.shakes,G.shake,got]')); time.sleep(1.2); tap('#shake'); time.sleep(.3); print('두 번째',js("return [G.shakes,document.getElementById('shake').disabled]")); shot().save(A+'shots/chk-shake.png')
        for i in range(4): touch(200,500,60+i*70); time.sleep(.8)
        js("pause();document.querySelector('[data-do=later]').click()"); time.sleep(3); shot().save(A+'shots/chk-back.png'); print('병 아래·판 위',js("return [view.y+(H+15)*view.s, document.getElementById('panel').getBoundingClientRect().top-48]"))
    elif what=='play':
        tap('#ov .main'); assert js('return page')=='play',js('return page'); time.sleep(.6)
        for i in range(9): touch(200,500,60+i*33); time.sleep(.75)
        print('떨어뜨린 수',js('return G.drops'),'합친 수',js('return G.merges'),'점수',js('return G.score')); assert js('return G.drops')>=8
        shot().save(A+'shots/chk-play.png'); tap('#shake'); print('남은 흔들기',js('return G.shakes')); tap('#pause'); assert js('return page')=='pause'
        js("document.querySelector('[data-do=later]').click()"); time.sleep(.8); assert js('return page')=='home'; shot().save(A+'shots/chk-back.png')
        tap('#cmp'); time.sleep(.4); shot().save(A+'shots/chk-cmp.png'); print('견주기 그림',js("return [...document.querySelectorAll('#seen img')].filter(i=>i.naturalWidth).length")); tap('#cmp'); print('넘침',js('return document.documentElement.scrollWidth'))
    elif what=='look':
        tap('#ov .main'); b=Image.new('RGB',(4*400,2*866),'white')
        for j,n in enumerate((False,True)):
            if n: tap('#day')
            for i,k in enumerate(('spring','summer','autumn','winter')):
                js("const s=document.getElementById('season');s.value=arguments[0];s.dispatchEvent(new Event('change'))",k); time.sleep(1.1); b.paste(shot().resize((392,848),Image.LANCZOS),(i*400,j*866))
        b.save(sys.argv[2],quality=86)
    else:
        FILL=open(A+'shots.py',encoding='utf8').read().split('FILL="')[1].split('"\n')[0]; js(FILL); time.sleep(.5)
        r=js("const r=[];for(let i=0;i<150;i++){const t=performance.now();draw(1,1/60);ctx.getImageData(0,0,1,1);r.push(performance.now()-t)}r.sort((a,b)=>a-b);return [r[75],r[142]].map(v=>+v.toFixed(2))"); print('지금' if now else '새 그림','한 장면 그리기 가운데값·95% (밀리초)',r)
    bad=[e['message'][:200] for e in d.get_log('browser') if e['level']=='SEVERE' and 'favicon' not in e['message']]; print('오류',bad[:3] or '없음')
finally: d.quit()
