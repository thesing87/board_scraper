# 거실 미니카 경주 시안: r 실사풍(쇠로 만든 미니카) · s 말랑한 장난감풍
END = ' Exactly one single object, complete, nothing cropped, centered with space around it, plain pure white background, soft even studio light, no shadow on the ground, no text, no logo, no numbers.'
STYLE = {'r': ' Photorealistic product photo, real materials, fine detail.', 's': ' Cute soft stylized 3D toy render, chubby rounded simple shapes, smooth matte clay and vinyl, cheerful pastel candy colors, no thin parts.'}
THREE = ' Seen from the front-left at about 35 degrees and slightly above.'
CAR = ' The body only with four empty round wheel arches and no wheels at all, flat underside.'
T = {
 'red': ('A small die-cast toy sports car, a glossy red classic round roadster coupe with a white racing stripe and a small rear spoiler.' + CAR, THREE),
 'blue': ('A small die-cast toy rally hatchback car, glossy sky blue with white roof, roof scoop and chunky bumpers.' + CAR, THREE),
 'yellow': ('A small die-cast toy mini van bus, glossy yellow with cream white top, big round headlights and a roof rack with a tiny surfboard.' + CAR, THREE),
 'green': ('A small die-cast toy pickup truck, glossy mint green with chrome grille, wooden cargo bed and a roof light bar.' + CAR, THREE),
 'cat': ('A sleeping orange tabby cat curled up in a round ball, tail wrapped around its body, eyes closed.', THREE),
 'teddy': ('A sitting brown teddy bear plush toy with a red ribbon around its neck.', THREE),
 'duck': ('A yellow rubber duck bath toy with an orange beak.', THREE),
 'mug': ('A white ceramic coffee mug with a thick handle and one blue stripe, empty.', THREE),
 'slipper': ('A single cozy grey felt indoor slipper with an open heel and a soft sole.', THREE),
}
ORDERS = {f'{s}_{k}': (a + STYLE[s] + v + END, 1024, 1024) for s in 'rs' for k, (a, v) in T.items()}
F = ' Seen exactly from the front, perfectly circular and centered, filling the whole frame edge to edge, flat even light, plain white background, no text.'
ORDERS.update({
 'r_wheel': ('A single toy car wheel with a black rubber tire and a shiny silver five spoke rim.' + F, 512, 512),
 's_wheel': ('A single cute clay toy car wheel with a dark charcoal tire and a round cream hub cap.' + F, 512, 512),
 'r_vac': ('A round white robot vacuum cleaner with a black sensor tower and one glowing power button, seen exactly from directly above, perfectly circular, filling the frame, plain white background, no text.', 768, 768),
 'covers': ('Six different colorful children picture book front covers in a neat grid of three columns and two rows, flat scans, bright simple illustrations of a whale, a rocket, a forest, a castle, a train and a moon, no text, no letters.', 1536, 1024),
 'blocks': ('Six wooden alphabet style toy block faces in a neat grid of three columns and two rows, each a square with painted border and one simple picture of a star, apple, fish, house, sun, heart, flat front scan, natural wood, bright paint, no letters.', 1536, 1024),
})
