"""고르는 칸의 차 그림: 게임 속 차(바퀴 끼운 것)를 검은 바탕과 흰 바탕으로 찍어 바탕을 뺌. icons.py <모습 day|toy>"""
import base64, sys, time
from cam import *
look = sys.argv[1]; s = 's' if look == 'toy' else 'r'; d = open_page('http://127.0.0.1:8497/games-minicar/index.html', 640, 440, 1, False); ready(d)
if look != 'day': d.execute_script('__car.wear(arguments[0])', look); time.sleep(2.5)
d.execute_script('''const s=document.createElement("style");s.textContent=".pane,#hud,#load{display:none!important}#cv{opacity:1!important;transition:none!important}";document.head.append(s);const c=__car,g=c.gl,o=g.render.bind(g);window.BG=0;
g.render=(s,m)=>{const p=c.car,near=q=>{const w=q.getWorldPosition(q.position.clone());return Math.hypot(w.x-p.x,w.z-p.z)<.03&&Math.abs(q.position.y-p.y)<.05&&q.isGroup};const keep=s.children.filter(q=>!q.isLight&&!near(q)&&q.visible);keep.forEach(q=>q.visible=false);const b=s.background,f=s.fog;s.background=null;s.fog=null;g.setClearColor(BG?0xffffff:0,1);
const a=p.h+.62,k=m.clone();k.aspect=640/440;k.position.set(p.x+Math.sin(a)*.3,.11,p.z+Math.cos(a)*.3);k.fov=28;k.near=.01;k.updateProjectionMatrix();k.lookAt(p.x,.036,p.z);k.updateMatrixWorld();o(s,k);keep.forEach(q=>q.visible=true);s.background=b;s.fog=f}''')
def grab(name): open(name, 'wb').write(base64.b64decode(d.execute_cdp_cmd('Page.captureScreenshot', dict(format='png'))['data']))
d.execute_script('__car.show("pause")')
for n in ('red', 'blue', 'yellow', 'green'):
    d.execute_script('__car.pick(arguments[0]);document.body.dataset.mode="title"', n); d.execute_script('BG=0'); time.sleep(.4); grab(f'_k_{s}_{n}.png'); d.execute_script('BG=1'); time.sleep(.25); grab(f'_w_{s}_{n}.png')
d.quit()
