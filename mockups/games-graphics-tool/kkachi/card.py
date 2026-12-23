"""게임 목록의 카드(card.webp)와 아이콘(icon.webp): 시안 한 장(mockups/kkachi-art.html)을 열어 게임의 그리기 함수로 그림. build.py 뒤에, 저장소 폴더에서"""
import os, io, base64, time
from PIL import Image
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options
R=os.getcwd(); N=R+'/output/art_kkachi/next/card/'; os.makedirs(N,exist_ok=True)
o=Options(); [o.add_argument(a) for a in('--headless=new','--window-size=1300,800','--mute-audio','--disable-extensions')]
d=Chrome(options=o); d.set_script_timeout(60)
CARD="""const done=arguments[arguments.length-1], i=new Image(); i.src=arguments[0]; i.decode().then(()=>i).then(im=>{ baked=0; bakeAll(3); const v=document.createElement('canvas'); v.width=1216; v.height=593; const c=v.getContext('2d'); c.imageSmoothingQuality='high';
 c.drawImage(im,-90,-152,1360,1360*im.height/im.width);
 const L=[[10,104,420,.25],[9,300,437,-.3],[8,232,290,.25],[7,64,262,-.2],[6,340,292,.3],[5,150,176,-.15],[4,300,195,.2],[3,362,190,-.2],[2,30,170,.1],[1,92,166,.2],[0,200,190,.2]];
 c.save(); c.translate(772,78); c.scale(.86,.86); c.save(); c.filter='blur(8px)'; oval(c,W/2+20,H+16,W/2+30,15,'rgba(40,18,6,.45)'); c.restore(); jarBack(c,DAY); for(const [l,x,y,a] of L) fruit(c,l,x,y,FRUIT[l].r,a,l%3===1?'joy':''); jarFront(c,DAY); c.restore();
 c.save(); c.translate(430,352); c.scale(2.3,2.3); fruit(c,0,2,15,16,.1,'joy'); magpie(c,3); c.restore(); done(v.toDataURL('image/png')) }, e=>done('x,'+e))"""
ICON="""const done=arguments[1]; baked=0; bakeAll(3); const v=document.createElement('canvas'); v.width=v.height=360; const c=v.getContext('2d'); c.imageSmoothingQuality='high'; c.beginPath(); c.roundRect(0,0,360,360,48); c.clip();
 const g=c.createLinearGradient(0,0,0,360); g.addColorStop(0,'#3f9fe0'); g.addColorStop(1,'#d9f0fb'); c.fillStyle=g; c.fillRect(0,0,360,360); fruit(c,10,180,296,140,0,'joy'); fruit(c,3,322,330,52,.2,''); fruit(c,0,34,336,34,-.2,''); c.save(); c.translate(204,172); c.scale(1.3,1.3); magpie(c,3); c.restore(); done(v.toDataURL('image/png'))"""
try:
    d.get('file:///'+R.replace(os.sep,'/')+'/mockups/kkachi-art.html')
    for _ in range(300):
        if d.execute_script("return typeof ready!=='undefined' && ready && !!back"): break
        time.sleep(.1)
    back='data:image/webp;base64,'+base64.b64encode(open(R+'/output/art_kkachi/cut/winter-w.webp','rb').read()).decode()
    get=lambda js: Image.open(io.BytesIO(base64.b64decode(d.execute_async_script(js,back).split(',')[1])))
    a=get(CARD).convert('RGB').resize((1120,546),Image.LANCZOS); a.save(N+'card.webp',quality=84,method=6); a.save(N+'../../shots/card.png')
    b=get(ICON).convert('RGBA').resize((240,240),Image.LANCZOS); b.save(N+'icon.webp',quality=88); b.save(N+'../../shots/icon.png'); print('ok',os.path.getsize(N+'card.webp')//1024,os.path.getsize(N+'icon.webp')//1024,'KB')
finally: d.quit()
