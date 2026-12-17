"""메모 API (memo.py, /api/ledger/memo): 가계부 로그인이 있어야 하고, 받는 사람을 고른 메모는 그 사람과 쓴 사람만 봄.
체크·고정·끝냄은 누구나, 고치기·지우기·사진은 쓴 사람(과 관리자). 알림 시각·반복·다시 알림·새 메모·다 끝냄 알림과
휴대폰 방식(앱 1.37 데이터 알림 / 예전 앱 시스템 알림), 지난 메모 정리"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import tempfile, threading, socket, json, urllib.request, urllib.error, urllib.parse
from datetime import date, datetime, timedelta
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', ADMIN_PASSWORD='Secr3t!', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, ledger, memo, duty_push, photo_store

storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{port}'


def call(path, body=None, cookie=''):
    r = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None,
                               method='POST' if body is not None else 'GET',
                               headers={'Content-Type': 'application/json', 'Cookie': cookie})
    try:
        with urllib.request.urlopen(r) as res:
            return res.status, json.loads(res.read())
    except urllib.error.HTTPError as e:
        data = e.read()
        return e.code, (json.loads(data) if data else {})


def login(name, password):
    r = urllib.request.Request(BASE + '/api/ledger/session', data=json.dumps({'action': 'login', 'name': name, 'password': password}).encode(),
                               method='POST', headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(r) as res:
        return (res.headers.get('Set-Cookie') or '').split(';')[0]


def ids(st):
    return [m['id'] for m in st['memos']]


def later(**kw):
    return (datetime.now() + timedelta(**kw)).strftime('%Y-%m-%d %H:%M')


# ---- 로그인 없으면 거절, 페이지는 열림
assert call('/api/ledger/memo')[0] == 401 and call('/api/ledger/memo', {'action': 'add'})[0] == 401
with urllib.request.urlopen(BASE + '/memo/') as res:
    assert res.status == 200 and '메모' in res.read().decode()

from common import owner_login
owner_login()   # 원래 관리자 비밀번호를 정함 (관리자 암호는 없어요)
admin = login('임기범', 'Secr3t!')
for n in ('예예', '손님'):
    ledger.signup(n, 'pw1234')
    ledger.approve(next(p['id'] for p in ledger.people()['pending'] if p['name'] == n))
yeye, guest = login('예예', 'pw1234'), login('손님', 'pw1234')
U = {m['name']: m['id'] for m in call('/api/ledger/memo', cookie=admin)[1]['members']}
assert set(U) == {'임기범', '예예', '손님'}, U

# ---- 모두에게 쓴 글 메모: 모두 봄, 바로 알림은 없음
code, r = call('/api/ledger/memo', {'action': 'add', 'body': '와이파이 비번 1234', 'pinned': True}, admin)
assert code == 200, r
wifi = r['id']
for c in (admin, yeye, guest):
    assert wifi in ids(call('/api/ledger/memo', cookie=c)[1])
assert memo.due() == []

# ---- 받는 사람을 고른 체크리스트: 그 사람과 쓴 사람만, 받는 사람에게 바로 '새 메모'
code, r = call('/api/ledger/memo', {'action': 'add', 'kind': 'check', 'title': '퇴근길 장보기', 'items': ['우유', {'text': '계란'}, '  '],
                                    'to': [U['예예']], 'remind_at': later(hours=2)}, admin)
assert code == 200, r
shop = r['id']
st = call('/api/ledger/memo', cookie=yeye)[1]
m = next(x for x in st['memos'] if x['id'] == shop)
assert m['private'] and m['to'] == [U['예예']] and [i['text'] for i in m['items']] == ['우유', '계란'] and not m['read'] and not m['can_edit'], m
assert shop not in ids(call('/api/ledger/memo', cookie=guest)[1])
assert call('/api/ledger/memo', {'action': 'check', 'id': shop, 'item_id': m['items'][0]['id']}, guest)[0] == 400   # 못 보면 못 건드림
out = memo.due()
assert len(out) == 1 and out[0]['kind'] == 'new' and out[0]['user_ids'] == [U['예예']] and '임기범님이 메모를 남겼어요' in out[0]['title'], out
assert '☐ 우유 · ☐ 계란' in out[0]['body'] and '🕒' in out[0]['body'], out
assert memo.due() == []     # 보낸 것은 비움

# ---- 홈 카드: 예예에게 안 읽은 것 1, 맨 위
h = call('/api/ledger/home', cookie=yeye)[1]['memo']
assert h['unread'] == 2 and h['memos'][0]['id'] == shop and h['memos'][0]['items'] == 2, h   # 와이파이도 안 읽음
call('/api/ledger/memo', {'action': 'read', 'id': wifi}, yeye)
assert call('/api/ledger/home', cookie=yeye)[1]['memo']['unread'] == 1

# ---- 고치기·지우기는 쓴 사람(과 관리자)만, 체크는 누구나
assert call('/api/ledger/memo', {'action': 'edit', 'id': wifi, 'body': 'x'}, yeye)[0] == 400
assert call('/api/ledger/memo', {'action': 'delete', 'id': wifi}, guest)[0] == 400
assert call('/api/ledger/memo', {'action': 'pin', 'id': wifi, 'pinned': False}, guest)[0] == 200
code, r = call('/api/ledger/memo', {'action': 'check', 'id': shop, 'item_id': m['items'][0]['id']}, yeye)
assert code == 200 and r['done'] is False, r
code, r = call('/api/ledger/memo', {'action': 'check', 'id': shop, 'item_id': m['items'][1]['id']}, yeye)
assert code == 200 and r['done'] is True, r
st = call('/api/ledger/memo', cookie=admin)[1]
assert shop not in ids(st) and st['past_count'] == 1
past = call('/api/ledger/memo?view=past', cookie=admin)[1]
pm = next(x for x in past['memos'] if x['id'] == shop)
assert all(i['checked_by'] == U['예예'] for i in pm['items']) and str(U['예예']) in pm['reads'], pm
out = memo.due()
assert len(out) == 1 and out[0]['kind'] == 'done' and out[0]['user_ids'] == [U['임기범']] and '예예님이 다 끝냈어요' in out[0]['body'], out
# 하나 풀면 다시 지금 메모로
call('/api/ledger/memo', {'action': 'check', 'id': shop, 'item_id': m['items'][1]['id'], 'checked': False}, yeye)
assert shop in ids(call('/api/ledger/memo', cookie=admin)[1])

# ---- 고칠 때 항목 id를 넘기면 체크가 남고, 없는 항목은 지움
items = next(x for x in call('/api/ledger/memo', cookie=admin)[1]['memos'] if x['id'] == shop)['items']
code, r = call('/api/ledger/memo', {'action': 'edit', 'id': shop, 'kind': 'check', 'title': '장보기', 'to': [U['예예'], U['손님']],
                                    'items': [{'id': items[0]['id'], 'text': '우유 2개'}, {'text': '대파'}], 'remind_at': later(hours=2)}, admin)
assert code == 200, r
e = next(x for x in call('/api/ledger/memo', cookie=guest)[1]['memos'] if x['id'] == shop)
assert [(i['text'], i['checked_by']) for i in e['items']] == [('우유 2개', U['예예']), ('대파', None)], e
out = memo.due()
assert len(out) == 1 and out[0]['user_ids'] == [U['손님']], out     # 새로 받는 사람만

# ---- 잘못된 값
for bad in ({'body': ''}, {'body': 'x' * 2001}, {'kind': 'check', 'items': []}, {'body': 'a', 'to': [999]},
            {'body': 'a', 'remind_at': '2026-13-01 10:00'}, {'body': 'a', 'remind_at': later(hours=-1)},
            {'body': 'a', 'repeat': 'day'}, {'body': 'a', 'remind_at': later(hours=1), 'repeat': 'year'}):
    code, r = call('/api/ledger/memo', {'action': 'add', **bad}, admin)
    assert code == 400, (bad, r)

# ---- 알림 시각: 한 번짜리 글 메모는 울리면 지난 메모로, 체크리스트는 남음, 반복은 다음 시각으로
code, r = call('/api/ledger/memo', {'action': 'add', 'body': '병원 예약\n보험증', 'remind_at': later(minutes=5)}, admin)
once = r['id']
code, r = call('/api/ledger/memo', {'action': 'add', 'title': '분리수거', 'body': '비닐·캔', 'remind_at': later(minutes=5), 'repeat': 'week', 'to': [U['예예']]}, yeye)
weekly = r['id']
memo.due()     # 새 메모 알림 비움
assert memo.due(datetime.now()) == []
soon = datetime.now() + timedelta(minutes=6)
out = memo.due(soon)
by = {o['memo_id']: o for o in out}
assert set(by) == {once, weekly, shop} - {shop} or set(by) == {once, weekly}, by
assert by[once]['title'] == '🔔 병원 예약' and sorted(by[once]['user_ids']) == sorted(U.values()) and '임기범님 메모' in by[once]['body'], by[once]
assert by[weekly]['user_ids'] == [U['예예']] and by[weekly]['title'] == '🔔 분리수거' and '비닐·캔' in by[weekly]['body'], by[weekly]
assert memo.due(soon) == []      # 한 번만
st = call('/api/ledger/memo', cookie=yeye)[1]
assert once not in ids(st) and weekly in ids(st)
w = next(x for x in st['memos'] if x['id'] == weekly)
assert w['remind_at'] == (datetime.strptime(later(minutes=5), '%Y-%m-%d %H:%M') + timedelta(days=7)).strftime('%Y-%m-%d %H:%M'), w
assert memo._next_time('2026-01-31 08:00', 'month') == '2026-02-28 08:00' and memo._next_time('2026-12-15 08:00', 'month') == '2027-01-15 08:00'

# ---- 알림(먼저 알리기): 시간보다 몇 분 먼저 여러 번, 이미 지난 알릴 때(하루 전)는 안 보냄, 알림 없음은 조용히 지난 메모로
code, r = call('/api/ledger/memo', {'action': 'add', 'body': '치과', 'remind_at': later(hours=3), 'alerts': [0, 60, 1440, 60]}, admin)
assert code == 200, r
early = r['id']
code, r = call('/api/ledger/memo', {'action': 'add', 'body': '조용히', 'remind_at': later(hours=3), 'alerts': []}, admin)
quiet = r['id']
st = call('/api/ledger/memo', cookie=admin)[1]
assert next(x for x in st['memos'] if x['id'] == early)['alerts'] == [0, 60, 1440] and next(x for x in st['memos'] if x['id'] == quiet)['alerts'] == []
memo.due()
assert memo.due(datetime.now() + timedelta(minutes=30)) == []          # 하루 전은 이미 지남
out = [o for o in memo.due(datetime.now() + timedelta(hours=2, minutes=1)) if o['memo_id'] != shop]   # 장보기도 이때
assert [o['memo_id'] for o in out] == [early] and out[0]['body'].startswith('1시간 뒤 · 🕒'), out
assert memo.due(datetime.now() + timedelta(hours=2, minutes=2)) == []
out = memo.due(datetime.now() + timedelta(hours=3, minutes=1))
assert [o['memo_id'] for o in out] == [early] and '뒤 ·' not in out[0]['body'], out
assert {early, quiet} & set(ids(call('/api/ledger/memo', cookie=admin)[1])) == set()   # 둘 다 지난 메모로
for bad in ({'alerts': [-1]}, {'alerts': [99999]}, {'alerts': 'x'}, {'alerts': [1, 2, 3, 4, 5, 6]}):
    assert call('/api/ledger/memo', {'action': 'add', 'body': 'a', 'remind_at': later(hours=1), **bad}, admin)[0] == 400, bad
assert memo._before_label(90) == '1시간 30분' and memo._before_label(1440) == '1일'

# ---- 다시 알림: 누른 사람에게만
code, r = call('/api/ledger/memo', {'action': 'snooze', 'id': weekly, 'minutes': 60}, yeye)
assert code == 200 and r['at'], r
assert call('/api/ledger/memo', {'action': 'snooze', 'id': weekly, 'minutes': 0}, yeye)[0] == 400
assert call('/api/ledger/memo', {'action': 'snooze', 'id': weekly, 'at': 'morning'}, guest)[0] == 400   # 못 보는 메모
st = call('/api/ledger/memo', cookie=yeye)[1]
assert next(x for x in st['memos'] if x['id'] == weekly)['snooze'] == r['at']
out = memo.due(datetime.now() + timedelta(minutes=61))
assert [(o['memo_id'], o['user_ids']) for o in out] == [(weekly, [U['예예']])], out
code, r = call('/api/ledger/memo', {'action': 'snooze', 'id': weekly, 'at': 'morning'}, yeye)
assert code == 200 and r['at'].endswith(' 08:00') and r['at'] > memo._now_min(), r

# ---- 끝냄·다시 꺼내기 (누구나)
assert call('/api/ledger/memo', {'action': 'done', 'id': wifi}, guest)[0] == 200
assert wifi not in ids(call('/api/ledger/memo', cookie=admin)[1])
assert call('/api/ledger/memo', {'action': 'undone', 'id': wifi}, guest)[0] == 200
assert wifi in ids(call('/api/ledger/memo', cookie=admin)[1])

# ---- 휴대폰 방식: 앱 1.37(memo 켬)은 데이터 알림, 예전 앱은 근무표 채널의 시스템 알림, 끈 기기는 없음
tok = lambda c: c.split('=', 1)[1]
assert duty_push.register(tok(yeye), 'tok-new', True, False, True)
assert duty_push.register(tok(admin), 'tok-old', True, False)            # 예전 앱 (memo 없음)
assert duty_push.register(tok(guest), 'tok-off', True, False, False)
msgs = memo.messages([{'memo_id': 5, 'user_ids': [U['예예'], U['임기범'], U['손님']], 'title': 't', 'body': 'b', 'kind': 'alarm'}])
assert len(msgs) == 2, msgs
new = next(m for m in msgs if m.get('data_only'))
old = next(m for m in msgs if not m.get('data_only'))
assert new['tokens'] == ['tok-new'] and old['tokens'] == ['tok-old'] and old['channel'] == 'duty_change', msgs
p = duty_push._payload('tok-new', new)['message']
assert 'notification' not in p and p['data'] == {'kind': 'memo', 'memo_id': '5', 'type': 'alarm', 'title': 't', 'body': 'b'}, p
p = duty_push._payload('tok-old', old)['message']
assert p['notification']['title'] == 't' and p['android']['notification']['channel_id'] == 'duty_change' and p['data']['kind'] == 'memo', p
# 앱 설정 저장: push-token에 memo가 있으면 그대로
assert call('/api/ledger/duty', {'action': 'push-token', 'token': 'tok-old', 'duty': True, 'ledger': False, 'memo': True}, admin)[0] == 200
assert [m['tokens'] for m in memo.messages([{'memo_id': 5, 'user_ids': [U['임기범']], 'title': 't', 'body': 'b', 'kind': 'alarm'}])
        if m.get('data_only')] == [['tok-old']]

# ---- 알림바 고정 (모두에게, 앱 1.48): 볼 수 있는 사람 누구나 켜고 끔, 볼 수 있는 사람 모두에게 소리 없는 'bar' 알림 (1.48 기기만)
memo.due()
assert duty_push.register(tok(yeye), 'tok-new', True, False, True, True)      # 1.48 (bar)
assert duty_push.register(tok(guest), 'tok-off', True, False, False, True)    # 메모 알림을 꺼도 알림바는 맞춤
code, r = call('/api/ledger/memo', {'action': 'add', 'body': '예예에게만', 'to': [U['예예']]}, admin)
secret = r['id']
assert call('/api/ledger/memo', {'action': 'bar', 'id': secret}, guest)[0] == 400                 # 못 보면 못 켬
assert call('/api/ledger/memo', {'action': 'bar', 'id': secret, 'on': True}, yeye)[0] == 200
m = next(x for x in call('/api/ledger/memo', cookie=admin)[1]['memos'] if x['id'] == secret)
assert m['bar'] is True and m['bar_by'] == U['예예'], m
out = memo.due()
bars = [x for x in out if x['kind'] == 'bar']
assert len(bars) == 1 and set(bars[0]['user_ids']) == {U['예예'], U['임기범']}, out           # 받는 사람과 쓴 사람만
msgs = memo.messages(out)
bm = [x for x in msgs if x['data'].get('type') == 'bar']
assert len(bm) == 1 and bm[0]['tokens'] == ['tok-new'] and bm[0]['data_only'], msgs            # 예전 앱(tok-old)엔 안 보냄
assert duty_push._payload('tok-new', bm[0])['message']['data']['type'] == 'bar'
call('/api/ledger/memo', {'action': 'bar', 'id': secret, 'on': True}, admin)                   # 이미 켜졌으면 다시 안 보냄
assert memo.due() == []
# 모두에게 쓴 메모: 모두에게 (1.48 기기 둘), 여러 메모가 바뀌어도 기기마다 한 번
code, r = call('/api/ledger/memo', {'action': 'add', 'kind': 'check', 'title': '청소', 'items': ['방', '욕실']}, admin)
clean = r['id']
assert call('/api/ledger/memo', {'action': 'bar', 'id': clean, 'on': True}, guest)[0] == 200
assert call('/api/ledger/memo', {'action': 'edit', 'id': secret, 'body': '예예에게만 (고침)', 'to': [U['예예']]}, admin)[0] == 200
bm = [x for x in memo.messages(memo.due()) if x['data'].get('type') == 'bar']
assert len(bm) == 1 and sorted(bm[0]['tokens']) == ['tok-new', 'tok-off'], bm
# 체크하면 알림바도 새로, 다 끝내면 고정이 풀림
items = next(x for x in call('/api/ledger/memo', cookie=guest)[1]['memos'] if x['id'] == clean)['items']
call('/api/ledger/memo', {'action': 'check', 'id': clean, 'item_id': items[0]['id']}, guest)
assert [x['kind'] for x in memo.due()] == ['bar']
call('/api/ledger/memo', {'action': 'check', 'id': clean, 'item_id': items[1]['id']}, guest)
assert 'bar' in [x['kind'] for x in memo.due()]
with storage._db() as conn:
    assert conn.execute("SELECT bar, bar_by FROM memos WHERE id = ?", (clean,)).fetchone()[:] == (0, None)
assert call('/api/ledger/memo', {'action': 'bar', 'id': clean, 'on': True}, guest)[0] == 400       # 지난 메모는 못 켬
# 받는 사람에서 빠진 사람에게도 알림 (그 휴대폰 알림바에서 내려가게)
call('/api/ledger/memo', {'action': 'edit', 'id': secret, 'body': '이제 손님에게', 'to': [U['손님']]}, admin)
assert set(next(x for x in memo.due() if x['kind'] == 'bar')['user_ids']) == {U['예예'], U['임기범'], U['손님']}
# 끄기 → 내려가게 알림, 지우면 알림
assert call('/api/ledger/memo', {'action': 'bar', 'id': secret, 'on': False}, guest)[0] == 200
assert next(x for x in call('/api/ledger/memo', cookie=admin)[1]['memos'] if x['id'] == secret)['bar'] is False
assert [x['kind'] for x in memo.due()] == ['bar']
call('/api/ledger/memo', {'action': 'bar', 'id': secret, 'on': True}, admin); memo.due()
assert call('/api/ledger/memo', {'action': 'delete', 'id': secret}, admin)[0] == 200
assert [x['kind'] for x in memo.due()] == ['bar']
# 예전 앱이 이 휴대폰에만 고정했던 것 올리기: 볼 수 있고 지금인 것만
code, r = call('/api/ledger/memo', {'action': 'add', 'body': '관리자만', 'to': [U['임기범']]}, admin)
only_admin = r['id']
code, r = call('/api/ledger/memo', {'action': 'bar-many', 'ids': [wifi, only_admin, clean, 99999, 'x']}, yeye)
assert code == 200 and r['ids'] == [wifi], r
assert call('/api/ledger/memo', {'action': 'bar-many', 'ids': 'x'}, yeye)[0] == 400
call('/api/ledger/memo', {'action': 'bar', 'id': wifi, 'on': False}, yeye)
call('/api/ledger/memo', {'action': 'delete', 'id': only_admin}, admin)
memo.due()
# ---- 나에게만 고정 (scope me, 앱 1.49): 나에게만 보이고, 알림도 나에게만
assert duty_push.register(tok(admin), 'tok-adm', True, False, True, True)
code, r = call('/api/ledger/memo', {'action': 'add', 'body': '모두 보는 메모'}, admin)
solo = r['id']
memo.due()
assert call('/api/ledger/memo', {'action': 'bar', 'id': solo, 'on': True, 'scope': 'me'}, yeye)[0] == 200
mm = lambda c: next(x for x in call('/api/ledger/memo', cookie=c)[1]['memos'] if x['id'] == solo)
m = mm(yeye)
assert m['bar'] and m['bar_mine'] and not m['bar_all'], m
assert not mm(admin)['bar'] and not mm(guest)['bar']
out = memo.due()
assert [(x['kind'], x['user_ids']) for x in out] == [('bar', [U['예예']])], out
assert [x['tokens'] for x in memo.messages(out)] == [['tok-new']]
call('/api/ledger/memo', {'action': 'bar', 'id': solo, 'on': True, 'scope': 'me'}, yeye)      # 이미 → 알림 없음
assert memo.due() == []
# 고치면 나에게만 고정한 사람에게만 새로
call('/api/ledger/memo', {'action': 'edit', 'id': solo, 'body': '모두 보는 메모 (고침)'}, admin)
assert [(x['kind'], x['user_ids']) for x in memo.due()] == [('bar', [U['예예']])]
# 다른 사람이 모두에게 고정해도 나에게만은 남고, 모두에게서 내리면 내 것은 그대로 (그 사람 것만 풀림)
call('/api/ledger/memo', {'action': 'bar', 'id': solo, 'on': True, 'scope': 'all'}, guest)
assert mm(admin)['bar_all'] and mm(yeye)['bar_mine'] and set(memo.due()[0]['user_ids']) == set(U.values())
call('/api/ledger/memo', {'action': 'bar', 'id': solo, 'on': False, 'scope': 'all'}, guest)
assert not mm(admin)['bar'] and mm(yeye)['bar'] and mm(yeye)['bar_mine']
memo.due()
# 1.48 앱의 알림 단추(scope 없음): 모두에게 고정이 아니면 내 것만 내림
assert call('/api/ledger/memo', {'action': 'bar', 'id': solo, 'on': False}, yeye)[0] == 200
assert not mm(yeye)['bar'] and [(x['kind'], x['user_ids']) for x in memo.due()] == [('bar', [U['예예']])]
# 나에게만 고정 뒤 받는 사람에서 빠지면 풀림, 끝내면 풀림
call('/api/ledger/memo', {'action': 'bar', 'id': solo, 'on': True, 'scope': 'me'}, guest)
call('/api/ledger/memo', {'action': 'edit', 'id': solo, 'body': '이제 관리자만', 'to': [U['임기범']]}, admin)
assert U['손님'] in memo.due()[0]['user_ids']
with storage._db() as conn:
    assert not conn.execute("SELECT 1 FROM memo_bar_users WHERE memo_id = ?", (solo,)).fetchone()
call('/api/ledger/memo', {'action': 'bar', 'id': solo, 'on': True, 'scope': 'me'}, admin)
memo.due()
call('/api/ledger/memo', {'action': 'done', 'id': solo}, admin)
assert [(x['kind'], x['user_ids']) for x in memo.due()] == [('bar', [U['임기범']])]
with storage._db() as conn:
    assert not conn.execute("SELECT 1 FROM memo_bar_users WHERE memo_id = ?", (solo,)).fetchone()
assert call('/api/ledger/memo', {'action': 'bar', 'id': solo, 'on': True, 'scope': 'me'}, admin)[0] == 400
call('/api/ledger/memo', {'action': 'delete', 'id': solo}, admin)
memo.due()
# 예전 앱이 다시 토큰을 등록하면 bar 없음
assert duty_push.register(tok(yeye), 'tok-new', True, False, True)
with storage._db() as conn:
    assert conn.execute("SELECT bar FROM duty_push_tokens WHERE token = 'tok-new'").fetchone()[0] == 0
assert call('/api/ledger/duty', {'action': 'push-token', 'token': 'tok-new', 'duty': True, 'ledger': False, 'memo': True, 'bar': True}, yeye)[0] == 200
with storage._db() as conn:
    assert conn.execute("SELECT bar FROM duty_push_tokens WHERE token = 'tok-new'").fetchone()[0] == 1

# ---- 사진: 쓴 사람만 붙이고, 볼 수 있는 사람만 받음
jpeg = b'\xff\xd8\xff\xe0' + b'0' * 200


def upload(mid, cookie):
    r = urllib.request.Request(f'{BASE}/api/ledger/memo-photo-upload?memo={mid}', data=jpeg + jpeg, method='POST',
                               headers={'Content-Type': 'application/octet-stream', 'X-Thumb-Size': str(len(jpeg)), 'Cookie': cookie})
    try:
        with urllib.request.urlopen(r) as res:
            return res.status, json.loads(res.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b'{}')


code, r = upload(shop, admin)
assert code == 200, r
photo = r['id']
assert upload(shop, yeye)[0] == 400
for c, ok in ((admin, 200), (yeye, 200), (guest, 200)):   # 손님도 이제 받는 사람
    try:
        with urllib.request.urlopen(urllib.request.Request(f'{BASE}/api/ledger/memo-photo/{photo}_t.jpg', headers={'Cookie': c})) as res:
            assert res.status == ok and res.read() == jpeg
    except urllib.error.HTTPError as e:
        assert e.code == ok


# 원본 함께 (썸네일 + 보기용 + 원본 그대로, X-View-Size·X-Orig-Name·X-Orig-Type): _o.jpg가 원본, ?dl=1이면 원래 이름으로 받기
def upload_orig(mid, cookie, orig, name, mime):
    r = urllib.request.Request(f'{BASE}/api/ledger/memo-photo-upload?memo={mid}', data=jpeg + jpeg + orig, method='POST',
                               headers={'Content-Type': 'application/octet-stream', 'X-Thumb-Size': str(len(jpeg)), 'X-View-Size': str(len(jpeg)),
                                        'X-Orig-Name': urllib.parse.quote(name), 'X-Orig-Type': mime, 'Cookie': cookie})
    try:
        with urllib.request.urlopen(r) as res:
            return res.status, json.loads(res.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b'{}')


def fetch(path, cookie):
    try:
        with urllib.request.urlopen(urllib.request.Request(f'{BASE}{path}', headers={'Cookie': cookie})) as res:
            return res.status, res.headers, res.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, b''


heic = b'\x00\x00\x00\x18ftypheic' + bytes(range(256)) * 40
code, r = upload_orig(shop, admin, heic, '여름/사진.HEIC', 'image/heic')
assert code == 200, r
orig_photo = r['id']
with storage._db() as conn:
    assert tuple(conn.execute("SELECT orig_name, orig_type, orig_size FROM memo_photos WHERE id = ?", (orig_photo,)).fetchone()) == ('여름_사진.HEIC', 'image/heic', len(heic))
st, h, body = fetch(f'/api/ledger/memo-photo/{orig_photo}_o.jpg', yeye)
assert st == 200 and body == heic and h['Content-Type'] == 'image/heic' and not h.get('Content-Disposition')
st, h, body = fetch(f'/api/ledger/memo-photo/{orig_photo}_o.jpg?dl=1', yeye)
assert st == 200 and body == heic and h['Content-Disposition'].startswith('attachment;'), h['Content-Disposition']
assert "filename*=UTF-8''" + urllib.parse.quote('여름_사진.HEIC') in h['Content-Disposition']
assert fetch(f'/api/ledger/memo-photo/{orig_photo}.jpg', yeye)[2] == jpeg   # 보기용은 그대로
# 원본이 없는 예전 사진: 보기용 JPEG를 '메모사진-{id}.jpg'로
st, h, body = fetch(f'/api/ledger/memo-photo/{photo}_o.jpg?dl=1', yeye)
assert st == 200 and body == jpeg and h['Content-Type'] == 'image/jpeg' and urllib.parse.quote(f'메모사진-{photo}.jpg') in h['Content-Disposition']
# 이미지가 아닌 형식은 내려받기로만 (페이지에서 열리지 않게)
code, r = upload_orig(shop, admin, b'<svg xmlns="http://www.w3.org/2000/svg"></svg>', 'x.svg', 'image/svg+xml')
assert code == 200
assert fetch(f'/api/ledger/memo-photo/{r["id"]}_o.jpg', yeye)[1]['Content-Type'] == 'application/octet-stream'
assert call('/api/ledger/memo', {'action': 'photo-delete', 'id': r['id']}, admin)[0] == 200
# 너무 큰 원본은 받지 않음
big = urllib.request.Request(f'{BASE}/api/ledger/memo-photo-upload?memo={shop}', data=b'', method='POST',
                             headers={'X-Thumb-Size': '10', 'X-View-Size': '10', 'Content-Length': str(20 + photo_store.ORIG_BYTES + 1), 'Cookie': admin})
try:
    urllib.request.urlopen(big)
    assert False, '너무 큰 원본을 받음'
except urllib.error.HTTPError as e:
    assert e.code == 413
except (ConnectionError, urllib.error.URLError):
    pass   # 서버가 본문을 읽지 않고 답한 뒤 끊음
assert call('/api/ledger/memo', {'action': 'photo-delete', 'id': orig_photo}, admin)[0] == 200
assert not os.path.exists(photo_store.orig_path(memo.PHOTO_DIR, orig_photo)) and not os.path.exists(memo.photo_path(orig_photo))

code, r = call('/api/ledger/memo', {'action': 'add', 'body': '나만', 'to': [U['임기범']]}, admin)
mine = r['id']
code, r = upload_orig(mine, admin, heic, 'a.heic', 'image/heic')
assert fetch(f'/api/ledger/memo-photo/{r["id"]}_o.jpg', yeye)[0] == 404   # 남의 개인 메모 원본도 못 받음
try:
    urllib.request.urlopen(urllib.request.Request(f'{BASE}/api/ledger/memo-photo/{r["id"]}.jpg', headers={'Cookie': yeye}))
    assert False, '남의 개인 메모 사진을 받음'
except urllib.error.HTTPError as e:
    assert e.code == 404
assert mine not in ids(call('/api/ledger/memo', cookie=yeye)[1])
assert call('/api/ledger/memo', {'action': 'delete', 'id': mine}, admin)[0] == 200
assert not os.path.exists(memo.photo_path(r['id'])) and not os.path.exists(photo_store.orig_path(memo.PHOTO_DIR, r['id']))

# ---- 지난 메모 정리: 보관 일수가 지난 것(고정 빼고) 지움, 0이면 안 지움
assert call('/api/ledger/memo', {'action': 'keep', 'days': 5}, admin)[0] == 400
assert call('/api/ledger/memo', {'action': 'keep', 'days': 7}, admin)[0] == 200
assert call('/api/ledger/memo', cookie=admin)[1]['keep_days'] == 7
assert memo.cleanup(date.today() + timedelta(days=8)) >= 1
assert once not in ids(call('/api/ledger/memo?view=past', cookie=admin)[1])

print('메모 시험 통과')
srv.shutdown()
