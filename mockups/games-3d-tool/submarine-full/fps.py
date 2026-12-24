"""찍지 않고 다닐 때 1초에 몇 장: fps.py [늦추는 배수]. 바다 네 곳을 6초씩"""
from g import *
slow = float(sys.argv[1]) if len(sys.argv) > 1 else 1; size(390, 844); rich(99999, 4, hull=8, air=6, bag=6, engine=3); open_game(); cdp('Emulation.setCPUThrottlingRate', dict(rate=slow))
for i in range(4):
    if i: open_game()
    js('submarine.look(arguments[0])', i); wait(f'submarine.S.sea.index === {i}', 40); time.sleep(.5); js('submarine.dive()'); wait("submarine.S.mode === 'play'")
    r = d.execute_async_script("""const done = arguments[0], s = submarine, gl = s.VIEW.gl; let all = [], calls = 0, tri = 0, last = performance.now(); const t0 = last;
(function f() { const t = performance.now(); all.push(t - last); last = t; s.sub.yaw += .006; s.air = 130; calls = Math.max(calls, gl.info.render.calls); tri = Math.max(tri, gl.info.render.triangles); if (t - t0 > 6000) { all.sort((a, b) => a - b); done({장: Math.round(all.length / 6), 가운데: all[all.length >> 1].toFixed(1), 느린5: all[Math.floor(all.length * .95)].toFixed(1), 그리기: calls, 세모: tri}); } else requestAnimationFrame(f); })()""")
    print(i, slow, json.dumps(r, ensure_ascii=False), flush=True)
print([l for l in logs() if 'vibrate' not in l]); d.quit(); os._exit(0)
