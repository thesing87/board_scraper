"""처음 하는 사람처럼: 단추로 차·모습을 고르고, 손가락으로 끝까지 한 판, 기록과 유령이 남는지"""
import time
from cam import *
U = 'http://127.0.0.1:8497/games-minicar/index.html'; d = open_page(U, scale=1); ready(d); d.execute_script('localStorage.clear()'); d.refresh(); ready(d); time.sleep(.5); M = 'return document.body.dataset.mode'
def tap(sel, i=0):
    x, y = d.execute_script('const b=document.querySelectorAll(arguments[0])[arguments[1]].getBoundingClientRect();return [b.x+b.width/2,b.y+b.height/2]', sel, i); finger(d, 'touchStart', x, y); time.sleep(.05); finger(d, 'touchEnd'); time.sleep(.3)
tap('.cars button', 2); print('차 고름', d.execute_script('return __car.me.car')); i = d.execute_script('return [...document.querySelectorAll("#title button")].findIndex(b=>b.textContent.includes("장난감"))'); tap('#title button', i); time.sleep(3); shot(d, 'q_0.jpg')
i = d.execute_script('return [...document.querySelectorAll("#title button")].findIndex(b=>b.textContent.includes("달리기"))'); tap('#title button', i); print('달리기 →', d.execute_script(M)); time.sleep(3)
finger(d, 'touchStart', 195, 560); t = time.time()                                       # 손가락으로만 몰기: 가야 할 쪽으로 끎
while time.time() - t < 75 and d.execute_script(M) == 'play':
    e = d.execute_script('const c=__car,q=c.car,p=c.way[(q.idx+15)%c.N];let e=q.h-Math.atan2(p.x-q.x,p.z-q.z);return e-2*Math.PI*Math.round(e/2/Math.PI)'); finger(d, 'touchMove', 195 + max(-60, min(60, e * 150)), 560); time.sleep(.03)
finger(d, 'touchEnd'); time.sleep(.6); shot(d, 'q_1.jpg'); print('한 판', round(time.time() - t), '초 →', d.execute_script(M), d.execute_script('return [__car.rank,__car.laps.map(x=>+x.toFixed(1)),!!__car.me.ghost]'))
d.refresh(); ready(d); print('새로 열어도', d.execute_script('return [__car.me.car,__car.me.best]')); d.execute_script('__car.race();__car.go()'); time.sleep(.5); print('내 유령까지 대수', d.execute_script('return __car.ghosts.length+1')); print([x for x in logs(d) if 'favicon' not in x and 'vibrate' not in x]); d.quit()
