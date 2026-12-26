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

# --- 5) 오래된 글 정리는 지울 글을 찾는 동안 잠그지 않고, 지우는 동안에도 다른 저장이 끼어들 수 있음 (2026-12-26: 배포 직후 느린 디스크에서
#        글 표를 다 읽을 때까지 잠금을 쥐어 메모 알림과 그림 고치기가 실패했음). 느린 디스크는 SQLite가 조금씩 쉬게 해서 흉내 냄
import threading
from datetime import datetime, timedelta
stamp = lambda days: (datetime.now() - timedelta(days=days)).strftime('%Y-%m-%d %H:%M:%S')


def add_posts(first, count, days):
    with storage._db() as conn, conn:
        for i in range(first, first + count):
            pid = f'dc-car_new1-{i}'
            conn.execute("INSERT INTO posts(id, title, created_at, updated_at) VALUES(?, '글', ?, ?)", (pid, stamp(days), stamp(days)))
            conn.execute("INSERT INTO post_bodies(post_id, content_json) VALUES(?, ?)", (pid, 'x' * 3000))
            conn.execute("INSERT INTO keyword_posts(board, keyword, post_id, matched_at) VALUES('dc:car_new1', '모델3', ?, ?)", (pid, stamp(days)))
            conn.execute("INSERT INTO read_posts(post_id, read_at) VALUES(?, ?)", (pid, stamp(days)))


def prune_beside_writer(rest):
    """정리가 도는 동안 다른 연결이 계속 저장함. (지운 글 수, 정리에 걸린 초, 저장이 가장 오래 기다린 초, 저장한 횟수). rest: 디스크가 느린 만큼"""
    plain, waits, done = storage._connect, [], threading.Event()

    def slow():
        conn = plain()
        conn.set_progress_handler(lambda: time.sleep(rest) or 0, 50)
        return conn

    def write():
        conn = sqlite3.connect(config.DB_FILE, timeout=30, isolation_level=None)
        while not done.is_set():
            began = time.time()
            conn.execute("INSERT OR REPLACE INTO meta VALUES('beside', '1')")
            waits.append(time.time() - began)
            time.sleep(.01)
        conn.close()
    writer = threading.Thread(target=write)
    writer.start()
    storage._connect = slow
    began = time.time()
    try:
        deleted = storage.prune_old_posts(180, 25)
    finally:
        took = time.time() - began
        storage._connect = plain
        done.set()
        writer.join()
    return deleted, took, max(waits), len(waits)


add_posts(1000, 4000, 1)
deleted, took, waited, writes = prune_beside_writer(.004)
assert deleted == 0 and took > .5 and waited < took / 3, (deleted, took, waited, writes)
print(f'PRUNE NOTHING OK (정리 {took:.1f}초, 저장이 가장 오래 기다린 시간 {waited:.2f}초)')
add_posts(10, 90, 300)       # 새 글보다 앞 번호이지만 나중에 연결돼 최근 25개는 남음
deleted, took, waited, writes = prune_beside_writer(.0005)
with storage._db() as conn:
    left = conn.execute("SELECT COUNT(*) FROM posts WHERE created_at < ?", (stamp(180),)).fetchone()[0]
    lost = conn.execute("SELECT COUNT(*) FROM read_posts WHERE post_id NOT IN (SELECT id FROM posts)").fetchone()[0]
    links = conn.execute("SELECT COUNT(*) FROM keyword_posts WHERE post_id NOT IN (SELECT id FROM posts)").fetchone()[0]
assert (deleted, left, lost, links) == (65, 25, 0, 0) and waited < took / 3, (deleted, left, lost, links, took, waited)
print(f'PRUNE CHUNKS OK (정리 {took:.1f}초, 저장이 가장 오래 기다린 시간 {waited:.2f}초)')
# 찾은 뒤 지우기 전에 보관함에 담은 글은 남음
with storage._db() as conn, conn:
    conn.execute("INSERT INTO saved_posts(post_id, saved_at) VALUES('dc-car_new1-90', ?)", (stamp(0),))
with storage._db() as conn:
    assert storage._delete_in_chunks(conn, "DELETE FROM posts WHERE id IN ({}) AND id NOT IN (SELECT post_id FROM saved_posts)", ['dc-car_new1-90', 'dc-car_new1-91']) == 1
assert storage.existing_post_ids(['dc-car_new1-90', 'dc-car_new1-91']) == {'dc-car_new1-90'}

# --- 6) 메모 알림: 보낼 것이 없으면 잠금을 잡지 않음 (다른 쪽이 쓰는 중이어도 실패하지 않음). 있으면 한 번만 돌려주고 지움
import memo
holder = sqlite3.connect(config.DB_FILE, isolation_level=None)
holder.execute('BEGIN IMMEDIATE')
wait, storage._busy_seconds = storage._busy_seconds, 0
assert memo.due() == []
holder.execute('ROLLBACK')
holder.close()
storage._busy_seconds = wait
with storage._db() as conn, conn:
    conn.execute("INSERT INTO memo_outbox(memo_id, user_ids, title, body, kind, created_at) VALUES(1, '[1]', '제목', '글', 'new', ?)", (stamp(0),))
assert [m['title'] for m in memo.due()] == ['제목'] and memo.due() == []
print('MEMO IDLE OK')

# --- 7) 오래 걸린 쓰기는 어디서 그랬는지 로그에 남음. 짧은 쓰기와 읽기는 남지 않음
debug = lambda: open(os.path.join(OUT, 'logs', 'debug.log'), encoding='utf-8').read()


def slow_save():
    with storage._db() as conn, conn:
        conn.execute("SELECT 1").fetchone()
        conn.execute("INSERT OR REPLACE INTO meta VALUES('slow', '1')")
        time.sleep(.3)


limit, storage.SLOW_WRITE_SECONDS = storage.SLOW_WRITE_SECONDS, .25
before = debug().count('쓰기가 오래 걸림')
storage.set_meta('quick', '1')
with storage._db() as conn, conn:
    conn.execute("SELECT 1").fetchone()
    time.sleep(.3)
assert debug().count('쓰기가 오래 걸림') == before
slow_save()
line = debug().strip().splitlines()[-1]
assert debug().count('쓰기가 오래 걸림') == before + 1 and 'test_db_lock.py slow_save' in line, line
storage.SLOW_WRITE_SECONDS = limit
assert storage.get_meta('slow') == '1'
print('SLOW WRITE LOG OK')

# --- 8) 유지 관리는 다시 켜져도 하루 한 번: 마치면 날짜를 적고, 하나라도 실패했으면 적지 않음
real, m.backup_db = m.backup_db, lambda *a: 1 / 0
with contextlib.redirect_stdout(io.StringIO()):
    m.run_daily_maintenance()
assert storage.get_meta(m.MAINTENANCE_META) is None
m.backup_db = real
m.run_daily_maintenance()
assert storage.get_meta(m.MAINTENANCE_META) == datetime.now().date().isoformat()
print('MAINTENANCE ONCE OK')
