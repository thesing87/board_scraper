"""next/의 그림과 코드를 app/static으로 옮김. build.py를 돌린 다음에. 꾸밈 그림(css·html에서 바로 부르는 것)에는 내용에서 뽑은 판 번호를 붙임 (30일 보관이라 안 붙이면 바꿔도 옛 그림이 보임)"""
import glob, hashlib, os, re, shutil
S=os.path.dirname(os.path.abspath(__file__))+'/'; R='C:/Users/thesi/board_scraper/app/static/'
ver=lambda f:hashlib.sha1(open(S+'next/bagknight/'+f+'.webp','rb').read()).hexdigest()[:8]
for f in glob.glob(S+'next/bagknight/*.webp'): shutil.copyfile(f,R+'bagknight/'+os.path.basename(f))
for n in ('.html','.css','.js','-art.js','-draw.js','-play.js','-scene.js'):
    t=open(S+'next/bagknight'+n,encoding='utf-8',newline='').read()
    if n in('.html','.css'): t=re.sub(r'/bagknight/([a-z0-9-]+)\.webp(?!\?)',lambda m:f'/bagknight/{m[1]}.webp?v={ver(m[1])}',t)
    crlf=b'\r\n' in open(R+'bagknight'+n,'rb').read(); open(R+'bagknight'+n,'w',encoding='utf-8',newline='\r\n' if crlf else '\n').write(t)
print('옮김')
