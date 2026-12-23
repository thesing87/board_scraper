"""시안 그림 배경 지우기 → out/upcut/그림체/이름.webp, 과일은 몸 동그라미 자리(가운데·반지름)도 잼"""
import sys, os, json
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from PIL import Image
K='hero worm bat ink crane mimic scribe ember ghost golem bird rug'.split()+[f'f{i}' for i in range(11)]
def spill(im,s,k):      # 배경색이 비쳐 물든 것 빼기
    a=np.asarray(im).astype(np.float32).copy(); r,g,b=a[...,0],a[...,1],a[...,2]
    if k=='crane': a[...,1]=np.minimum(g,np.maximum(r,b)*.5+np.minimum(r,b)*.5+4)
    if k in('ghost','worm','golem') and s!='toon':
        m=np.clip(np.minimum(r,b)-g,0,255)*(1. if k!='golem' else .6); a[...,0]=r-m*.9; a[...,2]=b-m*(.5 if k=='ghost' else .9)
    if k[0]=='f' and k not in('f4','f7'):      # 분홍 바닥 그림자 찌꺼기
        h=(np.minimum(r,b)-g>70)&(b>r*.55)&(np.arange(a.shape[0])[:,None]>a.shape[0]*.6)
        if k!='f1': a[...,3]=np.where(h,0,a[...,3])
    return Image.fromarray(a.clip(0,255).astype(np.uint8),'RGBA')
def do(a):
    from cut import cut, trim
    s,k,n=a; f=f'out/up/{s}/{k}_{n}.png'
    if not os.path.exists(f): return None
    im=trim(cut(Image.open(f),shadow=s!='toon' or k[0]!='f'),2); im=spill(im,s,k); al=np.asarray(im)[...,3]>120; box=None
    if k[0]=='f':
        wd=al.sum(1); r=wd.max()/2; row=int(np.median(np.where(wd>=wd.max()*.995)[0])); xs=np.where(al[row])[0]; box=[float(xs.mean())/im.width,min(row,im.height-r)/im.height,float(r)/im.width]
    m=440 if k in('golem','hero','bird','rug') or k[0]=='f' else 330; im.thumbnail((m,m),Image.LANCZOS); os.makedirs(f'out/upcut/{s}',exist_ok=True); im.save(f'out/upcut/{s}/{k}.webp',quality=90)
    return s,k,box,im.size
if __name__=='__main__':
    picks=json.load(open('up_pick.json')) if os.path.exists('up_pick.json') else {}
    L=[(s,k,picks.get(f'{s}/{k}',1)) for s in sys.argv[1:] for k in K]
    B=json.load(open('out/upcut/box.json')) if os.path.exists('out/upcut/box.json') else {}
    with ProcessPoolExecutor(6) as ex:
        for r in ex.map(do,L):
            if r: B[f'{r[0]}/{r[1]}']=dict(box=r[2],size=r[3])
    json.dump(B,open('out/upcut/box.json','w'))
    for s in sys.argv[1:]:
        W=Image.new('RGB',(8*170,3*170),(120,130,150))
        for i,k in enumerate(K):
            p=f'out/upcut/{s}/{k}.webp'
            if os.path.exists(p): im=Image.open(p); im.thumbnail((164,164)); W.paste(im,(i%8*170+3,i//8*170+3),im)
        W.save(f'see_upcut_{s}.jpg',quality=88)
        for k in ('floor','library','winter','desk','b_sudoku','b_seogo','b_kkachi'):
            p=f'out/up/{s}/{k}_{picks.get(f"{s}/{k}",1)}.png'
            if os.path.exists(p): Image.open(p).convert('RGB').save(f'out/upcut/{s}/{k}.webp',quality=88)
