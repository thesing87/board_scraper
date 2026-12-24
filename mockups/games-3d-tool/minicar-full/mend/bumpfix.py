"""요철 그림에서 잘못 구워진 자리(뒤집히거나 빗나간 곳)를 평평하게 메움: bumpfix.py r_이름... (원래 것은 _n0.png)"""
import os, shutil, sys
import cv2, numpy as np
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for k in sys.argv[1:]:
    a, b = f'{H}/form9/{k}_n0.png', f'{H}/form9/{k}_n.png'
    if not os.path.exists(a): shutil.copyfile(b, a)
    n = cv2.imread(a)[..., ::-1].astype('f4') / 127.5 - 1; L = np.linalg.norm(n, axis=2); bad = (n[..., 2] < .42) | (L < .75) | (L > 1.3); med = np.stack([cv2.medianBlur(((n[..., i] + 1) * 127.5).astype('u1'), 5) for i in range(3)], -1).astype('f4') / 127.5 - 1
    odd = np.linalg.norm(n - med, axis=2) > .5; bad |= odd; near = cv2.blur(bad.astype('f4'), (15, 15)); bad |= near > .22      # 얼룩이 몰린 곳은 둘레까지
    m = cv2.GaussianBlur(cv2.dilate(bad.astype('u1'), np.ones((5, 5), 'u1')).astype('f4'), (0, 0), 1.6)[..., None]; flat = np.array([0, 0, 1.], 'f4'); q = np.where(np.abs(n) < 2, n, 0) * (1 - np.clip(m * 1.3, 0, 1)) + flat * np.clip(m * 1.3, 0, 1); q /= np.maximum(np.linalg.norm(q, axis=2, keepdims=True), 1e-3)
    cv2.imwrite(b, ((q + 1) * 127.5).round().clip(0, 255).astype('u1')[..., ::-1]); print(k, '메운 자리', round(float((m > .3).mean()) * 100, 1), '%')
