"""까치 자세마다 머리와 발이 어디로 옮겨졌는지 재기 (b-up을 기준으로)"""
import numpy as np
from PIL import Image
g=lambda k: np.asarray(Image.open(f'raw/{k}.jpg').convert('L')).astype(np.float32)
u=g('b-up')
def find(k,box,rng=60):
    x0,y0,x1,y1=box; t=u[y0:y1:2,x0:x1:2]; im=g(k); best=(1e9,)
    for step,c in ((4,(0,0)),(1,None)):
        c=c or best[1:]; r=rng if step==4 else 5
        for dy in range(c[1]-r,c[1]+r+1,step):
            for dx in range(c[0]-r,c[0]+r+1,step):
                if y0+dy<0 or x0+dx<0: continue
                q=im[y0+dy:y1+dy:2,x0+dx:x1+dx:2]
                if q.shape!=t.shape: continue
                e=np.abs(q-t).mean()
                if e<best[0]: best=(e,dx,dy)
    return best
for k in ['b-mid','b-down','b-blink','b-joy','b-sing','b-scare']: print(k,'머리',find(k,(480,225,600,345)),'발',find(k,(405,560,520,635)),'목도리',find(k,(540,380,630,480)))
print('--- 크기까지')
def best_scale(k,box,scales):
    im0=Image.open(f'raw/{k}.jpg').convert('L'); out=[]
    global g
    keep=g
    for s in scales:
        n=round(768*s); a=np.asarray(im0.resize((n,n),Image.LANCZOS)).astype(np.float32); g=lambda _:a; out.append((*find(k,box,64),round(float(s),3)))
    g=keep; return min(out)
if __name__=='__main__':
    from multiprocessing import Pool
    J=[(k,b,np.arange(.88,1.13,.02)) for k in ['b-mid','b-down'] for b in [(440,225,680,360),(405,540,520,635),(400,310,630,480)]]
    with Pool(3) as p: R=p.starmap(best_scale,J)
    for j,r in zip(J,R): print(j[0],j[1],[round(float(v),2) for v in r])
