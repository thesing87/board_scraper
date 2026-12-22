"""주문하고 다 될 때까지 기다린 뒤 한 장으로 모아 봄: from order import *; go('이름',[...])"""
import json, os, time, pathlib, sys
from PIL import Image, ImageDraw
os.chdir(pathlib.Path(__file__).parent)
def go(name,jobs,cols=4,size=420,limit=560):
    for e in ('done','err'):
        if os.path.exists(f'jobs/{name}.{e}'): os.remove(f'jobs/{name}.{e}')
    json.dump(jobs,open(f'jobs/{name}.tmp','w',encoding='utf-8'),ensure_ascii=False); os.replace(f'jobs/{name}.tmp',f'jobs/{name}.json'); t=time.time()
    while not os.path.exists(f'jobs/{name}.done'):
        if os.path.exists(f'jobs/{name}.err'): print(open(f'jobs/{name}.err',encoding='utf-8').read()[-1500:]); sys.exit(1)
        if time.time()-t>limit: print('시간 넘음'); sys.exit(1)
        time.sleep(.3)
    print(len(jobs),'장',round(time.time()-t),'초'); see([j['out'] for j in jobs],name,cols,size)
def see(names,out,cols=4,size=420):
    n=len(names); W=Image.new('RGB',(cols*size,((n+cols-1)//cols)*(size+16)),'#fff'); d=ImageDraw.Draw(W)
    for i,k in enumerate(names):
        p=k if os.path.exists(k) else f'out/{k}.png'; im=Image.open(p)
        if im.mode=='RGBA': b=Image.new('RGBA',im.size,'#7a8f7c'); b.alpha_composite(im); im=b
        im=im.convert('RGB'); im.thumbnail((size-4,size)); x,y=i%cols*size,i//cols*(size+16); W.paste(im,(x,y)); d.text((x+4,y+size+1),k,fill='#000')
    W.save(f'see_{out}.jpg',quality=88)
