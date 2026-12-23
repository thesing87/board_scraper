"""정식 그림 주문 5: 까치 날갯짓·표정(bird_4에서), 복숭아, 까치 카드"""
from up4 import *
B=dict(
 mag_mid="Edit the reference image: the bird's wings are now stretched out straight backward and flat, horizontal, in the middle of a wing beat, feet tucked in under the belly",
 mag_down="Edit the reference image: the bird's near wing is now flapped fully downward, the wing hangs down in front of the white belly with its feathers pointing down, no wing above the back, feet tucked in",
 mag_up="Edit the reference image: the bird is now flying, its small feet are tucked in close under the belly, wings raised high",
 mag_joy="Edit the reference image: the bird is very happy, its eye is closed in a white happy upward curve, the beak is wide open singing",
 mag_glad="Edit the reference image: the bird is happy, its eye is closed in a white happy upward curve, the beak stays closed",
 mag_scare="Edit the reference image: the bird is shocked, its eye is much bigger and very round with a tiny pupil, the beak is wide open")
if __name__=='__main__':
    put('u7_bird',[J2(f'up/clay/{k}',f"{d}. {KEEP}",768,768,n,['up/clay/bird_4']) for k,d in B.items() for n in (1,2,3)]
      +[J2('up/clay/f7',f"{C}. A perfectly round soft pink peach, warm pink skin with a very soft blurry airbrushed blush fading to pale peach, no hard lines, no two-tone band, one tiny soft dimple at the top next to the stem, two green leaves on top, {FR}. {BG['g']}.",640,640,n) for n in (8,9,10,11)]
      +[J2('up/clay/card_kkachi',f"{CE}. Key art banner, wide shot: the cute chubby magpie bird from the reference image with a black head, white belly, deep blue wings and tail flies with spread wings on the right side and drops a small red cherry, looking at a big wide open glass jar on the left full of whole round fruits, watermelon, yellow melon, peach, tangerines, cherries and an apple, a snowy Korean hanok roof and a bright blue winter sky behind, cheerful soft light, no text.",1216,608,n,['up/clay/bird_4']) for n in (4,5,6)])
    os.utime('jobs/u7_bird.json',(4.5,4.5))
