"""주유비 키 넣기의 NAS 쪽(deploy/set_opinet_key.sh)을 가짜 폴더와 가짜 도커로 확인: .env의 다른 줄은 그대로, 실패하면 되돌림"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SH = next((p for p in (r'C:\Program Files\Git\bin\sh.exe', r'C:\Program Files\Git\usr\bin\sh.exe', shutil.which('sh')) if p and os.path.exists(p)), None)
if not SH:
    print('SKIP sh 없음')
    sys.exit(0)
BODY = open(os.path.join(ROOT, 'deploy', 'set_opinet_key.sh'), encoding='utf-8').read()
KEY = 'FAKE0123456789'
box = tempfile.mkdtemp()
LOCK = os.path.join(box, '.auto_update.lock')
env = os.path.join(box, '.env')


def read():
    with open(env, 'rb') as f:
        return f.read()


def run(before, key=KEY, compose='exit 0', loaded=None, wait=0, folder=box):
    """compose: 가짜 docker-compose가 할 일, loaded: 컨테이너가 읽은 키의 글자 수"""
    with open(env, 'wb') as f:
        f.write(before)
    for name, body in (('compose', f'echo "$@" >> "{box}/calls"; {compose}'), ('docker', f'echo {len(key) if loaded is None else loaded}')):
        with open(os.path.join(box, name), 'w', encoding='utf-8', newline='\n') as f:
            f.write(body.replace('\\', '/') + '\n')
    b = box.replace('\\', '/')
    b_dir = folder.replace('\\', '/')
    script = f"KEY='{key}'\nDIR='{b_dir}'\nCOMPOSE='sh {b}/compose'\nDOCKER='sh {b}/docker'\nLOCK_WAIT={wait}\nsleep() {{ :; }}\n{BODY}"
    r = subprocess.run([SH, '-c', 'tail -n +2 | sh'], input=('\ufeff\n' + script).encode(), capture_output=True, timeout=60)
    out = r.stdout.decode().split()
    assert key == '' or key not in r.stdout.decode() + r.stderr.decode(), '키가 찍힘'
    return out[-1] if out else '', r.returncode


try:
    # 처음 넣기: 다른 줄은 줄끝(CRLF)까지 그대로
    old = 'A=1\r\n# 설명\r\nMY_OPINET_API_KEY=x\r\nB=두 번째\r\n'.encode()
    assert run(old) == ('OK', 0)
    # (윈도우의 grep은 줄끝의 CR을 지우므로 거기서는 CR을 빼고 견줌)
    same = (lambda b: b.replace(b'\r', b'')) if os.name == 'nt' else bytes
    assert same(read()) == same(old) + f'OPINET_API_KEY={KEY}\n'.encode()
    # 웹서버만 새로 만듦, 잠금은 풀림
    assert open(os.path.join(box, 'calls')).read().strip() == '--env-file compose.env up -d --no-deps fmkorea-web'
    assert not os.path.exists(LOCK)
    # 바꾸기: 전에 넣은 줄(여럿이어도)은 하나로
    assert run(b'OPINET_API_KEY=old\r\nA=1\nOPINET_API_KEY = older\n') == ('OK', 0)
    assert read() == f'A=1\nOPINET_API_KEY={KEY}\n'.encode()
    # 마지막 줄에 줄바꿈이 없어도 붙지 않음, 빈 파일도 됨
    assert run(b'A=1')[0] == 'OK' and read() == f'A=1\nOPINET_API_KEY={KEY}\n'.encode()
    assert run(b'')[0] == 'OK' and read() == f'OPINET_API_KEY={KEY}\n'.encode()
    print('ENV OK')
    # 다시 시작하지 못하거나 컨테이너가 못 읽으면 그렇다고 알림 (잠금은 풀림)
    assert run(b'A=1\n', compose='exit 1') == ('SAVED_ONLY', 1) and not os.path.exists(LOCK)
    assert run(b'A=1\n', loaded=0) == ('NOT_LOADED', 1) and not os.path.exists(LOCK)
    # 배포 중이면 아무것도 바꾸지 않고, 남의 잠금도 그대로
    os.mkdir(LOCK)
    assert run(b'A=1\n') == ('BUSY', 1) and read() == b'A=1\n' and os.path.exists(LOCK)
    os.rmdir(LOCK)
    assert run(b'A=1\n', key='') == ('NO_KEY', 1) and read() == b'A=1\n'
    assert run(b'A=1\n', folder=box + '/none') == ('NO_ENV', 1) and read() == b'A=1\n'
    print('FAIL OK')
    print('ALL OK')
finally:
    shutil.rmtree(box, ignore_errors=True)
