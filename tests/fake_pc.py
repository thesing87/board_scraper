"""시험용 가짜 PC: pc_agent/agent.py의 진짜 요청 처리(주소·서명·작업 번호 확인)에 가짜 AI를 붙임.
AI를 켜거나 이 PC의 전원을 건드리지 않음 (전원 명령은 powers에 적기만 함)"""
import base64
import os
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
        agent.chat, agent.make, agent.make_sound = self._chat, self._make, self._make_sound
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
