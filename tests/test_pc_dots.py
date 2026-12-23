"""PC 관리 프로그램의 도트 (pc_agent/dots.py, agent.py의 make_dots·make_walk): 바탕 지우기, 정한 색만 쓰기, 걸음 찾기, 시트와 GIF.
Pillow·numpy·scipy가 필요해, 없는 파이썬이면 로컬 AI에 깔린 파이썬(Open WebUI)으로 다시 실행함. AI는 켜지 않고 그림을 대신 그려 줌"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import io, json, math, subprocess, tempfile
try:
    import numpy as np
    import scipy.ndimage  # noqa: F401
    from PIL import Image, ImageDraw
except ImportError:
    other = os.path.expanduser(r'~\LocalAI\open-webui\venv\Scripts\python.exe')
    if os.path.isfile(other) and os.path.abspath(sys.executable).lower() != os.path.abspath(other).lower():
        sys.exit(subprocess.run([other, '-X', 'utf8', os.path.abspath(__file__)]).returncode)
    print('건너뜀: Pillow·numpy·scipy가 있는 파이썬이 없음')
    sys.exit(0)
from common import ROOT
sys.path.insert(0, os.path.join(ROOT, 'pc_agent'))
import agent, dots

MAGENTA, GREEN = (212, 60, 120), (40, 190, 70)
known = {tuple(c) for c in dots.PALETTE.tolist()}


def data(picture, kind='PNG'):
    out = io.BytesIO()
    picture.save(out, kind, quality=90)
    return out.getvalue()


def rough(picture, seed=1):
    """그림 모델이 그린 것처럼 색을 흔듦"""
    noise = np.random.default_rng(seed).normal(0, 5, (*picture.size[::-1], 3))
    return Image.fromarray((np.asarray(picture) + noise).clip(0, 255).astype(np.uint8))


def ring(back):
    """가운데가 뚫린 금색 고리와 떨어져 있는 파란 조각, 구석의 티끌"""
    p = Image.new('RGB', (512, 512), back)
    pen = ImageDraw.Draw(p)
    pen.ellipse((100, 100, 400, 400), fill=(240, 196, 60), outline=(20, 16, 24), width=12)
    pen.ellipse((180, 180, 320, 320), fill=back, outline=(20, 16, 24), width=12)
    pen.rectangle((420, 200, 460, 300), fill=(42, 85, 176))
    pen.rectangle((480, 20, 484, 24), fill=(42, 85, 176))
    return rough(p)


def solid(image):
    """모든 점이 PALETTE의 색이고 반투명한 점이 없는지. 칠한 곳을 돌려줌"""
    a = np.asarray(image)
    assert image.mode == 'RGBA' and set(np.unique(a[..., 3])) <= {0, 255}
    assert {tuple(c) for c in np.unique(a[a[..., 3] > 0][:, :3], axis=0).tolist()} <= known
    return a[..., 3] > 0


# ---- 그림 → 도트: 세 크기, 투명한 바탕(고리 안도), 둘레 한 칸 비움, 떨어진 조각은 남고 티끌은 버림
for back in (MAGENTA, GREEN):
    got = dots.picture(data(ring(back)))
    assert sorted(got) == [32, 48, 64]
    for n, p in got.items():
        on = solid(p)
        assert p.size == (n, n) and not on[0].any() and not on[-1].any() and not on[:, 0].any() and not on[:, -1].any()
        middle = round((250 - 100) / 360 * (n - 2)) + 1, n // 2
        assert not on[middle[1], middle[0]], (back, n)                  # 고리 안
        assert on[:, round(n * .95) - 1].any()                          # 떨어진 파란 조각
        assert 3 <= dots.colors_of(p) <= 12, dots.colors_of(p)
for empty in (Image.new('RGB', (256, 256), MAGENTA), rough(Image.new('RGB', (256, 256), MAGENTA))):
    try:
        dots.picture(data(empty))
    except dots.NotFound:
        pass
    else:
        raise AssertionError('아무것도 없는 그림')
assert (dots.backdrop('a pink pig'), dots.backdrop('Purple potion'), dots.backdrop('steel helmet')) == ('green', 'green', 'magenta')
assert all('{back}' in t and '{what}' in t for t in (dots.ITEM, dots.HERO)) and set(dots.TURN) == set(dots.SEEN) == set(agent.VIEW_NAMES)
assert set(dots.TURN) | set(dots.MIRROR.values()) == set(dots.VIEWS)


# ---- 걷는 영상 → 여덟 장: 한 걸음(20장)을 찾고, 순서가 앞으로 가고, 서 있는 모습에 없는 색은 쓰지 않음
def walker(t, step=20, face=(255, 208, 166)):
    """몸은 그대로, 두 다리가 step장마다 되풀이되는 사람. 왼다리는 갈색, 오른다리는 파랑"""
    p = Image.new('RGB', (320, 320), MAGENTA)
    pen = ImageDraw.Draw(p)
    for sign, color in ((1, (87, 48, 31)), (-1, (42, 85, 176))):
        x = 160 + sign * 45 * math.sin(2 * math.pi * t / step)
        pen.line((160, 190, x, 280), fill=color, width=22)
    pen.rectangle((130, 90, 190, 200), fill=(47, 107, 102))
    pen.ellipse((125, 30, 195, 100), fill=face)
    return p


stand = dots.picture(data(walker(5)), (64,))[64]
allowed = dots.used_colors(stand)
assert 0 < len(allowed) == dots.colors_of(stand)
frames = [np.asarray(rough(walker(t, face=(90, 220, 90) if t % 7 == 0 else (255, 208, 166)), t)) for t in range(81)]
line, ms = dots.walk(frames, allowed)
assert len(line) == 8 and ms == 156, ms                             # 20장 ÷ 초당 16장 ÷ 8. 반 바퀴로 잘못 찾으면 78
shapes = [solid(p) for p in line]
assert all(p.size == (64, 64) and on[60:63].any() and not on[63].any() for p, on in zip(line, shapes)), [np.nonzero(on.any(1))[0].max() for on in shapes]       # 모두 같은 바닥에 섬
used = set().union(*({tuple(c) for c in np.unique(np.asarray(p)[on][:, :3], axis=0).tolist()} for p, on in zip(line, shapes)))
assert used <= {tuple(c) for c in dots.PALETTE[allowed].tolist()} | {tuple(dots.INK.tolist())} and not used & {(90, 168, 72), (168, 224, 112)}, used
# 다리가 벌어진 너비: 한 바퀴에 두 번 벌어짐 (왼발 앞, 오른발 앞)
wide = np.array([np.ptp(np.nonzero(on[56:61].any(0))[0]) for on in shapes], float)
turns = np.abs(np.fft.rfft(wide - wide.mean()))
assert turns[1:].argmax() + 1 == 2, wide
for step, ms in ((13, 102), (15, 117), (16, 125)):                    # 두 바퀴(26·30·32장)도 범위 안이지만 한 바퀴를 고름
    assert dots.walk([np.asarray(rough(walker(t, step), t)) for t in range(81)], allowed)[1] == ms, step
try:
    dots.walk(frames[:10], allowed)
except dots.NotFound:
    pass
else:
    raise AssertionError('너무 짧은 영상')

# ---- 시트와 GIF: 붙였다 자르면 그대로, 바탕이 투명하고 색이 바뀌지 않음
bar = dots.strip(line)
assert bar.size == (512, 64) and [p.tobytes() for p in dots.cut(Image.open(io.BytesIO(dots.png(bar))))] == [p.tobytes() for p in line]
assert dots.stack([bar, dots.strip(dots.flip(line))]).size == (512, 128) and (np.asarray(dots.flip(line)[2]) == np.asarray(line[2])[:, ::-1]).all()
film = Image.open(io.BytesIO(dots.gif(line, 120)))
assert (film.size, film.n_frames, film.info['duration'], film.info['loop']) == ((384, 384), 8, 120, 0)
for i, p in enumerate(line):
    film.seek(i)
    big = np.asarray(film.convert('RGBA'))[3::6, 3::6]
    on = np.asarray(p)[..., 3] > 0
    assert ((big[..., 3] > 0) == on).all() and (big[on] == np.asarray(p)[on]).all(), i


# ---- 작업: 그림 모델과 대화 모델을 대신함. 파일 이름은 NAS가 받는 이름이고, 못 알아본 그림은 다시 그림
class Engines:
    def need(self, name, job):
        pass

    def touch(self):
        pass


agent.WORK, agent.ROOT = tempfile.mkdtemp(), os.path.dirname(agent.HERE)
agent.borrow_imaging = lambda: None
agent.upload_picture = lambda data, job, index: f'up-{index}'
agent.build_workflow = lambda name, prompt, size=None, pictures=(), **k: (name, prompt, list(pictures))
asked, turns = [], []


def draw(job, engines, flow, label):
    asked.append((*flow, label))
    kind, words, _ = flow
    if kind == 'video':
        if 'back view' in words and 'three-quarter' not in words:      # 뒷모습은 걷지 않는 영상
            return [('9', b'still', '.mp4')]
        return [('9', b'film', '.mp4')]
    turns.append(1)
    empty = len(turns) == 2 and kind == 'klein_t2i'
    return [('9', data(Image.new('RGB', (256, 256), MAGENTA) if empty else rough(walker(5))), '.png')]


agent.run_workflow = draw
ideas = {'descriptions': ['a round helmet.', 'a tall helmet', 'a pink helmet', 'a gold helmet', 'one too many']}
agent.call = lambda url, body=None, *a, **k: {'message': {'content': json.dumps(ideas)}}
new = lambda: agent.Job({'id': os.urandom(16).hex()})
sys.path.insert(0, os.path.join(ROOT, 'app'))
name_ok = __import__('re').compile(__import__('re').search(r"FILE_NAME = re\.compile\(r'(.+?)'\)", open(os.path.join(ROOT, 'app', 'localai.py'), encoding='utf-8').read())[1])
job = new()
agent.make_dots(job, Engines(), '투구', 'hero', [])
names = [f['name'] for f in job.files]
assert len(names) == 17 and all(name_ok.fullmatch(n) for n in names) and {'dot4_32.png', 'raw4.jpg', 'small.jpg'} <= set(names), names
assert (job.made['kind'], job.made['what'], job.made['count'], len(job.made['colors'])) == ('dots', 'hero', 4, 4) and json.dumps(job.made)
assert len(asked) == 5 and all(k == 'klein_t2i' for k, *_ in asked)                  # 한 장은 빈 그림이라 다시
assert 'a round helmet. Full body' in asked[0][1] and 'green background' in asked[2][1] and 'magenta background' in asked[0][1] and '4장 중 1번째' in asked[0][3]
# 대화 모델이 답하지 못하면 옮긴 글 하나로 네 장. 사진이 있으면 사진을 다시 그림
def down(*a, **k):
    raise OSError('꺼짐')


agent.call = down
asked.clear()
agent.make_dots(new(), Engines(), 'a red shield', 'item', [])
assert len(asked) == 4 and all('icon: a red shield.' in w for _, w, *_ in asked)
asked.clear()
agent.make_dots(new(), Engines(), '', None, [b'photo'])
assert len(asked) == 4 and all(k == 'klein_edit' and w.startswith(dots.REDRAW) and p == ['up-0'] for k, w, p, _ in asked)

# 걷기: 오른쪽을 만들고 왼쪽은 뒤집음. 나머지는 먼저 만든 오른쪽과 한 시트로, 걷지 않는 방향은 뺌
dots.frames_of = lambda film: frames if film == b'film' else []
raw = data(rough(walker(5)), 'JPEG')
asked.clear()
job = new()
agent.make_walk(job, Engines(), [raw], False)
assert job.made == {'kind': 'walk', 'prompt': '', 'views': ['right', 'left'], 'ms': 160}, job.made
read = lambda job, name: open(os.path.join(job.dir, name), 'rb').read()
right, left = (Image.open(io.BytesIO(read(job, f'walk-{v}.png'))) for v in ('right', 'left'))
assert (np.asarray(dots.cut(left)[3]) == np.asarray(dots.cut(right)[3])[:, ::-1]).all() and Image.open(io.BytesIO(read(job, 'sheet.png'))).size == (512, 128)
assert [k for k, *_ in asked] == ['klein_edit', 'video'] and 'facing right' in asked[1][1] and all('magenta' in w for _, w, *_ in asked)
assert all(name_ok.fullmatch(f['name']) for f in job.files)
asked.clear()
job = new()
agent.make_walk(job, Engines(), [raw, dots.png(right)], True)
assert job.made['views'] == ['front', 'front-right', 'right', 'back-right', 'back-left', 'left', 'front-left'] and len(asked) == 8, job.made
assert Image.open(io.BytesIO(read(job, 'sheet.png'))).size == (512, 64 * 7) and read(job, 'walk-right.png') == dots.png(right)
# 한 방향만 다시: 그 방향과 뒤집은 쪽만 바뀌고, 나머지 줄과 빠르기는 그대로
have, before = job.made['views'], Image.open(io.BytesIO(read(job, 'sheet.png')))
flat = dots.stack([Image.new('RGBA', (512, 64), (87, 48, 31, 255)) for _ in have])
row = lambda sheet, view: sheet.crop((0, have.index(view) * 64, 512, have.index(view) * 64 + 64)).tobytes()
asked.clear()
job = new()
agent.make_walk(job, Engines(), [raw, dots.png(flat)], False, {'view': 'front-right', 'views': have, 'ms': 130})
after = Image.open(io.BytesIO(read(job, 'sheet.png')))
assert job.made == {'kind': 'walk', 'prompt': '', 'views': have, 'ms': 130} and [k for k, *_ in asked] == ['klein_edit', 'video'] and '방향 중' not in asked[0][3], (job.made, asked)
assert [v for v in have if row(after, v) != row(flat, v)] == ['front-right', 'front-left'] and row(after, 'front-right') == row(before, 'front-right')
job = new()                                                 # 오른쪽·왼쪽뿐이면 새 걸음의 빠르기로
agent.make_walk(job, Engines(), [raw, dots.png(dots.stack([right, left]))], False, {'view': 'right', 'views': ['right', 'left'], 'ms': 130})
assert job.made['views'] == ['right', 'left'] and job.made['ms'] == 160
for again in ({'view': 'left', 'views': have, 'ms': 130}, {'view': 'right', 'views': have[:2], 'ms': 130}, {'view': 'right', 'views': 'x', 'ms': 130}, {'view': 'right', 'views': ['../x'] * len(have)}, {}):
    try:
        agent.make_walk(new(), Engines(), [raw, dots.png(flat)], False, again or {'view': None})
    except agent.Refused as e:
        assert '다시 만들' in str(e), e
    else:
        raise AssertionError(again)
for bad, why in (([], '캐릭터 그림'), ([data(Image.new('RGB', (256, 256), MAGENTA))], '찾지 못했어요')):
    try:
        agent.make_walk(new(), Engines(), bad, False)
    except agent.Refused as e:
        assert why in str(e), e
    else:
        raise AssertionError(why)
dots.frames_of = lambda film: []
try:
    agent.make_walk(new(), Engines(), [raw], False)
except agent.Refused as e:
    assert '제대로 나오지' in str(e)
else:
    raise AssertionError('걸음이 없는 영상')
print('도트: 바탕 지우기·정한 색·세 크기·걸음 찾기·시트·GIF·다시 그리기·나머지 방향 모두 통과')
