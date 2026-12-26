"""다른 디스크 백업 (deploy/backup_nas.sh): 임시 폴더에 프로젝트와 백업 폴더를 만들고 실제 스크립트를 실행. 날짜(date)만 가짜.
- 오늘 DB 백업이 생기면 한 번 복사하고, 같은 날 다시 부르면 아무것도 하지 않음. 바뀌지 않은 파일은 전날 것과 하드링크
- 원본에서 지운 사진도 전날 백업에는 남음. 최근 며칠치만 남기고, 백업 폴더의 다른 파일은 건드리지 않음
- DB가 깨졌거나, 아침까지 오늘 DB 백업이 없거나, 백업 폴더나 원본 폴더가 사라지면 실패. 반쪽 날짜 폴더를 남기지 않음
- auto_update.sh에서: 실패는 하루 한 번만 기록·알림, 1시간 뒤 다시, 되면 기록
sh·rsync가 없는 곳(윈도우 PC 등)에서는 건너뜀"""
import os, sys, shutil, sqlite3, subprocess, tempfile, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SH, GIT = shutil.which('sh'), shutil.which('git')
if not SH or not GIT or not shutil.which('rsync') or os.name == 'nt':
    print('SKIP: sh·git·rsync가 없어 건너뜀')
    sys.exit(0)

tmp = tempfile.mkdtemp()
project, dest, songs, stubs = (os.path.join(tmp, n) for n in ('project', 'backup', '노래 녹음', 'stubs'))
for d in (os.path.join(project, 'deploy'), dest, songs, stubs):
    os.makedirs(d)
told = os.path.join(tmp, 'told')
env = dict(os.environ, PATH=stubs + os.pathsep + os.environ.get('PATH', ''), HOME=tmp, TOLD=told, NAS_BACKUP_KEEP='3', HOUR='00',
           GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@t', GIT_COMMITTER_NAME='t', GIT_COMMITTER_EMAIL='t@t')


def stub(name, body):
    p = os.path.join(stubs, name)
    with open(p, 'w', newline='\n') as f:
        f.write('#!/bin/sh\n' + body)
    os.chmod(p, 0o755)


stub('date', f'case "$1" in +%Y%m%d) echo "$DAY" ;; +%H) echo "$HOUR" ;; *) exec {shutil.which("date")} "$@" ;; esac\n')
stub('id', 'case "$1" in -u) echo 1026 ;; *) echo tester ;; esac\n')
stub('sudo', 'case "$*" in *notify.py*) cat >> "$TOLD"; echo "=====" >> "$TOLD" ;; esac\nexit 0\n')
if shutil.which('sudo', path=env['PATH']) != os.path.join(stubs, 'sudo'):
    shutil.rmtree(tmp, ignore_errors=True)
    sys.exit(f'{tmp}에서는 실행이 막혀 있어 시험할 수 없음. TMPDIR을 다른 폴더로 정해 다시 실행')
for name in ('backup_nas.sh', 'auto_update.sh', 'update.sh', 'notify.sh'):
    shutil.copy(os.path.join(ROOT, 'deploy', name), os.path.join(project, 'deploy', name))


def put(base, name, text):
    p = os.path.join(base, name)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8') as f:
        f.write(text)
    return p


def db(day, entries):
    """수집기가 만든 것 같은 그날의 DB 백업 (진짜처럼 WAL)"""
    p = os.path.join(project, 'output', 'backups', f'board-{day}.db')
    os.makedirs(os.path.dirname(p), exist_ok=True)
    conn = sqlite3.connect(p)
    conn.execute('PRAGMA journal_mode = WAL')
    conn.execute('CREATE TABLE ledger_entries(id INTEGER PRIMARY KEY)')
    conn.executemany('INSERT INTO ledger_entries VALUES(?)', [(i,) for i in range(entries)])
    conn.commit()
    conn.close()
    return p


def backup(day, script='backup_nas.sh', **extra):
    p = subprocess.run([SH, os.path.join(project, 'deploy', script)], env=dict(env, DAY=day, **extra), capture_output=True, text=True, encoding='utf-8')
    return p.returncode, (p.stdout + p.stderr).strip()


def inode(*parts):
    return os.stat(os.path.join(dest, *parts)).st_ino


conf = f'COMPOSE_HTTP_TIMEOUT=300\nKARAOKE_MUSIC_HOST_DIR={songs}\nNAS_BACKUP_DIR='
photo = put(project, 'output/ledger_photos/1.jpg', '사진 하나')
put(project, 'output/ledger_photos/@eaDir/1.jpg', '시놀로지 썸네일')
put(project, 'output/karaoke/1/pitch.json', '{}')
put(songs, '2026-12-26 좋은 날.m4a', '노래')
put(dest, '사용자 메모.txt', '남의 파일')

# 1) 폴더를 정하지 않았으면 아무것도 안 함. 오늘 DB 백업이 아직 없으면 밤에는 조용히 기다리고, 아침 6시부터는 실패
put(project, 'compose.env', conf + '\n')
assert backup('20261226') == (0, ''), backup('20261226')
put(project, 'compose.env', conf + dest + '\n')
assert backup('20261226') == (0, '')
code, out = backup('20261226', HOUR='08')
assert code == 1 and '아직 만들어지지 않음' in out, out

# 2) 첫 백업: DB·사진·노래. 원본 DB 백업 곁에 새 파일을 만들지 않음. 다른 계정은 볼 수 없음
db('20261226', 5)
code, out = backup('20261226')
assert code == 0 and '가계부 기록 5건' in out and '파일 4개' in out and '1일치' in out, out
day1 = os.path.join(dest, '20261226')
assert sorted(os.listdir(day1)) == ['board.db', 'karaoke', 'ledger_photos', 'songs'], os.listdir(day1)
assert os.listdir(os.path.join(day1, 'ledger_photos')) == ['1.jpg'] and os.listdir(os.path.join(day1, 'songs')) == ['2026-12-26 좋은 날.m4a']
assert os.listdir(os.path.join(project, 'output', 'backups')) == ['board-20261226.db']
# 시놀로지 공유 폴더 안에서는 권한이 위 폴더에서 내려와 umask가 듣지 않음 (진짜 백업 폴더는 공유 폴더가 아님)
probe = os.path.join(tmp, 'probe')
os.mkdir(probe, 0o700)
if os.stat(probe).st_mode & 0o077 == 0:
    assert os.stat(day1).st_mode & 0o077 == 0
else:
    print('(이 폴더에서는 권한을 볼 수 없어 그 확인만 건너뜀)')
assert sqlite3.connect(os.path.join(day1, 'board.db')).execute('SELECT COUNT(*) FROM ledger_entries').fetchone() == (5,)
assert backup('20261226') == (0, ''), '같은 날 두 번 함'

# 3) 다음 날: 그대로인 파일은 하드링크, 바뀐 파일은 새로, 지운 사진은 전날 백업에 남음
put(project, 'output/ledger_photos/2.jpg', '사진 둘')
put(project, 'output/karaoke/1/pitch.json', '{"새": 1}')
os.remove(photo)
db('20261227', 6)
code, out = backup('20261227')
assert code == 0 and '기록 6건' in out and '2일치' in out, out
song = os.path.join('songs', '2026-12-26 좋은 날.m4a')
assert inode('20261226', song) == inode('20261227', song), '바뀌지 않은 노래를 또 복사함'
assert inode('20261226', 'karaoke/1/pitch.json') != inode('20261227', 'karaoke/1/pitch.json')
with open(os.path.join(day1, 'karaoke/1/pitch.json'), encoding='utf-8') as f:
    assert f.read() == '{}', '전날 백업의 내용이 바뀜'
assert os.listdir(os.path.join(dest, '20261227', 'ledger_photos')) == ['2.jpg'] and os.path.exists(os.path.join(day1, 'ledger_photos', '1.jpg'))

# 4) 깨진 DB: 실패하고 날짜 폴더를 만들지 않음. 고쳐지면 남은 반쪽을 치우고 다시 함
broken = db('20261228', 3000)
whole = open(broken, 'rb').read()
with open(broken, 'wb') as f:
    f.write(whole[:4096] + b'\x5a' * 8192 + whole[12288:])
code, out = backup('20261228')
assert code == 1 and '복사한 DB가 열리지 않음' in out, out
assert not os.path.exists(os.path.join(dest, '20261228'))
with open(broken, 'wb') as f:
    f.write(whole)
assert backup('20261228')[0] == 0 and not [n for n in os.listdir(dest) if n.startswith('.part')]

# 5) 최근 3일치만 남김. 백업 폴더의 다른 파일은 그대로
db('20261229', 7)
code, out = backup('20261229')
assert code == 0 and '3일치' in out, out
assert sorted(os.listdir(dest)) == ['20261227', '20261228', '20261229', '사용자 메모.txt'], os.listdir(dest)

# 6) 어제까지 있던 원본 폴더가 사라졌거나(디스크가 빠짐) 백업 폴더가 없으면 실패
db('20261230', 8)
os.rename(songs, songs + '-')
code, out = backup('20261230')
assert code == 1 and '폴더가 없음' in out and not os.path.exists(os.path.join(dest, '20261230')), out
os.rename(songs + '-', songs)
os.rename(dest, dest + '-')
code, out = backup('20261230')
assert code == 1 and '백업 폴더' in out and not os.path.exists(dest), out

# 7) auto_update.sh에서: 실패는 기록·알림이 하루 한 번, 1시간 안에는 다시 하지 않음. 되면 기록하고 조용해짐
def git(*args):
    return subprocess.run([GIT, *args], cwd=project, env=env, check=True, capture_output=True, text=True).stdout.strip()


def log():
    p = os.path.join(project, 'auto_update.log')
    return open(p, encoding='utf-8').read() if os.path.exists(p) else ''


shutil.copy(os.path.join(ROOT, '.gitignore'), os.path.join(project, '.gitignore'))
git('init', '-q', '-b', 'main')
git('add', '-A')
git('commit', '-qm', '처음')
git('clone', '-q', '--bare', project, os.path.join(tmp, 'origin.git'))
git('remote', 'add', 'origin', os.path.join(tmp, 'origin.git'))
state = os.path.join(project, '.nas_backup_failed')
auto = lambda: backup('20261230', 'auto_update.sh')[0]
assert auto() == 0 and log().count('[백업] 실패') == 1 and '백업 폴더' in log(), log()
assert open(told, encoding='utf-8').read().count('=====') == 1
os.rename(dest + '-', dest)
assert auto() == 0 and not os.path.exists(os.path.join(dest, '20261230')), '1시간 안에 다시 함'
os.rename(dest, dest + '-')
put(project, '.nas_backup_failed', f'20261230 {int(time.time()) - 3601}\n')
assert auto() == 0 and log().count('[백업] 실패') == 1, '같은 날 두 번 기록함'
os.rename(dest + '-', dest)
put(project, '.nas_backup_failed', f'20261230 {int(time.time()) - 3601}\n')
assert auto() == 0 and '[백업] ' + os.path.join(dest, '20261230') in log() and not os.path.exists(state), log()
before = log()
assert auto() == 0 and log() == before and open(told, encoding='utf-8').read().count('=====') == 1
assert git('status', '--porcelain') == '', git('status', '--porcelain')

shutil.rmtree(tmp, ignore_errors=True)
print('OK: 다른 디스크 백업 7가지 상황')
