"""제목 글씨(로컬 AI 그림 206번)의 초록 배경을 지워 logo.webp로"""
import os, sys, glob
import numpy as np
from PIL import Image
from scipy import ndimage as nd
S=os.path.dirname(os.path.abspath(__file__)); RAW=f'{S}/raw/logo.jpg'
a=np.asarray(Image.open(RAW).convert('RGB')).astype(np.float32); r,g,b=a[...,0],a[...,1],a[...,2]
k=g-np.maximum(r,b)      # 초록이 얼마나 섞였나 (테두리는 짙은 남보라라 뚜렷이 갈림)
fg=k<34; lb,n=nd.label(fg); size=nd.sum(fg,lb,range(1,n+1)); fg=np.isin(lb,[i+1 for i,s in enumerate(size) if s>2000])      # 글자 덩어리만, 바깥 얼룩은 버림
hole,m=nd.label(~fg); hs=nd.sum(~fg,hole,range(1,m+1)); fg|=np.isin(hole,[i+1 for i,s in enumerate(hs) if s<40])
band=nd.binary_dilation(~fg,iterations=5); rgb=a.copy(); green=band&(g>np.minimum(r,b)+2)&(r<120); rgb[green]=[36,18,66]; Z=1.5      # 테두리에 밴 초록을 테두리 색으로
H,W0=fg.shape; size2=(round(W0*Z),round(H*Z)); soft=nd.gaussian_filter(fg.astype(np.float32),1.7); soft=np.asarray(Image.fromarray(soft).resize(size2,Image.BICUBIC)); al=np.clip((soft-.72)/.2,0,1)      # 매끈하게, 1~2화소 안쪽으로
im=Image.fromarray(rgb.clip(0,255).astype(np.uint8)).resize(size2,Image.LANCZOS); im.putalpha(Image.fromarray((al*255).astype(np.uint8))); im=im.crop(im.getchannel('A').point(lambda v:255 if v>20 else 0).getbbox())
im.save(f'{S}/packed/logo.webp',quality=90,method=6,alpha_quality=95)
W=Image.new('RGB',(im.width,im.height*2)); [(W.paste(c,(0,i*im.height,im.width,(i+1)*im.height)),W.paste(im,(0,i*im.height),im)) for i,c in enumerate(('#2a1a3e','#e8e0f0'))]; W.save(f'{S}/see.png'); print(im.size,os.path.getsize(f'{S}/packed/logo.webp')//1024,'KB','글자 덩어리',int(sum(s>2000 for s in size)))
