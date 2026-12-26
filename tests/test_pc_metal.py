"""다시 칠한 색에서 진짜 금속 가리기 (pc_agent/metal.py, agent.py의 true_metal). 대화 모델은 색을 보고 답하는 가짜. AI는 켜지 않음.
Pillow·numpy가 필요해, 없는 파이썬이면 로컬 AI에 깔린 파이썬(Open WebUI)으로 다시 실행함"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import base64, io, json, subprocess, tempfile
try:
    import numpy as np
    from PIL import Image, ImageDraw
except ImportError:
    other = os.path.expanduser(r'~\LocalAI\open-webui\venv\Scripts\python.exe')
    if os.path.isfile(other) and os.path.abspath(sys.executable).lower() != os.path.abspath(other).lower():
        sys.exit(subprocess.run([other, '-X', 'utf8', os.path.abspath(__file__)]).returncode)
    print('건너뜀: Pillow·numpy가 있는 파이썬이 없음')
    sys.exit(0)
from fake_pc import agent
import metal

VELVET, GOLD, CREAM = (52, 20, 66), (190, 140, 60), (215, 200, 170)      # 벨벳과 금장식은 둘 다 금속으로 칠해졌고, 크림색 깃털은 아님
SIDE = 256


def picture(parts, back):
    p = Image.new('RGB', (SIDE, SIDE), back)
    for box, c in parts:
        ImageDraw.Draw(p).rectangle(box, fill=c)
    return p


BODY, TRIM, HEAD = (40, 100, 215, 230), (40, 150, 215, 175), (90, 20, 165, 99)
color = picture([(BODY, VELVET), (TRIM, GOLD), (HEAD, CREAM)], (255, 255, 255))
# 파란 칸이 금속, 초록 칸이 거칠기. 모델 밖(흰 테두리)은 보지 않아야 함
rough = picture([(BODY, (255, 215, 250)), (TRIM, (255, 120, 235)), (HEAD, (255, 240, 4))], (255, 255, 255))
mask = picture([(BODY, (255,) * 3), (HEAD, (255,) * 3)], (0, 0, 0))
views = [color] * 6, [rough] * 6, [mask] * 6
asked = []


def eye(rules, text, form, pictures):
    """그 곳만 또렷한 그림(셋째)에서 바래지 않은 색을 보고 답함"""
    assert len(pictures) == 3
    alone = np.asarray(pictures[2], 'i4').reshape(-1, 3)
    left = alone[alone.min(1) < 150]
    asked.append(tuple(int(v) for v in np.median(left, 0)))
    return {'thing': 'x', 'material': 'metal' if abs(asked[-1][0] - GOLD[0]) < 20 else 'cloth, velvet, wool or thread'}


# ---- 금속으로 칠한 곳만 묻고, 금속이 아니라는 곳만 지움. 넓은 곳이 금속이라면 한 번 더 물음. 거칠기는 그대로
centers, wipe, found, who = metal.judge(*views, eye)
assert sorted(asked) == sorted([VELVET, GOLD, GOLD]) and list(wipe) == [a['material'] != 'metal' for a in found] and sum(wipe) == 1, (asked, found)
assert who[0][60, 128] == 255 and who[0][5, 5] == 255 and json.dumps(found), who[0][60, 128]
fixed = metal.clean(color, rough, centers, wipe)
at = lambda p, x, y: p.getpixel((x, y))
assert at(fixed, 128, 120) == (255, 215, 0) and at(fixed, 128, 162) == (255, 120, 235) and at(fixed, 128, 60) == (255, 240, 0), [at(fixed, 128, y) for y in (120, 162, 60)]
assert fixed.size == rough.size and fixed.split()[1].tobytes() == rough.split()[1].tobytes()
# ---- 답하지 못하거나 모르겠다고 하면 칠한 그대로. 금속이 없으면 묻지도 않음
for answer in (None, {'thing': 'x', 'material': 'cannot tell'}):
    c, w, f, _ = metal.judge(*views, lambda *a: answer)
    assert not w.any() and at(metal.clean(color, rough, c, w), 128, 120) == (255, 215, 250)
none = picture([(BODY, (255, 215, 10)), (HEAD, (255, 240, 4))], (255, 255, 255))
assert metal.judge([color] * 6, [none] * 6, [mask] * 6, lambda *a: 1 / 0)[0] is None
# ---- 반사를 낮추는 것은 천·가죽·털을 넉넉히 지웠을 때만
wiped = lambda share, material, gone=True: {'share': share, 'material': material, 'wiped': gone}
assert metal.soft([wiped(.3, 'cloth, velvet, wool or thread'), wiped(.1, 'metal', False)]) and metal.soft([wiped(.03, 'leather'), wiped(.03, 'fur, hair or feathers')])
assert not metal.soft([wiped(.04, 'leather')]) and not metal.soft([wiped(.5, 'plastic, rubber or paint'), wiped(.5, 'metal', False), {'share': .5, 'wiped': False}]) and not metal.soft([])

# ---- 넓은 옷을 가운데 있는 걸쇠의 이름으로 부름: 그곳만 보이게 바짝 다가가 다시 물은 답을 씀. 또 금속이라면 다른 두 자리에서도 물어 많은 쪽으로. 답하지 못하면 앞의 답대로
CLOTH = 'cloth, velvet, wool or thread'
for later, left in (((CLOTH,), 0), (('metal', CLOTH, 'leather'), 0), (('metal', 'metal', CLOTH), 250), (('metal',) * 3, 250), (('metal', None), 250), ((None,), 250)):
    looks = []
    def misled(rules, text, form, pictures):
        looks.append((np.asarray(pictures[2], 'i4').reshape(-1, 3).min(1) < 150).mean())
        said = ('metal', *later)[len(looks) - 1]
        return said and {'thing': 'clasp', 'material': said}
    robe, shiny = picture([(BODY, VELVET), (HEAD, CREAM)], (255, 255, 255)), picture([(BODY, (255, 215, 250)), (HEAD, (255, 240, 4))], (255, 255, 255))
    c, w, f, _ = metal.judge([robe] * 6, [shiny] * 6, [mask] * 6, misled)
    assert len(looks) == 1 + len(later) and looks[0] < .999 < min(looks[1:]), looks
    assert at(metal.clean(robe, shiny, c, w), 128, 120)[2] == left, (later, f)
# 바짝 다가가도 화면을 채우지 못하는 띠는 한 번만 더 물음 (둘레의 나무 이름을 대기 쉬움). 볼 자리는 서로 다름
who = np.full((6, SIDE, SIDE), 255, 'u1')
who[:, 100:125, 20:236] = 0
who[:2, 130:250, 20:236] = 1
band, wide = ([np.asarray(metal.shown([np.zeros((SIDE, SIDE, 3), 'f4')] * 6, who, k, [np.ones((SIDE, SIDE), bool)] * 6, metal.NEAR, s)[2]) for s in metal.spots(who, k)] for k in (0, 1))
assert len(band) == len(wide) == 3 and max(band) < metal.FULL < min(wide) and len(set(metal.spots(who, 1))) == 3, (band, wide)

# ---- 가는 선과 작은 조각은 그것이 붙은 물건이 아니라 조각 이름을 물음. 넓은 곳이나, 둘레보다 어두운 선(그늘·주름)은 그대로 물음
lines = [((60, y, 195, y + 5), GOLD) for y in range(110, 220, 20)]
for line, thin in ((GOLD, True), ((8, 4, 12), False)):
    told = []
    drawn = picture([(BODY, VELVET), (HEAD, CREAM), *((box, line) for box, _ in lines)], (255, 255, 255))
    shiny = picture([(BODY, (255, 215, 250)), (HEAD, (255, 240, 4)), *((box, (255, 120, 235)) for box, _ in lines)], (255, 255, 255))
    metal.judge([drawn] * 6, [shiny] * 6, [mask] * 6, lambda rules, text, form, pictures: told.append(text))
    assert len(told) == 2 and sum('thin lines' in t for t in told) == thin, told

# ---- agent.py: 여섯 방향 그림을 골라 보여 주고, 끝나면 대화 모델을 내림. 볼 수 없으면 받은 그림 그대로
def png(p):
    out = io.BytesIO()
    p.save(out, 'PNG')
    return out.getvalue()


class Quiet:
    def need(self, name, job): pass
    def touch(self): pass


sent, ready, broken = [], [True], [False]


def call(url, body=None, timeout=10, raw=False, headers=None):
    sent.append((url.rpartition('/')[2], body))
    if url.endswith('/generate'):
        return {}
    if broken[0]:
        raise OSError('꺼짐')
    says = body['messages'][1]
    return {'message': {'content': json.dumps(eye('', '', '', [Image.open(io.BytesIO(base64.b64decode(p))).convert('RGB') for p in says['images']]))}}


agent.call, agent.eye_ready = call, lambda job, engines: ready[0]
agent.log.disabled = True
job = agent.Job({'id': 'metal'})
made = [('color', png(color), '.png')] + [(k, png(p), '.png') for k, row in zip(('color_look', 'metal_look', 'shape_look'), views) for p in row]
got, soft = agent.true_metal(job, Quiet(), made, color, rough)
assert soft is True and at(got, 128, 120)[2] == 0 and at(got, 128, 162)[2] == 235 and [s[0] for s in sent] == ['chat', 'chat', 'chat', 'generate'] and sent[-1][1]['keep_alive'] == 0, [s[0] for s in sent]
broken[0] = True
got, soft = agent.true_metal(job, Quiet(), made, color, rough)
assert soft is False and at(got, 128, 120)[2] == 250 and sent[-1][0] == 'generate'
broken[0], ready[0] = False, False
sent.clear()
assert agent.true_metal(job, Quiet(), made, color, rough) == (rough, False) == agent.true_metal(job, Quiet(), made[:1], color, rough) and not sent
job.cancelled, ready[0] = True, True
try:
    agent.true_metal(job, Quiet(), made, color, rough)
    raise SystemExit('취소했는데 계속함')
except agent.Stop:
    assert sent[-1][0] == 'generate'
print('ok')
