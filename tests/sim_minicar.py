"""게임 '거실 그랑프리'의 난이도: 저절로 모는 사람 넷(서툰·초보·보통·잘하는)이 길 네 곳을 차마다 달린 시간과 메달.
진짜 게임(minicar.js)의 규칙을 화면을 그리지 않고 빨리 돌림. 사람처럼 앞의 길을 조금 늦게 보고 돌고, 움직이는 것을 비키기도 놓치기도 함
python tests/sim_minicar.py [길 번호 0~3 또는 모두] [차 이름,차 이름|모두] [판 수]. 길마다 창을 나눠 동시에 돌리면 빠름
python tests/sim_minicar.py career: 처음부터 차를 모두 모을 때까지 몇 판인지 (위에서 잰 시간 대신 시간의 흩어짐을 써서 셈)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import tempfile, threading, time, socket, json
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, accounts, minicar
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

arg = sys.argv[1:] + [''] * 3
TRACKS = [int(arg[0])] if arg[0].isdigit() else [0, 1, 2, 3]
CARS = arg[1].split(',') if arg[1] and arg[1] != '모두' else list(minicar.CARS)
TIMES = int(arg[2] or 2)
# look: 얼마나 앞을 보는지(칸), late: 늦게 돌리는 시간(초), noise: 흔들림, dodge: 움직이는 것을 비키는 확률, drift: 드리프트로 힘을 채우는지, slow: 굽은 곳 앞에서 브레이크를 밟는 정도
SKILL = {'서툰': dict(look=9, late=.20, noise=.5, dodge=.3, drift=0, slow=1), '초보': dict(look=11, late=.14, noise=.34, dodge=.5, drift=0, slow=.8), '보통': dict(look=13, late=.10, noise=.22, dodge=.75, drift=0, slow=.5), '잘하는': dict(look=15, late=.03, noise=.08, dodge=1, drift=1, slow=0)}
PILOT = r"""
const [track, names, skills, times, done] = arguments, G = minicar, K = G.keys, {hypot, atan2, sin, max, abs, round, PI} = Math, N = 640, out = [], dt = 1 / 60;
window.requestAnimationFrame = () => 0; window.fetch = () => new Promise(() => {}); window.setTimeout = () => 0;      // 그리지도 보내지도 않음
(async () => {
    const {makeTrack} = await import('/minicar-tracks.js'), T = makeTrack(track), wrap = a => a - 2 * PI * round(a / 2 / PI);
    for (const [who, S] of Object.entries(skills)) for (const name of names) for (let turn = 0; turn < times; turn++) {
        G.me = {...G.S.me, car: name, best: [null, null, null, null], medals: [3, 3, 3, 3], open: 4}; G.play(); G.grid([]); G.go();
        const c = G.car, hist = [], phase = Math.random() * 60, dodge = new Map(); const where = []; let side = 0, aim = 0, bumps = 0, lost = 0, off = 0, wet = 0, big = 0, jump = 0, air = 0, pb = 0;
        for (let i = 0; i < 60 * 150 && !G.S.over; i++) {
            const at = (c.idx + round(S.look + c.v * 7)) % N, p = T.way[at], from = (c.idx + round(c.v * 14)) % N;
            if (i % 6 === 0) {                                   // 앞의 1m 안에서 길을 막은 것이 있으면 반대쪽으로 붙음
                side = 0; T.now.forEach((list, k) => list.forEach((o, j) => { const [n, d] = T.near(o.x, o.z, c.idx, 40); if (n < 1 || n > 34 || d > .25 + o.r) return; const id = k + '-' + j; if (!dodge.has(id)) { dodge.set(id, Math.random() < S.dodge); } if (!dodge.get(id)) return; const q = T.way[(c.idx + n) % N], s = (o.x - q.x) * q.tz - (o.z - q.z) * q.tx; side = s > 0 ? -.15 : .15; }));
                if (i % 180 === 0) dodge.clear();
            }
            aim += (side - aim) * .08;
            const want = atan2(p.x + p.tz * aim - c.x, p.z - p.tx * aim - c.z) + sin(i * .021 + phase) * S.noise * .5, e = wrap(c.h - want); hist.push(e); const s = hist[max(0, hist.length - 1 - round(S.late * 60))];
            for (const k of ['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', 'Space']) delete K[k]; if (s > .07) K.ArrowRight = 1; else if (s < -.07) K.ArrowLeft = 1;
            const bend = max(...[10, 20, 30].map(k => abs(T.way[(c.idx + k) % N].c))); if (S.drift && (c.drift ? abs(e) > .1 && c.charge < 1.4 : bend > 1 && abs(e) > .2)) K.Space = 1;
            const most = 9 - S.slow * (bend > .9 ? 7.1 : bend > .55 ? 6.8 : 0); if (c.v < most) K.ArrowUp = 1; else if (c.v > most + .35) K.ArrowDown = 1;      // 굽은 곳 앞에서 slow만큼 늦춤
            const v0 = c.v, x0 = c.x, z0 = c.z; G.step(dt); if (v0 - c.v > .35) bumps++; if (hypot(c.x - x0, c.z - z0) > .12) { lost++; where.push(x0.toFixed(1) + ' ' + z0.toFixed(1)); } if (c.air > .02 && !air) { air = 1; jump++; } if (c.air <= 0) air = 0; if (c.off > .28) off += dt; if (c.wet > .34) wet += dt; if (c.boost > pb + .2) big++; pb = c.boost;
        }
        for (const k in K) delete K[k];
        if (!G.S.over) where.push('못 마침 ' + G.S.laps.length + '바퀴 ' + c.idx + '칸 ' + c.x.toFixed(1) + ' ' + c.z.toFixed(1) + ' v' + c.v.toFixed(1) + ' off' + c.off.toFixed(2) + ' prog' + c.prog);
        out.push([who, name, G.S.over ? G.S.laps.reduce((a, b) => a + b, 0) : 0, bumps, lost, off, wet, big, jump, [...where]]);
    }
    done([T.LONG, out]);
})().catch(e => done(String(e.stack)));
"""

if arg[0] == 'career':
    import random
    # 사람마다 한 판의 시간이 흩어지는 정도 (초). 달릴수록 조금씩 빨라짐
    for who, mean, spread in (('서툰', 56.5, 2.2), ('보통', 52.0, 1.6), ('잘하는', 49.0, 1.0)):
        random.seed(3); coins, best, medals, races, cars, log = 0, [None] * 4, [3] * 4, 0, set(), []
        while races < 400 and len(cars) < 6:
            n = 0
            while n < 3 and medals[n] < 3: n += 1
            worst = max(medals[:n + 1]); track = medals.index(worst) if worst else random.randrange(4)
            ms = int((random.gauss(mean, spread) - min(2, races * .03) + (track * .3)) * 1000); races += 1; medal = minicar.medal_of(track, ms); had = best[track]
            coins += minicar.PAY[medal] + sum(minicar.FIRST[i] for i in range(medal, medals[track])) + (minicar.RECORD if had and ms < had else 0); best[track] = min(ms, had or ms); medals[track] = min(medal, medals[track])
            for k, cost in minicar.CARS.items():
                if cost and k not in cars and coins >= cost: coins -= cost; cars.add(k); log.append(f'{k} {races}판')
        print(who, '|', ', '.join(log), '| 메달', medals, '| 약', round(races * 1.1), '분')
    sys.exit()

storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]
BASE = f'http://127.0.0.1:{port}'
threading.Thread(target=web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer).serve_forever, daemon=True).start()
o = Options()
for a in ['--headless=new', '--window-size=390,844', '--mute-audio', '--use-angle=d3d11', '--enable-gpu', '--ignore-gpu-blocklist', '--disable-direct-composition']: o.add_argument(a)
d = Chrome(options=o); d.set_script_timeout(110)
try:
    common.member_login(d, BASE, 'simcar', ['yeye', 'games']); d.get(BASE + '/games/minicar/')
    for track in TRACKS:
        d.get(BASE + '/games/minicar/'); end = time.time() + 30
        while time.time() < end and not d.execute_script("return document.getElementById('app').classList.contains('ready')"): time.sleep(.1)
        d.execute_async_script("const [i, done] = arguments; minicar.look(i).then(done)", track)
        t0 = time.time(); got = d.execute_async_script(PILOT, track, CARS, SKILL, TIMES)
        if isinstance(got, str): print(got); continue
        print(f'■ {minicar.TRACKS[track]} 한 바퀴 {got[0]:.1f}m, 메달 {minicar.GOAL[track]}초 (셈하는 데 {time.time() - t0:.0f}초)')
        for who in SKILL:
            rows = [r for r in got[1] if r[0] == who]; t = sorted(r[2] for r in rows if r[2]); m = [minicar.medal_of(track, x * 1000) for x in t]
            print(f'  {who}: 가운데 {t[len(t) // 2]:.1f}초 ({t[0]:.1f}~{t[-1]:.1f}), 금 {m.count(0)} 은 {m.count(1)} 동 {m.count(2)} 없음 {m.count(3) + len(rows) - len(t)} | 부딪힘 {sum(r[3] for r in rows) / len(rows):.1f} 옮김 {sum(r[4] for r in rows)} 벗어남 {sum(r[5] for r in rows) / len(rows):.1f}초 물 {sum(r[6] for r in rows) / len(rows):.1f}초 가속 {sum(r[7] for r in rows) / len(rows):.1f} 뜀 {sum(r[8] for r in rows) / len(rows):.1f}')
            stuck = [w for r in rows for w in r[9]]
            if stuck: print('     옮긴 자리', '  '.join(f'({w})×{stuck.count(w)}' for w in sorted(set(stuck), key=lambda w: -stuck.count(w))[:8]))
            if len(CARS) > 1: print('     ' + ', '.join(f"{c} {(lambda a: sum(a) / max(1, len(a)))([r[2] for r in rows if r[1] == c and r[2]]):.1f}" for c in CARS))
finally:
    d.quit()
