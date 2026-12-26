"""만든 물건을 이름을 붙여 판별로 찍음 → output/art_hole_ai/show/N-판.png. 다듬은 것이 있으면 그것, 없으면 다듬기 전 것 (게임과 거의 같은 조명, 그림을 찍은 방향 그대로)
python -X utf8 show.py [제목 이름,이름,…]     이름을 주면 그것만 한 장으로"""
import http.server, json, os, re, sys, threading, time
from urllib.parse import quote
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options
HERE = os.path.dirname(os.path.abspath(__file__)); R = os.path.abspath(os.path.join(HERE, '..', '..', '..')); A = R + r'\output\art_hole_ai'; OUT = A + r'\show'; os.makedirs(OUT, exist_ok=True)
KO = dict(x.split(':') for x in '''acorn:도토리 apple:사과 armchair:안락의자 bakery:빵집 ball:비치볼 banana:바나나 basket:바구니 berry:딸기 bin:휴지통 books:책 boot:장화 bread:식빵 broccoli:브로콜리 bucket:모래양동이 bus:버스 bush:덤불 busstop:정류장 cafe:카페 camera:카메라 can:물뿌리개 candy:사탕 car:자동차 carrot:당근 cat:고양이 chair:의자 cheese:치즈 clock:자명종 coffee:거실탁자 cone:고깔 cooker:밥솥 cookie:쿠키 cupboard:찬장 cupcake:컵케이크 cushion:쿠션 dino:공룡 dog:강아지 donut:도넛 dresser:서랍장 drum:북 duck:오리 egg:달걀 engine:장난감기차 fire:소방차 flower:튤립 fountain:분수 frame:액자 fridge:냉장고 garland:깃발줄 gbench:벤치 gift:선물상자 gnome:난쟁이인형 grill:바비큐그릴 guitar:기타 house:빨간지붕집 house2:노란지붕집 hydrant:소화전 icecart:아이스크림수레 jam:딸기잼 kennel:개집 ketchup:케첩 kettle:주전자 lamp:스탠드 lemon:레몬 light:신호등 melon:수박 milk:우유 mixer:반죽기 mower:잔디깎이 mug:머그컵 mushroom:버섯 pan:프라이팬 parasol:파라솔 picnic:소풍바구니 pig:돼지저금통 pine:파인애플 plant:화분 plate:접시 pool:물놀이장 post:우체통 pot:냄비 pots:꽃화분 pudding:푸딩 robot:로봇 rocket:로켓 scooter:스쿠터 shelf:책장 sign:표지판 sink:싱크대 slamp:가로등 slide:미끄럼틀 slipper:슬리퍼 snail:달팽이 soccer:축구공 sofa:소파 stool:스툴 stove:가스레인지 table:식탁 taxi:택시 teddy:곰인형 tent:텐트 toaster:토스터 tomato:토마토 tower:시계탑 trash:거리쓰레기통 tree:나무 trike:세발자전거 tv:텔레비전 tvstand:티비장 van:배달차 vend:자판기 wagon:수레 window:창문'''.split())
assert len(KO) == 112


class H(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, '.js': 'text/javascript', '.glb': 'model/gltf-binary'}
    def translate_path(self, p): p = p.split('?')[0].lstrip('/'); return os.path.join(A, p[3:]) if p.startswith('ai/') else os.path.join(HERE, p) if p.startswith(('node_modules/', 'show.html')) else os.path.join(R, 'app', 'static', p)
    def log_message(self, *a): pass


web = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H); threading.Thread(target=web.serve_forever, daemon=True).start()
b = json.load(open(A + r'\jobs.json', encoding='utf-8')); made = {k for k, v in b.items() if 'glb' in v and os.path.isfile(f'{A}/glb/{k}.glb')}; fixed = {k for k in made if os.path.isfile(f'{A}/fix/{k}/{k}.glb')}
if not b['ball'].get('fixed') and os.path.getmtime(f'{A}/glb/ball.glb') > (os.path.getmtime(f'{A}/fix/ball/ball.glb') if 'ball' in fixed else 0): fixed.discard('ball')
src = open(R + r'\app\static\hole-stages.js', encoding='utf-8').read(); part = re.split(r"\n  \{ id: '", src)[1:5]; seen, page = set(), []; ONLY = sys.argv[2].split(',') if len(sys.argv) > 2 else None
for name, t in zip(('거실', '부엌', '마당', '동네'), part):
    ks = [k for k in KO if k not in seen and (re.search(rf"'{k}'", t))]; seen |= set(ks); page.append((name, ks))
left = [k for k in KO if k not in seen]; page[0][1].extend(left); print('어느 판에도 이름이 안 보인 것', left)
def shot(n, name, ks):
    have = [k for k in ks if k in made]; o = Options(); [o.add_argument(a) for a in ('--headless=new', '--mute-audio', '--use-angle=d3d11', '--enable-gpu', '--ignore-gpu-blocklist', '--hide-scrollbars')]; o.set_capability('goog:loggingPrefs', {'browser': 'ALL'}); d = Chrome(options=o)
    try:
        d.execute_cdp_cmd('Emulation.setDeviceMetricsOverride', {'width': 1500, 'height': 900, 'deviceScaleFactor': 1, 'mobile': False})
        d.get(f'http://127.0.0.1:{web.server_port}/show.html?t=' + quote(name) + '&s=' + quote(f'{len(have)}개' if ONLY else f'{len(ks)}개 가운데 {len(have)}개 만듦') + '&k=' + quote(','.join(f"{k}:{KO[k]}:{'fix' if k in fixed else 'glb'}" for k in have))); end = time.time() + 100
        while d.title != 'ok' and time.time() < end: time.sleep(.2)
        h = d.execute_script('return document.body.offsetHeight'); d.execute_cdp_cmd('Emulation.setDeviceMetricsOverride', {'width': 1500, 'height': h, 'deviceScaleFactor': 1, 'mobile': False}); time.sleep(.3); d.save_screenshot(f'{OUT}/' + (f'{name}.png' if ONLY else f'{n}-{name}.png'))
        print(name, len(have), '/', len(ks), 'x'.join(map(str, (1500, h))), d.title, '| 아직:', ' '.join(KO[k] for k in ks if k not in made), [l['message'][:200] for l in d.get_log('browser') if l['level'] == 'SEVERE'])
    finally: d.quit()
if ONLY: page = [(sys.argv[1], [k for _, ks in page for k in ks if k in ONLY])]
t0 = time.time(); T = [threading.Thread(target=shot, args=(i + 1, *p)) for i, p in enumerate(page)]
for i in (0, 2): [t.start() for t in T[i:i + 2]]; [t.join() for t in T[i:i + 2]]
print('만든 것', len(made), '다듬은 것', len(fixed), f'{time.time() - t0:.0f}초')
