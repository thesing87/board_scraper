"""NAS 배포 뒤 확인·되돌리기 (deploy/update.sh): 임시 폴더에 GitHub 역할의 저장소와 NAS 프로젝트 폴더를 만들고
실제 auto_update.sh·update.sh·deploy_remote.sh·notify.sh를 그대로 실행. docker·docker-compose·curl만 가짜.
가짜 컨테이너는 다시 켜질 때의 코드(app/a.txt의 낱말)를 기억해 그대로 행동함: 되돌린 뒤 정말 다시 켰는지까지 봄.
- 정상 배포는 그대로 끝나고 알림이 없음. 화면 파일만 바뀌면 재시작도 기다림도 없음. 늦게 열리는 웹은 기다려 줌
- 웹이 죽거나, 켜졌는데 답하지 않거나, 작업기만 죽어도 이전 버전으로 되돌리고 한 번 알림. 그 커밋은 다시 받지 않음
- 고친 커밋이 오면 다시 배포
- 새 이미지가 문제면 다시 빌드하지 않고 직전 이미지로 돌아감
- 배포 전부터 열리지 않던 사이트는 되돌리지 않고, 1시간마다 다시 실패해도 알림은 한 번
sh·git이 없는 곳(윈도우 PC 등)에서는 건너뜀"""
import os, sys, shutil, subprocess, tempfile, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SH, GIT = shutil.which('sh'), shutil.which('git')
if not SH or not GIT or os.name == 'nt':
    print('SKIP: sh·git이 없어 건너뜀')
    sys.exit(0)

tmp = tempfile.mkdtemp()
origin, seed, nas, stubs, fake = (os.path.join(tmp, n) for n in ('origin.git', 'seed', 'nas', 'stubs', 'fake'))
os.makedirs(stubs)
os.makedirs(fake)
env = dict(os.environ, GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@t', GIT_COMMITTER_NAME='t', GIT_COMMITTER_EMAIL='t@t',
           HOME=tmp, PATH=stubs + os.pathsep + os.environ.get('PATH', ''), FAKE=fake, NAS=nas,
           LOCK_WAIT='20', UP_WAIT='6', UP_STEADY='1', UP_EVERY='1')
env.pop('GIT_SSH_COMMAND', None)
SERVICES = ['fmkorea-scraper', 'fmkorea-web', 'fmkorea-convert', 'fmkorea-pitch']


def stub(name, body, head='#!/bin/sh\n'):
    p = os.path.join(stubs, name)
    with open(p, 'w', newline='\n', encoding='utf-8') as f:
        f.write(head + body)
    os.chmod(p, 0o755)


stub('id', 'case "$1" in -u) echo 1026 ;; *) echo tester ;; esac\n')
stub('sleep', 'exec /bin/sleep 0.2\n')
stub('curl', '[ "$(cat "$FAKE/answer" 2>/dev/null)" = no ] && exit 22\n'
             'if [ -s "$FAKE/slow" ]; then sed -i 1d "$FAKE/slow"; exit 7; fi\n'
             'case "$(cat "$FAKE/code.fmkorea-web")" in dead|mute) exit 7 ;; esac\necho \'{"success": true}\'\n')
# 가짜 sudo: docker·docker-compose 흉내. code.이름 = 그 컨테이너가 켜질 때의 코드, dead면 볼 때마다 다시 켜진 것처럼
stub('sudo', r'''
import os, sys
F, NAS = os.environ['FAKE'], os.environ['NAS']
S = ['fmkorea-scraper', 'fmkorea-web', 'fmkorea-convert', 'fmkorea-pitch']
a = [x for x in sys.argv[1:] if x != '-n']
def rd(n):
    p = os.path.join(F, n)
    return open(p, encoding='utf-8').read().strip() if os.path.exists(p) else ''
def wr(n, v):
    open(os.path.join(F, n), 'w', encoding='utf-8').write(str(v))
def note(v):
    open(os.path.join(F, 'calls'), 'a', encoding='utf-8').write(v + '\n')
def tick():
    wr('clock', int(rd('clock') or 0) + 1); return rd('clock')
def start(s):
    word = open(os.path.join(NAS, 'app', 'a.txt'), encoding='utf-8').read().split()
    code = word[0]
    if code == 'worker':
        code = 'dead' if s == 'fmkorea-pitch' else 'ok'
    if code == 'badimage':
        code = 'dead' if rd('tag.local') != 'image0' else 'ok'
    wr('code.' + s, code); wr('at.' + s, tick()); wr('image.' + s, rd('tag.local'))
tool = os.path.basename(a[0]) if a else ''
a = a[1:]
if tool == 'docker-compose':
    if a[:1] == ['--env-file']:
        a = a[2:]
    if a[:2] == ['up', '-d']:
        if '--build' in a:
            note('build'); wr('tag.local', 'image' + tick())
        for s in S:
            if rd('image.' + s) != rd('tag.local'):
                wr('cid.' + s, tick()); start(s); note('new ' + s)
    elif a[:1] == ['restart']:
        start(a[1]); note('restart ' + a[1])
elif tool == 'docker':
    if a[0] == 'inspect':
        s, dead = a[3], rd('code.' + a[3]) == 'dead'
        if dead:
            wr('at.' + s, tick())
        print(a[2].replace('{{.State.Status}}', 'running').replace('{{.State.StartedAt}}', 'T' + rd('at.' + s))
              .replace('{{.RestartCount}}', '4' if dead else '0'))
    elif a[:2] == ['image', 'inspect']:
        tag = a[2].split(':')[1] if a[2].startswith('fmkorea-scraper:') else ''
        sys.exit(0 if tag and rd('tag.' + tag) else 1)
    elif a[0] == 'tag':
        wr('tag.' + a[2].split(':')[1], rd('tag.' + a[1].split(':')[1])); note('tag ' + a[2])
    elif a[0] == 'ps':
        name = a[-1].replace('name=^', '').rstrip('$')
        if name in S:
            print(rd('cid.' + name))
    elif a[0] == 'exec' and a[-1].endswith('notify.py'):
        open(os.path.join(F, 'told'), 'a', encoding='utf-8').write(sys.stdin.buffer.read().decode('utf-8') + '\n=====\n')
''', f'#!{sys.executable}\n')
for name in ('sudo', 'curl'):   # 임시 폴더에서 실행이 막혀 있으면 진짜가 불리므로 아무것도 하지 않고 멈춤
    if shutil.which(name, path=env['PATH']) != os.path.join(stubs, name):
        shutil.rmtree(tmp, ignore_errors=True)
        sys.exit(f'{tmp}에서는 실행이 막혀 있어 시험할 수 없음. TMPDIR을 다른 폴더로 정해 다시 실행')


def git(cwd, *args):
    return subprocess.run([GIT, *args], cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout.strip()


def commit(msg):
    git(seed, 'add', '-A')
    git(seed, 'commit', '-qm', msg)
    git(seed, 'push', '-q', 'origin', 'main')
    return git(seed, 'rev-parse', 'HEAD')


def read(base, name):
    p = os.path.join(base, name)
    if not os.path.exists(p):
        return ''
    with open(p, encoding='utf-8') as f:
        return f.read().strip()


def write(base, name, text):
    with open(os.path.join(base, name), 'w', encoding='utf-8') as f:
        f.write(text)


def told():
    return [t.strip() for t in read(fake, 'told').split('=====') if t.strip()]


def run(cmd='auto_update.sh', *args, **extra):
    """배포 한 번. (종료 코드, 그동안 docker에 시킨 일, 새 알림)"""
    calls, n = read(fake, 'calls').splitlines(), len(told())
    p = subprocess.run([SH, os.path.join(nas, 'deploy', cmd), *args], env=dict(env, **extra), capture_output=True, text=True, encoding='utf-8')
    run.out = p.stdout + p.stderr + read(nas, 'auto_update.log')
    return p.returncode, read(fake, 'calls').splitlines()[len(calls):], told()[n:]


def codes():
    return {s: read(fake, 'code.' + s) for s in SERVICES}


git(tmp, 'init', '-q', '--bare', '-b', 'main', origin)
git(tmp, 'clone', '-q', origin, seed)
git(seed, 'checkout', '-q', '-b', 'main')
os.makedirs(os.path.join(seed, 'deploy'))
for name in ('auto_update.sh', 'update.sh', 'deploy_remote.sh', 'notify.sh', 'notify.py', 'backup_nas.sh'):
    shutil.copy(os.path.join(ROOT, 'deploy', name), os.path.join(seed, 'deploy', name))
for name in ('.gitignore', 'docker-compose.yml'):
    shutil.copy(os.path.join(ROOT, name), os.path.join(seed, name))
write(seed, 'Dockerfile', 'FROM x\n')
write(seed, 'requirements.txt', 'a==1\n')
os.makedirs(os.path.join(seed, 'app', 'static'))
write(seed, 'app/a.txt', 'ok 1\n')
good = commit('처음')
git(tmp, 'clone', '-q', origin, nas)
write(nas, '.env', '')
write(fake, 'tag.local', 'image0')
subprocess.run([SH, '-c', 'cat Dockerfile requirements.txt | md5sum | cut -d" " -f1 > .build_hash'], cwd=nas, check=True)
for s in SERVICES:
    for k, v in (('code', 'ok'), ('at', '0'), ('image', 'image0'), ('cid', '1')):
        write(fake, f'{k}.{s}', v)


def app(msg, text, path='app/a.txt', more=()):
    write(seed, path, text + '\n')
    for p, t in more:
        write(seed, p, t + '\n')
    return commit(msg)


# 1) 처음은 기준만 남김. 정상 커밋은 배포되고 알림 없음
assert run() == (0, [], [])
good = app('둘째', 'ok 2')
code, calls, new = run()
assert code == 0 and calls == ['restart fmkorea-scraper', 'restart fmkorea-web'] and new == [], (code, calls, new, run.out)
assert read(nas, '.deployed_commit') == good and '[확인] 웹이 답하고' in run.out

# 2) 화면 파일만: 재시작 없이 바로 끝
good = app('화면만', 'x', 'app/static/x.js')
began = time.time()
assert run(UP_STEADY='60', UP_WAIT='90') == (0, [], []) and time.time() - began < 15, run.out
assert read(nas, '.deployed_commit') == good

# 3) 웹이 늦게 열림: 기다려 주고 되돌리지 않음 (배포 전 확인 한 번은 바로 답하게)
stub('git', f'case "$1" in merge) echo "1\n2\n3" > "$FAKE/slow" ;; esac\nexec {GIT} "$@"\n')
good = app('늦게 열림', 'ok 3')
code, calls, new = run(UP_WAIT='20')
assert code == 0 and new == [] and read(nas, '.deployed_commit') == good and not read(fake, 'slow'), run.out
os.remove(os.path.join(stubs, 'git'))

# 4) 웹이 켜지자마자 죽음 → 이전 버전으로 되돌려 다시 켜고 한 번 알림. 다음 실행은 조용함
bad = app('죽는 버전', 'dead')
code, calls, new = run()
assert code == 1 and git(nas, 'rev-parse', 'HEAD') == good and read(nas, '.deployed_commit') == good, run.out
assert read(nas, '.bad_commit') == bad and set(codes().values()) == {'ok'}, codes()
assert calls == ['restart fmkorea-scraper', 'restart fmkorea-web'] * 2, calls
assert len(new) == 1 and '되돌렸어요' in new[0] and '죽는 버전' in new[0] and '되풀이' in new[0], new
assert '로 되돌렸습니다' in run.out and not os.path.exists(os.path.join(nas, '.auto_update_failed'))
log = read(nas, 'auto_update.log')
assert run() == (0, [], []) and read(nas, 'auto_update.log') == log, '되돌린 커밋을 다시 받음'
assert git(nas, 'status', '--porcelain') == '', git(nas, 'status', '--porcelain')

# 5) 고친 커밋이 오면 다시 배포하고 표시를 지움
good = app('고친 버전', 'ok 4')
code, calls, new = run()
assert code == 0 and new == [] and read(nas, '.deployed_commit') == good and not read(nas, '.bad_commit'), run.out

# 6) 켜져는 있는데 답하지 않는 웹도 되돌림
bad = app('답 없는 버전', 'mute')
code, calls, new = run()
assert code == 1 and git(nas, 'rev-parse', 'HEAD') == good and set(codes().values()) == {'ok'}, run.out
assert len(new) == 1 and '웹이 답하지 않음' in new[0], new

# 7) 웹은 멀쩡하고 음정 작업기만 죽음 → 되돌리고, 바뀐 작업기만 다시 켬
good = app('다시 정상', 'ok 5')
assert run()[0] == 0
app('작업기만 죽는 버전', 'worker', more=[('app/pitch_worker.py', '1')])
code, calls, new = run()
assert code == 1 and set(codes().values()) == {'ok'} and len(new) == 1, (codes(), run.out)
assert calls.count('restart fmkorea-pitch') == 2 and not any('convert' in c for c in calls), calls

# 8) PC에서 직접 배포해도(update.sh) 같고, 되돌린 커밋도 직접 하면 다시 해 봄
code, calls, new = run('update.sh')
assert code == 9 and calls and len(new) == 1 and git(nas, 'rev-parse', 'HEAD') == good, (code, run.out)

# 9) 새 이미지로 켜지지 않음 → 빌드는 한 번만, 직전 이미지로 돌아감. 고친 뒤에는 다시 빌드
app('이미지가 문제', 'badimage', more=[('requirements.txt', 'a==2'), ('app/pitch_worker.py', '2')])
code, calls, new = run()
assert code == 1 and calls.count('build') == 1 and set(codes().values()) == {'ok'}, (calls, run.out)
assert read(fake, 'tag.local') == 'image0' and {read(fake, 'image.' + s) for s in SERVICES} == {'image0'}
assert '남겨 둔 직전 이미지로' in run.out and len(new) == 1
good = app('이미지도 고침', 'ok 6', more=[('requirements.txt', 'a==3')])
code, calls, new = run()
assert code == 0 and calls.count('build') == 1 and new == [] and read(fake, 'tag.local') != 'image0', run.out

# 10) 배포 전부터 열리지 않던 사이트: 이번 배포 탓이 아니므로 되돌리지 않음. 1시간마다 다시 실패해도 알림은 한 번
write(fake, 'answer', 'no')
last = app('그래도 안 열림', 'ok 7')
code, calls, new = run()
assert code == 1 and git(nas, 'rev-parse', 'HEAD') == last and not read(nas, '.bad_commit'), run.out
assert len(new) == 1 and '그대로 뒀어요' in new[0], new
write(nas, '.auto_update_failed', f'{last} {int(time.time()) - 3601}\n')
code, calls, new = run()
assert code == 1 and calls and new == [], (calls, new)
# 열리게 되면 재시작만 다시 하고 끝
os.remove(os.path.join(fake, 'answer'))
write(nas, '.auto_update_failed', f'{last} {int(time.time()) - 3601}\n')
assert run()[0] == 0 and read(nas, '.deployed_commit') == last, run.out

shutil.rmtree(tmp, ignore_errors=True)
print('OK: 배포 뒤 확인·되돌리기 10가지 상황')
