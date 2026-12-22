"""가계부 달력·월별의 큰 금액이 휴대폰에서 '…'로 잘리지 않는지: 달력 칸의 짧은 금액(100만 원부터 소수점 없이, 1억부터 억, 수입은 '+' 없이 파랑),
올해 합계(휴대폰은 합계를 크게·수입과 지출은 아랫줄, PC는 세 칸), 월별 표(휴대폰은 '원'을 뺌) — 폭 360·412px, 휴대폰 글자 1·1.15·1.3배.
스크린샷은 tests/_shots/ledger_amounts/"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import tempfile, threading, socket, time
from datetime import date
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, ledger
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

SHOTS = common.shot_dir('ledger_amounts')
storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
T = date.today()

o = Options()
for a in ['--headless=new', '--window-size=1280,900']:
    o.add_argument(a)
d = Chrome(options=o)
js = d.execute_script
vis = lambda i: js(f"const e = document.getElementById('{i}'); return !!e && !e.hidden && e.offsetHeight > 0")
click = lambda sel: js("document.querySelector(arguments[0]).click()", sel)
# 글이 칸보다 넓은 금액 (화면에는 '…'로 보임)
cut = lambda: js("""return [...document.querySelectorAll('#cal .v, .ymet b, #mtable td')].filter(e => e.offsetHeight).filter(e => {
    const r = document.createRange(), c = getComputedStyle(e); r.selectNodeContents(e);
    return r.getBoundingClientRect().width > e.getBoundingClientRect().width - parseFloat(c.paddingLeft) - parseFloat(c.paddingRight) + 0.02; }).map(e => e.textContent)""")
# 가장 작은 글자. 안드로이드 웹뷰는 8px보다 작은 글자를 8px로 키워서, 그 밑으로 줄이면 휴대폰에서만 잘림
smallest = lambda: js("return Math.min(...[...document.querySelectorAll('#cal .v, #mtable td')].filter(e => e.offsetHeight).map(e => parseFloat(getComputedStyle(e).fontSize)))")
def phone(width):
    d.execute_cdp_cmd('Emulation.setDeviceMetricsOverride', {'width': width, 'height': 780, 'deviceScaleFactor': 2, 'mobile': True})
def big_text(times):
    """휴대폰의 글자 크기 설정을 흉내: 앱(웹뷰)처럼 px로 정한 글자 크기를 모두 곱함"""
    js("""const walk = rs => { for (const r of rs) { if (r.cssRules && r.cssRules.length) walk(r.cssRules);
            const f = r.style && r.style.fontSize; if (f && /px/.test(f)) r.style.fontSize = `calc((${f}) * ${arguments[0]})`; } };
        for (const s of document.styleSheets) walk(s.cssRules); window.dispatchEvent(new Event('resize'));""".replace('arguments[0]', str(times)))
def open_cal(month=False):
    d.get(BASE + '/ledger/'); time.sleep(1.5)
    click('#views [data-view="cal"]'); time.sleep(.2)
    if month:
        click('#tot-seg [data-tot="month"]'); time.sleep(.8)
        assert vis('tot-month')
try:
    token = common.admin_device(d, BASE)
    d.get(BASE + '/ledger/'); time.sleep(1)
    js("localStorage.setItem('admin_token', arguments[0])", token)
    ledger.state(T.strftime('%Y-%m'))
    with storage._db() as conn:
        admin = dict(conn.execute("SELECT * FROM ledger_users WHERE is_admin = 1").fetchone())
        cat = {k: conn.execute("SELECT id FROM ledger_categories WHERE kind = ? LIMIT 1", (k,)).fetchone()[0] for k in ('income', 'expense')}
    user = {'id': admin['id'], 'name': admin['name'], 'admin': True}
    WANT = {}
    for day, kind, amount, short in [(1, 'income', 3350000, '335만'), (1, 'expense', 13000, '1.3만'), (2, 'expense', 145000, '14.5만'), (3, 'income', 12500000, '1250만'),
                                     (4, 'income', 99990000, '9999만'), (5, 'income', 131000000, '1.3억'), (6, 'expense', 1312000, '131만'), (7, 'expense', 9500, '9,500'),
                                     (8, 'expense', 99995000, '1억'), (9, 'expense', 999500, '100만')]:
        ledger.add_entry(user, amount, T.replace(day=day).isoformat(), cat[kind], f'{day}일')
        WANT.setdefault(day, []).append(short)

    # ---- 달력: 짧은 금액, 어느 폭·글자 크기에서도 안 잘림
    phone(360); open_cal()
    got = js("const m = {}; document.querySelectorAll('#cal [data-day]').forEach(c => { const v = [...c.querySelectorAll('.v')].map(e => e.textContent); if (v.length) m[Number(c.dataset.day.slice(8))] = v; }); return m")
    assert {int(k): v for k, v in got.items()} == WANT, got
    assert js("return getComputedStyle(document.querySelector('#cal .v.plus')).color") != js("return getComputedStyle(document.querySelector('#cal .v.minus')).color")   # '+' 대신 색으로
    # 흔한 금액은 글자를 안 줄임
    assert js(f"return document.querySelector('#cal [data-day=\"{T.replace(day=2).isoformat()}\"] .v').style.getPropertyValue('--k')") == '', '14.5만은 그대로 들어가야 함'
    d.save_screenshot(os.path.join(SHOTS, '1_cal.png'))
    for month in (False, True):
        for width in (360, 412):
            for times in (1, 1.15, 1.3):
                phone(width); open_cal(month)
                if times > 1: big_text(times)
                assert not cut() and smallest() >= 8, ('월별' if month else '달력', width, times, cut(), smallest())
                assert js('return document.documentElement.scrollWidth <= innerWidth'), (month, width, times)
    d.save_screenshot(os.path.join(SHOTS, '2_year_big.png'))
    print('PHONE OK')

    # ---- 월별 (휴대폰): 합계가 맨 위에 크게, 수입·지출은 그 아래. 표는 '원'을 뺌
    phone(360); open_cal(True)
    d.save_screenshot(os.path.join(SHOTS, '3_year.png'))
    tops = lambda: js("return ['y-net', 'y-in', 'y-ex'].map(i => Math.round(document.getElementById(i).getBoundingClientRect().top))")
    net, inc, ex = tops()
    assert net < inc and abs(inc - ex) <= 1, tops()
    won = lambda: js("return [...document.querySelectorAll('#mtable .w')].some(e => e.offsetWidth > 0)")
    assert not won() and js("return document.getElementById('y-in').textContent").endswith('원')
    labels = lambda: js("return [...document.querySelectorAll('.ymet div')].map(e => e.querySelector('span').innerText.replace(/\\s+/g, ' ').trim())")
    assert labels() == ['수입', '지출', '올해 합계'], labels()
    # ---- PC: 세 칸이 나란히, 표에 '원'. 작년을 보면 세 칸 모두 그 해 이름
    d.execute_cdp_cmd('Emulation.clearDeviceMetricsOverride', {}); open_cal(True)
    assert len(set(tops())) == 1 and won() and not cut(), (tops(), cut())
    assert labels() == ['올해 수입', '올해 지출', '올해 합계'], labels()
    click('#y-prev'); time.sleep(.8)
    assert labels() == [f'{T.year - 1}년 {n}' for n in ('수입', '지출', '합계')], labels()
    d.save_screenshot(os.path.join(SHOTS, '4_pc_last_year.png'))
    print('LEDGER AMOUNTS OK')
finally:
    d.quit()
    srv.shutdown()
