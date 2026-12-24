"""다듬은 형태의 그림이 나오는 대로 겉면에 붙이고 묶음: follow9.py <게임/이름>..."""
import os, subprocess, sys, time
PY = [sys.executable, '-X', 'utf8']; left = sys.argv[1:]; t = time.time()
while left and time.time() - t < 3000:
    now = [f for f in left if os.path.exists(f"paint9/r_{f.split('/')[1]}_1_v5.png")]
    if not now: time.sleep(3); continue
    f = now[0]; left.remove(f); k = f.split('/')[1]
    for c in (['bake6.py', 'r_' + k, '--dir', 'paint9', '--form', 'form9', '--skin', 'skin9'], ['pack6.py', f]): r = subprocess.run(PY + c, capture_output=True, text=True, encoding='utf-8'); print((r.stdout.strip() or r.stderr[-300:])[:200], flush=True)
print('끝, 남은 것', left)
