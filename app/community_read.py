"""커뮤니티 베스트의 읽는 화면: 글을 누를 때만 그 글 하나를 읽어 본문·사진 전부와 댓글을 돌려줌 (미리 읽어 두지 않음, 30분 기억).
- 본문은 HTML을 그대로 넘기지 않고 글자·사진·영상 조각(blocks)으로 바꿔 보냄. 화면은 글자를 모두 바꿔 써서(esc) 넣음
- 사진은 다른 사이트에서 바로 띄우지 못하게 막혀 있어(디시 등) 이 서버가 대신 받아 보여 줌 (정해 둔 사진 주소만)
- 댓글은 디시·오유는 따로 부르고(comments), 아카라이브·보배드림은 글 화면에 함께 있음. 인벤은 댓글을, 뽐뿌는 본문도 원문에서만"""
import re
import threading
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, quote, urlparse

import requests
from bs4 import BeautifulSoup, NavigableString

from community import UA, Blocked, fetch_page
from config import log_msg, short_err

# 읽을 수 있는 글 주소 (그 밖은 거절)
PAGE_HOSTS = {'gall.dcinside.com': 'dc', 'www.todayhumor.co.kr': 'ou', 'www.inven.co.kr': 'inven', 'arca.live': 'arca', 'www.bobaedream.co.kr': 'bobae'}
# 중계하는 사진 주소: 호스트 끝부분 → 보낼 Referer
IMAGE_HOSTS = {'.dcinside.co.kr': 'https://gall.dcinside.com/', '.dcinside.com': 'https://gall.dcinside.com/',
               '.todayhumor.co.kr': 'https://www.todayhumor.co.kr/', '.inven.co.kr': 'https://www.inven.co.kr/',
               '.arca.live': 'https://arca.live/', '.bobaedream.co.kr': 'https://www.bobaedream.co.kr/'}
IMAGE_MAX_BYTES = 15 * 1024 * 1024
MAX_BLOCKS = 600
MAX_IMAGES = 120
# 디시 댓글은 한 쪽 100개, 최근 것부터 이만큼
DC_COMMENT_PAGES = 3
CACHE_SECONDS = 30 * 60
CACHE_MAX = 200
KST = timezone(timedelta(hours=9))

_cache = {}
_lock = threading.Lock()


def page_kind(link):
    try:
        u = urlparse(link or '')
    except ValueError:
        return None
    return PAGE_HOSTS.get(u.hostname or '') if u.scheme in ('http', 'https') else None


def image_referer(url):
    try:
        u = urlparse(url or '')
    except ValueError:
        return None
    host = u.hostname or ''
    if u.scheme not in ('http', 'https') or not host:
        return None
    for suffix, referer in IMAGE_HOSTS.items():
        if host.endswith(suffix) or host == suffix[1:]:
            return referer
    return None


def proxied(url):
    return '/api/community-image?u=' + quote(url, safe='')


def _count(text):
    digits = re.sub(r'[^\d]', '', str(text or ''))
    return int(digits) if digits else None


def _abs(src, base='https:'):
    src = (src or '').strip()
    if src.startswith('//'):
        return base + src
    return src if src.startswith('http') else ''


def _text(soup, selector):
    tag = soup.select_one(selector)
    return ' '.join(tag.get_text(' ').split()) if tag else ''


# ==========================================
# 본문 → 조각
# ==========================================
SKIP_TAGS = {'script', 'style', 'noscript', 'template', 'button', 'input', 'select', 'textarea', 'svg', 'object', 'embed', 'head'}
BLOCK_TAGS = {'p', 'div', 'li', 'ul', 'ol', 'dl', 'dt', 'dd', 'tr', 'table', 'tbody', 'thead', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'blockquote',
              'pre', 'section', 'article', 'figure', 'figcaption', 'center', 'hr', 'form', 'details', 'summary'}
YOUTUBE_RE = re.compile(r'(?:youtube(?:-nocookie)?\.com/(?:embed/|shorts/|watch\?(?:[^"\s]*&)?v=)|youtu\.be/)([\w-]{11})')


def _image_src(img):
    src = img.get('data-original') if 'lazy' in (img.get('class') or []) else None
    return src or img.get('src') or img.get('data-src') or ''


def _video_block(tag):
    source = tag.select_one('source')
    src = _abs(tag.get('src') or tag.get('data-src') or (source.get('src') if source else ''))
    m = YOUTUBE_RE.search(src)
    if m:
        return {'yt': m.group(1)}
    # 디시·에펨 등은 다른 사이트에서 영상이 열리지 않음. 바깥에 올린 mp4만 바로 재생
    if tag.name == 'video' and src.startswith('https://') and not image_referer(src):
        return {'vid': src}
    return {'ext': 'video'}


def blocks_of(area, base='https:'):
    """본문 영역 → [{p: 글}, {img: 중계 주소}, {yt: 영상 번호}, {vid: 주소}, {ext: 'video'|'image'}]"""
    out, buf, images = [], [], [0]

    def flush():
        text = ' '.join(''.join(buf).split())
        buf.clear()
        if text:
            out.append({'p': text})

    def add(block):
        flush()
        if not ('ext' in block and out and out[-1] == block):   # 원문에서 볼 것이 이어지면 한 번만
            out.append(block)

    def walk(node):
        for child in node.children:
            if len(out) >= MAX_BLOCKS:
                return
            if isinstance(child, NavigableString):
                if type(child) is NavigableString:   # 주석 등은 뺌
                    buf.append(str(child))
                continue
            name = child.name
            if name in SKIP_TAGS:
                continue
            if name == 'br':
                flush()
            elif name == 'img':
                src = _abs(_image_src(child), base)
                if src and image_referer(src):
                    images[0] += 1
                    if images[0] <= MAX_IMAGES:
                        add({'img': proxied(src)})
                elif src.startswith('http'):
                    add({'ext': 'image'})
            elif name in ('video', 'iframe'):
                add(_video_block(child))
            elif name in BLOCK_TAGS:
                flush()
                walk(child)
                flush()
            else:
                walk(child)

    try:
        walk(area)
    except RecursionError:   # 닫지 않은 태그가 아주 깊게 쌓인 글
        buf.clear()
        out = [{'p': ' '.join(x.split())} for x in area.get_text('\n').split('\n') if x.strip()][:MAX_BLOCKS]
    flush()
    return out


def _body(blocks, votes=None, comments=None, author='', at='', cm=None, **more):
    return {'blocks': blocks, 'votes': votes, 'comments': comments, 'author': author, 'at': at, 'cm': cm, **more}


def _comment(author, at, text, depth=0, votes=None, writer=False, img=''):
    text = '\n'.join(' '.join(x.split()) for x in (text or '').split('\n')).strip()
    return {'a': author or '익명', 't': at, 'x': text, 'd': depth, 'v': votes or 0, 'w': writer, 'img': img} if text or img else None


def _lines(tag):
    """댓글 칸의 글자 (줄바꿈 유지)"""
    for br in tag.select('br'):
        br.replace_with('\n')
    return tag.get_text()


def _hm(text):
    """'2026-12-24 21:43:10'·'26.12.24 21:43'·'12.24 21:43:10' → '12.24 21:43'"""
    m = re.search(r'(\d{1,2})[.\-/](\d{1,2})(?:\s*\([월화수목금토일]\))?\s+(\d{1,2}):(\d{2})', text or '')
    return f'{int(m.group(1)):02d}.{int(m.group(2)):02d} {int(m.group(3)):02d}:{m.group(4)}' if m else ''


# ==========================================
# 사이트마다 글 읽기
# ==========================================
def parse_dc(html_text):
    soup = BeautifulSoup(html_text, 'html.parser')
    area = soup.select_one('.write_div')
    if not area:
        return None
    for clip in area.select('video[data-src]'):   # 디시 움짤은 GIF 주소가 data-src에
        clip.replace_with(soup.new_tag('img', src=clip['data-src']))
    for tail in area.select('.dc_app_footer, .imgwrap .txt, .og-div'):
        tail.decompose()
    blocks = []
    for b in blocks_of(area):
        if 'p' in b:
            # 앱에서 쓴 표시와, 실베 글 끝에 붙는 '출처: ○○ 갤러리 [원본 보기]'
            b['p'] = re.sub(r'\s*-\s*dc official App\s*', ' ', b['p']).strip()
            if not b['p'] or re.fullmatch(r'(?:출처\s*:\s*\S[^\[]{0,40}?)?\[원본 ?보기\]', b['p']) or re.fullmatch(r'출처\s*:\s*\S.{0,30}갤러리', b['p']):
                continue
        blocks.append(b)
    writer, date_tag, esno = soup.select_one('.gall_writer'), soup.select_one('.gallview_head .gall_date'), soup.select_one('#e_s_n_o')
    up, cm = soup.select_one('.up_num'), soup.select_one('.gall_comment')
    return _body(blocks, _count(up.get_text()) if up else None, _count(cm.get_text()) if cm else None,
                 author=(writer.get('data-nick') or '').strip() if writer else '', at=_hm(date_tag.get('title') or date_tag.get_text()) if date_tag else '',
                 _uid=(writer.get('data-uid') or '') if writer else '', _esno=esno.get('value') or '' if esno else '')


def parse_ou(html_text):
    soup = BeautifulSoup(html_text, 'html.parser')
    area = soup.select_one('.viewContent')
    if not area:
        return None
    ok, info = soup.select_one('.view_ok_nok'), soup.select_one('.writerInfoContents')
    info_text = info.get_text(' ') if info else ''
    cm = re.search(r'댓글\s*:\s*([\d,]+)', info_text)
    at = re.search(r'등록시간\s*:\s*([\d/]+\s+[\d:]+)', info_text)
    who = soup.select_one('#viewPageWriterNameSpan')
    # 베스트 글의 댓글은 원래 게시판 글에 달려 있어, 그 번호가 스크립트에 적혀 있음
    table, no = re.search(r'parent_table\s*=\s*"(\w+)"', html_text), re.search(r'parent_id\s*=\s*"(\d+)"', html_text)
    return _body(blocks_of(area, 'http:'), _count(ok.get_text()) if ok else None, _count(cm.group(1)) if cm else None,
                 author=(who.get('name') or '') if who else '', at=_hm(at.group(1)) if at else '',
                 _parent=(table.group(1), no.group(1)) if table and no else None)


def parse_inven(html_text):
    soup = BeautifulSoup(html_text, 'html.parser')
    area = soup.select_one('#powerbbsContent')
    if not area:
        return None
    return _body(blocks_of(area), _count(_text(soup, '.reqnum')), None, author=_text(soup, '.articleWriter'), at=_hm(_text(soup, '.articleDate')),
                 cm_outside=True)


def parse_arca(html_text):
    soup = BeautifulSoup(html_text, 'html.parser')
    area = soup.select_one('.article-content')
    if not area:
        return None
    heads = {h.get_text(strip=True): h.find_next_sibling(class_='body') for h in soup.select('.article-info .head')}
    number = lambda name: _count(heads[name].get_text()) if heads.get(name) else None
    when = lambda t: datetime.fromisoformat(t['datetime'].replace('Z', '+00:00')).astimezone(KST).strftime('%m.%d %H:%M') if t else ''
    author = _text(soup, '.article-head .user-info')
    cm = []
    for item in soup.select('.list-area .comment-item'):
        text, who, con = item.select_one('.message .text'), _text(item, '.user-info'), item.select_one('.message img.emoticon, .message .emoticon img')
        src = _abs(con.get('src')) if con else ''
        cm.append(_comment(who, when(item.select_one('time[datetime]')), _lines(text) if text else '', min(len(item.find_parents(class_='comment-wrapper')) - 1, 3),
                           writer=who == author, img=proxied(src) if src and image_referer(src) else ''))
    return _body(blocks_of(area), number('추천'), number('댓글'), author=author, at=when(soup.select_one('.article-info time[datetime]')), cm=[c for c in cm if c])


def parse_bobae(html_text):
    soup = BeautifulSoup(html_text, 'html.parser')
    area = soup.select_one('.bodyCont')
    if not area:
        return None
    head = _text(soup, '.countGroup')
    votes = re.search(r'추천\s*([\d,]+)', head)
    title = soup.select_one('.writerProfile .subject_len em')
    author = _text(soup, '.writerProfile .nickName') or _text(soup, '.writerProfile .author')
    cm = []
    for li in soup.select('#cmt_reply > li'):
        dd = li.select_one('dd[id^=small_cmt_]')
        good = li.select_one('.updownbox .first')
        depth = 1 if li.select_one('.ico_reply, .replyarrow') or 're' in (li.get('class') or []) else 0
        cm.append(_comment(_text(li, '.author'), _hm(_text(li, '.date')), _lines(dd) if dd else '', depth, _count(good.get_text()) if good else 0,
                           writer=bool(author) and _text(li, '.author') == author))
    return _body(blocks_of(area), _count(votes.group(1)) if votes else None, _count(title.get_text()) if title else None, author=author, at=_hm(head),
                 cm=[c for c in cm if c])


PARSERS = {'ou': parse_ou, 'inven': parse_inven, 'arca': parse_arca, 'bobae': parse_bobae}


def _fetch(link, kind):
    if kind == 'dc':
        import dcinside
        client = dcinside.create_client()
        try:
            res = client.get(link)
            if res.status_code >= 500:
                raise Exception(f'디시 서버 오류 {res.status_code}')
            res.encoding = 'utf-8'
            if dcinside._is_deleted_page(res):
                return {'deleted': True}
            data = parse_dc(res.text)
        finally:
            client.close()
    else:
        try:
            text = fetch_page(link)
        except Blocked:
            raise
        except Exception as e:
            if '응답 404' in str(e):
                return {'deleted': True}
            raise
        data = PARSERS[kind](text)
        if data is None and ('삭제' in text or '존재하지' in text):
            return {'deleted': True}
    if data is None:
        raise Exception('본문을 찾지 못함')
    return data


def _load(link):
    """글 하나 (30분 기억). 읽지 못하면 예외"""
    now = time.time()
    with _lock:
        hit = _cache.get(link)
        if hit and now - hit[0] < CACHE_SECONDS:
            return hit[1]
    data = _fetch(link, page_kind(link))
    with _lock:
        if len(_cache) >= CACHE_MAX:
            for key, _ in sorted(_cache.items(), key=lambda kv: kv[1][0])[:CACHE_MAX // 4]:
                _cache.pop(key, None)
        _cache[link] = (now, data)
    return data


def read(link):
    """{blocks, votes, comments, author, at, cm(함께 온 댓글, 없으면 None)} 또는 {deleted} / {error} / {outside}(원문에서만 읽는 곳)"""
    if not page_kind(link):
        return {'outside': True}
    try:
        data = _load(link)
    except Blocked:
        return {'error': '사이트가 열어 주지 않아요. 원문에서 봐 주세요.'}
    except Exception as e:
        log_msg(f"[커뮤니티 베스트] 글 읽기 실패 {link}: {short_err(e)}", "DEBUG")
        return {'error': '글을 읽지 못했어요.'}
    return {k: v for k, v in data.items() if not k.startswith('_')}


# ==========================================
# 댓글 (디시·오유는 따로 부름)
# ==========================================
def dc_comments(items, uid=''):
    """디시 댓글 API의 줄 → 화면에 보일 댓글 (광고·지운 댓글은 뺌)"""
    out = []
    for item in items or []:
        if str(item.get('no') or '0') == '0' or item.get('nicktype') == 'COMMENT_BOY' or str(item.get('del_yn')) == 'Y':
            continue
        box = BeautifulSoup(f"<div>{item.get('memo') or ''}</div>", 'html.parser').div
        con = box.select_one('img.written_dccon, video.written_dccon')
        src = _abs(con.get('src') or con.get('data-src')) if con else ''
        name, ip = (item.get('name') or '').strip() or '익명', (item.get('ip') or '').strip()
        text = re.sub(r'\s*-\s*dc App\s*$', '', _lines(box))
        out.append(_comment(f'{name}({ip})' if ip else name, _hm(item.get('reg_date')), text, 0 if str(item.get('depth') or '0') == '0' else 1,
                            writer=bool(uid) and item.get('user_id') == uid, img=proxied(src) if src and image_referer(src) else ''))
    return [c for c in out if c]


def _dc_comments(link, data):
    import dcinside
    q, path = parse_qs(urlparse(link).query), urlparse(link).path
    gallery, no = (q.get('id') or [''])[0], (q.get('no') or [''])[0]
    client = dcinside.create_client()

    def page(n):
        res = client.post(dcinside.COMMENT_URL, data={
            'id': gallery, 'no': no, 'cmt_id': gallery, 'cmt_no': no, 'focus_cno': '', 'focus_pno': '', 'e_s_n_o': data['_esno'], 'comment_page': n,
            'sort': 'D', 'prevCnt': '', 'board_type': '', '_GALLTYPE_': 'M' if path.startswith('/mgallery/') else 'G',
        }, headers={'X-Requested-With': 'XMLHttpRequest', 'Referer': link, 'Origin': dcinside.BASE_URL, 'Accept': 'application/json, text/javascript, */*; q=0.01'})
        if res.status_code != 200:
            raise Exception(f'댓글 응답 {res.status_code}')
        return res.json()
    try:
        first = page(1)
        pages, last, seen = [first], min(dcinside._comment_pages(first.get('pagination')), DC_COMMENT_PAGES), set()
        for n in range(2, last + 1):
            dcinside._pause()
            pages.append(page(n))
    finally:
        client.close()
    items = []
    for data_page in reversed(pages):   # 1쪽이 가장 최근이라 거꾸로 이어 오래된 것부터
        for item in data_page.get('comments') or []:
            if item.get('no') not in seen:
                seen.add(item.get('no'))
                items.append(item)
    return dc_comments(items, data.get('_uid')), _count(first.get('total_cnt')) or 0


def ou_comments(memos, writer=''):
    out = []
    for m in memos or []:
        if str(m.get('is_system')) == 'True' or str(m.get('is_del')) == 'True':
            continue
        text = _lines(BeautifulSoup(f"<div>{m.get('memo') or ''}</div>", 'html.parser').div).replace('\xa0', ' ')
        out.append(_comment(m.get('name'), _hm((m.get('date') or '')[5:]), text, 0 if str(m.get('parent_memo_no') or '0') == '0' else 1, _count(m.get('ok')),
                            writer=bool(writer) and m.get('name') == writer))
    return [c for c in out if c]


def _ou_comments(link, data):
    table, no = data['_parent']
    res = requests.get('https://www.todayhumor.co.kr/board/ajax_memo_list.php', params={'parent_table': table, 'parent_id': no, 'last_memo_no': 0, 'get_all_memo': 'Y'},
                       headers={'User-Agent': UA, 'Referer': link, 'X-Requested-With': 'XMLHttpRequest'}, timeout=(10, 20))
    if res.status_code != 200:
        raise Exception(f'댓글 응답 {res.status_code}')
    out = ou_comments(res.json().get('memos'), data.get('author'))
    return out, len(out)


def comments(link):
    """{cm: [{a 이름, t 시각, x 글, d 깊이, v 추천, w 글쓴이, img}], total(사이트가 센 수)} 또는 {error}"""
    kind = page_kind(link)
    if kind not in ('dc', 'ou'):
        return {'error': '댓글은 원문에서 볼 수 있어요.'}
    try:
        data = _load(link)
        if data.get('deleted'):
            return {'cm': [], 'total': 0}
        if '_cm' not in data:
            if kind == 'dc' and not data.get('_esno') or kind == 'ou' and not data.get('_parent'):
                raise Exception('댓글 번호를 찾지 못함')
            data['_cm'] = (_dc_comments if kind == 'dc' else _ou_comments)(link, data)
        cm, total = data['_cm']
        return {'cm': cm, 'total': max(total, len(cm))}
    except Exception as e:
        log_msg(f"[커뮤니티 베스트] 댓글 읽기 실패 {link}: {short_err(e)}", "DEBUG")
        return {'error': '댓글을 읽지 못했어요.'}


# ==========================================
# 사진 중계
# ==========================================
def sniff_image(body):
    """내용 앞부분으로 사진 형식 (디시는 application/octet-stream으로 보냄)"""
    if body[:3] == b'\xff\xd8\xff':
        return 'image/jpeg'
    if body[:8] == b'\x89PNG\r\n\x1a\n':
        return 'image/png'
    if body[:4] == b'GIF8':
        return 'image/gif'
    if body[:4] == b'RIFF' and body[8:12] == b'WEBP':
        return 'image/webp'
    return None


def fetch_image(url):
    """정해 둔 사진 주소만 원래 사이트에서 연 것처럼 받아 (내용, 형식). 아니면 None"""
    referer = image_referer(url)
    if not referer:
        return None
    try:
        res = requests.get(url, headers={'User-Agent': UA, 'Referer': referer, 'Accept': 'image/avif,image/webp,image/*,*/*;q=0.8'},
                           timeout=(10, 30), stream=True, allow_redirects=False)
        if res.status_code != 200:
            return None
        body = bytearray()
        for chunk in res.iter_content(64 * 1024):
            body += chunk
            if len(body) > IMAGE_MAX_BYTES:
                return None
        # 형식은 내용으로 정함 (svg 등 그림이 아닌 것은 보내지 않음)
        ctype = sniff_image(bytes(body[:16]))
        return (bytes(body), ctype) if ctype else None
    except Exception as e:
        log_msg(f"[커뮤니티 베스트] 사진 받기 실패: {short_err(e)}", "DEBUG")
        return None
