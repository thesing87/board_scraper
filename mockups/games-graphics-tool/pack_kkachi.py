"""까치네 과일청 그림 묶기: 과일(빛을 빼고 동그랗게 편 무늬), 까치(날개 셋 x 표정 다섯), 풍경(네 계절 x 낮밤 x 세로·가로)
→ app/static/kkachi/*.webp 와 자리표 app/static/kkachi-atlas.js"""
import os, json, hashlib, sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage as nd
APP=os.path.abspath('../../app/static'); OUT=f'{APP}/kkachi'; C='out/up/clay/'
FRUIT=[1,1,3,1,1,1,1,21,1,1,1]; RAD=[15,20,26,32,38,45.5,53.5,62,72,83,96]
N=520; Q=N/2/1.5      # 편 그림 한 변, 그 안의 반지름
def flat(i):
    from cut import cut
    src=Image.open(f'{C}f{i}_{FRUIT[i]}.png').convert('RGB'); im=cut(src,shadow=True,**(dict(lo=5,hi=13) if i==7 else {})); a=np.asarray(im).astype(np.float32); al=a[...,3]/255; pink=np.asarray(src)[4,4][1]<100
    s=np.asarray(src).astype(np.float32); yy=np.arange(a.shape[0])[:,None]/a.shape[0]
    m=al>.5
    if pink:     # 분홍 바닥에 비친 그림자 찌꺼기
        mg=np.minimum(s[...,0],s[...,2])-s[...,1]; bad=(mg>95)&(s[...,2]>s[...,0]*.62)&(yy>.6)&(i not in(1,)); m&=~bad
    w=np.where(m.any(0))[0]; r0=int((w[-1]-w[0])*.17); k=np.hypot(*np.mgrid[-r0:r0+1,-r0:r0+1])<=r0
    p=np.pad(m,r0+2); body=nd.distance_transform_edt(nd.distance_transform_edt(p)<=r0)<=0; body=~(nd.distance_transform_edt(~(nd.distance_transform_edt(p)>r0))>r0); body=body[r0+2:-r0-2,r0+2:-r0-2]&m      # 열기: 꼭지와 잎을 뺀 몸
    ys,xs=np.where(body); cx,cy=(xs.min()+xs.max())/2,(ys.min()+ys.max())/2
    th=np.linspace(-np.pi,np.pi,720,endpoint=False); rs=np.arange(0,xs.max()-xs.min(),.5); sx,sy=cx+np.cos(th)[:,None]*rs,cy+np.sin(th)[:,None]*rs
    hit=nd.map_coordinates(body.astype(np.float32),[sy,sx],order=1)>.5; rho=np.array([rs[np.where(h)[0][-1]] for h in hit]); rho=nd.gaussian_filter1d(rho,9,mode='wrap')*.988
    g=(np.arange(N)-N/2+.5)/Q; X,Y=np.meshgrid(g,g); R=np.hypot(X,Y); T=np.arctan2(Y,X); rh=np.interp(T,np.r_[th,np.pi],np.r_[rho,rho[0]]); inside=np.clip((1-R)*Q+.5,0,1); R0=R; R1=np.where(R>1,1+(R-1)*(1.75 if i==0 else 1),R)/np.maximum(R,1e-6)
    U,V=cx+X*rh*R1,cy+Y*rh*R1; P=np.dstack([a[...,:3]*al[...,None],al*255]); o=np.dstack([nd.map_coordinates(P[...,c],[V,U],order=1) for c in range(4)]); A=o[...,3]/255; col=o[...,:3]/np.maximum(A,.02)[...,None]
    full=np.dstack([nd.map_coordinates(s[...,c],[V,U],order=1,mode='nearest') for c in range(3)])
    # 껍질: 색은 고르게 칠하고, 줄무늬·씨·그물의 자리(t)와 도드라짐(결)만 그림에서 가져옴. 빛은 게임이 얹음
    q=np.minimum(R,.93)/np.maximum(R,1e-6); u2,v2=cx+X*q*rh,cy+Y*q*rh; f=np.dstack([nd.map_coordinates(s[...,c],[v2,u2],order=1,mode='nearest') for c in range(3)]); r,g_,b=f[...,0],f[...,1],f[...,2]; lum=np.log(np.maximum(f.mean(-1),8)); st=lambda x,lo,hi:np.clip((x-lo)/(hi-lo),0,1); hp=lambda v,k:v-nd.gaussian_filter(v,Q*k)
    base,mark,m,gain={0:((236,28,44),None,0,0),1:((92,112,230),None,0,0),2:((242,46,62),(255,214,112),st(hp(g_,.07),16,40),.8),3:((255,142,26),None,0,1.1),4:((116,62,158),None,0,0),
        5:((230,40,48),(255,226,190),st(hp(b,.05),14,40),0),6:((232,180,104),(255,244,214),st(hp(b,.05),10,30),0),7:((255,176,160),None,0,0),8:((255,200,24),(255,251,238),st(b/np.maximum(r,1),.42,.72),.7),9:((168,212,140),(250,246,222),st(hp(lum,.14)+1.4*hp(r/np.maximum(g_,1),.3),-.01,.07),.9),10:((122,200,58),(20,98,52),1-st(r/np.maximum(nd.gaussian_filter(r,Q*.3),1),.45,.75),.7)}[i]
    m=np.asarray(m,np.float32)*np.ones_like(R)*(np.where(R<.92,1,0) if i in(2,5,6) else 1)
    if i in(2,8,9,10): m=nd.gaussian_filter(m,1.1)
    kk=Q*(.02 if i==3 else .09); cl=lambda w:nd.gaussian_filter(lum*w,kk)/np.maximum(nd.gaussian_filter(w,kk),1e-3); rel=(lum-cl(1-m+1e-3))*(1-m)+(lum-cl(m+1e-3))*m if gain else 0*lum
    new=np.array(base,np.float32)*(1-m[...,None])+(np.array(mark,np.float32)*m[...,None] if mark else 0)
    if i==7:     # 복숭아: 위는 분홍, 아래는 크림색, 발그레한 볼
        k=st(Y,-.35,.85)[...,None]; k=k*k*(3-2*k); new=np.array([255,158,150])*(1-k)+np.array([255,216,164])*k
        for sx in(-.62,.62): h=np.exp(-((X-sx)**2+(Y-.05)**2)/.09)[...,None]*.6; new=new*(1-h)+np.array([255,112,122])*h
    new=new*np.exp(np.clip(rel*gain,-.45,.3))[...,None]
    # 꼭지와 잎은 그림 그대로
    leaf=((full[...,1]>full[...,0]*1.08)&(full[...,1]>full[...,2]*1.08)&(Y<-.4)).astype(np.float32) if i in(0,2,3,5,7) else np.zeros_like(R)
    if i==7: leaf*=(Y<-.8)
    leaf=nd.gaussian_filter(leaf,1.); rx,ry={1:(.36,.2),2:(.1,.1),8:(.2,.13),9:(.2,.13),10:(.2,.13),7:(.13,.12)}.get(i,(.17,.17)); knob=1-st(np.hypot(X/rx,(Y+.97)/ry),.7,1.15); k=np.maximum(leaf,knob)[...,None]
    rgb=new*(1-k)+full*k; out=(R>1.0); rgb=np.where(out[...,None],col,rgb); lo_,hi_={0:(-.3,.6),1:(-.45,.45),2:(-.75,.75),3:(-.8,.8),5:(-.2,1.2),7:(-1.2,1.2)}.get(i,(-.2,.45)); ok=(X>lo_)&(X<hi_)&(Y<-.6)&(R>.97)&((R>1.035)|(leaf>.4)|(np.abs(X)<.12)); alpha=np.maximum(inside,nd.gaussian_filter(np.where(ok,1.,0.),.8)*A); e=np.clip((R-.985)/.02,0,1)[...,None]*np.where(alpha>inside+.02,1,0)[...,None]; rgb=rgb*(1-e)+col*e
    return Image.fromarray(np.dstack([rgb.clip(0,255),alpha*255]).astype(np.uint8),'RGBA')
def birds():
    from cut import cut
    G=lambda n:np.asarray(cut(Image.open(f'{C}{n}.png'),shadow=True)).astype(np.float32); n0=G('bird_4'); S=n0.shape[0]; u=S/306
    def pre(a): b=a.copy(); b[...,:3]*=b[...,3:]/255; return b
    def soft(box,f): m=Image.new('L',(S,S)); ImageDraw.Draw(m).rectangle([v*u for v in box],fill=255); return np.asarray(m.filter(ImageFilter.GaussianBlur(f))).astype(np.float32)[...,None]/255
    def mix(a,b,m): return a*(1-m)+b*m
    up=pre(n0); legs=soft((0,226,306,306),3); mid=mix(pre(G('mag_mid_3')),up,soft((0,218,306,306),3)); down=pre(G('mag_down_1'))
    joy2=pre(G('mag_joy_2')); head=np.maximum(soft((172,0,306,138),2.2),soft((228,0,306,172),2.2)); eye=np.zeros((S,S),np.float32); yy,xx=np.mgrid[0:S,0:S]; eye=np.clip((21*u-np.hypot(xx-222*u,yy-100*u))/(4*u),0,1)[...,None]
    def arc(a,way):      # 감은 눈
        im=Image.new('L',(S*2,S*2)); x,y,r=221*u*2,(103 if way else 95)*u*2,11*u*2; ImageDraw.Draw(im).arc([x-r,y-r,x+r,y+r],*((200,340) if way else (20,160)),fill=255,width=int(4.2*u*2)); m=np.asarray(im.resize((S,S),Image.LANCZOS)).astype(np.float32)[...,None]/255; return a*(1-m)+np.array([255,255,255,255.])*m
    H=dict(calm=up,blink=arc(mix(up,joy2,eye),0),glad=arc(mix(up,joy2,eye),1),sing=arc(joy2,1),scare=pre(G('mag_scare_1'))); blue=lambda w:np.clip((w[...,2]-w[...,0]-26)/18,0,1)[...,None]; cells=[[mix(w,h,head*(1-nd.binary_dilation(blue(w)[...,0]>.3,iterations=3)[...,None])) if k!='calm' or w is not up else w for k,h in H.items()] for w in (up,mid,down)]
    al=np.max([c[...,3] for r in cells for c in r],0)>30; ys,xs=np.where(al); b=(xs.min()-2,ys.min()-2,xs.max()+3,ys.max()+3); foot=(np.where((up[int(236*u):,:,3]>120).any(0))[0]).mean()
    def im(c): c=c.copy(); c[...,:3]=np.where(c[...,3:]>0,c[...,:3]/np.maximum(c[...,3:]/255,1e-3),0); g=c.copy(); mx=np.maximum(c[...,0],c[...,2]); g[...,1]=np.minimum(c[...,1],mx); return Image.fromarray(g.clip(0,255).astype(np.uint8),'RGBA').crop(b)
    return [[im(c) for c in r] for r in cells],(foot-b[0])/(b[2]-b[0])
if __name__=='__main__':
    os.makedirs(OUT,exist_ok=True); from pack_seogo import pack
    with ProcessPoolExecutor(6) as ex: F=list(ex.map(flat,range(11)))
    L=[]
    for i,f in enumerate(F):
        k=max(62,RAD[i]*2.5)/Q; c=(N/2-1.05*Q,N/2-1.5*Q,N/2+1.05*Q,N/2+1.05*Q); L.append(('f',i,f.crop([round(v) for v in c]).resize((round(2.1*Q*k),round(2.55*Q*k)),Image.LANCZOS)))
    B,foot=birds(); bw=330; bh=round(B[0][0].height*bw/B[0][0].width); L+=[('b',w*5+h,B[w][h].resize((bw,bh),Image.LANCZOS)) for w in range(3) for h in range(5)]
    M,at=pack(L); M.save(f'{OUT}/sheet.webp',quality=88,method=6,alpha_quality=92); print('묶음',M.size,os.path.getsize(f'{OUT}/sheet.webp')//1024,'KB')
    pick=json.load(open('kkachi_scene.json')); files=['sheet']
    for n,f in pick.items():
        if os.path.exists(f'{C}{f}.png'): Image.open(f'{C}{f}.png').convert('RGB').save(f'{OUT}/{n}.webp',quality=80,method=6); files.append(n)
        else: print('없음',f)
    v=hashlib.sha1(b''.join(open(f'{OUT}/{n}.webp','rb').read() for n in files)).hexdigest()[:8]
    J=lambda p:'['+', '.join(str(list(at[p])) for p in p)+']'
    open(f'{APP}/kkachi-atlas.js','w',encoding='utf-8',newline='\n').write(f"""// 까치네 과일청: 그림 자리표. 묶는 도구(mockups/games-graphics-tool/pack_kkachi.py)가 새로 씀
'use strict';

const ART_V = '{v}';     // 그림이 바뀌면 달라지는 판 번호 (오래 보관한 옛 그림을 쓰지 않게)
/* kkachi/sheet.webp 안의 자리 [x, y, 너비, 높이] */
const SKINS = {J([('f',i) for i in range(11)])};     // 과일. 반지름 100일 때 (-105, -150)에서 (105, 105)까지
const BIRDS = {J([('b',i) for i in range(15)])};     // 까치. 날개(위·가운데·아래)마다 표정 다섯(보통·깜빡·기쁨·노래·놀람)
const BIRD_FOOT = {foot:.3f}, BIRD_TALL = {bh/bw:.3f};     // 발의 가로 자리, 너비에 견준 높이
""")
    print(v,sum(os.path.getsize(f'{OUT}/{n}') for n in os.listdir(OUT))//1024,'KB')
