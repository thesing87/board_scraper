"""
노래 음정 작업기 (fmkorea-pitch 컨테이너에서 실행): 새 녹음의 음정을 karaoke_sep(목소리 분리 + RMVPE)로 다시 계산해 둠

- 녹음이 올라오면 웹서버가 바로 하는 빠른 계산(karaoke_pitch)이 먼저 화면에 나오고, 이 작업기가 끝나면 그 결과로 바뀜 (곡을 다시 열 때).
  메인PC의 정밀 계산(karaoke_hq)이 있는 녹음은 하지 않음 (더 정확하므로)
- 새 녹음부터 하나씩. 계산은 따로 띄운 프로세스에서 하므로 쉬는 동안에는 모델이 메모리에 없음.
  다른 컨테이너가 바쁘면 양보하고(cpu_shares·nice), 메모리는 컨테이너 한도 안에서만 씀
- 한 녹음이 TRIES번 실패하면 그만둠 ('fail' 표시). 배포로 꺼진 것은 실패로 치지 않고 다음에 처음부터
"""
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time

from config import log_msg, short_err
from storage import _db, init_db
import karaoke
import karaoke_hq
import karaoke_pitch
import karaoke_sep

POLL_SECONDS = 30
ERROR_WAIT_SECONDS = 600
TRIES = 3
WORK_DIR = os.path.join(tempfile.gettempdir(), 'pitch_sep')
SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'karaoke_sep.py')
_finished = set()       # 다 됐거나 그만둔 (kind, id): 파일을 되풀이해 읽지 않게


def out_path(kind, num):
    return karaoke.song_pitch_sep_path(num) if kind == 'song' else karaoke.pitch_sep_path(num)


def _tries(path):
    """이 파일을 만들려고 지금까지 해 본 횟수. 다 됐거나 그만뒀으면 None"""
    data = karaoke_pitch.read(path)
    if not data or data.get('ver') != karaoke_sep.VER:
        return 0
    return data['try'] if 'try' in data else None


def _mark(path, **more):
    karaoke_pitch.write(path, {'step': karaoke_sep.STEP, 'ver': karaoke_sep.VER, 'v': [], **more})


def next_job():
    """다음에 계산할 (kind, id, 파일, 길이 초 또는 None) 또는 None. 앱 녹음부터, 새 것부터"""
    with _db() as conn:
        items = [('session', r['id']) for r in conn.execute("SELECT id FROM karaoke_sessions WHERE kind = 'app' AND status = 'ready' ORDER BY id DESC")]
        items += [('song', r['id']) for r in conn.execute("SELECT g.id FROM karaoke_songs g JOIN karaoke_sessions s ON s.id = g.session_id "
                                                          "WHERE s.kind = 'folder' AND g.file != '' ORDER BY g.id DESC")]
    for kind, num in items:
        path = out_path(kind, num)
        if os.path.isfile(karaoke_hq.hq_path(kind, num)) or ((kind, num) in _finished and os.path.isfile(path)):
            continue
        tries = _tries(path)
        if tries is not None and tries >= TRIES:      # 계산하다 작업기까지 갑자기 꺼지기를 되풀이함
            log_msg(f"[노래 음정] {kind} {num}: {tries}번 하다 꺼져 그만둠", 'WARN')
            _mark(path, fail=True)
            tries = None
        if tries is None:
            _finished.add((kind, num))
            continue
        src = karaoke_hq.source(kind, num)
        if src and os.path.isfile(src[0]):
            return kind, num, src[0], src[1]
    return None


def _child(*args, timeout=None):
    """karaoke_sep.py를 따로 띄워 끝날 때까지 기다림. 실패하면 오류 글의 끝 줄로 RuntimeError"""
    p = subprocess.Popen([sys.executable, SCRIPT, *args], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        err = p.communicate(timeout=timeout)[1].decode('utf-8', 'replace').strip().splitlines()
    finally:
        if p.poll() is None:
            p.kill()
            p.wait()
    if p.returncode:
        raise RuntimeError(err[-1] if err else f'종료 코드 {p.returncode}' + (' (메모리 부족일 수 있음)' if p.returncode == -9 else ''))


def _stamp(path):
    st = os.stat(path)
    return st.st_size, st.st_mtime_ns


def run(kind, num, src, duration):
    """녹음 하나를 계산해 저장. 됐으면 True"""
    path, name = out_path(kind, num), f'{kind} {num}'
    tries, started, before = _tries(path) or 0, time.time(), _stamp(src)
    _mark(path, **{'try': tries + 1})
    # 보통 녹음 길이만큼 걸림. 멈춰 버린 계산을 끊는 시간이라 넉넉히
    limit = 1800 + 4 * (duration or 3600)
    log_msg(f"[노래 음정] {name} 시작" + (f" ({duration / 60:.0f}분)" if duration else ''))
    shutil.rmtree(WORK_DIR, ignore_errors=True)
    os.makedirs(WORK_DIR)
    work, made = os.path.join(WORK_DIR, 'voice'), os.path.join(WORK_DIR, 'pitch.json')
    try:
        _child('separate', src, work, timeout=limit)
        _child('notes', work, made, timeout=limit)
        data = karaoke_pitch.read(made)
        # 계산하는 사이 녹음을 지웠거나 파일이 바뀌었으면 버림 (지운 번호를 나중에 다른 녹음이 쓸 수 있으므로 남기지 않음)
        now = karaoke_hq.source(kind, num)
        if not now or now[0] != src or not os.path.isfile(src) or _stamp(src) != before:
            if os.path.isfile(path):
                os.remove(path)
            log_msg(f"[노래 음정] {name}: 그사이 녹음이 바뀌거나 없어져 버림")
            return False
        karaoke_pitch.write(path, data)
        voiced = sum(1 for x in data['v'] if x) * karaoke_sep.STEP / 60
        log_msg(f"[노래 음정] {name} 끝: 목소리 {voiced:.1f}분, {(time.time() - started) / 60:.1f}분 걸림")
        return True
    except Exception as e:  # noqa: BLE001 - 한 녹음이 안 돼도 다음 것은 계속
        last = tries + 1 >= TRIES
        if os.path.isfile(path):          # 그사이 녹음을 지웠으면 표시도 남기지 않음
            _mark(path, **({'fail': True} if last else {'try': tries + 1}))
        log_msg(f"[노래 음정] {name} 실패 ({tries + 1}/{TRIES}{', 그만둠' if last else ''}): {short_err(e)}", 'WARN')
        return False
    except BaseException:                 # 배포 등으로 꺼짐: 실패로 치지 않음
        if os.path.isfile(path):
            _mark(path, **{'try': tries})
        raise
    finally:
        shutil.rmtree(WORK_DIR, ignore_errors=True)


def main():
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))      # docker stop: 하던 계산을 끊고 바로 끝냄
    init_db()
    shutil.rmtree(WORK_DIR, ignore_errors=True)                # 갑자기 꺼졌을 때 남은 임시 파일
    log_msg('[노래 음정] 작업기 시작')
    told = checked = False
    while True:
        try:
            if not karaoke_sep.ready():
                if not told:
                    log_msg('[노래 음정] 모델이 없어 쉬는 중. NAS에서 한 번: sudo docker exec fmkorea-web python /app/app/karaoke_sep.py download', 'WARN')
                    told = True
                time.sleep(ERROR_WAIT_SECONDS)
                continue
            job = next_job()
            if job and not checked:                            # 시작하고 첫 계산 전에 한 번
                _child('check', timeout=600)
                checked = True
            if not job or not run(*job):
                time.sleep(POLL_SECONDS)
        except Exception as e:  # noqa: BLE001 - 모델이 이상하거나 DB가 잠깐 잠기는 등
            log_msg(f"[노래 음정] 오류: {short_err(e)}", 'ERROR')
            time.sleep(ERROR_WAIT_SECONDS)


if __name__ == '__main__':
    main()
