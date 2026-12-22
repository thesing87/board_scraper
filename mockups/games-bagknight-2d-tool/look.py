"""python look.py 결과이름 칸수 크기 이름... : 그린 그림을 한 장으로 모아 봄. 이름은 toon/ 아래, *는 모두"""
import sys, glob, os
from order import see
out,cols,size,*n=sys.argv[1:]; L=[]
for x in n: L+= sorted(p.replace('\\','/')[4:-4] for p in glob.glob(f'out/toon/{x}.png'))
see(L,out,int(cols),int(size)); print(len(L),L[:3])
