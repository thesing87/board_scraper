"""바닥 밑으로 튀어나온 것(분수의 기둥)을 바닥 높이로 납작하게 누름: 로컬 AI가 지어낸 것이고, 다시 만들어도 또 나옴. turn.py와 pack.mjs 앞에 한 번 (다시 돌려도 됨)
output/art_tool/venv/Scripts/python.exe -X utf8 flat.py fountain [위쪽: x,y,z]     output/art_hole_ai의 glb/와 fix/ 둘 다 고침. 처음 것은 옆에 .was로 남김"""
import json, os, shutil, struct, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); import turn


def base(path, up):
    """위쪽(up)을 바닥의 넓은 평면에 맞춰 바로잡고, 그 평면의 높이를 찾음"""
    v, f = turn.mesh(path); a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]; n = np.cross(b - a, c - a); s = np.linalg.norm(n, axis=1); n = n / np.maximum(s, 1e-12)[:, None]; m = (a + b + c) / 3; up = up / np.linalg.norm(up)
    for lim in (.80, .93, .985, .995): k = n @ -up > lim; w = (n[k] * s[k, None]).sum(0); up = -w / np.linalg.norm(w)      # 아래를 보는 면들의 평균 방향
    k = n @ -up > .97; h = m[k] @ up; q = np.histogram(h, 200, weights=s[k]); i = q[0].argmax(); near = abs(h - (q[1][i] + q[1][i + 1]) / 2) < .012 * np.ptp(v @ up)
    return up, float((h[near] * s[k][near]).sum() / s[k][near].sum())


def first(path):
    """누르기 전 파일. 새로 받거나 다듬은 것(표시가 없음)이면 그것을 처음 것으로 삼음"""
    b = open(path, 'rb').read(); n = struct.unpack_from('<I', b, 12)[0]
    if 'flat' not in json.loads(b[20:20 + n])['asset'].get('extras', {}): shutil.copy(path, path + '.was')
    return path + '.was'


def press(path, up, high):
    was = first(path)
    b = bytearray(open(was, 'rb').read()); n = struct.unpack_from('<I', b, 12)[0]; j = json.loads(b[20:20 + n]); p = j['meshes'][0]['primitives'][0]['attributes']; at = 28 + n
    def view(i): a = j['accessors'][i]; v = j['bufferViews'][a['bufferView']]; assert v.get('byteStride', 12) == 12; return np.frombuffer(b, 'f4', a['count'] * 3, at + v.get('byteOffset', 0) + a.get('byteOffset', 0)).reshape(-1, 3), a
    P, a = view(p['POSITION']); d = P @ up - high; low = d < 0; deep = d.min(); P[low] -= np.outer(d[low], up).astype('f4')
    if 'NORMAL' in p: N, _ = view(p['NORMAL']); N[low & (d < deep * .05)] = -up
    a['min'], a['max'] = P.min(0).tolist(), P.max(0).tolist(); j['asset'].setdefault('extras', {})['flat'] = 1; t = json.dumps(j, separators=(',', ':')).encode(); t += b' ' * (-len(t) % 4); out = bytes(b[:12]) + struct.pack('<I', len(t)) + b'JSON' + t + bytes(b[20 + n:])
    with open(path, 'wb') as f: f.write(out[:8] + struct.pack('<I', len(out)) + out[12:])
    print(os.path.relpath(path, turn.W), '누른 꼭짓점', int(low.sum()), '/', len(P), '깊이', round(float(-deep), 4), '위쪽', np.round(up, 3))


if __name__ == '__main__':
    k = sys.argv[1]; top = np.array([float(x) for x in sys.argv[2].split(',')]) if len(sys.argv) > 2 else turn.spin(*turn.order.view(k), 0)[1]; files = [f'{turn.W}/glb/{k}.glb', f'{turn.W}/fix/{k}/{k}.glb']
    up, high = base(first(files[0]), top)
    for f in files:
        if os.path.exists(f): press(f, up, high)
