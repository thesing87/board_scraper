"""바다마다 여러 자리를 찍기: scenes.py 바다번호 [잠수정]"""
from g import *
from g import storage
_db = storage._db
i = int(sys.argv[1]); sub = sys.argv[2] if len(sys.argv) > 2 else 'yellow'; size(390, 780); rich(99999, 4, hull=8, air=6, bag=6, engine=3)
if sub != 'yellow':
    with _db() as c, c: c.execute('UPDATE submarine_saves SET subs=?, sub=?', (json.dumps({sub: 1}), sub))
open_game(); js('submarine.look(arguments[0])', i); wait(f'submarine.S.sea.index === {i}', 40); time.sleep(.6); shot(f'{i}_port'); js('submarine.dive()'); wait("submarine.S.mode === 'play'"); time.sleep(.3)
js('''const s = submarine; window.at = (x, y, z, yaw, pitch = 0, n = 90) => { s.sub.p.set(x, y, z); s.sub.yaw = yaw; s.sub.pitch = pitch; s.sub.v.set(0, 0, 0); s.air = 130; for (const b of s.S.bigs) b.rest = 0.01; for (let k = 0; k < n; k++) s.tick(1 / 60, performance.now() / 1000); };
window.near = (p, back, up = 1.4) => { const h = Math.hypot(p.x, p.z) || 1, dx = p.x / h, dz = p.z / h; at(p.x - dx * back, p.y + up, p.z - dz * back, Math.atan2(-dx, -dz), -up / back * .6, 90); };
window.fishy = k => near(s.S.fish.find(f => f.k === k && !f.gone).p, 7, .6);''')
kinds = {0: ['clown', 'puffer', 'loot:mask', 'big:turtle'], 1: ['seahorse', 'octo', 'mola', 'loot:crown', 'big:whale', 'at:0,-30,-66,0,-.05', 'at:0,-20,-22,0,-.1'], 2: ['firefly', 'nautilus', 'angler', 'loot:heart', 'big:gsquid', 'at:0,-22,-10,0,-.25', 'vent'], 3: ['isopod', 'dumbo', 'gulper', 'loot:star', 'big:levi', 'at:-14,-24,-14,0.1,-.1', 'at:4,-34,-74,0,-.1']}[i]
names = [f'{i}_port']
for k in kinds:
    n = f"{i}_{k.split(':')[-1].split(',')[-1] if not k.startswith('at') else 'at' + str(len(names))}"
    if k.startswith('at:'): js('at(...arguments[0])', [float(v) for v in k[3:].split(',')])
    elif k == 'vent': js('const v = submarine.S.sea.vents[4]; near({x: v.x, y: v.y - 3, z: v.z}, 13, 2)')
    elif ':' in k: js("const [t, k] = arguments[0].split(':'), o = submarine.S[t === 'big' ? 'bigs' : 'loot'].find(o => o.k === k); near(o.p, t === 'big' ? Math.max(9, submarine.VIEW.view.big[k].geometry.boundingSphere ? 12 : 12) * (k === 'turtle' ? .7 : 1.3) : 8, 1.6)", k)
    else: js('fishy(arguments[0])', k)
    time.sleep(.45); shot(n); names.append(n)
info = js('return JSON.stringify([submarine.VIEW.gl.info.render.calls, submarine.VIEW.gl.info.render.triangles])'); print(names, info, [l for l in logs() if 'vibrate' not in l]); d.quit()
import subprocess; subprocess.run([ROOT + '/output/art_tool/venv/Scripts/python.exe', 'mos.py', f's{i}.jpg', '760', *names]); os._exit(0)
