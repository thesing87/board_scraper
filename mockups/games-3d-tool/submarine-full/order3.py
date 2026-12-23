# 심해 잠수정 정식 게임: 더 깊은 바다 세 곳의 생물·지형·보물, 새 잠수정 (모두 실사풍). 2 가라앉은 도시 · 3 불꽃 골짜기 · 4 고래 무덤
END = ' Exactly one single object, complete, nothing cropped, centered with space around it, plain pure white background, soft even studio light, no shadow on the ground, no water, no text.'
R = ' Photorealistic high detail render, real materials, natural colors, fine surface detail.'
SIDE = ' Seen exactly from the side, perfectly horizontal, facing left, whole body from nose to tail visible.'
THREE = ' Seen from the front-left at about 35 degrees and slightly above.'
FRONT = ' Seen exactly from the front, standing upright.'
T = {
 'turtle': ('A single green sea turtle swimming, big smooth shell with a clear pattern, front flippers stretched out and down.', SIDE),
 'bell': ('A single underwater docking station for a small submarine, a big round steel diving bell with a ring of warm lit round windows, painted yellow and red, thick frame ring at the bottom, one thick cable eye on top.', THREE),
 'seahorse': ('A single seahorse, golden orange, thick curled tail, small crown on the head.', ' Seen exactly from the side, upright, facing left.'),
 'octo': ('A single red octopus swimming fast, smooth round head pointing to the left, all eight thick arms bundled together and trailing straight behind to the right.', ' Seen exactly from the side, perfectly horizontal.'),
 'mola': ('A single ocean sunfish mola mola, big flat round silver grey body with one tall fin on top and one tall fin below.', SIDE),
 'whale': ('A single sperm whale, huge square head, wrinkled dark grey skin, small lower jaw, wide tail fluke.', SIDE),
 'hammer': ('A single hammerhead shark, wide hammer shaped head, grey back and white belly, tall dorsal fin.', SIDE),
 'column': ('A single broken ancient greek marble column with fluted shaft and capital, cracked and chipped, with algae and small corals growing on it.', FRONT),
 'gate': ('A single ruined ancient greek temple front with four thick marble columns, steps and a broken triangular pediment, overgrown with algae and coral, very old and weathered.', THREE),
 'statue': ('A single giant ancient weathered stone statue of the sea god Poseidon from the waist up on a square base, bearded calm face, crown, overgrown with algae and barnacles.', FRONT),
 'block': ('A single pile of toppled ancient marble blocks and broken column drums, overgrown with algae and small orange corals.', THREE),
 'bust': ('A single small ancient white marble bust of a goddess on a round foot, slightly chipped.', FRONT),
 'crown': ('A single magnificent ancient royal golden crown with big blue sapphires and pearls, thick solid gold points.', ' Seen from the front and slightly above.'),
 'angler': ('A single deep sea anglerfish, round dark brown body, huge mouth with long teeth, one thick lure stalk on the forehead ending in a glowing pale blue bulb.', SIDE),
 'nautilus': ('A single nautilus, spiral shell with red brown tiger stripes on white, short tentacles at the opening.', SIDE),
 'firefly': ('A single small deep sea squid, translucent red violet body with rows of tiny glowing blue dots, pointed mantle with fins to the left, big eye, short thick arms bundled to the right.', ' Seen exactly from the side, perfectly horizontal.'),
 'gsquid': ('A single giant squid, long red orange mantle with two fins pointing to the left, one huge eye, thick arms with suckers bundled together and trailing to the right.', ' Seen exactly from the side, perfectly horizontal.'),
 'vent': ('A single black smoker hydrothermal vent, a tall rugged cluster of three dark stone chimneys with open craters on top, glowing orange cracks near the base, yellow and white mineral crust.', THREE),
 'crystal': ('A single cluster of giant thick translucent violet and blue quartz crystals growing from one dark rock base.', THREE),
 'tube': ('A single dense cluster of giant tube worms, thick white tubes with bright red feathery plumes on top, growing from one dark rock base.', THREE),
 'geode': ('A single big split geode rock, rough dark outside, sparkling cyan crystals inside.', ' Seen from the front and slightly above.'),
 'heart': ('A single big glowing red ruby gem, faceted, held by thick black volcanic stone claws with thin gold veins, glowing from the inside like embers.', FRONT),
 'dumbo': ('A single dumbo octopus, soft pale pink round body, two big ear like fins on the head, short webbed arms hanging down like an umbrella.', ' Seen exactly from the side, upright.'),
 'gulper': ('A single gulper eel, black velvet skin, huge wide open pouch mouth on the left, long thick tapering tail to the right with a small pink glowing tip.', ' Seen exactly from the side, perfectly horizontal, facing left.'),
 'isopod': ('A single giant deep sea isopod, pale lilac grey armored segmented oval back, black triangular eyes, short legs tucked in.', THREE),
 'levi': ('A single ancient sea monster leviathan, a mosasaur like giant reptile, dark blue green scales with faint glowing turquoise lines along the side, long jaws with teeth, four paddle flippers, thick tail with a fluke.', SIDE),
 'ribs': ('A single huge whale skeleton rib cage lying on the ground like a tunnel, thick curved weathered white ribs joined to one long spine on top, with patches of moss and small corals.', THREE),
 'skull': ('A single huge whale skull, thick weathered white bone with a long jaw, with patches of small corals and moss.', THREE),
 'anem': ('A single cluster of glowing deep sea anemones and soft corals, thick turquoise and magenta stalks with round glowing tips, growing from one small dark rock.', THREE),
 'clam': ('A single giant clam, wavy thick shell wide open, one big shining white pearl inside on soft violet flesh.', ' Seen from the front and slightly above.'),
 'star': ('A single ancient mysterious star shaped golden relic with eight thick points and a big round glowing cyan crystal in the center, engraved with fine lines.', FRONT),
 'sub2': ('A small one-person deep sea racing submarine shaped like a manta ray, sleek flat dark navy blue hull with orange stripes, two wide wing fins, one wide glass canopy at the front, two headlamps.', THREE),
 'sub3': ('A small chubby deep sea cargo submarine shaped like a round friendly whale, light blue and white hull, big round front window, two cargo pods on the sides, two headlamps.', THREE),
 'sub4': ('A small one-person victorian deep sea submarine made of riveted brass and copper, shaped like a fish with ornate fins, big round glass bubble window at the front with a brass frame, two headlamps.', THREE),
}
FLAT = ' Perfectly flat straight-on top-down view, evenly lit, no shadows, no vignette, no objects, no text, fills the whole frame edge to edge, uniform scale. Seamless tiling material texture.'
WALL = ' Perfectly flat straight-on front view, evenly lit, no deep shadows, no vignette, no objects, no text, no sky, fills the whole frame edge to edge, uniform scale. Seamless tiling material texture.'
ORDERS = {f'r_{k}': (what + R + view + END, 1024, 1024) for k, (what, view) in T.items()}
ORDERS.update({
 'r_sand2': ('Photorealistic ancient sea floor of old cracked pale marble paving stones half buried in fine grey blue silt.' + FLAT, 1024, 1024),
 'r_cliff2': ('Photorealistic ancient underwater wall of big weathered cut limestone blocks with cracks, green algae and small sponges.' + WALL, 1024, 1024),
 'r_sand3': ('Photorealistic dark volcanic basalt sea floor, black sand and cooled ropey lava crust with a few rusty orange and sulfur yellow mineral stains.' + FLAT, 1024, 1024),
 'r_cliff3': ('Photorealistic dark basalt rock wall with vertical hexagonal columns, a few rusty orange mineral stains.' + WALL, 1024, 1024),
 'r_sand4': ('Photorealistic deep abyss sea floor, pale grey soft mud with many small round dark manganese nodules scattered.' + FLAT, 1024, 1024),
 'r_cliff4': ('Photorealistic deep abyss rock wall, dark blue grey layered slate stone with pale mineral veins.' + WALL, 1024, 1024),
})
END2 = ' No text, no letters, no people.'
for i, t in enumerate(('A small round yellow one-person deep sea submarine with a big glass bubble window and two bright headlamps gliding over a coral reef towards an old sunken wooden ship, a school of orange clownfish passing by, sun rays from the surface above.',
                       'A small round yellow one-person deep sea submarine with a big glass bubble window shining its headlamps on ancient sunken greek temple ruins in deep blue water, a huge whale passing above.')):
    ORDERS[f'card_{i}'] = ('Photorealistic high detail cinematic underwater render, rich teal and golden light. ' + t + ' The submarine is large in the center, seen from the front-left.' + END2, 1024, 1024)
