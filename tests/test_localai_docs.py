"""로컬 AI에 붙인 문서에서 글자 꺼내기 (app/localai_docs.py): 워드·엑셀·파워포인트·한글(hwp, hwpx)·PDF·텍스트.
시험할 문서는 여기서 형식대로 만들어 씀 (hwp는 OLE 파일을 직접 짬)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import io, struct, tempfile, zipfile, zlib
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
import localai_docs as docs


def refused(data, ext, part):
    try:
        docs.read(data, ext)
    except docs.DocError as e:
        assert part in str(e), str(e)
    else:
        raise AssertionError('거절해야 함: ' + part)


def packed(**parts):
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        for name, text in parts.items():
            z.writestr(name.replace('__', '/').replace('_xml', '.xml'), text)
    return out.getvalue()


def ole(streams):
    """작은 OLE 파일: 512바이트 칸, 모든 흐름을 4096바이트 넘게 늘려 보통 칸에 (작은 흐름용 칸을 따로 짜지 않게)"""
    sectors, fat, folders = [], [], {}

    def put(data):
        data = data.ljust(4096, b'\0')
        start = len(sectors)
        for i in range(0, max(1, len(data)), 512):
            sectors.append(data[i:i + 512].ljust(512, b'\0'))
            fat.append(len(sectors))
        fat[-1] = 0xfffffffe
        return start
    entries = [['Root Entry', 5, 0xffffffff, 0xffffffff, 0xfffffffe, 0]]
    for path, data in streams.items():
        parent = 0
        *up, name = path.split('/')
        for folder in up:
            if folder not in folders:
                folders[folder] = len(entries)
                entries.append([folder, 1, 0xffffffff, 0xffffffff, 0, 0, 0])
            parent = folders[folder]
        entries.append([name, 2, 0xffffffff, 0xffffffff, put(data), max(4096, len(data)), parent])
    last = {}
    for i, e in enumerate(entries[1:], 1):          # 형제는 오른쪽으로만 이음
        if e[6] in last:
            entries[last[e[6]]][2] = i
        else:
            entries[e[6]][3] = i
        last[e[6]] = i
    directory = b''
    for name, kind, right, child, start, size, *_ in entries:
        raw = name.encode('utf-16-le') + b'\0\0'
        directory += raw.ljust(64, b'\0') + struct.pack('<HBBIII', len(raw), kind, 1, 0xffffffff, right, child) + b'\0' * 36 + struct.pack('<IQ', start, size)
    first_dir = put(directory)
    fat_at = len(sectors)
    fat.append(0xfffffffd)
    assert len(fat) <= 128
    sectors.append(struct.pack('<128I', *fat, *[0xffffffff] * (128 - len(fat))))
    head = b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1' + b'\0' * 16 + struct.pack('<HHHHH', 0x3e, 3, 0xfffe, 9, 6) + b'\0' * 6
    head += struct.pack('<IIIIIIIII', 0, 1, first_dir, 0, 4096, 0xfffffffe, 0, 0xfffffffe, 0) + struct.pack('<109I', fat_at, *[0xffffffff] * 108)
    return head + b''.join(sectors)


# ---- 워드: 표는 탭으로, 지운 글·같은 글 두 번(글상자의 옛 모습)은 빼고
W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"'
run = lambda t: f'<w:r><w:t>{t}</w:t></w:r>'
cell = lambda t: f'<w:tc><w:p>{run(t)}</w:p></w:tc>'
word = packed(word__document_xml=f'''<w:document {W}><w:body>
<w:p><w:pPr><w:tabs><w:tab w:val="left"/></w:tabs></w:pPr>{run('첫')}<w:r><w:tab/><w:t>줄</w:t></w:r></w:p>
<w:tbl><w:tr>{cell('항목')}{cell('금액')}</w:tr><w:tr>{cell('보증금')}{cell('5,000')}</w:tr></w:tbl>
<w:p><w:del><w:r><w:delText>지운 글</w:delText></w:r></w:del>{run('남은 글')}</w:p>
<w:p><w:r><mc:AlternateContent><mc:Choice><w:p>{run('상자')}</w:p></mc:Choice><mc:Fallback><w:p>{run('상자')}</w:p></mc:Fallback></mc:AlternateContent></w:r></w:p>
</w:body></w:document>''')
got = docs.read(word, 'docx')
assert got == {'text': '첫\t줄\n항목\t금액\n보증금\t5,000\n\n남은 글\n상자', 'unit': '', 'count': 0, 'cut': False}, got
refused(packed(a_xml='<a/>'), 'docx', '워드 문서가 아니')
refused(b'PK\x03\x04broken', 'docx', '깨져')

# ---- 엑셀: 날짜·시각·퍼센트는 보이는 대로, 숨긴 시트는 빼고, 빈 칸의 자리를 지킴
S = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
sheets = dict(xl__workbook_xml=f'<workbook {S}><sheets><sheet name="관리비" r:id="r1"/><sheet name="숨김" state="hidden" r:id="r2"/><sheet name="둘째" r:id="r3"/></sheets></workbook>',
              xl__styles_xml=f'<styleSheet {S}><numFmts><numFmt numFmtId="176" formatCode="yyyy&quot;년&quot; h:mm"/><numFmt numFmtId="177" formatCode="#,##0&quot;day&quot;"/></numFmts>'
                             '<cellXfs><xf numFmtId="0"/><xf numFmtId="14"/><xf numFmtId="176"/><xf numFmtId="177"/><xf numFmtId="9"/><xf numFmtId="20"/></cellXfs></styleSheet>',
              xl__sharedStrings_xml=f'<sst {S}><si><t>날짜</t></si><si><r><t>금</t></r><r><t>액</t></r><rPh><t>읽기</t></rPh></si></sst>',
              xl__worksheets__sheet1_xml=f'''<worksheet {S}><sheetData><row><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>
<row><c r="A2" s="1"><v>46359</v></c><c r="B2"><v>0.30000000000000004</v></c><c r="D2" t="str"><v>많음</v></c></row>
<row><c r="A3" s="2"><v>46027.5</v></c><c r="B3" s="3"><v>12</v></c><c r="C3" s="4"><v>0.15</v></c><c r="D3" s="5"><v>0.604166666666667</v></c><c r="E3" t="b"><v>1</v></c></row></sheetData></worksheet>''',
              xl__worksheets__sheet2_xml=f'<worksheet {S}><sheetData><row><c r="A1"><v>777</v></c></row></sheetData></worksheet>',
              xl__worksheets__sheet3_xml=f'<worksheet {S}><sheetData><row><c r="B1" t="inlineStr"><is><t>안쪽 글</t></is></c></row></sheetData></worksheet>')
sheets['xl___rels__workbook.xml.rels'.replace('___rels', '__@rels')] = ''.join(['<Relationships>', *(f'<Relationship Id="r{i}" Target="worksheets/sheet{i}.xml"/>' for i in (1, 2, 3)), '</Relationships>'])


def book(parts):
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w') as z:
        for name, text in parts.items():
            z.writestr(name.replace('__', '/').replace('_xml', '.xml').replace('@', '_'), text)
    return out.getvalue()


got = docs.read(book(sheets), 'xlsx')
assert (got['unit'], got['count']) == ('시트', 2), got
assert got['text'] == '[시트: 관리비]\n날짜\t금액\n2026-12-03\t0.3\t\t많음\n2026-01-05 12:00\t12\t15%\t14:30\tTRUE\n\n[시트: 둘째]\n\t안쪽 글', repr(got['text'])
bank = '<html><head><title>x</title></head><table><tr><th>거래일</th><th>금액</th></tr><tr><td>12-01</td><td>1,000 원</td></tr></table></html>'.encode('cp949')
assert docs.read(bank, 'xls')['text'] == '거래일\t금액\n12-01\t1,000 원'                      # 은행이 주는 '이름만 xls'
refused(ole({'Workbook': b'x' * 600}), 'xls', '새 형식')
refused(ole({'EncryptedPackage': b'x' * 600}), 'xlsx', '암호')

# ---- 파워포인트: 장 번호 차례대로 (slide10이 slide2보다 뒤)
A = 'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'
slide = lambda t: f'<s {A}><a:p><a:r><a:t>{t}</a:t></a:r></a:p></s>'
got = docs.read(packed(**{f'ppt__slides__slide{i}_xml': slide(f'제목 {i}') for i in (10, 2, 1)}), 'pptx')
assert got['text'] == '[1장]\n제목 1\n\n[2장]\n제목 2\n\n[3장]\n제목 10' and got['count'] == 3, got

# ---- 한글 hwpx
H = 'xmlns:hp="http://www.hancom.co.kr/hwpml/2011/paragraph"'
hrun = lambda t: f'<hp:p><hp:run><hp:t>{t}</hp:t></hp:run></hp:p>'
hcell = lambda t: f'<hp:tc><hp:subList>{hrun(t)}</hp:subList></hp:tc>'
hwpx = packed(Contents__section0_xml=f'<sec {H}>{hrun("안녕<hp:tab/>한글<hp:lineBreak/>둘째")}<hp:p><hp:run><hp:tbl><hp:tr>{hcell("가")}{hcell("나")}</hp:tr></hp:tbl></hp:run></hp:p></sec>')
assert docs.read(hwpx, 'hwpx')['text'] == '안녕\t한글\n둘째\n가\t나'
assert docs.read(hwpx, 'hwp')['text'].startswith('안녕')                                     # 이름만 hwp

# ---- 한글 hwp 5: 조절 문자는 8글자 자리, 표는 칸 머리의 줄 번호로, 큰 기록은 길이를 따로 적음
def record(tag, level, data):
    if len(data) >= 0xfff:
        return struct.pack('<II', tag | level << 10 | 0xfff << 20, len(data)) + data
    return struct.pack('<I', tag | level << 10 | len(data) << 20) + data


u = lambda t: t.encode('utf-16-le')
wide = lambda code: struct.pack('<8H', code, 1, 2, 3, 4, 5, 6, code)
hcell5 = lambda row, col, t: record(docs.LIST_HEADER, 2, struct.pack('<HHIHHHH', 1, 0, 0, col, row, 1, 1)) + record(docs.PARA_TEXT, 3, u(t) + b'\r\0')
body = (record(66, 0, b'\0' * 22) + record(docs.PARA_TEXT, 1, wide(2) + u('제목') + wide(9) + u('탭') + b'\r\0')
        + record(docs.PARA_TEXT, 1, wide(11) + b'\r\0') + record(docs.CTRL_HEADER, 1, b' lbt') + record(docs.TABLE, 2, b'\0' * 20)
        + hcell5(0, 0, '항목') + hcell5(0, 1, '금액') + hcell5(1, 0, '관리비') + hcell5(1, 1, '3,000')
        + record(66, 0, b'\0' * 22) + record(docs.PARA_TEXT, 1, u('긴 글 ' + '가' * 3000) + b'\r\0'))
squeeze = zlib.compressobj(wbits=-15)
flat = squeeze.compress(body) + squeeze.flush()
header = lambda flags: b'HWP Document File'.ljust(32, b'\0') + struct.pack('<II', 0x05010000, flags) + b'\0' * 216
got = docs.read(ole({'FileHeader': header(1), 'BodyText/Section0': flat, 'BodyText/Section1': flat}), 'hwp')['text']
assert got.startswith('제목\t탭\n\n항목\t금액\n관리비\t3,000\n긴 글 가가') and got.count('제목') == 2 and got.count('가') == 6000, got[:200]
assert docs.read(ole({'FileHeader': header(0), 'BodyText/Section0': body}), 'hwp')['text'].startswith('제목')
refused(ole({'FileHeader': header(3), 'BodyText/Section0': flat}), 'hwp', '암호')
refused(ole({'FileHeader': header(5), 'BodyText/Section0': flat}), 'hwp', '배포용')
refused(b'HWP Document File V3.00', 'hwp', '새로 저장')

# ---- PDF: 쪽마다 표시. 암호·글자 없음은 이유를 알려 주고, 인쇄만 막은 것은 읽음
import pypdf
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject


def pdf(pages, password=None, owner='own'):
    w = pypdf.PdfWriter()
    for text in pages:
        page = w.add_blank_page(300, 300)
        font = DictionaryObject({NameObject('/Type'): NameObject('/Font'), NameObject('/Subtype'): NameObject('/Type1'), NameObject('/BaseFont'): NameObject('/Helvetica')})
        page[NameObject('/Resources')] = DictionaryObject({NameObject('/Font'): DictionaryObject({NameObject('/F1'): font})})
        stream = DecodedStreamObject()
        stream.set_data(f'BT /F1 12 Tf 20 200 Td ({text}) Tj ET'.encode() if text else b'')
        page[NameObject('/Contents')] = w._add_object(stream)
    if password is not None:
        w.encrypt(password, owner, algorithm='AES-256')
    out = io.BytesIO()
    w.write(out)
    return out.getvalue()


assert docs.read(pdf(['One', 'Two']), 'pdf') == {'text': '[1쪽]\nOne\n\n[2쪽]\nTwo', 'unit': '쪽', 'count': 2, 'cut': False}
assert 'One' in docs.read(pdf(['One'], ''), 'pdf')['text']
refused(pdf(['One'], 'secret'), 'pdf', '암호')
refused(pdf(['', '']), 'pdf', '스캔')
refused(b'%PDF-1.7 broken', 'pdf', '깨져')

# ---- 전자공시(DART) XML: 태그를 빼고 제목(깊이)·글·표만. 합친 칸은 줄마다 풀어 적고, 문법이 어긋나도(T&L) 읽음
dart = '''<?xml version="1.0" encoding="utf-8"?>
<DOCUMENT><DOCUMENT-NAME ACODE="11012">반기보고서</DOCUMENT-NAME><FORMULA-VERSION>6.7</FORMULA-VERSION><SUMMARY><EXTRACTION ACODE="X">숨은값</EXTRACTION></SUMMARY>
<BODY><SECTION-1><TITLE ATOC="Y">III. 재무</TITLE><P>"T&L Co." 와&cr;<SPAN USERMARK="B">1 < 2</SPAN> &lt;참고&gt;</P>
<SECTION-2><TITLE>2. <SPAN>주석</SPAN></TITLE><LIBRARY><TITLE>9. 유형자산</TITLE>
<TABLE><THEAD><TR><TH ROWSPAN="2">연도</TH><TH COLSPAN="2">보수</TH></TR><TR><TH>이사</TH><TH>감사</TH></TR></THEAD>
<TBODY><TR><TD ROWSPAN="2">당기</TD><TE>4<P>명</P></TE><TU>1</TU></TR><TR><TD>4,000</TD><TD></TD></TR><TR><TD></TD><TD></TD><TD></TD></TR></TBODY></TABLE>
<IMG WIDTH="5">확인서.jpg</IMG></LIBRARY></SECTION-2></SECTION-1><SECTION-1><TITLE>IV. 의견</TITLE><P>끝</P></SECTION-1></BODY></DOCUMENT>'''
want = '''반기보고서

[제목1: III. 재무]
"T&L Co." 와 1 < 2 <참고>

[제목2: 2. 주석]

[제목3: 9. 유형자산]
연도\t보수
연도\t이사\t감사
당기\t4 명\t1
당기\t4,000

[제목1: IV. 의견]
끝'''
got = docs.read(dart.encode(), 'xml')
assert got == {'text': want, 'unit': '', 'count': 0, 'cut': False}, got['text']
assert docs.read(dart.replace('utf-8', 'euc-kr').encode('cp949'), 'xml')['text'] == want
# '연결'이 안 붙은 재무제표는 별도라고 적어 줌 (연결재무제표도 있는 보고서에서만)
both = '<DOCUMENT><DOCUMENT-NAME>보고서</DOCUMENT-NAME><TITLE>2. 연결재무제표</TITLE><TITLE ATOC="Y">4. 재무제표</TITLE><TITLE>5. 재무제표 주석</TITLE><P>재무제표</P></DOCUMENT>'
assert docs.read(both.encode(), 'xml')['text'].split('\n\n')[2:] == ['[제목1: 4. 재무제표 (별도)]', '[제목1: 5. 재무제표 주석 (별도)]\n재무제표']
assert '별도' not in docs.read(both.replace('2. 연결', '2. ').encode(), 'xml')['text']
# 표가 없는 자료 XML과 짧은 웹페이지는 태그째 (속성이 곧 내용이거나 코드를 묻는 것일 수 있음). 긴 웹페이지는 태그를 뺌
assert docs.read(b'<set><item name="a" value="3"/></set>', 'xml')['text'] == '<set><item name="a" value="3"/></set>'
page = '<html><head><title>탭</title><style>p{}</style><script>var x="<p>";</script><body><h1>큰 제목</h1><p>글<br>둘째<table><tr><td>가<td>나<tr><td>다</table>' + '<p class="long">채움</p>' * 4000
assert docs.read('<p>코드</p>'.encode(), 'html')['text'] == '<p>코드</p>'
assert docs.read(page.encode(), 'htm')['text'].startswith('큰 제목\n글\n둘째\n가\t나\n다\n\n채움\n채움'), docs.read(page.encode(), 'htm')['text'][:80]
assert docs.read(b'<TABLE><TR><TD>a<TABLE><TR><TD>b</TD><TD>c</TD></TR></TABLE>d</TD><TD>e</TD></TR><TR><TD>f', 'xml')['text'] == 'a b c d\te\nf'

# ---- 텍스트: 한국어 윈도우 글자(cp949)도, 아주 긴 글은 앞부분만 보관
assert docs.read('이름,나이'.encode('cp949'), 'csv')['text'] == '이름,나이' and docs.read('메모'.encode('utf-16'), 'txt')['text'] == '메모'
refused(b'\x7fELF\0\0', 'txt', '글자로 된')
refused(b' \n ', 'txt', '글자가 없')
long = docs.read(('가나다라 ' * 200_000).encode(), 'txt')
assert long['cut'] and len(long['text']) <= docs.MAX_CHARS

# ---- 따로 띄워 읽기: 같은 답, 모르는 형식과 옛 형식은 띄우지 않고 거절. 오래 걸리면 멈춤
path = os.path.join(tempfile.mkdtemp(), 'doc.bin')
with open(path, 'wb') as f:
    f.write(word)
assert docs.extract(path, 'docx') == docs.read(word, 'docx')
for ext, why in (('exe', '붙일 수 없는'), ('doc', '.docx로'), ('pdf', '깨져')):
    try:
        docs.extract(path, ext)
        raise AssertionError(ext)
    except docs.DocError as e:
        assert why in str(e), str(e)
docs.TIMEOUT = 0.01
try:
    docs.extract(path, 'docx')
    raise AssertionError('멈춰야 함')
except docs.DocError as e:
    assert '오래 걸려' in str(e)
print('로컬 AI 문서 읽기: 워드·엑셀·파워포인트·한글·PDF·텍스트 모두 통과')
