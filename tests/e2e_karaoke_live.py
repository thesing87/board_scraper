"""노래 '음정 연습' 화면: 크롬의 가짜 마이크에 아는 음을 내는 녹음을 꽂고
· 목록의 '음정 연습' → 마이크가 켜지고 지금 음(라3 정확 / 도4 +30 조금 높아요 / 쉬는 중)
· 그래프에 선 · 목표 음 맞추기(라3): 낸 시간·정확한 비율·흔들림이 쌓이고, 다른 음은 반음 몇 개 높다고
· 목표 음을 누르면 피아노 소리, 울리는 동안은 내 노래로 안 셈
· 최고음: 이번 연습 최고 · 내 최고 기록(남음, 넘으면 '새 기록', 지우기)
· 건반·옥타브 넘기기 · 뒤로 가면 마이크가 꺼짐 · 휴대폰 폭 넘침 없음"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
from common import shot_dir
import tempfile, threading, socket, time, math, struct, wave
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, ledger, karaoke
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

karaoke.start = lambda: None
storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
ledger.people()
SHOTS = shot_dir('karaoke_live')

# ---- 가짜 마이크 소리 (되풀이): 0~2초 라3 · 2~4초 도4보다 30센트 높게 · 4~5초 조용 · 5~7초 미4
RATE = 48000
FORM = [1, 0.8, 0.9, 0.5, 0.6, 0.35, 0.2, 0.25, 0.15, 0.1, 0.08, 0.05]   # 목소리처럼 배음이 들쭉날쭉
PLAN = [(2, 57), (2, 60.3), (1, None), (2, 64)]
wav = os.path.join(tempfile.mkdtemp(), 'voice.wav')
frames, ph = bytearray(), 0.0
for sec, m in PLAN:
    f = 440 * 2 ** ((m - 69) / 12) if m else 0
    for i in range(int(RATE * sec)):
        ph += 2 * math.pi * f / RATE
        s = sum(a * math.sin((h + 1) * ph) for h, a in enumerate(FORM)) / 3 if m else 0
        edge = min(1, i / 800, (RATE * sec - i) / 800)   # 음 사이 딸깍 소리 없게
        frames += struct.pack('<h', int(9000 * s * edge))
with wave.open(wav, 'wb') as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE); w.writeframes(bytes(frames))

o = Options()
for a in ['--headless=new', '--window-size=390,844', '--autoplay-policy=no-user-gesture-required',
          '--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream', f'--use-file-for-fake-audio-capture={wav}']:
    o.add_argument(a)
d = Chrome(options=o)
js = d.execute_script
vis = lambda i: js(f"const e = document.getElementById('{i}'); return !!e && !e.hidden && e.offsetHeight > 0")
txt = lambda i: js(f"return document.getElementById('{i}').textContent.replace(/\\s+/g, ' ').trim()")


def wait(cond, seconds=10):
    for _ in range(int(seconds * 10)):
        if cond():
            return
        time.sleep(.1)
    raise AssertionError('기다려도 안 됨')


def watch(seconds):
    """seconds 동안 (음, 판정) 쌍을 모음"""
    seen = set()
    for _ in range(int(seconds * 20)):
        seen.add((txt('pr-n'), txt('pr-verdict')))
        time.sleep(.05)
    return seen


try:
    d.get(BASE + '/karaoke/'); time.sleep(.5)
    js("localStorage.setItem('admin_token', arguments[0])", common.admin_device(d, BASE))
    d.get(BASE + '/karaoke/')
    wait(lambda: vis('app'))
    assert vis('prac-start') and not vis('prac-view')
    # 페이지가 연 마이크를 붙잡아 둠 (뒤로 가면 꺼지는지 보려고)
    js("""window._streams = []; const g = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
          navigator.mediaDevices.getUserMedia = async c => { const s = await g(c); window._streams.push(s); return s; };""")
    js("localStorage.removeItem('karaokePrMode'); localStorage.removeItem('karaokePrTarget'); localStorage.removeItem('karaokePrBest')")
    d.find_element('id', 'prac-start').click()
    wait(lambda: vis('prac-view') and not vis('list-view'))
    assert js("return location.hash") == '#practice'
    wait(lambda: txt('pr-n') not in ('–', ''), 15)
    assert txt('pr-msg') == '', txt('pr-msg')
    assert not vis('pr-keys') and not vis('pr-score')
    seen = watch(8)
    notes = {n for n, _ in seen}
    assert {'라3', '도4', '미4', '–'} <= notes, seen
    assert any(n == '라3' and v.startswith('정확') for n, v in seen), seen
    high = [v for n, v in seen if n == '도4' and v.startswith('조금 높아요')]
    assert high and all(25 <= int(v.split('+')[1].rstrip('센트')) <= 35 for v in high), seen
    assert ('–', '소리를 내 보세요') in seen, seen
    # 지금 음이 바뀌는 데 걸린 시간 대신, 엉뚱한 음(옥타브 틀림 등)이 섞이지 않았는지
    assert notes <= {'라3', '도4', '미4', '–', '시3', '레4', '레#4', '도#4'}, seen   # 음이 바뀌는 순간 한두 칸은 사이 음일 수 있음
    blue = js("""const c = document.getElementById('pr-c'), x = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
                 let n = 0; for (let i = 0; i < x.length; i += 4) if (x[i] < 60 && x[i + 1] < 90 && x[i + 2] > 150) n++; return n""")
    assert blue > 200, blue
    wait(lambda: txt('pr-n') == '도4')
    # 최고음: 0.3초 넘게 낸 음 중 가장 높은 미4 (이번 연습 · 내 최고 기록, 처음 재는 기록이라 '새 기록' 아님)
    assert txt('pr-b-now') == '미4' and txt('pr-b-rec') == '미4', (txt('pr-b-now'), txt('pr-b-rec'))
    assert txt('pr-b-rec-sub').startswith('내 최고 기록 · ') and '새 기록' not in txt('pr-b-rec-sub'), txt('pr-b-rec-sub')
    assert js("return JSON.parse(localStorage.getItem('karaokePrBest')).m") == 64
    assert vis('pr-b-reset')
    d.save_screenshot(os.path.join(SHOTS, '1-free.png'))
    # 내 최고 기록이 라3이었다면 → 다시 들어와 미4를 내면 '새 기록' · 이번 연습 최고는 들어올 때 비움
    js("localStorage.setItem('karaokePrBest', JSON.stringify({ m: 57, at: Date.now() - 86400000 })); KaraokeLive.close(); KaraokeLive.open()")
    assert txt('pr-b-now') == '–' and txt('pr-b-rec') == '라3', (txt('pr-b-now'), txt('pr-b-rec'))
    wait(lambda: txt('pr-b-rec') == '미4', 10)
    assert txt('pr-b-rec-sub') == '내 최고 기록 · 새 기록!', txt('pr-b-rec-sub')
    assert js("return document.getElementById('pr-b-rec-box').classList.contains('new')")
    # 지우기: 확인 창에서 아니요 → 그대로 · 예 → 기록과 이번 연습 최고 모두 비움
    assert js("window.confirm = () => false; document.getElementById('pr-b-reset').click(); return !!localStorage.getItem('karaokePrBest')")
    r = js("""window.confirm = () => true; document.getElementById('pr-b-reset').click();
              return [localStorage.getItem('karaokePrBest'), document.getElementById('pr-b-rec').textContent, document.getElementById('pr-b-now').textContent]""")
    assert r == [None, '–', '–'], r

    # 목표 음 맞추기: 처음 목표는 라3
    # 마이크 소리의 어디쯤에서 재기 시작하는지와 PC가 얼마나 바쁜지는 그때마다 다름 → 화면 안에서 0.01초마다 적어, 소리가 보인 시간과 견줌
    js("""document.getElementById('pr-mode').addEventListener('click', () => {
            const n = document.getElementById('pr-n'), s = document.getElementById('pr-s-time');
            window._log = []; window._rec = setInterval(() => _log.push([performance.now(), n.textContent !== '–', n.className === 'ok', parseFloat(s.textContent)]), 10);
          }, { once: true })""")
    d.find_element('css selector', '#pr-mode [data-m=target]').click()
    assert vis('pr-keys') and vis('pr-score')
    assert txt('pr-tname') == '라3' and txt('pr-thz') == '220Hz', txt('pr-tname')
    assert js("return document.querySelector('#pr-kb .sel').dataset.m") == '57'
    seen = watch(8)
    log, t, pct = js("clearInterval(window._rec); return [window._log, document.getElementById('pr-s-time').textContent, document.getElementById('pr-s-in').textContent]")
    assert any(n == '라3' and v.startswith('정확') for n, v in seen), seen
    assert any(n == '도4' and v == '반음 3개 높아요' for n, v in seen), seen
    assert any(n == '미4' and v == '반음 7개 높아요' for n, v in seen), seen
    t = float(t.rstrip('초')); pct = int(pct.rstrip('%'))
    pairs = list(zip(log, log[1:]))
    span = lambda pick: sum(b[0] - a[0] for a, b in pairs if pick(a)) / 1000
    voiced, right, quiet = span(lambda a: a[1]), span(lambda a: a[2]), span(lambda a: not a[1])
    assert voiced * 0.7 <= t <= voiced + 0.3, (t, voiced, quiet)        # 낸 시간 = 소리가 난 시간 (PC가 바쁘면 조금 덜 셈)
    assert quiet > 0.5 and all(a[3] == b[3] for a, b in pairs if not a[1] and not b[1]), quiet      # 조용한 동안에는 안 늘어남
    assert right > 1 and abs(pct - right * 100 / voiced) <= 6, (pct, right, voiced)       # 라3을 낸 만큼
    assert txt('pr-s-wob').startswith('±'), txt('pr-s-wob')
    d.save_screenshot(os.path.join(SHOTS, '2-target.png'))
    # 다시 재기 → 누른 바로 그때 0부터
    js("document.addEventListener('click', () => { window._zero = document.getElementById('pr-s-time').textContent; }, { once: true })")
    d.find_element('id', 'pr-s-reset').click()
    assert js("return window._zero") == '0.0초', js("return window._zero")
    # 건반: 미 누르면 목표 미3, 옥타브 위로 → 미4 (그때 미4는 정확)
    assert vis('pr-credit') and 'Alexander Holm' in txt('pr-credit')   # 피아노 녹음 만든 사람 (사용 조건)
    js("""window._plays = 0; const st = AudioBufferSourceNode.prototype.start; AudioBufferSourceNode.prototype.start = function (...a) { window._plays++; window._playAt = performance.now(); return st.apply(this, a); };
          const n = document.getElementById('pr-n'), s = document.getElementById('pr-s-time'); window._log = [];
          window._rec = setInterval(() => _log.push([performance.now(), n.textContent !== '–', s.textContent]), 10);""")
    d.find_element('css selector', '#pr-kb [data-m="52"]').click()
    assert txt('pr-tname') == '미3'
    wait(lambda: js("return performance.getEntriesByType('resource').some(r => r.name.endsWith('/piano/51.mp3') && r.responseStatus === 200)"))
    # 피아노 소리가 울리는 동안(2초)에는 마이크 소리를 내 노래로 안 셈 (소리를 받는 동안 센 것은 그대로)
    wait(lambda: js("return window._plays") == 1); time.sleep(2)
    log, at = js("clearInterval(window._rec); return [window._log, window._playAt]")
    during = [x for x in log if at + 60 < x[0] < at + 1900]
    assert sum(x[1] for x in during) > 20 and len({x[2] for x in during}) == 1, (len(during), {x[2] for x in during})
    # 옥타브를 넘길 때는 소리가 안 남. 듣기를 누르면 남
    js("window._plays = 0")
    d.find_element('id', 'pr-oct-up').click(); time.sleep(.4)
    assert js("return window._plays") == 0
    d.find_element('id', 'pr-play').click(); wait(lambda: js("return window._plays") == 1)
    assert txt('pr-tname') == '미4' and js("return localStorage.getItem('karaokePrTarget')") == '64'
    seen = watch(8)
    assert any(n == '미4' and v.startswith('정확') for n, v in seen), seen
    assert any(n == '라3' and v == '반음 7개 낮아요' for n, v in seen), seen
    assert js("return document.documentElement.scrollWidth <= window.innerWidth")
    d.save_screenshot(os.path.join(SHOTS, '3-target-high.png'))

    # 뒤로 → 목록, 마이크 꺼짐 · 다시 들어오면 고른 칸(목표 음)이 그대로
    js("scrollTo(0, 0)")      # 건반을 누르느라 내려가 있으면 '뒤로'가 고정된 위 메뉴 뒤에 있음
    d.find_element('id', 'pr-back').click()
    wait(lambda: vis('list-view') and not vis('prac-view'))
    wait(lambda: js("return window._streams.length > 0 && window._streams.every(s => s.getTracks().every(t => t.readyState === 'ended'))"))
    d.find_element('id', 'prac-start').click()
    wait(lambda: vis('pr-keys') and txt('pr-tname') == '미4')
    wait(lambda: txt('pr-n') not in ('–', ''), 15)
    js("history.back()")
    wait(lambda: vis('list-view'))
    wait(lambda: js("return window._streams.every(s => s.getTracks().every(t => t.readyState === 'ended'))"))

    # 앱(1.66부터): 웹뷰 마이크(getUserMedia) 대신 앱의 마이크 (블루투스 이어폰이 통화 연결로 바뀌어 먹먹하던 것)
    # 가짜 LedgerApp: 처음엔 권한을 묻는 중(perm) → 0.5초 뒤 켜져 0.05초마다 라3·도4+30센트를 번갈아 (1초씩)
    d.execute_cdp_cmd('Page.addScriptToEvaluateOnNewDocument', {'source': """
        window._app = { starts: 0, stops: 0, on: false, error: '', t0: 0, sent: 0 };
        window.LedgerApp = {
            practiceStart() { _app.starts++; _app.error = ''; setTimeout(() => { _app.on = true; _app.t0 = Date.now(); _app.sent = 0; }, 500); return 'perm'; },
            practiceStop() { _app.stops++; _app.on = false; },
            practiceRead() {
                if (!_app.on) return JSON.stringify({ on: false, error: _app.error, notes: [] });
                const due = Math.floor((Date.now() - _app.t0) / 50), notes = [];
                for (; _app.sent < due; _app.sent++) notes.push(Math.floor(_app.sent / 20) % 2 ? 60.3 : 57);
                return JSON.stringify({ on: true, error: '', notes });
            }
        };
        window._gum = 0;
        const g = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
        navigator.mediaDevices.getUserMedia = c => { window._gum++; return g(c); };"""})
    js("localStorage.setItem('karaokePrMode', 'free')")
    d.get(BASE + '/karaoke/')
    wait(lambda: vis('app'))
    d.find_element('id', 'prac-start').click()
    wait(lambda: vis('prac-view'))
    wait(lambda: txt('pr-n') not in ('–', ''), 10)
    seen = watch(3)
    assert any(n == '라3' and v.startswith('정확') for n, v in seen), seen
    assert any(n == '도4' and v.startswith('조금 높아요') for n, v in seen), seen
    assert js("return window._gum") == 0 and js("return window._app.starts") == 1
    assert txt('pr-msg') == '', txt('pr-msg')
    # 앱이 마이크를 놓음(앱을 내렸다 돌아옴) → 페이지가 다시 켬
    js("window._app.on = false")
    wait(lambda: js("return window._app.starts") == 2, 5)
    wait(lambda: js("return window._app.on"), 5)
    # 못 켬(권한 거절 등) → 까닭과 다시 켜기 단추
    js("window._app.on = false; window._app.error = '마이크를 쓰게 허락해 주세요'; window.LedgerApp.practiceStart = () => { _app.starts++; return 'perm'; }")
    wait(lambda: txt('pr-msg') == '마이크를 쓰게 허락해 주세요', 5)
    assert vis('pr-go-wrap') and js("return window._app.stops") >= 1
    starts = js("return window._app.starts")
    time.sleep(1.5)
    assert js("return window._app.starts") == starts   # 오류면 혼자 다시 켜지 않음
    d.save_screenshot(os.path.join(SHOTS, '4-app-mic-error.png'))
    # 뒤로 → 앱 마이크 끔
    stops = js("return window._app.stops")
    d.find_element('id', 'pr-go').click()
    js("history.back()")
    wait(lambda: vis('list-view'))
    wait(lambda: js("return window._app.stops") > stops, 5)
    assert js("return window._gum") == 0
    print('노래 음정 연습 화면 통과')
finally:
    d.quit()
    srv.shutdown()
