"""big9가 찍은 전/후 표에 한글 이름을 얹음: mend_sheet.py <찍은 이름> <나올 파일> 이름... (output/art_tool/venv로)"""
import sys
from PIL import Image, ImageDraw, ImageFont
src, out, *names = sys.argv[1:]; a = Image.open(f'g_{src}.png').convert('RGB'); F = lambda s: ImageFont.truetype('C:/Windows/Fonts/malgunbd.ttf', s); w = Image.new('RGB', (a.width, a.height + 54), '#1d2a44'); w.paste(a, (0, 54)); d = ImageDraw.Draw(w)
for x, t in ((0, '전'), (720, '후: Blender로 다듬음'), (1440, '전'), (2160, '후: Blender로 다듬음')): d.text((x + 14, 8), t, font=F(28), fill='#fff')
for i, n in enumerate(names): d.text((i % 2 * 1440 + 10, 56 + i // 2 * 240), n, font=F(26), fill='#b00020')
w.thumbnail((2200, 2200)); w.save(out, quality=88); print(w.size)
