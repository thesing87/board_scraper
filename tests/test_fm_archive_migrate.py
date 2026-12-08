"""에펨 보관함 1.11.2: 예전에 FM키워드 검색에서 보관해 그 FM키워드에 연결했던 글을 키워드에서 떼어 원래 게시판(그 FM키워드의 게시판)으로.
예전 에펨코리아 수집 키워드와 같은 (게시판, 키워드)여도 보관할 때 처음 저장된 글이면 뗌. 수집해 둔 글을 나중에 보관한 것과
보관하지 않은 글은 그대로. 게시판 이름이 없으면 카테고리 이름, 없으면 mid"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import tempfile
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage

storage.init_db()
B = 'dc:car_new1'
storage.add_category(B)
storage.set_category_checked(B, True, page_name='자동차 갤러리')
GID, _ = storage.save_group(None, '자동차', [{'board': B, 'keyword': '차'}],
                            fm_links=[{'board': 'car', 'keyword': '투싼'}, {'board': 'zzz_board', 'keyword': '쏘렌토'},
                                      {'board': 'car', 'keyword': '싼타페'}])
# 예전 에펨코리아 수집 키워드 (수집은 꺼졌지만 표에 남아 있음)
with storage._db() as conn, conn:
    conn.execute("INSERT OR IGNORE INTO keywords(board, keyword) VALUES('car', '싼타페')")


def post(no, title):
    return {'id': str(no), 'title': title, 'author': 'a', 'date': '', 'views': '1', 'votes': '1', 'comment_count': '0',
            'link': f'https://www.fmkorea.com/{no}', 'content': ['<p>본문</p>'], 'videos': [], 'comments': []}


# 예전 방식: 글을 저장하고 FM키워드에 연결, 보관함에 담음 (1.11.1까지의 save_fm_archive)
with storage._db() as conn, conn:
    for no, board, keyword, saved in ((101, 'car', '투싼', True), (102, 'zzz_board', '쏘렌토', True), (103, 'car', '투싼', False)):
        storage._upsert_post(conn, post(no, f'글 {no}'))
        storage._link_keyword_post(conn, board, keyword, str(no), False)
        if saved:
            conn.execute("INSERT INTO saved_posts(post_id, saved_at) VALUES(?, ?)", (str(no), f'2026-12-0{no - 100} 10:00:00'))
    # 105: 보관할 때 처음 저장된 글 (만든 시각 = 보관 시각), 106: 예전에 수집해 둔 글을 나중에 보관
    for no, created, saved in ((105, '2026-12-09 00:23:42', '2026-12-09 00:23:42'), (106, '2026-11-01 10:00:00', '2026-12-09 00:30:00')):
        storage._upsert_post(conn, post(no, f'글 {no}'))
        conn.execute("UPDATE posts SET created_at = ? WHERE id = ?", (created, str(no)))
        storage._link_keyword_post(conn, 'car', '싼타페', str(no), False)
        conn.execute("INSERT INTO saved_posts(post_id, saved_at) VALUES(?, ?)", (str(no), saved))
    conn.execute("DELETE FROM meta WHERE key = 'fm_archive_off_keywords2'")
    storage._migrate_fm_archive_off_keywords(conn)

with storage._db() as conn:
    links = {r[0] for r in conn.execute("SELECT post_id FROM keyword_posts")}
    archived = {r['post_id']: r['mid'] for r in conn.execute("SELECT post_id, mid FROM fm_archived")}
assert links == {'103', '106'}, links              # 보관하지 않은 글, 수집해 둔 뒤 보관한 글은 그대로
assert archived == {'101': 'car', '102': 'zzz_board', '105': 'car'}, archived
saved_in_board = [p['id'] for p in storage.query_all_posts(0, 10, group_id=GID, saved_only=True)[1]]
assert saved_in_board == ['106'], saved_in_board   # 키워드 게시판 보관함에는 수집해 둔 뒤 보관한 글만
names = {b['key']: b['name'] for b in storage.fm_saved_summary()['boards']}
assert names['zzz_board'] == 'zzz_board', names    # 이름을 모르는 게시판은 mid
assert names['car'] == storage.category_names().get('car', 'car'), names
# 같은 게시판의 글을 이름과 함께 보관하면 그 이름으로
storage.save_fm_archive(post(104, '글 104'), 'car', '자동차')
assert {b['key']: b['name'] for b in storage.fm_saved_summary()['boards']}['car'] == '자동차'
# 다시 돌려도 그대로 (1회)
with storage._db() as conn, conn:
    storage._migrate_fm_archive_off_keywords(conn)
print('FM ARCHIVE MIGRATE OK')
