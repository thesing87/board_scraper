"""전과 후를 나란히: 왼쪽 before/<이름>.jpg, 오른쪽 지금 것 (앞·옆·뒤·아래). python -X utf8 compare.py 나올이름 이름[=파일]…   → output/art_hole_ai/cmp/<나올이름>.jpg (Pillow가 든 파이썬. 찍는 것은 selenium이 든 .venv)"""
import os, subprocess, sys
from PIL import Image, ImageDraw, ImageFont
HERE = os.path.dirname(os.path.abspath(__file__)); A = os.path.join(HERE, '..', '..', '..', 'output', 'art_hole_ai'); out, *names = sys.argv[1:]; px, Z = 300, 2 * 300 + 6
KO = dict(x.split(':') for x in open(HERE + '/show.py', encoding='utf-8').read().split("'''")[1].split()); side = os.path.join(HERE, '..', '..', '..', '.venv', 'Scripts', 'python.exe'); subprocess.run([side if os.path.exists(side) else sys.executable, '-X', 'utf8', HERE + '/look.py', '_c', f'px={px}', *[n if '=' in n else n + '=' for n in names]], check=True)
strip = Image.open(f'{A}/cmp/_c.png').convert('RGB'); S = 460; cols = 3; f = ImageFont.truetype('malgunbd.ttf', 26); g = ImageFont.truetype('malgun.ttf', 19); W, H = 2 * S + 40, S + 58; page = Image.new('RGB', (cols * W + 10, -(-len(names) // cols) * H + 10), 'white'); d = ImageDraw.Draw(page)
for i, n in enumerate(names):
    k = n.partition('=')[0]; x, y = i % cols * W + 20, i // cols * H + 8; new = Image.new('RGB', (Z, Z), 'white')
    for c in range(4): sx, sy = 16 + 158 + c * (px + 8), 16 + i * (px + 8); new.paste(strip.crop((sx, sy, sx + px, sy + px)), (c % 2 * (px + 6), c // 2 * (px + 6)))
    old = Image.open(f'{A}/before/{k}.jpg').convert('RGB'); old.thumbnail((S, S), Image.LANCZOS); d.text((x, y), KO.get(k, k), font=f, fill='#1c2733'); d.text((x + 150, y + 7), '전', font=g, fill='#8a94a0'); d.text((x + S + 10, y + 7), '후', font=g, fill='#1f7a4a')
    page.paste(old, (x + (S - old.width) // 2, y + 42 + (S - old.height) // 2)); page.paste(new.resize((S, S), Image.LANCZOS), (x + S + 10, y + 42))
page.save(f'{A}/cmp/{out}.jpg', quality=88); print(out, page.size, os.path.getsize(f'{A}/cmp/{out}.jpg') >> 10, 'KB')
