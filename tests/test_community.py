"""커뮤니티 베스트 자료 (community.py, community_read.py): 예전 DB 이전, 추천·댓글 수 새로 고침, 한 줄기로 모으기(인기·지금 뜨는),
더할 수 있는 사이트의 목록 읽기, 거절하면 저절로 끄기, 디시 갤러리 더하기·빼기, 읽음·보관, 글·댓글 읽기.
사이트 화면 조각은 실제 모양을 줄인 것 (별명·제목은 지어낸 것). 인터넷에 나가지 않음"""
import os, sys, sqlite3, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
from datetime import date, datetime, timedelta
OUT = tempfile.mkdtemp()
os.environ.update(OUTPUT_DIR=OUT, LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', MEMES='0')
# 예전 DB: 추천·댓글 수 칸과 커뮤니티 표가 없던 때의 제목 표
old = sqlite3.connect(os.path.join(OUT, 'board.db'))
old.execute("""CREATE TABLE meme_titles (id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT NOT NULL, post_key TEXT NOT NULL, title TEXT NOT NULL,
    board TEXT, author TEXT, link TEXT, day TEXT NOT NULL, posted_at TEXT, collected_at TEXT, UNIQUE(source, post_key))""")
yday = (date.today() - timedelta(days=1)).isoformat()
old.execute("INSERT INTO meme_titles(source, post_key, title, board, author, link, day, posted_at) VALUES('dcbest', 'old1', '예전에 모은 글', '중갤', 'a', 'https://e.test/old1', ?, ?)",
            (yday, yday + ' 10:00:00'))
old.commit(); old.close()
import storage, memes, community as c, community_read as r
import user_prefs
storage.init_db()
with storage._db() as conn:
    cols = {x[1] for x in conn.execute("PRAGMA table_info(meme_titles)")}
    assert {'votes', 'comments'} <= cols, cols
    assert conn.execute("SELECT title, votes FROM meme_titles").fetchone()[:] == ('예전에 모은 글', None)
print('예전 DB 이전 통과')

NOW = datetime.now().replace(hour=12, minute=0, second=0, microsecond=0)
TODAY = date.today().isoformat()


def row(source, key, title, board, at, votes=None, comments=None):
    return {'source': source, 'post_key': key, 'title': title, 'board': board, 'author': 'a', 'link': f'https://e.test/{source}/{key}', 'day': at.strftime('%Y-%m-%d'),
            'posted_at': at.strftime('%Y-%m-%d %H:%M:%S'), 'votes': votes, 'comments': comments}


H = lambda n: NOW - timedelta(hours=n)
# 추천 수를 모르는 날(예전 기록)은 counted가 꺼짐
r0 = c.best(yday)
assert [p['title'] for p in r0['posts']] == ['예전에 모은 글'] and r0['counted'] is False and r0['posts'][0]['pop'] == 0

# ---- 추천·댓글 수: 다시 읽으면 새로 고치고, 새로 더한 개수에는 넣지 않음
assert memes._save([row('dcbest', '1', '실베 큰 글', '중갤', H(5), 100, 20)]) == 1
assert memes._save([row('dcbest', '1', '실베 큰 글', '중갤', H(5), 300, 90)]) == 0
p = c.best(now=NOW)['posts'][0]
assert (p['votes'], p['comments'], p['tag'], p['time']) == (300, 90, '중갤', '07:00'), p
memes._save([row('dcbest', '1', '실베 큰 글', '중갤', H(5))])   # 수를 못 읽은 날은 앞의 수를 그대로
assert c.best(now=NOW)['posts'][0]['votes'] == 300

# ---- 그대로인 글은 쓰지 않음: 다른 저장이 잠그고 있어도 기다리지 않고 끝남. 여럿이면 수가 바뀐 글만 고침
side = sqlite3.connect(os.path.join(OUT, 'board.db'), isolation_level=None)
side.execute("BEGIN IMMEDIATE")
began = time.time()
assert memes._save([row('dcbest', '1', '실베 큰 글', '중갤', H(5), 300, 90), row('dcbest', '1', '실베 큰 글', '중갤', H(5))]) == 0
assert time.time() - began < 2, '바뀐 것이 없는데 잠금을 기다림'
side.execute("ROLLBACK")
memes._save([row('dcbest', f'w{i}', f'쓰기 확인 {i}', '중갤', H(5), 10, 1) for i in range(3)])
side.executescript("CREATE TABLE t_upd(k TEXT); CREATE TRIGGER t_upd_on AFTER UPDATE ON meme_titles BEGIN INSERT INTO t_upd VALUES(new.post_key); END;")
counts = lambda key: side.execute("SELECT votes, comments FROM meme_titles WHERE source = 'dcbest' AND post_key = ?", (key,)).fetchone()
assert memes._save([row('dcbest', 'w0', '쓰기 확인 0', '중갤', H(5), 10, 1), row('dcbest', 'w1', '쓰기 확인 1', '중갤', H(5), 11, None),
                    row('dcbest', 'w2', '쓰기 확인 2', '중갤', H(5), 12, 1), row('dcbest', 'w2', '쓰기 확인 2', '중갤', H(5), 13, 2),
                    row('dcbest', 'w3', '새 글', '중갤', H(5), 5, 5)]) == 1
assert [r[0] for r in side.execute("SELECT k FROM t_upd ORDER BY k")] == ['w1', 'w2']
assert [counts(f'w{i}') for i in range(4)] == [(10, 1), (11, 1), (13, 2), (5, 5)]
# 읽은 뒤 다른 곳이 먼저 저장한 글: 새 글로 세지 않고 수만 고침
real_known, memes._known_counts = memes._known_counts, lambda rows: {}
assert memes._save([row('dcbest', 'w3', '새 글', '중갤', H(5), 6, None)]) == 0 and counts('w3') == (6, 5)
memes._known_counts = real_known
side.executescript("DROP TRIGGER t_upd_on; DROP TABLE t_upd; DELETE FROM meme_titles WHERE post_key IN ('w0', 'w1', 'w2', 'w3');")
side.close()
print('바뀐 것만 저장 통과')

# ---- 한 줄기: 사이트 규모를 맞춰 견줌, 같은 글은 하나로, '지금 뜨는'은 어젯밤 글도
memes._save([row('dcbest', f'n{i}', f'실베 보통 글 {i}', '중갤', H(6), 90, 20) for i in range(5)]
            + [row('todayhumor', f'o{i}', f'오유 보통 글 {i}', '오유', H(6), 8, 4) for i in range(5)]
            + [row('todayhumor', 'big', '오유에서 아주 뜬 글', '오유', H(4), 120, 60),
               row('singlebungle', 's1', '두 곳에 다 있는 글', '싱갤', H(3), 40, 5), row('dcbest', 's1b', '두 곳에 다 있는 글', '싱갤', H(2), 80, 30),
               row('singlebungle', 's2', '말머리 있는 글', '훌쩍', H(3), 50, 5),
               row('todayhumor', 'ㅋ1', 'ㅋㅋ', '오유', H(6), 1, 0), row('singlebungle', 'ㅋ2', 'ㅋㅋ', '싱갤', H(6), 1, 0),
               row('baseball', 'x', '야갤 전체 글', '야갤', H(1), 900, 900),
               row('dcbest', 'night', '어젯밤에 올라온 글', '기갤', NOW - timedelta(hours=12, minutes=0), 90, 10)])
b = c.best(now=NOW)
posts = {p['title']: p for p in b['posts']}
assert '야갤 전체 글' not in posts and b['counted'] is True
assert posts['오유에서 아주 뜬 글']['pop'] > posts['실베 큰 글']['pop'], '사이트 평소 글에 견준 값이어야 함'
assert [p['pop'] for p in b['posts']] == sorted((p['pop'] for p in b['posts']), reverse=True)
both = posts['두 곳에 다 있는 글']
assert both['src'] == ['dcbest', 'singlebungle'] and both['votes'] == 80 and both['link'].endswith('s1b'), both
assert '[훌쩍] 말머리 있는 글' in posts and posts['[훌쩍] 말머리 있는 글']['tag'] == '싱갤'
assert sum(p['title'] == 'ㅋㅋ' for p in b['posts']) == 2   # 아주 짧은 제목은 다른 글일 수 있음
assert posts['두 곳에 다 있는 글']['rise'] > posts['실베 보통 글 1']['rise'] > 0
early = c.best(now=datetime.combine(date.today(), datetime.min.time()) + timedelta(hours=1))   # 새벽 1시: 어제 글이 '지금 뜨는'에
memes._save([row('dcbest', 'late', '자정 직전 글', '기갤', datetime.combine(date.today(), datetime.min.time()) - timedelta(minutes=10), 90, 10)])
late = {p['title']: p for p in c.best(now=datetime.combine(date.today(), datetime.min.time()) + timedelta(hours=1))['posts']}['자정 직전 글']
assert late['prev'] is True and late['rise'] > 0 and late['time'] == '23:50'
assert '자정 직전 글' not in {p['title'] for p in c.best(now=NOW + timedelta(hours=5))['posts']}   # 12시간이 지나면 빠짐
assert '자정 직전 글' in {p['title'] for p in c.best(yday)['posts']} and not any(p['prev'] for p in c.best(yday)['posts'])
assert c.best('2999-01-01')['day'] == TODAY
print('한 줄기 통과')

# ---- 더할 수 있는 사이트의 목록 읽기
at = datetime(2026, 12, 25, 2, 0)
assert c._when('01:40:01', at) == ('2026-12-25', '2026-12-25 01:40:00') and c._when('23:50', at) == ('2026-12-24', '2026-12-24 23:50:00')
assert c._when('12-24', at)[0] == '2026-12-24' and c._when('12/31', datetime(2027, 1, 1, 9))[0] == '2026-12-31' and c._when('어제', at) is None
inven = c.inven_rows('''<table><tr class="lgtm"><td class="tit"><a class="subject-link" href="https://www.inven.co.kr/board/webzine/2097/11?my=chuchu">
<span class="category">[이슈]</span> 인벤 글 </a><span class="con-comment">[45]</span></td><td class="user"><span class="layerNickName">가나</span></td>
<td class="date">17:14</td><td class="view">2,596</td><td class="reco">1,031</td></tr></table>''', at)
assert [(x['title'], x['votes'], x['comments'], x['link'], x['day']) for x in inven] == [('인벤 글', 1031, 45, 'https://www.inven.co.kr/board/webzine/2097/11', '2026-12-24')], inven
pp = c.ppomppu_rows('''<table><tr class="baseList" data-bbs_id="stock" data-bbs_no="47"><td class="baseList-numb"><a>증권포럼</a></td><td><a class="baseList-title" href="#"><img> 뽐뿌 글</a>
<span class="list_comment2">30</span></td><td><div class="list_name">가나</div></td><td class="board_date">01:40:01</td><td class="board_date">12 - 3</td><td class="board_date">3703</td></tr>
<tr class="baseList" data-bbs_id="sponsor" data-bbs_no="1"><td class="baseList-numb">광고</td><td><a class="baseList-title" href="#">광고 글</a></td><td class="board_date">01:40:01</td><td class="board_date">2 - 0</td></tr></table>''', at)
assert [(x['title'], x['board'], x['votes'], x['comments'], x['link']) for x in pp] == [('뽐뿌 글', '증권포럼', 12, 30, 'https://www.ppomppu.co.kr/zboard/view.php?id=stock&no=47')], pp
arca = c.arca_rows('''<div class="vrow notice"><a class="title" href="/b/live/1">공지</a></div><div class="vrow hybrid"><span class="badges"><a class="badge">만화</a><a class="badge">단편</a></span>
<a class="title hybrid-title" href="/b/live/19?p=1"><span class="media-icon"></span> 아카 글 <span class="info"><span class="comment-count">[4]</span></span></a>
<span class="user-info">가나</span><time datetime="2026-12-24T15:28:09.000Z">1시간전</time><span class="vcol col-rate">19</span></div>''', at)
assert [(x['title'], x['board'], x['votes'], x['comments'], x['posted_at']) for x in arca] == [('아카 글', '만화', 19, 4, '2026-12-25 00:28:09')], arca
bobae = c.bobae_rows('''<table><tr itemscope><td class="category" title="신유머/이슈/움짤"><a>신유머/이..</a></td><td><a class="bsubject" href="/view?code=best&No=105&vdate=">보배 글</a>
(<strong class="totreply">9</strong>)</td><td><span class="author">가나</span></td><td class="date">12/24</td><td class="recomm"><font>26</font></td></tr></table>''', at)
assert [(x['title'], x['board'], x['votes'], x['comments'], x['day']) for x in bobae] == [('보배 글', '신유머/이슈/움짤', 26, 9, '2026-12-24')], bobae
ou = c.ou_best_rows('''<table><tr class="view"><td class="no"><a href="/board/view.php?table=bestofbest&no=48">48</a></td><td class="subject"><a href="/board/view.php?table=bestofbest&no=48">오유 글</a>
<span class="list_memo_count_span"> [13]</span></td><td class="name">가나</td><td class="date">26/12/24 17:23</td><td class="hits">5003</td><td class="oknok">1,058 / 2</td></tr></table>''')
assert [(x['source'], x['votes'], x['comments'], x['link']) for x in ou] == [('ou_best', 1058, 13, 'https://www.todayhumor.co.kr/board/view.php?table=bestofbest&no=48')], ou
print('목록 읽기 통과')

# 쪽 받기: 같은 사이트 안에서 넘기는 것만 따라가고, 거절은 Blocked, 옛 글자 방식(euc-kr)도 읽음
class Res:
    def __init__(self, status, body=b'', location=None):
        self.status_code, self.content, self.encoding, self.headers = status, body, None, {'Location': location} if location else {}
asked = []
def fake_get(url, **kw):
    asked.append(url)
    assert kw['allow_redirects'] is False
    return {'/a': Res(302, location='/b'), '/b': Res(200, '<meta charset=euc-kr>가나'.encode('cp949')), '/out': Res(302, location='http://127.0.0.1/admin'),
            '/no': Res(403), '/loop': Res(302, location='/loop')}['/' + url.split('/')[-1]]
real_get, c.requests.get = c.requests.get, fake_get
assert c.fetch_page('https://site.test/a').endswith('가나') and asked == ['https://site.test/a', 'https://site.test/b']
for path, kind in (('out', Exception), ('loop', Exception), ('no', c.Blocked)):
    try:
        c.fetch_page('https://site.test/' + path)
    except kind:
        continue
    raise AssertionError(path)
assert not any('127.0.0.1' in u for u in asked)
c.requests.get = real_get

# ---- 켜고 끄기: 처음엔 꺼져 있음, 거절하면 저절로 끄고 다시 두드리지 않음
calls = []
def fake_page(url, referer=None):
    calls.append(url)
    if 'arca' in url:
        raise c.Blocked('사이트가 거절했어요 (응답 403)')
    if 'bobae' in url:
        raise Exception('응답 500')
    now = datetime.now()
    return f'''<table><tr><td><a class="subject-link" href="/board/webzine/2097/11">인벤에서 온 글</a></td><td class="date">{now:%H:%M}</td><td class="reco">31</td></tr>
<tr><td><a class="subject-link" href="/board/webzine/2097/12">사흘 전 인벤 글</a></td><td class="date">{now - timedelta(days=3):%m-%d}</td><td class="reco">31</td></tr></table>'''
c.fetch_page = fake_page
state = lambda: {s['key']: s for s in c.list_sources()['sources']}
assert [k for k, s in state().items() if s['enabled']] == ['dcbest', 'singlebungle', 'baseball_best', 'todayhumor', 'youtube']
c.collect_extra()
assert calls == []
for k in ('inven', 'bobae', 'arca'):
    c.set_enabled(k, True)
c.collect_extra()
s = state()
assert len(calls) == 3 and s['inven']['enabled'] and s['bobae']['enabled'] and '500' in s['bobae']['error'], s   # 잠깐 오류는 그대로 둠
assert not s['arca']['enabled'] and '403' in s['arca']['blocked']
c.collect_extra()
assert len(calls) == 5 and not any('arca' in u for u in calls[3:])   # 거절한 곳은 다시 두드리지 않음
c.set_enabled('arca', True)
assert state()['arca']['blocked'] == '' and state()['arca']['enabled']
c.set_enabled('arca', False)
got = {p['title']: p for p in c.best()['posts']}
assert got['인벤에서 온 글']['tag'] == '인벤' and '사흘 전 인벤 글' not in got
with storage._db() as conn:
    assert conn.execute("SELECT COUNT(*) FROM meme_titles WHERE source = 'inven'").fetchone()[0] == 1
# 끈 곳의 글은 숨고, 다시 켜면 보임. 더한 사이트는 밈 계산에 안 들어감
c.set_enabled('inven', False)
assert '인벤에서 온 글' not in {p['title'] for p in c.best()['posts']}
c.set_enabled('todayhumor', False)
assert not c.enabled('todayhumor') and not any(p['tag'] == '오유' for p in c.best(now=NOW)['posts'])
c.set_enabled('todayhumor', True)
assert not c.SITE_KEYS & (memes.COUNTED_SOURCES | memes.late_keys())
try:
    c.set_enabled('없는곳', True); assert False
except c.SourceError:
    pass
print('켜고 끄기 통과')

# ---- 추천 수 처음 한 번 채우기: 어제·오늘 글이 남은 쪽까지만, 끈 곳과 야갤 전체 글은 빼고, 두 번 하지 않음
import dcinside
pages = []
def fake_dc_page(client, source, page):
    pages.append((source['key'], page))
    return [row(source['key'], f'r{page}', f'채운 글 {page}', '', datetime.now() - timedelta(days=page - 1), 7, 1)]
real_page, memes._dc_page = memes._dc_page, fake_dc_page
real_client, dcinside.create_client = dcinside.create_client, lambda: type('Client', (), {'close': lambda self: None})()
c.set_enabled('singlebungle', False)
c.refill_counts()
assert pages == [(k, n) for k in ('dcbest', 'baseball_best') for n in (1, 2, 3)], pages   # 3쪽은 그제 글뿐이라 멈춤
c.refill_counts()
assert len(pages) == 6
with storage._db() as conn, conn:
    assert conn.execute("SELECT COUNT(*) FROM meme_titles WHERE title LIKE '채운 글%'").fetchone()[0] == 4   # 그제 글은 저장하지 않음
    conn.execute("DELETE FROM meme_titles WHERE title LIKE '채운 글%'")
c.set_enabled('singlebungle', True)
memes._dc_page, dcinside.create_client = real_page, real_client
print('추천 수 채우기 통과')

# ---- 디시 갤러리
G = 'https://gall.dcinside.com/'
assert c.parse_gallery(G + 'board/lists/?id=food') == (('board',), 'food') and c.parse_gallery(G + 'mgallery/board/view/?id=abc&no=3') == (('mgallery/board',), 'abc')
assert c.parse_gallery('https://m.dcinside.com/board/food')[0] == c.DC_PATHS
def refuse(func, *args, **kw):
    try:
        func(*args, **kw)
    except c.SourceError as e:
        return str(e)
    raise AssertionError('거절해야 함')
assert '미니' in refuse(c.parse_gallery, G + 'mini/board/lists/?id=x') and '주소' in refuse(c.parse_gallery, 'https://evil.test/?id=food')
assert c.blocked_ids('User-agent: Bot\nDisallow: /board/lists/?id=onlybot\n\nUser-agent: *\nDisallow: /board/lists/?id=cat\nDisallow: /mgallery/board/lists/?id=dd_x\n') == {'cat', 'dd_x'}
assert '막아 둔' in refuse(c.add_gallery, 'cat', 'board', '고양이')
assert '이미' in refuse(c.add_gallery, 'dcbest', 'board', '실베')
assert '이름' in refuse(c.add_gallery, 'food', 'board', '열 글자를 훌쩍 넘는 이름') and '추천' in refuse(c.add_gallery, 'food', 'board', '음식', 7)
assert '주소' in refuse(c.add_gallery, 'food', '../x', '음식')
key = c.add_gallery('food', 'board', '음식', 30, True)
assert key == 'dc_food' and '이미' in refuse(c.add_gallery, 'food', 'board', '음식')
g = c.galleries()[0]
assert g['max_pages'] == 1 and not g['backfill'] and 'exception_mode=recommend' in memes.dc_list_url(g)
assert [(x['title'], x['board'], x['votes'], x['comments']) for x in memes.dc_rows([
    {'id': 'dc-food-9', 'title': '[맛집] 국수', 'date': f'{TODAY} 09:00:00', 'list_votes': 12, 'list_comment_count': 3},
    {'id': 'dc-food-8', 'title': '말머리 없는 글', 'date': f'{TODAY} 09:00:00'}], g)] == [('국수', '맛집', 12, 3), ('말머리 없는 글', '', None, None)]
memes._save([row(key, 'f1', '음식 갤러리 글', '', H(3), 45, 5), row(key, 'f2', '추천 모자란 글', '', H(3), 10, 5)])
food = [p for p in c.best(now=NOW)['posts'] if p['tag'] == '음식']
assert [p['title'] for p in food] == ['음식 갤러리 글'], food
# 밈 계산: 더한 지 7일 뒤부터
late = memes.late_state(TODAY)[key]
assert late == {'since': TODAY, 'counted': False, 'wait_days': 7} and key in memes.late_keys()
assert key in [x['key'] for x in memes.analyze(TODAY)['sources']]
with storage._db() as conn, conn:
    conn.execute("UPDATE community_sources SET created_at = ? WHERE key = ?", ((date.today() - timedelta(days=8)).isoformat() + ' 00:00:00', key))
assert memes.late_state(TODAY)[key]['counted'] and memes.analyze(TODAY)
c.update_gallery(key, name='먹을것', min_votes=0, in_memes=False)
assert key not in memes.late_keys() and key not in [x['key'] for x in memes.analyze(TODAY)['sources']]
assert len([p for p in c.best(now=NOW)['posts'] if p['tag'] == '먹을것']) == 2
for i in range(c.MAX_GALLERIES - 1):
    c.add_gallery(f'more{i}', 'board', f'갤{i}')
assert '10곳' in refuse(c.add_gallery, 'one_more', 'board', '하나 더')
print('갤러리 통과')

# ---- 읽음·보관 (회원마다)
link = 'https://e.test/dcbest/1'
assert c.mark_read(1, link) and c.set_saved(1, 'https://e.test/dc_food/f1', True)
assert not c.mark_read(1, 'https://evil.test/x') and not c.mark_read(None, link) and not c.mark_read(1, None) and not c.mark_read(1, ['x'])
me, you = {p['link']: p for p in c.best(user_id=1)['posts']}, {p['link']: p for p in c.best(user_id=2)['posts']}
assert me[link]['read'] and not me[link]['saved'] and not you[link]['read'] and c.best(user_id=1)['saved_count'] == 1 and c.best(user_id=2)['saved_count'] == 0
c.remove_gallery(key)   # 갤러리를 빼도 보관한 글은 남음
assert [(p['title'], p['tag'], p['day']) for p in c.saved(1)] == [('음식 갤러리 글', '먹을것', TODAY)] and c.saved(2) == [] and c.saved(None) == []
assert not any(p['tag'] == '먹을것' for p in c.best()['posts'])
assert c.set_saved(1, 'https://e.test/dc_food/f1', False) and c.saved(1) == []
c.set_saved(1, link, True)
assert c.prune_marks(date.today() + timedelta(days=90)) == 0 and c.saved(1)   # 보관한 것은 안 지움
user_prefs.put(1, 'community_hide', {'boards': ['야갤'], 'words': ['광고']})
assert user_prefs.get(1)['community_hide']['words'] == ['광고']
print('읽음·보관 통과')

# ---- 글 읽기: 거를 주소, 본문 조각, 댓글
assert r.page_kind('https://gall.dcinside.com/board/view/?id=a&no=1') == 'dc' and r.page_kind('https://arca.live/b/live/1') == 'arca'
assert r.page_kind('https://evil.test/?gall.dcinside.com') is None and r.page_kind('file:///etc/passwd') is None and r.page_kind('http://[bad') is None
assert r.page_kind('https://www.ppomppu.co.kr/zboard/view.php?id=stock&no=1') is None and r.read('https://www.ppomppu.co.kr/x') == {'outside': True}
assert r.image_referer('https://dcimg6.dcinside.co.kr/viewimage.php?id=1') == 'https://gall.dcinside.com/' and r.image_referer('https://ac.arca.live/a.png') == 'https://arca.live/'
assert r.image_referer('http://127.0.0.1/a.png') is None and r.image_referer('https://dcinside.co.kr.evil.test/a.png') is None and r.fetch_image('http://127.0.0.1/a.png') is None
assert r.sniff_image(b'\xff\xd8\xff\xe0xx') == 'image/jpeg' and r.sniff_image(b'GIF89a') == 'image/gif' and r.sniff_image(b'<svg') is None
IMG = lambda u: {'img': r.proxied(u)}
dc = r.parse_dc('''<div class="gallview_head"><div class="gall_writer" data-nick="글쓴이" data-uid="u1"></div><span class="gall_date" title="2026-12-24 21:41:03"></span></div>
<input id="e_s_n_o" value="abc"><div class="write_div"><p>첫 줄<br>둘째   <b>줄</b> - dc official App</p><script>alert(1)</script><!-- 주석 --><p>출처: 미국 주식 갤러리 [원본 보기]</p>
<img src="//dcimg6.dcinside.co.kr/viewimage.php?id=1"><img class="lazy" src="loading.gif" data-original="https://dcimg8.dcinside.co.kr/viewimage.php?id=2">
<img src="https://evil.test/x.png"><img src="https://evil.test/y.png"><video data-src="https://dcimg6.dcinside.co.kr/viewimage.php?id=3"></video>
<iframe src="https://www.youtube.com/embed/abcdefghijk?x=1"></iframe><iframe src="https://evil.test/frame"></iframe>&lt;b&gt;글자&lt;/b&gt;</div>
<span class="up_num">1,234</span><span class="gall_comment">댓글 56</span>''')
assert dc['blocks'] == [{'p': '첫 줄'}, {'p': '둘째 줄'}, IMG('https://dcimg6.dcinside.co.kr/viewimage.php?id=1'), IMG('https://dcimg8.dcinside.co.kr/viewimage.php?id=2'),
                        {'ext': 'image'}, IMG('https://dcimg6.dcinside.co.kr/viewimage.php?id=3'), {'yt': 'abcdefghijk'}, {'ext': 'video'}, {'p': '<b>글자</b>'}], dc['blocks']
assert (dc['votes'], dc['comments'], dc['author'], dc['at'], dc['_esno']) == (1234, 56, '글쓴이', '12.24 21:41', 'abc')
cm = r.dc_comments([{'no': '0', 'memo': '광고'}, {'no': '5', 'nicktype': 'COMMENT_BOY', 'memo': '광고'}, {'no': '6', 'del_yn': 'Y', 'memo': '삭제'},
                    {'no': '7', 'name': 'ㅇㅇ', 'ip': '1.2', 'reg_date': '12.24 21:43:10', 'memo': '첫<br>댓글 - dc App', 'depth': 0},
                    {'no': '8', 'name': '글쓴이', 'user_id': 'u1', 'reg_date': '2026.12.24 21:44:10', 'memo': '<img class="written_dccon" src="//dcimg5.dcinside.com/dccon.php?no=1">', 'depth': 1}], 'u1')
assert cm == [{'a': 'ㅇㅇ(1.2)', 't': '12.24 21:43', 'x': '첫\n댓글', 'd': 0, 'v': 0, 'w': False, 'img': ''},
              {'a': '글쓴이', 't': '12.24 21:44', 'x': '', 'd': 1, 'v': 0, 'w': True, 'img': r.proxied('https://dcimg5.dcinside.com/dccon.php?no=1')}], cm
ou = r.parse_ou('''<div class="writerInfoContents"><div>추천 : <span class='view_ok_nok'>14</span></div><div>댓글 : 10개</div><div>등록시간 : 2026/12/24 17:23:01</div></div>
<div class="viewContent"><div>오유 본문</div><img src="http://thimg.todayhumor.co.kr/upfile/a.jpg"><video><source src="https://video.test/a.mp4"></video></div>
<script>var parent_table = "humordata"; var parent_id = "20";</script>''')
assert ou['blocks'] == [{'p': '오유 본문'}, IMG('http://thimg.todayhumor.co.kr/upfile/a.jpg'), {'vid': 'https://video.test/a.mp4'}], ou
assert (ou['votes'], ou['comments'], ou['at'], ou['_parent']) == (14, 10, '12.24 17:23', ('humordata', '20'))
assert r.ou_comments([{'is_system': True, 'memo': '베스트'}, {'is_del': 'True', 'memo': 'x'}, {'no': '1', 'name': '가', 'date': '2026-12-21 21:28:10', 'ok': '21', 'memo': '좋아요<br />정말', 'parent_memo_no': '0'},
                      {'no': '2', 'name': '나', 'date': '2026-12-21 21:29:10', 'ok': '0', 'memo': '답글', 'parent_memo_no': '1'}], '나') == [
    {'a': '가', 't': '12.21 21:28', 'x': '좋아요\n정말', 'd': 0, 'v': 21, 'w': False, 'img': ''}, {'a': '나', 't': '12.21 21:29', 'x': '답글', 'd': 1, 'v': 0, 'w': True, 'img': ''}]
ar = r.parse_arca('''<div class="article-head"><span class="user-info">글쓴이</span></div><div class="article-info"><span class="head">추천</span> <span class="body">84</span><span class="head">댓글</span> <span class="body">2</span>
<span class="head">작성일</span><span class="body"><time datetime="2026-12-24T08:16:40.000Z"></time></span></div><div class="article-content"><p><img src="//ac.arca.live/a.webp"></p><p>아카 본문</p></div>
<div class="list-area"><div class="comment-wrapper"><div class="comment-item"><span class="user-info">가</span><time datetime="2026-12-24T08:26:39.000Z"></time><div class="message"><div class="text"><pre>첫 댓글</pre></div></div></div>
<div class="comment-wrapper"><div class="comment-item"><span class="user-info">글쓴이</span><time datetime="2026-12-24T08:27:39.000Z"></time><div class="message"><div class="text">답글</div></div></div></div></div></div>''')
assert ar['blocks'] == [IMG('https://ac.arca.live/a.webp'), {'p': '아카 본문'}] and (ar['votes'], ar['comments'], ar['at']) == (84, 2, '12.24 17:16')
assert [(x['a'], x['d'], x['w'], x['t']) for x in ar['cm']] == [('가', 0, False, '12.24 17:26'), ('글쓴이', 1, True, '12.24 17:27')], ar['cm']
bo = r.parse_bobae('''<div class="writerProfile"><span class="author">글쓴이</span></div><span class="countGroup">조회 <em>4,070</em> | 추천 <em>25</em> | 2026.12.24 (목) 22:57</span><div class="bodyCont"><p>보배 본문</p></div>
<ul id="cmt_reply"><li><dl><dt><span class="author">가</span> <span class="date">26.12.24 23:30</span></dt><dd id="small_cmt_1"> 댓글 </dd></dl><div class="updownbox"><dl><dd class="fl first"><a>추천 4</a></dd></dl></div></li></ul>''')
assert (bo['votes'], bo['at']) == (25, '12.24 22:57') and [(x['a'], x['x'], x['v'], x['t']) for x in bo['cm']] == [('가', '댓글', 4, '12.24 23:30')], bo
deep = r.parse_inven('<div id="powerbbsContent">' + '<div>' * 3000 + '깊은 글' + '</div>' * 3000 + '</div>')
assert {'p': '깊은 글'} in deep['blocks'] and deep['cm_outside']

# 읽은 글은 30분 기억, 화면에 필요 없는 값은 보내지 않음, 거절·오류는 안내
seen = []
def fake_fetch(link, kind):
    seen.append(link)
    if link.endswith('no=403'):
        raise c.Blocked('사이트가 거절했어요 (응답 403)')
    if link.endswith('no=500'):
        raise Exception('응답 500')
    return dict(dc)
r._fetch = fake_fetch
L = G + 'board/view/?id=a&no='
got = r.read(L + '1')
assert '_esno' not in got and '_uid' not in got and got['votes'] == 1234 and r.read(L + '1') == got and len(seen) == 1
assert '원문' in r.read(L + '403')['error'] and 'error' in r.read(L + '500')
r._dc_comments = lambda link, data: (cm, 150)
assert r.comments(L + '1') == {'cm': cm, 'total': 150} and seen.count(L + '1') == 1
assert '원문' in r.comments('https://www.inven.co.kr/board/webzine/2097/1')['error'] and '원문' in r.comments('https://evil.test/x')['error']
print('글 읽기 통과')

# ---- 다시 켜졌을 때(배포): 마지막으로 모은 때를 이어 가 곧바로 모두 다시 모으지 않음
ran = []
memes._collect = lambda source, func, *a: ran.append(source)
memes.prune = lambda today=None: ran.append('prune')
memes.YOUTUBE_API_KEY, memes.gemini.configured, memes.send_if_due, c.collect_extra, c.refill_counts = '', lambda: False, lambda: None, lambda: ran.append('extra'), lambda: None
for key in memes.DC_SOURCES:
    memes.set_meta(f"{memes.BACKFILL_META}:{key['key']}", 'x')
memes.set_meta(memes.BACKFILL_META, 'x'); memes.set_meta(f'{memes.BACKFILL_META}:{memes.OU_SOURCE}', 'x')
regular = [x['key'] for x in memes.DC_SOURCES if c.enabled(x['key'])] + ([memes.OU_SOURCE] if c.enabled(memes.OU_SOURCE) else [])
ago = lambda minutes: {'at': (datetime.now() - timedelta(minutes=minutes)).strftime('%Y-%m-%d %H:%M:%S'), 'added': 0, 'error': ''}


def restart(**seen):
    """켜진 직후 첫 바퀴에 한 일. 기다리는 시간은 세기만 함"""
    memes.set_meta(memes.STATUS_META, __import__('json').dumps(seen))
    memes._last_run.update({k: 0.0 for k in memes._last_run})
    ran.clear()
    waits = []

    def sleep(seconds):
        waits.append(seconds)
        if len(waits) == 2:
            raise KeyboardInterrupt
        assert not ran, '기다리기 전에 모음'
    memes.time = type('T', (), {'sleep': staticmethod(sleep), 'time': staticmethod(time.time)})
    try:
        memes._run()
    except KeyboardInterrupt:
        pass
    memes.time = time
    assert waits == [memes.START_WAIT_SECONDS, memes.LOOP_SECONDS], waits
    return list(ran)


memes.MEMES_FMKOREA = False
fresh = {k: ago(10) for k in regular}
assert restart(**fresh, gtrend=ago(100)) == ['prune']                                         # 10분 전에 모았음: 아무것도 다시 모으지 않음
assert restart(**fresh, gtrend=ago(200)) == [memes.TREND_SOURCE, 'prune']                     # 저마다 제때가 된 것만
assert set(regular) | {'extra'} <= set(restart(**{**fresh, regular[-1]: ago(45)}, gtrend=ago(1)))     # 모으다 만 곳이 있으면 다시
assert set(regular) <= set(restart()) and set(regular) <= set(restart(**{**fresh, regular[0]: {'at': '?'}}))   # 처음이거나 못 읽으면 모두
memes.MEMES_FMKOREA = True
assert restart(**fresh, fmkorea=ago(5), gtrend=ago(1)) == ['prune'] and memes.FM_SOURCE in restart(**fresh, gtrend=ago(1))
print('다시 켜져도 이어 모으기 통과')
