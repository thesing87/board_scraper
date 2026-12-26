"""회원마다 서버에 두는 화면 설정 (/api/prefs): 대시보드 카드 배치, 유지비 계산기 마지막 입력값, 커뮤니티 베스트에서 안 볼 것, 게임 순서,
주유비에서 고른 기름.
예전엔 기기(localStorage)에만 둬서 기기마다 달랐음 → 계정에 두고 어느 기기에서 로그인해도 같게. 표는 storage.py(user_prefs)"""
import json

from storage import _db, _now

# 저장할 수 있는 설정 (이름: 값 JSON 최대 크기)
KEYS = {'dashboard_layout': 8000, 'evice': 2000, 'community_hide': 8000, 'games_order': 1000, 'fuel': 200}


class PrefError(ValueError):
    """화면에 그대로 보일 거절 이유"""


def get(user_id, keys=None):
    """{이름: 값} (저장한 것만)"""
    want = [k for k in (keys or KEYS) if k in KEYS]
    if not want:
        return {}
    with _db() as conn:
        rows = conn.execute(f"SELECT key, value FROM user_prefs WHERE user_id = ? AND key IN ({','.join('?' * len(want))})",
                            (user_id, *want)).fetchall()
    out = {}
    for r in rows:
        try:
            out[r['key']] = json.loads(r['value'])
        except ValueError:
            pass
    return out


def put(user_id, key, value):
    if key not in KEYS:
        raise PrefError('저장할 수 없는 설정이에요.')
    raw = json.dumps(value, ensure_ascii=False, separators=(',', ':'))
    if len(raw) > KEYS[key] or not isinstance(value, (list, dict)):
        raise PrefError('설정 값이 올바르지 않아요.')
    with _db() as conn, conn:
        conn.execute("INSERT INTO user_prefs(user_id, key, value, updated_at) VALUES(?, ?, ?, ?) "
                     "ON CONFLICT(user_id, key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
                     (user_id, key, raw, _now()))
