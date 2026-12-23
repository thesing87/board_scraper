"""모아 보기: python sheet.py 저장이름 칸수 크기 그림들(out 아래, 별표 가능)"""
import sys, glob
from PIL import Image, ImageDraw
o,c,z=sys.argv[1],int(sys.argv[2]),int(sys.argv[3]); F=[]
for p in sys.argv[4:]: F+=sorted(glob.glob(f'out/{p}.png'))
r=(len(F)+c-1)//c; hh=[]; 
ims=[]
for f in F:
    im=Image.open(f)
    if im.mode=='RGBA': b=Image.new('RGBA',im.size,'#6b7a94'); b.alpha_composite(im); im=b
    im=im.convert('RGB'); im.thumbnail((z-4,z)); ims.append(im)
rows=[max(i.height for i in ims[k*c:k*c+c])+13 for k in range(r)]
W=Image.new('RGB',(c*z,sum(rows)),'#fff'); d=ImageDraw.Draw(W)
for i,im in enumerate(ims):
    x,y=i%c*z,sum(rows[:i//c]); W.paste(im,(x,y)); d.text((x+2,y+rows[i//c]-13),F[i].replace('\\','/').split('/')[-1][:-4],fill=0)
W.save(f'see_{o}.jpg',quality=85); print(len(F),W.size)
