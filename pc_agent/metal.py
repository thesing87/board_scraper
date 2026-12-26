"""색을 다시 칠할 때 함께 나온 금속 그림 바로잡기: UltraTex는 벨벳·깃털·털까지 자주 금속으로 칠함.
색과 금속·거칠기가 비슷한 곳끼리 나누고(areas), 한 곳씩 대화 모델에게 보여 무엇으로 되어 있는지 물은 뒤(ask 함수는 agent.py가 넘겨줌), 금속이 아니라는 곳의 금속만 지움(clean)."""
import numpy as np
from PIL import Image, ImageChops, ImageFilter

MOST = 10                     # 나눌 곳의 수 (많아도)
CLOSE = 0.10                  # 두 곳의 특징이 이보다 가까우면 한 곳으로 봄
LEAST = 0.004                 # 겉면의 이만큼도 안 되는 곳은 옆의 비슷한 곳에 넣음
LOW = 0.25                    # 금속 값이 이보다 낮은 자리는 묻지 않고 금속이 아닌 것으로 봄
MATERIALS = ('metal', 'cloth, velvet, wool or thread', 'leather', 'fur, hair or feathers', 'skin, claw, horn or beak', 'wood', 'stone or ground', 'glass, gem or eye', 'plastic, rubber or paint', 'paper', 'cannot tell')
COLORS = {'black': (22, 22, 22), 'dark gray': (70, 70, 70), 'gray': (128, 128, 128), 'light gray': (190, 190, 190), 'white': (240, 240, 240), 'dark red': (110, 10, 15), 'red': (205, 30, 35), 'pink': (240, 150, 180),
          'dark brown': (62, 36, 18), 'brown': (120, 75, 40), 'light brown': (175, 130, 85), 'beige': (215, 195, 160), 'orange': (225, 120, 30), 'golden yellow': (200, 155, 60), 'yellow': (245, 205, 30), 'olive': (110, 105, 35),
          'dark green': (30, 70, 25), 'green': (60, 160, 60), 'teal': (25, 90, 100), 'light blue': (140, 195, 235), 'blue': (45, 90, 190), 'dark blue': (25, 35, 85), 'dark purple': (50, 22, 60), 'purple': (130, 60, 170)}
KEEP = ('metal', 'cannot tell')
SOFT, SOFT_SHARE = MATERIALS[1:4], .05      # 천·가죽·털. 금속을 지운 이런 곳이 겉면의 이만큼이면 반사를 낮춤
FORM = {'type': 'object', 'required': ['thing', 'material'], 'properties': {'thing': {'type': 'string'}, 'material': {'type': 'string', 'enum': list(MATERIALS)}}}
RULES = ('You name the materials of a 3D model. Picture 1 is the whole model. Picture 2 is a close-up of it. Picture 3 is the same close-up, but everything except one area is faded to a pale ghost. Name the area that is not faded in picture 3. '
         'thing: which part of the model it is, in a few words. material: what that part is really made of, judged from what it is, not from how shiny or dark it looks. '
         'Metal is only for bare metal such as steel, iron, brass or gold. Painted or enamelled surfaces count as paint. If the area covers several parts, answer for the part that fills most of it.')
HALF, NEAR = .5, .2           # 그림에서 가까이 보일 자리의 크기. NEAR는 거의 그곳만 보임
FULL = .7                     # 바짝 다가간 화면을 이만큼 채우는 자리면 넓은 옷이나 몸. 쇠 띠·갑옷 조각은 많아야 .6이라 둘레의 나무나 천 이름을 대기 쉬움
THIN, DARK = .35, -5          # 살이 두꺼운 자리가 이 몫도 안 되면 가는 선이나 작은 조각으로 보고, 둘레보다 이만큼 어두우면(0~255) 그늘이나 주름일 수 있다고 봄
QUESTION = 'What is the area that is not faded in picture 3? Its color is {color}.'      # 색을 알려 주지 않으면 눈에 띄는 칼이나 버클 이름을 대기 쉬움
# 버클·안경테·금장식처럼 가는 곳에 QUESTION을 물으면 그것이 붙은 가죽이나 털의 이름을 댐. 가는지는 모델에게 맡기지 않고 재서 정함 (맡기면 넓은 옷까지 금장식이라고 함)
PIECES = ('The area that is not faded in picture 3 is made only of thin lines, rims or small pieces on top of something bigger. Its color is {color}. '
          'What are those pieces themselves (such as a buckle, clasp, rim of glasses, rivet, gilded trim, stitching, seam, crack, fold or shadow), not the thing they sit on?')


def lab(rgb):
    """sRGB(0~1) → 밝기와 두 색 방향 (Oklab)"""
    c = np.where(rgb <= .04045, rgb / 12.92, ((rgb + .055) / 1.055) ** 2.4).astype('f4')
    m = np.cbrt(c @ np.array([[.4122, .2119, .0883], [.5363, .6807, .2817], [.0514, .1074, .6300]], 'f4'))
    return m @ np.array([[.2105, 1.9780, .0259], [.7936, -2.4286, .7828], [-.0041, .4506, -.8087]], 'f4')


def features(color, metal):
    """그림 둘(같은 크기) → 자리마다 여섯 값. 색은 살짝 흐려 무늬 대신 재질끼리 묶이게 함"""
    near = np.asarray(color.convert('RGB').filter(ImageFilter.MedianFilter(5)), 'f4') / 255
    m = np.asarray(metal.convert('RGB').filter(ImageFilter.MedianFilter(5)), 'f4') / 255
    return np.concatenate([lab(near) * np.array([1.0, 2.5, 2.5], 'f4'), m[..., 2:3] * .20, m[..., 1:2] * .20], -1)


def nearest(x, centers):
    out = np.empty(len(x), 'u1')
    for i in range(0, len(x), 400_000):
        out[i:i + 400_000] = ((x[i:i + 400_000, None] - centers[None]) ** 2).sum(-1).argmin(1)
    return out


def areas(x):
    """비슷한 곳끼리 나눔 → 곳마다의 가운데 값 (k-평균. 처음에는 넉넉히 나눈 뒤 가까운 것끼리 합침)"""
    rng = np.random.default_rng(1)
    x = x[rng.choice(len(x), min(len(x), 30_000), replace=False)]
    c = x[rng.integers(len(x))][None]
    while len(c) < 16:                                     # 이미 고른 것에서 먼 자리부터
        d = ((x[:, None] - c[None]) ** 2).sum(-1).min(1)
        if d.max() < 1e-6:                                 # 색이 몇 가지뿐인 모델
            break
        c = np.concatenate([c, x[rng.choice(len(x), p=d / d.sum())][None]])
    for _ in range(25):
        who = nearest(x, c)
        c = np.stack([x[who == k].mean(0) if (who == k).any() else c[k] for k in range(len(c))])
    size = np.bincount(nearest(x, c), minlength=len(c)) / len(x)
    while len(c) > 1:
        d = np.sqrt(((c[:, None] - c[None]) ** 2).sum(-1)) + np.eye(len(c)) * 9
        small = size.argmin()
        a, b = (small, d[small].argmin()) if size[small] < LEAST else np.unravel_index(d.argmin(), d.shape)
        if size[small] >= LEAST and d[a, b] > CLOSE and len(c) <= MOST:
            break
        c[a] = (c[a] * size[a] + c[b] * size[b]) / max(size[a] + size[b], 1e-9)
        size[a] += size[b]
        c, size = np.delete(c, b, 0), np.delete(size, b)
    return c


def crowded(here, part):
    """그곳이 얼마나 촘촘한지 64×64칸으로 (part만큼의 네모 안에서 차지하는 몫, 0~255)"""
    return np.asarray(Image.fromarray(here.astype('u1') * 255).filter(ImageFilter.BoxBlur(int(min(here.shape) * part) // 2)).resize((64, 64)), 'f4').copy()


def spots(who, k):
    """바짝 다가가 볼 자리 셋까지 (방향, 가로·세로 어디쯤인지 0~1). 방향마다 가장 촘촘한 자리 하나씩, 촘촘한 차례로. 방향이 모자라면 같은 방향의 다른 자리"""
    out = []
    for v, w in enumerate(who):
        here = w == k
        if here.sum() < 400:
            continue
        crowd, r = crowded(here, NEAR), int(64 * NEAR)
        for turn in range(3):
            y, x = np.unravel_index(crowd.argmax(), crowd.shape)
            out.append((turn, -round(float(crowd[y, x]) / 255 * (1 if v < 4 else .4), 1), -int(here.sum()), v, x / 64, y / 64))
            crowd[max(y - r, 0):y + r + 1, max(x - r, 0):x + r + 1] = 0
    return [s[3:] for s in sorted(out)[:3]]


def shown(color, who, k, seen, part=HALF, spot=None):
    """k번째 곳을 물을 때 보일 그림 셋(전체, 그곳이 가장 촘촘한 자리나 spot을 화면의 part만큼 가까이, 거기서 그곳만 남기고 바랜 것), 그곳의 색 이름, 그곳이 가까운 그림을 채우는 몫.
    위나 아래에서 본 모습은 알아보기 어려워 덜 고름. 나머지를 회색으로 덮으면 회색 갑옷이 묻히고, 다른 색으로 덮으면 그 색에 이끌려 틀림"""
    side = spot[0] if spot else max(range(len(who)), key=lambda v: (who[v] == k).sum() * (1 if v < 4 else .4))
    here, plain = who[side] == k, np.where(seen[side][..., None], color[side], 235)
    faded = np.where(here[..., None], plain, plain * .22 + 235 * .78)
    high, wide = here.shape
    size = int(min(high, wide) * part)
    if not spot:
        crowd = crowded(here, part)
        y, x = np.unravel_index(crowd.argmax(), crowd.shape)
        spot = side, x / 64, y / 64
    x, y = (int(min(max(at * long - size / 2, 0), long - size)) for at, long in ((spot[1], wide), (spot[2], high)))
    ys, xs = np.nonzero(seen[side])
    draw = lambda p, box: Image.fromarray(p.astype('u1')).crop(box)
    near = [draw(p, (x, y, x + size, y + size)).resize((768, 768), Image.BICUBIC) for p in (plain, faded)]
    apart = lambda rgb: lab(np.asarray(rgb, 'f4').reshape(-1, 3) / 255) * np.array([1, 2, 2], 'f4')
    name = list(COLORS)[((apart(list(COLORS.values())) - apart(np.median(color[side][here], 0))) ** 2).sum(-1).argmin()]
    return [draw(plain, (xs.min(), ys.min(), xs.max() + 1, ys.max() + 1)), *near], name, float(here[y:y + size, x:x + size].mean())


def small_pieces(color, who, k, seen):
    """k번째 곳이 둘레보다 어둡지 않은 가는 선이나 작은 조각들인지"""
    blur = lambda m, r: np.asarray(Image.fromarray(m.astype('u1') * 255).filter(ImageFilter.BoxBlur(r)))
    count = thick = weight = lighter = 0
    for rgb, w, s in zip(color, who, seen):
        here = w == k
        n = int(here.sum())
        if not n:
            continue
        count, thick = count + n, thick + int((blur(here, 4)[here] > 215).sum())
        ring = (blur(here, 6) > 0) & ~here & s
        if n > 50 and ring.sum() > 50:
            weight, lighter = weight + n, lighter + n * float(rgb[here].mean() - rgb[ring].mean())
    return thick < THIN * count and lighter > DARK * weight


def closer(color, who, k, seen, ask):
    """금속이라고 한 넓은 곳을 바짝 다가가 다시 물은 답. 옷 한가운데에 걸쇠가 있으면 그 이름을 대고, 옷만 꽉 차게 보여도 가끔 "작은 단추, 금속"이라고 함:
    또 금속이라고 하면 그곳이 화면을 채우는 다른 두 자리에서도 물어 많은 쪽으로 정함"""
    votes = []
    for spot in spots(who, k):
        three, name, full = shown(color, who, k, seen, NEAR, spot)
        if votes and full < FULL:
            continue
        said = ask(RULES, QUESTION.format(color=name), FORM, three)
        if said:
            votes.append(said)
        if not said or said.get('material') not in KEEP and len(votes) == 1:
            break
    other = [s for s in votes if s.get('material') not in KEEP]
    return (other[0] if len(other) * 2 >= len(votes) else votes[0]) if votes else None


def judge(color, metal, masks, ask):
    """방향마다의 색·금속·모델이 있는 자리 → (곳마다의 가운데 값, 금속을 지울 곳인지, 곳마다 알아낸 것, 방향마다 어느 곳인지). 금속이라고 칠한 자리만 봄.
    ask(지시, 물음, 답의 모양, 그림들)는 답(dict)을, 답하지 못하면 None을 돌려줌"""
    seen = [np.asarray(m.convert('L').filter(ImageFilter.MinFilter(5))) > 127 for m in masks]
    f = [features(c, m) for c, m in zip(color, metal)]
    raw = [np.asarray(m.convert('RGB'), 'f4')[..., 2] / 255 for m in metal]
    high = [s & (r > LOW) for s, r in zip(seen, raw)]
    count = sum(s.sum() for s in seen)
    if not count or sum(h.sum() for h in high) < count * LEAST:
        return None, None, [], None
    c = areas(np.concatenate([a[h] for a, h in zip(f, high)]))
    who = [np.full(h.shape, 255, 'u1') for h in high]
    for w, a, h in zip(who, f, high):
        w[h] = nearest(a[h], c)
    pictures, found = [np.asarray(p.convert('RGB'), 'f4') for p in color], []
    for k in range(len(c)):
        here = np.concatenate([r[w == k] for r, w in zip(raw, who)])
        about = {'share': round(float(len(here) / count), 3), 'metal': round(float(here.mean()), 2) if len(here) else 0}
        if len(here):
            small = small_pieces(pictures, who, k, seen)
            three, name, _ = shown(pictures, who, k, seen)
            said = ask(RULES, (PIECES if small else QUESTION).format(color=name), FORM, three) or {}
            if said.get('material') == 'metal' and not small:
                said = closer(pictures, who, k, seen, ask) or said
            about.update(said)
        found.append({**about, 'wiped': about.get('material', 'cannot tell') not in KEEP})
    return c, np.array([a['wiped'] for a in found]), found, who


def soft(found):
    """반사를 낮출지. 금속이 아닌 것에는 흰 반사가 4%쯤 얹혀, 금속만 지우면 어두운 벨벳이 회색으로 뜸"""
    return sum(a['share'] for a in found if a['wiped'] and a.get('material') in SOFT) > SOFT_SHARE


def clean(color, metal, c, wipe):
    """펼친 그림에서 지울 곳의 금속을 0으로. 거칠기는 그대로"""
    side = min(2048, color.width)
    small = metal.convert('RGB').resize((side, side), Image.BOX)
    raw = np.asarray(small, 'f4')[..., 2] / 255
    keep = np.zeros((side, side), 'u1')
    keep[raw > LOW] = np.where(wipe[nearest(features(color.convert('RGB').resize((side, side), Image.BOX), small)[raw > LOW], c)], 0, 255)
    keep = Image.fromarray(keep).filter(ImageFilter.GaussianBlur(.8)).resize(metal.size, Image.BILINEAR)
    r, g, b = metal.convert('RGB').split()
    return Image.merge('RGB', (r, g, ImageChops.multiply(b, keep)))
