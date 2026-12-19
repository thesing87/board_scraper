"""가계부 자동 기록: 결제 알림 글 읽기(ledger_parse) → 연결 주소로 받기 → 확인 대기함 → 확정·버리기·고치기,
가게 이름 규칙(대기함에도 바로 적용), 취소 알림은 맞는 기록을 찾아 지움, 같은 알림 두 번·결제 아닌 알림·모르는 키"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import tempfile, threading, socket, json, urllib.request, urllib.error
from datetime import datetime
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', ADMIN_PASSWORD='Secr3t!', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, ledger
from ledger_parse import parse, rule_key, suggest_pattern, marked

# ==== 알림 글 읽기
NOW = datetime(2026, 11, 26, 9, 0)
CASES = [
    ('[삼성카드] 임*범님 11/25 12:41 5,600원 일시불 스타벅스 강남점 누적 412,300원', 5600, '스타벅스 강남점', '삼성카드', '2026-11-25', '12:41', False),
    ('[Web발신]\nKB국민카드1234승인\n임*범님\n13,900원 일시불\n11/24 21:03\n쿠팡이츠\n누적1,234,000원', 13900, '쿠팡이츠', 'KB국민카드', '2026-11-24', '21:03', False),
    ('신한카드(1234)승인 임*범 42,000원(일시불)11/23 19:20 이마트 성수점 누적512,000원', 42000, '이마트 성수점', '신한카드', '2026-11-23', '19:20', False),
    ('[현대카드] 승인취소 5,600원 스타벅스 강남점 11/25 13:02', 5600, '스타벅스 강남점', '현대카드', '2026-11-25', '13:02', True),
    ('하나카드 체크 3,000원 GS25 역삼점 12/30 08:10', 3000, 'GS25 역삼점', '하나카드', '2025-12-30', '08:10', False),   # 미래 날짜 → 지난해
]
for text, amount, merchant, card, day, hhmm, cancel in CASES:
    p = parse(text, NOW)
    assert p == {'amount': amount, 'merchant': merchant, 'card': card, 'used_on': day, 'time': hhmm, 'cancel': cancel}, (text, p)
# 원래 알림에 읽은 낱말 표시 (가계부 고치기 창의 '📩 알림'): 카드·취소·할부도, 누적 금액은 표시하지 않음, 결제 알림이 아니면 표시 없음
MARKS = [
    ('[삼성카드] 임*범님 11/25 12:41 5,600원 일시불 스타벅스 강남점 누적 412,300원',
     [['삼성카드', 'card'], ['11/25 12:41', 'when'], ['5,600원', 'amount'], ['스타벅스 강남점', 'merchant']]),
    ('[현대카드] 승인취소 5,600원 스타벅스 강남점 11/25 13:02',
     [['현대카드', 'card'], ['취소', 'cancel'], ['5,600원', 'amount'], ['스타벅스 강남점', 'merchant'], ['11/25 13:02', 'when']]),
    ('삼성1234승인 홍*동\r\n12,000원 할부 3개월\n12/17 10:20 삼성전자(주)\n누적100,000원',
     [['삼성', 'card'], ['12,000원', 'amount'], ['3개월', 'installments'], ['12/17 10:20', 'when'], ['삼성전자', 'merchant']]),
    ('배터리가 부족합니다', []),
]
for text, want in MARKS:
    got = marked(text, NOW)
    assert ''.join(t for t, _ in got['parts']) == text.replace('\r\n', '\n'), got
    assert [p for p in got['parts'] if p[1]] == want, (text, got['parts'])
assert marked('', NOW) == {'parsed': None, 'parts': [['', None]]}
# 가게 이름이 잘못 읽히던 실제 알림 모양: 이름표('사용처')의 '사용'을 지움, '￦'이 남음, 'OO에서 결제', '입출금'의 '입'이 남음, 앞의 '주식회사'
MERCHANTS = [
    ('하나카드\n[Web발신] 금액 100,000원\n카드 하나1*2*\n손님명 홍*동\n거래종류 신용\n거래구분 일시불\n사용처 지자체세입금(네이\n거래시간 11/25 14:27\n누적금액 100,000원', '지자체세입금(네이'),
    ('e hi-pass 사용 알림\n인카페이먼트 e hi-pass 통행료 ￦2,500원 결제', '인카페이먼트 e hi-pass 통행료'),
    ('14,500원 결제 완료\n삼성월렛 포인트 7,706원을 사용하여 주식회사 케이에프씨코리아에서 결제했어요.', '케이에프씨코리아'),
    ('200,000원 토뱅 홍길동 입출금(1234)\r\n11.23 21:16 잔액  10,000원', '토뱅 홍길동'),
    ('삼성카드\n삼성가족1234승인 홍*동\n149,328원 일시불\n11/24 11:22 주식회사파밀레모\n누적500,000원', '파밀레모'),
    # 삼성 가족카드: 가게 이름이 짧으면 '삼성가족1234승인'에서 남은 '가족1234'가 가게로 읽히던 것
    ('삼성가족1234승인 홍*동\n12,000원 일시불\n11/24 11:22 쿠팡\n누적500,000원', '쿠팡'),
    ('[Web발신]\n삼성가족1234승인 홍*동\n4,800원 일시불\n11/24 11:22 GS25\n누적500,000원', 'GS25'),
    ('삼성카드\n삼성가족카드 1234 승인\n홍*동\n6,500원 일시불\n11/24 11:22 스타벅스\n누적500,000원', '스타벅스'),
    ('삼성가족카드승인 홍*동 6,500원 일시불 11/24 11:22 스타벅스 누적500,000원', '스타벅스'),
    ('[삼성카드] 가족카드 승인 안내\n홍*동님 11/24 11:22 6,500원 일시불 스타벅스', '스타벅스'),
    ('[삼성카드] 이용처 : 스타벅스 강남점\n결제금액 : 5,600원', '스타벅스 강남점'),
    # 가게 이름 앞의 카드사 이름까지 지워 '전자'만 남던 것
    ('삼성1234승인 홍*동\n12,000원 일시불\n12/17 10:20 삼성전자(주)\n누적100,000원', '삼성전자'),
    ('[삼성카드] 12/17 10:20 12,000원 일시불 삼성전자(주)', '삼성전자'),
    ('[삼성카드]1234승인 홍*동 12,000원 일시불 12/17 10:20 삼성디지털프라자 누적100,000원', '삼성디지털프라자'),
    # 메모에 군더더기가 붙던 것: 네이버페이('에서'와 '결제' 사이 금액, 보이지 않는 글자), 온누리상품권('이름님, '), 삼성 ' / 신용 / 누적이용금액',
    # 계좌 번호, 가게 이름 속 카드사 낱말('현대'·'국민'을 카드로 알고 지움)
    ('‎네이버페이\n‎미림식당에서 25,000원 결제되었습니다. (결제 수단: 카드 간편결제)', '미림식당'),
    ('‎네이버페이\n‎우리동네 국민상회 달성공원역점에서 6,800원 결제되었습니다. (결제 수단: 카드 간편결제)', '우리동네 국민상회 달성공원역점'),
    ('‎네이버페이\n‎투썸플레이스 경주감포항점에서 39,500원 결제 취소되었습니다. (환불 수단: 카드 간편결제)', '투썸플레이스 경주감포항점'),
    ('[디지털온누리상품권]\n홍길동님, 수평적관계에서 4,300원이 결제되었습니다.\n\n결제유형 : 카드결제\n결제 후 잔액 : 258,020원', '수평적관계'),
    ('(결제) 35,000원\n투썸플레이스경주감포항점 / 신용(일시불,5*2*) / 11.28 13:53 / 누적이용금액 998,812원', '투썸플레이스경주감포항점'),
    ('(결제취소) -39,500원\n푸른바다회센타 / 신용(일시불,5*2*) / 11.28 13:52 / 누적이용금액 963,812원', '푸른바다회센타'),
    ('입출금 알림\n농협 출금36,299원\n11/30 17:12 302-****-7906-81 토뱅 홍길동 잔액0원', '토뱅 홍길동'),
    ('1,300원 결제 완료\n씨유 현대하이웨이셀프점', '씨유 현대하이웨이셀프점'),
    # 삼성카드 자동결제: '자동결제 12/14접수' 줄이 가게 '자동 접수'로 읽히던 것
    ('[삼성카드]1655\n자동결제 12/14접수\nSK통신료(297906)\n73,340원', 'SK통신료'),
    # 현대카드: 받는 사람 이름('임기범 님')과 카드 종류('현대 네이버')가 가게 이름에 섞이던 것 — 날짜·시각 뒤 ~ 누적 앞이 가게
    ('현대카드 임기범 님, 현대 네이버 승인 2,000원 일시불, 11/16 8:31 발트페이먼츠 누적404,790원', '발트페이먼츠'),
    ('현대카드 홍길동 님, 현대 M 승인 12,000원 일시불, 11/16 12:05 스타벅스 강남점', '스타벅스 강남점'),
    # 가리지 않은 이름도 지움 (다른 알림)
    ('[Web발신]\nKB국민카드1234승인\n홍길동 님\n13,900원 일시불\n11/24 21:03\n쿠팡이츠', '쿠팡이츠'),
]
for text, merchant in MERCHANTS:
    p = parse(text, NOW)
    assert p and p['merchant'] == merchant, (text, p)
# 취소 금액 앞의 '-'는 그대로 금액, 길게 쓴 '누적이용금액'은 금액이 아님
p = parse('(결제취소) -39,500원\n푸른바다회센타 / 신용(일시불,5*2*) / 11.28 13:52 / 누적이용금액 963,812원', NOW)
assert (p['amount'], p['cancel']) == (39500, True), p
assert parse('[신한카드] 승인 누적이용금액 963,812원', NOW) is None
# 금액·결제 낱말이 있어도 결제 알림이 아닌 것 (대기함에 넣지 않음)
NOT_PAYMENTS = [
    '(광고) 한화리조트 윈터 바우처 LIVE\n객실 1박+워터파크 → 209,000원 부터~\n√ 제휴카드 7% 추가 할인',                     # 광고
    '[경주 STAY 409 예약 확정 안내]\n' + '예약 결제 금액은 기준 인원에 대한 요금입니다. 초과 시 1인당 30,000원의 추가 요금이 발생합니다.\n' * 7,  # 긴 안내문
    '정기결제 완료\n이용 중인 <CU 할인> 상품의 정기결제가 완료되어 새로운 이용 기간이 시작돼요.\n\n- 결제 금액: 0원 (-4,900원 할인)',  # 0원
    '캐치테이블\n방문할 수 없다면 오늘(23:59)까지 취소해주세요.\n[선택 카드] : 하나(1*2*)\n[취소 수수료] : 최대 300,000원까지 발생',  # 취소 안내
    '입출금 알림\n농협 입금1,600,000원\n11/24 11:23 302-****-1234-56 홍길동 잔액1,600,000원',                                   # 입금
    '입금\n500,000원 홍길동 입출금(1234)\r\n11.23 18:44 잔액  500,000원',
    '결제일 출금내역 안내\n홍*동 님 11월 23일 결제대금 754,433원이 출금되었습니다.',                                              # 카드 대금
    '[삼성카드]홍*동님 11월 결제금액 976,118원 11/23출금완료',
    'MG새마을금고\n[출금] 754,433원 1234-5678-****-2 잔액 37,190원 11/23 21:51 하나카드',
    '545,743원 삼성카드 입출금(1234)\r\n11.23 20:14 잔액  10,000원',
    '[삼성카드] 할인내역 안내\n1,493원 할인! 받은 혜택을 확인해 보세요.\n- 이용처 : 스타벅스\n- 결제금액 : 149,328원',            # 할인 안내
    '[삼성카드] 122원 할인! SFC 전용 혜택 안내\n홍*동님,\nez멤버스 SFC결제일할인 혜택을 받았어요.\n- 이용처 : GS25역삼\n- 결제금액 : 6,100원',  # 결제일 할인
    'SSG닷컴\n장보기 지원금 소멸 안내\n■ 소멸 예정 금액 : 5,000원\n■ 사용 기한 : 2026년 11월 26일',                                # 적립금 소멸
    '엄마\n103,910원을 보냈어요. 송금 받기 전까지 보낸 분은 내역 상세화면에서 취소할 수 있어요.',                                  # 송금 ('취소할 수'는 취소 아님)
]
for text in NOT_PAYMENTS:
    assert parse(text, NOW) is None, (text, parse(text, NOW))
# 체크카드 출금 알림은 그대로 (카드사 이름 뒤에 '카드'가 없는 은행 알림)
assert parse('[하나은행] 출금 5,000원 스타벅스 11/25 12:00', NOW)['merchant'] == '스타벅스'
assert parse('KB국민카드 체크 출금 4,500원 GS25 11/25 12:00', NOW)['amount'] == 4500
assert parse('오늘 날씨 맑음', NOW) is None and parse('카카오톡: 내일 3,000원 갚을게', NOW) is None and parse('', NOW) is None
assert parse('[삼성카드] 결제 예정 금액 안내 누적 412,300원', NOW) is None   # 누적 금액뿐
assert rule_key('(주)스타 벅스') == '스타벅스' and suggest_pattern('스타벅스 강남점') == '스타벅스' and suggest_pattern('쿠팡이츠') == '쿠팡이츠'

# ==== 서버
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

# 로그인 없으면 거절, 처음엔 비어 있고 연결 주소 없음
assert call('/api/ledger/inbox')[0] == 401 and call('/api/ledger/hook-key', {'action': 'create'})[0] == 401
code, ib = call('/api/ledger/inbox', cookie=user)
assert code == 200 and ib['items'] == [] and ib['rules'] == [] and ib['hook'] is None and ib['hook_base'].endswith('/api/ledger/hook/'), ib

# ---- 연결 주소 만들기 (주소는 이때만), 받기
code, data = call('/api/ledger/hook-key', {'action': 'create'}, cookie=user)
assert code == 200 and data['url'].startswith(ib['hook_base']) and data['hook']['hint'] == data['url'][-4:] and data['hook']['last_used'] is None
hook = data['url'][len(BASE):]
assert call('/api/ledger/inbox', cookie=user)[1]['hook']['hint'] == data['hook']['hint']

today = datetime.now()
md = f'{today.month}/{today.day}'
pay = f'[삼성카드] 지*님 {md} 12:41 5,600원 일시불 스타벅스 강남점 누적 412,300원'
code, reply = call(hook, raw=pay, ctype='text/plain')
assert code == 200 and reply['success'] and reply['result'] == 'saved' and reply['item']['amount'] == 5600, reply
assert call(hook, raw=pay, ctype='text/plain')[1]['result'] == 'duplicate'                          # 같은 알림 또
assert call(hook, raw='배터리가 부족합니다', ctype='text/plain')[1]['result'] == 'ignored'
# 넣으면 넣은 내용도 답함 (앱의 '금액 인식 알림'), 넣지 않았으면 없음
reply = call(hook, {'text': f'KB국민카드 승인 13,900원 {md} 21:03 쿠팡이츠'})[1]                         # JSON 본문
assert reply['result'] == 'saved' and reply['item'] == {'inbox_id': reply['item']['inbox_id'], 'amount': 13900, 'merchant': '쿠팡이츠', 'card': reply['item']['card'],
                                                        'cancel': False, 'category': None}, reply
assert reply['item']['card'] and 'item' not in call(hook, raw=pay, ctype='text/plain')[1]
assert call(hook, raw='text=' + urllib.request.quote(f'신한카드 승인 42,000원 {md} 19:20 이마트 성수점'),
            ctype='application/x-www-form-urlencoded')[1]['result'] == 'saved'                       # 폼 본문
assert call('/api/ledger/hook/wrongkey', raw=pay, ctype='text/plain')[0] == 404
web_server._clear_auth_failures('127.0.0.1')

code, ib = call('/api/ledger/inbox', cookie=user)
assert [x['merchant'] for x in ib['items']] == ['쿠팡이츠', '이마트 성수점', '스타벅스 강남점'], ib['items']   # 시각 늦은 순
assert all(x['category_id'] is None and not x['cancel'] for x in ib['items'])
assert ib['hook']['last_status'] == 'saved' and ib['hook']['last_used']
assert call('/api/ledger/inbox', cookie=admin)[1]['items'] == []        # 남의 대기함은 안 보임
star, emart, coupang = (next(x['id'] for x in ib['items'] if x['merchant'] == m) for m in ('스타벅스 강남점', '이마트 성수점', '쿠팡이츠'))

cats = {c['name']: c['id'] for c in call('/api/ledger/state', cookie=user)[1]['categories']}
# 분류 없이 확정은 안 됨, 남의 알림은 못 건드림
assert call('/api/ledger/inbox', {'action': 'confirm', 'id': star}, cookie=user)[0] == 400
assert call('/api/ledger/inbox', {'action': 'discard', 'id': star}, cookie=admin)[0] == 400
assert call('/api/ledger/inbox', {'action': 'confirm_all'}, cookie=user)[1]['confirmed'] == 0

# ---- 규칙: 넣으면 대기함의 분류 없는 결제에 바로 적용, 같은 글자는 덮어씀
code, data = call('/api/ledger/rule', {'action': 'add', 'pattern': '스타벅스', 'category_id': cats['식비']}, cookie=user)
assert code == 200 and next(x for x in data['items'] if x['id'] == star)['category_id'] == cats['식비']
code, data = call('/api/ledger/rule', {'action': 'add', 'pattern': '스타 벅스', 'category_id': cats['카페']}, cookie=user)
assert [(r['pattern'], r['category_id']) for r in data['rules']] == [('스타벅스', cats['카페'])], data['rules']
assert next(x for x in data['items'] if x['id'] == star)['category_id'] == cats['식비']                # 이미 정해진 건 그대로
assert call('/api/ledger/rule', {'action': 'add', 'pattern': '스', 'category_id': cats['카페']}, cookie=user)[0] == 400
assert call('/api/ledger/rule', {'action': 'add', 'pattern': '이마트', 'category_id': 99999}, cookie=user)[0] == 400

# ---- 고치기 (분류·금액·가게·날짜), 잘못된 값은 거절
code, data = call('/api/ledger/inbox', {'action': 'update', 'id': coupang, 'category_id': cats['식비'], 'amount': 14900, 'merchant': '  쿠팡이츠   치킨 '}, cookie=user)
x = next(x for x in data['items'] if x['id'] == coupang)
assert code == 200 and (x['amount'], x['merchant'], x['category_id']) == (14900, '쿠팡이츠 치킨', cats['식비'])
assert call('/api/ledger/inbox', {'action': 'update', 'id': coupang, 'amount': 0}, cookie=user)[0] == 400
assert call('/api/ledger/inbox', {'action': 'update', 'id': coupang, 'used_on': '2026-13-01'}, cookie=user)[0] == 400

# ---- 하나 확정 → 기록(메모는 가게 이름), 버리기, 모두 확정
assert 'discarded' not in data and 'state' not in data            # 고치기 답은 작게 (버린 알림·화면 기록 없이)
# 확정에 지금 화면(view)을 주면 그 화면의 기록도 함께 (확정 뒤 화면을 따로 다시 받지 않게)
code, data = call('/api/ledger/inbox', {'action': 'confirm', 'id': star, 'view': {'month': today.strftime('%Y-%m')}}, cookie=user)
assert code == 200 and 'discarded' not in data and star not in [x['id'] for x in data['items']]
assert data['state']['month'] == today.strftime('%Y-%m') and any(e['memo'] == '스타벅스 강남점' for e in data['state']['entries']), data['state']
# 확정한 기록에 원래 알림이 남아 고치기 창(수정 이력과 함께)에서 보임: 쓴 사람·관리자만, 다른 사람은 빈 목록
star_entry = next(e['id'] for e in data['state']['entries'] if e['memo'] == '스타벅스 강남점')
code, h = call(f'/api/ledger/history?entry={star_entry}', cookie=user)
assert code == 200 and [n['raw'] for n in h['notices']] == [pay] and h['notices'][0]['source'] and h['notices'][0]['received_at'], h
assert h['notices'][0]['base'] is True
assert call(f'/api/ledger/history?entry={star_entry}', cookie=admin)[1]['notices'][0]['raw'] == pay
assert ledger.entry_notices({'id': -1, 'admin': False}, star_entry) == [] and ledger.entry_notices({'id': -1, 'admin': False}, 99999) == []
assert call('/api/ledger/history?entry=x', cookie=user)[1]['notices'] == []
# 버리기는 30일 동안 보관: 대기함에서 빠지고 버린 알림(discarded)에, 되살리면 대기함으로, 남의 것·대기 중인 것은 되살릴 수 없음
code, data = call('/api/ledger/inbox', {'action': 'discard', 'id': emart}, cookie=user)
assert code == 200 and emart not in [x['id'] for x in data['items']] and [x['id'] for x in data['discarded']] == [emart], data
assert data['discarded'][0]['merchant'] == '이마트 성수점' and data['discarded'][0]['discarded_at']
assert '이마트' in data['discarded'][0]['raw'] and len(data['discarded'][0]['raw']) <= 300   # 앱의 '이런 알림 안 받기'용 원래 글
assert call('/api/ledger/inbox', {'action': 'confirm', 'id': emart}, cookie=user)[0] == 400                  # 버린 것은 확정 못 함
assert call('/api/ledger/inbox', {'action': 'restore', 'id': emart}, cookie=admin)[0] == 400                 # 남의 것
assert call('/api/ledger/inbox', {'action': 'restore', 'id': coupang}, cookie=user)[0] == 400                # 대기 중인 것
assert call('/api/ledger/inbox', cookie=user)[1]['discarded'][0]['id'] == emart                               # 대기함을 열 때도 함께
code, data = call('/api/ledger/inbox', {'action': 'restore', 'id': emart}, cookie=user)
assert code == 200 and emart in [x['id'] for x in data['items']] and data['discarded'] == [], data
assert call('/api/ledger/inbox', {'action': 'discard', 'id': emart}, cookie=user)[0] == 200
# 30일 지난 버린 알림은 저절로 지워짐
with storage._db() as conn, conn:
    conn.execute("UPDATE ledger_inbox SET discarded_at = datetime('now', 'localtime', '-31 days') WHERE id = ?", (emart,))
assert call('/api/ledger/inbox', cookie=user)[1]['discarded'] == []
with storage._db() as conn:
    assert not conn.execute("SELECT 1 FROM ledger_inbox WHERE id = ?", (emart,)).fetchone()
code, data = call('/api/ledger/inbox', {'action': 'confirm_all'}, cookie=user)
assert code == 200 and data['confirmed'] == 1 and data['items'] == []
month = today.strftime('%Y-%m')
entries = call(f'/api/ledger/state?month={month}', cookie=user)[1]['entries']
assert sorted((e['amount'], e['memo'], e['category_id'], e['user_id']) for e in entries) == \
    sorted([(5600, '스타벅스 강남점', cats['식비'], jieun), (14900, '쿠팡이츠 치킨', cats['식비'], jieun)]), entries

# ---- 새 규칙은 다음 알림부터 바로 분류됨
assert call(hook, raw=f'[삼성카드] {md} 08:05 4,500원 일시불 스타벅스 역삼점', ctype='text/plain')[1]['result'] == 'saved'
item = call('/api/ledger/inbox', cookie=user)[1]['items'][0]
assert item['category_id'] == cats['카페'], item
call('/api/ledger/inbox', {'action': 'discard', 'id': item['id']}, cookie=user)

# ---- 취소: 같은 금액·가게의 기록을 찾아 확정하면 지움, 못 찾으면 알림만 지움
assert call(hook, raw=f'[현대카드] 승인취소 5,600원 스타벅스 강남점 {md} 13:02', ctype='text/plain')[1]['result'] == 'saved'
assert call(hook, raw=f'[현대카드] 승인취소 77,000원 어딘가 {md} 13:05', ctype='text/plain')[1]['result'] == 'saved'
items = call('/api/ledger/inbox', cookie=user)[1]['items']
found = next(x for x in items if x['amount'] == 5600)
lost = next(x for x in items if x['amount'] == 77000)
assert found['cancel'] and found['match'] and found['category_id'] is None and lost['cancel'] and lost['match'] is None, items
code, data = call('/api/ledger/inbox', {'action': 'confirm_all'}, cookie=user)
assert data['confirmed'] == 1 and [x['id'] for x in data['items']] == [lost['id']]                  # 못 찾은 취소는 남음
entries = call(f'/api/ledger/state?month={month}', cookie=user)[1]['entries']
assert [e['memo'] for e in entries] == ['쿠팡이츠 치킨'], entries
assert call('/api/ledger/inbox', {'action': 'confirm', 'id': lost['id']}, cookie=user)[1]['items'] == []

# ---- 지난 기록으로 분류 추천: 규칙이 없으면 같은 가게(띄어쓰기 무시)로 가장 많이 쓴 지출 분류, 그대로 확정하면 그 분류로
assert call(hook, raw=f'[신한카드] 승인 18,000원 {md} 19:00 쿠팡이츠 치킨', ctype='text/plain')[1]['result'] == 'saved'
assert call(hook, raw=f'[신한카드] 승인 9,000원 {md} 19:30 처음보는가게', ctype='text/plain')[1]['result'] == 'saved'
items = call('/api/ledger/inbox', cookie=user)[1]['items']
chicken = next(x for x in items if x['amount'] == 18000)
assert chicken['category_id'] is None and chicken['suggest'] == {'category_id': cats['식비'], 'count': 1, 'memo': '쿠팡이츠 치킨'}, chicken
assert next(x for x in items if x['amount'] == 9000)['suggest'] is None
for _ in range(2):   # 쇼핑으로 두 번 더 쓰면 쇼핑이 추천 (띄어쓰기가 달라도 같은 가게)
    assert call('/api/ledger/entry', {'action': 'add', 'amount': 1000, 'used_on': today.strftime('%Y-%m-%d'),
                                      'category_id': cats['쇼핑'], 'memo': '쿠팡이츠치킨'}, cookie=user)[0] == 200
chicken = next(x for x in call('/api/ledger/inbox', cookie=user)[1]['items'] if x['amount'] == 18000)
assert chicken['suggest'] == {'category_id': cats['쇼핑'], 'count': 2, 'memo': '쿠팡이츠치킨'}, chicken
code, data = call('/api/ledger/inbox', {'action': 'confirm_all'}, cookie=user)
assert data['confirmed'] == 1 and [x['amount'] for x in data['items']] == [9000], data   # 추천 없는 것은 남음
entries = call(f'/api/ledger/state?month={month}', cookie=user)[1]['entries']
assert any(e['amount'] == 18000 and e['category_id'] == cats['쇼핑'] for e in entries), entries
assert call('/api/ledger/inbox', {'action': 'confirm', 'id': data['items'][0]['id']}, cookie=user)[0] == 400   # 분류 없으면 거절
call('/api/ledger/inbox', {'action': 'discard', 'id': data['items'][0]['id']}, cookie=user)

# ---- 같은 결제 묶기: 네이버페이·카드사처럼 다른 곳에서 같은 금액이 5분 안에 오면 한 줄로 (카드사 내용 우선)
NPAY = '\u200e네이버페이\n\u200e투썸플레이스 경주감포항점에서 39,500원 결제되었습니다. (결제 수단: 카드 간편결제)'
SAMSUNG = f'(결제) 39,500원\n투썸플레이스경주감포항점 / 신용(일시불,5*2*) / {today.month}.{today.day} 13:50 / 누적이용금액 1,003,312원'
reply = call(hook, raw=NPAY, ctype='text/plain')[1]                                   # 네이버페이가 먼저
assert reply['result'] == 'saved' and reply['item']['merchant'] == '투썸플레이스 경주감포항점', reply
twosome = reply['item']['inbox_id']
# 먼저 분류를 고르고 가게 이름을 고쳐 둠 → 카드사 알림이 와도 그대로
call('/api/ledger/inbox', {'action': 'update', 'id': twosome, 'category_id': cats['카페']}, cookie=user)
reply = call(hook, {'text': SAMSUNG, 'app': '삼성카드'})[1]
assert reply['result'] == 'merged' and reply['item']['inbox_id'] == twosome, reply
assert (reply['item']['card'], reply['item']['merchant'], reply['item']['category']) == ('삼성카드', '투썸플레이스경주감포항점', '카페'), reply
assert reply['item']['merged'] == ['네이버페이'] and reply['item']['sources'] == ['네이버페이', '삼성카드'], reply
items = call('/api/ledger/inbox', cookie=user)[1]['items']
x = next(i for i in items if i['amount'] == 39500)
assert len([i for i in items if i['amount'] == 39500]) == 1 and x['id'] == twosome and x['used_time'] == '13:50', items
assert x['merged'] == ['네이버페이'] and [(n['source'], n['base']) for n in x['notices']] == [('네이버페이', False), ('삼성카드', True)], x
assert x['notices'][0]['raw'] == NPAY and len(x['notices'][1]['time']) == 8
samsung_id = x['notices'][1]['id']
# 묶인 알림은 따로 확정·버리기 못 함
assert call('/api/ledger/inbox', {'action': 'confirm', 'id': samsung_id}, cookie=user)[0] == 400
# 같은 곳에서 같은 금액이 또 오면 따로 (커피 두 잔 따로 결제), 결제·취소가 다르면 따로
assert call(hook, {'text': SAMSUNG.replace('13:50', '13:51'), 'app': '삼성카드'})[1]['result'] == 'saved'
assert call(hook, raw=NPAY.replace('결제되었습니다', '결제 취소되었습니다'), ctype='text/plain')[1]['result'] == 'saved'
items = call('/api/ledger/inbox', cookie=user)[1]['items']
assert len([i for i in items if i['amount'] == 39500]) == 3, items
for i in items:
    if i['amount'] == 39500 and i['id'] != twosome:
        call('/api/ledger/inbox', {'action': 'discard', 'id': i['id']}, cookie=user)
# '이 내용으로': 네이버페이 내용으로 바꿨다가 다시 카드사로
data = call('/api/ledger/inbox', {'action': 'use', 'id': twosome, 'notice': twosome}, cookie=user)[1]
x = next(i for i in data['items'] if i['id'] == twosome)
assert (x['merchant'], x['card'], x['category_id']) == ('투썸플레이스 경주감포항점', '', cats['카페']) and x['notices'][0]['base'], x
data = call('/api/ledger/inbox', {'action': 'use', 'id': twosome, 'notice': samsung_id}, cookie=user)[1]
x = next(i for i in data['items'] if i['id'] == twosome)
assert (x['merchant'], x['card'], x['merged']) == ('투썸플레이스경주감포항점', '삼성카드', ['네이버페이']), x
assert call('/api/ledger/inbox', {'action': 'use', 'id': twosome, 'notice': 99999}, cookie=user)[0] == 400
# 따로 나누기: 카드사 알림이 제 줄로, 대표는 네이버페이 내용으로 돌아감. 되돌리기(merge base)로 다시 묶음
data = call('/api/ledger/inbox', {'action': 'split', 'id': samsung_id}, cookie=user)[1]
mine = sorted((i['id'], i['merchant'], i['card'], i['merged']) for i in data['items'] if i['amount'] == 39500)
assert mine == [(twosome, '투썸플레이스 경주감포항점', '', []), (samsung_id, '투썸플레이스경주감포항점', '삼성카드', [])], mine
assert call('/api/ledger/inbox', {'action': 'split', 'id': samsung_id}, cookie=user)[0] == 400                # 이미 나눔
assert call('/api/ledger/inbox', {'action': 'merge', 'id': samsung_id, 'into': samsung_id}, cookie=user)[0] == 400
data = call('/api/ledger/inbox', {'action': 'merge', 'id': samsung_id, 'into': twosome, 'base': True}, cookie=user)[1]
x = [i for i in data['items'] if i['amount'] == 39500]
assert len(x) == 1 and (x[0]['card'], x[0]['merged']) == ('삼성카드', ['네이버페이']), x
# 줄의 대표 알림(먼저 온 네이버페이)을 나누면 카드사 알림이 줄을 이어받음 (고른 분류·카드사 내용 그대로), 네이버페이는 제 내용으로
data = call('/api/ledger/inbox', {'action': 'split', 'id': twosome}, cookie=user)[1]
mine = {i['id']: i for i in data['items'] if i['amount'] == 39500}
assert set(mine) == {twosome, samsung_id}, mine
assert (mine[samsung_id]['card'], mine[samsung_id]['merchant'], mine[samsung_id]['category_id'], mine[samsung_id]['merged']) ==     ('삼성카드', '투썸플레이스경주감포항점', cats['카페'], []), mine
assert (mine[twosome]['card'], mine[twosome]['merchant'], mine[twosome]['category_id']) == ('', '투썸플레이스 경주감포항점', None), mine
data = call('/api/ledger/inbox', {'action': 'merge', 'id': twosome, 'into': samsung_id}, cookie=user)[1]
x = [i for i in data['items'] if i['amount'] == 39500]
assert len(x) == 1 and x[0]['id'] == samsung_id and x[0]['merged'] == ['네이버페이'] and x[0]['notices'][1]['base'], x
twosome, samsung_id = samsung_id, twosome      # 이제 카드사 알림이 줄의 대표
# 버리기·되살리기는 묶인 알림도 함께, 버린 알림 목록에는 한 줄
data = call('/api/ledger/inbox', {'action': 'discard', 'id': twosome}, cookie=user)[1]
assert twosome in [d['id'] for d in data['discarded']] and samsung_id not in [d['id'] for d in data['discarded']] and not any(i['amount'] == 39500 for i in data['items']), data
reply = call(hook, raw=NPAY.replace('결제 수단', '결제수단'), ctype='text/plain')[1]                     # 버린 결제와는 묶지 않음
assert reply['result'] == 'saved', reply
call('/api/ledger/inbox', {'action': 'discard', 'id': reply['item']['inbox_id']}, cookie=user)
data = call('/api/ledger/inbox', {'action': 'restore', 'id': twosome}, cookie=user)[1]
assert next(i for i in data['items'] if i['id'] == twosome)['merged'] == ['네이버페이']
# 확정하면 기록은 하나, 묶인 알림도 대기함에서 사라짐
before = len(call(f'/api/ledger/state?month={month}', cookie=user)[1]['entries'])
data = call('/api/ledger/inbox', {'action': 'confirm', 'id': twosome}, cookie=user)[1]
entries = call(f'/api/ledger/state?month={month}', cookie=user)[1]['entries']
assert len(entries) == before + 1 and any(e['amount'] == 39500 and e['memo'] == '투썸플레이스경주감포항점' for e in entries), entries
with storage._db() as conn:
    assert not conn.execute("SELECT 1 FROM ledger_inbox WHERE id = ? OR merged_into = ?", (twosome, twosome)).fetchone()
# 묶인 결제는 원래 알림 둘 다 (받은 순), 기록을 지우면 함께 지워짐
entry = next(e['id'] for e in entries if e['amount'] == 39500 and e['memo'] == '투썸플레이스경주감포항점')
notices = call(f'/api/ledger/history?entry={entry}', cookie=user)[1]['notices']
assert [(n['source'], n['raw']) for n in notices] == [('네이버페이', NPAY), ('삼성카드', SAMSUNG)], notices
assert [n['base'] for n in notices] == [False, True], notices          # 기록 내용은 카드사 알림에서 (대기함의 '이 내용으로')
# 읽은 낱말 표시: 조각을 이으면 원래 글(보이지 않는 글자는 뺌), 금액·가게·날짜를 어디서 읽었는지
assert ''.join(t for t, _ in notices[0]['parts']) == NPAY.replace('\u200e', '')
assert [p for p in notices[0]['parts'] if p[1]] == [['투썸플레이스 경주감포항점', 'merchant'], ['39,500원', 'amount']], notices[0]['parts']
assert [p for p in notices[1]['parts'] if p[1]] == [['39,500원', 'amount'], ['투썸플레이스경주감포항점', 'merchant'],
                                                     [f'{today.month}.{today.day} 13:50', 'when']], notices[1]['parts']
# 확정한 뒤 다시 고르기 ('이 내용으로'): 직접 고친 메모도 그 알림의 가게 이름으로, 카드 탭 결제도 그 알림 글 그대로, 수정 이력에 남음
def card_pay():
    with storage._db() as conn:
        return dict(conn.execute("SELECT merchant, card, used_on, used_time FROM card_payments WHERE inbox_id = ?", (twosome,)).fetchone())
assert card_pay()['card'] == '삼성카드' and card_pay()['used_time'] == '13:50', card_pay()
e0 = next(e for e in entries if e['id'] == entry)
assert call('/api/ledger/entry', {'action': 'edit', 'id': entry, 'amount': 39500, 'used_on': e0['used_on'], 'category_id': e0['category_id'],
                                  'memo': '커피'}, cookie=user)[0] == 200
code, data = call('/api/ledger/entry', {'action': 'use_notice', 'id': entry, 'notice': notices[0]['id']}, cookie=user)
assert code == 200 and data['memo'] != '커피' and rule_key(data['memo']) == rule_key('투썸플레이스 경주감포항점') and data['used_on'] == e0['used_on'], data
h = call(f'/api/ledger/history?entry={entry}', cookie=user)[1]
assert [n['base'] for n in h['notices']] == [True, False] and h['history'][0]['after']['memo'] == data['memo'], h
assert card_pay()['merchant'] == '투썸플레이스 경주감포항점' and card_pay()['card'] != '삼성카드', card_pay()      # 네이버페이 알림엔 카드 이름이 없음
code, data = call('/api/ledger/entry', {'action': 'use_notice', 'id': entry, 'notice': notices[1]['id']}, cookie=user)   # 다시 카드사로
assert code == 200 and card_pay() == {'merchant': '투썸플레이스경주감포항점', 'card': '삼성카드', 'used_on': e0['used_on'], 'used_time': '13:50'}, card_pay()
assert [n['base'] for n in call(f'/api/ledger/history?entry={entry}', cookie=user)[1]['notices']] == [False, True]
# 남의 기록·다른 기록의 알림·잘못된 요청은 거절
assert call('/api/ledger/entry', {'action': 'use_notice', 'id': entry, 'notice': 99999}, cookie=user)[0] == 400
assert call('/api/ledger/entry', {'action': 'use_notice', 'id': entry, 'notice': 'x'}, cookie=user)[0] == 400
try:
    ledger.use_entry_notice({'id': -1, 'admin': False}, entry, notices[0]['id'])
    raise AssertionError('남의 기록을 바꿈')
except ledger.LedgerError:
    pass
ledger.delete_entry({'id': jieun, 'admin': False}, entry)
with storage._db() as conn:
    assert not conn.execute("SELECT 1 FROM ledger_entry_notices WHERE entry_id = ?", (entry,)).fetchone()
# 카드사가 먼저 오면 카드사 내용 그대로, 세 곳이면 다른 둘 모두. 5분 넘게 지나면 묶지 않음
assert call(hook, raw=f'[신한카드] 승인 4,300원 {md} 12:02 수평적관계', ctype='text/plain')[1]['result'] == 'saved'
assert call(hook, raw='[디지털온누리상품권]\n지은님, 수평적관계에서 4,300원이 결제되었습니다.', ctype='text/plain')[1]['result'] == 'merged'
reply = call(hook, raw='\u200e네이버페이\n\u200e수평적관계에서 4,300원 결제되었습니다.', ctype='text/plain')[1]
assert reply['result'] == 'merged' and reply['item']['card'] == '신한카드' and reply['item']['merged'] == ['온누리상품권', '네이버페이'], reply
x = next(i for i in call('/api/ledger/inbox', cookie=user)[1]['items'] if i['amount'] == 4300)
call('/api/ledger/inbox', {'action': 'discard', 'id': x['id']}, cookie=user)
assert call(hook, raw=f'[신한카드] 승인 7,700원 {md} 12:10 늦은가게', ctype='text/plain')[1]['result'] == 'saved'
with storage._db() as conn, conn:
    conn.execute("UPDATE ledger_inbox SET created_at = datetime(created_at, '-6 minutes') WHERE amount = 7700")
reply = call(hook, raw='\u200e네이버페이\n\u200e늦은가게에서 7,700원 결제되었습니다.', ctype='text/plain')[1]
assert reply['result'] == 'saved', reply
for i in call('/api/ledger/inbox', cookie=user)[1]['items']:
    call('/api/ledger/inbox', {'action': 'discard', 'id': i['id']}, cookie=user)
# 카드사 앱 알림과 같은 카드의 문자는 다른 곳 ('하나카드' + '하나카드 문자'): 묶음. 문자끼리 같은 금액은 따로
HANA_APP = f'하나카드 승인 홍*동님 12,300원 일시불 {md} 18:20 김밥천국'
HANA_SMS = f'[Web발신]\n하나카드(1*2*)홍*동님 {md} 18:20 일시불 12,300원 김밥천국 누적 300,000원'
assert call(hook, {'text': HANA_APP, 'app': '하나카드'})[1]['result'] == 'saved'
reply = call(hook, {'text': HANA_SMS, 'app': '메시지'})[1]
assert reply['result'] == 'merged' and reply['item']['card'] == '하나카드' and reply['item']['sources'] == ['하나카드', '하나카드 문자'], reply
assert call(hook, {'text': HANA_SMS.replace('누적 300,000원', '누적 312,300원'), 'app': '메시지'})[1]['result'] == 'saved'
# 예전 앱 (앱 이름 없음)도 Web발신으로 문자를 알아봄, 문자가 먼저 와도 묶임
assert call(hook, raw=HANA_SMS.replace('12,300', '4,500'), ctype='text/plain')[1]['result'] == 'saved'
reply = call(hook, {'text': HANA_APP.replace('12,300', '4,500'), 'app': '하나카드'})[1]
assert reply['result'] == 'merged' and reply['item']['sources'] == ['하나카드 문자', '하나카드'], reply
# 사용처가 '네이버페이'인 카드사 알림은 페이 알림이 아님: 하나카드 앱('(결제) …') + 문자가 둘 다 '네이버페이'로 잡혀 묶이지 않던 것.
# 진짜 네이버페이 알림(제목에 네이버페이)은 그대로 네이버페이. 앱 이름이 없어 카드를 모르는 알림은 뒤에 온 문자의 카드로
HANA_NPAY_APP = f'(결제) 91,500원\n네이버페이 / 신용(일시불,5*2*) / {today.month}.{today.day} 00:49 / 누적이용금액 2,150,195원'
HANA_NPAY_SMS = (f'\u2068하나카드\u2069\n[Web발신] 금액 91,500원\n카드 MG+ 하나5*2*\n손님명 홍*동\n거래종류 신용\n거래구분 일시불\n'
                 f'사용처 네이버페이\n거래시간 {md} 00:49\n누적금액 2,150,195원')
assert call(hook, {'text': HANA_NPAY_APP, 'app': '하나카드'})[1]['result'] == 'saved'
reply = call(hook, {'text': HANA_NPAY_SMS, 'app': '메시지'})[1]
assert reply['result'] == 'merged' and reply['item']['card'] == '하나카드' and reply['item']['sources'] == ['하나카드', '하나카드 문자'], reply
reply = call(hook, {'text': HANA_NPAY_APP.replace('91,500', '8,100'), 'app': ''})[1]
assert reply['result'] == 'saved' and reply['item']['card'] == '', reply
reply = call(hook, {'text': HANA_NPAY_SMS.replace('91,500', '8,100'), 'app': '메시지'})[1]
assert reply['result'] == 'merged' and reply['item']['card'] == '하나카드' and reply['item']['sources'] == ['카드사', '하나카드 문자'], reply
assert ledger._source('\u200e네이버페이\n\u200e네이버페이 충전소에서 3,000원 결제되었습니다.', {'merchant': '네이버페이 충전소'}) == ('네이버페이', True)
# 글에 카드 이름이 없는 문자: 보낸 곳은 '카드사 문자', 카드는 비움
reply = call(hook, {'text': f'(결제) 2,200원 {md} 18:30 편의점', 'app': 'Messages'})[1]
assert reply['result'] == 'saved' and reply['item']['card'] == '', reply
for i in call('/api/ledger/inbox', cookie=user)[1]['items']:
    call('/api/ledger/inbox', {'action': 'discard', 'id': i['id']}, cookie=user)

# ---- 시험 알림, 연결 주소 새로 만들면 예전 주소는 못 씀
code, data = call('/api/ledger/inbox', {'action': 'test'}, cookie=user)
assert code == 200 and len(data['items']) == 1 and data['items'][0]['amount'] == 1000 and data['items'][0]['card'] == '삼성카드', data
call('/api/ledger/inbox', {'action': 'discard', 'id': data['items'][0]['id']}, cookie=user)
new = call('/api/ledger/hook-key', {'action': 'create'}, cookie=user)[1]['url'][len(BASE):]
assert new != hook and call(hook, raw=pay, ctype='text/plain')[0] == 404 and call(new, raw=pay + ' 2', ctype='text/plain')[1]['result'] == 'saved'
web_server._clear_auth_failures('127.0.0.1')
# 규칙으로 정해진 분류도 함께 답함, 취소는 분류 없이
reply = call(new, raw=f'신한카드 승인 5,500원 {md} 08:10 스타벅스 역삼점', ctype='text/plain')[1]
assert reply['item']['category'] == '카페' and reply['item']['amount'] == 5500, reply
reply = call(new, raw=f'신한카드 승인취소 5,500원 {md} 08:12 스타벅스 역삼점', ctype='text/plain')[1]
assert reply['item']['cancel'] is True and reply['item']['category'] is None, reply

# ---- 허락을 취소하면 연결 주소로도 못 보냄, 규칙 지우기
call('/api/ledger/admin', {'action': 'revoke', 'user_id': jieun}, cookie=admin)
assert call(new, raw=pay + ' 3', ctype='text/plain')[0] == 404
web_server._clear_auth_failures('127.0.0.1')
rule_id = call('/api/ledger/inbox', cookie=admin)[1]['rules'][0]['id']
assert call('/api/ledger/rule', {'action': 'delete', 'id': rule_id}, cookie=admin)[1]['rules'] == []
assert call('/api/ledger/rule', {'action': 'delete', 'id': rule_id}, cookie=admin)[0] == 400

# ---- 너무 긴 본문
assert call(new, raw='가' * 5000, ctype='text/plain')[0] == 413
srv.shutdown()
print('ledger hook OK')
