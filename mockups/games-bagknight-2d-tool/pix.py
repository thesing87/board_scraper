"""점 그림으로: 정해진 키로 줄이고, 색을 한 벌(공통 색표)로 맞추고, 바깥에 한 점 테두리"""
import numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage as nd
from cut import lab
def shrink(im,k):      # 투명을 셈에 넣은 평균 줄이기
    a=np.asarray(im).astype(np.float32); al=a[...,3:]/255; w,h=max(1,round(im.width*k)),max(1,round(im.height*k)); p=lambda x:np.asarray(Image.fromarray(x,'F').resize((w,h),Image.BOX)); A=p(al[...,0]); C=np.stack([p(a[...,i]*al[...,0]) for i in range(3)],-1)/np.maximum(A[...,None],1e-4); return C,A
def palette(ims,n=28):
    px=np.concatenate([c[a>.6] for c,a in ims]); rng=np.random.default_rng(1); px=px[rng.choice(len(px),min(len(px),40000),replace=False)]; L=lab(px[None])[0]; q=Image.fromarray(px[None].astype(np.uint8),'RGB').quantize(n,Image.MEDIANCUT); C=np.array(q.getpalette()[:n*3],np.float32).reshape(-1,3)
    for _ in range(14):
        d=((L[:,None]-lab(C[None])[0][None])**2).sum(-1); i=d.argmin(1); C=np.stack([px[i==j].mean(0) if (i==j).any() else C[j] for j in range(len(C))])
    return C
def pixel(c,a,P,ink=(24,14,26),sharp=.5,line=False):
    if sharp: b=np.stack([nd.gaussian_filter(c[...,i],1) for i in range(3)],-1); c=np.clip(c+(c-b)*sharp,0,255)
    d=((lab(c)[...,None,:]-lab(P[None])[0])**2).sum(-1); q=P[d.argmin(-1)]; on=a>.5; on=np.pad(on,1); q=np.pad(q,((1,1),(1,1),(0,0))); e=nd.binary_dilation(on)&~on&line; out=np.zeros((*on.shape,4),np.uint8); out[on,:3]=q[on]; out[on,3]=255; out[e]=[*ink,255]; return Image.fromarray(out,'RGBA')
