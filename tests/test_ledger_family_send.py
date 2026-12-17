"""가족카드 알림 바로 보내기: '삼성가족0363승인 윤*지'처럼 가려진 이름이 다른 사람 한 명과 맞으면 그 사람 대기함에 바로 넣고
(보낸 사람 쪽은 보낸 버린 알림), 받은 사람에게 '결제를 보냈어요', 카드 주인에게는 '○○님에게 보냈어요'만.
같은 결제의 문자 알림은 보낸 결제에 묶음, 내 이름·맞는 사람 없음·여럿과 맞으면 지금처럼 내 대기함"""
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
from ledger_parse import masked_names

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


# ---- 가려진 이름 읽기
assert masked_names('삼성가족0363승인 윤*지\n16,000원') == [('윤', 1, '지')]
assert masked_names('[현대카드] 윤*지님 승인') == [('윤', 1, '지')]
assert masked_names('홍**동 승인') == [('홍', 2, '동')]
assert masked_names('승인 1,000원 a*b 12*34') == []

from common import owner_login
owner_login()   # 원래 관리자 비밀번호를 정함 (관리자 암호는 없어요)
admin = login('임기범', 'Secr3t!')
ledger.signup('윤현지', 'pw1234')
ledger.approve(next(p['id'] for p in ledger.people()['pending'] if p['name'] == '윤현지'))
hyunji = login('윤현지', 'pw1234')
ids = {p['name']: p['id'] for p in ledger.people()['members']}
ME, HJ = ids['임기범'], ids['윤현지']
for cookie, tok in ((admin, 'tok-me'), (hyunji, 'tok-hj')):
    code, r = call('/api/ledger/duty', {'action': 'push-token', 'token': tok, 'duty': True, 'ledger': True}, cookie)
    assert code == 200, r
fired = []
ledger_push._fire = lambda ms, label=None: fired.extend(ms)
key = ledger.create_hook_key({'id': ME, 'name': '임기범', 'admin': True})

NOTICE = '삼성가족0363승인 윤*지\n16,000원 일시불\n11/24 13:36 연월\n누적3,554,925원'

# ---- 윤*지 → 윤현지 대기함에 바로, 나는 보낸 버린 알림, 앱에는 내용 없이 'sent' (금액 인식 알림 안 띄움)
assert ledger.receive_hook_detail(key, NOTICE, '삼성카드') == ('sent', None)
mine, theirs = rows(ME), rows(HJ)
assert len(mine) == 1 and mine[0]['discarded_at'] and mine[0]['sent_to'] == HJ, mine
assert len(theirs) == 1 and theirs[0]['sent_by'] == ME and theirs[0]['discarded_at'] is None and theirs[0]['merged_into'] is None, theirs
assert theirs[0]['amount'] == 16000 and theirs[0]['merchant'] == '연월' and theirs[0]['card'] == '삼성카드', theirs
code, r = call('/api/ledger/inbox', None, hyunji)
assert code == 200 and len(r['items']) == 1 and r['items'][0]['sent_by'] == '임기범', r
code, r = call('/api/ledger/inbox', None, admin)
assert code == 200 and r['items'] == [], r
assert ledger.hook_info({'id': ME})['last_status'] == 'sent'

msgs = {tuple(m['tokens']): m for m in fired}
assert set(msgs) == {('tok-hj',), ('tok-me',)}, fired
assert msgs[('tok-hj',)]['title'] == '가계부 · 임기범님이 결제를 보냈어요', msgs
assert msgs[('tok-me',)]['title'] == '가계부 · 윤현지님에게 보냈어요', msgs
assert msgs[('tok-me',)]['body'] == '11/24(화) 13:36 연월 16,000원 · 삼성카드', msgs[('tok-me',)]['body']
fired.clear()

# ---- 같은 결제가 문자로도 오면 윤현지 쪽 그 결제에 묶음 (알림 다시 안 감)
assert ledger.receive_hook(key, '[Web발신]\n' + NOTICE) == 'sent'
theirs = rows(HJ)
assert len(theirs) == 2 and theirs[1]['merged_into'] == theirs[0]['id'] and theirs[1]['sent_by'] == ME, theirs
assert len(call('/api/ledger/inbox', None, hyunji)[1]['items']) == 1
assert fired == [], fired
assert ledger.receive_hook(key, NOTICE) == 'duplicate'

# ---- 취소 알림도 윤현지에게
assert ledger.receive_hook(key, '삼성가족0363취소 윤*지\n16,000원\n11/24 14:00 연월') == 'sent'
assert rows(HJ)[-1]['is_cancel'] == 1 and rows(HJ)[-1]['merged_into'] is None
fired.clear()

# ---- 내 이름, 가린 이름 없음 → 지금처럼 내 대기함
assert ledger.receive_hook(key, '삼성1234승인 임*범\n7,000원 일시불\n11/24 15:00 김밥천국\n누적100,000원') == 'saved'
assert ledger.receive_hook(key, '[신한카드] 승인 8,800원 일시불 11/24 12:30 국밥집') == 'saved'
assert len(call('/api/ledger/inbox', None, admin)[1]['items']) == 2

# ---- 윤*지가 두 사람과 맞으면 누구 것인지 몰라 내 대기함
ledger.signup('윤미지', 'pw1234')
ledger.approve(next(p['id'] for p in ledger.people()['pending'] if p['name'] == '윤미지'))
assert ledger.receive_hook(key, '삼성가족0363승인 윤*지\n5,000원 일시불\n11/24 16:00 빵집\n누적1,000원') == 'saved'
assert fired == [], fired

print('OK')
