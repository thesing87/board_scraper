"""도트 그래픽: AI가 그린 그림과 걷는 영상을 진짜 도트(투명 PNG)로 바꿈. agent.py가 부름 (그림은 FLUX, 영상은 Wan이 만듦).

그림 모델은 도트처럼 그려도 칸 크기가 들쭉날쭉하고 색이 수만 가지라서 여기서 다시 찍음:
단색 바탕(자홍이나 초록)을 지움 → 칸마다 가장 넓은 색 하나를 고름(섞은 색은 쓰지 않음) → 정해 둔 색(PALETTE)만 씀 → 외톨이 점 정리 → 1칸 외곽선.
numpy·Pillow·scipy·PyAV는 Open WebUI의 것을 빌려 씀 (agent.py의 borrow_imaging이 먼저 불려야 함)."""
import io
import re

import numpy as np
from PIL import Image
from scipy import ndimage

SIZES = (32, 48, 64)          # 그림 한 장을 이 크기들로 한꺼번에 바꿔 둠 (화면에서 바로 바꿔 볼 수 있게)
WALK_SIZE, FRAMES = 64, 8     # 걷기 한 칸의 크기와 한 방향의 장 수
GIF_ZOOM = 6
ITEM = ('16-bit era pixel art game item icon: {what}. Simple bold shapes, thick silhouette. Chunky very large square pixels like a 32x32 sprite, very limited color palette, '
        'dark one-pixel outline, light from the upper left, centered, filling most of the frame. Single object only, plain flat solid {back} background, no shadow, no text.')
HERO = ('16-bit era pixel art game character sprite: {what}. Full body from head to feet, standing straight, facing the viewer, arms at the sides, large head, clear simple shapes. '
        'Chunky very large square pixels like a 64x64 sprite, very limited color palette, dark one-pixel outline, light from the upper left, centered, filling most of the frame. '
        'Single character only, plain flat solid {back} background, no shadow, no text.')
REDRAW = 'Redraw the main subject of this picture as a new picture. Keep its shape, colors and character. '          # 붙인 사진을 도트로
PINKISH = re.compile('pink|magenta|purple|violet|fuchsia|lavender|lilac|rose|plum|orchid', re.I)

# 어두운 것 → 밝은 것 순서의 색 묶음. 무엇을 만들어도 같은 색을 써서 한 벌로 보임
RAMPS = {'ink': '1a1420', 'wood': '36201c 57301f 8a5230 b57a48', 'glove': '2b1a1c 45281f 6b402b 8a5a3c', 'gold': '6e4416 b07a1e f2c53d fff0a0',
         'steel': '353b4c 535c6e 7f8a9b b9c2cf f4f7fb', 'teal': '142e36 1d4548 2f6b66 4a9188', 'orange': '7c2a12 b8481a e8702a ff9d4a', 'skin': '8e4b3c c97b58 f0b088 ffd0a6',
         'cream': '8f7150 c9a878 f3e2b8 fff8e0', 'glass': '3a6480 5f93ad 9cc7d8 f6fbff', 'red': '5a0c1c 7d0f22 b3182c e23a3f ff8f86', 'blue': '1c2a66 2a55b0 3f86e0 8fd0ff',
         'green': '1d4a34 2f7440 5aa848 a8e070', 'purple': '3c1f5c 6b3a9c a868d8 e0b0ff', 'pink': 'b03a68 e8739c ffb3c8'}
PALETTE = np.array([[int(c[i:i + 2], 16) for i in (0, 2, 4)] for ramp in RAMPS.values() for c in ramp.split()], np.uint8)
INK = PALETTE[0]


def backdrop(words):
    """지우기 쉬운 바탕 색: 자홍, 만들 것이 분홍이나 보라 계열이면 초록"""
    return 'green' if PINKISH.search(words) else 'magenta'


class NotFound(ValueError):
    """그림에서 도트로 바꿀 것을 찾지 못함"""


def lab(rgb):
    """sRGB(0~255) → CIE Lab: 눈에 비슷한 색일수록 가까움"""
    c = np.asarray(rgb, np.float32) / 255
    c = np.where(c > .04045, ((c + .055) / 1.055) ** 2.4, c / 12.92) @ np.array([[.4124, .2126, .0193], [.3576, .7152, .1192], [.1805, .0722, .9505]], np.float32)
    c = c / np.array([.9505, 1, 1.089], np.float32)
    c = np.where(c > .008856, np.cbrt(c), 7.787 * c + 16 / 116)
    return np.stack([116 * c[..., 1] - 16, 500 * (c[..., 0] - c[..., 1]), 200 * (c[..., 1] - c[..., 2])], -1).astype(np.float32)


PALETTE_LAB = lab(PALETTE)


def subject(colors, light=.5, tol=26):
    """바탕(가장자리의 색)이 아닌 곳에서 가장 큰 덩어리와 거기서 떨어져 나온 큰 조각. light: 밝기 차이를 덜 봄 (바탕에 진 그늘을 무시)"""
    edge = np.median(np.concatenate([colors[:8].reshape(-1, 3), colors[-8:].reshape(-1, 3), colors[:, :8].reshape(-1, 3), colors[:, -8:].reshape(-1, 3)]), 0)
    mask = np.linalg.norm((colors - edge) * (light, 1, 1), axis=2) > tol
    names, count = ndimage.label(ndimage.binary_opening(mask))
    if not count:
        raise NotFound()
    size = np.bincount(names.ravel())
    size[0] = 0
    if size.max() < mask.size * .01:
        raise NotFound()
    return np.isin(names, np.flatnonzero(size > size.max() * .02)) & mask


def nearest(colors, mask, allowed=None):
    """칸을 고르기 전에 점마다 가장 가까운 PALETTE 번호 (바탕은 -1). allowed: 이 번호들 가운데서만"""
    allowed = np.arange(len(PALETTE)) if allowed is None else allowed
    out, inside = np.full(mask.shape, -1), colors[mask]
    pick = np.empty(len(inside), int)
    for i in range(0, len(inside), 100_000):
        pick[i:i + 100_000] = ((inside[i:i + 100_000, None] - PALETTE_LAB[allowed]) ** 2).sum(2).argmin(1)
    out[mask] = allowed[pick]
    return out


def grid(index, left, top, step, columns, rows, cover):
    """index를 step 크기의 칸으로 나눠 칸마다 가장 많은 색. 칸의 cover만큼 차지 않으면 빈 칸(-1)"""
    out = np.full((rows, columns), -1)
    for r in range(rows):
        for c in range(columns):
            y0, y1, x0, x1 = int(top + r * step), int(top + (r + 1) * step), int(left + c * step), int(left + (c + 1) * step)
            part = index[max(y0, 0):max(y1, 0), max(x0, 0):max(x1, 0)]
            if part.size and (part >= 0).mean() >= cover:
                out[r, c] = np.bincount(part[part >= 0], minlength=len(PALETTE)).argmax()
    return out


def tidy(cells):
    """이웃 여덟 칸에 같은 색이 하나도 없는 점은 이웃의 색으로, 홀로 뜬 점은 지움"""
    around, out = np.pad(cells, 1, constant_values=-1), cells.copy()
    for r, c in zip(*np.where(cells >= 0)):
        near = np.delete(around[r:r + 3, c:c + 3].ravel(), 4)
        full = near[near >= 0]
        if len(full) <= 1:
            out[r, c] = -1
        elif len(full) >= 6 and not (near == cells[r, c]).any():
            out[r, c] = np.bincount(full).argmax()
    return out


def paint(cells):
    """칸의 색 번호 → 외곽선을 두른 투명 그림"""
    on = cells >= 0
    out = np.zeros((*cells.shape, 4), np.uint8)
    out[on, :3], out[on, 3] = PALETTE[cells[on]], 255
    out[on & ~ndimage.binary_erosion(on), :3] = INK
    return Image.fromarray(out)


def picture(data, sizes=SIZES):
    """그림 파일 → {크기: 정사각형 도트 그림}. 둘레에 한 칸을 비우고 가운데에 놓음"""
    colors = lab(np.asarray(Image.open(io.BytesIO(data)).convert('RGB')))
    mask = subject(colors)
    index = nearest(colors, mask)
    ys, xs = np.where(mask)
    tall, wide = np.ptp(ys) + 1, np.ptp(xs) + 1
    out = {}
    for n in sizes:
        step = max(tall, wide) / (n - 2)
        rows, columns = (min(n - 2, int(np.ceil(v / step - 1e-6))) for v in (tall, wide))
        cells = np.full((n, n), -1)
        top, left = (n - rows) // 2, (n - columns) // 2
        cells[top:top + rows, left:left + columns] = grid(index, xs.min(), ys.min(), step, columns, rows, .42)
        out[n] = paint(tidy(cells))
    return out


def colors_of(image):
    a = np.asarray(image)
    return len(np.unique(a[a[..., 3] > 0][:, :3], axis=0))


# ==========================================
# 걷기: 제자리에서 걷는 영상 → 되풀이되는 구간을 찾아 8장으로
# ==========================================
VIEWS = ('front', 'front-right', 'right', 'back-right', 'back', 'back-left', 'left', 'front-left')      # 시트의 줄 순서 (위에서부터)
MIRROR = {'front-right': 'front-left', 'right': 'left', 'back-right': 'back-left'}                      # 뒤집어서 함께 만드는 방향
KEEP = (' Keep the same pixel art style, face, hair, clothes, colors and proportions. Full body from head to feet, centered, nothing cut off. Keep the plain flat solid {back} background, no shadow, no text.')
TURN = {
    'right': 'Show the same character from the side, full body profile view facing right, in the middle of a walking step with one foot forward and arms swinging.',
    'front': 'Show the same character walking straight toward the viewer, front view, in the middle of a step with one foot forward and arms swinging.',
    'back': 'Show the same character from directly behind, full back view, walking away from the viewer in the middle of a step. Only the back of the head, hair and clothes is visible, no face.',
    'front-right': 'Show the same character in three-quarter front view, body and face turned toward the right side of the picture, walking diagonally toward the viewer and to the right, in the middle of a step.',
    'back-right': 'Show the same character in three-quarter back view, seen from behind, walking diagonally away from the viewer and to the right, in the middle of a step. The back is visible and the face is mostly hidden.'}
WALK = ('Pixel art game sprite animation, {view}. The character walks in place like on a treadmill, {facing}, a steady looping walk cycle, legs and arms swinging evenly. '
        'The character stays in the center at the same size, the camera is completely still. Plain flat solid {back} background, nothing else moves.')
SEEN = {'right': ('side view', 'facing right'), 'front': ('front view', 'facing the viewer'), 'back': ('back view', 'seen from behind'),
        'front-right': ('three-quarter front view', 'facing the lower right'), 'back-right': ('three-quarter back view', 'seen from behind, facing the upper right')}
FPS, SHORT, LONG = 16, 10, 34         # Wan 영상의 빠르기와, 걸음 한 바퀴(왼발+오른발)로 보는 장 수의 범위
SMALL, AROUND = 80, 4


def used_colors(image):
    """도트 그림이 쓴 PALETTE 번호: 걷는 모습도 서 있는 모습과 같은 색만 쓰게"""
    a = np.asarray(image)
    seen = {tuple(c) for c in np.unique(a[a[..., 3] > 0][:, :3], axis=0)}
    return np.array([i for i, c in enumerate(PALETTE.tolist()) if tuple(c) in seen])


def shrink(colors, mask):
    """장면끼리 견줄 작은 그림 (바탕은 0)"""
    k = max(1, min(mask.shape) // SMALL)
    h, w = (v // k * k for v in mask.shape)
    return (colors * mask[..., None])[:h, :w].reshape(h // k, k, w // k, k, 3).mean((1, 3))


def loop(small):
    """가장 매끄럽게 되풀이되는 (시작, 길이). 다리가 있는 아래쪽을 한 번 더 봄.
    한 장끼리만 견주면 다리가 겹치는 순간 반 바퀴 뒤도 같아 보이므로, 앞뒤 AROUND장도 함께 봄"""
    legs = int(small.shape[1] * .6)
    found = []                             # 길이마다 가장 좋은 (점수, 시작, 길이)
    for size in range(SHORT, LONG):
        if len(small) - size < 2 * AROUND + 1:
            break
        gap = np.abs(small[:-size] - small[size:])
        each = gap[:, legs:].mean((1, 2, 3)) + gap.mean((1, 2, 3))
        score = np.convolve(each, np.ones(2 * AROUND + 1) / (2 * AROUND + 1), 'valid') + each[AROUND:-AROUND]
        start = int(score.argmin())
        found.append((float(score[start]), start + AROUND, size))
    best = min(found)
    while True:                            # 두 바퀴를 한 바퀴로 보면 여덟 장이 네 장씩 같아짐: 훨씬 짧으면서 거의 그만큼 매끄러운 것이 있으면 그쪽
        shorter = min((f for f in found if f[2] <= best[2] * .7), default=None)
        if not shorter or shorter[0] > best[0] * 1.3 + .1:
            return best[1:]
        best = shorter


def walk(frames, allowed):
    """걷는 영상의 장면들(RGB) → (8장의 도트 그림, 한 장을 보이는 시간 ms). allowed: 쓸 수 있는 색(used_colors)"""
    if len(frames) < SHORT + 2 * AROUND + 1:
        raise NotFound()
    small, masks = [], []
    for frame in frames:
        colors = lab(frame)
        mask = subject(colors, .4, 24)
        masks.append(mask)
        small.append(shrink(colors, mask))
    start, size = loop(np.stack(small))
    pick = [start + round(k * size / FRAMES) for k in range(FRAMES)]
    boxes = [(xs.min(), ys.min(), xs.max() + 1, ys.max() + 1) for ys, xs in (np.where(masks[k]) for k in pick)]
    left, top, right, bottom = (f(b[i] for b in boxes) for i, f in enumerate((min, min, max, max)))
    n = WALK_SIZE
    step = max((bottom - top) / (n - 3), (right - left) / (n - 2))      # 여덟 장이 같은 칸에 놓여야 떨리지 않음
    out = []
    for k in pick:
        index = nearest(lab(frames[k]), masks[k], allowed)
        cells = np.full((n, n), -1)
        rows = min(n - 3, int(np.ceil((bottom - top) / step - 1e-6)))
        cells[n - 2 - rows:n - 2] = grid(index, (left + right) / 2 - n / 2 * step, top, step, n, rows, .5)
        out.append(paint(tidy(cells)))
    return out, round(size / FPS * 1000 / FRAMES)


def frames_of(data):
    import av
    with av.open(io.BytesIO(data)) as box:
        return [f.to_ndarray(format='rgb24') for f in box.decode(video=0)]


def flip(frames):
    return [f.transpose(Image.Transpose.FLIP_LEFT_RIGHT) for f in frames]


def strip(frames):
    """여러 장을 가로 한 줄로"""
    out = Image.new('RGBA', (sum(f.width for f in frames), frames[0].height))
    for i, f in enumerate(frames):
        out.paste(f, (i * f.width, 0))
    return out


def cut(line):
    """strip의 반대"""
    return [line.crop((i * line.height, 0, (i + 1) * line.height, line.height)) for i in range(line.width // line.height)]


def stack(lines):
    """방향마다 한 줄인 스프라이트 시트"""
    out = Image.new('RGBA', (lines[0].width, sum(p.height for p in lines)))
    top = 0
    for p in lines:
        out.paste(p, (0, top))
        top += p.height
    return out


def png(image):
    out = io.BytesIO()
    image.save(out, 'PNG', optimize=True)
    return out.getvalue()


def gif(frames, ms):
    """바탕이 투명한 움직이는 그림. 색 번호를 직접 정해 색이 바뀌지 않음"""
    where = {tuple(c): i for i, c in enumerate(PALETTE.tolist())}
    flat = PALETTE.tobytes() + bytes(768 - PALETTE.size)
    out = []
    for f in frames:
        a = np.asarray(f)
        index = np.full(a.shape[:2], 255, np.uint8)
        for r, c in zip(*np.nonzero(a[..., 3])):
            index[r, c] = where[tuple(int(v) for v in a[r, c, :3])]
        p = Image.fromarray(np.kron(index, np.ones((GIF_ZOOM, GIF_ZOOM), np.uint8)))
        p.putpalette(flat)
        out.append(p)
    data = io.BytesIO()
    out[0].save(data, 'GIF', save_all=True, append_images=out[1:], duration=ms, loop=0, transparency=255, disposal=2, optimize=False)
    return data.getvalue()


def board(images, columns, side, back=(221, 225, 232)):
    """Claude에게 보여 주거나 미리 볼 한 장: 도트를 정수 배로 키워 나란히"""
    rows = -(-len(images) // columns)
    out = Image.new('RGB', (columns * side, rows * side), back)
    for i, p in enumerate(images):
        z = max(1, (side - 8) // max(p.size))
        big = p.resize((p.width * z, p.height * z), Image.Resampling.NEAREST)
        out.paste(big, (i % columns * side + (side - big.width) // 2, i // columns * side + (side - big.height) // 2), big)
    return out
