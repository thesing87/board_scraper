import sys; sys.argv=['e2e_hole.py','none']
src=open('tests/e2e_hole.py',encoding='utf-8').read(); src=src[:src.index("def play():")]; exec(compile(src,'tests/e2e_hole.py','exec'))
import json, os
out=os.environ['SHOT_OUT']; n=int(os.environ['STAGE']); phone=os.environ.get('PHONE')=='1'
import traceback
try:
    device(phone); w,h=(390,844) if phone else (1280,800); cdp('Emulation.setDeviceMetricsOverride',{'width':w,'height':h,'deviceScaleFactor':2.5 if phone else 1,'mobile':phone})
    load(); js("window.OK = false; hole.load(arguments[0]).then(() => window.OK = true)", n); wait('window.OK', 40); js('hole.start()'); time.sleep(2)
    print(n, 'phone' if phone else 'pc', js("const C=[...new Set(hole.S.items.map(i=>i.mesh))]; return {kinds:C.length, items:hole.S.items.length, tris:C.map(c=>c.all.map(m=>m.count*(m.geometry.index.count/3)|0)).reduce((a,b)=>a.map((v,i)=>v+(b[i]||0)),[0,0,0,0]), counts:C.map(c=>c.all.map(m=>m.count)).reduce((a,b)=>a.map((v,i)=>v+(b[i]||0)),[0,0,0,0]), render:hole.gl.info.render, mem:hole.gl.info.memory}"))
    d.save_screenshot(out); lv=os.environ.get('LV')
    if lv:
        js('hole.at(0,0,arguments[0])', int(lv)); time.sleep(1); d.save_screenshot(out.replace('.png','b.png')); print(js("return hole.gl.info.render"))
except Exception: traceback.print_exc()
finally:
    d.quit(); sys.stdout.flush(); sys.stderr.flush(); os._exit(0)
