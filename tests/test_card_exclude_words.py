"""실적에서 뺄 묶음 (cards.exclude_words · exclude_word · add_exclude_word):
가게 이름이 아니라 결제 알림 글 전체(raw)에서 찾아 그 글자가 든 결제를 실적과 할인에서 뺌.
띄어쓰기·대소문자 무시, 결제마다 직접 넣은 것이 먼저, 카드마다 따로, 예전 화면(칸 없는 요청)은 그대로 둠"""
import common  # noqa
import os, tempfile
from datetime import date
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL')
import storage, ledger, cards

storage.init_db()
ledger.signup('지은', 'pw1234'); ledger.approve(ledger.people()['pending'][0]['id'])
user = ledger.people()['members'][-1]
uid = user['id']
day = date.today().isoformat()
cards.discount_push = lambda *a: None


def card(name, alias, **kw):
    return cards.add_card(user, {'name': name, 'aliases': [alias], 'basis': 'this', 'start_day': 1,
                                 'benefits': [{'name': '1% 적립', 'min': 0, 'all': True, 'shops': [], 'rate': 1}], **kw})


def put(alias, amount, shop, raw, hhmm, excluded=None):
    with storage._db() as conn, conn:
        return conn.execute("""INSERT INTO card_payments(user_id, amount, merchant, card, source, raw, used_on, used_time, is_cancel, excluded, created_at)
            VALUES(?, ?, ?, ?, '', ?, ?, ?, 0, ?, ?)""", (uid, amount, shop, alias, raw, day, hhmm, excluded, storage._now())).lastrowid


def look(cid):
    c = next(c for c in cards.state(user)['cards'] if c['id'] == cid)
    return c, c['summary'], {p['id']: p for p in c['payments']}


a = card('신한 Deep', '신한카드')
b = card('삼성 iD', '삼성카드')
abroad = put('신한카드', 48200, 'AMAZON.COM', '[신한카드] 신한(1234)승인 48,200원 12/19 해외 AMAZON.COM', '09:00')
tax = put('신한카드', 30000, '국세청', '[신한카드] 신한(1234)승인 30,000원 국 세 납부', '10:00')
back_in = put('신한카드', 10000, 'APPLE.COM', '[신한카드] 승인 10,000원 해외 APPLE.COM', '11:00', excluded=0)
plain = put('신한카드', 20000, '스타벅스', '[신한카드] 승인 20,000원 스타벅스', '12:00')
other = put('삼성카드', 5000, 'AMAZON.COM', '[삼성카드] 승인 5,000원 해외 AMAZON.COM', '13:00')

# ---- 글자가 없으면 모두 실적
c, s, by = look(a)
assert c['exclude_words'] == [] and s['perf'] == 108200, s['perf']
assert 'raw' in by[abroad] and by[abroad]['exclude_word'] is None, by[abroad]

# ---- 알림 글에서 고른 '해외'를 더함: 가게 이름에 없어도 알림 글에 있으면 빠지고 할인도 안 셈
cards.add_exclude_word(user, a, '해외')
cards.add_exclude_word(user, a, ' 해외 ')     # 이미 있으면 그대로
c, s, by = look(a)
assert c['exclude_words'] == ['해외'], c['exclude_words']
assert by[abroad]['perf'] == 0 and by[abroad]['auto_excluded'] and by[abroad]['exclude_word'] == '해외', by[abroad]
assert by[abroad]['est_discount'] is None, by[abroad]
# 직접 실적에 넣은 결제가 먼저
assert by[back_in]['perf'] == 10000 and by[back_in]['est_discount'] == 100, by[back_in]
assert s['perf'] == 60000 and s['excluded'] == 48200, (s['perf'], s['excluded'])

# ---- 띄어쓰기 무시 ('국세' ↔ '국 세'), 카드마다 따로
cards.add_exclude_word(user, a, '국세')
_, s, by = look(a)
assert by[tax]['perf'] == 0 and by[tax]['exclude_word'] == '국세', by[tax]
assert s['perf'] == 30000, s['perf']
_, s, by = look(b)
assert by[other]['perf'] == 5000 and s['perf'] == 5000, by[other]

# ---- 직접 빼기·설정대로
cards.set_excluded(user, back_in, None)
_, s, _ = look(a)
assert s['perf'] == 20000, s['perf']

# ---- 카드 고치기: 칸이 없는 요청(예전 화면)이면 그대로, 칸이 있으면 그 목록으로
base = {'name': '신한 Deep', 'aliases': ['신한카드'], 'basis': 'this', 'start_day': 1, 'benefits': []}
cards.edit_card(user, a, base)
assert look(a)[0]['exclude_words'] == ['해외', '국세']
cards.edit_card(user, a, {**base, 'exclude_words': ['국세']})
c, s, by = look(a)
assert c['exclude_words'] == ['국세'] and by[abroad]['perf'] == 48200, by[abroad]

# ---- 거절: 빈 글자 · 남의 카드
for bad in ('', '   ', None, 5):
    try:
        cards.add_exclude_word(user, a, bad)
        raise AssertionError(bad)
    except cards.CardError:
        pass
try:
    cards.add_exclude_word(user, 999999, '해외')
    raise AssertionError('남의 카드')
except cards.CardError:
    pass

# ---- 낱말 묶음: '…'으로 나뉜 덩어리가 차례대로 모두 있어야 맞음 ('...'도 '…'로)
c2 = card('국민 노리', '국민카드')
amz = put('국민카드', 30000, 'AMAZON.COM', '[국민카드] 해외 승인 30,000원 AMAZON.COM', '09:00')
apl = put('국민카드', 9000, 'APPLE.COM', '[국민카드] 해외 승인 9,000원 APPLE.COM', '09:10')
rev = put('국민카드', 7000, 'AMAZON.COM', '[국민카드] AMAZON.COM 7,000원 해외 승인', '09:20')
cards.add_exclude_word(user, c2, '해외  승인 ... AMAZON.COM')
c, s, by = look(c2)
assert c['exclude_words'] == ['해외 승인 … AMAZON.COM'], c['exclude_words']
assert by[amz]['perf'] == 0 and by[amz]['exclude_word'] == '해외 승인 … AMAZON.COM', by[amz]
assert by[apl]['perf'] == 9000 and by[rev]['perf'] == 7000, (by[apl], by[rev])   # 하나가 없거나 차례가 다르면 그대로
assert cards._word_hit(cards._key('해외승인 30,000원 AMAZON'), '해외 승인 … amazon')
assert not cards._word_hit(cards._key('해외'), ' … ')
# 카드 고치기로 넣는 묶음도 같게 다듬음 (60자까지)
cards.edit_card(user, c2, {**base, 'aliases': ['국민카드'], 'name': '국민 노리', 'exclude_words': ['해외...APPLE']})
c, s, by = look(c2)
assert c['exclude_words'] == ['해외 … APPLE'] and by[apl]['perf'] == 0 and by[amz]['perf'] == 30000, (c['exclude_words'], by[apl])
try:
    cards.add_exclude_word(user, c2, '가' * 61)
    raise AssertionError('61자')
except cards.CardError:
    pass

print('실적에서 뺄 묶음 OK')
