"""서고의 밤 그림 묶기: 고른 그림의 배경을 지우고 → app/static/seogo/*.webp 와 자리표 app/static/seogo-art.js"""
import os, sys, json, hashlib
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from PIL import Image
APP=os.path.abspath('../../app/static'); OUT=f'{APP}/seogo'; T='out/up/toon/'
PICK=json.load(open('seogo_pick.json',encoding='utf-8'))
# 이름: [칸 너비, 칸 높이, 장면들] — 그림은 이 칸에 맞춰 들어감. 장면이 '이름~휨'이면 같은 그림을 휘거나 눌러 씀
MOB=dict(hero=[66,80],worm=[56,42],bat=[66,42],ink=[44,54],crane=[66,56],mimic=[56,52],scribe=[80,74],ember=[46,58],ghost=[56,58],golem=[112,108],queen=[190,172],candle=[176,214],boss=[164,206],cat=[62,50],tiger=[108,84])
FOOT={'hero','worm','ink','mimic','golem','queen','candle','boss','cat','tiger'}; COLD={'cat','tiger'}
ITEM=dict(quill=[48,20],drop=[30,16],book=[34,36],tomeE=[38,42],plane=[46,32],stampF=[80,92],paperDragon=[84,64],paperBody=[34,34],blot=[22,22],gem1=[15,24],gem2=[20,25],gem3=[26,33],tea=[38,36],eraser=[40,34],magnet=[36,36],chest=[56,46],coffee=[42,42],mark=[34,44],glass=[42,42],shoes=[46,34],coat=[42,42],clip=[36,42],lampI=[40,46],penE=[46,46],moonE=[44,44],sealE=[46,48],pressE=[46,46],pot=[36,42],ruler=[88,22],leg=[120,22],mail=[50,34],parcel=[54,44],fire=[30,32],sand=[36,46],pencil=[58,18],wax=[42,42],milk=[34,48],coin=[24,24],bag=[44,46],swampE=[50,44],compassE=[46,50],key=[25,25],sealF=[114,120])
BIG={'queen':2.3,'candle':2.3,'boss':2.3,'golem':2.5,'rug':2.4,'tiger':2.6,'sealF':2.2,'stampF':2.4,'leg':2.2}; DENS=3.2
def bend(im,how):
    a=np.asarray(im).astype(np.float32); h,w=a.shape[:2]; yy,xx=np.mgrid[0:h,0:w].astype(np.float32); t=yy/h; p=a[...,3:]/255; a[...,:3]*=p
    if how=='sway': xx=xx-w*.05*np.sin((t-.45)*5)*np.clip(t-.45,0,1)*2
    elif how=='squash': xx=(xx-w/2)/1.05+w/2; yy=h-(h-yy)/.94
    elif how=='flick': xx=xx+w*.05*np.clip(.55-t,0,1)*2*np.sin(t*7+1)
    from scipy.ndimage import map_coordinates as mc
    o=np.dstack([mc(a[...,c],[yy,xx],order=1,mode='constant') for c in range(4)]); q=np.maximum(o[...,3:]/255,1e-3); o[...,:3]=np.where(o[...,3:]>0,o[...,:3]/q,0)
    return Image.fromarray(o.clip(0,255).astype(np.uint8),'RGBA')
def one(f):
    from cut import cut
    c='out/cut3/'+f.replace('/','_')+'.png'
    if not os.path.exists(c) or os.path.getmtime(c)<os.path.getmtime(T+f+'.png'): os.makedirs('out/cut3',exist_ok=True); clean(cut(Image.open(T+f+'.png'),shadow=not f.startswith(('i_swampE','i_blot')),hole=1e9 if f.startswith(('worm','queen')) else 60),f).save(c)
    return c
def clean(im,f):      # 배경색이 물든 것과 남은 바닥 그림자 걷어내기
    a=np.asarray(im).astype(np.float32).copy(); r,g,b,al=[a[...,i].copy() for i in range(4)]; src=np.asarray(Image.open(T+f+'.png').convert('RGB'))[4,4]; low=np.arange(a.shape[0])[:,None]/a.shape[0]
    if src[1]>src[0]: a[...,1]=np.where((g>np.maximum(r,b))&(g-np.maximum(r,b)<90)|(al<250),np.minimum(g,np.maximum(r,b)),g)
    mag=np.minimum(r,b)-g>38
    if f.startswith(('i_lampI','i_shoes','i_drop','i_coffee','i_pot','i_parcel','i_coin','i_gem1','i_milk','i_tomeE','i_quill','i_pressE')): a[...,3]=np.where(mag,0,al)
    if f.startswith(('worm','queen','golem','cat','tiger','scribe')): a[...,3]=np.where(mag&(low>.7)&(b>r*.55),0,al)
    return Image.fromarray(a.clip(0,255).astype(np.uint8),'RGBA')
def stride(top,legs):      # 걷는 장면: 등불을 든 윗몸은 그대로 두고 다리만 바꿈
    a,b=np.asarray(top),np.asarray(legs); al=a[...,3]>120; ys=np.where(al.any(1))[0]; y=int(ys[0]+(ys[-1]-ys[0])*.868); o=b.copy(); o[:y]=0; k=max(4,(ys[-1]-ys[0])//110); up=np.roll(a,-k,0); up[y:]=0; g=Image.fromarray(o,'RGBA'); g.alpha_composite(Image.fromarray(up,'RGBA')); return g
def box(ims):
    b=[i.getchannel('A').point(lambda v:255 if v>24 else 0).getbbox() for i in ims]; return min(x[0] for x in b),min(x[1] for x in b),max(x[2] for x in b),max(x[3] for x in b)
def cells():
    S={}
    for k,(w,h) in {**MOB,**ITEM,'rug':[290,205]}.items(): S[k]=(w,h,PICK[k] if isinstance(PICK[k],list) else [PICK[k]])
    files=sorted({f.split('~')[0] for v in S.values() for f in v[2]}); 
    with ProcessPoolExecutor(6) as ex: C=dict(zip(files,ex.map(one,files)))
    A,L={}, []
    for k,(w,h,fs) in S.items():
        ims=[]
        for f in fs:
            n,_,how=f.partition('~'); im=Image.open(C[n]).convert('RGBA'); 
            if k=='rug' and im.height>im.width: im=im.rotate(90,expand=True)
            if k=='hero' and n!='hero_1': im=stride(Image.open(C['hero_1']).convert('RGBA'),im)
            if how: q=max(im.size)//10; g=Image.new('RGBA',(im.width+2*q,im.height+2*q)); g.paste(im,(q,q)); x=box([g]); q2=q//2; x=(x[0]-q2,x[1]-q2,x[2]+q2,x[3]); m=g.crop(x); g2=Image.new('RGBA',g.size); g2.paste(bend(m,how),x[:2]); im=g2; ims=[(lambda e:(e.paste(i,(q,q)),e)[1])(Image.new('RGBA',g.size)) if i.size!=g.size else i for i in ims]
            ims.append(im)
        if k in PICK.get('solo',[]): ims=[i.crop(box([i])) for i in ims]; W,H=max(i.width for i in ims),max(i.height for i in ims); ims=[(lambda g,i:(g.paste(i,((W-i.width)//2,H-i.height)),g)[1])(Image.new('RGBA',(W,H)),i) for i in ims]
        else: b=box(ims); ims=[i.crop(b) for i in ims]
        z=min(w/ims[0].width,h/ims[0].height); gw,gh=round(ims[0].width*z,1),round(ims[0].height*z,1); d=BIG.get(k,DENS)
        e=dict(w=gw,h=gh,at=[None]*len(ims))
        if k in FOOT: e['foot']=round(gh/2-gw*.05,1); e['wide']=gw
        if k in MOB and k not in COLD: e['hot']=.5 if k in('golem','queen','candle','boss') else .86
        A[k]=e
        for n,i in enumerate(ims): L.append((k,n,i.resize((max(1,round(gw*d)),max(1,round(gh*d))),Image.LANCZOS)))
    return A,L
def pack(L,W=2048,p=3):
    x=y=r=0; at={}
    for k,n,i in sorted(L,key=lambda v:-v[2].height):
        if x+i.width+p>W: x=0; y+=r+p; r=0
        at[k,n]=(x,y,i.width,i.height); x+=i.width+p; r=max(r,i.height)
    M=Image.new('RGBA',(W,y+r)); [M.paste(i,at[k,n][:2]) for k,n,i in L]; return M,at
if __name__=='__main__':
    os.makedirs(OUT,exist_ok=True); A,L=cells(); M,at=pack(L)
    for (k,n),v in at.items(): A[k]['at'][n]=list(v)
    M.save(f'{OUT}/sheet.webp',quality=88,method=6,alpha_quality=92); print('묶음',M.size,os.path.getsize(f'{OUT}/sheet.webp')//1024,'KB')
    # 마룻바닥: 네 가장자리를 섞어 이어지게, 조금 어둡게
    f=Image.open(T+PICK['floor']+'.png').convert('RGB'); a=np.asarray(f).astype(np.float32); n=a.shape[0]; m=n//8
    def seam(a):
        w=np.linspace(0,1,m)[:,None,None]; head=a[:m]*w+a[-m:]*(1-w); return np.concatenate([head,a[m:-m]])
    a=seam(a); a=seam(a.transpose(1,0,2)).transpose(1,0,2); a=a*(1-.28)+np.array([22,10,32])*.28
    Image.fromarray(a.clip(0,255).astype(np.uint8)).resize((640,640),Image.LANCZOS).save(f'{OUT}/floor.webp',quality=82,method=6)
    for n,f,s in (('hall',PICK['hall'],(864,1504)),('hall-w',PICK['hall_w'],(1600,914))): i=Image.open(T+f+'.png').convert('RGB'); i.thumbnail(s,Image.LANCZOS); i.save(f'{OUT}/{n}.webp',quality=80,method=6)
    # 처음 화면의 주인공과 적들
    G=Image.new('RGBA',(1100,620)); 
    for k,x,y,h,flip in PICK['cast']:
        i=Image.open(one(PICK[k][0].split('~')[0])).convert('RGBA'); i=i.crop(box([i])); i=i.resize((round(i.width*h/i.height),h),Image.LANCZOS); i=i.transpose(0) if flip else i; G.alpha_composite(i,(max(0,x-i.width//2),max(0,y-h)))
    G=G.crop(box([G])); G.save(f'{OUT}/cast.webp',quality=86,method=6); print('처음 화면',G.size)
    v=hashlib.sha1(b''.join(open(f'{OUT}/{n}.webp','rb').read() for n in ('sheet','floor','hall','hall-w','cast'))).hexdigest()[:8]
    rows=',\n'.join(f"    {k}: {json.dumps(e,separators=(', ',': ')).replace(chr(34),'')}" for k,e in A.items())
    open(f'{APP}/seogo-art.js','w',encoding='utf-8',newline='\n').write(f"""// 서고의 밤: 그림 자리표. 그림은 seogo/sheet.webp 한 장에 모여 있고, 그리는 것은 seogo-draw.js가 함.
// 그림을 바꾸면 묶는 도구(mockups/games-graphics-tool/pack_seogo.py)가 이 파일을 새로 씀
'use strict';

const ART_V = '{v}';     // 그림이 바뀌면 달라지는 판 번호 (오래 보관한 옛 그림을 쓰지 않게)
/* w·h 게임 안의 크기 · at 장면마다 묶음 안의 자리 [x, y, 너비, 높이] · foot·wide 발밑 그림자의 높이와 너비 · hot 맞았을 때 하얘지는 만큼 (큰 적은 늘 맞고 있으니 덜 하얗게). 모두 오른쪽을 봄 */
const ART = {{
{rows},
}};
""")
    print(v,sum(os.path.getsize(f'{OUT}/{n}')for n in os.listdir(OUT))//1024,'KB')
