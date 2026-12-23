# 바깥: 잎 뭉치·솔가지 그림(실사 나무·덤불은 이것을 겹쳐 만듦), 말랑한 덤불·소나무
import importlib.util, os
s = importlib.util.spec_from_file_location('o1', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'order1.py')); o = importlib.util.module_from_spec(s); s.loader.exec_module(o)
CUT = ' Isolated botanical cutout on a pure flat white background, seen straight on, evenly lit with soft daylight, no shadow on the background, no text, crisp leaf edges, photorealistic.'
T = {'bush': 'A low wide rounded boxwood garden bush, dense small fresh green leaves down to the ground, no pot, no trunk visible.',
     'pine': 'A full conical young spruce conifer garden tree with dense layered dark green branches down to near the ground and a short brown trunk, no pot, no decorations.'}
ORDERS = {'leaf': ('A dense round clump of fresh green leafy twigs from a broadleaf garden tree, hundreds of small leaves radiating outwards from the center in all directions, irregular leafy outline, centered.' + CUT, 1024, 1024),
          'spray': ('One wide flat spruce fir conifer branch with dense dark green needles, many side twigs fanning out, the stem starting at the top center and the branch hanging downwards, irregular outline, centered.' + CUT, 1024, 1024),
          **{'s_' + k: (v + o.S, 1024, 1024) for k, v in T.items()}}
