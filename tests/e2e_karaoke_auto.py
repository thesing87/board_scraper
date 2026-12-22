"""노래 저절로 나누기 화면: 앱 안(가짜 LedgerApp 1.71) 녹음 중 화면 — 첫 곡 기다림 → 듣는 중 → 제목 넣음 → 곡 사이(아직 안 끝났어요) → 곧 끝냄(계속 녹음),
예전 앱(상태에 phase 없음)은 예전 모양 그대로. 듣기 화면 — '저절로 나눔'·'곡 사이 n초 뺌'·제목을 모르는 곡 칸(AI 짐작 고르기·직접 쓰기).
밝은·어두운 화면, 휴대폰 폭 넘침 없음"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
from common import shot_dir
import tempfile, threading, socket, time, json, math, struct, wave
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범', GEMINI_API_KEY='test')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, ledger, karaoke, karaoke_ai, karaoke_auto, gemini
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

karaoke._ffmpeg = lambda: None
gemini.GEMINI_API_KEY = 'test'
storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
threading.Thread(target=web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer).serve_forever, daemon=True).start()
ledger.people()
with storage._db() as conn:
    admin = {'id': conn.execute("SELECT id FROM ledger_users WHERE name = '임기범'").fetchone()['id'], 'name': '임기범'}
SHOTS = shot_dir('karaoke_auto')
karaoke.TYPES['wav'] = 'audio/wav'

# ---- 저절로 나눈 녹음 (90초, 세 곡, 사이 둘): 1번은 전에 부른 곡, 2·3번은 모르는 곡
CL = 'rec-20261222-2104-ab12'
karaoke.begin(admin, {'client': CL, 'started_at': '2026-12-22 21:04:05'})
os.makedirs(karaoke.DIR, exist_ok=True)
with wave.open(karaoke.part_path(CL), 'wb') as w:
    w.setparams((1, 2, 8000, 0, 'NONE', ''))
    w.writeframes(b''.join(struct.pack('<h', int(8000 * math.sin(i / 8))) for i in range(8000 * 90)))
sid = karaoke.finish(admin, {'client': CL, 'size': os.path.getsize(karaoke.part_path(CL)), 'duration': 90,
                             'songs': [{'at': 0, 'title': '밤양갱'}, {'at': 30, 'title': ''}, {'at': 60, 'title': ''}]})['id']
for _ in range(50):
    if karaoke.session(sid)['session']['status'] == 'ready':
        break
    time.sleep(.1)
os.replace(karaoke.audio_path(sid, 'aac'), karaoke.audio_path(sid, 'wav'))
with storage._db() as conn, conn:
    conn.execute("UPDATE karaoke_sessions SET ext = 'wav' WHERE id = ?", (sid,))
    for a, b, label in ((0, 4, 'lead'), (24, 30, 'gap'), (52, 60, 'gap')):
        karaoke._add_cut(conn, sid, a, b, karaoke_auto.LABELS[label])
karaoke_auto._write(karaoke_auto.split_path(sid), {'ver': 1, 'duration': 90, 'found': 2, 'wait': True})

APP = """window.__calls = []; window.__st = {recording: true, paused: false, elapsed: 12, amp: 900, started_at: '2026-12-23 20:00:00', client: 'c', uploads: [], free: 1e10, bytesPerHour: 5.8e7,
  note: null, pitch: [], songs: [{at: 0, title: ''}], phase: 'wait', since: 0, first: 0, name: 'look', ending: -1};
window.LedgerApp = new Proxy({karaokeState: () => JSON.stringify(window.__st), karaokeStart: () => 'ok'},
  {get: (t, k) => t[k] || ((...a) => { window.__calls.push([k, ...a]); return ''; }), has: () => true});"""

o = Options()
for a in ['--headless=new', '--window-size=420,900', '--autoplay-policy=no-user-gesture-required']:
    o.add_argument(a)
d = Chrome(options=o)
js = d.execute_script
vis = lambda i: js(f"const e = document.getElementById('{i}'); return !!e && !e.hidden && e.offsetHeight > 0")
txt = lambda i: js(f"return document.getElementById('{i}').textContent.replace(/\\s+/g, ' ').trim()")
click = lambda sel: js("document.querySelector(arguments[0]).click()", sel)
no_overflow = lambda: js("return document.documentElement.scrollWidth <= window.innerWidth")


def wait(cond, seconds=12):
    for _ in range(int(seconds * 5)):
        if cond():
            return
        time.sleep(.2)
    raise AssertionError('기다려도 안 됨')


def shot(name):
    for theme in ('light', 'dark'):
        js("document.documentElement.classList.toggle('theme-dark', arguments[0])", theme == 'dark')
        time.sleep(.25)
        d.save_screenshot(os.path.join(SHOTS, f'{name}-{theme}.png'))
        assert no_overflow(), (name, theme)
    js("document.documentElement.classList.remove('theme-dark')")


def state(**k):
    js("Object.assign(window.__st, arguments[0])", k)
    time.sleep(.7)


calls = lambda: js("const c = window.__calls.filter(x => x[0].startsWith('karaoke') && !/Media|State/.test(x[0])); window.__calls = []; return c")
rows = lambda: js("return [...document.querySelectorAll('#rec-songs .song')].map(r => r.innerText.replace(/\\s+/g, ' ').trim() + (r.classList.contains('live') ? '*' : ''))")

try:
    d.get(BASE + '/karaoke/'); time.sleep(.5)
    js("localStorage.setItem('admin_token', arguments[0])", common.admin_device(d, BASE))
    # ---- 듣기 화면: 제목을 맞히는 중 → 모르는 곡 칸
    d.get(BASE + f'/karaoke/?s#s-{sid}')
    wait(lambda: vis('ask-box'))
    assert txt('s-meta').endswith('3곡 · 노래 1분 · 저절로 나눔'), txt('s-meta')
    gaps = js("return [...document.querySelectorAll('#songs .gap-row')].map(r => r.innerText.trim())")
    assert gaps == ['노래 시작 전 4초 뺌', '곡 사이 6초 뺌', '곡 사이 8초 뺌'], gaps
    assert js("return document.querySelector('#songs').firstElementChild.className") == 'gap-row'      # 첫 곡 앞
    assert '알아보고 있어요' in txt('ask-t') and txt('ask-row') == '직접 쓰기'
    # 다 맞히면 (화면이 저절로 다시 봄) AI 짐작이 있는 곡부터
    songs = [{'start': 4.0, 'end': 24.0, 'title': ''}, {'start': 30.0, 'end': 52.0, 'title': ''}, {'start': 60.0, 'end': 90.0, 'title': ''}]
    cand = lambda *t: {'lyrics': '', 'candidates': [{'title': a, 'artist': b, 'sure': 'high'} for a, b in t]}
    karaoke_ai._write(sid, {'status': 'done', 'phase': 'titles', 'split': True, 'duration': 90, 'chunks': {}, 'songs': songs,
                            'titles': {'0': cand(), '1': cand(), '2': cand(('취중 고백', '김민석'), ('고백', '델리스파이스'))}})
    karaoke_auto._write(karaoke_auto.split_path(sid), {'ver': 1, 'duration': 90, 'found': 2, 'wait': False, 'named': 1})
    wait(lambda: txt('ask-t') == '3번 곡 제목을 골라 주세요', 15)
    picks = js("return [...document.querySelectorAll('#ask-row button')].map(b => b.textContent + (b.className ? '!' : ''))")
    assert picks == ['취중 고백 · 김민석!', '고백 · 델리스파이스', '직접 쓰기'], picks
    shot('1-ask')
    click('#ask-row button')
    wait(lambda: karaoke.session(sid)['items'][2]['title'] == '취중 고백')
    wait(lambda: txt('ask-t') == '2번 곡 제목을 골라 주세요')           # 짐작이 없는 곡: 직접 쓰기만
    assert txt('ask-row') == '직접 쓰기' and '제목을 써 주세요' in txt('ask-p')
    click('#ask-row button')
    wait(lambda: vis('t-in'))
    js("document.getElementById('t-in').value = '내가 쓴 제목'"); click('#t-ok')
    wait(lambda: not vis('ask-box') and not vis('sheet-wrap'))
    assert [g['title'] for g in karaoke.session(sid)['items']] == ['밤양갱', '내가 쓴 제목', '취중 고백']

    # ---- 녹음 중 화면 (앱 1.71)
    d.execute_cdp_cmd('Page.addScriptToEvaluateOnNewDocument', {'source': APP})
    d.get(BASE + '/karaoke/?x#rec')
    wait(lambda: vis('rec-view') and vis('ra-title'))
    assert (txt('ra-k'), txt('ra-title'), txt('ra-btn'), txt('ra-split')) == ('첫 곡 기다리는 중', '노래를 시작해 주세요', '첫 곡 제목 미리 넣기', '지금 시작')
    assert not vis('rec-next') and not vis('rec-title') and not vis('rec-time') and not vis('rec-sect')
    assert js("return document.getElementById('meter').classList.contains('quiet')")
    shot('2-wait')
    calls(); click('#ra-split'); assert calls() == [['karaokeNext']]
    state(phase='song', since=15, first=15, elapsed=48, amp=9000, note=57, pitch=[570] * 100)
    assert (txt('ra-k'), txt('ra-t'), txt('ra-title'), txt('ra-btn'), txt('ra-split')) == ('1번째 곡', '0:33', '듣는 중…', '제목 넣기', '여기서 나누기')
    assert rows() == ['1 지금 부르는 곡 0:33*'], rows()
    state(name='new'); assert txt('ra-title') == '처음 부르는 곡' and '끝난 뒤에' in txt('ra-why')
    state(name='none'); assert txt('ra-title') == '제목 없음'
    click('#ra-btn'); wait(lambda: vis('t-in'))
    js("document.getElementById('t-in').value = '손으로 쓴 제목'"); click('#t-ok')
    assert calls() == [['karaokeTitle', 0, '손으로 쓴 제목']]
    state(songs=[{'at': 0, 'title': '손으로 쓴 제목', 'named': 'hand', 'end': 230}, {'at': 260, 'title': '밤양갱', 'by': 'auto', 'named': 'auto'}], since=260, elapsed=353, name='look')
    assert (txt('ra-k'), txt('ra-t'), txt('ra-title'), txt('ra-why'), txt('ra-btn')) == ('2번째 곡', '1:33', '밤양갱', '전에 부른 곡이라 제목을 넣었어요', '제목 고치기')
    assert rows() == ['1 손으로 쓴 제목 3:35', '2 밤양갱 1:33*'], rows()
    shot('3-song')
    calls(); click('#ra-split'); assert calls() == [['karaokeNext']]
    state(elapsed=280); click('#ra-split'); assert calls() == [] and '방금 2번째 곡으로 나눴어요' in txt('toast')   # 저절로 나눈 직후
    state(songs=[{'at': 0, 'title': '손으로 쓴 제목', 'end': 230}, {'at': 260, 'title': '밤양갱', 'by': 'auto', 'named': 'auto', 'end': 470}], phase='gap', since=470, elapsed=488)
    assert (txt('ra-k'), txt('ra-t'), txt('ra-title'), txt('ra-btn')) == ('곡 사이', '0:18', '다음 곡을 기다려요', '아직 안 끝났어요') and '2번째 곡이 끝났어요' in txt('ra-why')
    assert rows()[1] == '2 밤양갱 3:30', rows()
    shot('4-gap')
    calls(); click('#ra-btn'); assert calls() == [['karaokeNotYet']]
    state(ending=42, elapsed=1088)
    assert '42초 뒤 녹음을 끝내요' in txt('ra-why') and txt('ra-btn') == '계속 녹음'
    click('#ra-btn'); assert calls() == [['karaokeKeep']]
    state(ending=-1, paused=True); assert txt('ra-dot') == '일시정지' and txt('rec-pause') == '계속 녹음'
    # ---- 예전 앱 (phase 없음): 예전 모양
    js("['phase', 'since', 'first', 'name', 'ending'].forEach(k => delete window.__st[k])"); state(paused=False)
    assert vis('rec-next') and vis('rec-title') and vis('rec-time') and not vis('ra-title') and not vis('ra-btn') and vis('rec-sect')
    logs = [l for l in d.get_log('browser') if l['level'] == 'SEVERE' and 'favicon' not in l['message'] and '401' not in l['message']]
    assert not logs, logs
finally:
    d.quit()
print('OK e2e_karaoke_auto')
