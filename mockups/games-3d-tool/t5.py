"""휴대폰 흉내: CPU 4배 느리게, 360x780 화면 배율 3. 10초 몰면서 장당 시간과 그리는 양을 잼. t5.py <페이지> <그림체> [cpu 배수]"""
import sys, time
from cam import *
page, s, k = sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 4; G = '__sub' if page == 'submarine' else '__car'
d = open_page(f'http://127.0.0.1:8497/games-{page}/index.html', 360, 780, 3); ready(d)
if s not in ('r', 'day'): d.execute_script(f'{G}.wear(arguments[0])', s); time.sleep(3)
d.execute_cdp_cmd('Emulation.setCPUThrottlingRate', dict(rate=k)); d.execute_script(f'{G}.dive()' if G == '__sub' else f'{G}.race();{G}.go()')
d.execute_script('''window.T=[];let l=0;(function f(n){ if(l)T.push(n-l); l=n; requestAnimationFrame(f)})(0); ''')
finger(d, 'touchStart', 180, 560); t = time.time(); i = 0
while time.time() - t < 10: i += 1; finger(d, 'touchMove', 180 + (40 if i % 8 < 4 else -40), 600); time.sleep(.25)
finger(d, 'touchEnd')
print(page, s, f'CPU {k}배 느리게', d.execute_script(f'const a=T.slice(10).sort((x,y)=>x-y),i={G}.gl.info.render;return {{장수:a.length, 평균fps:Math.round(1000/(a.reduce((x,y)=>x+y)/a.length)), 느린1퍼센트ms:Math.round(a[Math.floor(a.length*.99)]), 그리기:i.calls, 삼각형:i.triangles, 배율:{G}.gl.getPixelRatio()}}')); d.quit()
