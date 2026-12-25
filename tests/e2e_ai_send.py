"""Claude에게 파일 보내기 화면 (/ai/send/{주소}, ai-send.js): 골라 모으기, 줄이기, 빼기, 보내기, 못 보낸 것, 닫힌 주소. AI와 PC는 쓰지 않음"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
from common import shot_dir
import base64, hashlib, socket, struct, tempfile, threading, time
from urllib.parse import parse_qs, urlparse
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', DDNS_URL='')
import accounts, claude_files, claude_link, storage, web_server
from fake_pc import dot_png
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

storage.init_db()
ME = accounts.user_for_token(common.owner_login())['id']
threading.Thread(target=web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer).serve_forever, daemon=True).start()
SHOTS = shot_dir('ai_send')

# 허락해 둔 연결 하나
back, verifier = 'http://localhost:1/callback', 'v' * 50
client = claude_link.register({'client_name': 'Claude Code', 'redirect_uris': [back]})['client_id']
number = claude_link.authorize({'client_id': client, 'redirect_uri': back, 'response_type': 'code', 'code_challenge_method': 'S256',
                                'code_challenge': base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')}, BASE)['id']
to = claude_link.decide(number, 's', ME, {'check': claude_link._sign('consent', number, 's'), 'answer': 'yes'})
keys = claude_link.token({'client_id': client, 'grant_type': 'authorization_code', 'code': parse_qs(urlparse(to).query)['code'][0], 'redirect_uri': back, 'code_verifier': verifier})
LINK = claude_link.user_for('Bearer ' + keys['access_token'])['link_id']


def box():
    number = claude_files.open_box(ME)
    return number, f"{BASE}/ai/send/{claude_link._ticket('send', LINK, number)}"


FILES = tempfile.mkdtemp()


def file(name, data):
    path = os.path.join(FILES, name)
    with open(path, 'wb') as f:
        f.write(data)
    return path


WIDE = file('바닷가 고양이.png', dot_png(1800, 300, lambda x, y: (230, 150, 60) if y > 150 else (90, 150, 220)))
CATS = [file(f'고양이 {i}.png', dot_png(60, 60, lambda x, y: (60 * i, 120, 90))) for i in (1, 2, 3)]
NOTE = file('겨울 여행 회의록.txt', '강릉으로 정함\n'.encode() * 90)
LONG = file('아주 길어서 한 줄에 다 들어가지 않는 이름을 가진 삼사분기 가족 여행 예산과 준비물 정리 최종본.csv', '항목,값\n숙소,2\n'.encode())
BROKEN = file('깨진 문서.pdf', b'not a pdf')
FAKE = file('사진 아닌 것.jpg', b'hello')
# 3D는 문서 한도보다 커도 됨 (줄이기 전의 원본)
MODEL, FAKE_MODEL = file('등불.glb', b'glTF' + bytes(claude_files.MAX_FILE_BYTES)), file('이름만 3D.glb', b'hello')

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
        time.sleep(.05)


def shot(name):
    d.save_screenshot(os.path.join(SHOTS, name + '.png'))


def pick(*paths):
    d.find_element('id', 'file').send_keys('\n'.join(paths))
    until("!document.getElementById('go').disabled")


rows = lambda: js("return [...document.querySelectorAll('#list li')].map(li => [li.className, li.querySelector('b').textContent, li.querySelector('small').textContent])")
go = "document.getElementById('go')"
try:
    d.execute_cdp_cmd('Emulation.setEmulatedMedia', {'features': [{'name': 'prefers-color-scheme', 'value': 'light'}]})
    # 고르기: 사진은 줄이고, 문서는 그대로. 하나를 빼고 보냄
    up, url = box()
    d.get(url)
    until(f"!document.getElementById('pick').hidden && {go}.hidden && document.getElementById('left').textContent === '10분 남았어요.'")
    shot('1_empty')
    pick(WIDE, CATS[0], NOTE, LONG)
    assert [r[1] for r in rows()] == [os.path.basename(p) for p in (WIDE, CATS[0], NOTE, LONG)] and js(f"return {go}.textContent") == '4개 보내기', rows()
    assert js("return [...document.querySelectorAll('#list img')].every(i => i.naturalWidth > 0) && document.querySelectorAll('#list img').length") == 2
    shot('2_picked')
    d.set_window_size(500, 860)
    d.execute_cdp_cmd('Emulation.setDeviceMetricsOverride', {'width': 360, 'height': 740, 'deviceScaleFactor': 2, 'mobile': True})
    assert js("return document.documentElement.scrollWidth <= innerWidth && [...document.querySelectorAll('.drop-one')].every(b => b.getBoundingClientRect().right <= innerWidth && b.offsetWidth >= 40)")
    shot('3_phone')
    d.execute_cdp_cmd('Emulation.setEmulatedMedia', {'features': [{'name': 'prefers-color-scheme', 'value': 'dark'}]})
    shot('4_phone_dark')
    js("document.querySelectorAll('.drop-one')[1].click()")
    assert len(rows()) == 3 and js(f"return {go}.textContent") == '3개 보내기'
    js(go + ".click()")
    until("!document.getElementById('end').hidden")
    assert js("return document.querySelector('#end h1').textContent") == '3개를 보냈어요'
    shot('5_done_dark')
    got = claude_files.look(ME, up)
    assert got['state'] == 'sent' and [p['name'] for p in got['photos']] == [os.path.basename(WIDE)] and [x['name'] for x in got['docs']] == [os.path.basename(NOTE), os.path.basename(LONG)], got
    raw = open(got['paths'][0], 'rb').read()
    at = 2                                         # 줄인 사진: 긴 쪽 1536의 JPEG
    while raw[at + 1] not in (0xC0, 0xC2):
        at += 2 + struct.unpack('>H', raw[at + 2:at + 4])[0]
    assert raw[:3] == b'\xff\xd8\xff' and struct.unpack('>HH', raw[at + 5:at + 9]) == (256, 1536)
    d.refresh()
    until("document.querySelector('#end h1') && document.querySelector('#end h1').textContent.includes('이미 보낸')")

    # 3D 파일: 문서와 자리가 따로이고, 이름만 3D인 것은 그 줄에 까닭
    up, url = box()
    d.get(url)
    pick(MODEL, NOTE, FAKE_MODEL)
    assert [r[2] for r in rows()][0].endswith('B') and js(f"return {go}.textContent") == '3개 보내기'
    js(go + ".click()")
    until("document.querySelector('#list .is-bad') && !document.getElementById('go').disabled")
    assert [r[0] for r in rows()] == ['is-sent', 'is-sent', 'is-bad'] and 'GLB 파일이 아니에요' in rows()[2][2], rows()
    shot('5b_model')
    js("document.querySelector('.drop-one').click()")
    js(go + ".click()")
    until("!document.getElementById('end').hidden")
    assert [f['name'] for f in claude_files.models(ME, up)] == ['등불'] and claude_files.state(up)['files'][1]['kind'] == 'model'

    # 자리를 넘기면 알려 주고 나머지만. 못 보낸 것이 있으면 그 줄에 이유가 나오고, 빼면 마칠 수 있음
    d.execute_cdp_cmd('Emulation.clearDeviceMetricsOverride', {})
    d.execute_cdp_cmd('Emulation.setEmulatedMedia', {'features': [{'name': 'prefers-color-scheme', 'value': 'light'}]})
    up, url = box()
    d.get(url)
    pick(WIDE, *CATS)
    assert len(rows()) == 3 and '3장까지' in js("return document.getElementById('wrong').textContent")
    js("document.querySelectorAll('.drop-one')[2].click()")
    pick(FAKE)
    assert len(rows()) == 2 and '읽을 수 없는 사진' in js("return document.getElementById('wrong').textContent")
    pick(BROKEN, NOTE)
    js(go + ".click()")
    until("document.querySelector('#list .is-bad') && !document.getElementById('go').disabled")
    assert [r[0] for r in rows()] == ['is-sent', 'is-sent', 'is-bad', 'is-sent'] and '깨진 문서.pdf' in rows()[2][2] and js("return document.querySelectorAll('.drop-one').length") == 1, rows()
    shot('6_failed')
    d.refresh()                                    # 다시 열어도 이미 보낸 것은 앎
    until("document.querySelectorAll('#list .is-sent').length === 3")
    assert js(f"return {go}.textContent") == '마치기'
    js(go + ".click()")
    until("!document.getElementById('end').hidden")
    assert js("return document.querySelector('#end h1').textContent") == '3개를 보냈어요' and claude_files.state(up)['state'] == 'sent'

    # 화면을 열어 둔 채 시간이 지나면 저절로 닫힘. 다 보낸 화면은 그대로
    claude_files.SEND_SECONDS, usual = 3, claude_files.SEND_SECONDS
    d.get(box()[1])
    until("document.getElementById('left').textContent === '곧 닫혀요.'")
    until("!document.getElementById('end').hidden && document.querySelector('#end h1').textContent === '시간이 지났어요'")
    up, url = box()
    d.get(url)
    pick(NOTE)
    js(go + ".click()")
    until("!document.getElementById('end').hidden")
    time.sleep(3.2)
    assert js("return document.querySelector('#end h1').textContent") == '1개를 보냈어요'
    claude_files.SEND_SECONDS = usual
    logs = [x['message'] for x in d.get_log('browser') if 'favicon' not in x['message'] and '(Bad Request)' not in x['message']]       # 깨진 문서를 거절한 400은 맞는 답
    assert not logs, logs
    d.get(url[:-1] + ('0' if url[-1] != '0' else '1'))
    assert '보낼 수 없어요' in js("return document.body.innerText")
    print('파일 보내기 화면: 모으기·줄이기·빼기·보내기·못 보낸 것·닫힌 주소 모두 통과', SHOTS)
finally:
    d.quit()
