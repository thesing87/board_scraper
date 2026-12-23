"""게임 목록의 큰 그림 카드, 스도쿠 책상, 게임 아이콘 → app/static/{sudoku,seogo,kkachi,bagknight}/"""
import os, sys
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from pack_seogo import one, box
APP='../../app/static/'; T='out/up/toon/'; Wd,Ht=1120,546; FD='C:/Windows/Fonts/'
def save(im,p,q=82): os.makedirs(os.path.dirname(APP+p),exist_ok=True); im.save(APP+p,quality=q,method=6); print(p,im.size,os.path.getsize(APP+p)//1024,'KB')
def cover(im,w,h,ax=.5,ay=.5): z=max(w/im.width,h/im.height); im=im.resize((round(im.width*z),round(im.height*z)),Image.LANCZOS); x,y=round((im.width-w)*ax),round((im.height-h)*ay); return im.crop((x,y,x+w,y+h))
def put(g,f,x,y,h,flip=False,turn=0):      # x 가운데, y 발밑
    i=Image.open(one(f)).convert('RGBA'); i=i.crop(box([i])); i=i.resize((round(i.width*h/i.height),h),Image.LANCZOS); i=i.transpose(0) if flip else i; i=i.rotate(turn,expand=True,resample=3) if turn else i
    s=Image.new('RGBA',g.size); s.paste((10,4,24,150),(x-i.width//2,y-i.height+10),i.getchannel('A')); g.alpha_composite(s.filter(ImageFilter.GaussianBlur(9))); s=Image.new('RGBA',g.size); s.paste(i,(x-i.width//2,y-i.height)); g.alpha_composite(s)
def glow(g,x,y,r,c,a): m=Image.new('L',(256,256)); [ImageDraw.Draw(m).ellipse((128-k,128-k,128+k,128+k),fill=int(a*(1-k/128)**1.6)) for k in range(128,0,-1)]; m=m.resize((2*r,2*r)); s=Image.new('RGBA',g.size); s.paste(c+(255,),(x-r,y-r),m); g.alpha_composite(s)
# 서고의 밤
g=cover(Image.open(T+'w_library_1.png').convert('RGBA'),Wd,Ht,.5,.35); glow(g,900,330,430,(255,176,80),150)
for f,x,y,h,fl,t in (('ghost_1',90,210,140,0,0),('bat_a_3',300,150,120,0,8),('worm_1',420,330,120,0,0),('mimic_1',240,345,150,0,-6),('ink_a_2',560,250,120,0,8),('ember_1',95,372,112,0,0)): put(g,f,x,y,h,bool(fl),t)
put(g,'hero_1',830,540,500,True); glow(g,712,395,120,(255,214,120),120); save(g.convert('RGB'),'seogo/card.webp')
# 배낭 기사
save(cover(Image.open(T+'card_bagknight_2.png').convert('RGB'),Wd,Ht,.5,.4),'bagknight/card.webp')
# 까치네 과일청
save(cover(Image.open('out/card_kkachi.png').convert('RGB'),Wd,Ht),'kkachi/card.webp',84); Image.open('out/icon_kkachi.png').convert('RGBA').resize((240,240),Image.LANCZOS).save(APP+'kkachi/icon.webp',quality=88)
# 스도쿠: 책상 위의 종이
g=cover(Image.open(T+'w_desk_1.png').convert('RGBA'),Wd,Ht,.5,.5)
P=Image.new('RGBA',(1000,1000),(0,0,0,0)); d=ImageDraw.Draw(P); d.rounded_rectangle((20,20,980,980),14,fill=(253,250,243,255)); a,s=68,96
for r,c in [(0,0),(0,2),(1,1),(2,0),(2,2)]: d.rectangle((a+c*3*s,a+r*3*s,a+c*3*s+3*s,a+r*3*s+3*s) if r<3 and c<3 else (0,0,0,0),fill=(246,239,224,255))
for i in range(10): w=7 if i%3==0 else 2; col=(43,43,43) if i%3==0 else (180,170,150); d.line((a+i*s,a,a+i*s,a+9*s),fill=col,width=w); d.line((a,a+i*s,a+9*s,a+i*s),fill=col,width=w)
F,I=ImageFont.truetype(FD+'georgiab.ttf',66),ImageFont.truetype(FD+'georgiai.ttf',68); Z='534678912672195348198342567859761423426853791713924856961537284287419635345286179'; G='110011000100111000011000010100010001100101001100010001010000110000111001100011000'; B='001000000010000000000100000000000000000000100000100010000000001000001000000000000'
for k in range(81):
    r,c=divmod(k,9); q=(a+c*s+s/2,a+r*s+s/2+2)
    if G[k]=='1': d.text(q,Z[k],font=F,fill=(43,43,43),anchor='mm')
    elif B[k]=='1' or k%7==3: d.text(q,Z[k],font=I,fill=(31,78,156),anchor='mm')
P=P.rotate(7,resample=3,expand=True).resize((500,500),Image.LANCZOS); s2=Image.new('RGBA',g.size); s2.paste((50,24,4,170),(408,12),P.getchannel('A')); g.alpha_composite(s2.filter(ImageFilter.GaussianBlur(12))); s2=Image.new('RGBA',g.size); s2.paste(P,(400,-6)); g.alpha_composite(s2); save(g.convert('RGB'),'sudoku/card.webp',84)
for n,f,sz in (('desk','desk_1',(900,1575)),('desk-w','w_desk_1',(1600,914))): i=Image.open(T+f+'.png').convert('RGB'); i=i.crop((6,6,i.width-6,i.height-6)); i.thumbnail(sz,Image.LANCZOS); save(i,f'sudoku/{n}.webp',78)
# 서고의 밤 아이콘
g=cover(Image.open(T+'w_library_1.png').convert('RGBA').crop((380,0,964,584)),360,360); glow(g,250,250,190,(255,180,90),170); put(g,'worm_1',62,335,96); put(g,'hero_1',196,470,430); m=Image.new('L',(720,720)); ImageDraw.Draw(m).rounded_rectangle((0,0,719,719),96,fill=255); g.putalpha(m.resize((360,360),Image.LANCZOS)); g.resize((240,240),Image.LANCZOS).save(APP+'seogo/icon.webp',quality=88)
W=Image.new('RGB',(1130,820),'#fff'); [W.paste(Image.open(APP+f'{n}/card.webp').resize((560,273)),((i%2)*565,(i//2)*278)) for i,n in enumerate(('sudoku','seogo','kkachi','bagknight'))]
for i,n in enumerate(('seogo','kkachi','bagknight')): q=Image.open(APP+f'{n}/icon.webp').convert('RGBA').resize((240,240)); W.paste(q,(i*250,565),q)
W.save('see_cards.jpg',quality=88)
