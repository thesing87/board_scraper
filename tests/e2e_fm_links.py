"""에펨코리아 바로가기: 수집하지 않고 게시판에 에펨코리아 검색 링크만 등록. 게시판 편집에서 추가·빼기(직접 입력 포함),
키워드 게시판 제목 아래 링크 줄(A안), 대시보드 '에펨코리아 바로가기' 카드. 합친 게시판의 링크는 옮겨 옴"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
from common import board_admin
import tempfile, threading, time, json, socket, urllib.request, urllib.error, urllib.parse
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

storage.init_db()
B = 'dc:car_new1'
storage.add_category(B)
storage.set_category_checked(B, True, page_name='자동차 갤러리')
tesla, _ = storage.save_group(None, '테슬라', [{'board': B, 'keyword': '테슬라'}])
# 예전 에펨코리아 키워드가 남은 게시판 (키워드 설명 줄에는 디시 키워드만)
mixed, _ = storage.save_group(None, '볼보', [{'board': 'car', 'keyword': '볼보'}, {'board': B, 'keyword': '볼보'}])
fm_only, _ = storage.save_group(None, '삼성', [{'board': 'baseball', 'keyword': '삼성'}])
ai, _ = storage.save_group(None, 'AI', [{'board': B, 'keyword': '클로드'}], fm_links=[{'board': '', 'keyword': 'gpt'}])

with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
board_admin()   # 키워드 게시판은 관리자로 봄 (accounts.py)
BASE = f'http://127.0.0.1:{port}'

def post(body):
    req = urllib.request.Request(BASE + '/api/group', json.dumps({**body, 'password': common.ADMIN_KEY}).encode(), {'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())
def links(gid):
    return [{'board': l['board'], 'keyword': l['keyword']} for l in next(g for g in storage.list_groups() if g['id'] == gid)['fm_links']]

# API: 잘못된 게시판 이름·빈 키워드는 거부, 보내지 않으면 그대로
base = {'action': 'update', 'id': tesla, 'name': '테슬라', 'members': [{'board': B, 'keyword': '테슬라'}]}
assert post({**base, 'fm_links': [{'board': '12345', 'keyword': 'x'}]})[0] == 400
assert post({**base, 'fm_links': [{'board': 'car', 'keyword': ' '}]})[0] == 400
assert post({**base, 'fm_links': [{'board': 'Car', 'keyword': '테슬라'}]})[0] == 200
assert links(tesla) == [{'board': 'car', 'keyword': '테슬라'}]
assert post(base)[0] == 200 and links(tesla) == [{'board': 'car', 'keyword': '테슬라'}]
print('API OK')

o = Options()
for a in ['--headless=new', '--window-size=1440,900']:
    o.add_argument(a)
d = Chrome(options=o)
board_admin(d, BASE)
js = d.execute_script
try:
    d.get(BASE + '/board/'); time.sleep(2.5)
    js("localStorage.setItem('admin_token', '" + common.ADMIN_KEY + "'); updateAdminUI(); document.querySelector('.topbar [data-action=\"open-settings\"]').click()"); time.sleep(0.5)
    js(f"document.querySelector('[data-action=\"edit-group\"][data-group-id=\"{tesla}\"]').click()"); time.sleep(0.4)
    assert js("return [...document.querySelectorAll('#group-fm-board option')].map(o => o.textContent)")[-2:] == ['전체 게시판', '직접 입력…']
    assert '자동차' in js("return document.getElementById('group-fmlinks').textContent")
    # 자동차 게시판에 모델y, 직접 입력으로 해외축구에 손흥민
    js("const s = document.getElementById('group-fm-board'); s.value = 'car'; s.dispatchEvent(new Event('change', {bubbles: true}))")
    js("document.getElementById('group-fm-input').value = '모델y'; document.querySelector('[data-action=\"add-draft-fmlink\"]').click()"); time.sleep(0.2)
    js("const s = document.getElementById('group-fm-board'); s.value = '__custom'; s.dispatchEvent(new Event('change', {bubbles: true}))")
    assert not js("return document.getElementById('group-fm-mid').hidden")
    js("document.getElementById('group-fm-mid').value = 'Football_World'; document.getElementById('group-fm-input').value = '손흥민'; document.querySelector('[data-action=\"add-draft-fmlink\"]').click()"); time.sleep(0.2)
    # 빼기 (모델y)
    js("document.querySelectorAll('[data-action=\"remove-draft-fmlink\"]')[1].click()"); time.sleep(0.2)
    js("document.querySelector('[data-action=\"save-group\"]').click()"); time.sleep(2)
    assert links(tesla) == [{'board': 'car', 'keyword': '테슬라'}, {'board': 'football_world', 'keyword': '손흥민'}], links(tesla)
    # 게시판 화면에는 링크 줄이 없음 (링크는 '에펨 링크' 페이지에서 모아 봄)
    assert not js("return document.querySelector('.fm-links')")
    js(f"openBoard('group:{mixed}')"); time.sleep(1.2)
    sub = js("return document.querySelector('.feed-sub').textContent")
    assert '키워드 볼보' in sub and 'FM' not in sub and 'DC' not in sub, sub
    js(f"openBoard('group:{fm_only}')"); time.sleep(1.2)
    assert '수집하는 키워드 없음' in js("return document.querySelector('.feed-sub').textContent")
    print('BOARD VIEW OK')

    # 게시판 합치기: AI 게시판을 테슬라에 합치면 AI의 바로가기(전체 검색 gpt)도 옮겨 옴
    st, data = post({**base, 'merge_ids': [ai], 'members': [{'board': B, 'keyword': '테슬라'}, {'board': B, 'keyword': '클로드'}]})
    assert st == 200 and links(tesla)[-1] == {'board': '', 'keyword': 'gpt'} and len(links(tesla)) == 3, links(tesla)
    print('MERGE OK')

    # FM키워드 (사이드바 맨 위): 게시판마다 링크, 게시판이 여러 곳이면 키워드마다 게시판 이름, 보기 탭은 숨김
    d.get(BASE + '/board/'); time.sleep(2)
    side = js("return [...document.querySelectorAll('#keyword-groups .kw-item')].map(b => b.textContent.replace(/\\s+/g, ' ').trim())")
    assert side[0].startswith('FM키워드') and side[0].endswith('3') and side[1].startswith('전체'), side
    js("document.querySelector('#keyword-groups [data-action=\"open-fm\"]').click()"); time.sleep(0.8)
    assert js("return document.querySelector('.feed-title').textContent") == 'FM키워드'
    assert js("return document.getElementById('view-bar-tabs').offsetHeight") == 0
    cards = js("return [...document.querySelectorAll('.fmk-card')].map(g => [g.querySelector('.fmk-name').textContent, [...g.querySelectorAll('.fmk-chip')].map(a => [a.querySelector('.fmk-kw').textContent.trim(), a.href, a.target])])")
    print('cards', cards)
    q = urllib.parse.quote('테슬라')
    assert [c[0] for c in cards] == ['테슬라'], cards
    chips = cards[0][1]
    assert chips[0][1] == f'https://www.fmkorea.com/search.php?mid=car&search_target=title_content&search_keyword={q}' and chips[0][2] == '_blank'
    assert chips[0][0] == '자동차테슬라' and chips[2][0] == '전체gpt' and 'football_world' in chips[1][1], chips
    assert '링크 3개' in js("return document.querySelector('.feed-sub').textContent")
    # 게시판 이름을 누르면 그 게시판, 다시 보기 탭이 보임
    js("document.querySelector('.fmk-name').click()"); time.sleep(1)
    assert js("return document.querySelector('.feed-title').textContent").endswith('테슬라') and not js("return document.getElementById('view-bar-tabs').hidden")
    # 휴대폰: 게시판 칩 줄 맨 앞이 FM키워드
    d.set_window_size(390, 844); time.sleep(0.5)
    assert js("return document.querySelector('#chip-row .chip').textContent.trim()") == 'FM키워드'
    js("document.querySelector('#chip-row [data-action=\"open-fm\"]').click()"); time.sleep(0.8)
    assert not js("return document.querySelector('[data-fm-popup]')")   # 휴대폰은 작은 창 스위치 없음 (늘 새 탭)
    assert js("return document.getElementById('view-tabs').offsetHeight") == 0 and js("return document.querySelectorAll('.fmk-chip').length") == 3
    assert js("return document.documentElement.scrollWidth <= innerWidth")
    # 보기 탭바가 없으니 게시판 칩 줄이 화면 맨 아래에 붙음
    assert js("return Math.round(innerHeight - document.getElementById('chip-row').getBoundingClientRect().bottom)") == 0
    d.set_window_size(1440, 900)
    # 대시보드 카드에서 들어오는 주소 (#fm)
    d.get(BASE + '/board/#fm'); time.sleep(2)
    assert js("return document.querySelector('.feed-title').textContent") == 'FM키워드'
    print('FM KEYWORDS VIEW OK')

    # 마지막으로 연 시각: 처음엔 '아직 안 봄', 누르면 서버에 기록되고 '방금 전'. 7일 넘으면 주황 표시, 오래 안 본 순
    assert js("return document.querySelector('.fmk-chip .fmk-when').textContent") == '아직 안 봄'
    main = d.current_window_handle
    js("document.querySelector('.fmk-chip').click()"); time.sleep(1.2)
    for h in d.window_handles:
        if h != main:
            d.switch_to.window(h); d.close()
    d.switch_to.window(main)
    opened = [l for l in next(g for g in storage.list_groups() if g['id'] == tesla)['fm_links'] if l['keyword'] == '테슬라'][0]['last_opened']
    assert opened, '누른 시각이 기록되지 않음'
    assert js("return document.querySelector('.fmk-chip .fmk-when').textContent") == '방금 전'
    with storage._db() as conn, conn:
        conn.execute("UPDATE fm_links SET last_opened = '2020-01-01 00:00:00' WHERE keyword = '손흥민'")
    # 바로가기를 고쳐 저장해도 연 시각은 이어 감
    assert post({**base, 'fm_links': [{'board': 'car', 'keyword': '테슬라'}, {'board': 'football_world', 'keyword': '손흥민'}, {'board': '', 'keyword': 'gpt'}]})[0] == 200
    assert next(g for g in storage.list_groups() if g['id'] == tesla)['fm_links'][0]['last_opened'] == opened
    d.refresh(); time.sleep(2)
    assert '7일 넘게 안 본 링크 1개' in js("return document.querySelector('.feed-sub').textContent")
    assert js("return document.querySelectorAll('.fmk-chip.is-stale').length") == 1
    js("document.querySelector('[data-action=\"fm-sort\"][data-sort=\"stale\"]').click()"); time.sleep(0.3)
    order = js("return [...document.querySelectorAll('.fmk-chip .fmk-kw')].map(e => e.textContent.trim())")
    assert order[0].endswith('gpt') and order[1].endswith('손흥민') and order[2].endswith('테슬라'), order   # 안 본 것 → 오래된 것
    js("document.querySelector('[data-action=\"fm-sort\"][data-sort=\"order\"]').click()"); time.sleep(0.3)
    print('LAST OPENED OK')

    # PC: 작은 창 하나로 엶 (다른 링크도 같은 창), 방금 누른 칩 표시. 스위치를 끄면 새 탭
    main = d.current_window_handle
    def close_others():
        for h in d.window_handles:
            if h != main:
                d.switch_to.window(h); d.close()
        d.switch_to.window(main)
    assert js("return document.querySelector('[data-fm-popup]').checked")
    assert '오른쪽 작은 창' in js("return document.querySelector('.feed-sub').textContent")
    js("window.__opened = []; const o = window.open; window.open = function(u, n, f) { window.__opened.push([u, n, f || '']); return o.apply(this, arguments); }")
    js("document.querySelectorAll('a.fmk-chip')[0].click()"); time.sleep(1)
    js("document.querySelectorAll('a.fmk-chip')[1].click()"); time.sleep(1)
    opened = js("return window.__opened")
    assert [o[1] for o in opened] == ['fmkorea_popup', 'fmkorea_popup'] and 'width=520' in opened[0][2] and 'popup=yes' in opened[0][2], opened
    assert len(d.window_handles) == 2, d.window_handles          # 같은 창을 다시 씀
    assert js("return document.querySelectorAll('.fmk-chip.is-current').length") == 1
    close_others()
    js("document.querySelector('.fmk-popup-switch').click()"); time.sleep(0.3)
    assert not js("return document.querySelector('[data-fm-popup]').checked") and js("return localStorage.getItem('fm_keywords_popup')") == '0'
    js("window.__opened = []; document.querySelectorAll('a.fmk-chip')[0].click()"); time.sleep(1)
    assert js("return window.__opened") == [] and len(d.window_handles) == 2   # 새 탭 (a target=_blank)
    close_others()
    js("document.querySelector('.fmk-popup-switch').click()"); time.sleep(0.3)
    d.refresh(); time.sleep(2)
    print('POPUP OK')

    # 바로 편집: 관리자 기기에만 '편집'. 빼기·추가(엔터), 다른 게시판에 추가
    js("localStorage.removeItem('admin_token'); updateAdminUI(); renderFmKeywords()")
    assert not js("return document.querySelector('[data-action=\"fm-edit\"]')")
    js("localStorage.setItem('admin_token', '" + common.ADMIN_KEY + "'); updateAdminUI(); renderFmKeywords()")
    js("document.querySelector('[data-action=\"fm-edit\"]').click()"); time.sleep(0.3)
    assert js("return document.querySelectorAll('a.fmk-chip').length") == 0 and js("return document.querySelectorAll('.fmk-remove').length") == 3
    js("document.querySelector('.fmk-remove[data-keyword=\"gpt\"]').click()"); time.sleep(1)
    assert [l['keyword'] for l in links(tesla)] == ['테슬라', '손흥민']
    row = f'[data-fm-row="{tesla}"]'
    assert js(f"return document.querySelector('{row} .fmk-board-select').value") in ('car', 'football_world')
    js(f"const r = document.querySelector('{row}'); r.querySelector('.fmk-board-select').value = 'car'; const i = r.querySelector('.fmk-kw-input'); i.value = '모델y'; i.focus()")
    from selenium.webdriver.common.keys import Keys
    d.switch_to.active_element.send_keys(Keys.ENTER); time.sleep(1)
    assert links(tesla)[-1] == {'board': 'car', 'keyword': '모델y'}, links(tesla)
    # 같은 것을 또 넣으면 거부 (알림 창)
    js(f"const r = document.querySelector('{row}'); r.querySelector('.fmk-board-select').value = 'car'; r.querySelector('.fmk-kw-input').value = '모델y'; r.querySelector('[data-action=\"fm-add\"]').click()"); time.sleep(1)
    alert = d.switch_to.alert; assert '이미 등록한' in alert.text; alert.accept()
    # 다른 게시판(볼보)에 직접 입력 게시판으로 추가 → 카드가 새로 생김
    js(f"""const r = document.querySelector('[data-fm-row="other"]'); r.querySelector('.fmk-group-select').value = '{mixed}';
          const s = r.querySelector('.fmk-board-select'); s.value = '__custom'; s.dispatchEvent(new Event('change', {{bubbles: true}}));""")
    assert not js("return document.querySelector('[data-fm-row=\"other\"] .fmk-mid-input').hidden")
    js("""const r = document.querySelector('[data-fm-row="other"]'); r.querySelector('.fmk-mid-input').value = 'car';
          r.querySelector('.fmk-kw-input').value = 'ex30'; r.querySelector('[data-action="fm-add"]').click()"""); time.sleep(1)
    assert links(mixed) == [{'board': 'car', 'keyword': 'ex30'}], links(mixed)
    assert [c for c in js("return [...document.querySelectorAll('.fmk-name')].map(e => e.textContent)")] == ['테슬라', '볼보']
    # 암호 없이 추가하면 거부
    req = urllib.request.Request(BASE + '/api/fm-link', json.dumps({'action': 'add', 'group_id': tesla, 'board': 'car', 'keyword': 'x', 'password': 'wrong'}).encode(), {'Content-Type': 'application/json'})
    try:
        urllib.request.urlopen(req); raise AssertionError('암호 없이 추가됨')
    except urllib.error.HTTPError as e:
        assert e.code == 401
    js("document.querySelector('[data-action=\"fm-edit\"]').click()"); time.sleep(0.3)
    assert js("return document.querySelectorAll('a.fmk-chip').length") == 4
    d.set_window_size(390, 844); time.sleep(0.4)
    js("document.querySelector('[data-action=\"fm-edit\"]').click()"); time.sleep(0.3)
    assert js("return document.documentElement.scrollWidth <= innerWidth")
    js("document.querySelector('[data-action=\"fm-edit\"]').click()"); time.sleep(0.3)
    d.set_window_size(1440, 900)
    js("localStorage.removeItem('admin_token')")
    print('EDIT OK')

    # 대시보드 카드 (머리를 누르면 링크 페이지)
    d.get(BASE + '/'); time.sleep(2.5)
    body = js("return document.getElementById('fmlinks-body').textContent")
    hrefs = js("return [...document.querySelectorAll('#fmlinks-body .fm-chip')].map(a => a.href)")
    assert '테슬라' in body and '볼보' in body and len(hrefs) == 4 and hrefs[-1].endswith('search_keyword=ex30'), hrefs
    assert js("return document.getElementById('fmlinks-sub').textContent") == '검색 링크 4개 · 새 창'
    assert js("return document.querySelector('#card-fmlinks .card-head').getAttribute('href')") == '/board/#fm'
    d.set_window_size(390, 844); time.sleep(0.5)
    assert js("return document.documentElement.scrollWidth <= innerWidth")
    print('DASHBOARD OK')
finally:
    d.quit()
    srv.shutdown()
print('FM LINKS OK')
