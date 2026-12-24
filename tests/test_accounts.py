"""하나로 합친 계정 (accounts.py): 게시판 회원 옮기기, 기능 권한으로 거르기, '같은 사람?' 합치기·따로 두기.

- 옮기기(migrate): 가계부 계정에 아이디(=이름)를 붙이고, 허락받은 가족 계정에는 YeYe홈 기능을 켜 두고,
  게시판 회원은 아이디·비밀번호 그대로 옮겨(모든 기능 꺼짐, 볼 게시판은 그대로) 같은 이름이면 '같은 사람?' 표시. 한 번만
- 기능 거르기: 가계부 사람 목록·메모 받는 사람은 그 기능을 받은 사람만 (has_feature_sql)
- 합치기: 게시판 회원의 기능·게시판을 기존 계정에 더하고 게시판 회원은 지움. 따로 두기: 표시만 지움
- 원래 관리자 합치기(merge_owner): 관리자 암호로 로그인하던 원래 관리자 줄에 thesing87 계정의 아이디·비밀번호·기록을 옮김 (한 번, 백업 뒤)
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT
import tempfile
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, accounts, ledger
from storage import _db, _now, _set_meta

storage.init_db()
g_car, _ = storage.save_group(None, '캐스퍼', [{'board': 'car', 'keyword': '캐스퍼'}])
g_sec, _ = storage.save_group(None, '비밀', [{'board': 'car', 'keyword': '비밀'}])

# ---------- 예전 DB 흉내: 가계부 가족 계정(아이디 없음)과 게시판 회원
with _db() as conn, conn:
    ledger._ensure_admin(conn)
    conn.execute("DELETE FROM meta WHERE key = 'accounts_unified'")
    digest, salt = accounts.hash_password('mom123')
    mom = conn.execute("INSERT INTO ledger_users(name, pw_hash, salt, status, created_at, approved_at) VALUES('엄마', ?, ?, 'approved', ?, ?)",
                       (digest, salt, _now(), _now())).lastrowid
    digest, salt = accounts.hash_password('wait12')
    waiting = conn.execute("INSERT INTO ledger_users(name, pw_hash, salt, status, created_at) VALUES('기다림', ?, ?, 'pending', ?)",
                           (digest, salt, _now())).lastrowid
    # 이름이 아이디처럼 생긴 가계부 계정: 게시판 회원 아이디와 겹침
    digest, salt = accounts.hash_password('dupe12')
    dupe = conn.execute("INSERT INTO ledger_users(name, pw_hash, salt, status, created_at, approved_at) VALUES('guest1', ?, ?, 'approved', ?, ?)",
                        (digest, salt, _now(), _now())).lastrowid
    conn.execute("UPDATE ledger_users SET login_id = NULL")
    def board_user(login_id, name, password, status, groups):
        digest, salt = accounts.hash_password(password)
        uid = conn.execute("""INSERT INTO board_users(login_id, name, pw_hash, salt, status, note, created_at, approved_at)
                              VALUES(?, ?, ?, ?, ?, '한마디', ?, ?)""", (login_id, name, digest, salt, status, _now(), _now())).lastrowid
        conn.executemany("INSERT INTO board_user_groups(user_id, group_id) VALUES(?, ?)", [(uid, g) for g in groups])
        conn.execute("INSERT INTO board_sessions(token_hash, user_id, created_at, last_seen) VALUES('x' || ?, ?, ?, ?)", (uid, uid, _now(), _now()))
        return uid
    board_user('momboard', '엄마', 'board1', 'approved', [g_car])      # 가계부 '엄마'와 이름이 같음
    board_user('guest1', '손님', 'guest12', 'approved', [g_car, g_sec, 9999])   # 아이디가 가계부 계정과 겹침, 없는 게시판
    board_user('newbie', '새사람', 'newbie1', 'pending', [])

# ---------- 1) 옮기기
with _db() as conn, conn:
    accounts.migrate(conn)
with _db() as conn, conn:
    accounts.migrate(conn)          # 두 번 불러도 한 번만
    rows = {r['login_id']: dict(r) for r in conn.execute("SELECT * FROM ledger_users")}
    assert conn.execute("SELECT COUNT(*) FROM board_sessions").fetchone()[0] == 0     # 게시판 로그인은 끊음 (다시 로그인)
assert len(rows) == 7, sorted(rows)
assert rows['엄마']['id'] == mom and rows['기다림']['id'] == waiting and rows['guest1']['id'] == dupe
# 게시판 회원: 같은 이름이면 이름 뒤에 아이디를 붙이고 '같은 사람?' 표시, 아이디가 겹치면 _를 붙임
assert rows['momboard']['name'] == '엄마 (momboard)' and rows['momboard']['same_as'] == mom
assert rows['guest1_']['name'] == '손님' and rows['guest1_']['same_as'] is None and rows['guest1_']['note'] == '한마디'
assert rows['newbie']['status'] == 'pending'

people = accounts.people()
by_login = {p['login_id']: p for p in people['pending'] + people['members']}
# 허락받은 가족 계정만 YeYe홈 기능(게임 포함, family_games), 게시판 회원은 모두 꺼짐 (볼 게시판은 그대로, 없는 게시판은 뺌)
assert by_login['엄마']['features'] == ['yeye', 'ledger', 'card', 'duty', 'memo', 'interior', 'games']
assert by_login['guest1']['features'] == list(accounts.FAMILY_FEATURES)
assert by_login['기다림']['features'] == []
assert by_login['momboard']['features'] == [] and by_login['momboard']['groups'] == [g_car]
assert by_login['guest1_']['features'] == [] and by_login['guest1_']['groups'] == [g_car, g_sec]
assert by_login['momboard']['same_as'] == {'id': mom, 'name': '엄마'}
assert [p['login_id'] for p in people['pending']] == ['기다림', 'newbie']
assert [f['key'] for f in people['features']] == list(accounts.FEATURE_KEYS)
print('MIGRATE OK')

# ---------- 2) 로그인: 예전 가계부 계정은 이름(=아이디)으로, 게시판 회원은 예전 아이디·비밀번호 그대로
token, user = accounts.login('엄마', 'mom123')
assert user['name'] == '엄마' and 'ledger' in user['features'] and accounts.user_for_token(token)['id'] == mom
token_b, user_b = accounts.login('GUEST1_', 'guest12')
assert user_b['features'] == [] and user_b['groups'] == [g_car, g_sec]
for bad in (('momboard', 'nope12'), ('없는사람', 'x'), ('', 'wrong')):
    try:
        accounts.login(*bad)
        raise AssertionError(bad)
    except accounts.AccountError as e:
        assert str(e) == 'wrong'
try:
    accounts.login('newbie', 'newbie1')
    raise AssertionError('허락 전 로그인')
except accounts.AccountError as e:
    assert str(e) == 'pending'
# 원래 관리자도 자기 비밀번호로 (관리자 암호는 없어요). 비밀번호를 정하기 전에는 로그인 못 함
for bad in (('', 'Secr3t!'), ('임기범', 'Secr3t!')):
    try:
        accounts.login(*bad)
        raise AssertionError(bad)
    except accounts.AccountError as e:
        assert str(e) == 'wrong'
accounts.set_owner_password('Secr3t!')
token_a, user_a = accounts.login('임기범', 'Secr3t!')
assert user_a['admin'] and user_a['owner'] and user_a['features'] == list(accounts.FEATURE_KEYS)
# 원래 관리자도 자기 비밀번호를 바꿈
accounts.change_password(user_a['id'], 'Secr3t!', 'Secr3t!2', keep_token=token_a)
assert accounts.user_for_token(token_a) and accounts.login('임기범', 'Secr3t!2')[1]['owner']
print('LOGIN OK')

# ---------- 3) 기능 거르기: 가계부 사람 목록·메모 받는 사람은 그 기능을 받은 사람만 (관리자는 늘)
def ledger_people():
    return [m['name'] for m in ledger.state('')['members']]
assert ledger_people() == ['임기범', '엄마', 'guest1'], ledger_people()
uid_b = by_login['guest1_']['id']
accounts.set_features(uid_b, ['board', 'ledger'])
assert '손님' in ledger_people()
accounts.set_features(uid_b, ['board'])
assert '손님' not in ledger_people()
with _db() as conn:
    sql = f"SELECT name FROM ledger_users u WHERE {accounts.has_feature_sql('u', 'memo')} ORDER BY id"
    assert [r[0] for r in conn.execute(sql)] == ['임기범', '엄마', 'guest1']
# 관리자 권한을 받은 회원은 기능을 켜지 않아도 모든 목록에 (관리자처럼). 빼면 다시 받은 기능만
accounts.set_manager(uid_b, True)
assert '손님' in ledger_people()
user_b = accounts.user_for_token(token_b)
assert user_b['admin'] and user_b['manager'] and not user_b['owner'] and set(user_b['features']) == set(accounts.FEATURE_KEYS)
accounts.set_manager(uid_b, False)
assert '손님' not in ledger_people() and not accounts.user_for_token(token_b)['admin']
try:
    accounts.has_feature_sql('u', "x' OR 1=1 --")
    raise AssertionError('모르는 기능')
except ValueError:
    pass
# 기능을 끄면 다음 요청부터 (로그인은 그대로)
assert accounts.user_for_token(token_b)['features'] == ['board']
print('FEATURE FILTER OK')

# ---------- 4) '같은 사람?' 합치기: 기능·게시판을 기존 계정에 더하고 게시판 회원은 지움
src = by_login['momboard']['id']
accounts.set_features(src, ['board', 'memes'])
try:
    accounts.merge(src, dupe)          # 표시된 계정이 아니면 못 합침
    raise AssertionError('엉뚱한 합치기')
except accounts.AccountError:
    pass
accounts.merge(src, mom)
people = accounts.people()
by_login = {p['login_id']: p for p in people['pending'] + people['members']}
assert 'momboard' not in by_login
assert by_login['엄마']['features'] == ['board', 'memes', 'yeye', 'ledger', 'card', 'duty', 'memo', 'interior', 'games']
assert by_login['엄마']['groups'] == [g_car]
print('MERGE OK')

# ---------- 5) 따로 두기: 표시만 지움
with _db() as conn, conn:
    conn.execute("UPDATE ledger_users SET same_as = ? WHERE login_id = 'guest1_'", (dupe,))
assert any(p['same_as'] for p in accounts.people()['members'])
accounts.keep_apart(uid_b)
assert all(p['same_as'] is None for p in accounts.people()['members'])
print('APART OK')

# ---------- 6) 새 가입은 모두 꺼진 채, 아이디·이름이 겹치면 거절. 관리자는 바꿀 수 없음
accounts.signup('fresh1', '새로', 'fresh12')
for args in (('fresh1', '다른', 'fresh12'), ('other1', '엄마', 'fresh12'), ('Ab', '짧음', 'fresh12'), ('other2', '비번', '123')):
    try:
        accounts.signup(*args)
        raise AssertionError(args)
    except accounts.AccountError:
        pass
fresh = [p for p in accounts.people()['pending'] if p['login_id'] == 'fresh1'][0]
accounts.approve(fresh['id'])
assert [p for p in accounts.people()['members'] if p['login_id'] == 'fresh1'][0]['features'] == []
admin_id = [p for p in accounts.people()['members'] if p['admin']][0]['id']
for fn in (lambda: accounts.set_features(admin_id, []), lambda: accounts.remove(admin_id), lambda: accounts.revoke(admin_id)):
    try:
        fn()
        raise AssertionError('관리자를 바꿈')
    except accounts.AccountError:
        pass
# 가입한 페이지의 기능만 켜짐: 주소의 첫 칸으로 정하고, 딱 맞는 기능이 없는 곳(대시보드·관리자 페이지·모르는 주소)은 없음
for page, want in (('/duty/', 'duty'), ('/cards/', 'card'), ('/games/sudoku/', 'games'), ('/board/', 'board'), ('/yeye/?x=1#a', 'yeye'),
                   ('/', ''), ('/admin/', ''), ('/ai/', ''), ('/nas/', ''), ('/card/', ''), ('', ''), (None, ''), (['duty'], ''), ('/nope/duty/', '')):
    assert accounts.page_feature(page) == want, (page, accounts.page_feature(page))
accounts.signup('paged1', '근무만', 'paged12', page='/duty/')
paged = [p for p in accounts.people()['pending'] if p['login_id'] == 'paged1'][0]
assert paged['signup'] == {'key': 'duty', 'label': '근무표'} and paged['features'] == [], paged
assert fresh['signup'] is None
accounts.approve(paged['id'])
of = lambda uid: [p for p in accounts.people()['members'] + accounts.people()['pending'] if p['id'] == uid][0]
assert of(paged['id'])['features'] == ['duty'] and of(paged['id'])['signup'] is None
# 관리자가 끈 뒤 허락을 취소했다 다시 허락해도 되살아나지 않음
accounts.set_features(paged['id'], ['memo'])
accounts.revoke(paged['id'])
accounts.approve(paged['id'])
assert of(paged['id'])['features'] == ['memo']
accounts.remove(paged['id'])
# 가계부 화면의 허락은 가족 기능도 켬
accounts.signup('family2', '가족둘', 'family2')
fam = [p for p in accounts.people()['pending'] if p['login_id'] == 'family2'][0]
ledger.approve(fam['id'])
assert [p for p in accounts.people()['members'] if p['login_id'] == 'family2'][0]['features'] == list(accounts.FAMILY_FEATURES)
print('SIGNUP OK')

# ---------- 7) 배포 뒤 처음 켜질 때: 옮기기 전에 DB를 통째로 백업 (백업이 안 되면 옮기지 않고 멈춤)
import sqlite3, glob, shutil
from config import BACKUP_DIR
def restart():
    storage._initialized = False
    storage.init_db()
with _db() as conn, conn:
    conn.execute("DELETE FROM meta WHERE key = 'accounts_unified'")
    digest, salt = accounts.hash_password('later12')
    conn.execute("""INSERT INTO board_users(login_id, name, pw_hash, salt, status, note, created_at, approved_at)
                    VALUES('later1', '나중', ?, ?, 'approved', '', ?, ?)""", (digest, salt, _now(), _now()))
# 백업 폴더 자리에 파일이 있으면 백업 실패 → 옮기지 않음
shutil.rmtree(BACKUP_DIR, ignore_errors=True)
open(BACKUP_DIR, 'w').close()
storage._initialized = False
try:
    storage.init_db()
    raise AssertionError('백업 없이 옮김')
except OSError:
    pass
os.remove(BACKUP_DIR)
with storage.closing(storage._connect()) as conn:
    assert storage._get_meta(conn, 'accounts_unified') is None
    assert not conn.execute("SELECT 1 FROM ledger_users WHERE login_id = 'later1'").fetchone()
# 다시 켜면 백업을 만든 뒤 옮김. 백업에는 옮기기 전 그대로 (게시판 회원 있음, 합친 표시 없음)
restart()
backups = glob.glob(os.path.join(BACKUP_DIR, 'board-before-accounts-*.db'))
assert len(backups) == 1 and not glob.glob(os.path.join(BACKUP_DIR, '*.part')), backups
with storage.closing(sqlite3.connect(backups[0])) as b:
    assert b.execute("SELECT COUNT(*) FROM board_users WHERE login_id = 'later1'").fetchone()[0] == 1
    assert b.execute("SELECT COUNT(*) FROM meta WHERE key = 'accounts_unified'").fetchone()[0] == 0
    assert b.execute("SELECT COUNT(*) FROM ledger_users WHERE login_id = 'later1'").fetchone()[0] == 0
with _db() as conn:
    assert conn.execute("SELECT 1 FROM ledger_users WHERE login_id = 'later1'").fetchone()
# 이미 옮겼으면 다시 켜도 백업을 더 만들지 않음
restart()
assert len(glob.glob(os.path.join(BACKUP_DIR, 'board-before-accounts-*.db'))) == 1
print('BACKUP BEFORE MIGRATE OK')

# ---------- 7) 원래 관리자 합치기: 원래 관리자 줄(이름·기록 그대로)에 thesing87 계정의 아이디·비밀번호·기록을 옮기고 그 줄은 지움
from config import OWNER_LOGIN_ID
assert OWNER_LOGIN_ID == 'thesing87'
with _db() as conn, conn:
    owner_id = ledger._ensure_admin(conn)
    conn.execute("DELETE FROM meta WHERE key = 'owner_merged'")
    conn.execute("UPDATE ledger_users SET login_id = '임기범' WHERE id = ?", (owner_id,))
    digest, salt = accounts.hash_password('mine123')
    t_id = conn.execute("""INSERT INTO ledger_users(login_id, name, pw_hash, salt, status, created_at, approved_at, is_manager)
                           VALUES('thesing87', '임기범 (thesing87)', ?, ?, 'approved', ?, ?, 1)""", (digest, salt, _now(), _now())).lastrowid
    conn.execute("INSERT INTO user_groups(user_id, group_id) VALUES(?, ?)", (t_id, g_car))
    # 사람마다 하나인 표(카드 설정): 둘 다 있으면 원래 관리자 것을 남김, 연결 키는 thesing87 것만 있어 옮김
    conn.execute("INSERT INTO card_settings(user_id, line) VALUES(?, 0)", (owner_id,))
    conn.execute("INSERT INTO card_settings(user_id, line) VALUES(?, 1)", (t_id,))
    conn.execute("INSERT INTO ledger_hook_keys(user_id, key_hash, hint, created_at) VALUES(?, 'h1', '', ?)", (t_id, _now()))
    conn.execute("UPDATE ledger_users SET same_as = ? WHERE login_id = 'momboard'", (t_id,))
t_user = {'id': t_id, 'name': '임기범 (thesing87)', 'admin': True}
cat = ledger.state('')['categories'][0]['id']
entry = ledger.add_entry(t_user, 12000, '2026-12-01', cat, 'thesing87 기록')
t_token, _ = accounts.login('thesing87', 'mine123')
# 앱이 다시 켜질 때 한 번: 먼저 백업 (board-before-owner-*.db)
restart()
assert len(glob.glob(os.path.join(BACKUP_DIR, 'board-before-owner-*.db'))) == 1
with _db() as conn:
    rows = conn.execute("SELECT * FROM ledger_users WHERE id IN (?, ?)", (owner_id, t_id)).fetchall()
    assert [r['id'] for r in rows] == [owner_id], [dict(r) for r in rows]
    o = rows[0]
    assert (o['login_id'], o['name'], o['is_admin'], o['is_manager']) == ('thesing87', '임기범', 1, 0), dict(o)
    assert conn.execute("SELECT user_id FROM ledger_entries WHERE id = ?", (entry,)).fetchone()[0] == owner_id
    assert conn.execute("SELECT line FROM card_settings WHERE user_id = ?", (owner_id,)).fetchone()[0] == 0
    assert not conn.execute("SELECT 1 FROM card_settings WHERE user_id = ?", (t_id,)).fetchone()
    assert conn.execute("SELECT user_id FROM ledger_hook_keys WHERE key_hash = 'h1'").fetchone()[0] == owner_id
    assert conn.execute("SELECT same_as FROM ledger_users WHERE login_id = 'momboard'").fetchone()[0] == owner_id
    assert not conn.execute("SELECT 1 FROM user_groups WHERE user_id = ?", (t_id,)).fetchone()
# thesing87 비밀번호로 원래 관리자, 로그인해 있던 기기도 그대로 원래 관리자. 예전 비밀번호(관리자 줄)는 더 안 됨
me = accounts.user_for_token(t_token)
assert me['id'] == owner_id and me['owner'] and me['login_id'] == 'thesing87'
assert accounts.login('thesing87', 'mine123')[1]['owner']
try:
    accounts.login('thesing87', 'Secr3t!2')
    raise AssertionError('예전 비밀번호')
except accounts.AccountError:
    pass
# 한 번만 (다시 켜도 백업·합치기를 하지 않음)
restart()
assert len(glob.glob(os.path.join(BACKUP_DIR, 'board-before-owner-*.db'))) == 1
# 비상용 비밀번호 다시 정하기: 로그인한 기기는 끊김
assert accounts.set_owner_password('newpass1') == 'thesing87'
assert accounts.user_for_token(t_token) is None and accounts.login('thesing87', 'newpass1')[1]['owner']
# FM키워드 줄 스크립트 키: 새로 만들면 예전 키는 풀림
assert not accounts.script_key_set() and not accounts.script_key_ok('fmk_x')
k1 = accounts.new_script_key(); k2 = accounts.new_script_key()
assert accounts.script_key_ok(k2) and not accounts.script_key_ok(k1) and accounts.script_key_set()
print('MERGE OWNER OK')

