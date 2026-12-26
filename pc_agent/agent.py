"""내 PC의 로컬 AI 관리 프로그램: NAS의 대시보드(app/localai.py)가 시키는 일만 해요.

- AI(Ollama·ComfyUI·Open WebUI)를 켜고 끔. 평소에는 모두 꺼져 있고, 켠 뒤 IDLE_MINUTES 동안 아무도 쓰지 않으면 저절로 끔
- PC 절전·종료 (켜기는 NAS가 랜으로 신호를 보냄)
- 외출 모드 (Away): 켜 두면 Windows의 절전 시간을 고른 분으로 줄여, PC와 AI를 안 쓰면 Windows가 PC를 재움. AI를 맡기면 NAS가 깨움
- 대화·그림·영상·소리·3D·도트 작업을 하나씩 차례로 (그래픽 카드가 하나라). 필요하면 AI를 먼저 켬
- 3D는 Blender가 깔려 있으면 바로 세우고 면을 줄여 .blend까지 만듦 (tidy.py). 없거나 실패하면 만든 모델 그대로 보냄
- 3D 색 다시 칠하기: 다듬은 모델의 색을 원본 그림을 보고 UltraTex로 새로 칠해 갈아 끼움 (paint_model). 하지 못하면 원래 색 그대로.
  천이나 깃털까지 금속으로 칠하는 일이 잦아, 무엇으로 된 곳인지 대화 모델이 보고 바로잡음 (metal.py)
- 3D 부품 나누기: 캐릭터가 든 물건을 찾아 따로 그려 보여 주고(plan_parts), 확인하면 몸과 물건을 하나씩 만들어 뼈대를 넣고 조립함
  (make_split. 규칙은 parts.py, 뼈대는 SkinTokens로 skeleton.py, 조립은 Blender로 assemble.py)
- 블렌더 맡기기: 다른 PC의 Claude가 보낸 코드를 상자(box.py) 안의 Blender로 돌림 (make_blender, 안에서 도는 것은 blend.py).
  가두지 못하면 돌리지 않음. AI를 켜지 않고도 함
- 도트는 그림 네 장을 세 크기의 투명 PNG로, 걷기는 영상에서 여덟 장을 골라 시트로 (dots.py)
- 노래 음정 정밀 분석 (make_pitch): 저장소의 tools/pitch_hq를 불러 녹음 하나씩. 녹음을 받고 결과를 올리는 것도 그 프로그램이 함.
  AI를 켜지 않고도 하고, 게임처럼 다른 프로그램이 그래픽 카드를 쓰는 중이면 status의 pitch.free가 false라 NAS가 맡기지 않음

Windows가 켜질 때 로그인 전에도 도는 예약 작업 '\\LocalAI\\Agent'로 실행 (install.ps1). 표준 라이브러리만 쓰고,
미리보기 그림을 만들고 효과음·3D·도트를 다듬을 때만 Open WebUI에 이미 있는 Pillow·PyAV·numpy·scipy를 빌려 씀 (없으면 그 단계 없이).

보안: config.json의 allow에 적힌 주소(NAS)에서 온, 함께 가진 키로 서명한 요청만 받음 (서명: signature()).
키는 서명에만 쓰고 랜으로 보내지 않으며, 시각과 한 번만 쓰는 값(nonce)이 있어 엿본 요청을 다시 보내도 받지 않음."""
import base64
import contextlib
import ctypes
import ctypes.wintypes as wt
import glob
import hashlib
import hmac
import io
import json
import logging
import os
import queue
import random
import re
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from logging.handlers import RotatingFileHandler

import box

VERSION = 13                  # app/localai.py의 NEEDS: 새 기능마다 그것을 할 수 있는 첫 버전 (도트 5, 3D 부품 나누기 6, 걷기 한 방향 다시 7, 3D 색 다시 칠하기 8, 외출 모드 10, 노래 음정 11은 app/karaoke_pc.py가 status의 pitch로 앎, 블렌더 맡기기 12, 3D 고치기 13)
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)                      # ...\LocalAI
SCRIPTS = os.path.join(ROOT, 'scripts')
WORKFLOWS = os.path.join(ROOT, 'workflows')
WORK = os.path.join(HERE, 'work')                 # 만든 파일을 NAS가 가져갈 때까지 두는 곳
STATE_FILE = os.path.join(HERE, 'state.json')
AWAY_FILE = os.path.join(HERE, 'away.json')       # 외출 모드와 켜기 전의 절전 시간 (uninstall.ps1도 읽음)
TIDY = os.path.join(HERE, 'tidy.py')              # Blender 안에서 도는 것 (install.ps1이 agent.py와 함께 복사)
ASSEMBLE = os.path.join(HERE, 'assemble.py')      # 이것도 Blender 안에서: 나눠 만든 부품 조립
BLEND = os.path.join(HERE, 'blend.py')            # 맡긴 코드를 돌리는 것. 상자 안의 Blender에서
MESH_FIX = next((p for p in (os.path.join(HERE, 'mesh_fix', 'fix.py'), os.path.join(ROOT, 'tools', 'mesh_fix', 'fix.py')) if os.path.isfile(p)), '')      # 3D 수정 도구 (저장소에서는 tools/mesh_fix)
IMAGING_PYTHON = os.path.join(ROOT, 'open-webui', 'venv', 'Scripts', 'python.exe')      # numpy·scipy·Pillow가 있는 파이썬: 3D 수정 도구가 씀
SKELETON = os.path.join(HERE, 'skeleton.py')      # SkinTokens의 파이썬에서 도는 것: 뼈대 만들기
SKIN_PYTHON = os.path.join(ROOT, 'skintokens', '.venv', 'Scripts', 'python.exe')
LOCAL = os.environ.get('LOCALAPPDATA') or os.path.join(os.path.expanduser('~'), 'AppData', 'Local')
OLLAMA_EXE = os.path.join(LOCAL, 'Programs', 'Ollama', 'ollama.exe')
COMFY_OUTPUT = os.path.join(LOCAL, 'Comfy-Desktop', 'ComfyUI-Shared', 'output')
COMFY_INPUT = os.path.join(LOCAL, 'Comfy-Desktop', 'ComfyUI-Shared', 'input')
OLLAMA, COMFY, WEBUI = 'http://127.0.0.1:11434', 'http://127.0.0.1:8188', 'http://127.0.0.1:8080'

MODEL = 'gemma4:12b'
CONTEXT = 16384
CONTEXT_DOCS = 65536          # 문서를 붙인 대화 (그래픽 메모리를 0.9GB쯤 더 씀. 보내는 양은 app/localai.py의 DOC_TOKENS가 맞춤)
IDLE_MINUTES = 30
AWAKE_MINUTES = 30            # 원격으로 깨운 뒤 Windows가 곧바로 다시 잠들지 않게 붙잡아 두는 시간
AWAY_MINUTES = (3, 5, 10, 30)  # 외출 모드에서 고를 수 있는 시간. 켜 둔 동안에는 위의 두 시간 대신 이것을 씀 (app/localai.py와 같게)
START_TIMEOUT = 240
MAKE_TIMEOUT = 30 * 60
MAX_BODY = 40 * 1024 * 1024
MAX_INBOX = 130 * 1024 * 1024     # NAS가 먼저 보내 두는 파일 하나 (블렌더로 이어 고칠 장면과 받은 3D 파일)
CLOCK_SKEW = 120
KEEP_JOBS_SECONDS = 24 * 3600
NO_WINDOW = 0x08000000

SHAPES = {'square': (1024, 1024), 'landscape': (1280, 720), 'portrait': (720, 1280)}
SYSTEM = ("You are a helpful assistant running on the user's own PC. Answer in the user's language. "
          'When the user asks for a picture, a change to a picture, a video, music, a song, a sound effect or a 3D model, call the matching tool with a detailed English prompt '
          'instead of describing it. Otherwise just answer.')

TRANSLATE = ('Translate the request for an image or video model into English. Say exactly what the user asked, as a direct instruction, and add nothing. '
             'Keep any text that should be written in the picture in its original language, inside double quotes. Reply with the English only.')
HANGUL = re.compile('[\u3131-\u318e\uac00-\ud7a3]')
# 옮기기를 기다리는 시간(초), 해 보는 차례대로. 보통 10초 안팎이지만, AI를 막 켠 뒤 2분이 다 되도록 답하지 않은 적이 있어 처음은 짧게 끊고 다시 함
TRANSLATE_TIMEOUTS = (60, 120)

# 소리: ACE Music V1 Flash(music: 노래·연주곡)와 Stable Audio 3(sfx: 효과음·배경 소리). 길이(초)는 (가장 짧게, 가장 길게, 말하지 않으면)
SOUNDS = {'music': (15, 240, 60), 'sfx': (1, 60, 10)}
SONG_CHARS = 4000             # ACE Music이 한 번에 받는 설명과 가사를 더한 글자 수(4096) 안쪽
SONG = ('Prepare the input for a song generation model from the user request. '
        'caption: 40 to 80 English words naming genre, mood, BPM, key, instruments and song structure. For a song with singing, also name the voice and the language it sings in. '
        'For instrumental music, say "Instrumental, no vocals". Never put lyrics in the caption. ')
SONG_LYRICS = ('lyrics: when the request wants a song with singing, write singable lyrics in the language of the request unless it asks for another one, with [Verse 1], [Chorus] and [Outro] '
               'on their own lines and at most {lines} short sung lines in total. If the request already contains lyrics, use them unchanged. '
               'When the request asks for instrumental or background music, or only names instruments, lyrics is an empty string.')

# 3D: Pixal3D (model). 세밀함마다 모양을 만드는 해상도. 결과는 받는 것(model.glb·model.blend·프린트용 model.stl)·화면에서 돌려 보는 가벼운 것(light.glb)·네 방향 그림
DETAILS = {'fine': 1536, 'fast': 1024}
PRINT_MM = 100                # STL의 가장 긴 쪽
TIDY_FACES = 60000            # Blender로 줄인 뒤의 면 (Pixal3D는 약 70만)
TIDY_SIDES = {'fine': 4096, 'fast': 2048}         # 다시 굽는 무늬의 크기
TIDY_TIMEOUT = 5 * 60
TIDY_MEMORY = 4000            # Blender가 쓸 그래픽 메모리 (MB). 모자라면 ComfyUI의 모델을 내림
LIGHT_SIDE = 2048             # 화면에서 돌려 보는 모델의 무늬
# 부품 나누기 (parts → 고른 뒤 model): 몸은 고른 세밀함으로, 부품은 하나가 그림을 꽉 채우므로 1024로도 충분함
PART_DETAIL = 1024
BODY_FACES, PART_FACES, THIN_FACES = 42000, 20000, 40000      # 몸, 부품 하나, 벽이 얇은 부품 하나 (속이 빈 통으로 나온 것은 성기게 줄이면 안쪽 벽과 바깥 벽이 엇갈려 부서짐)
PART_PRINT_FACES = 200000     # 부품 하나의 프린트용 STL. 몸은 줄이지 않음 (70만 면쯤)
SKELETON_TIMEOUT = 4 * 60
FIND_MEMORY = 9000            # 대화 모델이 그림을 볼 때 비워 둘 그래픽 메모리 (MB). 모자라면 프로세서로 돌아 1분 가까이 걸림
METAL_SECONDS = 90            # 다시 칠한 색에서 진짜 금속을 가리는 데 쓸 시간. 넘으면 아직 보지 못한 곳은 칠한 그대로
VIEW_BACK = (236, 238, 242)   # workflows/model.json이 네 방향 그림에 칠하는 바탕 (#eceef2)
MODEL_PICTURE = (' Show one single subject, complete and centered with space around it, seen straight from the front at eye level, on a plain white background '
                 'with soft even light and no shadow on the ground.')

# 블렌더 맡기기: 코드에 주는 시간, 그 뒤 그리고 내보내는 시간, 상자의 한도. 보내는 파일은 이 이름들과 코드가 out에 남긴 것
BLEND_SECONDS, BLEND_FINISH = 10 * 60, 4 * 60
BLEND_MEMORY, BLEND_DISK = 12 << 30, 4 << 30
BLEND_SCRIPT = 60_000         # 코드의 글자 수 (app/localai_blender.py와 같게)
BLEND_FILES = ('model.blend', 'model.glb', 'model.stl', 'light.glb', 'hero.jpg', 'small.jpg', 'image.png', 'preview.jpg')
BLEND_FILE = 120 * 1024 * 1024
BLEND_EXTRA, BLEND_KINDS = 6, ('png', 'jpg', 'webp', 'gif', 'mp4', 'glb', 'stl', 'blend', 'fbx', 'obj')
BLEND_IN = ('.blend', '.glb', '.fbx', '.obj', '.stl')

# 도트: 한 번에 그리는 장 수. 말로 부탁하면 대화 모델이 조금씩 다르게 풀어 적음 (같은 글로는 비슷한 그림만 나옴)
DOTS = 4
DOT_IDEAS = ('The user wants {what} as pixel art. Write exactly {count} English descriptions of it for an image model, 12 to 35 words each. '
             'Every description must follow everything the user asked. Vary only what the user left open, such as shape, details, colors and materials, so that the user gets {count} clearly different choices. '
             'Describe only the {thing} itself and how it looks: no background, no scene, no art style, no camera, no text.{more}')
DOT_KINDS = {'item': ('one game item', 'object', ''), 'hero': ('one game character', 'character', ' Always name body type, hair, face, clothes, shoes and colors. One character standing, no animals or people beside it.')}
# 노래 음정 정밀 분석 (tools/pitch_hq): 그래픽 메모리를 3.5GB쯤 씀 (MB). 그래픽 카드가 이만큼(%) 넘게 일하고 있으면 게임 등을 하는 중으로 봄
PITCH_MEMORY, PITCH_LOAD = 5000, 30
PITCH_TIMEOUT = 60 * 60
PITCH_ITEM = re.compile(r'(?:session|song):\d{1,9}')

VIEW_NAMES = {'right': '옆모습', 'front': '앞모습', 'back': '뒷모습', 'front-right': '앞쪽 대각선', 'back-right': '뒤쪽 대각선'}

log = logging.getLogger('agent')


class Stop(Exception):
    """작업을 취소함"""


class Refused(Exception):
    """화면에 그대로 보여 줄 수 있는 실패 이유"""


# ==========================================
# 작은 도구
# ==========================================
def call(url, body=None, timeout=10, raw=False, headers=None):
    data = body if isinstance(body, bytes) else None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(url, data, headers or {'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        got = r.read()
    return got if raw else json.loads(got or b'{}')


def port_open(port):
    try:
        with socket.create_connection(('127.0.0.1', port), 0.3):
            return True
    except OSError:
        return False


def healthy(url, timeout=3):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.status == 200
    except (OSError, ValueError):
        return False


def signature(key, method, path, when, nonce, body):
    text = '\n'.join((method, path, when, nonce, hashlib.sha256(body).hexdigest()))
    return hmac.new(key.encode(), text.encode(), hashlib.sha256).hexdigest()


# ==========================================
# Windows: 프로세스·절전·로그인한 사람
# ==========================================
kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
kernel32.OpenProcess.restype = wt.HANDLE
kernel32.OpenProcess.argtypes = (wt.DWORD, wt.BOOL, wt.DWORD)
kernel32.CloseHandle.argtypes = (wt.HANDLE,)
kernel32.QueryFullProcessImageNameW.argtypes = (wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD))
kernel32.GetTickCount64.restype = ctypes.c_ulonglong
kernel32.LocalFree.argtypes = (ctypes.c_void_p,)


def boot_time():
    return time.time() - kernel32.GetTickCount64() / 1000


def exe_of(pid):
    handle = kernel32.OpenProcess(0x1000, False, pid)     # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return ''
    try:
        size = wt.DWORD(1024)
        buf = ctypes.create_unicode_buffer(size.value)
        return buf.value if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)) else ''
    finally:
        kernel32.CloseHandle(handle)


def run(*args, timeout=30):
    return subprocess.run(args, capture_output=True, text=True, errors='replace', timeout=timeout, creationflags=NO_WINDOW)


def listening_pid(port):
    for line in run('netstat', '-ano', '-p', 'TCP').stdout.splitlines():
        parts = line.split()
        # 'TCP  127.0.0.1:8188  0.0.0.0:0  LISTENING  1234' (상태 글자는 Windows 언어에 따라 달라 상대 주소로 확인)
        if len(parts) >= 5 and parts[0] == 'TCP' and parts[1].endswith(f':{port}') and parts[2].endswith(':0') and parts[-1].isdigit():
            return int(parts[-1])
    return None


def pids_named(name):
    out = run('tasklist', '/FI', f'IMAGENAME eq {name}', '/FO', 'CSV', '/NH').stdout
    return [int(m) for m in re.findall(r'^"[^"]+","(\d+)"', out, re.M)]


def kill_tree(pid):
    run('taskkill', '/T', '/F', '/PID', str(pid))


def keep_awake(on):
    """붙잡는 동안 Windows가 스스로 절전에 들어가지 않음 (화면은 꺼져도 됨). 부른 스레드가 살아 있는 동안만 유지됨"""
    kernel32.SetThreadExecutionState(0x80000000 | (0x00000001 if on else 0))


SLEEP_GROUP, SLEEP_AFTER = (uuid.UUID(g).bytes_le for g in ('238c9fa8-0aad-41ed-83f4-97be242c8f20', '29f6c1db-86da-48c5-9fdb-f2b67b1f44da'))


def _power(name, *args):
    code = getattr(ctypes.WinDLL('powrprof'), name)(None, *args)
    if code:
        raise OSError(f'{name}: {code}')


def _active_scheme():
    found = ctypes.c_void_p()
    _power('PowerGetActiveScheme', ctypes.byref(found))
    try:
        return ctypes.string_at(found, 16)
    finally:
        kernel32.LocalFree(found)


def read_sleep():
    """(지금 쓰는 전원 구성표, 몇 초 안 쓰면 절전하는지). 전원에 꽂혀 있을 때의 값이고 0이면 절전하지 않음"""
    scheme, seconds = _active_scheme(), wt.DWORD()
    _power('PowerReadACValueIndex', scheme, SLEEP_GROUP, SLEEP_AFTER, ctypes.byref(seconds))
    return str(uuid.UUID(bytes_le=scheme)), seconds.value


def write_sleep(scheme, seconds):
    _power('PowerWriteACValueIndex', uuid.UUID(scheme).bytes_le, SLEEP_GROUP, SLEEP_AFTER, wt.DWORD(seconds))
    _power('PowerSetActiveScheme', _active_scheme())       # 쓰던 구성표를 다시 골라야 바뀐 값이 바로 쓰임


def someone_active():
    """지금 화면을 쓰고 있는 로그인(직접 또는 원격 데스크톱)이 있는지"""
    class Info(ctypes.Structure):
        _fields_ = [('id', wt.DWORD), ('name', wt.LPWSTR), ('state', ctypes.c_int)]
    wts = ctypes.WinDLL('wtsapi32')
    wts.WTSEnumerateSessionsW.argtypes = (wt.HANDLE, wt.DWORD, wt.DWORD, ctypes.POINTER(ctypes.POINTER(Info)), ctypes.POINTER(wt.DWORD))
    wts.WTSQuerySessionInformationW.argtypes = (wt.HANDLE, wt.DWORD, ctypes.c_int, ctypes.POINTER(wt.LPWSTR), ctypes.POINTER(wt.DWORD))
    wts.WTSFreeMemory.argtypes = (ctypes.c_void_p,)
    rows, count = ctypes.POINTER(Info)(), wt.DWORD()
    if not wts.WTSEnumerateSessionsW(None, 0, 1, ctypes.byref(rows), ctypes.byref(count)):
        return False
    try:
        for i in range(count.value):
            if rows[i].state != 0:                         # WTSActive
                continue
            name, size = wt.LPWSTR(), wt.DWORD()
            if wts.WTSQuerySessionInformationW(None, rows[i].id, 5, ctypes.byref(name), ctypes.byref(size)):   # WTSUserName
                user = name.value
                wts.WTSFreeMemory(name)
                if user:
                    return True
        return False
    finally:
        wts.WTSFreeMemory(rows)


def allow_shutdown():
    """절전에 필요한 권한(SeShutdownPrivilege)을 켬"""
    class Luid(ctypes.Structure):
        _fields_ = [('low', wt.DWORD), ('high', wt.LONG)]

    class Privs(ctypes.Structure):
        _fields_ = [('count', wt.DWORD), ('luid', Luid), ('attr', wt.DWORD)]
    adv = ctypes.WinDLL('advapi32', use_last_error=True)
    adv.OpenProcessToken.argtypes = (wt.HANDLE, wt.DWORD, ctypes.POINTER(wt.HANDLE))
    adv.LookupPrivilegeValueW.argtypes = (wt.LPCWSTR, wt.LPCWSTR, ctypes.POINTER(Luid))
    adv.AdjustTokenPrivileges.argtypes = (wt.HANDLE, wt.BOOL, ctypes.POINTER(Privs), wt.DWORD, ctypes.c_void_p, ctypes.c_void_p)
    kernel32.GetCurrentProcess.restype = wt.HANDLE
    token, privs = wt.HANDLE(), Privs(1, Luid(), 2)
    if not adv.OpenProcessToken(kernel32.GetCurrentProcess(), 0x28, ctypes.byref(token)):
        return False
    try:
        adv.LookupPrivilegeValueW(None, 'SeShutdownPrivilege', ctypes.byref(privs.luid))
        ctypes.set_last_error(0)
        return bool(adv.AdjustTokenPrivileges(token, False, ctypes.byref(privs), 0, None, None)) and ctypes.get_last_error() == 0
    finally:
        kernel32.CloseHandle(token)


_gpu = {'at': 0, 'used': None, 'total': None, 'load': None}


def read_gpu():
    if time.time() - _gpu['at'] > 5:
        _gpu['at'] = time.time()
        try:
            out = run('nvidia-smi', '--query-gpu=memory.used,memory.total,utilization.gpu', '--format=csv,noheader,nounits', timeout=5).stdout
            used, total, load = (v.strip() for v in out.strip().splitlines()[0].split(','))
            _gpu.update(used=int(used), total=int(total), load=int(load) if load.isdigit() else None)
        except (OSError, ValueError, IndexError, subprocess.SubprocessError):
            _gpu.update(used=None, total=None, load=None)
    return _gpu


def gpu_memory():
    got = read_gpu()
    return {'used': got['used'], 'total': got['total']}


def gpu_busy():
    return (read_gpu()['load'] or 0) >= 50


# ==========================================
# AI 켜고 끄기
# ==========================================
class Engines:
    PORTS = {'ollama': 11434, 'comfyui': 8188, 'webui': 8080}
    HEALTH = {'ollama': OLLAMA + '/api/version', 'comfyui': COMFY + '/system_stats', 'webui': WEBUI + '/health'}
    # 끌 때 이 폴더의 프로그램일 때만 끔 (같은 포트를 다른 프로그램이 쓰고 있으면 건드리지 않음)
    OWNED = (os.path.join(LOCAL, 'Programs', 'Ollama'), os.path.join(LOCAL, 'Comfy-Desktop'), ROOT)

    def __init__(self):
        self.lock = threading.RLock()
        self.starting = False
        self.stopping = False
        self.on = self._load()        # 이 프로그램이 켜 둔 상태인지 (저절로 끄기는 이때만)
        self.last_used = time.time()
        self.idle_minutes = IDLE_MINUTES      # 이만큼 안 쓰면 끔 (외출 모드면 Agent가 고른 분으로 바꿈)
        self.models = {}             # 지난번에 본 대화 모델과 내릴 시각 (in_use)
        self.launched = []           # 켠 프로세스 (아직 포트를 열지 않았어도 끌 수 있게)

    def _load(self):
        """이 프로그램만 다시 시작했을 때: PC를 다시 켜지 않았으면 켜 둔 상태를 이어받음"""
        try:
            with open(STATE_FILE, encoding='utf-8') as f:
                saved = json.load(f)
            return bool(saved.get('on')) and abs(saved.get('boot', 0) - boot_time()) < 120
        except (OSError, ValueError):
            return False

    def _save(self, on):
        self.on = on
        with open(STATE_FILE, 'w', encoding='utf-8') as f:
            json.dump({'on': on, 'boot': boot_time()}, f)

    def touch(self):
        self.last_used = time.time()

    def ready(self, name):
        return port_open(self.PORTS[name]) and healthy(self.HEALTH[name])

    def status(self):
        up = {name: port_open(port) for name, port in self.PORTS.items()}
        if self.stopping:
            state = 'stopping'
        elif self.starting:
            state = 'starting'
        elif up['ollama'] and up['comfyui']:
            state = 'on'
        else:
            state = 'partial' if any(up.values()) else 'off'
        left = None
        if self.on and state == 'on':
            left = max(0, int(self.idle_minutes * 60 - (time.time() - self.last_used)))
        return {'state': state, 'engines': up, 'off_in': left}

    def _launch(self, name):
        env = dict(os.environ, PYTHONUTF8='1')
        if name == 'ollama':
            env['OLLAMA_CONTEXT_LENGTH'] = str(CONTEXT)
            with open(os.path.join(ROOT, 'logs', 'ollama.log'), 'ab') as out:
                self.launched.append(subprocess.Popen([OLLAMA_EXE, 'serve'], env=env, stdout=out, stderr=out, stdin=subprocess.DEVNULL,
                                                      creationflags=NO_WINDOW))
            return
        script = {'comfyui': 'start-comfyui.ps1', 'webui': 'start-open-webui.ps1'}[name]
        self.launched.append(subprocess.Popen(
            ['powershell.exe', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'RemoteSigned', '-File', os.path.join(SCRIPTS, script)],
            env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, creationflags=NO_WINDOW))

    def start(self):
        """셋을 켬 (이미 켜진 것은 그대로). 준비를 기다리지 않음"""
        with self.lock:
            if self.stopping:
                raise Refused('AI를 끄는 중이에요. 잠시 뒤에 다시 해 주세요.')
            self.touch()
            missing = [n for n, port in self.PORTS.items() if not port_open(port)]
            if self.starting or not missing:
                self._save(True)
                return
            self.starting = True
            self._save(True)
            log.info('starting %s', ', '.join(missing))
            for name in missing:
                self._launch(name)
        threading.Thread(target=self._watch_start, daemon=True).start()

    def _watch_start(self):
        try:
            until = time.time() + START_TIMEOUT
            while time.time() < until and self.on:
                if self.ready('ollama') and self.ready('comfyui'):
                    log.info('ready')
                    break
                time.sleep(1)
            else:
                if self.on:                                # 켜는 도중에 끈 것이 아닐 때만
                    log.warning('not ready after %ss', START_TIMEOUT)
        finally:
            self.touch()
            self.starting = False

    def need(self, name, job):
        """작업에 필요한 엔진이 답할 때까지 기다림 (꺼져 있으면 켬)"""
        if self.ready(name):
            self._save(True)
            return
        job.note('AI를 켜는 중')
        self.start()
        until = time.time() + START_TIMEOUT
        while time.time() < until:
            job.check()
            if self.ready(name):
                return
            time.sleep(0.5)
        raise Refused('AI가 켜지지 않았어요. PC의 LocalAI\\logs 폴더를 확인해 주세요.')

    def stop(self):
        with self.lock:
            if self.stopping:
                return
            self.stopping = True
        try:
            log.info('stopping')
            self._save(False)
            for pid in pids_named('ollama app.exe'):      # 트레이 앱이 살아 있으면 서버를 다시 켬
                kill_tree(pid)
            for process in self.launched:
                if process.poll() is None:
                    kill_tree(process.pid)
            self.launched.clear()
            for port in self.PORTS.values():
                for _ in range(3):
                    pid = listening_pid(port)
                    if not pid:
                        break
                    exe = exe_of(pid)
                    if not exe.lower().startswith(tuple(p.lower() for p in self.OWNED)):
                        log.warning('port %s belongs to %s: left alone', port, exe or pid)
                        break
                    kill_tree(pid)
                    time.sleep(0.5)
        finally:
            self.stopping = False

    def in_use(self):
        """Open WebUI에서 직접 쓰는 중인지: 대화 모델이 답하는 중이거나 지난번에 본 뒤로 답했거나, ComfyUI가 일하는 중.
        모델은 마지막으로 답한 뒤에도 5분 동안 올라가 있어서 올라가 있는 것만으로는 모름: 답을 마치면 내릴 시각이 밀리고, 답하는 동안에는 그래픽 카드가 바쁨"""
        try:
            if port_open(11434):
                models = {m.get('name'): m.get('expires_at') for m in call(OLLAMA + '/api/ps', timeout=3).get('models') or []}
                before, self.models = self.models, models
                if models and (models != before or gpu_busy()):
                    return True
            if port_open(8188):
                q = call(COMFY + '/queue', timeout=3)
                return bool(q.get('queue_running') or q.get('queue_pending'))
        except (OSError, ValueError):
            pass
        return False


# ==========================================
# 작업 (대화·그림·영상·소리·3D·도트)
# ==========================================
class Job:
    def __init__(self, spec):
        self.id, self.spec = spec['id'], spec
        self.state, self.step = 'queued', '차례를 기다리는 중'
        self.text, self.error, self.files, self.made = '', '', [], None
        self.created = self.finished = time.time()
        self.cancelled = False
        self.dir = os.path.join(WORK, self.id)

    def note(self, step):
        self.step = step

    def check(self):
        if self.cancelled:
            raise Stop()

    def view(self):
        return {'id': self.id, 'state': self.state, 'step': self.step, 'text': self.text, 'error': self.error,
                'files': self.files, 'made': self.made}

    def add_file(self, name, data):
        os.makedirs(self.dir, exist_ok=True)
        with open(os.path.join(self.dir, name), 'wb') as f:
            f.write(data)
        self.files.append({'name': name, 'size': len(data)})


def borrow_imaging():
    """Open WebUI에 이미 깔린 Pillow·PyAV·numpy를 씀 (둘 다 파이썬 3.12용)"""
    path = os.path.join(ROOT, 'open-webui', 'venv', 'Lib', 'site-packages')
    if path not in sys.path:
        sys.path.append(path)


def jpeg(picture, side, quality):
    small, out = picture.copy(), io.BytesIO()
    small.thumbnail((side, side))
    small.save(out, 'JPEG', quality=quality)
    return out.getvalue()


def add_small(job, picture):
    """Claude에게 보여 줄 작은 그림 (small.jpg, 90KB 이하)"""
    for side, quality in ((768, 80), (768, 65), (640, 60), (512, 50)):
        small = jpeg(picture, side, quality)
        if len(small) <= 90_000:
            break
    job.add_file('small.jpg', small)


def previews(job, data, video):
    """화면용(preview.jpg, 긴 쪽 1024)과 Claude에게 보여 줄 작은 것. 영상은 첫 장면"""
    try:
        borrow_imaging()
        from PIL import Image
        if video:
            import av
            with av.open(io.BytesIO(data)) as box:
                picture = next(box.decode(video=0)).to_image()
        else:
            picture = Image.open(io.BytesIO(data))
        picture = picture.convert('RGB')
        job.add_file('preview.jpg', jpeg(picture, 1024, 84))
        add_small(job, picture)
    except Exception:                                      # 미리보기가 없어도 결과는 보내야 함
        log.exception('preview failed')


def upload_picture(data, job, index):
    """ComfyUI의 입력 그림으로 올리고 그 이름을 돌려줌"""
    return upload(data, f'yeye-{job.id}-{index}.png')


def upload(data, name, folder=''):
    """ComfyUI의 입력 폴더(folder: 그 안의 폴더)에 올리고 그 이름을 돌려줌"""
    edge = 'yeye' + os.urandom(12).hex()
    head = ((f'--{edge}\r\nContent-Disposition: form-data; name="subfolder"\r\n\r\n{folder}\r\n' if folder else '')
            + f'--{edge}\r\nContent-Disposition: form-data; name="image"; filename="{name}"\r\n'
            'Content-Type: application/octet-stream\r\n\r\n').encode()
    tail = f'\r\n--{edge}\r\nContent-Disposition: form-data; name="overwrite"\r\n\r\ntrue\r\n--{edge}--\r\n'.encode()
    got = call(COMFY + '/upload/image', head + data + tail, 30, headers={'Content-Type': f'multipart/form-data; boundary={edge}'})
    return (got['subfolder'] + '/' if got.get('subfolder') else '') + got['name']


def build_workflow(name, prompt, size=None, pictures=(), lyrics='', seconds=None):
    """workflows/*.json에 이번 요청의 글·크기·길이·무작위 값·사진을 넣음 (안 쓰는 사진 자리는 뺌)"""
    with open(os.path.join(WORKFLOWS, name + '.json'), encoding='utf-8') as f:
        flow = json.load(f)
    loaders = [k for k, n in flow.items() if n['class_type'] == 'LoadImage']
    for node in flow.values():
        inputs = node['inputs']
        if 'text' in inputs and node.get('_meta', {}).get('title') != 'negative':
            inputs['text'] = prompt
        if 'caption' in inputs:
            inputs.update(caption=prompt, lyrics=lyrics, duration=seconds)
        if node['class_type'] == 'EmptyLatentAudio':
            inputs['seconds'] = seconds
        for key in ('seed', 'noise_seed'):
            if key in inputs:
                inputs[key] = random.randrange(2 ** 32)
        if size and node['class_type'] == 'EmptyFlux2LatentImage':
            inputs['width'], inputs['height'] = size
        if 'filename_prefix' in inputs:
            inputs['filename_prefix'] = 'yeye/' + name
    for key, picture in zip(loaders, pictures):
        flow[key]['inputs']['image'] = picture
    for key in loaders[len(pictures):]:
        del flow[key]
        for node in flow.values():
            node['inputs'] = {a: b for a, b in node['inputs'].items() if not (isinstance(b, list) and b and b[0] == key)}
    return flow


def in_english(job, engines, prompt):
    """한글로 쓴 요청을 대화 모델이 영어로 옮김. 그림 모델은 한국어 지시를 잘 몰라 '숟가락을 지워줘'에 아무것도 바꾸지 않음.
    따옴표 안 한글(그림에 쓸 글자)만 있으면 그대로 두고, 실패하면 한 번 더 해 본 뒤 그래도 옮기지 못하면 원래 글로 만듦"""
    if not HANGUL.search(re.sub(r'"[^"]*"', '', prompt)):
        return prompt
    for attempt, seconds in enumerate(TRANSLATE_TIMEOUTS, 1):
        if attempt > 1:
            make_room(job, FIND_MEMORY)                    # 그래픽 메모리가 모자라 대화 모델이 못 올라온 것일 수도 있음
        try:
            engines.need('ollama', job)
            job.note('요청을 영어로 옮기는 중')
            got = call(OLLAMA + '/api/chat', {'model': MODEL, 'stream': False, 'think': False, 'options': {'num_ctx': CONTEXT, 'temperature': 0},
                                              'messages': [{'role': 'system', 'content': TRANSLATE}, {'role': 'user', 'content': prompt}]}, seconds)
            english = got['message']['content'].strip()
            if english:
                return english
            log.warning('translation failed (%s): empty answer', attempt)
        except Refused as e:                               # AI가 켜지지 않음: 이미 오래 기다렸으니 다시 하지 않음
            log.warning('translation failed (%s): %s', attempt, e)
            break
        except (OSError, ValueError, KeyError) as e:
            log.warning('translation failed (%s): %s', attempt, e)
        finally:
            job.check()
    return prompt


def plan_song(job, engines, prompt, lyrics, seconds):
    """요청을 노래 모델에 넣을 (영어 설명, 가사)로. lyrics가 None이면 가사도 대화 모델이 정하고(연주곡이면 빈 글), ''이면 연주곡, 글이면 그 가사 그대로"""
    if lyrics is not None and not HANGUL.search(prompt):
        caption = prompt
    else:
        rules, props = SONG, {'caption': {'type': 'string'}}
        if lyrics is None:
            rules += SONG_LYRICS.format(lines=max(4, seconds // 7))
            props['lyrics'] = {'type': 'string'}
        else:
            rules += 'The song has singing; the user wrote the lyrics separately.' if lyrics else 'This request is for instrumental music.'
        said = prompt + (f'\n\nLyrics of the user:\n{lyrics[:600]}' if lyrics else '')
        engines.need('ollama', job)
        job.note('곡을 구상하는 중')
        try:
            got = call(OLLAMA + '/api/chat', {'model': MODEL, 'stream': False, 'think': False, 'options': {'num_ctx': CONTEXT, 'temperature': 0.7},
                                              'format': {'type': 'object', 'properties': props, 'required': list(props)},
                                              'messages': [{'role': 'system', 'content': rules}, {'role': 'user', 'content': said}]}, 120)
            made = json.loads(got['message']['content'])
            caption = str(made['caption']).strip() or prompt
            if lyrics is None:
                lyrics = str(made['lyrics']).strip()
        except (OSError, ValueError, KeyError, TypeError) as e:
            job.check()
            log.warning('song plan failed: %s', e)
            raise Refused('곡을 구상하지 못했어요. 다시 해 주세요.') from None
        job.check()
    if lyrics and not lyrics.lstrip().startswith('['):
        lyrics = '[Verse 1]\n' + lyrics
    if not lyrics and 'no vocals' not in caption.lower():
        caption += ' Instrumental, no vocals.'
    return caption[:max(200, SONG_CHARS - len(lyrics))], lyrics


def trim_sound(data, seconds):
    """효과음 뒤쪽의 조용한 부분을 자르고 seconds초까지만 남겨 (mp3, 길이)로. 소리가 전혀 없으면 Refused"""
    borrow_imaging()
    import av
    import numpy as np
    with av.open(io.BytesIO(data)) as box:
        rate = box.streams.audio[0].rate
        convert = av.AudioResampler(format='fltp', layout='stereo', rate=rate)
        wave = np.concatenate([f.to_ndarray() for part in box.decode(audio=0) for f in convert.resample(part)], axis=1)
    step = rate // 50
    loud = [i for i in range(0, wave.shape[1], step) if np.abs(wave[:, i:i + step]).max() > 0.003]       # 약 -50dB
    if not loud:
        raise Refused('소리가 만들어지지 않았어요. 설명을 바꿔 다시 해 주세요.')
    wave = np.ascontiguousarray(wave[:, :min(loud[-1] + step + rate // 5, int(seconds * rate))]).clip(-1, 1).astype('float32')
    fade = min(rate // 20, wave.shape[1])
    wave[:, -fade:] *= np.linspace(1, 0, fade, dtype='float32')
    out = io.BytesIO()
    with av.open(out, 'w', format='mp3') as box:
        stream = box.add_stream('mp3', rate=rate, layout='stereo')
        stream.bit_rate = 256_000
        for i in range(0, wave.shape[1], 1152):
            frame = av.AudioFrame.from_ndarray(np.ascontiguousarray(wave[:, i:i + 1152]), format='fltp', layout='stereo')
            frame.sample_rate, frame.pts = rate, i
            box.mux(stream.encode(frame))
        box.mux(stream.encode(None))
    return out.getvalue(), wave.shape[1] / rate


def make_sound(job, engines, kind, prompt, lyrics, seconds):
    """음악(music)·효과음(sfx)을 만들어 job에 붙임. lyrics는 plan_song과 같음"""
    low, high, usual = SOUNDS[kind]
    try:
        seconds = min(high, max(low, int(seconds or usual)))
    except (TypeError, ValueError):
        seconds = usual
    if kind == 'music':
        text, lyrics = plan_song(job, engines, prompt, lyrics, seconds)
    else:
        text, lyrics = in_english(job, engines, prompt), ''
    engines.need('comfyui', job)
    # 효과음 모델은 끝을 1~2초 비워 두는 일이 많아 조금 길게 만들고 자름
    flow = build_workflow(kind, text, lyrics=lyrics, seconds=seconds if kind == 'music' else seconds + 2)
    _, data, ext = run_workflow(job, engines, flow, '음악을 만드는 중' if kind == 'music' else '효과음을 만드는 중')[0]
    job.note('마무리하는 중')
    if kind == 'sfx':
        try:
            data, _ = trim_sound(data, seconds)
            ext = '.mp3'
        except Refused:
            raise
        except Exception:                                  # 다듬지 못해도 만든 소리는 보내야 함
            log.exception('trim failed')
    job.add_file('sound' + ext, data)
    job.made = {'kind': kind, 'prompt': prompt, **({'lyrics': lyrics} if lyrics else {})}


def make(job, engines, kind, prompt, shape, pictures):
    """그림(image)·고치기(edit)·영상(video)을 만들어 job에 붙임"""
    english = in_english(job, engines, prompt)
    engines.need('comfyui', job)
    names = [upload_picture(p, job, i) for i, p in enumerate(pictures[:1 if kind == 'video' else 3])]
    size = SHAPES.get(shape) or (SHAPES['landscape'] if kind == 'video' else SHAPES['square'])
    flow = build_workflow({'image': 'klein_t2i', 'edit': 'klein_edit', 'video': 'video'}[kind], english, size, names)
    label = {'image': '그림을 그리는 중', 'edit': '그림을 고치는 중', 'video': '영상을 만드는 중 (몇 분 걸려요)'}[kind]
    _, data, ext = run_workflow(job, engines, flow, label)[0]
    job.note('마무리하는 중')
    job.add_file(('video' if kind == 'video' else 'image') + ext, data)
    previews(job, data, kind == 'video')
    job.made = {'kind': kind, 'prompt': prompt}


def read_glb(data):
    """GLB → (설명 JSON, 이진 부분)"""
    size = struct.unpack_from('<I', data, 12)[0]
    return json.loads(data[20:20 + size]), data[28 + size:]


def slim_glb(data, side=None):
    """GLB 안의 PNG 무늬를 JPEG로 바꿔 크기를 줄임 (64MB → 37MB. 모양은 그대로). side: 화면용. 무늬를 이 크기까지 줄이고 더 눌러 담음"""
    borrow_imaging()
    from PIL import Image
    info, body = read_glb(data)
    pictures = {m['bufferView']: m for m in info.get('images', []) if m.get('mimeType') == 'image/png' or side}
    out = bytearray()
    for i, view in enumerate(info['bufferViews']):
        start = view.get('byteOffset', 0)
        part = body[start:start + view['byteLength']]
        if i in pictures:
            picture = Image.open(io.BytesIO(part))
            if picture.mode == 'RGB':                      # 투명한 곳이 있는 무늬는 그대로
                small = io.BytesIO()
                if side:
                    picture.thumbnail((side, side))
                picture.save(small, 'JPEG', quality=85 if side else 90)
                part, pictures[i]['mimeType'] = small.getvalue(), 'image/jpeg'
        view.update(byteOffset=len(out), byteLength=len(part))
        out += part + bytes(-len(part) % 4)
    info['buffers'][0]['byteLength'] = len(out)
    head = json.dumps(info, separators=(',', ':')).encode()
    head += b' ' * (-len(head) % 4)
    return (struct.pack('<4sIII4s', b'glTF', 2, 28 + len(head) + len(out), len(head), b'JSON') + head
            + struct.pack('<I4s', len(out), b'BIN\0') + bytes(out))


def glb_to_stl(data):
    """3D 프린트용 STL (단위 mm): 가장 긴 쪽을 PRINT_MM로, 위쪽을 Z로 세우고 바닥을 0에 맞춤"""
    borrow_imaging()
    import numpy as np
    info, body = read_glb(data)
    shape = info['meshes'][0]['primitives'][0]

    def numbers(index):                                    # 점(x, y, z)이나 삼각형의 점 번호를 셋씩
        a = info['accessors'][index]
        kind = {5126: np.float32, 5125: np.uint32, 5123: np.uint16}[a['componentType']]
        start = info['bufferViews'][a['bufferView']].get('byteOffset', 0) + a.get('byteOffset', 0)
        return np.frombuffer(body, kind, a['count'] * {'SCALAR': 1, 'VEC3': 3}[a['type']], start).reshape(-1, 3)
    points = numbers(shape['attributes']['POSITION'])[:, [0, 2, 1]] * np.array([1, -1, 1], 'float32')
    low, high = points.min(0), points.max(0)
    points = (points - [(low[0] + high[0]) / 2, (low[1] + high[1]) / 2, low[2]]) * (PRINT_MM / (high - low).max())
    corners = points[numbers(shape['indices'])].astype('<f4')
    normals = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-12)
    rows = np.zeros(len(corners), [('normal', '<f4', 3), ('corners', '<f4', (3, 3)), ('extra', '<u2')])
    rows['normal'], rows['corners'] = normals, corners
    return b'local-ai'.ljust(80) + struct.pack('<I', len(rows)) + rows.tobytes()


def views_sheet(pictures):
    """네 방향 그림(앞·왼쪽·뒤·오른쪽)을 2×2 한 장으로. 넷에서 모델이 차지하는 자리만 같은 크기로 남김"""
    borrow_imaging()
    from PIL import Image, ImageChops

    def flat(data):                                        # Blender가 그린 것은 바탕이 투명함
        picture = Image.open(io.BytesIO(data)).convert('RGBA')
        return Image.alpha_composite(Image.new('RGBA', picture.size, (*VIEW_BACK, 255)), picture).convert('RGB')
    sides = [flat(p) for p in pictures]
    boxes = [b for b in (ImageChops.difference(p, Image.new('RGB', p.size, VIEW_BACK)).getbbox() for p in sides) if b]
    if boxes:
        wide, tall = sides[0].size
        gap = wide // 25
        box = (max(0, min(b[0] for b in boxes) - gap), max(0, min(b[1] for b in boxes) - gap),
               min(wide, max(b[2] for b in boxes) + gap), min(tall, max(b[3] for b in boxes) + gap))
        sides = [p.crop(box) for p in sides]
    w, h = sides[0].size
    sheet = Image.new('RGB', (w * 2 + 6, h * 2 + 6), (216, 220, 227))
    for i, p in enumerate(sides[:4]):
        sheet.paste(p, (i % 2 * (w + 6), i // 2 * (h + 6)))
    return sheet


def find_blender():
    """깔려 있는 가장 새 Blender. 없으면 None"""
    found = [(tuple(int(n) for n in m[1].split('.')), p) for p in glob.glob(os.path.join(os.environ.get('ProgramFiles', r'C:\Program Files'), 'Blender Foundation', 'Blender *', 'blender.exe'))
             if (m := re.search(r'Blender (\d+(?:\.\d+)*)\\blender\.exe$', p))]
    return max(found)[1] if found else None


def make_room(job, need=TIDY_MEMORY):
    """그래픽 메모리가 모자라면 ComfyUI가 쥐고 있는 모델을 내림 (다음에 만들 때 다시 올림)"""
    def enough():
        _gpu['at'] = 0
        got = gpu_memory()
        return got['total'] is None or got['total'] - got['used'] > need
    if enough():
        return
    try:
        call(COMFY + '/free', {'unload_models': True, 'free_memory': True}, raw=True)
    except OSError:
        return
    until = time.time() + 15
    while time.time() < until and not enough():
        job.check()
        time.sleep(1)


def run_program(job, engines, command, folder, limit):
    """Blender나 SkinTokens를 화면 없이 끝까지 돌림. 하는 말은 folder의 log.txt에. 실패하면 RuntimeError, 너무 오래 걸리면 TimeoutError"""
    name, process = os.path.join(folder, 'log.txt'), None
    try:
        with open(name, 'wb') as out:
            process = subprocess.Popen(command, stdout=out, stderr=out, stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
            until = time.time() + limit
            while process.poll() is None:
                job.check()
                if time.time() > until:
                    raise TimeoutError(f'{os.path.basename(command[0])} took too long')
                engines.touch()
                time.sleep(0.5)
        if process.returncode:
            with open(name, encoding='utf-8', errors='replace') as f:
                raise RuntimeError(f'{os.path.basename(command[0])} ended with {process.returncode}: ' + f.read()[-1500:])
    finally:
        if process and process.poll() is None:
            kill_tree(process.pid)
            process.wait(10)


def run_blender(job, engines, blender, script, folder, options):
    run_program(job, engines, [blender, '-b', '--factory-startup', '--python-exit-code', '3', '-P', script, '--', folder, json.dumps(options)], folder, TIDY_TIMEOUT)


def true_metal(job, engines, made, color, metal):
    """새로 칠한 금속 그림에서 벨벳·깃털처럼 금속이 아닌 곳의 금속을 지움 (metal.py, 30초쯤). 무엇으로 되어 있는지는 대화 모델이 봄.
    → (금속 그림, 반사를 낮출지). 보지 못하면 받은 그림 그대로"""
    import metal as rules
    from PIL import Image
    looks = {k: [Image.open(io.BytesIO(d)).convert('RGB') for node, d, _ in made if node == k] for k in ('color_look', 'metal_look', 'shape_look')}
    if not looks['color_look'] or len({len(v) for v in looks.values()}) > 1:
        return metal, False
    until = time.time() + METAL_SECONDS

    def ask(system, text, form, pictures):
        job.check()
        engines.touch()
        if time.time() > until:
            return None
        try:
            got = call(OLLAMA + '/api/chat', {'model': MODEL, 'stream': False, 'think': False, 'keep_alive': 60, 'options': {'num_ctx': CONTEXT, 'temperature': 0}, 'format': form,
                                              'messages': [{'role': 'system', 'content': system}, {'role': 'user', 'content': text, 'images': [base64.b64encode(jpeg(p, 1024, 90)).decode() for p in pictures]}]}, 60)
            answer = json.loads(got['message']['content'])
            return answer if isinstance(answer, dict) else None
        except (OSError, ValueError, KeyError, TypeError) as e:
            log.warning('looking at the material failed: %s', e)
    job.note('진짜 금속인 곳을 가리는 중 (30초쯤 걸려요)')
    if not eye_ready(job, engines):
        return metal, False
    try:
        centers, wipe, found, _ = rules.judge(looks['color_look'], looks['metal_look'], looks['shape_look'], ask)
        log.info('metal: %s', found)
        return (metal, False) if centers is None else (rules.clean(color, metal, centers, wipe), rules.soft(found))
    finally:
        with contextlib.suppress(OSError):                 # 이어서 Blender가 그래픽 메모리를 씀
            call(OLLAMA + '/api/generate', {'model': MODEL, 'keep_alive': 0}, 10)


def paint_model(job, engines, blender, picture, folder, side, label):
    """다듬은 모델의 색과 금속·거칠기를 정면 그림 picture를 보고 UltraTex로 새로 칠함 (2분쯤. 모양과 요철은 그대로).
    UltraTex가 금속으로 잘못 칠한 천·깃털은 바로잡음 (true_metal).
    folder에 있는 tidy.py의 결과를 새 색으로 바꾸고 True를, 하지 못하면 folder를 그대로 두고 False를 돌려줌"""
    model, inside = None, os.path.join(folder, 'paint')
    try:
        borrow_imaging()
        from PIL import Image
        with open(os.path.join(folder, 'model.glb'), 'rb') as f:
            model = upload(f.read(), f'yeye-{job.id}.glb', '3d')
        flow = build_workflow('repaint', '', pictures=[upload_picture(picture, job, 0)])
        for node in flow.values():
            if 'model_file' in node['inputs']:
                node['inputs']['model_file'] = model
            if node['class_type'] == 'BakeTextureFromViews':
                node['inputs']['resolution'] = side
        if {'color_views', 'metal_views', 'shape'} <= set(flow):                # 펼치기 전 여섯 방향의 색·금속·모델 자리도 받아 true_metal이 봄
            flow['shape_mask'] = {'class_type': 'MaskToImage', 'inputs': {'mask': ['shape', 1]}}
            for name, source in (('color_look', 'color_views'), ('metal_look', 'metal_views'), ('shape_look', 'shape_mask')):
                flow[name] = {'class_type': 'SaveImage', 'inputs': {'images': [source, 0], 'filename_prefix': 'yeye/repaint'}}
        made = run_workflow(job, engines, flow, label)
        maps = {node: Image.open(io.BytesIO(data)).convert('RGB') for node, data, _ in made if node in ('color', 'metal')}
        soft = False
        try:
            maps['metal'], soft = true_metal(job, engines, made, maps['color'], maps['metal'])
        except Stop:
            raise
        except Exception:                                  # 가리지 못해도 새로 칠한 색은 씀
            job.check()
            log.exception('metal check failed')
        os.makedirs(inside, exist_ok=True)
        for name in ('color', 'metal'):                    # 다듬을 때처럼 JPEG로
            with open(os.path.join(inside, name + '.jpg'), 'wb') as f:
                f.write(jpeg(maps[name], side, 93))
        for name in ('model.blend', 'result.json'):
            shutil.copy(os.path.join(folder, name), inside)
        job.note('새 색을 입히는 중')
        make_room(job)
        run_blender(job, engines, blender, TIDY, inside, {'paint': True, 'soft': soft, 'part': not os.path.isfile(os.path.join(folder, 'view_0.png'))})
        for name in os.listdir(inside):
            if name in ('model.glb', 'model.blend', 'result.json') or name.startswith('view_'):
                os.replace(os.path.join(inside, name), os.path.join(folder, name))
        return True
    except Stop:
        raise
    except Exception:                                      # 칠하지 못해도 만든 모델은 보내야 함
        job.check()
        log.exception('repainting failed')
        return False
    finally:
        shutil.rmtree(inside, ignore_errors=True)
        if model:
            with contextlib.suppress(OSError):
                os.remove(os.path.join(COMFY_INPUT, *model.split('/')))


def refine_model(job, engines, blender, data, detail, upright, picture=None):
    """Blender로 바로 세우고(upright) 면을 줄여 다시 구움 (tidy.py, 1분쯤). picture가 있으면 그것을 보고 색을 다시 칠함.
    ({파일 이름: 내용}, 네 방향 그림, 알아낸 것)을, 실패하면 None을 돌려줌"""
    folder = os.path.join(job.dir, 'tidy')
    os.makedirs(folder, exist_ok=True)
    job.note('Blender로 다듬는 중 (1분쯤 걸려요)')
    options = {'upright': upright, 'faces': TIDY_FACES, 'side': TIDY_SIDES[detail], 'print_mm': PRINT_MM}

    def read(name):
        with open(os.path.join(folder, name), 'rb') as f:
            return f.read()
    try:
        with open(os.path.join(folder, 'raw.glb'), 'wb') as f:
            f.write(data)
        make_room(job)
        run_blender(job, engines, blender, TIDY, folder, options)
        painted = picture is not None and paint_model(job, engines, blender, picture, folder, TIDY_SIDES[detail], '색을 다시 칠하는 중 (2분쯤 걸려요)')
        got = {n: read(n) for n in ('model.glb', 'model.blend', 'model.stl')}, [read(f'view_{i}.png') for i in range(4)], json.loads(read('result.json'))
        got[2]['repaint'] = painted
        log.info('model refined: %s', got[2])
        return got
    except Stop:
        raise
    except Exception:
        log.exception('refining failed')
        return None
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def make_model(job, engines, prompt, detail, pictures, upright=True, repaint=False):
    """사진 한 장을 3D 모델로. 사진이 없으면 prompt로 그림을 먼저 그림. upright: 기울어 나온 모델을 바로 세움. repaint: 색을 다시 칠함.
    job.made의 repaint는 다시 칠해 달라고 했을 때만 있고, 칠하지 못했으면 False"""
    detail = detail if detail in DETAILS else 'fine'
    if pictures:
        picture = pictures[0]
        engines.need('comfyui', job)
    else:
        english = in_english(job, engines, prompt)
        engines.need('comfyui', job)
        _, picture, _ = run_workflow(job, engines, build_workflow('klein_t2i', english.rstrip(' .') + '.' + MODEL_PICTURE, SHAPES['square']), '먼저 그림을 그리는 중')[0]
    flow = build_workflow('model', '', pictures=[upload_picture(picture, job, 0)])
    for node in flow.values():
        if 'target_resolution' in node['inputs']:
            node['inputs']['target_resolution'] = DETAILS[detail]
    label, blender, better = f"3D 모델을 만드는 중 ({'2' if detail == 'fine' else '1'}분쯤 걸려요)", find_blender(), None
    whole, made = None, []
    pick = lambda made, name: [data for node, data, _ in made if node == name]
    if blender:                                            # 가벼운 모델과 네 방향 그림은 다듬은 것으로 만드므로 빼고 맡김
        whole = pick(run_workflow(job, engines, {n: v for n, v in flow.items() if n not in ('light', 'views')}, label), 'model')[0]
        better = refine_model(job, engines, blender, whole, detail, upright, picture if repaint else None)
    job.made = {'kind': 'model', 'prompt': prompt, 'detail': detail, 'upright': upright, **({'repaint': bool(better and better[2].get('repaint'))} if repaint else {})}
    if better:
        files, views, about = better
        job.made.update(faces=about['faces'], **({'tilt': about['tilt']} if 'tilt' in about else {}))
    else:
        try:                                               # Blender가 없거나 실패함: ComfyUI로. 이미 받은 모델은 다시 맡기지 않음 (가져온 파일을 지웠으므로)
            made = run_workflow(job, engines, {n: v for n, v in flow.items() if n != 'model' or whole is None}, label)
        except (Refused, OSError):
            if whole is None:
                raise
            log.exception('light model failed')
        whole, views = whole or pick(made, 'model')[0], pick(made, 'views')
    job.note('마무리하는 중')

    def attempt(work):                                     # 다듬지 못해도 만든 모델은 보내야 함
        try:
            return work()
        except Exception:
            log.exception('model file failed')

    def show():
        from PIL import Image
        job.add_file('source.jpg', jpeg(Image.open(io.BytesIO(picture)).convert('RGB'), 1024, 84))
        sheet = views_sheet(views)
        job.add_file('views.jpg', jpeg(sheet, 1280, 84))
        add_small(job, sheet)
    if better:
        light = attempt(lambda: slim_glb(files['model.glb'], LIGHT_SIDE)) or files['model.glb']
    else:
        files = {'model.glb': attempt(lambda: slim_glb(whole)) or whole, 'model.stl': attempt(lambda: glb_to_stl(whole))}
        if files['model.stl']:
            job.made['faces'] = (len(files['model.stl']) - 84) // 50
        light = next(iter(pick(made, 'light')), None)
        light = (attempt(lambda: slim_glb(light)) or light) if light else files['model.glb']
    job.add_file('light.glb', light)
    job.made['sizes'] = {}
    for name, data in files.items():
        if data:
            job.add_file(name, data)
            job.made['sizes'][name.split('.')[1]] = len(data)
    attempt(show)


def find_parts(job, engines, picture, known, said):
    """그림을 대화 모델에게 보여 주고 따로 만들 부품을 찾음. known이 있으면 said대로 그 목록을 고침. (몸의 자리, 부품들)"""
    import parts
    from PIL import Image
    text = parts.CHANGE.format(known=json.dumps(known, ensure_ascii=False), said=said) if said else 'List the parts of this character.'
    shown = base64.b64encode(jpeg(Image.open(io.BytesIO(picture)).convert('RGB'), 1024, 92)).decode()
    engines.need('ollama', job)
    job.note('나눌 부품을 찾는 중')
    make_room(job, FIND_MEMORY)
    try:
        got = call(OLLAMA + '/api/chat', {'model': MODEL, 'stream': False, 'think': False, 'keep_alive': 0, 'options': {'num_ctx': CONTEXT, 'temperature': 0}, 'format': parts.FORM,
                                          'messages': [{'role': 'system', 'content': parts.FIND}, {'role': 'user', 'content': text, 'images': [shown]}]}, 240)
        found = parts.tidy_found(json.loads(got['message']['content']))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        job.check()
        log.warning('finding parts failed: %s', e)
        raise Refused('부품을 찾지 못했어요. 다시 해 주세요.') from None
    job.check()
    log.info('parts found: %s', [(p['thing'], p['place'], p['hold']) for p in found[1]])
    return found


def plan_parts(job, engines, prompt, pictures, detail, upright, known, body, said, repaint=False):
    """3D 부품 나누기의 첫 단계: 부품을 찾아 하나씩 따로 그려 보여 줌. 만드는 것은 사용자가 확인한 뒤 make_split.
    다시 그릴 때(body가 있음): pictures는 [오려 낸 그림, 앞서 그린 부품들], known은 그 목록, said는 고칠 말(비었으면 같은 목록을 새로 그림)"""
    if not find_blender():
        raise Refused('부품을 나눠 만들려면 PC에 Blender가 있어야 해요.')
    borrow_imaging()
    import parts
    from PIL import Image
    if body:
        cut, old = pictures[0], dict(zip((p['look'] for p in known), pictures[1:]))
        if said or not known:
            _, found = find_parts(job, engines, cut, known, said)
        else:
            found, old = known, {}
        job.add_file('source.jpg', jpeg(Image.open(io.BytesIO(cut)).convert('RGB'), 1024, 90))
        engines.need('comfyui', job)
    else:
        old = {}
        if pictures:
            picture = pictures[0]
            engines.need('comfyui', job)
        else:
            english = in_english(job, engines, prompt)
            engines.need('comfyui', job)
            _, picture, _ = run_workflow(job, engines, build_workflow('klein_t2i', english.rstrip(' .') + '.' + MODEL_PICTURE, SHAPES['square']), '먼저 그림을 그리는 중')[0]
        job.add_file('source.jpg', jpeg(Image.open(io.BytesIO(picture)).convert('RGB'), 1024, 90))
        _, cut, _ = run_workflow(job, engines, parts.cut_workflow(build_workflow('model', '', pictures=[upload_picture(picture, job, 0)])), '배경을 지우는 중')[0]
        body, found = find_parts(job, engines, cut, None, '')
        engines.need('comfyui', job)
    job.add_file('cut.png', cut)
    drawn, name = [], None
    for i, p in enumerate(found, 1):
        data = old.get(p['look'])                          # 고치지 않은 부품은 그린 것을 그대로
        if data is None:
            text, seen = parts.part_text(p)
            if seen:
                name = name or upload_picture(cut, job, 1)
            flow = build_workflow('klein_edit', text, None, [name]) if seen else build_workflow('klein_t2i', text, SHAPES['square'])
            _, data, _ = run_workflow(job, engines, flow, f"부품을 그리는 중: {p['name']} ({len(found)}개 중 {i}번째)")[0]
            data = jpeg(Image.open(io.BytesIO(data)).convert('RGB'), 1024, 94)
        job.add_file(f'part{i}.jpg', data)
        drawn.append(Image.open(io.BytesIO(data)).convert('RGB').resize((384, 384)))
    if drawn:                                              # Claude에게 보여 줄 것: 부품을 차례로 한 줄에
        board = Image.new('RGB', (392 * len(drawn) - 8, 384), (255, 255, 255))
        for i, picture in enumerate(drawn):
            board.paste(picture, (392 * i, 0))
        add_small(job, board)
    job.made = {'kind': 'parts', 'prompt': prompt, 'detail': detail if detail in DETAILS else 'fine', 'upright': upright, 'body': body, 'parts': found, **({'repaint': True} if repaint else {})}


def build_piece(job, engines, blender, picture, label, folder, resolution, options, paint_label=''):
    """그림 한 장 → 다듬은 3D 하나 (folder에 model.blend·model.glb·model.stl). 다듬지 못하면 한 번 더 만들어 봄.
    paint_label이 있으면 색도 다시 칠함. 칠했는지를 돌려줌"""
    os.makedirs(folder, exist_ok=True)
    for attempt in (1, 2):
        flow = {n: v for n, v in build_workflow('model', '', pictures=[upload_picture(picture, job, 0)]).items() if n not in ('light', 'views')}
        for node in flow.values():
            if 'target_resolution' in node['inputs']:
                node['inputs']['target_resolution'] = resolution
        data = next(d for node, d, _ in run_workflow(job, engines, flow, label) if node == 'model')
        try:
            with open(os.path.join(folder, 'raw.glb'), 'wb') as f:
                f.write(data)
            make_room(job)
            run_blender(job, engines, blender, TIDY, folder, {'part': True, 'print_mm': PRINT_MM, **options})
            os.remove(os.path.join(folder, 'raw.glb'))
            return bool(paint_label) and paint_model(job, engines, blender, picture, folder, options['side'], paint_label)
        except (OSError, RuntimeError):
            job.check()
            log.exception('refining a part failed (%s)', attempt)
    raise Refused('부품을 다듬지 못했어요. 다시 만들어 주세요.')


def add_skeleton(job, engines, folder):
    """몸에 넣을 뼈대를 만듦 (skeleton.py, 1~2분: 손가락이 없으면 다시 만듦). SkinTokens가 없거나 실패하면 뼈대 없이 조립함"""
    if not os.path.isfile(SKIN_PYTHON):
        log.warning('SkinTokens is not installed: no skeleton')
        return
    job.note('뼈대를 넣는 중 (1~2분 걸려요)')
    make_room(job, 6000)
    try:
        run_program(job, engines, [SKIN_PYTHON, '-X', 'utf8', SKELETON, os.path.join(folder, 'mesh.npz'), os.path.join(folder, 'rig.npz')], folder, SKELETON_TIMEOUT)
    except (OSError, RuntimeError):
        job.check()
        log.exception('skeleton failed')
    with contextlib.suppress(OSError):
        with open(os.path.join(folder, 'log.txt'), encoding='utf-8', errors='replace') as f:
            log.info('skeleton: %s', ' / '.join(line.strip() for line in f if 'fingers' in line or 'failed' in line)[:600])


def make_split(job, engines, prompt, detail, pictures, upright, body, chosen, kept, repaint=False):
    """확인한 부품을 나눠 만들어 조립함. pictures: [오려 낸 그림, 고른 부품의 그림들], chosen: 고른 부품, kept: 몸에 붙여 두기로 한 것"""
    blender = find_blender()
    if not blender:
        raise Refused('부품을 나눠 만들려면 PC에 Blender가 있어야 해요.')
    borrow_imaging()
    import parts
    from PIL import Image
    detail = detail if detail in DETAILS else 'fine'
    engines.need('comfyui', job)
    _, alone, _ = run_workflow(job, engines, build_workflow('klein_edit', parts.body_text(chosen, kept), None, [upload_picture(pictures[0], job, 0)]), '몸만 따로 그리는 중')[0]
    folder, count = os.path.join(job.dir, 'pieces'), len(chosen) + 1
    inside = lambda *names: os.path.join(folder, *names)

    def read(*names):
        with open(inside(*names), 'rb') as f:
            return f.read()
    said = lambda what, name, i: f'{what} 중: {name} ({count}개 중 {i + 1}번째)'
    painting = lambda name, i: said('색을 다시 칠하는', name, i) if repaint else ''
    try:
        painted = [build_piece(job, engines, blender, alone, said('3D로 만드는', '몸', 0), inside('body'), DETAILS[detail],
                               {'upright': upright, 'faces': BODY_FACES, 'side': TIDY_SIDES[detail]}, painting('몸', 0))]
        for i, (p, picture) in enumerate(zip(chosen, pictures[1:]), 1):
            painted.append(build_piece(job, engines, blender, picture, said('3D로 만드는', p['name'], i), inside(f'part{i}'), PART_DETAIL,
                                       {'upright': False, 'faces': PART_FACES, 'thin_faces': THIN_FACES, 'side': TIDY_SIDES[detail] // 2, 'print_faces': PART_PRINT_FACES}, painting(p['name'], i)))
        add_skeleton(job, engines, inside('body'))
        job.note('조립하는 중')
        make_room(job)
        try:
            run_blender(job, engines, blender, ASSEMBLE, folder, {'print_mm': PRINT_MM, 'who': body, 'parts': [{**p, 'folder': f'part{i}'} for i, p in enumerate(chosen, 1)]})
        except (OSError, RuntimeError):
            job.check()
            log.exception('assembling failed')
            raise Refused('부품을 조립하지 못했어요. 다시 만들어 주세요.') from None
        about, whole = json.loads(read('result.json')), read('model.glb')
        log.info('parts assembled: %s', about)
        job.note('마무리하는 중')
        pack = io.BytesIO()
        with zipfile.ZipFile(pack, 'w', zipfile.ZIP_STORED) as box:             # GLB는 이미 눌려 있음
            for i, name in enumerate(['몸', *(p['name'] for p in chosen)]):
                clean = re.sub(r'[\\/:*?"<>|\x00-\x1f]', '', name).strip(' .') or '부품'
                box.write(inside(f'part{i}' if i else 'body', 'model.glb'), f'{i + 1}_{clean}.glb')
        files = {'model.glb': whole, 'model.blend': read('model.blend'), 'model.stl': read('model.stl'), 'parts.zip': pack.getvalue()}
        job.add_file('light.glb', slim_glb(whole, LIGHT_SIDE))
        for name, data in files.items():
            job.add_file(name, data)
        flat = lambda data, side: jpeg(Image.open(io.BytesIO(data)).convert('RGB'), side, 84)
        job.add_file('source.jpg', flat(pictures[0], 1024))
        job.add_file('part0.jpg', flat(alone, 512))
        for i, picture in enumerate(pictures[1:], 1):
            job.add_file(f'part{i}.jpg', flat(picture, 512))
        sheet = views_sheet([read(f'view_{i}.png') for i in range(4)])
        job.add_file('views.jpg', jpeg(sheet, 1280, 84))
        add_small(job, sheet)
        job.made = {'kind': 'model', 'prompt': prompt, 'detail': detail, 'upright': upright, 'faces': about['faces'], 'bones': about['bones'], 'pieces': [p['name'] for p in chosen],
                    **({'repaint': all(painted)} if repaint else {}), **({'tilt': about['tilt']} if 'tilt' in about else {}), 'sizes': {('zip' if n == 'parts.zip' else n.split('.')[1]): len(d) for n, d in files.items()}}
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def split_model(job, engines, prompt, pictures):
    """부품 나누기로 온 요청을 바르게 고쳐 plan_parts(찾아 그리기)나 make_split(만들기)로"""
    import parts
    spec = job.spec
    clean = lambda key: [p for p in map(parts.tidy_part, spec.get(key) or []) if p][:parts.MOST]
    known, body, upright, repaint = clean('parts'), parts.tidy_box(spec.get('body')), spec.get('upright') is not False, spec.get('repaint') is True
    if (known or body) and (body is None or len(pictures) != len(known) + 1):
        raise Refused('부품 목록이 맞지 않아요. 부품을 다시 찾아 주세요.')
    if spec['kind'] == 'parts':
        plan_parts(job, engines, prompt, pictures, spec.get('detail'), upright, known, body, str(spec.get('said') or '').strip(), repaint)
    else:
        make_split(job, engines, prompt, spec.get('detail'), pictures, upright, body, known, clean('kept'), repaint)


def dot_ideas(job, engines, prompt, what):
    """부탁받은 것을 조금씩 다르게 풀어 쓴 영어 설명 DOTS개. 대화 모델이 못 하면 옮기기만 한 같은 글로"""
    noun, thing, more = DOT_KINDS[what]
    rules = DOT_IDEAS.format(what=noun, thing=thing, count=DOTS, more=more)
    props = {'descriptions': {'type': 'array', 'items': {'type': 'string'}, 'minItems': DOTS, 'maxItems': DOTS}}
    engines.need('ollama', job)
    job.note('네 가지 모습을 구상하는 중')
    try:
        got = call(OLLAMA + '/api/chat', {'model': MODEL, 'stream': False, 'think': False, 'options': {'num_ctx': CONTEXT, 'temperature': 0.8},
                                          'format': {'type': 'object', 'properties': props, 'required': list(props)},
                                          'messages': [{'role': 'system', 'content': rules}, {'role': 'user', 'content': prompt}]}, 120)
        ideas = [str(i).strip().rstrip('.') for i in json.loads(got['message']['content'])['descriptions'] if str(i).strip()][:DOTS]
    except (OSError, ValueError, KeyError, TypeError) as e:
        log.warning('dot ideas failed: %s', e)
        ideas = []
    job.check()
    if len(ideas) < DOTS:
        ideas += [in_english(job, engines, prompt).rstrip(' .')] * (DOTS - len(ideas))
    return ideas


def make_dots(job, engines, prompt, what, pictures):
    """도트 네 장: 그림마다 dots.SIZES 크기의 투명 PNG(dot1_48.png)와 걷기를 만들 때 쓸 원래 그림(raw1.jpg). 붙인 사진이 있으면 그것을 다시 그림"""
    borrow_imaging()
    import dots
    from PIL import Image
    what = what if what in DOT_KINDS else 'item'
    style = dots.HERO if what == 'hero' else dots.ITEM
    if pictures:
        said = in_english(job, engines, prompt).rstrip(' .') if prompt else ''
        ideas = [('the same subject. ' + said).rstrip(' .')] * DOTS
    else:
        ideas = dot_ideas(job, engines, prompt, what)
    engines.need('comfyui', job)
    names = [upload_picture(p, job, i) for i, p in enumerate(pictures[:1])]
    made, colors, spare = [], [], 2                        # spare: 도트로 바꾸지 못한 그림을 다시 그려 보는 횟수
    line = list(ideas)
    while line:
        idea = line.pop(0)
        words = style.format(what=idea, back=dots.backdrop(idea))
        flow = build_workflow('klein_edit', dots.REDRAW + words, None, names) if names else build_workflow('klein_t2i', words, SHAPES['square'])
        data = run_workflow(job, engines, flow, f'그림을 그리는 중 ({len(ideas)}장 중 {len(made) + 1}번째)')[0][1]
        try:
            got = dots.picture(data)
        except dots.NotFound:
            log.warning('no subject in the picture: %s', idea[:200])
            if spare:
                spare -= 1
                line.append(idea)
            continue
        made.append(got)
        n = len(made)
        colors.append({size: dots.colors_of(p) for size, p in got.items()})
        for size, p in got.items():
            job.add_file(f'dot{n}_{size}.png', dots.png(p))
        job.add_file(f'raw{n}.jpg', jpeg(Image.open(io.BytesIO(data)).convert('RGB'), 1024, 92))
    if not made:
        raise Refused('도트로 바꿀 그림이 나오지 않았어요. 설명을 바꿔 다시 해 주세요.')
    add_small(job, dots.board([p[64 if what == 'hero' else 48] for p in made], 2, 264))
    job.made = {'kind': 'dots', 'prompt': prompt, 'what': what, 'count': len(made), 'colors': colors}


def make_walk(job, engines, pictures, rest, again=None):
    """캐릭터의 걷기. pictures[0]은 make_dots의 raw 그림. 옆모습으로 고쳐 그림 → 제자리에서 걷는 영상 → 여덟 장.
    오른쪽을 만들고 왼쪽은 뒤집음. rest: 나머지 여섯 방향을 만들어 pictures[1](먼저 만든 walk-right.png)과 한 시트로.
    again: {'view': 다시 만들 방향(dots.TURN), 'views': 이미 있는 방향들, 'ms'}. pictures[1]은 그 시트이고, 그 방향(뒤집은 쪽도)만 새로 만들어 바꿈"""
    borrow_imaging()
    import dots
    from PIL import Image
    if not pictures or (rest or again) and len(pictures) < 2:
        raise Refused('걷게 할 캐릭터 그림이 없어요.')
    source = pictures[0]
    engines.need('comfyui', job)
    try:
        allowed = dots.used_colors(dots.picture(source, (dots.WALK_SIZE,))[dots.WALK_SIZE])
        # 그림의 바탕 색: 왼쪽 위 구석. 초록이 가장 세면 초록 바탕
        red, green, _ = Image.open(io.BytesIO(source)).convert('RGB').resize((64, 64)).getpixel((1, 1))
    except dots.NotFound:
        raise Refused('이 그림에서 캐릭터를 찾지 못했어요.') from None
    back, lines, times = 'green' if green > red else 'magenta', {}, {}
    if rest:
        lines['right'] = dots.cut(Image.open(io.BytesIO(pictures[1])).convert('RGBA'))
        lines['left'] = dots.flip(lines['right'])
    views = [v for v in dots.TURN if (v != 'right') == rest]
    if again:
        have, views = again.get('views'), [again.get('view')]
        sheet = Image.open(io.BytesIO(pictures[1])).convert('RGBA')
        if views[0] not in dots.TURN or not isinstance(have, list) or not set(have) <= set(dots.VIEWS) or sheet.size != (dots.WALK_SIZE * dots.FRAMES, dots.WALK_SIZE * len(have)):
            raise Refused('다시 만들 걷기를 찾지 못했어요.')
        lines = {v: dots.cut(sheet.crop((0, i * dots.WALK_SIZE, sheet.width, (i + 1) * dots.WALK_SIZE))) for i, v in enumerate(have)}
    for i, view in enumerate(views):
        where = f' ({len(views)}방향 중 {i + 1}번째)' if rest else ''
        side = run_workflow(job, engines, build_workflow('klein_edit', dots.TURN[view] + dots.KEEP.format(back=back), None, [upload_picture(source, job, 0)]),
                            f'{VIEW_NAMES[view]}을 그리는 중{where}')[0][1]
        seen, facing = dots.SEEN[view]
        flow = build_workflow('video', dots.WALK.format(view=seen, facing=facing, back=back), SHAPES['square'], [upload_picture(side, job, 1)])
        film = run_workflow(job, engines, flow, f'걷는 모습을 만드는 중{where}')[0][1]
        job.note(f'도트로 바꾸는 중{where}')
        try:
            lines[view], times[view] = dots.walk(dots.frames_of(film), allowed)
        except dots.NotFound:
            log.warning('no walk found: %s', view)
            continue
        if view in dots.MIRROR:
            lines[dots.MIRROR[view]], times[dots.MIRROR[view]] = dots.flip(lines[view]), times[view]
    if not times:
        raise Refused('걷는 모습이 제대로 나오지 않았어요. 다시 해 주세요.')
    ms = round(sum(times.values()) / len(times) / 10) * 10  # 방향마다 걸음의 빠르기가 같게 (GIF는 10ms 단위)
    if again and set(lines) - set(times) and type(again.get('ms')) is int and 20 <= again['ms'] <= 1000:
        ms = again['ms']                                    # 그대로 두는 방향의 빠르기에 맞춤
    order = [v for v in dots.VIEWS if v in lines]
    for view in order:
        job.add_file(f'walk-{view}.png', dots.png(dots.strip(lines[view])))
        job.add_file(f'walk-{view}.gif', dots.gif(lines[view], ms))
    job.add_file('sheet.png', dots.png(dots.stack([dots.strip(lines[v]) for v in order])))
    add_small(job, dots.board([f for v in order for f in lines[v]], dots.FRAMES, 96))
    job.made = {'kind': 'walk', 'prompt': '', 'views': order, 'ms': ms}


def pitch_command(repo):
    """정밀 분석을 돌리는 명령. 저장소를 모르거나 준비(tools/pitch_hq/setup.ps1)가 안 됐으면 None"""
    python, script = os.path.join(repo, '.venv-pitch', 'Scripts', 'python.exe'), os.path.join(repo, 'tools', 'pitch_hq', 'pitch_hq.py')
    return [python, '-X', 'utf8', '-W', 'ignore', script] if repo and os.path.isfile(python) and os.path.isfile(script) else None


def pitch_free(engines):
    """그래픽 카드가 한가한지. AI가 켜져 있으면 쥐고 있는 메모리는 make_room이 내리므로 바쁜지만 봄. 잴 수 없으면 한가한 것으로"""
    got = read_gpu()
    if got['total'] is None:
        return True
    return (got['load'] or 0) < PITCH_LOAD and (engines.on or got['total'] - got['used'] > PITCH_MEMORY)


def make_pitch(job, engines, repo, item):
    """녹음 하나(item: 'session:50'이나 'song:12')의 음정을 분석해 NAS에 올림"""
    command = pitch_command(repo)
    if not command or not PITCH_ITEM.fullmatch(str(item)):
        raise Refused('잘못된 요청이에요.')
    job.note('노래 음정을 분석하는 중')
    make_room(job, PITCH_MEMORY)
    os.makedirs(job.dir, exist_ok=True)
    run_program(job, engines, [*command, '--only', item], job.dir, PITCH_TIMEOUT)
    log.info('pitch: %s', item)


# ==========================================
# 블렌더 맡기기: 다른 PC의 Claude가 보낸 코드를 상자 안에서
# ==========================================
def inbox(job_id, number=None):
    """NAS가 일을 맡기기 전에 보내 둔 파일: 0은 이어 고칠 장면, 1부터는 받은 3D 파일"""
    folder = os.path.join(WORK, 'inbox-' + job_id)
    return folder if number is None else os.path.join(folder, str(number))


def folder_size(folder):
    total = 0
    for top, _, names in os.walk(folder):                  # 바로가기(junction)는 따라가지 않음
        for name in names:
            with contextlib.suppress(OSError):
                total += os.lstat(os.path.join(top, name)).st_size
    return total


def run_boxed(job, engines, blender, folder, log_path):
    """상자 안에서 blend.py를 끝까지. 가두지 못하면 Refused (가두지 않고는 절대 돌리지 않음)"""
    command = [blender, '-b', '--factory-startup', '--offline-mode', '--disable-autoexec', '-P', os.path.join(folder, 'blend.py'), '--', folder]
    try:
        boxed = box.Box(command, folder, log_path, BLEND_MEMORY)
    except (OSError, subprocess.SubprocessError):
        log.exception('box failed')
        raise Refused('블렌더를 안전하게 가두지 못해 시작하지 않았어요.') from None
    try:
        until, finishing, looked = time.time() + BLEND_SECONDS, False, time.time()
        while boxed.poll() is None:
            job.check()
            engines.touch()
            if not finishing and os.path.lexists(os.path.join(folder, 'ran')):
                finishing, until = True, time.time() + BLEND_FINISH
                job.note('모습을 그리고 파일을 만드는 중')
            if time.time() > until:
                raise Refused('마무리가 너무 오래 걸려 멈췄어요. 물체나 면의 수를 줄여 주세요.' if finishing else f'{BLEND_SECONDS // 60}분이 넘어 멈췄어요.')
            if time.time() - looked > 3:
                looked = time.time()
                if folder_size(folder) > BLEND_DISK:
                    raise Refused('파일을 너무 많이 만들어 멈췄어요.')
            time.sleep(0.3)
        return boxed.poll()
    finally:
        boxed.close()


def read_result(folder):
    """blend.py가 적은 result.json에서 쓸 것만. 맡긴 코드가 고쳐 적었을 수 있어 모양과 길이를 다시 봄"""
    path = os.path.join(folder, 'result.json')
    if not box.own(folder, path) or os.path.getsize(path) > 1_000_000:
        return None
    try:
        with open(path, encoding='utf-8') as f:
            got = json.load(f)
        number = lambda v: round(float(v), 3) if abs(float(v)) < 1e9 else 0
        words = lambda v, most: re.sub(r'[\x00-\x08\x0b-\x1f\x7f]', '', str(v or ''))[:most]
        out = {'error': words(got.get('error'), 60), 'why': words(got.get('why'), 3000), 'said': words(got.get('said'), 6000), 'size': [number(v) for v in (got.get('size') or [])[:3]],
               'faces': int(number(got.get('faces') or 0)), 'count': int(number(got.get('count') or 0)),
               'objects': [{'name': words(o['name'], 63), 'size': [number(v) for v in o['size'][:3]], 'at': [number(v) for v in o['at'][:3]], 'count': int(number(o['count']))}
                           for o in (got.get('objects') or [])[:40]]}
        return out
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def blend_outputs(folder):
    """보낼 파일들 {이름: 경로}: 정해진 이름과, 코드가 out 폴더에 남긴 것 가운데 정한 종류 (이름은 새로 지음)"""
    out = {name: os.path.join(folder, name) for name in BLEND_FILES}
    extra = os.path.join(folder, 'out')
    with contextlib.suppress(OSError):
        for name in sorted(os.listdir(extra)) if not os.path.isjunction(extra) else ():
            stem, ext = os.path.splitext(name.lower())
            if ext[1:] in BLEND_KINDS and len(out) < len(BLEND_FILES) + BLEND_EXTRA:
                stem = re.sub(r'[^a-z0-9_-]+', '-', stem).strip('-')[:20] or 'file'
                out.setdefault(f'out{len(out) - len(BLEND_FILES) + 1}-{stem}{ext}', os.path.join(extra, name))
    return {name: path for name, path in out.items() if box.own(folder, path) and 0 < os.path.getsize(path) <= BLEND_FILE}


def eye_ready(job, engines):
    """3D 수정 도구와 true_metal이 그림을 보여 줄 대화 모델을 켜 둠. → 볼 수 있는지 (안 되면 보는 것만 건너뛰고 나머지는 함)"""
    try:
        engines.need('ollama', job)
        make_room(job, FIND_MEMORY)
        if any(m.get('name') == MODEL for m in call(OLLAMA + '/api/ps', timeout=3).get('models') or []):
            return True                                    # 이미 올라가 있음
    except (Refused, OSError, ValueError) as e:
        log.warning('going on without the eye: %s', e)
        return False
    _gpu['at'] = 0
    got = gpu_memory()
    return got['total'] is not None and got['total'] - got['used'] > FIND_MEMORY


def fix_model(job, engines, spec):
    """받은 GLB(1번, 있으면 2번은 줄이기 전의 원본)를 3D 수정 도구로 고침. 블렌더는 도구가 상자에 가둬 돌림.
    → (도구가 남긴 말, 결과 요약, 전후 그림). 고른 모델은 1번 자리에 놓음"""
    want, count = spec['fix'], len(spec.get('files') or [])
    faces, kind = want.get('faces'), want.get('kind')
    if not 1 <= count <= 2 or any(f.get('ext') != '.glb' for f in spec['files']) or kind not in (None, 'cloth', 'solid') or faces is not None and not (type(faces) is int and 200 <= faces <= 200_000):
        raise Refused('잘못된 요청이에요.')
    if not MESH_FIX or not os.path.isfile(IMAGING_PYTHON):
        raise Refused('PC에 3D 수정 도구가 준비돼 있지 않아요.')
    eye = eye_ready(job, engines)
    work = os.path.join(job.dir, 'fix')
    out, model = os.path.join(work, 'out'), inbox(job.id, 1)
    os.makedirs(work)
    command = [IMAGING_PYTHON, '-X', 'utf8', MESH_FIX, model, *(['--ai', OLLAMA] if eye else ['--no-ai']), '--box', HERE, '--out', out]
    command += (['--src', inbox(job.id, 2)] if count == 2 else []) + (['--faces', str(faces)] if faces else []) + (['--kind', kind] if kind else []) + (['--check'] if want.get('check') is True else [])
    job.note('3D 모델의 흠을 재는 중' if want.get('check') is True else '3D 모델의 흠을 찾아 고치는 중 (2분쯤 걸려요)')
    try:
        try:
            run_program(job, engines, command, work, BLEND_SECONDS)
        except TimeoutError:
            raise Refused(f'{BLEND_SECONDS // 60}분이 넘어 멈췄어요.') from None
        except RuntimeError as e:
            log.warning('mesh fix failed: %s', e)
            why = str(e).strip().splitlines()[-1].partition(' ended with 1: ')[2]      # 도구가 스스로 그만둔 까닭은 한 줄 (뼈대가 든 모델 등)
            raise Refused('이 모델은 고치지 못했어요.' + (f' ({why})' if why and '블렌더에서 멈춤' not in why else '')) from None
        with open(os.path.join(out, 'report.json'), encoding='utf-8') as f:
            report = json.load(f)
        with open(os.path.join(work, 'log.txt'), encoding='utf-8', errors='replace') as f:
            said = '\n'.join(line.strip().replace(out.replace('\\', '/') + '/', '') for line in f if not line.strip().startswith('그림 ')).strip().removeprefix('1: ')
        if not eye:
            said += '\n로컬 AI는 건너뜀 (AI가 켜지지 않았거나 그래픽 메모리가 모자람)'
        with open(os.path.join(out, 'look.jpg'), 'rb') as f:
            look = f.read()
        best, table = report['best'], report['table']
        if report['files']:
            os.replace(os.path.join(out, report['files'][0]), model)
        return said, {'changed': bool(report['files']), 'check': want.get('check') is True, 'before': table['지금']['bad'], 'after': table[best]['bad'],
                      'faces': report['facts']['faces'], 'source': 'none' if count < 2 else 'unusable' if report['facts'].get('stranger') else 'used',
                      'eye': bool(report.get('ai')) and '건너뜀' not in report['ai']}, look
    finally:
        shutil.rmtree(work, ignore_errors=True)
        box.sweep()                                        # 취소해서 도구가 치우지 못한 상자


def fixed(job, engines, spec):
    """고친 뒤, 이어서 고칠 수 있는 장면과 그림들을 blend가 만들게 함. model.glb는 다시 내보낸 것이 아니라 도구가 만든 그대로"""
    said, about, look = fix_model(job, engines, spec)
    with open(inbox(job.id, 1), 'rb') as f:
        whole = f.read()
    blend(job, engines, {**spec, 'base': False, 'script': 'pass', 'view': None, 'files': spec['files'][:1]})
    sizes = {f['name']: f for f in job.files}
    for name, data in (('model.glb', whole), ('out1-before-after.jpg', look), ('small.jpg', look)):
        with open(os.path.join(job.dir, name), 'wb') as f:
            f.write(data)
        if name in sizes:
            sizes[name]['size'] = len(data)
        else:
            job.files.append({'name': name, 'size': len(data)})
    job.text, job.made['fix'], job.made['sizes']['glb'] = said, about, len(whole)


def make_blender(job, engines, spec):
    try:
        if isinstance(spec.get('fix'), dict):
            fixed(job, engines, spec)
        else:
            blend(job, engines, spec)
    finally:
        shutil.rmtree(inbox(job.id), ignore_errors=True)


def blend(job, engines, spec):
    """맡긴 코드(script)로 만들거나 앞의 장면(base)을 고침. view가 있으면 장면을 바꾸지 않고 그림 한 장으로.
    코드가 틀렸거나 멈췄으면 까닭을 job.text에 적고 Refused"""
    blender, script, view = find_blender(), spec.get('script'), spec.get('view')
    if not blender:
        raise Refused('PC에 Blender가 깔려 있지 않아요.')
    kinds = spec.get('files') or []
    if not isinstance(kinds, list) or len(kinds) > 3 or not all(isinstance(f, dict) and f.get('ext') in BLEND_IN for f in kinds) or not (
            isinstance(view, dict) if view else isinstance(script, str) and 0 < len(script) <= BLEND_SCRIPT):
        raise Refused('잘못된 요청이에요.')
    label, folder = str(spec.get('label') or '')[:60], os.path.join(job.dir, 'box')
    job.note('블렌더를 준비하는 중')
    os.makedirs(os.path.join(folder, 'out'))
    try:
        shutil.copy(BLEND, folder)
        try:
            if spec.get('base'):
                os.replace(inbox(job.id, 0), os.path.join(folder, 'base.blend'))
            for i, f in enumerate(kinds, 1):
                os.replace(inbox(job.id, i), os.path.join(folder, f"in-{i}{f['ext']}"))
        except OSError:
            raise Refused('PC가 파일을 받지 못했어요. 다시 해 주세요.') from None
        with open(os.path.join(folder, 'plan.json'), 'w', encoding='utf-8') as f:
            json.dump({'base': bool(spec.get('base')), 'view': view or None, 'files': [{'file': f"in-{i}{f['ext']}", 'name': str(f.get('name') or i)[:60]} for i, f in enumerate(kinds, 1)]}, f)
        if script and not view:
            with open(os.path.join(folder, 'script.py'), 'w', encoding='utf-8', newline='\n') as f:
                f.write(script)
        make_room(job)
        job.note('그림으로 뽑는 중' if view else '블렌더로 만드는 중')
        began, log_path = time.time(), os.path.join(job.dir, 'blender.log')
        code = run_boxed(job, engines, blender, folder, log_path)
        got, seconds = read_result(folder), round(time.time() - began)
        if not got:
            with contextlib.suppress(OSError), open(log_path, 'rb') as f:
                f.seek(max(0, os.path.getsize(log_path) - 1500))
                job.text = f.read().decode('utf-8', 'replace')
            log.warning('blender ended with %s and no result', code)
            raise Refused('블렌더가 도중에 꺼졌어요. 메모리를 너무 많이 썼을 수 있어요.')
        job.text = got['said'].strip()
        if got['error']:
            job.text = (job.text + '\n\n' + got['why']).strip()
            log.info('blender script failed: %s', got['error'])
            raise Refused({'Empty': '장면에 보이는 물체가 없어요.', 'Focus': '그 이름의 물체를 찾지 못했어요.', 'Files': '장면이나 받은 파일을 열지 못했어요.',
                           'Finish': '만든 것을 저장하지 못했어요.'}.get(got['error'], f"코드에 오류가 있어 만들지 못했어요. ({got['error']})"))
        files = blend_outputs(folder)
        if not ('image.png' in files if view else 'model.blend' in files):
            raise Refused('만든 파일이 없거나 너무 커요.')
        for name, path in files.items():
            os.replace(path, os.path.join(job.dir, name))
            job.files.append({'name': name, 'size': os.path.getsize(os.path.join(job.dir, name))})
        sizes = {f['name'].partition('.')[2]: f['size'] for f in job.files if f['name'].startswith('model.')}
        job.made = {'kind': 'image', 'prompt': label} if view else {'kind': 'blender', 'prompt': label, 'seconds': seconds, 'sizes': sizes, **{k: got[k] for k in ('faces', 'count', 'size', 'objects')}}
        log.info('blender: %s, %s files, %ss', 'picture' if view else 'made', len(files), seconds)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def run_workflow(job, engines, flow, label):
    """ComfyUI에 맡기고 끝날 때까지 기다려 결과 파일을 모두 [(만든 노드의 번호, 내용, 확장자)]로 돌려줌"""
    try:
        pid = call(COMFY + '/prompt', {'prompt': flow}, 30)['prompt_id']
    except urllib.error.HTTPError as e:
        log.error('workflow rejected: %s', e.read()[:1500])
        raise Refused('ComfyUI가 요청을 받지 않았어요.') from None
    job.note(label)
    until, result = time.time() + MAKE_TIMEOUT, None
    while result is None:
        if job.cancelled or time.time() > until:
            call(COMFY + '/queue', {'delete': [pid]}, raw=True)
            call(COMFY + '/interrupt', {}, raw=True)
            job.check()
            raise Refused('너무 오래 걸려 멈췄어요.')
        engines.touch()
        time.sleep(0.7)
        got = call(COMFY + '/history/' + pid, timeout=30).get(pid)
        status = (got or {}).get('status') or {}
        if status.get('status_str') == 'error':
            why = next((m[1].get('exception_message', '') for m in status.get('messages', []) if m[0] == 'execution_error'), '')
            log.error('workflow failed: %s', why[:1500])
            raise Refused('만들다가 오류가 났어요. ' + why.strip().split('\n')[0][:160])
        if status.get('completed'):
            result = got
    made = [(node, f) for node, out in result['outputs'].items() for v in out.values() if isinstance(v, list)
            for f in v if isinstance(f, dict) and f.get('filename') and f.get('type') == 'output']
    if not made:
        raise Refused('결과 파일이 없어요.')
    got = []
    for node, item in made:
        path = os.path.normpath(os.path.join(COMFY_OUTPUT, item.get('subfolder') or '', item['filename']))
        if not path.startswith(COMFY_OUTPUT + os.sep):
            raise Refused('결과 파일을 찾지 못했어요.')
        with open(path, 'rb') as f:
            got.append((node, f.read(), os.path.splitext(path)[1].lower()))
        os.remove(path)                                    # NAS가 보관하므로 PC에는 남기지 않음
    return got


def tool(name, description, **props):
    return {'type': 'function', 'function': {'name': name, 'description': description, 'parameters': {
        'type': 'object', 'required': ['prompt'],
        'properties': {'prompt': {'type': 'string', 'description': 'Detailed description in English'}, **props}}}}


SECONDS_PROP = {'type': 'integer', 'description': 'Length in seconds, only if the user gave one'}
SHAPE_PROP = {'type': 'string', 'enum': list(SHAPES), 'description': 'square unless the user or the subject calls for another shape'}


def chat(job, engines):
    """Gemma와 대화. 그림·영상·소리·3D를 부탁하면 모델이 도구를 불러 바로 만듦"""
    spec = job.spec
    messages = spec.get('messages') or []
    attached = [base64.b64decode(p) for p in (messages[-1].get('images') or [])] if messages else []
    last = [base64.b64decode(spec['last_image'])] if spec.get('last_image') else []
    tools = []
    if spec.get('tools', True):
        tools = [tool('make_picture', 'Draws a new picture and shows it to the user.', shape=SHAPE_PROP),
                 tool('make_video', 'Makes a 5 second video and shows it to the user. Starts from the attached picture if there is one.'),
                 tool('make_music', 'Makes a song or instrumental music and plays it to the user.', seconds=SECONDS_PROP,
                      lyrics={'type': 'string', 'description': "Only for a song with singing: short lyrics in the user's language with [Verse 1] and [Chorus] on their own lines"}),
                 tool('make_sound', 'Makes a sound effect or ambient sound (not music, not speech) and plays it to the user.', seconds=SECONDS_PROP)]
        about = {'from_picture': {'type': 'boolean', 'description': 'true: turn the attached picture, or the last picture shown, into 3D. false: make something new from the prompt'}}
        tools.append(tool('make_3d_model', 'Makes a 3D model of one object or character, for viewing, games or 3D printing, and shows it to the user.', **(about if attached or last else {})))
        if attached or last:
            tools.append(tool('edit_picture', 'Changes the attached picture, or the last picture shown, and shows the result.'))
    engines.need('ollama', job)
    job.note('생각하는 중')
    body = {'model': MODEL, 'stream': True, 'think': False, 'options': {'num_ctx': CONTEXT_DOCS if spec.get('docs') else CONTEXT},
            'messages': [{'role': 'system', 'content': spec.get('system') or SYSTEM}] + messages}
    if tools:
        body['tools'] = tools
    for attempt in (1, 2):
        try:
            wanted = stream_chat(job, engines, body)
            break
        except (OSError, Refused) as e:                    # 그래픽 메모리가 모자라 모델이 못 올라옴: ComfyUI 것을 비우고 한 번 더
            job.check()
            log.warning('chat failed (%s): %s', attempt, e)
            if attempt == 2:
                raise Refused('대화 모델이 답하지 못했어요. AI를 껐다가 다시 켜 주세요.') from None
            job.text = ''
            try:
                call(COMFY + '/free', {'unload_models': True, 'free_memory': True}, raw=True)
            except OSError:
                pass
            time.sleep(3)
    if not wanted:
        return
    args = wanted.get('arguments') or {}
    prompt = str(args.get('prompt') or '').strip() or messages[-1].get('content', '')
    kind = {'make_picture': 'image', 'edit_picture': 'edit', 'make_video': 'video', 'make_music': 'music', 'make_sound': 'sfx', 'make_3d_model': 'model'}.get(wanted.get('name'))
    if kind is None:
        raise Refused('대화 모델이 없는 기능을 불렀어요. 다시 말해 주세요.')
    if kind in SOUNDS:
        make_sound(job, engines, kind, prompt, str(args.get('lyrics') or ''), args.get('seconds'))
        return
    if kind == 'model':
        from_picture = str(args.get('from_picture', bool(attached))).lower() == 'true'
        make_model(job, engines, prompt, None, (attached or last)[:1] if from_picture else [])
        return
    pictures = {'image': [], 'edit': attached or last, 'video': attached}[kind]
    if kind == 'edit' and not pictures:
        kind = 'image'
    make(job, engines, kind, prompt, args.get('shape'), pictures)


def stream_chat(job, engines, body):
    """답을 받는 대로 job.text에 쌓고, 모델이 부른 첫 도구를 돌려줌 (없으면 None)"""
    req = urllib.request.Request(OLLAMA + '/api/chat', json.dumps(body).encode(), {'Content-Type': 'application/json'})
    wanted = None
    with urllib.request.urlopen(req, timeout=300) as r:
        for line in r:
            job.check()
            engines.touch()
            part = json.loads(line)
            if part.get('error'):
                raise Refused(part['error'])
            message = part.get('message') or {}
            if message.get('content'):
                job.note('답하는 중')
                job.text += message['content']
            for c in message.get('tool_calls') or []:
                wanted = wanted or c.get('function')
    return wanted


class Jobs:
    def __init__(self, engines, repo=''):
        self.engines, self.repo, self.all, self.line = engines, repo, {}, queue.Queue()
        self.lock, self.current = threading.Lock(), None
        shutil.rmtree(WORK, ignore_errors=True)
        box.sweep()
        threading.Thread(target=self._work, daemon=True).start()

    def busy(self):
        return self.current is not None or not self.line.empty()

    def add(self, spec):
        if not re.fullmatch(r'[0-9a-f]{32}', str(spec.get('id'))) or spec.get('kind') not in ('chat', 'image', 'edit', 'video', 'model', 'parts', 'dots', 'walk', 'pitch', 'blender', *SOUNDS):
            raise Refused('잘못된 요청이에요.')
        with self.lock:
            if spec['id'] in self.all:                     # 같은 요청을 다시 보냄: 하던 것을 그대로
                return self.all[spec['id']]
            job = self.all[spec['id']] = Job(spec)
        self.line.put(job)
        return job

    def _work(self):
        while True:
            job = self.line.get()
            self.current = job
            try:
                job.check()
                job.state = 'running'
                self.engines.touch()
                spec = job.spec
                if spec['kind'] == 'chat':
                    chat(job, self.engines)
                elif spec['kind'] in SOUNDS:
                    lyrics = spec.get('lyrics')
                    make_sound(job, self.engines, spec['kind'], str(spec.get('prompt') or ''), None if lyrics is None else str(lyrics), spec.get('seconds'))
                elif spec['kind'] == 'blender':
                    make_blender(job, self.engines, spec)
                elif spec['kind'] == 'pitch':
                    make_pitch(job, self.engines, self.repo, spec.get('item'))
                else:
                    pictures, prompt = [base64.b64decode(p) for p in spec.get('images') or []], str(spec.get('prompt') or '')
                    if spec['kind'] == 'dots':
                        make_dots(job, self.engines, prompt, spec.get('what'), pictures)
                    elif spec['kind'] == 'walk':
                        make_walk(job, self.engines, pictures, spec.get('rest') is True, spec['again'] if isinstance(spec.get('again'), dict) else None)
                    elif spec['kind'] == 'parts' or spec['kind'] == 'model' and spec.get('parts'):
                        split_model(job, self.engines, prompt, pictures)
                    elif spec['kind'] == 'model':
                        make_model(job, self.engines, prompt, spec.get('detail'), pictures, spec.get('upright') is not False, spec.get('repaint') is True)
                    else:
                        make(job, self.engines, spec['kind'], prompt, spec.get('shape'), pictures)
                job.state = 'done'
            except Stop:
                job.state = 'cancelled'
            except Refused as e:
                job.state, job.error = 'error', str(e)
            except Exception as e:
                log.exception('job failed')
                job.state, job.error = ('cancelled', '') if job.cancelled else ('error', f'오류가 났어요. ({type(e).__name__})')
            finally:
                job.spec = {}                              # 첨부 사진을 메모리에 붙잡지 않게
                job.finished = time.time()
                self.engines.touch()
                self.current = None

    def drop(self, job_id):
        job = self.all.get(job_id)
        if job:
            job.cancelled = True
            if job.state not in ('queued', 'running'):
                self.all.pop(job_id, None)
                shutil.rmtree(job.dir, ignore_errors=True)

    def cancel_all(self):
        for job in list(self.all.values()):
            job.cancelled = True

    def tidy(self):
        for job in list(self.all.values()):
            if job.state not in ('queued', 'running') and time.time() - job.finished > KEEP_JOBS_SECONDS:
                self.drop(job.id)
        for left in glob.glob(os.path.join(WORK, 'inbox-*')):      # 보내기만 하고 맡기지 않은 파일
            with contextlib.suppress(OSError):
                if time.time() - os.path.getmtime(left) > 3600 and os.path.basename(left)[6:] not in self.all:
                    shutil.rmtree(left, ignore_errors=True)


# ==========================================
# 외출 모드
# ==========================================
class Away:
    """켜 두는 동안 Windows의 절전 시간을 고른 분으로 바꾸고, 끄면 켜기 전의 값으로 되돌림. 재우는 것은 Windows가 함:
    누가 PC를 쓰는 중인지, 다른 프로그램이 일하느라 깨워 두는 중인지는 Windows가 알고, 여기서 억지로 재우면 하던 일이 끊김"""

    def __init__(self):
        self.lock = threading.Lock()
        self.on, self.minutes, self.before = False, 5, None       # before: 켜기 전의 {scheme, seconds}
        try:
            with open(AWAY_FILE, encoding='utf-8') as f:
                saved = json.load(f)
            before = {'scheme': str(uuid.UUID(saved['before']['scheme'])), 'seconds': int(saved['before']['seconds'])} if saved['on'] is True else None
            self.on, self.minutes, self.before = saved['on'] is True, int(saved['minutes']), before
        except (OSError, ValueError, KeyError, TypeError):
            pass
        if self.on:                                        # 꺼져 있던 동안 다른 데서 바꿨을 수 있어 한 번 더 맞춤
            try:
                write_sleep(self.before['scheme'], self.minutes * 60)
            except OSError:
                log.exception('away: sleep time not set')

    def _save(self, on, minutes, before):
        with open(AWAY_FILE + '.tmp', 'w', encoding='utf-8') as f:
            json.dump({'on': on, 'minutes': minutes, 'before': before}, f)
        os.replace(AWAY_FILE + '.tmp', AWAY_FILE)
        self.on, self.minutes, self.before = on, minutes, before

    def set(self, on, minutes):
        if type(on) is not bool or type(minutes) is not int or minutes not in AWAY_MINUTES:
            raise Refused('잘못된 요청이에요.')
        with self.lock:
            old, before = (self.on, self.minutes, self.before), self.before
            try:
                if on:
                    if not self.on:
                        before = dict(zip(('scheme', 'seconds'), read_sleep()))
                    self._save(True, minutes, before)      # 먼저 적어 둠: 바꾸다가 멈춰도 되돌릴 값이 남게
                    write_sleep(before['scheme'], minutes * 60)
                else:
                    if self.on:
                        write_sleep(before['scheme'], before['seconds'])
                    self._save(False, minutes, None)
            except OSError:
                log.exception('away failed')
                with contextlib.suppress(OSError):
                    self._save(*old)
                with contextlib.suppress(OSError):
                    if before:
                        write_sleep(before['scheme'], old[1] * 60 if old[0] else before['seconds'])
                raise Refused('PC의 절전 시간을 바꾸지 못했어요.') from None
            log.info('away: %s, %s minutes', 'on' if on else 'off', minutes)

    def view(self):
        return {'on': self.on, 'minutes': self.minutes}


# ==========================================
# 전체: 저절로 끄기, 전원, 요청 받기
# ==========================================
class Agent:
    def __init__(self, config):
        self.key, self.allow, self.port = config['key'], set(config['allow']), int(config['port'])
        self.engines = Engines()
        self.jobs = Jobs(self.engines, config.get('repo') or '')
        self.away = Away()
        self.awake_until = 0
        self.nudge = threading.Event()       # _tick이 다음 차례를 기다리지 않고 바로 돌게
        self._follow_away()
        self.nonces, self.nonce_lock = {}, threading.Lock()
        threading.Thread(target=self._tick, daemon=True).start()

    def _follow_away(self):
        self.engines.idle_minutes = self.away.minutes if self.away.on else IDLE_MINUTES

    def hold(self):
        """방금 깨웠거나 외출 모드를 켬: 오래 안 쓴 PC여도 곧바로 잠들지 않게 잠시 붙잡음"""
        self.awake_until = time.time() + (self.away.minutes if self.away.on else AWAKE_MINUTES) * 60
        self.nudge.set()

    def set_away(self, on, minutes):
        self.away.set(on, minutes)
        self._follow_away()
        if on:
            self.hold()

    def _tick(self):
        while True:
            try:
                e = self.engines
                if e.on and not e.starting and not e.stopping:
                    if self.jobs.busy() or e.in_use():
                        e.touch()
                    elif time.time() - e.last_used > e.idle_minutes * 60:
                        log.info('idle for %s minutes', e.idle_minutes)
                        e.stop()
                self.jobs.tidy()
                keep_awake(e.on or self.jobs.busy() or time.time() < self.awake_until)
            except Exception:
                log.exception('tick failed')
            self.nudge.wait(10)
            self.nudge.clear()

    def status(self):
        busy = self.jobs.busy()
        return {'version': VERSION, 'ai': self.engines.status(), 'gpu': gpu_memory(), 'user_active': someone_active(),
                'busy': busy, 'pitch': {'free': not busy and pitch_command(self.jobs.repo) is not None and pitch_free(self.engines)}, 'blender': find_blender() is not None, 'idle_minutes': self.engines.idle_minutes, 'away': self.away.view(), 'up_seconds': int(time.time() - boot_time())}

    def power(self, mode):
        if mode not in ('sleep', 'shutdown'):
            raise Refused('잘못된 요청이에요.')

        def go():
            time.sleep(1)                                  # 답이 NAS에 닿을 시간
            self.jobs.cancel_all()
            self.engines.stop()
            self.awake_until = 0
            log.info('power: %s', mode)
            if mode == 'shutdown':
                # /t 0은 강제로 닫지 않음: 저장하지 않은 창이 있으면 Windows가 멈춰 세움
                got = run('shutdown', '/s', '/t', '0')
                if got.returncode:
                    log.error('shutdown failed: %s %s', got.returncode, got.stderr.strip())
            elif not allow_shutdown() or not ctypes.WinDLL('powrprof', use_last_error=True).SetSuspendState(0, 0, 0):
                log.error('sleep failed: %s', ctypes.get_last_error())
        threading.Thread(target=go, daemon=True).start()

    def signed(self, headers, method, path, body):
        when, nonce, sign = (headers.get(h) or '' for h in ('X-Time', 'X-Nonce', 'X-Sign'))
        if not when.isdigit() or abs(time.time() - int(when)) > CLOCK_SKEW or not re.fullmatch(r'[0-9a-f]{32}', nonce):
            return False
        if not hmac.compare_digest(sign, signature(self.key, method, path, when, nonce, body)):
            return False
        now = time.time()
        with self.nonce_lock:
            self.nonces = {n: t for n, t in self.nonces.items() if now - t < CLOCK_SKEW * 2 + 10}
            if nonce in self.nonces:
                return False
            self.nonces[nonce] = now
        return True


class Handler(BaseHTTPRequestHandler):
    agent = None
    timeout = 60
    protocol_version = 'HTTP/1.1'
    server_version, sys_version = 'agent', ''

    def log_message(self, *args):
        pass

    def reply(self, status, data):
        body = data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/octet-stream' if isinstance(data, bytes) else 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def handle_any(self):
        a = self.agent
        size, parts = self.headers.get('Content-Length') or '0', self.path.strip('/').split('/')
        sent = self.command == 'POST' and re.fullmatch(r'/inbox/[0-9a-f]{32}/[0-3]', self.path)      # 파일은 JSON이 아니라 그대로 받음
        if self.client_address[0] not in a.allow or not size.isdigit() or int(size) > (MAX_INBOX if sent else MAX_BODY):
            self.close_connection = True
            self.reply(403, {'error': 'forbidden'})
            return
        body = self.rfile.read(int(size))
        if not a.signed(self.headers, self.command, self.path, body):
            log.warning('bad signature from %s', self.client_address[0])
            self.close_connection = True
            self.reply(401, {'error': 'unauthorized'})
            return
        try:
            if sent:
                os.makedirs(inbox(parts[1]), exist_ok=True)
                with open(inbox(parts[1], parts[2]), 'wb') as f:
                    f.write(body)
                self.reply(200, {})
                return
            self.route(a, self.command, parts, json.loads(body) if body else {})
        except Refused as e:
            self.reply(400, {'error': str(e)})
        except (ConnectionError, TimeoutError):
            pass
        except Exception:
            log.exception('request failed: %s %s', self.command, self.path)
            self.reply(500, {'error': 'PC에서 오류가 났어요.'})

    do_GET = do_POST = do_DELETE = handle_any

    def route(self, a, method, parts, data):
        what = (method, *parts)
        if what == ('GET', 'status'):
            return self.reply(200, a.status())
        if what == ('POST', 'awake'):
            a.hold()
            return self.reply(200, {})
        if what == ('POST', 'away'):
            a.set_away(data.get('on'), data.get('minutes'))
            return self.reply(200, a.away.view())
        if what == ('POST', 'ai', 'start'):
            a.engines.start()
            return self.reply(200, a.engines.status())
        if what == ('POST', 'ai', 'stop'):
            a.jobs.cancel_all()
            threading.Thread(target=a.engines.stop, daemon=True).start()
            return self.reply(200, {})
        if what == ('POST', 'power'):
            a.power(data.get('mode'))
            return self.reply(200, {})
        if what == ('POST', 'jobs'):
            return self.reply(200, a.jobs.add(data).view())
        if parts[0] == 'jobs' and len(parts) >= 2:
            job = a.jobs.all.get(parts[1])
            if not job:
                return self.reply(404, {'error': 'no such job'})
            if method == 'GET' and len(parts) == 2:
                return self.reply(200, job.view())
            if method == 'DELETE' and len(parts) == 2:
                a.jobs.drop(job.id)
                return self.reply(200, {})
            if method == 'GET' and len(parts) == 3 and any(f['name'] == parts[2] for f in job.files):
                with open(os.path.join(job.dir, parts[2]), 'rb') as f:
                    return self.reply(200, f.read())
        self.reply(404, {'error': 'not found'})


def main():
    os.makedirs(os.path.join(ROOT, 'logs'), exist_ok=True)
    handler = RotatingFileHandler(os.path.join(ROOT, 'logs', 'agent.log'), maxBytes=1_000_000, backupCount=2, encoding='utf-8')
    handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s'))
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    with open(os.path.join(HERE, 'config.json'), encoding='utf-8-sig') as f:
        config = json.load(f)
    if len(config['key']) < 32:
        raise SystemExit('config.json: key too short')
    Handler.agent = Agent(config)
    server = ThreadingHTTPServer((config.get('listen', '0.0.0.0'), Handler.agent.port), Handler)
    server.daemon_threads = True
    log.info('agent %s listening on %s', VERSION, Handler.agent.port)
    server.serve_forever()


if __name__ == '__main__':
    main()
