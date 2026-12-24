"""빨래 바구니를 단순한 모양(둥근 통 + 테두리 + 수건 두 장)에 원래 그림을 펴서 입혀 만듦 → app/static/minicar/m-basket.json, basket.webp
3D로 뽑은 것(10409면, 576KB)은 짜임이 우툴두툴하게 나와서 바꿈. pic/r_basket.png를 씀. 사용법: basket5.py [--mark: 펴는 자리를 g_mark.png에 그려 봄]"""
import base64, json, os, sys
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as nd
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.abspath(HERE + '/../../app/static/minicar')
im = Image.open(HERE + '/pic/r_basket.png').convert('RGB'); K = im.size[0] / 900; A = np.asarray(im, 'f4') / 255
# 그림에서 바구니가 놓인 자리 (900 크기로 잰 값): 테두리 타원과 바닥 타원
CX, CY, R, B = 458, 312, 394, 174; SIN = B / R; COS = (1 - SIN * SIN) ** .5; CX2, CY2, R2, B2 = 460, 620, 318, 144; H = (CY2 - CY) / R / COS      # 반지름이 1일 때 높이
def pick(x, y):  # 그림의 (x, y)에서 색
    return np.stack([nd.map_coordinates(A[..., c], [np.asarray(y) * K, np.asarray(x) * K], order=1, mode='nearest') for c in range(3)], -1)
if '--mark' in sys.argv:
    m = im.resize((900, 900)); d = ImageDraw.Draw(m); t = np.linspace(-PI, PI, 200) if (PI := np.pi) else 0
    for v in (0, .13, 1): q = [(CX + (CX2 - CX) * v + (R + (R2 - R) * v) * np.sin(a), CY + (CY2 - CY) * v + (B + (B2 - B) * v) * np.cos(a)) for a in t]; d.line(q, fill='red', width=2)
    m.save(HERE + '/g_mark.png'); sys.exit()
S = 768; BH = 416; TS = S - BH; atlas = np.zeros((S, S, 3), 'f4')
TOP = -.17; END = .97      # 꼬아 놓은 테두리(위)부터 바닥 바로 위까지
# ① 옆면: 앞쪽 90도를 펴고, 둘레에 네 번 뒤집어 가며 이어 붙임
u, v = np.meshgrid((np.arange(S) + .5) / S, (np.arange(BH) + .5) / BH); a = (u - .5) * np.pi / 2; w = TOP + v * (END - TOP); o = np.maximum(w, 0)
band = pick(CX + (CX2 - CX) * o + (R + (R2 - R) * o) * np.sin(a), CY + (CY2 - CY) * w + (B + (B2 - B) * o) * np.cos(a))
low = nd.gaussian_filter(band, (30, 90, 0), mode='nearest'); band = np.clip(band * (low.mean((0, 1)) / low) ** .7, 0, 1)      # 그림에 있던 빛의 치우침을 고르게
atlas[:BH] = band * (1 - .28 * np.clip((v - .8) / .2, 0, 1) ** 2)[..., None]
# ② 수건: 위에서 본 네모. 점마다 높이를 정하고, 원래 그림을 찍은 쪽에서 본 자리의 색을 가져옴
def slab(x, z, cx, cz, w, d, t, r=.16):
    c, s = np.cos(t), np.sin(t); X, Z = (x - cx) * c - (z - cz) * s, (x - cx) * s + (z - cz) * c; e = np.maximum(np.abs(X) / w, 0) ** 6 + np.maximum(np.abs(Z) / d, 0) ** 6; return np.sqrt(np.clip(1 - e, 0, 1))
def two(x, z): return .50 * slab(x, z, -.31, -.02, .47, .74, -.22), .47 * slab(x, z, .36, .04, .46, .72, .30)      # 흰 수건, 파란 수건
def tall(x, z): return -.42 + np.maximum(*two(x, z))
x, z = np.meshgrid(np.linspace(-1, 1, TS), np.linspace(-1, 1, TS)); y = tall(x, z)
hsv = np.asarray(im.convert('HSV'), 'f4') / 255; cloth = ((hsv[..., 0] > .5) & (hsv[..., 0] < .75) & (hsv[..., 1] > .2)) | ((hsv[..., 1] < .10) & (hsv[..., 2] > .55)); yy, xx = np.mgrid[:im.size[1], :im.size[0]] / K
cloth &= ((xx - CX) / (R * .93)) ** 2 + ((yy - CY) / (B * .93)) ** 2 < 1; cloth = nd.binary_erosion(nd.binary_opening(cloth, iterations=3), iterations=4);      # 수건이 아닌 자리는 가장 가까운 같은 수건 색
px, py = [np.clip(q * K, 0, im.size[0] - 1).astype(int) for q in (CX + R * x, CY + R * (z * SIN - y * COS))]; blue = hsv[..., 1] > .2; white, sea = [A[tuple(nd.distance_transform_edt(~(cloth & q), return_distances=False, return_indices=True)[:, py, px])] for q in (~blue, blue)]; one, other = two(x, z); top = np.where((one >= other)[..., None], white, sea)
hole = np.clip((y + .42) / .34, 0, 1)[..., None]; atlas[BH:, :TS] = nd.gaussian_filter(top, (.5, .5, 0)) * hole + np.array([.13, .09, .055]) * (1 - hole)
# ③ 안쪽 벽: 옆면을 어둡게
w = S - TS; atlas[BH:, TS:] = np.asarray(Image.fromarray((band[90:] * 255).astype('u1')).resize((w, TS), Image.LANCZOS), 'f4') / 255 * np.linspace(.62, .2, TS)[:, None, None]
Image.fromarray((atlas * 255).clip(0, 255).astype('u1')).save(f'{OUT}/basket.webp', quality=84, method=6)
# 모양
P, N, U, I = [], [], [], []
def lathe(pts, uv, seg=12):  # pts: (반지름, 높이) 바깥에서 안으로. uv(u, k)
    base = len(P); pts = np.array(pts, 'f4'); t = np.gradient(pts, axis=0); nr, ny = t[:, 1], -t[:, 0]; l = np.hypot(nr, ny) + 1e-9
    for j in range(seg * 4 + 1):
        q = j / seg; th = q * np.pi / 2; f = q % 2; f = f if f <= 1 else 2 - f
        for k, (r, h) in enumerate(pts): P.append([r * np.sin(th), h, r * np.cos(th)]); N.append([nr[k] / l[k] * np.sin(th), ny[k] / l[k], nr[k] / l[k] * np.cos(th)]); U.append(uv(f, k))
    n = len(pts)
    for j in range(seg * 4):
        for k in range(n - 1): a = base + j * n + k; I.extend([a, a + n, a + 1, a + 1, a + n, a + n + 1])
m = .004; r2 = R2 / R; V = lambda v: m + v * (BH / S - 2 * m)
at = lambda q: (q - TOP) / (END - TOP); h0 = H; H += .115      # q: 그림에서의 자리 (0이 테두리 아래, 1이 바닥)
out = [(r2 * .90, 0, 1)] + [(1 + (r2 - 1) * q - (.012 if q > .97 else 0), h0 * (1 - q), at(q)) for q in (.965, .8, .55, .3, .1, .03)] + [(1.025, h0 + .012, at(-.02)), (1.04, h0 + .05, at(-.07)), (1.015, h0 + .09, at(-.115)), (.965, H, at(-.15)), (.915, h0 + .095, at(-.10)), (.895, h0 + .05, at(-.05)), (.90, h0 + .01, at(-.01))]
lathe([(r, h) for r, h, _ in out], lambda f, k: (m + f * (1 - 2 * m), V(out[k][2])))
inn = [(.90, h0 + .01, 0), (.885, h0 * .75, .5), (.86, h0 * .45, 1)]; lathe([(r, h) for r, h, _ in inn], lambda f, k: (TS / S + m + f * (w / S - 2 * m), BH / S + m + inn[k][2] * (TS / S - 2 * m)))
G = 26; base = len(P); g = np.linspace(-1, 1, G); e = .03
for j in g:
    for i in g:
        X, Z = i * np.sqrt(1 - j * j / 2) * .885, j * np.sqrt(1 - i * i / 2) * .885; h = tall(X, Z); n = np.array([tall(X - e, Z) - tall(X + e, Z), 4 * e, tall(X, Z - e) - tall(X, Z + e)]); P.append([X, h0 + h + .03, Z]); N.append(n / np.linalg.norm(n)); U.append(((X + 1) / 2 * TS / S, BH / S + (Z + 1) / 2 * TS / S))
for j in range(G - 1):
    for i in range(G - 1): a = base + j * G + i; I.extend([a, a + G, a + 1, a + 1, a + G, a + G + 1])
P, N, U, I = np.array(P), np.array(N), np.array(U), np.array(I); big = np.ptp(P, axis=0).max(); P /= big; b64 = lambda a: base64.b64encode(a.tobytes()).decode()
o = dict(size=[round(float(q), 4) for q in np.ptp(P, axis=0)], p=b64((P * 32000).round().astype('<i2')), n=b64((N * 127).round().astype('i1')), u=b64((U.clip(0, 1) * 65535).round().astype('<u2')), i=b64(I.astype('<u2')))
json.dump(o, open(f'{OUT}/m-basket.json', 'w'), separators=(',', ':')); print(len(P), '점', len(I) // 3, '면', o['size'], [os.path.getsize(f'{OUT}/{q}') // 1024 for q in ('m-basket.json', 'basket.webp')], 'KB')
