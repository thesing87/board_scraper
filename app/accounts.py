"""하나로 합친 계정: 모든 기능(대시보드·게시판·밈·…·가계부·근무표·메모·…)에 같은 아이디로 로그인해요.

- 계정은 가계부 계정 표(ledger_users)에 있어요. 가계부·근무표·메모·카드 기록과 휴대폰 앱이 모두 이 표에 묶여 있어서예요.
  예전 키워드 게시판 회원(board_users)은 처음 한 번 여기로 옮겨요 (storage.init_db → migrate).
- 로그인은 아이디(login_id)와 비밀번호로 해요. 예전 가계부 계정은 이름이 곧 아이디라 평소처럼 로그인돼요.
  이름(name)은 근무표·메모·가계부에 보일 이름이라 겹치면 안 돼요.
- 원래 관리자(is_admin=1, 한 사람)도 다른 회원처럼 자기 아이디(OWNER_LOGIN_ID, 기본 thesing87)·비밀번호로 로그인하고 모든 기능을 써요.
  관리자 암호는 없어요. 비밀번호를 잊으면 NAS에서 app/owner_password.py로 다시 정해요.
- 원래 관리자가 관리자 권한을 준 회원(is_manager=1)은 자기 아이디·비밀번호로 로그인하고 관리자처럼 모든 기능을 써요.
  관리자 키를 따로 받지 않고 로그인으로 확인해서, 권한을 빼거나 허락을 취소하면 그 즉시 관리자 기능이 막혀요.
  권한을 주고 빼는 일과 권한 받은 사람을 바꾸는 일은 원래 관리자만 해요 (web_server._handle_admin_users).
- 회원은 관리자가 켜 준 기능(user_features)만 써요. 게시판을 켜 주면 관리자가 고른 게시판(user_groups)만 봐요.
  새 회원은 가입한 페이지의 기능만 켜진 채로 시작해요: 가입 요청에 그 기능(signup_feature)을 적어 두고 관리자가 허락하면 켜요.
  대시보드처럼 딱 맞는 기능이 없는 곳에서 가입했으면 모두 꺼진 채로 시작해요.
- '게임'을 켜 준 회원은 모든 게임을 해요. 관리자가 게임을 하나씩 고르면(user_games) 고른 게임만 하고, 새로 생긴 게임도 켜 줘야 해요.
- 로그인하면 쿠키 값(무작위)을 주고 DB에는 그 sha256만 둬요 (ledger_sessions). 허락을 취소하면 로그인도 모두 끊어요.
"""
import hashlib
import hmac
import re
import secrets
import sqlite3
from datetime import datetime, timedelta

from storage import _db, _now, _get_meta, _set_meta

NAME_MAX = 20
LOGIN_ID_RE = re.compile(r'^[a-z0-9]{4,20}$')
PASSWORD_MIN = 6
PASSWORD_MAX = 100
NOTE_MAX = 100
TEMP_PASSWORD_LEN = 8
PBKDF2_ROUNDS = 120_000
TOKEN_MAX = 200
# 이 일수 동안 한 번도 쓰지 않은 로그인(세션)은 무효로 하고 하루 한 번 지워요 (쿠키 수명과 같음).
# 휴대폰 앱은 위젯이 3시간마다 접속해 늘 살아 있어요. 세션에 묶인 푸시 토큰도 함께 지워져요
SESSION_IDLE_DAYS = 180
# 허락을 기다리는 가입 요청이 이만큼 쌓이면 새 요청을 받지 않아요 (관리자가 정리하면 다시 받음)
PENDING_MAX = 20

# 관리자가 회원에게 켜 줄 수 있는 기능 (화면 순서). 위쪽 바로가기 메뉴(static/nav.js ITEMS)와 같은 순서·묶음으로 둬요
# (메뉴를 바꾸면 여기도). 통계·NAS 상태는 메뉴에 없고 회원에게는 대시보드 카드로만 보여 사이트 줄 맨 끝에 둬요.
# 주식·노래·충전기·주유비는 회원마다 자기 것만 (주식 종목·추이·알림, 녹음, 등록한 충전기, 자주 가는 곳), NAS 상태는 모두 같은 화면이에요
FEATURES = [
    ('board', '게시판·인기글', 'site'),
    ('memes', '밈', 'site'),
    ('apt', '실거래가', 'site'),
    ('ev', '유지비', 'site'),
    ('charger', '충전기', 'site'),
    ('fuel', '주유비', 'site'),
    ('comics', '만화', 'site'),
    ('videos', '동영상', 'site'),
    ('stats', '통계', 'site'),
    ('nas', 'NAS 상태(대시보드)', 'site'),
    ('yeye', '홈', 'yeye'),
    ('stocks', '주식', 'yeye'),
    ('ledger', '가계부', 'yeye'),
    ('card', '카드', 'yeye'),
    ('duty', '근무표', 'yeye'),
    ('memo', '메모', 'yeye'),
    ('interior', '인테리어', 'yeye'),
    ('karaoke', '노래', 'yeye'),
    ('games', '게임', 'yeye'),
]
FEATURE_KEYS = tuple(k for k, _, _ in FEATURES)
FEATURE_LABELS = {k: label for k, label, _ in FEATURES}
# 가입한 페이지(주소의 첫 칸) → 허락하면 켤 기능. 나머지는 주소와 기능 이름이 같아요. 여기 없는 곳(대시보드·관리자 페이지 등)은 없음
PAGE_FEATURES = {**{k: k for k in FEATURE_KEYS if k not in ('nas', 'card')}, 'cards': 'card'}
# 계정을 합칠 때 이미 가계부를 쓰던 가족 계정에 켜 두는 기능 (휴대폰 앱이 멈추지 않게)
FAMILY_FEATURES = ('yeye', 'ledger', 'card', 'duty', 'memo', 'interior', 'games')


class AccountError(ValueError):
    """사용자에게 그대로 보여 줄 수 있는 거절 이유"""


def page_feature(page):
    """그 페이지에서 가입하면 켤 기능 ('/duty/' → 'duty', '/games/sudoku/' → 'games'). 딱 맞는 기능이 없으면 ''"""
    if not isinstance(page, str):
        return ''
    return PAGE_FEATURES.get(re.split(r'[?#]', page)[0].strip('/').split('/')[0], '')


def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), bytes.fromhex(salt), PBKDF2_ROUNDS).hex()
    return digest, salt


def token_hash(token):
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


def clean_name(name):
    name = ' '.join(str(name or '').split())
    if not name or len(name) > NAME_MAX:
        raise AccountError(f'이름은 1~{NAME_MAX}자로 넣어 주세요.')
    return name


def clean_login_id(login_id):
    login_id = str(login_id or '').strip().lower()
    if not LOGIN_ID_RE.match(login_id):
        raise AccountError('아이디는 영문 소문자·숫자 4~20자로 넣어 주세요.')
    return login_id


def check_password(password):
    if not isinstance(password, str) or not PASSWORD_MIN <= len(password) <= PASSWORD_MAX:
        raise AccountError(f'비밀번호는 {PASSWORD_MIN}자 이상으로 넣어 주세요.')


def has_feature_sql(alias, feature):
    """SQL 조건: 그 사람(alias = ledger_users 별칭)이 관리자(관리자 권한을 받은 회원 포함)이거나 그 기능을 받았어요"""
    if feature not in FEATURE_KEYS:
        raise ValueError(feature)
    return (f"({alias}.is_admin = 1 OR {alias}.is_manager = 1 OR EXISTS (SELECT 1 FROM user_features uf "
            f"WHERE uf.user_id = {alias}.id AND uf.feature = '{feature}'))")


def game_keys():
    """게임들의 이름 (guests.GAMES)"""
    from guests import GAMES
    return tuple(GAMES)


def has_game_sql(alias, game):
    """SQL 조건: 그 사람이 이 게임을 할 수 있어요 ('게임' 기능을 받았고, 게임을 고른 회원이면 이 게임이 들어 있음)"""
    if game not in game_keys():
        raise ValueError(game)
    pick = f"SELECT 1 FROM user_games ug WHERE ug.user_id = {alias}.id"
    return (f"({has_feature_sql(alias, 'games')} AND ({alias}.is_admin = 1 OR {alias}.is_manager = 1 "
            f"OR NOT EXISTS ({pick}) OR EXISTS ({pick} AND ug.game = '{game}')))")


def picked_games(conn, user_id):
    """관리자가 골라 준 게임들. 고르지 않았으면(모든 게임) None"""
    got = {r[0] for r in conn.execute("SELECT game FROM user_games WHERE user_id = ?", (user_id,))}
    return [g for g in game_keys() if g in got] if got else None


def _save_games(conn, user_id, games):
    conn.execute("DELETE FROM user_games WHERE user_id = ?", (user_id,))
    if games is not None:
        conn.executemany("INSERT INTO user_games(user_id, game) VALUES(?, ?)", [(user_id, g) for g in ('', *games)])


def games_of(conn, user_id, features, is_admin=False):
    """할 수 있는 게임들 ('게임' 기능이 없으면 없음)"""
    if 'games' not in features:
        return []
    picked = None if is_admin else picked_games(conn, user_id)
    return list(game_keys()) if picked is None else picked


def features_of(conn, user_id, is_admin=False):
    if is_admin:
        return list(FEATURE_KEYS)
    got = {r[0] for r in conn.execute("SELECT feature FROM user_features WHERE user_id = ?", (user_id,))}
    return [k for k in FEATURE_KEYS if k in got]


def group_ids(conn, user_id):
    """볼 수 있는 게시판 id (지금 있는 게시판만)"""
    return [r[0] for r in conn.execute("""
        SELECT ug.group_id FROM user_groups ug JOIN keyword_groups g ON g.id = ug.group_id
        WHERE ug.user_id = ? ORDER BY g.position, g.id""", (user_id,))]


def public_user(conn, row):
    """화면에 줄 사람 정보 (가계부 화면이 쓰던 id·name·admin에 아이디·기능·게시판을 더함).
    admin: 관리자로 쓰는지 (원래 관리자 owner 또는 관리자 권한을 받은 회원 manager)"""
    owner, manager = bool(row['is_admin']), bool(row['is_manager'])
    admin = owner or manager
    features = features_of(conn, row['id'], admin)
    return {'id': row['id'], 'name': row['name'], 'admin': admin, 'owner': owner, 'manager': manager,
            'login_id': row['login_id'] or '',
            'features': features, 'groups': group_ids(conn, row['id']), 'games': games_of(conn, row['id'], features, admin)}


def _ensure_admin(conn):
    # 가계부와 같은 관리자 줄 (이름은 설정을 따라감)
    import ledger
    return ledger._ensure_admin(conn)


# ==========================================
# 가입 요청·로그인
# ==========================================
def id_taken(login_id):
    """이 아이디를 이미 누가 쓰고 있으면 True. 형식이 틀리면 AccountError"""
    login_id = clean_login_id(login_id)
    with _db() as conn:
        return conn.execute("SELECT 1 FROM ledger_users WHERE login_id = ?", (login_id,)).fetchone() is not None


def signup(login_id, name, password, note='', page=''):
    """회원가입 = 가입 요청 (관리자가 허락할 때까지 기다려요). 아이디를 돌려줘요.
    page: 가입한 페이지 주소. 허락하면 그 페이지의 기능만 켜져요"""
    login_id = clean_login_id(login_id)
    name = clean_name(name)
    check_password(password)
    note = ' '.join(str(note or '').split())[:NOTE_MAX]
    with _db() as conn, conn:
        _ensure_admin(conn)
        if conn.execute("SELECT 1 FROM ledger_users WHERE login_id = ?", (login_id,)).fetchone():
            raise AccountError('이미 쓰고 있는 아이디예요. 다른 아이디를 넣어 주세요.')
        if conn.execute("SELECT 1 FROM ledger_users WHERE name = ?", (name,)).fetchone():
            raise AccountError('이미 있는 이름이에요. 다른 이름을 넣어 주세요.')
        if conn.execute("SELECT COUNT(*) FROM ledger_users WHERE status = 'pending'").fetchone()[0] >= PENDING_MAX:
            raise AccountError('지금은 가입 요청이 많이 밀려 있어요. 나중에 다시 해 주세요.')
        digest, salt = hash_password(password)
        conn.execute("""INSERT INTO ledger_users(login_id, name, pw_hash, salt, status, note, created_at, signup_feature)
                        VALUES(?, ?, ?, ?, 'pending', ?, ?, ?)""", (login_id, name, digest, salt, note, _now(), page_feature(page)))
    return login_id


def _find(conn, login_id):
    """아이디로 (없으면 예전 가계부처럼 이름으로) 찾은 사람 줄"""
    text = ' '.join(str(login_id or '').split())
    if not text:
        return None
    return (conn.execute("SELECT * FROM ledger_users WHERE login_id = ?", (text.lower(),)).fetchone()
            or conn.execute("SELECT * FROM ledger_users WHERE login_id = ?", (text,)).fetchone()
            or conn.execute("SELECT * FROM ledger_users WHERE name = ?", (text,)).fetchone())


def _password_ok(row, password):
    digest, _ = hash_password(password, row['salt'])
    return hmac.compare_digest(digest, row['pw_hash'] or '')


def login(login_id, password):
    """아이디·비밀번호가 맞고 허락받았으면 (쿠키에 넣을 값, 사람). 원래 관리자도 같아요 (관리자 암호는 없어요).
    틀리면 AccountError('wrong'), 허락 전이면 AccountError('pending')"""
    if not isinstance(password, str) or not password:
        raise AccountError('wrong')
    with _db() as conn, conn:
        _ensure_admin(conn)
        row = _find(conn, login_id)
        if not row or not row['pw_hash']:
            hash_password(password)   # 없는 아이디도 같은 시간이 걸리게
            raise AccountError('wrong')
        if not _password_ok(row, password):
            raise AccountError('wrong')
        if row['status'] != 'approved':
            raise AccountError('pending')
        token = secrets.token_urlsafe(32)
        now = _now()
        conn.execute("INSERT INTO ledger_sessions(token_hash, user_id, created_at, last_seen) VALUES(?, ?, ?, ?)",
                     (token_hash(token), row['id'], now, now))
        return token, public_user(conn, row)


def user_for_token(token):
    """쿠키 값으로 로그인한 사람 (허락이 취소됐거나 없으면 None). 마지막으로 쓴 시각은 하루에 한 번만 고쳐요"""
    if not token or len(token) > TOKEN_MAX:
        return None
    th = token_hash(token)
    with _db() as conn:
        row = conn.execute("""SELECT u.*, s.last_seen FROM ledger_sessions s JOIN ledger_users u ON u.id = s.user_id
                              WHERE s.token_hash = ?""", (th,)).fetchone()
        if not row or row['status'] != 'approved':
            return None
        if (row['last_seen'] or '') < _idle_cutoff():
            return None   # 오래 쓰지 않은 로그인 (prune_sessions가 지움)
        if (row['last_seen'] or '')[:10] != _now()[:10]:
            with conn:
                conn.execute("UPDATE ledger_sessions SET last_seen = ? WHERE token_hash = ?", (_now(), th))
        return public_user(conn, row)


def _idle_cutoff():
    return (datetime.now() - timedelta(days=SESSION_IDLE_DAYS)).strftime('%Y-%m-%d %H:%M:%S')


def prune_sessions():
    """SESSION_IDLE_DAYS 동안 쓰지 않은 로그인을 지우고 지운 수를 돌려줘요 (그 기기의 푸시 토큰도 함께)"""
    with _db() as conn, conn:
        return conn.execute("DELETE FROM ledger_sessions WHERE last_seen < ?", (_idle_cutoff(),)).rowcount


def logout(token):
    if token and len(token) <= TOKEN_MAX:
        with _db() as conn, conn:
            conn.execute("DELETE FROM ledger_sessions WHERE token_hash = ?", (token_hash(token),))


def change_password(user_id, old_password, new_password, keep_token=None):
    """본인이 비밀번호 바꾸기: 지금 비밀번호가 맞아야 해요. 지금 쓰는 기기(keep_token)만 남기고 다른 기기는 끊어요"""
    check_password(new_password)
    with _db() as conn, conn:
        row = conn.execute("SELECT * FROM ledger_users WHERE id = ?", (user_id,)).fetchone()
        if not row:
            raise AccountError('바꿀 수 없는 계정이에요.')
        if not isinstance(old_password, str) or not row['pw_hash'] or not _password_ok(row, old_password):
            raise AccountError('지금 비밀번호가 맞지 않아요.')
        digest, salt = hash_password(new_password)
        conn.execute("UPDATE ledger_users SET pw_hash = ?, salt = ? WHERE id = ?", (digest, salt, user_id))
        keep = token_hash(keep_token) if keep_token else ''
        conn.execute("DELETE FROM ledger_sessions WHERE user_id = ? AND token_hash != ?", (user_id, keep))


# ==========================================
# 관리자 페이지: 가입 요청 허락·거절, 기능 켜고 끄기, 볼 게시판, 비밀번호 초기화, 허락 취소, 지우기
# ==========================================
def people():
    """{'pending', 'members', 'groups', 'features', 'games'} (관리자 페이지용)"""
    with _db() as conn, conn:
        _ensure_admin(conn)
        rows = conn.execute("SELECT * FROM ledger_users ORDER BY is_admin DESC, id").fetchall()
        names = {r['id']: r['name'] for r in rows}
        last_seen = {r[0]: r[1] for r in conn.execute("SELECT user_id, MAX(last_seen) FROM ledger_sessions GROUP BY user_id")}
        out = {'pending': [], 'members': []}
        for r in rows:
            item = {'id': r['id'], 'login_id': r['login_id'] or '', 'name': r['name'], 'admin': bool(r['is_admin']),
                    'manager': bool(r['is_manager']),
                    'note': r['note'] or '', 'requested_at': r['created_at'], 'approved_at': r['approved_at'],
                    'last_seen': last_seen.get(r['id']),
                    'features': features_of(conn, r['id'], bool(r['is_admin'] or r['is_manager'])),
                    'groups': group_ids(conn, r['id']),
                    'games': picked_games(conn, r['id']),      # 고르지 않았으면(모든 게임) None
                    # 가입한 페이지의 기능 (허락을 기다리는 동안만, 허락하면 켜짐)
                    'signup': {'key': r['signup_feature'], 'label': FEATURE_LABELS[r['signup_feature']]}
                    if r['signup_feature'] in FEATURE_LABELS else None,
                    'same_as': {'id': r['same_as'], 'name': names[r['same_as']]} if r['same_as'] in names else None}
            out['pending' if r['status'] == 'pending' else 'members'].append(item)
        out['groups'] = [dict(g) for g in conn.execute("SELECT id, name, site FROM keyword_groups ORDER BY position, id")]
    out['features'] = [{'key': k, 'label': label, 'group': group} for k, label, group in FEATURES]
    from guests import GAMES
    out['games'] = [{'key': k, 'label': label} for k, (label, _) in GAMES.items()]
    return out


def _target(conn, user_id):
    row = conn.execute("SELECT * FROM ledger_users WHERE id = ?", (user_id,)).fetchone()
    if not row:
        raise AccountError('없는 사람이에요.')
    if row['is_admin']:
        raise AccountError('관리자는 바꿀 수 없어요.')
    return row


def _clean_features(features):
    if not isinstance(features, list) or any(f not in FEATURE_KEYS for f in features):
        raise AccountError('기능을 다시 골라 주세요.')
    return sorted(set(features))


def _clean_groups(conn, ids):
    if not isinstance(ids, list) or any(type(g) is not int for g in ids):
        raise AccountError('게시판을 다시 골라 주세요.')
    known = {r[0] for r in conn.execute("SELECT id FROM keyword_groups")}
    if any(g not in known for g in ids):
        raise AccountError('없는 게시판이 있어요. 화면을 새로 고쳐 주세요.')
    return sorted(set(ids))


def set_features(user_id, features):
    with _db() as conn, conn:
        _target(conn, user_id)
        features = _clean_features(features)
        conn.execute("DELETE FROM user_features WHERE user_id = ?", (user_id,))
        conn.executemany("INSERT INTO user_features(user_id, feature) VALUES(?, ?)", [(user_id, f) for f in features])


def set_groups(user_id, ids):
    with _db() as conn, conn:
        _target(conn, user_id)
        ids = _clean_groups(conn, ids)
        conn.execute("DELETE FROM user_groups WHERE user_id = ?", (user_id,))
        conn.executemany("INSERT INTO user_groups(user_id, group_id) VALUES(?, ?)", [(user_id, g) for g in ids])


def set_games(user_id, games):
    """할 게임 고르기. None이면 모든 게임(새로 생길 게임도), 목록이면 그 게임만"""
    if games is not None and (not isinstance(games, list) or any(not isinstance(g, str) or g not in game_keys() for g in games)):
        raise AccountError('게임을 다시 골라 주세요.')
    with _db() as conn, conn:
        _target(conn, user_id)
        _save_games(conn, user_id, None if games is None else sorted(set(games)))


def approve(user_id):
    """가입 요청 허락: 가입한 페이지의 기능만 켜요 (다른 기능은 따로 켜 줘요).
    한 번 켜면 가입한 페이지는 비워요: 관리자가 그 기능을 끈 뒤 허락을 취소했다 다시 허락해도 되살아나지 않게"""
    with _db() as conn, conn:
        row = _target(conn, user_id)
        if row['status'] == 'approved':
            raise AccountError('이미 허락한 사람이에요.')
        if row['signup_feature'] in FEATURE_KEYS:
            conn.execute("INSERT OR IGNORE INTO user_features(user_id, feature) VALUES(?, ?)", (user_id, row['signup_feature']))
        conn.execute("UPDATE ledger_users SET status = 'approved', approved_at = ?, signup_feature = '' WHERE id = ?", (_now(), user_id))


def revoke(user_id):
    """허락 취소: 다시 허락을 기다리는 상태로, 로그인한 기기는 모두 끊어요 (쓴 기록·켜 둔 기능은 그대로, 관리자 권한은 빼요)"""
    with _db() as conn, conn:
        row = _target(conn, user_id)
        if row['status'] != 'approved':
            raise AccountError('허락한 사람이 아니에요.')
        conn.execute("UPDATE ledger_users SET status = 'pending', approved_at = NULL, is_manager = 0 WHERE id = ?", (user_id,))
        conn.execute("DELETE FROM ledger_sessions WHERE user_id = ?", (user_id,))


def reset_password(user_id):
    """비밀번호 초기화: 임시 비밀번호를 만들어 돌려주고(관리자에게만 보여요) 로그인한 기기는 모두 끊어요"""
    alphabet = 'abcdefghjkmnpqrstuvwxyz23456789'
    temp = ''.join(secrets.choice(alphabet) for _ in range(TEMP_PASSWORD_LEN))
    with _db() as conn, conn:
        _target(conn, user_id)
        digest, salt = hash_password(temp)
        conn.execute("UPDATE ledger_users SET pw_hash = ?, salt = ? WHERE id = ?", (digest, salt, user_id))
        conn.execute("DELETE FROM ledger_sessions WHERE user_id = ?", (user_id,))
    return temp


def _delete(conn, user_id):
    """사람 줄을 지워요. 가계부·메모 같은 기록이 남아 있으면 지우지 못해요"""
    conn.execute("DELETE FROM user_features WHERE user_id = ?", (user_id,))
    conn.execute("DELETE FROM user_groups WHERE user_id = ?", (user_id,))
    conn.execute("DELETE FROM user_games WHERE user_id = ?", (user_id,))
    conn.execute("DELETE FROM ledger_sessions WHERE user_id = ?", (user_id,))
    conn.execute("UPDATE ledger_users SET same_as = NULL WHERE same_as = ?", (user_id,))
    conn.execute("DELETE FROM ledger_users WHERE id = ?", (user_id,))


def remove(user_id):
    """사람을 아예 지워요 (가입 요청 거절도 이것). 기록이 있으면 '허락 취소'를 쓰게 해요"""
    try:
        with _db() as conn, conn:
            _target(conn, user_id)
            _delete(conn, user_id)
    except sqlite3.IntegrityError:
        raise AccountError('이 사람이 쓴 기록이 있어 지울 수 없어요. 허락 취소를 써 주세요.') from None


def merge(source_id, target_id):
    """'같은 사람'으로 합치기: 옮겨 온 게시판 회원(source)의 기능·게시판을 가계부 계정(target)에 더하고 source는 지워요"""
    with _db() as conn, conn:
        src = _target(conn, source_id)
        if src['same_as'] != target_id:
            raise AccountError('합칠 수 있는 사람이 아니에요. 화면을 새로 고쳐 주세요.')
        # 할 게임도 더함: '게임'을 받은 쪽의 것만 보고, 한쪽이라도 모든 게임이면 모든 게임
        picks = [picked_games(conn, u) for u in (target_id, source_id) if 'games' in features_of(conn, u)]
        if picks:
            _save_games(conn, target_id, None if None in picks else sorted({g for p in picks for g in p}))
        conn.execute("INSERT OR IGNORE INTO user_features(user_id, feature) SELECT ?, feature FROM user_features WHERE user_id = ?",
                     (target_id, source_id))
        conn.execute("INSERT OR IGNORE INTO user_groups(user_id, group_id) SELECT ?, group_id FROM user_groups WHERE user_id = ?",
                     (target_id, source_id))
        if src['is_manager']:
            conn.execute("UPDATE ledger_users SET is_manager = 1 WHERE id = ?", (target_id,))
        try:
            _delete(conn, source_id)
        except sqlite3.IntegrityError:
            raise AccountError('옮겨 온 계정에 기록이 있어 합칠 수 없어요.') from None


def is_manager(user_id):
    """관리자 권한을 받은 회원인지 (없는 사람이면 False)"""
    with _db() as conn:
        row = conn.execute("SELECT is_manager FROM ledger_users WHERE id = ?", (user_id,)).fetchone()
    return bool(row and row['is_manager'])


def set_manager(user_id, on):
    """관리자 권한 주기·빼기 (원래 관리자만 부르게 해요). 허락한 사람에게만 줄 수 있어요.
    로그인은 끊지 않아요: 관리자인지는 요청마다 확인해서 빼면 바로 막혀요"""
    if type(on) is not bool:
        raise AccountError('잘못된 요청입니다.')
    with _db() as conn, conn:
        row = _target(conn, user_id)
        if on and row['status'] != 'approved':
            raise AccountError('허락한 사람에게만 관리자 권한을 줄 수 있어요.')
        conn.execute("UPDATE ledger_users SET is_manager = ? WHERE id = ?", (int(on), user_id))


def keep_apart(user_id):
    """'다른 사람'이에요: 같은 사람인지 묻는 표시를 지워요"""
    with _db() as conn, conn:
        _target(conn, user_id)
        conn.execute("UPDATE ledger_users SET same_as = NULL WHERE id = ?", (user_id,))


# ==========================================
# 원래 관리자 계정: 비밀번호 정하기(비상용, owner_password.py), FM키워드 줄 스크립트 키
# ==========================================
def set_owner_password(password):
    """원래 관리자의 비밀번호를 정하고 로그인한 기기를 모두 끊어요 (NAS에서 owner_password.py로). 아이디를 돌려줘요"""
    check_password(password)
    with _db() as conn, conn:
        admin_id = _ensure_admin(conn)
        row = conn.execute("SELECT login_id FROM ledger_users WHERE id = ?", (admin_id,)).fetchone()
        digest, salt = hash_password(password)
        conn.execute("UPDATE ledger_users SET pw_hash = ?, salt = ? WHERE id = ?", (digest, salt, admin_id))
        conn.execute("DELETE FROM ledger_sessions WHERE user_id = ?", (admin_id,))
        return row['login_id']


SCRIPT_KEY_META = 'script_key_hash'


def new_script_key():
    """FM키워드 줄(에펨코리아에서 도는 스크립트)이 관리 요청에 쓰는 키를 새로 만들어요. 예전 키는 풀려요. 키는 이때 한 번만 보여요"""
    key = 'fmk_' + secrets.token_urlsafe(24)
    with _db() as conn, conn:
        _set_meta(conn, SCRIPT_KEY_META, token_hash(key))
    return key


def script_key_ok(key):
    if not isinstance(key, str) or not key.startswith('fmk_') or len(key) > TOKEN_MAX:
        return False
    with _db() as conn:
        saved = _get_meta(conn, SCRIPT_KEY_META)
    return bool(saved) and hmac.compare_digest(str(saved), token_hash(key))


def script_key_set():
    with _db() as conn:
        return bool(_get_meta(conn, SCRIPT_KEY_META))


def _user_ref_columns(conn):
    """ledger_users.id를 가리키는 (표, 열) 모두 (외래 키로 찾고, 외래 키 없이 사람을 가리키는 same_as도)"""
    cols = [('ledger_users', 'same_as')]
    for (table,) in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'").fetchall():
        for fk in conn.execute(f'PRAGMA foreign_key_list("{table}")').fetchall():
            if fk['table'] == 'ledger_users':
                cols.append((table, fk['from']))
    return cols


def merge_owner(conn, owner_login_id):
    """한 번만: 원래 관리자 계정(관리자 암호로 로그인하던 줄)과 아이디 owner_login_id 계정을 하나로 합쳐요.
    원래 관리자 줄(이름·기록 그대로)에 그 계정의 아이디·비밀번호·기록을 옮기고 그 줄은 지워요.
    같은 줄이 겹치는 기록(사람마다 하나인 설정 등)은 원래 관리자 것을 남겨요. conn은 트랜잭션 안에서 불러요"""
    if _get_meta(conn, 'owner_merged'):
        return
    from config import log_msg
    owner = _ensure_admin(conn)
    other = conn.execute("SELECT * FROM ledger_users WHERE login_id = ? AND id != ?", (owner_login_id, owner)).fetchone()
    if other:
        moved = dropped = 0
        for table, col in _user_ref_columns(conn):
            moved += conn.execute(f'UPDATE OR IGNORE "{table}" SET "{col}" = ? WHERE "{col}" = ?', (owner, other['id'])).rowcount
            dropped += conn.execute(f'DELETE FROM "{table}" WHERE "{col}" = ?', (other['id'],)).rowcount
        conn.execute("DELETE FROM ledger_users WHERE id = ?", (other['id'],))
        conn.execute("UPDATE ledger_users SET login_id = ?, pw_hash = ?, salt = ?, status = 'approved', is_manager = 0 WHERE id = ?",
                     (owner_login_id, other['pw_hash'], other['salt'], owner))
        log_msg(f"[계정] 원래 관리자 계정과 {owner_login_id} 계정을 합침 (옮긴 기록 {moved}, 겹쳐 뺀 기록 {dropped})")
    else:
        if not conn.execute("SELECT 1 FROM ledger_users WHERE login_id = ? AND id != ?", (owner_login_id, owner)).fetchone():
            conn.execute("UPDATE ledger_users SET login_id = ? WHERE id = ?", (owner_login_id, owner))
        log_msg(f"[계정] {owner_login_id} 계정이 없어 원래 관리자 아이디만 {owner_login_id}로 정함. "
                "비밀번호는 NAS에서 owner_password.py로 정해 주세요", "WARN")
    _set_meta(conn, 'owner_merged', 1)


def family_games(conn):
    """한 번만: 계정을 합칠 때 가족 계정에 켜 둔 기능(FAMILY_FEATURES)에 게임이 빠져 있었어요.
    YeYe홈(yeye)을 쓰는 허락된 회원 모두에게 게임을 켜 줘요 (앱의 게임 탭이 403으로 막히지 않게). conn은 트랜잭션 안에서 불러요"""
    if _get_meta(conn, 'family_games'):
        return
    from config import log_msg
    added = conn.execute("""INSERT OR IGNORE INTO user_features(user_id, feature)
                            SELECT u.id, 'games' FROM ledger_users u
                            WHERE u.is_admin = 0 AND u.status = 'approved'
                              AND EXISTS (SELECT 1 FROM user_features f WHERE f.user_id = u.id AND f.feature = 'yeye')""").rowcount
    if added:
        log_msg(f"[계정] 가족 계정 {added}명에게 게임 기능을 켬")
    _set_meta(conn, 'family_games', 1)


# ==========================================
# 처음 한 번: 게시판 회원 → 가계부 계정으로 옮기기 (storage.init_db가 부름)
# ==========================================
def _free(conn, column, value, suffix):
    """column(login_id·name)에 아직 아무도 안 쓰는 값 (겹치면 suffix를 붙이고, 그래도 겹치면 숫자를 붙여요)"""
    if not conn.execute(f"SELECT 1 FROM ledger_users WHERE {column} = ?", (value,)).fetchone():
        return value
    base = value + suffix
    candidate, n = base, 2
    while conn.execute(f"SELECT 1 FROM ledger_users WHERE {column} = ?", (candidate,)).fetchone():
        candidate, n = f'{base}{n}', n + 1
    return candidate


def migrate(conn):
    """한 번만: 가계부 계정에 아이디(=이름)를 붙이고, 가족 계정에 지금 쓰는 기능을 켜 두고, 게시판 회원을 옮겨요.
    conn은 트랜잭션 안에서 불러요"""
    if _get_meta(conn, 'accounts_unified'):
        return
    for r in conn.execute("SELECT id, name FROM ledger_users WHERE login_id IS NULL").fetchall():
        conn.execute("UPDATE ledger_users SET login_id = ? WHERE id = ?", (_free(conn, 'login_id', r['name'], '_'), r['id']))
    family = [r[0] for r in conn.execute("SELECT id FROM ledger_users WHERE is_admin = 0 AND status = 'approved'")]
    conn.executemany("INSERT OR IGNORE INTO user_features(user_id, feature) VALUES(?, ?)",
                     [(uid, f) for uid in family for f in FAMILY_FEATURES])
    has_board = conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'board_users'").fetchone()
    moved = 0
    if has_board:
        groups = {r[0] for r in conn.execute("SELECT id FROM keyword_groups")}
        for b in conn.execute("SELECT * FROM board_users ORDER BY id").fetchall():
            login_id = _free(conn, 'login_id', b['login_id'], '_')
            same = conn.execute("SELECT id FROM ledger_users WHERE name = ?", (b['name'],)).fetchone()
            name = _free(conn, 'name', b['name'], f" ({b['login_id']})")
            uid = conn.execute("""INSERT INTO ledger_users(login_id, name, pw_hash, salt, is_admin, status, note, created_at, approved_at, same_as)
                                  VALUES(?, ?, ?, ?, 0, ?, ?, ?, ?, ?)""",
                               (login_id, name, b['pw_hash'], b['salt'], b['status'], b['note'] or '', b['created_at'],
                                b['approved_at'], same['id'] if same else None)).lastrowid
            conn.executemany("INSERT OR IGNORE INTO user_groups(user_id, group_id) VALUES(?, ?)",
                             [(uid, r[0]) for r in conn.execute("SELECT group_id FROM board_user_groups WHERE user_id = ?", (b['id'],))
                              if r[0] in groups])
            moved += 1
        conn.execute("DELETE FROM board_sessions")
    _set_meta(conn, 'accounts_unified', 1)
    if moved or family:
        from config import log_msg
        log_msg(f"[계정] 하나로 합침: 게시판 회원 {moved}명 옮김, 가족 계정 {len(family)}명에 YeYe홈 기능 켬")
