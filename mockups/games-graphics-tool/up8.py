"""정식 그림 주문 6: 네 계절의 밤"""
from up4 import *
if __name__=='__main__':
    X=dict(winter='1',spring='2',summer='2',autumn='2')
    put('u8_night',[J2(f'up/clay/{p}{k}_night',"Edit the reference image: change it to a calm magical night. Deep navy blue sky full of small stars with one small glowing full moon in the upper left, mountains and wall in dark blue moonlight shadow, a warm golden lantern glow lights the wooden table and the jars in front. Keep exactly the same composition, the same objects, the same wall, the same jars, the same branch and the same wooden table in the same place, the same 3D clay miniature style. No text.",w,h,n,[f'up/clay/{p}{k}_{s}']) for p,w,h in (('',768,1344),('w_',1344,768)) for k,s in X.items() for n in (1,2)])
