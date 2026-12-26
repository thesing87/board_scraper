"""주유비 화면 (/fuel/): 등록, 지도와 순위, 지역, 변동 기록, 설정, 뒤로 가기, 어두운 화면. 오피넷과 지도 그림은 가짜 (fake_opinet).
찍은 화면은 tests/_shots/fuel/"""
import base64, os, pathlib, socket, sys, tempfile, threading, time
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.stdout.reconfigure(encoding='utf-8')
import common
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', OPINET_API_KEY='')
from datetime import date, timedelta
import storage, web_server, fuel
import fake_opinet as fake
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
o = Options()
for a in ['--headless=new', '--window-size=1280,900', '--hide-scrollbars']:
    o.add_argument(a)
o.set_capability('goog:loggingPrefs', {'browser': 'ALL'})
d = Chrome(options=o)
js, cdp = d.execute_script, d.execute_cdp_cmd
SHOTS = pathlib.Path(common.shot_dir('fuel'))


def wait(fn, what, sec=8):
    end = time.time() + sec
    while time.time() < end:
        try:
            if fn():
                return
        except Exception:
            pass
        time.sleep(.05)
    raise AssertionError(f'기다려도 안 됨: {what}\n' + '\n'.join(e['message'] for e in d.get_log('browser')[-5:]))


def shot(name):
    time.sleep(.3)
    (SHOTS / f'{name}.png').write_bytes(base64.b64decode(cdp('Page.captureScreenshot', {'format': 'png', 'captureBeyondViewport': False})['data']))


text = lambda sel: js("const e = document.querySelector(arguments[0]); return e ? e.innerText.replace(/\\s+/g, ' ').trim() : null", sel)
texts = lambda sel: js("return [...document.querySelectorAll(arguments[0])].map(e => e.innerText.replace(/\\s+/g, ' ').trim())", sel)
shown = lambda sel: js("const e = document.querySelector(arguments[0]); return !!e && e.getClientRects().length > 0", sel)
click = lambda sel: js("const e = document.querySelector(arguments[0]); if (!e || e.disabled) throw new Error('없음 ' + arguments[0]); e.scrollIntoView({block: 'center'}); e.click()", sel)
fits = lambda: js("return document.documentElement.scrollWidth <= innerWidth")
put = lambda sel, v: js("const e = document.querySelector(arguments[0]); e.value = arguments[1]; e.dispatchEvent(new Event('input', {bubbles: true})); e.dispatchEvent(new Event('change', {bubbles: true}))", sel, v)


def size(w, h):
    cdp('Emulation.setDeviceMetricsOverride', {'width': w, 'height': h, 'deviceScaleFactor': 2, 'mobile': False})


def drag(sel, dx, dy):
    """손가락으로 끌기 (진짜 터치)"""
    x, y = js("const e = document.querySelector(arguments[0]); e.scrollIntoView({block: 'center'}); const r = e.getBoundingClientRect(); return [r.left + r.width * .3, r.top + r.height * .75]", sel)
    cdp('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': x, 'y': y}]})
    for k in range(1, 6):
        cdp('Input.dispatchTouchEvent', {'type': 'touchMove', 'touchPoints': [{'x': x + dx * k / 5, 'y': y + dy * k / 5}]})
    cdp('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})


def tap(sel):
    x, y = js("const r = document.querySelector(arguments[0]).getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]", sel)
    cdp('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': x, 'y': y}]})
    cdp('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})


try:
    size(390, 844)
    # 로그인 전 → 안내, 가입 창으로 가는 링크
    d.get(BASE + '/fuel/')
    wait(lambda: shown('#need-login'), '로그인 안내')
    assert js("return document.getElementById('need-login-link').getAttribute('href')") == '/board/?next=/fuel/'
    assert js("return fetch('/api/fuel/tile/12/3493/1590.png').then(r => r.status)") == 401
    # 기능이 없는 회원
    common.member_login(d, BASE, 'nofuel', ['ev'])
    d.get(BASE + '/fuel/')
    wait(lambda: '꺼져 있어요' in text('#need-login-title'), '기능 꺼짐')
    assert js("return fetch('/api/fuel/tile/12/3493/1590.png').then(r => r.status)") == 403
    # 키가 없음
    common.member_login(d, BASE, 'driver1', ['ev', 'charger', 'fuel', 'board', 'memes'])
    d.get(BASE + '/fuel')
    assert d.current_url == BASE + '/fuel/'
    wait(lambda: shown('#need-key'), '키 안내')
    assert not shown('#home') and fits()
    shot('0-key')
    print('GATE OK')

    fake.install()
    cdp('Emulation.setGeolocationOverride', {'latitude': fake.HOME[0], 'longitude': fake.HOME[1], 'accuracy': 20})
    cdp('Browser.grantPermissions', {'origin': BASE, 'permissions': ['geolocation']})
    d.get(BASE + '/fuel/')
    wait(lambda: shown('#home') and '골라' in text('#look-msg') or '고르거나' in (text('#look-msg') or ''), '처음 화면')
    assert text('.site-nav button.is-current') and '주유비' in text('.site-nav button.is-current'), text('.site-nav')
    assert not shown('#map') and '등록하면' in text('#spots')
    shot('1-empty')

    # 지금 여기 → 지도와 순위
    click('[data-here]')
    wait(lambda: len(texts('.st')) == 5, '지금 여기 순위')
    assert text('#look-title') == '지금 여기 둘레 3km' and '1,648원' in text('#avg') and '수원시 영통구' in text('#avg')
    assert '가나주유소' in texts('.st')[0] and '예시로 101' in texts('.st')[0] and '평균보다 59원 싸요' in texts('.st')[0] and '길찾기' in texts('.st')[0], texts('.st')[0]
    assert js("return document.querySelector('.st a.go').href").startswith('https://map.kakao.com/link/to/')
    wait(lambda: js("return [...document.querySelectorAll('.tiles img')].length > 3 && [...document.querySelectorAll('.tiles img')].every(i => i.style.opacity === '1')"), '지도 그림')
    pins = texts('.pin')
    assert pins[0] == '1,589' and len(pins) == 7 and '' in pins, pins      # 겹치는 파하주유소는 점으로
    click('#more')
    assert len(texts('.st')) == 7
    click('[data-sort=dist]')
    assert '파하주유소' in texts('.st')[0], texts('.st')[0]
    click('[data-sort=price]')
    assert fits()
    shot('2-here')

    # 지도: 끌면 움직이고, 휙 끈 뒤에도 바로 눌림. 값 표시를 누르면 카드
    at = lambda: js("return [map.at.lat, map.at.lon, map.z]")
    before = at()
    drag('#map .pane', 90, 60)
    wait(lambda: at()[0] > before[0] and at()[1] < before[1], '지도 끌기')
    js("map.show(...st.look.center, st.look.radius)")
    time.sleep(.3)
    tap('.pin[data-id=A0000002]')
    wait(lambda: '마바주유소' in (text('.map .card') or ''), '지도에서 고름')
    wait(lambda: '전화' in text('.st[data-id=A0000002] .acts'), '고른 주유소의 전화')
    click('.zoom button')
    wait(lambda: at()[2] > before[2] + .3, '크게')
    drag('#map .pane', -160, -90)
    tap('.zoom button + button')
    z = at()[2]
    wait(lambda: at()[2] <= z, '휙 끈 뒤 단추')
    shot('3-map-pick')
    print('LOOK OK')

    # 등록 창: 지금 여기로, 알림
    click('#add-open')
    wait(lambda: js("return document.getElementById('add').open"), '등록 창')
    assert js("return [...document.querySelectorAll('#add [aria-pressed=true]')].map(b => b.textContent)") == ['둘레에서 가장 싼 곳', '🏠 집', '3km']
    click('#add-here')
    wait(lambda: abs(js("return addMap.at.lat") - fake.HOME[0]) < .0002, '지금 여기로')
    js("document.getElementById('add-alert').click()")
    assert js("return document.getElementById('add-target').value") == '1580'
    shot('4-add')
    click('#add-form [type=submit]')
    wait(lambda: not js("return document.getElementById('add').open") and len(texts('.spot')) == 1, '집 등록')
    wait(lambda: text('#look-title') == '집 둘레 3km', '집 둘레를 보임')
    assert js("return location.hash") == '' and '🔔' in text('.spot') and '1,589원' in text('.spot'), text('.spot')
    # 뒤로 가기로 닫힘
    click('#add-open')
    wait(lambda: js("return document.getElementById('add').open"), '다시 열기')
    d.back()
    wait(lambda: not js("return document.getElementById('add').open"), '뒤로 가기로 닫기')
    # 회사: 주유소 이름으로 자리 찾기 / 직접 쓰기
    click('#add-open')
    wait(lambda: js("return document.getElementById('add').open"), '다시 열기')
    assert js("return document.querySelector('[data-name=label] [aria-pressed=true]').textContent") == '🏢 회사'
    put('#add-q', '사아'); click('#add-find')
    wait(lambda: '사아주유소' in text('#add-found'), '이름으로 찾기')
    click('#add-found button')
    lat, lon = fuel.from_katec(*fake.place('A0000004'))
    wait(lambda: abs(js("return addMap.at.lat") - lat) < .0002 and abs(js("return addMap.at.lon") - lon) < .0002, '지도가 옮겨짐')
    click('[data-name=radius] [data-v="1000"]')
    click('#add-form [type=submit]')
    wait(lambda: len(texts('.spot')) == 2 and '회사' in texts('.spot')[1], '회사 등록')
    # 단골 주유소
    click('#add-open')
    wait(lambda: js("return document.getElementById('add').open"), '다시 열기')
    click('[data-name=kind] [data-v=station]')
    assert shown('#add-map') and not shown('#add-radius') and not shown('#add-name') and '원 안(5km)' in text('#add-find-lab')
    click('#add-form [type=submit]')
    assert '골라 주세요' in text('#add-msg')
    # 이름을 비우면 둘레의 주유소 모두, 가까운 순
    click('#add-find')
    wait(lambda: len(texts('#add-found button')) == 7, '이름 없이 찾기')
    put('#add-q', '없는주유소'); click('#add-find')
    wait(lambda: '둘레 5km에는 없어요' in text('#add-found'), '없는 이름')
    put('#add-q', '다라셀프'); click('#add-find')
    wait(lambda: '다라셀프' in text('#add-found'), '찾기')
    click('#add-found button')
    shot('5-add-station')
    click('#add-form [type=submit]')
    wait(lambda: len(texts('.spot')) == 3 and '단골' in texts('.spot')[2], '단골 등록')
    wait(lambda: '★ 1,612' in texts('.pin'), '단골은 별표')
    print('ADD OK')

    # 지역 전체
    click('[data-region]')
    wait(lambda: js("return document.getElementById('sido').options.length") == 3, '시도')
    put('#sido', '02')
    wait(lambda: js("return document.getElementById('sigun').options.length") == 3, '시군구')
    put('#sigun', '0204')
    wait(lambda: text('#look-title') == '수원시 영통구 전체' and len(texts('.st')) == 5, '지역 순위')
    assert not shown('#sort') and '수원시 영통구 전체 ▾' in texts('.chip')
    shot('6-region')
    d.refresh()
    wait(lambda: text('#look-title') == '수원시 영통구 전체', '새로 열어도 보던 지역')
    # 기름을 바꾸면 모두 바뀌고 기억함
    click('[data-prod=D047]')
    wait(lambda: '1,489원' in (texts('.st') or [''])[0] and '1,489원' in texts('.spot')[0], '경유')
    click('[data-prod=K015]')
    wait(lambda: '주유소가 없어요' in text('#look-msg') and 'LPG' in texts('.spot')[0], 'LPG 없음')
    assert fits()
    click('[data-prod=B027]')
    wait(lambda: '1,589원' in texts('.spot')[0], '휘발유')
    print('REGION OK')

    # 변동 기록: 한 달 치를 넣고 봄
    sid = js("return st.home.spots[0].id")
    ago = lambda n: (date.today() - timedelta(days=n)).isoformat()
    CHANGE = [(33, 1627, 2), (27, 1631, 2), (23, 1624, 2), (19, 1618, 1), (15, 1612, 1), (12, 1601, 1), (8, 1604, 2), (5, 1599, 2), (1, 1593, 1)]
    with storage._db() as conn, conn:
        for n, price, k in CHANGE:
            conn.execute("INSERT INTO fuel_history VALUES(?, 'B027', ?, ?, ?)", (f's{sid}', ago(n), price, f'A000000{k}'))
        for n in range(1, 34):
            conn.execute("INSERT INTO fuel_history VALUES('g0204', 'B027', ?, ?, NULL)", (ago(n), 1648 + round(n * .8)))
        for n, price in [(20, 1622), (9, 1615)]:
            conn.execute("INSERT INTO fuel_history VALUES(?, 'B027', ?, ?, 'A0000004')", (f's{sid + 1}', ago(n), price))
        conn.execute("INSERT INTO fuel_history VALUES('uA0000003', 'B027', ?, 1615, 'A0000003')", (ago(3),))
    d.get(BASE + '/fuel/')
    wait(lambda: '▼ 4' in (texts('.spot') or [''])[0] and len(js("return document.querySelectorAll('.spot svg')")) == 3, '작은 선과 어제와의 차이')
    click('[data-spot]')
    click('.spot')
    wait(lambda: shown('#hist') and shown('#chart svg'), '변동 기록')
    assert not shown('#home') and text('#hist-name') == '집 둘레 3km · 휘발유' and text('#hist-price') == '1,589원' and text('#hist-diff') == '한 달 전보다 ▼ 38원', text('#hist-diff')
    assert text('#ins') == '지금이 한 달 중 가장 싸요' and not shown('#since')
    assert len(texts('.log')) == 5 and texts('.log')[0].split(' ', 1)[1] == '가나주유소 ▼ 4 1,589원', texts('.log')[0]
    click('#log-more')
    assert len(texts('.log')) == 9
    js("window.scrollTo(0, 0)"); time.sleep(.2)
    x, y = js("const r = document.querySelector('#chart svg').getBoundingClientRect(); return [r.left + r.width * .5, r.top + 60]")
    cdp('Input.dispatchMouseEvent', {'type': 'mouseMoved', 'x': x, 'y': y})
    wait(lambda: '평균' in text('#tip'), '그래프를 짚으면 그날 값')
    assert fits()
    shot('7-hist')
    cdp('Input.dispatchMouseEvent', {'type': 'mouseMoved', 'x': 5, 'y': 5})
    click('[data-range="365"]')
    wait(lambda: shown('#since') and '기록하고 있어요' in text('#since') and '기록한 뒤로' in text('#ins'), '일 년은 아직 모자람')
    click('[data-range="7"]')
    wait(lambda: '한 주 전보다' in text('#hist-diff'), '한 주')
    # 설정: 이름과 알림
    put('#set-name', '우리집'); put('#set-target', '1590')
    click('#set-form [type=submit]')
    wait(lambda: '우리집' in text('#hist-name'), '이름 바꾸기')
    js("document.getElementById('set-alert').click()")
    click('#set-form [type=submit]')
    wait(lambda: js("return st.home.spots[0].alert") == 0, '알림 끄기')
    d.back()
    wait(lambda: shown('#home') and not shown('#hist'), '뒤로 가기')
    # 기록이 하루뿐인 곳은 켠 날부터라고 알려 줌, 주소로 바로 열기
    with storage._db() as conn, conn:
        conn.execute("DELETE FROM fuel_history WHERE scope = ?", (f's{sid + 1}',))
    d.get(BASE + f'/fuel/#h{sid + 1}'); d.refresh()
    wait(lambda: shown('#hist') and '회사' in text('#hist-name') and '아직 바뀐 날이 없어요' in text('#log') and shown('#since'), '하루뿐인 기록')
    # 평균은 전부터 있으면 그 날부터 그림 (선이 거꾸로 서지 않게)
    assert js("return st.chart.days") == 30 and js("return document.querySelectorAll('#chart svg path').length") > 4
    with storage._db() as conn, conn:
        conn.execute("DELETE FROM fuel_history WHERE scope = 'g0204' AND day < ?", (ago(0),))
    d.refresh()
    wait(lambda: '내일부터 선이' in (text('#chart') or ''), '첫날에는 그래프 대신 안내')
    shot('8-hist-new')
    js("window.confirm = () => true")
    click('#set-delete')
    wait(lambda: shown('#home') and len(texts('.spot')) == 2, '지우기')
    print('HISTORY OK')

    # 어두운 화면·좁은 화면·넓은 화면
    js("document.documentElement.classList.add('theme-dark'); document.body.classList.add('theme-dark')")
    click('[data-spot]')
    wait(lambda: '우리집' in text('#look-title'), '집')
    js("window.scrollTo(0, 0)")
    shot('9-dark')
    click('.spot')
    wait(lambda: shown('#chart svg'), '어두운 기록')
    shot('9-dark-hist')
    d.back()
    for w in (320, 1280):
        size(w, 844); time.sleep(.3)
        assert fits(), w
        shot(f'10-{w}')
    errors = [e['message'] for e in d.get_log('browser') if e['level'] == 'SEVERE' and '/api/fuel' not in e['message'] and '401' not in e['message'] and '403' not in e['message']]
    assert not errors, errors
    print('ALL OK')
finally:
    d.quit()
    srv.shutdown()
