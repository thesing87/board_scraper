"""오늘의 밈: 커뮤니티 인기글 제목에서 '평소보다 갑자기 많이 나온 말'을 찾아 /memes/ 화면과 텔레그램 하루 요약으로 보여 줌.
대시보드 웹서버 안에서 따로 도는 작업 (web_server.run_api_server). MEMES=0이면 모으지도 보내지도 않음.

모으는 곳
- 디시 실시간 베스트(dcbest)·싱글벙글 지구촌 개념글(singlebungle): 30분마다 1쪽부터, 이미 모은 글이 나오는 쪽까지.
  처음 한 번은 지난 14일치를 거슬러 모음. 같은 날 같은 제목(실베에 다시 올라온 싱갤 글 등)은 한 번만 셈
- 구글 트렌드 한국 급상승 검색어(RSS): 3시간마다. 순위 계산에는 넣지 않고 '구글 트렌드에도 뜸' 표시에만 씀
- 에펨코리아 포텐 터짐 (MEMES_FMKOREA, 운영자 허락 범위: 목록의 제목만): 디시와 함께 30분마다 1쪽부터 최대 FM_MAX_PAGES쪽.
  핫딜·정치 표시 글은 뺌. 하루 450개 안팎. 지난 글은 거슬러 모으지 않고, 기록이 FM_MIN_DAYS일 넘으면 계산에 넣음 (그전엔 글 목록에 보여 주기만)
- 관리자가 인기글 화면에서 더한 디시 갤러리 (community.py, '밈 계산에도 넣기'를 켠 곳만): 더한 지 7일이 지나면 계산에 넣음
- 유튜브 한국 인기 동영상(YouTube Data API, YOUTUBE_API_KEY가 있을 때): 3시간마다 200개까지. 처음 인기 목록에 오른 날에 한 번만 셈.
  지난 기록을 받아 올 수 없어 기록이 BASELINE_DAYS일 쌓이기 전에는 세지 않고, 디시에서 뜬 말에 그 영상을 같이 보여 주기만 함

고르는 방법 (AI 없이 통계만)
1. 제목을 어절로 쪼개고(조사는 떼어 낸 꼴이 따로 쓰인 적 있을 때만 뗌) 1~3어절 묶음을 만듦. 한 제목 안의 같은 말은 한 번
2. 그날 그 말이 들어간 제목 비율 ÷ 지난 14일 비율 = 배수. 제목 수가 날마다 달라 횟수 대신 비율로 견줌
3. 그날 MIN_COUNT번 넘게, MIN_RATIO배 넘게 늘었고, 한 사람이 절반 넘게 쓴 게 아니면 '급상승'
4. 긴 묶음이 짧은 말을 거의 다 품으면 긴 쪽만 ('쿼카 웃음' ⊃ '쿼카')

뜻 풀이 (GEMINI_API_KEY가 있을 때, gemini.py)
- 3시간마다와 밤 요약 직전에, 아직 풀이가 없는(또는 NOTE_KEEP_DAYS 지난) 급상승 말을 모아 한 번에 물음
- 말과 그 말이 들어간 오늘 제목 몇 개만 보냄. 밈/화제(뉴스·사건)/기타 구분, 뜻·유래 한 줄, 짐작인지
- 화제로 갈린 말은 순위에서 빼고 '오늘의 화제'로 따로 보여 줌. 실패하면 풀이 없이 통계만
"""
import html
import json
import math
import re
import threading
import time
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from email.utils import parsedate_to_datetime

import requests
from bs4 import BeautifulSoup

import gemini
from config import log_msg, short_err, DDNS_URL, MEMES, MEMES_FMKOREA, MEME_DIGEST_HOUR, YOUTUBE_API_KEY
from notifier import _configured, _html_base, _send_html
from storage import _db, _now, get_meta, set_meta

# ---- 모으기
# 디시 목록: key는 meme_titles.source, path는 목록 주소, view는 글 주소, board는 제목에 [약칭]이 없을 때 붙일 이름
# backfill=False면 처음에 지난 글을 거슬러 모으지 않고 LATE_SOURCES처럼 기록이 쌓인 뒤 계산에 넣음
DC_SOURCES = [
    {'key': 'dcbest', 'name': '디시 실베', 'gallery': 'dcbest', 'path': 'board', 'recommend': False, 'board': ''},
    {'key': 'singlebungle', 'name': '싱갤 개념글', 'gallery': 'singlebungle1472', 'path': 'mgallery/board', 'recommend': True, 'board': '싱갤'},
    # 국내야구 갤러리 전체 글 (개념글은 비시즌에 하루 몇 개뿐). 하루 2,000개 안팎이라 지난 글은 거슬러 모으지 않음
    {'key': 'baseball', 'name': '야갤', 'gallery': 'baseball_new13', 'path': 'board', 'recommend': False, 'board': '야갤', 'backfill': False},
    # display=True: 밈 계산에는 넣지 않고 인기글의 '커뮤니티 베스트'에 보여 주기만 (야갤은 전체 글을 이미 세고 있어 개념글까지 세면 두 번)
    {'key': 'baseball_best', 'name': '야갤 개념글', 'gallery': 'baseball_new13', 'path': 'board', 'recommend': True, 'board': '야갤', 'display': True},
]
DC_KEYS = [x['key'] for x in DC_SOURCES]
DISPLAY_KEYS = {x['key'] for x in DC_SOURCES if x.get('display')}
MEME_DC_SOURCES = [x for x in DC_SOURCES if not x.get('display')]
BASEBALL_SOURCE = 'baseball'
BASEBALL_MIN_DAYS = 7
DC_SOURCE = 'dcbest'
TREND_SOURCE = 'gtrend'
TREND_URL = 'https://trends.google.com/trending/rss?geo=KR'
YT_SOURCE = 'youtube'
YT_NAME = '유튜브'
YT_URL = 'https://www.googleapis.com/youtube/v3/videos'
# 인기 동영상 목록은 한 쪽 50개, 4쪽(200개)까지. 한 쪽에 1단위라 하루 무료 한도(10,000)에 견주면 아주 적음
YT_PAGES = 4
YT_EVERY_SECONDS = 3 * 60 * 60
# 받는 인기 목록: 전체(None)·엔터테인먼트·코미디·자동차·과학기술·노하우/스타일·스포츠·인물/블로그·동물 (뉴스/정치는 뺌).
# 전체 목록은 대부분 게임이라 분류 목록으로 채움. 분류 목록에도 다른 분류 영상이 섞여 있어, 화면 필터는 영상 자체의 분류로
YT_CHARTS = [None, '24', '23', '2', '28', '26', '17', '22', '15']
# 유튜브 분류 번호 → 이름 (커뮤니티 베스트 필터)
YT_CATEGORY_NAMES = {'1': '영화·애니', '2': '자동차', '10': '음악', '15': '동물', '17': '스포츠', '19': '여행', '20': '게임',
                     '22': '인물·블로그', '23': '코미디', '24': '엔터', '25': '뉴스·정치', '26': '노하우·스타일', '27': '교육',
                     '28': '과학기술', '29': '비영리'}
YT_CATEGORY_META = 'meme_youtube_category_v1'
# 빼는 영상: 게임 분류, 노래 제목만 있는 음악 자동 채널('… - Topic')
YT_SKIP_CATEGORIES = {'20'}
YT_CLEANUP_META = 'meme_youtube_cleanup_v1'
YT_CHANNEL_META = 'meme_youtube_channel_v1'
YT_SHAPE_META = 'meme_youtube_shorts_v1'
# 세로 영상(플레이어 높이 > 폭)은 길이와 상관없이 쇼츠: board로 구분 (밈 계산은 함께 셈)
YT_SHORTS_BOARD = '쇼츠'
# 예전에 author로 저장한 채널 번호 (채널 이름으로 바꿈)
YT_CHANNEL_ID_RE = re.compile(r'^UC[\w-]{20,}$')
OU_SOURCE = 'todayhumor'
OU_NAME = '오유 유머베스트'
OU_URL = 'https://www.todayhumor.co.kr/board/list.php'
# 한 쪽 30개(하루 30개 안팎). 처음엔 지난 BACKFILL_DAYS일치(보통 15쪽 안팎)를 거슬러 모음, 쪽 사이 쉬는 시간
OU_MAX_PAGES = 3
OU_BACKFILL_MAX_PAGES = 30
OU_PAGE_WAIT_SECONDS = 2.0
FM_SOURCE = 'fmkorea'
FM_NAME = '에펨 포텐'
FM_URL = 'https://www.fmkorea.com/index.php'
# 한 쪽 20개(약 1시간치). 30분마다 보통 1쪽이면 충분, 넘쳐도 이만큼까지만, 쪽 사이 쉬는 시간
FM_MAX_PAGES = 3
FM_PAGE_WAIT_SECONDS = 2.0
# 뒤늦게 넣은 곳: 기록이 이만큼 쌓여야 계산에 넣음 (그 전엔 디시에서 뜬 말 글 목록에 보여 주기만)
# 계산에 넣으면 비교 기준도 그곳 기록이 있는 날만 씀
FM_MIN_DAYS = 7
LATE_SOURCES = {BASEBALL_SOURCE: BASEBALL_MIN_DAYS, FM_SOURCE: FM_MIN_DAYS, YT_SOURCE: 14}   # 유튜브는 지난 기록을 못 받아 비교 기준(BASELINE_DAYS)만큼 쌓일 때까지
SOURCE_SHORT = {BASEBALL_SOURCE: '야갤', FM_SOURCE: '에펨', YT_SOURCE: '유튜브'}
# 처음부터 세는 곳: 디시(거슬러 모으지 않는 야갤 등은 LATE_SOURCES) + 오유
COUNTED_SOURCES = (set(DC_KEYS) | {OU_SOURCE}) - set(LATE_SOURCES) - DISPLAY_KEYS
DC_EVERY_SECONDS = 30 * 60
TREND_EVERY_SECONDS = 3 * 60 * 60
EXPLAIN_EVERY_SECONDS = 3 * 60 * 60
LOOP_SECONDS = 60
START_WAIT_SECONDS = 120   # 켜진 직후에는 다른 작업과 컨테이너가 함께 켜지며 디스크가 가장 바빠, 조금 뒤에 시작
# 평소에 한 번에 넘겨 보는 최대 쪽 수 (한 쪽 50개, 실베는 하루 300개 안팎)
DC_MAX_PAGES = 5
# 처음 한 번 거슬러 모으는 날 수와 최대 쪽 수
BACKFILL_DAYS = 14
BACKFILL_MAX_PAGES = 120
# 실베는 처음 배포 때 이 이름으로 남김 (다른 곳은 뒤에 ':key')
BACKFILL_META = 'meme_backfilled'
STARTED_META = 'meme_started_day'
DIGEST_META = 'meme_digest_date'
STATUS_META = 'meme_status'
# 이보다 오래된 제목은 지움
KEEP_DAYS = 60

# ---- 고르기
BASELINE_DAYS = 14
# 2026-12-14 5회·4배에서 낮춤 (흔한 말이 같이 들어오는 것은 Gemini가 '기타'로 갈라 순위에서 뺌)
MIN_COUNT = 4
MIN_RATIO = 3.0
# 지난 14일 하루 평균이 이보다 적으면 이만큼 나온 것으로 봄 (드문 말이 4~5번 나왔다고 수십 배로 튀지 않게)
FLOOR_PER_DAY = 1.0
# 식는 중으로 보일 최고 횟수 (몇 번 안 나온 말은 식는다고 할 것도 없음)
COOL_MIN_PEAK = 6
# 제목이 이보다 적은 날은 비교 기준에서 뺌 (수집이 멈췄던 날)
MIN_DAY_TITLES = 30
# 지난 14일 동안 이보다 적게 나왔으면 '새로 등장'
NEW_BELOW = 3
# 긴 묶음이 짧은 말 횟수의 이만큼 넘게 품으면 긴 쪽만
COVER_RATE = 0.8
# 식는 중: 지난 7일 최고 비율의 이만큼 아래로 처음 떨어진 날 한 번
COOL_LOOKBACK = 7
COOL_RATE = 0.3
TOP_ON_PAGE = 10
# 화제·기타로 빠지는 말이 있어 순위 후보는 넉넉히 계산해 두고 밈만 TOP_ON_PAGE개 보여 줌
CANDIDATES = 20
TOP_IN_DIGEST = 5
POSTS_PER_TERM = 60
NEAR_MISS_SHOW_DAYS = 14
NEAR_MISS_MAX = 8
# 텔레그램 메시지 한도(4096자) 안에서 넉넉히
MAX_LENGTH = 3800

# ---- 뜻 풀이
# 한 번에 물어보는 말 수, 말마다 보내는 제목 수
EXPLAIN_MAX_TERMS = 20
EXPLAIN_TITLES = 8
# 풀이를 이만큼 지나면 다시 물음 (뜻이 바뀌거나 새 일로 다시 뜰 수 있어서)
NOTE_KEEP_DAYS = 7
ISSUES_IN_DIGEST = 4
NOTE_KINDS = ('meme', 'issue', 'other')
NOTE_SCHEMA = {
    'type': 'ARRAY',
    'items': {
        'type': 'OBJECT',
        'properties': {
            'term': {'type': 'STRING'},
            'kind': {'type': 'STRING', 'enum': list(NOTE_KINDS)},
            'meaning': {'type': 'STRING'},
            'origin': {'type': 'STRING'},
            'sure': {'type': 'BOOLEAN'},
        },
        'required': ['term', 'kind', 'meaning', 'origin', 'sure'],
        'propertyOrdering': ['term', 'kind', 'meaning', 'origin', 'sure'],
    },
}
NOTE_PROMPT = """너는 한국 인터넷 커뮤니티의 유행어를 짧게 풀어 주는 도우미야.
아래는 오늘 디시인사이드·오늘의유머·에펨코리아 인기글과 유튜브 인기 동영상 제목에서 평소보다 갑자기 많이 나온 말과, 그 말이 들어간 실제 제목들이야.
말마다 다음을 JSON 배열로 답해 줘 (말 순서 그대로, term은 받은 말 그대로).
- kind: 인터넷 밈·유행어·커뮤니티에서 도는 농담·짤·캐릭터·게임/방송 속 유행이면 "meme",
  정치·사회·경제·연예·스포츠 뉴스나 사건·사고, 특정 인물의 소식이면 "issue", 둘 다 아니면 "other"
- meaning: 이 말이 무슨 뜻이고 무엇을 가리키는지 40자 안의 한국어 한 문장 (issue면 무슨 일인지)
- origin: 어디서 나왔거나 왜 오늘 많이 나오는지 60자 안의 한국어 한 문장. 모르면 빈 문자열
- sure: 원래 알던 말이면 true, 제목만 보고 짐작했으면 false
지어내지 말고, 모르면 제목에서 짐작해 sure를 false로 해. 실존 인물에 대한 근거 없는 비난은 쓰지 마.

"""


TAG_RE = re.compile(r'^\s*\[([^\]]{1,12})\]\s*')
# 제목 앞뒤에 붙는 안내 말머리: (스압) [데이터] 등
NOTE_RE = re.compile(r'[\(\[](?:약?스압|약?스포|데이터|후방|ㅇㅎ|혐|브금|bgm|BGM|gif|GIF|움짤|펌|짤|영상|사진|\d+장|\d+)[^\)\]]{0,6}[\)\]]')
NON_WORD_RE = re.compile(r'[^0-9A-Za-z가-힣]+')
# 떼어 볼 조사·어미 (긴 것부터). 떼어 낸 꼴이 따로 쓰인 적 있을 때만 뗌 ('고양이'의 '이'는 '고양'이 따로 안 쓰이면 그대로)
JOSA = sorted({'은', '는', '이', '가', '을', '를', '에', '의', '도', '로', '으로', '와', '과', '랑', '이랑', '한테', '에게', '에서',
               '까지', '부터', '만', '이나', '나', '이다', '임', '이냐', '냐', '들', '처럼', '보다', '하고', '이라', '라', '이란', '란',
               '에도', '에는', '으로는', '로는', '들이', '들은', '들을', '이네', '네', '인데', '인가', '이야', '야', '이지', '지', '이고'},
              key=len, reverse=True)
# 제목에 늘 나오는 말 (배수로도 대개 걸러지지만, 하루치 표본이 작아 튀는 것을 막음)
STOPWORDS = {
    '오늘', '어제', '내일', '진짜', '근데', '이거', '그거', '저거', '이게', '그냥', '요즘', '지금', '너무', '사람', '사람들', '우리', '이번',
    '다들', '레전드', '근황', '후기', '정리', '이유', '모음', '요약', '스압', '실시간', '속보', '단독', '공식', '영상', '사진', '반응', '결국',
    '역시', '존나', '씨발', '시발', '있는', '없는', '하는', '되는', '했다', '한다', '하고', '해서', '하면', '했는데', '있음', '없음', '있다',
    '없다', '같은', '같음', '이런', '그런', '저런', '무슨', '어떤', '진심', '대박', '미친', 'ㅇㅇ', '그리고', '그래서', '근데', '혹시',
    '제일', '가장', '완전', '아니', '아님', '이제', '아직', '벌써', '처음', '마지막', '한국', '일본', '중국', '미국', 'jpg', 'gif', 'png',
    'mp4', 'webp', 'manhwa', 'manwha', 'manga', 'the', 'and', '한테', '에서', '하는법', '방법', '이상', '정도', '하나', '모든', '이렇게', '그렇게', '뭐냐',
    '뭐임', '누구', '어디', '언제', '얼마', '보니', '보면', '보고', '보는', '본', '함', '됨', '임', '중', '후', '전', '때', '수', '것',
    # 싱글벙글 갤러리 제목 말머리·갤러리 말
    '싱글벙글', '안싱글벙글', '훌쩍훌쩍', '얼탱얼탱', '어질어질', '깜짝깜짝', '부들부들', '싱갤', '념글', '개념글', '갤러리', '갤러',
}
ANONYMOUS = {'익명', 'ㅇㅇ'}
# 뉴스 퍼 온 글: 세지 않음 (밈보다 그날 사건이 위로 올라오는 것을 막음)
NEWS_RE = re.compile(r'^\W{0,2}(?:속보|단독|긴급|뉴스|기사|오피셜)|(?:페북|페이스북|인스타|트윗|트위터|성명|기자회견)\s*[\)\]]|[\(\[](?:속보|단독|기사|뉴스)[\)\]]')

_lock = threading.Lock()
_status_lock = threading.Lock()
_cache = {}
_last_run = {'dc': 0.0, TREND_SOURCE: 0.0, YT_SOURCE: 0.0, 'explain': 0.0}


# ==========================================
# 저장
# ==========================================
def _save(rows):
    """제목 저장. 이미 모은 글이면 추천·댓글 수만 새로 고침. 새로 저장한 개수.
    이미 있는 글과 그 수는 잠그지 않고 먼저 읽어 견주고, 새 글과 수가 바뀐 글만 씀: 30분마다 같은 목록을 다시 읽어
    대부분 그대로인데, 모두 다시 쓰면 디스크가 바쁠 때 그동안 다른 저장(회원이 누른 것 포함)이 줄을 서서 기다림"""
    known = _known_counts(rows)
    new, changed = [], {}
    for r in rows:
        key, votes, comments = (r['source'], str(r['post_key'])), r.get('votes'), r.get('comments')
        if key not in known:
            new.append(r)
            known[key] = (votes, comments)
            continue
        old = known[key]
        counts = (old[0] if votes is None else votes, old[1] if comments is None else comments)
        if counts != old:
            known[key] = changed[key] = counts
    if not new and not changed:
        return 0
    added = 0
    now = _now()
    with _db() as conn, conn:
        for r in new:
            cur = conn.execute("""
                INSERT OR IGNORE INTO meme_titles(source, post_key, title, board, author, link, day, posted_at, collected_at, category, votes, comments)
                VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (r['source'], r['post_key'], r['title'], r.get('board', ''), r.get('author', ''), r.get('link', ''),
                  r['day'], r['posted_at'], now, r.get('category', ''), r.get('votes'), r.get('comments')))
            added += cur.rowcount
            if not cur.rowcount:   # 읽은 뒤에 다른 곳이 먼저 저장함
                changed.setdefault((r['source'], str(r['post_key'])), (r.get('votes'), r.get('comments')))
        conn.executemany("UPDATE meme_titles SET votes = COALESCE(?, votes), comments = COALESCE(?, comments) WHERE source = ? AND post_key = ?",
                         [(*counts, *key) for key, counts in changed.items()])
    return added


def _known_counts(rows):
    """이미 모은 글의 {(source, post_key): (추천, 댓글)}. 읽기만 하므로 다른 저장을 막지 않음"""
    keys = {}
    for r in rows:
        keys.setdefault(r['source'], []).append(str(r['post_key']))
    found = {}
    with _db() as conn:
        for source, posts in keys.items():
            for i in range(0, len(posts), 500):
                part = posts[i:i + 500]
                found.update({(source, r[0]): (r[1], r[2]) for r in conn.execute(
                    f"SELECT post_key, votes, comments FROM meme_titles WHERE source = ? AND post_key IN ({','.join('?' * len(part))})",
                    (source, *part))})
    return found


def _known_keys(source, keys):
    if not keys:
        return set()
    with _db() as conn:
        marks = ','.join('?' * len(keys))
        return {r[0] for r in conn.execute(f"SELECT post_key FROM meme_titles WHERE source = ? AND post_key IN ({marks})",
                                           (source, *keys))}


def _set_status(**values):
    """모으기 상태 (화면 아래 '마지막 확인'). 소스마다 {at, added, error}"""
    with _status_lock:   # 관리자가 방금 켠 곳(community.collect_one)이 함께 씀
        current = status()
        current.update(values)
        set_meta(STATUS_META, json.dumps(current, ensure_ascii=False))


def status():
    try:
        return json.loads(get_meta(STATUS_META) or '{}')
    except ValueError:
        return {}


def prune(today=None):
    import community
    community.prune_marks(today)
    cut = ((today or date.today()) - timedelta(days=KEEP_DAYS)).isoformat()
    with _db() as conn, conn:
        return conn.execute("DELETE FROM meme_titles WHERE day < ?", (cut,)).rowcount


# ==========================================
# 디시 실시간 베스트
# ==========================================
def split_tag(title):
    """'[포갤] (스압) 당근 진짜…' → ('포갤', '(스압) 당근 진짜…')"""
    m = TAG_RE.match(title or '')
    if not m:
        return '', (title or '').strip()
    return m.group(1).strip(), title[m.end():].strip()


def dc_rows(posts, source=None):
    """디시 목록 글(dcinside._parse_list_rows) → 저장할 줄. 날짜를 모르는 글과 오래된 공지(KEEP_DAYS 전)는 뺌"""
    source = source or DC_SOURCES[0]
    oldest = (date.today() - timedelta(days=KEEP_DAYS)).isoformat()
    rows = []
    for p in posts:
        posted = p.get('date') or ''
        if not re.match(r'\d{4}-\d{2}-\d{2} \d{2}:\d{2}', posted) or posted[:10] < oldest:
            continue
        board, title = split_tag(p['title'])
        no = p['id'].rsplit('-', 1)[-1]
        rows.append({'source': source['key'], 'post_key': no, 'title': title, 'board': board or source['board'],
                     'author': p.get('author') or '', 'link': dc_view_url(source, no), 'day': posted[:10], 'posted_at': posted[:19],
                     'votes': int(p['list_votes']) if p.get('list_votes') else None, 'comments': p.get('list_comment_count')})
    return rows


def dc_list_url(source, page=1):
    url = f"https://gall.dcinside.com/{source['path']}/lists/?id={source['gallery']}"
    if source['recommend']:
        url += '&exception_mode=recommend'
    return url + (f'&page={page}' if page > 1 else '')


def dc_view_url(source, no):
    return f"https://gall.dcinside.com/{source['path']}/view/?id={source['gallery']}&no={no}"


def _dc_page(client, source, page):
    import dcinside
    res = dcinside._open(client, dc_list_url(source, page))
    soup = BeautifulSoup(res.text, 'html.parser')
    if not soup.select_one('table.gall_list'):
        raise Exception(f"{source['name']} 목록이 아닌 페이지 (응답 {res.status_code})")
    return dc_rows(dcinside._parse_list_rows(soup, source['gallery']), source)


def collect_dc(source=None, backfill=False):
    """새 글 제목 저장. 평소엔 이미 모은 글이 나오는 쪽까지, backfill이면 BACKFILL_DAYS 전 글만 남는 쪽까지. 새로 저장한 개수"""
    import dcinside
    source = source or DC_SOURCES[0]
    client = dcinside.create_client()
    oldest = (date.today() - timedelta(days=BACKFILL_DAYS)).isoformat()
    added = 0
    try:
        for page in range(1, (BACKFILL_MAX_PAGES if backfill else source.get('max_pages') or DC_MAX_PAGES) + 1):
            rows = _dc_page(client, source, page)
            if not rows:
                break
            known = _known_keys(source['key'], [r['post_key'] for r in rows])
            if not source.get('backfill', True):
                # 거슬러 모으지 않는 곳은 위에 고정된 오래된 공지를 저장하지 않음 (어제·오늘 글만)
                added += _save([r for r in rows if r['day'] >= (date.today() - timedelta(days=1)).isoformat()
                                and (r.get('votes') or 0) >= source.get('min_votes', 0)])
            else:
                added += _save(rows)
            if backfill:
                # 위에 고정된 공지는 날짜가 오래돼도 다음 쪽부터는 안 나오므로, 그 쪽에서 가장 최근 글로 판단
                if max(r['day'] for r in rows) < oldest:
                    break
            elif known and page > 1 or len(known) > 3:
                # 1쪽 위 고정 공지 몇 개는 늘 이미 모은 글이라, 그보다 많이 겹칠 때 멈춤
                break
    finally:
        client.close()
    return added


# ==========================================
# 구글 트렌드 (한국 급상승 검색어 RSS)
# ==========================================
def _kst(dt):
    """시간대가 붙은 시각 → 한국 시각(시간대 없이). 한국은 일광 절약 시간이 없어 +9시간으로 충분"""
    if dt.tzinfo is None:
        return dt
    return (dt - dt.utcoffset()).replace(tzinfo=None) + timedelta(hours=9)


def trend_rows(xml_text):
    root = ET.fromstring(xml_text)
    rows = []
    for item in root.iter('item'):
        title = ' '.join((item.findtext('title') or '').split())
        if not title:
            continue
        try:
            posted = _kst(parsedate_to_datetime(item.findtext('pubDate') or ''))
        except (TypeError, ValueError):
            posted = datetime.now()
        day = posted.strftime('%Y-%m-%d')
        rows.append({'source': TREND_SOURCE, 'post_key': f'{day}|{title}', 'title': title, 'day': day,
                     'posted_at': posted.strftime('%Y-%m-%d %H:%M:%S'),
                     'link': 'https://trends.google.com/trending?geo=KR'})
    return rows


def collect_trends():
    res = requests.get(TREND_URL, timeout=(10, 30), headers={'User-Agent': 'Mozilla/5.0'})
    if res.status_code != 200:
        raise Exception(f"구글 트렌드 응답 {res.status_code}")
    return _save(trend_rows(res.content))


# ==========================================
# 유튜브 한국 인기 동영상 (YouTube Data API v3)
# ==========================================
def _yt_skip(snippet):
    return str(snippet.get('categoryId') or '') in YT_SKIP_CATEGORIES or (snippet.get('channelTitle') or '').endswith(' - Topic')


def _yt_get(params):
    res = requests.get(YT_URL, params=params, headers={'x-goog-api-key': YOUTUBE_API_KEY}, timeout=(10, 30))
    if res.status_code != 200:
        try:
            why = res.json()['error']['message']
        except (ValueError, KeyError, TypeError):
            why = res.text[:120]
        raise Exception(f"유튜브 응답 {res.status_code}: {why}")
    return res.json()


def _yt_vertical(v):
    p = v.get('player') or {}
    try:
        return int(p.get('embedHeight') or 0) > int(p.get('embedWidth') or 0) > 0
    except (TypeError, ValueError):
        return False


def youtube_rows(items, now=None):
    """API의 items → 저장할 줄. 날짜는 올린 날이 아니라 처음 인기 목록에서 본 날 (같은 영상은 INSERT OR IGNORE로 한 번만)"""
    now = now or datetime.now()
    rows = []
    for v in items:
        sn = v.get('snippet') or {}
        title = ' '.join((sn.get('title') or '').split())
        if not v.get('id') or not title or _yt_skip(sn):
            continue
        rows.append({'source': YT_SOURCE, 'post_key': v['id'], 'title': title, 'board': YT_SHORTS_BOARD if _yt_vertical(v) else YT_NAME,
                     'author': sn.get('channelTitle') or sn.get('channelId') or '',
                     'link': f"https://www.youtube.com/watch?v={v['id']}", 'category': str(sn.get('categoryId') or ''),
                     'day': now.strftime('%Y-%m-%d'), 'posted_at': now.strftime('%Y-%m-%d %H:%M:%S')})
    return rows


def collect_youtube():
    """인기 동영상 목록을 받아 새 영상 제목 저장. 새로 저장한 개수. 키는 주소가 아니라 머리글로"""
    items = {}
    for chart in YT_CHARTS:
        token = ''
        for _ in range(YT_PAGES):
            # player의 embedWidth·embedHeight(maxWidth를 줘야 옴)로 가로·세로를 앎
            params = {'part': 'snippet,player', 'chart': 'mostPopular', 'regionCode': 'KR', 'hl': 'ko', 'maxResults': 50, 'maxWidth': 1000}
            if chart:
                params['videoCategoryId'] = chart
            if token:
                params['pageToken'] = token
            data = _yt_get(params)
            for v in data.get('items') or []:
                items.setdefault(v.get('id'), v)   # 여러 목록에 겹친 영상은 한 번만
            token = data.get('nextPageToken') or ''
            if not token:
                break
    return _save(youtube_rows(list(items.values())))


def fill_youtube_categories():
    """(한 번만) 이미 모은 영상에 분류 번호를 채움. 채운 개수"""
    with _db() as conn:
        keys = [r[0] for r in conn.execute("SELECT post_key FROM meme_titles WHERE source = ? AND category = ''", (YT_SOURCE,))]
    cats = {}
    for i in range(0, len(keys), 50):
        data = _yt_get({'part': 'snippet', 'id': ','.join(keys[i:i + 50]), 'maxResults': 50})
        cats.update({v['id']: str(v['snippet']['categoryId']) for v in data.get('items') or []
                     if v.get('id') and (v.get('snippet') or {}).get('categoryId')})
    with _db() as conn, conn:
        for key, cat in cats.items():
            conn.execute("UPDATE meme_titles SET category = ? WHERE source = ? AND post_key = ?", (cat, YT_SOURCE, key))
    return len(cats)


def mark_youtube_shorts():
    """(한 번만) 이미 모은 영상 중 세로 영상을 쇼츠로 표시. 쇼츠로 바꾼 개수"""
    with _db() as conn:
        keys = [r[0] for r in conn.execute("SELECT post_key FROM meme_titles WHERE source = ? AND board = ?", (YT_SOURCE, YT_NAME))]
    shorts = []
    for i in range(0, len(keys), 50):
        data = _yt_get({'part': 'player', 'id': ','.join(keys[i:i + 50]), 'maxResults': 50, 'maxWidth': 1000})
        shorts += [v['id'] for v in data.get('items') or [] if v.get('id') and _yt_vertical(v)]
    with _db() as conn, conn:
        for key in shorts:
            conn.execute("UPDATE meme_titles SET board = ? WHERE source = ? AND post_key = ?", (YT_SHORTS_BOARD, YT_SOURCE, key))
    return len(shorts)


def fill_youtube_channels():
    """(한 번만) 예전에 채널 번호로 저장한 영상의 author를 채널 이름으로. 바꾼 개수"""
    with _db() as conn:
        keys = [r[0] for r in conn.execute("SELECT post_key, author FROM meme_titles WHERE source = ?", (YT_SOURCE,))
                if YT_CHANNEL_ID_RE.match(r[1] or '')]
    names = {}
    for i in range(0, len(keys), 50):
        data = _yt_get({'part': 'snippet', 'id': ','.join(keys[i:i + 50]), 'maxResults': 50})
        names.update({v['id']: v['snippet']['channelTitle'] for v in data.get('items') or []
                      if v.get('id') and (v.get('snippet') or {}).get('channelTitle')})
    with _db() as conn, conn:
        for key, name in names.items():
            conn.execute("UPDATE meme_titles SET author = ? WHERE source = ? AND post_key = ?", (name, YT_SOURCE, key))
    return len(names)


def cleanup_youtube():
    """(한 번만) 빼기로 한 영상(게임·음악 자동 채널)을 이미 모은 것에서도 지움. 지운 개수"""
    with _db() as conn:
        keys = [r[0] for r in conn.execute("SELECT post_key FROM meme_titles WHERE source = ?", (YT_SOURCE,))]
    drop = []
    for i in range(0, len(keys), 50):
        data = _yt_get({'part': 'snippet', 'id': ','.join(keys[i:i + 50]), 'maxResults': 50})
        drop += [v['id'] for v in data.get('items') or [] if _yt_skip(v.get('snippet') or {})]
    with _db() as conn, conn:
        for key in drop:
            conn.execute("DELETE FROM meme_titles WHERE source = ? AND post_key = ?", (YT_SOURCE, key))
    return len(drop)


def source_since(source):
    """그곳 제목을 제대로 모으기 시작한 날: 제목이 MIN_DAY_TITLES개 넘게 모인 첫날 (없으면 None).
    목록 위에 고정된 오래된 공지 몇 개가 첫날로 잡히지 않게"""
    with _db() as conn:
        row = conn.execute("SELECT MIN(day) FROM (SELECT day FROM meme_titles WHERE source = ? GROUP BY day HAVING COUNT(*) >= ?)",
                           (source, MIN_DAY_TITLES)).fetchone()
    return row[0] if row else None


def late_keys():
    """뒤늦게 넣은 곳: LATE_SOURCES와 관리자가 밈 계산에도 넣기로 한 디시 갤러리"""
    import community
    return set(LATE_SOURCES) | {g['key'] for g in community.meme_galleries()}


def late_state(day):
    """뒤늦게 넣은 곳마다 {since, counted, wait_days}: 기록이 LATE_SOURCES일 넘게 쌓였으면 그날 계산에 넣음"""
    import community
    d = date.fromisoformat(day)
    out = {}
    for g in community.meme_galleries():
        # 작은 갤러리는 하루 글이 적어 첫날을 글 수로 알 수 없으므로, 더한 날부터
        have, need = (d - date.fromisoformat(g['since'])).days, community.MEME_WAIT_DAYS
        out[g['key']] = {'since': g['since'], 'counted': have >= need, 'wait_days': max(0, need - have)}
    for source, need in LATE_SOURCES.items():
        since = source_since(source)
        have = (d - date.fromisoformat(since)).days if since else 0
        out[source] = {'since': since, 'counted': bool(since) and have >= need, 'wait_days': max(0, need - have) if since else need}
    return out


# ==========================================
# 오늘의유머 유머 베스트 (목록의 제목만)
# ==========================================
OU_DATE_RE = re.compile(r'(\d{2})/(\d{2})/(\d{2})\s+(\d{1,2}):(\d{2})')


def ou_rows(html_text, source=OU_SOURCE, table='humorbest'):
    """유머 베스트 목록 쪽 → 저장할 줄. 날짜는 'YY/MM/DD HH:MM', 추천은 '추천 수 / 반대 수', 댓글은 제목 뒤 [수]"""
    soup = BeautifulSoup(html_text, 'html.parser')
    rows = []
    for tr in soup.select('tr.view'):
        a = tr.select_one('td.subject a')
        m = a and re.search(r'[?&]no=(\d+)', a.get('href') or '')
        dm = OU_DATE_RE.search(tr.select_one('td.date').get_text(' ', strip=True)) if tr.select_one('td.date') else None
        if not (m and dm):
            continue
        title = ' '.join(a.get_text(' ', strip=True).split())
        if not title:
            continue
        no = m.group(1)
        posted = f"20{dm.group(1)}-{dm.group(2)}-{dm.group(3)} {int(dm.group(4)):02d}:{dm.group(5)}:00"
        name = tr.select_one('td.name')
        ok, cm = tr.select_one('td.oknok'), tr.select_one('.list_memo_count_span')
        first = lambda tag: next((int(x) for x in re.findall(r'\d+', tag.get_text().replace(',', ''))), None) if tag else None
        rows.append({'source': source, 'post_key': no, 'title': title, 'board': '오유', 'votes': first(ok), 'comments': first(cm) or 0,
                     'author': name.get_text(strip=True) if name else '',
                     'link': f'https://www.todayhumor.co.kr/board/view.php?table={table}&no={no}', 'day': posted[:10], 'posted_at': posted})
    return rows


def _ou_page(page):
    res = requests.get(OU_URL, params={'table': 'humorbest', 'page': page}, timeout=(10, 30),
                       headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36',
                                'Accept-Language': 'ko-KR,ko;q=0.9'})
    if res.status_code != 200:
        raise Exception(f"오늘의유머 응답 {res.status_code}")
    return ou_rows(res.text)


def collect_todayhumor(backfill=False):
    """새 글 제목 저장. 평소엔 이미 모은 글이 절반 넘게 나오는 쪽까지, backfill이면 BACKFILL_DAYS 전 글만 남는 쪽까지 (쪽 사이 쉼)"""
    oldest = (date.today() - timedelta(days=BACKFILL_DAYS)).isoformat()
    added = 0
    for page in range(1, (OU_BACKFILL_MAX_PAGES if backfill else OU_MAX_PAGES) + 1):
        rows = _ou_page(page)
        if not rows:
            break
        known = _known_keys(OU_SOURCE, [r['post_key'] for r in rows])
        added += _save(rows)
        if backfill:
            if max(r['day'] for r in rows) < oldest:
                break
        elif len(known) > len(rows) // 2:
            break
        time.sleep(OU_PAGE_WAIT_SECONDS)
    return added


# ==========================================
# 에펨코리아 포텐 터짐 (운영자 허락 범위: 목록의 제목만, config.MEMES_FMKOREA 설명 참고)
# ==========================================
FM_TIME_RE = re.compile(r'(\d{1,2}):(\d{2})')


def fm_rows(html_text, now=None):
    """포텐 목록 쪽 → 저장할 줄. 위에 고정된 인기글(pop1)·핫딜·정치 표시 글은 뺌.
    시각은 'N 분/시간 전' 옆 주석의 'HH:MM'(오늘, 지금보다 늦으면 어제), 오래된 글은 'YYYY.MM.DD'"""
    now = now or datetime.now()
    soup = BeautifulSoup(html_text, 'html.parser')
    rows = []
    for li in soup.select('li.li'):
        cls = ' '.join(li.get('class') or [])
        if not cls or 'li_best2_pop1' in cls or 'li_best2_hotdeal1' in cls or 'li_best2_politics1' in cls:
            continue
        a = li.select_one('h3.title a')
        title_el = a and (a.select_one('.ellipsis-target') or a)
        m = a and re.search(r'document_srl=(\d+)|/(\d+)(?:[?#]|$)', a.get('href') or '')
        reg = li.select_one('.regdate')
        if not (title_el and m and reg):
            continue
        reg_html, reg_text = str(reg), reg.get_text(' ', strip=True)
        date_m = re.search(r'(\d{4})\.(\d{2})\.(\d{2})', reg_text)
        time_m = FM_TIME_RE.search(reg_html)
        if date_m:
            posted = f"{date_m.group(1)}-{date_m.group(2)}-{date_m.group(3)} " + (f"{int(time_m.group(1)):02d}:{time_m.group(2)}:00" if time_m else '00:00:00')
        elif time_m:
            at = now.replace(hour=int(time_m.group(1)), minute=int(time_m.group(2)), second=0, microsecond=0)
            if at > now + timedelta(minutes=5):
                at -= timedelta(days=1)
            posted = at.strftime('%Y-%m-%d %H:%M:%S')
        else:
            continue
        srl = m.group(1) or m.group(2)
        cat = li.select_one('.category a')
        author = li.select_one('.author')
        rows.append({'source': FM_SOURCE, 'post_key': srl, 'title': ' '.join(title_el.get_text(' ', strip=True).split()),
                     'board': cat.get_text(strip=True) if cat else '에펨', 'author': (author.get_text(strip=True).lstrip('/ ').strip() if author else ''),
                     'link': f'https://www.fmkorea.com/{srl}', 'day': posted[:10], 'posted_at': posted})
    return rows


def _fm_page(page):
    res = requests.get(FM_URL, params={'mid': 'best', 'page': page} if page > 1 else None, timeout=(10, 30),
                       headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36',
                                'Accept-Language': 'ko-KR,ko;q=0.9'})
    if res.status_code != 200:
        raise Exception(f"에펨코리아 응답 {res.status_code}")
    return fm_rows(res.text)


def collect_fmkorea():
    """새 글 제목 저장. 1쪽부터 이미 모은 글이 절반 넘게 나오는 쪽까지 (최대 FM_MAX_PAGES쪽, 쪽 사이 쉼). 지난 글은 거슬러 모으지 않음"""
    added = 0
    for page in range(1, FM_MAX_PAGES + 1):
        rows = _fm_page(page)
        if not rows:
            break
        known = _known_keys(FM_SOURCE, [r['post_key'] for r in rows])
        added += _save(rows)
        if len(known) > len(rows) // 2:
            break
        time.sleep(FM_PAGE_WAIT_SECONDS)
    return added


# ==========================================
# 말 쪼개기
# ==========================================
def clean_title(title):
    return NON_WORD_RE.sub(' ', NOTE_RE.sub(' ', title or '')).lower()


def is_news(title):
    return NEWS_RE.search(title or '') is not None


def raw_tokens(title):
    return [t for t in clean_title(title).split() if len(t) >= 2 and not t.isdigit()]


def normalize(token, vocab):
    """조사 떼기: 뗀 꼴이 vocab(따로 쓰인 어절)에 있을 때만"""
    for j in JOSA:
        if token.endswith(j) and len(token) - len(j) >= 2:
            base = token[:-len(j)]
            if base in vocab:
                return base
    return token


def title_terms(title, vocab):
    """제목 하나의 말 묶음 (1~3어절, 겹침 없이). 늘 나오는 말로 시작하거나 끝나는 묶음은 뺌"""
    tokens = [normalize(t, vocab) for t in raw_tokens(title)]
    terms = set()
    for n in (1, 2, 3):
        for i in range(len(tokens) - n + 1):
            gram = tokens[i:i + n]
            if gram[0] in STOPWORDS or gram[-1] in STOPWORDS:
                continue
            if n > 1 and len(set(gram)) < n:
                continue
            terms.add(' '.join(gram))
    return terms


def _contains(long_term, short_term):
    return f' {short_term} ' in f' {long_term} '


# ==========================================
# 고르기
# ==========================================
def _load(day_from, day_to):
    with _db() as conn:
        return [dict(r) for r in conn.execute("""
            SELECT id, source, title, board, author, link, day, posted_at, category, votes, comments FROM meme_titles
            WHERE day BETWEEN ? AND ? ORDER BY posted_at DESC, id DESC
        """, (day_from, day_to))]


class _Days:
    """며칠치 제목의 말 횟수 (날마다)"""

    def __init__(self, rows, late=(), base_from=None):
        # 세는 곳: 디시와 late(기록이 쌓인 뒤늦게 넣은 곳). 아직 안 세는 곳 제목은 extra에 따로 두고 보여 주기만
        counted, late_all = COUNTED_SOURCES | set(late), late_keys()
        self.base_from = base_from
        # 같은 날 같은 제목(실베에 다시 올라온 싱갤 글 등)은 한 번만
        seen, self.rows, self.extra = set(), [], []
        for r in rows:
            key = (r['day'], ' '.join(raw_tokens(split_tag(r['title'])[1])))
            if r['source'] in late_all and r['source'] not in counted:
                self.extra.append(r)
            elif r['source'] in counted and not is_news(r['title']) and key not in seen:
                seen.add(key)
                self.rows.append(r)
        vocab = {t for r in self.rows + self.extra for t in raw_tokens(r['title'])}
        self.extra_terms = [title_terms(r['title'], vocab) for r in self.extra]
        self.titles = Counter()
        self.counts = defaultdict(Counter)
        self.terms = []
        for r in self.rows:
            terms = title_terms(r['title'], vocab)
            self.terms.append(terms)
            self.titles[r['day']] += 1
            self.counts[r['day']].update(terms)
        trend_days = defaultdict(list)
        for r in rows:
            if r['source'] == TREND_SOURCE:
                trend_days[r['day']].append(r['title'].replace(' ', '').lower())
        self.trends = trend_days
        self._hot = {}

    def rate(self, day, term):
        n = self.titles[day]
        return self.counts[day][term] / n if n else 0.0

    def baseline(self, day):
        d = date.fromisoformat(day)
        days = [(d - timedelta(days=i)).isoformat() for i in range(1, BASELINE_DAYS + 1)]
        # 뒤늦게 넣은 곳을 셀 때는 그곳 기록이 있는 날만 비교 기준으로
        return [x for x in days if self.titles[x] >= MIN_DAY_TITLES and (not self.base_from or x >= self.base_from)]

    def authors(self, day, term):
        out = Counter()
        for r, terms in zip(self.rows, self.terms):
            if r['day'] == day and term in terms:
                a = (r['author'] or '').strip()
                out[a if a and a not in ANONYMOUS else f"#{r['id']}"] += 1
        return out

    def judge(self, day):
        """그날 급상승 말과 아깝게 빠진 말. ({말: 정보}, [아깝게 빠진 정보], 비교한 날 수)"""
        if day in self._hot:
            return self._hot[day]
        base_days = self.baseline(day)
        n = self.titles[day]
        hot, near = {}, []
        if base_days and n:
            base_n = sum(self.titles[x] for x in base_days)
            floor = FLOOR_PER_DAY / (base_n / len(base_days))
            for term, c in self.counts[day].items():
                if c < 2:
                    continue
                base_c = sum(self.counts[x][term] for x in base_days)
                ratio = (c / n) / max(base_c / base_n, floor)
                if ratio < 2:
                    continue
                info = {'term': term, 'count': c, 'ratio': round(ratio, 1), 'new': base_c < NEW_BELOW,
                        'base_avg': round(base_c / len(base_days), 1)}
                if c < MIN_COUNT:
                    info['why'] = f'{MIN_COUNT}회 미만'
                elif ratio < MIN_RATIO:
                    info['why'] = f'{MIN_RATIO:g}배 미만'
                else:
                    top = self.authors(day, term).most_common(1)[0][1]
                    if top * 2 > c:
                        info['why'] = f'한 사람이 {top}개 씀'
                if 'why' in info:
                    near.append(info)
                else:
                    hot[term] = info
            hot = {t: hot[t] for t in _dedupe(hot.values())}
            # 급상승 말을 품거나 그 안에 든 말은 '아깝게 빠진 말'에서 뺌
            near = [x for x in near if not any(_contains(h, x['term']) or _contains(x['term'], h) for h in hot)]
            by_term = {x['term']: x for x in near}
            near = [by_term[t] for t in _dedupe(near)]
        result = (hot, near, len(base_days))
        self._hot[day] = result
        return result


def _score(info):
    return min(info['ratio'], 50) * math.sqrt(info['count'])


def _dedupe(items):
    """한쪽이 다른 쪽을 품는 말끼리: 긴 쪽이 짧은 쪽 횟수를 거의 다 품으면 긴 쪽만, 아니면 짧은 쪽만. 남은 말(점수 순)"""
    items = sorted(items, key=lambda x: (-len(x['term'].split()), -x['count']))
    dropped = set()
    for i, a in enumerate(items):
        for b in items[i + 1:]:
            if a['term'] in dropped or b['term'] in dropped or not _contains(a['term'], b['term']):
                continue
            # a가 더 긴 묶음
            dropped.add(b['term'] if a['count'] >= COVER_RATE * b['count'] else a['term'])
    return [x['term'] for x in sorted(items, key=_score, reverse=True) if x['term'] not in dropped]


def _analyze(day=None):
    """그날의 급상승 말 계산 (풀이 없이, 모은 제목이 그대로면 기억해 둔 결과)"""
    import community
    day = day or date.today().isoformat()
    d = date.fromisoformat(day)
    with _db() as conn:
        mark = conn.execute("SELECT COALESCE(MAX(id), 0) FROM meme_titles").fetchone()[0]
    late = late_state(day)
    key = (day, mark, tuple(sorted((k, v['counted']) for k, v in late.items())))
    with _lock:
        if key in _cache:
            return _cache[key]
    span_from = (d - timedelta(days=BASELINE_DAYS + COOL_LOOKBACK)).isoformat()
    counted_late = [k for k, v in late.items() if v['counted']]
    data = _Days(_load(span_from, day), counted_late, max((late[k]['since'] for k in counted_late), default=None))
    hot, near, base_count = data.judge(day)

    # 며칠째 뜨는 중: 지난 날 급상승이었고 그 뒤로 날마다 MIN_COUNT 넘게 나온 말
    active = {}
    for i in range(COOL_LOOKBACK, -1, -1):
        x = (d - timedelta(days=i)).isoformat()
        x_hot = data.judge(x)[0]
        active = {t: s for t, s in active.items() if data.counts[x][t] >= MIN_COUNT}
        for t in x_hot:
            active.setdefault(t, x)

    # 식는 중: 지난 7일에 급상승이었고, 오늘 비율이 그 뒤 최고의 COOL_RATE 아래로 처음 떨어진 말
    cooling = []
    if data.titles[day] >= MIN_DAY_TITLES:
        past = {}
        for i in range(1, COOL_LOOKBACK + 1):
            x = (d - timedelta(days=i)).isoformat()
            for t in data.judge(x)[0]:
                past[t] = x   # 가장 먼저 급상승이었던 날 (뒤로 갈수록 오래된 날)
        yesterday = (d - timedelta(days=1)).isoformat()
        for t, since in past.items():
            if t in hot:
                continue
            peak_day = max((x for x in _days_between(since, yesterday)), key=lambda x: data.rate(x, t))
            peak = data.rate(peak_day, t)
            if data.counts[peak_day][t] < COOL_MIN_PEAK:
                continue
            if data.rate(day, t) <= COOL_RATE * peak < data.rate(yesterday, t):
                cooling.append({'term': t, 'peak_day': peak_day, 'peak_count': data.counts[peak_day][t],
                                'count': data.counts[day][t], 'drop': round((1 - data.rate(day, t) / peak) * 100)})
        cooling.sort(key=lambda x: -x['peak_count'])

    def spark(term):
        return [data.counts[(d - timedelta(days=i)).isoformat()][term] for i in range(BASELINE_DAYS - 1, -1, -1)]

    def posts(term):
        # 세지 않는 유튜브 영상도 그 말이 들어 있으면 같이 보여 줌
        found = [r for r, terms in zip(data.rows + data.extra, data.terms + data.extra_terms) if r['day'] == day and term in terms]
        found.sort(key=lambda r: r['posted_at'], reverse=True)
        return [{'title': r['title'], 'board': r['board'], 'link': r['link'], 'at': r['posted_at'][11:16]} for r in found]

    def in_trends(term):
        flat = term.replace(' ', '')
        prev = (d - timedelta(days=1)).isoformat()
        return any(flat in t for t in data.trends[day] + data.trends[prev])

    top = []
    for t in list(hot)[:CANDIDATES]:
        info = dict(hot[t])
        p = posts(t)
        info.update(posts=p[:POSTS_PER_TERM], post_total=len(p), spark=spark(t), trend=in_trends(t),
                    boards=Counter(x['board'] for x in p if x['board']).most_common(3),
                    days=(d - date.fromisoformat(active.get(t, day))).days + 1)
        top.append(info)
    continuing = [{'term': t, 'days': (d - date.fromisoformat(s)).days + 1, 'count': data.counts[day][t]}
                  for t, s in active.items() if t not in hot and s < day]
    continuing.sort(key=lambda x: (-x['days'], -x['count']))

    started = get_meta(STARTED_META) or day
    by_source = Counter(r['source'] for r in _load(day, day))
    result = {
        'day': day, 'today': date.today().isoformat(),
        'titles': data.titles[day], 'trend_count': by_source.get(TREND_SOURCE, 0),
        'sources': [{'key': x['key'], 'name': x['name'], 'count': by_source.get(x['key'], 0)} for x in MEME_DC_SOURCES]
                   + [{'key': g['key'], 'name': g['name'], 'count': by_source.get(g['key'], 0)} for g in community.meme_galleries()]
                   + [{'key': OU_SOURCE, 'name': OU_NAME, 'count': by_source.get(OU_SOURCE, 0)}]
                   + ([{'key': FM_SOURCE, 'name': FM_NAME, 'count': by_source.get(FM_SOURCE, 0)}] if MEMES_FMKOREA or late[FM_SOURCE]['since'] else [])
                   + ([{'key': YT_SOURCE, 'name': YT_NAME, 'count': by_source.get(YT_SOURCE, 0)}] if YOUTUBE_API_KEY or late[YT_SOURCE]['since'] else []),
        # 뒤늦게 넣은 곳: 처음 모은 날, 이날 계산에 넣었는지, 넣기까지 남은 날
        'late': late,
        'baseline_days': base_count,
        'hot': top, 'continuing': continuing[:8], 'cooling': cooling[:5],
        'near_miss': sorted(near, key=_score, reverse=True)[:NEAR_MISS_MAX],
        'show_near_miss': (d - date.fromisoformat(started)).days < NEAR_MISS_SHOW_DAYS,
        'rules': {'min_count': MIN_COUNT, 'min_ratio': MIN_RATIO, 'baseline_days': BASELINE_DAYS},
        'status': status(),
    }
    with _lock:
        if len(_cache) > 20:
            _cache.clear()
        _cache[key] = result
    return result


def analyze(day=None):
    """그날의 밈 후보 (화면·텔레그램 공통): 계산 결과에 뜻 풀이를 붙여 나눔.
    밈이거나 아직 풀이가 없는 말은 hot(밈 순위), 화제는 issues, 흔한 말 등 기타는 others (화면 아래 접힌 칸에만)"""
    base = _analyze(day)
    notes = load_notes([h['term'] for h in base['hot']] + [c['term'] for c in base['continuing']])
    groups = {'hot': [], 'issue': [], 'other': []}
    for h in base['hot']:
        h = {**h, 'note': notes.get(h['term'])}
        kind = h['note']['kind'] if h['note'] else ''
        groups[kind if kind in ('issue', 'other') else 'hot'].append(h)
    # 계속 뜨는 말도 화제·기타로 갈린 것은 뺌
    continuing = [{**c, 'note': notes.get(c['term'])} for c in base['continuing']
                  if not notes.get(c['term']) or notes[c['term']]['kind'] == 'meme']
    return {**base, 'hot': groups['hot'][:TOP_ON_PAGE], 'issues': groups['issue'], 'others': groups['other'],
            'continuing': continuing, 'explain': gemini.configured(), 'status': status()}


def _days_between(a, b):
    x, end = date.fromisoformat(a), date.fromisoformat(b)
    out = []
    while x <= end:
        out.append(x.isoformat())
        x += timedelta(days=1)
    return out


def oldest_day():
    with _db() as conn:
        # 처음부터 거슬러 모은 곳만 (야갤 전체 글 등 나중에 넣은 곳의 오래된 고정 공지가 첫날로 잡히지 않게)
        keys = [k for k in DC_KEYS if k in COUNTED_SOURCES]
        row = conn.execute(f"SELECT MIN(day) FROM meme_titles WHERE source IN ({','.join('?' * len(keys))})", keys).fetchone()
    return row[0] if row else None


# ==========================================
# 뜻 풀이 (Gemini)
# ==========================================
def load_notes(terms):
    """{말: 풀이}. 풀이는 {kind, meaning, origin, sure, model, asked_at}"""
    terms = list(dict.fromkeys(terms))
    if not terms:
        return {}
    with _db() as conn:
        rows = conn.execute(f"SELECT * FROM meme_notes WHERE term IN ({','.join('?' * len(terms))})", terms).fetchall()
    return {r['term']: {'kind': r['kind'], 'meaning': r['meaning'], 'origin': r['origin'], 'sure': bool(r['sure']),
                        'model': r['model'], 'asked_at': r['asked_at']} for r in rows}


def save_notes(items, model_name=''):
    now = _now()
    with _db() as conn, conn:
        for x in items:
            conn.execute("""
                INSERT INTO meme_notes(term, kind, meaning, origin, sure, model, asked_at) VALUES(?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(term) DO UPDATE SET kind = excluded.kind, meaning = excluded.meaning, origin = excluded.origin,
                    sure = excluded.sure, model = excluded.model, asked_at = excluded.asked_at
            """, (x['term'], x['kind'], x['meaning'], x['origin'], int(x['sure']), model_name, now))


def build_prompt(items):
    """items: [{term, posts:[{title}]}]"""
    parts = [NOTE_PROMPT]
    for i, x in enumerate(items, 1):
        parts.append(f"{i}. 말: {x['term']}")
        parts += [f"   - {p['title']}" for p in x['posts'][:EXPLAIN_TITLES]]
    return '\n'.join(parts)


def _clean_note(answer, term):
    kind = answer.get('kind') if answer.get('kind') in NOTE_KINDS else 'other'
    meaning = ' '.join(str(answer.get('meaning') or '').split())[:80]
    origin = ' '.join(str(answer.get('origin') or '').split())[:120]
    return {'term': term, 'kind': kind, 'meaning': meaning, 'origin': origin, 'sure': bool(answer.get('sure'))}


def explain_pending(day=None):
    """그날 급상승 말 중 풀이가 없거나 오래된 말을 Gemini에 한 번에 물어 저장. 새로 저장한 개수"""
    if not gemini.configured():
        return 0
    base = _analyze(day)
    notes = load_notes([h['term'] for h in base['hot']])
    cut = (datetime.now() - timedelta(days=NOTE_KEEP_DAYS)).strftime('%Y-%m-%d %H:%M:%S')
    pending = [h for h in base['hot'] if h['term'] not in notes or notes[h['term']]['asked_at'] < cut][:EXPLAIN_MAX_TERMS]
    if not pending:
        return 0
    answers, model_name = gemini.generate_json(build_prompt(pending), NOTE_SCHEMA)
    if not isinstance(answers, list):
        raise gemini.GeminiError('답이 목록이 아님')
    by_term = {str(a.get('term') or '').strip(): a for a in answers if isinstance(a, dict)}
    saved = []
    for i, h in enumerate(pending):
        # 말을 바꿔 적어 보내는 일이 있어, 같은 말이 없으면 같은 순서의 답을 씀
        a = by_term.get(h['term']) or (answers[i] if i < len(answers) and isinstance(answers[i], dict) else None)
        if a and (a.get('meaning') or '').strip():
            saved.append(_clean_note(a, h['term']))
    save_notes(saved, model_name)
    return len(saved)


def _explain(day=None):
    try:
        added = explain_pending(day)
        _set_status(gemini={'at': _now(), 'added': added, 'error': ''})
        if added:
            log_msg(f"[밈] 뜻 풀이 {added}개")
    except Exception as e:
        _set_status(gemini={'at': _now(), 'added': 0, 'error': short_err(e)})
        log_msg(f"[밈] 뜻 풀이 실패: {short_err(e)}", "WARN")


# ==========================================
# 텔레그램 하루 요약
# ==========================================
def page_url(day=''):
    base = re.sub(r'/[^/]*\.html?$', '', (DDNS_URL or '').strip().split('#')[0].split('?')[0]).rstrip('/')
    if not base.startswith(('http://', 'https://')):
        return ''
    return f'{base}/memes/' + (f'#{day}' if day else '')


def _where(info):
    parts = [f"{b} {n}" for b, n in info.get('boards') or []]
    if info.get('trend'):
        parts.append('구글 트렌드')
    return ' · '.join(parts)


def build_message(result):
    """요약 본문(HTML). 보낼 게 없으면 None"""
    if not result['baseline_days'] or not result['titles']:
        return None
    hot, cont, cool = result['hot'][:TOP_IN_DIGEST], result['continuing'][:3], result['cooling'][:2]
    issues = result.get('issues', [])[:ISSUES_IN_DIGEST]
    if not (hot or issues or cont or cool):
        return None
    esc = html.escape
    d = date.fromisoformat(result['day'])
    weekday = '월화수목금토일'[d.weekday()]
    lines = [f"🔥 <b>오늘의 밈 후보</b> · {d.month}/{d.day} ({weekday})"]
    compare = f"지난 {result['baseline_days']}일과 비교"
    if result['baseline_days'] < BASELINE_DAYS:
        compare += ' (아직 기록이 짧아 부정확할 수 있어요)'
    names = ['디시', '오유'] + [SOURCE_SHORT[k] for k, v in (result.get('late') or {}).items() if v['counted'] and k in SOURCE_SHORT]
    note = f"{'·'.join(names)} 제목 {result['titles']:,}개 · {compare}"
    if not hot:
        note += ' · 밈으로 보이는 말은 없어요' if issues else ' · 오늘은 새로 뜬 말이 없어요'
    lines.append(f"<i>{esc(note)}</i>")
    for i, h in enumerate(hot, 1):
        badge = ' 🆕' if h['new'] else ''
        where = _where(h)
        lines += ['', f"<b>{i}. {esc(h['term'])}</b>{badge}  ×{h['ratio']:g}",
                  f"  오늘 {h['count']}회" + (f" · {esc(where)}" if where else '')]
        note = h.get('note')
        if note and note['meaning']:
            lines.append(f"  💬 {esc(note['meaning'])}" + ('' if note['sure'] else ' (추정)'))
            if note['origin']:
                lines.append(f"  ↳ {esc(note['origin'])}")
        for p in h['posts'][:2]:
            title = esc(p['title'] if len(p['title']) <= 40 else p['title'][:39] + '…')
            lines.append(f"  · <a href=\"{esc(p['link'], quote=True)}\">{title}</a>" if p['link'] else f"  · {title}")
    if issues:
        lines += ['', '📰 <b>오늘의 화제</b> (밈 아님)']
        lines += [f"· {esc(x['term'])} — {esc(x['note']['meaning'])}" for x in issues]
    if cont:
        lines += ['', '📈 <b>계속 뜨는 중</b>'] + [f"· {esc(c['term'])} {c['days']}일째 · 오늘 {c['count']}회" for c in cont]
    if cool:
        lines += ['', '📉 <b>식는 중</b>']
        for c in cool:
            pd = date.fromisoformat(c['peak_day'])
            lines.append(f"· {esc(c['term'])} 최고({pd.month}/{pd.day}) 대비 −{c['drop']}%")
    text = '\n'.join(lines)
    while len(text) > MAX_LENGTH and '\n' in text:
        text = text[:text.rfind('\n')]
    return text


def send_if_due(now=None):
    """보낼 때가 되었으면 그날 요약을 한 번 보냄. 보냈으면 True"""
    now = now or datetime.now()
    today = now.date().isoformat()
    if now.hour < MEME_DIGEST_HOUR or get_meta(DIGEST_META) == today:
        return False
    set_meta(DIGEST_META, today)
    if gemini.configured():
        _explain(today)   # 요약 직전에 새로 뜬 말도 풀어 둠
    text = build_message(analyze(today))
    if not text:
        log_msg("[밈] 오늘은 보낼 말이 없음 → 생략", "DEBUG")
        return False
    sent = _send_html(_html_base(page_url(today)), text, "오늘의 밈")
    log_msg(f"[밈] 하루 요약 {'발송' if sent else '발송 실패'}")
    return sent


# ==========================================
# 돌리기
# ==========================================
def _collect(source, func, *args):
    import community
    try:
        added = func(*args)
        _set_status(**{source: {'at': _now(), 'added': added, 'error': ''}})
        log_msg(f"[밈] {source} 새 제목 {added}개", "DEBUG")
    except community.Blocked:
        raise   # 거절당한 사이트는 community.collect_one이 끔
    except Exception as e:
        _set_status(**{source: {'at': _now(), 'added': 0, 'error': short_err(e)}})
        log_msg(f"[밈] {source} 모으기 실패: {short_err(e)}", "WARN")


def run_once(now_ts=None):
    import community
    now_ts = now_ts or time.time()
    if not get_meta(STARTED_META):
        set_meta(STARTED_META, date.today().isoformat())
    for source in DC_SOURCES:
        meta = BACKFILL_META if source['key'] == DC_SOURCE else f"{BACKFILL_META}:{source['key']}"
        if source.get('backfill', True) and not get_meta(meta) and community.enabled(source['key']):
            log_msg(f"[밈] 처음이라 {source['name']} 지난 {BACKFILL_DAYS}일치를 모음")
            _collect(source['key'], collect_dc, source, True)
            set_meta(meta, _now())
            _last_run['dc'] = now_ts
    ou_meta = f"{BACKFILL_META}:{OU_SOURCE}"
    if not get_meta(ou_meta) and community.enabled(OU_SOURCE):
        log_msg(f"[밈] 처음이라 {OU_NAME} 지난 {BACKFILL_DAYS}일치를 모음")
        _collect(OU_SOURCE, collect_todayhumor, True)
        set_meta(ou_meta, _now())
    if now_ts - _last_run['dc'] >= DC_EVERY_SECONDS:
        _last_run['dc'] = now_ts
        community.refill_counts()
        for source in DC_SOURCES:
            if community.enabled(source['key']):
                _collect(source['key'], collect_dc, source)
        if community.enabled(OU_SOURCE):
            _collect(OU_SOURCE, collect_todayhumor)
        community.collect_extra()
        if MEMES_FMKOREA:
            _collect(FM_SOURCE, collect_fmkorea)
    if now_ts - _last_run[TREND_SOURCE] >= TREND_EVERY_SECONDS:
        _last_run[TREND_SOURCE] = now_ts
        _collect(TREND_SOURCE, collect_trends)
    if YOUTUBE_API_KEY and not get_meta(YT_CLEANUP_META):
        try:
            log_msg(f"[밈] 유튜브 게임·음악 자동 채널 영상 {cleanup_youtube()}개 지움")
            set_meta(YT_CLEANUP_META, _now())
        except Exception as e:
            log_msg(f"[밈] 유튜브 정리 실패: {short_err(e)}", "WARN")
    if YOUTUBE_API_KEY and not get_meta(YT_CHANNEL_META):
        try:
            log_msg(f"[밈] 유튜브 채널 이름 {fill_youtube_channels()}개 채움")
            set_meta(YT_CHANNEL_META, _now())
        except Exception as e:
            log_msg(f"[밈] 유튜브 채널 이름 채우기 실패: {short_err(e)}", "WARN")
    if YOUTUBE_API_KEY and not get_meta(YT_CATEGORY_META):
        try:
            log_msg(f"[밈] 유튜브 분류 {fill_youtube_categories()}개 채움")
            set_meta(YT_CATEGORY_META, _now())
        except Exception as e:
            log_msg(f"[밈] 유튜브 분류 채우기 실패: {short_err(e)}", "WARN")
    if YOUTUBE_API_KEY and not get_meta(YT_SHAPE_META):
        try:
            log_msg(f"[밈] 유튜브 세로 영상 {mark_youtube_shorts()}개 쇼츠로 표시")
            set_meta(YT_SHAPE_META, _now())
        except Exception as e:
            log_msg(f"[밈] 유튜브 쇼츠 표시 실패: {short_err(e)}", "WARN")
    if YOUTUBE_API_KEY and now_ts - _last_run[YT_SOURCE] >= YT_EVERY_SECONDS and community.enabled(YT_SOURCE):
        _last_run[YT_SOURCE] = now_ts
        _collect(YT_SOURCE, collect_youtube)
    if gemini.configured() and now_ts - _last_run['explain'] >= EXPLAIN_EVERY_SECONDS:
        _last_run['explain'] = now_ts
        _explain()
    if _configured():
        send_if_due()


def _resume():
    """다시 켜졌을 때 마지막으로 모은 때를 상태(STATUS_META)에서 되살림. 메모리에만 두면 배포할 때마다 모든 곳을 처음부터
    다시 모아, 디스크가 가장 바쁠 때 저장이 몰리고 사이트에도 필요 없는 요청을 보냄"""
    import community
    now, seen = time.time(), status()

    def last(keys):
        """이 가운데 가장 오래전에 모은 때 (모으다 만 곳이나 처음인 곳이 있으면 다시 모으게)"""
        times = []
        for key in keys:
            try:
                times.append(datetime.strptime(seen[key]['at'], '%Y-%m-%d %H:%M:%S').timestamp())
            except (KeyError, TypeError, ValueError):
                return 0.0
        return min(times + [now])

    regular = [s['key'] for s in DC_SOURCES if community.enabled(s['key'])] + ([OU_SOURCE] if community.enabled(OU_SOURCE) else [])
    _last_run.update({'dc': last(regular + ([FM_SOURCE] if MEMES_FMKOREA else [])) if regular else 0.0,
                      TREND_SOURCE: last([TREND_SOURCE]), YT_SOURCE: last([YT_SOURCE]), 'explain': last(['gemini'])})


def _run():
    last_prune = None
    time.sleep(START_WAIT_SECONDS)
    try:
        _resume()
    except Exception as e:
        log_msg(f"[밈] 마지막으로 모은 때를 읽지 못해 모두 다시 모음: {short_err(e)}", "WARN")
    while True:
        try:
            run_once()
            if last_prune != date.today():
                last_prune = date.today()
                prune()
        except Exception as e:
            log_msg(f"[밈] 실패: {short_err(e)}", "WARN")
        time.sleep(LOOP_SECONDS)


def start():
    if not MEMES:
        log_msg("[밈] MEMES=0 - 모으지 않음", "DEBUG")
        return False
    threading.Thread(target=_run, daemon=True).start()
    return True
