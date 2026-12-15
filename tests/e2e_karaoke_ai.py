"""노래 편집 화면의 AI 정리 칸 (karaoke_ai.py): 처음엔 '찾기' → (ffmpeg 없으면 이유) → 듣는 중(조각 수 → 곡 제목 찾는 중, 저절로 새로 고침)
→ 끝나면 제안 요약·살펴보기 창(빼기·나누기·제목 후보와 들린 가사) → 구간 재생 막대(누르면 그 자리로·±10초·다시 누르면 닫힘)
→ 하나 적용 → 다른 후보로 제목 → 직접 쓰기 칸 → 모두 적용 → 되돌리기. Gemini는 부르지 않음 (답을 파일로 넣어 둠)"""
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
    wait(lambda: vis('ai-box') and 'AI가 노래 부분을 찾는 중' in txt('ai-text'))
    assert txt('ai-text') == 'AI가 노래 부분을 찾는 중… (0/1 조각 · 20분 조각마다 1~2분)' and not vis('ai-go'), txt('ai-text')
    assert js("return document.getElementById('ai-box').classList.contains('busy')")
    d.save_screenshot(os.path.join(SHOTS, '1-running.png'))
    # 곡 제목을 찾는 중
    karaoke_ai._write(sid, {'status': 'running', 'phase': 'titles', 'duration': 120, 'done': 1, 'total': 2})
    wait(lambda: txt('ai-text').startswith('AI가 곡 제목을 찾는 중'), 15)
    assert txt('ai-text') == 'AI가 곡 제목을 찾는 중… (1/2곡 · 가사를 받아써 검색)', txt('ai-text')
    # 노래 둘: 0:10~0:50 '좋니'(확신, 다른 후보 '오르막길'), 1:00~1:50 '밤양갱'(비슷함)
    karaoke_ai._write(sid, {'status': 'done', 'phase': 'titles', 'duration': 120, 'done': 2, 'total': 2,
                            'songs': karaoke_ai.merge([(0, [{'start': 10, 'end': 50, 'title': ''}, {'start': 60, 'end': 110, 'title': ''}])], 120),
                            'titles': {'0': {'lyrics': '좋니 좋으니 너의 그 마음', 'candidates': [{'title': '좋니', 'artist': '윤종신', 'sure': 'high'},
                                                                                         {'title': '오르막길', 'artist': '윤종신', 'sure': 'low'}]},
                                       '1': {'lyrics': '', 'candidates': [{'title': '밤양갱', 'artist': '비비', 'sure': 'mid'}]}}})
    karaoke_ai._running.discard(sid)
    wait(lambda: txt('ai-text').startswith('AI 제안'), 15)
    assert txt('ai-text') == 'AI 제안 · 뺄 구간 3곳 (0:24) · 새 곡 경계 1곳 · 곡 제목 1곡', txt('ai-text')
    assert txt('ai-go') == '살펴보기' and not vis('ai-go2')
    d.save_screenshot(os.path.join(SHOTS, '2-done.png'))

    # ---- 살펴보기 창
    click('#ai-go'); wait(lambda: vis('sheet-wrap'))
    rows = js("return [...document.querySelectorAll('#sheet-body .srow')].map(r => r.innerText.replace(/\\s+/g, ' ').trim())")
    assert rows == ['0:00–0:08 (0:08) 들어보기 범위 안 빼기 빼기', '0:51–0:58 (0:07) 들어보기 범위 안 빼기 빼기', '1:51–2:00 (0:08) 들어보기 범위 안 빼기 빼기',
                    '0:58부터 새 곡 · 밤양갱 들어보기 나누기', '1번 ← 좋니 · 윤종신 들어보기 넣기'], rows
    assert txt('sheet-body').count('들린 가사: “좋니 좋으니 너의 그 마음”') == 1
    alts = js("return [...document.querySelectorAll('#sheet-body .ai-alts .chip')].map(b => b.innerText.trim())")
    assert alts == ['오르막길 · 윤종신 ?', '✎ 직접 쓰기', '↻ 다시 찾기'], alts
    assert js("return document.documentElement.scrollWidth <= window.innerWidth")
    d.save_screenshot(os.path.join(SHOTS, '3-sheet.png'))

    # ---- 구간 재생 막대: 들어보기 → 그 줄 아래 막대, 재생, 막대 가운데를 누르면 그 자리로, −10초는 구간 처음까지만, 다시 누르면 닫힘
    hear = '#sheet-body .srow:nth-of-type(2) [data-hear]'
    first_row = "document.querySelectorAll('#sheet-body .srow')[0]"
    js(f"{first_row}.querySelector('[data-hear]').click()")
    wait(lambda: js("return !!document.querySelector('#sheet-body .rp')"))
    assert js(f"return {first_row}.nextElementSibling.classList.contains('rp') && {first_row}.querySelector('[data-hear]').textContent === '닫기'")
    wait(lambda: not js("return document.getElementById('audio').paused") and js("return document.getElementById('audio').currentTime") > 0.3)
    js("""const bar = document.querySelector('.rp-bar'), r = bar.getBoundingClientRect();
          bar.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true, clientX: r.left + r.width / 2, clientY: r.top + 5, pointerId: 1 }));
          bar.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, pointerId: 1 }));""")
    t = js("return document.getElementById('audio').currentTime")
    assert 4.0 <= t <= 5.2, t
    time.sleep(0.5)
    assert js("return document.querySelector('.rp-t').textContent").endswith('/ 0:08')
    assert js("return parseFloat(document.querySelector('.rp-head').style.left)") > 45
    js("document.querySelector('[data-rp=\"-10\"]').click()")
    assert js("return document.getElementById('audio').currentTime") < 0.6
    d.save_screenshot(os.path.join(SHOTS, '3b-player.png'))
    # 구간 끝에서 멈춤
    js("document.querySelector('[data-rp=\"10\"]').click()")
    wait(lambda: js("return document.getElementById('audio').paused"))
    assert js("return document.getElementById('audio').currentTime") < 8.6
    assert js("return document.querySelector('.rp-play').textContent") == '▶'
    js(f"{first_row}.querySelector('[data-hear]').click()")
    wait(lambda: not js("return !!document.querySelector('#sheet-body .rp')"))

    n_cuts = lambda: len(js("return document.querySelectorAll('#sheet-body [data-kind=\"cuts\"]')"))
    # 안 빼기 → 제안에서 사라짐, 되돌리기로 다시
    click('#sheet-body [data-skip="1"]')
    wait(lambda: n_cuts() == 2)
    assert txt('toast-text') == '0:51–0:58은 빼지 않기로 했어요' and not len(js("return document.querySelectorAll('#edit-rows .cutrow')"))
    click('#toast-undo')
    wait(lambda: n_cuts() == 3 and vis('sheet-wrap'))
    # 범위 고르기: 구간 빼기 창이 AI 범위로 열림 → 끝을 1초 당겨 빼기 → AI 제안 창으로 돌아옴
    click('#sheet-body [data-range="0"]')
    wait(lambda: txt('sheet-title') == 'AI 제안 · 뺄 범위 고르기')
    assert txt('z-av') == '0:00.0' and txt('z-bv') == '0:08.5', (txt('z-av'), txt('z-bv'))
    assert js("return document.getElementById('z-label').value") == 'AI: 노래 아님'
    d.save_screenshot(os.path.join(SHOTS, '3c-range.png'))
    click('#sheet-body [data-sel="b"]'); click('#sheet-body [data-d="-1"]')
    assert txt('z-bv') == '0:07.5', txt('z-bv')
    click('#z-save')
    wait(lambda: txt('sheet-title') == 'AI 제안' and n_cuts() == 2)
    assert txt('toast-text') == '0:07 구간을 뺐어요', txt('toast-text')
    assert '빼낸 구간 0:00–0:07' in txt('edit-rows') and 'AI: 노래 아님' in txt('edit-rows')
    # 되돌리면 빼낸 구간도 AI 제안도 다시 → 다시 골라 뺌
    click('#toast-undo')
    wait(lambda: n_cuts() == 3 and not len(js("return document.querySelectorAll('#edit-rows .cutrow')")))
    click('#sheet-body [data-range="0"]'); wait(lambda: vis('z-save'))
    click('#sheet-body [data-sel="b"]'); click('#sheet-body [data-d="-1"]'); click('#z-save')
    wait(lambda: txt('sheet-title') == 'AI 제안' and n_cuts() == 2)
    # 제목 하나 다시 찾기: 이 시험 서버는 ffmpeg가 없어 이유가 보임
    click('#sheet-body [data-retitle="0"]')
    wait(lambda: 'ffmpeg' in txt('sheet-msg'))
    # 다른 후보로 제목 → 그 제목도 후보라 제목 제안은 사라짐
    click('#sheet-body [data-alt="0"][data-j="0"]')
    wait(lambda: titles() == ['오르막길'])
    assert txt('toast-text') == "1번 제목을 '오르막길'(으)로 넣었어요", txt('toast-text')
    assert not js("return document.querySelectorAll('#sheet-body .trow').length")
    # 직접 쓰기: 다시 '좋니' 후보로 돌아가도록 제목을 지우고, 직접 쓰기 칸에서 저장
    click('#sheet-x'); wait(lambda: not vis('sheet-wrap'))
    js("document.querySelector('#edit-rows [data-title]').value = ''; document.querySelector('#edit-rows [data-title]').dispatchEvent(new Event('change', { bubbles: true }))")
    wait(lambda: titles() == [''] and txt('ai-text').endswith('곡 제목 1곡'))
    click('#ai-go')
    wait(lambda: vis('sheet-wrap') and js("return document.querySelectorAll('#sheet-body .trow').length") == 1)
    click('#sheet-body [data-write="0"]')
    wait(lambda: vis('ai-own'))
    assert js("return document.getElementById('ai-own').value") == '좋니'
    # 직접 쓰기 칸이 열리면 줄의 단추도 '저장' → 누르면 AI 후보('좋니')가 아니라 쓴 제목이 들어감
    assert js("return document.querySelector('#sheet-body .trow [data-kind=\"titles\"]').textContent") == '저장'
    js("const i = document.getElementById('ai-own'); i.value = '좋니 (라이브)'")
    click('#sheet-body .trow [data-kind="titles"]')
    wait(lambda: titles() == ['좋니 (라이브)'])
    assert txt('toast-text') == "1번 제목을 '좋니 (라이브)'(으)로 넣었어요", txt('toast-text')

    # ---- 모두 적용 → 곡 둘·제목·빼낸 구간 셋, 제안 없음
    if not vis('sheet-wrap'):
        click('#ai-go'); wait(lambda: vis('sheet-wrap'))
    click('#ai-all'); wait(lambda: not vis('sheet-wrap'))
    wait(lambda: titles() == ['좋니 (라이브)', '밤양갱'])
    assert txt('toast-text').startswith('AI 제안을 적용했어요'), txt('toast-text')
    # 직접 쓴 '좋니 (라이브)'는 후보와 달라도 바꾸자고 하지 않음 · 곡마다 제목 다시 찾기는 살펴보기에서, 처음부터 다시도
    assert txt('ai-text') == 'AI가 노래 2곡을 찾았어요 · 제안을 모두 반영했어요' and txt('ai-go') == '살펴보기' and txt('ai-go2') == '처음부터 다시', txt('ai-text')
    assert len(js("return document.querySelectorAll('#edit-rows .cutrow')")) == 3
    d.save_screenshot(os.path.join(SHOTS, '4-applied.png'))
    # 되돌리기: 모두 적용 전으로
    click('#toast-undo')
    wait(lambda: titles() == ['좋니 (라이브)'] and len(js("return document.querySelectorAll('#edit-rows .cutrow')")) == 1)
    assert txt('ai-text') == 'AI 제안 · 뺄 구간 2곳 (0:15) · 새 곡 경계 1곳', txt('ai-text')
    click('#ai-go'); wait(lambda: vis('sheet-wrap'))
    assert '1번 좋니 (라이브) ↻' in txt('sheet-body') and '바꾸기' not in txt('sheet-body') and not js("return document.querySelectorAll('#sheet-body s').length")
    # 그 곡을 ↻ 다시 찾기로 물어 다른 제목이 나오면 바꾸기 (줄 긋기 없이 'AI 후보 … 지금 제목: …')
    data = karaoke_ai._read(sid); data['wrong'] = {'0': ['오르막길']}; karaoke_ai._write(sid, data)
    click('#sheet-x'); d.refresh()
    wait(lambda: vis('ai-box') and txt('ai-text') == 'AI 제안 · 뺄 구간 2곳 (0:15) · 새 곡 경계 1곳 · 곡 제목 1곡')
    click('#ai-go'); wait(lambda: vis('sheet-wrap'))
    row = js("return document.querySelector('#sheet-body .trow .srow').innerText.replace(/\\s+/g, ' ').trim()")
    assert row == '1번 AI 후보 좋니 · 윤종신 지금 제목: 좋니 (라이브) 들어보기 바꾸기', row
    assert not js("return document.querySelectorAll('#sheet-body s').length")
    assert "바꾸기 제목은 모두 적용에 넣지 않아요" in txt('sheet-body')
    d.save_screenshot(os.path.join(SHOTS, '5-replace.png'))
    # 곡 하나 제목을 다시 찾는 중: 칸·창에 표시 → 끝나면 창도 저절로 새로 (같은 제목을 찾아 바꾸기 제안 없음 → 다른 곡 목록에)
    karaoke_ai._running.add(sid)
    data = karaoke_ai._read(sid); data['asking'] = 0; karaoke_ai._write(sid, data)
    click('#sheet-x'); d.refresh()
    wait(lambda: vis('ai-box') and txt('ai-text') == 'AI가 1번 곡 제목을 다시 찾는 중…')
    click('#ai-go'); wait(lambda: vis('sheet-wrap'))
    assert '↻ 찾는 중…' in txt('sheet-body')
    data = karaoke_ai._read(sid); data.pop('asking')
    data['titles']['0'] = {'lyrics': '', 'candidates': [{'title': '좋니 (라이브)', 'artist': '윤종신', 'sure': 'high'}]}
    karaoke_ai._write(sid, data); karaoke_ai._running.discard(sid)
    wait(lambda: '1번 좋니 (라이브) ↻' in txt('sheet-body'), 15)
    assert '찾는 중' not in txt('sheet-body') and not js("return document.querySelectorAll('#sheet-body .trow').length")
    d.save_screenshot(os.path.join(SHOTS, '6-retitle.png'))
    print('AI 정리 화면 통과')
finally:
    d.quit()
    srv.shutdown()
