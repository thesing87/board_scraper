"""노래 듣기 화면의 목소리 음정: 음역 요약 · 곡 전체 지도(파형 자리) · 앞뒤 5초(3·10초) 그래프와 지금 음(정확/▲/▼/쉬는 중) · 누르거나 끌어 옮기기
· 보이는 음은 위아래로 안 잘림 (음역 요약에 안 드는 잠깐 나온 음도), 그래프는 보이는 음을 따라 부드럽게 옮김 · 잠깐 튄 음은 안 보임
· 다시 들어 볼 곳(비율·많이 벗어난 음) · 배속 · 소절 반복 · 기준음(길게 낸 음에서만) · 다른 화면으로 가면 꺼짐
· 다른 곡으로 가면 그 곡 음정 · 목소리 없는 곡 · 계산 전 안내 · 편집 화면은 파형만 · 폴더 녹음 · 분석이 어디까지 됐나(분석 중·간이·정밀, 목록에도) · 어두운 화면 · 좁은 폭 넘침 없음"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
from common import shot_dir
import tempfile, threading, socket, time, json, math, struct, wave
MUSIC = tempfile.mkdtemp()
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범', KARAOKE_MUSIC_DIR=MUSIC)
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, ledger, karaoke, karaoke_pitch as kp
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.action_chains import ActionChains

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
# 첫 곡(0~20초) 음정: 1초마다 음을 바꾸며 0.8초 내고 0.2초 쉼. 5초 언저리는 도5를 +30 높게, 8·12초 언저리는 솔4를 -30·-40 낮게. 셋째 곡은 목소리 없음
# 2.2초에 솔3, 15.2초에 라5를 0.4초씩 (쉬지 않고 이어서): 3%가 안 돼 음역 요약에는 안 들지만 그래프에서 잘리면 안 됨
v = []
melody = [64, 64, 67, 69, 67, 72, 69, 67, 67, 64, 62, 64, 67, 69, 71, 72, 74, 72, 69, 67]
for k in range(70 * 20):
    t = k * 0.05
    if t >= 40 or (t % 1) >= 0.8:
        v.append(0)
        continue
    m = melody[int(t) % 20] if t < 20 else 60 + int(t) % 5
    m = [60, 63, 61, 64][int((t - 30) / 0.15 + 0.01) % 4] if 29.99 < t < 30.75 else m   # 둘째 곡 10초 언저리: 0.15초씩 다섯 음 (기준음 시험)
    m = 55 if 2.199 < t < 2.599 else 81 if 15.199 < t < 15.599 else m
    off = {5: 3, 8: -3, 12: -4}.get(int(t), 0) if t < 20 else 0
    v.append(m * 10 + off)
v[68] = v[69] = 990          # 3.4초에 0.1초 튄 음: 지우고 앞뒤 음으로 이음 (아래 '라4 정확')
kp.write(karaoke.pitch_path(sid), {'step': 0.05, 'v': v})
# 폴더 녹음 (곡마다 파일): 6초씩 두 곡, 라4를 1.5초 내고 0.5초 쉼
for name, mt in [('2026-10-06 하나.wav', 1791290880), ('2026-10-06 둘.wav', 1791291480)]:
    with wave.open(os.path.join(MUSIC, name), 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000)
        w.writeframes(b''.join(struct.pack('<h', int(6000 * math.sin(i / 6))) for i in range(8000 * 6)))
    os.utime(os.path.join(MUSIC, name), (mt, mt))
karaoke._ffmpeg, karaoke._probe_duration, karaoke.compute_peaks = lambda: 'ffmpeg', lambda ffmpeg, path: 6, lambda ffmpeg, path: [50] * 12
karaoke.scan()
fid = next(s['id'] for s in karaoke.state()['sessions'] if s['id'] != sid)
for g in karaoke.session(fid)['items']:
    kp.write(karaoke.song_pitch_path(g['id']), {'step': 0.05, 'v': [690 if k * 0.05 % 2 < 1.5 else 0 for k in range(120)]})
karaoke._ffmpeg = lambda: 'ffmpeg'   # 계산 전 곡은 '계산 중'으로 (진짜 ffmpeg는 부르지 않음)
karaoke.start = lambda: None

o = Options()
o.set_capability('goog:loggingPrefs', {'browser': 'ALL'})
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


P = lambda: js('return window.karaokePitch()')
audio = lambda k: js(f"return document.getElementById('audio').{k}")
click = lambda i: js(f"document.getElementById('{i}').click()")


def at(t):
    js("const a = document.getElementById('audio'); a.pause(); a.currentTime = arguments[0]; a.dispatchEvent(new Event('timeupdate'))", t)
    time.sleep(.2)


def tap(i, fx, drag=0):
    """그 칸의 가로 fx(0~1) 자리를 누름. drag: 누른 채 옆으로 끄는 px"""
    w = js(f"return document.getElementById('{i}').getBoundingClientRect().width")
    a = ActionChains(d).move_to_element_with_offset(d.find_element('id', i), round(w * (fx - .5)), 20).click_and_hold()
    (a.move_by_offset(drag, 0) if drag else a).release().perform()
    time.sleep(.3)


def px(x, y, i='p-pitch-c'):
    return js(f"return [...document.getElementById('{i}').getContext('2d').getImageData(arguments[0], arguments[1], 1, 1).data].slice(0, 3)", x, y)


try:
    d.get(BASE + '/karaoke/'); time.sleep(.5)
    js("localStorage.setItem('admin_token', arguments[0]); localStorage.setItem('theme', 'light')", common.admin_device(d, BASE))
    d.get(BASE + '/karaoke/')      # 같은 주소에 #만 바꾸면 다시 읽지 않으므로 먼저 목록을 연 뒤 #으로
    wait(lambda: vis('app'))
    js("location.hash = arguments[0]", f'#s-{sid}')
    wait(lambda: vis('player') and P()['on'])
    js("document.getElementById('audio').pause()")
    # 음역 요약 (첫 곡: 레4 ~ 레5, 많이 낸 음 솔4) · 파형 자리에는 지도
    assert txt('p-range') == '음역 레4 ~ 레5많이 낸 음 솔4간이분석완료', txt('p-range')
    assert vis('p-map') and vis('p-pitch') and vis('p-key') and not vis('wave')
    # 지금 음: 정확 · 높음 · 낮음 · 쉬는 중. 이름표(빨간 줄 위)와 왼쪽 건반이 그 색
    line = 32 + (js("return document.getElementById('p-pitch').clientWidth") - 32) * .35
    at(3.4); assert P()['now'] == '라4 정확', P()
    at(5.4); assert P()['now'] == '도5 ▲ 30', P()
    assert px(int(line) - 20, 4) == [220, 38, 38], px(int(line) - 20, 4)
    keys = "const c = document.getElementById('p-pitch-c'), x = c.getContext('2d').getImageData(1, 0, 1, c.height).data; let n = 0; for (let i = 0; i < x.length; i += 4) if (x[i] === 220 && x[i + 1] === 38) n++; return n"
    assert 8 <= js(keys) < 20, js(keys)
    d.save_screenshot(os.path.join(SHOTS, '1-high.png'))
    at(8.4); assert P()['now'] == '솔4 ▼ 30', P()
    at(6.9); assert P()['now'] == '쉬는 중' and js(keys) == 0, P()
    d.save_screenshot(os.path.join(SHOTS, '2-rest.png'))
    # 음마다 이름이 붙음 (쪼개진 짧은 음 넷은 자리가 있으면)
    assert P()['bars'] == 24 and P()['named'][0] >= 22, P()
    # 다시 들어 볼 곳: 비율의 합은 100, 많이 벗어난 음 셋
    assert P()['share'] == [84, 5, 11], P()['share']
    assert txt('p-spots').endswith('0:04 도5 ▲ 300:07 솔4 ▼ 300:11 솔4 ▼ 40'), txt('p-spots')
    # 위아래로 안 잘림: 곡을 0.05초씩 훑으며, 이름표 띠(위 22px) 바로 위와 맨 아래 2px에 막대(진한 색)·선(진한 회색)이 닿는 때가 없음. 빨간 줄·이름표는 빼고 봄
    # 도 줄(가로선)의 높이도 재서: 그래프가 옮겨 가되 한 번에 뛰지 않음, 같은 자리로 돌아오면 같은 그림 (지나온 길과 무관)
    scan = """const a = document.getElementById('audio'), c = document.getElementById('p-pitch-c'), x = c.getContext('2d'), W = c.width, H = c.height, px = Math.round(arguments[0]);
        const at = t => { a.currentTime = t; a.dispatchEvent(new Event('timeupdate')); };
        const drawn = y => { const d = x.getImageData(0, y, W, 2).data; for (let i = 0; i < d.length; i += 4) { const col = i / 4 % W, lo = Math.min(d[i], d[i + 1], d[i + 2]), hi = Math.max(d[i], d[i + 1], d[i + 2]);
            if (col >= 32 && Math.abs(col - px) > (y < 30 ? 60 : 3) && d[i + 3] && (hi - lo > 40 || hi < 140)) return true; } return false; };
        const lines = () => { const d = x.getImageData(40, 0, 1, H).data, r = []; for (let y = 0; y < H; y++) if (d[y * 4] === 217 && d[y * 4 + 1] === 220 && d[y * 4 + 2] === 225) r.push(y); return r; };
        a.pause(); at(3.4); const first = lines(), cut = [], ys = new Set(); let last = first, jump = 0;
        for (let t = 0; t < 19.8; t += 0.05) {
            at(t);
            if (drawn(19) || drawn(H - 2)) cut.push(+t.toFixed(2));
            const now = lines();
            if (t && now.length && last.length) jump = Math.max(jump, Math.min(...now.flatMap(p => last.map(q => Math.abs(p - q)))));
            now.forEach(p => ys.add(p)); if (now.length) last = now;
        }
        at(3.4); return { cut, jump, moved: ys.size, same: JSON.stringify(first) === JSON.stringify(lines()), first, seen: drawn(60) || drawn(90) || drawn(120) || drawn(150) }"""
    r = js(scan, line)
    assert r['seen'] and not r['cut'], f"그래프 끝에 닿은 때 {len(r['cut'])}번: {r['cut'][:8]}"
    assert r['first'] and r['moved'] > 5 and r['jump'] <= 16, r
    assert r['same'], r
    at(12.5)
    d.save_screenshot(os.path.join(SHOTS, '4-high-and-low.png'))

    # ---- 옮기기: 그래프를 누르면 그 자리로 (왼쪽 건반 32px을 뺀 폭의 90% = 3 + (0.9 - 0.35) × 5초), 끌면 끈 만큼, 지도는 곡 전체에서
    w = js("return document.getElementById('p-pitch').clientWidth")
    at(3.0); tap('p-pitch', (32 + (w - 32) * .9) / w)
    assert abs(audio('currentTime') - 5.75) < .15, audio('currentTime')
    at(6.0); tap('p-pitch', .3, drag=round((w - 32) / 5))       # 오른쪽으로 1초만큼 끌면 1초 앞으로
    assert abs(audio('currentTime') - 5.0) < .15, audio('currentTime')
    tap('p-map', .75)
    assert abs(audio('currentTime') - 15) < .3, audio('currentTime')
    # 보이는 길이 5 → 3 → 10초, 이 기기에 기억 (다시 열어도)
    at(3.0); click('p-span'); assert txt('p-span') == '앞뒤 3초' and P()['span'] == 3
    click('p-span'); assert txt('p-span') == '앞뒤 10초' and P()['hi'] - P()['lo'] >= 17
    tap('p-pitch', (32 + (w - 32) * .9) / w)
    assert abs(audio('currentTime') - 8.5) < .3, audio('currentTime')
    d.save_screenshot(os.path.join(SHOTS, '5-span10.png'))
    assert js("return localStorage.getItem('karaoke_span')") == '10'
    click('p-span'); assert txt('p-span') == '앞뒤 5초'

    # ---- 소절 반복: 0.2초씩만 쉬는 20초는 가운데(10초)에서 둘로 나눔. 끝까지 가면 소절 처음으로 (앞뒤 0.3초 여유)
    at(3.4); click('t-loop')
    assert [round(x, 1) for x in P()['loop']] == [0, 10.1], P()['loop']
    js("const a = document.getElementById('audio'); a.currentTime = 9.7; a.play()"); time.sleep(1.4)
    e = P()['e']; assert .2 < e < 5 and not audio('paused'), e
    d.save_screenshot(os.path.join(SHOTS, '6-loop.png'))
    # ★를 눌러 녹음을 다시 읽어도 그대로 · 다른 소절로 옮기면 그 소절로 · 곡 끝 소절도 끝에서 안 멈추고 처음으로
    click('p-star'); wait(lambda: js("return document.getElementById('p-star').classList.contains('on')")); time.sleep(.4)
    assert P()['on'] and P()['loop'] and not audio('paused'), P()
    tap('p-map', .75)
    assert [round(x, 1) for x in P()['loop']] == [9.7, 19.9], P()['loop']
    js("document.getElementById('audio').currentTime = 19.4"); time.sleep(1.2)
    e = P()['e']; assert 9.7 < e < 14 and not audio('paused'), e
    # 배속: 0.75 → 0.5 → 1, 음 높이는 그대로
    click('t-rate'); assert txt('t-rate') == '0.75배속' and audio('playbackRate') == .75 and audio('preservesPitch') is True
    click('t-rate'); assert txt('t-rate') == '0.5배속' and audio('playbackRate') == .5
    # 다음 곡으로 가면 소절 반복은 끝, 배속은 그대로. 새 음정을 읽는 동안 칸이 들썩이지 않음 (흐리게만)
    js("const f = window.fetch; window.fetch = (...a) => String(a[0]).includes('/karaoke/pitch') ? new Promise(r => setTimeout(r, 700)).then(() => f(...a)) : f(...a)")
    tall = js("return document.getElementById('player').offsetHeight"); click('p-next'); time.sleep(.25)
    assert js("return document.getElementById('player').offsetHeight") == tall and js("return document.getElementById('p-range').classList.contains('busy')")
    wait(lambda: '도4' in txt('p-range'))
    assert txt('p-range').startswith('음역 도4 ~ 미4') and not js("return document.getElementById('p-range').classList.contains('busy')"), txt('p-range')
    assert P()['loop'] is None and P()['rate'] == .5 and audio('playbackRate') == .5 and js("return document.getElementById('player').offsetHeight") == tall
    # 다시 들어 볼 곳을 누르면 그 음 앞에서 재생 (둘째 곡은 모두 정확 → 누를 곳 없음)
    assert '많이 벗어난 음은 없어요' in txt('p-spots') and P()['share'] == [100, 0, 0], txt('p-spots')
    at(3); wait(lambda: P()['on'] and '레5' in txt('p-range'))
    js("scrollTo(0, 9999); document.querySelectorAll('#p-spots [data-spot]')[2].click()"); time.sleep(.3)
    e = P()['e']; assert 9.6 < e < 11.8 and not audio('paused'), e     # 12초의 음: 2.5초 앞(9.5)이 앞 소절이라 그 소절 처음(9.7)부터
    click('t-rate'); assert audio('playbackRate') == 1
    # 아래로 내려가 있었어도 그래프가 보이는 곳으로 (위에 고정된 메뉴에 안 가림)
    wait(lambda: js("const r = document.getElementById('p-pitch').getBoundingClientRect(), hit = y => document.elementFromPoint(r.left + r.width / 2, y); return [hit(r.top + 5), hit(r.bottom - 5)].every(e => e && e.id === 'p-pitch-c')"), 4)

    # ---- 기준음: 길게 낸 음에서만 그 음을, 쉬는 곳에서는 조용히. 멈추거나 화면을 내리면 꺼짐
    hear = """const done = arguments[arguments.length - 1], out = [], t0 = performance.now(), a = document.getElementById('audio');
        a.currentTime = 4.1; a.play(); const f = () => { const s = window.karaokePitch(); out.push([s.e, s.tone ? s.tone.m : null, s.tone ? s.tone.v : 0]); performance.now() - t0 < 2600 ? requestAnimationFrame(f) : done(out); }; f();"""
    def check_tone():
        out = [x for x in d.execute_async_script(hear) if 4.3 < x[0] < 6.6]
        inside = lambda e, a, b: a + .15 < e % 1 < b - .15
        on, rest = [x for x in out if inside(x[0], 0, .8)], [x for x in out if .82 < x[0] % 1 < .87]   # 소리가 나가는 시간만큼 앞서 바뀜
        assert len(on) > 30 and all(x[1] == melody[int(x[0])] and x[2] > .1 for x in on), [x for x in on if x[1] != melody[int(x[0])] or x[2] <= .1][:5]
        assert rest and all(x[1] is None and not x[2] for x in rest), rest[:5]
    click('t-tone'); check_tone()
    assert P()['tone']['piano'] or P()['tone']['m'] is None   # 전자음이 아니라 피아노 녹음
    h = P()['tone']['hits']; time.sleep(3); assert 2 <= P()['tone']['hits'] - h <= 4, P()['tone']   # 음마다 한 번씩만 침 (1초에 한 음)
    click('p-play'); time.sleep(.3); assert P()['tone'] is None
    # 짧은 음이 이어지는 곳(30초부터 0.15초씩 다섯 음): 그래프에는 보이지만 안 침
    quick = d.execute_async_script("""const done = arguments[0], a = document.getElementById('audio'), out = []; a.currentTime = 29.82; a.play();
        const f = () => { const s = window.karaokePitch().tone; if (s && s.m != null && (!out.length || out[out.length - 1][0] !== s.hits)) out.push([s.hits, s.m]); if (a.currentTime < 30.78) requestAnimationFrame(f); else { a.pause(); done(out.map(x => x[1])); } }; f();""")
    want = [m for t, m in P()['notes'] if 9.9 < t < 10.7]   # 그래프에 보이는 막대 그대로 (곡 안 초)
    assert len(want) >= 4 and not quick, (quick, want)
    js("document.getElementById('audio').currentTime = 5"); wait(lambda: P()['on'] and '레5' in txt('p-range'))      # 첫 곡의 음정을 읽을 때까지 (위에서 0.7초 늦춤)
    soon = d.execute_async_script("const done = arguments[0], a = document.getElementById('audio'); a.currentTime = 7.1; a.play(); setTimeout(() => done(window.karaokePitch()), 350)")
    assert soon['tone'] and soon['tone']['m'] == 67, soon
    js("Object.defineProperty(document, 'visibilityState', { value: 'hidden', configurable: true }); document.dispatchEvent(new Event('visibilitychange'))")
    assert P()['tone'] is None
    js("delete document.visibilityState; document.dispatchEvent(new Event('visibilitychange'))")
    # 소리를 100% 넘게 키운 뒤에도 (녹음과 기준음이 같은 소리판을 씀), 기준음을 끄면 녹음 소리는 그대로 이어짐
    js("const r = document.getElementById('v-range'); r.value = 150; r.dispatchEvent(new Event('input'))")
    check_tone(); click('t-tone'); time.sleep(.5)
    assert P()['tone'] is None and js("return window.karaokeVolume().gain") == 1.5 and not audio('paused')
    t0 = audio('currentTime'); time.sleep(.3); assert audio('currentTime') > t0
    js("document.getElementById('audio').pause()")

    # ---- 어두운 화면: 위쪽 단추로 바꾸면 멈춰 있어도 바로 어두운 색으로
    at(5.4); js("document.querySelector('.site-theme-btn').click()"); time.sleep(.3)
    assert js("return document.documentElement.classList.contains('theme-dark')")
    assert js("return getComputedStyle(document.getElementById('p-pitch')).backgroundColor") == 'rgb(18, 20, 25)'
    dark = js("const c = document.getElementById('p-pitch-c'), x = c.getContext('2d').getImageData(40, 0, 1, c.height).data; let n = 0; for (let i = 0; i < x.length; i += 4) if (x[i] === 28 && x[i + 1] === 32 && x[i + 2] === 40) n++; return n")
    assert dark > 30, dark
    d.save_screenshot(os.path.join(SHOTS, '7-dark.png'))
    js("localStorage.setItem('theme', 'light'); window.dispatchEvent(new StorageEvent('storage', { key: 'theme' }))")

    # 셋째 곡: 목소리가 없음 → 안내 한 줄, 그래프·지도 대신 파형, 배속만
    at(45); wait(lambda: '찾지 못했어요' in txt('p-range'))
    assert vis('wave') and vis('t-rate') and not any(vis(i) for i in ('p-pitch', 'p-map', 'p-key', 'p-spots', 't-loop', 't-tone'))
    # 아직 계산 전 (음정 파일 없음): 다른 곡으로 가면 '계산 중' 안내와 빈 그래프 칸, 파형
    os.remove(karaoke.pitch_path(sid))
    at(5); wait(lambda: '계산 중' in txt('p-range'))
    assert vis('p-pitch') and vis('p-pitch-wait') and vis('wave') and not vis('p-map') and not vis('p-spots') and not vis('t-loop')
    d.save_screenshot(os.path.join(SHOTS, '3-wait.png'))
    kp.write(karaoke.pitch_path(sid), {'step': 0.05, 'v': v})

    # ---- 폴더 녹음 (곡마다 파일): 지도·그래프, 다음 곡 파일로 바뀌어도 배속 그대로
    js("location.hash = arguments[0]", f'#s-{fid}')
    wait(lambda: txt('p-title') == '하나' and P()['on'])
    click('t-rate'); click('p-play'); time.sleep(.8); assert P()['now'] == '라4 정확', P()
    click('p-next'); wait(lambda: txt('p-title') == '둘' and P()['on'] and audio('currentTime') > .3)
    assert P()['rate'] == .75 and audio('playbackRate') == .75 and P()['e'] < 2, P()
    js("document.getElementById('audio').pause()"); tap('p-map', .7)      # 6초의 70% = 4.2초
    assert abs(P()['e'] - 4.2) < .2 and txt('p-title') == '둘', P()

    # ---- 편집 화면 위 작은 재생 칸엔 음정 없이 파형만. 소절 반복·배속도 꺼짐
    js("location.hash = arguments[0]", f'#s-{sid}'); wait(lambda: txt('p-title') == '밤양갱' and P()['on'])
    click('t-loop'); assert P()['loop']
    js("location.hash = arguments[0]", f'#e-{sid}'); time.sleep(.8)
    assert vis('player') and vis('wave') and js("return document.querySelectorAll('#wave i').length") > 40
    assert not any(vis(i) for i in ('p-pitch', 'p-range', 'p-map', 'p-key', 'p-tools', 'p-spots')), [i for i in ('p-pitch', 'p-range', 'p-map', 'p-key', 'p-tools', 'p-spots') if vis(i)]
    assert P()['loop'] is None and P()['rate'] == 1 and audio('playbackRate') == 1
    js("location.hash = arguments[0]", f'#s-{sid}'); wait(lambda: vis('p-map') and vis('p-spots') and not vis('wave'))

    # ---- 분석이 어디까지 됐나: NAS가 뒤에서 하는 중 → 끝(간이) → 집 PC(정밀). 듣고 있으면 저절로 바뀌고 그래프는 그대로. 목록 줄에도
    row = lambda i: js("return document.querySelector(`#sessions [data-s='${arguments[0]}'] .an`)?.textContent", i)
    mark = lambda: js("return [...document.querySelectorAll('#p-range .an')].map(e => e.className + ' ' + e.textContent)")
    to_list = lambda: (js("location.hash = ''"), wait(lambda: not vis('session-view') and row(sid)))
    js("const s = window.setTimeout; window.setTimeout = (f, t, ...a) => s(f, t === 30000 ? 700 : t, ...a)")
    to_list(); assert row(sid) == row(fid) == '간이분석완료', (row(sid), row(fid))
    kp.write(karaoke.pitch_sep_path(sid), {'step': 0.05, 'ver': 1, 'v': [], 'try': 1})
    js("location.hash = arguments[0]", f'#s-{sid}'); wait(lambda: mark() == ['an run 분석 중'])
    at(3.4); d.save_screenshot(os.path.join(SHOTS, '8-run.png'))
    kp.write(karaoke.pitch_hq_path(sid), {'step': 0.05, 'ver': 2, 'by': 'pc', 'v': v})
    wait(lambda: mark() == ['an pc 정밀분석완료'])
    assert P()['on'] and P()['now'] == '라4 정확' and vis('p-map'), P()
    d.save_screenshot(os.path.join(SHOTS, '9-pc.png'))
    to_list(); wait(lambda: row(sid) == '정밀분석완료')
    assert row(fid) == '간이분석완료'      # 폴더 녹음은 곡이 모두 정밀이어야 정밀
    for g in karaoke.session(fid)['items']:
        assert karaoke.state()['sessions'][[x['id'] for x in karaoke.state()['sessions']].index(fid)]['pitch'] == 'nas'
        kp.write(karaoke.song_pitch_hq_path(g['id']), {'step': 0.05, 'ver': 2, 'by': 'pc', 'v': [690] * 120})
    os.remove(karaoke.pitch_hq_path(sid)); kp.write(karaoke.pitch_sep_path(sid), {'step': 0.05, 'ver': 1, 'v': v})
    js("location.reload()"); wait(lambda: row(fid) == '정밀분석완료' and row(sid) == '간이분석완료')
    d.save_screenshot(os.path.join(SHOTS, '10-list.png'))
    js("document.querySelector('.site-theme-btn').click()"); time.sleep(.3); d.save_screenshot(os.path.join(SHOTS, '11-list-dark.png'))
    js("document.querySelector('.site-theme-btn').click()")
    d.execute_cdp_cmd('Emulation.setDeviceMetricsOverride', {'width': 320, 'height': 900, 'deviceScaleFactor': 1, 'mobile': False}); time.sleep(.3)
    assert js("return document.documentElement.scrollWidth <= window.innerWidth")
    d.save_screenshot(os.path.join(SHOTS, '12-list-320.png'))
    js("location.hash = arguments[0]", f'#s-{sid}'); wait(lambda: P()['on'] and mark() == ['an nas 간이분석완료'])
    for wide in (320, 360, 420, 900):
        d.execute_cdp_cmd('Emulation.setDeviceMetricsOverride', {'width': wide, 'height': 900, 'deviceScaleFactor': 1, 'mobile': False}); time.sleep(.3)
        assert js("return document.documentElement.scrollWidth <= window.innerWidth"), wide
        assert js("const c = document.getElementById('p-pitch-c'); return Math.abs(c.width - c.clientWidth) <= 1"), wide   # 폭이 바뀌면 그래프도 그 폭으로
    bad = [x['message'] for x in d.get_log('browser') if x['level'] == 'SEVERE' and 'Failed to load resource' not in x['message']]   # 로그인 전 첫 화면의 401은 빼고
    assert not bad, bad[:3]
    print('노래 음정 화면 통과')
finally:
    d.quit()
    srv.shutdown()
