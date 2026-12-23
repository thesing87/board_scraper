"""해금 그림 묶기: 로컬 AI가 그린 그림(job 번호)의 배경을 지우고 장면끼리 맞춰 sheet2.webp 한 장과 자리표 art2.json으로.
output/art_unlock에 cut.py와 함께 두고 돌림: raw/ 그린 원본, orig/ 배경 원본(대시보드에서 받은 local-ai-번호.png), packed/ 결과 → app/static/seogo/와 seogo-art2.js로 옮기고 ART2_V를 올림"""
import glob, json, os, sys, shutil
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from PIL import Image, ImageFilter
from cut import cut
S=os.path.dirname(os.path.abspath(__file__)); RAW=f'{S}/raw'; OUT=f'{S}/packed'
JOB=dict(post=16,guard=18,printer=20,imp=22,rabbit=24,post_a=26,post_b=28,guard_a=30,guard_b=32,printer_a=34,printer_b=36,imp_a=38,imp_b=40,rabbit_a=42,rabbit_b=44,
 snow=46,icicle=48,gear=50,soldier=52,shade=56,presser=60,fox=62,snow_a=64,soldier_a=66,snowman=68,presser_a=70,fox_a=72,comet=74,shade_a=76,snowman_a=78,comet_a=80,
 scissors=82,needle=86,scissors_a=88,gold=90,needleE=92,bell=94,bellE=96,club=98,clubE=100,stone=102,thimble=104,tassel=106,yeop=108,scroll=112,pouch=114,sRoll=116,sClock=120,
 ball=124,shard=188,sWind=128,wisp=130,meteor=132,charm=134,lock=136,fl_press=140,hall_yard=144,hall_press=146,hall_sky=148,hallw_yard=150,hallw_press=152,hallw_sky=154,fl_yard=156,fl_sky=158,
 ice=160,jars=162,plum=164,cogs=166,vent=168,papers=170,open=172,dial=174,chart=176,lens=178,inkpool=180,swamp=182,puddle=184,steps=186)
# 이름: [칸 너비, 칸 높이, 장면들]
HERO=dict(post=[74,74],guard=[74,74],printer=[78,74],imp=[80,74],rabbit=[70,90])
MOB=dict(snow=[66,50],icicle=[42,58],gear=[56,56],soldier=[62,62],comet=[80,50],shade=[62,68],snowman=[196,200],presser=[184,206],fox=[232,196])
ITEM=dict(ball=[26,26],shard=[27,27],wisp=[26,38],meteor=[96,42],scissors=[68,46],scissorsE=[52,52],scissorsG=[68,46],needle=[48,48],needleE=[50,52],bell=[42,56],bellE=[46,54],club=[34,66],clubE=[52,52],stone=[50,38],thimble=[38,44],tassel=[36,52],yeop=[50,44],
 charm=[36,48],scroll=[50,40],pouch=[50,48],sRoll=[50,46],sWind=[50,46],sClock=[42,50],sTwin=[52,48],lock=[24,30],pin=[30,10],bell1=[38,50],bellE1=[42,50],clubG=[34,66],stLib=[66,50],stYard=[66,50],stPress=[66,50],stSky=[66,50])
DECO=dict(ice=[180,130],jars=[118,84],plum=[140,116],cogs=[160,110],vent=[108,62],papers=[88,72],open=[84,56],dial=[176,176],chart=[78,94],lens=[104,96],inkpool=[116,78],swamp=[112,88],puddle=[104,100],steps=[40,150])
FOOT={*HERO,'snow','icicle','soldier','snowman','presser','fox'}
BIG=dict(snowman=2.4,presser=2.4,fox=2.3,ice=1.9,jars=2.1,plum=2.1,cogs=2.,vent=2.1,papers=2.2,open=2.3,dial=1.9,chart=2.2,lens=2.1,inkpool=2.1,swamp=2.4,puddle=2.4,steps=2.); DENS=3.2
def one(k):
    im=Image.open(f'{RAW}/{k}.jpg').convert('RGB'); green=np.asarray(im)[6,6]; green=green[1]>green[0]
    c=cut(im,lo=11,hi=30,shadow=k not in('swamp','inkpool','puddle','shade','shade_a'),hole=90,keep=.0012 if k in('steps','plum','inkpool','fox','fox_a') else .004)
    a=np.asarray(c).astype(np.float32).copy(); r,g,b,al=[a[...,i].copy() for i in range(4)]; edge=al<250
    if green: a[...,1]=np.where((g>np.maximum(r,b)+4)&((g-np.maximum(r,b)<90)|edge)&(k not in('bell',)),np.maximum(r,b),g)
    else: m=np.clip(np.minimum(r,b)-g,0,255); e2=np.asarray(Image.fromarray((edge*255).astype(np.uint8)).filter(ImageFilter.MaxFilter(5)))>0; hot=e2&(r>150)&(m>40); a[...,0]=np.where(hot,r-m*.9,r); a[...,2]=np.where(hot,b-m*.6,b)
    if k in('shade','shade_a'):      # 등불 둘레에 번진 빛: 짙은 테두리 바깥은 모두 지움
        from scipy import ndimage as nd
        o=np.asarray(im).astype(np.float32); y=o@np.array([.3,.59,.11],np.float32); lb,n=nd.label(y>62); e=np.unique(np.concatenate([lb[0],lb[-1],lb[:,0],lb[:,-1]])); out=np.isin(lb,e[e>0]); m=nd.gaussian_filter((~nd.binary_dilation(out,iterations=2)).astype(np.float32),.8); a[...,3]=np.minimum(a[...,3],255*m); f=nd.binary_dilation(out,iterations=5); a[...,:3][f]=[18,10,44]
    Image.fromarray(a.clip(0,255).astype(np.uint8),'RGBA').save(f'{S}/ai/cut_{k}.png'); return k
def box(ims):
    b=[i.getchannel('A').point(lambda v:255 if v>24 else 0).getbbox() for i in ims]; return min(x[0] for x in b),min(x[1] for x in b),max(x[2] for x in b),max(x[3] for x in b)
def moved(im,s,dx,dy): return im.transform(im.size,Image.AFFINE,(1/s,0,-dx/s,0,1/s,-dy/s),Image.BICUBIC)
def fit(base,im,top=.62):      # 윗몸이 겹치게 크기와 자리를 맞춤
    n=192; f=im.width/n; x0,y0,x1,y1=box([base]); lim=int((y0+(y1-y0)*top)/f)
    g=lambda i:(lambda a:(a[...,:3].mean(-1)*(a[...,3]/255)+90*(1-a[...,3]/255)))(np.asarray(i.resize((n,n),Image.BOX)).astype(np.float32))[:lim]
    B=g(base); best=None
    for s in np.arange(.92,1.085,.01):
        t=g(moved(im,s,(1-s)*im.width/2,(1-s)*im.height/2)); F=np.fft.rfft2(B-B.mean())*np.conj(np.fft.rfft2(t-t.mean())); c=np.fft.irfft2(F,B.shape); i=np.unravel_index(c.argmax(),c.shape); q=c.max()/(np.linalg.norm(t-t.mean())+1e-6)
        dy,dx=[v-(m if v>m/2 else 0) for v,m in zip(i,B.shape)]
        if best is None or q>best[0]: best=(q,s,dx*f,dy*f)
    q,s,dx,dy=best; q0=None; X,Y=(1-s)*im.width/2+dx,(1-s)*im.height/2+dy      # 한 화소 단위로 다시
    G=lambda i:(lambda a:(a[...,:3].mean(-1)*(a[...,3]/255)+90*(1-a[...,3]/255)))(np.asarray(i).astype(np.float32))[:int(lim*f)][::2,::2]
    BB=G(base)
    for ddx in range(-5,6,1):
        for ddy in range(-5,6,1):
            e=np.abs(BB-G(moved(im,s,X+ddx,Y+ddy))).mean() if (ddx%2==0 and ddy%2==0) else 1e9
            if q0 is None or e<q0[0]: q0=(e,X+ddx,Y+ddy)
    return moved(im,s,q0[1],q0[2]),(s,q0[1],q0[2])
FIT=f'{OUT}/fit.json'; FITS=json.load(open(FIT)) if os.path.exists(FIT) else {}
def fitted(name,base,im,top):
    if name in FITS: return moved(im,*FITS[name]),FITS[name]
    r,(s,x,y)=fit(base,im,top); FITS[name]=[float(s),float(x),float(y)]; json.dump(FITS,open(FIT,'w')); return r,FITS[name]
def bend(im,how):
    from scipy.ndimage import map_coordinates as mc
    a=np.asarray(im).astype(np.float32); h,w=a.shape[:2]; yy,xx=np.mgrid[0:h,0:w].astype(np.float32); p=a[...,3:]/255; a[...,:3]*=p
    if how=='squash': xx=(xx-w/2)/1.06+w/2; yy=h-(h-yy)/.92
    o=np.dstack([mc(a[...,c],[yy,xx],order=1,mode='constant') for c in range(4)]); q=np.maximum(o[...,3:]/255,1e-3); o[...,:3]=np.where(o[...,3:]>0,o[...,:3]/q,0); return Image.fromarray(o.clip(0,255).astype(np.uint8),'RGBA')
def spin(im):      # 톱니: 눈은 그대로 두고 바퀴만 반 칸 돌림
    x0,y0,x1,y1=box([im]); cx,cy=(x0+x1)/2,(y0+y1)/2; r=im.rotate(22.5,Image.BICUBIC,center=(cx,cy)); n=im.width; yy,xx=np.mgrid[0:n,0:n]; d=np.hypot(xx-cx,yy-cy); m=Image.fromarray((np.clip((150-d)/4,0,1)*255).astype(np.uint8)); return Image.composite(im,r,m)
def card(f,cx,cy,zoom=1.):      # 스테이지 작은 그림: 넓은 배경을 둥근 네모로
    from PIL import ImageDraw
    im=Image.open(f).convert('RGB'); h=im.height/zoom; w=h*66/50; x=cx*im.width-w/2; x=max(0,min(im.width-w,x)); y=max(0,min(im.height-h,cy*im.height-h/2)); im=im.crop((int(x),int(y),int(x+w),int(y+h))).resize((528,400),Image.LANCZOS)
    g=Image.new('RGBA',(528,400)); m=Image.new('L',(528,400)); d=ImageDraw.Draw(m); d.rounded_rectangle((0,0,527,399),60,fill=255); g.paste('#141030',(0,0),m); m2=Image.new('L',(528,400)); ImageDraw.Draw(m2).rounded_rectangle((16,16,511,383),46,fill=255); g.paste(im,(0,0),m2); return g
def scenes():
    C=lambda k:Image.open(f'{RAW}/cut_{k}.png').convert('RGBA'); T={}
    for k in HERO: b=C(k); fr=[fitted(f'{k}_{x}',b,C(f'{k}_{x}'),.7) for x in 'ab']; print(k,[f[1] for f in fr]); T[k]=[b]+[f[0] for f in fr]
    for k in('snow','soldier','shade','comet','snowman','presser','fox'):
        b=C(k); a,how=fitted(k+'_a',b,C(k+'_a'),1. if k in('comet','presser') else .7); print(k,how); T[k]=[b,a]
    T['icicle']=[C('icicle'),bend(C('icicle'),'squash')]; T['gear']=[C('gear'),spin(C('gear'))]; g=C('clubE'); a=np.asarray(g).copy(); from scipy import ndimage as nd; lb,n=nd.label(a[...,3]>40); a[...,3]=np.where(lb==lb[500,270],a[...,3],0); q=Image.new('RGBA',(1000,1000)); q.paste(Image.fromarray(a,'RGBA'),(116,116)); T['clubG']=[q.rotate(41,Image.BICUBIC)]
    T['scissors']=[C('scissors'),moved(C('scissors_a'),1.02,373-383*1.02,378-370*1.02)]
    def gild(i):      # 빨간 손잡이를 금빛으로 (진화한 가위)
        a=np.asarray(i).astype(np.float32).copy(); r,g,b=a[...,0],a[...,1],a[...,2]; m=np.clip((r-np.maximum(g,b)-30)/60,0,1)[...,None]; v=np.maximum(r,1)/255; to=np.dstack([v*255,v*(150+70*v),v*(20+70*(g/np.maximum(r,1)))]); a[...,:3]=a[...,:3]*(1-m)+to*m; return Image.fromarray(a.clip(0,255).astype(np.uint8),'RGBA')
    T['scissorsG']=[gild(i) for i in T['scissors']]
    g=C('gold'); W=Image.new('RGBA',(900,900)); q=Image.new('RGBA',(900,900)); q.paste(g,(66,66)); up=q.rotate(62,Image.BICUBIC); W.alpha_composite(up.transpose(Image.FLIP_LEFT_RIGHT)); W.alpha_composite(up); T['scissorsE']=[W]
    sheet=Image.open(f'{S}/main/app/static/seogo/sheet.webp').convert('RGBA'); h=sheet.crop((1377,495,1377+138,495+256)).resize((552,1024),Image.LANCZOS); sh=C('shade'); sh=sh.crop(box([sh])); sh=sh.resize((round(sh.width*930/sh.height),930),Image.LANCZOS); W=Image.new('RGBA',(1100,1100)); W.alpha_composite(sh,(0,40)); W.alpha_composite(h,(330,0)); T['sTwin']=[W.crop((0,0,900,640))]
    q=Image.new('RGBA',(900,900)); q.paste(needle_only(),(66,66)); q=q.rotate(127,Image.BICUBIC); T['pin']=[q]; T['bell1']=[C('bell')]; T['bellE1']=[C('bellE')]
    A=f'{S}/main/app/static/seogo/hall-w.webp'; T['stLib']=[card(A,.5,.42,1.25)]
    for k,x,y,z in(('yard',.33,.45,1.),('press',.46,.45,1.05),('sky',.42,.45,1.)): T['st'+k[0].upper()+k[1:]]=[card(f'{RAW}/hallw_{k}.jpg',x,y,z)]
    for k in{**ITEM,**DECO}:
        if k not in T: T[k]=[C(k)]
    return T
def needle_only():      # 바늘만 (실패와 실은 뺌)
    from scipy import ndimage as nd
    a=np.asarray(Image.open(f'{RAW}/cut_needle.png').convert('RGBA')).copy(); lb,n=nd.label(a[...,3]>40); big=lb[560,215] or lb[400,330]; pink=(a[...,0].astype(int)-a[...,1]>90); a[...,3]=np.where((lb==big)&~pink,a[...,3],0); yy,xx=np.mgrid[0:768,0:768]; a[...,3][(xx>556)|((xx>505)&(yy>232))]=0; return Image.fromarray(a,'RGBA')
def pack(L,W=2048,p=3):
    x=y=r=0; at={}
    for k,n,i in sorted(L,key=lambda v:-v[2].height):
        if x+i.width+p>W: x=0; y+=r+p; r=0
        at[k,n]=(x,y,i.width,i.height); x+=i.width+p; r=max(r,i.height)
    M=Image.new('RGBA',(W,y+r)); [M.paste(i,at[k,n][:2]) for k,n,i in L]; return M,at
def even(a):      # 큰 밝기 차이를 고르게 (가장자리가 이어지게 되감아 흐림)
    from scipy.ndimage import gaussian_filter as gf
    a=a.astype(np.float32); return a*(a.mean((0,1))/np.maximum(np.dstack([gf(a[...,c],90,mode='wrap') for c in range(3)]),1))
def floors():
    def put(k,a,mean):
        a=a*(np.array(mean)/a.mean((0,1))); Image.fromarray(a.clip(0,255).astype(np.uint8)).resize((640,640),Image.LANCZOS).save(f'{OUT}/floor-{k}.webp',quality=80,method=6)
    for k,mean in(('press',(74,47,46)),('sky',(58,54,106))): put(k,even(np.asarray(Image.open(f'{RAW}/fl_{k}.jpg').convert('RGB'))),mean)
    a=np.asarray(Image.open(f'{RAW}/fl_yard.jpg').convert('RGB').crop((110,130,650,670)).resize((800,800),Image.LANCZOS)).astype(np.float32); m=110
    def seam(a): w=np.linspace(0,1,m)[:,None,None]; w=w*w*(3-2*w); return np.concatenate([a[:m]*w+a[-m:]*(1-w),a[m:-m]])
    a=seam(a); a=seam(a.transpose(1,0,2)).transpose(1,0,2); put('yard',even(a),(98,114,164))
def halls():
    for k in('yard','press','sky'):
        for n,o,size in(('hall','hall-'+k,(720,1280)),('hallw',f'hall-{k}-w',(1280,720))):
            i=Image.open(f"{S}/orig/local-ai-{JOB[f'{n}_{k}']}.png").convert('RGB'); i.resize(size,Image.LANCZOS).save(f'{OUT}/{o}.webp',quality=82,method=6)
if __name__=='__main__':
    flat={'fl_','hal'}; keys=[k for k in JOB if k[:3] not in flat]
    with ProcessPoolExecutor(3) as ex: list(ex.map(one,[k for k in keys if not os.path.exists(f'{RAW}/cut_{k}.png')]))
    T=scenes(); A,L={},[]
    for k,(w,h) in {**HERO,**MOB,**ITEM,**DECO}.items():
        ims=T[k]; b=box(ims); ims=[i.crop(b) for i in ims]; z=min(w/ims[0].width,h/ims[0].height); gw,gh=round(ims[0].width*z,1),round(ims[0].height*z,1); d=BIG.get(k,4.2 if k in HERO else DENS)
        e=dict(w=gw,h=gh,at=[None]*len(ims),more=1)
        if k in FOOT: e['foot']=round(gh/2-gw*(.05 if k in HERO else .04),1); e['wide']=round(gw*(.72 if k in HERO else .9),1)
        if k in MOB or k in HERO: e['hot']=.5 if k in('snowman','presser','fox') else .86
        A[k]=e; L+=[(k,n,i.resize((max(1,round(gw*d)),max(1,round(gh*d))),Image.LANCZOS)) for n,i in enumerate(ims)]
    M,at=pack(L)
    for (k,n),v in at.items(): A[k]['at'][n]=list(v)
    M.save(f'{OUT}/sheet2.webp',quality=86,method=6 if 'final' in sys.argv else 2,alpha_quality=92); json.dump(A,open(f'{OUT}/art2.json','w')); json.dump(JOB,open(f'{OUT}/jobs.json','w'))
    [f() for f in (floors,halls) if not os.path.exists(f'{OUT}/hall-sky-w.webp')]; print(M.size,{f:os.path.getsize(f'{OUT}/{f}')//1024 for f in os.listdir(OUT)})
    g=Image.new('RGBA',M.size,'#5a4a6a'); g.alpha_composite(M); g.convert('RGB').resize((1400,M.height*1400//M.width)).save(f'{S}/sheet2.jpg',quality=88)
