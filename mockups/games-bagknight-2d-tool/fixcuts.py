s=open('cuts.py',encoding='utf-8').read()
if 'kingj' not in s: s=s.replace("smith1='u_smith1_1',herb1='u_herb1_2',pack1='u_pack1_3')","kingj='w_kingj_13',smith1='u_smith1_1',herb1='u_herb1_2',pack1='u_pack1_3',smith0='u_smith0_2',herb0='u_herb0_1',pack0='u_pack0_2',smith2='u_smith2_1',herb2='u_herb2_2',pack2='u_pack2_1')")
open('cuts.py','w',encoding='utf-8').write(s)
s=open('pack2.py',encoding='utf-8').read()
s=s.replace("CASTLE={}\n","CASTLE={'0p':2,'0l':2,'1p':1,'1l':1,'2p':1,'2l':1}\n")
# 그림을 저장하는 일을 여러 프로세스가 나눠 함
if 'JOBS' not in s:
    s=s.replace("def save(im,name,q=88): im.save(f'{OUT}/{name}.webp',quality=q,method=6)","JOBS=[]\ndef save(im,name,q=88): JOBS.append((im,name,q))\ndef write(j): im,name,q=j; im.save(f'{OUT}/{name}.webp',quality=q,method=6); return name,os.path.getsize(f'{OUT}/{name}.webp')")
    s=s.replace("; print(name,A.size,os.path.getsize(f'{OUT}/{name}.webp')//1024,'KB')","")
    s=s.replace("im.save(f'{OUT}/{n}.webp',quality=80,method=6)","save(im,n,80)").replace("im.save(f'{OUT}/{n}.webp',quality=82,method=6)","save(im,n,82)")
    s=s.replace("    if 'font' in what: font()\n","    if 'font' in what: font()\n    with ProcessPoolExecutor(6) as ex: print(' '.join(f'{n} {b//1024}' for n,b in ex.map(write,JOBS) if b>90000),'KB')\n")
    s=s.replace("from cuts import P, HERO","from concurrent.futures import ProcessPoolExecutor\nfrom cuts import P, HERO")
open('pack2.py','w',encoding='utf-8').write(s)
