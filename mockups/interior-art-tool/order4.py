# 정식 구현: 남은 가구와 선반 소품 (실사풍)
import importlib.util, os
s = importlib.util.spec_from_file_location('o1', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'order1.py')); o = importlib.util.module_from_spec(s); s.loader.exec_module(o)
T = {
 'wc': 'A modern white glossy ceramic one-piece toilet with a slim closed lid, smooth skirted base and a compact rectangular tank with a small chrome button on top.',
 'tub': 'A rectangular white glossy acrylic bathtub with flat straight outer panels, a thick smooth rounded rim and a deep empty hollow inside, no faucet, no water, seen clearly from above so the empty inside is visible.',
 'basin': 'A freestanding bathroom vanity cabinet in plain light warm grey matte with two flat doors, topped with a white ceramic countertop washbasin with a hollow bowl and one chrome faucet at the back, no mirror.',
 'washer': 'A modern front-loading washing machine, white matte body, big round door with dark glass and a slim chrome ring, a slim control panel with a round dial at the top, closed.',
 'dryer': 'A modern front-loading clothes dryer, white matte body, big round door with light grey translucent glass and a white ring with a handle notch, a slim control panel at the top, closed.',
 'fridge': 'A modern tall four-door refrigerator with flat matte light silver grey panels, thin dark gaps between the doors, hidden recessed handles, closed.',
 'acstand': 'A modern tall slim floor-standing air conditioner tower, white matte body with softly rounded edges, one round dark air vent near the top and fine vertical grille lines, a small dark display.',
 'acwall': 'A modern white wall-mounted split air conditioner indoor unit, long horizontal body with a smooth gently curved front panel, a closed air louver along the bottom edge and a tiny display light.',
 'vanity': 'A dressing table in plain light cream painted wood with two slim drawers with small brass knobs, tapered legs and a large rounded rectangular mirror standing on its back edge.',
 'bed': 'A double bed whose padded headboard, padded side frame and folded thick duvet are all made of the same plain light beige linen fabric, white mattress, two white pillows, short light oak wooden legs.',
 'shirt': 'A plain light beige cotton button shirt with long sleeves hanging straight down on a slim wooden hanger with a metal hook, seen from the front.',
 'coat': 'A plain light beige long wool coat hanging straight down on a slim wooden hanger with a metal hook, buttoned, seen from the front.',
 'knit': 'A plain light beige knitted sweater hanging straight down on a slim wooden hanger with a metal hook, seen from the front.',
 'fold': 'A neat stack of four folded plain light beige knitted sweaters.',
 'basket': 'A rectangular woven natural rattan storage basket with a white cotton lining folded over the edge, empty looking, two small handles.',
}
FRONT = o.R.replace('seen from the front-left at about 35 degrees and slightly above', 'seen straight from the front')
ORDERS = {'q_' + k: (v + (FRONT if k in ('shirt', 'coat', 'knit') else o.R), 1024, 1024) for k, v in T.items()}
