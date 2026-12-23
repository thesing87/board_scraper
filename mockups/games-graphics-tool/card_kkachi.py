"""까치네 과일청 목록 카드와 아이콘: 게임 화면의 그리기 함수로 그림 (화면 찍는 도구 안에서 돌림)"""
go('/games/kkachi/',1.5)
def save(code,name): open('E:/git/board_scraper/output/art_tool/out/'+name,'wb').write(base64.b64decode(d.execute_async_script(code).split(',')[1])); print(name,flush=True)
save("""const done=arguments[0]; Promise.all([picture('winter-w')]).then(([im])=>{ baked=0; bakeAll(3); const v=document.createElement('canvas'); v.width=1216; v.height=593; const c=v.getContext('2d'); c.imageSmoothingQuality='high';
 const z=1.0; c.drawImage(im,-60,-150,1344*z,768*z);
 const L=[[10,104,420,.25],[9,300,437,-.3],[8,232,290,.25],[7,64,262,-.2],[6,340,292,.3],[5,150,176,-.15],[4,300,195,.2],[3,362,190,-.2],[2,30,170,.1],[1,92,166,.2],[0,200,190,.2]];
 c.save(); c.translate(760,70); c.scale(.87,.87); c.save(); c.filter='blur(8px)'; oval(c,W/2+20,H+16,W/2+30,15,'rgba(70,35,10,.4)'); c.restore(); jarBack(c,DAY); for(const [l,x,y,a] of L) fruit(c,l,x,y,FRUIT[l].r,a,l%3===1?'joy':''); jarFront(c,DAY); c.restore();
 c.save(); c.translate(440,330); c.scale(2.35,2.35); fruit(c,0,2,15,16,.1,'joy'); magpie(c,3); c.restore(); done(v.toDataURL('image/png')) })""",'card_kkachi.png')
save("""const done=arguments[0]; baked=0; bakeAll(3); const v=document.createElement('canvas'); v.width=v.height=360; const c=v.getContext('2d'); c.imageSmoothingQuality='high'; c.beginPath(); c.roundRect(0,0,360,360,48); c.clip();
 const g=c.createLinearGradient(0,0,0,360); g.addColorStop(0,'#3f9fe0'); g.addColorStop(1,'#d9f0fb'); c.fillStyle=g; c.fillRect(0,0,360,360); fruit(c,10,180,292,140,0,'joy'); fruit(c,3,322,330,52,.2,''); fruit(c,0,34,336,34,-.2,''); c.save(); c.translate(172,166); c.scale(1.42,1.42); magpie(c,3); c.restore(); done(v.toDataURL('image/png'))""",'icon_kkachi.png')
