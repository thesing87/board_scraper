"""나머지: 유리병(jar-back·jar-front), 뚜껑, 제목 둘, 선반, 단추, 종이, 떠다니는 것, 풍경 열여섯 -> cut/"""
import numpy as np
from PIL import Image, ImageFilter, ImageEnhance
from scipy import ndimage as nd
from cut import cut, trim
raw = lambda k: Image.open(f'raw/{k}.jpg').convert('RGB')
def glass():
    """검은 바탕의 유리에서 빛만 뽑아(밝기가 곧 불투명도) 게임의 병 꼴에 맞춤. 네모는 가로 -24~424, 세로 -30~546, 단위 하나에 2.5화소"""
    K = 2.5; a = np.asarray(raw('jar')).astype(np.float32) / 255; a = np.maximum(a - .1, 0) / .9
    W, H = round(448 * K), round(576 * K); y, x = np.mgrid[0:H, 0:W]; X = (x + .5) / K - 24; Y = (y + .5) / K - 30
    k = 502 / 418; sx = 133 + (X + 9) * k                                   # 벽: 바깥 폭 418
    low = 720 - (535 - Y) * k; cut0 = 535 - 150                              # 바닥 150은 그대로, 그 위는 늘임
    sy = np.where(Y > cut0, low, 205 + (Y + 4) / (cut0 + 4) * (720 - 150 * k - 205))
    wall = np.stack([nd.map_coordinates(a[..., c], [sy, sx], order=1) for c in range(3)], -1)
    wall *= np.clip((Y + 2) / 14, 0, 1)[..., None]
    inner = np.clip((X - 22) / 26, 0, 1) * np.clip((378 - X) / 26, 0, 1) * np.clip((516 - Y) / 14, 0, 1); wall *= (1 - .5 * inner)[..., None]     # 바닥의 빛이 과일 얼굴을 가리지 않게
    lx = 383.5 + (X - 200) * (457 / 424); ly = 78 + (Y + 3) * (33 / 15.5)      # 테두리: 납작한 타원으로
    lip = np.stack([nd.map_coordinates(a[..., c], [ly, lx], order=1) for c in range(3)], -1); lip *= ((ly > 42) & (ly < 113))[..., None]
    def save(v, f):
        al = np.clip(v.max(-1) * 1.15, 0, 1); q = v / np.maximum(v.max(-1, keepdims=True), 1e-3); Image.fromarray((np.dstack([q * .35 + .65, al ** .85]) * 255).clip(0, 255).astype(np.uint8), 'RGBA').save(f)
    back = lip * np.clip((-2 - Y) / 2, 0, 1)[..., None]; front = np.maximum(wall, lip * np.clip((Y + 4) / 2, 0, 1)[..., None])
    save(back, 'cut/jar-back.png'); save(front, 'cut/jar-front.png')
def logos():
    a = trim(cut(raw('logo1'), hole=1e9), 3); a.save('cut/logo1.png'); print('logo1', a.size)
    b = trim(cut(raw('logo'), hole=1e9), 3); s = Image.open('cut/sit.png'); w = round(b.width * .37); s = s.resize((w, round(s.height * w / s.width)), Image.LANCZOS)
    up = round(s.height * .86); c = Image.new('RGBA', (b.width, b.height + up - 58)); c.alpha_composite(b, (0, up - 58)); c.alpha_composite(s, (round(b.width * .47), 0)); c.save('cut/logo2.png'); print('logo2', c.size)
def things():
    for k in ('lid', 'shelf', 'button'):
        q = trim(cut(raw(k), shadow=k == 'button', hole=60 if k == 'lid' else 1e9), 2); q.save(f'cut/{k}.png'); print(k, q.size)
    a = np.asarray(raw('bits')).astype(np.float32) / 255
    for i, k in enumerate(['petal', 'blossom', 'petal2', 'maple', 'maple2', 'ginkgo', 'flake', 'snow', 'fly']):
        c = a[i // 3 * 256:i // 3 * 256 + 256, i % 3 * 256:i % 3 * 256 + 256]; m = c.max(-1); lb, n = nd.label(m > .1); big = np.argmax(nd.sum(m > .1, lb, np.arange(1, n + 1))) + 1
        solid = nd.binary_fill_holes(lb == big); al = np.clip((m - .06) / (.3 if k != 'fly' else .32), 0, 1) * nd.binary_dilation(solid, iterations=2)
        if k != 'fly': al = np.maximum(al, nd.binary_erosion(solid, iterations=3))
        q = Image.fromarray((np.dstack([np.clip(c / np.maximum(al, .3)[..., None], 0, 1), al]) * 255).astype(np.uint8), 'RGBA'); trim(q, 2).save(f'cut/{k}.png')
    for k in ('paper', 'paper-night'): raw(k).save(f'cut/{k}.png')
ORIG = dict(zip(['spring', 'summer', 'autumn', 'winter', 'spring-night', 'summer-night', 'autumn-night', 'winter-night', 'spring-w', 'summer-w', 'autumn-w', 'winter-w', 'spring-w-night', 'summer-w-night', 'autumn-w-night', 'winter-w-night'], [636, 622, 624, 562, 652, 638, 640, 626, 642, 644, 646, 628, 654, 656, 658, 648]))
def scene(k):
    """풍경: 대시보드에서 받은 원본 orig/local-ai-번호.png를 크기 그대로"""
    im = Image.open(f'orig/local-ai-{ORIG[k]}.png').convert('RGB'); im.save(f'cut/{k}.webp', quality=82, method=6); return k, im.size
if __name__ == '__main__':
    from multiprocessing import Pool
    S = [s + w + n for s in ('spring', 'summer', 'autumn', 'winter') for w in ('', '-w') for n in ('', '-night')]
    with Pool(4) as p: r = [p.apply_async(f) for f in (glass, logos, things)]; q = p.map_async(scene, S, 2); [z.get() for z in r]; print(q.get())
