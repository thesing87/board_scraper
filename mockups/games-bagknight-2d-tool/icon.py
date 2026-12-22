"""게임 목록에 쓰는 네모 아이콘: 초록 들판 위의 배낭 소년과 화염검"""
from PIL import Image, ImageDraw, ImageFilter
import numpy as np
S=720; y,x=np.mgrid[0:S,0:S]/S; r=np.clip(np.hypot(x-.5,y-.42)/.72,0,1)[...,None]; a=np.array([255,214,96])*(1-r)+np.array([232,96,28])*r
im=Image.fromarray(a.astype(np.uint8),'RGB').convert('RGBA'); d=ImageDraw.Draw(im)
R=Image.new('RGBA',(S,S)); q=ImageDraw.Draw(R)
for i in range(12):
    t=i*np.pi/6+.1; q.polygon([(S/2,S*.45)]+[(S/2+np.cos(t+e)*S,S*.45+np.sin(t+e)*S) for e in(-.12,.12)],fill=(255,240,170,70))
im=Image.alpha_composite(im,R)
def add(f,h,x,y,rot=0):
    p=Image.open(f'out/cut/{f}.png').convert('RGBA'); p=p.resize((round(p.width*h/p.height),h),Image.LANCZOS)
    if rot: p=p.rotate(rot,expand=True,resample=Image.BICUBIC)
    im.alpha_composite(p,(round(x-p.width/2),round(y-p.height/2)))
add('i-flame',560,585,250,-24) if False else None
p=Image.open('out/cut/i-flame.png').convert('RGBA'); p=p.resize((round(p.width*600/p.height),600),Image.LANCZOS).rotate(-28,expand=True,resample=Image.BICUBIC); im.paste(p,(400,-30),p)
b=Image.open('out/cut/boy-idle.png').convert('RGBA'); b=b.resize((round(b.width*1010/b.height),1010),Image.LANCZOS); im.paste(b,(-20,70),b)
m=Image.new('L',(S,S)); ImageDraw.Draw(m).rounded_rectangle([0,0,S-1,S-1],160,fill=255); L=Image.new('RGBA',(S,S)); L.paste(im,(0,0),m); ImageDraw.Draw(L).rounded_rectangle([0,0,S-1,S-1],160,outline=(19,25,54,255),width=20)
L.resize((240,240),Image.LANCZOS).save('E:/git/board_scraper/app/static/bagknight/icon.webp',quality=90,method=6); b=Image.new('RGB',(540,260),(255,255,255)); I=L.resize((240,240),Image.LANCZOS); b.paste(I,(10,10),I); I=L.resize((72,72),Image.LANCZOS); b.paste(I,(270,30),I); I=L.resize((40,40),Image.LANCZOS); b.paste(I,(360,30),I); b.save('see_icon.png')
