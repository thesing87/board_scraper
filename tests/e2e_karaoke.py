"""노래 화면(/karaoke/): 브라우저(PC)는 듣기만 — 목록 → 녹음 듣기(파형·곡을 눌러 그 곡부터·이전/다음·10초) → 제목 넣기·즐겨찾기·나누기·합치기
→ 즐겨찾기 곡 → 이름 바꾸기·지우기. 앱 안(가짜 LedgerApp)은 녹음 시작 → 녹음 중 화면(시간·소리 막대·다음 곡·제목·일시정지·녹음 끝)
→ 올리는 중인 녹음 줄. 휴대폰 폭 넘침 없음"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
from common import shot_dir
import tempfile, threading, socket, time, json, math, struct, wave
MUSIC = tempfile.mkdtemp()   # NAS music/녹음 대신
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범',
                  KARAOKE_MUSIC_DIR=MUSIC)
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, ledger, karaoke
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.common.action_chains import ActionChains

karaoke._ffmpeg = lambda: None


def _wav_seconds(path):
    with wave.open(path) as w:
        return round(w.getnframes() / w.getframerate(), 2)


karaoke._probe = _wav_seconds   # 폴더 파일 길이 (ffmpeg 대신)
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
karaoke.TYPES['wav'] = 'audio/wav'


def make_session(cl):
    karaoke.begin(admin, {'client': cl, 'started_at': '2026-11-29 19:20:05'})
    os.makedirs(karaoke.DIR, exist_ok=True)
    with wave.open(karaoke.part_path(cl), 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000)
        w.writeframes(b''.join(struct.pack('<h', int(8000 * math.sin(i / 8))) for i in range(8000 * 70)))
    size = os.path.getsize(karaoke.part_path(cl))
    new = karaoke.finish(admin, {'client': cl, 'size': size, 'duration': 70, 'songs': [{'at': 0, 'title': '밤양갱'}, {'at': 20, 'title': ''}, {'at': 40, 'title': 'Hype Boy'}]})['id']
    for _ in range(50):
        if karaoke.session(new)['session']['status'] == 'ready':
            break
        time.sleep(.1)
    os.replace(karaoke.audio_path(new, 'aac'), karaoke.audio_path(new, 'wav'))
    with storage._db() as conn, conn:
        conn.execute("UPDATE karaoke_sessions SET ext = 'wav' WHERE id = ?", (new,))
    with open(karaoke.peaks_path(new), 'w') as f:
        json.dump({'step': 0.5, 'peaks': [2 if 50 <= i < 100 else 20 + (i * 7) % 80 for i in range(140)]}, f)   # 25~50초 조용함
    return new


sid = make_session('rec-20261129-1920-ab12')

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
    js("localStorage.setItem('admin_token', arguments[0])", common.admin_device(d, BASE))
    d.get(BASE + '/karaoke/')
    wait(lambda: vis('app'))
    # 브라우저: 녹음 단추 없이 안내, 녹음 줄 하나, 즐겨찾기 없음
    assert not vis('rec-start') and '앱의 \'노래\' 탭' in js("return document.querySelector('.web-only').textContent")
    rows = js("return [...document.querySelectorAll('#sessions .row')].map(r => r.innerText.replace(/\\s+/g, ' ').trim())")
    assert rows == ['29 일 11월 29일 일요일 저녁 7:20 3곡 · 1분 밤양갱 2번째 곡 Hype Boy'], rows
    # 달마다 머리줄, 날짜 칸은 숫자 + 요일 (일요일은 빨강)
    assert js("return [...document.querySelectorAll('#sessions .mh')].map(e => e.innerText.replace(/\\s+/g, ' ').trim())") == ['2026년 11월 1번 · 3곡']
    assert js("return document.querySelector('#sessions .row .day').classList.contains('sun')")
    assert js("return getComputedStyle(document.querySelector('#sessions .row .day b')).fontSize") == '21px'
    assert not vis('fav-wrap')
    # 앱이 물을 때(appGesture): 좌우로 밀어 탭 넘기기는 없음 ('h' 없음), 맨 위에서는 새로고침
    gesture = lambda i: js("const r = document.getElementById(arguments[0]).getBoundingClientRect(); return window.appGesture(r.left + 20, r.top + 10)", i)
    assert gesture('sessions') == 'v', gesture('sessions')
    # ---- 목록에서 바로 이름 바꾸기: 연필 → 그 줄이 입력 칸, Enter 저장, 이름 지우기, Esc·바깥은 그만두기
    first = lambda: js("return document.querySelector('#sessions .row').innerText.replace(/\\s+/g, ' ').trim()")
    click('#sessions [data-rn]')
    wait(lambda: vis('rn-in') and js("return document.activeElement.id") == 'rn-in')
    assert js("return document.getElementById('sessions').classList.contains('renaming')") and js("return window.appBusy()")
    assert gesture('sessions') == ''                                                   # 쓰는 동안은 새로고침도 안 됨
    assert js("return document.querySelectorAll('#sessions [data-rn-clear]').length") == 0     # 아직 이름이 없음
    js("const i = document.getElementById('rn-in'); i.value = '코인노래방 · 홍대'")
    d.save_screenshot(os.path.join(SHOTS, '1b-rename.png'))
    d.find_element('id', 'rn-in').send_keys(Keys.ENTER)
    wait(lambda: not vis('rn-in') and first().startswith('29 일 코인노래방 · 홍대'))
    assert first() == '29 일 코인노래방 · 홍대 11월 29일 일요일 · 3곡 · 1분 밤양갱 2번째 곡 Hype Boy', first()
    assert karaoke.session(sid)['session']['title'] == '코인노래방 · 홍대'
    # Esc는 그만두기 (바뀌지 않음)
    click('#sessions [data-rn]'); wait(lambda: vis('rn-in'))
    assert js("return document.getElementById('rn-in').value") == '코인노래방 · 홍대'
    js("document.getElementById('rn-in').value = '바뀌면 안 됨'")
    d.find_element('id', 'rn-in').send_keys(Keys.ESCAPE)
    wait(lambda: not vis('rn-in'))
    assert karaoke.session(sid)['session']['title'] == '코인노래방 · 홍대' and gesture('sessions') == 'v'
    # 바깥(녹음 안내 칸)을 눌러도 그만두기
    click('#sessions [data-rn]'); wait(lambda: vis('rn-in'))
    ActionChains(d).move_to_element(d.find_element('css selector', '.start-card p.web-only')).click().perform()   # 칸 가운데는 '음정 연습' 버튼
    wait(lambda: not vis('rn-in'))
    # 이름 지우기 → 다시 날짜로
    click('#sessions [data-rn]'); wait(lambda: vis('rn-in'))
    click('#sessions [data-rn-clear]')
    wait(lambda: not vis('rn-in') and first() == '29 일 11월 29일 일요일 저녁 7:20 3곡 · 1분 밤양갱 2번째 곡 Hype Boy')
    assert karaoke.session(sid)['session']['title'] == ''
    d.save_screenshot(os.path.join(SHOTS, '1-list.png'))
    # ---- 노래 찾기: 치는 대로 곡·녹음 이름, 찾은 글자 노랑, 띄어쓰기·대소문자 무시, 곡을 누르면 그 곡부터
    hits = lambda: js("return [...document.querySelectorAll('#search-res .row')].map(r => r.innerText.replace(/\\s+/g, ' ').trim())")
    d.find_element('id', 'q').send_keys('hypeb')
    wait(lambda: len(hits()) == 1)
    assert not vis('list-main') and vis('q-clear') and vis('search-res')
    assert hits() == ['3 Hype Boy 11월 29일 일 · 0:30']   # 이름 없는 녹음은 날짜 한 번만, hits()
    assert js("return document.querySelector('#search-res mark').textContent") == 'Hype B'
    assert txt('search-res').startswith('곡 1개 · 1번의 녹음'), txt('search-res')
    assert no_overflow()
    d.save_screenshot(os.path.join(SHOTS, '1c-search.png'))
    karaoke.act(admin, {'action': 'rename', 'id': sid, 'title': '밤 노래방'})
    js("const q = document.getElementById('q'); q.value = '밤'; q.dispatchEvent(new Event('input', {bubbles: true}))")
    wait(lambda: len(hits()) == 2)                                                          # 곡 '밤양갱' + 녹음 이름 '밤 노래방'
    assert hits()[0].startswith('1 밤양갱') and '녹음 이름 1개' in txt('search-res'), hits()
    js("const q = document.getElementById('q'); q.value = '없는노래'; q.dispatchEvent(new Event('input', {bubbles: true}))")
    wait(lambda: '노래나 녹음이 없어요' in txt('search-res'))
    assert js("return window.ledgerBack()") is True and vis('list-main') and not vis('search-res')   # 뒤로 = 찾기 끝
    assert js("return document.getElementById('q').value") == '' and js("return window.ledgerBack()") is False
    d.find_element('id', 'q').send_keys('HYPE')
    wait(lambda: len(hits()) == 1)
    click('#search-res [data-hit]')
    wait(lambda: vis('session-view') and txt('p-title') == 'Hype Boy')
    assert js("return location.hash") == f'#s-{sid}-' + str(karaoke.session(sid)['items'][2]['id'])
    js("history.back()")
    wait(lambda: vis('list-view') and vis('search-res') and len(hits()) == 1)                # 돌아오면 찾던 그대로
    click('#q-clear')
    wait(lambda: vis('list-main') and not vis('search-res'))
    karaoke.act(admin, {'action': 'rename', 'id': sid, 'title': ''})
    js("document.getElementById('audio').pause()")
    d.get(BASE + '/karaoke/')
    wait(lambda: vis('app') and len(js("return document.querySelectorAll('#sessions .row')")) == 1)
    # ---- 녹음 줄의 곡 칩: 모든 곡을 부른 순서대로 (제목 없는 곡은 점선 'N번째 곡'), 누르면 그 곡부터
    chips = js("return [...document.querySelectorAll('#sessions .row .chip')].map(c => c.textContent + (c.classList.contains('none') ? '(-)' : ''))")
    assert chips == ['밤양갱', '2번째 곡(-)', 'Hype Boy'], chips
    click('#sessions .row .chip:nth-child(3)')
    wait(lambda: vis('session-view') and txt('p-title') == 'Hype Boy')
    assert js("return location.hash") == f'#s-{sid}-' + str(karaoke.session(sid)['items'][2]['id'])
    js("document.getElementById('audio').pause(); history.back()")
    wait(lambda: vis('list-view') and vis('list-main'))
    # ---- 전체 랜덤 재생: 두 녹음의 곡을 섞어 이어서, ▾로 고르기, 곡 끝·⏭은 다음 랜덤 곡(다른 녹음이면 그 녹음을 엶), 한 바퀴면 멈춤
    sid2 = make_session('rec-20261129-2000-cd34')
    d.get(BASE + '/karaoke/')
    wait(lambda: vis('shuf') and txt('shuf-n') == '6곡')
    click('#shuf-menu'); wait(lambda: vis('sheet-wrap'))
    opts = js("return [...document.querySelectorAll('#sheet-body [data-shuf]')].map(b => b.innerText.replace(/\\s+/g, ' ').trim() + (b.disabled ? '(x)' : ''))")
    assert opts == ['모든 곡 섞기 6곡', '즐겨찾기 곡만 0곡(x)', '제목 있는 곡만 4곡'], opts
    click('#sheet-body [data-shuf="titled"]')
    shuf = lambda: js("return window.karaokeShuffle()")
    items = {g['id']: (x, g) for x in (sid, sid2) for g in karaoke.session(x)['items']}
    def at_pos(n):
        sh = shuf()
        x, g = items[sh['ids'][n]]
        return sh['pos'] == n and vis('session-view') and js("return location.hash") == f'#s-{x}-{g["id"]}' and txt('p-title') == (g['title'] or f"{g['n']}번째 곡") and not js("return document.getElementById('audio').paused")
    wait(lambda: shuf() and at_pos(0))
    assert len(shuf()['ids']) == 4 and all(items[i][1]['title'] for i in shuf()['ids'])
    assert txt('shuf-pos') == '제목 있는 곡 랜덤 1 / 4' and vis('shuf-bar') and txt('p-nextup').startswith('다음: ' + items[shuf()['ids'][1]][1]['title'])
    d.save_screenshot(os.path.join(SHOTS, '1d-shuffle.png'))
    hist = js("return history.length")
    time.sleep(.8); click('#p-next')
    wait(lambda: at_pos(1))
    assert js("return history.length") == hist                                         # 곡을 옮겨도 화면 기록은 늘지 않음 (뒤로 = 목록)
    g = items[shuf()['ids'][1]][1]
    time.sleep(.8); js("document.getElementById('audio').currentTime = arguments[0]", g['end'] - 0.6)   # 곡 끝 → 다음 랜덤 곡
    wait(lambda: at_pos(2))
    time.sleep(.8); js("window.karaokeMediaCmd('next', 0)")                            # 휴대폰 컨트롤러 ⏭도 같은 순서
    wait(lambda: at_pos(3) and txt('p-nextup') == '마지막 곡이에요')
    time.sleep(.8); click('#p-prev')                                                    # 곡 앞부분 ⏮ = 랜덤 순서의 앞 곡
    wait(lambda: at_pos(2))
    time.sleep(.8); click('#p-next'); wait(lambda: at_pos(3))
    time.sleep(.8); click('#p-next')                                                    # 한 바퀴 → 멈춤
    wait(lambda: shuf() is None and not vis('shuf-bar') and '랜덤 재생 4곡을 다 들었어요' in txt('s-msg'))
    assert js("return document.getElementById('audio').paused")
    # 모든 곡 → 랜덤 끄기, 다시 켜고 뒤로 = 목록·랜덤 끝
    click('#s-back'); wait(lambda: vis('list-view'))
    click('#shuf-go'); wait(lambda: shuf() and at_pos(0) and txt('shuf-pos') == '모든 곡 랜덤 1 / 6')
    click('#shuf-off'); wait(lambda: shuf() is None and not vis('shuf-bar') and not vis('p-nextup'))
    click('#s-back'); wait(lambda: vis('list-view'))
    click('#shuf-go'); wait(lambda: shuf() and vis('session-view'))
    assert not vis('dock')                                                              # 듣기 화면에는 아래 재생 줄 없음
    assert js("return window.ledgerBack()") is True
    # ---- 목록 아래 재생 줄: 목록으로 돌아와도 랜덤은 이어서 (곡 이름 · 랜덤 n/6 · 녹음 이름 · 시간), ⏭은 목록 그대로 다음 랜덤 곡
    paused = lambda: js("return document.getElementById('audio').paused")
    name = lambda g: f"{g['n']} · {g['title'] or str(g['n']) + '번째 곡'}"
    wait(lambda: vis('list-view') and shuf() and shuf()['pos'] == 0 and vis('dock'))
    x, g = items[shuf()['ids'][0]]
    assert txt('d-title') == name(g) and txt('d-sub').startswith('랜덤 1/6 · '), (txt('d-title'), txt('d-sub'))
    assert js("return document.body.classList.contains('has-dock')") and not paused()
    assert no_overflow()
    d.save_screenshot(os.path.join(SHOTS, '1e-dock.png'))
    time.sleep(.8); click('#d-next')
    x, g = items[shuf()['ids'][1]]
    wait(lambda: shuf()['pos'] == 1 and txt('d-title') == name(g) and txt('d-sub').startswith('랜덤 2/6') and not paused())
    assert vis('list-view') and js("return location.hash") == ''                       # 화면은 목록 그대로
    click('#d-play'); wait(lambda: paused() and js("return document.getElementById('d-play').getAttribute('aria-label')") == '재생')
    click('#d-open')                                                                    # 곡 이름 = 듣기 화면으로 (듣던 자리 그대로)
    wait(lambda: vis('session-view') and not vis('dock') and txt('p-title') == (g['title'] or f"{g['n']}번째 곡"))
    assert js("return location.hash") == f'#s-{x}' and paused()
    click('#shuf-off'); wait(lambda: shuf() is None)
    click('#s-back'); wait(lambda: vis('list-view') and vis('dock') and not txt('d-sub').startswith('랜덤'))
    click('#d-play'); wait(lambda: not paused())                                        # 랜덤이 아니어도 목록에서 이어 듣기
    js("document.getElementById('audio').pause()")
    karaoke.act(admin, {'action': 'delete', 'id': sid2})
    d.get(BASE + '/karaoke/')
    wait(lambda: vis('app') and len(js("return document.querySelectorAll('#sessions .row')")) == 1)

    # ---- 듣기: 제목·곡·파형
    click('#sessions [data-s]')
    wait(lambda: vis('session-view') and len(songs()) == 3)
    assert js("return location.hash") == f'#s-{sid}'
    assert txt('s-title') == '11월 29일 녹음' and txt('s-meta') == '11월 29일 (일) 19:20 · 3곡 · 노래 1분', txt('s-meta')
    assert songs() == ['밤양갱|0:20', '제목 없음|0:20', 'Hype Boy|0:30'], songs()
    assert 'h' not in gesture('songs') and 'h' not in gesture('player') and 'h' not in gesture('wave'), gesture('songs')
    assert txt('p-title') == '밤양갱' and txt('p-len') == '0:20' and now_row() == 0
    wait(lambda: js("return document.querySelectorAll('#wave i').length") >= 40 and not js("return document.getElementById('wave').classList.contains('flat')"))
    # ---- 볼륨: 100% 아래는 audio.volume, 넘기면 GainNode로 키움, 스피커 = 음소거, 이 기기에 기억
    vset = lambda v: js("const r = document.getElementById('v-range'); r.value = arguments[0]; r.dispatchEvent(new Event('input', {bubbles: true}))", v)
    vstate = lambda: js("return window.karaokeVolume()")
    assert vstate() == {'level': 100, 'muted': False, 'element': 1, 'gain': None} and txt('v-pct') == '100%'
    vset(50)
    assert vstate()['element'] == 0.5 and vstate()['gain'] is None and txt('v-pct') == '50%'
    vset(150)
    assert vstate()['element'] == 1 and abs(vstate()['gain'] - 1.5) < 1e-6 and txt('v-pct') == '150%'
    assert js("return document.getElementById('v-pct').classList.contains('boost')")
    vset(80)
    assert vstate()['element'] == 1 and abs(vstate()['gain'] - 0.8) < 1e-6      # 한 번 키운 뒤로는 gain으로
    click('#v-mute')
    assert vstate()['gain'] == 0 and vstate()['muted'] and txt('v-pct') == '끔'
    click('#v-mute')
    assert abs(vstate()['gain'] - 0.8) < 1e-6 and txt('v-pct') == '80%'
    assert js("return localStorage.getItem('karaoke_vol')") == '80'
    vset(100)
    # ---- 키보드 단축키: 단추와 똑같이, 파형 위에 잠깐 표시, ?는 단축키 창 (창이 열려 있으면 쉼)
    key = lambda *k: ActionChains(d).send_keys(*k).perform()
    shift = lambda k: ActionChains(d).key_down(Keys.SHIFT).send_keys(k).key_up(Keys.SHIFT).perform()
    flash = lambda: js("return window.karaokeKbdFlash()")
    paused = lambda: js("return document.getElementById('audio').paused")
    assert vis('kbd-help') == js("return matchMedia('(hover: hover) and (pointer: fine)').matches")
    js("document.activeElement.blur()")
    key(' '); wait(lambda: not paused() and flash() == '재생')
    assert js("return document.getElementById('p-play').classList.contains('kbd-hit')")
    key('k'); wait(lambda: paused() and flash() == '일시정지')
    key(Keys.ARROW_RIGHT); wait(lambda: 9.5 < cur_t() < 12 and flash() == '10초 앞으로')
    js("document.getElementById('audio').pause()")
    shift(Keys.ARROW_RIGHT); wait(lambda: now_row() == 1 and flash() == '다음 곡 · 2 · 2번째 곡', 5)
    shift(Keys.ARROW_LEFT); wait(lambda: now_row() == 0 and flash() == '이전 곡 · 1 · 밤양갱')
    shift(Keys.ARROW_RIGHT); wait(lambda: now_row() == 1)
    shift(Keys.ARROW_RIGHT); wait(lambda: now_row() == 2)
    shift(Keys.ARROW_RIGHT); wait(lambda: now_row() == 2 and flash() == '마지막 곡이에요')
    js("document.getElementById('audio').currentTime = 50")
    key(Keys.HOME); wait(lambda: abs(cur_t() - 40) < 1 and flash() == '곡 처음부터')
    js("document.getElementById('audio').pause()")
    key(Keys.ARROW_DOWN); wait(lambda: vstate()['level'] == 90 and flash() == '볼륨 90%')
    key(Keys.ARROW_UP, Keys.ARROW_UP, Keys.ARROW_UP); wait(lambda: vstate()['level'] == 120 and flash() == '볼륨 120% · 키움')
    assert txt('v-pct') == '120%' and js("return localStorage.getItem('karaoke_vol')") == '120'
    assert js("return document.getElementById('kbd-flash').classList.contains('red')")
    d.save_screenshot(os.path.join(SHOTS, '2b-keyboard.png'))
    key('m'); wait(lambda: vstate()['muted'] and flash() == '소리 끔')
    key('m'); wait(lambda: not vstate()['muted'] and flash() == '소리 켬 · 120%')
    vset(100)
    key('?'); wait(lambda: vis('sheet-wrap') and txt('sheet-title') == '키보드 단축키')
    assert '10초 뒤로 · 앞으로' in txt('sheet-body')
    d.save_screenshot(os.path.join(SHOTS, '2c-keyboard-help.png'))
    key(' '); time.sleep(.3)
    assert paused()                                                       # 창이 열려 있으면 쉼
    key(Keys.ESCAPE); wait(lambda: not vis('sheet-wrap'))
    wait(lambda: flash() is None, 3)
    click('#kbd-help'); wait(lambda: vis('sheet-wrap')); click('#sheet-x')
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
    # 멈춘 채 재생바를 누르면 자리만 옮기고 재생은 시작하지 않음
    time.sleep(.6)
    assert js("return document.getElementById('audio').paused") and 34 < cur_t() < 36.5, cur_t()
    # 재생바를 눌러도 휴대폰의 파란 눌림 표시·글자 고르기가 안 생김
    assert js("const s = getComputedStyle(document.getElementById('wave')); return [s.webkitTapHighlightColor, s.userSelect]") == ['rgba(0, 0, 0, 0)', 'none']
    js("document.getElementById('audio').pause()")
    d.save_screenshot(os.path.join(SHOTS, '2-session.png'))

    # ==========================================
    # 편집 화면: 위에 붙은 재생 줄 · 제목 칸 · 경계 · 빼기 · 되돌리기
    # ==========================================
    ids = [i['id'] for i in karaoke.session(sid)['items']]
    rows_n = lambda: js("return document.querySelectorAll('#edit-rows .erow').length")
    click('#s-edit')
    wait(lambda: vis('edit-view') and rows_n() == 3)
    assert js("return location.hash") == f'#e-{sid}' and not vis('session-view')
    assert js("return getComputedStyle(document.getElementById('mini')).position") == 'sticky'
    assert 'h' not in gesture('edit-rows') and 'h' not in gesture('mini'), gesture('edit-rows')
    # 위에 붙은 재생 칸은 듣기 화면과 같은 칸 (제목·별·파형·시간·다섯 단추), 듣던 자리 그대로 (2번째 곡 35초쯤)
    assert js("return document.getElementById('mini').contains(document.getElementById('player'))") and vis('wave') and vis('p-prev') and vis('p-next')
    assert txt('p-title') == '2번째 곡' and txt('p-len') == '0:20' and 14 < cur_t() < 17.5 + 20, cur_t()
    assert not vis('player-home') and vis('wave')
    assert js("return document.querySelectorAll('#wave i').length") >= 40
    assert js("return document.querySelector('#edit-rows .erow.play').dataset.i") == '1'
    assert js("return [...document.querySelectorAll('#edit-rows .ebnd .t')].map(e => e.textContent)") == ['0:20', '0:40']
    assert js("return document.querySelectorAll('#edit-rows .cutrow').length") == 0
    assert vis('sugg') and txt('sugg-text') == '곡 사이 조용한 구간 1곳 (1분)', txt('sugg-text')
    assert no_overflow()
    # 키보드: 편집 화면에서도 되고, 제목 칸에 있을 때는 글자로 (재생은 그대로)
    t0 = cur_t()
    js("document.querySelector(`[data-title='${arguments[0]}']`).focus()", ids[0])
    key(Keys.ARROW_RIGHT); time.sleep(.3)
    assert abs(cur_t() - t0) < .2 and js("return window.karaokeKbdFlash()") is None
    js("document.activeElement.blur()")
    key(Keys.ARROW_LEFT); wait(lambda: js("return window.karaokeKbdFlash()") == '10초 뒤로')
    js("const a = document.getElementById('audio'); a.pause(); a.currentTime = arguments[0]", t0)
    time.sleep(.3)
    # 제목 칸에 바로 입력 (바뀌면 저장)
    js("const i = document.querySelector(`[data-title='${arguments[0]}']`); i.focus(); i.value = '좋은 날'; i.dispatchEvent(new Event('change', {bubbles: true}))", ids[1])
    wait(lambda: karaoke.session(sid)['items'][1]['title'] == '좋은 날')
    wait(lambda: txt('p-title') == '좋은 날')
    # 최근에 부른 곡: 마지막으로 고른 칸(2번)으로
    wait(lambda: vis('recent-wrap'))
    assert js("return [...document.querySelectorAll('#recent .chip')].map(c => c.textContent)") == ['Hype Boy', '좋은 날', '밤양갱']
    assert txt('recent-hint') == '최근에 부른 곡 · 누르면 2번 제목으로'
    # 즐겨찾기 ★
    click(f'[data-fav="{ids[2]}"]')
    wait(lambda: js("return document.querySelector(`[data-fav='${arguments[0]}']`).classList.contains('on')", ids[2]))
    # 재생 줄 '여기서 나누기' (55초) → 곡 넷 → 되돌리기 → 곡 셋 (곡 번호·즐겨찾기 그대로)
    js("document.getElementById('audio').currentTime = 55"); time.sleep(.3)
    click('.chips [data-tool="split"]')
    wait(lambda: rows_n() == 4 and vis('toast'))
    assert txt('toast-text') == '0:55에서 곡을 나눴어요'
    d.save_screenshot(os.path.join(SHOTS, '3-edit.png'))
    click('#toast-undo')
    wait(lambda: rows_n() == 3 and txt('toast-text') == '되돌렸어요')
    assert [(i['id'], i['start'], i['title'], i['favorite']) for i in karaoke.session(sid)['items']] == [
        (ids[0], 0, '밤양갱', False), (ids[1], 20, '좋은 날', False), (ids[2], 40, 'Hype Boy', True)]
    # 경계 옮기기 창: 2번 → 3번 (0:40), +1초 −0.2초 → 0:40.8, 들어보기는 3초 앞부터
    click('[data-bnd="2"]'); wait(lambda: vis('sheet-wrap'))
    assert txt('sheet-title') == '2번 → 3번 곡 경계' and txt('z-val') == '0:40.0'
    assert js("return document.querySelectorAll('#zoom i').length") == 60
    click('#sheet-body [data-d="1"]'); click('#sheet-body [data-d="-0.2"]')
    assert txt('z-val') == '0:40.8'
    click('#z-listen')
    wait(lambda: 37.5 < cur_t() < 42 and not js("return document.getElementById('audio').paused"))
    click('#z-save')
    wait(lambda: not vis('sheet-wrap') and karaoke.session(sid)['items'][2]['start'] == 40.8)
    assert txt('toast-text') == '2번 → 3번 경계를 0:40.8로 옮겼어요' and js("return document.getElementById('audio').paused")
    # 경계를 여기로: 가장 가까운 경계를 재생 위치(39초)로
    js("document.getElementById('audio').currentTime = 39"); time.sleep(.3)
    click('.chips [data-tool="here"]')
    wait(lambda: karaoke.session(sid)['items'][2]['start'] == 39)
    # 구간 빼기: 재생 위치(10초)부터 15초 → 끝을 1초 당겨 24초, 이름 잡담
    js("document.getElementById('audio').currentTime = 10"); time.sleep(.3)
    click('.chips [data-tool="cut"]'); wait(lambda: vis('sheet-wrap'))
    assert txt('sheet-title') == '구간 빼기' and txt('z-av') == '0:10.0' and txt('z-bv') == '0:25.0' and txt('z-len') == '0:15 빼기'
    # 확대 파형은 화면 양끝에서 떨어져 있음 (휴대폰 화면 끝 '뒤로' 밀기와 겹치지 않게)
    edge = js("const r = document.getElementById('zoom').getBoundingClientRect(); return [r.left, window.innerWidth - r.right]")
    assert min(edge) >= 40, edge
    click('#sheet-body [data-sel="b"]'); click('#sheet-body [data-d="-1"]')
    assert txt('z-bv') == '0:24.0'
    click('#z-listen')   # 뺀 채로 이어 들어보기: 7초부터 → 10초에 24초로 건너뜀
    wait(lambda: cur_t() >= 24 and not js("return document.getElementById('audio').paused"), 8)
    js("document.getElementById('z-label').value = '잡담'")
    click('#z-save')
    wait(lambda: not vis('sheet-wrap') and len(karaoke.session(sid)['cuts']) == 1)
    s = karaoke.session(sid)
    assert [(c['start'], c['end'], c['label']) for c in s['cuts']] == [(10, 24, '잡담')]
    assert [i['length'] for i in s['items']] == [10, 15, 31], s['items']
    assert txt('toast-text') == '0:14 구간을 뺐어요'
    assert js("return [...document.querySelectorAll('#edit-rows .cutrow .grow')].map(e => e.textContent)") == ['✂ 빼낸 구간 0:10–0:24 (0:14) · 잡담']
    assert js("return [...document.querySelectorAll('#edit-rows .erow .len')].map(e => e.textContent)") == ['0:10', '0:15', '0:31']
    # 조용한 구간 추천 → 살펴보기 → 모두 빼기 → 되돌리기
    click('#sugg-go'); wait(lambda: vis('sheet-wrap'))
    assert txt('sheet-title') == '조용한 구간 1곳' and '0:26–0:49 (0:23)' in txt('sheet-body'), txt('sheet-body')
    click('#sg-all')
    wait(lambda: not vis('sheet-wrap') and len(karaoke.session(sid)['cuts']) == 2)
    assert not vis('sugg') and txt('toast-text') == '조용한 구간 1곳을 뺐어요'
    click('#toast-undo'); wait(lambda: len(karaoke.session(sid)['cuts']) == 1)
    # 곡 전체 빼기 (2번 곡) → 빼낸 구간이 이어져 하나로, 곡 둘
    click(f'[data-rm="{ids[1]}"]')
    wait(lambda: len(karaoke.session(sid)['items']) == 2)
    assert [(c['start'], c['end']) for c in karaoke.session(sid)['cuts']] == [(10, 39)]
    wait(lambda: rows_n() == 2 and txt('toast-text') == '2번 곡을 뺐어요')
    # 빼낸 구간 되살리기 → 되돌리기
    click('#edit-rows [data-cutback]')
    wait(lambda: karaoke.session(sid)['cuts'] == [])
    click('#toast-undo'); wait(lambda: len(karaoke.session(sid)['cuts']) == 1)
    assert no_overflow()
    d.save_screenshot(os.path.join(SHOTS, '4-edit-cuts.png'))

    # ---- 완료 → 듣기: 빼낸 구간 줄, 곡 길이는 뺀 만큼, 재생할 때 건너뜀
    # 편집 화면 재생 칸의 파형을 눌러도 재생은 시작하지 않음
    js("document.getElementById('audio').pause()")
    ActionChains(d).move_to_element_with_offset(d.find_element('id', 'wave'), 0, 0).click().perform()
    time.sleep(.5)
    assert js("return document.getElementById('audio').paused")
    click('#e-done')
    wait(lambda: vis('session-view') and len(songs()) == 2)
    assert js("return document.getElementById('session-view').contains(document.getElementById('player'))") and vis('player')
    assert songs() == ['밤양갱|0:10', 'Hype Boy|0:31'], songs()
    assert js("return [...document.querySelectorAll('#songs .gap-row')].map(e => e.textContent.trim())") == ['✂ 빼낸 구간 0:29 · 잡담']
    assert txt('s-meta') == '11월 29일 (일) 19:20 · 2곡 · 노래 1분 (빼낸 구간 1분)', txt('s-meta')
    # 한 곡만 재생: 1번 곡(0~39초, 10~39초는 빼낸 구간)은 10초에서 멈추고 2번 곡으로 넘어가지 않음
    paused = lambda: js("return document.getElementById('audio').paused")
    js("document.getElementById('audio').currentTime = 8; document.getElementById('audio').play()")
    wait(lambda: paused() and 9.8 < cur_t() < 10.05, 6)
    time.sleep(.5)
    assert paused() and now_row() == 0 and txt('p-cur') == '0:09', (cur_t(), txt('p-cur'))
    # 멈춘 곡 끝에서 재생을 누르면 그 곡 처음부터
    click('#p-play')
    wait(lambda: cur_t() < 2 and now_row() == 0 and not paused())
    js("document.getElementById('audio').pause()")
    # 마지막 곡을 끝까지(녹음 끝) 들은 뒤 재생 → 그 곡(2번) 처음부터
    js("document.getElementById('audio').currentTime = 69; document.getElementById('audio').play()")
    wait(lambda: paused() and cur_t() > 69.5, 6)
    assert now_row() == 1
    click('#p-play')
    wait(lambda: 39 <= cur_t() < 41.5 and now_row() == 1 and not paused())
    js("document.getElementById('audio').pause()")
    # 듣기 화면에는 고치는 단추가 없음 (편집 단추만)
    assert not js("return !!document.querySelector('#session-view [data-tool]')") and vis('s-edit')
    d.save_screenshot(os.path.join(SHOTS, '5-listen-cuts.png'))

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
    assert js("return [...document.querySelectorAll('#favs .row')].map(r => r.innerText.replace(/\\s+/g, ' ').trim())") == ['Hype Boy 11월 29일 녹음 · 0:31']
    assert js("return !!document.querySelector('#sessions .row .star-i')")
    click('#favs [data-fav]')
    wait(lambda: vis('session-view') and now_row() == 1 and cur_t() >= 39)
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
    # 폴더 녹음 (NAS music/녹음의 '날짜 제목' 파일, 곡마다 파일): 목록·곡 파일로 재생·곡 끝에서 멈춤·편집은 제목·★만
    # ==========================================
    for name, secs, mt in [('2026-10-06 jsbar.wav', 6, 1791290880), ('2026-10-06 rain.wav', 5, 1791291480)]:
        with wave.open(os.path.join(MUSIC, name), 'wb') as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000)
            w.writeframes(b''.join(struct.pack('<h', int(6000 * math.sin(i / 6))) for i in range(8000 * secs)))
        os.utime(os.path.join(MUSIC, name), (mt, mt))
    karaoke.scan()
    d.get(BASE + '/karaoke/')
    wait(lambda: '2곡 · 1분폴더' in txt('sessions'))   # 폴더 녹음은 '폴더' 꼬리표
    click('#sessions [data-s]')
    wait(lambda: vis('session-view') and len(songs()) == 2)
    assert songs() == ['jsbar|0:06', 'rain|0:05'] and txt('s-meta').endswith('폴더 · 2곡 · 노래 1분'), (songs(), txt('s-meta'))
    # 2번 곡을 누르면 그 곡 파일로 재생, 곡 끝에서 멈춤 (다음 곡이 없어도)
    click('#songs [data-g="1"]')
    wait(lambda: js("return document.getElementById('audio').getAttribute('src') || ''").startswith('/api/ledger/karaoke/file/') and now_row() == 1)
    wait(lambda: js("return document.getElementById('audio').paused") and txt('p-cur') in ('0:04', '0:05'), 10)
    assert now_row() == 1 and txt('p-title') == 'rain'
    # 이전 곡: 곡 뒷부분이면 그 곡 처음, 한 번 더(3초 안)면 1번 곡 파일로 바뀌어 처음부터
    click('#p-prev')
    wait(lambda: now_row() == 1 and not js("return document.getElementById('audio').paused") and txt('p-cur') == '0:00')
    click('#p-prev')
    wait(lambda: now_row() == 0 and not js("return document.getElementById('audio').paused"))
    first_id = karaoke.session(karaoke.state()['sessions'][0]['id'])['items'][0]['id']
    wait(lambda: js("return document.getElementById('audio').getAttribute('src').split('/').pop()") == str(first_id))   # 1번 곡 파일
    assert txt('p-title') == 'jsbar'
    js("document.getElementById('audio').pause()")
    # 편집: 제목 칸·★만 (나누기·빼기 칩·경계 줄·✂ 없음), 제목을 고치면 파일 이름도
    click('#s-edit')
    wait(lambda: vis('edit-view') and js("return document.querySelectorAll('#edit-rows .erow').length") == 2)
    assert not vis('sugg') and js("return getComputedStyle(document.querySelector('#edit-view .chips')).display") == 'none'
    assert js("return document.querySelectorAll('#edit-rows .ebnd, #edit-rows [data-rm]').length") == 0
    fid = karaoke.session(karaoke.state()['sessions'][0]['id'])['items'][1]['id']
    js("const i = document.querySelector(`[data-title='${arguments[0]}']`); i.focus(); i.value = '레인'; i.dispatchEvent(new Event('change', {bubbles: true}))", fid)
    wait(lambda: os.path.exists(os.path.join(MUSIC, '2026-10-06 레인.wav')))
    assert not os.path.exists(os.path.join(MUSIC, '2026-10-06 rain.wav'))
    click('#e-done'); wait(lambda: vis('session-view') and songs()[1] == '레인|0:05')
    # 녹음 메뉴: 이름만 (지우기·전체 내려받기 없음)
    click('#s-menu'); wait(lambda: vis('sheet-wrap'))
    assert js("return document.querySelectorAll('#sheet-body [data-o]').length") == 0 and 'music/녹음' in txt('sheet-body')
    click('#sheet-x')
    d.save_screenshot(os.path.join(SHOTS, '6-folder.png'))
    for name in os.listdir(MUSIC):
        os.remove(os.path.join(MUSIC, name))
    karaoke.scan()

    # ==========================================
    # 앱 안 (가짜 LedgerApp): 녹음 시작 → 녹음 중 → 녹음 끝 → 올리는 중
    # ==========================================
    d.execute_cdp_cmd('Page.addScriptToEvaluateOnNewDocument', {'source': """
        window.__k = { media: [], recording: sessionStorage.getItem('k_rec') === '1', paused: false, elapsed: 0, songs: [{ at: 0, title: '' }], calls: [], uploads: [] };
        window.LedgerApp = {
            karaokeState: () => { const k = window.__k; return JSON.stringify({ recording: k.recording, paused: k.paused, elapsed: k.elapsed,
                amp: k.recording ? 33000 : 0, songs: k.songs, uploads: k.uploads, free: 58e6 * 41.5, bytesPerHour: 58e6,
                ...(k.pitch ? { note: k.paused ? null : k.note, pitch: k.pitch } : {}) }); },
            karaokeStart: () => { const k = window.__k; k.calls.push('start'); k.recording = true; k.elapsed = 0; k.songs = [{ at: 0, title: '' }]; return 'ok'; },
            karaokeNext: () => { const k = window.__k; k.calls.push('next'); k.songs.push({ at: k.elapsed, title: '' }); },
            karaokePause: on => { window.__k.calls.push('pause:' + on); window.__k.paused = on; },
            karaokeTitle: (i, t) => { window.__k.calls.push('title:' + i + ':' + t); window.__k.songs[i].title = t; },
            karaokeStop: () => { const k = window.__k; k.calls.push('stop'); k.recording = false;
                k.uploads = [{ client: 'rec-x', started_at: '2026-12-03 21:04:31', title: '', size: 74e6, sent: 46.6e6, duration: 3120, songs: k.songs.length, state: 'up', error: '', unmetered: true }]; },
            karaokeUploadNow: () => window.__k.calls.push('upload'),
            karaokeShare: () => window.__k.calls.push('share'),
            karaokeMedia: j => { window.__k.media.push(j === 'null' ? null : JSON.parse(j)); },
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
    # 지금 부르는 음 (앱 1.65부터 note·pitch): 예전 앱은 줄이 없음
    assert not vis('rec-pitch')
    js("window.__k.pitch = Array.from({ length: 100 }, (_, i) => i % 25 >= 20 ? 0 : [640, 670, 690, 692][Math.floor(i / 25)]); window.__k.note = 69.23")
    wait(lambda: vis('rec-pitch') and txt('rp-n') == '라4' and txt('rp-c') == '▲ +23')
    assert js("return document.getElementById('rp-c').className") == 'c hi'
    blue = js("""const c = document.getElementById('rp-cv'), x = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
                 let n = 0; for (let i = 0; i < x.length; i += 4) if (x[i] < 60 && x[i + 1] < 90 && x[i + 2] > 150) n++; return n""")
    assert blue > 100, blue
    js("window.__k.note = 64.04"); wait(lambda: txt('rp-n') == '미4' and txt('rp-c') == '정확')
    js("window.__k.note = 61.8"); wait(lambda: txt('rp-n') == '레4' and txt('rp-c') == '▼ -20')
    d.save_screenshot(os.path.join(SHOTS, '4a-rec-pitch.png'))
    js("window.__k.note = null"); wait(lambda: txt('rp-n') == '–' and txt('rp-c') == '쉬는 중')
    js("window.__k.note = 69.0")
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
    wait(lambda: txt('rp-c') == '일시정지')
    click('#rec-pause'); wait(lambda: txt('rec-state') == '녹음 중')
    assert no_overflow()
    d.save_screenshot(os.path.join(SHOTS, '4-recording.png'))
    # 녹음 끝은 묻고 → 목록으로, 올리는 중 줄
    click('#rec-stop'); wait(lambda: vis('sheet-wrap'))
    assert '00:43:20' in txt('sheet-body')
    click('#stop-ok')
    wait(lambda: vis('list-view') and js("return document.querySelectorAll('#sessions .local').length") == 1)
    local = js("return document.querySelector('#sessions .local').innerText.replace(/\\s+/g, ' ').trim()")
    assert local == '3 목 12월 3일 목요일 밤 9:04 2곡 · 52분 · 74MB 올리는 중 62%', local
    assert js("return window.__k.calls") == ['start', 'next', 'title:1:사건의 지평선', 'title:0:밤양갱', 'pause:true', 'pause:false', 'stop']
    # 못 올린 녹음: 까닭과 '지금 올리기'
    js("window.__k.uploads[0].state = 'error'; window.__k.uploads[0].error = '연결이 끊겨 다음에 이어서 올려요'")
    wait(lambda: '연결이 끊겨' in txt('sessions'))
    assert js("return document.querySelector('#sessions .local .pill').textContent") == '못 올림'
    click('#sessions [data-up]')
    assert js("return window.__k.calls.slice(-1)[0]") == 'upload'
    assert no_overflow()
    d.save_screenshot(os.path.join(SHOTS, '5-uploading.png'))
    # ---- 휴대폰 재생 컨트롤러 (앱 1.43): 재생 상태를 알리고, 컨트롤러 단추(window.karaokeMediaCmd)로 조작
    sid2 = make_session('rec-20261129-1920-cd34')
    d.get(BASE + f'/karaoke/#s-{sid2}')
    wait(lambda: vis('session-view') and len(songs()) == 3)
    media = lambda: js("return window.__k.media.slice(-1)[0]")
    assert js("return window.__k.media[0]") is None                 # 페이지를 열면 지난 컨트롤러를 닫음
    click('#p-play')
    wait(lambda: (media() or {}).get('playing') is True)
    m = media()
    assert m['title'] == '1 · 밤양갱' and m['artist'] == '11월 29일 녹음' and m['duration'] == 20 and 0 <= m['position'] < 2, m
    js("window.karaokeMediaCmd('pause', 0)")
    wait(lambda: js("return document.getElementById('audio').paused") and media()['playing'] is False)
    js("window.karaokeMediaCmd('next', 0)")
    wait(lambda: now_row() == 1 and media()['playing'] is True and media()['title'] == '2 · 2번째 곡')
    js("window.karaokeMediaCmd('seek', 12.5)")
    wait(lambda: 32 < cur_t() < 33.2 and 12 < media()['position'] < 13.5)
    js("window.karaokeMediaCmd('back', 0)")
    wait(lambda: 22 < cur_t() < 24)
    js("window.karaokeMediaCmd('prev', 0)")                             # 곡 앞부분(3초 안)이면 앞 곡으로
    wait(lambda: cur_t() < 1.5 and now_row() == 0 and media()['title'] == '1 · 밤양갱')
    js("window.karaokeMediaCmd('pause', 0)")
    js("window.karaokeMediaCmd('play', 0)")
    wait(lambda: not js("return document.getElementById('audio').paused") and media()['playing'] is True)
    js("window.karaokeMediaCmd('pause', 0)")
    # 곡 끝에서 멈추면 지금 곡은 그대로 (다음 곡 시작과 붙어 있어도) → 재생은 그 곡 처음부터
    js("document.getElementById('audio').currentTime = 18.5"); time.sleep(.3)
    js("window.karaokeMediaCmd('play', 0)")
    wait(lambda: js("return document.getElementById('audio').paused") and cur_t() > 19.5, 6)
    time.sleep(.4)
    assert now_row() == 0 and media()['title'] == '1 · 밤양갱' and media()['playing'] is False, (now_row(), media())
    js("window.karaokeMediaCmd('play', 0)")
    wait(lambda: cur_t() < 2 and now_row() == 0)
    js("window.karaokeMediaCmd('pause', 0)")
    # 녹음을 지우면 컨트롤러도 닫음
    click('#s-menu'); wait(lambda: vis('sheet-wrap'))
    click('#sheet-body [data-o="del"]'); click('#del-ok')
    wait(lambda: vis('list-view') and media() is None)
    # 녹음 중에 다시 열면 바로 녹음 중 화면
    js("sessionStorage.setItem('k_rec', '1')")
    d.get(BASE + '/karaoke/')
    wait(lambda: vis('rec-view'))
    print('노래 화면 통과')
finally:
    d.quit()
