"""웹용으로 묶기: web/<그림체>_<이름>.glb → 시안 폴더. pack.py [FILL=1이면 아직 없는 것은 있는 것으로]"""
import json, os, re, sys
import numpy as np
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = r'E:\git\board_scraper\mockups\games-minicar'
src = open(HERE + '/../art_submarine/pack.py', encoding='utf-8').read(); src = src[:src.index('for s in sys.argv[2:]')]          # 읽기·돌리기·줄이기 함수는 같은 것을 씀
sys.argv = ['x', OUT]; exec(compile(src.replace("HERE = os.path.dirname(os.path.abspath(__file__));", f"HERE = {HERE!r};"), 'pack', 'exec'))
WHEEL = json.load(open(HERE + '/wheel.json')) if os.path.exists(HERE + '/wheel.json') else {}
CARS = ['red', 'blue', 'yellow', 'green']; KINDS = CARS + ['cat', 'teddy', 'duck', 'mug']
for s in 'rs':
    os.makedirs(f'{OUT}/{s}', exist_ok=True); pack = {}
    for k in KINDS:
        t = 'r' if k == 'mug' else s; f = f'{HERE}/web/{t}_{k}.glb'
        if not os.path.exists(f):
            print('없음', t, k)
            if not os.environ.get('FILL'): continue
            c = [x for x in (f'{HERE}/web/{"sr"[s == "s"]}_{k}.glb', f'{HERE}/web/{s}_cat.glb', f'{HERE}/web/r_cat.glb', HERE + '/../art_submarine/web/r_clown.glb') if os.path.exists(x)]; f = c[0]
        p, n, u, i, color, bump = read(f); me = os.path.basename(f)[:-4]
        if me in YAW: p, n = turn(p, *YAW[me]), turn(n, *YAW[me])
        lo, hi = p.min(0), p.max(0); size = hi - lo; big = size[2] if me[2:] in CARS else size.max(); p = (p - [(lo[0] + hi[0]) / 2, lo[1], (lo[2] + hi[2]) / 2]) / big     # 차는 길이가 1
        far = np.abs(p).max(); assert far <= 1.03, (s, k, far)
        ao = f[:-4] + '_ao.png'
        if os.path.exists(ao): a = np.asarray(Image.open(ao).convert('L').resize(color.size), 'f4') / 255; lift = 1.28 if me[2:] in CARS else 1; a = (.78 + .22 * np.clip(a * 1.15, 0, 1)) * lift if me[2:] in CARS else .5 + .5 * np.clip(a * 1.15, 0, 1); color = Image.fromarray((np.asarray(color, 'f4') * a[..., None]).clip(0, 255).astype('u1'))
        side = 1024 if k in CARS else 512; color.resize((side, side), Image.LANCZOS).save(f'{OUT}/{s}/{k}.webp', quality=86, method=6)
        pack[k] = dict(size=[round(float(x / big), 4) for x in size], p=b64((p * 32000).round().clip(-32767, 32767).astype('<i2')), n=b64((n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-6) * 127).round().astype('i1')), u=b64((u.clip(0, 1) * 65535).round().astype('<u2')), i=b64(i.astype('<u2')))
        if me in WHEEL: pack[k]['wheel'] = WHEEL[me]
    json.dump(pack, open(f'{OUT}/m_{s}.json', 'w'), separators=(',', ':'))
    im = Image.open(f'{HERE}/pic/{s}_wheel.png').convert('RGB'); w = im.width; m = int(w * (.012 if s == 'r' else .02)); im.crop((m, m, w - m, w - m)).resize((256, 256), Image.LANCZOS).save(f'{OUT}/{s}/wheel.webp', quality=86, method=6)
    print(s, sum(os.path.getsize(f'{OUT}/{s}/{f}') for f in os.listdir(f'{OUT}/{s}')) // 1024, 'KB 그림 ·', os.path.getsize(f'{OUT}/m_{s}.json') // 1024, 'KB 모양')
for i in (0, 1):
    if os.path.exists(f'{HERE}/pic/cover_{i}.png'): Image.open(f'{HERE}/pic/cover_{i}.png').convert('RGB').resize((416, 512), Image.LANCZOS).save(f'{OUT}/cover_{i}.webp', quality=86, method=6)
b = Image.open(HERE + '/pic/blocks.png').convert('RGB'); a = np.asarray(b, 'f4'); sheet = Image.new('RGB', (768, 512)); W, H = b.size
for i in range(6):                                                                    # 칸마다 나무 테두리까지 딱 맞게 자름
    x0, y0 = i % 3 * W // 3, i // 3 * H // 2; q = a[y0:y0 + H // 2, x0:x0 + W // 3]; sat = q.max(2) - q.min(2); m = sat > 62; ys, xs = np.where(m.mean(1) > .25)[0], np.where(m.mean(0) > .25)[0]
    sheet.paste(b.crop((x0 + xs[0] - 4, y0 + ys[0] - 4, x0 + xs[-1] + 5, y0 + ys[-1] + 5)).resize((256, 256), Image.LANCZOS), (i % 3 * 256, i // 3 * 256))
sheet.save(OUT + '/blocks.webp', quality=88, method=6)
v = Image.open(HERE + '/pic/r_vac.png').convert('RGB'); a = np.asarray(v.convert('L'), 'f4'); m = a < 235; ys, xs = np.where(m.mean(1) > .004)[0], np.where(m.mean(0) > .004)[0]; v.crop((xs[0], ys[0], xs[-1], ys[-1])).resize((384, 384), Image.LANCZOS).save(OUT + '/vac.webp', quality=88, method=6)
