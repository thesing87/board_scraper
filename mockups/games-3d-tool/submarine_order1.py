# 심해 잠수정 시안: 같은 물건을 세 그림체로 (r 실사풍 · s 말랑한 장난감풍 · t 손그림 만화풍)
END = ' Exactly one single object, complete, nothing cropped, centered with space around it, plain pure white background, soft even studio light, no shadow on the ground, no water, no text.'
STYLE = {
 'r': ' Photorealistic high detail render, real materials, natural colors, fine surface detail.',
 's': ' Cute soft stylized 3D toy render, chubby rounded simple shapes, smooth matte clay and vinyl, cheerful pastel candy colors, no thin parts.',
 't': ' Hand-painted stylized adventure cartoon game asset, bold clean shapes, painterly brush strokes, rich saturated colors with painted shading, crisp darker painted edges.',
}
SIDE = ' Seen exactly from the side, perfectly horizontal, facing left, whole body from nose to tail visible.'
THREE = ' Seen from the front-left at about 35 degrees and slightly above.'
T = {
 'sub': ('A small one-person deep sea exploration submarine, round compact yellow hull, big round glass bubble window at the front, two side thruster pods, a short top hatch tower, small orange tail fins, and one round empty ring duct at the very back.', ' Seen from behind, from the back-left at about 35 degrees and slightly above, so the rear ring duct and the top hatch are clearly visible, the front window partly visible on the far side.'),
 'subf': ('A small one-person deep sea exploration submarine, round compact yellow hull, big round glass bubble window at the front, two headlamps, two side thruster pods, a short top hatch tower, small orange tail fins.', THREE),
 'clown': ('A single clownfish, orange body with three white bands and black edges.', SIDE),
 'tang': ('A single blue tang fish, vivid royal blue oval body with a black pattern and a yellow tail.', SIDE),
 'puffer': ('A single round puffer fish, sandy yellow back with brown spots, white belly, big eyes, small fins.', SIDE),
 'shark': ('A single great white shark, grey back and white belly, strong tail fin.', SIDE),
 'jelly': ('A single jellyfish, a pink violet dome shaped bell with a frilly edge and a thick bundle of short wavy tentacles hanging straight down.', ' Seen exactly from the side.'),
 'rock': ('A single big rounded sea boulder covered with patches of coral crust, algae and tiny barnacles.', THREE),
 'spire': ('A single tall underwater rock spire, a rugged vertical stone pillar with ledges, wider at the bottom, with patches of algae and sponge.', THREE),
 'coral1': ('A single cluster of thick tube sponge coral, several fat vertical purple and pink tubes of different heights growing from one small rock base.', THREE),
 'coral2': ('A single table brain coral, a big rounded orange and coral-red dome with maze grooves and a few thick finger corals around it on one small rock base.', THREE),
 'chest': ('A single old wooden treasure chest with iron and gold bands, lid half open, filled with shining gold coins.', THREE),
 'vase': ('A single ancient greek clay amphora vase with two handles and a painted band, slightly encrusted.', ' Seen from the front, standing upright.'),
 'mask': ('A single ancient golden sun mask with a calm face and short thick rays around it, inlaid with turquoise gems.', ' Seen exactly from the front.'),
 'wreck': ('A single broken old wooden sailing ship wreck, the whole hull with a big hole in the side showing ribs, tilted deck, one broken mast stump, covered with algae.', THREE),
 'boat': ('A single small white and red research boat with a small cabin and a crane at the back.', THREE),
}
FLAT = ' Perfectly flat straight-on top-down view, evenly lit, no shadows, no vignette, no objects, no text, fills the whole frame edge to edge, uniform scale. Seamless tiling material texture.'
SAND = {'r': 'Photorealistic pale beige sea floor sand with soft small ripples and a few tiny shell fragments.',
        's': 'Smooth pale peach clay sand with very soft rounded ripples, cute toy style.',
        't': 'Hand-painted cartoon game texture of warm sand with painted ripple strokes and a few pebbles.'}
KELP = {'r': 'Photorealistic', 's': 'Cute chubby smooth clay toy style', 't': 'Hand-painted cartoon style with crisp darker edges,'}
ORDERS = {}
for s in 'rst':
    for k, (what, view) in T.items():
        if k == 'subf' and s != 'r' and False: continue
        ORDERS[f'{s}_{k}'] = (what + STYLE[s] + view + END, 1024, 1024)
    ORDERS[f'{s}_sand'] = (SAND[s] + FLAT, 1024, 1024)
    ORDERS[f'{s}_kelp'] = (f'{KELP[s]} one single tall straight green kelp seaweed plant with wavy leaves along one vertical stem, from the root at the bottom to the tip at the top, seen exactly from the front, flat even light, isolated on a plain pure white background, no shadow, no text.', 512, 1536)
