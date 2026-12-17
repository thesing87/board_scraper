"""가계부 AI 분류 추천 (ledger_ai.py + ledger.py): 처음 보는 가게만 Gemini에 묻고(가게 이름·분류 이름만 보냄), 답을 저장해 다시 묻지 않음,
대기함에 'ai' 추천 (규칙 > 지난 기록 > AI), 그대로 확정하면 그 분류와 메모 추천으로 기록, 다른 분류로 확정하면 사람이 고친 답으로,
모두 확정에도 포함, 관리자만 켜고 끔, 실패하면 쉬었다가, 키가 없으면 꺼짐. Gemini는 가짜로 바꿔 끼움"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import tempfile, threading, socket, json, urllib.request, urllib.error
from datetime import datetime
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', ADMIN_PASSWORD='Secr3t!', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범',
                  GEMINI_API_KEY='test-key', GEMINI_MODEL='gemini-test-flash')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, ledger, ledger_ai, gemini

# ---- 가짜 Gemini: 받은 프롬프트를 적어 두고 정해 둔 답
ANSWERS = {
    '우아한형제들': ('식비', '배달의민족 운영사 (음식 배달)', '배달의민족'),
    'KICC-블루보틀성수': ('카페', '커피 전문점', '블루보틀 성수'),
    '알수없는상점123': ('모름', '', ''),
    '에이비씨마트': ('없는분류', '신발 가게', 'ABC마트'),
}
asked = []
fail = {'on': False}


def fake_generate(prompt, schema, temperature=0.2):
    asked.append(prompt)
    if fail['on']:
        raise gemini.GeminiError('한도 초과 (429)')
    lines = [l.split('. ', 1)[1] for l in prompt.split('가맹점:\n', 1)[1].splitlines() if '. ' in l]
    return [{'merchant': m, 'category': ANSWERS.get(m, ('모름', '', ''))[0], 'reason': ANSWERS.get(m, ('', '', ''))[1],
             'memo': ANSWERS.get(m, ('', '', ''))[2]} for m in lines], 'gemini-test-flash'


gemini.generate_json = fake_generate
ledger_ai.kick = lambda: None     # 테스트는 run()을 직접 부름 (뒤 스레드 없이)

storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
srv = web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{port}'


def call(path, body=None, cookie='', raw=None, ctype='application/json'):
    data = raw.encode() if raw is not None else (json.dumps(body).encode() if body is not None else None)
    r = urllib.request.Request(BASE + path, data=data, method='POST' if data is not None else 'GET',
                               headers={'Content-Type': ctype, 'Cookie': cookie})
    try:
        with urllib.request.urlopen(r) as res:
            return res.status, json.loads(res.read())
    except urllib.error.HTTPError as e:
        d = e.read()
        return e.code, (json.loads(d) if d else {})


def login(name, password):
    r = urllib.request.Request(BASE + '/api/ledger/session', data=json.dumps({'action': 'login', 'name': name, 'password': password}).encode(),
                               method='POST', headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(r) as res:
        return (res.headers.get('Set-Cookie') or '').split(';')[0]


from common import owner_login
owner_login()   # 원래 관리자 비밀번호를 정함 (관리자 암호는 없어요)
admin = login('임기범', 'Secr3t!')
assert call('/api/ledger/session', {'action': 'signup', 'name': '지은', 'password': 'pw12'})[0] == 200
jieun = call('/api/ledger/admin', cookie=admin)[1]['pending'][0]['id']
call('/api/ledger/admin', {'action': 'approve', 'user_id': jieun}, cookie=admin)
user = login('지은', 'pw12')
state = call('/api/ledger/state', cookie=user)[1]
cats = {c['name']: c['id'] for c in state['categories']}

hook = call('/api/ledger/hook-key', {'action': 'create'}, cookie=user)[1]['url'][len(BASE):]
today = datetime.now()
md = f'{today.month}/{today.day}'


def pay(merchant, amount, hhmm='12:00'):
    reply = call(hook, raw=f'[삼성카드] 지*님 {md} {hhmm} {amount:,}원 일시불 {merchant} 누적 1,000원', ctype='text/plain')[1]
    assert reply['result'] == 'saved', reply
    return reply['item']['inbox_id']


def inbox():
    return {x['merchant']: x for x in call('/api/ledger/inbox', cookie=user)[1]['items']}


# ---- 지난 기록이 있는 가게는 묻지 않음 (지난 기록 추천이 이김), 규칙이 있는 가게도
call('/api/ledger/entry', {'action': 'add', 'amount': 4500, 'used_on': today.strftime('%Y-%m-%d'), 'category_id': cats['카페'], 'memo': '스타벅스'}, cookie=user)
call('/api/ledger/rule', {'action': 'add', 'pattern': '이마트', 'category_id': cats['생활']}, cookie=user)
pay('스타벅스', 5600, '09:00')
pay('이마트 성수점', 42000, '10:00')
baemin = pay('우아한형제들', 23900, '19:02')
blue = pay('KICC-블루보틀성수', 6800, '15:40')
pay('알수없는상점123', 1000, '11:00')
abc = pay('에이비씨마트', 59000, '13:00')

ib = inbox()
assert all(x['ai'] is None for x in ib.values()), ib   # 아직 묻기 전
code, data = call('/api/ledger/inbox', cookie=user)
assert data['ai']['configured'] and data['ai']['on'] and data['ai']['memo'] and data['ai']['saved'] == 0, data['ai']

assert ledger_ai.run() == 2
assert len(asked) == 1
prompt = asked[0].split('가맹점:\n', 1)[1]    # 보낸 가게 목록 (앞은 설명·분류 목록)
# 보낸 것: 가게 이름과 지출 분류 이름뿐 (금액·카드·사람·알림 글은 안 보냄, 규칙·지난 기록이 있는 가게는 안 물음)
for m in ('우아한형제들', 'KICC-블루보틀성수', '알수없는상점123', '에이비씨마트'):
    assert m in prompt, m
for word in ('스타벅스', '이마트', '23,900', '23900', '삼성카드', '지*님', '누적', '급여'):
    assert word not in prompt, word
assert '식비, 카페' in asked[0] and '급여' not in asked[0]

ib = inbox()
assert ib['우아한형제들']['ai'] == {'category_id': cats['식비'], 'reason': '배달의민족 운영사 (음식 배달)', 'memo': '배달의민족'}, ib['우아한형제들']
assert ib['KICC-블루보틀성수']['ai']['category_id'] == cats['카페']
assert ib['알수없는상점123']['ai'] is None and ib['에이비씨마트']['ai'] is None        # 모름·없는 분류 이름은 추천 없음
assert ib['스타벅스']['ai'] is None and ib['스타벅스']['suggest']['category_id'] == cats['카페']
assert ib['이마트 성수점']['ai'] is None and ib['이마트 성수점']['category_id'] == cats['생활']

# 같은 가게는 다시 묻지 않음 (모름이었던 가게도 분류가 새로 생기기 전까지)
pay('우아한형제들', 15000, '20:10')
assert ledger_ai.run() == 0 and len(asked) == 1

# ---- 그대로 확정: AI 분류 + 메모 추천으로 기록, 추천대로 확정 수
code, data = call('/api/ledger/inbox', {'action': 'confirm', 'id': baemin}, cookie=user)
assert code == 200, data
entry = [e for e in call('/api/ledger/state', cookie=user)[1]['entries'] if e['amount'] == 23900][0]
assert entry['category_id'] == cats['식비'] and entry['memo'] == '배달의민족', entry

# 다른 분류로 확정: 사람이 고친 답 → 다음부터 그 분류 추천
call('/api/ledger/inbox', {'action': 'update', 'id': blue, 'category_id': cats['식비']}, cookie=user)
call('/api/ledger/inbox', {'action': 'confirm', 'id': blue}, cookie=user)
entry = [e for e in call('/api/ledger/state', cookie=user)[1]['entries'] if e['amount'] == 6800][0]
assert entry['category_id'] == cats['식비'] and entry['memo'] == '블루보틀 성수', entry
blue2 = pay('KICC-블루보틀성수', 7000, '16:00')
assert inbox()['KICC-블루보틀성수']['ai']['category_id'] == cats['식비']

# 가게 이름을 고치면 고친 이름이 메모 (AI 메모 대신)
call('/api/ledger/inbox', {'action': 'update', 'id': blue2, 'merchant': '블루보틀', 'category_id': cats['카페']}, cookie=user)
call('/api/ledger/inbox', {'action': 'confirm', 'id': blue2}, cookie=user)
entry = [e for e in call('/api/ledger/state', cookie=user)[1]['entries'] if e['amount'] == 7000][0]
assert entry['memo'] == '블루보틀' and entry['category_id'] == cats['카페'], entry

info = call('/api/ledger/inbox', cookie=user)[1]['ai']
assert info['saved'] == 2 and info['accepted'] == 1 and info['changed'] == 1 and info['today'] == 4, info
assert info['last']['error'] == '' and info['last']['model'] == 'gemini-test-flash' and info['last']['asked'] == 4, info

# ---- 모두 확정: AI 추천이 있는 결제도 (우아한형제들 두 번째), 추천 없는 것은 남음
call('/api/ledger/inbox', {'action': 'confirm_all'}, cookie=user)
left = inbox()
assert set(left) == {'알수없는상점123', '에이비씨마트'}, left

# ---- 분류를 새로 만들면 '모름'이었던 가게만 다시 물음 (이미 답이 있는 가게는 그대로)
code, data = call('/api/ledger/category', {'action': 'add', 'name': '패션', 'color': '#123456', 'kind': 'expense'}, cookie=user)
assert code == 200, data
ANSWERS['에이비씨마트'] = ('패션', '신발 가게', 'ABC마트')
# 같은 초에 만든 분류와 물은 때가 겹치지 않게 저장된 답의 물은 때를 앞으로
with storage._db() as conn, conn:
    conn.execute("UPDATE ledger_ai_guess SET asked_at = '2000-01-01 00:00:00'")
pay('우아한형제들', 9900, '21:00')
assert ledger_ai.run() == 1 and len(asked) == 2
listed = asked[1].split('가맹점:\n', 1)[1]
assert '에이비씨마트' in listed and '알수없는상점123' in listed and '우아한형제들' not in listed, listed
assert inbox()['에이비씨마트']['ai']['memo'] == 'ABC마트'

# ---- 관리자만 켜고 끔. 끄면 추천이 사라지고 묻지도 않음, 메모 추천만 끌 수도
assert call('/api/ledger/ai', {'action': 'set', 'on': False}, cookie=user)[0] == 403
assert call('/api/ledger/ai', {'action': 'set', 'on': 'no'}, cookie=admin)[0] == 400
code, data = call('/api/ledger/ai', {'action': 'set', 'memo': False}, cookie=admin)
assert code == 200 and data['ai']['on'] and not data['ai']['memo'], data
assert inbox()['에이비씨마트']['ai']['memo'] == ''
code, data = call('/api/ledger/ai', {'action': 'set', 'on': False}, cookie=admin)
assert not data['ai']['on'] and not data['ai']['memo']
assert all(x['ai'] is None for x in inbox().values())
pay('새로운가게', 3000, '22:00')
assert ledger_ai.run() == 0 and len(asked) == 2
call('/api/ledger/ai', {'action': 'set', 'on': True, 'memo': True}, cookie=admin)

# ---- 실패하면 상태에 남기고 FAIL_WAIT 동안 쉼
fail['on'] = True
assert ledger_ai.run() == 0 and len(asked) == 3
info = call('/api/ledger/inbox', cookie=user)[1]['ai']
assert '429' in info['last']['error'], info
assert ledger_ai.run() == 0 and len(asked) == 3     # 쉬는 중
fail['on'] = False
assert ledger_ai.run(force=True) == 0 and len(asked) == 4   # '새로운가게'는 모름 → 0
assert call('/api/ledger/inbox', cookie=user)[1]['ai']['last']['error'] == ''

# ---- 키가 없으면 꺼진 것과 같음
gemini.GEMINI_API_KEY = ''
gemini.configured = lambda: False
assert not call('/api/ledger/inbox', cookie=user)[1]['ai']['on']
assert ledger_ai.run(force=True) == 0 and len(asked) == 4

print('OK 가계부 AI 분류 추천')
