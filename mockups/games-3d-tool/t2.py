"""저절로 모는 시험: 잠수를 되풀이하며 사고, 황금 가면까지 몇 번 만에 가는지. 화면을 그리지 않고 규칙만 빨리 돌림"""
import sys, json
from cam import *
d = open_page('http://127.0.0.1:8497/games-submarine/index.html', scale=1); print('준비', ready(d))
BOT = r'''
const s=__sub, K=s.keys, out=[]; const pay={clown:8,tang:12,puffer:22,vase:35,chest:90,mask:300}; localStorage.clear(); s.me={coins:0,lv:{air:0,bag:0,engine:0,hull:0},dives:0,found:{},style:'r',won:false,mute:true};
const go=(p)=>{ const dx=p.x-s.sub.p.x,dy=p.y-s.sub.p.y,dz=p.z-s.sub.p.z,h=Math.hypot(dx,dz); let y=Math.atan2(-dx,-dz)-s.sub.yaw; y-=2*Math.PI*Math.round(y/2/Math.PI); for(const k in K) delete K[k]; K.ShiftLeft=1; if(y>.12)K.ArrowLeft=1; if(y<-.12)K.ArrowRight=1; const want=Math.atan2(dy,h); if(want>s.sub.pitch+.1)K.ArrowUp=1; if(want<s.sub.pitch-.1)K.ArrowDown=1; };
let t=100; const cost={air:[60,150],bag:[50,130],engine:[70,160],hull:[90,240]};
for(let n=0;n<14&&!s.me.won;n++){ s.dive(); let i=0,stuck=0,skip=new Set(),tgt=null,tt=0,hurt0=0; 
 while(s.mode==='play'&&i++<60*200){ const lim=s.stat('hull'),v=s.stat('engine'),home=Math.hypot(s.sub.p.x,s.sub.p.y,s.sub.p.z); const back=s.air<home/v*1.25+7||s.bag.length>=s.stat('bag');
  if(back||s.bag.includes('mask')) go({x:0,y:-3,z:0}); else { if(!tgt||tgt.gone||tt>12){ if(tgt&&tt>12)skip.add(tgt); tt=0; let b=null,bs=-1; for(const o of [...s.loot,...s.fish]){ if(o.gone||skip.has(o)||-o.p.y>lim-1.5)continue; const d=Math.hypot(o.p.x-s.sub.p.x,o.p.y-s.sub.p.y,o.p.z-s.sub.p.z); const sc=pay[o.k]/(d+12); if(sc>bs){bs=sc;b=o;} } tgt=b; } tt+=1/60; if(tgt)go(tgt.p); else go({x:0,y:-3,z:0}); }
  if(s.sharks.some(q=>q.p.distanceTo(s.sub.p)<11)) s.sonar(); s.tick(1/60,t+=1/60); }
 for(const k in K) delete K[k]; const c=s.me.coins; const buys=[]; for(let r=0;r<4;r++){ for(const k of ['hull','air','engine','bag']){ const l=s.me.lv[k]; if(l<2&&s.me.coins>=cost[k][l]&&(k==='hull'||s.me.lv.hull>l||l<1)){ s.me.coins-=cost[k][l]; s.me.lv[k]++; buys.push(k); break; } } }
 out.push([n+1,Math.round(i/60)+'초','산소 '+Math.round(s.air),s.bag.join(' '),c,buys.join(' ')]); }
s.show('title'); return JSON.stringify({won:s.me.won,out});'''
r = json.loads(d.execute_script(BOT)); print('가면', r['won']); [print(*x, sep=' | ') for x in r['out']]; print(logs(d)[-3:]); d.quit()
