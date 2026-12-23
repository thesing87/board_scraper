"""장면마다 옮겨 놓고 찍기: t4.py <그림체>. 보물, 물고기, 상어, 해파리, 난파선, 해구, 결과·상점, 음파"""
import sys, time, json
from cam import *
s = sys.argv[1]; t0 = time.time()
d = open_page('http://127.0.0.1:8497/games-submarine/index.html', scale=1.5); ready(d); d.execute_script('localStorage.clear()')
if s != 'r': d.execute_script('__sub.wear(arguments[0])', s); time.sleep(2.5)
print(d.execute_script('return Object.fromEntries(["chest","vase","mask"].map(k=>[k,__sub.loot.filter(o=>o.k===k).map(o=>o.p.toArray().map(Math.round))]))') if s == 'r' else '')
d.execute_script('''const s=__sub; s.me.lv={air:2,bag:2,engine:2,hull:2}; s.dive(); s.me.lv={air:2,bag:2,engine:2,hull:2};
window.at=(x,y,z,yaw,pitch=0)=>{ s.sub.p.set(x,y,z); s.sub.yaw=yaw; s.sub.pitch=pitch; if(s.sub.v&&s.sub.v.set)s.sub.v.set(0,0,0); s.air=130; for(let i=0;i<20;i++)s.tick(1/60,performance.now()/1000); };
window.look=(p,back,up=0)=>{ const h=Math.hypot(p.x,p.z)||1, dx=p.x/h, dz=p.z/h; at(p.x-dx*back,p.y+up,p.z-dz*back,Math.atan2(-dx,-dz)+.3); };''')
W = 'const s=__sub;'
SC = [('chest', W + 'const o=s.loot.find(o=>o.k==="chest"&&!o.gone); look(o.p,6,1.2)'), ('fish', W + 'const o=s.fish.find(o=>o.k==="tang"&&!o.gone)||s.fish[0]; look(o.p,6,.4)'), ('puffer', W + 'const o=s.fish.find(o=>o.k==="puffer"&&!o.gone); look(o.p,5,.3)'),
      ('shark', W + 'const o=s.sharks[0]; look(o.p,10,1)'), ('jelly', W + 'const o=s.jelly[0]; look(o.p||o,7,0)'), ('wreck', W + 'at(-20,-30,-60,Math.atan2(14,20),-.15)'), ('trench', W + 'const o=s.loot.find(o=>o.k==="mask"); look(o.p,8,1.5)'), ('sonar', W + 'at(10,-24,-46,0.2,-.1); s.sonar()')]
names = []
for n, js in SC:
    try: d.execute_script(js); time.sleep(.55); shot(d, f'sc_{s}_{n}.jpg'); names.append(f'sc_{s}_{n}.jpg')
    except Exception as e: print(n, str(e)[:160])
d.execute_script(W + 's.end(true)'); time.sleep(.6); shot(d, f'sc_{s}_dock.jpg')
print(s, round(time.time() - t0), '초', d.execute_script('const i=__sub.gl.info.render;return [i.calls,i.triangles]'), [x for x in logs(d) if 'shot_' not in x and 'favicon' not in x and 'vibrate' not in x]); d.quit()
