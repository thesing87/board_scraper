import os
import platform
import logging
import threading
from collections import deque
from logging.handlers import RotatingFileHandler
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

# ==========================================
# 커스텀 로그 함수
# ==========================================
LOG_LEVELS = {'DEBUG': 10, 'INFO': 20, 'WARN': 30, 'ERROR': 40, 'CRITICAL': 50}
# 화면(docker logs) 출력 레벨. 기본은 INFO
LOG_LEVEL = LOG_LEVELS.get(os.environ.get('LOG_LEVEL', 'INFO').strip().upper(), LOG_LEVELS['INFO'])

# DEBUG를 포함한 전체 로그는 재시작 없이 언제든 볼 수 있도록 별도 파일에 항상 기록 (용량 제한 순환)
DEBUG_LOG_MAX_BYTES = 5 * 1024 * 1024
DEBUG_LOG_BACKUP_COUNT = 3
_debug_handler = None
_debug_lock = threading.Lock()
_debug_disabled = False

def _write_debug_file(line):
    global _debug_handler, _debug_disabled
    if _debug_disabled:
        return
    try:
        with _debug_lock:
            if _debug_handler is None:
                os.makedirs(os.path.dirname(DEBUG_LOG_FILE), exist_ok=True)
                _debug_handler = RotatingFileHandler(
                    DEBUG_LOG_FILE, maxBytes=DEBUG_LOG_MAX_BYTES, backupCount=DEBUG_LOG_BACKUP_COUNT, encoding='utf-8'
                )
            _debug_handler.emit(logging.makeLogRecord({'msg': line}))
    except Exception as e:
        _debug_disabled = True
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] [WARN ] [시스템] 디버그 로그 파일 기록 중단: {e}", flush=True)

# 관리 패널의 '수집 상태'에 보여 줄 최근 경고·오류 (WARN 이상, 최신이 뒤)
RECENT_PROBLEMS = deque(maxlen=10)

def log_msg(message, level="INFO"):
    """전체 로그는 디버그 파일에, LOG_LEVEL 이상은 화면에도 시간과 함께 출력"""
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    line = f"[{timestamp}] [{level:<5}] {message}"
    _write_debug_file(line)
    if LOG_LEVELS.get(level, LOG_LEVELS['INFO']) >= LOG_LEVELS['WARN']:
        RECENT_PROBLEMS.append({'time': timestamp, 'level': level, 'message': message.splitlines()[0]})
    if LOG_LEVELS.get(level, LOG_LEVELS['INFO']) >= LOG_LEVEL:
        print(line, flush=True)

def short_err(err, limit=150):
    """Selenium 예외처럼 스택트레이스가 붙는 긴 오류 메시지를 첫 줄만 잘라서 반환"""
    text = str(err).strip().splitlines()
    first = text[0].strip() if text else type(err).__name__
    first = first.removeprefix('Message:').strip() or type(err).__name__
    return first if len(first) <= limit else first[:limit] + '…'

# ==========================================
# 게시판 정의 및 환경변수 로드
# ==========================================
# 기본 카테고리 (예전 에펨코리아 게시판 mid: 이름). DB를 처음 만들 때 한 번만 카테고리 표로 옮기고,
# 이후 추가·삭제는 관리 화면에서 함 (여기를 고쳐도 기존 DB에는 반영되지 않음).
# 에펨코리아는 이용약관상 자동 수집을 하지 말아 달라는 운영자 답변을 받아 수집 기능을 없앴고 디시인사이드 갤러리만 수집함.
# (예외: 2026-12-14 운영자에게서 '제목 목록 정도는 받아 가도 된다'는 허락을 받아, 오늘의 밈만 포텐 터짐 목록의 제목을 모음 - MEMES_FMKOREA)
# 이 카테고리들은 예전에 모은 글을 보여 주는 데만 쓰임 (테스트도 이 값으로 DB를 만듦)
BOARD_MAP = {
    'car': '자동차',
    'other_game': '종합게임',
    'digital': '컴퓨터/디지털',
    'humor': '유머',
    'hotdeal': '핫딜',
    'baseball': '야구'
}

CHECK_INTERVAL = int(os.environ.get('CHECK_INTERVAL', 90))
# 댓글이 여러 페이지인 글은 이 페이지 수까지 모두 열어 읽음 (넘으면 최신 쪽 페이지만). 페이지마다 요청이 하나씩 늘어남
COMMENT_PAGE_LIMIT = max(1, int(os.environ.get('COMMENT_PAGE_LIMIT', 10)))
# 검색 목록 1페이지의 글 수. 이 범위의 글은 매 주기 목록의 댓글 수로 변화를 감시함 (대시보드 '동기화중' 배지 기준)
LIST_PAGE_SIZE = 20
TELEGRAM_TOKEN = os.environ.get('TELEGRAM_TOKEN')
TELEGRAM_CHAT_ID = os.environ.get('TELEGRAM_CHAT_ID')
# 관리자 암호는 없어요: 원래 관리자도 자기 아이디(OWNER_LOGIN_ID)·비밀번호로 로그인해요 (accounts.py).
# 비밀번호를 잊으면 NAS에서: docker exec -it fmkorea-web python app/owner_password.py
OWNER_LOGIN_ID = (os.environ.get('OWNER_LOGIN_ID') or 'thesing87').strip().lower()
# 원래 관리자의 이름 (가계부·근무표·메모에 보이는 이름)
LEDGER_ADMIN_NAME = (os.environ.get('LEDGER_ADMIN_NAME') or '임기범').strip()
# 대시보드 앞에 역방향 프록시(DSM)가 있을 때 1: 프록시가 넘겨 준 실제 접속자 IP(X-Real-IP·X-Forwarded-For)로 암호 실패 잠금.
# Docker 포트 연결을 거치면 모든 접속이 같은 내부 IP로 보여 한 명이 틀려도 모두가 잠기므로 필요.
# 대시보드 포트가 프록시를 거치지 않고 인터넷에 열려 있으면 이 값을 켜지 말 것 (헤더를 꾸며 잠금을 피할 수 있음)
TRUST_PROXY_HEADERS = os.environ.get('TRUST_PROXY_HEADERS', '0').strip() == '1'
DDNS_URL = os.environ.get('DDNS_URL')
# 아파트 실거래가 (app/apt_trades.py): 공공데이터포털에서 받은 '국토교통부 아파트 매매 실거래가 상세 자료' 인증키.
# 없으면 수집하지 않음. 수집 간격(시간)과 처음 등록한 단지의 지난 거래를 채우는 개월 수
APT_API_KEY = (os.environ.get('APT_API_KEY') or '').strip()
APT_SYNC_HOURS = max(1, int(os.environ.get('APT_SYNC_HOURS', 6)))
APT_BACKFILL_MONTHS = max(3, int(os.environ.get('APT_BACKFILL_MONTHS', 36)))
# 공휴일 (app/holidays.py, 근무표 달력): 공공데이터포털 '한국천문연구원_특일 정보' 인증키. 공공데이터포털 키는 계정마다 하나라
# 따로 없으면 APT_API_KEY를 씀 (특일 정보 활용 신청은 따로 해야 함)
HOLIDAY_API_KEY = (os.environ.get('HOLIDAY_API_KEY') or '').strip() or APT_API_KEY
# 충전기 빈자리 알림 (app/ev_charger.py, /charger/): 공공데이터포털 '한국환경공단_전기자동차 충전소 정보' 인증키.
# 따로 없으면 APT_API_KEY를 씀 (활용 신청은 따로 해야 함). 없으면 충전기 화면이 설정 안내만 보여 줌
EV_CHARGER_API_KEY = (os.environ.get('EV_CHARGER_API_KEY') or '').strip() or APT_API_KEY
# 주유비 (app/fuel.py, /fuel/): 한국석유공사 오피넷 무료 API 인증키 (opinet.co.kr에 가입해 신청, 하루 300번).
# 없으면 주유비 화면이 설정 안내만 보여 줌
OPINET_API_KEY = (os.environ.get('OPINET_API_KEY') or '').strip()
# 주식 (app/stocks.py, /stocks/): 토스증권 Open API 키 (토스증권 PC 웹 → 설정 → Open API에서 발급, NAS 공인 IP를 허용 IP에 등록).
# 없으면 주식 화면이 설정 안내만 보여 줌. 조회만 하고 주문 API는 부르지 않음
TOSS_CLIENT_ID = (os.environ.get('TOSS_CLIENT_ID') or '').strip()
TOSS_CLIENT_SECRET = (os.environ.get('TOSS_CLIENT_SECRET') or '').strip()
# 만화 뷰어 (app/comics.py): 만화 폴더. NAS에서는 웹서버 컨테이너에 읽기 전용으로 연결한 /comics (docker-compose.yml).
# 폴더가 없으면 만화 화면이 설정 안내만 보여 줌
COMICS_DIR = (os.environ.get('COMICS_DIR') or '/comics').strip()
# 동영상(/videos/)이 읽는 NAS 동영상 폴더 (웹서버 컨테이너에 읽기 전용으로 연결)
VIDEOS_DIR = (os.environ.get('VIDEOS_DIR') or '/videos').strip()
# 자동 변환: 정한 시간(VIDEO_AUTO_HOURS '시작-끝', 기본 새벽 2시~8시)에만 하루 한 번 동영상 폴더 전체를 훑어
# 브라우저가 못 여는 영상을 알아서 변환 (VIDEO_AUTO_CONVERT=0이면 끔). 낮에 돌리면 NAS 메모리가 모자라 사이트가 멈춤.
# 직접 누른 '지금 변환'은 시간과 관계없이 바로
VIDEO_AUTO_CONVERT = os.environ.get('VIDEO_AUTO_CONVERT', '1').strip() not in ('0', 'false', 'no', '')
def _hours(text, default):
    try:
        start, end = (int(x) % 24 for x in text.split('-'))
        return (start, end) if start != end else default
    except (AttributeError, ValueError):
        return default
VIDEO_AUTO_HOURS = _hours(os.environ.get('VIDEO_AUTO_HOURS', '2-8'), (2, 8))
# 영상 미리 고치기(video_fix)는 시간과 관계없이 쉬는 때에: 최근 이 초 안에 아무도 영상을 재생하지 않았을 때
VIDEO_IDLE_AFTER_PLAY = int(os.environ.get('VIDEO_IDLE_AFTER_PLAY', 300))

MAX_DATA_PER_KEYWORD = 100
# 수집한 지 이 일수가 지난 글은 하루 한 번 정리 (각 키워드의 최근 MAX_DATA_PER_KEYWORD개는 새 글 판별 기준이라 유지). 0이면 정리 안 함
RETENTION_DAYS = int(os.environ.get('RETENTION_DAYS', 180))
# DB 자동 백업: 하루 한 번 OUTPUT_DIR/backups에 복사하고 최근 이 개수만 보관
BACKUP_KEEP = int(os.environ.get('BACKUP_KEEP', 7))
# 크롬 메모리가 계속 불어나 NAS가 스왑을 쓰지 않도록 이 주기 수마다 크롬을 새로 띄움 (0이면 안 함)
CHROME_RESTART_CYCLES = int(os.environ.get('CHROME_RESTART_CYCLES', 40))
# 수집기 안에서 대시보드 웹서버도 함께 띄울지. NAS에서는 웹서버를 따로 컨테이너로 돌리므로 수집기 컨테이너는 0
# (수집 중 크롬·페이지 분석이 웹 응답을 붙잡지 않게, docker-compose.yml). 개발용으로 그냥 실행하면 함께 띄움
RUN_WEB_SERVER = os.environ.get('RUN_WEB_SERVER', '1').strip() != '0'

# 수집기가 이 시간(분) 넘게 키워드 확인도 다음 주기도 진행하지 않으면 웹서버가 텔레그램으로 알림 (0이면 안 함)
COLLECTOR_STALL_MINUTES = int(os.environ.get('COLLECTOR_STALL_MINUTES', 10))

# 하루 요약 알림을 보내는 시각(시). 이 시각이 지난 뒤 첫 주기에 그날 요약을 한 번 보냄 (게시판별로 켬)
DIGEST_HOUR = int(os.environ.get('DIGEST_HOUR', 8))
# FM키워드 하루 요약(fm_digest.py): DIGEST_HOUR에 지난 24시간 FM키워드 줄이 찾은 새 글을 한 번 알림 (0이면 안 보냄)
FM_DIGEST = os.environ.get('FM_DIGEST', '1').strip() != '0'
# 오늘의 밈(memes.py, /memes/): 디시 실시간 베스트 제목·구글 트렌드를 모아 갑자기 많이 나온 말을 찾음.
# MEMES=0이면 모으지도 보내지도 않음. MEME_DIGEST_HOUR(시)가 지난 뒤 그날 요약을 텔레그램으로 한 번
MEMES = os.environ.get('MEMES', '1').strip() != '0'
MEME_DIGEST_HOUR = int(os.environ.get('MEME_DIGEST_HOUR', 21))
# 밈 뜻 풀이 (gemini.py): Google AI Studio에서 받은 Gemini API 키. 없으면 풀이 없이 통계만.
# GEMINI_MODEL을 비워 두면 쓸 수 있는 최신 Flash 모델을 골라 씀
GEMINI_API_KEY = (os.environ.get('GEMINI_API_KEY') or '').strip()
GEMINI_MODEL = (os.environ.get('GEMINI_MODEL') or '').strip()
# 오늘의 밈: 유튜브 한국 인기 동영상 제목도 모음 (YouTube Data API v3 키, 없으면 유튜브는 건너뜀)
YOUTUBE_API_KEY = (os.environ.get('YOUTUBE_API_KEY') or '').strip()
# 오늘의 밈: 에펨코리아 포텐 터짐 목록의 제목만 모음 (2026-12-14 운영자 허락 범위: 제목 목록. 본문·댓글·이미지는 받지 않음).
# 운영자가 다시 막아 달라고 하면 0으로 끔
MEMES_FMKOREA = os.environ.get('MEMES_FMKOREA', '1').strip() != '0'
# 보관한 글 중 키워드 목록 감시 범위(최근 20개)를 벗어난 글은 이 간격(분)마다 다시 열어 새 댓글 확인
SAVED_CHECK_MINUTES = int(os.environ.get('SAVED_CHECK_MINUTES', 30))

# 대시보드 웹서버 포트. NAS에서는 웹서버 컨테이너가 NAS 네트워크를 직접 써서(docker-compose.yml) 8082
WEB_PORT = int(os.environ.get('WEB_PORT', 8081))

IS_LINUX = platform.system() == 'Linux'

OUTPUT_DIR = os.environ.get('OUTPUT_DIR', 'output')
if IS_LINUX and (OUTPUT_DIR == 'output' or os.path.exists('/output')):
    OUTPUT_DIR = '/output'

os.makedirs(OUTPUT_DIR, exist_ok=True)

DB_FILE = os.path.join(OUTPUT_DIR, 'board.db')
# 두 프로세스가 한 파일을 함께 순환시키면 서로의 기록이 사라지므로 따로 도는 웹서버는 다른 이름을 씀 (DEBUG_LOG_NAME)
DEBUG_LOG_FILE = os.path.join(OUTPUT_DIR, 'logs', os.environ.get('DEBUG_LOG_NAME', 'debug.log'))
BACKUP_DIR = os.path.join(OUTPUT_DIR, 'backups')
# 근무표 변경 알림(duty_push.py)을 FCM으로 보낼 Firebase 서비스 계정 키 (JSON). 없으면 알림을 보내지 않음
FCM_SERVICE_ACCOUNT = (os.environ.get('FCM_SERVICE_ACCOUNT') or os.path.join(OUTPUT_DIR, 'fcm-service-account.json')).strip()
# 수집할 때 받아 둔 글 이미지 (디시인사이드 이미지는 다른 사이트에서 열리지 않아 저장해서 보여줌, images.py)
IMAGE_DIR = os.path.join(OUTPUT_DIR, 'images')
# 아래 JSON 파일들은 DB 도입 이전 저장 방식으로, 최초 기동 시 DB로 이전한 뒤 *.migrated로 이름이 바뀜
JSON_BACKUP_FILE = os.path.join(OUTPUT_DIR, 'board_data_backup.json')
KEYWORDS_FILE = os.path.join(OUTPUT_DIR, 'keywords_config.json')
BOARD_CONFIG_FILE = os.path.join(OUTPUT_DIR, 'board_config.json')

