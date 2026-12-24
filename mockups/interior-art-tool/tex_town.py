"""동네(집 밖) 재질: AI가 그린 겉면 결(콘크리트·아스팔트·기와·페인트)을 조각마다 다른 곳에서 잘라 깔아
지붕 기와·벽 판자·보도블록을 만들고, 문·창 사진은 한 장(fronts)에 모음. 색은 화면에서 곱함(문·창만 제 색).
쓰는 법: tex_town.py <그림 폴더> <나올 폴더>"""
import sys
import numpy as np
from PIL import Image

SRC, OUT = sys.argv[1], sys.argv[2]
R = np.random.default_rng(5)
load = lambda n: np.asarray(Image.open(f'{SRC}/{n}.png').convert('RGB'), 'f4') / 255
save = lambda a, n, q=84: Image.fromarray((np.clip(a, 0, 1) * 255 + .5).astype('u1')).save(f'{OUT}/{n}.webp', quality=q, method=6)


def blur(a, r):
    """감싸 도는 흐림"""
    p = int(r * 3) + 1
    k = np.exp(-.5 * (np.arange(-p, p + 1) / r) ** 2)
    k /= k.sum()
    for ax in (0, 1):
        a = sum(np.roll(a, i, ax) * w for i, w in zip(range(-p, p + 1), k))
    return a


def grain(n, k):
    """결만: 큰 얼룩을 없애고 밝기 1 둘레로"""
    g = load(n).mean(-1)
    g = g / np.maximum(blur(g, 60), .02)
    return 1 + (g / g.mean() - 1) * k


def normal(h, k):
    dx, dy = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * k, (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * k
    n = np.stack([-dx, dy, np.ones_like(h)], -1)
    return n / np.linalg.norm(n, axis=-1, keepdims=True) * .5 + .5


half = lambda a: (a[::2, ::2] + a[1::2, ::2] + a[::2, 1::2] + a[1::2, 1::2]) / 4
rgb = lambda g: np.repeat(g[..., None], 3, -1)


def lay(src, rows, cols, shape, tone, shift=.5, N=1536):
    """rows×cols 조각을 줄마다 shift만큼 어긋나게 깔기. shape(u, v 0..1, 조각 가로·세로 칸) → (밝기, 높이)"""
    out, high = np.ones((N, N), 'f4'), np.zeros((N, N), 'f4')
    ch, cw = N // rows, N // cols
    u, v = np.meshgrid((np.arange(cw) + .5) / cw, (np.arange(ch) + .5) / ch)
    s, h = shape(u, v, cw, ch)
    for r in range(rows):
        off = int(round(cw * ((r * shift) % 1)))
        for c in range(cols):
            y, x = int(R.integers(0, src.shape[0] - ch)), int(R.integers(0, max(1, src.shape[1] - cw)))
            p = src[y:y + ch, x:x + cw]
            if p.shape[1] < cw:
                p = np.concatenate([p, p[:, ::-1]], 1)[:, :cw]
            i = np.arange(r * ch, r * ch + ch)[:, None]
            j = (np.arange(c * cw, c * cw + cw) + off)[None] % N
            out[i, j] = p * s * (1 + R.normal(0, tone))
            high[i, j] = h + (p - 1) * .15
    return out, high


def edge(u, v, cw, ch, px):
    return np.clip(np.minimum(np.minimum(u, 1 - u) * cw, np.minimum(v, 1 - v) * ch) / px, 0, 1)


def put(name, g, h, k, n=768):
    g = g / np.quantile(g, .985)
    im = lambda a: np.asarray(Image.fromarray((np.clip(a, 0, 1) * 255).astype('u1')).resize((n, n), Image.LANCZOS), 'f4') / 255
    save(rgb(im(g)), name)
    m = Image.fromarray((normal(blur(h, 1.2), k) * 255).astype('u1')).resize((n, n), Image.LANCZOS)
    m.save(f'{OUT}/{name}_n.webp', quality=80, method=6)


# 지붕 기와: 1.2m에 4장 × 5줄. 아래 끝이 도톰하고, 윗줄 밑은 그늘
def tile(u, v, cw, ch):
    e = np.clip(np.minimum(u, 1 - u) * cw / 5, 0, 1)
    shade = .62 + .38 * np.clip(v / .16, 0, 1) ** .7
    lip = 1 + .1 * np.clip((v - .9) / .07, 0, 1) - .45 * np.clip((v - .975) / .02, 0, 1)
    return shade * lip * (.62 + .38 * e), (v * .9 + .1) * (.4 + .6 * e) * np.where(v > .98, .2, 1)


put('roof', *lay(grain('t_clay_11', 2.2), 5, 4, tile, .065), 5)


# 벽 판자: 1.2m에 8줄, 이음매 드물게
def board(u, v, cw, ch):
    lip = 1 - .42 * np.clip((v - .945) / .03, 0, 1) - .2 * np.clip((.05 - v) / .05, 0, 1)
    seam = 1 - .22 * (np.minimum(u, 1 - u) * cw < 1.6)
    return lip * seam, np.where(v > .955, .1, .35 + v * .6)


put('siding', *lay(grain('t_paint_11', 1.6), 8, 1, board, .012, .37), 5)


# 보도블록: 20×10cm, 1.2m에 6장 × 12줄
def block(u, v, cw, ch):
    e = edge(u, v, cw, ch, 5)
    return .5 + .5 * e ** .6, e


put('paver', *lay(grain('t_concrete_11', 2.4), 12, 6, block, .05), 3)

# 아스팔트: 거울처럼 뒤집어 이어 붙임 (이음매 없음)
a = grain('t_asphalt_12', 1.6)
a = half(np.block([[a, a[:, ::-1]], [a[::-1], a[::-1, ::-1]]]))
save(rgb(a / np.quantile(a, .985)), 'asphalt', 80)

# 문 넷(위) · 창 둘(아래): 1024×1024. 문 256×512, 창 512×384
at = Image.new('RGB', (1024, 1024), '#e9e7e2')
BOX = {'d_teal_12': (8, 22, 176, 372), 'd_oak_12': (16, 14, 172, 368), 'd_red_11': (16, 14, 172, 366), 'd_navy_11': (18, 18, 164, 366)}
for i, (n, _) in enumerate(BOX.items()):
    im = Image.open(f'{SRC}/{n}.png').convert('RGB')
    w, h = im.size
    at.paste(im.crop((round(w * .09), round(h * .04), round(w * .91), round(h * .985))).resize((256, 512), Image.LANCZOS), (i * 256, 0))
for i, n in enumerate(('w_curtain_11', 'w_plant_12')):
    im = Image.open(f'{SRC}/{n}.png').convert('RGB')
    w, h = im.size
    c = (.115, .06, .885, .97) if i == 0 else (.04, .04, .96, .99)
    at.paste(im.crop((round(w * c[0]), round(h * c[1]), round(w * c[2]), round(h * c[3]))).resize((512, 384), Image.LANCZOS), (i * 512, 512))
at.save(f'{OUT}/fronts.webp', quality=86, method=6)
