"""알림 읽는 법 (설정 > 알림 읽는 법): 사람이 정한 카드 알림 형식을 기본 읽기보다 먼저 씀.
형식 글({금액}·{가게}·{날짜}·{시각}·{카드}·{*}) → 정규식 (띄어쓰기 무시, 숫자는 아무 숫자), 형식에 없는 칸은 기본 읽기로,
맞지 않는 알림은 기본 읽기 그대로, '결제 알림 아님' 형식은 넘김, 할인 알림보다 먼저.
서버: 못 읽은 알림을 본보기로 보관(30일·50개, 넘긴 형식은 안 함), 저장 전 시험(본보기·최근 알림), 저장하면 대기함 다시 읽기
(사람이 고친 칸은 그대로)·읽지 못한 알림을 대기함으로, 켜기·끄기·지우기, 읽은 횟수, 대기함 결제에 읽은 형식 id"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import tempfile
from datetime import datetime
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', ADMIN_PASSWORD='Secr3t!', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, ledger, ledger_parse
from ledger_parse import parse, parse_default, make_rule, compile_template, parse_discount
from storage import _db

NOW = datetime(2026, 12, 18, 10, 0)

# ---------- 형식 글 → 정규식, 읽기 ----------
HD = '현대카드 임기범 님, 현대 네이버 승인 2,000원 일시불, 12/16 8:31 발트페이먼츠 누적404,790원'
HD_TPL = '현대카드 임기범 님, 현대 네이버 승인 {금액}원 일시불, {날짜} {시각} {가게} 누적{*}원'
hd = make_rule({'id': 1, 'template': HD_TPL, 'card': ''})
got = parse(HD, NOW, [hd])
assert got == {'amount': 2000, 'merchant': '발트페이먼츠', 'card': '현대카드', 'used_on': '2026-12-16', 'time': '08:31',
               'cancel': False, 'rule': 1}, got
# 다른 금액·가게·날짜, 띄어쓰기가 달라도 같은 형식 (누적 금액은 매번 바뀜)
got = parse('현대카드 임기범님, 현대네이버 승인 15,500원 일시불, 12/12 19:02 스마트 스토어 누적1,404,790원', NOW, [hd])
assert (got['amount'], got['merchant'], got['used_on'], got['time']) == (15500, '스마트 스토어', '2026-12-12', '19:02'), got
# 맞지 않는 알림은 기본 읽기 그대로 (rule 없음)
SS = '[삼성카드] 삼성1234승인 임*범 13,900원 일시불 12/14 10:01 쿠팡'
assert parse(SS, NOW, [hd]) == parse_default(SS, NOW) and 'rule' not in parse(SS, NOW, [hd])
assert parse(SS, NOW, []) == parse_default(SS, NOW)

# 삼성 가족카드: 카드 번호(숫자)는 아무 숫자로, 끝이 가게면 줄 끝까지, 카드 이름을 형식에 정함
fam = make_rule({'id': 2, 'template': '[삼성카드] 삼성가족1234승인 윤*지 {금액}원 일시불 {날짜} {시각} {가게}', 'card': '삼성 가족카드'})
got = parse('[삼성카드] 삼성가족5678승인 윤*지 8,000원 일시불 12/15 21:40 (주)이마트 성수점\n누적 1,234원', NOW, [fam])
assert (got['amount'], got['merchant'], got['card'], got['used_on']) == (8000, '이마트 성수점', '삼성 가족카드', '2026-12-15'), got

# 기본 읽기로 못 읽던 새 형식: 금액 앞에 '원'이 없어도, 가게가 이름표 없이 맨 앞에
NEW = '메가커피 강남점\n9,800 KRW 결제 승인\n신한 SOL페이 12-17 13:02'
assert parse_default(NEW, NOW) is None
new = make_rule({'id': 3, 'template': '{가게}\n{금액} KRW 결제 승인\n신한 SOL페이 {날짜} {시각}', 'card': '신한카드'})
got = parse(NEW, NOW, [new])
assert (got['amount'], got['merchant'], got['card'], got['used_on'], got['time']) == (9800, '메가커피 강남점', '신한카드', '2026-12-17', '13:02'), got

# {카드} 칸, 날짜·시각이 형식에 없으면 글에서 찾음, 취소는 글에서
cr = make_rule({'id': 4, 'template': '[{카드}] {금액}원 {가게} 사용', 'card': ''})
got = parse('[우리카드] 12,000원 동네빵집 사용 취소 12/10 09:00', NOW, [cr])
assert (got['card'], got['merchant'], got['used_on'], got['time'], got['cancel']) == ('우리카드', '동네빵집', '2026-12-10', '09:00', True), got

# '결제 알림 아님' 형식: 넘김 (기본 읽기로는 결제로 읽히는 글도)
AD = '[현대카드] 이번 달 혜택 10,000원 결제 시 사용 가능'
skip = make_rule({'id': 5, 'template': '[현대카드] 이번 달 혜택 {*}원 결제 시', 'card': '', 'skip': True})
assert parse_default(AD, NOW) and parse(AD, NOW, [skip]) is None

# 표지 글자가 너무 적으면 형식이 아님
assert compile_template('{금액}원') is None and compile_template('{가게} {금액}') is None and make_rule({'id': 9, 'template': ''}) is None
assert compile_template('승인 {금액}원')

# ---------- 서버 ----------
storage.init_db()
ME = next(p['id'] for p in ledger.people()['members'] if p['name'] == '임기범')
user = {'id': ME, 'name': '임기범', 'admin': True}
key = ledger.create_hook_key(user)
ledger_parse.forget_rules()


def inbox():
    return ledger.inbox(user)


# 읽지 못한 알림은 본보기로 보관 (같은 글은 한 번)
assert ledger.receive_hook(key, NEW, '신한 SOL페이') == 'ignored'
assert ledger.receive_hook(key, NEW, '신한 SOL페이') == 'ignored'
un = ledger.unread(user)
assert [(u['raw'], u['source']) for u in un] == [(NEW, '신한 SOL페이')], un

# 롯데카드 알림: 기본 읽기는 뒤의 '롯데포인트 적립예정'까지 가게로 잘못 읽음 → 형식으로 고침
LT = '[롯데카드] 7,700원 승인 12/11 10:00 김밥천국 강남점 롯데포인트 적립예정'
LT_TPL = '[롯데카드] {금액}원 승인 {날짜} {시각} {가게} 롯데포인트 적립예정'
assert ledger.receive_hook(key, LT, '롯데카드') == 'saved'
assert next(x for x in inbox() if x['amount'] == 7700)['merchant'] == '김밥천국 강남점 롯데포인트 적립예정'

# 시험: 본보기는 지금(기본)과 새 형식으로, 최근 알림(대기함·읽지 못한 알림) 중 맞는 것
t = ledger.test_parse_rule(user, '{가게}\n{금액} KRW 결제 승인\n신한 SOL페이 {날짜} {시각}', '신한카드', False, NEW)
assert t['sample']['matched'] and t['sample']['now'] is None and t['sample']['rule']['merchant'] == '메가커피 강남점', t
assert t['recent']['matched'] == 1 and t['recent']['changed'][0]['now'] is None and t['recent']['changed'][0]['rule']['amount'] == 9800, t
for bad, why in (('메가커피 {가게}', '금액'), ('{금액}원', '글자'), ('', '형식')):
    try:
        ledger.test_parse_rule(user, bad)
        raise AssertionError(bad)
    except ledger.LedgerError as e:
        assert why in str(e), (bad, e)
try:
    ledger.save_parse_rule(user, None, '안 맞음', '[롯데카드] {금액}원 승인', '', False, NEW)
    raise AssertionError('본보기가 맞지 않음')
except ledger.LedgerError as e:
    assert '본보기' in str(e)

# 저장: 읽지 못한 알림 중 이제 읽히는 것은 대기함으로 (받은 때 그대로)
saved = ledger.save_parse_rule(user, None, '신한 SOL페이', '{가게}\n{금액} KRW 결제 승인\n신한 SOL페이 {날짜} {시각}', '신한카드', False, NEW)
assert saved['added'] == 1 and not ledger.unread(user), saved
row = next(x for x in inbox() if x['amount'] == 9800)
assert (row['merchant'], row['card'], row['used_on'], row['parse_rule']) == ('메가커피 강남점', '신한카드', '2026-12-17', saved['id']), row
# 같은 형식의 알림이 새로 오면 바로 읽음 (읽은 횟수도)
assert ledger.receive_hook(key, '빽다방\n3,000 KRW 결제 승인\n신한 SOL페이 12-18 09:30', '신한 SOL페이') == 'saved'
assert next(x for x in inbox() if x['amount'] == 3000)['merchant'] == '빽다방'
r = next(r for r in ledger.parse_rules() if r['id'] == saved['id'])
assert r['hits'] == 1 and r['last_hit'] and r['enabled'] and r['sample'] == NEW, r

# 롯데카드 형식 저장 → 대기 중인 결제를 다시 읽음 (잘못 읽은 가게 → 형식의 가게)
lt = ledger.save_parse_rule(user, None, '롯데카드', LT_TPL, '', False, LT)
assert lt['reread'] == 1, lt
x = next(x for x in inbox() if x['amount'] == 7700)
assert x['merchant'] == '김밥천국 강남점' and x['parse_rule'] == lt['id'], x
# 사람이 고친 가게는 다시 읽어도 그대로 (형식을 고쳐 저장해도)
ledger.update_item(user, x['id'], merchant='김밥천국')
again = ledger.save_parse_rule(user, lt['id'], '롯데카드', LT_TPL, '롯데 L카드', False, LT)
x = next(x for x in inbox() if x['amount'] == 7700)
assert again['id'] == lt['id'] and (x['merchant'], x['card']) == ('김밥천국', '롯데 L카드'), (again, x)
# reapply=False면 대기함은 그대로
ledger.save_parse_rule(user, lt['id'], '롯데카드', LT_TPL, '롯데', False, LT, reapply=False)
assert next(x for x in inbox() if x['amount'] == 7700)['card'] == '롯데 L카드'
assert [r['name'] for r in ledger.parse_rules()].count('롯데카드') == 1

# 끄면 기본 읽기로, 다시 켜면 형식으로
ledger.toggle_parse_rule(saved['id'], False)
assert ledger.receive_hook(key, '이디야\n4,100 KRW 결제 승인\n신한 SOL페이 12-18 09:40', '신한 SOL페이') == 'ignored'
assert ledger.unread(user)[0]['raw'].startswith('이디야')
ledger.toggle_parse_rule(saved['id'], True)
assert next(r for r in ledger.parse_rules() if r['id'] == saved['id'])['enabled']
assert ledger.receive_hook(key, '이디야\n4,200 KRW 결제 승인\n신한 SOL페이 12-18 09:41', '신한 SOL페이') == 'saved'

# '결제 알림 아님' 형식: 넘기고 읽지 못한 알림에도 안 넣음
AD2 = '[현대카드] 이번 달 혜택 20,000원 결제 시 사용 가능 12/18'
ledger.save_parse_rule(user, None, '현대 혜택 안내', '[현대카드] 이번 달 혜택 {*}원 결제 시', '', True, AD)
before = len(ledger.unread(user))
assert ledger.receive_hook(key, AD2, '현대카드') == 'ignored' and len(ledger.unread(user)) == before

# 할인 알림처럼 보여도 형식이 있으면 형식대로 (결제)
DC = '[삼성카드] 할인내역 안내\n1,493원 할인!\n- 이용처 : 스타벅스\n- 결제금액 : 149,328원'
assert parse_discount(DC, NOW)
dc_rule = ledger.save_parse_rule(user, None, '삼성 할인 결제', '[삼성카드] 할인내역 안내 {*}원 할인! - 이용처 : {가게} - 결제금액 : {금액}원', '삼성카드', False, DC)
assert parse_discount(DC, NOW) is None
assert ledger.receive_hook(key, DC, '삼성카드') == 'saved'
assert next(x for x in inbox() if x['amount'] == 149328)['merchant'] == '스타벅스'
ledger.delete_parse_rule(dc_rule['id'])
assert parse_discount(DC, NOW)
try:
    ledger.delete_parse_rule(dc_rule['id'])
    raise AssertionError('지운 형식')
except ledger.LedgerError:
    pass

# 읽지 못한 알림: 지우기, 30일 지난 것·50개 넘는 것은 정리
uid = ledger.unread(user)[0]['id']
ledger.delete_unread(user, uid)
assert all(u['id'] != uid for u in ledger.unread(user))
with _db() as conn, conn:
    conn.execute("INSERT INTO ledger_unread(user_id, raw, source, created_at) VALUES(?, '오래된 글', '', datetime('now', '-40 days'))", (ME,))
    for i in range(ledger.UNREAD_MAX + 5):
        ledger._keep_unread(conn, ME, f'못 읽은 글 {i}', '', ledger._now())
    assert conn.execute("SELECT COUNT(*) FROM ledger_unread WHERE user_id = ?", (ME,)).fetchone()[0] == ledger.UNREAD_MAX
    assert not conn.execute("SELECT 1 FROM ledger_unread WHERE raw = '오래된 글'").fetchone()

# 기본 읽기를 쓰는 알림은 parse_rule 없음
assert ledger.receive_hook(key, SS, '삼성카드') == 'saved'
assert next(x for x in inbox() if x['amount'] == 13900)['parse_rule'] is None
print('OK')
