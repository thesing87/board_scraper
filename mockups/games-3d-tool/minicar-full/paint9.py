"""(paint6.py와 같음. 다듬어 펼친 형태 form9를 쓰고 paint9에 둠) 이미 있는 3D 형태에 2D 그림을 입힘: 형태의 여섯 방향(둘레 넷, 위, 아래)을 원래 그림을 보고 새로 그려(UltraTex) 겉면에 펴 붙임.
paint6.py <art_submarine|art_minicar>/<이름> ... [--seed 1] → paint/<이름>_<seed>.png(펼친 색, 2048), paint/<이름>_<seed>_v0~5.png(그린 그림). ComfyUI가 켜져 있어야 함"""
import importlib.util, json, os, shutil, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); UP = os.path.dirname(HERE); sys.path.insert(0, UP + '/art_submarine'); import ai
IN = os.path.expandvars(r'%LOCALAPPDATA%\Comfy-Desktop\ComfyUI-Shared\input\3d'); os.makedirs(IN, exist_ok=True); os.makedirs(HERE + '/paint9', exist_ok=True)
seed = int(sys.argv[sys.argv.index('--seed') + 1]) if '--seed' in sys.argv else 1; names = [a for a in sys.argv[1:] if '/' in a]; jobs = {}; mine = []
names = [n for n in names if not os.path.exists(f'{HERE}/paint9/{n.split("/")[1]}_{seed}_v5.png')]
for full in names:
    folder, k = full.split('/'); f = json.load(open(ai.FLOWS + 'repaint.json', encoding='utf-8')); f = {n: v for n, v in f.items() if not n.startswith('metal')}
    glb = f'game9-{k}-{seed}.glb'; shutil.copyfile(f'{HERE}/form9/{k}.glb', f'{IN}/{glb}'); mine.append(f'{IN}/{glb}')
    f['file']['inputs']['model_file'] = '3d/' + glb; f['picture']['inputs']['image'] = ai.upload(f'{UP}/{folder}/pic/{k}.png', f'game_{k}.png')
    f['color_draw']['inputs']['seed'] = seed; f['color_bake']['inputs']['resolution'] = 2048; f['color']['inputs']['filename_prefix'] = f'game9/{k}_{seed}_c'
    f['views'] = {'class_type': 'SaveImage', 'inputs': {'images': ['color_views', 0], 'filename_prefix': f'game9/{k}_{seed}_v'}}
    jobs[ai.call('/prompt', {'prompt': f})['prompt_id']] = f'{k}_{seed}'
print(len(jobs), '개 맡김', flush=True); t = time.time()
while jobs:
    time.sleep(1)
    for pid, name in list(jobs.items()):
        h = ai.call('/history/' + pid).get(pid)
        if not h: continue
        st = h['status']
        if st['status_str'] == 'error': print('실패', name, [m[1].get('exception_message') for m in st['messages'] if m[0] == 'execution_error'], flush=True); jobs.pop(pid); continue
        if not st.get('completed'): continue
        for node, tail in (('color', ''), ('views', '_v')):
            for i, x in enumerate(h['outputs'][node]['images']): shutil.move(os.path.join(ai.OUT, x['subfolder'], x['filename']), f'{HERE}/paint9/{name}{tail}{i if tail else ""}.png')
        print(round(time.time() - t), '초', name, flush=True); jobs.pop(pid)
for p in mine: os.path.exists(p) and os.remove(p)
