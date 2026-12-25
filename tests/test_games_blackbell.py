"""게임 '검은 종'의 저장 (blackbell.py, /api/games/blackbell): 기사와 하던 층을 계정에 두기, 뒤늦게 온 옛 저장과 다른 기기의 저장이 덮어쓰지 못하기,
있을 수 없는 기사 받지 않기, 끝없는 나락의 이번 주 가족 순위, 목록에 보일 한 줄, 게임 기능이 없는 사람 막기. 그리고 화면(blackbell-rules.js 등)과 같은 숫자를 쓰는지, 화면이 쓰는 그림과 글자가 모두 있는지"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT
import re, json, copy, tempfile, threading, socket, urllib.request, urllib.error
from datetime import timedelta
os.environ.update(OUTPUT_DIR=tempfile.mkdtemp(), LOG_LEVEL='CRITICAL', TELEGRAM_TOKEN='')
for name in [k for k in os.environ if k.startswith('KEYWORDS_')]:
    os.environ[name] = ''
import storage, web_server, accounts, blackbell
from storage import _db

storage.init_db()
with socket.socket() as s:
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
threading.Thread(target=web_server.ThreadedHTTPServer(('127.0.0.1', port), web_server.KeywordAPIServer).serve_forever, daemon=True).start()


def fetch(path, token=None, body=None):
    req = urllib.request.Request(f'http://127.0.0.1:{port}{path}', data=json.dumps(body).encode() if body is not None else None,
                                 headers={'Content-Type': 'application/json', **({'Cookie': f'board_session={token}'} if token else {})})
    try:
        return urllib.request.urlopen(req)
    except urllib.error.HTTPError as e:
        return e


def call(token, body=None, query=''):
    """(상태, 답) body가 있으면 POST"""
    res = fetch(f'/api/games/blackbell{query}', token, body)
    return res.status, json.loads(res.read().decode('utf-8'))


def make_user(login_id, name, features):
    accounts.signup(login_id, name, 'pw123456')
    with _db() as conn:
        uid = conn.execute("SELECT id FROM ledger_users WHERE login_id = ?", (login_id,)).fetchone()[0]
    accounts.approve(uid)
    accounts.set_features(uid, features)
    return uid, accounts.login(login_id, 'pw123456')[0]


mom, mom_key = make_user('mom1', '엄마', ['yeye', 'games'])
dad, dad_key = make_user('dad1', '아빠', ['yeye', 'games'])
guest, guest_key = make_user('guest1', '손님', ['yeye'])
PHONE, PC = 'phone-000001', 'desk-0000001'
SWORD = [0, 5, 0, 1, 100, 0, 0, 0]
RANK = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0]


def knight(lv=1, run=None, **k):
    return {'v': 1, 'at': 'floor' if run else 'town', 'run': run,
            'h': {'lv': lv, 'xp': 0, 'gold': 0, 'rank': RANK, 'gear': {'weapon': SWORD}, 'bag': [], 'stash': [], 'shop': [], 'far': 1, 'flask': 0, 'tips': {}, 'kills': 0, 'wins': 0, **k}}


body = lambda dev, seq, was, data: {'action': 'save', 'dev': dev, 'seq': seq, 'was': was, 'data': data}
save = lambda key, *a: call(key, body(*a))

# 1) 로그인 전 401, 게임 기능이 없으면 403
for token, want in ((None, 401), (guest_key, 403)):
    assert call(token)[0] == want and save(token, PHONE, 1, 0, knight())[0] == want

# 2) 처음
s = call(mom_key)[1]
assert (s['me'], s['dev'], s['seq'], s['data']) == (mom, '', 0, None), s
b = call(mom_key, query='?brief=1')[1]
assert (b['run'], b['rank'], b['best'], b['plays'], b['where_to'], b['cleared']) == (None, None, 0, 0, '납골당 1층', False), b

# 3) 두고 불러오기. 같은 화면이 이어서 보내면 순번이 큰 것만
assert save(mom_key, PHONE, 3, 0, knight(2, {'d': 1, 's': 77}))[1]['stale'] is False
s = call(mom_key)[1]
assert (s['dev'], s['seq'], s['data']) == (PHONE, 3, knight(2, {'d': 1, 's': 77})), s
r = save(mom_key, PHONE, 2, 0, knight(1))[1]                                        # 늦게 닿은 옛 저장
assert r['stale'] and r['state']['seq'] == 3 and call(mom_key)[1]['data']['h']['lv'] == 2
assert save(mom_key, PHONE, 3, 3, knight(1))[1]['stale']                            # 같은 것이 두 번 와도 그대로
assert save(mom_key, PHONE, 9, 2, knight(3))[1]['stale'] is False                   # 사이의 저장이 몇 번 닿지 않았어도 같은 화면이면 받음
b = call(mom_key, query='?brief=1')[1]
assert (b['run'], b['best'], b['plays']) == (None, 3, 1), b
assert call(dad_key)[1]['data'] is None                                             # 사람마다 따로

# 4) 다른 기기: 마지막으로 본 것이 지금 것일 때만 이어서 둘 수 있음
r = save(mom_key, PC, 12, 3, knight(8))[1]                                          # 휴대폰에서 더 한 것을 모름
assert r['stale'] and r['state']['data']['h']['lv'] == 3 and r['state']['dev'] == PHONE, r
assert save(mom_key, PC, 10, 9, knight(4, {'d': 1, 's': 5}))[1]['stale'] is False and call(mom_key)[1]['dev'] == PC
assert save(mom_key, PHONE, 11, 9, knight(5))[1]['stale']                           # 이제는 휴대폰이 옛 것
b = call(mom_key, query='?brief=1')[1]
assert b['run'] == {'place': '납골당 1층', 'level': 4, 'floor': 1, 'floors': len(blackbell.FLOORS)}, b
assert save(mom_key, PC, 11, 10, knight(12, far=len(blackbell.FLOORS) + 1))[1]['stale'] is False
b = call(mom_key, query='?brief=1')[1]
assert (b['where_to'], b['cleared']) == (blackbell.FLOORS[-1], True), b

# 5) 있을 수 없는 것은 받지 않음
now = call(mom_key)[1]
for bad in (body('x', 20, 11, knight()), body(PC, 0, 11, knight()), body(PC, '20', 11, knight()), body(PC, True, 11, knight()), body(PC, 20, -1, knight()), body(PC, 20, 11, 'knight'), body(PC, 20, 11, {}), {'action': 'save'}, {'action': 'steal'},
            *(body(PC, 20, 11, d) for d in (
                knight(0), knight(blackbell.MAX_LV + 1), knight(gold=-1), knight(gold=1.5), knight(gold=blackbell.MAX_GOLD + 1), knight(rank=RANK[:14]), knight(rank=[6] + RANK[1:]),
                knight(2, rank=[4] + RANK[1:]),                                     # 레벨 2인데 점수를 셋 씀
                knight(gear=[SWORD]), knight(gear={'weapon': [9, 5, 0, 1, 100, 0, 0, 0]}), knight(gear={'weapon': [0, 5, 4, 1, 100, 0, 0, 0]}), knight(gear={'weapon': [0, 5, 0, 1, 100, 6, 0, 0]}),
                knight(bag=[SWORD] * (blackbell.BAG + 1)), knight(stash=[SWORD] * (blackbell.STASH + 1)), knight(shop=[SWORD] * (blackbell.SHOP + 1)), knight(bag='many'),
                knight(far=len(blackbell.FLOORS) + 2), knight(flask=blackbell.FLASKS + 1), knight(1, {'d': 2, 's': 1}), knight(1, 'floor'), {**knight(), 'v': 2}, {**knight(), 'at': 'moon'},
                knight(1, {'d': 1, 'note': '가' * blackbell.SAVE_BYTES})))):
    status, answer = call(mom_key, bad)
    assert status == 400, (status, str(bad)[:200])
assert call(mom_key)[1] == now
full = knight(60, {'d': 3, 's': 1}, far=4, rank=[5, 3, 5, 3, 1, 5, 3, 3, 3, 1, 5, 3, 5, 3, 1], bag=[SWORD] * 18, stash=[SWORD] * 36, shop=[SWORD] * 6)
assert save(mom_key, PC, 21, 11, full)[1]['stale'] is False                          # 꽉 찬 기사도 들어감

# 5-2) 끝없는 나락: 마지막 층을 지나야 하고, 그 주의 기록만 순위에 들어감. 깊이가 같으면 먼저 닿은 사람이 위
from games import week_start
END, now, old, older = len(blackbell.FLOORS) + 1, *((week_start().date() - timedelta(days=n)).isoformat() for n in (0, 7, 14))
pit = lambda n, **k: {'d': 0, 's': 9, 'a': {'n': n, 'r': 1, 'q': 3, 'f': 1, 'b': {'haste': 1}, 'o': 0, 'k': 5, 't': 90, **k}}
assert call(mom_key)[1]['pit'] == {'week': now, 'rows': [], 'pals': [], 'last': None}
assert save(mom_key, PC, 30, 21, knight(30, pit(7), far=END, deep=7, week=[now, 7, 30]))[1]['stale'] is False
b = call(mom_key, query='?brief=1')[1]
assert (b['run'], b['rank'], b['players'], b['deep']) == ({'place': '나락 깊이 7', 'level': 30, 'floor': 7, 'floors': 7}, 1, 1, 7), b
assert save(dad_key, PHONE, 1, 0, knight(22, far=END, deep=9, week=[old, 9, 22]))[1]['stale'] is False      # 지난주에 끊긴 채 한 것을 이제 올림
s = call(dad_key)[1]['pit']
assert s == {'week': now, 'rows': [{'name': '엄마', 'depth': 7, 'level': 30, 'me': False}], 'pals': [], 'last': {'name': '아빠', 'depth': 9}}, s
assert save(dad_key, PHONE, 2, 1, knight(23, far=END, deep=9, week=[now, 7, 23]))[1]['stale'] is False
assert [(r['name'], r['me']) for r in call(dad_key)[1]['pit']['rows']] == [('엄마', False), ('아빠', True)]
assert save(dad_key, PHONE, 3, 2, knight(24, far=END, deep=11, week=[now, 11, 24]))[1]['stale'] is False
assert [(r['name'], r['depth']) for r in call(mom_key)[1]['pit']['rows']] == [('아빠', 11), ('엄마', 7)] and call(mom_key, query='?brief=1')[1]['rank'] == 2
assert save(dad_key, PHONE, 4, 3, knight(1, week=None, deep=0))[1]['stale'] is False                           # 처음부터 새로 해도 이번 주에 간 깊이는 남음
assert call(mom_key)[1]['pit']['rows'][0]['depth'] == 11
assert save(dad_key, PHONE, 5, 4, knight(24, far=END, deep=11, week=[older, 11, 24]))[1]['stale'] is False     # 더 오래된 주는 순위에 넣지 않음
with _db() as conn:
    assert conn.execute("SELECT COUNT(*) FROM blackbell_pit WHERE week = ?", (older,)).fetchone()[0] == 0
for bad in (knight(30, far=END - 1, deep=3), knight(30, pit(7), far=END, deep=6), knight(30, pit(0), far=END, deep=6), knight(30, pit(3, r=4), far=END, deep=6), knight(30, pit(3, b={'haste': 4}), far=END, deep=6), knight(30, pit(3, b={'wings': 1}), far=END, deep=6), knight(30, pit(3, f=4), far=END, deep=6),
            knight(30, far=END, deep=6, week=[now, 7, 30]), knight(30, far=END, deep=6, week=[now, 5, 31]), knight(30, far=END, deep=6, week=['2026-12-22', 5, 30]), knight(30, far=END, deep=6, week=['지난주 월요일요일', 5, 30]), knight(30, far=END, deep=6, week=[now, 5]), knight(30, far=END, deep=blackbell.MAX_DEEP + 1)):
    assert call(mom_key, body(PC, 40, 30, bad))[0] == 400, bad

# 5-3) 기술 갈래, 종이 찬 만큼, 전설 도감, 시련, 오늘의 의뢰. 이것들이 없던 때의 저장도 그대로 들어감 (위의 knight에는 없음)
job = lambda *n: ['2026-12-26', [['kill', 0, n[0], 0], ['dry', 0, n[1], 0], ['ring', 0, n[2], 1]], 0]
more = dict(far=END, deep=6, form=[1, 2, 3], bell=100, codex=['mace', 'moon'], top=2, tfar=4, quest=job(80, 1, 5))
assert save(mom_key, PC, 41, 30, knight(20, {'d': 4, 's': 3, 'tr': 2}, **more))[1]['stale'] is False
assert call(mom_key)[1]['data']['h']['codex'] == ['mace', 'moon']
b = call(mom_key, query='?brief=1')[1]
assert b['run']['place'] == f'{blackbell.FLOORS[3]}, 시련 2', b
assert save(mom_key, PC, 42, 41, knight(20, {'d': 12, 's': 3, 'tr': 1}, **more))[1]['stale'] is False                 # 지나간 단계는 모든 층이 열려 있음
for run, k in (({'d': 5, 's': 3, 'tr': 2}, {}), ({'d': 1, 's': 3, 'tr': 3}, {}), ({'d': 1, 's': 3, 'tr': -1}, {}), ({'d': 1, 's': 3, 'tr': True}, {}),      # 아직 열리지 않은 층과 단계
               (None, {'far': END - 1, 'deep': 0}), (None, {'top': blackbell.MAX_TRIAL + 1}), (None, {'tfar': 0}), (None, {'tfar': END + 1}),
               (None, {'form': [4, 0, 0]}), (None, {'form': [1, 0]}), (None, {'form': None}), (None, {'bell': 101}), (None, {'bell': .5}),
               (None, {'codex': ['mace', 'mace']}), (None, {'codex': [1]}), (None, {'codex': ['이름이 열두 글자를 넘는 전설']}), (None, {'codex': [str(i) for i in range(blackbell.LEGENDS + 1)]}),
               (None, {'quest': job(-1, 0, 0)}), (None, {'quest': ['오늘은언제인가요요', job(0, 0, 0)[1], 0]}), (None, {'quest': ['2026-12-26', [], 0]}), (None, {'quest': [*job(0, 0, 0)[:2], 2]}), (None, {'quest': {}})):
    assert call(mom_key, body(PC, 50, 42, knight(20, run, **{**more, **k})))[0] == 400, (run, k)
assert call(mom_key, body(PC, 50, 42, knight(9, **{**more, 'form': [0, 2, 0]})))[0] == 400                                # 갈래는 레벨 5·10·15에 열림
assert save(mom_key, PC, 50, 42, knight(9, **{**more, 'form': [1, 0, 0]}))[1]['stale'] is False

accounts.set_features(dad, ['yeye'])
assert call(dad_key)[0] == 403
assert [r['name'] for r in call(mom_key)[1]['pit']['rows']] == ['엄마']                                       # 게임 기능이 없어진 사람은 순위에서 빠짐

# 6) 화면과 같은 숫자, 화면이 쓰는 그림·소리·글자가 모두 있음
static = os.path.join(ROOT, 'app', 'static')
read = lambda name: open(os.path.join(static, name), encoding='utf-8').read()
rules, code, page = read('blackbell-rules.js'), read('blackbell.js'), read('blackbell.html')
const = lambda n: int(re.search(rf'\b{n} = (\d+)', rules).group(1))
assert (const('MAX_LV'), const('BAG'), const('STASH'), const('MAX_UP')) == (blackbell.MAX_LV, blackbell.BAG, blackbell.STASH, blackbell.MAX_UP)
floors = rules[rules.index('export const FLOORS'):]
assert tuple(re.findall(r"n: '([^']+)'", floors[:floors.index('];')])) == blackbell.FLOORS
assert const('MAX_TRIAL') == blackbell.MAX_TRIAL and tuple(int(n) for n in re.search(r'FORM_LV = \[([\d, ]+)\]', rules).group(1).split(',')) == blackbell.FORM_LV
uniq = rules[rules.index('export const UNIQ'):]
uniq = re.findall(r"(?m)^\s+(\w+): \{", uniq[:uniq.index('\n};')])
assert 0 < len(uniq) == len(set(uniq)) <= blackbell.LEGENDS and all(len(k) <= 12 for k in uniq), uniq
skills = rules[rules.index('export const SKILLS'):]
skills = skills[:skills.index('\n];')]
assert tuple(int(m) for m in re.findall(r'\bmax: (\d)', skills)) == blackbell.RANKS, re.findall(r'\bmax: (\d)', skills)
bless = rules[rules.index('export const BLESS = {'):]
assert tuple(re.findall(r"(\w+): \{ n: '", bless[:bless.index('\n};')])) == blackbell.BLESS and const('BLESS_MOST') == blackbell.BLESS_MOST
have = set(os.listdir(os.path.join(static, 'blackbell')))
for k in blackbell.BLESS:
    assert f'b-{k}.webp' in have, k
for k in re.findall(r"\{ k: '(\w+)'", skills):
    assert f'k-{k}.webp' in have, k
for name in re.findall(r'/blackbell/([a-z0-9.-]+)', page + read('blackbell.css') + read('games.html') + read('dashboard.js')):
    assert name in have, name
for name in ('card.webp', 'icon.webp', 'share.jpg', 'serif.woff2', 'props.json', 'props1.json', 'props2.json', 'props3.json', 'dawn.webp', 'r-abyss.webp', 'town.mp3', 'crypt.mp3', 'water.mp3', 'ice.mp3', 'forge.mp3', 'abyss.mp3', 'dawn.mp3', 'boss.mp3'):
    assert os.path.getsize(os.path.join(static, 'blackbell', name)) > 5000, name
assert not [n for n in have if not n.endswith('.txt') and not web_server.KeywordAPIServer.GAME_ART_RE.fullmatch('/blackbell/' + n)]      # 주소로 줄 수 없는 이름
letters = set(read('blackbell/serif.txt'))      # 글꼴에 넣은 글자. 없는 글자가 있으면 그 글자만 다른 글꼴로 나옴
sources = [f for f in os.listdir(static) if re.fullmatch(r'blackbell.*\.(js|html)', f)]
missing = {c for f in sources for c in re.sub(r'(?m)(?:^|\s)//.*$', '', re.sub(r'/\*[\s\S]*?\*/|<!--[\s\S]*?-->', '', read(f))) if '가' <= c <= '힣' and c not in letters}
assert not missing, ('글을 고친 뒤 mockups/games-blackbell/collect.py font를 돌리지 않음', missing)
res = fetch('/blackbell/props.json')
assert res.status == 200 and 'max-age' in res.headers['Cache-Control'] and fetch('/blackbell/no-such.webp').status == 404 and fetch('/blackbell/OFL.txt').status == 404
print('ALL OK')
