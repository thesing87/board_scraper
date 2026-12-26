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
    assert js("return [...document.querySelectorAll('#add [aria-pressed=true]')].map(b => b.textContent)") == ['둘레에서가장 싼 곳', '🏠 집', '3km']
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
    wait(lambda: js("return [...document.getElementById('sigun').options].map(o => o.text)") == ['시·군·구', '경기 전체', '수원시 장안구', '수원시 영통구'], '시군구')
    # 시도 전체: 어느 시군구인지 주소에 남음
    put('#sigun', '02')
    wait(lambda: text('#look-title') == '경기 전체' and len(texts('.st')) == 5, '시도 전체')
    assert '경기 전체 ▾' in texts('.chip') and '경기 평균' in text('#avg') and '1,668원' in text('#avg')
    assert '수원시 영통구 예시로 101 ·' in texts('.st')[0] and '평균보다 79원 싸요' in texts('.st')[0], texts('.st')[0]
    shot('6-sido')
    click('#look-fav')
    wait(lambda: '🗺️ 경기' in texts('.chip') and text('#look-fav') == '★ 등록됨' and text('#look-title') == '경기 전체', '시도 등록')
    assert texts('.spot')[3].startswith('🗺️ 경기 전체지역') and '1,589원' in texts('.spot')[3], texts('.spot')[3]
    shot('6-sido-added')
    d.refresh()
    wait(lambda: text('#look-title') == '경기 전체' and '수원시 영통구 예시로 101 ·' in (texts('.st') or [''])[0], '새로 열어도 시도 전체')
    click('#look-fav')
    wait(lambda: js("return document.getElementById('add').open") and js("return [document.getElementById('add-sido').value, document.getElementById('add-sigun').value]") == ['02', '02'], '시도 고치기')
    js("window.confirm = () => true")
    click('#add-delete')
    wait(lambda: not js("return document.getElementById('add').open") and len(texts('.spot')) == 3, '시도 지우기')
    js("st.pick = null; localStorage.removeItem('fuel_region'); look()")
    click('[data-region]')
    wait(lambda: js("return document.getElementById('sido').options.length") == 3, '다시 시도')
    put('#sido', '02')
    wait(lambda: js("return document.getElementById('sigun').options.length") == 4, '다시 시군구')
    put('#sigun', '0204')
    wait(lambda: text('#look-title') == '수원시 영통구 전체' and len(texts('.st')) == 5, '지역 순위')
    assert not shown('#sort') and '수원시 영통구 전체 ▾' in texts('.chip')
    shot('6-region')
    d.refresh()
    wait(lambda: text('#look-title') == '수원시 영통구 전체', '새로 열어도 보던 지역')
    # 지역 등록: 제목 옆의 '☆ 등록' → 위쪽 칸과 목록에 생기고, 지역 고르는 칸은 닫힘
    assert text('#look-fav') == '☆ 등록' and shown('#region')
    shot('6-region-star')
    click('#look-fav')
    wait(lambda: '🗺️ 영통구' in texts('.chip') and text('#look-fav') == '★ 등록됨', '지역 등록')
    wait(lambda: text('#look-title') == '수원시 영통구 전체' and len(texts('.st')) == 5, '등록한 지역의 순위')
    assert not shown('#region') and texts('.chip')[-1] == '지역 고르기 ▾' and len(texts('.spot')) == 4
    assert texts('.spot')[3].startswith('🗺️ 수원시 영통구지역') and '1,589원' in texts('.spot')[3] and '가나주유소' in texts('.spot')[3], texts('.spot')[3]
    js("window.scrollTo(0, 0)")
    shot('6-region-added')
    # 다른 곳을 보다가 칸을 누르면 바로, 집에서는 등록 단추가 없음
    click('.chip[data-spot]')
    wait(lambda: text('#look-title') == '집 둘레 3km' and not shown('#look-fav'), '집')
    js("[...document.querySelectorAll('.chip')].find(c => c.textContent.includes('영통구')).click()")
    wait(lambda: text('#look-title') == '수원시 영통구 전체' and text('#look-fav') == '★ 등록됨', '한 번에 지역')
    d.refresh()
    wait(lambda: text('#look-title') == '수원시 영통구 전체' and len(texts('.st')) == 5, '새로 열어도 등록한 지역')
    # 다른 지역 고르기: 시군구는 비어 있고, 이미 등록한 지역을 고르면 그 칸으로
    click('[data-region]')
    wait(lambda: shown('#region') and js("return [document.getElementById('sido').value, document.getElementById('sigun').value]") == ['02', ''], '지역 고르기')
    assert not shown('#look-fav')
    put('#sigun', '0204')
    wait(lambda: not shown('#region') and text('#look-fav') == '★ 등록됨', '등록한 지역으로')
    # 등록 창에서 지역 고르기
    opened = lambda: js("return document.getElementById('add').open")
    click('#add-open')
    wait(opened, '등록 창')
    click('[data-name=kind] [data-v=region]')
    wait(lambda: shown('#add-region') and js("return document.getElementById('add-sigun').options.length") == 4, '지역 칸')
    assert not shown('#add-map') and not shown('#add-place') and not shown('#add-radius') and js("return document.getElementById('add-sido').value") == '02'
    click('#add-save')
    wait(lambda: '골라 주세요' in text('#add-msg'), '고르지 않음')
    put('#add-sigun', '0204')
    click('#add-save')
    wait(lambda: '이미 등록한 지역' in text('#add-msg'), '이미 있음')
    put('#add-sido', '01')
    wait(lambda: js("return [...document.getElementById('add-sigun').options].map(o => o.text)") == ['시·군·구', '서울 전체', '강남구'], '시도를 바꿈')
    put('#add-sigun', '0113')
    wait(lambda: text('#add-msg') == '', '다시 고르면 안내가 지워짐')
    shot('6-region-add')
    # 둘레로 바꾸면 지도가 다시 나옴
    click('[data-name=kind] [data-v=place]')
    wait(lambda: shown('#add-map') and not shown('#add-region') and js("return addMap.el.clientWidth > 0 && addMap.z > 8"), '지도로 돌아옴')
    click('[data-name=kind] [data-v=region]')
    click('#add-save')
    wait(lambda: not opened() and text('#look-title') == '서울 강남구 전체' and len(texts('.st')) == 2, '강남구 등록')
    assert '🗺️ 강남구' in texts('.chip') and len(texts('.spot')) == 5 and fits()
    # 고치기: ★ 등록됨을 누르면 창, 지역을 바꾸면 이름도 따라감. 기록을 지운다고 묻지 않음
    click('#look-fav')
    wait(lambda: opened() and js("return document.getElementById('add-sigun').value") == '0113', '지역 고치기')
    assert shown('#add-region') and shown('#add-name') and not shown('#add-note') and not shown('#add-now') and not shown('#add-pick')
    put('#add-sido', '02')
    wait(lambda: js("return document.getElementById('add-sigun').options.length") == 4, '경기')
    put('#add-sigun', '0201')
    wait(lambda: js("return document.getElementById('add-name').value") == '수원시 장안구', '이름이 따라 바뀜')
    shot('6-region-edit')
    put('#add-name', '처가 동네')
    put('#add-sido', '01')
    wait(lambda: js("return document.getElementById('add-sigun').options.length") == 3, '서울')
    put('#add-sigun', '0113')
    time.sleep(.2)
    assert js("return document.getElementById('add-name').value") == '처가 동네', '지은 이름은 그대로'
    click('#add-save')
    wait(lambda: not opened() and '🗺️ 처가 동네' in texts('.chip') and text('#look-title') == '처가 동네', '이름 저장')
    # 변동 기록, 지우기
    click('.spot:nth-child(4)')
    wait(lambda: shown('#hist') and text('#hist-name') == '수원시 영통구 전체 · 휘발유' and text('#hist-price') == '1,589원', '지역의 기록')
    js("window.confirm = () => true")
    for left in (4, 3):
        if left == 4:
            click('#hist-edit')
        else:
            js("[...document.querySelectorAll('.chip')].find(c => c.textContent.includes('처가')).click()")
            wait(lambda: text('#look-fav') == '★ 등록됨' and text('#look-title') == '처가 동네', '처가')
            click('#look-fav')
        wait(opened, '지울 지역')
        click('#add-delete')
        wait(lambda: not opened() and shown('#home') and len(texts('.spot')) == left, '지역 지우기')
    click('[data-region]')
    wait(lambda: text('#look-title') == '수원시 영통구 전체' and text('#look-fav') == '☆ 등록', '지운 뒤에는 다시 등록할 수 있음')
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
    # 변동 기록에서 고치기: 지금 값이 채워져 있고, 이름과 알림만 바꾸면 기록은 그대로
    opened = lambda: js("return document.getElementById('add').open")
    js("window.asked = []; window.confirm = t => { asked.push(t); return true }")
    click('#hist-edit')
    wait(opened, '고치기 창')
    assert text('#add-title') == "'집' 고치기" and shown('#hist') and not shown('#add-kind') and shown('#add-delete') and shown('#add-note') and text('#add-save') == '저장'
    assert js("return [...document.querySelectorAll('#add [aria-pressed=true]')].filter(b => b.getClientRects().length).map(b => b.textContent)") == ['🏠 집', '3km']
    assert js("return [document.getElementById('add-alert').checked, document.getElementById('add-target').value]") == [True, '1580']
    wait(lambda: abs(js("return addMap.at.lat") - fake.HOME[0]) < .0002, '등록한 자리')
    shot('7-edit-place')
    click('[data-name=label] [data-v=""]')
    put('#add-name', '우리집'); put('#add-target', '12')
    click('#add-save')
    wait(lambda: '300' in text('#add-msg'), '잘못된 값')
    put('#add-target', '1590')
    click('#add-save')
    wait(lambda: not opened() and '우리집' in text('#hist-name') and shown('#hist'), '이름 바꾸기')
    wait(lambda: len(texts('.log')) == 1 or '한 주 전보다' in text('#hist-diff'), '기록이 그대로')
    assert js("return [st.home.spots[0].target, st.home.spots[0].icon, asked.length]") == [1590, '📍', 0]
    click('#hist-edit')
    wait(opened, '다시 고치기')
    assert js("return document.getElementById('add-name').value") == '우리집' and shown('#add-name')
    js("document.getElementById('add-alert').click()")
    click('#add-save')
    wait(lambda: not opened() and js("return st.home.spots[0].alert") == 0, '알림 끄기')
    wait(lambda: js("return location.hash") == f'#h{sid}', '기록으로 돌아옴')
    d.back()
    wait(lambda: shown('#home') and not shown('#hist'), '뒤로 가기')

    # 첫 화면의 '편집': 순서와 고치기
    click('#spots-edit')
    wait(lambda: text('#spots-edit') == '완료' and not shown('#add-open') and len(texts('.spot.edit')) == 3, '편집')
    names = lambda sel='.spot .t': js("return [...document.querySelectorAll(arguments[0])].map(e => e.firstChild.textContent)", sel)
    assert names() == ['우리집', '회사', '다라셀프주유소'] and fits()
    assert js("return [...document.querySelectorAll('.ud')].map(b => b.disabled)") == [True, False, False, False, False, True]
    shot('7-edit-mode')
    click(f'[data-id="{sid + 2}"] [data-move="-1"]'); click(f'[data-id="{sid + 2}"] [data-move="-1"]')
    assert names() == ['다라셀프주유소', '우리집', '회사'] and '다라셀프' in texts('.chip')[0]
    with storage._db() as conn:
        me = conn.execute("SELECT id FROM ledger_users WHERE login_id = 'driver1'").fetchone()[0]
    ids = lambda: [x['id'] for x in fuel.spots(me)]
    wait(lambda: ids() == [sid + 2, sid, sid + 1], '순서 저장')
    click(f'[data-id="{sid + 2}"] [data-move="1"]'); click(f'[data-id="{sid + 2}"] [data-move="1"]')
    wait(lambda: ids() == [sid, sid + 1, sid + 2], '되돌린 순서 저장')
    # 단골을 다른 주유소로: 이름도 따라 바뀜, 이미 지은 이름은 그대로
    click(f'[data-id="{sid + 2}"] [data-edit]')
    wait(opened, '단골 고치기')
    assert '다라셀프주유소' in text('#add-now') and 'GS' in text('#add-now') and '예시로 12' in text('#add-now') and not shown('#add-map') and not shown('#add-radius') and not shown('#add-note')
    assert js("return document.getElementById('add-name').value") == '다라셀프주유소'
    shot('7-edit-station')
    click('#add-other')
    lat, lon = fuel.from_katec(*fake.place('A0000003'))
    wait(lambda: shown('#add-map') and not shown('#add-other') and abs(js("return addMap.at.lat") - lat) < .0002, '그 주유소 둘레의 지도')
    click('#add-find')
    wait(lambda: len(texts('#add-found button')) > 2, '둘레의 주유소')
    click('#add-found [data-id=A0000002]')
    assert '마바주유소' in text('#add-now') and js("return document.getElementById('add-name').value") == '마바주유소'
    put('#add-name', '회사 앞')
    click('#add-found [data-id=A0000004]')
    assert '사아주유소' in text('#add-now') and js("return document.getElementById('add-name').value") == '회사 앞'
    shot('7-edit-station-find')
    click('#add-save')
    wait(lambda: not opened() and names()[2] == '회사 앞' and js("return st.home.spots[2].uni_id") == 'A0000004', '단골 바꾸기')
    assert text('#spots-edit') == '완료', '고친 뒤에도 편집 중'
    # 둘레를 바꾸면 기록을 지운다고 묻고, 아니라고 하면 그대로

    def rows():
        with storage._db() as conn:
            return conn.execute("SELECT COUNT(*) FROM fuel_history WHERE scope = ?", (f's{sid}',)).fetchone()[0]

    before = rows()
    assert before > 5 and js("return asked.length") == 0
    click(f'[data-id="{sid}"] [data-edit]')
    wait(opened, '집 고치기')
    js("window.confirm = t => { asked.push(t); return false }")
    click('[data-name=radius] [data-v="5000"]')
    click('#add-save')
    assert opened() and '변동 기록을 지우고' in js("return asked[0]") and rows() == before
    # 지도를 끌어 옮긴 것도 물음
    click('[data-name=radius] [data-v="3000"]')
    drag('#add-map .pane', 60, -40)
    wait(lambda: abs(js("return addMap.at.lat") - fake.HOME[0]) > .001, '지도 끌기')
    click('#add-save')
    assert opened() and js("return asked.length") == 2
    js("window.confirm = t => { asked.push(t); return true }")
    click('#add-save')
    wait(lambda: not opened() and rows() == 1 and abs(js("return st.home.spots[0].lat") - fake.HOME[0]) > .001, '옮기고 기록은 오늘부터')
    click('#spots-edit')
    wait(lambda: text('#spots-edit') == '편집' and shown('#add-open') and len(js("return document.querySelectorAll('.spot.edit')")) == 0, '편집 끝')
    with storage._db() as conn, conn:       # 뒤의 그래프를 위해 다시 넣음
        for n, price, k in CHANGE:
            conn.execute("INSERT INTO fuel_history VALUES(?, 'B027', ?, ?, ?)", (f's{sid}', ago(n), price, f'A000000{k}'))
    # 없는 곳의 주소로 열면 첫 화면
    d.get(BASE + '/fuel/#e9999'); d.refresh()
    wait(lambda: shown('#home') and js("return location.hash") == '' and not opened(), '없는 곳')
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
    click('#hist-edit')
    wait(lambda: js("return document.getElementById('add').open"), '지울 곳 고치기')
    click('#add-delete')
    wait(lambda: shown('#home') and not shown('#hist') and len(texts('.spot')) == 2, '지우기')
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
