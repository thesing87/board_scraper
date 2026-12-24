"""노래 음정 정밀 분석을 집 PC에 맡기기 (웹서버 안에서 돎).

- 새 녹음이 준비되거나(karaoke.pitch_wanted) EVERY초마다, 정밀 분석 파일({id}.pitch.hq.json)이 없는 녹음·폴더 곡을 찾아 최근 것부터 하나씩
  PC의 관리 프로그램(pc_agent/agent.py)에 맡김. PC는 tools/pitch_hq로 녹음을 받아 계산하고 결과를 올림 (karaoke_hq.py)
- PC가 꺼져 있거나 자고 있으면 깨우지 않고 기다림: 켜지면 밀린 것부터 함. 그동안은 NAS의 간이 분석(karaoke_sep)이 보임
- PC가 다른 AI 일을 하거나 게임처럼 그래픽 카드를 쓰는 중이면(status의 pitch.free) 한가해질 때까지 기다림
- 계산 판만 올랐을 때(이미 한 것을 모두 다시)는 맡기지 않음: 오래 걸리므로 손으로 tools/pitch_hq/run.ps1
- 한 녹음이 TRIES번 실패하면 웹서버를 다시 켤 때까지 그만둠. PC가 도중에 꺼졌거나 일을 취소한 것은 실패로 치지 않음
"""
import os
import threading
import time
import uuid

import karaoke
import karaoke_hq
import localai
from config import log_msg, short_err
from storage import _db

EVERY = 60              # 밀린 것이 있는지, PC가 켜졌는지 보는 간격
WATCH = 2               # 맡긴 일이 끝났는지 보는 간격
LOST_SECONDS = 90       # 일하던 PC가 이만큼 답이 없으면 꺼진 것으로
TRIES = 3
_failed = {}            # (kind, id) → 실패한 횟수


def next_item():
    """다음에 맡길 (kind, id) 또는 None. 앱 녹음부터, 새 것부터"""
    with _db() as conn:
        items = [('session', r['id']) for r in conn.execute("SELECT id FROM karaoke_sessions WHERE kind = 'app' AND status = 'ready' ORDER BY id DESC")]
        items += [('song', r['id']) for r in conn.execute("SELECT g.id FROM karaoke_songs g JOIN karaoke_sessions s ON s.id = g.session_id "
                                                          "WHERE s.kind = 'folder' AND g.file != '' ORDER BY g.id DESC")]
    for item in items:
        if _failed.get(item, 0) >= TRIES or os.path.isfile(karaoke_hq.hq_path(*item)):
            continue
        src = karaoke_hq.source(*item)
        if src and os.path.isfile(src[0]):
            return item
    return None


def _follow(job):
    """맡긴 일이 끝날 때까지 봄 → 'done'·'error'·'cancelled'·'lost'(PC가 꺼졌거나 다시 켜져 일을 잊음), PC가 알려 준 까닭"""
    seen = time.time()
    while time.time() - seen < LOST_SECONDS:
        try:
            got = localai.call('GET', f'/jobs/{job}')
            seen = time.time()
            if got['state'] not in ('queued', 'running'):
                return got['state'], got.get('error') or ''
        except localai.PCDown:
            pass
        except KeyError:
            break
        time.sleep(WATCH)
    return 'lost', ''


def turn():
    """밀린 것이 있고 PC가 한가하면 하나를 맡기고 끝날 때까지 봄. 해냈으면 True (곧바로 다음 것을 볼 차례)"""
    item = next_item()
    if not item or not localai.config():
        return False
    got = localai.status()
    if got.get('pc') != 'on' or not (got.get('pitch') or {}).get('free'):
        return False
    name, job, t0 = f'{item[0]} {item[1]}', uuid.uuid4().hex, time.time()
    try:
        localai.call('POST', '/jobs', {'id': job, 'kind': 'pitch', 'item': f'{item[0]}:{item[1]}'})
    except (localai.PCDown, KeyError):
        return False
    state, why = _follow(job)
    if os.path.isfile(karaoke_hq.hq_path(*item)):
        _failed.pop(item, None)
        log_msg(f'[노래 음정] {name}: PC가 정밀 분석함, {time.time() - t0:.0f}초')
        return True
    if state in ('done', 'error') and karaoke_hq.source(*item):        # 그사이 지운 녹음은 실패가 아님
        _failed[item] = _failed.get(item, 0) + 1
        log_msg(f"[노래 음정] {name}: PC의 정밀 분석 실패 ({_failed[item]}/{TRIES}): {why or '결과가 올라오지 않음'}", 'WARN')
    return False


def _loop():
    while True:
        karaoke.pitch_wanted.clear()
        try:
            while turn():
                pass
        except Exception as e:  # noqa: BLE001 - PC가 거절하거나 DB가 잠깐 잠기는 등: 다음 차례에 다시
            log_msg(f'[노래 음정] PC에 맡기지 못함: {short_err(e)}', 'WARN')
            time.sleep(EVERY)
        karaoke.pitch_wanted.wait(EVERY)


def start():
    threading.Thread(target=_loop, name='karaoke-pc', daemon=True).start()
