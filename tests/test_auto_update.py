"""NAS 자동 배포 (deploy/auto_update.sh): 임시 폴더에 GitHub 역할의 저장소와 NAS 프로젝트 폴더를 만들고,
실제 auto_update.sh·update.sh를 그대로 실행해 확인. 컨테이너 재시작(deploy_remote.sh)과 sudo는 가짜로 바꿔 호출만 기록.
- main이 그대로면 배포하지 않고 기록도 안 남김
- main에 새 커밋이 오면 한 번 받아서 배포하고, 다음 실행에서는 다시 배포하지 않음
- 배포가 실패하면 실패로 끝나고, 같은 커밋은 1시간 동안 다시 시도하지 않다가 그 뒤 재시작만 다시 함
- 앞 실행이 아직 도는 중이면 건너뛰고, 끝난 실행이 남긴 잠금은 치우고 진행
- PC에서 한 배포(update.sh 직접 실행)도 같은 잠금을 씀: 자동 배포가 도는 중이면 기다렸다가 하고, 그 배포 중의 자동 배포는 건너뜀
- NAS에서 코드를 직접 고쳐 둔 경우 덮어쓰지 않고 실패로 기록
- GitHub에 연결이 안 되면 기록만 하고 정상 종료 (메일이 5분마다 가지 않게)
- .apk_token이 있으면 매번 웹 컨테이너에서 GitHub이 빌드한 앱을 확인(app_apk.py fetch, 토큰은 표준 입력으로)하고,
  올리면 기록, 받을 것이 없으면 조용히, 못 받으면 같은 이유는 한 번만 기록. 배포 결과에는 영향 없음
sh·git이 없는 곳(윈도우 PC 등)에서는 건너뜀"""
import os, sys, shutil, subprocess, tempfile, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SH, GIT = shutil.which('sh'), shutil.which('git')
if not SH or not GIT or os.name == 'nt':
    print('SKIP: sh·git이 없어 건너뜀')
    sys.exit(0)

tmp = tempfile.mkdtemp()
origin = os.path.join(tmp, 'origin.git')
seed = os.path.join(tmp, 'seed')
nas = os.path.join(tmp, 'nas')
stubs = os.path.join(tmp, 'stubs')
calls = os.path.join(tmp, 'calls.txt')
os.makedirs(stubs)

env = dict(os.environ, GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@t', GIT_COMMITTER_NAME='t', GIT_COMMITTER_EMAIL='t@t',
           HOME=tmp, PATH=stubs + os.pathsep + os.environ.get('PATH', ''), CALLS=calls, DEPLOY_FAIL='', DEPLOY_SLEEP='0',
           UP_WAIT='4', UP_STEADY='1', UP_EVERY='1',   # 배포 뒤 확인은 test_deploy_undo.py가 봄. 여기서는 늘 정상
           LOCK_WAIT='20',  # 잠금을 잘못 기다려도 시험이 오래 멈추지 않게
           FAKE_APK='{"skip": "서버에 이미 1.68(69)"}')
env.pop('GIT_SSH_COMMAND', None)


def stub(name, body):
    p = os.path.join(stubs, name)
    with open(p, 'w', newline='\n') as f:
        f.write('#!/bin/sh\n' + body)
    os.chmod(p, 0o755)


# 테스트 환경이 root여도 NAS 계정처럼 보이게, sudo는 비밀번호 없이 통과하는 것처럼.
# 앱 확인(docker exec ... app_apk.py fetch)은 받은 토큰을 기록하고 FAKE_APK 답을 돌려줌
stub('id', 'case "$1" in -u) echo 1026 ;; -un) echo tester ;; *) echo tester ;; esac\n')
stub('sudo', 'case "$*" in *"app_apk.py fetch"*) echo "fetch token=$(cat)" >> "$CALLS"; echo "$FAKE_APK" ;; esac\nexit 0\n')
stub('curl', 'echo \'{"success": true}\'\n')
# 임시 폴더에서 실행이 막혀 있으면(NAS의 /tmp 등) 가짜 대신 진짜 sudo가 불리므로, 그때는 아무것도 하지 않고 멈춤
if shutil.which('sudo', path=env['PATH']) != os.path.join(stubs, 'sudo'):
    shutil.rmtree(tmp, ignore_errors=True)
    sys.exit(f'{tmp}에서는 실행이 막혀 있어 시험할 수 없음. TMPDIR을 다른 폴더로 정해 다시 실행')


def git(cwd, *args):
    return subprocess.run([GIT, *args], cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout.strip()


def commit(msg, path='app/a.py', text=None):
    with open(os.path.join(seed, path), 'w', newline='\n') as f:
        f.write(text if text is not None else msg + '\n')
    git(seed, 'add', '-A')
    git(seed, 'commit', '-qm', msg)
    git(seed, 'push', '-q', 'origin', 'main')
    return git(seed, 'rev-parse', 'HEAD')


# GitHub 역할 저장소: 실제 배포 스크립트 + 호출만 기록하는 가짜 deploy_remote.sh
git(tmp, 'init', '-q', '--bare', '-b', 'main', origin)
git(tmp, 'clone', '-q', origin, seed)
git(seed, 'checkout', '-q', '-b', 'main')
os.makedirs(os.path.join(seed, 'deploy'))
os.makedirs(os.path.join(seed, 'app'))
for name in ('auto_update.sh', 'update.sh', 'backup_nas.sh', 'notify.sh'):
    shutil.copy(os.path.join(ROOT, 'deploy', name), os.path.join(seed, 'deploy', name))
shutil.copy(os.path.join(ROOT, '.gitignore'), os.path.join(seed, '.gitignore'))
with open(os.path.join(seed, 'deploy', 'deploy_remote.sh'), 'w', newline='\n') as f:
    f.write('#!/bin/sh\necho "deploy arg=[$1] changed=[$CHANGED_FILES]" >> "$CALLS"\n'
            'sleep "$DEPLOY_SLEEP"\n'
            'if [ -n "$DEPLOY_FAIL" ]; then echo "[오류] 가짜 배포 실패"; exit 1; fi\necho 가짜 배포 끝\n')
first = commit('처음')
git(tmp, 'clone', '-q', origin, nas)

AUTO = os.path.join(nas, 'deploy', 'auto_update.sh')
LOG = os.path.join(nas, 'auto_update.log')


def run(**extra):
    p = subprocess.run([SH, AUTO], env=dict(env, **extra), capture_output=True, text=True)
    return p.returncode


def deploys():
    if not os.path.exists(calls):
        return []
    with open(calls) as f:
        return f.read().splitlines()


def logtext():
    if not os.path.exists(LOG):
        return ''
    with open(LOG, encoding='utf-8') as f:
        return f.read()


def nas_file(name):
    with open(os.path.join(nas, name)) as f:
        return f.read().strip()


# 1) 처음 실행, main 그대로: 배포 없음, 기록 없음, 지금 커밋을 배포된 것으로 남김
assert run() == 0
assert deploys() == [], deploys()
assert logtext() == '', logtext()
assert nas_file('.deployed_commit') == first
assert not os.path.exists(os.path.join(nas, '.auto_update.lock')), '잠금이 남음'

# 2) main에 새 커밋 → 한 번 받아서 배포, 바뀐 파일을 deploy_remote.sh에 넘김
second = commit('둘째')
assert run() == 0
assert deploys() == ['deploy arg=[] changed=[app/a.py]'], deploys()
assert git(nas, 'rev-parse', 'HEAD') == second
assert nas_file('.deployed_commit') == second
assert '[자동 배포] 새 커밋' in logtext() and '둘째' in logtext() and '[자동 배포] 끝' in logtext(), logtext()
# 다음 실행은 아무것도 안 함
before_log = logtext()
assert run() == 0
assert len(deploys()) == 1 and logtext() == before_log

# 3) 배포 실패 → 종료 코드 1, 실패 기록. 1시간 안에는 다시 시도하지 않음
third = commit('셋째')
assert run(DEPLOY_FAIL='1') == 1
assert len(deploys()) == 2
assert '[자동 배포] 실패' in logtext()
assert nas_file('.deployed_commit') == second, '실패했는데 배포된 것으로 남음'
failed_file = os.path.join(nas, '.auto_update_failed')
assert nas_file('.auto_update_failed').split()[0] == third
assert run() == 0
assert len(deploys()) == 2, '1시간 안에 다시 시도함'
# 1시간이 지난 것처럼 → 코드는 이미 받았으므로 재시작만 다시
with open(failed_file, 'w') as f:
    f.write(f'{third} {int(time.time()) - 3601}\n')
assert run() == 0
assert deploys()[-1] == 'deploy arg=[restart] changed=[]', deploys()
assert nas_file('.deployed_commit') == third
assert not os.path.exists(failed_file)
assert '지난 배포가 끝나지 않아 다시 배포' in logtext()

# 4) 앞 실행이 아직 도는 중이면 건너뜀
lock = os.path.join(nas, '.auto_update.lock')
holder = subprocess.Popen(['sleep', '30'])
os.makedirs(lock)
with open(os.path.join(lock, 'pid'), 'w') as f:
    f.write(str(holder.pid))
fourth = commit('넷째')
assert run() == 0
assert len(deploys()) == 3, '다른 실행이 도는 중인데 배포함'
assert os.path.isdir(lock), '남의 잠금을 지움'
# 그 실행이 끝났는데 잠금만 남은 경우(전원 꺼짐 등) → 치우고 진행
holder.kill()
holder.wait()
assert run() == 0
assert len(deploys()) == 4 and nas_file('.deployed_commit') == fourth
assert not os.path.exists(lock)

# 5) NAS에서 코드를 직접 고쳐 둔 경우: 덮어쓰지 않고 실패
with open(os.path.join(nas, 'app', 'a.py'), 'w') as f:
    f.write('NAS에서 고침\n')
commit('다섯째')
assert run() == 1
assert len(deploys()) == 4
with open(os.path.join(nas, 'app', 'a.py')) as f:
    assert f.read() == 'NAS에서 고침\n', 'NAS 변경을 덮어씀'
assert 'GitHub 버전과 다르게' in logtext()
subprocess.run([GIT, 'checkout', '--', '.'], cwd=nas, env=env, check=True)
os.remove(failed_file)

# 6) GitHub 연결 실패: 기록만 하고 정상 종료
git(nas, 'remote', 'set-url', 'origin', os.path.join(tmp, '없는곳.git'))
assert run() == 0
assert '[확인 실패]' in logtext()
assert len(deploys()) == 4
git(nas, 'remote', 'set-url', 'origin', origin)

# 7) PC에서 deploy.ps1로 배포해도(update.sh 직접 실행) 배포된 커밋이 남아, 자동 배포가 다시 하지 않음
subprocess.run([SH, os.path.join(nas, 'deploy', 'update.sh')], env=env, check=True, capture_output=True)
assert len(deploys()) == 5
assert nas_file('.deployed_commit') == git(nas, 'rev-parse', 'HEAD')
assert run() == 0
assert len(deploys()) == 5

# 8) 앱: 토큰 파일이 없으면 확인하지 않음 (위의 모든 실행). 있으면 바뀐 게 없어도 매번 확인
assert not any(c.startswith('fetch') for c in deploys()), deploys()
with open(os.path.join(nas, '.apk_token'), 'w') as f:
    f.write('github_pat_TESTTOKEN\n')
n = len(deploys())
before_log = logtext()
assert run() == 0
assert deploys()[n:] == ['fetch token=github_pat_TESTTOKEN'], deploys()[n:]
assert logtext() == before_log, '받을 것이 없는데 기록함'
# 못 받으면 한 번만 기록하고, 배포는 정상 종료
err = '{"error": "GitHub 토큰이 맞지 않아요"}'
assert run(FAKE_APK=err) == 0 and run(FAKE_APK=err) == 0
assert logtext().count('GitHub의 새 앱을 받지 못했습니다') == 1, logtext()
assert '토큰이 맞지 않아요' in logtext()
# 새 버전을 올리면 기록. 그 뒤 같은 오류가 다시 나면 다시 기록
assert run(FAKE_APK='{"ok": true, "versionName": "1.69", "versionCode": 70}') == 0
assert '[앱] 새 버전을 올렸습니다' in logtext() and '1.69' in logtext()
assert run(FAKE_APK=err) == 0
assert logtext().count('GitHub의 새 앱을 받지 못했습니다') == 2
# main에 새 커밋이 온 실행에서도 배포가 끝난 뒤 앱을 확인
n = len(deploys())
commit('여섯째')
assert run() == 0
assert deploys()[n].startswith('deploy arg=[]') and deploys()[n + 1].startswith('fetch'), deploys()[n:]
os.remove(os.path.join(nas, '.apk_token'))

# 9) PC에서 한 배포(update.sh 직접 실행)도 같은 잠금을 씀
UPDATE = [SH, os.path.join(nas, 'deploy', 'update.sh')]


def update(*args, **extra):
    return subprocess.run([*UPDATE, *args], env=dict(env, **extra), capture_output=True, text=True, encoding='utf-8')


def hold():
    p = subprocess.Popen(['sleep', '60'])
    os.makedirs(lock)
    with open(os.path.join(lock, 'pid'), 'w') as f:
        f.write(str(p.pid))
    return p


# 자동 배포가 도는 중이면 기다렸다가, 끝나면 이어서 배포하고 잠금을 품
n = len(deploys())
holder = hold()
p = subprocess.Popen([*UPDATE, 'restart'], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8')
time.sleep(3)
assert p.poll() is None and len(deploys()) == n, '다른 배포가 도는 중인데 배포함'
shutil.rmtree(lock)
holder.kill()
holder.wait()
out = p.communicate(timeout=30)[0]
assert p.returncode == 0 and out.count('[대기]') == 1, out
assert len(deploys()) == n + 1 and not os.path.exists(lock), out
# 끝까지 안 끝나면 배포하지 않고 실패. 남의 잠금은 그대로 둠. 엉뚱한 번호를 넘겨도 통과하지 않음
holder = hold()
r = update('restart', LOCK_WAIT='2', DEPLOY_LOCK_PID='1')
assert r.returncode == 1 and '다른 배포가 끝나지 않아' in r.stdout, r.stdout
assert len(deploys()) == n + 1 and os.path.isdir(lock)
# 주인이 끝난 잠금, 번호 없이 남은 잠금은 치우고 진행
holder.kill()
holder.wait()
assert update('restart').returncode == 0 and len(deploys()) == n + 2 and not os.path.exists(lock)
os.makedirs(lock)
assert update('restart').returncode == 0 and len(deploys()) == n + 3 and not os.path.exists(lock)
# PC 배포가 도는 동안의 자동 배포는 건너뜀 (새 커밋이 있어도). 끝난 뒤의 자동 배포가 그 커밋을 배포
p = subprocess.Popen([*UPDATE, 'restart'], env=dict(env, DEPLOY_SLEEP='5'), stdout=subprocess.PIPE, text=True, encoding='utf-8')
while len(deploys()) == n + 3 and p.poll() is None:
    time.sleep(0.1)
last = commit('일곱째')
assert run() == 0 and p.poll() is None, 'PC 배포가 먼저 끝나 시험이 안 됨'
assert len(deploys()) == n + 4, 'PC 배포가 도는 중인데 자동 배포가 배포함'
p.communicate(timeout=30)
assert p.returncode == 0 and not os.path.exists(lock)
assert run() == 0 and len(deploys()) == n + 5 and nas_file('.deployed_commit') == last
# 배포가 실패하거나 받을 것이 없어 바로 끝나도 잠금이 남지 않음
assert update('restart', DEPLOY_FAIL='1').returncode == 1 and not os.path.exists(lock)
assert update().returncode == 0 and not os.path.exists(lock)

# 10) root로 실행되면 바로 안내하고 실패
stub('id', 'case "$1" in -u) echo 0 ;; *) echo root ;; esac\n')
assert run() == 1
assert 'root로 실행' in logtext()

# 자동 배포의 기록 파일은 git에 섞이지 않음
assert git(nas, 'status', '--porcelain') == '', git(nas, 'status', '--porcelain')

shutil.rmtree(tmp, ignore_errors=True)
print('OK: 자동 배포 10가지 상황')
