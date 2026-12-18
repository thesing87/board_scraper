"""웹서버 연결 타임아웃: 아무것도 보내지 않거나 본문을 보내다 멈춘 연결은 끊고, 그동안 다른 요청은 정상으로 답함.
타임아웃은 '끊김'으로 다뤄 오류 기록(ERROR)·처리 안 된 예외가 남지 않아야 함"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import APP_DIR  # noqa: F401  (app 폴더를 import 경로에 넣음)
import tempfile, threading, socket, time, http.client

os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), TELEGRAM_TOKEN='', LOG_LEVEL='WARN', RUN_WEB_SERVER='0',
                  WEB_CONNECTION_TIMEOUT='1')
import config
import storage
import web_server

storage.init_db()
assert web_server.KeywordAPIServer.timeout == 1, web_server.KeywordAPIServer.timeout
assert TimeoutError in web_server.CLIENT_GONE

# 오류 기록과 처리 안 된 예외(서버의 handle_error)를 모아 둠
errors = []
orig_log = config.log_msg
def spy_log(msg, level='INFO'):
    if level == 'ERROR':
        errors.append(msg)
    return orig_log(msg, level)
web_server.log_msg = spy_log

class Server(web_server.ThreadedHTTPServer):
    def handle_error(self, request, client_address):
        errors.append(repr(sys.exc_info()[1]))

httpd = Server(('127.0.0.1', 0), web_server.KeywordAPIServer)
port = httpd.server_address[1]
threading.Thread(target=httpd.serve_forever, daemon=True).start()


def closed_within(sock, seconds):
    """서버가 그 시간 안에 연결을 닫으면 True"""
    sock.settimeout(seconds)
    try:
        return sock.recv(1024) == b''
    except ConnectionResetError:
        return True
    except socket.timeout:
        return False


# --- 1) 연결만 열고 아무것도 보내지 않으면 타임아웃 뒤 끊김. 그동안 다른 요청은 바로 답함
idle = socket.create_connection(('127.0.0.1', port))
started = time.time()
conn = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
conn.request('GET', '/no-such-page')
assert conn.getresponse().status == 404
conn.close()
assert time.time() - started < 0.9, '멈춘 연결 때문에 다른 요청이 기다림'
assert closed_within(idle, 5), '아무것도 보내지 않는 연결이 끊기지 않음'
assert time.time() - started < 4, time.time() - started
idle.close()
print('IDLE CONNECTION OK')

# --- 2) 머리글을 보내다 멈춤
half = socket.create_connection(('127.0.0.1', port))
half.sendall(b'GET /no-such-page HTTP/1.1\r\nHost: x\r\n')
assert closed_within(half, 5), '머리글을 보내다 멈춘 연결이 끊기지 않음'
half.close()
print('PARTIAL HEADERS OK')

# --- 3) 본문을 보내다 멈춤 (Content-Length보다 적게): 응답 없이 끊고, 오류(ERROR·500)로 남지 않음.
# 일반 JSON 요청(/api/login)과, 처리 함수가 본문을 직접 읽으며 except Exception으로 감싼 곳(알림 받기·사진 올리기)
for path, ctype in (('/api/login', 'application/json'), ('/api/ledger/hook/abcdefghijklmnop', 'text/plain'),
                    ('/api/ledger/photo-upload', 'application/octet-stream')):
    body = socket.create_connection(('127.0.0.1', port))
    extra = b'X-Thumb-Size: 10\r\n' if 'photo' in path else b''
    body.sendall(f'POST {path} HTTP/1.1\r\nHost: x\r\nContent-Type: {ctype}\r\nContent-Length: 100\r\n'.encode()
                 + extra + b'\r\n{"act')
    body.settimeout(5)
    try:
        reply = body.recv(1024)
    except (ConnectionResetError, socket.timeout):
        reply = b''
    body.close()
    # 사진 올리기는 로그인이 먼저라 본문을 읽기 전에 401로 답할 수 있음 (그것도 정상). 500이면 안 됨
    assert b' 500 ' not in reply.split(b'\r\n')[0], (path, reply[:200])
print('PARTIAL BODY OK')

time.sleep(0.3)
assert not errors, errors
httpd.shutdown()
print('웹서버 연결 타임아웃 통과')
