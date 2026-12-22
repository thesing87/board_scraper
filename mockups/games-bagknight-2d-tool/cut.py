"""단색 배경을 지우고 가장자리 물듦을 걷어냄: cut(그림) -> RGBA. 바깥과 이어진 배경만 지우고, 안쪽에 갇힌 구멍은 배경색과 아주 가까울 때만"""
import numpy as np
from PIL import Image
from scipy import ndimage as nd
def lab(a):
    a=a.astype(np.float32)/255; a=np.where(a>.04045,((a+.055)/1.055)**2.4,a/12.92); M=np.array([[.4124,.3576,.1805],[.2126,.7152,.0722],[.0193,.1192,.9505]],np.float32); x=a@M.T/np.array([.9505,1,1.089],np.float32); f=np.where(x>.008856,np.cbrt(x),7.787*x+16/116); return np.stack([116*f[...,1]-16,500*(f[...,0]-f[...,1]),200*(f[...,1]-f[...,2])],-1)
def cut(im,lo=9,hi=26,hole=60,keep=.004,shadow=True):
    a=np.asarray(im.convert('RGB')); h,w=a.shape[:2]; e=np.concatenate([a[:6].reshape(-1,3),a[-6:].reshape(-1,3),a[:,:6].reshape(-1,3),a[:,-6:].reshape(-1,3)]); B=np.median(e,0); L=lab(a); LB=lab(B[None,None])[0,0]; D=L-LB
    d=np.sqrt((D**2).sum(-1))
    if shadow: # 바닥 그림자: 색은 같고 어둡기만 한 곳도 배경으로
        c=np.hypot(D[...,1],D[...,2]); cb=np.hypot(LB[1],LB[2]); k=np.clip(L[...,0]/max(LB[0],1),0,1); dc=np.hypot(L[...,1]-LB[1]*k,L[...,2]-LB[2]*k); sh=(cb>25)&(k>.45)&(k<1)&(dc<14); d=np.where(sh,np.minimum(d,dc*.6),d)
    bg=d<hi; lb,n=nd.label(bg); edge=np.unique(np.concatenate([lb[0],lb[-1],lb[:,0],lb[:,-1]])); out=np.isin(lb,edge[edge>0]); core=d<lo
    sz=nd.sum(core,lb,np.arange(n+1)); out|=np.isin(lb,np.where(sz>hole)[0])&bg
    near=nd.binary_dilation(out,iterations=2); al=np.where(near,np.clip((d-lo)/(hi*1.6-lo),0,1),1.); al[out&(d<lo)]=0
    f=np.clip((a-(1-al[...,None])*B)/np.maximum(al[...,None],.12),0,255)
    lb,n=nd.label(al>.5); sz=nd.sum(al>.5,lb,np.arange(n+1)); good=np.where(sz>keep*h*w)[0]; m=nd.binary_dilation(np.isin(lb,good[good>0]),iterations=2); al=al*m
    # 가장자리 색은 안쪽에서 끌어옴
    solid=al>.97; ix=nd.distance_transform_edt(~solid,return_distances=False,return_indices=True); near=(al>0)&~solid; f[near]=a[tuple(ix[:,near])]*.6+f[near]*.4
    return Image.fromarray(np.dstack([f,al*255]).astype(np.uint8),'RGBA')
def trim(im,pad=4):
    b=im.getchannel('A').point(lambda v:255 if v>24 else 0).getbbox(); return im.crop((max(0,b[0]-pad),max(0,b[1]-pad),min(im.width,b[2]+pad),min(im.height,b[3]+pad)))
