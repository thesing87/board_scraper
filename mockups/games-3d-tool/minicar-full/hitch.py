"""한 장이 오래 걸린 순간 찾기 (4배 늦춤): hitch.py [길 번호]"""
from g import *
i = int(sys.argv[1]) if len(sys.argv) > 1 else 0
size(390, 844); rich(1234, 4, ['police'], 'police'); open_game(); d.execute_async_script("const [i, done] = arguments; minicar.look(i).then(done)", i); cdp('Emulation.setCPUThrottlingRate', dict(rate=4))
js("""window.slow = []; let last = performance.now(); (function f() { const n = performance.now(); if (n - last > 40) slow.push([minicar.S.mode, +(minicar.S.clock - minicar.S.start).toFixed(2), Math.round(n - last), minicar.VIEW.gl.info.programs.length]); last = n; requestAnimationFrame(f); })(); minicar.race();
setInterval(() => { const S = minicar.S, c = minicar.car, K = minicar.keys; if (S.mode !== 'play' || S.over) return; const p = S.T.way[(c.idx + Math.round(13 + c.v * 7)) % 640]; let e = c.h - Math.atan2(p.x - c.x, p.z - c.z); e -= 2 * Math.PI * Math.round(e / 2 / Math.PI); delete K.ArrowLeft; delete K.ArrowRight; if (e > .07) K.ArrowRight = 1; else if (e < -.07) K.ArrowLeft = 1; }, 16)""")
time.sleep(19); print(i, js("return slow"), logs()); bye()
