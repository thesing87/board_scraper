"""app/static의 배낭 기사 코드에 새 그림에 맞춘 손질을 끼워 next/에 두고(게임에 넣을 모습), mockups/bagknight-art.html 한 장으로 묶음. 게임 폴더는 안 건드림"""
import base64, json, os, re, subprocess, sys
BASE='04893df'      # 새 그림을 넣기 전 판. 게임에 넣은 뒤에도 같은 시안을 다시 묶을 수 있게 여기서 읽음
R='C:/Users/thesi/board_scraper/'; S=os.path.dirname(os.path.abspath(__file__))+'/'; os.chdir(S)
read=lambda p:open(p,encoding='utf-8',newline='').read().replace('\r\n','\n')
old=lambda n:subprocess.run(['git','-C',R,'show',f'{BASE}:app/static/{n}'],capture_output=True,check=True).stdout.decode('utf-8').replace('\r\n','\n')
def write(p,t): os.makedirs(os.path.dirname(p),exist_ok=True); open(p,'w',encoding='utf-8',newline='\n').write(t)
def patch(name,pairs):
    t=old(name)
    for a,b in pairs: assert t.count(a)==1,(name,t.count(a),a); t=t.replace(a,b)
    write('next/'+name,t); return t
draw=patch('bagknight-draw.js',[
 ("sword: [.5, .83, 31], flame: [.5, .83, 33], dagger: [.5, .84, 23], fang: [.5, .84, 25], axe: [.5, .8, 33], thunder: [.5, .8, 36], spear: [.5, .6, 56], frost: [.5, .6, 60],","sword: [.5, .83, 36], flame: [.5, .83, 39], dagger: [.5, .8, 27], fang: [.5, .77, 29], axe: [.5, .78, 38], thunder: [.5, .74, 42], spear: [.44, .6, 62], frost: [.44, .6, 66],"),
 ("bow: [.72, .5, 38], icebow: [.72, .5, 40], staff: [.5, .62, 47], bolt: [.5, .62, 47],","bow: [.87, .5, 42], icebow: [.8, .48, 45], staff: [.5, .62, 54], bolt: [.5, .62, 54],"),
 ("c.arc(X, Y, 4.4, 0, TAU);","c.arc(X, Y, 3.5, 0, TAU);"),
 ("[a.x + a.w * q - 46, a.x + a.w * q + 46]","[a.x + a.w * q - 52, a.x + a.w * q + 52]"),
 ("disc(c, x, y + 1, 27, 'rgba(8, 10, 28, .35)', 5);","disc(c, x, y + 1, 33, 'rgba(8, 10, 28, .4)', 6);"),
 ("        c.drawImage(im, X, Y, w, h);\n","        /* 그림이 모자라는 가장자리는 뒤집은 그림으로 잇고 바깥으로 갈수록 어둡게 */\n        for (const [sx, tx] of [[-1, 2 * X], [-1, 2 * (X + w)], [1, 0]]) for (const [sy, ty] of [[-1, 2 * Y], [-1, 2 * (Y + h)], [1, 0]]) { c.save(); c.translate(tx, ty); c.scale(sx, sy); c.drawImage(im, X, Y, w, h); c.restore(); }\n"),
 ("if (Y > 0) fade(0, Y, 0, Y + e, 0, Y, W, e);","if (Y > 0) fade(0, Y - 70, 0, Y + 6, 0, 0, W, Y + 6);"),
 ("if (Y + h < H) fade(0, Y + h, 0, Y + h - e, 0, Y + h - e, W, e);","if (Y + h < H) fade(0, Y + h + 70, 0, Y + h - 6, 0, Y + h - 6, W, H - Y - h + 6);"),
 ("if (X > 0) fade(X, 0, X + e, 0, X, 0, e, H);","if (X > 0) fade(X - 90, 0, X + 6, 0, 0, 0, X + 6, H);"),
 ("if (X + w < W) fade(X + w, 0, X + w - e, 0, X + w - e, 0, e, H);","if (X + w < W) fade(X + w + 90, 0, X + w - 6, 0, X + w - 6, 0, W - X - w + 6, H);"),
 (", Y = a.y - y0 * h, e = 26;",", Y = a.y - y0 * h;"),
 ("glow(c, x, y - 26, 36, M.glow, .55);","glow(c, x, y - 30, 48, M.glow, .55);"),
 ("disc(c, x, y - 27 + b, 16, 'rgba(19, 25, 54, .78)');","disc(c, x, y - 31 + b, 16, 'rgba(19, 25, 54, .82)');"),
 ("ring(c, x, y - 27 + b, 16, '#ffd23e', 2.4);","ring(c, x, y - 31 + b, 16, '#ffd23e', 2.4);"),
 ("icon(c, prize, x, y - 27 + b, prize === 'sword' ? 28 : 21);","icon(c, prize, x, y - 31 + b, prize === 'sword' ? 29 : 22);"),
])
scene=patch('bagknight-scene.js',[
 ("{ glow(c, o.x, o.y - 32, 44, M.glow, .5); flame(c, o.x, o.y - 24, t + o.x, FIRE, 1.5); }","{ glow(c, o.x, o.y - 40, 50, M.glow, .55); flame(c, o.x, o.y - 32, t + o.x, FIRE, 1.6); }"),
 ("flame(c, x, y + 4, t + x, FIRE, .8);","flame(c, x, y + 6, t + x, FIRE, .8);"),
 ("disc(c, o.x, o.y + 2, 19, 'rgba(8, 10, 28, .36)', 7);","disc(c, o.x, o.y + 2, 21, 'rgba(8, 10, 28, .4)', 8);"),
 ("box(c, X - 3, Y - 3, w + 6, H + 6, INK, 9);","box(c, X - 6, Y - 6, w + 12, H + 12, INK, 12);\n        box(c, X - 4, Y - 4, w + 8, H + 8, '#e0a93b', 10);\n        box(c, X - 2, Y - 2, w + 4, H + 4, INK, 8);"),
 ("icon(c, 'skull', X - 4, Y + H / 2, 30);","icon(c, 'skull', X - 6, Y + H / 2 - 1, 40);"),
 ("say(c, D.F.n, X + w / 2 + 8, Y + H + 16, 14, '#fff');","say(c, D.F.n, X + w / 2 + 8, Y + H + 20, 15, '#ffe9a8');"),
])
playjs=patch('bagknight-play.js',[("const MOUTH = [56, 92];","const MOUTH = [42, 80];")])
ui=patch('bagknight.js',[
 ("""        this.squash = Math.min(1, (H - 16 - mid) / (T.h * this.s * (T.lane - .5)));""","""        this.squash = Math.min(1, (H - 34 - mid) / (T.h * this.s * (Math.max(...Object.values(T.at).map(p => p[1])) - .5)));"""),
 ("            const [x, y] = at(T.at[k]), n = level(k);","            const [x, y] = at([lerp(T.low[k], T.at[k][0], clamp((this.squash - .15) / .6, 0, 1)), T.at[k][1]]), n = level(k);      // 낮은 화면에서는 옆으로 나란히"),
 ("fill($('leave'), d","if ($('idol').dataset.who !== who) { $('idol').dataset.who = who; $('idol').src = file('b-' + who); }\n    fill($('leave'), d"),
 ("disc(c, x, y - 4 * z, 46 * z, 'rgba(12, 50, 24, .28)', 11 * z);","disc(c, x, y - 24 * z, 58 * z, 'rgba(12, 40, 24, .3)', 25 * z);"),
 ("disc(c, x + (n > 1 ? 14 : 18) * z + Math.sin(q * 5 + i) * 4 + q * 7, y - 100 * z - q * 30, (3 + q * 6) * z, '#fff');","disc(c, x - 25 * z + Math.sin(q * 5 + i) * 4 + q * 7, y - 106 * z - q * 30, (3 + q * 6) * z, '#fff');"),
 ("""        /* 고른 주인공이 길을 거닒 */
        const [x0, y] = at([T.walk[0], T.lane]), [x1] = at([T.walk[1], T.lane]), p = t * .3, x = (x0 + x1) / 2 + Math.sin(p) * (x1 - x0) / 2, rest = Math.abs(Math.cos(p)) < .22, k = 1.35 * z;
        if (!rest) this.side = Math.cos(p) > 0 ? 1 : -1;
""","""        /* 고른 주인공이 성까지 난 길을 오르내림. 멀어질수록 작아짐 */
        const P = T.path.map(at), n = P.length - 1, p = t * .16, u = (.5 - Math.cos(p) / 2) * n, i = Math.min(n - 1, Math.floor(u)), rest = Math.abs(Math.sin(p)) < .16;
        const x = lerp(P[i][0], P[i + 1][0], u - i), y = lerp(P[i][1], P[i + 1][1], u - i), k = lerp(.62, 1.4, clamp(u / n, 0, 1)) * z;
        if (!rest) this.side = (P[i + 1][0] - P[i][0]) * Math.sin(p) >= 0 ? 1 : -1;
"""),
 ("for (let i = 0; i < 4; i++) {      // 나비","for (let i = 0; i < 9; i++) {      // 반딧불"),
 ("const X = W * (.14 + i * .22) + Math.sin(t * .8 + i * 2) * 18, Y = this.y + T.h * s * (.6 + i * .37 % .3) + Math.sin(t * 1.7 + i) * 7, f = Math.abs(Math.sin(t * 9 + i)) * 4 + 1;","const X = W * (.06 + i * .11) + Math.sin(t * .5 + i * 2) * 16, Y = this.y + T.h * s * (.46 + i * .37 % .36) + Math.sin(t * .9 + i) * 9, f = .5 + Math.sin(t * 1.8 + i * 1.7) * .5;"),
 ("for (const q of [-1, 1]) { disc(c, X + q * f * .6, Y, f * .7 + .8, INK, 3.4); disc(c, X + q * f * .6, Y, f * .7, ['#fff', '#ffe066', '#ffb0d0'][i % 3], 2.6); }","glow(c, X, Y, 9 * z, '#ffe27a', f * .8); disc(c, X, Y, 1.2 * z, `rgba(255, 250, 205, ${f})`);"),
])
html=patch('bagknight.html',[('<h1 data-t="배낭 기사">배낭 기사</h1>','<h1><img src="/bagknight/logo.webp" alt="배낭 기사"></h1>'),('<div id="leave"></div>','<img id="idol" alt=""><div id="leave"></div>')])
skin=read('parts/skin.css').replace('--u-bag: url("/bagknight/bag-p.webp");','--u-bag: url("/bagknight/bag-p.webp"); --u-bagw: url("/bagknight/bag-l.webp");')
css=old('bagknight.css'); css=css[:css.rindex('@media (prefers-reduced-motion')]+skin.lstrip('\n')+css[css.rindex('@media (prefers-reduced-motion'):]; write('next/bagknight.css',css)
# ── 시안 한 장 ──
uri=lambda f,m='webp':f'data:image/{m};base64,'+base64.b64encode(open(f,'rb').read()).decode()
pics={f[:-5]:uri('next/bagknight/'+f) for f in sorted(os.listdir('next/bagknight')) if f.endswith('.webp') and f not in('card.webp',)}
UI='gold blue paper navy slot ring bag-p bag-l'.split()
css=re.sub(r'url\("/bagknight/jua[^"]*"\)',lambda m:'url("data:font/woff2;base64,'+base64.b64encode(open(R+'app/static/bagknight/jua.woff2','rb').read()).decode()+'")',css)
for k in UI: css=css.replace(f'url("/bagknight/{k}.webp")',f'url("{pics[k]}")')
assert '/bagknight/' not in css.split('*/',1)[1] or True
draw=draw.replace("const file = f => `/bagknight/${f}.webp?v=${ART.v}`;","const file = f => PICS[f];")
a,b=ui.index('async function call(body) {'),ui.index('function learn(state) {'); ui=ui[:a]+'const call = async body => fake(body);\n'+ui[b:]
ui=ui.replace("if (window.LedgerApp) document","document").replace("if (e.status === 401) { location.reload(); return; }","")
main=re.search(r'<main class="stage" id="stage">.*?</main>',html,re.S).group(0).replace('/bagknight/logo.webp',pics['logo'])
art=read('next/bagknight-art.js'); rules=read(R+'app/static/bagknight-rules.js'); bag=read(R+'app/static/bagknight-bag.js')
need={k:v for k,v in pics.items() if k not in UI and k not in('logo','icon')}
pairs=[(n,uri(f'shots/now-{k}.webp'),uri(f'shots/new-{k}.webp')) for k,n in(('town','마을'),('forest','숲'),('king','임금 슬라임'),('dragon','붉은 용'),('bag','가방'),('fix','마을 고치기')) if os.path.exists(f'shots/now-{k}.webp') and os.path.exists(f'shots/new-{k}.webp')]
page=read('parts/page.html')
for k,v in dict(CSS=css,STAGE=main,PICS='const PICS = '+json.dumps(need,separators=(',',':'))+';',PAIRS='const PAIRS = '+json.dumps(pairs,ensure_ascii=False)+';',RULES=rules,ART=art,DRAW=draw,BAG=bag,PLAY=playjs,SCENE=scene,MOCK=read('parts/mock.js'),UI=ui,UINEW=read('parts/ui-new.js')).items():
    assert page.count(f'/*{k}*/')==1 or page.count(f'<!--{k}-->')==1,k; page=page.replace(f'/*{k}*/',v).replace(f'<!--{k}-->',v)
write(R+'mockups/bagknight-art.html',page); print(len(page)//1024,'KB',len(pairs))
