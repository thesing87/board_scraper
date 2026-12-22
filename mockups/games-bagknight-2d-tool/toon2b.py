from toon2 import *
SZ=dict(p=(880,1408),s=(1152,1152),l=(1472,960))
SHAPE=dict(p="tall portrait picture, the room is a long narrow hall seen from high above",s="square picture",l="wide landscape picture, the room is a wide hall seen from high above")
ROOM=dict(style.MAP); ROOM=dict(
 forest="a forgotten forest temple ruin: floor of large worn grey-green stone tiles with visible tile seams, moss, tiny ferns and wild flowers in the cracks everywhere including the middle, a tall ivy-covered ancient stone wall with blue banners along the top edge, broken columns, tree roots and bushes framing the left, right and bottom edges, soft sunbeams",
 crystal="a deep crystal cavern: smooth dark blue stone floor with faint glowing cracks, a tall rough blue cave rock wall along the top edge, clusters of huge glowing cyan and violet crystals and small pools framing the left, right and bottom edges, mysterious cool light",
 ember="a volcanic demon castle hall: dark cracked basalt tile floor with a few thin glowing lava cracks, a tall dark brick castle wall with red banners along the top edge, lava falls, chains and broken pillars framing the left, right and bottom edges, hot orange light",
 lair="a dragon's treasure lair inside a volcano: dark cracked basalt floor with thin glowing lava cracks, a tall jagged volcanic rock wall with glowing lava falls along the top edge, big piles of gold coins, treasure chests, old bones and lava pools framing the left, right and bottom edges, hot orange light")
def rooms(seeds,only=None,shapes='psl'):
    o=[]
    for k,d in ROOM.items():
        if only and k not in only: continue
        for a in shapes:
            w,h=SZ[a]; ref=[f"m_{'ember' if k=='lair' else k}_22"]
            for s in seeds: o.append(J(f'r_{k}_{a}',f"{ENV}. In the same drawing style as the reference image, a {SHAPE[a]}: high-angle top-down view of an empty battle room in an action RPG: {d}. The wall at the top is one plain continuous wall with no doors, no gates and no openings. Camera looks straight north, symmetrical composition. The large detailed floor fills most of the picture and is completely open and free of obstacles so characters can fight there, decorations only at the very edges. No characters, no monsters, no user interface, no text.",s,w,h,ref))
    return o
TOWN="Polished casual mobile game town background art, crisp vector-like 2D cartoon, clean dark outlines, flat bright colors with clean cel shadows. A cheerful fantasy valley: bright blue sky with puffy white clouds, a beautiful big white castle with blue cone roofs and flags standing on a green hill in the middle of the horizon, soft green hills and forest behind, a winding light dirt path leading from the castle hill down to the bottom of the picture, big empty flat green meadow with little flowers on both sides of the path in the foreground"
def towns(seeds): return [J('v_town_p',f"{TOWN}. Tall portrait picture, the horizon with the castle is at the upper third. No houses, no characters, no text.",s,960,1472) for s in seeds]+[J('v_town_l',f"{TOWN}. Wide landscape picture, the horizon with the castle is at the middle height. No houses, no characters, no text.",s,1472,960) for s in seeds]
HOUSE=dict(
 smith="a small fantasy blacksmith forge cottage, stone walls, red-orange tiled roof, a big stone chimney, an anvil and a glowing furnace beside the door, a hanging wooden sign with a hammer symbol",
 herb="a small fantasy potion shop cottage, cream plaster walls with timber frame, round green leafy roof, herbs and flower pots by the door, big colorful potion bottles in the window, a hanging wooden sign with a green leaf symbol",
 pack="a small fantasy leather bag workshop cottage, warm wooden walls, bright blue tiled roof, leather backpacks hanging by the door, a hanging wooden sign with a backpack symbol")
HS="Polished casual mobile game building art, chunky simplified shapes, thick dark navy outline around the silhouette, flat bright candy colors with one clean cel shadow tone and glossy highlights, crisp vector-like 2D cartoon"
def houses(seeds): return [J('u_'+k+'1',f"{HS}. {d}. One single building, front three-quarter view slightly from above, whole building visible, centered, {BG['g' if k=='smith' else 'm']}.",s,896,896) for k,d in HOUSE.items() for s in seeds]
if __name__=='__main__': put('t6_room',rooms([1])); put('t7_town',towns([1,2])+houses([1,2,3])); put('t8_room',rooms([2]))
