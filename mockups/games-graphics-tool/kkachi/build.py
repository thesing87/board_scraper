"""app/static의 까치네 과일청 코드에 새 그림에 맞춘 손질을 끼워 next/에 두고(게임에 넣을 모습), mockups/kkachi-art.html 한 장으로 묶음. 게임 폴더는 안 건드림"""
import base64, json, os, re, sys
R='C:/Users/thesi/board_scraper/'; os.chdir(R+'output/art_kkachi')
read=lambda p:open(p,encoding='utf-8',newline='').read().replace('\r\n','\n')
def write(p,t): open(p,'w',encoding='utf-8',newline='\n').write(t)
def patch(name,pairs):
    t=read(R+'app/static/'+name)
    for a,b in pairs: assert t.count(a)==1,(name,t.count(a),a[:90]); t=t.replace(a,b)
    write('next/'+name,t); return t
def between(t,a,b): i=t.index(a); return t[i:t.index(b,i)]
src=read(R+'app/static/kkachi-art.js')
art=patch('kkachi-art.js',[
 (between(src,'const FACE = [','const MOUTH ='),read('parts/face.js')),
 (between(src,'function pupil(','/* 눈동자는 따로'),read('parts/pupil.js')),
 (between(src,'function face(','/* 과일 한 겹씩 */'),read('parts/facefn.js')),
 (between(src,'function light(','const SPREAD ='),read('parts/light.js')),
 (between(src,"    { base: '#ee2f3b'",'];\n\n/* ───────── 얼굴'),read('parts/look.js')),
 (between(src,'/* 꽃과 잎. r은','/* 잠자리: 오른쪽을 봄 */'),''),
 (between(src,'/* 잠자리: 오른쪽을 봄 */',src[-30:]) + src[-30:],read('parts/bits.js')),
])
d=read(R+'app/static/kkachi-draw.js')
draw=patch('kkachi-draw.js',[
 ("glass: ['rgba(247,252,255,.7)', 'rgba(226,242,250,.78)'], tint: '#a9dcf2', guide: 'rgba(20,48,92,.5)', shade: 'rgba(70,35,10,.34)' }","glass: ['rgba(238,248,255,.34)', 'rgba(226,240,250,.5)'], rim: 'rgba(104,150,182,.34)', edge: 'rgba(62,104,138,.5)', guide: 'rgba(20,48,92,.6)', shade: 'rgba(40,18,6,.5)' }"),
 ("glass: ['rgba(44,64,122,.5)', 'rgba(30,42,88,.4)'], tint: '#7fa9e6', guide: 'rgba(214,228,255,.6)', shade: 'rgba(5,6,20,.55)' }","glass: ['rgba(52,72,132,.3)', 'rgba(30,42,88,.42)'], rim: 'rgba(120,160,220,.22)', edge: 'rgba(10,18,52,.5)', guide: 'rgba(226,236,255,.75)', shade: 'rgba(3,4,14,.62)' }"),
 ("{ line: wide ? .895 : .872 };     // line: 그림에서 평상의 뒤쪽 끝이 있는 높이","{ line: wide ? .835 : .81 };     // line: 그림에서 병 바닥이 닿을 높이"),
 (between(d,"function jarBack(c, T = hues()) {","/* ── 구워 둔 그림 ── "),read('parts/jar.js')),
 ("const lip = (c, a, b, color, wide, cap = 'butt') => { c.beginPath(); c.ellipse(W / 2, -3, W / 2 + 11, 11, 0, a, b); c.strokeStyle = color; c.lineWidth = wide; c.lineCap = cap; c.stroke(); };\n",""),
 ("x = ex + er * 2.7 + 5, top = ey - er * 2.7 - 4, low = ey + er * 1.5 + 5 + er * 2.2 + 4,","x = ex + er * 3 + 5, top = ey - er * 2.7 - 4, low = ey + er * 1.5 + 5 + er * 2.2 + 4,"),
 ("-er, -er * 1.2, er * 2, er * 2.4, size, q => pupil(q, er, wide), s * ex + gx * er * .35, ey + gy * er * .4)","-er * 1.25, -er * 1.5, er * 2.5, er * 3, size, q => pupil(q, er, wide, FACE[l].w), s * ex + gx * er * .35, ey + gy * er * .4)"),
 ("Math.min(0, ...list.map(([l, , y]) => y - FRUIT[l].r)), room = 78 - most;","Math.min(0, ...list.map(([l, , y]) => y - FRUIT[l].r)), room = 146 - most;"),
 ("c.translate(W / 2, Math.min(0, most + 6) - 2);\n    if (most < -6)","c.translate(W / 2, Math.min(0, most + 26) - 2);\n    if (most < -26)"),
 ("c.fillStyle = '#fff'; c.beginPath(); c.roundRect(-130, -60, 260, 122, 12); c.fill();\n        c.strokeStyle = '#d5362a'; c.lineWidth = 4; c.beginPath(); c.roundRect(-121, -51, 242, 104, 7); c.stroke();","c.fillStyle = '#fff6e2'; c.beginPath(); c.roundRect(-130, -60, 260, 122, 12); c.fill();\n        c.strokeStyle = '#c8362b'; c.lineWidth = 3; c.setLineDash([9, 6]); c.beginPath(); c.roundRect(-121, -51, 242, 104, 7); c.stroke(); c.setLineDash([]);"),
 (between(d,"/* k: 네 가지 가운데 몇 번째 */","function drift("),read('parts/speck.js')),
 ("r: SNOW ? .8 + Math.random() * 1.9 : FLY ? 1 : 5 + Math.random() * 3,","r: SNOW ? i % 4 === 3 ? 4 + Math.random() * 3 : 1.6 + Math.random() * 2.6 : FLY ? 1 : 7 + Math.random() * 5,"),
 ("else c.scale(f.r / 10, f.r / 10);","else { if (f.k === 3) c.rotate(f.p + clockT * .3); c.scale(f.r / 10, f.r / 10); }"),
 ("const glass = (c, front) => stamp(c, `jar ${front} ${dark}`, -20, -24, W + 40, H + 44, 1,","const glass = (c, front) => stamp(c, `jar ${front} ${dark}`, -24, -30, W + 48, H + 56, 1,"),
 ("const SPAN = 128, magpie = (c, i) => stamp(c, `bird ${i}`, -SPAN * BIRD_FOOT, 3 - SPAN * BIRD_TALL, SPAN, SPAN * BIRD_TALL, 1, q => { q.imageSmoothingQuality = 'high'; q.drawImage(SHEET, ...BIRDS[i], -SPAN * BIRD_FOOT, 3 - SPAN * BIRD_TALL, SPAN, SPAN * BIRD_TALL); });","const SPAN = 152, magpie = (c, i) => stamp(c, `bird ${i}`, -SPAN * BIRD_FOOT, 3 - SPAN * BIRD_DROP, SPAN, SPAN * BIRD_TALL, 1, q => { q.imageSmoothingQuality = 'high'; q.drawImage(SHEET, ...BIRDS[i], -SPAN * BIRD_FOOT, 3 - SPAN * BIRD_DROP, SPAN, SPAN * BIRD_TALL); });"),
])
u=read(R+'app/static/kkachi.js')
ui=patch('kkachi.js',[
 ("WING = 190,","WING = 212,"),
 (between(u,"/* 손으로 그린 제목:","const url = v =>"),"/* 그림 제목: 세로 화면은 한 줄, 넓은 화면은 까치가 앉은 두 줄 */\nconst logo = () => wideNow() ? '<img class=\"two-line\" src=\"/kkachi/logo2.webp?v=' + ART_V + '\" width=\"485\" height=\"437\" alt=\"까치네 과일청\">' : '<img src=\"/kkachi/logo1.webp?v=' + ART_V + '\" width=\"750\" height=\"138\" alt=\"까치네 과일청\">';\n"),
])
css=read(R+'app/static/kkachi.css'); cut=css.rindex('@media (prefers-reduced-motion'); css=css[:cut]+read('parts/skin.css')+css[cut:]; write('next/kkachi.css',css)
html=read(R+'app/static/kkachi.html'); i=html.index('<!-- 손으로 그린 제목'); j=html.index('</template>')+len('</template>\n'); html=html[:i]+html[j:]; write('next/kkachi.html',html)

if 'game' in sys.argv: print('next/ 준비됨'); sys.exit()     # 게임에 넣을 때는 시안을 다시 묶지 않음
# ── 시안 한 장 ──
uri=lambda f:'data:image/webp;base64,'+base64.b64encode(open(f,'rb').read()).decode()
pics={f[:-5]:uri('next/kkachi/'+f) for f in sorted(os.listdir('next/kkachi'))}
for k in ('paper','paper-night','button','shelf'): css=css.replace(f'url("/kkachi/{k}.webp?v=1")',f'url("{pics.pop(k)}")')
assert '"/kkachi/' not in css
draw=draw.replace("i.src = `/kkachi/${k}.webp?v=${ART_V}`;","i.src = PICS[k];").replace("const SEASON = [","let SEASON = window.MOCK || [").replace("const SNOW =","let SNOW =").replace("const FLY =","let FLY =").replace("`speck ${k} ${dark}`","`speck ${SEASON} ${k} ${dark}`")
assert draw.count('let SEASON')==1 and draw.count('PICS[k]')==1 and draw.count('speck ${SEASON}')==1
ui=re.sub(r"'<img class=\"two-line\" src=\"/kkachi/logo2.webp\?v=' \+ ART_V \+ '\"","'<img class=\"two-line\" src=\"' + PICS.logo2 + '\"",ui); ui=ui.replace("'<img src=\"/kkachi/logo1.webp?v=' + ART_V + '\"","'<img src=\"' + PICS.logo1 + '\"")
a,b=ui.index('async function call(body) {'),ui.index('const who = ()'); ui=ui[:a]+'const call = async body => fake(body);\n'+ui[b:]
ui=ui.replace("SOUND.load(SEASON, '/kkachi-sound.js');","").replace("if (e.status === 401) { location.reload(); return; }","").replace('href="/games/">‹ 게임','hidden>')
a="const t = $('title')?.getBoundingClientRect(), p = $('panel')?.getBoundingClientRect();"; assert ui.count(a)==1
ui=ui.replace(a,"const up = stage.getBoundingClientRect().top, box = id => { const e = $(id), r = e && e.getBoundingClientRect(); return r && { right: r.right, top: r.top - up, bottom: r.bottom - up }; }, t = box('title'), p = box('panel');")     # 시안은 위쪽 줄만큼 무대가 내려와 있음
assert '/kkachi/' not in ui.split("'use strict'")[1].replace('/api/games/kkachi',''),re.findall(r'.{40}/kkachi/.{20}',ui)
main=re.search(r'<main class="stage" id="stage">.*?</main>',html,re.S).group(0)
pairs=[(n,uri(f'shots/now-{k}.webp'),uri(f'shots/new-{k}.webp')) for k,n in (('home','처음 화면'),('play','담는 중'),('night','밤'),('over','다 담은 병'),('wide','넓은 화면')) if os.path.exists(f'shots/now-{k}.webp') and os.path.exists(f'shots/new-{k}.webp')]
page=read('parts/page.html')
for k,v in dict(CSS=css,STAGE=main,PICS='const PICS = '+json.dumps(pics,separators=(',',':'))+';',PAIRS='const PAIRS = '+json.dumps(pairs,ensure_ascii=False)+';',SIM=read(R+'app/static/kkachi-sim.js'),ATLAS=read('next/kkachi-atlas.js'),ART=art,DRAW=draw,MOCK=read('parts/mock.js'),UI=ui,BAR=read('parts/bar.js')).items():
    assert (page.count(f'/*{k}*/')==1) != (page.count(f'<!--{k}-->')==1),k; page=page.replace(f'/*{k}*/',v).replace(f'<!--{k}-->',v)
write(R+'mockups/kkachi-art.html',page); print(len(page)//1024,'KB',len(pairs),'짝')
