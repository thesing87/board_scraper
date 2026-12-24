"""동영상(/videos/, 관리자 전용): 로그인 쿠키가 있어야 목록·영상이 열리고, 폴더 밖 경로는 거부, Range로 원하는 위치부터,
재생 못 하는 형식은 내려받기만, 자막 변환, 이어 보기 저장, 화면에서 재생·이어 보기·다음 영상, 메뉴는 관리자 기기에만

시험용 영상(H.264 MP4·MKV, MPEG-4 AVI)은 tests/fixtures/videos/에 두거나 VIDEO_FIXTURES 환경변수로 폴더를 지정
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import board_admin
import common
from common import ROOT, TESTS_DIR
import tempfile, threading, time, socket, json, shutil, urllib.request, urllib.error, urllib.parse

FIX = os.environ.get('VIDEO_FIXTURES') or os.path.join(TESTS_DIR, 'fixtures', 'videos')
VIDEOS = tempfile.mkdtemp()
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', VIDEOS_DIR=VIDEOS)
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, videos
from selenium.webdriver import Chrome
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.chrome.options import Options

os.makedirs(os.path.join(VIDEOS, '드라마', '1부'))
shutil.copy(os.path.join(FIX, 's.mp4'), os.path.join(VIDEOS, '드라마', '01화.mp4'))
shutil.copy(os.path.join(FIX, 's.mp4'), os.path.join(VIDEOS, '드라마', '02화.mp4'))
shutil.copy(os.path.join(FIX, 's.mkv'), os.path.join(VIDEOS, '드라마', '03화.mkv'))
shutil.copy(os.path.join(FIX, 's.avi'), os.path.join(VIDEOS, '드라마', '04화.avi'))
# MP4지만 화면이 MPEG-4 Part 2(DivX 계열)라 브라우저가 화면을 못 푸는 영상
shutil.copy(os.path.join(FIX, 'mpeg4.mp4'), os.path.join(VIDEOS, '드라마', '05화.mp4'))
os.makedirs(os.path.join(VIDEOS, '짧은', '하위'))
shutil.copy(os.path.join(FIX, 's.mp4'), os.path.join(VIDEOS, '짧은', '하위', 'a.mp4'))
open(os.path.join(VIDEOS, '드라마', 'note.txt'), 'w').write('x')
open(os.path.join(VIDEOS, '드라마', '01화.srt'), 'w', encoding='utf-8').write('1\n00:00:01,000 --> 00:00:03,500\n안녕하세요\n\n2\n00:00:04,000 --> 00:00:05,000\n두 번째\n')
open(os.path.join(VIDEOS, '드라마', '02화.smi'), 'w', encoding='cp949').write(
    '<SAMI><BODY><SYNC Start=1000><P Class=KRCC>첫 줄<br>둘째 줄<SYNC Start=3000><P Class=KRCC>&nbsp;<SYNC Start=4000><P Class=KRCC>끝</BODY></SAMI>')
os.makedirs(os.path.join(VIDEOS, '@eaDir'))
open(os.path.join(os.path.dirname(VIDEOS), 'secret.mp4'), 'wb').write(b'x')

storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
cookie = ''
q = urllib.parse.quote

def req(path, body=None, raw=False, headers=None):
    r = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None,
                               method='POST' if body is not None else 'GET',
                               headers={'Content-Type': 'application/json', 'Cookie': cookie, **(headers or {})})
    try:
        with urllib.request.urlopen(r) as res:
            data = res.read()
            return res.status, (data if raw else json.loads(data)), res.headers
    except urllib.error.HTTPError as e:
        data = e.read()
        return e.code, (data if raw or not data else json.loads(data)), e.headers

# ---- 로그인 없으면 거부
assert req('/api/videos/list?p=')[0] == 401
assert req(f'/api/videos/file?p={q("드라마/01화.mp4")}', raw=True)[0] == 401
assert req('/api/videos/session', {'password': 'wrong'})[0] == 401
web_server._clear_auth_failures('127.0.0.1')
# 동영상은 관리자(또는 '동영상' 기능을 받은 회원)의 아이디 로그인 쿠키로 봐요 (관리자 암호·따로 받는 쿠키는 없음)
cookie = 'board_session=' + common.owner_login()
assert req('/api/videos/session', {})[0] == 200

# ---- 목록: 폴더·영상(이름순), 재생 가능 여부, 자막 여부, 숨김 폴더·영상 아닌 파일 제외
code, body, _ = req(f'/api/videos/list?p={q("드라마")}')
assert [d['name'] for d in body['dirs']] == ['1부']
vs = {v['name']: v for v in body['videos']}
assert list(vs) == ['01화', '02화', '03화', '04화', '05화'], list(vs)
# 모두 재생 화면으로 열림 (AVI 등은 재생 화면에서 변환 안내). 변환 필요 여부: AVI는 확실, MP4는 열어 봐야 앎
assert [vs[n]['playable'] for n in vs] == [True] * 5
assert vs['04화']['convert'] is True and vs['01화']['convert'] in (None, False) and not vs['04화']['converted']
assert vs['01화']['subtitle'] and vs['02화']['subtitle'] and not vs['03화']['subtitle']
assert [d['name'] for d in req('/api/videos/list?p=')[1]['dirs']] == ['드라마', '짧은']
# 폴더 칸에 모아 보여 줄 영상: 재생되는 형식 먼저 4개까지, 폴더에 영상이 없으면 하위 폴더에서
code, body, _ = req('/api/videos/samples?p=')
assert body['samples'] == {'드라마': ['드라마/01화.mp4', '드라마/02화.mp4', '드라마/03화.mkv', '드라마/05화.mp4'],
                           '짧은': ['짧은/하위/a.mp4']}, body
assert req(f'/api/videos/samples?p={q("드라마")}')[1]['samples'] == {'드라마/1부': []}
assert req(f'/api/videos/samples?p={q("없음")}')[0] == 404
# 검색: 동영상 폴더 전체에서 이름·폴더에 낱말이 모두 들어간 영상, 이름에 들어간 것 먼저
code, body, _ = req(f'/api/videos/search?q={q("드라마 05")}')
assert code == 200 and [v['path'] for v in body['videos']] == ['드라마/05화.mp4'] and body['total'] == 1, body
body = req(f'/api/videos/search?q={q("화")}')[1]
assert body['total'] == 5 and all(v['folder'] == '드라마' and 'convert' in v for v in body['videos']), body
assert [v['path'] for v in req(f'/api/videos/search?q={q("하위")}')[1]['videos']] == ['짧은/하위/a.mp4']   # 폴더 이름으로도
assert req('/api/videos/search?q=')[1]['total'] == 0
# 최근 추가: 폴더 전체 영상을 들어온 시각이 최근인 것부터
body = req('/api/videos/latest')[1]
assert sorted(v['path'] for v in body['videos']) == sorted(['드라마/01화.mp4', '드라마/02화.mp4', '드라마/03화.mkv', '드라마/04화.avi',
                                                              '드라마/05화.mp4', '짧은/하위/a.mp4']), body
assert all(v['added'] for v in body['videos'])
assert req(f'/api/videos/list?p={q("../")}')[0] == 404

# ---- 파일: 전체·Range·끝 부분·범위 밖, 내려받기, 폴더 밖 거부
size = os.path.getsize(os.path.join(VIDEOS, '드라마', '01화.mp4'))
full = open(os.path.join(VIDEOS, '드라마', '01화.mp4'), 'rb').read()
code, data, h = req(f'/api/videos/file?p={q("드라마/01화.mp4")}', raw=True)
assert code == 200 and data == full and h['Content-Type'] == 'video/mp4' and h['Accept-Ranges'] == 'bytes'
code, data, h = req(f'/api/videos/file?p={q("드라마/01화.mp4")}', raw=True, headers={'Range': 'bytes=100-199'})
assert code == 206 and data == full[100:200] and h['Content-Range'] == f'bytes 100-199/{size}'
code, data, h = req(f'/api/videos/file?p={q("드라마/01화.mp4")}', raw=True, headers={'Range': 'bytes=1000-'})
assert code == 206 and data == full[1000:]
code, data, h = req(f'/api/videos/file?p={q("드라마/01화.mp4")}', raw=True, headers={'Range': 'bytes=-50'})
assert code == 206 and data == full[-50:]
assert req(f'/api/videos/file?p={q("드라마/01화.mp4")}', raw=True, headers={'Range': f'bytes={size + 10}-'})[0] == 416
code, data, h = req(f'/api/videos/file?p={q("드라마/04화.avi")}&download=1', raw=True)
assert code == 200 and 'attachment' in h['Content-Disposition'] and q('04화.avi') in h['Content-Disposition']
for bad in ('../secret.mp4', '드라마/note.txt', '드라마', '@eaDir/x.mp4'):
    assert req(f'/api/videos/file?p={q(bad)}', raw=True)[0] == 404, bad

# ---- 자막: srt·smi → WebVTT
code, data, h = req(f'/api/videos/subs?p={q("드라마/01화.mp4")}', raw=True)
vtt = data.decode()
assert code == 200 and h['Content-Type'].startswith('text/vtt') and vtt.startswith('WEBVTT') and '00:00:01.000 --> 00:00:03.500' in vtt and '안녕하세요' in vtt
vtt = req(f'/api/videos/subs?p={q("드라마/02화.mp4")}', raw=True)[1].decode()
assert '00:00:01.000 --> 00:00:03.000\n첫 줄\n둘째 줄' in vtt and '00:00:04.000 --> 00:00:09.000\n끝' in vtt, vtt
assert req(f'/api/videos/subs?p={q("드라마/03화.mkv")}', raw=True)[0] == 404

# ---- 이어 보기 저장·검사
assert req('/api/videos/progress', {'path': '드라마/01화.mp4', 'position': 12.5, 'duration': 40})[0] == 200
for bad in ({'path': '드라마/01화.mp4', 'position': 99, 'duration': 40}, {'path': '../secret.mp4', 'position': 1, 'duration': 40},
            {'path': '드라마/01화.mp4', 'position': '1', 'duration': 40}):
    assert req('/api/videos/progress', bad)[0] in (400, 404), bad
assert req(f'/api/videos/list?p={q("드라마")}')[1]['videos'][0]['progress']['position'] == 12.5
assert [r['name'] for r in req('/api/videos/list?p=')[1]['recent']] == ['01화']
# ---- 즐겨찾기: 넣고 빼기, 목록·검색에 표시, 모아보기(최근에 넣은 것부터), 즐겨찾기만 랜덤 (변환이 필요한 영상은 뺌)
assert req('/api/videos/favorites')[1]['videos'] == [] and req('/api/videos/list?p=')[1]['favorite_count'] == 0
for p in ('드라마/02화.mp4', '드라마/04화.avi', '짧은/하위/a.mp4'):
    assert req('/api/videos/favorite', {'path': p, 'on': True})[0] == 200
    time.sleep(1.05)   # 넣은 시각(초 단위) 순서를 가리려고
code, data, _ = req('/api/videos/favorite', {'path': '드라마/02화.mp4', 'on': True})   # 두 번 넣어도 하나
assert code == 200 and data['count'] == 3, data
for bad in ({'path': '../secret.mp4', 'on': True}, {'path': '드라마/없음.mp4', 'on': True}, {'path': '드라마/01화.mp4', 'on': 1}, {'path': 3, 'on': True}):
    assert req('/api/videos/favorite', bad)[0] in (400, 404), bad
assert [v['path'] for v in req('/api/videos/favorites')[1]['videos']] == ['짧은/하위/a.mp4', '드라마/04화.avi', '드라마/02화.mp4']
fav_list = req(f'/api/videos/list?p={q("드라마")}')[1]
assert {v['name']: v['favorite'] for v in fav_list['videos']} == {'01화': False, '02화': True, '03화': False, '04화': True, '05화': False}
assert fav_list['favorite_count'] == 3
assert req(f'/api/videos/search?q={q("02")}')[1]['videos'][0]['favorite'] is True
assert sorted(v['path'] for v in req('/api/videos/random?fav=1')[1]['videos']) == ['드라마/02화.mp4', '짧은/하위/a.mp4']
code, data, _ = req('/api/videos/favorite', {'path': '드라마/04화.avi', 'on': False})
assert code == 200 and data['count'] == 2 and [v['name'] for v in req('/api/videos/favorites')[1]['videos']] == ['a', '02화']
# 지워진 영상은 모아보기에서 빠짐
assert req('/api/videos/favorite', {'path': '드라마/03화.mkv', 'on': True})[0] == 200
os.rename(os.path.join(VIDEOS, '드라마', '03화.mkv'), os.path.join(VIDEOS, '드라마', '03화.bak'))
assert '드라마/03화.mkv' not in [v['path'] for v in videos.favorites()]
os.rename(os.path.join(VIDEOS, '드라마', '03화.bak'), os.path.join(VIDEOS, '드라마', '03화.mkv'))
assert req('/api/videos/favorite', {'path': '드라마/03화.mkv', 'on': False})[0] == 200
# ---- 조회수: 1회씩, 같은 영상은 30분 안에 다시 세지 않음, 목록에 views, 맨 위 폴더에 많이 본 영상 (많은 순)
assert req('/api/videos/view', {'path': '드라마/02화.mp4'})[1]['views'] == 1
assert req('/api/videos/view', {'path': '드라마/02화.mp4'})[1]['views'] == 1      # 30분 안: 그대로
now = time.time()
assert videos.add_view('드라마/02화.mp4', now + 31 * 60) == 2 and videos.add_view('드라마/02화.mp4', now + 40 * 60) == 2
assert videos.add_view('드라마/02화.mp4', now + 62 * 60) == 3
assert req('/api/videos/view', {'path': '짧은/하위/a.mp4'})[1]['views'] == 1
for bad in ({'path': '../secret.mp4'}, {'path': '드라마/없음.mp4'}, {'path': 3}):
    assert req('/api/videos/view', bad)[0] in (400, 404), bad
assert {v['name']: v['views'] for v in req(f'/api/videos/list?p={q("드라마")}')[1]['videos']} == {'01화': 0, '02화': 3, '03화': 0, '04화': 0, '05화': 0}
assert [(v['name'], v['views']) for v in req('/api/videos/list?p=')[1]['popular']] == [('02화', 3), ('a', 1)]
assert 'popular' not in req(f'/api/videos/list?p={q("드라마")}')[1]
assert req(f'/api/videos/search?q={q("02")}')[1]['videos'][0]['views'] == 3
# ---- 모든 영상 정렬: 이름(가나다·역순)·많이 본·크기, 한 쪽씩
names = lambda r: [v['name'] for v in r[1]['videos']]
r = req('/api/videos/all?sort=name&offset=0&limit=100')
assert names(r)[:5] == ['01화', '02화', '03화', '04화', '05화'] and 'a' in names(r) and r[1]['total'] == len(names(r)), names(r)
total_all = r[1]['total']
assert names(req('/api/videos/all?sort=name&dir=desc&limit=100'))[-1] == '01화'
assert names(req('/api/videos/all?sort=views&dir=desc&limit=2')) == ['02화', 'a']          # 3회, 1회
assert names(req('/api/videos/all?sort=views&dir=asc&limit=100'))[-2:] == ['a', '02화']
page2 = req('/api/videos/all?sort=name&offset=2&limit=2')[1]
assert [v['name'] for v in page2['videos']] == ['03화', '04화'] and page2['total'] == total_all and page2['offset'] == 2
sizes = [v['size'] for v in req('/api/videos/all?sort=size&dir=desc&limit=100')[1]['videos']]
assert sizes == sorted(sizes, reverse=True)
assert req(f'/api/videos/all?sort={q("없음")}')[0] == 200 and req('/api/videos/all?offset=x')[0] == 400
assert 'added' in req(f'/api/videos/list?p={q("드라마")}')[1]['videos'][0]
print('API OK')

# ---- 화면
o = Options()
for a in ['--headless=new', '--window-size=1280,900', '--autoplay-policy=no-user-gesture-required', '--mute-audio']:
    o.add_argument(a)
d = Chrome(options=o)
# 대시보드는 로그인해야 들어옴 (web_server.py SITE_LOCKED_PAGES). 처음엔 동영상 기능이 없는 회원으로
common.member_login(d, BASE, 'member1', ['ev'])
js = d.execute_script
try:
    # 동영상을 볼 수 없는 회원이면 메뉴에 없고, 페이지로 바로 오면 로그인 화면 ('아이디로 로그인' 링크, 암호 칸은 없음)
    d.get(BASE + '/'); time.sleep(1)
    assert 'videos' not in js("return [...document.querySelectorAll('.site-nav [data-nav]')].map(a => a.dataset.nav)")
    d.get(BASE + '/videos/'); time.sleep(1.2)
    assert not js("return document.getElementById('login').hidden")
    assert not js("return !!document.querySelector('.site-share-btn')")    # 공유 버튼 없음
    assert not js("return !!document.getElementById('login-password')")
    assert js("return document.querySelector('#login a[data-relogin]').getAttribute('href')") == '/board/?next=/videos/'
    # 관리자 기기로 (아이디로 로그인한 쿠키) → 바로 목록
    d.delete_all_cookies()
    js("localStorage.setItem('admin_token', arguments[0])", board_admin(d, BASE))
    d.get(BASE + '/videos/'); time.sleep(1.5)
    assert js("return document.getElementById('login').hidden") and js("return [...document.querySelectorAll('#folders .tile-name')].map(e => e.textContent)") == ['드라마', '짧은']
    d.get(BASE + '/'); time.sleep(1)
    # 관리자 기기여도 숨은 메뉴: 대시보드 제목을 5번 눌러야 보임
    assert 'videos' not in js("return [...document.querySelectorAll('.site-nav [data-nav]')].map(a => a.dataset.nav)")
    for _ in range(5):
        js("document.querySelector('.site-top-brand h1').click()")
    assert 'videos' in js("return [...document.querySelectorAll('.site-nav [data-nav]')].map(a => a.dataset.nav)")

    # 최상위 목록: 폴더 칸에 안의 영상 썸네일을 작게 모아 보여 줌 (4장은 2×2, 1장은 그대로)
    d.get(BASE + '/videos/'); time.sleep(2)
    mosaics = js("return [...document.querySelectorAll('#folders .tile')].map(t => [t.querySelector('.tile-name').textContent, t.querySelector('.mosaic').className, t.querySelectorAll('.mosaic img').length, t.querySelector('.folder-label').textContent])")
    # (이 시험 환경에는 ffmpeg가 없어 썸네일 그림은 비지만, 모음 칸 수와 표시는 그대로)
    assert mosaics[0] == ['드라마', 'mosaic is-4', 4, '폴더'] and mosaics[1][:2] == ['짧은', 'mosaic'] and mosaics[1][3] == '영상 1개', mosaics
    # 많이 본 영상 줄: 조회수 많은 순, 1·2위 표시, 아래 줄에 조회수
    assert not js("return document.getElementById('popular').hidden")
    assert js("return [...document.querySelectorAll('#popular-list .tile')].map(t => [t.querySelector('.tile-name').textContent, t.querySelector('.tag-rank') && t.querySelector('.tag-rank').textContent, t.querySelector('.tile-sub').textContent])") == [
        ['02화', '1위', '드라마 · 조회 3회'], ['a', '2위', '짧은/하위 · 조회 1회']]
    # 최근 추가 줄 (맨 위 폴더에서만)
    assert not js("return document.getElementById('latest').hidden") and js("return document.querySelectorAll('#latest-list .tile').length") == 6
    assert '분 전' in js("return document.querySelector('#latest-list .tile-sub').textContent"),js("return document.querySelector('#latest-list .tile-sub').textContent")
    # 검색: 쓰는 대로 결과, 지우면 목록으로
    js("const i = document.getElementById('vsearch-input'); i.value = '05'; i.dispatchEvent(new Event('input'))"); time.sleep(1.2)
    assert not js("return document.getElementById('search-results').hidden") and js("return document.getElementById('library-view').hidden")
    assert js("return [...document.querySelectorAll('#search-list .tile-name')].map(e => e.textContent)") == ['05화']
    assert '영상 1개' in js("return document.getElementById('search-count').textContent")
    js("document.getElementById('vsearch-clear').click()"); time.sleep(.5)
    assert js("return document.getElementById('search-results').hidden") and not js("return document.getElementById('library-view').hidden")
    js("const i = document.getElementById('vsearch-input'); i.value = '없는이름'; i.dispatchEvent(new Event('input'))"); time.sleep(1.2)
    assert '없습니다' in js("return document.getElementById('search-count').textContent")
    js("document.getElementById('vsearch-clear').click()"); time.sleep(.3)
    d.get(BASE + '/videos/#d=' + q('드라마')); time.sleep(1.5)
    assert js("return document.getElementById('latest').hidden") and js("return document.getElementById('popular').hidden")      # 하위 폴더에서는 없음
    assert js("return [...document.querySelectorAll('#videos .tile-sub')].map(e => e.textContent)")[1].endswith(' · 조회 3회')
    assert '조회' not in js("return document.querySelector('#videos .tile-sub').textContent")
    d.get(BASE + '/videos/#d=' + q('드라마')); time.sleep(1.5)
    tiles = js("return [...document.querySelectorAll('#videos .tile')].map(t => [t.querySelector('.tile-name').textContent, t.classList.contains('is-unplayable'), t.getAttribute('href')])")
    assert [t[0] for t in tiles] == ['01화', '02화', '03화', '04화', '05화'] and tiles[3][1] and tiles[3][2].startswith('#v='), tiles
    assert '변환 필요' in js("return document.querySelectorAll('#videos .tile')[3].textContent")
    # 폴더에 변환이 필요한 영상이 있으면 '모두 자동 변환' 막대
    assert not js("return document.getElementById('conv-bar').hidden") and '영상 1개' in js("return document.getElementById('conv-bar-text').textContent")
    assert '0:12 / 0:40' in js("return document.querySelector('#videos .tile').textContent")
    # 재생: 이어 보기 위치에서 시작, 자막 트랙
    js("document.querySelector('#videos .tile').click()"); time.sleep(3)
    assert not js("return document.getElementById('player').hidden")
    assert js("return document.getElementById('video').currentTime") >= 12, js("return document.getElementById('video').currentTime")
    assert '0:12부터' in js("return document.getElementById('resume-text').textContent")
    assert js("return document.querySelector('#video track').src").endswith(urllib.parse.quote('드라마/01화.mp4', safe=''))
    assert js("return document.getElementById('video').error") is None
    # 제목 옆 조회수 (안 본 영상은 없음), 기본 조작 막대 대신 아래 조작 줄
    assert js("return document.getElementById('player-views').textContent") == ''
    assert not js("return document.getElementById('video').controls")
    assert js("return document.getElementById('p-time').textContent").endswith(' / 0:40')
    # 재생 단추·Space로 재생·일시정지
    js("document.getElementById('video').pause()"); time.sleep(.3)
    d.find_element(By.ID, 'play-btn').click(); time.sleep(.6)
    assert not js("return document.getElementById('video').paused") and js("return document.getElementById('player').classList.contains('is-playing-now')")
    ActionChains(d).send_keys(' ').perform(); time.sleep(.4)
    assert js("return document.getElementById('video').paused")
    # 재생바: 막대 위아래 넉넉한 곳을 눌러도 그 위치로 (가로 75% → 30초), 마우스를 올리면 그 위치 시간
    sb = d.find_element(By.ID, 'seekbar')
    track = d.find_element(By.CSS_SELECTOR, '#seekbar .sb-track')
    tw = track.size['width']
    assert sb.size['height'] >= 28 and track.size['height'] >= 8, (sb.size, track.size)
    off_x = round(tw * 0.75 - tw / 2) + (track.location['x'] - sb.location['x']) + tw // 2 - sb.size['width'] // 2
    ActionChains(d).move_to_element_with_offset(sb, off_x, -11).perform(); time.sleep(.3)
    assert js("return document.getElementById('sb-tip').textContent") in ('0:29', '0:30'),js("return document.getElementById('sb-tip').textContent")
    ActionChains(d).click().perform(); time.sleep(.8)
    assert abs(js("return document.getElementById('video').currentTime") - 30) < 0.8, js("return document.getElementById('video').currentTime")
    assert js("return document.getElementById('p-time').textContent")[:4] in ('0:29', '0:30'), js("return document.getElementById('p-time').textContent")
    # 끌어서 옮기기 (25% → 10초)
    ActionChains(d).move_to_element_with_offset(sb, off_x, 0).click_and_hold().move_by_offset(-round(tw * 0.5), 0).release().perform(); time.sleep(.8)
    assert abs(js("return document.getElementById('video').currentTime") - 10) < 0.8, js("return document.getElementById('video').currentTime")
    # 재생 속도 창: 고르면 닫힘
    d.find_element(By.ID, 'rate-btn').click(); time.sleep(.3)
    assert not js("return document.getElementById('sheet').hidden") and js("return document.getElementById('sheet-title').textContent") == '재생 속도'
    d.find_element(By.CSS_SELECTOR, '#rate-options button[data-rate="1.5"]').click(); time.sleep(.3)
    assert js("return document.getElementById('video').playbackRate") == 1.5 and js("return document.getElementById('sheet').hidden")
    assert js("return document.getElementById('rate-btn').textContent.trim()") == '1.5×'
    d.find_element(By.ID, 'rate-btn').click(); time.sleep(.3)
    d.find_element(By.CSS_SELECTOR, '#rate-options button[data-rate="1"]').click(); time.sleep(.3)
    # 자막 창: 기본 자막(track)은 읽기만 하고 글자는 직접 그림. 끄면 안 보이고 크기·자리·배경은 이 기기에 저장, 시간 맞추기는 영상마다
    js("const v = document.getElementById('video'); v.pause(); v.currentTime = 2"); time.sleep(.8)
    sub_text = lambda: js("return document.getElementById('subs').textContent")
    assert js("return document.getElementById('video').textTracks[0].mode") == 'hidden' and sub_text() == '안녕하세요', sub_text()
    # 조작 줄과 겹치지 않음
    assert js("return document.getElementById('subs').getBoundingClientRect().bottom <= document.getElementById('seekbar').getBoundingClientRect().top + 6")
    d.find_element(By.ID, 'subs-btn').click(); time.sleep(.3)
    pick = lambda sel: (d.find_element(By.CSS_SELECTOR, '#sheet-body ' + sel).click(), time.sleep(.3))
    pick('[data-sub-on="false"]'); assert sub_text() == ''
    pick('[data-sub-on="true"]'); assert sub_text() == '안녕하세요'
    size = lambda: float(js("return parseFloat(document.getElementById('subs').style.fontSize)"))
    before = size(); pick('[data-sub-size="xl"]'); assert size() > before * 1.4
    pick('[data-sub-pos="top"]'); assert js("return document.getElementById('subs').getBoundingClientRect().bottom < innerHeight / 2")
    pick('[data-sub-bg="solid"]'); assert js("return document.getElementById('subs').dataset.bg") == 'solid'
    for _ in range(3): pick('[data-sync="1"]')          # 1.5초 늦게 → 1초에 나오던 첫 자막은 2.5초부터
    assert js("return document.getElementById('sync-now').textContent") == '1.5초 늦게' and sub_text() == '', sub_text()
    assert js("return document.getElementById('video').textTracks[0].cues[0].startTime") == 2.5
    assert json.loads(js("return localStorage.getItem('videos_subs_sync')")) == {'드라마/01화.mp4': 1.5}
    pick('[data-sync="0"]'); assert sub_text() == '안녕하세요' and js("return localStorage.getItem('videos_subs_sync')") == '{}'
    assert json.loads(js("return localStorage.getItem('videos_subs')")) == {'on': True, 'size': 'xl', 'pos': 'top', 'bg': 'solid'}
    # 창 밖(영상)을 누르면 창만 닫히고 재생 상태는 그대로
    ActionChains(d).move_to_element_with_offset(d.find_element(By.ID, 'video'), -200, 0).click().perform(); time.sleep(.4)
    assert js("return document.getElementById('sheet').hidden") and js("return document.getElementById('video').paused")
    js("localStorage.removeItem('videos_subs'); document.getElementById('video').play()"); time.sleep(.5)
    # 재생 정보: 켜면 미리 받은 시간·속도·프레임 등, 다시 열어도 켜진 채
    d.find_element(By.ID, 'more-btn').click(); time.sleep(.3)
    d.find_element(By.ID, 'stats-btn').click(); time.sleep(2.5)
    assert js("return document.getElementById('sheet').hidden")
    assert not js("return document.getElementById('stats').hidden")
    st = js("return ['st-buffer', 'st-bitrate', 'st-waits', 'st-dropped', 'st-size'].map(i => document.getElementById(i).textContent)")
    assert st[1].endswith('Mbps') and st[2] == '0번' and '최근' in st[3] and st[4] == '320×240', st
    # 건너뛰기 직후 버린 프레임은 세지 않음 (키프레임이 드문 영상에서 기기 문제로 잘못 판정하지 않게)
    js("document.getElementById('video').currentTime = 25"); time.sleep(1.2)
    assert js("return document.getElementById('st-dropped').textContent").startswith('최근 0초'), js("return document.getElementById('st-dropped').textContent")
    assert js("return document.getElementById('stats-verdict').textContent")
    assert js("return localStorage.getItem('videos_stats_open')") == '1'
    # → / ←: 영상 길이와 상관없이 10초씩
    js("const v = document.getElementById('video'); v.pause(); v.currentTime = 5"); time.sleep(1)
    ActionChains(d).send_keys(Keys.ARROW_RIGHT).perform(); time.sleep(.5)
    assert abs(js("return document.getElementById('video').currentTime") - 15) < 0.6, js("return document.getElementById('video').currentTime")
    js("document.dispatchEvent(new KeyboardEvent('keydown', {key: 'ArrowLeft', bubbles: true}))"); time.sleep(.5)
    assert abs(js("return document.getElementById('video').currentTime") - 5) < 0.6, js("return document.getElementById('video').currentTime")
    assert js("return document.getElementById('seek-osd').textContent") == '−10초'
    # 건너뛰기 시간: ⋮에서 30초를 고르면 → 가 30초씩, 단추의 숫자도 바뀌고 이 기기(localStorage)에 저장
    steps = lambda: js("return [...new Set([...document.querySelectorAll('.js-step')].map(e => e.textContent))]")
    assert steps() == ['10']
    d.find_element(By.ID, 'more-btn').click(); time.sleep(.3)
    assert js("return [...document.querySelectorAll('#seek-options button')].map(b => b.textContent)") == ['5초', '10초', '15초', '30초', '60초']
    d.find_element(By.CSS_SELECTOR, '#seek-options button[data-sec="30"]').click(); time.sleep(.3)
    assert steps() == ['30'] and js("return document.querySelector('#seek-options [aria-checked=true]').textContent") == '30초'
    assert js("return document.querySelector('.p-ctrl .js-fwd').getAttribute('aria-label')") == '30초 앞으로'
    d.find_element(By.ID, 'sheet-close').click(); time.sleep(.3)
    assert js("return localStorage.getItem('videos_seek_step')") == '30'
    ActionChains(d).send_keys(Keys.ARROW_RIGHT).perform(); time.sleep(.5)
    assert abs(js("return document.getElementById('video').currentTime") - 35) < 0.6, js("return document.getElementById('video').currentTime")
    assert js("return document.getElementById('seek-osd').textContent") == '+30초'
    # 길이를 모르는 영상(앞에 길이 정보가 없는 MKV·WebM은 duration이 Infinity)도 정한 초씩 (크롬 기본 간격으로 넘기지 않음)
    js("const v = document.getElementById('video'); v.currentTime = 2; Object.defineProperty(v, 'duration', {get: () => Infinity, configurable: true})"); time.sleep(.5)
    ActionChains(d).send_keys(Keys.ARROW_RIGHT).perform(); time.sleep(.5)
    assert abs(js("return document.getElementById('video').currentTime") - 32) < 0.6, js("return document.getElementById('video').currentTime")
    js("delete document.getElementById('video').duration")
    # 재생 화면 뒤에 가려진 검색창에 커서가 남아 있어도 → 는 영상을 건너뜀
    js("const v = document.getElementById('video'); v.currentTime = 2; document.getElementById('vsearch-input').focus()"); time.sleep(.5)
    js("document.getElementById('vsearch-input').dispatchEvent(new KeyboardEvent('keydown', {key: 'ArrowRight', bubbles: true}))"); time.sleep(.5)
    assert abs(js("return document.getElementById('video').currentTime") - 32) < 0.6, js("return document.getElementById('video').currentTime")
    # 창이 열린 채 Esc는 창만 닫음 (재생 화면은 그대로)
    d.find_element(By.ID, 'more-btn').click(); time.sleep(.3)
    js("document.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true}))"); time.sleep(.3)
    assert js("return document.getElementById('sheet').hidden") and not js("return document.getElementById('player').hidden")
    js("localStorage.removeItem('videos_seek_step')")
    ActionChains(d).move_to_element(d.find_element(By.ID, 'video')).perform()  # 위쪽 줄 위에 마우스가 있으면 숨지 않으므로 비킴
    js("document.getElementById('video').play()"); time.sleep(.5)
    # 원하는 위치로 건너뛰기 (Range)
    js("document.getElementById('video').currentTime = 30"); time.sleep(1.5)
    assert js("return document.getElementById('video').currentTime") >= 30
    js("document.getElementById('video').pause()"); time.sleep(1)
    assert req(f'/api/videos/list?p={q("드라마")}')[1]['videos'][0]['progress']['position'] >= 30
    # 끝나면 세지 않고 바로 다음 영상, 새 영상 위에 '다음 영상 · 이름'
    js("const v = document.getElementById('video'); v.currentTime = v.duration - 0.3; v.play()"); time.sleep(2)
    assert js("return document.getElementById('player-title').textContent") == '02화'
    assert js("return document.getElementById('seek-osd').textContent") == '다음 영상 · 02화'
    assert js("return document.getElementById('player-views').textContent") == '조회 3회'
    # 재생바를 끝까지 넘겨도 바로 다음 영상 (03화), 다시 01화로
    js("document.getElementById('video').pause()"); time.sleep(.3)
    js("window.presses = []; ['pointerdown', 'pointerup', 'pointercancel'].forEach(n => document.addEventListener(n, e => presses.push([n, e.target.id || String(e.target.className), e.clientX, e.clientY, Math.round(performance.now())]), true))")
    sb = d.find_element(By.ID, 'seekbar')
    ActionChains(d).move_to_element_with_offset(sb, sb.size['width'] // 2 - 2, 0).click().perform(); time.sleep(2.5)
    assert js("return document.getElementById('player-title').textContent") == '03화', js("""const v = document.getElementById('video');
        return [document.getElementById('player-title').textContent, v.currentTime, v.duration, v.readyState, document.getElementById('next-name').textContent, presses, Math.round(performance.now()),
                performance.getEntriesByType('resource').slice(-8).map(e => [decodeURIComponent(e.name.slice(21)), Math.round(e.startTime), Math.round(e.duration)])]""")
    d.get(BASE + '/videos/#d=' + q('드라마')); time.sleep(1.5)
    js("document.querySelector('#videos .tile').click()"); time.sleep(2.5)
    js("const v = document.getElementById('video'); v.currentTime = 0; v.play()"); time.sleep(.5)
    # 10초 넘게 재생하면 조회수 1회
    time.sleep(10.5)
    assert js("return document.getElementById('player-views').textContent") == '조회 1회', js("return document.getElementById('player-views').textContent")
    assert req(f'/api/videos/list?p={q("드라마")}')[1]['videos'][0]['views'] == 1
    js("const v = document.getElementById('video'); v.currentTime = v.duration - 0.3; v.play()"); time.sleep(2)
    assert js("return document.getElementById('player-title').textContent") == '02화'
    # 이전·다음 단추: 마우스를 올리면 이름, 첫 영상에서는 이전이 꺼짐, Shift+→로 다음 영상
    assert js("return document.getElementById('prev-name').textContent") == '이전 · 01화'
    assert js("return document.getElementById('prev-btn').getAttribute('aria-label')") == '이전 영상: 01화'
    js("document.getElementById('prev-btn').click()"); time.sleep(2.5)
    assert js("return document.getElementById('player-title').textContent") == '01화'
    assert js("return [document.getElementById('prev-btn').disabled, document.getElementById('next-nav-btn').disabled]") == [True, False]
    js("document.dispatchEvent(new KeyboardEvent('keydown', {key: 'ArrowRight', shiftKey: true}))"); time.sleep(2.5)
    assert js("return document.getElementById('player-title').textContent") == '02화'
    # 재생 중 3초 넘게 가만히 있으면 위쪽 줄·아래 조작 줄·이전·다음이 숨고, 일시정지하면 다시 보임 (조작 줄 위에 마우스가 있으면 그대로)
    ActionChains(d).move_to_element(d.find_element(By.ID, 'video')).perform()
    js("document.getElementById('video').play()"); time.sleep(4)
    assert js("return getComputedStyle(document.getElementById('p-bottom')).opacity") == '0'
    assert not js("return document.getElementById('player').classList.contains('ui-on')"), js("return document.getElementById('video').paused")
    assert js("return getComputedStyle(document.querySelector('.player-top')).opacity") == '0'
    js("document.getElementById('video').pause()"); time.sleep(4)
    assert js("return document.getElementById('player').classList.contains('ui-on')")
    # 전체화면은 재생 화면 전체(이전·다음 버튼 포함), 다음 영상으로 넘어가도 전체화면 그대로
    d.find_element(By.ID, 'fs-btn').click(); time.sleep(1)
    assert js("return document.fullscreenElement && document.fullscreenElement.id") == 'player'
    assert js("return document.getElementById('player').classList.contains('is-fs')")
    nxt = js("return document.getElementById('next-name').textContent").split(' · ')[1]
    d.find_element(By.ID, 'next-nav-btn').click(); time.sleep(2.5)
    assert js("return document.getElementById('player-title').textContent") == nxt
    assert js("return document.fullscreenElement && document.fullscreenElement.id") == 'player'
    js("document.getElementById('video').pause()"); time.sleep(.5)
    d.find_element(By.ID, 'fs-btn').click(); time.sleep(1)
    assert js("return document.fullscreenElement") is None and not js("return document.getElementById('player').classList.contains('is-fs')")
    # 소리 크기·음소거는 모든 영상에 같고 저장됨 (다음 영상·새로 열어도 그대로)
    js("const v = document.getElementById('video'); v.volume = 0.35; v.muted = true"); time.sleep(.5)
    d.get(BASE + '/videos/#v=' + q('드라마/01화.mp4')); time.sleep(2.5)
    assert js("const v = document.getElementById('video'); return [v.volume, v.muted]") == [0.35, True], js("return localStorage.getItem('videos_volume')")
    js("document.getElementById('video').muted = false"); time.sleep(.3)
    d.get(BASE + '/videos/#v=' + q('드라마/02화.mp4')); time.sleep(2.5)
    assert js("const v = document.getElementById('video'); return [v.volume, v.muted]") == [0.35, False]
    assert js("return document.getElementById('video').error") is None
    # MKV (크롬에서 재생)
    d.get(BASE + '/videos/#v=' + q('드라마/03화.mkv')); time.sleep(3)
    mkv_error = js("return document.getElementById('video').error && document.getElementById('video').error.code")
    print('MKV playable in this Chrome:', mkv_error is None, js("return document.getElementById('video').duration"))
    # 화면 형식을 못 푸는 MP4: 안내와 내려받기
    d.get(BASE + '/videos/#v=' + q('드라마/05화.mp4')); time.sleep(3)
    assert not js("return document.getElementById('player-msg').hidden"), js("return [document.getElementById('video').videoWidth, document.getElementById('video').error]")
    assert '내려받기' in js("return document.getElementById('player-msg').textContent")
    # AVI(DivX): 재생 화면에서 변환 안내(밤에 변환 버튼 없음) → 지금 변환 → 취소
    d.get(BASE + '/videos/#v=' + q('드라마/04화.avi')); time.sleep(2.5)
    msg = js("return document.getElementById('player-msg').textContent")
    assert '변환해야 볼 수 있습니다' in msg and '지금 변환' in msg and '내려받기' in msg and '밤' not in msg, msg
    assert not js("return document.querySelector('[data-conv=night]')")
    js("document.querySelector('[data-conv=start]').click()"); time.sleep(1.5)
    assert '변환 대기 중' in js("return document.getElementById('player-msg').textContent")
    job = req(f'/api/videos/status?p={q("드라마/04화.avi")}')[1]['job']
    assert job['state'] == 'queued' and job['auto'] is False, job
    js("document.querySelector('[data-conv=cancel]').click()"); time.sleep(1.5)
    assert req(f'/api/videos/status?p={q("드라마/04화.avi")}')[1]['job'] is None
    assert '지금 변환' in js("return document.getElementById('player-msg').textContent")
    # 목록으로 (닫기)
    js("document.getElementById('player-close').click()"); time.sleep(1.2)
    assert js("return document.getElementById('player').hidden") and js("return location.hash").startswith('#d=')
    # ---- 랜덤 재생: 폴더(하위 폴더 포함, 맨 위면 전체)에서 바로 재생되는 영상만 (변환이 필요한 AVI는 뺌)
    paths = [v['path'] for v in req('/api/videos/random?p=')[1]['videos']]
    assert '드라마/01화.mp4' in paths and '짧은/하위/a.mp4' in paths and '드라마/04화.avi' not in paths, paths
    assert [v['path'] for v in req(f'/api/videos/random?p={q("짧은")}')[1]['videos']] == ['짧은/하위/a.mp4']
    assert req(f'/api/videos/random?p={q("없는 폴더")}')[0] == 404
    total = len(req(f'/api/videos/random?p={q("드라마")}')[1]['videos'])
    assert total >= 3
    chip = lambda: js("return document.getElementById('random-chip').hidden ? null : document.getElementById('random-chip-text').textContent")
    title = lambda: js("return document.getElementById('player-title').textContent")
    assert js("return document.getElementById('random-text').textContent") == '이 폴더 랜덤 재생' and chip() is None
    d.find_element(By.ID, 'random-btn').click(); time.sleep(2.5)
    assert not js("return document.getElementById('player').hidden")
    assert chip() == f'랜덤 1 / {total}', chip()
    first = title()
    assert js("return document.getElementById('next-name').textContent").startswith('랜덤 다음 · ')
    assert js("return document.getElementById('player-folder').textContent") == '드라마'
    js("document.getElementById('next-nav-btn').click()"); time.sleep(2.5)
    assert chip() == f'랜덤 2 / {total}' and title() != first, (chip(), title())
    assert js("return document.getElementById('prev-name').textContent") == f'이전 · {first}'
    js("document.getElementById('prev-btn').click()"); time.sleep(2.5)
    assert title() == first and chip() == f'랜덤 1 / {total}'
    # 칩을 누르면 랜덤을 끄고 같은 폴더 순서로, 다시 누르면 켬
    js("document.getElementById('random-chip').click()"); time.sleep(.3)
    folder_next = [v['name'] for v in req(f'/api/videos/list?p={q("드라마")}')[1]['videos']]
    folder_next = folder_next[folder_next.index(first) + 1:]
    nxt = js("return document.getElementById('next-name').textContent")
    assert chip() == '랜덤 끔' and (nxt.startswith('다음 · ') if folder_next else nxt == ''), (chip(), nxt, first)
    js("document.getElementById('random-chip').click()"); time.sleep(.3)
    assert chip() == f'랜덤 1 / {total}'
    # 목록으로 돌아가면 랜덤 끝
    js("document.getElementById('player-close').click()"); time.sleep(1.5)
    assert js("return document.getElementById('player').hidden") and chip() is None
    # ---- 안 본 영상만 랜덤: ▾ 메뉴에 개수, 고르면 조회수·이어 보기 기록이 없는 영상만 한 바퀴 (다 돌면 '다음' 없음)
    rl = req(f'/api/videos/random?p={q("드라마")}')[1]['videos']
    unseen = {v['path'] for v in rl if not v['seen']}
    assert unseen and '드라마/02화.mp4' not in unseen and '드라마/01화.mp4' not in unseen, rl
    js("document.getElementById('random-more').click()"); time.sleep(1.5)
    items = js("return [...document.querySelectorAll('#random-btn ~ .random-menu button')].map(b => [b.textContent, b.disabled])")
    assert items[0] == [f'모두 섞어 재생이 폴더 영상 {len(rl)}개', False], items
    assert items[1] == ([f'안 본 영상만한 번도 재생 안 한 {len(unseen)}개', False] if unseen else ['안 본 영상만안 본 영상이 없어요', True]), items
    js("document.body.click()"); time.sleep(.2)
    assert js("return document.querySelector('#random-btn ~ .random-menu').hidden")
    skipped = []
    if unseen:
        js("document.getElementById('random-more').click()"); time.sleep(1.5)
        js("document.querySelector('#random-btn ~ .random-menu [data-unseen=\"1\"]').click()"); time.sleep(2.5)
        assert chip() == f'안 본 것 랜덤 1 / {len(unseen)}', chip()
        assert js("return document.getElementById('random-chip').classList.contains('is-unseen')")
        assert js("return decodeURIComponent(location.hash)").split('v=')[-1] in unseen
        for i in range(2, len(unseen) + 1):
            skipped.append(js("return decodeURIComponent(location.hash)").split('v=')[-1])
            js("document.getElementById('next-nav-btn').click()"); time.sleep(2.5)
            assert chip() == f'안 본 것 랜덤 {i} / {len(unseen)}', chip()
        assert js("return document.getElementById('next-nav-btn').disabled")
        # 10초 안 되게 보고 '다음'으로 넘긴 영상은 본 것(조회 1회)으로 — 마지막(아직 보는 중)은 그대로 안 본 것
        last = js("return decodeURIComponent(location.hash)").split('v=')[-1]
        seen_now = {v['path']: v['seen'] for v in req(f'/api/videos/random?p={q("드라마")}')[1]['videos']}
        assert all(seen_now[p] for p in skipped) and not seen_now[last], (skipped, last, seen_now)
        js("document.getElementById('player-close').click()"); time.sleep(1.5)
    # 맨 위 폴더에서는 '전체 랜덤 재생'
    d.get(BASE + '/videos/#'); time.sleep(1.5)
    assert js("return document.getElementById('random-text').textContent") == '전체 랜덤 재생'
    # ---- 즐겨찾기 (API 시험에서 '짧은/하위/a.mp4', '드라마/02화.mp4'가 들어 있음)
    assert js("return document.getElementById('fav-count').textContent") == '2'
    assert js("return document.getElementById('tab-all').getAttribute('aria-selected')") == 'true'
    d.get(BASE + '/videos/#d=' + q('드라마')); time.sleep(1.5)
    stars = lambda sel: js(f"return [...document.querySelectorAll('{sel} .tile')].map(t => t.querySelector('.fav-star').classList.contains('is-on'))")
    assert stars('#videos') == [False, True, False, False, False], stars('#videos')
    # 별을 누르면 영상은 열리지 않고 즐겨찾기에 들어감 (서버에도)
    d.find_elements(By.CSS_SELECTOR, '#videos .tile .fav-star')[0].click(); time.sleep(1)
    assert js("return document.getElementById('player').hidden") and js("return location.hash") == '#d=' + q('드라마')
    assert stars('#videos')[0] and js("return document.getElementById('fav-count').textContent") == '3'
    assert req(f'/api/videos/list?p={q("드라마")}')[1]['videos'][0]['favorite'] is True
    # '전체' 탭은 보던 폴더로
    assert js("return document.getElementById('tab-all').getAttribute('href')") == '#d=' + q('드라마')
    # 즐겨찾기 보기: 최근에 넣은 것부터, 영상 아래에 폴더
    d.find_element(By.ID, 'tab-fav').click(); time.sleep(1.5)
    assert js("return document.getElementById('library-view').hidden") and not js("return document.getElementById('fav-view').hidden")
    assert js("return document.getElementById('tab-fav').getAttribute('aria-selected')") == 'true'
    assert js("return [...document.querySelectorAll('#fav-list .tile')].map(t => [t.querySelector('.tile-name').textContent, t.querySelector('.tile-sub').textContent.split(' · ')[0]])") == [
        ['01화', '드라마'], ['a', '짧은/하위'], ['02화', '드라마']]
    assert js("return document.getElementById('fav-title').textContent") == '즐겨찾기 3개'
    # 영상을 열고 닫으면 즐겨찾기 보기로 돌아옴
    js("document.querySelectorAll('#fav-list .tile')[1].click()"); time.sleep(2.5)
    assert title() == 'a' and js("return document.getElementById('fav-btn').getAttribute('aria-pressed')") == 'true'
    # 재생 화면 별: 빼면 가운데에 안내, 다시 넣음
    js("document.getElementById('fav-btn').click()"); time.sleep(1)
    assert js("return document.getElementById('fav-btn').getAttribute('aria-pressed')") == 'false'
    assert js("return document.getElementById('seek-osd').textContent") == '즐겨찾기에서 뺐어요'
    assert req('/api/videos/favorites')[1]['videos'][1]['path'] != '짧은/하위/a.mp4'
    js("document.getElementById('fav-btn').click()"); time.sleep(1)
    assert js("return document.getElementById('seek-osd').textContent") == '즐겨찾기에 넣었어요'
    js("document.getElementById('player-close').click()"); time.sleep(1.5)
    assert js("return location.hash") == '#fav' and not js("return document.getElementById('fav-view').hidden")
    # 즐겨찾기만 랜덤: 칩에 별, 다음도 즐겨찾기에서만
    fav_paths = {v['path'] for v in req('/api/videos/random?fav=1')[1]['videos']}
    assert fav_paths == {'드라마/01화.mp4', '드라마/02화.mp4', '짧은/하위/a.mp4'}, fav_paths
    d.find_element(By.ID, 'fav-random-btn').click(); time.sleep(2.5)
    assert chip() == '랜덤 1 / 3' and js("return document.getElementById('random-chip').classList.contains('is-fav')")
    seen = {js("return decodeURIComponent(location.hash.slice(3))")}
    assert js("return document.getElementById('next-name').textContent").startswith('즐겨찾기 랜덤 다음 · ')
    for _ in range(2):
        js("document.getElementById('next-nav-btn').click()"); time.sleep(2.5)
        seen.add(js("return decodeURIComponent(location.hash.slice(3))"))
    assert seen == fav_paths, seen
    js("document.getElementById('player-close').click()"); time.sleep(1.5)
    assert js("return location.hash") == '#fav' and chip() is None
    # 즐겨찾기 보기에서 별을 빼면 그 자리에 빈 별로 남고 개수가 줄어듦
    d.find_elements(By.CSS_SELECTOR, '#fav-list .tile .fav-star')[0].click(); time.sleep(1)
    assert stars('#fav-list') == [False, True, True] and js("return document.getElementById('fav-count').textContent") == '2'
    # 검색 중에 탭을 누르면 검색을 끝냄
    js("const i = document.getElementById('vsearch-input'); i.value = '05'; i.dispatchEvent(new Event('input'))"); time.sleep(1.2)
    assert js("return document.getElementById('fav-view').hidden")
    d.find_element(By.ID, 'tab-all').click(); time.sleep(1.5)
    assert js("return document.getElementById('vsearch-input').value") == '' and not js("return document.getElementById('library-view').hidden")
    # ---- 정렬: 폴더 안 영상을 많이 본 순으로 (이 기기에 저장), 방향 바꾸기, 모든 영상 탭
    d.get(BASE + '/videos/#d=' + q('드라마')); time.sleep(1.5)
    tile_names = lambda sel: js(f"return [...document.querySelectorAll('{sel} .tile-name')].map(e => e.textContent)")
    assert tile_names('#videos') == ['01화', '02화', '03화', '04화', '05화']
    assert js("return document.querySelector('#library-view .sort-text').textContent") == '이름순'
    js("document.querySelector('#library-view .sort-btn').click()"); time.sleep(.3)
    assert not js("return document.querySelector('#library-view .sort-menu').hidden")
    js("document.querySelector('#library-view .sort-menu [data-sort=views]').click()"); time.sleep(.3)
    assert tile_names('#videos')[0] == '02화' and js("return document.querySelector('#library-view .sort-text').textContent") == '많이 본 순'
    assert js("return JSON.parse(localStorage.getItem('videos_sort'))") == {'key': 'views', 'dir': 'desc'}
    js("document.querySelector('#library-view .sort-menu [data-dir=asc]').click()"); time.sleep(.3)
    assert tile_names('#videos')[-1] == '02화' and js("return document.querySelector('#library-view .sort-menu').hidden")
    assert '거꾸로' in js("return document.querySelector('#library-view .sort-text').textContent")
    # 최근 추가순: 아래 줄에 들어온 때
    js("document.querySelector('#library-view .sort-btn').click(); document.querySelector('#library-view .sort-menu [data-sort=added]').click()"); time.sleep(.3)
    assert '전' in js("return document.querySelector('#videos .tile-sub').textContent")
    # 새로 열어도 그대로, 재생 화면의 다음도 정렬 순서로
    js("document.querySelector('#library-view .sort-menu [data-sort=views]').click()"); time.sleep(.3)
    d.get(BASE + '/videos/#d=' + q('드라마')); time.sleep(1.5)
    assert tile_names('#videos')[0] == '02화'
    js("document.querySelector('#videos .tile').click()"); time.sleep(2.5)
    assert js("return document.getElementById('player-title').textContent") == '02화'
    assert js("return document.getElementById('next-name').textContent") == '다음 · 01화', js("return document.getElementById('next-name').textContent")
    js("document.getElementById('player-close').click()"); time.sleep(1.5)
    # 모든 영상 탭: 모든 폴더 영상을 같은 정렬로, 아래 줄에 폴더
    d.find_element(By.ID, 'tab-every').click(); time.sleep(1.5)
    assert js("return location.hash") == '#all' and not js("return document.getElementById('all-view').hidden") and js("return document.getElementById('library-view').hidden")
    assert js("return document.getElementById('tab-every').getAttribute('aria-selected')") == 'true'
    # 02화 3회, 01화·a·안 본 것 랜덤에서 넘긴 영상 1회 (같으면 이름순)
    once = sorted(['01화', 'a'] + [p.rsplit('/', 1)[-1].rsplit('.', 1)[0] for p in skipped])
    assert tile_names('#all-list')[:1 + len(once)] == ['02화'] + once, tile_names('#all-list')
    assert js(f"return document.querySelectorAll('#all-list .tile-sub')[{1 + once.index('a')}].textContent").startswith('짧은/하위')
    assert js("return document.getElementById('all-title').textContent") == f'모든 영상 {total_all}개'
    assert js("return document.getElementById('all-more').hidden")        # 60개보다 적음
    js("document.querySelector('#all-view .sort-btn').click(); document.querySelector('#all-view .sort-menu [data-sort=name]').click()"); time.sleep(1.2)
    assert tile_names('#all-list')[:2] == ['01화', '02화']
    # 영상을 열고 닫으면 모든 영상으로
    js("document.querySelectorAll('#all-list .tile')[1].click()"); time.sleep(2.5)
    js("document.getElementById('player-close').click()"); time.sleep(1.5)
    assert js("return location.hash") == '#all' and not js("return document.getElementById('all-view').hidden")
    # 모든 영상에서 랜덤은 전체
    assert js("return document.getElementById('all-random-text').textContent") == '전체 랜덤 재생'
    js("localStorage.removeItem('videos_sort')")
    # 비어 있으면 안내
    for v in req('/api/videos/favorites')[1]['videos']:
        req('/api/videos/favorite', {'path': v['path'], 'on': False})
    d.get(BASE + '/videos/#fav'); time.sleep(1.5)
    assert not js("return document.getElementById('fav-empty').hidden") and js("return document.getElementById('fav-random-btn').hidden")
    d.get(BASE + '/videos/#'); time.sleep(1.5)
    # 휴대폰
    d.set_window_size(390, 844); time.sleep(.5)
    assert js("return document.documentElement.scrollWidth <= innerWidth")
    print('PAGE OK')
finally:
    d.quit()
    srv.shutdown()
