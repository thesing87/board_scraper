"""로컬 AI에게 보낼 그림 주문. 밑그림의 모양·각도·비율은 그대로 두고 재질과 잔손질만 풍부하게"""
import os, re
KEEP = ('Repaint this rough 3D mockup as a finished, premium collectible toy version of the same object. Keep exactly the same object, silhouette, proportions, camera angle and position. '
        'Keep every colour exactly as bright, light and saturated as in the mockup: never darker, never browner, never muted. ')
STYLE = (' Style: high-end stylized 3D game asset, soft chubby shapes, rich believable materials, crisp small modelled details, gentle bevels, bright candy-like pastel colours, very bright flat high-key lighting with almost no shading.'
         ' One single object, complete, on a plain pure white background, no shadow on the ground, no extra objects, no text or letters.')
# 물건마다 더할 것. 잎과 꽃이 잘면 가볍게 줄일 때 뭉개지니 (나무는 4만 면으로도 깨졌음) 큼직한 덩어리로
MORE = {
 'acorn': 'An acorn: smooth polished warm brown nut with faint vertical grain, deeply textured cap of overlapping little scales, short woody stem.',
 'apple': 'A red apple: glossy skin with fine yellow speckles and soft streaks, woody stem in a deep dimple, one green leaf with veins.',
 'armchair': 'A plump mint armchair: soft woven fabric with visible seams and piping, rounded arms, thick seat cushion, a small yellow cushion, a striped blanket over one arm, short turned wooden legs.',
 'bakery': 'A cosy bakery shop: cream siding, pink and white striped fabric awnings, shop window full of breads, wooden door, a giant loaf of bread on the tiled flat roof, small shrubs, pink paved base.',
 'ball': 'A beach ball: glossy inflated vinyl panels in red, white, blue, yellow and orange, visible welded seams, small valve cap.',
 'banana': 'A bunch of ripe bananas: smooth yellow skin with soft ridges and a few brown freckles, dark brown tips and woody shared stem.',
 'basket': 'A pink laundry basket with coloured dots and two handles: moulded plastic with rolled rim, filled with neatly folded soft towels.',
 'berry': 'A strawberry: glossy red skin with many small golden seeds set in tiny dimples, fresh green leafy crown and short stem.',
 'bin': 'A blue pedal bin with a white domed lid and a small smiling face badge: painted metal, rolled rims, chrome pedal, rubber foot ring.',
 'books': 'A stack of five hardcover books in different colours: cloth covers with gold foil trims, layered cream pages, ribbon bookmark, a pair of reading glasses on top.',
 'boot': 'A pair of yellow rubber rain boots with sky blue cuffs and toe caps: glossy rubber, thick ribbed soles, pull loops, small heart badges.',
 'bread': 'A loaf of sandwich bread with a cut face and a small smiling face: golden brown shiny crust, soft porous crumb, one slice cut loose.',
 'broccoli': 'A broccoli floret: the head sculpted as about twenty large smooth puffy solid balls like a vinyl toy, with a very fine grain painted on, no tiny beads and no gaps, thick pale green branching stalk.',
 'bucket': 'A pink toy sand bucket filled with sand: glossy plastic, raised star shapes, thick rim, yellow handle, blue little spade standing in fine grainy sand with a starfish.',
 'bus': 'A green retro city bus: glossy enamel paint, cream window frames with dark opaque blue glass, chrome trim, round headlights, roof vents and rails, light blue bumpers, detailed wheels.',
 'bush': 'A round flowering garden bush: sculpted as about twelve big smooth puffy solid balls of foliage like a vinyl toy, no separate leaves and no gaps, about fifteen simple pink blossoms with yellow centres lying flat on the surface.',
 'busstop': 'A small bus stop shelter: blue corrugated curved roof, cream posts, pink low walls, opaque pale glass panels, wooden slatted bench, round bus sign on a pole, potted flowers, paved base.',
 'cafe': 'A cosy cafe: mint siding, pink trim, brown and white striped awnings, orange arched door, flower boxes, a giant coffee cup with latte art on the flat roof, shrubs, wooden deck base.',
 'camera': 'A pink and cream retro film camera: leatherette grip texture, chrome dials and buttons, big glass lens with coloured reflections and knurled ring, viewfinder, small wrist strap.',
 'can': 'A green watering can with daisies painted on it: enamelled metal, curved yellow handle, long spout with a perforated brass rose, rolled rims.',
 'candy': 'A wrapped candy: red and white swirl hard candy, twisted crinkled glossy wrapper ends.',
 'car': 'A cute red retro compact car: glossy enamel paint, chrome bumpers and trim, round headlights, cream roof, dark opaque blue glass windows, detailed wheels with cream hubcaps.',
 'carrot': 'A fresh carrot: bright orange root with fine horizontal wrinkles and tiny root marks, lush feathery green leaves.',
 'cat': 'A sleeping orange tabby cat curled up in a round loaf: soft short plush fur with darker stripes, closed happy eyes, pink nose and inner ears, small paws with toes, thick striped tail wrapped around, whisker dots.',
 'chair': 'A wooden chair with a pink padded seat: warm honey wood with visible grain, turned legs and stretchers, spindle back with a heart cut-out, stitched fabric cushion.',
 'cheese': 'A wedge of yellow cheese: waxy smooth rind, slightly creamy cut faces with round holes of different sizes and real depth.',
 'clock': 'A pink twin bell alarm clock: glossy enamel case, chrome bells and hammer, cream dial with simple ticks and dark hands under a rim, little round feet.',
 'coffee': 'A low wooden coffee table with mint green legs and a lower shelf: warm planks with visible grain, rounded edges, a few magazines on the shelf.',
 'cone': 'An orange traffic cone with two white reflective bands: slightly matte rubber, thick square base with rounded corners, open top.',
 'cooker': 'A cream round rice cooker with a pink lid and a cute face: glossy ceramic-like body, steam vent, small control panel with buttons, side handles, little feet.',
 'cookie': 'A chocolate chip cookie: golden baked dough with cracks and crumbs, chunky chocolate pieces, colourful candy buttons.',
 'cupboard': 'A yellow kitchen cupboard: painted wood with panelled lower doors, open upper shelves with stacked plates, cups and jars, small brass knobs, crown moulding.',
 'cupcake': 'A cupcake: pleated pink paper cup, swirled creamy frosting with crisp piped ridges, colourful sprinkles, glossy red cherry with stem.',
 'cushion': 'A square orange throw cushion: soft woven fabric, embroidered flower medallion, piped seams, tassels on the four corners, plump and slightly creased.',
 'dino': 'A green baby sauropod dinosaur toy: soft vinyl skin with fine scales, lighter belly, rounded back plates, spots, friendly big eyes, small toenails.',
 'dog': 'A lying shiba puppy, orange and cream: soft plush fur, happy closed eyes, small black nose, perky ears, curled fluffy tail, little paws with toes.',
 'donut': 'A glazed donut: golden baked dough with a pale ring around the middle, thick glossy pink icing with soft drips, colourful sugar sprinkles.',
 'dresser': 'A lavender chest of drawers: painted wood with panelled cream drawer fronts, brass knobs, moulded top and little feet, lace runner on top.',
 'drum': 'A red and cream toy drum: glossy shell, chrome hoops, yellow zigzag cords, tension lugs, taut drum skin, two wooden drumsticks on top.',
 'duck': 'A pale lemon yellow rubber duck: head, body, wings, tail and belly are all one flat light lemon yellow (#FFEE58), slightly greenish rather than orange, no gradient and no orange or brown shading anywhere on the body, smooth soft satin vinyl, only the bill is orange, glossy round eyes, sculpted wings and a small upturned tail, tiny blue bow.',
 'egg': 'A chicken egg: light brown shell with fine pores and small darker speckles, soft satin sheen.',
 'engine': 'A toy steam locomotive, blue boiler, red frame, yellow details: painted wood and metal, brass dome and funnel, spoked blue wheels with connecting rods, cab with a blue roof, red cowcatcher.',
 'fire': 'A red fire engine: glossy enamel paint, white ladder on the roof, blue and red beacon lights, chrome bumper and grille, side shutters, coiled hoses, dark opaque blue glass, detailed wheels.',
 'flower': 'A pink tulip growing out of a small mound of soil: thick satin petals with fine veins, sturdy green stem, two broad curled leaves.',
 'fountain': 'A pink stone garden fountain: ring of hand-cut bricks, two bowls, clear light blue water with ripples and arching solid water jets, small golden ball on top.',
 'frame': 'A framed painting of a sailing boat at sea: thick golden orange wooden frame with carved moulding, painted canvas picture with visible brush strokes, seen as a flat wall picture.',
 'fridge': 'A mint green retro refrigerator: glossy enamel with rounded corners, two doors with chrome handles, rubber seals, small round magnets, little feet.',
 'garland': 'A string of colourful triangular fabric bunting flags hanging in a shallow curve: thick rope, stitched cotton pennants in pastel colours.',
 'gbench': 'A pink wooden garden bench: painted slats with visible grain, curved cast white iron legs and armrests, a folded blue blanket and a small flower pot on the seat.',
 'gift': 'A red gift box with a golden orange satin ribbon and big bow: wrapping paper with small white hearts, crisp folded edges, lid slightly wider than the box.',
 'gnome': 'A garden gnome: tall pink-red pointed hat, big fluffy white beard with sculpted strands, green coat with buttons, brown boots, rosy cheeks and round nose.',
 'grill': 'A round red kettle barbecue grill with open lid: glossy enamel, metal grate with sausages, meat and vegetables on it, wooden handle, three short legs.',
 'guitar': 'An acoustic guitar: glossy orange spruce top with visible grain, dark rosette, bridge, strings, fretboard with inlays, tuning pegs, standing upright.',
 'house': 'A cosy little house: red overlapping roof tiles, cream wooden siding, white window frames with opaque blue glass, shutters, flower boxes, brick chimney, small front porch, garden with shrubs on a grass base.',
 'house2': 'A cosy little house: golden yellow overlapping roof tiles, light blue wooden siding, dormer window, pink brick chimney, pink door with a small porch, flower boxes, white picket fence and shrubs on a grass base.',
 'hydrant': 'A red fire hydrant with a pink round front cap with a smiling face: thick painted cast iron, brass bolts, orange side caps, small chains, pink base ring.',
 'icecart': 'A pink ice cream cart: pink and white striped fabric canopy, giant ice cream cone on top, tubs of ice cream, cones, blue spoked wheels, golden posts, push handle.',
 'jam': 'A jar of strawberry jam: opaque glossy deep red jam in thick glass, red and white checked cloth cover tied with twine, small paper label with a strawberry.',
 'kennel': 'A wooden dog house: red overlapping roof tiles, green plank walls, round doorway with pink frame, soft blue cushion inside, bone sign, food bowl, little plants, pink base.',
 'ketchup': 'A red ketchup squeeze bottle: glossy plastic with soft ribs, white ribbed cap with nozzle, cream label with a tomato picture.',
 'kettle': 'A blue enamel kettle with white polka dots: glossy enamel, curved spout, arched yellow handle, lid with a round knob, chrome rim.',
 'lamp': 'A pink floor lamp: pleated warm yellow fabric shade with trim, slim metal pole with small decorative rings, round weighted base, pull chain.',
 'lemon': 'A lemon: bright yellow dimpled zest skin, pointed nipple tip, small green leaf on a short stem.',
 'light': 'A pink traffic light on a dark pole: three big glossy lenses red, amber and green under dark visors, rounded housing, heavy round base.',
 'melon': 'A round watermelon: glossy light green skin with dark green jagged stripes, short curly stem.',
 'milk': 'A blue and white milk carton: folded gable top with crimped edge, screw cap, cute black and white cow patches, crisp cardboard edges.',
 'mixer': 'A pink stand mixer: glossy enamel body, chrome attachment hub and trim, big brushed steel bowl, wire whisk, speed knob, heavy base.',
 'mower': 'An orange petrol lawn mower: glossy cover with engine and air vents, black folding handle with foam grip, grass bag, chunky treaded wheels.',
 'mug': 'A peach ceramic mug with a blue star band: glossy glaze, thick handle, hot chocolate with marshmallows on top.',
 'mushroom': 'A red mushroom with white raised spots and a cute smiling face on the cream stem: smooth satin cap, soft gills under the cap, a little grass at the foot.',
 'pan': 'A dark frying pan with a sunny side up egg: thick metal with non-stick surface, glossy yolk, crisp egg white edge, wooden handle with rivets.',
 'parasol': 'A pink and white striped garden parasol over a small round table with a drink and two little stools: scalloped fabric canopy, wooden pole, painted wood furniture.',
 'picnic': 'A woven picnic basket with a red and white checked cloth: thick wicker weave, braided arched handle, croissants, buns and a red apple inside.',
 'pig': 'A pink piggy bank: glossy glazed ceramic, round belly, snout, small ears, curly tail, coin slot with a golden coin.',
 'pine': 'A pineapple: golden skin of diamond shaped scales with small spikes, lush crown of blue-green pointed leaves.',
 'plant': 'A leafy potted house plant: many separate thick glossy green leaves with veins, short trunk, dark soil, round cream ceramic pot with a small smiling face.',
 'plate': 'A neat stack of three porcelain plates, pink on top, then lavender and green: glossy glaze, scalloped painted rim with little flowers.',
 'pool': 'A round inflatable paddling pool with three rings in blue, yellow and light blue: glossy vinyl with welded seams, clear light blue water, rubber duck, swim ring and ball floating.',
 'post': 'A red British style mail box with arched top: glossy enamel, cream trim, letter slot with a white envelope, small door with a brass lock, heart on the side, little blue bird on top.',
 'pot': 'A red cooking pot with lid: glossy enamel with small white stars, mint rim, loop handles, wooden lid knob.',
 'pots': 'A terracotta flower pot overflowing with a round bouquet: one solid dome of about sixteen large simple pink, white, orange and yellow blossoms with thick petals, a few big thick leaves, no gaps, hearts painted on the pot.',
 'pudding': 'A caramel custard pudding on a pink scalloped plate: silky yellow custard, shiny dark caramel sauce dripping, whipped cream and a cherry.',
 'robot': 'A pastel tin toy robot, pink, mint and lilac: painted metal panels with rivets, big round eyes, antenna, chest panel with gauge and buttons, jointed arms with claw hands, chunky feet.',
 'rocket': 'A white toy rocket with a red nose and three fins in orange, blue and purple: glossy painted panels with rivets, round porthole with dark opaque blue glass, engine nozzle.',
 'scooter': 'A mint green vintage motor scooter: glossy enamel, chrome trim, round headlight and mirrors, dark red stitched saddle, pink and cream box on the rear rack, spare details on the engine cover.',
 'shelf': 'A pink bookshelf: painted wood with moulded top, many colourful books of different sizes, globe, small plant, vases and boxes, some books leaning.',
 'sign': 'A round blue traffic sign with a white arrow on a striped pole: thick enamelled metal plate with white rim, small round base.',
 'sink': 'A lavender kitchen sink cabinet: painted wood doors with knobs, light worktop, stainless steel sink with tap and running water, dish rack with plates, soap bottle, tiled splashback.',
 'slamp': 'A navy blue vintage street lamp: fluted cast iron post with rings, round warm yellow glowing glass globe in an iron cage, small hanging flower baskets.',
 'slide': 'A playground slide: smooth bright yellow plastic chute with raised sides, red and orange ladder with steps, mint green landing, sturdy round tubes.',
 'slipper': 'A pair of lavender house slippers: soft fluffy felt, quilted insole, stitched edges, a small pink flower on each, rubber soles.',
 'snail': 'A garden snail with a big pink spiral shell: glossy shell with clear spiral grooves, soft yellow body with a wavy foot, two long eye stalks with round eyes, small smile.',
 'soccer': 'A classic soccer ball: white hexagons and black pentagons, slightly grained leather panels with stitched grooves.',
 'sofa': 'A plump blue three seat sofa: soft woven fabric with visible seams and white piping, thick seat and back cushions, button details, one striped pillow, short wooden legs.',
 'stool': 'A round stool with a lime green padded seat and three wooden legs: soft fabric with stitched ring and pom-pom trim, warm wood grain.',
 'stove': 'A red kitchen stove: glossy enamel, black glass cooktop with four burners, oven door with dark opaque window and chrome handle, cream knobs, towel on the handle.',
 'table': 'A rectangular dining table with white turned legs: warm wooden top with visible planks and grain, a narrow cloth runner with fringe.',
 'taxi': 'A yellow taxi: glossy enamel, black and white checker stripe on the doors, taxi roof sign, chrome bumpers and grille, dark opaque blue glass, purple tyres with cream hubcaps.',
 'teddy': 'A sitting brown teddy bear: fluffy plush fur, stitched seams, cream muzzle and paw pads, shiny button eyes, red satin bow at the neck.',
 'tent': 'An orange and white striped ridge tent: heavy canvas with seams and folds, wooden poles, ropes and pegs, open flaps showing a sleeping bag and lantern.',
 'toaster': 'A mint green two slot toaster with two golden slices of toast: glossy enamel, chrome base and lever, dial, rounded corners.',
 'tomato': 'A ripe tomato: glossy red skin with soft lobes, green star shaped calyx and short stem.',
 'tower': 'A round storybook clock tower: blue cone roof with overlapping scale tiles, cream stone brick walls, pink stone rings, big white clock faces, arched door and windows with flower boxes, shrubs at the foot.',
 'trash': 'A green street trash can with a smiling face: ribbed painted metal, domed lid with opening, side handles, recycling badge.',
 'tree': 'A round toy apple tree seen from above at an angle: the crown is made of about fifteen big smooth round puffy balls of bright fresh green packed tightly together like a cloud, no leaves, many shiny red apples sitting on it, short thick light brown trunk with roots at the bottom.',
 'trike': "A child's tricycle, blue frame, purple seat, orange handlebar grips: glossy painted tubes, chunky spoked wheels with treaded tyres, pedals, small bell.",
 'tv': 'An orange retro television with rabbit ear antenna: wooden and glossy plastic case, screen showing a simple green meadow with blue sky, two dials, speaker grille.',
 'tvstand': 'A long low wooden TV cabinet with mint green drawer fronts: warm wood grain, open shelf in the middle, small knobs, short legs.',
 'van': 'A light blue delivery van with a white cargo box: glossy enamel, chrome headlights and bumper, dark opaque blue glass, orange beacon, a picture of a parcel box on the side, detailed wheels with orange hubs.',
 'vend': 'A red vending machine: glossy case, display window with rows of colourful cans and bottles, coin slot and buttons, dispensing flap, little feet.',
 'wagon': 'A pink toy wagon with wooden wheels carrying pumpkins, a melon and vegetables: painted wooden sides, spoked wheels, pull handle.',
 'window': 'A white wooden window with pink curtains, a wall window seen flat: painted view of hills and blue sky behind opaque glass, ruffled fabric curtains with folds, window sill with little flower pots.',
}


def picture(name):
    return KEEP + MORE[name] + STYLE


# 밑그림을 찍은 방향 (라디안: 왼쪽으로 돈 각, 위로 올라간 각). 게임은 위에서 내려다보니 윗면이 보이게 (안 보이는 뒷면은 로컬 AI가 지어내므로, 공은 거의 위에서). 로컬 AI에는 세우지 말고(upright=False) 그림의 자세 그대로
# 만들게 한 뒤 이 각도만큼 되돌림: 저절로 세우게 하면 바닥이 평평하지 않은 것(고양이)이 엉뚱하게 넘어지고 발끝이 잘림
VIEW = {k: (-.3, 1.15) for k in 'ball soccer'.split()} | {k: (-.4, .22) for k in 'window frame garland guitar'.split()} | {k: (-.45, .42) for k in 'lamp sign light slamp flower tv tvstand post fridge cupboard shelf vend tower'.split()} | {k: (-.45, .36) for k in 'drum fountain pool plate hydrant parasol duck tomato'.split()} | {'egg': (-1.35, .4), 'dog': (-.75, .45)}      # 낮게: 위에서만 보이면 AI가 바닥 밑에 기둥이나 발을 지어냄. 달걀은 긴 쪽이 보이게 옆에서
STOOD = {'car': (-.58, 0), 'house': (-.58, 0), 'tree': (0, -.15)}      # 먼저 세워서 만든 둘은 도는 각만. 나무는 밑그림을 고쳐서는 잔잎이 없어지지 않아 글로만 그림 (generate_image에 주문 + STYLE)


HAND = 'plate pool tv'.split()      # 로컬 AI가 끝내 못 만들어 형태를 직접 만든 것 (hand.mjs → hand.py). 다듬기도 필요 없음


def look(name):
    return VIEW.get(name, (-.45, .62))


def view(name):
    return STOOD.get(name) or (look(name)[0], -look(name)[1])


_here = os.path.dirname(os.path.abspath(__file__))
_size = {k: [float(n) for n in v.split(',')] for k, v in re.findall(r"^\s*(\w+): \[([^\]]+)\]", open(os.path.join(_here, 'models', 'sizes.js'), encoding='utf-8').read(), re.M)}
_long = {k: float(v) for k, v in re.findall(r"(\w+): \['[^']+', ([\d.]+)", open(os.path.join(_here, '..', '..', '..', 'app', 'static', 'hole-stages.js'), encoding='utf-8').read())}
size, long = _size.get, _long.get
