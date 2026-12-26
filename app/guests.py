"""게임을 외부인에게 공유하기: 손님 주소(/play/게임/비밀글자, 게임 전부는 /play/all/비밀글자)와 손님의 기록.
주소를 받은 사람은 로그인 없이 그 게임만 해요. 다른 화면과 가족의 기록에는 닿지 못해요

- 손님 주소: 게임마다 하나와 게임 전부의 것 하나 (board.db의 game_links). 관리자가 끄거나 새 주소로 바꾸면 예전 주소로 들어온 사람도 바로 막힘
- 전체 주소는 게임 목록을 열고, 거기서 켜 둔 게임을 모두 함. 따로 꺼 둔 게임은 목록에서 빠짐. 새로 생긴 게임은 저절로 들어감
- 손님인지는 쿠키 guest_게임이름 = 비밀글자.손님열쇠 로 봄 (전체 주소로 와도 게임마다 하나씩이라, 게임 하나짜리 주소로 하던 기록이 이어짐). 열쇠는 sha256만 저장
- 손님의 기록은 가족의 것과 다른 파일(guests.db)에 둠. 게임의 셈은 games.py·kkachi.py 등을 그대로 쓰고,
  그동안만 storage._db()가 이 파일을 엶 (storage.borrow_db). 표의 모양은 board.db의 게임 표를 따라감
- 게임을 볼 수 있는 사람(user_features·user_games)을 그 손님 하나로 해 두어, 순위·유령 차·온 가족의 성에는 자기 것만 보임
- 손님 화면에서 바로 회원가입·로그인을 함 (game-join.js). 하던 기기에서 로그인하면 손님의 기록을 그 계정으로 옮김 (move)"""
import hashlib
import os
import re
import secrets
import sqlite3
import threading
import time
from contextlib import closing
from datetime import datetime, timedelta

import storage
from config import OUTPUT_DIR, log_msg
from storage import _db, _now

# 이름과, 대화방에 주소를 붙였을 때 그림 아래에 보이는 말
GAMES = {
    'sudoku': ('스도쿠', '4×4, 6×6, 9×9 숫자 퍼즐. 쉬움부터 전문가까지 있어요'),
    'seogo': ('서고의 밤', '책벌레 떼에게서 새벽까지 10분 버티기'),
    'kkachi': ('까치네 과일청', '같은 과일끼리 합쳐 수박까지 키우기'),
    'bagknight': ('배낭 기사', '가방을 꾸려 던전을 깨고 붉은 용 물리치기'),
    'submarine': ('심해 잠수정', '산소가 떨어지기 전에 보물을 건져 더 깊은 바다로 가는 3D 게임'),
    'minicar': ('거실 그랑프리', '장난감 자동차로 집 안을 세 바퀴 도는 3D 경주'),
    'skyisle': ('구름섬 날씨지기', '날씨 친구들을 키워 하늘섬의 무지개 샘 지키기'),
    'hole': ('꿀꺽 구멍', '구멍을 움직여 딸기부터 집까지 통째로 삼키는 3D 게임'),
    'blackbell': ('검은 종', '무너진 대성당 아래로 내려가 괴물을 베고 장비를 모으는 3D 던전 게임'),
}
ALL = 'all'                           # 게임 전부의 주소
NAMES = {ALL: '모든 게임', **{g: name for g, (name, _) in GAMES.items()}}      # 손님 주소가 있는 것들
LETTERS = 'abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789'      # 헷갈리는 l·o·I·O·0·1은 뺌
KEY_LEN = 12
KEEP_DAYS = 180                       # 이만큼 오지 않은 손님의 기록은 지움 (쿠키도 이만큼)
FIRST_ID = 1_000_000_000              # 손님 번호는 여기부터 (같은 기기에 남은 가족의 번호와 겹치지 않게)
MAX_GUESTS = 5000
MAX_BYTES = 200 * 1024 * 1024         # guests.db가 이보다 커지면 더 받지 않음
NEW_PER_IP, NEW_WINDOW = 40, 3600     # 한 곳에서 새 손님
POSTS_PER_IP, POST_WINDOW = 600, 600  # 한 곳에서 보내는 저장 (하는 동안 15초에 한 번쯤)
GUEST_DB_FILE = os.path.join(OUTPUT_DIR, 'guests.db')


class Busy(Exception):
    """지금은 손님의 기록을 받을 수 없음 (화면은 이 기기에만 두고 게임을 계속함)"""


# ==========================================
# 손님 주소
# ==========================================
def _new_key():
    return ''.join(secrets.choice(LETTERS) for _ in range(KEY_LEN))


def links():
    """{게임이나 ALL: {'key', 'on', 'made_at'}}. 아직 없는 주소는 만들어서"""
    with _db() as conn:
        rows = {r['game']: r for r in conn.execute("SELECT * FROM game_links")}
        if any(g not in rows for g in NAMES):
            with conn:
                conn.executemany("INSERT OR IGNORE INTO game_links(game, key, made_at) VALUES(?, ?, ?)",
                                 [(g, _new_key(), _now()) for g in NAMES if g not in rows])
            rows = {r['game']: r for r in conn.execute("SELECT * FROM game_links")}
    return {g: {'key': rows[g]['key'], 'on': bool(rows[g]['is_on']), 'made_at': rows[g]['made_at']} for g in NAMES}


def set_on(game, on):
    links()
    with _db() as conn, conn:
        conn.execute("UPDATE game_links SET is_on = ? WHERE game = ?", (int(bool(on)), game))


def renew(game):
    """새 주소로 바꿈 (예전 주소는 바로 막힘). 꺼 두었으면 켬"""
    links()
    with _db() as conn, conn:
        conn.execute("UPDATE game_links SET key = ?, is_on = 1, made_at = ? WHERE game = ?", (_new_key(), _now(), game))


def key_ok(game, key):
    """그 게임을 지금 할 수 있는 비밀글자인지: 그 게임의 것이나 전체 주소의 것. 꺼 둔 게임은 전체 주소로도 못 함"""
    with _db() as conn:
        on = {r['game']: r['key'] for r in conn.execute("SELECT game, key FROM game_links WHERE game IN (?, ?) AND is_on = 1", (game, ALL))}
    return game in on and isinstance(key, str) and any(secrets.compare_digest(k.encode(), key.encode()) for k in on.values())


def open_games(key):
    """전체 주소의 비밀글자로 할 수 있는 게임들. 꺼 두었거나 예전 주소면 빈 목록"""
    now = links()
    return [g for g in GAMES if now[g]['on']] if key_ok(ALL, key) else []


# ==========================================
# 손님의 기록 (guests.db)
# ==========================================
_lock = threading.Lock()
_ready = False


def _connect():
    conn = sqlite3.connect(GUEST_DB_FILE, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 30000")
    return conn


def _prepare():
    """표 만들기: 손님 표와, board.db에 있는 것과 같은 모양의 게임 표 (나중에 늘어난 칸도 따라 더함)"""
    global _ready
    if _ready:
        return
    with _lock:
        if _ready:
            return
        with _db() as main:
            made = [r for r in main.execute("SELECT type, name, tbl_name, sql FROM sqlite_master WHERE type IN ('table', 'index') AND sql IS NOT NULL ORDER BY type DESC")
                    if r['tbl_name'].split('_')[0] in GAMES]      # 표 먼저, 색인은 나중에
            columns = {r['name']: main.execute(f"PRAGMA table_info({r['name']})").fetchall() for r in made if r['type'] == 'table'}
        with closing(_connect()) as conn:
            conn.execute("PRAGMA journal_mode = WAL")
            with conn:
                conn.execute("""CREATE TABLE IF NOT EXISTS ledger_users (
                    id INTEGER PRIMARY KEY, name TEXT NOT NULL DEFAULT '나', is_admin INTEGER NOT NULL DEFAULT 0, is_manager INTEGER NOT NULL DEFAULT 0,
                    game TEXT NOT NULL, token_hash TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL, seen_at TEXT NOT NULL)""")
                have = {r['name'] for r in conn.execute("SELECT name FROM sqlite_master")}
                for r in made:
                    if r['name'] not in have:
                        conn.execute(r['sql'])
                    elif r['type'] == 'table':
                        old = {c['name'] for c in conn.execute(f"PRAGMA table_info({r['name']})")}
                        for c in columns[r['name']]:
                            if c['name'] not in old:
                                conn.execute(f"ALTER TABLE {r['name']} ADD COLUMN {c['name']} {c['type']}"
                                             + (' NOT NULL' if c['notnull'] else '') + (f" DEFAULT {c['dflt_value']}" if c['dflt_value'] is not None else ''))
        _ready = True


def _hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def new_token():
    return secrets.token_urlsafe(24)


def token_ok(token):
    return isinstance(token, str) and bool(re.fullmatch(r'[A-Za-z0-9_-]{20,60}', token))


def find(game, token):
    """그 손님의 번호. 아직 남긴 기록이 없으면 0"""
    _prepare()
    with closing(_connect()) as conn:
        row = conn.execute("SELECT id FROM ledger_users WHERE token_hash = ? AND game = ?", (_hash(token), game)).fetchone()
    return row['id'] if row else 0


_seen = {}      # {(무엇, IP): [시각, …]} 한 곳에서 너무 많이 보내는 것을 막음


def _take(what, ip, most, window):
    now = time.time()
    with _lock:
        if len(_seen) > 2000:
            for key in [k for k, times in _seen.items() if times[-1] + 3600 < now]:
                del _seen[key]
        times = [t for t in _seen.get((what, ip), []) if t + window > now]
        if len(times) >= most:
            raise Busy
        _seen[(what, ip)] = times + [now]


def enter(game, token, ip):
    """기록을 남기러 온 손님의 번호. 처음이면 새로 만듦. 더 받을 수 없으면 Busy"""
    _take('post', ip, POSTS_PER_IP, POST_WINDOW)
    guest = find(game, token)
    if os.path.getsize(GUEST_DB_FILE) > MAX_BYTES:
        raise Busy
    with closing(_connect()) as conn, conn:
        if guest:
            conn.execute("UPDATE ledger_users SET seen_at = ? WHERE id = ?", (_now(), guest))
            return guest
        _take('new', ip, NEW_PER_IP, NEW_WINDOW)
        conn.execute("DELETE FROM ledger_users WHERE seen_at < ?", ((datetime.now() - timedelta(days=KEEP_DAYS)).strftime('%Y-%m-%d %H:%M:%S'),))
        if conn.execute("SELECT COUNT(*) FROM ledger_users").fetchone()[0] >= MAX_GUESTS:
            raise Busy
        guest = conn.execute(f"SELECT COALESCE(MAX(id), {FIRST_ID}) + 1 FROM ledger_users").fetchone()[0]
        # 같은 손님의 첫 저장 둘이 함께 오면 먼저 온 것만 만듦
        conn.execute("INSERT OR IGNORE INTO ledger_users(id, game, token_hash, created_at, seen_at) VALUES(?, ?, ?, ?, ?)", (guest, game, _hash(token), _now(), _now()))
        guest = conn.execute("SELECT id FROM ledger_users WHERE token_hash = ?", (_hash(token),)).fetchone()['id']
    log_msg(f"[게임] 새 손님: {GAMES[game][0]}")
    return guest


def records(guest):
    """with 안에서는 게임 코드(games.py 등)의 _db()가 이 손님의 기록을 엶"""
    def opener():
        conn = _connect()
        conn.execute("CREATE TEMP TABLE user_features (user_id INTEGER, feature TEXT)")      # 게임을 볼 수 있는 사람은 이 손님뿐
        conn.execute("INSERT INTO user_features VALUES(?, 'games')", (guest,))
        conn.execute("CREATE TEMP TABLE user_games (user_id INTEGER, game TEXT)")      # 비어 있으면 모든 게임 (accounts.has_game_sql)
        conn.commit()
        return conn
    _prepare()
    return storage.borrow_db(opener)


def move(game, token, user):
    """손님의 기록을 회원(user) 계정으로 옮기고 그 손님을 지움. 옮긴 손님의 번호를, 옮길 것이 없거나 회원에게 이미 그 게임의 기록이 있으면 0을 돌려줌"""
    guest = find(game, token)
    if not guest:
        return 0
    with _db() as main, closing(_connect()) as conn:
        tables = {}      # {표: 옮길 칸}. 줄 번호(id)는 새로 매겨짐
        for name in [r['name'] for r in main.execute("SELECT name FROM sqlite_master WHERE type = 'table'") if r['name'].split('_')[0] == game]:
            columns = [r['name'] for r in main.execute(f"PRAGMA table_info({name})")]
            if 'user_id' in columns:
                tables[name] = [c for c in columns if c not in ('id', 'user_id')]
        rows = {t: [tuple(r) for r in conn.execute(f"SELECT {', '.join(cols)} FROM {t} WHERE user_id = ? ORDER BY rowid", (guest,))] for t, cols in tables.items()}
        if not any(rows.values()):
            return 0
        with main:
            if any(main.execute(f"SELECT 1 FROM {t} WHERE user_id = ? LIMIT 1", (user,)).fetchone() for t in tables):
                return 0
            for t, cols in tables.items():
                main.executemany(f"INSERT INTO {t}(user_id, {', '.join(cols)}) VALUES(?{', ?' * len(cols)})", [(user, *r) for r in rows[t]])
        with conn:      # 계정에 다 들어간 뒤에 지움. 그 사이에 끊겨도 기록이 사라지지 않고, 다시 로그인해도 두 번 옮기지 않음
            conn.execute("DELETE FROM ledger_users WHERE id = ?", (guest,))
    return guest


def counts():
    """{게임: {'guests': 기록을 남긴 손님 수, 'last': 마지막으로 온 때}} 관리자 화면에"""
    _prepare()
    with closing(_connect()) as conn:
        rows = {r['game']: r for r in conn.execute("SELECT game, COUNT(*) AS guests, MAX(seen_at) AS last FROM ledger_users GROUP BY game")}
    return {g: {'guests': rows[g]['guests'] if g in rows else 0, 'last': rows[g]['last'] if g in rows else None} for g in GAMES}


# ==========================================
# 손님이 보는 화면
# ==========================================
NOTE = '손님으로 하는 중'


def page(game, html, base, path, home='', join=True):
    """게임 화면을 손님에게 맞춤: 메뉴와 목록으로 가는 링크를 빼고, 대화방에 붙였을 때 보일 그림과 말을 넣음.
    전체 주소로 왔으면 home(손님의 게임 목록)으로 돌아가는 링크는 남김. join: 회원가입·로그인을 둘지 (이미 로그인한 회원이면 뺌)"""
    name, about = GAMES[game]
    if home:
        html = html.replace('href="/games/"', f'href="{home}"')
    else:
        html = re.sub(r'\s*<a class="back-link".*?</a>', '', html, flags=re.S)
        html = re.sub(r'<a class="(to-list|app-back-btn)"[^>]*>.*?</a>', rf'<span class="\1">{NOTE}</span>', html)
    html = re.sub(r'>(?:가족 )?순위</button>', '>내 기록</button>', html)
    return _for_guest(html, name, name, about, base, path, game, home, join)


def only_games(html, games):
    """게임 목록에서 할 수 있는 게임의 카드만 남김 (관리자가 게임을 골라 준 회원). 하나도 없으면 안내"""
    for g in GAMES:
        if g not in games:
            html = re.sub(rf'\s*<a class="game" href="/games/{g}/".*?</a>', '', html, flags=re.S)
    # 모든 게임을 할 수 없으니 '전체 공유'도 뺌
    html = re.sub(r'<button [^>]*id="share-all".*?</button>', '', html, flags=re.S).replace('<header class="site-top"', '<header class="site-top" data-no-share', 1)
    return html if games else html.replace('</main>', '    <p class="games-none">아직 할 수 있는 게임이 없어요. 관리자가 게임을 켜 주면 여기에 보여요.</p>\n    </main>', 1)


def list_page(html, base, home, games, join=True):
    """전체 주소로 온 손님의 게임 목록: 할 수 있는 게임만, 카드는 손님 화면으로 (순서 바꾸기와 공유는 game-share.css가 숨김)"""
    for g, (_, about) in GAMES.items():
        card = re.compile(rf'\s*<a class="game" href="/games/{g}/".*?</a>', re.S)
        html = card.sub(lambda m: re.sub(r'(<span class="game-desc">).*?(</span>)', rf'\g<1>{about}\2', m[0]).replace(f'/games/{g}/', f'{home}{g}/') if g in games else '', html)
    return _for_guest(html, '게임', '게임 모음', '로그인 없이 바로 하는 게임들. 퍼즐부터 3D 모험까지 골라서 해 보세요', base, home, 'games', home, join)


JOIN = '<link rel="stylesheet" href="/game-join.css">', '<script src="/game-join.js" defer></script>'


def _for_guest(html, heading, title, about, base, path, art, home, join):
    if join:
        share = '<script src="/game-share.js" defer></script>'      # 이 바로 뒤, 게임의 스크립트보다 먼저
        html = html.replace(share, f'{JOIN[0]}\n    {share}\n    {JOIN[1]}', 1)
    html = html.replace('<html lang="ko">', '<html lang="ko" class="guest"' + (f' data-home="{home}"' if home else '') + '>', 1)
    html = html.replace('<header class="site-top"', '<header class="site-top" data-no-share', 1)
    html = re.sub(r'\s*<nav class="site-nav"[^>]*></nav>', '', html)
    html = re.sub(r'\s*<link rel="manifest"[^>]*>', '', html)
    html = re.sub(rf'(<(h1|p)>{heading}</\2>)', rf'\1<span class="guest-tag">{NOTE}</span>', html, count=1)
    meta = ''.join(f'\n    <meta property="og:{k}" content="{v}">' for k, v in (
        ('type', 'website'), ('title', title), ('description', about), ('url', base + path), ('image', f'{base}/{art}/share.jpg?v=1'),
        ('image:width', '1200'), ('image:height', '630'), ('locale', 'ko_KR')))
    return html.replace('</title>', f'</title>\n    <meta name="robots" content="noindex">\n    <meta name="description" content="{about}">{meta}', 1)


CLOSED_PAGE = """<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex">
<title>닫힌 게임 주소</title>
<style>body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;font-family:system-ui,-apple-system,'Apple SD Gothic Neo','Malgun Gothic',sans-serif;background:#f7f6f2;color:#111}
.box{background:#fff;border:2.5px solid #111;border-radius:18px;box-shadow:4px 4px 0 #111;padding:26px 24px;margin:16px;max-width:340px;text-align:center;word-break:keep-all}
h1{font-size:19px;margin:0 0 8px}p{margin:0;color:#525a66;line-height:1.55}
@media (prefers-color-scheme:dark){body{background:#0f1115;color:#e8eaed}.box{background:#181b21;border-color:#e8eaed;box-shadow:none}p{color:#9ba3b0}}</style></head>
<body><div class="box"><h1>이 게임 주소는 닫혔어요</h1><p>주소를 보내 준 사람에게 새 주소를 받아 주세요.</p></div></body></html>
"""
