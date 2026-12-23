"""과일 몸통: 배경을 지우고, 윤곽을 동그라미(반지름 100)에 꼭 맞게 펴고, 한쪽으로 치우친 빛을 고르게 함 -> cut/f0.png … f10.png
자리는 게임과 같음: 가로 -105~105, 세로 -150~105"""
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from cut import cut
K = 3                                      # 단위 하나에 몇 화소
# 몸통 가운데(미리보기 화소), 꼭지를 피해 윤곽을 믿을 각도(위쪽에서 몇 도 밖부터), 색 손질(밝기, 진하기)
SET = [((386, 455), 42, 1.16, 1.06), ((390, 448), 34, 1.1, 1.12), ((388, 430), 62, 1.04, 1.1), ((385, 430), 48, 1.04, 1.05), ((385, 432), 55, 1.16, 1.1), ((385, 425), 48, 1.08, 1.08),
       ((386, 410), 30, 1.06, 1.04), ((384, 440), 55, 1.05, 1.1), ((385, 415), 22, 1.06, 1.06), ((385, 422), 26, 1.2, 1.05), ((385, 412), 20, 1.06, 1.08)]
def silhouette(al, cx, cy, skip):
    """각도마다 윤곽까지의 거리. 꼭지·잎이 있는 위쪽은 둘레의 부드러운 곡선으로 이음"""
    n = 720; th = np.arange(n) / n * 2 * np.pi; r = np.arange(60, 380, .5); R = np.zeros(n)
    v = nd.map_coordinates(al, [cy + np.outer(np.sin(th), r), cx + np.outer(np.cos(th), r)], order=1)
    for i in range(n):
        low = np.where(v[i] < .5)[0]; R[i] = r[low[0]] if len(low) else r[-1]
    top = np.abs((np.degrees(th) - 270 + 180) % 360 - 180); ok = top > skip
    A = np.stack([np.ones(n)] + [f(k * th) for k in range(1, 7) for f in (np.cos, np.sin)], 1)
    reg = np.diag([0] + [k ** 4 * .02 for k in range(1, 7) for _ in (0, 1)])
    c = np.linalg.solve(A[ok].T @ A[ok] + reg, A[ok].T @ R[ok]); F = A @ c
    # 꼭지가 가린 각도만 옆에서 이어 오고, 옴폭한 곳은 그대로 따라감
    stem = (top < skip) & (R > F * 1.006); stem = nd.binary_dilation(stem, iterations=5) & (top < skip + 6); base = np.minimum(R, F * 1.02); base[~(top < skip)] = R[~(top < skip)]
    i = np.arange(n); base = np.interp(i, i[~stem], base[~stem]); base = nd.minimum_filter1d(base, 9, mode='wrap'); return th, np.minimum(nd.gaussian_filter1d(base, 3, mode='wrap'), base), R
def bake(i):
    (cx, cy), skip, bright, vivid = SET[i]
    im = Image.open(f'raw/f{i}.jpg').convert('RGB'); rgba = np.asarray(cut(im, shadow=True)).astype(np.float32) / 255
    al = rgba[..., 3]; src = np.asarray(im).astype(np.float32) / 255
    ix = nd.distance_transform_edt(~nd.binary_erosion(al > .97, iterations=2), return_distances=False, return_indices=True); src = src[ix[0], ix[1]]     # 바깥은 가장 가까운 몸통 색으로 채워 배경이 비치지 않게
    th, R, raw = silhouette(al, cx, cy, skip); mean = R.mean()
    W, H = 210 * K, 255 * K; y, x = np.mgrid[0:H, 0:W]; X = (x + .5) / K - 105; Y = (y + .5) / K - 150
    rho = np.hypot(X, Y); t = np.arctan2(Y, X) % (2 * np.pi); Rt = np.interp(t, np.r_[th, 2 * np.pi], np.r_[R, R[0]])
    inn = np.minimum(rho, 98.6) / 100 * Rt; out = Rt + (rho - 100) / 100 * mean * {0: 1.32}.get(i, 1)
    pick = lambda a, r: np.stack([nd.map_coordinates(a[..., k], [cy + np.sin(t) * r, cx + np.cos(t) * r], order=1, mode='nearest') for k in range(a.shape[-1])], -1)
    body = pick(src, inn); wild = pick(rgba, out)
    # 치우친 빛 고르기: 밝기(로그)를 낮은 차수의 면으로 재고, 동심원이 아닌 부분만 뺌
    disc = rho < 97; lum = body @ np.array([.3, .59, .11]); L = np.log(np.maximum(lum, .02)); u, v = X / 100, Y / 100
    green = (body[..., 1] > body[..., 0] * 1.12) & (Y < -40) if i in (2, 3, 4, 5, 7) else np.zeros_like(disc)      # 몸통에 걸친 잎
    hue = body / np.maximum(body.max(-1, keepdims=True), .01)
    brown = (Y < -58) & (np.abs(X) < 24) & {0: hue[..., 1] > .8, 1: body.sum(-1) < 1.05, 5: (body[..., 0] < .62) & (hue[..., 1] > .4), 6: body[..., 0] < .52, 7: body[..., 0] < .62, 4: hue[..., 2] < .6, 8: hue[..., 1] > .97, 9: np.zeros_like(disc), 10: np.zeros_like(disc)}.get(i, np.zeros_like(disc))
    brown = nd.binary_opening(brown, iterations=2)
    fit = disc & ~green & ~brown; rr = u * u + v * v
    side = [u, v, u * v, u * u - v * v, u * rr, v * rr, u ** 3 - 3 * u * v * v, 3 * u * u * v - v ** 3]; ring = [np.ones_like(u), rr, rr ** 2, rr ** 3]
    A = np.stack([q[fit] for q in side + ring], 1); c = np.linalg.lstsq(A, L[fit], rcond=None)[0]
    tilt = sum(k * q for k, q in zip(c, side)); k = {7: .35, 0: .4, 3: .35, 5: .6, 6: .45}.get(i, .85)     # 복숭아의 붉은 물은 빛이 아니라 색이라 조금만
    even = np.exp(-np.clip(tilt, -.8, .8) * k); leaf = nd.gaussian_filter((green | brown).astype(np.float32), 2.5)
    body = body * (even * (1 - leaf) + leaf)[..., None]
    # 번들거려 색이 바랜 곳의 진하기를 되살림
    if i not in (4, 7):
        hi, lo = body.max(-1), body.min(-1); S = (hi - lo) / np.maximum(hi, .02); m = fit.astype(np.float32); low = nd.gaussian_filter(S * m, 9 * K) / np.maximum(nd.gaussian_filter(m, 9 * K), .02)
        gain = np.clip(np.percentile(low[fit], 70) / np.maximum(low, .05), 1, 1.9); gain = (gain - 1) * (1 - leaf) + 1; h = hi[..., None]; body = np.clip(h - (h - body) * gain[..., None], 0, 1)
    # 색 손질
    g = body @ np.array([.3, .59, .11]); body = np.clip((g[..., None] + (body - g[..., None]) * vivid), 0, 1) ** (1 / bright)
    inside = np.clip((100 - rho) * K + .5, 0, 1); up = np.clip((75 - np.degrees(np.abs((t - 1.5 * np.pi)))) / 6, 0, 1)
    oa = wild[..., 3] * up * np.clip((rho - 99) * K, 0, 1); oc = np.clip(wild[..., :3], 0, 1) ** (1 / 1.06)
    a = inside + oa * (1 - inside); rgb = (body * inside[..., None] + oc * (oa * (1 - inside))[..., None]) / np.maximum(a, 1e-3)[..., None]
    lb, n = nd.label(a > .3); keep = np.argmax(nd.sum(a, lb, np.arange(1, n + 1))) + 1; a = a * nd.binary_dilation(lb == keep, iterations=2)
    Image.fromarray((np.dstack([rgb, a]) * 255).round().astype(np.uint8), 'RGBA').save(f'cut/f{i}.png'); return raw, R
if __name__ == '__main__':
    import os, sys
    os.makedirs('cut', exist_ok=True)
    from multiprocessing import Pool
    with Pool(4) as p: p.map(bake, range(11), 1)
    b = Image.new('RGB', (6 * 330, 2 * 400), (205, 225, 238))
    for i in range(11):
        f = Image.open(f'cut/f{i}.png').resize((315, 382), Image.LANCZOS); b.paste(f, (i % 6 * 330 + 8, i // 6 * 400 + 8), f)
    b.save(sys.argv[1], quality=90)
