from toon4 import *
pick=dict(x_king_K='x_king_11',x_golem_G='x_golem_12')
put('t4e_edit',edits(pick,[1,2,3],['kingm','kingj','golemm','golems','golemd'])); os.utime('jobs/t4e_edit.json',(4,4))
DO=dict(forest=('m','q_door_forest_2',"warm golden light"),crystal=('g','q_door_crystal_2',"bright cyan light"),ember=('g','q_door_ember_2',"fiery orange light"))
put('t4f_door',[J('q2_door_'+k,f"The same doorway from the reference image with the doors wide open: the door panels are swung open to both sides and the opening is filled with glowing {l}. The stone arch frame stays exactly the same, same size, same position, same drawing style, single object, straight front view, centered, {BG[b]}.",s,768,1024,[r]) for k,(b,r,l) in DO.items() for s in (1,2)]); os.utime('jobs/t4f_door.json',(5,5))
os.utime('jobs/t7_town.json',(6,6))
