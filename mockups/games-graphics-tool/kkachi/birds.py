"""까치: 날개 셋(위·가운데·아래) x 표정 다섯(보통·깜빡·기쁨·노래·놀람) -> cut/bird-0.png … 14, 앉은 까치 cut/sit.png
모두 b-up의 자리에 맞춤. 표정 그림에서는 얼굴 앞쪽만 오려 붙임"""
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from cut import cut, trim
X0, Y0, X1, Y1 = -20, 26, 704, 742          # b-up 자리로 잰 한 장의 네모
POSE = {'b-up': (1, 0, 0), 'b-mid': (1.06, 67, -33), 'b-down': (.96, 1, -33)}      # 크기, 어긋난 만큼
FACE = {'b-blink': (0, 0), 'b-joy': (0, 0), 'b-sing': (0, 0), 'b-scare': (8, -7)}
def whole(k): return cut(Image.open(f'raw/{k}.jpg'), keep=.0006, shadow=k != 'b-sit')     # 작게 떨어진 발도 남김
def pre(im): a = np.asarray(im).astype(np.float32) / 255; a[..., :3] *= a[..., 3:]; return a
def place(im, s, dx, dy):
    n = Image.fromarray((np.clip(pre(im), 0, 1) * 255).round().astype(np.uint8), 'RGBA'); w, h = round(im.width * s), round(im.height * s); n = n.resize((w, h), Image.LANCZOS)
    c = Image.new('RGBA', (X1 - X0, Y1 - Y0)); c.paste(n, (-X0 - dx, -Y0 - dy)); return np.asarray(c).astype(np.float32) / 255
def save(a, f):
    q = a.copy(); q[..., :3] /= np.maximum(q[..., 3:], 1e-3); Image.fromarray((np.clip(q, 0, 1) * 255).round().astype(np.uint8), 'RGBA').save(f)
if __name__ == '__main__':
    from multiprocessing import Pool
    names = list(POSE) + list(FACE) + ['b-sit']
    with Pool(4) as p: C = dict(zip(names, p.map(whole, names, 1)))
    m = Image.new('L', (X1 - X0, Y1 - Y0)); pts = [(478, 262), (560, 222), (640, 222), (720, 250), (720, 440), (640, 440), (628, 402), (606, 390), (560, 376), (500, 352), (478, 330)]
    ImageDraw.Draw(m).polygon([(x - X0, y - Y0) for x, y in pts], fill=255); M = np.asarray(m.filter(ImageFilter.GaussianBlur(3))).astype(np.float32)[..., None] / 255
    n = 0
    for k, (s, dx, dy) in POSE.items():
        base = place(C[k], s, dx, dy); save(base, f'cut/bird-{n}.png'); n += 1
        for f, (fx, fy) in FACE.items(): save(base * (1 - M) + place(C[f], 1, fx, fy) * M, f'cut/bird-{n}.png'); n += 1
    trim(C['b-sit']).save('cut/sit.png')
    import sys
    b = Image.new('RGB', (5 * 380, 3 * 376), (150, 190, 215))
    for i in range(15): q = Image.open(f'cut/bird-{i}.png').resize((380, 376), Image.LANCZOS); b.paste(q, (i % 5 * 380, i // 5 * 376), q)
    b.save(sys.argv[1], quality=88)
