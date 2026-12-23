"""가전 앞면 그림: 하늘색 바탕에서 몸통만 잘라 내고, 흰 몸통이 1이 되게 맞춤(고른 색을 곱하면 그 색이 됨) → tex/f_*.webp. front.py"""
import os
import numpy as np
from PIL import Image
H = os.path.dirname(os.path.abspath(__file__))
for n, (w, h, ix, iy) in {'washer': (640, 896, .03, .022), 'dryer': (640, 832, .03, .025), 'acstand': (384, 1664, .1, .024)}.items():
    a = np.asarray(Image.open(f'{H}/pic/f_{n}.png').convert('RGB'), 'f4') / 255
    blue = (a[..., 2] - a[..., 0]) > .055
    body = ~blue; ys = np.where(body.mean(1) > .3)[0]; mid = body[ys[0] + (ys[-1] - ys[0]) // 3: ys[0] + (ys[-1] - ys[0]) * 2 // 3]; xs = np.where(mid.mean(0) > .5)[0]
    x0, x1, y0, y1 = xs[0], xs[-1] + 1, ys[0], ys[-1] + 1; W, L = x1 - x0, y1 - y0
    c = a[int(y0 + L * iy):int(y1 - L * iy), int(x0 + W * ix):int(x1 - W * ix)]
    lum = c.mean(-1); white = np.median(c[lum > np.percentile(lum, 55)], 0); c = np.clip(c / white, 0, 1)
    Image.fromarray((c * 255).astype('u1')).resize((w, h), Image.LANCZOS).save(f'{H}/tex/f_{n}.webp', quality=86, method=6)
    print(n, (x0, y0, x1, y1), a.shape[:2], '흰 몸통', white.round(2), os.path.getsize(f'{H}/tex/f_{n}.webp') // 1024, 'KB')
