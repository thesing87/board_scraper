"""게임 목록의 순서 바꾸기와 카드 크기 (games.js): ⋮⋮를 손가락으로, 줄을 마우스로, 화살표로 옮기기 → '완료'하면 계정에 저장, 다른 기기와 대시보드도 같은 순서
→ '처음대로', 앱의 뒤로가기, 연결이 끊겼을 때, 보내기 전에 떠났을 때, 새로 생긴 게임 → 크게·작게는 이 기기에만"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import base64, socket, tempfile, threading, time
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
import storage, web_server, accounts, user_prefs
from selenium.webdriver import Chrome, ActionChains
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.chrome.options import Options

storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
o = Options()
for a in ['--headless=new', '--window-size=390,800', '--hide-scrollbars', '--disable-direct-composition']:
    o.add_argument(a)
o.set_capability('goog:loggingPrefs', {'browser': 'ALL'})
d = Chrome(options=o)
js, cdp = d.execute_script, d.execute_cdp_cmd
FIRST = ['sudoku', 'seogo', 'kkachi', 'bagknight', 'submarine', 'minicar', 'skyisle', 'hole', 'blackbell']
CARDS = "[...document.querySelectorAll('.games .game')].map(e => e.id.slice(5))"
ROWS = "[...document.querySelectorAll('.game-row')].map(e => e.dataset.game)"
SHOTS = common.shot_dir('games_order')


def wait(cond, sec=8):
    end = time.time() + sec
    while time.time() < end:
        if js('return ' + cond):
            return
        time.sleep(.03)
    raise AssertionError(f'기다려도 안 됨: {cond} · {js("return " + CARDS)}')


def opened(path='/games/'):
    d.get(BASE + path)
    wait("!!document.querySelector('.game-slot') && !!document.querySelector('[data-size][aria-pressed=true]')" if path == '/games/' else "document.querySelectorAll('#games-body .game-row').length === 9")


def settled():
    """계정에서 받은 순서까지 들어옴 (이 기기 값에 unsent가 없음)"""
    wait("!!localStorage.getItem('games_order_v1') && !JSON.parse(localStorage.getItem('games_order_v1')).unsent")


def click(sel):
    ActionChains(d).click(d.find_element('css selector', sel)).perform()


def mid(sel):
    return js("const r = document.querySelector(arguments[0]).getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]", sel)


def touch(kind, x=0, y=0):
    cdp('Input.dispatchTouchEvent', {'type': kind, 'touchPoints': [{'x': x, 'y': y}] if kind != 'touchEnd' else []})


def grip(game):
    return f'.game-row[data-game={game}] .row-grip'


def finger(game, to, steps=8, hold=0):
    """⋮⋮를 손가락으로 끌어 to 줄의 자리로"""
    (x, y), (_, ty) = mid(grip(game)), mid(f'.game-row[data-game={to}]')
    touch('touchStart', x, y)
    for i in range(1, steps + 1):
        touch('touchMove', x, y + (ty - y) * i / steps)
    if hold:
        time.sleep(hold)
    return lambda: touch('touchEnd')


def shot(name):
    with open(os.path.join(SHOTS, name + '.png'), 'wb') as f:
        f.write(base64.b64decode(cdp('Page.captureScreenshot', {'format': 'png'})['data']))


def saved():
    return user_prefs.get(uid, ['games_order']).get('games_order')


common.member_login(d, BASE, 'member1', ['games', 'board'])
with accounts._db() as conn:
    uid = conn.execute("SELECT id FROM ledger_users WHERE login_id = 'member1'").fetchone()['id']
try:
    # ---- 처음: 원래 순서, 크게. 게임마다 상태는 한 번만 물음
    opened(); settled()
    assert js('return ' + CARDS) == FIRST and saved() is None
    time.sleep(.5)
    assert js("return performance.getEntriesByType('resource').filter(e => e.name.includes('/api/games/seogo')).length") == 1
    assert js("return document.documentElement.scrollWidth <= innerWidth")
    assert js("return !appBusy()")
    shot('1-big')

    # ---- 손가락: 아래쪽 게임을 둘째 자리로. 끄는 동안 줄이 손가락을 따라감
    click('#order-btn')
    assert js('return ' + ROWS) == FIRST and js("return appBusy()")
    assert js("return [...document.querySelectorAll('.game-slot')].every(e => !e.offsetHeight) && document.getElementById('order-reset').disabled")
    assert js("return document.querySelector('.game-rows').getBoundingClientRect().bottom <= innerHeight")      # 아홉 줄이 한 화면에
    up = finger('skyisle', 'seogo', hold=.25)
    want = ['sudoku', 'skyisle', 'seogo', 'kkachi', 'bagknight', 'submarine', 'minicar', 'hole', 'blackbell']
    assert js('return ' + ROWS) == want
    assert js("return document.querySelectorAll('.lifted').length") == 1
    shot('2-drag')
    up(); time.sleep(.1)
    assert js("return !document.querySelector('.lifted') && document.querySelector('[data-game=skyisle]').style.transform === ''")
    assert js('return ' + ROWS) == want and not js("return document.getElementById('order-reset').disabled")
    # ⋮⋮가 아닌 곳을 손가락으로 끌면 옮기지 않음 (화면 넘기기)
    x, y = mid('.game-row[data-game=minicar] span')
    touch('touchStart', x, y); touch('touchMove', x, y - 90); touch('touchMove', x, y - 180); touch('touchEnd')
    assert js('return ' + ROWS) == want
    click('#order-done'); settled()
    assert saved() == want and js('return ' + CARDS) == want and js("return !appBusy() && !document.querySelector('.games.ordering')")
    assert js("return document.activeElement.id") == 'order-btn'
    print('FINGER SAVE OK')

    # ---- 새로고침, 다른 기기(이 기기에 둔 것이 없음), 대시보드도 같은 순서
    opened()
    assert js('return ' + CARDS) == want
    js("localStorage.clear()"); opened(); settled()
    assert js('return ' + CARDS) == want
    js("localStorage.clear()"); opened('/')
    wait("document.querySelectorAll('#games-body .game-row')[1].getAttribute('href') === '/games/skyisle/'")
    assert js("return [...document.querySelectorAll('#games-body .game-row')].map(e => e.getAttribute('href').split('/')[2])") == want
    print('SAME EVERYWHERE OK')

    # ---- 마우스는 줄 어디든, 화살표로도. 앱의 뒤로가기는 순서 바꾸기부터 끝내고 저장
    opened(); settled(); click('#order-btn')
    a = d.find_element('css selector', '.game-row[data-game=sudoku] span')
    ActionChains(d, duration=60).move_to_element(a).click_and_hold().move_by_offset(0, 80).move_by_offset(0, 75).release().perform()
    want = ['skyisle', 'seogo', 'sudoku', 'kkachi', 'bagknight', 'submarine', 'minicar', 'hole', 'blackbell']
    assert js('return ' + ROWS) == want, js('return ' + ROWS)
    js("document.querySelector(arguments[0]).focus()", grip('minicar'))
    ActionChains(d).send_keys(Keys.ARROW_UP, Keys.ARROW_UP, Keys.ARROW_DOWN).perform()
    want = ['skyisle', 'seogo', 'sudoku', 'kkachi', 'bagknight', 'minicar', 'submarine', 'hole', 'blackbell']
    assert js('return ' + ROWS) == want and js("return document.activeElement.closest('.game-row').dataset.game") == 'minicar'
    js("document.querySelector(arguments[0]).focus()", grip('skyisle'))
    ActionChains(d).send_keys(Keys.ARROW_UP).perform()      # 맨 위에서 더 위로는 그대로
    assert js('return ' + ROWS) == want
    assert js("return window.ledgerBack()") is True
    settled()
    assert saved() == want and js('return ' + CARDS) == want and js("return !(window.ledgerBack && window.ledgerBack())")
    print('MOUSE KEYS BACK OK')

    # ---- 굵은 테두리는 바뀐 순서에서 맨 위의 하던 게임에
    js("for (const g of ['kkachi', 'sudoku']) document.getElementById('game-' + g).classList.add('going')")
    click('#order-btn'); finger('kkachi', 'skyisle')(); click('#order-done')
    assert js("return [...document.querySelectorAll('.game.ybox')].map(e => e.id)") == ['game-kkachi']
    settled()

    # ---- 처음대로
    click('#order-btn'); click('#order-reset')
    assert js('return ' + ROWS) == FIRST and js("return document.getElementById('order-reset').disabled")
    click('#order-done'); settled()
    assert saved() == FIRST and js('return ' + CARDS) == FIRST
    print('RING RESET OK')

    # ---- 연결이 끊기면 이 기기에 두고 알리고, 다음에 열 때 계정에 (계정의 옛 순서로 덮지 않음)
    js("window.realFetch = fetch; window.fetch = (u, o) => String(u).includes('/api/prefs') ? Promise.reject(new Error('x')) : realFetch(u, o)")
    click('#order-btn'); finger('submarine', 'sudoku')(); click('#order-done')
    want = ['submarine', 'sudoku', 'seogo', 'kkachi', 'bagknight', 'minicar', 'skyisle', 'hole', 'blackbell']
    wait("(document.querySelector('.nav-toast') || {textContent: ''}).textContent.includes('이 기기에만')")
    assert saved() == FIRST and js('return ' + CARDS) == want
    opened(); settled()
    assert js('return ' + CARDS) == want and saved() == want
    # '완료'를 누르지 않고 떠나도 남음
    click('#order-btn'); finger('skyisle', 'submarine')()
    want = ['skyisle'] + [g for g in want if g != 'skyisle']
    opened('/')
    wait("!JSON.parse(localStorage.getItem('games_order_v1')).unsent")
    assert saved() == want and js("return document.querySelector('#games-body .game-row').getAttribute('href')") == '/games/skyisle/'
    # 순서를 저장한 뒤에 생긴 게임은 맨 뒤에, 없어진 게임과 겹친 이름은 뺌
    user_prefs.put(uid, 'games_order', ['minicar', 'gone', 'seogo', 'minicar'])
    opened(); wait(CARDS + "[0] === 'minicar'")
    assert js('return ' + CARDS) == ['minicar', 'seogo', 'sudoku', 'kkachi', 'bagknight', 'submarine', 'skyisle', 'hole', 'blackbell']
    print('OFFLINE LEAVE NEW OK')

    # ---- 낮은 화면(가로로 든 휴대폰): 끝으로 끌고 있으면 화면이 따라 넘어가 맨 아래까지
    d.set_window_size(740, 360); opened(); settled(); click('#order-btn')
    x, y = mid(grip('minicar'))
    touch('touchStart', x, y); touch('touchMove', x, y + 60); touch('touchMove', x, 352)
    wait(ROWS + "[8] === 'minicar'")
    assert js("return scrollY > 0")
    touch('touchEnd'); click('#order-done'); settled()
    assert saved()[-1] == 'minicar'
    print('EDGE SCROLL OK')

    # ---- 크게·작게: 이 기기에만 남고, 휴대폰은 두 칸
    d.set_window_size(390, 800); opened(); settled()
    columns = "return new Set([...document.querySelectorAll('.game-slot')].map(e => Math.round(e.getBoundingClientRect().left))).size"
    assert js(columns) == 1
    click('[data-size=small]')
    assert js(columns) == 2 and js("return document.documentElement.scrollWidth <= innerWidth")
    assert js("return [...document.querySelectorAll('.game-slot')].filter(e => e.getBoundingClientRect().bottom <= innerHeight).length") >= 4
    assert user_prefs.get(uid).keys() == {'games_order'}
    opened(); settled()
    assert js(columns) == 2 and js("return document.querySelector('[data-size=small]').getAttribute('aria-pressed')") == 'true'
    shot('3-small')
    js("siteTheme.set('dark')"); time.sleep(.3); shot('4-small-dark')
    click('#order-btn'); time.sleep(.2); shot('5-order-dark'); click('#order-done')
    js("siteTheme.set('light')")
    d.set_window_size(1280, 900); time.sleep(.3)
    assert js(columns) >= 4
    shot('6-pc-small')
    click('[data-size=big]'); time.sleep(.2); assert js(columns) == 2
    shot('7-pc-big')
    click('#order-btn'); time.sleep(.2); shot('8-pc-order')
    print('SIZE OK')
    bad = [e['message'] for e in d.get_log('browser') if e['level'] == 'SEVERE' and 'favicon' not in e['message']]
    assert not bad, bad
    print('모두 OK')
except BaseException:
    shot('fail')
    raise
finally:
    d.quit()
    srv.shutdown()
