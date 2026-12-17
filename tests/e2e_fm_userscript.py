"""에펨코리아 화면에 붙는 FM키워드 줄 (Tampermonkey 스크립트, /fm-keywords.user.js): 설치 주소가 사이트 주소를 넣어 내려주고,
줄이 키워드 목록을 가져와 PC는 위·휴대폰은 아래에 붙으며, 지금 보는 검색을 표시하고, 누르면 연 시각을 남긴 뒤 같은 탭에서 이동.
휴대폰은 아래로 스크롤하면 줄이 숨고 위로 올리면 다시 보임. 에펨코리아에는 접속하지 않도록 로컬 페이지에서 GM_* 함수를 흉내 내어 시험"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
from common import board_admin
import tempfile, threading, time, json, socket, urllib.request
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), ADMIN_PASSWORD='Secr3t!', LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

storage.init_db()
B = 'dc:car_new1'
storage.add_category(B)
storage.set_category_checked(B, True, page_name='자동차 갤러리')
tesla, _ = storage.save_group(None, '테슬라', [{'board': B, 'keyword': '테슬라'}],
                              fm_links=[{'board': 'car', 'keyword': '테슬라'}, {'board': 'car', 'keyword': '모델y'}])
ai, _ = storage.save_group(None, 'AI', [{'board': B, 'keyword': '클로드'}], fm_links=[{'board': '', 'keyword': 'gpt'}])
storage.save_group(None, '빈 게시판', [{'board': B, 'keyword': '볼보'}])
with storage._db() as conn, conn:
    conn.execute("UPDATE fm_links SET last_opened = '2020-01-01 00:00:00' WHERE keyword = '모델y'")

with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
board_admin()   # 키워드 게시판은 관리자로 봄 (board_access.py)
BASE = f'http://127.0.0.1:{port}'

# 설치 주소: 사이트 주소·접속 허용 호스트를 넣어 내려줌, 프록시가 https라고 알려 주면 https
with urllib.request.urlopen(BASE + '/fm-keywords.user.js') as r:
    script = r.read().decode('utf-8')
    assert r.headers['Content-Type'].startswith('text/javascript')
assert f"const SITE = '{BASE}';" in script and '// @connect      127.0.0.1' in script and '__SITE' not in script
# www 없이 여는 주소(fmkorea.com/car)에서도 실행, 업데이트는 같은 설치 주소에서
assert '// @match        https://fmkorea.com/*' in script and '// @match        https://*.fmkorea.com/*' in script
assert '// @run-at       document-start' in script
assert f'// @updateURL    {BASE}/fm-keywords.user.js' in script and f'// @downloadURL  {BASE}/fm-keywords.user.js' in script
req = urllib.request.Request(BASE + '/fm-keywords.user.js', headers={'X-Forwarded-Proto': 'https', 'X-Forwarded-Host': 'example.synology.me'})
assert "const SITE = 'https://example.synology.me';" in urllib.request.urlopen(req).read().decode('utf-8')
data = json.load(urllib.request.urlopen(BASE + '/api/fm-links'))
assert [g['name'] for g in data['groups']] == ['테슬라', 'AI'] and data['groups'][1]['links'][0]['board_name'] == '전체', data
print('SERVE OK')

# Tampermonkey 흉내: GM_xmlhttpRequest는 fetch로, GM_getValue/SetValue는 localStorage로
SHIM = """
// 화면 없는 시험용 크롬은 마우스가 없는 기기(손가락 기기)로 잡히므로, 기기 종류는 화면 폭으로만 판단하게 바꿔 둠
const realMatch = window.matchMedia.bind(window);
window.matchMedia = q => q.includes('pointer') ? { matches: false } : realMatch(q);
window.GM_getValue = (k, d) => { const v = localStorage.getItem('gm_' + k); return v === null ? d : JSON.parse(v); };
window.GM_setValue = (k, v) => localStorage.setItem('gm_' + k, JSON.stringify(v));
window.GM_xmlhttpRequest = o => fetch(o.url, { method: o.method, headers: o.headers, body: o.data, keepalive: true })
    .then(r => r.text().then(t => o.onload({ status: r.status, responseText: t }))).catch(e => o.onerror(e));
"""
def page(d, query, tall=False):
    # 에펨코리아 검색 화면 대신 로컬 빈 페이지 (주소의 검색 부분만 흉내)
    for _ in range(3):   # 첫 접속이 가끔 끊겨 빈 화면에 머무름
        d.get(BASE + '/api/fm-links?' + query); time.sleep(0.5)
        if d.current_url.startswith(BASE):
            break
    d.execute_script("document.body.innerHTML = '<div id=fake style=\"height:' + (arguments[0] ? 4000 : 300) + 'px\">에펨코리아 검색 결과</div>'", tall)
    d.execute_script(SHIM + script)
    for _ in range(30):
        if d.execute_script("const h = document.getElementById('keyword-monitor-fm-bar'); return !!(h && h.shadowRoot.querySelector('.bar'))"):
            break
        time.sleep(0.2)
    time.sleep(0.6)   # 기억한 목록으로 먼저 그린 뒤 서버의 새 목록으로 다시 그릴 때까지
def bar(d, sel):
    return d.execute_script(f"return document.getElementById('keyword-monitor-fm-bar').shadowRoot.querySelector('{sel}')")
def chips(d):
    return d.execute_script("return [...document.getElementById('keyword-monitor-fm-bar').shadowRoot.querySelectorAll('a.chip')]"
                            ".map(a => [a.textContent.replace(/\\s+/g, ' ').trim(), a.classList.contains('on'), a.classList.contains('stale')])")

o = Options()
for a in ['--headless=new', '--window-size=1280,900']:
    o.add_argument(a)
d = Chrome(options=o)
board_admin(d, BASE)
# 시험 중에는 에펨코리아로 가는 요청을 크롬에서 모두 막음 (이동하려 한 주소만 확인)
d.execute_cdp_cmd('Network.enable', {})
d.execute_cdp_cmd('Network.setBlockedURLs', {'urls': ['*fmkorea.com*']})
try:
    # PC: 위에 고정, 지금 보는 검색(테슬라)이 들어 있는 게시판, 연 시각·7일 넘으면 주황
    page(d, 'mid=car&search_target=title_content&search_keyword=%ED%85%8C%EC%8A%AC%EB%9D%BC')
    assert d.execute_script("const b = arguments[0].getBoundingClientRect(); return [Math.round(b.top), getComputedStyle(arguments[0]).position]", bar(d, '.bar')) == [0, 'fixed']
    # 묶음 상자: 지금 보는 검색의 묶음(테슬라)만 펼침, 나머지는 이름·개수
    boxes = lambda: d.execute_script("return [...document.getElementById('keyword-monitor-fm-bar').shadowRoot.querySelectorAll('.box')]"
                                     ".map(b => [b.textContent.replace(/([▾▸])/, '$1 ').replace(/\\s+/g, ' ').trim(), b.classList.contains('open')])")
    got = boxes()
    assert got[0][0].startswith('▾ 테슬라') and got[0][1] and got[1] == ['▸ AI 1', False], got
    got = chips(d)
    assert got[0][0].startswith('테슬라') and got[0][1] and not got[0][2] and got[1][0].startswith('모델y') and got[1][2], got
    assert '지금 보는 중' in got[0][0] and float(d.execute_script("return document.documentElement.style.paddingTop")[:-2]) > 20
    # 묶음은 하나만 (1.10.12 캡슐): AI 상자를 누르면 AI를 펼치고(테슬라는 접힘, 기억) 첫 키워드 검색으로
    d.execute_script("arguments[0].click()", bar(d, f'[data-gcollect="{ai}"]'))
    for _ in range(20):
        if 'is_keyword=gpt' in d.current_url:
            break
        time.sleep(0.25)
    assert 'is_keyword=gpt' in d.current_url, d.current_url
    page(d, 'mid=car&search_keyword=x')
    assert d.execute_script("return localStorage.getItem('gm_fm_bar_open')") == f'[{ai}]'
    d.execute_script("localStorage.removeItem('gm_fm_bar_collect_open')")
    page(d, 'mid=car&search_keyword=x')
    got = (boxes(), chips(d))
    assert [b[1] for b in got[0]] == [False, True] and len(got[1]) == 1 and got[1][0][0].startswith('gpt'), got
    # 누르면 연 시각을 남기고 같은 탭에서 그 검색으로 이동 (에펨코리아 요청은 막아 둬서 주소만 확인)
    d.execute_script("arguments[0].click()", bar(d, 'a.chip'))
    for _ in range(20):
        if 'is_keyword=gpt' in d.current_url:
            break
        time.sleep(0.25)
    assert 'is_keyword=gpt' in d.current_url, d.current_url
    assert [l for g in storage.list_groups() if g['id'] == ai for l in g['fm_links']][0]['last_opened']
    # 접기·펴기 (기억)
    page(d, 'mid=car&search_keyword=x')
    d.execute_script("arguments[0].click()", bar(d, '[data-fold]')); time.sleep(0.2)
    assert bar(d, '.mini') and d.execute_script("return arguments[0].textContent", bar(d, '.mini')).startswith('FM키워드')
    page(d, 'mid=car&search_keyword=x')
    assert bar(d, '.mini')
    d.execute_script("arguments[0].click()", bar(d, '[data-unfold]')); time.sleep(0.2)
    assert bar(d, 'a.chip')
    # 기억해 둔 목록으로 바로 그림: 서버가 응답하지 않는 상태로 새 화면을 열어도 줄이 바로 있음 (눌렀던 링크는 '방금 전')
    d.get(BASE + '/api/fm-links?mid=car&search_keyword=x'); time.sleep(0.5)
    d.execute_script("document.body.innerHTML = '<div>에펨코리아</div>'")
    d.execute_script(SHIM.replace('window.GM_xmlhttpRequest = o =>', 'window.GM_xmlhttpRequest = o => null; window.unusedXhr = o =>') + script)
    assert bar(d, '.bar') and bar(d, '.box'), '기억한 목록으로 그리지 않음'
    time.sleep(0.2)
    assert any('방금 전' in c[0] for c in chips(d)), chips(d)
    # PC도 스크롤하면 얇은 한 줄(묶음 이름만)로, 위로 올리면 원래대로. 얇은 줄의 이름을 누르면 그 묶음을 펼친 원래 줄
    page(d, 'mid=car&search_keyword=x', tall=True)
    full_pad = d.execute_script("return document.documentElement.style.paddingTop")
    d.execute_script("window.scrollTo(0, 600)"); time.sleep(0.4)
    assert bar(d, '.compact') and not bar(d, '.box') and d.execute_script("return document.documentElement.style.paddingTop") == full_pad
    assert d.execute_script("return arguments[0].getBoundingClientRect().height", bar(d, '.bar')) < 40
    d.execute_script("window.scrollTo(0, 595)"); time.sleep(0.3)      # 10px 안의 움직임은 그대로
    assert bar(d, '.compact')
    d.execute_script("window.scrollTo(0, 400)"); time.sleep(0.4)
    assert not bar(d, '.compact') and bar(d, '.box')
    d.execute_script("window.scrollTo(0, 1200)"); time.sleep(0.4)
    assert bar(d, '.compact')
    d.execute_script("arguments[0].click()", bar(d, f'[data-cgroup="{tesla}"]')); time.sleep(0.3)
    assert not bar(d, '.compact') and bar(d, f'.box.open[data-gcollect="{tesla}"]')
    d.execute_script("window.scrollTo(0, 0)"); time.sleep(0.4)
    assert not bar(d, '.compact')
    print('PC OK')

    # 휴대폰: 아래에 고정, 연 시각은 줄여서 안 보임, 아래로 스크롤하면 숨고 위로 올리면 보임
    d.set_window_size(390, 844); time.sleep(0.3)
    page(d, 'mid=car&search_keyword=%EB%AA%A8%EB%8D%B8y', tall=True)
    rect = d.execute_script("const r = arguments[0].getBoundingClientRect(); return [Math.round(innerHeight - r.bottom), Math.round(r.height)]", bar(d, '.bar'))
    assert rect[0] == 0 and rect[1] > 40, rect
    got = chips(d)
    assert [c[0] for c in got] == ['테슬라', '모델y'] and got[1][1], got
    # 윗줄 묶음 이름 (1.10.17): 지금 보는 검색이 든 묶음(테슬라)을 누르면 이동 없이 모아보기, 다시 누르면 닫힘 (아랫줄은 그대로)
    names = lambda: d.execute_script("return [...document.getElementById('keyword-monitor-fm-bar').shadowRoot.querySelectorAll('.gp')].map(b => [b.textContent.trim(), b.classList.contains('on')])")
    assert names() == [['테슬라2', True], ['AI1', False]], names()
    d.execute_script("arguments[0].click()", bar(d, f'.gp[data-gcollect="{tesla}"]')); time.sleep(0.3)
    assert bar(d, '.collect .clist') and 'mid=car' in d.current_url, d.current_url
    d.execute_script("arguments[0].click()", bar(d, f'.gp[data-gcollect="{tesla}"]')); time.sleep(0.2)
    assert not bar(d, '.collect') and len(chips(d)) == 2
    # 다른 묶음(AI)을 누르면 그 묶음 모아보기와 함께 첫 키워드(gpt)로 바로 (1.7.1)
    d.execute_script("arguments[0].click()", bar(d, f'.gp[data-gcollect="{ai}"]'))
    for _ in range(20):
        if 'is_keyword=gpt' in d.current_url:
            break
        time.sleep(0.25)
    assert 'is_keyword=gpt' in d.current_url, d.current_url
    page(d, 'mid=car&search_keyword=%EB%AA%A8%EB%8D%B8y', tall=True)
    if bar(d, '.collect [data-cclose]'):                                # 따라온 AI 모아보기를 닫음 (열려 있으면 줄이 숨지 않음)
        d.execute_script("arguments[0].click()", bar(d, '.collect [data-cclose]')); time.sleep(0.2)
    gone = lambda: d.execute_script("return arguments[0].classList.contains('gone')", bar(d, '.bar'))
    d.execute_script("window.scrollTo(0, 600)"); time.sleep(0.4)
    assert gone()
    d.execute_script("window.scrollTo(0, 595)"); time.sleep(0.4)      # 10px 안의 떨림은 그대로
    assert gone()
    d.execute_script("window.scrollTo(0, 400)"); time.sleep(0.4)
    assert not gone()
    d.execute_script("window.scrollTo(0, 1200)"); time.sleep(0.4)
    assert gone()
    d.execute_script("window.scrollTo(0, document.documentElement.scrollHeight)"); time.sleep(0.4)
    assert not gone()                                                   # 맨 아래에 닿으면 보임
    assert d.execute_script("return document.documentElement.scrollWidth <= innerWidth")
    print('MOBILE OK')

    # 오늘 진행·다음 키워드·단축키, 지난번 이후 새 글 표시 (가짜 검색 결과 표)
    d.set_window_size(1280, 900)
    with storage._db() as conn, conn:
        conn.execute("UPDATE fm_links SET last_opened = NULL")
        conn.execute("UPDATE fm_links SET last_opened = datetime('now', 'localtime') WHERE keyword = '테슬라'")
        conn.execute("UPDATE fm_links SET last_opened = '2025-01-01 00:00:00' WHERE keyword = '모델y'")
    # 결과 표를 그린 뒤 스크립트를 다시 실행 (실제로는 표가 먼저 있는 화면에서 실행됨)
    TESLA = 'mid=car&search_target=title_content&search_keyword=%ED%85%8C%EC%8A%AC%EB%9D%BC'
    def visit(query, numbers):
        rows = ''.join(f'<tr><td class="title"><a class="hx" href="/{9000000000 + n}">글 {n}</a></td></tr>' for n in numbers)   # 에펨코리아 글 번호처럼 긴 번호
        for _ in range(3):
            d.get(BASE + '/api/fm-links?' + query); time.sleep(0.5)
            if d.current_url.startswith(BASE):
                break
        d.execute_script("document.body.innerHTML = arguments[0]", f'<table class="bd_lst"><tbody><tr class="notice"><td class="title"><a href="/1">공지</a></td></tr>{rows}</tbody></table>')
        d.execute_script(SHIM + script); time.sleep(1.2)
    d.execute_script("localStorage.clear()")
    visit(TESLA, [105, 104, 103])
    assert not d.execute_script("return document.querySelectorAll('.kmfm-new').length")          # 처음은 비교할 기록이 없음
    # 1.8.0: 오늘 진행·다음 ▶·‹ n/전체 › 단추는 없음, 제목·키워드 모니터 링크는 없음(1.10.13), 접기는 화살표만
    assert not bar(d, '.prog') and not bar(d, '[data-next]') and not bar(d, '.knav')
    assert not bar(d, '.head') and not bar(d, '.kmlink') and d.execute_script("return arguments[0].textContent.trim()", bar(d, '[data-fold]')) == '▲'
    N = 9000000000
    seen = lambda: (lambda r: (r[0], json.loads(r[1])) if r else None)(
        storage._db().__enter__().execute("SELECT seen_max, read_ids FROM fm_seen WHERE board = 'car' AND keyword = '테슬라'").fetchone())
    assert seen() == (N + 105, []), seen()                                                     # 처음 연 화면이 기준 (서버에 저장)
    new_rows = lambda: d.execute_script("return [...document.querySelectorAll('tr.kmfm-new a')].map(a => a.textContent)")
    visit(TESLA, [108, 107, 105, 104])
    assert new_rows() == ['NEW글 108', 'NEW글 107'], new_rows()
    assert d.execute_script("return document.querySelector('tr.kmfm-new + tr.kmfm-line') !== null")
    assert '안 읽은 새 글 2개' in d.execute_script("return document.querySelector('.kmfm-note').textContent")
    assert d.execute_script("return arguments[0].textContent", bar(d, 'a.chip.on .newb')) == '새 2'
    # 다른 키워드를 보는 중에도 키워드 줄에 '새 2'가 계속 보이고, '다음 ▶'은 새 글이 남은 키워드부터
    page(d, 'mid=car&search_keyword=x')
    def ensure_open():
        # 펼친 묶음은 기억값으로 (상자를 누르면 첫 키워드로 넘어가므로)
        if not bar(d, f'.box.open[data-gcollect="{tesla}"]'):
            d.execute_script("localStorage.setItem('gm_fm_bar_open', arguments[0])", f'[{tesla}]')
            page(d, 'mid=car&search_keyword=x')
    ensure_open()
    tesla_chip = lambda: d.execute_script("const a = [...document.getElementById('keyword-monitor-fm-bar').shadowRoot.querySelectorAll('a.chip')]"
                                          ".find(a => a.dataset.keyword === '테슬라'); const b = a && a.querySelector('.newb'); return b ? b.textContent : null")
    assert tesla_chip() == '새 2', tesla_chip()
    # 묶음을 접어도 묶음 이름 옆에 합계
    d.execute_script("localStorage.setItem('gm_fm_bar_open', '[]')"); page(d, 'mid=car&search_keyword=x')
    assert not bar(d, '.box.open') and '새 2' in d.execute_script("return arguments[0].textContent", bar(d, f'[data-gcollect="{tesla}"]'))
    d.execute_script("localStorage.clear()")                                                       # 다른 기기에서도 같은 숫자 (서버)
    page(d, 'mid=car&search_keyword=x')
    ensure_open()
    assert tesla_chip() == '새 2', tesla_chip()
    # 휴대폰: 뱃지는 칩 안쪽 (옆으로 밀리는 칩 줄에서 잘리지 않게)
    d.set_window_size(390, 844); time.sleep(0.3)
    page(d, 'mid=car&search_keyword=x')
    # 아랫줄을 테슬라 묶음으로 (다른 묶음 이름을 누르면 그 묶음의 첫 키워드로 넘어가므로 기억해 둔 값으로 고름)
    if not bar(d, f'.gp.on[data-gcollect="{tesla}"]'):
        d.execute_script("localStorage.setItem('gm_fm_bar_mobile_group', JSON.stringify(arguments[0]))", tesla)
        page(d, 'mid=car&search_keyword=x')
    time.sleep(0.2)
    pos = d.execute_script("const b = document.getElementById('keyword-monitor-fm-bar').shadowRoot.querySelector('a.chip .newb'); const c = b.closest('a').getBoundingClientRect(), r = b.getBoundingClientRect();"
                           " return [getComputedStyle(b).position, r.top >= c.top, r.right <= c.right, b.textContent]")
    assert pos == ['static', True, True, '2'], pos
    assert '새 2' in d.execute_script("return arguments[0].textContent", bar(d, f'.gp[data-gcollect="{tesla}"]'))
    d.set_window_size(1280, 900)
    visit(TESLA, [108, 107, 105, 104])
    # 글을 누르면 그 글만 읽음 (누르기 전까지는 계속 새 글). 이동할 주소는 로컬로 바꿔 둠
    d.execute_script("const a = [...document.querySelectorAll('tr.kmfm-new a')][1]; a.href = '/api/fm-links?post=1'; a.setAttribute('href', '/' + (9000000107)); a.click()")
    for _ in range(20):
        if seen()[1] == [N + 107]:
            break
        time.sleep(0.25)
    assert seen()[1] == [N + 107], seen()
    visit(TESLA, [108, 107, 105])
    assert new_rows() == ['NEW글 108'], new_rows()
    assert d.execute_script("return arguments[0].textContent", bar(d, 'a.chip.on .newb')) == '새 1'   # 읽은 만큼 줄어듦
    visit(TESLA, [108, 107, 105])                                                               # 다시 열어도 그대로 (안 누른 글)
    assert new_rows() == ['NEW글 108'], new_rows()
    # 다른 기기(기억이 없는 브라우저)에서도 같음
    d.execute_script("localStorage.clear()")
    visit(TESLA, [108, 107, 105])
    assert new_rows() == ['NEW글 108'], new_rows()
    # 모두 읽음: 기준이 이 화면의 가장 큰 번호로
    d.execute_script("document.querySelector('[data-kmfm-readall]').click()"); time.sleep(1)
    assert new_rows() == [] and not bar(d, 'a.chip.on .newb') and seen() == (N + 108, []), seen()
    visit(TESLA, [109, 108, 107])
    assert new_rows() == ['NEW글 109']
    # 글 화면을 다른 경로로 열어도 읽음
    d.get(BASE + '/stats/?x=1'); time.sleep(0.5)
    d.execute_script("history.replaceState(null, '', '/' + arguments[0])", N + 109)
    d.execute_script(SHIM + script); time.sleep(1)
    assert seen()[1] == [N + 109], seen()
    visit(TESLA, [109, 108, 107])
    assert new_rows() == []
    assert not d.execute_script("return document.querySelector('.kmfm-note, .kmfm-line')")      # 다 읽었으면 안내 줄도 없음
    # ] 단축키 (단추는 없앰): 오늘 안 본 것 중 가장 오래 안 본 것으로 이동 (시험에서는 이동 대신 주소만 확인)
    d.execute_script("document.dispatchEvent(new KeyboardEvent('keydown', {key: ']', bubbles: true}))")
    for _ in range(20):
        if 'is_keyword=gpt' in d.current_url:
            break
        time.sleep(0.25)
    assert 'is_keyword=gpt' in d.current_url, d.current_url
    with storage._db() as conn:
        opened = conn.execute("SELECT last_opened FROM fm_links WHERE keyword = 'gpt'").fetchone()[0]
    assert opened and opened[:10] == time.strftime('%Y-%m-%d'), opened
    print('NEXT AND NEW POSTS OK')

    # 실제처럼 페이지가 막 열릴 때(본문이 생기기 전) 실행: 기억한 목록으로 줄을 바로 붙이고, 본문이 생긴 뒤에도 그대로
    d.set_window_size(1280, 900)
    d.execute_cdp_cmd('Page.addScriptToEvaluateOnNewDocument', {'source': SHIM + script})
    d.get(BASE + '/stats/?mid=car&search_keyword=%ED%85%8C%EC%8A%AC%EB%9D%BC'); time.sleep(1.5)   # 로컬 HTML 페이지 (에펨코리아 대신)
    state = d.execute_script("const h = document.getElementById('keyword-monitor-fm-bar'); return [!!h, h && h.parentNode === document.documentElement, !!(h && h.shadowRoot.querySelector('.bar.top')), !!document.body]")
    assert state == [True, True, True, True], state
    print('DOCUMENT START OK')

    # 키워드 모니터 FM키워드 화면의 설치 안내
    d.set_window_size(1280, 900)
    d.get(BASE + '/board/#fm'); time.sleep(2)
    d.execute_script("document.querySelector('.fmk-install summary').click()"); time.sleep(0.2)
    assert d.execute_script("return document.querySelector('.fmk-install a').getAttribute('href')") == '/fm-keywords.user.js'
    print('INSTALL GUIDE OK')
finally:
    d.quit()
    srv.shutdown()
print('FM USERSCRIPT OK')
