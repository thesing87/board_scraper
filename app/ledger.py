"""가계부 (/ledger/): 여럿이 함께 쓰는 지출 기록. 표는 storage.py 스키마(ledger_*)에 있고 같은 DB 파일을 씀

- 사람: 원래 관리자(LEDGER_ADMIN_NAME, 아이디 OWNER_LOGIN_ID·자기 비밀번호로 로그인)와 이름·비밀번호로 가입을 요청한 사람.
  가입 요청은 관리자가 허락해야(approved) 로그인할 수 있고, 허락받은 사람은 가계부만 씀 (다른 관리 기능은 관리자로 로그인해야 함)
- 로그인하면 쿠키 값(무작위)을 주고 DB에는 그 sha256만 둠. 허락을 취소하면 그 사람의 로그인도 모두 끊음
- 기록은 로그인한 사람 모두가 함께 봄. 고치기·지우기는 쓴 사람과 관리자만
- 분류(지출의 소비형태·수입의 종류)는 모두가 함께 쓰고, 색은 사람이 직접 고름. 기록에 쓰인 분류는 지우지 못함.
  기록이 지출인지 수입인지는 그 분류의 kind(expense·income)로 정함
- 기록을 넣거나·고치거나·지우면(대기함 확정 포함, 사진을 붙이거나 빼도) ledger_changes에 남김 → 고친 사람을 뺀 모두의
  휴대폰에 알림 (ledger_push.py), 고치기 창의 '수정 이력' (history)
- 기록마다 사진 PHOTO_MAX장까지 (photo_add·photo_delete). 화면이 휴대폰에서 줄인 JPEG(보기용·썸네일)와 원본 파일을 올리고
  OUTPUT_DIR/ledger_photos/{id}.jpg·{id}_t.jpg·{id}_o(원본, photo_store.py)에 둠. 사진도 쓴 사람과 관리자만 붙이거나 뺄 수 있음
- 매달 반복 결제(자동이체·월급 등, ledger_recurring): 매월 그날(그 달에 없으면 말일) 정한 시각(at)에 같은 금액·분류·메모로 기록을 넣음
  (run_recurring: 화면을 열 때와 웹서버가 1분마다, 서버가 꺼져 있던 달도 채움, 한 달에 한 번만). skip_off면 그날이 주말·공휴일
  (holidays.py)일 때 그 뒤 처음 오는 평일에, 그 평일 날짜로 넣음 (_pay_day, 말일이면 다음 달로 넘어가기도 함). 만든 기록은 recurring_id로 이어지고
  반복을 만든 사람의 기록으로 들어감. 고치기·멈추기·지우기는 만든 사람과 관리자만, 지워도 이미 넣은 기록은 그대로
- 할부 (ledger_entries.installments, 1 = 일시불): 지출만 2~INSTALLMENTS_MAX개월. 금액은 전체 금액 한 건으로 두고, 화면의
  '할부 나눠 보기'(state·year_totals의 split)일 때만 결제한 달부터 달마다 한 몫씩 (나머지는 첫 달, 이자·수수료는 셈하지 않음).
  결제 알림에 할부 개월이 있으면 확정할 때 그 개월로 (ledger_parse.installment_months)
- 대기함에서 가게 이름을 고치면 원래 이름 → 고친 이름을 분류와 함께 기억해(ledger_merchant_names, 여러 개) 같은 가게 알림이 오면
  가장 많이 확정한 이름·분류로 바로, 고친 이름이 여럿이면 대기함에서 골라 쓰게 (inbox의 names)
"""
import hashlib
import hmac
import json
import os
import re
import calendar
import secrets
import threading
from datetime import date, datetime, timedelta

from config import LEDGER_ADMIN_NAME, OUTPUT_DIR, OWNER_LOGIN_ID
from storage import _db, _now, _get_meta, _set_meta
import photo_store
import cards
import accounts
import holidays

NAME_MAX = 20
PASSWORD_MIN = 4
PASSWORD_MAX = 100
MEMO_MAX = 60
CATEGORY_NAME_MAX = 12
AMOUNT_MAX = 10 ** 10
MEMO_LIMIT = 1000   # 메모 자동완성용: 지금까지 쓴 메모(최근 순, 메모마다 마지막에 쓴 분류)
SEARCH_LIMIT = 300  # 모든 달 검색: 최근 것부터 이만큼까지
SEARCH_Q_MAX = 40
RANGE_MAX_DAYS = 3660   # 원하는 기간 보기·엑셀: 10년까지
INSTALLMENTS_MAX = 36   # 할부 개월 (1 = 일시불)
EXPORT_TTL = 600        # 엑셀 받기 주소: 만든 뒤 10분 (앱에서는 바깥 브라우저가 받으므로 로그인 쿠키 대신 주소 자체가 열쇠)
PBKDF2_ROUNDS = 120_000
PHOTO_DIR = os.path.join(OUTPUT_DIR, 'ledger_photos')
PHOTO_MAX = 3                      # 기록마다
PHOTO_BYTES = 4 * 1024 * 1024      # 보기용 사진 (화면이 긴 쪽 1600px로 줄여 보냄). 원본은 photo_store.ORIG_BYTES
THUMB_BYTES = 300 * 1024           # 썸네일 (긴 쪽 240px)
HISTORY_LIMIT = 100                # 수정 이력: 최근 것부터
HISTORY_MERGE_SECONDS = 30         # 같은 사람이 이만큼 안에 잇달아 바꾼 것은 이력 한 줄로 (저장 한 번 = 기록 + 사진들)
COLOR_RE = re.compile(r'^#[0-9a-fA-F]{6}$')
DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')
MONTH_RE = re.compile(r'^\d{4}-\d{2}$')
KINDS = ('expense', 'income')
# 처음 한 번 넣는 분류 (색은 나중에 바꿀 수 있음)
DEFAULT_CATEGORIES = [('식비', '#D85A30'), ('카페', '#EF9F27'), ('교통', '#378ADD'), ('생활', '#1D9E75'),
                      ('쇼핑', '#D4537E'), ('의료', '#534AB7')]
DEFAULT_INCOME_CATEGORIES = [('급여', '#185FA5'), ('부수입', '#2BA7B8'), ('용돈', '#9B5DE5'), ('이자·환급', '#639922')]


class LedgerError(ValueError):
    """사용자에게 그대로 보여 줄 수 있는 거절 이유"""


# ==========================================
# 비밀번호·로그인
# ==========================================
def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), bytes.fromhex(salt), PBKDF2_ROUNDS).hex()
    return digest, salt


def _token_hash(token):
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


def _ensure_admin(conn):
    """원래 관리자 줄 (이름이 설정에서 바뀌면 따라 바꿈). id를 돌려줌"""
    row = conn.execute("SELECT id, name FROM ledger_users WHERE is_admin = 1").fetchone()
    if row:
        if row['name'] != LEDGER_ADMIN_NAME:
            conn.execute("UPDATE ledger_users SET name = ? WHERE id = ?", (LEDGER_ADMIN_NAME, row['id']))
        return row['id']
    # 처음 만들 때 아이디는 OWNER_LOGIN_ID (비밀번호는 owner_password.py로 정할 때까지 없어 로그인 못 함)
    login_id = None if conn.execute("SELECT 1 FROM ledger_users WHERE login_id = ?", (OWNER_LOGIN_ID,)).fetchone() else OWNER_LOGIN_ID
    return conn.execute("INSERT INTO ledger_users(login_id, name, is_admin, status, created_at, approved_at) VALUES(?, ?, 1, 'approved', ?, ?)",
                        (login_id, LEDGER_ADMIN_NAME, _now(), _now())).lastrowid


def _seed_categories(conn):
    now = _now()
    if not _get_meta(conn, 'ledger_categories_seeded'):
        conn.executemany("INSERT OR IGNORE INTO ledger_categories(name, color, kind, position, created_at) VALUES(?, ?, 'expense', ?, ?)",
                         [(n, c, i, now) for i, (n, c) in enumerate(DEFAULT_CATEGORIES)])
        _set_meta(conn, 'ledger_categories_seeded', 1)
    # 수입은 나중에 생겨, 이미 쓰던 가계부에도 한 번만 넣음 (지운 수입 종류가 되살아나지 않게)
    if not _get_meta(conn, 'ledger_income_seeded'):
        base = conn.execute("SELECT COALESCE(MAX(position), -1) + 1 FROM ledger_categories").fetchone()[0]
        conn.executemany("INSERT OR IGNORE INTO ledger_categories(name, color, kind, position, created_at) VALUES(?, ?, 'income', ?, ?)",
                         [(n, c, base + i, now) for i, (n, c) in enumerate(DEFAULT_INCOME_CATEGORIES)])
        _set_meta(conn, 'ledger_income_seeded', 1)


def _clean_name(name):
    name = ' '.join(str(name or '').split())
    if not name or len(name) > NAME_MAX:
        raise LedgerError(f'이름은 1~{NAME_MAX}자로 넣어 주세요.')
    return name


def signup(name, password):
    """예전 가계부 가입 요청 (이름이 곧 아이디). 화면의 회원가입은 accounts.signup(아이디·이름·비밀번호)을 써요"""
    name = _clean_name(name)
    if not isinstance(password, str) or not PASSWORD_MIN <= len(password) <= PASSWORD_MAX:
        raise LedgerError(f'비밀번호는 {PASSWORD_MIN}자 이상으로 넣어 주세요.')
    with _db() as conn, conn:
        _ensure_admin(conn)
        if conn.execute("SELECT 1 FROM ledger_users WHERE name = ? OR login_id = ?", (name, name)).fetchone():
            raise LedgerError('이미 있는 이름이에요. 다른 이름을 써 주세요.')
        digest, salt = hash_password(password)
        conn.execute("""INSERT INTO ledger_users(login_id, name, pw_hash, salt, status, created_at, signup_feature)
                        VALUES(?, ?, ?, ?, 'pending', ?, 'ledger')""", (name, name, digest, salt, _now()))


def login(name, password):
    """아이디(예전 계정은 이름)·비밀번호가 맞으면 (쿠키에 넣을 값, 사람). 원래 관리자도 자기 비밀번호로.
    틀리면 LedgerError('wrong'), 허락 전이면 LedgerError('pending')"""
    try:
        return accounts.login(name, password)
    except accounts.AccountError as e:
        raise LedgerError(str(e)) from None


def user_for_token(token):
    """쿠키 값으로 로그인한 사람 {id, name, admin, login_id, features, groups} (허락이 취소됐거나 없으면 None)"""
    return accounts.user_for_token(token)


def logout(token):
    accounts.logout(token)


# ==========================================
# 관리자: 가입 요청 허락·거절, 허락 취소
# ==========================================
def people():
    """{'pending': [...], 'members': [...]} (관리자 화면용)"""
    with _db() as conn, conn:
        _ensure_admin(conn)
        rows = conn.execute("SELECT id, name, is_admin, status, created_at, approved_at FROM ledger_users ORDER BY is_admin DESC, id").fetchall()
    pending = [{'id': r['id'], 'name': r['name'], 'requested_at': r['created_at']} for r in rows if r['status'] == 'pending']
    members = [{'id': r['id'], 'name': r['name'], 'admin': bool(r['is_admin']), 'approved_at': r['approved_at']}
               for r in rows if r['status'] == 'approved']
    return {'pending': pending, 'members': members}


def _target(conn, user_id):
    row = conn.execute("SELECT * FROM ledger_users WHERE id = ?", (user_id,)).fetchone()
    if not row:
        raise LedgerError('없는 사람이에요.')
    if row['is_admin']:
        raise LedgerError('관리자는 바꿀 수 없어요.')
    return row


def approve(user_id):
    """예전 가계부 화면의 허락 (지금 화면은 관리자 페이지의 accounts.approve): 가계부 가족이 쓰는 기능(가계부·카드·근무표·메모·인테리어·홈·게임)도 함께 켜요"""
    with _db() as conn, conn:
        _target(conn, user_id)
        conn.execute("UPDATE ledger_users SET status = 'approved', approved_at = ?, signup_feature = '' WHERE id = ?", (_now(), user_id))
        conn.executemany("INSERT OR IGNORE INTO user_features(user_id, feature) VALUES(?, ?)",
                         [(user_id, f) for f in accounts.FAMILY_FEATURES])


def reject(user_id):
    """가입 요청 거절 (요청을 지워 그 이름으로 다시 요청할 수 있게). 이미 허락한 사람은 revoke로"""
    with _db() as conn, conn:
        row = _target(conn, user_id)
        if row['status'] != 'pending':
            raise LedgerError('허락을 기다리는 사람이 아니에요.')
        if conn.execute("SELECT 1 FROM ledger_entries WHERE user_id = ?", (user_id,)).fetchone():
            raise LedgerError('기록이 있는 사람은 지울 수 없어요.')
        conn.execute("DELETE FROM ledger_users WHERE id = ?", (user_id,))


def revoke(user_id):
    """허락 취소: 다시 허락을 기다리는 상태로, 로그인한 기기는 모두 끊음 (쓴 기록은 그대로)"""
    with _db() as conn, conn:
        _target(conn, user_id)
        conn.execute("UPDATE ledger_users SET status = 'pending', approved_at = NULL WHERE id = ?", (user_id,))
        conn.execute("DELETE FROM ledger_sessions WHERE user_id = ?", (user_id,))


# ==========================================
# 기록·소비형태
# ==========================================
def _month_range(month):
    if not MONTH_RE.fullmatch(month or ''):
        month = date.today().strftime('%Y-%m')
    return month, f'{month}-01', f'{month}-99'


def _date_range(start, end):
    """원하는 기간 'YYYY-MM-DD' 둘 → (시작, 끝) (거꾸로면 바꿈). 날짜가 아니거나 RANGE_MAX_DAYS보다 길면 None"""
    try:
        a, b = (datetime.strptime(str(v or ''), '%Y-%m-%d').date() for v in (start, end))
    except ValueError:
        return None
    if a > b:
        a, b = b, a
    if (b - a).days + 1 > RANGE_MAX_DAYS or a.year < 2000 or b.year > 2100:
        return None
    return a.isoformat(), b.isoformat()


# ---------- 할부: 기록은 전체 금액 한 건(installments = 개월)으로 두고, '할부 나눠 보기'(split)일 때만 달마다 나눠 보임.
# n개월 할부는 결제한 달부터 n달 동안 매달 같은 날(그 달에 없으면 말일)에 한 몫씩. 나누어 떨어지지 않는 나머지는 첫 달에
# (카드사 청구와 같은 방식, 이자·수수료는 셈하지 않음). 나눈 줄은 원래 기록의 id 그대로이고 inst에 몇 번째 몫인지와 원래 금액·날짜
ENTRY_COLS = 'id, user_id, amount, used_on, category_id, memo, created_at, recurring_id, installments'


def _installments(value):
    """할부 개월: None·1 → 1(일시불), 2~INSTALLMENTS_MAX"""
    if value is None:
        return 1
    if type(value) is not int or not 1 <= value <= INSTALLMENTS_MAX:
        raise LedgerError(f'할부는 {INSTALLMENTS_MAX}개월까지예요.')
    return value


def _shift_month(d, k):
    """d에서 k달 뒤(앞이면 음수) 같은 날 (그 달에 없으면 말일)"""
    y, m = divmod(d.month - 1 + k, 12)
    return _on_day(d.year + y, m + 1, d.day)


def installment_parts(amount, n):
    """전체 금액을 n달 몫으로 [첫 달(나머지 포함), 둘째 달, ...]"""
    n = max(1, n)
    base = amount // n
    return [amount - base * (n - 1)] + [base] * (n - 1)


def _installment_rows(e, start, end_excl):
    """할부 기록 하나를 달마다 나눈 줄 가운데 [start, end_excl) 안에 드는 것"""
    n, first = e['installments'], date.fromisoformat(e['used_on'])
    out = []
    for i, part in enumerate(installment_parts(e['amount'], n)):
        day = _shift_month(first, i).isoformat()
        if start <= day < end_excl:
            out.append({**e, 'used_on': day, 'amount': part,
                        'inst': {'no': i + 1, 'of': n, 'amount': e['amount'], 'used_on': e['used_on']}})
    return out


def _entries_between(conn, start, end_excl, split, cols=ENTRY_COLS):
    """[start, end_excl) 기록 (dict, 최근 것부터). split이면 할부 기록은 그 기간에 드는 달 몫으로 (앞선 달에 결제한 할부도)"""
    rows = [dict(r) for r in conn.execute(f"""SELECT {cols} FROM ledger_entries WHERE used_on >= ? AND used_on < ?
                                              AND (? = 0 OR installments <= 1)""", (start, end_excl, int(bool(split))))]
    if split:
        earliest = _shift_month(date.fromisoformat(start[:8] + '01'), -(INSTALLMENTS_MAX - 1)).isoformat()
        for r in conn.execute(f"SELECT {cols} FROM ledger_entries WHERE installments > 1 AND used_on >= ? AND used_on < ?",
                              (earliest, end_excl)):
            rows.extend(_installment_rows(dict(r), start, end_excl))
    rows.sort(key=lambda e: (e['used_on'], e['id']), reverse=True)
    return rows


def state(month, start=None, end=None, split=False):
    """그 달의 기록(모두의 것), 소비형태, 함께 쓰는 사람, 최근 메모(소비형태와 함께), 매달 반복 결제.
    start·end('YYYY-MM-DD')가 맞으면 그 기간(양 끝 포함)의 기록 — 이때 지난달 비교는 없음(prev.entries 빈 목록).
    split이면 할부 기록을 달마다 나눠서 (지난달 비교도). has_installments: 할부 기록이 하나라도 있는지 (나눠 보기 단추를 보일지)"""
    rng = _date_range(start, end) if start or end else None
    if rng:
        month, (start, end) = rng[1][:7], rng
        end_excl = (date.fromisoformat(end) + timedelta(days=1)).isoformat()
    else:
        month, start, end_excl = _month_range(month)
    run_recurring()
    with _db() as conn, conn:
        _ensure_admin(conn)
        _seed_categories(conn)
        entries = _entries_between(conn, start, end_excl, split)
        has_installments = conn.execute("SELECT 1 FROM ledger_entries WHERE installments > 1 LIMIT 1").fetchone() is not None
        cats = conn.execute("SELECT id, name, color, kind, icon FROM ledger_categories ORDER BY position, id").fetchall()
        members = conn.execute(f"""SELECT id, name, is_admin FROM ledger_users u
                                  WHERE (status = 'approved' AND {accounts.has_feature_sql('u', 'ledger')})
                                     OR id IN (SELECT DISTINCT user_id FROM ledger_entries)
                                  ORDER BY is_admin DESC, id""").fetchall()
        memos = conn.execute("""SELECT memo, category_id, MAX(id) AS last_id FROM ledger_entries WHERE memo != ''
                                GROUP BY memo ORDER BY last_id DESC LIMIT ?""", (MEMO_LIMIT,)).fetchall()
        # 지난달과 비교 (요약·분석): 지난달 기록은 사람·분류·날짜·금액만 (사람 거르기·같은 날까지 합계는 화면에서)
        y, m = int(month[:4]), int(month[5:7])
        prev = f'{y - 1}-12' if m == 1 else f'{y}-{m - 1:02d}'
        prev_rows = [] if rng else [{k: r[k] for k in ('user_id', 'category_id', 'used_on', 'amount')} for r in _entries_between(
            conn, f'{prev}-01', f'{prev}-99', split, 'id, user_id, category_id, used_on, amount, installments')]
        entries = _with_photos(conn, entries)
        recurring = _recurring_list(conn)
        # 반복 결제 고치기 창이 '다음에 나갈 날'을 미리 보여 줄 때 (날을 바꿔 보는 동안은 화면에서 셈)
        first_on = min([r['next_on'] for r in recurring if not r['paused']] + [date.today().isoformat()])
        off_days = {d: holidays.short_name(n) for d, n in holidays.since(conn, first_on).items()}
    return {'month': month,
            'range': {'from': rng[0], 'to': rng[1]} if rng else None,
            'split': bool(split),
            'has_installments': has_installments,
            'recurring': recurring,
            'holidays': off_days,
            'entries': entries,
            'prev': {'month': prev, 'entries': [dict(r) for r in prev_rows]},
            'categories': [dict(r) for r in cats],
            'members': [{'id': r['id'], 'name': r['name'], 'admin': bool(r['is_admin'])} for r in members],
            'memos': [{'memo': r['memo'], 'category_id': r['category_id']} for r in memos]}


def _with_photos(conn, rows):
    """기록 목록(Row)을 dict로, 사진이 있으면 photos: [사진 id, ...] (붙인 순서)"""
    entries = [dict(r) for r in rows]
    ids = [e['id'] for e in entries]
    photos = {}
    for i in range(0, len(ids), 500):
        chunk = ids[i:i + 500]
        for r in conn.execute(f"SELECT id, entry_id FROM ledger_photos WHERE entry_id IN ({','.join('?' * len(chunk))}) ORDER BY id",
                              chunk):
            photos.setdefault(r['entry_id'], []).append(r['id'])
    for e in entries:
        e['photos'] = photos.get(e['id'], [])
    return entries


def _search_like(text):
    """LIKE 안에서 글자 그대로 찾게 % _ \\ 를 막음"""
    return '%' + text.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'


def search(q):
    """모든 달에서 찾기: 메모·분류 이름에 q가 들어 있거나(띄어쓰기·대소문자 무시), q가 숫자면 그 금액.
    최근 것부터 SEARCH_LIMIT건. 돌려줌 {q, entries, more(더 있는지)}"""
    q = ' '.join(str(q or '').split())[:SEARCH_Q_MAX]
    if not q:
        return {'q': '', 'entries': [], 'more': False}
    like = _search_like(q.replace(' ', '').lower())
    digits = q.replace(',', '').replace('원', '').strip()
    amount = int(digits) if digits.isdigit() and len(digits) <= 11 else -1
    with _db() as conn:
        rows = conn.execute("""SELECT e.id, e.user_id, e.amount, e.used_on, e.category_id, e.memo, e.created_at, e.installments
                               FROM ledger_entries e JOIN ledger_categories c ON c.id = e.category_id
                               WHERE lower(replace(e.memo, ' ', '')) LIKE ? ESCAPE '\\'
                                  OR lower(replace(c.name, ' ', '')) LIKE ? ESCAPE '\\' OR e.amount = ?
                               ORDER BY e.used_on DESC, e.id DESC LIMIT ?""", (like, like, amount, SEARCH_LIMIT + 1)).fetchall()
        entries = _with_photos(conn, rows[:SEARCH_LIMIT])
    return {'q': q, 'entries': entries, 'more': len(rows) > SEARCH_LIMIT}


def recent(limit=3):
    """앱 홈 탭 '최근 기록': 달과 상관없이 쓴 날 최근 순(같은 날이면 나중에 넣은 것), 쓴 사람 이름·분류와 함께"""
    with _db() as conn:
        rows = conn.execute("""SELECT e.id, e.amount, e.used_on, e.memo, e.user_id, e.installments, COALESCE(u.name, '') AS who,
                                      c.name AS category, c.kind, c.color, c.icon
                               FROM ledger_entries e JOIN ledger_categories c ON c.id = e.category_id
                               LEFT JOIN ledger_users u ON u.id = e.user_id
                               ORDER BY e.used_on DESC, e.id DESC LIMIT ?""", (limit,)).fetchall()
    return [dict(r) for r in rows]


def year_totals(year, split=False):
    """그해 달마다·사람마다·지출/수입마다 합계 [{month: 'YYYY-MM', user_id, kind, total}] (월별 합계 화면, 거르기는 화면에서).
    split이면 할부 기록은 달마다 나눈 몫으로 (지난해에 결제한 할부의 올해 몫도)"""
    try:
        year = int(year)
    except (TypeError, ValueError):
        year = date.today().year
    if not 2000 <= year <= 2100:
        year = date.today().year
    start, end_excl = f'{year}-01-01', f'{year + 1}-01-01'
    with _db() as conn:
        rows = [dict(r) for r in conn.execute("""SELECT substr(e.used_on, 1, 7) AS month, e.user_id, c.kind, SUM(e.amount) AS total
                               FROM ledger_entries e JOIN ledger_categories c ON c.id = e.category_id
                               WHERE e.used_on >= ? AND e.used_on < ? AND (? = 0 OR e.installments <= 1)
                               GROUP BY month, e.user_id, c.kind ORDER BY month""", (start, end_excl, int(bool(split))))]
        if split:
            totals = {(r['month'], r['user_id'], r['kind']): r for r in rows}
            earliest = _shift_month(date(year, 1, 1), -(INSTALLMENTS_MAX - 1)).isoformat()
            for r in conn.execute("""SELECT e.id, e.user_id, e.amount, e.used_on, e.installments, c.kind
                                     FROM ledger_entries e JOIN ledger_categories c ON c.id = e.category_id
                                     WHERE e.installments > 1 AND e.used_on >= ? AND e.used_on < ?""", (earliest, end_excl)):
                for part in _installment_rows(dict(r), start, end_excl):
                    key = (part['used_on'][:7], part['user_id'], part['kind'])
                    totals.setdefault(key, {'month': key[0], 'user_id': key[1], 'kind': key[2], 'total': 0})['total'] += part['amount']
            rows = sorted(totals.values(), key=lambda r: r['month'])
    return {'year': year, 'totals': rows}


def _entry_values(amount, used_on, category_id, memo, conn, installments=None):
    """기록 칸 확인 → (금액, 날짜, 분류, 메모, 할부 개월). 할부는 지출만 (수입이면 일시불로)"""
    if type(amount) is not int or not 0 < amount < AMOUNT_MAX:
        raise LedgerError('금액을 넣어 주세요.')
    if not isinstance(used_on, str) or not DATE_RE.fullmatch(used_on):
        raise LedgerError('날짜가 올바르지 않아요.')
    try:
        date.fromisoformat(used_on)
    except ValueError:
        raise LedgerError('날짜가 올바르지 않아요.')
    cat = conn.execute("SELECT kind FROM ledger_categories WHERE id = ?", (category_id,)).fetchone() if type(category_id) is int else None
    if not cat:
        raise LedgerError('소비형태를 골라 주세요.')
    memo = ' '.join(str(memo or '').split())[:MEMO_MAX]
    installments = _installments(installments) if cat['kind'] == 'expense' else 1
    if installments > amount:
        raise LedgerError('할부 개월보다 금액이 커야 해요.')
    return amount, used_on, category_id, memo, installments


def _snapshot(conn, entry_id):
    """변경 기록(ledger_changes)에 남길 그때의 기록 (분류 이름도 그때 것으로)"""
    r = conn.execute("""SELECT e.amount, e.used_on, e.memo, e.user_id, c.name AS category, c.kind, e.installments,
                               (SELECT COUNT(*) FROM ledger_photos p WHERE p.entry_id = e.id) AS photos
                        FROM ledger_entries e JOIN ledger_categories c ON c.id = e.category_id WHERE e.id = ?""", (entry_id,)).fetchone()
    return json.dumps(dict(r), ensure_ascii=False) if r else None


def _log_change(conn, entry_id, actor_id, before, after):
    """누가 기록을 넣거나·고치거나·지움 (before·after는 _snapshot, 없으면 None). 휴대폰 알림(ledger_push.py)이 읽음"""
    conn.execute("INSERT INTO ledger_changes(entry_id, user_id, before, after, changed_at) VALUES(?, ?, ?, ?, ?)",
                 (entry_id, actor_id, before, after, _now()))


def add_entry(user, amount, used_on, category_id, memo, repeat_day=None, installments=None, repeat_at=None, repeat_skip=None):
    """기록 넣기. repeat_day(1~31)를 주면 이 기록으로 매달 반복 결제도 만듦 (다음 달 그날부터, repeat_at·repeat_skip은 _start_recurring).
    installments(2~INSTALLMENTS_MAX)를 주면 할부 (금액은 전체 금액)"""
    with _db() as conn, conn:
        values = _entry_values(amount, used_on, category_id, memo, conn, installments)
        now = _now()
        entry_id = conn.execute("""INSERT INTO ledger_entries(user_id, amount, used_on, category_id, memo, installments, created_at, updated_at)
                                   VALUES(?, ?, ?, ?, ?, ?, ?, ?)""", (user['id'], *values, now, now)).lastrowid
        if repeat_day is not None:
            _start_recurring(conn, entry_id, repeat_day, repeat_at, repeat_skip)
        _log_change(conn, entry_id, user['id'], None, _snapshot(conn, entry_id))
        return entry_id


def _own_entry(conn, user, entry_id):
    row = conn.execute("SELECT user_id FROM ledger_entries WHERE id = ?", (entry_id,)).fetchone()
    if not row:
        raise LedgerError('없는 기록이에요.')
    if row['user_id'] != user['id'] and not user['admin']:
        raise LedgerError('내가 쓴 기록만 고칠 수 있어요.')


def edit_entry(user, entry_id, amount, used_on, category_id, memo, repeat_day=None, apply_future=False, installments=None,
               repeat_at=None, repeat_skip=None):
    """기록 고치기. 반복 결제가 넣은 기록이면 apply_future로 그 반복의 금액·분류·메모도 같이 (다음 달부터),
    반복이 아닌 기록에 repeat_day를 주면 이 기록으로 매달 반복 결제를 만듦. installments를 안 주면(None) 할부는 그대로
    (할부를 모르는 예전 화면·앱이 고쳐도 풀리지 않게, 일시불로 바꾸려면 1)"""
    with _db() as conn, conn:
        _own_entry(conn, user, entry_id)
        if installments is None:
            installments = conn.execute("SELECT installments FROM ledger_entries WHERE id = ?", (entry_id,)).fetchone()[0]
        values = _entry_values(amount, used_on, category_id, memo, conn, installments)
        before = _snapshot(conn, entry_id)
        conn.execute("""UPDATE ledger_entries SET amount = ?, used_on = ?, category_id = ?, memo = ?, installments = ?, updated_at = ?
                        WHERE id = ?""", (*values, _now(), entry_id))
        rec = conn.execute("""SELECT r.id FROM ledger_entries e JOIN ledger_recurring r ON r.id = e.recurring_id
                              WHERE e.id = ?""", (entry_id,)).fetchone()
        if rec and apply_future:
            conn.execute("UPDATE ledger_recurring SET amount = ?, category_id = ?, memo = ?, updated_at = ? WHERE id = ?",
                         (values[0], values[2], values[3], _now(), rec['id']))
        elif not rec and repeat_day is not None:
            _start_recurring(conn, entry_id, repeat_day, repeat_at, repeat_skip)
        after = _snapshot(conn, entry_id)
        if after != before:   # 바꾼 것 없이 저장만 누른 것은 남기지 않음
            _log_change(conn, entry_id, user['id'], before, after)


def delete_entry(user, entry_id, with_recurring=False):
    """기록 지우기. with_recurring이면 이 기록이 이어진 반복 결제도 지움 (그 반복이 넣은 다른 달 기록은 그대로, 반복 표시만 없어짐)"""
    with _db() as conn, conn:
        _own_entry(conn, user, entry_id)
        rec_id = conn.execute("SELECT recurring_id FROM ledger_entries WHERE id = ?", (entry_id,)).fetchone()[0]
        if with_recurring and rec_id is not None:
            _own_recurring(conn, user, rec_id)
            conn.execute("UPDATE ledger_entries SET recurring_id = NULL WHERE recurring_id = ?", (rec_id,))
            conn.execute("DELETE FROM ledger_recurring WHERE id = ?", (rec_id,))
        before = _snapshot(conn, entry_id)
        photos = [r['id'] for r in conn.execute("SELECT id FROM ledger_photos WHERE entry_id = ?", (entry_id,))]
        conn.execute("DELETE FROM ledger_entries WHERE id = ?", (entry_id,))
        _log_change(conn, entry_id, user['id'], before, None)
    for photo_id in photos:
        _remove_photo_files(photo_id)


def history(entry_id):
    """그 기록의 수정 이력 (최근 것부터 HISTORY_LIMIT개): [{who, changed_at, before, after}] (before·after는 _snapshot 또는 None).
    한 번 저장하면 기록 고치기와 사진 올리기·빼기가 따로 남으므로, 같은 사람이 HISTORY_MERGE_SECONDS 안에 잇달아 바꾼 것은
    한 줄로 묶음 (처음의 before·마지막의 after). 묶어서 바뀐 것이 없으면 뺌. 기록은 로그인한 모두가 보므로 이력도 모두가 봄"""
    with _db() as conn:
        rows = conn.execute("""SELECT c.user_id, c.before, c.after, c.changed_at, COALESCE(u.name, '') AS who FROM ledger_changes c
                               LEFT JOIN ledger_users u ON u.id = c.user_id WHERE c.entry_id = ? ORDER BY c.id""",
                            (entry_id,)).fetchall()
    load = lambda v: json.loads(v) if v else None
    at = lambda v: datetime.strptime(v, '%Y-%m-%d %H:%M:%S')
    groups = []
    for r in rows:
        g = groups[-1] if groups else None
        if (g and g['user_id'] == r['user_id'] and g['after'] is not None
                and (at(r['changed_at']) - at(g['changed_at'])).total_seconds() <= HISTORY_MERGE_SECONDS):
            g.update(after=load(r['after']), changed_at=r['changed_at'])
        else:
            groups.append({'user_id': r['user_id'], 'who': r['who'], 'changed_at': r['changed_at'],
                           'before': load(r['before']), 'after': load(r['after'])})
    shown = [{k: g[k] for k in ('who', 'changed_at', 'before', 'after')} for g in groups
             if not (g['before'] is not None and g['before'] == g['after'])]
    return shown[::-1][:HISTORY_LIMIT]


def entry_notices(user, entry_id):
    """대기함에서 확정한 기록의 원래 알림 (받은 순): [{source, raw, received_at, base, parts}].
    base: 기록 내용(가게·카드·날짜)을 가져온 알림인지 (묶인 결제에서 대기함의 '이 내용으로'로 고른 것, 알림이 하나면 그것).
    id: 다시 고를 때(use_entry_notice) 쓰는 알림 id.
    parts: 지금의 알림 읽는 법으로 다시 읽어 금액·가게·카드·날짜 등을 어디서 읽었는지 [[조각, 칸]] (ledger_parse.marked).
    알림 글에는 카드 번호 끝자리·누적 금액 등이 있어 기록을 고칠 수 있는 사람(쓴 사람·관리자)만, 아니면 []"""
    from ledger_parse import marked
    with _db() as conn:
        row = conn.execute("SELECT user_id FROM ledger_entries WHERE id = ?", (entry_id,)).fetchone()
        if not row or (row['user_id'] != user['id'] and not user['admin']):
            return []
        rows = conn.execute("SELECT id, source, raw, received_at, base FROM ledger_entry_notices WHERE entry_id = ? ORDER BY received_at, id",
                            (entry_id,)).fetchall()
    return [{'id': r['id'], 'source': r['source'] or '카드사', 'raw': r['raw'], 'received_at': r['received_at'], 'base': bool(r['base']),
             'parts': marked(r['raw'], _row_time({'created_at': r['received_at']}))['parts']} for r in rows]


def use_entry_notice(user, entry_id, notice_id):
    """고치기 창의 원래 알림에서 '이 내용으로' (확정한 뒤 다시 고르기, 대기함의 use_notice와 같게): 기록의 메모(가게 이름)·날짜를
    그 알림 내용으로 (가게 이름을 바꿔 둔 적 있으면 기억한 이름), 카드 탭 결제의 가게·카드·날짜·시각도 (글 그대로, cards.sync_user처럼).
    직접 고친 메모·날짜도 덮어씀 (수정 이력에 남음). 분류·금액·할부는 그대로 → {memo, used_on}"""
    with _db() as conn, conn:
        _own_entry(conn, user, entry_id)
        n = conn.execute("SELECT * FROM ledger_entry_notices WHERE id = ? AND entry_id = ?", (notice_id, entry_id)).fetchone()
        if not n:
            raise LedgerError('이 기록의 알림이 아니에요.')
        entry = conn.execute("SELECT user_id, memo, used_on FROM ledger_entries WHERE id = ?", (entry_id,)).fetchone()
        memo = (_alias(conn, n['merchant']) if n['merchant'] else entry['memo'])[:MEMO_MAX]
        used_on = n['used_on'] or entry['used_on']
        before = _snapshot(conn, entry_id)
        conn.execute("UPDATE ledger_entries SET memo = ?, used_on = ?, updated_at = ? WHERE id = ?", (memo, used_on, _now(), entry_id))
        after = _snapshot(conn, entry_id)
        if after != before:
            _log_change(conn, entry_id, user['id'], before, after)
        conn.execute("UPDATE ledger_entry_notices SET base = (id = ?) WHERE entry_id = ?", (notice_id, entry_id))
        if n['pay_id'] is not None:
            conn.execute("""UPDATE card_payments SET merchant = ?, card = ?, used_on = ?, used_time = ? WHERE inbox_id = ? AND user_id = ?""",
                         (n['merchant'] or entry['memo'], n['card'], used_on, n['used_time'], n['pay_id'], entry['user_id']))
    return {'memo': memo, 'used_on': used_on}


# ==========================================
# 사진
# ==========================================
def photo_path(photo_id, thumb=False):
    return os.path.join(PHOTO_DIR, f"{int(photo_id)}{'_t' if thumb else ''}.jpg")


def _is_jpeg(data):
    return len(data) > 100 and data[:3] == b'\xff\xd8\xff'


def _remove_photo_files(photo_id):
    photo_store.remove_files([photo_path(photo_id), photo_path(photo_id, True), photo_store.orig_path(PHOTO_DIR, photo_id)])


def photo_add(user, entry_id, photo, thumb, original=None, orig_name='', orig_type=''):
    """기록에 사진 하나 붙임 (photo·thumb: 보기용·썸네일 JPEG 바이트, original: 원본 파일 바이트 그대로) → 사진 id"""
    if not _is_jpeg(photo) or not _is_jpeg(thumb):
        raise LedgerError('사진(JPEG)이 아니에요.')
    if len(photo) > PHOTO_BYTES or len(thumb) > THUMB_BYTES or (original and len(original) > photo_store.ORIG_BYTES):
        raise LedgerError('사진이 너무 커요.')
    os.makedirs(PHOTO_DIR, exist_ok=True)
    with _db() as conn, conn:
        _own_entry(conn, user, entry_id)
        if conn.execute("SELECT COUNT(*) FROM ledger_photos WHERE entry_id = ?", (entry_id,)).fetchone()[0] >= PHOTO_MAX:
            raise LedgerError(f'사진은 {PHOTO_MAX}장까지 붙일 수 있어요.')
        before = _snapshot(conn, entry_id)
        orig = (photo_store.clean_name(orig_name), photo_store.clean_type(orig_type), len(original)) if original else (None, None, None)
        photo_id = conn.execute("INSERT INTO ledger_photos(entry_id, user_id, created_at, orig_name, orig_type, orig_size) VALUES(?, ?, ?, ?, ?, ?)",
                                (entry_id, user['id'], _now(), *orig)).lastrowid
        files = [(photo_path(photo_id), photo), (photo_path(photo_id, True), thumb)]
        if original:
            files.append((photo_store.orig_path(PHOTO_DIR, photo_id), original))
        photo_store.write_files(files)
        conn.execute("UPDATE ledger_entries SET updated_at = ? WHERE id = ?", (_now(), entry_id))
        _log_change(conn, entry_id, user['id'], before, _snapshot(conn, entry_id))
        return photo_id


def photo_delete(user, photo_id):
    with _db() as conn, conn:
        row = conn.execute("SELECT entry_id FROM ledger_photos WHERE id = ?", (photo_id,)).fetchone()
        if not row:
            raise LedgerError('없는 사진이에요.')
        _own_entry(conn, user, row['entry_id'])
        before = _snapshot(conn, row['entry_id'])
        conn.execute("DELETE FROM ledger_photos WHERE id = ?", (photo_id,))
        conn.execute("UPDATE ledger_entries SET updated_at = ? WHERE id = ?", (_now(), row['entry_id']))
        _log_change(conn, row['entry_id'], user['id'], before, _snapshot(conn, row['entry_id']))
    _remove_photo_files(photo_id)


def photo_exists(photo_id):
    with _db() as conn:
        return bool(conn.execute("SELECT 1 FROM ledger_photos WHERE id = ?", (photo_id,)).fetchone())


def photo_original(photo_id):
    """받기·확대용: (경로, 형식, 받을 이름). 원본이 없는 예전 사진은 보기용 JPEG. 없는 사진이면 None"""
    with _db() as conn:
        row = conn.execute("SELECT orig_name, orig_type FROM ledger_photos WHERE id = ?", (photo_id,)).fetchone()
    if not row:
        return None
    path = photo_store.orig_path(PHOTO_DIR, photo_id)
    if row['orig_type'] and os.path.isfile(path):
        return path, row['orig_type'], photo_store.download_name(row['orig_name'], row['orig_type'], f'가계부사진-{int(photo_id)}')
    return photo_path(photo_id), 'image/jpeg', f'가계부사진-{int(photo_id)}.jpg'


def _category_values(name, color):
    name = ' '.join(str(name or '').split())
    if not name or len(name) > CATEGORY_NAME_MAX:
        raise LedgerError(f'이름은 1~{CATEGORY_NAME_MAX}자로 넣어 주세요.')
    if not isinstance(color, str) or not COLOR_RE.fullmatch(color):
        raise LedgerError('색을 골라 주세요.')
    return name, color.upper()


ICON_MAX = 8   # 이모지 하나 (여러 글자로 된 이모지까지)


def _icon_value(icon):
    icon = str(icon or '').strip()
    if len(icon) > ICON_MAX or any(c.isspace() for c in icon):
        raise LedgerError('아이콘을 다시 골라 주세요.')
    return icon


def add_category(name, color, kind='expense', icon=''):
    name, color = _category_values(name, color)
    icon = _icon_value(icon)
    if kind not in KINDS:
        raise LedgerError('지출인지 수입인지 골라 주세요.')
    with _db() as conn, conn:
        if conn.execute("SELECT 1 FROM ledger_categories WHERE name = ?", (name,)).fetchone():
            raise LedgerError('이미 있는 이름이에요.')
        position = conn.execute("SELECT COALESCE(MAX(position), -1) + 1 FROM ledger_categories").fetchone()[0]
        return conn.execute("INSERT INTO ledger_categories(name, color, kind, position, created_at, icon) VALUES(?, ?, ?, ?, ?, ?)",
                            (name, color, kind, position, _now(), icon)).lastrowid


def edit_category(category_id, name, color, icon=None):
    """이름·색(·아이콘, None이면 그대로) 바꾸기 (기록은 소비형태 번호로 이어져 있어 이름을 바꿔도 함께 바뀜)"""
    name, color = _category_values(name, color)
    icon = None if icon is None else _icon_value(icon)
    with _db() as conn, conn:
        if not conn.execute("SELECT 1 FROM ledger_categories WHERE id = ?", (category_id,)).fetchone():
            raise LedgerError('없는 소비형태예요.')
        if conn.execute("SELECT 1 FROM ledger_categories WHERE name = ? AND id != ?", (name, category_id)).fetchone():
            raise LedgerError('이미 있는 이름이에요.')
        conn.execute("UPDATE ledger_categories SET name = ?, color = ?, icon = COALESCE(?, icon) WHERE id = ?", (name, color, icon, category_id))


def reorder_categories(ids):
    """분류 순서 바꾸기: ids(모든 분류 번호, 보일 순서대로). 빠진 분류는 그 뒤에 원래 순서대로"""
    if not isinstance(ids, list) or not ids or not all(type(i) is int for i in ids) or len(set(ids)) != len(ids):
        raise LedgerError('순서를 다시 보내 주세요.')
    with _db() as conn, conn:
        known = [r['id'] for r in conn.execute("SELECT id FROM ledger_categories ORDER BY position, id")]
        if not set(ids) <= set(known):
            raise LedgerError('없는 분류가 있어요.')
        order = ids + [i for i in known if i not in set(ids)]
        conn.executemany("UPDATE ledger_categories SET position = ? WHERE id = ?", [(n, i) for n, i in enumerate(order)])


def delete_category(category_id):
    with _db() as conn, conn:
        if conn.execute("SELECT 1 FROM ledger_entries WHERE category_id = ?", (category_id,)).fetchone():
            raise LedgerError('기록에 쓰인 소비형태는 지울 수 없어요.')
        if conn.execute("SELECT 1 FROM ledger_recurring WHERE category_id = ?", (category_id,)).fetchone():
            raise LedgerError('반복 결제에 쓰인 분류는 지울 수 없어요.')
        if not conn.execute("DELETE FROM ledger_categories WHERE id = ?", (category_id,)).rowcount:
            raise LedgerError('없는 소비형태예요.')


# ==========================================
# 매달 반복 결제 (자동이체·월급 등)
# ==========================================
RECURRING_MAX = 100          # 모두 합쳐
RECURRING_CATCHUP = 24       # 서버가 오래 꺼져 있었어도 반복마다 이만큼(달)까지만 채움
RECURRING_MATCH_DAYS = 3     # 결제 알림이 반복일 앞뒤 이만큼 안이고 금액이 비슷하면 '반복 결제로 이미 기록됨'
RECURRING_MATCH_RATE = 0.1   # 금액이 반복 금액의 이만큼 안이면 비슷함 (요금이 조금 바뀐 달)
RECURRING_MATCH_WON = 1000   # 단, 적어도 이만큼(원)까지는
RECURRING_AT_RE = re.compile(r'([01]\d|2[0-3]):[0-5]\d')
_recurring_lock = threading.Lock()


def _on_day(y, m, day):
    """y년 m월의 day일 (그 달에 없으면 말일)"""
    return date(y, m, min(day, calendar.monthrange(y, m)[1]))


def _month_after(d, day):
    """d가 든 달의 다음 달 day일"""
    y, m = (d.year + 1, 1) if d.month == 12 else (d.year, d.month + 1)
    return _on_day(y, m, day)


def _next_after(day, after):
    """after 다음(after는 빼고) 처음 오는 매월 day일"""
    d = _on_day(after.year, after.month, day)
    return d if d > after else _month_after(after, day)


def _repeat_day(day):
    if type(day) is not int or not 1 <= day <= 31:
        raise LedgerError('반복할 날을 골라 주세요.')
    return day


def _repeat_at(at, default='00:00'):
    """넣을 시각 'HH:MM'. 안 주면(이 칸을 모르는 예전 화면) default"""
    if at is None:
        return default
    if not isinstance(at, str) or not RECURRING_AT_RE.fullmatch(at):
        raise LedgerError('나가는 시간을 골라 주세요.')
    return at


def _repeat_skip(skip, default=0):
    """그날이 쉬는 날이면 다음 평일에 넣을지 (1·0). 안 주면 default"""
    if skip is None:
        return default
    if type(skip) is not bool:
        raise LedgerError('쉬는 날이면 어떻게 할지 골라 주세요.')
    return int(skip)


def _pay_day(d, skip_off, off_days):
    """매월 그날 d에 실제로 넣을 날: skip_off면 주말·공휴일(off_days, {날짜: 이름})을 건너 처음 오는 평일"""
    while skip_off and (d.weekday() >= 5 or d.isoformat() in off_days):
        d += timedelta(days=1)
    return d


def _clock():
    return datetime.now().strftime('%H:%M')


def _start_recurring(conn, entry_id, day, at=None, skip_off=None):
    """이 기록으로 매달 반복 결제를 만들고 기록을 이어 둠. 처음 넣을 날은 기록한 날·오늘 다음의 그날 (지난 달을 거슬러 넣지 않음).
    at: 넣을 시각, skip_off: 쉬는 날이면 다음 평일에"""
    day, at, skip_off = _repeat_day(day), _repeat_at(at), _repeat_skip(skip_off)
    if conn.execute("SELECT COUNT(*) FROM ledger_recurring").fetchone()[0] >= RECURRING_MAX:
        raise LedgerError(f'반복 결제는 {RECURRING_MAX}개까지 만들 수 있어요.')
    e = conn.execute("SELECT user_id, amount, used_on, category_id, memo FROM ledger_entries WHERE id = ?", (entry_id,)).fetchone()
    nxt = _next_after(day, max(date.fromisoformat(e['used_on']), date.today()))
    now = _now()
    rec_id = conn.execute("""INSERT INTO ledger_recurring(user_id, amount, category_id, memo, day, at, skip_off, next_on, created_at, updated_at)
                             VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                          (e['user_id'], e['amount'], e['category_id'], e['memo'], day, at, skip_off, nxt.isoformat(), now, now)).lastrowid
    conn.execute("UPDATE ledger_entries SET recurring_id = ? WHERE id = ?", (rec_id, entry_id))
    return rec_id


def _recurring_list(conn):
    """entries: 그 반복으로 이어진 기록 수 (화면이 기록을 지울 때 반복도 지울지 기본값을 정함),
    pay_on: 다음에 실제로 넣을 날 (next_on이 쉬는 날이면 다음 평일)"""
    rows = [dict(r) for r in conn.execute("""SELECT r.id, r.user_id, r.amount, r.category_id, r.memo, r.day, r.at, r.skip_off, r.next_on, r.paused,
                                                    (SELECT COUNT(*) FROM ledger_entries e WHERE e.recurring_id = r.id) AS entries
                                             FROM ledger_recurring r ORDER BY r.paused, r.day, r.id""")]
    off_days = holidays.since(conn, min((r['next_on'] for r in rows), default='9'))
    for r in rows:
        r['pay_on'] = _pay_day(date.fromisoformat(r['next_on']), r['skip_off'], off_days).isoformat()
    return rows


def recurring_list():
    with _db() as conn:
        return _recurring_list(conn)


def run_recurring():
    """넣을 날·시각이 된(지난) 반복 결제의 기록을 넣음 (서버가 꺼져 있던 달도, 한 달에 한 번만). 넣은 수.
    next_on은 늘 매월 그날로 두고, 쉬는 날을 건너는 것은 넣을 때마다 셈함 (임시공휴일이 새로 정해져도 따라감)"""
    today, clock = date.today(), _clock()   # 이 순서로: 자정에 걸려도 하루 일찍 넣지 않음
    made = 0
    with _recurring_lock, _db() as conn, conn:
        rows = conn.execute("SELECT * FROM ledger_recurring WHERE paused = 0 AND next_on <= ?", (today.isoformat(),)).fetchall()
        off_days = holidays.since(conn, min(r['next_on'] for r in rows)) if rows else {}
        for r in rows:
            nxt, n = date.fromisoformat(r['next_on']), 0
            pay = lambda: _pay_day(nxt, r['skip_off'], off_days)
            due = lambda: pay() < today or (pay() == today and r['at'] <= clock)
            if not due():   # 다음 평일이나 정한 시각을 기다리는 중
                continue
            while due() and n < RECURRING_CATCHUP:
                now = _now()
                entry_id = conn.execute("""INSERT INTO ledger_entries(user_id, amount, used_on, category_id, memo, created_at, updated_at, recurring_id)
                                           VALUES(?, ?, ?, ?, ?, ?, ?, ?)""",
                                        (r['user_id'], r['amount'], pay().isoformat(), r['category_id'], r['memo'], now, now, r['id'])).lastrowid
                _log_change(conn, entry_id, r['user_id'], None, _snapshot(conn, entry_id))
                nxt, n, made = _month_after(nxt, r['day']), n + 1, made + 1
            if due():
                nxt = _next_after(r['day'], today)
            conn.execute("UPDATE ledger_recurring SET next_on = ? WHERE id = ?", (nxt.isoformat(), r['id']))
    return made


def _own_recurring(conn, user, rec_id):
    row = conn.execute("SELECT * FROM ledger_recurring WHERE id = ?", (rec_id,)).fetchone()
    if not row:
        raise LedgerError('없는 반복 결제예요.')
    if row['user_id'] != user['id'] and not user['admin']:
        raise LedgerError('내가 만든 반복 결제만 고칠 수 있어요.')
    return row


def edit_recurring(user, rec_id, amount, day, category_id, memo, at=None, skip_off=None):
    """반복 결제 고치기 (다음에 넣을 것부터). 날을 바꾸면 다음에 넣을 달은 그대로 두고 그 달의 새 날로. at·skip_off를 안 주면 그대로"""
    with _db() as conn, conn:
        row = _own_recurring(conn, user, rec_id)
        day, at, skip_off = _repeat_day(day), _repeat_at(at, row['at']), _repeat_skip(skip_off, row['skip_off'])
        amount, _, category_id, memo, _ = _entry_values(amount, row['next_on'], category_id, memo, conn)
        nxt = date.fromisoformat(row['next_on'])
        if day != row['day']:
            nxt = _on_day(nxt.year, nxt.month, day)
        conn.execute("""UPDATE ledger_recurring SET amount = ?, day = ?, at = ?, skip_off = ?, category_id = ?, memo = ?, next_on = ?, updated_at = ?
                        WHERE id = ?""", (amount, day, at, skip_off, category_id, memo, nxt.isoformat(), _now(), rec_id))
    run_recurring()   # 새 날·시각이 이미 지났으면 그 달 것을 바로


def pause_recurring(user, rec_id, paused):
    """멈추기·다시 시작. 다시 시작할 때 멈춘 동안 지난 달은 채우지 않음 (넣을 날이 오늘이거나 뒤인 첫 달부터)"""
    with _db() as conn, conn:
        row = _own_recurring(conn, user, rec_id)
        nxt = date.fromisoformat(row['next_on'])
        if not paused:
            off_days = holidays.since(conn, row['next_on'])
            while _pay_day(nxt, row['skip_off'], off_days) < date.today():
                nxt = _month_after(nxt, row['day'])
        conn.execute("UPDATE ledger_recurring SET paused = ?, next_on = ?, updated_at = ? WHERE id = ?",
                     (1 if paused else 0, nxt.isoformat(), _now(), rec_id))
    run_recurring()


def delete_recurring(user, rec_id):
    """반복 결제 지우기. 이미 넣은 기록은 그대로 (반복 표시만 없어짐)"""
    with _db() as conn, conn:
        _own_recurring(conn, user, rec_id)
        conn.execute("UPDATE ledger_entries SET recurring_id = NULL WHERE recurring_id = ?", (rec_id,))
        conn.execute("DELETE FROM ledger_recurring WHERE id = ?", (rec_id,))


def _recurring_match(conn, item):
    """결제 알림과 같은 반복 결제: 금액이 비슷하고(반복 금액의 RECURRING_MATCH_RATE 안, 적어도 RECURRING_MATCH_WON원까지),
    반복이 넣은 기록이 알림 날 앞뒤 RECURRING_MATCH_DAYS일 안에 있거나 곧 넣을 날(쉬는 날이면 다음 평일)이 그 안이면
    {memo, used_on, done(이미 넣었는지), diff(알림 금액 − 반복 금액)}. 여럿이면 금액이 가장 가까운 것.
    알림 이름이 반복의 메모와 달라도 (예: '신한은행 자동이체' → 'XX 보험')"""
    lo, hi = f'-{RECURRING_MATCH_DAYS} days', f'+{RECURRING_MATCH_DAYS} days'
    near = "ABS(? - amount) <= MAX(?, amount * ?)"
    args = (item['amount'], RECURRING_MATCH_WON, RECURRING_MATCH_RATE)
    e = conn.execute(f"""SELECT memo, used_on, amount FROM ledger_entries WHERE recurring_id IS NOT NULL AND {near}
                         AND used_on BETWEEN date(?, ?) AND date(?, ?)
                         ORDER BY ABS(? - amount), ABS(julianday(used_on) - julianday(?)) LIMIT 1""",
                     (*args, item['used_on'], lo, item['used_on'], hi, item['amount'], item['used_on'])).fetchone()
    if e:
        return {'memo': e['memo'], 'used_on': e['used_on'], 'done': True, 'diff': item['amount'] - e['amount']}
    # 그날은 앞뒤 3일 밖이어도 연휴를 건너 넣을 날이 그 안일 수 있어, 넣을 날을 셈해서 견줌
    rows = conn.execute(f"SELECT memo, next_on, skip_off, amount FROM ledger_recurring WHERE paused = 0 AND {near} ORDER BY ABS(? - amount), id",
                        (*args, item['amount'])).fetchall()
    off_days = holidays.since(conn, min(r['next_on'] for r in rows)) if rows else {}
    used = date.fromisoformat(item['used_on'])
    for r in rows:
        pay = _pay_day(date.fromisoformat(r['next_on']), r['skip_off'], off_days)
        if abs((pay - used).days) <= RECURRING_MATCH_DAYS:
            return {'memo': r['memo'], 'used_on': pay.isoformat(), 'done': False, 'diff': item['amount'] - r['amount']}
    return None


# ==========================================
# 자동 기록: 휴대폰 결제 알림 → 확인 대기함 → 확정하면 기록 (ledger_parse.py가 알림 글을 읽음)
# 휴대폰(매크로드로이드 등)은 사람마다 받은 연결 주소(/api/ledger/hook/<키>)로 알림 글을 보냄
# ==========================================
HOOK_MAX_PER_HOUR = 120
HOOK_DUPLICATE_MINUTES = 10
CANCEL_MATCH_DAYS = 60
RULE_PATTERN_MAX = 20
TEST_NOTICE = '[삼성카드] 테스트 승인 1,000원 일시불 {date} {time} 가계부 연결 시험'


def create_hook_key(user):
    """새 연결 키 (예전 키는 더 못 씀). 키 글자는 이때 한 번만 돌려줌"""
    key = secrets.token_urlsafe(24)
    with _db() as conn, conn:
        conn.execute("""INSERT INTO ledger_hook_keys(user_id, key_hash, hint, created_at) VALUES(?, ?, ?, ?)
                        ON CONFLICT(user_id) DO UPDATE SET key_hash = excluded.key_hash, hint = excluded.hint,
                        created_at = excluded.created_at, last_used = NULL, last_status = NULL""",
                     (user['id'], _token_hash(key), key[-4:], _now()))
    return key


def hook_info(user):
    with _db() as conn:
        row = conn.execute("SELECT hint, created_at, last_used, last_status FROM ledger_hook_keys WHERE user_id = ?", (user['id'],)).fetchone()
    return dict(row) if row else None


def _rule_category(conn, merchant):
    from ledger_parse import rule_key
    key = rule_key(merchant)
    if not key:
        return None
    for r in conn.execute("SELECT pattern, category_id FROM ledger_rules ORDER BY length(pattern) DESC, id"):
        if rule_key(r['pattern']) and rule_key(r['pattern']) in key:
            return r['category_id']
    return None


# ---------- 가게 이름 바꾸기: 대기함에서 고친 가게 이름을 분류와 함께 기억해 두고 같은 가게 알림이 오면 그 이름·분류로 ----------
# 원래 이름은 알림 글에서 읽은 가게 이름 (띄어쓰기·(주) 등을 빼고 같은 글자면 같은 가게). 가계부를 함께 쓰는 사람 모두에게.
# 고친 이름이 여럿이면 가장 많이 확정한 것(같으면 마지막으로 쓴 것)을 미리 넣고 나머지는 대기함에서 고르게
NAMES_MAX = 8      # 대기함에 보여 줄 이름 수


def _names(conn, key):
    """key 가게의 기억한 이름들 [{name, category_id, uses}] 많이 확정한 순 (같으면 마지막으로 쓴 것 먼저).
    category_id는 지금 있는 지출 분류일 때만"""
    if not key:
        return []
    return [dict(r) for r in conn.execute("""SELECT n.name, n.uses, CASE WHEN c.kind = 'expense' THEN n.category_id END AS category_id
                                             FROM ledger_merchant_names n LEFT JOIN ledger_categories c ON c.id = n.category_id
                                             WHERE n.key = ? ORDER BY n.uses DESC, n.seq DESC""", (key,))]


def _is_off(conn, key):
    """이 가게(key)는 자동 추천을 껐는지 (기억한 이름·분류를 미리 넣지 않고, 고쳐도 기억하지 않음)"""
    return bool(key) and conn.execute("SELECT 1 FROM ledger_merchant_off WHERE key = ?", (key,)).fetchone() is not None


def _auto(conn, merchant):
    """같은 가게 알림이 오면 넣을 (이름, 분류): 가장 많이 확정한 이름과 그 분류. 기억한 게 없거나 자동 추천을 끈 가게면 (merchant, None)"""
    from ledger_parse import rule_key
    key = rule_key(merchant)
    names = [] if _is_off(conn, key) else _names(conn, key)
    return (names[0]['name'], names[0]['category_id']) if names else (merchant, None)


def _alias(conn, merchant):
    return _auto(conn, merchant)[0]


def _original_merchant(conn, row):
    """대기함 결제의 원래 가게 이름 (지금 내용으로 쓰는 알림 글에서 읽은 것, 고치기 전)"""
    base = row
    if row['based_on'] is not None:
        base = conn.execute("SELECT * FROM ledger_inbox WHERE id = ?", (row['based_on'],)).fetchone() or row
    return _own_content(base)['merchant']


def _name_options(conn, original):
    """대기함에서 고를 이름들: 고친 이름이 둘 이상일 때만 [{name, category_id, uses, original}] (원래 이름도 끝에), 아니면 []"""
    from ledger_parse import rule_key
    key = rule_key(original)
    names = [] if _is_off(conn, key) else _names(conn, key)
    if sum(1 for n in names if n['name'] != original) < 2:
        return []
    if not any(n['name'] == original for n in names):
        names.append({'name': original, 'uses': 0, 'category_id': None})
    return [{**n, 'original': n['name'] == original} for n in names[:NAMES_MAX]]


def _remember_name(conn, original, name, category_id, confirmed=False, skip_id=None, replaced=None):
    """original 가게를 name(분류 category_id)으로 쓴 것을 기억. confirmed면 확정한 횟수도 하나 더.
    바꾼 적 없는 가게를 원래 이름으로 쓴 것은 적지 않음. 그 뒤 대기 중인 같은 가게 결제(skip_id 빼고) 중
    미리 넣은 이름 그대로인 것은 새로 가장 많이 쓴 이름·분류로.
    replaced: 이번에 고치기 전의 이름 — 한 번도 확정하지 않은 이름을 원래 이름으로 되돌린 것이면 그 이름은 잊음"""
    from ledger_parse import rule_key
    key = rule_key(original)
    if not key or not name or _is_off(conn, key):
        return
    before = _names(conn, key)
    if name == original and replaced and replaced != original:
        conn.execute("DELETE FROM ledger_merchant_names WHERE key = ? AND name = ? AND uses = 0", (key, replaced))
        if not any(rule_key(r['name']) != key for r in conn.execute("SELECT name FROM ledger_merchant_names WHERE key = ?", (key,))):
            conn.execute("DELETE FROM ledger_merchant_names WHERE key = ?", (key,))    # 고친 이름이 남지 않으면 원래 이름 줄도
    if name == original and not any(n['name'] != original for n in _names(conn, key)):
        return
    seq = conn.execute("SELECT COALESCE(MAX(seq), 0) + 1 FROM ledger_merchant_names").fetchone()[0]
    conn.execute("""INSERT INTO ledger_merchant_names(key, name, category_id, uses, seq, updated_at, original) VALUES(?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(key, name) DO UPDATE SET category_id = COALESCE(excluded.category_id, category_id),
                    uses = uses + excluded.uses, seq = excluded.seq, updated_at = excluded.updated_at, original = excluded.original""",
                 (key, name, category_id, 1 if confirmed else 0, seq, _now(), original))
    old_name, old_cat = (before[0]['name'], before[0]['category_id']) if before else (original, None)
    new_name, new_cat = _auto(conn, original)
    if (new_name, new_cat) == (old_name, old_cat):
        return
    for r in conn.execute("SELECT * FROM ledger_inbox WHERE discarded_at IS NULL AND merged_into IS NULL AND id IS NOT ?",
                          (skip_id,)).fetchall():
        if r['merchant'] not in (original, old_name) or rule_key(_original_merchant(conn, r)) != key:
            continue
        cat = r['category_id']
        if not r['is_cancel'] and new_cat is not None and (cat is None or cat == old_cat):
            cat = new_cat
        conn.execute("UPDATE ledger_inbox SET merchant = ?, category_id = ? WHERE id = ?", (new_name, cat, r['id']))


def merchant_names():
    """설정 > 가게 이름: 기억한 이름을 가게별로 [{key, original, names: [{name, category_id, uses, original}]}] (가게 이름 순,
    이름은 많이 확정한 순). 원래 이름은 알림에서 읽은 것 (예전에 기억한 것은 없을 수 있어 그때는 원래 이름 줄이나 가게 글자)"""
    from ledger_parse import rule_key
    with _db() as conn:
        keys = {}
        for r in conn.execute("SELECT key, name, original FROM ledger_merchant_names ORDER BY seq"):
            keys.setdefault(r['key'], '')
            if r['original'] or rule_key(r['name']) == r['key']:
                keys[r['key']] = r['original'] or r['name']
        off = {r['key']: r['original'] for r in conn.execute("SELECT key, original FROM ledger_merchant_off")}
        for key, original in off.items():
            if not keys.get(key):
                keys[key] = original
        out = []
        for key, original in keys.items():
            original = original or key
            out.append({'key': key, 'original': original, 'off': key in off,
                        'names': [{**n, 'original': n['name'] == original or rule_key(n['name']) == key} for n in _names(conn, key)]})
    return sorted(out, key=lambda g: g['original'].casefold())


def delete_merchant_name(key, name=None):
    """기억한 이름 지우기 (name이 없으면 그 가게 통째로). 고친 이름이 남지 않으면 원래 이름 줄도 지움.
    대기함에 이미 들어온 결제는 그대로"""
    from ledger_parse import rule_key
    key = str(key or '')
    with _db() as conn, conn:
        if name is None:
            gone = conn.execute("DELETE FROM ledger_merchant_names WHERE key = ?", (key,)).rowcount
            gone += conn.execute("DELETE FROM ledger_merchant_off WHERE key = ?", (key,)).rowcount    # 통째로 지우면 끈 것도 잊음
        else:
            gone = conn.execute("DELETE FROM ledger_merchant_names WHERE key = ? AND name = ?", (key, str(name))).rowcount
            if not any(rule_key(r['name']) != key for r in conn.execute("SELECT name FROM ledger_merchant_names WHERE key = ?", (key,))):
                conn.execute("DELETE FROM ledger_merchant_names WHERE key = ?", (key,))
        if not gone:
            raise LedgerError('없는 가게 이름이에요.')


def set_name_off(user, off, key=None, item_id=None):
    """가게 이름 자동 추천 끄기·켜기. 설정 > 가게 이름의 스위치는 key, 대기함의 '이 가게 자동 추천 끄기'는 item_id(내 대기함 결제)로.
    끄면 확인 대기 중인 그 가게 결제 중 기억한 이름이 들어간 것은 알림의 원래 이름으로 되돌리고 (그 이름으로 넣은 분류도 빼고 규칙으로),
    켜면 원래 이름 그대로인 결제에 다시 가장 많이 쓴 이름·분류를 넣음. 기억한 이름은 그대로 둠 (다시 켜면 돌아옴). → 그 가게 key"""
    from ledger_parse import rule_key
    with _db() as conn, conn:
        if item_id is not None:
            row = _own_item(conn, user, item_id)
            original = _original_merchant(conn, row) or ''
            key = rule_key(original)
        else:
            key = str(key or '')
            r = conn.execute("""SELECT original, name FROM ledger_merchant_names WHERE key = ? ORDER BY original = '', seq""", (key,)).fetchone() \
                or conn.execute("SELECT original, original AS name FROM ledger_merchant_off WHERE key = ?", (key,)).fetchone()
            if not r:
                raise LedgerError('없는 가게 이름이에요.')
            original = r['original'] or (r['name'] if rule_key(r['name']) == key else key)
        if not key:
            raise LedgerError('가게 이름이 없는 알림이에요.')
        names = {n['name']: n['category_id'] for n in _names(conn, key)}
        if off:
            conn.execute("""INSERT INTO ledger_merchant_off(key, original, created_at) VALUES(?, ?, ?)
                            ON CONFLICT(key) DO NOTHING""", (key, original, _now()))
        else:
            conn.execute("DELETE FROM ledger_merchant_off WHERE key = ?", (key,))
        auto_name, auto_cat = _auto(conn, original)
        for r in conn.execute("SELECT * FROM ledger_inbox WHERE discarded_at IS NULL AND merged_into IS NULL").fetchall():
            own = _original_merchant(conn, r)
            if rule_key(own) != key or r['is_cancel']:
                continue
            if off and r['merchant'] != own and r['merchant'] in names:
                cat = r['category_id']
                if cat is not None and cat == names[r['merchant']]:
                    cat = _rule_category(conn, own)
                conn.execute("UPDATE ledger_inbox SET merchant = ?, category_id = ? WHERE id = ?", (own, cat, r['id']))
            elif not off and r['merchant'] == own and auto_name != own:
                cat = r['category_id'] if r['category_id'] is not None else auto_cat
                conn.execute("UPDATE ledger_inbox SET merchant = ?, category_id = ? WHERE id = ?", (auto_name, cat, r['id']))
        cards.sync_user(conn, user['id'])
    return key


def _store_notice(conn, user_id, text, parsed, source='', merged_into=None):
    merchant, auto_cat = _auto(conn, parsed['merchant'])
    category = None if parsed['cancel'] else (auto_cat or _rule_category(conn, merchant) or _rule_category(conn, parsed['merchant']))
    return conn.execute("""INSERT INTO ledger_inbox(user_id, raw, amount, merchant, card, used_on, used_time, is_cancel, category_id, created_at,
                           source, merged_into) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (user_id, text[:500], parsed['amount'], merchant, parsed['card'], parsed['used_on'],
                         parsed['time'], 1 if parsed['cancel'] else 0, category, _now(), source, merged_into)).lastrowid


# ---------- 같은 결제 묶기: 결제 한 번에 네이버페이·카드사·온누리상품권처럼 여러 곳의 알림이 오면 하나로 ----------
# 같은 결제로 보는 것: 같은 사람 · 같은 금액 · 결제·취소 구분이 같음 · MERGE_MINUTES분 안에 받음 · 보낸 곳(source)이 다름.
# 가게 이름은 보지 않음 (네이버페이와 카드사의 가맹점 이름이 다를 때가 있어서). 확정했거나 버린 결제와는 묶지 않음.
# 묶인 알림은 대표 알림(merged_into IS NULL)의 줄 하나로 보이고, 확정·버리기·되살리기도 함께.
# 대표 내용은 카드사 알림 우선 (카드 이름·시각이 정확): 페이 알림이 먼저 왔다가 카드사가 뒤에 오면 카드·시각을 카드사 것으로
MERGE_MINUTES = 5
# 페이·상품권 알림 (글에 이 낱말이 있으면 그 이름이 보낸 곳). 없으면 카드사 알림
PAY_SOURCES = (('네이버페이', '네이버페이'), ('카카오페이', '카카오페이'), ('토스페이', '토스페이'), ('페이코', '페이코'), ('PAYCO', '페이코'),
               ('온누리', '온누리상품권'), ('제로페이', '제로페이'), ('스마일페이', '스마일페이'), ('SSG페이', 'SSG페이'), ('쿠페이', '쿠페이'),
               ('삼성월렛', '삼성월렛'), ('삼성페이', '삼성페이'), ('간편결제', '간편결제'))
SOURCE_MAX = 30
# 문자로 온 결제 알림: 카드사 앱 알림과 같은 카드 이름이라도 다른 곳으로 ('하나카드' 앱 + '하나카드 문자'가 한 결제).
# 보낸 앱 이름이 메시지 앱이거나 (앱 1.52부터) 글에 Web발신이 있으면 (예전 앱)
SMS_APP_WORDS = ('메시지', '문자', 'message', 'sms', 'mms')
SMS_TEXT_WORDS = ('web발신',)
SMS_SUFFIX = ' 문자'


def _is_sms(text, app=''):
    app, text = str(app or '').casefold(), str(text or '').casefold().replace(' ', '')
    return any(w in app for w in SMS_APP_WORDS) or any(w in text for w in SMS_TEXT_WORDS)


def _source(text, parsed, app=''):
    """보낸 곳 (화면에 보일 이름, 묶을 때 '다른 곳'인지 볼 때도): 페이 낱말 → 카드 이름 → 앱 이름 → '카드사',
    문자로 왔으면 끝에 ' 문자' ('하나카드 문자'). (이름, 페이인지)
    페이 낱말은 가게 이름 자리 밖에서만 찾음: 카드사 알림의 사용처가 '네이버페이'면 페이 알림이 아니라 카드사 알림
    (하나카드 앱·문자가 둘 다 '네이버페이'로 잡혀 같은 곳끼리라 묶이지 않던 것)"""
    merchant = str(parsed.get('merchant') or '').strip()
    rest = text.replace(merchant, ' ', 1) if merchant else text
    for word, name in PAY_SOURCES:
        if word.casefold() in rest.casefold():
            return name, True
    sms = _is_sms(text, app)
    app = '' if sms else ' '.join(str(app or '').split())[:SOURCE_MAX]
    name = parsed['card'] or app or '카드사'
    return (name + SMS_SUFFIX if sms else name), False


def _card_of_source(source):
    """보낸 곳 이름에서 카드 이름 ('하나카드 문자' → '하나카드'), 카드가 아니면 ''"""
    source = source or ''
    if _is_pay(source):
        return ''
    if source.endswith(SMS_SUFFIX):
        source = source[:-len(SMS_SUFFIX)]
    return source if '카드' in source and source != '카드사' else ''


def _is_pay(source):
    return source in {name for _, name in PAY_SOURCES}


def _own_content(row):
    """알림 글 자기 내용 {merchant, card, used_on, time} (대표 알림은 묶인 알림의 내용으로 바뀌었을 수 있어 글을 다시 읽음)"""
    from ledger_parse import parse
    try:
        now = datetime.strptime(row['created_at'], '%Y-%m-%d %H:%M:%S')
    except (TypeError, ValueError):
        now = None
    parsed = parse(row['raw'], now) if row['raw'] else None
    if not parsed:
        return {'merchant': row['merchant'], 'card': row['card'], 'used_on': row['used_on'], 'time': row['used_time']}
    out = {k: parsed[k] for k in ('merchant', 'card', 'used_on', 'time')}
    if not out['card']:
        out['card'] = _card_of_source(row['source'])    # 받을 때처럼 보낸 앱 이름이 카드
    return out


def _apply_content(conn, head, content, based_on, keep_edits):
    """대표 알림 head를 content(가게·카드·날짜·시각)로. keep_edits면 사람이 고친 가게·날짜는 그대로 (자기 글과 다르면 고친 것).
    분류가 없으면 새 가게 이름의 규칙으로. 가게 이름·분류는 기억해 둔 고친 이름이 있으면 그것으로"""
    (merchant, auto_cat), used_on = _auto(conn, content['merchant']), content['used_on']
    if keep_edits:
        own = _own_content(head) if head['based_on'] is None else conn.execute(
            "SELECT merchant, used_on FROM ledger_inbox WHERE id = ?", (head['based_on'],)).fetchone() or head
        if head['merchant'] not in (own['merchant'], _alias(conn, own['merchant'])):
            merchant, auto_cat = head['merchant'], None
        if head['used_on'] != own['used_on']:
            used_on = head['used_on']
    category = head['category_id']
    if category is None and not head['is_cancel']:
        category = auto_cat or _rule_category(conn, merchant)
    conn.execute("UPDATE ledger_inbox SET merchant = ?, card = ?, used_on = ?, used_time = ?, category_id = ?, based_on = ? WHERE id = ?",
                 (merchant, content['card'], used_on, content['time'], category, based_on, head['id']))


def _merge_target(conn, user_id, parsed, source, now, sent_by=None):
    """새 알림과 같은 결제인 대기 중 대표 알림 (같은 곳에서 온 알림이 이미 묶여 있으면 그 결제가 아님 — 커피 두 잔 따로 결제 등).
    sent_by: 그 사람이 바로 보내 준 결제 중에서 (바로 보내기 알림이 카드사 앱 + 문자로 두 번 올 때)"""
    rows = conn.execute("""SELECT * FROM ledger_inbox WHERE user_id = ? AND merged_into IS NULL AND discarded_at IS NULL AND sent_by IS ?
                           AND amount = ? AND is_cancel = ? AND created_at >= datetime(?, ?) ORDER BY created_at DESC, id DESC""",
                        (user_id, sent_by, parsed['amount'], 1 if parsed['cancel'] else 0, now, f'-{MERGE_MINUTES} minutes')).fetchall()
    for head in rows:
        sources = {head['source']} | {r['source'] for r in conn.execute("SELECT source FROM ledger_inbox WHERE merged_into = ?", (head['id'],))}
        if source not in sources:
            return head
    return None


def _group_sources(conn, head):
    """대표 알림 head에 묶인 알림을 포함한 모든 알림 (받은 순)"""
    return conn.execute("SELECT * FROM ledger_inbox WHERE id = ? OR merged_into = ? ORDER BY created_at, id", (head['id'], head['id'])).fetchall()


def _base_id(head):
    return head['based_on'] if head['based_on'] is not None else head['id']


def hook_key_valid(key):
    """허락받은 사람의 연결 키인지 (앱이 새 버전을 확인·받을 때)"""
    if not key or len(key) > 100:
        return False
    with _db() as conn:
        return conn.execute("""SELECT 1 FROM ledger_hook_keys k JOIN ledger_users u ON u.id = k.user_id
                               WHERE k.key_hash = ? AND u.status = 'approved'""", (_token_hash(key),)).fetchone() is not None


def receive_hook(key, text, app=''):
    """연결 키로 온 알림 글. 결과: 'saved'·'merged'(같은 결제의 다른 알림과 묶음)·'sent'(바로 보내기 규칙이라 그 사람에게 바로 보냄)·'discount'(카드 할인 알림, 카드 탭에만)·'bill'(카드 청구서 알림, 카드 탭의 통장별 카드값에만)·'ignored'(결제 알림 아님)·'duplicate'·'too_many',
    모르는 키면 None"""
    found = receive_hook_detail(key, text, app)
    return found and found[0]


def receive_hook_detail(key, text, app=''):
    """receive_hook과 같고, 대기함에 넣었으면 넣은 내용도: (결과, {inbox_id, amount, merchant, card, cancel, category, merged})
    — 앱의 '금액 인식 알림'용. 묶었으면 내용은 묶인 결제의 대표 내용(카드사 우선)이고 merged는 묶인 다른 곳 이름들,
    inbox_id는 대표 알림 (앱이 그 결제의 알림을 새로 띄우지 않고 고침). 넣지 않았으면 내용은 None, 모르는 키면 None.
    app: 알림을 보낸 앱 이름 (YeYe홈 앱 1.52부터, 페이·카드 이름을 글에서 못 찾을 때 보낸 곳으로)"""
    import card_bills
    from ledger_parse import parse, parse_discount, matching_rule
    if not key or len(key) > 100:
        return None
    shared = None
    with _db() as conn, conn:
        row = conn.execute("""SELECT k.user_id FROM ledger_hook_keys k JOIN ledger_users u ON u.id = k.user_id
                              WHERE k.key_hash = ? AND u.status = 'approved'""", (_token_hash(key),)).fetchone()
        if not row:
            return None
        user_id, now = row['user_id'], _now()
        text = str(text or '').strip()
        # 카드사 할인 알림은 가계부 대기함에 넣지 않고 카드 탭의 받은 할인으로만 ('discount', 앱은 '보냄'으로 적음)
        app_name = '' if _is_sms(text, app) else ' '.join(str(app or '').split())[:SOURCE_MAX]
        # 카드 청구서 알림('결제예정금액 812,300원')도 대기함에 넣지 않고 카드 탭의 통장별 카드값으로만 ('bill', 앱은 '보냄'으로 적음)
        # 내가 정한 청구서 알림 규칙(카드 설정 > 청구서 알림 알아보기)이 먼저, 그다음 기본 낱말 (꺼 두지 않았으면, 알림 읽는 법 형식에 맞으면 결제로)
        bill, bill_rule = card_bills.detect(conn, user_id, text, _card_of_source(app_name))
        if bill and not bill_rule and matching_rule(text):
            bill = None
        if bill_rule:
            conn.execute("UPDATE card_bill_rules SET hits = hits + 1, last_hit = ? WHERE id = ?", (now, bill_rule['id']))
        discount = None if bill else parse_discount(text, card_hint=_card_of_source(app_name))
        parsed = None if discount or bill else parse(text)
        ruled = None if discount or bill else matching_rule(text)
        if ruled:
            conn.execute("UPDATE ledger_parse_rules SET hits = hits + 1, last_hit = ? WHERE id = ?", (now, ruled['id']))
        discount_id = None
        if bill:
            result = _store_bill(conn, user_id, text, bill, app_name, now)
        elif discount:
            result, discount_id = _store_discount(conn, user_id, text, discount, app_name, now)
        elif not parsed:
            result = 'ignored'
            if not (ruled and ruled.get('skip')):
                _keep_unread(conn, user_id, text, app_name, now)    # 형식을 만들 본보기로 (설정 > 알림 읽는 법)
        elif conn.execute("SELECT 1 FROM ledger_inbox WHERE user_id = ? AND raw = ? AND created_at >= datetime(?, ?)",
                          (user_id, text[:500], now, f'-{HOOK_DUPLICATE_MINUTES} minutes')).fetchone():
            result = 'duplicate'
        elif conn.execute("SELECT COUNT(*) FROM ledger_inbox WHERE user_id = ? AND created_at >= datetime(?, '-1 hour')",
                          (user_id, now)).fetchone()[0] >= HOOK_MAX_PER_HOUR:
            result = 'too_many'
        else:
            source, is_pay = _source(text, parsed, app)
            if not parsed['card'] and not is_pay and _card_of_source(source):
                parsed['card'] = _card_of_source(source)    # 글에 카드 이름이 없는 카드사 앱 알림 ('(결제) 39,500원 …'): 보낸 앱 이름이 카드
            # 상대방에게 보내기 규칙 (내가 정한 낱말): 나만 · 바로 보내기 · 같이 보내기. 규칙이 없으면 내 대기함에만
            send_rule = _send_rule(conn, user_id, text)
            if send_rule:
                conn.execute("UPDATE ledger_send_rules SET hits = hits + 1, last_hit = ? WHERE id = ?", (now, send_rule['id']))
            mode = send_rule['mode'] if send_rule else ''
            owner = send_rule['to'] if mode == 'forward' else None
            share_to = send_rule['to'] if mode == 'share' else None
            head = None if owner else _merge_target(conn, user_id, parsed, source, now)
            if owner:
                forwarded = _forward_notice(conn, user_id, owner, text, parsed, source, now)
                result = 'sent'
            elif head:
                notice_id = _store_notice(conn, user_id, text, parsed, source, head['id'])
                # 카드사 알림이 뒤에 왔고 지금 대표 내용이 페이 알림이면 카드·시각을 카드사 것으로 (고친 가게·날짜·고른 분류는 그대로)
                base = conn.execute("SELECT source FROM ledger_inbox WHERE id = ?", (_base_id(head),)).fetchone()
                if not is_pay and _is_pay(base['source']):
                    _apply_content(conn, head, {'merchant': parsed['merchant'], 'card': parsed['card'], 'used_on': parsed['used_on'],
                                                'time': parsed['time']}, notice_id, keep_edits=True)
                elif parsed['card'] and not head['card']:
                    # 먼저 온 알림에 카드 이름이 없었으면 (앱 이름 없는 '(결제) …' 알림) 뒤에 온 알림의 카드로
                    conn.execute("UPDATE ledger_inbox SET card = ? WHERE id = ?", (parsed['card'], head['id']))
                notice_id, result = head['id'], 'merged'
            else:
                notice_id = _store_notice(conn, user_id, text, parsed, source)
                result = 'saved'
            if share_to:
                shared = _share_notice(conn, user_id, share_to, text, parsed, source, now, notice_id)
        item = None
        if result in ('saved', 'merged'):
            row = conn.execute("SELECT i.*, c.name AS cat_name FROM ledger_inbox i LEFT JOIN ledger_categories c ON c.id = i.category_id "
                               "WHERE i.id = ?", (notice_id,)).fetchone()
            item = {'inbox_id': row['id'], 'amount': row['amount'], 'merchant': row['merchant'], 'card': row['card'],
                    'cancel': bool(row['is_cancel']), 'category': row['cat_name']}
            if result == 'merged':
                base = _base_id(row)
                group = _group_sources(conn, row)
                item['merged'] = [r['source'] for r in group if r['id'] != base]
                item['sources'] = [r['source'] for r in group]
        conn.execute("UPDATE ledger_hook_keys SET last_used = ?, last_status = ? WHERE user_id = ?", (now, result, user_id))
        if item:
            cards.sync_user(conn, user_id)
        if shared:
            cards.sync_user(conn, shared['user_id'])
            me_row = conn.execute("SELECT name FROM ledger_users WHERE id = ?", (user_id,)).fetchone()
            me_name = me_row['name'] if me_row else '?'
        if result == 'sent':
            cards.sync_user(conn, user_id)
            cards.sync_user(conn, owner['id'])
            me = conn.execute("SELECT name FROM ledger_users WHERE id = ?", (user_id,)).fetchone()
    if result == 'sent' and forwarded:
        # 받은 사람에게 '결제를 보냈어요', 나에게는 '○○님에게 보냈어요'만 (금액 인식 알림은 띄우지 않음: 앱은 'sent'를 '보냄'으로만 적음).
        # 같은 결제의 두 번째 알림을 이미 보낸 결제에 묶었으면 알리지 않음
        try:
            import ledger_push
            ledger_push.inbox_sent(me['name'] if me else '?', owner['id'], forwarded)
            ledger_push.inbox_forwarded(owner['name'], user_id, forwarded)
        except Exception:
            pass
    if shared:
        # 같이 보내기: 받은 사람에게 '결제가 같이 왔어요' (나에게는 평소처럼 금액 인식 알림)
        try:
            import ledger_push
            ledger_push.inbox_shared(me_name, shared['user_id'], shared)
        except Exception:
            pass
    if discount_id:
        cards.discount_push(user_id, discount_id)    # 할인 받음 알림 (내 휴대폰, 따로 스레드에서)
    if item:
        # 카드 탭에 실적을 정한 카드의 결제면 그 카드 실적 한 줄 (앱 1.54부터 금액 인식 알림에)
        perf = cards.notice_line(user_id, item['inbox_id'])
        if perf:
            item['perf'] = perf
    return result, item


def _forward_notice(conn, user_id, to, text, parsed, source, now):
    """바로 보내기 규칙에 맞는 알림을 받는 순간 to의 대기함에 (sent_by = 나, '보내기'와 같음). 내 대기함에는 보낸 버린 알림으로 (되살릴 수 있음).
    같은 결제의 다른 곳 알림(카드사 앱 + 문자)을 이미 보냈으면 그 결제에 묶음.
    새로 보냈으면 받은 사람 쪽 결제(dict), 묶었으면 None"""
    mine = _store_notice(conn, user_id, text, parsed, source)
    conn.execute("UPDATE ledger_inbox SET discarded_at = ?, sent_to = ? WHERE id = ?", (now, to['id'], mine))
    head = _merge_target(conn, to['id'], parsed, source, now, sent_by=user_id)
    theirs = _store_notice(conn, to['id'], text, parsed, source, head['id'] if head else None)
    conn.execute("UPDATE ledger_inbox SET sent_by = ? WHERE id = ?", (user_id, theirs))
    if head:
        return None
    return dict(conn.execute("SELECT * FROM ledger_inbox WHERE id = ?", (theirs,)).fetchone())


# ---------- 상대방에게 보내기 규칙 (설정 > 상대방에게 보내기): 내 휴대폰으로 온 결제 알림 글에 고른 낱말이 모두 있으면 ----------
# mine 나만 · forward 바로 보내기 (상대방 대기함으로만, 내 것은 보낸 버린 알림) ·
# share 같이 보내기 (두 사람 대기함에 다 넣고 pair_id로 짝지음. 먼저 확정한 사람 것만 기록되고 짝은 버린 알림으로, taken_by)
# 낱말은 띄어쓰기·대소문자를 무시하고 찾음. 여러 규칙이 맞으면 낱말이 많은 것(더 좁은 것) → 나중에 만든 것
SEND_MODES = ('mine', 'forward', 'share')
SEND_WORDS_MAX = 6
SEND_WORD_MAX = 40
SEND_RULES_MAX = 50
SEND_RECENT_DAYS = 30
SEND_RECENT_MAX = 60


def _send_norm(text):
    return ''.join(str(text or '').split()).casefold()


def _send_people(conn, user_id):
    """보낼 수 있는 사람 (가계부를 쓰는 허락받은 사람, 나 빼고) {id: name}"""
    return {r['id']: r['name'] for r in conn.execute(
        f"SELECT id, name FROM ledger_users u WHERE status = 'approved' AND id != ? AND {accounts.has_feature_sql('u', 'ledger')} ORDER BY id",
        (user_id,))}


def _send_rule(conn, user_id, text):
    """이 알림 글에 맞는 내 보내기 규칙 {id, mode, to: {id, name} 또는 None}. 받을 사람이 없어졌으면 그 규칙은 건너뜀"""
    norm = _send_norm(text)
    people = None
    rows = conn.execute("SELECT * FROM ledger_send_rules WHERE user_id = ? ORDER BY id DESC", (user_id,)).fetchall()
    hits = []
    for r in rows:
        words = [_send_norm(w) for w in json.loads(r['words'] or '[]')]
        if words and all(w and w in norm for w in words):
            hits.append((len(words), r))
    for _, r in sorted(hits, key=lambda h: -h[0]):
        if r['mode'] == 'mine':
            return {'id': r['id'], 'mode': 'mine', 'to': None}
        people = _send_people(conn, user_id) if people is None else people
        if r['to_id'] in people:
            return {'id': r['id'], 'mode': r['mode'], 'to': {'id': r['to_id'], 'name': people[r['to_id']]}}
    return None


def _share_notice(conn, user_id, to, text, parsed, source, now, my_id):
    """같이 보내기: 내 대기함의 결제(my_id, 대표 알림 또는 묶인 알림)와 같은 것을 to의 대기함에도 (sent_by = 나).
    같은 결제의 다른 곳 알림을 이미 같이 보냈으면 그 결제에 묶음. 새로 넣었으면 받은 사람 쪽 결제(dict), 묶었으면 None"""
    mine = conn.execute("SELECT * FROM ledger_inbox WHERE id = ?", (my_id,)).fetchone()
    my_head = mine['merged_into'] or mine['id']
    head = _merge_target(conn, to['id'], parsed, source, now, sent_by=user_id)
    theirs = _store_notice(conn, to['id'], text, parsed, source, head['id'] if head else None)
    conn.execute("UPDATE ledger_inbox SET sent_by = ? WHERE id = ?", (user_id, theirs))
    if head:
        return None
    conn.execute("UPDATE ledger_inbox SET pair_id = ? WHERE id = ?", (my_head, theirs))
    conn.execute("UPDATE ledger_inbox SET pair_id = ? WHERE id = ?", (theirs, my_head))
    return dict(conn.execute("SELECT * FROM ledger_inbox WHERE id = ?", (theirs,)).fetchone())


def _take_pair(conn, row, taken):
    """확정한 결제(row)의 같이 받은 짝이 아직 대기 중이면 짝 대기함에서 뺌 (버린 알림으로, taken_by = 확정한 사람).
    taken: [(짝 주인 id, 뺀 알림 id들)]에 더함 (확정이 끝난 뒤 짝 휴대폰의 금액 인식 알림을 지우게)"""
    if not row['pair_id']:
        return
    pair = conn.execute("SELECT * FROM ledger_inbox WHERE id = ? AND discarded_at IS NULL AND merged_into IS NULL", (row['pair_id'],)).fetchone()
    if not pair or pair['user_id'] == row['user_id']:
        return
    ids = _group_ids(conn, pair['id'])
    conn.execute("UPDATE ledger_inbox SET discarded_at = ?, taken_by = ?, taken_seen = 0, pair_id = NULL WHERE id = ? OR merged_into = ?",
                 (_now(), row['user_id'], pair['id'], pair['id']))
    cards.sync_user(conn, pair['user_id'])
    if taken is not None:
        taken.append((pair['user_id'], ids))


def _pair_name(conn, row, names):
    """같이 받은 짝이 아직 대기 중이면 짝 주인 이름"""
    if not row['pair_id']:
        return None
    pair = conn.execute("SELECT user_id FROM ledger_inbox WHERE id = ? AND discarded_at IS NULL AND merged_into IS NULL",
                        (row['pair_id'],)).fetchone()
    return names.get(pair['user_id'], '알 수 없음') if pair and pair['user_id'] != row['user_id'] else None


def send_rules(user):
    """설정 > 상대방에게 보내기: {rules: [{id, words, mode, to, to_name, sample, hits, last_hit}],
    people: [{id, name}] 보낼 수 있는 사람, recent: 최근 SEND_RECENT_DAYS일 내 결제 알림 글 [{raw, source, at, amount, merchant}] (본보기 고르기·맞는 수),
    taken: 짝이 먼저 확정해 내 대기함에서 뺀 결제 중 아직 못 본 것 [{id, amount, merchant, used_on, by}]}"""
    with _db() as conn:
        people = _send_people(conn, user['id'])
        names = _user_names(conn)
        rules = [{'id': r['id'], 'words': json.loads(r['words'] or '[]'), 'mode': r['mode'], 'to': r['to_id'],
                  'to_name': names.get(r['to_id']) if r['to_id'] is not None else None, 'sample': r['sample'],
                  'hits': r['hits'], 'last_hit': r['last_hit']}
                 for r in conn.execute("SELECT * FROM ledger_send_rules WHERE user_id = ? ORDER BY id", (user['id'],))]
        since = conn.execute("SELECT datetime(?, ?)", (_now(), f'-{SEND_RECENT_DAYS} days')).fetchone()[0]
        recent, seen = [], set()
        rows = conn.execute("""SELECT raw, source, created_at AS at, amount, merchant FROM ledger_inbox
                               WHERE user_id = ? AND sent_by IS NULL AND created_at >= ?
                               UNION ALL
                               SELECT n.raw, n.source, n.received_at AS at, e.amount, n.merchant FROM ledger_entry_notices n
                               JOIN ledger_entries e ON e.id = n.entry_id WHERE e.user_id = ? AND n.received_at >= ?
                               ORDER BY at DESC""", (user['id'], since, user['id'], since)).fetchall()
        for r in rows:
            if r['raw'] in seen or len(recent) >= SEND_RECENT_MAX:
                continue
            seen.add(r['raw'])
            recent.append({'raw': r['raw'], 'source': r['source'] or '', 'at': r['at'], 'amount': r['amount'], 'merchant': r['merchant'] or ''})
        taken = [{'id': r['id'], 'amount': r['amount'], 'merchant': r['merchant'], 'used_on': r['used_on'],
                  'by': names.get(r['taken_by'], '알 수 없음')}
                 for r in conn.execute("""SELECT * FROM ledger_inbox WHERE user_id = ? AND taken_by IS NOT NULL AND taken_seen = 0
                                          AND merged_into IS NULL AND discarded_at >= datetime(?, '-3 days') ORDER BY discarded_at DESC""",
                                       (user['id'], _now()))]
        return {'rules': rules,
                'people': [{'id': i, 'name': n} for i, n in people.items()], 'recent': recent, 'taken': taken}


def save_send_rule(user, rule_id, words, mode, to_id, sample=''):
    """보내기 규칙 넣기·고치기 (rule_id가 있으면 고치기). words: 알림 글에서 고른 낱말 목록"""
    if mode not in SEND_MODES:
        raise LedgerError('보내는 방식을 골라 주세요.')
    if not isinstance(words, list) or not all(isinstance(w, str) for w in words):
        raise LedgerError('낱말을 골라 주세요.')
    clean = []
    for w in words:
        w = ' '.join(w.split())[:SEND_WORD_MAX]
        if _send_norm(w) and w not in clean:
            clean.append(w)
    if not clean:
        raise LedgerError('알림을 알아볼 낱말을 하나 이상 골라 주세요.')
    if len(clean) > SEND_WORDS_MAX:
        raise LedgerError(f'낱말은 {SEND_WORDS_MAX}개까지 고를 수 있어요.')
    if len(''.join(_send_norm(w) for w in clean)) < 2:
        raise LedgerError('낱말을 두 글자 이상 골라 주세요.')
    sample = str(sample or '')[:500]
    with _db() as conn, conn:
        if mode == 'mine':
            to_id = None
        else:
            people = _send_people(conn, user['id'])
            if type(to_id) is not int or to_id not in people:
                raise LedgerError('받을 사람을 골라 주세요.')
        if rule_id is not None:
            row = conn.execute("SELECT id FROM ledger_send_rules WHERE id = ? AND user_id = ?", (rule_id, user['id'])).fetchone()
            if not row:
                raise LedgerError('없는 규칙이에요.')
            conn.execute("UPDATE ledger_send_rules SET words = ?, mode = ?, to_id = ?, sample = CASE WHEN ? = '' THEN sample ELSE ? END WHERE id = ?",
                         (json.dumps(clean, ensure_ascii=False), mode, to_id, sample, sample, rule_id))
            return rule_id
        if conn.execute("SELECT COUNT(*) FROM ledger_send_rules WHERE user_id = ?", (user['id'],)).fetchone()[0] >= SEND_RULES_MAX:
            raise LedgerError(f'규칙은 {SEND_RULES_MAX}개까지 만들 수 있어요.')
        same = conn.execute("SELECT id FROM ledger_send_rules WHERE user_id = ? AND words = ?",
                            (user['id'], json.dumps(clean, ensure_ascii=False))).fetchone()
        if same:
            conn.execute("UPDATE ledger_send_rules SET mode = ?, to_id = ? WHERE id = ?", (mode, to_id, same['id']))
            return same['id']
        return conn.execute("INSERT INTO ledger_send_rules(user_id, words, mode, to_id, sample, created_at) VALUES(?, ?, ?, ?, ?, ?)",
                            (user['id'], json.dumps(clean, ensure_ascii=False), mode, to_id, sample, _now())).lastrowid


def delete_send_rule(user, rule_id):
    with _db() as conn, conn:
        if not conn.execute("DELETE FROM ledger_send_rules WHERE id = ? AND user_id = ?", (rule_id, user['id'])).rowcount:
            raise LedgerError('없는 규칙이에요.')


def seen_taken(user):
    """'○○님이 확정해서 뺐어요' 줄을 봤음"""
    with _db() as conn, conn:
        conn.execute("UPDATE ledger_inbox SET taken_seen = 1 WHERE user_id = ? AND taken_by IS NOT NULL", (user['id'],))


def _store_discount(conn, user_id, text, d, app_name, now):
    """할인 알림을 card_discounts에: ('discount', 넣은 id) 또는 같은 글이 HOOK_DUPLICATE_MINUTES분 안에 또 오면 ('duplicate', None)"""
    if conn.execute("SELECT 1 FROM card_discounts WHERE user_id = ? AND raw = ? AND created_at >= datetime(?, ?)",
                    (user_id, text[:500], now, f'-{HOOK_DUPLICATE_MINUTES} minutes')).fetchone():
        return 'duplicate', None
    cur = conn.execute("""INSERT INTO card_discounts(user_id, amount, pay_amount, merchant, card, source, raw, used_on, used_time, created_at)
                    VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                 (user_id, d['amount'], d['pay_amount'], d['merchant'], d['card'], app_name, text[:500], d['used_on'], d['time'], now))
    return 'discount', cur.lastrowid


def _store_bill(conn, user_id, text, b, app_name, now):
    """청구서 알림을 card_bill_notices에: 'bill' 또는 같은 글이 HOOK_DUPLICATE_MINUTES분 안에 또 오면 'duplicate'"""
    if conn.execute("SELECT 1 FROM card_bill_notices WHERE user_id = ? AND raw = ? AND created_at >= datetime(?, ?)",
                    (user_id, text[:500], now, f'-{HOOK_DUPLICATE_MINUTES} minutes')).fetchone():
        return 'duplicate'
    conn.execute("""INSERT INTO card_bill_notices(user_id, amount, card, source, raw, pay_on, created_at, card_id) VALUES(?, ?, ?, ?, ?, ?, ?, ?)""",
                 (user_id, b['amount'], b['card'], app_name, text[:500], b['pay_on'], now, b.get('card_id')))
    return 'bill'


def send_test_notice(user):
    """'시험 알림 보내기': 연결 주소로 온 것처럼 대기함에 시험 결제 하나"""
    from ledger_parse import parse
    now = _now()
    text = TEST_NOTICE.format(date=f'{int(now[5:7])}/{int(now[8:10])}', time=now[11:16])
    with _db() as conn, conn:
        _store_notice(conn, user['id'], text, parse(text))


# ---------- 알림 읽는 법: 사람이 정한 카드사 알림 형식 (ledger_parse가 기본 읽기보다 먼저, 모두 함께 씀) ----------
UNREAD_KEEP_DAYS = 30
UNREAD_MAX = 50
PARSE_RULE_NAME_MAX = 30
PARSE_TEST_RECENT = 60      # 시험해 보기: 최근 받은 알림 이만큼에 맞춰 봄
PARSE_TEST_SHOW = 10


def _load_parse_rules():
    """켜진 형식 (ledger_parse.user_rules가 부름)"""
    with _db() as conn:
        return [dict(r) for r in conn.execute("SELECT id, name, template, card, skip FROM ledger_parse_rules WHERE enabled = 1")]


def parse_rules():
    """설정 > 알림 읽는 법 목록 (만든 순)"""
    with _db() as conn:
        return [{**dict(r), 'skip': bool(r['skip']), 'enabled': bool(r['enabled'])} for r in conn.execute(
            """SELECT id, name, sample, template, card, skip, enabled, hits, last_hit, updated_at FROM ledger_parse_rules ORDER BY id""")]


def _keep_unread(conn, user_id, text, source, now):
    """결제 알림으로 못 읽은 글을 본보기로 보관 (같은 글은 한 번, 사람마다 최근 UNREAD_KEEP_DAYS일·UNREAD_MAX개)"""
    conn.execute("DELETE FROM ledger_unread WHERE user_id = ? AND raw = ?", (user_id, text[:500]))
    conn.execute("INSERT INTO ledger_unread(user_id, raw, source, created_at) VALUES(?, ?, ?, ?)", (user_id, text[:500], source, now))
    conn.execute("DELETE FROM ledger_unread WHERE created_at < datetime(?, ?)", (now, f'-{UNREAD_KEEP_DAYS} days'))
    conn.execute("""DELETE FROM ledger_unread WHERE user_id = ? AND id NOT IN
                    (SELECT id FROM ledger_unread WHERE user_id = ? ORDER BY created_at DESC, id DESC LIMIT ?)""", (user_id, user_id, UNREAD_MAX))


def unread(user):
    """내 읽지 못한 알림 (최근 순)"""
    with _db() as conn:
        return [dict(r) for r in conn.execute("""SELECT id, raw, source, created_at FROM ledger_unread WHERE user_id = ?
                                                 AND created_at >= datetime(?, ?) ORDER BY created_at DESC, id DESC""",
                                              (user['id'], _now(), f'-{UNREAD_KEEP_DAYS} days'))]


def delete_unread(user, unread_id):
    with _db() as conn, conn:
        if not conn.execute("DELETE FROM ledger_unread WHERE id = ? AND user_id = ?", (unread_id, user['id'])).rowcount:
            raise LedgerError('없는 알림이에요.')


def _parse_rule_values(name, template, card, skip, sample):
    """형식 값 검사 → (rule dict, 이름, 형식 글, 카드, skip, 본보기)"""
    from ledger_parse import make_rule, template_fields, TEMPLATE_MAX
    template = str(template or '').strip()
    name = ' '.join(str(name or '').split())[:PARSE_RULE_NAME_MAX]
    card = ' '.join(str(card or '').split())[:20]
    sample = str(sample or '').strip()[:500]
    skip = bool(skip)
    if not template or len(template) > TEMPLATE_MAX:
        raise LedgerError('형식을 넣어 주세요.')
    if not skip and 'amount' not in template_fields(template):
        raise LedgerError('금액이 어디인지 골라 주세요.')
    rule = make_rule({'id': None, 'template': template, 'card': card, 'skip': skip})
    if not rule:
        raise LedgerError('알아볼 글자가 너무 적어요. 금액·가게 말고 늘 같은 글자를 더 남겨 주세요.')
    if sample and not rule['regex'].search(_clean(sample)):
        raise LedgerError('본보기 알림이 이 형식에 맞지 않아요.')
    return rule, name or (card or '새 형식'), template, card, skip, sample


def _clean(text):
    from ledger_parse import _clean_text
    return _clean_text(text)


def _row_time(row):
    try:
        return datetime.strptime(row['created_at'], '%Y-%m-%d %H:%M:%S')
    except (TypeError, ValueError):
        return None


def _others(rule_id):
    """이 형식(rule_id)을 뺀 지금 켜진 형식들"""
    from ledger_parse import user_rules
    return [r for r in user_rules() if r['id'] != rule_id]


def _brief(p):
    return p and {k: p[k] for k in ('amount', 'merchant', 'card', 'used_on', 'time', 'cancel')}


def test_parse_rule(user, template, card='', skip=False, sample='', rule_id=None):
    """저장 전 시험: 본보기 알림을 지금(이 형식 없이)과 새 형식으로 읽은 것, 최근 받은 알림(대기함·버린 알림·읽지 못한 알림)에 맞춰 본 것.
    → {sample: {now, rule}, recent: {total, matched, changed: [{raw, created_at, now, rule}]}} (now·rule은 결제 알림이 아니면 None)"""
    from ledger_parse import parse
    rule, *_ = _parse_rule_values('', template, card, skip, '')
    others = _others(rule_id)
    out = {'sample': None}
    if sample:
        out['sample'] = {'now': _brief(parse(sample, rules=others)), 'rule': _brief(parse(sample, rules=[rule])),
                         'matched': bool(rule['regex'].search(_clean(sample)))}
    with _db() as conn:
        rows = conn.execute("""SELECT raw, created_at FROM (
                                   SELECT raw, created_at FROM ledger_inbox WHERE user_id = ?
                                   UNION ALL SELECT raw, created_at FROM ledger_unread WHERE user_id = ?)
                               ORDER BY created_at DESC LIMIT ?""", (user['id'], user['id'], PARSE_TEST_RECENT)).fetchall()
    seen, matched, changed = set(), 0, []
    for r in rows:
        if r['raw'] in seen or not r['raw']:
            continue
        seen.add(r['raw'])
        if not rule['regex'].search(_clean(r['raw'])):
            continue
        matched += 1
        now = _row_time(r)
        before, after = _brief(parse(r['raw'], now, rules=others)), _brief(parse(r['raw'], now, rules=[rule]))
        if before != after and len(changed) < PARSE_TEST_SHOW:
            changed.append({'raw': r['raw'][:300], 'created_at': r['created_at'], 'now': before, 'rule': after})
    out['recent'] = {'total': len(seen), 'matched': matched, 'changed': changed}
    return out


def save_parse_rule(user, rule_id, name, template, card='', skip=False, sample='', reapply=True):
    """형식 저장 (rule_id가 없으면 새로). reapply면 내 대기함의 맞는 결제를 새 형식으로 다시 읽고(사람이 고친 칸은 그대로),
    읽지 못한 알림 중 이제 읽히는 것은 대기함으로. → {id, reread: 다시 읽은 결제 수, added: 대기함에 넣은 수}"""
    from ledger_parse import forget_rules
    _, name, template, card, skip, sample = _parse_rule_values(name, template, card, skip, sample)
    now = _now()
    with _db() as conn, conn:
        if rule_id is None:
            rule_id = conn.execute("""INSERT INTO ledger_parse_rules(name, sample, template, card, skip, created_at, updated_at)
                                      VALUES(?, ?, ?, ?, ?, ?, ?)""", (name, sample, template, card, int(skip), now, now)).lastrowid
        elif not conn.execute("""UPDATE ledger_parse_rules SET name = ?, sample = ?, template = ?, card = ?, skip = ?, enabled = 1, updated_at = ?
                                 WHERE id = ?""", (name, sample, template, card, int(skip), now, rule_id)).rowcount:
            raise LedgerError('없는 형식이에요.')
    forget_rules()
    reread = added = 0
    if reapply:
        reread, added = _reapply_rule(user, rule_id)
    return {'id': rule_id, 'reread': reread, 'added': added}


def _reapply_rule(user, rule_id):
    from ledger_parse import parse, user_rules
    rule = next((r for r in user_rules() if r['id'] == rule_id), None)
    if not rule:
        return 0, 0
    others = _others(rule_id)
    reread = added = 0
    with _db() as conn, conn:
        for head in conn.execute("""SELECT * FROM ledger_inbox WHERE user_id = ? AND discarded_at IS NULL AND merged_into IS NULL""",
                                 (user['id'],)).fetchall():
            base = head if head['based_on'] is None else conn.execute("SELECT * FROM ledger_inbox WHERE id = ?", (head['based_on'],)).fetchone()
            if not base or not rule['regex'].search(_clean(base['raw'])):
                continue
            now = _row_time(base)
            new = parse(base['raw'], now)
            if new is None:
                if rule.get('skip'):
                    conn.execute("UPDATE ledger_inbox SET discarded_at = ? WHERE id = ? OR merged_into = ?", (_now(), head['id'], head['id']))
                    reread += 1
                continue
            if new.get('rule') != rule_id:
                continue
            old = parse(base['raw'], now, rules=others) or {}
            # 사람이 고친 칸(전에 읽은 것·기억한 이름과 다른 것)은 그대로
            merchant, auto_cat = _auto(conn, new['merchant'])
            if old and head['merchant'] not in (old['merchant'], _alias(conn, old['merchant'])):
                merchant, auto_cat = head['merchant'], None
            amount = new['amount'] if not old or head['amount'] == old['amount'] else head['amount']
            used_on = new['used_on'] if not old or head['used_on'] == old['used_on'] else head['used_on']
            card = new['card'] or _card_of_source(base['source']) or head['card']
            category = head['category_id']
            if category is None and not head['is_cancel']:
                category = auto_cat or _rule_category(conn, merchant)
            values = (amount, merchant, card, used_on, new['time'], category)
            if values != (head['amount'], head['merchant'], head['card'], head['used_on'], head['used_time'], head['category_id']):
                conn.execute("UPDATE ledger_inbox SET amount = ?, merchant = ?, card = ?, used_on = ?, used_time = ?, category_id = ? WHERE id = ?",
                             (*values, head['id']))
                reread += 1
        if not rule.get('skip'):
            for u in conn.execute("SELECT * FROM ledger_unread WHERE user_id = ? ORDER BY created_at, id", (user['id'],)).fetchall():
                parsed = parse(u['raw'], _row_time(u))
                if not parsed or parsed.get('rule') != rule_id:
                    continue
                if not parsed['card'] and _card_of_source(u['source']):
                    parsed['card'] = _card_of_source(u['source'])
                notice_id = _store_notice(conn, user['id'], u['raw'], parsed, u['source'])
                conn.execute("UPDATE ledger_inbox SET created_at = ? WHERE id = ?", (u['created_at'], notice_id))
                conn.execute("DELETE FROM ledger_unread WHERE id = ?", (u['id'],))
                added += 1
        if reread or added:
            cards.sync_user(conn, user['id'])
    return reread, added


def toggle_parse_rule(rule_id, enabled):
    from ledger_parse import forget_rules
    with _db() as conn, conn:
        if not conn.execute("UPDATE ledger_parse_rules SET enabled = ?, updated_at = ? WHERE id = ?", (1 if enabled else 0, _now(), rule_id)).rowcount:
            raise LedgerError('없는 형식이에요.')
    forget_rules()


def delete_parse_rule(rule_id):
    """형식 지우기 (대기함에 이미 들어온 결제는 그대로)"""
    from ledger_parse import forget_rules
    with _db() as conn, conn:
        if not conn.execute("DELETE FROM ledger_parse_rules WHERE id = ?", (rule_id,)).rowcount:
            raise LedgerError('없는 형식이에요.')
    forget_rules()


# ---------- 기본 읽기 고치기: ledger_parse의 낱말 목록·특수 읽기를 사람이 고침 (고친 것만 저장, 모두 함께 씀) ----------
def _load_parse_settings():
    """고친 것 {key: 값} (ledger_parse.config가 부름)"""
    with _db() as conn:
        out = {}
        for r in conn.execute("SELECT key, value FROM ledger_parse_settings"):
            try:
                out[r['key']] = json.loads(r['value'])
            except ValueError:
                pass
        return out


def parse_settings():
    """설정 > 기본 읽기: {lists: [{key, title, desc, defaults, add, remove, count}], flags: [{key, title, on, default}],
    max: {key, title, desc, default, value, min, max}, changed: 고친 항목 수}"""
    from ledger_parse import SETTING_LISTS, SETTING_FLAGS, SETTING_MAX
    o = _load_parse_settings()
    lists = []
    for key, (title, desc, default) in SETTING_LISTS.items():
        v = o.get(key) if isinstance(o.get(key), dict) else {}
        add, remove = [w for w in v.get('add') or [] if w not in default], [w for w in v.get('remove') or [] if w in default]
        lists.append({'key': key, 'title': title, 'desc': desc, 'defaults': list(default), 'add': add, 'remove': remove,
                      'count': len(default) - len(remove) + len(add)})
    flags = [{'key': k, 'title': t, 'default': d, 'on': o[k] if isinstance(o.get(k), bool) else d} for k, (t, d) in SETTING_FLAGS.items()]
    key, title, desc, default, lo, hi = SETTING_MAX
    value = o[key] if type(o.get(key)) is int else default
    changed = sum(bool(x['add'] or x['remove']) for x in lists) + sum(f['on'] != f['default'] for f in flags) + (value != default)
    return {'lists': lists, 'flags': flags, 'changed': changed,
            'max': {'key': key, 'title': title, 'desc': desc, 'default': default, 'value': value, 'min': lo, 'max': hi}}


def _setting_value(key, value):
    """고친 값 검사 → 저장할 값 (기본값과 같으면 None = 고친 것 없음)"""
    from ledger_parse import SETTING_LISTS, SETTING_FLAGS, SETTING_MAX, SETTING_WORD_MAX, SETTING_ADD_MAX
    if key in SETTING_LISTS:
        default = SETTING_LISTS[key][2]
        if not isinstance(value, dict):
            raise LedgerError('잘못된 값이에요.')
        add, remove = [], []
        for w in value.get('add') or []:
            w = ' '.join(str(w).split()) if isinstance(w, str) else ''
            if not w or len(w) > SETTING_WORD_MAX:
                raise LedgerError(f'낱말은 1~{SETTING_WORD_MAX}자로 넣어 주세요.')
            if w not in default and w not in add:
                add.append(w)
        if len(add) > SETTING_ADD_MAX:
            raise LedgerError(f'더한 낱말은 {SETTING_ADD_MAX}개까지예요.')
        remove = [w for w in default if w in (value.get('remove') or [])]
        if key == 'pay_words' and len(default) - len(remove) + len(add) == 0:
            raise LedgerError('결제 낱말이 하나는 있어야 결제 알림을 읽어요.')
        return {'add': add, 'remove': remove} if add or remove else None
    if key in SETTING_FLAGS:
        if not isinstance(value, bool):
            raise LedgerError('잘못된 값이에요.')
        return None if value == SETTING_FLAGS[key][1] else value
    if key == SETTING_MAX[0]:
        if type(value) is not int or not SETTING_MAX[4] <= value <= SETTING_MAX[5]:
            raise LedgerError(f'{SETTING_MAX[4]}~{SETTING_MAX[5]} 사이로 넣어 주세요.')
        return None if value == SETTING_MAX[3] else value
    raise LedgerError('없는 설정이에요.')


def test_parse_setting(user, key, value):
    """저장 전 시험: 최근 받은 알림(대기함·버린 알림·읽지 못한 알림)을 지금 설정과 바꾼 설정으로 읽어 달라지는 것
    → {total, changed: [{raw, created_at, now, new}]} (now·new는 결제 알림이 아니면 None)"""
    from ledger_parse import parse, Config
    stored = _setting_value(key, value)
    cur = _load_parse_settings()
    new = {k: v for k, v in cur.items() if k != key}
    if stored is not None:
        new[key] = stored
    c_now, c_new = Config(cur), Config(new)
    with _db() as conn:
        rows = conn.execute("""SELECT raw, created_at FROM (
                                   SELECT raw, created_at FROM ledger_inbox WHERE user_id = ?
                                   UNION ALL SELECT raw, created_at FROM ledger_unread WHERE user_id = ?)
                               ORDER BY created_at DESC LIMIT ?""", (user['id'], user['id'], PARSE_TEST_RECENT)).fetchall()
    seen, changed, count = set(), [], 0
    for r in rows:
        if not r['raw'] or r['raw'] in seen:
            continue
        seen.add(r['raw'])
        now = _row_time(r)
        a, b = _brief(parse(r['raw'], now, c=c_now)), _brief(parse(r['raw'], now, c=c_new))
        if a != b:
            count += 1
            if len(changed) < PARSE_TEST_SHOW:
                changed.append({'raw': r['raw'][:300], 'created_at': r['created_at'], 'now': a, 'new': b})
    return {'total': len(seen), 'count': count, 'changed': changed}


def save_parse_setting(key, value):
    """기본 읽기 하나 저장 (기본값과 같으면 고친 것을 지움)"""
    from ledger_parse import forget_settings
    stored = _setting_value(key, value)
    with _db() as conn, conn:
        if stored is None:
            conn.execute("DELETE FROM ledger_parse_settings WHERE key = ?", (key,))
        else:
            conn.execute("""INSERT INTO ledger_parse_settings(key, value, updated_at) VALUES(?, ?, ?)
                            ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at""",
                         (key, json.dumps(stored, ensure_ascii=False), _now()))
    forget_settings()


def reset_parse_settings(key=None):
    """기본값으로 (key가 없으면 모두)"""
    from ledger_parse import forget_settings
    with _db() as conn, conn:
        if key is None:
            conn.execute("DELETE FROM ledger_parse_settings")
        else:
            conn.execute("DELETE FROM ledger_parse_settings WHERE key = ?", (str(key),))
    forget_settings()


def _cancel_match(conn, item):
    """취소 알림과 맞는 기록: 같은 사람·같은 금액·같은 가게, 취소일 이전 CANCEL_MATCH_DAYS일 안에서 가장 최근"""
    from ledger_parse import rule_key
    rows = conn.execute("""SELECT id, used_on, memo FROM ledger_entries WHERE user_id = ? AND amount = ? AND used_on <= ?
                           AND used_on >= date(?, ?) ORDER BY used_on DESC, id DESC""",
                        (item['user_id'], item['amount'], item['used_on'], item['used_on'], f'-{CANCEL_MATCH_DAYS} days')).fetchall()
    key = rule_key(item['merchant'])
    for r in rows:
        memo = rule_key(r['memo'])
        if not key or not memo or key in memo or memo in key:
            return {'id': r['id'], 'used_on': r['used_on']}
    return None


def _history_map(conn):
    """지난 기록의 분류 추천: {가게 글자(rule_key): (분류 ID, 그 분류로 쓴 횟수, 메모)}. 가계부를 함께 쓰는 사람 모두의 지출 기록에서,
    메모가 같은 가게(띄어쓰기·(주) 등을 빼고 같은 글자)로 가장 많이 쓴 분류 (같으면 최근에 쓴 것)"""
    from ledger_parse import rule_key
    found = {}   # key -> {category_id: (횟수, 최근 (used_on, id), 그 최근 기록의 메모)}
    for r in conn.execute("""SELECT e.id, e.memo, e.used_on, e.category_id FROM ledger_entries e
                             JOIN ledger_categories c ON c.id = e.category_id WHERE c.kind = 'expense' AND e.memo != ''"""):
        key = rule_key(r['memo'])
        if not key:
            continue
        cats = found.setdefault(key, {})
        count, last, memo = cats.get(r['category_id'], (0, ('', 0), ''))
        if (r['used_on'], r['id']) > last:
            last, memo = (r['used_on'], r['id']), r['memo']
        cats[r['category_id']] = (count + 1, last, memo)
    out = {}
    for key, cats in found.items():
        cat, (count, _, memo) = max(cats.items(), key=lambda kv: (kv[1][0], kv[1][1]))
        out[key] = (cat, count, memo)
    return out


def _suggest(history, item):
    """분류가 없는 결제 알림의 추천 {category_id, memo, count} (규칙이 먼저라 규칙으로 정해진 것·취소는 없음)"""
    from ledger_parse import rule_key
    if item['is_cancel'] or item['category_id'] is not None:
        return None
    found = history.get(rule_key(item['merchant']))
    return {'category_id': found[0], 'count': found[1], 'memo': found[2]} if found else None


def inbox(user):
    """내 확인 대기함 (최근 순). 취소 알림은 지울 기록을 찾아 붙임. 분류가 없는 결제는 지난 기록의 추천(suggest)을 붙임.
    같은 결제로 묶인 알림은 대표 알림 한 줄로: notices(받은 알림 모두, 받은 순 {id, source, raw, time, base}),
    merged(대표 내용으로 쓰지 않은 알림의 보낸 곳). 묶인 게 없으면 notices·merged는 빈 목록.
    다른 사람이 보내 준 결제는 sent_by에 보낸 사람 이름 (아니면 None)"""
    from ledger_parse import matching_rule, rule_key
    with _db() as conn:
        names = _user_names(conn)
        rows = conn.execute("""SELECT * FROM ledger_inbox WHERE user_id = ? AND discarded_at IS NULL AND merged_into IS NULL
                               ORDER BY used_on DESC, used_time DESC, id DESC""", (user['id'],)).fetchall()
        history = _history_map(conn) if rows else {}
        children = {}
        for r in conn.execute("""SELECT * FROM ledger_inbox WHERE user_id = ? AND discarded_at IS NULL AND merged_into IS NOT NULL
                                 ORDER BY created_at, id""", (user['id'],)):
            children.setdefault(r['merged_into'], []).append(r)
        items = []
        for r in rows:
            item = {k: r[k] for k in ('id', 'raw', 'amount', 'merchant', 'card', 'used_on', 'used_time', 'category_id', 'created_at')}
            group = sorted([r, *children.get(r['id'], [])], key=lambda n: (n['created_at'], n['id'])) if r['id'] in children else []
            base = _base_id(r)
            item['notices'] = [{'id': n['id'], 'source': n['source'] or '카드사', 'raw': n['raw'], 'time': (n['created_at'] or '')[11:19],
                                'base': n['id'] == base} for n in group]
            item['merged'] = [n['source'] or '카드사' for n in group if n['id'] != base]
            item['cancel'] = bool(r['is_cancel'])
            # 할부 개월 (확정하면 이 개월로 할부 기록, 1이면 일시불)
            item['installments'] = 1 if item['cancel'] else _notice_installments([n['raw'] for n in (group or [r])])
            base_raw = r['raw'] if r['based_on'] is None else next((n['raw'] for n in group if n['id'] == base), r['raw'])
            ruled = matching_rule(base_raw)
            item['parse_rule'] = ruled['id'] if ruled else None     # 이 알림을 읽은 사용자 형식 ('이 알림 읽는 법 고치기')
            item['sent_by'] = names.get(r['sent_by'], '알 수 없음') if r['sent_by'] is not None else None
            item['shared'] = _pair_name(conn, r, names)     # 같이 받은 결제: 짝 대기함 주인 이름 (먼저 확정한 쪽만 기록)
            if item['cancel']:
                item['match'] = _cancel_match(conn, r)
            item['suggest'] = _suggest(history, r)
            original = _original_merchant(conn, r)
            item['names'] = [] if item['cancel'] else _name_options(conn, original)
            # 기억한 이름이 미리 들어간 결제: 대기함에 '이 가게 자동 추천 끄기' (original: 알림에서 읽은 원래 가게 이름)
            item['original'] = original or ''
            item['auto_name'] = bool(not item['cancel'] and original and r['merchant'] != original
                                     and any(n['name'] == r['merchant'] for n in _names(conn, rule_key(original)))
                                     and not _is_off(conn, rule_key(original)))
            item['recurring'] = None if item['cancel'] else _recurring_match(conn, r)
            items.append(item)
    return items


def rules():
    with _db() as conn:
        return [dict(r) for r in conn.execute("SELECT id, pattern, category_id FROM ledger_rules ORDER BY pattern")]


def _own_item(conn, user, item_id, discarded=False):
    """내 대기함의 알림 (discarded=True면 버린 알림 중에서)"""
    row = conn.execute("SELECT * FROM ledger_inbox WHERE id = ?", (item_id,)).fetchone()
    if not row or row['user_id'] != user['id'] or (row['discarded_at'] is not None) != discarded or row['merged_into'] is not None:
        raise LedgerError('없는 알림이에요.')
    return row


def update_item(user, item_id, category_id=None, amount=None, merchant=None, used_on=None):
    """확정 전에 분류·금액·가게·날짜 고치기 (보낸 것만)"""
    with _db() as conn, conn:
        row = _own_item(conn, user, item_id)
        amount = row['amount'] if amount is None else amount
        used_on = row['used_on'] if used_on is None else used_on
        merchant = row['merchant'] if merchant is None else ' '.join(str(merchant).split())[:MEMO_MAX]
        category_id = row['category_id'] if category_id is None else category_id
        if type(amount) is not int or not 0 < amount < AMOUNT_MAX:
            raise LedgerError('금액을 넣어 주세요.')
        try:
            if not DATE_RE.fullmatch(str(used_on)):
                raise ValueError
            date.fromisoformat(used_on)
        except ValueError:
            raise LedgerError('날짜가 올바르지 않아요.')
        if category_id is not None and not conn.execute("SELECT 1 FROM ledger_categories WHERE id = ?", (category_id,)).fetchone():
            raise LedgerError('없는 분류예요.')
        conn.execute("UPDATE ledger_inbox SET amount = ?, merchant = ?, used_on = ?, category_id = ? WHERE id = ?",
                     (amount, merchant, used_on, category_id, item_id))
        if merchant != row['merchant'] or (category_id != row['category_id'] and not row['is_cancel']):
            # 다음에 같은 가게 알림이 오면 고친 이름·분류로 (바꾼 적 없는 가게는 이름을 고쳤을 때만 적음)
            _remember_name(conn, _original_merchant(conn, row), merchant, category_id, skip_id=item_id, replaced=row['merchant'])
        cards.sync_user(conn, user['id'])


def _notice_installments(raws):
    """같은 결제로 묶인 알림 글들의 할부 개월 (하나라도 할부면 그 개월, 네이버페이 알림엔 없고 카드사 알림에만 있기도 함)"""
    from ledger_parse import installment_months
    return max([installment_months(t) for t in raws] or [1])


def _confirm_row(conn, row, history=None, taken=None):
    if row['is_cancel']:
        match = _cancel_match(conn, row)
        if match:
            before = _snapshot(conn, match['id'])
            conn.execute("DELETE FROM ledger_entries WHERE id = ?", (match['id'],))
            _log_change(conn, match['id'], row['user_id'], before, None)
    else:
        # 분류를 고르지 않았으면 지난 기록의 추천으로 (화면에 미리 골라 보여 준 것)
        history = history if history is not None else _history_map(conn)
        suggest = _suggest(history, row)
        category_id = row['category_id'] if row['category_id'] is not None else (suggest or {}).get('category_id')
        if category_id is None:
            raise LedgerError('분류를 골라 주세요.')
        # 메모는 가게 이름 (고쳤으면 고친 대로, 기억해 둔 고친 이름이 있으면 그것으로 들어와 있음)
        memo = row['merchant']
        now = _now()
        # 알림에 할부 개월이 있으면 할부 기록으로 (개월이 금액보다 크면 일시불)
        months = _notice_installments([r['raw'] for r in conn.execute("SELECT raw FROM ledger_inbox WHERE id = ? OR merged_into = ?",
                                                                      (row['id'], row['id']))])
        kind = conn.execute("SELECT kind FROM ledger_categories WHERE id = ?", (category_id,)).fetchone()
        months = months if months <= row['amount'] and kind and kind['kind'] == 'expense' else 1
        entry_id = conn.execute("""INSERT INTO ledger_entries(user_id, amount, used_on, category_id, memo, installments, created_at, updated_at)
                                   VALUES(?, ?, ?, ?, ?, ?, ?, ?)""", (row['user_id'], row['amount'], row['used_on'], category_id,
                                                                      memo[:MEMO_MAX], months, now, now)).lastrowid
        _log_change(conn, entry_id, row['user_id'], None, _snapshot(conn, entry_id))
        # 원래 알림을 기록에 붙여 둠 (대기함에서는 지워지므로, 고치기 창에서 어떤 알림이었는지 보게)
        # 알림마다 글 자기 내용도 (대표 알림의 줄은 고친 내용·고른 알림 내용일 수 있어 글을 다시 읽음, 고치기 창에서 다시 고를 때)
        for n in conn.execute("SELECT * FROM ledger_inbox WHERE id = ? OR merged_into = ? ORDER BY created_at, id", (row['id'], row['id'])).fetchall():
            own = _own_content(n)
            conn.execute("""INSERT INTO ledger_entry_notices(entry_id, source, raw, received_at, base, merchant, card, used_on, used_time, pay_id)
                            VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                         (entry_id, n['source'], n['raw'], n['created_at'], 1 if n['id'] == _base_id(row) else 0, own['merchant'] or '',
                          own['card'] or '', own['used_on'] or row['used_on'], own['time'] or '', row['id']))
        # 고친 이름(또는 바꾼 적 있는 가게의 원래 이름)으로 확정한 횟수·분류: 다음 알림에 가장 많이 쓴 것을 미리 넣음
        _remember_name(conn, _original_merchant(conn, row), memo[:MEMO_MAX], category_id, confirmed=True, skip_id=row['id'])
    _take_pair(conn, row, taken)    # 같이 받은 결제면 짝 대기함에서 뺌 (가계부에 한 번만)
    ids = _group_ids(conn, row['id'])
    cards.sync_user(conn, row['user_id'])    # 카드 결제는 확정한 뒤에도 남김 (대기함에서 지우기 전에 마지막 내용으로)
    conn.execute("DELETE FROM ledger_inbox WHERE id = ? OR merged_into = ?", (row['id'], row['id']))
    return ids


def _group_ids(conn, item_id):
    """대표 알림과 거기 묶인 알림의 id"""
    return [r[0] for r in conn.execute("SELECT id FROM ledger_inbox WHERE id = ? OR merged_into = ?", (item_id, item_id))]


def _inbox_done(user_id, ids):
    """확정·버린 결제의 금액 인식 알림을 휴대폰에서 지우게 (ledger_push.inbox_done). 못 보내도 확정은 그대로"""
    try:
        import ledger_push      # ledger_push → duty_push → ledger 순으로 읽혀 여기서
        ledger_push.inbox_done(user_id, ids)
    except Exception:
        pass


def confirm_item(user, item_id):
    """확정: 결제는 기록으로(메모는 가게 이름), 취소는 맞는 기록을 지움"""
    taken = []
    with _db() as conn, conn:
        ids = _confirm_row(conn, _own_item(conn, user, item_id), taken=taken)
    _inbox_done(user['id'], ids)
    for uid, pair_ids in taken:
        _inbox_done(uid, pair_ids)


def confirm_all(user):
    """분류가 정해진(지난 기록의 추천 포함) 결제와 지울 기록을 찾은 취소를 한꺼번에 확정. 확정한 수.
    추천은 확정을 시작할 때의 기록으로 (이번에 확정한 것이 뒤의 추천을 바꾸지 않게)"""
    done, ids, taken = 0, [], []
    with _db() as conn, conn:
        history = _history_map(conn)
        for row in conn.execute("SELECT * FROM ledger_inbox WHERE user_id = ? AND discarded_at IS NULL AND merged_into IS NULL",
                                (user['id'],)).fetchall():
            if (row['is_cancel'] and _cancel_match(conn, row)) or (not row['is_cancel'] and (row['category_id'] is not None
                                                                                           or _suggest(history, row))):
                ids += _confirm_row(conn, row, history, taken)
                done += 1
    _inbox_done(user['id'], ids)
    for uid, pair_ids in taken:
        _inbox_done(uid, pair_ids)
    return done


DISCARD_KEEP_DAYS = 30


def discard_item(user, item_id):
    """버리기: 대기함에서 빼되 DISCARD_KEEP_DAYS일 동안 보관 (되살릴 수 있게). 묶인 알림도 함께"""
    with _db() as conn, conn:
        _own_item(conn, user, item_id)
        ids = _group_ids(conn, item_id)
        conn.execute("UPDATE ledger_inbox SET discarded_at = ? WHERE id = ? OR merged_into = ?", (_now(), item_id, item_id))
        cards.sync_user(conn, user['id'])
    _inbox_done(user['id'], ids)


def restore_item(user, item_id):
    """버린 알림을 대기함으로 되살림 (묶인 알림도 함께)"""
    with _db() as conn, conn:
        _own_item(conn, user, item_id, discarded=True)
        conn.execute("UPDATE ledger_inbox SET discarded_at = NULL, sent_to = NULL, taken_by = NULL WHERE id = ? OR merged_into = ?",
                     (item_id, item_id))
        cards.sync_user(conn, user['id'])


def _user_names(conn):
    return {r['id']: r['name'] for r in conn.execute("SELECT id, name FROM ledger_users")}


INBOX_COPY_COLS = ('raw', 'amount', 'merchant', 'card', 'used_on', 'used_time', 'is_cancel', 'category_id', 'created_at', 'source')


def send_item(user, item_id, to_id):
    """다른 사람에게 보내기: 내 대기함의 결제(묶인 알림 포함)를 그 사람 대기함에 넣고(sent_by = 나) 내 것은 버린 알림으로
    (sent_to = 받은 사람, 되살릴 수 있음). 받은 사람 휴대폰에 '결제를 보냈어요' 알림 (ledger_push.inbox_sent),
    내 휴대폰의 금액 인식 알림은 지움. 카드 실적은 보낸 사람 쪽에 그대로 (받은 결제는 카드 결제로 세지 않음). 받은 사람 이름"""
    if type(to_id) is not int:
        raise LedgerError('보낼 사람을 골라 주세요.')
    with _db() as conn, conn:
        row = _own_item(conn, user, item_id)
        to = conn.execute(f"SELECT id, name FROM ledger_users u WHERE id = ? AND status = 'approved' AND {accounts.has_feature_sql('u', 'ledger')}",
                          (to_id,)).fetchone()
        if not to or to['id'] == user['id']:
            raise LedgerError('보낼 사람을 골라 주세요.')
        if row['pair_id'] and conn.execute("""SELECT 1 FROM ledger_inbox WHERE id = ? AND user_id = ? AND discarded_at IS NULL
                                              AND merged_into IS NULL""", (row['pair_id'], to['id'])).fetchone():
            raise LedgerError(f"{to['name']}님 대기함에 같이 받은 결제가 이미 있어요.")
        group = _group_sources(conn, row)
        ids = [g['id'] for g in group]
        new = {}
        cols = ', '.join(INBOX_COPY_COLS)
        for g in [row] + [g for g in group if g['id'] != row['id']]:     # 대표 알림 먼저 (묶인 알림이 가리키게)
            new[g['id']] = conn.execute(
                f"INSERT INTO ledger_inbox(user_id, {cols}, merged_into, sent_by) VALUES(?, {', '.join('?' * len(INBOX_COPY_COLS))}, ?, ?)",
                (to['id'], *(g[c] for c in INBOX_COPY_COLS), None if g['id'] == row['id'] else new[row['id']], user['id'])).lastrowid
        if row['based_on'] in new:
            conn.execute("UPDATE ledger_inbox SET based_on = ? WHERE id = ?", (new[row['based_on']], new[row['id']]))
        conn.execute("UPDATE ledger_inbox SET discarded_at = ?, sent_to = ? WHERE id = ? OR merged_into = ?", (_now(), to['id'], item_id, item_id))
        cards.sync_user(conn, user['id'])
        cards.sync_user(conn, to['id'])
        sent = conn.execute("SELECT * FROM ledger_inbox WHERE id = ?", (new[row['id']],)).fetchone()
    _inbox_done(user['id'], ids)
    try:
        import ledger_push
        ledger_push.inbox_sent(user['name'], to['id'], dict(sent))
    except Exception:
        pass
    return to['name']


def _own_notice(conn, user, notice_id):
    """대기 중인 내 알림 (대표든 묶인 것이든)"""
    row = conn.execute("SELECT * FROM ledger_inbox WHERE id = ?", (notice_id,)).fetchone()
    if not row or row['user_id'] != user['id'] or row['discarded_at'] is not None:
        raise LedgerError('없는 알림이에요.')
    return row


def split_notice(user, notice_id):
    """묶인 알림을 따로 나눔: 대기함에 자기 내용의 줄로. 대표 내용이 이 알림 것이었으면 대표 알림은 자기 내용으로 돌아감.
    대표 알림 자신을 나누면 (먼저 온 페이 알림 등) 대표 내용으로 쓰던 알림(없으면 다음으로 받은 알림)이 그 줄을 이어받음
    (고른 분류·고친 내용 그대로). 나뉜 대표 알림은 자기 내용·규칙의 분류로. 나뉜 줄은 나눈 알림 ID 그대로"""
    with _db() as conn, conn:
        row = _own_notice(conn, user, notice_id)
        if row['merged_into'] is None:
            kids = conn.execute("SELECT * FROM ledger_inbox WHERE merged_into = ? ORDER BY created_at, id", (notice_id,)).fetchall()
            if not kids:
                raise LedgerError('묶인 알림이 아니에요.')
            heir = next((k for k in kids if k['id'] == row['based_on']), kids[0])
            conn.execute("""UPDATE ledger_inbox SET merged_into = NULL, based_on = NULL, amount = ?, merchant = ?, card = ?, used_on = ?,
                            used_time = ?, category_id = ? WHERE id = ?""",
                         (row['amount'], row['merchant'], row['card'], row['used_on'], row['used_time'], row['category_id'], heir['id']))
            conn.execute("UPDATE ledger_inbox SET merged_into = ? WHERE merged_into = ?", (heir['id'], notice_id))
            if row['based_on'] is None or row['based_on'] != heir['id']:
                # 이어받은 줄의 내용이 나뉜 대표 알림 것이었으면 이어받은 알림 자기 내용으로
                if row['based_on'] is None:
                    _apply_content(conn, conn.execute("SELECT * FROM ledger_inbox WHERE id = ?", (heir['id'],)).fetchone(),
                                   _own_content(heir), None, keep_edits=False)
                else:
                    conn.execute("UPDATE ledger_inbox SET based_on = ? WHERE id = ?", (row['based_on'], heir['id']))
            own = _own_content(row)
            own['merchant'], auto_cat = _auto(conn, own['merchant'])
            conn.execute("""UPDATE ledger_inbox SET based_on = NULL, merchant = ?, card = ?, used_on = ?, used_time = ?, category_id = ?
                            WHERE id = ?""", (own['merchant'], own['card'], own['used_on'], own['time'],
                                              None if row['is_cancel'] else (auto_cat or _rule_category(conn, own['merchant'])), notice_id))
            return
        head = conn.execute("SELECT * FROM ledger_inbox WHERE id = ?", (row['merged_into'],)).fetchone()
        conn.execute("UPDATE ledger_inbox SET merged_into = NULL, based_on = NULL WHERE id = ?", (notice_id,))
        if head and head['based_on'] == notice_id:
            _apply_content(conn, head, _own_content(head), None, keep_edits=False)


def merge_notice(user, notice_id, into_id, base=False):
    """따로 나눈 알림을 다시 묶음 ('따로 나누기'의 되돌리기). base면 대표 내용도 이 알림 것으로"""
    with _db() as conn, conn:
        row = _own_notice(conn, user, notice_id)
        head = _own_notice(conn, user, into_id)
        if notice_id == into_id or row['merged_into'] is not None or head['merged_into'] is not None                 or row['amount'] != head['amount'] or row['is_cancel'] != head['is_cancel']                 or conn.execute("SELECT 1 FROM ledger_inbox WHERE merged_into = ?", (notice_id,)).fetchone():
            raise LedgerError('묶을 수 없는 알림이에요.')
        conn.execute("UPDATE ledger_inbox SET merged_into = ?, based_on = NULL WHERE id = ?", (into_id, notice_id))
        if base:
            _apply_content(conn, head, {'merchant': row['merchant'], 'card': row['card'], 'used_on': row['used_on'],
                                        'time': row['used_time']}, notice_id, keep_edits=False)


def use_notice(user, item_id, notice_id):
    """'이 내용으로': 묶인 결제 item_id의 가게·카드·날짜·시각을 받은 알림 notice_id(대표 알림 자기 것도 됨)의 내용으로"""
    with _db() as conn, conn:
        head = _own_item(conn, user, item_id)
        if notice_id == item_id:
            _apply_content(conn, head, _own_content(head), None, keep_edits=False)
            return
        row = _own_notice(conn, user, notice_id)
        if row['merged_into'] != item_id:
            raise LedgerError('이 결제에 묶인 알림이 아니에요.')
        _apply_content(conn, head, {'merchant': row['merchant'], 'card': row['card'], 'used_on': row['used_on'],
                                    'time': row['used_time']}, notice_id, keep_edits=False)



def _sync_cards_after(fn):
    """나누기·묶기·내용 고르기 뒤에 카드 결제도 맞춤 (cards.sync_user)"""
    def run(user, *args, **kwargs):
        result = fn(user, *args, **kwargs)
        with _db() as conn, conn:
            cards.sync_user(conn, user['id'])
        return result
    run.__doc__ = fn.__doc__
    return run


split_notice = _sync_cards_after(split_notice)
merge_notice = _sync_cards_after(merge_notice)
use_notice = _sync_cards_after(use_notice)


def discarded(user):
    """내가 버린 알림 (최근 버린 순, 최근 DISCARD_KEEP_DAYS일). 그보다 오래된 것은 이때 지움"""
    with _db() as conn, conn:
        conn.execute("DELETE FROM ledger_inbox WHERE discarded_at IS NOT NULL AND discarded_at < datetime(?, ?)",
                     (_now(), f'-{DISCARD_KEEP_DAYS} days'))
        names = _user_names(conn)
        rows = conn.execute("""SELECT id, raw, amount, merchant, card, used_on, used_time, is_cancel, discarded_at, sent_to, taken_by FROM ledger_inbox
                               WHERE user_id = ? AND discarded_at IS NOT NULL AND merged_into IS NULL
                               ORDER BY discarded_at DESC, id DESC LIMIT 100""",
                            (user['id'],)).fetchall()
    # raw: 받은 알림 글 (앱의 '이런 알림 안 받기'에서 낱말을 고를 때, 300자까지)
    return [{**{k: r[k] for k in ('id', 'amount', 'merchant', 'card', 'used_on', 'used_time', 'discarded_at')},
             'cancel': bool(r['is_cancel']), 'raw': (r['raw'] or '')[:300],
             'sent_to': names.get(r['sent_to'], '알 수 없음') if r['sent_to'] is not None else None,
             'taken_by': names.get(r['taken_by'], '알 수 없음') if r['taken_by'] is not None else None}
            for r in rows]


def add_rule(pattern, category_id):
    """가게 이름 규칙. 넣으면 대기함에서 아직 분류가 없는 결제에도 바로 적용"""
    from ledger_parse import rule_key
    pattern = ' '.join(str(pattern or '').split())[:RULE_PATTERN_MAX]
    if len(rule_key(pattern)) < 2:
        raise LedgerError('가게 이름에 든 글자를 두 글자 이상 넣어 주세요.')
    with _db() as conn, conn:
        if type(category_id) is not int or not conn.execute("SELECT 1 FROM ledger_categories WHERE id = ?", (category_id,)).fetchone():
            raise LedgerError('분류를 골라 주세요.')
        same = [r['id'] for r in conn.execute("SELECT id, pattern FROM ledger_rules") if rule_key(r['pattern']) == rule_key(pattern)]
        if same:
            conn.execute("UPDATE ledger_rules SET category_id = ? WHERE id = ?", (category_id, same[0]))
        else:
            conn.execute("INSERT INTO ledger_rules(pattern, category_id, created_at) VALUES(?, ?, ?)", (pattern, category_id, _now()))
        for r in conn.execute("SELECT id, merchant FROM ledger_inbox WHERE category_id IS NULL AND is_cancel = 0").fetchall():
            found = _rule_category(conn, r['merchant'])
            if found:
                conn.execute("UPDATE ledger_inbox SET category_id = ? WHERE id = ?", (found, r['id']))


def delete_rule(rule_id):
    with _db() as conn, conn:
        if not conn.execute("DELETE FROM ledger_rules WHERE id = ?", (rule_id,)).rowcount:
            raise LedgerError('없는 규칙이에요.')


# ==========================================
# 엑셀로 내보내기: 화면이 지금 보는 기간·사람·모두/지출/수입 그대로
# ==========================================
_exports = {}
_exports_lock = threading.Lock()


def create_export(start, end, who=0, kind='all'):
    """받기 주소에 쓸 열쇠. 기간이 맞지 않으면 LedgerError"""
    rng = _date_range(start, end)
    if not rng:
        raise LedgerError(f'기간을 다시 골라 주세요 (최대 {RANGE_MAX_DAYS // 366}년)')
    who = who if type(who) is int and who > 0 else 0
    kind = kind if kind in KINDS else 'all'
    token = secrets.token_urlsafe(18)
    now = datetime.now().timestamp()
    with _exports_lock:
        for k in [k for k, v in _exports.items() if v['until'] < now]:
            del _exports[k]
        _exports[token] = {'until': now + EXPORT_TTL, 'from': rng[0], 'to': rng[1], 'who': who, 'kind': kind}
    return token


def export_file(token):
    """열쇠가 맞으면 (파일 이름, .xlsx 내용), 없거나 지났으면 None (EXPORT_TTL 동안은 여러 번 받아도 됨)"""
    with _exports_lock:
        job = _exports.get(str(token or ''))
    if not job or job['until'] < datetime.now().timestamp():
        return None
    return export_xlsx(job['from'], job['to'], job['who'], job['kind'])


def export_xlsx(start, end, who=0, kind='all'):
    """시트 '내역'(날짜 최근 것부터: 날짜·구분·분류·금액·메모·쓴 사람·반복·할부, 아래에 지출·수입 합계와 남음)과
    (할부는 나눠 보기와 상관없이 결제한 날에 전체 금액, 할부 칸에 'N개월')
    '분류별'(지출·수입마다 분류·건수·합계·비율, 큰 것부터). 금액은 숫자 칸"""
    import xlsx_lite
    from xlsx_lite import Cell
    with _db() as conn:
        where, args = ['e.used_on >= ?', 'e.used_on <= ?'], [start, end]
        if who:
            where.append('e.user_id = ?')
            args.append(who)
        if kind != 'all':
            where.append('c.kind = ?')
            args.append(kind)
        rows = conn.execute(f"""SELECT e.used_on, c.kind, c.name AS category, e.amount, e.memo, COALESCE(u.name, '') AS who,
                                       e.recurring_id, e.installments
                                FROM ledger_entries e JOIN ledger_categories c ON c.id = e.category_id
                                LEFT JOIN ledger_users u ON u.id = e.user_id
                                WHERE {' AND '.join(where)} ORDER BY e.used_on DESC, e.id DESC""", args).fetchall()
        who_name = (conn.execute("SELECT name FROM ledger_users WHERE id = ?", (who,)).fetchone() or [''])[0] if who else ''
    label = {'expense': '지출', 'income': '수입'}
    lines = [['날짜', '구분', '분류', '금액', '메모', '쓴 사람', '반복', '할부']]
    sums = {'expense': 0, 'income': 0}
    by_cat = {}
    for r in rows:
        k = r['kind'] if r['kind'] in KINDS else 'expense'
        sums[k] += r['amount']
        c = by_cat.setdefault((k, r['category']), [0, 0])
        c[0] += 1
        c[1] += r['amount']
        lines.append([date.fromisoformat(r['used_on']), label[k], r['category'], Cell(r['amount'], 'money'),
                      r['memo'], r['who'], '매달' if r['recurring_id'] else None,
                      f"{r['installments']}개월" if r['installments'] > 1 else None])
    lines.append([])
    kinds = [kind] if kind != 'all' else list(KINDS)
    for k in kinds:
        lines.append([None, None, Cell(f'{label[k]} 합계', 'bold'), Cell(sums[k], 'money_bold')])
    if kind == 'all':
        lines.append([None, None, Cell('남음 (수입 − 지출)', 'bold'), Cell(sums['income'] - sums['expense'], 'money_bold')])
    lines.append([None, None, '기간', f'{start} ~ {end}'])
    if who_name:
        lines.append([None, None, '사람', who_name])
    cats = [['구분', '분류', '건수', '합계', '비율']]
    for k in kinds:
        items = sorted(((name, n, total) for (kk, name), (n, total) in by_cat.items() if kk == k), key=lambda x: -x[2])
        for name, n, total in items:
            cats.append([label[k], name, n, Cell(total, 'money'), Cell(round(total / sums[k], 4) if sums[k] else 0, 'pct')])
    data = xlsx_lite.build([('내역', [12, 7, 12, 13, 30, 10, 7, 7], lines), ('분류별', [7, 14, 7, 13, 8], cats)])
    tail = ''.join(f'_{x}' for x in (who_name, label.get(kind, '')) if x)
    name = f'가계부_{start}' + (f'_{end}' if end != start else '') + f'{tail}.xlsx'
    return re.sub(r'[\/:*?"<>|]', '', name), data


import ledger_parse as _ledger_parse     # 알림 읽는 법: 사용자 형식은 DB에서 (ledger_parse.parse가 먼저 씀)
_ledger_parse.set_rules_source(_load_parse_rules)
_ledger_parse.set_settings_source(_load_parse_settings)
