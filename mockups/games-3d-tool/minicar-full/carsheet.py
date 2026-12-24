"""자동차 여덟 대 전후 비교 그림: carsheet.py <나올.jpg>"""
import sys
from PIL import Image, ImageDraw, ImageFont
F = lambda n: ImageFont.truetype('C:/Windows/Fonts/malgunbd.ttf', n); K = dict(red='빨간 로드스터', blue='파란 랠리카', yellow='노란 승합차', green='초록 트럭', police='경찰차', ice='아이스크림차', fire='소방차', gold='황금 레이스카')
w = Image.new('RGB', (1600, 70 + 8 * 262), '#cbb79c'); d = ImageDraw.Draw(w); d.rectangle((0, 0, 1600, 70), fill='#14213a'); d.text((400, 35), '전', font=F(34), fill='#fff', anchor='mm'); d.text((1200, 35), '후 (Blender로 다듬음)', font=F(34), fill='#ffd23e', anchor='mm')
for r, (k, t) in enumerate(K.items()):
    y = 70 + r * 262
    for c, x in enumerate(('old', 'new')):
        im = Image.open(f'mend/cs_{x}_{k}.png').convert('RGB')
        for i in range(2): w.paste(im.crop((i * 480, 22, i * 480 + 480, 337)).resize((400, 262), Image.LANCZOS), (c * 800 + i * 400, y))
    d.line((0, y, 1600, y), fill='#a8967c', width=2); d.text((14, y + 8), t, font=F(24), fill='#14213a')
d.line((800, 0, 800, w.height), fill='#14213a', width=5); w.save(sys.argv[1], quality=88); print(w.size)
