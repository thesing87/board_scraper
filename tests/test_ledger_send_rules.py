"""상대방에게 보내기 규칙: 내 휴대폰으로 온 결제 알림 글에 고른 낱말이 모두 있으면 나만 · 바로 보내기 · 같이 보내기.
바로 보내기는 가족카드처럼 상대방 대기함으로만, 같이 보내기는 두 사람 대기함에 다 넣고 먼저 확정한 사람 것만 기록 (짝은 버린 알림으로).
나만 규칙은 가족카드 이름 알아보기보다 먼저, 가족카드 이름 알아보기는 끌 수 있음"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import tempfile, threading, socket, json, urllib.request, urllib.error
out = tempfile.mkdtemp()
os.environ.update(OUTPUT_DIR=out, LOG_LEVEL='CRITICAL', ADMIN_PASSWORD='Secr3t!', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범',
                  FCM_SERVICE_ACCOUNT=os.path.join(out, 'fcm.json'))
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, ledger, ledger_push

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


def rows(user_id):
    with storage._db() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM ledger_inbox WHERE user_id = ? ORDER BY id", (user_id,))]


def pending(user_id):
    return [r for r in rows(user_id) if r['discarded_at'] is None and r['merged_into'] is None]


from common import owner_login
owner_login()
admin = login('임기범', 'Secr3t!')
ledger.signup('윤현지', 'pw1234')
ledger.approve(next(p['id'] for p in ledger.people()['pending'] if p['name'] == '윤현지'))
hyunji = login('윤현지', 'pw1234')
ids = {p['name']: p['id'] for p in ledger.people()['members']}
ME, HJ = ids['임기범'], ids['윤현지']
for cookie, tok in ((admin, 'tok-me'), (hyunji, 'tok-hj')):
    assert call('/api/ledger/duty', {'action': 'push-token', 'token': tok, 'duty': True, 'ledger': True}, cookie)[0] == 200
fired = []
ledger_push._fire = lambda ms, label=None: fired.extend(ms)
done_calls = []
ledger_push.inbox_done = lambda uid, ids: done_calls.append((uid, sorted(ids)))
key = ledger.create_hook_key({'id': ME, 'name': '임기범', 'admin': True})
cats = {c['name']: c['id'] for c in call('/api/ledger/state', cookie=admin)[1]['categories']}
food = next(iter(cats.values()))

# ---- 처음: 규칙 없음, 가족카드 알아보기 켜짐, 보낼 사람은 윤현지
code, r = call('/api/ledger/inbox', None, admin)
assert code == 200 and r['send']['rules'] == [] and r['send']['family'] is True, r['send']
assert r['send']['people'] == [{'id': HJ, 'name': '윤현지'}], r['send']

# ---- 잘못된 규칙
for body, msg in (({'words': [], 'mode': 'share', 'to': HJ}, '낱말'), ({'words': ['하나Pay'], 'mode': 'x', 'to': HJ}, '방식'),
                  ({'words': ['하나Pay'], 'mode': 'share', 'to': ME}, '받을 사람'), ({'words': ['a'], 'mode': 'mine'}, '두 글자'),
                  ({'words': list('abcdefg'), 'mode': 'mine'}, '6개')):
    code, r = call('/api/ledger/rule', {'action': 'send_save', **body}, admin)
    assert code == 400 and msg in r.get('message', json.dumps(r, ensure_ascii=False)), (body, r)

# ---- 같이 보내기: '하나Pay' (띄어쓰기·대소문자 무시)
HANA = '하나Pay (결제) 48,200원\n이마트칠성점\n신용(일시불) 12/22 09:14'
code, r = call('/api/ledger/rule', {'action': 'send_save', 'words': ['하나 pay'], 'mode': 'share', 'to': HJ, 'sample': HANA}, admin)
assert code == 200 and len(r['send']['rules']) == 1, r
share_rule = r['send']['rules'][0]
assert share_rule['words'] == ['하나 pay'] and share_rule['mode'] == 'share' and share_rule['to_name'] == '윤현지', share_rule

result, item = ledger.receive_hook_detail(key, HANA, '하나카드')
assert result == 'saved' and item['amount'] == 48200, (result, item)     # 내 휴대폰에는 평소처럼 금액 인식 알림
mine, theirs = pending(ME), pending(HJ)
assert len(mine) == 1 and len(theirs) == 1, (mine, theirs)
assert theirs[0]['sent_by'] == ME and mine[0]['pair_id'] == theirs[0]['id'] and theirs[0]['pair_id'] == mine[0]['id'], (mine, theirs)
assert [m['title'] for m in fired] == ['가계부 · 임기범님 결제가 같이 왔어요'] and fired[0]['tokens'] == ['tok-hj'], fired
fired.clear()
inbox_me = call('/api/ledger/inbox', None, admin)[1]
inbox_hj = call('/api/ledger/inbox', None, hyunji)[1]
assert inbox_me['items'][0]['shared'] == '윤현지' and inbox_me['items'][0]['sent_by'] is None, inbox_me['items']
assert inbox_hj['items'][0]['shared'] == '임기범' and inbox_hj['items'][0]['sent_by'] == '임기범', inbox_hj['items']
assert inbox_me['send']['rules'][0]['hits'] == 1
assert any(x['raw'] == HANA for x in inbox_me['send']['recent']), inbox_me['send']['recent']
assert not inbox_hj['send']['recent'], inbox_hj['send']['recent']      # 받은 결제는 내 알림이 아님

# 같은 결제의 문자 알림: 내 쪽은 묶이고, 윤현지 쪽도 같이 보낸 결제에 묶임 (알림 다시 안 감)
assert ledger.receive_hook(key, '[Web발신]\n' + HANA + '\n하나카드') == 'merged'
assert len(pending(ME)) == 1 and len(pending(HJ)) == 1
assert rows(HJ)[-1]['merged_into'] == theirs[0]['id'], rows(HJ)
assert fired == [], fired

# 내가 보내기(↪)로 윤현지에게 또 보내면 거절 (이미 같이 받음)
code, r = call('/api/ledger/inbox', {'action': 'send', 'id': mine[0]['id'], 'to': HJ}, admin)
assert code == 400 and '같이 받은' in json.dumps(r, ensure_ascii=False), r

# 윤현지가 먼저 확정 → 가계부에 한 번, 내 대기함에서는 빠지고(버린 알림, taken_by) 내 휴대폰 금액 인식 알림 지우기
code, r = call('/api/ledger/inbox', {'action': 'confirm', 'id': theirs[0]['id'], 'category_id': food}, hyunji)
assert code == 200, r
with storage._db() as conn:
    assert conn.execute("SELECT COUNT(*) FROM ledger_entries WHERE amount = 48200").fetchone()[0] == 1
assert pending(ME) == [] and pending(HJ) == []
gone = [x for x in rows(ME) if x['merged_into'] is None]
assert gone[0]['taken_by'] == HJ and gone[0]['discarded_at'], gone
assert (ME, sorted(x['id'] for x in rows(ME))) in done_calls, done_calls
inbox_me = call('/api/ledger/inbox', None, admin)[1]
assert inbox_me['send']['taken'] and inbox_me['send']['taken'][0]['by'] == '윤현지' and inbox_me['send']['taken'][0]['amount'] == 48200
assert inbox_me['discarded'][0]['taken_by'] == '윤현지', inbox_me['discarded']
code, r = call('/api/ledger/rule', {'action': 'send_taken_seen'}, admin)
assert code == 200 and r['send']['taken'] == [], r
# 카드 실적은 카드 주인(나) 쪽에 그대로
with storage._db() as conn:
    pays = conn.execute("SELECT user_id FROM card_payments WHERE amount = 48200").fetchall()
assert [p['user_id'] for p in pays] == [ME], [dict(p) for p in pays]

# 내가 먼저 확정하면 윤현지 쪽에서 빠짐 (확정 모두로도)
HANA2 = '하나Pay (결제) 9,900원\n김밥천국\n신용(일시불) 12/22 12:10'
assert ledger.receive_hook(key, HANA2, '하나카드') == 'saved'
mine2 = pending(ME)[0]
assert call('/api/ledger/inbox', {'action': 'update', 'id': mine2['id'], 'category_id': food}, admin)[0] == 200
code, r = call('/api/ledger/inbox', {'action': 'confirm_all'}, admin)
assert code == 200 and r['confirmed'] == 1, r
assert pending(HJ) == [] and rows(HJ)[-1]['taken_by'] == ME
fired.clear()

# 한 사람이 버리면 그 사람 대기함에서만
HANA3 = '하나Pay (결제) 3,000원\n편의점\n신용(일시불) 12/22 13:00'
assert ledger.receive_hook(key, HANA3, '하나카드') == 'saved'
assert call('/api/ledger/inbox', {'action': 'discard', 'id': pending(HJ)[0]['id']}, hyunji)[0] == 200
assert len(pending(ME)) == 1 and pending(HJ) == []
assert call('/api/ledger/inbox', {'action': 'discard', 'id': pending(ME)[0]['id']}, admin)[0] == 200
fired.clear()

# ---- 바로 보내기: '쿠팡' (낱말 둘 다 있어야)
code, r = call('/api/ledger/rule', {'action': 'send_save', 'words': ['신한카드', '쿠팡'], 'mode': 'forward', 'to': HJ}, admin)
assert code == 200, r
assert ledger.receive_hook(key, '[신한카드] 승인 23,900원 일시불 12/21 21:02 쿠팡') == 'sent'
assert pending(ME) == [] and pending(HJ)[0]['amount'] == 23900 and pending(HJ)[0]['sent_by'] == ME
assert {m['title'] for m in fired} == {'가계부 · 임기범님이 결제를 보냈어요', '가계부 · 윤현지님에게 보냈어요'}, fired
fired.clear()
assert ledger.receive_hook(key, '[신한카드] 승인 5,000원 일시불 12/21 21:10 국밥집') == 'saved'     # 쿠팡 없음 → 나만
assert call('/api/ledger/inbox', {'action': 'discard', 'id': pending(ME)[0]['id']}, admin)[0] == 200

# ---- 나만: 가족카드 이름 알아보기보다 먼저, 낱말이 많은 규칙이 먼저
FAMILY = '삼성가족0363승인 윤*지\n16,000원 일시불\n12/22 13:36 연월\n누적3,554,925원'
code, r = call('/api/ledger/rule', {'action': 'send_save', 'words': ['삼성가족0363승인'], 'mode': 'mine'}, admin)
assert code == 200 and r['send']['rules'][-1]['to'] is None, r
assert ledger.receive_hook(key, FAMILY) == 'saved'
assert len(pending(ME)) == 1
code, r = call('/api/ledger/rule', {'action': 'send_save', 'words': ['삼성가족0363승인', '연월'], 'mode': 'share', 'to': HJ}, admin)
before = len(pending(HJ))
assert ledger.receive_hook(key, FAMILY.replace('16,000', '17,000')) == 'saved'
assert len(pending(HJ)) == before + 1, pending(HJ)     # 낱말 둘인 같이 보내기가 이김

# 같은 낱말로 다시 저장하면 그 규칙을 고침, 지우기
n = len(r['send']['rules'])
code, r = call('/api/ledger/rule', {'action': 'send_save', 'words': ['삼성가족0363승인'], 'mode': 'forward', 'to': HJ}, admin)
assert code == 200 and len(r['send']['rules']) == n and r['send']['rules'][2]['mode'] == 'forward', r['send']['rules']
for rule in r['send']['rules']:
    assert call('/api/ledger/rule', {'action': 'send_delete', 'id': rule['id']}, admin)[0] == 200
assert call('/api/ledger/rule', {'action': 'send_delete', 'id': 99999}, admin)[0] == 400
# 다른 사람의 규칙은 못 지움
code, r = call('/api/ledger/rule', {'action': 'send_save', 'words': ['하나Pay'], 'mode': 'mine'}, hyunji)
assert call('/api/ledger/rule', {'action': 'send_delete', 'id': r['saved']}, admin)[0] == 400
assert call('/api/ledger/inbox', None, admin)[1]['send']['rules'] == []

# ---- 가족카드 이름 알아보기 끄기 → 내 대기함, 다시 켜기 → 바로 보냄
code, r = call('/api/ledger/rule', {'action': 'send_family', 'on': False}, admin)
assert code == 200 and r['send']['family'] is False
assert ledger.receive_hook(key, FAMILY.replace('16,000', '18,000')) == 'saved'
assert call('/api/ledger/rule', {'action': 'send_family', 'on': True}, admin)[1]['send']['family'] is True
assert ledger.receive_hook(key, FAMILY.replace('16,000', '19,000')) == 'sent'

print('OK')
