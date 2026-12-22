"""게임 '서고의 밤'의 규칙(app/static/seogo-sim.js)만 빠르게 돌려 보는 시험. 저절로 하는 사람이 10분짜리 판을 여러 번 함
(크롬 하나에서 일꾼 여섯이 나눠 돌려 30초쯤, 난수 씨앗을 정해 두어 돌릴 때마다 같은 결과)
 - 어떤 판도 오류로 멈추지 않고, 적이 끝없이 쌓이지 않고, 보스 셋이 제때 나옴
 - 난이도: 서툴게 움직여도 카드를 잘 고르면 절반 넘게 이기고, 카드를 아무거나 골라도 가끔은 이기고, 힘을 다 키우면 거의 이김
 - 무기 열 가지가 처음부터 진화까지 모두 적을 쓰러뜨리고, 한 무기만 지나치게 세지 않음
 - 하던 판을 담았다가(pack) 되살리면(unpack) 시각·레벨·체력·무기·도구·보스 체력이 그대로
규칙을 고칠 때는 python tests/sim_seogo.py show 로 판마다 자세한 결과와 무기 세기 표를 봄"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import APP_DIR
import time
from statistics import mean
from selenium.webdriver import Chrome
from selenium.webdriver.chrome.options import Options

SHOW = 'show' in sys.argv
RULES = open(os.path.join(APP_DIR, 'static', 'seogo-sim.js'), encoding='utf-8').read()
WORKER = r"""
function seed(n) { let a = n >>> 0; Math.random = () => { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
const run = {
    /* 한 판을 끝까지. cards: smart 짝을 맞춰 고름, random 아무거나 */
    game({ cards, power }) {
        reset(true, power);
        G.clumsy = true;
        G.policy = { smart, random: l => l[Math.random() * l.length | 0] }[cards];
        const boss = {};
        let most = 0, t0 = Date.now();
        for (let i = 0; i < RUN * 60 + 600 && G.mode !== 'over'; i++) {
            step(1 / 60);
            most = Math.max(most, foes.a.length);
            if (G.boss) boss[G.boss.k] = boss[G.boss.k] || Math.round(G.t);
            if (!(G.hp <= G.m.max) || !isFinite(G.x + G.y)) throw new Error(`이상한 값: 체력 ${G.hp}, 자리 ${G.x},${G.y}`);
        }
        const win = G.t >= RUN;
        return { over: G.mode === 'over', win, t: Math.round(G.t), lv: G.lv, kills: G.kills, most, boss, down: G.down, score: score(win), gold: purse(win), by: G.by, w: G.w.map(w => w.k + (w.e ? '*' : w.l)).join(' '), ms: Date.now() - t0 };
    },
    /* 무기 하나만 들고 12초 동안 준 피해 (1초마다) */
    weapon({ k, l, e, t }) {
        reset('show');
        G.t = t;
        G.ev = EVENTS.length;
        G.w.length = 0;
        arm(k);
        Object.assign(G.w[0], { l, e });
        for (let i = 0; i < 60 * 12; i++) { G.need = 1e9; step(1 / 60); }
        return { dps: G.dmg[k] / 12 || 0, kills: G.kills };
    },
    /* t초까지 한 뒤 담고 되살려 견줌 */
    keep({ t }) {
        reset(true, { hp: 2, atk: 1 });
        G.policy = smart;
        for (let i = 0; i < t * 60; i++) { G.hp = G.m.max * .8; step(1 / 60); }
        const cards = choices(), a = JSON.parse(JSON.stringify(pack(cards)));
        const had = { gems: gems.a.reduce((s, g) => s + (g.coin ? 0 : g.v), 0), max: G.m.max, boss: G.boss && G.boss.k };
        if (!unpack(a)) throw new Error('되살리지 못함');
        const b = JSON.parse(JSON.stringify(pack(cards))), diff = Object.keys(a).filter(k => !['gems', 'left', 'items'].includes(k) && JSON.stringify(a[k]) !== JSON.stringify(b[k]));
        const back = { gems: gems.a.reduce((s, g) => s + (g.coin ? 0 : g.v), 0), max: G.m.max, boss: G.boss && G.boss.k };
        for (let i = 0; i < 600; i++) { G.hp = G.m.max; step(1 / 60); if (G.mode === 'level') { take(choices()[0]); G.mode = 'play'; } }
        const odd = [null, {}, { ...a, v: 2 }, { ...a, w: [] }, { ...a, w: [['없는 무기', 1, 0]] }, { ...a, w: [...WK].slice(0, SLOTS + 1).map(k => [k, 1, 0]) }, { ...a, t: undefined }, { ...a, boss: ['없는 보스', 9] }, { ...a, tl: { 없는도구: 1 } }].filter(x => unpack(x));
        return { diff, had, back, size: JSON.stringify(a).length, foes: foes.a.length, odd: odd.length, t: a.t, boss: a.boss };
    },
};
onmessage = ({ data }) => {
    seed(data.seed * 7919 + 13);
    view.w = 371;
    view.h = 803;
    try { postMessage({ ...data, ...run[data.do](data) }); } catch (e) { postMessage({ ...data, err: e.stack }); }
};
"""
DRIVE = """
const [source, jobs, done] = arguments, url = URL.createObjectURL(new Blob([source])), out = [];
let i = 0;
for (let k = 0; k < Math.min(6, jobs.length); k++) {
    const w = new Worker(url), next = () => { if (i < jobs.length) w.postMessage(jobs[i++]); };
    const got = r => { out.push(r); next(); if (out.length === jobs.length) done(out); };
    w.onmessage = e => got(e.data);
    w.onerror = e => got({ err: e.message + ' ' + e.lineno });
    next();
}"""
WEAPONS = 'quill orbit lamp plane stamp type pot ruler mail cat'.split()
STAGES = [(1, False, 45), (3, False, 150), (5, False, 270), (5, True, 420)]     # 레벨, 진화, 그때의 시각
FULL = {'hp': 5, 'atk': 5, 'cd': 3, 'spd': 3, 'pick': 3, 'xp': 3, 'gold': 3, 'roll': 2, 'life': 1}
GAMES = [('smart', {}, 8), ('random', {}, 8), ('random', FULL, 6)]

jobs = [dict(do='game', cards=c, power=p, seed=100 + i) for c, p, n in GAMES for i in range(n)]
jobs += [dict(do='weapon', k=k, l=l, e=e, t=t, seed=i) for k in WEAPONS for l, e, t in STAGES for i in range(2)]
jobs += [dict(do='keep', t=t, seed=7) for t in (30, 186, 370, 530)]     # 186초는 책벌레 여왕, 370초는 촛대 도깨비, 530초는 먹물 사서가 있을 때
o = Options()
for a in ['--headless=new', '--disable-gpu', '--window-size=300,200']:
    o.add_argument(a)
d = Chrome(options=o)
try:
    d.set_script_timeout(170)
    started = time.time()
    out = d.execute_async_script(DRIVE, RULES + WORKER, jobs)
    took = time.time() - started
finally:
    d.quit()
bad = [r for r in out if r.get('err')]
assert not bad, bad[0]

# 1) 판이 끝까지 돌고, 적이 끝없이 쌓이지 않고, 보스가 제때 나옴
games = [r for r in out if r['do'] == 'game']
wins = {}
for cards, power, n in GAMES:
    rs = [r for r in games if r['cards'] == cards and bool(r['power']) == bool(power)]
    wins[cards, bool(power)] = sum(r['win'] for r in rs)
    print(f"카드 {'짝 맞춰' if cards == 'smart' else '아무거나'}, 힘 {'다 키움' if power else '안 키움'}: 새벽까지 {sum(r['win'] for r in rs)}/{n}"
          f" · 레벨 {mean(r['lv'] for r in rs):.0f} · 처치 {mean(r['kills'] for r in rs):.0f} · 점수 {mean(r['score'] for r in rs):.0f} · 금화 {mean(r['gold'] for r in rs):.0f}")
    if SHOW:
        for r in rs:
            print('  ', r['t'], '초', '새벽까지' if r['win'] else r['by'], '· 레벨', r['lv'], '· 처치', r['kills'], '· 가장 많을 때 적', r['most'], '· 보스', r['down'], '·', r['w'])
assert all(r['over'] for r in games), [r for r in games if not r['over']][:1]
assert max(r['most'] for r in games) <= 260, max(r['most'] for r in games)
for r in games:
    for k, at in (('queen', 180), ('candle', 360), ('boss', 514)):
        assert (r['boss'].get(k) == at) if r['t'] > at else (k not in r['boss']), (r['t'], r['boss'])
assert all(r['lv'] >= 20 and r['kills'] > 4000 for r in games if r['win'])

# 2) 난이도
assert wins['smart', False] >= 4, wins
assert 1 <= wins['random', False] <= 6, wins
assert wins['random', True] >= 5 and wins['random', True] / 6 > wins['random', False] / 8, wins

# 3) 무기 세기: 단계마다 열 가지의 평균과 견줘 너무 약하거나 세지 않음
table = {}
for l, e, t in STAGES:
    dps = {k: mean(r['dps'] for r in out if r['do'] == 'weapon' and (r['k'], r['l'], r['e']) == (k, l, e)) for k in WEAPONS}
    avg = mean(dps.values())
    for k in WEAPONS:
        table.setdefault(k, []).append((dps[k], dps[k] / avg))
if SHOW:
    print('초당 피해 (평균 대비)   레벨 1 · 레벨 3 · 레벨 5 · 진화')
    for k, row in table.items():
        print(f'{k:7s}' + ''.join(f'{v:7.0f} {part:4.0%}' for v, part in row))
for k, row in table.items():
    assert all(.3 < part < 2 for _, part in row), (k, row)
    assert row[0][0] < row[1][0] < row[2][0] < row[3][0], (k, row)      # 키울수록 세짐

# 4) 하던 판 담기
kept = sorted((r for r in out if r['do'] == 'keep'), key=lambda r: r['t'])
for r in kept:
    assert not r['diff'] and r['had']['max'] == r['back']['max'] and r['had']['boss'] == r['back']['boss'], r
    assert abs(r['had']['gems'] - r['back']['gems']) <= 1, r             # 떨어져 있던 조각의 합도 그대로
    assert r['size'] < 6000 and r['foes'] > 0 and r['odd'] == 0, r
assert [bool(r['boss']) for r in kept] == [False, True, True, True], [r['boss'] for r in kept]
print(f'OK sim_seogo ({took:.0f}초, 담은 판 {max(r["size"] for r in kept)}자)')
