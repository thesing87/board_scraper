"""견준 그림 한 장으로: 3D 모델 / 단순한 모양 + 2D 그림 / 그림판, 그리고 바구니 전후"""
from PIL import Image, ImageDraw, ImageFont
F = lambda s: ImageFont.truetype(r'C:\Windows\Fonts\malgunbd.ttf', s)
NAMES = ['잠수함', '빨간 차', '경찰차', '곰 인형', '오리', '우유', '레몬', '빨래 바구니', '흰동가리', '산호', '항아리', '보물 상자']; T = 120; HEAD = 60; RH = 225
w = Image.new('RGB', (T + 1560, HEAD + RH * 12), '#fff'); d = ImageDraw.Draw(w)
for k, t in enumerate(['지금 3D 모델', '단순한 모양 + 2D 그림 (저절로 만든 것)', '그림 한 장 (늘 카메라를 봄)']): d.text((T + 260 + k * 520, 30), t, font=F(24), fill='#1d2733', anchor='mm')
for i in range(3): w.paste(Image.open(f'g_cmp{i}.png').convert('RGB').resize((1560, 900)), (T, HEAD + i * 900))
for i, n in enumerate(NAMES): d.text((T / 2, HEAD + RH * i + RH / 2), n, font=F(19), fill='#1d2733', anchor='mm'); d.line([(0, HEAD + RH * i), (w.width, HEAD + RH * i)], fill='#c9d2dc', width=2)
for k in (0, 1, 2): d.line([(T + k * 520, 0), (T + k * 520, w.height)], fill='#c9d2dc', width=2)
w.save('compare.jpg', quality=86)
a = Image.open('g_b5.png').convert('RGB').crop((0, 0, 780, 844)); b = Image.new('RGB', (780, 894), '#fff'); b.paste(a, (0, 50)); d = ImageDraw.Draw(b)
for k, t in enumerate(['전: 3D 모델 (576KB)', '후: 단순한 모양 + 2D 그림 (141KB)']): d.text((195 + 390 * k, 25), t, font=F(19), fill='#1d2733', anchor='mm')
b.save('basket.jpg', quality=88)
