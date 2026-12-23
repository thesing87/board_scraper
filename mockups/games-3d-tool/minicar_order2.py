# 차만 다시: 창문이 뚫리지 않고 짙은 유리로 막힌 것
import order1 as o
o.CAR = ' All windows and windshield are closed solid opaque glossy black tinted glass. Four empty round wheel arches with no wheels at all, flat underside, chunky solid toy body.'
CARS = {
 'red': 'A small die-cast toy sports car, a glossy red classic round coupe with a white racing stripe and a small rear spoiler.',
 'blue': 'A small die-cast toy rally hatchback car, glossy sky blue with white roof, roof scoop and chunky bumpers.',
 'yellow': 'A small die-cast toy mini van bus, glossy yellow with cream white top, big round headlights and a roof rack with a tiny surfboard.',
 'green': 'A small die-cast toy pickup truck, glossy mint green with chrome grille, a wooden cargo bed filled solid with wood planks and a roof light bar.',
}
ORDERS = {f'{s}_{k}': (a + o.CAR + o.STYLE[s] + o.THREE + o.END, 1024, 1024) for s in 'rs' for k, a in CARS.items()}
