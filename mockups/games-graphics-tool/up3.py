"""정식 그림 주문 1: 서고의 밤 물건·우두머리·고양이, 과일 다시, 풍경 밑그림, 목록 카드"""
from up1 import *
T,TE=STY['toon']; C,CE=STY['clay']
I="single object, centered, filling most of the picture, no text, no letters"
RT="pointing exactly to the right, perfectly horizontal, seen flat from the side"
ITEM=dict(
 quill=('m',f"A white feather quill pen with a golden sharp nib, {RT}, nib on the right end"),
 drop=('m',f"A small glossy light blue ink droplet projectile flying to the right, round head on the right and a pointed tail on the left, horizontal"),
 book=('g',"A thick closed red hardcover book with a cream page edge and a small golden label without letters, seen flat from the front, upright"),
 tomeE=('m',"A thick closed royal blue magic tome with golden corners, a golden star emblem and glowing page edge, seen flat from the front, upright"),
 plane=('m',f"A white folded paper airplane, {RT}, nose on the right"),
 stampF=('m',"A big wooden rubber stamp with a round turned wooden handle on top and a wide flat red rubber base at the bottom, standing upright, front view"),
 paperDragon=('m',"The head of a cute white origami paper dragon with small golden horns and a golden crest, folded paper facets, side view facing right, head only"),
 paperBody=('m',"One diamond shaped white origami paper segment with folded facets and a small golden fin on top, front view"),
 blot=('g',"A small glowing round magenta pink magic ink ball with a white hot center"),
 gem1=('m',"A tall slim diamond shaped teal turquoise crystal gem, glossy facets, upright"),
 gem2=('m',"A tall diamond shaped bright green emerald crystal gem, glossy facets, upright"),
 gem3=('g',"A tall diamond shaped hot pink crystal gem, glossy facets, sparkling, upright"),
 tea=('g',"A white porcelain teacup full of warm tea with a little steam, side view"),
 eraser=('g',"A pink rubber eraser in a blue paper sleeve, three-quarter view"),
 magnet=('g',"A red horseshoe magnet with silver tips pointing down"),
 chest=('m',"A small closed wooden treasure chest with golden bands and a golden lock, front view"),
 coffee=('m',"A brown ceramic mug of hot coffee with steam, side view"),
 mark=('g',"A red ribbon bookmark with a golden tassel, vertical"),
 glass=('m',"A round magnifying glass with a golden rim and a wooden handle"),
 shoes=('m',"A pair of soft light blue slippers with white fluffy trim, side view"),
 coat=('m',"A green wool librarian coat with a cream collar and golden buttons, front view, no person"),
 clip=('m',"A shiny silver paper clip with a small teal sparkling star, vertical"),
 lampI=('m',"An old golden brass hand lantern with a bright glowing warm flame inside, front view"),
 penE=('m',"A luxurious dark blue fountain pen with golden rings and a big golden nib, diagonal, nib pointing to the upper right"),
 moonE=('m',"A glowing pale yellow full moon with soft craters, perfectly round"),
 sealE=('m',"A royal golden square seal stamp with a cute golden turtle-shaped handle on top and a red base, front view"),
 pressE=('m',"A small old iron printing press machine with a big screw and a sheet of paper, front view"),
 pot=('m',"A small round blue glass ink bottle with dark ink inside, a cork stopper and a blank cream label, front view"),
 ruler=('m',f"A yellow wooden ruler with short dark tick marks, {RT}, long and flat"),
 leg=('m',f"One long silver metal compass leg like a sharp blade with a golden round hinge on the left end and a sharp point on the right end, {RT}"),
 mail=('m',"A cream paper envelope with a red wax seal and two small white bird wings on its left and right sides, front view"),
 parcel=('m',"A brown paper parcel box tied with a red ribbon and two small white bird wings on its left and right sides, front view"),
 fire=('g',"A small round orange fireball with a yellow hot center"),
 sand=('m',"A small golden hourglass with yellow sand, upright, front view"),
 pencil=('g',f"A short red and blue two-colored pencil, {RT}, sharpened red tip on the right"),
 wax=('g',"A round red wax seal with a simple open book emblem pressed in it"),
 milk=('m',"A small glass bottle full of white milk with a paper cap, front view"),
 coin=('m',"An old round golden coin with a square hole in the center, front view"),
 bag=('m',"A small brown leather money pouch tied with a red string, front view"),
 swampE=('m',"A dark blue ink bottle tipped into a glowing purple ink swamp puddle with bubbles, three-quarter view"),
 compassE=('m',"A big silver drawing compass tool with a golden hinge standing open like an upside down V, front view"),
 key=('m',"One blank square white typewriter key cap with rounded corners, soft grey-blue side below, seen straight from the front, completely blank without any letter"))
ONE="only one character, centered, with a small empty margin around it, full body"
BIG=dict(
 boss=('m',1024,"A huge menacing ink-robed ghost librarian boss, long flowing dark purple ink robe whose bottom dissolves into dripping ink tails, a smooth white Korean mask face with slanted dark eye holes and glowing red pupils, a crown of white feather quills, wide dark sleeves with pale hands, an open book floating in front of the chest, front view, "+ONE),
 queen=('m',1024,"A giant queen bookworm caterpillar boss, big round bright green head with big mischievous eyes, a wide toothy grin, pink cheeks and two long antennae with pink round tips, a golden crown with a red jewel, three fat round green body segments behind her with small feet, three-quarter view facing right, "+ONE),
 candle=('g',1024,"A Korean goblin candlestick boss, a round red dokkaebi goblin head with two small ivory horns, big yellow eyes with angry brows and a grin full of tusks, a lit white candle on top of its head, sitting on a golden candelabra body with two golden arms on the left and right each holding a lit white candle, front view, "+ONE),
 cat=('m',768,"A cute orange tabby library cat with a cream belly and a red collar with a golden bell running, side view facing right, "+ONE),
 tiger=('m',768,"A cute mighty orange Korean folk painting tiger with black stripes, cream belly, big round yellow eyes and a red collar with a golden bell running, side view facing right, "+ONE))
FR2={'f2':('m',"A perfectly round ball-shaped juicy red strawberry with small golden seeds and a short green leafy cap on top, round bottom without a point"),'f7':('g',"A round soft pink peach, warm pink and light cream, a gentle crease and two small green leaves on top, no green on the fruit skin")}
W2=dict(
 library=("toon",1344,768,"A magical old library hall at midnight, tall bookshelves full of colorful old books on the left and right side, a huge round moon window high in the center with moonlight beams, floating candles and glowing dust, dark plum and violet colors, the lower part is an empty dark wooden floor, calm empty center, no characters, no text"),
 desk=("toon",1344,768,"A cozy wooden study desk seen exactly from straight above, warm honey colored wood, on the far left edge a stack of colorful books and a cup of tea, on the far right edge a green banker lamp, a small potted plant, a pencil and an eraser, the whole large center is empty plain wood, soft warm lamp light, no paper, no text"),
 winter=("clay",1344,768,"A peaceful snowy winter day at a traditional Korean hanok courtyard: clear bright blue sky with a few soft fluffy clouds, distant snowy blue mountains in the middle, a persimmon tree branch with orange persimmons and snow reaching in from the upper right, in the lower part a low stone wall with snow-covered dark grey roof tiles and big brown onggi jars with snow on the lids at the left and right, a warm wooden table top runs along the whole bottom edge, bright and airy, calm simple center, no characters, no text"))
CARD=dict(
 card_seogo=('toon',['up/toon/hero_1'],"Key art banner, wide shot: the chibi librarian girl from the reference image with her plum brown bun hair, round glasses and long crimson red coat stands on the right side of a dark magical midnight library and raises her glowing golden lantern, cute mischievous green bookworms, purple bats and blue ink drops with big eyes rush in from the left, a big round moon window behind, dramatic warm light, dark calm lower left corner, no text"),
 card_kkachi=('clay',['up/clay/bird_1'],"Key art banner, wide shot: the cute magpie bird from the reference image with black head, white belly, blue wings and long blue tail flies on the right side above a big wide open glass jar full of whole round fruits, watermelon, yellow melon, peach, tangerines, cherries and an apple, a snowy Korean hanok roof and a bright blue winter sky behind, cheerful soft light, no text"),
 card_bagknight=('toon',['toon/h2_11'],"Key art banner, wide shot: the adventurer boy from the reference image with his green scarf and huge brown backpack holds his sword up on the right side, facing a huge red dragon breathing embers in the background on the left, a dark castle hall with glowing orange lava light, dramatic heroic mood, no text"))
def J2(o,p,w,h,n,ref=None):
    d=dict(out=o+f'_{n}',prompt=p,w=w,h=h,seed=n)
    if ref: d['ref']=[f'out/{r}.png' for r in ref]
    return d
if __name__=='__main__':
    put('u3a_item',[J2(f'up/toon/i_{k}',f"{T}. {d}. {I}. {BG[b]}.",*((1024,384) if k in('ruler','leg') else (512,512)),n) for k,(b,d) in ITEM.items() for n in (1,2)]); os.utime('jobs/u3a_item.json',(1,1))
    put('u3b_big',[J2(f'up/toon/{k}',f"{T}. {d}. {BG[b]}.",w,w,n) for k,(b,w,d) in BIG.items() for n in (1,2,3)]+[J2(f'up/clay/{k}',f"{C}. {d}, {FR}. {BG[b]}.",640,640,n) for k,(b,d) in FR2.items() for n in (2,3,4)]); os.utime('jobs/u3b_big.json',(2,2))
    put('u3c_wide',[J2(f'up/{s}/w_{k}',f"{TE if s=='toon' else CE}. {d}.",w,h,n) for k,(s,w,h,d) in W2.items() for n in (1,2,3)]+[J2(f'up/{s}/{k}',f"{TE if s=='toon' else CE}. {d}.",1216,608,n,r) for k,(s,r,d) in CARD.items() for n in (1,2,3)]); os.utime('jobs/u3c_wide.json',(3,3))
