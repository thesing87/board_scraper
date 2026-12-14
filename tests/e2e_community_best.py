"""키워드 게시판 인기글의 '커뮤니티 베스트' (memes.community_best, /api/community-best, /board/#popular)
- 사이트별 카드, 최신 순, 같은 제목 한 번만, 야갤 카드에 실베의 [야갤] 글('실베' 표시)
- 야갤 개념글은 밈 계산·밈 페이지 출처에 들어가지 않음
- 화면: [내 게시판 | 커뮤니티 베스트] 전환(기억), 10개 + 더 보기, 날짜 넘기기, 새 탭 링크, 휴대폰 폭 넘침 없음"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
from common import shot_dir
import tempfile, threading, socket, time
from datetime import date, timedelta
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', ADMIN_PASSWORD='Secr3t!', TELEGRAM_TOKEN='', DDNS_URL='https://example.test')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, memes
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
         row('youtube', 'y1', '유튜브 영상', '유튜브', D(0), '07:00'),
         row('baseball', 'x1', '야갤 전체 글은 안 보임', '야갤', D(0), '11:00'),
         row('dcbest', 'old', '어제 실베 글', '기갤', D(1), '20:00'),
         row('baseball', 'notice', '야갤 오래된 고정 공지', '야갤', D(20), '09:00')]   # 첫날로 치지 않음
memes._save(rows)

r = memes.community_best()
cards = {c['key']: c for c in r['cards']}
assert [c['key'] for c in r['cards']] == ['dcbest', 'singlebungle', 'baseball', 'todayhumor', 'youtube']
assert r['day'] == D(0) and r['today'] == D(0) and r['oldest'] == D(1)
assert cards['dcbest']['count'] == 16 and [(p['title'], p['board']) for p in cards['dcbest']['posts'][:2]] == [('실베에 올라간 야구 글', '야갤'), ('실베 글 14', '중갤')]
assert [(p['title'], p['via'], p['time']) for p in cards['baseball']['posts']] == [('실베에 올라간 야구 글', '실베', '13:00'), ('야갤 개념글 하나', '', '12:00')]
assert cards['singlebungle']['posts'][0]['board'] == '' and cards['youtube']['posts'][0]['board'] == ''
assert memes.community_best(D(1))['cards'][0]['posts'][0]['title'] == '어제 실베 글'
assert memes.community_best('2999-01-01')['day'] == D(0)
# 야갤 개념글은 밈 계산·밈 페이지 출처에 안 들어감
assert 'baseball_best' not in memes.COUNTED_SOURCES and 'baseball_best' not in [x['key'] for x in memes.analyze()['sources']]
assert 'baseball_best' in [x['key'] for x in memes.DC_SOURCES]
print('커뮤니티 베스트 자료 통과')

with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
SHOTS = shot_dir('community_best')
o = Options()
for a in ['--headless=new', '--window-size=1280,1000']:
    o.add_argument(a)
d = Chrome(options=o)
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
    assert js(cards_js) == [['디시 실베 16개', 10], ['싱갤 개념글 1개', 1], ['야갤 개념글 2개', 2], ['오유 유머베스트 1개', 1], ['유튜브 인기 동영상 1개', 1]], js(cards_js)
    assert txt('.community-days b') == '오늘' and js("return document.querySelector('.community-days [aria-label=다음날]').disabled")
    assert '5곳 21개' in txt('.feed-sub'), txt('.feed-sub')
    first = js("const a = document.querySelector('.community-row'); return [a.target, a.getAttribute('href'), a.textContent.replace(/\\s+/g, ' ').trim()]")
    assert first == ['_blank', 'https://example.test/dcbest/dy', '13:00 야갤실베에 올라간 야구 글'], first
    assert txt('.popular-card:nth-child(3) .community-via') == '실베'
    assert txt('.community-more') == '6개 더 보기'
    js("document.querySelector('.community-more').click()")
    wait(lambda: js(cards_js)[0] == ['디시 실베 16개', 16])
    assert not js("return document.querySelector('.popular-card .community-more')")
    d.save_screenshot(os.path.join(SHOTS, 'wide.png'))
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
