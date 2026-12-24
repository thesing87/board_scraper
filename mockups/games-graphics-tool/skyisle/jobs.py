"""구름섬 날씨지기 그림 주문 (FLUX.2 klein, output/art_tool의 worker.py가 그림). python jobs.py [묶음 이름…]. output/art_tool에서 돌림
첫 모습(n_w_*)은 시안 때 뽑은 것이고, 자란 모습은 그 그림을 ref로 주어 같은 친구로 보이게 함. 포켓몬 이름은 쓰지 않고, 떠오르는 것이 나오면 다시 뽑음"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PIL import Image, ImageDraw
from roads import MAPS, GOAL, GOALS, smooth
A = "Original creature design for a cute monster raising RPG, official character artwork, clean thin dark ink outline, simple rounded iconic shapes, big expressive eyes, two or three flat main colors with soft watercolor cel shading, bright and friendly, Japanese anime game illustration. "
F = ", front view slightly from above, full body, only one, centered, with a small empty margin around it, "
G = dict(m="isolated on a completely flat solid pure magenta background, #FF00FF, no ground, no cast shadow, no text", g="isolated on a completely flat solid pure green background, #00FF00, no ground, no cast shadow, no text")
R = "Same art style and the same creature family as the reference image, but grown up and evolved into a new bigger form: "
OUT = 'out/defense/'
FRIENDS = dict(   # 이름: (바탕, 닮을 그림, 글)
 sun4=('m', 'n_w_sun2_2', "a noble lion creature of the sunset, deep coral orange and violet pink fur, long flowing mane like evening clouds with golden edges, a glowing half sun crest on its forehead, calm smile, standing on four legs"),
 rain2=('m', 'n_w_rain_2', "a bigger snail creature with a tall glossy deep blue shell shaped like two stacked raindrops, a bigger grey-blue rain cloud with falling drops floating above it, pale blue body, big eyes on stalks, brave smile"),
 rain3=('m', 'n_w_rain_2', "a mighty big snail creature with a huge deep blue spiral shell made of swirling waterfall waves with white foam, a big dark rain cloud above, strong pale blue body, proud eyes on stalks"),
 rain4=('m', 'n_w_rain_2', "an elegant big snail creature with a translucent aqua and lilac pearl shell like a giant dew drop with a soft rainbow shine inside, necklace of small dew drops, pale lilac body, gentle eyes on stalks, no cloud"),
 bolt2=('m', 'n_w_bolt_2', "a young goat creature with charcoal fur, longer bright yellow zigzag lightning horns, yellow hooves, thick fluffy white wool collar, a small spark on its tail, standing on four legs, brave look"),
 bolt3=('m', 'n_w_bolt_2', "a powerful big ram creature with dark charcoal fur, enormous golden curled lightning bolt horns crackling with sparks, thick storm-cloud wool mane, golden hooves, standing proudly on four legs"),
 bolt4=('m', 'n_w_bolt_2', "a graceful big goat creature with charcoal fur, tall antler-like branching yellow lightning horns, a ring of small floating thunder orbs around its neck, lavender white fluffy wool body, standing on four legs"),
 snow2=('m', 'n_w_snow_2', "a young white snow owl with a taller snowflake feather crest, longer icy blue wing tips half spread, frost scarf, sharp calm eyes, standing"),
 snow3=('m', 'n_w_snow_2', "a majestic big snow owl whose wings are made of clear blue ice crystals spread wide, icicle crown crest, white chest, piercing blue eyes"),
 snow4=('m', 'n_w_snow_2', "a beautiful big snow owl with wide round wings full of snowflake patterns, a giant snowflake shaped tail fan behind it, soft pink and icy blue feather tips, gentle eyes"),
 wind2=('m', 'n_w_wind_2', "a young slim ferret creature with mint green fur, two big spiral whirlwind tails, white swirl marks on cheeks, long leaf scarf blowing in the wind, dashing pose"),
 wind3=('m', 'n_w_wind_2', "a powerful big ferret creature with teal green fur, its lower body is a spinning green tornado, white swirl marks, sharp grin, arms ready like blades of wind"),
 wind4=('m', 'n_w_wind_2', "a gentle big ferret creature with mint green fur, wearing a cape of leaves and small white flowers, long soft tail like a breeze with petals, holding a tiny pan flute, calm smile"))
FOES = dict(
 spark=('g', "a tiny fast naughty spark bug creature, round navy blue body with bright yellow stripes, jagged yellow lightning antennae, tiny legs, small grey storm cloud on its back, cheeky angry eyes"),
 frog=('g', "a mischievous frog creature with a dark blue body made of puddle water, wearing a broken lotus leaf as a hat, wide grumpy mouth, crouching ready to jump"),
 parasol=('m', "a grumpy walking mushroom creature with a big burning orange sun-patterned parasol cap, glowing warm yellow gills, small tan body with stubby legs, sweating angry face"),
 stack=('m', "a big heavy storm cloud monster made of three dark grey clouds stacked like a tower, one grumpy face with angry eyes on each cloud, small lightning sparks, two stubby legs"),
 turtle=('m', "a gigantic old swamp turtle monster boss, deep blue-green shell like a rainy hill covered with moss and mushrooms, dark rain cloud raining over the shell, glowing teal angry eyes, heavy legs"))
KID = dict(kid2=('g', 'n_w_kid_1', "The same girl hero in the same yellow raincoat and navy boots, now throwing her big red kite up into the sky with one arm raised high, the kite flying above her head with a long ribbon tail, excited shout, dynamic action pose"))
I = "Single mobile game item icon, clean thin dark ink outline, soft watercolor cel shading, glossy, bright and cute, Japanese anime game illustration: "
ICONS = dict(
 drop=('m', "one shiny blue raindrop with a small sparkle"), shard=('g', "one rainbow colored crystal shard, faceted, glowing softly"), star=('g', "one chubby golden star, glossy"),
 k_sun=('g', "a cheerful round golden sun with short pointed rays, no face"), k_rain=('m', "a fluffy blue rain cloud with three blue raindrops falling, no face"), k_bolt=('m', "a bold yellow lightning bolt with an orange edge"), k_snow=('m', "a big icy blue six pointed snowflake"), k_wind=('m', "a mint green swirling gust of wind with two leaves"),
 h_spring=('m', "a small round stone fountain spring with glowing rainbow water and a tiny rainbow above"), h_jar=('g', "a big round blue ceramic water jar full of shining rain water, wooden ladle, white cloud pattern"), h_kite=('g', "a tiny wooden workshop hut with a red kite on the roof and rolls of string"), h_bell=('m', "a big golden weather bell hanging from a white wooden stand, with sun, cloud and snowflake ornaments"), h_nest=('m', "a cozy round nest house made of clouds and twigs with colorful feathers and small flags"),
 vine=('m', "a thick tangled bush of curling dark teal vines with big wet leaves and raindrops, blocking the way, seen from slightly above"))
KEEP = "Turn this rough layout sketch into a finished game map, keep exactly the same road shapes and the same layout. "
M = "Bright cheerful monster raising RPG field map, anime game background art, clean thin outlines, soft watercolor cel shading, seen from high above: "
END = " No characters, no animals, no people, no text"
SPRING = " At the very bottom a small round stone fountain holding a glowing rainbow spring with five colored orbs."
FIELDS = dict(
 m1=(('#a9dca0', '#f3e6c8'), "a magical floating sky meadow above soft white clouds: one long winding road of pale cream stone with fluffy cloud edges, pastel mint grass with tiny flowers, a few round trees and balloon houses only along the left and right edges, pastel clouds, clear blue sky." + SPRING),
 m2=(('#8fd3a0', '#f7ecd2'), "a magical floating windmill hill in the sky above soft white clouds: roads of pale cream stone with fluffy cloud edges, pastel mint grass, in the ring center one small windmill with a colorful rainbow pinwheel, flower beds and small red roofed houses only along the left and right edges, clear blue sky." + SPRING),
 m3=(('#4f9c8c', '#dfe6dc'), "a magical rainy forest on a floating island: roads of pale grey-blue wet stone with small puddles, deep teal grass, giant umbrella shaped leaves, blue glowing mushrooms and tall round teal trees only along the left and right edges, in the middle grass one little pond with lily pads, soft misty light." + SPRING),
 m4=(('#3f7f8e', '#d5dfe2'), "a deep rainy forest with waterfalls on a floating island at dusk: two pale wet stone roads come in from the top left corner and from the top right corner and join on the right side, then one long winding road of pale wet stone goes down, dark teal and indigo grass, giant drooping leaves with raindrops, glowing blue lantern flowers and tall trees only along the left and right edges, small streams, mysterious but cute." + SPRING))
def sketch(k, S=2):
    (gr, rd), im = FIELDS[k][0], None; im = Image.new('RGB', (768*S, 1664*S), gr); d = ImageDraw.Draw(im)
    for r, c in ((56, '#8d7f68'), (46, rd)):
        for Q in map(smooth, MAPS[k]['roads']):
            for x, y in Q: d.ellipse([(x-r)*S, (y-r)*S, (x+r)*S, (y+r)*S], fill=c)
            d.line([(x*S, y*S) for x, y in Q], fill=c, width=2*r*S)
    if k == 'm2': d.ellipse([320*S, 770*S, 448*S, 930*S], fill='#f7d7ec', outline='#40342a', width=5*S)
    if k == 'm3': d.ellipse([290*S, 850*S, 478*S, 980*S], fill='#6cb6d8', outline='#40342a', width=5*S)
    if k == 'm9':      # 회오리 둘
        for x, y in ((140, 860), (630, 900)): d.ellipse([(x-84)*S, (y-60)*S, (x+84)*S, (y+60)*S], fill='#5cc9c4', outline='#40342a', width=5*S); d.ellipse([(x-44)*S, (y-30)*S, (x+44)*S, (y+30)*S], fill='#e9fbf6')
    x, y = GOALS.get(k, GOAL); d.ellipse([(x-120)*S, (y-85)*S, (x+120)*S, (y+85)*S], fill='#9aa7b5', outline='#40342a', width=6*S); d.ellipse([(x-88)*S, (y-60)*S, (x+88)*S, (y+56)*S], fill='#8fd8f2')
    for i in range(5): X = x - 78 + i*34; d.ellipse([X*S, (y-6)*S, (X+22)*S, (y+18)*S], fill=('#ff8a5c', '#ffd24a', '#6cc7f5', '#b99cf0', '#7fd08a')[i])
    im.resize((768, 1664), Image.LANCZOS).save(f'ref/skyisle_{k}.png')
H = "Bright cheerful anime game title background art, clean thin outlines, soft watercolor cel shading: a dreamy archipelago of floating sky islands above a sea of soft white clouds, the biggest island in front has a flat round meadow, a small rainbow pinwheel windmill and a glowing rainbow spring, smaller islands far away carry a rainy teal forest, a lightning peak, a snowy plateau and a dark swirling storm, big rainbow, blue morning sky. No characters, no animals, no people, no text"
P = 'sky/'
SETS = dict(
 friends=[dict(out=f'{P}{k}_{i}', prompt=A + R + p + F + G[g], ref=[f'{OUT}{r}.png'], w=640, h=640, seed=i) for k, (g, r, p) in FRIENDS.items() for i in (1, 2, 3)],
 foes=[dict(out=f'{P}{k}_{i}', prompt=A + p + F + G[g], w=640, h=640, seed=i) for k, (g, p) in FOES.items() for i in (1, 2, 3)] + [dict(out=f'{P}{k}_{i}', prompt=A + p + F + G[g], ref=[f'{OUT}{r}.png'], w=640, h=640, seed=i) for k, (g, r, p) in KID.items() for i in (1, 2, 3)],
 icons=[dict(out=f'{P}{k}_{i}', prompt=I + p + ", only one, centered, with a small empty margin around it, " + G[g], w=512, h=512, seed=i) for k, (g, p) in ICONS.items() for i in (1, 2)],
 maps=[dict(out=f'{P}{k}_{i}', prompt=KEEP + M + p + END, ref=[f'ref/skyisle_{k}.png'], w=768, h=1664, seed=i) for k, (c, p) in FIELDS.items() for i in (1, 2, 3)],
 home=[dict(out=f'{P}home_{i}', prompt=H + ", the lower half is a calm empty meadow", w=832, h=1472, seed=i) for i in (1, 2, 3)] + [dict(out=f'{P}wide_{i}', prompt=H + ", one single wide panoramic scene, the big green island a little left of the center, one long rainbow arching over the whole picture, soft white clouds along the bottom", w=1472, h=832, seed=i) for i in (4, 5, 6, 7)])
if __name__ == '__main__':
    for k in FIELDS: sketch(k)
    for s in sys.argv[1:] or SETS:
        json.dump(SETS[s], open(f'jobs/sky_{s}.tmp', 'w', encoding='utf-8'), ensure_ascii=False); os.replace(f'jobs/sky_{s}.tmp', f'jobs/sky_{s}.json'); print(s, len(SETS[s]))
