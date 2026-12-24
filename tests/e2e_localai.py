import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
from common import shot_dir
import base64, hashlib, json, socket, tempfile, threading, time, urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, quote, urlencode, urlparse
with socket.socket() as s, socket.socket() as t:
    s.bind(('127.0.0.1', 0)); t.bind(('127.0.0.1', 0))
    port, pc_port = s.getsockname()[1], t.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', DDNS_URL='')
import localai, storage, web_server
import fake_pc
from fake_pc import FakePC, KEY, SLEEP
from selenium.webdriver import ActionChains, Chrome
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.keys import Keys

# 로컬 AI: 대시보드 카드(관리자만), /ai/ 화면의 전원·대화·그림·사진·지난 대화, Claude 허락 화면. AI와 PC는 가짜 (fake_pc.py)
storage.init_db()
localai.WAKE_EVERY, localai.STATUS_CACHE = 0.05, 0
pc = FakePC(pc_port)
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
SHOTS = shot_dir('localai')

# Claude Code 흉내: 허락한 뒤 돌아오는 주소
came = []


class Callback(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith('/callback'):
            came.append(parse_qs(urlparse(self.path).query))
        self.send_response(200); self.end_headers(); self.wfile.write(b'done')

    def log_message(self, *a):
        pass


back = HTTPServer(('127.0.0.1', 0), Callback)
threading.Thread(target=back.serve_forever, daemon=True).start()

o = Options()
for a in ['--headless=new', '--window-size=1280,900', '--force-device-scale-factor=1']:
    o.add_argument(a)
o.set_capability('goog:loggingPrefs', {'browser': 'ALL'})
d = Chrome(options=o)
js = d.execute_script


def until(script, seconds=10):
    end = time.time() + seconds
    while True:
        got = js('return ' + script)
        if got:
            return got
        assert time.time() < end, (script, js("return document.body.innerText.slice(0, 900)"))
        time.sleep(.1)


def shot(name):
    d.save_screenshot(os.path.join(SHOTS, name + '.png'))


def say(text):
    js("const t=document.getElementById('text'); t.value=arguments[0]; t.dispatchEvent(new Event('input')); document.getElementById('form').requestSubmit()", text)


try:
    # ---- 관리자가 아닌 사람: 카드도 메뉴도 없고, 주소로 들어가도 막힘
    common.member_login(d, BASE, 'member1', ['board', 'stats'])
    d.get(BASE + '/'); time.sleep(1.5)
    assert js("return document.getElementById('card-ai').hidden && !document.querySelector('.site-nav [data-nav=ai]:not([hidden])')")
    d.get(BASE + '/ai/')
    assert not js("return !!document.getElementById('talk')")

    # ---- 관리자: 짝짓기 전 카드, 짝지은 뒤 꺼진 PC
    common.admin_device(d, BASE)
    d.get(BASE + '/')
    until("!document.getElementById('card-ai').hidden && document.getElementById('ai-body').textContent.includes('관리 프로그램')")
    localai.pair({'host': '127.0.0.1', 'port': pc_port, 'mac': 'aabbcc001122', 'key': KEY})
    d.refresh()
    until("document.getElementById('ai-sub').textContent === 'PC 꺼짐'")
    assert js("return [...document.querySelectorAll('#ai-body [data-ai-act]')].map(b => b.dataset.aiAct)") == ['ai_on', 'pc_on']
    assert js("return document.querySelector('.site-nav [data-nav=ai]').getAttribute('href')") == '/ai/'
    # 카드에서 켜기 → 켜는 중 → 켜짐
    localai.send_wake = lambda: None
    js("document.querySelector('#ai-body [data-ai-act=ai_on]').click()")
    until("document.getElementById('ai-sub').textContent === 'PC 켜는 중'")
    localai.send_wake = pc.on
    until("document.getElementById('ai-sub').textContent.startsWith('PC 켜짐 · AI 켜짐')", 15)
    js("document.getElementById('card-ai').scrollIntoView({block: 'center'})"); time.sleep(.3)
    shot('card')
    # 외출 모드 줄: 켜면 시간 목록이 나오고 글이 바뀜. 다시 확인하는 동안 목록과 고른 자리가 그대로 남음
    away = lambda: js("const b=document.getElementById('ai-away'); return [b.querySelector('small').textContent, b.querySelector('[role=switch]').getAttribute('aria-checked'), b.querySelector('select')?.value ?? null]")
    assert away() == ['안 쓰면 PC를 재우고, AI를 맡기면 깨워요', 'false', None]
    js("const b=document.querySelector('#ai-away [role=switch]'); b.focus(); b.click()")
    until("document.querySelector('#ai-away select')")
    assert away() == ['PC와 AI를 안 쓰면 5분 뒤에 재워요', 'true', '5'] and SLEEP['seconds'] == 300
    assert js("return [document.activeElement.getAttribute('role'), document.getElementById('ai-sub').textContent]") == ['switch', 'PC 켜짐 · AI 켜짐']
    js("window.kept = document.querySelector('#ai-away select'); kept.focus(); return loadAi()"); time.sleep(.5)
    assert js("return kept.isConnected && document.activeElement === kept")
    js("kept.value = '10'; kept.dispatchEvent(new Event('change', { bubbles: true }))")
    until("document.querySelector('#ai-away small').textContent.includes('10분')")
    assert SLEEP['seconds'] == 600 and away()[2] == '10'
    js("document.activeElement.blur()"); shot('card-away')
    js("document.querySelector('#ai-away [role=switch]').click()")
    until("document.querySelector('#ai-away [role=switch]').getAttribute('aria-checked') === 'false'")
    assert SLEEP['seconds'] == 3600
    with pc.old():                                                      # 예전 관리 프로그램: 까닭을 알리고 꺼진 채로
        js("document.querySelector('#ai-away [role=switch]').click()")
        assert '예전 것이라 외출 모드를' in until("document.getElementById('ai-err').textContent")
        assert away()[1] == 'false' and SLEEP['seconds'] == 3600
        assert js("return document.querySelectorAll('#ai-body [data-ai-act]').length") == 3
        shot('card-away-old')
    # 절전: 쓰는 사람이 있으면 알려 주고, 취소하면 그대로
    pc.user_active = True
    d.refresh()
    until("document.querySelector('#ai-body [data-ai-act=sleep]')")
    js("window.asked=[]; window.confirm = t => { asked.push(t); return false; }; document.querySelector('#ai-body [data-ai-act=sleep]').click()")
    assert '열려 있어요' in until("asked[0]") and not pc.powers
    pc.user_active = False

    # ---- /ai/ 화면
    d.get(BASE + '/ai')
    assert d.current_url == BASE + '/ai/'
    until("document.getElementById('ai-summary').textContent.includes('AI 켜짐')")
    assert js("return document.querySelector('.site-nav [aria-current=page]').dataset.nav") == 'ai'
    shot('empty')
    # 외출 모드: 같은 줄이 여기에도. 자는 동안에는 '절전'이고 그때도 바꿀 수 있음. 좁은 화면과 어두운 화면에서도 넘치지 않음
    neat = "const b=document.getElementById('ai-away'), p=b.parentElement.getBoundingClientRect(); return document.documentElement.scrollWidth <= innerWidth && [...b.children].every(c => { const r=c.getBoundingClientRect(); return r.left >= p.left && r.right <= p.right && c.scrollWidth <= c.clientWidth + 1; }) && b.querySelector('small').offsetHeight < 40"
    panel = lambda name: d.find_element('css selector', '.ai-panel').screenshot(os.path.join(SHOTS, name + '.png'))
    panel('away-off')
    js("document.querySelector('#ai-away [role=switch]').click()")
    until("document.querySelector('#ai-away select')")
    assert away() == ['PC와 AI를 안 쓰면 10분 뒤에 재워요', 'true', '10']
    js("const s=document.querySelector('#ai-away select'); s.value='5'; s.dispatchEvent(new Event('change', { bubbles: true }))")
    until("document.querySelector('#ai-away small').textContent.includes('5분')")
    js("window.kept = document.querySelector('#ai-away select'); return loadStatus()"); time.sleep(.5)
    assert js("return kept.isConnected") and SLEEP['seconds'] == 300
    panel('away-on')
    pc.off()
    js("return loadStatus()")
    until("document.getElementById('ai-summary').textContent === 'PC 절전'")
    assert away() == ['자는 중이에요. AI를 맡기면 저절로 깨어나요', 'true', '5']
    panel('away-asleep')
    for wide in (360, 390):
        d.set_window_size(wide, 780); time.sleep(.3)
        assert js(neat), wide
    d.set_window_size(360, 780); d.execute_cdp_cmd('Emulation.setDeviceMetricsOverride', {'width': 360, 'height': 780, 'deviceScaleFactor': 2, 'mobile': True}); time.sleep(.3)
    assert js(neat) and js("return innerWidth") == 360
    shot('phone-away')
    js("localStorage.setItem('theme', 'dark')"); d.refresh()
    until("document.querySelector('#ai-away select')")
    pc.on(); js("return loadStatus()")
    until("document.getElementById('ai-summary').textContent.includes('PC 켜짐')")
    assert js(neat) and js("return document.documentElement.classList.contains('theme-dark')")
    shot('phone-away-dark')
    d.get(BASE + '/')
    until("document.querySelector('#ai-away select')")
    js("document.getElementById('card-ai').scrollIntoView({block: 'center'})"); time.sleep(.4)
    assert js("const b=document.getElementById('ai-away'), p=document.getElementById('card-ai').getBoundingClientRect(); return document.documentElement.scrollWidth <= innerWidth && [...b.children].every(c => c.getBoundingClientRect().right <= p.right - 10)")
    shot('phone-card-away-dark')
    js("localStorage.setItem('theme', 'light')")
    d.execute_cdp_cmd('Emulation.clearDeviceMetricsOverride', {}); d.set_window_size(1280, 900)
    d.get(BASE + '/ai/')
    until("document.querySelector('#ai-away select')")
    with pc.old():
        js("return loadStatus()")
        until("document.querySelector('#ai-away small').textContent.includes('예전 것이라')")
        panel('away-old')
        js("document.querySelector('#ai-away [role=switch]').click()")
        until("document.querySelector('#ai-away [role=switch]').getAttribute('aria-checked') === 'false'")
        js("document.querySelector('#ai-away [role=switch]').click()")
        assert '예전 것이라 외출 모드를' in until("document.getElementById('error').textContent")
        assert away()[1] == 'false'
    localai.set_away(False)
    js("return loadStatus()")
    until("document.querySelector('#ai-away [role=switch]').getAttribute('aria-checked') === 'false' && document.getElementById('ai-summary').textContent.includes('AI 켜짐')")
    assert SLEEP['seconds'] == 3600
    say('안녕 <b>하세요</b>')
    until("document.querySelector('.msg.is-assistant .msg-text')?.textContent === '받은 말: 안녕 <b>하세요</b>'")
    assert not js("return !!document.querySelector('.msg.is-user b')")      # 태그는 글자로
    say('눈 오는 마을 그려 줘')
    until("document.querySelector('.msg-made img')?.naturalWidth > 0")
    assert js("return document.querySelectorAll('.msg').length") == 4
    # 이 그림 고치기 → 사진이 붙고 '그림'으로
    js("document.querySelector('[data-reuse=image]').click()")
    until("document.querySelectorAll('.ai-photo').length === 1")
    assert js("return document.querySelector('[data-mode=image]').getAttribute('aria-pressed')") == 'true'
    assert js("return document.getElementById('text').placeholder").startswith('사진을 어떻게')
    pc.hold.clear()
    say('밤으로 바꿔 줘')
    until("document.querySelector('.msg-step')?.textContent.includes('그리는 중')")
    shot('working')
    pc.hold.set()
    until("document.querySelectorAll('.msg-made').length === 2 && !document.querySelector('[data-cancel]')")
    assert pc.specs[-1]['kind'] == 'edit' and js("return document.querySelectorAll('.ai-photo').length") == 0
    # 영상, 취소, 실패
    js("document.querySelector('[data-mode=video]').click()")
    pc.hold.clear()
    say('눈이 내림')
    until("document.querySelector('[data-cancel]')")
    js("document.querySelector('[data-cancel]').click()")
    until("[...document.querySelectorAll('.msg')].at(-1).textContent.includes('취소했어요')")
    pc.hold.set()
    say('실패')
    until("document.querySelector('.msg-error')?.textContent.includes('오류')")
    say('눈이 내림')
    until("document.querySelector('.msg-made video')")
    # 소리: 사진 칸 대신 종류·길이. 노래는 가사를 맡기거나 직접, 연주곡은 가사 없이, 효과음은 짧은 길이
    js("document.querySelector('[data-mode=sound]').click()")
    assert js("return document.getElementById('attach').hidden && document.getElementById('shape-box').hidden && !document.getElementById('sound-box').hidden")
    say('눈 노래')
    until("document.querySelector('.msg-made audio')")
    assert (pc.specs[-1]['kind'], pc.specs[-1]['lyrics'], pc.specs[-1]['seconds']) == ('music', None, 60)
    assert '눈이 와요' in js("return document.querySelector('.msg-words').textContent")
    js("document.getElementById('words-btn').click()")
    say('신나게')
    assert '가사를 적어' in until("document.getElementById('error').textContent")
    js("document.getElementById('words').value = '라라라'")
    say('신나게')
    until("document.querySelectorAll('.msg-made audio').length === 2")
    assert pc.specs[-1]['lyrics'] == '라라라' and js("return document.getElementById('words').value") == ''
    js("document.querySelector('[data-sound=tune]').click()")
    say('피아노')
    until("document.querySelectorAll('.msg-made audio').length === 3")
    assert pc.specs[-1]['lyrics'] == '' and js("return document.getElementById('words').hidden")
    js("document.querySelector('[data-sound=sfx]').click(); document.getElementById('seconds').value = '5'")
    say('빗소리')
    until("document.querySelectorAll('.msg-made audio').length === 4")
    assert (pc.specs[-1]['kind'], pc.specs[-1]['seconds']) == ('sfx', 5)
    shot('sound')
    # 3D: 말로 만들면 네 방향 그림이 먼저 보이고, 누르면 창에서 돌려 봄 (무늬까지 진짜로 그려지는지 화면의 색으로 확인)
    js("document.querySelector('[data-mode=model]').click()")
    assert js("return !document.getElementById('detail-box').hidden && document.getElementById('shape-box').hidden && document.getElementById('sound-box').hidden && !document.getElementById('attach').hidden")
    say(' ')
    assert '사진을 붙여' in until("document.getElementById('error').textContent")
    say('거북이 탐험가')
    until("document.querySelector('.model-views img')?.naturalWidth > 0 && document.querySelector('.model-from img')?.naturalWidth > 0")
    assert (pc.specs[-1]['kind'], pc.specs[-1]['detail'], pc.specs[-1]['images'], pc.specs[-1]['prompt'], pc.specs[-1]['upright']) == ('model', 'fine', [], '거북이 탐험가', True)
    assert '11° 기울어진 것을 바로 세움' in js("return document.querySelector('.model-from').textContent")
    assert js("return [...document.querySelectorAll('.model-views i')].map(i => i.textContent)") == ['앞', '왼쪽', '뒤', '오른쪽']
    # 받기를 누르면 파일마다 쓰는 곳과 크기가 나오고, 다시 누르면 접힘
    assert js("return document.querySelector('.msg .model-saves').offsetHeight") == 0
    js("document.querySelector('.msg [data-save]').click()")
    assert js("return [...document.querySelectorAll('.msg .model-saves a')].map(a => [a.getAttribute('href').split('/').at(-1), a.download.split('.').at(-1), a.querySelector('em').textContent, a.offsetHeight >= 44].join(' '))") == [
        'model.glb glb 8.6MB true', 'model.blend blend 9.9MB true', 'model.stl stl 32.6MB true']
    assert js("return document.querySelector('.msg [data-save]').getAttribute('aria-expanded')") == 'true'
    assert js("return fetch(document.querySelector('.msg .model-saves a[href$=blend]').href).then(r => r.text())") == 'BLENDER'
    seen = "const r=[...document.querySelectorAll('.msg .model-saves')].find(b => b.offsetHeight).getBoundingClientRect(); return r.top > 0 && r.bottom <= document.getElementById('form').getBoundingClientRect().top"
    assert js(seen)
    shot('model-saves')
    js("document.querySelector('.msg [data-save]').click()")
    assert js("return document.querySelector('.msg .model-saves').offsetHeight") == 0
    assert js("const at=[...document.querySelectorAll('.model-views i')].map(i => [i.offsetLeft > 0, i.offsetTop > 0].join()); return at.join(' ')") == 'false,false true,false false,true true,true'
    js("document.querySelector('.model-views').click()")
    until("document.getElementById('model').open && document.querySelector('#model-stage canvas') && !document.querySelector('[data-look=shape]').disabled", 20)
    assert '약 6만 면 · GLB 8.6MB' in js("return document.getElementById('model-info').textContent") and '돌리고' in js("return document.getElementById('model-tip').textContent")
    stage = d.find_element('id', 'model-stage')
    front = stage.screenshot_as_base64
    ActionChains(d).move_to_element(stage).click_and_hold().move_by_offset(160, 0).release().perform(); time.sleep(.3)
    turned = stage.screenshot_as_base64
    assert turned != front and js("return document.getElementById('model-tip').textContent") == ''
    js("document.querySelector('[data-look=shape]').click()"); time.sleep(.2)
    assert stage.screenshot_as_base64 != turned
    js("document.querySelector('#model-acts [data-save]').click()")
    assert js("const r=document.querySelector('#model-saves .model-saves').getBoundingClientRect(); return r.height > 100 && r.bottom <= innerHeight && document.querySelector('.msg .model-saves').hidden")
    shot('model-open')
    js("document.getElementById('model-close').click()")
    until("!document.getElementById('model').open && !document.querySelector('#model-stage canvas')")
    # 다시 열기, Esc로 닫기, 창에서 다시 만들기: 같은 그림으로 새 작업
    js("document.querySelector('[data-turn]').click()")
    until("document.querySelector('#model-stage canvas')")
    d.switch_to.active_element.send_keys(Keys.ESCAPE)
    until("!document.getElementById('model').open && !document.querySelector('#model-stage canvas')")
    js("document.querySelector('[data-turn]').click()")
    until("document.querySelector('#model-stage canvas')")
    js("document.querySelector('#model-acts [data-again]').click()")
    until("document.querySelectorAll('.model-views').length === 2 && !document.querySelector('[data-cancel]')")
    assert not js("return document.getElementById('model').open") and base64.b64decode(pc.specs[-1]['images'][0]) == fake_pc.JPG and pc.specs[-1]['prompt'] == '' and pc.specs[-1]['upright']
    # 전에 만든 그림에서: 적던 글은 남겨 두고 사진만 보냄. 사진은 한 장만
    js("const t=document.getElementById('text'); t.value='적던 글'; document.querySelector('[data-reuse=model]').click()")
    until("document.querySelectorAll('.ai-photo').length === 1 && !document.getElementById('text-note').hidden && document.getElementById('text').hidden")
    assert js("return document.activeElement.id") == 'send'
    js("document.querySelector('[data-detail=fast]').click(); document.getElementById('upright').click()")
    shot('model-photo')
    js("document.getElementById('form').requestSubmit()")
    until("document.querySelectorAll('.model-views').length === 3 && !document.querySelector('[data-cancel]')")
    assert (pc.specs[-1]['detail'], pc.specs[-1]['prompt'], len(pc.specs[-1]['images']), pc.specs[-1]['upright']) == ('fast', '', 1, False)
    assert js("return [...document.querySelectorAll('.model-from')].at(-1).textContent") == '이 그림으로 만듦'
    assert js("return !document.getElementById('text').hidden && document.getElementById('text').value") == '적던 글'
    js("document.getElementById('text').value = ''")
    # 색 다시 칠하기: 처음에는 꺼져 있고, 켜면 적힌 시간이 늘어남. 칠한 것을 다시 만들면 체크를 껐어도 칠함
    assert 'repaint' not in pc.specs[-1] and not js("return document.getElementById('repaint').checked")
    assert js("const b=document.getElementById('detail-box'); return b.offsetHeight < 60 && b.scrollWidth <= b.clientWidth")
    times = "return [...document.querySelectorAll('[data-detail]')].map(b => b.textContent)"
    assert js(times) == ['세밀하게 · 3분', '빠르게 · 2분']
    js("document.getElementById('repaint').click()")
    assert js(times) == ['세밀하게 · 5분', '빠르게 · 4분']
    shot('model-repaint')
    say('칠한 드워프')
    until("document.querySelectorAll('.model-views').length === 4 && !document.querySelector('[data-cancel]')")
    assert pc.specs[-1]['repaint'] is True and js("return [...document.querySelectorAll('.model-from')].at(-1).textContent") == '이 그림으로 만듦 · 색을 다시 칠함'
    js("document.getElementById('repaint').click(); [...document.querySelectorAll('.msg [data-again]')].at(-1).click()")
    until("document.querySelectorAll('.model-views').length === 5 && !document.querySelector('[data-cancel]')")
    assert pc.specs[-1]['repaint'] is True and js(times) == ['세밀하게 · 3분', '빠르게 · 2분']
    # 3D 부품 나누기: 켜면 먼저 찾은 부품을 보여 주고, 고른 것만 따로 만듦. 고르지 않은 것은 몸에
    idle = "!document.querySelector('[data-cancel]')"
    assert not js("return document.getElementById('split').checked") and js("return document.querySelector('[data-detail=fast] span').offsetWidth > 0")
    js("document.getElementById('split').click()")
    assert js("return document.querySelector('[data-detail=fast] span').offsetWidth === 0 && document.querySelector('[data-detail=fast]').textContent.startsWith('빠르게')")
    say('배낭 멘 드워프')
    until("document.querySelectorAll('.part-pick img').length === 2 && [...document.querySelectorAll('.part-pick img')].every(i => i.naturalWidth > 0)")
    assert (pc.specs[-1]['kind'], pc.specs[-1]['detail'], pc.specs[-1]['upright']) == ('parts', 'fast', False)
    assert js("return [...document.querySelectorAll('.part-row span')].map(s => s.textContent)") == ['배낭등', '등불허리 왼쪽'] and js("return document.querySelectorAll('.part-row input:checked').length") == 2
    both = int(js("return document.querySelector('[data-minutes]').textContent"))
    js("document.querySelector('[data-part=\"1\"]').click()")
    assert int(js("return document.querySelector('[data-minutes]').textContent")) < both
    time.sleep(.2); shot('parts-pick')
    js("document.querySelector('[data-part=\"2\"]').click(); document.querySelector('[data-build]').click()")
    until("document.getElementById('error')?.textContent.includes('하나는 골라') || document.body.innerText.includes('하나는 골라 주세요')")
    pc.hold.clear()
    js("document.querySelector('[data-part=\"2\"]').click(); document.querySelector('[data-build]').click()")
    until("[...document.querySelectorAll('.msg-step')].some(s => s.textContent.includes('몸 (2개 중 1번째)'))")
    pc.hold.set()
    until("document.querySelectorAll('.part-strip img').length === 2 && " + idle)
    assert [p['name'] for p in pc.specs[-1]['parts']] == ['등불'] and [p['name'] for p in pc.specs[-1]['kept']] == ['배낭']
    assert js("return [...document.querySelectorAll('.part-strip figcaption')].map(f => f.textContent)") == ['몸', '등불']
    last = "[...document.querySelectorAll('.msg')].at(-1)"
    js(f"{last}.querySelector('[data-save]').click()")
    assert js(f"return [...{last}.querySelectorAll('.model-saves a')].map(a => a.getAttribute('href').split('/').at(-1) + ' ' + (a.offsetHeight >= 44))") == ['model.glb true', 'model.blend true', 'model.stl true', 'parts.zip true']
    time.sleep(.2); shot('parts-done')
    js(f"{last}.querySelector('[data-again]').click()")                 # 다시 만들기: 같은 부품으로
    until("document.querySelectorAll('.part-strip').length === 2 && " + idle)
    assert [p['name'] for p in pc.specs[-1]['parts']] == ['등불'] and pc.specs[-1]['kind'] == 'model'
    # 다시 그리기: 고칠 말은 Enter로도. 새 카드가 아래에 생김. 나누지 않기는 전처럼 한 덩어리로
    d.find_element('css selector', '[data-change]').send_keys('배낭은 갈색으로', Keys.ENTER)
    until("document.querySelectorAll('.part-pick').length === 2 && " + idle)
    assert pc.specs[-1]['said'] == '배낭은 갈색으로' and '큰 배낭' in js(f"return {last}.textContent")
    js(f"{last}.querySelector('[data-whole]').click()")
    until(f"{last}.querySelector('.model-views') && " + idle)
    assert pc.specs[-1]['kind'] == 'model' and 'parts' not in pc.specs[-1] and pc.specs[-1]['detail'] == 'fast' and js("return document.querySelectorAll('.part-strip').length") == 2
    say('돌멩이')
    until("document.querySelectorAll('.part-pick').length === 3 && " + idle)
    assert '찾지 못했어요' in js(f"return {last}.textContent") and not js(f"return {last}.querySelector('[data-build]')") and js(f"return {last}.querySelector('[data-whole]').textContent") == '나누지 않고 만들기'
    js("document.getElementById('split').click(); document.querySelector('[data-mode=sound]').click()")
    # 도트: 아이템 네 장 → 하나를 누르면 창에서 크기를 바꿔 보고 받기
    js("document.querySelector('[data-mode=dots]').click()")
    assert js("return !document.getElementById('dots-box').hidden && document.getElementById('sound-box').hidden && document.getElementById('shape-box').hidden && !document.getElementById('attach').hidden")
    assert js("return document.getElementById('text').placeholder") == '어떤 아이템을 만들까요?'
    say('뿔 달린 <b>투구</b>')
    until("[...document.querySelectorAll('.dot-picks img')].filter(i => i.naturalWidth === 48 && i.width === 144).length === 4")
    assert (pc.specs[-1]['kind'], pc.specs[-1]['what'], pc.specs[-1]['images']) == ('dots', 'item', [])
    shot('dots-picks')
    js("document.querySelector('[data-dot=\"2\"]').click()")
    until("document.getElementById('dots').open && document.querySelector('#dots-stage .dot').naturalWidth === 48")
    assert js("return document.getElementById('dots-name').textContent") == '뿔 달린 <b>투구</b>' and not js("return !!document.querySelector('#dots [data-look]')")
    whole = "const i=document.querySelector('#dots-stage .dot'), s=document.getElementById('dots-stage'); return i.width % i.naturalWidth === 0 && i.width > 150 && i.width <= Math.min(s.clientWidth, s.clientHeight)"
    assert js(whole) and '48×48 · 색 21가지' in js("return document.getElementById('dots-end').textContent")
    js("document.querySelector('[data-size=\"64\"]').focus(); document.querySelector('[data-size=\"64\"]').click()")
    until("document.querySelector('#dots-stage .dot').naturalWidth === 64")
    assert js(whole) and '색 31가지' in js("return document.getElementById('dots-end').textContent") and js("return document.activeElement.dataset.size") == '64'
    js("document.querySelector('#dots [data-pick=\"4\"]').click()")
    assert js("const a=document.querySelector('#dots-end a[download]'); return [a.getAttribute('href').split('/').at(-1), a.download.split('-').slice(2).join('-')]") == ['dot4_64.png', '4-64.png']
    assert js("return fetch(document.querySelector('#dots-end a[download]').href).then(r => r.blob()).then(createImageBitmap).then(b => [b.width, b.height])") == [64, 64]
    shot('dots-open')
    count = len(pc.specs)
    js("document.querySelector('#dots [data-more]').click()")
    until("!document.getElementById('dots').open && document.querySelectorAll('.dot-picks').length === 2 && !document.querySelector('[data-cancel]')")
    assert len(pc.specs) == count + 1 and pc.specs[-1]['prompt'] == '뿔 달린 <b>투구</b>' and pc.specs[-1]['what'] == 'item'
    # 사진 한 장으로 캐릭터: 글이 없어도 됨. 네 장 더도 그 사진으로
    js("document.querySelector('[data-what=hero]').click(); document.querySelector('[data-reuse=image]').click()")
    until("document.querySelectorAll('.ai-photo').length === 1")
    js("document.querySelector('[data-mode=dots]').click()")
    assert js("return document.getElementById('text').placeholder").startswith('덧붙일 말')
    say('')
    until("document.querySelectorAll('.dot-picks').length === 3 && !document.querySelector('[data-cancel]')")
    assert (pc.specs[-1]['what'], pc.specs[-1]['prompt'], len(pc.specs[-1]['images'])) == ('hero', '', 1)
    sent = pc.specs[-1]['images']
    js("[...document.querySelectorAll('.msg [data-more]')].at(-1).click()")
    until("document.querySelectorAll('.dot-picks').length === 4 && !document.querySelector('[data-cancel]')")
    assert pc.specs[-1]['images'] == sent and pc.specs[-1]['what'] == 'hero'
    # 걷기: 창에서 만들고, 만드는 동안 진행과 취소, 다 되면 창에서 바로 걸음
    js("[...document.querySelectorAll('.dot-picks')].at(-1).querySelector('[data-dot=\"3\"]').click()")
    until("document.querySelector('#dots-stage .dot')?.naturalWidth === 64")
    assert js("return document.getElementById('dots-name').textContent") == '사진으로 만든 도트'
    js("document.querySelector('#dots [data-look=walk]').click()")
    pc.hold.clear()
    js("document.querySelector('#dots [data-make]').click()")
    until("document.querySelector('#dots .msg-step')?.textContent.includes('걷는 모습')")
    shot('dots-walk-wait')
    js("document.querySelector('#dots [data-stop]').click()")
    until("document.querySelector('#dots [data-make]')")
    pc.hold.set()
    pc.walk_error = '걷는 모습이 <i>제대로</i> 나오지 않았어요.'
    js("document.querySelector('#dots [data-make]').click()")
    assert '<i>제대로</i>' in until("document.querySelector('#dots .msg-error')?.textContent")
    pc.walk_error = ''
    js("document.querySelector('#dots [data-make]').click()")
    until("document.querySelector('#dots-stage .dot-walk') && document.querySelectorAll('#dots [data-view]:not(:disabled)').length === 2")
    assert base64.b64decode(pc.specs[-1]['images'][0]) == fake_pc.JPG + bytes([3]) and pc.specs[-1]['rest'] is False
    look = "return getComputedStyle(document.querySelector('#dots-stage .dot-walk')).backgroundImage.split('/').at(-1)"
    assert js(look).startswith('walk-right.png')
    for motion in ('no-preference', 'reduce'):                                       # 걷고 있음. Windows에서 애니메이션을 끈 화면에서도
        d.execute_cdp_cmd('Emulation.setEmulatedMedia', {'features': [{'name': 'prefers-reduced-motion', 'value': motion}]})
        steps = set()
        for _ in range(8):
            steps.add(js("return getComputedStyle(document.querySelector('#dots-stage .dot-walk')).backgroundPositionX")); time.sleep(.13)
        assert len(steps) >= 4, (motion, steps)
    d.execute_cdp_cmd('Emulation.setEmulatedMedia', {'features': []})
    js("document.querySelector('#dots [data-view=left]').click()")
    assert js(look).startswith('walk-left.png')
    js("document.querySelector('#dots [data-save]').click()")
    assert js("return [...document.querySelectorAll('#dots .model-saves a')].map(a => [a.getAttribute('href').split('/').at(-1), a.querySelector('em').textContent, a.offsetHeight >= 44].join(' '))") == [
        'sheet.png 512×128 true', 'walk-left.gif 384×384 true']
    shot('dots-walk')
    js("document.querySelector('#dots [data-make]').click()")
    until("document.querySelectorAll('#dots [data-view]:not(:disabled)').length === 8 && !document.querySelector('#dots [data-make]')")
    assert pc.specs[-1]['rest'] is True and len(pc.specs[-1]['images']) == 2 and js(look).startswith('walk-left.png')      # 보던 방향 그대로
    js("document.querySelector('#dots [data-view=back]').click()")
    assert '512×512' in js("return document.querySelector('#dots .model-saves').textContent")
    shot('dots-walk-all')
    # 보고 있는 방향만 다시: 왼쪽을 보고 있으면 오른쪽·왼쪽을 한 벌로. 만드는 동안 단추는 숨고, 다 되면 그 방향 그대로 새 걷기
    assert js("return document.querySelector('#dots [data-again]').textContent") == '위쪽 다시 만들기 · 3분'
    js("document.querySelector('#dots [data-view=front-left]').click()")
    assert js("return document.querySelector('#dots [data-again]').textContent") == '아래 대각선 다시 만들기 · 3분'
    old = js("return getComputedStyle(document.querySelector('#dots-stage .dot-walk')).backgroundImage")
    pc.hold.clear()
    js("document.querySelector('#dots [data-again]').click()")
    until("document.querySelector('#dots .msg-step')?.textContent.includes('걷는 모습') && !document.querySelector('#dots [data-again]')")
    assert js("return document.querySelectorAll('#dots [data-view]:not(:disabled)').length") == 8       # 만드는 동안에도 지금 걷기를 볼 수 있음
    shot('dots-again-wait')
    pc.hold.set()
    until("document.querySelector('#dots [data-again]') && document.querySelector('#dots .dot-dirs p').textContent.includes('바꾸기 전 걷기')")
    assert pc.specs[-1]['again']['view'] == 'front-right' and js(look).startswith('walk-front-left.png')
    assert js("return getComputedStyle(document.querySelector('#dots-stage .dot-walk')).backgroundImage") != old
    shot('dots-again')
    d.switch_to.active_element.send_keys(Keys.ESCAPE)
    until("!document.getElementById('dots').open && !document.querySelector('#dots-stage *')")
    # 대화 속 걷기를 누르면 그 캐릭터의 창이 걷는 모습으로: 예전 것을 누르면 예전 것
    for i, count in ((0, 2), (1, 8), (2, 8)):
        js("document.querySelectorAll('.dot-walks')[arguments[0]].click()", i)
        until("document.getElementById('dots').open && document.querySelector('#dots-stage .dot-walk')")
        same = "const id = s => s.split('/file/')[1].split('/')[0]; return id(getComputedStyle(document.querySelector('#dots-stage .dot-walk')).backgroundImage) === id(getComputedStyle(document.querySelectorAll('.dot-walks')[arguments[0]].querySelector('.dot-walk')).backgroundImage)"
        assert js(same, i) and js("return document.querySelectorAll('#dots [data-view]:not(:disabled)').length") == count
        assert js(look).startswith('walk-front-right.png' if i == 2 else 'walk-right.png')
        if i < 2:
            js("document.getElementById('dots-close').click()")
            until("!document.getElementById('dots').open && !document.querySelector('#dots-stage *')")      # 닫힘 처리가 끝난 뒤에 다음 것을 염
    js("document.getElementById('dots-close').click()")
    until("!document.getElementById('dots').open")
    js("scrollTo(0, 1e6)"); time.sleep(.3); shot('dots-walk-talk')
    js("document.querySelector('[data-mode=sound]').click()")
    # 소리를 고른 채 앞의 그림을 고치기: 그림으로 바뀌고 사진이 붙음
    js("document.querySelector('[data-reuse=image]').click()")
    until("document.querySelectorAll('.ai-photo').length === 1")
    js("document.querySelector('[data-drop]').click(); document.querySelector('[data-mode=video]').click()")
    # 빈 말은 보내지 않음
    say('  ')
    assert '적어 주세요' in until("document.getElementById('error').textContent")

    # ---- 문서: 크롬이 만든 진짜 한국어 PDF와 글 파일을 붙이고, 읽지 못하는 것은 바로 알려 줌
    js("document.querySelector('[data-mode=chat]').click()")
    assert js("return document.getElementById('file').accept") == ''
    main = d.current_window_handle
    d.switch_to.new_window('tab')
    d.get('data:text/html;charset=utf-8,' + quote('<style>h2{break-before:page}</style><h1>임대차계약서</h1><p>보증금은 5,000원</p><h2>제5조 갱신</h2><p>두 달 전에 알린다</p>'))
    made = tempfile.mkdtemp()
    with open(os.path.join(made, '계약서.pdf'), 'wb') as f:
        f.write(base64.b64decode(d.print_page()))
    d.close(); d.switch_to.window(main)
    with open(os.path.join(made, '표 <b>.csv'.replace('<', '(').replace('>', ')')), 'w', encoding='cp949') as f:
        f.write('이름\t나이\n가나\t3\n<img src=x onerror=alert(1)>\t5')
    with open(os.path.join(made, '그림.zip'), 'wb') as f:
        f.write(b'PK')
    pick = lambda *names: d.find_element('id', 'file').send_keys('\n'.join(os.path.join(made, n) for n in names))
    pick('그림.zip')
    assert '붙일 수 없는' in until("document.getElementById('error').textContent") and js("return document.getElementById('docs').hidden")
    pick('계약서.pdf', '표 (b).csv')
    until("document.querySelectorAll('#docs [data-show]').length === 2", 20)
    assert '2쪽' in js("return document.querySelector('#docs small').textContent") and not js("return document.getElementById('error').textContent")
    shot('docs-picked')
    js("document.querySelector('#docs [data-show=\"0\"]').click()")
    until("document.getElementById('doc').open")
    assert js("return [...document.querySelectorAll('#doc-body h3')].map(h => h.textContent)") == ['1쪽', '2쪽']
    assert '두 달 전에 알린다' in js("return document.getElementById('doc-body').textContent") and js("return document.getElementById('doc-save').hidden")
    js("document.getElementById('doc-close').click()")
    # 다른 것을 골라도 버리지 않고, 대화로 돌아오면 그대로
    js("document.querySelector('[data-mode=image]').click()")
    assert js("return document.getElementById('docs').hidden && document.getElementById('file').accept === 'image/*'")
    js("document.querySelector('[data-mode=chat]').click()")
    say('언제 알려야 해?')
    until("document.querySelectorAll('.msg [data-doc]').length === 2 && !document.querySelector('[data-cancel]')")
    sent = pc.specs[-1]
    assert sent['docs'] and '두 달 전에 알린다' in sent['messages'][-1]['content'] and '가나\t3' in sent['messages'][-1]['content']
    assert js("return document.getElementById('docs').hidden")
    js("document.querySelectorAll('.msg [data-doc]')[1].click()")
    until("document.getElementById('doc').open && document.querySelectorAll('#doc-body tr').length === 3")
    assert not js("return !!document.querySelector('#doc-body img')") and js("return document.querySelector('#doc-body td').textContent") == '이름'
    got = js("const r = await fetch(document.getElementById('doc-save').href); return [r.headers.get('content-disposition'), r.headers.get('content-type'), (await r.arrayBuffer()).byteLength]")
    assert got[0].startswith('attachment') and got[1] == 'application/octet-stream' and got[2] > 30, got
    shot('doc-open')
    js("document.getElementById('doc-close').click()")

    # ---- 지난 대화, 새 대화, 지우기, Claude가 알려 준 주소
    message = js("return document.querySelector('.msg-made').closest('.msg').id")
    js("document.getElementById('new-btn').click()")
    until("document.querySelector('.ai-hello') && !document.querySelector('.msg')")
    d.get(BASE + '/ai/#' + message); d.refresh()
    until(f"document.getElementById('{message}')?.querySelector('.msg-made')")
    js("document.getElementById('list-btn').click()")
    assert until("document.querySelector('[data-open] b')?.textContent") == '안녕 <b>하세요</b>'
    js("window.confirm = () => true; document.querySelector('[data-del]').click()")
    until("document.querySelector('#list .ai-none') && document.querySelector('.ai-hello')")

    # ---- 휴대폰: 넘치지 않고, 말하기 칸이 화면 안에 있음
    d.set_window_size(390, 844)
    d.get(BASE + '/ai/')
    until("document.getElementById('ai-summary').textContent.includes('AI 켜짐')")
    say('눈 오는 마을 그려 줘')
    until("document.querySelector('.msg-made img')?.naturalWidth > 0")
    assert js("return document.documentElement.scrollWidth <= innerWidth")
    assert js("const r=document.getElementById('send').getBoundingClientRect(); return r.bottom <= innerHeight && r.right <= innerWidth && r.width >= 36")
    shot('phone')
    pick('계약서.pdf', '표 (b).csv')
    until("document.querySelectorAll('#docs [data-show]').length === 2", 20)
    assert js("return document.documentElement.scrollWidth <= innerWidth")
    shot('phone-docs')
    say('요약해 줘')
    until("document.querySelectorAll('.msg [data-doc]').length === 2 && !document.querySelector('[data-cancel]')")
    js("document.querySelector('.msg [data-doc]').click()")
    until("document.getElementById('doc').open")
    assert js("const r=document.getElementById('doc').getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth && r.bottom <= innerHeight && document.documentElement.scrollWidth <= innerWidth")
    shot('phone-doc-open')
    js("document.getElementById('doc-close').click()")
    # 한 번에 못 읽는 공시 보고서(XML): 질문에 맞는 부분만 읽고, 답 아래에서 어디를 읽었는지 보임
    fill = '<P>' + '가나다 라마바 사아자 ' * 60 + '</P>'
    with open(os.path.join(made, '반기보고서.xml'), 'w', encoding='utf-8') as f:
        f.write('<DOCUMENT><DOCUMENT-NAME>반기보고서</DOCUMENT-NAME><BODY>' + ''.join(
            f'<SECTION-1><TITLE>{i}. {"임원의 보수 등" if i == 180 else "일반 사항"}</TITLE>{fill}<TABLE><TR><TD>구분</TD><TD>값</TD></TR><TR><TD>{i}번</TD><TD>{i * 7}</TD></TR></TABLE></SECTION-1>'
            for i in range(1, 240)) + '</BODY></DOCUMENT>')
    pick('반기보고서.xml')
    assert '질문에 맞는 부분만 읽어요' in until("document.querySelector('#docs [data-show] small')?.textContent")
    shot('phone-long-picked')
    say('임원 보수 알려 줘')
    until("document.querySelector('.msg:last-child .msg-words') && !document.querySelector('[data-cancel]')")
    js("document.querySelector('.msg:last-child .msg-words').open = true; scrollTo(0, 1e6)")
    words = js("return document.querySelector('.msg:last-child .msg-words').innerText")
    assert words.startswith('AI가 읽은 부분 · 문서의 ') and '180. 임원의 보수 등' in words, words
    assert '질문에 맞는 ' in js("return [...document.querySelectorAll('.msg [data-doc] small')].at(-1).textContent")
    assert '1260' in ''.join(m['content'] for m in pc.specs[-1]['messages']) and js("return document.documentElement.scrollWidth <= innerWidth")
    time.sleep(.3)
    shot('phone-long-read')
    js("[...document.querySelectorAll('.msg [data-doc]')].at(-1).click()")
    until("document.getElementById('doc').open")
    assert js("return document.querySelector('#doc-body h3').textContent") == '1. 일반 사항'
    shot('phone-long-open')
    js("document.getElementById('doc-close').click()")
    js("document.querySelector('[data-mode=sound]').click()")
    assert js("return document.documentElement.scrollWidth <= innerWidth")
    shot('phone-sound')
    js("document.querySelector('[data-mode=model]').click()")
    assert js("return document.documentElement.scrollWidth <= innerWidth && document.querySelector('.ai-modes').offsetHeight < 40 && document.getElementById('detail-box').offsetHeight < 100")
    d.set_window_size(360, 800)
    assert js("return document.documentElement.scrollWidth <= innerWidth && innerWidth <= 360 && document.getElementById('detail-box').offsetHeight < 100")
    assert js("const t=[...document.querySelectorAll('#detail-box .ai-check')].map(x => x.offsetTop); return new Set(t).size === 1 && document.querySelector('.ai-checks').scrollWidth <= document.querySelector('.ai-checks').clientWidth")
    shot('phone-model-new')
    js("document.getElementById('split').click()")
    say('배낭 멘 드워프')
    until("document.querySelectorAll('.part-pick img').length === 2 && document.querySelector('.part-pick img').naturalWidth > 0")
    js("document.querySelector('.part-pick').scrollIntoView({block: 'center'})"); time.sleep(.3)
    assert js("return document.documentElement.scrollWidth <= innerWidth && [...document.querySelectorAll('.part-pick button')].every(b => b.offsetHeight >= 36 && b.scrollWidth <= b.clientWidth + 1)")
    shot('phone-parts')
    js("document.querySelector('[data-build]').click()")
    until("document.querySelectorAll('.part-strip img').length === 3 && " + idle)
    js("document.querySelector('.part-strip').scrollIntoView({block: 'center'})"); time.sleep(.3)
    assert js("return document.documentElement.scrollWidth <= innerWidth")
    shot('phone-parts-done')
    js("document.getElementById('split').click(); document.getElementById('new-btn').click()")
    d.set_window_size(390, 844)
    js("document.querySelector('[data-mode=dots]').click(); document.querySelector('[data-what=hero]').click()")
    for wide in (360, 390):
        d.set_window_size(wide, 844)
        assert js("return document.documentElement.scrollWidth <= innerWidth && document.querySelector('.ai-modes').offsetHeight < 40"), wide
    say('초록 코트를 입은 드워프')
    until("document.querySelectorAll('.dot-picks img').length === 4 && document.querySelector('.dot-picks img').naturalWidth === 64")
    assert js("return document.documentElement.scrollWidth <= innerWidth && document.querySelector('.dot-pick').offsetWidth > 140")
    js("document.querySelector('.dot-picks').scrollIntoView({block: 'center'})"); time.sleep(.3); shot('phone-dots')
    js("document.querySelector('[data-dot]').click()")
    fits = "const r=document.getElementById('dots').getBoundingClientRect(), s=document.getElementById('dots-stage').getBoundingClientRect(), e=document.getElementById('dots-end'); return r.left >= 0 && r.right <= innerWidth && r.bottom <= innerHeight && s.height > 200 && e.scrollWidth <= e.clientWidth && document.documentElement.scrollWidth <= innerWidth"
    until("document.querySelector('#dots-stage .dot')?.naturalWidth === 64")
    assert js(fits) and js("return document.getElementById('dots-end').scrollHeight <= document.getElementById('dots-end').clientHeight")
    shot('phone-dots-open')
    js("document.querySelector('#dots [data-look=walk]').click(); document.querySelector('#dots [data-make]').click()")
    until("document.querySelector('#dots-stage .dot-walk')")
    js("document.querySelector('#dots [data-save]').click()")
    assert js(fits), js("return [document.getElementById('dots-stage').clientHeight, document.getElementById('dots-end').clientHeight, innerHeight]")
    shot('phone-dots-walk')
    js("document.getElementById('dots-close').click(); document.querySelector('[data-mode=model]').click()")
    say('거북이 탐험가')
    until("document.querySelector('.model-views img')?.naturalWidth > 0")
    js("document.querySelector('.model-views').scrollIntoView({block: 'center'})"); time.sleep(.3)
    assert js("return document.documentElement.scrollWidth <= innerWidth")
    js("document.querySelector('.msg [data-save]').click()"); time.sleep(.2)
    assert js("return document.documentElement.scrollWidth <= innerWidth") and js(seen)
    shot('phone-model')
    js("document.querySelector('[data-turn]').click()")
    until("document.querySelector('#model-stage canvas') && !document.querySelector('[data-look=shape]').disabled", 20)
    assert js("const r=document.getElementById('model').getBoundingClientRect(), s=document.getElementById('model-stage').getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth && r.bottom <= innerHeight && s.height > 300")
    time.sleep(.3); shot('phone-model-open')
    js("document.getElementById('model-close').click()")
    js("document.getElementById('claude-btn').click()")
    until("document.getElementById('claude-url').textContent.endsWith('/mcp') && document.querySelector('#links .ai-none')")
    assert js("return document.documentElement.scrollWidth <= innerWidth")
    js("scrollTo(0, 0)"); time.sleep(.2); shot('phone-claude')

    # ---- Claude 허락 화면: 허락을 누르면 (보안 정책에 막히지 않고) Claude로 돌아가고, 연결 목록에 보임
    uri = f'http://127.0.0.1:{back.server_port}/callback'
    req = urllib.request.Request(BASE + '/oauth/register', json.dumps({'client_name': 'Claude Code', 'redirect_uris': [uri]}).encode(), {'Content-Type': 'application/json'})
    client = json.load(urllib.request.urlopen(req))['client_id']
    verifier = 'v' * 50
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
    d.get(BASE + '/oauth/authorize?' + urlencode({'response_type': 'code', 'client_id': client, 'redirect_uri': uri, 'state': 's1', 'code_challenge': challenge,
                                                  'code_challenge_method': 'S256'}))
    assert '허락할까요' in js("return document.querySelector('h1').textContent")
    assert js("return document.documentElement.scrollWidth <= innerWidth")
    shot('consent')
    d.find_element('css selector', 'button.go').click()
    end = time.time() + 5
    while not came and time.time() < end:
        time.sleep(.05)
    assert came and came[0]['state'] == ['s1'], came
    form = urlencode({'grant_type': 'authorization_code', 'code': came[0]['code'][0], 'client_id': client, 'redirect_uri': uri, 'code_verifier': verifier}).encode()
    assert json.load(urllib.request.urlopen(BASE + '/oauth/token', form))['access_token']
    d.set_window_size(1280, 900)
    d.get(BASE + '/ai/')
    js("document.getElementById('claude-btn').click()")
    until("document.querySelector('.ai-link')?.textContent.includes('Claude Code')")
    shot('claude')
    js("window.confirm = () => true; document.querySelector('[data-unlink]').click()")
    until("document.querySelector('#links .ai-none')")

    # ---- 전원: 화면에서 절전
    js("document.querySelector('[data-ai-act=sleep]').click()")
    until("document.getElementById('ai-summary').textContent === 'PC 끄는 중'")
    assert pc.powers == ['sleep']
    pc.off(); localai._state['leaving_until'] = 0
    until("document.getElementById('ai-summary').textContent === 'PC 절전'", 12)

    # 어두운 화면
    d.execute_cdp_cmd('Emulation.setEmulatedMedia', {'features': [{'name': 'prefers-color-scheme', 'value': 'dark'}]})
    js("localStorage.setItem('theme', 'dark')"); d.refresh(); time.sleep(1); shot('dark')
    errors = [e['message'] for e in d.get_log('browser') if e['level'] == 'SEVERE' and '403' not in e['message'] and 'favicon' not in e['message']
              and '/api/ai - Failed to load resource: the server responded with a status of 400' not in e['message']      # 예전 관리 프로그램의 외출 모드
              and '/api/ai/upload - Failed to load resource: the server responded with a status of 400' not in e['message']]      # 일부러 붙인 zip
    assert not errors, errors
    print('로컬 AI 화면: 카드·전원·외출 모드·대화·그림·영상·소리·3D·도트·지난 대화·Claude 허락 모두 통과')
finally:
    d.quit()
