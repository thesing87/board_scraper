"""FM키워드 줄 1.10.0~1.10.4 게시판 모아보기 (1.10.3: PC는 왼쪽 옆 창, 1.10.4: 그 폭은 본문 왼쪽 여백만큼, 1.10.11: 상자를 누르면 첫 키워드 검색으로·제목 없는 글, 1.10.9: 글을 눌러도 펼친 모아보기는 펼친 채, 1.10.8: 모아보기를 열면 키워드 줄도 펼침, 1.10.7: 상자는 화살표 빼고 어디를 눌러도, 1.10.6: 제목을 이 기기에 기억해 다시 열 때 바로, 1.10.5: 여백이 280px 미만이면 다른 화면에서 줄 아래 접힌 한 줄로, 1.10.1: 직접 닫기 전까지 다른 화면에서도 계속 열려 있음, 1.10.2: 휴대폰은 다른 화면에서 접힌 한 줄로): 게시판(묶음) 이름을 누르면(휴대폰은 칩 맨 앞 '모아보기') 그 게시판 모든 키워드의
안 읽은 새 글을 한 목록으로. 제목은 키워드 줄이 검색 결과에서 보낸 것(fm_found)을 /api/fm-found로 받음 (에펨코리아에 요청하지 않음).
같은 글은 한 줄에 키워드 꼬리표를 모두, 최신순·키워드별, 글을 열면 읽음·글 화면 이전·다음이 이 목록 순서·'목록'으로 돌아오면 다시 열림,
모두 읽음, 안 열어 본 키워드 안내. 에펨코리아에는 접속하지 않도록 로컬 페이지에서 GM_* 함수를 흉내 내어 시험"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
from common import board_admin
import tempfile, threading, time, json, socket, urllib.request, urllib.error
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
car, _ = storage.save_group(None, '자동차', [{'board': B, 'keyword': '차'}],
                            fm_links=[{'board': 'car', 'keyword': '투싼'}, {'board': 'car', 'keyword': '쏘렌토'},
                                      {'board': 'car', 'keyword': '싼타페'}])
other, _ = storage.save_group(None, '게임', [{'board': B, 'keyword': '겜'}], fm_links=[{'board': 'game', 'keyword': '젤다'}])
N = 9000000000
storage.fm_seen_init('car', '투싼', N)
storage.fm_seen_found('car', '투싼', [N + 1, N + 3, N + 5], {N + 1: '투싼 하이브리드 후기', N + 3: '투싼 연비', N + 5: '투싼 vs 쏘렌토'})
storage.fm_seen_init('car', '쏘렌토', N)
storage.fm_seen_found('car', '쏘렌토', [N + 2, N + 5], {N + 2: '쏘렌토 시승기', N + 5: '투싼 vs 쏘렌토'})
storage.fm_seen_read(N + 1)                 # 이미 읽은 글은 목록에 없음
# 싼타페는 한 번도 안 열어 봄 (기준 없음)

with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
board_admin()   # 키워드 게시판은 관리자로 봄 (board_access.py)
BASE = f'http://127.0.0.1:{port}'
with urllib.request.urlopen(BASE + '/fm-keywords.user.js') as r:
    script = r.read().decode('utf-8')
assert '// @version      1.12.0' in script

# 서버: 기준보다 큰 찾은 글 제목 (읽음은 줄이 거름), 없는 게시판은 404
with urllib.request.urlopen(f'{BASE}/api/fm-found?group={car}') as r:
    found = json.loads(r.read())['posts']
assert [(p['keyword'], p['no']) for p in found] == [('투싼', N + 5), ('쏘렌토', N + 5), ('투싼', N + 3), ('쏘렌토', N + 2), ('투싼', N + 1)], found
assert found[0]['title'] == '투싼 vs 쏘렌토' and found[0]['found_at']
try:
    urllib.request.urlopen(f'{BASE}/api/fm-found?group=99999')
    raise AssertionError('없는 게시판')
except urllib.error.HTTPError as e:
    assert e.code == 404

SHIM = """
const realMatch = window.matchMedia.bind(window);
window.matchMedia = q => q.includes('pointer') ? { matches: false } : realMatch(q);
window.GM_getValue = (k, d) => { const v = localStorage.getItem('gm_' + k); return v === null ? d : JSON.parse(v); };
window.GM_setValue = (k, v) => localStorage.setItem('gm_' + k, JSON.stringify(v));
window.GM_xmlhttpRequest = o => fetch(o.url, { method: o.method, headers: o.headers, body: o.data, keepalive: true })
    .then(r => r.text().then(t => o.onload({ status: r.status, responseText: t }))).catch(e => o.onerror(e));
"""
o = Options()
for a in ['--headless=new', '--window-size=1280,900']:
    o.add_argument(a)
d = Chrome(options=o)
board_admin(d, BASE)
d.execute_cdp_cmd('Network.enable', {})
d.execute_cdp_cmd('Network.setBlockedURLs', {'urls': ['*fmkorea.com*']})
js = d.execute_script
R = "document.getElementById('keyword-monitor-fm-bar').shadowRoot"
def page(query, before=''):
    for _ in range(3):
        d.get(BASE + '/api/fm-links?' + query); time.sleep(0.5)
        if d.current_url.startswith(BASE):
            break
    js("document.body.innerHTML = '<div style=\"height:3000px\">에펨코리아 화면</div>'")
    js(SHIM + before + script)
    for _ in range(30):
        if js("const h = document.getElementById('keyword-monitor-fm-bar'); return !!(h && h.shadowRoot.querySelector('.bar'))"):
            break
        time.sleep(0.2)
    time.sleep(0.8)
def rows():
    return js(f"""return [...{R}.querySelectorAll('.collect a.cpost')].map(a => [Number(a.dataset.cpost), a.querySelector('.ctt').textContent,
                  [...a.querySelectorAll('.ckw')].map(k => k.textContent), a.classList.contains('read')])""")
def head():
    return js(f"return {R}.querySelector('.collect .chd b').textContent")
def seen_max(kw):
    with storage._db() as conn:
        return conn.execute("SELECT seen_max FROM fm_seen WHERE board = 'car' AND keyword = ?", (kw,)).fetchone()[0]
try:
    # PC: 묶음 이름을 누르면 모아보기 (최신순, 같은 글은 한 줄에 키워드 둘)
    # 1.10.11: 다른 화면에서 게시판 상자를 누르면 모아보기를 열고 첫 키워드(투싼) 검색으로 바로
    page('mid=car')
    js(f"[...{R}.querySelectorAll('.gname')].find(e => e.textContent === '자동차').click()"); time.sleep(1)
    assert 'search_keyword=%ED%88%AC%EC%8B%BC' in d.current_url, d.current_url
    page('mid=car&search_target=title_content&search_keyword=%ED%88%AC%EC%8B%BC')                                     # 그 묶음 검색을 보고 있으면 이동 없이 모아보기만
    assert head() == '자동차 새 글 3', head()
    assert rows() == [[N + 5, '투싼 vs 쏘렌토', ['투싼', '쏘렌토'], False], [N + 3, '투싼 연비', ['투싼'], False],
                      [N + 2, '쏘렌토 시승기', ['쏘렌토'], False]], rows()
    assert '키워드 3개 중 2개에서' in js(f"return {R}.querySelector('.collect .csub').textContent")
    foot = js(f"return [...{R}.querySelectorAll('.collect .cfoot a.chip')].map(a => a.textContent)")
    assert foot == ['싼타페'], foot
    # 1.10.12: 상자는 캡슐 하나(안쪽 단추 없음), 숫자·화살표 어디를 눌러도 모아보기 (열려 있으면 닫기)
    assert not js(f"return {R}.querySelector('.box [data-toggle], .box button')")
    js(f"{R}.querySelector('.box[data-gcollect=\"{car}\"] .cnt').click()"); time.sleep(.2)
    assert not js(f"return {R}.querySelector('.collect')")
    js(f"{R}.querySelector('.box[data-gcollect=\"{car}\"]').click()"); time.sleep(1)
    assert head() == '자동차 새 글 3'
    js(f"localStorage.setItem('gm_fm_bar_open', '[]')")                                        # 키워드를 접어 둔 채
    js(f"{R}.querySelector('.box[data-gcollect=\"{car}\"] .cnt').click()"); time.sleep(.2)        # 닫았다가
    js(f"{R}.querySelector('.box[data-gcollect=\"{car}\"]').click()"); time.sleep(1)              # 다시 열면 키워드 줄도 펼침
    assert head() == '자동차 새 글 3' and js(f"return !!{R}.querySelector('.box.open[data-gcollect=\"{car}\"]') && !!{R}.querySelector('.crow a.chip')")
    # 1.10.3 PC: 줄 바로 아래 왼쪽 옆 창, 화면 아래 끝까지, 뒤 어둡게 없음
    side = js(f"const r = {R}.querySelector('.collect').getBoundingClientRect(), b = {R}.querySelector('.bar').getBoundingClientRect(); return [r.left, r.width, Math.round(r.top - b.bottom), Math.round(innerHeight - r.bottom)]")
    assert side[0] == 0 and 280 <= side[1] <= 520 and abs(side[2]) <= 1 and abs(side[3]) <= 1, side
    # 1.10.4: 가운데 본문의 왼쪽 여백에 맞춘 폭 (창 크기를 바꾸면 다시 잼), 280~520px
    iw = js("return innerWidth")
    for w in [x for x in (200, 400, 600) if iw - 2 * x > 220]:
        got = js(f"""let c = document.getElementById('fakewrap'); if (!c) {{ c = document.createElement('div'); c.id = 'fakewrap';
            c.style.cssText = 'position:fixed;top:0;bottom:0;left:50%;background:#eee;z-index:1'; document.body.appendChild(c); }}
            c.style.width = (innerWidth - 2 * {w}) + 'px'; c.style.marginLeft = -(innerWidth / 2 - {w}) + 'px';
            window.dispatchEvent(new Event('resize'));
            return [Math.round({R}.querySelector('.collect').getBoundingClientRect().width), c.getBoundingClientRect().left]""")
        assert abs(got[0] - (520 if got[1] - 8 < 280 else min(520, got[1] - 8))) <= 1, (w, got)   # 1.10.19: 좁으면 가장 넓게
    js("document.getElementById('fakewrap').remove()")
    assert not js(f"return {R}.querySelector('.cdim')")
    # 창이 열려 있는 동안 스크롤해도 얇은 줄로 바뀌지 않음, Esc로 닫힘
    js("window.scrollTo(0, 400)"); time.sleep(.3); js("window.scrollTo(0, 800)"); time.sleep(.3)
    assert js(f"return !!{R}.querySelector('.collect') && !{R}.querySelector('.bar.compact')")
    js("document.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true}))"); time.sleep(.2)
    assert not js(f"return {R}.querySelector('.collect')")
    js("window.scrollTo(0, 0)"); time.sleep(.3)
    page('mid=car&search_target=title_content&search_keyword=%ED%88%AC%EC%8B%BC')                                     # 1.10.1: 닫았으면 다음 화면에서도 닫힘
    assert not js(f"return {R}.querySelector('.collect')")
    # 키워드별: 키워드 순서대로, 같은 글은 두 키워드 아래 모두
    js(f"[...{R}.querySelectorAll('.gname')].find(e => e.textContent === '자동차').click()"); time.sleep(1)
    js(f"{R}.querySelector('[data-cmode=\"kw\"]').click()"); time.sleep(.2)
    secs = js(f"return [...{R}.querySelectorAll('.collect .csec')].map(e => e.textContent)")
    assert secs == ['투싼 · 새 2', '쏘렌토 · 새 2'], secs
    assert [r[0] for r in rows()] == [N + 5, N + 3, N + 5, N + 2], rows()
    js(f"{R}.querySelector('[data-cmode=\"new\"]').click()"); time.sleep(.2)
    # 글을 누르면 읽음 + 그 글로 (이 목록 순서를 이전·다음으로 기억)
    js(f"{R}.querySelector('a.cpost[data-cpost=\"{N + 3}\"]').click()"); time.sleep(1)
    assert d.current_url == f'{BASE}/{N + 3}', d.current_url
    with storage._db() as conn:
        read = json.loads(conn.execute("SELECT read_ids FROM fm_seen WHERE board = 'car' AND keyword = '투싼'").fetchone()[0])
    assert N + 3 in read, read
    # 글 화면: 닫기 전까지 모아보기가 계속 열려 있음(1.10.1, 방금 읽은 글은 빠짐), 이전·다음이 모아보기 순서 (2/3 · 자동차 모아보기), 다음 새 글
    page('x=1', before=f"history.replaceState(null, '', '/{N + 3}');")
    assert head() == '자동차 새 글 2', head()
    assert [r[0] for r in rows()] == [N + 5, N + 2], rows()
    # 1.10.6: 제목을 받는 요청이 안 끝나도(서버가 느려도) 기억해 둔 제목을 바로 보여 줌
    page('x=1', before=f"history.replaceState(null, '', '/{N + 3}');" + """const gx = window.GM_xmlhttpRequest;
        window.GM_xmlhttpRequest = o => o.url.includes('/api/fm-found') ? undefined : gx(o);""")
    assert [r[:2] for r in rows()] == [[N + 5, '투싼 vs 쏘렌토'], [N + 2, '쏘렌토 시승기']], rows()
    page('x=1', before=f"history.replaceState(null, '', '/{N + 3}');")
    pos = js(f"return {R}.querySelector('.pnav .ppos').textContent.replace(/\\s+/g, ' ').trim()")
    assert pos == '2/3 · 자동차 모아보기', pos
    assert js(f"return {R}.querySelector('[data-pnav=\"next\"]').title") == '쏘렌토 시승기 (단축키 j)'
    assert js(f"return {R}.querySelector('[data-pnav=\"new\"]').title").startswith('쏘렌토 시승기')
    # 좁은 PC(본문 왼쪽 여백 280px 미만), 1.10.18: 휴대폰처럼 다른 화면에서는 늘 줄 바로 아래 왼쪽 접힌 한 줄(펼쳐 두었어도),
    # 누르면 가장 넓게(520px, 1.10.19) 펼침, ▴로 다시 접기, 여백이 생기면 펼친 옆 창, 다시 좁아지면 접힌 줄
    fake = lambda w: f"""let c = document.getElementById('fakewrap'); if (!c) {{ c = document.createElement('div'); c.id = 'fakewrap';
        c.style.cssText = 'position:fixed;top:0;bottom:0;left:50%;background:#eee;z-index:1'; document.body.appendChild(c); }}
        c.style.width = (innerWidth - 2 * {w}) + 'px'; c.style.marginLeft = -(innerWidth / 2 - {w}) + 'px';"""
    expanded_max = f"return !!{R}.querySelector('.clist') && !{R}.querySelector('.cmini, .cdim') && Math.round({R}.querySelector('.collect').getBoundingClientRect().width) === 520"
    minirow = f"const m = {R}.querySelector('.bar.top .cmini'), b = {R}.querySelector('.bar').getBoundingClientRect(); if (!m) return null; const r = m.getBoundingClientRect(); return [m.textContent.replace(/\s+/g, ' ').trim(), r.left, Math.round(r.top - b.bottom), r.height < 50]"
    def is_mini():
        m = js(minirow)
        assert m and m[0].startswith('자동차') and '다음: 투싼 vs 쏘렌토' in m[0] and m[1] == 0 and abs(m[2]) <= 1 and m[3], m
        assert not js(f"return {R}.querySelector('.clist, .cdim')")
    page('x=1', before=f"history.replaceState(null, '', '/{N + 3}');" + fake(100))
    is_mini()
    js(f"{R}.querySelector('.cmini').click()"); time.sleep(.2)
    assert js(expanded_max)
    page('x=1', before=f"history.replaceState(null, '', '/{N + 3}');" + fake(100))   # 펼쳐 두었어도 다음 화면은 접힌 채
    is_mini()
    js(f"{R}.querySelector('.cmini').click()"); time.sleep(.2)
    js(f"{R}.querySelector('[data-cfold]').click()"); time.sleep(.2)                     # ▴로 접기
    is_mini()
    js(fake(400) + "window.dispatchEvent(new Event('resize'));"); time.sleep(.2)
    assert js(f"return !!{R}.querySelector('.clist') && !{R}.querySelector('.cmini, [data-cfold]')")
    js(fake(100) + "window.dispatchEvent(new Event('resize'));"); time.sleep(.2)        # 다시 좁아지면 접힌 줄
    is_mini()
    # 1.11.2: 펼친 모아보기 안을 누르면 그대로, 밖(에펨코리아 화면)을 누르면 접힌 줄
    js(f"{R}.querySelector('.cmini').click()"); time.sleep(.2)
    js(f"{R}.querySelector('.collect .chd b').click()"); time.sleep(.2)
    assert js(expanded_max)
    js("document.getElementById('fakewrap').click()"); time.sleep(.2)
    is_mini()
    # 본문 자리를 나중에야 알게 되어도(문서를 다 읽은 뒤) 접힌 줄로
    page('x=1', before=f"history.replaceState(null, '', '/{N + 3}');")
    assert js(f"return !!{R}.querySelector('.clist')")
    js(fake(100) + "window.dispatchEvent(new Event('load'));"); time.sleep(.2)
    is_mini()
    js(fake(400) + "window.dispatchEvent(new Event('resize'));"); time.sleep(.2)
    js("document.getElementById('fakewrap').click()"); time.sleep(.2)                    # 넓으면 밖을 눌러도 옆 창 그대로
    assert js(f"return !!{R}.querySelector('.clist') && !{R}.querySelector('.cmini')")
    js(f"{R}.querySelector('[data-pnav=\"list\"]').click()"); time.sleep(1)
    assert d.current_url.startswith(BASE + '/api/fm-links?mid=car'), d.current_url
    page('mid=car')
    assert head() == '자동차 새 글 2', head()
    assert [r[0] for r in rows()] == [N + 5, N + 2], rows()   # 다시 열면 읽은 글은 빠짐
    # 모두 읽음: 키워드마다 기준이 찾아 둔 가장 큰 번호로
    js(f"{R}.querySelector('[data-creadall]').click()"); time.sleep(1)
    assert head() == '자동차 새 글 0', head()
    assert all(r[3] for r in rows()), rows()
    assert seen_max('투싼') == N + 5 and seen_max('쏘렌토') == N + 5, (seen_max('투싼'), seen_max('쏘렌토'))
    print('COLLECT PC OK')

    # 휴대폰: 묶음 이름(1.10.17, 예전에는 칩 맨 앞 '모아보기 N')을 누르면 줄 위로 올라오는 창, 뒤를 누르면 닫힘.
    # 1.10.2: 화면이 바뀌어 다시 열 때는 키워드 줄 위 한 줄로 접힌 채(뒤 어둡게 없음, 다음 읽을 글), 누르면 펼침·▾로 다시 접기
    storage.fm_seen_found('car', '쏘렌토', [N + 7], {N + 7: '쏘렌토 하이브리드 출고'})
    d.set_window_size(390, 844); time.sleep(.3)
    page('mid=car&search_target=title_content&search_keyword=%ED%88%AC%EC%8B%BC')   # PC에서 열어 둔 것이 이 기기 기억이라 그대로
    mini = lambda: js(f"const m = {R}.querySelector('.bar.bottom .cmini'); return m ? m.textContent.replace(/\s+/g, ' ').trim() : ''")
    assert mini() == '자동차1다음: 쏘렌토 하이브리드 출고 ▴✕', mini()
    assert not js(f"return {R}.querySelector('.cdim, .clist')")
    pad = js(f"return [parseFloat(getComputedStyle(document.documentElement).paddingBottom), {R}.querySelector('.bar').getBoundingClientRect().height + {R}.querySelector('.cmini').getBoundingClientRect().height]")
    assert abs(pad[0] - pad[1]) < 1, pad   # 접힌 줄만큼 아래 여백
    js(f"{R}.querySelector('.cmini .cnx').click()"); time.sleep(.3)                # 누르면 펼침
    assert js(f"return !!{R}.querySelector('.clist') && !!{R}.querySelector('.cdim') && !{R}.querySelector('.cmini')")
    js(f"{R}.querySelector('[data-cfold]').click()"); time.sleep(.2)              # ▾로 접기
    assert mini().startswith('자동차1다음'), mini()
    gp = f"[...{R}.querySelectorAll('.gp')].find(b => b.textContent.startsWith('자동차'))"   # 1.10.17: 묶음 이름이 모아보기 단추 ('모아보기' 칩은 없음)
    assert not js(f"return {R}.querySelector('.chips .mall')")
    js(f"{gp}.click()"); time.sleep(.3)                                          # 접혀 있을 때 묶음 이름은 펼치기
    assert js(f"return !!{R}.querySelector('.clist')")
    js(f"{R}.querySelector('.cdim').click()"); time.sleep(.2)
    assert not js(f"return {R}.querySelector('.collect, .cdim')")
    js(f"{gp}.click()"); time.sleep(1)                                           # 지금 보는 묶음이면 이동 없이 펼친 채
    assert js(f"return !!{R}.querySelector('.bar.bottom .collect .clist') && !!{R}.querySelector('.cdim')")
    assert rows() == [[N + 7, '쏘렌토 하이브리드 출고', ['쏘렌토'], False]], rows()
    box = js(f"const r = {R}.querySelector('.collect').getBoundingClientRect(), b = {R}.querySelector('.bar').getBoundingClientRect(); return [r.left, document.documentElement.clientWidth - r.right, Math.round(r.bottom - b.top)]")
    assert box[0] == 0 and box[1] == 0 and abs(box[2]) <= 1, box
    assert js("return document.documentElement.scrollWidth <= innerWidth")
    page('mid=car')                                                              # 다음 화면: 접힌 채, ✕로 닫으면 닫힌 채 기억
    assert mini().startswith('자동차1다음'), mini()
    js(f"{R}.querySelector('.cmini [data-cclose]').click()"); time.sleep(.2)
    assert not js(f"return {R}.querySelector('.collect, .cdim')")
    page('mid=car&search_target=title_content&search_keyword=%ED%88%AC%EC%8B%BC')
    assert not js(f"return {R}.querySelector('.collect, .cdim')")
    print('COLLECT MOBILE OK')
    severe = [m['message'][:200] for m in d.get_log('browser') if m['level'] == 'SEVERE' and 'fm-link' not in m['message']
              and 'fmkorea' not in m['message'] and 'favicon' not in m['message'] and f'/{N}' not in m['message'] and 'chrome-error' not in m['message']]
    assert not severe, severe
finally:
    d.quit()
print('ALL OK')
