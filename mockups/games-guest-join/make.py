"""손님으로 게임하는 화면에 회원가입을 넣는 시안. 진짜 손님 화면을 임시 서버로 띄우고 그 위에 시안만 얹어 찍음 (앱 코드는 그대로).
    .venv\\Scripts\\python.exe mockups\\games-guest-join\\make.py"""
import base64, ctypes, os, socket, sys, tempfile, threading, time
ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)      # 낮은 우선순위로
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), 'tests'))
import common  # noqa: F401
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
import storage, web_server, guests
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
o = Options()
for a in ('--headless=new', '--window-size=1280,900', '--mute-audio', '--screen-info={1600x1200}', '--use-angle=d3d11', '--enable-gpu', '--ignore-gpu-blocklist', '--hide-scrollbars'):
    o.add_argument(a)
d = Chrome(options=o)
js, cdp = d.execute_script, d.execute_cdp_cmd

CSS = """
.join-btn { flex: none; margin-left: auto; height: 36px; padding: 0 15px; border: 2px solid var(--edge, #111); border-radius: 999px; background: #FFD43B; color: #111; font: 800 13.5px 'Noto Sans KR', 'Malgun Gothic', sans-serif; white-space: nowrap; }
.join-band { grid-column: 1 / -1; display: flex; align-items: center; gap: 12px; padding: 14px 14px 14px 16px; border: 2.5px solid #111; border-radius: 18px; background: #FFF; box-shadow: 4px 4px 0 #111; color: #111; word-break: keep-all; margin-right: 4px; }
.join-band div { flex: 1; min-width: 0; }
.join-band b { display: block; font-size: 16px; font-weight: 800; line-height: 1.35; }
.join-band span { display: block; margin-top: 2px; font-size: 13px; line-height: 1.45; color: #525A66; }
.join-band .join-btn { margin: 0; height: 42px; font-size: 14.5px; }
.join-sheet { position: fixed; inset: 0; z-index: 9999; display: flex; align-items: flex-end; justify-content: center; background: rgba(10,8,20,.55); font: 400 14px/1.45 'Noto Sans KR', 'Malgun Gothic', sans-serif; color: #111; word-break: keep-all; }
.join-box { width: 100%; padding: 20px 18px 24px; border-radius: 24px 24px 0 0; background: #FFF; display: grid; gap: 12px; }
.join-head { display: flex; align-items: flex-start; justify-content: space-between; }
.join-head b { font-size: 19px; font-weight: 800; }
.join-head i { font-style: normal; font-size: 22px; line-height: 1; color: #525A66; padding: 2px 4px; }
.join-say { margin: -6px 0 2px; font-size: 13.5px; color: #525A66; }
.join-box label { display: grid; gap: 5px; font-size: 13px; font-weight: 700; color: #111; }
.join-box label em { font-style: normal; font-weight: 400; color: #525A66; }
.join-box label span { display: flex; align-items: center; height: 46px; padding: 0 13px; border: 1.5px solid #C9C5B8; border-radius: 12px; font-size: 15px; font-weight: 400; color: #6B7280; }
.join-box label span.on { color: #111; }
.join-go { height: 54px; margin-top: 4px; border: 2.5px solid #111; border-radius: 16px; background: #FFD43B; color: #111; font: 800 16px 'Noto Sans KR', 'Malgun Gothic', sans-serif; box-shadow: 3px 3px 0 #111; }
.join-link { text-align: center; font-size: 14px; color: #525A66; }
.join-link u { color: #111; font-weight: 700; text-underline-offset: 3px; }
@media (min-width: 560px) { .join-sheet { align-items: center; } .join-box { width: 440px; border: 2.5px solid #111; border-radius: 24px; } }
"""
TOP = "document.querySelector('.site-top-row').insertAdjacentHTML('beforeend', '<button class=\"join-btn\">회원가입</button>');"
BAND = ("document.querySelector('.games-tools').insertAdjacentHTML('beforebegin', `<div class=\"join-band\"><div><b>회원이 되면 순위에도 올라요</b>"
        "<span>다른 기기에서도 기록이 이어지고, 거실 그랑프리와 검은 종은 함께 할 수 있어요</span></div><button class=\"join-btn\">회원가입</button></div>`);")
FORM = """document.body.insertAdjacentHTML('beforeend', `<div class="join-sheet"><div class="join-box">
<div class="join-head"><b>게임 회원가입</b><i>✕</i></div><p class="join-say">관리자가 허락하면 게임만 쓸 수 있어요. 그동안은 손님으로 계속 하면 돼요.</p>
<label>아이디<span class="on">minsu07</span></label><label>이름<span class="on">민수</span></label><label>비밀번호<span class="on">••••••••</span></label><label>비밀번호 확인<span class="on">••••••••</span></label>
<label><div>관리자에게 한마디 <em>(선택)</em></div><span>누구인지 알려 주세요</span></label>
<button class="join-go">가입 요청</button><div class="join-link">이미 회원이면 <u>로그인</u></div></div></div>`);"""
DONE = """document.body.insertAdjacentHTML('beforeend', `<div class="join-sheet"><div class="join-box">
<div class="join-head"><b>가입 요청을 보냈어요</b><i>✕</i></div><p class="join-say">관리자가 허락하면 아이디 minsu07로 로그인할 수 있어요. 그동안은 손님으로 계속 하면 돼요.</p>
<button class="join-go">게임 계속하기</button></div></div>`);"""


def wait(cond, sec=30):
    end = time.time() + sec
    while time.time() < end:
        if js('return ' + cond):
            return
        time.sleep(.05)
    raise AssertionError(f'기다려도 안 됨: {cond}')


def size(w, h):
    cdp('Emulation.setDeviceMetricsOverride', {'width': w, 'height': h, 'deviceScaleFactor': 2, 'mobile': w < 600})


def style():
    js("const s = document.createElement('style'); s.textContent = arguments[0]; document.head.appendChild(s)", CSS)


def shot(*mock):
    for m in mock:
        js(m)
    time.sleep(.5)
    out = cdp('Page.captureScreenshot', {'format': 'jpeg', 'quality': 88})['data']
    js("document.querySelectorAll('.join-btn, .join-band, .join-sheet').forEach(e => e.remove())")
    return out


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


try:
    links = guests.links()
    size(390, 844)
    d.get(f"{BASE}/play/all/{links['all']['key']}")
    wait("document.getElementById('hole-status').textContent.includes('딸기부터')")
    wait("[...document.images].slice(0, 4).every(i => i.complete && i.naturalWidth)")
    style()
    now, one, two = shot(), shot(TOP), shot(TOP, BAND)
    form, done = shot(TOP, FORM), shot(TOP, DONE)
    size(1280, 800)
    pc = shot(TOP, BAND)
    size(390, 844)
    d.get(f"{BASE}/play/kkachi/{links['kkachi']['key']}")
    wait("typeof page !== 'undefined' && page === 'home' && ready")
    style()
    game = shot("document.querySelector('.guest-tag').style.display = 'none';" + TOP)      # 좁은 화면에서는 제목이 잘리지 않게 '손님으로 하는 중'을 뺌
    js("document.documentElement.classList.add('in-app'); dispatchEvent(new Event('resize'))")
    time.sleep(.5)
    full = shot("document.querySelectorAll('span.to-list').forEach(e => { e.textContent = '회원가입'; e.style.cssText += ';background:#FFD43B;color:#111;font-weight:800' });")
    board('1.jpg', '1안. 위쪽 바에 단추만', '목록과 게임 화면의 오른쪽 위에 늘 ‘회원가입’이 있어요.', [('지금', now, 1), ('1안', one, 1)])
    board('2.jpg', '2안. 단추와 안내 상자 (추천)', '1안에 더해, 목록 맨 위에서 회원이 되면 좋은 점을 알려 줘요.', [('휴대폰', two, 1), ('PC', pc, 1.75)])
    board('3-game.jpg', '게임 화면 (1안·2안 같음)', '좁은 화면에서는 제목이 잘리지 않게 ‘손님으로 하는 중’ 대신 들어가요.', [('위쪽 바가 있을 때', game, 1), ('전체화면일 때', full, 1)])
    board('4-form.jpg', '누르면 뜨는 창 (1안·2안 같음)', '하던 화면을 떠나지 않고 그 자리에서 가입 요청을 보내요.', [('가입 창', form, 1), ('보낸 뒤', done, 1)])
    print('OK')
finally:
    d.quit()
    srv.shutdown()
