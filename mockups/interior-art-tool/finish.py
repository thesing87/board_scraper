"""웹용 GLB 마무리: 고른 색을 입힐 곳(가림막)을 찾아 금속·거칠기 그림의 빨강 칸에 넣고, 그림을 줄여 다시 담음.
사용법: finish.py <나올 폴더> [이름...]   (web/<이름>.glb → <나올 폴더>/<이름>.glb, models.json)"""
import io
import json
import os
import struct
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
# 색을 입힐 곳: 이 색과 비슷한 곳 (둘째 값은 너그러움: 색조 차이, 셋째는 밝기 차이를 얼마나 볼지)
TINT = {
    'r_sofa': ('#98918a', 11, .12), 's_sofa': ('#d6cabd', 11, .12),
    'r_chair': ('#a5a3a3', 12, .12), 's_chair': ('#bdb4b0', 12, .12),
    'r_plant': ('#4d6e2c', 26, .05), 's_plant': ('#86a558', 24, .05),
    'r_lamp': ('#eeebe6', 12, .5), 's_lamp': ('#f0e4d8', 12, .5),
    'r_bed': ('#b5a392', 6, .6), 's_bed': ('#e6cba9', 9, .5),
    'q_bed': ('#c3b49f', 9, .22), 'q_wc': ('#efeeee', 9, .45), 'q_vanity': ('#dcc29c', 12, .3), 'q_acwall': ('#efefef', 9, .5),
    'q_shirt': ('#d9c3a3', 13, .12), 'q_coat': ('#b9a48f', 10, .12), 'q_knit': ('#c2ab93', 10, .12), 'q_fold': ('#cdb48f', 14, .1), 'q_basket': None,
    'r_tree': ('#47662a', 26, .05), 's_tree': ('#93b14c', 26, .05),
}


def read(path):
    d = open(path, 'rb').read()
    n = struct.unpack('<I', d[12:16])[0]
    return json.loads(d[20:20 + n]), d[28 + n:]


def lab(c):
    c = np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)
    x = c @ np.array([[.4124, .3576, .1805], [.2126, .7152, .0722], [.0193, .1192, .9505]]).T / np.array([.9505, 1, 1.089])
    f = np.where(x > .008856, np.cbrt(x), 7.787 * x + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


# 앱에서 쓰는 이름 → (만든 이름, 색 그림 한 변)
FINAL = {'sofa': ('r_sofa', 1024), 'bed': ('q_bed', 1024), 'chair': ('r_chair', 1024), 'plant': ('r_plant', 1024), 'wc': ('q_wc', 512), 'vanity': ('q_vanity', 1024),
         'shirt': ('q_shirt', 512), 'coat': ('q_coat', 512), 'fold': ('q_fold', 512)}


def work(final, out):
    name, side = FINAL[final]
    info, body = read(f'{HERE}/web/{name}.glb')
    mat = info['materials'][0]
    pbr = mat['pbrMetallicRoughness']
    src = lambda t: (lambda x: x.get('extensions', {}).get('EXT_texture_webp', {}).get('source', x.get('source')))(info['textures'][t['index']])
    at = {'color': src(pbr['baseColorTexture']), 'metal': src(pbr['metallicRoughnessTexture']), 'bumps': src(mat['normalTexture'])}

    def picture(i):
        v = info['bufferViews'][info['images'][i]['bufferView']]
        s = v.get('byteOffset', 0)
        return Image.open(io.BytesIO(body[s:s + v['byteLength']])).convert('RGB')
    pic = {k: picture(i) for k, i in at.items()}
    color = np.asarray(pic['color'].resize((side // 2,) * 2, Image.BOX), 'f4') / 255
    ref, about = None, {}
    mask = np.zeros(color.shape[:2], 'f4')
    if TINT.get(name):
        hint, tol, bright = TINT[name]
        want = lab(np.array([int(hint[i:i + 2], 16) for i in (1, 3, 5)], 'f4')[None] / 255)[0]
        x = lab(color)
        far = np.sqrt((x[..., 1] - want[1]) ** 2 + (x[..., 2] - want[2]) ** 2 + (bright * (x[..., 0] - want[0])) ** 2)
        mask = np.clip((tol * 1.25 - far) / (tol * .5), 0, 1)
        linear = np.where(color <= .04045, color / 12.92, ((color + .055) / 1.055) ** 2.4)
        # 기준색: 빈 곳(검정)과 그늘진 어두운 곳은 빼고 잼. 섞이면 고른 색보다 밝게 나옴
        used = (mask > .6) & (x[..., 0] > 12)
        used &= x[..., 0] >= np.percentile(x[..., 0][used], 30)
        ref = [round(float(v), 4) for v in linear[used].mean(0)]
        about = {'ref': ref, 'share': round(float(used.mean()), 2)}
    ao = f'{HERE}/web/{name}_ao.png'
    if os.path.exists(ao):
        k = np.asarray(Image.open(ao).convert('L').resize((side,) * 2, Image.BICUBIC), 'f4')[..., None] / 255
        low = .8 if final == 'wc' else .38   # 도기는 그늘을 옅게 (밑동 가장자리가 지저분해 보임)
        k = low + (1 - low) * np.clip(k * 1.06, 0, 1) ** .9
        pic['color'] = Image.fromarray((np.asarray(pic['color'].resize((side,) * 2, Image.LANCZOS), 'f4') * k).astype('u1'))
    if final == 'wc':   # 도기: 그림에 섞인 회색 얼룩(밑동)을 지움
        a = np.asarray(pic['color'], 'f4')
        pic['color'] = Image.fromarray(np.maximum(a, 205).astype('u1'))
        mask[:] = 1
    metal = np.asarray(pic['metal'].resize((side // 2,) * 2, Image.BOX)).copy()
    metal[..., 0] = (mask * 255).astype('u1')
    # 그림은 모델 밖에 따로 둠 (사이트의 보안 규칙이 모델 안에 든 그림을 막음)
    for k, im, q in (('c', pic['color'].resize((side,) * 2, Image.LANCZOS), 80), ('m', Image.fromarray(metal), 82), ('n', pic['bumps'].resize((side // 2,) * 2, Image.LANCZOS), 82)):
        im.save(f'{out}/{final}_{k}.webp', quality=q, method=6)
    drop = {i['bufferView'] for i in info['images']}
    data, views, at2 = bytearray(), [], {}
    for i, v in enumerate(info['bufferViews']):
        if i in drop:
            continue
        s = v.get('byteOffset', 0)
        part = body[s:s + v['byteLength']]
        at2[i] = len(views)
        views.append({**v, 'byteOffset': len(data), 'byteLength': len(part)})
        data += part + bytes(-len(part) % 4)
    for c in info['accessors']:
        c['bufferView'] = at2[c['bufferView']]
    for k in ('images', 'textures', 'samplers', 'materials', 'extensionsUsed', 'extensionsRequired'):
        info.pop(k, None)
    for m in info['meshes']:
        for prim in m['primitives']:
            prim.pop('material', None)
    info['bufferViews'] = views
    info['buffers'][0]['byteLength'] = len(data)
    head = json.dumps(info, separators=(',', ':')).encode()
    head += b' ' * (-len(head) % 4)
    glb = struct.pack('<4sIII4s', b'glTF', 2, 28 + len(head) + len(data), len(head), b'JSON') + head + struct.pack('<I4s', len(data), b'BIN\0') + bytes(data)
    open(f'{out}/{final}.glb', 'wb').write(glb)
    total = len(glb) + sum(os.path.getsize(f'{out}/{final}_{k}.webp') for k in 'cmn')
    size = json.load(open(f'{HERE}/web/{name}.json'))['size']
    print(name, total // 1024, 'KB (모양', len(glb) // 1024, ')', size, about, flush=True)
    return {'size': size, **({'ref': ref} if ref else {})}


if __name__ == '__main__':
    out = sys.argv[1]
    names = sys.argv[2:] or [f for f, (n, _) in FINAL.items() if os.path.exists(f'{HERE}/web/{n}.json')]
    p = f'{out}/models.json'
    known = json.load(open(p)) if os.path.exists(p) else {}
    known.update({n: work(n, out) for n in names})
    json.dump({k: {'ref': v['ref']} for k, v in known.items() if v.get('ref')}, open(p, 'w'), separators=(',', ':'))
