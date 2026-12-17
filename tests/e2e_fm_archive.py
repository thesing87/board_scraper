"""FM키워드 줄 1.9.0~1.9.1: 새 글이 한 쪽을 넘칠 때 안내('다음 쪽 보기 ▶', 칩 '새 N+'), 글 화면의 '보관'(보고 있는 화면의 본문·댓글을
그 FM키워드 카드의 보관함에 담음), 찾은 새 글 제목을 하루 요약용으로 보냄. 하루 요약 메시지(fm_digest)도 확인.
에펨코리아에는 접속하지 않도록 로컬 페이지에서 GM_* 함수를 흉내 내어 시험"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
from common import board_admin
import tempfile, threading, time, socket, json, urllib.request, urllib.parse
from datetime import datetime
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, fm_digest, accounts
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

storage.init_db()
B = 'dc:car_new1'
storage.add_category(B)
storage.set_category_checked(B, True, page_name='자동차 갤러리')
GID, _ = storage.save_group(None, '자동차', [{'board': B, 'keyword': '차'}], fm_links=[{'board': 'car', 'keyword': '투싼'}])
NO = 9000000000
storage.fm_seen_init('car', '투싼', NO)

with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
board_admin()   # 키워드 게시판은 관리자로 봄 (accounts.py)
SCRIPT_KEY = accounts.new_script_key()   # FM키워드 줄은 관리자 페이지에서 만든 스크립트 키를 씀 (관리자 암호는 없음)
BASE = f'http://127.0.0.1:{port}'
with urllib.request.urlopen(BASE + '/fm-keywords.user.js') as r:
    script = r.read().decode('utf-8')
assert '// @version      1.12.0' in script

SHIM = """
const realMatch = window.matchMedia.bind(window);
window.matchMedia = q => q.includes('pointer') ? { matches: false } : realMatch(q);
window.GM_getValue = (k, d) => { const v = localStorage.getItem('gm_' + k); return v === null ? d : JSON.parse(v); };
window.GM_setValue = (k, v) => localStorage.setItem('gm_' + k, JSON.stringify(v));
window.GM_xmlhttpRequest = o => fetch(o.url, { method: o.method, headers: o.headers, body: o.data, keepalive: true })
    .then(r => r.text().then(t => o.onload({ status: r.status, responseText: t }))).catch(e => o.onerror(e));
"""
KW = urllib.parse.quote('투싼')
SEARCH = f'mid=car&search_target=title_content&search_keyword={KW}'
post_q = lambda no: f'{SEARCH}&document_srl={no}'
rows = lambda nos: '<table class="bd_lst"><tbody>' + ''.join(
    f'<tr><td class="title"><a class="hx" href="/api/fm-links?{post_q(no)}">투싼 글 {no - NO}</a></td></tr>' for no in nos) + '</tbody></table>'

o = Options()
for a in ['--headless=new', '--window-size=1280,900']:
    o.add_argument(a)
d = Chrome(options=o)
board_admin(d, BASE)
d.execute_cdp_cmd('Network.enable', {})
d.execute_cdp_cmd('Network.setBlockedURLs', {'urls': ['*fmkorea.com*']})
js = d.execute_script
R = "document.getElementById('keyword-monitor-fm-bar').shadowRoot"


def inject(body):
    js("document.body.innerHTML = arguments[0]", body)
    js(SHIM + script)
    for _ in range(30):
        if js("const h = document.getElementById('keyword-monitor-fm-bar'); return !!(h && h.shadowRoot.querySelector('.bar'))"):
            break
        time.sleep(0.2)
    time.sleep(0.8)


def page(query, body='<div style="height:300px">에펨코리아 글</div>'):
    for _ in range(3):
        d.get(BASE + '/api/fm-links?' + query); time.sleep(0.4)
        if d.current_url.startswith(BASE):
            break
    inject(body)


def until(check, tries=30):
    for _ in range(tries):
        value = check()
        if value:
            return value
        time.sleep(0.2)
    return check()


note = lambda: js("const n = document.querySelector('.kmfm-note'); return n ? n.textContent.replace(/\\s+/g, ' ').trim() : ''")
badge = lambda: js(f"const b = {R}.querySelector('a.chip .newb'); return b ? b.textContent : ''")
side = lambda: js(f"const s = {R}.querySelector('.side'); return s ? s.textContent.replace(/\\s+/g, ' ').trim() : ''")
# 1.11.2: 보관 단추는 글 본문 제목 줄(h1 맨 앞, 오른쪽으로 띄움)의 따로 감싼 칸
A = "document.getElementById('keyword-monitor-fm-archive')"
arc = lambda: js(f"const h = {A}; const w = h && h.shadowRoot.querySelector('.wrap'); return w ? w.textContent.replace(/\\s+/g, ' ').trim() : ''")
arc_click = lambda sel: js(f"{A}.shadowRoot.querySelector('{sel}').click()")

POST_BODY = """
<div class="rd_hd"><div class="board"><div class="top_area"><h1><span class="np_18px_span">투싼 하이브리드 후기</span></h1>
  <span class="date m_no">2026.11.25 14:02</span></div>
  <div class="btm_area"><div class="side"><a class="member_plate">차덕후</a></div>
  <div class="side fr"><span>조회 수 <b>1,204</b></span><span>추천 수 <b>12</b></span><span>댓글 <b>2</b></span></div></div></div></div>
<div class="rd_body"><article><div class="xe_content"><p>연비가 <b>좋아요</b></p><script>window.bad = 1</script>
  <img src="//image.fmkorea.com/files/attach/new/20261125/a.jpg"></div></article></div>
<div id="cmtPosition"><ul class="fdb_lst_ul">
  <li class="fdb_itm"><div class="meta"><a>갑</a><span class="date">1 시간 전</span></div><div class="comment-content"><div class="xe_content">저도 타요</div></div></li>
  <li class="fdb_itm" style="margin-left:2%"><div class="meta"><a>을</a></div><div class="comment-content"><div class="xe_content">답글</div></div></li>
</ul></div>"""

try:
    # 1쪽이 모두 새 글: 다음 쪽에 더 있을 수 있음, 칩은 '새 3+'
    page(SEARCH, rows([NO + 5, NO + 4, NO + 3]))
    assert until(lambda: '다음 쪽에도 더 있을 수 있음' in note()), note()
    assert note().startswith('안 읽은 새 글 3개'), note()
    href = js("return document.querySelector('[data-kmfm-next]').getAttribute('href')")
    assert 'page=2' in href and 'search_keyword' in href, href
    assert until(lambda: badge() == '새 3+'), badge()
    assert js("return document.querySelectorAll('.kmfm-line').length") == 0
    # 찾은 새 글 제목이 서버에 (하루 요약)
    titles = until(lambda: {r['no']: r['title'] for r in storage.fm_digest('2000-01-01')[0]['links'][0]['titles']}
                   if storage.fm_digest('2000-01-01') else None)
    assert titles == {NO + 5: '투싼 글 5', NO + 4: '투싼 글 4', NO + 3: '투싼 글 3'}, titles
    # 2쪽: 마지막으로 읽은 곳(기준)이 보이면 넘침이 풀림, 구분선
    page(SEARCH + '&page=2', rows([NO + 2, NO - 1, NO - 2]))
    assert until(lambda: note().startswith('안 읽은 새 글 1개')) and '다음 쪽' not in note(), note()
    assert js("return document.querySelectorAll('.kmfm-line').length") == 1
    assert until(lambda: badge() == '새 4'), badge()
    # 1.9.1: 2쪽까지 보고 1쪽에 돌아오면 '다음 쪽 보기'가 다시 뜨지 않음 (이어서 확인한 범위를 기억)
    page(SEARCH, rows([NO + 5, NO + 4, NO + 3]))
    assert until(lambda: note().startswith('안 읽은 새 글 3개')), note()
    assert '다음 쪽' not in note() and not js("return !!document.querySelector('[data-kmfm-next]')"), note()
    assert until(lambda: badge() == '새 4'), badge()
    print('OVERFLOW OK')

    # 글 화면(검색에서 연 글): 제목 줄 '보관' → 비밀번호 → 보관됨 (키워드 줄에는 보관 단추 없음)
    page(post_q(NO + 4), POST_BODY)
    assert until(lambda: arc() == '보관'), arc()
    assert js(f"return {A}.parentElement.matches('.top_area h1')")
    assert '보관' not in side(), side()
    js("document.title = '투싼 하이브리드 후기 - 자동차 - 에펨코리아'")
    arc_click('[data-archive]')
    assert until(lambda: js(f"return !!{A}.shadowRoot.querySelector('[data-arcpwd]')"))
    js(f"const i = {A}.shadowRoot.querySelector('[data-arcpwd]'); i.value = 'wrong'; i.dispatchEvent(new Event('input', {{bubbles: true}}))")
    arc_click('[data-arcgo]')
    assert until(lambda: '스크립트 키가 맞지 않습니다' in js(f"return {A}.shadowRoot.querySelector('.picker').textContent")), arc()
    assert not storage.fm_archive_status(str(NO + 4))['saved']
    js(f"const i = {A}.shadowRoot.querySelector('[data-arcpwd]'); i.value = '{SCRIPT_KEY}'; i.dispatchEvent(new Event('input', {{bubbles: true}}))")
    arc_click('[data-arcgo]')
    assert until(lambda: arc() == '✓ 보관됨 · 댓글 2댓글 더하기'), arc()
    assert not js(f"return !!{A}.shadowRoot.querySelector('.picker')")
    assert js("return JSON.parse(localStorage.getItem('gm_fm_script_key'))") == SCRIPT_KEY
    status = storage.fm_archive_status(str(NO + 4))
    assert status['saved'] and status['comments'] == 2, status
    # 1.11.2: FM키워드 게시판에는 들어가지 않고 에펨 보관함에만 (원래 게시판으로 묶음)
    assert storage.query_all_posts(0, 10, group_id=GID, saved_only=True)[0] == 0
    total, posts = storage.query_fm_saved(0, 10)
    assert total == 1, total
    p = posts[0]
    assert (p['title'], p['author'], p['views'], p['votes'], p['link']) == (
        '투싼 하이브리드 후기', '차덕후', '1204', '12', f'https://www.fmkorea.com/{NO + 4}'), p
    assert 'keyword-monitor' not in p['title']
    body = ' '.join(p['content'])
    assert '<b>좋아요</b>' in body and 'script' not in body and 'https://image.fmkorea.com/files/attach/new/20261125/a.jpg' in body, body
    assert [(c['author'], c['depth']) for c in p['comments']] == [('갑', 0), ('을', 1)], p['comments']
    assert not p['is_new'] and 'keywords' not in p, p
    # 게시판: 글 머리에 게시판 링크가 없는 화면이면 주소(mid)와 창 제목에서
    assert p['fm_board'] == {'key': 'car', 'name': '자동차'}, p['fm_board']
    assert storage.fm_saved_summary() == {'total': 1, 'boards': [{'key': 'car', 'name': '자동차', 'count': 1}]}
    # 다시 열면 '보관됨' (서버에 물어봄), 댓글 더하기로 새 댓글이 더해짐
    page(post_q(NO + 4), POST_BODY.replace('</ul>', '<li class="fdb_itm"><div class="meta"><a>병</a></div><div class="xe_content">새 댓글</div></li></ul>'))
    assert until(lambda: arc() == '✓ 보관됨 · 댓글 2댓글 더하기'), arc()
    arc_click('[data-archive]')
    assert until(lambda: arc().startswith('✓ 보관됨 · 댓글 3')), arc()
    assert storage.fm_archive_status(str(NO + 4))['comments'] == 3
    print('ARCHIVE PC OK')

    # FM키워드에 없는 글(인기글 등)도 보관: 키워드 연결 없이 에펨 보관함에만. 댓글이 여러 쪽이면 '댓글 더하기'로 쪽마다 더함
    OTHER = NO + 77
    cm = lambda cid, who, text, extra='': (f'<li id="comment_{cid}" class="fdb_itm{extra}"><div class="meta"><a>{who}</a></div>'
                                           f'<div class="comment-content"><div class="xe_content">{text}</div></div></li>')
    other_body = lambda comments: POST_BODY.replace('투싼 하이브리드 후기', '오늘 퇴근길 노을').split('<div id="cmtPosition">')[0] + \
        f'<div id="cmtPosition"><ul class="fdb_lst_ul">{comments}</ul></div>'
    last_page = cm(901, '베스트', '배경화면 각', ' comment_best') + cm(950, '정', '셋째 쪽 댓글') + cm(951, '무', '답글이에요')
    page(f'mid=humor&document_srl={OTHER}', other_body(last_page))
    js("document.title = '오늘 퇴근길 노을 - 유머/움짤/이슈 - 에펨코리아'")
    assert until(lambda: arc() == '보관'), arc()
    arc_click('[data-archive]')
    assert until(lambda: arc().startswith('✓ 보관됨 · 댓글 3')), arc()
    # 앞 쪽 댓글을 열고 더함 (겹치는 댓글 없음 → 번호가 작으니 앞에), 베스트 댓글은 그대로
    page(f'mid=humor&document_srl={OTHER}&cpage=1', other_body(cm(901, '갑', '첫 댓글') + cm(902, '을', '둘째 댓글')))
    assert until(lambda: arc().startswith('✓ 보관됨 · 댓글 3')), arc()
    arc_click('[data-archive]')
    assert until(lambda: arc().startswith('✓ 보관됨 · 댓글 5')), arc()
    # 마지막 쪽을 다시: 지워진 댓글(951)은 남고, 그 사이 달린 댓글(952)은 950 뒤에
    page(f'mid=humor&document_srl={OTHER}', other_body(cm(901, '베스트', '배경화면 각', ' comment_best') + cm(950, '정', '셋째 쪽 댓글 (수정)') + cm(952, '기', '새로 달림')))
    arc_click('[data-archive]')
    assert until(lambda: arc().startswith('✓ 보관됨 · 댓글 6')), arc()
    total, saved = storage.query_fm_saved(0, 10)
    assert total == 2 and saved[0]['id'] == str(OTHER) and saved[0]['fm_board'] == {'key': 'humor', 'name': '유머/움짤/이슈'}, saved
    assert 'keywords' not in saved[0], saved[0]
    assert [(c['author'], c.get('best', False)) for c in saved[0]['comments']] == [
        ('베스트', True), ('갑', False), ('을', False), ('정', False), ('기', False), ('무', False)], saved[0]['comments']
    assert '셋째 쪽 댓글 (수정)' in ' '.join(saved[0]['comments'][3]['content'])
    total, saved = storage.query_fm_saved(0, 10, 'car')
    assert total == 1 and saved[0]['id'] == str(NO + 4)
    # 키워드에 걸리지 않은 보관 글도 글 정리(_DROP_UNLINKED_POSTS_SQL)에서 남음
    with storage._db() as conn, conn:
        conn.execute(storage._DROP_UNLINKED_POSTS_SQL)
    assert storage.fm_archive_status(str(OTHER))['saved']
    # 대시보드 /api/state·/api/posts
    with urllib.request.urlopen(BASE + '/api/state') as r:
        st = json.loads(r.read())
    assert st['fm_saved']['total'] == 2, st['fm_saved']
    with urllib.request.urlopen(BASE + '/api/posts?fm_saved=1&fm_board=humor') as r:
        data = json.loads(r.read())
    assert data['total'] == 1 and data['posts'][0]['id'] == str(OTHER), data
    print('ARCHIVE ANY OK')

    # 1.11.2: 인기글(포텐 터짐) 주소 '/best/글번호'로 연 글에도 보관 단추
    # (시험 서버에는 그런 주소가 없으므로 아무 화면을 연 뒤 주소만 바꿈)
    d.get(BASE + '/api/fm-links'); time.sleep(0.4)
    js(f"history.replaceState(null, '', '/best/{NO + 88}')")
    # 1.11.2: 글 머리의 원래 게시판 링크(a.mid)로 묶음 (창 제목·숨은 칸의 'best'가 아니라)
    js("document.title = '코스프레 - 포텐 터짐 최신순 - 에펨코리아'")
    inject(POST_BODY.replace('<h1>', '<a href="/best">포텐 터짐 최신순</a><a class="mid" href="/humor">유머/움짤/이슈</a><input type="hidden" name="mid" value="best"><h1>'))
    assert until(lambda: arc() == '보관'), arc()
    arc_click('[data-archive]')
    assert until(lambda: arc().startswith('✓ 보관됨')), arc()
    total, saved = storage.query_fm_saved(0, 10)
    # '모두'는 게시판별로 (가장 최근에 보관한 게시판부터), 그 안은 최근 보관 순
    assert [(s['id'], s['fm_board']['key']) for s in saved] == [(str(NO + 88), 'humor'), (str(OTHER), 'humor'), (str(NO + 4), 'car')], saved
    assert storage.fm_saved_summary()['boards'] == [{'key': 'humor', 'name': '유머/움짤/이슈', 'count': 2},
                                                    {'key': 'car', 'name': '자동차', 'count': 1}]
    print('ARCHIVE BEST OK')

    # 휴대폰: 짧게 '✓ N'
    d.set_window_size(390, 844); time.sleep(.3)
    page(post_q(NO + 4), POST_BODY)
    assert until(lambda: arc() == '✓ 3＋댓글'), arc()
    assert js("return document.documentElement.scrollWidth <= innerWidth")
    # 제목 줄을 찾지 못하는 화면이면 키워드 줄에
    page(post_q(NO + 4), POST_BODY.replace('<h1>', '<h2>').replace('</h1>', '</h2>'))
    assert until(lambda: '✓ 3' in side()), side()
    assert not js(f"return !!{A}")
    print('ARCHIVE MOBILE OK')

    # 하루 요약: 안 읽은 글(NO+5·NO+3·NO+2, NO+4는 열어서 읽음)
    sent = []
    fm_digest._send_html = lambda base, text, what: sent.append(text) or True
    assert fm_digest.send_if_due(datetime(2026, 11, 26, 9, 0))
    assert not fm_digest.send_if_due(datetime(2026, 11, 26, 10, 0))      # 하루 한 번
    text = sent[0]
    assert '찾은 새 글 4 · 안 읽음 3' in text and '<b>자동차</b>' in text and '· 투싼' in text, text
    assert f'<a href="https://www.fmkorea.com/{NO + 5}">투싼 글 5</a>' in text and '투싼 글 4' not in text, text
    assert fm_digest.build_message([]) is None
    print('DIGEST OK')

    # 그 뒤 새 글이 한 쪽 넘게 올라와 이어서 본 범위와 떨어지면 다시 '다음 쪽 보기'
    d.set_window_size(1280, 900); time.sleep(.3)
    page(SEARCH, rows([NO + 12, NO + 11, NO + 10]))
    assert until(lambda: '다음 쪽에도 더 있을 수 있음' in note()), note()
    assert until(lambda: badge().endswith('+')), badge()
    # 2쪽(바로 아래, 앞서 본 범위에 닿음)을 보면 1쪽에 돌아와도 풀린 채
    page(SEARCH + '&page=2', rows([NO + 9, NO + 6, NO + 5]))
    assert until(lambda: note() != '') and '다음 쪽' not in note(), note()
    page(SEARCH, rows([NO + 12, NO + 11, NO + 10]))
    assert until(lambda: note().startswith('안 읽은 새 글')) and '다음 쪽' not in note(), note()
    assert until(lambda: not badge().endswith('+')), badge()
    print('OVERFLOW AGAIN OK')
finally:
    d.quit()
    srv.shutdown()
