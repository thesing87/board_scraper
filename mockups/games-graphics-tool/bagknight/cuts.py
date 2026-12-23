"""raw/*.jpg 배경 지우기 -> cut/*.png. 배경색을 자리마다 따로 어림해(고르지 않은 초록·분홍) 바깥에서 이어진 곳과 갇힌 구멍만 지움"""
import os, sys, glob
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from cut import lab
from jobs import JOB
LOOSE={'shroom2','bat2','cluster','imp2','bones2','boy-down','helm-down','girl-down','dragonf','i-frost','i-spear','brazier','torch','door_ember2'}
def blur(a,s):      # 빠른 흐림(1/4 크기에서)
    return np.dstack([nd.zoom(nd.gaussian_filter(a[::4,::4,c],s/4),4,order=1)[:a.shape[0],:a.shape[1]] for c in range(a.shape[2])])
PLAIN={'king','kingm','kingj','slime'}      # 배경과 비슷한 색(망토·혀)이 들어 있어 바깥에서 이어진 곳만 지움
def cut(im,lo=9,hi=24,hole=40,keep=.0006,plain=False):
    a=np.asarray(im.convert('RGB')).astype(np.float32); h,w=a.shape[:2]; h4,w4=h//4*4,w//4*4; a=a[:h4,:w4]; h,w=h4,w4
    e=np.concatenate([a[:6].reshape(-1,3),a[-6:].reshape(-1,3),a[:,:6].reshape(-1,3),a[:,-6:].reshape(-1,3)]); B=np.broadcast_to(np.median(e,0),a.shape).copy(); L=lab(a); green=e.mean(0)[1]>e.mean(0)[0]
    sat=(a[...,1]-np.maximum(a[...,0],a[...,2])) if green else (np.minimum(a[...,0],a[...,2]*1.6)-a[...,1])
    for it in range(4):
        LB=lab(B); D=L-LB; d=np.sqrt((D**2).sum(-1))
        cb=np.hypot(LB[...,1],LB[...,2]); k=np.clip(L[...,0]/np.maximum(LB[...,0],1),0,1.25); dc=np.hypot(L[...,1]-LB[...,1]*k,L[...,2]-LB[...,2]*k); sh=(k>.5)&(dc<12)&(sat>22)&(not plain); d=np.where(sh,np.minimum(d,dc*.7),d)      # 바닥 그림자·밝은 번짐
        bg=(d<(hi if it==3 else 18))&(sat>12); lb,n=nd.label(bg); edge=np.unique(np.concatenate([lb[0],lb[-1],lb[:,0],lb[:,-1]])); out=np.isin(lb,edge[edge>0])
        if plain: l2,n2=nd.label((d<13)&(sat>12)); s2=nd.sum((d<lo),l2,np.arange(n2+1)); out|=np.isin(l2,np.where(s2>hole)[0])&(l2>0)
        else: core=(d<lo)&(sat>25); sz=nd.sum(core,lb,np.arange(n+1)); out|=np.isin(lb,np.where(sz>hole)[0])&bg
        if it==3: break
        m=nd.binary_erosion(out,iterations=3)[...,None].astype(np.float32); W=blur(m,36); B=np.where(W>.02,blur(a*m,36)/np.maximum(W,.02),B)
    near=nd.binary_dilation(out,iterations=2); al=np.where(near,np.clip((d-lo)/(hi*1.6-lo),0,1),1.); al[out&(d<lo)]=0
    lb,n=nd.label(al>.5); sz=nd.sum(al>.5,lb,np.arange(n+1)); good=np.where(sz>keep*h*w)[0]; al=al*nd.binary_dilation(np.isin(lb,good[good>0]),iterations=2)
    f=np.clip((a-(1-al[...,None])*B)/np.maximum(al[...,None],.12),0,255)
    solid=nd.binary_erosion(al>.97,iterations=1); ix=nd.distance_transform_edt(~solid,return_distances=False,return_indices=True); ring=(al>0)&~solid; f[ring]=a[tuple(ix[:,ring])]*.75+f[ring]*.25
    # 테두리에 묻은 배경색 걷기: 바깥에서 3칸 안쪽까지만
    rim=nd.binary_dilation(al<.5,iterations=3)&(al>0); r,g,b=f[...,0].copy(),f[...,1].copy(),f[...,2].copy()
    if green: f[...,1]=np.where(rim&(g>np.maximum(r,b)),np.maximum(r,b),g)
    else: x=np.clip(np.minimum(r,b)-g,0,255); f[...,0]=np.where(rim,r-x*.85,r); f[...,2]=np.where(rim,b-x*.5,b)
    return Image.fromarray(np.dstack([f.clip(0,255),al*255]).astype(np.uint8),'RGBA')
def do(k):
    im=Image.open(f'raw/{k}.jpg').convert('RGB'); c=cut(im,keep=.00006 if k in LOOSE else .0012,plain=k in PLAIN); c.save(f'cut/{k}.png'); return k
NO=lambda k:k[:2] in('t-','m-') or k in('icon','card','card2','bag-p','bag-l')
if __name__=='__main__':
    ks=sys.argv[1:] or [k for k in JOB if not NO(k)]
    with ProcessPoolExecutor(4) as ex: print(len(list(ex.map(do,ks))))
