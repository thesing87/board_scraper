"""둘째 묶음(번개 봉우리·눈꽃 고원)의 그림 주문: 새 친구 다섯(첫 모습을 고른 뒤 그 그림을 ref로 자란 모습), 영웅 둘, 먹구름단 넷과 대장 둘, 지도 넷, 번개 바위·눈사람.
output/art_tool에서 python jobs3.py [first foes heroes maps icons grown acts]. 처음 다섯 묶음을 고른 뒤 PICK에 적고 grown·acts"""
import json, os, sys
from jobs import A, F, G, I, KEEP, M, END, SPRING, P, R, sketch, FIELDS
from roads import MAPS
FIRST = dict(   # 첫 모습
 quill=('m', "a tiny round baby hedgehog creature, cream colored face and belly, its back quills are short golden orange sunbeams and sunflower petals, rosy cheeks, tiny paws, happy smile, standing"),
 duck=('m', "a tiny baby river duck creature with a teal blue head, spiky swept back crest made of water drops, white fluffy belly, small coral beak, stubby wings raised happily, standing in a tiny splash of water"),
 fly=('m', "a chubby baby firefly creature with a dark indigo round body, two small see-through lavender wings, a big glowing yellow lantern ball as its tail with one tiny lightning mark, two curly antennae, shy smile"),
 hare=('m', "a tiny chubby snow hare creature like a white snowball, short round ears with icy blue tips, big fluffy blue feet, a snowflake mark on its forehead, small blue mitten paws, cheerful, standing"),
 glide=('m', "a small flying squirrel creature with mint green and cream fur, arms spread wide with leaf shaped green gliding skin between arms and legs, big fluffy tail curled like a wind swirl, playful smile"))
FOES = dict(
 beetle=('g', "a stubborn round beetle creature with a big shiny violet dome shell like a shield with a yellow lightning bolt mark, short thick horn, tiny legs, angry eyes peeking under the shell"),
 bat=('m', "a naughty little bat creature made of dark teal whirlwind, wide ragged green-grey wings spread open, big pointed ears, one small fang, mischievous angry eyes, flying"),
 ball=('m', "a grumpy rolling snowball creature, a big round dirty-white snowball body with bits of twigs and pebbles stuck in it, angry thick eyebrows, tiny feet, motion pose"),
 jelly=('m', "a gloomy floating jellyfish creature of sleet, see-through icy blue umbrella body full of frozen raindrops, icicle tentacles, cold sleepy angry eyes"),
 boar=('g', "a gigantic thunder boar monster boss, dark navy storm cloud fur, huge golden lightning shaped tusks, crackling yellow mane of lightning along its back, furious glowing eyes, ready to charge"),
 mammoth=('m', "a gigantic woolly mammoth elephant monster boss, one long thick elephant trunk hanging down in the middle of its face and curling up at the tip, two huge curved ice crystal tusks, big floppy elephant ears, long shaggy white and icy blue fur, glowing blue angry eyes, four heavy legs, snowflakes around"))
KIDS = dict(
 uru=('g', "a cheerful boy hero about eleven years old in a purple hooded raincoat shaped like a storm cloud with a small yellow lightning badge, messy black hair, yellow boots, a big round red and gold drum hanging in front of him, holding two drumsticks, confident pose"),
 sobok=('m', "a gentle girl hero about eleven years old in a sky blue padded winter coat with white fluffy trim, white knit hat with two pompoms, long silver-grey braid, red mittens, brown boots, holding a big round snowball, warm smile"))
ICONS = dict(
 rod=('g', "one small dark violet rock with a tall bright yellow lightning shaped crystal growing on top, tiny sparks"),
 snowman=('m', "one chubby cute snowman with a red scarf, a carrot nose, twig arms spread wide to block the way, a small blue bucket hat"))
FIELDS.update(
 m5=(('#8f8fc4', '#e6dccb'), "a magical floating thunder mountain above purple storm clouds: one long zigzag road of pale cream stone winding down the mountain, lavender grass and violet rock ledges, tall yellow lightning crystals and dark violet pointed rocks only along the left and right edges, small yellow flowers, dramatic purple sky with soft light." + SPRING),
 m6=(('#7d86bd', '#e3d8c6'), "a magical floating thunder valley above dark violet storm clouds: roads of pale cream stone, one road comes from the top and one side road comes in from the left edge, blue violet grass, glowing yellow lightning crystals, copper lightning rods and old stone lanterns only along the left and right edges, soft golden glow." + SPRING),
 m7=(('#dbeefb', '#a9bfd6'), "a magical snowy plateau on a floating island: two separate roads of blue-grey stone that split at the top and never touch until the bottom, soft white snow field, snow covered pine trees, small ice crystals and warm little lantern lights only along the left and right edges and in the middle of the upper ring one frozen pond, bright cold morning light." + SPRING),
 m8=(('#c5dcf5', '#8fa8c9'), "a magical snowy ice valley on a floating island at twilight: one road of blue-grey stone that makes a big loop and crosses itself, soft pale blue snow, big clear ice crystals, snow covered pine trees and small igloo houses only along the left and right edges, green and pink aurora light glow." + SPRING))
NEW = ('m5', 'm6', 'm7', 'm8')
PICK = dict(quill=2, duck=2, fly=2, hare=2, glide=1, uru=2, sobok=2)   # 고른 첫 모습: 이름 → 번호
GROWN = dict(
 quill2="a young hedgehog creature, cream face and belly, a big round fan of long pointed golden orange sunbeam quills on its back, small sunflower behind one ear, brave smile, standing on two legs",
 quill3="a mighty big hedgehog creature with very long straight blazing golden white sunbeam spikes like bright spears on its back, a sun disc emblem on its chest, amber fur, proud fierce smile",
 quill4="a lovely big hedgehog creature whose whole back is a giant blooming sunflower with many golden petals, green leaf cape, brown seeds pattern, warm gentle smile",
 duck2="a young river duck creature with a glossy teal blue head and long spiky water crest, white chest, blue wing feathers with raindrop patterns, coral beak, surfing on a small puddle splash, brave look",
 duck3="a powerful big river duck creature with deep ocean blue feathers, wings spread wide like crashing waves with white foam tips, tall wave shaped crest, standing on a curling wave, fierce happy eyes",
 duck4="an elegant big river duck creature with pale lilac and misty grey-blue feathers, a long flowing cloak of soft white fog around it, small glowing dew drops on its crest, calm half closed eyes",
 fly2="a young firefly creature with dark indigo body and yellow stripes, four bigger lavender see-through wings, a large bright yellow glowing thunder lantern ball tail, longer lightning shaped antennae, eager smile, flying",
 fly3="a powerful big firefly knight creature with dark navy armor shell, a huge crackling golden thunder ball glowing at its tail, sharp lightning antennae, strong wide wings, bold eyes, flying",
 fly4="a graceful big firefly fairy creature with midnight blue and violet body, wings sparkling like a starry night sky, two soft glowing star shaped lantern balls on its tail, gentle smile, flying",
 hare2="a young snow hare creature with long white ears with icy blue tips, thick fluffy white fur, strong big blue ice boots feet, snowflake mark on its forehead, jumping high in the air with a grin",
 hare3="a mighty big snow hare creature with heavy blue glacier ice armor on its fists and feet, long ears like icicles, white thick mane, strong legs, landing pose, bold eyes",
 hare4="a big snow hare creature whose long ears and fur flow like a swirling blizzard, scarf of snowflakes, pale blue and white fur, dancing pose, bright smile",
 glide2="a young flying squirrel creature with mint green and cream fur, wide leaf shaped gliding wings, longer swirling wind tail, holding a curved green leaf boomerang, brave grin, gliding pose",
 glide3="a powerful big flying squirrel creature with emerald green fur, huge gliding wings like sharp leaves with white typhoon swirl patterns, three leaf boomerangs spinning around it, fierce grin",
 glide4="a cheerful big flying squirrel creature with mint green and cream fur, carrying a big round light yellow cloth bundle tied on its back full of blue raindrops and acorns, small traveler scarf, happy closed eyes smile")
ACTS = dict(uru2=('uru', 'g', "The same boy hero in the same purple storm cloud raincoat, now beating his big red and gold drum hard with both drumsticks raised high, yellow lightning sparks and round sound waves bursting from the drum, excited shout, dynamic action pose"),
 sobok2=('sobok', 'm', "The same girl hero in the same sky blue winter coat and white knit hat, now throwing both arms up high with sparkling snow swirling around her, joyful shout, dynamic action pose"))
def sets():
    S = dict(first=[dict(out=f'{P}{k}1_{i}', prompt=A + p + F + G[g], w=640, h=640, seed=i) for k, (g, p) in FIRST.items() for i in (1, 2, 3, 4)],
     foes=[dict(out=f'{P}{k}_{i}', prompt=A + p + F + G[g], w=640, h=640, seed=i) for k, (g, p) in FOES.items() for i in (1, 2, 3)],
     heroes=[dict(out=f'{P}{k}_{i}', prompt=A.replace('creature design for a cute monster raising RPG', 'human hero design for a cute monster raising RPG') + p + F + G[g], w=640, h=640, seed=i) for k, (g, p) in KIDS.items() for i in (1, 2, 3, 4)],
     icons=[dict(out=f'{P}{k}_{i}', prompt=I + p + ", only one, centered, with a small empty margin around it, " + G[g], w=512, h=512, seed=i) for k, (g, p) in ICONS.items() for i in (1, 2, 3)],
     maps=[dict(out=f'{P}{k}_{i}', prompt=KEEP + M + FIELDS[k][1] + END, ref=[f'ref/skyisle_{k}.png'], w=768, h=1664, seed=i) for k in NEW for i in (1, 2, 3, 4)])
    S['mammoth'] = [{**j, 'out': f"{P}mammoth_{j['seed'] + 3}"} for j in S['foes'] if 'mammoth' in j['out']]
    if PICK:
        S['grown'] = [dict(out=f'{P}{k}_{i}', prompt=A + R + p + F + G['m'], ref=[f'out/{P}{k[:-1]}1_{PICK[k[:-1]]}.png'], w=640, h=640, seed=i) for k, p in GROWN.items() for i in (1, 2, 3)] + [dict(out=f'{P}{k}_{i}', prompt=A + p + F + G['m'], w=640, h=640, seed=i) for k, p in GROWN.items() for i in (4, 5, 6)]      # 뒤의 셋은 닮을 그림 없이 (첫 모습과 너무 닮으면)
        if 'uru' in PICK: S['acts'] = [dict(out=f'{P}{k}_{i}', prompt=A + p + F + G[g], ref=[f'out/{P}{r}_{PICK[r]}.png'], w=640, h=640, seed=i) for k, (r, g, p) in ACTS.items() for i in (1, 2, 3, 4)]
    return S
if __name__ == '__main__':
    for k in NEW: sketch(k)
    S = sets()
    for s in sys.argv[1:] or S:
        json.dump(S[s], open(f'jobs/sky3_{s}.tmp', 'w', encoding='utf-8'), ensure_ascii=False); os.replace(f'jobs/sky3_{s}.tmp', f'jobs/sky3_{s}.json'); print(s, len(S[s]))
