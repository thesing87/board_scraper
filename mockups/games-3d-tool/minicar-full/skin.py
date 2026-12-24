"""비교표(cmp8)에 한글 이름과 '전/후'를 얹어 모음: skin.py <NOLABEL=1로 cmp8이 찍은 이름> <나올 파일> 이름... (output/art_tool/venv로)"""
import sys
from PIL import Image, ImageDraw, ImageFont
src, out, *names = sys.argv[1:]; a = Image.open(f'g_{src}.png').convert('RGB'); F = lambda s: ImageFont.truetype('C:/Windows/Fonts/malgunbd.ttf', s)
w = Image.new('RGB', (a.width, a.height + 40), '#1d2a44'); w.paste(a, (0, 40)); d = ImageDraw.Draw(w)
for x, t in ((0, '전'), (480, '후: 형태 그대로, 겉면만 새 2D 그림'), (960, '전'), (1440, '후: 형태 그대로, 겉면만 새 2D 그림')): d.text((x + 12, 5), t, font=F(22), fill='#fff')
for i, n in enumerate(names):
    x, y = i % 2 * 960, 40 + i // 2 * 160; d.text((x + 6, y + 1), n, font=F(18), fill='#b00020')
w.save(out, quality=90)
