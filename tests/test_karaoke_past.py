"""같은 노래를 부른 예전 녹음과 음정 겹쳐 보기 (karaoke_past): 같은 노래로 볼 제목 · 시간·키 맞추기 · 빼낸 구간 · 먼저 부른 것만, 최근부터
· 다른 곡·너무 짧은 녹음은 뺌 · 폴더 녹음 · 남의 녹음은 안 보임 · 음정이 새로 계산되면 다시 맞춤 · 웹 주소의 권한"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import base64, json, random, socket, tempfile, threading, urllib.error, urllib.request
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범', KARAOKE_MUSIC_DIR='')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import karaoke, karaoke_past as P, karaoke_split, ledger, storage, web_server

storage.init_db()
ledger.people()
os.makedirs(karaoke.DIR, exist_ok=True)

# ---- 제목: 띄어쓰기·기호·괄호·끝 숫자는 안 봄
for a, b in [('소나기', '소나기4'), ('My Love', 'mylove 2'), ('별 (Live)3', '별'), ('끝사랑[키-2]', '끝 사랑'), ("Don't cry", 'dontcry')]:
    assert P._name(a) == P._name(b), (a, b, P._name(a), P._name(b))
assert P._name('8282') == '8282' and P._name('별') != P._name('별빛') and P._name('...') == '...'


# ---- 노래 만들기: 0.3~0.9초씩 음을 바꾸고 가끔 쉼 (음 × 10, 0.05초마다)
def tune(seed, seconds=100):
    rnd, out, m = random.Random(seed), [], 60
    while len(out) < seconds * 20:
        m = max(50, min(72, m + rnd.choice([-4, -3, -2, -1, 1, 2, 3, 4])))
        out += [m * 10] * rnd.randint(6, 18) + ([0] * rnd.randint(4, 14) if rnd.random() < .3 else [])
    return out[:seconds * 20]


def add(at, title, v, user=None, kind='app', cuts=(), start=0.0, status='ready'):
    """한 곡짜리 녹음 → 곡 id. start: 그 앞에 다른 소리가 있는 초"""
    with storage._db() as conn, conn:
        dur = len(v) * .05
        sid = conn.execute("INSERT INTO karaoke_sessions(client_id, user_id, started_at, duration, status, ext, kind, created_at, updated_at) VALUES(?, ?, ?, ?, ?, 'm4a', ?, ?, ?)",
                           (f'c{at}{title}{user}', user or ME['id'], at, dur, status, kind, at, at)).lastrowid
        if start:
            conn.execute("INSERT INTO karaoke_songs(session_id, start, title) VALUES(?, 0, '')", (sid,))
        g = conn.execute("INSERT INTO karaoke_songs(session_id, start, title, file, dur) VALUES(?, ?, ?, ?, ?)", (sid, start, title, 'x.wav' if kind == 'folder' else '', dur)).lastrowid
        for a, b in cuts:
            conn.execute("INSERT INTO karaoke_cuts(session_id, start, end) VALUES(?, ?, ?)", (sid, a, b))
    path = karaoke.song_pitch_path(g) if kind == 'folder' else karaoke.pitch_path(sid)
    with open(path, 'w') as f:
        json.dump({'step': .05, 'v': v}, f)
    return g


def line(t, d):
    return [(x - 1) / d['per'] + d['lo'] if x else None for x in base64.b64decode(t['v'])]


def same(t, d, v, near=.11):
    """맞춘 줄이 이번 곡과 같은 음인 비율 (둘 다 음이 있는 자리)"""
    both = [(a, b / 10) for a, b in zip(line(t, d), v) if a and b]
    assert len(both) > 800, len(both)
    return sum(abs(a - b) <= near for a, b in both) / len(both)


with storage._db() as conn, conn:
    ME = {'id': conn.execute("SELECT id FROM ledger_users WHERE name = '임기범'").fetchone()['id'], 'owner': True}
    YOU = {'id': conn.execute("INSERT INTO ledger_users(name, token, created_at) VALUES('다른 사람', 'x', '2026-01-01')").lastrowid
           if 'token' in [r['name'] for r in conn.execute('PRAGMA table_info(ledger_users)')] else 999, 'owner': False}

A, B = tune(1), tune(2)
late = add('2026-10-01 20:00:00', '소나기', [0] * 100 + A)                                   # 5초 늦게 시작
high = add('2026-10-08 20:00:00', '소나기2', [x and x + 20 for x in A[60:]])                 # 3초 뒤부터, 두 키 높게
cutm = add('2026-10-15 20:00:00', '소나기 (연습)', A[:800] + [600] * 200 + A[800:], cuts=[(40, 50)])   # 가운데 10초를 빼낸 녹음
wrong = add('2026-10-20 20:00:00', '소나기3', B)                                             # 제목만 같은 다른 곡
short = add('2026-10-21 20:00:00', '소나기4', A[:400])                                       # 20초뿐
fold = add('2026-10-22 20:00:00', '소나기5', A, kind='folder')
other = add('2026-10-23 20:00:00', '소나기', A, user=YOU['id'])                              # 남의 녹음
part = add('2026-10-24 20:00:00', '소나기', A, status='uploading')
now = add('2026-11-01 20:00:00', '소 나기6', tune(3, 30) + A, start=30.0)                    # 녹음의 둘째 곡
after = add('2026-11-02 20:00:00', '소나기7', A)
none = add('2026-11-03 20:00:00', '', A)

d = P.past(now, ME)
got = {t['id']: t for t in d['takes']}
assert [t['id'] for t in d['takes']] == [fold, cutm, high, late], ([t['id'] for t in d['takes']], fold, cutm, high, late)   # 최근부터, 뒤에 부른 것·다른 곡·짧은 것·남의 것 없음
assert [(got[g]['lag'], got[g]['key']) for g in (late, high, cutm, fold)] == [(-5.0, 0), (3.0, -2), (0.0, 0), (0.0, 0)], [(t['id'], t['lag'], t['key']) for t in d['takes']]
for g in (late, high, cutm, fold):
    assert same(got[g], d, A) > .98 and len(line(got[g], d)) == len(A), (g, same(got[g], d, A))
assert got[cutm]['segs'] == [(0.0, 40.0), (50.0, 110.0)] and got[cutm]['src'].startswith('/api/ledger/karaoke/audio/'), got[cutm]['segs']
assert got[fold]['src'] == f'/api/ledger/karaoke/file/{fold}' and got[fold]['segs'] == [(0.0, 100.0)]
assert P.past(late, ME)['takes'] == [] and P.past(none, ME)['takes'] == [], '처음 부른 곡·제목 없는 곡'
assert [t['id'] for t in P.past(high, ME)['takes']] == [late]
print('  제목·시간·키·빼낸 구간 맞음')

# 이번 곡에 빼낸 구간이 있으면 그 시간은 뺀 줄
held = add('2026-11-05 20:00:00', '소나기8', A[:600] + [0] * 100 + A[600:], cuts=[(30, 35)])
t = P.past(held, ME)
assert t['takes'][0]['id'] == after and t['takes'][0]['lag'] == 0 and len(line(t['takes'][0], t)) == len(A) and same(t['takes'][0], t, A) > .98

# 음정이 새로 계산되면(파일이 바뀌면) 다시 맞춤 · 견줄 수 있는 것이 많아도 TAKES까지
with storage._db() as conn:
    sid = conn.execute('SELECT session_id FROM karaoke_songs WHERE id = ?', (wrong,)).fetchone()['session_id']
with open(karaoke.pitch_hq_path(sid), 'w') as f:
    json.dump({'step': .05, 'by': 'pc', 'v': A}, f)
assert wrong in [t['id'] for t in P.past(now, ME)['takes']]
many = [add(f'2026-12-{k + 1:02d} 20:00:00', '소나기', A) for k in range(P.TAKES + 2)]
assert [t['id'] for t in P.past(many[-1], ME)['takes']] == many[:-1][::-1][:P.TAKES]

# ---- match: 밀기·키의 방향 (q의 k칸 = r의 (k - 밀기)칸, q = r + 키), fit은 그대로
q, r = karaoke_split.slim(A), karaoke_split.slim([0] * 200 + [x and x - 30 for x in A])
p, lag, key = karaoke_split.match(q, r)
assert p > .99 and (lag, key) == (-40, 3) and karaoke_split.fit(q, r) == p and karaoke_split.match(q, b'') == (0.0, 0, 0), (p, lag, key)

# ---- 웹 주소: 자기 녹음만
srv = web_server.ThreadedHTTPServer(('127.0.0.1', 0), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{srv.server_address[1]}/api/ledger/karaoke/past?id='


def get(song, key=None):
    req = urllib.request.Request(BASE + str(song), headers={'Cookie': f'ledger_session={key}; board_session={key}'} if key else {})
    try:
        with urllib.request.urlopen(req, timeout=20) as res:
            return res.status, json.loads(res.read())
    except urllib.error.HTTPError as e:
        return e.code, None


key = common.owner_login()
status, body = get(now, key)
assert status == 200 and [t['id'] for t in body['takes']][-1] == late and 'v' in body['takes'][0], (status, body and body.get('takes'))
assert get(now)[0] in (401, 403) and get(other, key)[0] == 404 and get(99999, key)[0] == 404, (get(now)[0], get(other, key)[0], get(99999, key)[0])
srv.shutdown()
print('예전 녹음과 맞추기: 모두 통과')
