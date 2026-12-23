"""icons.py가 찍은 두 장에서 바탕을 빼 아이콘으로: icons2.py <r|s>"""
import os, sys
import numpy as np
from PIL import Image
for s in sys.argv[1:]:
    sheet = Image.new('RGBA', (960, 180), '#2a3550')
    for i, n in enumerate(('red', 'blue', 'yellow', 'green')):
        k, w = (np.asarray(Image.open(f'_{b}_{s}_{n}.png').convert('RGB'), 'f4') for b in 'kw')
        a = (1 - (w - k).mean(2) / 255).clip(0, 1); a = ((a - .5) / .45).clip(0, 1); im = Image.fromarray(np.dstack([(k / np.maximum(a, .02)[..., None]).clip(0, 255), a * 255]).astype('u1'))
        im = im.crop(Image.fromarray(((a > .5) * 255).astype('u1')).getbbox()); im.thumbnail((220, 160), Image.LANCZOS); im.save(f'E:/git/board_scraper/mockups/games-minicar/{s}/i_{n}.webp', quality=88, method=6); sheet.alpha_composite(im, (10 + i * 240, 10)); os.remove(f'_k_{s}_{n}.png'); os.remove(f'_w_{s}_{n}.png')
    sheet.convert('RGB').save(f'see_i{s}.jpg')
