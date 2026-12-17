"""키워드 게시판 손님 계정: 가입 요청 → 관리자가 허락하면, 관리자가 고른 게시판만 볼 수 있어요.

- 가계부 계정(ledger.py)과는 따로예요. 게시판만 허락해도 가계부는 못 봐요.
- 관리자는 여기 계정이 없고 관리자 암호(또는 로그인 키)로 들어와 모든 게시판을 봐요 (web_server.py).
- 손님은 보기만 해요: 읽음·보관 기록은 관리자 것 하나라서 손님이 읽어도 남기지 않아요.
"""
import hashlib
import hmac
import secrets

from storage import _db, _now

NAME_MAX = 20
PASSWORD_MIN = 4
PASSWORD_MAX = 100
PBKDF2_ROUNDS = 120_000
TOKEN_MAX = 200


class BoardAccessError(ValueError):
    """사용자에게 그대로 보여 줄 수 있는 거절 이유"""


def _hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), bytes.fromhex(salt), PBKDF2_ROUNDS).hex()
    return digest, salt


def _token_hash(token):
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


def _clean_name(name):
    name = ' '.join(str(name or '').split())
    if not name or len(name) > NAME_MAX:
        raise BoardAccessError(f'이름은 1~{NAME_MAX}자로 넣어 주세요.')
    return name


def _group_ids(conn, user_id):
    """허락받은 게시판 id (지금 있는 게시판만)"""
    return tuple(r[0] for r in conn.execute("""
        SELECT ug.group_id FROM board_user_groups ug JOIN keyword_groups g ON g.id = ug.group_id
        WHERE ug.user_id = ? ORDER BY g.position, g.id""", (user_id,)))


# ==========================================
# 가입 요청·로그인
# ==========================================
def signup(name, password):
    """가입 요청 (관리자가 허락할 때까지 기다려요)"""
    name = _clean_name(name)
    if not isinstance(password, str) or not PASSWORD_MIN <= len(password) <= PASSWORD_MAX:
        raise BoardAccessError(f'비밀번호는 {PASSWORD_MIN}자 이상으로 넣어 주세요.')
    with _db() as conn, conn:
        if conn.execute("SELECT 1 FROM board_users WHERE name = ?", (name,)).fetchone():
            raise BoardAccessError('이미 있는 이름이에요. 다른 이름을 써 주세요.')
        digest, salt = _hash_password(password)
        conn.execute("INSERT INTO board_users(name, pw_hash, salt, status, created_at) VALUES(?, ?, ?, 'pending', ?)",
                     (name, digest, salt, _now()))


def login(name, password):
    """이름·비밀번호가 맞고 허락받았으면 (쿠키에 넣을 값, 사람).
    틀리면 BoardAccessError('wrong'), 허락 전이면 BoardAccessError('pending')"""
    name = ' '.join(str(name or '').split())
    if not name or not isinstance(password, str) or not password:
        raise BoardAccessError('wrong')
    with _db() as conn, conn:
        row = conn.execute("SELECT * FROM board_users WHERE name = ?", (name,)).fetchone()
        if not row:
            # 없는 이름도 같은 시간이 걸리게 (이름이 있는지 알아내지 못하게)
            _hash_password(password)
            raise BoardAccessError('wrong')
        digest, _ = _hash_password(password, row['salt'])
        if not hmac.compare_digest(digest, row['pw_hash']):
            raise BoardAccessError('wrong')
        if row['status'] != 'approved':
            raise BoardAccessError('pending')
        token = secrets.token_urlsafe(32)
        now = _now()
        conn.execute("INSERT INTO board_sessions(token_hash, user_id, created_at, last_seen) VALUES(?, ?, ?, ?)",
                     (_token_hash(token), row['id'], now, now))
        return token, {'id': row['id'], 'name': row['name'], 'groups': list(_group_ids(conn, row['id']))}


def user_for_token(token):
    """쿠키 값으로 로그인한 손님 {'id', 'name', 'groups'(볼 수 있는 게시판 id 묶음)}. 허락이 취소됐거나 없으면 None.
    마지막으로 쓴 시각은 하루에 한 번만 고쳐요"""
    if not token or len(token) > TOKEN_MAX:
        return None
    th = _token_hash(token)
    with _db() as conn:
        row = conn.execute("""SELECT u.id, u.name, u.status, s.last_seen FROM board_sessions s JOIN board_users u ON u.id = s.user_id
                              WHERE s.token_hash = ?""", (th,)).fetchone()
        if not row or row['status'] != 'approved':
            return None
        if (row['last_seen'] or '')[:10] != _now()[:10]:
            with conn:
                conn.execute("UPDATE board_sessions SET last_seen = ? WHERE token_hash = ?", (_now(), th))
        return {'id': row['id'], 'name': row['name'], 'groups': _group_ids(conn, row['id'])}


def logout(token):
    if token and len(token) <= TOKEN_MAX:
        with _db() as conn, conn:
            conn.execute("DELETE FROM board_sessions WHERE token_hash = ?", (_token_hash(token),))


# ==========================================
# 관리자: 가입 요청 허락·거절, 허락 취소, 볼 수 있는 게시판 고르기
# ==========================================
def people():
    """{'pending': [...], 'members': [...], 'groups': [...]} (관리 패널용). members의 groups는 볼 수 있는 게시판 id"""
    with _db() as conn:
        rows = conn.execute("SELECT id, name, status, created_at, approved_at FROM board_users ORDER BY id").fetchall()
        members = [{'id': r['id'], 'name': r['name'], 'approved_at': r['approved_at'], 'groups': list(_group_ids(conn, r['id'])),
                    'last_seen': conn.execute("SELECT MAX(last_seen) FROM board_sessions WHERE user_id = ?", (r['id'],)).fetchone()[0]}
                   for r in rows if r['status'] == 'approved']
        groups = [dict(r) for r in conn.execute("SELECT id, name, site FROM keyword_groups ORDER BY position, id")]
    pending = [{'id': r['id'], 'name': r['name'], 'requested_at': r['created_at']} for r in rows if r['status'] == 'pending']
    return {'pending': pending, 'members': members, 'groups': groups}


def _target(conn, user_id):
    row = conn.execute("SELECT * FROM board_users WHERE id = ?", (user_id,)).fetchone()
    if not row:
        raise BoardAccessError('없는 사람이에요.')
    return row


def _clean_groups(conn, group_ids):
    if not isinstance(group_ids, list) or any(type(g) is not int for g in group_ids):
        raise BoardAccessError('게시판을 다시 골라 주세요.')
    known = {r[0] for r in conn.execute("SELECT id FROM keyword_groups")}
    if any(g not in known for g in group_ids):
        raise BoardAccessError('없는 게시판이 있어요. 화면을 새로 고쳐 주세요.')
    return sorted(set(group_ids))


def set_groups(user_id, group_ids):
    """볼 수 있는 게시판을 group_ids(게시판 id 목록)로 바꿔요"""
    with _db() as conn, conn:
        _target(conn, user_id)
        group_ids = _clean_groups(conn, group_ids)
        conn.execute("DELETE FROM board_user_groups WHERE user_id = ?", (user_id,))
        conn.executemany("INSERT INTO board_user_groups(user_id, group_id) VALUES(?, ?)", [(user_id, g) for g in group_ids])


def approve(user_id, group_ids=None):
    """가입 요청 허락. group_ids가 있으면 볼 수 있는 게시판도 함께 정해요"""
    with _db() as conn, conn:
        row = _target(conn, user_id)
        if row['status'] == 'approved':
            raise BoardAccessError('이미 허락한 사람이에요.')
        if group_ids is not None:
            group_ids = _clean_groups(conn, group_ids)
            conn.execute("DELETE FROM board_user_groups WHERE user_id = ?", (user_id,))
            conn.executemany("INSERT INTO board_user_groups(user_id, group_id) VALUES(?, ?)", [(user_id, g) for g in group_ids])
        conn.execute("UPDATE board_users SET status = 'approved', approved_at = ? WHERE id = ?", (_now(), user_id))


def reject(user_id):
    """가입 요청 거절: 요청을 지워 그 이름으로 다시 요청할 수 있게 해요. 이미 허락한 사람은 revoke로"""
    with _db() as conn, conn:
        row = _target(conn, user_id)
        if row['status'] != 'pending':
            raise BoardAccessError('허락을 기다리는 사람이 아니에요.')
        conn.execute("DELETE FROM board_user_groups WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM board_users WHERE id = ?", (user_id,))


def revoke(user_id):
    """허락 취소: 다시 허락을 기다리는 상태로 돌리고 로그인한 기기는 모두 끊어요 (고른 게시판은 남겨 둬요)"""
    with _db() as conn, conn:
        row = _target(conn, user_id)
        if row['status'] != 'approved':
            raise BoardAccessError('허락한 사람이 아니에요.')
        conn.execute("UPDATE board_users SET status = 'pending', approved_at = NULL WHERE id = ?", (user_id,))
        conn.execute("DELETE FROM board_sessions WHERE user_id = ?", (user_id,))


def remove(user_id):
    """사람을 아예 지워요 (가입 요청·허락 모두, 로그인한 기기도 끊어요)"""
    with _db() as conn, conn:
        _target(conn, user_id)
        conn.execute("DELETE FROM board_sessions WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM board_user_groups WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM board_users WHERE id = ?", (user_id,))
