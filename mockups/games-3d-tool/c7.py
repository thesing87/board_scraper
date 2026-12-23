"""차 네 대를 옆·앞·뒤에서: c7.py <모습>"""
import sys, time
from cam import *
look = sys.argv[1]; d = open_page('http://127.0.0.1:8497/games-minicar/index.html', 640, 400, 1, False); ready(d)
if look != 'day': d.execute_script('__car.wear(arguments[0])', look); time.sleep(2.5)
d.execute_script('''const s=document.createElement("style");s.textContent=".pane,#hud,#load{display:none!important}";document.head.append(s);const c=__car,g=c.gl,o=g.render.bind(g);window.V=0;g.render=(s,m)=>{const p=c.car,a=p.h+[Math.PI/2,.5,Math.PI-.55][V],k=m.clone();k.position.set(p.x+Math.sin(a)*.26,V?.09:.045,p.z+Math.cos(a)*.26);k.fov=40;k.near=.01;k.updateProjectionMatrix();k.lookAt(p.x,.035,p.z);k.updateMatrixWorld();o(s,k)}''')
for n in ('red', 'blue', 'yellow', 'green'):
    d.execute_script('__car.pick(arguments[0])', n)
    for v in (0, 1, 2): d.execute_script('V=arguments[0]', v); time.sleep(.25); shot(d, f'w_{look}_{n}_{v}.jpg')
print([x for x in logs(d) if 'shot_' not in x and 'favicon' not in x]); d.quit()
