"""충전기 빈자리 알림 (/charger/, 대시보드 '충전기' 카드). 웹서버 안에서 따로 돎 (web_server.run_api_server)

- 공공데이터포털 '한국환경공단_전기자동차 충전소 정보'(B552584/EvCharger getChargerInfo)로 등록한 충전기의 상태를 봄.
  상태 코드: 1 통신이상 · 2 충전대기 · 3 충전중 · 4 운영중지 · 5 점검중 · 9 상태미확인
- 충전이 끝나도 커넥터가 꽂혀 있는 동안은 '충전중'(3)으로 남고, 커넥터를 뽑아야 '충전대기'(2)가 됨.
  그래서 3 → 2 (사이에 통신이상 등이 끼어도) 를 '차가 빠짐'으로 보고 텔레그램으로 알림.
  커넥터만 뽑고 차는 그대로 세워 둔 경우는 알 수 없음 (화면에도 적어 둠)
- 알림 켠 충전기는 2분마다, 꺼 둔 충전기는 화면 표시용으로 10분마다 확인. 같은 시군구의 충전기는 한 번에 받음
- '한 번만'이면 빈자리 알림을 보낸 뒤 알림이 저절로 꺼짐 (가려고 기다릴 때)
- 등록 목록은 DB meta(ev_charger_watch), 마지막 상태는 meta(ev_charger_state)에 둠 (재시작해도 같은 알림을 다시 보내지 않게)
- 인증키: EV_CHARGER_API_KEY, 없으면 APT_API_KEY (공공데이터포털 키는 계정마다 하나. 이 API 활용 신청은 따로 해야 함)
"""
import html
import json
import re
import threading
import time
from datetime import datetime

import requests

from config import log_msg, short_err, DDNS_URL, EV_CHARGER_API_KEY
from storage import _db, _get_meta, _set_meta

API_URL = 'https://apis.data.go.kr/B552584/EvCharger/getChargerInfo'
ROWS = 9999
TIMEOUT = 20
TICK_SECONDS = 30
ARMED_SECONDS = 120         # 알림 켠 충전기 확인 간격
IDLE_SECONDS = 600          # 알림 꺼 둔 충전기 확인 간격 (화면 표시용)
ERROR_STREAK = 5            # 알림 켠 충전기를 이만큼 잇달아 못 받으면 한 번 알림
MAX_WATCHES = 5
MAX_FIND = 30
WATCH_KEY = 'ev_charger_watch'
STATE_KEY = 'ev_charger_state'

STAT_NAMES = {'1': '통신이상', '2': '충전대기', '3': '충전중', '4': '운영중지', '5': '점검중', '9': '상태미확인'}
IN_USE, FREE = '3', '2'
UNKNOWN = {'1', '4', '5', '9'}
CHGER_TYPES = {'01': 'DC차데모', '02': 'AC완속', '03': 'DC차데모+AC3상', '04': 'DC콤보', '05': 'DC차데모+DC콤보',
               '06': 'DC차데모+AC3상+DC콤보', '07': 'AC3상', '08': 'DC콤보(완속)', '09': 'NACS', '10': 'DC콤보+NACS'}

_lock = threading.RLock()


class ChargerError(Exception):
    """화면에 그대로 보여 줄 오류"""


def configured():
    return bool(EV_CHARGER_API_KEY)


# ==========================================
# 공공데이터 API
# ==========================================
# 2023~2024년에 바뀐 시도 코드 (강원특별자치도 42→51, 전북특별자치도 45→52). 지역 고르기는 새 코드라
# 충전기 API가 아직 예전 코드를 쓰면 아무것도 안 나오므로 그때는 예전 코드로 한 번 더 물어봄
OLD_ZCODE = {'51': '42', '52': '45'}


def fetch_region(zscode, stat_id=None, get=None):
    """시군구(zscode, 5자리)의 충전기 목록. stat_id를 주면 그 충전소 것만 돌려줌"""
    out = _fetch_region(zscode, stat_id, get)
    if not out and zscode[:2] in OLD_ZCODE:
        out = _fetch_region(OLD_ZCODE[zscode[:2]] + zscode[2:], stat_id, get)
    return out


def _fetch_region(zscode, stat_id, get):
    """API가 statId 거르기를 안 해 주는 경우에도 맞게 받은 뒤 여기서 한 번 더 거름"""
    if not configured():
        raise ChargerError('서버에 충전기 API 인증키(EV_CHARGER_API_KEY 또는 APT_API_KEY)가 없어요.')
    get = get or requests.get
    out, page = [], 1
    while True:
        params = {'serviceKey': EV_CHARGER_API_KEY, 'pageNo': page, 'numOfRows': ROWS, 'dataType': 'JSON',
                  'zcode': zscode[:2], 'zscode': zscode}
        if stat_id:
            params['statId'] = stat_id
        try:
            res = get(API_URL, params=params, timeout=TIMEOUT)
        except requests.RequestException as e:
            raise ChargerError(f'충전기 정보를 받지 못했어요: {short_err(e)}')
        if res.status_code in (401, 403):
            raise ChargerError(f'충전기 API가 인증키를 받지 않았어요 (HTTP {res.status_code}). 인증키와 활용 신청(승인까지 몇 시간 걸릴 수 있음)을 확인해 주세요.')
        if res.status_code != 200:
            raise ChargerError(f'충전기 정보를 받지 못했어요 (HTTP {res.status_code}).')
        try:
            data = res.json()
        except ValueError:
            # 인증키 오류 등은 XML로 옴
            msg = re.search(r'<returnAuthMsg>([^<]+)|<resultMsg>([^<]+)', res.text or '')
            raise ChargerError('충전기 API가 거절했어요' + (f': {msg.group(1) or msg.group(2)}' if msg else '. 인증키와 활용 신청을 확인해 주세요.'))
        code = str(data.get('resultCode', '00'))
        if code not in ('00', '0'):
            raise ChargerError(f"충전기 API 오류 {code}: {data.get('resultMsg') or ''}".strip())
        items = (data.get('items') or {}).get('item') or []
        if isinstance(items, dict):
            items = [items]
        out += [i for i in items if not stat_id or i.get('statId') == stat_id]
        if not items or page * ROWS >= int(data.get('totalCount') or 0):
            return out
        page += 1


def _same_id(a, b):
    return str(a).lstrip('0') == str(b).lstrip('0')


def _brief(i):
    t = str(i.get('chgerType') or '')
    return {'stat_id': i.get('statId'), 'chger_id': str(i.get('chgerId') or ''), 'name': i.get('statNm') or '',
            'addr': i.get('addr') or '', 'type': CHGER_TYPES.get(t, t), 'output': str(i.get('output') or ''),
            'stat': str(i.get('stat') or ''), 'now_tsdt': i.get('nowTsdt') or '', 'stat_upd': i.get('statUpdDt') or ''}


def find(zscode, query, get=None):
    """시군구에서 충전소 이름·주소에 query가 들어간 충전기들 (충전소별로 묶음, 최대 MAX_FIND곳)"""
    if not re.fullmatch(r'\d{5}', str(zscode or '')):
        raise ChargerError('시·군·구를 골라 주세요.')
    q = ' '.join(str(query or '').split())
    if len(q) < 2:
        raise ChargerError('충전소 이름이나 주소를 두 글자 이상 넣어 주세요.')
    words = q.lower().split()
    found = {}
    for i in fetch_region(zscode, get=get):
        hay = f"{i.get('statNm', '')} {i.get('addr', '')} {i.get('statId', '')}".lower()
        if all(w in hay for w in words):
            b = _brief(i)
            st = found.setdefault(b['stat_id'], {'stat_id': b['stat_id'], 'name': b['name'], 'addr': b['addr'], 'chargers': []})
            st['chargers'].append(b)
    stations = sorted(found.values(), key=lambda s: s['name'])[:MAX_FIND]
    for s in stations:
        s['chargers'].sort(key=lambda c: c['chger_id'])
    return stations


# ==========================================
# 등록 목록·상태 (DB meta)
# ==========================================
def _load(key, default):
    with _db() as conn:
        raw = _get_meta(conn, key)
    try:
        return json.loads(raw) if raw else default
    except ValueError:
        return default


def _store(key, value):
    with _db() as conn, conn:
        _set_meta(conn, key, json.dumps(value, ensure_ascii=False))


def watches():
    return _load(WATCH_KEY, [])


def states():
    return _load(STATE_KEY, {})


def overview():
    """화면용: 등록한 충전기마다 정보 + 지금 상태"""
    st = states()
    out = []
    for w in watches():
        s = st.get(w['id'], {})
        out.append({**w, 'stat': s.get('stat'), 'stat_name': STAT_NAMES.get(s.get('stat') or '', '확인 전'),
                    'now_tsdt': s.get('now_tsdt') or '', 'stat_upd': s.get('stat_upd') or '',
                    'checked_at': s.get('checked_at'), 'error': s.get('error'), 'freed_at': s.get('freed_at')})
    return {'configured': configured(), 'telegram': telegram_ready(), 'watches': out,
            'max': MAX_WATCHES, 'armed_seconds': ARMED_SECONDS}


def add(stat_id, chger_id, zscode, get=None):
    stat_id, chger_id, zscode = str(stat_id or '').strip(), str(chger_id or '').strip(), str(zscode or '').strip()
    if not re.fullmatch(r'[A-Za-z0-9]{2,20}', stat_id) or not re.fullmatch(r'\d{1,4}', chger_id) or not re.fullmatch(r'\d{5}', zscode):
        raise ChargerError('충전기를 다시 골라 주세요.')
    with _lock:
        ws = watches()
        if any(w['stat_id'] == stat_id and _same_id(w['chger_id'], chger_id) for w in ws):
            raise ChargerError('이미 등록한 충전기예요.')
        if len(ws) >= MAX_WATCHES:
            raise ChargerError(f'충전기는 {MAX_WATCHES}대까지 등록할 수 있어요.')
    c = next((i for i in fetch_region(zscode, stat_id, get=get) if _same_id(i.get('chgerId'), chger_id)), None)
    if not c:
        raise ChargerError('그 충전기를 찾지 못했어요.')
    b = _brief(c)
    with _lock:
        ws = watches()
        wid = f'{stat_id}-{b["chger_id"]}'
        ws.append({'id': wid, 'stat_id': stat_id, 'chger_id': b['chger_id'], 'zscode': zscode, 'name': b['name'],
                   'addr': b['addr'], 'type': b['type'], 'output': b['output'], 'on': False, 'once': True})
        _store(WATCH_KEY, ws)
        st = states()
        st[wid] = _observe(None, c, _now())[0]
        _store(STATE_KEY, st)
    return overview()


def remove(wid):
    with _lock:
        ws = watches()
        if not any(w['id'] == wid for w in ws):
            raise ChargerError('없는 충전기예요.')
        _store(WATCH_KEY, [w for w in ws if w['id'] != wid])
        st = states()
        st.pop(wid, None)
        _store(STATE_KEY, st)
    return overview()


def update(wid, changes):
    """알림 켜기·끄기(on), 한 번만(once)"""
    if not isinstance(changes, dict) or not changes or any(k not in ('on', 'once') or not isinstance(v, bool) for k, v in changes.items()):
        raise ChargerError('잘못된 요청이에요.')
    with _lock:
        ws = watches()
        w = next((w for w in ws if w['id'] == wid), None)
        if not w:
            raise ChargerError('없는 충전기예요.')
        w.update(changes)
        _store(WATCH_KEY, ws)
        if changes.get('on'):
            # 켜면 바로 다음 확인에서 받게
            st = states()
            if wid in st:
                st[wid]['checked_ts'] = 0
                _store(STATE_KEY, st)
    return overview()


# ==========================================
# 상태 판단
# ==========================================
def _now():
    return datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def _observe(prev, c, now):
    """직전 상태(prev)와 새로 받은 충전기(c)로 새 상태와 일어난 일('freed'·'unknown'·None)"""
    stat = str(c.get('stat') or '9')
    prev = prev or {}
    last_known = prev.get('last_known')
    event = None
    if prev.get('stat') is not None and stat != prev.get('stat'):
        if stat == FREE and last_known == IN_USE:
            event = 'freed'
        elif stat in UNKNOWN:
            event = 'unknown'
    new = {'stat': stat, 'last_known': last_known if stat in UNKNOWN else stat, 'now_tsdt': c.get('nowTsdt') or '',
           'stat_upd': c.get('statUpdDt') or '', 'checked_at': now, 'checked_ts': time.time(), 'error': None,
           'err': 0, 'err_alerted': prev.get('err_alerted', False), 'freed_at': now if event == 'freed' else prev.get('freed_at')}
    return new, event


def _minutes_since(ts):
    try:
        return int((datetime.now() - datetime.strptime(ts, '%Y%m%d%H%M%S')).total_seconds() // 60)
    except (TypeError, ValueError):
        return None


def _url():
    base = re.sub(r'/[^/]*\.html?$', '', (DDNS_URL or '').strip().split('#')[0].split('?')[0]).rstrip('/')
    return f'{base}/charger/' if base.startswith(('http://', 'https://')) else ''


def telegram_ready():
    try:
        from notifier import _configured
        return bool(_configured())
    except Exception:
        return False


def _default_send(text):
    from notifier import _send_html, _configured
    if not _configured():
        return False
    base = {'parse_mode': 'HTML'}
    url = _url()
    if url:
        base['reply_markup'] = {'inline_keyboard': [[{'text': '🔌 충전기 보기', 'url': url}]]}
    return _send_html(base, text, '충전기 알림')


def _label(w):
    return f"{html.escape(w['name'])} {html.escape(w['chger_id'])}번"


def build_freed(w, prev):
    used = _minutes_since(prev.get('now_tsdt'))
    lines = [f"🔌 <b>{_label(w)} 충전기가 비었어요</b>", '지금 가면 꽂을 수 있어요.']
    if used is not None and 0 <= used < 24 * 60:
        lines.append(f'앞 차가 약 {used}분 쓰고 빠졌어요.')
    if w.get('addr'):
        lines.append(f"📍 {html.escape(w['addr'])}")
    if w.get('once'):
        lines.append('(한 번만 알림이라 이 충전기 알림은 꺼졌어요)')
    return '\n'.join(lines)


def build_unknown(w, stat):
    return f"⚠️ {_label(w)}: 지금 <b>{STAT_NAMES.get(stat, stat)}</b> 상태라 빈자리를 확인할 수 없어요."


def build_error(w, err):
    return f"⚠️ {_label(w)} 상태를 계속 받지 못하고 있어요.\n{html.escape(err)}"


# ==========================================
# 한 번 확인
# ==========================================
def tick(now_ts=None, send=None, get=None):
    """확인할 때가 된 충전기를 받아 상태를 고치고 알림. 보낸 글 목록 (시험용)"""
    now_ts = time.time() if now_ts is None else now_ts
    send = send or _default_send
    ws, st = watches(), states()
    due = [w for w in ws if now_ts - st.get(w['id'], {}).get('checked_ts', 0) >= (ARMED_SECONDS if w.get('on') else IDLE_SECONDS) - 5]
    if not due or not configured():
        return []
    sent, now, off = [], _now(), set()
    regions = {}
    for w in due:
        regions.setdefault(w['zscode'], []).append(w)
    for zscode, group in regions.items():
        stat_id = group[0]['stat_id'] if len({w['stat_id'] for w in group}) == 1 else None
        try:
            items = fetch_region(zscode, stat_id, get=get)
            err = None
        except ChargerError as e:
            items, err = [], str(e)
        for w in group:
            prev = st.get(w['id'], {})
            c = None if err else next((i for i in items if i.get('statId') == w['stat_id'] and _same_id(i.get('chgerId'), w['chger_id'])), None)
            if c is None:
                e = err or '충전기 정보가 목록에 없어요 (없어졌거나 번호가 바뀌었을 수 있어요).'
                streak = prev.get('err', 0) + 1
                st[w['id']] = {**prev, 'error': e, 'err': streak, 'checked_at': now, 'checked_ts': now_ts}
                if w.get('on') and streak >= ERROR_STREAK and not prev.get('err_alerted'):
                    text = build_error(w, e)
                    send(text)
                    sent.append(text)
                    st[w['id']]['err_alerted'] = True
                continue
            new, event = _observe(prev, c, now)
            new['checked_ts'] = now_ts
            if prev.get('err_alerted'):
                new['err_alerted'] = False
            st[w['id']] = new
            if not w.get('on') or not event:
                continue
            text = build_freed(w, prev) if event == 'freed' else build_unknown(w, new['stat'])
            send(text)
            sent.append(text)
            if event == 'freed' and w.get('once'):
                off.add(w['id'])
    with _lock:
        # 확인하는 동안 화면에서 바꾼 등록 목록을 덮어쓰지 않게 다시 읽어 고침
        cur = watches()
        if off:
            for w in cur:
                if w['id'] in off:
                    w['on'] = False
            _store(WATCH_KEY, cur)
        ids = {w['id'] for w in cur}
        _store(STATE_KEY, {k: v for k, v in st.items() if k in ids})
    return sent


def send_test():
    from notifier import _configured
    if not _configured():
        raise ChargerError('텔레그램이 아직 연결되지 않았어요.')
    if not _default_send('🔔 충전기 알림 시험이에요. 이 대화방으로 충전기 빈자리 알림이 와요.'):
        raise ChargerError('텔레그램으로 보내지 못했어요. 잠시 뒤 다시 해 주세요.')
    return overview()


def _run():
    while True:
        try:
            for text in tick():
                log_msg(f"[충전기] 보냄: {re.sub('<[^>]+>', '', text.splitlines()[0])}")
        except Exception as e:
            log_msg(f"[충전기] 확인 실패: {short_err(e)}", "WARN")
        time.sleep(TICK_SECONDS)


def start():
    if not configured():
        log_msg("[충전기] 인증키가 없어 충전기 확인을 끔")
        return
    threading.Thread(target=_run, daemon=True).start()
    log_msg(f"[충전기] 시작 (알림 켠 충전기 {ARMED_SECONDS}초마다)")
