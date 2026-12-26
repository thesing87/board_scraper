"""아이디 바꾸기 (nav.js의 이름 단추, account.js의 창, YeYe홈의 '아이디 바꾸기'와 설정)와 관리자 페이지의 할 게임 고르기 (admin.js).
로그인 → 다른 아이디 더하기 → 틀린 비밀번호·바꾸기 → 스도쿠 판이 섞이지 않는지(다른 탭 포함) → 목록에서 빼기·로그아웃 → 앱 다리 → 고른 게임만 보이는지 → 넘치지 않는지(휴대폰·PC·어두운 화면)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import json, socket, tempfile, threading, time
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='가나다라마바사아자차')      # 넘치지 않는지 보려고 가장 긴 이름
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import accounts, guests, storage, web_server
from selenium.webdriver import Chrome, ActionChains
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.chrome.options import Options

storage.init_db()
KEY = common.owner_login()
OWNER = accounts.user_for_token(KEY)
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()


def member(login_id, name, features):
    accounts.signup(login_id, name, 'pw123456')
    with storage._db() as conn:
        uid = conn.execute("SELECT id FROM ledger_users WHERE login_id = ?", (login_id,)).fetchone()[0]
    accounts.approve(uid)
    accounts.set_features(uid, features)
    return uid


ALL = list(guests.GAMES)
mom = member('mom1', '엄마', ['yeye', 'games', 'ledger', 'board'])
kid = member('minsu07', '민수', ['yeye', 'games'])
PICK = ['sudoku', 'kkachi', 'hole']
accounts.set_games(kid, PICK)

o = Options()
for a in ['--headless=new', '--window-size=390,844', '--hide-scrollbars', '--disable-direct-composition']:
    o.add_argument(a)
o.set_capability('goog:loggingPrefs', {'browser': 'ALL'})
d = Chrome(options=o)
js, cdp = d.execute_script, d.execute_cdp_cmd
shots = common.shot_dir('account_switch')
shot = lambda name: d.save_screenshot(os.path.join(shots, name + '.png'))


def wait(cond, sec=8):
    end = time.time() + sec
    while time.time() < end:
        try:
            if js('return ' + cond):
                return
        except Exception:
            pass      # 화면이 넘어가는 중
        time.sleep(.05)
    raise AssertionError(f'기다려도 안 됨: {cond} · {d.current_url} · {js("return document.body.innerText.slice(0, 300)")}')


VIS = "(s => { const e = document.querySelector(s); return !!e && e.getClientRects().length > 0; })"
shown = lambda sel: js(f'return {VIS}(arguments[0])', sel)
text = lambda sel: js("return document.querySelector(arguments[0]).textContent.trim()", sel)
click = lambda sel: d.find_element('css selector', sel).click()
key = lambda *k: ActionChains(d).send_keys(*k).perform()
here = lambda: js("return JSON.parse(localStorage.getItem('accounts_here') || '[]').map(a => a.id)")
who = lambda: d.execute_async_script("const done = arguments[0]; fetch('/api/board/session', {method: 'POST', credentials: 'same-origin', headers: {'Content-Type': 'application/json'}, body: '{\"action\":\"me\"}'}).then(r => r.json()).then(r => done(r.login_id || null))")
fits = lambda: js("return [document.documentElement.scrollWidth, innerWidth]")


def put(name, value):
    e = d.find_element('css selector', f'.acc-sheet [name={name}]')
    e.clear()
    e.send_keys(value)


def turned(login_id):
    """그 아이디로 바뀌고 화면을 다시 읽음"""
    wait(f"document.readyState === 'complete' && !document.querySelector('.acc-sheet[open]') && (JSON.parse(localStorage.getItem('accounts_here'))[0] || {{}}).id === '{login_id}'")
    assert who() == login_id


def size(w, h):
    d.set_window_size(w, h)


# 1) 게시판 로그인으로 처음 들어옴 → 이름 단추가 생기고 목록에 남음. 로그인 전에는 단추 없음
d.get(BASE + '/board/')
wait(f"{VIS}('#board-gate-remember')")
assert not shown('.site-who') and here() == []
d.find_element('id', 'board-gate-id').send_keys('mom1')
d.find_element('id', 'board-gate-pwd').send_keys('pw123456', Keys.ENTER)
wait("(JSON.parse(localStorage.getItem('accounts_here') || '[]')[0] || {}).id === 'mom1'")
d.get(BASE + '/games/')
wait(f"{VIS}('.site-who')")
assert '엄마' in text('.site-who'), text('.site-who')
assert js("return document.querySelectorAll('.games .game').length") == 9 and shown('#share-all')

# 2) 엄마의 스도쿠 판을 만들고, 다른 탭에도 스도쿠를 열어 둠
d.get(BASE + '/games/sudoku/')
READY = "document.readyState === 'complete' && !!localStorage.getItem('sudoku_state_v1') && !document.getElementById('board').classList.contains('is-loading')"      # 판이 없으면 열고 조금 뒤에 새 판을 만듦
wait(READY)
MOM_GAME = js("return JSON.parse(localStorage.getItem('sudoku_state_v1')).puzzle")
assert not shown('.site-who'), '게임을 하는 화면에는 이름 단추가 없음'
first = d.current_window_handle
d.switch_to.new_window('tab')
d.get(BASE + '/games/')
wait(f"{VIS}('.site-who')")

# 3) 이름 단추 → 목록 → 다른 아이디 더하기: 빈 칸, 틀린 비밀번호는 엄마 그대로, 맞으면 민수로
click('.site-who')
wait("!!document.querySelector('.acc-sheet[open]')")
assert '엄마' in text('.acc-row.on') and '지금' in text('.acc-row.on') and js("return document.querySelectorAll('.acc-sheet .acc-row').length") == 2
time.sleep(.25)
shot('1_list_phone')
click('.acc-sheet [data-acc=add]')
assert js("return document.activeElement.name") == 'login' and shown('.acc-sheet [data-part=id]')
key(Keys.ENTER)
assert '아이디' in text('.acc-error')
put('login', 'minsu07'); put('pw', 'wrong-pw'); key(Keys.ENTER)
wait("document.querySelector('.acc-error').textContent.includes('비밀번호') && !document.querySelector('.acc-main').disabled")
assert who() == 'mom1' and here() == ['mom1'] and js("return document.querySelector('.acc-sheet [name=pw]').value") == ''
put('pw', 'pw123456'); key(Keys.ENTER)
turned('minsu07')
assert here() == ['minsu07', 'mom1'] and js("return location.pathname") == '/games/'

# 4) 민수에게는 고른 게임만, 전체 공유는 없음. 순서 바꾸기도 그 게임만
wait("document.querySelectorAll('.games .game').length === 3")
assert js("return [...document.querySelectorAll('.games .game')].map(e => e.id.slice(5))") == PICK and not shown('#share-all')
click('#order-btn')
wait("document.querySelectorAll('.game-row').length === 3")
js("document.querySelector('.game-row[data-game=hole] .row-grip').focus()"); key(Keys.ARROW_UP)
click('#order-done')
wait("!!localStorage.getItem('games_order_v1') && !JSON.parse(localStorage.getItem('games_order_v1')).unsent")
order = js("return gamesOrder()")
assert [g for g in order if g in PICK] == ['sudoku', 'hole', 'kkachi'] and sorted(order) == sorted(ALL) and order[1] == 'seogo', order

# 5) 엄마의 스도쿠 판은 치워 둠. 열려 있던 다른 탭도 다시 읽혀 앞사람 판을 덮어쓰지 않음
left = js("return JSON.parse(localStorage.getItem('sudoku_state_v1'))")      # 다시 읽힌 탭이 민수의 새 판을 이미 만들었을 수 있음
assert not left or left['puzzle'] != MOM_GAME, '앞사람의 판이 새 사람에게 남음'
assert json.loads(js("return JSON.parse(localStorage.getItem('accounts_kept')).mom1.sudoku_state_v1"))['puzzle'] == MOM_GAME, '앞사람의 판을 넣어 두지 않음'
second = d.current_window_handle
d.switch_to.window(first)
wait(READY)
KID_GAME = js("return JSON.parse(localStorage.getItem('sudoku_state_v1')).puzzle")
assert KID_GAME != MOM_GAME and js("return game.puzzle") == KID_GAME, '다른 탭에 앞사람의 판이 남음'
d.close()
d.switch_to.window(second)
d.get(BASE + '/games/seogo/')
assert '이 게임을 허락하지 않았어요' in js("return document.body.innerText") and 'Not' not in d.title
shot('2_denied_game')

# 6) 비밀번호를 넣고 엄마로 돌아옴 → 엄마의 판이 그대로. 뒤로가기는 목록으로
size(1280, 900)
d.get(BASE + '/games/')
wait(f"{VIS}('.site-who')")
click('.site-who')
wait("!!document.querySelector('.acc-sheet.is-drop[open]')")
time.sleep(.25)
shot('3_list_pc')
click('.acc-go[data-id=mom1]')
assert '엄마님으로 바꾸기' in text('#acc-title') and not shown('.acc-sheet [data-part=id]') and js("return document.activeElement.name") == 'pw'
shot('4_password_pc')
assert js("return window.ledgerBack()") is True and shown('.acc-row.on') and js("return window.appBusy()") is True
click('.acc-go[data-id=mom1]')
put('pw', 'pw123456'); key(Keys.ENTER)
turned('mom1')
assert js("return JSON.parse(localStorage.getItem('sudoku_state_v1')).puzzle") == MOM_GAME != KID_GAME
wait("document.querySelectorAll('.games .game').length === 9")

# 7) YeYe홈: 인사말의 '아이디 바꾸기'와 설정의 계정. 가계부가 없는 민수로 바꿔도 홈은 그대로 열림. 앱 다리도 부름
size(390, 844)
app = cdp('Page.addScriptToEvaluateOnNewDocument', {'source': "window.CALLS = JSON.parse(sessionStorage.getItem('calls') || '[]'); window.LedgerApp = {version: () => '1.78'}; for (const f of ['loggedOut', 'loggedIn', 'dutyChanged', 'refreshBar']) window.LedgerApp[f] = () => { CALLS.push(f); sessionStorage.setItem('calls', JSON.stringify(CALLS)); };"})['identifier']
d.get(BASE + '/yeye/')
wait(f"{VIS}('#acc-open')")
wait("document.getElementById('greet-date').textContent.length > 0")
time.sleep(.3)
shot('5_home_phone')
assert js("const a = document.getElementById('greet-date').getBoundingClientRect(), b = document.getElementById('acc-open').getBoundingClientRect(); return b.right <= innerWidth && (b.left >= a.right || b.top >= a.bottom)")
click('#acc-open')
wait(f"{VIS}('.acc-sheet .acc-go[data-id=minsu07]')")
click('.acc-sheet [data-acc=close]')
wait("!document.querySelector('.acc-sheet[open]')")
js("window.appOpenSettings()")
wait(f"{VIS}('#acc-rows .acc-go[data-id=minsu07]')")
assert '엄마' in text('#who') and shown('#logout') and shown('#acc-rows [data-acc=add]')
js("document.getElementById('acc-rows').scrollIntoView({block: 'center'})")
shot('6_settings_phone')
click('#acc-rows .acc-go[data-id=minsu07]')
assert '민수님으로 바꾸기' in text('#acc-title') and not shown('.acc-sheet [data-acc=back]')
js("sessionStorage.removeItem('calls'); window.CALLS.length = 0")
put('pw', 'pw123456'); key(Keys.ENTER)
turned('minsu07')
assert js("return JSON.parse(sessionStorage.getItem('calls')).slice(0, 4)") == ['loggedOut', 'loggedIn', 'dutyChanged', 'refreshBar']
assert js("return location.pathname + location.hash") == '/yeye/'
wait("document.getElementById('app') && !document.getElementById('app').hidden")
wait("(JSON.parse(localStorage.getItem('home_cache') || '{}'), document.body.innerText).includes('민수')")
assert js("return JSON.parse(localStorage.getItem('sudoku_state_v1')).puzzle") == KID_GAME

# 8) 새 아이디가 쓸 수 없는 화면에서 바꾸면 홈으로. 막힌 화면을 바로 열어도 '아이디 바꾸기'로 돌아올 수 있음
d.get(BASE + '/board/')
wait(f"{VIS}('#board-denied button')")
shot('7_denied_board_phone')
click('#board-denied button')
wait(f"{VIS}('.acc-sheet .acc-go[data-id=mom1]')")
click('.acc-sheet .acc-go[data-id=mom1]')
put('pw', 'pw123456'); key(Keys.ENTER)
turned('mom1')
d.get(BASE + '/board/')
wait(f"{VIS}('.site-who')")
click('.site-who')
wait(f"{VIS}('.acc-sheet .acc-go[data-id=minsu07]')")
click('.acc-sheet .acc-go[data-id=minsu07]')
put('pw', 'pw123456'); key(Keys.ENTER)
turned('minsu07')
wait("location.pathname === '/yeye/'")
cdp('Page.removeScriptToEvaluateOnNewDocument', {'identifier': app})

# 9) 목록에서 빼기: 창에서 빼면 설정의 목록에서도 빠짐
d.get(BASE + '/yeye/')
wait(f"{VIS}('#acc-open')")
click('#acc-open')
wait(f"{VIS}('.acc-sheet .acc-x[data-id=mom1]')")
click('.acc-sheet .acc-x[data-id=mom1]')
assert here() == ['minsu07'] and not shown('.acc-sheet .acc-go[data-id=mom1]')
click('.acc-sheet [data-acc=close]')

# 10) 대시보드: 고른 게임만. 관리자로 바꾸면 관리 화면의 로그인 키까지 관리자의 것
size(1280, 900)
d.get(BASE + '/')
wait("document.querySelectorAll('#games-body .game-row').length === 3")
click('.site-who')
wait(f"{VIS}('.acc-sheet [data-acc=add]')")
click('.acc-sheet [data-acc=add]')
put('login', OWNER['login_id']); put('pw', common.OWNER_PASSWORD); key(Keys.ENTER)
turned(OWNER['login_id'])
wait("document.querySelectorAll('#games-body .game-row').length === 9")
assert accounts.user_for_token(js("return localStorage.getItem('admin_token')"))['login_id'] == OWNER['login_id']

# 11) 관리자 페이지: 그림을 눌러 하나씩, 빨리 여러 개를 눌러도 모두 저장, '모든 게임'
picked = lambda uid: next(p for p in accounts.people()['members'] if p['id'] == uid)['games']
def until(check, why):
    end = time.time() + 6
    while time.time() < end:
        if check():
            return
        time.sleep(.05)
    raise AssertionError(why)
d.get(BASE + '/admin/')
box = lambda uid, g: f'input[data-user="{uid}"][data-game="{g}"]'
wait(f"!!document.querySelector('{box(mom, 'hole')}')")
assert js("return document.querySelector(arguments[0]).checked", f'input[data-games-all][data-user="{mom}"]') and not js("return document.querySelector(arguments[0]).checked", box(kid, 'seogo'))
wait("[...document.querySelectorAll('.tile img')].every(i => i.complete && i.naturalWidth > 0)")
js("document.querySelector(arguments[0]).closest('.user-games').scrollIntoView({block: 'center'})", box(kid, 'hole'))
shot('8_admin_pc')
js("for (const s of arguments[0]) document.querySelector(s).click()", [box(mom, 'seogo'), box(mom, 'blackbell'), box(mom, 'minicar')])
until(lambda: picked(mom) == [g for g in ALL if g not in ('seogo', 'blackbell', 'minicar')], f'엄마의 게임: {picked(mom)}')
wait("document.body.innerText.includes('9개 중 6개')")
d.refresh()
wait(f"!!document.querySelector('{box(mom, 'hole')}') && !document.querySelector('{box(mom, 'seogo')}').checked && document.querySelector('{box(mom, 'hole')}').checked")
js("document.querySelector(arguments[0]).click()", f'input[data-games-all][data-user="{mom}"]')
until(lambda: picked(mom) is None, '모든 게임')
js("document.querySelector(arguments[0]).focus()", box(kid, 'seogo')); key(Keys.SPACE)
until(lambda: picked(kid) == ['sudoku', 'seogo', 'kkachi', 'hole'], '자판으로 고르기')
wait(f"document.activeElement.matches('{box(kid, 'seogo')}')")
size(390, 844)
js("document.querySelector(arguments[0]).closest('.user-games').scrollIntoView({block: 'center'})", box(kid, 'hole'))
time.sleep(.2)
shot('9_admin_phone')
assert fits()[0] <= fits()[1], fits()

# 12) 넘치지 않는지: 이름이 가장 긴 사람으로 여러 화면을 좁은 휴대폰·휴대폰·태블릿·PC에서 (위쪽 바의 단추끼리 겹치지도 않음)
for path in ('/', '/board/', '/games/', '/yeye/', '/ledger/', '/admin/', '/duty/', '/memo/'):
    size(1280, 900)
    d.get(BASE + path)
    wait("document.readyState === 'complete'")
    has_button = js("return !!document.querySelector('.site-who')")
    if has_button:
        wait("document.querySelector('.site-who').textContent.includes('가나다')")
    for w in (320, 390, 768, 1024, 1280):
        size(w, 844)
        time.sleep(.12)
        sw, iw = fits()
        assert sw <= iw, (path, w, sw, iw)
        if has_button and shown('.site-who'):
            over = js("""const b = document.querySelector('.site-who').getBoundingClientRect(), bad = [];
                if (b.left < 0 || b.right > innerWidth + .5) bad.push('밖으로 나감 ' + b.left + '~' + b.right);
                for (const e of document.querySelectorAll('.site-top button, .site-top a, .topbar button, .topbar a')) {
                    if (e.matches('.site-who') || !e.getClientRects().length) continue;
                    const r = e.getBoundingClientRect();
                    if (Math.min(r.right, b.right) - Math.max(r.left, b.left) > 1 && Math.min(r.bottom, b.bottom) - Math.max(r.top, b.top) > 1) bad.push(e.className || e.id);
                } return bad""")
            if over:
                shot('bad')
            assert not over, (path, w, over)
        if path == '/' and w < 500:      # 위젯을 편집하는 동안 ('기본값'이 더 생김)
            click('#layout-edit')
            time.sleep(.12)
            assert fits()[0] <= w and shown('#layout-reset') and not shown('.site-who'), ('편집', w, fits())
            click('#layout-edit')
            assert shown('.site-who') and not shown('#admin-btn')
        if w in (390, 1280):
            shot(f"top_{path.strip('/') or 'dashboard'}_{w}")

# 13) 어두운 화면
size(390, 844)
js("localStorage.setItem('theme', 'dark')")
d.get(BASE + '/yeye/')
wait(f"{VIS}('#acc-open')")
click('#acc-open')
wait(f"{VIS}('.acc-sheet .acc-row')")
time.sleep(.25)
shot('10_dark_phone')

# 14) 이 아이디 로그아웃 → 이름 단추가 사라지고, 목록에는 남아 있음
js("localStorage.setItem('theme', 'light')")
d.get(BASE + '/games/')
wait(f"{VIS}('.site-who')")
click('.site-who')
wait(f"{VIS}('.acc-sheet [data-acc=out]')")
click('.acc-sheet [data-acc=out]')
wait("location.pathname === '/board/' && document.readyState === 'complete'")
assert who() is None and here()[0] == OWNER['login_id'] and not shown('.site-who')
assert js("return localStorage.getItem('admin_token')") is None

errors = [e['message'] for e in d.get_log('browser') if e['level'] == 'SEVERE' and not any(t in e['message'] for t in ('401', '403', 'favicon', 'net::ERR'))]
assert not errors, errors
d.quit()
srv.shutdown()
print('OK')
