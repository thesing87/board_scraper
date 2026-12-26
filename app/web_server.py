import os
import re
import json
import gzip
import hmac
import hashlib
import time
import sqlite3
import threading
import ipaddress
import requests
from datetime import datetime, timedelta
from html import escape
from http.cookies import SimpleCookie, CookieError
from http.server import BaseHTTPRequestHandler, HTTPServer
from socketserver import ThreadingMixIn
from urllib.parse import urlparse, parse_qs, quote, unquote, unquote_to_bytes

from config import (
    log_msg,
    short_err,
    TRUST_PROXY_HEADERS,
    CHECK_INTERVAL,
    WEB_PORT,
    DDNS_URL,
    LIST_PAGE_SIZE,
    COLLECTOR_STALL_MINUTES,
    DIGEST_HOUR
)
import runtime_status
from notifier import send_telegram_message
from sites import is_post_id, board_site, site_enabled, SITE_NAMES, DC_BOARD_PREFIX, DC_GALLERY_RE
from images import image_file, IMAGE_URL_PREFIX
from storage import (
    init_db,
    keep_open,
    add_fm_link,
    fm_links_by_group,
    fm_group_found,
    fm_seen_init,
    fm_seen_found,
    fm_seen_read,
    fm_seen_read_all,
    save_fm_archive,
    fm_saved_summary,
    query_fm_saved,
    fm_archive_status,
    remove_fm_link,
    reorder_fm_groups,
    move_fm_link,
    reorder_fm_links,
    touch_fm_link,
    keyword_pairs,
    set_group_alert,
    set_group_popular,
    saved_comment_alert,
    set_saved_comment_alert,
    query_all_posts,
    query_media,
    recent_post_ids,
    mark_posts_read,
    mark_feed_read,
    set_post_saved,
    locate_post,
    list_groups,
    feed_summary,
    query_posts_by_ids,
    dashboard_summary,
    stats_summary,
    popular_by_group,
    save_group,
    delete_group,
    set_group_paused,
    category_names,
    list_categories,
    add_category,
    rename_category,
    recheck_category,
    delete_category,
    site_labels,
    set_site_label,
    list_folders,
    save_folder,
    delete_folder,
    move_folder,
    arrange_group
)
import apt_store
import comics
import videos
import video_fix
import video_convert
import video_scenes
import system_status
import user_prefs
import games
import kkachi
import bagknight
import blackbell
import blackbell_live
import hole
import minicar
import skyisle
import minicar_live
import submarine
import guests
import ledger
import accounts
import ledger_app
import photo_store
import duty
import duty_push
import holidays
import stocks
import stock_alerts
import stock_market
import ledger_push
import signup_push
import memo
import interior
import interior_live
import cards
import card_bills
import karaoke
import karaoke_auto
import karaoke_past
import karaoke_pc
import apt_trades
import fm_digest
import memes
import community
import community_read
import ev_charger
import fuel
import localai
import localai_blender
import claude_files
import claude_link
from fm_archive import parse_archive
from ev_store import ev_presets, add_ev_preset, delete_ev_preset

MAX_BODY_BYTES = 10 * 1024
# 주소마다 더 큰 본문을 받는 곳: FM키워드 줄이 찾은 새 글 제목(found)을 보내는 바로가기 요청, 보고 있던 글 화면을 보내는 보관
MAX_BODY_BYTES_BY_PATH = {'/api/ai': 9 * 1024 * 1024, '/api/games/seogo': 64 * 1024, '/api/games/kkachi': 32 * 1024, '/api/games/bagknight': 32 * 1024, '/api/games/submarine': 16 * 1024, '/api/games/minicar': 64 * 1024, '/api/games/minicar/live': 1024, '/api/games/skyisle': 16 * 1024, '/api/games/blackbell': 32 * 1024, '/api/games/blackbell/live': 64 * 1024, '/api/fm-link': 64 * 1024, '/api/ledger/memo': 64 * 1024, '/api/ledger/cards': 64 * 1024, '/api/ledger/karaoke': 64 * 1024, '/api/ledger/interior': 4 * 1024 * 1024, '/api/fm-archive': 4 * 1024 * 1024}
# Claude 연결 (/mcp·/oauth/)이 보내는 본문
MAX_CLAUDE_BODY = 256 * 1024
MAX_READ_IDS = 500
MAX_QUERY_LENGTH = 50
MAX_GROUP_NAME_LENGTH = 30
MAX_GROUP_MEMBERS = 50
MAX_KEYWORD_LENGTH = 50
MAX_IGNORES_PER_KEYWORD = 20
MAX_CATEGORY_NAME_LENGTH = 20
MAX_CATEGORY_INPUT_LENGTH = 300
MAX_SITE_NAME_LENGTH = 20
MAX_SITE_SHORT_LENGTH = 4
# 인기 글 알림 기준(추천+댓글 수)의 상한
MAX_POPULAR_MIN = 100000
# 아파트 실거래가: 관심 단지 수 상한, 단지 이름 길이, 볼 수 있는 전용면적 범위(㎡)
MAX_APT_WATCHES = 30
MAX_APT_NAME_LENGTH = 40
APT_AREA_RANGE = (10, 400)
# 실거래가 찾아보기(로그인 없이): 접속자마다 이 시간(초) 동안 새로 받는 지역 수 상한 (받아 둔 지역은 상관없음)
APT_LOOKUP_WINDOW = 600
APT_LOOKUP_LIMIT = 6
apt_lookup_log = {}
apt_lookup_lock = threading.Lock()
POSTS_PER_PAGE = 10
# 에펨코리아 바로가기: 게시판마다 최대 개수, 게시판 mid (숫자만인 값은 글 번호라 제외. ''은 사이트 전체 검색)
MAX_FM_LINKS = 30
FM_MID_RE = re.compile(r'(?![0-9]+$)[a-z0-9_]{1,40}')
# 인기순으로 볼 수 있는 기간(일). 없으면 전체 기간
POPULAR_DAYS = ('1', '7', '30')
# 검색에서 고를 수 있는 기간(일): 최근 그 기간에 수집한 글만. 없으면 전체 기간
SEARCH_DAYS = ('1', '7', '30', '90')
# 통계 화면에서 고를 수 있는 기간(일)
STATS_DAYS = ('7', '30', '90')
# 메인 대시보드 키워드 게시판 카드의 '최근 수집한 글'로 보내는 최대 개수 (카드를 키우면 그만큼 더 보임)
DASHBOARD_RECENT_MAX = 30
# 게시판별 인기글: 고를 수 있는 기간(일)과 게시판마다 보여 줄 글 수의 상한
POPULAR_BOARD_DAYS = ('1', '7', '30')
MAX_POPULAR_PER_BOARD = 10
# 첫 화면 조회를 미리 돌려 두는 간격 (_keep_warm)
WARMUP_INTERVAL_SECONDS = 30
# 수집기 멈춤을 확인하는 간격 (_watch_collector)
WATCH_INTERVAL_SECONDS = 60
WATCH_STARTED = datetime.now()

# 관리자가 켜 주지 않은 기능을 부를 때 (accounts.py)
FEATURE_DENIED = '❌ 관리자가 이 기능을 허락하지 않았어요.'
FEATURE_DENIED_PAGE = """<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>아직 쓸 수 없어요</title>
<style>body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;font-family:system-ui,-apple-system,'Apple SD Gothic Neo','Malgun Gothic',sans-serif;background:#f4f5f7;color:#1f2328}
.box{background:#fff;border-radius:14px;padding:28px 26px;max-width:340px;text-align:center;box-shadow:0 2px 12px rgba(0,0,0,.08)}
h1{font-size:18px;margin:0 0 10px}p{margin:0 0 18px;color:#57606a;line-height:1.5}a{display:inline-block;padding:9px 16px;border-radius:8px;background:#2563eb;color:#fff;text-decoration:none}
@media (prefers-color-scheme:dark){body{background:#0d1117;color:#e6edf3}.box{background:#161b22}p{color:#9198a1}}</style></head>
<body><div class="box"><h1>관리자가 이 기능을 허락하지 않았어요</h1><p>관리자에게 켜 달라고 하면 보여요.</p><a href="__BACK_HREF__">__BACK_LABEL__</a></div></body></html>
"""
GAME_DENIED = '❌ 관리자가 이 게임을 허락하지 않았어요.'
GAME_DENIED_PAGE = FEATURE_DENIED_PAGE.replace('이 기능을', '이 게임을')

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static')
STATIC_FILES = {
    # 메인 대시보드 (기능 페이지로 가는 카드와 요약)
    '/': ('dashboard.html', 'text/html; charset=utf-8'),
    '/dashboard.js': ('dashboard.js', 'application/javascript; charset=utf-8'),
    '/dashboard.css': ('dashboard.css', 'text/css; charset=utf-8'),
    # 아이디 바꾸기 창 (nav.js가 처음 열 때 읽음)
    '/account.js': ('account.js', 'application/javascript; charset=utf-8'),
    '/account.css': ('account.css', 'text/css; charset=utf-8'),
    # 관리자 페이지: 가입 요청 허락, 회원마다 쓸 기능·볼 게시판 (accounts.py)
    '/admin/': ('admin.html', 'text/html; charset=utf-8'),
    '/admin.js': ('admin.js', 'application/javascript; charset=utf-8'),
    '/admin.css': ('admin.css', 'text/css; charset=utf-8'),
    # 키워드 게시판
    '/board/': ('index.html', 'text/html; charset=utf-8'),
    '/index.html': ('index.html', 'text/html; charset=utf-8'),
    '/app.js': ('app.js', 'application/javascript; charset=utf-8'),
    # app.js에 이어 순서대로 불러오는 나머지 화면 스크립트
    '/app-feed.js': ('app-feed.js', 'application/javascript; charset=utf-8'),
    '/app-view.js': ('app-view.js', 'application/javascript; charset=utf-8'),
    '/app-community.js': ('app-community.js', 'application/javascript; charset=utf-8'),
    '/app-admin.js': ('app-admin.js', 'application/javascript; charset=utf-8'),
    '/app-main.js': ('app-main.js', 'application/javascript; charset=utf-8'),
    '/app.css': ('app.css', 'text/css; charset=utf-8'),
    # 전기차 vs 내연기관 유지비 계산기
    '/ev/': ('ev.html', 'text/html; charset=utf-8'),
    '/ev.js': ('ev.js', 'application/javascript; charset=utf-8'),
    # 충전기 빈자리 알림 (관리자만, ev_charger.py)
    '/charger/': ('charger.html', 'text/html; charset=utf-8'),
    '/charger.js': ('charger.js', 'application/javascript; charset=utf-8'),
    '/charger.css': ('charger.css', 'text/css; charset=utf-8'),
    # 주유비 (지역·둘레의 싼 주유소, 자주 가는 곳, 변동 기록, fuel.py). 지도는 fuel-map.js, 지도 그림은 /api/fuel/tile/
    '/fuel/': ('fuel.html', 'text/html; charset=utf-8'),
    '/fuel.js': ('fuel.js', 'application/javascript; charset=utf-8'),
    '/fuel-map.js': ('fuel-map.js', 'application/javascript; charset=utf-8'),
    '/fuel.css': ('fuel.css', 'text/css; charset=utf-8'),
    # 로컬 AI (관리자만, localai.py): 집 PC 전원, 대화·그림·영상·소리·3D·도트 (도트 창 ai-dots.js, 블렌더 작품 ai-blender.js, 돌려 보는 화면 ai-model.js는 three.js를 씀: /vendor/three/)
    '/ai/': ('ai.html', 'text/html; charset=utf-8'),
    '/ai.js': ('ai.js', 'application/javascript; charset=utf-8'),
    '/ai-power.js': ('ai-power.js', 'application/javascript; charset=utf-8'),
    '/ai-model.js': ('ai-model.js', 'application/javascript; charset=utf-8'),
    '/ai-dots.js': ('ai-dots.js', 'application/javascript; charset=utf-8'),
    '/ai-blender.js': ('ai-blender.js', 'application/javascript; charset=utf-8'),
    '/ai.css': ('ai.css', 'text/css; charset=utf-8'),
    '/ai-send.js': ('ai-send.js', 'application/javascript; charset=utf-8'),
    # 수집 통계
    '/stats/': ('stats.html', 'text/html; charset=utf-8'),
    '/stats.js': ('stats.js', 'application/javascript; charset=utf-8'),
    '/stats.css': ('stats.css', 'text/css; charset=utf-8'),
    # 아파트 실거래가
    '/apt/': ('apt.html', 'text/html; charset=utf-8'),
    '/apt.js': ('apt.js', 'application/javascript; charset=utf-8'),
    '/apt-regions.js': ('apt-regions.js', 'application/javascript; charset=utf-8'),
    '/apt.css': ('apt.css', 'text/css; charset=utf-8'),
    # 게임 (목록 /games/, 스도쿠 /games/sudoku/, 서고의 밤 /games/seogo/, 까치네 과일청 /games/kkachi/, 배낭 기사 /games/bagknight/, 심해 잠수정 /games/submarine/, 거실 그랑프리 /games/minicar/, 구름섬 날씨지기 /games/skyisle/, 꿀꺽 구멍 /games/hole/, 검은 종 /games/blackbell/)
    '/games/': ('games.html', 'text/html; charset=utf-8'),
    '/games.js': ('games.js', 'application/javascript; charset=utf-8'),
    '/games.css': ('games.css', 'text/css; charset=utf-8'),
    '/game-full.js': ('game-full.js', 'application/javascript; charset=utf-8'),
    '/game-share.js': ('game-share.js', 'application/javascript; charset=utf-8'),
    '/game-share.css': ('game-share.css', 'text/css; charset=utf-8'),
    '/game-join.js': ('game-join.js', 'application/javascript; charset=utf-8'),
    '/game-join.css': ('game-join.css', 'text/css; charset=utf-8'),
    '/games/sudoku/': ('sudoku.html', 'text/html; charset=utf-8'),
    '/sudoku.js': ('sudoku.js', 'application/javascript; charset=utf-8'),
    '/sudoku-engine.js': ('sudoku-engine.js', 'application/javascript; charset=utf-8'),
    '/sudoku.css': ('sudoku.css', 'text/css; charset=utf-8'),
    '/games/seogo/': ('seogo.html', 'text/html; charset=utf-8'),
    '/seogo.js': ('seogo.js', 'application/javascript; charset=utf-8'),
    '/seogo-sim.js': ('seogo-sim.js', 'application/javascript; charset=utf-8'),
    '/seogo-art.js': ('seogo-art.js', 'application/javascript; charset=utf-8'),
    '/seogo-art2.js': ('seogo-art2.js', 'application/javascript; charset=utf-8'),
    '/seogo-art3.js': ('seogo-art3.js', 'application/javascript; charset=utf-8'),
    '/seogo-art4.js': ('seogo-art4.js', 'application/javascript; charset=utf-8'),
    '/seogo-quest.js': ('seogo-quest.js', 'application/javascript; charset=utf-8'),
    '/seogo-deep.js': ('seogo-deep.js', 'application/javascript; charset=utf-8'),
    '/seogo-pen.js': ('seogo-pen.js', 'application/javascript; charset=utf-8'),
    '/seogo-draw.js': ('seogo-draw.js', 'application/javascript; charset=utf-8'),
    '/seogo-music.js': ('seogo-music.js', 'application/javascript; charset=utf-8'),
    '/seogo.css': ('seogo.css', 'text/css; charset=utf-8'),
    '/games/kkachi/': ('kkachi.html', 'text/html; charset=utf-8'),
    '/kkachi.js': ('kkachi.js', 'application/javascript; charset=utf-8'),
    '/kkachi-sim.js': ('kkachi-sim.js', 'application/javascript; charset=utf-8'),
    '/kkachi-atlas.js': ('kkachi-atlas.js', 'application/javascript; charset=utf-8'),
    '/kkachi-art.js': ('kkachi-art.js', 'application/javascript; charset=utf-8'),
    '/kkachi-draw.js': ('kkachi-draw.js', 'application/javascript; charset=utf-8'),
    '/kkachi-sound.js': ('kkachi-sound.js', 'application/javascript; charset=utf-8'),
    '/kkachi.css': ('kkachi.css', 'text/css; charset=utf-8'),
    '/games/bagknight/': ('bagknight.html', 'text/html; charset=utf-8'),
    '/bagknight.css': ('bagknight.css', 'text/css; charset=utf-8'),
    **{f'/{name}.js': (f'{name}.js', 'application/javascript; charset=utf-8')
       for name in ('bagknight-rules', 'bagknight-art', 'bagknight-reel', 'bagknight-draw', 'bagknight-cast', 'bagknight-bag', 'bagknight-play', 'bagknight-skill', 'bagknight-arms', 'bagknight-map', 'bagknight-scene', 'bagknight')},
    '/games/submarine/': ('submarine.html', 'text/html; charset=utf-8'),
    '/submarine.css': ('submarine.css', 'text/css; charset=utf-8'),
    **{f'/{name}.js': (f'{name}.js', 'application/javascript; charset=utf-8')
       for name in ('submarine-rules', 'submarine-sea', 'submarine-view', 'submarine-sound', 'submarine')},
    '/games/minicar/': ('minicar.html', 'text/html; charset=utf-8'),
    '/minicar.css': ('minicar.css', 'text/css; charset=utf-8'),
    **{f'/{name}.js': (f'{name}.js', 'application/javascript; charset=utf-8')
       for name in ('minicar-rules', 'minicar-tracks', 'minicar-view', 'minicar-sound', 'minicar-live', 'minicar')},
    '/games/skyisle/': ('skyisle.html', 'text/html; charset=utf-8'),
    '/skyisle.css': ('skyisle.css', 'text/css; charset=utf-8'),
    **{f'/{name}.js': (f'{name}.js', 'application/javascript; charset=utf-8')
       for name in ('skyisle-rules', 'skyisle-roads', 'skyisle-sim', 'skyisle-draw', 'skyisle-sound', 'skyisle')},
    '/games/hole/': ('hole.html', 'text/html; charset=utf-8'),
    '/hole-model.js': ('hole-model.js', 'application/javascript; charset=utf-8'),
    '/hole.css': ('hole.css', 'text/css; charset=utf-8'),
    '/hole-stages.js': ('hole-stages.js', 'application/javascript; charset=utf-8'),
    '/hole.js': ('hole.js', 'application/javascript; charset=utf-8'),
    '/games/blackbell/': ('blackbell.html', 'text/html; charset=utf-8'),
    '/blackbell.css': ('blackbell.css', 'text/css; charset=utf-8'),
    '/blackbell-rules.js': ('blackbell-rules.js', 'application/javascript; charset=utf-8'),
    '/blackbell-map.js': ('blackbell-map.js', 'application/javascript; charset=utf-8'),
    '/blackbell-foes.js': ('blackbell-foes.js', 'application/javascript; charset=utf-8'),
    '/blackbell-sim.js': ('blackbell-sim.js', 'application/javascript; charset=utf-8'),
    '/blackbell-daily.js': ('blackbell-daily.js', 'application/javascript; charset=utf-8'),
    '/blackbell-hud.js': ('blackbell-hud.js', 'application/javascript; charset=utf-8'),
    '/blackbell-panels.js': ('blackbell-panels.js', 'application/javascript; charset=utf-8'),
    '/blackbell-crew.js': ('blackbell-crew.js', 'application/javascript; charset=utf-8'),
    '/blackbell-live.js': ('blackbell-live.js', 'application/javascript; charset=utf-8'),
    '/blackbell-mates.js': ('blackbell-mates.js', 'application/javascript; charset=utf-8'),
    '/blackbell-light.js': ('blackbell-light.js', 'application/javascript; charset=utf-8'),
    '/blackbell-actor.js': ('blackbell-actor.js', 'application/javascript; charset=utf-8'),
    '/blackbell-stage.js': ('blackbell-stage.js', 'application/javascript; charset=utf-8'),
    '/blackbell-fx.js': ('blackbell-fx.js', 'application/javascript; charset=utf-8'),
    '/blackbell-view.js': ('blackbell-view.js', 'application/javascript; charset=utf-8'),
    '/blackbell-sound.js': ('blackbell-sound.js', 'application/javascript; charset=utf-8'),
    '/blackbell.js': ('blackbell.js', 'application/javascript; charset=utf-8'),
    # 만화 뷰어 (NAS 만화 폴더, 로그인 필요)
    '/videos/': ('videos.html', 'text/html; charset=utf-8'),
    '/videos.js': ('videos.js', 'application/javascript; charset=utf-8'),
    '/videos-kit.js': ('videos-kit.js', 'application/javascript; charset=utf-8'),
    '/videos.css': ('videos.css', 'text/css; charset=utf-8'),
    '/comics/': ('comics.html', 'text/html; charset=utf-8'),
    '/comics.js': ('comics.js', 'application/javascript; charset=utf-8'),
    '/comics.css': ('comics.css', 'text/css; charset=utf-8'),
    # 가계부 (여럿이 함께 쓰는 지출 기록, 관리자가 허락한 사람만)
    '/ledger/': ('ledger.html', 'text/html; charset=utf-8'),
    '/ledger.js': ('ledger.js', 'application/javascript; charset=utf-8'),
    '/ledger.css': ('ledger.css', 'text/css; charset=utf-8'),
    # 근무표 (가계부 계정으로 로그인, 멤버 모두가 고침)
    '/duty/': ('duty.html', 'text/html; charset=utf-8'),
    '/duty.js': ('duty.js', 'application/javascript; charset=utf-8'),
    '/duty.css': ('duty.css', 'text/css; charset=utf-8'),
    # 메모 (가계부 계정, YeYe홈 앱의 메모 탭)
    '/memo/': ('memo.html', 'text/html; charset=utf-8'),
    '/memo.js': ('memo.js', 'application/javascript; charset=utf-8'),
    '/memo.css': ('memo.css', 'text/css; charset=utf-8'),
    # YeYe홈 앱의 홈 탭: 가계부·근무표 요약 (가계부 로그인)
    '/yeye/': ('yeye.html', 'text/html; charset=utf-8'),
    '/yeye.js': ('yeye.js', 'application/javascript; charset=utf-8'),
    '/yeye.css': ('yeye.css', 'text/css; charset=utf-8'),
    # 주식 (토스증권 잔고 + 다른 증권사 직접 입력, 가계부 관리자만)
    '/stocks/': ('stocks.html', 'text/html; charset=utf-8'),
    '/stocks.js': ('stocks.js', 'application/javascript; charset=utf-8'),
    '/stocks.css': ('stocks.css', 'text/css; charset=utf-8'),
    # 노래 녹음 (휴대폰 앱이 녹음해 올린 것을 듣기, 가계부 관리자만)
    '/karaoke/': ('karaoke.html', 'text/html; charset=utf-8'),
    '/karaoke.js': ('karaoke.js', 'application/javascript; charset=utf-8'),
    '/karaoke.css': ('karaoke.css', 'text/css; charset=utf-8'),
    '/karaoke-live.js': ('karaoke-live.js', 'application/javascript; charset=utf-8'),
    # 음정 연습에서 들려주는 피아노 소리 (단3도마다 하나, 파#2~도6)
    **{f'/piano/{m}.mp3': (f'piano/{m}.mp3', 'audio/mpeg') for m in range(42, 85, 3)},
    # 노래 듣기의 기준음 (같은 녹음을 천천히 작아지게 고친 6초)
    **{f'/piano/long/{m}.mp3': (f'piano/long/{m}.mp3', 'audio/mpeg') for m in range(42, 85, 3)},
    # 오늘의 밈 (디시 실베·싱갤 개념글 제목에서 갑자기 많이 나온 말, 누구나)
    '/memes/': ('memes.html', 'text/html; charset=utf-8'),
    '/memes.js': ('memes.js', 'application/javascript; charset=utf-8'),
    '/memes.css': ('memes.css', 'text/css; charset=utf-8'),
    # 3D 인테리어 (가계부 계정으로 함께 쓰는 방·가구 배치 도면, three.js는 /vendor/three/)
    '/interior/': ('interior.html', 'text/html; charset=utf-8'),
    '/interior.js': ('interior.js', 'application/javascript; charset=utf-8'),
    '/interior.css': ('interior.css', 'text/css; charset=utf-8'),
    '/interior-avatar.js': ('interior-avatar.js', 'application/javascript; charset=utf-8'),
    '/interior-pose.js': ('interior-pose.js', 'application/javascript; charset=utf-8'),
    '/interior-town.js': ('interior-town.js', 'application/javascript; charset=utf-8'),
    '/interior-art.js': ('interior-art.js', 'application/javascript; charset=utf-8'),
    '/interior-furniture.js': ('interior-furniture.js', 'application/javascript; charset=utf-8'),
    # 모든 페이지 공통 디자인 토큰·바로가기 메뉴
    '/tokens.css': ('tokens.css', 'text/css; charset=utf-8'),
    '/nav.js': ('nav.js', 'application/javascript; charset=utf-8'),
    # 가계부·메모 사진 (원본 올리기·크게 보기 확대·받기)
    '/photo-kit.js': ('photo-kit.js', 'application/javascript; charset=utf-8'),
    '/nav.css': ('nav.css', 'text/css; charset=utf-8'),
    '/tabbar.css': ('tabbar.css', 'text/css; charset=utf-8'),
    # YeYe홈 '노란 집' 모습 (홈·가계부·근무표·메모)
    '/yellow.css': ('yellow.css', 'text/css; charset=utf-8'),
    # YeYe홈 탭들의 설정 화면이 함께 쓰는 모양과 알림 스위치
    '/settings.css': ('settings.css', 'text/css; charset=utf-8'),
    '/settings.js': ('settings.js', 'application/javascript; charset=utf-8'),
    # 카드 실적 (가계부 계정, YeYe홈 앱의 카드 탭). 예전 '카드 혜택 한도'(/card/)는 여기로 보냄
    '/cards/': ('cards.html', 'text/html; charset=utf-8'),
    '/cards.js': ('cards.js', 'application/javascript; charset=utf-8'),
    '/cards.css': ('cards.css', 'text/css; charset=utf-8'),
    # 휴대폰 홈 화면에 앱처럼 추가할 때 쓰는 앱 정보와 아이콘
    '/manifest.webmanifest': ('manifest.webmanifest', 'application/manifest+json; charset=utf-8'),
    '/icon-192.png': ('icon-192.png', 'image/png'),
    '/icon-512.png': ('icon-512.png', 'image/png'),
    '/apple-touch-icon.png': ('apple-touch-icon.png', 'image/png'),
}

# 본문 HTML은 저장 시 정화되지만, 스크립트는 같은 출처의 app.js만 실행되도록 브라우저 차원에서 한 번 더 제한
CONTENT_SECURITY_POLICY = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src * data: blob:; media-src * data: blob:; frame-src https: http:; "
    "connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
)

# 전송 줄이기: 글자로 된 응답(화면 파일·JSON)은 브라우저가 받을 수 있으면 gzip으로 줄여 보내고,
# GET 응답에는 내용 지문(ETag)을 붙여 브라우저가 가진 것과 같으면 본문 없이 304로 답함
COMPRESS_MIN_BYTES = 1024
# 브라우저가 보관하되 쓸 때마다 서버에 확인 (배포 직후에도 옛 파일을 쓰지 않음). 공용 캐시에는 두지 않음
REVALIDATE = 'private, no-cache'
COMPRESS_LEVEL = 5
COMPRESS_TYPES = ('text/', 'application/json', 'application/javascript', 'application/manifest+json')
# 화면 파일은 압축한 결과를 기억 {파일 경로: (수정 시각, 크기, 원본, 지문, 압축본)}
_static_cache = {}
_static_cache_lock = threading.Lock()

def _etag(body):
    return '"' + hashlib.sha1(body).hexdigest()[:20] + '"'

def _accepts_gzip(headers):
    return any(part.split(';')[0].strip().lower() == 'gzip' and not part.replace(' ', '').lower().endswith(';q=0')
               for part in (headers.get('Accept-Encoding') or '').split(','))

def _etag_matches(headers, etag):
    given = headers.get('If-None-Match') or ''
    # 프록시가 압축하며 약한 지문(W/)으로 바꿔 돌려보내도 같은 것으로 봄
    return etag in [tag.strip().removeprefix('W/') for tag in given.split(',')]

def load_static(path):
    """화면 파일의 (원본, 지문, 압축본). 파일이 바뀌지 않았으면 기억해 둔 것을 씀"""
    stat = os.stat(path)
    key = (stat.st_mtime_ns, stat.st_size)
    with _static_cache_lock:
        cached = _static_cache.get(path)
        if cached and cached[0] == key:
            return cached[1:]
    with open(path, 'rb') as f:
        content = f.read()
    entry = (content, _etag(content), gzip.compress(content, COMPRESS_LEVEL, mtime=0))
    with _static_cache_lock:
        _static_cache[path] = (key,) + entry
    return entry

# 비밀번호 무차별 대입 방지: IP별로 일정 시간 내 실패 횟수를 넘기면 잠금
AUTH_MAX_FAILURES = 5
AUTH_WINDOW_SECONDS = 600
AUTH_LOCKOUT_SECONDS = 600
auth_failures = {}
auth_lock = threading.Lock()

# 가입 요청 남발 방지: 같은 IP에서 이 시간(초) 안에 이 횟수까지만 가입 요청을 받음 (요청마다 비밀번호 해시로 CPU를 씀)
SIGNUP_MAX_PER_IP = 3
SIGNUP_WINDOW_SECONDS = 3600
signup_times = {}   # {IP: [가입 요청을 받은 시각, ...]}


def _signup_allowed(ip):
    """이 IP가 지금 가입 요청을 더 보낼 수 있는지 (오래된 기록은 지움)"""
    now = time.time()
    with auth_lock:
        for key in [k for k, times in signup_times.items() if times[-1] + SIGNUP_WINDOW_SECONDS < now]:
            del signup_times[key]
        recent = [t for t in signup_times.get(ip, []) if t + SIGNUP_WINDOW_SECONDS >= now]
        return len(recent) < SIGNUP_MAX_PER_IP


def _record_signup(ip):
    now = time.time()
    with auth_lock:
        signup_times[ip] = [t for t in signup_times.get(ip, []) if t + SIGNUP_WINDOW_SECONDS >= now] + [now]

# 관리자 암호는 없어요: 관리자는 로그인한 계정(원래 관리자·관리자 권한을 받은 회원)으로만 확인해요 (accounts.py).
# 화면은 로그인 답의 token(자기 로그인 값)을 localStorage admin_token에 기억해 관리 요청에 씀 (로그아웃·권한을 빼면 풀림).
# FM키워드 줄(에펨코리아에서 도는 스크립트)은 원래 관리자가 관리자 페이지에서 만든 스크립트 키를 씀

def board_key_from_input(text):
    """관리 화면에 입력한 갤러리 주소나 키에서 카테고리 키를 뽑음. 알아볼 수 없으면 None (에펨코리아는 수집하지 않음)
    - 디시인사이드 갤러리: 'https://gall.dcinside.com/board/lists/?id=car_new1', 'dc:car_new1' → 'dc:car_new1'
      (마이너·미니 갤러리는 주소 형태가 달라 아직 지원하지 않음)"""
    text = (text or '').strip()
    if text.lower().startswith(DC_BOARD_PREFIX):
        gallery = text[len(DC_BOARD_PREFIX):].strip().lower()
        return DC_BOARD_PREFIX + gallery if DC_GALLERY_RE.fullmatch(gallery) else None
    if any(ch in text for ch in '/?.:'):
        url = urlparse(text if '://' in text else 'https://' + text)
        host = (url.hostname or '').lower()
        if host == 'dcinside.com' or host.endswith('.dcinside.com'):
            gallery = parse_qs(url.query).get('id', [''])[0].lower()
            if not url.path.startswith('/board/') or not DC_GALLERY_RE.fullmatch(gallery):
                return None
            return DC_BOARD_PREFIX + gallery
    return None

# 접속자가 연결을 끊었거나 멈춘 것 (정상): 오류 기록·500 응답 없이 조용히 끝냄.
# TimeoutError는 아래 연결 타임아웃(KeywordAPIServer.timeout) 동안 주고받는 것이 없었을 때
CLIENT_GONE = (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, TimeoutError)

# 소켓이 읽기·쓰기 한 번에 이만큼(초) 멈추면 연결을 끊음 (전체 요청 시간 제한이 아님: 영상·업로드처럼 계속 오가면 상관없음).
# 없으면 연결만 열고 아무것도 보내지 않거나 받다 멈춘 접속이 스레드를 영원히 붙잡음
CONNECTION_TIMEOUT = int(os.environ.get('WEB_CONNECTION_TIMEOUT') or 60)

# HTTPS 응답에 붙이는 HSTS: 브라우저가 180일 동안 이 사이트(모든 포트)를 HTTPS로만 엶. 하위 도메인은 건드리지 않음
HSTS_HEADER = 'max-age=15552000'

class ThreadedHTTPServer(ThreadingMixIn, HTTPServer):
    """요청마다 새로운 스레드를 독립 할당하여 동기 블로킹 및 접속 지연을 차단"""
    daemon_threads = True
    request_queue_size = 128   # 받아 주기를 기다리는 연결 수. 파이썬 기본값 5로는 화면이 파일 수십 개를 한꺼번에 부르면 넘쳐서 거부되거나 0.5~1초씩 늦음

def client_ip(peer, headers, trust_proxy=None):
    """암호 실패 잠금·로그에 쓸 접속자 IP. 역방향 프록시를 믿도록 설정했고(TRUST_PROXY_HEADERS) 내부 주소에서 온 요청이면
    프록시가 넣은 실제 IP를 씀: X-Real-IP, 없으면 X-Forwarded-For의 마지막 값 (앞쪽은 접속자가 꾸며 보낼 수 있음)"""
    trust_proxy = TRUST_PROXY_HEADERS if trust_proxy is None else trust_proxy
    try:
        if not trust_proxy or not ipaddress.ip_address(peer).is_private:
            return peer
        forwarded = (headers.get('X-Real-IP') or '').strip() or (headers.get('X-Forwarded-For') or '').split(',')[-1].strip()
        return str(ipaddress.ip_address(forwarded)) if forwarded else peer
    except ValueError:
        return peer

def _is_locked_out(ip):
    with auth_lock:
        entry = auth_failures.get(ip)
        if not entry:
            return False
        if entry.get('locked_until', 0) > time.time():
            return True
        if entry['first_failure'] + AUTH_WINDOW_SECONDS < time.time():
            del auth_failures[ip]
        return False

def _record_auth_failure(ip):
    now = time.time()
    with auth_lock:
        entry = auth_failures.get(ip)
        if not entry or entry['first_failure'] + AUTH_WINDOW_SECONDS < now:
            entry = {'first_failure': now, 'count': 0}
            auth_failures[ip] = entry
        entry['count'] += 1
        if entry['count'] >= AUTH_MAX_FAILURES:
            entry['locked_until'] = now + AUTH_LOCKOUT_SECONDS
            log_msg(f"[API] 인증 {AUTH_MAX_FAILURES}회 실패 → {ip} {AUTH_LOCKOUT_SECONDS}초 차단", "WARN")

def _clear_auth_failures(ip):
    with auth_lock:
        auth_failures.pop(ip, None)

# 회원(accounts.py)에게는 관리자 한 사람의 읽음·보관 기록을 보이지 않음 (손님은 보기만 함)
_GUEST_BLANK_SUMMARY = {'unread_count': 0, 'unread_ids': [], 'comment_count': 0, 'comment_ids': [], 'saved_count': 0}

def _guest_posts(posts):
    """손님에게 보낼 글: 읽음·보관 표시를 지움"""
    for post in posts:
        post['read_at'] = None
        post['is_saved'] = False
        post['is_new'] = False
    return posts

def build_state(allowed=None):
    """대시보드 초기 화면 구성용 데이터: 게시판 목록(알림 설정 포함), 통합 피드 요약, 카테고리(에펨코리아 게시판·디시 갤러리).
    allowed(손님이 볼 수 있는 게시판 id 묶음)가 있으면 그 게시판만, 관리용 정보와 읽음 기록은 빼고"""
    if allowed is not None:
        return build_guest_state(allowed)
    groups = list_groups(MAX_READ_IDS)
    names = category_names()
    for group in groups:
        for member in group['members']:
            member['board_name'] = names.get(member['board'], member['board'])
    return {
        'generated_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'posts_per_page': POSTS_PER_PAGE,
        # 카테고리(에펨코리아 게시판·디시 갤러리): 사이트, 확인 상태(pending·ok·invalid)와 등록된 키워드 수·사용 중인 게시판 포함
        'boards': list_categories(),
        # 사이트 이름·짧은 표시 (관리 화면에서 편집)
        'sites': site_labels(),
        # 사이드바 묶음 (순서대로): 이름과 묶음 안 모든 게시판을 합친 피드 요약 (묶음 제목 옆 안 읽은 수·묶음 전체 글 보기)
        'folders': list_folders(MAX_READ_IDS),
        # 모든 게시판을 합친 통합 피드 요약 (같은 글은 한 번만 셈). 게시판과 같이
        # 모든 글·동영상 글·안 읽은 새 글·새 댓글이 달린 글 수와 안 읽은 글·새 댓글 글 ID를 담음
        'all': feed_summary(MAX_READ_IDS),
        # 사용자가 만든 게시판 (등록한 키워드의 글을 중복 없이 한 피드로)
        'groups': groups,
        # 에펨 보관함 (에펨코리아 글 화면에서 보관한 글): 글 수와 에펨코리아 게시판별 글 수
        'fm_saved': fm_saved_summary(),
        # 텔레그램: 보관한 글의 새 댓글 알림, 하루 요약을 보내는 시각
        'saved_comment_alert': saved_comment_alert(),
        'digest_hour': DIGEST_HOUR
    }

def build_guest_state(allowed):
    names = category_names()
    groups = []
    for group in list_groups(MAX_READ_IDS, allowed):
        for member in group['members']:
            member['board_name'] = names.get(member['board'], member['board'])
            member['ignores'] = []
        # 알림 설정은 관리자 것이라 보이지 않음
        groups.append({**group, **_GUEST_BLANK_SUMMARY, 'alert': False, 'video_alert': False, 'digest': False, 'popular_min': 0})
    return {
        'generated_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'posts_per_page': POSTS_PER_PAGE,
        'boards': [],
        'sites': site_labels(),
        'folders': [{**f, **_GUEST_BLANK_SUMMARY} for f in list_folders(MAX_READ_IDS, allowed)],
        'all': {**feed_summary(MAX_READ_IDS, allowed), **_GUEST_BLANK_SUMMARY},
        'groups': groups,
        'fm_saved': {'total': 0, 'boards': []},
        'saved_comment_alert': False,
        'digest_hour': DIGEST_HOUR,
        'guest': True
    }

def build_posts_page(page, video_only, query='', group_id=None, unread_since=None, deleted_only=False,
                     image_only=False, saved_only=False, folder_id=None, popular=False, since=None, allowed=None):
    """통합 피드(group_id 없음)·게시판·묶음(folder_id)·검색·안 읽은 글·삭제된 글·보관함: 여러 키워드의 글을 중복 없이.
    allowed(손님이 볼 수 있는 게시판)가 있으면 그 게시판들의 글만, 읽음·보관 기록에 따른 보기(안 읽은 글·보관함)는 빈 목록"""
    if allowed is not None and (unread_since or saved_only):
        return {'page': 1, 'total_pages': 1, 'total': 0, 'posts': []}
    total, _ = query_all_posts(0, 0, video_only, query, group_id, unread_since, deleted_only, image_only, saved_only,
                               folder_id, popular, since, allowed)
    total_pages = max(1, -(-total // POSTS_PER_PAGE))
    page = min(max(1, page), total_pages)
    _, posts = query_all_posts((page - 1) * POSTS_PER_PAGE, POSTS_PER_PAGE, video_only, query, group_id, unread_since,
                               deleted_only, image_only, saved_only, folder_id, popular, since, allowed)
    posts = _decorate_posts(posts)
    return {'page': page, 'total_pages': total_pages, 'total': total, 'posts': _guest_posts(posts) if allowed is not None else posts}

def build_fm_saved_page(page, board=None):
    """에펨 보관함 한 페이지 (글 목록 응답과 같은 모양). board(묶는 게시판 키)가 있으면 그 게시판만"""
    total, _ = query_fm_saved(0, 0, board)
    total_pages = max(1, -(-total // POSTS_PER_PAGE))
    page = min(max(1, page), total_pages)
    _, posts = query_fm_saved((page - 1) * POSTS_PER_PAGE, POSTS_PER_PAGE, board)
    return {'page': page, 'total_pages': total_pages, 'total': total, 'posts': _decorate_posts(posts)}

# 모아보기 한 페이지의 칸 수 (화면이 보냄: 데스크톱 이미지 12·동영상 6). 너무 크게 요청하면 이 값까지만
MAX_MEDIA_PER_PAGE = 48

def build_media_page(page, kind, per_page, group_id=None, folder_id=None, popular=False, since=None, allowed=None):
    """동영상·이미지 모아보기: 글이 아니라 이미지·동영상 개수로 페이지를 나눔 (페이지마다 같은 칸 수)"""
    total, _ = query_media(kind, 0, 0, group_id, folder_id, popular, since, allowed)
    total_pages = max(1, -(-total // per_page))
    page = min(max(1, page), total_pages)
    _, items = query_media(kind, (page - 1) * per_page, per_page, group_id, folder_id, popular, since, allowed)
    names = category_names()
    for item in items:
        for link in item['post']['keywords']:
            link['board_name'] = names.get(link['board'], link['board']) or '전체'   # FM키워드 전체 검색(보관한 글)
    return {'page': page, 'total_pages': total_pages, 'total': total, 'per_page': per_page, 'items': items}

def _decorate_posts(posts):
    names = category_names()
    for post in posts:
        for link in post.get('keywords', []):
            link['board_name'] = names.get(link['board'], link['board']) or '전체'   # FM키워드 전체 검색(보관한 글)
    # 메인 루프가 매 주기 목록의 댓글 수로 변화를 감시하는 최근 글 표시 (필터와 무관하게 키워드 전체 기준)
    syncing_ids = recent_post_ids(LIST_PAGE_SIZE)
    for post in posts:
        post['has_video'] = len(post.get('videos', [])) > 0
        post['is_syncing'] = post['id'] in syncing_ids
        post.pop('list_comment_count', None)
    return posts

class KeywordAPIServer(BaseHTTPRequestHandler):
    timeout = CONNECTION_TIMEOUT

    def log_message(self, format, *args): return

    def _send_body(self, status, body, content_type, extra_headers=None,
                   cache_control='no-store, no-cache, must-revalidate, max-age=0', etag=None, gzipped=None):
        """etag가 있으면 브라우저가 가진 것과 비교해 같을 때 본문 없이 304. gzipped는 미리 압축해 둔 본문(화면 파일)"""
        extra_headers = dict(extra_headers or {})
        # 가계부 로그인만 있던 기기에 빠진 게시판 쿠키를 채움 (_ledger_user). 이 요청에서만 쓰고 비움 (연결을 다시 쓰는 다음 요청에 넘어가지 않게)
        refill, self._refill_cookie = getattr(self, '_refill_cookie', None), None
        if refill and 'Set-Cookie' not in extra_headers:
            extra_headers['Set-Cookie'] = refill
        if self._is_https():
            # HTTPS로 들어온 요청: 로그인 쿠키가 암호화되지 않은 연결로는 가지 않게(Secure), 브라우저가 이 사이트를 늘 HTTPS로 열게(HSTS).
            # 집 안에서 http://NAS:8082로 들어오면 붙이지 않음 (Secure 쿠키는 http에서 저장되지 않아 로그인이 안 되므로)
            cookies = extra_headers.get('Set-Cookie')
            if cookies:
                extra_headers['Set-Cookie'] = [c if '; Secure' in c else c + '; Secure'
                                               for c in (cookies if isinstance(cookies, (list, tuple)) else (cookies,))]
            extra_headers['Strict-Transport-Security'] = HSTS_HEADER
        if etag:
            extra_headers['ETag'] = etag
            if _etag_matches(self.headers, etag):
                status, body, gzipped = 304, b'', None
        compressible = content_type.startswith(COMPRESS_TYPES) and len(body) >= COMPRESS_MIN_BYTES
        if compressible:
            extra_headers['Vary'] = 'Accept-Encoding'
            if _accepts_gzip(self.headers):
                body = gzipped if gzipped is not None else gzip.compress(body, COMPRESS_LEVEL, mtime=0)
                extra_headers['Content-Encoding'] = 'gzip'
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', cache_control)
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Referrer-Policy', 'no-referrer')
        for name, value in extra_headers.items():
            # 같은 머리글을 여러 번 (Set-Cookie 여러 개)은 리스트로
            for one in (value if isinstance(value, (list, tuple)) else (value,)):
                self.send_header(name, one)
        self.end_headers()
        self.wfile.write(body)

    def _send_data(self, status, data):
        body = json.dumps(data, ensure_ascii=False).encode('utf-8')
        if self.command == 'GET' and status == 200:
            # 조회 응답: 브라우저가 보관하되 쓸 때마다 서버에 물어봄 (내용이 그대로면 304라 다시 받지 않음)
            self._send_body(status, body, 'application/json; charset=utf-8', cache_control=REVALIDATE, etag=_etag(body))
            return
        self._send_body(status, body, 'application/json; charset=utf-8')

    def _send_json(self, status, success, message):
        self._send_data(status, {'success': success, 'message': message})

    def _read_json_body(self, limit=MAX_BODY_BYTES):
        """요청 본문 JSON(객체). 길이·형식이 맞지 않으면 ValueError (JSON 해석 오류·글자 깨짐도 ValueError의 하위)"""
        content_length = int(self.headers.get('Content-Length', 0))
        if content_length <= 0 or content_length > limit:
            raise ValueError("요청 본문 크기가 올바르지 않습니다.")
        params = json.loads(self.rfile.read(content_length).decode('utf-8'))
        if not isinstance(params, dict):
            raise ValueError("요청 본문 형식이 올바르지 않습니다.")
        return params

    def _authorize(self, password, action_name, script_ok=False):
        """관리자(원래 관리자·관리자 권한을 받은 회원)면 True, 아니면 응답을 보낸 뒤 False.
        password 자리에 자기 로그인 키(로그인 답의 token, 세션 값), 또는 아무것도 보내지 않으면 로그인 쿠키.
        script_ok면 FM키워드 줄 스크립트 키도 받아요. 성공하면 self._auth_owner에 원래 관리자인지 남겨요"""
        self._auth_owner = False
        ip = client_ip(self.client_address[0], self.headers)
        if _is_locked_out(ip):
            log_msg(f"[API] 차단 중인 IP 요청 거부: {ip} ({action_name})", "WARN")
            self._send_json(429, False, '❌ 인증 실패가 반복되어 잠시 차단되었습니다. 10분 후 다시 시도해 주세요.')
            return False
        given = password.strip() if isinstance(password, str) else ''
        if script_ok and accounts.script_key_ok(given):
            _clear_auth_failures(ip)
            return True
        admin = self._admin_session(given or self._board_cookie_value())
        if admin:
            self._auth_owner = admin['owner']
            _clear_auth_failures(ip)
            return True
        if given:   # 틀린 키만 실패로 셈 (로그인하지 않은 채 누른 것은 세지 않음)
            _record_auth_failure(ip)
            log_msg(f"[API] 관리자 키 불일치: {ip} ({action_name})", "WARN")
        self._send_json(401, False, '❌ 관리자로 로그인해 주세요.')
        return False

    def _feature_user(self, password, feature, action_name):
        """그 기능을 받은 회원(관리자는 늘)이면 그 사람, 아니면 응답을 보낸 뒤 None.
        password 자리에 자기 로그인 키, 또는 아무것도 보내지 않으면 로그인 쿠키 (대시보드 카드·충전기 화면)"""
        ip = client_ip(self.client_address[0], self.headers)
        if _is_locked_out(ip):
            self._send_json(429, False, '❌ 인증 실패가 반복되어 잠시 차단되었습니다. 10분 후 다시 시도해 주세요.')
            return None
        given = password.strip() if isinstance(password, str) else ''
        user = accounts.user_for_token(given or self._board_cookie_value())
        if not user:
            if given:
                _record_auth_failure(ip)
                log_msg(f"[API] 로그인 키 불일치: {ip} ({action_name})", "WARN")
            self._send_json(401, False, '❌ 로그인이 필요해요.')
            return None
        if not user['admin'] and feature not in user['features']:
            self._send_json(403, False, FEATURE_DENIED)
            return None
        return user

    def _game_user(self, game, action_name):
        """로그인 쿠키의 사람이 그 게임을 할 수 있으면 그 사람, 아니면 응답을 보낸 뒤 None"""
        user = self._feature_user(None, 'games', action_name)
        if user and game not in user['games']:
            self._send_json(403, False, GAME_DENIED)
            return None
        return user

    @staticmethod
    def _admin_session(value):
        """로그인 키(세션 값)가 관리자로 쓰는 사람(원래 관리자 계정 또는 관리자 권한을 받은 회원)의 것이면 그 사람, 아니면 None"""
        if not value:
            return None
        user = accounts.user_for_token(value)
        return user if user and user['admin'] else None

    # ==========================================
    # 로그인한 사람 (accounts.py, 하나로 합친 계정): 관리자는 모든 기능, 회원은 관리자가 켜 준 기능만.
    # 게시판은 관리자는 모든 게시판, 회원은 '게시판·인기글'을 받았을 때 관리자가 고른 게시판만.
    # 사진(<img>)은 요청에 로그인 키를 담을 수 없어 쿠키로 받음
    # ==========================================
    BOARD_COOKIE = 'board_session'
    BOARD_COOKIE_AGE = 180 * 24 * 3600

    def _board_cookie_value(self):
        try:
            morsel = SimpleCookie(self.headers.get('Cookie') or '').get(self.BOARD_COOKIE)
        except CookieError:
            return ''
        return morsel.value if morsel else ''

    def _board_cookie(self, value, max_age=None):
        """max_age가 None이면 브라우저를 닫을 때 사라지는 쿠키 ('로그인 유지'를 끄고 로그인했을 때)"""
        age = '' if max_age is None else f" Max-Age={max_age};"
        return f"{self.BOARD_COOKIE}={value}; Path=/;{age} HttpOnly; SameSite=Lax"

    def _session_cookies(self, token, max_age=None):
        """게시판·가계부 어디서 로그인해도 두 쿠키를 같은 값으로 (로그아웃은 token='', max_age=0으로 둘 다 지움)"""
        ledger_age = self.LEDGER_COOKIE_AGE if max_age is None else max_age
        return [self._board_cookie(token, max_age), self._ledger_cookie(token, ledger_age)]

    def _board_viewer(self):
        """{'role': 'admin'|'member', 'allowed': None(모든 게시판)|게시판 id 묶음, 'features', 'name'} 또는 로그인 전이면 None.
        관리자는 관리자로 로그인한 쿠키, 또는 X-Admin-Token 머리글에 FM키워드 줄 스크립트 키나 관리자의 로그인 키"""
        cookie = self._board_cookie_value()
        # 머리글(FM키워드 줄): 스크립트 키 또는 로그인 키. 틀리면 다른 관리 요청처럼 실패 횟수에 세어 잠금
        header = (self.headers.get('X-Admin-Token') or '').strip()
        if header:
            ip = client_ip(self.client_address[0], self.headers)
            if not _is_locked_out(ip):
                if accounts.script_key_ok(header):
                    _clear_auth_failures(ip)
                    return {'role': 'admin', 'allowed': None, 'name': '', 'features': list(accounts.FEATURE_KEYS), 'games': list(guests.GAMES)}
                manager = self._admin_session(header)
                if manager:
                    _clear_auth_failures(ip)
                    return {'role': 'admin', 'allowed': None, 'name': manager['name'], 'login_id': manager['login_id'],
                            'user_id': manager['id'], 'features': list(accounts.FEATURE_KEYS), 'games': manager['games']}
                _record_auth_failure(ip)
                log_msg(f"[API] 게시판 관리자 머리글 불일치: {ip}", "WARN")
        user = accounts.user_for_token(cookie)
        if not user:
            return None
        if user['admin']:
            return {'role': 'admin', 'allowed': None, 'name': user['name'], 'login_id': user['login_id'],
                    'user_id': user['id'], 'features': list(accounts.FEATURE_KEYS), 'games': user['games']}
        return {'role': 'member', 'allowed': frozenset(user['groups']) if 'board' in user['features'] else frozenset(),
                'name': user['name'], 'login_id': user['login_id'], 'user_id': user['id'], 'features': user['features'], 'games': user['games']}

    def _board_access(self, admin_only=False, feature=None):
        """게시판 API를 쓸 수 있는 사람. 로그인 전이면 401, 관리자만 쓰는 것을 회원이 부르거나
        그 기능(feature)을 받지 못했으면 403으로 답하고 None"""
        viewer = self._board_viewer()
        if not viewer:
            self._send_json(401, False, '❌ 로그인이 필요해요.')
            return None
        if admin_only and viewer['role'] != 'admin':
            self._send_json(403, False, '❌ 관리자만 볼 수 있어요.')
            return None
        if feature and feature not in viewer['features']:
            self._send_json(403, False, FEATURE_DENIED)
            return None
        return viewer

    def _member_has(self, feature):
        """쿠키로 로그인한 회원(관리자 포함)이 그 기능을 받았는지 (만화·동영상처럼 따로 쿠키가 있는 곳)"""
        viewer = self._board_viewer()
        return bool(viewer) and feature in viewer['features']

    # 로그인해야 쓰는 키워드 게시판 GET 주소 (관리자만: 수집 상태·FM키워드 줄·에펨 보관함).
    # 대시보드·게시판 목록은 로그인만 (게시판 기능이 없으면 빈 목록), 글·인기글은 '게시판·인기글' 기능
    BOARD_GET_PATHS = ('/api/dashboard', '/api/popular', '/api/stats', '/api/state', '/api/posts', '/api/locate')
    BOARD_ADMIN_GET_PATHS = ('/api/status', '/api/fm-links', '/api/fm-found', '/api/fm-archive')
    BOARD_FEATURE_GET_PATHS = {'/api/posts': 'board', '/api/locate': 'board', '/api/popular': 'board', '/api/stats': 'stats'}
    # 로그인해야 들어오는 화면과 필요한 기능 (None은 로그인만). 로그인 전이면 로그인 창(/board/?next=화면)으로 보내고
    # 로그인하면 그 화면으로 돌아감 (app-admin.js gateNext). 기능이 없으면 403 안내 화면
    SITE_LOCKED_PAGES = {'/': None, '/memes/': 'memes', '/apt/': 'apt', '/ev/': 'ev', '/stats/': 'stats',
                         '/games/': 'games', '/games/sudoku/': 'games', '/games/seogo/': 'games', '/games/kkachi/': 'games', '/games/bagknight/': 'games', '/games/submarine/': 'games', '/games/minicar/': 'games', '/games/skyisle/': 'games', '/games/hole/': 'games', '/games/blackbell/': 'games'}
    # 관리자만 들어오는 화면
    SITE_ADMIN_PAGES = ('/ai/',)
    # 그 화면들이 쓰는 데이터와 필요한 기능 (로그인 전이면 401, 기능이 없으면 403)
    SITE_GET_PATHS = {'/api/memes': 'memes', '/api/community-best': 'board', '/api/community-read': 'board',
                      '/api/community-comments': 'board', '/api/community-saved': 'board', '/api/community-image': 'board', '/api/apt': 'apt', '/api/apt/detail': 'apt', '/api/apt/lookup': 'apt'}

    def _send_denied_page(self, game=False):
        """기능을 받지 못한 화면: 대시보드로 돌아가는 안내. game이면 다른 게임은 할 수 있는 회원이라 게임 목록으로"""
        if game:
            body = GAME_DENIED_PAGE.replace('__BACK_HREF__', '/games/').replace('__BACK_LABEL__', '게임 목록으로').encode('utf-8')
            self._send_body(403, body, 'text/html; charset=utf-8')
            return
        # 휴대폰 앱(웹뷰 이름에 LedgerNotifyApp/)은 대시보드를 열지 않으므로 홈 탭으로
        in_app = 'LedgerNotifyApp/' in (self.headers.get('User-Agent') or '')
        href, label = ('/yeye/', '홈으로') if in_app else ('/', '대시보드로')
        body = FEATURE_DENIED_PAGE.replace('__BACK_HREF__', href).replace('__BACK_LABEL__', label).encode('utf-8')
        self._send_body(403, body, 'text/html; charset=utf-8')

    def do_GET(self):
        self._refill_cookie = None
        parsed = urlparse(self.path)
        pure_path = parsed.path
        query = parse_qs(parsed.query)
        log_msg(f"[API] GET {pure_path} ({client_ip(self.client_address[0], self.headers)})", "DEBUG")

        if self._claude_get(pure_path, query):
            return
        if pure_path in self.SITE_LOCKED_PAGES or pure_path in self.SITE_ADMIN_PAGES:
            viewer = self._board_viewer()
            if not viewer:
                self._send_body(302, b'', 'text/plain; charset=utf-8', {'Location': '/board/?next=' + quote(pure_path)})
                return
            feature = self.SITE_LOCKED_PAGES.get(pure_path)
            if (feature and feature not in viewer['features']) or (pure_path in self.SITE_ADMIN_PAGES and viewer['role'] != 'admin'):
                self._send_denied_page()
                return
            if pure_path.startswith('/games/'):
                game = pure_path[len('/games/'):].strip('/')
                if game and game not in viewer['games']:
                    self._send_denied_page(game=True)
                    return
                if not game and len(viewer['games']) < len(guests.GAMES):
                    # 게임을 골라 준 회원의 목록: 할 수 있는 게임만 (사람마다 달라서 보관하지 않게)
                    self._send_body(200, guests.only_games(self._game_html('games'), viewer['games']).encode('utf-8'), 'text/html; charset=utf-8',
                                    {'Content-Security-Policy': CONTENT_SECURITY_POLICY}, cache_control='private, no-store')
                    return
        if pure_path in self.SITE_GET_PATHS and not self._board_access(feature=self.SITE_GET_PATHS[pure_path]):
            return

        viewer = None
        if pure_path in self.BOARD_GET_PATHS or pure_path in self.BOARD_ADMIN_GET_PATHS or pure_path.startswith(IMAGE_URL_PREFIX):
            viewer = self._board_access(admin_only=pure_path in self.BOARD_ADMIN_GET_PATHS
                                        or (pure_path == '/api/posts' and query.get('fm_saved', ['0'])[0] == '1'),
                                        feature='board' if pure_path.startswith(IMAGE_URL_PREFIX)
                                        else self.BOARD_FEATURE_GET_PATHS.get(pure_path))
            if not viewer:
                return
        allowed = viewer['allowed'] if viewer else None
        guest = allowed is not None
        if guest and not self._guest_group_ok(query, allowed):
            self._send_json(403, False, '❌ 볼 수 없는 게시판이에요.')
            return

        try:
            if pure_path in STATIC_FILES:
                self._serve_static(*STATIC_FILES[pure_path])
            elif self.PLAY_RE.fullmatch(pure_path):
                self._serve_play(*self.PLAY_RE.fullmatch(pure_path).groups())
            elif self.PLAY_ALL_RE.fullmatch(pure_path):
                self._serve_play_all(*self.PLAY_ALL_RE.fullmatch(pure_path).groups())
            elif pure_path in ('/card', '/card/'):
                # 예전 '카드 혜택 한도' 화면 → 카드 실적
                self._send_body(301, b'', 'text/plain; charset=utf-8', {'Location': '/cards/'})
            elif pure_path in ('/ai', '/admin', '/board', '/ev', '/charger', '/fuel', '/cards', '/stats', '/apt', '/games', '/games/sudoku', '/games/seogo', '/games/kkachi', '/games/bagknight', '/games/submarine', '/games/minicar', '/games/skyisle', '/games/hole', '/games/blackbell', '/comics', '/videos', '/stocks', '/karaoke', '/memes', '/interior'):
                # 끝 슬래시 없이 들어오면 붙여서 (페이지 안의 상대 주소가 맞도록)
                self._send_body(301, b'', 'text/plain; charset=utf-8', {'Location': pure_path + '/'})
            elif pure_path.startswith('/api/ai/file/'):
                self._send_ai_file(pure_path)
            elif self.FUEL_TILE_RE.fullmatch(pure_path):
                self._send_fuel_tile(*map(int, self.FUEL_TILE_RE.fullmatch(pure_path).groups()))
            elif self.VENDOR_RE.fullmatch(pure_path):
                self._serve_vendor(pure_path)
            elif self.AVATAR_RE.fullmatch(pure_path):
                self._serve_avatar(self.AVATAR_RE.fullmatch(pure_path))
            elif self.INTERIOR_ART_RE.fullmatch(pure_path):
                self._serve_interior_art(self.INTERIOR_ART_RE.fullmatch(pure_path))
            elif self.GAME_ART_RE.fullmatch(pure_path):
                self._serve_game_art(self.GAME_ART_RE.fullmatch(pure_path))
            elif pure_path in ('/index.html/board', '/index.html/board/'):
                # DDNS_URL에 index.html이 붙어 있을 때 보낸 예전 알림 링크 (#post-ID는 브라우저가 그대로 넘겨 줌)
                self._send_body(301, b'', 'text/plain; charset=utf-8', {'Location': '/board/'})
            elif pure_path == '/api/dashboard':
                # 최근 수집한 글은 넉넉히 보내고, 화면이 카드 높이에 맞춰 보이는 만큼만 (기본 3개)
                self._send_data(200, {**dashboard_summary(DASHBOARD_RECENT_MAX, allowed), 'check_interval': CHECK_INTERVAL,
                                      'collector': runtime_status.snapshot().get('last_cycle'),
                                      'now': datetime.now().strftime('%Y-%m-%d %H:%M:%S')})
            elif pure_path == '/api/memes':
                # 오늘의 밈: day(YYYY-MM-DD, 없으면 오늘)의 급상승 말·계속 뜨는 말·식는 말·아깝게 빠진 말
                day = query.get('day', [''])[0]
                try:
                    day = datetime.strptime(day, '%Y-%m-%d').strftime('%Y-%m-%d') if day else None
                except ValueError:
                    day = None
                self._send_data(200, {**memes.analyze(day), 'oldest': memes.oldest_day()})
            elif pure_path == '/api/community-best':
                # 인기글의 '커뮤니티 베스트'·'유튜브': day(YYYY-MM-DD, 없으면 오늘)에 모은 글을 한 줄기로 (community.py)
                day = query.get('day', [''])[0]
                try:
                    day = datetime.strptime(day, '%Y-%m-%d').strftime('%Y-%m-%d') if day else None
                except ValueError:
                    day = None
                self._send_data(200, community.best(day, (self._board_viewer() or {}).get('user_id')))
            elif pure_path == '/api/community-read':
                # 커뮤니티 베스트에서 글을 누르면 그 글 하나만 읽어 본문·사진 전부 (모으는 사이트의 글 주소만)
                self._send_data(200, community_read.read(query.get('link', [''])[0]))
            elif pure_path == '/api/community-comments':
                self._send_data(200, community_read.comments(query.get('link', [''])[0]))
            elif pure_path == '/api/community-saved':
                self._send_data(200, {'posts': community.saved((self._board_viewer() or {}).get('user_id'))})
            elif pure_path == '/api/community-image':
                # 사진 중계 (모으는 사이트의 사진 주소만, 원래 사이트에서 연 것처럼 받아 보냄)
                got = community_read.fetch_image(query.get('u', [''])[0])
                if not got:
                    self._send_json(404, False, '사진을 받지 못했습니다')
                else:
                    self._send_body(200, got[0], got[1], cache_control='private, max-age=86400')
            elif pure_path == '/api/apt':
                # 아파트 실거래가: 관심 단지마다 최근 거래·직전 대비·최고가 대비·추이 (대시보드 카드와 /apt/ 목록)
                self._send_data(200, {'configured': apt_trades.configured(), 'status': apt_store.sync_status(),
                                      'watches': apt_store.watch_summaries()})
            elif pure_path == '/api/apt/detail':
                # 관심 단지 하나의 모든 거래 (모든 면적)
                watch_param = query.get('id', [''])[0]
                detail = apt_store.watch_detail(int(watch_param)) if watch_param.isdigit() else None
                if detail is None:
                    self._send_data(404, {'found': False})
                else:
                    self._send_data(200, detail)
            elif pure_path == '/api/apt/lookup':
                # 등록 없이 찾아보기 (누구나): lawd_cd만 있으면 그 지역의 단지 목록, apt_seq도 있으면 그 단지의 모든 거래
                self._handle_apt_lookup(query.get('lawd_cd', [''])[0].strip(), query.get('apt_seq', [''])[0])
            elif pure_path == '/api/games/links':
                # 게임을 외부인에게 공유하는 손님 주소 (guests.py, all은 게임 전부). 자기가 할 수 있는 게임의 것만, all은 모든 게임을 할 수 있을 때만
                user = self._feature_user(None, 'games', '게임 공유')
                if user:
                    base, mine = self._claude_base(), {*user['games'], *([guests.ALL] if len(user['games']) == len(guests.GAMES) else [])}
                    self._send_data(200, {'success': True, 'links': {g: f"{base}/play/{g}/{v['key']}" if v['on'] else None for g, v in guests.links().items() if g in mine}})
            elif pure_path == '/api/games/minicar/live' or pure_path == '/api/games/minicar' and 'rooms' in query:
                # 거실 그랑프리 함께 달리기 (minicar_live.py): 방의 소식 (SSE), rooms=1이면 함께 달릴 사람을 기다리는 방들. 가족만 (손님은 혼자 달림)
                user = self._game_user('minicar', '거실 그랑프리')
                if user and 'rooms' in query:
                    self._send_data(200, {'success': True, 'rooms': minicar_live.HUB.waiting()})
                elif user:
                    self._minicar_live(user, query)
            elif pure_path == '/api/games/blackbell/live':
                # 검은 종 함께 하기 (blackbell_live.py): 마을의 소식 (SSE). 가족만 (손님은 혼자 함)
                user = self._game_user('blackbell', '검은 종')
                if user:
                    self._blackbell_live(user, query)
            elif pure_path.startswith('/api/games/') and pure_path[len('/api/games/'):] in self.GAME_API:
                self._game_get(pure_path[len('/api/games/'):], query)
            elif pure_path == '/api/popular':
                # 게시판별 인기글: 최근 하루·일주일·한 달 동안 수집한 글 중 게시판마다 추천+댓글이 많은 글
                # (키워드 게시판의 '인기글' 보기는 5개, 메인 대시보드 카드는 3개). group·folder가 있으면 그 게시판·묶음만
                days = query.get('days', [''])[0]
                days = int(days) if days in POPULAR_BOARD_DAYS else 1
                limit = query.get('limit', [''])[0]
                limit = min(int(limit), MAX_POPULAR_PER_BOARD) if limit.isdigit() and int(limit) > 0 else 5
                group_param = query.get('group', [''])[0]
                folder_param = query.get('folder', [''])[0]
                since = (datetime.now() - timedelta(days=days)).strftime('%Y-%m-%d %H:%M:%S')
                groups = popular_by_group(
                    since, limit, int(group_param) if group_param.isdigit() else None,
                    int(folder_param) if folder_param.isdigit() and not group_param.isdigit() else None, allowed)
                if guest:
                    for group in groups:
                        for post in group['posts']:
                            post['is_read'] = False
                self._send_data(200, {'days': days, 'groups': groups})
            elif pure_path == '/api/stats':
                # 통계 화면: 최근 7·30·90일 동안 수집한 글 수 (날짜·시간대·게시판·키워드별). group이 있으면 그 게시판만
                days = query.get('days', [''])[0]
                group_param = query.get('group', [''])[0]
                stats = stats_summary(int(days) if days in STATS_DAYS else 30, int(group_param) if group_param.isdigit() else None,
                                      allowed=allowed)
                names = category_names()
                for kw in stats['keywords']:
                    kw['board_name'] = names.get(kw['board'], kw['board'])
                self._send_data(200, stats)
            elif pure_path.startswith('/api/comics/'):
                self._handle_comics_get(pure_path, query)
            elif pure_path.startswith('/api/videos/'):
                self._handle_videos_get(pure_path, query)
            elif pure_path.startswith(self.LEDGER_HOOK_PREFIX):
                self._handle_ledger_hook_get(pure_path[len(self.LEDGER_HOOK_PREFIX):])
            elif pure_path.startswith('/api/ledger/'):
                self._handle_ledger_get(pure_path, query)
            elif pure_path.startswith(IMAGE_URL_PREFIX):
                self._serve_image(pure_path[len(IMAGE_URL_PREFIX):])
            elif pure_path == '/api/fm-links':
                # 에펨코리아 화면의 FM키워드 줄(설치한 스크립트)이 가져가는 키워드 목록
                self._send_data(200, {'groups': fm_links_by_group()})
            elif pure_path == '/api/fm-found':
                # FM키워드 줄의 게시판 모아보기: 그 게시판 키워드들이 찾은 새 글 제목 (줄이 검색 결과 화면에서 보낸 것)
                group = (query.get('group') or [''])[0]
                found = fm_group_found(int(group)) if group.isdigit() and len(group) < 10 else None
                if found is None:
                    self._send_json(404, False, '❌ 존재하지 않는 게시판입니다.')
                else:
                    self._send_data(200, {'success': True, 'posts': found})
            elif pure_path == '/api/fm-archive':
                # FM키워드 줄의 보관 단추: 이 글을 보관했는지 (글 번호만 받음)
                no = (query.get('no') or [''])[0]
                if not no.isdigit() or len(no) > 13:
                    self._send_json(400, False, '❌ 잘못된 요청입니다.')
                else:
                    self._send_data(200, {'success': True, **fm_archive_status(no)})
            elif pure_path == '/fm-keywords.user.js':
                self._serve_userscript()
            elif pure_path == '/api/state':
                self._send_data(200, build_state(allowed))
            elif pure_path == '/api/posts' and 'ids' in query:
                # 새 댓글 모아보기: 화면을 연 때의 글 목록 중 한 페이지 분량을 그 순서대로
                ids = [i for i in query['ids'][0].split(',') if is_post_id(i)][:POSTS_PER_PAGE]
                posts = _decorate_posts(query_posts_by_ids(ids, allowed))
                self._send_data(200, {'posts': _guest_posts(posts) if guest else posts})
            elif pure_path == '/api/posts' and query.get('fm_saved', ['0'])[0] == '1':
                # 에펨 보관함: 최근 보관 순, fm_board가 있으면 그 에펨코리아 게시판의 글만
                try:
                    page = int(query.get('page', ['1'])[0])
                except ValueError:
                    page = 1
                board = query['fm_board'][0].strip()[:60] if 'fm_board' in query else None
                if board == '-':      # 게시판을 모르는 글('기타')
                    board = ''
                self._send_data(200, build_fm_saved_page(page, board))
            elif pure_path == '/api/posts':
                try:
                    page = int(query.get('page', ['1'])[0])
                except ValueError:
                    page = 1
                video_only = query.get('video_only', ['0'])[0] in ('1', 'true')
                search = query.get('q', [''])[0].strip()[:MAX_QUERY_LENGTH]
                image_only = query.get('image_only', ['0'])[0] in ('1', 'true') and not search
                group_param = query.get('group', [''])[0]
                # 검색은 기본이 모든 게시판. group·folder를 함께 보내면 그 게시판·묶음 안에서만 찾음
                group_id = int(group_param) if group_param.isdigit() else None
                # 안 읽은 글 보기: 화면을 연 시각(서버 시각 'YYYY-MM-DD HH:MM:SS') 이후 읽은 글은 계속 포함.
                # 'now'면 지금 시각을 기준으로 정해 응답에 담아 줌 (화면이 다음 페이지에도 같은 기준을 쓰도록)
                since = query.get('unread_since', [''])[0]
                if since == 'now':
                    since = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                unread_since = since if re.fullmatch(r'\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}', since) and not search else None
                deleted_only = query.get('deleted_only', ['0'])[0] in ('1', 'true') and not search
                saved_only = query.get('saved_only', ['0'])[0] in ('1', 'true') and not search
                # 정렬: sort=popular면 추천+댓글이 많은 순, days(1·7·30)가 있으면 최근 그 기간에 수집한 글만
                popular = query.get('sort', [''])[0] == 'popular'
                days = query.get('days', [''])[0]
                since = ((datetime.now() - timedelta(days=int(days))).strftime('%Y-%m-%d %H:%M:%S')
                         if popular and days in POPULAR_DAYS else None)
                # 검색 기간 (sdays): 인기순 기간과 함께 오면 더 짧은 쪽
                search_days = query.get('sdays', [''])[0]
                if search and search_days in SEARCH_DAYS:
                    search_since = (datetime.now() - timedelta(days=int(search_days))).strftime('%Y-%m-%d %H:%M:%S')
                    since = max(since, search_since) if since else search_since
                # 묶음 (사이드바 묶음 제목): 묶음 안 모든 게시판의 글. 게시판을 고른 경우에는 쓰지 않음
                folder_param = query.get('folder', [''])[0]
                folder_id = int(folder_param) if folder_param.isdigit() and group_id is None else None
                media = query.get('media', [''])[0]
                if media in ('image', 'video') and not search:
                    per = query.get('per', [''])[0]
                    per_page = min(int(per), MAX_MEDIA_PER_PAGE) if per.isdigit() and int(per) > 0 else 12
                    self._send_data(200, build_media_page(page, media, per_page, group_id, folder_id, popular, since, allowed))
                    return
                data = build_posts_page(page, video_only, search, group_id, unread_since, deleted_only, image_only, saved_only,
                                        folder_id, popular, since, allowed)
                if unread_since:
                    data['unread_since'] = unread_since
                self._send_data(200, data)
            elif pure_path == '/api/status':
                # 관리 패널 '수집 상태': 마지막 수집 주기, 차단 의심, 멈춤 의심, 크롬·백업, 최근 경고·오류
                status = runtime_status.snapshot()
                stalled = runtime_status.stalled_seconds(status, WATCH_STARTED)
                status['stalled_minutes'] = int(stalled // 60) if COLLECTOR_STALL_MINUTES and stalled >= COLLECTOR_STALL_MINUTES * 60 else 0
                self._send_data(200, status)
            elif pure_path == '/api/locate':
                post_id = query.get('id', [''])[0]
                location = locate_post(post_id, allowed) if is_post_id(post_id) else None
                if location is None:
                    self._send_data(404, {'found': False})
                else:
                    location['page'] = location['index'] // POSTS_PER_PAGE + 1
                    location['found'] = True
                    self._send_data(200, location)
            else:
                self.send_response(404)
                self.end_headers()
        except CLIENT_GONE:
            log_msg("[API] 응답 중 브라우저 연결 끊김", "DEBUG")
        except Exception as e:
            log_msg(f"[API] GET {pure_path} 오류: {short_err(e)}", "ERROR")
            try:
                self._send_json(500, False, '❌ 요청 처리 중 서버 오류가 발생했습니다.')
            except Exception:
                pass

    def _site_base(self):
        """이 요청이 들어온 사이트 주소 (예: https://example.synology.me). 역방향 프록시가 넘겨 준 https를 따름"""
        host = (self.headers.get('X-Forwarded-Host') or self.headers.get('Host') or f'127.0.0.1:{WEB_PORT}').split(',')[0].strip()
        proto = (self.headers.get('X-Forwarded-Proto') or '').split(',')[0].strip().lower()
        if proto not in ('http', 'https'):
            ddns = (DDNS_URL or '').strip().lower()
            proto = 'https' if ddns.startswith('https://') and host.split(':')[0] in ddns else 'http'
        return f'{proto}://{host}'

    def _is_https(self):
        """이 요청이 HTTPS(역방향 프록시)로 들어왔는지 (_site_base와 같은 판단)"""
        return self._site_base().startswith('https://')

    def _serve_userscript(self):
        """Tampermonkey 설치용 FM키워드 줄 스크립트: 사이트 주소를 넣어서 내려줌 (주소가 .user.js로 끝나야 설치 화면이 뜸)"""
        base = self._site_base()
        with open(os.path.join(STATIC_DIR, 'fm-keywords.user.js'), encoding='utf-8') as f:
            script = f.read()
        script = script.replace('__SITE_HOST__', urlparse(base).hostname or '').replace('__SITE__', base)
        self._send_body(200, script.encode('utf-8'), 'text/javascript; charset=utf-8', cache_control=REVALIDATE)

    def _serve_static(self, filename, content_type):
        content, etag, gzipped = load_static(os.path.join(STATIC_DIR, filename))
        extra = {'Content-Security-Policy': CONTENT_SECURITY_POLICY} if filename.endswith('.html') else None
        self._send_body(200, content, content_type, extra, cache_control=REVALIDATE, etag=etag, gzipped=gzipped)

    # 그대로 가져다 쓰는 라이브러리 (app/static/vendor/, 지금은 3D 인테리어와 로컬 AI의 three.js만). 주소의 폴더·파일 이름 글자를 좁혀 밖으로 못 나가게
    VENDOR_RE = re.compile(r'/vendor/three/(?:[A-Za-z0-9_-]+/){0,3}[A-Za-z0-9_.-]+\.js')

    def _serve_vendor(self, pure_path):
        rel = pure_path[len('/vendor/'):]
        base = os.path.realpath(os.path.join(STATIC_DIR, 'vendor'))
        path = os.path.realpath(os.path.join(base, *rel.split('/')))
        if '..' in rel or not path.startswith(base + os.sep) or not os.path.isfile(path):
            self.send_response(404)
            self.end_headers()
            return
        self._serve_static(os.path.relpath(path, STATIC_DIR), 'application/javascript; charset=utf-8')

    # 인테리어 아바타 파일 (app/static/avatar/: 캐릭터·동작 GLB와 색·요철·머리카락 자리·얼굴 그림). 파일은 바뀌지 않으니 오래 보관 (바꾸면 화면이 ?v=를 올림)
    AVATAR_RE = re.compile(r'/avatar/([a-z0-9_]{1,40})\.(glb|webp)')

    def _serve_avatar(self, match):
        path = os.path.join(STATIC_DIR, 'avatar', f'{match.group(1)}.{match.group(2)}')
        if not os.path.isfile(path):
            self.send_response(404)
            self.end_headers()
            return
        with open(path, 'rb') as f:
            content = f.read()
        self._send_body(200, content, 'model/gltf-binary' if match.group(2) == 'glb' else 'image/webp',
                        cache_control='public, max-age=2592000')

    # 인테리어의 재질 그림과 가구 모델 (app/static/interior/). 화면이 주소에 판 번호(?v=)를 붙이니 오래 보관
    INTERIOR_ART_RE = re.compile(r'/interior/([a-z0-9_]{1,40})\.(webp|glb|json)')

    def _serve_interior_art(self, match):
        path = os.path.join(STATIC_DIR, 'interior', f'{match.group(1)}.{match.group(2)}')
        if not os.path.isfile(path):
            self.send_response(404)
            self.end_headers()
            return
        with open(path, 'rb') as f:
            content = f.read()
        self._send_body(200, content, {'webp': 'image/webp', 'glb': 'model/gltf-binary', 'json': 'application/json'}[match.group(2)],
                        cache_control='public, max-age=2592000')

    # 게임의 그림과 글꼴, 3D 모양과 소리 (app/static/게임이름/, games/는 전체 주소를 대화방에 붙였을 때의 그림). 화면이 주소에 판 번호(?v=)를 붙이니 오래 보관
    GAME_ART_RE = re.compile(r'/(games|sudoku|seogo|kkachi|bagknight|submarine|minicar|skyisle|hole|blackbell)/([a-z0-9-]{1,40})\.(webp|jpg|woff2|json|mp3|bin)')
    GAME_ART_TYPES = {'webp': 'image/webp', 'jpg': 'image/jpeg', 'woff2': 'font/woff2', 'json': 'application/json', 'mp3': 'audio/mpeg', 'bin': 'application/octet-stream'}

    def _serve_game_art(self, match):
        path = os.path.join(STATIC_DIR, match.group(1), f'{match.group(2)}.{match.group(3)}')
        if not os.path.isfile(path):
            self.send_response(404)
            self.end_headers()
            return
        with open(path, 'rb') as f:
            content = f.read()
        self._send_body(200, content, self.GAME_ART_TYPES[match.group(3)],
                        cache_control='public, max-age=2592000')

    def _interior_live(self, user, query):
        """인테리어 함께 보기 (SSE): plan=도면 id. 처음에 hello(들어와 있는 사람·지난 채팅), 그 뒤 join·move·look·leave·chat.
        보낼 게 없으면 PING초마다 빈 줄을 보내 끊긴 연결을 알아챔"""
        plan_id = query.get('plan', [''])[0]
        try:
            conn, hello = interior_live.HUB.join(user, int(plan_id) if plan_id.isdigit() else -1)
        except interior.InteriorError as e:
            self._send_json(400, False, f'❌ {e}')
            return
        self._event_stream(conn, hello, interior_live.PING, interior_live.HUB.leave)

    def _minicar_live(self, user, query):
        """거실 그랑프리 함께 달리기 (SSE): room=방 번호, cid=창 이름. 처음에 hello(내 열쇠와 방), 그 뒤 room·start·m·say·bye"""
        one = lambda k: query.get(k, [''])[0]
        try:
            conn, hello = minicar_live.HUB.join(user, one('room'), one('cid'))
        except games.GameError as e:
            self._send_json(400, False, f'❌ {e}')
            return
        self._event_stream(conn, hello, minicar_live.PING, minicar_live.HUB.drop, minicar_live.HUB.tick)

    def _blackbell_live(self, user, query):
        """검은 종 함께 하기 (SSE): cid=창 이름. 처음에 hello(내 열쇠와 마을), 그 뒤 folk·t·call·need·full·say·bye"""
        try:
            conn, hello = blackbell_live.HUB.join(user, query.get('cid', [''])[0])
        except games.GameError as e:
            self._send_json(400, False, f'❌ {e}')
            return
        self._event_stream(conn, hello, blackbell_live.PING, blackbell_live.HUB.drop, blackbell_live.HUB.tick)

    def _event_stream(self, conn, hello, ping, leave, tick=None):
        """conn(interior_live.Conn)에 쌓이는 소식을 끊길 때까지 보냄. 보낼 게 없으면 ping초마다 빈 줄을 보내고 tick을 부름"""
        try:
            self.send_response(200)
            self.send_header('Content-Type', 'text/event-stream; charset=utf-8')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Accel-Buffering', 'no')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.end_headers()
            out = self.wfile
            out.write(b'retry: 3000\n')
            ev = ('hello', hello)
            while ev is not None:
                if ev is False:
                    out.write(b': ping\n\n')
                else:
                    out.write(f'event: {ev[0]}\ndata: {json.dumps(ev[1], ensure_ascii=False)}\n\n'.encode('utf-8'))
                out.flush()
                ev = conn.next(ping)
                if ev is False:
                    if conn.dead:      # 소식이 너무 쌓여 끊은 연결 (화면이 스스로 다시 이음)
                        break
                    if tick:
                        tick()
        except OSError:
            pass
        finally:
            leave(conn)
            self.close_connection = True

    @staticmethod
    def _guest_group_ok(query, allowed):
        """손님이 group=…으로 고른 게시판이 볼 수 있는 게시판인지 (묶음·전체는 조회할 때 허락받은 게시판만 남김)"""
        group = (query.get('group') or [''])[0]
        return not group.isdigit() or int(group) in allowed

    def _serve_image(self, rel):
        """수집할 때 저장한 글 이미지 (images.py). 같은 주소의 파일은 바뀌지 않으므로 브라우저가 오래 보관하게 함"""
        found = image_file(rel)
        if not found:
            self.send_response(404)
            self.end_headers()
            return
        path, content_type = found
        with open(path, 'rb') as f:
            content = f.read()
        self._send_body(200, content, content_type, cache_control='private, max-age=2592000')

    # 주소: (처리 함수, 오류 기록에 쓸 이름)
    POST_HANDLERS = {
        '/api/toggle-alert': ('_handle_toggle_alert', '알림 설정 처리'),
        '/api/read': ('_handle_read', '읽음 기록'),
        '/api/read-all': ('_handle_read_all', '모두 읽음'),
        '/api/saved': ('_handle_saved', '보관함 처리'),
        '/api/group': ('_handle_group', '게시판 처리'),
        '/api/folder': ('_handle_folder', '묶음 처리'),
        '/api/category': ('_handle_category', '카테고리 처리'),
        '/api/fm-link': ('_handle_fm_link', '에펨코리아 바로가기 처리'),
        '/api/fm-archive': ('_handle_fm_archive', 'FM키워드 글 보관'),
        '/api/site': ('_handle_site', '사이트 이름 처리'),
        '/api/login': ('_handle_login', '로그인 처리'),
        '/api/board/session': ('_handle_board_session', '게시판 로그인 처리'),
        '/api/admin/users': ('_handle_admin_users', '사용자 관리'),
        '/api/admin/games': ('_handle_admin_games', '게임 손님 주소'),
        '/api/ev': ('_handle_ev', '유지비 저장 처리'),
        '/api/prefs': ('_handle_prefs', '내 화면 설정 저장'),
        '/api/community-mark': ('_handle_community_mark', '커뮤니티 읽음·보관'),
        '/api/community-sources': ('_handle_community_sources', '커뮤니티 모으는 곳'),
        '/api/games/seogo': ('_handle_game', '서고의 밤 저장'),
        '/api/games/kkachi': ('_handle_game', '까치네 과일청 저장'),
        '/api/games/bagknight': ('_handle_game', '배낭 기사 저장'),
        '/api/games/submarine': ('_handle_game', '심해 잠수정 저장'),
        '/api/games/minicar': ('_handle_game', '거실 그랑프리 저장'),
        '/api/games/skyisle': ('_handle_game', '구름섬 날씨지기 저장'),
        '/api/games/hole': ('_handle_game', '꿀꺽 구멍 저장'),
        '/api/games/blackbell': ('_handle_game', '검은 종 저장'),
        '/api/games/minicar/live': ('_handle_minicar_live', '거실 그랑프리 함께 달리기'),
        '/api/games/blackbell/live': ('_handle_blackbell_live', '검은 종 함께 하기'),
        '/api/ev-charger': ('_handle_ev_charger', '충전기 알림 처리'),
        '/api/fuel': ('_handle_fuel', '주유비 처리'),
        '/api/apt': ('_handle_apt', '실거래가 처리'),
        '/api/comics/session': ('_handle_comics_session', '만화 로그인 처리'),
        '/api/comics/progress': ('_handle_comics_progress', '만화 읽은 위치 저장'),
        '/api/videos/session': ('_handle_videos_session', '동영상 로그인 처리'),
        '/api/videos/progress': ('_handle_videos_progress', '동영상 이어 보기 저장'),
        '/api/videos/convert': ('_handle_videos_convert', '동영상 변환 처리'),
        '/api/videos/favorite': ('_handle_videos_favorite', '동영상 즐겨찾기 처리'),
        '/api/videos/view': ('_handle_videos_view', '동영상 조회수 처리'),
        '/api/videos/mark': ('_handle_videos_mark', '동영상 책갈피 처리'),
        '/api/system': ('_handle_system', 'NAS 상태 조회'),
        '/api/ai': ('_handle_ai', '로컬 AI 처리'),
        '/api/ledger/session': ('_handle_ledger_session', '가계부 로그인 처리'),
        '/api/ledger/entry': ('_handle_ledger_entry', '가계부 기록 처리'),
        '/api/ledger/photo': ('_handle_ledger_photo', '가계부 사진 처리'),
        '/api/ledger/category': ('_handle_ledger_category', '가계부 소비형태 처리'),
        '/api/ledger/admin': ('_handle_ledger_admin', '가계부 사용자 허락 처리'),
        '/api/ledger/inbox': ('_handle_ledger_inbox', '가계부 확인 대기함 처리'),
        '/api/ledger/rule': ('_handle_ledger_rule', '가계부 가게 규칙 처리'),
        '/api/ledger/recurring': ('_handle_ledger_recurring', '가계부 반복 결제 처리'),
        '/api/ledger/hook-key': ('_handle_ledger_hook_key', '가계부 연결 키 처리'),
        '/api/ledger/export': ('_handle_ledger_export', '가계부 엑셀 내보내기'),
        '/api/ledger/duty': ('_handle_duty', '근무표 처리'),
        '/api/ledger/memo': ('_handle_memo', '메모 처리'),
        '/api/ledger/cards': ('_handle_cards', '카드 실적 처리'),
        '/api/ledger/stocks': ('_handle_stocks', '주식 처리'),
        '/api/ledger/karaoke': ('_handle_karaoke', '노래 녹음 처리'),
        '/api/ledger/interior': ('_handle_interior', '3D 인테리어 도면 처리'),
    }

    def do_PUT(self):
        """Claude에게 보내는 파일만 (/ai/send/{주소}/{이름})"""
        self._refill_cookie = None
        pure_path = self.path.split('?')[0]
        if pure_path.startswith('/ai/send/'):
            self._claude_send(pure_path)
            return
        self.close_connection = True           # 읽지 않은 본문이 다음 요청으로 섞이지 않게
        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        self._refill_cookie = None
        pure_path = self.path.split('?')[0]
        if pure_path not in ('/api/games/minicar/live', '/api/games/blackbell/live'):      # 함께 하는 동안 한 사람이 1초에 열 번쯤 보냄
            log_msg(f"[API] POST {pure_path} ({client_ip(self.client_address[0], self.headers)})", "DEBUG")
        # 휴대폰(매크로드로이드 등)이 보내는 결제 알림: 본문이 JSON이 아닐 수 있어 따로 받음
        # YeYe홈 앱(APK) 올리기: 본문이 파일 그대로라 JSON으로 읽지 않음
        if pure_path == '/api/ledger/app-upload':
            try:
                self._handle_ledger_app_upload()
            except CLIENT_GONE:
                pass
            except Exception as e:
                log_msg(f"[API] 가계부 앱 올리기 오류: {short_err(e)}", "ERROR")
                self._send_json(500, False, '❌ 처리하지 못했습니다.')
            return
        # 가계부 사진 붙이기: 본문이 썸네일 JPEG 다음에 큰 JPEG를 이어 붙인 것 (X-Thumb-Size: 썸네일 바이트 수)
        if pure_path in ('/api/ledger/photo-upload', '/api/ledger/memo-photo-upload'):
            try:
                if pure_path == '/api/ledger/memo-photo-upload':
                    self._handle_memo_photo_upload()
                else:
                    self._handle_ledger_photo_upload()
            except CLIENT_GONE:
                pass
            except Exception as e:
                log_msg(f"[API] 가계부 사진 올리기 오류: {short_err(e)}", "ERROR")
                self._send_json(500, False, '❌ 처리하지 못했습니다.')
            return
        # 로컬 AI에 붙일 문서: 본문이 파일 그대로
        if pure_path == '/api/ai/upload':
            try:
                self._handle_ai_upload()
            except CLIENT_GONE:
                pass
            except Exception as e:
                log_msg(f"[API] 로컬 AI 문서 올리기 오류: {short_err(e)}", "ERROR")
                self._send_json(500, False, '❌ 처리하지 못했습니다.')
            return
        # 노래 녹음 올리기: 본문이 녹음 파일 조각 그대로
        if pure_path == '/api/ledger/karaoke-upload':
            try:
                self._handle_karaoke_upload()
            except CLIENT_GONE:
                pass
            except Exception as e:
                log_msg(f"[API] 노래 녹음 올리기 오류: {short_err(e)}", "ERROR")
                self._send_json(500, False, '❌ 처리하지 못했습니다.')
            return
        if pure_path.startswith(self.LEDGER_HOOK_PREFIX):
            try:
                self._handle_ledger_hook(pure_path[len(self.LEDGER_HOOK_PREFIX):])
            except CLIENT_GONE:
                pass
            except Exception as e:
                log_msg(f"[API] 가계부 알림 받기 오류: {short_err(e)}", "ERROR")
                self._send_json(500, False, '❌ 처리하지 못했습니다.')
            return
        if pure_path == '/mcp' or pure_path.startswith('/oauth/'):
            self._claude_post(pure_path)
            return
        if pure_path.startswith('/ai/send/'):
            self._claude_send(pure_path)
            return
        handler, label = self.POST_HANDLERS.get(pure_path, (None, None))
        if handler is None:
            self.send_response(404)
            self.end_headers()
            return
        # 본문(JSON)을 먼저 읽어 둠. 형식이 깨진 요청은 서버 오류(500)가 아니라 잘못된 요청(400)으로 답하고 오류 기록을 남기지 않음
        try:
            self._body = self._read_json_body(MAX_BODY_BYTES_BY_PATH.get(pure_path, MAX_BODY_BYTES))
        except ValueError as e:
            log_msg(f"[API] 잘못된 요청 본문: {pure_path} {short_err(e)}", "DEBUG")
            self._send_json(400, False, '❌ 잘못된 요청입니다.')
            return
        # 처리 중 예기치 못한 오류는 여기서 한 번에: 기록을 남기고 서버 오류(500)로 답함
        try:
            getattr(self, handler)()
        except CLIENT_GONE:
            log_msg("[API] 응답 중 브라우저 연결 끊김", "DEBUG")
        except Exception as e:
            log_msg(f"[API] {label} 오류: {short_err(e)}", "ERROR")
            try:
                self._send_json(500, False, '❌ 요청 처리 중 서버 오류가 발생했습니다.')
            except Exception:
                pass

    def _handle_group(self):
        """게시판 만들기·수정·삭제 (관리자 로그인 필요). 키워드는 게시판에 등록하는 방식으로만 관리"""
        params = self._body
        if not self._authorize(params.get('password', ''), '게시판 관리'):
            return
        action = params.get('action')
        if action == 'arrange':
            # 사이드바 묶음·순서: folder_id가 있으면 그 묶음으로(null이면 묶음 없음), direction이 있으면 한 칸 위·아래로
            group_id = params.get('id')
            folder_id = params.get('folder_id', ...)
            direction = params.get('direction')
            if (not isinstance(group_id, int) or direction not in (None, 'up', 'down')
                    or not (folder_id is ... or folder_id is None or isinstance(folder_id, int))):
                self._send_json(400, False, '❌ 잘못된 요청입니다.')
                return
            try:
                name = arrange_group(group_id, folder_id, direction)
            except ValueError as ve:
                self._send_json(400, False, f'❌ {ve}')
                return
            if name is None:
                self._send_json(400, False, '❌ 존재하지 않는 게시판입니다.')
                return
            log_msg(f"[API] 게시판 묶음·순서 변경: {name}", "DEBUG")
            self._send_json(200, True, '게시판을 옮겼습니다.')
            return
        if action == 'delete':
            group_id = params.get('id')
            dropped = delete_group(group_id) if isinstance(group_id, int) else None
            if dropped is None:
                self._send_json(400, False, '❌ 존재하지 않는 게시판입니다.')
                return
            log_msg(f"[API] 게시판 삭제: #{group_id}{self._dropped_text(dropped)}")
            self._send_json(200, True, '🗑️ 게시판을 삭제했습니다.')
            return
        if action == 'pause':
            # 게시판 전체 일시정지·다시 수집: 그 게시판의 모든 키워드에 한 번에 적용
            group_id, paused = params.get('id'), params.get('paused')
            if not isinstance(group_id, int) or not isinstance(paused, bool):
                self._send_json(400, False, '❌ 잘못된 요청입니다.')
                return
            result = set_group_paused(group_id, paused)
            if result is None:
                self._send_json(400, False, '❌ 존재하지 않는 게시판입니다.')
                return
            log_msg(f"[API] 게시판 {'일시정지' if paused else '다시 수집'}: {result[0]} (키워드 {result[1]}개)")
            self._send_json(200, True, f"'{result[0]}' 게시판 수집을 {'일시정지했' if paused else '다시 시작했'}습니다.")
            return
        if action not in ('create', 'update'):
            self._send_json(400, False, '❌ 지원하지 않는 작업입니다.')
            return
        name = str(params.get('name', '')).strip()
        members = params.get('members')
        if not name or len(name) > MAX_GROUP_NAME_LENGTH or any(ch in name for ch in '\r\n\t'):
            self._send_json(400, False, f'❌ 게시판 이름은 줄바꿈 없이 {MAX_GROUP_NAME_LENGTH}자 이하로 입력해 주세요.')
            return
        if (not isinstance(members, list) or not members or len(members) > MAX_GROUP_MEMBERS
                or not all(isinstance(m, dict) and isinstance(m.get('board'), str) and isinstance(m.get('keyword'), str) for m in members)):
            self._send_json(400, False, f'❌ 키워드를 1~{MAX_GROUP_MEMBERS}개 등록해 주세요.')
            return
        # 무시할 표현(ignores)·일시정지(paused)는 키워드마다 선택 사항. 보내지 않으면 그 키워드의 기존 값을 그대로 둠
        if not all(isinstance(m.get('paused', False), bool) for m in members):
            self._send_json(400, False, '❌ 잘못된 요청입니다.')
            return
        for m in members:
            ignores = m.get('ignores', [])
            if (not isinstance(ignores, list) or len(ignores) > MAX_IGNORES_PER_KEYWORD
                    or not all(isinstance(p, str) and p.strip() and len(p.strip()) <= MAX_KEYWORD_LENGTH
                               and not any(ch in p for ch in '\r\n\t') for p in ignores)):
                self._send_json(400, False, f'❌ 무시할 표현은 키워드마다 {MAX_IGNORES_PER_KEYWORD}개까지, '
                                            f'줄바꿈 없이 {MAX_KEYWORD_LENGTH}자 이하로 입력해 주세요.')
                return
        members = [{'board': m['board'].strip(), 'keyword': m['keyword'].strip(),
                    **({'ignores': [p.strip() for p in m['ignores']]} if 'ignores' in m else {}),
                    **({'paused': m['paused']} if 'paused' in m else {})} for m in members]
        names = category_names()
        # 에펨코리아 키워드는 새로 등록할 수 없음 (수집하지 않음). 예전부터 있던 키워드는 예전 글을 보여 주려고 그대로 둘 수 있음
        existing = keyword_pairs()
        for m in members:
            if m['board'] not in names:
                self._send_json(400, False, '❌ 존재하지 않는 카테고리입니다.')
                return
            if not site_enabled(board_site(m['board'])) and (m['board'], m['keyword']) not in existing:
                self._send_json(400, False, f"❌ {SITE_NAMES[board_site(m['board'])]}는 수집하지 않아 키워드를 새로 등록할 수 없습니다.")
                return
            if not m['keyword'] or len(m['keyword']) > MAX_KEYWORD_LENGTH or any(ch in m['keyword'] for ch in '\r\n\t'):
                self._send_json(400, False, f'❌ 키워드는 줄바꿈 없이 {MAX_KEYWORD_LENGTH}자 이하로 입력해 주세요.')
                return
        # 에펨코리아 바로가기 (수집하지 않고 검색 링크만). 보내지 않으면 그대로 둠
        fm_links = params.get('fm_links')
        if fm_links is not None:
            if (not isinstance(fm_links, list) or len(fm_links) > MAX_FM_LINKS
                    or not all(isinstance(l, dict) and isinstance(l.get('board'), str) and isinstance(l.get('keyword'), str) for l in fm_links)):
                self._send_json(400, False, f'❌ 에펨코리아 바로가기는 {MAX_FM_LINKS}개까지 등록할 수 있습니다.')
                return
            fm_links = [{'board': l['board'].strip().lower(), 'keyword': l['keyword'].strip()} for l in fm_links]
            for l in fm_links:
                if l['board'] and not FM_MID_RE.fullmatch(l['board']):
                    self._send_json(400, False, '❌ 에펨코리아 게시판 이름(주소의 영문, 예: football_world)을 확인해 주세요.')
                    return
                if not l['keyword'] or len(l['keyword']) > MAX_KEYWORD_LENGTH or any(ch in l['keyword'] for ch in '\r\n\t'):
                    self._send_json(400, False, f'❌ 키워드는 줄바꿈 없이 {MAX_KEYWORD_LENGTH}자 이하로 입력해 주세요.')
                    return
        group_id = params.get('id') if action == 'update' else None
        if action == 'update' and not isinstance(group_id, int):
            self._send_json(400, False, '❌ 존재하지 않는 게시판입니다.')
            return
        # 합칠 게시판: 그 게시판의 키워드는 화면에서 members에 이미 넣어 보내고, 저장한 뒤 그 게시판은 지움
        merge_ids = params.get('merge_ids', [])
        if not isinstance(merge_ids, list) or len(merge_ids) > MAX_GROUP_MEMBERS or not all(isinstance(i, int) for i in merge_ids):
            self._send_json(400, False, '❌ 잘못된 요청입니다.')
            return
        folder_id = params.get('folder_id')
        if folder_id is not None and not isinstance(folder_id, int):
            self._send_json(400, False, '❌ 잘못된 요청입니다.')
            return
        try:
            saved_id, dropped = save_group(group_id, name, members, merge_ids, folder_id, fm_links)
        except ValueError as ve:
            self._send_json(400, False, f'❌ {ve}')
            return
        merged = f" / 게시판 {len(merge_ids)}개 합침" if merge_ids else ''
        log_msg(f"[API] 게시판 {'추가' if action == 'create' else '수정'}: {name} (키워드 {len(members)}개){merged}{self._dropped_text(dropped)}")
        self._send_data(200, {'success': True, 'id': saved_id,
                              'message': f"📚 '{name}' 게시판을 {'만들었' if action == 'create' else '수정했'}습니다."})

    @staticmethod
    def _dropped_text(dropped):
        if not dropped:
            return ''
        names = category_names()
        return f" / 수집 중단 키워드: {', '.join(f'{names.get(b, b)}/{k}' for b, k in dropped)}"

    def _fm_link_params(self):
        """바로가기 요청의 (게시판 ID, 에펨코리아 게시판 mid, 키워드). 잘못되면 응답하고 None"""
        params = self._body
        group_id, board, keyword = params.get('group_id'), params.get('board'), params.get('keyword')
        if type(group_id) is not int or not isinstance(board, str) or not isinstance(keyword, str):
            self._send_json(400, False, '❌ 잘못된 요청입니다.')
            return None
        board, keyword = board.strip().lower(), keyword.strip()
        if board and not FM_MID_RE.fullmatch(board):
            self._send_json(400, False, '❌ 에펨코리아 게시판 이름(주소의 영문, 예: football_world)을 확인해 주세요.')
            return None
        if not keyword or len(keyword) > MAX_KEYWORD_LENGTH or any(ch in keyword for ch in '\r\n\t'):
            self._send_json(400, False, f'❌ 키워드는 줄바꿈 없이 {MAX_KEYWORD_LENGTH}자 이하로 입력해 주세요.')
            return None
        return group_id, board, keyword

    def _handle_fm_link(self):
        """에펨코리아 바로가기: 누른 시각 기록(open, 누구나) · 추가(add)·빼기(remove, 관리자).
        {action, group_id, board, keyword[, password]}. 서버는 에펨코리아에 요청하지 않음"""
        action = self._body.get('action')
        if action in ('seen_init', 'read', 'read_all', 'found'):
            self._handle_fm_seen(action)
            return
        if action == 'client_error':
            # FM키워드 줄(탬퍼몽키)이 사용자 브라우저에서 오류로 멈췄을 때 알려 오는 한 줄 (원인을 서버 기록에서 보려고)
            message = str(self._body.get('message') or '')[:300].replace('\n', ' | ')
            where = str(self._body.get('where') or '')[:40]
            version = str(self._body.get('version') or '')[:20]
            log_msg(f"[FM키워드 줄] 브라우저 오류 ({version}, {where}): {message}", "WARN")
            self._send_json(200, True, '기록했습니다.')
            return
        if action in ('reorder', 'reorder_groups', 'move'):
            self._handle_fm_reorder(action)
            return
        if action not in ('open', 'add', 'remove'):
            self._send_json(400, False, '❌ 지원하지 않는 작업입니다.')
            return
        if action != 'open' and not self._authorize(self._body.get('password', ''), '에펨코리아 바로가기', script_ok=True):
            return
        found = self._fm_link_params()
        if not found:
            return
        group_id, board, keyword = found
        if action == 'open':
            at = touch_fm_link(group_id, board, keyword)
            if at is None:
                self._send_json(404, False, '❌ 없는 바로가기입니다.')
                return
            self._send_data(200, {'success': True, 'last_opened': at})
            return
        if action == 'add':
            try:
                links = add_fm_link(group_id, board, keyword)
            except ValueError as ve:
                self._send_json(400, False, f'❌ {ve}')
                return
        else:
            links = remove_fm_link(group_id, board, keyword)
            if links is None:
                self._send_json(404, False, '❌ 없는 바로가기입니다.')
                return
        log_msg(f"[API] 에펨코리아 바로가기 {'추가' if action == 'add' else '빼기'}: 게시판 #{group_id} {board or '전체'}/{keyword}")
        self._send_data(200, {'success': True, 'links': links})

    def _handle_fm_reorder(self, action):
        """FM키워드 순서 (관리자): reorder {group_id, links: [{board, keyword}]} 게시판 안 바로가기 순서 ·
        reorder_groups {ids: [게시판 ID]} 카드 순서 ·
        move {from_group, group_id, board, keyword, links} 바로가기 하나를 다른 카드로 (links는 받는 카드의 옮긴 뒤 순서)"""
        params = self._body
        if not self._authorize(params.get('password', ''), 'FM키워드 순서', script_ok=True):
            return
        try:
            if action == 'reorder_groups':
                ids = params.get('ids')
                if not isinstance(ids, list) or len(ids) > 1000 or any(type(i) is not int for i in ids):
                    self._send_json(400, False, '❌ 잘못된 요청입니다.')
                    return
                reorder_fm_groups(ids)
                log_msg(f"[API] FM키워드 카드 순서 바꿈: {len(ids)}개")
                self._send_data(200, {'success': True})
                return
            group_id, links = params.get('group_id'), params.get('links')
            if (type(group_id) is not int or not isinstance(links, list) or len(links) > MAX_FM_LINKS
                    or any(not isinstance(l, dict) or not isinstance(l.get('board'), str) or not isinstance(l.get('keyword'), str) for l in links)):
                self._send_json(400, False, '❌ 잘못된 요청입니다.')
                return
            order = [(l['board'], l['keyword']) for l in links]
            if action == 'move':
                from_id, board, keyword = params.get('from_group'), params.get('board'), params.get('keyword')
                if type(from_id) is not int or not isinstance(board, str) or not isinstance(keyword, str):
                    self._send_json(400, False, '❌ 잘못된 요청입니다.')
                    return
                from_links, to_links = move_fm_link(from_id, group_id, board, keyword, order)
                log_msg(f"[API] FM키워드 옮김: 게시판 #{from_id} → #{group_id} {board or '전체'}/{keyword}")
                self._send_data(200, {'success': True, 'from_links': from_links, 'links': to_links})
                return
            result = reorder_fm_links(group_id, order)
        except ValueError as ve:
            self._send_json(409, False, f'❌ {ve}')
            return
        log_msg(f"[API] FM키워드 순서 바꿈: 게시판 #{group_id}")
        self._send_data(200, {'success': True, 'links': result})

    def _handle_fm_seen(self, action):
        """새 글 기준 (FM키워드 줄, 누구나): seen_init {board, keyword, max} 처음 기준 · read {post} 글 하나 읽음 ·
        read_all {board, keyword, max} 모두 읽음 · found {board, keyword, max, ids} 검색 결과에서 확인한 새 글 번호. 글 번호는 에펨코리아 글 번호 (보고 있는 화면에서 읽은 값)"""
        params = self._body
        def number(value):
            return value if type(value) is int and 0 < value < 10 ** 13 else None
        if action == 'read':
            post = number(params.get('post'))
            if post is None:
                self._send_json(400, False, '❌ 잘못된 요청입니다.')
                return
            self._send_data(200, {'success': True, 'changed': fm_seen_read(post)})
            return
        board, keyword, top = params.get('board'), params.get('keyword'), number(params.get('max'))
        if (not isinstance(board, str) or not isinstance(keyword, str) or top is None
                or (board and not FM_MID_RE.fullmatch(board)) or not keyword.strip() or len(keyword) > MAX_KEYWORD_LENGTH):
            self._send_json(400, False, '❌ 잘못된 요청입니다.')
            return
        keyword = keyword.strip()
        if action == 'found':
            ids, titles = params.get('ids'), params.get('titles') or {}
            if (not isinstance(ids, list) or len(ids) > 100 or any(number(i) is None for i in ids)
                    or not isinstance(titles, dict) or len(titles) > 100 or any(not isinstance(t, str) for t in titles.values())):
                self._send_json(400, False, '❌ 잘못된 요청입니다.')
                return
            # 제목 {"글 번호": 제목} (하루 요약에 씀, 예전 FM키워드 줄은 보내지 않음)
            titles = {int(k): v for k, v in titles.items() if str(k).isdigit()}
            found = fm_seen_found(board, keyword, ids, titles)
            if found is None:
                self._send_json(404, False, '❌ 새 글 기준이 없습니다.')
                return
            self._send_data(200, {'success': True, 'found_ids': found})
            return
        if action == 'seen_init':
            seen_max, read_ids = fm_seen_init(board, keyword, top)
            self._send_data(200, {'success': True, 'seen_max': seen_max, 'read_ids': read_ids})
        else:
            self._send_data(200, {'success': True, 'seen_max': fm_seen_read_all(board, keyword, top), 'read_ids': []})

    def _handle_fm_archive(self):
        """에펨코리아 글 화면의 보관 (관리자): {password, no, head_html, content_html, comments_html, page_title, mid, board_name,
        board?, keyword?(예전 화면이 보내던 FM키워드, 게시판을 못 읽었을 때만 씀)}. 사용자가 보고 있던 에펨코리아 글 화면의 내용을
        에펨 보관함에 담음 (키워드에는 연결하지 않고 원래 게시판으로 묶음). 다시 보관하면 본문을 새로 고치고 지금 보이는 댓글을 더함. 서버는 에펨코리아에 요청하지 않음"""
        params = self._body
        if not self._authorize(params.get('password', ''), 'FM키워드 글 보관', script_ok=True):
            return
        board, keyword = params.get('board') or '', params.get('keyword') or ''
        mid, board_name = params.get('mid') or '', params.get('board_name') or ''
        if (not all(isinstance(v, str) for v in (board, keyword, mid, board_name)) or (board and not FM_MID_RE.fullmatch(board))
                or (keyword and not keyword.strip()) or len(keyword) > MAX_KEYWORD_LENGTH
                or (mid and not FM_MID_RE.fullmatch(mid)) or len(board_name) > 200):
            self._send_json(400, False, '❌ 잘못된 요청입니다.')
            return
        keyword = keyword.strip()
        board_name = ' '.join(board_name.split())[:60]
        try:
            post = parse_archive(params)
            # 원래 게시판을 못 읽은 예전 화면이면 FM키워드의 게시판으로 (키워드에는 연결하지 않음)
            first, comments = save_fm_archive(post, mid or board.strip().lower(), board_name)
        except ValueError as ve:
            self._send_json(400, False, f'❌ {ve}')
            return
        where = board_name or mid or board or '에펨코리아'
        log_msg(f"[API] 에펨코리아 글 {'보관' if first else '다시 보관'}: #{post['id']} {where} "
                f"(본문 {len(post['content'])}줄, 댓글 {comments}개)")
        self._send_data(200, {'success': True, 'first': first, **fm_archive_status(post['id'])})

    def _handle_folder(self):
        """묶음 만들기·이름 바꾸기·삭제·순서 (관리자 로그인 필요)"""
        params = self._body
        if not self._authorize(params.get('password', ''), '묶음 관리'):
            return
        action = params.get('action')
        folder_id = params.get('id')
        if action in ('rename', 'delete', 'move') and not isinstance(folder_id, int):
            self._send_json(400, False, '❌ 존재하지 않는 묶음입니다.')
            return
        if action in ('create', 'rename'):
            name = str(params.get('name', '')).strip()
            if not name or len(name) > MAX_GROUP_NAME_LENGTH or any(ch in name for ch in '\r\n\t'):
                self._send_json(400, False, f'❌ 묶음 이름은 줄바꿈 없이 {MAX_GROUP_NAME_LENGTH}자 이하로 입력해 주세요.')
                return
            try:
                saved_id = save_folder(folder_id if action == 'rename' else None, name)
            except ValueError as ve:
                self._send_json(400, False, f'❌ {ve}')
                return
            log_msg(f"[API] 묶음 {'추가' if action == 'create' else '이름 변경'}: {name}")
            self._send_data(200, {'success': True, 'id': saved_id, 'message': f"📁 '{name}' 묶음을 저장했습니다."})
        elif action == 'delete':
            if not delete_folder(folder_id):
                self._send_json(400, False, '❌ 존재하지 않는 묶음입니다.')
                return
            log_msg(f"[API] 묶음 삭제: #{folder_id}")
            self._send_json(200, True, '🗑️ 묶음을 삭제했습니다. 안에 있던 게시판은 묶음 없이 남습니다.')
        elif action == 'move' and params.get('direction') in ('up', 'down'):
            if not move_folder(folder_id, params['direction']):
                self._send_json(400, False, '❌ 존재하지 않는 묶음입니다.')
                return
            self._send_json(200, True, '묶음을 옮겼습니다.')
        else:
            self._send_json(400, False, '❌ 지원하지 않는 작업입니다.')

    def _handle_login(self):
        """예전 관리자 암호 로그인: 관리자 암호가 없어져서 늘 거절 (예전 화면이 부르면 아이디로 로그인하라고 알려 줌)"""
        self._send_json(410, False, '❌ 관리자 암호 로그인은 없어졌어요. 아이디로 로그인해 주세요.')

    def _viewer_reply(self, viewer):
        """로그인한 사람을 화면에 알려 주는 모양 (게시판 session me·login)"""
        return {'role': viewer['role'] if viewer else None, 'name': viewer['name'] if viewer else '',
                'login_id': (viewer or {}).get('login_id', ''), 'open': bool(viewer and viewer.get('open')),
                'features': list(viewer['features']) if viewer else [], 'games': list(viewer['games']) if viewer else [],
                'groups': sorted(viewer['allowed']) if viewer and viewer['allowed'] is not None else None}

    def _handle_board_session(self):
        """하나로 합친 계정 로그인 (키워드 게시판 로그인 창) {action: me|check|signup-page|login|signup|password|logout, login_id, name, password, note, page, remember, switch}.
        login에 switch=true면 아이디 바꾸기(account.js): 로그인이 되면 이 기기에서 쓰던 앞사람의 로그인을 끊음 (틀리면 앞사람 그대로).
        me: 지금 누구인지 {role: admin|member|null, name, login_id, features, groups}. check: 아이디를 이미 쓰는지 {taken}.
        signup-page: 그 페이지(page)에서 가입하면 켜질 기능 {feature, label} (없으면 둘 다 ''). signup도 page를 함께 보냄.
        password: 로그인한 회원이 비밀번호 바꾸기 {password(지금), new_password}"""
        action = self._body.get('action')
        ip = client_ip(self.client_address[0], self.headers)
        if action == 'me':
            reply = {'success': True, **self._viewer_reply(self._board_viewer())}
            # 화면이 기억한 관리자 로그인 키(token)가 아직 쓸 수 있는지 (관리자 권한을 받은 회원의 키는 권한을 빼면 풀림).
            # 무작위 로그인 값만 맞춰 봐요
            token = self._body.get('token')
            if isinstance(token, str) and token:
                admin = self._admin_session(token)
                reply['token_ok'] = bool(admin)
                if admin and self._board_cookie_value() != token:
                    # 로그인 값은 기억하는데 쿠키가 없거나 다른 사람 것 (쿠키를 지운 기기 등): 그 로그인 값으로 쿠키를 다시 줌
                    reply.update(self._viewer_reply({'role': 'admin', 'allowed': None, 'name': admin['name'],
                                                     'login_id': admin['login_id'], 'user_id': admin['id'],
                                                     'features': list(accounts.FEATURE_KEYS), 'games': admin['games']}))
                    body = json.dumps(reply, ensure_ascii=False).encode('utf-8')
                    self._send_body(200, body, 'application/json; charset=utf-8', {'Set-Cookie': self._session_cookies(token, self.BOARD_COOKIE_AGE)})
                    return
            elif self._admin_session(self._board_cookie_value()):
                # 관리자로 로그인한 쿠키는 있는데 화면이 로그인 키를 모르면 알려 줌 (가계부 화면에서 로그인했을 때 등).
                # 다른 사이트는 이 답을 읽을 수 없어요 (CORS)
                reply['token'] = self._board_cookie_value()
            self._send_data(200, reply)
            return
        if action == 'logout':
            for value in {self._board_cookie_value(), self._ledger_token()}:
                if value:
                    accounts.logout(value)
            body = json.dumps({'success': True}).encode('utf-8')
            self._send_body(200, body, 'application/json; charset=utf-8', {'Set-Cookie': self._session_cookies('', 0)})
            return
        if action == 'check':
            try:
                taken = accounts.id_taken(self._body.get('login_id'))
            except accounts.AccountError as e:
                self._send_data(200, {'success': True, 'taken': False, 'invalid': True, 'message': str(e)})
                return
            self._send_data(200, {'success': True, 'taken': taken, 'invalid': False})
            return
        if action == 'signup-page':
            feature = accounts.page_feature(self._body.get('page'))
            self._send_data(200, {'success': True, 'feature': feature, 'label': accounts.FEATURE_LABELS.get(feature, '')})
            return
        if action == 'password':
            viewer = self._board_viewer()
            if not viewer or not viewer.get('user_id'):   # 관리자 권한을 받은 회원도 자기 비밀번호를 바꿔요
                self._send_json(401, False, '❌ 로그인이 필요해요.')
                return
            if _is_locked_out(ip):
                self._send_json(429, False, '❌ 실패가 반복되어 잠시 막혔어요. 10분 뒤에 다시 해 주세요.')
                return
            try:
                accounts.change_password(viewer['user_id'], self._body.get('password'), self._body.get('new_password'),
                                         keep_token=self._board_cookie_value())
            except accounts.AccountError as e:
                if '지금 비밀번호' in str(e):
                    _record_auth_failure(ip)
                self._send_json(400, False, f'❌ {e}')
                return
            _clear_auth_failures(ip)
            log_msg(f"[계정] 비밀번호 바꿈: {viewer['login_id']}")
            self._send_json(200, True, '비밀번호를 바꿨어요. 다른 기기는 로그아웃됐어요.')
            return
        if action not in ('login', 'signup'):
            self._send_json(400, False, '❌ 잘못된 요청입니다.')
            return
        if _is_locked_out(ip):
            self._send_json(429, False, '❌ 로그인 실패가 반복되어 잠시 막혔어요. 10분 뒤에 다시 해 주세요.')
            return
        b = self._body
        login_id, password = b.get('login_id'), b.get('password')
        if action == 'signup':
            self._account_signup(login_id, b.get('name'), password, b.get('note', ''), b.get('page'))
            return
        try:
            token, user = accounts.login(login_id, password)
        except accounts.AccountError as e:
            if str(e) == 'pending':
                self._send_json(403, False, '❌ 아직 관리자가 허락하지 않았어요.')
                return
            _record_auth_failure(ip)
            log_msg(f"[API] 로그인 실패: {ip}", "WARN")
            self._send_json(401, False, '❌ 아이디 또는 비밀번호가 맞지 않아요.')
            return
        _clear_auth_failures(ip)
        if b.get('switch') is True:
            for value in {self._board_cookie_value(), self._ledger_token()} - {'', token}:
                accounts.logout(value)
        log_msg(f"[계정] {'아이디 바꿈' if b.get('switch') is True else '로그인'}: {user['login_id']} ({ip})")
        admin = user['admin']
        reply = {'success': True, 'role': 'admin' if admin else 'member', 'name': user['name'], 'login_id': user['login_id'],
                 'features': user['features'], 'games': user['games'], 'groups': None if admin else (user['groups'] if 'board' in user['features'] else [])}
        if admin:
            # 관리자 화면(관리 버튼·관리자 페이지)이 쓰는 로그인 키 = 자기 로그인(세션) 값: 권한을 빼거나 로그아웃하면 바로 못 써요
            reply['token'] = token
            reply['manager'] = user['manager']
            reply['owner'] = user['owner']
        moved = self._move_guest(user)
        if moved:
            reply.update(moved=moved, user_id=user['id'])      # 이 기기에 남은 사본의 주인도 바꾸게 (nav.js takeGuest)
        body = json.dumps(reply, ensure_ascii=False).encode('utf-8')
        # '로그인 유지'를 끄면 브라우저를 닫을 때 로그아웃 (켜면 180일)
        age = self.BOARD_COOKIE_AGE if b.get('remember', True) is not False else None
        self._send_body(200, body, 'application/json; charset=utf-8', {
            'Set-Cookie': self._session_cookies(token, age) + [f'guest_{g}=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax' for g in moved]})

    def _account_signup(self, login_id, name, password, note='', page=''):
        """회원가입 = 가입 요청 (게시판·가계부 화면 모두). 관리자가 허락하면 가입한 페이지(page)의 기능만 켜져요"""
        if isinstance(name, str) and ' '.join(name.split()) == ledger.LEDGER_ADMIN_NAME:
            self._send_json(400, False, '❌ 이미 있는 이름이에요. 다른 이름을 넣어 주세요.')
            return
        ip = client_ip(self.client_address[0], self.headers)
        if not _signup_allowed(ip):
            log_msg(f"[계정] 가입 요청이 너무 잦아 거절: {ip}", "WARN")
            self._send_json(429, False, '❌ 가입 요청이 너무 잦아요. 한 시간 뒤에 다시 해 주세요.')
            return
        try:
            login_id = accounts.signup(login_id, name, password, note, page)
        except accounts.AccountError as e:
            self._send_json(400, False, f'❌ {e}')
            return
        _record_signup(ip)
        label = accounts.FEATURE_LABELS.get(accounts.page_feature(page), '')
        log_msg(f"[계정] 가입 요청: {login_id}" + (f' ({label})' if label else ''))
        signup_push.asked(login_id)      # 원래 관리자의 휴대폰에 알림
        then = f'로그인해서 {label}만 쓸 수 있어요.' if label else '로그인할 수 있어요.'
        self._send_data(200, {'success': True, 'login_id': login_id, 'label': label,
                              'message': f'가입 요청을 보냈어요. 관리자가 허락하면 아이디 {login_id}로 {then}'})

    def _handle_admin_users(self):
        """관리자 페이지 (관리자로 로그인): {action: list|approve|remove|revoke|reset|features|groups|games|merge|apart|manager|script-key,
        user_id, features: [기능 키], groups: [게시판 id], games: [게임] 또는 null(모든 게임), target_id(merge: 합칠 가계부 계정), on(manager: 관리자 권한 주기·빼기)}.
        관리자 권한을 주고 빼는 일과 권한 받은 사람을 바꾸는 일은 원래 관리자만 (권한 받은 회원끼리 서로 바꾸지 못하게).
        답은 늘 바뀐 뒤의 사람 목록 (accounts.people). reset(비밀번호 초기화)은 임시 비밀번호(temp_password)도 함께"""
        if not self._authorize(self._body.get('password', ''), '사용자 관리'):
            return
        b, action = self._body, self._body.get('action')
        target = b.get('user_id')
        extra = {}
        try:
            if action == 'list':
                pass
            elif action == 'script-key':
                # FM키워드 줄 스크립트 키 새로 만들기 (원래 관리자만, 키는 이때 한 번만 보여 줘요)
                if not self._auth_owner:
                    self._send_json(403, False, '❌ 스크립트 키는 원래 관리자만 만들 수 있어요.')
                    return
                extra['script_key'] = accounts.new_script_key()
            elif type(target) is not int:
                self._send_json(400, False, '❌ 잘못된 요청입니다.')
                return
            elif not self._auth_owner and (action == 'manager' or accounts.is_manager(target)):
                self._send_json(403, False, '❌ 관리자 권한은 원래 관리자만 바꿀 수 있어요.')
                return
            elif action == 'manager':
                accounts.set_manager(target, b.get('on'))
            elif action in ('approve', 'remove', 'revoke'):
                getattr(accounts, action)(target)
            elif action == 'reset':
                extra['temp_password'] = accounts.reset_password(target)
            elif action == 'features':
                accounts.set_features(target, b.get('features'))
            elif action == 'groups':
                accounts.set_groups(target, b.get('groups'))
            elif action == 'games' and 'games' in b:
                accounts.set_games(target, b['games'])
            elif action == 'merge' and type(b.get('target_id')) is int:
                accounts.merge(target, b['target_id'])
            elif action == 'apart':
                accounts.keep_apart(target)
            else:
                self._send_json(400, False, '❌ 잘못된 요청입니다.')
                return
        except accounts.AccountError as e:
            self._send_json(400, False, f'❌ {e}')
            return
        if action != 'list':
            log_msg(f"[계정] 관리자 {action}: {target}" + ('' if self._auth_owner else ' (관리자 권한 받은 회원)'))
        self._send_data(200, {'success': True, **accounts.people(), 'owner': self._auth_owner,
                              'script_key_set': accounts.script_key_set(), **extra})

    # ==========================================
    # 만화 뷰어 (/comics/, comics.py)
    # 이미지(<img>)는 요청에 로그인 키를 담을 수 없어 로그인 쿠키(board_session)로 확인. 만화 쿠키(comics_key)는 예전 것을 지울 때만 씀
    # ==========================================
    COMICS_COOKIE = 'comics_key'

    def _comics_authorized(self):
        """'만화' 기능을 받은 회원(관리자 포함)의 로그인 쿠키"""
        return self._member_has('comics')

    def _comics_cookie(self, value, max_age):
        return f"{self.COMICS_COOKIE}={value}; Path=/api/comics/; Max-Age={max_age}; HttpOnly; SameSite=Strict"

    def _handle_comics_session(self):
        """만화를 볼 수 있는지 (로그인 쿠키로 확인, 따로 받는 쿠키는 없어졌어요). action=logout이면 예전 쿠키를 지움"""
        if self._body.get('action') == 'logout':
            body = json.dumps({'success': True}).encode('utf-8')
            self._send_body(200, body, 'application/json; charset=utf-8', {'Set-Cookie': self._comics_cookie('', 0)})
            return
        if self._comics_authorized():
            self._send_json(200, True, '로그인되어 있어요.')
        else:
            self._send_json(401, False, '❌ 로그인해 주세요.')

    # ==========================================
    # 동영상: 만화와 같이 로그인 쿠키로 ('동영상' 기능을 받은 회원·관리자)
    # ==========================================
    VIDEOS_COOKIE = 'videos_key'
    STREAM_CHUNK = 256 * 1024

    def _videos_authorized(self):
        """'동영상' 기능을 받은 회원(관리자 포함)의 로그인 쿠키"""
        return self._member_has('videos')

    def _videos_admin(self):
        """관리자로 로그인한 쿠키"""
        viewer = self._board_viewer()
        return bool(viewer) and viewer['role'] == 'admin'

    def _videos_cookie(self, value, max_age):
        return f"{self.VIDEOS_COOKIE}={value}; Path=/api/videos/; Max-Age={max_age}; HttpOnly; SameSite=Strict"

    def _handle_videos_session(self):
        """동영상을 볼 수 있는지 (로그인 쿠키로 확인, 따로 받는 쿠키는 없어졌어요). action=logout이면 예전 쿠키를 지움"""
        if self._body.get('action') == 'logout':
            body = json.dumps({'success': True}).encode('utf-8')
            self._send_body(200, body, 'application/json; charset=utf-8', {'Set-Cookie': self._videos_cookie('', 0)})
            return
        if self._videos_authorized():
            self._send_json(200, True, '로그인되어 있어요.')
        else:
            self._send_json(401, False, '❌ 로그인해 주세요.')

    def _handle_videos_get(self, pure_path, query):
        if not self._videos_authorized():
            self._send_json(401, False, '❌ 로그인이 필요합니다.')
            return
        if not videos.configured():
            self._send_data(200, {'configured': False})
            return
        path = query.get('p', [''])[0]
        if pure_path == '/api/videos/list':
            listing = videos.list_dir(path)
            if listing is None:
                self._send_data(404, {'found': False})
                return
            if not listing['path']:
                listing['recent'] = videos.recent()
                for item in listing['recent']:
                    item['playable'] = True
                # 많이 본 영상 (맨 위 폴더에서만)
                listing['popular'] = video_convert.annotate({'videos': videos.popular()})['videos']
            video_convert.annotate(listing)
            listing['favorite_count'] = videos.favorite_count()
            self._send_data(200, {'configured': True, **listing})
        elif pure_path == '/api/videos/favorites':
            # 즐겨찾기 보기: 모든 폴더의 즐겨찾기 (최근에 넣은 것부터)
            self._send_data(200, {'videos': video_convert.annotate({'videos': videos.favorites()})['videos']})
        elif pure_path == '/api/videos/status':
            # 재생 화면이 열 때: 그대로 재생되는지, 변환이 필요한지, 변환 진행 상황
            found = video_convert.status(path.replace('\\', '/').strip('/'))
            if found is None:
                self._send_data(404, {'found': False})
            else:
                self._send_data(200, found)
        elif pure_path == '/api/videos/search':
            # 동영상 폴더 전체에서 이름·폴더 검색 (videos.all_videos: 기억해 둔 전체 목록)
            found, total = videos.search(query.get('q', [''])[0][:100])
            self._send_data(200, {'videos': video_convert.annotate({'videos': found})['videos'], 'total': total})
        elif pure_path == '/api/videos/random':
            # 랜덤 재생할 영상: 폴더(하위 폴더 포함) 안에서 바로 재생되는 것 (변환이 필요한데 아직 안 된 영상은 뺌). 섞기는 화면이 함
            # fav=1이면 즐겨찾기한 영상만 (폴더와 상관없이)
            found = videos.favorites() if query.get('fav', [''])[0] == '1' else videos.under(path)
            if found is None:
                self._send_data(404, {'found': False})
                return
            # seen: 한 번이라도 재생한 영상(조회수나 이어 보기 기록이 있음) — 화면의 '안 본 영상만' 랜덤이 뺌
            annotated = video_convert.annotate({'videos': videos._with_progress(found)})['videos']
            self._send_data(200, {'videos': [{'path': v['path'], 'name': v['name'], 'folder': v['folder'],
                                              'seen': bool(v.get('views') or v.get('progress')), 'duration': v['duration']}
                                             for v in annotated if v['converted'] or not v['convert']]})
        elif pure_path == '/api/videos/all':
            # 모든 영상 보기: 폴더 전체를 정렬해 한 쪽씩 (sort: name·added·views·watched·size, dir: asc·desc)
            sort = query.get('sort', ['name'])[0]
            try:
                offset = int(query.get('offset', ['0'])[0])
                limit = int(query.get('limit', ['60'])[0])
            except ValueError:
                self._send_json(400, False, '❌ 잘못된 요청입니다.')
                return
            if sort not in videos.SORTS:
                sort = 'name'
            found, total = videos.sorted_all(sort, query.get('dir', [''])[0] == 'desc', offset, limit)
            self._send_data(200, {'videos': video_convert.annotate({'videos': found})['videos'], 'total': total, 'offset': max(0, offset)})
        elif pure_path == '/api/videos/latest':
            # 최근에 들어온 영상 (목록 맨 위 '최근 추가')
            self._send_data(200, {'videos': video_convert.annotate({'videos': videos.latest()})['videos']})
        elif pure_path == '/api/videos/samples':
            samples = videos.folder_samples(path)
            if samples is None:
                self._send_data(404, {'found': False})
            else:
                self._send_data(200, {'samples': samples})
        elif pure_path == '/api/videos/thumb':
            found = videos.thumbnail(path)
            if not found:
                self.send_response(404)
                self.end_headers()
                return
            content, tag = found
            self._send_body(200, content, 'image/jpeg', cache_control='private, max-age=2592000', etag=f'"{tag}"')
        elif pure_path == '/api/videos/subs':
            text = videos.subtitle_vtt(path)
            if text is None:
                self.send_response(404)
                self.end_headers()
                return
            self._send_body(200, text.encode('utf-8'), 'text/vtt; charset=utf-8', cache_control='private, max-age=3600')
        elif pure_path == '/api/videos/file':
            full = videos.video_file(path)
            if not full:
                self.send_response(404)
                self.end_headers()
                return
            download = query.get('download', [''])[0] == '1'
            # 브라우저용으로 변환해 둔 것이 있으면 그것을 보냄 (내려받기는 원본 그대로)
            converted = None if download else video_convert.converted_file(full)
            if converted:
                self._stream_file(converted, 'video/mp4', layout=video_fix.layout(converted))
                return
            # 표시 순서표(ctts)가 빠진 MP4는 고친 moov를 끼워 보냄
            fixed = None if download else video_fix.layout(full)
            self._stream_file(full, videos.content_type(full), download=download, layout=fixed)
        elif pure_path == '/api/videos/scenes':
            # 장면 그림(재생바 미리보기·장면 칸)이 있는지. want=1이면 없을 때 변환 작업기에 부탁
            path = path.replace('\\', '/').strip('/')
            found = video_scenes.info(path)
            if found is None:
                self._send_data(404, {'found': False})
                return
            if found['state'] == 'none' and query.get('want', [''])[0] == '1':
                video_scenes.want(path)
                found['state'] = 'waiting'
            self._send_data(200, found)
        elif pure_path == '/api/videos/scene-sheet':
            sheet = video_scenes.sheet_file(path)
            try:
                with open(sheet or '', 'rb') as f:
                    content = f.read()
            except OSError:
                self.send_response(404)
                self.end_headers()
                return
            self._send_body(200, content, 'image/jpeg', cache_control='private, max-age=2592000', etag=f'"{os.path.basename(sheet)[:16]}"')
        elif pure_path == '/api/videos/marks':
            self._send_data(200, {'marks': video_scenes.marks(path.replace('\\', '/').strip('/'))})
        elif pure_path == '/api/videos/mark-shot':
            number = query.get('id', [''])[0]
            content = video_scenes.mark_shot(int(number)) if number.isascii() and number.isdigit() and len(number) < 15 else None
            if not content:
                self.send_response(404)
                self.end_headers()
                return
            self._send_body(200, content, 'image/jpeg', cache_control='private, max-age=2592000', etag=f'"m{number}"')
        elif pure_path == '/api/videos/prepare':
            # 재생 중에 다음 영상을 미리 고쳐 둠 → 다음 영상은 바로 열림
            full = videos.video_file(path)
            if full:
                video_fix.prepare(full)
            self._send_data(202 if full else 404, {'queued': bool(full)})
        else:
            self.send_response(404)
            self.end_headers()

    def _stream_file(self, full, content_type, download=False, layout=None, filename=None):
        """큰 파일을 조금씩 보냄. Range 요청이면 그 부분만 (영상의 원하는 위치로 바로 건너뛰기)
        layout: (전체 크기, [(원본 시작, 길이) 또는 bytes, ...]) — 원본 일부와 고친 조각을 이어 붙인 가상의 파일"""
        size, parts = layout if layout else (os.path.getsize(full), [(0, os.path.getsize(full))])
        start, end, status = 0, size - 1, 200
        match = re.fullmatch(r'bytes=(\d*)-(\d*)', (self.headers.get('Range') or '').strip())
        if match and (match.group(1) or match.group(2)):
            if match.group(1):
                start = int(match.group(1))
                end = min(int(match.group(2)), size - 1) if match.group(2) else size - 1
            else:
                start = max(0, size - int(match.group(2)))
            if start > end or start >= size:
                self.send_response(416)
                self.send_header('Content-Range', f'bytes */{size}')
                self.send_header('Content-Length', '0')
                self.end_headers()
                return
            status = 206
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(end - start + 1))
        self.send_header('Accept-Ranges', 'bytes')
        self.send_header('Cache-Control', 'private, max-age=3600')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        if status == 206:
            self.send_header('Content-Range', f'bytes {start}-{end}/{size}')
        if download:
            self.send_header('Content-Disposition', f"attachment; filename*=UTF-8''{quote(filename or os.path.basename(full))}")
        self.end_headers()
        try:
            with open(full, 'rb') as f:
                pos = 0  # 가상의 파일에서 지금 조각이 시작하는 자리
                for part in parts:
                    length = len(part) if isinstance(part, bytes) else part[1]
                    lo, hi = max(start, pos), min(end + 1, pos + length)
                    if lo < hi:
                        if isinstance(part, bytes):
                            self.wfile.write(part[lo - pos:hi - pos])
                        else:
                            f.seek(part[0] + lo - pos)
                            left = hi - lo
                            while left > 0:
                                chunk = f.read(min(self.STREAM_CHUNK, left))
                                if not chunk:
                                    break
                                self.wfile.write(chunk)
                                left -= len(chunk)
                    pos += length
        except CLIENT_GONE:
            # 건너뛰기·창 닫기로 브라우저가 받던 요청을 끊은 것 (정상)
            pass

    # ==========================================
    # 가계부 (ledger.py): 아이디·비밀번호로 로그인하면 가계부 API에만 쓰는 쿠키 (원래 관리자도 자기 아이디로)
    # ==========================================
    LEDGER_COOKIE = 'ledger_session'
    LEDGER_COOKIE_AGE = 180 * 24 * 3600

    def _ledger_token(self):
        try:
            morsel = SimpleCookie(self.headers.get('Cookie') or '').get(self.LEDGER_COOKIE)
        except CookieError:
            return ''
        return morsel.value if morsel else ''

    def _ledger_cookie(self, value, max_age):
        return f"{self.LEDGER_COOKIE}={value}; Path=/api/ledger/; Max-Age={max_age}; HttpOnly; SameSite=Strict"

    # YeYe홈(/api/ledger/*) 주소마다 필요한 기능 (accounts.FEATURES). 여기 없는 주소는 가계부(ledger)
    LEDGER_FEATURES = {'home': ('yeye',), 'cards': ('card',), 'duty': ('duty',), 'memo': ('memo',), 'memo-photo': ('memo',),
                       'memo-photo-upload': ('memo',), 'interior': ('interior',),
                       'hook-key': ('ledger', 'card'), 'inbox': ('ledger', 'card'),
                       'stocks': ('stocks',), 'karaoke': ('karaoke',), 'karaoke-upload': ('karaoke',)}
    # 기능 확인 없이 로그인만 (앱 정보·로그인·관리자만 쓰는 곳은 그 안에서 확인)
    LEDGER_OPEN = ('me', 'session', 'app', 'app.apk', 'app-upload', 'admin')
    # 근무표 주소지만 휴대폰 앱의 알림 받기 등록은 기능 없이도 (앱이 로그인하면 늘 보냄)
    LEDGER_FREE_ACTIONS = {'duty': ('push-token', 'push-token-delete')}

    def _ledger_features(self):
        """이 요청에 필요한 기능 (그중 하나만 있어도 됨). 없으면 ()"""
        rest = self.path.split('?')[0][len('/api/ledger/'):]
        head = rest.split('/')[0]
        if head in self.LEDGER_OPEN:
            return ()
        body = getattr(self, '_body', None) if self.command == 'POST' else None
        if isinstance(body, dict) and body.get('action') in self.LEDGER_FREE_ACTIONS.get(head, ()):
            return ()
        return self.LEDGER_FEATURES.get(head, ('ledger',))

    def _ledger_user(self):
        """로그인한 사람. 없으면 401, 이 주소의 기능을 받지 못했으면 403으로 답하고 None"""
        user = ledger.user_for_token(self._ledger_token())
        if not user:
            self._send_json(401, False, '❌ 로그인이 필요합니다.')
            return None
        need = self._ledger_features()
        if need and not user['admin'] and not any(f in user['features'] for f in need):
            self._send_json(403, False, FEATURE_DENIED)
            return None
        self._sync_board_cookie()
        return user

    def _sync_board_cookie(self):
        """계정을 합치기 전에 가계부(앱)로 로그인한 기기는 가계부 쿠키(/api/ledger/에만 붙음)만 있어서
        로그인해야 여는 화면(게임 등, SITE_LOCKED_PAGES)이 로그인 창으로 보냄. 게시판 쿠키가 없거나 지난 것이면
        같은 로그인 값으로 채워 줌 (다른 사람으로 살아 있는 게시판 쿠키는 건드리지 않음)"""
        token, board = self._ledger_token(), self._board_cookie_value()
        if board == token or accounts.user_for_token(board):
            return
        self._refill_cookie = self._board_cookie(token, self.BOARD_COOKIE_AGE)

    def _ledger_reply(self, fn):
        """ledger 함수를 부르고 거절 이유(LedgerError)는 400으로"""
        try:
            result = fn()
        except ledger.LedgerError as e:
            self._send_json(400, False, f'❌ {e}')
            return
        self._send_data(200, {'success': True, **(result or {})})

    LEDGER_EXPORT_RE = re.compile(r'/api/ledger/export/([A-Za-z0-9_-]{16,40})\.xlsx')

    def _handle_ledger_get(self, pure_path, query):
        # 엑셀 받기: 주소의 열쇠가 곧 허락 (앱에서는 바깥 브라우저가 받아 로그인 쿠키가 없음). 10분 동안만
        match = self.LEDGER_EXPORT_RE.fullmatch(pure_path)
        if match:
            made = ledger.export_file(match.group(1))
            if not made:
                self._send_body(410, '받기 주소가 지났어요. 가계부에서 엑셀을 다시 눌러 주세요.'.encode('utf-8'), 'text/plain; charset=utf-8')
                return
            name, data = made
            self._send_body(200, data, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                            {'Content-Disposition': f"attachment; filename*=UTF-8''{quote(name)}"})
            return
        # 인테리어 내보낸 그림 받기: 앱(웹뷰)이 받아 쿠키가 없으므로 10분짜리 열쇠 주소로
        match = self.INTERIOR_DL_RE.fullmatch(pure_path)
        if match:
            made = interior.export_file(match.group(1))
            if not made or (match.group(2) == 'png') != (made[1] == 'png'):
                self._send_body(410, '받기 주소가 지났어요. 인테리어 화면에서 다시 저장해 주세요.'.encode('utf-8'), 'text/plain; charset=utf-8')
                return
            ascii_name = re.sub(r'[^A-Za-z0-9._-]', '_', made[2])   # 앱 다운로드는 filename=을 읽음 (사진 받기와 같게)
            self._send_body(200, made[0], 'image/' + made[1], {'Content-Disposition': f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(made[2])}"})
            return
        # 노래 녹음 내려받기: 앱 안에서 누르면 바깥 브라우저가 받아 쿠키가 없으므로 10분짜리 열쇠 주소로
        match = self.KARAOKE_DL_RE.fullmatch(pure_path)
        if match:
            self._send_karaoke_download(match.group(1))
            return
        user = self._ledger_user()
        if not user:
            return
        if pure_path == '/api/ledger/me':
            self._send_data(200, {'user': user})
        elif pure_path == '/api/ledger/state':
            self._send_data(200, {'user': user, **ledger.state(query.get('month', [''])[0], query.get('from', [''])[0], query.get('to', [''])[0],
                                                               query.get('split', [''])[0] == '1')})
        elif pure_path == '/api/ledger/inbox':
            self._send_data(200, {'items': ledger.inbox(user), 'rules': ledger.rules(), 'names': ledger.merchant_names(), 'discarded': ledger.discarded(user), 'hook': ledger.hook_info(user),
                                  'parse_rules': ledger.parse_rules(), 'unread': ledger.unread(user), 'parse_settings': ledger.parse_settings(),
                                  'send': ledger.send_rules(user),
                                  'hook_base': self._site_base() + self.LEDGER_HOOK_PREFIX, 'app': ledger_app.info()})
        elif pure_path == '/api/ledger/app':
            # 앱이 연결 주소 없이 가계부 로그인만으로 새 버전을 확인할 때
            app = ledger_app.info()
            self._send_data(200, {'app': {k: app[k] for k in ('versionCode', 'versionName', 'size', 'sha256')} if app else None})
        elif pure_path == '/api/ledger/app.apk':
            app = ledger_app.info()
            if not app:
                self._send_json(404, False, '❌ 올라간 앱이 없습니다.')
                return
            self._stream_file(ledger_app.APK_FILE, 'application/vnd.android.package-archive', download=True,
                              filename=ledger_app.download_name(app))
        elif pure_path == '/api/ledger/year':
            self._send_data(200, ledger.year_totals(query.get('year', [''])[0], query.get('split', [''])[0] == '1'))
        elif pure_path == '/api/ledger/search':
            # 모든 달에서 찾기 (메모·분류 이름·금액)
            self._send_data(200, ledger.search(query.get('q', [''])[0]))
        elif pure_path == '/api/ledger/admin' and user['admin']:
            self._send_data(200, ledger.people())
        elif pure_path == '/api/ledger/history':
            # 고치기 창의 수정 이력과 원래 알림 (대기함에서 확정한 기록, 고칠 수 있는 사람만)
            entry = query.get('entry', [''])[0]
            self._send_data(200, {'history': ledger.history(int(entry)) if entry.isdigit() else [],
                                  'notices': ledger.entry_notices(user, int(entry)) if entry.isdigit() else []})
        elif self.LEDGER_PHOTO_RE.fullmatch(pure_path):
            self._send_ledger_photo(self.LEDGER_PHOTO_RE.fullmatch(pure_path), query)
        elif pure_path == '/api/ledger/home':
            # 앱 홈 탭: 근무표 요약(사람마다 오늘·내일, 고른 사람의 이번 주)과 가계부 이번 달 요약
            # 받지 못한 기능의 부분은 None (앱 화면은 그 칸을 숨김)
            person = query.get('person', [''])[0]
            has = lambda f: user['admin'] or f in user['features']
            self._send_data(200, {'user': user, 'duty': duty.summary(int(person) if person.isdigit() else None) if has('duty') else None,
                                  'ledger': self._ledger_summary(user) if has('ledger') else None,
                                  'memo': memo.home(user) if has('memo') else None,
                                  'cards': cards.home(user) if has('card') else None,
                                  # 설정 › 알림에서 켜고 끄는 것 중 서버에 저장하는 것 (나머지는 휴대폰 앱이 앎, settings.js)
                                  'alerts': {'card': cards.settings(user) if has('card') else None,
                                             'stocks': stock_alerts.switch(user) if has('stocks') else None},
                                  'app': ledger_app.info()})
        elif pure_path == '/api/ledger/cards':
            # 카드 탭: 내 카드의 그 달 실적·결제 (month=YYYY-MM, 없으면 이번 달)
            try:
                # card_bills: 통장 목록과 카드마다 다음 결제분 (맨 위 '다음에 빠질 카드값' 상자)
                self._send_data(200, {'user': user, **cards.state(user, query.get('month', [''])[0] or None), 'bills': card_bills.state(user)})
            except cards.CardError as e:
                self._send_json(400, False, f'❌ {e}')
        elif pure_path == '/api/ledger/interior':
            # 3D 인테리어: 도면 목록, id가 있으면 그 도면 (방·가구 JSON)
            plan_id = query.get('id', [''])[0]
            try:
                self._send_data(200, {'user': user, 'plans': interior.plans(), 'avatar': interior_live.get_look(user),
                                      **({'plan': interior.get(int(plan_id))} if plan_id.isdigit() else {})})
            except interior.InteriorError as e:
                self._send_json(404, False, f'❌ {e}')
        elif pure_path == '/api/ledger/interior/live':
            self._interior_live(user, query)
        elif pure_path == '/api/ledger/memo':
            # 메모 탭: 지금 메모(또는 view=past 지난 메모)·사람들
            self._send_data(200, {'user': user, **memo.state(user, query.get('view', [''])[0] == 'past')})
        elif self.MEMO_PHOTO_RE.fullmatch(pure_path):
            self._send_memo_photo(user, self.MEMO_PHOTO_RE.fullmatch(pure_path), query)
        elif pure_path.startswith('/api/ledger/stocks'):
            self._handle_stocks_get(user, pure_path, query)
        elif pure_path == '/api/ledger/karaoke' or pure_path.startswith('/api/ledger/karaoke/'):
            self._handle_karaoke_get(user, pure_path, query)
        elif pure_path == '/api/ledger/duty':
            # 근무표: 그 달(month)·고른 사람(person)의 근무와 사람들·근무 종류
            person = query.get('person', [''])[0]
            self._send_data(200, {'user': user, **duty.state(query.get('month', [''])[0], int(person) if person.isdigit() else None)})
        else:
            self._send_json(404, False, '❌ 없는 요청입니다.')

    # 가계부 사진: /api/ledger/photo/{id}.jpg (보기용)·{id}_t.jpg (썸네일)·{id}_o.jpg (원본, 없으면 보기용. ?dl=1이면 원래 이름으로 받기).
    # 지운 사진이 사본으로 남지 않게 늘 확인(ETag)
    LEDGER_PHOTO_RE = re.compile(r'/api/ledger/photo/(\d{1,12})(_t|_o)?\.jpg')
    # 메모 사진: /api/ledger/memo-photo/{id}.jpg·{id}_t.jpg·{id}_o.jpg (그 메모를 볼 수 있는 사람만)
    MEMO_PHOTO_RE = re.compile(r'/api/ledger/memo-photo/(\d{1,12})(_t|_o)?\.jpg')

    def _send_memo_photo(self, user, match, query):
        photo_id, kind = int(match.group(1)), match.group(2)
        if not memo.photo_visible(user, photo_id):
            self._send_json(404, False, '❌ 없는 사진입니다.')
            return
        self._send_photo(memo.photo_path, memo.photo_original, photo_id, kind, f'm{photo_id}', query)

    def _send_ledger_photo(self, match, query):
        photo_id, kind = int(match.group(1)), match.group(2)
        if not ledger.photo_exists(photo_id):
            self._send_json(404, False, '❌ 없는 사진입니다.')
            return
        self._send_photo(ledger.photo_path, ledger.photo_original, photo_id, kind, f'p{photo_id}', query)

    def _send_photo(self, path_of, original_of, photo_id, kind, tag, query):
        """kind: None 보기용·'_t' 썸네일·'_o' 원본 (원본이 없는 예전 사진은 보기용, 받기면 원래 이름으로)"""
        if kind == '_o':
            found = original_of(photo_id)
            path, ctype, name = found if found else ('', '', '')
            tag += 'o'
        else:
            path, ctype, name = path_of(photo_id, kind == '_t'), 'image/jpeg', ''
            tag += 't' if kind else ''
        if not path or not os.path.isfile(path):
            self._send_json(404, False, '❌ 없는 사진입니다.')
            return
        disposition = None
        if name and query.get('dl', [''])[0] == '1':
            ascii_name = re.sub(r'[^A-Za-z0-9._-]', '_', name)
            disposition = f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(name)}"
        self._send_photo_file(path, tag, ctype, disposition)

    def _send_photo_file(self, path, tag, ctype='image/jpeg', disposition=None):
        # 휴대폰이 사본을 두되 쓸 때마다 확인 (지운 사진이 사본으로 남아 보이지 않게). 그대로면 304로 다시 받지 않음
        st = os.stat(path)
        etag = f'"{tag}-{st.st_size}-{int(st.st_mtime)}"'
        if not disposition and (self.headers.get('If-None-Match') or '').strip() == etag:
            self.send_response(304)
            self.send_header('ETag', etag)
            self.send_header('Cache-Control', 'private, no-cache')
            self.end_headers()
            return
        self.send_response(200)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(st.st_size))
        self.send_header('ETag', etag)
        self.send_header('Cache-Control', 'private, no-cache')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        if disposition:
            self.send_header('Content-Disposition', disposition)
        self.end_headers()
        with open(path, 'rb') as f:
            while True:
                chunk = f.read(self.STREAM_CHUNK)
                if not chunk:
                    break
                self.wfile.write(chunk)

    @staticmethod
    def _ledger_summary(user):
        """이번 달 지출·수입 합계, 내 확인 대기함 건수, 최근 기록 3건 (달과 상관없이, 쓴 사람·분류 이름·색과 함께)"""
        st = ledger.state('')
        cats = {c['id']: c for c in st['categories']}
        total = {'expense': 0, 'income': 0}
        for e in st['entries']:
            kind = cats.get(e['category_id'], {}).get('kind', 'expense')
            total[kind] = total.get(kind, 0) + e['amount']
        recent = [{**r, 'memo': r['memo'] or r['category'], 'color': r['color'] or '#888780'} for r in ledger.recent(3)]
        return {'month': st['month'], 'expense': total['expense'], 'income': total['income'],
                'inbox': len(ledger.inbox(user)), 'recent': recent}

    def _handle_ledger_session(self):
        """{action: login|signup|logout, name, password}"""
        action = self._body.get('action')
        ip = client_ip(self.client_address[0], self.headers)
        if action == 'logout':
            for value in {self._ledger_token(), self._board_cookie_value()}:
                if value:
                    accounts.logout(value)
            body = json.dumps({'success': True}).encode('utf-8')
            self._send_body(200, body, 'application/json; charset=utf-8', {'Set-Cookie': self._session_cookies('', 0)[::-1]})
            return
        if action not in ('login', 'signup'):
            self._send_json(400, False, '❌ 잘못된 요청입니다.')
            return
        if _is_locked_out(ip):
            self._send_json(429, False, '❌ 로그인 실패가 반복되어 잠시 막혔어요. 10분 뒤에 다시 해 주세요.')
            return
        # 로그인은 아이디 (login_id, 예전 화면·앱은 name으로 보냄: 예전 가계부 계정은 이름이 곧 아이디)
        b = self._body
        name, password = b.get('login_id') or b.get('name'), b.get('password')
        if action == 'signup':
            if b.get('login_id'):
                self._account_signup(b.get('login_id'), b.get('name'), password, b.get('note', ''), '/ledger/')
                return
            # 예전 화면·앱: 이름만 보내면 이름이 곧 아이디 (ledger.signup)
            name = b.get('name')
            if isinstance(name, str) and ' '.join(name.split()) == ledger.LEDGER_ADMIN_NAME:
                self._send_json(400, False, '❌ 이미 있는 이름이에요. 다른 이름을 써 주세요.')
                return
            try:
                ledger.signup(name, password)
            except ledger.LedgerError as e:
                self._send_json(400, False, f'❌ {e}')
                return
            log_msg(f"[가계부] 가입 요청: {' '.join(str(name).split())}")
            signup_push.asked(' '.join(str(name).split()))
            self._send_json(200, True, '가입 요청을 보냈어요. 관리자가 허락하면 로그인할 수 있어요.')
            return
        try:
            token, user = ledger.login(name, password)
        except ledger.LedgerError as e:
            if str(e) == 'pending':
                self._send_json(403, False, '❌ 아직 관리자가 허락하지 않았어요.')
                return
            _record_auth_failure(ip)
            log_msg(f"[API] 가계부 로그인 실패: {ip}", "WARN")
            self._send_json(401, False, '❌ 아이디 또는 비밀번호가 맞지 않아요.')
            return
        _clear_auth_failures(ip)
        body = json.dumps({'success': True, 'user': user}, ensure_ascii=False).encode('utf-8')
        # 가계부 쿠키를 먼저 (예전 앱·화면은 첫 Set-Cookie만 읽음)
        self._send_body(200, body, 'application/json; charset=utf-8', {'Set-Cookie': self._session_cookies(token, self.LEDGER_COOKIE_AGE)[::-1]})

    def _handle_ledger_entry(self):
        """{action: add|edit|delete|use_notice, id, amount, used_on, category_id, memo, repeat_day, repeat_at, repeat_skip, apply_future,
        installments, notice}.
        installments: 할부 개월 (1 = 일시불, 고칠 때 빼면 그대로)
        repeat_day(1~31): 이 기록으로 매달 반복 결제 만들기 (repeat_at 'HH:MM' 넣을 시각, repeat_skip 쉬는 날이면 다음 평일에), with_recurring: 지울 때 이어진 반복 결제도, apply_future: 반복이 넣은 기록을 고칠 때 반복도 같이"""
        user = self._ledger_user()
        if not user:
            return
        b, action = self._body, self._body.get('action')
        if action == 'add':
            self._ledger_reply(lambda: {'id': ledger.add_entry(user, b.get('amount'), b.get('used_on'), b.get('category_id'), b.get('memo'),
                                                               b.get('repeat_day'), b.get('installments'), b.get('repeat_at'),
                                                               b.get('repeat_skip'))})
        elif action == 'edit' and type(b.get('id')) is int:
            self._ledger_reply(lambda: ledger.edit_entry(user, b['id'], b.get('amount'), b.get('used_on'), b.get('category_id'), b.get('memo'),
                                                         b.get('repeat_day'), b.get('apply_future') is True, b.get('installments'),
                                                         b.get('repeat_at'), b.get('repeat_skip')))
        elif action == 'delete' and type(b.get('id')) is int:
            self._ledger_reply(lambda: ledger.delete_entry(user, b['id'], b.get('with_recurring') is True))
        elif action == 'use_notice' and type(b.get('id')) is int and type(b.get('notice')) is int:
            # 고치기 창의 원래 알림에서 '이 내용으로' (기록 메모·날짜와 카드 탭 결제를 그 알림 내용으로)
            self._ledger_reply(lambda: ledger.use_entry_notice(user, b['id'], b['notice']))
        else:
            self._send_json(400, False, '❌ 잘못된 요청입니다.')

    def _handle_ledger_recurring(self):
        """매달 반복 결제 {action: edit|pause|resume|delete, id, amount, day, at, skip_off, category_id, memo}. 답은 바뀐 반복 목록"""
        user = self._ledger_user()
        if not user:
            return
        b, action, rec = self._body, self._body.get('action'), self._body.get('id')
        if type(rec) is not int:
            self._send_json(400, False, '❌ 잘못된 요청입니다.')
            return
        def run(fn):
            def go():
                fn()
                return {'recurring': ledger.recurring_list()}
            self._ledger_reply(go)
        if action == 'edit':
            run(lambda: ledger.edit_recurring(user, rec, b.get('amount'), b.get('day'), b.get('category_id'), b.get('memo'),
                                              b.get('at'), b.get('skip_off')))
        elif action in ('pause', 'resume'):
            run(lambda: ledger.pause_recurring(user, rec, action == 'pause'))
        elif action == 'delete':
            run(lambda: ledger.delete_recurring(user, rec))
        else:
            self._send_json(400, False, '❌ 잘못된 요청입니다.')

    def _handle_ledger_photo(self):
        """{action: delete, id} 기록에 붙인 사진 빼기 (붙이기는 /api/ledger/photo-upload)"""
        user = self._ledger_user()
        if not user:
            return
        b = self._body
        if b.get('action') == 'delete' and type(b.get('id')) is int:
            self._ledger_reply(lambda: ledger.photo_delete(user, b['id']))
        else:
            self._send_json(400, False, '❌ 잘못된 요청입니다.')

    def _read_photo_upload(self, view_max, thumb_max):
        """사진 올리기 본문 읽기 → (썸네일, 보기용, 원본 또는 None, 원본 이름, 원본 형식). 잘못되면 답을 보내고 None.
        본문 = 썸네일 JPEG + 보기용 JPEG (+ 원본 파일 그대로). X-Thumb-Size·X-View-Size: 앞의 두 조각 바이트 수,
        X-Orig-Name(encodeURIComponent)·X-Orig-Type: 원본의 이름·형식. X-View-Size가 없으면 원본 없이 두 조각 (예전 화면)"""
        length = int(self.headers.get('Content-Length') or 0)
        thumb_size = int(self.headers.get('X-Thumb-Size') or 0)
        view_size = int(self.headers.get('X-View-Size') or 0) or length - thumb_size
        if not 0 < thumb_size < length or not 0 < view_size <= length - thumb_size:
            self._send_json(400, False, '❌ 잘못된 요청입니다.')
            return None
        if thumb_size > thumb_max or view_size > view_max or length - thumb_size - view_size > photo_store.ORIG_BYTES:
            self._send_json(413, False, '❌ 사진이 너무 큽니다.')
            return None
        chunks, left = [], length
        while left > 0:
            chunk = self.rfile.read(min(self.STREAM_CHUNK, left))
            if not chunk:
                break
            chunks.append(chunk)
            left -= len(chunk)
        if left:
            self._send_json(400, False, '❌ 사진을 끝까지 받지 못했습니다.')
            return None
        data = b''.join(chunks)
        original = data[thumb_size + view_size:] or None
        return (data[:thumb_size], data[thumb_size:thumb_size + view_size], original,
                unquote(self.headers.get('X-Orig-Name') or ''), self.headers.get('X-Orig-Type') or '')

    def _handle_ledger_photo_upload(self):
        """?entry=기록 id, 본문은 _read_photo_upload. 쓴 사람·관리자만"""
        user = self._ledger_user()
        if not user:
            return
        entry = parse_qs(urlparse(self.path).query).get('entry', [''])[0]
        if not entry.isdigit():
            self._send_json(400, False, '❌ 잘못된 요청입니다.')
            return
        got = self._read_photo_upload(ledger.PHOTO_BYTES, ledger.THUMB_BYTES)
        if got:
            thumb, view, original, name, mime = got
            self._ledger_reply(lambda: {'id': ledger.photo_add(user, int(entry), view, thumb, original, name, mime)})

    def _handle_ledger_category(self):
        """{action: add|edit|delete|reorder(ids: 보일 순서), id, name, color, icon(이모지, edit에서 없으면 그대로), kind(add: expense·income)} (분류는 로그인한 사람 누구나)"""
        if not self._ledger_user():
            return
        b, action = self._body, self._body.get('action')
        if action == 'add':
            self._ledger_reply(lambda: {'id': ledger.add_category(b.get('name'), b.get('color'), b.get('kind') or 'expense', b.get('icon') or '')})
        elif action == 'edit' and type(b.get('id')) is int:
            self._ledger_reply(lambda: ledger.edit_category(b['id'], b.get('name'), b.get('color'), b.get('icon')))
        elif action == 'delete' and type(b.get('id')) is int:
            self._ledger_reply(lambda: ledger.delete_category(b['id']))
        elif action == 'reorder':
            self._ledger_reply(lambda: ledger.reorder_categories(b.get('ids')))
        else:
            self._send_json(400, False, '❌ 잘못된 요청입니다.')

    # ---------- 자동 기록 (휴대폰 결제 알림) ----------
    LEDGER_HOOK_PREFIX = '/api/ledger/hook/'
    LEDGER_HOOK_MAX_BYTES = 4096

    def _handle_ledger_hook(self, key):
        """연결 주소로 온 알림 글 (쿠키 없이 주소의 키로 사람을 알아봄). 본문: 글 그대로, {"text": 글} JSON, text=글 폼 모두 받음"""
        ip = client_ip(self.client_address[0], self.headers)
        if _is_locked_out(ip):
            self._send_json(429, False, '❌ 잠시 뒤에 다시 보내 주세요.')
            return
        length = int(self.headers.get('Content-Length') or 0)
        if length > self.LEDGER_HOOK_MAX_BYTES:
            self._send_json(413, False, '❌ 알림 글이 너무 깁니다.')
            return
        raw = self.rfile.read(length).decode('utf-8', 'replace') if length > 0 else ''
        text, app = raw, ''
        try:
            body = json.loads(raw) if raw.lstrip().startswith('{') else None
            if isinstance(body, dict):
                text = str(body.get('text') or body.get('message') or '')
                app = str(body.get('app') or '')   # 알림을 보낸 앱 이름 (YeYe홈 앱 1.52부터)
        except ValueError:
            pass
        if text.startswith('text=') and 'application/x-www-form-urlencoded' in (self.headers.get('Content-Type') or ''):
            text = parse_qs(text).get('text', [''])[0]
        found = ledger.receive_hook_detail(key.strip('/'), text, app)
        if found is None:
            _record_auth_failure(ip)
            log_msg(f"[가계부] 모르는 연결 키로 알림: {ip}", "WARN")
            self._send_json(404, False, '❌ 연결 키가 맞지 않습니다.')
            return
        result, item = found
        log_msg(f"[가계부] 결제 알림 받음: {result}", "DEBUG")
        # 넣은 내용(금액·가게 등)은 앱이 '금액 인식 알림'을 띄울 때 씀 (예전 앱은 무시)
        self._send_data(200, {'success': True, 'result': result, **({'item': item} if item else {})})

    def _handle_ledger_hook_get(self, rest):
        """YeYe홈 앱이 연결 주소로 새 버전을 확인·받음 (쿠키 없이 주소의 키로):
        <키>/app → 올라간 앱 정보 {app: {versionCode, versionName, size, sha256} 또는 null}, <키>/app.apk → 파일"""
        ip = client_ip(self.client_address[0], self.headers)
        key, _, what = rest.partition('/')
        if what not in ('app', 'app.apk'):
            self.send_response(404)
            self.end_headers()
            return
        if _is_locked_out(ip):
            self._send_json(429, False, '❌ 잠시 뒤에 다시 시도해 주세요.')
            return
        if not ledger.hook_key_valid(key):
            _record_auth_failure(ip)
            self._send_json(404, False, '❌ 연결 키가 맞지 않습니다.')
            return
        app = ledger_app.info()
        if what == 'app':
            self._send_data(200, {'app': {k: app[k] for k in ('versionCode', 'versionName', 'size', 'sha256')} if app else None})
        elif not app:
            self._send_json(404, False, '❌ 올라간 앱이 없습니다.')
        else:
            self._stream_file(ledger_app.APK_FILE, 'application/vnd.android.package-archive', download=True,
                              filename=ledger_app.download_name(app))

    def _handle_ledger_app_upload(self):
        """관리자가 YeYe홈 앱(APK) 파일을 올림. 본문은 파일 그대로 (application/octet-stream)"""
        user = self._ledger_user()
        if not user:
            return
        if not user['admin']:
            self._send_json(403, False, '❌ 관리자만 올릴 수 있습니다.')
            return
        length = int(self.headers.get('Content-Length') or 0)
        if length <= 0 or length > ledger_app.MAX_BYTES:
            self._send_json(413, False, f'❌ 파일은 {ledger_app.MAX_BYTES // 1024 // 1024}MB까지 올릴 수 있습니다.')
            return
        chunks, left = [], length
        while left > 0:
            chunk = self.rfile.read(min(self.STREAM_CHUNK, left))
            if not chunk:
                break
            chunks.append(chunk)
            left -= len(chunk)
        if left:
            self._send_json(400, False, '❌ 파일을 끝까지 받지 못했습니다.')
            return
        try:
            app = ledger_app.save(b''.join(chunks), user['name'])
        except ledger_app.AppFileError as e:
            self._send_json(400, False, f'❌ {e}')
            return
        log_msg(f"[가계부] 앱 파일 올림: {app['versionName']}({app['versionCode']}) {app['size']}바이트 by {user['name']}")
        self._send_data(200, {'success': True, 'app': app})

    def _handle_ledger_inbox(self):
        """{action: update|confirm|confirm_all|discard|restore|test|split|merge|use|send, id, category_id, amount, merchant, used_on, view}.
        send {id, to: 받을 사람 id}는 그 사람 대기함으로 보내고 내 것은 버린 알림으로 (답에 sent_to: 받은 사람 이름).
        restore는 버린 알림을 되살림. 같은 결제로 묶인 알림: split {id: 묶인 알림}은 따로 나누기, merge {id, into, base}는 다시 묶기,
        use {id: 결제, notice: 받은 알림}은 '이 내용으로'.
        답은 대기함·규칙, 버린 알림은 버리기·되살리기 때만 (버튼마다 답을 작게). 확정은 view({month} 또는 {from, to})를 주면
        그 화면의 기록(state)도 함께 (확정 뒤 가계부 화면을 따로 다시 받지 않게)"""
        user = self._ledger_user()
        if not user:
            return
        b, action, item = self._body, self._body.get('action'), self._body.get('id')
        view = b.get('view') if isinstance(b.get('view'), dict) else None
        def done(extra=None):
            out = {**(extra or {}), 'items': ledger.inbox(user), 'rules': ledger.rules(), 'names': ledger.merchant_names()}
            if action in ('discard', 'restore', 'send'):
                out['discarded'] = ledger.discarded(user)
            if view is not None and action in ('confirm', 'confirm_all'):
                out['state'] = {'user': user, **ledger.state(str(view.get('month') or ''), str(view.get('from') or ''), str(view.get('to') or ''),
                                                             view.get('split') is True)}
            return out
        if action == 'confirm_all':
            self._ledger_reply(lambda: done({'confirmed': ledger.confirm_all(user)}))
        elif action == 'test':
            self._ledger_reply(lambda: (ledger.send_test_notice(user), done())[1])
        elif action == 'restore' and type(item) is int:
            self._ledger_reply(lambda: (ledger.restore_item(user, item), done())[1])
        elif action == 'split' and type(item) is int:
            self._ledger_reply(lambda: (ledger.split_notice(user, item), done())[1])
        elif action == 'merge' and type(item) is int and type(b.get('into')) is int:
            self._ledger_reply(lambda: (ledger.merge_notice(user, item, b['into'], bool(b.get('base'))), done())[1])
        elif action == 'use' and type(item) is int and type(b.get('notice')) is int:
            self._ledger_reply(lambda: (ledger.use_notice(user, item, b['notice']), done())[1])
        elif action in ('update', 'confirm', 'discard', 'send') and type(item) is int:
            def run():
                if action == 'update' or any(k in b for k in ('category_id', 'amount', 'merchant', 'used_on')):
                    ledger.update_item(user, item, b.get('category_id'), b.get('amount'), b.get('merchant'), b.get('used_on'))
                if action == 'confirm':
                    ledger.confirm_item(user, item)
                elif action == 'discard':
                    ledger.discard_item(user, item)
                elif action == 'send':
                    return done({'sent_to': ledger.send_item(user, item, b.get('to'))})
                return done()
            self._ledger_reply(run)
        else:
            self._send_json(400, False, '❌ 잘못된 요청입니다.')

    def _handle_ledger_rule(self):
        """가게 이름 규칙 {action: add|delete, pattern, category_id, id}, 기억한 가게 이름 지우기 {action: name_delete, key, name},
        상대방에게 보내기 규칙 {action: send_save|send_delete|send_taken_seen} (내 것만, 답에 send),
        가게 이름 자동 추천 끄기·켜기 {action: name_off, key 또는 id, off} (로그인한 사람 누구나)"""
        user = self._ledger_user()
        if not user:
            return
        b, action = self._body, self._body.get('action')
        if action == 'add':
            self._ledger_reply(lambda: (ledger.add_rule(b.get('pattern'), b.get('category_id')), {'items': ledger.inbox(user), 'rules': ledger.rules()})[1])
        elif action == 'delete' and type(b.get('id')) is int:
            self._ledger_reply(lambda: (ledger.delete_rule(b['id']), {'rules': ledger.rules()})[1])
        elif action == 'name_delete' and isinstance(b.get('key'), str) and (b.get('name') is None or isinstance(b.get('name'), str)):
            # 설정 > 가게 이름: 기억한 이름 하나(name) 또는 그 가게 통째로 지우기
            self._ledger_reply(lambda: (ledger.delete_merchant_name(b['key'], b.get('name')), {'items': ledger.inbox(user), 'names': ledger.merchant_names()})[1])
        elif action == 'name_off' and type(b.get('off')) is bool and (isinstance(b.get('key'), str) or type(b.get('id')) is int):
            # 가게 이름 자동 추천 끄기·켜기: 설정 > 가게 이름의 스위치 {key, off} 또는 대기함 결제의 '이 가게 자동 추천 끄기' {id, off}
            self._ledger_reply(lambda: {'key': ledger.set_name_off(user, b['off'], key=b.get('key') if b.get('id') is None else None,
                                                                   item_id=b.get('id')),
                                        'items': ledger.inbox(user), 'names': ledger.merchant_names()})
        elif action in ('parse_test', 'parse_save'):
            # 설정 > 알림 읽는 법: 형식 시험해 보기·저장 {template, card, skip, sample, name, id(고칠 때), reapply}
            rid = b.get('id') if type(b.get('id')) is int else None
            fields = {k: b.get(k) for k in ('template', 'card', 'sample')}
            if not all(v is None or isinstance(v, str) for v in fields.values()) or not (b.get('name') is None or isinstance(b.get('name'), str)):
                self._send_json(400, False, '❌ 잘못된 요청입니다.')
            elif action == 'parse_test':
                self._ledger_reply(lambda: {'test': ledger.test_parse_rule(user, fields['template'], fields['card'], bool(b.get('skip')),
                                                                           fields['sample'] or '', rid)})
            else:
                self._ledger_reply(lambda: {**ledger.save_parse_rule(user, rid, b.get('name'), fields['template'], fields['card'],
                                                                     bool(b.get('skip')), fields['sample'] or '', b.get('reapply') is not False),
                                            **self._parse_rules_reply(user)})
        elif action == 'parse_toggle' and type(b.get('id')) is int:
            self._ledger_reply(lambda: (ledger.toggle_parse_rule(b['id'], bool(b.get('enabled'))), self._parse_rules_reply(user))[1])
        elif action == 'parse_delete' and type(b.get('id')) is int:
            self._ledger_reply(lambda: (ledger.delete_parse_rule(b['id']), self._parse_rules_reply(user))[1])
        elif action in ('setting_test', 'setting_save') and isinstance(b.get('key'), str):
            # 설정 > 기본 읽기: 낱말 목록·특수 읽기·최대 길이 하나를 시험해 보기·저장 {key, value}
            if action == 'setting_test':
                self._ledger_reply(lambda: {'test': ledger.test_parse_setting(user, b['key'], b.get('value'))})
            else:
                self._ledger_reply(lambda: (ledger.save_parse_setting(b['key'], b.get('value')), self._parse_rules_reply(user))[1])
        elif action == 'setting_reset' and (b.get('key') is None or isinstance(b.get('key'), str)):
            self._ledger_reply(lambda: (ledger.reset_parse_settings(b.get('key')), self._parse_rules_reply(user))[1])
        elif action == 'unread_delete' and type(b.get('id')) is int:
            self._ledger_reply(lambda: (ledger.delete_unread(user, b['id']), self._parse_rules_reply(user))[1])
        elif action == 'send_save' and (b.get('id') is None or type(b.get('id')) is int) and isinstance(b.get('sample', ''), str):
            # 설정 > 상대방에게 보내기: 규칙 넣기·고치기 {id(고칠 때), words: [낱말], mode: mine|forward|share, to: 받을 사람 id, sample}
            self._ledger_reply(lambda: {'saved': ledger.save_send_rule(user, b.get('id'), b.get('words'), b.get('mode'), b.get('to'),
                                                                       b.get('sample') or ''), 'send': ledger.send_rules(user)})
        elif action == 'send_delete' and type(b.get('id')) is int:
            self._ledger_reply(lambda: (ledger.delete_send_rule(user, b['id']), {'send': ledger.send_rules(user)})[1])
        elif action == 'send_taken_seen':
            self._ledger_reply(lambda: (ledger.seen_taken(user), {'send': ledger.send_rules(user)})[1])
        else:
            self._send_json(400, False, '❌ 잘못된 요청입니다.')

    @staticmethod
    def _parse_rules_reply(user):
        return {'items': ledger.inbox(user), 'parse_rules': ledger.parse_rules(), 'unread': ledger.unread(user),
                'parse_settings': ledger.parse_settings()}

    def _handle_ledger_export(self):
        """엑셀 받기 주소 만들기 {from, to, who(0이면 모두), type(all·expense·income)} → {url} (EXPORT_TTL 동안)"""
        user = self._ledger_user()
        if not user:
            return
        b = self._body
        self._ledger_reply(lambda: {'url': f"/api/ledger/export/{ledger.create_export(b.get('from'), b.get('to'), b.get('who'), b.get('type'))}.xlsx"})

    def _handle_ledger_hook_key(self):
        """내 연결 키 새로 만들기 (예전 키는 더 못 씀). 키가 든 주소는 이 답에서만 한 번 보여 줌"""
        user = self._ledger_user()
        if not user:
            return
        if self._body.get('action') != 'create':
            self._send_json(400, False, '❌ 잘못된 요청입니다.')
            return
        key = ledger.create_hook_key(user)
        log_msg(f"[가계부] 연결 키 새로 만듦: {user['name']}")
        self._send_data(200, {'success': True, 'url': self._site_base() + self.LEDGER_HOOK_PREFIX + key, 'hook': ledger.hook_info(user)})

    def _stocks_reply(self, fn):
        """stocks 함수를 부르고, 거절 이유(StockError)는 400, 토스 오류는 502로 (화면에 보일 말과 함께)"""
        try:
            result = fn()
        except (stocks.StockError, stock_market.MarketError) as e:
            self._send_json(400, False, f'❌ {e}')
            return
        except (stocks.TossError, requests.RequestException) as e:
            log_msg(f"[주식] 토스증권 요청 실패: {short_err(e)}", "WARN")
            self._send_json(502, False, f'❌ {stocks.explain(e)}')
            return
        self._send_data(200, {'success': True, **(result or {})})

    def _handle_stocks_get(self, user, pure_path, query):
        """주식 ('주식' 기능, 회원마다 자기 것): /api/ledger/stocks (전체) · /summary (YeYe홈 카드) · /history (자산 추이) · /detail?key= · /candles?symbol=&range= · /search?q="""
        q = lambda k: query.get(k, [''])[0]
        if query.get('refresh', [''])[0] == '1':
            stocks.clear_cache()
            stock_market.clear_cache()
        if pure_path == '/api/ledger/stocks/markets':
            self._stocks_reply(stock_market.markets)
        elif pure_path == '/api/ledger/stocks/market':
            self._stocks_reply(lambda: stock_market.candles(q('id'), q('range')))
        elif pure_path == '/api/ledger/stocks/watch':
            self._stocks_reply(lambda: stocks.watch_list(user))
        elif pure_path == '/api/ledger/stocks/watch/detail':
            self._stocks_reply(lambda: stocks.watch_detail(q('symbol')))
        elif pure_path == '/api/ledger/stocks/settings':
            self._stocks_reply(lambda: {'alerts': stock_alerts.settings(user), **stock_alerts.channel_info(user),
                                        'configured': stocks.configured()})
        elif pure_path == '/api/ledger/stocks':
            self._stocks_reply(lambda: stocks.state(user))
        elif pure_path == '/api/ledger/stocks/summary':
            self._stocks_reply(lambda: stocks.summary(user))
        elif pure_path == '/api/ledger/stocks/history':
            self._stocks_reply(lambda: stocks.history_view(user=user))
        elif pure_path == '/api/ledger/stocks/detail':
            self._stocks_reply(lambda: stocks.detail(q('key'), user))
        elif pure_path == '/api/ledger/stocks/candles':
            self._stocks_reply(lambda: stocks.candles(q('symbol'), q('range')))
        elif pure_path == '/api/ledger/stocks/search':
            self._stocks_reply(lambda: {'items': stocks.search_with_prices(q('q')) if q('price') == '1' else stocks.search(q('q'))})
        elif pure_path == '/api/ledger/stocks/quote':
            self._stocks_reply(lambda: stocks.quote(q('symbol')))
        else:
            self._send_json(404, False, '❌ 없는 요청입니다.')

    def _handle_stocks(self):
        """주식 직접 입력 ('주식' 기능, 회원마다 자기 것): {action: add {broker, symbol, quantity, avg_price, memo} · update {id, broker, quantity, avg_price, memo}
        · delete {id}}"""
        user = self._ledger_user()
        if not user:
            return
        params = self._body
        fn = {'add': lambda p: stocks.manual_add(p, user), 'update': lambda p: stocks.manual_update(p, user),
              'delete': lambda p: stocks.manual_delete(p, user),
              'watch-add': lambda p: stocks.watch_add(user, p), 'watch-remove': lambda p: stocks.watch_remove(user, p),
              'watch-order': lambda p: stocks.watch_order(user, p),
              'settings': lambda p: {'alerts': stock_alerts.save_settings(p, user)}, 'test-alert': lambda p: stock_alerts.send_test(user),
              }.get(params.get('action'))
        if not fn:
            self._send_json(400, False, '❌ 잘못된 요청입니다.')
            return
        self._stocks_reply(lambda: fn(params))

    def _handle_duty(self):
        """근무표 (duty.py, 멤버 누구나): {action: set, person_id, days: {날짜: 종류 id|null}}
        · person-add|person-rename|person-delete {id, name} · type-add|type-edit|type-delete {id, code, name, start_time, end_time, color}
        · type-save {types: [{id(없으면 더하기), code, name, start_time, end_time, color}]} 한 번에 저장 (틀리면 row로 그 줄)
        · push-token {token, duty, ledger}|push-token-delete {token} 휴대폰 앱의 근무표·가계부 변경 알림 받기"""
        user = self._ledger_user()
        if not user:
            return
        b, action = self._body, self._body.get('action')
        has_id = type(b.get('id')) is int
        type_args = lambda: (b.get('code'), b.get('name'), b.get('start_time'), b.get('end_time'), b.get('color'))
        handlers = {
            'set': (type(b.get('person_id')) is int, lambda: {'changed': duty.set_days(user, b['person_id'], b.get('days'))}),
            'person-add': (True, lambda: {'id': duty.add_person(b.get('name'))}),
            'person-rename': (has_id, lambda: duty.rename_person(b['id'], b.get('name'))),
            'person-delete': (has_id, lambda: duty.delete_person(b['id'])),
            'type-add': (True, lambda: {'id': duty.add_type(*type_args())}),
            'type-edit': (has_id, lambda: duty.edit_type(b['id'], *type_args())),
            'type-delete': (has_id, lambda: duty.delete_type(b['id'])),
            'type-save': (True, lambda: duty.save_types(b.get('types'))),
            # 휴대폰 앱(YeYe홈): 근무표 변경 알림을 받을 FCM 토큰 등록·지움 (duty_push.py)
            # duty·ledger(앱 1.14부터): 근무표·가계부 변경 알림을 받을지. 없으면(예전 앱) 근무표만
            # memo(앱 1.37부터): 메모 알림을 받을지. 없으면(예전 앱) 시스템 알림으로 받음
            # bar(앱 1.48부터): 알림바 고정 메모를 새로 읽으라는 데이터 알림을 받을 수 있음
            # signup(앱 1.78부터): 회원가입 알림에 '허락' 단추를 붙여 띄울 수 있음
            'push-token': (isinstance(b.get('token'), str), lambda: {'registered': duty_push.register(
                self._ledger_token(), b['token'], b.get('duty', True) is not False, b.get('ledger') is True,
                (b.get('memo') is True) if 'memo' in b else None, b.get('bar') is True, b.get('signup') is True)}),
            'push-token-delete': (isinstance(b.get('token'), str), lambda: duty_push.unregister(b['token'])),
        }
        ok, fn = handlers.get(action, (False, None))
        if not ok:
            self._send_json(400, False, '❌ 잘못된 요청입니다.')
            return
        try:
            result = fn()
        except duty.DutyError as e:
            self._send_data(400, {'success': False, 'message': f'❌ {e}', **({'row': e.row} if hasattr(e, 'row') else {})})
            return
        self._send_data(200, {'success': True, **(result or {})})

    def _handle_cards(self):
        """카드 실적 (cards.py, 내 카드만): {action: add {카드 설정} · edit {id, 카드 설정} · delete {id} · reorder {ids}
        · assign {pay, card: 카드 id·0 카드 없음·null 알림 이름대로} · exclude {pay, excluded: true·false·null} · exclude_word {id: 카드, word: 알림 글에서 고른 실적에서 뺄 묶음} · settings {line, goal, home, deadline, discount}
        · manual {id, month: 실적 기간의 달 YYYY-MM, amount: 지금까지 쓴 금액 · null 지우고 알림대로 (없으면 그대로),
                  discounts: {혜택 이름: 받은 할인 · null 지우고 알림대로}}
        · 통장별 카드값 (card_bills.py): bank_add {name, color} · bank_edit {id, name, color} · bank_delete {id}
          · bill {id, month: 결제 달 YYYY-MM, amount: 청구 금액 직접 넣기 · null 지우고 알림대로}
          · bill_candidates {id, all} → {bill, items: 고를 지난 알림} · bill_pick {id, kind: unread·pay·bill, ref, amount?} · bill_unpick {id}
          · 청구서 알림 규칙: bill_rule_samples → {items: 본보기로 고를 최근 알림} · bill_rule_test {words, amount_nth, card_id} → {total, hits, samples}
            · bill_rule_save {id?: 고칠 규칙, words, amount_nth, card_id: null 알림 속 카드 이름대로, sample} → {id, moved}
            · bill_rule_delete {id} · bill_builtin {on: 기본 낱말로도 알아보기}}"""
        user = self._ledger_user()
        if not user:
            return
        b, action = self._body, self._body.get('action')
        handlers = {
            'add': lambda: {'id': cards.add_card(user, b)},
            'edit': lambda: cards.edit_card(user, b.get('id'), b),
            'delete': lambda: cards.delete_card(user, b.get('id')),
            'reorder': lambda: cards.reorder(user, b.get('ids')),
            'assign': lambda: cards.assign(user, b.get('pay'), b.get('card')),
            'exclude': lambda: cards.set_excluded(user, b.get('pay'), b.get('excluded')),
            'exclude_word': lambda: cards.add_exclude_word(user, b.get('id'), b.get('word')),
            'settings': lambda: cards.set_settings(user, b),
            'manual': lambda: cards.set_manual(user, b.get('id'), b.get('month'), b['amount'] if 'amount' in b else cards.KEEP, b.get('discounts')),
            'bank_add': lambda: {'id': card_bills.add_bank(user, b)},
            'bank_edit': lambda: card_bills.edit_bank(user, b.get('id'), b),
            'bank_delete': lambda: card_bills.delete_bank(user, b.get('id')),
            'bill': lambda: card_bills.set_bill_manual(user, b.get('id'), b.get('month'), b.get('amount')),
            'bill_candidates': lambda: card_bills.candidates(user, b.get('id'), b.get('all') is True),
            'bill_pick': lambda: card_bills.pick(user, b.get('id'), b.get('kind'), b.get('ref'), b.get('amount')),
            'bill_unpick': lambda: card_bills.unpick(user, b.get('id')),
            'bill_rule_samples': lambda: card_bills.rule_samples(user),
            'bill_rule_test': lambda: card_bills.test_rule(user, b),
            'bill_rule_save': lambda: card_bills.save_rule(user, b.get('id'), b),
            'bill_rule_delete': lambda: card_bills.delete_rule(user, b.get('id')),
            'bill_builtin': lambda: card_bills.set_builtin(user, b.get('on')),
        }
        fn = handlers.get(action)
        if not fn:
            self._send_json(400, False, '❌ 잘못된 요청입니다.')
            return
        try:
            result = fn()
        except cards.CardError as e:
            self._send_json(400, False, f'❌ {e}')
            return
        self._send_data(200, {'success': True, **(result or {})})

    def _handle_interior(self):
        """3D 인테리어 도면 (interior.py): {action: add {name, data} · save {id, data, rev, force} (rev가 다르면 409, force면 덮어씀)
        · copy {id, name} (그 도면을 평면도 그림까지 베낀 새 도면) · rename {id, name} · delete {id} · under {id, img: data URL | null} (평면도 그림)}
        · 함께 보기 (interior_live.py): avatar {look} · move {id, x, z, yaw, a} · chat {id, text}
        · 함께 고치기: edit {id, ops, nextId, cid} (바뀐 것만 합쳐 저장, 모두에게 edit 소식) · hold {id, what, x, z, rot}
        · 걸어 보기 문: door {id, what: o12|p3, open} (메모리에만, 모두에게 door 소식)"""
        user = self._ledger_user()
        if not user:
            return
        b, action = self._body, self._body.get('action')
        pid = b.get('id')
        handlers = {
            'add': lambda: {'plan': interior.add(user, b.get('name'), b.get('data'))},
            'copy': lambda: {'plan': interior.copy(user, pid, b.get('name'))},
            'save': lambda: interior_live.HUB.save(user, pid, b.get('data'), b.get('rev'), b.get('force') is True, b.get('cid')),
            # 함께 고치기: 바뀐 것만 {id, ops, nextId, cid} · 잡고 있는 가구 {id, what, x, z, rot}
            'edit': lambda: interior_live.HUB.edit(user, pid, b),
            'hold': lambda: interior_live.HUB.hold(user, pid, b),
            'door': lambda: interior_live.HUB.door(user, pid, b),
            'rename': lambda: interior.rename(user, pid, b.get('name')),
            'delete': lambda: interior.delete(user, pid),
            'under': lambda: interior.set_under(user, pid, b.get('img')),
            'export': lambda: interior.make_export(user, b.get('img'), b.get('name')),   # 내보낸 그림 → 10분 받기 주소
            # 함께 보기: 내 아바타 꾸밈 {look: {char, hair}} · 움직임 {id, x, z(cm), yaw, a(동작)} · 채팅 {id, text}
            'avatar': lambda: interior_live.HUB.set_look(user, b.get('look')),
            'move': lambda: interior_live.HUB.move(user, pid, b),
            'chat': lambda: interior_live.HUB.chat(user, pid, b.get('text')),
        }
        fn = handlers.get(action)
        if not fn:
            self._send_json(400, False, '❌ 잘못된 요청입니다.')
            return
        try:
            result = fn()
            if action == 'delete':
                interior_live.HUB.close_plan(pid)
        except interior.InteriorConflict as e:
            self._send_json(409, False, f'❌ {e}')
            return
        except interior.InteriorError as e:
            self._send_json(400, False, f'❌ {e}')
            return
        self._send_data(200, {'success': True, **(result or {})})

    def _handle_memo(self):
        """메모 (memo.py): {action: add|edit {kind, title, body, items:[{id?, text}], to:[사람 id], remind_at, repeat, pinned}
        · delete|pin {pinned}|bar {on, scope: all(모두에게)|me(나에게만)} (알림바에 고정)|bar-many {ids} (예전 앱이 이 휴대폰에만 고정했던 것 올리기)|done|undone|read|check {item_id, checked}|snooze {minutes | at('YYYY-MM-DD HH:MM'|'morning')}|unsnooze
        · photo-delete {id: 사진 id} · keep {days} (지난 메모 보관 일수, 0·7·30·90)}. id = 메모 id"""
        user = self._ledger_user()
        if not user:
            return
        b, action = self._body, self._body.get('action')
        mid = b.get('id')
        handlers = {
            'add': lambda: {'id': memo.add(user, b)},
            'edit': lambda: memo.edit(user, mid, b),
            'delete': lambda: memo.delete(user, mid),
            'pin': lambda: memo.set_pinned(user, mid, b.get('pinned') is not False),
            'bar': lambda: memo.set_bar(user, mid, b.get('on') is not False, b.get('scope')),
            'bar-many': lambda: memo.bar_many(user, b.get('ids')),
            'done': lambda: memo.set_done(user, mid, True),
            'undone': lambda: memo.set_done(user, mid, False),
            'read': lambda: memo.mark_read(user, mid),
            'check': lambda: memo.check(user, mid, b.get('item_id'), b.get('checked') is not False),
            'snooze': lambda: memo.snooze(user, mid, b.get('minutes'), b.get('at')),
            'unsnooze': lambda: memo.cancel_snooze(user, mid),
            'photo-delete': lambda: memo.photo_delete(user, mid),
            'keep': lambda: memo.set_keep_days(b.get('days')),
        }
        fn = handlers.get(action)
        if not fn:
            self._send_json(400, False, '❌ 잘못된 요청입니다.')
            return
        try:
            result = fn()
        except memo.MemoError as e:
            self._send_json(400, False, f'❌ {e}')
            return
        self._send_data(200, {'success': True, **(result or {})})

    # ==========================================
    # 노래 녹음 (karaoke.py, 가계부 관리자만)
    # ==========================================
    KARAOKE_AUDIO_RE = re.compile(r'/api/ledger/karaoke/audio/(\d{1,12})')
    KARAOKE_FILE_RE = re.compile(r'/api/ledger/karaoke/file/(\d{1,12})')
    INTERIOR_DL_RE = re.compile(r'/api/ledger/interior-dl/([A-Za-z0-9_-]{16,40})\.(png|jpg)')
    KARAOKE_DL_RE = re.compile(r'/api/ledger/karaoke-dl/([A-Za-z0-9_-]{16,40})')

    def _karaoke_reply(self, fn):
        try:
            result = fn()
        except karaoke.KaraokeError as e:
            self._send_json(400, False, f'❌ {e}')
            return
        self._send_data(200, {'success': True, **(result or {})})

    def _handle_karaoke_get(self, user, pure_path, query):
        """/api/ledger/karaoke (목록) · /session?id= · /search?q= (노래 찾기) · /peaks?id= (파형) · /pitch?id={곡 id} (목소리 음정) · /past?id={곡 id} (같은 노래를 부른 예전 녹음의 음정) · /refs (전에 부른 곡들의 음정, 앱이 녹음하며 제목을 맞힐 때) · /audio/{id} (녹음 파일, 건너뛰기 되게 Range) · /file/{곡 id} (폴더 곡 파일).
        '노래' 기능을 받은 회원마다 자기 녹음만 (남의 것은 없는 것처럼 404)"""
        q = lambda k: query.get(k, [''])[0]
        audio = self.KARAOKE_AUDIO_RE.fullmatch(pure_path)
        song_file = self.KARAOKE_FILE_RE.fullmatch(pure_path)
        try:
            if song_file:
                karaoke.check(user, song_id=int(song_file.group(1)))
            elif audio:
                karaoke.check(user, session_id=int(audio.group(1)))
            elif pure_path in ('/api/ledger/karaoke/session', '/api/ledger/karaoke/peaks') and q('id').isdigit():
                karaoke.check(user, session_id=int(q('id')))
            elif pure_path in ('/api/ledger/karaoke/pitch', '/api/ledger/karaoke/past') and q('id').isdigit():
                karaoke.check(user, song_id=int(q('id')))
        except karaoke.KaraokeError as e:
            self._send_json(404, False, f'❌ {e}')
            return
        if song_file:
            # 폴더 녹음의 곡 파일 (NAS music/녹음)
            found = karaoke.folder_file(int(song_file.group(1)))
            if not found:
                self._send_json(404, False, '❌ 없는 곡 파일입니다.')
                return
            self._stream_file(found[0], karaoke.content_type(found[1]))
        elif audio:
            found = karaoke.audio_file(int(audio.group(1)))
            if not found:
                self._send_json(404, False, '❌ 없는 녹음입니다.')
                return
            self._stream_file(found[0], karaoke.content_type(found[1]))
        elif pure_path == '/api/ledger/karaoke':
            self._karaoke_reply(lambda: karaoke.state(user))
        elif pure_path == '/api/ledger/karaoke/session' and q('id').isdigit():
            self._karaoke_reply(lambda: karaoke.session(int(q('id')), user))
        elif pure_path == '/api/ledger/karaoke/search':
            self._karaoke_reply(lambda: karaoke.search(q('q'), user))
        elif pure_path == '/api/ledger/karaoke/refs':
            body = json.dumps(karaoke_auto.phone_refs(user), separators=(',', ':'), ensure_ascii=False).encode('utf-8')
            self._send_body(200, body, 'application/json; charset=utf-8', cache_control=REVALIDATE, etag=_etag(body))
        elif pure_path == '/api/ledger/karaoke/peaks' and q('id').isdigit():
            body = json.dumps(karaoke.peaks(int(q('id'))), separators=(',', ':')).encode('utf-8')
            self._send_body(200, body, 'application/json; charset=utf-8', cache_control=REVALIDATE, etag=_etag(body))
        elif pure_path in ('/api/ledger/karaoke/pitch', '/api/ledger/karaoke/past') and q('id').isdigit():
            try:
                data = karaoke.pitch(int(q('id'))) if pure_path.endswith('/pitch') else karaoke_past.past(int(q('id')), user)
            except karaoke.KaraokeError as e:
                self._send_json(404, False, f'❌ {e}')
                return
            body = json.dumps(data, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
            self._send_body(200, body, 'application/json; charset=utf-8', cache_control=REVALIDATE, etag=_etag(body))
        else:
            self._send_json(404, False, '❌ 없는 요청입니다.')

    def _handle_karaoke(self):
        user = self._ledger_user()
        if not user:
            return
        self._karaoke_reply(lambda: karaoke.act(user, self._body))

    def _handle_karaoke_upload(self):
        """?client=녹음 이름&offset=이 조각이 들어갈 자리, 본문 = 녹음 파일 조각. 답은 서버가 받은 바이트 수(received).
        자리가 맞지 않으면 409와 받은 수 (휴대폰이 거기서부터 다시)"""
        user = self._ledger_user()
        if not user:
            return
        q = parse_qs(urlparse(self.path).query)
        client, offset = q.get('client', [''])[0], q.get('offset', [''])[0]
        length = int(self.headers.get('Content-Length') or 0)
        if not karaoke.owns_client(user, client):
            self._send_json(400, False, '❌ 먼저 올리기를 시작해 주세요.')
            return
        if not offset.isdigit():
            self._send_json(400, False, '❌ 잘못된 요청입니다.')
            return
        try:
            ok, received = karaoke.write_chunk(client, int(offset), length, self.rfile.read)
        except karaoke.KaraokeError as e:
            self._send_json(400, False, f'❌ {e}')
            return
        self._send_data(200 if ok else 409, {'success': ok, 'received': received})

    def _send_karaoke_download(self, key):
        target = karaoke.link_target(key)
        if not target:
            self._send_body(410, '받기 주소가 지났어요. 노래 화면에서 다시 눌러 주세요.'.encode('utf-8'), 'text/plain; charset=utf-8')
            return
        kind, item = target
        try:
            if kind == 'song':
                path, name = karaoke.song_file(item)
                self._stream_file(path, 'audio/mp4', download=True, filename=name)
                return
            found = karaoke.audio_file(item)
            if not found:
                raise karaoke.KaraokeError('녹음 파일이 없어요.')
            self._stream_file(found[0], karaoke.content_type(found[1]), download=True, filename=karaoke.session_download_name(item))
        except karaoke.KaraokeError as e:
            self._send_body(404, str(e).encode('utf-8'), 'text/plain; charset=utf-8')

    def _handle_memo_photo_upload(self):
        """?memo=메모 id, 본문은 _read_photo_upload. 쓴 사람·관리자만"""
        user = self._ledger_user()
        if not user:
            return
        mid = parse_qs(urlparse(self.path).query).get('memo', [''])[0]
        if not mid.isdigit():
            self._send_json(400, False, '❌ 잘못된 요청입니다.')
            return
        got = self._read_photo_upload(memo.PHOTO_BYTES, memo.THUMB_BYTES)
        if not got:
            return
        thumb, view, original, name, mime = got
        try:
            photo_id = memo.photo_add(user, int(mid), view, thumb, original, name, mime)
        except memo.MemoError as e:
            self._send_json(400, False, f'❌ {e}')
            return
        self._send_data(200, {'success': True, 'id': photo_id})

    def _handle_ledger_admin(self):
        """관리자만: {action: approve|reject|revoke, user_id}.
        signup {user_id}: 휴대폰의 회원가입 알림을 누르면 뜨는 창에 보일 것 {title, body}, signup-approve: 거기서 허락 {message} (signup_push.py, 가입한 기능만 켬)"""
        user = self._ledger_user()
        if not user:
            return
        if not user['admin']:
            self._send_json(403, False, '❌ 관리자만 할 수 있어요.')
            return
        action, target = self._body.get('action'), self._body.get('user_id')
        fn = {'approve': ledger.approve, 'reject': ledger.reject, 'revoke': ledger.revoke,
              'signup': signup_push.show, 'signup-approve': signup_push.approve}.get(action)
        if not fn or type(target) is not int:
            self._send_json(400, False, '❌ 잘못된 요청입니다.')
            return
        if action.startswith('signup'):
            try:
                self._send_data(200, {'success': True, **fn(target)})
            except accounts.AccountError as e:
                self._send_json(400, False, str(e))
            return
        def run():
            fn(target)
            log_msg(f"[가계부] 관리자 {action}: 사용자 #{target}")
            return ledger.people()
        self._ledger_reply(run)

    def _handle_system(self):
        """대시보드 'NAS 상태' 카드 ('NAS 상태' 기능, 관리자는 늘): CPU·메모리·디스크·컨테이너·동영상 변환"""
        if not self._feature_user(self._body.get('password', ''), 'nas', 'NAS 상태'):
            return
        self._send_data(200, system_status.snapshot())

    # ==========================================
    # 로컬 AI (/ai/, localai.py): 관리자만. 집 PC 전원, 대화·그림·영상·소리·3D 맡기기
    # ==========================================
    def _ai_user(self):
        """관리자로 로그인한 사람 (_board_viewer), 아니면 응답을 보낸 뒤 None"""
        viewer = self._board_access(admin_only=True)
        if viewer and not viewer.get('user_id'):     # 스크립트 키는 사람이 아니라 쓸 수 없음
            self._send_json(403, False, '❌ 관리자로 로그인해 주세요.')
            return None
        return viewer

    def _handle_ai(self):
        """{action: status | power_on {ai} | ai_off | power_off {mode} | away {on, minutes} | blender {on} | script {id} | threads | thread {id} | locate {id} | delete {id}
        | send {mode, text, thread_id, pictures, docs, shape, lyrics, seconds, detail, upright, repaint, what, from, pick, view} | cancel {id} | links | unlink {id}}"""
        viewer = self._ai_user()
        if not viewer:
            return
        b, me = self._body, viewer['user_id']
        action, target = b.get('action'), b.get('id')
        if action in ('thread', 'locate', 'delete', 'cancel', 'unlink', 'script') and type(target) is not int:
            self._send_json(400, False, '❌ 잘못된 요청입니다.')
            return
        try:
            out = {}
            if action == 'status':
                out['status'] = localai.status()
            elif action == 'power_on':
                localai.power_on(b.get('ai') is True)
                out['status'] = localai.status()
            elif action == 'ai_off':
                localai.ai_off()
            elif action == 'power_off':
                localai.power_off(b.get('mode'))
                out['status'] = localai.status()
            elif action == 'away':
                localai.set_away(b.get('on'), b.get('minutes'))
                out['status'] = localai.status()
            elif action == 'blender':
                localai.set_blender(b.get('on'))
                out['status'] = localai.status()
            elif action == 'script':
                out['script'] = localai_blender.script_of(me, target)
            elif action == 'threads':
                out['threads'] = localai.threads(me)
            elif action == 'thread':
                out['thread'] = localai.thread(me, target)
            elif action == 'locate':
                out['thread_id'] = localai.thread_of(me, target)
            elif action == 'delete':
                localai.delete_thread(me, target)
            elif action == 'send':
                thread_id = b.get('thread_id')
                out.update(localai.ask(me, b.get('mode'), b.get('text'), thread_id if type(thread_id) is int else None,
                                       b.get('pictures') or [], b.get('shape'), lyrics=b.get('lyrics'), seconds=b.get('seconds'), docs=b.get('docs') or [], detail=b.get('detail'),
                                       upright=b.get('upright') is not False, repaint=b.get('repaint') is True, what=b.get('what'), from_id=b.get('from') if type(b.get('from')) is int else 0, pick=b.get('pick'), picks=b.get('picks'), view=b.get('view')))
            elif action == 'cancel':
                localai.cancel(me, target)
            elif action == 'links':
                out.update(links=claude_link.links(me), url=self._claude_base() + '/mcp')
            elif action == 'unlink':
                claude_link.unlink(me, target)
                out['links'] = claude_link.links(me)
            else:
                self._send_json(400, False, '❌ 잘못된 요청입니다.')
                return
        except localai.LocalAIError as e:
            self._send_json(400, False, f'❌ {e}')
            return
        self._send_data(200, {'success': True, **out})

    def _handle_ai_upload(self):
        """대화에 붙일 문서 하나. 본문은 파일 그대로, X-Name(encodeURIComponent)은 이름. 글자를 꺼내 돌려줌 (localai.stage)"""
        name, length = self.headers.get('X-Name'), self.headers.get('Content-Length') or ''
        if name is None or not length.isdigit():           # X-Name은 이 사이트의 화면만 붙일 수 있음 (다른 사이트가 몰래 보내지 못하게)
            self._send_json(400, False, '❌ 잘못된 요청입니다.')
            return
        viewer = self._ai_user()
        if not viewer:
            return

        def save(path):
            left = int(length)
            with open(path, 'wb') as f:
                while left > 0:
                    chunk = self.rfile.read(min(self.STREAM_CHUNK, left))
                    if not chunk:
                        raise localai.LocalAIError('문서를 끝까지 받지 못했어요. 다시 붙여 주세요.')
                    f.write(chunk)
                    left -= len(chunk)
        try:
            self._send_data(200, {'success': True, 'doc': localai.stage(viewer['user_id'], unquote(name), int(length), save)})
        except localai.LocalAIError as e:
            self._send_json(400, False, f'❌ {e}')

    def _send_ai_file(self, pure_path):
        """만든 그림·영상·소리·3D와 붙인 사진·문서: /api/ai/file/{메시지 id}/{이름}. 자기 대화의 것만"""
        viewer = self._ai_user()
        if not viewer:
            return
        match = re.fullmatch(r'/api/ai/file/(\d{1,12})/([a-z0-9_.-]{1,40})', pure_path)
        found = match and localai.file_path(viewer['user_id'], int(match.group(1)), match.group(2))
        if not found:
            self.send_response(404)
            self.end_headers()
            return
        path, kind, name = found
        self._stream_file(path, kind, download=name is not None, filename=name)

    # ==========================================
    # Claude 연결 (claude_link.py): 로그인 안내 문서, 허락 화면, 키 주고받기, 도구 부르기(/mcp)
    # ==========================================
    def _claude_base(self):
        """Claude에 알려 줄 이 사이트 주소. 집 안 주소로 들어와도 늘 바깥 HTTPS 주소 (DDNS_URL)"""
        u = urlparse((DDNS_URL or '').strip())
        return f'https://{u.netloc}' if u.scheme == 'https' and u.netloc else self._site_base()

    def _claude_page(self, status, html, csp="default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'"):
        self._send_body(status, html.encode('utf-8'), 'text/html; charset=utf-8', {'Content-Security-Policy': csp})

    def _claude_go(self, location):
        self._send_body(303, b'', 'text/plain; charset=utf-8', {'Location': location})

    def _claude_get(self, pure_path, query):
        """Claude 연결 주소면 답하고 True"""
        base = self._claude_base()
        if pure_path in ('/.well-known/oauth-protected-resource', '/.well-known/oauth-protected-resource/mcp'):
            self._send_data(200, claude_link.resource_metadata(base))
        elif pure_path == '/.well-known/oauth-authorization-server':
            self._send_data(200, claude_link.server_metadata(base))
        elif pure_path == '/mcp':
            # 서버가 먼저 말을 거는 연결(SSE)은 없음
            self._send_body(405, b'', 'text/plain; charset=utf-8', {'Allow': 'POST'})
        elif pure_path == '/oauth/authorize':
            try:
                got = claude_link.authorize({k: v[0] for k, v in query.items()}, base)
            except claude_link.OAuthError as e:
                log_msg(f"[Claude 연결] 허락 요청 거절: {e.why}", "WARN")
                self._claude_page(e.status, claude_link.error_page('연결 요청이 올바르지 않아요. Claude에서 연결을 다시 눌러 주세요.'))
                return True
            self._claude_go(got.get('redirect') or f"/oauth/go/{got['id']}")
        elif pure_path.startswith('/oauth/go/'):
            number = pure_path[len('/oauth/go/'):]
            waiting = claude_link.pending(number)
            viewer = self._board_viewer()
            if not waiting:
                self._claude_page(410, claude_link.error_page('시간이 지났어요. Claude에서 연결을 다시 눌러 주세요.'))
            elif not viewer:
                self._claude_go(claude_link.login_path(number))
            elif viewer['role'] != 'admin' or not viewer.get('user_id'):
                self._send_denied_page()
            else:
                self._claude_page(200, claude_link.consent_page(number, waiting, self._board_cookie_value(), viewer['name']),
                                  claude_link.consent_csp(waiting))
        elif pure_path.startswith('/ai/get/'):
            # 만든 파일 받기: 로그인 대신 서명한 주소 (15분)
            ticket, _, name = pure_path[len('/ai/get/'):].partition('/')
            try:
                path, kind, filename = claude_link.download(ticket, name)
            except claude_link.Gone as e:
                self._claude_page(410, claude_link.error_page(str(e), '받을 수 없어요'))
                return True
            self._stream_file(path, kind, download=True, filename=filename)
        elif pure_path.startswith('/ai/send/'):
            self._claude_send_page(pure_path[len('/ai/send/'):])
        else:
            return False
        return True

    # ---- 사진과 문서 보내기 (claude_files.py). 로그인 대신 서명한 주소를 씀: 화면(GET), 파일 하나(PUT), 다 보냄(POST)
    SEND_CSP = ("default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; img-src blob:; connect-src 'self'; "
                "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")

    def _claude_send_page(self, ticket):
        try:
            now = claude_files.state(claude_link.send_box(ticket))
        except claude_link.Gone as e:
            self._claude_page(410, claude_link.error_page(str(e), '보낼 수 없어요'))
            return
        page = load_static(os.path.join(STATIC_DIR, 'ai-send.html'))[0].decode('utf-8')
        self._claude_page(200, page.replace('__STATE__', escape(json.dumps(now, ensure_ascii=False))), self.SEND_CSP)

    def _claude_send(self, pure_path):
        ticket, _, raw = pure_path[len('/ai/send/'):].partition('/')
        length = self.headers.get('Content-Length') or '0'
        left = [int(length) if length.isdigit() else 0]

        def take(out=None):
            while left[0] > 0:
                chunk = self.rfile.read(min(self.STREAM_CHUNK, left[0]))
                if not chunk:
                    left[0] = 0
                    raise localai.LocalAIError('파일을 끝까지 받지 못했어요. 다시 보내 주세요.')
                left[0] -= len(chunk)
                if out:
                    out.write(chunk)

        def save(path):
            with open(path, 'wb') as f:
                take(f)

        def answer(status, data):
            # 읽지 않은 본문이 남으면 답이 사라지거나 다음 요청에 섞임: 조금이면 마저 읽고, 많으면 연결을 끊음
            if left[0] > claude_files.MAX_FILE_BYTES * 2:
                self.close_connection = True
            else:
                take()
            self._send_data(status, data)
        try:
            try:
                box = claude_link.send_box(ticket)
                if self.command == 'POST':
                    answer(200, {'success': True, 'count': claude_files.close(box)})
                    return
                if self.headers.get('Content-Length') is None:
                    self.close_connection = True
                    self._send_json(411, False, '파일 크기(Content-Length)를 함께 보내 주세요.')
                    return
                raw = unquote_to_bytes(raw)
                try:
                    name = raw.decode('utf-8')
                except UnicodeDecodeError:
                    name = raw.decode('cp949', 'replace')          # 한글 Windows의 curl
                answer(200, {'success': True, 'file': claude_files.add(box, name, left[0], save)})
            except (claude_link.Gone, localai.LocalAIError) as e:
                answer(410 if isinstance(e, claude_link.Gone) else 400, {'success': False, 'message': str(e)})
        except CLIENT_GONE:
            log_msg("[API] 파일을 받는 중 연결 끊김", "DEBUG")
        except Exception as e:
            log_msg(f"[Claude 연결] 파일 받기 오류: {short_err(e)}", "ERROR")
            self.close_connection = True
            self._send_json(500, False, '처리하지 못했어요. 다시 보내 주세요.')

    def _claude_post(self, pure_path):
        base = self._claude_base()
        try:
            size = int(self.headers.get('Content-Length') or 0)
            if not 0 < size <= MAX_CLAUDE_BODY:
                raise ValueError('size')
            raw = self.rfile.read(size).decode('utf-8')
            if pure_path == '/mcp':
                self._claude_mcp(raw, base)
                return
            if pure_path == '/oauth/register':
                body = json.loads(raw)
                if not isinstance(body, dict):
                    raise ValueError('body')
                self._send_data(201, claude_link.register(body))
                return
            form = {k: v[0] for k, v in parse_qs(raw).items()}
            if pure_path == '/oauth/token':
                self._send_data(200, claude_link.token(form))
            elif pure_path.startswith('/oauth/go/'):
                viewer = self._board_viewer()
                if not viewer or viewer['role'] != 'admin' or not viewer.get('user_id'):
                    self._send_denied_page()
                    return
                try:
                    self._claude_go(claude_link.decide(pure_path[len('/oauth/go/'):], self._board_cookie_value(), viewer['user_id'], form))
                except claude_link.OAuthError as e:
                    self._claude_page(e.status, claude_link.error_page(e.why))
            else:
                self.send_response(404)
                self.end_headers()
        except claude_link.OAuthError as e:
            log_msg(f"[Claude 연결] {pure_path} 거절: {e.why}", "WARN")
            self._send_data(e.status, {'error': e.code, 'error_description': e.why})
        except ValueError:
            self._send_data(400, {'error': 'invalid_request', 'error_description': 'Malformed request.'})
        except CLIENT_GONE:
            log_msg("[API] 응답 중 브라우저 연결 끊김", "DEBUG")
        except Exception as e:
            log_msg(f"[Claude 연결] {pure_path} 오류: {short_err(e)}", "ERROR")
            self._send_data(500, {'error': 'server_error'})

    def _claude_mcp(self, raw, base):
        """Claude가 도구를 부름 (JSON-RPC 하나 → JSON 하나). 로그인 쿠키는 보지 않고 접근 키만"""
        if not claude_link.origin_ok(self.headers.get('Origin'), base):
            self._send_data(403, {'error': 'forbidden_origin'})
            return
        header = self.headers.get('Authorization')
        user = claude_link.user_for(header)
        if not user:
            self._send_body(401, json.dumps({'error': 'invalid_token' if header else 'unauthorized'}).encode(), 'application/json; charset=utf-8',
                            {'WWW-Authenticate': claude_link.challenge(base, bool(header))})
            return
        reply = claude_link.handle(user, json.loads(raw), base)
        if reply is None:
            self._send_body(202, b'', 'application/json; charset=utf-8')
        else:
            self._send_data(200, reply)

    def _handle_videos_convert(self):
        """변환 넣기·취소·폴더를 자동 변환에 넣기 (관리자만). {action: 'start'|'cancel'|'folder', path}"""
        if not self._videos_authorized():
            self._send_json(401, False, '❌ 로그인이 필요합니다.')
            return
        if not self._videos_admin():
            self._send_json(403, False, '❌ 관리자만 할 수 있어요.')
            return
        action, path = self._body.get('action'), self._body.get('path')
        if action not in ('start', 'cancel', 'folder') or not isinstance(path, str):
            self._send_json(400, False, '❌ 잘못된 요청입니다.')
            return
        path = path.replace('\\', '/').strip('/')
        if not videos.configured():
            self._send_json(404, False, '❌ 동영상 폴더가 없습니다.')
            return
        if action == 'folder':
            count = video_convert.enqueue_folder(path)
            if count is None:
                self._send_json(404, False, '❌ 폴더를 찾을 수 없습니다.')
                return
            self._send_data(200, {'success': True, 'queued': count, 'auto_hours': [video_convert.AUTO_START, video_convert.AUTO_END]})
            return
        if not videos.video_file(path):
            self._send_json(404, False, '❌ 영상을 찾을 수 없습니다.')
            return
        if action == 'cancel':
            video_convert.cancel(path)
            self._send_data(200, {'success': True, **video_convert.status(path)})
            return
        found = video_convert.status(path)
        if found['mode'] == 'direct' or found['converted']:
            self._send_json(400, False, '❌ 변환할 필요가 없는 영상입니다.')
            return
        video_convert.enqueue(path, found['mode'])
        self._send_data(200, {'success': True, **video_convert.status(path)})

    def _handle_videos_progress(self):
        if not self._videos_authorized():
            self._send_json(401, False, '❌ 로그인이 필요합니다.')
            return
        path, position, duration = self._body.get('path'), self._body.get('position'), self._body.get('duration')
        if (not isinstance(path, str) or type(position) not in (int, float) or type(duration) not in (int, float)
                or not 0 <= position <= max(duration, 0) + 5 or not 0 < duration <= 30 * 24 * 3600):
            self._send_json(400, False, '❌ 잘못된 요청입니다.')
            return
        path = path.replace('\\', '/').strip('/')
        if not videos.configured() or not videos.video_file(path):
            self._send_json(404, False, '❌ 영상을 찾을 수 없습니다.')
            return
        videos.save_progress(path, round(float(position), 1), round(float(duration), 1))
        # 재생 중에는 10초마다 옴 → 변환 작업기가 '누가 보는 중'으로 알고 미리 고치기를 쉼
        video_convert.mark_playing()
        self._send_json(200, True, '저장했습니다.')

    def _handle_videos_favorite(self):
        """즐겨찾기 넣기·빼기. {path, on: true|false} → {favorite, count}"""
        if not self._videos_authorized():
            self._send_json(401, False, '❌ 로그인이 필요합니다.')
            return
        path, on = self._body.get('path'), self._body.get('on')
        if not isinstance(path, str) or not isinstance(on, bool):
            self._send_json(400, False, '❌ 잘못된 요청입니다.')
            return
        path = path.replace('\\', '/').strip('/')
        # 빼기는 파일이 없어져도 됨 (지워진 영상의 즐겨찾기를 정리)
        if not videos.configured() or (on and not videos.video_file(path)):
            self._send_json(404, False, '❌ 영상을 찾을 수 없습니다.')
            return
        videos.set_favorite(path, on)
        self._send_data(200, {'success': True, 'favorite': on, 'count': videos.favorite_count()})

    def _handle_videos_view(self):
        """조회수 1회 (화면이 10초 넘게 재생하면 보냄, 같은 영상은 30분 안에 다시 세지 않음). {path} → {views}"""
        if not self._videos_authorized():
            self._send_json(401, False, '❌ 로그인이 필요합니다.')
            return
        path = self._body.get('path')
        if not isinstance(path, str):
            self._send_json(400, False, '❌ 잘못된 요청입니다.')
            return
        path = path.replace('\\', '/').strip('/')
        if not videos.configured() or not videos.video_file(path):
            self._send_json(404, False, '❌ 영상을 찾을 수 없습니다.')
            return
        self._send_data(200, {'success': True, 'views': videos.add_view(path)})

    def _handle_videos_mark(self):
        """책갈피 넣기·빼기. {action: 'add', path, position} 또는 {action: 'remove', path, id} → {marks, id, added}"""
        if not self._videos_authorized():
            self._send_json(401, False, '❌ 로그인이 필요합니다.')
            return
        action, path = self._body.get('action'), self._body.get('path')
        position, mark_id = self._body.get('position'), self._body.get('id')
        if (not isinstance(path, str) or action not in ('add', 'remove')
                or (action == 'add' and (type(position) not in (int, float) or not 0 <= position <= 30 * 24 * 3600))
                or (action == 'remove' and (type(mark_id) is not int or not 0 < mark_id < 2 ** 53))):
            self._send_json(400, False, '❌ 잘못된 요청입니다.')
            return
        path = path.replace('\\', '/').strip('/')
        if action == 'remove':
            video_scenes.remove_mark(mark_id)
            self._send_data(200, {'success': True, 'marks': video_scenes.marks(path)})
            return
        if not videos.configured() or not videos.video_file(path):
            self._send_json(404, False, '❌ 영상을 찾을 수 없습니다.')
            return
        found, added = video_scenes.add_mark(path, round(float(position), 1))
        if found is None:
            self._send_json(400, False, f'❌ 한 영상에 책갈피는 {video_scenes.MAX_MARKS}개까지예요.')
            return
        self._send_data(200, {'success': True, 'id': found, 'added': added, 'marks': video_scenes.marks(path)})

    def _handle_comics_get(self, pure_path, query):
        if not self._comics_authorized():
            self._send_json(401, False, '❌ 로그인이 필요합니다.')
            return
        if not comics.configured():
            self._send_data(200, {'configured': False})
            return
        path = query.get('p', [''])[0]
        if pure_path == '/api/comics/list':
            listing = comics.list_dir(path)
            if listing is None:
                self._send_data(404, {'found': False})
                return
            if not listing['path']:
                listing['recent'] = comics.recent()
            self._send_data(200, {'configured': True, **listing})
        elif pure_path == '/api/comics/counts':
            counts = comics.folder_counts(path)
            if counts is None:
                self._send_data(404, {'found': False})
            else:
                self._send_data(200, {'counts': counts})
        elif pure_path == '/api/comics/book':
            info = comics.book_info(path)
            if info is None:
                self._send_data(404, {'found': False})
            else:
                self._send_data(200, info)
        elif pure_path in ('/api/comics/page', '/api/comics/cover'):
            n = query.get('n', [''])[0]
            if pure_path == '/api/comics/cover':
                found = comics.cover_image(path)
            else:
                found = comics.page_image(path, int(n)) if n.isdigit() else None
            if not found:
                self.send_response(404)
                self.end_headers()
                return
            content, content_type, tag = found
            # 같은 책·같은 쪽이면 내용이 바뀌지 않으므로 브라우저가 오래 보관 (책 파일이 바뀌면 지문이 달라짐)
            self._send_body(200, content, content_type, cache_control='private, max-age=2592000', etag=f'"{tag}"')
        else:
            self.send_response(404)
            self.end_headers()

    def _handle_comics_progress(self):
        if not self._comics_authorized():
            self._send_json(401, False, '❌ 로그인이 필요합니다.')
            return
        path, page, pages = self._body.get('path'), self._body.get('page'), self._body.get('pages')
        # 이어 읽기 목록에서 지우기
        if self._body.get('action') == 'forget':
            if not isinstance(path, str) or not comics.configured():
                self._send_json(400, False, '❌ 잘못된 요청입니다.')
                return
            comics.forget_progress(path.replace('\\', '/').strip('/'))
            self._send_json(200, True, '지웠습니다.')
            return
        if (not isinstance(path, str) or type(page) is not int or type(pages) is not int
                or not 0 <= page < max(pages, 1) or not 0 < pages <= comics.MAX_PAGES):
            self._send_json(400, False, '❌ 잘못된 요청입니다.')
            return
        path = path.replace('\\', '/').strip('/')
        if not comics.configured() or not comics._book_full(path):
            self._send_json(404, False, '❌ 책을 찾을 수 없습니다.')
            return
        comics.save_progress(path, page, pages)
        self._send_json(200, True, '저장했습니다.')

    # 유지비 계산기 입력값: 이름 → 허용 범위 (화면의 입력 칸과 같은 이름)
    EV_PRESET_FIELDS = {'dist': (0, 100000), 'evEffIn': (0, 50), 'evPrice': (0, 5000), 'evLoss': (0, 95),
                        'iceEff': (0, 100), 'icePrice': (0, 10000)}
    MAX_EV_PRESETS = 50
    MAX_EV_PRESET_NAME = 20

    def _handle_prefs(self):
        """회원마다 서버에 두는 화면 설정 (user_prefs.py): {action: get {keys?} · set {key, value}}. 로그인 쿠키로"""
        user = accounts.user_for_token(self._board_cookie_value())
        if not user:
            self._send_json(401, False, '❌ 로그인이 필요해요.')
            return
        params = self._body
        try:
            if params.get('action') == 'get':
                keys = params.get('keys')
                self._send_data(200, {'success': True, 'prefs': user_prefs.get(user['id'], keys if isinstance(keys, list) else None)})
            elif params.get('action') == 'set':
                user_prefs.put(user['id'], params.get('key'), params.get('value'))
                self._send_data(200, {'success': True})
            else:
                self._send_json(400, False, '❌ 잘못된 요청입니다.')
        except user_prefs.PrefError as e:
            self._send_json(400, False, f'❌ {e}')

    def _handle_community_mark(self):
        """커뮤니티 베스트의 글 표시 (회원마다): {action: read · save · unsave, link}"""
        viewer = self._board_access(feature='board')
        if not viewer:
            return
        action, link, user_id = self._body.get('action'), self._body.get('link'), viewer.get('user_id')
        if action == 'read':
            ok = community.mark_read(user_id, link)
        elif action in ('save', 'unsave'):
            ok = community.set_saved(user_id, link, action == 'save')
        else:
            self._send_json(400, False, '❌ 잘못된 요청입니다.')
            return
        self._send_data(200, {'success': ok, 'saved_count': community.saved_count(user_id), **({} if ok else {'message': '이 글은 표시할 수 없어요.'})})

    def _handle_community_sources(self):
        """커뮤니티 베스트가 모으는 곳 (관리자): {action: list · toggle · check · add · update · remove}"""
        params = self._body
        if not self._authorize(params.get('password', ''), '커뮤니티 모으는 곳'):
            return
        action, key, more = params.get('action'), params.get('key'), {}
        try:
            if action == 'toggle':
                community.set_enabled(key, bool(params.get('on')))
                log_msg(f"[API] 커뮤니티 모으는 곳 {'켬' if params.get('on') else '끔'}: {key}")
            elif action == 'check':
                self._send_data(200, {'success': True, 'gallery': community.check_gallery(str(params.get('input') or '')[:300])})
                return
            elif action == 'add':
                more['key'] = community.add_gallery(params.get('gallery'), params.get('path'), params.get('name'), params.get('min_votes', 0), bool(params.get('in_memes')))
                log_msg(f"[API] 커뮤니티 갤러리 더함: {params.get('gallery')}")
            elif action == 'update':
                community.update_gallery(key, params.get('name'), params.get('min_votes'), params.get('in_memes'))
            elif action == 'remove':
                community.remove_gallery(key)
                log_msg(f"[API] 커뮤니티 갤러리 뺌: {key}")
            elif action != 'list':
                self._send_json(400, False, '❌ 지원하지 않는 작업입니다.')
                return
        except community.SourceError as e:
            self._send_json(400, False, str(e))
            return
        self._send_data(200, {'success': True, **more, **community.list_sources()})

    # ==========================================
    # 게임: 로그인한 가족, 또는 손님 주소로 들어온 사람 (guests.py)
    # ==========================================
    # 게임: (모듈, 이름, {화면이 부르는 일: 함께 보내는 값}). 일의 이름이 곧 모듈의 함수
    GAME_API = {
        'seogo': (games, '서고의 밤', {'save': ('run', 'seq', 'data'), 'finish': ('run', 'result'), 'over': ('run', 'result'), 'buy': ('key', 'level'), 'unlock': ('key',), 'stow': ('key',), 'wear': ('key',)}),
        'kkachi': (kkachi, '까치네 과일청', {'save': ('run', 'seq', 'data'), 'finish': ('run', 'result')}),
        'bagknight': (bagknight, '배낭 기사', {'save': ('run', 'seq', 'data'), 'finish': ('run', 'result'), 'fix': ('key', 'level')}),
        'submarine': (submarine, '심해 잠수정', {'finish': ('run', 'result'), 'upgrade': ('key', 'level'), 'choose': ('key',)}),
        'minicar': (minicar, '거실 그랑프리', {'finish': ('run', 'result'), 'choose': ('key',)}),
        'skyisle': (skyisle, '구름섬 날씨지기', {'save': ('run', 'seq', 'data'), 'finish': ('run', 'result'), 'grow': ('key', 'level')}),
        'hole': (hole, '꿀꺽 구멍', {'finish': ('run', 'result')}),
        'blackbell': (blackbell, '검은 종', {'save': ('dev', 'seq', 'was', 'data')}),
    }
    PLAY_RE = re.compile(rf'/play/({"|".join(guests.GAMES)})/([A-Za-z0-9]{{1,40}})/?')
    PLAY_ALL_RE = re.compile(rf'/play/{guests.ALL}/([A-Za-z0-9]{{1,40}})(?:/({"|".join(guests.GAMES)}))?/?')

    def _guest_token(self, game, key=None):
        """손님 쿠키(비밀글자.손님열쇠)의 열쇠. key를 주지 않으면 그 비밀글자가 지금 쓰는 주소의 것일 때만. 없으면 빈 글"""
        try:
            morsel = SimpleCookie(self.headers.get('Cookie') or '').get(f'guest_{game}')
        except CookieError:
            return ''
        had, _, token = (morsel.value if morsel else '').partition('.')
        return token if guests.token_ok(token) and (key or guests.key_ok(game, had)) else ''

    def _serve_play(self, game, key):
        """손님 주소: 로그인 없이 그 게임만. 게임을 볼 수 있는 가족이 열면 자기 기록으로 하게 원래 화면으로"""
        viewer = self._board_viewer()
        if viewer and 'games' in viewer['features']:
            self._send_body(302, b'', 'text/plain; charset=utf-8', {'Location': f'/games/{game}/'})
            return
        if not guests.key_ok(game, key):
            self._send_body(404, guests.CLOSED_PAGE.encode('utf-8'), 'text/html; charset=utf-8')
            return
        self._send_play(guests.page(game, self._game_html(game), self._claude_base(), f'/play/{game}/{key}', join=not viewer), key, [game])

    def _serve_play_all(self, key, game):
        """전체 주소: 손님의 게임 목록(/play/all/비밀글자/)과 거기서 고른 게임(…/게임/). 가족이 열면 원래 화면으로"""
        viewer = self._board_viewer()
        if viewer and 'games' in viewer['features']:
            self._send_body(302, b'', 'text/plain; charset=utf-8', {'Location': f'/games/{game}/' if game else '/games/'})
            return
        on = guests.open_games(key)
        if not on or game and game not in on:
            self._send_body(404, guests.CLOSED_PAGE.encode('utf-8'), 'text/html; charset=utf-8')
            return
        home = f'/play/{guests.ALL}/{key}/'
        if game:
            self._send_play(guests.page(game, self._game_html(game), self._claude_base(), f'{home}{game}/', home, not viewer), key, [game])
        else:
            self._send_play(guests.list_page(self._game_html('games'), self._claude_base(), home, on, not viewer), key, on)

    @staticmethod
    def _game_html(name):
        return load_static(os.path.join(STATIC_DIR, f'{name}.html'))[0].decode('utf-8')

    def _send_play(self, html, key, on):
        """손님 화면과, 거기서 할 수 있는 게임마다의 손님 쿠키. 주소가 바뀌어도 하던 기록은 이어지게 열쇠는 그대로 둠"""
        cookies = [f'guest_{g}={key}.{self._guest_token(g, key) or guests.new_token()}; Path=/; Max-Age={guests.KEEP_DAYS * 24 * 3600}; HttpOnly; SameSite=Lax' for g in on]
        self._send_body(200, html.encode('utf-8'), 'text/html; charset=utf-8', {
            'Content-Security-Policy': CONTENT_SECURITY_POLICY, 'X-Robots-Tag': 'noindex', 'Set-Cookie': cookies}, cache_control='private, no-store')

    def _move_guest(self, user):
        """이 기기에서 손님으로 하던 기록을 방금 로그인한 계정으로 옮김: {게임: 옮긴 손님의 번호}.
        손님 주소가 그사이 닫혔거나 바뀌었어도 옮김. 옮기지 못해도 로그인은 됨"""
        moved = {}
        for g in user['games']:
            token = self._guest_token(g, key=True)
            try:
                guest = token and guests.move(g, token, user['id'])
            except sqlite3.Error as e:
                log_msg(f"[게임] 손님 기록을 옮기지 못함: {guests.GAMES[g][0]} ({e})", "WARN")
                continue
            if guest:
                moved[g] = guest
        if moved:
            log_msg(f"[게임] 손님 기록을 계정으로 옮김: {user['login_id']} ({', '.join(guests.GAMES[g][0] for g in moved)})")
        return moved

    def _game_call(self, game, work, write=False):
        """work(그 사람의 번호)의 결과를 보냄. 게임을 볼 수 있는 가족이 아니면 손님 쿠키를 보고, 손님이면 손님의 기록에서"""
        token = '' if self._member_has('games') else self._guest_token(game)
        try:
            if token:
                guest = guests.enter(game, token, client_ip(self.client_address[0], self.headers)) if write else guests.find(game, token)
                with guests.records(guest):
                    out = work(guest)
            else:
                user = self._game_user(game, self.GAME_API[game][1])
                if not user:
                    return
                out = work(user['id'])
        except games.GameError as e:
            self._send_json(400, False, f'❌ {e}')
            return
        except guests.Busy:
            self._send_json(429, False, '❌ 지금은 기록을 올릴 수 없어요. 잠시 뒤에 다시 올릴게요.')
            return
        self._send_data(200, {'success': True, **out})

    def _game_get(self, game, query):
        """하던 판·모은 것·이번 주 순위. brief=1이면 목록 카드에 쓸 한 줄만, 거실 그랑프리의 ghosts=길 번호면 그 길에서 세운 기록의 달린 자취"""
        module = self.GAME_API[game][0]
        track = query.get('ghosts', [''])[0] if game == 'minicar' else ''
        if track:
            self._game_call(game, lambda who: module.ghosts(who, track))
        else:
            self._game_call(game, module.brief if query.get('brief', ['0'])[0] == '1' else module.state)

    def _handle_game(self):
        """게임의 저장: {action: GAME_API에 적은 일, …함께 보내는 값}"""
        game = self.path.split('?')[0].rsplit('/', 1)[1]
        module, _, actions = self.GAME_API[game]
        action = self._body.get('action')
        if not isinstance(action, str) or action not in actions:
            self._game_call(game, self._unknown_action)
            return
        if game == 'minicar':
            module = minicar_live           # 같은 일을 하고, 함께 달리는 방에도 알림
        self._game_call(game, lambda who: getattr(module, action)(who, *(self._body.get(k) for k in actions[action])), write=True)

    @staticmethod
    def _unknown_action(who):
        raise games.GameError('잘못된 요청입니다.')

    def _handle_admin_games(self):
        """관리자 페이지의 '게임 손님 주소' {action: list|on|off|renew, game(all이면 전체 주소)}. 답은 늘 바뀐 뒤의 목록"""
        if not self._authorize(self._body.get('password', ''), '게임 손님 주소'):
            return
        action, game = self._body.get('action'), self._body.get('game')
        if action != 'list':
            if action not in ('on', 'off', 'renew') or not isinstance(game, str) or game not in guests.NAMES:
                self._send_json(400, False, '❌ 잘못된 요청입니다.')
                return
            if action == 'renew':
                guests.renew(game)
            else:
                guests.set_on(game, action == 'on')
            log_msg(f"[게임] 손님 주소 {action}: {guests.NAMES[game]}")
        links, counts = guests.links(), guests.counts()
        self._send_data(200, {'success': True, 'games': [
            {'game': g, 'name': guests.NAMES[g], 'on': v['on'], 'made_at': v['made_at'], 'saves': g in self.GAME_API, **counts.get(g, {})} for g, v in links.items()]})

    def _handle_minicar_live(self):
        """함께 달리기 (minicar_live.py): {action: gather, room, track}이면 달릴 방을 찾거나 엶 (로그인 쿠키로).
        그 밖에는 {k: 방에 들어올 때 받은 열쇠, m · ready · track · say · done · quit · leave}. 1초에 여덟 번씩 오므로 로그인은 다시 보지 않음"""
        out = {}
        try:
            if self._body.get('action') == 'gather':
                user = self._game_user('minicar', '거실 그랑프리')
                if not user:
                    return
                out = {'room': minicar_live.HUB.gather(user, self._body.get('room'), self._body.get('track'))}
            else:
                minicar_live.HUB.act(self._body)
            self._send_data(200, {'success': True, **out})
        except games.GameError as e:
            self._send_json(400, False, f'❌ {e}')

    def _handle_blackbell_live(self):
        """검은 종 함께 하기 (blackbell_live.py): {k: SSE를 열 때 받은 열쇠, n · go · join · out · stage · need · full · card · say · away · bye}. 자주 오므로 로그인은 다시 보지 않음"""
        try:
            self._send_data(200, {'success': True, **(blackbell_live.HUB.act(self._body) or {})})
        except games.GameError as e:
            self._send_json(400, False, f'❌ {e}')

    def _handle_ev(self):
        """유지비 계산기의 저장한 조건 보기·저장·삭제. 폰과 PC가 함께 쓰도록 서버에 두고, '유지비' 기능을 받은 회원마다 자기 것"""
        params = self._body
        user = self._feature_user(params.get('password', ''), 'ev', '유지비 저장')
        if not user:
            return
        action = params.get('action')
        if action == 'list':
            self._send_data(200, {'success': True, 'presets': ev_presets(user['id'])})
            return
        if action == 'delete':
            ok = isinstance(params.get('id'), int) and delete_ev_preset(user['id'], params['id'])
            self._send_json(200 if ok else 400, bool(ok), '삭제했습니다.' if ok else '❌ 존재하지 않는 조건입니다.')
            return
        if action != 'add':
            self._send_json(400, False, '❌ 지원하지 않는 작업입니다.')
            return
        name = str(params.get('name') or '').strip()
        if not name or len(name) > self.MAX_EV_PRESET_NAME or any(ch in name for ch in '\r\n\t'):
            self._send_json(400, False, f'❌ 이름은 줄바꿈 없이 {self.MAX_EV_PRESET_NAME}자 이하로 입력해 주세요.')
            return
        raw = params.get('values')
        values = {}
        for key, (low, high) in self.EV_PRESET_FIELDS.items():
            value = raw.get(key) if isinstance(raw, dict) else None
            if type(value) not in (int, float) or not (low <= value <= high):
                self._send_json(400, False, '❌ 입력값이 올바르지 않습니다.')
                return
            values[key] = value
        preset_id = add_ev_preset(user['id'], name, values, self.MAX_EV_PRESETS)
        if preset_id is None:
            self._send_json(400, False, f'❌ 조건은 {self.MAX_EV_PRESETS}개까지 저장할 수 있습니다. 쓰지 않는 조건을 지워 주세요.')
            return
        self._send_data(200, {'success': True, 'id': preset_id})

    def _handle_ev_charger(self):
        """충전기 빈자리 알림 (ev_charger.py). '충전기' 기능을 받은 회원마다 자기 등록만: {action: list · find {zscode, q} · add {stat_id, chger_id, zscode}
        · delete {id} · set {id, on?, once?} · test}"""
        params = self._body
        user = self._feature_user(params.get('password', ''), 'charger', '충전기 알림')
        if not user:
            return
        actions = {
            'list': lambda: ev_charger.overview(user),
            'find': lambda: {'stations': ev_charger.find(params.get('zscode'), params.get('q'))},
            'add': lambda: ev_charger.add(params.get('stat_id'), params.get('chger_id'), params.get('zscode'), user=user),
            'delete': lambda: ev_charger.remove(str(params.get('id') or ''), user),
            'set': lambda: ev_charger.update(str(params.get('id') or ''), {k: params[k] for k in ('on', 'once') if k in params}, user),
            'test': lambda: ev_charger.send_test(user),
        }
        fn = actions.get(params.get('action'))
        if fn is None:
            self._send_json(400, False, '❌ 지원하지 않는 작업입니다.')
            return
        try:
            self._send_data(200, {'success': True, **fn()})
        except ev_charger.ChargerError as e:
            self._send_json(400, False, f'❌ {e}')

    def _handle_fuel(self):
        """주유비 (fuel.py). '주유비' 기능을 받은 회원마다 자기 자주 가는 곳만: {action: home {prod?} · look {prod, spot | sigun | lat, lon, radius}
        · areas {sido?} · find {q, prod, lat, lon} · station {id} · add {...} · delete {id}
        · set {id, name?, icon?, lat?, lon?, radius?, uni_id?, sigun?, alert?, prod?, target?} · order {ids}
        · history {spot | sigun, prod, days}}"""
        params = self._body
        user = self._feature_user(params.get('password', ''), 'fuel', '주유비')
        if not user:
            return
        actions = {
            'home': lambda: fuel.overview(user, params.get('prod')),
            'look': lambda: fuel.look(user, params),
            'areas': lambda: {'areas': fuel.areas(params.get('sido'))},
            'find': lambda: {'stations': fuel.find(params.get('q'), params.get('prod'), params.get('lat'), params.get('lon'))},
            'station': lambda: fuel.station(params.get('id')),
            'add': lambda: fuel.add(user, params),
            'set': lambda: fuel.update(user, params.get('id'), params),
            'order': lambda: fuel.arrange(user, params.get('ids')),
            'delete': lambda: fuel.remove(user, params.get('id')),
            'history': lambda: fuel.history(user, params.get('prod'), params.get('days'), params.get('spot'), params.get('sigun')),
        }
        fn = actions.get(params.get('action'))
        if fn is None:
            self._send_json(400, False, '❌ 지원하지 않는 작업입니다.')
            return
        try:
            self._send_data(200, {'success': True, **fn()})
        except fuel.FuelError as e:
            self._send_json(400, False, f'❌ {e}')

    FUEL_TILE_RE = re.compile(r'/api/fuel/tile/(\d{1,2})/(\d{1,6})/(\d{1,6})\.png')

    def _send_fuel_tile(self, z, x, y):
        """주유비 지도 그림 (fuel.tile): 로그인한, 주유비 기능을 받은 사람만"""
        if not self._board_access(feature='fuel'):
            return
        body = fuel.tile(z, x, y)
        if body is None:
            self._send_json(404, False, '❌ 지도 그림이 없어요.')
            return
        self._send_body(200, body, 'image/png', cache_control='private, max-age=604800')

    def _handle_apt_lookup(self, lawd_cd, apt_seq):
        """실거래가 찾아보기 (로그인 없이): 지역 거래는 apt_trades가 하루 동안 보관해 두고 씀.
        새 지역을 받는 것은 실거래가 API를 수십 번 부르므로 접속자마다 APT_LOOKUP_WINDOW초에 APT_LOOKUP_LIMIT곳까지"""
        if not re.fullmatch(r'\d{5}', lawd_cd) or len(apt_seq) > 80:
            self._send_json(400, False, '❌ 지역 코드는 숫자 5자리로 넣어 주세요.')
            return
        if not apt_trades.configured():
            self._send_json(400, False, '❌ 서버에 실거래가 인증키(APT_API_KEY)가 설정되지 않았습니다.')
            return
        if not apt_trades.region_cached(lawd_cd):
            ip = client_ip(self.client_address[0], self.headers)
            now = time.time()
            with apt_lookup_lock:
                recent = [t for t in apt_lookup_log.get(ip, []) if now - t < APT_LOOKUP_WINDOW]
                if len(recent) >= APT_LOOKUP_LIMIT:
                    apt_lookup_log[ip] = recent
                    self._send_json(429, False, f'❌ 새 지역을 너무 자주 불렀습니다. {APT_LOOKUP_WINDOW // 60}분쯤 뒤에 다시 해 주세요.')
                    return
                apt_lookup_log[ip] = recent + [now]
                for key in [k for k, v in apt_lookup_log.items() if not v or now - v[-1] >= APT_LOOKUP_WINDOW]:
                    apt_lookup_log.pop(key, None)
        try:
            if apt_seq:
                detail = apt_trades.complex_detail(lawd_cd, apt_seq)
                if detail is None:
                    self._send_json(404, False, '❌ 이 지역에서 최근 3년 동안 그 단지의 거래를 찾지 못했습니다.')
                    return
                self._send_data(200, {'success': True, **detail})
            else:
                self._send_data(200, {'success': True, 'results': apt_trades.region_complexes(lawd_cd)})
        except (apt_trades.AptApiError, requests.RequestException) as e:
            log_msg(f"[실거래] 찾아보기 실패: {short_err(e)}", "WARN")
            self._send_json(502, False, f'❌ 실거래가 서버에서 받아오지 못했습니다: {short_err(e, 80)}')

    def _handle_apt(self):
        """아파트 실거래가 관심 단지 관리 (관리자 로그인 필요): 단지 찾기·등록·삭제·알림 켜기끄기"""
        params = self._body
        if not self._authorize(params.get('password', ''), '실거래가 관리'):
            return
        action = params.get('action')
        if action in ('search', 'complexes'):
            # complexes: 지역의 모든 단지 (단지 고르기 목록), search: 이름이 들어간 단지
            lawd_cd = str(params.get('lawd_cd') or '').strip()
            name = str(params.get('name') or '').strip()
            if not re.fullmatch(r'\d{5}', lawd_cd) or (action == 'search' and not name) or len(name) > MAX_APT_NAME_LENGTH:
                self._send_json(400, False, f'❌ 지역 코드는 숫자 5자리, 단지 이름은 {MAX_APT_NAME_LENGTH}자 이하로 입력해 주세요.')
                return
            if not apt_trades.configured():
                self._send_json(400, False, '❌ 서버에 실거래가 인증키(APT_API_KEY)가 설정되지 않았습니다.')
                return
            try:
                results = (apt_trades.region_complexes(lawd_cd) if action == 'complexes'
                           else apt_trades.search_complexes(lawd_cd, name))
            except (apt_trades.AptApiError, requests.RequestException) as e:
                log_msg(f"[실거래] 단지 찾기 실패: {short_err(e)}", "WARN")
                self._send_json(502, False, f'❌ 실거래가 서버에서 받아오지 못했습니다: {short_err(e, 80)}')
                return
            self._send_data(200, {'success': True, 'results': results})
            return
        if action == 'add':
            lawd_cd, apt_seq = params.get('lawd_cd'), params.get('apt_seq')
            name, umd, area = params.get('name'), params.get('umd', ''), params.get('area')
            if (not isinstance(lawd_cd, str) or not re.fullmatch(r'\d{5}', lawd_cd)
                    or not isinstance(apt_seq, str) or not 0 < len(apt_seq) <= 80
                    or not isinstance(name, str) or not 0 < len(name.strip()) <= MAX_APT_NAME_LENGTH
                    or not isinstance(umd, str) or len(umd) > MAX_APT_NAME_LENGTH
                    or any(ch in name + umd + apt_seq for ch in '\r\n\t')
                    or not (area is None or (type(area) is int and APT_AREA_RANGE[0] <= area <= APT_AREA_RANGE[1]))):
                self._send_json(400, False, '❌ 잘못된 요청입니다.')
                return
            if len(apt_store.list_watches()) >= MAX_APT_WATCHES:
                self._send_json(400, False, f'❌ 관심 단지는 {MAX_APT_WATCHES}개까지 등록할 수 있습니다.')
                return
            try:
                watch_id = apt_store.add_watch(lawd_cd, apt_seq, name.strip(), umd.strip(), area)
            except ValueError as ve:
                self._send_json(400, False, f'❌ {ve}')
                return
            apt_trades.request_sync()
            log_msg(f"[API] 실거래가 관심 단지 추가: {name.strip()} {f'{area}㎡' if area else '모든 면적'} ({lawd_cd})")
            self._send_data(200, {'success': True, 'id': watch_id,
                                  'message': f"🏠 '{name.strip()}'을(를) 등록했습니다. 지난 거래를 받아 오는 중입니다."})
            return
        watch_id = params.get('id')
        if type(watch_id) is not int:
            self._send_json(400, False, '❌ 잘못된 요청입니다.')
            return
        if action == 'delete':
            ok = apt_store.delete_watch(watch_id)
        elif action == 'alert' and isinstance(params.get('enabled'), bool):
            ok = apt_store.set_watch_alert(watch_id, params['enabled'])
        else:
            self._send_json(400, False, '❌ 지원하지 않는 작업입니다.')
            return
        if ok:
            self._send_json(200, True, '저장했습니다.')
        else:
            self._send_json(400, False, '❌ 존재하지 않는 단지입니다.')

    def _handle_site(self):
        """사이트 이름·짧은 표시 바꾸기 (관리자 로그인 필요). 화면의 사이트 제목·FM·DC 표시와 텔레그램 알림에 쓰임"""
        params = self._body
        if not self._authorize(params.get('password', ''), '사이트 이름 변경'):
            return
        site = params.get('site')
        name = str(params.get('name') or '').strip()
        short = str(params.get('short') or '').strip()
        if site not in site_labels():
            self._send_json(400, False, '❌ 존재하지 않는 사이트입니다.')
            return
        if (not name or len(name) > MAX_SITE_NAME_LENGTH or not short or len(short) > MAX_SITE_SHORT_LENGTH
                or any(ch in name + short for ch in '\r\n\t')):
            self._send_json(400, False, f'❌ 사이트 이름은 {MAX_SITE_NAME_LENGTH}자, 짧은 표시는 {MAX_SITE_SHORT_LENGTH}자 이하로 줄바꿈 없이 입력해 주세요.')
            return
        set_site_label(site, name, short)
        log_msg(f"[API] 사이트 이름 변경: {site} → {name} ({short})")
        self._send_json(200, True, f"🏷️ 사이트 표시를 바꿨습니다: {name} ({short})")

    def _handle_category(self):
        """카테고리(에펨코리아 게시판·디시 갤러리) 추가·이름 변경·다시 확인·삭제 (관리자 로그인 필요).
        추가한 카테고리는 수집기가 다음 주기에 열어 보고 수집할 수 있는 게시판이면 그다음 주기부터 수집"""
        params = self._body
        if not self._authorize(params.get('password', ''), '카테고리 관리'):
            return
        action = params.get('action')
        if action not in ('create', 'rename', 'recheck', 'delete'):
            self._send_json(400, False, '❌ 지원하지 않는 작업입니다.')
            return
        name = str(params.get('name') or '').strip()
        if (action == 'rename' and not name) or len(name) > MAX_CATEGORY_NAME_LENGTH or any(ch in name for ch in '\r\n\t'):
            self._send_json(400, False, f'❌ 카테고리 이름은 줄바꿈 없이 {MAX_CATEGORY_NAME_LENGTH}자 이하로 입력해 주세요.')
            return
        if action == 'create':
            raw = str(params.get('input') or '')[:MAX_CATEGORY_INPUT_LENGTH]
            key = board_key_from_input(raw)
            if key is None:
                self._send_json(400, False, '❌ 디시 갤러리 주소(예: https://gall.dcinside.com/board/lists/?id=car_new1)를 입력해 주세요. 에펨코리아는 수집하지 않습니다.')
                return
            if not site_enabled(board_site(key)):
                self._send_json(400, False, f'❌ {SITE_NAMES[board_site(key)]}는 수집하지 않도록 설정되어 게시판을 추가할 수 없습니다.')
                return
            try:
                add_category(key, name)
            except ValueError as ve:
                self._send_json(400, False, f'❌ {ve}')
                return
            log_msg(f"[API] 카테고리 추가: {key}{f' ({name})' if name else ''} → 다음 주기에 확인")
            self._send_data(200, {'success': True, 'key': key,
                                  'message': f"📂 '{name or key}' 카테고리를 추가했습니다. 다음 수집 주기(약 {CHECK_INTERVAL}초 뒤)에 게시판을 확인합니다."})
            return
        key = params.get('key')
        if not isinstance(key, str) or key not in category_names():
            self._send_json(400, False, '❌ 존재하지 않는 카테고리입니다.')
            return
        if action == 'rename':
            rename_category(key, name)
            log_msg(f"[API] 카테고리 이름 변경: {key} → {name}")
            self._send_json(200, True, f"✏️ 카테고리 이름을 '{name}'(으)로 바꿨습니다.")
        elif action == 'recheck':
            if not recheck_category(key):
                self._send_json(400, False, '❌ 확인에 실패한 카테고리만 다시 확인할 수 있습니다.')
                return
            log_msg(f"[API] 카테고리 다시 확인 요청: {key}")
            self._send_json(200, True, '🔄 다음 수집 주기에 게시판을 다시 확인합니다.')
        else:
            try:
                delete_category(key)
            except ValueError as ve:
                self._send_json(400, False, f'❌ {ve}')
                return
            log_msg(f"[API] 카테고리 삭제: {key}")
            self._send_json(200, True, '🗑️ 카테고리를 삭제했습니다.')

    def _handle_read(self):
        """화면에서 읽은 글 기록 (기기 간 공유). 읽음 표시는 민감 정보가 아니라 관리자 로그인 없이 허용"""
        viewer = self._board_access()
        if not viewer:
            return
        params = self._body
        ids = params.get('ids')
        if viewer['allowed'] is not None:
            # 손님은 보기만 함: 읽음 기록은 관리자 것 하나라 남기지 않음
            self._send_data(200, {'success': True, 'count': 0})
            return
        if not isinstance(ids, list) or len(ids) > MAX_READ_IDS:
            self._send_json(400, False, '❌ 잘못된 요청입니다.')
            return
        count = mark_posts_read(ids)
        log_msg(f"[API] 읽음 기록 {count}건", "DEBUG")
        self._send_data(200, {'success': True, 'count': count})

    def _handle_read_all(self):
        """'모두 읽음'(안 읽은 새 글)·'모두 확인'(새 댓글): 화면에 내려 준 ID 수(최대 500)와 상관없이 그 게시판·묶음·전체를 한 번에.
        until(화면이 받은 상태의 시각)까지 알던 것만 처리. 읽음 기록처럼 관리자 로그인 없이 허용 (손님은 남기지 않음)"""
        viewer = self._board_access()
        if not viewer:
            return
        if viewer['allowed'] is not None:
            self._send_data(200, {'success': True, 'count': 0})
            return
        params = self._body
        kind = params.get('kind')
        group_id, folder_id = params.get('group'), params.get('folder')
        until = params.get('until')
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        if (kind not in ('unread', 'comments') or not (group_id is None or type(group_id) is int)
                or not (folder_id is None or type(folder_id) is int)
                or not (until is None or (isinstance(until, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}', until)))):
            self._send_json(400, False, '❌ 잘못된 요청입니다.')
            return
        count = mark_feed_read(kind, min(until or now, now), group_id, None if group_id is not None else folder_id)
        log_msg(f"[API] 모두 {'읽음' if kind == 'unread' else '확인'} {count}건", "DEBUG")
        self._send_data(200, {'success': True, 'count': count})

    def _handle_saved(self):
        """보관함에 담기·빼기 (기기 간 공유). 읽음 기록처럼 관리자 로그인 없이 허용 (보관함은 관리자 것이라 손님은 못 함)"""
        if not self._board_access(admin_only=True):
            return
        params = self._body
        post_id = params.get('id')
        saved = params.get('saved')
        if not isinstance(post_id, str) or not is_post_id(post_id) or not isinstance(saved, bool):
            self._send_json(400, False, '❌ 잘못된 요청입니다.')
            return
        if not set_post_saved(post_id, saved):
            self._send_json(404, False, '❌ 모은 글이 아닙니다.')
            return
        log_msg(f"[API] 보관함 {'담기' if saved else '빼기'}: {post_id}", "DEBUG")
        self._send_data(200, {'success': True, 'saved': saved})

    def _handle_toggle_alert(self):
        """게시판별 텔레그램 알림(전체·동영상·하루 요약)과 보관한 글 새 댓글 알림 켜기·끄기 (관리자 로그인 필요)"""
        params = self._body
        group_id = params.get('group')
        alert_type = params.get('type')
        enabled = params.get('enabled') is True
        if not self._authorize(params.get('password', ''), '알림 토글'):
            return
        if alert_type == 'saved_comment':
            set_saved_comment_alert(enabled)
            log_msg(f"[API] 알림 설정 변경: 보관한 글 새 댓글 {'켜짐' if enabled else '꺼짐'}")
            self._send_json(200, True, f"⭐ 보관한 글의 새 댓글 알림이 {'켜짐' if enabled else '꺼짐'} 상태로 변경되었습니다.")
            return
        if alert_type == 'popular':
            # 인기 글 알림: 추천+댓글이 min 이상이 되면 알림 (0이면 끔)
            minimum = params.get('min')
            if type(minimum) is not int or not 0 <= minimum <= MAX_POPULAR_MIN or not isinstance(group_id, int):
                self._send_json(400, False, f'❌ 인기 글 기준은 0~{MAX_POPULAR_MIN:,} 사이 숫자로 입력해 주세요.')
                return
            name = set_group_popular(group_id, minimum)
            if name is None:
                self._send_json(400, False, '❌ 존재하지 않는 게시판입니다.')
                return
            log_msg(f"[API] 알림 설정 변경: {name} 인기 글 알림 {f'추천+댓글 {minimum} 이상' if minimum else '꺼짐'}")
            self._send_json(200, True, f"🔥 '{name}' 게시판의 인기 글 알림을 "
                                       f"{f'추천+댓글 {minimum:,} 이상으로 정했습니다.' if minimum else '껐습니다.'}")
            return
        if alert_type not in ('alert', 'video_alert', 'digest') or not isinstance(group_id, int):
            self._send_json(400, False, '❌ 잘못된 요청입니다.')
            return
        name = set_group_alert(group_id, alert_type, enabled)
        if name is None:
            self._send_json(400, False, '❌ 존재하지 않는 게시판입니다.')
            return
        status_str = "켜짐" if enabled else "꺼짐"
        type_str = {'video_alert': "동영상 알림", 'digest': "하루 요약"}.get(alert_type, "전체 알림")
        icon_str = {'video_alert': "🎬", 'digest': "📰"}.get(alert_type, "🔔")
        log_msg(f"[API] 알림 설정 변경: {name} {type_str} {status_str}")
        self._send_json(200, True, f"{icon_str} '{name}' 게시판의 {type_str}이 {status_str} 상태로 변경되었습니다.")

def _keep_warm():
    """NAS 메모리가 부족해 한동안 요청이 없으면 웹서버 쪽 메모리가 스왑으로 밀려나 첫 화면이 수 초 걸림.
    첫 화면과 같은 조회를 주기적으로 돌려 관련 코드와 DB 페이지를 메모리에 붙잡아 둠"""
    # 웹서버가 켜지자마자 한 번 돌려, 재시작 직후 첫 접속이 디스크에서 읽느라 느리지 않게 함
    while True:
        try:
            state = build_state()
            build_posts_page(1, False, unread_since=state['generated_at'])
        except Exception as e:
            log_msg(f"[API] 예열 조회 실패: {short_err(e)}", "DEBUG")
        time.sleep(WARMUP_INTERVAL_SECONDS)

def check_collector(alerted, watch_started=WATCH_STARTED):
    """수집기가 COLLECTOR_STALL_MINUTES 넘게 움직이지 않으면 한 번 알리고, 다시 움직이면 복구를 알림.
    알린 상태(멈춘 것으로 본 시각, 없으면 None)를 돌려줌"""
    status = runtime_status.snapshot()
    stalled = runtime_status.stalled_seconds(status, watch_started)
    last = (status.get('last_cycle') or {}).get('finished_at')
    if stalled >= COLLECTOR_STALL_MINUTES * 60:
        if alerted is None:
            log_msg(f"[감시] 수집기가 {stalled // 60:.0f}분째 진행 없음 → 알림", "WARN")
            send_telegram_message(
                f"⚠️ 수집기가 멈춘 것 같습니다\n\n{stalled // 60:.0f}분째 게시판 확인이 진행되지 않습니다."
                f"{f' (마지막 수집 완료 {last[11:16]})' if last else ''}\n\n"
                f"NAS에서 fmkorea-scraper 컨테이너를 확인해 주세요. 다시 동작하면 알려드립니다.")
            return status['now']
        return alerted
    if alerted is not None:
        minutes = (runtime_status._parse(status['now']) - runtime_status._parse(alerted)).total_seconds() // 60
        log_msg(f"[감시] 수집기 다시 동작 (알림 후 {minutes:.0f}분)")
        send_telegram_message(f"✅ 수집기가 다시 동작합니다. (멈춤 알림 후 {minutes:.0f}분)")
    return None

def _watch_collector():
    """따로 도는 웹서버가 수집기를 지켜봄 (수집기가 죽거나 크롬이 멈추면 수집기 스스로는 알릴 수 없음)"""
    alerted = None
    while True:
        time.sleep(WATCH_INTERVAL_SECONDS)
        try:
            alerted = check_collector(alerted)
        except Exception as e:
            log_msg(f"[감시] 수집기 상태 확인 실패: {short_err(e)}", "DEBUG")

def _ledger_recurring_loop():
    """매달 반복 결제: 아무도 가계부를 열지 않아도 정한 시각에 기록이 들어가고 휴대폰 알림이 가게 1분마다 (매 분 0초 바로 뒤)"""
    pruned_on = None
    while True:
        try:
            made = ledger.run_recurring()
            if made:
                log_msg(f"[가계부] 반복 결제 {made}건 기록")
        except Exception as e:
            log_msg(f"[가계부] 반복 결제 기록 실패: {short_err(e)}", "WARN")
        # 하루 한 번: 오래 쓰지 않은 로그인 지우기 (accounts.SESSION_IDLE_DAYS)
        today = datetime.now().date()
        if pruned_on != today:
            try:
                gone = accounts.prune_sessions()
                if gone:
                    log_msg(f"[계정] {accounts.SESSION_IDLE_DAYS}일 넘게 쓰지 않은 로그인 {gone}개 지움")
                pruned_on = today
            except Exception as e:
                log_msg(f"[계정] 오래된 로그인 지우기 실패: {short_err(e)}", "WARN")
        time.sleep(61 - time.time() % 60)

def run_api_server():
    server_address = ('', WEB_PORT)
    httpd = ThreadedHTTPServer(server_address, KeywordAPIServer)
    threading.Thread(target=_keep_warm, daemon=True).start()
    apt_trades.start()
    fm_digest.start()
    memes.start()
    duty_push.start()
    holidays.start()
    ledger_push.start()
    memo.start()
    karaoke.start()
    stock_alerts.start()
    ev_charger.start()
    fuel.start()
    localai.start()
    karaoke_pc.start()
    cards.start()
    threading.Thread(target=_ledger_recurring_loop, daemon=True).start()
    if COLLECTOR_STALL_MINUTES:
        threading.Thread(target=_watch_collector, daemon=True).start()
    log_msg(f"[API] 웹서버 시작 (포트 {WEB_PORT})")
    httpd.serve_forever()

if __name__ == '__main__':
    # 웹서버만 따로 실행 (NAS에서는 수집기와 다른 컨테이너, docker-compose.yml의 fmkorea-web).
    # 수집기가 무거운 작업을 해도 같은 프로세스가 아니므로 응답이 붙잡히지 않음
    init_db()
    keep_open()
    run_api_server()
