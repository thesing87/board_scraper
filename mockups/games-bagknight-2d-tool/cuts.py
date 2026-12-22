"""고른 그림의 배경을 지워 out/cut/이름.png로 (이미 있으면 건너뜀). 주먹 자리 재는 눈금판도 만듦"""
import os, sys
from concurrent.futures import ProcessPoolExecutor
from pack import one
P='idle run1 run2 run3 wind slash after roll hurt down'.split()
HERO=dict(boy=dict(zip(P,[1,2,1,1,1,1,2,1,2,1])),helm=dict(zip(P,[1,2,5,2,1,2,2,2,2,1])),girl=dict(zip(P,[2,2,2,2,2,2,2,1,2,2])))
SRC={f'{w}-{p}':f'toon/n_{w}_{p}_{n}' for w,d in HERO.items() for p,n in d.items()}
SRC.update({k:'toon/'+v for k,v in dict(slime='slimeE3',bat='bat3',bat2='a_bat_1',goblin='goblin2',goblinw='w_goblinw_1',goblin2='a_goblin_2',bones='bones1',bonesw='w_bonesw_1',bones2='a_bones_1',shroom='shroom2',shroomw='w_shroomw_1',shroom2='a_shroom_2',
 dragon='dragon31',dragonm='w_dragonm_1',dragonf='w_dragonf_2',dragond='w_dragond_1',beetle='x_beetle_3',beetlew='w_beetlew_1',beetle2='w_beetle2_1',imp='x_imp_3',impw='w_impw_1',imp2='w_imp2_2',king='x_king_11',kingm='w_kingm_1',golem='x_golem_12',golemm='w_golemm_1',golems='w_golems_1',golemd='w_golemd_2',
 column='q_column_2',cluster='q_cluster_2',brazier='q_brazier_2',torch='q_torch_1',lamp='q_lamp_2',door_forest='q_door_forest_2',door_crystal='q_door_crystal_2',door_ember='q_door_ember_2',chest='i_chest_2',chest2='i_chest2_2',
 kingj='w_kingj_13',smith1='u_smith1_1',herb1='u_herb1_2',pack1='u_pack1_3',smith0='u_smith0_2',herb0='u_herb0_1',pack0='u_pack0_2',smith2='u_smith2_1',herb2='u_herb2_2',pack2='u_pack2_1').items()})
ITEM=dict(sword=1,flame=2,axe=1,bow=1,icebow=1,staff=5,bolt=3,shield=2,stone=2,fire=1,ice=1,storm=1,boots=2,potion=1,ruby=2,heart=2,gem=2,skull=1,bag=1,spear=1,frost=2,dagger=1,fang=1,thunder=3,venom=2,clover=2,glass=1,glove=1)
SRC.update({'i-'+k:f'toon/i_{k}_{n}' for k,n in ITEM.items()})
def do(kv):
    k,f=kv
    if not os.path.exists(f'out/cut/{k}.png') and os.path.exists(f'out/{f}.png'): im,w=one(f,not(k[:2]=='i-' or k=='cluster')); im.info['w']=str(w); from PIL.PngImagePlugin import PngInfo; m=PngInfo(); m.add_text('w',str(w)); im.save(f'out/cut/{k}.png',pnginfo=m)
    return k
if __name__=='__main__':
    os.makedirs('out/cut',exist_ok=True)
    with ProcessPoolExecutor(6) as ex: print(len(list(ex.map(do,SRC.items()))))
    from PIL import Image, ImageDraw
    for w in HERO:
        L=['idle','run1','run2','run3','wind','slash','after','hurt']; S=Image.new('RGB',(8*300,330),(255,255,255)); d=ImageDraw.Draw(S)
        for i,p in enumerate(L):
            im=Image.open(f'out/cut/{w}-{p}.png'); z=290/max(im.size); q=im.resize((round(im.width*z),round(im.height*z))); S.paste(q,(i*300,14),q)
            for j in range(0,30):
                x=i*300+j*q.width/10
                if j<=10: d.line([x,14,x,14+q.height],fill=(255,0,0) if j%5==0 else (255,170,170)); d.line([i*300,14+j*q.height/10,i*300+q.width,14+j*q.height/10],fill=(0,0,255) if j%5==0 else (170,170,255))
            d.text((i*300,0),f'{p} {im.size}',fill=0)
        S.save(f'see_hand_{w}.jpg',quality=88)
