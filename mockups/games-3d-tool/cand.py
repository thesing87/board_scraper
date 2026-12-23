"""고르는 화면 사진 후보: 저절로 몰면서 정한 초마다"""
import sys, time
from cam import *
look = sys.argv[1]; car = dict(day='red', night='blue', toy='yellow')[look]; d = open_page('http://127.0.0.1:8497/games-minicar/index.html', 600, 800, 1, False); ready(d)
if look != 'day': d.execute_script('__car.wear(arguments[0])', look); time.sleep(3)
d.execute_script('const c=document.createElement("style");c.textContent="#hud,.pane,#load,#count,#stick{display:none!important}";document.head.append(c);__car.pick(arguments[0]);__car.race();__car.go()', car)
d.execute_script('''window.run=n=>{const c=__car,K=c.keys;for(let i=0;i<n;i++){const q=c.car,p=c.way[(q.idx+14)%c.N],w=Math.atan2(p.x-q.x,p.z-q.z);let e=q.h-w;e-=2*Math.PI*Math.round(e/2/Math.PI);delete K.ArrowLeft;delete K.ArrowRight;if(e>.07)K.ArrowRight=1;else if(e<-.07)K.ArrowLeft=1;c.step(1/60)}}''')
for i in range(7): d.execute_script('run(66)' if i else 'run(280)'); time.sleep(.22); shot(d, f'cand_{look}_{i}.jpg')
d.quit()
