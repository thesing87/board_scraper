"""멈춘 데부터 이어 하기: 안 만든 것 만들기 → redo.txt에 적힌 것 다시 만들기 → 아직인 것 다듬기. 끊겨도 다시 돌리면 남은 것만 함
python -X utf8 -u go.py [--list 하지 않고 남은 일만 보여 줌]
다시 만들 것은 output/art_hole_ai/redo.txt에 한 줄에 하나: 'pic 이름'(새 밑그림으로 그림부터, 밑그림은 먼저 draft.py로) 또는 'glb 이름'(같은 그림으로 3D만). 다 되면 그 줄을 지움"""
import json, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); import make, order
REDO = make.W + '/redo.txt'


def redo(): return [l.split() for l in open(REDO, encoding='utf-8').read().splitlines() if l.strip()] if os.path.exists(REDO) else []


def rough():
    done = json.load(open(make.W + '/mend.json', encoding='utf-8')); return [n for n in order.MORE if done.get(n, {}).get('from') != make.book.get(n, {}).get('glb') or 'glb' not in make.book.get(n, {})]


new = [n for n in order.MORE if 'glb' not in make.book.get(n, {})]; print('안 만든 것', len(new), *new); print('다시 만들 것', len(redo()), *[' '.join(r) for r in redo()], sep=' | '); print('다듬을 것', len(rough()), *rough(), flush=True)
if '--list' in sys.argv: sys.exit()
if new and not make.run(new, 'fast'): sys.exit('못 만든 것이 있어 멈춤: 하루 제한이면 내일 다시')
while q := redo():
    kind = q[0][0]; two = [n for k, n in q if k == kind][:2]
    if not make.run(two, 'fast', kind): sys.exit('다시 만들기 실패: ' + ' '.join(two))
    with open(REDO, 'w', encoding='utf-8') as f: f.write(''.join(f'{k} {n}\n' for k, n in q if not (k == kind and n in two)))
sys.exit(subprocess.call([sys.executable, '-X', 'utf8', '-u', os.path.join(HERE, 'mend.py'), '--both', '2']))
