import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import http.client, json, socket, tempfile, threading, time, urllib.request
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, ledger, interior, interior_live
from config import OWNER_LOGIN_ID
from selenium.webdriver import ActionChains, Chrome, Keys
from selenium.webdriver.chrome.options import Options
interior_live.PING = 0.3   # 끊긴 연결을 빨리 알아채게

# 인테리어 PC 화면: 채팅은 혼자면 둥근 단추로 접히고 누가 들어오면 펼쳐짐(직접 접거나 펼치면 그 도면을 보는 동안 그대로)
# · 가구 목록은 방별로 접힘(방 밖 가구는 '방 밖') · 도면 복사는 방금 고친 것과 평면도 그림까지 베끼고 두 번 눌러도 하나만
storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
API = '/api/ledger/interior'


def call(path, body=None, cookie=''):
    r = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None, method='POST' if body is not None else 'GET',
                               headers={'Content-Type': 'application/json', 'Cookie': cookie})
    with urllib.request.urlopen(r) as res:
        return res.headers.get('Set-Cookie'), json.loads(res.read())


def login(name, password):
    return call('/api/ledger/session', {'action': 'login', 'name': name, 'password': password})[0].split(';')[0]


common.owner_login()
me = login(OWNER_LOGIN_ID, common.OWNER_PASSWORD)
ledger.signup('예예', 'pw1234')
ledger.approve(next(p['id'] for p in ledger.people()['pending'] if p['name'] == '예예'))
other = login('예예', 'pw1234')
item = lambda i, t, name, x, z, w=60, d=60, **k: {'id': i, 'type': t, 'name': name, 'w': w, 'd': d, 'h': 80, 'color': '#c89b6d', 'x': x, 'z': z, 'y': 0, 'rot': 0, **k}
PLAN = {'room': {'w': 900, 'd': 400, 'h': 240, 'floor': 'oak', 'wall': '#f3ede4', 'shape': 'rect', 'cut': {'pos': 'fr', 'w': 150, 'd': 120, 'off': None},
                 'rooms': [{'id': 13, 'name': '거실', 'kind': 'living', 'x': 0, 'z': 0, 'w': 500, 'd': 400}, {'id': 14, 'name': '침실', 'kind': 'room', 'x': 500, 'z': 0, 'w': 400, 'd': 400},
                           {'id': 15, 'name': '빈방', 'kind': 'room', 'x': 0, 'z': 400, 'w': 300, 'd': 300}], 'open': []},
        'nextId': 20, 'openings': [], 'parts': [], 'outside': [],
        'items': [item(1, 'desk', '책상', 250, 200), item(2, 'chair', '의자', 250, 220), item(3, 'bed', '침대', 700, 200, 150, 200), item(4, 'box', '상자', 1100, 200)]}
pid = call(API, {'action': 'add', 'name': '우리 집', 'data': PLAN}, me)[1]['plan']['id']
IMG = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=='
call(API, {'action': 'under', 'id': pid, 'img': IMG}, me)

o = Options()
for a in ['--headless=new', '--window-size=1280,900', '--use-angle=swiftshader', '--enable-unsafe-swiftshader']:
    o.add_argument(a)
if os.path.exists('/opt/pw-browsers/chromium'):
    o.binary_location = '/opt/pw-browsers/chromium'
d = Chrome(options=o)
js = d.execute_script


def until(f, sec=10):
    end = time.time() + sec
    while time.time() < end:
        if f():
            return True
        time.sleep(0.1)
    return False


def join(plan_id):
    """다른 사람이 들어옴 → 나가게 하는 함수"""
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=60)
    c.request('GET', f'{API}/live?plan={plan_id}', headers={'Cookie': other})
    sock = c.sock
    res = c.getresponse()   # 버리면 연결도 끊기므로 나갈 때까지 들고 있음
    assert res.status == 200

    def leave():
        sock.shutdown(socket.SHUT_RDWR)
        sock.close()
        res.close()
    return leave


fold = lambda: js("return document.getElementById('chatBox').classList.contains('fold')")
who = lambda: js("return document.getElementById('chatWho').textContent")
box = lambda: js("const r=document.getElementById('chatBox').getBoundingClientRect();return [r.width,r.height]")
text = lambda q: js("return document.querySelector(arguments[0]).textContent.trim()", q)
click = lambda q: js("document.querySelector(arguments[0]).click()", q)
heads = lambda: js("return [...document.querySelectorAll('#list .rg button')].map(b=>[b.querySelector('b').textContent,+b.querySelector('em').textContent,!!b.querySelector('.bad'),b.getAttribute('aria-expanded')])")
seen = lambda: js("return [...document.querySelectorAll('#list > li:not(.rg):not(.hidden) .nm')].map(e=>e.textContent)")
plan_id = lambda: int(js("return document.getElementById('planSel').value"))
ALONE, TWO = '혼자 보는 중', '함께 보는 사람 2명'
try:
    d.get(BASE + '/interior.css')
    k, v = me.split('=', 1)
    d.add_cookie({'name': k, 'value': v, 'path': '/'})
    js("localStorage.setItem('interior_gesture_seen', JSON.stringify('1'))")
    d.get(BASE + '/interior/')
    assert until(lambda: js("return document.querySelectorAll('#list .nm').length") == 4 and who() == ALONE and interior_live.HUB.pos, 30), '도면을 못 불러옴'

    # ---- 채팅: 혼자면 둥근 단추, 누가 들어오면 펼쳐지고 나가면 (조금 뒤) 다시 접힘
    time.sleep(0.5)
    assert fold() and max(box()) <= 48 and js("return document.getElementById('chatHead').title") == '채팅 · 혼자 보는 중', box()
    leave = join(pid)
    assert until(lambda: who() == TWO and not fold()) and box()[0] == 300, (who(), box())
    leave()
    assert until(lambda: who() == ALONE) and not fold()   # '나갔어요'를 읽을 동안은 그대로
    assert until(fold, 8), '혼자가 됐는데 안 접힘'
    # 쓰던 말이 있으면 접지 않음
    leave = join(pid)
    assert until(lambda: not fold())
    js("document.getElementById('chatIn').value='쓰는 중'"); leave()
    assert until(lambda: who() == ALONE); time.sleep(5); assert not fold()
    js("document.getElementById('chatIn').value=''")
    # 직접 접으면 누가 들어와도 접힌 채: 새 말은 미리보기와 빨간 숫자로, 미리보기를 누르면 펼쳐짐
    ActionChains(d).move_to_element(d.find_element('id', 'chatHead')).click().perform(); assert fold()   # 진짜 누르기 (한 번도 안 누른 화면은 크롬이 떨림을 막아 오류로 적음)
    leave = join(pid)
    assert until(lambda: who() == TWO); time.sleep(0.5)
    assert fold() and text('#chatN') == '2'
    call(API, {'action': 'chat', 'id': pid, 'text': '여기 봐요'}, other)
    assert until(lambda: text('#chatUnread') == '1') and text('#chatPeek span') == '여기 봐요'
    r = js("const p=document.getElementById('chatPeek').getBoundingClientRect(),h=document.getElementById('chatHead').getBoundingClientRect();return [p.width>0,p.left>=h.right,p.right<innerWidth]")
    assert r == [True, True, True], r
    click('#chatPeek'); assert not fold() and js("return document.activeElement.id") == 'chatIn' and text('#chatUnread') == ''
    # 직접 펼친 뒤에는 혼자가 되어도 그대로
    js("document.activeElement.blur()"); leave()
    assert until(lambda: who() == ALONE); time.sleep(5); assert not fold()

    # ---- 가구 목록: 가구가 있는 방만, 방 밖은 맨 아래. 겹친 가구가 있는 방에는 !
    assert heads() == [['거실', 2, True, 'false'], ['침실', 1, False, 'false'], ['방 밖', 1, True, 'false']], heads()
    assert seen() == []
    js("document.querySelector('#list .rg button').focus()")
    ActionChains(d).send_keys(Keys.ENTER).perform()   # 자판으로도 펼침 (Enter가 채팅으로 가지 않음)
    assert seen() == ['책상', '의자'] and js("return document.activeElement.id") != 'chatIn', seen()
    js("[...document.querySelectorAll('#list .nm')].find(x=>x.textContent==='침대').closest('li').click()")   # 고른 가구의 방도 펼쳐짐, 직접 펼친 방은 그대로
    assert seen() == ['책상', '의자', '침대'] and heads()[1][3] == 'true', (seen(), heads())
    js("[...document.querySelectorAll('#list .nm')].find(x=>x.textContent==='상자').closest('li').click()")
    assert seen() == ['책상', '의자', '상자'], seen()
    click('#list .rg button'); assert seen() == ['상자'], seen()

    # ---- 도면 복사: 방금 고친 것까지 (아직 안 보냈어도) 베끼고, 잇달아 눌러도 하나만
    js("[...document.querySelectorAll('#list .nm')].find(x=>x.textContent==='침대').closest('li').click()")
    click('#planMore'); click('#planCopy')
    assert js("const e=document.getElementById('planName');return [e.value,document.activeElement===e,e.selectionEnd-e.selectionStart]") == ['우리 집 2안', True, 7]
    r = js("const f=q=>document.querySelector(q).getBoundingClientRect(),n=f('#planName');return [n.width,n.top-f('#planSel').bottom,f('#planCancel').right-f('#side').right]")
    assert r[0] >= 100 and r[1] >= 0 and r[2] <= 0, r   # 이름 칸은 도면 줄에 끼지 않고 아래 줄에
    js("const e=document.getElementById('sName');e.value='큰 침대';e.dispatchEvent(new Event('change',{bubbles:true}));document.getElementById('planOk').click();document.getElementById('planOk').click()")
    assert until(lambda: plan_id() != pid)
    time.sleep(1)
    two = plan_id(); a, b = interior.get(pid), interior.get(two)
    assert b['name'] == '우리 집 2안' and len(interior.plans()) == 2, interior.plans()
    assert a['data'] == b['data'] and [i['name'] for i in b['data']['items']] == ['책상', '의자', '큰 침대', '상자'] and b['under'] == IMG
    assert seen() == [] and until(lambda: who() == ALONE and fold())   # 새 도면에서는 목록도 채팅도 처음처럼
    click('#planCopy'); assert js("return document.getElementById('planName').value") == '우리 집 3안'
    click('#planCopy'); assert js("return document.getElementById('planForm').classList.contains('hidden')")
    click('#planNew'); assert js("return [document.getElementById('planName').value, document.getElementById('planOk').textContent]") == ['', '새 도면 만들기']
    click('#planCancel')
    # ⋯를 닫으면 열어 둔 이름 칸도 닫히고, 다시 열어도 닫힌 채
    form = lambda: js("return document.getElementById('planForm').getBoundingClientRect().height>0")
    click('#planRen'); assert form()
    click('#planMore'); assert not form() and js("return document.getElementById('planMore').getAttribute('aria-expanded')") == 'false'
    click('#planMore'); assert not form()
    click('#planRen'); assert form() and js("return document.getElementById('planName').value") == '우리 집 2안'   # 닫힌 뒤 한 번 눌러 바로 열림
    click('#planMore')

    # ---- 조작 안내 글: 좁은 창에서는 다음 줄로 넘어가 잘리지 않고, 아래쪽 단추·채팅·조이스틱과 겹치지 않음. 넓으면 예전처럼 한 줄
    HINT = """const q=s=>{const e=document.querySelector(s); if(!e) return null; const r=e.getBoundingClientRect(); return r.width&&r.height?r:null}, v=q('#view'), h=q('#hint'), hit=[];
      for(const s of ['#camBtns','#joy','#walkPad','#chatBox']){const r=q(s); if(r&&r.left<h.right&&r.right>h.left&&r.top<h.bottom&&r.bottom>h.top) hit.push(s)}
      const c=q('#chatBox'), j=q('#joy'); if(c&&j&&c.bottom>j.top) hit.push('채팅·조이스틱');
      return {in:h.left>=v.left&&h.right<=v.right&&h.bottom<=v.bottom, page:document.documentElement.scrollWidth<=innerWidth, h:Math.round(h.height), up:Math.round(v.bottom-h.bottom), hit}"""
    for v in ('top', '3d', 'walk'):
        click(f'[data-view="{v}"]')
        for w in (2100, 1280, 1024, 800):
            d.set_window_size(w, 900)
            good = lambda r: r['in'] and r['page'] and ((r['h'] <= 33 and r['up'] == 14) if w == 2100 else not r['hit'])
            assert until(lambda: good(js(HINT)), 6), (v, w, js(HINT))
            time.sleep(0.3); r = js(HINT); assert good(r), (v, w, r)   # 자리 잡은 뒤에도 그대로
        assert r['h'] > 40 and r['up'] == 6, (v, r)
    # 한 묶음은 줄 사이에서 끊기지 않음 (줄은 '·'나 '→' 뒤에서만 바뀜)
    assert ' 돌리기' not in js("return document.getElementById('hint').textContent") and '오른쪽\u00a0끌기' in js("return document.getElementById('hint').textContent")
    click('[data-view="3d"]'); d.set_window_size(1280, 900)
    errs = [x for x in d.get_log('browser') if x['level'] == 'SEVERE' and 'favicon.ico' not in x['message']]
    assert not errs, errs
finally:
    d.quit()
print('e2e_interior_pc OK')
