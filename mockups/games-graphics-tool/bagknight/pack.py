"""cut/·raw/ 그림을 크기 맞춰 묶어 next/bagknight/*.webp와 next/bagknight-art.js로. python pack.py [sheet|maps|ui]... (없으면 모두)"""
import json, os, sys, hashlib, glob
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from concurrent.futures import ProcessPoolExecutor
from floors import FLOOR
OUT='next/bagknight'; os.makedirs(OUT,exist_ok=True)
P='idle run1 run2 run3 wind slash after hurt roll down'.split()
def raw(k): return Image.open(f'cut/{k}.png').convert('RGBA')
def bb(im): return im.getchannel('A').point(lambda v:255 if v>40 else 0).getbbox()
# 주인공: 원본 한 점이 화면 몇 칸인지, 자세마다 머리 크기를 맞추는 배율, 몸 가운데(허리띠) x
WHO=dict(boy=(.0835,dict(run1=1.11,run2=1.05,run3=1.12,wind=1.07,slash=1.02,after=.97,hurt=1.04,roll=1.08,down=1.12),dict(idle=410,run1=440,run2=415,run3=435,wind=395,slash=395,after=395,hurt=405)),
 helm=(.0775,dict(run1=1.08,run2=1.07,run3=1.08,wind=1.1,slash=.95,after=.97,hurt=1,roll=1.02,down=1.05),dict(idle=405,run1=385,run2=380,run3=385,wind=425,slash=385,after=385,hurt=405)),
 girl=(.0755,dict(run1=1.12,run2=1.1,run3=1.12,wind=1.12,slash=1.02,after=1,hurt=1,roll=1.08,down=1.12),dict(idle=440,run1=425,run2=415,run3=425,wind=400,slash=375,after=410,hurt=425)))
# 무기를 쥔 주먹의 자리(원본 점)와 칼의 각도
FIST=dict(
 boy=dict(idle=(545,415,.35),run1=(620,355,.6),run2=(570,350,.35),run3=(620,355,.55),wind=(245,150,-.75),slash=(625,305,1.42),after=(555,475,2.25),hurt=(567,415,.6)),
 helm=dict(idle=(550,478,.35),run1=(583,380,.6),run2=(540,390,.45),run3=(583,380,.5),wind=(552,175,-.55),slash=(642,340,1.42),after=(570,552,2.25),hurt=(578,395,.6)),
 girl=dict(idle=(570,475,.35),run1=(612,360,.6),run2=(565,345,.35),run3=(607,360,.55),wind=(325,72,-.7),slash=(652,285,1.42),after=(575,530,2.25),hurt=(540,422,.6)))
TALL=dict(slime=32,bat=32,goblin=48,bones=52,shroom=44,beetle=38,imp=44,king=86,golem=110,dragon=132)
FIT=dict(bones2=1.07,golemm=1.14,golems=1.04,dragonf=1.28,kingm=1.04,kingj=1.06)
PROP=dict(column=52,cluster=48,brazier=50,torch=25,lamp=28,door_forest=74,door_crystal=74,door_ember=70,chest=29,chest2=33)
HOUSE=dict(smith=108,herb=104,pack=106)
CELL=dict(sword=(1,2),flame=(1,2),axe=(2,2),thunder=(2,2),bow=(1,3),icebow=(1,3),staff=(1,3),bolt=(1,3),spear=(1,3),frost=(1,3),shield=(2,2))
ITEM='sword flame axe bow icebow staff bolt shield stone fire ice storm boots potion ruby heart gem skull bag spear frost dagger fang thunder venom clover glass glove'.split()
JOBS=[]
def save(im,name,q=86): JOBS.append((im,name,q))
def write(j): im,name,q=j; im.save(f'{OUT}/{name}.webp',quality=q,method=6); return name,os.path.getsize(f'{OUT}/{name}.webp')
def shrink(im,z):      # 겹겹이 줄이며 테두리가 흐려지지 않게 살짝 또렷하게
    a=np.asarray(im).astype(np.float32); al=a[...,3:]/255; a=np.dstack([a[...,:3]*al,a[...,3]]); w,h=max(1,round(im.width*z)),max(1,round(im.height*z)); c=[np.asarray(Image.fromarray(a[...,i]).resize((w,h),Image.LANCZOS)) for i in range(4)]; A=np.clip(c[3],0,255); q=np.maximum(A/255,1e-3)
    o=Image.fromarray(np.dstack([np.clip(c[0]/q,0,255),np.clip(c[1]/q,0,255),np.clip(c[2]/q,0,255),A]).astype(np.uint8),'RGBA'); s=o.convert('RGB').filter(ImageFilter.UnsharpMask(.8,55,1)); s.putalpha(o.getchannel('A')); return s
def piece(k,css,px,ax=None):      # css: 원본 한 점이 화면 몇 칸, px: 한 칸에 몇 점으로 담을지, ax: 몸 가운데 x(원본 점)
    im=raw(k); b=bb(im); c=shrink(im.crop(b),css*px); m=np.asarray(c)[...,3]>120; fx=(ax-b[0])*css*px if ax is not None else float(np.median(np.where(m)[1])); return c,1/px,fx,b
def sheet(name,spr,W,art,q=86):
    x=y=h=0; pos={}
    for k in sorted(spr,key=lambda k:-spr[k][0].height):
        im=spr[k][0]
        if x+im.width+2>W: x=0; y+=h+2; h=0
        pos[k]=(x,y); x+=im.width+2; h=max(h,im.height)
    A=Image.new('RGBA',(W,y+h))
    for k,(x,y) in pos.items(): im,z,fx,_=spr[k]; A.paste(im,(x,y)); art['spr'][k]=[name,x,y,im.width,im.height,round(fx,1),im.height-1,round(z,4)]
    save(A,name,q); art['sheet'][name]=name
def sprites(art):
    art['hand']={}
    for w,(css,F,AX) in WHO.items():
        spr={f'{w}-{p}':piece(f'{w}-{p}',css*F.get(p,1),4.6,AX.get(p)) for p in P}; sheet(w,spr,1200,art); H=art['hand'][w]={}
        for p,(fx,fy,a) in FIST[w].items(): b=spr[f'{w}-{p}'][3]; k=css*F.get(p,1); H[p]=[round((fx-AX[p])*k,1),round((fy-b[3])*k,1),a]
        im=raw(f'{w}-idle'); x,y,s=dict(boy=(205,58,390),helm=(188,8,392),girl=(215,20,392))[w]; save(im.crop((x,y,x+s,y+s)).resize((260,260),Image.LANCZOS),'f-'+w)
        c=im.crop(bb(im)); save(shrink(c,460/c.height),'b-'+w)
    mobs={}; boss={}
    for k,t in TALL.items():
        b=bb(raw(k)); css=t/(b[3]-b[1])
        for f in sorted(glob.glob(f'cut/{k}*.png')):
            n=os.path.basename(f)[:-4]; (boss if t>60 else mobs)[n]=piece(n,css*FIT.get(n,1),3 if t>60 else 4.4)
    sheet('mobs',mobs,1400,art); sheet('boss',boss,1600,art)
    prop={}; CS={}
    for k,t in PROP.items(): b=bb(raw(k)); CS[k]=t/(b[3]-b[1]); prop[k]=piece(k,CS[k],4.2)
    prop['chest2']=piece('chest2',CS['chest'],4.2)
    for k in('forest','crystal','ember'): prop[f'door_{k}2']=piece(f'door_{k}2',CS[f'door_{k}'],4.2)
    sheet('prop',prop,1300,art)
    home={}
    for k,t in HOUSE.items():
        b=bb(raw(k+'1')); css=t/(b[3]-b[1])
        for i in range(3): n=f'{k}{i}'; home[n]=piece(n,css,3.4); q=raw(n); q=q.crop(bb(q)); save(shrink(q,220/max(q.size)),f'h-{n}')
    sheet('home',home,1300,art)
    for k in ITEM: im=raw('i-'+k); im=im.crop(bb(im)); w,h=CELL.get(k,(1,1)); save(shrink(im,min(w*128/im.width,h*128/im.height)),'i-'+k,88)
    art['item']=ITEM
def clean(im,w,h):      # 압축 얼룩을 걷고 키운 다음 선만 또렷하게 (모서리를 지키는 흐림: guided filter)
    from scipy.ndimage import uniform_filter as uf
    a=np.asarray(im.resize((w,h),Image.LANCZOS)).astype(np.float32)/255; g=a@np.array([.3,.59,.11],np.float32); r=2*max(2,round(w/im.width*1.6))+1; m=uf(g,r); v=uf(g*g,r)-m*m; o=[]
    for c in range(3): p=a[...,c]; mp=uf(p,r); A=(uf(g*p,r)-m*mp)/(v+.0009); B=mp-A*m; o.append(uf(A,r)*g+uf(B,r))
    o=np.dstack(o)*.8+a*.2; o+=np.random.default_rng(3).normal(0,.008,g.shape).astype(np.float32)[...,None]; return Image.fromarray((o.clip(0,1)*255).astype(np.uint8)).filter(ImageFilter.UnsharpMask(1.8,95,2))
def big(k,w,h,q=76):
    save(clean(Image.open(f'raw/{k}.jpg').convert('RGB'),w,h),k,q)
def maps(art):
    art['map']={}
    SZ=dict(p=(864,1536),s=(1152,1152),l=(1536,864))
    for m,d in FLOOR.items():
        art['map'][m]={}
        for a,r in d.items(): n=f'm-{m}-{a}'; big(n,*SZ[a]); art['map'][m][a]=[n,r,*SZ[a]]
    T=dict(p=dict(top=.12,low=dict(smith=.17,herb=.45,pack=.82),at=dict(smith=[.27,.588],pack=[.775,.705],herb=[.205,.81]),path=[[.565,.315],[.67,.385],[.52,.45],[.57,.52],[.485,.63],[.515,.73],[.45,.84]]),
     l=dict(top=.35,low=dict(smith=.3,herb=.45,pack=.7),at=dict(smith=[.305,.535],pack=[.68,.6],herb=[.315,.815]),path=[[.485,.425],[.41,.53],[.455,.63],[.5,.72],[.5,.86]]))
    for a,t in T.items():
        t['pic']=[f't-{a}{i}' for i in range(4)]; t['w'],t['h']=SZ[a]
        for n in t['pic']: big(n,*SZ[a])
    art['town']=T
def nine(k,name,w,q=88): im=raw(k); im=im.crop(bb(im)); save(shrink(im,w/im.width),name,q); return im.size
def ui(art):
    for k,b,z in(('bag-p',(18,24,414,746),(792,1444)),('bag-l',(44,2,724,430),(1360,856))): save(Image.open(f'raw/{k}.jpg').convert('RGB').crop(b).resize(z,Image.LANCZOS).filter(ImageFilter.UnsharpMask(1.8,70,2)),k,74)
    print({k:nine(k,n,w) for k,n,w in(('u-logo','logo',900),('u-gold','gold',600),('u-blue','blue',600),('u-paper','paper',520),('u-navy','navy',520),('u-slot','slot',160),('u-ring','ring',240))})
    ic=Image.open('raw/icon.jpg').convert('RGB'); s=ic.width; ic=ic.crop((8,8,s-8,s-8)); save(ic.resize((512,512),Image.LANCZOS).filter(ImageFilter.UnsharpMask(1.2,50,2)),'icon'); c=Image.open('raw/card.jpg').convert('RGB'); save(c.resize((960,540),Image.LANCZOS).filter(ImageFilter.UnsharpMask(1.2,60,2)),'card',82)
if __name__=='__main__':
    what=sys.argv[1:] or ['sheet','maps','ui']; F='next/art.json'; art=json.load(open(F,encoding='utf-8')) if os.path.exists(F) else {}
    if 'sheet' in what: art.update(sheet={},spr={}); sprites(art)
    if 'maps' in what: maps(art)
    if 'ui' in what: ui(art)
    with ProcessPoolExecutor(4) as ex: L=list(ex.map(write,JOBS))
    json.dump(art,open(F,'w',encoding='utf-8'),ensure_ascii=False); h=hashlib.sha1()
    for f in sorted(glob.glob(OUT+'/*')): h.update(os.path.basename(f).encode()+open(f,'rb').read())
    art['v']=h.hexdigest()[:10]
    body=json.dumps({k:art[k] for k in('v','sheet','item','spr','hand','map','town') if k in art},ensure_ascii=False,separators=(',',':')).replace('],"','],\n"').replace('},"','},\n"')
    open('next/bagknight-art.js','w',encoding='utf-8',newline='\n').write("// 배낭 기사: 그림 자리표. 그림 도구(pack.py)가 만드는 파일이라 손으로 고치지 않음\n// spr: [묶음, x, y, 너비, 높이, 발 x, 발 y, 화면에서의 크기], hand: 발에서 주먹까지 [x, y, 칼의 각도], map: [파일, 바닥 자리(비율), 너비, 높이], town.path: 주인공이 거니는 길, v: 그림이 바뀌면 달라지는 판 번호\n'use strict';\nconst ART = "+body+";\n")
    print(' '.join(f'{n}:{b//1024}' for n,b in L if b>90000)); print(sum(os.path.getsize(f) for f in glob.glob(OUT+'/*'))//1024,'KB',len(glob.glob(OUT+'/*')))
