# 거실 그랑프리 정식판: 새 차 넷, 부엌·아이 방·욕실의 물건, 길바닥 그림, 카드
from order1 import END, STYLE, THREE, CAR
R = STYLE['r']; SIDE = ' Seen exactly from the left side, facing left.'
T = {
 'police': ('A small die-cast toy police car, chunky classic sedan, glossy black body with pure white doors and roof, a red and blue light bar on the roof, silver front push bumper.' + CAR, THREE),
 'ice': ('A small die-cast toy ice cream van, glossy pastel pink body with cream white roof, a striped awning over the side window and one big chunky ice cream cone standing on the roof.' + CAR, THREE),
 'fire': ('A small die-cast toy vintage fire engine truck, deep red with gold trim, chunky short silver ladder lying flat on the roof, round headlights and one brass bell.' + CAR, THREE),
 'gold': ('A small die-cast toy endurance race car, very low and wide, polished shiny gold body with black stripes, small round cockpit bubble canopy and one big flat rear wing.' + CAR, THREE),
 'milk': ('A small white and blue cardboard milk carton with a folded gable top.', THREE),
 'lemon': ('One whole yellow lemon.', THREE),
 'pot': ('A round red enamel cast iron cooking pot with two short handles and its lid on.', THREE),
 'engine': ('A chunky wooden toy steam train locomotive, painted red and blue with a yellow chimney, thick wooden wheels.', THREE),
 'wagon': ('A chunky wooden toy train cargo wagon, painted green, filled with colorful wooden balls, thick wooden wheels.', THREE),
 'dino': ('A cute chubby green dinosaur toy figure (brontosaurus) with a long thick neck, standing on four legs, smooth vinyl.', SIDE),
 'rocket': ('A chunky wooden toy rocket standing upright on three thick fins, white body with a red nose cone and one round blue window.', THREE),
 'soap': ('One rounded bar of pale green soap with a few white bubbles of foam on top.', THREE),
 'bottle': ('A chubby pastel blue shampoo pump bottle with a white pump head, blank label.', THREE),
 'basket': ('A round woven laundry basket filled with folded white and blue towels.', THREE),
}
ORDERS = {f'r_{k}_{i}': (a + R + v + END, 1024, 1024) for k, (a, v) in T.items() for i in range(3)}
FLAT = ' Perfectly flat top-down scan, even light, no shadow, edge to edge, no text, no letters.'
ORDERS.update({f'board_{i}': ('The top surface of a light beech wood kitchen cutting board with fine knife marks and wood grain.' + FLAT, 768, 1152) for i in range(2)})
ORDERS.update({f'playmat_{i}': ('A children play rug with a simple cartoon town printed on it: pale green meadows, a few houses, trees, ponds and flowers, soft pastel colors, woven carpet texture, no roads.' + FLAT, 1536, 1024) for i in range(3)})
ORDERS.update({f'bathmat_{i}': ('A fluffy pastel mint cotton bath mat with thick soft tufted stripes.' + FLAT, 1024, 768) for i in range(2)})
CARD = ' Low camera close to the floor, dramatic wide angle, shallow depth of field, warm morning sunlight through a window, photorealistic, cinematic, no text, no letters, no logo.'
ORDERS.update({f'card_{i}': ('A tiny glossy red toy roadster car racing across a wooden living room floor under a big wooden table, drifting around a chair leg with little dust, a tiny blue toy car and a tiny yellow toy van chasing right behind it, a sleeping orange cat in the background.' + CARD, 1536, 768) for i in range(4)})
