"""잠수정 하나를 게임 속에서: 항구, 뒤·옆·앞, 난파선 앞. subs9.py <yellow|manta|whale|brass> → g_u_<키>_0~4.png"""
from g import *
from g import storage
_db = storage._db; sub = sys.argv[1]; size(390, 700); rich(99999, 4, hull=8, air=6, bag=6, engine=3)
if sub != 'yellow':
    with _db() as c, c: c.execute('UPDATE submarine_saves SET subs=?, sub=?', (json.dumps({sub: 1}), sub))
open_game(); js('submarine.look(0)'); wait('submarine.S.sea.index === 0', 40); time.sleep(.5); shot(f'u_{sub}_0'); js('submarine.dive()'); wait("submarine.S.mode === 'play'"); time.sleep(.3)
js('''const s = submarine; window.at = (x, y, z, yaw, pitch = 0, n = 60) => { s.sub.p.set(x, y, z); s.sub.yaw = yaw; s.sub.pitch = pitch; s.sub.v.set(0, 0, 0); s.air = 130; for (const b of s.S.bigs) b.rest = 0.01; for (let k = 0; k < n; k++) s.tick(1 / 60, performance.now() / 1000); };''')
for i, a in enumerate(([0, -9, -30, 0, 0], [-34, -30, -54, 0, -.12], [-10, -31, -72, 1.2, -.1], [-50, -32, -62, -.75, -.1])): js('at(...arguments[0])', a); time.sleep(.35); shot(f'u_{sub}_{i + 1}')
print(sub, js('return JSON.stringify([submarine.VIEW.gl.info.render.calls, submarine.VIEW.gl.info.render.triangles])'), [l for l in logs() if 'vibrate' not in l], flush=True); d.quit(); os._exit(0)
