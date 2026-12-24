"""겉면 그림에서 어울리지 않는 자리만 지우고 둘레의 색으로 메움: wipe9.py pot|lemon|geode ... → skin9/r_이름.png (원래 것은 r_이름_0.png)"""
import shutil, sys, os
import cv2, numpy as np
for k in sys.argv[1:]:
    f = f'skin9/r_{k}.png'; o = f'skin9/r_{k}_0.png'; os.path.exists(o) or shutil.copyfile(f, o); a = cv2.imdecode(np.fromfile(o, 'u1'), 1); h, s, v = cv2.split(cv2.cvtColor(a, cv2.COLOR_BGR2HSV)); K = lambda n: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (n, n))
    if k == 'pot': m = ((s < 120) & (v > 95)).astype('u1'); m = cv2.morphologyEx(cv2.dilate(m, K(9)), cv2.MORPH_CLOSE, K(61)); n, lab, st, _ = cv2.connectedComponentsWithStats(m); keep = [i for i in range(1, n) if st[i, 4] > 2500]; m = np.isin(lab, keep).astype('u1')      # 흰 딱지와 그 안의 글자
    if k == 'lemon': m = ((s < 150) | (v < 110) | (h < 18)).astype('u1'); m = cv2.dilate(m, K(25))
    if k == 'geode':      # 거친 겉돌의 금빛 금만: 푸른 수정과 흰 테두리는 그대로
        rock = cv2.medianBlur(a, 41); warm = (h > 8) & (h < 32) & (s > 70); L = cv2.cvtColor(a, cv2.COLOR_BGR2GRAY).astype(int); R = cv2.cvtColor(rock, cv2.COLOR_BGR2GRAY).astype(int); m = cv2.dilate((warm & (L > R + 14) & (R < 75)).astype('u1'), K(7)); w = cv2.GaussianBlur(m.astype('f4'), (0, 0), 1.5)[..., None]; rnd = np.random.default_rng(1).normal(0, 1, a.shape[:2]).astype('f4'); grain = cv2.GaussianBlur(rnd, (0, 0), 2.5) * 22; out = (a * (1 - w) + (rock * .8 + grain[..., None]) * w).clip(0, 255).astype('u1')
    else: out = cv2.inpaint(a, m, 9, cv2.INPAINT_TELEA)
    cv2.imencode('.png', out)[1].tofile(f); print(k, '지운 자리', round(float((m > 0).mean()) * 100, 2), '%')
