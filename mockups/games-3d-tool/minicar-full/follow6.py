"""형태(form/)와 그림(paint/)이 준비되는 대로 붙이고(bake6) 묶음(pack6): follow6.py <seed> <폴더/r_이름>... 두 개씩 함께"""
import os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); seed, *names = sys.argv[1:]; left = list(names); start = time.time()
def go(x):
    folder, k = x.split('/'); a = subprocess.run([sys.executable, '-X', 'utf8', 'bake6.py', k, '--seed', seed], cwd=HERE, capture_output=True, text=True, encoding='utf-8'); b = subprocess.run([sys.executable, '-X', 'utf8', 'pack6.py', ('minicar/' if 'mini' in folder else 'submarine/') + k[2:]], cwd=HERE, capture_output=True, text=True, encoding='utf-8')
    print(a.stdout.strip() or a.stderr[-300:], '|', b.stdout.strip() or b.stderr[-300:], flush=True)
with ThreadPoolExecutor(2) as pool:
    while left and time.time() - start < 6000:
        for x in [x for x in left if os.path.exists(f'{HERE}/paint/{x.split("/")[1]}_{seed}_v5.png') and (g := f'{HERE}/form/{x.split("/")[1]}.glb') and os.path.exists(g) and time.time() - os.path.getmtime(g) > 3]: left.remove(x); pool.submit(go, x)
        time.sleep(3)
print('끝, 남은 것', left)
