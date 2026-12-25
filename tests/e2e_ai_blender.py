import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
from common import shot_dir
import socket, tempfile, threading, time
with socket.socket() as s, socket.socket() as t:
    s.bind(('127.0.0.1', 0)); t.bind(('127.0.0.1', 0))
    port, pc_port = s.getsockname()[1], t.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', DDNS_URL='')
import localai, localai_blender, storage, web_server

from fake_pc import FakePC, KEY, agent
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

# 로컬 AI 화면의 블렌더 맡기기: 전원 칸의 스위치, 고친 것끼리 묶은 작품 카드, 실행한 코드, 실패·취소, 받기. PC는 가짜 (fake_pc.py)
storage.init_db()
localai.WAKE_EVERY, localai.STATUS_CACHE = 0.05, 0
pc = FakePC(pc_port)
# 모습마다 색이 다른 그림: 진짜 결과(output/blender_link)가 있으면 그것으로 찍어 눈으로 봄
HEROES = [os.path.join(common.ROOT, 'output', 'blender_link', 'mock', f'hero{i}.jpg') for i in (1, 2, 3)]
usual = pc._make_blender


def with_pictures(job, engines, spec):
    usual(job, engines, spec)
    if spec.get('script') and os.path.isfile(HEROES[0]):
        n = int(spec['script'].rsplit('#', 1)[-1]) if '#' in spec['script'] else 1
        with open(HEROES[n - 1], 'rb') as f, open(os.path.join(job.dir, 'hero.jpg'), 'wb') as out:
            out.write(f.read())


agent.make_blender = with_pictures
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
SHOTS = shot_dir('ai_blender')
o = Options()
for a in ['--headless=new', '--window-size=1280,1100', '--force-device-scale-factor=1']:
    o.add_argument(a)
o.set_capability('goog:loggingPrefs', {'browser': 'ALL'})
d = Chrome(options=o)
js = d.execute_script


def until(script, seconds=20):
    end = time.time() + seconds
    while True:
        got = js('return ' + script)
        if got:
            return got
        assert time.time() < end, (script, js("return document.body.innerText.slice(0, 1200)"))
        time.sleep(.05)


def shot(name):
    d.save_screenshot(os.path.join(SHOTS, name + '.png'))


def made(got):
    m = localai.wait(ME, got['message_id'], 30)
    assert m['state'] != 'waiting', m
    return m['id']


SCRIPT = 'import bpy\n\n# 다리 넷을 <8cm> 늘리고\nfor o in bpy.data.objects:\n    if o.name.startswith("leg"):\n        o.scale.z *= 0.50 / 0.42\n'
switch = lambda: js("const b=document.getElementById('ai-blender'); return b.hidden ? null : [b.querySelector('small').textContent, b.querySelector('[role=switch]').getAttribute('aria-checked')]")
card = lambda: js("""const c=document.querySelector('.work'); return [c.querySelector('.work-top').innerText.replace(/\\s+/g, ' '), [...c.querySelectorAll('.work-step')].map(b => [b.innerText.trim(), b.getAttribute('aria-pressed')]),
    c.querySelector('.work-big')?.querySelector('img')?.getAttribute('src'), [...c.querySelectorAll('.msg-acts button')].map(b => b.textContent)]""")
click = lambda what: js("const el=document.querySelector(arguments[0]); el.focus(); el.click()", what)
neat = lambda: js("return document.documentElement.scrollWidth <= innerWidth && [...document.querySelectorAll('.work, #ai-blender')].every(c => { const r=c.getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth; })")
try:
    common.admin_device(d, BASE)
    with storage._db() as conn:
        ME = conn.execute("SELECT id FROM ledger_users WHERE is_admin = 1").fetchone()['id']
    # ---- 스위치: 짝짓기 전에는 없고, 처음에는 꺼져 있음
    d.get(BASE + '/ai/')
    until("document.getElementById('ai-summary').textContent.includes('연결하지 않았어요')")
    assert switch() is None
    localai.pair({'host': '127.0.0.1', 'port': pc_port, 'mac': 'aabbcc001122', 'key': KEY})
    pc.on()
    d.refresh()
    until("!document.getElementById('ai-blender').hidden")
    assert switch() == ['Claude가 블렌더로 만들고 고쳐요. 개인 파일과 인터넷은 막아 둬요', 'false'] and not localai.blender_on()
    click('#ai-blender [role=switch]')
    until("document.querySelector('#ai-blender [role=switch]').getAttribute('aria-checked') === 'true'")
    assert localai.blender_on() and until("document.activeElement.getAttribute('role') === 'switch'")
    pc.blender = False                                 # Blender가 없는 PC: 까닭이 보임
    js("return loadStatus()")
    until("document.querySelector('#ai-blender small').textContent.includes('깔려 있지 않아요')")
    pc.blender = True

    # ---- 작품 카드: 세 번 고친 것이 한 카드에. 맡긴 말은 따로 보이지 않음
    localai.ask(ME, 'chat', '먼저 한 말', source='claude', alone=True)
    one = made(localai_blender.make(ME, SCRIPT + '#1', '나무 의자'))
    d.get(BASE + '/ai/#m%d' % one); d.refresh()
    until("document.querySelector('.work-big img')?.naturalWidth > 0")
    top, steps, big, acts = card()
    assert top == '나무 의자 방금' and not steps and f'/{one}/hero.jpg' in big and acts == ['돌려 보기', '받기', '실행한 코드'], card()
    assert js("return [...document.querySelectorAll('.msg.is-user')].map(m => m.textContent)") == ['먼저 한 말']
    shot('1_first')
    two = made(localai_blender.make(ME, SCRIPT + '#2', '다리 8cm 늘림', one))
    shot_of = made(localai_blender.picture(ME, two, 'left'))
    made(localai_blender.make(ME, '틀림', '방석 얹기', two))
    three = made(localai_blender.make(ME, SCRIPT + '#3', '호두나무색, 방석', two))
    d.get(BASE + '/ai/#m%d' % three); d.refresh()
    until("document.querySelectorAll('.work-step').length === 3 && [...document.querySelectorAll('.work img')].every(i => i.naturalWidth)")
    top, steps, big, acts = card()
    assert top == '나무 의자 세 번째 모습 · 방금' and steps == [['처음 만듦', 'false'], ['다리 8cm 늘림', 'false'], ['호두나무색, 방석', 'true']] and f'/{three}/hero.jpg' in big, card()
    assert js("return document.querySelectorAll('.work').length") == 1 and not js("return document.querySelector('.work .msg-error')")
    # 뽑은 그림은 보통 그림처럼, 작품은 가장 새로 고친 자리(맨 아래)에
    assert js("return [...document.querySelectorAll('#talk > .msg')].map(m => m.id)")[-3:] == [f'm{shot_of - 1}', f'm{shot_of}', f'm{three}']
    assert neat()
    shot('2_three')
    # 앞 모습을 누르면 그때 모습으로: 큰 그림·받기·코드·돌려 보기가 모두 그것
    click(f'[data-step="{one}"]')
    top, steps, big, acts = card()
    assert top == '나무 의자 첫 번째 모습 · 방금' and steps[0][1] == 'true' and f'/{one}/hero.jpg' in big and js("return document.activeElement.dataset.step") == str(one)
    click('.work [data-save]')
    rows = js("return [...document.querySelectorAll('.work .model-saves a')].map(a => [a.getAttribute('href'), a.querySelector('b').textContent, a.querySelector('small').textContent])")
    assert [r[0].rsplit('/', 1)[1] for r in rows] == ['model.glb', 'model.blend', 'model.stl', 'out1-turn.gif'] and all(f'/{one}/' in r[0] for r in rows) and rows[2][2] == '3D 프린트 · 실제 크기' and rows[3][1] == 'turn.gif', rows
    shot('3_older')
    click('.work [data-code]')
    until("document.getElementById('code').open")
    assert js("return document.querySelector('#code-body .code').textContent") == SCRIPT + '#1' and '‘처음 만듦’ 때' in js("return document.querySelector('#code-body p').textContent") and '22초 걸렸어요' in js("return document.querySelector('#code-body p').textContent")
    assert js("return [...document.querySelectorAll('#code-run option')].map(o => o.textContent)") == ['처음 만듦', '다리 8cm 늘림', '방석 얹기 (실패)', '호두나무색, 방석']
    shot('4_code')
    js("const s=document.getElementById('code-run'); s.selectedIndex=2; s.dispatchEvent(new Event('change', { bubbles: true }))")
    until("document.querySelector('#code-body .code').textContent === '틀림'")
    assert '코드에 오류' in js("return document.querySelector('#code-body .msg-error').textContent") and 'NameError' in js("return document.getElementById('code-body').innerText")
    shot('5_code_failed')
    click('#code-close')
    # 돌려 보기 창
    click('.work .work-big')
    until("document.getElementById('model').open && document.querySelector('#model-stage canvas')")
    assert f'/{one}/' in js("return document.querySelector('#model-saves a').getAttribute('href')")
    until("document.getElementById('model-tip').textContent.includes('돌리고')")
    shot('6_turn')
    click('#model-close')
    # Claude가 준 주소로 열면 그 모습
    d.get(BASE + '/ai/#m%d' % two); d.refresh()
    until(f"document.querySelector('[data-step=\"{two}\"]')?.getAttribute('aria-pressed') === 'true'")

    # ---- 하는 중 → 취소, 실패: 앞의 모습은 그대로
    d.get(BASE + '/ai/#m%d' % three); d.refresh()
    until("document.querySelectorAll('.work-step').length === 3")
    pc.hold.clear()
    four = localai_blender.make(ME, SCRIPT + '#1', '등받이 둥글게', three)
    js("return openThread(current.id)")
    until("document.querySelector('.work .msg-step')?.innerText.includes('등받이 둥글게 · 블렌더로 만드는 중')")
    assert len(card()[1]) == 3
    shot('7_working')
    click('.work [data-cancel]')
    until("document.querySelector('.work-note')?.textContent === '등받이 둥글게 · 취소했어요'")
    pc.hold.set()
    until("true")
    made(localai_blender.make(ME, '틀림', '등받이 둥글게', three))
    js("return openThread(current.id)")
    until("document.querySelector('.work .msg-error')?.textContent.includes('앞의 모습은 그대로 있어요.')")
    assert card()[0] == '나무 의자 세 번째 모습 · 방금' and neat()
    shot('8_failed')
    click('.work [data-code]')                         # 고른 모습이 없으면 마지막에 돌린 것(실패한 것)
    until("document.getElementById('code').open")
    assert js("return document.querySelector('#code-body .code').textContent") == '틀림'
    click('#code-close')
    # 처음부터 실패한 작품: 그림 없이 까닭과 코드만
    made(localai_blender.make(ME, '틀림', '둥근 탁자'))
    js("return openThread(current.id)")
    until("document.querySelectorAll('.work').length === 2")
    assert js("const c=document.querySelectorAll('.work')[1]; return [c.querySelector('b').textContent, !!c.querySelector('.work-big'), [...c.querySelectorAll('button')].map(b => b.textContent)]") == ['둥근 탁자', False, ['실행한 코드']]
    shot('9_first_failed')

    # ---- 휴대폰(밝게·어둡게): 넘치지 않고, 많이 고치면 과정 줄이 옆으로 넘어가며 새 것이 보임
    for i in range(3):
        three = made(localai_blender.make(ME, SCRIPT + f'#{i + 1}', f'{i + 4}번째로 고친 아주 긴 설명이 붙은 모습', three))
    d.execute_cdp_cmd('Emulation.setDeviceMetricsOverride', {'width': 390, 'height': 844, 'deviceScaleFactor': 2, 'mobile': True})
    d.get(BASE + '/ai/'); d.get(BASE + '/ai/#m%d' % three); d.refresh()
    until("document.querySelectorAll('.work-step').length === 6 && [...document.querySelectorAll('.work-big img')].every(i => i.naturalWidth)")
    assert neat() and js("const l=document.querySelector('.work-steps'), r=l.lastElementChild.getBoundingClientRect(); return l.scrollWidth > l.clientWidth && r.right <= innerWidth && l.scrollLeft > 0")
    time.sleep(.3); shot('phone')
    click('.work [data-code]'); until("document.getElementById('code').open")
    assert js("const t=document.querySelector('#code .ai-doc-top'); return [...t.children].every(c => c.getBoundingClientRect().right <= document.getElementById('code').getBoundingClientRect().right)")
    shot('phone_code'); click('#code-close')
    js("window.scrollTo(0, 0)"); time.sleep(.2); shot('phone_top')
    js("localStorage.setItem('theme', 'dark')")
    d.execute_cdp_cmd('Emulation.setEmulatedMedia', {'features': [{'name': 'prefers-color-scheme', 'value': 'dark'}]})
    d.refresh(); until("[...document.querySelectorAll('.work-big img')].some(i => i.naturalWidth)"); time.sleep(.3); shot('phone_dark')
    # 끄기
    click('#ai-blender [role=switch]')
    until("document.querySelector('#ai-blender [role=switch]').getAttribute('aria-checked') === 'false'")
    assert not localai.blender_on()
    errors = [e['message'] for e in d.get_log('browser') if e['level'] == 'SEVERE' and 'favicon' not in e['message']]
    assert not errors, errors
    print('블렌더 맡기기 화면: 스위치·작품 카드·앞 모습·코드·돌려 보기·취소·실패·휴대폰 모두 통과', SHOTS)
finally:
    d.quit()
