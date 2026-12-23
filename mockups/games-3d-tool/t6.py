"""처음 하는 사람처럼: 첫 화면 단추를 눌러 들어가 손가락으로만 몰고, 멈춤·그림체 바꾸기·결과·사기까지"""
import time
from cam import *
d = open_page('http://127.0.0.1:8497/games-submarine/index.html', scale=1); ready(d); d.execute_script('localStorage.clear()'); d.refresh(); ready(d); time.sleep(.8)
def tapsel(sel):
    x, y = d.execute_script('const b=document.querySelector(arguments[0]).getBoundingClientRect();return [b.x+b.width/2,b.y+b.height/2]', sel); finger(d, 'touchStart', x, y); time.sleep(.05); finger(d, 'touchEnd'); time.sleep(.35)
M = 'return document.body.dataset.mode'; P = 'const p=__sub.sub.p;return [p.x,p.y,p.z].map(v=>+v.toFixed(1))'
shot(d, 'q_0.jpg'); tapsel('#title [data-go=dive]'); print('잠수하기 →', d.execute_script(M)); a = d.execute_script(P)
finger(d, 'touchStart', 195, 560); finger(d, 'touchMove', 195, 620); time.sleep(4); b = d.execute_script(P); shot(d, 'q_1.jpg'); print('아래로 끌기', a, '→', b); finger(d, 'touchMove', 260, 560); time.sleep(1.2); print('오른쪽 끌기 방향', round(d.execute_script('return __sub.sub.yaw'), 2)); finger(d, 'touchEnd')
finger(d, 'touchStart', 190, 500); time.sleep(.06); finger(d, 'touchEnd'); time.sleep(.5); print('톡 → 음파', d.execute_script("return document.querySelector('#sonar').className")); shot(d, 'q_2.jpg')
tapsel('.round'); print('멈춤 →', d.execute_script(M)); tapsel('#pause [data-style=t]'); time.sleep(3); tapsel('#pause [data-go=play]'); print('만화풍으로 이어서 →', d.execute_script(M)); time.sleep(.6); shot(d, 'q_3.jpg')
d.execute_script('__sub.me.coins=500; __sub.end(true)'); time.sleep(.5); print('결과 →', d.execute_script(M)); tapsel('#shop [data-k=air]'); print('산소통 사기', d.execute_script('return [__sub.me.coins,__sub.me.lv.air]')); shot(d, 'q_4.jpg'); tapsel('#dock [data-go=dive]'); print('다시 잠수 →', d.execute_script(M), d.execute_script('return __sub.air'))
d.execute_script('__sub.air=.4; __sub.sub.p.set(0,-20,-30)'); time.sleep(4); print('산소가 떨어지면 →', d.execute_script(M), d.execute_script("return document.querySelector('#r-title').textContent")); d.refresh(); ready(d); print('새로 열어도 남는지', d.execute_script('return [__sub.me.coins,__sub.me.lv.air,__sub.me.style]')); print([x for x in logs(d) if 'shot_' not in x and 'favicon' not in x and 'vibrate' not in x]); d.quit()
