"""노래 음정 정밀 계산 — NAS 쪽 (계산은 집 PC의 tools/pitch_hq가 함). 새 녹음은 karaoke_pc가 PC에 맡김.

- 왜: 노래방 녹음은 반주가 크게 들어가서 NAS의 빠른 계산(karaoke_pitch)은 반주 음을 목소리로 읽음. 정답 세트(8곡 × 30초)에서
  빠른 계산 73% · 정밀 계산 97% (2026-12-22). 정밀 계산은 NAS(Celeron J3355, 메모리 1.8GB)에서 돌 수 없어 이 PC가 맡음.
  PC로 계산하기 전에는 NAS가 가벼운 모델로 계산한 것(karaoke_sep, {id}.pitch.sep.json)을 보임
- 파일: output/karaoke/{녹음 id}.pitch.hq.json · song-{곡 id}.pitch.hq.json (폴더 곡)
  {'step': 0.05, 'ver': PC 계산 판, 'by': 'pc', 'v': [음 × 10 (MIDI), 0 = 음 없음, ...]} — 빠른 계산 파일과 같은 꼴
  빠른 계산 파일과 이름이 달라 NAS가 판을 올려 다시 계산해도 덮어쓰지 않음. 화면(karaoke.pitch)은 이 파일이 있으면 이것을
- 이 PC가 ssh로 컨테이너 안에서 부름 (python /app/app/karaoke_hq.py ...):
  todo VER        정밀 파일이 없거나 VER가 아닌 녹음·폴더 곡 → JSON 한 줄 [{'kind': 'session'|'song', 'id', 'duration', 'name'}]
  cat KIND ID     그 녹음(곡) 파일을 그대로 stdout으로 (파일 이름에 한글이 있어도 ssh 따옴표 걱정 없게)
  put KIND ID     stdin의 JSON을 검사해서 저장 → 'ok' (잘못되면 오류 글과 종료 코드 1)
"""
import json
import os
import sys

# 명령으로 부를 때: 불러오며 남기는 기록(log_msg는 stdout에 씀)이 결과(JSON·파일)에 섞이지 않게 기록은 stderr로
_OUT = None
if __name__ == '__main__':
    _OUT, sys.stdout = sys.stdout, sys.stderr

import karaoke  # noqa: E402
import karaoke_pitch  # noqa: E402
from storage import _db  # noqa: E402

STEP = 0.05
MIDI_MAX = 1300          # 음 × 10 (도9 넘으면 잘못 온 것)
EXTRA = 400              # 녹음 길이보다 이만큼(20초) 넘게 길면 잘못 온 것


def source(kind, num):
    """(파일 경로, 길이 초, 이름) 또는 None"""
    with _db() as conn:
        if kind == 'song':
            g = conn.execute("SELECT g.file, g.title FROM karaoke_songs g JOIN karaoke_sessions s ON s.id = g.session_id "
                             "WHERE g.id = ? AND s.kind = 'folder' AND g.file != ''", (int(num),)).fetchone()
            if not g or not karaoke.MUSIC_DIR:
                return None
            return karaoke.music_path(g['file']), None, g['title'] or g['file']
        r = conn.execute("SELECT ext, duration, title, started_at FROM karaoke_sessions WHERE id = ? AND kind = 'app' AND status = 'ready'",
                         (int(num),)).fetchone()
        if not r:
            return None
        return karaoke.audio_path(num, r['ext']), r['duration'], r['title'] or r['started_at'] or ''


def hq_path(kind, num):
    return karaoke.song_pitch_hq_path(num) if kind == 'song' else karaoke.pitch_hq_path(num)


def todo(ver):
    out = []
    with _db() as conn:
        items = [('session', r['id']) for r in conn.execute("SELECT id FROM karaoke_sessions WHERE kind = 'app' AND status = 'ready' ORDER BY id")]
        items += [('song', r['id']) for r in conn.execute("SELECT g.id FROM karaoke_songs g JOIN karaoke_sessions s ON s.id = g.session_id "
                                                          "WHERE s.kind = 'folder' AND g.file != '' ORDER BY g.id")]
    for kind, num in items:
        data = karaoke_pitch.read(hq_path(kind, num))
        if data and data.get('ver') == ver:
            continue
        src = source(kind, num)
        if src and os.path.isfile(src[0]):
            out.append({'kind': kind, 'id': num, 'duration': src[1], 'name': src[2]})
    return out


def check(kind, num, data):
    """올라온 결과를 검사해서 저장할 dict로 (잘못되면 ValueError)"""
    src = source(kind, num)
    if not src:
        raise ValueError(f'없는 {kind} {num}')
    if not isinstance(data, dict) or data.get('step') != STEP or not isinstance(data.get('ver'), int):
        raise ValueError('step·ver가 올바르지 않아요')
    v = data.get('v')
    if not isinstance(v, list) or not v or not all(isinstance(x, int) and not isinstance(x, bool) and 0 <= x <= MIDI_MAX for x in v):
        raise ValueError('v가 올바르지 않아요')
    if src[1] and len(v) > src[1] / STEP + EXTRA:
        raise ValueError(f'v가 녹음({src[1]:.0f}초)보다 길어요: {len(v)}칸')
    return {'step': STEP, 'ver': data['ver'], 'by': 'pc', 'v': v}


def put(kind, num, data):
    os.makedirs(karaoke.DIR, exist_ok=True)
    karaoke_pitch.write(hq_path(kind, num), check(kind, num, data))


def main(argv):
    cmd = argv[0] if argv else ''
    out = _OUT or sys.stdout
    if cmd == 'todo' and len(argv) == 2:
        print(json.dumps(todo(int(argv[1])), ensure_ascii=False), file=out, flush=True)
        return 0
    if cmd in ('cat', 'put') and len(argv) == 3 and argv[1] in ('session', 'song') and argv[2].isdigit():
        kind, num = argv[1], int(argv[2])
        if cmd == 'cat':
            src = source(kind, num)
            if not src or not os.path.isfile(src[0]):
                print(f'없는 파일: {kind} {num}', file=sys.stderr)
                return 1
            with open(src[0], 'rb') as f:
                while chunk := f.read(1 << 20):
                    out.buffer.write(chunk)
            out.flush()
            return 0
        try:
            put(kind, num, json.loads(sys.stdin.buffer.read()))
        except (ValueError, json.JSONDecodeError) as e:
            print(f'올바르지 않은 결과: {e}', file=sys.stderr)
            return 1
        print('ok', file=out, flush=True)
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
