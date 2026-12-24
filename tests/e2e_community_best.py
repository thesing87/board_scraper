"""키워드 게시판 인기글의 '커뮤니티 베스트'·'유튜브' 화면 (app-community.js, /board/#popular). 자료 쪽은 test_community.py
- 한 줄기 목록: 인기순·지금 뜨는·최신순, 사이트 칩, 30개씩 더 보기, 날짜, 읽은 글 흐리게
- 읽는 화면: 본문·사진·댓글, 앞뒤 글(단추·←→), 뒤로 가기·Esc·바깥으로 닫기, 보관, 원문 주소
- 안 볼 것 빼기(회원마다 저장), 관리 화면의 모으는 곳(켜고 끄기, 갤러리 확인·더하기·빼기)
- 유튜브 카드와 플레이어 창, 휴대폰 폭 넘침 없음, 어두운 화면"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
from common import shot_dir, board_admin
import tempfile, threading, socket, time
from datetime import date, datetime, timedelta
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', DDNS_URL='https://example.test', MEMES='0')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, memes, community, community_read
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

D = lambda n: (date.today() - timedelta(days=n)).isoformat()


def row(source, key, title, board, day, hm, votes=None, comments=None):
    return {'source': source, 'post_key': key, 'title': title, 'board': board, 'author': 'a', 'link': f'https://example.test/{source}/{key}',
            'day': day, 'posted_at': f'{day} {hm}:00', 'votes': votes, 'comments': comments}


rows = [row('dcbest', f'd{i}', f'실베 글 {i}', '중갤', D(0), f'00:{i:02d}', 100 + i, 20) for i in range(40)]
rows += [row('dcbest', 'top', '실베 <b>으뜸</b> 글', '중갤', D(0), '00:00', 5000, 800),
         row('dcbest', 'gone', '지워진 실베 글', '기갤', D(0), '00:00', 4000, 700),
         row('baseball_best', 'b1', '야갤 개념글 하나', '야갤', D(0), '00:50', 50, 10),
         row('singlebungle', 's1', '싱글벙글 글', '싱갤', D(0), '00:55', 50, 10),
         row('todayhumor', 'o1', '오유 광고 글', '오유', D(0), '00:45', 10, 2),
         {**row('youtube', 'y1', '유튜브 영상', '유튜브', D(0), '07:00'), 'author': '채널명', 'category': '17', 'link': 'https://www.youtube.com/watch?v=vidAAAAAAA1'},
         {**row('youtube', 'y2', '옛 유튜브 영상', '유튜브', D(0), '06:00'), 'author': 'UCabcdefghijklmnopqrstuv', 'category': '15', 'link': 'https://www.youtube.com/watch?v=vidBBBBBBB2'},
         {**row('youtube', 'y4', '분류 모르는 영상', '유튜브', D(0), '04:00'), 'author': '채널명'},
         {**row('youtube', 'y3', '세로 쇼츠 영상', '쇼츠', D(0), '05:00'), 'author': '쇼츠채널', 'link': 'https://www.youtube.com/watch?v=abcdefghijk'},
         row('dcbest', 'old', '어제 실베 글', '기갤', D(1), '08:00'),
         row('baseball', 'notice', '야갤 오래된 고정 공지', '야갤', D(20), '09:00')]   # 첫날로 치지 않음
memes._save(rows)
assert 'baseball_best' not in memes.COUNTED_SOURCES and 'baseball_best' not in [x['key'] for x in memes.analyze()['sources']]

PNG = bytes.fromhex('89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c6360f8cf500f0003860180fd6a3a390000000049454e44ae426082')
fetched = []


def fake_fetch(link, kind):
    fetched.append(link)
    if link.endswith('/gone'):
        return {'deleted': True}
    if link.endswith('/b1'):
        raise Exception('응답 500')
    img = lambda n: {'img': community_read.proxied(f'https://dcimg1.dcinside.co.kr/viewimage.php?id={n}')}
    return community_read._body([{'p': '첫 문단 <script>window.hacked = 1</script>'}, img(1), {'p': '주소 https://example.test/a?b=1&c=2 끝'}, img(2), img('broken'), {'ext': 'video'}],
                                5100, 3, '글쓴이', '12.25 00:00', _esno='x')


community_read._fetch, community_read.PAGE_HOSTS['example.test'] = fake_fetch, 'dc'
community_read._dc_comments = lambda link, data: ([
    {'a': '가나', 't': '12.25 00:10', 'x': '첫 댓글\n<b>둘째 줄</b>', 'd': 0, 'v': 4, 'w': False, 'img': ''},
    {'a': '글쓴이', 't': '12.25 00:11', 'x': '답글', 'd': 1, 'v': 0, 'w': True, 'img': community_read.proxied('https://dcimg5.dcinside.com/dccon.php?no=1')}], 3)
community_read.fetch_image = lambda url: None if 'broken' in url else (PNG, 'image/png')
community.check_gallery = lambda text: {'gallery': 'food', 'path': 'board', 'name': '음식', 'full_name': '음식', 'per_day': {'0': 42.0, '30': 12.0, '50': 0.4},
                                        'posts': [{'title': '맛있는 <i>글</i>', 'votes': 77, 'comments': 8}]} if 'food' in text else community.parse_gallery(text)

with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
board_admin()   # 키워드 게시판은 관리자로 봄 (accounts.py)
SHOTS = shot_dir('community_best')
o = Options()
for a in ['--headless=new', '--window-size=1280,1000']:
    o.add_argument(a)
o.set_capability('goog:loggingPrefs', {'browser': 'ALL'})
d = Chrome(options=o)
board_admin(d, BASE)
js = d.execute_script


def wait(cond, timeout=8):
    end = time.time() + timeout
    while time.time() < end:
        try:
            if cond():
                return
        except Exception:
            pass
        time.sleep(.1)
    raise AssertionError('시간 초과')


txt = lambda sel: js("const e = document.querySelector(arguments[0]); return e ? e.textContent.replace(/\\s+/g, ' ').trim() : null", sel)
click = lambda sel: js("document.querySelector(arguments[0]).click()", sel)
key = lambda k: js(f"document.dispatchEvent(new KeyboardEvent('keydown', {{key: '{k}', bubbles: true}}))")
names = lambda: js("return [...document.querySelectorAll('.cm-name')].map(e => e.textContent)")
shown = lambda sel: js("const e = document.querySelector(arguments[0]); return !!e && !e.hidden", sel)
sort_to = lambda k: js("const s = document.querySelector('.cm-chips select'); s.value = arguments[0]; s.dispatchEvent(new Event('change', {bubbles: true}))", k)
cards_js = "return [...document.querySelectorAll('.popular-card')].map(c => [c.querySelector('.popular-board').textContent.replace(/\\s+/g, ' ').trim(), c.querySelectorAll('.community-row').length])"
no_overflow = lambda: js("return document.documentElement.scrollWidth <= innerWidth")
try:
    d.get(BASE + '/board/#popular')
    wait(lambda: js("return !!document.querySelector('[data-action=popular-mode][data-mode=community]')"))
    assert js("return document.querySelector('[data-action=popular-mode][data-mode=boards]').getAttribute('aria-pressed')") == 'true'
    click('[data-action=popular-mode][data-mode=community]')
    wait(lambda: txt('.feed-title') == '커뮤니티 베스트')
    # ---- 한 줄기 목록
    got = names()
    assert len(got) == 30 and got[0] == '실베 <b>으뜸</b> 글' and got[1] == '지워진 실베 글', got[:3]
    assert txt('.cm-row .cm-meta') == '중갤00:00추천 5,000댓글 800' and js("const a = document.querySelector('.cm-row'); return [a.tagName, a.getAttribute('href'), a.target]") == ['A', 'https://example.test/dcbest/top', '_blank']
    assert '4곳 글 45개' in txt('.feed-sub'), txt('.feed-sub')
    assert txt('.community-days b') == '오늘' and js("return document.querySelector('.community-days [aria-label=다음날]').disabled")
    chips = js("return [...document.querySelectorAll('.cm-chip')].slice(1).map(b => b.textContent.trim())")
    assert chips == ['전체', '실베', '싱갤', '야갤', '오유', '보관', '안 볼 것 빼기', '모으는 곳'], chips
    assert js("return document.body.classList.contains('community-mode')") and txt('.cm-more') == '15개 더 보기'
    click('.cm-more')
    assert len(names()) == 45 and not shown('.cm-more')
    d.save_screenshot(os.path.join(SHOTS, 'list.png'))
    sort_to('latest')
    assert names()[:2] == ['싱글벙글 글', '야갤 개념글 하나']
    d.refresh()   # 고른 순서와 보기를 기억
    wait(lambda: names()[:1] == ['싱글벙글 글'])
    sort_to('pop')
    click('.cm-chip[data-key=todayhumor]')
    wait(lambda: names() == ['오유 광고 글'])
    assert txt('.cm-chip[aria-pressed=true]') == '오유'
    click('.cm-chip[data-key=""]')
    wait(lambda: len(names()) == 30)

    # ---- 읽는 화면
    y = js("window.scrollTo(0, 300); return scrollY")
    click('.cm-row')
    assert txt('.cm-pos') == '인기순 1 / 45' and js("return document.body.classList.contains('viewer-open')") and js("return location.href").startswith(BASE)
    wait(lambda: js("return document.querySelectorAll('.cm-comment').length") == 2)
    assert txt('.cm-title') == '실베 <b>으뜸</b> 글' and txt('#cm-content p') == '첫 문단 <script>window.hacked = 1</script>' and not js("return window.hacked")
    assert js("return document.querySelector('#cm-content a').getAttribute('href')") == 'https://example.test/a?b=1&c=2'
    assert '추천 5,100' in txt('#cm-reader-meta') and '글쓴이' in txt('#cm-reader-meta')
    js("document.querySelector('.cm-body').scrollTop = 9999")
    wait(lambda: js("return document.querySelectorAll('#cm-content img').length") == 2)   # 못 받은 사진은 안내로
    assert '사진을 불러오지 못했어요' in txt('#cm-content') and '영상은 원문에서' in txt('#cm-content')
    wait(lambda: not js("return document.querySelector('.cm-img.is-waiting')"))
    assert js("return [...document.querySelectorAll('.cm-say')].map(e => e.innerHTML)") == ['첫 댓글<br>&lt;b&gt;둘째 줄&lt;/b&gt;', '답글'] and txt('.cm-op') == '글쓴이'
    assert js("return document.querySelector('.cm-foot a').getAttribute('href')") == 'https://example.test/dcbest/top' and js("return document.querySelector('.cm-foot [data-step=\"-1\"]').disabled")
    box = js("const r = document.querySelector('.cm-panel').getBoundingClientRect(); return [Math.round(r.width), Math.round(innerWidth - r.right)]")
    assert box == [760, 0], box
    d.save_screenshot(os.path.join(SHOTS, 'reader.png'))
    click('.cm-star')
    wait(lambda: js("return document.querySelector('.cm-star').getAttribute('aria-pressed')") == 'true')
    key('ArrowRight')
    wait(lambda: txt('#cm-content') == '삭제된 글이에요.')
    assert txt('.cm-pos') == '인기순 2 / 45'
    click('.cm-foot [data-step="1"]')
    wait(lambda: txt('.cm-pos') == '인기순 3 / 45' and js("return document.querySelectorAll('.cm-comment').length") == 2)
    key('ArrowLeft')
    key('ArrowLeft')
    wait(lambda: txt('.cm-pos') == '인기순 1 / 45' and js("return document.querySelectorAll('.cm-comment').length") == 2)
    assert fetched.count('https://example.test/dcbest/top') == 1   # 읽은 글은 다시 받지 않음
    d.back()   # 휴대폰의 뒤로 가기: 읽는 화면만 닫힘
    wait(lambda: not shown('#cm-reader'))
    assert txt('.feed-title') == '커뮤니티 베스트' and js("return scrollY") == y and not js("return document.body.classList.contains('viewer-open')")
    assert js("return document.querySelectorAll('.cm-row.is-read').length") == 3 and js("return document.querySelector('.cm-row .cm-saved') !== null")
    click('.cm-row')
    key('Escape')
    wait(lambda: not shown('#cm-reader'))
    click('.cm-row')
    js("document.getElementById('cm-reader').click()")   # 바깥
    wait(lambda: not shown('#cm-reader'))
    # 못 읽은 글은 다시 불러오기
    js("[...document.querySelectorAll('.cm-row')].find(a => a.textContent.includes('야갤 개념글')) || document.querySelector('.cm-more').click()")
    js("[...document.querySelectorAll('.cm-row')].find(a => a.textContent.includes('야갤 개념글')).click()")
    wait(lambda: '글을 읽지 못했어요' in txt('#cm-content') and shown('#cm-content [data-action=cm-retry]'))
    key('Escape')
    wait(lambda: not shown('#cm-reader'))
    d.refresh()   # 읽음·보관은 서버에 남음
    wait(lambda: js("return document.querySelectorAll('.cm-row.is-read').length") >= 3)
    click('.cm-chip[data-key="*saved"]')
    wait(lambda: names() == ['실베 <b>으뜸</b> 글'])
    assert txt('.feed-sub') == '보관한 글 1개' and txt('.cm-chip[aria-pressed=true]') == '보관 1'
    click('.cm-row')
    assert txt('.cm-pos') == '보관한 글 1 / 1'
    key('Escape')
    wait(lambda: not shown('#cm-reader'))
    click('.cm-chip[data-key=""]')
    wait(lambda: len(names()) == 30)

    # ---- 안 볼 것 빼기
    click('[data-action=cm-hide-open]')
    lines = js("return [...document.querySelectorAll('#cm-sheet .cm-line')].map(e => e.textContent.replace(/\\s+/g, ' ').trim())")
    assert lines[0] == '중갤글 41개' and txt('#cm-hide-done') == '모두 보기', lines
    click('#cm-sheet input[data-board=중갤]')
    assert txt('#cm-hide-done') == '글 41개를 빼고 보기'
    js("document.getElementById('cm-word-input').value = ' 광고 '; document.getElementById('cm-word-form').requestSubmit()")
    assert txt('#cm-hide-done') == '글 42개를 빼고 보기' and txt('#cm-words') == '광고'
    d.save_screenshot(os.path.join(SHOTS, 'hide.png'))
    click('#cm-hide-done')
    wait(lambda: not shown('#cm-sheet'))
    assert sorted(names()) == ['싱글벙글 글', '야갤 개념글 하나', '지워진 실베 글'] and txt('[data-action=cm-hide-open]') == '뺀 것 2', names()
    time.sleep(.8)
    d.refresh()   # 서버에 저장
    wait(lambda: len(names()) == 3)
    click('[data-action=cm-hide-open]')
    click('#cm-sheet input[data-board=중갤]')
    click('[data-action=cm-word-remove]')
    click('#cm-hide-done')
    wait(lambda: len(names()) == 30)

    # ---- 관리: 모으는 곳
    click('[data-action=cm-sources-open]')
    wait(lambda: js("return document.querySelectorAll('#cm-sources .cm-src').length") == 10)
    assert js("return document.querySelector('.settings-tab[aria-selected=true]').dataset.tab") == 'community'
    assert js("return [...document.querySelectorAll('#cm-sources input:checked')].map(i => i.dataset.key)") == ['dcbest', 'singlebungle', 'baseball_best', 'todayhumor', 'youtube']
    js("const i = document.getElementById('cm-gallery-input'); i.value = 'https://evil.test/x'; i.form.requestSubmit()")
    wait(lambda: '디시 갤러리 주소' in (txt('#cm-src-error') or ''))
    js("const i = document.getElementById('cm-gallery-input'); i.value = 'https://gall.dcinside.com/board/lists/?id=food'; i.form.requestSubmit()")
    wait(lambda: shown('.cm-check-card'))
    assert '하루 약 42개' in txt('.cm-check-card') and '맛있는 <i>글</i>' in txt('.cm-check-card')
    click('[data-action=cm-check-min][data-min="50"]')
    assert '1개 안 됨' in txt('.cm-check-card')
    click('[data-action=cm-check-min][data-min="30"]')
    d.save_screenshot(os.path.join(SHOTS, 'sources.png'))
    click('[data-action=cm-src-add]')
    wait(lambda: js("return !!document.querySelector('#cm-sources input[data-key=dc_food]:checked')"))
    g = community.galleries()[0]
    assert (g['name'], g['min_votes'], g['in_memes']) == ('음식', 30, False)
    js("window.confirm = m => { window.asked = m; return window.answer; }; window.answer = false")
    click('#cm-sources input[data-key=dcbest]')   # 밈에도 쓰는 곳은 끄기 전에 물음
    assert '밈' in js("return window.asked") and js("return document.querySelector('#cm-sources input[data-key=dcbest]').checked") and community.enabled('dcbest')
    click('#cm-sources input[data-action=cm-src-memes][data-key=dc_food]')
    wait(lambda: community.galleries()[0]['in_memes'] and '7일 뒤부터' in txt('#cm-sources'))
    js("window.answer = true")
    click('[data-action=cm-src-remove][data-key=dc_food]')
    wait(lambda: not js("return document.querySelector('#cm-sources input[data-key=dc_food]')") and not community.galleries())
    click('#cm-sources input[data-key=baseball_best]')
    wait(lambda: not community.enabled('baseball_best'))
    js("setSettingsOpen(false)")   # 닫으면 목록도 새로 받음
    wait(lambda: '3곳 글 44개' in txt('.feed-sub'))
    community.set_enabled('baseball_best', True)
    js("loadPosts()")
    wait(lambda: '4곳 글 45개' in txt('.feed-sub'))

    # 유튜브 칸: 유튜브 두 카드만 (커뮤니티 베스트에선 빠짐), 같은 날짜, 넓은 화면
    js("document.querySelector('[data-action=popular-mode][data-mode=youtube]').click()")
    wait(lambda: txt('.feed-title') == '유튜브')
    assert js(cards_js) == [['유튜브 인기 동영상 3개', 3], ['유튜브 쇼츠 1개', 0]], js(cards_js)
    assert '영상, 최신 순 · 4개' in txt('.feed-sub') and txt('.community-days b') == '오늘', txt('.feed-sub')
    assert not js("return document.body.classList.contains('community-list')")
    assert js("return [document.body.classList.contains('community-mode'), document.querySelector('[data-action=popular-mode][data-mode=youtube]').getAttribute('aria-pressed')]") == [True, 'true']
    d.save_screenshot(os.path.join(SHOTS, 'youtube.png'))
    vm = js("return [...document.querySelectorAll('.community-row.is-video .community-meta')].map(e => e.textContent)")
    assert vm == ['07:00채널명', '06:00', '04:00채널명'], vm
    # 분류 필터: 칩(전체·많은 순), 누르면 그 분류만, 개수도 바뀜. 영상이 한 분류뿐인 쇼츠 카드엔 칩 없음
    yt = "[...document.querySelectorAll('.popular-card')].find(c => c.querySelector('.popular-board').textContent.startsWith('유튜브 인기'))"
    chips = js(f"return [...{yt}.querySelectorAll('.community-cat')].map(b => b.textContent.replace(/\\s+/g, ' ').trim())")
    assert chips[0] == '전체 3' and sorted(chips[1:]) == ['기타 1', '동물 1', '스포츠 1'], chips
    js(f"{yt}.querySelector('.community-cat[data-cat=동물]').click()")
    wait(lambda: js(f"return {yt}.querySelectorAll('.community-row').length") == 1)
    assert js(f"return [{yt}.querySelector('.community-title').textContent, {yt}.querySelector('.community-count').textContent, {yt}.querySelector('.community-cat[aria-pressed=true]').dataset.cat]") == ['옛 유튜브 영상', '1개', '동물']
    js(f"{yt}.querySelector('.community-cat').click()")
    wait(lambda: js(f"return {yt}.querySelectorAll('.community-row').length") == 3)
    assert not js("return [...document.querySelectorAll('.popular-card')].find(c => c.querySelector('.popular-board').textContent.startsWith('유튜브 쇼츠')).querySelector('.community-cats')")
    sh = js("const a = document.querySelector('.community-shorts .community-short'); return [a.getAttribute('href'), a.querySelector('img').getAttribute('src'), a.querySelector('.community-short-meta').textContent]")
    assert sh == ['https://www.youtube.com/shorts/abcdefghijk', 'https://i.ytimg.com/vi/abcdefghijk/hqdefault.jpg', '05:00 · 쇼츠채널'], sh
    # 플레이어 창: 누르면 새 탭 대신 가운데 창에서 재생, ←·→로 앞뒤, Esc·바깥으로 닫으면 재생도 멈춤
    pl = "const e = document.getElementById('yt-player'); return e && !e.hidden ? [document.querySelector('#yt-player iframe').getAttribute('src').split('?')[0], document.querySelector('.yt-title').textContent, document.querySelector('.yt-pos').textContent, document.querySelector('.yt-box').classList.contains('is-short')] : null"
    key = lambda k: js(f"document.dispatchEvent(new KeyboardEvent('keydown', {{key: '{k}', bubbles: true}}))")
    js(f"{yt}.querySelector('.community-row.is-video').click()")
    assert js(pl) == ['https://www.youtube-nocookie.com/embed/vidAAAAAAA1', '유튜브 영상', '1 / 3', False], js(pl)
    assert js("return location.href").startswith(BASE) and js("return document.body.classList.contains('yt-open')")
    d.save_screenshot(os.path.join(SHOTS, 'player.png'))
    key('ArrowRight')
    assert js(pl)[:3] == ['https://www.youtube-nocookie.com/embed/vidBBBBBBB2', '옛 유튜브 영상', '2 / 3']
    key('ArrowRight')   # 셋째는 영상 주소가 없어 넘어가지 않음
    assert js(pl)[2] == '2 / 3' and js("return document.querySelector('.yt-btn[data-step=\"-1\"]').disabled") is False
    key('Escape')
    assert js(pl) is None and not js("return document.querySelector('#yt-player iframe')")
    js("document.querySelector('.community-shorts .community-short').click()")
    assert js(pl) == ['https://www.youtube-nocookie.com/embed/abcdefghijk', '세로 쇼츠 영상', '1 / 1', True], js(pl)
    d.save_screenshot(os.path.join(SHOTS, 'player-short.png'))
    js("document.getElementById('yt-player').click()")
    assert js(pl) is None and not js("return document.body.classList.contains('yt-open')")
    click('[data-action=popular-mode][data-mode=community]')
    wait(lambda: txt('.feed-title') == '커뮤니티 베스트')
    # 전날: 추천 수를 모으기 전이라 최신순, 첫날이라 전날 버튼 꺼짐
    click('.community-days [aria-label=전날]')
    wait(lambda: names() == ['어제 실베 글'])
    assert '추천 수를 모으기 전' in txt('.cm-note') and js("return [document.querySelector('.cm-chips select').value, document.querySelector('.cm-chips select').disabled]") == ['latest', True]
    assert js("return [document.querySelector('.community-days [aria-label=전날]').disabled, document.querySelector('.community-days [aria-label=다음날]').disabled]") == [True, False]
    # 다시 열어도 커뮤니티 베스트 (기억), 내 게시판으로 돌아가기
    d.refresh()
    wait(lambda: txt('.feed-title') == '커뮤니티 베스트')
    click('[data-action=popular-mode][data-mode=boards]')
    wait(lambda: txt('.feed-title') and '인기글' in txt('.feed-title'))
    assert not js("return document.body.classList.contains('community-mode') || document.body.classList.contains('community-list')")

    # ---- 휴대폰: 넘침 없음, 읽는 화면은 화면 전체, 누를 곳은 넉넉하게, 어두운 화면
    d.set_window_size(390, 844)
    d.refresh()
    wait(lambda: js("return !!document.querySelector('[data-action=popular-mode][data-mode=community]')"))
    click('[data-action=popular-mode][data-mode=community]')
    wait(lambda: len(names()) == 30)
    time.sleep(.3)
    assert no_overflow() and js("return getComputedStyle(document.getElementById('chip-row')).display") == 'none'
    assert js("return [...document.querySelectorAll('.popular-periods button, .community-days button')].every(b => b.getBoundingClientRect().width > 30)")
    d.save_screenshot(os.path.join(SHOTS, 'phone-list.png'))
    click('.cm-row')
    wait(lambda: js("return document.querySelectorAll('.cm-comment').length") == 2)
    box = js("const r = document.querySelector('.cm-panel').getBoundingClientRect(); return [r.left, r.top, r.width, r.height]")
    assert box == [0, 0, 390, 844] and no_overflow(), box
    small = js("return [...document.querySelectorAll('#cm-reader button, #cm-reader .cm-foot a')].filter(b => b.getBoundingClientRect().height < 44).map(b => b.textContent)")
    assert not small, small
    d.save_screenshot(os.path.join(SHOTS, 'phone-reader.png'))
    d.back()
    wait(lambda: not shown('#cm-reader'))
    click('[data-action=cm-hide-open]')
    time.sleep(.2)
    assert js("return document.querySelector('.cm-sheet').getBoundingClientRect().bottom") == 844
    d.save_screenshot(os.path.join(SHOTS, 'phone-hide.png'))
    d.back()
    wait(lambda: not shown('#cm-sheet'))
    click('[data-action=cm-sources-open]')
    wait(lambda: js("return document.querySelectorAll('#cm-sources .cm-src').length") == 10)
    assert js("return document.getElementById('cm-sources').scrollWidth <= innerWidth")
    d.save_screenshot(os.path.join(SHOTS, 'phone-sources.png'))
    js("setSettingsOpen(false); localStorage.setItem(THEME_KEY, 'dark'); applyTheme()")
    time.sleep(.2)
    d.save_screenshot(os.path.join(SHOTS, 'phone-dark-list.png'))
    click('.cm-row')
    wait(lambda: js("return document.querySelectorAll('.cm-comment').length") == 2)
    d.save_screenshot(os.path.join(SHOTS, 'phone-dark-reader.png'))
    errors = [e['message'] for e in d.get_log('browser') if e['level'] == 'SEVERE' and 'community-image' not in e['message'] and 'ytimg' not in e['message']
              and 'youtube' not in e['message'] and 'community-sources' not in e['message']]
    assert not errors, errors
    print('커뮤니티 베스트 화면 통과')
finally:
    d.quit()
