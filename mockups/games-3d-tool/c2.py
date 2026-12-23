"""저절로 달리는 시험 (그리지 않고 규칙만): 차 네 대 × 솜씨 셋. 세 바퀴 시간·등수·부딪힘·옮겨진 횟수"""
import json, sys
from cam import *
d = open_page('http://127.0.0.1:8497/games-minicar/index.html', scale=1); print('준비', ready(d))
BOT = r'''
const c=__car,K=c.keys,out=[]; const way=c.way,N=c.N,seg=c.LONG/N;
for(const [skill,look,late,useDrift,noise] of [['서툰',9,.20,0,.5],['보통',13,.10,0,.22],['잘하는',15,.03,1,.08]]) for(const name of ['red','blue','yellow','green']){
 c.me={...c.me,car:name,best:null,lap:null,ghost:null,mute:true}; c.race(); let i=0,hist=[],bumps=0,lost=0,jump=0,air=0,lastv=0,off=0,boosts=0,pb=0,rank0=0; const t0=c.clock+2.6; let started=false;
 while(!c.over&&i++<60*140){ if(!started&&c.clock>=t0){ __car.go(); started=true; }
  const q=c.car,p=way[(q.idx+Math.round(look+q.v*7))%N],want=Math.atan2(p.x-q.x,p.z-q.z)+Math.sin(i*.021)*noise*.5; let e=q.h-want; e-=2*Math.PI*Math.round(e/2/Math.PI); hist.push(e); const s=hist[Math.max(0,hist.length-1-Math.round(late*60))];
  delete K.ArrowLeft; delete K.ArrowRight; delete K.Space; if(s>.07)K.ArrowRight=1; else if(s<-.07)K.ArrowLeft=1; const cv=Math.max(...[10,20,30].map(k=>Math.abs(way[(q.idx+k)%N].c))); if(useDrift&&(q.drift?(Math.abs(e)>.1&&q.charge<1.4):cv>1.0&&Math.abs(e)>.2))K.Space=1;
  const v0=q.v,x0=q.x,z0=q.z; c.step(1/60); if(v0-q.v>.35)bumps++; if(Math.hypot(q.x-x0,q.z-z0)>.12)lost++; if(q.air>.02&&!air){air=1;jump++;} if(q.air<=0)air=0; if(q.off>.28)off++; if(q.boost>pb+.2)boosts++; pb=q.boost; }
 for(const k in K)delete K[k]; const t=c.laps.reduce((a,b)=>a+b,0); out.push([skill,name,c.over?t.toFixed(1)+'초':'못 마침 '+c.laps.length,c.laps.map(x=>x.toFixed(1)).join('/'),c.rank+'등','부딪힘 '+bumps,'옮김 '+lost,'뜀 '+jump,'벗어남 '+(off/60).toFixed(1)+'초','가속 '+boosts]); if(out.length===1)out.push(['유령',...c.ghosts.map(g=>g.name+' '+g.done.toFixed(1))]); }
c.show('title'); return JSON.stringify([c.LONG,out]);'''
r = json.loads(d.execute_script(BOT)); print('한 바퀴', round(r[0], 1), 'm'); [print(*x, sep=' | ') for x in r[1]]; print([x for x in logs(d) if 'shot_' not in x and 'i_' not in x and 'vibrate' not in x][-3:]); d.quit()
