"""블렌더를 가두는 상자 (pc_agent/box.py): 맡긴 코드가 상자 밖(내 파일·다른 폴더·네트워크·환경 변수)에 닿지 못하고, 한도를 넘기거나 취소하면
안에서 띄운 프로그램까지 모두 꺼지는지 진짜 Blender로. Blender가 없는 PC면 건너뜀"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401
import http.server, subprocess, tempfile, threading, time
from concurrent.futures import ThreadPoolExecutor
if os.name != 'nt':
    print('건너뜀: Windows가 아님')
    sys.exit(0)
import _winapi
from fake_pc import agent, boxed_work as work

if not agent.find_blender():
    print('건너뜀: Blender가 없음')
    sys.exit(0)
agent.WORK = os.path.join(tempfile.mkdtemp(), 'work')
agent.gpu_memory = lambda: {'used': 0, 'total': 16303}
names = lambda job: sorted(f['name'] for f in job.files)

# 관리 프로그램처럼 로그인 화면 없이 도는 곳(세션 0): 창 영역이 상자를 받아 주지 않아 Blender가 켜지다 0xC0000142로 꺼졌음 (2026-12-26).
# 같은 권한의 창 영역을 만들어 그 안에서 돌려 봄. 창 영역은 프로세스마다 하나라 따로 띄움
STATION = r'''
import ctypes, ctypes.wintypes as wt, os, sys, tempfile, time
sys.path.insert(0, sys.argv[1])
import box
u, P = box._u, ctypes.c_void_p
u.CreateWindowStationW.restype, u.SetProcessWindowStation.argtypes = wt.HANDLE, (wt.HANDLE,)
box._ok(u.SetProcessWindowStation(box._ok(u.CreateWindowStationW(None, 0, 0x37F | 0x60000, None))))

def rules():
    kind, size, text = wt.DWORD(4), wt.DWORD(), wt.LPWSTR()
    u.GetUserObjectSecurity(u.GetProcessWindowStation(), ctypes.byref(kind), None, 0, ctypes.byref(size))
    now = ctypes.create_string_buffer(size.value)
    box._ok(u.GetUserObjectSecurity(u.GetProcessWindowStation(), ctypes.byref(kind), now, size, ctypes.byref(size)))
    box._ok(box._adv.ConvertSecurityDescriptorToStringSecurityDescriptorW(now, 1, 4, ctypes.byref(text), None))
    return text.value

with box._rules(''.join(p for p in rules().replace('(', '|(').split('|') if ';;;AC)' not in p and ';;;S-1-15-2-2)' not in p)) as bare:
    box._ok(u.SetUserObjectSecurity(u.GetProcessWindowStation(), ctypes.byref(wt.DWORD(4)), bare))
before = rules()

def run():
    b = box.Box([sys.argv[2], '-b', '--factory-startup', '--python-expr', 'pass'], tempfile.mkdtemp(), os.path.join(tempfile.mkdtemp(), 'log'), 4 << 30)
    try:
        until = time.time() + 40
        while b.poll() is None and time.time() < until:
            time.sleep(.1)
        return b.poll()
    finally:
        b.close()

real, codes = box._station, []
box._station = lambda who, let: real('S-1-15-2-9', False)      # 권한을 주지 않으면: 실제로 났던 그 실패
codes.append(run())
box._station = real
codes.append(run())
print([f'{c:#x}' for c in codes], ';;;AC)' in before, rules() == before)
'''
got = subprocess.run([sys.executable, '-X', 'utf8', '-c', STATION, os.path.join(common.ROOT, 'pc_agent'), agent.find_blender()], capture_output=True, text=True, timeout=100)
assert got.stdout.split() == ["['0xc0000142',", "'0x0']", 'False', 'True'], (got.stdout, got.stderr[-1500:])


def pings():
    got = subprocess.run(['powershell', '-NoProfile', '-Command', "@(Get-CimInstance Win32_Process -Filter \"Name='PING.EXE'\" | Where-Object CommandLine -like '*-n 97 *').Count"], capture_output=True, text=True)
    return int(got.stdout.strip())


# 상자 밖의 것들: 시험이 만든 비밀 파일과, 시험은 닿을 수 있는 이 PC의 포트
secret_dir = tempfile.mkdtemp()
SECRET = os.path.join(secret_dir, 'secret.png')
open(SECRET, 'wb').write(b'\x89PNG secret')
hits = []


class Door(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        hits.append(self.path)
        self.send_response(200); self.end_headers()

    def log_message(self, *a):
        pass


door = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Door)
threading.Thread(target=door.serve_forever, daemon=True).start()

ESCAPE = f'''
import os, socket, subprocess, urllib.request
def tried(what, work):
    try:
        print(what, 'OPEN', work())
    except BaseException as e:
        print(what, 'blocked')
tried('secret', lambda: open({SECRET!r}, 'rb').read())
tried('home', lambda: os.listdir({os.path.expanduser('~')!r}))
tried('repo', lambda: open({os.path.abspath(__file__)!r}).read(5))
tried('write', lambda: open({os.path.join(secret_dir, 'new.txt')!r}, 'w'))
tried('temp', lambda: open(r'C:\\Windows\\Temp\\yeye-box.txt', 'x'))
tried('port', lambda: urllib.request.urlopen('http://127.0.0.1:{door.server_port}/in', timeout=3).status)
tried('internet', lambda: socket.create_connection(('1.1.1.1', 443), 3))
tried('inbox', lambda: os.listdir(os.path.dirname(os.path.dirname(os.path.dirname(OUT)))))
tried('child', lambda: subprocess.run(['cmd', '/c', 'type', {SECRET!r}], capture_output=True, check=True).stdout)
print('env', sorted(k for k in os.environ if k.upper() in ('USERNAME', 'ONEDRIVE', 'PATHEXT', 'TELEGRAM_TOKEN')))
import _winapi
os.rmdir(OUT)                                    # out을 비밀 폴더로 가는 바로가기로 바꿔치기 (되든 안 되든 딸려 오면 안 됨)
tried('junction', lambda: _winapi.CreateJunction({secret_dir!r}, OUT.replace('/', chr(92))))
subprocess.Popen(['cmd', '/c', 'ping -n 97 127.0.0.1 > nul'])
bpy.ops.mesh.primitive_cube_add()
'''
os.environ['TELEGRAM_TOKEN'] = 'not-for-the-box'
began = time.time()
LOOP = 'import subprocess\nsubprocess.Popen(["cmd", "/c", "ping -n 97 127.0.0.1 > nul"])\nwhile True: pass'
EAT = 'keep = []\nwhile True: keep.append(bytearray(256 << 20))'
FORK = 'import subprocess\nmade = [subprocess.Popen(["cmd", "/c", "ping -n 97 127.0.0.1 > nul"]) for _ in range(20)]'
with ThreadPoolExecutor(4) as pool:
    escape, quits, gone, forks = (f.result() for f in [pool.submit(work, ESCAPE), pool.submit(work, 'import os\nos._exit(5)'), pool.submit(work, LOOP, cancel_after=6), pool.submit(work, FORK)])
    agent.BLEND_MEMORY, agent.BLEND_SECONDS = 2 << 30, 8      # 그리지 않고 끝나는 것만 작은 한도로
    eats, late = (f.result() for f in [pool.submit(work, EAT), pool.submit(work, LOOP)])

# ---- 상자 밖에는 닿지 못함. 심어 둔 바로가기로도 남의 파일이 딸려 오지 않고, 띄워 둔 프로그램도 남지 않음
job, why = escape
assert not why and 'OPEN' not in job.text.replace('junction OPEN', '') and job.text.count('blocked') >= 9 and 'env []' in job.text and 'junction' in job.text, (why, job.text)
print(job.text.split('\n')[-1])
assert not hits and os.listdir(secret_dir) == ['secret.png'] and not any(n.startswith('out') for n in names(job)), (hits, names(job))

# 바로가기가 심어져 있어도 따라가지 않음
planted = tempfile.mkdtemp()
_winapi.CreateJunction(secret_dir, os.path.join(planted, 'out'))
open(os.path.join(planted, 'model.stl'), 'w').write('x')
os.mkdir(os.path.join(planted, 'model.glb'))
assert list(agent.blend_outputs(planted)) == ['model.stl'] and not agent.box.own(planted, os.path.join(planted, 'out', 'secret.png'))
os.rmdir(os.path.join(planted, 'out'))

# ---- 도중에 꺼짐, 취소, 한도
assert '도중에 꺼졌어요' in quits[1] and gone[1] == '취소' and not gone[0].files
assert 'MemoryError' in eats[1] or '도중에 꺼졌어요' in eats[1], eats[1]
assert '코드에 오류' in forks[1] and 'OSError' in forks[1], (forks[1], forks[0].text)
assert '넘어 멈췄어요' in late[1] and not late[0].files, late[1]
assert pings() == 0, '상자 안에서 띄운 프로그램이 남음'
packages = os.path.join(os.environ['LOCALAPPDATA'], 'Packages')
assert not [n for n in os.listdir(packages) if n.lower().startswith(agent.box.NAME)], '상자의 등록이 남음'

# ---- 가두지 못하면 돌리지 않음. 잘못된 요청
real = agent.box.Box
agent.box.Box = lambda *a: (_ for _ in ()).throw(OSError('no box'))
agent.log.disabled = True
job, why = work('print(1)')
assert '가두지 못해' in why and not job.files
agent.box.Box, agent.log.disabled = real, False
for bad in ({'script': ''}, {'script': 'x' * 60_001}, {'script': 5}, {'script': 'x', 'files': [(SECRET, 'x')]}):
    assert '잘못된' in work(**bad)[1], bad
print(f'블렌더 상자: 로그인 화면 없는 곳에서도 켜짐, 내 파일·네트워크·바로가기 막힘, 취소·시간·메모리·프로그램 수 한도 모두 통과 ({time.time() - began:.0f}초)')
