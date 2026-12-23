from PIL import Image, ImageDraw
FLOOR=dict(forest=dict(p=(.10,.13,.91,.91),s=(.17,.24,.85,.80),l=(.07,.18,.93,.87)),crystal=dict(p=(.06,.115,.95,.915),s=(.13,.25,.89,.78),l=(.06,.13,.94,.91)),
 ember=dict(p=(.08,.12,.93,.94),s=(.10,.24,.90,.89),l=(.05,.13,.955,.915)),lair=dict(p=(.11,.11,.90,.89),s=(.16,.20,.86,.82),l=(.08,.15,.92,.89)))
if __name__=='__main__':
    S=Image.new('RGB',(1960,1290)); x=0
    for i,(m,d) in enumerate(FLOOR.items()):
        X=i*490
        for a,(x,y,w,h) in dict(p=(0,0,340,604),s=(0,610,400,400),l=(0,1015,486,273)).items():
            im=Image.open(f'raw/m-{m}-{a}.jpg').resize((w,h)); g=ImageDraw.Draw(im); r=d[a]; g.rectangle([r[0]*w,r[1]*h,r[2]*w,r[3]*h],outline=(255,0,0),width=2)
            for k in range(1,10): g.line([k*w/10,0,k*w/10,6],fill=(255,255,255)); g.line([0,k*h/10,6,k*h/10],fill=(255,255,255))
            S.paste(im,(X+x,y))
    S.save('t.jpg',quality=88)
