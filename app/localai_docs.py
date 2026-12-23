"""로컬 AI에 붙인 문서에서 글자를 꺼냄 (localai.py가 부름): PDF·워드·엑셀·파워포인트·한글(hwp, hwpx)·텍스트.

읽기는 따로 띄운 프로세스에서 함: 깨진 문서가 웹서버를 붙잡거나 메모리(컨테이너 384MB)를 다 쓰지 않게 시간·메모리를 정해 둠.
쪽·시트·제목이 바뀌는 자리에는 '[3쪽]', '[시트: 이름]', '[제목2: 이름]'(숫자는 깊이) 줄을 넣음
(AI가 어디인지 말할 수 있고, 긴 문서는 이 줄로 나눠 질문에 맞는 부분을 고르고, 화면도 이 줄로 나눠 보여 줌)

    python localai_docs.py <파일> <확장자>  → {"text", "unit", "count", "cut"} 또는 {"error"} JSON
"""
import datetime
import io
import json
import os
import re
import struct
import subprocess
import sys
import zipfile
import zlib
from html.parser import HTMLParser
from xml.etree import ElementTree

TEXT_EXTS = ('txt', 'md', 'csv', 'tsv', 'log', 'json', 'xml', 'html', 'htm', 'yaml', 'yml', 'ini', 'srt', 'py', 'js', 'ts', 'css', 'java', 'kt', 'c', 'cpp', 'h',
             'cs', 'go', 'rs', 'sh', 'ps1', 'bat', 'sql')
EXTS = ('pdf', 'docx', 'xlsx', 'xlsm', 'xls', 'pptx', 'hwp', 'hwpx') + TEXT_EXTS
OLD = {'doc': '워드에서 .docx로', 'ppt': '파워포인트에서 .pptx로'}
MAX_CHARS = 600_000           # 보관하는 글자 수 (다 못 읽으면 AI에게는 질문에 맞는 부분만: localai.py)
LONG_PAGE = 60_000            # 웹페이지는 이보다 길면 태그를 빼고 읽음 (짧으면 코드를 물어보는 것일 수 있어 그대로)
MAX_PART = 60 * 1024 * 1024   # 압축을 푼 한 조각의 크기 (작은 파일이 끝없이 부푸는 것을 막음)
TIMEOUT = 60
MEMORY = 320 * 1024 * 1024
MARK = re.compile(r'^\[(?:(\d+)(쪽|장)|시트: (.*)|제목(\d): (.*))\]$', re.M)


class DocError(ValueError):
    """사용자에게 그대로 보여 줄 수 있는 이유"""


class Full(Exception):
    """MAX_CHARS를 채움"""


class Out:
    """꺼낸 글을 모음. MAX_CHARS가 차면 Full"""

    def __init__(self):
        self.parts, self.size = [], 0

    def add(self, text):
        # 짝이 없는 대리 문자(깨진 글자)는 JSON·DB에 넣을 수 없음
        text = text.replace('\0', '').encode('utf-8', 'replace').decode('utf-8')
        self.parts.append(text[:MAX_CHARS - self.size])
        self.size += len(self.parts[-1])
        if self.size >= MAX_CHARS:
            raise Full()

    def text(self):
        return re.sub(r'\n{3,}', '\n\n', re.sub(r'[ \t\xa0]+\n', '\n', ''.join(self.parts).replace('\r\n', '\n').replace('\r', '\n'))).strip()


# ==========================================
# 압축된 XML 문서: 워드·엑셀·파워포인트·hwpx
# ==========================================
def _zip(data):
    if data[:4] == b'\xd0\xcf\x11\xe0':                # 옛 형식(OLE). 암호를 건 새 형식도 겉은 이것임
        import olefile
        try:
            with olefile.OleFileIO(io.BytesIO(data)) as ole:
                locked = ole.exists('EncryptedPackage')
        except OSError:
            locked = False
        raise DocError('암호가 걸린 문서예요. 암호를 풀고 다시 붙여 주세요.' if locked else '옛 형식 문서라 읽을 수 없어요. 새 형식(.xlsx, .docx, .pptx)으로 저장해 다시 붙여 주세요.')
    try:
        return zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise DocError('파일이 깨져 있어 읽을 수 없어요.') from None


def _part(box, name):
    with box.open(name) as f:
        data = f.read(MAX_PART + 1)
    if len(data) > MAX_PART:
        raise DocError('문서가 너무 커서 읽을 수 없어요.')
    return ElementTree.fromstring(data)


def _tag(node):
    return node.tag.rpartition('}')[2] if isinstance(node.tag, str) else ''


def _attr(node, name):
    return next((v for k, v in node.attrib.items() if k.rpartition('}')[2] == name), None)


def _numbered(box, pattern):
    """이름에 번호가 있는 조각을 번호 차례로"""
    found = [(int(m.group(1)), n) for n in box.namelist() if (m := re.fullmatch(pattern, n))]
    return [n for _, n in sorted(found)]


def _flow(node, out, skip=()):
    """문단(p)·표(tbl)가 섞인 본문을 글로 (워드·파워포인트·hwpx가 같은 이름을 씀). 표는 칸을 탭, 줄을 줄바꿈으로"""
    for child in node:
        tag = _tag(child)
        if tag in skip:
            continue
        if tag == 'tbl':
            for row in (r for r in child if _tag(r) == 'tr'):
                cells = []
                for cell in (c for c in row if _tag(c) == 'tc'):
                    inner = Out()
                    try:
                        _flow(cell, inner, skip)
                    except Full:
                        pass
                    cells.append(' '.join(inner.text().split()))
                out.add('\t'.join(cells) + '\n')
            out.add('\n')
        elif tag == 't':
            # hwpx는 글자 사이에 탭·줄바꿈이 태그로 들어 있음
            out.add((child.text or '') + ''.join({'tab': '\t', 'lineBreak': '\n', 'nbSpace': ' ', 'fwSpace': ' '}.get(_tag(x), '') + (x.tail or '') for x in child))
        elif tag == 'tab':
            out.add('\t')
        elif tag in ('br', 'cr'):
            out.add('\n')
        else:
            _flow(child, out, skip)
            if tag == 'p':
                out.add('\n')


# 지운 글(변경 내용 추적), 같은 글이 한 번 더 들어 있는 옛 프로그램용 모습, 탭 위치 설정
WORD_SKIP = ('delText', 'del', 'Fallback', 'pPr', 'rPr', 'instrText')
HWPX_SKIP = ('linesegarray', 'secPr', 'fieldBegin', 'fieldEnd', 'shapeComment', 'script')


def read_docx(data, out):
    box = _zip(data)
    if 'word/document.xml' not in box.namelist():
        raise DocError('워드 문서가 아니에요.')
    _flow(_part(box, 'word/document.xml'), out, WORD_SKIP)
    return '', 0


def read_pptx(data, out):
    box = _zip(data)
    slides = _numbered(box, r'ppt/slides/slide(\d+)\.xml')
    if not slides:
        raise DocError('파워포인트 문서가 아니에요.')
    for i, name in enumerate(slides, 1):
        out.add(f'\n[{i}장]\n')
        _flow(_part(box, name), out, WORD_SKIP)
    return '장', len(slides)


def read_hwpx(data, out):
    box = _zip(data)
    sections = _numbered(box, r'Contents/section(\d+)\.xml')
    if not sections:
        raise DocError('한글 문서가 아니에요.')
    if 'META-INF/manifest.xml' in box.namelist() and any(_tag(x) == 'encryption-data' for x in _part(box, 'META-INF/manifest.xml').iter()):
        raise DocError('암호가 걸린 한글 문서예요. 암호를 풀고 다시 붙여 주세요.')
    for name in sections:
        _flow(_part(box, name), out, HWPX_SKIP)
        out.add('\n')
    return '', 0


# ---------- 엑셀 ----------
DATE_IDS = {*range(14, 23), *range(27, 37), *range(45, 48), *range(50, 59)}      # 엑셀에 처음부터 있는 날짜·시각 모양


def _styles(box):
    """칸 모양 번호 → 'date'·'percent'. 엑셀은 날짜와 퍼센트를 숫자로 저장하고 모양으로만 구분함"""
    if 'xl/styles.xml' not in box.namelist():
        return {}
    root, custom, styles = _part(box, 'xl/styles.xml'), {}, {}
    for node in root.iter():
        if _tag(node) == 'numFmt':
            shape = re.sub(r'"[^"]*"|\\.|\[[^\]]*\]', '', node.get('formatCode', '')).lower()
            custom[node.get('numFmtId')] = 'date' if re.search(r'[ydh]|m{3}|m:s', shape) else 'percent' if '%' in shape else None
    for group in (n for n in root if _tag(n) == 'cellXfs'):
        for i, xf in enumerate(group):
            number = xf.get('numFmtId', '0')
            styles[str(i)] = custom[number] if number in custom else 'date' if int(number) in DATE_IDS else 'percent' if number in ('9', '10') else None
    return styles


def _excel_date(value, base):
    try:
        when = base + datetime.timedelta(days=float(value))
    except (ValueError, OverflowError):
        return value
    when = (when + datetime.timedelta(milliseconds=500)).replace(microsecond=0)
    if float(value) < 1:
        return when.strftime('%H:%M')
    return when.strftime('%Y-%m-%d' if when.time() == datetime.time() else '%Y-%m-%d %H:%M')


def _number(value, percent=False):
    """0.1+0.2 같은 계산 찌꺼기(0.30000000000000004)를 엑셀처럼 15자리로"""
    try:
        if percent:
            return format(float(value) * 100, '.10g') + '%'
        return format(float(value), '.15g') if re.search(r'[.eE]', value) else value
    except ValueError:
        return value


def _column(ref):
    n = 0
    for c in re.match(r'[A-Z]*', ref or '').group():
        n = n * 26 + ord(c) - 64
    return n


def read_xlsx(data, out):
    if data[:4] != b'PK\x03\x04' and data[:4] != b'\xd0\xcf\x11\xe0':
        return read_table_page(data, out)
    box = _zip(data)
    names = box.namelist()
    if 'xl/workbook.xml' not in names:
        raise DocError('엑셀 문서가 아니에요.')
    book = _part(box, 'xl/workbook.xml')
    links = {r.get('Id'): r.get('Target', '') for r in _part(box, 'xl/_rels/workbook.xml.rels')}
    base = datetime.datetime(1904, 1, 1) if any(_tag(n) == 'workbookPr' and n.get('date1904') in ('1', 'true') for n in book) else datetime.datetime(1899, 12, 30)
    shared = []
    if 'xl/sharedStrings.xml' in names:
        for item in _part(box, 'xl/sharedStrings.xml'):
            # rPh: 한자 위에 붙는 읽는 소리
            shared.append(''.join(t.text or '' for part in item if _tag(part) != 'rPh' for t in part.iter() if _tag(t) == 't'))
    styles, count = _styles(box), 0
    for sheet in (n for n in book.iter() if _tag(n) == 'sheet'):
        target = links.get(_attr(sheet, 'id'), '')
        path = target.lstrip('/') if target.startswith('/') else 'xl/' + target
        if sheet.get('state', 'visible') != 'visible' or path not in names or 'worksheets' not in path:
            continue
        count += 1
        out.add(f"\n[시트: {' '.join(sheet.get('name', '').split())}]\n")
        for row in (r for r in _part(box, path).iter() if _tag(r) == 'row'):
            cells = {}
            for i, cell in enumerate((c for c in row if _tag(c) == 'c'), 1):
                kind = cell.get('t')
                raw = next((v.text or '' for v in cell if _tag(v) == 'v'), '')
                if kind == 's':
                    raw = shared[int(raw)] if raw.isdigit() and int(raw) < len(shared) else ''
                elif kind == 'inlineStr':
                    raw = ''.join(t.text or '' for t in cell.iter() if _tag(t) == 't')
                elif kind == 'b':
                    raw = 'TRUE' if raw == '1' else 'FALSE'
                elif kind in (None, 'n') and raw:
                    look = styles.get(cell.get('s', '0'))
                    raw = _excel_date(raw, base) if look == 'date' else _number(raw, look == 'percent')
                if raw:
                    cells[_column(cell.get('r')) or i] = ' '.join(raw.split())
            if cells:
                # 비어 있는 앞 칸도 자리를 지킴 (열이 어긋나지 않게). 아주 먼 칸은 그만큼 벌리지 않음
                last = max(cells)
                out.add(('\t'.join(cells.get(i, '') for i in range(1, last + 1)) if last <= 200 else '\t'.join(cells[i] for i in sorted(cells))) + '\n')
    return '시트', count


def read_table_page(data, out):
    """은행·쇼핑몰이 주는 '.xls'는 이름만 엑셀이고 속은 웹페이지 표이거나 탭으로 나눈 글인 때가 많음"""
    text = decode(data)
    if '<t' not in text.lower():
        out.add(text)
        return '', 0
    from bs4 import BeautifulSoup
    page = BeautifulSoup(text, 'html.parser')
    for junk in page(['script', 'style', 'head']):
        junk.decompose()
    for row in page.find_all('tr'):
        if not row.find('tr'):
            out.add('\t'.join(' '.join(c.get_text(' ').split()) for c in row.find_all(['td', 'th'])) + '\n')
    return '', 0


# ==========================================
# 한글 (hwp 5): OLE 안의 BodyText/Section0.. 이 줄지은 기록(record)
# ==========================================
PARA_TEXT, CTRL_HEADER, LIST_HEADER, TABLE = 67, 71, 72, 77
WIDE = {1, 2, 3, 4, 5, 6, 7, 8, 9, 11, 12, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23}      # 글자 8개 자리를 차지하는 조절 문자
HWP_CHARS = {9: '\t', 10: '\n', 24: '-', 30: ' ', 31: ' '}


def _hwp_text(data):
    codes, text, i = struct.unpack(f'<{len(data) // 2}H', data[:len(data) // 2 * 2]), [], 0
    while i < len(codes):
        code = codes[i]
        if code >= 32:
            start = i
            while i < len(codes) and codes[i] >= 32:
                i += 1
            text.append(struct.pack(f'<{i - start}H', *codes[start:i]).decode('utf-16-le', 'replace'))
            continue
        text.append(HWP_CHARS.get(code, ''))
        i += 8 if code in WIDE else 1
    return ''.join(text)


def _records(data):
    at = 0
    while at + 4 <= len(data):
        head = struct.unpack_from('<I', data, at)[0]
        at += 4
        tag, level, size = head & 0x3ff, head >> 10 & 0x3ff, head >> 20
        if size == 0xfff and at + 4 <= len(data):
            size = struct.unpack_from('<I', data, at)[0]
            at += 4
        yield tag, level, data[at:at + size]
        at += size


def read_hwp(data, out):
    if data[:4] == b'PK\x03\x04':                          # 이름만 hwp인 hwpx
        return read_hwpx(data, out)
    import olefile
    if not olefile.isOleFile(io.BytesIO(data)):
        raise DocError('오래된(한글 97 이전) 문서이거나 깨진 파일이에요. 한글에서 새로 저장해 다시 붙여 주세요.' if data.startswith(b'HWP Document') else '한글 문서가 아니에요.')
    with olefile.OleFileIO(io.BytesIO(data)) as ole:
        if not ole.exists('FileHeader'):
            raise DocError('한글 문서가 아니에요.')
        flags = struct.unpack_from('<I', ole.openstream('FileHeader').read(), 36)[0]
        if flags & 2:
            raise DocError('암호가 걸린 한글 문서예요. 암호를 풀고 다시 붙여 주세요.')
        if flags & 4:
            raise DocError('배포용으로 잠근 한글 문서라 읽을 수 없어요. PDF로 저장해 붙여 주세요.')
        numbers = sorted(int(e[1][7:]) for e in ole.listdir() if len(e) == 2 and e[0] == 'BodyText' and re.fullmatch(r'Section\d+', e[1]))
        for number in numbers:
            body = ole.openstream(f'BodyText/Section{number}').read()
            if flags & 1:
                body = zlib.decompressobj(-15).decompress(body, MAX_PART)
            _hwp_section(body, out)
    return '', 0


def _hwp_section(body, out):
    """표의 칸은 (몇째 줄, 몇째 칸)이 칸 머리(LIST_HEADER)에 있음: 줄이 바뀌면 줄바꿈, 같은 줄이면 탭"""
    tables = []                                            # 안에 있는 표들 [깊이, 지금 줄, 칸의 첫 문단인지]
    for tag, level, data in _records(body):
        while tables and level <= tables[-1][0]:
            tables.pop()
            out.add('\n')
        if tag == TABLE:
            tables.append([level - 1, None, True])
        elif tag == LIST_HEADER and tables and level == tables[-1][0] + 1 and len(data) >= 12:
            row = struct.unpack_from('<H', data, 10)[0]
            if tables[-1][1] is not None:
                out.add('\t' if row == tables[-1][1] else '\n')
            tables[-1][1:] = [row, True]
        elif tag == PARA_TEXT:
            text = _hwp_text(data)
            if not tables:
                out.add(text.rstrip('\n') + '\n')
            elif text.strip():
                out.add(('' if tables[-1][2] else ' ') + ' '.join(text.split()))
                tables[-1][2] = False
    if tables:
        out.add('\n')


# ==========================================
# PDF·텍스트
# ==========================================
def read_pdf(data, out):
    import logging
    import pypdf
    from pypdf.errors import PyPdfError
    logging.getLogger('pypdf').setLevel(logging.CRITICAL)
    try:
        book = pypdf.PdfReader(io.BytesIO(data))
        if book.is_encrypted and not book.decrypt(''):     # 인쇄·복사만 막은 문서는 빈 암호로 열림
            raise DocError('암호가 걸린 PDF예요. 암호를 풀고 다시 붙여 주세요.')
        count = len(book.pages)
    except (PyPdfError, ValueError, KeyError, TypeError, AttributeError, RecursionError) as e:
        if isinstance(e, DocError):
            raise
        raise DocError('PDF가 깨져 있어 읽을 수 없어요.') from None
    found = False
    try:
        for i in range(count):
            out.add(f'\n[{i + 1}쪽]\n')
            try:
                text = book.pages[i].extract_text() or ''
            except Full:
                raise
            except Exception:                              # 한 쪽이 깨져도 나머지는 읽음
                text = ''
            found = found or bool(text.strip())
            out.add(text + '\n')
    except Full:
        found = True
        raise
    finally:
        out.count = ('쪽', count)
    if not found:
        raise DocError('글자가 없는 PDF예요(스캔한 그림). 필요한 쪽을 사진으로 찍거나 화면을 잘라 사진으로 붙여 주세요.')
    return '쪽', count


def decode(data):
    if data.startswith((b'\xff\xfe', b'\xfe\xff')):
        return data.decode('utf-16', 'replace')
    for name in ('utf-8-sig', 'cp949'):
        try:
            return data.decode(name)
        except UnicodeDecodeError:
            pass
    return data.decode('utf-8', 'replace')


def _plain(data):
    if b'\0' in data[:4096] and not data.startswith((b'\xff\xfe', b'\xfe\xff')):
        raise DocError('글자로 된 파일이 아니에요.')
    return decode(data)


def read_text(data, out):
    out.add(_plain(data))
    return '', 0


# ==========================================
# 태그로 된 글: 전자공시(DART) 보고서 XML, 긴 웹페이지
# ==========================================
class Tagged(HTMLParser):
    """태그를 빼고 제목·글·표만. 공시 XML은 문법이 어긋난 것이 있어(글 속의 & 등) 느슨하게 읽음"""
    CELLS = ('td', 'th', 'te', 'tu')          # te·tu: 공시 XML의 값이 든 칸
    BLOCKS = ('p', 'div', 'li', 'br', 'table', 'section', 'article', 'dt', 'dd', 'pre', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6',
              'document-name', 'company-name', 'cover-title', 'img-caption', 'pgbrk')

    def __init__(self, out, page):
        super().__init__(convert_charrefs=True)
        self.out = out
        self.quiet = ('script', 'style', 'noscript', 'template', 'a-title') if page else ('summary', 'formula-version', 'img')
        self.hush, self.words = None, []
        self.sections = []                    # 열린 section마다 제목이 나왔는지. 그 뒤의 제목은 한 단계 아래 (재무제표 주석 하나하나)
        self.tables = []                      # 열린 표마다 {row: 지금 줄, held: 위에서 내려온 합친 칸}
        self.cell = None                      # 지금 칸 {words, down, across, inner: 칸 속에 열린 표의 수 (속의 표는 그 칸의 글로)}

    def _say(self, before='', after='\n'):
        text = ' '.join(''.join(self.words).split())
        self.words = []
        if text:
            self.out.add(before + text + after)

    def handle_starttag(self, tag, attrs):
        if self.hush:
            return
        if tag in self.quiet:
            self.hush = tag
        elif tag.startswith('section-'):
            self.sections.append(False)
        elif self.cell and (tag == 'table' or self.cell['inner']):
            self.cell['inner'] += tag == 'table'
            self.cell['words'].append(' ')
        elif tag == 'table':
            self._say()
            self.tables.append({'row': None, 'held': {}})
        elif tag == 'tr' and self.tables:
            self._end_row()                   # 웹페이지는 칸·줄을 닫지 않고 다음 것을 여는 때가 많음
            self._say()
            self.tables[-1]['row'] = []
        elif tag in self.CELLS and self.tables and self.tables[-1]['row'] is not None:
            self._end_cell()
            size = {k: int(v) for k, v in attrs if k in ('rowspan', 'colspan') and str(v).isdigit()}
            self.cell = {'words': [], 'down': min(size.get('rowspan', 1), 1000), 'across': min(size.get('colspan', 1), 100), 'inner': 0}
        elif tag == 'a-title' or tag in self.BLOCKS:
            if self.cell:
                self.cell['words'].append(' ')
            else:
                self._say()

    def handle_endtag(self, tag):
        if self.hush:
            self.hush = None if tag == self.hush else self.hush
        elif self.cell and self.cell['inner']:
            self.cell['inner'] -= tag == 'table'
            self.cell['words'].append(' ')
        elif tag.startswith('section-'):
            del self.sections[-1:]
        elif tag == 'a-title':
            if not self.cell:
                level = len(self.sections)
                if self.sections:
                    level += self.sections[-1]
                    self.sections[-1] = True
                self._say(f'\n[제목{min(max(level, 1), 9)}: ', ']\n')
        elif tag in self.CELLS:
            self._end_cell()
        elif tag == 'tr' and self.tables:
            self._end_row()
        elif tag == 'table' and self.tables:
            self._end_row()
            self.tables.pop()
            self.out.add('\n')
        elif tag in self.BLOCKS and not self.cell:
            self._say()

    def handle_data(self, data):
        if not self.hush:
            (self.cell['words'] if self.cell else self.words).append(data)

    def _held(self, table):
        """위 줄에서 내려온 합친 칸을 지금 줄의 그 자리에 다시 적음: 줄마다 무엇의 값인지 알 수 있게"""
        row, held = table['row'], table['held']
        while len(row) in held:
            at = len(row)
            text, left = held[at]
            row.append(text)
            if left > 1:
                held[at] = (text, left - 1)
            else:
                del held[at]

    def _end_cell(self):
        if not self.cell:
            return
        cell, table = self.cell, self.tables[-1]
        self.cell = None
        self._held(table)
        text = ' '.join(''.join(cell['words']).split())
        for i in range(cell['across']):
            if cell['down'] > 1:
                table['held'][len(table['row'])] = ('' if i else text, cell['down'] - 1)
            table['row'].append('' if i else text)

    def _end_row(self):
        self._end_cell()
        table = self.tables[-1]
        if table['row'] is None:
            return
        self._held(table)
        if any(table['row']):
            self.out.add('\t'.join(table['row']).rstrip('\t') + '\n')
        table['row'] = None

    def close(self):
        super().close()
        if self.tables:
            self._end_row()
        self._say()


def _untag(text, out, page):
    # title은 HTMLParser가 속의 태그를 글자로 다루는 이름이라 바꿔서 읽음. &cr;: 공시 XML의 줄바꿈
    if not page and re.search(r'>[\d. ]*연결재무제표<', text):
        # 공시에서 '연결'이 안 붙은 재무제표는 별도 재무제표인데, 그 말이 어디에도 없어 AI가 모름
        text = re.sub(r'(?i)(<title\b[^>]*>[\d. ]*재무제표(?: 주석)?)(?=</title>)', r'\1 (별도)', text)
    reader = Tagged(out, page)
    reader.feed(re.sub(r'(?i)(</?)title\b', r'\1a-title', text).replace('&cr;', ' '))
    reader.close()
    return '', 0


def read_xml(data, out):
    text = _plain(data)
    if re.search(r'<(?:DOCUMENT-NAME|TR|tr)\b', text):
        return _untag(text, out, False)
    out.add(text)                             # 설정·자료 XML은 태그와 속성이 곧 내용
    return '', 0


def read_page(data, out):
    text = _plain(data)
    if len(text) > LONG_PAGE:
        return _untag(text, out, True)
    out.add(text)
    return '', 0


READERS = {'xml': read_xml, 'html': read_page, 'htm': read_page, 'pdf': read_pdf, 'docx': read_docx, 'xlsx': read_xlsx, 'xlsm': read_xlsx, 'xls': read_xlsx, 'pptx': read_pptx, 'hwp': read_hwp, 'hwpx': read_hwpx}


def read(data, ext):
    """→ {text, unit(쪽·장·시트 또는 ''), count, cut(너무 길어 뒤를 버렸는지)}"""
    out, cut = Out(), False
    try:
        unit, count = READERS.get(ext, read_text)(data, out)
    except Full:
        cut = True
        unit, count = getattr(out, 'count', ('', 0))
    text = out.text()
    if not MARK.sub('', text).strip():
        raise DocError('문서에 글자가 없어요.')
    return {'text': text, 'unit': unit, 'count': count, 'cut': cut}


# ==========================================
# 따로 띄우기
# ==========================================
def extract(path, ext):
    """path의 문서를 다른 프로세스에서 읽음 (read와 같은 답). 읽지 못하면 DocError"""
    if ext in OLD:
        raise DocError(f'옛 형식(.{ext})은 읽을 수 없어요. {OLD[ext]} 저장해 다시 붙여 주세요.')
    if ext not in EXTS:
        raise DocError('붙일 수 없는 파일이에요. PDF·워드·엑셀·파워포인트·한글·텍스트 파일을 붙여 주세요.')
    try:
        done = subprocess.run([sys.executable, '-X', 'utf8', os.path.abspath(__file__), path, ext], capture_output=True, timeout=TIMEOUT, stdin=subprocess.DEVNULL)
        got = json.loads(done.stdout)
    except subprocess.TimeoutExpired:
        raise DocError('문서를 읽는 데 너무 오래 걸려 멈췄어요. 필요한 부분만 나눠 붙여 주세요.') from None
    except ValueError:                                     # 메모리가 모자라 죽음
        raise DocError('문서가 너무 크거나 깨져 있어 읽을 수 없어요.') from None
    if 'error' in got:
        raise DocError(got['error'])
    return got


def _hold_back():
    """메모리를 정해 두고, 그래도 모자라면 웹서버보다 이 프로세스가 먼저 죽게 (리눅스)"""
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (MEMORY, MEMORY))
        with open('/proc/self/oom_score_adj', 'w', encoding='ascii') as f:
            f.write('1000')
    except (ImportError, OSError, ValueError):
        pass


if __name__ == '__main__':
    _hold_back()
    try:
        with open(sys.argv[1], 'rb') as file:
            answer = read(file.read(), sys.argv[2])
    except DocError as error:
        answer = {'error': str(error)}
    except Exception as error:
        print(repr(error), file=sys.stderr)
        answer = {'error': '문서를 읽지 못했어요. 파일이 깨졌거나 모르는 형식이에요.'}
    sys.stdout.write(json.dumps(answer))
