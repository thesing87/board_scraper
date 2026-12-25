"""게임 '서고의 밤'의 규칙(app/static/seogo-sim.js)만 빠르게 돌려 보는 시험. 저절로 하는 사람이 10분짜리 판을 여러 번 함
(크롬 하나에서 일꾼 넷이 나눠 돌려 40초쯤, 난수 씨앗을 정해 두어 돌릴 때마다 같은 결과)
 - 어떤 판도 오류로 멈추지 않고, 적이 끝없이 쌓이지 않고, 보스 셋이 제때 나옴
 - 스테이지마다 거기에만 나오는 적과 마지막 보스가 나오고, 큰 서고 → 안마당 → 인쇄소 → 천문대로 갈수록 어려움
 - 해금하지 않은 무기·도구·물건은 판에 나오지 않음. 캐릭터의 다른 점과 재주 넷, 물건 셋이 설명대로 됨
 - 난이도: 서툴게 움직여도 카드를 잘 고르면 절반 넘게 이기고, 카드를 아무거나 골라도 가끔은 이기고, 힘을 다 키우면 거의 이김
 - 무기 열네 가지가 처음부터 진화까지 모두 적을 쓰러뜨리고, 한 무기만 지나치게 세지 않음
 - 시작하자마자 책벌레 열 마리가 둘레에 있고, 가까이 떨어진 경험치 조각은 합쳐지되 받는 경험치는 그대로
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
    game({ cards, power, set }) {
        reset(true, power, set);
        G.clumsy = true;
        G.policy = { smart, random: l => l[Math.random() * l.length | 0] }[cards];
        const boss = {}, seen = new Set(), found = new Set();
        let most = 0, t0 = Date.now();
        for (let i = 0; i < RUN * 60 + 600 && G.mode !== 'over'; i++) {
            step(1 / 60);
            most = Math.max(most, foes.a.length);
            if (i % 20 === 0) { for (const e of foes.a) seen.add(e.k); for (const o of items) found.add(o.k); }
            if (G.boss) boss[G.boss.k] = boss[G.boss.k] || Math.round(G.t);
            if (!(G.hp <= G.m.max) || !isFinite(G.x + G.y)) throw new Error(`이상한 값: 체력 ${G.hp}, 자리 ${G.x},${G.y}`);
        }
        const win = G.t >= RUN;
        return { over: G.mode === 'over', win, t: Math.round(G.t), lv: G.lv, kills: G.kills, most, boss, down: G.down, score: score(win), gold: purse(win), by: G.by, beat: G.beat, boxes: G.boxes, seen: [...seen], found: [...found], tl: Object.keys(G.tl), wk: G.w.map(w => w.k), w: G.w.map(w => w.k + (w.e ? '*' : w.l)).join(' '), ms: Date.now() - t0 };
    },
    /* 무기 하나만 들고 12초 동안 준 피해 (1초마다). 적이 화면 밖에서 다가오는 처음 6초는 빼고 잼 (넣으면 멀리 닿는 무기만 세게 나옴) */
    weapon({ k, l, e, t }) {
        reset('show');
        G.t = t;
        G.ev = EVENTS.length;
        G.w.length = 0;
        arm(k);
        Object.assign(G.w[0], { l, e });
        for (let i = 0; i < 60 * 18; i++) { if (i === 60 * 6) G.dmg = {}; G.need = 1e9; step(1 / 60); }
        return { dps: G.dmg[k] / 12 || 0, kills: G.kills };
    },
    /* t초까지 한 뒤 담고 되살려 견줌 */
    keep({ t, set }) {
        reset(true, { hp: 2, atk: 1 }, set);
        G.policy = smart;
        for (let i = 0; i < t * 60; i++) { G.hp = G.m.max * .8; step(1 / 60); }
        const cards = choices(), a = JSON.parse(JSON.stringify(pack(cards)));
        const had = { gems: gems.a.reduce((s, g) => s + (g.coin ? 0 : g.v), 0), max: G.m.max, boss: G.boss && G.boss.k };
        if (!unpack(a)) throw new Error('되살리지 못함');
        const b = JSON.parse(JSON.stringify(pack(cards))), diff = Object.keys(a).filter(k => !['gems', 'left', 'items'].includes(k) && JSON.stringify(a[k]) !== JSON.stringify(b[k]));
        const back = { gems: gems.a.reduce((s, g) => s + (g.coin ? 0 : g.v), 0), max: G.m.max, boss: G.boss && G.boss.k };
        for (let i = 0; i < 600; i++) { G.hp = G.m.max; step(1 / 60); if (G.mode === 'level') { take(choices()[0]); G.mode = 'play'; } }
        const odd = [null, {}, { ...a, v: 2 }, { ...a, w: [] }, { ...a, w: [['없는 무기', 1, 0]] }, { ...a, w: [...WK].slice(0, SLOTS + 1).map(k => [k, 1, 0]) }, { ...a, t: undefined }, { ...a, boss: ['없는 보스', 9] }, { ...a, tl: { 없는도구: 1 } }, { ...a, stage: '없는 곳' }, { ...a, hero: '없는 사람' }, { ...a, skill: '없는 재주' }, { ...a, open: 'all' }].filter(x => unpack(x));
        const old = { ...a };     // 해금이 생기기 전에 담은 판에는 이 칸들이 없음
        for (const k of ['stage', 'hero', 'skill', 'scd', 'open', 'boxes', 'beat']) delete old[k];
        old.boss = null;
        if (!unpack(old) || [G.stage, G.hero, G.skill, G.open.length, G.boxes, G.beat].join() !== 'lib,lib,,0,0,false' || G.lv !== a.lv) throw new Error('예전 판을 되살리지 못함');
        return { diff, had, back, size: JSON.stringify(a).length, foes: foes.a.length, odd: odd.length, t: a.t, boss: a.boss };
    },
    /* 캐릭터·재주·물건·해금을 하나씩 */
    parts() {
        const out = {}, tick = n => { for (let i = 0; i < n; i++) { G.need = 1e9; step(1 / 60); } };
        const fresh = (set = {}, power = {}) => { reset(false, power, set); G.ev = EVENTS.length; G.next = 1e9; G.inv = 0; };
        const empty = () => { foes.clear(); G.sp = 1e9; G.w.length = 0; regrid(); };
        out.hero = {};
        for (const k in HERO) { fresh({ hero: k }); out.hero[k] = { w: G.w.map(w => w.k), hp: G.hp, max: G.m.max, spd: +G.m.spd.toFixed(1), gold: G.m.gold }; }
        // 재주: 쓰면 기다려야 하고, 재주가 없으면 아무 일도 없음
        fresh(); out.none = useSkill();
        out.skill = {};
        for (const k in SKILL) {
            fresh({ skill: k }); empty();
            const e = spawn('mimic', G.x + 60, G.y); e.hp = e.mh = 1e6; blot(G.x + 200, G.y, 0, 1, 5, 'x'); regrid();
            G.ix = 1;
            const x = G.x, ex = e.x, used = useSkill(), twice = useSkill();
            const hp = G.hp; tick(6); hurt(50, 'x');
            const safe = G.hp === hp, blot0 = blots.a.length;
            tick(12);
            out.skill[k] = { used, twice, safe, blots: blot0, moved: Math.round(G.x - x), pushed: Math.round(e.x - ex), cd: G.scd };
            G.ix = 0; G.scd = .01; tick(2); out.skill[k].again = useSkill();
        }
        // 분신과 붉은 부적은 피해를 늘림
        const power = (skill, buff) => { seed(5); fresh({ skill }); empty(); arm('type'); G.w[0].l = 3; for (let i = 0; i < 12; i++) { const a = i / 12 * TAU, e = spawn('mimic', G.x + Math.cos(a) * 90, G.y + Math.sin(a) * 90); e.hp = e.mh = 1e6; e.v = 0; } regrid(); if (skill) useSkill(); if (buff) G.buff = 6; G.bench = true; tick(300); return G.dmg.type; };
        const plain = power('', false);
        out.twin = power('twin', false) / plain;
        out.buff = power('', true) / plain;
        // 줍는 물건
        out.item = {};
        for (const k of ['charm', 'scroll', 'pouch']) { fresh(); empty(); gift(k, G.x, G.y); const was = [G.buff, G.pend + G.lv, G.gold]; step(1 / 60); let coin = 0; for (const g of gems.a) if (g.coin) coin += g.v; out.item[k] = { left: items.length, buff: G.buff, up: G.pend + G.lv - was[1], coin: coin + G.gold }; }
        // 박쥐 떼는 보이는 곳에서 사라지지 않고, 병정 줄은 나를 지나감 (넓은 화면에서도)
        out.cross = { inside: 0, bats: 0, past: 1e9 };
        for (let n = 0; n < 12; n++) {
            fresh(); empty(); happen([0, 'bats', 9]);
            const herd = new Set(foes.a);
            for (let i = 0; i < 60 * 25 && herd.size; i++) { G.inv = 1; tick(1); for (const e of herd) if (e.dead) { herd.delete(e); out.cross.bats++; if (Math.abs(e.x - G.x) < view.w / 2 && Math.abs(e.y - G.y) < view.h / 2) out.cross.inside++; } }
            fresh({ stage: 'press' }); empty(); march(5);
            const e = foes.a[0], c = Math.sign(Math.round(e.vx)), s = Math.sign(Math.round(e.vy));
            for (let i = 0; i < 60 * 25 && (e.vx || e.vy); i++) { G.inv = 1; tick(1); }
            out.cross.past = Math.min(out.cross.past, (e.x - G.x) * c + (e.y - G.y) * s);
        }
        // 달토끼: 한 번은 피하고, 바로 또 맞으면 다침
        fresh({ hero: 'rabbit' }); empty(); hurt(20, 'x'); const first = G.hp; G.inv = 0; hurt(20, 'x'); out.dodge = [first === G.m.max, G.hp < G.m.max];
        // 시작하자마자 책벌레가 둘레에 있음 (이어서 하는 판에는 다시 안 나옴)
        reset(false); step(1 / 60);
        const near = foes.a.map(e => Math.hypot(e.x - G.x, e.y - G.y));
        out.first = { n: foes.a.filter(e => e.k === 'worm').length, min: Math.min(...near), close: near.filter(r => r < 340).length };
        // 가까운 조각은 합쳐지고, 먼 것·금화·끌려오는 것과는 안 합쳐짐
        fresh(); empty(); gems.clear();
        crumb(300, 0, 1); crumb(330, 20, 3); crumb(360, 0, 2); gem(500, 0, 5, true); crumb(500, 0, 4); gem(700, 0, 6); gems.a[gems.a.length - 1].p = true; crumb(700, 0, 7);
        out.crumbs = gems.a.map(g => [g.x, g.v, !!g.coin]).sort((a, b) => a[0] - b[0] || a[1] - b[1]).join(' ');
        return { out, names: { open: WK.filter(k => WEAP[k].shut), tools: WK.filter(k => WEAP[k].shut).map(k => WEAP[k].pair), stages: Object.fromEntries(Object.entries(STAGES).map(([k, s]) => [k, { boss: s.boss, foes: s.foes }])) } };
    },
};
onmessage = ({ data }) => {
    seed(data.seed * 7919 + 13);
    view.w = 556;     // 휴대폰(412×892)에서 보이는 넓이. seogo-draw.js의 FAR를 바꾸면 함께
    view.h = 1204;
    try { postMessage({ ...data, ...run[data.do](data) }); } catch (e) { postMessage({ ...data, err: e.stack }); }
};
"""
DRIVE = """
const [source, jobs, done] = arguments, url = URL.createObjectURL(new Blob([source])), out = [];
let i = 0;
for (let k = 0; k < Math.min(4, jobs.length); k++) {
    const w = new Worker(url), next = () => { if (i < jobs.length) w.postMessage(jobs[i++]); };
    const got = r => { out.push(r); next(); if (out.length === jobs.length) done(out); };
    w.onmessage = e => got(e.data);
    w.onerror = e => got({ err: e.message + ' ' + e.lineno });
    next();
}"""
WEAPONS = 'quill orbit lamp plane stamp type pot ruler mail cat scissors needle bell club'.split()
LEVELS = [(1, False, 45), (3, False, 150), (5, False, 270), (5, True, 420)]     # 레벨, 진화, 그때의 시각
FULL = {'hp': 5, 'atk': 5, 'cd': 3, 'spd': 3, 'pick': 3, 'xp': 3, 'gold': 3, 'roll': 2, 'life': 1}
GAMES = [('smart', {}, 8), ('random', {}, 8), ('random', FULL, 6)]
OPEN = ['scissors', 'needle', 'bell', 'club', 'charm', 'scroll', 'pouch']
PICKS = [('lib', ''), ('post', 'roll'), ('guard', 'wind'), ('imp', 'clock'), ('printer', 'twin'), ('rabbit', '')]     # 새 스테이지마다 이 여섯으로 한 판씩, 다시 견습 사서로 네 판

jobs = [dict(do='game', cards=c, power=p, seed=100 + i) for c, p, n in GAMES for i in range(n)]
jobs += [dict(do='weapon', k=k, l=l, e=e, t=t, seed=i) for k in WEAPONS for l, e, t in LEVELS for i in range(24 if l == 1 else 8)]     # 적이 멀리서 와서 들쭉날쭉함. 1레벨은 맞히는 수가 적어 더 많이 잼
jobs += [dict(do='game', cards='smart', power={}, set=dict(stage=s, hero=h, skill=k, open=OPEN), seed=200 + i) for s in ('yard', 'press', 'sky') for i, (h, k) in enumerate(PICKS + [('lib', '')] * 4)]
jobs += [dict(do='parts', seed=1)]
jobs += [dict(do='keep', t=t, seed=7, set=s) for t, s in ((30, {}), (186, dict(stage='yard', hero='post', skill='roll', open=OPEN)), (370, dict(stage='press', hero='printer', skill='clock', open=OPEN)), (530, dict(stage='sky', hero='rabbit', skill='twin', open=OPEN)))]     # 186초는 책벌레 여왕, 370초는 촛대 도깨비, 530초는 그믐달 여우가 있을 때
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
places = [r for r in games if r.get('set')]     # 새 스테이지에서 한 판
parts = next(r for r in out if r['do'] == 'parts')
known = parts['names']['stages']
wins = {}
for cards, power, n in GAMES:
    rs = [r for r in games if not r.get('set') and r['cards'] == cards and bool(r['power']) == bool(power)]
    wins[cards, bool(power)] = sum(r['win'] for r in rs)
    print(f"카드 {'짝 맞춰' if cards == 'smart' else '아무거나'}, 힘 {'다 키움' if power else '안 키움'}: 새벽까지 {sum(r['win'] for r in rs)}/{n}"
          f" · 레벨 {mean(r['lv'] for r in rs):.0f} · 처치 {mean(r['kills'] for r in rs):.0f} · 점수 {mean(r['score'] for r in rs):.0f} · 금화 {mean(r['gold'] for r in rs):.0f}")
    if SHOW:
        for r in rs:
            print('  ', r['t'], '초', '새벽까지' if r['win'] else r['by'], '· 레벨', r['lv'], '· 처치', r['kills'], '· 가장 많을 때 적', r['most'], '· 보스', r['down'], '·', r['w'])
for s in ('yard', 'press', 'sky'):
    rs = sorted((r for r in places if r['set']['stage'] == s), key=lambda r: r['seed'])
    wins[s] = sum(r['win'] for r in rs)
    print(f"{s}: 새벽까지 {wins[s]}/{len(rs)} · 레벨 {mean(r['lv'] for r in rs):.0f} · 처치 {mean(r['kills'] for r in rs):.0f} · 금화 {mean(r['gold'] for r in rs):.0f} · 마지막 보스 {sum(r['beat'] for r in rs)}")
    if SHOW:
        for r in rs:
            print('  ', r['set']['hero'], r['set']['skill'], r['t'], '초', '새벽까지' if r['win'] else r['by'], '· 레벨', r['lv'], '· 처치', r['kills'], '· 가장 많을 때 적', r['most'], '· 보스', r['down'], '·', r['w'])
assert all(r['over'] for r in games), [r for r in games if not r['over']][:1]
assert max(r['most'] for r in games) <= 280, max(r['most'] for r in games)     # 저절로 나오는 것은 230까지(crowd), 떼로 오는 사건과 보스가 부르는 것이 더해짐
for r in games:
    here = known[(r.get('set') or {}).get('stage', 'lib')]
    for k, at in (('queen', 180), ('candle', 360), (here['boss'], 514)):
        assert (r['boss'].get(k) == at) if r['t'] > at else (k not in r['boss']), (r['t'], r['boss'])
    # 다른 스테이지의 적과 보스, 잠긴 무기·도구·물건은 나오지 않음
    others = {f for k, s in known.items() if s is not here for f in (*(s['foes'] if k != 'lib' else ()), s['boss'])}     # 큰 서고의 책벌레와 잉크 방울은 어디에나 나옴
    assert not others & set(r['seen']), (here, others & set(r['seen']))
    if r['t'] > 150:
        assert set(here['foes']) <= set(r['seen']), (here, r['seen'])
    if not r.get('set'):
        assert not set(r['wk']) & set(parts['names']['open']) and not set(r['tl']) & set(parts['names']['tools']) and not set(r['found']) & {'charm', 'scroll', 'pouch'}, r
assert parts['names']['open'] == OPEN[:4] and set(known) == {'lib', 'yard', 'press', 'sky'}, parts['names']
assert {k for r in places for k in r['found']} >= {'charm', 'scroll', 'pouch'} and {k for r in places for k in r['wk']} >= set(OPEN[:4])     # 열면 나옴
assert all(r['lv'] >= 20 and r['kills'] > 3000 for r in games if r['win']), [(r.get('set'), r['lv'], r['kills']) for r in games if r['win'] and (r['lv'] < 20 or r['kills'] <= 3000)]

# 2) 난이도
assert wins['smart', False] >= 4, wins
assert 1 <= wins['random', False] <= 6, wins
assert wins['random', True] >= 5 and wins['random', True] / 6 > wins['random', False] / 8, wins

assert all(1 <= wins[s] <= 8 for s in ('yard', 'press', 'sky')), wins     # 열 판 가운데. 이길 수 있지만 큰 서고보다 어려움
# 캐릭터·재주·물건
p = parts['out']
assert {k: v['w'] for k, v in p['hero'].items()} == {'lib': ['quill'], 'post': ['mail'], 'guard': ['lamp'], 'imp': ['club'], 'printer': ['type'], 'rabbit': ['bell']}, p['hero']
hp = {k: v['max'] for k, v in p['hero'].items()}
assert hp == {'lib': 100, 'post': 95, 'guard': 135, 'imp': 105, 'printer': 100, 'rabbit': 100} and all(v['hp'] == v['max'] for v in p['hero'].values()), p['hero']
assert p['hero']['post']['spd'] > p['hero']['lib']['spd'] > p['hero']['guard']['spd'] and p['hero']['imp']['gold'] == 2 * p['hero']['lib']['gold'], p['hero']
assert p['none'] is False and all(s['used'] and not s['twice'] and s['again'] and s['cd'] > 5 for s in p['skill'].values()), p['skill']
s = p['skill']
assert s['roll']['safe'] and s['clock']['safe'] and not s['twin']['safe'], s                       # 구르는 동안과 시간이 멈춘 동안은 다치지 않음
assert s['roll']['moved'] > s['twin']['moved'] + 60 and s['wind']['pushed'] > 80, s
assert s['wind']['blots'] == s['clock']['blots'] == 0 and s['roll']['blots'] == s['twin']['blots'] == 1 and abs(s['clock']['pushed']) <= 1, s
assert 1.6 < p['twin'] < 2.4 and 1.8 < p['buff'] < 2.2, p
assert all(i['left'] == 0 for i in p['item'].values()) and p['item']['charm']['buff'] > 7 and p['item']['scroll']['up'] == 1 and p['item']['pouch']['coin'] > 20, p['item']
assert p['dodge'] == [True, True], p['dodge']
assert p['first']['n'] >= 10 and p['first']['min'] > 220 and p['first']['close'] >= 10, p['first']
assert p['crumbs'] == '300,4,false 360,2,false 500,4,false 500,5,true 700,6,false 700,7,false', p['crumbs']
assert p['cross']['bats'] == 108 and p['cross']['inside'] == 0 and p['cross']['past'] > 120, p['cross']

# 3) 무기 세기: 단계마다 열네 가지의 평균과 견줘 너무 약하거나 세지 않음
table = {}
for l, e, t in LEVELS:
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
