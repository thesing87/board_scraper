import os
import re
import sys
import json
import time
import html
import sqlite3
import threading
from contextlib import closing, contextmanager
try:
    import fcntl
except ImportError:  # Windows(개발용)는 수집기·웹서버를 한 프로세스로만 돌리므로 프로세스 간 잠금이 필요 없음
    fcntl = None
from datetime import datetime, timedelta
from config import (
    log_msg,
    OWNER_LOGIN_ID,
    short_err,
    DB_FILE,
    BACKUP_DIR,
    KEYWORDS_FILE,
    BOARD_CONFIG_FILE,
    JSON_BACKUP_FILE,
    BOARD_MAP
)
from sites import board_site, is_post_id, SITE_NAMES, SITE_SHORT, MULTI_SITE

SCHEMA_VERSION = 1

# 연결 하나의 SQLite 페이지 캐시 크기(KiB). 연결은 조회마다 새로 열고 닫으므로 오래 붙잡지 않음
CACHE_KIB = 16 * 1024
_init_lock = threading.Lock()
_initialized = False
# 다른 연결이 쓰는 중일 때 기다리는 초. 넘기면 'database is locked' 오류.
# 수집기는 화면 앞에서 기다리는 사람이 없으므로 더 오래 (NAS 디스크가 50초 멈춘 적이 있음)
BUSY_SECONDS = 30
COLLECTOR_BUSY_SECONDS = 120
_busy_seconds = BUSY_SECONDS
_synchronous = 'FULL'
_kept = None
SLOW_WRITE_SECONDS = 5    # 쓰기가 이보다 오래 걸리면 어디서 그랬는지 로그에 남김

# ==========================================
# SQLite 연결 및 스키마
# ==========================================
class _Connection(sqlite3.Connection):
    """오래 걸린 쓰기(with conn 한 번)를 부른 곳과 함께 로그에 남기는 연결. 쓰기는 한 번에 하나뿐이라 누가 오래 붙잡으면
    다른 저장이 'database is locked'로 실패하는데, 로그에는 실패한 쪽만 남아 붙잡은 쪽을 알 수 없었음"""
    _write_began = 0.0

    def _run(self, run, args):
        if self.in_transaction:
            return run(*args)
        began = time.time()
        result = run(*args)
        if self.in_transaction:
            self._write_began = began
        return result

    def execute(self, *args):
        return self._run(super().execute, args)

    def executemany(self, *args):
        return self._run(super().executemany, args)

    def __exit__(self, *exc):
        began = self._write_began if self.in_transaction else 0.0
        self._write_began = 0.0
        try:
            return super().__exit__(*exc)
        finally:
            took = time.time() - began
            if began and took >= SLOW_WRITE_SECONDS:
                code = sys._getframe(1).f_code
                log_msg(f"[DB] 쓰기가 오래 걸림: {os.path.basename(code.co_filename)} {code.co_name} {took:.0f}초 "
                        f"({datetime.fromtimestamp(began):%H:%M:%S}부터, 앞선 쓰기를 기다린 시간 포함)")

def _connect():
    """스레드마다 독립된 연결을 쓰도록 호출 시점마다 새 연결을 생성"""
    conn = sqlite3.connect(DB_FILE, timeout=_busy_seconds, factory=_Connection)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute(f"PRAGMA busy_timeout = {_busy_seconds * 1000}")
    conn.execute(f"PRAGMA synchronous = {_synchronous}")
    # 연결마다의 페이지 캐시(기본 2MB)가 글 표의 작은 칸 페이지보다 작으면 한 조회 안에서도 같은 페이지를 거듭 읽음
    conn.execute(f"PRAGMA cache_size = -{CACHE_KIB}")
    return conn

# 글 표의 칸 (새 DB의 표와 예전 DB를 옮길 때 같은 정의). 글 수 세기·목록 고르기에 쓰는 작은 칸만 두고,
# 본문·댓글 JSON과 검색 텍스트는 post_bodies에 따로 둠: 한 표에 함께 두면 작은 칸만 읽는 조회도 글마다 본문이 든
# 페이지를 디스크에서 읽어, 메모리에서 밀려난 뒤 첫 화면이 수십 초 걸렸음 (상태 조회 한 번에 DB 크기의 10배를 읽음)
POSTS_COLUMNS = """
            id             TEXT PRIMARY KEY,
            title          TEXT NOT NULL DEFAULT '',
            author         TEXT NOT NULL DEFAULT '',
            date           TEXT NOT NULL DEFAULT '',
            views          TEXT NOT NULL DEFAULT '0',
            votes          TEXT NOT NULL DEFAULT '0',
            comment_count  TEXT NOT NULL DEFAULT '0',
            link           TEXT NOT NULL DEFAULT '',
            list_comment_count INTEGER,
            all_comment_pages INTEGER NOT NULL DEFAULT 0,
            is_deleted     INTEGER NOT NULL DEFAULT 0,
            has_video      INTEGER NOT NULL DEFAULT 0,   -- 동영상 목록이 있음 ('동영상' 보기)
            has_image      INTEGER NOT NULL DEFAULT 0,   -- 첨부 이미지가 있음 ('이미지' 보기, _has_image)
            image_count    INTEGER NOT NULL DEFAULT 0,   -- 모아보기에 보일 첨부 이미지 수 (post_images)
            video_count    INTEGER NOT NULL DEFAULT 0,   -- 모아보기에 보일 동영상 수 (post_videos)
            last_comment_at TEXT,                        -- 가장 최근에 처음 본 댓글의 시각 ('새 댓글' 보기)
            created_at     TEXT NOT NULL,
            updated_at     TEXT NOT NULL
"""
POST_BODIES_COLUMNS = """
            post_id        TEXT PRIMARY KEY REFERENCES posts(id) ON DELETE CASCADE,
            videos_json    TEXT NOT NULL DEFAULT '[]',
            content_json   TEXT NOT NULL DEFAULT '[]',
            comments_json  TEXT NOT NULL DEFAULT '[]',
            search_text    TEXT                          -- 제목·본문·댓글의 태그를 뺀 텍스트 (대시보드 검색용)
"""

def _create_schema(conn):
    conn.executescript("""
        PRAGMA journal_mode = WAL;

        CREATE TABLE IF NOT EXISTS meta (
            key   TEXT PRIMARY KEY,
            value TEXT
        );

        CREATE TABLE IF NOT EXISTS posts (""" + POSTS_COLUMNS + """        );
        CREATE TABLE IF NOT EXISTS post_bodies (""" + POST_BODIES_COLUMNS + """        );

        -- 대시보드 읽음 기록 (PC·휴대폰 어디서 읽어도 공유). read_at 이후 달린 댓글을 '새 댓글'로 표시
        CREATE TABLE IF NOT EXISTS read_posts (
            post_id        TEXT PRIMARY KEY,
            read_at        TEXT NOT NULL,   -- 마지막으로 읽은 시각 (이후 달린 댓글이 '새 댓글')
            first_read_at  TEXT             -- 처음 읽은 시각 (다시 읽어도 그대로, '안 읽은 글' 보기 기준)
        );

        -- 보관함: 별표를 단 글 (기기 간 공유). 오래된 글 정리에서 빠짐 (키워드·게시판을 지우면 함께 지워짐)
        CREATE TABLE IF NOT EXISTS saved_posts (
            post_id     TEXT PRIMARY KEY REFERENCES posts(id) ON DELETE CASCADE,
            saved_at    TEXT NOT NULL,
            checked_at  TEXT              -- 수집기가 새 댓글을 확인하려고 마지막으로 연 시각
        );

        CREATE TABLE IF NOT EXISTS keywords (
            board    TEXT NOT NULL,
            keyword  TEXT NOT NULL,
            paused   INTEGER NOT NULL DEFAULT 0,   -- 일시정지: 모은 글은 그대로 두고 수집만 멈춤
            PRIMARY KEY (board, keyword)
        );

        -- 키워드와 글의 다대다 연결. rowid 순서가 곧 수집 순서(최신이 가장 큼)
        CREATE TABLE IF NOT EXISTS keyword_posts (
            board       TEXT NOT NULL,
            keyword     TEXT NOT NULL,
            post_id     TEXT NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
            is_new      INTEGER NOT NULL DEFAULT 0,
            matched_at  TEXT NOT NULL,
            UNIQUE (board, keyword, post_id)
        );
        CREATE INDEX IF NOT EXISTS idx_keyword_posts_post ON keyword_posts(post_id);
        CREATE INDEX IF NOT EXISTS idx_keyword_posts_keyword ON keyword_posts(board, keyword);

        -- 사용자가 만든 게시판: 등록한 키워드의 글을 중복 없이 한 피드로.
        -- 게시판은 한 사이트의 키워드만 담고, 이름은 사이트 안에서만 겹치지 않으면 됨 (FM 싼타페·DC 싼타페)
        CREATE TABLE IF NOT EXISTS keyword_groups (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            site        TEXT NOT NULL DEFAULT 'fmkorea',  -- sites.py의 사이트 (fmkorea·dcinside)
            name        TEXT NOT NULL,
            created_at  TEXT NOT NULL,
            alert       INTEGER NOT NULL DEFAULT 1,   -- 새 글 텔레그램 알림
            video_alert INTEGER NOT NULL DEFAULT 1,   -- 동영상 글 알림 (alert가 꺼져 있어도 동영상 글은 알림)
            digest      INTEGER NOT NULL DEFAULT 0,   -- 하루 요약 알림 (매일 DIGEST_HOUR에 전날 인기 글)
            popular_min   INTEGER NOT NULL DEFAULT 0, -- 인기 글 알림: 추천+댓글이 이 수 이상이 되면 한 번 알림 (0이면 끔)
            popular_since TEXT,                       -- 인기 글 알림 기준을 정한 시각 (그 뒤에 수집한 글만 알림)
            UNIQUE (site, name)
        );
        -- 텔레그램에 연결하지 못해 보내지 못한 알림. 수집기가 다음 주기부터 다시 보냄 (notifier.retry_pending_alerts)
        CREATE TABLE IF NOT EXISTS pending_alerts (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            payload     TEXT NOT NULL,              -- sendMessage로 보낼 내용 JSON (chat_id 제외)
            what        TEXT NOT NULL,              -- 로그용 알림 종류 (새 글 알림 등)
            attempts    INTEGER NOT NULL DEFAULT 0, -- 다시 보내 본 횟수
            created_at  TEXT NOT NULL
        );

        -- 사이드바에서 게시판을 묶어 보여 주는 묶음 (사용자가 만들고 이름·순서를 정함). 게시판은 묶음 하나에 들어가거나 묶음 없이 둠
        CREATE TABLE IF NOT EXISTS group_folders (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            name        TEXT NOT NULL UNIQUE,
            position    INTEGER NOT NULL DEFAULT 0,
            created_at  TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS keyword_group_members (
            group_id  INTEGER NOT NULL REFERENCES keyword_groups(id) ON DELETE CASCADE,
            board     TEXT NOT NULL,
            keyword   TEXT NOT NULL,
            PRIMARY KEY (group_id, board, keyword)
        );
        -- 에펨코리아 바로가기: 수집하지 않고 게시판 제목 아래·대시보드에 에펨코리아 검색 링크만 보여 줌
        -- (에펨코리아는 이용약관상 자동 수집을 하지 말아 달라는 운영자 답변). board는 게시판 mid, ''이면 사이트 전체 검색. rowid 순서가 표시 순서
        CREATE TABLE IF NOT EXISTS fm_links (
            group_id     INTEGER NOT NULL REFERENCES keyword_groups(id) ON DELETE CASCADE,
            board        TEXT NOT NULL,
            keyword      TEXT NOT NULL,
            last_opened  TEXT,          -- 마지막으로 링크를 누른 시각 (FM키워드 화면의 '3일 전' 표시, 기기와 상관없이 하나)
            PRIMARY KEY (group_id, board, keyword)
        );
        -- 에펨코리아 바로가기의 새 글 기준 (에펨코리아 화면에 붙는 FM키워드 줄이 보고 있는 검색 결과에서 읽은 글 번호만 저장, 기기끼리 공유).
        -- seen_max보다 번호가 큰 글이 새 글이고, 그중 read_ids(JSON 배열)에 있는 글은 읽은 글. '모두 읽음'을 누르면 seen_max가 그 화면의 가장 큰 번호로
        CREATE TABLE IF NOT EXISTS fm_seen (
            board       TEXT NOT NULL,
            keyword     TEXT NOT NULL,
            seen_max    INTEGER NOT NULL,
            read_ids    TEXT NOT NULL DEFAULT '[]',
            found_ids   TEXT NOT NULL DEFAULT '[]',   -- 검색 결과에서 확인한 새 글 번호 (키워드 줄의 '새 N' = 찾은 새 글 - 읽은 글)
            updated_at  TEXT NOT NULL,
            PRIMARY KEY (board, keyword)
        );
        -- FM키워드 줄이 검색 결과에서 찾은 새 글의 제목 (하루 요약에 제목을 보이려고. FM_FOUND_KEEP_DAYS일 지나면 지움)
        CREATE TABLE IF NOT EXISTS fm_found (
            board     TEXT NOT NULL,
            keyword   TEXT NOT NULL,
            post_no   INTEGER NOT NULL,
            title     TEXT NOT NULL DEFAULT '',
            found_at  TEXT NOT NULL,
            PRIMARY KEY (board, keyword, post_no)
        );
        CREATE INDEX IF NOT EXISTS idx_fm_found_at ON fm_found(found_at);
        -- 에펨코리아 글 화면의 '보관'으로 담은 글 (FM키워드와 상관없이 어느 글이든): 글이 있던 에펨코리아 게시판.
        -- 이 표에 있는 글은 키워드 연결이 없어도 지우지 않음 (보관함에서 빼면 오래된 글 정리 때 지워짐). '에펨 보관함' 보기
        CREATE TABLE IF NOT EXISTS fm_archived (
            post_id      TEXT PRIMARY KEY REFERENCES posts(id) ON DELETE CASCADE,
            mid          TEXT NOT NULL DEFAULT '',   -- 에펨코리아 게시판 mid (예: humor)
            board_name   TEXT NOT NULL DEFAULT '',   -- 글 화면 제목에 적힌 게시판 이름 (예: 유머/움짤/이슈)
            archived_at  TEXT NOT NULL
        );
        -- 키워드별 무시할 표현: 이 표현을 지운 뒤에도 키워드가 남아 있는 글만 모음 (예: '싼하'에 '투싼하')
        CREATE TABLE IF NOT EXISTS keyword_ignores (
            board    TEXT NOT NULL,
            keyword  TEXT NOT NULL,
            phrase   TEXT NOT NULL,   -- 입력한 그대로
            PRIMARY KEY (board, keyword, phrase)
        );

        -- 수집할 게시판(카테고리: 에펨코리아 게시판 또는 디시 갤러리). rowid 순서가 화면 표시 순서
        -- 관리 화면에서 추가하면 pending, 수집기가 다음 주기에 열어 보고 ok(수집) 또는 invalid(수집 안 함)로 바꿈
        CREATE TABLE IF NOT EXISTS categories (
            key         TEXT PRIMARY KEY,           -- 에펨코리아 게시판 mid 또는 'dc:' + 디시 갤러리 id (sites.py)
            name        TEXT NOT NULL DEFAULT '',   -- 비어 있으면 확인할 때 게시판 제목으로 채움
            status      TEXT NOT NULL DEFAULT 'pending',
            message     TEXT NOT NULL DEFAULT '',   -- 확인 실패 사유
            checked_at  TEXT,
            created_at  TEXT NOT NULL
        );

        -- 예전 카테고리별 알림 설정. 게시판별 알림으로 옮길 때 초기값으로만 사용
        CREATE TABLE IF NOT EXISTS board_config (
            board        TEXT PRIMARY KEY,
            alert        INTEGER NOT NULL DEFAULT 1,
            video_alert  INTEGER NOT NULL DEFAULT 1
        );

        -- 검색에는 걸렸지만 키워드가 그대로 들어 있지 않아 거른 글. 재시작 후에도 같은 글을 다시 열지 않도록 기억
        CREATE TABLE IF NOT EXISTS rejected_posts (
            board        TEXT NOT NULL,
            keyword      TEXT NOT NULL,
            post_id      TEXT NOT NULL,
            rejected_at  TEXT NOT NULL,
            PRIMARY KEY (board, keyword, post_id)
        );

        -- 새 글로 수집했지만 알림을 보내지 않은 글 (그 키워드의 게시판이 모두 알림을 꺼 둠 등).
        -- 다른 키워드(다른 게시판)에서 같은 글이 걸렸을 때, 그 게시판이 알림을 원하면 그때 한 번 보내려고 기억
        CREATE TABLE IF NOT EXISTS unalerted_posts (
            post_id      TEXT PRIMARY KEY REFERENCES posts(id) ON DELETE CASCADE,
            collected_at TEXT NOT NULL
        );

        -- 인기 글 알림을 이미 보낸 글 (같은 글을 다시 알리지 않게)
        CREATE TABLE IF NOT EXISTS popular_alerted (
            post_id     TEXT PRIMARY KEY REFERENCES posts(id) ON DELETE CASCADE,
            alerted_at  TEXT NOT NULL
        );

        -- 카드 혜택 한도 페이지에 직접 등록한 혜택 (used_on: 'YYYY-MM-DD', amount: 혜택 받은 금액(원))
        CREATE TABLE IF NOT EXISTS card_benefits (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            used_on    TEXT NOT NULL,
            place      TEXT NOT NULL,
            amount     INTEGER NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_card_benefits_used_on ON card_benefits(used_on);

        -- 이름이 가맹점명에 들어 있으면 결제 금액을 한도에서 차감할 가게
        CREATE TABLE IF NOT EXISTS card_keywords (
            keyword TEXT PRIMARY KEY
        );

        -- 유지비 계산기에 이름 붙여 저장한 입력값 (values_json: 주행거리·전비·충전 단가·충전 손실·연비·유류비)
        CREATE TABLE IF NOT EXISTS ev_presets (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     INTEGER,                    -- 저장한 회원 (회원마다 따로, 예전 것은 원래 관리자)
            name        TEXT NOT NULL,
            values_json TEXT NOT NULL,
            created_at  TEXT NOT NULL
        );

        -- 주유비 (fuel.py, /fuel/): 회원마다 자주 가는 곳. place는 둘레(radius m)에서 가장 싼 곳, station은 주유소 한 곳(uni_id),
        -- region은 시군구나 시도 전체(sigun, 시도는 두 자리)에서 가장 싼 곳.
        -- alert를 켜면 prod(기름)가 target원보다 싸질 때 알림. alerted는 이미 알린 값 (다시 비싸지면 비움)
        CREATE TABLE IF NOT EXISTS fuel_spots (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id    INTEGER NOT NULL REFERENCES ledger_users(id) ON DELETE CASCADE,
            kind       TEXT NOT NULL,
            name       TEXT NOT NULL,
            icon       TEXT NOT NULL,
            lat        REAL,
            lon        REAL,
            radius     INTEGER,
            uni_id     TEXT,
            sigun      TEXT,
            alert      INTEGER NOT NULL DEFAULT 0,
            prod       TEXT NOT NULL,
            target     INTEGER,
            alerted    INTEGER,
            created_at TEXT NOT NULL,
            pos        INTEGER NOT NULL DEFAULT 0       -- 보이는 순서 (같으면 등록한 순)
        );
        -- 하루에 한 줄, 그날 마지막으로 받은 값. scope: s{자주 가는 곳 id} 둘레 최저가 · u{주유소 id} · r{지역 코드} 지역 최저가 · g{지역 코드} 평균
        CREATE TABLE IF NOT EXISTS fuel_history (
            scope  TEXT NOT NULL,
            prod   TEXT NOT NULL,
            day    TEXT NOT NULL,
            price  INTEGER NOT NULL,
            uni_id TEXT,
            PRIMARY KEY (scope, prod, day)
        );
        -- 전에 본 주유소의 이름·주소·위치 (둘레 검색은 주소를 주지 않아 한 번 알면 다시 묻지 않게)
        CREATE TABLE IF NOT EXISTS fuel_stations (
            id    TEXT PRIMARY KEY,
            name  TEXT,
            brand TEXT,
            addr  TEXT,
            tel   TEXT,
            sigun TEXT,
            lat   REAL,
            lon   REAL
        );
        -- 오피넷에서 받은 답 (하루 300번뿐이라 모두 함께 씀). at 받은 때, tried 마지막으로 해 본 때
        CREATE TABLE IF NOT EXISTS fuel_cache (
            key   TEXT PRIMARY KEY,
            at    REAL NOT NULL,
            tried REAL NOT NULL,
            body  TEXT NOT NULL
        );

        -- 회원마다 서버에 두는 화면 설정 (user_prefs.py): 대시보드 카드 배치·유지비 입력값 (value는 JSON)
        CREATE TABLE IF NOT EXISTS user_prefs (
            user_id    INTEGER NOT NULL REFERENCES ledger_users(id) ON DELETE CASCADE,
            key        TEXT NOT NULL,
            value      TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            PRIMARY KEY (user_id, key)
        );

        -- 로컬 AI (localai.py, /ai/): 대화와 그 안의 말·결과. 관리자마다 자기 것만. 만든 파일은 output/localai/{메시지 id}/
        -- source: web(화면)·claude(Claude가 부른 작업을 모아 두는 대화)
        CREATE TABLE IF NOT EXISTS localai_threads (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id    INTEGER NOT NULL REFERENCES ledger_users(id) ON DELETE CASCADE,
            title      TEXT NOT NULL,
            source     TEXT NOT NULL DEFAULT 'web',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_localai_threads_user ON localai_threads(user_id, updated_at);
        -- role: user·assistant. mode: chat·image·edit·video·music·sfx·model(3D). state(답): waiting → done·error·cancelled. job: PC에 맡긴 작업 번호
        -- made_json: 만든 것 {kind, prompt, lyrics(노래), detail·faces·size(3D)}, files_json: [이름, …]
        -- docs_json: 붙인 문서 [{file(doc-1), name, ext, size, unit, count, cut, read(AI가 읽은 만큼)}, …], 답에는 그 답을 하며 읽은 문서 [{name, read}, …]
        CREATE TABLE IF NOT EXISTS localai_messages (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            thread_id  INTEGER NOT NULL REFERENCES localai_threads(id) ON DELETE CASCADE,
            role       TEXT NOT NULL,
            mode       TEXT NOT NULL DEFAULT 'chat',
            text       TEXT NOT NULL DEFAULT '',
            state      TEXT NOT NULL DEFAULT 'done',
            error      TEXT NOT NULL DEFAULT '',
            job        TEXT,
            made_json  TEXT,
            files_json TEXT NOT NULL DEFAULT '[]',
            docs_json  TEXT NOT NULL DEFAULT '[]',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_localai_messages_thread ON localai_messages(thread_id, id);

        -- Claude 연결 (claude_link.py, /mcp): 허락한 Claude마다 한 줄. 키는 sha256만 저장.
        -- pw_mark: 허락할 때의 비밀번호 표시 (비밀번호를 바꾸면 연결도 끊김), old_refresh: 바로 앞 갱신 키 (답을 못 받고 다시 물을 때)
        CREATE TABLE IF NOT EXISTS claude_links (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id      INTEGER NOT NULL REFERENCES ledger_users(id) ON DELETE CASCADE,
            client_id    TEXT NOT NULL,
            client_name  TEXT NOT NULL,
            host         TEXT NOT NULL,
            pw_mark      TEXT NOT NULL,
            access_hash  TEXT NOT NULL UNIQUE,
            access_until INTEGER NOT NULL,
            refresh_hash TEXT NOT NULL UNIQUE,
            old_refresh  TEXT,
            refreshed_at INTEGER NOT NULL,
            created_at   TEXT NOT NULL,
            last_used    TEXT NOT NULL
        );

        -- 게임을 외부인에게 공유하는 손님 주소 (guests.py): 게임마다 하나와 게임 전부(all). is_on: 관리자가 끄면 0. 손님의 기록은 여기가 아니라 guests.db에
        CREATE TABLE IF NOT EXISTS game_links (
            game    TEXT PRIMARY KEY,
            key     TEXT NOT NULL,
            is_on   INTEGER NOT NULL DEFAULT 1,
            made_at TEXT NOT NULL
        );

        -- 게임 '서고의 밤' (games.py): 회원마다 금화·키운 힘 {이름: 단계}·금화로 바로 연 것 {이름: 연 때}·하던 판 (판 번호, 저장할 때마다 커지는 순번, 내용)
        -- closet: {kit 가방에 든 준비물, used 준비물을 챙겨 간 판 번호, coats 산 옷, wear {캐릭터: 입은 옷}}
        CREATE TABLE IF NOT EXISTS seogo_saves (
            user_id    INTEGER PRIMARY KEY REFERENCES ledger_users(id) ON DELETE CASCADE,
            gold       INTEGER NOT NULL DEFAULT 0,
            power      TEXT NOT NULL DEFAULT '{}',
            opened     TEXT NOT NULL DEFAULT '{}',
            run_id     TEXT,
            run_seq    INTEGER NOT NULL DEFAULT 0,
            run_json   TEXT,
            closet     TEXT NOT NULL DEFAULT '{}',
            updated_at TEXT NOT NULL
        );
        -- 끝난 판. ranked: 키운 힘 없이 한 판이면 1 (이번 주 가족 순위는 이것만). beat: 그 스테이지의 마지막 보스를 잠재웠으면 1, evos·chests: 진화한 무기와 연 상자 수, deep: 깊은 밤 단계, over: 이긴 뒤 끝없는 밤에 버틴 초
        CREATE TABLE IF NOT EXISTS seogo_scores (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id    INTEGER NOT NULL REFERENCES ledger_users(id) ON DELETE CASCADE,
            run_id     TEXT NOT NULL,
            score      INTEGER NOT NULL,
            secs       INTEGER NOT NULL,
            kills      INTEGER NOT NULL,
            level      INTEGER NOT NULL,
            bosses     INTEGER NOT NULL,
            win        INTEGER NOT NULL,
            ranked     INTEGER NOT NULL,
            gold       INTEGER NOT NULL,
            stage      TEXT NOT NULL DEFAULT 'lib',
            hero       TEXT NOT NULL DEFAULT 'lib',
            beat       INTEGER NOT NULL DEFAULT 0,
            evos       INTEGER NOT NULL DEFAULT 0,
            chests     INTEGER NOT NULL DEFAULT 0,
            deep       INTEGER NOT NULL DEFAULT 0,
            over       INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            UNIQUE (user_id, run_id)
        );
        CREATE INDEX IF NOT EXISTS idx_seogo_scores_week ON seogo_scores(ranked, created_at);

        -- 게임 '까치네 과일청' (kkachi.py): 회원마다 담던 병 (병 번호, 저장할 때마다 커지는 순번, 내용)
        CREATE TABLE IF NOT EXISTS kkachi_saves (
            user_id    INTEGER PRIMARY KEY REFERENCES ledger_users(id) ON DELETE CASCADE,
            run_id     TEXT,
            run_seq    INTEGER NOT NULL DEFAULT 0,
            run_json   TEXT,
            updated_at TEXT NOT NULL
        );
        -- 다 담은 병. big: 가장 큰 과일 (0 앵두 ~ 10 수박), chain: 가장 길게 이어 합친 횟수, jar: 병에 남은 과일 [[종류, x, y, 각도], …]
        CREATE TABLE IF NOT EXISTS kkachi_scores (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id    INTEGER NOT NULL REFERENCES ledger_users(id) ON DELETE CASCADE,
            run_id     TEXT NOT NULL,
            score      INTEGER NOT NULL,
            big        INTEGER NOT NULL,
            merges     INTEGER NOT NULL,
            chain      INTEGER NOT NULL,
            drops      INTEGER NOT NULL,
            secs       INTEGER NOT NULL,
            jar        TEXT NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE (user_id, run_id)
        );
        CREATE INDEX IF NOT EXISTS idx_kkachi_scores_week ON kkachi_scores(created_at);

        -- 게임 '배낭 기사' (bagknight.py): 회원마다 모은 보석, 마을 집의 단계 {smith, herb, pack}, 하던 모험 (번호, 저장할 때마다 커지는 순번, 내용)
        CREATE TABLE IF NOT EXISTS bagknight_saves (
            user_id    INTEGER PRIMARY KEY REFERENCES ledger_users(id) ON DELETE CASCADE,
            gems       INTEGER NOT NULL DEFAULT 0,
            home       TEXT NOT NULL DEFAULT '{}',
            run_id     TEXT,
            run_seq    INTEGER NOT NULL DEFAULT 0,
            run_json   TEXT,
            updated_at TEXT NOT NULL
        );
        -- 끝난 모험. rooms: 깬 방 (모두 12), bosses: 이긴 대장 (모두 3), gems: 가져온 보석 (온 가족의 합이 성을 고침)
        CREATE TABLE IF NOT EXISTS bagknight_scores (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id    INTEGER NOT NULL REFERENCES ledger_users(id) ON DELETE CASCADE,
            run_id     TEXT NOT NULL,
            score      INTEGER NOT NULL,
            depth      INTEGER NOT NULL,
            rooms      INTEGER NOT NULL,
            bosses     INTEGER NOT NULL,
            kills      INTEGER NOT NULL,
            secs       INTEGER NOT NULL,
            win        INTEGER NOT NULL,
            gems       INTEGER NOT NULL,
            who        TEXT NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE (user_id, run_id)
        );
        CREATE INDEX IF NOT EXISTS idx_bagknight_scores_week ON bagknight_scores(created_at);

        -- 게임 '심해 잠수정' (submarine.py): 회원마다 모은 돈, 키운 단계 {air, hull, engine, bag}, 산 잠수정 {이름: 산 때}와 타는 것, 도감 {이름: [수, 가장 큰 크기 0~100]}
        CREATE TABLE IF NOT EXISTS submarine_saves (
            user_id    INTEGER PRIMARY KEY REFERENCES ledger_users(id) ON DELETE CASCADE,
            coins      INTEGER NOT NULL DEFAULT 0,
            levels     TEXT NOT NULL DEFAULT '{}',
            subs       TEXT NOT NULL DEFAULT '{}',
            sub        TEXT NOT NULL DEFAULT 'yellow',
            found      TEXT NOT NULL DEFAULT '{}',
            updated_at TEXT NOT NULL
        );
        -- 끝난 잠수. pay: 건진 것의 값, sea: 바다 0~3, safe: 배로 돌아왔는지, legend: 그 바다의 전설의 보물을 가져왔는지 (다음 바다가 열림), items: [[이름, 크기]]
        CREATE TABLE IF NOT EXISTS submarine_dives (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id    INTEGER NOT NULL REFERENCES ledger_users(id) ON DELETE CASCADE,
            run_id     TEXT NOT NULL,
            pay        INTEGER NOT NULL,
            sea        INTEGER NOT NULL,
            depth      INTEGER NOT NULL,
            secs       INTEGER NOT NULL,
            safe       INTEGER NOT NULL,
            legend     INTEGER NOT NULL,
            sub        TEXT NOT NULL,
            items      TEXT NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE (user_id, run_id)
        );
        CREATE INDEX IF NOT EXISTS idx_submarine_dives_week ON submarine_dives(created_at);

        -- 게임 '거실 그랑프리' (minicar.py): 회원마다 모은 동전, 산 차 {이름: 산 때}와 타는 차
        CREATE TABLE IF NOT EXISTS minicar_saves (
            user_id    INTEGER PRIMARY KEY REFERENCES ledger_users(id) ON DELETE CASCADE,
            coins      INTEGER NOT NULL DEFAULT 0,
            cars       TEXT NOT NULL DEFAULT '{}',
            car        TEXT NOT NULL DEFAULT 'red',
            updated_at TEXT NOT NULL
        );
        -- 끝까지 달린 판. track: 길 0~3, ms: 세 바퀴의 시간(1/1000초), lap: 가장 빠른 한 바퀴, medal: 0 금 · 1 은 · 2 동 · 3 없음
        CREATE TABLE IF NOT EXISTS minicar_runs (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id    INTEGER NOT NULL REFERENCES ledger_users(id) ON DELETE CASCADE,
            run_id     TEXT NOT NULL,
            track      INTEGER NOT NULL,
            ms         INTEGER NOT NULL,
            lap        INTEGER NOT NULL,
            medal      INTEGER NOT NULL,
            pay        INTEGER NOT NULL,
            car        TEXT NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE (user_id, run_id)
        );
        CREATE INDEX IF NOT EXISTS idx_minicar_runs_week ON minicar_runs(created_at);
        CREATE INDEX IF NOT EXISTS idx_minicar_runs_best ON minicar_runs(user_id, track, ms);
        -- 길마다 내 최고 기록의 달린 자취 (유령 차). tape: 0.1초마다 [x, z, y, 보는 쪽]을 1/1000로 이어 적은 것
        CREATE TABLE IF NOT EXISTS minicar_tapes (
            user_id    INTEGER NOT NULL REFERENCES ledger_users(id) ON DELETE CASCADE,
            track      INTEGER NOT NULL,
            ms         INTEGER NOT NULL,
            car        TEXT NOT NULL,
            tape       TEXT NOT NULL,
            created_at TEXT NOT NULL,
            PRIMARY KEY (user_id, track)
        );

        -- 게임 '구름섬 날씨지기' (skyisle.py): 회원마다 모은 무지개 조각, 가꾼 단계 {spring, jar, nest, kite, bell}, 하던 판 (번호, 저장할 때마다 커지는 순번, 내용)
        CREATE TABLE IF NOT EXISTS skyisle_saves (
            user_id    INTEGER PRIMARY KEY REFERENCES ledger_users(id) ON DELETE CASCADE,
            shards     INTEGER NOT NULL DEFAULT 0,
            isle       TEXT NOT NULL DEFAULT '{}',
            run_id     TEXT,
            run_seq    INTEGER NOT NULL DEFAULT 0,
            run_json   TEXT,
            updated_at TEXT NOT NULL
        );
        -- 끝난 판. stage: 몇째 판 (0부터), waves: 막아 낸 무리, stars: 이겼을 때의 별 (0~3), shards: 받은 조각
        CREATE TABLE IF NOT EXISTS skyisle_scores (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id    INTEGER NOT NULL REFERENCES ledger_users(id) ON DELETE CASCADE,
            run_id     TEXT NOT NULL,
            stage      INTEGER NOT NULL,
            score      INTEGER NOT NULL,
            stars      INTEGER NOT NULL,
            waves      INTEGER NOT NULL,
            win        INTEGER NOT NULL,
            kills      INTEGER NOT NULL,
            secs       INTEGER NOT NULL,
            shards     INTEGER NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE (user_id, run_id)
        );
        CREATE INDEX IF NOT EXISTS idx_skyisle_scores_week ON skyisle_scores(created_at);
        -- 끝없는 하늘에서 끝난 판. week: 그 하늘이 열린 주의 월요일(YYYY-MM-DD), waves: 막아 낸 무리
        CREATE TABLE IF NOT EXISTS skyisle_endless (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id    INTEGER NOT NULL REFERENCES ledger_users(id) ON DELETE CASCADE,
            run_id     TEXT NOT NULL,
            week       TEXT NOT NULL,
            waves      INTEGER NOT NULL,
            kills      INTEGER NOT NULL,
            secs       INTEGER NOT NULL,
            shards     INTEGER NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE (user_id, run_id)
        );
        CREATE INDEX IF NOT EXISTS idx_skyisle_endless_week ON skyisle_endless(week);

        -- 게임 '꿀꺽 구멍' (hole.py)의 끝난 판. stage: 몇째 판 (0부터), stars: 채운 목표 (0~3), eaten: 삼킨 물건, secs: 걸린 시간 (다 삼켰을 때만 120보다 작음)
        CREATE TABLE IF NOT EXISTS hole_scores (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id    INTEGER NOT NULL REFERENCES ledger_users(id) ON DELETE CASCADE,
            run_id     TEXT NOT NULL,
            stage      INTEGER NOT NULL,
            score      INTEGER NOT NULL,
            stars      INTEGER NOT NULL,
            eaten      INTEGER NOT NULL,
            secs       INTEGER NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE (user_id, run_id)
        );
        CREATE INDEX IF NOT EXISTS idx_hole_scores_week ON hole_scores(created_at);

        -- 게임 '검은 종' (blackbell.py)의 저장, 한 사람에 하나. seq: 저장 순번, dev: 저장한 화면, data: 기사와 하던 층(json)
        CREATE TABLE IF NOT EXISTS blackbell_saves (
            user_id    INTEGER PRIMARY KEY REFERENCES ledger_users(id) ON DELETE CASCADE,
            seq        INTEGER NOT NULL,
            dev        TEXT NOT NULL,
            data       TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        -- '검은 종'의 끝없는 나락에서 한 주에 가장 깊이 간 곳. week는 그 주의 월요일, level은 그때 기사의 레벨
        CREATE TABLE IF NOT EXISTS blackbell_pit (
            user_id    INTEGER NOT NULL REFERENCES ledger_users(id) ON DELETE CASCADE,
            week       TEXT NOT NULL,
            depth      INTEGER NOT NULL,
            level      INTEGER NOT NULL,
            reached_at TEXT NOT NULL,
            PRIMARY KEY (user_id, week)
        );

        -- '검은 종'의 나락에 함께 간 사람들이 한 주에 가장 깊이 간 곳 (blackbell_live.py). who는 사람 번호를 작은 것부터 쉼표로 이은 것
        CREATE TABLE IF NOT EXISTS blackbell_pals (
            week       TEXT NOT NULL,
            who        TEXT NOT NULL,
            depth      INTEGER NOT NULL,
            reached_at TEXT NOT NULL,
            PRIMARY KEY (week, who)
        );

        -- 만화 뷰어(/comics/)의 읽던 위치. path는 만화 폴더(COMICS_DIR) 기준 상대 경로, page는 0부터
        -- 동영상 이어 보기 위치 (초)
        CREATE TABLE IF NOT EXISTS video_progress (
            path       TEXT PRIMARY KEY,
            position   REAL NOT NULL,
            duration   REAL NOT NULL,
            updated_at TEXT NOT NULL
        );

        -- 동영상 즐겨찾기 (path: 동영상 폴더 기준 상대 경로, 즐겨찾기 보기는 added_at 최근 것부터)
        CREATE TABLE IF NOT EXISTS video_favorites (
            path       TEXT PRIMARY KEY,
            added_at   TEXT NOT NULL
        );

        -- 동영상 조회수 (10초 넘게 재생하면 1회, 같은 영상은 30분 안에 다시 세지 않음. last_at은 epoch 초)
        CREATE TABLE IF NOT EXISTS video_views (
            path       TEXT PRIMARY KEY,
            count      INTEGER NOT NULL,
            last_at    REAL NOT NULL
        );

        -- 동영상 책갈피 (position은 초, 그림은 output/video_marks/번호.jpg). 폰·PC가 같음 (video_scenes.py)
        CREATE TABLE IF NOT EXISTS video_marks (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            path       TEXT NOT NULL,
            position   REAL NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_video_marks_path ON video_marks(path, position);

        -- 재생 화면이 장면 그림을 부탁한 영상: 변환 작업기가 가장 나중에 부탁한 것부터 만들고 지움. asked_at은 epoch 초
        CREATE TABLE IF NOT EXISTS video_scene_wants (
            path       TEXT PRIMARY KEY,
            asked_at   REAL NOT NULL
        );

        -- 동영상 형식 조사 결과 (ffmpeg로 읽은 화면·소리 형식, 파일이 바뀌면 다시 읽음). info는 JSON
        CREATE TABLE IF NOT EXISTS video_probe (
            path       TEXT PRIMARY KEY,
            size       INTEGER NOT NULL,
            mtime      INTEGER NOT NULL,
            info       TEXT NOT NULL
        );

        -- 브라우저용 MP4 변환 작업 (video_convert.py, fmkorea-convert 컨테이너가 처리)
        -- kind: remux(화면은 그대로·포장과 소리만)·transcode(화면까지)·auto(돌릴 때 조사), state: queued·running·done·failed·cancel, night=2면 자동 변환(직접 넣은 작업 뒤에, 1은 예전 밤 예약), progress 0~1
        CREATE TABLE IF NOT EXISTS video_jobs (
            path       TEXT PRIMARY KEY,
            state      TEXT NOT NULL,
            kind       TEXT NOT NULL DEFAULT 'auto',
            night      INTEGER NOT NULL DEFAULT 0,
            progress   REAL NOT NULL DEFAULT 0,
            speed      REAL,
            error      TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        -- 예전 키워드 게시판 회원: 처음 한 번 하나로 합친 계정(ledger_users, accounts.py)으로 옮겨요. 옮긴 뒤에는 쓰지 않아요.
        CREATE TABLE IF NOT EXISTS board_users (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            login_id    TEXT NOT NULL UNIQUE,
            name        TEXT NOT NULL,
            pw_hash     TEXT NOT NULL,
            salt        TEXT NOT NULL,
            status      TEXT NOT NULL DEFAULT 'pending',
            note        TEXT NOT NULL DEFAULT '',
            created_at  TEXT NOT NULL,
            approved_at TEXT
        );
        -- 사람마다 볼 수 있는 게시판 (keyword_groups.id)
        CREATE TABLE IF NOT EXISTS board_user_groups (
            user_id  INTEGER NOT NULL REFERENCES board_users(id) ON DELETE CASCADE,
            group_id INTEGER NOT NULL,
            PRIMARY KEY (user_id, group_id)
        );
        -- 로그인한 기기 (쿠키 값의 sha256만 저장)
        CREATE TABLE IF NOT EXISTS board_sessions (
            token_hash TEXT PRIMARY KEY,
            user_id    INTEGER NOT NULL REFERENCES board_users(id) ON DELETE CASCADE,
            created_at TEXT NOT NULL,
            last_seen  TEXT NOT NULL
        );

        -- 가계부(/ledger/, ledger.py): 쓰는 사람·로그인·소비형태·지출 기록
        -- 사람: 관리자(is_admin=1, 아이디 OWNER_LOGIN_ID·자기 비밀번호로 로그인)와 가입 요청한 사람(pending → 관리자가 허락하면 approved)
        CREATE TABLE IF NOT EXISTS ledger_users (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            name        TEXT NOT NULL UNIQUE,
            pw_hash     TEXT,
            salt        TEXT,
            is_admin    INTEGER NOT NULL DEFAULT 0,
            status      TEXT NOT NULL DEFAULT 'pending',
            created_at  TEXT NOT NULL,
            approved_at TEXT,
            login_id    TEXT,                       -- 로그인 아이디 (예전 가계부 계정은 이름과 같음, accounts.py)
            note        TEXT NOT NULL DEFAULT '',   -- 가입할 때 관리자에게 남긴 한마디
            same_as     INTEGER,                    -- 옮겨 온 게시판 회원과 이름이 같은 가계부 계정 (관리자가 '같은 사람?'을 정할 때까지)
            is_manager  INTEGER NOT NULL DEFAULT 0, -- 원래 관리자가 관리자 권한을 준 회원 (자기 비밀번호로 로그인, accounts.py)
            signup_feature TEXT NOT NULL DEFAULT '' -- 가입한 페이지의 기능 (허락할 때 이것만 켜고 비움, accounts.PAGE_FEATURES)
        );
        -- 하나로 합친 계정의 기능 권한 (accounts.FEATURES의 키, 관리자는 늘 모두)과 볼 수 있는 게시판 (keyword_groups.id)
        CREATE TABLE IF NOT EXISTS user_features (
            user_id INTEGER NOT NULL REFERENCES ledger_users(id) ON DELETE CASCADE,
            feature TEXT NOT NULL,
            PRIMARY KEY (user_id, feature)
        );
        CREATE TABLE IF NOT EXISTS user_groups (
            user_id  INTEGER NOT NULL REFERENCES ledger_users(id) ON DELETE CASCADE,
            group_id INTEGER NOT NULL,
            PRIMARY KEY (user_id, group_id)
        );
        -- 할 수 있는 게임 (guests.GAMES의 이름). 줄이 하나도 없으면 모든 게임(새로 생길 게임도),
        -- 관리자가 고른 회원은 게임이 빈 줄 하나와 고른 게임들 (accounts.set_games). '게임' 기능을 받은 회원에게만 뜻이 있음
        CREATE TABLE IF NOT EXISTS user_games (
            user_id INTEGER NOT NULL REFERENCES ledger_users(id) ON DELETE CASCADE,
            game    TEXT NOT NULL,
            PRIMARY KEY (user_id, game)
        );
        -- 로그인한 기기 (쿠키 값의 sha256만 저장)
        CREATE TABLE IF NOT EXISTS ledger_sessions (
            token_hash TEXT PRIMARY KEY,
            user_id    INTEGER NOT NULL REFERENCES ledger_users(id) ON DELETE CASCADE,
            created_at TEXT NOT NULL,
            last_seen  TEXT NOT NULL
        );
        -- 분류(지출의 소비형태·수입의 종류): 모두가 함께 씀, 색은 사람이 고름 (#RRGGBB), kind: expense·income
        CREATE TABLE IF NOT EXISTS ledger_categories (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            name       TEXT NOT NULL UNIQUE,
            color      TEXT NOT NULL,
            kind       TEXT NOT NULL DEFAULT 'expense',
            position   INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            icon       TEXT NOT NULL DEFAULT ''   -- 분류 아이콘 (이모지 하나, 비어 있으면 화면이 이름으로 짐작)
        );
        -- 지출·수입 기록 (used_on: YYYY-MM-DD, amount: 원). 지출인지 수입인지는 분류(category)의 kind
        CREATE TABLE IF NOT EXISTS ledger_entries (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     INTEGER NOT NULL REFERENCES ledger_users(id),
            amount      INTEGER NOT NULL,
            used_on     TEXT NOT NULL,
            category_id INTEGER NOT NULL REFERENCES ledger_categories(id),
            memo        TEXT NOT NULL DEFAULT '',
            created_at  TEXT NOT NULL,
            updated_at  TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_ledger_entries_used_on ON ledger_entries(used_on);
        -- 매달 반복 결제 (자동이체·월급 등): 매월 day일(그 달에 없으면 말일)에 같은 금액·분류·메모로 기록을 넣음 (ledger.run_recurring).
        -- next_on: 다음에 넣을 달의 그날 (YYYY-MM-DD), paused: 멈춤. 만든 기록은 ledger_entries.recurring_id로 이어짐
        -- at: 넣을 시각 (HH:MM), skip_off: 그날이 주말·공휴일이면 다음 평일에 넣음 (next_on은 그대로 두고 넣을 때 셈함). 둘은 아래에서 더함
        CREATE TABLE IF NOT EXISTS ledger_recurring (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     INTEGER NOT NULL REFERENCES ledger_users(id),
            amount      INTEGER NOT NULL,
            category_id INTEGER NOT NULL REFERENCES ledger_categories(id),
            memo        TEXT NOT NULL DEFAULT '',
            day         INTEGER NOT NULL,
            next_on     TEXT NOT NULL,
            paused      INTEGER NOT NULL DEFAULT 0,
            created_at  TEXT NOT NULL,
            updated_at  TEXT NOT NULL
        );
        -- 가계부 자동 기록: 사람마다 휴대폰 결제 알림을 보낼 연결 키(sha256만), 받은 결제를 확정 전까지 쌓는 대기함, 가게 이름 → 분류 규칙
        CREATE TABLE IF NOT EXISTS ledger_hook_keys (
            user_id     INTEGER PRIMARY KEY REFERENCES ledger_users(id) ON DELETE CASCADE,
            key_hash    TEXT NOT NULL UNIQUE,
            hint        TEXT NOT NULL DEFAULT '',
            created_at  TEXT NOT NULL,
            last_used   TEXT,
            last_status TEXT
        );
        CREATE TABLE IF NOT EXISTS ledger_inbox (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     INTEGER NOT NULL REFERENCES ledger_users(id) ON DELETE CASCADE,
            raw         TEXT NOT NULL,
            amount      INTEGER NOT NULL,
            merchant    TEXT NOT NULL DEFAULT '',
            card        TEXT NOT NULL DEFAULT '',
            used_on     TEXT NOT NULL,
            used_time   TEXT NOT NULL DEFAULT '',
            is_cancel   INTEGER NOT NULL DEFAULT 0,
            category_id INTEGER REFERENCES ledger_categories(id) ON DELETE SET NULL,
            created_at  TEXT NOT NULL,
            discarded_at TEXT   -- 버린 때 (버린 알림은 30일 동안 보관해 되살릴 수 있음, NULL이면 대기 중)
        );
        CREATE TABLE IF NOT EXISTS ledger_rules (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            pattern     TEXT NOT NULL UNIQUE,
            category_id INTEGER NOT NULL REFERENCES ledger_categories(id) ON DELETE CASCADE,
            created_at  TEXT NOT NULL
        );
        -- 가게 이름 바꾸기: 대기함에서 가게 이름을 고치면 원래 알림의 가게 글자(rule_key)마다 고친 이름을 그 분류와 함께 기억 (여러 개).
        -- 같은 가게 알림이 오면 가장 많이 확정한 이름·분류로 바로, 대기함에 다른 이름들은 고를 수 있게 (가계부를 함께 쓰는 사람 모두).
        -- 이름을 바꾼 적 있는 가게는 원래 이름도 한 줄 (원래 이름으로 확정한 횟수). uses: 확정한 횟수, seq: 마지막으로 쓴 순서
        CREATE TABLE IF NOT EXISTS ledger_merchant_names (
            key         TEXT NOT NULL,
            name        TEXT NOT NULL,
            category_id INTEGER REFERENCES ledger_categories(id) ON DELETE SET NULL,
            uses        INTEGER NOT NULL DEFAULT 0,
            seq         INTEGER NOT NULL DEFAULT 0,
            updated_at  TEXT NOT NULL,
            original    TEXT NOT NULL DEFAULT '',   -- 알림에서 읽은 원래 가게 이름 (설정 > 가게 이름의 제목)
            PRIMARY KEY (key, name)
        );
        -- 가게 이름 자동 추천 끄기 (설정 > 가게 이름의 스위치, 대기함의 '이 가게 자동 추천 끄기'): 이 가게 글자(rule_key)의 알림은
        -- 기억한 이름·분류를 미리 넣지 않고, 고쳐도 기억하지 않음 (네이버페이처럼 가게가 매번 다른 곳). 기억한 이름은 그대로 둠 (모두 함께 씀)
        CREATE TABLE IF NOT EXISTS ledger_merchant_off (
            key         TEXT PRIMARY KEY,
            original    TEXT NOT NULL DEFAULT '',   -- 알림에서 읽은 원래 가게 이름 (설정 > 가게 이름의 제목)
            created_at  TEXT NOT NULL
        );
        -- 상대방에게 보내기 규칙 (설정 > 상대방에게 보내기, 대기함 ↪의 '이런 알림은 앞으로 늘 보내기'): 내 휴대폰으로 온 결제 알림 글에
        -- words(JSON 낱말 목록)가 모두 있으면 mode대로: mine 나만(가족카드 이름 알아보기도 하지 않음) · forward 바로 보내기(to_id 대기함으로만) ·
        -- share 같이 보내기(두 사람 대기함에 다, 먼저 확정한 쪽만 기록). 사람마다 따로
        CREATE TABLE IF NOT EXISTS ledger_send_rules (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     INTEGER NOT NULL REFERENCES ledger_users(id) ON DELETE CASCADE,
            words       TEXT NOT NULL,
            mode        TEXT NOT NULL,
            to_id       INTEGER REFERENCES ledger_users(id) ON DELETE CASCADE,
            sample      TEXT NOT NULL DEFAULT '',   -- 규칙을 만든 본보기 알림 글 (다시 고칠 때)
            hits        INTEGER NOT NULL DEFAULT 0,
            last_hit    TEXT,
            created_at  TEXT NOT NULL
        );
        DROP TABLE IF EXISTS ledger_ai_guess;
        -- 알림 읽는 법 (설정 > 알림 읽는 법): 카드사 알림 형식을 사람이 정함. 기본 읽기(ledger_parse.py)보다 먼저 (모두 함께 씀).
        -- template: 본보기 알림에서 금액 등을 {금액}·{가게}·{날짜}·{시각}·{카드}·{*}로 바꾼 글, skip: 결제 알림이 아니라 넘김
        CREATE TABLE IF NOT EXISTS ledger_parse_rules (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            name        TEXT NOT NULL,
            sample      TEXT NOT NULL DEFAULT '',
            template    TEXT NOT NULL,
            card        TEXT NOT NULL DEFAULT '',
            skip        INTEGER NOT NULL DEFAULT 0,
            enabled     INTEGER NOT NULL DEFAULT 1,
            hits        INTEGER NOT NULL DEFAULT 0,
            last_hit    TEXT,
            created_at  TEXT NOT NULL,
            updated_at  TEXT NOT NULL
        );
        -- 기본 읽기 설정 (설정 > 알림 읽는 법 > 기본 읽기): ledger_parse.py의 낱말 목록에서 더한 것·뺀 것 {"add": [], "remove": []},
        -- 특수 읽기 켜기·끄기(true/false), 알림 최대 길이(숫자). 고친 것만 한 줄씩 (모두 함께 씀)
        CREATE TABLE IF NOT EXISTS ledger_parse_settings (
            key         TEXT PRIMARY KEY,
            value       TEXT NOT NULL,
            updated_at  TEXT NOT NULL
        );
        -- 읽지 못한 알림: 휴대폰이 결제 알림으로 보고 보냈지만 금액·가게를 못 읽은 글 (형식 만들 본보기, 사람마다 최근 30일·50개)
        CREATE TABLE IF NOT EXISTS ledger_unread (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     INTEGER NOT NULL REFERENCES ledger_users(id) ON DELETE CASCADE,
            raw         TEXT NOT NULL,
            source      TEXT NOT NULL DEFAULT '',
            created_at  TEXT NOT NULL
        );

        -- 근무표(/duty/, duty.py): 가계부 계정으로 로그인, 멤버 모두가 고침. 사람(근무표 주인)마다 날짜별 근무 하나
        CREATE TABLE IF NOT EXISTS duty_people (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            name       TEXT NOT NULL UNIQUE,
            position   INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );
        -- 근무 종류 (모두 함께 씀): code는 달력에 보이는 짧은 글자(D·E·N·OFF), 시간은 HH:MM 또는 빈 값
        CREATE TABLE IF NOT EXISTS duty_types (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            code       TEXT NOT NULL UNIQUE,
            name       TEXT NOT NULL,
            start_time TEXT NOT NULL DEFAULT '',
            end_time   TEXT NOT NULL DEFAULT '',
            color      TEXT NOT NULL,
            position   INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS duty_days (
            person_id  INTEGER NOT NULL REFERENCES duty_people(id) ON DELETE CASCADE,
            day        TEXT NOT NULL,
            type_id    INTEGER NOT NULL REFERENCES duty_types(id),
            updated_by INTEGER REFERENCES ledger_users(id) ON DELETE SET NULL,
            updated_at TEXT NOT NULL,
            PRIMARY KEY (person_id, day)
        );
        -- 누가 언제 무엇을 바꿨는지 (type_id가 NULL이면 지움). 오래된 것은 저절로 지움
        CREATE TABLE IF NOT EXISTS duty_changes (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            person_id  INTEGER NOT NULL REFERENCES duty_people(id) ON DELETE CASCADE,
            day        TEXT NOT NULL,
            type_id    INTEGER REFERENCES duty_types(id) ON DELETE SET NULL,
            user_id    INTEGER REFERENCES ledger_users(id) ON DELETE SET NULL,
            changed_at TEXT NOT NULL
        );
        -- 공휴일 (holidays.py가 공공데이터포털 특일 정보에서 받아 해마다 통째로 바꿈). 근무표 달력에 보임
        CREATE TABLE IF NOT EXISTS holidays (
            day  TEXT PRIMARY KEY,
            name TEXT NOT NULL
        );
        -- 근무표가 바뀌면 FCM으로 알림을 받을 휴대폰 (duty_push.py). 로그인한 기기에 묶여 있어 로그아웃하거나
        -- 허락이 취소되면 함께 지워짐
        -- duty·ledger: 근무표 변경 알림·가계부 변경 알림(ledger_push.py)을 받을지. 예전 앱(1.13까지)은 근무표만
        CREATE TABLE IF NOT EXISTS duty_push_tokens (
            token        TEXT PRIMARY KEY,
            session_hash TEXT NOT NULL REFERENCES ledger_sessions(token_hash) ON DELETE CASCADE,
            updated_at   TEXT NOT NULL,
            duty         INTEGER NOT NULL DEFAULT 1,
            ledger       INTEGER NOT NULL DEFAULT 0
        );
        -- 가계부 기록을 누가 넣거나·고치거나·지웠는지 (before·after: 그때의 기록 JSON, 없으면 NULL).
        -- 휴대폰 알림(ledger_push.py)과 고치기 창의 '수정 이력'에 씀. 지우지 않고 계속 둠
        CREATE TABLE IF NOT EXISTS ledger_changes (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            entry_id   INTEGER NOT NULL,
            user_id    INTEGER REFERENCES ledger_users(id) ON DELETE SET NULL,
            before     TEXT,
            after      TEXT,
            changed_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_ledger_changes_entry ON ledger_changes(entry_id);
        -- 가계부 기록에 붙인 사진 (파일은 OUTPUT_DIR/ledger_photos/{id}.jpg·{id}_t.jpg·{id}_o(원본), 기록을 지우면 함께 지움)
        -- orig_*: 원본의 이름·형식·바이트 (photo_store.py, 원본이 없는 예전 사진은 NULL)
        CREATE TABLE IF NOT EXISTS ledger_photos (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            entry_id   INTEGER NOT NULL REFERENCES ledger_entries(id) ON DELETE CASCADE,
            user_id    INTEGER REFERENCES ledger_users(id) ON DELETE SET NULL,
            created_at TEXT NOT NULL,
            orig_name  TEXT,
            orig_type  TEXT,
            orig_size  INTEGER
        );
        CREATE INDEX IF NOT EXISTS idx_ledger_photos_entry ON ledger_photos(entry_id);
        -- 대기함에서 확정한 기록의 원래 알림 (같은 결제로 묶인 알림 모두, 받은 순). 고치기 창의 '📩 알림'으로 기록 주인만 봄.
        -- base: 기록의 가게·카드·날짜를 가져온 알림 (대기함의 '이 내용으로', 묶인 알림 중 하나, 고치기 창에서 다시 고를 수 있음).
        -- merchant·card·used_on·used_time: 확정할 때 그 알림 글 자기 내용 (다시 고르면 기록과 카드 탭 결제를 이것으로),
        -- pay_id: 카드 탭 결제(card_payments.inbox_id, 대기함의 대표 알림 id)
        CREATE TABLE IF NOT EXISTS ledger_entry_notices (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            entry_id    INTEGER NOT NULL REFERENCES ledger_entries(id) ON DELETE CASCADE,
            source      TEXT NOT NULL DEFAULT '',
            raw         TEXT NOT NULL,
            received_at TEXT NOT NULL,
            base        INTEGER NOT NULL DEFAULT 0,
            merchant    TEXT NOT NULL DEFAULT '',
            card        TEXT NOT NULL DEFAULT '',
            used_on     TEXT NOT NULL DEFAULT '',
            used_time   TEXT NOT NULL DEFAULT '',
            pay_id      INTEGER
        );
        CREATE INDEX IF NOT EXISTS idx_ledger_entry_notices_entry ON ledger_entry_notices(entry_id);

        -- 메모 (memo.py, /memo/): 가계부 계정으로 함께 씀. private=1이면 받는 사람(memo_to)과 쓴 사람만 봄.
        -- remind_at('YYYY-MM-DD HH:MM')에 알림, repeat(day·week·month)이면 울린 뒤 다음 시각으로. done_at이 있으면 '지난 메모'
        CREATE TABLE IF NOT EXISTS memos (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id    INTEGER REFERENCES ledger_users(id) ON DELETE SET NULL,
            kind       TEXT NOT NULL DEFAULT 'text',
            title      TEXT NOT NULL DEFAULT '',
            body       TEXT NOT NULL DEFAULT '',
            private    INTEGER NOT NULL DEFAULT 0,
            pinned     INTEGER NOT NULL DEFAULT 0,
            bar        INTEGER NOT NULL DEFAULT 0,
            bar_by     INTEGER REFERENCES ledger_users(id) ON DELETE SET NULL,
            remind_at  TEXT,
            repeat     TEXT NOT NULL DEFAULT '',
            alerts     TEXT NOT NULL DEFAULT '0',
            fired_at   TEXT,
            done_at    TEXT,
            done_by    INTEGER REFERENCES ledger_users(id) ON DELETE SET NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS memo_to (
            memo_id INTEGER NOT NULL REFERENCES memos(id) ON DELETE CASCADE,
            user_id INTEGER NOT NULL REFERENCES ledger_users(id) ON DELETE CASCADE,
            PRIMARY KEY (memo_id, user_id)
        );
        -- 체크리스트 항목 (checked_by: 체크한 사람, 없으면 안 함)
        CREATE TABLE IF NOT EXISTS memo_items (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            memo_id    INTEGER NOT NULL REFERENCES memos(id) ON DELETE CASCADE,
            text       TEXT NOT NULL,
            position   INTEGER NOT NULL DEFAULT 0,
            checked_by INTEGER REFERENCES ledger_users(id) ON DELETE SET NULL,
            checked_at TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_memo_items_memo ON memo_items(memo_id);
        CREATE TABLE IF NOT EXISTS memo_reads (
            memo_id INTEGER NOT NULL REFERENCES memos(id) ON DELETE CASCADE,
            user_id INTEGER NOT NULL REFERENCES ledger_users(id) ON DELETE CASCADE,
            read_at TEXT NOT NULL,
            PRIMARY KEY (memo_id, user_id)
        );
        -- '1시간 뒤 다시'·'내일 아침': 그 사람에게만 remind_at에 다시 알림
        CREATE TABLE IF NOT EXISTS memo_snoozes (
            memo_id   INTEGER NOT NULL REFERENCES memos(id) ON DELETE CASCADE,
            user_id   INTEGER NOT NULL REFERENCES ledger_users(id) ON DELETE CASCADE,
            remind_at TEXT NOT NULL,
            PRIMARY KEY (memo_id, user_id)
        );
        -- 알림바 '나에게만' 고정 (앱 1.49부터): 그 사람 휴대폰 알림바에만. 모두에게 고정은 memos.bar
        CREATE TABLE IF NOT EXISTS memo_bar_users (
            memo_id INTEGER NOT NULL REFERENCES memos(id) ON DELETE CASCADE,
            user_id INTEGER NOT NULL REFERENCES ledger_users(id) ON DELETE CASCADE,
            PRIMARY KEY (memo_id, user_id)
        );
        -- 메모 사진 (파일은 OUTPUT_DIR/memo_photos/{id}.jpg·{id}_t.jpg·{id}_o(원본), 메모를 지우면 함께 지움, orig_*는 ledger_photos와 같음)
        CREATE TABLE IF NOT EXISTS memo_photos (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            memo_id    INTEGER NOT NULL REFERENCES memos(id) ON DELETE CASCADE,
            user_id    INTEGER REFERENCES ledger_users(id) ON DELETE SET NULL,
            created_at TEXT NOT NULL,
            orig_name  TEXT,
            orig_type  TEXT,
            orig_size  INTEGER
        );
        CREATE INDEX IF NOT EXISTS idx_memo_photos_memo ON memo_photos(memo_id);
        -- 3D 인테리어 도면 (interior.py, /interior/): 가계부 계정으로 함께 씀. data는 방·가구·문·칸막이 벽 JSON, rev는 고칠 때마다 1씩
        CREATE TABLE IF NOT EXISTS interior_plans (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            name       TEXT NOT NULL,
            data       TEXT NOT NULL,
            rev        INTEGER NOT NULL DEFAULT 1,
            created_by INTEGER REFERENCES ledger_users(id) ON DELETE SET NULL,
            updated_by INTEGER REFERENCES ledger_users(id) ON DELETE SET NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        -- 인테리어 도면의 평면도 그림 (따라 그리기용 밑그림, data: URL). 도면 JSON과 따로 둠
        CREATE TABLE IF NOT EXISTS interior_unders (
            plan_id    INTEGER PRIMARY KEY,
            img        TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        -- 인테리어 아바타 (interior_live.py): 사람마다 하나, look은 {char, hair} JSON
        CREATE TABLE IF NOT EXISTS interior_avatars (
            user_id    INTEGER PRIMARY KEY,
            look       TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        -- 인테리어 함께 보기 채팅 (도면마다 최근 것만 남김). name은 보낸 때의 이름
        CREATE TABLE IF NOT EXISTS interior_chat (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            plan_id    INTEGER NOT NULL,
            user_id    INTEGER,
            name       TEXT NOT NULL,
            text       TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_interior_chat_plan ON interior_chat(plan_id, id);
        -- 보낼 휴대폰 알림 (새 메모·체크리스트를 다 끝냄). 알림 스레드가 보내고 지움
        CREATE TABLE IF NOT EXISTS memo_outbox (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            memo_id    INTEGER NOT NULL,
            user_ids   TEXT NOT NULL,
            title      TEXT NOT NULL,
            body       TEXT NOT NULL,
            kind       TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS comic_progress (
            path       TEXT PRIMARY KEY,
            page       INTEGER NOT NULL,
            pages      INTEGER NOT NULL,
            updated_at TEXT NOT NULL
        );

        -- 카드 실적 (cards.py, /cards/): 가계부 계정마다 따로. aliases·tiers·benefits·excludes는 JSON
        CREATE TABLE IF NOT EXISTS cards (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id      INTEGER NOT NULL REFERENCES ledger_users(id) ON DELETE CASCADE,
            name         TEXT NOT NULL,
            color        TEXT NOT NULL DEFAULT '#1D3A8A',
            aliases      TEXT NOT NULL DEFAULT '[]',   -- 알림에서 이 카드로 볼 이름
            basis        TEXT NOT NULL DEFAULT 'prev', -- prev 전월 실적 · this 이번 달 실적
            start_day    INTEGER NOT NULL DEFAULT 1,   -- 실적 기간: 매달 이날부터 한 달
            mode         TEXT NOT NULL DEFAULT 'amount', -- amount 금액별 구간 · benefit 혜택별
            tiers        TEXT NOT NULL DEFAULT '[]',
            benefits     TEXT NOT NULL DEFAULT '[]',
            excludes     TEXT NOT NULL DEFAULT '[]',   -- 실적에서 뺄 가게
            exclude_words TEXT NOT NULL DEFAULT '[]',  -- 실적에서 뺄 글자 (알림 글 전체에서 찾음)
            minus_cancel INTEGER NOT NULL DEFAULT 1,   -- 취소는 실적에서 뺌
            skip_benefit INTEGER NOT NULL DEFAULT 0,   -- 혜택 가게 결제는 실적에서 뺌
            count_always INTEGER NOT NULL DEFAULT 0,   -- 전월 실적을 못 채워도 혜택을 셈 (basis 'prev'만)
            notice_only  INTEGER,                      -- 예전 '할인은 카드사 알림으로만 세기' (이제 안 씀)
            other_label  TEXT NOT NULL DEFAULT '',     -- 혜택 가게에 안 맞는 할인 알림을 모을 이름 (비우면 '그 밖에 받은 할인')
            bank_id      INTEGER,                      -- 카드값 결제 통장 (card_banks.id, NULL 안 정함)
            pay_day      INTEGER NOT NULL DEFAULT 0,   -- 결제일 (0 안 정함)
            bill_start   INTEGER NOT NULL DEFAULT 0,   -- 이용 기간 시작일 (0이면 결제일로 어림)
            bill_lag     INTEGER NOT NULL DEFAULT 1,   -- 이용 기간이 결제 달보다 몇 달 앞에서 시작하는지 (1 전달 · 2 전전달)
            position     INTEGER NOT NULL DEFAULT 0,
            created_at   TEXT NOT NULL,
            updated_at   TEXT NOT NULL
        );
        -- 카드 결제: 가계부 확인 대기함의 대표 알림을 옮겨 둠 (확정해 대기함에서 지워져도 남음). assigned: 직접 고른 카드
        -- (NULL 알림 이름대로, 0 카드 없음), excluded: 실적에서 빼기 (NULL 설정대로, 0 넣기, 1 빼기), discarded: 대기함에서 버림 (가계부에서만 빠지고 실적에는 셈)
        CREATE TABLE IF NOT EXISTS card_payments (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id    INTEGER NOT NULL REFERENCES ledger_users(id) ON DELETE CASCADE,
            inbox_id   INTEGER UNIQUE,
            amount     INTEGER NOT NULL,
            merchant   TEXT NOT NULL DEFAULT '',
            card       TEXT NOT NULL DEFAULT '',
            source     TEXT NOT NULL DEFAULT '',
            raw        TEXT NOT NULL DEFAULT '',
            used_on    TEXT NOT NULL,
            used_time  TEXT NOT NULL DEFAULT '',
            is_cancel  INTEGER NOT NULL DEFAULT 0,
            assigned   INTEGER,
            excluded   INTEGER,
            discarded  INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_card_payments_user ON card_payments(user_id, used_on);
        -- 카드값이 빠지는 통장 (사람마다, card_bills.py): 이름·색만 (계좌 번호·잔액은 두지 않음). cards.bank_id가 가리킴
        CREATE TABLE IF NOT EXISTS card_banks (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id    INTEGER NOT NULL REFERENCES ledger_users(id) ON DELETE CASCADE,
            name       TEXT NOT NULL,
            color      TEXT NOT NULL DEFAULT '#B45309',
            position   INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );
        -- 카드 청구서 알림 ('결제예정금액 812,300원', 가계부에는 넣지 않음): 카드는 cards.aliases로 붙이고 그 금액을 그 결제분 카드값으로
        CREATE TABLE IF NOT EXISTS card_bill_notices (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id    INTEGER NOT NULL REFERENCES ledger_users(id) ON DELETE CASCADE,
            amount     INTEGER NOT NULL,             -- 청구 금액
            card       TEXT NOT NULL DEFAULT '',
            source     TEXT NOT NULL DEFAULT '',     -- 보낸 앱 이름
            raw        TEXT NOT NULL DEFAULT '',
            pay_on     TEXT NOT NULL DEFAULT '',     -- 글에 적힌 결제일 (YYYY-MM-DD, 없으면 '')
            created_at TEXT NOT NULL,
            card_id    INTEGER,                      -- 지난 알림에서 고른 청구서: 고른 카드 (NULL이면 알림 속 카드 이름대로)
            picked     INTEGER NOT NULL DEFAULT 0    -- 지난 알림에서 고른 것 (그 결제분에서 알림보다 먼저)
        );
        CREATE INDEX IF NOT EXISTS idx_card_bill_notices_user ON card_bill_notices(user_id, created_at);
        -- 청구 금액 직접 넣기 (카드·결제 달마다): 청구서 알림이 안 오는 카드 등. 있으면 청구서 알림 금액 대신 이 금액
        CREATE TABLE IF NOT EXISTS card_bill_manual (
            card_id INTEGER NOT NULL REFERENCES cards(id) ON DELETE CASCADE,
            month   TEXT NOT NULL,   -- 결제(출금) 달 YYYY-MM
            amount  INTEGER NOT NULL,
            set_at  TEXT NOT NULL,
            PRIMARY KEY (card_id, month)
        );
        -- 청구서 알림 규칙 (카드 설정 > 청구서 알림 알아보기, card_bills.py): words(JSON 낱말들)가 모두 든 알림을 청구서로.
        -- amount_nth: 글 속 몇 번째 'N원'을 청구 금액으로 (0이면 '결제예정금액' 같은 이름 뒤, 없으면 첫 금액),
        -- card_id: 그 카드의 청구서로 (NULL이면 알림 속 카드 이름대로). 기본 낱말(ledger_parse.parse_bill)보다 먼저
        CREATE TABLE IF NOT EXISTS card_bill_rules (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     INTEGER NOT NULL REFERENCES ledger_users(id) ON DELETE CASCADE,
            words       TEXT NOT NULL,
            amount_nth  INTEGER NOT NULL DEFAULT 0,
            card_id     INTEGER REFERENCES cards(id) ON DELETE SET NULL,
            sample      TEXT NOT NULL DEFAULT '',
            hits        INTEGER NOT NULL DEFAULT 0,
            last_hit    TEXT,
            created_at  TEXT NOT NULL
        );
        -- 청구서 알림을 기본 낱말로도 알아볼지 (없으면 켬)
        CREATE TABLE IF NOT EXISTS card_bill_prefs (
            user_id  INTEGER PRIMARY KEY REFERENCES ledger_users(id) ON DELETE CASCADE,
            builtin  INTEGER NOT NULL DEFAULT 1
        );
        -- 카드 탭 설정 (사람마다): 결제 알림에 실적 한 줄 · 실적 채움 알림 · 홈 카드
        CREATE TABLE IF NOT EXISTS card_settings (
            user_id  INTEGER PRIMARY KEY REFERENCES ledger_users(id) ON DELETE CASCADE,
            line     INTEGER NOT NULL DEFAULT 1,
            goal     INTEGER NOT NULL DEFAULT 1,
            home     INTEGER NOT NULL DEFAULT 1,
            deadline INTEGER NOT NULL DEFAULT 1,  -- 실적 마감 알림 (마감 3일 전, 조금 모자랄 때)
            discount INTEGER NOT NULL DEFAULT 1   -- 할인 받음 알림 (카드사 할인 알림이 오면 바로)
        );
        -- 직접 넣은 사용금액 (카드·실적 기간마다): 넣은 때(set_at)까지의 결제 대신 이 금액을 실적으로 쓰고, 그 뒤에 들어온 결제만 더함
        CREATE TABLE IF NOT EXISTS card_manual (
            card_id INTEGER NOT NULL REFERENCES cards(id) ON DELETE CASCADE,
            period  TEXT NOT NULL,   -- 실적 기간 시작일 (YYYY-MM-DD)
            amount  INTEGER NOT NULL,
            set_at  TEXT NOT NULL,   -- 넣은 때 (card_payments.created_at과 같은 꼴)
            PRIMARY KEY (card_id, period)
        );
        -- 직접 넣은 받은 할인 (카드·실적 기간·혜택 이름마다): 넣은 때(set_at)까지 그 혜택으로 받은 할인. 그 뒤 결제의 할인만 어림해 더함
        CREATE TABLE IF NOT EXISTS card_benefit_manual (
            card_id INTEGER NOT NULL REFERENCES cards(id) ON DELETE CASCADE,
            period  TEXT NOT NULL,   -- 실적 기간 시작일 (YYYY-MM-DD)
            name    TEXT NOT NULL,   -- 혜택 이름 (cards.benefits의 name)
            amount  INTEGER NOT NULL,
            set_at  TEXT NOT NULL,
            PRIMARY KEY (card_id, period, name)
        );
        -- 카드사 할인 알림 (가계부에는 넣지 않음): 카드 탭에서 받은 할인으로 셈. 카드는 cards.aliases로, 혜택은 이용처로 붙임
        CREATE TABLE IF NOT EXISTS card_discounts (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id    INTEGER NOT NULL REFERENCES ledger_users(id) ON DELETE CASCADE,
            amount     INTEGER NOT NULL,             -- 받은 할인
            pay_amount INTEGER NOT NULL DEFAULT 0,   -- 할인받은 결제 금액 (알림에 없으면 0)
            merchant   TEXT NOT NULL DEFAULT '',
            card       TEXT NOT NULL DEFAULT '',
            source     TEXT NOT NULL DEFAULT '',     -- 보낸 앱 이름 (글에 카드 이름이 없을 때 카드 찾기에)
            raw        TEXT NOT NULL DEFAULT '',
            used_on    TEXT NOT NULL,                -- YYYY-MM-DD
            used_time  TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_card_discounts_user ON card_discounts(user_id, used_on);
        -- 실적 마감 알림을 보낸 카드·실적 기간 (기간마다 한 번)
        CREATE TABLE IF NOT EXISTS card_deadline_sent (
            card_id INTEGER NOT NULL REFERENCES cards(id) ON DELETE CASCADE,
            period  TEXT NOT NULL,   -- 실적 기간 시작일 (YYYY-MM-DD)
            sent_at TEXT NOT NULL,
            PRIMARY KEY (card_id, period)
        );

        -- (예전 '카드 혜택 한도' /card/의 기록. 메일 읽기는 그만두고 기록만 그대로 둠)
        -- 결제 안내 메일에서 읽은 결제. benefit_id가 비어 있으면 한도에서 차감하지 않은 결제
        CREATE TABLE IF NOT EXISTS card_mail_payments (
            approval_no TEXT PRIMARY KEY,
            paid_at     TEXT NOT NULL,
            place       TEXT NOT NULL,
            amount      INTEGER NOT NULL,
            benefit_id  INTEGER REFERENCES card_benefits(id) ON DELETE SET NULL
        );
        CREATE INDEX IF NOT EXISTS idx_card_mail_payments_paid_at ON card_mail_payments(paid_at);
        CREATE INDEX IF NOT EXISTS idx_card_mail_payments_benefit ON card_mail_payments(benefit_id);

        -- 아파트 실거래가: 관심 단지 (apt_store.py). lawd_cd는 시군구 코드(법정동 코드 앞 5자리), apt_seq는 단지 일련번호,
        -- area는 볼 전용면적(㎡ 반올림, 비어 있으면 모든 면적), synced_at이 비어 있으면 아직 지난 거래를 채우지 않은 단지
        CREATE TABLE IF NOT EXISTS apt_watches (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            lawd_cd    TEXT NOT NULL,
            apt_seq    TEXT NOT NULL,
            apt_name   TEXT NOT NULL,
            umd_name   TEXT NOT NULL DEFAULT '',
            area       INTEGER,
            alert      INTEGER NOT NULL DEFAULT 1,   -- 새 거래 텔레그램 알림
            position   INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            synced_at  TEXT
        );
        -- 관심 단지의 매매 거래 (모든 면적). amount는 만원, backfill은 처음 채운 지난 거래(새 거래 표시·알림 없음)
        CREATE TABLE IF NOT EXISTS apt_trades (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            lawd_cd       TEXT NOT NULL,
            apt_seq       TEXT NOT NULL,
            apt_name      TEXT NOT NULL,
            umd_name      TEXT NOT NULL DEFAULT '',
            area          REAL NOT NULL,
            floor         INTEGER NOT NULL DEFAULT 0,
            amount        INTEGER NOT NULL,
            deal_date     TEXT NOT NULL,              -- 계약일 'YYYY-MM-DD'
            build_year    INTEGER,
            canceled      INTEGER NOT NULL DEFAULT 0, -- 계약 해제(취소)된 거래
            cancel_date   TEXT,
            dealing       TEXT NOT NULL DEFAULT '',   -- 거래 유형 (중개거래·직거래)
            backfill      INTEGER NOT NULL DEFAULT 0,
            first_seen_at TEXT NOT NULL,
            UNIQUE (lawd_cd, apt_seq, area, floor, deal_date, amount)
        );
        CREATE INDEX IF NOT EXISTS idx_apt_trades_complex ON apt_trades(lawd_cd, apt_seq, deal_date);

        -- 오늘의 밈 (memes.py): 모은 제목. source는 'dcbest'(디시 실시간 베스트)·'gtrend'(구글 트렌드 한국 급상승 검색어),
        -- post_key는 그 안에서 겹치지 않는 값(디시 글 번호, 트렌드는 '날짜|검색어'), board는 실베 제목 앞 [갤러리 약칭],
        -- day는 글 쓴(트렌드는 뜬) 한국 날짜 'YYYY-MM-DD'. 오래된 줄은 memes.py가 지움
        CREATE TABLE IF NOT EXISTS meme_titles (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            source       TEXT NOT NULL,
            post_key     TEXT NOT NULL,
            title        TEXT NOT NULL,
            board        TEXT NOT NULL DEFAULT '',
            author       TEXT NOT NULL DEFAULT '',
            link         TEXT NOT NULL DEFAULT '',
            day          TEXT NOT NULL,
            posted_at    TEXT NOT NULL,
            collected_at TEXT NOT NULL,
            category     TEXT NOT NULL DEFAULT '',
            votes        INTEGER,   -- 목록에서 본 추천·댓글 수 (다시 볼 때마다 새 수로. NULL이면 모름)
            comments     INTEGER,
            UNIQUE (source, post_key)
        );
        CREATE INDEX IF NOT EXISTS idx_meme_titles_day ON meme_titles(day);
        CREATE INDEX IF NOT EXISTS idx_meme_titles_link ON meme_titles(link);
        -- 커뮤니티 베스트 (community.py): 관리자가 켜고 끈 곳과 직접 더한 디시 갤러리(gallery가 있는 줄).
        -- min_votes는 이만큼 추천받은 글부터, in_memes면 기록이 쌓인 뒤 밈 계산에도 넣음, blocked는 사이트가 거절해 저절로 끈 이유
        CREATE TABLE IF NOT EXISTS community_sources (
            key        TEXT PRIMARY KEY,
            enabled    INTEGER NOT NULL DEFAULT 1,
            name       TEXT NOT NULL DEFAULT '',
            gallery    TEXT NOT NULL DEFAULT '',
            path       TEXT NOT NULL DEFAULT '',
            min_votes  INTEGER NOT NULL DEFAULT 0,
            in_memes   INTEGER NOT NULL DEFAULT 0,
            blocked    TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        );
        -- 커뮤니티 베스트에서 회원마다 읽은 글·보관한 글 (글 주소로). 보관한 글은 모은 제목을 지운 뒤에도 남게 제목을 함께 둠
        CREATE TABLE IF NOT EXISTS community_marks (
            user_id   INTEGER NOT NULL REFERENCES ledger_users(id) ON DELETE CASCADE,
            link      TEXT NOT NULL,
            title     TEXT NOT NULL DEFAULT '',
            tag       TEXT NOT NULL DEFAULT '',
            posted_at TEXT NOT NULL DEFAULT '',
            read_at   TEXT,
            saved_at  TEXT,
            PRIMARY KEY (user_id, link)
        );
        -- 밈 뜻 풀이 (memes.py, Gemini): 말마다 한 줄. kind는 'meme'(밈·유행어)·'issue'(뉴스·사건 화제)·'other',
        -- sure가 0이면 제목만 보고 짐작한 풀이. asked_at이 오래되면 다시 물음
        CREATE TABLE IF NOT EXISTS meme_notes (
            term     TEXT PRIMARY KEY,
            kind     TEXT NOT NULL,
            meaning  TEXT NOT NULL DEFAULT '',
            origin   TEXT NOT NULL DEFAULT '',
            sure     INTEGER NOT NULL DEFAULT 1,
            model    TEXT NOT NULL DEFAULT '',
            asked_at TEXT NOT NULL
        );

        -- 주식 (stocks.py): 토스증권이 아닌 다른 증권사의 보유 주식을 직접 넣은 것. 현재가는 토스증권 API로 받음.
        -- symbol: 국내 6자리 종목코드·미국 티커, currency: KRW·USD, avg_price: 그 통화의 평균 단가
        -- 주식 자산 추이: 하루 한 줄 (그날 마지막으로 본 값으로 덮어씀, day는 한국 날짜 'YYYY-MM-DD').
        -- 금액은 원화 환산, cash는 토스 예수금(원화), items_json은 종목별 [{key, name, value, pl}] (나중에 종목별·비중 추이용)
        CREATE TABLE IF NOT EXISTS stock_history (
            user_id    INTEGER NOT NULL,           -- 주식 주인 (회원마다 따로, _split_stocks_by_user)
            day        TEXT NOT NULL,
            value      REAL NOT NULL,
            purchase   REAL NOT NULL,
            pl         REAL NOT NULL,
            day_pl     REAL NOT NULL,
            cash       REAL,
            rate       REAL,
            items_json TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            PRIMARY KEY (user_id, day)
        );

        -- 기록 전 어림 (stocks.estimate_history): 첫 기록 날(until) 전 1년, 지금 보유 수량 × 그날 종가. 모양은 stock_history와 같음
        CREATE TABLE IF NOT EXISTS stock_history_est (
            user_id    INTEGER NOT NULL,
            day        TEXT NOT NULL,
            value      REAL NOT NULL,
            purchase   REAL NOT NULL,
            pl         REAL NOT NULL,
            items_json TEXT NOT NULL,
            PRIMARY KEY (user_id, day)
        );

        -- 직접 넣은 종목 (회원마다 따로: user_id)
        CREATE TABLE IF NOT EXISTS stock_manual (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id    INTEGER,
            broker     TEXT NOT NULL,
            symbol     TEXT NOT NULL,
            name       TEXT NOT NULL,
            market     TEXT NOT NULL DEFAULT '',
            currency   TEXT NOT NULL,
            quantity   REAL NOT NULL,
            avg_price  REAL NOT NULL,
            memo       TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        -- 주식 관심 종목 (회원마다, pos 순서)
        CREATE TABLE IF NOT EXISTS stock_watch (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id    INTEGER NOT NULL,
            symbol     TEXT NOT NULL,
            name       TEXT NOT NULL,
            market     TEXT NOT NULL DEFAULT '',
            currency   TEXT NOT NULL,
            pos        INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            UNIQUE(user_id, symbol)
        );

        -- 노래 녹음 (karaoke.py, /karaoke/, 가계부 관리자만): 한 번 갈 때(세션) 끊지 않고 녹음한 파일 하나와 곡 경계(start, 초).
        -- client_id는 휴대폰이 녹음마다 만든 이름 (끊긴 올리기를 이어서 받을 때). status: uploading → processing → ready
        CREATE TABLE IF NOT EXISTS karaoke_sessions (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            client_id  TEXT NOT NULL UNIQUE,
            user_id    INTEGER NOT NULL,
            title      TEXT NOT NULL DEFAULT '',
            started_at TEXT NOT NULL,
            duration   REAL NOT NULL DEFAULT 0,
            size       INTEGER NOT NULL DEFAULT 0,
            status     TEXT NOT NULL DEFAULT 'uploading',
            ext        TEXT NOT NULL DEFAULT 'aac',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS karaoke_songs (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id INTEGER NOT NULL,
            start      REAL NOT NULL,
            title      TEXT NOT NULL DEFAULT '',
            favorite   INTEGER NOT NULL DEFAULT 0,
            fav_at     TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_karaoke_songs_session ON karaoke_songs(session_id);
        -- 빼낸 구간 (잡담·마이크 테스트 등): 원본은 그대로, 재생·곡 길이·곡 내려받기에서만 건너뜀
        CREATE TABLE IF NOT EXISTS karaoke_cuts (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id INTEGER NOT NULL,
            start      REAL NOT NULL,
            end        REAL NOT NULL,
            label      TEXT NOT NULL DEFAULT ''
        );
        CREATE INDEX IF NOT EXISTS idx_karaoke_cuts_session ON karaoke_cuts(session_id);
        -- 노래 녹음을 NAS music/녹음 폴더에 곡마다 만들어 둔 파일 (karaoke.py export): 곡을 고치면 다시 만듦, 곡이 없어지면 지움
        CREATE TABLE IF NOT EXISTS karaoke_exports (
            song_id    INTEGER PRIMARY KEY,
            session_id INTEGER NOT NULL,
            file       TEXT NOT NULL,
            key        TEXT NOT NULL DEFAULT ''
        );
    """)

def _now():
    return datetime.now().strftime('%Y-%m-%d %H:%M:%S')

def _get_meta(conn, key):
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return row['value'] if row else None

def _set_meta(conn, key, value):
    conn.execute("INSERT INTO meta(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, str(value)))

def _read_legacy_json(path):
    if not os.path.exists(path):
        return None
    try:
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        log_msg(f"[DB] 기존 JSON 읽기 실패로 이전 건너뜀: {os.path.basename(path)} ({e})", "ERROR")
        return None

def _mark_legacy_migrated(path):
    """이전이 끝난 JSON 파일은 지우지 않고 이름만 바꿔 백업으로 보존"""
    if os.path.exists(path):
        try:
            os.replace(path, f"{path}.migrated")
        except OSError as e:
            log_msg(f"[DB] 이전 완료 파일 이름 변경 실패: {os.path.basename(path)} ({e})", "WARN")

def _migrate_legacy_files(conn):
    """기존 JSON 저장 방식(keywords_config / board_config / board_data_backup)의 데이터를 DB로 1회 이전"""
    from sanitize import sanitize_lines

    keywords_data = _read_legacy_json(KEYWORDS_FILE)
    if keywords_data is None:
        log_msg("[DB] 기존 키워드 파일 없음 → 환경변수로 초기 키워드 구성")
        keywords_data = {}
        for board in BOARD_MAP.keys():
            env_str = os.environ.get(f'KEYWORDS_{board.upper()}', '')
            if board == 'car' and not env_str:
                env_str = os.environ.get('KEYWORDS', '')
            keywords_data[board] = [k.strip() for k in env_str.split(',') if k.strip()]
    for board, keywords in keywords_data.items():
        for keyword in keywords:
            conn.execute("INSERT OR IGNORE INTO keywords(board, keyword) VALUES(?, ?)", (board, keyword))

    board_cfg = _read_legacy_json(BOARD_CONFIG_FILE) or {}
    for board, cfg in board_cfg.items():
        conn.execute(
            "INSERT OR REPLACE INTO board_config(board, alert, video_alert) VALUES(?, ?, ?)",
            (board, int(cfg.get('alert', True)), int(cfg.get('video_alert', True)))
        )

    backup = _read_legacy_json(JSON_BACKUP_FILE) or {}
    post_count = 0
    for combined_key, posts in backup.items():
        if '::' not in combined_key:
            continue
        board, keyword = combined_key.split('::', 1)
        # 목록은 최신순이므로 오래된 글부터 넣어야 rowid 순서가 수집 순서와 일치
        for post in reversed(posts):
            if not post.get('id'):
                continue
            post['content'] = sanitize_lines(post.get('content', []))
            for comment in post.get('comments', []):
                comment['content'] = sanitize_lines(comment.get('content', []))
            _upsert_post(conn, post)
            if post.get('is_deleted'):
                conn.execute("UPDATE posts SET is_deleted = 1 WHERE id = ?", (str(post['id']),))
            _link_keyword_post(conn, board, keyword, post['id'], post.get('is_new', False))
            post_count += 1

    # 이미 삭제된 키워드의 잔여 백업 데이터는 이전하지 않음
    conn.execute("DELETE FROM keyword_posts WHERE (board, keyword) NOT IN (SELECT board, keyword FROM keywords)")
    conn.execute("DELETE FROM posts WHERE id NOT IN (SELECT post_id FROM keyword_posts)")

    log_msg(f"[DB] 기존 JSON 데이터 이전 완료: 키워드 {sum(len(v) for v in keywords_data.values())}개, 글 연결 {post_count}건")
    return [KEYWORDS_FILE, BOARD_CONFIG_FILE, JSON_BACKUP_FILE]

def _add_missing_columns(conn):
    """이미 만들어진 DB에 나중에 추가된 컬럼을 보충"""
    # 게시판 손님: 이름으로 로그인하던 첫 모양 → 아이디(login_id)로 로그인, 가입할 때 남긴 한마디(note)
    board_user_cols = {row['name'] for row in conn.execute("PRAGMA table_info(board_users)")}
    if board_user_cols and 'login_id' not in board_user_cols:
        conn.execute("ALTER TABLE board_users ADD COLUMN login_id TEXT")
        conn.execute("UPDATE board_users SET login_id = 'user' || id")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_board_users_login_id ON board_users(login_id)")
    if board_user_cols and 'note' not in board_user_cols:
        conn.execute("ALTER TABLE board_users ADD COLUMN note TEXT NOT NULL DEFAULT ''")
    # 게임 '서고의 밤': 스테이지·캐릭터·해금 (예전 판은 모두 큰 서고. 보스 셋을 다 잠재웠으면 마지막 보스도 잠재운 것)
    seogo_cols = {row['name'] for row in conn.execute("PRAGMA table_info(seogo_saves)")}
    for name in ('opened', 'closet'):
        if name not in seogo_cols:
            conn.execute(f"ALTER TABLE seogo_saves ADD COLUMN {name} TEXT NOT NULL DEFAULT '{{}}'")
    seogo_cols = {row['name'] for row in conn.execute("PRAGMA table_info(seogo_scores)")}
    for name, ddl in (('stage', "TEXT NOT NULL DEFAULT 'lib'"), ('hero', "TEXT NOT NULL DEFAULT 'lib'"), ('beat', 'INTEGER NOT NULL DEFAULT 0'),
                      ('evos', 'INTEGER NOT NULL DEFAULT 0'), ('chests', 'INTEGER NOT NULL DEFAULT 0'), ('deep', 'INTEGER NOT NULL DEFAULT 0'), ('over', 'INTEGER NOT NULL DEFAULT 0')):
        if name not in seogo_cols:
            conn.execute(f"ALTER TABLE seogo_scores ADD COLUMN {name} {ddl}")
            if name == 'beat':
                conn.execute("UPDATE seogo_scores SET beat = 1 WHERE bosses >= 3")
    # 로컬 AI: 대화에 붙인 문서
    if 'docs_json' not in {row['name'] for row in conn.execute("PRAGMA table_info(localai_messages)")}:
        conn.execute("ALTER TABLE localai_messages ADD COLUMN docs_json TEXT NOT NULL DEFAULT '[]'")
    # 노래 녹음: kind 'app'(앱으로 녹음) · 'folder'(music/녹음 폴더의 파일을 날짜별로 묶음), 폴더 곡의 파일 이름·길이·바뀜 표시
    karaoke_cols = {row['name'] for row in conn.execute("PRAGMA table_info(karaoke_sessions)")}
    if karaoke_cols and 'kind' not in karaoke_cols:
        conn.execute("ALTER TABLE karaoke_sessions ADD COLUMN kind TEXT NOT NULL DEFAULT 'app'")
    song_cols = {row['name'] for row in conn.execute("PRAGMA table_info(karaoke_songs)")}
    for name, ddl in (('file', "TEXT NOT NULL DEFAULT ''"), ('dur', 'REAL NOT NULL DEFAULT 0'), ('fkey', "TEXT NOT NULL DEFAULT ''")):
        if song_cols and name not in song_cols:
            conn.execute(f"ALTER TABLE karaoke_songs ADD COLUMN {name} {ddl}")
    # 하나로 합친 계정 (accounts.py): 아이디·가입 한마디·'같은 사람?' 표시·관리자 권한을 받은 회원·가입한 페이지의 기능
    ledger_user_cols = {row['name'] for row in conn.execute("PRAGMA table_info(ledger_users)")}
    for name, ddl in (('login_id', 'TEXT'), ('note', "TEXT NOT NULL DEFAULT ''"), ('same_as', 'INTEGER'),
                      ('is_manager', 'INTEGER NOT NULL DEFAULT 0'), ('signup_feature', "TEXT NOT NULL DEFAULT ''")):
        if name not in ledger_user_cols:
            conn.execute(f"ALTER TABLE ledger_users ADD COLUMN {name} {ddl}")
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_ledger_users_login_id ON ledger_users(login_id)")
    if 'icon' not in {row['name'] for row in conn.execute("PRAGMA table_info(ledger_categories)")}:
        conn.execute("ALTER TABLE ledger_categories ADD COLUMN icon TEXT NOT NULL DEFAULT ''")
        log_msg("[DB] ledger_categories.icon 컬럼 추가")
    if 'recurring_id' not in {row['name'] for row in conn.execute("PRAGMA table_info(ledger_entries)")}:
        # 매달 반복 결제가 넣은 기록 (ledger_recurring.id, 반복을 지우면 NULL)
        conn.execute("ALTER TABLE ledger_entries ADD COLUMN recurring_id INTEGER")
        log_msg("[DB] ledger_entries.recurring_id 컬럼 추가")
    notice_cols = {row['name'] for row in conn.execute("PRAGMA table_info(ledger_entry_notices)")}
    for name, ddl in (('base', 'INTEGER NOT NULL DEFAULT 0'), ('merchant', "TEXT NOT NULL DEFAULT ''"), ('card', "TEXT NOT NULL DEFAULT ''"),
                      ('used_on', "TEXT NOT NULL DEFAULT ''"), ('used_time', "TEXT NOT NULL DEFAULT ''"), ('pay_id', 'INTEGER')):
        if name not in notice_cols:
            conn.execute(f"ALTER TABLE ledger_entry_notices ADD COLUMN {name} {ddl}")
            log_msg(f"[DB] ledger_entry_notices.{name} 컬럼 추가")
    if 'installments' not in {row['name'] for row in conn.execute("PRAGMA table_info(ledger_entries)")}:
        # 할부 개월 (1 = 일시불). 금액은 전체 금액 그대로, '할부 나눠 보기'를 켜면 달마다 나눠 보임 (ledger._split_installments)
        conn.execute("ALTER TABLE ledger_entries ADD COLUMN installments INTEGER NOT NULL DEFAULT 1")
        log_msg("[DB] ledger_entries.installments 컬럼 추가")
    # 오늘의 밈 유튜브 분류 번호(categoryId): 커뮤니티 베스트의 분류 필터
    if 'category' not in {row['name'] for row in conn.execute("PRAGMA table_info(meme_titles)")}:
        conn.execute("ALTER TABLE meme_titles ADD COLUMN category TEXT NOT NULL DEFAULT ''")
    # 커뮤니티 베스트의 인기순 (community.py): 목록에서 본 추천·댓글 수
    title_cols = {row['name'] for row in conn.execute("PRAGMA table_info(meme_titles)")}
    for name in ('votes', 'comments'):
        if name not in title_cols:
            conn.execute(f"ALTER TABLE meme_titles ADD COLUMN {name} INTEGER")
    if 'discarded_at' not in {row['name'] for row in conn.execute("PRAGMA table_info(ledger_inbox)")}:
        conn.execute("ALTER TABLE ledger_inbox ADD COLUMN discarded_at TEXT")
        log_msg("[DB] ledger_inbox.discarded_at 컬럼 추가")
    inbox_cols = {row['name'] for row in conn.execute("PRAGMA table_info(ledger_inbox)")}
    # 같은 결제 묶기 (ledger.py): source 보낸 곳(네이버페이·삼성카드 등), merged_into 묶인 알림이면 대표 알림 ID,
    # based_on 대표 알림의 내용(가게·카드·시각)을 가져온 묶인 알림 ID (NULL이면 대표 알림 자기 내용)
    # 다른 사람에게 보내기 (ledger.send_item): sent_by 받은 알림이면 보낸 사람 ID, sent_to 보내고 버린 알림이면 받은 사람 ID
    # 같이 보내기 (ledger_send_rules share): pair_id 다른 사람 대기함에 같이 넣은 짝 결제(대표 알림) ID, 짝이 먼저 확정해 빠지면
    # taken_by 확정한 사람 ID (버린 알림으로), taken_seen 그 사실을 대기함에서 봤는지
    for name, ddl in (('source', "TEXT NOT NULL DEFAULT ''"), ('merged_into', 'INTEGER'), ('based_on', 'INTEGER'),
                      ('sent_by', 'INTEGER'), ('sent_to', 'INTEGER'), ('pair_id', 'INTEGER'), ('taken_by', 'INTEGER'),
                      ('taken_seen', 'INTEGER NOT NULL DEFAULT 0')):
        if name not in inbox_cols:
            conn.execute(f"ALTER TABLE ledger_inbox ADD COLUMN {name} {ddl}")
            log_msg(f"[DB] ledger_inbox.{name} 컬럼 추가")
    if 'original' not in {row['name'] for row in conn.execute("PRAGMA table_info(ledger_merchant_names)")}:
        conn.execute("ALTER TABLE ledger_merchant_names ADD COLUMN original TEXT NOT NULL DEFAULT ''")
        log_msg("[DB] ledger_merchant_names.original 컬럼 추가")
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'ledger_merchant_alias'").fetchone():
        # 고친 가게 이름 하나만 기억하던 표 → 여러 이름·분류를 기억하는 ledger_merchant_names로 (한 번 확정한 것으로)
        conn.execute("""INSERT OR IGNORE INTO ledger_merchant_names(key, name, uses, seq, updated_at, original)
                        SELECT key, name, 1, rowid, updated_at, original FROM ledger_merchant_alias""")
        conn.execute("DROP TABLE ledger_merchant_alias")
        log_msg("[DB] ledger_merchant_alias → ledger_merchant_names")
    if 'kind' not in {row['name'] for row in conn.execute("PRAGMA table_info(ledger_categories)")}:
        # 가계부 수입: 그전까지의 분류는 모두 지출
        conn.execute("ALTER TABLE ledger_categories ADD COLUMN kind TEXT NOT NULL DEFAULT 'expense'")
        log_msg("[DB] ledger_categories.kind 컬럼 추가")
    recurring_cols = {row['name'] for row in conn.execute("PRAGMA table_info(ledger_recurring)")}
    if 'at' not in recurring_cols:
        conn.execute("ALTER TABLE ledger_recurring ADD COLUMN at TEXT NOT NULL DEFAULT '00:00'")
        log_msg("[DB] ledger_recurring.at 컬럼 추가")
    if 'skip_off' not in recurring_cols:
        # 이미 있던 반복은 지출만 켬 (월급 같은 수입은 그날 그대로). 분류의 kind를 읽으므로 그 칸을 더한 뒤에
        conn.execute("ALTER TABLE ledger_recurring ADD COLUMN skip_off INTEGER NOT NULL DEFAULT 0")
        with conn:   # 바로 끝냄 (쓰기 잠금을 뒤의 일까지 쥐고 있지 않게)
            conn.execute("UPDATE ledger_recurring SET skip_off = 1 WHERE category_id IN (SELECT id FROM ledger_categories WHERE kind = 'expense')")
        log_msg("[DB] ledger_recurring.skip_off 컬럼 추가")
    if 'pos' not in {row['name'] for row in conn.execute("PRAGMA table_info(fuel_spots)")}:
        # 주유비 자주 가는 곳의 순서 (fuel.arrange)
        conn.execute("ALTER TABLE fuel_spots ADD COLUMN pos INTEGER NOT NULL DEFAULT 0")
        log_msg("[DB] fuel_spots.pos 컬럼 추가")
    push_columns = {row['name'] for row in conn.execute("PRAGMA table_info(duty_push_tokens)")}
    # memo: 0 끔, 1 켬(앱 1.37부터, 데이터 알림을 앱이 띄움), 2 예전 앱(1.36까지, 시스템이 띄우는 알림으로 보냄)
    # bar: 메모 알림바 고정을 새로 읽으라는 데이터 알림을 받을지 (앱 1.48부터 1, 예전 앱은 빈 알림을 띄워 0)
    # signup: 회원가입 알림을 앱이 '허락' 단추를 붙여 띄울 수 있는지 (앱 1.78부터 1, signup_push.py)
    for name, default in (('duty', 1), ('ledger', 0), ('memo', 2), ('bar', 0), ('signup', 0)):
        if name not in push_columns:
            # 휴대폰 알림 종류 (앱 1.14부터 고름). 그전 앱은 근무표만
            conn.execute(f"ALTER TABLE duty_push_tokens ADD COLUMN {name} INTEGER NOT NULL DEFAULT {default}")
            log_msg(f"[DB] duty_push_tokens.{name} 컬럼 추가")
    card_cols = {row['name'] for row in conn.execute("PRAGMA table_info(cards)")}
    if card_cols and 'count_always' not in card_cols:
        # 전월 실적을 못 채워도 혜택 세기 (꺼진 채로 시작)
        conn.execute("ALTER TABLE cards ADD COLUMN count_always INTEGER NOT NULL DEFAULT 0")
        log_msg("[DB] cards.count_always 컬럼 추가")
    if card_cols and 'notice_only' not in card_cols:
        # 할인은 카드사 알림으로만 세기 (NULL: 할인 알림이 온 카드만 켠 채로) · 혜택에 안 맞는 알림을 모을 이름
        conn.execute("ALTER TABLE cards ADD COLUMN notice_only INTEGER")
        conn.execute("ALTER TABLE cards ADD COLUMN other_label TEXT NOT NULL DEFAULT ''")
        log_msg("[DB] cards.notice_only · other_label 컬럼 추가")
    if card_cols and 'exclude_words' not in card_cols:
        # 실적에서 뺄 글자: 결제 알림 글 전체에서 찾아 그 글자가 든 결제를 실적에서 뺌 (빈 목록으로 시작)
        conn.execute("ALTER TABLE cards ADD COLUMN exclude_words TEXT NOT NULL DEFAULT '[]'")
        log_msg("[DB] cards.exclude_words 컬럼 추가")
    if card_cols and 'pay_day' not in card_cols:
        # 카드값 결제 (card_bills.py): 결제 통장(card_banks.id, NULL 안 정함) · 결제일(0 안 정함) ·
        # 이용 기간 시작일(0이면 결제일로 어림)과 몇 달 전부터(1 전달 · 2 전전달)
        conn.execute("ALTER TABLE cards ADD COLUMN bank_id INTEGER REFERENCES card_banks(id) ON DELETE SET NULL")
        conn.execute("ALTER TABLE cards ADD COLUMN pay_day INTEGER NOT NULL DEFAULT 0")
        conn.execute("ALTER TABLE cards ADD COLUMN bill_start INTEGER NOT NULL DEFAULT 0")
        conn.execute("ALTER TABLE cards ADD COLUMN bill_lag INTEGER NOT NULL DEFAULT 1")
        log_msg("[DB] cards.bank_id · pay_day · bill_start · bill_lag 컬럼 추가")
    bill_cols = {row['name'] for row in conn.execute("PRAGMA table_info(card_bill_notices)")}
    if bill_cols and 'picked' not in bill_cols:
        # 지난 알림에서 청구서 고르기 (card_bills.pick): 고른 카드 · 고른 것
        conn.execute("ALTER TABLE card_bill_notices ADD COLUMN card_id INTEGER")
        conn.execute("ALTER TABLE card_bill_notices ADD COLUMN picked INTEGER NOT NULL DEFAULT 0")
        log_msg("[DB] card_bill_notices.card_id · picked 컬럼 추가")
    card_set_cols = {row['name'] for row in conn.execute("PRAGMA table_info(card_settings)")}
    if card_set_cols and 'deadline' not in card_set_cols:
        # 카드 실적 마감 알림 (켜 둔 채로 시작)
        conn.execute("ALTER TABLE card_settings ADD COLUMN deadline INTEGER NOT NULL DEFAULT 1")
        log_msg("[DB] card_settings.deadline 컬럼 추가")
    if card_set_cols and 'discount' not in card_set_cols:
        # 할인 받음 알림 (켜 둔 채로 시작)
        conn.execute("ALTER TABLE card_settings ADD COLUMN discount INTEGER NOT NULL DEFAULT 1")
        log_msg("[DB] card_settings.discount 컬럼 추가")
    if 'alerts' not in {row['name'] for row in conn.execute("PRAGMA table_info(memos)")}:
        # 메모 알림: 시간(remind_at)보다 몇 분 먼저 알릴지 ('0,30', ''이면 알림 없음). 그전 메모는 정시
        conn.execute("ALTER TABLE memos ADD COLUMN alerts TEXT NOT NULL DEFAULT '0'")
        log_msg("[DB] memos.alerts 컬럼 추가")
    memo_columns = {row['name'] for row in conn.execute("PRAGMA table_info(memos)")}
    if 'bar' not in memo_columns:
        # 알림바 고정 (모두에게): 켠 메모는 볼 수 있는 사람 모두의 휴대폰 알림바에 (앱 1.48부터). bar_by: 고정한 사람
        conn.execute("ALTER TABLE memos ADD COLUMN bar INTEGER NOT NULL DEFAULT 0")
        conn.execute("ALTER TABLE memos ADD COLUMN bar_by INTEGER REFERENCES ledger_users(id) ON DELETE SET NULL")
        log_msg("[DB] memos.bar·bar_by 컬럼 추가")
    for table in ('ledger_photos', 'memo_photos'):
        if 'orig_name' not in {row['name'] for row in conn.execute(f"PRAGMA table_info({table})")}:
            # 사진 원본 (photo_store.py): 그전 사진은 원본이 없어 NULL
            conn.execute(f"ALTER TABLE {table} ADD COLUMN orig_name TEXT")
            conn.execute(f"ALTER TABLE {table} ADD COLUMN orig_type TEXT")
            conn.execute(f"ALTER TABLE {table} ADD COLUMN orig_size INTEGER")
            log_msg(f"[DB] {table}.orig_name·orig_type·orig_size 컬럼 추가")
    if 'found_ids' not in {row['name'] for row in conn.execute("PRAGMA table_info(fm_seen)")}:
        conn.execute("ALTER TABLE fm_seen ADD COLUMN found_ids TEXT NOT NULL DEFAULT '[]'")
        log_msg("[DB] fm_seen.found_ids 컬럼 추가")
    if 'fm_position' not in {row['name'] for row in conn.execute("PRAGMA table_info(keyword_groups)")}:
        # FM키워드 화면의 카드 순서 (사이드바 순서와 따로). 0이면 아직 정하지 않음 → 정한 카드 뒤에 사이드바 순서로
        conn.execute("ALTER TABLE keyword_groups ADD COLUMN fm_position INTEGER NOT NULL DEFAULT 0")
        log_msg("[DB] keyword_groups.fm_position 컬럼 추가")
    if 'last_opened' not in {row['name'] for row in conn.execute("PRAGMA table_info(fm_links)")}:
        conn.execute("ALTER TABLE fm_links ADD COLUMN last_opened TEXT")
        log_msg("[DB] fm_links.last_opened 컬럼 추가")
    columns = {row['name'] for row in conn.execute("PRAGMA table_info(posts)")}
    if 'list_comment_count' not in columns:
        # 목록 페이지에 표시된 댓글 수. 이 값이 바뀐 글만 상세 페이지를 다시 열어 댓글을 갱신함
        conn.execute("ALTER TABLE posts ADD COLUMN list_comment_count INTEGER")
        log_msg("[DB] posts.list_comment_count 컬럼 추가")
    if 'all_comment_pages' not in columns:
        # 댓글이 여러 페이지인 글의 모든 페이지를 읽어 저장했는지 (_upsert_post 참고)
        conn.execute("ALTER TABLE posts ADD COLUMN all_comment_pages INTEGER NOT NULL DEFAULT 0")
        log_msg("[DB] posts.all_comment_pages 컬럼 추가")
    if 'content_json' in columns and 'search_text' not in columns:
        # 제목·본문·댓글의 태그를 뺀 텍스트 (대시보드 검색용)
        conn.execute("ALTER TABLE posts ADD COLUMN search_text TEXT")
        log_msg("[DB] posts.search_text 컬럼 추가")
    if 'content_json' in {row['name'] for row in conn.execute("PRAGMA table_info(posts)")}:
        _split_posts(conn)
    post_columns = {row['name'] for row in conn.execute("PRAGMA table_info(posts)")}
    for name in ('image_count', 'video_count'):
        if name not in post_columns:
            # 모아보기를 글이 아닌 이미지·동영상 개수로 나누려고 글마다 개수를 둠 (본문을 읽지 않고 페이지를 정함)
            conn.execute(f"ALTER TABLE posts ADD COLUMN {name} INTEGER NOT NULL DEFAULT 0")
            log_msg(f"[DB] posts.{name} 컬럼 추가")
    read_columns = {row['name'] for row in conn.execute("PRAGMA table_info(read_posts)")}
    if 'first_read_at' not in read_columns:
        # 다시 읽으면 read_at이 갱신되어, '안 읽은 글' 보기(연 시각 이후 읽은 글 포함)에 이미 읽은 글이 섞이던 문제
        with conn:
            conn.execute("ALTER TABLE read_posts ADD COLUMN first_read_at TEXT")
            conn.execute("UPDATE read_posts SET first_read_at = read_at")
        log_msg("[DB] read_posts.first_read_at 컬럼 추가")
    if 'checked_at' not in {row['name'] for row in conn.execute("PRAGMA table_info(saved_posts)")}:
        conn.execute("ALTER TABLE saved_posts ADD COLUMN checked_at TEXT")
        log_msg("[DB] saved_posts.checked_at 컬럼 추가")
    if 'paused' not in {row['name'] for row in conn.execute("PRAGMA table_info(keywords)")}:
        conn.execute("ALTER TABLE keywords ADD COLUMN paused INTEGER NOT NULL DEFAULT 0")
        log_msg("[DB] keywords.paused 컬럼 추가")
    group_columns = {row['name'] for row in conn.execute("PRAGMA table_info(keyword_groups)")}
    if 'alert' not in group_columns:
        # 알림을 게시판별로 설정. 초기값은 등록 키워드 카테고리의 예전 알림 설정 (하나라도 켜져 있으면 켬)
        with conn:
            for column in ('alert', 'video_alert'):
                conn.execute(f"ALTER TABLE keyword_groups ADD COLUMN {column} INTEGER NOT NULL DEFAULT 1")
                conn.execute(f"""
                    UPDATE keyword_groups SET {column} = COALESCE((
                        SELECT MAX(bc.{column}) FROM keyword_group_members m
                        JOIN board_config bc ON bc.board = m.board WHERE m.group_id = keyword_groups.id
                    ), 1)
                """)
        log_msg("[DB] 게시판별 알림 설정 컬럼 추가")
    if 'site' not in {row['name'] for row in conn.execute("PRAGMA table_info(keyword_groups)")}:
        _add_group_site(conn)
    group_columns = {row['name'] for row in conn.execute("PRAGMA table_info(keyword_groups)")}
    if 'folder_id' not in group_columns:
        # 게시판이 속한 묶음(group_folders, 없으면 묶음 없음)과 사이드바 표시 순서
        conn.execute("ALTER TABLE keyword_groups ADD COLUMN folder_id INTEGER")
        conn.execute("ALTER TABLE keyword_groups ADD COLUMN position INTEGER NOT NULL DEFAULT 0")
        conn.execute("UPDATE keyword_groups SET position = id")
        log_msg("[DB] keyword_groups.folder_id·position 컬럼 추가")
    if 'digest' not in {row['name'] for row in conn.execute("PRAGMA table_info(keyword_groups)")}:
        conn.execute("ALTER TABLE keyword_groups ADD COLUMN digest INTEGER NOT NULL DEFAULT 0")
        log_msg("[DB] keyword_groups.digest 컬럼 추가")
    if 'popular_min' not in {row['name'] for row in conn.execute("PRAGMA table_info(keyword_groups)")}:
        conn.execute("ALTER TABLE keyword_groups ADD COLUMN popular_min INTEGER NOT NULL DEFAULT 0")
        conn.execute("ALTER TABLE keyword_groups ADD COLUMN popular_since TEXT")
        log_msg("[DB] keyword_groups.popular_min·popular_since 컬럼 추가")

def _add_group_site(conn):
    """게시판에 사이트 칸을 넣고 이름 중복 규칙을 '사이트 안에서만'으로 바꿈. SQLite는 기존 UNIQUE를 고칠 수 없어
    표를 새로 만들어 옮김 (게시판 번호는 그대로라 키워드·알림·읽음 기록은 영향 없음).
    옛 표를 지울 때 게시판 키워드(ON DELETE CASCADE)가 함께 지워지지 않도록 외래 키 검사를 잠시 끔"""
    conn.commit()
    conn.execute("PRAGMA foreign_keys = OFF")
    try:
        with conn:
            conn.execute("""
                CREATE TABLE keyword_groups_new (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    site        TEXT NOT NULL DEFAULT 'fmkorea',
                    name        TEXT NOT NULL,
                    created_at  TEXT NOT NULL,
                    alert       INTEGER NOT NULL DEFAULT 1,
                    video_alert INTEGER NOT NULL DEFAULT 1,
                    UNIQUE (site, name)
                )
            """)
            # 사이트는 등록된 키워드의 카테고리로 정함 (디시 갤러리 키워드가 있으면 디시인사이드)
            conn.execute("""
                INSERT INTO keyword_groups_new(id, site, name, created_at, alert, video_alert)
                SELECT g.id,
                       CASE WHEN EXISTS (SELECT 1 FROM keyword_group_members m WHERE m.group_id = g.id AND m.board LIKE 'dc:%')
                            THEN 'dcinside' ELSE 'fmkorea' END,
                       g.name, g.created_at, g.alert, g.video_alert
                FROM keyword_groups g
            """)
            conn.execute("DROP TABLE keyword_groups")
            conn.execute("ALTER TABLE keyword_groups_new RENAME TO keyword_groups")
    finally:
        conn.execute("PRAGMA foreign_keys = ON")
    log_msg("[DB] 게시판에 사이트 칸 추가 (게시판 이름은 사이트 안에서만 겹치지 않으면 됨)")

def _backup_before(conn, what):
    """한 번만 하는 큰 옮기기 전에 DB 전체를 백업 폴더에 board-before-{what}-시각.db로 (sqlite 온라인 백업이라 수집 중에도 일관됨).
    하루 백업(board-YYYYMMDD.db)과 이름이 달라 오래돼도 지우지 않음. 반쪽 파일이 남지 않게 임시 이름으로 쓴 뒤 바꿈"""
    conn.commit()
    os.makedirs(BACKUP_DIR, exist_ok=True)
    path = os.path.join(BACKUP_DIR, f"board-before-{what}-{datetime.now().strftime('%Y%m%d%H%M%S')}.db")
    partial = path + '.part'
    with closing(sqlite3.connect(partial)) as dest:
        conn.backup(dest)
    os.replace(partial, path)
    log_msg(f"[DB] 옮기기 전 백업: {path}")
    return path

def _split_posts(conn):
    """예전 글 표(본문·댓글 JSON이 함께 있음)를 작은 글 표와 본문 표(post_bodies)로 나눠 옮김 (POSTS_COLUMNS 설명 참고).
    동영상·이미지 여부와 마지막 댓글 시각은 본문·댓글 JSON에서 계산해 채우고, 다 옮긴 뒤 빈 공간을 정리(VACUUM)해
    작은 글 표가 디스크에 모여 있게 함. 옮기기 전 DB는 백업 폴더에 남김.
    옛 표를 지울 때 키워드 연결·보관함(ON DELETE CASCADE)이 지워지지 않도록 외래 키 검사를 잠시 끔"""
    started = time.time()
    conn.commit()
    os.makedirs(BACKUP_DIR, exist_ok=True)
    backup = os.path.join(BACKUP_DIR, f"board-before-posts-split-{datetime.now().strftime('%Y%m%d%H%M%S')}.db")
    with closing(sqlite3.connect(backup)) as dest:
        conn.backup(dest)
    conn.execute("PRAGMA foreign_keys = OFF")
    try:
        with conn:
            conn.execute("CREATE TABLE posts_new (" + POSTS_COLUMNS + ")")
            conn.execute(f"""
                INSERT INTO posts_new(id, title, author, date, views, votes, comment_count, link, list_comment_count,
                                      all_comment_pages, is_deleted, has_video, has_image, last_comment_at, created_at, updated_at)
                SELECT id, title, author, date, views, votes, comment_count, link, list_comment_count,
                       all_comment_pages, is_deleted, videos_json != '[]', {_HAS_IMAGE_JSON_SQL},
                       (SELECT MAX(json_extract(c.value, '$.first_seen')) FROM json_each(comments_json) c),
                       created_at, updated_at
                FROM posts ORDER BY rowid
            """)
            conn.execute("DROP TABLE IF EXISTS post_bodies")
            conn.execute("CREATE TABLE post_bodies (" + POST_BODIES_COLUMNS + ")")
            conn.execute("""
                INSERT INTO post_bodies(post_id, videos_json, content_json, comments_json, search_text)
                SELECT id, videos_json, content_json, comments_json, search_text FROM posts ORDER BY rowid
            """)
            conn.execute("DROP TABLE posts")
            conn.execute("ALTER TABLE posts_new RENAME TO posts")
    finally:
        conn.execute("PRAGMA foreign_keys = ON")
    log_msg(f"[DB] 글 표를 작은 표와 본문 표로 나눔 (동영상·이미지·마지막 댓글 칸 추가, {time.time() - started:.0f}초, "
            f"이전 DB: {os.path.basename(backup)})")
    try:
        conn.execute("VACUUM")
        log_msg(f"[DB] 빈 공간 정리 완료 ({time.time() - started:.0f}초)")
    except sqlite3.OperationalError as e:
        # 다른 프로세스가 DB를 읽고 있으면 실패할 수 있음. 표는 이미 옮겨졌으므로 정리만 건너뜀
        log_msg(f"[DB] 빈 공간 정리는 건너뜀: {short_err(e)}", "WARN")

def _backfill_search_text(conn):
    """검색 텍스트가 없는 기존 글을 1회 채움. 한 번 끝나면 다시 확인하지 않음
    (새 글은 저장할 때 채우므로, 매번 확인하면 프로세스가 시작할 때마다 모든 글을 디스크에서 읽음)"""
    if _get_meta(conn, 'search_text_backfilled'):
        return
    rows = conn.execute("""
        SELECT p.id, p.title, b.content_json, b.comments_json FROM post_bodies b JOIN posts p ON p.id = b.post_id
        WHERE b.search_text IS NULL
    """).fetchall()
    for row in rows:
        post = {'title': row['title'], 'content': json.loads(row['content_json']), 'comments': json.loads(row['comments_json'])}
        conn.execute("UPDATE post_bodies SET search_text = ? WHERE post_id = ?", (_search_text(post), row['id']))
    _set_meta(conn, 'search_text_backfilled', '1')
    if rows:
        log_msg(f"[DB] 검색 텍스트 생성: 글 {len(rows)}건")

def _backfill_media_counts(conn):
    """기존 글의 이미지·동영상 수를 1회 채움 (이미지·동영상이 있는 글의 본문만 읽음)"""
    if _get_meta(conn, 'media_counts_backfilled'):
        return
    rows = conn.execute("""
        SELECT p.id, b.content_json, b.videos_json FROM posts p JOIN post_bodies b ON b.post_id = p.id
        WHERE p.has_image = 1 OR p.has_video = 1
    """).fetchall()
    for row in rows:
        conn.execute("UPDATE posts SET image_count = ?, video_count = ? WHERE id = ?",
                     (len(post_images(json.loads(row['content_json']))), len(post_videos(json.loads(row['videos_json']))), row['id']))
    _set_meta(conn, 'media_counts_backfilled', '1')
    if rows:
        log_msg(f"[DB] 모아보기용 이미지·동영상 수 계산: 글 {len(rows)}건")

@contextmanager
def _init_process_lock():
    """수집기와 웹서버 컨테이너가 동시에 시작하면 둘 다 스키마 확인·추가와 1회 이전을 하므로, 파일 잠금으로 한쪽씩 하게 함
    (먼저 끝낸 쪽이 만든 칸·표시를 다른 쪽은 이미 있는 것으로 보고 건너뜀)"""
    if fcntl is None:
        yield
        return
    with open(DB_FILE + '.init-lock', 'a') as lock_file:
        fcntl.flock(lock_file, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock_file, fcntl.LOCK_UN)

def _merge_card_modes(conn):
    """카드 설정의 '금액별·혜택별' 고르기를 없애며 한 번: 고르지 않은 쪽에 남아 있던(화면에 안 보이던) 구간·혜택을 비움.
    그 뒤로는 한 카드에 실적 구간과 혜택을 함께 둠 (mode 칸은 예전 값 그대로 두고 쓰지 않음)"""
    if _get_meta(conn, 'card_modes_merged'):
        return
    conn.execute("UPDATE cards SET benefits = '[]' WHERE mode = 'amount'")
    conn.execute("UPDATE cards SET tiers = '[]' WHERE mode = 'benefit'")
    _set_meta(conn, 'card_modes_merged', 1)

def _card_benefit_all_shops(conn):
    """혜택에 '모든 가게'가 생기며 한 번: 할인 가게에 그 카드 이름을 적어 둔 혜택(모든 결제에서 할인이라는 뜻)을 '모든 가게'로"""
    if _get_meta(conn, 'card_benefit_all_shops'):
        return
    key = lambda v: ''.join(str(v).split()).lower()
    for r in conn.execute("SELECT id, name, benefits FROM cards").fetchall():
        benefits = json.loads(r['benefits'] or '[]')
        hit = [b for b in benefits if any(key(s) == key(r['name']) for s in b.get('shops') or [])]
        for b in hit:
            b['all'], b['shops'] = True, [s for s in b['shops'] if key(s) != key(r['name'])]
        if hit:
            conn.execute("UPDATE cards SET benefits = ? WHERE id = ?", (json.dumps(benefits, ensure_ascii=False), r['id']))
            log_msg(f"[DB] 카드 {r['name']}: 혜택 {len(hit)}개를 '모든 가게'로 바꿈")
    _set_meta(conn, 'card_benefit_all_shops', 1)

def _split_stocks_by_user(conn):
    """주식(직접 넣은 종목·자산 추이·어림)과 유지비 저장 조건에 주인(user_id)을 붙임. 예전 것은 모두 원래 관리자 것. 여러 번 불러도 안전"""
    owner = None

    def owner_id():
        nonlocal owner
        if owner is None:
            from ledger import _ensure_admin
            owner = _ensure_admin(conn)
        return owner
    if 'user_id' not in {row['name'] for row in conn.execute("PRAGMA table_info(stock_manual)")}:
        conn.execute("ALTER TABLE stock_manual ADD COLUMN user_id INTEGER")
    if conn.execute("SELECT 1 FROM stock_manual WHERE user_id IS NULL").fetchone():
        conn.execute("UPDATE stock_manual SET user_id = ? WHERE user_id IS NULL", (owner_id(),))
    for table, cols in (('stock_history', 'day, value, purchase, pl, day_pl, cash, rate, items_json, updated_at'),
                        ('stock_history_est', 'day, value, purchase, pl, items_json')):
        if 'user_id' in {row['name'] for row in conn.execute(f"PRAGMA table_info({table})")}:
            continue
        # 예전 모양(day가 PRIMARY KEY) → 주인과 날짜로: 새 표를 만들어 옮김
        sql = conn.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)).fetchone()['sql']
        conn.execute(f"ALTER TABLE {table} RENAME TO {table}_old")
        body = re.sub(r'\bday\s+TEXT\s+PRIMARY\s+KEY', 'day TEXT NOT NULL', sql[sql.index('(') + 1:sql.rindex(')')])
        conn.execute(f"CREATE TABLE {table} (user_id INTEGER NOT NULL, {body}, PRIMARY KEY (user_id, day))")
        conn.execute(f"INSERT INTO {table}(user_id, {cols}) SELECT ?, {cols} FROM {table}_old", (owner_id(),))
        conn.execute(f"DROP TABLE {table}_old")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_stock_manual_user ON stock_manual(user_id)")
    # 유지비 계산기의 저장한 조건도 회원마다 (예전 것은 원래 관리자 것)
    if 'user_id' not in {row['name'] for row in conn.execute("PRAGMA table_info(ev_presets)")}:
        conn.execute("ALTER TABLE ev_presets ADD COLUMN user_id INTEGER")
    if conn.execute("SELECT 1 FROM ev_presets WHERE user_id IS NULL").fetchone():
        conn.execute("UPDATE ev_presets SET user_id = ? WHERE user_id IS NULL", (owner_id(),))


def init_db():
    """스키마 생성 및 최초 1회 기존 데이터 이전. 여러 번(여러 프로세스에서) 호출해도 안전"""
    global _initialized
    if _initialized:  # 이후 DB를 쓸 때마다 불리므로 끝난 뒤에는 잠금 없이 바로 돌아감
        return
    with _init_lock, _init_process_lock():
        if _initialized:
            return
        migrated_files = []
        with closing(_connect()) as conn:
            _create_schema(conn)
            _add_missing_columns(conn)
            # 계정을 하나로 합치기(accounts.migrate) 전, 처음 한 번 DB를 통째로 백업 (실패하면 옮기지 않고 시작을 멈춤)
            if _get_meta(conn, 'schema_version') is not None and not _get_meta(conn, 'accounts_unified'):
                _backup_before(conn, 'accounts')
            # 원래 관리자 계정과 OWNER_LOGIN_ID 계정을 합치기(accounts.merge_owner) 전에도 한 번
            elif _get_meta(conn, 'schema_version') is not None and not _get_meta(conn, 'owner_merged'):
                _backup_before(conn, 'owner')
            with conn:
                if _get_meta(conn, 'schema_version') is None:
                    log_msg(f"[DB] 새 DB 생성: {DB_FILE}")
                    migrated_files = _migrate_legacy_files(conn)
                    _set_meta(conn, 'schema_version', SCHEMA_VERSION)
                for board in BOARD_MAP.keys():
                    conn.execute("INSERT OR IGNORE INTO board_config(board) VALUES(?)", (board,))
                _backfill_search_text(conn)
                _backfill_media_counts(conn)
                _migrate_keywords_to_boards(conn)
                _seed_categories(conn)
                _migrate_site_folders(conn)
                _migrate_top_order(conn)
                _migrate_fm_archive_off_keywords(conn)
                _merge_card_modes(conn)
                _card_benefit_all_shops(conn)
                # 키워드 게시판 회원 → 가계부 계정으로 합치고 기능 권한을 처음 정함 (한 번)
                from accounts import migrate as migrate_accounts, merge_owner
                migrate_accounts(conn)
                # 원래 관리자 계정(관리자 암호로 로그인하던 줄)과 OWNER_LOGIN_ID 계정을 하나로 (한 번)
                merge_owner(conn, OWNER_LOGIN_ID)
                # 가족 계정에 빠졌던 게임 기능 켜기 (한 번)
                from accounts import family_games
                family_games(conn)
                # 주식·유지비 저장 조건을 회원마다 따로 (예전 것은 원래 관리자 것으로)
                _split_stocks_by_user(conn)
                # 카드 실적: 처음 한 번 지금 대기함의 결제를 옮겨 둠 (cards.py는 이 모듈을 써서 여기서 불러옴)
                if not _get_meta(conn, 'card_payments_seeded'):
                    from cards import sync_all
                    sync_all(conn)
                    _set_meta(conn, 'card_payments_seeded', 1)
                # 카드 결제의 금액·가게·날짜를 가계부에서 고친 것 대신 알림 글 그대로 (한 번).
                # 2: 알림 읽기를 고친 뒤 다시 ('자동결제 12/14접수'를 가게 '자동 접수'로 읽던 것)
                # 3: 현대카드 알림의 가게를 '날짜·시각 뒤 ~ 누적 앞'으로, 받는 사람 이름('임기범 님')은 빼고 (대기함 이름도)
                # 4: 삼성 가족카드 '삼성가족1234승인'의 '가족1234'를 가게로 읽던 것 (대기함 이름도)
                if _get_meta(conn, 'card_payments_notice_content') != '4':
                    from cards import restore_notice_content, reread_inbox_merchants
                    reread_inbox_merchants(conn)
                    restore_notice_content(conn)
                    _set_meta(conn, 'card_payments_notice_content', 4)
        # 커밋이 끝난 뒤에만 기존 파일을 정리하여, 이전 도중 실패하면 다음 기동 시 다시 시도
        for path in migrated_files:
            _mark_legacy_migrated(path)
        _initialized = True

_borrowed = threading.local()

@contextmanager
def borrow_db(opener):
    """with 안에서는(이 스레드만) _db()가 board.db 대신 opener가 여는 DB를 줌. 손님의 게임 기록에 씀 (guests.py)"""
    _borrowed.opener = opener
    try:
        yield
    finally:
        _borrowed.opener = None

def keep_open(collector=False):
    """계속 도는 프로세스(수집기·웹서버)가 시작할 때 한 번: 쓰지 않는 연결 하나를 프로세스가 끝날 때까지 열어 둠.
    연결은 조회마다 새로 열고 닫는데, SQLite는 마지막 연결이 닫힐 때마다 WAL을 본 파일로 옮겨 디스크에 확정하고 지움.
    저장 한 번마다 이 정리를 잠금을 쥔 채로 해서 NAS에서 1.5초쯤 걸렸고, 디스크가 느려지면 30초를 넘겨 'database is locked'가 났음.
    collector: 디스크 확정을 저장마다 하지 않고 WAL을 옮길 때 모아서 함 (synchronous NORMAL). 전원이 갑자기 나가면 마지막 저장이
    빠질 수 있지만(DB는 깨지지 않음) 다시 모으면 되는 글뿐임. 가계부·메모를 받는 웹서버는 저장마다 확정(FULL)"""
    global _kept, _busy_seconds, _synchronous
    init_db()
    if collector:
        _busy_seconds, _synchronous = COLLECTOR_BUSY_SECONDS, 'NORMAL'
    if _kept is None:
        conn = sqlite3.connect(DB_FILE, timeout=BUSY_SECONDS, check_same_thread=False)
        # 한 번 읽어야 WAL을 실제로 엶. 끝까지 읽어 읽는 중으로 남지 않게 함 (남으면 WAL을 비우지 못해 계속 커짐)
        conn.execute("SELECT COUNT(*) FROM meta").fetchall()
        _kept = conn

def _db():
    opener = getattr(_borrowed, 'opener', None)
    if opener:
        return closing(opener())
    init_db()
    return closing(_connect())

# ==========================================
# 카테고리 (수집할 에펨코리아 게시판·디시 갤러리. 처음 한 번 config.BOARD_MAP으로 채우고 이후 관리 화면에서 추가·삭제)
# ==========================================
def _seed_categories(conn):
    """카테고리 표를 1회 채움: BOARD_MAP의 기본 게시판과, 키워드가 이미 등록된 그 밖의 게시판(이름은 mid)"""
    if _get_meta(conn, 'categories_seeded'):
        return
    now = _now()
    seeds = list(BOARD_MAP.items()) + [(r['board'], r['board']) for r in conn.execute("SELECT DISTINCT board FROM keywords")]
    conn.executemany("""
        INSERT OR IGNORE INTO categories(key, name, status, checked_at, created_at) VALUES(?, ?, 'ok', ?, ?)
    """, [(key, name, now, now) for key, name in seeds])
    _set_meta(conn, 'categories_seeded', '1')

def category_names():
    """{mid: 표시 이름} 모든 카테고리 (확인 전·실패 포함, 이름이 비어 있으면 mid)"""
    with _db() as conn:
        return {r['key']: r['name'] or r['key'] for r in conn.execute("SELECT key, name FROM categories ORDER BY rowid")}

def list_categories():
    """관리 화면용 카테고리 목록: 상태, 확인 실패 사유, 등록된 키워드 수와 그 키워드를 쓰는 게시판 이름"""
    with _db() as conn:
        rows = conn.execute("SELECT * FROM categories ORDER BY rowid").fetchall()
        result = []
        for r in rows:
            keyword_count = conn.execute("SELECT COUNT(*) FROM keywords WHERE board = ?", (r['key'],)).fetchone()[0]
            groups = [g['name'] for g in conn.execute("""
                SELECT DISTINCT g.name FROM keyword_group_members m JOIN keyword_groups g ON g.id = m.group_id
                WHERE m.board = ? ORDER BY g.id
            """, (r['key'],))]
            result.append({'key': r['key'], 'name': r['name'] or r['key'], 'site': board_site(r['key']), 'status': r['status'],
                           'message': r['message'], 'checked_at': r['checked_at'],
                           'keyword_count': keyword_count, 'groups': groups})
    return result

def add_category(key, name=''):
    """확인 전(pending) 카테고리 추가. 이미 있으면 ValueError"""
    with _db() as conn, conn:
        if conn.execute("SELECT 1 FROM categories WHERE key = ?", (key,)).fetchone():
            raise ValueError('이미 등록된 카테고리입니다.')
        conn.execute("INSERT INTO categories(key, name, created_at) VALUES(?, ?, ?)", (key, name, _now()))

def rename_category(key, name):
    """이름 변경. 없는 카테고리면 False"""
    with _db() as conn, conn:
        return conn.execute("UPDATE categories SET name = ? WHERE key = ?", (name, key)).rowcount > 0

def recheck_category(key):
    """확인에 실패한 카테고리를 다음 수집 주기에 다시 확인하도록 되돌림. 없거나 실패 상태가 아니면 False"""
    with _db() as conn, conn:
        return conn.execute("UPDATE categories SET status = 'pending', message = '' WHERE key = ? AND status = 'invalid'",
                            (key,)).rowcount > 0

def delete_category(key):
    """카테고리 삭제. 키워드가 등록되어 있으면(그 키워드를 쓰는 게시판 이름과 함께) ValueError, 없는 카테고리면 False"""
    with _db() as conn, conn:
        groups = [g['name'] for g in conn.execute("""
            SELECT DISTINCT g.name FROM keyword_group_members m JOIN keyword_groups g ON g.id = m.group_id
            WHERE m.board = ? ORDER BY g.id
        """, (key,))]
        if groups:
            raise ValueError(f"키워드가 등록되어 있어 삭제할 수 없습니다. ({', '.join(groups)} 게시판에서 이 카테고리 키워드를 먼저 빼 주세요)")
        if conn.execute("SELECT 1 FROM keywords WHERE board = ?", (key,)).fetchone():
            raise ValueError('키워드가 등록되어 있어 삭제할 수 없습니다.')
        return conn.execute("DELETE FROM categories WHERE key = ?", (key,)).rowcount > 0

# ==========================================
# 사이트 이름·짧은 표시 (관리 화면에서 편집. 저장한 값이 없으면 sites.py의 기본값)
# ==========================================
def site_labels():
    """{site: {'name': 이름, 'short': 짧은 표시}} (예: {'dcinside': {'name': '디시인사이드', 'short': 'DC'}})"""
    with _db() as conn:
        saved = json.loads(_get_meta(conn, 'site_labels') or '{}')
    return {site: {'name': (saved.get(site) or {}).get('name') or SITE_NAMES[site],
                   'short': (saved.get(site) or {}).get('short') or SITE_SHORT[site]} for site in SITE_NAMES}

def set_site_label(site, name, short):
    """사이트 이름·짧은 표시 저장. 없는 사이트면 ValueError"""
    if site not in SITE_NAMES:
        raise ValueError('존재하지 않는 사이트입니다.')
    with _db() as conn, conn:
        saved = json.loads(_get_meta(conn, 'site_labels') or '{}')
        saved[site] = {'name': name, 'short': short}
        _set_meta(conn, 'site_labels', json.dumps(saved, ensure_ascii=False))

def pending_categories():
    """수집기가 확인할 카테고리 mid 목록 (추가한 순서)"""
    with _db() as conn:
        return [r['key'] for r in conn.execute("SELECT key FROM categories WHERE status = 'pending' ORDER BY rowid")]

def set_category_checked(key, ok, page_name='', message=''):
    """확인 결과 기록. 이름이 비어 있으면 게시판 제목(page_name)으로 채움"""
    with _db() as conn, conn:
        conn.execute("""
            UPDATE categories SET status = ?, message = ?, checked_at = ?,
                   name = CASE WHEN name = '' THEN ? ELSE name END
            WHERE key = ?
        """, ('ok' if ok else 'invalid', message, _now(), page_name, key))

# ==========================================
# 키워드 (게시판에 등록된 키워드가 곧 수집 대상. 직접 추가·삭제하지 않고 게시판 저장 시 자동 정리)
# ==========================================
def load_keywords():
    """{board: [keyword, ...]} 형태로 등록 순서대로 반환. 확인을 통과한(ok) 카테고리의 일시정지하지 않은 키워드만 수집 대상"""
    with _db() as conn:
        result = {r['key']: [] for r in conn.execute("SELECT key FROM categories WHERE status = 'ok' ORDER BY rowid")}
        for row in conn.execute("SELECT board, keyword FROM keywords WHERE paused = 0 ORDER BY rowid"):
            if row['board'] in result:
                result[row['board']].append(row['keyword'])
    return result

def _keyword_ignores(conn, board, keyword):
    return [r['phrase'] for r in conn.execute(
        "SELECT phrase FROM keyword_ignores WHERE board = ? AND keyword = ? ORDER BY rowid", (board, keyword))]

def load_keyword_ignores():
    """{(board, keyword): [무시할 표현, ...]} (표현이 있는 키워드만)"""
    result = {}
    with _db() as conn:
        for row in conn.execute("SELECT board, keyword, phrase FROM keyword_ignores ORDER BY rowid"):
            result.setdefault((row['board'], row['keyword']), []).append(row['phrase'])
    return result

def _set_keyword_ignores(conn, board, keyword, phrases):
    """키워드의 무시할 표현을 통째로 바꾸고, 이미 모은 글 중 새 표현 때문에 키워드가 없어진 글을 그 키워드에서 뺌.
    (표현을 빼서 다시 모아야 할 글은 이미 지나간 글이라 되돌리지 않음) 뺀 글 수 반환"""
    from matching import norm, keyword_in_post
    unique = {}
    for phrase in phrases:
        if norm(phrase) and norm(phrase) not in unique:
            unique[norm(phrase)] = phrase.strip()
    old = _keyword_ignores(conn, board, keyword)
    if {norm(p) for p in old} == set(unique):
        return 0
    conn.execute("DELETE FROM keyword_ignores WHERE board = ? AND keyword = ?", (board, keyword))
    # 거른 글은 바뀐 표현으로 다시 판별해야 하므로 잊음 (표현을 빼면 다시 모아질 수 있음)
    conn.execute("DELETE FROM rejected_posts WHERE board = ? AND keyword = ?", (board, keyword))
    conn.executemany("INSERT INTO keyword_ignores(board, keyword, phrase) VALUES(?, ?, ?)",
                     [(board, keyword, p) for p in unique.values()])
    # 무시할 표현 때문에만 빠지는 글 (표현 없이는 키워드가 있던 글)만 정리. 예전 방식으로 모은 다른 글은 건드리지 않음
    removed = []
    for row in conn.execute("""
        SELECT p.id, p.title, b.content_json FROM keyword_posts kp JOIN posts p ON p.id = kp.post_id
        JOIN post_bodies b ON b.post_id = p.id
        WHERE kp.board = ? AND kp.keyword = ?
    """, (board, keyword)).fetchall():
        content = json.loads(row['content_json'])
        if keyword_in_post(keyword, row['title'], content) and not keyword_in_post(keyword, row['title'], content, unique.values()):
            removed.append(row['id'])
    for post_id in removed:
        conn.execute("DELETE FROM keyword_posts WHERE board = ? AND keyword = ? AND post_id = ?", (board, keyword, post_id))
    if removed:
        conn.execute(_DROP_UNLINKED_POSTS_SQL)
        conn.execute("DELETE FROM read_posts WHERE post_id NOT IN (SELECT id FROM posts)")
        log_msg(f"[DB] {board}/{keyword} 무시할 표현 적용: 이미 모은 글 {len(removed)}건 뺌")
    return len(removed)

# 어느 키워드에도 걸리지 않은 글 지우기. 에펨코리아 글 화면에서 보관한 글(fm_archived)은 키워드 없이도 남김
_DROP_UNLINKED_POSTS_SQL = ("DELETE FROM posts WHERE id NOT IN (SELECT post_id FROM keyword_posts) "
                            "AND id NOT IN (SELECT post_id FROM fm_archived)")

def _drop_orphan_keywords(conn):
    """어느 게시판에도 속하지 않게 된 키워드와 그 수집 데이터를 삭제하고 삭제한 (board, keyword) 목록 반환"""
    orphans = [(r['board'], r['keyword']) for r in conn.execute("""
        SELECT board, keyword FROM keywords
        WHERE (board, keyword) NOT IN (SELECT board, keyword FROM keyword_group_members)
    """).fetchall()]
    for board, keyword in orphans:
        conn.execute("DELETE FROM keywords WHERE board = ? AND keyword = ?", (board, keyword))
        # 같은 키워드의 FM키워드(바로가기)가 남아 있으면 보관함에 담은 글의 연결은 둠 (FM키워드 줄에서 보관한 글, save_fm_archive)
        conn.execute("DELETE FROM keyword_posts WHERE board = ? AND keyword = ? AND NOT ("
                     "(board, keyword) IN (SELECT board, keyword FROM fm_links) AND post_id IN (SELECT post_id FROM saved_posts))",
                     (board, keyword))
        conn.execute("DELETE FROM keyword_ignores WHERE board = ? AND keyword = ?", (board, keyword))
        conn.execute("DELETE FROM rejected_posts WHERE board = ? AND keyword = ?", (board, keyword))
    if orphans:
        conn.execute(_DROP_UNLINKED_POSTS_SQL)
        conn.execute("DELETE FROM read_posts WHERE post_id NOT IN (SELECT id FROM posts)")
    return orphans

def _migrate_keywords_to_boards(conn):
    """게시판에 속하지 않은 기존 키워드마다 키워드 이름의 게시판을 만들어 1회 이전"""
    if _get_meta(conn, 'keyword_boards_migrated'):
        return
    loose = conn.execute("""
        SELECT board, keyword FROM keywords
        WHERE (board, keyword) NOT IN (SELECT board, keyword FROM keyword_group_members)
        ORDER BY rowid
    """).fetchall()
    for row in loose:
        name = row['keyword']
        if conn.execute("SELECT 1 FROM keyword_groups WHERE name = ?", (name,)).fetchone():
            name = f"{row['keyword']} ({BOARD_MAP.get(row['board'], row['board'])})"
        # 알림은 그 키워드 카테고리의 예전 설정을 이어받음
        cfg = conn.execute("SELECT alert, video_alert FROM board_config WHERE board = ?", (row['board'],)).fetchone()
        group_id = conn.execute("INSERT INTO keyword_groups(name, created_at, alert, video_alert) VALUES(?, ?, ?, ?)",
                                (name, _now(), cfg['alert'] if cfg else 1, cfg['video_alert'] if cfg else 1)).lastrowid
        conn.execute("INSERT INTO keyword_group_members(group_id, board, keyword) VALUES(?, ?, ?)",
                     (group_id, row['board'], row['keyword']))
    _set_meta(conn, 'keyword_boards_migrated', '1')
    if loose:
        log_msg(f"[DB] 키워드 {len(loose)}개를 같은 이름의 게시판으로 이전")

# ==========================================
# 게시판 (하나 이상의 키워드 글을 중복 없이 한 피드로)
# ==========================================
def _allowed_join(allowed, alias='al'):
    """손님이 허락받은 게시판(allowed: 게시판 id 묶음)의 키워드 글만 남기는 JOIN 절과 파라미터. allowed가 None(관리자)이면 빈 절.
    빈 묶음이면 아무 글도 남지 않음"""
    if allowed is None:
        return '', ()
    ids = tuple(int(i) for i in allowed)
    marks = ','.join('?' * len(ids)) or 'NULL'
    return f"""JOIN (SELECT board, keyword FROM keyword_group_members WHERE group_id IN ({marks})
                  UNION SELECT board, keyword FROM fm_links WHERE group_id IN ({marks})) {alias}
            ON {alias}.board = kp.board AND {alias}.keyword = kp.keyword
    """, ids + ids

def _feed_from(group_id=None, folder_id=None, allowed=None):
    """피드 글 연결의 FROM 절과 파라미터. group_id가 없으면 모든 게시판(등록 키워드 전체),
    folder_id가 있으면 그 묶음의 모든 게시판. allowed(게시판 id 묶음)가 있으면 그 게시판들의 글만 (손님)"""
    sql, params = _feed_from_all(group_id, folder_id)
    extra, extra_params = _allowed_join(allowed)
    return sql + extra, params + extra_params

def _feed_from_all(group_id=None, folder_id=None):
    """피드 글 연결의 FROM 절과 파라미터. group_id가 없으면 모든 게시판(등록 키워드 전체),
    folder_id가 있으면 그 묶음의 모든 게시판"""
    # 키워드에는 수집 키워드와 함께 FM키워드(에펨코리아 바로가기)도 넣음: FM키워드 줄에서 보관한 에펨코리아 글은
    # 그 바로가기의 키워드로 연결되어 바로가기가 든 게시판에 보임 (save_fm_archive)
    sql = """
        FROM keyword_posts kp
        JOIN (SELECT board, keyword FROM keywords UNION SELECT board, keyword FROM fm_links) k
            ON k.board = kp.board AND k.keyword = kp.keyword
    """
    if folder_id is not None:
        # 묶음 안의 게시판끼리 같은 키워드를 써도 글이 두 번 잡히지 않게 키워드를 한 번씩만
        return sql + """JOIN (SELECT board, keyword FROM keyword_group_members
                      WHERE group_id IN (SELECT id FROM keyword_groups WHERE folder_id = ?)
                      UNION SELECT board, keyword FROM fm_links
                      WHERE group_id IN (SELECT id FROM keyword_groups WHERE folder_id = ?)) fm
                ON fm.board = kp.board AND fm.keyword = kp.keyword
        """, (folder_id, folder_id)
    if group_id is None:
        return sql, ()
    return sql + """JOIN (SELECT board, keyword FROM keyword_group_members WHERE group_id = ?
                  UNION SELECT board, keyword FROM fm_links WHERE group_id = ?) gm
            ON gm.board = kp.board AND gm.keyword = kp.keyword
    """, (group_id, group_id)

def _feed_summary(conn, id_limit, group_id=None, folder_id=None, allowed=None):
    """중복 제거한 글 수, 동영상 글 수, 안 읽은 새 글 수(전부)와 최신순 ID(최대 id_limit개),
    새 댓글이 달린 글 수와 최근 댓글순 ID(최대 id_limit개), 최신 글 날짜"""
    base, params = _feed_from(group_id, folder_id, allowed)
    # 보기별 글 수를 한 번에 셈 (글마다 작은 칸만 읽음)
    total, video_count, image_count, deleted_count, saved_count = conn.execute(f"""
        SELECT COUNT(DISTINCT kp.post_id),
               COUNT(DISTINCT CASE WHEN {_HAS_VIDEO_SQL} THEN kp.post_id END),
               COUNT(DISTINCT CASE WHEN {_HAS_IMAGE_SQL} THEN kp.post_id END),
               COUNT(DISTINCT CASE WHEN p.is_deleted = 1 THEN kp.post_id END),
               COUNT(DISTINCT sp.post_id)
        {base} JOIN posts p ON p.id = kp.post_id
        LEFT JOIN saved_posts sp ON sp.post_id = kp.post_id
    """, params).fetchone()
    comment_ids = _new_comment_ids(conn, group_id, folder_id, allowed)
    unread = conn.execute(f"""
        SELECT kp.post_id, MAX(kp.rowid) AS last_rowid {base}
        LEFT JOIN read_posts rp ON rp.post_id = kp.post_id
        WHERE {_UNREAD_SQL}
        GROUP BY kp.post_id ORDER BY last_rowid DESC
    """, params).fetchall()
    latest = conn.execute(f"""
        SELECT p.date {base}
        JOIN posts p ON p.id = kp.post_id
        ORDER BY kp.rowid DESC LIMIT 1
    """, params).fetchone()
    return {
        'total': total,
        'video_count': video_count,
        'image_count': image_count,
        'deleted_count': deleted_count,
        'saved_count': saved_count,
        'unread_count': len(unread),
        'unread_ids': [r['post_id'] for r in unread[:id_limit]],
        'comment_count': len(comment_ids),
        'comment_ids': comment_ids[:id_limit],
        'latest_date': latest['date'] if latest else ''
    }

def feed_summary(id_limit=500, allowed=None):
    """모든 게시판을 합친 통합 피드 요약 (allowed가 있으면 그 게시판들만 합침)"""
    with _db() as conn:
        return _feed_summary(conn, id_limit, allowed=allowed)

def list_groups(id_limit=500, allowed=None):
    """게시판 목록: 등록 키워드, 알림 설정, 중복 제거한 글 수, 안 읽은 새 글 수·ID, 최신 글 날짜"""
    groups = []
    with _db() as conn:
        for g in conn.execute("""
            SELECT id, site, name, alert, video_alert, digest, popular_min, folder_id, position, fm_position FROM keyword_groups ORDER BY position, id
        """).fetchall():
            if allowed is not None and g['id'] not in allowed:
                continue
            members = [dict(board=r['board'], keyword=r['keyword'], paused=bool(r['paused']),
                            ignores=_keyword_ignores(conn, r['board'], r['keyword']))
                       for r in conn.execute("""
                SELECT m.board, m.keyword, k.paused FROM keyword_group_members m
                JOIN keywords k ON k.board = m.board AND k.keyword = m.keyword
                WHERE m.group_id = ? ORDER BY k.rowid
            """, (g['id'],)).fetchall()]
            fm_links = [dict(board=r['board'], keyword=r['keyword'], last_opened=r['last_opened']) for r in conn.execute(
                "SELECT board, keyword, last_opened FROM fm_links WHERE group_id = ? ORDER BY rowid", (g['id'],)).fetchall()]
            # 게시판은 한 사이트의 키워드만 담음 (save_group에서 검사). 사이드바에서 사이트별로 묶어 보여줌
            groups.append({'id': g['id'], 'name': g['name'], 'site': g['site'], 'members': members, 'fm_links': fm_links,
                           'alert': bool(g['alert']), 'video_alert': bool(g['video_alert']), 'digest': bool(g['digest']),
                           'popular_min': g['popular_min'],
                           'folder_id': g['folder_id'], 'position': g['position'], 'fm_position': g['fm_position'],
                           **_feed_summary(conn, id_limit, g['id'])})
    return groups

MAX_FM_LINKS_PER_GROUP = 30
# FM키워드 카드 순서: 순서를 정한 카드(fm_position 1, 2, …) 먼저, 아직 정하지 않은 카드는 그 뒤에 사이드바 순서로
FM_GROUP_ORDER = "fm_position = 0, fm_position, position, id"

MAX_FM_READ_IDS = 500

def _fm_seen_state(conn):
    """{(board, keyword): (seen_max, [읽은 글 번호], [찾은 새 글 번호])}"""
    return {(r['board'], r['keyword']): (r['seen_max'], json.loads(r['read_ids'] or '[]'), json.loads(r['found_ids'] or '[]'))
            for r in conn.execute("SELECT board, keyword, seen_max, read_ids, found_ids FROM fm_seen")}

def fm_seen_found(board, keyword, ids, titles=None):
    """검색 결과에서 확인한 새 글 번호를 더함 (기준보다 큰 것만). titles {글 번호: 제목}이 있으면 하루 요약용으로 제목도 남김.
    찾은 새 글 번호 목록 반환, 기준이 없으면 None"""
    with _db() as conn, conn:
        row = conn.execute("SELECT seen_max, found_ids FROM fm_seen WHERE board = ? AND keyword = ?", (board, keyword)).fetchone()
        if not row:
            return None
        fresh = {int(i) for i in ids if int(i) > row['seen_max']}
        found = sorted(set(json.loads(row['found_ids'] or '[]')) | fresh)[-MAX_FM_READ_IDS:]
        conn.execute("UPDATE fm_seen SET found_ids = ?, updated_at = ? WHERE board = ? AND keyword = ?", (json.dumps(found), _now(), board, keyword))
        # 이미 있는 글은 그대로 두되, 제목이 비어 있던 글은 이번에 받은 제목으로 채움 (모아보기에 '글 번호'만 보이지 않게)
        conn.executemany("INSERT INTO fm_found(board, keyword, post_no, title, found_at) VALUES(?, ?, ?, ?, ?) "
                         "ON CONFLICT(board, keyword, post_no) DO UPDATE SET title = excluded.title WHERE fm_found.title = '' AND excluded.title != ''",
                         [(board, keyword, no, str((titles or {}).get(no, ''))[:FM_TITLE_MAX], _now()) for no in sorted(fresh)])
        return found

FM_TITLE_MAX = 120
FM_FOUND_KEEP_DAYS = 8

def fm_group_found(group_id):
    """FM키워드 줄의 게시판 모아보기: 그 게시판 바로가기마다 기준(seen_max)보다 큰 찾은 새 글의 제목
    [{board, keyword, no, title, found_at}] (최신순). 읽음은 줄이 가진 상태로 거름. 없는 게시판이면 None"""
    with _db() as conn:
        if not conn.execute("SELECT 1 FROM keyword_groups WHERE id = ?", (group_id,)).fetchone():
            return None
        seen = _fm_seen_state(conn)
        out = []
        for l in _group_fm_links(conn, group_id):
            seen_max = seen.get((l['board'], l['keyword']), (None, [], []))[0]
            if seen_max is None:
                continue
            out += [{'board': l['board'], 'keyword': l['keyword'], 'no': r['post_no'], 'title': r['title'], 'found_at': r['found_at']}
                    for r in conn.execute("SELECT post_no, title, found_at FROM fm_found WHERE board = ? AND keyword = ? AND post_no > ?",
                                          (l['board'], l['keyword'], seen_max))]
        return sorted(out, key=lambda x: -x['no'])

def fm_digest(since):
    """FM키워드 하루 요약: since 이후 FM키워드 줄이 찾은 새 글을 FM키워드 카드 순서대로.
    [{name, links: [{board, keyword, found, unread, titles: [{no, title}] (안 읽은 글, 최신순)}]}] (찾은 글이 없는 키워드·카드는 뺌).
    읽음은 FM키워드 줄과 같게: 기준(seen_max) 이하이거나 읽은 글 번호에 있으면 읽은 글. 오래된 제목 기록은 여기서 지움"""
    cutoff = (datetime.now() - timedelta(days=FM_FOUND_KEEP_DAYS)).strftime('%Y-%m-%d %H:%M:%S')
    with _db() as conn, conn:
        conn.execute("DELETE FROM fm_found WHERE found_at < ?", (cutoff,))
        seen = _fm_seen_state(conn)
        names = {r['key']: r['name'] or r['key'] for r in conn.execute("SELECT key, name FROM categories")}
        out = []
        for g in conn.execute(f"SELECT id, name FROM keyword_groups ORDER BY {FM_GROUP_ORDER}").fetchall():
            links = []
            for l in _group_fm_links(conn, g['id']):
                rows = conn.execute("SELECT post_no, title FROM fm_found WHERE board = ? AND keyword = ? AND found_at >= ? ORDER BY post_no DESC",
                                    (l['board'], l['keyword'], since)).fetchall()
                if not rows:
                    continue
                seen_max, read_ids, _ = seen.get((l['board'], l['keyword']), (0, [], []))
                read = set(read_ids)
                unread = [r for r in rows if r['post_no'] > (seen_max or 0) and r['post_no'] not in read]
                links.append({'board': l['board'], 'board_name': names.get(l['board'], l['board']) if l['board'] else '',
                              'keyword': l['keyword'], 'found': len(rows), 'unread': len(unread),
                              'found_nos': [r['post_no'] for r in rows],
                              'titles': [{'no': r['post_no'], 'title': r['title']} for r in unread]})
            if links:
                out.append({'name': g['name'], 'links': links})
        return out

def fm_seen_init(board, keyword, seen_max):
    """처음 여는 키워드의 새 글 기준을 정함 (이미 있으면 그대로). (seen_max, 읽은 글 번호들) 반환"""
    with _db() as conn, conn:
        conn.execute("INSERT OR IGNORE INTO fm_seen(board, keyword, seen_max, read_ids, updated_at) VALUES(?, ?, ?, '[]', ?)",
                     (board, keyword, int(seen_max), _now()))
        row = conn.execute("SELECT seen_max, read_ids FROM fm_seen WHERE board = ? AND keyword = ?", (board, keyword)).fetchone()
        return row['seen_max'], json.loads(row['read_ids'])

def _trim_fm_read_ids(ids, found_ids):
    """읽은 글 번호를 MAX_FM_READ_IDS개로 줄임. 글을 열면 모든 키워드에 적히므로(어느 키워드의 글인지 모름) 다른 키워드의 글이
    대부분인데, 번호순으로 오래된 것부터 버리면 이 키워드에서 찾은 새 글의 읽음이 밀려나 다시 새 글로 떴음.
    그래서 이 키워드 검색에서 찾은 글(found_ids)의 읽음은 남기고, 찾은 적 없는 글의 읽음을 오래된 것부터 버림"""
    ids = sorted(set(ids))
    if len(ids) <= MAX_FM_READ_IDS:
        return ids
    found = set(found_ids)
    mine = [i for i in ids if i in found]
    others = [i for i in ids if i not in found]
    keep = set(mine[-MAX_FM_READ_IDS:]) | set(others[len(others) - max(0, MAX_FM_READ_IDS - len(mine)):])
    return [i for i in ids if i in keep]

def fm_seen_read(post_no):
    """글 하나를 읽음으로: 그 글이 새 글인 모든 키워드에 (같은 글이 여러 키워드에 걸려도 함께). 바뀐 키워드 수"""
    post_no = int(post_no)
    changed = 0
    with _db() as conn, conn:
        for r in conn.execute("SELECT board, keyword, read_ids, found_ids FROM fm_seen WHERE seen_max < ?", (post_no,)).fetchall():
            ids = json.loads(r['read_ids'] or '[]')
            if post_no in ids:
                continue
            ids = _trim_fm_read_ids(ids + [post_no], json.loads(r['found_ids'] or '[]'))
            conn.execute("UPDATE fm_seen SET read_ids = ?, updated_at = ? WHERE board = ? AND keyword = ?",
                         (json.dumps(ids), _now(), r['board'], r['keyword']))
            changed += 1
    return changed

def fm_seen_read_all(board, keyword, seen_max):
    """'모두 읽음': 기준을 그 화면의 가장 큰 글 번호로 (뒤로는 가지 않음), 기준 이하의 읽은 글 기록은 정리. 새 seen_max 반환"""
    with _db() as conn, conn:
        row = conn.execute("SELECT seen_max, read_ids, found_ids FROM fm_seen WHERE board = ? AND keyword = ?", (board, keyword)).fetchone()
        new_max = max(int(seen_max), row['seen_max'] if row else 0)
        ids = [i for i in json.loads(row['read_ids']) if i > new_max] if row else []
        found = [i for i in json.loads(row['found_ids'] or '[]') if i > new_max] if row else []
        conn.execute("INSERT INTO fm_seen(board, keyword, seen_max, read_ids, found_ids, updated_at) VALUES(?, ?, ?, ?, ?, ?) "
                     "ON CONFLICT(board, keyword) DO UPDATE SET seen_max = excluded.seen_max, read_ids = excluded.read_ids, "
                     "found_ids = excluded.found_ids, updated_at = excluded.updated_at",
                     (board, keyword, new_max, json.dumps(ids), json.dumps(found), _now()))
        return new_max

def fm_links_by_group():
    """에펨코리아 화면에 붙는 FM키워드 줄(fm-keywords.user.js)용: 링크가 있는 게시판만 FM키워드 화면의 카드 순서대로
    [{id, name, links: [{board, board_name, keyword, last_opened}]}] (board_name은 카테고리 이름, ''이면 '전체')"""
    with _db() as conn:
        names = {r['key']: r['name'] or r['key'] for r in conn.execute("SELECT key, name FROM categories")}
        seen = _fm_seen_state(conn)
        out = []
        for g in conn.execute(f"SELECT id, name FROM keyword_groups ORDER BY {FM_GROUP_ORDER}").fetchall():
            links = []
            for l in _group_fm_links(conn, g['id']):
                seen_max, read_ids, found_ids = seen.get((l['board'], l['keyword']), (None, [], []))
                links.append({**l, 'board_name': names.get(l['board'], l['board']) if l['board'] else '전체',
                              'seen_max': seen_max, 'read_ids': read_ids, 'found_ids': found_ids})
            if links:
                out.append({'id': g['id'], 'name': g['name'], 'links': links})
        return out

def _group_fm_links(conn, group_id):
    return [dict(board=r['board'], keyword=r['keyword'], last_opened=r['last_opened']) for r in conn.execute(
        "SELECT board, keyword, last_opened FROM fm_links WHERE group_id = ? ORDER BY rowid", (group_id,)).fetchall()]

def add_fm_link(group_id, board, keyword):
    """게시판에 에펨코리아 바로가기 하나 추가 (FM키워드 화면의 편집). 그 게시판의 바로가기 목록 반환.
    없는 게시판·이미 있는 링크·개수 초과는 ValueError"""
    with _db() as conn, conn:
        if not conn.execute("SELECT 1 FROM keyword_groups WHERE id = ?", (group_id,)).fetchone():
            raise ValueError('존재하지 않는 게시판입니다.')
        if conn.execute("SELECT 1 FROM fm_links WHERE group_id = ? AND board = ? AND keyword = ?", (group_id, board, keyword)).fetchone():
            raise ValueError('이미 등록한 바로가기입니다.')
        if conn.execute("SELECT COUNT(*) FROM fm_links WHERE group_id = ?", (group_id,)).fetchone()[0] >= MAX_FM_LINKS_PER_GROUP:
            raise ValueError(f'바로가기는 게시판마다 {MAX_FM_LINKS_PER_GROUP}개까지 등록할 수 있습니다.')
        conn.execute("INSERT INTO fm_links(group_id, board, keyword) VALUES(?, ?, ?)", (group_id, board, keyword))
        return _group_fm_links(conn, group_id)

def reorder_fm_links(group_id, order):
    """게시판 안 바로가기 순서를 바꿈 (FM키워드 화면에서 끌어서 옮김). order는 [(board, keyword)] 전부.
    목록이 지금 바로가기와 다르면(그사이 다른 기기에서 바뀜) ValueError. 그 게시판의 바로가기 목록 반환"""
    order = [(b, k) for b, k in order]
    with _db() as conn, conn:
        rows = {(r['board'], r['keyword']): r['last_opened'] for r in conn.execute(
            "SELECT board, keyword, last_opened FROM fm_links WHERE group_id = ?", (group_id,)).fetchall()}
        if len(order) != len(set(order)) or set(order) != set(rows):
            raise ValueError('바로가기 목록이 바뀌었습니다. 새로 고친 뒤 다시 옮겨 주세요.')
        # 순서는 rowid 순이라 새 순서대로 다시 넣음 (마지막으로 연 시각은 그대로)
        conn.execute("DELETE FROM fm_links WHERE group_id = ?", (group_id,))
        conn.executemany("INSERT INTO fm_links(group_id, board, keyword, last_opened) VALUES(?, ?, ?, ?)",
                         [(group_id, b, k, rows[(b, k)]) for b, k in order])
        return _group_fm_links(conn, group_id)

def move_fm_link(from_id, to_id, board, keyword, order):
    """바로가기 하나를 다른 게시판(카드)으로 옮김 (FM키워드 화면에서 끌어서). order는 옮긴 뒤 받는 게시판의 [(board, keyword)] 전부.
    마지막으로 연 시각은 그대로. 받는 게시판에 같은 링크가 있거나 개수가 차거나 목록이 다르면 ValueError.
    (보낸 게시판의 바로가기 목록, 받는 게시판의 바로가기 목록) 반환"""
    order = [(b, k) for b, k in order]
    with _db() as conn, conn:
        if from_id == to_id or not conn.execute("SELECT 1 FROM keyword_groups WHERE id = ?", (to_id,)).fetchone():
            raise ValueError('옮길 게시판이 없습니다.')
        row = conn.execute("SELECT last_opened FROM fm_links WHERE group_id = ? AND board = ? AND keyword = ?",
                           (from_id, board, keyword)).fetchone()
        if not row:
            raise ValueError('바로가기 목록이 바뀌었습니다. 새로 고친 뒤 다시 옮겨 주세요.')
        target = {(r['board'], r['keyword']): r['last_opened'] for r in conn.execute(
            "SELECT board, keyword, last_opened FROM fm_links WHERE group_id = ?", (to_id,)).fetchall()}
        if (board, keyword) in target:
            raise ValueError('옮길 게시판에 같은 바로가기가 이미 있습니다.')
        if len(target) >= MAX_FM_LINKS_PER_GROUP:
            raise ValueError(f'바로가기는 게시판마다 {MAX_FM_LINKS_PER_GROUP}개까지 등록할 수 있습니다.')
        target[(board, keyword)] = row['last_opened']
        if len(order) != len(set(order)) or set(order) != set(target):
            raise ValueError('바로가기 목록이 바뀌었습니다. 새로 고친 뒤 다시 옮겨 주세요.')
        conn.execute("DELETE FROM fm_links WHERE group_id = ? AND board = ? AND keyword = ?", (from_id, board, keyword))
        conn.execute("DELETE FROM fm_links WHERE group_id = ?", (to_id,))
        conn.executemany("INSERT INTO fm_links(group_id, board, keyword, last_opened) VALUES(?, ?, ?, ?)",
                         [(to_id, b, k, target[(b, k)]) for b, k in order])
        return _group_fm_links(conn, from_id), _group_fm_links(conn, to_id)

def reorder_fm_groups(ids):
    """FM키워드 화면의 카드 순서를 바꿈 (사이드바 순서는 그대로). ids 순서대로 1, 2, …, 나머지는 정하지 않음(0).
    없는 게시판이 있으면 ValueError"""
    ids = list(dict.fromkeys(int(i) for i in ids))
    with _db() as conn, conn:
        known = {r[0] for r in conn.execute("SELECT id FROM keyword_groups")}
        if any(i not in known for i in ids):
            raise ValueError('존재하지 않는 게시판입니다.')
        conn.execute("UPDATE keyword_groups SET fm_position = 0")
        conn.executemany("UPDATE keyword_groups SET fm_position = ? WHERE id = ?", [(n, i) for n, i in enumerate(ids, 1)])

def remove_fm_link(group_id, board, keyword):
    """바로가기 하나 빼기. 그 게시판의 바로가기 목록 반환, 없는 링크면 None"""
    with _db() as conn, conn:
        if conn.execute("DELETE FROM fm_links WHERE group_id = ? AND board = ? AND keyword = ?", (group_id, board, keyword)).rowcount == 0:
            return None
        return _group_fm_links(conn, group_id)

def touch_fm_link(group_id, board, keyword):
    """바로가기를 누른 시각 기록 (FM키워드 화면의 '방금 전'). 기록한 시각, 없는 링크면 None"""
    now = _now()
    with _db() as conn, conn:
        if conn.execute("UPDATE fm_links SET last_opened = ? WHERE group_id = ? AND board = ? AND keyword = ?",
                        (now, group_id, board, keyword)).rowcount == 0:
            return None
    return now

def _site_label(labels, site):
    return '여러 사이트' if site == MULTI_SITE else labels[site]['name']

def keyword_pairs():
    """등록된 (카테고리, 키워드) 전부 (일시정지 포함)"""
    with _db() as conn:
        return {(r['board'], r['keyword']) for r in conn.execute("SELECT board, keyword FROM keywords")}

def save_group(group_id, name, members, merge_ids=(), folder_id=None, fm_links=None):
    """게시판 생성(group_id=None) 또는 수정. 새 키워드는 수집 대상으로 등록하고,
    어느 게시판에도 남지 않은 키워드는 수집 데이터와 함께 삭제. (게시판 ID, 삭제된 키워드 목록) 반환.
    member에 ignores(무시할 표현 목록)가 있으면 그 키워드의 표현을 바꿈 (키워드에 붙으므로 같은 키워드를 쓰는 게시판 모두에 적용).
    paused가 있으면 그 키워드의 일시정지를 바꿈 (마찬가지로 같은 키워드를 쓰는 게시판 모두에 적용).
    게시판의 사이트는 등록한 키워드의 사이트(여러 사이트면 MULTI_SITE)이며, 이름은 같은 사이트 안에서만 겹치지 않으면 됨.
    merge_ids의 게시판은 저장한 뒤 지움 (그 게시판의 키워드를 이 게시판으로 옮겨 합칠 때, 알림 설정은 이 게시판 것).
    새 게시판은 folder_id 묶음의 맨 뒤에 둠 (없으면 묶음 없이). 기존 게시판의 묶음·순서는 arrange_group으로 바꿈.
    fm_links([{board, keyword}])가 있으면 에펨코리아 바로가기를 그대로 바꿈 (None이면 그대로 두고, 합친 게시판의 것은 옮겨 옴).
    이름 중복 등은 ValueError"""
    pairs = list(dict.fromkeys((m['board'], m['keyword']) for m in members))
    if not pairs:
        raise ValueError('키워드를 하나 이상 등록해 주세요.')
    labels = site_labels()
    sites = {board_site(b) for b, _ in pairs}
    site = sites.pop() if len(sites) == 1 else MULTI_SITE
    merge_ids = [i for i in dict.fromkeys(merge_ids) if i != group_id]
    with _db() as conn, conn:
        if group_id is not None and not conn.execute("SELECT 1 FROM keyword_groups WHERE id = ?", (group_id,)).fetchone():
            raise ValueError('존재하지 않는 게시판입니다.')
        for merge_id in merge_ids:
            if not conn.execute("SELECT 1 FROM keyword_groups WHERE id = ?", (merge_id,)).fetchone():
                raise ValueError('합칠 게시판이 없습니다.')
        # 합쳐서 지울 게시판과는 이름이 같아도 됨 (FM 싼타페 + DC 싼타페 → 싼타페)
        clash = conn.execute(f"""
            SELECT id FROM keyword_groups WHERE site = ? AND name = ? AND id != ?
            {f"AND id NOT IN ({','.join('?' * len(merge_ids))})" if merge_ids else ''}
        """, (site, name, group_id or -1, *merge_ids)).fetchone()
        if clash:
            raise ValueError(f"{_site_label(labels, site)}에 같은 이름의 게시판이 이미 있습니다.")
        # 바로가기를 다시 넣어도 마지막으로 연 시각은 이어 감 (합친 게시판의 것도)
        opened = {(r['board'], r['keyword']): r['last_opened'] for r in conn.execute(
            f"SELECT board, keyword, last_opened FROM fm_links WHERE group_id IN ({','.join('?' * (len(merge_ids) + 1))})",
            (group_id or -1, *merge_ids)).fetchall()}
        merged_links = [(r['board'], r['keyword']) for merge_id in merge_ids for r in conn.execute(
            "SELECT board, keyword FROM fm_links WHERE group_id = ? ORDER BY rowid", (merge_id,)).fetchall()]
        for merge_id in merge_ids:
            conn.execute("DELETE FROM keyword_group_members WHERE group_id = ?", (merge_id,))
            # 합친 게시판을 볼 수 있던 사람은 합쳐진 게시판을 보게 (새 게시판이면 아래에서 id가 정해진 뒤)
            if group_id is not None:
                conn.execute("INSERT OR IGNORE INTO board_user_groups(user_id, group_id) SELECT user_id, ? FROM board_user_groups WHERE group_id = ?",
                             (group_id, merge_id))
            conn.execute("DELETE FROM board_user_groups WHERE group_id = ?", (merge_id,))
            conn.execute("DELETE FROM keyword_groups WHERE id = ?", (merge_id,))
        if group_id is None:
            if folder_id is not None and not conn.execute("SELECT 1 FROM group_folders WHERE id = ?", (folder_id,)).fetchone():
                raise ValueError('존재하지 않는 묶음입니다.')
            position = _end_position(conn, folder_id)
            group_id = conn.execute("INSERT INTO keyword_groups(site, name, created_at, folder_id, position) VALUES(?, ?, ?, ?, ?)",
                                    (site, name, _now(), folder_id, position)).lastrowid
        else:
            conn.execute("UPDATE keyword_groups SET site = ?, name = ? WHERE id = ?", (site, name, group_id))
            conn.execute("DELETE FROM keyword_group_members WHERE group_id = ?", (group_id,))
        conn.executemany("INSERT OR IGNORE INTO keywords(board, keyword) VALUES(?, ?)", pairs)
        conn.executemany("INSERT OR IGNORE INTO keyword_group_members(group_id, board, keyword) VALUES(?, ?, ?)",
                         [(group_id, b, k) for b, k in pairs])
        if fm_links is not None:
            conn.execute("DELETE FROM fm_links WHERE group_id = ?", (group_id,))
            links = [(l['board'], l['keyword']) for l in fm_links]
        else:
            links = merged_links
        conn.executemany("INSERT OR IGNORE INTO fm_links(group_id, board, keyword, last_opened) VALUES(?, ?, ?, ?)",
                         [(group_id, b, k, opened.get((b, k))) for b, k in dict.fromkeys(links)])
        for m in members:
            if 'ignores' in m:
                _set_keyword_ignores(conn, m['board'], m['keyword'], m['ignores'])
            if 'paused' in m:
                conn.execute("UPDATE keywords SET paused = ? WHERE board = ? AND keyword = ?",
                             (int(bool(m['paused'])), m['board'], m['keyword']))
        return group_id, _drop_orphan_keywords(conn)

# ==========================================
# 묶음 (사이드바에서 게시판을 묶어 보여 줌. 묶음 제목을 누르면 묶음 안 모든 게시판의 글)
# ==========================================
def _migrate_site_folders(conn):
    """묶음을 도입하기 전 사이드바의 사이트별 묶음을 1회 묶음으로 옮김 (여러 사이트 게시판은 '통합').
    게시판이 한 사이트뿐이면 사이트 묶음이 보이지 않았으므로 묶음을 만들지 않음"""
    if _get_meta(conn, 'site_folders_migrated'):
        return
    names = {MULTI_SITE: '통합', **SITE_NAMES}
    sites = [r['site'] for r in conn.execute("SELECT site FROM keyword_groups GROUP BY site ORDER BY MIN(position), MIN(id)")]
    if len(sites) < 2:
        sites = []
    for position, site in enumerate(sites, 1):
        folder_id = conn.execute("INSERT INTO group_folders(name, position, created_at) VALUES(?, ?, ?)",
                                 (names.get(site, site), position, _now())).lastrowid
        conn.execute("UPDATE keyword_groups SET folder_id = ? WHERE site = ?", (folder_id, site))
    _set_meta(conn, 'site_folders_migrated', '1')
    if sites:
        log_msg(f"[DB] 사이트별 게시판 묶음 {len(sites)}개를 묶음으로 이전")

def list_folders(id_limit=500, allowed=None):
    """묶음 목록 (표시 순서): 이름과 묶음 안 모든 게시판을 합친 피드 요약 (게시판과 같은 형태).
    allowed가 있으면 허락받은 게시판이 든 묶음만, 요약도 그 게시판들만"""
    with _db() as conn:
        rows = conn.execute("SELECT id, name, position FROM group_folders ORDER BY position, id").fetchall()
        if allowed is not None:
            ids = tuple(int(i) for i in allowed)
            having = {r[0] for r in conn.execute(
                f"SELECT DISTINCT folder_id FROM keyword_groups WHERE folder_id IS NOT NULL AND id IN ({','.join('?' * len(ids)) or 'NULL'})", ids)}
            rows = [r for r in rows if r['id'] in having]
        return [{'id': r['id'], 'name': r['name'], 'position': r['position'],
                 **_feed_summary(conn, id_limit, folder_id=r['id'], allowed=allowed)} for r in rows]

def save_folder(folder_id, name):
    """묶음 만들기(folder_id=None, 맨 뒤에) 또는 이름 바꾸기. 묶음 ID 반환, 이름 중복·없는 묶음은 ValueError"""
    with _db() as conn, conn:
        if conn.execute("SELECT 1 FROM group_folders WHERE name = ? AND id != ?", (name, folder_id or -1)).fetchone():
            raise ValueError('같은 이름의 묶음이 이미 있습니다.')
        if folder_id is None:
            position = _end_position(conn, None)
            return conn.execute("INSERT INTO group_folders(name, position, created_at) VALUES(?, ?, ?)",
                                (name, position, _now())).lastrowid
        if conn.execute("UPDATE group_folders SET name = ? WHERE id = ?", (name, folder_id)).rowcount == 0:
            raise ValueError('존재하지 않는 묶음입니다.')
        return folder_id

def delete_folder(folder_id):
    """묶음 삭제. 안에 있던 게시판은 지우지 않고 묶음 없이 둠. 없는 묶음이면 False"""
    with _db() as conn, conn:
        # 안의 게시판은 묶음이 있던 자리에 (묶음 안 순서대로) 놓음
        items = []
        for item in _top_items(conn):
            if item == ('f', folder_id):
                items += [('g', r[0]) for r in conn.execute(
                    "SELECT id FROM keyword_groups WHERE folder_id = ? ORDER BY position, id", (folder_id,))]
            else:
                items.append(item)
        conn.execute("UPDATE keyword_groups SET folder_id = NULL WHERE folder_id = ?", (folder_id,))
        deleted = conn.execute("DELETE FROM group_folders WHERE id = ?", (folder_id,)).rowcount > 0
        _renumber_top(conn, [i for i in items if i != ('f', folder_id)])
        return deleted

def _move(conn, table, item_id, direction, where='1 = 1', params=()):
    """같은 범위(where) 안에서 항목을 한 칸 위('up')·아래('down')로 옮기고 순서를 1부터 다시 매김"""
    ids = [r[0] for r in conn.execute(f"SELECT id FROM {table} WHERE {where} ORDER BY position, id", params)]
    if item_id not in ids:
        return
    i = ids.index(item_id)
    j = i - 1 if direction == 'up' else i + 1
    if 0 <= j < len(ids):
        ids[i], ids[j] = ids[j], ids[i]
    conn.executemany(f"UPDATE {table} SET position = ? WHERE id = ?", [(n, item_id_) for n, item_id_ in enumerate(ids, 1)])

# 맨 위 단계(사이드바에서 '전체' 아래)의 순서: 묶음 없는 게시판과 묶음을 한 줄로 섞어 position으로 정렬.
# 묶음 안 게시판의 position은 그 묶음 안 순서
def _top_items(conn):
    """맨 위 단계 항목을 표시 순서로: ('g', 게시판 ID) 또는 ('f', 묶음 ID). 같은 position이면 게시판 먼저"""
    rows = [(r[1], 0, r[0], 'g') for r in conn.execute("SELECT id, position FROM keyword_groups WHERE folder_id IS NULL")]
    rows += [(r[1], 1, r[0], 'f') for r in conn.execute("SELECT id, position FROM group_folders")]
    return [(kind, item_id) for _, _, item_id, kind in sorted(rows)]

def _renumber_top(conn, items):
    for n, (kind, item_id) in enumerate(items, 1):
        table = 'keyword_groups' if kind == 'g' else 'group_folders'
        conn.execute(f"UPDATE {table} SET position = ? WHERE id = ?", (n, item_id))

def _end_position(conn, folder_id):
    """folder_id 묶음 안(None이면 맨 위 단계)의 맨 뒤 position"""
    if folder_id is not None:
        return conn.execute("SELECT COALESCE(MAX(position), 0) + 1 FROM keyword_groups WHERE folder_id = ?", (folder_id,)).fetchone()[0]
    return max(conn.execute("SELECT COALESCE(MAX(position), 0) FROM keyword_groups WHERE folder_id IS NULL").fetchone()[0],
               conn.execute("SELECT COALESCE(MAX(position), 0) FROM group_folders").fetchone()[0]) + 1

def _move_top(conn, item, direction):
    """맨 위 단계에서 한 칸 옮김. 사이드바에 보이지 않는 빈 묶음은 건너뜀 (옮기는 것이 빈 묶음이면 그대로 한 칸)"""
    items = _top_items(conn)
    if item not in items:
        return
    filled = {r[0] for r in conn.execute("SELECT DISTINCT folder_id FROM keyword_groups WHERE folder_id IS NOT NULL")}
    hidden = lambda t: t[0] == 'f' and t[1] not in filled
    step = -1 if direction == 'up' else 1
    i = items.index(item)
    j = i + step
    while not hidden(item) and 0 <= j < len(items) and hidden(items[j]):
        j += step
    if 0 <= j < len(items):
        items.pop(i)
        items.insert(j, item)
    _renumber_top(conn, items)

def _migrate_top_order(conn):
    """묶음 없는 게시판과 묶음을 한 줄 순서로 합치기 전에는 묶음 없는 게시판이 늘 묶음보다 앞이었으므로,
    1회 그 순서대로 번호를 다시 매김"""
    if _get_meta(conn, 'top_order_merged'):
        return
    loose = [('g', r[0]) for r in conn.execute("SELECT id FROM keyword_groups WHERE folder_id IS NULL ORDER BY position, id")]
    folders = [('f', r[0]) for r in conn.execute("SELECT id FROM group_folders ORDER BY position, id")]
    _renumber_top(conn, loose + folders)
    _set_meta(conn, 'top_order_merged', '1')

def move_folder(folder_id, direction):
    """묶음을 맨 위 단계(묶음 없는 게시판과 함께)에서 한 칸 옮김. 없는 묶음이면 False"""
    with _db() as conn, conn:
        if not conn.execute("SELECT 1 FROM group_folders WHERE id = ?", (folder_id,)).fetchone():
            return False
        _move_top(conn, ('f', folder_id), direction)
        return True

def arrange_group(group_id, folder_id=..., direction=None):
    """게시판을 다른 묶음으로 옮기거나(folder_id, None이면 묶음 없음, 옮긴 묶음의 맨 뒤로) 한 칸 옮김(direction).
    묶음 안 게시판은 그 묶음 안에서, 묶음 없는 게시판은 묶음들과 섞인 맨 위 단계에서 옮김.
    게시판 이름 반환, 없는 게시판은 None, 없는 묶음은 ValueError"""
    with _db() as conn, conn:
        row = conn.execute("SELECT name, folder_id FROM keyword_groups WHERE id = ?", (group_id,)).fetchone()
        if not row:
            return None
        if folder_id is not ... and folder_id != row['folder_id']:
            if folder_id is not None and not conn.execute("SELECT 1 FROM group_folders WHERE id = ?", (folder_id,)).fetchone():
                raise ValueError('존재하지 않는 묶음입니다.')
            position = _end_position(conn, folder_id)
            conn.execute("UPDATE keyword_groups SET folder_id = ?, position = ? WHERE id = ?", (folder_id, position, group_id))
        if direction:
            current = conn.execute("SELECT folder_id FROM keyword_groups WHERE id = ?", (group_id,)).fetchone()['folder_id']
            if current is None:   # 묶음 없는 게시판은 묶음들 사이로도 옮김
                _move_top(conn, ('g', group_id), direction)
            else:
                _move(conn, 'keyword_groups', group_id, direction, 'folder_id = ?', (current,))
        return row['name']

def delete_group(group_id):
    """게시판 삭제. 다른 게시판에 없는 키워드는 수집 데이터와 함께 삭제.
    삭제된 키워드 목록 반환, 없는 게시판이면 None"""
    with _db() as conn, conn:
        conn.execute("DELETE FROM keyword_group_members WHERE group_id = ?", (group_id,))
        conn.execute("DELETE FROM board_user_groups WHERE group_id = ?", (group_id,))
        if conn.execute("DELETE FROM keyword_groups WHERE id = ?", (group_id,)).rowcount == 0:
            return None
        return _drop_orphan_keywords(conn)

def set_group_paused(group_id, paused):
    """게시판의 모든 키워드를 한 번에 일시정지하거나 다시 수집 (모은 글은 그대로, 수집만 멈춤).
    일시정지는 키워드에 붙으므로 같은 키워드를 쓰는 다른 게시판에도 함께 적용됨.
    (게시판 이름, 바꾼 키워드 수) 반환, 없는 게시판이면 None"""
    with _db() as conn, conn:
        group = conn.execute("SELECT name FROM keyword_groups WHERE id = ?", (group_id,)).fetchone()
        if not group:
            return None
        changed = conn.execute("""
            UPDATE keywords SET paused = ? WHERE EXISTS (
                SELECT 1 FROM keyword_group_members m
                WHERE m.group_id = ? AND m.board = keywords.board AND m.keyword = keywords.keyword)
        """, (int(bool(paused)), group_id)).rowcount
        return group['name'], changed

def post_exists(post_id):
    """다른 키워드로 이미 수집된 글인지 (같은 글 중복 알림 방지용)"""
    with _db() as conn:
        return conn.execute("SELECT 1 FROM posts WHERE id = ?", (str(post_id),)).fetchone() is not None

# ==========================================
# 게시판 알림 설정
# ==========================================
def load_alert_targets():
    """{(board, keyword): [{'name', 'alert', 'video_alert'}, ...]} 키워드가 등록된 게시판들의 알림 설정"""
    targets = {}
    with _db() as conn:
        for row in conn.execute("""
            SELECT m.board, m.keyword, g.name, g.alert, g.video_alert FROM keyword_group_members m
            JOIN keyword_groups g ON g.id = m.group_id ORDER BY g.id
        """):
            targets.setdefault((row['board'], row['keyword']), []).append(
                {'name': row['name'], 'alert': bool(row['alert']), 'video_alert': bool(row['video_alert'])})
    return targets

def set_group_alert(group_id, alert_type, enabled):
    """게시판 알림(전체·동영상·하루 요약) 켜기·끄기. 게시판 이름 반환, 없는 게시판이면 None"""
    if alert_type not in ('alert', 'video_alert', 'digest'):
        raise ValueError(f"지원하지 않는 알림 종류: {alert_type}")
    with _db() as conn, conn:
        row = conn.execute("SELECT name FROM keyword_groups WHERE id = ?", (group_id,)).fetchone()
        if not row:
            return None
        conn.execute(f"UPDATE keyword_groups SET {alert_type} = ? WHERE id = ?", (int(bool(enabled)), group_id))
        return row['name']

def set_group_popular(group_id, minimum):
    """인기 글 알림 기준(추천+댓글 수, 0이면 끔) 정하기. 게시판 이름 반환, 없는 게시판이면 None.
    기준을 정한 시각을 남겨, 그 전에 모은 글이 한꺼번에 알림으로 쏟아지지 않게 함"""
    with _db() as conn, conn:
        row = conn.execute("SELECT name FROM keyword_groups WHERE id = ?", (group_id,)).fetchone()
        if not row:
            return None
        conn.execute("UPDATE keyword_groups SET popular_min = ?, popular_since = ? WHERE id = ?",
                     (int(minimum), _now() if minimum else None, group_id))
        return row['name']

def popular_posts_to_alert(limit=5):
    """인기 글 알림을 켠 게시판의 글 중, 기준을 정한 뒤에 수집했고 추천+댓글이 기준 이상이 된 글 (아직 알리지 않은 것,
    원문이 삭제된 글 제외). 점수가 높은 글부터 limit개 [{글 정보(본문 포함), 'boards': [게시판 이름], 'score'}].
    같은 글이 여러 게시판에 걸리면 한 번만 (기준을 넘긴 게시판 이름을 모두 담음)"""
    with _db() as conn:
        rows = conn.execute(f"""
            SELECT p.id, {_POPULAR_SQL} AS score, g.name
            FROM keyword_groups g
            JOIN keyword_group_members gm ON gm.group_id = g.id
            JOIN keyword_posts kp ON kp.board = gm.board AND kp.keyword = gm.keyword
            JOIN posts p ON p.id = kp.post_id
            WHERE g.popular_min > 0 AND p.is_deleted = 0 AND p.created_at >= g.popular_since
              AND {_POPULAR_SQL} >= g.popular_min
              AND p.id NOT IN (SELECT post_id FROM popular_alerted)
            GROUP BY p.id, g.id
            ORDER BY score DESC, p.rowid
        """).fetchall()
    found = {}
    for r in rows:
        entry = found.setdefault(r['id'], {'score': r['score'], 'boards': []})
        entry['boards'].append(r['name'])
    ids = list(found)[:limit]
    posts = {p['id']: p for p in query_posts_by_ids(ids)}
    return [{**posts[i], **found[i]} for i in ids if i in posts]

def mark_popular_alerted(post_id):
    with _db() as conn, conn:
        conn.execute("INSERT OR IGNORE INTO popular_alerted(post_id, alerted_at) VALUES(?, ?)", (str(post_id), _now()))

SAVED_COMMENT_ALERT_META = 'saved_comment_alert'

def saved_comment_alert():
    """보관한 글에 새 댓글이 달리면 텔레그램으로 알릴지 (기본 켬)"""
    with _db() as conn:
        return _get_meta(conn, SAVED_COMMENT_ALERT_META) != '0'

def set_saved_comment_alert(enabled):
    with _db() as conn, conn:
        _set_meta(conn, SAVED_COMMENT_ALERT_META, '1' if enabled else '0')

def digest_groups():
    """하루 요약을 켠 게시판 [{'id', 'name'}]"""
    with _db() as conn:
        return [dict(r) for r in conn.execute("SELECT id, name FROM keyword_groups WHERE digest = 1 ORDER BY id")]

def digest_posts(group_id, since, limit=5):
    """게시판에 since 이후 새로 모인 글 수와, 그중 추천·댓글이 많은 글 limit개 (원문이 삭제된 글 제외)"""
    base, params = _feed_from(group_id)
    with _db() as conn:
        rows = conn.execute(f"""
            SELECT p.id, p.title, p.link, p.votes, p.comment_count, p.views
            {base} JOIN posts p ON p.id = kp.post_id
            WHERE kp.is_new = 1 AND kp.matched_at >= ? AND p.is_deleted = 0
            GROUP BY p.id
        """, params + (since,)).fetchall()
    def score(r):
        num = lambda v: int(str(v or 0).replace(',', '')) if str(v or 0).replace(',', '').isdigit() else 0
        return (num(r['votes']) + num(r['comment_count']), num(r['views']))
    top = sorted(rows, key=score, reverse=True)[:limit]
    return len(rows), [dict(r) for r in top]

# ==========================================
# 보내지 못한 텔레그램 알림 (notifier)
# ==========================================
def add_pending_alert(payload, what):
    with _db() as conn, conn:
        conn.execute("INSERT INTO pending_alerts(payload, what, created_at) VALUES(?, ?, ?)", (payload, what, _now()))

def pending_alerts(limit):
    """오래된 것부터 limit개 [{id, payload, what, attempts, created_at}]"""
    with _db() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM pending_alerts ORDER BY id LIMIT ?", (limit,))]

def delete_pending_alert(alert_id):
    with _db() as conn, conn:
        conn.execute("DELETE FROM pending_alerts WHERE id = ?", (alert_id,))

def bump_pending_alert(alert_id):
    with _db() as conn, conn:
        conn.execute("UPDATE pending_alerts SET attempts = attempts + 1 WHERE id = ?", (alert_id,))

def get_meta(key):
    with _db() as conn:
        return _get_meta(conn, key)

def set_meta(key, value):
    with _db() as conn, conn:
        _set_meta(conn, key, value)

# ==========================================
# 게시글
# ==========================================
_TAG_RE = re.compile(r'<[^>]+>')

def _plain_text(lines):
    return html.unescape(_TAG_RE.sub(' ', ' '.join(lines or []))).strip()

def _comment_key(comment):
    # 댓글 날짜는 '3 시간 전'처럼 상대 표기라 매번 바뀌므로 작성자와 내용으로 같은 댓글인지 판별
    return comment.get('author', '') + '\x1f' + ' '.join(_plain_text(comment.get('content')).split())

def _search_text(post):
    parts = [post.get('title', ''), _plain_text(post.get('content'))]
    for comment in post.get('comments', []):
        parts.append(comment.get('author', ''))
        parts.append(_plain_text(comment.get('content')))
    return ' '.join(' '.join(parts).split()).lower()

def _carry_comment_first_seen(old_comments, new_comments, now, old_all_pages=True):
    """다시 수집한 댓글에 처음 수집된 시각(first_seen)을 이어붙임. 이전에 없던 댓글만 지금 시각이 됨
    (first_seen이 없는 예전 댓글은 '예전부터 있던 댓글'로 남겨 새 댓글로 표시되지 않게 함).
    첫 화면의 댓글 페이지만 저장하던 글(old_all_pages=False)을 처음으로 모든 페이지까지 읽었을 때, 다른 페이지(other_page)에서
    처음 본 댓글은 원래 있던 댓글이므로 새 댓글로 표시하지 않음. 새 댓글로 표시한 댓글 목록을 돌려줌"""
    added = []
    remaining = {}
    for c in old_comments:
        remaining.setdefault(_comment_key(c), []).append(c.get('first_seen'))
    for c in new_comments:
        seen = remaining.get(_comment_key(c))
        if seen:
            c['first_seen'] = seen.pop(0)
        else:
            c['first_seen'] = None if c.get('other_page') and not old_all_pages else now
            if c['first_seen']:
                added.append(c)
    return added

def _upsert_post(conn, post):
    """글 저장. 이미 있던 글이면 이번에 처음 본 댓글 목록을 돌려줌"""
    now = _now()
    existing = conn.execute("""
        SELECT b.comments_json, p.all_comment_pages FROM posts p JOIN post_bodies b ON b.post_id = p.id WHERE p.id = ?
    """, (str(post['id']),)).fetchone()
    comments = [dict(c) for c in post.get('comments', [])]
    added = []
    if existing:
        added = _carry_comment_first_seen(json.loads(existing['comments_json']), comments, now, bool(existing['all_comment_pages']))
    else:
        for c in comments:
            c.setdefault('first_seen', now)
    for c in comments:
        c.pop('other_page', None)
    content_json = json.dumps(post.get('content', []), ensure_ascii=False)
    videos = post.get('videos', [])
    last_comment_at = max((c['first_seen'] for c in comments if c.get('first_seen')), default=None)
    conn.execute("""
        INSERT INTO posts(id, title, author, date, views, votes, comment_count, link, list_comment_count, all_comment_pages,
                          has_video, has_image, image_count, video_count, last_comment_at, created_at, updated_at)
        VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            title = excluded.title, author = excluded.author, date = excluded.date,
            views = excluded.views, votes = excluded.votes, comment_count = excluded.comment_count,
            link = excluded.link,
            list_comment_count = COALESCE(excluded.list_comment_count, posts.list_comment_count),
            all_comment_pages = 1,
            has_video = excluded.has_video, has_image = excluded.has_image,
            image_count = excluded.image_count, video_count = excluded.video_count, last_comment_at = excluded.last_comment_at,
            updated_at = excluded.updated_at
    """, (
        str(post['id']), post.get('title', ''), post.get('author', ''), post.get('date', ''),
        str(post.get('views', '0')), str(post.get('votes', '0')), str(post.get('comment_count', '0')),
        post.get('link', ''), post.get('list_comment_count'),
        int(bool(videos)), int(_has_image(content_json)),
        len(post_images(post.get('content', []))), len(post_videos(videos)), last_comment_at,
        now, now
    ))
    conn.execute("""
        INSERT INTO post_bodies(post_id, videos_json, content_json, comments_json, search_text) VALUES(?, ?, ?, ?, ?)
        ON CONFLICT(post_id) DO UPDATE SET
            videos_json = excluded.videos_json, content_json = excluded.content_json,
            comments_json = excluded.comments_json, search_text = excluded.search_text
    """, (
        str(post['id']), json.dumps(videos, ensure_ascii=False), content_json,
        json.dumps(comments, ensure_ascii=False), _search_text(dict(post, comments=comments))
    ))
    return added

def _link_keyword_post(conn, board, keyword, post_id, is_new):
    conn.execute(
        "INSERT OR IGNORE INTO keyword_posts(board, keyword, post_id, is_new, matched_at) VALUES(?, ?, ?, ?, ?)",
        (board, keyword, str(post_id), int(bool(is_new)), _now())
    )

def save_keyword_post(board, keyword, post, is_new):
    """새로 수집한 글을 저장하고 키워드에 연결"""
    with _db() as conn, conn:
        _upsert_post(conn, post)
        _link_keyword_post(conn, board, keyword, post['id'], is_new)

# 처음 등록할 때 최신 글 1개만 저장하던 시절에 등록한 디시 키워드는, 기동 후 첫 수집 때 목록 첫 페이지의 글로 1회 채움
# (fmkorea-scraper.fill_first_page). 채운 키워드를 'board|keyword' 목록으로 기억
FIRST_PAGE_FILLED_META = 'dc_first_page_filled'

def first_page_filled_keys():
    with _db() as conn:
        return set(json.loads(_get_meta(conn, FIRST_PAGE_FILLED_META) or '[]'))

def mark_first_page_filled(board, keyword):
    with _db() as conn, conn:
        done = set(json.loads(_get_meta(conn, FIRST_PAGE_FILLED_META) or '[]'))
        done.add(f"{board}|{keyword}")
        _set_meta(conn, FIRST_PAGE_FILLED_META, json.dumps(sorted(done), ensure_ascii=False))

def fill_keyword_posts(board, keyword, ordered_ids, new_posts):
    """키워드의 글 연결을 ordered_ids(오래된 글 → 최신 글) 순서로 다시 넣음. new_posts {id: 글}은 새로 저장하고 이미 본 글로,
    이미 연결된 글은 원래의 새 글 여부·수집 시각을 유지. 수집 순서(rowid)가 목록 순서와 같아지도록 기존 연결도 지웠다가 다시 넣음"""
    with _db() as conn, conn:
        for post_id in ordered_ids:
            if post_id in new_posts:
                _upsert_post(conn, new_posts[post_id])
                is_new, matched_at = 0, _now()
            else:
                row = conn.execute("SELECT is_new, matched_at FROM keyword_posts WHERE board = ? AND keyword = ? AND post_id = ?",
                                   (board, keyword, post_id)).fetchone()
                if not row:
                    continue
                is_new, matched_at = row['is_new'], row['matched_at']
                conn.execute("DELETE FROM keyword_posts WHERE board = ? AND keyword = ? AND post_id = ?", (board, keyword, post_id))
            conn.execute("INSERT INTO keyword_posts(board, keyword, post_id, is_new, matched_at) VALUES(?, ?, ?, ?, ?)",
                         (board, keyword, post_id, is_new, matched_at))

def update_post(post):
    """동기화로 갱신된 글 내용(조회수·댓글 등)을 저장하고 이번에 처음 본 댓글 목록을 돌려줌"""
    with _db() as conn, conn:
        return _upsert_post(conn, post)

def is_post_saved(post_id):
    with _db() as conn:
        return conn.execute("SELECT 1 FROM saved_posts WHERE post_id = ?", (str(post_id),)).fetchone() is not None

def saved_posts_to_check(minutes, exclude_ids, limit):
    """새 댓글을 확인할 보관한 글: 원문이 남아 있고, 마지막 확인이 minutes분 넘게 지났고, exclude_ids(키워드 목록으로 이미
    감시하는 글)가 아닌 글을 오래 확인 안 한 순으로 limit개. 상세 페이지를 여는 데 필요한 칸만"""
    cutoff = (datetime.now() - timedelta(minutes=minutes)).strftime('%Y-%m-%d %H:%M:%S')
    with _db() as conn:
        rows = conn.execute("""
            SELECT p.id, p.title, p.author, p.date, p.link, p.list_comment_count FROM saved_posts sp
            JOIN posts p ON p.id = sp.post_id
            WHERE p.is_deleted = 0 AND (sp.checked_at IS NULL OR sp.checked_at < ?)
            ORDER BY COALESCE(sp.checked_at, '') , sp.saved_at
        """, (cutoff,)).fetchall()
    return [dict(r) for r in rows if r['id'] not in exclude_ids][:limit]

def mark_saved_checked(post_id):
    with _db() as conn, conn:
        conn.execute("UPDATE saved_posts SET checked_at = ? WHERE post_id = ?", (_now(), str(post_id)))

def update_list_stats(post_id, views=None, votes=None, list_comment_count=None):
    """상세 페이지를 열지 않고 목록 페이지 값(조회·추천·목록 댓글 수)만 반영. None인 값은 유지"""
    with _db() as conn, conn:
        conn.execute("""
            UPDATE posts SET
                views = COALESCE(?, views), votes = COALESCE(?, votes),
                list_comment_count = COALESCE(?, list_comment_count)
            WHERE id = ?
        """, (views, votes, list_comment_count, str(post_id)))

def mark_post_deleted(post_id):
    with _db() as conn, conn:
        conn.execute("UPDATE posts SET is_deleted = 1, updated_at = ? WHERE id = ?", (_now(), str(post_id)))

def _row_to_post(row):
    keys = row.keys()
    post = {
        'id': row['id'], 'title': row['title'], 'author': row['author'], 'date': row['date'],
        'views': row['views'], 'votes': row['votes'], 'comment_count': row['comment_count'], 'link': row['link'],
        'content': json.loads(row['content_json']), 'videos': json.loads(row['videos_json']),
        'comments': json.loads(row['comments_json']), 'is_new': bool(row['is_new']),
        'list_comment_count': row['list_comment_count'],
        'read_at': row['read_at'] if 'read_at' in keys else None,
        'is_saved': bool(row['saved_at']) if 'saved_at' in keys else False
    }
    if 'keyword_links' in keys and row['keyword_links']:
        # 통합 피드: 이 글이 걸린 키워드 목록 [{board, keyword}]
        post['keywords'] = [dict(zip(('board', 'keyword'), link.split('\x1f', 1))) for link in row['keyword_links'].split('\x1e')]
    if row['is_deleted']:
        post['is_deleted'] = True
    return post

_HAS_VIDEO_SQL = "p.has_video = 1"
# 첨부 이미지가 있는 글: 에펨코리아 첨부(/files/attach/)나 수집할 때 저장한 디시 이미지(/images/dc-) 본문 img
# (이모티콘·아이콘·링크 미리보기 그림만 있는 글은 빼려고 첨부 경로로 판별)
_HAS_IMAGE_SQL = "p.has_image = 1"
# 글 표를 다시 만들 때 본문 JSON에서 이미지 여부를 계산하는 식 (_has_image와 같은 기준, LIKE는 영문 대소문자 무시)
_HAS_IMAGE_JSON_SQL = ("(content_json LIKE '%<img%' AND "
                       "(content_json LIKE '%/files/attach/%' OR content_json LIKE '%/images/dc-%'))")

def _has_image(content_json):
    lowered = content_json.lower()
    return '<img' in lowered and ('/files/attach/' in lowered or '/images/dc-' in lowered)

# 모아보기에 보일 이미지: 본문 img 중 에펨코리아 첨부(/files/attach/)와 수집할 때 저장한 디시 이미지(/images/글ID/...)
# (이모티콘·아이콘·링크 미리보기 그림은 뺌)
_IMG_SRC_RE = re.compile(r'<img\b[^>]*?\ssrc="([^"]+)"', re.I)
_MEDIA_IMAGE_RE = re.compile(r'(https?://[^/]+(/[^?#]*)?/files/attach/|/images/[a-z0-9_-]+/)', re.I)
_YOUTUBE_EMBED_RE = re.compile(r'youtube(?:-nocookie)?\.com/embed/([\w-]{6,})')

def post_images(content):
    """본문 블록에서 모아보기용 이미지 주소 (중복 제외, 본문 순서)"""
    urls = []
    for block in content or []:
        for src in _IMG_SRC_RE.findall(str(block)):
            src = html.unescape(src)
            if src.startswith('//'):
                src = 'https:' + src
            if _MEDIA_IMAGE_RE.match(src) and src not in urls:
                urls.append(src)
    return urls

def post_videos(videos):
    """동영상 목록을 모아보기 항목으로: 유튜브(미리보기 이미지 있음)·동영상 파일·그 밖의 재생 화면(iframe)"""
    items = []
    for src in videos or []:
        if not re.match(r'https?://', src or ''):
            continue
        youtube = _YOUTUBE_EMBED_RE.search(src)
        if youtube:
            items.append({'type': 'youtube', 'src': src, 'thumb': f'https://i.ytimg.com/vi/{youtube.group(1)}/hqdefault.jpg'})
        else:
            items.append({'type': 'file' if re.search(r'\.(mp4|webm|mov)([?#]|$)', src, re.I) else 'embed', 'src': src})
    return items

# 인기순 점수: 추천 수 + 댓글 수 (쉼표가 든 숫자 문자열)
_POPULAR_SQL = ("(CAST(REPLACE(p.votes, ',', '') AS INTEGER) + "
                "CAST(REPLACE(p.comment_count, ',', '') AS INTEGER))")

# 검색어 안의 작성자 조건: '작성자:닉네임' (그 사람이 쓴 글만). 화면의 검색 조건 줄도 같은 표기를 씀
SEARCH_AUTHOR_PREFIXES = ('작성자:', 'author:')

def _search_conditions(query):
    """검색어를 공백으로 나눠 모든 단어가 포함된 글만 (대소문자 무시, LIKE 특수문자 이스케이프).
    '작성자:닉네임'은 글 작성자가 그 닉네임인 글만 (단어 없이 작성자만 적어도 됨)"""
    like = lambda t: t.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
    terms, authors = [], []
    for t in [t for t in (query or '').lower().split() if t][:5]:
        prefix = next((p for p in SEARCH_AUTHOR_PREFIXES if t.startswith(p)), None)
        if prefix is None:
            terms.append(t)
        elif t[len(prefix):]:
            authors.append(t[len(prefix):])
    sql = ''.join(" AND b.search_text LIKE ? ESCAPE '\\'" for _ in terms)
    sql += ''.join(" AND p.author LIKE ? ESCAPE '\\'" for _ in authors)
    params = tuple('%' + like(t) + '%' for t in terms) + tuple(like(a) for a in authors)
    return sql, params

def recent_keyword_posts(board, keyword, limit):
    """수집기가 매 주기 비교에 쓰는 키워드별 최근 글 (최신순). 본문·댓글 JSON은 읽지 않고
    새 글 판별·목록 값 비교·상세 페이지 재요청에 필요한 칸만 반환"""
    with _db() as conn:
        rows = conn.execute("""
            SELECT p.id, p.title, p.author, p.date, p.link, p.views, p.votes, p.comment_count,
                   p.list_comment_count, p.is_deleted
            FROM keyword_posts kp JOIN posts p ON p.id = kp.post_id
            WHERE kp.board = ? AND kp.keyword = ?
            ORDER BY kp.rowid DESC LIMIT ?
        """, (board, keyword, limit)).fetchall()
    return [dict(r, is_deleted=bool(r['is_deleted'])) for r in rows]

# 안 읽은 새 글: 새 글로 수집됐고 아직 읽음 기록이 없는 글
_UNREAD_SQL = "kp.is_new = 1 AND rp.read_at IS NULL"

def query_all_posts(offset=0, limit=10, video_only=False, query=None, group_id=None, unread_since=None, deleted_only=False,
                    image_only=False, saved_only=False, folder_id=None, popular=False, since=None, allowed=None):
    """게시판에 등록된 키워드의 글을 한 번씩만(중복 제거) 최신 수집순으로 조회.
    group_id가 있으면 그 게시판만, folder_id가 있으면 그 묶음의 게시판만, query가 있으면 검색 결과.
    unread_since가 있으면 그 시각까지 수집된 안 읽은 새 글만: 그 시각 이후에 읽은 글은 계속 포함하고
    그 뒤에 수집된 글은 빼서, 보는 도중 읽음 처리나 새 글 수집이 있어도 페이지가 밀리지 않게 함.
    deleted_only면 원문이 삭제된 글만, 최근 삭제 순 (삭제된 글은 더 갱신하지 않으므로 updated_at이 삭제 확인 시각).
    saved_only면 보관함(별표를 단 글)만, 최근 보관 순.
    popular면 추천+댓글이 많은 순(보기의 순서보다 우선), since가 있으면 그 시각 이후 처음 수집한 글만"""
    search_sql, search_params = _search_conditions(query)
    feed_sql, params = _feed_from(group_id, folder_id, allowed)
    params += search_params
    # 수집 기간·안 읽은 글 조건
    filter_sql = ''
    if since is not None:
        filter_sql += "AND p.created_at >= ? "
        params += (since,)
    if unread_since is not None:
        # 그 시각 이후에 수집된 글(연결)은 빼서, 보는 도중 새 글이 위에 끼어 다음 페이지에 읽은 글이 다시 밀려 나오지 않게
        filter_sql += "AND kp.is_new = 1 AND kp.matched_at <= ? AND (rp.read_at IS NULL OR rp.first_read_at > ?)"
        params += (unread_since, unread_since)
    base = f"""
        {feed_sql}
        JOIN posts p ON p.id = kp.post_id
        {'JOIN post_bodies b ON b.post_id = p.id' if search_sql else ''}
        LEFT JOIN read_posts rp ON rp.post_id = p.id
        LEFT JOIN saved_posts sp ON sp.post_id = p.id
        WHERE 1 = 1 {f'AND {_HAS_VIDEO_SQL}' if video_only else ''} {f'AND {_HAS_IMAGE_SQL}' if image_only else ''}
            {'AND p.is_deleted = 1' if deleted_only else ''} {'AND sp.saved_at IS NOT NULL' if saved_only else ''}
            {search_sql} {filter_sql}
    """
    order = (f'{_POPULAR_SQL} DESC, last_rowid DESC' if popular else
             'p.updated_at DESC, last_rowid DESC' if deleted_only else
             'sp.saved_at DESC, last_rowid DESC' if saved_only else 'last_rowid DESC')
    with _db() as conn:
        total = conn.execute(f"SELECT COUNT(DISTINCT p.id) {base}", params).fetchone()[0]
        # 한 페이지의 글을 작은 칸만으로 먼저 고르고, 본문·댓글은 그 글들만 읽음 (모든 글의 본문을 읽지 않게)
        page = conn.execute(f"""
            SELECT p.id, MAX(kp.is_new) AS is_new, MAX(kp.rowid) AS last_rowid,
                   GROUP_CONCAT(kp.board || char(31) || kp.keyword, char(30)) AS keyword_links
            {base}
            GROUP BY p.id
            ORDER BY {order} LIMIT ? OFFSET ?
        """, params + (limit, offset)).fetchall()
        full = {r['id']: dict(r) for r in conn.execute(f"""
            SELECT p.*, b.videos_json, b.content_json, b.comments_json, rp.read_at, sp.saved_at FROM posts p
            JOIN post_bodies b ON b.post_id = p.id
            LEFT JOIN read_posts rp ON rp.post_id = p.id
            LEFT JOIN saved_posts sp ON sp.post_id = p.id
            WHERE p.id IN ({','.join('?' * len(page))})
        """, [r['id'] for r in page])}
    return total, [_row_to_post({**full[r['id']], 'is_new': r['is_new'], 'keyword_links': r['keyword_links']})
                   for r in page if r['id'] in full]

def query_media(kind, offset, limit, group_id=None, folder_id=None, popular=False, since=None, allowed=None):
    """동영상·이미지 모아보기: 피드 글의 이미지(kind='image')나 동영상('video')을 글 순서(최신 수집순 또는 인기순)대로
    한 줄로 이어 offset부터 limit개. (전체 개수, 항목 목록) 반환. 페이지는 글마다 저장해 둔 개수로 정하고,
    본문은 그 페이지에 걸친 글만 읽음"""
    count_col = 'p.image_count' if kind == 'image' else 'p.video_count'
    feed_sql, params = _feed_from(group_id, folder_id, allowed)
    since_sql = ''
    if since is not None:
        since_sql = 'AND p.created_at >= ?'
        params += (since,)
    order = f'{_POPULAR_SQL} DESC, last_rowid DESC' if popular else 'last_rowid DESC'
    with _db() as conn:
        rows = conn.execute(f"""
            SELECT p.id, {count_col} AS n, MAX(kp.rowid) AS last_rowid,
                   GROUP_CONCAT(kp.board || char(31) || kp.keyword, char(30)) AS keyword_links
            {feed_sql}
            JOIN posts p ON p.id = kp.post_id
            WHERE {count_col} > 0 {since_sql}
            GROUP BY p.id
            ORDER BY {order}
        """, params).fetchall()
        total = sum(r['n'] for r in rows)
        # 이 페이지에 걸친 글과 그 글 안에서 건너뛸 개수
        picked, start = [], 0
        for r in rows:
            if start + r['n'] > offset and start < offset + limit:
                picked.append((r, max(0, offset - start)))
            start += r['n']
            if start >= offset + limit:
                break
        bodies = {b['id']: b for b in conn.execute(f"""
            SELECT p.id, p.title, p.link, b.content_json, b.videos_json FROM posts p JOIN post_bodies b ON b.post_id = p.id
            WHERE p.id IN ({','.join('?' * len(picked))})
        """, [r['id'] for r, _ in picked])}
    items = []
    for r, skip in picked:
        body = bodies.get(r['id'])
        if not body:
            continue
        media = ([{'type': 'image', 'src': src} for src in post_images(json.loads(body['content_json']))] if kind == 'image'
                 else post_videos(json.loads(body['videos_json'])))
        post = {'id': body['id'], 'title': body['title'], 'link': body['link'],
                'keywords': [dict(zip(('board', 'keyword'), link.split('\x1f', 1))) for link in r['keyword_links'].split('\x1e')]}
        for i, m in enumerate(media):
            if i >= skip and len(items) < limit:
                items.append({**m, 'index': i + 1, 'of': len(media), 'post': post})
    return total, items

def _new_comment_ids(conn, group_id=None, folder_id=None, allowed=None):
    """이미 읽은 글 중 마지막으로 읽은 뒤 수집된 댓글이 있는 글 ID (가장 최근 새 댓글 순).
    아직 안 읽은 글은 '안 읽은 글'에 나오므로 제외"""
    base, params = _feed_from(group_id, folder_id, allowed)
    # 피드의 글만 골라 그 글의 마지막 댓글 시각과 읽은 시각을 비교 (읽은 모든 글을 훑지 않게)
    rows = conn.execute(f"""
        SELECT p.id FROM (SELECT DISTINCT kp.post_id {base}) f
        JOIN posts p ON p.id = f.post_id
        JOIN read_posts rp ON rp.post_id = p.id
        WHERE p.last_comment_at > rp.read_at
        ORDER BY p.last_comment_at DESC
    """, params).fetchall()
    return [r['id'] for r in rows]

def query_posts_by_ids(post_ids, allowed=None):
    """지정한 글들을 그 순서대로 조회 (새 댓글 모아보기: 화면을 연 때의 목록을 페이지로 나눠 보여줌)"""
    ids = [str(i) for i in post_ids if is_post_id(str(i))]
    if not ids:
        return []
    feed_sql, params = _feed_from(allowed=allowed)
    with _db() as conn:
        rows = conn.execute(f"""
            SELECT p.*, b.videos_json, b.content_json, b.comments_json, rp.read_at, sp.saved_at, MAX(kp.is_new) AS is_new,
                   GROUP_CONCAT(kp.board || char(31) || kp.keyword, char(30)) AS keyword_links
            {feed_sql}
            JOIN posts p ON p.id = kp.post_id
            JOIN post_bodies b ON b.post_id = p.id
            LEFT JOIN read_posts rp ON rp.post_id = p.id
            LEFT JOIN saved_posts sp ON sp.post_id = p.id
            WHERE p.id IN ({','.join('?' * len(ids))})
            GROUP BY p.id
        """, params + tuple(ids)).fetchall()
    by_id = {r['id']: _row_to_post(r) for r in rows}
    return [by_id[i] for i in ids if i in by_id]

# ==========================================
# 메인 대시보드·통계 화면 요약
# ==========================================
def dashboard_summary(recent_limit=3, allowed=None):
    """메인 대시보드의 키워드 게시판 카드: 오늘(0시 이후) 처음 수집한 글 수, 최근 수집한 글(제목·게시판·추천·댓글·수집 시각·읽음).
    allowed(게시판 id 묶음)가 있으면 그 게시판들의 글만 (손님)"""
    today = datetime.now().strftime('%Y-%m-%d 00:00:00')
    group_sql, group_params = '', ()
    if allowed is not None:
        ids = tuple(int(i) for i in allowed)
        group_sql, group_params = f"AND g.id IN ({','.join('?' * len(ids)) or 'NULL'})", ids
    with _db() as conn:
        # 키워드로 모은 글만 (에펨코리아 글 화면에서 보관만 한 글은 수집한 글이 아님)
        collected, collected_params = "EXISTS (SELECT 1 FROM keyword_posts kp0 WHERE kp0.post_id = p.id)", ()
        if allowed is not None:
            collected = f"""EXISTS (SELECT 1 FROM keyword_posts kp0
                JOIN (SELECT group_id, board, keyword FROM keyword_group_members UNION SELECT group_id, board, keyword FROM fm_links) gm0
                    ON gm0.board = kp0.board AND gm0.keyword = kp0.keyword
                JOIN keyword_groups g ON g.id = gm0.group_id
                WHERE kp0.post_id = p.id {group_sql})"""
            collected_params = group_params
        today_count = conn.execute(f"SELECT COUNT(*) FROM posts p WHERE p.created_at >= ? AND {collected}",
                                   (today,) + collected_params).fetchone()[0]
        rows = conn.execute(f"""
            SELECT p.id, p.title, p.votes, p.comment_count, p.created_at, rp.post_id IS NOT NULL AS is_read,
                   (SELECT g.name FROM keyword_posts kp
                    JOIN keyword_group_members gm ON gm.board = kp.board AND gm.keyword = kp.keyword
                    JOIN keyword_groups g ON g.id = gm.group_id
                    WHERE kp.post_id = p.id {group_sql} ORDER BY g.position, g.id LIMIT 1) AS group_name
            FROM posts p
            LEFT JOIN read_posts rp ON rp.post_id = p.id
            WHERE p.is_deleted = 0 AND {collected}
            ORDER BY p.created_at DESC, p.id DESC LIMIT ?
        """, group_params + collected_params + (recent_limit,)).fetchall()
    if allowed is not None:
        # 손님에게는 관리자의 읽음 기록을 보이지 않음
        rows = [{**dict(r), 'is_read': 0} for r in rows]
    return {'today_count': today_count,
            'recent': [{'id': r['id'], 'title': r['title'], 'votes': r['votes'], 'comment_count': r['comment_count'],
                        'collected_at': r['created_at'], 'is_read': bool(r['is_read']), 'group': r['group_name'] or ''}
                       for r in rows]}

def popular_by_group(since, limit=5, group_id=None, folder_id=None, allowed=None):
    """게시판별 인기글: since 이후 처음 수집한 글 중 게시판마다 추천+댓글이 많은 글 limit개 (원문이 삭제된 글 제외).
    게시판 순서는 사이드바와 같게 (묶음 없는 게시판과 묶음을 position 순으로 섞고, 묶음 안은 그 안의 순서).
    그 기간에 글이 없는 게시판은 뺌. group_id·folder_id가 있으면 그 게시판·묶음만.
    [{'id', 'name', 'site', 'posts': [{'id', 'title', 'author', 'votes', 'comment_count', 'views', 'created_at', 'is_read', 'score'}]}]"""
    where, params = '', ()
    if group_id is not None:
        where, params = 'AND g.id = ?', (group_id,)
    elif folder_id is not None:
        where, params = 'AND g.folder_id = ?', (folder_id,)
    if allowed is not None:
        ids = tuple(int(i) for i in allowed)
        where += f" AND g.id IN ({','.join('?' * len(ids)) or 'NULL'})"
        params += ids
    with _db() as conn:
        groups = conn.execute(f"""
            SELECT g.id, g.name, g.site, g.position, g.folder_id, f.position AS folder_position
            FROM keyword_groups g LEFT JOIN group_folders f ON f.id = g.folder_id
            WHERE 1 = 1 {where}
        """, params).fetchall()
        rows = conn.execute(f"""
            WITH scored AS (
                SELECT g.id AS group_id, p.id AS post_id, {_POPULAR_SQL} AS score, p.created_at
                FROM keyword_groups g
                JOIN keyword_group_members gm ON gm.group_id = g.id
                JOIN keyword_posts kp ON kp.board = gm.board AND kp.keyword = gm.keyword
                JOIN posts p ON p.id = kp.post_id
                WHERE p.is_deleted = 0 AND p.created_at >= ? {where}
                GROUP BY g.id, p.id
            ), ranked AS (
                SELECT *, ROW_NUMBER() OVER (PARTITION BY group_id ORDER BY score DESC, created_at DESC, post_id) AS rank
                FROM scored
            )
            SELECT r.group_id, r.score, p.id, p.title, p.author, p.votes, p.comment_count, p.views, p.created_at,
                   rp.post_id IS NOT NULL AS is_read
            FROM ranked r JOIN posts p ON p.id = r.post_id
            LEFT JOIN read_posts rp ON rp.post_id = p.id
            WHERE r.rank <= ?
            ORDER BY r.group_id, r.rank
        """, (since,) + params + (limit,)).fetchall()
    posts = {}
    for r in rows:
        posts.setdefault(r['group_id'], []).append(
            {'id': r['id'], 'title': r['title'], 'author': r['author'], 'votes': r['votes'], 'comment_count': r['comment_count'],
             'views': r['views'], 'created_at': r['created_at'], 'is_read': bool(r['is_read']), 'score': r['score']})
    # 사이드바 순서: 맨 위 단계(묶음 없는 게시판·묶음)를 position 순, 같으면 게시판 먼저, 묶음 안은 게시판 position 순
    def order(g):
        if g['folder_id'] is None or g['folder_position'] is None:
            return (g['position'], 0, g['id'], 0, 0)
        return (g['folder_position'], 1, g['folder_id'], g['position'], g['id'])
    return [{'id': g['id'], 'name': g['name'], 'site': g['site'], 'posts': posts[g['id']]}
            for g in sorted(groups, key=order) if g['id'] in posts]

def stats_summary(days, group_id=None, top_keywords=10, allowed=None):
    """통계 화면: 오늘까지 최근 days일 동안 처음 수집한 글 수 (같은 글은 한 번만). group_id가 있으면 그 게시판만.
    날짜별(빈 날은 0), 시간대별(0~23시), 키워드별 상위, 게시판별(늘 모든 게시판), 바로 앞 같은 기간의 글 수"""
    today = datetime.now().date()
    start = today - timedelta(days=days - 1)
    since = start.strftime('%Y-%m-%d 00:00:00')
    prev_since = (start - timedelta(days=days)).strftime('%Y-%m-%d 00:00:00')
    base, params = _feed_from(group_id, allowed=allowed)
    base += " JOIN posts p ON p.id = kp.post_id"
    with _db() as conn:
        by_day = dict(conn.execute(f"""
            SELECT substr(p.created_at, 1, 10), COUNT(DISTINCT p.id) {base}
            WHERE p.created_at >= ? GROUP BY 1
        """, params + (since,)).fetchall())
        by_hour = dict(conn.execute(f"""
            SELECT CAST(substr(p.created_at, 12, 2) AS INTEGER), COUNT(DISTINCT p.id) {base}
            WHERE p.created_at >= ? GROUP BY 1
        """, params + (since,)).fetchall())
        total, previous = conn.execute(f"""
            SELECT COUNT(DISTINCT CASE WHEN p.created_at >= ? THEN p.id END),
                   COUNT(DISTINCT CASE WHEN p.created_at < ? THEN p.id END) {base}
            WHERE p.created_at >= ?
        """, (since, since) + params + (prev_since,)).fetchone()
        keywords = conn.execute(f"""
            SELECT kp.board, kp.keyword, COUNT(DISTINCT p.id) AS count {base}
            WHERE p.created_at >= ? GROUP BY kp.board, kp.keyword ORDER BY count DESC, kp.keyword LIMIT ?
        """, params + (since, top_keywords)).fetchall()
        groups = conn.execute("""
            SELECT g.id, g.name, g.site, COUNT(DISTINCT p.id) AS count
            FROM keyword_groups g
            LEFT JOIN keyword_group_members gm ON gm.group_id = g.id
            LEFT JOIN keyword_posts kp ON kp.board = gm.board AND kp.keyword = gm.keyword
            LEFT JOIN posts p ON p.id = kp.post_id AND p.created_at >= ?
            GROUP BY g.id ORDER BY count DESC, g.position, g.id
        """, (since,)).fetchall()
    if allowed is not None:
        groups = [g for g in groups if g['id'] in allowed]
    dates = [(start + timedelta(days=i)).isoformat() for i in range(days)]
    return {'days': days, 'total': total, 'previous': previous,
            'daily': [{'date': d, 'count': by_day.get(d, 0)} for d in dates],
            'hours': [by_hour.get(h, 0) for h in range(24)],
            'keywords': [dict(r) for r in keywords],
            'groups': [dict(r) for r in groups]}

def recent_post_ids(limit_per_keyword):
    """키워드별 최근 글 ID 집합 (메인 루프가 목록의 댓글 수로 매 주기 변화를 감시하는 범위, 일시정지한 키워드는 감시 안 함)"""
    ids = set()
    with _db() as conn:
        for kw in conn.execute("SELECT board, keyword FROM keywords WHERE paused = 0").fetchall():
            ids.update(r['post_id'] for r in conn.execute(
                "SELECT post_id FROM keyword_posts WHERE board = ? AND keyword = ? ORDER BY rowid DESC LIMIT ?",
                (kw['board'], kw['keyword'], limit_per_keyword)))
    return ids

def _update_content(conn, post_id, content, post):
    """저장된 글의 본문만 바꿈 (검색 텍스트·이미지 여부도 함께)"""
    content_json = json.dumps(content, ensure_ascii=False)
    conn.execute("UPDATE post_bodies SET content_json = ?, search_text = ? WHERE post_id = ?",
                 (content_json, _search_text(post), post_id))
    conn.execute("UPDATE posts SET has_image = ?, image_count = ? WHERE id = ?",
                 (int(_has_image(content_json)), len(post_images(content)), post_id))

def fix_stored_x_embeds():
    """이미 저장된 글 중 X(트위터) '링크 자동 변환 중' 임시 상자가 남은 글을 트윗 화면으로 1회 변환"""
    from bs4 import BeautifulSoup
    from embeds import convert_x_embeds
    from sanitize import sanitize_tree
    with _db() as conn:
        if _get_meta(conn, 'x_embeds_fixed'):
            return
        rows = conn.execute("SELECT p.id, p.title, b.content_json, b.comments_json FROM posts p JOIN post_bodies b ON b.post_id = p.id "
                            "WHERE b.content_json LIKE '%twitter-tweet%'").fetchall()
    fixed = 0
    for row in rows:
        content = json.loads(row['content_json'])
        soup = BeautifulSoup('\n'.join(content), 'html.parser')
        if not convert_x_embeds(soup, soup):
            continue
        sanitize_tree(soup)
        new_content = soup.decode().split('\n')
        post = {'title': row['title'], 'content': new_content, 'comments': json.loads(row['comments_json'])}
        with _db() as conn, conn:
            _update_content(conn, row['id'], new_content, post)
        fixed += 1
    with _db() as conn, conn:
        _set_meta(conn, 'x_embeds_fixed', '1')
    if fixed:
        log_msg(f"[DB] 저장된 글의 X 트윗 카드 변환: {fixed}건")

def replace_stored_x_cards():
    """이미 저장된 글의 글자 트윗 카드(사진이 보이지 않음)를 트윗 화면(iframe)으로 1회 변환.
    같은 트윗의 화면이 이미 있으면 글자 카드만 지움"""
    from bs4 import BeautifulSoup
    from embeds import x_cards_to_iframes
    with _db() as conn:
        if _get_meta(conn, 'x_cards_to_iframes'):
            return
        rows = conn.execute("SELECT p.id, p.title, b.content_json, b.comments_json FROM posts p JOIN post_bodies b ON b.post_id = p.id "
                            "WHERE b.content_json LIKE '%x-embed%'").fetchall()
    fixed = 0
    for row in rows:
        soup = BeautifulSoup('\n'.join(json.loads(row['content_json'])), 'html.parser')
        if not x_cards_to_iframes(soup, soup):
            continue
        new_content = soup.decode().split('\n')
        post = {'title': row['title'], 'content': new_content, 'comments': json.loads(row['comments_json'])}
        with _db() as conn, conn:
            _update_content(conn, row['id'], new_content, post)
        fixed += 1
    with _db() as conn, conn:
        _set_meta(conn, 'x_cards_to_iframes', '1')
    if fixed:
        log_msg(f"[DB] 저장된 글의 X 글자 카드를 트윗 화면으로 변환: {fixed}건")

# 2026-10-31 오전~저녁 배포본은 크롬이 이미지 주소를 막는 방식이라, 에펨코리아 페이지가 불러오지 못한 이미지콘을
# '삭제된 이미지콘' 그림으로 바꾼 채 저장됨. 그 사이 수집된 글만 다시 수집해 되돌림 (기동 시 1회, fmkorea-scraper.py)
BLOCKED_IMAGECON_MARK = 'imagecon_deleted.svg'
BLOCKED_IMAGES_SINCE = '2026-10-31 08:59:00'

# 처음에는 본문만 확인해 댓글의 이미지콘이 빠졌으므로 댓글까지 보고 한 번 더 처리 (처리 여부 표시 이름을 바꿈)
BLOCKED_IMAGECONS_META = 'blocked_imagecons_refetched_with_comments'

def posts_with_blocked_imagecons():
    """이미지 차단 때문에 본문이나 댓글의 이미지콘이 '삭제됨' 그림으로 저장된 글
    [{id, link, title, author, date, list_comment_count}]. 이미 한 번 처리했으면 빈 목록"""
    mark = f'%{BLOCKED_IMAGECON_MARK}%'
    with _db() as conn:
        if _get_meta(conn, BLOCKED_IMAGECONS_META):
            return []
        rows = conn.execute("""
            SELECT p.id, p.link, p.title, p.author, p.date, p.list_comment_count FROM posts p
            JOIN post_bodies b ON b.post_id = p.id
            WHERE p.updated_at >= ? AND p.is_deleted = 0 AND (b.content_json LIKE ? OR b.comments_json LIKE ?)
        """, (BLOCKED_IMAGES_SINCE, mark, mark)).fetchall()
    return [dict(r) for r in rows]

def mark_blocked_imagecons_refetched():
    with _db() as conn, conn:
        _set_meta(conn, BLOCKED_IMAGECONS_META, '1')

# 디시 지연 로딩 때문에 3번째 이미지부터 '불러오는 중' 그림(gallview_loading_ori.gif, 저장 파일 이름의 내용 해시가 아래 값)으로
# 저장된 디시 글. 고친 수집기로 한 번 다시 수집함 (기동 시 1회, fmkorea-scraper.py)
DC_LOADING_IMAGE_HASH = '78827add6c'
DC_LOADING_IMAGES_META = 'dc_loading_images_refetched'

def posts_with_dc_loading_images():
    """'불러오는 중' 그림이 본문 이미지로 저장된 디시 글 [{id, link, title, author, date, list_comment_count}].
    이미 한 번 처리했으면 빈 목록"""
    with _db() as conn:
        if _get_meta(conn, DC_LOADING_IMAGES_META):
            return []
        rows = conn.execute("""
            SELECT p.id, p.link, p.title, p.author, p.date, p.list_comment_count FROM posts p
            JOIN post_bodies b ON b.post_id = p.id
            WHERE p.id LIKE 'dc-%' AND p.is_deleted = 0 AND b.content_json LIKE ?
        """, (f'%-{DC_LOADING_IMAGE_HASH}.%',)).fetchall()
    return [dict(r) for r in rows]

def mark_dc_loading_images_refetched():
    with _db() as conn, conn:
        _set_meta(conn, DC_LOADING_IMAGES_META, '1')

def remove_stored_duplicate_instagram_placeholders():
    """이미 저장된 글 중 인스타그램 게시물 화면(iframe)과 같은 게시물의 임시 상자가 함께 남은 글에서 상자를 1회 정리"""
    from bs4 import BeautifulSoup
    from embeds import remove_duplicate_instagram_placeholders
    with _db() as conn:
        if _get_meta(conn, 'instagram_duplicate_placeholders_removed'):
            return
        rows = conn.execute("SELECT p.id, p.title, b.content_json, b.comments_json FROM posts p JOIN post_bodies b ON b.post_id = p.id "
                            "WHERE b.content_json LIKE '%instagram-media%' AND b.content_json LIKE '%instagram.com%'").fetchall()
    fixed = 0
    for row in rows:
        soup = BeautifulSoup('\n'.join(json.loads(row['content_json'])), 'html.parser')
        if not remove_duplicate_instagram_placeholders(soup):
            continue
        new_content = soup.decode().split('\n')
        post = {'title': row['title'], 'content': new_content, 'comments': json.loads(row['comments_json'])}
        with _db() as conn, conn:
            _update_content(conn, row['id'], new_content, post)
        fixed += 1
    with _db() as conn, conn:
        _set_meta(conn, 'instagram_duplicate_placeholders_removed', '1')
    if fixed:
        log_msg(f"[DB] 인스타그램 게시물 화면과 겹친 임시 상자 정리: {fixed}건")

def remove_stored_sns_videos():
    """이미 저장된 글의 동영상 목록에서 인스타그램·X 등 SNS 게시물 화면을 1회 뺌 ('동영상' 보기에 섞이지 않도록)"""
    from embeds import is_sns_embed
    with _db() as conn:
        if _get_meta(conn, 'sns_videos_removed'):
            return
        rows = conn.execute("SELECT post_id AS id, videos_json FROM post_bodies WHERE videos_json != '[]'").fetchall()
    fixed = 0
    with _db() as conn, conn:
        for row in rows:
            videos = json.loads(row['videos_json'])
            kept = [v for v in videos if not is_sns_embed(v)]
            if len(kept) != len(videos):
                conn.execute("UPDATE post_bodies SET videos_json = ? WHERE post_id = ?", (json.dumps(kept, ensure_ascii=False), row['id']))
                conn.execute("UPDATE posts SET has_video = ?, video_count = ? WHERE id = ?",
                             (int(bool(kept)), len(post_videos(kept)), row['id']))
                fixed += 1
        _set_meta(conn, 'sns_videos_removed', '1')
    if fixed:
        log_msg(f"[DB] 동영상 목록에서 SNS 게시물 화면 정리: 글 {fixed}건")

# ==========================================
# 유지 관리 (하루 한 번: 백업, 오래된 글 정리)
# ==========================================
_BACKUP_NAME_RE = re.compile(r'board-\d{8}\.db')

def backup_db(backup_dir, keep):
    """DB를 sqlite 온라인 백업으로 하루 한 파일(board-YYYYMMDD.db)씩 복사하고 최근 keep개만 남김.
    만든 파일 경로를 반환하고, 오늘 백업이 이미 있으면 None"""
    os.makedirs(backup_dir, exist_ok=True)
    path = os.path.join(backup_dir, f"board-{datetime.now():%Y%m%d}.db")
    if os.path.exists(path):
        return None
    # 수집 중에도 일관된 사본을 만들고, 도중에 실패해도 반쪽 파일이 백업으로 남지 않게 임시 이름으로 쓴 뒤 교체
    partial = path + '.part'
    with _db() as src, closing(sqlite3.connect(partial)) as dst:
        src.backup(dst)
    os.replace(partial, path)
    backups = sorted(name for name in os.listdir(backup_dir) if _BACKUP_NAME_RE.fullmatch(name))
    for old in backups[:-keep] if keep > 0 else []:
        os.remove(os.path.join(backup_dir, old))
    return path

# 오래된 글을 한 번에 지우는 수와, 그 사이 쉬는 초 (기다리던 다른 저장이 끼어들 틈. SQLite는 최대 0.1초마다 잠금을 다시 확인함)
PRUNE_CHUNK, PRUNE_PAUSE = 20, 0.2

def _delete_in_chunks(conn, sql, ids):
    """ids를 조금씩 나눠 지우고 지운 수를 반환. sql의 {}에 물음표가 들어감"""
    deleted = 0
    for start in range(0, len(ids), PRUNE_CHUNK):
        if start:
            time.sleep(PRUNE_PAUSE)
        chunk = ids[start:start + PRUNE_CHUNK]
        with conn:
            deleted += conn.execute(sql.format(','.join('?' * len(chunk))), chunk).rowcount
    return deleted

def prune_old_posts(days, keep_per_keyword):
    """수집한 지 days일이 지난 글을 삭제하고 삭제한 글 수를 반환 (days가 0 이하면 안 함).
    보관함에 담은 글과, 각 키워드의 최근 keep_per_keyword개(새 글 판별 기준)는 남김
    (지우면 검색 1페이지에 아직 있는 오래된 글이 새 글로 다시 잡혀 알림이 감).
    지울 글은 잠그지 않고 먼저 찾음: 글 표를 통째로 읽는데, 지우는 문장 안에서 찾으면 지울 글이 없어도 다 읽을 때까지
    쓰기 잠금을 쥠 (배포 직후 NAS 디스크가 느릴 때 30초를 넘겨 다른 저장이 'database is locked'로 실패했음)"""
    if days <= 0:
        return 0
    cutoff = (datetime.now() - timedelta(days=days)).strftime('%Y-%m-%d %H:%M:%S')
    with _db() as conn:
        old = [r['id'] for r in conn.execute("""
            SELECT id FROM posts WHERE created_at < ? AND id NOT IN (SELECT post_id FROM saved_posts) AND id NOT IN (
                SELECT post_id FROM (
                    SELECT post_id, ROW_NUMBER() OVER (PARTITION BY board, keyword ORDER BY rowid DESC) AS rn
                    FROM keyword_posts
                ) WHERE rn <= ?
            )
        """, (cutoff, keep_per_keyword))]
        # 글과 키워드 연결은 외래 키(ON DELETE CASCADE)로 함께 지워짐. 찾은 뒤에 보관함에 담은 글은 남김
        deleted = _delete_in_chunks(conn, "DELETE FROM posts WHERE id IN ({}) AND id NOT IN (SELECT post_id FROM saved_posts)", old)
        if deleted:
            unread = [r['post_id'] for r in conn.execute("SELECT post_id FROM read_posts WHERE post_id NOT IN (SELECT id FROM posts)")]
            _delete_in_chunks(conn, "DELETE FROM read_posts WHERE post_id IN ({}) AND NOT EXISTS (SELECT 1 FROM posts WHERE id = read_posts.post_id)", unread)
    return deleted

def load_rejected_posts():
    """거른 글 {(board, keyword, post_id)}"""
    with _db() as conn:
        return {(r['board'], r['keyword'], r['post_id']) for r in conn.execute("SELECT board, keyword, post_id FROM rejected_posts")}

def add_rejected_post(board, keyword, post_id):
    with _db() as conn, conn:
        conn.execute("INSERT OR IGNORE INTO rejected_posts(board, keyword, post_id, rejected_at) VALUES(?, ?, ?, ?)",
                     (board, keyword, str(post_id), _now()))

def add_unalerted_post(post_id):
    """새 글로 수집했지만 알림을 보내지 않은 글로 기억"""
    with _db() as conn, conn:
        conn.execute("INSERT OR IGNORE INTO unalerted_posts(post_id, collected_at) VALUES(?, ?)", (str(post_id), _now()))

def take_unalerted_post(post_id):
    """알림을 보내지 않은 글이면 기억에서 지우고 True (다른 키워드에서 한 번만 알림을 보내도록)"""
    with _db() as conn, conn:
        return conn.execute("DELETE FROM unalerted_posts WHERE post_id = ?", (str(post_id),)).rowcount > 0

def prune_unalerted_posts(hours):
    """hours시간 지난 기억 삭제 (같은 글은 보통 같은 주기나 몇 주기 안에 다른 키워드에서도 걸림). 삭제한 수 반환"""
    cutoff = (datetime.now() - timedelta(hours=hours)).strftime('%Y-%m-%d %H:%M:%S')
    with _db() as conn, conn:
        return conn.execute("DELETE FROM unalerted_posts WHERE collected_at < ?", (cutoff,)).rowcount

def prune_rejected_posts(keep_per_keyword):
    """키워드마다 최근에 거른 keep_per_keyword개만 남기고 삭제한 수 반환.
    거른 글 기억은 검색 목록 첫 페이지에 아직 보이는 글에만 쓸모가 있으므로 오래된 것은 지워도 됨"""
    with _db() as conn, conn:
        return conn.execute("""
            DELETE FROM rejected_posts WHERE rowid IN (
                SELECT rowid FROM (
                    SELECT rowid, ROW_NUMBER() OVER (PARTITION BY board, keyword ORDER BY rejected_at DESC, rowid DESC) AS rn
                    FROM rejected_posts
                ) WHERE rn > ?
            )
        """, (keep_per_keyword,)).rowcount

def existing_post_ids(post_ids):
    """주어진 글 ID 중 DB에 남아 있는 것의 집합 (정리된 글의 이미지 폴더를 찾을 때 씀)"""
    ids = [str(i) for i in post_ids if is_post_id(str(i))]
    found = set()
    with _db() as conn:
        for start in range(0, len(ids), 500):
            chunk = ids[start:start + 500]
            found.update(r['id'] for r in conn.execute(
                f"SELECT id FROM posts WHERE id IN ({','.join('?' * len(chunk))})", chunk))
    return found

def mark_posts_read(post_ids):
    """읽음 기록 저장. 이미 읽은 글은 마지막 읽은 시각만 갱신(그 이후 달린 댓글만 '새 댓글'이 되도록),
    처음 읽은 시각은 그대로 둠. 모은 글이 아닌 ID는 저장하지 않음 (암호 없이 부르는 API라 쓸모없는 기록이 쌓이지 않게).
    저장한 글 수 반환"""
    ids = sorted(existing_post_ids(post_ids))
    if not ids:
        return 0
    now = _now()
    with _db() as conn, conn:
        conn.executemany(
            "INSERT INTO read_posts(post_id, read_at, first_read_at) VALUES(?, ?, ?) "
            "ON CONFLICT(post_id) DO UPDATE SET read_at = excluded.read_at",
            [(i, now, now) for i in ids]
        )
    return len(ids)

def mark_feed_read(kind, until, group_id=None, folder_id=None):
    """'모두 읽음'·'모두 확인': 게시판(group_id)·묶음(folder_id)·전체 피드의 글을 개수 제한 없이 한 번에 읽음 처리.
    화면이 보던 상태의 시각(until)까지 알던 것만 처리해, 그 뒤에 모인 글·달린 댓글은 그대로 새 글·새 댓글로 남김.
    kind='unread': until까지 모인 안 읽은 새 글을 읽음으로 (읽은 시각 until, 처음 읽은 시각은 지금)
    kind='comments': 읽은 뒤 새 댓글이 달린 글의 읽은 시각을 until로 (until 뒤에 달린 댓글은 계속 새 댓글).
    처리한 글 수 반환"""
    base, params = _feed_from(group_id, folder_id)
    now = _now()
    with _db() as conn, conn:
        if kind == 'unread':
            ids = [r['post_id'] for r in conn.execute(f"""
                SELECT DISTINCT kp.post_id {base}
                LEFT JOIN read_posts rp ON rp.post_id = kp.post_id
                WHERE {_UNREAD_SQL} AND kp.matched_at <= ?
            """, params + (until,))]
            conn.executemany("""
                INSERT INTO read_posts(post_id, read_at, first_read_at) VALUES(?, ?, ?)
                ON CONFLICT(post_id) DO UPDATE SET read_at = MAX(read_posts.read_at, excluded.read_at)
            """, [(i, until, now) for i in ids])
            return len(ids)
        if kind == 'comments':
            ids = [r['id'] for r in conn.execute(f"""
                SELECT p.id FROM (SELECT DISTINCT kp.post_id {base}) f
                JOIN posts p ON p.id = f.post_id
                JOIN read_posts rp ON rp.post_id = p.id
                WHERE p.last_comment_at > rp.read_at AND rp.read_at < ?
            """, params + (until,))]
            conn.executemany("UPDATE read_posts SET read_at = ? WHERE post_id = ?", [(until, i) for i in ids])
            return len(ids)
    raise ValueError(f"지원하지 않는 종류: {kind}")

def set_post_saved(post_id, saved):
    """보관함에 담기·빼기. 모은 글이 아니면 False"""
    post_id = str(post_id)
    with _db() as conn, conn:
        if not conn.execute("SELECT 1 FROM posts WHERE id = ?", (post_id,)).fetchone():
            return False
        if saved:
            conn.execute("INSERT OR IGNORE INTO saved_posts(post_id, saved_at) VALUES(?, ?)", (post_id, _now()))
        else:
            conn.execute("DELETE FROM saved_posts WHERE post_id = ?", (post_id,))
    return True

def _first_comment_no(comments):
    """첫 댓글(답글이 아닌)의 에펨코리아 댓글 번호. 번호가 없으면 None"""
    return next((c['cid'] for c in comments if c.get('cid') and not c.get('depth')), None)

def _merge_archive_comments(old, new):
    """다시 보관할 때 댓글 합치기: 지금 화면에 보이는 댓글(new)을 이미 저장한 댓글(old)에 더함. 저장한 댓글은 지우지 않음
    (다른 쪽 댓글·그 사이 지워진 댓글도 남음). 같은 댓글(에펨코리아 댓글 번호 cid)은 새 내용으로 바꾸고,
    새 댓글은 화면에서 바로 앞에 있던 댓글 뒤에 (앞 댓글이 없으면 처음 겹치는 댓글 앞에). 하나도 겹치지 않는 다른 쪽이면
    첫 댓글 번호로 앞 쪽인지 뒤 쪽인지 정해 통째로 앞이나 뒤에. 베스트 댓글(같은 댓글을 맨 위에 한 번 더 보여 주는 것)은
    새로 받은 것이 있으면 그것으로. 댓글 번호를 저장하지 않던 예전 보관은 새로 받은 댓글로 바꿈"""
    if not any(c.get('cid') for c in old):
        return list(new)
    key = lambda c: str(c['cid']) if c.get('cid') else _comment_key(c)
    best = [c for c in new if c.get('best')] or [c for c in old if c.get('best')]
    out = [c for c in old if not c.get('best')]
    fresh = [c for c in new if not c.get('best')]
    stored = {key(c) for c in out}
    known = [c for c in fresh if key(c) in stored]
    if not known:
        new_first, old_first = _first_comment_no(fresh), _first_comment_no(out)
        before = new_first is not None and old_first is not None and int(new_first) < int(old_first)
        return best + (fresh + out if before else out + fresh)
    def index(k):
        return next(i for i, c in enumerate(out) if key(c) == k)
    last = None
    for c in fresh:
        k = key(c)
        if k in stored:
            out[index(k)] = c
        elif last is None:
            out.insert(index(key(known[0])), c)
        else:
            out.insert(index(last) + 1, c)
        last = k
    return best + out

def save_fm_archive(post, mid='', board_name=''):
    """에펨코리아 글 화면에서 보관한 글 (보고 있던 화면에서 읽은 내용, fm_archive.parse_archive): 글을 저장하고 보관함에 담음.
    키워드에는 연결하지 않고 '에펨 보관함'에서만 보임 (fm_archived에 원래 에펨코리아 게시판 mid·이름과 함께, 게시판별로 묶음).
    이미 있는 글이면 본문을 새로 고치고 댓글은 더함 (_merge_archive_comments, 처음 본 댓글 시각은 이어 감).
    (처음 보관인지, 저장한 댓글 수) 반환"""
    post_id = str(post['id'])
    with _db() as conn, conn:
        first = not conn.execute("SELECT 1 FROM saved_posts WHERE post_id = ?", (post_id,)).fetchone()
        old = conn.execute("SELECT comments_json FROM post_bodies WHERE post_id = ?", (post_id,)).fetchone()
        comments = _merge_archive_comments(json.loads(old['comments_json'] or '[]'), post.get('comments', [])) if old \
            else list(post.get('comments', []))
        _upsert_post(conn, dict(post, comments=comments))
        conn.execute("INSERT INTO fm_archived(post_id, mid, board_name, archived_at) VALUES(?, ?, ?, ?) "
                     "ON CONFLICT(post_id) DO UPDATE SET mid = COALESCE(NULLIF(excluded.mid, ''), fm_archived.mid), "
                     "board_name = COALESCE(NULLIF(excluded.board_name, ''), fm_archived.board_name)",
                     (post_id, mid or '', board_name or '', _now()))
        conn.execute("INSERT OR IGNORE INTO saved_posts(post_id, saved_at) VALUES(?, ?)", (post_id, _now()))
        conn.execute("INSERT INTO read_posts(post_id, read_at, first_read_at) VALUES(?, ?, ?) "
                     "ON CONFLICT(post_id) DO UPDATE SET read_at = excluded.read_at", (post_id, _now(), _now()))
        return first, len(comments)

def _migrate_fm_archive_off_keywords(conn):
    """1회: 예전(1.10.x~1.11.1)에 FM키워드 검색에서 보관해 그 FM키워드에 연결했던 글을 키워드에서 떼어 에펨 보관함으로만.
    게시판은 그 FM키워드의 게시판 mid로 채움 (이름은 보여 줄 때 _fm_board_names).
    예전 에펨코리아 수집 키워드와 같은 (게시판, 키워드)여도 보관할 때 처음 저장된 글(글을 만든 시각 = 보관 시각)이면 뗌.
    수집해 둔 글을 나중에 보관한 것이면 그대로"""
    if _get_meta(conn, 'fm_archive_off_keywords2'):
        return
    rows = conn.execute("""
        SELECT kp.post_id, kp.board, kp.keyword, sp.saved_at FROM keyword_posts kp
        JOIN fm_links fl ON fl.board = kp.board AND fl.keyword = kp.keyword
        JOIN saved_posts sp ON sp.post_id = kp.post_id
        JOIN posts p ON p.id = kp.post_id
        WHERE (kp.board, kp.keyword) NOT IN (SELECT board, keyword FROM keywords) OR p.created_at = sp.saved_at
    """).fetchall()
    for r in rows:
        conn.execute("INSERT INTO fm_archived(post_id, mid, board_name, archived_at) VALUES(?, ?, '', ?) "
                     "ON CONFLICT(post_id) DO UPDATE SET mid = COALESCE(NULLIF(fm_archived.mid, ''), excluded.mid)",
                     (r['post_id'], r['board'], r['saved_at']))
        conn.execute("DELETE FROM keyword_posts WHERE board = ? AND keyword = ? AND post_id = ?",
                     (r['board'], r['keyword'], r['post_id']))
    _set_meta(conn, 'fm_archive_off_keywords2', '1')
    if rows:
        log_msg(f"[DB] 에펨코리아에서 보관한 글 {len(rows)}개를 FM키워드에서 떼어 에펨 보관함으로")

# '에펨 보관함': 보관함에 담은 에펨코리아 글 (글 화면에서 보관한 글과, 예전에 모아 별표를 단 에펨코리아 글).
# bkey는 묶는 게시판: 원래 게시판 mid (없으면 이름, 둘 다 없으면 '')
_FM_SAVED_CTE = """
    WITH f AS (
        SELECT p.id, sp.saved_at, sp.rowid AS srow, COALESCE(NULLIF(fa.mid, ''), fa.board_name, '') AS bkey
        FROM saved_posts sp
        JOIN posts p ON p.id = sp.post_id
        LEFT JOIN fm_archived fa ON fa.post_id = p.id
        WHERE (fa.post_id IS NOT NULL OR p.link LIKE 'https://www.fmkorea.com/%')
    ), g AS (SELECT bkey, MAX(saved_at) AS last, COUNT(*) AS n FROM f GROUP BY bkey)
"""
FM_OTHER_BOARD = '기타'

def _fm_board_names(conn):
    """{묶는 게시판: 보일 이름}: 그 게시판에서 가장 최근에 보관한 글의 게시판 이름, 없으면 등록한 카테고리 이름, 없으면 mid"""
    names = {}
    for r in conn.execute("""
        SELECT COALESCE(NULLIF(mid, ''), board_name) AS bkey, board_name FROM fm_archived
        WHERE board_name != '' ORDER BY archived_at
    """):
        names[r['bkey']] = r['board_name']
    categories = {r['key']: r['name'] for r in conn.execute("SELECT key, name FROM categories WHERE name != ''")}
    return lambda key: names.get(key) or categories.get(key) or key or FM_OTHER_BOARD

def fm_saved_summary():
    """에펨 보관함 요약: {'total', 'boards': [{'key', 'name', 'count'}] (가장 최근에 보관한 글이 있는 게시판부터)}"""
    with _db() as conn:
        name = _fm_board_names(conn)
        boards = [{'key': r['bkey'], 'name': name(r['bkey']), 'count': r['n']}
                  for r in conn.execute(f"{_FM_SAVED_CTE} SELECT bkey, n FROM g ORDER BY last DESC, bkey")]
    return {'total': sum(b['count'] for b in boards), 'boards': boards}

def query_fm_saved(offset=0, limit=10, board=None):
    """에펨 보관함의 글: 게시판별로 묶어(가장 최근에 보관한 글이 있는 게시판부터) 그 안은 최근 보관 순.
    board(묶는 게시판 키)가 있으면 그 게시판의 글만. 글마다 fm_board {key, name}. (전체 수, 글 목록)"""
    cond, params = ('WHERE f.bkey = ?', (board,)) if board is not None else ('', ())
    with _db() as conn:
        name = _fm_board_names(conn)
        total = conn.execute(f"{_FM_SAVED_CTE} SELECT COUNT(*) FROM f {cond}", params).fetchone()[0]
        page = conn.execute(f"""{_FM_SAVED_CTE}
            SELECT f.id, f.bkey FROM f JOIN g ON g.bkey = f.bkey {cond}
            ORDER BY g.last DESC, f.bkey, f.saved_at DESC, f.srow DESC LIMIT ? OFFSET ?
        """, params + (limit, offset)).fetchall()
        full = {r['id']: r for r in conn.execute(f"""
            SELECT p.*, b.videos_json, b.content_json, b.comments_json, rp.read_at, sp.saved_at, 0 AS is_new FROM posts p
            JOIN post_bodies b ON b.post_id = p.id
            JOIN saved_posts sp ON sp.post_id = p.id
            LEFT JOIN read_posts rp ON rp.post_id = p.id
            WHERE p.id IN ({','.join('?' * len(page))})
        """, [r['id'] for r in page])}
    posts = []
    for r in page:
        if r['id'] in full:
            post = _row_to_post(full[r['id']])
            post['fm_board'] = {'key': r['bkey'], 'name': name(r['bkey'])}
            posts.append(post)
    return total, posts

def fm_archive_status(post_id):
    """FM키워드 줄의 보관 단추 표시: {'saved', 'comments'(저장한 댓글 수), 'saved_at'}"""
    with _db() as conn:
        row = conn.execute("""
            SELECT sp.saved_at, b.comments_json FROM saved_posts sp JOIN post_bodies b ON b.post_id = sp.post_id WHERE sp.post_id = ?
        """, (str(post_id),)).fetchone()
    if not row:
        return {'saved': False, 'comments': 0, 'saved_at': None}
    return {'saved': True, 'comments': len(json.loads(row['comments_json'] or '[]')), 'saved_at': row['saved_at']}

def locate_post(post_id, allowed=None):
    """글이 속한 첫 게시판과 그 게시판 피드 안에서의 순번(0부터, 최신순)을 반환.
    게시판이 없으면 group은 None(통합 피드 기준). 수집되지 않은 글이면 None.
    allowed(손님이 허락받은 게시판)가 있으면 그 게시판들 안에서만 찾고, 없으면 None"""
    post_id = str(post_id)
    group_sql, group_params = '', ()
    if allowed is not None:
        ids = tuple(int(i) for i in allowed)
        group_sql, group_params = f"AND gm.group_id IN ({','.join('?' * len(ids)) or 'NULL'})", ids
    with _db() as conn:
        group_id = conn.execute(f"""
            SELECT MIN(gm.group_id) FROM keyword_posts kp
            JOIN (SELECT group_id, board, keyword FROM keyword_group_members
                  UNION SELECT group_id, board, keyword FROM fm_links) gm ON gm.board = kp.board AND gm.keyword = kp.keyword
            WHERE kp.post_id = ? {group_sql}
        """, (post_id,) + group_params).fetchone()[0]
        if allowed is not None and group_id is None:
            return None
        base, params = _feed_from(group_id)
        last = conn.execute(f"SELECT MAX(kp.rowid) {base} WHERE kp.post_id = ?", params + (post_id,)).fetchone()[0]
        if last is None:
            return None
        index = conn.execute(f"""
            SELECT COUNT(*) FROM (SELECT MAX(kp.rowid) AS last_rowid {base} GROUP BY kp.post_id)
            WHERE last_rowid > ?
        """, params + (last,)).fetchone()[0]
    return {'group': group_id, 'index': index}
