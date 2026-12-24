"""첫 모습과 너무 닮게 나온 둘째 모습들을 ref 없이 다시"""
import json, os
from jobs import A, F, G, P
L = dict(
 bolt2="a young goat creature standing on four legs, charcoal dark grey fur, two long tall bright yellow zigzag lightning bolt horns twice as tall as its head, yellow hooves, big fluffy white wool mane around its neck like a cloud, small lightning bolt shaped yellow tail, brave smile, side three-quarter view",
 bolt4="a graceful tall deer-like goat creature standing on four long legs, charcoal dark grey fur, huge branching antlers made of bright yellow lightning, long flowing lavender and white cloud wool on its chest and back, golden glowing thunder orbs floating in a ring around its body, gentle proud eyes",
 snow2="a young white snow owl creature perched with both wings raised, tall crest of three pointed icy blue feathers, long wings with sharp icy blue tips, frosty light blue chest pattern like snowflakes, thick light blue scarf blowing sideways, sharp calm eyes, slimmer body",
 wind2="a young long slim ferret creature with mint green fur leaping forward in the air, two long spiral whirlwind tails trailing behind like green swirls, white swirl marks on its cheeks, a long green leaf scarf flying in the wind, brave grin, dynamic pose",
 sun2x="a young lion creature")
L.pop('sun2x')
json.dump([dict(out=f'{P}{k}_{i}', prompt=A + p + F + G['m'], w=640, h=640, seed=i) for k, p in L.items() for i in (4, 5, 6)], open('jobs/sky_more.tmp', 'w', encoding='utf-8')); os.replace('jobs/sky_more.tmp', 'jobs/sky_more.json')
