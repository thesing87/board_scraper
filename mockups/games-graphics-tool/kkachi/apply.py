"""next/의 새 그림과 손질한 코드를 app/static으로 옮김(build.py 다음). 카드·아이콘을 쓰는 곳의 판 번호도 올림"""
import os, shutil, sys
R='C:/Users/thesi/board_scraper/'; os.chdir(R+'output/art_kkachi'); S=(sys.argv[1].replace(os.sep,'/')+'/' if len(sys.argv)>1 else R)+'app/static/'     # 다른 폴더(시험용 사본)에 넣어 볼 수도 있음
for f in ('kkachi-art.js','kkachi-atlas.js','kkachi-draw.js','kkachi.css','kkachi.html','kkachi.js'): shutil.copyfile('next/'+f,S+f)
for d in ('kkachi','card'):
    for f in os.listdir('next/'+d): shutil.copyfile(f'next/{d}/{f}',S+'kkachi/'+f)
for f,k in (('games.html','card'),('dashboard.js','icon'),('yeye.html','icon')):
    t=open(S+f,encoding='utf-8',newline='').read(); a=f'/kkachi/{k}.webp?v=1'; assert t.count(a)==1,(f,t.count(a)); open(S+f,'w',encoding='utf-8',newline='').write(t.replace(a,f'/kkachi/{k}.webp?v=2'))
print(sorted(os.listdir(S+'kkachi')))
