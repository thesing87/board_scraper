"""이 PC의 ComfyUI에 그림·3D를 맡기는 작은 도구 (127.0.0.1:8188). 만든 것은 이 폴더의 pic/·glb/로 옮김. 이미 있는 것은 건너뜀.
사용법: ai.py pics <주문서.py> · ai.py models <그림 이름>... [--fine]"""
import json, os, shutil, sys, time, urllib.request, importlib.util, zlib
HERE = os.path.dirname(os.path.abspath(__file__)); C = 'http://127.0.0.1:8188'
FLOWS = os.path.expanduser('~/LocalAI/workflows/'); OUT = os.path.expandvars(r'%LOCALAPPDATA%\Comfy-Desktop\ComfyUI-Shared\output')


def call(path, body=None, headers=None, raw=False):
    r = urllib.request.Request(C + path, body if isinstance(body, bytes) else None if body is None else json.dumps(body).encode(), headers or {'Content-Type': 'application/json'})
    with urllib.request.urlopen(r, timeout=60) as x: d = x.read()
    return d if raw else json.loads(d or b'{}')


def upload(path, name):
    e = 'edge7Q'; d = open(path, 'rb').read()
    b = f'--{e}\r\nContent-Disposition: form-data; name="image"; filename="{name}"\r\nContent-Type: image/png\r\n\r\n'.encode() + d + f'\r\n--{e}\r\nContent-Disposition: form-data; name="overwrite"\r\n\r\ntrue\r\n--{e}--\r\n'.encode()
    return call('/upload/image', b, {'Content-Type': 'multipart/form-data; boundary=' + e})['name']


def wait(jobs, sub, ext):
    t = time.time()
    while jobs:
        time.sleep(1)
        for pid, name in list(jobs.items()):
            h = call('/history/' + pid).get(pid)
            if not h: continue
            st = h['status']
            if st['status_str'] == 'error':
                print('실패', name, [m[1].get('exception_message') for m in st['messages'] if m[0] == 'execution_error'], flush=True); jobs.pop(pid); continue
            if not st.get('completed'): continue
            for o in h['outputs'].values():
                for v in o.values():
                    for f in v if isinstance(v, list) else []:
                        if isinstance(f, dict) and f.get('filename', '').endswith(ext) and f.get('type') == 'output':
                            shutil.move(os.path.join(OUT, f.get('subfolder') or '', f['filename']), os.path.join(HERE, sub, name + ext))
            print(round(time.time() - t), '초', name, flush=True); jobs.pop(pid)


def pics(orders):
    jobs = {}
    for name, (text, w, h) in orders.items():
        if os.path.exists(f'{HERE}/pic/{name}.png'): continue
        f = json.load(open(FLOWS + 'klein_t2i.json', encoding='utf-8'))
        f['4']['inputs']['text'] = text; f['6']['inputs'].update(width=w, height=h); f['7']['inputs']['seed'] = zlib.crc32(name.encode()); f['9']['inputs']['filename_prefix'] = 'submarine/' + name
        jobs[call('/prompt', {'prompt': f})['prompt_id']] = name
    print(len(jobs), '장 맡김', flush=True); wait(jobs, 'pic', '.png')


def models(names, res):
    jobs = {}
    for name in names:
        if os.path.exists(f'{HERE}/glb/{name}.glb'): continue
        f = {n: v for n, v in json.load(open(FLOWS + 'model.json', encoding='utf-8')).items() if n not in ('model', 'views')}   # 10만 면짜리 가벼운 길 (70만 면은 펼치고 굽는 데 1분 넘게 걸림)
        for n in f.values():
            if n['class_type'] == 'LoadImage': n['inputs']['image'] = upload(f'{HERE}/pic/{name}.png', f'submarine_{name}.png')
            if n['class_type'] == 'RemeshMesh': n['inputs']['resolution'] = 512
            if 'target_resolution' in n['inputs']: n['inputs']['target_resolution'] = res
            if 'filename_prefix' in n['inputs']: n['inputs']['filename_prefix'] = 'submarine/' + name
        jobs[call('/prompt', {'prompt': f})['prompt_id']] = name
    print(len(jobs), '개 맡김', flush=True); wait(jobs, 'glb', '.glb')


if __name__ == '__main__':
    if sys.argv[1] == 'pics':
        s = importlib.util.spec_from_file_location('o', sys.argv[2]); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); pics(m.ORDERS)
    else: models([a for a in sys.argv[2:] if a != '--fine'], 1536 if '--fine' in sys.argv else 1024)
