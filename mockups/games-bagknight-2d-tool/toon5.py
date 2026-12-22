from toon4 import *
ref='slimeE3'
o=[J('x_king',"The same green jelly slime monster from the reference image, but as a gigantic slime king: a much bigger, wider and heavier round drop of jelly without any arms or legs, wearing a big golden crown with red gems on top of its head, a royal red cape with white fur collar around its lower body, half-closed smug eyes and a wide fanged grin. Same drawing style, same glossy green jelly. Full body completely visible with margin around, "+BG['m']+". No arms, no legs, no feet.",s,1024,1024,[ref]) for s in (11,12,13,14)]
g="A terrifying massive crystal golem boss monster, a hulking giant made of jagged dark blue-grey boulders, tiny angular stone head sunk between gigantic shoulders, two narrow glowing cyan eye slits with no pupils and no eyebrows, enormous boulder fists almost touching the ground, huge sharp glowing cyan crystals bursting out of its shoulders and back, glowing cyan cracks across its chest, battle-ready hunched pose, three-quarter view facing left, full body from head to toe"
sty="Polished casual mobile action game boss monster, chunky simplified shapes, extra thick dark navy outline around the silhouette, flat bright colors with one clean cel shadow tone and glossy highlights, crisp vector-like 2D cartoon"
o+=[J('x_golem',f"{sty}. {g}. {BG['m']}. Only one character.",s,1024,1024) for s in (11,12,13,14)]
put('t4c_boss',o); os.utime('jobs/t4c_boss.json',(2,2))
pick=dict(x_beetle_B='x_beetle_3',x_imp_I='x_imp_3')
put('t4d_edit',edits(pick,[1,2],['beetlew','beetle2','imp2','impw'])); os.utime('jobs/t4d_edit.json',(3,3))
