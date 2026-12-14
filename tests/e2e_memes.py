"""오늘의 밈 (memes.py, /memes/): 지난 15일치 가짜 실베 제목으로
- 제목 쪼개기(말머리·조사·뉴스 빼기), 실베 목록·구글 트렌드 RSS 읽기
- 급상승(새로 등장·구글 트렌드 표시·긴 묶음만), 한 사람이 도배한 말은 '아깝게 빠진 말', 계속 뜨는 말, 식는 말
- 밤 9시 텔레그램 요약 (하루 한 번)
- 화면: 날짜 넘기기, 글 링크 더 보기, 휴대폰 폭 넘침 없음"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
from common import shot_dir
import tempfile, threading, socket, time, random
from datetime import date, datetime, timedelta
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', ADMIN_PASSWORD='Secr3t!', TELEGRAM_TOKEN='', DDNS_URL='https://example.test')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, memes
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

# ---- 제목 쪼개기
assert memes.split_tag('[포갤] (스압) 당근 진짜 개레전드') == ('포갤', '(스압) 당근 진짜 개레전드')
assert memes.split_tag('말머리 없음') == ('', '말머리 없음')
assert memes.raw_tokens('(스압) 쿼카 웃음!!! ㅋㅋㅋ 2026 GIF') == ['쿼카', '웃음', 'gif']
assert 'ㅋㅋㅋ' not in memes.raw_tokens('쿼카 웃음 ㅋㅋㅋ') and '2026' not in memes.raw_tokens('2026 쿼카')
vocab = {'쿼카', '웃음', '고양'}
assert memes.normalize('웃음이', vocab) == '웃음' and memes.normalize('고양이', {'쿼카'}) == '고양이'
terms = memes.title_terms('회사에서 쿼카 웃음이 유행', vocab | {'회사', '유행'})
assert {'쿼카', '웃음', '쿼카 웃음', '회사 쿼카 웃음'} <= terms, terms
assert not any(t.split()[0] in memes.STOPWORDS for t in memes.title_terms('오늘 진짜 쿼카', vocab))
assert memes.is_news('[속보] 폭설 대란') and memes.is_news('속보) 폭설') and memes.is_news('한동훈 페북) 성명')
assert not memes.is_news('쿼카 웃음 속보 아님 ㅋㅋ')

# ---- 실베 목록 줄·구글 트렌드 RSS
rows = memes.dc_rows([{'id': 'dc-dcbest-487993', 'title': '[국갤] 제목 하나', 'author': 'ㅇㅇ(1.2)', 'link': 'https://gall/1',
                       'date': '2026-12-13 11:26:01'}, {'id': 'dc-dcbest-1', 'title': '날짜 없음', 'date': '11:26'}])
today = date.today().isoformat()
rows = memes.dc_rows([{'id': 'dc-dcbest-487993', 'title': '[국갤] 제목 하나', 'author': 'ㅇㅇ(1.2)', 'date': f'{today} 11:26:01'},
                      {'id': 'dc-dcbest-1', 'title': '날짜 없음', 'date': '11:26'}])
assert rows == [{'source': 'dcbest', 'post_key': '487993', 'title': '제목 하나', 'board': '국갤', 'author': 'ㅇㅇ(1.2)',
                 'link': 'https://gall.dcinside.com/board/view/?id=dcbest&no=487993', 'day': today, 'posted_at': f'{today} 11:26:01'}], rows
# 싱갤 개념글: 마이너 갤러리 주소, 말머리가 없으면 '싱갤', 오래된 고정 공지는 뺌
sb = memes.DC_SOURCES[1]
assert memes.dc_list_url(sb, 2) == 'https://gall.dcinside.com/mgallery/board/lists/?id=singlebungle1472&exception_mode=recommend&page=2'
rows = memes.dc_rows([{'id': 'dc-singlebungle1472-9', 'title': '훌쩍훌쩍 이별', 'author': 'a', 'date': f'{today} 10:00:00'},
                      {'id': 'dc-singlebungle1472-1', 'title': '갤러리 공지', 'author': 'a', 'date': '2025-07-22 11:58:09'}], sb)
assert [(r['source'], r['board'], r['link']) for r in rows] == [
    ('singlebungle', '싱갤', 'https://gall.dcinside.com/mgallery/board/view/?id=singlebungle1472&no=9')], rows
rss = b'''<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel>
<item><title>\xec\xbf\xbc\xec\xb9\xb4 \xec\x9b\x83\xec\x9d\x8c \xec\xb1\x8c\xeb\xa6\xb0\xec\xa7\x80</title><pubDate>Sun, 13 Dec 2026 17:20:00 -0800</pubDate></item>
</channel></rss>'''
t = memes.trend_rows(rss)
assert t[0]['title'] == '쿼카 웃음 챌린지' and t[0]['day'] == '2026-12-14' and t[0]['posted_at'] == '2026-12-14 10:20:00', t
# 쪽 넘기기: 평소엔 이미 모은 글이 많이 나오는 쪽에서 멈추고, 처음엔 14일 전 글만 남는 쪽까지
pages = {}
def fake_page(client, source, page):
    pages.setdefault(source['key'], []).append(page)
    day = (date.today() - timedelta(days=page * 4)).isoformat()
    return [{'source': source['key'], 'post_key': f'{page}-{i}', 'title': f'글 {page} {i}', 'day': day, 'posted_at': f'{day} 10:00:00'}
            for i in range(10)]
real_page, memes._dc_page = memes._dc_page, fake_page
assert memes.collect_dc(sb, backfill=True) == 40 and pages['singlebungle'] == [1, 2, 3, 4]
assert memes.collect_dc(sb) == 0 and pages['singlebungle'][4:] == [1]
memes._dc_page = real_page
with storage._db() as conn, conn:
    conn.execute("DELETE FROM meme_titles")
print('쪼개기·읽기 통과')

# ---- 지난 15일 가짜 제목 (하루 100개 + 심어 둔 말)
random.seed(7)
SYL = '가나다라마바사아자차카타파하거너더러머버서어저처커터퍼허고노도로모보소오조초'
FILL = sorted({random.choice(SYL) + random.choice(SYL) for _ in range(400)})
TODAY = date.today()
D = lambda n: (TODAY - timedelta(days=n)).isoformat()
seq = [0]


def put(day_ago, title, author=None, board='싱갤', at='12:00:00'):
    seq[0] += 1
    return {'source': 'dcbest', 'post_key': str(seq[0]), 'title': title, 'board': board, 'author': author or f'닉{seq[0]}',
            'link': f'https://gall.dcinside.com/board/view/?id=dcbest&no={seq[0]}', 'day': D(day_ago),
            'posted_at': f'{D(day_ago)} {at}'}


data = []
for ago in range(15):
    for i in range(100):
        data.append(put(ago, ' '.join(random.sample(FILL, 4)), at=f'{(i % 12):02d}:{i % 60:02d}:00'))
# 오늘 처음 뜬 말 (조사 붙은 꼴도 섞음), 구글 트렌드에도
for i in range(12):
    data.append(put(0, f"{random.choice(FILL)} 쿼카 {'웃음이' if i % 3 == 0 else '웃음'} {random.choice(FILL)}", board='싱갤' if i % 2 else '유갤',
                    at=f'{10 + i:02d}:00:00'))
data.append({'source': 'gtrend', 'post_key': f'{D(0)}|쿼카 웃음 챌린지', 'title': '쿼카 웃음 챌린지', 'day': D(0), 'posted_at': f'{D(0)} 09:00:00'})
# 실베에 다시 올라온 싱갤 글: 같은 제목은 한 번만
for word in ('하나', '두울', '세엣'):
    data.append({**put(0, f'같은제목 테스트 {word}'), 'source': 'singlebungle', 'post_key': f'sb{word}'})
    data.append(put(0, f'[싱갤] 같은제목 테스트 {word}'))
# 한 사람이 도배한 말
for i in range(8):
    data.append(put(0, f'감자력 {random.choice(FILL)}', author='도배왕' if i < 6 else None))
# 뉴스: 세지 않음
for i in range(8):
    data.append(put(0, f'[속보] 폭설 대란 {random.choice(FILL)}'))
# 이틀 전에 떠서 계속 나오는 말
for ago, n in ((2, 14), (1, 8), (0, 7)):
    for i in range(n):
        data.append(put(ago, f'냉장고요정 {random.choice(FILL)}'))
# 사흘 전에 떴다가 식은 말
for ago, n in ((3, 15), (2, 9), (1, 5)):
    for i in range(n):
        data.append(put(ago, f'기린줄넘기 {random.choice(FILL)}'))
assert memes._save(data) == len(data)
assert memes._save(data[:5]) == 0   # 같은 글은 한 번만
storage.set_meta(memes.STARTED_META, D(10))
memes._set_status(dcbest={'at': f'{D(0)} 20:30:00', 'added': 3, 'error': ''})

r = memes.analyze()
hot = {h['term']: h for h in r['hot']}
assert r['hot'][0]['term'] == '쿼카 웃음', [h['term'] for h in r['hot']]
q = hot['쿼카 웃음']
assert q['count'] == 12 and q['new'] and q['trend'] and q['post_total'] == 12 and q['spark'][-1] == 12 and len(q['spark']) == 14
assert q['posts'][0]['at'] == '21:00' and dict(q['boards']) == {'싱갤': 6, '유갤': 6}
assert '쿼카' not in hot and '웃음' not in hot           # 긴 묶음만
assert '폭설' not in hot and '대란' not in hot            # 뉴스는 세지 않음
assert '감자력' not in hot
near = {n['term']: n for n in r['near_miss']}
assert near['감자력']['why'] == '한 사람이 6개 씀', r['near_miss']
assert r['show_near_miss'] and r['baseline_days'] == 14 and r['titles'] > 100
assert sum(1 for row in memes._Days(memes._load(D(0), D(0))).rows if '같은제목' in row['title']) == 3
assert [x['key'] for x in r['sources']] == ['dcbest', 'singlebungle'] and r['sources'][1]['count'] == 3
cont = {c['term']: c for c in r['continuing']}
assert cont.get('냉장고요정', {}).get('days') == 3 or hot.get('냉장고요정', {}).get('days') == 3, (r['continuing'], hot.get('냉장고요정'))
cool = {c['term']: c for c in r['cooling']}
assert cool['기린줄넘기']['peak_day'] == D(3) and cool['기린줄넘기']['peak_count'] == 15 and cool['기린줄넘기']['drop'] == 100, r['cooling']
# 지난 날도 볼 수 있음: 사흘 전엔 기린줄넘기가 급상승
assert '기린줄넘기' in {h['term'] for h in memes.analyze(D(3))['hot']}
# 기록이 없는 첫날은 비교 없음
assert memes.analyze(D(14))['baseline_days'] == 0 and memes.analyze(D(14))['hot'] == []
print('고르기 통과')

# ---- 텔레그램 하루 요약: 21시 전엔 안 보내고, 지난 뒤 한 번만
text = memes.build_message(r)
assert text.startswith('🔥 <b>오늘의 밈 후보</b>') and '<b>1. 쿼카 웃음</b> 🆕' in text and '구글 트렌드' in text, text
assert 'https://gall.dcinside.com/board/view/?id=dcbest&amp;no=' in text and '기린줄넘기 최고' in text
assert memes.build_message(memes.analyze(D(14))) is None
sent = []
memes._send_html = lambda base, body, what: sent.append((base, body)) or True
now = datetime.combine(TODAY, datetime.min.time())
assert not memes.send_if_due(now.replace(hour=20, minute=59)) and not sent
assert memes.send_if_due(now.replace(hour=21, minute=1)) and len(sent) == 1
assert sent[0][0]['reply_markup']['inline_keyboard'][0][0]['url'] == f'https://example.test/memes/#{D(0)}'
assert not memes.send_if_due(now.replace(hour=22)) and len(sent) == 1
print('텔레그램 요약 통과')

# ---- 화면
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
SHOTS = shot_dir('memes')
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
try:
    d.get(BASE + '/memes')   # 끝 슬래시 없이 와도
    wait(lambda: js("return document.querySelectorAll('#hot .meme').length") > 0)
    assert d.current_url == BASE + '/memes/'
    assert js("return document.querySelector('.site-nav [aria-current=page]').dataset.nav") == 'memes'
    assert txt('#hot .meme .word') == '쿼카 웃음' and '새로 등장' in txt('#hot .meme .head') and '구글 트렌드' in txt('#hot .meme .cnt')
    assert not js("return document.getElementById('day-today').hidden") and js("return document.getElementById('next').disabled")
    assert '마지막 확인 20:30' in txt('#day-stat')
    first = '#hot .meme[data-term="쿼카 웃음"]'
    assert js(f"return document.querySelectorAll('{first} .posts li').length") == 3
    assert js(f"return document.querySelector('{first} .posts mark').textContent") in ('쿼카', '웃음')
    assert js(f"return document.querySelector('{first} .posts a').target") == '_blank'
    assert txt(f'{first} .more') == '글 9개 더 보기 ▾'
    js(f"document.querySelector('{first} .more').click()")
    wait(lambda: js(f"return document.querySelectorAll('{first} .posts li').length") == 12)
    assert txt(f'{first} .more') == '접기 ▴'
    assert '기린줄넘기' in txt('#cool') and not js("return document.getElementById('cool-card').hidden")
    assert not js("return document.getElementById('near-card').hidden")
    js("document.querySelector('#near-details summary').click()")
    assert '한 사람이 6개 씀' in txt('#near')
    d.save_screenshot(os.path.join(SHOTS, 'wide.png'))
    # 전날로: 주소에 날짜, 오늘 표시 없음, 다음 날 버튼 켜짐
    js("document.getElementById('prev').click()")
    wait(lambda: d.current_url.endswith('#' + D(1)) and js("return document.getElementById('day-today').hidden"))
    assert not js("return document.getElementById('next').disabled")
    # 사흘 전 주소로 바로 열기
    d.get(BASE + '/memes/#' + D(3))
    wait(lambda: txt('#hot .meme .word') == '기린줄넘기')
    # 기록 첫날: 전날 버튼 꺼짐, 안내
    d.get(BASE + '/memes/#' + D(14)); d.refresh()
    wait(lambda: js("return document.getElementById('prev').disabled") and not js("return document.getElementById('notice').hidden"))
    assert '비교할 지난 기록이 없어요' in txt('#notice')
    # 휴대폰: 글 링크 2개, 넘침 없음
    d.set_window_size(390, 900)
    d.get(BASE + '/memes/'); d.refresh()
    wait(lambda: js("return document.querySelectorAll('#hot .meme').length") > 0)
    assert js(f"return document.querySelectorAll('{first} .posts li').length") == 2
    assert js("return document.documentElement.scrollWidth <= innerWidth")
    d.save_screenshot(os.path.join(SHOTS, 'phone.png'))
    print('화면 통과')
finally:
    d.quit()
print('오늘의 밈 통과')
