"""흰 바탕 잎 그림 → 바탕을 없앤 잎 뭉치 (tex/leaf.webp, tex/spray.webp). 가장자리에 흰 테가 안 남도록 잎 색을 바깥으로 번지게 함"""
import os, sys
import numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage as nd
H = os.path.dirname(os.path.abspath(__file__))
for n in sys.argv[1:] or ('leaf', 'spray'):
    a = np.asarray(Image.open(f'{H}/pic/{n}.png').convert('RGB'), 'f4') / 255
    sat = a.max(-1) - a.min(-1); white = a.min(-1)
    k = np.clip((.80 - white) / .22 + sat * 1.2, 0, 1)          # 1 = 잎, 0 = 흰 바탕
    lab, c = nd.label(k > .5); size = np.bincount(lab.ravel()); size[0] = 0
    k *= nd.binary_dilation(size[lab] > 160, iterations=3)       # 떨어진 티끌은 지움
    ys, xs = np.where(k > .5); y0, y1, x0, x1 = ys.min(), ys.max(), xs.min(), xs.max()
    core = k > .92
    i = nd.distance_transform_edt(~core, return_distances=False, return_indices=True)
    rgb = a[i[0], i[1]]
    im = Image.fromarray((np.dstack([rgb, k]) * 255).astype('u1'), 'RGBA').crop((x0, y0, x1 + 1, y1 + 1))
    im = im.resize((512, 512), Image.LANCZOS); im.save(f'{H}/tex/{n}.webp', quality=84, method=6, exact=True)
    m = np.asarray(im, 'f4')[..., 3] > 128; print(n, (x1 - x0, y1 - y0), '잎이 찬 정도', round(float(m.mean()), 2), os.path.getsize(f'{H}/tex/{n}.webp') // 1024, 'KB', '평균 색', np.asarray(im)[m][:, :3].mean(0).round())
