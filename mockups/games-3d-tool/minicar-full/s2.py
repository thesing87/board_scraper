"""진짜 빠르기로 달리는 모습: s2.py <길 번호>. 저절로 몰면서 2.4초마다 찍음"""
from g import *
i = int(sys.argv[1]); size(390, 844); rich(1234, 4, ['police'], 'police' if i % 2 else 'red'); open_game()
d.execute_async_script("const [i, done] = arguments; minicar.look(i).then(done)", i); js("minicar.race()"); wait("minicar.S.mode === 'play'")
js("""setInterval(() => { const S = minicar.S, c = minicar.car, K = minicar.keys; minicar.pedal.gas = true; if (S.mode !== 'play' || S.over) return; const p = S.T.way[(c.idx + Math.round(13 + c.v * 7)) % 640]; let e = c.h - Math.atan2(p.x - c.x, p.z - c.z); e -= 2 * Math.PI * Math.round(e / 2 / Math.PI); delete K.ArrowLeft; delete K.ArrowRight; if (e > .07) K.ArrowRight = 1; else if (e < -.07) K.ArrowLeft = 1; }, 16)""")
names = []; time.sleep(1.0); shot(f's2_{i}_a'); names.append(f's2_{i}_a'); wait("minicar.S.clock > minicar.S.start"); t0 = time.time()
for n in range(8):
    time.sleep(max(0, t0 + .8 + n * 1.75 - time.time())); shot(f's2_{i}_{n}'); names.append(f's2_{i}_{n}')
print(i, logs(), js("return [minicar.S.laps, minicar.S.T.LONG]")); montage(f'see_s2_{i}.jpg', 520, names); bye()
