"""덮는 화면들: 결과, 차고, 순위, 설정, 멈춤 + 가로·PC"""
from g import *
size(390, 844)
with db() as c, c:
    for k, (name, base) in enumerate((('엄마', 44100), ('아빠', 41200), ('누나', 52000))):
        pass
rich(1234, 4, ['police', 'blue'], 'police'); open_game(); names = []
def snap(n): time.sleep(.45); shot('s3_' + n); names.append('s3_' + n)
js("minicar.open('cars')"); snap('cars'); js("document.getElementById('over').scrollTop = 900"); snap('cars2')
js("minicar.open('rank')"); snap('rank'); js("minicar.open('set')"); snap('set'); js("document.querySelector('[data-do=title]')?.click()")
js("minicar.play(); minicar.grid([]); minicar.go(); for (let k = 0; k < 60 * 100 && !minicar.S.over; k++) { const S = minicar.S, c = minicar.car, K = minicar.keys, p = S.T.way[(c.idx + Math.round(13 + c.v * 7)) % 640]; let e = c.h - Math.atan2(p.x - c.x, p.z - c.z); e -= 2 * Math.PI * Math.round(e / 2 / Math.PI); delete K.ArrowLeft; delete K.ArrowRight; if (e > .07) K.ArrowRight = 1; else if (e < -.07) K.ArrowLeft = 1; minicar.step(1 / 60); } delete minicar.keys.ArrowLeft; delete minicar.keys.ArrowRight")
snap('goal'); wait("minicar.S.page === 'done'"); snap('done'); js("document.getElementById('over').scrollTop = 900"); snap('done2')
montage('see_s3a.jpg', 700, names); names.clear(); print(logs())
for w, h, m, n in ((844, 390, True, 'land'), (1280, 800, False, 'pc'), (768, 1024, True, 'tab')):
    size(w, h, m, 1); open_game(); snap(n + '_t'); js("minicar.open('cars')"); snap(n + '_c'); js("document.querySelector('[data-do=title]')?.click(); minicar.race()"); wait("minicar.S.clock > minicar.S.start"); snap(n + '_p')
montage('see_s3b.jpg', 420, [f's3_{a}_{b}' for a in ('land', 'pc') for b in 'tcp']); montage('see_s3c.jpg', 700, [f's3_tab_{b}' for b in 'tcp']); print(logs()); bye()
