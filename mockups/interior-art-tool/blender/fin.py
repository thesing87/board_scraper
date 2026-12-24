"""구운 그림을 앱에서 쓰는 꼴(색·거칠기·요철 webp + glb, 기준색)로. fin.py <일 폴더> <앱 interior 폴더> 이름..."""
import json, os, shutil, sys
import numpy as np
from PIL import Image, ImageFilter
W, OUT = sys.argv[1:3]; mp = f'{OUT}/models.json'; info = json.load(open(mp))
for n in sys.argv[3:]:
    side = 512 if n == 'wc' else 1024; op = lambda k: Image.open(f'{W}/{n}_{k}.png').convert('RGB')
    c = np.asarray(op('c').resize((side,) * 2, Image.BOX), 'f4') / 255; m = np.asarray(op('m').resize((side,) * 2, Image.BOX), 'f4') / 255; ao = np.asarray(op('ao').convert('L').filter(ImageFilter.GaussianBlur(1.3)).resize((side,) * 2, Image.BOX), 'f4')[..., None] / 255
    lin = np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4); used = m[..., 0] > .6; ref = [round(float(v), 4) for v in lin[used].mean(0)]
    low = .72 if n == 'wc' else .34; k = low + (1 - low) * np.clip(ao * 1.06, 0, 1) ** .95; c = np.clip(c * k, 0, 1)
    nm = np.asarray(op('n'), 'f4') / 127.5 - 1; q = len(nm) // (side // 2); nm = nm.reshape(side // 2, q, side // 2, q, 3).mean((1, 3)); nm /= np.linalg.norm(nm, axis=2, keepdims=True) + 1e-6
    for k, a, s, q in (('c', c, side, 84), ('m', m, side // 2, 84), ('n', nm / 2 + .5, side // 2, 88)): Image.fromarray((np.clip(a, 0, 1) * 255 + .5).astype('u1')).resize((s, s), Image.BOX).save(f'{OUT}/{n}_{k}.webp', quality=q, method=6)
    shutil.copyfile(f'{W}/{n}.glb', f'{OUT}/{n}.glb'); info[n] = {'ref': ref}; j = json.load(open(f'{W}/{n}.json'))
    print(n, 'ref', ref, j, [os.path.getsize(f'{OUT}/{n}{e}') // 1024 for e in ('.glb', '_c.webp', '_m.webp', '_n.webp')])
json.dump(info, open(mp, 'w'), separators=(',', ':'))
