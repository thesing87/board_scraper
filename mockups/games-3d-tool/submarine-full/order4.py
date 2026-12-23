import order3 as o
T = {'mola': 'A single ocean sunfish (Mola mola): a huge flat almost circular silver grey disc shaped body without any tail, the body ends abruptly in a short wavy rounded frill, one very tall narrow fin sticking straight up at the back and one very tall narrow fin sticking straight down at the back, tiny round mouth, small eye.' ,
     'nautilus': 'A single chambered nautilus: one smooth round coiled spiral shell like a flat wheel, white with red brown flame stripes on the upper half, the big round opening on the left with a hood, one eye and a bunch of short cream tentacles.',
     'hammer': 'A single great hammerhead shark, the head is one wide flat T shaped hammer with an eye at each end, grey back and white belly, one very tall dorsal fin.'}
V = {'hammer': ' Seen from the left side and slightly from the front and above, facing left, whole body from head to tail visible.'}
ORDERS = {f'r_{k}': (t + o.R + V.get(k, o.SIDE) + o.END, 1024, 1024) for k, t in T.items()}
