"""메모 (/memo/, YeYe홈 앱의 '메모' 탭): 가계부 계정으로 함께 쓰는 메모. 표는 storage.py 스키마(memo*)에 있고 같은 DB 파일을 씀

- 받는 사람(to)을 안 고르면 모두가 보고, 고르면(private) 그 사람들과 쓴 사람만 봄 (관리자도 못 봄)
- 글 메모(text)와 체크리스트(check). 체크·고정·끝냄·다시 꺼내기는 볼 수 있는 사람 누구나, 고치기·지우기·사진은 쓴 사람과 관리자만
- 시간(remind_at, 이 메모를 할 때)과 알림(alerts, 그 시간보다 몇 분 먼저 알릴지 여럿, ''이면 알림 없음, 기본 '0' 정시).
  알릴 때가 되면 받는 사람(모두에게 쓴 메모면 모두) 휴대폰에 알림. 시간이 지나면 반복(day·week·month)은 다음 시각으로,
  한 번짜리 글 메모는 '지난 메모'로 (체크리스트는 다 체크할 때까지 남음). fired_at은 마지막으로 보낸 알릴 때
- 받는 사람을 고른 메모는 저장하면 그 사람들에게 바로 '새 메모' 알림. 체크리스트를 다른 사람이 다 끝내면 쓴 사람에게 알림
- '1시간 뒤 다시'·'내일 아침'(snooze)은 누른 사람에게만 다시 울림 (memo_snoozes)
- 지난 메모(done_at)는 keep_days(기본 30일, 0이면 안 지움)가 지나면 저절로 지움 (고정한 것은 빼고)
- 알림바 고정(bar, 앱 1.48부터): 볼 수 있는 사람 누구나 켜고 끄며, 켠 메모는 볼 수 있는 사람 모두의 휴대폰 알림바에 늘 떠 있음.
  켜고 끄거나 고정한 메모가 바뀌면(고치기·체크·끝냄·지움) 그 사람들 휴대폰에 소리 없는 데이터 알림(type 'bar')을 보내 앱이 새로 읽게 함.
  끝내거나 시간이 지나 지난 메모가 되면 고정도 풂.
  앱 1.49부터 '나에게만'(scope 'me', memo_bar_users)도: 그 사람 휴대폰에만, 알림도 그 사람에게만. 화면에 주는 bar는 내 알림바에 뜨는지
  (모두에게 bar_all 또는 나에게만 bar_mine) — 그래서 1.48 앱도 나에게만 고정한 것을 띄움
- 휴대폰 토큰·FCM 보내기는 duty_push.py의 것을 같이 씀. 앱 1.37부터는 데이터 알림(앱이 단추를 붙여 띄움), 그전 앱은 시스템 알림
"""
import calendar
import json
import os
import re
import threading
import time
from datetime import date, datetime, timedelta

from config import OUTPUT_DIR, log_msg, short_err
from storage import _db, _now, _get_meta, _set_meta
import photo_store
import accounts

TITLE_MAX = 60
BODY_MAX = 2000
ITEM_MAX = 80
ITEMS_MAX = 40
PHOTO_MAX = 4
PHOTO_BYTES = 4 * 1024 * 1024
THUMB_BYTES = 300 * 1024
PHOTO_DIR = os.path.join(OUTPUT_DIR, 'memo_photos')
KINDS = ('text', 'check')
REPEATS = ('', 'day', 'week', 'month')
KEEP_CHOICES = (0, 7, 30, 90)
KEEP_DEFAULT = 30
PAST_LIMIT = 200
SNOOZE_MAX_MINUTES = 7 * 24 * 60
MORNING = '08:00'
CHECK_SECONDS = 15
CHANNEL = 'memo'
OLD_APP_CHANNEL = 'duty_change'      # 예전 앱(1.36까지)엔 메모 채널이 없어 근무표 채널로
LABEL = '메모 알림'
ALERTS_MAX = 5
ALERT_MAX_MINUTES = 30 * 24 * 60
WHEN_RE = re.compile(r'^\d{4}-\d{2}-\d{2} ([01]\d|2[0-3]):[0-5]\d$')


class MemoError(ValueError):
    """사용자에게 그대로 보여 줄 수 있는 거절 이유"""


def _now_min(now=None):
    return (now or datetime.now()).strftime('%Y-%m-%d %H:%M')


def _when(value):
    """'YYYY-MM-DD HH:MM' 또는 None. 틀리면 MemoError"""
    if value in (None, ''):
        return None
    if not isinstance(value, str) or not WHEN_RE.fullmatch(value):
        raise MemoError('시간이 올바르지 않아요.')
    try:
        datetime.strptime(value, '%Y-%m-%d %H:%M')
    except ValueError:
        raise MemoError('시간이 올바르지 않아요.')
    return value


def _alerts(value):
    """알림(몇 분 전들) → 정렬한 int 목록. 문자열 '0,30'·목록 모두 받음, None이면 정시. 틀리면 MemoError"""
    if value is None:
        return [0]
    if isinstance(value, str):
        value = [v for v in value.split(',') if v.strip()]
    if not isinstance(value, list) or len(value) > ALERTS_MAX:
        raise MemoError(f'알림은 {ALERTS_MAX}개까지 정할 수 있어요.')
    out = set()
    for v in value:
        if isinstance(v, bool):
            raise MemoError('알림이 올바르지 않아요.')
        try:
            n = int(v)
        except (TypeError, ValueError):
            raise MemoError('알림이 올바르지 않아요.')
        if not 0 <= n <= ALERT_MAX_MINUTES:
            raise MemoError('알림은 30일 전까지 정할 수 있어요.')
        out.add(n)
    return sorted(out)


def _alert_times(remind, alerts):
    """알릴 때들 (이른 것부터) [('YYYY-MM-DD HH:MM', 몇 분 전)]"""
    t = datetime.strptime(remind, '%Y-%m-%d %H:%M')
    return sorted(((t - timedelta(minutes=a)).strftime('%Y-%m-%d %H:%M'), a) for a in _alerts(alerts))


def _before_label(minutes):
    """90 → '1시간 30분', 1440 → '1일'"""
    d, rest = divmod(minutes, 1440)
    h, m = divmod(rest, 60)
    return ' '.join(x for x in (f'{d}일' if d else '', f'{h}시간' if h else '', f'{m}분' if m else '') if x) or '정시'


def _next_time(when, repeat):
    """반복 메모의 다음 시각 (when 다음 한 번)"""
    t = datetime.strptime(when, '%Y-%m-%d %H:%M')
    if repeat == 'day':
        t += timedelta(days=1)
    elif repeat == 'week':
        t += timedelta(days=7)
    else:
        y, m = (t.year + 1, 1) if t.month == 12 else (t.year, t.month + 1)
        # 31일에 매달이면 그 달 말일 (다음 달엔 다시 31일이 아니라 말일이 이어짐: 처음 날짜를 따로 두지 않음)
        t = t.replace(year=y, month=m, day=min(t.day, calendar.monthrange(y, m)[1]))
    return t.strftime('%Y-%m-%d %H:%M')


# ==========================================
# 사람·볼 수 있는지
# ==========================================
def _members(conn):
    return [{'id': r['id'], 'name': r['name'], 'admin': bool(r['is_admin'])} for r in conn.execute(
        f"SELECT id, name, is_admin FROM ledger_users u WHERE status = 'approved' AND {accounts.has_feature_sql('u', 'memo')} "
        "ORDER BY is_admin DESC, id")]


def _visible_sql(alias='m'):
    """볼 수 있는 메모 조건 (자리: 사람 id 두 번)"""
    return f"""({alias}.private = 0 OR {alias}.user_id = ? OR EXISTS (SELECT 1 FROM memo_to t WHERE t.memo_id = {alias}.id AND t.user_id = ?))"""


def _get(conn, user, memo_id):
    """볼 수 있는 메모 줄. 없거나 못 보면 MemoError"""
    if type(memo_id) is not int:
        raise MemoError('없는 메모예요.')
    row = conn.execute(f"SELECT * FROM memos m WHERE m.id = ? AND {_visible_sql()}", (memo_id, user['id'], user['id'])).fetchone()
    if not row:
        raise MemoError('없는 메모예요.')
    return row


def _own(conn, user, memo_id):
    row = _get(conn, user, memo_id)
    if row['user_id'] != user['id'] and not user.get('admin'):
        raise MemoError('쓴 사람만 고칠 수 있어요.')
    return row


def _audience(conn, row):
    """알림을 받을 사람 id: 받는 사람을 고른 메모면 그 사람들, 아니면 허락받은 모두"""
    if row['private']:
        return [r['user_id'] for r in conn.execute("SELECT user_id FROM memo_to WHERE memo_id = ?", (row['id'],))]
    return [r['id'] for r in conn.execute(f"SELECT id FROM ledger_users u WHERE status = 'approved' AND {accounts.has_feature_sql('u', 'memo')}")]


def _viewers(conn, row):
    """그 메모를 볼 수 있는 사람 id (받는 사람을 고른 메모는 쓴 사람도)"""
    out = set(_audience(conn, row))
    if row['private'] and row['user_id']:
        out.add(row['user_id'])
    return out


def _bar_users(conn, memo_id):
    """그 메모를 '나에게만' 고정한 사람 id"""
    return {r['user_id'] for r in conn.execute("SELECT user_id FROM memo_bar_users WHERE memo_id = ?", (memo_id,))}


def _barred(conn, row):
    """누구의 알림바에라도 고정돼 있는지 (모두에게 또는 누군가 나에게만)"""
    return bool(row['bar']) or bool(_bar_users(conn, row['id']))


def _bar_ping(conn, row, extra=(), everyone=None):
    """알림바에 고정한 메모가 바뀜: 그 메모가 알림바에 뜨는 사람(모두에게 고정이면 볼 수 있는 사람, 나에게만 고정한 사람)과 extra의
    휴대폰이 알림바를 새로 읽게 (소리 없는 데이터 알림). everyone: 모두에게 고정으로 칠지 (없으면 row['bar'])"""
    users = (_viewers(conn, row) if (row['bar'] if everyone is None else everyone) else set()) | _bar_users(conn, row['id']) | set(extra)
    _queue(conn, row['id'], users, '', '', 'bar')


# ==========================================
# 보기
# ==========================================
def _full(conn, rows, user):
    """메모 줄들 → 화면에 줄 dict (받는 사람·항목·사진·읽음·내 다시 알림)"""
    memos = [dict(r) for r in rows]
    if not memos:
        return []
    ids = [m['id'] for m in memos]
    q = ','.join('?' * len(ids))
    to, items, photos, reads = {}, {}, {}, {}
    for r in conn.execute(f"SELECT memo_id, user_id FROM memo_to WHERE memo_id IN ({q})", ids):
        to.setdefault(r['memo_id'], []).append(r['user_id'])
    for r in conn.execute(f"SELECT id, memo_id, text, checked_by, checked_at FROM memo_items WHERE memo_id IN ({q}) ORDER BY position, id", ids):
        items.setdefault(r['memo_id'], []).append({'id': r['id'], 'text': r['text'], 'checked_by': r['checked_by'], 'checked_at': r['checked_at']})
    for r in conn.execute(f"SELECT id, memo_id FROM memo_photos WHERE memo_id IN ({q}) ORDER BY id", ids):
        photos.setdefault(r['memo_id'], []).append(r['id'])
    for r in conn.execute(f"SELECT memo_id, user_id, read_at FROM memo_reads WHERE memo_id IN ({q})", ids):
        reads.setdefault(r['memo_id'], {})[str(r['user_id'])] = r['read_at']
    snoozes = {r['memo_id']: r['remind_at'] for r in conn.execute(
        f"SELECT memo_id, remind_at FROM memo_snoozes WHERE user_id = ? AND memo_id IN ({q})", [user['id'], *ids])}
    bar_mine = {r['memo_id'] for r in conn.execute(f"SELECT memo_id FROM memo_bar_users WHERE user_id = ? AND memo_id IN ({q})", [user['id'], *ids])}
    for m in memos:
        m['private'], m['pinned'] = bool(m['private']), bool(m['pinned'])
        # bar: 내 알림바에 뜨는지 (모두에게 bar_all 또는 나에게만 bar_mine)
        m['bar_all'], m['bar_mine'] = bool(m['bar']), m['id'] in bar_mine
        m['bar'] = m['bar_all'] or m['bar_mine']
        m['alerts'] = _alerts(m.get('alerts'))
        m['to'] = sorted(to.get(m['id'], []))
        m['items'] = items.get(m['id'], [])
        m['photos'] = photos.get(m['id'], [])
        m['reads'] = reads.get(m['id'], {})
        m['read'] = m['user_id'] == user['id'] or str(user['id']) in m['reads']
        m['snooze'] = snoozes.get(m['id'])
        m['mine'] = m['user_id'] == user['id']
        m['can_edit'] = m['mine'] or bool(user.get('admin'))
        m.pop('fired_at', None)
    return memos


def _keep_days(conn):
    v = _get_meta(conn, 'memo_keep_days')
    return int(v) if v is not None and str(v).isdigit() and int(v) in KEEP_CHOICES else KEEP_DEFAULT


def state(user, past=False):
    """메모 탭: 지금 메모(past=False, 고정 → 최근 순) 또는 지난 메모(끝낸 순), 함께 쓰는 사람, 지난 메모 수, 지난 메모 보관 일수"""
    cleanup()
    vis = _visible_sql()
    with _db() as conn:
        if past:
            rows = conn.execute(f"SELECT * FROM memos m WHERE m.done_at IS NOT NULL AND {vis} ORDER BY m.done_at DESC, m.id DESC LIMIT ?",
                                (user['id'], user['id'], PAST_LIMIT)).fetchall()
        else:
            rows = conn.execute(f"SELECT * FROM memos m WHERE m.done_at IS NULL AND {vis} ORDER BY m.pinned DESC, m.id DESC",
                                (user['id'], user['id'])).fetchall()
        past_n = conn.execute(f"SELECT COUNT(*) FROM memos m WHERE m.done_at IS NOT NULL AND {vis}", (user['id'], user['id'])).fetchone()[0]
        return {'memos': _full(conn, rows, user), 'members': _members(conn), 'past_count': past_n,
                'keep_days': _keep_days(conn), 'now': _now_min()}


def unread_count(conn, user):
    return conn.execute(f"""SELECT COUNT(*) FROM memos m WHERE m.done_at IS NULL AND m.user_id IS NOT ? AND {_visible_sql()}
                            AND NOT EXISTS (SELECT 1 FROM memo_reads r WHERE r.memo_id = m.id AND r.user_id = ?)""",
                        (user['id'], user['id'], user['id'], user['id'])).fetchone()[0]


def home(user, limit=3):
    """홈 탭 카드: 안 읽은 수, 보일 메모 limit개 (나에게 온 안 읽은 것 → 곧 울릴 알림(24시간 안) → 고정 → 최근)"""
    with _db() as conn:
        rows = conn.execute(f"SELECT * FROM memos m WHERE m.done_at IS NULL AND {_visible_sql()} ORDER BY m.id DESC",
                            (user['id'], user['id'])).fetchall()
        memos = _full(conn, rows, user)
        unread = unread_count(conn, user)
        member_list = _members(conn)
        members = {m['id']: m['name'] for m in member_list}
    soon = _now_min(datetime.now() + timedelta(hours=24))
    def rank(m):
        if not m['read']:
            return (0, 0, -m['id'])
        if m['remind_at'] and m['remind_at'] <= soon:
            return (1, m['remind_at'], 0)
        if m['pinned']:
            return (2, 0, -m['id'])
        return (3, 0, -m['id'])
    memos.sort(key=rank)
    shown = [{'id': m['id'], 'kind': m['kind'], 'title': m['title'], 'body': m['body'][:200], 'user_id': m['user_id'],
              'who': members.get(m['user_id'], ''), 'private': m['private'], 'to': m['to'], 'pinned': m['pinned'],
              'remind_at': m['remind_at'], 'repeat': m['repeat'], 'alerts': m['alerts'], 'read': m['read'], 'created_at': m['created_at'],
              'items': len(m['items']), 'checked': sum(1 for i in m['items'] if i['checked_by'] is not None),
              'photos': len(m['photos'])} for m in memos[:limit]]
    # members: 사람 색 순서 (메모 탭과 같게)
    return {'unread': unread, 'total': len(memos), 'memos': shown, 'members': [m['id'] for m in member_list], 'now': _now_min()}


# ==========================================
# 쓰기·고치기
# ==========================================
def _clean(text, limit, what):
    text = str(text or '').replace('\r\n', '\n').strip()
    if len(text) > limit:
        raise MemoError(f'{what}은 {limit}자까지 쓸 수 있어요.')
    return text


def _values(conn, user, b, editing=None):
    kind = b.get('kind') if b.get('kind') in KINDS else (editing['kind'] if editing else 'text')
    title = ' '.join(_clean(b.get('title'), TITLE_MAX, '제목').split())
    body = _clean(b.get('body'), BODY_MAX, '내용')
    items = None
    if kind == 'check':
        raw = b.get('items')
        if not isinstance(raw, list) or len(raw) > ITEMS_MAX:
            raise MemoError(f'체크 항목은 {ITEMS_MAX}개까지 넣을 수 있어요.')
        items = []
        for it in raw:
            it = it if isinstance(it, dict) else {'text': it}
            text = ' '.join(_clean(it.get('text'), ITEM_MAX, '항목').split())
            if text:
                items.append({'id': it.get('id') if type(it.get('id')) is int else None, 'text': text})
        if not items:
            raise MemoError('체크할 항목을 하나 이상 넣어 주세요.')
        body = ''
    elif not body and not title:
        raise MemoError('메모 내용을 써 주세요.')
    to = b.get('to') or []
    if not isinstance(to, list) or any(type(u) is not int for u in to):
        raise MemoError('받는 사람이 올바르지 않아요.')
    members = {m['id'] for m in _members(conn)}
    to = sorted(set(to))
    if any(u not in members for u in to):
        raise MemoError('없는 사람이에요.')
    remind = _when(b.get('remind_at'))
    repeat = b.get('repeat') or ''
    if repeat not in REPEATS:
        raise MemoError('반복이 올바르지 않아요.')
    if repeat and not remind:
        raise MemoError('반복하려면 시간을 정해 주세요.')
    alerts = ','.join(map(str, _alerts(b.get('alerts')))) if remind else '0'
    # 지난 시각: 반복이면 다음 시각으로 넘기고, 한 번짜리는 거절 (고칠 때 그대로 둔 시각은 괜찮음)
    now = _now_min()
    if remind and remind < now and not (editing and editing['remind_at'] == remind):
        if not repeat:
            raise MemoError('시간이 이미 지났어요.')
        while remind < now:
            remind = _next_time(remind, repeat)
    return {'kind': kind, 'title': title, 'body': body, 'items': items, 'to': to, 'private': 1 if to else 0,
            'remind_at': remind, 'repeat': repeat, 'alerts': alerts, 'pinned': 1 if b.get('pinned') else 0}


def _summary(conn, memo_id, row):
    """알림 내용 한 줄: 글은 앞부분, 체크리스트는 ☐ 항목 · ☐ 항목"""
    if row['kind'] == 'check':
        items = conn.execute("SELECT text, checked_by FROM memo_items WHERE memo_id = ? ORDER BY position, id", (memo_id,)).fetchall()
        return ' · '.join(('☑ ' if i['checked_by'] is not None else '☐ ') + i['text'] for i in items)[:300]
    return row['body'][:300]


def _heading(row):
    if row['title']:
        return row['title']
    first = (row['body'] or '').strip().split('\n')[0]
    return first[:40] + ('…' if len(first) > 40 else '') if first else '메모'


def _queue(conn, memo_id, user_ids, title, body, kind):
    if user_ids:
        conn.execute("INSERT INTO memo_outbox(memo_id, user_ids, title, body, kind, created_at) VALUES(?, ?, ?, ?, ?, ?)",
                     (memo_id, json.dumps(sorted(set(user_ids))), title, body, kind, _now()))


def _name(conn, user_id):
    r = conn.execute("SELECT name FROM ledger_users WHERE id = ?", (user_id,)).fetchone()
    return r['name'] if r else ''


def _when_label(when):
    t = datetime.strptime(when, '%Y-%m-%d %H:%M')
    return f"{t.month}/{t.day}({'월화수목금토일'[t.weekday()]}) {when[11:]}"


def _fired_from(remind, alerts, now_s=None):
    """새로 정한 시간: 이미 지나간 알릴 때는 보내지 않게 (예: 2시간 뒤 시간에 '하루 전') 그 가운데 마지막 때"""
    if not remind:
        return None
    now_s = now_s or _now_min()
    past = [t for t, _ in _alert_times(remind, alerts) if t < now_s]
    return past[-1] if past else None


def add(user, b):
    """새 메모 → id. 받는 사람을 고른 메모는 받는 사람(쓴 사람 빼고)에게 '새 메모' 알림"""
    now = _now()
    with _db() as conn, conn:
        v = _values(conn, user, b)
        memo_id = conn.execute("""INSERT INTO memos(user_id, kind, title, body, private, pinned, remind_at, repeat, alerts, fired_at,
                                  created_at, updated_at) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                               (user['id'], v['kind'], v['title'], v['body'], v['private'], v['pinned'], v['remind_at'], v['repeat'],
                                v['alerts'], _fired_from(v['remind_at'], v['alerts']), now, now)).lastrowid
        _save_to_items(conn, memo_id, v)
        conn.execute("INSERT INTO memo_reads(memo_id, user_id, read_at) VALUES(?, ?, ?)", (memo_id, user['id'], now))
        if v['private']:
            row = conn.execute("SELECT * FROM memos WHERE id = ?", (memo_id,)).fetchone()
            others = [u for u in v['to'] if u != user['id']]
            when = f"\n🕒 {_when_label(v['remind_at'])}" if v['remind_at'] else ''
            _queue(conn, memo_id, others, f"{user['name']}님이 메모를 남겼어요 🔒", f"{_heading(row)}" + (
                f"\n{_summary(conn, memo_id, row)}" if row['kind'] == 'check' or row['title'] else '') + when, 'new')
    return memo_id


def _save_to_items(conn, memo_id, v):
    conn.execute("DELETE FROM memo_to WHERE memo_id = ?", (memo_id,))
    conn.executemany("INSERT INTO memo_to(memo_id, user_id) VALUES(?, ?)", [(memo_id, u) for u in v['to']])
    if v['items'] is None:
        conn.execute("DELETE FROM memo_items WHERE memo_id = ?", (memo_id,))
        return
    old = {r['id'] for r in conn.execute("SELECT id FROM memo_items WHERE memo_id = ?", (memo_id,))}
    keep = {it['id'] for it in v['items'] if it['id'] in old}
    for gone in old - keep:
        conn.execute("DELETE FROM memo_items WHERE id = ?", (gone,))
    for pos, it in enumerate(v['items']):
        if it['id'] in keep:
            conn.execute("UPDATE memo_items SET text = ?, position = ? WHERE id = ?", (it['text'], pos, it['id']))
        else:
            conn.execute("INSERT INTO memo_items(memo_id, text, position) VALUES(?, ?, ?)", (memo_id, it['text'], pos))


def edit(user, memo_id, b):
    """고치기 (쓴 사람·관리자). 알림 시각을 바꾸면 다시 울림. 새로 받는 사람이 된 사람에게는 '새 메모' 알림"""
    with _db() as conn, conn:
        row = _own(conn, user, memo_id)
        v = _values(conn, user, b, editing=row)
        before = {r['user_id'] for r in conn.execute("SELECT user_id FROM memo_to WHERE memo_id = ?", (memo_id,))}
        seen_before = _viewers(conn, row) if row['bar'] else set()
        barred = _barred(conn, row)
        same = row['remind_at'] == v['remind_at'] and row['alerts'] == v['alerts']
        fired = row['fired_at'] if same else _fired_from(v['remind_at'], v['alerts'])
        conn.execute("""UPDATE memos SET kind = ?, title = ?, body = ?, private = ?, pinned = ?, remind_at = ?, repeat = ?, alerts = ?,
                        fired_at = ?, updated_at = ? WHERE id = ?""",
                     (v['kind'], v['title'], v['body'], v['private'], v['pinned'], v['remind_at'], v['repeat'], v['alerts'], fired,
                      _now(), memo_id))
        _save_to_items(conn, memo_id, v)
        new_to = [u for u in v['to'] if u not in before and u != user['id']]
        if new_to:
            fresh = conn.execute("SELECT * FROM memos WHERE id = ?", (memo_id,)).fetchone()
            _queue(conn, memo_id, new_to, f"{user['name']}님이 메모를 남겼어요 🔒", _heading(fresh), 'new')
        if barred:
            # 내용이 바뀌고, 받는 사람에서 빠진 사람 알림바에서는 내려가게 (나에게만 고정했어도 이제 못 보면 풂)
            fresh = conn.execute("SELECT * FROM memos WHERE id = ?", (memo_id,)).fetchone()
            mine = _bar_users(conn, memo_id)
            gone = mine - _viewers(conn, fresh)
            conn.executemany("DELETE FROM memo_bar_users WHERE memo_id = ? AND user_id = ?", [(memo_id, u) for u in gone])
            _bar_ping(conn, fresh, seen_before | mine)


def delete(user, memo_id):
    with _db() as conn, conn:
        row = _own(conn, user, memo_id)
        if _barred(conn, row):
            _bar_ping(conn, row)
        photo_ids = [r['id'] for r in conn.execute("SELECT id FROM memo_photos WHERE memo_id = ?", (memo_id,))]
        conn.execute("DELETE FROM memos WHERE id = ?", (memo_id,))
    for pid in photo_ids:
        _remove_photo_files(pid)


def set_pinned(user, memo_id, pinned):
    with _db() as conn, conn:
        _get(conn, user, memo_id)
        conn.execute("UPDATE memos SET pinned = ? WHERE id = ?", (1 if pinned else 0, memo_id))
        conn.execute("INSERT OR IGNORE INTO memo_reads(memo_id, user_id, read_at) VALUES(?, ?, ?)", (memo_id, user['id'], _now()))


def set_bar(user, memo_id, on, scope=None):
    """알림바 고정 켜기·끄기 (볼 수 있는 사람 누구나, 지금 메모만).
    scope 'all': 볼 수 있는 사람 모두의 휴대폰 알림바에 띄우거나 모두에게서 내림 (나에게만 고정한 것도 함께 풂)
    scope 'me': 내 휴대폰 알림바에만 띄우거나 내림 (앱 1.49부터)
    없으면(1.48 앱의 알림 단추 등): 켤 때는 모두에게, 끌 때는 모두에게 고정이면 모두에게서, 아니면 내 것만"""
    scope = scope if scope in ('all', 'me') else None
    with _db() as conn, conn:
        row = _get(conn, user, memo_id)
        if on and row['done_at']:
            raise MemoError('지난 메모는 알림바에 고정할 수 없어요.')
        mine = bool(conn.execute("SELECT 1 FROM memo_bar_users WHERE memo_id = ? AND user_id = ?", (memo_id, user['id'])).fetchone())
        me_only = scope == 'me' or (scope is None and not on and not row['bar'])
        if me_only:
            if on == mine or (on and row['bar']):
                return
            if on:
                conn.execute("INSERT INTO memo_bar_users(memo_id, user_id) VALUES(?, ?)", (memo_id, user['id']))
            else:
                conn.execute("DELETE FROM memo_bar_users WHERE memo_id = ? AND user_id = ?", (memo_id, user['id']))
            _queue(conn, memo_id, [user['id']], '', '', 'bar')
        else:
            if (bool(row['bar']) == bool(on)) and not (not on and mine):
                return
            if bool(row['bar']) != bool(on):
                conn.execute("UPDATE memos SET bar = ?, bar_by = ? WHERE id = ?", (1 if on else 0, user['id'] if on else None, memo_id))
            conn.execute("DELETE FROM memo_bar_users WHERE memo_id = ? AND user_id = ?", (memo_id, user['id']))
            _bar_ping(conn, row, [user['id']], everyone=True)
        conn.execute("INSERT OR IGNORE INTO memo_reads(memo_id, user_id, read_at) VALUES(?, ?, ?)", (memo_id, user['id'], _now()))


def bar_many(user, ids):
    """예전 앱(1.47까지)이 이 휴대폰에만 고정해 두었던 메모들을 모두의 고정으로 (앱 1.48이 처음 한 번). 볼 수 없거나 지난 것은 건너뜀.
    돌려줌: {'ids': 고정된 id들}"""
    if not isinstance(ids, list) or len(ids) > 100:
        raise MemoError('잘못된 요청이에요.')
    out = []
    with _db() as conn, conn:
        for memo_id in ids:
            try:
                row = _get(conn, user, memo_id)
            except MemoError:
                continue
            if row['done_at']:
                continue
            if not row['bar']:
                conn.execute("UPDATE memos SET bar = 1, bar_by = ? WHERE id = ?", (user['id'], memo_id))
                _bar_ping(conn, row)
            out.append(memo_id)
    return {'ids': out}


def _unbar(conn, row):
    """지난 메모가 됨: 알림바 고정(모두에게·나에게만)도 풀고 내려가게"""
    mine = _bar_users(conn, row['id'])
    if row['bar'] or mine:
        conn.execute("UPDATE memos SET bar = 0, bar_by = NULL WHERE id = ?", (row['id'],))
        conn.execute("DELETE FROM memo_bar_users WHERE memo_id = ?", (row['id'],))
        _bar_ping(conn, row, mine)


def set_done(user, memo_id, done):
    """끝냄(지난 메모로) / 다시 꺼내기. 다시 꺼낼 때 지난 한 번짜리 알림은 지움"""
    with _db() as conn, conn:
        row = _get(conn, user, memo_id)
        if done:
            conn.execute("UPDATE memos SET done_at = ?, done_by = ? WHERE id = ?", (_now(), user['id'], memo_id))
            _unbar(conn, row)
            conn.execute("DELETE FROM memo_snoozes WHERE memo_id = ?", (memo_id,))
            conn.execute("INSERT OR IGNORE INTO memo_reads(memo_id, user_id, read_at) VALUES(?, ?, ?)", (memo_id, user['id'], _now()))
        else:
            remind = row['remind_at'] if row['remind_at'] and (row['repeat'] or row['remind_at'] > _now_min()) else None
            conn.execute("UPDATE memos SET done_at = NULL, done_by = NULL, remind_at = ?, repeat = ? WHERE id = ?",
                         (remind, row['repeat'] if remind else '', memo_id))


def check(user, memo_id, item_id, checked):
    """체크리스트 항목 체크·해제 (볼 수 있는 사람 누구나). 다 체크하면 끝냄, 쓴 사람이 아닌 사람이 끝냈으면 쓴 사람에게 알림.
    돌려줌: {'done': 다 끝났는지}"""
    with _db() as conn, conn:
        row = _get(conn, user, memo_id)
        if type(item_id) is not int or not conn.execute("SELECT 1 FROM memo_items WHERE id = ? AND memo_id = ?", (item_id, memo_id)).fetchone():
            raise MemoError('없는 항목이에요.')
        conn.execute("UPDATE memo_items SET checked_by = ?, checked_at = ? WHERE id = ?",
                     (user['id'] if checked else None, _now() if checked else None, item_id))
        conn.execute("INSERT OR IGNORE INTO memo_reads(memo_id, user_id, read_at) VALUES(?, ?, ?)", (memo_id, user['id'], _now()))
        left = conn.execute("SELECT COUNT(*) FROM memo_items WHERE memo_id = ? AND checked_by IS NULL", (memo_id,)).fetchone()[0]
        done = left == 0
        if done and row['done_at'] is None:
            conn.execute("UPDATE memos SET done_at = ?, done_by = ? WHERE id = ?", (_now(), user['id'], memo_id))
            conn.execute("DELETE FROM memo_snoozes WHERE memo_id = ?", (memo_id,))
            if row['user_id'] and row['user_id'] != user['id']:
                _queue(conn, memo_id, [row['user_id']], f"✅ {_heading(row)}", f"{user['name']}님이 다 끝냈어요", 'done')
            _unbar(conn, row)
        else:
            if not done and row['done_at'] is not None and row['done_by'] is not None:
                # 다 끝낸 것을 하나 풀면 다시 지금 메모로
                conn.execute("UPDATE memos SET done_at = NULL, done_by = NULL WHERE id = ?", (memo_id,))
            if _barred(conn, row):
                _bar_ping(conn, row)     # 알림바의 체크 수·남은 항목
    return {'done': done}


def mark_read(user, memo_id):
    with _db() as conn, conn:
        _get(conn, user, memo_id)
        conn.execute("INSERT OR IGNORE INTO memo_reads(memo_id, user_id, read_at) VALUES(?, ?, ?)", (memo_id, user['id'], _now()))


def snooze(user, memo_id, minutes=None, at=None):
    """그 사람에게만 다시 알림: minutes분 뒤, 또는 at('YYYY-MM-DD HH:MM'), at='morning'이면 다음 아침 8시. 돌려줌: {'at'}"""
    now = datetime.now()
    if at == 'morning':
        t = datetime.strptime(f"{now:%Y-%m-%d} {MORNING}", '%Y-%m-%d %H:%M')
        when = _now_min(t if t > now else t + timedelta(days=1))
    elif at:
        when = _when(at)
        if when <= _now_min(now):
            raise MemoError('다시 알릴 시각이 이미 지났어요.')
    elif type(minutes) is int and 1 <= minutes <= SNOOZE_MAX_MINUTES:
        when = _now_min(now + timedelta(minutes=minutes))
    else:
        raise MemoError('다시 알릴 시각이 올바르지 않아요.')
    with _db() as conn, conn:
        _get(conn, user, memo_id)
        conn.execute("""INSERT INTO memo_snoozes(memo_id, user_id, remind_at) VALUES(?, ?, ?)
                        ON CONFLICT(memo_id, user_id) DO UPDATE SET remind_at = excluded.remind_at""", (memo_id, user['id'], when))
        conn.execute("INSERT OR IGNORE INTO memo_reads(memo_id, user_id, read_at) VALUES(?, ?, ?)", (memo_id, user['id'], _now()))
    return {'at': when}


def cancel_snooze(user, memo_id):
    with _db() as conn, conn:
        _get(conn, user, memo_id)
        conn.execute("DELETE FROM memo_snoozes WHERE memo_id = ? AND user_id = ?", (memo_id, user['id']))


def set_keep_days(days):
    if type(days) is not int or days not in KEEP_CHOICES:
        raise MemoError('보관 기간이 올바르지 않아요.')
    with _db() as conn, conn:
        _set_meta(conn, 'memo_keep_days', days)


# ==========================================
# 사진
# ==========================================
def photo_path(photo_id, thumb=False):
    return os.path.join(PHOTO_DIR, f"{int(photo_id)}{'_t' if thumb else ''}.jpg")


def _is_jpeg(data):
    return len(data) > 100 and data[:3] == b'\xff\xd8\xff'


def _remove_photo_files(photo_id):
    photo_store.remove_files([photo_path(photo_id), photo_path(photo_id, True), photo_store.orig_path(PHOTO_DIR, photo_id)])


def photo_add(user, memo_id, photo, thumb, original=None, orig_name='', orig_type=''):
    """메모에 사진 하나 (photo·thumb: 보기용·썸네일 JPEG, original: 원본 파일 그대로, photo_store.py) → 사진 id"""
    if not _is_jpeg(photo) or not _is_jpeg(thumb):
        raise MemoError('사진(JPEG)이 아니에요.')
    if len(photo) > PHOTO_BYTES or len(thumb) > THUMB_BYTES or (original and len(original) > photo_store.ORIG_BYTES):
        raise MemoError('사진이 너무 커요.')
    os.makedirs(PHOTO_DIR, exist_ok=True)
    with _db() as conn, conn:
        _own(conn, user, memo_id)
        if conn.execute("SELECT COUNT(*) FROM memo_photos WHERE memo_id = ?", (memo_id,)).fetchone()[0] >= PHOTO_MAX:
            raise MemoError(f'사진은 {PHOTO_MAX}장까지 붙일 수 있어요.')
        orig = (photo_store.clean_name(orig_name), photo_store.clean_type(orig_type), len(original)) if original else (None, None, None)
        photo_id = conn.execute("INSERT INTO memo_photos(memo_id, user_id, created_at, orig_name, orig_type, orig_size) VALUES(?, ?, ?, ?, ?, ?)",
                                (memo_id, user['id'], _now(), *orig)).lastrowid
        files = [(photo_path(photo_id), photo), (photo_path(photo_id, True), thumb)]
        if original:
            files.append((photo_store.orig_path(PHOTO_DIR, photo_id), original))
        photo_store.write_files(files)
        return photo_id


def photo_delete(user, photo_id):
    with _db() as conn, conn:
        row = conn.execute("SELECT memo_id FROM memo_photos WHERE id = ?", (photo_id,)).fetchone()
        if not row:
            raise MemoError('없는 사진이에요.')
        _own(conn, user, row['memo_id'])
        conn.execute("DELETE FROM memo_photos WHERE id = ?", (photo_id,))
    _remove_photo_files(photo_id)


def photo_visible(user, photo_id):
    """그 사람이 볼 수 있는 메모의 사진인지"""
    with _db() as conn:
        row = conn.execute("SELECT memo_id FROM memo_photos WHERE id = ?", (photo_id,)).fetchone()
        if not row:
            return False
        try:
            _get(conn, user, row['memo_id'])
        except MemoError:
            return False
        return True


def photo_original(photo_id):
    """받기·확대용: (경로, 형식, 받을 이름). 원본이 없는 예전 사진은 보기용 JPEG (볼 수 있는지는 photo_visible로 먼저)"""
    with _db() as conn:
        row = conn.execute("SELECT orig_name, orig_type FROM memo_photos WHERE id = ?", (photo_id,)).fetchone()
    if not row:
        return None
    path = photo_store.orig_path(PHOTO_DIR, photo_id)
    if row['orig_type'] and os.path.isfile(path):
        return path, row['orig_type'], photo_store.download_name(row['orig_name'], row['orig_type'], f'메모사진-{int(photo_id)}')
    return photo_path(photo_id), 'image/jpeg', f'메모사진-{int(photo_id)}.jpg'


# ==========================================
# 알림 (정한 시각·다시 알림·새 메모·다 끝냄)
# ==========================================
def due(now=None):
    """보낼 알림 [{'memo_id', 'user_ids', 'title', 'body', 'kind'}]. 돌려준 것까지 보낸 것으로 기억함
    (반복은 다음 시각으로, 한 번짜리 글 메모는 지난 메모로, 다시 알림은 지움, outbox는 비움)"""
    now_s = _now_min(now)
    out = []
    with _db() as conn, conn:
        for row in conn.execute("SELECT * FROM memos WHERE done_at IS NULL AND remind_at IS NOT NULL").fetchall():
            fired = row['fired_at']
            ready = [(t, a) for t, a in _alert_times(row['remind_at'], row['alerts']) if t <= now_s and (not fired or t > fired)]
            if ready:
                t, a = ready[-1]     # 한꺼번에 여럿이면 가장 늦은 것 하나만
                fired = t
                who = _name(conn, row['user_id'])
                lines = [f"{_before_label(a)} 뒤 · 🕒 {_when_label(row['remind_at'])}" if a else '',
                         _summary(conn, row['id'], row) if row['kind'] == 'check' or row['title'] else '', f"{who}님 메모" if who else '']
                out.append({'memo_id': row['id'], 'user_ids': _audience(conn, row), 'title': f"🔔 {_heading(row)}",
                            'body': '\n'.join(x for x in lines if x), 'kind': 'alarm'})
            if row['remind_at'] > now_s:
                if fired != row['fired_at']:
                    conn.execute("UPDATE memos SET fired_at = ? WHERE id = ?", (fired, row['id']))
            elif row['repeat']:
                # 시간이 지남: 다음 시각으로 (그 사이 이미 지나간 알릴 때는 건너뜀)
                nxt = row['remind_at']
                while nxt <= now_s:
                    nxt = _next_time(nxt, row['repeat'])
                conn.execute("UPDATE memos SET remind_at = ?, fired_at = ? WHERE id = ?",
                             (nxt, _fired_from(nxt, row['alerts'], now_s) or fired, row['id']))
            elif row['kind'] == 'text':
                conn.execute("UPDATE memos SET fired_at = ?, done_at = ? WHERE id = ?", (fired, _now(), row['id']))
                _unbar(conn, row)
            elif fired != row['fired_at']:
                conn.execute("UPDATE memos SET fired_at = ? WHERE id = ?", (fired, row['id']))
        for s in conn.execute("SELECT memo_id, user_id FROM memo_snoozes WHERE remind_at <= ?", (now_s,)).fetchall():
            row = conn.execute("SELECT * FROM memos WHERE id = ?", (s['memo_id'],)).fetchone()
            who = _name(conn, row['user_id'])
            out.append({'memo_id': row['id'], 'user_ids': [s['user_id']], 'title': f"🔔 {_heading(row)}",
                        'body': (_summary(conn, row['id'], row) if row['kind'] == 'check' or row['title'] else '') + (f"\n{who}님 메모" if who else ''),
                        'kind': 'alarm'})
            conn.execute("DELETE FROM memo_snoozes WHERE memo_id = ? AND user_id = ?", (s['memo_id'], s['user_id']))
        outbox = conn.execute("SELECT * FROM memo_outbox ORDER BY id").fetchall()
        for r in outbox:
            out.append({'memo_id': r['memo_id'], 'user_ids': json.loads(r['user_ids']), 'title': r['title'], 'body': r['body'], 'kind': r['kind']})
        if outbox:      # 15초마다 도는데, 지울 것이 없어도 지우면 그때마다 쓰기 잠금을 잡음. 읽은 뒤에 들어온 것은 다음에 보냄
            conn.execute("DELETE FROM memo_outbox WHERE id <= ?", (outbox[-1]['id'],))
    for m in out:
        m['body'] = m['body'].strip()
    return out


def _tokens(conn):
    """[(토큰, 사람 id, 방식)] 메모 알림을 켠 허락받은 사람의 기기. 방식 1: 데이터 알림(앱 1.37+), 2: 시스템 알림(예전 앱)"""
    return [(r['token'], r['user_id'], r['memo']) for r in conn.execute(
        """SELECT t.token, s.user_id, t.memo FROM duty_push_tokens t JOIN ledger_sessions s ON s.token_hash = t.session_hash
           JOIN ledger_users u ON u.id = s.user_id WHERE u.status = 'approved' AND t.memo IN (1, 2)""")]


def _bar_tokens(conn):
    """[(토큰, 사람 id)] 알림바 새로 읽기 알림을 받을 수 있는 기기 (앱 1.48부터, 메모 알림을 꺼도)"""
    return [(r['token'], r['user_id']) for r in conn.execute(
        """SELECT t.token, s.user_id FROM duty_push_tokens t JOIN ledger_sessions s ON s.token_hash = t.session_hash
           JOIN ledger_users u ON u.id = s.user_id WHERE u.status = 'approved' AND t.bar = 1""")]


def messages(items):
    """due()의 알림 → duty_push.send에 줄 메시지 (사람·앱 방식마다)"""
    if not items:
        return []
    with _db() as conn:
        tokens = _tokens(conn)
        bar_tokens = _bar_tokens(conn)
    out = []
    # 알림바 새로 읽기: 여러 메모 것이어도 기기마다 한 번 (앱은 모두 새로 읽음)
    bar_users = set().union(*(it['user_ids'] for it in items if it['kind'] == 'bar'))
    to = sorted({t for t, uid in bar_tokens if uid in bar_users})
    if to:
        out.append({'title': '', 'body': '', 'tokens': to, 'data': {'kind': 'memo', 'memo_id': '0', 'type': 'bar'}, 'data_only': True})
    for it in items:
        if it['kind'] == 'bar':
            continue
        data = {'kind': 'memo', 'memo_id': str(it['memo_id']), 'type': it['kind']}
        for mode in (1, 2):
            to = [t for t, uid, md in tokens if uid in it['user_ids'] and md == mode]
            if not to:
                continue
            m = {'title': it['title'], 'body': it['body'], 'tokens': to, 'data': data}
            if mode == 1:
                m['data_only'] = True
            else:
                m['channel'] = OLD_APP_CHANNEL
            out.append(m)
    return out


def cleanup(today=None):
    """지난 메모 중 보관 일수가 지난 것 지움 (고정한 것은 빼고)"""
    with _db() as conn, conn:
        days = _keep_days(conn)
        if not days:
            return 0
        limit = ((today or date.today()) - timedelta(days=days)).isoformat()
        rows = conn.execute("SELECT id FROM memos WHERE done_at IS NOT NULL AND done_at < ? AND pinned = 0", (limit,)).fetchall()
        ids = [r['id'] for r in rows]
        photo_ids = []
        for i in ids:
            photo_ids += [r['id'] for r in conn.execute("SELECT id FROM memo_photos WHERE memo_id = ?", (i,))]
            conn.execute("DELETE FROM memos WHERE id = ?", (i,))
    for pid in photo_ids:
        _remove_photo_files(pid)
    return len(ids)


def _loop():
    import duty_push
    last_clean = 0.0
    while True:
        time.sleep(CHECK_SECONDS)
        try:
            duty_push.send(messages(due()), LABEL)
            if time.time() - last_clean > 3600:
                last_clean = time.time()
                cleanup()
        except Exception as e:
            log_msg(f"[{LABEL}] 오류: {short_err(e)}", "ERROR")


def start():
    """웹서버가 켜질 때 한 번"""
    threading.Thread(target=_loop, daemon=True, name='memo-push').start()
