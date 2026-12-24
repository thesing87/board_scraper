"""paint9.py가 중간에 끊겼을 때, 이미 맡긴 내 주문(game9/)의 결과를 거둠: harvest9.py"""
import os, shutil, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE + '/../art_submarine'); import ai
def mine(f): return next((v['inputs']['filename_prefix'] for v in f.values() if v.get('class_type') == 'SaveImage' and str(v['inputs'].get('filename_prefix', '')).startswith('game9/') and v['inputs']['filename_prefix'].endswith('_c')), None)
t = time.time()
while time.time() - t < 100:
    q = ai.call('/queue'); left = [m for x in q['queue_running'] + q['queue_pending'] if (m := mine(x[2]))]
    for pid, h in ai.call('/history').items():
        k = mine(h['prompt'][2])
        if not k or not h['status'].get('completed'): continue
        name = k[6:-2]
        for node, tail in (('color', ''), ('views', '_v')):
            for i, x in enumerate(h['outputs'].get(node, {}).get('images', [])):
                a, b = os.path.join(ai.OUT, x['subfolder'], x['filename']), f'{HERE}/paint9/{name}{tail}{i if tail else ""}.png'
                if os.path.exists(a) and not os.path.exists(b): shutil.move(a, b); tail or print('거둠', name, flush=True)
    if not left: break
    time.sleep(2)
print('남은 내 주문', left, round(time.time() - t), '초', flush=True)
