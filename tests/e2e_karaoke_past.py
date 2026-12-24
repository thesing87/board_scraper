"""노래 듣기 화면의 '예전 녹음과 겹쳐 보기': 네 번 넘게 부른 노래는 평소 음 띠와 평소와 다르게 부른 곳 · 날짜를 고르면 그 녹음 하나 · 겹치지 않기는 기억
· 두 번 부른 노래는 지난번 녹음 · 다르게 부른 곳을 누르면 그 소절부터 · 지난번 소리로 듣기(이번 재생은 소리만 끔, 옮기기·배속·볼륨을 따라감, 다른 곡·목록으로 가면 꺼짐)
· 처음 부른 곡과 편집 화면에는 없음 · 좁은 화면에서 안 넘침. SHOTS=폴더면 사진"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import json, math, random, socket, tempfile, threading, time, wave
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범', KARAOKE_MUSIC_DIR='')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, ledger, karaoke
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import Select

karaoke._ffmpeg = lambda: None
karaoke._queue_pitch = lambda *a, **k: None
karaoke.TYPES['wav'] = 'audio/wav'
storage.init_db()
ledger.people()
os.makedirs(karaoke.DIR, exist_ok=True)
SHOTS = os.environ.get('SHOTS')


def tune(seed, seconds=60):
    """0.3~0.9초씩 음을 바꾸는 노래 [(음, 칸 수)]"""
    rnd, out, m = random.Random(seed), [], 60
    while sum(n for _, n in out) < seconds * 20:
        m = max(52, min(70, m + rnd.choice([-4, -3, -2, 2, 3, 4])))
        out.append((m, rnd.randint(6, 18)))
        if rnd.random() < .3:
            out.append((0, rnd.randint(8, 14)))
    return out


flat = lambda notes: [m * 10 for m, n in notes for _ in range(n)]


def add(at, songs):
    """녹음 하나: [(제목, 음 × 10 줄)] → [곡 id]"""
    v = [x for _, s in songs for x in s]
    with storage._db() as conn, conn:
        me = conn.execute("SELECT id FROM ledger_users WHERE name = '임기범'").fetchone()['id']
        sid = conn.execute("INSERT INTO karaoke_sessions(client_id, user_id, started_at, duration, status, ext, kind, created_at, updated_at) VALUES(?, ?, ?, ?, 'ready', 'wav', 'app', ?, ?)",
                           (at, me, at, len(v) * .05, at, at)).lastrowid
        pos, ids = 0, []
        for title, s in songs:
            ids.append(conn.execute('INSERT INTO karaoke_songs(session_id, start, title) VALUES(?, ?, ?)', (sid, round(pos * .05, 2), title)).lastrowid)
            pos += len(s)
    with open(karaoke.pitch_hq_path(sid), 'w') as f:
        json.dump({'step': .05, 'by': 'pc', 'v': v}, f)
    with open(karaoke.peaks_path(sid), 'w') as f:
        json.dump({'step': .5, 'peaks': [50] * (len(v) // 10)}, f)
    with wave.open(karaoke.audio_path(sid, 'wav'), 'wb') as w:
        w.setnchannels(1); w.setsampwidth(1); w.setframerate(4000)
        w.writeframes(bytes(int(128 + 60 * math.sin(2 * math.pi * 220 * k / 4000)) for k in range(4000)) * (len(v) // 20 + 1))
    return sid, ids


# 소나기: 예전 다섯 번 (한 번은 3초 늦게 시작). 이번에는 긴 음 하나를 두 음 낮게
A, C = tune(5), tune(6)
odd = next(k for k, (m, n) in enumerate(A) if m and n >= 14 and sum(x for _, x in A[:k]) > 400)
mine = A[:odd] + [(A[odd][0] - 2, A[odd][1])] + A[odd + 1:]
AT, WAS, IS = sum(n for _, n in A[:odd]) * .05, A[odd][0], A[odd][0] - 2
for day in range(1, 5):
    add(f'2026-11-0{day} 20:00:00', [('소나기' + str(day), flat(A))])
# 바다: 긴 음 네 개에 하나씩 두 음 높게 (다르게 부른 곳이 많음) · 산: 절반 넘게 위아래로 다르게 (절반도 안 맞음)
D, E = tune(8, 90), tune(9, 90)
bend = lambda notes, move: [(m + move(k) if m else m, n) for k, (m, n) in enumerate(notes)]
last, _ = add('2026-11-05 20:00:00', [('소나기5', [0] * 60 + flat(A)), ('별', flat(C)), ('바다', flat(D)), ('산', flat(E))])
sid, (rain, star, first, sea, hill) = add('2026-12-01 20:00:00', [('소나기', flat(mine)), ('별2', flat(C)), ('처음 부른 곡', flat(tune(7))),
                                                                 ('바다', flat(bend(D, lambda k: 0 if k % 4 else 2))), ('산', flat(bend(E, lambda k: 0 if k % 9 in (0, 4, 6, 8) else 2 if k % 2 else -2)))])

srv = web_server.ThreadedHTTPServer(('127.0.0.1', 0), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{srv.server_address[1]}'
o = Options()
o.set_capability('goog:loggingPrefs', {'browser': 'ALL'})
for a in ['--headless=new', '--window-size=1200,900', '--autoplay-policy=no-user-gesture-required']:
    o.add_argument(a)
o.add_experimental_option('mobileEmulation', {'deviceMetrics': {'width': 390, 'height': 844, 'pixelRatio': 2, 'touch': True, 'mobile': True}})
d = Chrome(options=o)
js = d.execute_script
P = lambda: js('return window.karaokePast()')
vis = lambda i: js(f"const e = document.getElementById('{i}'); return !!e && !e.hidden && e.offsetHeight > 0")
txt = lambda i: js(f"return document.getElementById('{i}').textContent.replace(/\\s+/g, ' ').trim()")
key = lambda: js("return document.getElementById('p-key').innerText.replace(/\\s+/g, ' ').trim()")   # 보이는 글자만
click = lambda sel: js("const e = document.querySelector(arguments[0]); e.scrollIntoView({block: 'center'}); e.click()", sel)
main = lambda: js("const a = document.getElementById('audio'); return {paused: a.paused, volume: a.volume, t: a.currentTime}")
steps, T0 = 0, time.time()


def wait(cond, what, seconds=12):
    end = time.time() + seconds
    while time.time() < end:
        if cond():
            return
        time.sleep(.1)
    raise AssertionError(f'기다려도 안 됨: {what} · {P()}')


def step(text):
    global steps
    steps += 1
    print(f'  {steps}. {text} ({time.time() - T0:.0f}초)', flush=True)


def shot(name):
    if SHOTS:
        time.sleep(.2); d.save_screenshot(os.path.join(SHOTS, f'past_{name}.png'))


def go(song):
    js('location.hash = arguments[0]', f'#s-{sid}-{song}')
    wait(lambda: P()['of'] == song and js("return !document.getElementById('p-past').classList.contains('busy')"), '곡 열기')
    js("document.getElementById('audio').pause()")
    time.sleep(.2)


def pick(value):
    Select(d.find_element('id', 'past-pick')).select_by_value(str(value))
    time.sleep(.2)


try:
    d.get(BASE + '/karaoke/'); time.sleep(.4)
    js("localStorage.setItem('admin_token', arguments[0]); localStorage.setItem('theme', 'light')", common.admin_device(d, BASE))
    d.get(BASE + '/karaoke/')
    wait(lambda: vis('app'), '목록')

    # ---- 평소 음
    go(rain)
    p = P()
    assert p['pick'] == 'usual' and len(p['takes']) == 5 and [t['at'][:10] for t in p['takes']] == [f'2026-11-0{k}' for k in (5, 4, 3, 2, 1)], p['takes']
    assert p['takes'][0]['lag'] == -3 and p['takes'][1]['lag'] == 0, p['takes'][:2]
    assert len(p['diff']) == 1 and abs(p['diff'][0][0] - AT) < .1 and p['diff'][0][1:] == [IS, WAS, 5, 5], (p['diff'], AT, WAS)
    sung = sum(n for m, n in A if m) * .05
    assert abs(sum(b['t1'] - b['t0'] for b in p['bars']) - sung) < 1.5, '평소 음 띠가 노래한 만큼'
    assert vis('p-past') and vis('p-diff') and key().endswith('평소 음') and '평소와 다르게 부른 곳' in txt('p-diff') and '5번 중 5번' in txt('p-diff'), txt('p-diff')
    assert [x.text for x in Select(d.find_element('id', 'past-pick')).options] == ['평소 음 (예전 5번)', '지난번 11월 5일', '11월 4일', '11월 3일', '11월 2일', '11월 1일', '겹치지 않기']
    step('평소 음 띠와 다르게 부른 한 곳')

    # ---- 다르게 부른 곳을 누르면 그 소절부터 · 그래프에 주황 띠와 빨간 테두리
    click('[data-diff]')
    wait(lambda: not main()['paused'] and main()['t'] > max(0, AT - 12), '그 소절부터 재생')
    assert main()['t'] < AT + .5, (main(), AT)
    js("const a = document.getElementById('audio'); a.pause(); a.currentTime = arguments[0]; a.dispatchEvent(new Event('timeupdate'))", AT + .1); time.sleep(.4)
    count = """const c = document.getElementById('p-pitch-c'), x = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let old = 0, red = 0, tag = 0;
        for (let k = 0; k < x.length; k += 4) { const [r, g, b] = [x[k], x[k + 1], x[k + 2]]; if (r > 235 && g > 185 && g < 235 && b > 100 && b < 190) old++; if (r === 220 && g === 38 && b === 38) red++; if (r === 180 && g === 83 && b === 9) tag++; } return [old, red, tag]"""
    old, red, tag = js(count)
    assert old > 1500 and tag > 300, (old, red, tag)
    shot('usual')
    step('그 소절부터 듣기, 띠와 이름표')

    # ---- 날짜를 고르면 그 녹음 하나, 겹치지 않기는 기억
    pick(p['takes'][0]['id'])
    q = P()
    assert q['pick'] == p['takes'][0]['id'] and len(q['diff']) == 1 and q['diff'][0][1:3] == [IS, WAS] and '지난번과 다르게' in txt('p-diff') and key().endswith('지난번'), q['diff']
    assert js(count)[2] == 0 and txt('past-play') == '지난번 소리 듣기'
    shot('one')
    pick(p['takes'][2]['id'])
    assert '그날과 다르게' in txt('p-diff') and txt('past-play') == '그날 소리 듣기'
    pick('off')
    assert not vis('p-diff') and vis('p-past') and key().endswith('짧은 음') and js(count)[0] < 300, js(count)
    d.refresh(); wait(lambda: js('return !!window.karaokePast') and P()['of'] == rain, '다시 읽기')
    assert P()['pick'] == 'off' and not vis('p-diff')
    pick('usual')
    assert vis('p-diff') and js("return localStorage.getItem('karaoke_past')") is None
    step('녹음 고르기와 겹치지 않기')

    # ---- 지난번 소리: 이번 재생은 소리만 끄고, 숨은 재생기가 같은 자리를 따라감 (지난번은 3초 늦게 시작)
    js("document.getElementById('audio').pause(); document.getElementById('audio').currentTime = 20"); time.sleep(.3)
    click('#past-play')
    near = lambda g=.12: (lambda e: not e['paused'] and e['want'] is not None and abs(e['t'] - e['want']) < g and e['volume'] > .9)(P()['el'])
    wait(near, '지난번 소리')
    e = P()['el']
    assert e['src'] == f'/api/ledger/karaoke/audio/{last}' and abs(e['want'] - main()['t'] - 3) < .3 and main()['volume'] == 0 and not main()['paused'], (e, main())
    assert txt('past-play') == '이번 소리로 듣기'
    shot('listen')
    js("document.getElementById('audio').currentTime = 40"); time.sleep(.3)
    wait(lambda: near() and P()['el']['t'] > 42, '옮기면 따라감')
    click('#t-rate'); time.sleep(.5)
    wait(near, '느리게 들어도 따라감')
    click('#v-mute'); time.sleep(.1)
    assert P()['el']['volume'] == 0 and main()['volume'] == 0
    click('#v-mute')
    loud = "const r = document.getElementById('v-range'); r.value = arguments[0]; r.dispatchEvent(new Event('input'))"
    js(loud, 160); time.sleep(.2)
    assert abs(P()['gain'] - 1.6) < .01 and js('return karaokeVolume().gain') == 0, (P()['gain'], js('return karaokeVolume()'))
    js(loud, 100)
    assert P()['gain'] == 1
    click('#p-play'); time.sleep(.2)
    assert main()['paused'] and P()['el']['paused']
    click('#past-play'); time.sleep(.2)
    assert not P()['on'] and P()['gain'] == 0 and js('return karaokeVolume().gain') == 1 and main()['paused'] and txt('past-play') == '지난번 소리 듣기'
    step('지난번 소리로 듣기: 자리·배속·볼륨·멈춤을 따라감')

    # ---- 두 번째 부른 곡은 지난번 녹음 · 다른 곡으로 가면 지난번 소리는 꺼짐
    click('#past-play'); wait(near, '다시 지난번 소리')
    go(star)
    p = P()
    assert not p['on'] and p['el']['paused'] and js('return karaokeVolume().gain') == 1 and len(p['takes']) == 1 and p['pick'] == p['takes'][0]['id'] and p['diff'] == [] and '지난번처럼 불렀어요' in txt('p-diff'), (p['pick'], txt('p-diff'))
    assert abs(js("return karaokePast().el.want") - 63 - (sum(n for _, n in A) * .05 - 60) - js('return karaokePitch().e')) < .2, '예전 녹음의 둘째 곡 자리'
    click('#past-play'); wait(near, '둘째 곡의 지난번 소리')
    js("location.hash = '#'"); wait(lambda: not P()['on'], '목록으로 가면 꺼짐')
    assert js('return karaokeVolume().gain') == 1 and P()['el']['paused']
    step('두 번 부른 노래, 다른 화면으로 가면 꺼짐')

    # ---- 다르게 부른 곳이 많으면 네 곳부터, 모두 펴도 많이 다른 열두 곳까지 · 절반도 안 맞는 녹음이면 목록 대신 안내
    rows = lambda: js("return document.querySelectorAll('#p-diff [data-diff]').length")
    go(sea)
    n = len(P()['diff'])
    assert n > 12 and rows() == 4 and txt('df-more') == '8곳 더 보기', (n, rows(), txt('p-diff'))
    click('#df-more')
    assert rows() == 12 and txt('df-more') == '줄여 보기' and f'다르게 부른 {n}곳 가운데 많이 다른 12곳' in txt('p-diff'), txt('p-diff')
    click('#df-more')
    assert rows() == 4
    go(hill)
    assert P()['takes'][0]['fit'] <= .5 and rows() == 0 and '곡 전체가 많이 달라서' in txt('p-diff') and vis('p-past') and P()['bars'], (P()['takes'], txt('p-diff'))
    step('다르게 부른 곳이 많은 곡, 절반도 안 맞는 녹음')

    # ---- 처음 부른 곡 · 편집 화면에는 없음
    go(first)
    assert not vis('p-past') and not vis('p-diff') and key().endswith('짧은 음') and vis('p-spots')
    go(rain)
    js('location.hash = arguments[0]', f'#e-{sid}'); wait(lambda: vis('edit-view'), '편집')
    assert not vis('p-past') and not vis('p-diff')
    step('처음 부른 곡과 편집 화면에는 없음')

    # ---- 좁은 화면 · 어두운 화면
    d.execute_cdp_cmd('Emulation.setDeviceMetricsOverride', {'width': 340, 'height': 800, 'deviceScaleFactor': 2, 'mobile': True})
    go(rain)
    assert js('return document.documentElement.scrollWidth') <= 340 and js("const k = document.querySelector('.p-times'); return k.scrollWidth <= k.clientWidth + 1"), '좁은 화면'
    assert js("return [...document.querySelectorAll('#p-past > *, #p-diff .df-l button')].every(b => b.offsetHeight >= 44 && b.scrollWidth <= b.clientWidth + 1)")
    js("document.documentElement.classList.add('theme-dark'); window.dispatchEvent(new Event('site-theme-change')); document.getElementById('audio').currentTime = arguments[0]", AT); time.sleep(.4)
    assert js("return getComputedStyle(document.querySelector('#p-key-past i')).backgroundColor").startswith('rgba(217'), '어두운 화면의 평소 음 색'
    shot('dark')
    bad = [x['message'] for x in d.get_log('browser') if x['level'] == 'SEVERE' and '401' not in x['message'] and 'favicon' not in x['message']]
    assert not bad, bad
    step('좁은·어두운 화면')
    print('예전 녹음과 겹쳐 보기 화면: 모두 통과')
finally:
    d.quit()
os._exit(0)
