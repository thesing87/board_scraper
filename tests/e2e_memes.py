"""오늘의 밈 (memes.py, /memes/): 지난 15일치 가짜 실베 제목으로
- 제목 쪼개기(말머리·조사·뉴스 빼기), 실베 목록·구글 트렌드 RSS 읽기
- 급상승(새로 등장·구글 트렌드 표시·긴 묶음만), 한 사람이 도배한 말은 '아깝게 빠진 말', 계속 뜨는 말, 식는 말
- 밤 9시 텔레그램 요약 (하루 한 번)
- 화면: 날짜 넘기기, 글 링크 더 보기, 휴대폰 폭 넘침 없음"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import board_admin
import common  # noqa: F401  (경로)
from common import shot_dir
import tempfile, threading, socket, time, random
from datetime import date, datetime, timedelta
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', DDNS_URL='https://example.test')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, memes
# 오유는 밖에 묻지 않음 (아래 오유 부분에서 따로 확인)
memes._ou_page, memes.OU_PAGE_WAIT_SECONDS = (lambda page: []), 0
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
rows = memes.dc_rows([{'id': 'dc-dcbest-487993', 'title': '[국갤] 제목 하나', 'author': 'ㅇㅇ(1.2)', 'date': f'{today} 11:26:01', 'list_votes': 43, 'list_comment_count': 7},
                      {'id': 'dc-dcbest-1', 'title': '날짜 없음', 'date': '11:26'}])
assert rows == [{'source': 'dcbest', 'post_key': '487993', 'title': '제목 하나', 'board': '국갤', 'author': 'ㅇㅇ(1.2)',
                 'link': 'https://gall.dcinside.com/board/view/?id=dcbest&no=487993', 'day': today, 'posted_at': f'{today} 11:26:01',
                 'votes': 43, 'comments': 7}], rows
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
# 오늘 갑자기 많이 나온 사건 이야기 (뉴스 말머리 없이): Gemini가 화제로 가름
for i in range(10):
    data.append(put(0, f'시국선언 {random.choice(FILL)} {random.choice(FILL)}', board='국갤'))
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
assert [x['key'] for x in r['sources']] == ['dcbest', 'singlebungle', 'baseball', 'todayhumor', 'fmkorea'] and r['sources'][1]['count'] == 3
cont = {c['term']: c for c in r['continuing']}
assert cont.get('냉장고요정', {}).get('days') == 3 or hot.get('냉장고요정', {}).get('days') == 3, (r['continuing'], hot.get('냉장고요정'))
cool = {c['term']: c for c in r['cooling']}
assert cool['기린줄넘기']['peak_day'] == D(3) and cool['기린줄넘기']['peak_count'] == 15 and cool['기린줄넘기']['drop'] == 100, r['cooling']
# 지난 날도 볼 수 있음: 사흘 전엔 기린줄넘기가 급상승
assert '기린줄넘기' in {h['term'] for h in memes.analyze(D(3))['hot']}
# 기록이 없는 첫날은 비교 없음
assert memes.analyze(D(14))['baseline_days'] == 0 and memes.analyze(D(14))['hot'] == []
print('고르기 통과')

# ---- 유튜브 인기 동영상: 키는 머리글로, 쪽 넘기기, 처음 본 날로 한 번만, 기록이 14일 쌓이기 전엔 세지 않고 보여 주기만
yt_calls = []


class YtRes:
    def __init__(self, status, data):
        self.status_code, self._data, self.text = status, data, str(data)

    def json(self):
        return self._data


def yt_get(url, params=None, headers=None, timeout=None):
    yt_calls.append((url, dict(params), dict(headers)))
    if not params.get('pageToken'):
        return YtRes(200, {'items': [{'id': 'vid1', 'snippet': {'title': '드디어  쿼카 웃음 따라 해 봄', 'channelId': 'ch1', 'channelTitle': '채널', 'categoryId': '24'}},
                                     {'id': 'game1', 'snippet': {'title': '로스트아크 신규 레이드', 'channelId': 'g', 'categoryId': '20'}},
                                     {'id': 'topic1', 'snippet': {'title': 'Flawless', 'channelId': 't', 'channelTitle': 'ELISIA - Topic', 'categoryId': '10'}}],
                           'nextPageToken': 'p2'})
    return YtRes(200, {'items': [{'id': 'vid2', 'snippet': {'title': '오늘의 요리 브이로그', 'channelId': 'ch2'}}, {'id': 'vid3', 'snippet': {}}]})


memes.requests.get, memes.YOUTUBE_API_KEY = yt_get, 'yt-key-456'
assert memes.collect_youtube() == 2 and memes.collect_youtube() == 0   # 다시 받아도 같은 영상은 한 번만
url, params, headers = yt_calls[0]
assert url == memes.YT_URL and params['chart'] == 'mostPopular' and params['regionCode'] == 'KR' and params['maxResults'] == 50
assert headers['x-goog-api-key'] == 'yt-key-456' and 'yt-key-456' not in str(params) and yt_calls[1][1]['pageToken'] == 'p2'
# 전체·엔터테인먼트·코미디 목록을 다 받고(겹친 영상은 한 번만), 게임·음악 자동 채널은 저장 안 함
assert [c[1].get('videoCategoryId') for c in yt_calls[:6] if not c[1].get('pageToken')] == [None, '24', '23'], yt_calls
assert not {'game1', 'topic1'} & {x['link'].split('v=')[1] for x in memes._load(D(0), D(0)) if x['source'] == 'youtube'}
# 이미 모은 것 정리: 다시 물어봐서 게임으로 나온 영상만 지움
memes._save([{'source': 'youtube', 'post_key': 'oldgame', 'title': '옛 게임 영상', 'board': '유튜브', 'author': 'g',
              'link': 'https://www.youtube.com/watch?v=oldgame', 'day': D(0), 'posted_at': f'{D(0)} 08:00:00'}])
memes.requests.get = lambda url, params=None, **k: YtRes(200, {'items': [{'id': i, 'snippet': {'categoryId': '20' if i == 'oldgame' else '24'}}
                                                                         for i in params['id'].split(',')]})
assert memes.cleanup_youtube() == 1
assert sorted(x['link'].split('v=')[1] for x in memes._load(D(0), D(0)) if x['source'] == 'youtube') == ['vid1', 'vid2']
memes.requests.get = yt_get
# 세로 영상은 길이와 상관없이 쇼츠 (board), 이미 모은 것도 한 번 표시
assert yt_calls[0][1]['part'] == 'snippet,player' and yt_calls[0][1]['maxWidth'] == 1000
sv = lambda w, h: {'id': 'v', 'snippet': {'title': 't'}, 'player': {'embedWidth': str(w), 'embedHeight': str(h)}}
assert [memes.youtube_rows([sv(1000, 1778)])[0]['board'], memes.youtube_rows([sv(1000, 563)])[0]['board'],
        memes.youtube_rows([{'id': 'v', 'snippet': {'title': 't'}}])[0]['board']] == ['쇼츠', '유튜브', '유튜브']
memes.requests.get = lambda url, params=None, **k: YtRes(200, {'items': [{'id': i, 'player': {'embedWidth': '1000', 'embedHeight': '1778' if i == 'vid2' else '563'}}
                                                                         for i in params['id'].split(',')]})
assert memes.mark_youtube_shorts() == 1
assert {x['link'][-4:]: x['board'] for x in memes._load(D(0), D(0)) if x['source'] == 'youtube'} == {'vid1': '유튜브', 'vid2': '쇼츠'}
storage.set_meta(memes.YT_SHAPE_META, 'done')
# 분류 번호: 받을 때 저장, 이미 모은 것은 한 번 채움, 받는 분류 목록에 뉴스(25)는 없음
assert memes.youtube_rows([{'id': 'v', 'snippet': {'title': 't', 'categoryId': 17}}])[0]['category'] == '17'
assert '25' not in memes.YT_CHARTS and len(memes.YT_CHARTS) == 9
memes.requests.get = lambda url, params=None, **k: YtRes(200, {'items': [{'id': i, 'snippet': {'categoryId': '24'}} for i in params['id'].split(',')]})
assert memes.fill_youtube_categories() >= 1
assert {x['category'] for x in memes._load(D(0), D(0)) if x['source'] == 'youtube'} == {'24'}
storage.set_meta(memes.YT_CATEGORY_META, 'done')
memes.requests.get = yt_get
# 예전에 채널 번호로 저장한 영상은 채널 이름으로 (한 번만)
memes._save([{'source': 'youtube', 'post_key': 'oldch', 'title': '채널 번호 영상', 'board': '유튜브', 'author': 'UCabcdefghijklmnopqrstuv',
              'link': 'https://www.youtube.com/watch?v=oldch', 'day': D(0), 'posted_at': f'{D(0)} 08:00:00'}])
memes.requests.get = lambda url, params=None, **k: YtRes(200, {'items': [{'id': i, 'snippet': {'channelTitle': '이름 채널'}} for i in params['id'].split(',')]})
assert memes.fill_youtube_channels() == 1
assert [x['author'] for x in memes._load(D(0), D(0)) if x['link'].endswith('oldch')] == ['이름 채널']
with storage._db() as conn, conn:
    conn.execute("DELETE FROM meme_titles WHERE post_key = 'oldch'")
storage.set_meta(memes.YT_CHANNEL_META, 'done')
memes.requests.get = yt_get
row = memes.youtube_rows([{'id': 'vid1', 'snippet': {'title': 'a  b', 'channelId': 'c'}}], datetime(2026, 12, 14, 9, 30))[0]
assert row == {'source': 'youtube', 'post_key': 'vid1', 'title': 'a b', 'board': '유튜브', 'author': 'c',
               'link': 'https://www.youtube.com/watch?v=vid1', 'category': '', 'day': '2026-12-14', 'posted_at': '2026-12-14 09:30:00'}
# 오늘 처음 모았으니 세지는 않고(제목 수 그대로), 쿼카 웃음 글 목록에 영상이 같이 나옴
r2 = memes.analyze()
q2 = {h['term']: h for h in r2['hot']}['쿼카 웃음']
assert r2['titles'] == r['titles'] and q2['count'] == 12 and q2['post_total'] == 13 and dict(q2['boards'])['유튜브'] == 1
assert r2['late']['youtube'] == {'since': None, 'counted': False, 'wait_days': 14}   # 영상 2개뿐이라 아직 시작한 날로 치지 않음
assert r2['sources'][-1] == {'key': 'youtube', 'name': '유튜브', 'count': 2}
assert any(p['link'] == 'https://www.youtube.com/watch?v=vid1' for p in q2['posts'])
# 14일 쌓이면 셈
yt_today = [x for x in memes._load(D(0), D(0)) if x['source'] == 'youtube']
assert memes._Days(yt_today, ['youtube']).titles[D(0)] == 2 and memes._Days(yt_today).titles[D(0)] == 0
# 실패는 이유와 함께
memes.requests.get = lambda *a, **k: YtRes(403, {'error': {'message': 'quotaExceeded'}})
try:
    memes.collect_youtube()
    raise AssertionError('실패해야 함')
except Exception as e:
    assert str(e) == '유튜브 응답 403: quotaExceeded', e
print('유튜브 통과')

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

# ---- Gemini 뜻 풀이: 모델 고르기, 키는 머리글로만, 답 읽기
import gemini, json as _json
assert gemini.pick_model([
    {'name': 'models/gemini-3.5-flash', 'supportedGenerationMethods': ['generateContent']},
    {'name': 'models/gemini-3.6-flash', 'supportedGenerationMethods': ['generateContent']},
    {'name': 'models/gemini-3.8-flash-preview-11-20', 'supportedGenerationMethods': ['generateContent']},
    {'name': 'models/gemini-3.7-flash-lite', 'supportedGenerationMethods': ['generateContent']},
    {'name': 'models/gemini-3.9-flash-image', 'supportedGenerationMethods': ['generateContent']},
    {'name': 'models/gemini-4-pro', 'supportedGenerationMethods': ['generateContent']},
    {'name': 'models/gemini-3.9-flash', 'supportedGenerationMethods': ['embedContent']},
]) == 'gemini-3.6-flash'
assert gemini.pick_model([{'name': 'models/gemini-3.8-flash-preview', 'supportedGenerationMethods': ['generateContent']}]) == 'gemini-3.8-flash-preview'
assert gemini.pick_model([]) == ''
assert not gemini.configured()
calls = []


class FakeRes:
    def __init__(self, status, data):
        self.status_code, self._data, self.text = status, data, _json.dumps(data)

    def json(self):
        return self._data


def fake_get(url, params=None, headers=None, timeout=None):
    calls.append(('GET', url, headers))
    return FakeRes(200, {'models': [{'name': 'models/gemini-3.6-flash', 'supportedGenerationMethods': ['generateContent']}]})


def fake_post(url, data=None, headers=None, timeout=None):
    body = _json.loads(data.decode('utf-8'))
    calls.append(('POST', url, headers, body))
    prompt = body['contents'][0]['parts'][0]['text']
    terms = [line.split('말: ', 1)[1] for line in prompt.splitlines() if '. 말: ' in line]
    answer = [{'term': t, 'kind': 'meme' if t == '쿼카 웃음' else 'issue', 'meaning': f'{t} 뜻', 'origin': '짤에서' if t == '쿼카 웃음' else '',
               'sure': t != '쿼카 웃음'} for t in terms]
    return FakeRes(200, {'candidates': [{'content': {'parts': [{'text': _json.dumps(answer, ensure_ascii=False)}]}}]})


gemini.requests.get, gemini.requests.post = fake_get, fake_post
gemini.GEMINI_API_KEY = 'test-key-123'
hot_terms = [h['term'] for h in memes.analyze()['hot']]
assert memes.explain_pending() == len(hot_terms) >= 2, hot_terms
get, post = calls[0], calls[1]
assert get[1].endswith('/v1beta/models') and post[1].endswith('/models/gemini-3.6-flash:generateContent')
assert all('test-key-123' not in c[1] for c in calls) and post[2]['x-goog-api-key'] == 'test-key-123'
prompt = post[3]['contents'][0]['parts'][0]['text']
assert '1. 말: 쿼카 웃음' in prompt and prompt.count('   - ') <= memes.EXPLAIN_TITLES * len(hot_terms)
assert post[3]['generationConfig']['responseMimeType'] == 'application/json'
# 한 번 푼 말은 다시 묻지 않음, 화제는 순위에서 빠져 issues로
assert memes.explain_pending() == 0 and len(calls) == 2
r = memes.analyze()
assert [h['term'] for h in r['hot']] == ['쿼카 웃음'] and r['explain']
assert r['hot'][0]['note'] == {**r['hot'][0]['note'], 'kind': 'meme', 'meaning': '쿼카 웃음 뜻', 'origin': '짤에서', 'sure': False}
assert {x['term'] for x in r['issues']} == set(hot_terms) - {'쿼카 웃음'}
text = memes.build_message(r)
assert '💬 쿼카 웃음 뜻 (추정)' in text and '↳ 짤에서' in text and '📰 <b>오늘의 화제</b>' in text, text
# 7일 지난 풀이는 다시 물음
with storage._db() as conn, conn:
    conn.execute("UPDATE meme_notes SET asked_at = '2000-01-01 00:00:00' WHERE term = '쿼카 웃음'")
assert memes.explain_pending() == 1 and len(calls) == 3
# 실패하면 상태에 남기고 풀이는 그대로
gemini.requests.post = lambda *a, **k: FakeRes(429, {'error': {'message': 'quota'}})
with storage._db() as conn, conn:
    conn.execute("UPDATE meme_notes SET asked_at = '2000-01-01 00:00:00' WHERE term = '쿼카 웃음'")
memes._explain()
assert memes.status()['gemini']['error'] == '한도 초과 (429)' and memes.load_notes(['쿼카 웃음'])['쿼카 웃음']['meaning'] == '쿼카 웃음 뜻'
# 몰림(503): 같은 모델로 한 번 더, 그래도 안 되면 다음 모델로
gemini._model.update(names=['gemini-3.8-flash', 'gemini-3.7-flash'], at=time.time())
gemini.RETRY_WAIT_SECONDS = 0
tried = []
def busy_then_ok(url, data=None, headers=None, timeout=None):
    tried.append(url.rsplit('/', 1)[-1])
    return FakeRes(503, {'error': {'message': 'high demand'}}) if '3.8' in url else fake_post(url, data, headers, timeout)
gemini.requests.post = busy_then_ok
answer, used = gemini.generate_json('1. 말: 쿼카 웃음', memes.NOTE_SCHEMA)
assert used == 'gemini-3.7-flash' and tried == ['gemini-3.8-flash:generateContent'] * 2 + ['gemini-3.7-flash:generateContent'], tried
assert answer[0]['term'] == '쿼카 웃음'
# 요청이 잘못된 것(400)은 다른 모델로 넘기지 않음
tried.clear()
gemini.requests.post = lambda url, **k: tried.append(url) or FakeRes(400, {'error': {'message': 'bad'}})
try:
    gemini.generate_json('x', memes.NOTE_SCHEMA)
    raise AssertionError('실패해야 함')
except gemini.GeminiError as e:
    assert str(e) == '응답 400: bad' and len(tried) == 1
assert gemini.rank_models([{'name': 'models/gemini-omni-1.2-flash', 'supportedGenerationMethods': ['generateContent']},
                           {'name': 'models/gemini-flash-latest', 'supportedGenerationMethods': ['generateContent']},
                           {'name': 'models/gemini-3.7-flash', 'supportedGenerationMethods': ['generateContent']}]) == ['gemini-3.7-flash', 'gemini-flash-latest']
gemini.requests.post = fake_post
memes._explain()
assert memes.status()['gemini']['error'] == ''
# 기타로 갈린 말은 밈 순위·화제·텔레그램에서 빠지고 others로만
memes.save_notes([{'term': '시국선언', 'kind': 'other', 'meaning': '흔한 말', 'origin': '', 'sure': True}], 'test')
r4 = memes.analyze()
assert [x['term'] for x in r4['others']] == ['시국선언'] and '시국선언' not in {x['term'] for x in r4['hot'] + r4['issues']}
assert '시국선언' not in memes.build_message(r4)
memes.save_notes([{'term': '시국선언', 'kind': 'issue', 'meaning': '시국선언 뜻', 'origin': '', 'sure': True}], 'test')
assert memes.analyze()['others'] == []
print('뜻 풀이 통과')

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
board_admin(d, BASE)   # 대시보드·통계 등은 로그인해야 들어옴 (web_server.py SITE_LOCKED_PAGES)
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
    assert '유튜브 2 (14일 뒤부터 계산)' in txt('#day-stat'), txt('#day-stat')
    first = '#hot .meme[data-term="쿼카 웃음"]'
    assert js(f"return document.querySelectorAll('{first} .posts li').length") == 3
    assert js(f"return document.querySelector('{first} .posts mark').textContent") in ('쿼카', '웃음')
    assert js(f"return document.querySelector('{first} .posts a').target") == '_blank'
    assert txt(f'{first} .more') == '글 10개 더 보기 ▾'
    js(f"document.querySelector('{first} .more').click()")
    wait(lambda: js(f"return document.querySelectorAll('{first} .posts li').length") == 13)
    assert txt(f'{first} .more') == '접기 ▴'
    assert '기린줄넘기' in txt('#cool') and not js("return document.getElementById('cool-card').hidden")
    # 뜻 풀이 칸과 오늘의 화제
    assert txt(f'{first} .mean') == '뜻(추정)쿼카 웃음 뜻 · 제목만 보고 짐작↳ 짤에서', txt(f'{first} .mean')
    assert js("return document.querySelectorAll('#hot .meme').length") == 1
    assert not js("return document.getElementById('issue-card').hidden")
    assert js("return document.querySelectorAll('#issues > div').length") == len(hot_terms) - 1
    assert '뜻' in txt('#issues')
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
    # 홈 대시보드 '오늘의 밈' 카드: 급상승 밈과 뜻, 화제는 이름만, 누르면 밈 페이지의 그날로
    d.set_window_size(1280, 1000)
    d.get(BASE + '/'); js("localStorage.removeItem('dashboard_layout_v1')"); d.refresh()
    wait(lambda: js("return document.querySelectorAll('#memes-body .meme-row').length") > 0)
    assert txt('#memes-sub').startswith('급상승 1개 · '), txt('#memes-sub')
    assert txt('#memes-body .meme-term') == '쿼카 웃음새로' and '×' in txt('#memes-body .meme-num')
    assert txt('#memes-body .meme-mean') == '💬 쿼카 웃음 뜻 · 추정'
    assert txt('#memes-body .meme-issues').startswith('📰 화제') and '시국선언' in txt('#memes-body .meme-issues')
    assert js("return document.querySelector('#memes-body .meme-row').getAttribute('href')") == '/memes/#' + D(0)
    order = js("return [...document.querySelectorAll('#dash-grid > .card')].sort((a, b) => +a.style.order - +b.style.order).map(c => c.id)")
    assert order.index('card-memes') == order.index('card-stocks') + 1, order
    js("document.getElementById('card-memes').scrollIntoView()"); time.sleep(.3)
    d.save_screenshot(os.path.join(SHOTS, 'dashboard.png'))
    print('대시보드 카드 통과')
finally:
    d.quit()

# 추천 수를 처음 한 번 채우는 일(community.refill_counts, 시험은 test_community)은 실제 디시를 읽으므로 한 것으로 침
import community
storage.set_meta(community.COUNTS_META, 'x')

# ---- 에펨 포텐: 목록 줄 읽기(고정 인기글·핫딜·정치 빼기, 주석의 HH:MM, 지난 글 날짜), 쪽 넘기기, 기록이 7일 넘으면 계산에
def fm_li(cls, srl, title, reg, cat='유머', author='래드키', href=''):
    return (f'<li class="li {cls}"><div class="li"><h3 class="title"><a href="{href or "/index.php?mid=best&amp;document_srl=" + srl}">'
            f'<span class="ellipsis-target">{title}</span><span class="comment_count">[12]</span></a></h3>'
            f'<div><span class="category"><a href="/humor">{cat}</a> /</span><span class="regdate">{reg}</span><span class="author">/ {author}</span></div></div></li>')
FM_HTML = '<ul>' + ''.join([
    fm_li('li_best2_pop1 li_best2_hotdeal0 li_best2_politics0', '1', '고정 인기글', ' 6 시간 전 <!--\t\t07:20\t--> '),
    fm_li('li_best2_pop0 li_best2_hotdeal1 li_best2_politics0', '2', '[옥션] 닭다리살', ' 1 분 전 <!--\t\t12:59\t--> '),
    fm_li('li_best2_pop0 li_best2_hotdeal0 li_best2_politics1', '3', '정치 글', ' 3 분 전 <!--\t\t12:57\t--> '),
    fm_li('li_best2_pop0 li_best2_hotdeal0 li_best2_politics0', '10655102249', '우리나라에서  EPL 인기', ' 21 분 전 <!--\t\t12:39\t--> ', href='/best/10655102249'),
    fm_li('li_best2_pop0 li_best2_hotdeal0 li_best2_politics0', '10655000001', '밤 글', ' 14 시간 전 <!--\t\t23:10\t--> ', cat='해외축구'),
    fm_li('li_best2_pop0 li_best2_hotdeal0 li_best2_politics0', '10650000001', '지난 글', ' 2026.12.10 '),
]) + '</ul>'
rows = memes.fm_rows(FM_HTML, datetime(2026, 12, 14, 13, 0))
assert [(x['post_key'], x['title'], x['board'], x['author'], x['posted_at']) for x in rows] == [
    ('10655102249', '우리나라에서 EPL 인기', '유머', '래드키', '2026-12-14 12:39:00'),
    ('10655000001', '밤 글', '해외축구', '래드키', '2026-12-13 23:10:00'),
    ('10650000001', '지난 글', '유머', '래드키', '2026-12-10 00:00:00')], rows
assert rows[0] == {**rows[0], 'source': 'fmkorea', 'link': 'https://www.fmkorea.com/10655102249', 'day': '2026-12-14'}
# 쪽 넘기기: 처음엔 FM_MAX_PAGES쪽까지만(지난 글은 거슬러 모으지 않음), 다음엔 이미 모은 글이 많은 1쪽에서 멈춤
fm_live = [{'source': 'fmkorea', 'post_key': f'live{i}', 'title': f'라이브 글 {i} {random.choice(FILL)}', 'board': '유머', 'author': f'f{i}',
            'link': f'https://www.fmkorea.com/live{i}', 'day': D(0), 'posted_at': f'{D(0)} 12:00:00'} for i in range(100)]
pages_seen = []
def fake_fm_page(page):
    pages_seen.append(page)
    return fm_live[(page - 1) * 20: page * 20]
memes._fm_page, memes.FM_PAGE_WAIT_SECONDS = fake_fm_page, 0
assert memes.collect_fmkorea() == 60 and pages_seen == [1, 2, 3]
pages_seen.clear()
assert memes.collect_fmkorea() == 0 and pages_seen == [1]
with storage._db() as conn, conn:
    conn.execute("DELETE FROM meme_titles WHERE source = 'fmkorea'")
# 9일 전부터 날마다 300개 모였다고 치고 (쿼카 웃음은 오늘만 많이): 7일 넘었으니 계산에, 비교 기준은 에펨 기록이 있는 날만
fm_all, n = [], 0
for ago in range(9, -1, -1):
    for i in range(300):
        n += 1
        title = f"쿼카 웃음 {random.choice(FILL)}" if ago == 0 and i < 40 else ' '.join(random.sample(FILL, 4))
        fm_all.append({'source': 'fmkorea', 'post_key': f'f{n}', 'title': title, 'board': '유머', 'author': f'f닉{n}',
                       'link': f'https://www.fmkorea.com/f{n}', 'day': D(ago), 'posted_at': f'{D(ago)} 10:00:00'})
assert memes._save(fm_all) == len(fm_all)
late = memes.late_state(D(0))
assert late['fmkorea'] == {'since': D(9), 'counted': True, 'wait_days': 0} and not late['youtube']['counted']
assert not memes.late_state(D(3))['fmkorea']['counted'] and memes.late_state(D(3))['fmkorea']['wait_days'] == 1
r3 = memes.analyze()
assert r['titles'] + 290 <= r3['titles'] <= r['titles'] + 300 and r3['baseline_days'] == 9, (r3['titles'], r3['baseline_days'])
q3 = {h['term']: h for h in r3['hot']}['쿼카 웃음']
fm_quokka = len({' '.join(memes.raw_tokens(x['title'])) for x in fm_all if x['day'] == D(0) and '쿼카' in x['title']})
assert q3['count'] == 12 + fm_quokka and dict(q3['boards'])['유머'] == fm_quokka, (q3['count'], fm_quokka, q3['boards'])
assert '디시·오유·에펨 제목' in memes.build_message(r3)
# 끄면 모으지 않음
memes.MEMES_FMKOREA = False
pages_seen.clear(); memes._last_run['dc'] = 0
memes.collect_dc = lambda *a, **k: 0
memes.run_once()
assert pages_seen == []
print('에펨 포텐 통과')

# ---- 야갤 전체 글: 처음에 거슬러 모으지 않고, 기록이 7일 넘기 전엔 세지 않고 글 목록에만
assert not memes.late_state(D(0))['baseball']['since']
backfills = []
memes.collect_dc = lambda source=None, backfill=False: backfills.append((source['key'], backfill)) or 0
storage.set_meta(f"{memes.BACKFILL_META}:baseball", '')
memes._last_run['dc'] = time.time()
memes.run_once()
assert ('baseball', True) not in backfills, backfills
yg = [{'source': 'baseball', 'post_key': f'b{i}', 'title': f'쿼카 웃음 야갤 {i}', 'board': '야갤', 'author': f'y{i}',
       'link': f'https://gall.dcinside.com/board/view/?id=baseball_new13&no=b{i}', 'day': D(0), 'posted_at': f'{D(0)} 11:00:00'} for i in range(5)]
memes._save(yg)
# 첫날은 제목이 MIN_DAY_TITLES개 넘게 모인 날: 고정 공지 하나가 오래된 날에 있어도 그날로 치지 않음
memes._save([{**yg[0], 'post_key': 'notice', 'day': D(20), 'posted_at': f'{D(20)} 09:00:00'}])
memes._save([{**yg[0], 'post_key': f'bb{i}', 'title': f'야갤 잡담 {i} {random.choice(FILL)}'} for i in range(30)])
r5 = memes.analyze()
q5 = {h['term']: h for h in r5['hot']}['쿼카 웃음']
assert r5['late']['baseball'] == {'since': D(0), 'counted': False, 'wait_days': 7}
assert q5['count'] == q3['count'] and q5['post_total'] == q3['post_total'] + 5 and sum(p['board'] == '야갤' for p in q5['posts']) == 5
print('야갤 통과')

# ---- 오유 유머베스트: 목록 줄, 처음엔 14일치 거슬러, 평소엔 이미 모은 글이 절반 넘으면 멈춤, 바로 계산에 넣음
OU_HTML = '''<table><tr class="view list_tr_humordata" mn='1'><td class="no"><a href=/board/view.php?table=humorbest&no=1799932&s_no=1799932&no_tag=1&page=1>1799932</a></td>
<td class="subject"><a href="/board/view.php?table=humorbest&no=1799932&s_no=1799932&page=1" target="_top">7살 어린  직원이 집에</a><span class='list_memo_count_span'> [6]</span></td>
<td class="name"><a href="list.php?kind=member&mn=1">감동브레이커</a></td><td class="date">26/12/14 14:33</td><td class="oknok">104 / 3</td></tr>
<tr class="view"><td class="subject"><a href="/x">번호 없음</a></td><td class="date">26/12/14 14:00</td></tr></table>'''
assert memes.ou_rows(OU_HTML) == [{'source': 'todayhumor', 'post_key': '1799932', 'title': '7살 어린 직원이 집에', 'board': '오유', 'author': '감동브레이커',
    'link': 'https://www.todayhumor.co.kr/board/view.php?table=humorbest&no=1799932', 'day': '2026-12-14', 'posted_at': '2026-12-14 14:33:00',
    'votes': 104, 'comments': 6}]
ou_seen = []
def fake_ou_page(page, per_day=3):
    ou_seen.append(page)
    out = []
    for i in range(30):
        n = (page - 1) * 30 + i
        d = D(n // per_day)
        out.append({'source': 'todayhumor', 'post_key': f'o{n}', 'title': f'쿼카 웃음 오유 {FILL[n]}' if n < 4 else f'오유 글 {n} {random.choice(FILL)}', 'board': '오유',
                    'author': f'o{n}', 'link': f'https://www.todayhumor.co.kr/board/view.php?table=humorbest&no={n}', 'day': d, 'posted_at': f'{d} 10:00:00'})
    return out
memes._ou_page = fake_ou_page
storage.set_meta(f"{memes.BACKFILL_META}:todayhumor", '')
memes._last_run['dc'] = time.time()
memes.run_once()
assert ou_seen == [1, 2, 3], ou_seen   # 3쪽은 다 14일보다 오래돼 멈춤
ou_seen.clear(); memes._last_run['dc'] = 0
memes.run_once()
assert ou_seen == [1], ou_seen
r6 = memes.analyze()
q6 = {h['term']: h for h in r6['hot']}['쿼카 웃음']
assert r6['titles'] == r5['titles'] + 3 and q6['count'] == q5['count'] + 3, (r6['titles'], r5['titles'], q6['count'])
assert sum(p['board'] == '오유' for p in q6['posts']) == 3
assert [x['count'] for x in r6['sources'] if x['key'] == 'todayhumor'] == [3]
print('오유 통과')
print('오늘의 밈 통과')
