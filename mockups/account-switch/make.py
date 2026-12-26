"""아이디 전환과 게임별 허락의 시안. 진짜 화면을 임시 서버로 띄우고 그 위에 시안만 얹어 찍음 (앱 코드는 그대로).
    .venv\\Scripts\\python.exe mockups\\account-switch\\make.py"""
import base64, ctypes, os, socket, sys, tempfile, threading, time
ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)      # 낮은 우선순위로
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), 'tests'))
import common
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='아빠')
import accounts, storage, web_server
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

storage.init_db()
owner = common.owner_login()


def member(login_id, name, features):
    accounts.signup(login_id, name, 'pw123456')
    with storage._db() as conn:
        uid = conn.execute("SELECT id FROM ledger_users WHERE login_id = ?", (login_id,)).fetchone()[0]
    accounts.approve(uid)
    accounts.set_features(uid, features)
    return uid


member('minsu07', '민수', ['yeye', 'games'])
kid = accounts.login('minsu07', 'pw123456')[0]
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
o = Options()
for a in ('--headless=new', '--window-size=1280,900', '--mute-audio', '--screen-info={1600x1200}', '--hide-scrollbars'):
    o.add_argument(a)
d = Chrome(options=o)
js, cdp = d.execute_script, d.execute_cdp_cmd

GAMES = [('sudoku', '스도쿠'), ('seogo', '서고의 밤'), ('kkachi', '까치네 과일청'), ('bagknight', '배낭 기사'), ('submarine', '심해 잠수정'),
         ('minicar', '거실 그랑프리'), ('skyisle', '구름섬 날씨지기'), ('hole', '꿀꺽 구멍'), ('blackbell', '검은 종')]
ON = ('sudoku', 'kkachi', 'minicar', 'hole')

CSS = """
.mk { font-family: 'Noto Sans KR', 'Malgun Gothic', sans-serif; word-break: keep-all; box-sizing: border-box; }
.mk * { box-sizing: border-box; }
.mk-face { flex: none; display: inline-flex; align-items: center; justify-content: center; width: 40px; height: 40px; border-radius: 50%; border: 2px solid #111; background: #FFD43B; color: #111; font-weight: 800; font-size: 16px; }
.mk-face.b { background: #BFE3FF; } .mk-face.c { background: #FFD0DC; }
.mk-face.s { width: 30px; height: 30px; font-size: 13px; }
.mk-pill { display: inline-flex; align-items: center; gap: 7px; height: 38px; padding: 0 12px 0 4px; border: 2px solid #111; border-radius: 999px; background: #fff; color: #111; font-size: 14px; font-weight: 700; }
.mk-row { display: flex; align-items: center; gap: 12px; min-height: 62px; padding: 9px 14px; border-radius: 14px; }
.mk-row.on { background: #FFF6CC; }
.mk-row .t { flex: 1; min-width: 0; font-size: 16px; font-weight: 700; color: #111; }
.mk-row .t small { display: block; font-size: 13px; font-weight: 400; color: #525A66; }
.mk-row .e { font-size: 13px; color: #525A66; white-space: nowrap; }
.mk-row .plus { width: 40px; height: 40px; border-radius: 50%; border: 2px dashed #8A8F98; display: inline-flex; align-items: center; justify-content: center; font-size: 20px; color: #525A66; flex: none; }
.mk-sheet { position: fixed; inset: 0; z-index: 9999; display: flex; align-items: flex-end; justify-content: center; background: rgba(10,8,20,.5); }
.mk-box { width: 100%; padding: 20px 14px 24px; border-radius: 24px 24px 0 0; background: #fff; display: grid; gap: 4px; }
.mk-box > b { font-size: 19px; font-weight: 800; padding: 0 6px 8px; color: #111; }
.mk-box > p { margin: -4px 6px 8px; font-size: 14px; line-height: 1.5; color: #525A66; }
.mk-line { height: 1px; background: #ECEDEF; margin: 6px 8px; }
.mk-out { text-align: center; padding: 12px; font-size: 14.5px; color: #C2410C; font-weight: 600; }
.mk-in { display: flex; align-items: center; height: 50px; margin: 4px 6px 8px; padding: 0 14px; border: 2px solid #111; border-radius: 12px; font-size: 18px; letter-spacing: 3px; color: #111; }
.mk-go { height: 54px; margin: 4px 6px 0; border: 2.5px solid #111; border-radius: 16px; background: #FFD43B; color: #111; font: 800 16px 'Noto Sans KR', 'Malgun Gothic', sans-serif; box-shadow: 3px 3px 0 #111; }
.mk-drop { position: fixed; z-index: 9999; width: 320px; padding: 10px; border: 2px solid #111; border-radius: 18px; background: #fff; box-shadow: 4px 4px 0 #111; display: grid; gap: 2px; }
.mk-games { margin-left: 60px; padding: 10px; border-radius: 10px; background: var(--surface-muted); }
.mk-games-t { display: flex; align-items: center; justify-content: space-between; gap: 8px; font-size: 12.5px; font-weight: 700; color: var(--muted); margin-bottom: 8px; }
.mk-tiles { display: grid; grid-template-columns: repeat(auto-fill, minmax(84px, 1fr)); gap: 8px; }
.mk-tile { position: relative; padding: 8px 4px 7px; border: 2px solid var(--border); border-radius: 12px; background: var(--surface); text-align: center; font-size: 11.5px; line-height: 1.3; color: var(--faint); }
.mk-tile img { display: block; width: 46px; height: 46px; margin: 0 auto 5px; border-radius: 10px; object-fit: cover; filter: grayscale(1); opacity: .45; }
.mk-tile.on { border-color: var(--yeye); color: var(--text); font-weight: 700; } .mk-tile.on img { filter: none; opacity: 1; }
.mk-tile.on::after { content: '✓'; position: absolute; top: -7px; right: -5px; width: 20px; height: 20px; border-radius: 50%; background: var(--yeye); color: #fff; font-size: 12px; line-height: 20px; }
@media (max-width: 560px) { .mk-games { margin-left: 0; } }
"""
face = lambda n, c='', s='': f'<span class="mk-face {c} {s}">{n}</span>'
row = lambda f, name, sub, end='', on='': f'<div class="mk-row {on}">{f}<span class="t">{name}<small>{sub}</small></span><span class="e">{end}</span></div>'
ROWS = (row(face('아'), '아빠', '관리자', '✓ 지금', 'on') + row(face('민', 'b'), '민수', 'minsu07') + row(face('엄', 'c'), '엄마', 'mom1'))
MORE = '<div class="mk-row"><span class="plus">+</span><span class="t">다른 아이디 더하기</span></div>'
OUT = '<div class="mk-line"></div><div class="mk-out">이 아이디 로그아웃</div>'
KID_ROWS = row(face('민', 'b'), '민수', 'minsu07', '✓ 지금', 'on') + row(face('아'), '아빠', '관리자', '🔒 비밀번호') + row(face('엄', 'c'), '엄마', 'mom1')
sheet = lambda inner: f"document.body.insertAdjacentHTML('beforeend', `<div class=\"mk mk-sheet\"><div class=\"mk-box\">{inner}</div></div>`);"
SHEET = sheet('<b>아이디 바꾸기</b>' + ROWS + MORE + OUT)
KID_SHEET = sheet('<b>아이디 바꾸기</b>' + KID_ROWS + MORE + OUT)
LOCK = sheet('<b>아빠로 바꾸기</b><p>관리자 아이디로 돌아갈 때는 비밀번호를 한 번 넣어요.</p><div class="mk-in">••••••••</div><button class="mk-go">바꾸기</button>')
GREET = lambda n, c: ("document.getElementById('greet-date').insertAdjacentHTML('beforeend', "
                      "`<span class=\"mk mk-pill\" style=\"height:30px;padding:0 11px;margin-left:10px;font-size:12.5px;vertical-align:middle\">⇄ 아이디 바꾸기</span>`);")
SETROWS = ("const w = document.getElementById('logout').closest('.set-grp'); w.classList.add('mk'); w.firstElementChild.remove(); w.insertAdjacentHTML('afterbegin', `" + ROWS + MORE + OUT + "`);"
           "w.scrollIntoView({block: 'center'});")
TOPBTN = f"(document.querySelector('.site-theme-btn')?.parentElement || document.querySelector('.site-top-row')).insertAdjacentHTML('beforeend', `<span class=\"mk mk-pill\" id=\"mk-top\">{face('아', '', 's')}아빠</span>`);"
DROP = ("const r = document.getElementById('mk-top').getBoundingClientRect(); document.body.insertAdjacentHTML('beforeend', `<div class=\"mk mk-drop\" style=\"top:${r.bottom + 8}px;right:${innerWidth - r.right}px\">" + ROWS + MORE + OUT + "</div>`);")
AT = "document.querySelector('[data-feature=games][data-user]:not(:disabled)').closest('.features')"
ALLCHIP = '<label class="chip"><input type="checkbox"{}>모든 게임 (새 게임도)</label>'
CHIPS = (f"{AT}.insertAdjacentHTML('beforeend', `<div class=\"groups\"><span class=\"groups-title\">할 게임 · 9개 중 4개</span><div class=\"chips\">{ALLCHIP.format('')}"
         + ''.join(f'<label class="chip"><input type="checkbox"{" checked" if g in ON else ""}>{n}</label>' for g, n in GAMES) + f"</div></div>`); {AT}.closest('.person').scrollIntoView({{block: 'center'}});")
pic = lambda g: '/sudoku/card.webp' if g == 'sudoku' else f'/{g}/icon.webp'
TILES = (f"{AT}.insertAdjacentHTML('beforeend', `<div class=\"mk mk-games\"><div class=\"mk-games-t\"><span>할 게임 · 9개 중 4개</span>{ALLCHIP.format('')}</div><div class=\"mk-tiles\">"
         + ''.join(f'<div class="mk-tile{" on" if g in ON else ""}"><img src="{pic(g)}">{n}</div>' for g, n in GAMES) + f"</div></div>`); {AT}.closest('.person').scrollIntoView({{block: 'center'}});")
ONLYON = f"const on = {list(ON)}; document.querySelectorAll('.game').forEach(e => {{ if (!on.includes(e.id.slice(5))) (e.closest('.game-slot') || e).remove(); }});"


def wait(cond, sec=30):
    end = time.time() + sec
    while time.time() < end:
        if js('return ' + cond):
            return
        time.sleep(.05)
    raise AssertionError(f'기다려도 안 됨: {cond}')


def size(w, h):
    cdp('Emulation.setDeviceMetricsOverride', {'width': w, 'height': h, 'deviceScaleFactor': 2, 'mobile': w < 600})


def login(token):
    d.get(BASE + '/tokens.css')
    js("localStorage.clear()")
    for name, path in (('board_session', '/'), ('ledger_session', '/api/ledger/')):
        cdp('Network.setCookie', {'name': name, 'value': token, 'url': BASE + path, 'path': path})


def shot(url, ready, *mock):
    d.get('about:blank')
    d.get(BASE + url)
    wait(ready)
    js("const s = document.createElement('style'); s.textContent = arguments[0]; document.head.appendChild(s)", CSS)
    for m in mock:
        js(m)
    wait("[...document.images].filter(i => { const r = i.getBoundingClientRect(); return r.width && r.top < innerHeight; }).every(i => i.complete)")
    time.sleep(.4)
    return cdp('Page.captureScreenshot', {'format': 'jpeg', 'quality': 88})['data']


def board(name, title, about, cells):
    """그림 여러 장을 설명과 함께 세로 그림 한 장(폭 1080)으로"""
    figs = ''.join(f'<figure style="flex:{f}"><figcaption>{cap}</figcaption><img src="data:image/jpeg;base64,{b}"></figure>' for cap, b, f in cells)
    html = f"""<!DOCTYPE html><meta charset="utf-8"><style>body{{margin:0;width:1080px;box-sizing:border-box;padding:40px 36px 44px;background:#F7F6F2;color:#111;font-family:'Noto Sans KR','Malgun Gothic',sans-serif;word-break:keep-all}}
h1{{margin:0;font-size:42px;font-weight:800}}p{{margin:8px 0 26px;font-size:26px;line-height:1.45;color:#444B55}}.row{{display:flex;gap:28px;align-items:flex-start}}figure{{margin:0;min-width:0}}
figcaption{{margin-bottom:12px;font-size:25px;font-weight:700}}img{{display:block;width:100%;border:3px solid #111;border-radius:22px;box-sizing:border-box}}</style><h1>{title}</h1><p>{about}</p><div class="row">{figs}</div>"""
    d.get('about:blank')
    js('document.open(); document.write(arguments[0]); document.close()', html)
    wait("[...document.images].every(i => i.complete && i.naturalWidth)")
    cdp('Emulation.setDeviceMetricsOverride', {'width': 1080, 'height': 800, 'deviceScaleFactor': 1, 'mobile': False})
    h = js("return Math.ceil(document.body.getBoundingClientRect().height)")
    data = cdp('Page.captureScreenshot', {'format': 'jpeg', 'quality': 88, 'captureBeyondViewport': True, 'clip': {'x': 0, 'y': 0, 'width': 1080, 'height': h, 'scale': 1}})['data']
    with open(os.path.join(HERE, name), 'wb') as f:
        f.write(base64.b64decode(data))


HOME = "document.getElementById('greet-name').textContent.includes('님')"
SET = "!document.getElementById('set-view').hidden && document.getElementById('who').textContent"
ADMIN = "document.querySelector('[data-feature=games]')"
LIST = "document.getElementById('hole-status').textContent.includes('딸기부터')"
try:
    size(390, 844)
    login(owner)
    a1 = shot('/yeye/#settings', SET, SETROWS)
    a0 = shot('/yeye/', HOME)
    a2 = shot('/yeye/', HOME, GREET('아빠', ''))
    a2s = shot('/yeye/', HOME, GREET('아빠', ''), SHEET)
    b1, b2 = shot('/admin/', ADMIN, CHIPS), shot('/admin/', ADMIN, TILES)
    size(1100, 700)
    pc = shot('/games/', LIST, TOPBTN, DROP)
    size(390, 844)
    login(kid)
    k1, k2 = shot('/yeye/', HOME, GREET('민수', 'b'), KID_SHEET), shot('/yeye/', HOME, GREET('민수', 'b'), LOCK)
    kg, kall = shot('/games/', LIST, ONLYON), shot('/games/', LIST)
    board('1-switch-a.jpg', '아이디 전환 1안. 설정에서만', '홈 → 설정 → 계정에 이 기기의 아이디가 모여 있고, 누르면 바뀌어요.', [('설정 화면', a1, 1), ('지금 첫 화면은 그대로', a0, 1)])
    size(390, 844)
    board('2-switch-b.jpg', '아이디 전환 2안. 첫 화면에서 바로 (추천)', '홈의 인사말 위 ‘아이디 바꾸기’를 누르면 창이 올라와요. 설정에도 같은 목록이 있어요.', [('홈 화면', a2, 1), ('누르면', a2s, 1)])
    board('3-switch-pc.jpg', '2안을 PC에서 볼 때', '모든 화면의 오른쪽 위에 지금 쓰는 이름이 보이고, 누르면 목록이 펼쳐져요.', [('게임 목록에서', pc, 1)])
    board('4-lock.jpg', '아이가 관리자로 바꾸려 할 때', '관리자 아이디로 돌아갈 때만 비밀번호를 물어요. 다른 아이디끼리는 바로 바뀌어요.', [('민수로 쓰는 중', k1, 1), ('‘아빠’를 누르면', k2, 1)])
    board('5-games.jpg', '회원마다 할 게임 고르기 (관리자 페이지)', '‘게임’을 켜면 아래에 할 게임이 펼쳐져요. 누르면 바로 저장돼요.', [('가안. 이름만', b1, 1), ('나안. 그림과 함께 (추천)', b2, 1)])
    board('6-kid.jpg', '민수가 보는 게임 목록', '허락한 게임만 보여요. 나머지는 주소를 직접 쳐도 열리지 않아요.', [('게임 네 개만 허락', kg, 1), ('지금 (모두 보임)', kall, 1)])
    print('OK')
finally:
    d.quit()
    srv.shutdown()
