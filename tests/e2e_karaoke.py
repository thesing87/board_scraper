"""노래 화면(/karaoke/): 브라우저(PC)는 듣기만 — 목록 → 녹음 듣기(파형·곡을 눌러 그 곡부터·이전/다음·10초) → 제목 넣기·즐겨찾기·나누기·합치기
→ 즐겨찾기 곡 → 이름 바꾸기·지우기. 앱 안(가짜 LedgerApp)은 녹음 시작 → 녹음 중 화면(시간·소리 막대·다음 곡·제목·일시정지·녹음 끝)
→ 올리는 중인 녹음 줄. 휴대폰 폭 넘침 없음"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
from common import shot_dir
import tempfile, threading, socket, time, json, math, struct, wave
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', ADMIN_PASSWORD='Secr3t!', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, ledger, karaoke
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
SHOTS = shot_dir('karaoke')

# ---- 녹음 하나 (브라우저가 재생할 수 있게 WAV로 바꿔 둠: 70초, 곡 셋)
CL = 'rec-20261129-1920-ab12'
karaoke.begin(admin, {'client': CL, 'started_at': '2026-11-29 19:20:05'})
os.makedirs(karaoke.DIR, exist_ok=True)
with wave.open(karaoke.part_path(CL), 'wb') as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000)
    w.writeframes(b''.join(struct.pack('<h', int(8000 * math.sin(i / 8))) for i in range(8000 * 70)))
size = os.path.getsize(karaoke.part_path(CL))
sid = karaoke.finish(admin, {'client': CL, 'size': size, 'duration': 70, 'songs': [{'at': 0, 'title': '밤양갱'}, {'at': 20, 'title': ''}, {'at': 40, 'title': 'Hype Boy'}]})['id']
for _ in range(50):
    if karaoke.session(sid)['session']['status'] == 'ready':
        break
    time.sleep(.1)
karaoke.TYPES['wav'] = 'audio/wav'
os.replace(karaoke.audio_path(sid, 'aac'), karaoke.audio_path(sid, 'wav'))
with storage._db() as conn, conn:
    conn.execute("UPDATE karaoke_sessions SET ext = 'wav' WHERE id = ?", (sid,))
with open(karaoke.peaks_path(sid), 'w') as f:
    json.dump({'step': 0.5, 'peaks': [(i * 7) % 100 for i in range(140)]}, f)

o = Options()
for a in ['--headless=new', '--window-size=420,900', '--autoplay-policy=no-user-gesture-required']:
    o.add_argument(a)
d = Chrome(options=o)
js = d.execute_script
vis = lambda i: js(f"const e = document.getElementById('{i}'); return !!e && !e.hidden && e.offsetHeight > 0")
txt = lambda i: js(f"return document.getElementById('{i}').textContent.replace(/\\s+/g, ' ').trim()")
click = lambda sel: js("document.querySelector(arguments[0]).click()", sel)
songs = lambda: js("return [...document.querySelectorAll('#songs .song')].map(r => r.querySelector('.t').textContent + '|' + r.querySelector('.tm').textContent)")
now_row = lambda: js("const r = document.querySelector('#songs .song.now'); return r ? Number(r.dataset.g) : -1")
cur_t = lambda: js("return document.getElementById('audio').currentTime")
no_overflow = lambda: js("return document.documentElement.scrollWidth <= window.innerWidth")


def wait(cond, seconds=10):
    for _ in range(int(seconds * 5)):
        if cond():
            return
        time.sleep(.2)
    raise AssertionError('기다려도 안 됨')


try:
    # ---- 로그인 전: 로그인 칸, 관리자 키로 들어감
    d.get(BASE + '/karaoke/'); time.sleep(1)
    assert vis('auth') and not vis('app')
    js("localStorage.setItem('admin_token', arguments[0])", web_server.ADMIN_TOKEN)
    d.get(BASE + '/karaoke/')
    wait(lambda: vis('app'))
    # 브라우저: 녹음 단추 없이 안내, 녹음 줄 하나, 즐겨찾기 없음
    assert not vis('rec-start') and '앱의 \'노래\' 탭' in js("return document.querySelector('.web-only').textContent")
    rows = js("return [...document.querySelectorAll('#sessions .row')].map(r => r.innerText.replace(/\\s+/g, ' ').trim())")
    assert rows == ['29 11월 일 11월 29일 녹음 3곡 · 1분 · 1MB'], rows
    assert not vis('fav-wrap')
    d.save_screenshot(os.path.join(SHOTS, '1-list.png'))

    # ---- 듣기: 제목·곡·파형
    click('#sessions [data-s]')
    wait(lambda: vis('session-view') and len(songs()) == 3)
    assert js("return location.hash") == f'#s-{sid}'
    assert txt('s-title') == '11월 29일 녹음' and txt('s-meta') == '11월 29일 (일) 19:20 · 3곡 · 1분', txt('s-meta')
    assert songs() == ['밤양갱|0:20', '제목 없음 · 눌러서 넣기|0:20', 'Hype Boy|0:30'], songs()
    assert txt('p-title') == '밤양갱' and txt('p-len') == '0:20' and now_row() == 0
    wait(lambda: js("return document.querySelectorAll('#wave i').length") >= 40 and not js("return document.getElementById('wave').classList.contains('flat')"))
    # 곡을 누르면 그 곡부터
    click('#songs [data-g="2"]')
    wait(lambda: cur_t() >= 40 and now_row() == 2)
    assert txt('p-title') == 'Hype Boy' and txt('p-len') == '0:30'
    wait(lambda: not js("return document.getElementById('audio').paused"))
    assert js("return document.getElementById('p-play').getAttribute('aria-label')") == '일시정지'
    click('#p-play'); time.sleep(.3)
    assert js("return document.getElementById('audio').paused")
    # 10초 앞으로, 이전 곡(곡 앞부분이 아니면 이 곡 처음) → 한 번 더면 앞 곡
    click('#p-fwd10'); wait(lambda: cur_t() >= 50); click('#p-play')
    click('#p-prev'); wait(lambda: abs(cur_t() - 40) < .5)
    click('#p-prev'); wait(lambda: abs(cur_t() - 20) < .5 and now_row() == 1)
    assert txt('p-title') == '2번째 곡'
    click('#p-next'); wait(lambda: now_row() == 2)
    click('#p-back10'); wait(lambda: now_row() == 1)
    js("document.getElementById('audio').pause()")
    # 파형을 누르면 그 곡 안 그 자리로
    r = js("const r = document.getElementById('wave').getBoundingClientRect(); return [r.left, r.top, r.width, r.height]")
    from selenium.webdriver.common.action_chains import ActionChains
    ActionChains(d).move_by_offset(0, 0).perform()
    ActionChains(d).move_to_element_with_offset(d.find_element('id', 'wave'), -r[2] / 2 + r[2] * 0.75, 0).click().perform()
    wait(lambda: 34 < cur_t() < 36.5)
    js("document.getElementById('audio').pause()")
    d.save_screenshot(os.path.join(SHOTS, '2-session.png'))

    # ---- 제목 없는 곡을 누르면 제목 넣는 창
    click('#songs [data-g="1"]')
    wait(lambda: vis('sheet-wrap'))
    assert txt('sheet-title') == '2번째 곡 · 0:20', txt('sheet-title')
    wait(lambda: js("return document.activeElement.id") == 't-in')
    js("document.getElementById('t-in').value = '좋은 날'")
    click('#t-ok')
    wait(lambda: not vis('sheet-wrap') and songs()[1] == '좋은 날|0:20')
    assert karaoke.session(sid)['items'][1]['title'] == '좋은 날'
    # 즐겨찾기 (재생 칸 별) → 곡 줄에 별
    js("document.getElementById('audio').currentTime = 45"); time.sleep(.3)
    wait(lambda: now_row() == 2)
    click('#p-star')
    wait(lambda: js("return document.getElementById('p-star').classList.contains('on')"))
    assert js("return !!document.querySelector('#songs [data-g=\"2\"] .star-i')")
    # 여기서 나누기 (55초) → 곡 넷
    js("document.getElementById('audio').currentTime = 55"); time.sleep(.3)
    click('#split-btn')
    wait(lambda: vis('sheet-wrap'))
    assert '0:55' in txt('sheet-body')
    click('#split-ok')
    wait(lambda: len(songs()) == 4)
    assert songs()[2:] == ['Hype Boy|0:15', '제목 없음 · 눌러서 넣기|0:15'], songs()
    # ⋯ → 앞 곡과 합치기 (곡 셋, Hype Boy 다시 30초)
    click('#songs [data-more="3"]')
    wait(lambda: vis('sheet-wrap'))
    opts = js("return [...document.querySelectorAll('#sheet-body .opt')].map(b => b.dataset.o)")
    assert opts == ['play', 'fav', 'start', 'merge', 'dl'], opts                       # 재생 위치가 이 곡 시작이라 나누기 없음, 앱이 아니라 공유 없음
    click('#sheet-body [data-o="merge"]')
    wait(lambda: len(songs()) == 3 and not vis('sheet-wrap'))
    assert songs()[2] == 'Hype Boy|0:30'
    # 첫 곡 ⋯ 에는 시작 옮기기·합치기 없음
    click('#songs [data-more="0"]'); wait(lambda: vis('sheet-wrap'))
    assert js("return [...document.querySelectorAll('#sheet-body .opt')].map(b => b.dataset.o)") == ['play', 'fav', 'dl']
    click('#sheet-x'); wait(lambda: not vis('sheet-wrap'))
    # 길게 누르면 고치기 창
    from selenium.webdriver.common.actions.action_builder import ActionBuilder
    ActionChains(d).click_and_hold(d.find_element('css selector', '#songs [data-g="1"] .t')).pause(0.8).release().perform()
    wait(lambda: vis('sheet-wrap'))
    assert txt('sheet-title').startswith('2번째 곡') and js("return document.getElementById('t-in').value") == '좋은 날'
    js("document.getElementById('sheet-wrap').click()"); wait(lambda: not vis('sheet-wrap'))
    assert no_overflow()
    d.save_screenshot(os.path.join(SHOTS, '3-edited.png'))

    # ---- 곡 내려받기: 열쇠 주소로 옮김
    js("window.__go = null; const real = Object.getOwnPropertyDescriptor(window, 'location');")
    st, data = js("return fetch('/api/ledger/karaoke', {method:'POST', credentials:'same-origin', headers:{'Content-Type':'application/json'}, body: JSON.stringify({action:'link', id: arguments[0]})}).then(async r => [r.status, await r.json()])", sid)
    assert st == 200 and data['url'].startswith('/api/ledger/karaoke-dl/')
    # 곡 내려받기는 ffmpeg가 없으면 이유를 보임
    click('#dl-song')
    wait(lambda: 'ffmpeg' in txt('s-msg'))

    # ---- 목록: 즐겨찾기 곡, 누르면 그 곡부터
    click('#s-back')
    wait(lambda: vis('list-view') and vis('fav-wrap'))
    assert js("return [...document.querySelectorAll('#favs .row')].map(r => r.innerText.replace(/\\s+/g, ' ').trim())") == ['Hype Boy 11월 29일 녹음 · 0:30']
    assert js("return !!document.querySelector('#sessions .row .star-i')")
    click('#favs [data-fav]')
    wait(lambda: vis('session-view') and now_row() == 2 and cur_t() >= 40)
    js("document.getElementById('audio').pause()")

    # ---- 녹음 메뉴: 이름 바꾸기 → 지우기
    click('#s-menu'); wait(lambda: vis('sheet-wrap'))
    js("document.getElementById('n-in').value = '코인노래방 · 홍대'")
    click('#n-ok')
    wait(lambda: txt('s-title') == '코인노래방 · 홍대' and not vis('sheet-wrap'))
    click('#s-menu'); wait(lambda: vis('sheet-wrap'))
    click('#sheet-body [data-o="del"]')
    assert '되돌릴 수 없어요' in txt('sheet-body')
    click('#del-ok')
    wait(lambda: vis('list-view') and '아직 녹음이 없어요' in txt('sessions'))
    assert not vis('fav-wrap') and not os.path.exists(karaoke.audio_path(sid, 'wav'))

    # ==========================================
    # 앱 안 (가짜 LedgerApp): 녹음 시작 → 녹음 중 → 녹음 끝 → 올리는 중
    # ==========================================
    d.execute_cdp_cmd('Page.addScriptToEvaluateOnNewDocument', {'source': """
        window.__k = { recording: sessionStorage.getItem('k_rec') === '1', paused: false, elapsed: 0, songs: [{ at: 0, title: '' }], calls: [], uploads: [] };
        window.LedgerApp = {
            karaokeState: () => { const k = window.__k; return JSON.stringify({ recording: k.recording, paused: k.paused, elapsed: k.elapsed,
                amp: k.recording ? 33000 : 0, songs: k.songs, uploads: k.uploads, free: 58e6 * 41.5, bytesPerHour: 58e6 }); },
            karaokeStart: () => { const k = window.__k; k.calls.push('start'); k.recording = true; k.elapsed = 0; k.songs = [{ at: 0, title: '' }]; return 'ok'; },
            karaokeNext: () => { const k = window.__k; k.calls.push('next'); k.songs.push({ at: k.elapsed, title: '' }); },
            karaokePause: on => { window.__k.calls.push('pause:' + on); window.__k.paused = on; },
            karaokeTitle: (i, t) => { window.__k.calls.push('title:' + i + ':' + t); window.__k.songs[i].title = t; },
            karaokeStop: () => { const k = window.__k; k.calls.push('stop'); k.recording = false;
                k.uploads = [{ client: 'rec-x', started_at: '2026-12-03 21:04:31', title: '', size: 74e6, sent: 46.6e6, duration: 3120, songs: k.songs.length, state: 'up', error: '', unmetered: true }]; },
            karaokeUploadNow: () => window.__k.calls.push('upload'),
            karaokeShare: () => window.__k.calls.push('share'),
        };"""})
    d.get(BASE + '/karaoke/')
    wait(lambda: vis('rec-start'))
    assert js("return document.documentElement.classList.contains('in-app')") and not vis('rec-view')
    assert txt('rec-sub') == '화면을 꺼도 계속 녹음돼요 · 남은 공간 약 41시간', txt('rec-sub')
    assert js("return getComputedStyle(document.querySelector('.web-only')).display") == 'none'
    click('#rec-start')
    wait(lambda: vis('rec-view'))
    assert not vis('list-view') and js("return location.hash") == '#rec'
    js("window.__k.elapsed = 2533.4")
    wait(lambda: txt('rec-time') == '00:42:13')
    assert txt('rec-count') == '1번째 곡' and txt('rec-state') == '녹음 중'
    # 꽉 찬 소리는 빨간 막대
    wait(lambda: js("return document.querySelectorAll('#meter i.r').length") >= 3)
    click('#rec-next')
    js("window.__k.elapsed = 2600")
    wait(lambda: txt('rec-count') == '2번째 곡')
    assert js("return [...document.querySelectorAll('#rec-songs .song')].map(r => r.textContent)") == ['1제목 없음42:13', '2지금 부르는 곡0:00']
    assert js("return document.querySelector('#rec-songs .song.live .n').textContent") == '2'
    # 지금 곡 제목
    click('#rec-title'); wait(lambda: vis('sheet-wrap'))
    assert txt('sheet-title') == '2번째 곡 제목'
    js("document.getElementById('t-in').value = '사건의 지평선'"); click('#t-ok')
    wait(lambda: '사건의 지평선' in txt('rec-songs'))
    # 지난 곡을 눌러 제목
    click('#rec-songs [data-i="0"]'); wait(lambda: vis('sheet-wrap'))
    js("document.getElementById('t-in').value = '밤양갱'"); click('#t-ok')
    wait(lambda: txt('rec-songs').startswith('1밤양갱'))
    # 일시정지 → 계속
    click('#rec-pause'); wait(lambda: txt('rec-state') == '일시정지' and txt('rec-pause') == '계속 녹음')
    assert js("return document.querySelectorAll('#meter i.r').length") < 18
    click('#rec-pause'); wait(lambda: txt('rec-state') == '녹음 중')
    assert no_overflow()
    d.save_screenshot(os.path.join(SHOTS, '4-recording.png'))
    # 녹음 끝은 묻고 → 목록으로, 올리는 중 줄
    click('#rec-stop'); wait(lambda: vis('sheet-wrap'))
    assert '00:43:20' in txt('sheet-body')
    click('#stop-ok')
    wait(lambda: vis('list-view') and js("return document.querySelectorAll('#sessions .local').length") == 1)
    local = js("return document.querySelector('#sessions .local').innerText.replace(/\\s+/g, ' ').trim()")
    assert local == '3 12월 목 12월 3일 녹음 2곡 · 52분 · 74MB 올리는 중 62%', local
    assert js("return window.__k.calls") == ['start', 'next', 'title:1:사건의 지평선', 'title:0:밤양갱', 'pause:true', 'pause:false', 'stop']
    # 못 올린 녹음: 까닭과 '지금 올리기'
    js("window.__k.uploads[0].state = 'error'; window.__k.uploads[0].error = '연결이 끊겨 다음에 이어서 올려요'")
    wait(lambda: '연결이 끊겨' in txt('sessions'))
    assert js("return document.querySelector('#sessions .local .pill').textContent") == '못 올림'
    click('#sessions [data-up]')
    assert js("return window.__k.calls.slice(-1)[0]") == 'upload'
    assert no_overflow()
    d.save_screenshot(os.path.join(SHOTS, '5-uploading.png'))
    # 녹음 중에 다시 열면 바로 녹음 중 화면
    js("sessionStorage.setItem('k_rec', '1')")
    d.get(BASE + '/karaoke/')
    wait(lambda: vis('rec-view'))
    print('노래 화면 통과')
finally:
    d.quit()
