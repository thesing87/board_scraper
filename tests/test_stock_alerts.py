"""주식 텔레그램 알림 (stock_alerts.tick): 시각·시세를 정해 두고 한 번씩 확인
- 아침 8시 수익 현황(하루 한 번, 지난밤 미국장) · 국내장 마감 10분 뒤 · 급등락(종목 ±5·10%, 전체 ±3·6%, 단계마다 하루 한 번)
- 평단 돌파(±0.3% 넘어야, 같은 쪽 하루 한 번, 처음엔 위치만) · 연결 오류 3번 잇달아면 한 번, 다시 받으면 한 번
- 장이 닫혀 있고 8시도 마감도 아니면 토스를 부르지 않음 · 키가 없으면 아무것도 안 함"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import tempfile, copy
from datetime import datetime, timedelta
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='', DDNS_URL='https://example.test')
import storage, stocks, stock_alerts

storage.init_db()
K = stocks.KST
at = lambda d, h, m=0: datetime(2026, 11, d, h, m, tzinfo=K)   # 2026-11-30 월, 12-01 화

def item(key, name, country, price, avg, qty, prev, source='toss', broker='토스증권'):
    fx = 1390 if country == 'US' else 1
    value, purchase, day = price * qty * fx, avg * qty * fx, (price - prev) * qty * fx
    return {'key': key, 'symbol': key.split('-', 1)[1], 'name': name, 'country': country, 'currency': 'USD' if country == 'US' else 'KRW',
            'source': source, 'broker': broker,
            'price': price, 'avg_price': avg, 'quantity': qty, 'value_krw': value, 'purchase_krw': purchase, 'pl_krw': value - purchase,
            'pl_rate': (value - purchase) / purchase, 'day_krw': day, 'day_rate': day / (value - day)}

def totals(items):
    v = sum(i['value_krw'] for i in items); p = sum(i['purchase_krw'] for i in items); d = sum(i['day_krw'] for i in items)
    return {'value': v, 'purchase': p, 'pl': v - p, 'pl_rate': (v - p) / p, 'day': d, 'day_rate': d / (v - d), 'count': len(items)}

PRICES = {'sk': (1191000, 1112000), 'sam': (184800, 179400), 'tsla': (400.0, 380.14), 'kk': (38900, 38440)}
fake = {'errors': [], 'calls': 0, 'open': {'KR': False, 'US': False}}

def state(user=None):
    fake['calls'] += 1
    items = [item('toss-000660', 'SK하이닉스', 'KR', *PRICES['sk'][:1], 2140750, 4, PRICES['sk'][1]),
             item('toss-005930', '삼성전자', 'KR', PRICES['sam'][0], 185000, 26, PRICES['sam'][1]),
             item('toss-TSLA', '테슬라', 'US', PRICES['tsla'][0], 379.77, 0.935, PRICES['tsla'][1]),
             item('m-1', '카카오', 'KR', PRICES['kk'][0], 48000, 20, PRICES['kk'][1], 'manual', '키움증권')]
    if fake['errors'] == 'all':
        return {'configured': True, 'errors': ['토스증권이 이 서버의 요청을 막았어요. 허용 IP에 NAS 공인 IP가 있는지 확인해 주세요.'], 'items': [], 'totals': totals(items[:1])}
    return {'configured': True, 'errors': list(fake['errors']), 'items': items, 'totals': totals(items), 'cash': {'KRW': 135494.0}, 'rate': 1390}

KR_HOLIDAYS = set()

def sessions(country, now):
    """토스 장 운영 정보처럼 전 영업일·오늘의 정규장. 국내 9:00~15:30, 미국은 한국 시각 그날 23:30 ~ 다음 날 6:00 (미국 날짜 = 한국 날짜 - 1)"""
    def open_day(d):
        return d.weekday() < 5 and not (country == 'KR' and d in KR_HOLIDAYS)
    def session(d):
        if country == 'KR':
            return (datetime(d.year, d.month, d.day, 9, tzinfo=K), datetime(d.year, d.month, d.day, 15, 30, tzinfo=K))
        start = datetime(d.year, d.month, d.day, 23, 30, tzinfo=K)
        return (start, start + timedelta(hours=6, minutes=30))
    today = now.date() - timedelta(days=1 if country == 'US' else 0)
    prev = today - timedelta(days=1)
    while not open_day(prev):
        prev -= timedelta(days=1)
    return [session(prev)] + ([session(today)] if open_day(today) else [])

stocks.configured = lambda: True
stocks.state = state
stocks.sessions = sessions
stocks.market_open = lambda now: dict(fake['open'])
sent = []
tick = lambda now: stock_alerts.tick(now, send=lambda text, key='': sent.append((text, key)))

# ---- 장이 닫혀 있고 8시 전이면 토스를 부르지 않음
assert tick(at(30, 7, 59)) == [] and fake['calls'] == 0

# ---- 아침 8시: 하루 한 번, 지난밤 미국장 결과(6시 마감), 종목별 수익률 (증권사가 여럿이라 직접 넣은 건 증권사도)
out = tick(at(30, 8, 0))
assert len(out) == 1 and out[0].startswith('☀️ 아침 수익 현황 · 11/30 (월) 08:00'), out
assert '총 평가 <b>' in out[0] and '총 수익 <b>−' in out[0] and '카카오(키움)' in out[0], out[0]
# 월요일: 어제(일)는 장이 없어 지난 금요일 것. 금요일 국내 손익은 남긴 게 없어(서버가 막 켜짐) 미국장만
assert '<b>📅 지난 금요일 11/27  +' in out[0] and '🇺🇸 금요일 밤 미국장 +' in out[0] and '🇰🇷' not in out[0], out[0]
assert '▲ 테슬라 +5.2%' in out[0] and '▼' not in out[0] and out[0].index('📅') < out[0].index('총 평가'), out[0]
listed = out[0].split('종목별 수익률')[1]
assert listed.index('SK하이닉스') < listed.index('테슬라')   # 평가금액순
assert tick(at(30, 8, 30)) == [] and tick(at(30, 9, 0)) == []   # 같은 날 다시 안 보냄 (장도 닫힘)

# ---- 국내장 중: SK하이닉스 +7.1% → 5% 알림, 전체 +3% 넘음 → 전체 알림, 평단은 처음이라 위치만
fake['open'] = {'KR': True, 'US': False}
out = tick(at(30, 9, 5))
assert len(out) == 2, out
assert out[0].startswith('🚀 SK하이닉스 오늘 <b>+7.1%</b> (+5% 넘음)') and '현재가 1,191,000원' in out[0], out[0]
assert out[1].startswith('🚀 내 주식 전체 오늘 <b>+') and '(+3% 넘음)' in out[1], out[1]
assert sent[-2][1] == 'toss-000660' and sent[-1][1] == ''        # 종목 알림은 그 종목 상세로 가는 단추
assert tick(at(30, 9, 6)) == []
# 테슬라는 +5.2%지만 미국장이 닫혀 있어 알림 없음
assert not any('테슬라' in t for t, _ in sent[1:])

# ---- +10.5%가 되면 10% 알림 한 번 (전체도 +6%를 넘어 전체 알림 한 번 더)
PRICES['sk'] = (1229000, 1112000)
out = tick(at(30, 10, 0))
assert len(out) == 2 and '+10.5%' in out[0] and '(+10% 넘음)' in out[0] and '(+6% 넘음)' in out[1], out
assert tick(at(30, 10, 1)) == []

# ---- 평단 돌파: 삼성전자 평단 185,000 — 위로(±0.3% 넘어야), 근처에선 그대로, 아래로, 다시 위로는 같은 날 안 보냄
PRICES['sam'] = (185300, 179400)       # +0.16%: 아직 아래로 봄
assert tick(at(30, 10, 2)) == []
PRICES['sam'] = (185600, 179400)       # +0.32%
out = tick(at(30, 10, 3))
assert len(out) == 1 and out[0].startswith('🎉 삼성전자 평단 회복') and '현재가 <b>185,600원</b> ≥ 평균 단가 185,000원' in out[0], out
PRICES['sam'] = (184900, 179400)       # 평단 바로 아래지만 폭 안: 그대로
assert tick(at(30, 10, 4)) == []
PRICES['sam'] = (184400, 179400)
out = tick(at(30, 10, 5))
assert len(out) == 1 and out[0].startswith('⚠️ 삼성전자 평단 아래로') and '&lt;' in out[0], out
PRICES['sam'] = (186000, 179400)
assert tick(at(30, 10, 6)) == []       # 오늘 이미 '회복'을 보냄

# ---- 국내장 마감: 15:30 끝 → 15:40에 한 번 (국내 종목만, 오른 것·내린 것)
fake['open'] = {'KR': False, 'US': False}
assert tick(at(30, 15, 35)) == []
PRICES['kk'] = (38000, 38440)
out = tick(at(30, 15, 40))
assert len(out) == 1 and out[0].startswith('📊 국내장 마감 · 11/30 (월)') and '국내 종목 오늘 <b>+' in out[0], out
assert '🔺 SK하이닉스 +10.5%' in out[0] and '🔻 카카오(키움) −1.1%' in out[0] and '테슬라' not in out[0], out[0]
assert tick(at(30, 15, 50)) == []
assert tick(at(30, 18, 0)) == []      # 마감 2시간이 지나면 다시 확인도 안 함

# ---- 자산 추이: 토스를 확인할 때마다 오늘 줄을 지금 값으로 (그날 마지막 값)
rows = stocks.history()
assert [r['day'] for r in rows] == ['2026-11-30'], rows
last = state()
assert rows[0]['value'] == round(last['totals']['value']) and rows[0]['pl'] == round(last['totals']['pl']) and rows[0]['cash'] == 135494, rows
assert rows[0]['day_pl'] == round(last['totals']['day'])
import json as _json
with storage._db() as conn:
    saved_items = _json.loads(conn.execute("SELECT items_json FROM stock_history WHERE day = '2026-11-30'").fetchone()[0])
assert [x['key'] for x in saved_items] == ['toss-000660', 'toss-005930', 'toss-TSLA', 'm-1'] and saved_items[3]['name'] == '카카오'

# ---- 연결 오류: 3번 잇달아면 한 번, 다시 받으면 '다시 받아요'
fake['open'] = {'KR': True, 'US': False}
fake['errors'] = 'all'
assert tick(at(30, 11, 0)) == [] and tick(at(30, 11, 1)) == []
out = tick(at(30, 11, 2))
assert len(out) == 1 and out[0].startswith('⚠️ 주식 시세를 못 받고 있어요') and '허용 IP' in out[0], out
assert tick(at(30, 11, 3)) == []
fake['errors'] = []
out = tick(at(30, 11, 4))
assert out[0] == '✅ 주식 시세를 다시 받아요', out
# 오류인 동안은 자산 추이를 덮어쓰지 않음 (0원으로 남지 않게)
assert stocks.history()[0]['value'] == round(state()['totals']['value'])
assert '✅' not in ''.join(tick(at(30, 11, 5)))

# ---- 다음 날: 아침 알림 다시, 급등락도 그날 처음이면 다시 (재시작해도 DB에 남은 기록으로)
fake['open'] = {'KR': False, 'US': False}
assert tick(at(30, 23, 0)) == []
out = stock_alerts.tick(datetime(2026, 12, 1, 8, 0, tzinfo=K), send=lambda t, k='': None)
assert len(out) == 1 and out[0].startswith('☀️ 아침 수익 현황 · 12/1 (화)'), out
assert [r['day'] for r in stocks.history()] == ['2026-11-30', '2026-12-01']   # 다음 날은 새 줄
saved = stock_alerts._load()
assert saved['sent']['morning'] == '2026-12-01' and saved['avg']['toss-005930'] == 'above'
# 어제 하루: 어제 국내장(장 중에 마지막으로 남긴 값) + 지난밤 미국장, 오른 것·내린 것
y = out[0]
assert saved['kr_day']['day'] == '2026-11-30' and [x['symbol'] for x in saved['kr_day']['items']] == ['000660', '005930', '1'], saved['kr_day']
kr = saved['kr_day']['items']
kr_day = sum(x['day_krw'] for x in kr)
assert f"🇰🇷 국내장 +{round(kr_day):,}원" in y and '🇺🇸 지난밤 미국장 +' in y, y
assert y.startswith('☀️ 아침 수익 현황 · 12/1 (화) 08:00\n\n<b>📅 어제 11/30 (월)  +'), y
assert '▲ SK하이닉스 +10.5% · 테슬라 +5.2% · 삼성전자 +3.7%' in y and '▼ 카카오(키움) −1.1%' in y, y
assert y.count('미국장') == 1   # 예전 '지난밤 미국장' 줄은 묶음 안으로

# 토요일: 어제(금) 국내장 마감 + 금요일 밤 미국장 / 일요일: 토요일에 보냈으니 묶음 없음
assert any(t.startswith('📊 국내장 마감 · 12/4 (금)') for t in tick(datetime(2026, 12, 4, 15, 40, tzinfo=K)))
out = tick(datetime(2026, 12, 5, 8, 0, tzinfo=K))
assert '<b>📅 어제 12/4 (금)  +' in out[0] and '🇰🇷 국내장 +' in out[0] and '🇺🇸 지난밤 미국장 +' in out[0], out[0]
out = tick(datetime(2026, 12, 6, 8, 0, tzinfo=K))
assert '📅' not in out[0] and '미국장' not in out[0], out[0]
# 국내 휴장일(12/7 월) 다음 날: 국내는 휴장, 미국장만
KR_HOLIDAYS.add(datetime(2026, 12, 7).date())
out = tick(datetime(2026, 12, 8, 8, 0, tzinfo=K))
assert '<b>📅 어제 12/7 (월)  +' in out[0] and '🇰🇷 국내장 휴장' in out[0] and '🇺🇸 지난밤 미국장 +' in out[0], out[0]
assert '▲ 테슬라 +5.2%' in out[0] and 'SK하이닉스 +' not in out[0].split('총 평가')[0], out[0]
KR_HOLIDAYS.clear()

# ---- 같은 종목을 두 계좌에 가졌으면(토스 + 직접 입력) 급등락은 한 번만: 등락률은 큰 보유분, 평가·수익은 합침, 증권사 표시 없음
dup = [item('toss-005930', '삼성전자', 'KR', 190000, 272000, 26, 180000),
       item('m-7', '삼성전자', 'KR', 190000, 150000, 100, 180500, 'manual', 'KB증권'),
       item('toss-TSLA', '테슬라', 'US', 400.0, 379.77, 0.935, 399.0)]
dup[1]['symbol'] = '005930'
stocks.state = lambda user=None: {'configured': True, 'errors': [], 'items': dup, 'totals': totals(dup), 'cash': {'KRW': 0}, 'rate': 1390}
fake['open'] = {'KR': True, 'US': False}
sent.clear()
out = tick(datetime(2026, 12, 2, 10, 0, tzinfo=K))
moves = [t for t in out if t.startswith('🚀 삼성전자')]
assert len(moves) == 1, out
value = (190000 * 26) + (190000 * 100)
pl = value - (272000 * 26 + 150000 * 100)
assert f'오늘 <b>+{dup[1]["day_rate"] * 100:.1f}%</b>' in moves[0], moves[0]        # 큰 보유분(KB 100주)의 등락률
assert f'평가 {value:,}원' in moves[0] and f'총 수익 +{pl:,}원' in moves[0] and '(KB)' not in moves[0], moves[0]
assert [k for t, k in sent if t.startswith('🚀 삼성전자')] == ['m-7']             # '주식 보기'는 큰 보유분 상세로
assert not any(t.startswith('🚀 삼성전자') for t in tick(datetime(2026, 12, 2, 10, 1, tzinfo=K)))   # 같은 날 다시 안 보냄
# 배포 전(보유분마다 기록하던 때)에 오늘 이미 보낸 것은 다시 안 보냄
st_saved = stock_alerts._load()
st_saved['sent'] = {k: v for k, v in st_saved['sent'].items() if not k.startswith('move:KR:005930')}
st_saved['sent']['move:toss-005930:up:5'] = '2026-12-02'
stock_alerts._save(st_saved, '2026-12-02')
assert not any(t.startswith('🚀 삼성전자') for t in tick(datetime(2026, 12, 2, 10, 3, tzinfo=K)))

# ---- 관심 종목 급등락: 장이 열린 것만, 단계마다 하루 한 번(넘은 가장 높은 단계만), 가진 종목은 보유 알림 하나만
WATCH = [{'symbol': 'NVDA', 'name': '엔비디아', 'currency': 'USD', 'market': 'NASDAQ'},
         {'symbol': '035420', 'name': 'NAVER', 'currency': 'KRW', 'market': 'KOSPI'},
         {'symbol': '005930', 'name': '삼성전자', 'currency': 'KRW', 'market': 'KOSPI'}]   # 삼성전자는 가진 종목
WPRICE = {'NVDA': (150.0, 136.0), '035420': (233000.0, 211000.0), '005930': (200000.0, 180000.0)}
stocks._watch_rows = lambda uid: list(WATCH)
stocks.prices = lambda syms: {s: WPRICE[s][0] for s in syms}
stocks.prev_close = lambda s: WPRICE[s][1]
fake['open'] = {'KR': True, 'US': False}
sent.clear()
out = tick(datetime(2026, 12, 3, 10, 0, tzinfo=K))
w = [t for t in out if t.startswith('⭐')]
assert len(w) == 1 and w[0].startswith('⭐ <b>관심</b> NAVER 오늘 <b>+10.4%</b> (+10% 넘음)'), out   # 미국장은 닫힘, 삼성전자는 보유 알림만
assert '현재가 233,000원 · 전날 211,000원' in w[0] and [k for t, k in sent if t.startswith('⭐')] == ['w-035420'], w
assert not any(t.startswith('⭐') for t in tick(datetime(2026, 12, 3, 10, 1, tzinfo=K)))   # 같은 날 다시 안 보냄 (5%도 보낸 것으로)
fake['open'] = {'KR': False, 'US': True}
out = tick(datetime(2026, 12, 3, 23, 40, tzinfo=K))
assert [t.split('(')[0] for t in out if t.startswith('⭐')] == ['⭐ <b>관심</b> 엔비디아 오늘 <b>+10.3%</b> '], out
assert '현재가 $150.00 · 전날 $136.00' in [t for t in out if t.startswith('⭐')][0]

# ---- 알림 설정: 끈 알림은 안 옴, 기준·아침 시각을 바꾸면 그대로, 밤에는 조용히(소리 없이), 전체를 끄면 아무것도 (자산 추이는 그대로 남김)
silent = []
tick_s = lambda now: stock_alerts.tick(now, send=lambda text, key='', silent=False: (sent.append((text, key)), silent and silent_log.append(text)))
silent_log = silent
# 보유 종목 급등락을 끄면 가진 종목도 관심 종목 알림으로
stock_alerts.save_settings({'alerts': {'move': False, 'watch_levels': [3, 5]}})
fake['open'] = {'KR': True, 'US': False}
out = tick_s(datetime(2026, 12, 4, 10, 0, tzinfo=K))
assert not any(t.startswith(('🚀', '📉')) and '내 주식 전체' not in t for t in out), out
assert any(t.startswith('⭐ <b>관심</b> 삼성전자 오늘 <b>+11.1%</b> (+5% 넘음)') for t in out), out   # 기준 3·5 → 5% 단계
assert any(t.startswith('⭐ <b>관심</b> NAVER') for t in out)
# 아침 시각 9시: 8시엔 안 오고 9시에
stock_alerts.save_settings({'alerts': {'morning_hour': 9}})
fake['open'] = {'KR': False, 'US': False}
assert not any(t.startswith('☀️') for t in tick_s(datetime(2026, 12, 5, 8, 0, tzinfo=K)))
assert any(t.startswith('☀️') for t in tick_s(datetime(2026, 12, 5, 9, 0, tzinfo=K)))
# 밤에는 조용히 (23~7시): 급등락은 소리 없이, 아침 현황은 그대로
stock_alerts.save_settings({'alerts': {'quiet': True, 'move': True}})
fake['open'] = {'KR': False, 'US': True}
silent.clear()
out = tick_s(datetime(2026, 12, 5, 23, 45, tzinfo=K))
assert out and silent == out, (out, silent)
assert stock_alerts.quiet_now({'quiet': True, 'quiet_from': 23, 'quiet_to': 7}, datetime(2026, 12, 5, 6, 59, tzinfo=K))
assert not stock_alerts.quiet_now({'quiet': True, 'quiet_from': 23, 'quiet_to': 7}, datetime(2026, 12, 5, 7, 0, tzinfo=K))
assert stock_alerts.quiet_now({'quiet': True, 'quiet_from': 1, 'quiet_to': 5}, datetime(2026, 12, 5, 3, 0, tzinfo=K))
# 전체를 끄면 아무것도 안 보내지만 토스 확인·자산 추이는 그대로
stock_alerts.save_settings({'alerts': {'on': False}})
fake['open'] = {'KR': True, 'US': True}
assert tick_s(datetime(2026, 12, 6, 10, 0, tzinfo=K)) == []
with storage._db() as conn:
    assert conn.execute("SELECT 1 FROM stock_history WHERE day = '2026-12-06'").fetchone()   # 자산 추이는 남김
stock_alerts.save_settings({'alerts': dict(stock_alerts.DEFAULTS)})

# ---- 키가 없으면 아무것도 안 함
stocks.configured = lambda: False
assert stock_alerts.tick(datetime(2026, 12, 1, 8, 10, tzinfo=K), send=lambda t, k='': None) == []
assert stock_alerts._url('m-1') == 'https://example.test/stocks/#m-1'
print('STOCK ALERTS OK')
