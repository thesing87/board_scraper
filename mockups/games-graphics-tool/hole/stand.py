"""묶은 모델(m-*.bin)을 정면(위)과 옆(아래)에서 눈높이로 찍어 바로 섰는지 봄: python -X utf8 stand.py 모델폴더 나올이름 [이름,이름…]   → output/art_hole_ai/cmp/<나올이름>.png (selenium)"""
import base64, glob, http.server, json, os, sys, threading, time
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options
T=os.path.dirname(os.path.abspath(__file__)); R=os.path.abspath(T+'/../../..'); FROM=os.path.abspath(sys.argv[1]); OUT=f'{R}/output/art_hole_ai/cmp/{sys.argv[2]}.png'; names=sys.argv[3].split(',') if len(sys.argv)>3 else [os.path.basename(f)[2:-4] for f in sorted(glob.glob(FROM+'/m-*.bin'))]
class H(http.server.SimpleHTTPRequestHandler):
    extensions_map={**http.server.SimpleHTTPRequestHandler.extensions_map,'.js':'text/javascript'}
    def translate_path(s,p):
        p=p.split('?')[0].lstrip('/')
        if p.startswith('models-in-game/'): return f'{FROM}/{p[15:]}'
        return next((q for q in (f'{T}/{p}',f'{R}/app/static/{p}') if os.path.isfile(q)),p)
    def log_message(s,*a): pass
s=http.server.ThreadingHTTPServer(('127.0.0.1',0),H); threading.Thread(target=s.serve_forever,daemon=True).start()
o=Options(); [o.add_argument(a) for a in ['--headless=new','--use-angle=d3d11','--enable-gpu','--ignore-gpu-blocklist','--hide-scrollbars','--window-size=1700,1200']]; d=Chrome(options=o); d.set_script_timeout(100)
try:
    d.get(f'http://127.0.0.1:{s.server_port}/icon.html'); e=time.time()+30
    while d.title!='ok' and time.time()<e: time.sleep(.1)
    u=d.execute_async_script("""const done=arguments[arguments.length-1], ks=arguments[0]; (async()=>{ const S=168, C=10, c=document.createElement('canvas'), rows=Math.ceil(ks.length/C); c.width=S*C; c.height=rows*(S*2+18); const x=c.getContext('2d'); x.fillStyle='#fff'; x.fillRect(0,0,c.width,c.height); x.font='13px sans-serif'; const cv=document.querySelector('canvas'); const bad=[];
      for (let i=0;i<ks.length;i++){ const X=i%C*S, Y=Math.floor(i/C)*(S*2+18); x.fillStyle='#111'; x.fillText(ks[i],X+4,Y+13); for (const [j,a] of [[0,0],[1,Math.PI/2]]) try { await window.shot(ks[i],a,.06); x.drawImage(cv,X,Y+18+j*S,S-6,S-6); } catch(e){ bad.push(ks[i]+' '+e); } }
      return JSON.stringify([bad,c.toDataURL('image/png')]); })().then(done,e=>done('!'+e))""", names)
    if u[0]=='!': sys.exit(u[:300])
    bad,img=json.loads(u); open(OUT,'wb').write(base64.b64decode(img.split(',')[1])); print('찍음', len(names), bad)
finally: d.quit()
