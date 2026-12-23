"""시험용 가짜 PC: pc_agent/agent.py의 진짜 요청 처리(주소·서명·작업 번호 확인)에 가짜 AI를 붙임.
AI를 켜거나 이 PC의 전원을 건드리지 않음 (전원 명령은 powers에 적기만 함)"""
import base64
import json
import os
import struct
import sys
import tempfile
import threading
import time
from http.server import ThreadingHTTPServer

from common import ROOT

sys.path.insert(0, os.path.join(ROOT, 'pc_agent'))
import agent  # noqa: E402

KEY = 'k' * 43
# 8×8 회색 JPEG·PNG (진짜 그림 파일)
JPG = base64.b64decode('/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRofHh0aHBwgJC4nICIsIxwcKDcpLDAxNDQ0Hyc5PTgyPC4zNDL/wAALCAAIAAgBAREA'
                       '/8QAHwAAAQUBAQEBAQEAAAAAAAAAAAECAwQFBgcICQoL/8QAtRAAAgEDAwIEAwUFBAQAAAF9AQIDAAQRBRIhMUEGE1FhByJxFDKBkaEII0KxwRVS0fAkM2JyggkKFhcYGRolJicoKSo0NTY3ODk6Q0RF'
                       'RkdISUpTVFVWV1hZWmNkZWZnaGlqc3R1dnd4eXqDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uHi4+Tl5ufo6erx8vP09fb3+Pn6/9oACAEBAAA/APn+v//Z')
PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAgAAAAICAIAAABLbSncAAAAEklEQVR4nGNoaGjAihgGlwQAnPdgAUVMxPEAAAAASUVORK5CYII=')

SOUND = b'ID3' + b'\0' * 2000


def box_glb():
    """무늬(PNG)가 든 진짜 GLB: 너비 1, 높이 2, 깊이 0.5인 상자 (면 12개)"""
    points, normals, uvs, corners = [], [], [], []
    for axis in range(3):
        for side in (1, -1):
            start = len(points)
            for u, v in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                p = [0, 0, 0]
                p[axis], p[(axis + 1) % 3], p[(axis + 2) % 3] = side, u * side, v
                points.append((p[0] * .5, p[1], p[2] * .25))
                normals.append([side if i == axis else 0 for i in range(3)])
                uvs.append(((u + 1) / 2, (v + 1) / 2))
            corners += [start, start + 1, start + 2, start, start + 2, start + 3]
    parts = [b''.join(struct.pack(f'<{len(r)}f', *r) for r in rows) for rows in (points, normals, uvs)] + [struct.pack(f'<{len(corners)}I', *corners), PNG]
    views, body = [], b''
    for part in parts:
        views.append({'buffer': 0, 'byteOffset': len(body), 'byteLength': len(part)})
        body += part + bytes(-len(part) % 4)
    kinds = (('VEC3', 24, 5126), ('VEC3', 24, 5126), ('VEC2', 24, 5126), ('SCALAR', 36, 5125))
    info = {'asset': {'version': '2.0'}, 'scene': 0, 'scenes': [{'nodes': [0]}], 'nodes': [{'mesh': 0}],
            'meshes': [{'primitives': [{'attributes': {'POSITION': 0, 'NORMAL': 1, 'TEXCOORD_0': 2}, 'indices': 3, 'material': 0}]}],
            'accessors': [{'bufferView': i, 'componentType': c, 'count': n, 'type': t} for i, (t, n, c) in enumerate(kinds)],
            'materials': [{'pbrMetallicRoughness': {'baseColorTexture': {'index': 0}, 'metallicFactor': 0}}], 'textures': [{'source': 0}],
            'images': [{'bufferView': 4, 'mimeType': 'image/png'}], 'bufferViews': views, 'buffers': [{'byteLength': len(body)}]}
    info['accessors'][0].update(min=[-.5, -1, -.25], max=[.5, 1, .25])
    head = json.dumps(info).encode()
    head += b' ' * (-len(head) % 4)
    return struct.pack('<4sIII4s', b'glTF', 2, 28 + len(head) + len(body), len(head), b'JSON') + head + struct.pack('<I4s', len(body), b'BIN\0') + body


class FakeEngines:
    def __init__(self):
        self.state, self.on, self.starting, self.stopping, self.last_used = 'off', False, False, False, time.time()

    def touch(self):
        pass

    def in_use(self):
        return False

    def status(self):
        up = self.state == 'on'
        return {'state': self.state, 'engines': dict.fromkeys(('ollama', 'comfyui', 'webui'), up), 'off_in': 1700 if up else None}

    def start(self):
        self.state = 'on'

    def need(self, name, job):
        if self.state != 'on':
            job.note('AI를 켜는 중')
            self.start()

    def stop(self):
        self.state = 'off'


class FakePC:
    """on()으로 켜고 off()로 끔 (포트를 열고 닫음). hold를 걸면 작업이 풀 때까지 멈춰 있음"""

    def __init__(self, port):
        self.port, self.server, self.specs, self.powers = port, None, [], []
        self.hold = threading.Event()
        self.hold.set()
        self.user_active = False
        agent.WORK = os.path.join(tempfile.mkdtemp(), 'work')
        agent.Engines = FakeEngines
        agent.chat, agent.make, agent.make_sound, agent.make_model = self._chat, self._make, self._make_sound, self._make_model
        agent.gpu_memory = lambda: {'used': 1400, 'total': 16303}
        agent.someone_active = lambda: self.user_active
        agent.keep_awake = lambda on: None
        self.boot()

    def boot(self):
        """새로 켠 PC: 하던 일은 모두 잊음"""
        self.agent = agent.Agent({'key': KEY, 'allow': ['127.0.0.1'], 'port': self.port})
        self.agent.power = lambda mode: self.powers.append(mode)
        agent.Handler.agent = self.agent

    def on(self):
        if not self.server:
            self.server = ThreadingHTTPServer(('127.0.0.1', self.port), agent.Handler)
            self.server.daemon_threads = True
            threading.Thread(target=self.server.serve_forever, args=(0.05,), daemon=True).start()

    def off(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.server = None

    def _wait(self, job):
        while not self.hold.wait(0.05):
            job.check()

    def _chat(self, job, engines):
        spec = job.spec
        self.specs.append(spec)
        engines.need('ollama', job)
        job.note('생각하는 중')
        said = spec['messages'][-1]['content']
        job.text = '받은 말: '
        self._wait(job)
        if spec.get('tools', True) and '그려' in said:
            job.text = ''
            self._make(job, engines, 'image', 'a snowy village', None, [])
            return
        job.text += said[-2000:]

    def _make_sound(self, job, engines, kind, prompt, lyrics, seconds):
        self.specs.append(job.spec)
        engines.need('comfyui', job)
        job.note('음악을 만드는 중' if kind == 'music' else '효과음을 만드는 중')
        self._wait(job)
        lyrics = '' if kind == 'sfx' else '[Verse 1]\n눈이 와요' if lyrics is None else lyrics
        job.add_file('sound.mp3', SOUND)
        job.made = {'kind': kind, 'prompt': prompt, **({'lyrics': lyrics} if lyrics else {})}

    def _make_model(self, job, engines, prompt, detail, pictures, upright=True):
        self.specs.append(job.spec)
        engines.need('comfyui', job)
        job.note('3D 모델을 만드는 중')
        self._wait(job)
        job.made = {'kind': 'model', 'prompt': prompt, 'detail': detail, 'upright': upright, 'faces': 60042, **({'tilt': 11.4} if upright else {}),
                    'sizes': {'glb': 9_000_000, 'blend': 10_400_000, 'stl': 34_200_000}}
        for name, data in (('light.glb', box_glb()), ('model.glb', box_glb()), ('model.blend', b'BLENDER'), ('model.stl', b'solid'), ('source.jpg', pictures[0] if pictures else JPG), ('views.jpg', JPG), ('small.jpg', JPG)):
            job.add_file(name, data)

    def _make(self, job, engines, kind, prompt, shape, pictures):
        if kind != 'image' or job.spec.get('kind') != 'chat':
            self.specs.append(job.spec)
        engines.need('comfyui', job)
        job.note('영상을 만드는 중' if kind == 'video' else '그림을 그리는 중')
        self._wait(job)
        if '실패' in prompt:
            raise agent.Refused('만들다가 오류가 났어요.')
        job.add_file('video.mp4' if kind == 'video' else 'image.png', b'\0' * 2000 if kind == 'video' else PNG)
        job.add_file('preview.jpg', JPG)
        job.add_file('small.jpg', JPG)
        job.made = {'kind': kind, 'prompt': prompt}
