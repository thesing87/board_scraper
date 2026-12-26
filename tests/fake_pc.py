"""시험용 가짜 PC: pc_agent/agent.py의 진짜 요청 처리(주소·서명·작업 번호 확인)에 가짜 AI를 붙임.
AI를 켜거나 이 PC의 전원을 건드리지 않음 (전원 명령은 powers에, 외출 모드가 바꾸는 절전 시간은 SLEEP에 적기만 함)"""
import base64
import contextlib
import json
import os
import secrets
import shutil
import struct
import sys
import tempfile
import threading
import time
import zlib
from http.server import ThreadingHTTPServer

from common import ROOT

if os.name != 'nt':   # PC 관리 프로그램은 Windows의 기능(kernel32 등)을 바로 부름
    print('건너뜀: Windows가 아님')
    sys.exit(0)
sys.path.insert(0, os.path.join(ROOT, 'pc_agent'))
import agent  # noqa: E402

KEY = 'k' * 43
# Windows의 절전 시간: 불러오는 순간부터 가짜로 바꿔, 어느 시험도 이 PC의 진짜 값을 바꾸지 못하게 함
SLEEP = {'scheme': '381b4222-f694-41f0-9685-ff5bb260df2e', 'seconds': 3600, 'writes': [], 'broken': False}
RealEngines = agent.Engines


def write_sleep(scheme, seconds):
    if SLEEP['broken']:
        raise OSError('fake')
    assert scheme == SLEEP['scheme'] and type(seconds) is int
    SLEEP['seconds'] = seconds
    SLEEP['writes'].append(seconds)


agent.read_sleep, agent.write_sleep = (lambda: (SLEEP['scheme'], SLEEP['seconds'])), write_sleep
agent.AWAY_FILE = os.path.join(tempfile.mkdtemp(), 'away.json')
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


def dot_png(wide, tall, color):
    """투명한 바탕에 color(열, 줄)가 준 색(없으면 None)을 찍은 진짜 PNG"""
    rows = b''.join(b'\0' + b''.join(bytes((*c, 255)) if (c := color(x, y)) else bytes(4) for x in range(wide)) for y in range(tall))
    part = lambda name, data: struct.pack('>I', len(data)) + name + data + struct.pack('>I', zlib.crc32(name + data))
    return b'\x89PNG\r\n\x1a\n' + part(b'IHDR', struct.pack('>IIBBBBB', wide, tall, 8, 6, 0, 0, 0)) + part(b'IDAT', zlib.compress(rows)) + part(b'IEND', b'')


def boxed_work(script=None, base=None, files=(), cancel_after=None, **spec):
    """진짜 make_blender로 일 하나를 끝까지 → (job, 까닭 또는 ''). base: 이어 고칠 .blend, files: [(경로, 이름)]"""
    job = agent.Job({'id': secrets.token_hex(16)})
    os.makedirs(agent.inbox(job.id))
    for i, path in enumerate([base, *(p for p, _ in files)]):
        if path:
            shutil.copy(path, agent.inbox(job.id, i))
    if cancel_after:
        threading.Timer(cancel_after, lambda: setattr(job, 'cancelled', True)).start()
    try:
        agent.make_blender(job, FakeEngines(), {'label': '의자', 'script': script, 'base': bool(base), 'files': [{'ext': os.path.splitext(p)[1], 'name': n} for p, n in files], **spec})
        why = ''
    except agent.Refused as e:
        why = str(e)
    except agent.Stop:
        why = '취소'
    assert not os.path.exists(os.path.join(job.dir, 'box')) and not os.path.exists(agent.inbox(job.id)), '상자를 치우지 않음'
    return job, why


class FakeEngines:
    def __init__(self):
        self.state, self.on, self.starting, self.stopping, self.last_used = 'off', False, False, False, time.time()

    def touch(self):
        pass

    def in_use(self):
        return False

    def status(self):
        up = self.state == 'on'
        return {'state': self.state, 'engines': dict.fromkeys(('ollama', 'comfyui', 'webui'), up), 'off_in': self.idle_minutes * 60 - 100 if up else None}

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
        self.user_active, self.walk_error, self.held = False, '', False
        agent.WORK = os.path.join(tempfile.mkdtemp(), 'work')
        agent.Engines = FakeEngines
        agent.chat, agent.make, agent.make_sound, agent.make_model = self._chat, self._make, self._make_sound, self._make_model
        agent.make_dots, agent.make_walk = self._make_dots, self._make_walk
        agent.plan_parts, agent.make_split = self._plan_parts, self._make_split
        self.blender, self.came = True, []              # blender: Blender가 깔린 PC인지, came: 블렌더 일을 맡기기 전에 받은 파일들
        agent.make_blender, agent.find_blender = self._make_blender, lambda: 'blender.exe' if self.blender else None
        self.pitch, self.gpu_free = None, True          # pitch(item): 노래 음정 정밀 분석 대신 부를 것. None이면 준비가 안 된 PC
        agent.pitch_command = lambda repo: ['fake'] if self.pitch else None
        agent.pitch_free, agent.make_pitch = lambda engines: self.gpu_free, self._make_pitch
        agent.gpu_memory = lambda: {'used': 1400, 'total': 16303}
        agent.someone_active = lambda: self.user_active
        agent.keep_awake = lambda on: setattr(self, 'held', on)
        self.boot()

    def boot(self):
        """새로 켠 PC: 하던 일은 모두 잊음"""
        self.agent = agent.Agent({'key': KEY, 'allow': ['127.0.0.1'], 'port': self.port})
        self.agent.power = lambda mode: self.powers.append(mode)
        agent.Handler.agent = self.agent

    @contextlib.contextmanager
    def old(self):
        """외출 모드를 모르는 버전 9의 관리 프로그램인 동안"""
        status, route = agent.Agent.status, agent.Handler.route
        agent.Agent.status = lambda a: {**{k: v for k, v in status(a).items() if k not in ('away', 'blender')}, 'version': 9}
        agent.Handler.route = lambda h, a, method, parts, data: h.reply(404, {'error': 'not found'}) if parts == ['away'] else route(h, a, method, parts, data)
        try:
            yield
        finally:
            agent.Agent.status, agent.Handler.route = status, route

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

    def _make_pitch(self, job, engines, repo, item):
        self.specs.append(job.spec)
        job.note('노래 음정을 분석하는 중')
        self._wait(job)
        self.pitch(item)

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

    def _make_model(self, job, engines, prompt, detail, pictures, upright=True, repaint=False):
        self.specs.append(job.spec)
        engines.need('comfyui', job)
        job.note('3D 모델을 만드는 중')
        self._wait(job)
        job.made = {'kind': 'model', 'prompt': prompt, 'detail': detail, 'upright': upright, 'faces': 60042, **({'repaint': True} if repaint else {}), **({'tilt': 11.4} if upright else {}),
                    'sizes': {'glb': 9_000_000, 'blend': 10_400_000, 'stl': 34_200_000}}
        for name, data in (('light.glb', box_glb()), ('model.glb', box_glb()), ('model.blend', b'BLENDER'), ('model.stl', b'solid'), ('source.jpg', pictures[0] if pictures else JPG), ('views.jpg', JPG), ('small.jpg', JPG)):
            job.add_file(name, data)

    def _plan_parts(self, job, engines, prompt, pictures, detail, upright, known, body, said, repaint=False):
        """배낭과 등불을 찾음. 고칠 말에 '빼'가 있으면 첫 부품을 빼고, 아니면 첫 부품의 이름에 적음. 배경만 있는 그림이면 못 찾음"""
        self.specs.append(job.spec)
        engines.need('comfyui', job)
        job.note('나눌 부품을 찾는 중')
        self._wait(job)
        found = [{'name': '배낭', 'thing': 'backpack', 'look': 'brown leather', 'place': 'back', 'hold': 'none', 'box': [100, 300, 400, 700]},
                 {'name': '등불', 'thing': 'lantern', 'look': 'small brass', 'place': 'waist_left', 'hold': 'none', 'box': [500, 600, 650, 700]}]
        if body:
            found = known[1:] if '빼' in said else [{**known[0], 'name': '큰 배낭', 'look': said}, *known[1:]] if known else found[:1]
        elif '돌멩이' in prompt:
            found = []
        for name, data in (('source.jpg', JPG), ('cut.png', PNG), *((f'part{i}.jpg', JPG + bytes([i])) for i in range(1, len(found) + 1)), *([('small.jpg', JPG)] if found else [])):
            job.add_file(name, data)
        job.made = {'kind': 'parts', 'prompt': prompt, 'detail': detail or 'fine', 'upright': upright, 'body': [20, 200, 980, 800], 'parts': found, **({'repaint': True} if repaint else {})}

    def _make_split(self, job, engines, prompt, detail, pictures, upright, body, chosen, kept, repaint=False):
        self.specs.append(job.spec)
        engines.need('comfyui', job)
        job.note(f"3D로 만드는 중: 몸 ({len(chosen) + 1}개 중 1번째)")
        self._wait(job)
        for name, data in (('light.glb', box_glb()), ('model.glb', box_glb()), ('model.blend', b'BLENDER'), ('model.stl', b'solid'), ('parts.zip', b'PK'), ('source.jpg', JPG),
                           *((f'part{i}.jpg', JPG) for i in range(len(chosen) + 1)), ('views.jpg', JPG), ('small.jpg', JPG)):
            job.add_file(name, data)
        job.made = {'kind': 'model', 'prompt': prompt, 'detail': detail, 'upright': upright, 'faces': 60042, 'bones': 52, 'pieces': [p['name'] for p in chosen], **({'repaint': True} if repaint else {}),
                    'sizes': {'glb': 9_000_000, 'blend': 10_400_000, 'stl': 34_200_000, 'zip': 9_300_000}}

    def _make_blender(self, job, engines, spec):
        """코드에 '틀림'이 있으면 오류. 물체는 코드에 적힌 줄 수만큼"""
        self.specs.append(spec)
        self.came = []
        for i in range(0 if spec.get('base') else 1, len(spec.get('files', ())) + 1):
            with open(agent.inbox(job.id, i), 'rb') as f:
                self.came.append(f.read())
        job.note('블렌더로 만드는 중')
        self._wait(job)
        if spec.get('view'):
            for name, data in (('image.png', PNG), ('preview.jpg', JPG), ('small.jpg', JPG)):
                job.add_file(name, data)
            job.made = {'kind': 'image', 'prompt': spec['label']}
            return
        if spec.get('fix'):
            if self.came[0] == b'glTF bones':
                raise agent.Refused('이 모델은 고치지 못했어요. (뼈대)')
            job.text = '지금 5.76 → 1.07'
            for name, data in (('model.blend', b'BLENDER'), ('model.glb', box_glb()), ('light.glb', box_glb()), ('model.stl', b'solid'), ('hero.jpg', JPG), ('small.jpg', JPG), ('out1-before-after.jpg', JPG)):
                job.add_file(name, data)
            job.made = {'kind': 'blender', 'prompt': spec['label'], 'seconds': 70, 'faces': 4190, 'count': 1, 'size': [1, .4, .3], 'sizes': {'blend': 9, 'glb': 9, 'stl': 9}, 'objects': [],
                        'fix': {'changed': not spec['fix']['check'], 'check': spec['fix']['check'], 'before': 5.76, 'after': 1.07, 'faces': 3502, 'source': 'used' if len(self.came) > 1 else 'none', 'eye': len(self.came) > 1}}
            return
        if '틀림' in spec['script']:
            job.text = "앞\n\n  line 2: 틀림\nNameError: name '틀림' is not defined"
            raise agent.Refused('코드에 오류가 있어 만들지 못했어요. (NameError)')
        job.text = '다리 4 개'
        for name, data in (('model.blend', b'BLENDER' + spec['script'].encode()), ('model.glb', box_glb()), ('light.glb', box_glb()), ('model.stl', b'solid'), ('hero.jpg', JPG), ('small.jpg', JPG), ('out1-turn.gif', b'GIF89a')):
            job.add_file(name, data)
        job.made = {'kind': 'blender', 'prompt': spec['label'], 'seconds': 22, 'faces': 1234, 'count': 2, 'size': [.44, .42, .9], 'sizes': {'blend': 90_000, 'glb': 11_000, 'stl': 4_300},
                    'objects': [{'name': 'seat', 'size': [.44, .42, .04], 'at': [0, 0, .44], 'count': 1}, {'name': 'leg', 'size': [.04, .04, .42], 'at': [.2, -.19, .21], 'count': 4}]}

    def _make_dots(self, job, engines, prompt, what, pictures):
        """그림마다 색이 다른 동그라미"""
        self.specs.append(job.spec)
        engines.need('comfyui', job)
        job.note('그림을 그리는 중 (4장 중 1번째)')
        self._wait(job)
        for i, color in enumerate(((179, 24, 44), (42, 85, 176), (47, 116, 64), (242, 197, 61)), 1):
            for n in (32, 48, 64):
                job.add_file(f'dot{i}_{n}.png', dot_png(n, n, lambda x, y: color if (x - n / 2) ** 2 + (y - n / 2) ** 2 < (n * .45) ** 2 else None))
            job.add_file(f'raw{i}.jpg', JPG + bytes([i]))
        job.add_file('small.jpg', JPG)
        job.made = {'kind': 'dots', 'prompt': prompt, 'what': what, 'count': 4, 'colors': [{32: 10 + i, 48: 20 + i, 64: 30 + i} for i in range(4)]}

    def _make_walk(self, job, engines, pictures, rest, again=None):
        """장마다 한 칸씩 옆으로 가는 막대. 방향마다 색이 다르고, 다시 만든 방향은 붉음"""
        self.specs.append(job.spec)
        engines.need('comfyui', job)
        job.note('걷는 모습을 만드는 중')
        self._wait(job)
        if self.walk_error:
            raise agent.Refused(self.walk_error)
        views = ['front', 'front-right', 'right', 'back-right', 'back', 'back-left', 'left', 'front-left'] if rest else ['right', 'left']
        fresh = []
        if again:
            views, fresh = again['views'], [again['view'], {'right': 'left', 'front-right': 'front-left', 'back-right': 'back-left'}.get(again['view'])]
        for i, view in enumerate(views):
            job.add_file(f'walk-{view}.png', dot_png(512, 64, lambda x, y: ((230, 40, 40) if view in fresh else (30 * i, 90, 200)) if x // 64 * 6 + 4 <= x % 64 < x // 64 * 6 + 16 and 8 < y < 60 else None))
            job.add_file(f'walk-{view}.gif', b'GIF89a')
        job.add_file('sheet.png', dot_png(64, 8 * len(views), lambda x, y: (1, 2, 3)))
        job.add_file('small.jpg', JPG)
        job.made = {'kind': 'walk', 'prompt': '', 'views': views, 'ms': 120}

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
