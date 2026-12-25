"""3D 모델(GLB)의 흠을 찾아 고치는 명령 하나. 쓰는 법과 읽는 법은 README.md
python tools/mesh_fix/fix.py <모델.glb> [--src 큰원본.glb] [--faces N] [--kind cloth|solid] [--check] [--no-ai | --ai 주소] [--out 폴더]
원본은 건드리지 않고 새 폴더(output/mesh_fix/<이름>/)에 고친 파일·전후 그림(look.jpg)·report.json을 둠"""
import argparse
import base64
import glob
import http.client
import io
import json
import os
import shutil
import struct
import subprocess
import sys
import time
import urllib.request

for stream in (sys.stdout, sys.stderr):
    stream.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
try:
    import numpy as np
    from PIL import Image
    from scipy.ndimage import binary_dilation, binary_erosion, binary_opening, gaussian_filter, grey_closing, minimum_filter
except ImportError:      # 이 라이브러리들이 있는 가상환경으로 다시 실행
    other = os.path.join(ROOT, 'output', 'art_tool', 'venv', 'Scripts', 'python.exe')
    if not os.path.exists(other) or os.path.normcase(sys.executable) == os.path.normcase(other):
        sys.exit('numpy·scipy·Pillow가 있는 파이썬이 필요함')
    sys.exit(subprocess.run([other, os.path.abspath(__file__), *sys.argv[1:]]).returncode)

VIEWS = ('앞', '뒤', '왼쪽', '오른쪽', '비스듬히', '뒤 비스듬히', '아래', '위')
SHOWN = ('비스듬히', '뒤 비스듬히', '뒤', '아래')
AI, AI_PORT = 'gemma4:12b', 11535
AI_SECONDS = 100        # 그림을 모두 보는 데 이보다 오래 걸리면 (그래픽 메모리가 모자라 프로세서로 돌 때) 그만 봄
BOX = None              # 있으면 블렌더를 가둘 상자 (pc_agent/box.py). 다른 PC에서 보낸 파일을 열 때
BOX_MEMORY = 12 << 30
ASK = '''You inspect 3D assets. The picture shows one model on a plain background. List only real defects of the model itself: dark stains or blotches that do not belong, holes or torn surface, thin black cracks, jagged broken edges, floating bits, crumpled surface. Ignore normal shading, shadows, folds, decoration and the background.
Answer as JSON: {"defects":[{"what":"...","where":"..."}]}'''


def blender():
    found = [os.environ.get('BLENDER') or ''] + sorted(glob.glob(r'C:\Program Files\Blender Foundation\Blender *\blender.exe'), reverse=True) + [shutil.which('blender') or '']
    return next((p for p in found if p and os.path.exists(p)), None) or sys.exit('블렌더를 찾지 못함 (BLENDER 환경 변수에 실행 파일 자리를 적으면 됨)')


def boxed(out, name):
    """상자 안에서: out 폴더 말고는 개인 파일과 인터넷에 닿지 못함. 가두지 못하면 OSError로 멈춤"""
    shutil.copy(f'{HERE}/mesh_blender.py', out)
    folder = os.path.normpath(out)
    it = BOX.Box([blender(), '-b', '--factory-startup', '--offline-mode', '--disable-autoexec', '--python-exit-code', '3', '-P', os.path.join(folder, 'mesh_blender.py'),
                  '--', os.path.join(folder, name + '.json')], folder, os.path.join(os.path.dirname(folder), name + '.log'), BOX_MEMORY)
    try:
        while it.poll() is None:
            time.sleep(.2)
        code = it.poll()
    finally:
        it.close()
    for top, folders, names in os.walk(folder):            # 안에서 바로가기를 심었으면 따라가지 않음
        if any(os.path.isjunction(os.path.join(top, n)) or os.path.islink(os.path.join(top, n)) for n in folders) or not all(BOX.own(folder, os.path.join(top, n)) for n in names):
            sys.exit('만든 파일을 믿을 수 없어 멈춤')
    shutil.copyfile(os.path.join(os.path.dirname(folder), name + '.log'), f'{out}/{name}.log')
    return code


def run(out, **job):
    with open(f'{out}/{job["job"]}.json', 'w', encoding='utf-8') as f:
        json.dump(dict(job, out=out), f, ensure_ascii=False)
    if BOX:
        code = boxed(out, job['job'])
    else:
        with open(f'{out}/{job["job"]}.log', 'wb') as log:
            code = subprocess.run([blender(), '-b', '--factory-startup', '--python-exit-code', '3', '-P', f'{HERE}/mesh_blender.py', '--', f'{out}/{job["job"]}.json'],
                                  stdout=log, stderr=subprocess.STDOUT, creationflags=getattr(subprocess, 'BELOW_NORMAL_PRIORITY_CLASS', 0)).returncode
    if code:
        text = open(f'{out}/{job["job"]}.log', encoding='utf-8', errors='replace').read()
        sys.exit(f'블렌더에서 멈춤 ({job["job"]}): ' + text[-1200:])


def header(path):
    with open(path, 'rb') as f:
        if f.read(4) != b'glTF':
            sys.exit('GLB 파일이 아님')
        f.read(8)
        return json.loads(f.read(struct.unpack('<I4s', f.read(8))[0]))


def lab(c):
    c = np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)
    x = c @ np.array([[.4124, .3576, .1805], [.2126, .7152, .0722], [.0193, .1192, .9505]]).T / [.9505, 1, 1.089]
    h = np.where(x > .008856, np.cbrt(x), 7.787 * x + 16 / 116)
    return np.stack([116 * h[..., 1] - 16, 500 * (h[..., 0] - h[..., 1]), 200 * (h[..., 1] - h[..., 2])], -1)


def paint(out, name, maps, side):
    """구운 그림을 마무리해 저장. maps가 있으면 인테리어 앱의 형식(색에 그늘을 곱하고, m의 빨강 = 고른 색을 입힐 자리)"""
    z = {k: v.astype(float) for k, v in np.load(f'{out}/{name}.npz').items()}
    inner, shade, n = z['tag'][..., 0] > .5, z['shade'][..., 0], z['normal'] * 2 - 1
    c, orm, extra = z['color0'], z['orm'].copy(), {}
    if inner.any():                                        # 안감: 원본도 어두운 잡음뿐이라 고른 색 하나로
        c = np.where(inner[..., None], np.median(z['color1'][inner], 0), c)
        n[inner] = [0, 0, 1]
    if maps:
        base = np.median(c[~inner & (shade > .8) & (z['tint'][..., 0] > .5)], 0)
        d = lab(c) - lab(base)
        like = (np.hypot(d[..., 1], d[..., 2]) < 14) & (np.abs(d[..., 0]) < 26)
        bare = gaussian_filter(z['tag'][..., 2], 2)            # 훤히 보이는 정도: 밑단 안쪽처럼 가린 곳의 어두운 점은 단추가 아니라 얼룩
        vivid = np.hypot(*np.moveaxis(lab(c)[..., 1:], -1, 0)) > np.hypot(*lab(base)[1:]) + 6            # 나무 옷걸이처럼 바탕보다 색이 진한 것
        odd = ~like & (d[..., 0] > 4) | binary_opening(~like & (vivid | (bare > .82)), iterations=3)
        keep = odd & ~inner & binary_dilation(z['tint'][..., 0] < .5, iterations=5)        # 단추·옷걸이처럼 제 색을 지킬 곳 (자잘한 것은 바탕보다 밝을 때만: 어두우면 얼룩)
        cloth = ~keep & ~inner
        c = np.where((cloth & ~like)[..., None], base, c)
        c = np.where(cloth[..., None], np.maximum(c, base * .84), np.where((inner & ~keep)[..., None], base * .66, c))
        dim = np.where(inner, .6 + .4 * np.clip(shade / .6, 0, 1), .62 + .38 * np.clip(grey_closing(shade, 21) / .85, 0, 1))
        if inner.any():                                    # 밑단 안쪽의 띠가 안감과 뚜렷이 갈라져 보이지 않게
            dim = np.where(inner, dim, dim * (.84 + .16 * np.clip((bare - .2) / .4, 0, 1)))
        c = np.clip(c * gaussian_filter(dim, 1.5)[..., None], 0, 1)
        orm[..., 0] = ~keep
        n[..., :2] *= [.8, -.8]
        q = c[cloth & (shade > 0)]
        extra['ref'] = [round(float(v), 4) for v in np.where(q <= .04045, q / 12.92, ((q + .055) / 1.055) ** 2.4).mean(0)]
    n /= np.linalg.norm(n, axis=-1, keepdims=True) + 1e-9
    kind, got = ('webp' if maps else 'png'), {}
    for k, a, s in (('c', c, side), ('m', orm, side // 2 if maps else side), ('n', n / 2 + .5, side)):
        got[k] = f'{out}/{name}_{k}.{kind}'
        im = Image.fromarray((np.clip(a, 0, 1) * 255 + .5).astype('u1'))
        im.resize((s, s), Image.BOX).save(got[k], **(dict(quality=86, method=6) if maps else {}))
    return got, extra


def picture(out, name, view, what):
    return np.asarray(Image.open(f'{out}/pic/{name}_{view}_{what}.png'), float) / 255


def spots(color, on):
    """둘레보다 눈에 띄게 어두운 정도 (1: 둘레와 같음)"""
    light, w = color[..., :3].mean(-1) * on, on.astype(float)
    return np.where(on, light / np.maximum(gaussian_filter(light, 11) / np.maximum(gaussian_filter(w, 11), 1e-3), 1e-3), 1)


def score(out, name, ref):
    """뚫린 곳·얼룩·원본과 다른 정도 (모두 낮을수록 좋음, 여덟 방향 평균)"""
    hole, stain, shape, bend = [], [], [], []
    for v in VIEWS:
        c, s = picture(out, name, v, 'color'), picture(out, name, v, 'side')
        whole = s[..., 3] > .5
        on = binary_erosion(c[..., 3] > .5, iterations=3)
        dark = (spots(c, c[..., 3] > .5) < .8) & on
        hole.append(((s[..., 0] > .5) & whole).sum() / max(whole.sum(), 1))
        if ref:
            r, rs = picture(out, ref, v, 'color'), picture(out, ref, v, 'side')
            dark &= minimum_filter(spots(r, r[..., 3] > .5), 7) > .85      # 원본에도 있는 무늬는 얼룩이 아님
            hole[-1] = max(0, hole[-1] - ((rs[..., 0] > .5) & (rs[..., 3] > .5)).sum() / max(whole.sum(), 1))
            shape.append(1 - ((c[..., 3] > .5) & (r[..., 3] > .5)).sum() / ((c[..., 3] > .5) | (r[..., 3] > .5)).sum())
            a, b = (picture(out, k, v, 'normal')[..., :3] * 2 - 1 for k in (name, ref))
            both = on & (r[..., 3] > .5)
            cos = (a * b).sum(-1) / (np.linalg.norm(a, axis=-1) * np.linalg.norm(b, axis=-1) + 1e-9)
            bend.append(np.degrees(np.arccos(np.clip(cos[both], -1, 1))).mean() if both.any() else 0)
        stain.append(dark.sum() / max(on.sum(), 1))
    got = dict(hole=100 * np.mean(hole), stain=100 * np.mean(stain), shape=100 * np.mean(shape or [0]), bend=np.mean(bend or [0]))
    got['bad'] = 4 * got['hole'] + 2 * got['stain'] + got['shape'] + .4 * got['bend']
    return {k: round(float(v), 2) for k, v in got.items()}


class Eye:
    """로컬 AI의 눈. 꺼져 있으면 따로 켜고, 켠 것만 끔. 그래픽 메모리가 모자라거나 없으면 건너뜀.
    주소(url)를 받으면 부른 쪽(pc_agent/agent.py)이 켜 둔 것만 쓰고, 다 보면 모델을 내려 그래픽 메모리를 돌려줌"""

    def __init__(self, url=None):
        self.url, self.mine, self.lent, self.used = url or 'http://127.0.0.1:11434', None, bool(url), False
        if self.lent or self.up():
            return
        exe = shutil.which('ollama') or os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Programs', 'Ollama', 'ollama.exe')
        try:
            free = int(subprocess.run(['nvidia-smi', '--query-gpu=memory.free', '--format=csv,noheader,nounits'], capture_output=True, text=True).stdout.split()[0])
        except (OSError, IndexError, ValueError):
            free = 0
        self.url = f'http://127.0.0.1:{AI_PORT}'
        if os.path.exists(exe) and free > 9500 and not self.up():
            self.mine = subprocess.Popen([exe, 'serve'], env=dict(os.environ, OLLAMA_HOST=f'127.0.0.1:{AI_PORT}', OLLAMA_CONTEXT_LENGTH='8192'),
                                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))

    def up(self):
        try:
            return bool(urllib.request.urlopen(self.url + '/api/version', timeout=1).read())
        except OSError:
            return False

    def ask(self, path, q, timeout):
        return urllib.request.urlopen(urllib.request.Request(self.url + path, json.dumps(q).encode(), {'Content-Type': 'application/json'}), timeout=timeout)

    def look(self, path, timeout=120):
        b = io.BytesIO()
        Image.open(path).convert('RGB').save(b, 'JPEG', quality=92)
        q = dict(model=AI, stream=False, think=False, format='json', options=dict(temperature=0, num_ctx=16384 if self.lent else 8192, num_predict=600),      # 빌린 것은 관리 프로그램과 같은 크기로 (다르면 모델을 다시 올림)
                 messages=[dict(role='user', content=ASK, images=[base64.b64encode(b.getvalue()).decode()])])
        with self.ask('/api/chat', q, timeout) as r:
            found = json.loads(json.load(r)['message']['content'])['defects']
        plain = lambda s: ' '.join(str(s or '').split())[:80]
        return [f"{plain(d.get('what'))} @ {plain(d.get('where'))}" for d in found if isinstance(d, dict)][:6]

    def see(self, out, names):
        """→ {이름: {방향: [흠]}} (답을 읽지 못한 방향은 None), 볼 수 없었으면 {'건너뜀': 까닭}. 앞의 이름부터 봄"""
        for _ in range(20):
            if self.up():
                break
            if not self.mine:
                return {'건너뜀': 'AI가 답하지 않음' if self.lent else '그래픽카드를 다른 일이 쓰는 중이거나 AI가 없음'}
            time.sleep(.5)
        self.used, until, got = True, time.time() + AI_SECONDS, {}
        for n in names:
            one = {}
            for v in SHOWN:
                try:
                    one[v] = self.look(f'{out}/pic/{n}_{v}.jpg', max(5, until - time.time()))
                except (OSError, http.client.HTTPException) as e:      # 꺼졌거나 너무 느림: 다 본 것만
                    return got or {'건너뜀': '너무 오래 걸림' if time.time() >= until - 1 else f'AI가 답하다 멈춤 ({type(e).__name__})'}
                except (ValueError, KeyError, TypeError, AttributeError):
                    one[v] = None
            if any(w is not None for w in one.values()):
                got[n] = one
        return got or {'건너뜀': 'AI의 답을 읽지 못함'}

    def close(self):
        if self.lent and self.used:
            try:
                self.ask('/api/generate', dict(model=AI, keep_alive=0), 10).close()
            except (OSError, http.client.HTTPException):
                pass
        if self.mine:
            subprocess.run(['taskkill', '/PID', str(self.mine.pid), '/T', '/F'], capture_output=True)


def main():
    a = argparse.ArgumentParser(description='3D 모델(GLB)의 흠을 찾아 고침')
    a.add_argument('model')
    a.add_argument('--src', help='줄이기 전의 큰 원본 GLB. 있으면 여기서 다시 줄이고 다시 구움')
    a.add_argument('--faces', type=int, help='다시 줄일 때의 면 수 (없으면 지금의 1.2배와 1.6배). 원본 없이 주면 지금 모델을 그만큼 가볍게 함')
    a.add_argument('--kind', choices=('cloth', 'solid'), help='얇은 겹(옷)인지 속이 찬 것인지 (없으면 스스로 정함)')
    a.add_argument('--check', action='store_true', help='고치지 않고 재기만')
    a.add_argument('--no-ai', action='store_true', help='로컬 AI에게 보이지 않음')
    a.add_argument('--ai', help='켜 둔 로컬 AI(Ollama)의 주소. 있으면 따로 켜지 않고 이것만 씀 (pc_agent/agent.py가 씀)')
    a.add_argument('--box', help='box.py가 있는 폴더. 블렌더를 가둬서 돌리고 그래픽카드 없이 찍음 (pc_agent/agent.py가 씀)')
    a.add_argument('--out')
    a = a.parse_args()
    t0, model = time.time(), os.path.abspath(a.model).replace('\\', '/')
    stem = os.path.splitext(os.path.basename(model))[0]
    info = header(model)
    if info.get('skins') or info.get('animations'):
        sys.exit('뼈대나 움직임이 든 모델은 고치면 움직임이 깨지므로 하지 않음')
    out = os.path.abspath(a.out or os.path.join(ROOT, 'output', 'mesh_fix', stem)).replace('\\', '/')
    if os.path.normcase(out) == os.path.normcase(os.path.dirname(model)):
        sys.exit('모델이 있는 폴더에는 만들지 않음 (--out을 다른 곳으로)')
    os.makedirs(out + '/pic', exist_ok=True)
    for old in glob.glob(glob.escape(out) + '/pic/*') + [f'{out}/{n}' for n in ('look.jpg', 'report.json', 'facts.json')]:
        if os.path.isfile(old):
            os.remove(old)
    maps = {k: model[:-4] + f'_{k}.webp' for k in 'cmn' if os.path.exists(model[:-4] + f'_{k}.webp')}
    maps = dict(maps, down=True) if 'c' in maps else None
    webp = any('webp' in (i.get('mimeType') or '') for i in info.get('images', []))
    if a.box:                                              # 상자 안에서는 out만 보이므로 그 안에 베껴 둠
        global BOX
        sys.path.insert(0, os.path.abspath(a.box))
        import box as BOX
        os.makedirs(out + '/in', exist_ok=True)
        given = {k: shutil.copyfile(p, f'{out}/in/{k}.glb') for k, p in (('model', model), ('src', a.src)) if p}
        model, a.src = given['model'], given.get('src')
    eye = None if a.no_ai else Eye(a.ai)
    try:
        run(out, job='mend', model=model, src=a.src and os.path.abspath(a.src), faces=a.faces, kind=a.kind, check=a.check, maps=maps, pictures='WEBP' if webp else 'AUTO')
        facts = json.load(open(out + '/facts.json', encoding='utf-8'))
        made, extra = {k: v for k, v in facts['made'].items() if v['changed']}, {}
        shots = {'지금': dict(glb=model, maps=maps)}
        side = max([512 if maps else 1024] + [Image.open(maps['c']).width] if maps else [1024])
        for name, one in made.items():
            shots[name] = dict(glb=f'{out}/{name}.glb', maps=maps)
            if one['kind'] == 'rebuild':
                got, extra[name] = paint(out, name, maps, side)
                shots[name]['maps'] = dict(got, down=bool(maps))
                if not maps:
                    shots[name]['bind'] = f'{out}/{name}_묶음.glb'
        ref = '원본' if os.path.exists(out + '/원본.glb') and any(v['kind'] == 'rebuild' for v in made.values()) else None
        if ref:
            shots[ref] = dict(glb=f'{out}/원본.glb', show=False)
        run(out, job='shoot', models=shots, pictures='WEBP' if webp else 'JPEG', engine='CYCLES' if BOX else None)
        table = {k: score(out, k, ref) for k in shots if k != ref}
        if ref and table['지금']['shape'] > 12:              # 자세가 어긋났거나 다른 모델: 다시 줄인 것은 믿지 않음
            facts['stranger'] = True
            table = {k: score(out, k, None) for k in shots if k != ref and (k == '지금' or made[k]['kind'] == 'light')}
        # 면이 적은 것부터 보고, 뚜렷이(3할 넘게) 나을 때만 면이 더 많은 것으로
        best = min((k for k in table if k == '지금' or made[k]['kind'] == 'light'), key=lambda k: table[k]['bad'])
        for k in sorted((k for k in table if k != '지금' and made[k]['kind'] == 'rebuild'), key=lambda k: made[k]['faces']):
            if table[k]['bad'] < .7 * table[best]['bad'] or (not a.src and best == '지금' and table[k]['bad'] < 3 and made[k]['faces'] < facts['faces']):
                best = k                                   # 원본 없이 가볍게 하는 것이면 모습이 거의 같으면 됨
        said = eye.see(out, dict.fromkeys([best, '지금'])) if eye else None
    finally:
        if eye:
            eye.close()
    files = []
    if best != '지금':
        source = shots[best].get('bind') or f'{out}/{best}.glb'
        shutil.copyfile(source, f'{out}/{stem}.glb')
        files = [f'{stem}.glb']
        if maps and made[best]['kind'] == 'rebuild':
            for k in 'cmn':
                shutil.copyfile(shots[best]['maps'][k], f'{out}/{stem}_{k}.webp')
                files.append(f'{stem}_{k}.webp')
    rows = ['지금'] + ([best] if best != '지금' else [])
    sheet = Image.new('RGB', (1200, 300 * len(rows)), 'white')
    for y, k in enumerate(rows):
        for x, v in enumerate(SHOWN):
            sheet.paste(Image.open(f'{out}/pic/{k}_{v}.jpg').resize((298, 298), Image.LANCZOS), (x * 300, y * 300))
    sheet.save(out + '/look.jpg', quality=88)
    report = dict(best=best, files=files, facts=facts, table=table, ai=said, **extra.get(best, {}))
    with open(out + '/report.json', 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    print(f"{stem}: {facts['faces']}면, 열린 모서리 {facts['open']}, 겹친 모서리 {facts['crowded']}" + (f", 종류 {facts['kind']}" if 'kind' in facts else '')
          + (f", 원본과 어긋남 {facts['apart'] * 100:.1f}%" if 'apart' in facts else ''))
    if facts.get('stranger'):
        print('  주의: 준 원본이 다른 모델이거나 자세를 맞추지 못해 쓰지 않음')
    print('  살짝 고친 것:', {k: v for k, v in facts['made'].get('살짝', {}).get('did', {}).items()})
    for k, v in table.items():
        print(f"  {k}: {made[k]['faces'] if k in made else facts['faces']}면 뚫림 {v['hole']} 얼룩 {v['stain']} 윤곽 {v['shape']} 방향 {v['bend']} → 나쁨 {v['bad']}" + (' ★' if k == best and k != '지금' else ''))
    print('  결론:', '지금 것이 가장 나음 (바꾸지 않아도 됨)' if best == '지금' else f'{best} → {out}/{files[0]}' + (f" (+그림 {len(files) - 1}개, ref {report.get('ref')})" if len(files) > 1 else ''))
    if said and '건너뜀' in said:
        print(f"  로컬 AI는 건너뜀 ({said['건너뜀']})")
    elif said:
        print('  AI가 본 흠 (틀릴 수 있음):', ' → '.join(f"{'고친 것' if k != '지금' else k} {sum(len(w or []) for w in said[k].values())}곳" for k in rows if k in said))
        for v, w in said.get(best, {}).items():
            if w or w is None:
                print(f'    {v}:', ' / '.join(w) if w else '답을 읽지 못함')
    print(f'  그림 {out}/look.jpg, {time.time() - t0:.0f}초')


if __name__ == '__main__':
    main()
