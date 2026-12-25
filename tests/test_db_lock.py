import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT, APP_DIR
import tempfile, subprocess, sqlite3, importlib.util, io, contextlib, time
# 'database is locked': NAS 디스크가 느려진 사이 저장이 밀려 수집기가 꺼졌던 일 (2026-12-25)
OUT = tempfile.mkdtemp()
os.environ.update(OUTPUT_DIR=OUT, ADMIN_PASSWORD='Secr3t!', TELEGRAM_TOKEN='', LOG_LEVEL='WARN', RUN_WEB_SERVER='0')
ENV = dict(os.environ, PYTHONIOENCODING='utf-8')
import storage, config

WAL = config.DB_FILE + '-wal'


def pragma(name):
    with storage._db() as conn:
        return conn.execute(f'PRAGMA {name}').fetchone()[0]


# --- 1) 연결을 붙잡기 전: 저장하고 닫을 때마다 WAL 파일이 지워짐 (마지막 연결이 닫히며 정리하는 SQLite의 원래 동작)
storage.init_db()
storage.set_meta('t', '0')
assert not os.path.exists(WAL)
assert pragma('synchronous') == 2 and pragma('busy_timeout') == 30000

# --- 2) 붙잡은 뒤(웹서버): WAL 파일이 남아 저장마다 정리하지 않음. 저장은 바로 확정(FULL), 여러 번 불러도 연결은 하나
storage.keep_open()
kept = storage._kept
storage.keep_open()
assert kept is not None and storage._kept is kept
for i in range(5):
    storage.set_meta('t', str(i))
    assert os.path.exists(WAL)
assert storage.get_meta('t') == '4' and pragma('synchronous') == 2 and pragma('busy_timeout') == 30000
# 붙잡은 연결은 읽는 중이 아니어서 WAL을 본 파일로 옮기는 것도, 다른 연결이 쓰는 것도 막지 않음
with storage._db() as conn:
    busy, in_wal, moved = conn.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchone()
assert busy == 0 and os.path.getsize(WAL) == 0, (busy, in_wal, moved)
print('KEEP OPEN OK')

# --- 3) 수집기: 디스크 확정을 모아서(NORMAL), 잠금은 더 오래 기다림. 다른 프로세스(웹서버)에는 영향 없음
storage.keep_open(collector=True)
assert pragma('synchronous') == 1 and pragma('busy_timeout') == storage.COLLECTOR_BUSY_SECONDS * 1000 > 60000
other = subprocess.run([sys.executable, '-B', '-c', 'import storage\nstorage.keep_open()\nwith storage._db() as c: print(c.execute("PRAGMA synchronous").fetchone()[0])\nstorage.set_meta("t", "web")'],
                       cwd=APP_DIR, env=ENV, capture_output=True, text=True, encoding='utf-8')
assert other.returncode == 0 and other.stdout.strip().splitlines()[-1] == '2', other
assert storage.get_meta('t') == 'web' and os.path.exists(WAL)
# 닫지 않고 갑자기 꺼져도(컨테이너 강제 종료) 저장한 것은 다음에 그대로 읽힘
dead = subprocess.run([sys.executable, '-B', '-c', 'import os, storage\nstorage.keep_open(collector=True)\nstorage.set_meta("t", "crash")\nos._exit(9)'],
                      cwd=APP_DIR, env=ENV, capture_output=True, text=True, encoding='utf-8')
assert dead.returncode == 9 and storage.get_meta('t') == 'crash', dead
print('COLLECTOR MODE OK')

# --- 4) 다른 프로세스가 쓰기 잠금을 오래 쥐고 있어도 수집기가 꺼지지 않고, 풀리면 다음 주기에 반영
spec = importlib.util.spec_from_file_location('m', os.path.join(ROOT, 'app', 'fmkorea-scraper.py'))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
post = {'id': 'dc-car_new1-100', 'title': '글', 'author': 'a', 'date': 'd', 'views': '1', 'votes': '0', 'comment_count': '0', 'list_comment_count': 0,
        'link': 'https://gall.dcinside.com/mgallery/board/view/?id=car_new1&no=100', 'content': [], 'comments': [], 'videos': []}
storage.save_keyword_post('dc:car_new1', '모델3', post, is_new=False)
listed = [{**post, 'list_views': '77', 'list_votes': '3'}]
stored = lambda: storage.recent_keyword_posts('dc:car_new1', '모델3', 25)
new_stats = lambda: {k: 0 for k in ('details', 'deleted', 'updated', 'errors')}

holder = sqlite3.connect(config.DB_FILE, isolation_level=None)
holder.execute('BEGIN IMMEDIATE')
wait, storage._busy_seconds = storage._busy_seconds, 1     # 시험에서는 1초만 기다림
stats, said, t = new_stats(), io.StringIO(), time.time()
with contextlib.redirect_stdout(said):
    m.sync_existing_posts(None, '자동차/모델3', listed, stored(), stats, set())
assert stats['errors'] == 1 and 'database is locked' in said.getvalue() and '자동차/모델3' in said.getvalue(), (stats, said.getvalue())
assert time.time() - t < 5 and stored()[0]['views'] == '1'
holder.execute('ROLLBACK')
stats = new_stats()
m.sync_existing_posts(None, '자동차/모델3', listed, stored(), stats, set())
assert stats['errors'] == 0 and stored()[0]['views'] == '77' and stored()[0]['votes'] == '3'
storage._busy_seconds = wait
holder.close()
print('LOCKED SYNC OK')
