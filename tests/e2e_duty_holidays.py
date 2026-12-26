"""근무표 화면의 공휴일 (holidays.py가 받아 둔 것): 빨간 숫자 + 근무 글자 아래 짧은 이름(위젯과 같은 순서, 칸 밖으로 안 넘침), 달력 아래 이 달 공휴일 한 줄
(이어진 같은 이름은 묶음), 근무가 있으면 칸은 근무 색, 공휴일 없는 달은 그 줄이 없음. PC·휴대폰 폭"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import tempfile, threading, socket, time
from datetime import date, timedelta
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범',
                  HOLIDAY_API_KEY='')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, ledger, duty, holidays
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
SHOTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), '_shots')
os.makedirs(SHOTS, exist_ok=True)

TODAY = date.today()
M = TODAY.strftime('%Y-%m')
TM = (TODAY + timedelta(days=1)).isoformat()
H1, H2, H3 = f'{M}-10', f'{M}-11', f'{M}-13'
ledger.signup('지은', 'pw1234')
ledger.approve(next(p['id'] for p in ledger.people()['pending'] if p['name'] == '지은'))
pid = duty.add_person('예예')
st = duty.state(M)
T = {t['code']: t['id'] for t in st['types']}
user = next(u for u in ledger.people()['members'] if u['name'] == '지은')
duty.set_days(user, pid, {H1: T['OFF'], H2: T['N'], H3: T['D'], TM: T['OFF']})
hol = {H1: '설날', H2: '설날', H3: '대체공휴일(설날)'}
if TM not in hol:
    hol[TM] = '기독탄신일'
for y in {d[:4] for d in hol}:
    holidays.save_year(int(y), {d: n for d, n in hol.items() if d.startswith(y)})

o = Options()
for a in ['--headless=new', '--window-size=1280,900']:
    o.add_argument(a)
d = Chrome(options=o)
js = d.execute_script
txt = lambda i: js(f"return document.getElementById('{i}').textContent.replace(/\\s+/g, ' ').trim()")
cell = lambda day: f'#cal [data-day="{day}"]'
def inside(day):
    # 이름·근무 배지가 칸 안에 들어감
    return js("""const c = document.querySelector(arguments[0]).getBoundingClientRect();
        return [...document.querySelectorAll(arguments[0] + ' > *')].every(e => { const r = e.getBoundingClientRect();
            return r.bottom <= c.bottom + 0.5 && r.left >= c.left - 0.5 && r.right <= c.right + 0.5; })""", cell(day))
def check(tag):
    assert js(f"return document.querySelector('{cell(H1)}').classList.contains('hol')")
    assert js(f"return getComputedStyle(document.querySelector('{cell(H1)} .n')).color") == 'rgb(168, 54, 10)'
    assert js(f"return document.querySelector('{cell(H1)} .hn').textContent") == '설날'
    assert js(f"return document.querySelector('{cell(H3)} .hn').textContent") == '대체휴일'
    # 순서: 날짜 → 근무 배지 → 공휴일 이름 (홈 화면 위젯과 같음)
    assert js(f"return [...document.querySelector('{cell(H1)}').children].map(e => e.className)") == ['n', 'badge', 'hn']
    assert js(f"return document.querySelector('{cell(H3)} .hn').title") == '대체공휴일(설날)'
    assert '대체공휴일(설날)' in js(f"return document.querySelector('{cell(H3)}').getAttribute('aria-label')")
    assert not js(f"return document.querySelector('{cell(M + '-12')}').classList.contains('hol')")
    for day in (H1, H2, H3):
        assert js(f"return !!document.querySelector('{cell(day)} .badge')") and inside(day), (tag, day)
    h = txt('hols')
    assert h.startswith('공휴일') and '10 (' in h and '~11 (' in h and '13 (' in h and '대체공휴일(설날)' in h, h
    # 근무가 있는 공휴일: 칸은 공휴일 바탕이 아니라 근무 색 (근무가 다르면 색도 다름)
    colors = [js(f"return getComputedStyle(document.querySelector('{cell(day)}')).backgroundColor") for day in (H1, H2, H3)]
    assert len(set(colors)) == 3 and 'rgb(255, 247, 244)' not in colors, colors
    # 한 글자 근무는 줄지 않고, 긴 글자(OFF)도 오늘 칸까지 잘리지 않음
    codes = js("return [...document.querySelectorAll('#cal .badge')].map(b => [b.textContent, parseFloat(getComputedStyle(b).fontSize), b.scrollWidth <= b.clientWidth])")
    big = 30 if tag == 'pc' else 26
    assert all(fits and (size == big if len(code) == 1 else size >= 18) for code, size, fits in codes), codes
    assert js("return getComputedStyle(document.body).overflowX") != 'scroll' and js("return document.documentElement.scrollWidth <= innerWidth")
    d.save_screenshot(os.path.join(SHOTS, f'duty_holidays_{tag}.png'))

try:
    d.get(BASE + '/duty/'); time.sleep(1.2)
    js("document.getElementById('login-name').value = '지은'; document.getElementById('login-pw').value = 'pw1234'; document.getElementById('login-form').requestSubmit()")
    time.sleep(1.5)
    check('pc')
    # 휴대폰 폭
    d.set_window_size(390, 844); d.refresh(); time.sleep(1.5)
    check('mobile')
    # 공휴일 없는 달: 줄 없음 (다다음 달은 넣은 공휴일이 없음)
    js("document.getElementById('next').click()"); time.sleep(.8)
    js("document.getElementById('next').click()"); time.sleep(.8)
    assert js("return document.getElementById('hols').hidden") and not js("return document.querySelector('#cal .day.hol')")
    print('DUTY HOLIDAYS OK')
finally:
    d.quit()
    srv.shutdown()
