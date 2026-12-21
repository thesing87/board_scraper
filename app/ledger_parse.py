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

# ---------- 기본 읽기 설정 (설정 > 알림 읽는 법 > 기본 읽기): 위 낱말 목록·특수 읽기를 사람이 고침 ----------
# 코드의 기본값은 그대로 두고 더한 것·뺀 것만 저장 (ledger.py가 DB에서 읽어 넘김). 아무것도 안 고치면 위 값 그대로
NOISE_WORDS = ('승인', '결제', '사용', '입출금', '출금', '취소', '환불', '체크', '일시불', '이용', '안내', '알림', '완료', '해외', '국내',
               '온라인', '체크카드', '신용카드', 'Web발신', '신용', '금액')
LABEL_WORDS = ('사용처', '이용처', '가맹점명', '가맹점', '상호명', '상호')
NOT_CANCEL = ('취소할', '취소해', '취소하', '취소 수수료', '취소 가능', '취소 규정', '취소 기한', '취소 시',
              '환불 없이', '환불 불가', '환불 규정', '환불 가능')
# 낱말 목록: key → (제목, 설명, 기본값)
SETTING_LISTS = {
    'cards': ('카드사 이름', '알림에서 이 이름(+카드·페이·뱅크)을 찾아 카드로 적어요', tuple(CARD_NAMES)),
    'pay_words': ('결제 낱말', '이 중 하나는 있어야 결제 알림으로 봐요', PAY_WORDS),
    'not_notice': ('결제 알림 아닌 표현', '이 표현이 들어간 알림은 금액·결제 낱말이 있어도 결제 알림으로 보지 않아요', NOT_NOTICE_WORDS),
    'not_pay_before': ('금액 앞에 오면 결제 금액 아님', "금액 바로 앞에 이 낱말이 있으면 그 금액은 건너뛰어요 (누적 사용액 등)", NOT_PAY_BEFORE),
    'labels': ('가게 이름표', "'사용처 : 스타벅스'처럼 이 낱말 뒤를 가게로 읽어요", LABEL_WORDS),
    'noise': ('가게 이름에서 지울 낱말', '가게를 찾을 때 이 낱말은 가게 이름이 아니라고 보고 지워요', NOISE_WORDS),
    'not_cancel': ('취소 아닌 안내', "'취소·환불'로 시작하는 이 표현은 결제 취소가 아니에요 (띄어쓰기 무시)", NOT_CANCEL),
}
# 특수 읽기: key → (제목, 기본)
SETTING_FLAGS = {
    'hyundai': ('현대카드: 날짜·시각 뒤 ~ 누적 앞이 가게', True),
    'label': ("'사용처: OO' 이름표 뒤가 가게", True),
    'where': ("'OO에서 결제' 앞이 가게 (페이 알림)", True),
    'skip_bill': ('카드 대금 출금·입금 알림은 넘기기', True),
}
SETTING_MAX = ('notice_max', '카드 알림 최대 길이', '띄어쓰기를 빼고 이보다 길면 혜택·예약 안내문으로 봐요', NOTICE_MAX, 50, 2000)
SETTING_WORD_MAX = 30       # 낱말 하나 글자 수
SETTING_ADD_MAX = 50        # 목록마다 더할 수 있는 낱말 수
SETTINGS_TTL = 5
_settings_source = None
_config_cache = (0.0, None)


class Config:
    """기본 읽기에 쓰는 값들 (기본 + 고친 것)"""
    def __init__(self, overrides=None):
        o = overrides or {}
        self.lists = {}
        for key, (_, _, default) in SETTING_LISTS.items():
            v = o.get(key) if isinstance(o.get(key), dict) else {}
            remove = set(v.get('remove') or [])
            self.lists[key] = [w for w in default if w not in remove] + [w for w in (v.get('add') or []) if w not in default]
        self.flags = {k: (o[k] if isinstance(o.get(k), bool) else d) for k, (_, d) in SETTING_FLAGS.items()}
        m = o.get(SETTING_MAX[0])
        self.notice_max = m if type(m) is int else NOTICE_MAX
        L = self.lists
        self.cards, self.pay_words, self.not_notice, self.not_pay_before = L['cards'], tuple(L['pay_words']), L['not_notice'], L['not_pay_before']
        self.card_word_re = re.compile(r'(?:' + '|'.join(map(re.escape, self.cards)) + r')\s*카드') if self.cards else None
        labels = sorted(L['labels'], key=len, reverse=True)
        self.label_re = re.compile(r'(?:' + '|'.join(map(re.escape, labels)) + r')\s*[:：]?\s*([^\n]+)') if labels else None
        noise = '|'.join(map(re.escape, L['noise']))
        self.noise_re = re.compile(
            r'\[[^\]]*\]|\([^)]*\d[^)]*\)' + (f'|(?:{noise})' if noise else '') +
            r'|\d+\s*개월|할부\s*\d*\s*(?:개월)?|누적\S*\s*[\d,]*\s*원?|잔액\s*[\d,]+\s*원?|한도\s*[\d,]+\s*원?|[￦₩]?\s*[\d,]+\s*원|[￦₩]'
            r'|자동\s*(?:결제|납부|이체)|가족\s*카드'
            r'|\d{1,2}[/.-]\d{1,2}(?:\s*\([월화수목금토일]\))?(?:\s*접수)?|\d{1,2}:\d{2}|[가-힣]\*[가-힣*]*\s*님?'
            r'|(?<![가-힣])[가-힣]{2,4}\s*님(?![가-힣])|님')
        # 취소: '취소'·'환불' 뒤에 '취소 아닌 안내'의 나머지가 오면 취소가 아님 ('취소 시'처럼 한 글자로 끝나는 것은 낱말 끝까지)
        rests = {'취소': [], '환불': []}
        for phrase in L['not_cancel']:
            for word in rests:
                if phrase.startswith(word) and phrase[len(word):].strip():
                    rest = re.sub(r'\s+', '', phrase[len(word):])
                    rests[word].append(r'\s*'.join(map(re.escape, rest)) + (r'\b' if rest == '시' else ''))
        self.cancel_re = re.compile('|'.join(word + (f"(?!\\s*(?:{'|'.join(r)}))" if r else '') for word, r in rests.items()))


def set_settings_source(fn):
    """기본 읽기 고친 것 {key: 값}을 돌려주는 함수 (ledger.py가 DB에서 읽음)"""
    global _settings_source
    _settings_source = fn
    forget_settings()


def forget_settings():
    global _config_cache
    _config_cache = (0.0, None)


DEFAULT_CONFIG = Config()


def config():
    """지금 기본 읽기 값 (고친 것이 없으면 DEFAULT_CONFIG)"""
    global _config_cache
    import time
    if _settings_source is None:
        return DEFAULT_CONFIG
    at, c = _config_cache
    if c is None or time.monotonic() - at > SETTINGS_TTL:
        try:
            o = _settings_source()
            c = Config(o) if o else DEFAULT_CONFIG
        except Exception:
            c = DEFAULT_CONFIG
        _config_cache = (time.monotonic(), c)
    return c


def _card_match(text, c=None):
    """글 속 카드 이름 → (카드 이름, 글에서 읽은 자리 match), 없으면 ('', None)"""
    for name in (c or config()).cards:
        for m in re.finditer(re.escape(name) + r'\s*(?:카드|체크카드|페이|뱅크)?', text):
            if name in CARD_STRICT and m.group(0) == name and not CARD_AFTER_RE.match(text, m.end()):
                continue
            label = name if name not in ('국민', '농협', '비씨', '기업') else {'국민': 'KB국민', '농협': 'NH농협', '비씨': 'BC', '기업': 'IBK기업'}[name]
            return label + ('카드' if '카드' not in label and '페이' not in m.group(0) and '뱅크' not in m.group(0) else ''), m
    return '', None


def _card(text, c=None):
    return _card_match(text, c)[0]


def _amount_match(text, c=None):
    """결제 금액으로 읽은 자리 (AMOUNT_RE의 match), 없으면 None"""
    not_before = (c or config()).not_pay_before
    for m in AMOUNT_RE.finditer(text):
        before = text[max(0, m.start() - 6):m.start()]
        # '누적이용금액 998,812원'처럼 낱말이 길어도 누적, '(-4,900원 할인)'은 할인 ('(결제취소) -39,500원'은 결제 금액)
        if any(w in before for w in not_before) or re.search(r'누적\S*\s*$', text[max(0, m.start() - 12):m.start()]) \
                or re.search(r'\(\s*-\s*$', before):
            continue
        return m
    return None


def _amount(text, c=None):
    m = _amount_match(text, c)
    # 처음 나온 결제 금액이 0원이면 낸 돈이 없음 (할인으로 0원인 정기결제)
    return (int(m.group(1).replace(',', '')) or None) if m else None


def _not_payment(text, cancel=False, c=None):
    """금액·결제 낱말이 있어도 결제 알림이 아닌 글"""
    c = c or config()
    if len(re.sub(r'\s+', '', text)) > c.notice_max or any(w in text for w in c.not_notice):
        return True
    if not c.flags['skip_bill']:
        return False
    # 계좌 알림의 '입출금(1234)'·'입출금 알림'은 들어온 돈인지 나간 돈인지 알려 주지 않음
    words = [w for w in c.pay_words if w in text.replace('입출금', '')]
    # 입금 알림 (결제 낱말 없이 '입금')
    if '입금' in text and not words:
        return True
    # 계좌에서 카드사로 나간 돈 = 카드 대금 (결제마다 이미 알림이 옴).
    # 결제 낱말 없이 '취소'만 있는 카드사 알림('[삼성카드]1655취소 11/20 쿠팡 -22,800원', 카톡 알림톡)은 카드 대금이 아니라 결제 취소
    if words in ([], ['출금']) and not (cancel and not words) and c.card_word_re and c.card_word_re.search(text):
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


def _merchant(text, card, c=None):
    c = c or config()
    if c.flags['hyundai'] and card == '현대카드':
        m = HYUNDAI_RE.search(text)
        name = m and re.sub(r'\s+', ' ', m.group(1)).strip(' -·:,.')
        if name and len(re.findall(r'[가-힣A-Za-z]', name)) >= 2:
            return _company(name)[:40]
    # 이름표가 붙었거나 'OO에서 결제'면 그 자리를 그대로 (군더더기를 지우다 '사용처'의 '사용'까지 지우던 것)
    for regex in ((c.label_re if c.flags['label'] else None), (WHERE_RE if c.flags['where'] else None)):
        m = regex and regex.search(text)
        if m:
            name = m.group(1) if regex is not WHERE_RE else WHERE_CUT_RE.split(m.group(1))[-1]
            name = re.sub(r'\s+', ' ', name).strip(' -·:,.')
            if len(re.findall(r'[가-힣A-Za-z]', name)) >= 2:
                return _company(name)[:40]
    return _company(_merchant_pieces(text, card, c) or card)


def _merchant_pieces(text, card, c=None):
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
        rest = (c or config()).noise_re.sub(' ', rest)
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


def parse_with_rule(text, rule, now=None, c=None):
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
    c = c or config()
    amount = int(g['amount'].replace(',', '')) if g.get('amount') else _amount(text, c)
    if not amount:
        return None
    card = _clean_piece(rule.get('card'))[:20] or _clean_piece(g.get('card'))[:20] or _card(text, c)
    merchant = _company(_clean_piece(g.get('merchant')))[:40] if _clean_piece(g.get('merchant')) else _merchant(text, card, c)
    used_on, hhmm = _when(text, now)
    if g.get('date'):
        used_on = _when(re.sub(r'\s*\(.\)', '', g['date']).replace('.', '/').replace('-', '/'), now)[0]
    if g.get('time'):
        hhmm = _when(g['time'], now)[1]
    return {'amount': amount, 'merchant': merchant, 'card': card, 'used_on': used_on, 'time': hhmm,
            'cancel': bool(c.cancel_re.search(text)), 'rule': rule.get('id')}


def parse(text, now=None, rules=None, c=None):
    """결제 알림 글 → {amount, merchant, card, used_on, time, cancel} 또는 결제 알림이 아니면 None.
    사용자 형식(rules, 없으면 user_rules())에 맞으면 그것으로 먼저 읽음 (그때는 rule: 형식 id도).
    c: 기본 읽기 값 (Config, 없으면 config() — 설정에서 고친 것)"""
    now = now or datetime.now()
    text = _clean_text(text)
    if not text:
        return None
    for rule in (user_rules() if rules is None else rules):
        got = parse_with_rule(text, rule, now, c)
        if got is False:
            return None
        if got:
            return got
    return parse_default(text, now, c)


def parse_default(text, now=None, c=None):
    """기본 읽기 (코드의 낱말 목록 + 설정 > 기본 읽기에서 고친 것)"""
    now = now or datetime.now()
    c = c or config()
    text = _clean_text(text)
    if not text:
        return None
    amount = _amount(text, c)
    cancel = bool(c.cancel_re.search(text))
    if not amount or not (cancel or any(w in text for w in c.pay_words)) or _not_payment(text, cancel, c):
        return None
    card = _card(text, c)
    used_on, hhmm = _when(text, now)
    return {'amount': amount, 'merchant': _merchant(text, card, c), 'card': card, 'used_on': used_on, 'time': hhmm,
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
    c = config()
    if not text or len(re.sub(r'\s+', '', text)) > c.notice_max or '(광고)' in text or '승인' in text:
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
    label = (c.label_re or LABEL_RE).search(text)
    merchant = _company(re.sub(r'\s+', ' ', label.group(1)).strip(' -·:,.'))[:40] if label else ''
    # 받은 할인이면 어디서(이용처) 얼마(결제금액)를 썼는지가 함께 옴. 둘 다 없거나 쿠폰 안내면 혜택 광고로 봄
    if not (merchant or p) or '쿠폰' in text:
        return None
    used_on, hhmm = _when(text, now)
    return {'amount': amount, 'pay_amount': int(p.group(1).replace(',', '')) if p else 0, 'merchant': merchant, 'card': card,
            'used_on': used_on, 'time': hhmm}


# 카드 청구서 알림 ('[삼성카드] 임*범님 01월 14일 결제예정금액 812,300원' · '[현대카드] 1월 청구금액 435,000원 결제일 1/15'):
# 가계부에는 넣지 않고 카드 탭의 통장별 카드값으로 (ledger.receive_hook_detail → card_bill_notices, card_bills.py)
# 청구 낱말이 있고 '승인'(결제 알림)·출금 끝남(이미 빠짐)·광고가 아니어야 함. 금액은 청구 이름표 뒤 금액, 없으면 글의 첫 금액
BILL_WORDS = ('결제예정', '결제 예정', '청구금액', '청구 금액', '청구서', '청구액', '결제하실', '결제할 금액', '결제하실금액', '납부하실', '명세서')
BILL_NOT_WORDS = ('승인', '(광고)', '출금완료', '출금되었', '출금 완료', '결제되었', '결제완료', '결제 완료', '납부완료', '납부되었', '이체완료')
BILL_LABEL_RE = re.compile(r'(?:결제\s*예정\s*(?:금액|액)?|청구\s*(?:금액|액)|결제하실\s*금액|결제할\s*금액|납부하실\s*금액|청구서\s*금액|이번\s*달\s*결제\s*금액)'
                           r'[^\d\n]{0,8}?(\d{1,3}(?:,\d{3})+|\d+)\s*원')
# 결제일: '결제일 1/15' · '결제일: 2027.01.14' · '01월 14일 결제예정' · '1/14(화) 결제 예정'
BILL_DAY_LABEL_RE = re.compile(r'(?:결제|출금|납부)\s*(?:일|예정일)\s*[:：]?\s*(?:(\d{4})\s*[.\-/년]\s*)?(\d{1,2})\s*[.\-/월]\s*(\d{1,2})')
BILL_DAY_BEFORE_RE = re.compile(r'(?:(\d{4})\s*[.\-/년]\s*)?(?<!\d)(\d{1,2})\s*[.\-/월]\s*(\d{1,2})\s*일?\s*(?:\([월화수목금토일]\))?\s*(?:에\s*)?(?:결제|출금|납부)\s*(?:예정|될|됩)')
BILL_MAX = 400


def _bill_day(text, now):
    """청구서 알림에 적힌 결제일 (YYYY-MM-DD), 없으면 ''. 해가 없으면 지금에서 가장 가까운 앞날 (반년 넘게 지난 달이면 다음 해)"""
    m = BILL_DAY_LABEL_RE.search(text) or BILL_DAY_BEFORE_RE.search(text)
    if not m:
        return ''
    y, mo, d = (int(m.group(1)) if m.group(1) else None), int(m.group(2)), int(m.group(3))
    if not (1 <= mo <= 12 and 1 <= d <= 31):
        return ''
    if y is None:
        y = now.year
        if mo < now.month - 6:
            y += 1
        elif mo > now.month + 6:
            y -= 1
    try:
        return date(y, mo, d).isoformat()
    except ValueError:
        return ''


def parse_bill(text, now=None, card_hint=''):
    """카드 청구서 알림 글 → {amount(청구 금액), card, pay_on(글에 적힌 결제일 YYYY-MM-DD, 없으면 '')} 또는 None.
    글에 카드 이름이 없고 card_hint(보낸 카드사 앱 이름)도 없으면 아님 (통신비·보험료 결제 예정 등)"""
    now = now or datetime.now()
    text = _clean_text(text)
    if not text or len(re.sub(r'\s+', '', text)) > BILL_MAX:
        return None
    if not any(w in text for w in BILL_WORDS) or any(w in text for w in BILL_NOT_WORDS):
        return None
    card = _card(text) or card_hint
    if not card:
        return None
    m = BILL_LABEL_RE.search(text) or AMOUNT_RE.search(text)
    if not m:
        return None
    amount = int(m.group(1).replace(',', ''))
    if amount <= 0:
        return None
    return {'amount': amount, 'card': card, 'pay_on': _bill_day(text, now)}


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


# 할부 개월: '할부 3개월'·'3개월 할부'·'(03개월)'·'할부(03)'·'신용(할부03,5*2*)'·'무이자3개월'. '일시불'이 있으면 일시불
_INSTALLMENT_RES = (re.compile(r'(?<!\d)0?(\d{1,2})\s*개월'), re.compile(r'할부\s*[(:]?\s*0?(\d{1,2})(?!\d)'))
INSTALLMENTS_MAX = 36


def installment_months(text):
    """결제 알림 글의 할부 개월 (2~INSTALLMENTS_MAX), 일시불이거나 모르면 1"""
    text = text or ''
    if '일시불' in text:
        return 1
    for pattern in _INSTALLMENT_RES:
        m = pattern.search(text)
        if m and 2 <= int(m.group(1)) <= INSTALLMENTS_MAX:
            return int(m.group(1))
    return 1


# ==== 원래 알림에 읽은 낱말 표시 (가계부 고치기 창의 '📩 알림')
MARK_FIELDS = ('amount', 'when', 'card', 'merchant', 'installments', 'cancel')   # 겹치면 앞의 것


def _loose_find(text, value):
    """value를 띄어쓰기는 상관없이 글에서 찾은 (시작, 끝), 없으면 None"""
    chars = [ch for ch in str(value or '') if not ch.isspace()]
    if not chars:
        return None
    m = re.search(r'\s*'.join(re.escape(ch) for ch in chars), text)
    return m.span() if m else None


def marked(text, now=None):
    """결제 알림 글을 읽고, 무엇을 어디서 읽었는지: {parsed, parts}.
    parsed: parse의 결과 (결제 알림이 아니면 None), parts: 글을 이어 붙이면 원래 글(보이지 않는 글자는 뺌)이 되는 [[조각, 칸]]
    (칸: MARK_FIELDS 중 하나, 읽지 않은 곳은 None). 읽은 값을 글에서 다시 찾아 표시하므로 가게 이름을 다듬었거나
    형식에 정한 카드처럼 글에 그대로 없는 값은 표시하지 않음"""
    text = INVISIBLE_RE.sub('', (text or '').replace('\r\n', '\n').replace('\r', '\n'))
    parsed = parse(text, now)
    spans = []
    if parsed:
        c = config()
        clean = _clean_text(text)
        off = text.find(clean) if clean else 0     # parse는 앞뒤 빈칸을 뺀 글로 읽음
        m = _amount_match(clean, c)
        if m and int(m.group(1).replace(',', '')) == parsed['amount']:
            spans.append((m.start(), m.end(), 'amount'))
        else:
            spans += [(a.start(), a.end(), 'amount') for a in AMOUNT_RE.finditer(clean)
                      if int(a.group(1).replace(',', '')) == parsed['amount']][:1]
        dt = DATE_TIME_RE.search(clean)
        spans += [(dt.start(), dt.end(), 'when')] if dt else \
            [(x.start(), x.end(), 'when') for x in (DATE_RE.search(clean), TIME_RE.search(clean)) if x]
        label, cm = _card_match(clean, c)
        if cm and label == parsed['card']:
            spans.append((cm.start(), cm.end(), 'card'))
        elif parsed['card'] and _loose_find(clean, parsed['card']):
            spans.append((*_loose_find(clean, parsed['card']), 'card'))
        if parsed['merchant'] and parsed['merchant'] != parsed['card'] and _loose_find(clean, parsed['merchant']):
            spans.append((*_loose_find(clean, parsed['merchant']), 'merchant'))
        if installment_months(clean) > 1:
            spans += [(i.start(), i.end(), 'installments') for i in (r.search(clean) for r in _INSTALLMENT_RES) if i][:1]
        if parsed['cancel']:
            x = c.cancel_re.search(clean)
            spans += [(x.start(), x.end(), 'cancel')] if x else []
        spans = [(a + off, b + off, f) for a, b, f in spans]
    taken, chosen = set(), []
    for a, b, f in sorted(spans, key=lambda s: MARK_FIELDS.index(s[2])):
        if b > a and not taken & set(range(a, b)):
            taken |= set(range(a, b))
            chosen.append((a, b, f))
    parts, at = [], 0
    for a, b, f in sorted(chosen):
        if a > at:
            parts.append([text[at:a], None])
        parts.append([text[a:b], f])
        at = b
    if at < len(text) or not parts:
        parts.append([text[at:], None])
    return {'parsed': parsed, 'parts': parts}
