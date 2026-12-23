"""AI가 그린 재질 그림 → 이어 붙여도 이음매가 안 보이는 무늬 + 요철(normal).
색은 빼고 결만 남긴 것(밝기 1 둘레)이라, 화면에서 고른 색을 곱하면 그 색의 나무·천이 됨. 결과는 tex/*.webp"""
import json
import os
import numpy as np
from PIL import Image, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
R = np.random.default_rng(7)


def load(name, size=None):
    im = Image.open(f'{HERE}/pic/{name}.png').convert('RGB')
    if size:
        im = im.resize(size, Image.LANCZOS)
    return np.asarray(im, 'f4') / 255


def save(a, name, q=86):
    Image.fromarray((np.clip(a, 0, 1) * 255 + .5).astype('u1')).save(f'{HERE}/tex/{name}.webp', quality=q, method=6)


def blur(a, r):
    """감싸 도는 흐림 (끝과 끝이 이어지게)"""
    p = int(r * 3)
    ch = a[..., None] if a.ndim == 2 else a
    p = min(p, ch.shape[0], ch.shape[1])
    x = np.pad(ch, ((p, p), (p, p), (0, 0)), 'wrap')
    k = np.exp(-.5 * (np.arange(-p, p + 1) / r) ** 2)
    k /= k.sum()
    n = x.shape[0], x.shape[1]
    f0, f1 = np.fft.rfft(k, n[0] + 2 * p + 1), np.fft.rfft(k, n[1] + 2 * p + 1)
    x = np.fft.irfft(np.fft.rfft(x, n[0] + 2 * p + 1, axis=0) * f0[:, None, None], axis=0, n=n[0] + 2 * p + 1)[p:p + n[0]]
    x = np.fft.irfft(np.fft.rfft(x, n[1] + 2 * p + 1, axis=1) * f1[None, :, None], axis=1, n=n[1] + 2 * p + 1)[:, p:p + n[1]]
    x = x[p:-p, p:-p]
    return x[..., 0] if a.ndim == 2 else x


def seamless(a, m=160):
    """끝 m칸을 반대쪽과 부드럽게 겹쳐 이음매를 없앰 (크기가 m만큼 줄어듦). 겹치는 곳의 결이 흐려지지 않게 제곱합이 1인 비율로 섞음"""
    for ax in (0, 1):
        a = np.moveaxis(a, ax, 0)
        t = np.linspace(0, 1, m).reshape(-1, *[1] * (a.ndim - 1))
        head, tail = a[:m], a[-m:]
        mean = a.mean(axis=0, keepdims=True).mean(axis=1, keepdims=True)
        mix = (head - mean) * np.sqrt(t) + (tail - mean) * np.sqrt(1 - t) + mean
        a = np.concatenate([mix, a[m:-m]])
        a = np.moveaxis(a, 0, ax)
    return a


def flat(a, r):
    """큰 얼룩(조명 차이)을 없앰"""
    return a / np.maximum(blur(a, r), .02) * a.mean(axis=(0, 1))


def detail(a, strength=1., top=.98):
    """색을 빼고 결만: 밝은 쪽이 1에 닿게"""
    g = a.mean(-1) if a.ndim == 3 else a
    g = g / g.mean()
    g = 1 + (g - 1) * strength
    return np.clip(g / np.quantile(g, top), 0, 1)


def normal(h, k):
    dx, dy = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * k, (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * k
    n = np.stack([-dx, dy, np.ones_like(h)], -1)
    return n / np.linalg.norm(n, axis=-1, keepdims=True) * .5 + .5


def fit(a, n):
    im = Image.fromarray((np.clip(a, 0, 1) * 255).astype('u1'))
    return np.asarray(im.resize((n, n) if isinstance(n, int) else n, Image.LANCZOS), 'f4') / 255


rgb = lambda g: np.repeat(g[..., None], 3, -1)

# ── 나무 (결이 세로) · 천 · 벽지 · 돌
wood = flat(seamless(load('tex_wood')), 90)
save(rgb(detail(fit(wood, 1024), 1.05)), 'wood')
save(normal(blur(fit(wood, 512).mean(-1), 1), 6), 'wood_n', 80)
cloth = flat(seamless(load('tex_fabric')), 40)
save(rgb(detail(fit(cloth, 1024), .8)), 'cloth')
save(normal(blur(fit(cloth, 1024).mean(-1), .8), 4), 'cloth_n', 78)
wall = flat(seamless(load('tex_wall')), 60)
save(rgb(detail(fit(wall, 1024), .9)), 'wall')
save(normal(blur(fit(wall, 1024).mean(-1), 1), 9), 'wall_n', 76)
stone = seamless(load('tex_marble'), 220)
stone = 1 - (1 - stone / stone.max()) * .55
save(fit(stone, 1024), 'stone')

# ── 바닥: 마루 (AI 나뭇결을 널마다 다른 곳에서 잘라 깔아 놓음) · 타일
def planks(name, base, spread, size=1536, rows=10):
    src = load('tex_wood').transpose(1, 0, 2)                # 결을 가로로
    src = flat(src, 120)
    g = src.mean(-1)
    g = 1 + (g / g.mean() - 1) * 1.7
    hue = np.array(base, 'f4')
    out, high = np.zeros((size, size, 3), 'f4'), np.ones((size, size), 'f4')
    rh = size / rows
    for r in range(rows):
        y0, y1 = round(r * rh), round((r + 1) * rh)
        cuts = [int(R.integers(0, size))]
        while cuts[-1] - cuts[0] < size:
            cuts.append(cuts[-1] + int(R.uniform(.34, .62) * size))
        cuts[-1] = cuts[0] + size
        if cuts[-1] - cuts[-2] < .2 * size:
            cuts.pop(-2)
        for a, b in zip(cuts, cuts[1:]):
            n, h = b - a, y1 - y0
            sy, sx = int(R.integers(0, g.shape[0] - h)), int(R.integers(0, max(1, g.shape[1] - n)))
            piece = g[sy:sy + h, sx:sx + n]
            if piece.shape[1] < n:
                piece = np.concatenate([piece, piece[:, ::-1]], 1)[:, :n]
            if R.random() < .5:
                piece = piece[::-1]
            tone = hue * (1 + R.normal(0, spread)) * (1 + np.array([.02, 0, -.03]) * R.normal(0, 1))
            col = np.arange(a, b) % size
            out[y0:y1, col] = piece[..., None] * tone
            edge = np.minimum(np.minimum(np.arange(n), np.arange(n)[::-1])[None, :], np.minimum(np.arange(h), np.arange(h)[::-1])[:, None])
            high[y0:y1, col] = np.clip(edge / 3.2, 0, 1)
    out *= (.52 + .48 * np.clip(high * 1.6, 0, 1))[..., None]
    save(fit(out, 1024), name, 84)
    relief = high * .9 + out.mean(-1) / out.mean() * .25
    save(normal(fit(blur(relief, 1), 1024), 1.6), name + '_n', 78)


planks('floor_oak', (.73, .565, .40), .045)
planks('floor_light', (.86, .765, .64), .035)
tile = flat(load('tex_tile'), 200)
n, s = 2, 512
out, high = np.zeros((1024, 1024, 3), 'f4'), np.zeros((1024, 1024), 'f4')
for i in range(n):
    for j in range(n):
        p = fit(np.rot90(tile, i * 2 + j), s)
        p = p / p.mean() * (1 + R.normal(0, .012))
        p = 1 + (p - 1) * .55
        out[i * s:i * s + s, j * s:j * s + s] = p * np.array([.875, .86, .835])
        e = np.minimum(np.arange(s), np.arange(s)[::-1])
        high[i * s:i * s + s, j * s:j * s + s] = np.clip(np.minimum(e[None], e[:, None]) / 3.5, 0, 1)
out = out * high[..., None] + np.array([.68, .66, .63]) * (1 - high[..., None])
save(out, 'floor_tile', 86)
save(normal(blur(high, 1), 1.4), 'floor_tile_n', 80)
# 욕실 벽 타일 (30×60cm, 색은 화면에서 곱함)
w = np.ones((1024, 1024), 'f4')
hi = np.zeros((1024, 1024), 'f4')
for i in range(4):
    for j in range(2):
        e = np.minimum(np.minimum(np.arange(512), np.arange(512)[::-1])[None], np.minimum(np.arange(256), np.arange(256)[::-1])[:, None])
        hi[i * 256:i * 256 + 256, j * 512:j * 512 + 512] = np.clip(e / 3.2, 0, 1)
        w[i * 256:i * 256 + 256, j * 512:j * 512 + 512] *= 1 - abs(R.normal(0, .012))
save(rgb(np.clip(w * (.8 + .2 * hi), 0, 1)), 'bath')
save(normal(blur(hi, 1), 1.6), 'bath_n', 80)

# ── 잔디 · 러그 · 하늘 풍경 · TV 화면
g = flat(seamless(load('tex_grass')), 80)
save(fit(g / g.mean(axis=(0, 1)) * np.array([.43, .52, .30]), 1024), 'grass', 80)
rug = load('tex_rug')
m = rug.mean(-1) < .93
ys, xs = np.where(m.mean(1) > .5)[0], np.where(m.mean(0) > .5)[0]
rug = rug[ys[0] + 6:ys[-1] - 6, xs[0] + 6:xs[-1] - 6]
save(rgb(detail(fit(rug, (1024, 724)), 1.15, .97)), 'rug')
save(normal(blur(fit(rug, (1024, 724)).mean(-1), 1), 5), 'rug_n', 78)
save(load('tv', (640, 360)), 'tv', 82)
wick = flat(seamless(load('tex_wicker')), 80)
save(fit(wick / np.quantile(wick, .97), 512), 'wicker', 80)
save(normal(blur(fit(wick, 512).mean(-1), 1), 5), 'wicker_n', 78)

# ── 책등: 한 권씩 자리 찾기 (세로 줄 색이 확 바뀌는 곳)
b = load('tex_books')
ink = (b.min(-1) < .90)
rows = np.where(ink.mean(1) > .3)[0]
y1 = rows[-1]
mid = b[int(rows[0] + (y1 - rows[0]) * .35):y1 - 8]
step = np.abs(np.diff(mid.mean(0), axis=0)).sum(-1)
dark = mid.mean(-1).mean(0)
edge = [int(np.where(ink.mean(0) > .2)[0][0])]
end = int(np.where(ink.mean(0) > .2)[0][-1])
score = blur(step[None].repeat(64, 0), 1.2)[0]
peaks = [x for x in range(4, len(score) - 4) if score[x] == score[x - 4:x + 5].max() and score[x] > .055]
for x in peaks:
    if x - edge[-1] >= 16 and end - x >= 10:
        edge.append(x)
edge.append(end)
books = []
for a, c in zip(edge, edge[1:]):
    if not 16 <= c - a <= 75:
        continue
    col = ink[:y1, a + 3:c - 2].mean(1) > .6
    top = np.where(col)[0]
    if not len(top):
        continue
    tone = b[top[0] + 20:y1 - 10, a + 3:c - 2].mean((0, 1))
    books.append([a + 2, int(top[0]) + 2, c - 1, int(y1) - 2, '#' + ''.join(f'{int(v * 255):02x}' for v in tone)])
save(b[:, :], 'books', 86)
json.dump({'w': b.shape[1], 'h': b.shape[0], 'books': books}, open(f'{HERE}/tex/books.json', 'w'))
print('책', len(books), '권')
for f in sorted(os.listdir(f'{HERE}/tex')):
    print(f, os.path.getsize(f'{HERE}/tex/{f}') // 1024, 'KB')
