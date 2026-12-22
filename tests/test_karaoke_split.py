"""노래 녹음 저절로 나누기 (karaoke_split·karaoke_auto, 앱 1.71의 SongSplit·SongMatch). 모두 만든 소리·숫자로:
· 700Hz 위 소리만 떨어지는 곳을 곡 사이로 (저음은 그대로여도), 짧은 간주·1분 안 되는 곡은 나누지 않음, 맨 앞·뒤 조용한 곳은 빼기만
· 사람이 누른 자리는 그대로 지키고 '아직 안 끝났어요'를 누른 사이는 나누지 않음
· 제목: 키가 다르고 늦게 시작해도 같은 곡, 다른 곡이면 안 넣음. 휴대폰이 넣은 제목은 다시 확인, 손으로 쓴 제목은 그대로
· 본인의 녹음하고만 견줌, 모르는 곡은 원래 관리자 녹음만 Gemini에 물음, 휴대폰에 보내는 견줄 곡
· 앱(자바) 계산이 서버와 같음. ffmpeg나 javac가 없으면 그쪽은 건너뜀"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT
import base64, json, shutil, struct, subprocess, tempfile, wave
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', ADMIN_PASSWORD='Secr3t!', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범')
import numpy as np
import storage, ledger, karaoke, karaoke_ai, karaoke_auto, karaoke_pitch, karaoke_split as K

rng = np.random.default_rng(7)


def sec(*parts):
    """(초, dB) 조각들 → 0.5초마다의 세기 (±3dB 흔들림)"""
    return np.concatenate([np.full(int(s * 2), float(db)) + rng.normal(0, 3, int(s * 2)) for s, db in parts])


def near(a, b, tol=3):
    return abs(a - b) <= tol


# ---- 곡 나누기: 기다림 20초 · 곡 200초 · 사이 30초 · 곡 180초 · 사이 25초 · 곡 150초 · 끝난 뒤 15초
LV = sec((20, 6), (200, 28), (30, 5), (180, 27), (25, 8), (150, 29), (15, 4))
DUR = len(LV) / 2
(quiet, lead), gaps, tail = K.split(LV)
assert quiet == 0 and near(lead, 20) and near(tail, 605) and len(gaps) == 2, (lead, gaps, tail)
assert near(gaps[0][0], 220) and near(gaps[0][1], 250) and near(gaps[1][0], 430) and near(gaps[1][1], 455), gaps
p = K.plan(LV, DUR)
assert p['found'] == 2 and p['starts'][0] == 0 and near(p['starts'][1], 246, 4) and near(p['starts'][2], 451, 4), p
assert [k for _, _, k in p['cuts']] == ['lead', 'gap', 'gap', 'tail'] and p['cuts'][0][0] == 0 and p['cuts'][-1][1] == DUR, p
for (a, b, kind), s in zip(p['cuts'][1:3], p['starts'][1:]):
    assert b == s and b - a > 15, p          # 사이를 뺀 바로 뒤가 새 곡
# 소리가 전체로 작거나 커도 같음 (기준은 녹음마다 따로)
for d in (-6, 6):
    assert len(K.split(LV + d)[1]) == 2, d
# 4초 조용한 간주 · 40초짜리 짧은 곡은 나누지 않음, 사이의 짧은 소리(점수)는 하나의 사이
assert K.split(sec((150, 28), (4, 5), (150, 28)))[1] == []
assert len(K.split(sec((150, 28), (20, 5), (40, 28), (12, 9), (150, 28)))[1]) == 1
g = K.split(sec((150, 28), (15, 5), (4, 26), (15, 5), (150, 28)))[1]
assert len(g) == 1 and near(g[0][0], 150) and near(g[0][1], 184), g
assert K.split([])[1] == [] and K.plan([], 0)['starts'] == [0.0]

# ---- 누른 자리: 사이 가까이면 경계는 누른 자리 (사이는 빼 둠), 노래 중이면 거기서도 나눔. 아직 안 끝났어요는 안 나눔
p = K.plan(LV, DUR, marks=[262.0, 330.0])
assert 262.0 in p['starts'] and 330.0 in p['starts'] and len(p['starts']) == 4 and p['found'] == 1, p
assert sum(k == 'gap' for _, _, k in p['cuts']) == 2, p
p = K.plan(LV, DUR, joins=[240.0])
assert len(p['starts']) == 2 and near(p['starts'][1], 451, 4) and sum(k == 'gap' for _, _, k in p['cuts']) == 1, p


# ---- 제목: 노래 (0.05초마다 음 × 10). 키 +3반음 · 20초 늦게 시작 · 흔들려도 같은 곡
def tune(seed, seconds=200):
    r = np.random.default_rng(seed)
    notes = np.repeat(r.integers(52, 68, seconds * 2), 10)      # 0.5초마다 다른 음
    v = np.where(np.repeat(r.random(seconds // 2) < .25, 40), 0, notes * 10)
    return v


def sing(v, key=0, late=0, seed=1):
    r = np.random.default_rng(seed)
    out = np.where(v > 0, v + key * 10 + r.normal(0, 1.5, len(v)).round(), 0)
    return [0] * int(late * 20) + out.astype(int).tolist()


A, B, C = tune(1), tune(2), tune(3)
sa, sb = K.slim(sing(A)), K.slim(sing(B))
again = K.slim(sing(A, 3, 20, 9))
assert len(sa) == len(A) // 5 and K.fit(again, sa) > 0.8 and K.fit(again, sb) < K.SAME, (K.fit(again, sa), K.fit(again, sb))
assert K.best(again, [('가', sb), ('나', sa)])[0] == '나' and K.best(again, []) == ('', 0.0)
assert K.slim([600, 0, 610, 620, 0]) == bytes([(610 - 360) // 2 + 1]) and K.slim([600, 0, 0, 0, 610]) == b'\0', '절반 넘게 음이 있어야'

# ---- DB: 녹음 만들기 → 나누기 → 제목
storage.init_db()
ledger.signup('예예', 'pw1234')
with storage._db() as conn:
    owner = next(iter(karaoke._owner_ids(conn)))
    yeye = conn.execute("SELECT id FROM ledger_users WHERE name = '예예'").fetchone()['id']
os.makedirs(karaoke.DIR, exist_ok=True)
serial = [0]


def session(user, duration, songs, pitch=None):
    serial[0] += 1
    with storage._db() as conn, conn:
        sid = conn.execute("INSERT INTO karaoke_sessions(user_id, client_id, kind, status, ext, size, duration, title, started_at, created_at, updated_at) "
                           "VALUES(?, ?, 'app', 'ready', 'aac', 1, ?, '', ?, ?, ?)",
                           (user, f'rec-test-{serial[0]:04d}', duration, f'2026-12-{serial[0]:02d} 20:00:00', '2026-12-01', '2026-12-01')).lastrowid
        conn.executemany("INSERT INTO karaoke_songs(session_id, start, title) VALUES(?, ?, ?)", [(sid, a, t) for a, t in songs])
    open(karaoke.audio_path(sid, 'aac'), 'wb').write(b'x')
    if pitch is not None:
        karaoke_pitch.write(karaoke.pitch_path(sid), {'ver': karaoke_pitch.VER, 'step': 0.05, 'v': [int(x) for x in pitch]})
    return sid


def info(sid):
    with storage._db() as conn:
        r = karaoke._session(conn, sid)
        return karaoke._songs(conn, sid, r['duration']), karaoke._cuts(conn, sid)


old = session(owner, 420, [(0, '가 노래'), (210, '나 노래')], sing(A) + [0] * 200 + sing(B))
theirs = session(yeye, 200, [(0, '남의 노래')], sing(C))
karaoke._ffmpeg = lambda: 'ffmpeg'
karaoke_split_levels, K.levels = K.levels, lambda ffmpeg, src: LV.tolist()
asked = []
karaoke_ai.ask_new = lambda sid, items, cuts, left: asked.append((sid, left))
queued = []
karaoke._queue_work = lambda sid, kind='process': queued.append((sid, kind))
# 새 녹음의 세 곡 = 나 노래(키 -2) · 예예가 부른 노래 · 가 노래(키 +1)
sung = [0] * 20 * 20 + sing(B, -2)[:4000] + [0] * 600 + sing(C, 0, 0, 5)[:3600] + [0] * 500 + sing(A, 1, 0, 6)[:3000] + [0] * 300


def fresh(user, params=None, songs=((0, ''),)):
    sid = session(user, DUR, songs, sung)
    if params:
        karaoke_auto.keep(sid, params)
    assert karaoke_auto.split(sid, karaoke.audio_path(sid, 'aac'), DUR)
    return sid


s1 = fresh(owner)
items, cuts = info(s1)
assert len(items) == 3 and [g['title'] for g in items] == ['', '', ''] and [c['label'] for c in cuts] == ['노래 시작 전', '곡 사이', '곡 사이', '노래 끝난 뒤'], (items, cuts)
assert karaoke_auto.view(s1) == {'found': 2, 'wait': True} and karaoke_auto.waiting() == [s1] and karaoke_auto.view(old) is None
assert karaoke_auto.split(s1, karaoke.audio_path(s1, 'aac'), DUR) and len(info(s1)[0]) == 3      # 다시 켜져 또 불러도 그대로
karaoke_auto.titles(s1)
assert [g['title'] for g in info(s1)[0]] == ['나 노래', '', '가 노래'], info(s1)[0]              # 가운데 곡은 예예만 부른 곡이라 모름
assert asked == [(s1, [1])] and (s1, 'export') in queued and karaoke_auto.view(s1)['wait'] is False and karaoke_auto.waiting() == []
asked.clear()
karaoke_auto.titles(s1)
assert asked == [], '한 번만'
karaoke_auto.titles(old)                                                                         # 예전 녹음은 건드리지 않음
assert [g['title'] for g in info(old)[0]] == ['가 노래', '나 노래'] and asked == []

# 예예의 녹음: 자기 노래만 알아봄, Gemini에는 안 물음
s2 = fresh(yeye)
karaoke_auto.titles(s2)
assert [g['title'] for g in info(s2)[0]] == ['', '남의 노래', ''] and asked == [], info(s2)[0]

# 예전 앱: 누른 자리(와 제목)는 그대로. 새 앱: 저절로 나눈 자리는 다시, 누른 자리는 그대로, 휴대폰이 넣은 제목은 확인해 바꿈
s3 = fresh(owner, songs=[(0, '직접 쓴 제목'), (262, '')])
items, _ = info(s3)
assert [g['start'] for g in items][:2] == [0, 262] and len(items) == 3 and items[0]['title'] == '직접 쓴 제목', items
karaoke_auto.titles(s3)
assert info(s3)[0][0]['title'] == '직접 쓴 제목' and info(s3)[0][2]['title'] == '가 노래'
with storage._db() as conn, conn:   # 다음 시험에서 견줄 곡이 되지 않게
    conn.execute("DELETE FROM karaoke_sessions WHERE id = ?", (s3,))
rec = {'auto': True, 'joins': [], 'songs': [{'at': 0, 'title': '가 노래', 'named': 'auto'}, {'at': 200, 'title': '내가 쓴 것', 'by': 'auto', 'named': 'hand'},
                                          {'at': 470.5, 'title': '', 'by': 'hand'}]}
s4 = fresh(owner, rec, [(0, '가 노래'), (200, '내가 쓴 것'), (470.5, '')])
items, _ = info(s4)
assert len(items) == 3 and items[2]['start'] == 470.5 and near(items[1]['start'], 246, 4) and [g['title'] for g in items] == ['가 노래', '내가 쓴 것', ''], items
karaoke_auto.titles(s4)
assert [g['title'] for g in info(s4)[0]] == ['나 노래', '내가 쓴 것', '가 노래'], info(s4)[0]
s5 = fresh(owner, {'auto': True, 'songs': [{'at': 0, 'title': ''}], 'joins': [240]})
assert len(info(s5)[0]) == 2
karaoke_auto.remove(s5)
assert karaoke_auto.view(s5) is None and not os.path.exists(karaoke_auto.rec_path(s5))
# 못 나누면(소리를 못 읽음) 그대로 두고 False → 예전 방식으로. 짧은 녹음은 나누지 않음
K.levels = lambda ffmpeg, src: []
s6 = session(owner, DUR, [(0, ''), (100, '')])
assert karaoke_auto.split(s6, karaoke.audio_path(s6, 'aac'), DUR) is False and len(info(s6)[0]) == 2 and karaoke_auto.view(s6) is None
s7 = session(owner, 60, [(0, '')])
assert karaoke_auto.split(s7, karaoke.audio_path(s7, 'aac'), 60) and len(info(s7)[0]) == 1 and info(s7)[1] == []

# ---- 휴대폰에 보내는 견줄 곡: 본인 것만, 같은 제목은 최근 것 몇 개만
d = karaoke_auto.phone_refs({'id': yeye, 'name': '예예'})
assert {s['t'] for s in d['songs']} == {'남의 노래'} and (d['step'], d['lo'], d['per']) == (0.25, 36.0, 5), d
d = karaoke_auto.phone_refs({'id': owner, 'name': '임기범', 'owner': True})
titles = [s['t'] for s in d['songs']]
assert '남의 노래' not in titles and max(titles.count(t) for t in titles) <= karaoke_auto.REFS_SAME, titles
assert base64.b64decode(next(s['v'] for s in d['songs'][::-1] if s['t'] == '가 노래'))[:100] == sa[:100]

# ---- 진짜 소리: 저음(옆방)은 계속 나고 700Hz 위 소리만 끊김 → 거기서 나눔
T = 16000
parts = [(100, 1), (20, 0), (100, 1), (10, 0)]
hiss, bass = [], []
for s, on in parts:
    n = np.random.default_rng(len(hiss)).normal(0, 1, s * T)
    hiss.append((np.diff(n, prepend=0)) * (0.03 if on else 0.0008))
x = np.concatenate(hiss)
x = (x + 0.2 * np.sin(2 * np.pi * 100 * np.arange(len(x)) / T)).astype(np.float32)
win, band = K._window(np)
direct = K._levels(np, x, win, band)
ff = shutil.which('ffmpeg')
if ff:
    path = os.path.join(tempfile.mkdtemp(), 'a.wav')
    with wave.open(path, 'wb') as w:
        w.setparams((1, 2, T, 0, 'NONE', ''))
        w.writeframes((x * 32767).astype('<i2').tobytes())
    got = np.array(karaoke_split_levels(ff, path))
    assert len(got) in (len(direct), len(direct) + 1) and np.abs(got[:len(direct)] - direct).max() < 0.5, np.abs(got[:len(direct)] - direct).max()   # 30초씩 읽어도 같음
g = K.split(direct)[1]
assert len(g) == 1 and near(g[0][0], 100) and near(g[0][1], 120), g

# ---- 앱(자바): 소리 → 세기, 실시간으로 곡 찾기, 제목 견주기가 서버와 같음
JAVA = r'''package kr.home.ledgernotify;
import java.io.*;
public class SplitCheck {
    static StringBuilder b;
    static SongSplit make() {
        b = new StringBuilder();
        return new SongSplit(new SongSplit.Listener() {
            public void song(int gen, double at, boolean first, boolean split) { b.append(first ? "F" : split ? "S" : "C").append(at).append(' '); }
            public void gap(int gen, double at) { b.append("G").append(at).append(' '); }
        });
    }
    public static void main(String[] a) throws Exception {
        DataInputStream in = new DataInputStream(new BufferedInputStream(System.in));
        while (true) {
            int mode = in.readInt();
            if (mode == 0) break;
            int n = in.readInt();
            if (mode == 1) {                       // 표본
                SongSplit s = make();
                for (int i = 0; i < n; i++) s.add(in.readFloat());
                System.out.println(b.toString() + s.seconds());
            } else if (mode == 2) {                // 세기. -1000: 여기서 나누기, -2000: 아직 안 끝났어요
                SongSplit s = make();
                for (int i = 0; i < n; i++) { float v = in.readFloat(); if (v == -1000) s.mark(); else if (v == -2000) s.resume(); else s.level(v); }
                System.out.println(b.toString() + s.phase() + " " + s.quietSeconds());
            } else if (mode == 3) {                // 견주기
                byte[] q = new byte[n]; in.readFully(q); byte[] r = new byte[in.readInt()]; in.readFully(r);
                System.out.println(SongMatch.fit(q, r));
            } else {                               // 줄이기
                short[] v = new short[n]; for (int i = 0; i < n; i++) v[i] = in.readShort();
                StringBuilder o = new StringBuilder(); for (byte x : SongMatch.slim(v)) o.append(x & 255).append(' ');
                System.out.println(o.toString().trim() + "/" + SongMatch.ready(SongMatch.slim(v), 0) + "/" + SongMatch.ready(SongMatch.slim(v), 5));
            }
        }
    }
}'''
bin_dir = os.path.join(os.environ.get('JAVA_HOME', ''), 'bin')
javac, java = (shutil.which(n) or shutil.which(n, path=bin_dir) for n in ('javac', 'java'))
if javac and java:
    tmp = tempfile.mkdtemp()
    open(os.path.join(tmp, 'SplitCheck.java'), 'w', encoding='utf-8').write(JAVA)
    src = os.path.join(ROOT, 'android', 'ledger-notify', 'app', 'src', 'main', 'java', 'kr', 'home', 'ledgernotify')
    c = subprocess.run([javac, '-encoding', 'UTF-8', '-d', tmp, os.path.join(tmp, 'SplitCheck.java'), os.path.join(src, 'SongSplit.java'),
                        os.path.join(src, 'SongMatch.java')], capture_output=True)
    assert c.returncode == 0, c.stderr.decode('utf-8', 'replace')
    f4 = lambda v: np.asarray(v, '>f4').tobytes()
    job = lambda mode, data, n: struct.pack('>ii', mode, n) + data
    pair = lambda q, r: struct.pack('>ii', 3, len(q)) + q + struct.pack('>i', len(r)) + r
    long_gap = np.concatenate([sec((150, 28), (30, 5)), [-2000], sec((20, 5), (100, 28), (20, 5), (100, 28))])
    hand = np.concatenate([sec((8, 5)), [-1000], sec((100, 28)), [-1000], sec((100, 28), (700, 5))])
    slow = sec((10, 3), (300, 17), (30, 2), (200, 17))          # 소리가 작게 녹음되는 휴대폰
    jobs = [job(1, f4(x), len(x)), job(2, f4(LV), len(LV)), job(2, f4(sec((150, 28), (8, 5), (150, 28))), 616), job(2, f4(long_gap), len(long_gap)),
            job(2, f4(hand), len(hand)), job(2, f4(slow), len(slow)),
            pair(again, sa), pair(again, sb), pair(sb[:300], sb), job(4, np.asarray(sing(A), '>i2').tobytes(), len(A)), job(4, np.zeros(9000, '>i2').tobytes(), 9000)]
    r = subprocess.run([java, '-cp', tmp, 'kr.home.ledgernotify.SplitCheck'], input=b''.join(jobs) + struct.pack('>i', 0), capture_output=True)
    assert r.returncode == 0, r.stderr.decode('utf-8', 'replace')
    out = r.stdout.decode().splitlines()
    ev = lambda line: [(e[0], float(e[1:])) for e in line.split() if e[0] in 'FSCG']
    e = ev(out[0])
    assert [k for k, _ in e] == ['F', 'G', 'S', 'G'] and near(e[0][1], 0, 8) and near(e[1][1], 100, 6) and near(e[2][1], 120, 6), out[0]
    e = ev(out[1])
    assert [k for k, _ in e] == ['F', 'G', 'S', 'G', 'S', 'G'], out[1]
    assert all(near(t, w, 7) for (_, t), w in zip(e, (20, 220, 250, 430, 455, 605))), out[1]
    assert 'S' not in [k for k, _ in ev(out[2])], out[2]                          # 8초 간주는 나누지 않음
    e = ev(out[3])                                                               # 아직 안 끝났어요 → 그 사이로는 안 나누고, 다음 사이에서 나눔
    assert [k for k, _ in e] == ['F', 'G', 'G', 'S'] and near(e[3][1], 320, 8), out[3]
    e = ev(out[4])                                                               # 누르면 첫 곡·새 곡, 그 뒤 10분 넘게 조용한 시간을 셈
    assert [k for k, _ in e] == ['G'] and near(e[0][1], 208, 7) and out[4].split()[-2] == '2' and float(out[4].split()[-1]) > 680, out[4]
    e = ev(out[5])
    assert [k for k, _ in e] == ['F', 'G', 'S'] and near(e[2][1], 340, 8), out[5]
    for line, (q, r_) in zip(out[6:9], ((again, sa), (again, sb), (sb[:300], sb))):
        assert abs(float(line) - K.fit(q, r_)) < 1e-9, (line, K.fit(q, r_))
    v, first, last = out[9].split('/')
    assert bytes(int(t) for t in v.split()) == sa and (first, last) == ('true', 'true'), out[9][-30:]
    assert out[10].endswith('/false/false')
print('OK test_karaoke_split', '(ffmpeg 없음)' if not ff else '', '(javac 없음)' if not javac else '')
