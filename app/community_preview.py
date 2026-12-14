"""커뮤니티 베스트 미리보기: 글을 누를 때만 그 글 하나를 읽어 사진 몇 장·본문 앞부분·추천·댓글 수를 돌려줌.
사진은 다른 사이트에서 바로 띄우지 못하게 막혀 있어(디시) 이 서버가 대신 받아 보여 줌 (정해 둔 사진 주소만)."""
import re
import threading
import time
from urllib.parse import quote, urlparse

import requests
from bs4 import BeautifulSoup

from config import log_msg, short_err

# 미리보기로 읽는 글 주소 (그 밖은 거절)
PAGE_HOSTS = {'gall.dcinside.com': 'dc', 'www.todayhumor.co.kr': 'ou'}
# 중계하는 사진 주소: 호스트 끝부분 → 보낼 Referer
IMAGE_HOSTS = {'.dcinside.co.kr': 'https://gall.dcinside.com/', '.dcinside.com': 'https://gall.dcinside.com/',
               '.todayhumor.co.kr': 'https://www.todayhumor.co.kr/'}
IMAGE_MAX_BYTES = 10 * 1024 * 1024
PREVIEW_IMAGES = 3
TEXT_MAX = 260
CACHE_SECONDS = 30 * 60
CACHE_MAX = 300
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'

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


def _text(area):
    lines = [' '.join(x.split()) for x in area.get_text('\n').split('\n')]
    text = ' '.join(x for x in lines if x)
    return text[:TEXT_MAX] + ('…' if len(text) > TEXT_MAX else '')


def _count(text):
    digits = re.sub(r'[^\d]', '', str(text or ''))
    return int(digits) if digits else None


def _abs(src, base='https:'):
    src = (src or '').strip()
    if src.startswith('//'):
        return base + src
    return src if src.startswith('http') else ''


def parse_dc(html_text):
    soup = BeautifulSoup(html_text, 'html.parser')
    area = soup.select_one('.write_div')
    if not area:
        return None
    for clip in area.select('video[data-src]'):   # 디시 움짤은 GIF 주소가 data-src에
        clip.replace_with(soup.new_tag('img', src=clip['data-src']))
    images = []
    for img in area.select('img'):
        src = img.get('data-original') if 'lazy' in (img.get('class') or []) else img.get('src')
        src = _abs(src or img.get('src'))
        if src and image_referer(src):
            images.append(src)
    up, cm = soup.select_one('.up_num'), soup.select_one('.gall_comment')
    for tail in area.select('.dc_app_footer, .imgwrap .txt, .og-div'):
        tail.decompose()
    text = re.sub(r'\s*-\s*dc official App\s*', ' ', _text(area))
    # 실베 글 끝에 붙는 '출처: ○○ 갤러리 [원본 보기]'
    text = re.sub(r'\s*출처\s*:\s*\S[^\[]{0,40}?\[원본 보기\]\s*', ' ', text).strip()
    return {'text': text, 'images': images, 'videos': len(area.select('video, iframe, embed')),
            'votes': _count(up.get_text()) if up else None, 'comments': _count(cm.get_text()) if cm else None}


def parse_ou(html_text):
    soup = BeautifulSoup(html_text, 'html.parser')
    area = soup.select_one('.viewContent')
    if not area:
        return None
    images = [s for s in (_abs(i.get('src'), 'http:') for i in area.select('img')) if s and image_referer(s)]
    ok = soup.select_one('.view_ok_nok')
    info = soup.select_one('.writerInfoContents')
    cm = re.search(r'댓글\s*:\s*([\d,]+)', info.get_text(' ')) if info else None
    return {'text': _text(area), 'images': images, 'videos': len(area.select('video, iframe, embed')),
            'votes': _count(ok.get_text()) if ok else None, 'comments': _count(cm.group(1)) if cm else None}


def _fetch(link, kind):
    if kind == 'dc':
        import dcinside
        client = dcinside.create_client()
        try:
            res = dcinside._open(client, link)
            if dcinside._is_deleted_page(res):
                return {'deleted': True}
            data = parse_dc(res.text)
        finally:
            client.close()
    else:
        res = requests.get(link, headers={'User-Agent': UA, 'Accept-Language': 'ko-KR,ko;q=0.9'}, timeout=(10, 20))
        if res.status_code == 404:
            return {'deleted': True}
        if res.status_code != 200:
            raise Exception(f"응답 {res.status_code}")
        res.encoding = 'utf-8'
        data = parse_ou(res.text)
        if data is None and ('삭제' in res.text or '존재하지' in res.text):
            return {'deleted': True}
    if data is None:
        raise Exception('본문을 찾지 못함')
    return data


def preview(link):
    """{text, images(중계 주소, 3장까지), image_total, videos, votes, comments} 또는 {deleted} / {error}"""
    kind = page_kind(link)
    if not kind:
        return {'error': '미리보기를 지원하지 않는 주소'}
    now = time.time()
    with _lock:
        hit = _cache.get(link)
        if hit and now - hit[0] < CACHE_SECONDS:
            return hit[1]
    try:
        data = _fetch(link, kind)
    except Exception as e:
        log_msg(f"[커뮤니티 베스트] 미리보기 실패 {link}: {short_err(e)}", "DEBUG")
        return {'error': '글을 읽지 못했어요'}
    if not data.get('deleted'):
        data = {**data, 'image_total': len(data['images']), 'images': [proxied(u) for u in data['images'][:PREVIEW_IMAGES]]}
    with _lock:
        if len(_cache) >= CACHE_MAX:
            for key, _ in sorted(_cache.items(), key=lambda kv: kv[1][0])[:CACHE_MAX // 4]:
                _cache.pop(key, None)
        _cache[link] = (now, data)
    return data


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
        body = b''
        for chunk in res.iter_content(64 * 1024):
            body += chunk
            if len(body) > IMAGE_MAX_BYTES:
                return None
        # 형식은 내용으로 정함 (svg 등 그림이 아닌 것은 보내지 않음)
        ctype = sniff_image(body)
        return (body, ctype) if ctype else None
    except Exception as e:
        log_msg(f"[커뮤니티 베스트] 사진 받기 실패: {short_err(e)}", "DEBUG")
        return None
