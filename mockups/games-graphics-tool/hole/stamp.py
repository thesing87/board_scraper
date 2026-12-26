"""꿀꺽 구멍의 글꼴과 판 번호를 새로 적음. 화면 글이나 app/static/hole/의 그림·모양을 고칠 때마다 돌림
- 화면에 나오는 글자만 담은 글꼴(app/static/hole/jua.woff2)과 그 글자 목록(jua.txt)을 만들고 hole.css의 판 번호를 바꿈
- 그림(webp)과 모양(m-*.bin)이 바뀌었으면 hole-stages.js의 V를 바꿈 (card·icon·share는 쓰는 화면에 따로 적힌 번호)
output/art_tool에서  venv/Scripts/python.exe -X utf8 ../../mockups/games-graphics-tool/hole/stamp.py  (전체 글꼴은 font_jua/Jua-Regular.ttf, OFL)
그림과 모양만 바꿨으면 stamp.py --art (글꼴은 그대로 두고 V만. fontTools와 전체 글꼴이 없어도 됨)"""
import glob, hashlib, os, re, sys
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..'))
S, OUT = os.path.join(ROOT, 'app', 'static'), os.path.join(ROOT, 'app', 'static', 'hole')


def put(name, pattern, new):
    path = os.path.join(S, name)
    t = open(path, encoding='utf-8', newline='').read()
    t, n = re.subn(pattern, new, t)
    assert n == 1, (name, n)
    open(path, 'w', encoding='utf-8', newline='').write(t)


def font():
    from fontTools import subset
    text = ''.join(open(f, encoding='utf-8').read() for f in glob.glob(os.path.join(S, 'hole*')) if os.path.isfile(f))
    use = ''.join(sorted({c for c in text if ord(c) > 31} | set('0123456789가나다라마바사아자차카타파하')))
    o = subset.Options()
    o.flavor, o.layout_features = 'woff2', ['*']
    f = subset.load_font(os.path.join(ROOT, 'output', 'art_tool', 'font_jua', 'Jua-Regular.ttf'), o)
    s = subset.Subsetter(o)
    s.populate(text=use)
    s.subset(f)
    subset.save_font(f, os.path.join(OUT, 'jua.woff2'), o)
    open(os.path.join(OUT, 'jua.txt'), 'w', encoding='utf-8', newline='').write(use)
    put('hole.css', r'jua\.woff2\?v=\w+"', f'jua.woff2?v={hashlib.md5(use.encode()).hexdigest()[:8]}"')
    print('글꼴', len(use), '자', os.path.getsize(os.path.join(OUT, 'jua.woff2')) // 1024, 'KB')


if '--art' not in sys.argv:
    font()
h = hashlib.md5()
for p in sorted(glob.glob(os.path.join(OUT, '*.webp')) + glob.glob(os.path.join(OUT, '*.bin'))):
    if os.path.basename(p) not in ('card.webp', 'icon.webp'):
        h.update(os.path.basename(p).encode() + open(p, 'rb').read())
put('hole-stages.js', r"const V = '\w+'", f"const V = '{h.hexdigest()[:8]}'")
print('그림과 모양', h.hexdigest()[:8])
