"""바다마다 모델이 몇 개씩, 면이 얼마나 들어가는지: count.py"""
from g import *
import glob, base64
T = {}
for p in glob.glob(ROOT + '/app/static/submarine/*.json'):
    o = json.load(open(p))
    if 'i' in o: T[len(base64.b64decode(o['i'])) // 6] = os.path.basename(p)[:-5]
size(390, 844); rich(99999, 4, hull=8, air=6, bag=6, engine=3); open_game()
for i in range(4):
    js('submarine.look(arguments[0])', i); wait(f'submarine.S.sea.index === {i}', 40); js('submarine.dive()'); wait("submarine.S.mode === 'play'"); time.sleep(.5)
    r = d.execute_script("""const v = submarine.VIEW.view, sc = v.scene || submarine.VIEW.scene || (() => { let o = submarine.VIEW.view.big; o = Object.values(o)[0]; while (o.parent) o = o.parent; return o; })(); const c = {}; sc.traverse(o => { if (!o.geometry?.index) return; const t = o.geometry.index.count / 3; c[t] = (c[t] || 0) + (o.isInstancedMesh ? o.count : 1); }); return c;""")
    print(i, sorted(((T[int(t)], n, int(t), int(t) * n) for t, n in r.items() if int(t) in T), key=lambda x: -x[3]), flush=True); open_game()
bye = d.quit(); os._exit(0)
