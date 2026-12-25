"""상자: 다른 PC의 Claude가 보낸 코드를 돌리는 Blender를 가둠 (agent.py의 make_blender). 관리자 권한 없이 됨

- AppContainer: 이 상자에 준 폴더 하나만 읽고 쓰고, 그 밖에는 Windows와 Program Files를 읽기만 함.
  내 폴더·다른 드라이브·레지스트리에 쓰기·인터넷·집 안 네트워크·이 PC의 포트는 모두 막힘 (허락한 것(capability)이 하나도 없음).
  상자는 일마다 새 이름으로 등록하고 끝나면 지워, 앞의 일이 남긴 것에도 닿지 못함
- Job Object: 메모리·프로그램 수의 한도. 닫으면 안에서 띄운 것까지 모두 꺼짐
- 환경 변수는 필요한 것만 새로 적어 주고, 물려주는 핸들은 출력 파일뿐
- 바탕화면(desktop)도 상자마다 따로: 다른 창을 보거나 건드리지 못함. 로그인 화면 없이 도는 관리 프로그램의 창 영역(window station)은
  AppContainer를 받아 주지 않아(켜지다 0xC0000142로 꺼짐) 그 상자에게만 붙을 권한을 주고 끝나면 거둠

만들지 못하면 OSError: 부르는 쪽은 가두지 않고 돌리면 안 됨.
가둔 코드가 폴더에 바로가기(junction)를 심을 수 있으니, 다 끝난 뒤(close) 결과는 own()이 True인 파일만 읽을 것"""
import contextlib
import ctypes
import ctypes.wintypes as wt
import os
import stat
import subprocess
import threading
import uuid

NO_WINDOW = 0x08000000
NAME = 'yeye.blender.'
KEEP = ('SystemRoot', 'SystemDrive', 'windir', 'ProgramFiles', 'ProgramData', 'NUMBER_OF_PROCESSORS', 'PROCESSOR_ARCHITECTURE', 'OS')
PTR, SIZE = ctypes.c_void_p, ctypes.c_size_t


class _Startup(ctypes.Structure):
    _fields_ = [('cb', wt.DWORD), ('reserved', wt.LPWSTR), ('desktop', wt.LPWSTR), ('title', wt.LPWSTR), ('x', wt.DWORD), ('y', wt.DWORD), ('width', wt.DWORD), ('height', wt.DWORD),
                ('columns', wt.DWORD), ('rows', wt.DWORD), ('fill', wt.DWORD), ('flags', wt.DWORD), ('show', wt.WORD), ('more', wt.WORD), ('reserved2', PTR),
                ('stdin', wt.HANDLE), ('stdout', wt.HANDLE), ('stderr', wt.HANDLE), ('attributes', PTR)]


class _Process(ctypes.Structure):
    _fields_ = [('process', wt.HANDLE), ('thread', wt.HANDLE), ('pid', wt.DWORD), ('tid', wt.DWORD)]


class _Capabilities(ctypes.Structure):
    _fields_ = [('sid', PTR), ('list', PTR), ('count', wt.DWORD), ('reserved', wt.DWORD)]


class _Security(ctypes.Structure):
    _fields_ = [('length', wt.DWORD), ('descriptor', PTR), ('inherit', wt.BOOL)]


class _Limits(ctypes.Structure):
    _fields_ = [('process_time', ctypes.c_int64), ('job_time', ctypes.c_int64), ('flags', wt.DWORD), ('min_set', SIZE), ('max_set', SIZE), ('processes', wt.DWORD), ('affinity', SIZE),
                ('priority', wt.DWORD), ('scheduling', wt.DWORD), ('io', ctypes.c_uint64 * 6), ('process_memory', SIZE), ('job_memory', SIZE), ('peak_process', SIZE), ('peak_job', SIZE)]


_k = ctypes.WinDLL('kernel32', use_last_error=True)
_k.CreateFileW.restype = _k.CreateJobObjectW.restype = wt.HANDLE
_k.CreateFileW.argtypes = (wt.LPCWSTR, wt.DWORD, wt.DWORD, PTR, wt.DWORD, wt.DWORD, wt.HANDLE)
_k.CreateJobObjectW.argtypes = (PTR, wt.LPCWSTR)
_k.InitializeProcThreadAttributeList.argtypes = (PTR, wt.DWORD, wt.DWORD, PTR)
_k.UpdateProcThreadAttribute.argtypes = (PTR, wt.DWORD, SIZE, PTR, SIZE, PTR, PTR)
_k.DeleteProcThreadAttributeList.argtypes = (PTR,)
_k.CreateProcessW.argtypes = (wt.LPCWSTR, wt.LPWSTR, PTR, PTR, wt.BOOL, wt.DWORD, PTR, wt.LPCWSTR, PTR, PTR)
_k.SetInformationJobObject.argtypes = (wt.HANDLE, ctypes.c_int, PTR, wt.DWORD)
_k.AssignProcessToJobObject.argtypes = (wt.HANDLE, wt.HANDLE)
_k.ResumeThread.argtypes = _k.CloseHandle.argtypes = (wt.HANDLE,)
_k.ResumeThread.restype = wt.DWORD
_k.WaitForSingleObject.argtypes = (wt.HANDLE, wt.DWORD)
_k.TerminateJobObject.argtypes = _k.TerminateProcess.argtypes = (wt.HANDLE, wt.UINT)
_k.GetExitCodeProcess.argtypes = (wt.HANDLE, PTR)
_k.LocalFree.argtypes = (PTR,)
_adv = ctypes.WinDLL('advapi32', use_last_error=True)
_adv.ConvertSidToStringSidW.argtypes = (PTR, PTR)
_adv.FreeSid.argtypes = (PTR,)
_adv.ConvertSecurityDescriptorToStringSecurityDescriptorW.argtypes = (PTR, wt.DWORD, wt.DWORD, PTR, PTR)
_adv.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = (wt.LPCWSTR, wt.DWORD, PTR, PTR)
_u = ctypes.WinDLL('user32', use_last_error=True)
_u.GetProcessWindowStation.restype = _u.CreateDesktopW.restype = wt.HANDLE
_u.GetUserObjectInformationW.argtypes = (wt.HANDLE, ctypes.c_int, PTR, wt.DWORD, PTR)
_u.GetUserObjectSecurity.argtypes = (wt.HANDLE, PTR, PTR, wt.DWORD, PTR)
_u.SetUserObjectSecurity.argtypes = (wt.HANDLE, PTR, PTR)
_u.CreateDesktopW.argtypes = (wt.LPCWSTR, PTR, PTR, wt.DWORD, wt.DWORD, PTR)
_u.CloseDesktop.argtypes = (wt.HANDLE,)
_station_lock = threading.Lock()
_env = ctypes.WinDLL('userenv')
_env.CreateAppContainerProfile.argtypes = (wt.LPCWSTR, wt.LPCWSTR, wt.LPCWSTR, PTR, wt.DWORD, PTR)
_env.DeleteAppContainerProfile.argtypes = (wt.LPCWSTR,)
_env.CreateAppContainerProfile.restype = _env.DeleteAppContainerProfile.restype = ctypes.c_long


def _ok(done):
    if not done:
        raise ctypes.WinError(ctypes.get_last_error())
    return done


def _handle(path, access, make, security):
    got = _k.CreateFileW(path, access, 3, ctypes.byref(security), make, 0x80, None)
    if got in (None, wt.HANDLE(-1).value):
        raise ctypes.WinError(ctypes.get_last_error())
    return got


def _station(who, let):
    """지금 창 영역에 그 상자(who)가 붙을 권한을 주거나(let) 거둠. 로그인한 화면(WinSta0)은 Windows가 이미 모든 상자(AC)에 주므로 그대로 둠. → 영역의 이름"""
    station, dacl, size = _u.GetProcessWindowStation(), wt.DWORD(4), wt.DWORD()
    name = ctypes.create_unicode_buffer(260)
    _ok(_u.GetUserObjectInformationW(station, 2, name, ctypes.sizeof(name), None))
    with _station_lock:
        _u.GetUserObjectSecurity(station, ctypes.byref(dacl), None, 0, ctypes.byref(size))
        now, text = ctypes.create_string_buffer(size.value), wt.LPWSTR()
        _ok(_u.GetUserObjectSecurity(station, ctypes.byref(dacl), now, size, ctypes.byref(size)))
        _ok(_adv.ConvertSecurityDescriptorToStringSecurityDescriptorW(now, 1, 4, ctypes.byref(text), None))
        rules = text.value
        _k.LocalFree(ctypes.cast(text, PTR))
        rule = f'(A;NP;0x20023;;;{who})'                    # 바탕화면 목록·속성 읽기·atom. 클립보드와 화면 읽기는 주지 않음
        if let and ';;;AC)' in rules or not let and who not in rules:
            return name.value
        with _rules(rules + rule if let else ''.join(p for p in rules.replace('(', '\0(').split('\0') if who not in p)) as new:
            _ok(_u.SetUserObjectSecurity(station, ctypes.byref(dacl), new))
    return name.value


@contextlib.contextmanager
def _rules(text):
    """SDDL 글 → 보안 설명자"""
    made = PTR()
    _ok(_adv.ConvertStringSecurityDescriptorToSecurityDescriptorW(text, 1, ctypes.byref(made), None))
    try:
        yield made
    finally:
        _k.LocalFree(made)


def sweep():
    """PC가 갑자기 꺼져 지우지 못한 상자의 등록을 지움 (관리 프로그램이 켜질 때)"""
    try:
        left = [n for n in os.listdir(os.path.join(os.environ['LOCALAPPDATA'], 'Packages')) if n.lower().startswith(NAME)]
    except (OSError, KeyError):
        return
    for name in left:
        _env.DeleteAppContainerProfile(name)


class Box:
    """command를 folder에 가둬 돌림. 하는 말은 log(폴더 밖의 파일)에. 다 쓰면 close()로 안의 것을 모두 끔"""

    def __init__(self, command, folder, log, memory, processes=8):
        self._handles, self._sid, self.returncode = [], PTR(), None
        self._process = self._job = self._name = self._desktop = self._who = None
        try:
            self._open(command, folder, log, memory, processes)
        except BaseException:
            self.close()
            raise

    def _keep(self, handle):
        self._handles.append(handle)
        return handle

    def _open(self, command, folder, log, memory, processes):
        name = NAME + uuid.uuid4().hex
        failed = _env.CreateAppContainerProfile(name, name, name, None, 0, ctypes.byref(self._sid))
        if failed:
            raise OSError(f'AppContainer: {failed & 0xffffffff:#x}')
        self._name = name
        text = wt.LPWSTR()
        _ok(_adv.ConvertSidToStringSidW(self._sid, ctypes.byref(text)))
        who = text.value
        _k.LocalFree(ctypes.cast(text, PTR))
        self._who = who
        desktop = _station(who, True) + '\\' + name
        with _rules(f'D:(A;;GA;;;OW)(A;;GA;;;SY)(A;;0x201ff;;;{who})S:(ML;;NW;;;LW)') as rules:
            mine = _Security(ctypes.sizeof(_Security), rules, False)
            self._desktop = _ok(_u.CreateDesktopW(name, None, None, 0, 0x10000000, ctypes.byref(mine)))
        temp = os.path.join(folder, 'tmp')
        os.makedirs(temp, exist_ok=True)
        given = subprocess.run(['icacls', folder, '/grant', f'*{who}:(OI)(CI)M', '/T', '/Q'], capture_output=True, stdin=subprocess.DEVNULL, creationflags=NO_WINDOW, timeout=60)
        if given.returncode:
            raise OSError('icacls: ' + given.stdout.decode(errors='replace')[-300:])

        share = _Security(ctypes.sizeof(_Security), None, True)
        nothing, out = self._keep(_handle('NUL', 0x80000000, 3, share)), self._keep(_handle(log, 0x40000000, 2, share))
        size, inherit = SIZE(), (wt.HANDLE * 2)(nothing, out)
        _k.InitializeProcThreadAttributeList(None, 2, 0, ctypes.byref(size))
        room = ctypes.create_string_buffer(size.value)
        _ok(_k.InitializeProcThreadAttributeList(room, 2, 0, ctypes.byref(size)))
        try:
            nobody = _Capabilities(self._sid, None, 0, 0)
            _ok(_k.UpdateProcThreadAttribute(room, 0, 0x20009, ctypes.byref(nobody), ctypes.sizeof(nobody), None, None))      # SECURITY_CAPABILITIES
            _ok(_k.UpdateProcThreadAttribute(room, 0, 0x20002, inherit, ctypes.sizeof(inherit), None, None))                  # HANDLE_LIST
            start = _Startup(desktop=desktop, flags=0x100, stdin=nothing, stdout=out, stderr=out, attributes=ctypes.cast(room, PTR))
            start.cb = ctypes.sizeof(start)
            env = {k: os.environ[k] for k in KEEP if k in os.environ}
            env.update(dict.fromkeys(('TEMP', 'TMP', 'USERPROFILE', 'HOME', 'APPDATA', 'LOCALAPPDATA'), temp), PATH=os.path.join(os.environ['SystemRoot'], 'System32'), PYTHONUTF8='1')
            block = ctypes.create_unicode_buffer('\0'.join(f'{k}={v}' for k, v in sorted(env.items(), key=lambda kv: kv[0].upper())) + '\0\0')

            self._job = self._keep(_ok(_k.CreateJobObjectW(None, None)))
            # 닫으면 모두 끔(0x2000) · 처리하지 못한 오류로 창을 띄우지 않음(0x400) · 메모리(0x200) · 프로그램 수(0x8)
            limits = _Limits(flags=0x2000 | 0x400 | 0x200 | 0x8, processes=processes, job_memory=memory)
            _ok(_k.SetInformationJobObject(self._job, 9, ctypes.byref(limits), ctypes.sizeof(limits)))
            made = _Process()
            # 멈춘 채(0x4) 만들어 Job에 넣은 다음에야 돌림. 낮은 우선순위(0x4000)라 PC를 쓰는 사람이 느려지지 않음
            _ok(_k.CreateProcessW(None, ctypes.create_unicode_buffer(subprocess.list2cmdline(command)), None, None, True, 0x80000 | 0x4000 | 0x400 | 0x4 | NO_WINDOW,
                                  block, folder, ctypes.byref(start), ctypes.byref(made)))
            self._process = self._keep(made.process)
            self._keep(made.thread)
            if not _k.AssignProcessToJobObject(self._job, made.process) or _k.ResumeThread(made.thread) == 0xffffffff:
                error = ctypes.WinError(ctypes.get_last_error())
                _k.TerminateProcess(made.process, 9)
                raise error
        finally:
            _k.DeleteProcThreadAttributeList(room)

    def poll(self):
        """끝났으면 종료 코드, 아직이면 None"""
        if self.returncode is None and self._process and _k.WaitForSingleObject(self._process, 0) == 0:
            code = wt.DWORD()
            _ok(_k.GetExitCodeProcess(self._process, ctypes.byref(code)))
            self.returncode = code.value
        return self.returncode

    def close(self):
        """안에서 띄운 것까지 모두 끄고 끝날 때까지 기다림"""
        if self._job:
            _k.TerminateJobObject(self._job, 9)
        if self._process:
            _k.WaitForSingleObject(self._process, 10_000)
        for handle in reversed(self._handles):
            _k.CloseHandle(handle)
        if self._desktop:
            _u.CloseDesktop(self._desktop)
        if self._who:
            with contextlib.suppress(OSError):
                _station(self._who, False)
        if self._sid:
            _adv.FreeSid(self._sid)
        if self._name:
            _env.DeleteAppContainerProfile(self._name)
        self._handles, self._sid = [], PTR()
        self._process = self._job = self._name = self._desktop = self._who = None


def own(folder, path):
    """path가 정말 folder 안에 있는 보통 파일인지. 가둔 코드가 심은 바로가기를 따라 다른 곳의 파일을 읽지 않게"""
    try:
        real, home = os.path.realpath(path, strict=True), os.path.realpath(folder, strict=True)
        info = os.lstat(path)
    except OSError:
        return False
    return (os.path.normcase(real) == os.path.normcase(os.path.join(home, os.path.relpath(path, folder))) and stat.S_ISREG(info.st_mode)
            and not info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)
