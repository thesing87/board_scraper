import style
POSE=dict(
 idle="standing relaxed but ready in idle stance, knees slightly bent, sword held low in front hand",
 run1="running fast to the right in a wide stride, front leg stretched far forward with heel about to touch the ground, back leg stretched far behind, body leaning forward, scarf streaming behind to the left, gripping the short straight sword in his rear hand",
 run2="running fast to the right, mid-stride passing pose, one leg straight under the body on the ground, the other knee lifted high and bent, body slightly raised, scarf streaming behind to the left, gripping the short straight sword in his rear hand",
 run3="running fast to the right, airborne leap moment of the run cycle, both feet off the ground, legs spread wide, scarf streaming behind to the left, gripping the short straight sword in his rear hand",
 wind="attack wind-up, twisting back with the sword raised high above and behind his head with both hands, weight on the back foot, fierce shouting face, about to strike to the right",
 slash="lunging forward to the right in a powerful sword slash, sword arm fully extended horizontally to the right with the blade pointing right, front knee deeply bent, back leg stretched, fierce shouting face",
 after="end of a downward sword slash to the right, crouching low, blade pointing down to the lower right near the ground, scarf whipping",
 roll="curled up into a tight ball doing a forward dodge roll in mid-air, knees tucked to the chest, head down, backpack outside",
 hurt="being hit and knocked backward to the left, body arched back, eyes squeezed shut in pain, arms flung forward, off balance",
 down="lying flat on his back on the ground, defeated and dizzy, eyes as swirls, sword dropped beside him")
def pose(s,ref,k,seed=1,out=None,who='the same boy character'):
    return dict(out=out or f'{s}/p_{k}_{seed}',ref=[ref],seed=seed,w=768,h=768,prompt=f"Redraw {who} from the reference image in a new action pose: {POSE[k]}. Keep exactly the same character design, face, hair, outfit, colors, body proportions, head size, and the same drawing style. The scarf is entirely green, the brown backpack always has the rolled red blanket on top, the sword is short, straight and silver. Side three-quarter view facing right. Full body completely visible with margin around, {style.BG['m']}.")
POSE['pass']="frozen in the middle of a running step: standing on one leg that is straight and vertical directly under his body, the other knee raised up in front at hip height with that foot hanging down, both feet close together under the body, torso upright, sword held in the front hand pointing right, scarf streaming behind to the left"
POSE['idle1']="standing relaxed but ready in idle stance, only one sword in total, held in the front hand on the right side with the blade pointing down to the right, the other hand is an empty fist, confident smile"
POSE['slash1']="lunging forward to the right in a powerful sword slash, only one sword in total, the front arm fully extended horizontally to the right with the blade pointing right, the other hand is an empty fist behind him, front knee deeply bent, fierce shouting face"
POSE['hurt1']="being hit and knocked backward to the left, body arched back, eyes squeezed shut in pain, only one sword held in the front hand, the other hand empty and flung up, off balance"
