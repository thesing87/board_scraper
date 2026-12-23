"""작은 물건용 3D: 512 단계까지만 (게임에서는 몇천 면·512 그림이라 차이가 안 보임). 줄에는 늘 두 개만 두어 다른 작업이 끼어들 수 있게 함.
quick.py <폴더=그림·모델 자리> 이름..."""
import json, os, shutil, sys, time
W = os.path.abspath(sys.argv[1]).replace('\\', '/'); sys.path.insert(0, W)
import ai
TAG = os.path.basename(W).replace('art_', '')
def flow(name, full):
    f = {n: v for n, v in json.load(open(ai.FLOWS + 'model.json', encoding='utf-8')).items() if n not in ('model', 'views')}
    for n in f.values():
        i = n['inputs']
        if n['class_type'] == 'LoadImage': i['image'] = ai.upload(f'{W}/pic/{name}.png', f'{TAG}_{name}.png')
        if n['class_type'] == 'RemeshMesh': i['resolution'] = 512
        if 'target_resolution' in i: i['target_resolution'] = 1024
        if 'filename_prefix' in i: i['filename_prefix'] = f'{TAG}/{name}'
    if not full:                                             # 키우는 단계(94 → 23)를 건너뜀
        f['92']['inputs']['samples'] = ['18', 0]
        f['98']['inputs'].update(positive=['91', 0], negative=['91', 1], shape_latent=['18', 0])
        f['light186']['inputs']['target_face_count'] = 50000
    return f
names = [n for n in sys.argv[2:] if not n.startswith('--') and not os.path.exists(f'{W}/glb/{n}.glb')]; full = '--full' in sys.argv
jobs, t = {}, time.time(); print(len(names), '개', flush=True)
while names or jobs:
    while names and len(jobs) < 2:
        n = names.pop(0)
        if not os.path.exists(f'{W}/pic/{n}.png'): names.append(n); time.sleep(3); break
        jobs[ai.call('/prompt', {'prompt': flow(n, full)})['prompt_id']] = n
    time.sleep(1)
    for pid, n in list(jobs.items()):
        h = ai.call('/history/' + pid).get(pid)
        if not h: continue
        m = {a: b.get('timestamp', 0) for a, b in h['status']['messages']}; jobs.pop(pid)
        if h['status']['status_str'] == 'error': print('실패', n, [b.get('exception_message') for a, b in h['status']['messages'] if a == 'execution_error'], flush=True); continue
        for o in h['outputs'].values():
            for v in o.values():
                for g in v if isinstance(v, list) else []:
                    if isinstance(g, dict) and g.get('filename', '').endswith('.glb') and g.get('type') == 'output': shutil.move(os.path.join(ai.OUT, g.get('subfolder') or '', g['filename']), f'{W}/glb/{n}.glb')
        print(round(time.time() - t), '초', n, '만드는 데', round((m.get('execution_success', 0) - m.get('execution_start', 0)) / 1000), flush=True)
