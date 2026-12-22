"""고른 그림을 배경 지우고, 크기를 맞추고, 그림체마다 한 장으로 묶어 시안 폴더에 넣음"""
import json, sys, os
from cut import *; from pix import *
OUT='E:/git/board_scraper/mockups/games-bagknight-2d'
# 이름: (파일, 크기 배율). 배율 1은 원래 그림판 768 기준, 같은 캐릭터끼리 머리 크기를 맞추는 값
exec(open('picks.py',encoding='utf-8').read())
HERO={'idle','run1','run2','run3','wind','slash','after','roll','hurt','down'}
TALL=dict(slime=34,bat=40,goblin=46,bones=52,shroom=46,dragon=150)      # 화면에서의 키(css px), 주인공은 52
def shadow_off(im,src):      # 발밑에 칠해진 그림자 지우기: 아래쪽에 있고, 배경색이 어두워진 빛깔이고, 바깥 배경과 이어진 곳만
    a=np.asarray(im).copy(); L=lab(np.asarray(src.convert('RGB'))); e=L[:6].reshape(-1,3).mean(0); al=a[...,3].astype(np.float32); on=al>30; ys=np.where(on.any(1))[0]; y0=ys[0]+(ys[-1]-ys[0])*.66; low=np.arange(a.shape[0])[:,None]>y0
    s=(L[...,1]>24)&(L[...,2]<4) if e[1]>0 else (L[...,1]<-6)&(L[...,0]<46)
    s=s&low&(L[...,0]<e[0]-3); free=(al<8)|s; lb,n=nd.label(free); ed=np.unique(np.concatenate([lb[0],lb[-1],lb[:,0],lb[:,-1]])); out=np.isin(lb,ed[ed>0])&s; sz_,n=nd.label(out); z=nd.sum(out,sz_,np.arange(n+1)); out=np.isin(sz_,np.where(z>50)[0])&(sz_>0)
    al=np.where(nd.binary_dilation(out,iterations=2)&(s|(al<200)),0,al); keep,n=nd.label(al>120); z=nd.sum(al>120,keep,np.arange(n+1)); al*=nd.binary_dilation(np.isin(keep,np.where(z>.0012*al.size)[0])&(keep>0),iterations=2); a[...,3]=al; return Image.fromarray(a,'RGBA')
def one(f,shadow=True):
    src=Image.open(f'out/{f}.png'); im=cut(src); im=shadow_off(im,src) if shadow else im; return trim(im,2),src.width
def foot(im):      # 발 자리: 가로는 몸의 가운데(칼은 가늘어 가운데값에 덜 걸림), 세로는 맨 아래
    a=np.asarray(im)[...,3]>120; xs=np.where(a)[1]; return float(np.median(xs)),im.height-1
def main(only=None):
    art={}
    for s,P in PICK.items():
        pixel=s=='pixel'; got={k:one(f) for k,(f,_) in P.items()}; base=got['idle'][0].height/got['idle'][1]*P['idle'][1]      # 주인공 키(그림판에 대한 비율)
        Hh=56 if pixel else 208; items={}
        for k,(im,w) in got.items():
            m=P[k][1]
            if k in HERO: z=Hh/(base*w)*m
            else: b=k.rstrip('2'); ref,rw=got[b]; z=TALL[b]/52*Hh/(ref.height/rw)/w*m
            items[k]=(im,z)
        if pixel:
            sm={k:shrink(im,z) for k,(im,z) in items.items()}; pal={}
            groups={'hero':[k for k in items if k in HERO]}; [groups.setdefault(k.rstrip('2'),[]).append(k) for k in items if k not in HERO]
            for g,ks in groups.items():
                pl=palette([sm[k] for k in ks],{'hero':30,'dragon':28}.get(g,18))
                for k in ks: pal[k]=pixel_(sm[k],pl)
            spr=pal
        else: spr={k:im.resize((max(1,round(im.width*z)),max(1,round(im.height*z))),Image.LANCZOS) for k,(im,z) in items.items()}
        W=512 if pixel else 1500; x=y=h=0; pos={}
        for k in sorted(spr,key=lambda k:-spr[k].height):
            im=spr[k]
            if x+im.width+2>W: x=0; y+=h+2; h=0
            pos[k]=(x,y); x+=im.width+2; h=max(h,im.height)
        A=Image.new('RGBA',(W,y+h)); info={}
        for k,(x,y) in pos.items(): im=spr[k]; A.paste(im,(x,y)); fx,fy=foot(im); info[k]=[x,y,im.width,im.height,round(fx,1),fy,round(1 if pixel else 52/Hh,4)]
        f=f'img/{s}.webp'; A.save(f'{OUT}/{f}',quality=88,method=6,lossless=pixel); maps={}
        for m,(p,r) in MAPS[s].items():
            im=Image.open(f'out/{p}.png').convert('RGB')
            if pixel: a=np.asarray(im.resize((640,640),Image.BOX)).astype(np.float32); b=np.stack([nd.gaussian_filter(a[...,i],1) for i in range(3)],-1); a=np.clip(a+(a-b)*.7,0,255); P2=palette([(a,np.ones(a.shape[:2],np.float32))],88); A2=lab(a).reshape(-1,3); LP=lab(P2[None])[0]; q=np.concatenate([((t[:,None]-LP)**2).sum(-1).argmin(1) for t in np.array_split(A2,24)]); im=Image.fromarray(P2[q].reshape(a.shape).astype(np.uint8))
            n=f'img/{s}-{m}.webp'; im.save(f'{OUT}/{n}',quality=80,method=6,lossless=pixel); maps[m]=[n,r]
        if not pixel: im,_=got['idle']; k=640/im.height; im.resize((round(im.width*k),640),Image.LANCZOS).save(f'{OUT}/img/{s}-hero.webp',quality=88,method=6)
        art[s]=dict(sheet=f,pixel=pixel,spr=info,maps=maps); print(s,A.size,{k:v[2:4] for k,v in info.items() if k in('idle','run1','roll','dragon')})
    open(f'{OUT}/art.js','w',encoding='utf-8',newline='\n').write("// pack.py가 만든 파일. spr: [x, y, 너비, 높이, 발 x, 발 y, 화면에서의 크기]\n'use strict';\nconst ART = "+json.dumps(art,ensure_ascii=False,separators=(',',':')).replace('},"','},\n"')+';\n')
def pixel_(ca,P):
    return pixel(*ca,P)
if __name__=='__main__': main()
