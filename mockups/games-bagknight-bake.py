"""주인공 굽기: 작은 3D 모형(공·통·상자)을 비스듬히 내려다보며 점으로 찍음.
python bake.py test  : 방향·동작 몇 개만 크게 모아 봄 (test.png)
python bake.py all   : 주인공마다 한 장(여덟 방향 × 모든 동작)과 손 위치를 hero.json으로"""
import numpy as np, math, sys, json, zlib, struct, base64, os
from multiprocessing import Pool
SS, W, H, CX, GY = 3, 64, 64, 32, 50          # 한 점을 3×3으로 찍어 다수결, 그림판 크기, 발 가운데
PITCH = math.radians(27)
INK = '#140a10'
RAMP = dict(
    steel=['#2b3350','#415a90','#8590b0','#bec2d6','#eef0f3','#ffffff'], gold=['#5a2a08','#a2560c','#d9860f','#f0ae0b','#f9e130','#fff6b0'],
    skin=['#7a3a26','#b8643f','#dc8e60','#f4b98a','#fdd8ae','#ffedd0'], hairA=['#2a120c','#4a2115','#74381f','#9c5630','#c67f48','#eab274'],
    hairC=['#4a120c','#8a2a12','#c04c18','#e67428','#f89c48','#ffcc80'], navy=['#0d1238','#1a2560','#28408e','#3b62be','#5f8fe0','#a4caf8'],
    green=['#0a2a12','#17552a','#25803a','#46ab46','#84d058','#d2f290'], leather=['#24100a','#4a2513','#74401f','#9c602e','#c48846','#e8b674'],
    pants=['#3a2c2a','#6a5448','#94785e','#bc9c78','#dcc49c','#f4e6c8'], red=['#3a0612','#6e0f1c','#a81f24','#d8392c','#f26a3e','#ffc07a'],
    cream=['#5a3a26','#a07a52','#cfa878','#ecd0a0','#fbeccb','#ffffff'], slate=['#1a1d2c','#2e3448','#4a5268','#6d778c','#98a3b4','#ccd6de'],
    boot=['#1a0a08','#33150f','#532417','#743824','#965034','#b87048'], teal=['#06282e','#0e4a52','#187078','#2a9a98','#5cc8b8','#b4f0dc'], white=['#5a5470','#8d88a6','#b9b6cc','#dcdae6','#f4f2f6','#ffffff'], dark=['#0a0610','#140a18','#1e1226','#2a1a34','#3a2748','#4a3560'])
NAMES = list(RAMP); LUT = np.array([[[int(c[i:i+2],16) for i in (1,3,5)] for c in RAMP[n]] for n in NAMES], np.uint8)

# ── 자리 옮기기·돌리기 (4×4) ──
def T(x=0,y=0,z=0): m=np.eye(4); m[:3,3]=[x,y,z]; return m
def Rx(a): c,s=math.cos(a),math.sin(a); m=np.eye(4); m[1:3,1:3]=[[c,-s],[s,c]]; return m
def Ry(a): c,s=math.cos(a),math.sin(a); m=np.eye(4); m[0,0],m[0,2],m[2,0],m[2,2]=c,s,-s,c; return m
def Rz(a): c,s=math.cos(a),math.sin(a); m=np.eye(4); m[:2,:2]=[[c,-s],[s,c]]; return m
def at(m,p): return (m@np.array([*p,1.]))[:3]
D=math.radians

# ── 덩어리 ── 모두 (거리 함수, 가운데, 반지름)
def ell(c,r):
    c,r=np.array(c,float),np.array(r,float)
    def f(p): q=(p-c)/r; k0=np.sqrt((q*q).sum(-1))+1e-9; k1=np.sqrt(((q/r)**2).sum(-1))+1e-9; return k0*(k0-1)/k1
    return f,c,r.max()
def cone(a,b,ra,rb):
    a,b=np.array(a,float),np.array(b,float); d=b-a; L=(d*d).sum()+1e-9
    def f(p): t=np.clip(((p-a)@d)/L,0,1); return np.sqrt(((p-a-t[...,None]*d)**2).sum(-1))-(ra+(rb-ra)*t)
    return f,(a+b)/2,math.sqrt(L)/2+max(ra,rb)
def box(c,h,r=.8):
    c,h=np.array(c,float),np.array(h,float)-r
    def f(p): q=np.abs(p-c)-h; return np.sqrt((np.maximum(q,0)**2).sum(-1))+np.minimum(q.max(-1),0)-r
    return f,c,math.sqrt(((h+r)**2).sum())
def cut(s,g): f,c,r=s; return (lambda p: np.maximum(f(p),g(p))),c,r
def join(k,*ss):
    fs=[s[0] for s in ss]; cs=np.array([s[1] for s in ss]); c=cs.mean(0); r=max(np.linalg.norm(s[1]-c)+s[2] for s in ss)
    def f(p):
        d=fs[0](p)
        for g in fs[1:]: e=g(p); h=np.clip(.5+.5*(e-d)/k,0,1); d=e*(1-h)+d*h-k*h*(1-h)
        return d
    return f,c,r

class Shot:
    """한 장면. add로 덩어리를 쌓고 done으로 점 그림을 얻음"""
    def __init__(s,yaw,k=1): s.k=k; s.V=Rx(PITCH)@Ry(yaw); n=(H*k*SS,W*k*SS); s.z=np.full(n,-1e9); s.c=np.full(n,-1); s.d=np.zeros(n); s.g=np.zeros(n,int); s.pt=[]
    def add(s,shape,M,ramp,l=0,grp=0):
        f,c,r=shape; A=s.V@M; Ri=A[:3,:3].T; t=A[:3,3]; o=at(A,c); r+=.4; q=SS*s.k
        x0,x1=max(0,int((o[0]-r+CX)*q)),min(W*q,int((o[0]+r+CX)*q)+2); y0,y1=max(0,int((GY-o[1]-r)*q)),min(H*q,int((GY-o[1]+r)*q)+2)
        if x1<=x0 or y1<=y0: return
        X,Y=np.meshgrid((np.arange(x0,x1)+.5)/q-CX,GY-(np.arange(y0,y1)+.5)/q); P=np.stack([X,Y,np.full(X.shape,o[2]+r)],-1).reshape(-1,3); live=np.arange(len(P)); hit=np.zeros(len(P),bool)
        loc=lambda p:(p-t)@Ri.T
        for _ in range(26):
            d=f(loc(P[live])); P[live,2]-=np.maximum(d,.02)*.92; h=d<.045/s.k; hit[live[h]]=True; live=live[(~h)&(P[live,2]>o[2]-r)]
            if not len(live): break
        i=np.where(hit)[0]
        if not len(i): return
        q=loc(P[i]); e=.05; n=np.stack([f(q+np.eye(3)[k]*e)-f(q-np.eye(3)[k]*e) for k in range(3)],-1); n/=np.linalg.norm(n,axis=1,keepdims=True)+1e-9; n=n@Ri      # 화면 쪽 법선
        w=x1-x0; yy,xx=y0+i//w,x0+i%w; z=P[i,2]; k=z>s.z[yy,xx]; yy,xx=yy[k],xx[k]; n=n[k]
        s.z[yy,xx]=z[k]; s.c[yy,xx]=NAMES.index(ramp); s.d[yy,xx]=2.55+(-n[:,0]*.5+n[:,1]*.72+n[:,2]*.48)*2.5+l; s.g[yy,xx]=grp
    def stamp(s,M,p,n,rows,colors,see=.3,ox=0,oy=0): s.pt.append((at(s.V@M,p),(s.V@M)[:3,:3]@np.array(n,float),rows,colors,see,ox,oy))
    def done(s,line=INK):
        H,W=globals()['H']*s.k,globals()['W']*s.k
        def cells(a): return a.reshape(H,SS,W,SS).transpose(0,2,1,3).reshape(H,W,SS*SS)
        c,d,z,g=map(cells,(s.c,s.d,s.z,s.g)); on=(c>=0).sum(-1)>=5; cnt=np.stack([(c==k).sum(-1) for k in range(len(NAMES))],-1); win=cnt.argmax(-1); m=c==win[...,None]
        sh=np.where(m,d,0).sum(-1)/np.maximum(1,m.sum(-1)); dep=np.where(m,z,-1e9).max(-1); dep=np.where(on,dep,-1e9); G=np.where(m,g,-1).max(-1); q=np.clip(np.floor(sh),1,5).astype(int)
        # 외톨이 명암 점 정리
        for _ in range(2):
            pad=np.pad(np.where(on,win*10+q,-1),1,constant_values=-1); nb=np.stack([pad[1+j:1+j+H,1+i:1+i+W] for j in (-1,0,1) for i in (-1,0,1) if i or j],-1); me=win*10+q; lone=on&((nb==me[...,None]).sum(-1)==0)
            for y,x in zip(*np.where(lone)):
                l=[v%10 for v in nb[y,x] if v>=0 and v//10==win[y,x]]
                if l: q[y,x]=max(set(l),key=l.count)
        # 앞뒤로 떨어진 덩어리 사이의 선: 뒤쪽 점을 어둡게
        dark=np.zeros((H,W),bool)
        for dy,dx in ((0,1),(0,-1),(1,0),(-1,0)):
            a=np.roll(dep,(dy,dx),(0,1)); b=np.roll(G,(dy,dx),(0,1)); dark|=on&(a>dep+1.5)&(b!=G)
        q[dark]=0; img=np.zeros((H,W,4),np.uint8); img[on,:3]=LUT[win[on],q[on]]; img[on,3]=255
        for p,n,rows,colors,see,ox,oy in s.pt:
            if n[2]<see: continue
            if s.k>1: rows=BIG.get(''.join(rows)) or [''.join(ch*s.k for ch in r) for r in rows for _ in range(s.k)]
            x,y=int(math.floor((p[0]+CX)*s.k-len(rows[0])/2+.5))+ox,int(math.floor((GY-p[1])*s.k-len(rows)/2+.5))+oy
            for j,r in enumerate(rows):
                for i,ch in enumerate(r):
                    if ch!='.' and 0<=y+j<H and 0<=x+i<W and on[y+j,x+i] and dep[y+j,x+i]<p[2]+3: h=colors[ch]; img[y+j,x+i,:3]=[int(h[k:k+2],16) for k in (1,3,5)]
        out=img.copy(); a=img[...,3]>0; e=np.zeros_like(a)
        e[1:]|=a[:-1]; e[:-1]|=a[1:]; e[:,1:]|=a[:,:-1]; e[:,:-1]|=a[:,1:]
        e&=~a; out[e]=[int(line[k:k+2],16) for k in (1,3,5)]+[255]; return out

# ── 동작 ── 몸통 좌표: 허리가 (0,0,0), 앞이 +z, 오른손이 -x
ACTS=dict(idle=4,walk=8,swing=6,aim=2,roll=8,hurt=1,down=1)
def pose(act,i):
    p=dict(bob=0,lean=0,twist=0,nod=0,tilt=0,root=np.eye(4),handR=[-7.8,.6,2.6],handL=[7,.4,1.6],wdir=[-.5,.76,.5],footL=[3,0,0],footR=[-3,0,0],tail=(.25,-1,-.55),wave=0,pack=0,tuck=0)
    if act=='idle': b=[0,.35,.8,.35][i]; p.update(bob=-b*.7,handR=[-7.8,.6-b*.5,2.6],handL=[7,.4-b*.5,1.6],pack=-b*.2,wave=i*math.pi/2)
    if act=='walk':
        f=i/8*2*math.pi; s,c=math.sin(f),math.cos(f); p.update(footR=[-2.8,max(0,c)*3.2,s*4.8],footL=[2.8,max(0,-c)*3.2,-s*4.8],bob=abs(c)*1.5-.5,lean=.13,twist=s*.16,tilt=c*.04,handR=[-7.3,.9,1.6-s*2],handL=[7,.9,1.2+s*3.4],wdir=[-.5,.76,.42-s*.15],tail=(.15*c,-.35,-1),wave=f,pack=-abs(s)*.8)
    if act=='swing':
        th=D([150,120,45,-25,-70,-55][i]); tw=D([-34,-30,-4,22,32,20][i]); lead=D([24,14,-4,-18,-26,-10][i]); y=[5.6,5.4,3.8,2,1,1][i]; tilt=[.75,.5,.12,-.12,-.22,-.05][i]; r=[7,7.6,9,9,8,7.4][i]
        k=[0,.3,1,1,.9,.5][i]; p.update(handR=[-1.6-r*math.sin(th),y,.6+r*math.cos(th)],wdir=[-math.sin(th+lead),tilt,math.cos(th+lead)],twist=-tw,lean=.05+.16*k,handL=[6.6,1.4,-1-2*k],footR=[-3,0,-2.6*k],footL=[3,0,3.2*k],bob=-.8*k,tail=(-.5+k,-.6,-.8),wave=i)
    if act=='aim': b=[0,1][i]; p.update(handR=[-2.2,5.2,8.4-b*1.4],handL=[2.6,5,5-b*3.4],wdir=[0,1,.06],footR=[-3,0,-1.6],footL=[3,0,1.8],lean=-.04-.04*b,tail=(.2,-.8,-.6),wave=i)
    if act=='roll':
        a=i/8*2*math.pi; p.update(root=T(0,12.5+math.sin(i/8*math.pi)*2,0)@Rx(a)@T(0,-14.5,-1.5),lean=.95,nod=1.15,footL=[3,6.6,6],footR=[-3,6.6,6],handR=[-4.8,-2,6],handL=[4.8,-2,6],wdir=[0,-.4,1],tail=(0,-.2,-1),tuck=1)
    if act=='hurt': p.update(lean=-.32,nod=-.2,handR=[-8.6,3.6,-1],handL=[8.6,3.6,-1],wdir=[-.8,.6,-.2],footL=[3.4,0,2.6],footR=[-3.4,0,-1.6],tail=(0,-.4,.9))
    if act=='down': p.update(root=T(0,4.6,0)@Rz(D(86))@T(0,-12,0),handR=[-6,3,4],handL=[6.4,-1,3],wdir=[-.2,1,.4],footL=[3,0,2],footR=[-3,0,-1.5],tail=(-.8,-.4,-.5))
    return p

def build(who,act,i,yaw,k=1):
    p=pose(act,i); s=Shot(yaw,k); K=LOOK[who]; root=p['root']@T(0,p['bob'],0); body=root@T(0,10,0)@Ry(p['twist'])@Rx(p['lean'])@Rz(p['tilt']); head=body@T(0,9.2,.3)@Rx(p['nod']-p['lean']*.6-.3)@T(0,6.6,2.2); g=0
    # 다리와 장화
    for sd,ft in ((1,p['footL']),(-1,p['footR'])):
        hip=np.array([sd*2.5,9.6,0]); foot=np.array(ft,float)+[0,2,0]; knee=(hip+foot)/2+[sd*.4,.4,1.2]; M=root; G=2+(sd>0)
        s.add(cone(hip,knee,2.4,2.1),M,K['pants'],grp=G); s.add(cone(knee,foot+[0,.6,0],2.1,2),M,K['boots'],grp=G,l=.1); s.add(ell(foot+[0,-.3,1.3],[2.3,1.9,3.5]),M,K['boots'],grp=G); s.add(cone(knee+[-.1,-.1,0],knee+[.1,-.1,0],2.5,2.5),M,K['boots'],grp=G,l=.7)
    # 몸통, 치마 자락, 허리띠
    s.add(join(1.2,cone([0,1,0],[0,6.6,0],4.7,3.9),cone([0,-1.6,0],[0,1.4,0],5.7,4.4)),body,K['top'],grp=5)
    s.add(ell([0,1.1,0],[5.2,1.15,4.9]),body,K['belt'],grp=5,l=-.2); s.stamp(body,[0,1.1,5],[0,0,1],['gG','Gg'],dict(g=RAMP['gold'][4],G=RAMP['gold'][2]),.45)
    # 배낭: 몸통 상자, 덮개, 주머니, 말아 올린 담요
    pk=body@T(0,p['pack'],0); s.add(box([0,3.6,-6.8],[5,5.2,3.3],1.6),pk,K['pack'],grp=6); s.add(box([0,6.9,-7.3],[5.4,2.2,3.5],1.4),pk,K['pack'],grp=7,l=.9); s.add(box([0,1.4,-10],[3.1,2.3,1.2],.8),pk,K['pack'],grp=8,l=.4)
    s.add(cone([-5.6,10.6,-6.6],[5.6,10.6,-6.6],2.5,2.5),pk,K['roll'],grp=9)
    for x in (-3,3): s.add(cone([x-.5,10.6,-6.6],[x+.5,10.6,-6.6],2.8,2.8),pk,'leather',grp=9,l=-.6); s.stamp(pk,[x,5.2,-10.9],[0,0,-1],['g','g'],dict(g=RAMP['gold'][4]),.3)
    for x in (-3.1,3.1): s.add(cone([x,6.6,3.1],[x*1.05,1.6,4.6],.75,.75),body,'leather',grp=5,l=.4)
    # 팔
    for sd,hd in ((1,p['handL']),(-1,p['handR'])):
        sh=np.array([sd*4.5,6,0]); h=np.array(hd,float); el=(sh+h)/2+[sd*1.1,-1,-.8]; G=10+(sd>0)
        s.add(cone(sh,el,2.3,1.95),body,K['arm'],grp=G,l=.1); s.add(cone(el,h,1.9,1.7),body,K['glove'],grp=G); s.add(ell(h,[2.1,2.1,2.1]),body,K['glove'],grp=G,l=.5)
    K['extra'](s,p,body,head)
    A=s.V@body; h=at(A,p['handR']); v=A[:3,:3]@(np.array(p['wdir'],float)/np.linalg.norm(p['wdir'])); mid=(s.V@body)@np.array([0,3,0,1.])
    return s.done(),[round(h[0]),round(-h[1]),round(math.atan2(v[0],v[1]),2),round(float(math.hypot(v[0],v[1])),2),int(h[2]+v[2]*7>mid[2]+.5)]

EYES=['kk','wk','kk','kk']; BIG={''.join(EYES):['.kkk.','kkkkk','kwwkk','kwwkk','kkkkk','kkkkk','kiikk','.kkk.'],'bb':['.bbb.','bbbbb']}
def face(s,head,iris='#23204a',up=0):
    c=dict(k=iris,w='#ffffff',b='#f08a6a',i='#6a7ac8')
    for sd in (-1,1): s.stamp(head,[sd*3.2,-.7+up,6.3],[sd*.5,.1,1],EYES,c,.3); s.stamp(head,[sd*4.9,-3.5+up,5],[sd*.62,-.1,1],['bb'],c,.62)
    if s.k>1: s.stamp(head,[0,-3.9,5.6],[0,-.2,1],['m'],dict(m='#a8482e'),.5)
def tail(s,M,start,p,ramp,n=3,r=1.7,L=3.4,r1=1.2,grp=14,amp=.5):
    a=np.array(start,float); d=np.array(p['tail'],float); d/=np.linalg.norm(d)
    for k in range(n):
        b=a+d*L+np.array([math.sin(p['wave']+k*1.3)*amp,math.cos(p['wave']+k*1.2)*amp*.8,0]); s.add(cone(a,b,r+(r1-r)*k/n,r+(r1-r)*(k+1)/n),M,ramp,grp=grp); a=b; d=d+[0,-.12,0]
def scarf(s,p,body,ramp): s.add(ell([0,8.2,.4],[4.9,2.1,4.7]),body,ramp,grp=13,l=.2); tail(s,body,[2.4,7.8,-3.6],p,ramp)
def hood_cut(y,z): return lambda q: np.minimum(q[...,2]-z, y-q[...,1])

def boy(s,p,body,head):      # 갈색 머리, 초록 목도리
    scarf(s,p,body,'green'); s.add(ell([0,0,0],[7.1,6.7,6.7]),head,'skin',grp=12); s.add(ell([0,-1.9,6.6],[.8,.7,.8]),head,'skin',grp=12,l=.2)
    for sd in (-1,1): s.add(ell([sd*6.9,-1.2,-.2],[1.4,1.8,1.3]),head,'skin',grp=12,l=-.3)
    H=[cut(ell([0,1.5,-1],[8,7.4,7.4]),hood_cut(3.6,.4))]
    for a,b,r in (([0,6,0],[-1.6,11.6,.4],2.8),([-4,5,0],[-9,9.2,0],2.6),([4,5,-1],[8.8,9.8,-1.4],2.6),([-6,2,-2],[-10.8,3,-3],2.4),([6,2,-2],[10.8,3.4,-3],2.4),([1.6,5.5,-4],[3,10.4,-7.6],2.8),([-3,3,-5],[-5,5.6,-10.4],2.8),([3,1,-5],[5.4,1.4,-10.4],2.8),([-3,-2,-5],[-4.6,-6,-7.6],2.4),([3,-2,-5],[3.6,-6.4,-7.6],2.4)): H.append(cone(a,b,r,.4))
    s.add(join(1.1,*H),head,'hairA',grp=15)
    s.add(join(.6,cone([-3,6.4,3.6],[-6.6,2.2,5.4],2.1,.4),cone([-.6,6.6,4.4],[-2.2,2.6,7],2,.4),cone([2.4,6.4,4.2],[2,2.9,6.9],2,.4),cone([4.6,5.4,3],[6.9,1.6,4.6],1.8,.4)),head,'hairA',grp=16,l=.35)
    face(s,head)
def helm(s,p,body,head):      # 투구와 붉은 깃, 망토
    a=np.array(p['tail'],float)
    for x in (-1,1): s.add(ell([x*5,6.6,0],[2.9,2.4,3]),body,'steel',grp=17+x,l=.2)
    s.add(ell([0,8,.2],[4.7,1.7,4.5]),body,'red',grp=13)
    s.add(ell([0,.4,0],[7.6,7.4,7.5]),head,'steel',grp=12); s.add(cone([0,1.2,-7.2],[0,1.2,7.2],.1,.1),head,'steel',grp=12)
    s.add(cut(ell([0,-.4,.35],[7.5,6.6,7.55]),lambda q: np.maximum(np.abs(q[...,1]+.9)-2.1,2.4-q[...,2])),head,'dark',grp=12,l=-1)
    s.add(cut(ell([0,.4,0],[8.05,7.9,7.95]),lambda q: np.abs(q[...,0])-.95),head,'gold',grp=12,l=.2); s.add(cut(ell([0,.4,0],[8,7.6,7.9]),lambda q: np.abs(q[...,1]-2.4)-.8),head,'gold',grp=12)
    P=[[0,7.6,1.4],[0,11.4,-.6],[0,12,-4.6],[0,9,-8.6],[0,4.6,-10.6]]; w=math.sin(p['wave'])*.7
    for k in range(4): s.add(cone([w*k*.3,*P[k][1:]],[w*(k+1)*.3,*P[k+1][1:]],[1.5,2.5,2.7,2.1][k],[2.5,2.7,2.1,.8][k]),head,'red',grp=19,l=.2)
    c=dict(w='#fff6b0',y='#f9c430')
    for sd in (-1,1): s.stamp(head,[sd*2.9,-.9,7],[sd*.4,0,1],['ww','yy'],c,.5)
def girl(s,p,body,head):      # 주황 머리를 높이 묶고 흰 옷에 청록 목도리
    scarf(s,p,body,'teal'); s.add(ell([0,0,0],[7.1,6.7,6.7]),head,'skin',grp=12); s.add(ell([0,-1.9,6.6],[.8,.7,.8]),head,'skin',grp=12,l=.2)
    for sd in (-1,1): s.add(ell([sd*6.9,-1.2,-.2],[1.3,1.7,1.2]),head,'skin',grp=12,l=-.3)
    s.add(cut(ell([0,1.2,-.9],[7.9,7.3,7.4]),hood_cut(3.6,.4)),head,'hairC',grp=15); s.add(ell([0,6.6,-5.6],[2.3,2.3,2.1]),head,'teal',grp=18,l=.6)
    q=dict(p); d=np.array(p['tail'],float); q['tail']=(d[0]*.8,d[1]*.8-.1,d[2]-.5); tail(s,head,[0,7.4,-7.2],q,'hairC',n=5,r=3.1,L=3,r1=.5,grp=20,amp=.8)
    s.add(join(.6,cone([-1.6,6.6,4],[-6.4,2.4,5.2],2.3,.4),cone([1.2,6.8,4.2],[5.2,2.8,5.8],2.4,.4),cone([-.4,6.8,4.6],[-1.4,3.6,6.9],1.7,.4)),head,'hairC',grp=16,l=.35)
    for sd in (-1,1): s.add(cone([sd*6.7,2.6,1.6],[sd*6.9,-5.4,1.4],1.35,.4),head,'hairC',grp=21,l=.2)
    face(s,head,'#1d4038')
LOOK=dict(
    boy=dict(pants='pants',boots='boot',top='navy',belt='leather',pack='leather',roll='red',arm='navy',glove='pants',extra=boy),
    helm=dict(pants='slate',boots='steel',top='steel',belt='gold',pack='green',roll='cream',arm='slate',glove='steel',extra=helm),
    girl=dict(pants='slate',boots='leather',top='white',belt='red',pack='navy',roll='gold',arm='white',glove='leather',extra=girl))

def png(a):      # 색표를 쓰는 작은 PNG
    h,w=a.shape[:2]; v=a.reshape(-1,4).astype(np.uint32); key=np.where(v[:,3]>0,v[:,0]<<16|v[:,1]<<8|v[:,2],1<<24); u,ix=np.unique(key,return_inverse=True); u=u.tolist(); order=sorted(range(len(u)),key=lambda i:u[i]!=1<<24); pos=np.argsort(order); ix=pos[ix].reshape(h,w).astype(np.uint8); u=[u[i] for i in order]; assert len(u)<=256
    def ch(t,d): return struct.pack('>I',len(d))+t+d+struct.pack('>I',zlib.crc32(t+d))
    raw=b''.join(b'\0'+r.tobytes() for r in ix); return b'\x89PNG\r\n\x1a\n'+ch(b'IHDR',struct.pack('>IIBBBBB',w,h,8,3,0,0,0))+ch(b'PLTE',b''.join(bytes([c>>16&255,c>>8&255,c&255]) for c in u))+ch(b'tRNS',b'\0')+ch(b'IDAT',zlib.compress(raw,9))+ch(b'IEND',b'')
def job(a): return build(*a)
def sheet(rows,out,k=5,bg=(92,143,96)):      # 확인용 모음 그림
    a=np.vstack([np.hstack(r) for r in rows]); b=np.zeros((*a.shape[:2],4),np.uint8); b[...,:3]=bg; b[...,3]=255; m=a[...,3]>0; b[m]=a[m]; b=b.repeat(k,0).repeat(k,1); open(out,'wb').write(png(b))
if __name__=='__main__':
    dirs=[D(45*k) for k in range(8)]
    with Pool(min(10,os.cpu_count()-2)) as pool:
        if sys.argv[1]=='test':
            jobs=[[(w,'idle',0,d) for d in dirs] for w in LOOK]+[[('boy','walk',i,D(45)) for i in range(8)],[('boy','swing',i,D(45)) for i in range(6)]+[('boy','aim',i,D(45)) for i in range(2)],[('girl','roll',i,D(90)) for i in range(8)],[('helm','walk',i,D(90)) for i in range(6)]+[('helm','hurt',0,0),('helm','down',0,0)]]
            r=pool.map(job,[j for l in jobs for j in l],chunksize=1); it=iter(r); sheet([[next(it)[0] for _ in l] for l in jobs],'test.png',3)
            r=pool.map(job,[(w,'idle',0,D(a),2) for w in LOOK for a in (0,30,150)],chunksize=1); sheet([[x[0] for x in r]],'test2.png',2)
        else:
            out={}
            for w in LOOK:
                jobs=[(w,a,i,d) for d in dirs for a,n in ACTS.items() for i in range(n)]; r=pool.map(job,jobs,chunksize=4); n=sum(ACTS.values()); a=np.vstack([np.hstack([r[k*n+j][0] for j in range(n)]) for k in range(8)]); b=png(a); open(f'{w}.png','wb').write(b); out[w]=dict(src='data:image/png;base64,'+base64.b64encode(b).decode(),hand=[x[1] for x in r]); print(w,a.shape,len(b)//1024,'KB')
            for w,x in zip(LOOK,pool.map(job,[(w,'idle',0,D(28),2) for w in LOOK])): a=x[0]; ys,xs=np.where(a[...,3]>0); a=a[ys.min():ys.max()+1,xs.min():xs.max()+1]; out[w]['face']='data:image/png;base64,'+base64.b64encode(png(a)).decode(); print(w,'얼굴',a.shape)
            acts={}; n=0
            for k,v in ACTS.items(): acts[k]=[n,v]; n+=v
            js="// ── 주인공 ── bake.py가 3D 모형을 점으로 찍어 만든 그림. 가로는 동작, 세로는 방향(아래에서 오른쪽으로 45도씩). hand는 [손 x, 손 y, 무기 각도, 보이는 길이, 앞에 있는지]\n'use strict';\nconst ACT = "+json.dumps(acts)+", COLS_H = "+str(n)+";\nconst HEROES = {\n"+''.join(f"    {w}: {{ src: '{o['src']}',\n        face: '{o['face']}',\n        hand: {json.dumps(o['hand'],separators=(',',':'))} }},\n" for w,o in out.items())+"};\n"; open('1_hero.js','w',encoding='utf-8',newline='\n').write(js); print('1_hero.js',len(js)//1024,'KB')
