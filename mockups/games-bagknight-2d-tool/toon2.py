"""또렷한 만화로 게임 전체를 그리는 주문서"""
import json, os, sys
import style
S='toon'; BG=style.BG; STY=style.STY[S]; ENV=style.ENV[S]
IT="Polished casual mobile action game item art, chunky simplified shapes, extra thick dark navy outline around the silhouette, flat bright candy colors with one clean cel shadow tone and glossy highlights, crisp vector-like 2D cartoon"
def J(out,prompt,seed,w=768,h=768,ref=None):
    d=dict(out=f'{S}/{out}_{seed}',prompt=prompt,w=w,h=h,seed=seed)
    if ref: d['ref']=[r if '/' in r and r.startswith('out') else f'out/{S}/{r}.png' for r in ref]
    return d
def put(name,jobs):
    json.dump(jobs,open(f'jobs/{name}.tmp','w',encoding='utf-8'),ensure_ascii=False); os.replace(f'jobs/{name}.tmp',f'jobs/{name}.json'); print(name,len(jobs),'장')
UP="A single object, standing perfectly vertical and upright, straight, not tilted, seen flat from the side, centered, filling the height of the picture"
ITEMS=dict(      # 이름: (배경, 너비, 높이, 글)
 sword=('m',512,1024,f"A knight's short steel sword with a wide shiny silver blade pointing straight up, golden crossguard with a small round blue gem, brown leather grip, round golden pommel at the bottom. {UP}"),
 flame=('g',512,1024,f"A magical flame sword, wide glowing orange and yellow blade pointing straight up wrapped in stylized red-orange fire, golden crossguard with a red gem, dark leather grip, round golden pommel at the bottom. {UP}"),
 axe=('m',1024,1024,f"A big double-bladed battle axe, two wide curved shiny steel blades on the left and right at the top, golden center with a red gem, long brown wooden shaft going straight down with a golden pommel. {UP}"),
 bow=('m',384,1152,f"A hunter's wooden recurve bow, strongly curved polished brown wood with golden tips and a green wrapped leather grip in the middle, the curved wood bulging to the right side, a thin straight cream bowstring on the left side running vertically from top tip to bottom tip, no arrow. {UP}"),
 icebow=('m',384,1152,f"A magical ice bow, strongly curved bow made of glowing light blue ice crystals with golden tips and a golden grip in the middle, the curved ice bulging to the right side, a thin straight white bowstring on the left side running vertically from top tip to bottom tip, no arrow. {UP}"),
 staff=('g',384,1152,f"A fire mage staff, long straight brown wooden staff, golden claw at the top holding a big round glowing red-orange fire orb, golden rings on the shaft. {UP}"),
 bolt=('m',384,1152,f"A lightning mage staff, long straight dark blue staff, golden claw at the top holding a big round glowing yellow electric orb with small lightning sparks, golden rings on the shaft. {UP}"),
 shield=('m',1024,1024,"A royal knight's heater shield, bright blue field with a big golden cross and a golden lion-less plain round boss in the center, thick golden rim, glossy, front view, single object, centered"),
 stone=('m',768,768,"A grey rectangular whetstone sharpening stone block with a chamfered shape, lighter grey top surface with a shiny sparkle, tied with a small brown leather strap, single object, three-quarter view, centered"),
 fire=('g',768,768,"A magic rune stone: a rounded dark slate grey stone tablet with a big glowing red-orange flame symbol engraved in the center, single object, front view, centered"),
 ice=('m',768,768,"A magic rune stone: a rounded dark slate grey stone tablet with a big glowing cyan snowflake symbol engraved in the center, single object, front view, centered"),
 storm=('m',768,768,"A magic rune stone: a rounded dark slate grey stone tablet with a big glowing yellow lightning bolt symbol engraved in the center, single object, front view, centered"),
 boots=('m',768,768,"A pair of green leather adventurer boots with golden trim and small white feathered wings on the ankles, single object, side view, centered"),
 potion=('g',768,768,"A round glass potion bottle filled with bright red liquid with bubbles, a cork stopper, a small golden label tag, single object, front view, centered"),
 ruby=('g',768,768,"A big faceted glowing red ruby gem in a cut heart-like diamond shape with a thin golden setting, single object, front view, centered"),
 heart=('g',768,768,"A glossy plump red heart, game life icon, single object, front view, centered"),
 gem=('m',768,768,"A glossy light blue diamond crystal gem, tall faceted shape, game currency icon, single object, front view, centered"),
 skull=('m',768,768,"A cute but menacing horned dragon skull icon, ivory white bone with dark eye sockets, single object, front view, centered"),
 bag=('m',768,768,"A plump brown leather adventurer backpack with a golden buckle and a rolled red blanket on top, single object, front view, centered"),
 chest=('m',768,768,"A closed wooden treasure chest with golden metal bands and a big golden lock, single object, front three-quarter view, centered"),
 chest2=('m',768,768,"An open wooden treasure chest with golden metal bands, lid open, overflowing with gold coins and shining light, single object, front three-quarter view, centered"))
def items(seeds,only=None): return [J('i_'+k,f"{IT}. {d}. {BG[b]}.",s,w,h) for k,(b,w,h,d) in ITEMS.items() if not only or k in only for s in seeds]
PROP=dict(
 column=('m',768,1024,"A short broken ancient grey-green stone column stump covered with ivy and moss, small ferns at the base, single object, front view slightly from above, centered"),
 cluster=('m',768,1024,"A cluster of huge glowing cyan and violet crystals growing out of a dark blue rock base, single object, front view slightly from above, centered"),
 brazier=('g',768,1024,"A tall black iron fire bowl brazier on a carved dark stone pedestal, filled with glowing orange embers but without flames, single object, front view slightly from above, centered"),
 torch=('g',768,768,"A black iron wall torch holder with a wooden torch stick, unlit without flame, single object, front view, centered"),
 lamp=('m',768,768,"A wall lantern: a glowing cyan crystal shard held by a dark iron bracket, single object, front view, centered"),
 door_forest=('m',768,1024,"A closed arched wooden double door with iron hinges set in a thick grey-green mossy stone arch frame with ivy, the whole door and stone frame as one object, straight front view, centered"),
 door_crystal=('g',768,1024,"A closed arched dark blue stone door with a glowing cyan rune line, set in a thick blue rock arch frame with small violet crystals, the whole door and stone frame as one object, straight front view, centered"),
 door_ember=('g',768,1024,"A closed arched black iron door with rivets and a glowing orange keyhole, set in a thick dark brick arch frame, the whole door and stone frame as one object, straight front view, centered"))
def props(seeds,only=None): return [J('q_'+k,f"{IT}. {d}. {BG[b]}.",s,w,h) for k,(b,w,h,d) in PROP.items() if not only or k in only for s in seeds]
HERO=dict(
 helm="a cute chibi knight boy, big head completely covered by a round shiny steel knight helmet with a dark visor slit where two bright eyes shine through, a big fluffy red plume crest on top of the helmet, a big red scarf with two tails fluttering behind him, silver chest plate over a dark blue tunic with gold trim, steel gauntlets, brown leather belt with a gold buckle, beige trousers, sturdy steel boots",
 girl="a cute heroic chibi adventurer girl, big head, long bright orange hair tied in a very high ponytail with a yellow ribbon, freckles, bright green eyes, a confident grin, a short sky blue scarf fluttering behind her, dark green tunic with gold trim, brown leather belt with a gold buckle, beige trousers, sturdy brown leather boots, brown leather gloves")
TAIL="a huge overstuffed brown leather backpack with a rolled red blanket on top"
def heroes(seeds): return [J('d_'+k,f"{STY}. Draw a new character in exactly the same drawing style, the same body proportions, the same head size and the same pose as the reference image: {d}, {TAIL}. No sword, no weapon, both hands are empty closed fists, the front hand held forward on the right side. Standing idle, three-quarter view facing right, full body from head to toe. {BG['g' if k=='helm' else 'm']}. Only one character, centered, with empty margin around it.",s,1024,1024,['h2_11']) for k,d in HERO.items() for s in seeds]
BARE="Edit the reference image: remove the sword completely. The hand that held the sword becomes an empty closed fist in exactly the same place. Everything else stays exactly the same: same character, same pose, same face, same drawing style, same size and position, same flat background."
SRC=dict(idle='h2_11',run1='p_run1_22',run2='p_pass_31',run3='p_run3_22',wind='p_wind_22',slash='p_slash_22',after='p_after_22',roll='p_roll_22',hurt='p_hurt_22',down='p_down_22')
def bare(seeds,only=None): return [J('n_boy_'+k,BARE,s,1024 if k=='idle' else 768,1024 if k=='idle' else 768,[f]) for k,f in SRC.items() if not only or k in only for s in seeds]
MOB=dict(
 goblinw=('m','goblin2',"The same goblin from the reference image walking to the left in mid-step, one leg forward and one leg back, the spiked club resting on his shoulder, sneaky grin"),
 bonesw=('m','bones1',"The same skeleton warrior from the reference image walking to the left in mid-step, one leg forward and one leg back, sword and shield held low"),
 shroomw=('g','shroom2',"The same mushroom monster from the reference image leaning to the other side, waddling, one foot lifted, no spores"),
 dragonm=('g','dragon31',"The same red dragon from the reference image roaring with its mouth wide open to the left, neck stretched forward, glowing embers inside the throat, no fire coming out, wings raised"),
 dragonf=('g','dragon31',"The same red dragon from the reference image flying in the air, both huge wings spread wide open to the left and right, legs tucked under the body, looking down to the left"),
 dragond=('g','dragon31',"The same red dragon from the reference image dizzy and exhausted, sitting slumped with its head hanging low, spiral dizzy eyes, tongue sticking out, wings drooping down to the ground"))
def mobs(seeds,only=None): return [J('w_'+k,f"{d}. Keep exactly the same character design, colors, proportions and the same drawing style. Full body completely visible with margin around, {BG[b]}.",s,*((1024,1024) if 'dragon' in k else (768,768)),[r]) for k,(b,r,d) in MOB.items() if not only or k in only for s in seeds]
if __name__=='__main__':
    put('t1_hero',heroes([1,2,3,4])); put('t2_bare',bare([1,2])); put('t3_item',items([1,2])); put('t4_prop',props([1,2])); put('t5_mob',mobs([1,2]))
