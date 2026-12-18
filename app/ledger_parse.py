"""휴대폰 결제 알림 글 읽기 (가계부 자동 기록, ledger.py가 씀). DB·네트워크 없이 글만 봄

카드사마다 알림 모양이 다르므로 정해진 틀 대신 조각을 찾아 읽음:
- 금액: '13,900원' (여럿이면 '누적·잔액·한도' 앞이 아닌 첫 금액)
- 승인인지 취소인지: '취소'가 들어 있으면 취소. '승인·결제·사용·출금·체크' 등 결제 낱말이나 금액이 없으면 결제 알림이 아님
- 날짜·시각: '11/24 21:03' (없으면 받은 때)
- 카드: '[삼성카드]', 'KB국민카드1234', '신한카드(1234)' 같은 카드사 이름
- 가게: 위 조각들과 이름(임*범)·할부·누적 등을 뺀 나머지에서 가장 그럴듯한 줄
사람이 설정 > 알림 읽는 법에서 만든 형식(ledger_parse_rules, ledger.py가 넘김)이 있으면 그것을 먼저 씀 (parse_with_rule)
"""
import re
from datetime import date, datetime

CARD_NAMES = ['삼성', 'KB국민', '국민', '신한', '현대', '롯데', '우리', '하나', 'NH농협', '농협', 'BC', '비씨', '씨티', 'IBK기업', '기업',
              '카카오뱅크', '카카오페이', '토스', '케이뱅크', 'SC제일', '수협', '광주', '전북', '제주', '부산', '대구', '경남']
# 가게 이름에도 흔한 낱말 ('씨유 현대하이웨이셀프점'·'국민상회'): 뒤에 카드·페이·은행·카드 번호가 붙을 때만 카드로
#  (아니면 카드를 잘못 알고 가게 이름에서 그 낱말까지 지움)
CARD_STRICT = {'현대', '롯데', '우리', '하나', '국민', '농협', '기업', '씨티', '토스', '수협', '광주', '전북', '제주', '부산', '대구', '경남'}
CARD_AFTER_RE = re.compile(r'\s*(?:은행|\d|\*|\()')
# 알림에 섞여 오는 보이지 않는 글자 (네이버페이의 왼쪽→오른쪽 표시 등): 가게 이름 앞에 붙어 남음
INVISIBLE_RE = re.compile('[​-‏‪-‮⁦-⁩﻿]')
# 계좌 번호 '302-****-7906-81'
ACCOUNT_RE = re.compile(r'\d{2,}(?:-[\d*]+){2,}')
AMOUNT_RE = re.compile(r'(?<![\d,])(\d{1,3}(?:,\d{3})+|\d+)\s*원')
DATE_TIME_RE = re.compile(r'(?<!\d)(\d{1,2})[/.-](\d{1,2})(?:\s*\([월화수목금토일]\))?\s*(\d{1,2}):(\d{2})(?!\d)')
DATE_RE = re.compile(r'(?<!\d)(\d{1,2})/(\d{1,2})(?!\d)')
TIME_RE = re.compile(r'(?<!\d)(\d{1,2}):(\d{2})(?!\d)')
PAY_WORDS = ('승인', '결제', '사용', '출금', '체크', '일시불', '할부', '이용')
# '취소할 수 있어요'·'취소 수수료'·'환불 없이' 같은 안내는 취소가 아님
CANCEL_RE = re.compile(r'취소(?!\s*(?:할|해|하|수수료|가능|규정|기한|시\b))|환불(?!\s*(?:없이|불가|규정|가능))')
# 금액 바로 앞에 이 낱말이 있으면 결제 금액이 아님 (누적 사용액 등)
NOT_PAY_BEFORE = ('누적', '잔액', '한도', '잔여', '총', '합계', '포인트', '캐시백', '할인', '수수료', '최대', '적립')
# 결제 알림이 아닌 것: 광고, 카드 대금 출금, 결제 예정, 할인 받은 내역 (결제 알림은 따로 옴)
NOT_NOTICE_WORDS = ('(광고)', '결제대금', '출금완료', '출금되었', '결제예정', '결제 예정', '할인내역', '결제일할인', '소멸')
# 카드 결제 알림은 짧음. 이보다 긴 글은 예약·혜택·할인 안내문 (금액·'결제' 낱말이 섞여 있어도)
NOTICE_MAX = 300
# 가게가 아닌 조각
NOISE_RE = re.compile(
    r'\[[^\]]*\]|\([^)]*\d[^)]*\)|(?:승인|결제|사용|입출금|출금|취소|환불|체크|일시불|이용|안내|알림|완료|해외|국내|온라인|체크카드|신용카드|Web발신)'
    r'|\d+\s*개월|할부\s*\d*\s*(?:개월)?|누적\S*\s*[\d,]*\s*원?|잔액\s*[\d,]+\s*원?|한도\s*[\d,]+\s*원?|[￦₩]?\s*[\d,]+\s*원|[￦₩]'
    r'|신용|금액|자동\s*(?:결제|납부|이체)|가족\s*카드'
    # '자동결제 12/14접수'(삼성카드 자동결제)의 접수일
    r'|\d{1,2}[/.-]\d{1,2}(?:\s*\([월화수목금토일]\))?(?:\s*접수)?|\d{1,2}:\d{2}|[가-힣]\*[가-힣*]*\s*님?'
    # 가리지 않은 받는 사람 이름 '임기범 님,' (현대카드)
    r'|(?<![가-힣])[가-힣]{2,4}\s*님(?![가-힣])|님')
# 현대카드: '현대카드 임기범 님, 현대 네이버 승인 2,000원 일시불, 12/16 8:31 발트페이먼츠 누적404,790원' — 날짜·시각 뒤 ~ 누적 앞이 가게
#  ('현대 네이버'는 카드 종류라 군더더기로 지우면 가게 이름에 섞여 남음)
HYUNDAI_RE = re.compile(r'\d{1,2}[/.-]\d{1,2}\s+\d{1,2}:\d{2}[ \t]+([^\n]+?)\s*(?:누적|잔여|한도|$)', re.M)
# '사용처 지자체세입금' · '이용처 : 스타벅스' 처럼 이름표가 붙은 가게 (하나카드 등)
LABEL_RE = re.compile(r'(?:사용처|이용처|가맹점명?|상호명?)\s*[:：]?\s*([^\n]+)')
# 'OO에서 결제' (삼성월렛·페이 알림). 금액이 사이에 와도: '미림식당에서 25,000원 결제되었습니다'(네이버페이),
# '수평적관계에서 4,300원이 결제'(온누리상품권). 줄 처음부터 잡고 앞의 군더더기는 WHERE_CUT_RE로 자름
WHERE_RE = re.compile(r'([^\n]+?)에서\s*(?:[\d,]+\s*원[이을]?\s*)?(?:결제|사용|이용|승인)')
# '삼성월렛 포인트 7,706원을 사용하여 주식회사 케이에프씨코리아' → 마지막 조각, '임기범님, 수평적관계' → '수평적관계'
WHERE_CUT_RE = re.compile(r'[,.!]|[\d,]+\s*원\S*|하여|해서')
COMPANY_RE = re.compile(r'^\s*(?:\(주\)|㈜|주식회사)\s*|\s*(?:\(주\)|㈜|주식회사)\s*$')


def _card(text):
    for name in CARD_NAMES:
        for m in re.finditer(re.escape(name) + r'\s*(?:카드|체크카드|페이|뱅크)?', text):
            if name in CARD_STRICT and m.group(0) == name and not CARD_AFTER_RE.match(text, m.end()):
                continue
            label = name if name not in ('국민', '농협', '비씨', '기업') else {'국민': 'KB국민', '농협': 'NH농협', '비씨': 'BC', '기업': 'IBK기업'}[name]
            return label + ('카드' if '카드' not in label and '페이' not in m.group(0) and '뱅크' not in m.group(0) else '')
    return ''


def _amount(text):
    for m in AMOUNT_RE.finditer(text):
        before = text[max(0, m.start() - 6):m.start()]
        # '누적이용금액 998,812원'처럼 낱말이 길어도 누적, '(-4,900원 할인)'은 할인 ('(결제취소) -39,500원'은 결제 금액)
        if any(w in before for w in NOT_PAY_BEFORE) or re.search(r'누적\S*\s*$', text[max(0, m.start() - 12):m.start()]) \
                or re.search(r'\(\s*-\s*$', before):
            continue
        # 처음 나온 결제 금액이 0원이면 낸 돈이 없음 (할인으로 0원인 정기결제)
        return int(m.group(1).replace(',', '')) or None
    return None


def _not_payment(text, cancel=False):
    """금액·결제 낱말이 있어도 결제 알림이 아닌 글"""
    if len(re.sub(r'\s+', '', text)) > NOTICE_MAX or any(w in text for w in NOT_NOTICE_WORDS):
        return True
    # 계좌 알림의 '입출금(1234)'·'입출금 알림'은 들어온 돈인지 나간 돈인지 알려 주지 않음
    words = [w for w in PAY_WORDS if w in text.replace('입출금', '')]
    # 입금 알림 (결제 낱말 없이 '입금')
    if '입금' in text and not words:
        return True
    # 계좌에서 카드사로 나간 돈 = 카드 대금 (결제마다 이미 알림이 옴).
    # 결제 낱말 없이 '취소'만 있는 카드사 알림('[삼성카드]1655취소 11/20 쿠팡 -22,800원', 카톡 알림톡)은 카드 대금이 아니라 결제 취소
    if words in ([], ['출금']) and not (cancel and not words) and re.search(r'(?:' + '|'.join(map(re.escape, CARD_NAMES)) + r')\s*카드', text):
        return True
    return False


def _when(text, now):
    m = DATE_TIME_RE.search(text)
    month = day = None
    hhmm = ''
    if m:
        month, day = int(m.group(1)), int(m.group(2))
        hhmm = f'{int(m.group(3)):02d}:{m.group(4)}'
    else:
        d = DATE_RE.search(text)
        if d:
            month, day = int(d.group(1)), int(d.group(2))
        t = TIME_RE.search(text)
        if t:
            hhmm = f'{int(t.group(1)):02d}:{t.group(2)}'
    used_on = now.date()
    if month and day:
        # 알림에는 해가 없음: 오늘보다 뒤 날짜면 지난해 (1월 초에 받은 12월 결제)
        for year in (now.year, now.year - 1):
            try:
                cand = date(year, month, day)
            except ValueError:
                continue
            if cand <= now.date():
                used_on = cand
                break
    return used_on.isoformat(), hhmm or now.strftime('%H:%M')


def _company(name):
    """앞뒤의 '주식회사·(주)'를 뺌 (빼고 두 글자 넘게 남을 때만)"""
    rest = COMPANY_RE.sub('', name).strip()
    return rest if len(rest) >= 2 else name


def _merchant(text, card):
    if card == '현대카드':
        m = HYUNDAI_RE.search(text)
        name = m and re.sub(r'\s+', ' ', m.group(1)).strip(' -·:,.')
        if name and len(re.findall(r'[가-힣A-Za-z]', name)) >= 2:
            return _company(name)[:40]
    # 이름표가 붙었거나 'OO에서 결제'면 그 자리를 그대로 (군더더기를 지우다 '사용처'의 '사용'까지 지우던 것)
    for regex in (LABEL_RE, WHERE_RE):
        m = regex.search(text)
        if m:
            name = m.group(1) if regex is LABEL_RE else WHERE_CUT_RE.split(m.group(1))[-1]
            name = re.sub(r'\s+', ' ', name).strip(' -·:,.')
            if len(re.findall(r'[가-힣A-Za-z]', name)) >= 2:
                return _company(name)[:40]
    return _company(_merchant_pieces(text, card) or card)


def _merchant_pieces(text, card):
    # 줄·세로줄·앞뒤가 띄어진 ' / '로 나눔 ('11/25' 같은 날짜의 '/'는 그대로). 계좌 번호는 미리 지움
    text = ACCOUNT_RE.sub(' ', text)
    pieces = [p.strip() for p in re.split(r'[\n|│]+|\s/\s', text) if p.strip()]
    cands = []
    for p in pieces:
        rest = p
        if card:
            # 가족카드 '삼성가족1234승인'·'삼성가족카드 1234'도 통째로 (남은 '가족1234'가 짧은 가게 이름보다 길어 가게로 뽑히던 것)
            # 바로 뒤에 다른 글자가 붙으면 가게 이름 ('삼성전자(주)'의 '삼성'까지 지워 '전자'만 남던 것)
            rest = re.sub(re.escape(card.replace('카드', '')) + r'(?=가족|카드|체크카드|[^가-힣A-Za-z]|$)\s*(?:가족)?\s*(?:카드|체크카드)?\s*\d*',
                          ' ', rest)
        # '[삼성카드]1655취소'의 카드 번호 네 자리 (금액 '5600원'은 그대로)
        rest = re.sub(r'(\[[^\]]*\])\s*\d{4}(?![\d,]|\s*원)', r'\1 ', rest)
        rest = NOISE_RE.sub(' ', rest)
        rest = re.sub(r'\(\s*\)', ' ', rest)   # '(일시불)'에서 낱말만 빠지고 남은 괄호
        rest = re.sub(r'\s+', ' ', rest).strip(' -·:,')
        if rest and not re.fullmatch(r'[\d\s*,.()-]+', rest):
            cands.append(rest)
    if not cands:
        return ''
    # 글자(한글·영문)가 두 개 이상인 조각 중 가장 긴 것
    return max(cands, key=lambda c: (len(re.findall(r'[가-힣A-Za-z]', c)) >= 2, len(c)))[:40]


# 알림 속 가려진 받는 사람 이름 '윤*지'·'윤*지님' (가족카드 알림은 쓴 사람 이름)
MASKED_NAME_RE = re.compile(r'(?<![가-힣*])([가-힣])(\*+)([가-힣])(?=님|[^가-힣*]|$)')


def masked_names(text):
    """가려진 이름들 [(첫 글자, 가린 글자 수, 끝 글자)] ('윤*지' → ('윤', 1, '지'))"""
    return [(m.group(1), len(m.group(2)), m.group(3)) for m in MASKED_NAME_RE.finditer(text or '')]


# ---------- 사용자가 만든 알림 형식 (설정 > 알림 읽는 법, ledger.py가 DB에서 읽어 넘김) ----------
# 형식 글: 본보기 알림에서 금액·가게 등을 {금액}·{가게}·{날짜}·{시각}·{카드}·{*}(매번 바뀜)로 바꾼 것
#  '현대카드 임기범 님, 현대 네이버 승인 {금액}원 일시불, {날짜} {시각} {가게} 누적{*}원'
# 나머지 글자는 '이 형식인지' 알아보는 표지: 띄어쓰기는 무시하고 숫자는 아무 숫자 (카드 번호·누적 금액은 매번 바뀜)
TEMPLATE_TOKEN_RE = re.compile(r'\{(금액|가게|날짜|시각|카드|\*)\}')
TEMPLATE_FIELDS = {'금액': 'amount', '가게': 'merchant', '날짜': 'date', '시각': 'time', '카드': 'card', '*': None}
FIELD_PATTERNS = {'amount': r'\d{1,3}(?:,\d{3})+|\d+', 'date': r'\d{1,2}[/.-]\d{1,2}(?:\s*\([월화수목금토일]\))?',
                  'time': r'\d{1,2}:\d{2}', 'merchant': r'[^\n]+?', 'card': r'[^\n]+?', None: r'[\s\S]*?'}
TEMPLATE_MAX = 600
RULES_TTL = 5      # 초: DB의 형식을 이만큼 기억 (바꾸면 forget_rules로 바로)
_rules_source = None
_rules_cache = (0.0, [])


def _literal_regex(part):
    """형식 글의 고정 글자 → 정규식 (띄어쓰기 무시, 숫자는 아무 숫자)"""
    out = []
    for m in re.finditer(r'\d+|\S', re.sub(r'\s+', '', part)):
        out.append(r'\d+' if m.group(0).isdigit() else re.escape(m.group(0)))
    return r'\s*'.join(out)


def compile_template(template):
    """형식 글 → (정규식, 고정 글자 수). 표지 글자가 너무 적으면 None"""
    template = INVISIBLE_RE.sub('', str(template or '')).strip()[:TEMPLATE_MAX]
    parts = TEMPLATE_TOKEN_RE.split(template)
    pieces, seen, literal = [], set(), 0
    for i, part in enumerate(parts):
        if i % 2 == 0:
            if part.strip():
                pieces.append(_literal_regex(part))
                literal += len(re.findall(r'[^\s\d]', part))
            continue
        field = TEMPLATE_FIELDS[part]
        pattern = FIELD_PATTERNS[field]
        if field and field not in seen:
            seen.add(field)
            pieces.append(f'(?P<{field}>{pattern})')
        else:
            pieces.append(f'(?:{pattern})')
    if literal < 2 or not pieces:
        return None
    # 끝이 가게·카드·{*}면 줄 끝까지 (아니면 한 글자만 잡음)
    tail = r'\s*(?=\n|$)' if len(parts) > 1 and not parts[-1].strip() and TEMPLATE_FIELDS[parts[-2]] in ('merchant', 'card', None) else ''
    return re.compile(r'\s*'.join(pieces) + tail), literal


def template_fields(template):
    return {TEMPLATE_FIELDS[t] for t in TEMPLATE_TOKEN_RE.findall(str(template or ''))} - {None}


def make_rule(rule):
    """DB 줄 {id, template, card, skip, ...} → parse가 쓰는 형식 (형식 글이 틀리면 None)"""
    compiled = compile_template(rule.get('template'))
    if not compiled:
        return None
    return {**rule, 'regex': compiled[0], 'weight': compiled[1]}


def set_rules_source(fn):
    """사용자 형식 목록을 돌려주는 함수 (ledger.py가 DB에서 읽음)"""
    global _rules_source
    _rules_source = fn
    forget_rules()


def forget_rules():
    global _rules_cache
    _rules_cache = (0.0, [])


def user_rules():
    """켜진 사용자 형식 (구체적인 것 = 표지 글자가 많은 것 먼저)"""
    global _rules_cache
    import time
    if _rules_source is None:
        return []
    at, rules = _rules_cache
    if time.monotonic() - at > RULES_TTL or not at:
        try:
            rules = sorted(filter(None, map(make_rule, _rules_source())), key=lambda r: -r['weight'])
        except Exception:
            rules = []
        _rules_cache = (time.monotonic(), rules)
    return rules


def _clean_text(text):
    return INVISIBLE_RE.sub('', (text or '').replace('\r', '\n')).strip()[:2000]


def matching_rule(text, rules=None):
    """글에 맞는 사용자 형식 (없으면 None)"""
    text = _clean_text(text)
    for rule in (user_rules() if rules is None else rules):
        if text and rule['regex'].search(text):
            return rule
    return None


def _clean_piece(s):
    return re.sub(r'\s+', ' ', s or '').strip(' -·:,.')


def parse_with_rule(text, rule, now=None):
    """사용자 형식으로 읽기: 맞으면 parse와 같은 dict(+ rule: 형식 id), 결제 알림이 아니라고 정한 형식이면 False, 안 맞으면 None.
    형식에 없는 칸(카드·날짜·가게·취소)은 기본 읽기로 채움"""
    now = now or datetime.now()
    text = _clean_text(text)
    m = text and rule['regex'].search(text)
    if not m:
        return None
    if rule.get('skip'):
        return False
    g = m.groupdict()
    amount = int(g['amount'].replace(',', '')) if g.get('amount') else _amount(text)
    if not amount:
        return None
    card = _clean_piece(rule.get('card'))[:20] or _clean_piece(g.get('card'))[:20] or _card(text)
    merchant = _company(_clean_piece(g.get('merchant')))[:40] if _clean_piece(g.get('merchant')) else _merchant(text, card)
    used_on, hhmm = _when(text, now)
    if g.get('date'):
        used_on = _when(re.sub(r'\s*\(.\)', '', g['date']).replace('.', '/').replace('-', '/'), now)[0]
    if g.get('time'):
        hhmm = _when(g['time'], now)[1]
    return {'amount': amount, 'merchant': merchant, 'card': card, 'used_on': used_on, 'time': hhmm,
            'cancel': bool(CANCEL_RE.search(text)), 'rule': rule.get('id')}


def parse(text, now=None, rules=None):
    """결제 알림 글 → {amount, merchant, card, used_on, time, cancel} 또는 결제 알림이 아니면 None.
    사용자 형식(rules, 없으면 user_rules())에 맞으면 그것으로 먼저 읽음 (그때는 rule: 형식 id도)"""
    now = now or datetime.now()
    text = _clean_text(text)
    if not text:
        return None
    for rule in (user_rules() if rules is None else rules):
        got = parse_with_rule(text, rule, now)
        if got is False:
            return None
        if got:
            return got
    return parse_default(text, now)


def parse_default(text, now=None):
    """기본 읽기 (코드에 정해 둔 것)"""
    now = now or datetime.now()
    text = _clean_text(text)
    if not text:
        return None
    amount = _amount(text)
    cancel = bool(CANCEL_RE.search(text))
    if not amount or not (cancel or any(w in text for w in PAY_WORDS)) or _not_payment(text, cancel):
        return None
    card = _card(text)
    used_on, hhmm = _when(text, now)
    return {'amount': amount, 'merchant': _merchant(text, card), 'card': card, 'used_on': used_on, 'time': hhmm,
            'cancel': cancel}


# 카드사 할인 알림 ('[삼성카드] 할인내역 안내 / 1,493원 할인! / - 이용처 : 스타벅스 / - 결제금액 : 149,328원'):
# 가계부에는 넣지 않고 카드 탭의 받은 할인으로 셈 (ledger.receive_hook_detail → card_discounts)
# 할인 금액: 글의 첫 금액 바로 뒤에 '할인'이 오거나 ('1,493원 할인!'), '할인금액 : 1,000원'처럼 이름표가 붙음
# 이용처나 결제금액이 함께 있어야 함 (없으면 '3,000원 할인 쿠폰'같은 혜택 광고)
DISCOUNT_AFTER_RE = re.compile(r'\s*(?:이|을|를)?\s*할인')
DISCOUNT_LABEL_RE = re.compile(r'할인\s*(?:금액|액)\s*[:：]?\s*(\d{1,3}(?:,\d{3})+|\d+)\s*원')
PAY_AMOUNT_RE = re.compile(r'(?:결제|이용|승인|사용)\s*금액\s*[:：]?\s*(\d{1,3}(?:,\d{3})+|\d+)\s*원')


def parse_discount(text, now=None, card_hint=''):
    """카드사 할인 알림 글 → {amount(받은 할인), pay_amount(할인받은 결제 금액, 모르면 0), merchant, card, used_on, time} 또는 None.
    '승인' 낱말이 있으면 할인이 붙은 결제 알림이라 할인 알림으로 보지 않음. 글에 카드 이름이 없고 card_hint(보낸 카드사 앱 이름)도
    없으면 아님 (정기결제의 '(-4,900원 할인)' 등)"""
    now = now or datetime.now()
    text = _clean_text(text)
    if not text or len(re.sub(r'\s+', '', text)) > NOTICE_MAX or '(광고)' in text or '승인' in text:
        return None
    if matching_rule(text):     # 사용자가 형식을 정한 알림은 그 형식대로 (결제 또는 결제 아님)
        return None
    amount = 0
    m = DISCOUNT_LABEL_RE.search(text)
    if m:
        amount = int(m.group(1).replace(',', ''))
    else:
        first = AMOUNT_RE.search(text)
        if first and DISCOUNT_AFTER_RE.match(text, first.end()) and not re.search(r'[-(]\s*$', text[:first.start()]):
            amount = int(first.group(1).replace(',', ''))
    card = _card(text) or card_hint
    if not amount or not card:
        return None
    p = PAY_AMOUNT_RE.search(text)
    label = LABEL_RE.search(text)
    merchant = _company(re.sub(r'\s+', ' ', label.group(1)).strip(' -·:,.'))[:40] if label else ''
    # 받은 할인이면 어디서(이용처) 얼마(결제금액)를 썼는지가 함께 옴. 둘 다 없거나 쿠폰 안내면 혜택 광고로 봄
    if not (merchant or p) or '쿠폰' in text:
        return None
    used_on, hhmm = _when(text, now)
    return {'amount': amount, 'pay_amount': int(p.group(1).replace(',', '')) if p else 0, 'merchant': merchant, 'card': card,
            'used_on': used_on, 'time': hhmm}


def rule_key(merchant):
    """가게 이름 비교용 (띄어쓰기·(주) 등을 빼고 소문자)"""
    return re.sub(r'\(주\)|㈜|주식회사|\s+', '', merchant or '').casefold()


def suggest_pattern(merchant):
    """'이 가게는 늘 ○○로' 규칙의 글자: 지점 이름을 빼고 앞 낱말 (스타벅스 강남점 → 스타벅스)"""
    name = re.sub(r'\(주\)|㈜|주식회사', '', merchant or '').strip()
    words = name.split()
    if len(words) >= 2 and re.search(r'(점|지점|역점|센터)$', words[-1]):
        words = words[:-1]
    return (words[0] if words and len(words[0]) >= 2 else name)[:20]
