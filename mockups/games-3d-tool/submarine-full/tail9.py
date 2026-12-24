"""잠수정의 꼬리를 크게: 게임 화면에서 카메라만 옮겨 뒤-비스듬, 옆, 바로 뒤. tail9.py <키>"""
from g import *
from g import storage
_db = storage._db; sub = sys.argv[1]; size(560, 420, False); rich(99999, 4)
if sub != 'yellow':
    with _db() as c, c: c.execute('UPDATE submarine_saves SET subs=?, sub=?', (json.dumps({sub: 1}), sub))
open_game(); js('submarine.look(0)'); wait('submarine.S.sea.index === 0', 40); js('submarine.dive()'); wait("submarine.S.mode === 'play'"); time.sleep(.3)
js("const s = submarine; s.sub.p.set(0, -10, -30); s.sub.yaw = 0; s.sub.pitch = 0; s.sub.v.set(0, 0, 0); for (let k = 0; k < 30; k++) s.tick(1 / 60, performance.now() / 1000);")
print(sub, js("return JSON.stringify([Object.keys(submarine.VIEW), Object.keys(submarine.VIEW.view)])")[:600] if len(sys.argv) > 2 else '')
js("document.querySelectorAll('body > *:not(canvas)').forEach(e => { if (!e.querySelector('canvas')) e.style.visibility = 'hidden'; }); submarine.tick = () => {};")
for i, (x, y, z) in enumerate(((3.2, 1.6, 4.6), (5.4, .3, .6), (0, .5, 5.6), (-3.4, 1.6, -4.4))):
    b64 = js("""const V = submarine.VIEW, c = V.cam, gl = V.gl, p = V.view.sub.position; c.position.set(p.x + arguments[0], p.y + arguments[1], p.z + arguments[2]); c.lookAt(p.x, p.y, p.z); c.updateMatrixWorld(); gl.render(V.view.root.parent, c); return gl.domElement.toDataURL('image/png').split(',')[1];""", x, y, z)
    import base64; open(f'g_t_{sub}_{i}.png', 'wb').write(base64.b64decode(b64))
print(sub, [l for l in logs() if 'vibrate' not in l], flush=True); d.quit(); os._exit(0)
