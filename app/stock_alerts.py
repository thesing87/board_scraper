"""주식 텔레그램 알림 (키워드 알림과 같은 대화방). 웹서버 안에서 1분마다 따로 돎 (web_server.run_api_server)

- 아침 8시: 지금 수익 현황 (어제 하루, 총 평가·총 수익, 종목별 수익률) — 매일, 8시대에 한 번
  어제 하루 = 어제 국내장(장 중·마감 때 남긴 국내 종목 오늘 손익) + 지난밤 미국장(아침에 받은 토스 값)과 많이 오르내린 종목.
  어제 장이 없었으면 오늘 국내장이 열리는 날(월요일·연휴 뒤)만 지난 거래일 것을, 아니면(일요일 등) 빼고 보냄
- 국내장 마감: 정규장이 끝나고 10분 뒤 국내 종목의 오늘 결과 (휴장일엔 없음, 토스 장 운영 정보). 미국장 결과는 아침 8시 알림에
- 급등락: 장이 열린 동안 종목이 오늘 ±5%·±10%, 전체가 ±3%·±6%를 넘으면 단계마다 하루 한 번
- 평단 돌파: 장이 열린 동안 현재가가 평균 단가를 넘어서거나(본전 회복) 아래로 내려가면. 평단 근처에서 오르내릴 때
  여러 번 오지 않게 ±0.3%를 넘어야 바뀐 것으로 보고, 같은 쪽은 하루 한 번
- 연결 오류: 토스에서 시세를 3번 잇달아 못 받으면 하루 한 번, 다시 받으면 '다시 받아요' 한 번
- 토스를 확인할 때마다 자산 추이(stock_history)의 오늘 줄도 지금 값으로 저장 (stocks.record_history)
- 보낸 것·평단 위치는 DB meta(stock_alerts)에 둠 (재시작해도 같은 알림을 다시 보내지 않게). 일주일 지난 기록은 지움
"""
import html
import json
import re
import threading
import time
from datetime import datetime, timedelta

import stocks
from config import log_msg, short_err, DDNS_URL
from storage import _db, _get_meta, _set_meta

CHECK_SECONDS = 60
MORNING_HOUR = 8
CLOSE_DELAY = timedelta(minutes=10)      # 국내 정규장 끝나고 이만큼 뒤 (마지막 체결가가 자리 잡게)
CLOSE_WINDOW = timedelta(hours=2)        # 그 뒤 이 안에만 (서버가 오래 꺼져 있었으면 늦은 마감 알림은 안 보냄)
MOVE_LEVELS = (5, 10)                    # 종목 오늘 등락 %
TOTAL_LEVELS = (3, 6)                    # 전체 오늘 등락 %
AVG_BAND = 0.003                         # 평단 위·아래를 바꿔 보는 폭
ERROR_STREAK = 3
MORNING_ITEMS = 10
MOVERS = 3                               # 어제 하루의 오른·내린 종목 수
META_KEY = 'stock_alerts'
SETTINGS_KEY = 'stock_alert_settings'
# 알림 설정 (설정 탭, 텔레그램 대화방이 하나라 관리자 모두가 같이 씀). 처음 값은 예전에 고정이던 값 그대로
DEFAULTS = {'on': True, 'morning': True, 'morning_hour': MORNING_HOUR, 'close': True,
            'move': True, 'move_levels': list(MOVE_LEVELS), 'watch': True, 'watch_levels': [5, 10],
            'total': True, 'total_levels': list(TOTAL_LEVELS), 'avg': True, 'error': True,
            'quiet': False, 'quiet_from': 23, 'quiet_to': 7}
LEVEL_CHOICES = {'move_levels': (3, 5, 10, 15), 'watch_levels': (3, 5, 10, 15), 'total_levels': (2, 3, 6, 10)}
MORNING_HOURS = (7, 8, 9)
SWITCHES = ('on', 'morning', 'close', 'move', 'watch', 'total', 'avg', 'error', 'quiet')
KEEP_DAYS = 7
WD = '월화수목금토일'
MINUS = '−'


# ==========================================
# 설정
# ==========================================
def settings():
    with _db() as conn:
        raw = _get_meta(conn, SETTINGS_KEY)
    try:
        saved = json.loads(raw) if raw else {}
    except ValueError:
        saved = {}
    out = {**DEFAULTS, **{k: v for k, v in (saved or {}).items() if k in DEFAULTS}}
    return out


def save_settings(params):
    """바꾼 칸만 받아 맞는지 보고 저장. 저장한 전체를 돌려줌"""
    new = params.get('alerts')
    if not isinstance(new, dict):
        raise stocks.StockError('잘못된 요청입니다.')
    cur = settings()
    for k, v in new.items():
        if k in SWITCHES:
            if not isinstance(v, bool):
                raise stocks.StockError('잘못된 요청입니다.')
            cur[k] = v
        elif k in LEVEL_CHOICES:
            if not isinstance(v, list) or not 1 <= len(set(v)) <= 2 or any(type(x) is not int or x not in LEVEL_CHOICES[k] for x in v):
                raise stocks.StockError('기준은 한두 개를 골라 주세요.')
            cur[k] = sorted(set(v))
        elif k == 'morning_hour':
            if type(v) is not int or v not in MORNING_HOURS:
                raise stocks.StockError('아침 알림 시각을 다시 골라 주세요.')
            cur[k] = v
        elif k in ('quiet_from', 'quiet_to'):
            if type(v) is not int or not 0 <= v <= 23:
                raise stocks.StockError('시간을 다시 골라 주세요.')
            cur[k] = v
        else:
            raise stocks.StockError('잘못된 요청입니다.')
    if cur['quiet_from'] == cur['quiet_to']:
        raise stocks.StockError('조용히 할 시작과 끝 시각이 같아요.')
    with _db() as conn, conn:
        _set_meta(conn, SETTINGS_KEY, json.dumps(cur, ensure_ascii=False))
    return cur


def quiet_now(cfg, now):
    """지금이 '밤에는 조용히' 시간인지 (끝 시각은 빼고, 자정을 넘을 수 있음)"""
    if not cfg.get('quiet'):
        return False
    a, b, h = cfg['quiet_from'], cfg['quiet_to'], now.hour
    return a <= h < b if a < b else h >= a or h < b


def send_test():
    from notifier import _configured
    if not _configured():
        raise stocks.StockError('텔레그램이 아직 연결되지 않았어요.')
    if not _default_send('🔔 주식 알림 시험이에요. 이 대화방으로 주식 알림이 와요.'):
        raise stocks.StockError('텔레그램으로 보내지 못했어요. 잠시 뒤 다시 해 주세요.')
    return {}


def telegram_ready():
    try:
        from notifier import _configured
        return bool(_configured())
    except Exception:
        return False


# ==========================================
# 숫자
# ==========================================
def _won(n):
    return f'{round(abs(n)):,}원'


def _sign(n, digits=0):
    r = round(n, digits)
    return '+' if r > 0 else MINUS if r < 0 else ''


def _swon(n):
    return f'{_sign(n)}{_won(n)}'


def _pct(r):
    return f'{_sign(r * 100, 1)}{abs(r * 100):.1f}%'


def _price(n, cur):
    return f'${abs(n):,.2f}' if cur == 'USD' else _won(n)


def _name(i, many):
    """종목 이름 (증권사가 여럿이면 직접 넣은 것은 증권사도)"""
    name = html.escape(i['name'])
    return f"{name}({html.escape(re.sub('증권$', '', i['broker']))})" if many and i['source'] == 'manual' else name


def _day(items):
    day = sum(i['day_krw'] or 0 for i in items)
    value = sum(i['value_krw'] for i in items)
    return day, (day / (value - day) if value - day else 0.0)


def _by_stock(items):
    """같은 종목(국가·종목 코드)끼리 묶음. 묶음 안은 평가금액이 큰 보유분부터"""
    groups = {}
    for i in items:
        groups.setdefault((i['country'], i['symbol']), []).append(i)
    return [sorted(g, key=lambda i: -i['value_krw']) for g in groups.values()]


def _merge(g):
    """한 종목의 여러 보유분을 알림용 하나로: 현재가·등락률은 가장 큰 보유분, 평가·수익은 합침, 증권사 표시는 빼고"""
    top = g[0]
    if len(g) == 1:
        return top
    value, purchase = sum(i['value_krw'] for i in g), sum(i['purchase_krw'] for i in g)
    return {**top, 'source': 'merged', 'value_krw': value, 'pl_krw': value - purchase,
            'pl_rate': (value - purchase) / purchase if purchase else 0.0}


def _url(key=''):
    base = re.sub(r'/[^/]*\.html?$', '', (DDNS_URL or '').strip().split('#')[0].split('?')[0]).rstrip('/')
    if not base.startswith(('http://', 'https://')):
        return ''
    return f'{base}/stocks/' + (f'#{key}' if key else '')


# ==========================================
# 알림 글
# ==========================================
def _kr_snapshot(items, today):
    """국내 종목의 오늘 손익을 남겨 둠 (다음 날 아침 '어제 하루'에 씀). 장 중·마감 때마다 덮어써서 마지막 값이 남음"""
    keep = ('country', 'symbol', 'name', 'broker', 'source', 'value_krw', 'day_krw', 'day_rate')
    kr = [{k: i[k] for k in keep} for i in items if i['country'] == 'KR' and i['day_krw'] is not None]
    return {'day': today, 'items': kr} if kr else None


def last_sessions(now):
    """마지막으로 끝난 정규장의 한국 날짜 {'KR': date, 'US': date}(미국은 장이 시작한 날)와 오늘 국내장이 열리는지.
    장 운영 정보를 못 받으면 평일로 어림"""
    out, kr_today = {}, None
    for country in ('KR', 'US'):
        try:
            ss = stocks.sessions(country, now)
            done = [start for start, end in ss if end <= now]
            out[country] = max(done).astimezone(stocks.KST).date() if done else None
            if country == 'KR':
                kr_today = any(start.astimezone(stocks.KST).date() == now.date() for start, _ in ss)
        except Exception as e:
            log_msg(f"[주식 알림] 장 운영 정보 확인 실패 ({country}): {short_err(e)}", "DEBUG")
            d = now.date() - timedelta(days=1)
            while d.weekday() >= 5:
                d -= timedelta(days=1)
            out[country] = d
    if kr_today is None:
        kr_today = now.weekday() < 5
    return out, kr_today


def build_yesterday(items, kr_day, now, last, kr_today, many):
    """아침 알림의 '어제 하루' 줄들 (없으면 []). 어제 장이 없었으면 오늘 국내장이 열리는 날만 지난 거래일 것을"""
    days = [d for d in last.values() if d]
    if not days:
        return []
    d = max(days)
    yesterday = now.date() - timedelta(days=1)
    if (d != yesterday and not kr_today) or (now.date() - d).days > 7:
        return []
    wd = WD[d.weekday()]
    used, rows = [], []
    if any(i['country'] == 'KR' for i in items):
        if last.get('KR') != d:
            rows.append('🇰🇷 국내장 휴장')
        elif kr_day and kr_day.get('day') == d.strftime('%Y-%m-%d') and kr_day.get('items'):
            day, rate = _day(kr_day['items'])
            rows.append(f'🇰🇷 국내장 {_swon(day)} ({_pct(rate)})')
            used += kr_day['items']
    us = [i for i in items if i['country'] == 'US']
    if us:
        us = [i for i in us if i['day_krw'] is not None]
        if last.get('US') != d:
            rows.append('🇺🇸 미국장 휴장')
        elif us:
            day, rate = _day(us)
            label = '지난밤 미국장' if d == yesterday else f'{wd}요일 밤 미국장'
            rows.append(f'🇺🇸 {label} {_swon(day)} ({_pct(rate)})')
            used += us
    if not used:
        return []
    day, rate = _day(used)
    title = f'어제 {d.month}/{d.day} ({wd})' if d == yesterday else f'지난 {wd}요일 {d.month}/{d.day}'
    lines = [f'<b>📅 {title}  {_swon(day)} ({_pct(rate)})</b>'] + rows
    # 같은 종목(증권사 여럿)은 하나로: 등락률은 평가금액이 큰 보유분
    tops = [(g[0], html.escape(g[0]['name']) if len(g) > 1 else _name(g[0], many))
            for g in _by_stock([i for i in used if i['day_rate'] is not None])]
    ranked = sorted(tops, key=lambda x: -x[0]['day_rate'])
    ups = [x for x in ranked if round(x[0]['day_rate'] * 100, 1) > 0][:MOVERS]
    downs = [x for x in reversed(ranked) if round(x[0]['day_rate'] * 100, 1) < 0][:MOVERS]
    if ups:
        lines.append('▲ ' + ' · '.join(f"{n} {_pct(i['day_rate'])}" for i, n in ups))
    if downs:
        lines.append('▼ ' + ' · '.join(f"{n} {_pct(i['day_rate'])}" for i, n in downs))
    return lines


def build_morning(s, now, us_closed_recently, yesterday=()):
    t, items = s['totals'], sorted(s['items'], key=lambda i: -i['value_krw'])
    many = len({i['broker'] for i in items}) > 1
    lines = [f"☀️ 아침 수익 현황 · {now.month}/{now.day} ({WD[now.weekday()]}) {now:%H:%M}", '']
    if yesterday:
        lines += list(yesterday) + ['']
    lines += [f"총 평가 <b>{_won(t['value'])}</b>",
              f"총 수익 <b>{_swon(t['pl'])} ({_pct(t['pl_rate'])})</b>"]
    us = [i for i in items if i['country'] == 'US' and i['day_krw'] is not None]
    if not yesterday and us_closed_recently and us:
        day, rate = _day(us)
        lines.append(f"🇺🇸 지난밤 미국장 {_swon(day)} ({_pct(rate)})")
    if items:
        lines += ['', '<b>종목별 수익률</b>']
        lines += [f"· {_name(i, many)} {_won(i['value_krw'])} · {_pct(i['pl_rate']) if i['price'] is not None else '현재가 없음'}"
                  for i in items[:MORNING_ITEMS]]
        if len(items) > MORNING_ITEMS:
            lines.append(f'외 {len(items) - MORNING_ITEMS}종목')
    return '\n'.join(lines)


def build_close(s, now):
    kr = [i for i in s['items'] if i['country'] == 'KR' and i['day_krw'] is not None]
    many = len({i['broker'] for i in s['items']}) > 1
    day, rate = _day(kr)
    t = s['totals']
    lines = [f"📊 국내장 마감 · {now.month}/{now.day} ({WD[now.weekday()]})", '',
             f"국내 종목 오늘 <b>{_swon(day)} ({_pct(rate)})</b>"]
    ranked = sorted(kr, key=lambda i: -(i['day_rate'] or 0))
    ups = [i for i in ranked if (i['day_rate'] or 0) > 0][:3]
    downs = [i for i in reversed(ranked) if (i['day_rate'] or 0) < 0][:3]
    if ups:
        lines.append('🔺 ' + ' · '.join(f"{_name(i, many)} {_pct(i['day_rate'])}" for i in ups))
    if downs:
        lines.append('🔻 ' + ' · '.join(f"{_name(i, many)} {_pct(i['day_rate'])}" for i in downs))
    lines += ['', f"전체 평가 {_won(t['value'])} · 총 수익 {_swon(t['pl'])} ({_pct(t['pl_rate'])})"]
    return '\n'.join(lines)


def build_move(i, level, many):
    up = i['day_rate'] > 0
    return (f"{'🚀' if up else '📉'} {_name(i, many)} 오늘 <b>{_pct(i['day_rate'])}</b> ({'+' if up else MINUS}{level}% 넘음)\n"
            f"현재가 {_price(i['price'], i['currency'])} · 평가 {_won(i['value_krw'])}\n"
            f"총 수익 {_swon(i['pl_krw'])} ({_pct(i['pl_rate'])})")


def build_total_move(s, level):
    t = s['totals']
    up = t['day_rate'] > 0
    return (f"{'🚀' if up else '📉'} 내 주식 전체 오늘 <b>{_swon(t['day'])} ({_pct(t['day_rate'])})</b> ({'+' if up else MINUS}{level}% 넘음)\n"
            f"총 평가 {_won(t['value'])} · 총 수익 {_swon(t['pl'])} ({_pct(t['pl_rate'])})")


def build_avg(i, side, many):
    price, avg, cur = _price(i['price'], i['currency']), _price(i['avg_price'], i['currency']), i['currency']
    if side == 'above':
        return (f"🎉 {_name(i, many)} 평단 회복\n현재가 <b>{price}</b> ≥ 평균 단가 {avg}\n"
                f"총 수익 {_swon(i['pl_krw'])} ({_pct(i['pl_rate'])})")
    return (f"⚠️ {_name(i, many)} 평단 아래로\n현재가 <b>{price}</b> &lt; 평균 단가 {avg}\n"
            f"총 수익 {_swon(i['pl_krw'])} ({_pct(i['pl_rate'])})")


# ==========================================
# 한 번 확인 (1분마다)
# ==========================================
def _load():
    with _db() as conn:
        raw = _get_meta(conn, META_KEY)
    try:
        st = json.loads(raw) if raw else {}
    except ValueError:
        st = {}
    st.setdefault('sent', {})
    st.setdefault('avg', {})
    st.setdefault('err', 0)
    return st


def _save(st, today):
    oldest = (datetime.strptime(today, '%Y-%m-%d') - timedelta(days=KEEP_DAYS)).strftime('%Y-%m-%d')
    st['sent'] = {k: v for k, v in st['sent'].items() if v >= oldest}
    with _db() as conn, conn:
        _set_meta(conn, META_KEY, json.dumps(st, ensure_ascii=False))


def _default_send(text, key='', silent=False):
    from notifier import _send_html, _configured
    if not _configured():
        return False
    url = _url(key)
    base = {"parse_mode": "HTML"}
    if silent:
        base["disable_notification"] = True
    if url:
        base["reply_markup"] = {"inline_keyboard": [[{"text": "📈 주식 보기", "url": url}]]}
    return _send_html(base, text, "주식 알림")


def tick(now=None, send=None):
    """한 번 확인하고 보낼 알림을 보냄. 보낸 글 목록 반환 (시험용)"""
    if not stocks.configured():
        return []
    send = send or _default_send
    now = (now or datetime.now().astimezone()).astimezone(stocks.KST)
    today = now.strftime('%Y-%m-%d')
    st = _load()
    sent = st['sent']
    out = []
    cfg = settings()
    quiet = quiet_now(cfg, now)

    def fire(key, text, link='', kind=''):
        """kind 알림이 꺼져 있으면 보내지 않고 보낸 것으로만 (다시 켜도 그날 지난 것은 안 옴)"""
        sent[key] = today
        if not cfg['on'] or (kind and not cfg.get(kind)):
            return
        # 아침 현황·장 마감은 정한 시각에 오는 것이라 조용히 하지 않음
        if quiet and kind not in ('morning', 'close'):
            send(text, link, silent=True)
        else:
            send(text, link)
        out.append(text)

    morning_due = now.hour == cfg['morning_hour'] and sent.get('morning') != today
    close_due = False
    us_closed_recently = False
    try:
        open_ = stocks.market_open(now)
        kr_close = [end for _, end in stocks.sessions('KR', now) if end.astimezone(stocks.KST).date() == now.date()]
        close_due = bool(kr_close) and kr_close[-1] + CLOSE_DELAY <= now < kr_close[-1] + CLOSE_WINDOW and sent.get('close:KR') != today
        us_closed_recently = any(now - timedelta(hours=12) <= end <= now for _, end in stocks.sessions('US', now))
    except Exception as e:
        log_msg(f"[주식 알림] 장 운영 정보 확인 실패: {short_err(e)}", "DEBUG")
        open_ = {c: stocks._rough_open(now, c) for c in ('KR', 'US')}
    if not (morning_due or close_due or any(open_.values())):
        return out

    s = stocks.state()
    # ---- 자산 추이: 오늘 줄을 지금 값으로 (그날 마지막 값이 남음)
    try:
        stocks.record_history(s, now)
    except Exception as e:
        log_msg(f"[주식 알림] 자산 추이 저장 실패: {short_err(e)}", "WARN")
    # ---- 연결 오류: 잇달아 못 받으면 하루 한 번, 다시 받으면 한 번
    if s['errors']:
        st['err'] += 1
        if st['err'] >= ERROR_STREAK and sent.get('error') != today:
            fire('error', f"⚠️ 주식 시세를 못 받고 있어요\n{html.escape(s['errors'][0])}", kind='error')
            st['err_alerted'] = True
        _save(st, today)
        if not s['items']:
            return out
    elif st['err'] or st.get('err_alerted'):
        if st.get('err_alerted'):
            fire('recovered', '✅ 주식 시세를 다시 받아요', kind='error')
        st['err'], st['err_alerted'] = 0, False

    items = s['items']
    many = len({i['broker'] for i in items}) > 1
    # ---- 국내 종목 오늘 손익을 남겨 둠 (장 중·마감 때, 다음 날 아침 '어제 하루'에)
    if open_.get('KR') or close_due:
        snap = _kr_snapshot(items, today)
        if snap:
            st['kr_day'] = snap
    if morning_due:
        try:
            last, kr_today = last_sessions(now)
            yday = build_yesterday(items, st.get('kr_day'), now, last, kr_today, many)
        except Exception as e:
            log_msg(f"[주식 알림] 어제 하루 계산 실패: {short_err(e)}", "WARN")
            yday = []
        fire('morning', build_morning(s, now, us_closed_recently, yday), kind='morning')
    if close_due and any(i['country'] == 'KR' for i in items):
        fire('close:KR', build_close(s, now), kind='close')
    elif close_due:
        sent['close:KR'] = today

    live = [i for i in items if open_.get(i['country']) and i['price'] is not None]
    # ---- 급등락 (종목): 같은 종목은 증권사가 달라도 한 번만 (등락률은 평가금액이 가장 큰 보유분, 평가·수익은 합침).
    # 넘은 가장 높은 단계만 보내고 그 아래 단계도 보낸 것으로
    for g in _by_stock([i for i in live if i['day_rate'] is not None]):
        top = g[0]
        pct, sign = abs(top['day_rate'] * 100), ('up' if top['day_rate'] > 0 else 'down')
        passed = [lv for lv in cfg['move_levels'] if pct >= lv]
        if not passed:
            continue
        base = f"move:{top['country']}:{top['symbol']}:{sign}"
        # 예전(보유분마다) 기록으로 오늘 이미 보낸 것도 보낸 것으로
        done = lambda lv: sent.get(f'{base}:{lv}') == today or any(sent.get(f"move:{i['key']}:{sign}:{lv}") == today for i in g)
        if not done(passed[-1]):
            fire(f'{base}:{passed[-1]}', build_move(_merge(g), passed[-1], many), top['key'], 'move')
        for lv in passed:
            sent[f'{base}:{lv}'] = today
    # ---- 급등락 (전체): 열린 장이 있을 때만
    if live:
        t = s['totals']
        pct, sign = abs(t['day_rate'] * 100), ('up' if t['day_rate'] > 0 else 'down')
        passed = [lv for lv in cfg['total_levels'] if pct >= lv]
        if passed and sent.get(f'move:total:{sign}:{passed[-1]}') != today:
            fire(f'move:total:{sign}:{passed[-1]}', build_total_move(s, passed[-1]), kind='total')
            for lv in passed[:-1]:
                sent[f'move:total:{sign}:{lv}'] = today
    # ---- 평단 돌파: 처음 보는 종목은 위치만 기억
    for i in live:
        if not i['avg_price']:
            continue
        before = st['avg'].get(i['key'])
        side = 'above' if i['price'] >= i['avg_price'] * (1 + AVG_BAND) else 'below' if i['price'] <= i['avg_price'] * (1 - AVG_BAND) else before
        if side is None:
            side = 'above' if i['price'] >= i['avg_price'] else 'below'
        if before and side != before and sent.get(f"avg:{i['key']}:{side}") != today:
            fire(f"avg:{i['key']}:{side}", build_avg(i, side, many), i['key'], 'avg')
        st['avg'][i['key']] = side
    # ---- 급등락 (관심 종목): 보유 종목 급등락을 켜 두었으면 가진 종목은 그 알림 하나만
    if cfg['on'] and cfg['watch']:
        held = {(i['country'], i['symbol']) for i in items} if cfg['move'] else set()
        try:
            _watch_moves(cfg, open_, held, sent, today, fire)
        except Exception as e:
            log_msg(f"[주식 알림] 관심 종목 확인 실패: {short_err(e)}", "WARN")
    _save(st, today)
    return out


def build_watch_move(w, level):
    up = w['day_rate'] > 0
    return (f"⭐ <b>관심</b> {html.escape(w['name'])} 오늘 <b>{_pct(w['day_rate'])}</b> ({'+' if up else MINUS}{level}% 넘음)\n"
            f"현재가 {_price(w['price'], w['currency'])} · 전날 {_price(w['prev'], w['currency'])}")


def _watch_moves(cfg, open_, held, sent, today, fire):
    """모든 관리자의 관심 종목 중 장이 열린 것. 넘은 가장 높은 단계만 보내고 그 아래 단계도 보낸 것으로"""
    country = lambda w: 'US' if w['currency'] == 'USD' else 'KR'
    watch = [w for w in stocks.watch_all() if open_.get(country(w)) and (country(w), w['symbol']) not in held]
    if not watch:
        return
    now_prices = stocks.prices([w['symbol'] for w in watch])
    for w in watch:
        price, prev = now_prices.get(w['symbol']), stocks.prev_close(w['symbol'])
        if not price or not prev:
            continue
        rate = (price - prev) / prev
        pct, sign = abs(rate * 100), ('up' if rate > 0 else 'down')
        passed = [lv for lv in cfg['watch_levels'] if pct >= lv]
        if not passed:
            continue
        base = f"watch:{country(w)}:{w['symbol']}:{sign}"
        if sent.get(f'{base}:{passed[-1]}') != today:
            fire(f'{base}:{passed[-1]}', build_watch_move({**w, 'price': price, 'prev': prev, 'day_rate': rate}, passed[-1]),
                 'w-' + w['symbol'], 'watch')
        for lv in passed:
            sent[f'{base}:{lv}'] = today


# ==========================================
# 1분마다
# ==========================================
def _run():
    while True:
        try:
            for text in tick():
                log_msg(f"[주식 알림] 보냄: {text.splitlines()[0]}")
        except Exception as e:
            log_msg(f"[주식 알림] 확인 실패: {short_err(e)}", "WARN")
        time.sleep(CHECK_SECONDS)


def start():
    if not stocks.configured():
        log_msg("[주식 알림] 토스증권 키가 없어 알림을 끔")
        return
    threading.Thread(target=_run, daemon=True).start()
    log_msg(f"[주식 알림] 시작 ({CHECK_SECONDS}초마다)")
