"""가계부 화면의 AI 분류 추천: 대기함에서 AI 추천은 점선 아이콘·'✨ 분류'로 보이고 ✓를 바로 누를 수 있음, 펼치면 까닭과 메모 추천,
그대로 확정하면 메모 추천으로 기록. 설정 > AI 분류 추천: 관리자는 켜고 끄고, 기록이 보임. 다른 사람은 스위치를 못 바꿈.
Gemini는 가짜로 바꿔 끼움. 스크린샷은 tests/_shots/ledger_ai/"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
from common import shot_dir
import tempfile, threading, socket, time, json, urllib.request
from datetime import datetime
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범',
                  GEMINI_API_KEY='test-key', GEMINI_MODEL='gemini-test-flash')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, ledger, ledger_ai, gemini
from config import OWNER_LOGIN_ID
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

ANSWERS = {'우아한형제들': ('식비', '배달의민족 운영사 (음식 배달)', '배달의민족'), 'KICC-블루보틀성수': ('카페', '커피 전문점', '블루보틀 성수')}


def fake_generate(prompt, schema, temperature=0.2):
    lines = [l.split('. ', 1)[1] for l in prompt.split('가맹점:\n', 1)[1].splitlines() if '. ' in l]
    return [{'merchant': m, 'category': ANSWERS.get(m, ('모름',))[0], 'reason': ANSWERS.get(m, ('', ''))[1] if m in ANSWERS else '',
             'memo': ANSWERS[m][2] if m in ANSWERS else ''} for m in lines], 'gemini-test-flash'


gemini.generate_json = fake_generate
ledger_ai.kick = lambda: None
SHOTS = shot_dir('ledger_ai')

storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()


def call(path, body=None, cookie='', raw=None, ctype='application/json'):
    data = raw.encode() if raw is not None else (json.dumps(body).encode() if body is not None else None)
    r = urllib.request.Request(BASE + path, data=data, method='POST' if data is not None else 'GET', headers={'Content-Type': ctype, 'Cookie': cookie})
    with urllib.request.urlopen(r) as res:
        return json.loads(res.read())


def login(name, password):
    r = urllib.request.Request(BASE + '/api/ledger/session', data=json.dumps({'action': 'login', 'name': name, 'password': password}).encode(),
                               method='POST', headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(r) as res:
        return (res.headers.get('Set-Cookie') or '').split(';')[0]


common.owner_login()   # 원래 관리자(아이디 thesing87)의 비밀번호를 정해 둠 (관리자 암호는 없음)
admin = login(OWNER_LOGIN_ID, common.OWNER_PASSWORD)
call('/api/ledger/session', {'action': 'signup', 'name': '지은', 'password': 'pw1234'})
jieun = call('/api/ledger/admin', cookie=admin)['pending'][0]['id']
call('/api/ledger/admin', {'action': 'approve', 'user_id': jieun}, cookie=admin)
user = login('지은', 'pw1234')
call('/api/ledger/state', cookie=admin)    # 기본 분류 만들기
hook = call('/api/ledger/hook-key', {'action': 'create'}, cookie=admin)['url'][len(BASE):]
md = f'{datetime.now().month}/{datetime.now().day}'
for merchant, amount, hhmm in (('우아한형제들', 23900, '19:02'), ('KICC-블루보틀성수', 6800, '15:40'), ('알수없는상점123', 1000, '11:00')):
    call(hook, raw=f'[삼성카드] 임*범님 {md} {hhmm} {amount:,}원 일시불 {merchant} 누적 1,000원', ctype='text/plain')
assert ledger_ai.run() == 2

o = Options()
for a in ['--headless=new', '--window-size=390,844']:
    o.add_argument(a)
d = Chrome(options=o)
js = d.execute_script
try:
    def set_cookie(cookie):
        # 로그인 쿠키는 Path=/api/ledger/ 라서 CDP로 그 경로에 넣음
        d.execute_cdp_cmd('Network.enable', {})
        d.execute_cdp_cmd('Network.clearBrowserCookies', {})
        name, value = cookie.split('=', 1)
        d.execute_cdp_cmd('Network.setCookie', {'name': name, 'value': value, 'url': BASE + '/api/ledger/', 'path': '/api/ledger/'})

    def open_as(cookie, hash_=''):
        set_cookie(cookie)
        d.get(BASE + '/ledger/' + hash_)
        for _ in range(50):
            if js("return document.querySelectorAll('#inbox .ib').length") >= 3:
                return
            time.sleep(0.1)
        raise AssertionError('대기함이 안 보임')

    open_as(admin, '#inbox')
    rows = js("""return [...document.querySelectorAll('#inbox .ib')].map(b => ({shop: b.querySelector('.shop').textContent,
        small: b.querySelector('.ib-m small').textContent, ai: !!b.querySelector('.ci.ai'), none: !!b.querySelector('.ci.none'),
        ok: !b.querySelector('[data-ib-ok]').disabled}))""")
    by = {r['shop']: r for r in rows}
    # AI 추천이 있으면 메모 추천이 가게 자리에, 점선 아이콘, '✨ 식비', ✓ 누를 수 있음
    assert by['배달의민족']['ai'] and '✨ 식비' in by['배달의민족']['small'] and by['배달의민족']['ok'], rows
    assert by['블루보틀 성수']['ai'] and '✨ 카페' in by['블루보틀 성수']['small'], rows
    assert by['알수없는상점123']['none'] and not by['알수없는상점123']['ok'], rows
    d.save_screenshot(os.path.join(SHOTS, '1_inbox.png'))

    # 펼치면 까닭과 메모 추천, 가게 칸은 알림의 이름 그대로
    js("[...document.querySelectorAll('#inbox .ib')].find(b => b.querySelector('.shop').textContent === '배달의민족').querySelector('[data-ib-toggle]').click()")
    time.sleep(0.3)
    notes = js("return [...document.querySelectorAll('#inbox .ib.open .note.ai')].map(n => n.textContent)")
    assert any('AI 추천 식비' in n and '배달의민족 운영사' in n for n in notes) and any("메모는 '배달의민족'" in n for n in notes), notes
    assert js("return document.querySelector('#inbox .ib.open [data-f=merchant]').value") == '우아한형제들'
    assert js("return document.querySelector('#inbox .ib.open .chip.on').textContent.trim()") == '식비'
    d.save_screenshot(os.path.join(SHOTS, '2_open.png'))

    # ✓ 그대로 확정 → 메모 추천으로 기록
    js("document.querySelector('#inbox .ib.open [data-ib-ok]').click()")
    for _ in range(50):
        entries = [e for e in call('/api/ledger/state', cookie=admin)['entries'] if e['amount'] == 23900]
        if entries:
            break
        time.sleep(0.1)
    assert entries and entries[0]['memo'] == '배달의민족', entries

    # ---- 설정 > AI 분류 추천 (관리자): 켜짐, 기록, 메모 추천 끄기
    d.get(BASE + '/ledger/#settings/ai')
    for _ in range(50):
        if js("const p = document.querySelector('[data-pane=ai]'); return !!p && !p.hidden && document.getElementById('ai-stat').textContent.includes('추천대로')"):
            break
        time.sleep(0.1)
    assert js("return document.getElementById('set-title').textContent") == 'AI 분류 추천'
    assert js("return document.getElementById('ai-on').checked && document.getElementById('ai-memo').checked && !document.getElementById('ai-on').disabled")
    stat = js("return document.getElementById('ai-stat').textContent.replace(/\\s+/g, ' ')")
    assert '저장된 답 2곳' in stat and '추천대로 확정 1번' in stat and 'gemini-test-flash' in stat, stat
    d.save_screenshot(os.path.join(SHOTS, '3_settings.png'))
    js("document.getElementById('ai-memo').click()")
    for _ in range(50):
        if not call('/api/ledger/inbox', cookie=admin)['ai']['memo']:
            break
        time.sleep(0.1)
    assert not call('/api/ledger/inbox', cookie=admin)['ai']['memo']
    js("document.getElementById('set-back').click()")
    time.sleep(0.3)
    assert '켜짐' in js("return document.getElementById('row-ai').textContent")

    # ---- 다른 사람: 스위치는 못 바꿈
    set_cookie(user)
    d.get(BASE + '/ledger/#settings/ai')
    d.refresh()    # 주소의 # 만 바뀌면 다시 읽지 않음
    for _ in range(50):
        if js("return !!document.getElementById('ai-stat').textContent"):
            break
        time.sleep(0.1)
    assert js("return document.getElementById('ai-on').disabled && !document.getElementById('ai-admin').hidden")
    # 휴대폰 화면 넘침 없음
    assert js("return document.documentElement.scrollWidth <= window.innerWidth")
finally:
    d.quit()
print('OK 가계부 AI 분류 추천 화면')
