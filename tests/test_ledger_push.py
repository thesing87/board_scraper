"""가계부 변경 알림 (ledger_push.py): 넣기·고치기·지우기·대기함 확정을 고친 사람을 뺀 사람에게, 잇달아 고친 것은 하나로,
넣었다 지운 것·되돌린 것은 뺌, 처음에는 예전 변경을 알리지 않음, 가계부 알림을 켠 휴대폰(앱 1.14부터)만"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import tempfile, threading, socket, json, urllib.request, urllib.error
from datetime import datetime, timedelta
out = tempfile.mkdtemp()
os.environ.update(OUTPUT_DIR=out, LOG_LEVEL='CRITICAL', ADMIN_PASSWORD='Secr3t!', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범',
                  FCM_SERVICE_ACCOUNT=os.path.join(out, 'fcm.json'))
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, ledger, duty_push, ledger_push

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


def later():
    return datetime.now() + timedelta(seconds=ledger_push.QUIET_SECONDS + 5)


def entry(cookie, **b):
    code, r = call('/api/ledger/entry', b, cookie)
    assert code == 200, r
    return r.get('id')


def tokens_of(kind):
    with storage._db() as conn:
        return sorted(t for t, _ in duty_push.recipients(conn, kind))


from common import owner_login
owner_login()   # 원래 관리자 비밀번호를 정함 (관리자 암호는 없어요)
admin = login('임기범', 'Secr3t!')
for name in ('지은', '민수', '예전'):
    ledger.signup(name, 'pw1234')
    ledger.approve(next(p['id'] for p in ledger.people()['pending'] if p['name'] == name))
jieun, minsu, old = login('지은', 'pw1234'), login('민수', 'pw1234'), login('예전', 'pw1234')

# ---- 토큰: 새 앱은 duty·ledger를 함께 보냄, 예전 앱(아무것도 안 보냄)은 근무표만
for cookie, tok, body in ((admin, 'tok-admin', {'duty': True, 'ledger': True}), (jieun, 'tok-jieun', {'duty': False, 'ledger': True}),
                          (minsu, 'tok-minsu', {'duty': True, 'ledger': True}), (old, 'tok-old', {})):
    code, r = call('/api/ledger/duty', {'action': 'push-token', 'token': tok, **body}, cookie)
    assert code == 200 and r['registered'] is True, r
assert tokens_of('duty') == ['tok-admin', 'tok-minsu', 'tok-old'], tokens_of('duty')
assert tokens_of('ledger') == ['tok-admin', 'tok-jieun', 'tok-minsu'], tokens_of('ledger')

C = {c['name']: c['id'] for c in ledger.state('')['categories']}
fired = []      # 대기함 알림 지우기 (ledger_push.inbox_done): 보내지 않고 모아 봄
ledger_push._fire = lambda ms, label=None: fired.extend(ms)

# ---- 처음 한 번은 지금까지를 보낸 것으로
entry(jieun, action='add', amount=1000, used_on='2026-11-20', category_id=C['식비'], memo='')
assert ledger_push.collect(later()) == []
assert ledger_push.collect(later()) == []

# ---- 지은이 넣고·고치고·지움: 조용해지기 전엔 안 보냄, 지나면 하나로, 지은에게는 안 감
a = entry(jieun, action='add', amount=12000, used_on='2026-11-24', category_id=C['식비'], memo='스타벅스')
b = entry(jieun, action='add', amount=3000, used_on='2026-11-23', category_id=C['교통'], memo='')
entry(jieun, action='edit', id=b, amount=4000, used_on='2026-11-23', category_id=C['교통'], memo='')
entry(jieun, action='edit', id=b, amount=4500, used_on='2026-11-23', category_id=C['교통'], memo='')
c = entry(jieun, action='add', amount=9999, used_on='2026-11-22', category_id=C['쇼핑'], memo='')
entry(jieun, action='delete', id=c)                                    # 넣었다 지움 → 뺌
assert ledger_push.collect(datetime.now()) == []
msgs = ledger_push.collect(later())
assert len(msgs) == 1, msgs
m = msgs[0]
assert m['title'] == '가계부 · 지은님' and m['channel'] == 'ledger_change' and m['data'] == {'kind': 'ledger'}, m
assert m['body'] == '등록 11/24(화) 식비 12,000원 · 스타벅스\n등록 11/23(월) 교통 4,500원', m['body']
assert sorted(m['tokens']) == ['tok-admin', 'tok-minsu'], m      # 예전 앱(tok-old)은 안 받음
assert ledger_push.collect(later()) == []

# ---- 고치기는 바뀐 것만 '→', 되돌리면 알림 없음
entry(jieun, action='edit', id=b, amount=4500, used_on='2026-11-25', category_id=C['식비'], memo='택시')
body = ledger_push.collect(later())[0]['body']
assert body == '수정 11/23(월) → 11/25(수) 교통 → 식비 4,500원 · 메모 없음 → 택시', body
entry(jieun, action='edit', id=b, amount=5000, used_on='2026-11-25', category_id=C['식비'], memo='택시')
entry(jieun, action='edit', id=b, amount=4500, used_on='2026-11-25', category_id=C['식비'], memo='택시')
assert ledger_push.collect(later()) == []

# ---- 관리자가 지은 기록을 지우면 지은도 받음, 두 사람이 고치면 따로. 수입은 +
entry(admin, action='delete', id=a)
d = entry(minsu, action='add', amount=3000000, used_on='2026-11-25', category_id=C['급여'], memo='')
msgs = {m['title']: m for m in ledger_push.collect(later())}
assert msgs['가계부 · 임기범님']['body'] == '삭제 11/24(화) 식비 12,000원 · 스타벅스', msgs
assert sorted(msgs['가계부 · 임기범님']['tokens']) == ['tok-jieun', 'tok-minsu'], msgs
assert msgs['가계부 · 민수님']['body'] == '등록 11/25(수) 급여 +3,000,000원', msgs
assert sorted(msgs['가계부 · 민수님']['tokens']) == ['tok-admin', 'tok-jieun'], msgs

# ---- 결제 알림 대기함 확정(결제 → 등록, 취소 → 삭제)도 알림
key = ledger.create_hook_key({'id': next(p['id'] for p in ledger.people()['members'] if p['name'] == '민수'), 'name': '민수', 'admin': False})
assert ledger.receive_hook(key, '[신한카드] 승인 8,800원 일시불 11/24 12:30 김밥천국') == 'saved'
item = call('/api/ledger/inbox', None, minsu)[1]['items'][0]
code, r = call('/api/ledger/inbox', {'action': 'update', 'id': item['id'], 'category_id': C['식비']}, minsu)
code, r = call('/api/ledger/inbox', {'action': 'confirm', 'id': item['id']}, minsu)
assert code == 200, r
msgs = ledger_push.collect(later())
assert len(msgs) == 1 and msgs[0]['title'] == '가계부 · 민수님' and msgs[0]['body'].startswith('등록 ') and '8,800원' in msgs[0]['body'], msgs
assert ledger.receive_hook(key, '[신한카드] 승인취소 8,800원 11/24 12:40 김밥천국') == 'saved'
item = call('/api/ledger/inbox', None, minsu)[1]['items'][0]
assert call('/api/ledger/inbox', {'action': 'confirm', 'id': item['id']}, minsu)[0] == 200
msgs = ledger_push.collect(later())
assert len(msgs) == 1 and msgs[0]['body'].startswith('삭제 ') and '8,800원' in msgs[0]['body'], msgs

# ---- 확정·버리기 하면 그 사람 휴대폰(알림 설정과 상관없이)에 '그 결제 알림 지우기' 데이터 알림 (앱 1.53부터)
def cleared():
    out = [(sorted(m['tokens']), m['data']) for m in fired]
    fired.clear()
    return out
fired.clear()
assert ledger.receive_hook(key, '[신한카드] 승인 5,500원 일시불 11/25 08:10 편의점') == 'saved'
item = call('/api/ledger/inbox', None, minsu)[1]['items'][0]
assert call('/api/ledger/inbox', {'action': 'confirm', 'id': item['id'], 'category_id': C['식비']}, minsu)[0] == 200
assert cleared() == [(['tok-minsu'], {'kind': 'inbox', 'ids': str(item['id'])})], fired
assert ledger.receive_hook(key, '[신한카드] 승인 7,700원 일시불 11/25 09:10 약국') == 'saved'
item = call('/api/ledger/inbox', None, minsu)[1]['items'][0]
assert call('/api/ledger/inbox', {'action': 'discard', 'id': item['id']}, minsu)[0] == 200
assert cleared() == [(['tok-minsu'], {'kind': 'inbox', 'ids': str(item['id'])})], fired
assert call('/api/ledger/inbox', {'action': 'restore', 'id': item['id']}, minsu)[0] == 200
assert cleared() == []                                                  # 되살리기·고치기는 그대로
# 같은 결제로 묶인 알림(네이버페이 + 카드사)은 함께, 모두 확정은 확정한 것 모두를 한 번에
assert ledger.receive_hook(key, '[신한카드] 승인 3,300원 일시불 11/25 10:10 빵집') == 'saved'
assert ledger.receive_hook(key, '[신한카드] 승인 3,300원 일시불 11/25 10:11 빵집') == 'saved'
two = [x['id'] for x in call('/api/ledger/inbox', None, minsu)[1]['items'] if x['amount'] == 3300]
assert call('/api/ledger/inbox', {'action': 'merge', 'id': two[0], 'into': two[1]}, minsu)[0] == 200
items = call('/api/ledger/inbox', None, minsu)[1]['items']
group = next(x for x in items if x['amount'] == 3300)
assert len(group['notices']) == 2, group
for x in items:
    call('/api/ledger/inbox', {'action': 'update', 'id': x['id'], 'category_id': C['식비']}, minsu)
assert call('/api/ledger/inbox', {'action': 'confirm_all'}, minsu)[1]['confirmed'] == 2
ids = sorted([x['id'] for x in items if x['amount'] != 3300] + [n['id'] for n in group['notices']])
assert cleared() == [(['tok-minsu'], {'kind': 'inbox', 'ids': ','.join(map(str, ids))})], fired
# 휴대폰이 없는 사람은 보내지 않음
ledger_push.inbox_done(999, [1])
assert cleared() == []
ledger_push.collect(later())      # 위 확정의 가계부 변경 알림은 여기서 보낸 것으로

# ---- 대기함 결제를 다른 사람에게 보내기: 받은 사람 대기함으로(보낸 사람 표시), 내 것은 버린 알림(보낸 사람 표시)으로,
#      받은 사람 휴대폰에 알림, 내 휴대폰의 금액 인식 알림은 지움. 카드 실적은 보낸 사람 쪽에만
ids_of = {p['name']: p['id'] for p in ledger.people()['members']}
fired.clear()
assert ledger.receive_hook(key, '[신한카드] 승인 4,500원 일시불 11/26 08:12 스타벅스') == 'saved'
item = next(x for x in call('/api/ledger/inbox', None, minsu)[1]['items'] if x['amount'] == 4500)
assert item['sent_by'] is None
assert call('/api/ledger/inbox', {'action': 'send', 'id': item['id'], 'to': ids_of['민수']}, minsu)[0] == 400     # 나에게는 안 됨
assert call('/api/ledger/inbox', {'action': 'send', 'id': item['id'], 'to': 9999}, minsu)[0] == 400
assert call('/api/ledger/inbox', {'action': 'send', 'id': item['id'], 'to': ids_of['지은']}, jieun)[0] == 400     # 남의 대기함 것은 못 보냄
assert fired == []
code, r = call('/api/ledger/inbox', {'action': 'send', 'id': item['id'], 'to': ids_of['지은'], 'merchant': '스타벅스 역삼'}, minsu)
assert code == 200 and r['sent_to'] == '지은', r
assert all(x['id'] != item['id'] for x in r['items']), r['items']
gone = next(x for x in r['discarded'] if x['id'] == item['id'])
assert gone['sent_to'] == '지은', gone
got = [x for x in call('/api/ledger/inbox', None, jieun)[1]['items'] if x['amount'] == 4500]
assert len(got) == 1 and got[0]['sent_by'] == '민수' and got[0]['merchant'] == '스타벅스 역삼', got     # 고친 가게 이름 그대로
assert [(sorted(m['tokens']), m['data']) for m in fired] == [(['tok-minsu'], {'kind': 'inbox', 'ids': str(item['id'])}),
                                                             (['tok-jieun'], {'kind': 'ledger'})], fired
sent = fired[1]
assert sent['title'] == '가계부 · 민수님이 결제를 보냈어요' and sent['channel'] == 'ledger_change', sent
assert sent['body'] == '11/26(목) 08:12 스타벅스 역삼 4,500원 · 신한카드\n확인할 결제에서 확정해 주세요', sent['body']
fired.clear()
with storage._db() as conn:
    pays = {r['inbox_id']: r['discarded'] for r in conn.execute("SELECT inbox_id, discarded FROM card_payments WHERE amount = 4500")}
assert pays == {item['id']: 1}, pays          # 보낸 사람 카드 결제로만 (버린 결제도 실적에 셈)
# 받은 사람이 확정하면 받은 사람 기록
code, r = call('/api/ledger/inbox', {'action': 'confirm', 'id': got[0]['id'], 'category_id': C['카페']}, jieun)
assert code == 200, r
with storage._db() as conn:
    owner = conn.execute("SELECT user_id FROM ledger_entries WHERE amount = 4500 AND memo = '스타벅스 역삼'").fetchone()[0]
assert owner == ids_of['지은'], owner
# 보낸 사람이 되살리면 보낸 표시는 지움
assert call('/api/ledger/inbox', {'action': 'restore', 'id': item['id']}, minsu)[0] == 200
back = next(x for x in call('/api/ledger/inbox', None, minsu)[1]['items'] if x['id'] == item['id'])
assert back['sent_by'] is None
assert call('/api/ledger/inbox', {'action': 'discard', 'id': item['id']}, minsu)[0] == 200
assert next(x for x in call('/api/ledger/inbox', None, minsu)[1]['discarded'] if x['id'] == item['id'])['sent_to'] is None
# 묶인 알림(같은 결제)은 함께 보냄, 받은 결제에는 받은 사람 알림이 새로 묶이지 않음
assert ledger.receive_hook(key, '[신한카드] 승인 6,600원 일시불 11/26 12:10 분식') == 'saved'
assert ledger.receive_hook(key, '[신한카드] 승인 6,600원 일시불 11/26 12:11 분식') == 'saved'
two = [x['id'] for x in call('/api/ledger/inbox', None, minsu)[1]['items'] if x['amount'] == 6600]
assert call('/api/ledger/inbox', {'action': 'merge', 'id': two[0], 'into': two[1]}, minsu)[0] == 200
fired.clear()
assert call('/api/ledger/inbox', {'action': 'send', 'id': two[1], 'to': ids_of['임기범']}, minsu)[0] == 200
assert [m['data'] for m in fired][0] == {'kind': 'inbox', 'ids': ','.join(map(str, sorted(two)))}, fired
assert fired[1]['tokens'] == ['tok-admin'], fired
fired.clear()
got = [x for x in call('/api/ledger/inbox', None, admin)[1]['items'] if x['amount'] == 6600]
assert len(got) == 1 and len(got[0]['notices']) == 2 and got[0]['sent_by'] == '민수', got
admin_key = ledger.create_hook_key({'id': ids_of['임기범'], 'name': '임기범', 'admin': True})
assert ledger.receive_hook(admin_key, '[국민카드] 승인 6,600원 일시불 11/26 12:12 분식') == 'saved'     # 묶지 않음
assert len([x for x in call('/api/ledger/inbox', None, admin)[1]['items'] if x['amount'] == 6600]) == 2
# 휴대폰이 없는 사람에게 보내면 알림은 없이 보내기만
assert ledger.receive_hook(key, '[신한카드] 승인 1,100원 일시불 11/26 13:00 문구') == 'saved'
item = next(x for x in call('/api/ledger/inbox', None, minsu)[1]['items'] if x['amount'] == 1100)
assert call('/api/ledger/inbox', {'action': 'send', 'id': item['id'], 'to': ids_of['예전']}, minsu)[0] == 200
assert [m['data']['kind'] for m in fired] == ['inbox', 'ledger'] and fired[1]['tokens'] == ['tok-old'], fired
fired.clear()
ledger_push.collect(later())

# ---- 많이 넣으면 '외 n건'
for i in range(11):
    entry(jieun, action='add', amount=100 + i, used_on='2026-11-01', category_id=C['생활'], memo='')
lines = ledger_push.collect(later())[0]['body'].split('\n')
assert len(lines) == ledger_push.LINES_SHOWN + 1 and lines[-1] == '외 3건', lines

# ---- 가계부 알림을 끄면(ledger: false) 안 받음, 근무표 알림만 끈 휴대폰은 가계부는 받음
call('/api/ledger/duty', {'action': 'push-token', 'token': 'tok-minsu', 'duty': True, 'ledger': False}, minsu)
entry(jieun, action='add', amount=500, used_on='2026-11-02', category_id=C['생활'], memo='')
assert ledger_push.collect(later())[0]['tokens'] == ['tok-admin']

# ---- FCM 보내기: 채널·데이터가 가계부 것으로
posts = []


class Res:
    status_code, text = 200, '{}'


duty_push._account = lambda: {'project_id': 'p'}
duty_push._access_token = lambda account: 'ya29'
duty_push.requests.post = lambda url, json=None, headers=None, timeout=None: posts.append(json) or Res()
entry(admin, action='add', amount=700, used_on='2026-11-03', category_id=C['카페'], memo='')
assert duty_push.send(ledger_push.collect(later()), ledger_push.LABEL) == 1
msg = posts[-1]['message']
assert msg['token'] == 'tok-jieun' and msg['android']['notification']['channel_id'] == 'ledger_change' and msg['data'] == {'kind': 'ledger'}, msg
assert msg['notification']['title'] == '가계부 · 임기범님'
print('LEDGER PUSH OK')
