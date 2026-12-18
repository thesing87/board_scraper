"""기본 읽기 고치기 (설정 > 알림 읽는 법 > 기본 읽기): ledger_parse의 낱말 목록에 더하고 빼기·특수 읽기 끄기·최대 길이.
고친 것이 없으면 예전과 똑같이 읽음(정규식 그대로), 고친 것만 저장, 시험해 보기(최근 알림에서 달라지는 것), 기본값으로 되돌리기, 값 검사"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: F401  (경로)
import tempfile
from datetime import datetime
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', ADMIN_PASSWORD='Secr3t!', TELEGRAM_TOKEN='', LEDGER_ADMIN_NAME='임기범')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, ledger, ledger_parse
from ledger_parse import Config, DEFAULT_CONFIG, parse_default, CANCEL_RE, LABEL_RE

NOW = datetime(2026, 12, 18, 10, 0)


def read(text, **over):
    return parse_default(text, NOW, Config(over))


# 고친 것이 없으면 예전 정규식 그대로
assert DEFAULT_CONFIG.cancel_re.pattern.replace('\\s*', '') == CANCEL_RE.pattern.replace('\\s*', '')
for t in ('사용처 지자체세입금', '이용처 : 스타벅스', '가맹점명: 빵집', '가맹점 빵집', '상호명 빵집', '상호: 빵집', '없음'):
    a, b = DEFAULT_CONFIG.label_re.search(t), LABEL_RE.search(t)
    assert (a and a.group(1)) == (b and b.group(1)), t
for t in ('취소할 수 있어요', '취소 시 수수료', '결제 취소', '취소시간', '환불 없이', '환불 처리', '취소수수료 1,000원'):
    assert bool(DEFAULT_CONFIG.cancel_re.search(t)) == bool(CANCEL_RE.search(t)), t

# 카드사 이름 더하기
T = '[마이카드] 승인 5,000원 12/10 10:00 동네빵집'
assert read(T)['card'] == '' and read(T, cards={'add': ['마이카드']})['card'] == '마이카드'
# 결제 낱말 더하기 (기본은 결제 알림 아님)
T = '[신한카드] 3,000원 구매 12/10 10:00 편의점'
assert read(T) is None and read(T, pay_words={'add': ['구매']})['amount'] == 3000
# 결제 알림 아닌 표현: 더하면 넘기고, 기본에서 빼면 읽음
T = '[신한카드] 승인 12,000원 이벤트 당첨 12/10 10:00'
assert read(T) and read(T, not_notice={'add': ['이벤트 당첨']}) is None
T = '[삼성카드] 승인 3,300원 12/09 11:00 결제일할인 가맹점'
assert read(T) is None and read(T, not_notice={'remove': ['결제일할인']})['amount'] == 3300
# 금액 앞 제외 낱말: '쿠폰 1,000원' 다음 금액이 결제 금액
T = '[신한카드] 승인 쿠폰 1,000원 9,000원 12/10 10:00 빵집'
assert read(T)['amount'] == 1000 and read(T, not_pay_before={'add': ['쿠폰']})['amount'] == 9000
# 가게 이름표 더하기
T = '[하나카드] 승인 5,000원 12/10 10:00\n매장: 동네빵집 성수점'
assert read(T, labels={'add': ['매장']})['merchant'] == '동네빵집 성수점', read(T, labels={'add': ['매장']})
# 가게에서 지울 낱말 더하기
T = '[신한카드] 승인 5,000원 12/10 10:00 동네빵집 스마트결제'
assert read(T)['merchant'] == '동네빵집 스마트' and read(T, noise={'add': ['스마트']})['merchant'] == '동네빵집', read(T)
# 취소 아닌 안내 더하기
T = '[신한카드] 승인 5,000원 12/10 10:00 동네빵집 취소문의 1588'
assert read(T)['cancel'] and not read(T, not_cancel={'add': ['취소문의']})['cancel']
# 특수 읽기 끄기: 현대카드 형식, 카드 대금 넘기기
HD = '현대카드 임기범 님, 현대 네이버 승인 2,000원 일시불, 12/16 8:31 발트페이먼츠 누적404,790원'
assert read(HD)['merchant'] == '발트페이먼츠' and read(HD, hyundai=False)['merchant'] != '발트페이먼츠'
T = '[신한카드] 출금 50,000원 12/10'
assert read(T) is None and read(T, skip_bill=False)['amount'] == 50000
T = '하나카드 12/11 10:00 7,700원 일시불 승인 사용처: 김밥천국'
assert read(T)['merchant'] == '김밥천국' and read(T, label=False)['merchant'] != '김밥천국'
# 최대 길이
T = '[신한카드] 승인 5,000원 12/10 10:00 동네빵집 ' + '안내' * 40
assert read(T) and read(T, notice_max=60) is None

# ---------- 서버: 저장·적용·시험·되돌리기 ----------
storage.init_db()
ME = next(p['id'] for p in ledger.people()['members'] if p['name'] == '임기범')
user = {'id': ME, 'name': '임기범', 'admin': True}
key = ledger.create_hook_key(user)
ps = ledger.parse_settings()
assert ps['changed'] == 0 and [l['key'] for l in ps['lists']] == list(ledger_parse.SETTING_LISTS) and ps['max']['value'] == 300
assert all(f['on'] for f in ps['flags'])

GOOD = '[신한카드] 3,000원 구매 12/10 10:00 편의점'
assert ledger.receive_hook(key, GOOD, '신한카드') == 'ignored'
# 시험: 결제 낱말에 '구매'를 더하면 읽지 못한 알림 하나가 결제로
t = ledger.test_parse_setting(user, 'pay_words', {'add': ['구매'], 'remove': []})
assert t['count'] == 1 and t['changed'][0]['now'] is None and t['changed'][0]['new']['amount'] == 3000, t
ledger.save_parse_setting('pay_words', {'add': ['구매', '구매', ' 구매 '], 'remove': ['체크', '없는낱말']})
ps = ledger.parse_settings()
pw = next(l for l in ps['lists'] if l['key'] == 'pay_words')
assert (pw['add'], pw['remove'], pw['count'], ps['changed']) == (['구매'], ['체크'], 8, 1), pw
assert ledger.receive_hook(key, '[신한카드] 4,000원 구매 12/11 10:00 편의점', '신한카드') == 'saved'   # 바로 적용
# 특수 읽기·최대 길이
ledger.save_parse_setting('skip_bill', False)
ledger.save_parse_setting('notice_max', 120)
ps = ledger.parse_settings()
assert ps['changed'] == 3 and ps['max']['value'] == 120 and not next(f for f in ps['flags'] if f['key'] == 'skip_bill')['on']
assert ledger_parse.config().notice_max == 120 and not ledger_parse.config().flags['skip_bill']
# 기본값과 같으면 고친 것이 아님
ledger.save_parse_setting('notice_max', 300)
ledger.save_parse_setting('labels', {'add': [], 'remove': []})
assert ledger.parse_settings()['changed'] == 2
# 값 검사
for k, v, why in (('pay_words', {'remove': list(ledger_parse.PAY_WORDS)}, '하나는'), ('noise', {'add': ['가' * 31]}, '자로'),
                  ('notice_max', 10, '사이'), ('notice_max', '300', '사이'), ('hyundai', 'off', '잘못'), ('없는것', 1, '없는'),
                  ('cards', ['삼성'], '잘못'), ('cards', {'add': [f'카드{i}' for i in range(60)]}, '까지')):
    try:
        ledger.save_parse_setting(k, v)
        raise AssertionError((k, v))
    except ledger.LedgerError as e:
        assert why in str(e), (k, v, e)
# 되돌리기: 하나, 모두
ledger.reset_parse_settings('skip_bill')
assert ledger.parse_settings()['changed'] == 1 and ledger_parse.config().flags['skip_bill']
ledger.reset_parse_settings()
assert ledger.parse_settings()['changed'] == 0 and ledger_parse.config() is DEFAULT_CONFIG
assert ledger.receive_hook(key, '[신한카드] 5,000원 구매 12/12 10:00 편의점', '신한카드') == 'ignored'
print('OK')
