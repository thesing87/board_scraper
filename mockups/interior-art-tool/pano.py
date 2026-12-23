# 풍경 그림을 두 번 이어 한 바퀴로 (먼 숲이 멀리 작게, 또렷하게). 이음매는 겹쳐 녹이고, 어두운 숲은 조금 밝힘. 지평선 풀빛을 안개색으로
import sys, numpy as np
from PIL import Image
a = np.asarray(Image.open('E:/git/board_scraper/output/art_interior/pic/pano2.png').convert('RGB'), 'f4') / 255
f = 200; k = np.linspace(0, 1, f)[None, :, None]; b = a[:, f:].copy(); b[:, -f:] = b[:, -f:] * (1 - k) + a[:, :f] * k     # 끝을 처음과 겹쳐 녹임
b = np.asarray(Image.fromarray((b * 255).astype('u1')).resize((2048, 1024), Image.LANCZOS), 'f4') / 255
lum = b.mean(-1, keepdims=True); b = np.clip(b * (1 + .55 * np.clip(.42 - lum, 0, 1) / .42), 0, 1)
H = 540                                                                                                                # 지평선(숲 밑)이 있는 줄
out = np.zeros((2048, 2048, 3), 'f4'); top = 1024 - H; out[top:top + 1024] = b
sky = b[:40].mean((0, 1)); deep = sky * np.array([.62, .74, .9]); t = np.linspace(0, 1, top)[:, None, None]
edge = np.asarray(Image.fromarray((b[:6].mean(0, keepdims=True) * 255).astype('u1')), 'f4') / 255; out[:top] = deep * (1 - t) + (edge * t ** 3 + sky * (1 - t ** 3)) * t
out[top + 1024:] = b[-60:].mean((0, 1))
for i in range(80): out[top - 40 + i] = out[top - 40 + i]                                                              # 위쪽 하늘은 그대로
im = Image.fromarray((np.concatenate([out, out], 1) * 255).astype('u1')); im.save(sys.argv[1], quality=80, method=6)
c = b[H + 14:H + 40].mean((0, 1)); print(im.size, '#%02x%02x%02x' % tuple(int(v * 255) for v in c))
im.resize((1024, 512)).save('shots/pano_see.jpg')
