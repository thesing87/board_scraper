"""충전기 빈자리 알림 (/charger/, 대시보드 '충전기' 카드). 웹서버 안에서 따로 돎 (web_server.run_api_server)

- '충전기' 기능을 받은 회원마다 자기가 등록한 충전기만 봄 (등록마다 user: 회원 id, 없으면 원래 관리자).
  알림은 원래 관리자는 텔레그램, 다른 회원은 YeYe홈 앱 알림 (user_push.py). 등록은 사람마다 MAX_WATCHES개까지.
  user를 받는 함수는 user가 None이면 원래 관리자 것 (예전에 부르던 대로)

- 공공데이터포털 '한국환경공단_전기자동차 충전소 정보'(B552584/EvCharger getChargerInfo)로 등록한 충전기의 상태를 봄.
  상태 코드: 1 통신이상 · 2 충전대기 · 3 충전중 · 4 운영중지 · 5 점검중 · 9 상태미확인
- 충전이 끝나도 커넥터가 꽂혀 있는 동안은 '충전중'(3)으로 남고, 커넥터를 뽑아야 '충전대기'(2)가 됨.
  그래서 3 → 2 (사이에 통신이상 등이 끼어도) 를 '차가 빠짐'으로 보고 텔레그램으로 알림.
  커넥터만 뽑고 차는 그대로 세워 둔 경우는 알 수 없음 (화면에도 적어 둠)
- 알림 켠 충전기는 2분마다, 꺼 둔 충전기는 화면 표시용으로 10분마다 확인. 같은 시군구의 충전기는 한 번에 받음
- '한 번만'이면 빈자리 알림을 보낸 뒤 알림이 저절로 꺼짐 (가려고 기다릴 때)
- 충전소 전체 등록(kind 'station'): 그 충전소의 충전기를 모두 따로 보고, 한 대라도 3 → 2면 '비었어요' (몇 번이 비었는지·빈 대수).
  아파트·마트 주차장처럼 한 곳에 여러 대가 있을 때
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
import user_push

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
            'stat': str(i.get('stat') or ''), 'now_tsdt': i.get('nowTsdt') or '', 'stat_upd': i.get('statUpdDt') or '',
            # 운영 업체·연락처, 설치 위치(예: 지하 1층), 이용 시간, 이용 제한(예: 입주민 전용)
            'busi': (i.get('busiNm') or i.get('bnm') or '').strip(), 'busi_call': (i.get('busiCall') or '').strip(),
            'location': _clean(i.get('location')), 'use_time': _clean(i.get('useTime')), 'limit': _limit(i)}


INFO_KEYS = ('busi', 'busi_call', 'location', 'use_time', 'limit')


def _clean(v):
    """빈 값으로 쓰이는 'null'·'-' 등은 빈 문자열로"""
    v = ' '.join(str(v or '').split())
    return '' if v.lower() in ('null', 'none', '-', '0') else v


def _limit(i):
    if str(i.get('limitYn') or '').upper() != 'Y':
        return ''
    return _clean(i.get('limitDetail')) or '이용 제한 있음'


def _info(briefs):
    """등록·화면용 부가 정보. 충전소 전체면 충전기마다 다른 항목(설치 위치 등)은 모두 같을 때만"""
    out = {}
    for k in INFO_KEYS:
        vals = {b[k] for b in briefs if b[k]}
        out[k] = vals.pop() if len(vals) == 1 else ''
    return out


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
        s.update(_info(s['chargers']))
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


def watches(user=False):
    """등록 목록. user를 주면 그 사람 것만 (None은 원래 관리자)"""
    ws = _load(WATCH_KEY, [])
    return ws if user is False else [w for w in ws if w.get('user') == _who(user)]


def _who(user):
    """등록에 적는 주인: 원래 관리자는 None (예전 등록과 같게), 다른 회원은 id"""
    return None if user is None or user.get('owner') else user['id']


def _watch_id(user, base):
    """등록 id: 원래 관리자는 예전처럼 '충전소-충전기', 다른 회원은 앞에 'u회원id-' (같은 충전기를 여럿이 등록해도 겹치지 않게)"""
    who = _who(user)
    return base if who is None else f'u{who}-{base}'


def states():
    return _load(STATE_KEY, {})


def is_station(w):
    """충전소 전체를 등록한 것 (그 충전소의 충전기 중 한 대라도 비면 알림)"""
    return w.get('kind') == 'station'


def station_counts(s):
    """충전소 전체 상태(s['chargers'])의 빈·사용 중·확인 불가 대수"""
    stats = [c.get('stat') for c in (s.get('chargers') or {}).values()]
    return {'free': stats.count(FREE), 'busy': stats.count(IN_USE), 'total': len(stats)}


def _station_stat(counts):
    """충전소 전체의 대표 상태: 한 대라도 비면 충전대기, 아니면 사용 중이 있으면 충전중"""
    if not counts['total']:
        return None
    return FREE if counts['free'] else IN_USE if counts['busy'] else '9'


UNIT_KEYS = ('type', 'output', 'location')


def _units(briefs):
    """충전소 전체의 충전기마다 바뀌지 않는 정보 {충전기ID: {종류, 출력, 설치 위치}}"""
    return {b['chger_id']: {k: b[k] for k in UNIT_KEYS} for b in briefs}


def _station_rows(w, s):
    """화면용: 충전소 전체 안의 충전기마다 번호·상태·종류·출력·설치 위치·ID (번호 순)"""
    units, subs = w.get('units') or {}, s.get('chargers') or {}
    rows = []
    for cid in sorted(set(units) | set(subs)):
        sub, u = subs.get(cid, {}), units.get(cid, {})
        rows.append({'chger_id': cid, 'code': f"{w['stat_id']}-{cid}", 'stat': sub.get('stat'),
                     'stat_name': STAT_NAMES.get(sub.get('stat') or '', '확인 전'), 'now_tsdt': sub.get('now_tsdt') or '',
                     'freed_at': sub.get('freed_at'), **{k: u.get(k, '') for k in UNIT_KEYS}})
    return rows


def overview(user=None):
    """화면용: 그 사람이 등록한 충전기(또는 충전소 전체)마다 정보 + 지금 상태"""
    st = states()
    out = []
    for w in watches(user):
        s = st.get(w['id'], {})
        row = {**{k: '' for k in INFO_KEYS}, **w, 'code': watch_code(w), 'checked_at': s.get('checked_at'), 'error': s.get('error'), 'freed_at': s.get('freed_at')}
        if is_station(w):
            counts = station_counts(s)
            stat = _station_stat(counts)
            row.update(counts, stat=stat, now_tsdt='', stat_upd='',
                       stat_name=f"빈 충전기 {counts['free']}/{counts['total']}대" if counts['total'] else '확인 전',
                       chargers=_station_rows(w, s))
        else:
            row.update(stat=s.get('stat'), stat_name=STAT_NAMES.get(s.get('stat') or '', '확인 전'),
                       now_tsdt=s.get('now_tsdt') or '', stat_upd=s.get('stat_upd') or '')
        out.append(row)
    who = _who(user)
    return {'configured': configured(), 'telegram': telegram_ready() if who is None else False,
            'channel': 'telegram' if who is None else 'push', 'push': False if who is None else user_push.ready(who),
            'watches': out, 'max': MAX_WATCHES, 'armed_seconds': ARMED_SECONDS}


def _type_summary(chargers):
    """충전소 충전기 종류 요약 (예: 'DC콤보 2 · AC완속 6')"""
    counts = {}
    for b in chargers:
        counts[b['type'] or '기타'] = counts.get(b['type'] or '기타', 0) + 1
    return ' · '.join(f'{t} {n}' for t, n in sorted(counts.items(), key=lambda x: -x[1]))


def add(stat_id, chger_id, zscode, get=None, user=None):
    """충전기 한 대(chger_id) 또는 충전소 전체(chger_id가 비었거나 'all') 등록"""
    stat_id, chger_id, zscode = str(stat_id or '').strip(), str(chger_id or '').strip(), str(zscode or '').strip()
    whole = chger_id in ('', 'all')
    if not re.fullmatch(r'[A-Za-z0-9]{2,20}', stat_id) or not (whole or re.fullmatch(r'\d{1,4}', chger_id)) or not re.fullmatch(r'\d{5}', zscode):
        raise ChargerError('충전기를 다시 골라 주세요.')
    with _lock:
        ws = watches(user)
        if whole and any(is_station(w) and w['stat_id'] == stat_id for w in ws):
            raise ChargerError('이미 전체를 등록한 충전소예요.')
        if not whole and any(not is_station(w) and w['stat_id'] == stat_id and _same_id(w['chger_id'], chger_id) for w in ws):
            raise ChargerError('이미 등록한 충전기예요.')
        if len(ws) >= MAX_WATCHES:
            raise ChargerError(f'충전기·충전소는 합쳐서 {MAX_WATCHES}개까지 등록할 수 있어요.')
    items = fetch_region(zscode, stat_id, get=get)
    now = _now()
    if whole:
        if not items:
            raise ChargerError('그 충전소를 찾지 못했어요.')
        briefs = [_brief(i) for i in items]
        wid = _watch_id(user, f'{stat_id}-all')
        watch = {'id': wid, 'user': _who(user), 'kind': 'station', 'stat_id': stat_id, 'chger_id': '', 'zscode': zscode, 'name': briefs[0]['name'],
                 'addr': briefs[0]['addr'], 'type': _type_summary(briefs), 'output': '', 'on': False, 'once': True,
                 **_info(briefs), 'units': _units(briefs)}
        state = {'chargers': {b['chger_id']: _observe(None, i, now)[0] for b, i in zip(briefs, items)},
                 'checked_at': now, 'checked_ts': time.time(), 'error': None, 'err': 0}
    else:
        c = next((i for i in items if _same_id(i.get('chgerId'), chger_id)), None)
        if not c:
            raise ChargerError('그 충전기를 찾지 못했어요.')
        b = _brief(c)
        wid = _watch_id(user, f'{stat_id}-{b["chger_id"]}')
        watch = {'id': wid, 'user': _who(user), 'stat_id': stat_id, 'chger_id': b['chger_id'], 'zscode': zscode, 'name': b['name'],
                 'addr': b['addr'], 'type': b['type'], 'output': b['output'], 'on': False, 'once': True, **_info([b])}
        state = _observe(None, c, now)[0]
    with _lock:
        if any(w['id'] == wid for w in watches()):
            raise ChargerError('이미 등록한 충전기예요.')
        ws = watches()
        ws.append(watch)
        _store(WATCH_KEY, ws)
        st = states()
        st[wid] = state
        _store(STATE_KEY, st)
    return overview(user)


def remove(wid, user=None):
    with _lock:
        ws = watches()
        if not any(w['id'] == wid and w.get('user') == _who(user) for w in ws):
            raise ChargerError('없는 충전기예요.')
        _store(WATCH_KEY, [w for w in ws if w['id'] != wid])
        st = states()
        st.pop(wid, None)
        _store(STATE_KEY, st)
    return overview(user)


def update(wid, changes, user=None):
    """알림 켜기·끄기(on), 한 번만(once)"""
    if not isinstance(changes, dict) or not changes or any(k not in ('on', 'once') or not isinstance(v, bool) for k, v in changes.items()):
        raise ChargerError('잘못된 요청이에요.')
    with _lock:
        ws = watches()
        w = next((w for w in ws if w['id'] == wid and w.get('user') == _who(user)), None)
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
    return overview(user)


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


def _push(user_id):
    """회원의 앱 알림으로 보내는 send"""
    return lambda text: bool(user_push.send(user_id, text, 'charger', label='충전기 알림'))


def _active_members():
    """알림을 보낼 회원 id: 허락받고 '충전기' 기능이 있는 사람"""
    import accounts
    with _db() as conn:
        return {r[0] for r in conn.execute(f"SELECT u.id FROM ledger_users u WHERE u.status = 'approved' "
                                           f"AND {accounts.has_feature_sql('u', 'charger')}")}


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
    if is_station(w):
        return f"{html.escape(w['name'])} (전체)"
    return f"{html.escape(w['name'])} {html.escape(w['chger_id'])}번"


def watch_code(w):
    """충전기를 가리키는 ID: 한 대면 '충전소ID-충전기ID', 충전소 전체면 충전소 ID"""
    return w['stat_id'] if is_station(w) else f"{w['stat_id']}-{w['chger_id']}"


def _info_lines(w):
    """알림 아래쪽 정보 줄: 주소(설치 위치) · 업체·연락처·ID · 이용 시간 · 이용 제한"""
    e = html.escape
    lines = []
    if w.get('addr'):
        lines.append(f"📍 {e(w['addr'])}" + (f" ({e(w['location'])})" if w.get('location') else ''))
    who = ' · '.join(x for x in (e(w.get('busi') or ''), f"☎ {e(w['busi_call'])}" if w.get('busi_call') else '') if x)
    lines.append(f"🏢 {who + ' · ' if who else ''}ID {e(watch_code(w))}")
    if w.get('use_time'):
        lines.append(f"🕘 이용 시간 {e(w['use_time'])}")
    if w.get('limit'):
        lines.append(f"⛔ {e(w['limit'])}")
    return lines


def build_station_freed(w, freed, counts):
    """충전소 전체: freed = 이번에 빈 충전기 번호들"""
    ids = ', '.join(f'{html.escape(c)}번' for c in sorted(freed))
    lines = [f"🔌 <b>{html.escape(w['name'])} 충전기가 비었어요</b> ({ids})",
             f"지금 빈 충전기 {counts['free']}/{counts['total']}대 · 지금 가면 꽂을 수 있어요."]
    lines += _info_lines(w)
    if w.get('once'):
        lines.append('(한 번만 알림이라 이 충전소 알림은 꺼졌어요)')
    return '\n'.join(lines)


def build_freed(w, prev):
    used = _minutes_since(prev.get('now_tsdt'))
    lines = [f"🔌 <b>{_label(w)} 충전기가 비었어요</b>", '지금 가면 꽂을 수 있어요.']
    if used is not None and 0 <= used < 24 * 60:
        lines.append(f'앞 차가 약 {used}분 쓰고 빠졌어요.')
    lines += _info_lines(w)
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
    ws, st = watches(), states()
    # 회원 등록은 그 회원이 아직 '충전기' 기능을 가졌을 때만 (원래 관리자 등록은 늘)
    members = _active_members() if any(w.get('user') is not None for w in ws) else set()
    ws = [w for w in ws if w.get('user') is None or w['user'] in members]
    # send를 주면 모든 알림을 그리로 (시험용), 아니면 원래 관리자는 텔레그램·회원은 앱 알림
    pick = (lambda w: send) if send else (lambda w: _default_send if w.get('user') is None else _push(w['user']))
    due = [w for w in ws if now_ts - st.get(w['id'], {}).get('checked_ts', 0) >= (ARMED_SECONDS if w.get('on') else IDLE_SECONDS) - 5]
    if not due or not configured():
        return []
    sent, now, off, infos = [], _now(), set(), {}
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
            # 업체·위치·이용 시간 등은 받을 때마다 새 값으로 (예전에 등록해 이 항목이 없던 것도 채워짐)
            mine = [] if err else [i for i in items if i.get('statId') == w['stat_id']
                                   and (is_station(w) or _same_id(i.get('chgerId'), w['chger_id']))]
            if mine:
                briefs = [_brief(i) for i in mine]
                info = _info(briefs)
                if is_station(w):
                    info.update(units=_units(briefs), type=_type_summary(briefs))
                if any(w.get(k, '' if k != 'units' else {}) != v for k, v in info.items()):
                    w.update(info)
                    infos[w['id']] = info
            if is_station(w):
                text, freed = _tick_station(w, prev, items, err, st, now, now_ts)
                if text:
                    pick(w)(text)
                    sent.append(text)
                    if freed and w.get('once'):
                        off.add(w['id'])
                continue
            c = None if err else next((i for i in items if i.get('statId') == w['stat_id'] and _same_id(i.get('chgerId'), w['chger_id'])), None)
            if c is None:
                e = err or '충전기 정보가 목록에 없어요 (없어졌거나 번호가 바뀌었을 수 있어요).'
                streak = prev.get('err', 0) + 1
                st[w['id']] = {**prev, 'error': e, 'err': streak, 'checked_at': now, 'checked_ts': now_ts}
                if w.get('on') and streak >= ERROR_STREAK and not prev.get('err_alerted'):
                    text = build_error(w, e)
                    pick(w)(text)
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
            pick(w)(text)
            sent.append(text)
            if event == 'freed' and w.get('once'):
                off.add(w['id'])
    with _lock:
        # 확인하는 동안 화면에서 바꾼 등록 목록을 덮어쓰지 않게 다시 읽어 고침
        cur = watches()
        if off or infos:
            for w in cur:
                if w['id'] in off:
                    w['on'] = False
                w.update(infos.get(w['id'], {}))
            _store(WATCH_KEY, cur)
        ids = {w['id'] for w in cur}
        _store(STATE_KEY, {k: v for k, v in st.items() if k in ids})
    return sent


def _tick_station(w, prev, items, err, st, now, now_ts):
    """충전소 전체 하나를 고침. (보낼 글 또는 None, 빈자리 알림인지). 충전기마다 따로 상태를 두고, 한 대라도 3 → 2면 알림.
    통신이상 알림은 대수가 많으면 시끄러워 보내지 않고 화면에만 (빈 대수에서 빠짐)"""
    mine = [] if err else [i for i in items if i.get('statId') == w['stat_id']]
    if not mine:
        e = err or '충전소 정보가 목록에 없어요 (없어졌거나 번호가 바뀌었을 수 있어요).'
        streak = prev.get('err', 0) + 1
        st[w['id']] = {**prev, 'error': e, 'err': streak, 'checked_at': now, 'checked_ts': now_ts}
        if w.get('on') and streak >= ERROR_STREAK and not prev.get('err_alerted'):
            st[w['id']]['err_alerted'] = True
            return build_error(w, e), False
        return None, False
    old = prev.get('chargers') or {}
    subs, freed = {}, []
    for i in mine:
        cid = str(i.get('chgerId') or '')
        sub, event = _observe(old.get(cid), i, now)
        subs[cid] = sub
        if event == 'freed':
            freed.append(cid)
    new = {'chargers': subs, 'checked_at': now, 'checked_ts': now_ts, 'error': None, 'err': 0,
           'err_alerted': False, 'freed_at': now if freed else prev.get('freed_at')}
    st[w['id']] = new
    if w.get('on') and freed:
        return build_station_freed(w, freed, station_counts(new)), True
    return None, False


def send_test(user=None):
    who = _who(user)
    if who is not None:
        if not user_push.ready(who):
            raise ChargerError('알림 받을 휴대폰이 없어요. YeYe홈 앱에 로그인하고 알림을 켜 주세요.')
        if not _push(who)('🔔 충전기 알림 시험이에요\n이 휴대폰으로 충전기 빈자리 알림이 와요.'):
            raise ChargerError('휴대폰으로 보내지 못했어요. 잠시 뒤 다시 해 주세요.')
        return overview(user)
    from notifier import _configured
    if not _configured():
        raise ChargerError('텔레그램이 아직 연결되지 않았어요.')
    if not _default_send('🔔 충전기 알림 시험이에요. 이 대화방으로 충전기 빈자리 알림이 와요.'):
        raise ChargerError('텔레그램으로 보내지 못했어요. 잠시 뒤 다시 해 주세요.')
    return overview(user)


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
