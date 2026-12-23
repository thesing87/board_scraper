"""정식 그림 주문 2: 고른 그림에서 움직임 장면 만들기 (참고 그림 그대로, 자리와 크기 유지)"""
from up3 import *
KEEP="Everything else stays exactly the same: same character, same colors, same face design, same drawing style, same size, same position in the picture, same flat background."
MOVE=dict(
 hero_a=('hero_1','g',"Edit the reference image: the girl is now walking to the right, her left leg stepping forward and her right leg stretched back, coat swinging"),
 hero_b=('hero_1','g',"Edit the reference image: the girl is now walking to the right, both legs passing close to each other with one foot lifted behind, coat swinging the other way"),
 worm_a=('worm_1','m',"Edit the reference image: the caterpillar arches its body up in the middle like an inchworm, its back forms a high hump, body shorter"),
 bat_a=('bat_1','g',"Edit the reference image: the bat's wings are flapped fully downward, wing tips pointing down below its body"),
 ink_a=('ink_1','g',"Edit the reference image: the ink drop is squashed, a bit wider and shorter like a bouncing jelly, mouth open wider"),
 crane_a=('crane_1','g',"Edit the reference image: the paper crane's wings are flapped down below its body"),
 mimic_a=('mimic_1','g',"Edit the reference image: the monster's mouth is now closed, only the clenched zigzag teeth line is visible, no dark mouth hole"),
 scribe_a=('scribe_1','m',"Edit the reference image: the wavy ghost tail of the robe sways to the other side and the feather quill is lowered a little forward"),
 ember_a=('ember_1','g',"Edit the reference image: the flame tip flickers and bends to the left side, small extra flame tongues"),
 ghost_a=('ghost_1','m',"Edit the reference image: the wavy bottom of the ghost sways to the other side, the mouth is open wider"),
 golem_a=('golem_1','m',"Edit the reference image: the golem is stomping, one leg lifted and one fist raised"))
BIRD=dict(
 bird_mid=('g?',"Edit the reference image: the bird's wings are now spread out flat and horizontal in the middle of a wing beat"),
 bird_down=('g?',"Edit the reference image: the bird's wings are now flapped fully downward, wing tips pointing down beside its body"),
 bird_joy=('g?',"Edit the reference image: the bird sings happily with its beak wide open and its eye closed in a happy curve"),
 bird_scare=('g?',"Edit the reference image: the bird is scared, its eye is very wide and round, beak open"))
if __name__=='__main__':
    put('u4a_move',[J2(f'up/toon/{k}',f"{d}. {KEEP}",768 if r[:-2] in('hero','golem','scribe') else 640,768 if r[:-2] in('hero','golem','scribe') else 640,n,[f'up/toon/{r}']) for k,(r,b,d) in MOVE.items() for n in (1,2,3)]+[J2(f'up/clay/{k}',f"{d}. {KEEP}",768,768,n,['up/clay/bird_1']) for k,(b,d) in BIRD.items() for n in (1,2,3)]); os.utime('jobs/u4a_move.json',(4,4))
    SE=dict(spring="spring: all snow is gone, the tree branch on the upper right is a pink cherry blossom branch in full bloom, fresh green hills, pink forsythia and yellow flowers over the wall, no snow anywhere",summer="summer: all snow is gone, the branch on the upper right has lush deep green leaves, deep green mountains, strong blue sky with tall white clouds, pink hibiscus flowers over the wall, no snow anywhere",autumn="autumn: all snow is gone, the branch on the upper right has orange red maple leaves and ripe orange persimmons, red and golden hills, clear blue sky, fallen maple leaves on the table, no snow anywhere")
    put('u4b_season',[J2(f'up/clay/{p}{k}',f"Edit the reference image: change the season to {d}. Keep exactly the same composition, the same stone wall, the same roof tiles, the same jars, the same wooden table in the same place, the same 3D clay miniature style. No text.",w,h,n,[f'up/clay/{p}winter_1']) for p,w,h in (('',768,1344),('w_',1344,768)) for k,d in SE.items() for n in (1,2)]); os.utime('jobs/u4b_season.json',(5,5))
