"""동영상 재생 화면(videos.js·videos-kit.js)을 휴대폰처럼 손가락으로: 세운 배치(영상 위·목록 아래), 두 번 두드려 건너뛰기, 꾹 눌러 2배속,
재생바 끌기(천천히), 책갈피, 장면(ffmpeg가 있으면 실제 그림), 구간 되풀이, 서버가 끊겼다 이어질 때 보던 곳부터, 못 여는 영상

시험용 영상(H.264 MP4)은 tests/fixtures/videos/에 두거나 VIDEO_FIXTURES 환경변수로 폴더를 지정
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import board_admin
from common import TESTS_DIR
import tempfile, threading, time, socket, json, shutil, urllib.parse

FIX = os.environ.get('VIDEO_FIXTURES') or os.path.join(TESTS_DIR, 'fixtures', 'videos')
VIDEOS = tempfile.mkdtemp()
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', VIDEOS_DIR=VIDEOS)
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, videos, video_scenes
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

for n in ('가.mp4', '나.mp4', '다.mp4'):
    shutil.copy(os.path.join(FIX, 's.mp4'), os.path.join(VIDEOS, n))
open(os.path.join(VIDEOS, '가.srt'), 'w', encoding='utf-8').write('1\n00:00:00,000 --> 00:00:39,000\n안녕하세요\n')
old = time.time() - 3600
for n in os.listdir(VIDEOS):
    os.utime(os.path.join(VIDEOS, n), (old, old))
storage.init_db()
srv = web_server.ThreadedHTTPServer(('127.0.0.1', 0), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()


class Wire:
    """브라우저와 서버 사이의 줄: cut()으로 끊고(열린 연결도 모두) join()으로 다시 이음"""
    def __init__(self, target):
        self.target, self.up, self.open = target, True, []
        self.sock = socket.create_server(('127.0.0.1', 0))
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self):
        while True:
            a, _ = self.sock.accept()
            if not self.up:
                a.close()
                continue
            b = socket.create_connection(self.target)
            self.open += [a, b]
            for x, y in ((a, b), (b, a)):
                threading.Thread(target=self.pump, args=(x, y), daemon=True).start()

    @staticmethod
    def pump(x, y):
        try:
            while data := x.recv(65536):
                y.sendall(data)
        except OSError:
            pass
        for s in (x, y):
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def cut(self):
        self.up = False
        for s in self.open:
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        self.open = []

    def join(self):
        self.up = True


wire = Wire(srv.server_address)
BASE = f'http://127.0.0.1:{wire.port}'
q = lambda s: urllib.parse.quote(s, safe='')

o = Options()
for a in ['--headless=new', '--window-size=500,900', '--autoplay-policy=no-user-gesture-required', '--mute-audio', '--touch-events=enabled',
          # 손가락만 쓰는 기기: (hover: none), (pointer: coarse)
          '--blink-settings=primaryHoverType=1,availableHoverTypes=1,primaryPointerType=2,availablePointerTypes=2']:
    o.add_argument(a)
d = Chrome(options=o)
js, cdp = d.execute_script, d.execute_cdp_cmd


def size(w, h):
    cdp('Emulation.setDeviceMetricsOverride', {'width': w, 'height': h, 'deviceScaleFactor': 2, 'mobile': True})


def touch(kind, *points):
    cdp('Input.dispatchTouchEvent', {'type': kind, 'touchPoints': [{'x': x, 'y': y} for x, y in points]})


def tap(x, y, hold=.03):
    touch('touchStart', (x, y)); time.sleep(hold); touch('touchEnd')


def box(sel):
    r = js("const r = document.querySelector(arguments[0]).getBoundingClientRect(); return [r.left, r.top, r.width, r.height]", sel)
    assert r[2] and r[3], (sel, r)
    return r


def press(sel):
    x, y, w, h = box(sel)
    tap(x + w / 2, y + h / 2); time.sleep(.4)


def until(expr, seconds=8):
    """화면 상태가 될 때까지 기다림. 걸린 시간을 돌려줌"""
    t0 = time.time()
    while time.time() - t0 < seconds:
        if js('return ' + expr):
            return time.time() - t0
        time.sleep(.1)
    raise AssertionError((expr, js("const v = document.getElementById('video'); return [v.currentTime, v.readyState, v.paused, v.error && v.error.code, document.getElementById('player').className, document.getElementById('player-msg').textContent, document.getElementById('wait-text').textContent]")))


now = lambda: js("return document.getElementById('video').currentTime")
cls = lambda c: js("return document.getElementById('player').classList.contains(arguments[0])", c)
text = lambda i: js("return document.getElementById(arguments[0]).textContent", i)
state = "document.getElementById('video')"
at = lambda sec, play=False: (js(f"{state}.{'play' if play else 'pause'}(); {state}.currentTime = arguments[0]", sec), until(f'{state}.readyState >= 3 && !{state}.seeking'), time.sleep(.2))

try:
    d.get(BASE + '/board/')
    js("localStorage.setItem('admin_token', arguments[0])", board_admin(d, BASE))
    size(390, 800)
    d.get(BASE + '/videos/#v=' + q('가.mp4')); until(f'{state}.readyState >= 3')

    # ---- 세운 배치: 영상은 위, 아래에 제목·단추·이어지는 영상. 가로로 넘치지 않음
    assert cls('is-tall') and js("return document.documentElement.scrollWidth <= innerWidth")
    stage, panel = box('#stage'), box('#panel')
    assert stage[1] == 0 and 215 <= stage[3] <= 480 and abs(panel[1] - stage[3]) < 1.5 and panel[1] + panel[3] >= 799, (stage, panel)
    assert text('pp-title') == '가' and js("return getComputedStyle(document.querySelector('.p-ctrl')).display") == 'none'
    assert js("return [...document.querySelectorAll('#pp-body .pp-info')].map(e => [e.children[0].textContent, e.children[1].textContent])") == [
        ['가', '지금 재생 중'], ['나', '다음에 저절로 이어져요'], ['다', '안 봤어요']]
    # 자막은 재생바 위에
    assert text('subs') == '안녕하세요' and js("return document.getElementById('subs').getBoundingClientRect().bottom") <= box('.sb-track')[1] + 1
    # 소리 막대처럼 PC에만 있는 단추는 없고, 가운데에 큰 단추
    assert js("return getComputedStyle(document.querySelector('.vol-wrap')).display") == 'none' and box('.p-mid .is-l')[2] >= 70

    # ---- 한 번 두드리면 조작 줄이 나왔다 들어갔다 (재생은 그대로), 가운데 단추로 멈춤·재생
    at(2, True); time.sleep(3.4)
    assert not cls('ui-on')
    tap(195, 30); time.sleep(.5); assert cls('ui-on')
    tap(195, 30); time.sleep(.5); assert not cls('ui-on') and not js(f'return {state}.paused')
    tap(195, 30); time.sleep(.5); press('.p-mid .is-l'); assert js(f'return {state}.paused')
    press('.p-mid .is-l'); assert not js(f'return {state}.paused')

    # ---- 오른쪽 두 번 = 10초 앞으로, 이어서 두드리면 쌓임. 왼쪽 두 번 = 뒤로
    at(5); tap(350, 60); time.sleep(.08); tap(350, 60); time.sleep(.12)
    assert abs(now() - 15) < .6 and text('tap-text') == '+10초' and js("return document.getElementById('tap-side').className") == 'tap-side show', (now(), text('tap-text'))
    tap(350, 60); time.sleep(.15)
    assert abs(now() - 25) < .6 and text('tap-text') == '+20초', (now(), text('tap-text'))
    time.sleep(1); tap(30, 60); time.sleep(.08); tap(30, 60); time.sleep(.15)
    assert abs(now() - 15) < .6 and text('tap-text') == '−10초' and js("return document.getElementById('tap-side').classList.contains('is-left')")
    time.sleep(.8); assert not js("return document.getElementById('tap-side').classList.contains('show')")

    # ---- 꾹 누르는 동안만 2배속, 떼면 원래 속도로 그대로 재생
    at(3, True); touch('touchStart', (200, 50)); time.sleep(.8)
    assert js(f'return {state}.playbackRate') == 2 and js("return document.getElementById('hold-pill').classList.contains('show')")
    touch('touchEnd'); time.sleep(.2)
    assert js(f'return {state}.playbackRate') == 1 and not js(f'return {state}.paused') and not js("return document.getElementById('hold-pill').classList.contains('show')")
    # 멈춰 있을 때 꾹은 아무 일도 없음
    at(3); touch('touchStart', (200, 50)); time.sleep(.7); assert js(f'return {state}.playbackRate') == 1; touch('touchEnd'); time.sleep(.5)

    # ---- 재생바: 끄는 동안은 시간만 바뀌고 놓으면 건너뜀. 아래로 내리면 천천히
    at(4); x, y, w, h = box('.sb-track'); y += h / 2
    touch('touchStart', (x + w * .25, y)); touch('touchMove', (x + w * .5, y)); time.sleep(.2)
    assert js("return document.getElementById('seekbar').classList.contains('is-drag')") and text('sb-time') == '0:20' and abs(now() - 4) < .3, (text('sb-time'), now())
    touch('touchMove', (x + w * .5, y + 60)); touch('touchMove', (x + w * .7, y + 60)); time.sleep(.2)      # 20% × 1/4 = 5% (2초)
    assert text('sb-time') in ('0:21', '0:22') and '×1/4' in text('sb-slow'), (text('sb-time'), text('sb-slow'))
    touch('touchEnd'); time.sleep(.6)
    assert abs(now() - 22) < .8 and not js("return document.getElementById('seekbar').classList.contains('is-drag')"), now()

    # ---- 책갈피: 넣고(서버에 저장), 같은 자리는 한 번만, 눌러서 그 자리로, 빼고 되돌리기
    at(8); press('.pp-act[data-act="mark"]'); until("document.getElementById('mark-count').textContent === '1'")
    assert text('seek-osd') == '책갈피를 넣었어요' and js("return document.querySelectorAll('#sb-marks i').length") == 1
    press('.pp-act[data-act="mark"]'); time.sleep(.4)
    assert text('mark-count') == '1' and text('seek-osd') == '이미 책갈피가 있는 곳이에요'
    at(30); press('.pp-act[data-act="mark"]'); until("document.getElementById('mark-count').textContent === '2'")
    press('#pp-tab-marks')
    assert js("return [...document.querySelectorAll('#pp-body .pp-info b')].map(e => e.textContent)") == ['0:08', '0:30']
    press('#pp-body .pp-row'); until(f'Math.abs({state}.currentTime - 8) < 1.5 && !{state}.paused')
    press('[data-unmark]'); until("document.getElementById('mark-count').textContent === '1'")
    assert '0:08' in text('resume-text') and text('resume-start') == '되돌리기'
    press('#resume-start'); until("document.getElementById('mark-count').textContent === '2'")
    assert [m['position'] for m in video_scenes.marks('가.mp4')] == [8, 30], video_scenes.marks('가.mp4')

    # ---- 장면: 아직 없으면 만들어 달라고 하고, 다 되면 저절로 나옴. 누르면 그 장면부터
    press('#pp-tab-scenes'); time.sleep(.5)
    assert '만드는 중' in text('pp-body') and video_scenes.next_want() == '가.mp4', text('pp-body')
    if shutil.which('ffmpeg'):
        assert video_scenes.make('가.mp4', lambda: True) == 'done'
        until("document.querySelectorAll('.pp-scene').length === 6", 12)
        assert js("return [...document.querySelectorAll('.pp-scene i')].map(e => e.textContent)") == ['0:00', '0:06', '0:13', '0:20', '0:26', '0:33']
        assert 'scene-sheet' in js("return document.querySelector('.pp-scene').style.backgroundImage") and '초마다' in text('pp-body')
        assert js("return [...document.querySelectorAll('.pp-scene')].map((e, i) => e.querySelector('svg') ? i : -1).filter(i => i >= 0)") == [1, 4]     # 책갈피 자리
        press('.pp-scene:nth-child(4)'); until(f'Math.abs({state}.currentTime - 20) < 1.5')
        until("document.querySelector('.pp-scene:nth-child(4)').classList.contains('is-on')")
        # 누른 장면에 초점이 남지 않음 (남으면 Space가 멈추지 않고 그 장면을 또 누름)
        assert js("return document.activeElement.tagName") == 'BODY'
        # 재생바를 끌면 그 자리의 장면
        touch('touchStart', (x + w * .5, y)); touch('touchMove', (x + w * .6, y)); time.sleep(.2)
        assert not js("return document.getElementById('sb-scene').hidden") and box('#sb-scene')[2] > 150
        touch('touchMove', (x + w * .02, y)); time.sleep(.2); assert box('#sb-scene')[0] >= 0       # 화면 밖으로 나가지 않음
        touch('touchMove', (x + w * .6, y)); touch('touchEnd'); time.sleep(.5)
    else:
        print('장면: SKIP (ffmpeg 없음)')

    # ---- 구간 되풀이: ⋮에서 시작·끝을 고르면 그 사이만, 한 번 더 누르면 끔
    loop = lambda: (press('#more-btn') if cls('ui-on') else (tap(195, 30), time.sleep(.5), press('#more-btn')), press('[data-more="loop"]'))
    at(10); loop(); assert '여기부터' in text('seek-osd') and not js("return document.getElementById('sb-loop').hidden")
    at(12); loop(); assert '되풀이해요' in text('seek-osd'), text('seek-osd')
    js(f'{state}.play()'); seen = []
    for _ in range(20):
        seen.append(now()); time.sleep(.25)
    assert min(seen) >= 9.8 and max(seen) < 12.7 and any(b < a for a, b in zip(seen, seen[1:])), seen
    loop(); assert text('seek-osd') == '되풀이를 껐어요' and js("return document.getElementById('sb-loop').hidden")
    time.sleep(3); assert now() > 12.5

    # ---- 눕히면 영상이 가득, 아래 조작 줄이 나오고 목록은 오른쪽에
    size(844, 390); time.sleep(.6)
    assert not cls('is-tall') and box('#stage')[2] == 844 and js("return getComputedStyle(document.getElementById('panel')).display") == 'none'
    js(f'{state}.pause()'); time.sleep(.4); press('#panel-btn')
    assert cls('panel-open') and box('#panel')[2] == 300 and box('#stage')[2] == 544
    press('.pp-close'); assert not cls('panel-open')
    size(390, 800); time.sleep(.6); assert cls('is-tall')

    # ---- 서버가 끊기면 알려 주고, 이어지면 보던 곳부터 저절로 (받아 둔 것이 없는 곳으로 가서)
    d.get(BASE + '/videos/'); time.sleep(.5)
    cdp('Network.enable', {}); cdp('Network.setCacheDisabled', {'cacheDisabled': True}); cdp('Network.clearBrowserCache', {})
    cdp('Network.emulateNetworkConditions', {'offline': False, 'latency': 0, 'downloadThroughput': 40000, 'uploadThroughput': 40000})     # 다 받아 버리지 않게 느리게
    d.get(BASE + '/videos/#v=' + q('나.mp4')); d.refresh(); until(f'{state}.readyState >= 3', 25)
    wire.cut(); js(f'{state}.currentTime = 33; {state}.play()')
    until("document.getElementById('wait-text').textContent.includes('인터넷이 끊겼어요') && !document.getElementById('wait').hidden", 25)
    assert js("return document.getElementById('player-msg').hidden"), text('player-msg')
    time.sleep(5)
    wire.join(); cdp('Network.emulateNetworkConditions', {'offline': False, 'latency': 0, 'downloadThroughput': -1, 'uploadThroughput': -1})
    took = until(f"document.getElementById('wait').hidden && {state}.readyState >= 3 && !{state}.paused", 25)
    assert 32.5 <= now() <= 39 and text('player-title') == '나', (now(), text('player-title'))
    print(f'다시 이어짐 {took:.1f}초')

    # ---- 여는 도중에 끊겨도 이어지면 이어 볼 자리부터
    videos.save_progress('다.mp4', 15.0, 40.0)
    d.get(BASE + '/videos/'); d.refresh(); until("document.querySelectorAll('#videos .tile').length === 3")
    wire.cut(); js("location.hash = '#v=' + encodeURIComponent('다.mp4')")
    until("!document.getElementById('wait').hidden && document.getElementById('wait-text').textContent.includes('인터넷이 끊겼어요')", 20)
    wire.join(); until(f"document.getElementById('wait').hidden && {state}.readyState >= 3", 20)
    assert 14 <= now() <= 19, now()

    # ---- 못 여는 영상: 끊긴 것과 헷갈리지 않고 안내
    open(os.path.join(VIDEOS, '라.mp4'), 'wb').write(b'not a video' * 5000); os.utime(os.path.join(VIDEOS, '라.mp4'), (old, old))
    d.get(BASE + '/videos/#v=' + q('라.mp4')); d.refresh()
    until("!document.getElementById('player-msg').hidden", 15)
    assert js("return document.getElementById('wait').hidden") and '없는 영상' in text('player-msg'), text('player-msg')
    print('PLAYER OK')
finally:
    d.quit()
    srv.shutdown()
