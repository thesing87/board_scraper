"""노래 편집 화면의 AI 정리 칸 (karaoke_ai.py): 처음엔 '찾기' → (ffmpeg 없으면 이유) → 듣는 중(조각 수, 저절로 새로 고침)
→ 끝나면 제안 요약·살펴보기 창(빼기·나누기·제목) → 하나 적용 → 모두 적용 → 되돌리기. Gemini는 부르지 않음 (답을 파일로 넣어 둠)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
from common import shot_dir
import tempfile, threading, socket, time, json, math, struct, wave
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', ADMIN_PASSWORD='Secr3t!', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범',
                  GEMINI_API_KEY='test-key', GEMINI_MODEL='gemini-test-flash', KARAOKE_MUSIC_DIR='')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, ledger, karaoke, karaoke_ai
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
SHOTS = shot_dir('karaoke_ai')
karaoke.TYPES['wav'] = 'audio/wav'

# ---- 녹음 하나: 120초, 휴대폰에서 곡 경계 없이 한 덩어리
cl = 'rec-20261214-2000-ai01'
karaoke.begin(admin, {'client': cl, 'started_at': '2026-12-14 20:00:05'})
os.makedirs(karaoke.DIR, exist_ok=True)
with wave.open(karaoke.part_path(cl), 'wb') as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000)
    w.writeframes(b''.join(struct.pack('<h', int(8000 * math.sin(i / 8))) for i in range(8000 * 120)))
sid = karaoke.finish(admin, {'client': cl, 'size': os.path.getsize(karaoke.part_path(cl)), 'duration': 120, 'songs': [{'at': 0, 'title': ''}]})['id']
for _ in range(50):
    if karaoke.session(sid)['session']['status'] == 'ready':
        break
    time.sleep(.1)
os.replace(karaoke.audio_path(sid, 'aac'), karaoke.audio_path(sid, 'wav'))
with storage._db() as conn, conn:
    conn.execute("UPDATE karaoke_sessions SET ext = 'wav' WHERE id = ?", (sid,))

o = Options()
for a in ['--headless=new', '--window-size=420,900', '--autoplay-policy=no-user-gesture-required']:
    o.add_argument(a)
d = Chrome(options=o)
js = d.execute_script
vis = lambda i: js(f"const e = document.getElementById('{i}'); return !!e && !e.hidden && e.offsetHeight > 0")
txt = lambda i: js(f"return document.getElementById('{i}').textContent.replace(/\\s+/g, ' ').trim()")
click = lambda sel: js("document.querySelector(arguments[0]).click()", sel)
titles = lambda: js("return [...document.querySelectorAll('#edit-rows [data-title]')].map(e => e.value)")


def wait(cond, seconds=10):
    for _ in range(int(seconds * 5)):
        if cond():
            return
        time.sleep(.2)
    raise AssertionError('기다려도 안 됨')


try:
    d.get(BASE + '/karaoke/'); time.sleep(1)
    js("localStorage.setItem('admin_token', arguments[0])", web_server.ADMIN_TOKEN)
    d.get(BASE + '/karaoke/')
    wait(lambda: vis('app'))
    js("location.hash = arguments[0]", f'#e-{sid}')
    wait(lambda: vis('edit-view') and vis('ai-box'))
    # ---- 처음: 찾기
    assert txt('ai-text').startswith('AI로 노래 부분 찾기') and txt('ai-go') == '찾기', txt('ai-text')
    # 서버에 ffmpeg가 없으면 이유
    click('#ai-go'); wait(lambda: 'ffmpeg' in txt('e-msg'))

    # ---- 듣는 중: 조각 수, 8초 뒤 저절로 새로 고침 → 끝난 결과
    karaoke_ai._running.add(sid)
    karaoke_ai._write(sid, {'status': 'running', 'duration': 120, 'chunks': {}, 'done': 0, 'total': 1})
    d.refresh()
    wait(lambda: vis('ai-box') and 'AI가 듣는 중' in txt('ai-text'))
    assert txt('ai-text') == 'AI가 듣는 중… (0/1 조각 · 20분 조각마다 1~2분)' and not vis('ai-go'), txt('ai-text')
    assert js("return document.getElementById('ai-box').classList.contains('busy')")
    d.save_screenshot(os.path.join(SHOTS, '1-running.png'))
    # 노래 둘: 0:10~0:50 '좋니', 1:00~1:50 '밤양갱'
    karaoke_ai._write(sid, {'status': 'done', 'duration': 120, 'done': 1, 'total': 1,
                            'songs': karaoke_ai.merge([(0, [{'start': 10, 'end': 50, 'title': '좋니'}, {'start': 60, 'end': 110, 'title': '밤양갱'}])], 120)})
    karaoke_ai._running.discard(sid)
    wait(lambda: txt('ai-text').startswith('AI 제안'), 15)
    assert txt('ai-text') == 'AI 제안 · 뺄 구간 3곳 (0:24) · 새 곡 경계 1곳 · 곡 제목 1곡', txt('ai-text')
    assert txt('ai-go') == '살펴보기'
    d.save_screenshot(os.path.join(SHOTS, '2-done.png'))

    # ---- 살펴보기 창
    click('#ai-go'); wait(lambda: vis('sheet-wrap'))
    rows = js("return [...document.querySelectorAll('#sheet-body .srow')].map(r => r.innerText.replace(/\\s+/g, ' ').trim())")
    assert rows == ['0:00–0:08 (0:08) 들어보기 빼기', '0:51–0:58 (0:07) 들어보기 빼기', '1:51–2:00 (0:08) 들어보기 빼기',
                    '0:58부터 새 곡 · 밤양갱 들어보기 나누기', '1번 ← 좋니 넣기'], rows
    assert js("return document.documentElement.scrollWidth <= window.innerWidth")
    d.save_screenshot(os.path.join(SHOTS, '3-sheet.png'))
    # 하나 적용 (첫 빼기) → 창이 남은 제안으로 다시
    click('#sheet-body [data-kind="cuts"][data-k="0"]')
    wait(lambda: len(js("return document.querySelectorAll('#sheet-body [data-kind=\"cuts\"]')")) == 2)
    assert txt('toast-text') == 'AI가 고른 구간을 뺐어요'
    assert '빼낸 구간 0:00–0:08' in txt('edit-rows')

    # ---- 모두 적용 → 곡 둘·제목·빼낸 구간 셋, 제안 없음
    click('#ai-all'); wait(lambda: not vis('sheet-wrap'))
    wait(lambda: titles() == ['좋니', '밤양갱'])
    assert txt('toast-text').startswith('AI 제안을 적용했어요'), txt('toast-text')
    assert txt('ai-text') == 'AI가 노래 2곡을 찾았어요 · 제안을 모두 반영했어요' and txt('ai-go') == '다시 찾기', txt('ai-text')
    assert len(js("return document.querySelectorAll('#edit-rows .cutrow')")) == 3
    d.save_screenshot(os.path.join(SHOTS, '4-applied.png'))
    # 되돌리기: 모두 적용 전으로 (빼기 하나만 남음)
    click('#toast-undo')
    wait(lambda: titles() == [''] and len(js("return document.querySelectorAll('#edit-rows .cutrow')")) == 1)
    assert txt('ai-text') == 'AI 제안 · 뺄 구간 2곳 (0:15) · 새 곡 경계 1곳 · 곡 제목 1곡', txt('ai-text')
    print('AI 정리 화면 통과')
finally:
    d.quit()
    srv.shutdown()
