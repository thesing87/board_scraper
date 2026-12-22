"""정식판에서 늘어난 것: 대장 둘, 괴물 둘, 물건 아홉, 부서진 성"""
from toon3 import *
NEW=dict(
 king=('m',1024,1024,"A gigantic fat round green jelly slime king monster, translucent glossy body with a lighter core and bubbles, wearing a big golden crown with red gems on its head, two big smug eyes and a wide fanged grin, small royal red cape collar, three-quarter view facing left, full body"),
 golem=('m',1024,1024,"A huge bulky crystal golem monster, body made of dark blue grey rocks, enormous stone fists, large glowing cyan crystals growing out of its shoulders and back, a small head with two glowing cyan eyes, three-quarter view facing left, standing, full body from head to toe"),
 beetle=('m',768,768,"A stocky chibi horned beetle monster with a shiny dark blue shell covered with glowing cyan crystals, big single horn on its nose, angry little yellow eyes, six short sturdy legs, side view facing left, full body"),
 imp=('g',768,768,"A cute mischievous small purple fire imp demon, chibi proportions, two small curved horns with little flames on the tips, tiny bat wings, pointed tail, big yellow eyes and fanged grin, holding a small round glowing fireball in one raised hand, hovering, three-quarter view facing left, full body"))
def newmobs(seeds): return [J('x_'+k,f"{STY}. {d}. {BG[b]}. Only one character.",s,w,h) for k,(b,w,h,d) in NEW.items() for s in seeds]
ITEMS.clear(); ITEMS.update(
 spear=('m',384,1152,f"A knight's spear, long straight brown wooden shaft with golden rings, a big wide shiny silver leaf-shaped steel spearhead at the very top with a small golden base and a red ribbon. {UP}"),
 frost=('m',384,1152,f"A magical frost spear, long straight dark blue shaft with golden rings, a big wide spearhead made of glowing light blue ice crystal at the very top with a golden base and small ice shards. {UP}"),
 dagger=('m',640,1024,f"A short wide dagger, stubby curved shiny silver blade pointing straight up, golden crossguard, brown leather grip, golden pommel at the bottom. {UP}"),
 fang=('m',640,1024,f"A short wide venom dagger, stubby curved glowing bright green blade shaped like a snake fang pointing straight up with dripping green poison drops, dark purple crossguard, dark leather grip, golden pommel at the bottom. {UP}"),
 thunder=('m',1024,1024,f"A big double-bladed magical thunder battle axe, two wide curved glowing yellow blades crackling with lightning on the left and right at the top, golden center with a blue gem, long dark blue shaft going straight down with a golden pommel. {UP}"),
 venom=('m',768,768,"A magic rune stone: a rounded dark slate grey stone tablet with a big glowing bright green poison drop symbol engraved in the center, single object, front view, centered"),
 clover=('m',768,768,"A shiny green lucky four-leaf clover charm with a golden rim and a small golden ring on top, single object, front view, centered"),
 glass=('m',768,768,"A golden hourglass with glowing light blue sand, thick golden frame, single object, front view, centered"),
 glove=('g',768,768,"A single chunky red leather power gauntlet glove with golden studs and golden trim, making a fist, single object, front view, centered"))
EDIT=dict(
 kingm=('m','x_king_K',"The same slime king monster from the reference image squashed down flat and wide, about to jump, eyes angry, teeth clenched"),
 kingj=('m','x_king_K',"The same slime king monster from the reference image leaping up in the air, body stretched tall, mouth wide open, crown on its head"),
 golemm=('m','x_golem_G',"The same crystal golem from the reference image raising both enormous stone fists high above its head, about to smash the ground, eyes glowing brightly"),
 golems=('m','x_golem_G',"The same crystal golem from the reference image smashing both enormous stone fists down onto the ground in front of it to the left, body bent forward"),
 golemd=('m','x_golem_G',"The same crystal golem from the reference image broken and exhausted, sitting slumped on the ground with its arms hanging down, dim dark eyes, crystals dull"),
 beetlew=('m','x_beetle_B',"The same horned beetle monster from the reference image walking to the left in mid-step, legs in a different position"),
 beetle2=('m','x_beetle_B',"The same horned beetle monster from the reference image charging at full speed to the left, head lowered, horn pointing forward, eyes furious"),
 imp2=('g','x_imp_I',"The same fire imp from the reference image throwing the fireball forward to the left with its arm stretched out, mouth wide open laughing, wings spread, no fireball in the hand"),
 impw=('g','x_imp_I',"The same fire imp from the reference image with its little wings flapped down, still holding the fireball"))
def edits(pick,seeds,only=None): return [J('w_'+k,f"{d}. Keep exactly the same character design, colors, proportions and the same drawing style. Full body completely visible with margin around, {BG[b]}.",s,*((1024,1024) if k[:4] in('king','gole') else (768,768)),[pick[r]]) for k,(b,r,d) in EDIT.items() if not only or k in only for s in seeds]
if __name__=='__main__':
    put('t4a_new',newmobs([1,2,3,4])); put('t4b_item',items([1,2,3])+[j for j in twin('helm',[3,4,5,6],['run2'])])
    for i,n in enumerate(['t4a_new','t4b_item']): os.utime(f'jobs/{n}.json',(3+i,3+i))
