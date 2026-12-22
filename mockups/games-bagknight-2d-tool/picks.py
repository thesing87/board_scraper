def H(s,**k): return {n:(f'{s}/{f}',m) for n,(f,m) in k.items()}
PICK=dict(
 toon=H('toon',idle=('h2_11',1),run1=('p_run1_22',1.02),run2=('p_pass_31',1.22),run3=('p_run3_22',1.15),wind=('p_wind_22',1.04),slash=('p_slash_22',1.08),after=('p_after_22',1),roll=('p_roll_22',1.08),hurt=('p_hurt_22',1.08),down=('p_down_22',1.12),
   slime=('slimeE3',1),slime2=('slimeE3',1),bat=('bat3',1),bat2=('a_bat_1',1),goblin=('goblin2',1),goblin2=('a_goblin_2',1.05),bones=('bones1',1),bones2=('a_bones_1',1),shroom=('shroom2',1),shroom2=('a_shroom_2',1),dragon=('dragon31',1),dragon2=('a_dragon_3',1.03)),
 pixel=H('pixel',idle=('p_idle1_31',1),run1=('p_run1_22',1.1),run2=('p_pass_31',1.2),run3=('p_run3_22',1.15),wind=('p_wind_22',1.14),slash=('p_slash1_32',1.05),after=('p_after_22',1.02),roll=('p_roll_22',1.06),hurt=('p_hurt1_31',1.08),down=('p_down_22',1.1),
   slime=('slimeE3',1),slime2=('slimeE3',1),bat=('bat2',1),bat2=('a_batE_5',1),goblin=('goblin1',1),goblin2=('a_goblin_2',1.12),bones=('bones1',1),bones2=('a_bones_1',1),shroom=('shroom2',1),shroom2=('a_shroom_2',1),dragon=('dragon1',1),dragon2=('a_dragon_1',1)),
 paint=H('paint',idle=('p_idle_21',1),run1=('p_run1_22',1),run2=('p_pass_31',1.18),run3=('p_run3_22',.98),wind=('p_wind_22',1),slash=('p_slash_22',1.05),after=('p_after_22',.95),roll=('p_roll_21',.98),hurt=('p_hurt_22',.97),down=('p_down_21',1.08),
   slime=('slimeE1',1),slime2=('slimeE1',1),bat=('bat1',1),bat2=('a_bat_2',1),goblin=('goblin1',1),goblin2=('a_goblin_2',1.08),bones=('bones1',1),bones2=('a_bones_1',1.03),shroom=('shroom1',1),shroom2=('a_shroom_1',1),dragon=('dragon3',1),dragon2=('a_dragon_1',1)))
F,C,E=[.17,.42,.83,.88],[.2,.37,.8,.76],[.16,.42,.84,.85]
MAPS={s:dict(forest=(f'{s}/m_forest_{a}',F),crystal=(f'{s}/m_crystal_{b}',C),ember=(f'{s}/m_ember_{c}',E)) for s,a,b,c in (('toon',22,22,22),('pixel',23,22,22),('paint',22,22,22))}
