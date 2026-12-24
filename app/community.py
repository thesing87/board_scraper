"""커뮤니티 베스트 (/board/#popular의 '커뮤니티 베스트'·'유튜브'): 여러 사이트의 인기글 제목을 한 줄기로 모아 보여 줌.
모으는 일은 오늘의 밈(memes.py)의 반복 작업이 30분마다 함께 하고(collect_extra), 제목은 meme_titles 표를 같이 씀.

모으는 곳
- 처음부터 모으던 곳(BUILTIN): 디시 실베·싱갤 개념글·야갤 개념글·오유·유튜브. 관리 화면에서 끌 수 있음
- 더할 수 있는 곳(SITES): 처음엔 모두 꺼져 있음. 인기글 목록 한 쪽만 읽고, 밈 계산과 뜻 풀이(Gemini)에는 넣지 않음.
  사이트가 거절하면(403 등) 다시 두드리지 않고 저절로 끔. 관리자가 다시 켜야 읽음
- 관리자가 주소로 더한 디시 갤러리의 개념글(community_sources의 gallery가 있는 줄). 디시 robots.txt가 막은 갤러리는 거절.
  원하면 기록이 MEME_WAIT_DAYS일 쌓인 뒤 밈 계산에도 넣음

순서
- 사이트마다 추천 규모가 달라(실베는 수백, 오유는 십몇) 그곳의 평소 글(최근 7일 가운뎃값)에 견준 값으로 줄 세움
- 추천·댓글 수는 목록을 다시 읽을 때마다 새로 고침 (목록 첫 쪽에서 밀려난 글은 마지막으로 본 수)
"""
import re
import statistics
import threading
import time
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

import memes
from config import log_msg, short_err, MEMES
from storage import _db, _now, get_meta, set_meta

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'
KST = timezone(timedelta(hours=9))
# 처음부터 모으던 곳. tag: 글 앞에 붙는 짧은 이름, memes: 밈 계산에도 쓰는 곳
BUILTIN = [
    {'key': 'dcbest', 'name': '디시 실베', 'tag': '실베', 'memes': True, 'home': 'https://gall.dcinside.com/board/lists/?id=dcbest'},
    {'key': 'singlebungle', 'name': '싱갤 개념글', 'tag': '싱갤', 'memes': True,
     'home': 'https://gall.dcinside.com/mgallery/board/lists/?id=singlebungle1472&exception_mode=recommend'},
    {'key': 'baseball_best', 'name': '야갤 개념글', 'tag': '야갤', 'memes': False,
     'home': 'https://gall.dcinside.com/board/lists/?id=baseball_new13&exception_mode=recommend'},
    {'key': memes.OU_SOURCE, 'name': memes.OU_NAME, 'tag': '오유', 'memes': True, 'home': 'https://www.todayhumor.co.kr/board/list.php?table=humorbest'},
    {'key': memes.YT_SOURCE, 'name': '유튜브 인기', 'tag': '유튜브', 'memes': True, 'home': 'https://www.youtube.com/feed/trending'},
]
MEME_WAIT_DAYS = 7
MAX_GALLERIES = 10
MAX_NAME = 10
MIN_VOTES_CHOICES = (0, 30, 50)
# 디시 robots.txt가 막은 갤러리 (2026-12-25 확인. 더할 때 그 파일을 새로 읽고, 못 읽으면 이 목록으로)
DC_BLOCKED = {'47', 'baseball_new8', 'cat', 'd_fighter_new1', 'dog', 'ib_new', 'm_entertainer1', 'metakr', 'produce48', 'rezero',
              'salgoonews', 'singo', 'sportsseoul', 'stock_new', 'stock_new2'}
DC_PATHS = ('board', 'mgallery/board')
COUNTS_META = 'community_counts_v1'
REFILL_PAGES = 8
# '지금 뜨는' 순서에 넣는 글: 올라온 지 이만큼 안 된 글 (자정 직후에도 비지 않게 어제 글까지)
RISE_HOURS = 12

_collect_lock = threading.Lock()


class Blocked(Exception):
    """사이트가 거절함 (다시 두드리지 않음)"""


class SourceError(ValueError):
    """화면에 그대로 보일 거절 이유"""


# ==========================================
# 더할 수 있는 사이트의 목록 읽기 (제목·추천·댓글 수만)
# ==========================================
def _num(text):
    m = re.search(r'\d[\d,]*', str(text or ''))
    return int(m.group().replace(',', '')) if m else None


def _when(text, now=None):
    """목록의 시각 → (날짜, 올린 시각). 오늘 글은 'HH:MM', 지난 글은 'MM-DD'·'MM/DD'·'YY/MM/DD' (시각을 모르면 날짜만)"""
    now = now or datetime.now()
    text = (text or '').strip()
    m = re.match(r'(\d{1,2}):(\d{2})(?::\d{2})?$', text)
    if m:
        at = now.replace(hour=int(m.group(1)), minute=int(m.group(2)), second=0, microsecond=0)
        if at > now + timedelta(minutes=10):   # 자정을 막 넘긴 때의 어젯밤 글
            at -= timedelta(days=1)
        return at.strftime('%Y-%m-%d'), at.strftime('%Y-%m-%d %H:%M:%S')
    m = re.match(r'(?:(\d{2,4})[./-])?(\d{1,2})[./-](\d{1,2})$', text)
    if not m:
        return None
    try:
        year = int(m.group(1)) if m.group(1) else now.year
        d = date(year + 2000 if year < 100 else year, int(m.group(2)), int(m.group(3)))
        if d > now.date() + timedelta(days=1):   # 1월에 보는 12월 글
            d = d.replace(year=d.year - 1)
    except ValueError:
        return None
    return d.isoformat(), d.isoformat()


def _row(source, key, title, when, link, board='', author='', votes=None, comments=None):
    title = ' '.join((title or '').split())
    if not (title and when):
        return None
    return {'source': source, 'post_key': key, 'title': title, 'board': ' '.join(board.split()), 'author': author, 'link': link,
            'day': when[0], 'posted_at': when[1], 'votes': votes, 'comments': comments}


def ou_best_rows(html_text, now=None):
    return memes.ou_rows(html_text, 'ou_best', 'bestofbest')


def inven_rows(html_text, now=None):
    rows = []
    for a in BeautifulSoup(html_text, 'html.parser').select('a.subject-link'):
        tr, m = a.find_parent('tr'), re.search(r'/webzine/2097/(\d+)', a.get('href') or '')
        if not (tr and m):
            continue
        for tail in a.select('.category'):
            tail.decompose()
        cell = lambda q: tr.select_one(q).get_text(' ', strip=True) if tr.select_one(q) else ''
        rows.append(_row('inven', m.group(1), a.get_text(' '), _when(cell('td.date'), now), f'https://www.inven.co.kr/board/webzine/2097/{m.group(1)}',
                         author=cell('td.user'), votes=_num(cell('td.reco')), comments=_num(cell('.con-comment')) or 0))
    return [r for r in rows if r]


def ppomppu_rows(html_text, now=None):
    rows = []
    for tr in BeautifulSoup(html_text, 'html.parser').select('tr.baseList[data-bbs_no]'):
        bbs, no, titles = tr.get('data-bbs_id') or '', tr.get('data-bbs_no') or '', tr.select('a.baseList-title')
        # 광고 게시판은 뺌
        if not (re.fullmatch(r'\w+', bbs) and no.isdigit() and titles) or bbs in ('sponsor', 'ppomapp'):
            continue
        cells = [x.get_text(' ', strip=True) for x in tr.select('.board_date')]
        name, cm = tr.select_one('.baseList-numb'), tr.select_one('.list_comment2')
        who = tr.select_one('.list_name')
        rows.append(_row('ppomppu', f'{bbs}-{no}', titles[-1].get_text(' '), _when(cells[0] if cells else '', now),
                         f'https://www.ppomppu.co.kr/zboard/view.php?id={bbs}&no={no}', board=name.get_text(' ', strip=True) if name else '',
                         author=who.get_text(' ', strip=True) if who else '', votes=_num(cells[1]) if len(cells) > 1 else None,
                         comments=(_num(cm.get_text()) or 0) if cm else 0))
    return [r for r in rows if r]


def arca_rows(html_text, now=None):
    rows = []
    for v in BeautifulSoup(html_text, 'html.parser').select('div.vrow.hybrid'):
        a, t = v.select_one('a.hybrid-title'), v.select_one('time[datetime]')
        m = a and re.search(r'/b/live/(\d+)', a.get('href') or '')
        if not (m and t):
            continue
        cm, name = a.select_one('.comment-count'), v.select_one('.badges .badge')
        votes, who = v.select_one('.col-rate'), v.select_one('.user-info')
        comments = _num(cm.get_text()) if cm else 0
        for tail in a.select('.info, .media-icon'):
            tail.decompose()
        try:
            at = datetime.fromisoformat(t['datetime'].replace('Z', '+00:00')).astimezone(KST)
        except ValueError:
            continue
        rows.append(_row('arca', m.group(1), a.get_text(' '), (at.strftime('%Y-%m-%d'), at.strftime('%Y-%m-%d %H:%M:%S')),
                         f'https://arca.live/b/live/{m.group(1)}', board=name.get_text(' ', strip=True) if name else '',
                         author=who.get_text(' ', strip=True) if who else '', votes=_num(votes.get_text()) if votes else None, comments=comments or 0))
    return [r for r in rows if r]


def bobae_rows(html_text, now=None):
    rows = []
    for a in BeautifulSoup(html_text, 'html.parser').select('a.bsubject'):
        tr, m = a.find_parent('tr'), re.search(r'[?&]No=(\d+)', a.get('href') or '')
        if not (tr and m and 'code=best' in a['href']):
            continue
        cell = lambda q: tr.select_one(q).get_text(' ', strip=True) if tr.select_one(q) else ''
        rows.append(_row('bobae', m.group(1), a.get_text(' '), _when(cell('td.date'), now), f'https://www.bobaedream.co.kr/view?code=best&No={m.group(1)}',
                         board=(tr.select_one('td.category') or {}).get('title') or cell('td.category'), author=cell('.author'), votes=_num(cell('td.recomm')), comments=_num(cell('.totreply')) or 0))
    return [r for r in rows if r]


# note: 관리 화면의 설명. url은 목록 한 쪽, rows는 그 쪽을 읽는 함수
SITES = [
    {'key': 'ou_best', 'name': '오유 베스트오브베스트', 'tag': '오유', 'note': '추천 많은 글만 한 번 더 고른 곳',
     'url': 'https://www.todayhumor.co.kr/board/list.php?table=bestofbest', 'rows': ou_best_rows},
    {'key': 'inven', 'name': '인벤 오픈이슈', 'tag': '인벤', 'note': '게임·이슈 · 정치 글 섞임',
     'url': 'https://www.inven.co.kr/board/webzine/2097?my=chuchu', 'rows': inven_rows},
    {'key': 'bobae', 'name': '보배드림 베스트', 'tag': '보배', 'note': '자동차·유머 · 정치 글 많음',
     'url': 'https://www.bobaedream.co.kr/list?code=best', 'rows': bobae_rows},
    {'key': 'ppomppu', 'name': '뽐뿌 HOT', 'tag': '뽐뿌', 'note': '생활·쇼핑 · 본문은 원문에서만 · 확인할 때 한 번 거절했던 곳',
     'url': 'https://www.ppomppu.co.kr/hot.php', 'rows': ppomppu_rows},
    {'key': 'arca', 'name': '아카라이브 베스트', 'tag': '아카', 'note': '게임·애니 위주 · 확인할 때 한 번 거절했던 곳',
     'url': 'https://arca.live/b/live', 'rows': arca_rows},
]
SITE_KEYS = {s['key'] for s in SITES}


def fetch_page(url, referer=None):
    """사이트 쪽 하나. 거절(401·403·429·430)이면 Blocked"""
    headers = {'User-Agent': UA, 'Accept-Language': 'ko-KR,ko;q=0.9'}
    if referer:
        headers['Referer'] = referer
    host = urlparse(url).hostname
    for _ in range(3):   # 같은 사이트 안에서 넘기는 것만 따라감
        res = requests.get(url, headers=headers, timeout=(10, 25), allow_redirects=False)
        if res.status_code not in (301, 302, 303, 307, 308):
            break
        url = urljoin(url, res.headers.get('Location') or '')
        if urlparse(url).scheme not in ('http', 'https') or urlparse(url).hostname != host:
            raise Exception('다른 사이트로 넘기는 쪽')
    if res.status_code in (401, 403, 429, 430):
        raise Blocked(f'사이트가 거절했어요 (응답 {res.status_code})')
    if res.status_code != 200:
        raise Exception(f'응답 {res.status_code}')
    m = re.search(rb'charset=["\']?([\w-]+)', res.content[:4000])
    name = (m.group(1).decode() if m else res.encoding or 'utf-8').lower()
    if name in ('euc-kr', 'euckr', 'ks_c_5601-1987', 'ksc5601'):
        name = 'cp949'
    try:
        return res.content.decode(name, 'replace')
    except LookupError:
        return res.content.decode('utf-8', 'replace')


# ==========================================
# 모으는 곳 켜고 끄기
# ==========================================
def _settings():
    with _db() as conn:
        return {r['key']: dict(r) for r in conn.execute("SELECT * FROM community_sources ORDER BY created_at, key")}


def _enabled(key, settings):
    return bool(settings[key]['enabled']) if key in settings else key not in SITE_KEYS


def enabled(key):
    """처음부터 모으던 곳은 끄지 않았으면 켜짐, 더할 수 있는 곳은 켜야 켜짐. 표에 없는 밈 전용 목록(야갤 전체 글)은 늘 켜짐"""
    return _enabled(key, _settings())


def _gallery_source(row):
    """더한 갤러리 → memes.collect_dc가 읽는 목록 정보. 이름은 나중에 바꿀 수 있어 글(board)에는 말머리만 적어 둠"""
    return {'key': row['key'], 'name': row['name'], 'gallery': row['gallery'], 'path': row['path'], 'recommend': True, 'board': '',
            'backfill': False, 'max_pages': 1, 'min_votes': row['min_votes'], 'in_memes': bool(row['in_memes']), 'since': row['created_at'][:10]}


def galleries(settings=None):
    """켜 둔 갤러리"""
    rows = (_settings() if settings is None else settings).values()
    return [_gallery_source(r) for r in rows if r['gallery'] and r['enabled']]


def meme_galleries():
    """밈 계산에도 넣기로 한 갤러리"""
    return [g for g in galleries() if g['in_memes']]


def _put(key, **values):
    with _db() as conn, conn:
        conn.execute("INSERT OR IGNORE INTO community_sources(key, enabled, created_at) VALUES(?, ?, ?)", (key, 0 if key in SITE_KEYS else 1, _now()))
        for name, value in values.items():
            conn.execute(f"UPDATE community_sources SET {name} = ? WHERE key = ?", (value, key))


def set_enabled(key, on, blocked=''):
    if key not in SITE_KEYS and key not in {b['key'] for b in BUILTIN} and not (_settings().get(key) or {}).get('gallery'):
        raise SourceError('없는 곳이에요.')
    _put(key, enabled=1 if on else 0, blocked=blocked)
    if on and MEMES:
        threading.Thread(target=collect_one, args=(key,), daemon=True).start()   # 켜자마자 한 번


def list_sources():
    """관리 화면의 '모으는 곳'"""
    settings, status = _settings(), memes.status()

    def line(key, name, group, every=30, **more):
        st = status.get(key) or {}
        return {'key': key, 'name': name, 'group': group, 'enabled': _enabled(key, settings), 'every': every, 'at': st.get('at') or '',
                'error': st.get('error') or '', 'blocked': (settings.get(key) or {}).get('blocked') or '', **more}
    out = [line(b['key'], b['name'], 'now', 180 if b['key'] == memes.YT_SOURCE else 30, memes=b['memes'], home=b['home']) for b in BUILTIN]
    out += [line(r['key'], r['name'], 'gallery', gallery=r['gallery'], min_votes=r['min_votes'], in_memes=bool(r['in_memes']),
                 since=r['created_at'][:10], home=memes.dc_list_url(_gallery_source(r))) for r in settings.values() if r['gallery']]
    out += [line(s['key'], s['name'], 'more', note=s['note'], home=s['url']) for s in SITES]
    return {'sources': out, 'collecting': bool(MEMES), 'today': date.today().isoformat(), 'max_galleries': MAX_GALLERIES, 'wait_days': MEME_WAIT_DAYS}


# ==========================================
# 디시 갤러리 더하기
# ==========================================
GALLERY_RE = re.compile(r'(?:gall|m|www)\.dcinside\.com/(mgallery/|mini/|m/)?(?:board/)?(?:(?:lists|view)/?\?(?:[^#\s]*&)?id=)?([A-Za-z0-9_]+)')


def parse_gallery(text):
    """갤러리 주소 → (경로 후보들, 갤러리 id). 휴대폰 주소는 마이너인지 알 수 없어 둘 다"""
    m = GALLERY_RE.search((text or '').strip())
    if not m or m.group(2) in ('board', 'mgallery', 'mini', 'lists', 'view', 'm'):
        raise SourceError('디시 갤러리 주소를 붙여 넣어 주세요. 예: https://gall.dcinside.com/board/lists/?id=food')
    kind, gid = m.group(1) or '', m.group(2)
    if kind == 'mini/' or '/mini/' in text:
        raise SourceError('미니 갤러리는 아직 모을 수 없어요. 일반·마이너 갤러리 주소를 넣어 주세요.')
    if '//m.' in text or text.strip().startswith('m.'):
        return DC_PATHS, gid
    return (DC_PATHS[1] if kind == 'mgallery/' else DC_PATHS[0],), gid


def blocked_ids(robots_text):
    """robots.txt에서 모든 수집기에게 막은 갤러리 id"""
    agents, last, out = [], '', set()
    for raw in robots_text.splitlines():
        name, _, value = raw.split('#')[0].strip().partition(':')
        name, value = name.strip().lower(), value.strip()
        if name == 'user-agent':
            agents = agents + [value] if last == name else [value]
        elif name == 'disallow' and '*' in agents:
            m = re.search(r'/lists/\?id=([A-Za-z0-9_]+)', value)
            if m:
                out.add(m.group(1))
        last = name or last
    return out


def _dc_blocked():
    try:
        return DC_BLOCKED | blocked_ids(fetch_page('https://gall.dcinside.com/robots.txt'))
    except Exception as e:
        log_msg(f"[커뮤니티 베스트] 디시 robots.txt를 읽지 못해 적어 둔 목록으로 확인: {short_err(e)}", "WARN")
        return DC_BLOCKED


def _known_gallery(gid):
    if gid in {s['gallery'] for s in memes.DC_SOURCES}:
        raise SourceError('이미 모으고 있는 갤러리예요.')
    rows = [r for r in _settings().values() if r['gallery']]
    if gid in {r['gallery'] for r in rows}:
        raise SourceError('이미 더한 갤러리예요.')
    if len(rows) >= MAX_GALLERIES:
        raise SourceError(f'갤러리는 {MAX_GALLERIES}곳까지 더할 수 있어요. 안 보는 곳을 빼고 더해 주세요.')


def check_gallery(text):
    """더하기 전에 보여 줄 것: {gallery, path, name, per_day(추천 기준별 하루 개수), posts(추천+댓글 많은 셋)}"""
    paths, gid = parse_gallery(text)
    _known_gallery(gid)
    if gid in _dc_blocked():
        raise SourceError('디시가 수집을 막아 둔 갤러리라 모을 수 없어요.')
    import dcinside
    client = dcinside.create_client()
    try:
        for path in paths:
            source = {'key': 'dc_' + gid, 'name': gid, 'gallery': gid, 'path': path, 'recommend': True, 'board': ''}
            res = dcinside._open(client, memes.dc_list_url(source))
            soup = BeautifulSoup(res.text, 'html.parser')
            if soup.select_one('table.gall_list'):
                break
        else:
            raise SourceError('갤러리를 찾지 못했어요. 주소를 확인해 주세요.')
    finally:
        client.close()
    rows = memes.dc_rows(dcinside._parse_list_rows(soup, gid), source)
    if not rows:
        raise SourceError('최근 개념글이 없는 갤러리예요.')
    name = re.sub(r'\s*(?:마이너\s*|미니\s*)?갤러리$', '', dcinside.gallery_title(dcinside._page_title(soup))).strip() or gid
    first = min(r['posted_at'] for r in rows)
    span = max((datetime.now() - datetime.strptime(first[:16], '%Y-%m-%d %H:%M')).total_seconds() / 86400, 0.5)
    per_day = {str(n): round(sum((r['votes'] or 0) >= n for r in rows) / span, 1) for n in MIN_VOTES_CHOICES}
    top = sorted(rows, key=lambda r: -(r['votes'] or 0) - (r['comments'] or 0))[:3]
    return {'gallery': gid, 'path': path, 'name': name[:MAX_NAME], 'full_name': name, 'per_day': per_day,
            'posts': [{'title': r['title'], 'votes': r['votes'], 'comments': r['comments']} for r in top]}


def _name(value):
    name = ' '.join(str(value or '').split())
    if not name or len(name) > MAX_NAME:
        raise SourceError(f'이름은 {MAX_NAME}자까지 넣어 주세요.')
    return name


def _min_votes(value):
    if value not in MIN_VOTES_CHOICES:
        raise SourceError('추천 기준을 골라 주세요.')
    return value


def add_gallery(gid, path, name, min_votes=0, in_memes=False):
    if not re.fullmatch(r'[A-Za-z0-9_]{1,60}', str(gid or '')) or path not in DC_PATHS:
        raise SourceError('갤러리 주소를 먼저 확인해 주세요.')
    _known_gallery(gid)
    if gid in _dc_blocked():
        raise SourceError('디시가 수집을 막아 둔 갤러리라 모을 수 없어요.')
    key = 'dc_' + gid
    _put(key, enabled=1, name=_name(name), gallery=gid, path=path, min_votes=_min_votes(min_votes), in_memes=1 if in_memes else 0, created_at=_now())
    if MEMES:
        threading.Thread(target=collect_one, args=(key,), daemon=True).start()
    return key


def update_gallery(key, name=None, min_votes=None, in_memes=None):
    if not (_settings().get(key) or {}).get('gallery'):
        raise SourceError('없는 갤러리예요.')
    values = {}
    if name is not None:
        values['name'] = _name(name)
    if min_votes is not None:
        values['min_votes'] = _min_votes(min_votes)
    if in_memes is not None:
        values['in_memes'] = 1 if in_memes else 0
    _put(key, **values)


def remove_gallery(key):
    """더한 갤러리를 빼고 그곳에서 모은 제목도 지움 (회원이 보관한 글은 남음)"""
    if not (_settings().get(key) or {}).get('gallery'):
        raise SourceError('없는 갤러리예요.')
    with _db() as conn, conn:
        conn.execute("DELETE FROM community_sources WHERE key = ?", (key,))
        conn.execute("DELETE FROM meme_titles WHERE source = ?", (key,))


# ==========================================
# 모으기 (memes.run_once가 30분마다 부름)
# ==========================================
def collect_site(site):
    """목록 한 쪽을 읽어 어제·오늘 글만 저장"""
    rows = site['rows'](fetch_page(site['url']))
    if not rows:
        raise Exception('목록에서 글을 읽지 못함')
    since = (date.today() - timedelta(days=1)).isoformat()
    return memes._save([r for r in rows if r['day'] >= since])


def collect_one(key):
    """한 곳만 모음. 거절당하면 저절로 끄고 이유를 남김"""
    with _collect_lock:
        site = next((s for s in SITES if s['key'] == key), None)
        if site:
            try:
                memes._collect(key, collect_site, site)
            except Blocked as e:
                _put(key, enabled=0, blocked=str(e))
                memes._set_status(**{key: {'at': _now(), 'added': 0, 'error': str(e)}})
                log_msg(f"[커뮤니티 베스트] {site['name']} 끔: {e}", "WARN")
            return
        source = next((g for g in galleries() if g['key'] == key), None) or next((s for s in memes.DC_SOURCES if s['key'] == key), None)
        if source:
            memes._collect(key, memes.collect_dc, source)
        elif key == memes.OU_SOURCE:
            memes._collect(key, memes.collect_todayhumor)


def collect_extra():
    """켜 둔 갤러리와 사이트"""
    settings = _settings()
    for key in [g['key'] for g in galleries(settings)] + [s['key'] for s in SITES if _enabled(s['key'], settings)]:
        collect_one(key)


def refill_counts():
    """추천·댓글 수를 저장하기 시작한 뒤 처음 한 번: 어제·오늘 글이 남아 있는 쪽까지 다시 읽어 수를 채움"""
    if get_meta(COUNTS_META):
        return
    set_meta(COUNTS_META, _now())
    import dcinside
    since = (date.today() - timedelta(days=1)).isoformat()
    for source in memes.DC_SOURCES:
        if source['key'] == memes.BASEBALL_SOURCE or not enabled(source['key']):
            continue
        client = dcinside.create_client()
        try:
            for page in range(1, REFILL_PAGES + 1):
                rows = memes._dc_page(client, source, page)
                memes._save([r for r in rows if r['day'] >= since])
                if not rows or max(r['day'] for r in rows) < since:
                    break
        except Exception as e:
            log_msg(f"[커뮤니티 베스트] {source['name']} 추천 수 채우기 실패: {short_err(e)}", "WARN")
        finally:
            client.close()


# ==========================================
# 한 줄기로 모은 목록
# ==========================================
def _typical(keys):
    """곳마다 평소 글의 추천+댓글 (최근 7일 가운뎃값)"""
    since = (date.today() - timedelta(days=7)).isoformat()
    found = {}
    with _db() as conn:
        for r in conn.execute(f"SELECT source, COALESCE(votes, 0) + COALESCE(comments, 0) AS n FROM meme_titles "
                              f"WHERE day >= ? AND votes IS NOT NULL AND source IN ({','.join('?' * len(keys))})", (since, *keys)):
            found.setdefault(r['source'], []).append(r['n'])
    return {k: statistics.median(v) for k, v in found.items()}


def _display_sources(settings):
    out = [{'key': b['key'], 'name': b['name'], 'tag': b['tag'], 'home': b['home']} for b in BUILTIN
           if b['key'] != memes.YT_SOURCE and _enabled(b['key'], settings)]
    out += [{'key': g['key'], 'name': g['name'], 'tag': g['name'], 'home': memes.dc_list_url(g), 'min_votes': g['min_votes']} for g in galleries(settings)]
    out += [{'key': s['key'], 'name': s['name'], 'tag': s['tag'], 'home': s['url'], 'boards': True} for s in SITES if _enabled(s['key'], settings)]
    return out


def _labels(row, source):
    """(제목, 앞에 붙는 이름, 그 옆 게시판 이름). 실베는 원래 갤러리 이름을 앞에"""
    board = row['board'] or ''
    if source['key'] == memes.DC_SOURCE:
        return row['title'], board or source['tag'], ''
    if source.get('boards'):
        return row['title'], source['tag'], '' if board in ('', source['tag']) else board
    # 갤러리 글의 제목 앞 [말머리]는 모을 때 떼어 둔 것이라 되돌림
    default = {memes.OU_SOURCE: '오유', 'baseball_best': '야갤'}.get(source['key'], source['tag'])
    return (f"[{board}] {row['title']}" if board and board != default else row['title']), source['tag'], ''


def _score(row, typical, now):
    """(인기, 지금 뜨는). 수를 모르는 글은 0, 올린 시각을 모르거나 오래된 글은 뜨는 쪽 0"""
    if row['votes'] is None and row['comments'] is None:
        return 0.0, 0.0
    pop = ((row['votes'] or 0) + (row['comments'] or 0)) / (typical.get(row['source'], 0) + 20)
    try:
        hours = max((now - datetime.strptime(row['posted_at'][:19], '%Y-%m-%d %H:%M:%S')).total_seconds() / 3600, 0)
    except ValueError:
        return pop, 0.0
    return pop, pop / (hours + 2) ** 1.1 if hours <= RISE_HOURS else 0.0


def _posts(day, sources, now):
    today = date.today().isoformat()
    with_prev = day == today
    by_key = {s['key']: s for s in sources}
    if not by_key:
        return []
    prev = (date.fromisoformat(day) - timedelta(days=1)).isoformat()
    typical = _typical(list(by_key))
    merged = {}
    for r in memes._load(prev if with_prev else day, day):
        source = by_key.get(r['source'])
        if not source or (source.get('min_votes') and (r['votes'] or 0) < source['min_votes']):
            continue
        old = r['day'] != day
        pop, rise = _score(r, typical, now)
        if old and not rise:
            continue
        title, tag, sub = _labels(r, source)
        flat = ''.join(r['title'].lower().split())
        # 같은 글이 실베와 갤러리에 함께 있으면 하나로. 아주 짧은 제목은 다른 글일 수 있어 같은 곳에서만
        key = flat if len(flat) >= 5 else f"{flat}|{r['source']}"
        n = (r['votes'] or 0) + (r['comments'] or 0)
        got = merged.get(key)
        if got:
            got['src'] = sorted({*got['src'], r['source']})
            if got['_old'] < old or got['_old'] == old and got['_n'] >= n:   # 오늘 글을 앞세우고, 그다음은 반응이 많은 쪽
                continue
        post = {'title': title, 'tag': tag, 'sub': sub, 'link': r['link'], 'time': (r['posted_at'] or '')[11:16], 'at': r['posted_at'],
                'votes': r['votes'], 'comments': r['comments'], 'pop': round(pop, 4), 'rise': round(rise, 4), 'prev': old,
                'src': got['src'] if got else [r['source']], '_old': old, '_n': n}
        merged[key] = post
    out = sorted(merged.values(), key=lambda p: (-p['pop'], p['at'] or ''))
    for p in out:
        del p['_old'], p['_n']
    return out


# 유튜브: 가로 영상과 세로(쇼츠)를 나눠서
YT_CARDS = [
    {'key': memes.YT_SOURCE, 'name': '유튜브 인기 동영상', 'shorts': False, 'home': 'https://www.youtube.com/feed/trending'},
    {'key': 'youtube_shorts', 'name': '유튜브 쇼츠', 'shorts': True, 'home': 'https://www.youtube.com/shorts'},
]


def _yt_cards(day):
    rows = [r for r in memes._load(day, day) if r['source'] == memes.YT_SOURCE]
    cards = []
    for c in YT_CARDS:
        seen, posts = set(), []
        for r in rows:
            key = ' '.join(r['title'].split())
            if (r['board'] == memes.YT_SHORTS_BOARD) != c['shorts'] or key in seen:
                continue
            seen.add(key)
            posts.append({'title': r['title'], 'board': '' if memes.YT_CHANNEL_ID_RE.match(r['author'] or '') else r['author'] or '',
                          'link': r['link'], 'time': (r['posted_at'] or '')[11:16],   # 처음 인기 목록에서 본 시각
                          'category': memes.YT_CATEGORY_NAMES.get(r.get('category') or '', '기타')})
        cards.append({'key': c['key'], 'name': c['name'], 'home': c['home'], 'count': len(posts), 'posts': posts})
    return cards


def best(day=None, user_id=None, now=None):
    """그날의 글을 한 줄기로 (인기 많은 순. 지금 뜨는·최신순은 화면이 같은 자료로 다시 줄 세움) + 유튜브 카드.
    오늘이면 '지금 뜨는'에만 쓸 어젯밤 글(prev)도 함께"""
    today = date.today().isoformat()
    day = day if day and day <= today else today
    settings = _settings()
    sources = _display_sources(settings)
    posts = _posts(day, sources, now or datetime.now())
    marks = _marks(user_id, [p['link'] for p in posts])
    for p in posts:
        m = marks.get(p['link'])
        p['read'], p['saved'] = bool(m and m['read_at']), bool(m and m['saved_at'])
    status = memes.status()
    return {'day': day, 'today': today, 'oldest': memes.oldest_day(), 'posts': posts, 'counted': any(p['votes'] is not None for p in posts),
            'sources': [{k: s[k] for k in ('key', 'name', 'tag', 'home')} for s in sources], 'saved_count': saved_count(user_id),
            'checked_at': max([(status.get(s['key']) or {}).get('at') or '' for s in sources] or ['']),
            'cards': _yt_cards(day) if _enabled(memes.YT_SOURCE, settings) else []}


# ==========================================
# 회원마다 읽은 글·보관한 글
# ==========================================
def _marks(user_id, links):
    if not user_id or not links:
        return {}
    out = {}
    with _db() as conn:
        for i in range(0, len(links), 500):
            part = links[i:i + 500]
            out.update({r['link']: r for r in conn.execute(
                f"SELECT link, read_at, saved_at FROM community_marks WHERE user_id = ? AND link IN ({','.join('?' * len(part))})", (user_id, *part))})
    return out


def saved_count(user_id):
    if not user_id:
        return 0
    with _db() as conn:
        return conn.execute("SELECT COUNT(*) FROM community_marks WHERE user_id = ? AND saved_at IS NOT NULL", (user_id,)).fetchone()[0]


def _mark(user_id, link, column, value):
    """모은 글(또는 이미 표시한 글)만 표시. 했으면 True"""
    if not user_id or not isinstance(link, str) or not link:
        return False
    with _db() as conn, conn:
        if not conn.execute("SELECT 1 FROM community_marks WHERE user_id = ? AND link = ?", (user_id, link)).fetchone():
            r = conn.execute("SELECT source, title, board, posted_at FROM meme_titles WHERE link = ? LIMIT 1", (link,)).fetchone()
            if not r:
                return False
            source = next((s for s in _display_sources(_settings()) if s['key'] == r['source']), {'key': r['source'], 'tag': r['board'] or ''})
            title, tag, sub = _labels(r, source)
            conn.execute("INSERT INTO community_marks(user_id, link, title, tag, posted_at) VALUES(?, ?, ?, ?, ?)",
                         (user_id, link, title, ' · '.join(x for x in (tag, sub) if x), r['posted_at']))
        conn.execute(f"UPDATE community_marks SET {column} = ? WHERE user_id = ? AND link = ?", (value, user_id, link))
    return True


def mark_read(user_id, link):
    return _mark(user_id, link, 'read_at', _now())


def set_saved(user_id, link, on):
    return _mark(user_id, link, 'saved_at', _now() if on else None)


def saved(user_id):
    """보관한 글, 최근에 보관한 것부터"""
    if not user_id:
        return []
    with _db() as conn:
        rows = conn.execute("""
            SELECT m.link, m.title, m.tag, m.posted_at, m.read_at,
                   (SELECT votes FROM meme_titles t WHERE t.link = m.link LIMIT 1) AS votes,
                   (SELECT comments FROM meme_titles t WHERE t.link = m.link LIMIT 1) AS comments
            FROM community_marks m WHERE m.user_id = ? AND m.saved_at IS NOT NULL ORDER BY m.saved_at DESC
        """, (user_id,)).fetchall()
    return [{'title': r['title'], 'tag': r['tag'], 'sub': '', 'link': r['link'], 'time': (r['posted_at'] or '')[11:16], 'day': (r['posted_at'] or '')[:10],
             'votes': r['votes'], 'comments': r['comments'], 'read': bool(r['read_at']), 'saved': True, 'src': []} for r in rows]


def prune_marks(today=None):
    """보관하지 않은 글의 읽음 표시는 제목과 함께 지움"""
    cut = ((today or date.today()) - timedelta(days=memes.KEEP_DAYS)).isoformat()
    with _db() as conn, conn:
        return conn.execute("DELETE FROM community_marks WHERE saved_at IS NULL AND read_at < ?", (cut,)).rowcount
