"""정할 것 화면에 넣을 3:4 그림과 화면 점검용 사진: poster.py <submarine|minicar> <그림체>. 게임 화면 그대로, 글자만 숨기고 찍음"""
import sys, time
from cam import *
page, s = sys.argv[1:3]; OUT = f'E:/git/board_scraper/mockups/games-{page}/shot_{s}.jpg'
d = open_page(f'http://127.0.0.1:8497/games-{page}/index.html', 600, 800, 1, False); ready(d); G = '__sub' if page == 'submarine' else '__car'
if s not in ('r', 'day'): d.execute_script(f'{G}.wear(arguments[0])', s); time.sleep(3)
d.execute_script('const c=document.createElement("style");c.textContent="#hud,#title,#load,#count,#stick{display:none!important}";document.head.append(c)')
if page == 'submarine':
    d.execute_script('''const s=__sub; s.me.lv={air:2,bag:2,engine:2,hull:2}; s.dive(); s.sharks.forEach(q=>q.p.set(60,-30,-60));
s.sub.p.set(-18,-31,-66); s.sub.yaw=Math.atan2(16,14)+.35; s.sub.pitch=-.12; for(let i=0;i<40;i++) s.tick(1/60,performance.now()/1000);''')
else:
    d.execute_script('''const c=__car,K=c.keys; c.race(); c.go(); for(let i=0;i<Math.round(60*8.2);i++){const q=c.car,p=c.way[(q.idx+14)%c.N],w=Math.atan2(p.x-q.x,p.z-q.z);let e=q.h-w;e-=2*Math.PI*Math.round(e/2/Math.PI);delete K.ArrowLeft;delete K.ArrowRight;if(e>.07)K.ArrowRight=1;else if(e<-.07)K.ArrowLeft=1;c.step(1/60)}''')
time.sleep(.35); shot(d, OUT); d.quit()
