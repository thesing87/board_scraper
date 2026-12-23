import sys
from PIL import Image, ImageDraw
out, cols, size, *names = sys.argv[1:]
cols, size = int(cols), int(size)
rows = -(-len(names) // cols)
sheet = Image.new('RGB', (cols * size, rows * size), 'white'); d = ImageDraw.Draw(sheet)
for i, n in enumerate(names):
    im = Image.open(n if '.' in n else f'pic/{n}.png').convert('RGB'); im.thumbnail((size, size))
    x, y = i % cols * size, i // cols * size
    sheet.paste(im, (x + (size - im.width) // 2, y)); d.text((x + 6, y + 6), n, fill='red')
sheet.save(out, quality=86)
