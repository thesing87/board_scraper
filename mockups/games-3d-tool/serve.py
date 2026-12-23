"""시안을 이 PC에서만 열어 보기: serve.py <포트>. three.js는 앱에 있는 것을 그대로 내줌"""
import http.server, os, sys
M = r'E:\git\board_scraper\mockups'; THREE = r'E:\git\board_scraper\app\static\vendor\three\three.module.min.js'
class H(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, '.js': 'text/javascript', '.webp': 'image/webp'}
    def __init__(s, *a): super().__init__(*a, directory=M)
    def translate_path(s, p): return THREE if p.split('?')[0].endswith('/three.module.min.js') else super().translate_path(p)
    def end_headers(s): s.send_header('Cache-Control', 'no-store'); super().end_headers()
    def log_message(s, *a): pass
class S(http.server.ThreadingHTTPServer): request_queue_size = 128
S(('127.0.0.1', int(sys.argv[1])), H).serve_forever()
