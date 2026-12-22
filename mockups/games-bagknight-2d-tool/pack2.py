"""배경을 지운 그림(out/cut, cuts.py)을 크기 맞춰 묶어 게임 폴더(app/static/bagknight)와 bagknight-art.js로. python pack2.py [sheet|maps|font]... (없으면 모두)"""
import json, os, sys, hashlib, glob
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from concurrent.futures import ProcessPoolExecutor
from cuts import P, HERO
OUT='E:/git/board_scraper/app/static/bagknight'; JS='E:/git/board_scraper/app/static/bagknight-art.js'
os.makedirs(OUT,exist_ok=True)
def cutof(k): im=Image.open(f'out/cut/{k}.png'); return im.convert('RGBA')
def width(k): return int(Image.open(f'out/cut/{k}.png').text['w'])
# 주인공: 그림판 크기에 대한 화면 크기(칸)와 자세마다 머리 크기를 맞추는 배율
WHO=dict(boy=(1024*46/902,dict(run1=1.02,run2=1.22,run3=1.15,wind=1.04,slash=1.08,after=1,roll=1.08,hurt=1.08,down=1.12)),
 helm=(768*.081,dict(run1=1,run2=1.025,run3=1.01,wind=.96,slash=.93,after=.965,roll=1,hurt=.953,down=1)),
 girl=(768*.078,dict(run1=1.017,run2=1.06,run3=1.04,wind=.99,slash=.99,after=.96,roll=1,hurt=1.01,down=1)))
# 무기를 쥔 주먹의 자리(그림 너비·높이에 대한 비율)와 칼의 각도
FIST=dict(
 boy=dict(idle=(.935,.52,.35),run1=(.925,.575,.75),run2=(.943,.407,.35),run3=(.93,.49,.55),wind=(.152,.215,-.75),slash=(.938,.437,1.42),after=(.912,.662,2.25),hurt=(.923,.576,.6)),
 helm=dict(idle=(.925,.545,.35),run1=(.906,.59,.75),run2=(.931,.62,.65),run3=(.925,.524,.5),wind=(.185,.283,-.75),slash=(.927,.448,1.42),after=(.923,.68,2.25),hurt=(.929,.593,.6)),
 girl=dict(idle=(.927,.51,.35),run1=(.913,.593,.75),run2=(.928,.455,.35),run3=(.939,.534,.55),wind=(.218,.28,-.75),slash=(.931,.455,1.42),after=(.906,.68,2.25),hurt=(.925,.593,.6)))
# 화면에서의 키(칸). 같은 괴물의 다른 자세는 첫 그림과 같은 배율로, 뒤 숫자는 자세마다 고치는 배율
TALL=dict(slime=30,bat=34,goblin=42,bones=48,shroom=42,beetle=38,imp=42,king=84,golem=108,dragon=140)
FIT=dict(goblin2=1.05,kingj=1.0,golemd=1.0,dragonf=1.35,dragonm=1.0,golemm=1.22)
PROP=dict(column=46,cluster=46,brazier=48,torch=24,lamp=26,door_forest=66,door_crystal=66,door_ember=66,chest=26,chest2=32)
HOUSE=dict(smith=104,herb=98,pack=94)
def foot(im): a=np.asarray(im)[...,3]>120; xs=np.where(a)[1]; return float(np.median(xs)),im.height-1
JOBS=[]
def save(im,name,q=88): JOBS.append((im,name,q))
def write(j): im,name,q=j; im.save(f'{OUT}/{name}.webp',quality=q,method=6); return name,os.path.getsize(f'{OUT}/{name}.webp')
def arch(im,cols):      # 닫힌 문의 안쪽을 빛나는 길로 바꿔 열린 문을 만듦
    w,h=im.size; S=4; m=Image.new('L',(w*S,h*S)); d=ImageDraw.Draw(m); x0,x1,top=.215*w*S,.785*w*S,.215*h*S; r=(x1-x0)/2
    d.ellipse([x0,top,x1,top+r*2.05],fill=255); d.rectangle([x0,top+r*1.02,x1,h*S*.985],fill=255); m=m.resize((w,h),Image.LANCZOS)
    y=np.linspace(0,1,h)[:,None]; x=np.abs(np.linspace(-1,1,w))[None]/.57; k=np.clip(1-x**2*.55-(y-.72)**2*1.5,0,1)[...,None]; c=np.array(cols,np.float32); g=np.where(k<.5,c[0]+(c[1]-c[0])*k*2,c[1]+(c[2]-c[1])*(k*2-1))
    L=Image.fromarray(np.dstack([g,np.full((h,w),255)]).astype(np.uint8),'RGBA'); e=m.filter(ImageFilter.GaussianBlur(w*.03)); edge=Image.new('RGBA',(w,h),(19,25,54,255)); L=Image.composite(L,edge,e.point(lambda v:min(255,max(0,int((v-95)*2.6)))))
    o=im.copy(); o.paste(L,(0,0),m); o.putalpha(im.getchannel('A')); return o
LIGHT=dict(forest=((196,140,40),(255,224,120),(255,255,226)),crystal=((24,96,190),(96,214,250),(236,255,255)),ember=((190,48,14),(255,150,40),(255,240,170)))
def sheet(name,spr,W,art,q=88):      # spr: 이름 -> (그림, 화면 크기 배율)
    x=y=h=0; pos={}
    for k in sorted(spr,key=lambda k:-spr[k][0].height):
        im=spr[k][0]
        if x+im.width+2>W: x=0; y+=h+2; h=0
        pos[k]=(x,y); x+=im.width+2; h=max(h,im.height)
    A=Image.new('RGBA',(W,y+h))
    for k,(x,y) in pos.items(): im,z=spr[k]; A.paste(im,(x,y)); fx,fy=foot(im); art['spr'][k]=[name,x,y,im.width,im.height,round(fx,1),fy,round(z,4)]
    save(A,name,q); art['sheet'][name]=name
def shrink(k,css,px):      # css: 그림판 전체가 화면에서 몇 칸인지, px: 한 칸에 몇 점으로 담을지
    im=cutof(k); z=css*px/width(k); return im.resize((max(1,round(im.width*z)),max(1,round(im.height*z))),Image.LANCZOS),1/px
def sprites(art):
    art['hand']={}
    for w,(css,F) in WHO.items():
        spr={f'{w}-{p}':shrink(f'{w}-{p}',css*F.get(p,1),4) for p in P}; sheet(w,spr,1000,art); H=art['hand'][w]={}
        for p,(fx,fy,a) in FIST[w].items(): _,x,y,iw,ih,ax,ay,z=art['spr'][f'{w}-{p}']; H[p]=[round((fx*iw-ax)*z,1),round((fy*ih-ay)*z,1),a]
        im=cutof(f'{w}-idle'); s=round(im.width*.92); top=round(im.height*(.0 if w=='boy' else 0)); c=im.crop((round(im.width*.04),top,round(im.width*.04)+s,top+round(s*.93))); save(c.resize((240,223),Image.LANCZOS),'f-'+w)
        q=im.resize((round(im.width*420/im.height),420),Image.LANCZOS); save(q,'b-'+w)
    mobs={}; boss={}
    for k,t in TALL.items():
        base=cutof(k); css=t*width(k)/base.height
        for f in sorted(glob.glob(f'out/cut/{k}*.png')):
            n=os.path.basename(f)[:-4]
            if n in TALL and n!=k: continue
            (boss if t>60 else mobs)[n]=shrink(n,css*FIT.get(n,1),3 if t>60 else 4)
    if 'kingj' not in boss and 'king' in boss: boss['kingj']=boss['king']
    sheet('mobs',mobs,1200,art); sheet('boss',boss,1500,art)
    prop={}
    for k,t in PROP.items(): prop[k]=shrink(k,t*width(k)/cutof(k).height,4)
    for k,c in LIGHT.items(): im,z=prop['door_'+k]; prop[f'door_{k}2']=(arch(im,c),z)
    for k in ('chest2',): pass
    sheet('prop',prop,1200,art)
    home={}
    for k,t in HOUSE.items():
        for i in (0,1,2):
            n=f'{k}{i}' if os.path.exists(f'out/cut/{k}{i}.png') else f'{k}1'; im,z=shrink(n,t*width(f'{k}1')/cutof(f'{k}1').height,3); home[f'{k}{i}']=(im,z)
            q=im.copy(); q.thumbnail((200,200),Image.LANCZOS); save(q,f'h-{k}{i}')
    sheet('home',home,1100,art)
    from cuts import ITEM
    CELL=dict(sword=(1,2),flame=(1,2),axe=(2,2),thunder=(2,2),bow=(1,3),icebow=(1,3),staff=(1,3),bolt=(1,3),spear=(1,3),frost=(1,3),shield=(2,2))
    for k in ITEM:
        im=cutof('i-'+k); w,h=CELL.get(k,(1,1)); z=min(w*120/im.width,h*120/im.height); im=im.resize((max(1,round(im.width*z)),max(1,round(im.height*z))),Image.LANCZOS); save(im,'i-'+k,86)
    art['item']=list(ITEM)
FLOOR=dict(forest=dict(p=(.10,.33,.90,.94),s=(.10,.335,.90,.93),l=(.11,.33,.89,.94)),crystal=dict(p=(.13,.26,.87,.82),s=(.13,.29,.87,.82),l=(.13,.27,.87,.82)),
 ember=dict(p=(.10,.29,.90,.93),s=(.11,.35,.89,.92),l=(.12,.32,.88,.92)),lair=dict(p=(.14,.30,.86,.90),s=(.17,.31,.83,.92),l=(.15,.32,.85,.92)))
SEED={}
def maps(art):
    art['map']={}
    for m,d in FLOOR.items():
        art['map'][m]={}
        for a,r in d.items(): im=Image.open(f'out/toon/r_{m}_{a}_{SEED.get(m+a,1)}.png').convert('RGB'); n=f'm-{m}-{a}'; save(im,n,80); art['map'][m][a]=[n,r,im.width,im.height]
    T=dict(p=dict(top=.30,lane=.925,walk=[.36,.72],at=dict(smith=[.2,.665],pack=[.81,.69],herb=[.2,.885])),l=dict(top=.6,lane=.93,walk=[.42,.66],at=dict(smith=[.15,.74],pack=[.8,.76],herb=[.27,.95])))
    for a,t in T.items():
        t['pic']=[]
        for i in range(4):
            f=f'out/toon/v_castle{i}_{a}_{CASTLE.get(f"{i}{a}",1)}.png' if i<3 else f'out/toon/v_town_{a}_2.png'
            if not os.path.exists(f): f=f'out/toon/v_town_{a}_2.png'
            im=Image.open(f).convert('RGB'); n=f't-{a}{i}'; save(im,n,82); t['pic'].append(n); t['w'],t['h']=im.size
    art['town']=T
CASTLE={'0p':2,'0l':2,'1p':1,'1l':1,'2p':1,'2l':1}
def font():      # 게임에 나오는 글자만 담음 (OFL 글꼴)
    from fontTools import subset
    text=''.join(open(f,encoding='utf-8').read() for f in glob.glob('E:/git/board_scraper/app/static/bagknight*')+['E:/git/board_scraper/app/bagknight.py'] if os.path.isfile(f) and not f.endswith('-art.js'))
    use=sorted({c for c in text if ord(c)>31}|set('0123456789가나다라마바사아자차카타파하')); o=subset.Options(); o.flavor='woff2'; o.layout_features=['*']; f=subset.load_font('font_jua/Jua-Regular.ttf',o); s=subset.Subsetter(o); s.populate(text=''.join(use)); s.subset(f); subset.save_font(f,f'{OUT}/jua.woff2',o); open(f'{OUT}/jua.txt','w',encoding='utf-8').write(''.join(use))
    import hashlib,re      # 글꼴은 30일 보관되므로, 바뀌면 주소의 판 번호도 바꿈
    css='E:/git/board_scraper/app/static/bagknight.css'; v=hashlib.md5(''.join(use).encode()).hexdigest()[:8]; t=open(css,encoding='utf-8',newline='').read(); open(css,'w',encoding='utf-8',newline='').write(re.sub(r'jua\.woff2(\?v=\w+)?"',f'jua.woff2?v={v}"',t))
    print('글꼴',len(use),'자',os.path.getsize(f'{OUT}/jua.woff2')//1024,'KB')
if __name__=='__main__':
    what=sys.argv[1:] or ['sheet','maps','font']; art=json.load(open('out/art2.json',encoding='utf-8')) if os.path.exists('out/art2.json') else {}
    if 'sheet' in what: art.update(sheet={},spr={}); sprites(art)
    if 'maps' in what: maps(art)
    if 'font' in what: font()
    with ProcessPoolExecutor(6) as ex: print(' '.join(f'{n} {b//1024}' for n,b in ex.map(write,JOBS) if b>90000),'KB')
    json.dump(art,open('out/art2.json','w',encoding='utf-8'),ensure_ascii=False)
    h=hashlib.sha1()
    for f in sorted(glob.glob(OUT+'/*')): h.update(os.path.basename(f).encode()+open(f,'rb').read())
    art['v']=h.hexdigest()[:10]
    body=json.dumps({k:art[k] for k in ('v','sheet','item','spr','hand','map','town')},ensure_ascii=False,separators=(',',':')).replace('],"','],\n"').replace('},"','},\n"')
    open(JS,'w',encoding='utf-8',newline='\n').write("// 배낭 기사: 그림 자리표. 그림 도구(mockups/games-bagknight-2d-tool/pack2.py)가 만드는 파일이라 손으로 고치지 않음\n// spr: [묶음, x, y, 너비, 높이, 발 x, 발 y, 화면에서의 크기], hand: 발에서 주먹까지 [x, y, 칼의 각도], map: [파일, 바닥 자리(비율), 너비, 높이], v: 그림이 바뀌면 달라지는 판 번호\n'use strict';\nconst ART = "+body+";\n")
    print('v',art['v'],'모두',sum(os.path.getsize(f) for f in glob.glob(OUT+'/*'))//1024,'KB',len(glob.glob(OUT+'/*')),'개')
