"""노래 듣기 화면의 목소리 음정: 음역 요약 · 앞뒤 10초 그래프 · 지금 음(정확/▲/▼/쉬는 중) · 그래프를 눌러 옮기기
· 다른 곡으로 가면 그 곡 음정 · 목소리 없는 곡 · 계산 전 안내 · 편집 화면 위 작은 재생 칸엔 없음 · 휴대폰 폭 넘침 없음"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
from common import shot_dir
import tempfile, threading, socket, time, json, math, struct, wave
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, ledger, karaoke, karaoke_pitch as kp
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

karaoke._ffmpeg = lambda: None
storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
ledger.people()
with storage._db() as conn:
    admin = {'id': conn.execute("SELECT id FROM ledger_users WHERE name = '임기범'").fetchone()['id'], 'name': '임기범'}
SHOTS = shot_dir('karaoke_pitch')
karaoke.TYPES['wav'] = 'audio/wav'
karaoke._queue_pitch = lambda *a, **k: None   # 진짜 음정 계산은 안 함 (numpy·ffmpeg가 있으면 사인파로 계산해 아래 음정 파일을 덮어씀)

# ---- 70초 녹음, 곡 셋 (0·20·40초)
CL = 'rec-20261221-2000-pz'
karaoke.begin(admin, {'client': CL, 'started_at': '2026-12-21 20:00:05'})
os.makedirs(karaoke.DIR, exist_ok=True)
with wave.open(karaoke.part_path(CL), 'wb') as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000)
    w.writeframes(b''.join(struct.pack('<h', int(8000 * math.sin(i / 8))) for i in range(8000 * 70)))
sid = karaoke.finish(admin, {'client': CL, 'size': os.path.getsize(karaoke.part_path(CL)), 'duration': 70,
                             'songs': [{'at': 0, 'title': '밤양갱'}, {'at': 20, 'title': ''}, {'at': 40, 'title': 'Hype Boy'}]})['id']
for _ in range(50):
    if karaoke.session(sid)['session']['status'] == 'ready':
        break
    time.sleep(.1)
os.replace(karaoke.audio_path(sid, 'aac'), karaoke.audio_path(sid, 'wav'))
with storage._db() as conn, conn:
    conn.execute("UPDATE karaoke_sessions SET ext = 'wav' WHERE id = ?", (sid,))
with open(karaoke.peaks_path(sid), 'w') as f:
    json.dump({'step': 0.5, 'peaks': [20 + (i * 7) % 80 for i in range(140)]}, f)
# 첫 곡(0~20초) 음정: 1초마다 음을 바꾸며 0.8초 내고 0.2초 쉼. 5초 언저리는 도5를 +30 높게, 8초 언저리는 솔4를 -30 낮게. 셋째 곡은 목소리 없음
v = []
melody = [64, 64, 67, 69, 67, 72, 69, 67, 67, 64, 62, 64, 67, 69, 71, 72, 74, 72, 69, 67]
for k in range(70 * 20):
    t = k * 0.05
    if t >= 40 or (t % 1) >= 0.8:
        v.append(0)
        continue
    m = melody[int(t) % 20] if t < 20 else 60 + int(t) % 5
    off = 3 if int(t) == 5 else -3 if int(t) == 8 else 0
    v.append(m * 10 + off)
kp.write(karaoke.pitch_path(sid), {'step': 0.05, 'v': v})
karaoke._ffmpeg = lambda: 'ffmpeg'   # 계산 전 곡은 '계산 중'으로 (진짜 ffmpeg는 부르지 않음)
karaoke.start = lambda: None

o = Options()
for a in ['--headless=new', '--window-size=420,900', '--autoplay-policy=no-user-gesture-required']:
    o.add_argument(a)
d = Chrome(options=o)
js = d.execute_script
vis = lambda i: js(f"const e = document.getElementById('{i}'); return !!e && !e.hidden && e.offsetHeight > 0")
txt = lambda i: js(f"return document.getElementById('{i}').textContent.replace(/\\s+/g, ' ').trim()")


def wait(cond, seconds=10):
    for _ in range(int(seconds * 5)):
        if cond():
            return
        time.sleep(.2)
    raise AssertionError('기다려도 안 됨')


def at(t):
    js("const a = document.getElementById('audio'); a.pause(); a.currentTime = arguments[0]; a.dispatchEvent(new Event('timeupdate'))", t)
    time.sleep(.3)


try:
    d.get(BASE + '/karaoke/'); time.sleep(.5)
    js("localStorage.setItem('admin_token', arguments[0])", common.admin_device(d, BASE))
    d.get(BASE + '/karaoke/')      # 같은 주소에 #만 바꾸면 다시 읽지 않으므로 먼저 목록을 연 뒤 #으로
    wait(lambda: vis('app'))
    js("location.hash = arguments[0]", f'#s-{sid}')
    wait(lambda: vis('player') and vis('p-pitch'))
    js("document.getElementById('audio').pause()")
    # 음역 요약 (첫 곡: 레4 ~ 레5, 많이 낸 음 솔4)
    wait(lambda: '음역' in txt('p-range'))
    assert txt('p-range') == '음역 레4 ~ 레5많이 낸 음 솔4', txt('p-range')
    # 지금 음: 정확 · 높음 · 낮음 · 쉬는 중
    at(3.4); assert txt('p-note') == '라4정확', txt('p-note')
    at(5.4); assert txt('p-note') == '도5▲ +30', txt('p-note')
    assert js("return getComputedStyle(document.querySelector('#p-note .c')).color") == 'rgb(220, 38, 38)'
    d.save_screenshot(os.path.join(SHOTS, '1-high.png'))
    at(8.4); assert txt('p-note') == '솔4▼ -30', txt('p-note')
    at(6.9); assert txt('p-note') == '쉬는 중', txt('p-note')
    d.save_screenshot(os.path.join(SHOTS, '2-rest.png'))
    # 그래프에 선이 그려짐 (파란 점이 있음)
    blue = js("""const c = document.getElementById('p-pitch-c'), x = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
                 let n = 0; for (let i = 0; i < x.length; i += 4) if (x[i] < 60 && x[i + 1] < 90 && x[i + 2] > 150) n++; return n""")
    assert blue > 50, blue
    # 그래프를 누르면 그 자리로: 오른쪽 끝 가까이(폭의 95%)
    at(3.0)
    r = js("const r = document.getElementById('p-pitch').getBoundingClientRect(); return [r.left, r.top, r.width, r.height]")
    from selenium.webdriver.common.action_chains import ActionChains
    ActionChains(d).move_to_element_with_offset(d.find_element('id', 'p-pitch'), int(r[2] * 0.45), 0).click().perform()
    time.sleep(.3)
    t = js("return document.getElementById('audio').currentTime")
    assert 8.5 < t < 9.5, t   # 3초 + (0.95 - 0.35) × 10초
    # 둘째 곡: 도4~솔4 언저리
    at(25); wait(lambda: '도4' in txt('p-range'))
    assert txt('p-range').startswith('음역 도4 ~ 미4'), txt('p-range')
    # 셋째 곡: 목소리가 없음 → 안내 한 줄, 그래프 없음
    at(45); wait(lambda: '찾지 못했어요' in txt('p-range'))
    assert not vis('p-pitch') and txt('p-note') == ''
    # 아직 계산 전 (음정 파일 없음): 다른 곡으로 가면 '계산 중' 안내와 빈 그래프 칸
    os.remove(karaoke.pitch_path(sid))
    at(5); wait(lambda: '계산 중' in txt('p-range'))
    assert vis('p-pitch') and vis('p-pitch-wait') and txt('p-note') == ''
    d.save_screenshot(os.path.join(SHOTS, '3-wait.png'))
    # 편집 화면 위 작은 재생 칸엔 음정 없음
    js("location.hash = arguments[0]", f'#e-{sid}'); time.sleep(1)
    assert vis('player') and not vis('p-pitch') and not vis('p-range')
    assert js("return document.documentElement.scrollWidth <= window.innerWidth")
    print('노래 음정 화면 통과')
finally:
    d.quit()
    srv.shutdown()
