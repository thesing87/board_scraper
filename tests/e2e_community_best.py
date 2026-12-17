"""키워드 게시판 인기글의 '커뮤니티 베스트' (memes.community_best, /api/community-best, /board/#popular)
- 사이트별 카드, 최신 순, 같은 제목 한 번만, 야갤 카드에 실베의 [야갤] 글('실베' 표시)
- 야갤 개념글은 밈 계산·밈 페이지 출처에 들어가지 않음
- 화면: [내 게시판 | 커뮤니티 베스트] 전환(기억), 10개 + 더 보기, 날짜 넘기기, 새 탭 링크, 휴대폰 폭 넘침 없음"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
from common import shot_dir, board_admin
import tempfile, threading, socket, time
from datetime import date, timedelta
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', ADMIN_PASSWORD='Secr3t!', TELEGRAM_TOKEN='', DDNS_URL='https://example.test')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, memes, community_preview as cp
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

D = lambda n: (date.today() - timedelta(days=n)).isoformat()


def row(source, key, title, board, day, hm):
    return {'source': source, 'post_key': key, 'title': title, 'board': board, 'author': 'a', 'link': f'https://example.test/{source}/{key}',
            'day': day, 'posted_at': f'{day} {hm}:00'}


rows = [row('dcbest', f'd{i}', f'실베 글 {i}', '중갤', D(0), f'{10 + i // 60:02d}:{i % 60:02d}') for i in range(15)]
rows += [row('dcbest', 'dy', '실베에 올라간 야구 글', '야갤', D(0), '13:00'),
         row('baseball_best', 'b1', '야갤 개념글 하나', '야갤', D(0), '12:00'),
         row('baseball_best', 'b2', '실베에 올라간 야구 글', '야갤', D(0), '12:30'),   # 같은 제목은 한 번만
         row('singlebungle', 's1', '싱글벙글 글', '싱갤', D(0), '09:00'),
         row('todayhumor', 'o1', '오유 글', '오유', D(0), '08:00'),
         {**row('youtube', 'y1', '유튜브 영상', '유튜브', D(0), '07:00'), 'author': '채널명', 'category': '17', 'link': 'https://www.youtube.com/watch?v=vidAAAAAAA1'},
         {**row('youtube', 'y2', '옛 유튜브 영상', '유튜브', D(0), '06:00'), 'author': 'UCabcdefghijklmnopqrstuv', 'category': '15', 'link': 'https://www.youtube.com/watch?v=vidBBBBBBB2'},
         {**row('youtube', 'y4', '분류 모르는 영상', '유튜브', D(0), '04:00'), 'author': '채널명'},
         {**row('youtube', 'y3', '세로 쇼츠 영상', '쇼츠', D(0), '05:00'), 'author': '쇼츠채널', 'link': 'https://www.youtube.com/watch?v=abcdefghijk'},
         row('baseball', 'x1', '야갤 전체 글은 안 보임', '야갤', D(0), '11:00'),
         row('dcbest', 'old', '어제 실베 글', '기갤', D(1), '20:00'),
         row('baseball', 'notice', '야갤 오래된 고정 공지', '야갤', D(20), '09:00')]   # 첫날로 치지 않음
memes._save(rows)

r = memes.community_best()
cards = {c['key']: c for c in r['cards']}
assert [c['key'] for c in r['cards']] == ['dcbest', 'singlebungle', 'baseball', 'todayhumor', 'youtube', 'youtube_shorts']
assert [p['title'] for p in cards['youtube_shorts']['posts']] == ['세로 쇼츠 영상'] and cards['youtube_shorts']['posts'][0]['board'] == '쇼츠채널'
assert r['day'] == D(0) and r['today'] == D(0) and r['oldest'] == D(1)
assert cards['dcbest']['count'] == 16 and [(p['title'], p['board']) for p in cards['dcbest']['posts'][:2]] == [('실베에 올라간 야구 글', '야갤'), ('실베 글 14', '중갤')]
assert [(p['title'], p['via'], p['time']) for p in cards['baseball']['posts']] == [('실베에 올라간 야구 글', '실베', '13:00'), ('야갤 개념글 하나', '', '12:00')]
assert cards['singlebungle']['posts'][0]['board'] == '' and [(p['board'], p['category']) for p in cards['youtube']['posts']] == [('채널명', '스포츠'), ('', '동물'), ('채널명', '기타')]
assert memes.community_best(D(1))['cards'][0]['posts'][0]['title'] == '어제 실베 글'
assert memes.community_best('2999-01-01')['day'] == D(0)
# 야갤 개념글은 밈 계산·밈 페이지 출처에 안 들어감
assert 'baseball_best' not in memes.COUNTED_SOURCES and 'baseball_best' not in [x['key'] for x in memes.analyze()['sources']]
assert 'baseball_best' in [x['key'] for x in memes.DC_SOURCES]
print('커뮤니티 베스트 자료 통과')

# ---- 미리보기: 주소 거르기, 디시·오유 글 읽기, 사진 형식
assert cp.page_kind('https://gall.dcinside.com/board/view/?id=dcbest&no=1') == 'dc' and cp.page_kind('https://www.todayhumor.co.kr/board/view.php?no=1') == 'ou'
assert cp.page_kind('https://evil.test/?gall.dcinside.com') is None and cp.page_kind('file:///etc/passwd') is None
assert cp.image_referer('https://dcimg6.dcinside.co.kr/viewimage.php?id=1') == 'https://gall.dcinside.com/'
assert cp.image_referer('http://thimg.todayhumor.co.kr/upfile/a.jpg') == 'https://www.todayhumor.co.kr/'
assert cp.image_referer('http://127.0.0.1/a.png') is None and cp.image_referer('https://dcinside.co.kr.evil.test/a.png') is None
assert cp.fetch_image('http://127.0.0.1/a.png') is None
assert cp.sniff_image(b'\xff\xd8\xff\xe0xx') == 'image/jpeg' and cp.sniff_image(b'GIF89a') == 'image/gif' and cp.sniff_image(b'<svg') is None
dc = cp.parse_dc('''<div class="write_div"><p>첫 줄</p><p>둘째   줄 - dc official App</p><p>출처: 미국 주식 갤러리 [원본 보기]</p><img src="//dcimg6.dcinside.co.kr/viewimage.php?id=1">
<img class="lazy" src="loading.gif" data-original="https://dcimg8.dcinside.co.kr/viewimage.php?id=2"><img src="https://evil.test/x.png">
<video data-src="https://dcimg6.dcinside.co.kr/viewimage.php?id=3"></video></div><span class="up_num">1,234</span><span class="gall_comment">댓글 56</span>''')
assert dc['text'] == '첫 줄 둘째 줄' and dc['votes'] == 1234 and dc['comments'] == 56, dc
assert dc['images'] == ['https://dcimg6.dcinside.co.kr/viewimage.php?id=1', 'https://dcimg8.dcinside.co.kr/viewimage.php?id=2',
                        'https://dcimg6.dcinside.co.kr/viewimage.php?id=3'], dc['images']
ou = cp.parse_ou('''<div class="writerInfoContents"><div>추천 : <span class='view_ok_nok'>14</span></div><div>댓글 : 10개</div></div>
<div class="viewContent"><div>오유 본문</div><img src="http://thimg.todayhumor.co.kr/upfile/a.jpg"></div>''')
assert ou == {'text': '오유 본문', 'images': ['http://thimg.todayhumor.co.kr/upfile/a.jpg'], 'videos': 0, 'votes': 14, 'comments': 10}, ou
fetched = []
def fake_fetch(link, kind):
    fetched.append(link)
    if link.endswith('/dy'):
        return {'deleted': True}
    return {'text': '미리 본 본문 ' + link[-3:], 'images': [f'https://dcimg1.dcinside.co.kr/viewimage.php?id={i}' for i in range(5)],
            'videos': 1, 'votes': 7, 'comments': 3}
cp._fetch, cp.PAGE_HOSTS['example.test'] = fake_fetch, 'dc'
p = cp.preview('https://example.test/dcbest/d14')
assert p['image_total'] == 5 and len(p['images']) == 3 and p['images'][0].startswith('/api/community-image?u=https%3A%2F%2Fdcimg1')
cp.preview('https://example.test/dcbest/d14')
assert fetched == ['https://example.test/dcbest/d14']   # 한 번 읽은 글은 잠시 저장
assert cp.preview('https://evil.test/x') == {'error': '미리보기를 지원하지 않는 주소'}
print('미리보기 자료 통과')

with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
board_admin()   # 키워드 게시판은 관리자로 봄 (board_access.py)
SHOTS = shot_dir('community_best')
o = Options()
for a in ['--headless=new', '--window-size=1280,1000']:
    o.add_argument(a)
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
cards_js = "return [...document.querySelectorAll('.popular-card')].map(c => [c.querySelector('.popular-board').textContent.replace(/\\s+/g, ' ').trim(), c.querySelectorAll('.community-row').length])"
try:
    d.get(BASE + '/board/#popular')
    wait(lambda: js("return !!document.querySelector('[data-action=popular-mode][data-mode=community]')"))
    assert js("return document.querySelector('[data-action=popular-mode][data-mode=boards]').getAttribute('aria-pressed')") == 'true'
    js("document.querySelector('[data-action=popular-mode][data-mode=community]').click()")
    wait(lambda: txt('.feed-title') == '커뮤니티 베스트')
    assert js(cards_js) == [['디시 실베 16개', 15], ['싱갤 개념글 1개', 1], ['야갤 개념글 2개', 2], ['오유 유머베스트 1개', 1]], js(cards_js)
    assert txt('.community-days b') == '오늘' and js("return document.querySelector('.community-days [aria-label=다음날]').disabled")
    assert '4곳 20개' in txt('.feed-sub'), txt('.feed-sub')
    first = js("const a = document.querySelector('.community-row'); return [a.tagName, a.dataset.link, a.querySelector('.community-line').textContent, Math.round(a.getBoundingClientRect().height)]")
    assert first[:3] == ['BUTTON', 'https://example.test/dcbest/dy', '13:00야갤실베에 올라간 야구 글'] and first[3] <= 40, first
    # 넓은 화면: 글 목록 폭이 760px보다 넓고 카드가 나란히
    assert js("return document.getElementById('feed').getBoundingClientRect().width") > 800
    assert js("return document.body.classList.contains('community-mode')")
    # 유튜브 칸: 유튜브 두 카드만 (커뮤니티 베스트에선 빠짐), 같은 날짜, 넓은 화면
    js("document.querySelector('[data-action=popular-mode][data-mode=youtube]').click()")
    wait(lambda: txt('.feed-title') == '유튜브')
    assert js(cards_js) == [['유튜브 인기 동영상 3개', 3], ['유튜브 쇼츠 1개', 0]], js(cards_js)
    assert '영상, 최신 순 · 4개' in txt('.feed-sub') and txt('.community-days b') == '오늘', txt('.feed-sub')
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
    js("document.querySelector('[data-action=popular-mode][data-mode=community]').click()")
    wait(lambda: txt('.feed-title') == '커뮤니티 베스트')
    # 누르면 미리보기 (사진 3장 + 나머지 수, 본문, 추천·댓글·영상), 다시 누르면 접힘, 삭제된 글은 안내
    js("document.querySelectorAll('.community-row')[1].click()")
    wait(lambda: js("return document.querySelectorAll('.community-preview img').length") == 3)
    assert txt('.community-pv-moreimg') == '+2장' and txt('.community-pv-text') == '미리 본 본문 d14' and txt('.community-pv-title') == '실베 글 14'
    assert txt('.community-pv-foot span') == '추천 7 · 댓글 3 · 영상 1개'
    assert js("return document.querySelector('.community-orig').getAttribute('href')") == 'https://example.test/dcbest/d14'
    assert js("return document.querySelectorAll('.community-row')[1].getAttribute('aria-expanded')") == 'true'
    js("document.querySelectorAll('.community-row')[1].click()")
    assert not js("return document.querySelector('.community-preview')")
    js("document.querySelector('.community-row').click()")
    wait(lambda: txt('.community-pv-note') == '삭제된 글이에요.')
    js("document.querySelector('.community-row').click()")
    assert txt('.popular-card:nth-child(3) .community-via') == '실베'
    assert txt('.community-more') == '1개 더 보기'
    js("document.querySelector('.community-more').click()")
    wait(lambda: js(cards_js)[0] == ['디시 실베 16개', 16])
    assert not js("return document.querySelector('.popular-card .community-more')")
    d.save_screenshot(os.path.join(SHOTS, 'wide.png'))
    # 조금씩 더 보기: 40개짜리 카드는 15 → 30 → 40, 버튼에 남은 개수
    js("""community.data.cards[0].posts = Array.from({length: 40}, (_, i) => ({title: '많은 글 ' + i, board: '', link: 'https://gall.dcinside.com/x/' + i, time: '01:00', via: ''}));
        community.data.cards[0].count = 40; community.open.clear(); renderCommunityBest(true);""")
    first = "document.querySelector('.popular-card')"
    assert js(f"return [{first}.querySelectorAll('.community-row').length, {first}.querySelector('.community-more').textContent]") == [15, '15개 더 보기 · 25개 남음']
    js(f"{first}.querySelector('.community-more').click()")
    assert js(f"return [{first}.querySelectorAll('.community-row').length, {first}.querySelector('.community-more').textContent]") == [30, '10개 더 보기']
    js(f"{first}.querySelector('.community-more').click()")
    assert js(f"return [{first}.querySelectorAll('.community-row').length, !{first}.querySelector('.community-more')]") == [40, True]
    js("loadPosts()")
    wait(lambda: js(cards_js)[0][0] == '디시 실베 16개')
    # 전날: 어제 글만, 첫날이라 전날 버튼 꺼짐
    js("document.querySelector('.community-days [aria-label=전날]').click()")
    wait(lambda: js(cards_js) == [['디시 실베 1개', 1]])
    assert js("return document.querySelector('.community-days [aria-label=전날]').disabled")
    assert not js("return document.querySelector('.community-days [aria-label=다음날]').disabled")
    # 다시 열어도 커뮤니티 베스트 (기억), 내 게시판으로 돌아가기
    d.refresh()
    wait(lambda: txt('.feed-title') == '커뮤니티 베스트')
    js("document.querySelector('[data-action=popular-mode][data-mode=boards]').click()")
    wait(lambda: txt('.feed-title') and '인기글' in txt('.feed-title'))
    assert not js("return document.body.classList.contains('community-mode')")
    assert js("return document.querySelector('[data-action=popular-mode][data-mode=boards]').getAttribute('aria-pressed')") == 'true'
    # 휴대폰: 넘침 없음
    js("document.querySelector('[data-action=popular-mode][data-mode=community]').click()")
    d.set_window_size(390, 900)
    wait(lambda: txt('.feed-title') == '커뮤니티 베스트')
    time.sleep(.3)
    assert js("return document.documentElement.scrollWidth <= innerWidth")
    assert js("return [...document.querySelectorAll('.popular-tools [data-action=popular-mode], .community-days button')].every(b => b.getBoundingClientRect().width > 0)")
    d.save_screenshot(os.path.join(SHOTS, 'phone.png'))
    print('커뮤니티 베스트 화면 통과')
finally:
    d.quit()
