"""달리는 모습 찍기: 저절로 몰게 하고 정한 초마다. c3.py <모습> [폭 높이]"""
import sys, time
from cam import *
look = sys.argv[1]; w, h = (int(sys.argv[2]), int(sys.argv[3])) if len(sys.argv) > 3 else (390, 844)
d = open_page('http://127.0.0.1:8497/games-minicar/index.html', w, h, 2 if w < 600 else 1, w < 600); print(look, ready(d))
if look != 'day': d.execute_script('__car.wear(arguments[0])', look); time.sleep(3)
shot(d, f'shot_{look}_title.jpg')
d.execute_script('''const c=__car,K=c.keys,way=c.way,N=c.N; c.race(); c.go(); setInterval(()=>{ if(c.mode!=='play')return; const q=c.car,p=way[(q.idx+Math.round(14+q.v*7))%N],w=Math.atan2(p.x-q.x,p.z-q.z); let e=q.h-w; e-=2*Math.PI*Math.round(e/2/Math.PI); delete K.ArrowLeft; delete K.ArrowRight; if(e>.07)K.ArrowRight=1; else if(e<-.07)K.ArrowLeft=1; const cv=Math.max(...[10,20,30].map(k=>Math.abs(way[(q.idx+k)%N].c))); if(q.drift?(Math.abs(e)>.1&&q.charge<1.4):cv>1.0&&Math.abs(e)>.2)K.Space=1; else delete K.Space; },16)''')
for i, t in enumerate((2.2, 2.0, 2.6, 2.6, 2.4)): time.sleep(t); shot(d, f'run_{look}_{i}.jpg')
i = d.execute_script('const i=__car.gl.info.render;return [i.calls,i.triangles,__car.gl.info.memory.textures,__car.mode]'); print(i, [x for x in logs(d) if 'shot_' not in x and 'i_' not in x and 'vibrate' not in x and 'favicon' not in x]); d.quit()
