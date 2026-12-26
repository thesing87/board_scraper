"""3D 수정 도구(tools/mesh_fix) 시험: 일부러 망가뜨린 공을 고치게 해 봄. 블렌더가 없는 PC면 건너뜀 (1분쯤)
output/art_tool/venv/Scripts/python.exe tests/test_mesh_fix.py"""
import glob
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, 'tools', 'mesh_fix', 'fix.py')


def ball(across, r=1., at=(0, 0, 0)):
    """물결진 공 (닫힌 겉면): 점과 면"""
    u, v = np.meshgrid(np.arange(across * 2) * np.pi / across, np.arange(1, across) * np.pi / across)
    w = r * (1 + .12 * np.sin(3 * u) * np.sin(v) ** 2 + .1 * np.cos(v))
    p = np.stack([w * np.sin(v) * np.cos(u), w * np.cos(v), 1.3 * w * np.sin(v) * np.sin(u)], -1).reshape(-1, 3)
    p = np.r_[p, [[0, 1.1 * r, 0], [0, -.9 * r, 0]]] + at
    n, m, f = across * 2, across - 1, []
    for i in range(m - 1):
        for j in range(n):
            a, b, c, d = i * n + j, i * n + (j + 1) % n, (i + 1) * n + j, (i + 1) * n + (j + 1) % n
            f += [(a, b, c), (b, d, c)]
    f += [(n * m, (j + 1) % n, j) for j in range(n)] + [(n * m + 1, (m - 1) * n + j, (m - 1) * n + (j + 1) % n) for j in range(n)]
    return p, np.array(f)


def glb(path, bodies, **more):
    """모양들을 하나의 GLB로"""
    p, f, k = [], [], 0
    for a, b in bodies:
        p.append(a)
        f.append(b + k)
        k += len(a)
    p, f = np.concatenate(p).astype('<f4'), np.concatenate(f).astype('<u4')
    uv = (np.c_[np.arctan2(p[:, 0], p[:, 2]) / 6.2832 + .5, p[:, 1] / 3 + .5]).astype('<f4')
    blob = p.tobytes() + uv.tobytes() + f.tobytes()
    views, at = [], 0
    for x in (p, uv, f):
        views.append(dict(buffer=0, byteOffset=at, byteLength=x.nbytes))
        at += x.nbytes
    j = json.dumps(dict(asset=dict(version='2.0'), scene=0, scenes=[dict(nodes=[0])], nodes=[dict(mesh=0)], materials=[dict(pbrMetallicRoughness=dict(baseColorFactor=[.7, .4, .2, 1]))],
                        meshes=[dict(primitives=[dict(attributes=dict(POSITION=0, TEXCOORD_0=1), indices=2, material=0)])], buffers=[dict(byteLength=len(blob))], bufferViews=views,
                        accessors=[dict(bufferView=0, componentType=5126, count=len(p), type='VEC3', min=p.min(0).tolist(), max=p.max(0).tolist()),
                                   dict(bufferView=1, componentType=5126, count=len(p), type='VEC2'), dict(bufferView=2, componentType=5125, count=f.size, type='SCALAR')], **more)).encode()
    j += b' ' * (-len(j) % 4)
    with open(path, 'wb') as o:
        o.write(struct.pack('<4sII', b'glTF', 2, 28 + len(j) + len(blob)) + struct.pack('<I4s', len(j), b'JSON') + j + struct.pack('<I4s', len(blob), b'BIN\0') + blob)
    return path


def fix(*args):
    r = subprocess.run([sys.executable, TOOL, *args, '--no-ai'], capture_output=True, text=True, encoding='utf-8', errors='replace')
    return r.returncode, r.stdout + r.stderr


def report(out):
    with open(os.path.join(out, 'report.json'), encoding='utf-8') as f:
        return json.load(f)


def main():
    d = tempfile.mkdtemp(prefix='mesh_fix_')
    at = lambda *n: os.path.join(d, *n)
    p, f = ball(48)
    middle = p[f].mean(1)
    broken = f[~((np.abs(middle[:, 0]) < .09) & (np.abs(middle[:, 1]) < .09) & (middle[:, 2] > 0))]       # 앞에 작은 구멍
    small, sf = ball(8, .02, (1.9, .2, 0))                                                           # 떠다니는 조각
    other, of = ball(14, .5, (0, -1.6, 0))                                                           # 안팎이 뒤집힌 덩어리
    glb(at('broken.glb'), [(p, broken), (small, sf), (other, of[:, ::-1])])
    glb(at('fine.glb'), [(p, f)])
    big, bf = ball(110)
    a = np.radians(37)
    glb(at('source.glb'), [(2.5 * big @ np.array([[np.cos(a), 0, -np.sin(a)], [0, 1, 0], [np.sin(a), 0, np.cos(a)]]) + 3, bf)])       # 큰 원본: 돌아가 있고 크기도 다름
    rough, rf = ball(9)
    glb(at('rough.glb'), [(rough, rf)])
    glb(at('bones.glb'), [(p, f)], skins=[dict(joints=[0])])
    before = hashlib.sha256(open(at('broken.glb'), 'rb').read()).hexdigest()
    with ThreadPoolExecutor(2) as pool:
        jobs = {k: pool.submit(fix, *v) for k, v in dict(broken=(at('broken.glb'), '--out', at('o1')), fine=(at('fine.glb'), '--out', at('o2')), rough=(at('rough.glb'), '--src', at('source.glb'), '--out', at('o3')),
                                                         check=(at('broken.glb'), '--check', '--out', at('o4')), less=(at('source.glb'), '--faces', '6000', '--out', at('o6')), bones=(at('bones.glb'), '--out', at('o5')), here=(at('fine.glb'), '--out', d)).items()}
        got = {k: v.result() for k, v in jobs.items()}
    for k in ('broken', 'fine', 'rough', 'check', 'less'):
        assert got[k][0] == 0, f'{k}: {got[k][1]}'
    r = report(at('o1'))
    assert r['facts']['made']['살짝']['did'] == dict(floating=1, flipped=1, holes=1), r['facts']['made']
    assert r['best'] == '살짝' and r['table']['살짝']['hole'] < .05 < r['table']['지금']['hole'], r['table']
    assert os.path.exists(at('o1', 'broken.glb')) and os.path.exists(at('o1', 'look.jpg'))
    assert hashlib.sha256(open(at('broken.glb'), 'rb').read()).hexdigest() == before, '원본이 바뀜'
    r = report(at('o2'))
    assert r['best'] == '지금' and not r['files'], '멀쩡한 것을 고침'
    r = report(at('o3'))
    assert r['facts']['apart'] < .02 and r['best'].startswith('다시') and r['table'][r['best']]['shape'] < r['table']['지금']['shape'], r['table']
    r = report(at('o6'))
    assert r['best'] == '다시 가' and r['facts']['made']['다시 가']['faces'] < 7000 and r['table']['다시 가']['bad'] < 3, r['table']
    assert not report(at('o4'))['files'] and not report(at('o4'))['facts']['made'], '재기만 하라고 했는데 고침'
    assert got['bones'][0] and '뼈대' in got['bones'][1] and got['here'][0] and '만들지 않음' in got['here'][1], (got['bones'], got['here'])
    print('3D 수정 도구: 구멍·떠다니는 조각·뒤집힌 면을 고치고, 멀쩡한 것과 원본은 그대로 둠')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    if os.environ.get('BLENDER') or glob.glob(r'C:\Program Files\Blender Foundation\Blender *\blender.exe') or shutil.which('blender'):
        main()
    else:
        print('건너뜀: Blender가 없음')
