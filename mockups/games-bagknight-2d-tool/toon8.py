from toon2b import *
B=dict(smith=('g','u_smith1_1',"blacksmith forge"),herb=('m','u_herb1_2',"potion shop"),pack=('m','u_pack1_3',"leather bag workshop"))
o=[]
for k,(b,r,d) in B.items():
    for s in (1,2):
        o.append(J(f'u_{k}0',f"The same small {d} cottage from the reference image, but abandoned and ruined: big holes in the broken roof with bare wooden beams, cracked walls, boarded up door and windows with wooden planks, no light, weeds and rubble around it, faded dull colors. Same building shape, same view, same size and the same drawing style, single building, {BG[b]}.",s,896,896,[r]))
        o.append(J(f'u_{k}2',f"The same small {d} cottage from the reference image, but upgraded to a grand luxurious version: a taller second floor, golden roof ornaments and golden trim, a waving banner flag on top, glowing warm windows, lanterns and flowers beside the door. Same colors, same view and the same drawing style, single building, whole building visible, {BG[b]}.",s,896,896,[r]))
C={0:"is an old abandoned ruin: collapsed broken towers without roofs, crumbling walls with big holes, grey stones and rubble, overgrown with ivy",1:"is a ruin being rebuilt: the lower walls and the gate are repaired and white again, but the towers are still broken stumps surrounded by wooden scaffolding",2:"is almost finished: white walls and most towers with blue roofs are complete, but the tallest middle tower is still unfinished with wooden scaffolding and a crane"}
for a,(w,h) in dict(p=(960,1472),l=(1472,960)).items():
    for i,d in C.items():
        for s in (1,2): o.append(J(f'v_castle{i}_{a}',f"Exactly the same picture as the reference image, same landscape, same sky, same path, same composition and drawing style. Only the castle on the hill is different: the castle {d}. Everything else stays exactly the same.",s,w,h,[f'v_town_{a}_2']))
put('t9_home',o); os.utime('jobs/t9_home.json',(6,6))
