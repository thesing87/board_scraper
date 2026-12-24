import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import json, math, socket, tempfile, threading, time, urllib.request
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, ledger, interior_live
from config import OWNER_LOGIN_ID
from selenium.webdriver import ActionChains, Chrome
from selenium.webdriver.chrome.options import Options
interior_live.PING = 0.3   # 끊긴 연결을 빨리 알아채게

# 인테리어 집 밖: 현관문을 열고 나가 마당·대문·길까지 걷고, 벽·울타리는 못 지나감. 벤치에 앉고 그네를 탐. '집으로'로 돌아옴
# 동네 자리(townPlan): 집 크기·모양·현관 쪽이 달라도 현관에서 벤치·그네·길 끝까지 걸어서 닿고, 울타리 밖으로 새지 않음
storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
API, HUB = '/api/ledger/interior', interior_live.HUB


def call(path, body, cookie=''):
    r = urllib.request.Request(BASE + path, data=json.dumps(body).encode(), method='POST', headers={'Content-Type': 'application/json', 'Cookie': cookie})
    with urllib.request.urlopen(r) as res:
        return res.headers.get('Set-Cookie'), json.loads(res.read())


common.owner_login()
me = call('/api/ledger/session', {'action': 'login', 'name': OWNER_LOGIN_ID, 'password': common.OWNER_PASSWORD})[0].split(';')[0]
my_id = ledger.user_for_token(me.split('=', 1)[1])['id']
# 방 하나(600×500), 앞벽(+z) 가운데에 현관. 마당 울타리는 집에서 4.8m 앞(z 980), 길은 그 너머
PLAN = {'room': {'w': 600, 'd': 500, 'h': 240, 'floor': 'oak', 'wall': '#f3ede4', 'shape': 'rect', 'cut': {'pos': 'fr', 'w': 150, 'd': 120, 'off': None},
                 'rooms': [{'id': 13, 'name': '방', 'kind': 'room', 'x': 0, 'z': 0, 'w': 600, 'd': 500}], 'open': []},
        'nextId': 15, 'items': [], 'outside': [], 'parts': [],
        'openings': [{'id': 9, 'type': 'entry', 'wall': 'r13b', 'off': 250, 'w': 100, 'h': 210, 'sill': 0, 'hinge': 'left', 'swing': 'in'}]}
pid = call(API, {'action': 'add', 'name': '산책', 'data': PLAN}, me)[1]['plan']['id']

o = Options()
for a in ['--headless=new', '--window-size=1280,900', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--disable-features=BackForwardCache']:
    o.add_argument(a)
if os.path.exists('/opt/pw-browsers/chromium'):
    o.binary_location = '/opt/pw-browsers/chromium'
d = Chrome(options=o)
d.set_script_timeout(40)
# 소프트웨어로 동네를 그리면 1초에 한 장도 안 나와 걸음이 느려짐 (한 장에 0.05초만큼만 걸음). 여기서는 걷기·부딪힘·자리만 보므로 그리기 명령은 건너뜀
d.execute_cdp_cmd('Page.addScriptToEvaluateOnNewDocument', {'source': "for (const k of ['drawElements','drawArrays','drawElementsInstanced','drawArraysInstanced']) WebGL2RenderingContext.prototype[k] = () => {};"})
js = d.execute_script


def until(f, sec=15):
    end = time.time() + sec
    while time.time() < end:
        if f():
            return True
        time.sleep(0.1)
    return False


pos = lambda: dict(HUB.pos.get((pid, my_id)) or {})
act = lambda: pos().get('a')
btn = lambda i: js("const b=document.getElementById(arguments[0]);return b.classList.contains('hidden')?'':(b.querySelector('span')||b).textContent", i)
key = lambda k: ActionChains(d).send_keys(k).perform()


def stand_at(x, z, yaw=0.0):
    d.get('about:blank')
    assert until(lambda: (pid, my_id) not in HUB.pos), '나가지지 않음'
    with HUB.lock:
        HUB.last[(pid, my_id)] = ({'x': x, 'z': z, 'yaw': yaw, 'a': 'idle'}, time.time())
    d.get(BASE + f'/interior/#{pid}')
    assert until(lambda: pos(), 30), '도면을 못 불러옴'
    js("document.querySelector('[data-view=walk]').click()")
    time.sleep(0.5)


def walk_on(k, done=None, sec=45):   # done이 있으면 되는 대로 끝남 (컴퓨터가 붐비면 걸음이 느려짐)
    """k를 누른 채 done이 될 때까지 (없으면 sec초)"""
    ActionChains(d).key_down('\ue008').key_down(k).perform()   # Shift = 뛰기
    ok = until(done, sec) if done else time.sleep(sec)
    ActionChains(d).key_up(k).key_up('\ue008').perform()
    time.sleep(0.4)
    return ok


# 여러 집: 현관에서 걸어 닿는 곳을 20cm 칸으로 채워 봄 (몸 반지름 22cm)
FLOOD = r"""const done=arguments[arguments.length-1]; import('/interior-town.js').then(({townPlan})=>{ const out=[];
for (const [name,H] of arguments[0]) { const T=townPlan(H), C=20, R=22, L=T.limits, x0=L.x0-300, z0=L.z0-300, nx=Math.ceil((L.x1-L.x0+600)/C), nz=Math.ceil((L.z1-L.z0+600)/C), seen=new Uint8Array(nx*nz);
  const t=12, wall=H.rooms.map(q=>({x0:q.x-t,x1:q.x+q.w+t,z0:q.z-t,z1:q.z+q.d+t})), hit=(x,z)=>[...T.solids,...wall].some(r=>{const dx=x-Math.max(r.x0,Math.min(x,r.x1)),dz=z-Math.max(r.z0,Math.min(z,r.z1));return dx*dx+dz*dz<R*R;})||T.rounds.some(r=>Math.hypot(x-r.x,z-r.z)<r.r+R);
  const e=H.exits[0], st=[[Math.round((e.x+e.n[0]*60-x0)/C),Math.round((e.z+e.n[1]*60-z0)/C)]], at=[]; let leak=false;
  if (hit(x0+st[0][0]*C,z0+st[0][1]*C)) { out.push(name+': 문 앞이 막힘'); continue; }
  while (st.length) { const [i,j]=st.pop(); if (i<0||j<0||i>=nx||j>=nz) { leak=true; continue; } if (seen[i*nz+j]) continue; const x=x0+i*C, z=z0+j*C; if (hit(x,z)) continue; seen[i*nz+j]=1; at.push([x,z]); st.push([i+1,j],[i-1,j],[i,j+1],[i,j-1]); }
  const near=(x,z,r)=>at.some(p=>Math.hypot(p[0]-x,p[1]-z)<r); if (leak) out.push(name+': 울타리 밖으로 샘');
  for (const s of T.seats) if (!near(s.x,s.z,110)) out.push(name+': '+s.key+'에 못 감');
  if (T.seats.filter(s=>s.a==='swing').length!==2||T.seats.length<8) out.push(name+': 자리가 모자람 '+T.seats.length);
  for (const v of [T.ends[0]+1.2,T.ends[1]-1.2]) for (const u of [T.S1+.9,T.R1+.9]) { const [x,z]=T.cm(u,v); if(!near(x,z,60)) out.push(name+': 길 끝에 못 감'); }
  if (JSON.stringify(townPlan(H).solids)!==JSON.stringify(T.solids)) out.push(name+': 할 때마다 다름'); }
done(out); }).catch(e=>done([String(e.stack)]));"""
rect = lambda x, z, w, dd: {'x': x, 'z': z, 'w': w, 'd': dd}


def home(w, dd, rooms, x, z, n):
    return {'w': w, 'd': dd, 'rooms': rooms, 'eave': 240, 'exits': [{'x': x, 'z': z, 'n': n}]}


HOMES = [['앞', home(600, 500, [rect(0, 0, 600, 500)], 300, 512, [0, 1])], ['뒤', home(600, 500, [rect(0, 0, 600, 500)], 60, -12, [0, -1])],
         ['왼쪽', home(1200, 700, [rect(0, 0, 1200, 700)], -12, 650, [-1, 0])], ['오른쪽 끝', home(900, 800, [rect(0, 0, 900, 800)], 912, 40, [1, 0])],
         ['작은 방', home(250, 250, [rect(0, 0, 250, 250)], 125, 262, [0, 1])], ['긴 집', home(300, 1800, [rect(0, 0, 300, 1800)], 312, 1700, [1, 0])],
         ['ㄱ자', home(900, 900, [rect(0, 0, 900, 400), rect(0, 400, 400, 500)], 650, 412, [0, 1])], ['ㄷ자', home(1000, 700, [rect(0, 0, 1000, 300), rect(0, 300, 300, 400), rect(700, 300, 300, 400)], 500, 312, [0, 1])]]
try:
    d.get(BASE + '/interior.css')
    k, v = me.split('=', 1)
    d.add_cookie({'name': k, 'value': v, 'path': '/'})
    js("localStorage.setItem('interior_gesture_seen', JSON.stringify('1'))")

    # ---- 현관: 닫혀 있으면 못 나가고, F로 열면 대문 앞까지 (yaw π = +z, 앞쪽을 봄)
    stand_at(300, 400, 3.1416)
    assert until(lambda: btn('doorBtn') == '열기') and btn('homeBtn') == ''
    walk_on('w', sec=1.2)
    assert pos()['z'] < 482, pos()
    key('f')
    assert until(lambda: btn('doorBtn') == '닫기')
    assert walk_on('w', lambda: pos()['z'] > 1000), pos()   # 마당을 지나 대문(z 980) 밖 보도까지
    assert abs(pos()['x'] - 300) < 40 and until(lambda: btn('homeBtn')), pos()
    # 길을 건너 맞은편 울타리(z 1912)에서 멈춤
    assert walk_on('w', lambda: pos()['z'] > 1800), pos()
    walk_on('w', sec=1.5)
    assert 1860 < pos()['z'] < 1895, pos()
    # 집으로: 현관 안쪽으로
    js("document.getElementById('homeBtn').click()")
    assert until(lambda: pos()['z'] < 480) and abs(pos()['x'] - 300) < 30 and until(lambda: btn('homeBtn') == ''), pos()

    # ---- 마당에서 옆으로: 울타리(집 옆 3m)에 막힘. 집 벽도 밖에서 안으로 못 들어감
    stand_at(100, 930, 1.5708)   # -x쪽을 봄 (데크의 탁자보다 앞쪽 줄)
    walk_on('w', sec=2.5)
    assert -300 < pos()['x'] < -260, pos()
    stand_at(100, 700, 0)   # 집(-z)쪽
    walk_on('w', sec=1.5)
    assert 530 < pos()['z'] < 640, pos()

    # ---- 벤치에 앉기 · 그네 타기 (자리는 모듈에 물어봄)
    seats = d.execute_async_script("const f=arguments[1];import('/interior-town.js').then(m=>f(m.townPlan(arguments[0]).seats))", HOMES[0][1])
    for want, a, name in (('t:p0', 'chair', '앉기'), ('t:s0', 'swing', '그네 타기')):
        s = next(q for q in seats if q['key'] == want)

        stand_at(s['x'] - math.sin(s['yaw']) * 70, s['z'] - math.cos(s['yaw']) * 70)
        assert until(lambda: btn('sitBtn') == name), (want, btn('sitBtn'), pos())
        key('f')
        assert until(lambda: act() == a) and abs(pos()['x'] - s['x']) < 1 and pos()['y'] == s['y'], (pos(), s)
        assert btn('sitBtn') == '일어나기' and btn('lieBtn') == ''
        # 3D 보기로 나가면 동네는 안 보이고, 이름 옆에 산책 중. 돌아오면 앉은 그대로
        js("document.querySelector('[data-view=\"3d\"]').click()")
        assert until(lambda: '산책 중' in js("return document.getElementById('avPeople').textContent"))
        js("document.querySelector('[data-view=walk]').click()")
        assert until(lambda: '산책 중' not in js("return document.getElementById('avPeople').textContent")) and act() == a
        key('f')
        assert until(lambda: act() == 'idle') and 'y' not in pos(), pos()

    # ---- 여러 모양의 집
    bad = d.execute_async_script(FLOOD, HOMES)
    assert bad == [], bad
    errs = [x for x in d.get_log('browser') if x['level'] == 'SEVERE' and 'favicon' not in x['message']] if hasattr(d, 'get_log') else []
    assert not errs, errs
finally:
    d.quit()
print('e2e_interior_town OK')
