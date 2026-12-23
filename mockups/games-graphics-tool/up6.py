"""정식 그림 주문 4: 우두머리·고양이 둘째 장면, 복숭아, 까치"""
from up4 import *
MV2=dict(
 queen_a=('queen_1',"Edit the reference image: the queen caterpillar raises its head higher and laughs with its mouth wide open, body squeezed together"),
 candle_a=('candle_1',"Edit the reference image: both candle arms are raised higher up, all candle flames bend to the left, mouth open wide in a roar"),
 boss_a=('boss_3',"Edit the reference image: the wavy dripping bottom of the robe sways to the other side and both sleeves are spread wider apart, the open book floats in front of the chest"),
 cat_a=('cat_1',"Edit the reference image: the running cat's legs are now gathered together under its body in mid gallop, back slightly arched, tail lower"),
 tiger_a=('tiger_1',"Edit the reference image: the running tiger's legs are now gathered together under its body in mid gallop, back slightly arched, tail lower"))
if __name__=='__main__':
    sz=lambda r:1024 if r[:-2] in('queen','candle','boss') else 768
    put('u6a_move',[J2(f'up/toon/{k}',f"{d}. {KEEP}",sz(r),sz(r),n,[f'up/toon/{r}']) for k,(r,d) in MV2.items() for n in (1,2,3)]
      +[J2('up/clay/f7',f"{C}. A round soft pink peach seen from the front, smooth and plain in the middle, only one short soft crease at the very top next to the stem, warm pink skin with a light cream lower part, two small green leaves on top, no green on the skin, {FR}. {BG['g']}.",640,640,n) for n in (5,6,7)]
      +[J2('up/clay/bird',f"{C}. A cute chubby Korean magpie bird flying, side view facing right, glossy black head and back, white belly and white shoulder patch, deep blue wings raised up, long dark blue tail, small black beak, big round shiny black eye with a white glint, small dark feet tucked in, full body, centered. {BG['g']}.",768,768,n) for n in (4,5,6,7)])
    os.utime('jobs/u6a_move.json',(3.5,3.5))
