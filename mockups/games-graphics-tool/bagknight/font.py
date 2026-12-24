"""배낭 기사 화면에 나오는 글자만 담은 글꼴(app/static/bagknight/jua.woff2)과 그 글자 목록(jua.txt)을 다시 만들고, bagknight.css의 판 번호를 바꿈. 글을 고칠 때마다 돌림
output/art_tool에서  venv/Scripts/python.exe -X utf8 ../../mockups/games-graphics-tool/bagknight/font.py  (전체 글꼴은 font_jua/Jua-Regular.ttf, OFL)"""
import glob, hashlib, os, re
from fontTools import subset
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..'))
S, OUT = os.path.join(ROOT, 'app', 'static'), os.path.join(ROOT, 'app', 'static', 'bagknight')
files = [f for f in glob.glob(os.path.join(S, 'bagknight*')) if os.path.isfile(f) and not f.endswith('-art.js')] + [os.path.join(ROOT, 'app', 'bagknight.py')]
text = ''.join(open(f, encoding='utf-8').read() for f in files)
use = ''.join(sorted({c for c in text if ord(c) > 31} | set('0123456789가나다라마바사아자차카타파하')))
o = subset.Options()
o.flavor, o.layout_features = 'woff2', ['*']
f = subset.load_font(os.path.join(ROOT, 'output', 'art_tool', 'font_jua', 'Jua-Regular.ttf'), o)
s = subset.Subsetter(o)
s.populate(text=use)
s.subset(f)
subset.save_font(f, os.path.join(OUT, 'jua.woff2'), o)
open(os.path.join(OUT, 'jua.txt'), 'w', encoding='utf-8', newline='').write(use)
css = os.path.join(S, 'bagknight.css')
t = open(css, encoding='utf-8', newline='').read()
open(css, 'w', encoding='utf-8', newline='').write(re.sub(r'jua\.woff2(\?v=\w+)?"', f'jua.woff2?v={hashlib.md5(use.encode()).hexdigest()[:8]}"', t))
print('글꼴', len(use), '자', os.path.getsize(os.path.join(OUT, 'jua.woff2')) // 1024, 'KB')
