"""하나로 합친 계정(accounts.py)의 게시판·사이트 권한: 가입 요청 → 관리자 허락 → 관리자가 켜 준 기능만.
로그인 전에는 게시판 API가 데이터를 주지 않고(401), '게시판·인기글'을 받은 회원은 고른 게시판의 글만 받으며(다른 게시판은 403·빈 목록),
읽음·보관은 남기지 않음. 관리자는 관리자 로그인 키 쿠키로 모든 게시판. 허락 취소·거절·기능·게시판 바꾸기도 서버에서 바로 반영"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT
import tempfile, threading, json, socket, urllib.request, urllib.error
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, accounts

def make_post(pid, title):
    return {'id': pid, 'title': title, 'author': 'a', 'date': 'd', 'views': '1', 'votes': '3', 'comment_count': '1',
            'link': '/' + pid, 'content': [], 'videos': [], 'comments': []}

storage.init_db()
g_car, _ = storage.save_group(None, '캐스퍼', [{'board': 'car', 'keyword': '캐스퍼'}])
g_sec, _ = storage.save_group(None, '비밀', [{'board': 'car', 'keyword': '비밀'}])
fid = storage.save_folder(None, '묶음')
storage.arrange_group(g_car, fid, None)
storage.arrange_group(g_sec, fid, None)
storage.save_keyword_post('car', '캐스퍼', make_post('901', '캐스퍼 글'), is_new=True)
storage.save_keyword_post('car', '비밀', make_post('902', '비밀 글'), is_new=True)

with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()

def call(method, path, body=None, cookie=None, headers=None, all_cookies=False):
    h = {'Content-Type': 'application/json', **(headers or {})}
    if cookie:
        h['Cookie'] = cookie
    req = urllib.request.Request(f'http://127.0.0.1:{port}{path}', method=method, headers=h,
                                 data=json.dumps(body).encode() if body is not None else None)
    try:
        with urllib.request.urlopen(req) as res:
            return res.status, json.load(res), (res.headers.get_all('Set-Cookie') or [] if all_cookies else res.headers.get('Set-Cookie') or '')
    except urllib.error.HTTPError as e:
        return e.code, json.load(e), (e.headers.get_all('Set-Cookie') or [] if all_cookies else e.headers.get('Set-Cookie') or '')

def get(path, cookie=None, headers=None):
    code, body, _ = call('GET', path, cookie=cookie, headers=headers)
    return code, body

def cookie_of(set_cookie):
    return set_cookie.split(';', 1)[0]

BOARD_PATHS = ['/api/state', '/api/posts', f'/api/posts?group={g_car}', '/api/popular?days=7', '/api/stats?days=7',
               '/api/dashboard', '/api/locate?id=901', '/api/posts?ids=901,902']

# 1) 로그인 전에는 게시판 API가 아무것도 주지 않음 (사진도), 읽음·보관도 못 함
for path in BOARD_PATHS + ['/api/status', '/api/fm-links', '/images/dc-x.jpg']:
    code, body = (get(path) if not path.startswith('/images/') else (None, None))
    if path.startswith('/images/'):
        try:
            urllib.request.urlopen(f'http://127.0.0.1:{port}{path}')
            raise AssertionError('사진이 열림')
        except urllib.error.HTTPError as e:
            assert e.code == 401, (path, e.code)
        continue
    assert code == 401 and not body['success'] and 'groups' not in body and 'posts' not in body, (path, code, body)
assert call('POST', '/api/read', {'ids': ['901']})[0] == 401
assert call('POST', '/api/saved', {'id': '901', 'saved': True})[0] == 401
assert call('POST', '/api/read-all', {'kind': 'unread'})[0] == 401
assert call('POST', '/api/board/session', {'action': 'me'})[1]['role'] is None
print('LOCKED OK')

# 2) 관리자: 관리자 암호는 없어요 (예전 /api/login은 늘 410). 원래 관리자도 아이디(thesing87)·비밀번호로 로그인해 모든 게시판.
#    머리글로 로그인 키(로그인 값)를 보내도 됨
assert call('POST', '/api/login', {'password': 'Secr3t!'})[0] == 410
accounts.set_owner_password('Secr3t!')
code, body, set_cookie = call('POST', '/api/board/session', {'action': 'login', 'login_id': 'thesing87', 'password': 'Secr3t!'})
assert code == 200 and body['role'] == 'admin' and body['owner'] and 'board_session=' in set_cookie and 'HttpOnly' in set_cookie, set_cookie
admin = cookie_of(set_cookie)
KEY = body['token']
assert KEY == admin.split('=', 1)[1]
code, state = get('/api/state', admin)
assert code == 200 and {g['name'] for g in state['groups']} == {'캐스퍼', '비밀'} and not state.get('guest')
assert {p['id'] for p in get('/api/posts', admin)[1]['posts']} == {'901', '902'}
assert get('/api/state', headers={'X-Admin-Token': body['token']})[0] == 200
assert get('/api/status', admin)[0] == 200
assert call('POST', '/api/board/session', {'action': 'me'}, admin)[1]['role'] == 'admin'
print('ADMIN OK')

# 3) 회원가입(가입 요청): 아이디는 영문 소문자·숫자 4~20자, 비밀번호 6자 이상. 허락 전에는 로그인 못 함. 같은 아이디는 못 씀
SIGN = lambda **kw: call('POST', '/api/board/session', {'action': 'signup', **kw})
assert call('POST', '/api/board/session', {'action': 'check', 'login_id': 'guest1'})[1]['taken'] is False
code, body, _ = SIGN(login_id='Guest1', name='손님', password='pw1234', note='  회사   동료예요 ')
assert code == 200 and body['login_id'] == 'guest1' and 'guest1' in body['message'], body
assert call('POST', '/api/board/session', {'action': 'check', 'login_id': 'GUEST1'})[1]['taken'] is True
assert call('POST', '/api/board/session', {'action': 'check', 'login_id': 'a!'})[1]['invalid'] is True
assert SIGN(login_id='guest1', name='다른 사람', password='pw1234')[0] == 400      # 같은 아이디
assert SIGN(login_id='gu', name='짧은', password='pw1234')[0] == 400               # 아이디 짧음
assert SIGN(login_id='한글아이디', name='한글', password='pw1234')[0] == 400
assert SIGN(login_id='guest9', name='', password='pw1234')[0] == 400               # 이름 없음
assert SIGN(login_id='guest9', name='짧은', password='pw12')[0] == 400            # 비밀번호 짧음
code, body, _ = call('POST', '/api/board/session', {'action': 'login', 'login_id': 'guest1', 'password': 'pw1234'})
assert code == 403 and '허락' in body['message'], (code, body)

# 관리 패널: 관리자 암호(로그인 키) 없이는 목록도 못 봄
assert call('POST', '/api/admin/users', {'action': 'list'})[0] == 401
code, people, _ = call('POST', '/api/admin/users', {'action': 'list', 'password': KEY})
assert code == 200 and [(p['name'], p['login_id'], p['note']) for p in people['pending']] == [('손님', 'guest1', '회사 동료예요')]
assert [m['name'] for m in people['members']] == ['임기범'] and people['members'][0]['admin']   # 관리자 줄만
assert {g['name'] for g in people['groups']} == {'캐스퍼', '비밀'}
uid = people['pending'][0]['id']
code, people, _ = call('POST', '/api/admin/users', {'action': 'approve', 'user_id': uid, 'password': KEY})
assert code == 200 and people['pending'] == [] and [m['login_id'] for m in people['members'] if not m['admin']] == ['guest1'], people
# 허락만 하면 모든 기능이 꺼진 채: 로그인은 되지만 게시판 글은 못 봄 (게시판 목록은 비어 있음)
code, body, set_cookie = call('POST', '/api/board/session', {'action': 'login', 'login_id': 'guest1', 'password': 'pw1234'})
assert code == 200 and body['features'] == [] and body['groups'] == [], body
bare = cookie_of(set_cookie)
assert get('/api/posts', bare)[0] == 403 and get('/api/popular?days=7', bare)[0] == 403
assert get('/api/state', bare)[1]['groups'] == []
assert call('POST', '/api/board/session', {'action': 'me'}, bare)[1]['features'] == []
# 없는 기능·없는 게시판은 고를 수 없음
assert call('POST', '/api/admin/users', {'action': 'features', 'user_id': uid, 'features': ['nope'], 'password': KEY})[0] == 400
assert call('POST', '/api/admin/users', {'action': 'groups', 'user_id': uid, 'groups': [9999], 'password': KEY})[0] == 400
call('POST', '/api/admin/users', {'action': 'features', 'user_id': uid, 'features': ['board', 'stats'], 'password': KEY})
code, people, _ = call('POST', '/api/admin/users', {'action': 'groups', 'user_id': uid, 'groups': [g_car], 'password': KEY})
member = [m for m in people['members'] if m['id'] == uid][0]
assert code == 200 and member['groups'] == [g_car] and member['features'] == ['board', 'stats'], member
print('SIGNUP OK')

# 4) 손님: 허락받은 게시판(캐스퍼)의 글만
assert call('POST', '/api/board/session', {'action': 'login', 'login_id': 'guest1', 'password': 'wrong1'})[0] == 401
# '로그인 유지'를 끄면 브라우저를 닫을 때 사라지는 쿠키 (Max-Age 없음), 켜면 180일
code, body, set_cookie = call('POST', '/api/board/session', {'action': 'login', 'login_id': 'guest1', 'password': 'pw1234', 'remember': False})
assert code == 200 and 'Max-Age' not in set_cookie and 'HttpOnly' in set_cookie, set_cookie
short = cookie_of(set_cookie)
code, body, cookies = call('POST', '/api/board/session', {'action': 'login', 'login_id': 'GUEST1', 'password': 'pw1234'}, all_cookies=True)
assert code == 200 and body['groups'] == [g_car] and f'Max-Age={180 * 24 * 3600}' in cookies[0]
# 게시판·가계부 쿠키를 같은 값으로 (가계부 쿠키는 /api/ledger/에만)
assert cookies[0].startswith('board_session=') and 'Path=/;' in cookies[0], cookies
assert cookies[1].startswith('ledger_session=') and 'Path=/api/ledger/' in cookies[1], cookies
assert cookie_of(cookies[0]).split('=', 1)[1] == cookie_of(cookies[1]).split('=', 1)[1]
guest = cookie_of(cookies[0])
ledger_cookie = cookie_of(cookies[1])
# 가계부는 켜 주지 않았으니 403 (로그인은 됨)
code, body = get('/api/ledger/state', ledger_cookie)
assert code == 403 and body['message'] == '❌ 관리자가 이 기능을 허락하지 않았어요.', (code, body)
assert get('/api/ledger/me', ledger_cookie)[0] == 200
me = call('POST', '/api/board/session', {'action': 'me'}, guest)[1]
assert me['role'] == 'member' and me['name'] == '손님' and me['login_id'] == 'guest1' and me['groups'] == [g_car]
assert me['features'] == ['board', 'stats']
code, state = get('/api/state', guest)
assert code == 200 and state['guest'] and [g['name'] for g in state['groups']] == ['캐스퍼'], state['groups']
assert state['all']['total'] == 1 and state['boards'] == [] and state['all']['unread_ids'] == []
assert [f['total'] for f in state['folders']] == [1]
assert [p['id'] for p in get('/api/posts', guest)[1]['posts']] == ['901']
assert [p['id'] for p in get(f'/api/posts?folder={fid}', guest)[1]['posts']] == ['901']
assert [p['id'] for p in get('/api/posts?q=%EA%B8%80', guest)[1]['posts']] == ['901']        # 검색도 허락받은 게시판 안에서만
assert get(f'/api/posts?group={g_sec}', guest)[0] == 403
assert get(f'/api/popular?days=7&group={g_sec}', guest)[0] == 403
assert [p['id'] for p in get('/api/posts?ids=901,902', guest)[1]['posts']] == ['901']
assert [g['name'] for g in get('/api/popular?days=7', guest)[1]['groups']] == ['캐스퍼']
stats = get('/api/stats?days=7', guest)[1]
assert stats['total'] == 1 and [g['name'] for g in stats['groups']] == ['캐스퍼']
dash = get('/api/dashboard', guest)[1]
assert [p['id'] for p in dash['recent']] == ['901'] and dash['today_count'] == 1
assert get('/api/locate?id=902', guest)[0] == 404 and get('/api/locate?id=901', guest)[1]['group'] == g_car
for path in ['/api/status', '/api/fm-links', '/api/fm-found?group=1', '/api/posts?fm_saved=1']:
    assert get(path, guest)[0] == 403, path
print('GUEST FILTER OK')

# 5) 손님은 보기만: 읽음은 남지 않고 보관은 못 함
assert call('POST', '/api/read', {'ids': ['901']}, guest)[1] == {'success': True, 'count': 0}
assert call('POST', '/api/saved', {'id': '901', 'saved': True}, guest)[0] == 403
assert get('/api/state', admin)[1]['all']['unread_count'] == 2      # 관리자의 안 읽은 글은 그대로
assert get('/api/posts?saved_only=1', guest)[1]['posts'] == []
print('READ ONLY OK')

# 5-1) 비밀번호 바꾸기: 지금 비밀번호가 맞아야 하고, 바꾸면 다른 기기(short)는 끊기고 지금 기기(guest)는 그대로
PW = lambda cookie, **kw: call('POST', '/api/board/session', {'action': 'password', **kw}, cookie)
assert PW(None, password='pw1234', new_password='newpw99')[0] == 401
assert PW(guest, password='wrong1', new_password='newpw99')[0] == 400
assert PW(guest, password='pw1234', new_password='new')[0] == 400
code, body, _ = PW(guest, password='pw1234', new_password='newpw99')
assert code == 200, body
assert get('/api/state', short)[0] == 401 and get('/api/state', guest)[0] == 200
assert call('POST', '/api/board/session', {'action': 'login', 'login_id': 'guest1', 'password': 'pw1234'})[0] == 401
assert call('POST', '/api/board/session', {'action': 'login', 'login_id': 'guest1', 'password': 'newpw99'})[0] == 200
# 관리자의 비밀번호 초기화: 임시 비밀번호를 돌려주고 로그인한 기기는 모두 끊음
assert call('POST', '/api/admin/users', {'action': 'reset', 'user_id': uid})[0] == 401
code, people, _ = call('POST', '/api/admin/users', {'action': 'reset', 'user_id': uid, 'password': KEY})
temp = people['temp_password']
assert code == 200 and len(temp) == 8 and get('/api/state', guest)[0] == 401
code, body, set_cookie = call('POST', '/api/board/session', {'action': 'login', 'login_id': 'guest1', 'password': temp})
assert code == 200
guest = cookie_of(set_cookie)
print('PASSWORD OK')

# 6) 볼 수 있는 게시판을 바꾸면 바로 반영, 허락 취소하면 로그인이 끊김
call('POST', '/api/admin/users', {'action': 'groups', 'user_id': uid, 'groups': [g_sec], 'password': KEY})
assert [p['id'] for p in get('/api/posts', guest)[1]['posts']] == ['902']
call('POST', '/api/admin/users', {'action': 'groups', 'user_id': uid, 'groups': [], 'password': KEY})
assert get('/api/posts', guest)[1]['posts'] == [] and get('/api/state', guest)[1]['groups'] == []
code, people, _ = call('POST', '/api/admin/users', {'action': 'revoke', 'user_id': uid, 'password': KEY})
assert code == 200 and [p['login_id'] for p in people['pending']] == ['guest1']
assert get('/api/state', guest)[0] == 401
code, people, _ = call('POST', '/api/admin/users', {'action': 'remove', 'user_id': uid, 'password': KEY})
assert code == 200 and people['pending'] == [] and [m for m in people['members'] if not m['admin']] == []
# 관리자 줄은 바꿀 수 없음
admin_id = [m for m in people['members'] if m['admin']][0]['id']
assert call('POST', '/api/admin/users', {'action': 'remove', 'user_id': admin_id, 'password': KEY})[0] == 400
print('REVOKE OK')

# 7) 게시판을 지우면 그 허락도 지워짐, 로그아웃하면 쿠키가 지워짐
accounts.signup('second', '둘째', 'pw3456')
uid2 = accounts.people()['pending'][0]['id']
accounts.approve(uid2)
accounts.set_features(uid2, ['board'])
accounts.set_groups(uid2, [g_car, g_sec])
storage.delete_group(g_sec)
assert [m for m in accounts.people()['members'] if m['id'] == uid2][0]['groups'] == [g_car]
code, body, set_cookie = call('POST', '/api/board/session', {'action': 'login', 'login_id': 'second', 'password': 'pw3456'})
second = cookie_of(set_cookie)
code, body, cookies = call('POST', '/api/board/session', {'action': 'logout'}, second, all_cookies=True)
assert code == 200 and len(cookies) == 2 and all('Max-Age=0' in c for c in cookies), cookies
assert get('/api/state', second)[0] == 401
print('CLEANUP OK')
code, body, set_cookie = call('POST', '/api/board/session', {'action': 'login', 'login_id': 'second', 'password': 'pw3456'})
second2 = cookie_of(set_cookie)

# 7-1) 대시보드와 따로 로그인하지 않는 화면은 로그인 전이면 로그인 창으로 보내고, 그 데이터도 주지 않음.
#      관리자·허락받은 손님은 들어오고, 게시판 로그인 창 자체와 따로 로그인하는 화면(가계부 등)은 그대로
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None
no_redirect = urllib.request.build_opener(NoRedirect)

def page(path, cookie=None):
    req = urllib.request.Request(f'http://127.0.0.1:{port}{path}', headers={'Cookie': cookie} if cookie else {})
    try:
        with no_redirect.open(req) as res:
            return res.status, ''
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get('Location') or ''

# 둘째는 게시판만 받음: 대시보드는 들어오고, 기능이 필요한 화면은 403 안내
for path, feature in web_server.KeywordAPIServer.SITE_LOCKED_PAGES.items():
    assert page(path) == (302, '/board/?next=' + path), (path, page(path))
    assert page(path, admin)[0] == 200, path
    assert page(path, second2)[0] == (403 if feature else 200), path
accounts.set_features(uid2, ['board', 'memes', 'apt', 'ev', 'stats', 'games'])
for path in web_server.KeywordAPIServer.SITE_LOCKED_PAGES:
    assert page(path, second2)[0] == 200, path
for path in ('/board/', '/ledger/', '/yeye/', '/comics/', '/dashboard.js', '/nav.js', '/manifest.webmanifest'):
    assert page(path)[0] == 200, path
for path in web_server.KeywordAPIServer.SITE_GET_PATHS:
    assert get(path)[0] == 401, path
assert get('/api/apt', admin)[0] == 200 and get('/api/apt', second2)[0] == 200
accounts.set_features(uid2, ['board'])
assert get('/api/apt', second2)[0] == 403 and get('/api/memes', second2)[0] == 403
assert get('/api/community-best', second2)[0] == 200
print('SITE LOCK OK')

# 7-2) 만화·동영상: 관리자 로그인 키 쿠키 또는 그 기능을 받은 회원의 로그인 쿠키 (회원에게 관리자 키는 주지 않음)
assert get('/api/comics/list', second2)[0] == 401 and get('/api/videos/list', second2)[0] == 401
accounts.set_features(uid2, ['board', 'comics', 'videos'])
assert get('/api/comics/list', second2)[0] == 200 and get('/api/videos/list', second2)[0] == 200
assert call('POST', '/api/videos/convert', {'action': 'start', 'path': 'a.mp4'}, second2)[0] == 403   # 변환은 관리자만
print('COMICS VIDEOS OK')

# 7-3) 관리자 권한을 받은 회원: 자기 아이디로 로그인해 관리자처럼 모든 기능. 관리자 키는 받지 않고 권한을 빼면 바로 막힘.
#      관리자 권한을 주고 빼는 일과 권한 받은 사람을 바꾸는 일은 원래 관리자만
P = KEY
ADMIN_USERS = lambda body, cookie=None: call('POST', '/api/admin/users', body, cookie)
accounts.set_features(uid2, ['board'])
assert get('/api/status', second2)[0] == 403
assert ADMIN_USERS({'action': 'list'}, second2)[0] == 401
code, people, _ = ADMIN_USERS({'action': 'manager', 'user_id': uid2, 'on': True, 'password': P})
assert code == 200 and people['owner'] is True and [m for m in people['members'] if m['id'] == uid2][0]['manager']
# 이미 로그인한 쿠키로 바로 관리자 (모든 게시판·관리자만 쓰는 GET·모든 기능 화면·가계부 관리)
me = call('POST', '/api/board/session', {'action': 'me'}, second2)[1]
assert me['role'] == 'admin' and set(me['features']) == set(accounts.FEATURE_KEYS), me
assert get('/api/status', second2)[0] == 200 and {p['id'] for p in get('/api/posts', second2)[1]['posts']} == {'901'}
assert page('/memes/', second2)[0] == 200
assert call('GET', '/api/ledger/admin', cookie=second2.replace('board_session', 'ledger_session'))[0] == 200
assert get('/api/comics/list', second2)[0] == 200
# 로그인하면 자기 로그인 값(로그인 키)을 받음. 그 값으로 관리 요청(password 자리·머리글)도 됨
code, body, set_cookie = call('POST', '/api/board/session', {'action': 'login', 'login_id': 'second', 'password': 'pw3456'})
mtoken = body['token']
assert code == 200 and body['role'] == 'admin' and body['manager'] is True and body['owner'] is False
assert mtoken == cookie_of(set_cookie).split('=', 1)[1]
assert get('/api/status', headers={'X-Admin-Token': mtoken})[0] == 200
code, people, _ = ADMIN_USERS({'action': 'list', 'password': mtoken})
assert code == 200 and people['owner'] is False
assert ADMIN_USERS({'action': 'list'}, second2)[0] == 200          # 쿠키만으로도
assert call('POST', '/api/board/session', {'action': 'me', 'token': mtoken})[1]['token_ok'] is True
assert call('POST', '/api/board/session', {'action': 'me', 'token': KEY})[1]['token_ok'] is True
assert call('POST', '/api/board/session', {'action': 'me', 'token': 'Secr3t!'})[1]['token_ok'] is False   # 비밀번호는 키가 아님
# 로그인 키를 모르는 화면(가계부 화면에서 로그인 등)에는 me가 관리자 쿠키의 로그인 값을 알려 줌. 회원 쿠키에는 주지 않음
assert call('POST', '/api/board/session', {'action': 'me'}, second2)[1]['token'] == second2.split('=', 1)[1]
assert 'token' not in call('POST', '/api/board/session', {'action': 'me'}, bare)[1]
# 예전 관리자 암호 로그인·만화·동영상 쿠키 로그인은 관리자 키를 주지 않음
for path in ('/api/login', '/api/comics/session', '/api/videos/session'):
    code, body, _ = call('POST', path, {'password': mtoken})
    assert 'token' not in body and code in (200, 401, 410), (path, code, body)
# FM키워드 줄 스크립트 키: 원래 관리자만 만들고, 그 키로 게시판(머리글)·FM 관리 요청을 씀
assert ADMIN_USERS({'action': 'script-key', 'password': mtoken})[0] == 403
code, people, _ = ADMIN_USERS({'action': 'script-key', 'password': KEY})
skey = people['script_key']
assert code == 200 and skey.startswith('fmk_') and people['script_key_set'], people
assert get('/api/status', headers={'X-Admin-Token': skey})[0] == 200
assert ADMIN_USERS({'action': 'list', 'password': skey})[0] == 401        # 회원 관리에는 못 씀
assert call('POST', '/api/fm-link', {'action': 'add', 'group_id': 99999, 'board': 'x', 'keyword': 'y', 'password': skey})[0] != 401
# 권한 받은 회원도 회원 관리는 하지만, 관리자 권한을 주고 빼거나 다른 관리자를 바꾸지는 못함
accounts.signup('third', '셋째', 'pw7890')
uid3 = accounts.people()['pending'][0]['id']
assert ADMIN_USERS({'action': 'approve', 'user_id': uid3, 'password': mtoken})[0] == 200
assert ADMIN_USERS({'action': 'features', 'user_id': uid3, 'features': ['memes'], 'password': mtoken})[0] == 200
code, body, _ = ADMIN_USERS({'action': 'manager', 'user_id': uid3, 'on': True, 'password': mtoken})
assert code == 403 and '원래 관리자' in body['message'], body
for action in ('revoke', 'remove', 'reset', 'manager'):
    assert ADMIN_USERS({'action': action, 'user_id': uid2, 'on': False, 'password': mtoken})[0] == 403, action
assert ADMIN_USERS({'action': 'remove', 'user_id': admin_id, 'password': mtoken})[0] == 400       # 원래 관리자 줄은 누구도
# 권한은 허락한 사람에게만, on은 참·거짓만
assert ADMIN_USERS({'action': 'manager', 'user_id': uid3, 'on': 'yes', 'password': P})[0] == 400
accounts.signup('fourth', '넷째', 'pw7890')
uid4 = accounts.people()['pending'][0]['id']
assert ADMIN_USERS({'action': 'manager', 'user_id': uid4, 'on': True, 'password': P})[0] == 400
# 관리자 권한을 받은 회원도 자기 비밀번호는 바꿈
code, body, _ = call('POST', '/api/board/session', {'action': 'password', 'password': 'pw3456', 'new_password': 'pw3457'}, second2)
assert code == 200, body
assert ADMIN_USERS({'action': 'list', 'password': mtoken})[0] == 401     # 다른 기기(로그인 값)는 끊김
mtoken = call('POST', '/api/board/session', {'action': 'login', 'login_id': 'second', 'password': 'pw3457'})[1]['token']
assert ADMIN_USERS({'action': 'list', 'password': mtoken})[0] == 200
# 권한을 빼면 그 즉시 막힘 (로그인은 그대로, 받은 기능만)
code, people, _ = ADMIN_USERS({'action': 'manager', 'user_id': uid2, 'on': False, 'password': P})
assert code == 200 and not [m for m in people['members'] if m['id'] == uid2][0]['manager']
assert call('POST', '/api/board/session', {'action': 'me'}, second2)[1]['role'] == 'member'
assert get('/api/status', second2)[0] == 403 and get('/api/status', headers={'X-Admin-Token': mtoken})[0] == 401
assert ADMIN_USERS({'action': 'list', 'password': mtoken})[0] == 401
assert call('POST', '/api/board/session', {'action': 'me', 'token': mtoken}, second2)[1]['token_ok'] is False
# 허락을 취소하면 관리자 권한도 빠짐 (다시 허락해도 회원으로)
ADMIN_USERS({'action': 'manager', 'user_id': uid3, 'on': True, 'password': P})
assert accounts.is_manager(uid3)
ADMIN_USERS({'action': 'revoke', 'user_id': uid3, 'password': P})
assert not accounts.is_manager(uid3)
print('MANAGER OK')

# 7-1) 관리자 로그인 값은 기억하는데 쿠키가 없는 기기(쿠키를 지움): me에 로그인 값을 보내면 쿠키 둘을 다시 줌.
# 회원의 로그인 값이나 풀린 값으로는 쿠키를 주지 않음
code, body, cookies = call('POST', '/api/board/session', {'action': 'me', 'token': KEY}, all_cookies=True)
assert code == 200 and body['role'] == 'admin' and body['token_ok'] is True, body
assert sorted(c.split('=', 1)[0] for c in cookies) == ['board_session', 'ledger_session'] and all(c.split(';')[0].endswith('=' + KEY) for c in cookies), cookies
assert get('/api/status', 'board_session=' + KEY)[0] == 200
code, body, cookies = call('POST', '/api/board/session', {'action': 'me', 'token': KEY}, admin, all_cookies=True)
assert body['role'] == 'admin' and cookies == []                     # 이미 그 쿠키면 다시 주지 않음
code, body, cookies = call('POST', '/api/board/session', {'action': 'me', 'token': 'nope'}, all_cookies=True)
assert body['role'] is None and body['token_ok'] is False and cookies == []
print('ADMIN COOKIE AGAIN OK')

# 8) 원래 관리자가 로그아웃하면 그 로그인 키도 풀림
assert call('POST', '/api/board/session', {'action': 'logout'}, admin)[0] == 200
assert get('/api/status', admin)[0] == 401 and ADMIN_USERS({'action': 'list', 'password': KEY})[0] == 401
print('OWNER LOGOUT OK')
